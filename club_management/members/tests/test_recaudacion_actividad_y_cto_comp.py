"""Tests SDD+TDD: segmentación recaudación por actividad, totales colapsables/grupo y unificación CTO COMP.

Spec: `club_management/specs/recaudacion_actividad_y_cto_comp.md`
"""

from __future__ import annotations

import frappe
from frappe.utils import flt

from club_management.activities.services.gestion_actividades_panel import set_cuota_complementaria
from club_management.members.api.secretaria_workspace import (
	get_cobrabilidad,
	get_tendencia_recaudacion,
)
from club_management.members.services.cobranza_manual import (
	SALES_INVOICE_DOCTYPE,
	_campo_periodo_cobro,
	_campo_socio_en,
	_default_company,
	ensure_customer_for_socio,
	erpnext_cobranza_disponible,
	label_concepto_historial,
	registrar_cobro_manual,
	sync_saldo_deuda_socio,
)
from club_management.members.services.concepto_informe_label import (
	etiqueta_concepto_informe_desde_linea_si,
)
from club_management.members.services.recaudacion_por_concepto import (
	get_informe_recaudacion_por_concepto,
	get_recaudacion_por_concepto_report_data,
)
from club_management.members.services.secretaria_panel_kpis import (
	get_recaudacion_mes_payload,
	get_recaudacion_tendencia_payload,
)
from club_management.members.services.socio_transitions import cambiar_estado
from club_management.members.test_helpers import MembersTestCase, insert_socio, make_secretaria_user
from club_management.scripts.informe_concepto_cobranza import (
	canonicalizar_titulo_cuota_complementaria,
)


class TestUnificacionCuotaComplementaria(MembersTestCase):
	def test_canonicaliza_variantes_typos_y_periodos(self) -> None:
		casos = {
			"CTO COMP BASQUET TIRA A/B/FLEX (08/2026)": "CTO COMP BASQ TIRA A/B/FLEX",
			"CTO COMP BASQ TIRA A y B": "CTO COMP BASQ TIRA A/B/FLEX",
			"CTO COMP BASQUE TIRA A/B/FLEX": "CTO COMP BASQ TIRA A/B/FLEX",
			"CTO COMP BASQUET TIA A/B/FLEX": "CTO COMP BASQ TIRA A/B/FLEX",
			"CTO COMP BASQUET TIRA A/B/FLEZ (09/2026)": "CTO COMP BASQ TIRA A/B/FLEX",
			"CTO COMP BASQ/FEM": "CTO COMP BASQ ESC/FEM",
			"CTO COMP BASQUET ESC/FEM (08/2026)": "CTO COMP BASQ ESC/FEM",
			"CTO COMP BASQUET ESC (09/2026)": "CTO COMP BASQ ESC/FEM",
			"CTO COMP FUTBOL TABI/FAFI (08/2026)": "CTO COMP FUTBOL FAFI/TABI",
			"CTO COMP FUTBOL FAFI/TABI": "CTO COMP FUTBOL FAFI/TABI",
			"CTO COMP FUT ESC (08/2026)": "CTO COMP FUTBOL ESC",
			"CTO COMP FUTBOL ESC": "CTO COMP FUTBOL ESC",
			"CTO COMP PATIN INTEMERDIO (09/2026)": "CTO COMP PATIN INTERMEDIO",
			"CTO COMP PATIN AVANZADO  (09/2026)": "CTO COMP PATIN AVANZADO",
			"CTO COMP VOLEY  (09/2026)": "CTO COMP VOLEY",
		}
		for raw, esperado in casos.items():
			with self.subTest(raw=raw):
				self.assertEqual(canonicalizar_titulo_cuota_complementaria(raw), esperado)
				self.assertEqual(
					label_concepto_historial("ICDPE-CARGO-VARIOS", raw),
					esperado,
				)
				self.assertEqual(
					etiqueta_concepto_informe_desde_linea_si("ICDPE-CARGO-VARIOS", raw),
					esperado,
				)

	def test_cargo_socio_normaliza_titulo_cto_comp_al_guardar(self) -> None:
		socio = insert_socio(dni="99550001", email="cto.norm.cargo@example.com", categoria="Activo")
		cambiar_estado(socio.name, "Activo", motivo="Test CTO COMP")
		item_code = "ICDPE-CARGO-VARIOS-TEST-CTO"
		if not frappe.db.exists("Item", item_code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": item_code,
					"item_name": "Cargos varios test",
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services",
					"stock_uom": "Nos",
					"is_stock_item": 0,
				}
			).insert(ignore_permissions=True)

		cargo = frappe.get_doc(
			{
				"doctype": "Cargo Socio",
				"socio": socio.name,
				"titulo": "CTO COMP BASQUET TIRA A/B/FLEZ (09/2026) ",
				"tipo_cargo": "Otro",
				"modo_cobro": "Recurrente",
				"item": item_code,
				"monto": 7000,
				"fecha_desde": "2026-09-01",
				"fecha_hasta": "2026-12-31",
			}
		)
		cargo.insert(ignore_permissions=True)
		self.assertEqual(cargo.titulo, "CTO COMP BASQ TIRA A/B/FLEX")

	def test_set_cuota_complementaria_normaliza_titulo(self) -> None:
		act_name = "Test Act CTO Norm"
		if not frappe.db.exists("Actividad", act_name):
			frappe.get_doc(
				{
					"doctype": "Actividad",
					"titulo": act_name,
					"usa_grupos": 0,
				}
			).insert(ignore_permissions=True)
		res = set_cuota_complementaria(
			doctype="Actividad",
			name=act_name,
			monto=8400,
			titulo="CTO COMP FUTBOL TABI/FAFI ",
		)
		self.assertEqual(res["titulo"], "CTO COMP FUTBOL FAFI/TABI")
		self.assertEqual(
			frappe.db.get_value("Actividad", act_name, "titulo_cuota_complementaria"),
			"CTO COMP FUTBOL FAFI/TABI",
		)


