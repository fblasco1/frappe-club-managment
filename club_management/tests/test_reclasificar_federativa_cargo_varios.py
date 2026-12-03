"""Tests reclasificación FED-as-VARIOS y endurecimiento de emisión.

Spec: `club_management/specs/reclasificar_federativa_cargo_varios.md`
"""

from __future__ import annotations

import frappe
from frappe.utils import flt, today

from club_management.members.services.cobranza_manual import (
	SALES_INVOICE_DOCTYPE,
	_campo_periodo_cobro,
	_campo_socio_en,
	_cargos_extra_items_for_socio,
	_default_company,
	ensure_customer_for_socio,
	erpnext_cobranza_disponible,
)
from club_management.members.services.federativa_item import (
	ITEM_CARGO_VARIOS,
	asegurar_item_federativa_en_cargo,
	item_code_efectivo_cargo,
	resolve_item_federativa_desde_titulo,
	titulo_es_cuota_federativa,
)
from club_management.members.services.socio_transitions import cambiar_estado
from club_management.members.test_helpers import MembersTestCase, insert_socio, make_secretaria_user
from club_management.scripts.bulk_io import CONFIRM_LOCAL
from club_management.scripts.reclasificar_federativa_cargo_varios import (
	inventariar_si_federativa_como_cargo_varios,
	run as run_reclasificar,
)

ITEM_FED_MASC = "ICDPE-CUOTA-FEDERATIVA-basquet-masculino"
PERIODO = "10/2026"


