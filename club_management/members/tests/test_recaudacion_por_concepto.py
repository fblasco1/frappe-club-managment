"""Tests: informe Recaudación por concepto.

Spec: `club_management/specs/informe_rendicion_cobranza_secretaria.md` (fase 2)
"""

from __future__ import annotations

import frappe
from frappe.utils import flt

from club_management.integrations.payment_ledger_postgres import apply_patch
from club_management.members.services.cobranza_manual import (
	SALES_INVOICE_DOCTYPE,
	_campo_periodo_cobro,
	_campo_socio_en,
	erpnext_cobranza_disponible,
	format_periodo_cobro,
	registrar_cobro_manual,
	sync_saldo_deuda_socio,
)
from club_management.members.services.cuotas_sociales_setup import sync_cuotas_sociales_club
from club_management.members.services.recaudacion_por_concepto import (
	VISTA_PAGOS_DIA,
	get_informe_recaudacion_por_concepto,
	get_recaudacion_por_concepto_report_data,
	get_recaudacion_por_concepto_report_summary,
	get_recaudacion_unificada_report_columns,
)
from club_management.members.services.socio_transitions import cambiar_estado
from club_management.members.setup.inicio_workspace import CLUB_DESK_REPORTS
from club_management.members.test_helpers import MembersTestCase, insert_socio, make_secretaria_user