class TestSegmentacionActividadDashboardYReporte(MembersTestCase):
	_REF_DATE = "2019-07-15"
	_DESDE = "2019-07-01"
	_HASTA = "2019-07-31"
	_PERIODO = "07/2019"

	def setUp(self) -> None:
		super().setUp()
		if not erpnext_cobranza_disponible():
			self.skipTest("ERPNext no instalado")
		from club_management.integrations.payment_ledger_postgres import apply_patch

		apply_patch()
		self._secretaria = make_secretaria_user("sec.seg.act@example.com")

	def _ensure_item(self, code: str, rate: float, *, item_name: str | None = None) -> str:
		if not frappe.db.exists("Item", code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": item_name or code,
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services",
					"stock_uom": "Nos",
					"is_stock_item": 0,
					"standard_rate": rate,
				}
			).insert(ignore_permissions=True)
		return code

	def _crear_si(self, socio_name: str, item_code: str, rate: float, *, description: str) -> str:
		campo = _campo_socio_en(SALES_INVOICE_DOCTYPE)
		campo_periodo = _campo_periodo_cobro()
		payload: dict = {
			"doctype": SALES_INVOICE_DOCTYPE,
			"customer": ensure_customer_for_socio(socio_name),
			"company": _default_company(),
			"posting_date": self._REF_DATE,
			"due_date": self._REF_DATE,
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
		inv = frappe.get_doc(payload)
		inv.insert(ignore_permissions=True)
		inv.submit()
		return inv.name

	def _ensure_actividad(self, titulo: str, *, item: str | None = None, usa_grupos: int = 0) -> str:
		if frappe.db.exists("Actividad", titulo):
			doc = frappe.get_doc("Actividad", titulo)
			if item:
				doc.item = item
			doc.usa_grupos = usa_grupos
			doc.save(ignore_permissions=True)
			return doc.name
		doc = frappe.get_doc(
			{
				"doctype": "Actividad",
				"titulo": titulo,
				"item": item,
				"usa_grupos": usa_grupos,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc.name

	def _ensure_grupo(
		self,
		actividad: str,
		titulo: str,
		*,
		item: str | None = None,
		cto_titulo: str | None = None,
	) -> str:
		existing = frappe.db.get_value(
			"Grupo Actividad",
			{"actividad": actividad, "titulo": titulo},
			"name",
		)
		if existing:
			doc = frappe.get_doc("Grupo Actividad", existing)
			doc.item = item
			doc.titulo_cuota_complementaria = cto_titulo or ""
			doc.save(ignore_permissions=True)
			return doc.name
		doc = frappe.get_doc(
			{
				"doctype": "Grupo Actividad",
				"actividad": actividad,
				"titulo": titulo,
				"item": item,
				"titulo_cuota_complementaria": cto_titulo or "",
			}
		)
		doc.insert(ignore_permissions=True)
		return doc.name

	def test_dashboard_segmenta_solo_y_sin_actividad(self) -> None:
		socio = insert_socio(dni="99550010", email="dash.seg@example.com", categoria="Activo")
		cambiar_estado(socio.name, "Activo", motivo="Test dashboard seg")

		item_cuota = self._ensure_item("ICDPE-CUOTA-SEG-TEST", 1000, item_name="Cuota Social Activo")
		item_colonia = self._ensure_item("ARANCEL-COLONIA-SEG", 5000, item_name="Arancel Colonia Seg")
		item_basquet = self._ensure_item("ARANCEL-BASQ-SEG", 2000, item_name="Arancel Basquet Seg")
		self._ensure_actividad("Colonia Seg Test", item=item_colonia)
		self._ensure_actividad("Basquet Seg Test", item=item_basquet)

		si_cuota = self._crear_si(socio.name, item_cuota, 1000, description="Cuota Social Activo")
		si_colonia = self._crear_si(socio.name, item_colonia, 5000, description="Arancel Colonia Seg")
		si_basquet = self._crear_si(socio.name, item_basquet, 2000, description="Arancel Basquet Seg")
		sync_saldo_deuda_socio(socio.name)

		frappe.set_user(self._secretaria)
		try:
			registrar_cobro_manual(socio.name, si_cuota, mode_of_payment="Cash", posting_date=self._REF_DATE)
			registrar_cobro_manual(socio.name, si_colonia, mode_of_payment="Cash", posting_date=self._REF_DATE)
			# Basquet queda emitido pero impago para verificar emitido vs recaudado
			total = get_recaudacion_mes_payload(reference_date=self._REF_DATE)
			solo_colonia = get_recaudacion_mes_payload(
				reference_date=self._REF_DATE,
				actividad="Colonia Seg Test",
				actividad_modo="solo",
			)
			sin_colonia = get_recaudacion_mes_payload(
				reference_date=self._REF_DATE,
				actividad="Colonia Seg Test",
				actividad_modo="excluir",
			)

			tend_solo = get_recaudacion_tendencia_payload(
				reference_date=self._REF_DATE,
				vista="total",
				actividad="Colonia Seg Test",
				actividad_modo="solo",
			)
			tend_sin = get_recaudacion_tendencia_payload(
				reference_date=self._REF_DATE,
				vista="total",
				actividad="Colonia Seg Test",
				actividad_modo="excluir",
			)
		finally:
			frappe.set_user("Administrator")

		self.assertIn("Colonia Seg Test", total.get("actividades_disponibles") or [])
		self.assertAlmostEqual(flt(total["total"]["emitido"]), 8000.0)
		self.assertAlmostEqual(flt(total["total"]["recaudado"]), 6000.0)

		self.assertAlmostEqual(flt(solo_colonia["total"]["emitido"]), 5000.0)
		self.assertAlmostEqual(flt(solo_colonia["total"]["recaudado"]), 5000.0)

		self.assertAlmostEqual(flt(sin_colonia["total"]["emitido"]), 3000.0)
		self.assertAlmostEqual(flt(sin_colonia["total"]["recaudado"]), 1000.0)

		self.assertAlmostEqual(flt(tend_solo["resumen"]["emitido"]), 5000.0)
		self.assertAlmostEqual(flt(tend_solo["resumen"]["recaudado"]), 5000.0)

		self.assertAlmostEqual(flt(tend_sin["resumen"]["emitido"]), 3000.0)
		self.assertAlmostEqual(flt(tend_sin["resumen"]["recaudado"]), 1000.0)

		# Selector múltiple: actividades + incluir_sin_actividad
		frappe.set_user(self._secretaria)
		try:
			multi_solo_colonia = get_recaudacion_mes_payload(
				reference_date=self._REF_DATE,
				actividades=["Colonia Seg Test"],
				incluir_sin_actividad=False,
			)
			multi_sin_colonia = get_recaudacion_mes_payload(
				reference_date=self._REF_DATE,
				actividades=["Basquet Seg Test"],
				incluir_sin_actividad=True,
			)
			multi_dos_acts = get_recaudacion_tendencia_payload(
				reference_date=self._REF_DATE,
				vista="total",
				actividades=["Colonia Seg Test", "Basquet Seg Test"],
				incluir_sin_actividad=False,
			)
		finally:
			frappe.set_user("Administrator")

		self.assertAlmostEqual(flt(multi_solo_colonia["total"]["emitido"]), 5000.0)
		self.assertAlmostEqual(flt(multi_solo_colonia["total"]["recaudado"]), 5000.0)
		self.assertAlmostEqual(flt(multi_sin_colonia["total"]["emitido"]), 3000.0)
		self.assertAlmostEqual(flt(multi_sin_colonia["total"]["recaudado"]), 1000.0)
		self.assertAlmostEqual(flt(multi_dos_acts["resumen"]["emitido"]), 7000.0)
		self.assertAlmostEqual(flt(multi_dos_acts["resumen"]["recaudado"]), 5000.0)

	def test_dashboard_endpoints_rechazan_guest(self) -> None:
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				get_cobrabilidad(
					cobrabilidad_reference_date=self._REF_DATE,
					actividad="Colonia Seg Test",
					actividad_modo="solo",
				)
			with self.assertRaises(frappe.PermissionError):
				get_tendencia_recaudacion(
					tendencia_reference_date=self._REF_DATE,
					vista="total",
					actividad="Colonia Seg Test",
					actividad_modo="excluir",
				)
		finally:
			frappe.set_user("Administrator")

	def test_reporte_cobranza_filtro_grupo_y_totales_colapsables_por_actividad(self) -> None:
		socio = insert_socio(dni="99550020", email="rep.grupo@example.com", categoria="Activo")
		cambiar_estado(socio.name, "Activo", motivo="Test reporte grupo")

		item_cuota = self._ensure_item("ICDPE-CUOTA-GRP-TEST", 1000, item_name="Cuota Social Activo")
		item_grp_a = self._ensure_item("ARANCEL-GRP-A-TEST", 2500, item_name="Arancel Grupo A")
		item_grp_b = self._ensure_item("ARANCEL-GRP-B-TEST", 3500, item_name="Arancel Grupo B")
		item_cto = self._ensure_item("ICDPE-CARGO-GRP-TEST", 1500, item_name="Cargos varios")

		act = self._ensure_actividad("Deporte Grupos Test", usa_grupos=1)
		grp_a = self._ensure_grupo(
			act,
			"Tira A Test",
			item=item_grp_a,
			cto_titulo="CTO COMP DEPORTE TIRA A",
		)
		self._ensure_grupo(act, "Tira B Test", item=item_grp_b)

		si_cuota = self._crear_si(socio.name, item_cuota, 1000, description="Cuota Social Activo")
		si_a = self._crear_si(socio.name, item_grp_a, 2500, description="Arancel Grupo A")
		si_cto_a = self._crear_si(socio.name, item_cto, 1500, description="CTO COMP DEPORTE TIRA A (07/2019)")
		si_b = self._crear_si(socio.name, item_grp_b, 3500, description="Arancel Grupo B")
		sync_saldo_deuda_socio(socio.name)

		frappe.set_user(self._secretaria)
		try:
			for si in (si_cuota, si_a, si_cto_a, si_b):
				registrar_cobro_manual(socio.name, si, mode_of_payment="Cash", posting_date=self._REF_DATE)

			base = {"fecha_desde": self._DESDE, "fecha_hasta": self._HASTA}
			solo_grp_a = get_informe_recaudacion_por_concepto({**base, "grupos": [grp_a]})
			report_rows = get_recaudacion_por_concepto_report_data(base)
		finally:
			frappe.set_user("Administrator")

		# Filtro por grupo: solo arancel Grupo A (2500) + CTO COMP Grupo A (1500) = 4000
		self.assertAlmostEqual(flt(solo_grp_a["total"]), 4000.0)
		conceptos_a = {row["concepto"] for row in solo_grp_a["por_concepto"]}
		self.assertEqual(conceptos_a, {"Arancel Grupo A", "CTO COMP DEPORTE TIRA A"})

		# Filas de totales colapsables por actividad (indent 0 para actividad, indent 1 para concepto)
		totales_padres = [r for r in report_rows if r.get("is_total_group")]
		by_label = {r["concepto_informe"]: r for r in totales_padres}
		self.assertIn("Deporte Grupos Test", by_label)
		self.assertEqual(by_label["Deporte Grupos Test"]["indent"], 0)
		self.assertAlmostEqual(flt(by_label["Deporte Grupos Test"]["paid_amount"]), 7500.0)

		self.assertIn("Cuotas sociales", by_label)
		self.assertAlmostEqual(flt(by_label["Cuotas sociales"]["paid_amount"]), 1000.0)

		hijos = [r for r in report_rows if r.get("indent") == 1]
		self.assertTrue(any("Arancel Grupo A" in r["concepto_informe"] for r in hijos))
		self.assertTrue(any("CTO COMP DEPORTE TIRA A" in r["concepto_informe"] for r in hijos))

		# Selección múltiple de Tipo (agrupacion) y Medio de pago
		frappe.set_user(self._secretaria)
		try:
			multi_tipo = get_informe_recaudacion_por_concepto(
				{**base, "agrupacion": ["Cuota", "CTO COMP"], "medio_pago": ["Cash"]}
			)
		finally:
			frappe.set_user("Administrator")
		self.assertAlmostEqual(flt(multi_tipo["total"]), 2500.0)
		self.assertEqual(
			{row["concepto"] for row in multi_tipo["por_concepto"]},
			{"CUOTA SOCIAL ACTIVO", "CTO COMP DEPORTE TIRA A"},
		)

	def test_filtro_actividades_y_tipo_controlan_cuotas_y_otros(self) -> None:
		"""Tipo vacío + actividades = incluye cuotas/otros; Tipo Arancel = solo la actividad."""
		socio = insert_socio(dni="99550025", email="rep.sin.colonia@example.com", categoria="Activo")
		cambiar_estado(socio.name, "Activo", motivo="Test sin colonia informe")

		item_cuota = self._ensure_item("ICDPE-CUOTA-SINCOL-TEST", 1000, item_name="Cuota Social Activo")
		item_basquet = self._ensure_item("ARANCEL-BASQ-SINCOL", 2000, item_name="Arancel Basquet SinCol")
		item_colonia = self._ensure_item("ARANCEL-COL-SINCOL", 5000, item_name="Arancel Colonia SinCol")
		item_otro = self._ensure_item("ICDPE-OTRO-SINCOL", 300, item_name="Cargo varios SinCol")

		self._ensure_actividad("Basquet SinCol Test", item=item_basquet)
		self._ensure_actividad("Colonia SinCol Test", item=item_colonia)

		si_cuota = self._crear_si(socio.name, item_cuota, 1000, description="Cuota Social Activo")
		si_basquet = self._crear_si(socio.name, item_basquet, 2000, description="Arancel Basquet SinCol")
		si_colonia = self._crear_si(socio.name, item_colonia, 5000, description="Arancel Colonia SinCol")
		si_otro = self._crear_si(socio.name, item_otro, 300, description="Aporte extraordinario")
		sync_saldo_deuda_socio(socio.name)

		frappe.set_user(self._secretaria)
		try:
			for si in (si_cuota, si_basquet, si_colonia, si_otro):
				registrar_cobro_manual(socio.name, si, mode_of_payment="Cash", posting_date=self._REF_DATE)

			base = {"fecha_desde": self._DESDE, "fecha_hasta": self._HASTA}
			completo = get_informe_recaudacion_por_concepto(base)
			# Sin Colonia: Basquet + Tipo vacío → cuotas/otros incluidos
			sin_colonia = get_informe_recaudacion_por_concepto(
				{**base, "actividades": ["Basquet SinCol Test"]}
			)
			# Solo arancel de Basquet: Tipo Arancel (embebe “sin cuotas/otros” en Tipo)
			solo_arancel = get_informe_recaudacion_por_concepto(
				{
					**base,
					"actividades": ["Basquet SinCol Test"],
					"agrupacion": ["Arancel"],
				}
			)
		finally:
			frappe.set_user("Administrator")

		# Total sin Colonia = completo − arancel Colonia (5000); incluye cuota, otros y mora si hubo.
		self.assertAlmostEqual(flt(sin_colonia["total"]), flt(completo["total"]) - 5000.0)
		conceptos_sin = {row["concepto"] for row in sin_colonia["por_concepto"]}
		self.assertIn("CUOTA SOCIAL ACTIVO", conceptos_sin)
		self.assertIn("Arancel Basquet SinCol", conceptos_sin)
		self.assertIn("Cargo varios SinCol", conceptos_sin)
		self.assertFalse(any("Colonia" in c for c in conceptos_sin))
		self.assertGreater(flt(sin_colonia["total"]), 2000.0)

		self.assertAlmostEqual(flt(solo_arancel["total"]), 2000.0)
		self.assertEqual(
			{row["concepto"] for row in solo_arancel["por_concepto"]},
			{"Arancel Basquet SinCol"},
		)

	def test_colonia_temporada_sin_item_en_actividad_se_vincula_por_paquetes(self) -> None:
		socio = insert_socio(dni="99550030", email="colonia.temp@example.com", categoria="Activo")
		cambiar_estado(socio.name, "Activo", motivo="Test colonia temporada")

		act_titulo = "Colonia Test Temp 2026-2027"
		if not frappe.db.exists("Actividad", act_titulo):
			frappe.get_doc(
				{
					"doctype": "Actividad",
					"titulo": act_titulo,
					"usa_grupos": 1,
					"es_temporada": 1,
					"fecha_inicio": "2026-12-01",
					"fecha_fin": "2027-02-28",
				}
			).insert(ignore_permissions=True)
		grp_jc_ns = self._ensure_grupo(act_titulo, "Jornada Completa / No Socio", item=None)
		item_paquete = self._ensure_item(
			"ICDPE-COLONIA-TEST-DIC-JC-NS-SEM3",
			90000,
			item_name="COLONIA TEST TEMP 2026-2027 - DICIEMBRE 2026 - JORNADA COMPLETA - NO SOCIO - SEM3",
		)
		si_col = self._crear_si(
			socio.name,
			item_paquete,
			90000,
			description="COLONIA TEST TEMP 2026-2027 - DICIEMBRE 2026 - JORNADA COMPLETA - NO SOCIO - SEM3",
		)
		sync_saldo_deuda_socio(socio.name)

		frappe.set_user(self._secretaria)
		try:
			registrar_cobro_manual(socio.name, si_col, mode_of_payment="Cash", posting_date=self._REF_DATE)
			por_act = get_informe_recaudacion_por_concepto(
				{"fecha_desde": self._DESDE, "fecha_hasta": self._HASTA, "actividades": [act_titulo]}
			)
			por_grp = get_informe_recaudacion_por_concepto(
				{"fecha_desde": self._DESDE, "fecha_hasta": self._HASTA, "grupos": [grp_jc_ns]}
			)
			dash = get_recaudacion_mes_payload(
				reference_date=self._REF_DATE,
				actividades=[act_titulo],
				incluir_sin_actividad=False,
			)
		finally:
			frappe.set_user("Administrator")

		self.assertAlmostEqual(flt(por_act["total"]), 90000.0)
		self.assertAlmostEqual(flt(por_grp["total"]), 90000.0)
		self.assertAlmostEqual(flt(dash["total"]["recaudado"]), 90000.0)
		self.assertAlmostEqual(flt(dash["aranceles"]["recaudado"]), 90000.0)

		# Colonia es Arancel de actividad (no "Otro"): aparece con filtro Tipo=Arancel
		# y en totales bajo la Actividad, no en "Otros conceptos".
		from club_management.members.services.concepto_informe_label import agrupacion_tipo_concepto

		self.assertEqual(
			agrupacion_tipo_concepto(
				"COLONIA TEST TEMP 2026-2027 - DICIEMBRE 2026 - JORNADA COMPLETA - NO SOCIO - SEM3"
			),
			"Arancel",
		)
		frappe.set_user(self._secretaria)
		try:
			solo_arancel = get_informe_recaudacion_por_concepto(
				{
					"fecha_desde": self._DESDE,
					"fecha_hasta": self._HASTA,
					"agrupacion": ["Arancel"],
				}
			)
			report_rows = get_recaudacion_por_concepto_report_data(
				{"fecha_desde": self._DESDE, "fecha_hasta": self._HASTA}
			)
		finally:
			frappe.set_user("Administrator")
		self.assertAlmostEqual(flt(solo_arancel["total"]), 90000.0)
		self.assertTrue(
			any(
				r.get("actividad") == act_titulo and flt(r.get("paid_amount")) == 90000.0
				for r in solo_arancel["lineas"]
			)
		)
		padres = {r["concepto_informe"]: r for r in report_rows if r.get("is_total_group")}
		self.assertIn(act_titulo, padres)
		self.assertAlmostEqual(flt(padres[act_titulo]["paid_amount"]), 90000.0)
		self.assertFalse(
			any(
				"COLONIA" in (r.get("concepto_informe") or "").upper() and not (r.get("actividad") or "")
				for r in solo_arancel["lineas"]
			)
		)

	def test_gimnasio_discrimina_socio_no_socio_hora_y_quincena(self) -> None:
		from club_management.activities.data.otras_actividades_aranceles_icdpe import (
			ITEM_GYM_ENTRENAMIENTO_HORA_NO_SOCIO,
			ITEM_GYM_QUINCENA_NO_SOCIO,
		)

		socio = insert_socio(dni="99550040", email="gym.pases@example.com", categoria="Activo")
		cambiar_estado(socio.name, "Activo", motivo="Test gym pases")
		self._ensure_actividad("Gimnasio Fitness", item="ICDPE-GYM-PASE-LIBRE-SOCIO")
		item_hora = self._ensure_item(
			ITEM_GYM_ENTRENAMIENTO_HORA_NO_SOCIO,
			5000,
			item_name="GIMNASIO FITNESS - ENTRENAMIENTO POR HORA NO SOCIO",
		)
		item_quincena = self._ensure_item(
			ITEM_GYM_QUINCENA_NO_SOCIO,
			31000,
			item_name="GIMNASIO FITNESS - QUINCENA NO SOCIO",
		)
		si_hora = self._crear_si(
			socio.name,
			item_hora,
			5000,
			description="Entrenamiento por hora gimnasio (07/2019)",
		)
		si_quincena = self._crear_si(
			socio.name,
			item_quincena,
			31000,
			description="Quincena gimnasio (07/2019)",
		)
		sync_saldo_deuda_socio(socio.name)

		frappe.set_user(self._secretaria)
		try:
			for si in (si_hora, si_quincena):
				registrar_cobro_manual(socio.name, si, mode_of_payment="Cash", posting_date=self._REF_DATE)
			informe = get_informe_recaudacion_por_concepto(
				{
					"fecha_desde": self._DESDE,
					"fecha_hasta": self._HASTA,
					"actividades": ["Gimnasio Fitness"],
				}
			)
		finally:
			frappe.set_user("Administrator")

		self.assertAlmostEqual(flt(informe["total"]), 36000.0)
		by_concepto = {r["concepto"]: flt(r["total"]) for r in informe["por_concepto"]}
		self.assertAlmostEqual(
			by_concepto.get("GIMNASIO FITNESS - ENTRENAMIENTO POR HORA NO SOCIO", 0), 5000.0
		)
		self.assertAlmostEqual(
			by_concepto.get("GIMNASIO FITNESS - QUINCENA NO SOCIO", 0), 31000.0
		)