class TestReclasificarFederativaCargoVarios(MembersTestCase):
	def setUp(self) -> None:
		super().setUp()
		if not erpnext_cobranza_disponible():
			self.skipTest("ERPNext Sales Invoice no instalado")
		self._ensure_item(ITEM_CARGO_VARIOS, "Cargo varios", 6000)
		self._ensure_item(ITEM_FED_MASC, "Cuota federativa — Basquet Masculino", 10000)
		self._secretaria = make_secretaria_user("secretaria.fed.reclas@example.com")
		self._company = _default_company()

	def _ensure_item(self, code: str, name: str, rate: float) -> str:
		if frappe.db.exists("Item", code):
			frappe.db.set_value("Item", code, {"item_name": name, "standard_rate": rate})
			return code
		item_group = frappe.db.get_value("Item Group", {}, "name") or "All Item Groups"
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": name,
				"item_group": item_group,
				"is_stock_item": 0,
				"is_sales_item": 1,
				"standard_rate": rate,
			}
		).insert(ignore_permissions=True)
		return code

	def _socio_activo(self, dni: str = "88001001"):
		socio = insert_socio(dni=dni, email=f"fed.reclas.{dni}@example.com")
		cambiar_estado(socio.name, "Activo", motivo="Test FED reclas")
		return socio

	def _emitir_si_combo(self, socio_name: str, *, periodo: str = PERIODO) -> str:
		from club_management.integrations.payment_ledger_postgres import apply_patch

		apply_patch()
		campo_socio = _campo_socio_en(SALES_INVOICE_DOCTYPE)
		campo_periodo = _campo_periodo_cobro()
		customer = ensure_customer_for_socio(socio_name, skip_permission_check=True)
		payload: dict = {
			"doctype": SALES_INVOICE_DOCTYPE,
			"customer": customer,
			"company": self._company,
			"posting_date": "2026-10-01",
			"due_date": "2026-10-10",
			"set_posting_time": 1,
			"remarks": f"Cuota mensual {periodo}",
			"items": [
				{
					"item_code": ITEM_CARGO_VARIOS,
					"qty": 1,
					"rate": 10000,
					"description": "CTO FED U15/U17 MASC",
				},
				{
					"item_code": ITEM_CARGO_VARIOS,
					"qty": 1,
					"rate": 6000,
					"description": "CTO COMP BASQ TIRA A/B/FLEX",
				},
			],
		}
		if campo_socio:
			payload[campo_socio] = socio_name
		if campo_periodo:
			payload[campo_periodo] = periodo
		inv = frappe.get_doc(payload)
		inv.flags.ignore_permissions = True
		inv.insert(ignore_permissions=True)
		inv.submit()
		return inv.name

	def test_titulo_es_federativa_y_no_cto_comp(self) -> None:
		self.assertTrue(titulo_es_cuota_federativa("CTO FED U15/U17 MASC"))
		self.assertTrue(titulo_es_cuota_federativa("C FED U9/U11 MASC/FEM"))
		self.assertFalse(titulo_es_cuota_federativa("CTO COMP BASQ TIRA A/B/FLEX"))

	def test_resolve_item_desde_titulo_masc(self) -> None:
		self.assertEqual(
			resolve_item_federativa_desde_titulo("CTO FED U15/U17 MASC"),
			ITEM_FED_MASC,
		)

	def test_inventario_detecta_fed_no_comp(self) -> None:
		socio = self._socio_activo("88001002")
		si_name = self._emitir_si_combo(socio.name)
		rows = inventariar_si_federativa_como_cargo_varios(PERIODO)
		mine = [r for r in rows if r["si_name"] == si_name]
		self.assertEqual(len(mine), 1)
		self.assertIn("CTO FED", (mine[0].get("description") or "").upper())
		self.assertEqual(mine[0]["target_item"], ITEM_FED_MASC)

	def test_apply_reclasifica_sin_tocar_montos_ni_comp(self) -> None:
		socio = self._socio_activo("88001003")
		si_name = self._emitir_si_combo(socio.name)
		before = frappe.db.get_value(
			SALES_INVOICE_DOCTYPE,
			si_name,
			["grand_total", "outstanding_amount"],
			as_dict=True,
		)
		result = run_reclasificar(
			periodo=PERIODO,
			dry_run=False,
			confirm=CONFIRM_LOCAL,
			remap_cargos=False,
		)
		self.assertGreaterEqual(result["si_actualizadas"], 1)
		lines = frappe.get_all(
			"Sales Invoice Item",
			filters={"parent": si_name},
			fields=["item_code", "description", "amount", "rate"],
			order_by="idx asc",
		)
		fed = next(r for r in lines if "CTO FED" in (r.description or "").upper())
		comp = next(r for r in lines if "CTO COMP" in (r.description or "").upper())
		self.assertEqual(fed.item_code, ITEM_FED_MASC)
		self.assertEqual(flt(fed.amount), 10000)
		self.assertEqual(comp.item_code, ITEM_CARGO_VARIOS)
		after = frappe.db.get_value(
			SALES_INVOICE_DOCTYPE,
			si_name,
			["grand_total", "outstanding_amount"],
			as_dict=True,
		)
		self.assertEqual(flt(after.grand_total), flt(before.grand_total))
		self.assertEqual(flt(after.outstanding_amount), flt(before.outstanding_amount))

	def test_apply_idempotente(self) -> None:
		socio = self._socio_activo("88001004")
		self._emitir_si_combo(socio.name)
		run_reclasificar(
			periodo=PERIODO,
			dry_run=False,
			confirm=CONFIRM_LOCAL,
			remap_cargos=False,
		)
		second = run_reclasificar(
			periodo=PERIODO,
			dry_run=False,
			confirm=CONFIRM_LOCAL,
			remap_cargos=False,
		)
		self.assertEqual(second["si_candidatas"], 0)
		self.assertEqual(second["si_actualizadas"], 0)

	def test_asegurar_item_en_cargo_remapea_varios(self) -> None:
		doc = frappe._dict(
			{
				"tipo_cargo": "Cuota Federativa",
				"titulo": "C FED U15/U17 MASC",
				"item": ITEM_CARGO_VARIOS,
				"socio": None,
			}
		)
		out = asegurar_item_federativa_en_cargo(doc)
		self.assertEqual(out, ITEM_FED_MASC)
		self.assertEqual(doc.item, ITEM_FED_MASC)

	def test_item_code_efectivo_y_cargos_extra_deuda(self) -> None:
		socio = self._socio_activo("88001005")
		frappe.set_user(self._secretaria)
		try:
			frappe.flags.skip_cargo_auto_invoice = True
			cargo = frappe.get_doc(
				{
					"doctype": "Cargo Socio",
					"socio": socio.name,
					"titulo": "CTO FED U15/U17 MASC",
					"tipo_cargo": "Cuota Federativa",
					"modo_cobro": "Recurrente",
					"item": ITEM_CARGO_VARIOS,
					"monto": 10000,
					"fecha_desde": "2026-01-01",
					"fecha_hasta": "2026-12-31",
					"estado": "Pendiente",
				}
			)
			cargo.insert(ignore_permissions=True)
		finally:
			frappe.flags.skip_cargo_auto_invoice = False
			frappe.set_user("Administrator")

		self.assertEqual(cargo.item, ITEM_FED_MASC)
		efectivo = item_code_efectivo_cargo(
			item_code=ITEM_CARGO_VARIOS,
			titulo="CTO FED U15/U17 MASC",
			socio=socio.name,
			tipo_cargo="Cuota Federativa",
		)
		self.assertEqual(efectivo, ITEM_FED_MASC)
		rows = _cargos_extra_items_for_socio(socio.name, reference_date=today())
		fed_rows = [r for r in rows if "CTO FED" in (r.get("description") or "").upper()]
		self.assertTrue(fed_rows)
		self.assertEqual(fed_rows[0]["item_code"], ITEM_FED_MASC)