class TestRecaudacionPorConcepto(MembersTestCase):
	_DESDE = "2020-04-01"
	_HASTA = "2020-04-30"
	_DIA_COBRO = "2020-04-05"
	_PERIODO = "04/2020"

	def setUp(self) -> None:
		super().setUp()
		if not erpnext_cobranza_disponible():
			self.skipTest("ERPNext Sales Invoice no instalado")
		apply_patch()
		self._secretaria = make_secretaria_user("secretaria.rec.concepto@example.com")
		sync_cuotas_sociales_club()
		settings = frappe.get_single("Club Settings")
		if not settings.company:
			company = frappe.db.get_value("Company", {}, "name")
			if company:
				settings.company = company
				settings.save(ignore_permissions=True)

	def _ensure_item(self, code: str, rate: float, *, item_name: str | None = None) -> str:
		if not frappe.db.exists("Item", code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": item_name or code,
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name")
					or "Products",
					"stock_uom": "Nos",
					"is_sales_item": 1,
					"is_stock_item": 0,
					"standard_rate": rate,
				}
			).insert(ignore_permissions=True)
		elif item_name:
			frappe.db.set_value("Item", code, "item_name", item_name, update_modified=False)
		return code

	def _crear_si(
		self,
		socio_name: str,
		item_code: str,
		rate: float,
		*,
		description: str,
	) -> str:
		from club_management.members.services.cobranza_manual import (
			_default_company,
			ensure_customer_for_socio,
		)

		campo = _campo_socio_en(SALES_INVOICE_DOCTYPE)
		campo_periodo = _campo_periodo_cobro()
		customer = ensure_customer_for_socio(socio_name)
		payload: dict = {
			"doctype": SALES_INVOICE_DOCTYPE,
			"customer": customer,
			"company": _default_company(),
			"posting_date": self._DIA_COBRO,
			"due_date": self._DIA_COBRO,
			"set_posting_time": 1,
			campo: socio_name,
			"items": [
				{
					"item_code": item_code,
					"qty": 1,
					"rate": rate,
					"description": description,
				}
			],
		}
		if campo_periodo:
			payload[campo_periodo] = self._PERIODO
		doc = frappe.get_doc(payload)
		doc.insert(ignore_permissions=True)
		doc.submit()
		return doc.name

	def test_reporte_en_listado_gestion_socios(self) -> None:
		self.assertIn("Cobranza por fechas", CLUB_DESK_REPORTS)
		self.assertNotIn("Recaudacion por concepto", CLUB_DESK_REPORTS)
		self.assertNotIn("Pagos del dia", CLUB_DESK_REPORTS)

	def test_vista_pagos_del_dia_usa_columnas_diarias(self) -> None:
		rendicion_cols = get_recaudacion_unificada_report_columns({"vista": "Rendición por concepto"})
		pagos_cols = get_recaudacion_unificada_report_columns({"vista": VISTA_PAGOS_DIA})
		self.assertEqual(rendicion_cols[0]["fieldname"], "concepto_informe")
		self.assertEqual(pagos_cols[0]["fieldname"], "socio_label")

	def test_recaudacion_por_concepto_informe_y_totales(self) -> None:
		socio = insert_socio(
			dni="99440001",
			email="rec.concepto@example.com",
			categoria="Activo",
		)
		cambiar_estado(socio.name, "Activo", motivo="Test recaudación concepto")
		item_cuota = self._ensure_item(
			"ICDPE-CUOTA-SOCIAL",
			31000,
			item_name="Cuota Social Activo",
		)
		item_arancel = self._ensure_item("ICDPE-BASQUET-ESCUELITA", 24150, item_name="Básquet Escuelita")
		si_c = self._crear_si(
			socio.name,
			item_cuota,
			31000,
			description="Cuota Social Activo 04/2020",
		)
		si_a = self._crear_si(
			socio.name,
			item_arancel,
			24150,
			description="Adicional Basquet Escuelita",
		)
		sync_saldo_deuda_socio(socio.name)
		total_c = flt(frappe.db.get_value(SALES_INVOICE_DOCTYPE, si_c, "outstanding_amount"))
		total_a = flt(frappe.db.get_value(SALES_INVOICE_DOCTYPE, si_a, "outstanding_amount"))

		frappe.set_user(self._secretaria)
		try:
			registrar_cobro_manual(
				socio.name,
				si_c,
				mode_of_payment="Cash",
				posting_date=self._DIA_COBRO,
			)
			registrar_cobro_manual(
				socio.name,
				si_a,
				mode_of_payment="Wire Transfer",
				posting_date=self._DIA_COBRO,
			)
			filters = {"fecha_desde": self._DESDE, "fecha_hasta": self._HASTA}
			informe = get_informe_recaudacion_por_concepto(filters)
			summary = get_recaudacion_por_concepto_report_summary(filters)
			data = get_recaudacion_por_concepto_report_data(filters)
		finally:
			frappe.set_user("Administrator")

		self.assertAlmostEqual(flt(informe["total"]), total_c + total_a)
		por_concepto = {row["concepto"]: flt(row["total"]) for row in informe["por_concepto"]}
		self.assertAlmostEqual(por_concepto.get("CUOTA SOCIAL ACTIVO", 0), total_c)
		self.assertAlmostEqual(por_concepto.get("Básquet Escuelita", 0), total_a)
		self.assertAlmostEqual(
			sum(flt(row["total"]) for row in informe["por_concepto"]),
			flt(informe["total"]),
		)

		conceptos_linea = {row["concepto_informe"] for row in informe["lineas"]}
		self.assertIn("CUOTA SOCIAL ACTIVO", conceptos_linea)
		self.assertIn("Básquet Escuelita", conceptos_linea)

		summary_labels = [row["label"] for row in summary]
		self.assertEqual(summary_labels[0], "Total recaudado")
		self.assertTrue(
			any("Total CUOTA SOCIAL ACTIVO" in str(row.get("concepto_informe") or "") for row in data)
		)

	def test_filtro_solo_cuotas_sociales(self) -> None:
		socio = insert_socio(dni="99440002", email="rec.solo.cuota@example.com", categoria="Menor")
		cambiar_estado(socio.name, "Activo", motivo="Test solo cuota")
		item_cuota = self._ensure_item(
			"ICDPE-CUOTA-SOCIAL-MENOR-TEST",
			28500,
			item_name="Cuota Social Menor",
		)
		item_arancel = self._ensure_item("ICDPE-TEST-ARANCEL-REC", 5000)
		si_c = self._crear_si(socio.name, item_cuota, 28500, description="Cuota Social Menor")
		si_a = self._crear_si(socio.name, item_arancel, 5000, description="Arancel test")
		sync_saldo_deuda_socio(socio.name)
		total_c = flt(frappe.db.get_value(SALES_INVOICE_DOCTYPE, si_c, "outstanding_amount"))

		frappe.set_user(self._secretaria)
		try:
			registrar_cobro_manual(
				socio.name,
				si_c,
				mode_of_payment="Cash",
				posting_date=self._DIA_COBRO,
			)
			registrar_cobro_manual(
				socio.name,
				si_a,
				mode_of_payment="Cash",
				posting_date=self._DIA_COBRO,
			)
			informe = get_informe_recaudacion_por_concepto(
				{
					"fecha_desde": self._DESDE,
					"fecha_hasta": self._HASTA,
					"solo_cuotas_sociales": 1,
				}
			)
		finally:
			frappe.set_user("Administrator")

		self.assertAlmostEqual(flt(informe["total"]), total_c)
		conceptos = {row["concepto_informe"] for row in informe["lineas"]}
		self.assertIn("CUOTA SOCIAL MENOR", conceptos)
		self.assertFalse(any("Arancel" in c for c in conceptos))

	def test_si_mixta_imputa_por_concepto_pe_no_prorratea(self) -> None:
		from club_management.members.services.cobranza_manual import (
			_campo_periodo_cobro,
			_default_company,
			ensure_customer_for_socio,
			registrar_cobro_parcial_factura,
		)

		socio = insert_socio(dni="99440004", email="rec.mixta@example.com", categoria="Menor")
		cambiar_estado(socio.name, "Activo", motivo="Test SI mixta recaudación")
		item_cuota = self._ensure_item(
			"ICDPE-CUOTA-SOCIAL",
			28500,
			item_name="Cuota Social Menor",
		)
		item_arancel = self._ensure_item("ICDPE-VOLEY-FEDERADO", 24150, item_name="Voley federado")
		campo = _campo_socio_en(SALES_INVOICE_DOCTYPE)
		campo_periodo = _campo_periodo_cobro()
		payload: dict = {
			"doctype": SALES_INVOICE_DOCTYPE,
			"customer": ensure_customer_for_socio(socio.name),
			"company": _default_company(),
			"posting_date": self._DIA_COBRO,
			"due_date": self._DIA_COBRO,
			"set_posting_time": 1,
			campo: socio.name,
			"items": [
				{"item_code": item_cuota, "qty": 1, "rate": 28500, "description": "Cuota social"},
				{"item_code": item_arancel, "qty": 1, "rate": 24150, "description": "Adicional Voley Menor"},
			],
		}
		if campo_periodo:
			payload[campo_periodo] = self._PERIODO
		invoice = frappe.get_doc(payload)
		invoice.insert(ignore_permissions=True)
		invoice.submit()

		frappe.set_user(self._secretaria)
		try:
			registrar_cobro_parcial_factura(
				socio.name,
				invoice.name,
				28500,
				mode_of_payment="Cash",
				posting_date=self._DIA_COBRO,
				reference_no="INF-1-99440004-04/2020-28500.0-Cuota Social Menor",
			)
			informe = get_informe_recaudacion_por_concepto(
				{"fecha_desde": self._DESDE, "fecha_hasta": self._HASTA}
			)
		finally:
			frappe.set_user("Administrator")

		por_concepto = {row["concepto"]: flt(row["total"]) for row in informe["por_concepto"]}
		self.assertAlmostEqual(por_concepto.get("CUOTA SOCIAL MENOR", 0), 28500.0)
		self.assertAlmostEqual(por_concepto.get("Adicional Voley Menor", 0), 0.0)

	def test_filtro_periodo_cobro(self) -> None:
		socio = insert_socio(dni="99440003", email="rec.periodo@example.com")
		cambiar_estado(socio.name, "Activo", motivo="Test período")
		item = self._ensure_item("ICDPE-CUOTA-SOCIAL-PER", 1000)
		si = self._crear_si(socio.name, item, 1000, description="Cuota social")
		sync_saldo_deuda_socio(socio.name)

		frappe.set_user(self._secretaria)
		try:
			registrar_cobro_manual(
				socio.name,
				si,
				mode_of_payment="Cash",
				posting_date=self._DIA_COBRO,
			)
			ok = get_informe_recaudacion_por_concepto(
				{
					"fecha_desde": self._DESDE,
					"fecha_hasta": self._HASTA,
					"periodo_cobro": self._PERIODO,
				}
			)
			vacio = get_informe_recaudacion_por_concepto(
				{
					"fecha_desde": self._DESDE,
					"fecha_hasta": self._HASTA,
					"periodo_cobro": format_periodo_cobro("2020-05-01"),
				}
			)
		finally:
			frappe.set_user("Administrator")

		self.assertAlmostEqual(flt(ok["total"]), 1000.0)
		self.assertAlmostEqual(flt(vacio["total"]), 0.0)

	def test_filtro_actividades_arancel_y_cto_comp(self) -> None:
		self._DESDE = "2019-11-01"
		self._HASTA = "2019-11-30"
		self._DIA_COBRO = "2019-11-15"
		self._PERIODO = "11/2019"
		socio = insert_socio(dni="99440091", email="rec.act.filtro@example.com", categoria="Activo")
		cambiar_estado(socio.name, "Activo", motivo="Test filtro actividades")
		item_cuota = self._ensure_item("ICDPE-CUOTA-FILTRO-ACT", 1000, item_name="Cuota Social Activo")
		item_basquet = self._ensure_item("ARANCEL-FILTRO-BASQUET", 2000, item_name="Arancel Filtro Basquet")
		item_voley = self._ensure_item("ARANCEL-FILTRO-VOLEY", 3000, item_name="Arancel Filtro Voley")
		item_cto = self._ensure_item("ICDPE-CARGO-FILTRO-ACT", 4000, item_name="Cargo varios filtro")
		self._upsert_actividad("Filtro Cobranza Basquet", item_basquet, "CTO COMP FILTRO BASQUET")
		self._upsert_actividad("Filtro Cobranza Voley", item_voley, "")

		si_cuota = self._crear_si(socio.name, item_cuota, 1000, description="Cuota Social Activo")
		si_basquet = self._crear_si(socio.name, item_basquet, 2000, description="Arancel Filtro Basquet")
		si_voley = self._crear_si(socio.name, item_voley, 3000, description="Arancel Filtro Voley")
		si_cto = self._crear_si(socio.name, item_cto, 4000, description="CTO COMP FILTRO BASQUET")
		sync_saldo_deuda_socio(socio.name)

		frappe.set_user(self._secretaria)
		try:
			for si in (si_cuota, si_basquet, si_voley, si_cto):
				registrar_cobro_manual(
					socio.name,
					si,
					mode_of_payment="Cash",
					posting_date=self._DIA_COBRO,
				)
			base = {
				"fecha_desde": self._DESDE,
				"fecha_hasta": self._HASTA,
			}
			todo = get_informe_recaudacion_por_concepto(base)
			# Solo conceptos de la actividad (sin cuotas/otros): apagar incluir_sin_actividad
			solo_basquet = get_informe_recaudacion_por_concepto(
				{
					**base,
					"actividades": ["Filtro Cobranza Basquet"],
					"incluir_sin_actividad": 0,
				}
			)
			basquet_con_sin_act = get_informe_recaudacion_por_concepto(
				{**base, "actividades": ["Filtro Cobranza Basquet"]}
			)
		finally:
			frappe.set_user("Administrator")

		todo_conceptos = {row["concepto_informe"] for row in todo["lineas"]}
		self.assertIn("CUOTA SOCIAL ACTIVO", todo_conceptos)
		self.assertIn("Arancel Filtro Basquet", todo_conceptos)
		self.assertIn("Arancel Filtro Voley", todo_conceptos)
		self.assertIn("CTO COMP FILTRO BASQUET", todo_conceptos)
		self.assertAlmostEqual(flt(solo_basquet["total"]), 6000.0)
		conceptos = {row["concepto_informe"] for row in solo_basquet["lineas"]}
		self.assertIn("Arancel Filtro Basquet", conceptos)
		self.assertIn("CTO COMP FILTRO BASQUET", conceptos)
		self.assertNotIn("Arancel Filtro Voley", conceptos)
		self.assertFalse(any("CUOTA SOCIAL" in concepto for concepto in conceptos))
		self.assertEqual(solo_basquet["actividades"], ["Filtro Cobranza Basquet"])

		# Default incluir_sin_actividad: conserva cuotas / mora y excluye Voley
		conceptos_def = {row["concepto_informe"] for row in basquet_con_sin_act["lineas"]}
		self.assertIn("CUOTA SOCIAL ACTIVO", conceptos_def)
		self.assertIn("Arancel Filtro Basquet", conceptos_def)
		self.assertNotIn("Arancel Filtro Voley", conceptos_def)
		self.assertGreater(flt(basquet_con_sin_act["total"]), 6000.0)

	def _upsert_actividad(self, titulo: str, item: str, cto: str) -> str:
		if frappe.db.exists("Actividad", titulo):
			doc = frappe.get_doc("Actividad", titulo)
			doc.item = item
			doc.titulo_cuota_complementaria = cto
			doc.habilitada = 1
			doc.save(ignore_permissions=True)
			return doc.name
		doc = frappe.get_doc(
			{
				"doctype": "Actividad",
				"titulo": titulo,
				"habilitada": 1,
				"usa_grupos": 0,
				"item": item,
				"titulo_cuota_complementaria": cto,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc.name
