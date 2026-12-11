"""Colonia de temporada — alta, inscripción y cobro (spec colonia_temporada.md)."""

from __future__ import annotations

import frappe
from frappe.utils import add_months, flt, today

from club_management.activities.data.colonia_verano_aranceles import (
	EDICION_TITULO,
	FECHA_FIN,
	FECHA_INICIO,
	PERIODO_DICIEMBRE,
	PERIODO_ENERO,
	PAQUETE_MES,
	PAQUETE_SEM5,
)
from club_management.activities.services.colonia_temporada import (
	_crear_edicion_colonia_core,
	cobrar_paquete_colonia,
	crear_edicion_colonia,
	monto_paquete_colonia,
)
from club_management.members.doctype.socio.socio import CATEGORIA_NO_SOCIO
from club_management.members.services.cobranza_manual import (
	build_invoice_items_for_socio,
	erpnext_cobranza_disponible,
)
from club_management.members.services.cuotas_sociales_setup import sync_cuotas_sociales_club
from club_management.members.services.socio_transitions import cambiar_estado
from club_management.members.test_helpers import (
	MembersTestCase,
	insert_grupo_familiar_solo_socio,
	insert_socio,
)

GRUPO_MT_NS = f"{EDICION_TITULO} / Mañana o Tarde / No Socio"
GRUPO_MT_S = f"{EDICION_TITULO} / Mañana o Tarde / Socio"
GRUPO_JC_S = f"{EDICION_TITULO} / Jornada Completa / Socio"


class TestColoniaTemporada(MembersTestCase):
	def setUp(self) -> None:
		super().setUp()
		from club_management.activities.services.colonia_temporada import (
			ensure_seed_colonia_verano_2026_2027,
			sync_items_colonia_verano,
		)

		seeded = ensure_seed_colonia_verano_2026_2027()
		sync_items_colonia_verano()
		grupos = frappe.get_all(
			"Grupo Actividad",
			filters={"actividad": EDICION_TITULO},
			fields=["name", "titulo", "condicion_socio"],
			order_by="orden asc",
		)
		self.edicion = {
			"name": EDICION_TITULO,
			"grupos": grupos,
			"created": seeded.get("created"),
		}
		if erpnext_cobranza_disponible():
			sync_cuotas_sociales_club()
			settings = frappe.get_single("Club Settings")
			if not settings.company:
				company = frappe.db.get_value("Company", {}, "name")
				if company:
					settings.company = company
					settings.save(ignore_permissions=True)

	def _inscribir(self, socio: str, grupo: str):
		return frappe.get_doc(
			{
				"doctype": "Inscripcion Actividad",
				"socio": socio,
				"actividad": EDICION_TITULO,
				"grupo_actividad": grupo,
				"estado": "Activa",
			}
		).insert(ignore_permissions=True)

	def test_alta_edicion_crea_actividad_grupos_e_items(self) -> None:
		self.assertEqual(self.edicion["name"], EDICION_TITULO)
		act = frappe.get_doc("Actividad", EDICION_TITULO)
		self.assertEqual(int(act.es_temporada), 1)
		self.assertEqual(int(act.usa_grupos), 1)
		self.assertEqual(int(act.admite_no_socios), 1)
		self.assertFalse(act.item)
		self.assertEqual(str(act.fecha_inicio), FECHA_INICIO)
		self.assertEqual(str(act.fecha_fin), FECHA_FIN)
		self.assertEqual(len(self.edicion["grupos"]), 4)
		self.assertTrue(frappe.db.exists("Grupo Actividad", GRUPO_MT_NS))
		self.assertEqual(
			frappe.db.get_value("Grupo Actividad", GRUPO_MT_NS, "condicion_socio"), "No Socio"
		)
		self.assertTrue(
			frappe.db.exists("Item", "ICDPE-COLONIA-V2627-DIC-MT-NS-SEM5")
		)

	def test_alta_sin_fechas_rechazada(self) -> None:
		with self.assertRaises(frappe.ValidationError):
			_crear_edicion_colonia_core(
				titulo="Colonia Test Sin Fechas",
				fecha_inicio="",
				fecha_fin="",
			)

	def test_inscripcion_no_socio_ok_y_grupo_socio_rechazado(self) -> None:
		ns = insert_socio(dni="88001001", email="col.ns@example.com", categoria=CATEGORIA_NO_SOCIO)
		ins = self._inscribir(ns.name, GRUPO_MT_NS)
		self.assertEqual(ins.estado, "Activa")
		with self.assertRaises(frappe.ValidationError):
			self._inscribir(ns.name, GRUPO_MT_S)

	def test_socio_con_antiguedad_en_grupo_socio(self) -> None:
		socio = insert_socio(
			dni="88001002",
			email="col.ant@example.com",
			fecha_alta=add_months(today(), -8),
		)
		ins = self._inscribir(socio.name, GRUPO_JC_S)
		self.assertEqual(ins.estado, "Activa")

	def test_socio_sin_antiguedad_rechazado_en_socio_ok_en_no_socio(self) -> None:
		frappe.db.set_value(
			"Actividad",
			EDICION_TITULO,
			{"meses_antiguedad_socio": 6, "antiguedad_socio_estricta": 1},
			update_modified=False,
		)
		socio = insert_socio(
			dni="88001003",
			email="col.nuevo@example.com",
			fecha_alta=add_months(today(), -2),
		)
		with self.assertRaises(frappe.ValidationError):
			self._inscribir(socio.name, GRUPO_MT_S)
		ins = self._inscribir(socio.name, GRUPO_MT_NS)
		self.assertEqual(ins.estado, "Activa")

	def test_cobro_paquete_diciembre_semana_5(self) -> None:
		if not erpnext_cobranza_disponible():
			self.skipTest("ERPNext Sales Invoice no instalado")
		ns = insert_socio(dni="88001004", email="col.cobro@example.com", categoria=CATEGORIA_NO_SOCIO)
		cambiar_estado(ns.name, "Activo", motivo="Test colonia")
		self._inscribir(ns.name, GRUPO_MT_NS)
		result = cobrar_paquete_colonia(
			ns.name, EDICION_TITULO, PERIODO_DICIEMBRE, PAQUETE_SEM5, registrar_pago=False
		)
		self.assertAlmostEqual(flt(result["monto"]), 100000.0, places=2)
		cargo = frappe.get_doc("Cargo Socio", result["cargo"])
		self.assertEqual(cargo.tipo_cargo, "Colonia")
		self.assertEqual(cargo.modo_cobro, "Unico")
		self.assertEqual(cargo.item, "ICDPE-COLONIA-V2627-DIC-MT-NS-SEM5")
		self.assertTrue(result["sales_invoice"])

	def test_cobro_socio_enero_mes(self) -> None:
		if not erpnext_cobranza_disponible():
			self.skipTest("ERPNext Sales Invoice no instalado")
		socio = insert_socio(
			dni="88001005",
			email="col.ene@example.com",
			fecha_alta=add_months(today(), -12),
		)
		cambiar_estado(socio.name, "Activo", motivo="Test colonia")
		self._inscribir(socio.name, GRUPO_MT_S)
		result = cobrar_paquete_colonia(
			socio.name, EDICION_TITULO, PERIODO_ENERO, PAQUETE_MES, registrar_pago=False
		)
		self.assertAlmostEqual(flt(result["monto"]), 288000.0, places=2)

	def test_descuento_hermanos_segundo(self) -> None:
		if not erpnext_cobranza_disponible():
			self.skipTest("ERPNext Sales Invoice no instalado")
		a = insert_socio(
			dni="88001006",
			email="col.h1@example.com",
			categoria=CATEGORIA_NO_SOCIO,
			apellido="Hermano",
			nombre="Uno",
		)
		grupo = insert_grupo_familiar_solo_socio(a.name, nombre_grupo="Familia Colonia")
		frappe.db.set_value("Socio", a.name, "grupo_familiar", grupo.name)
		b = insert_socio(
			dni="88001007",
			email="col.h2@example.com",
			categoria=CATEGORIA_NO_SOCIO,
			apellido="Hermano",
			nombre="Dos",
			grupo_familiar=grupo.name,
		)
		cambiar_estado(a.name, "Activo", motivo="Test")
		cambiar_estado(b.name, "Activo", motivo="Test")
		self._inscribir(a.name, GRUPO_MT_NS)
		self._inscribir(b.name, GRUPO_MT_NS)
		primero = monto_paquete_colonia(
			socio_name=a.name,
			actividad=EDICION_TITULO,
			periodo=PERIODO_DICIEMBRE,
			paquete=PAQUETE_SEM5,
		)
		segundo = monto_paquete_colonia(
			socio_name=b.name,
			actividad=EDICION_TITULO,
			periodo=PERIODO_DICIEMBRE,
			paquete=PAQUETE_SEM5,
		)
		self.assertAlmostEqual(flt(primero["monto"]), 100000.0, places=2)
		self.assertFalse(primero["descuento_hermanos"])
		self.assertAlmostEqual(flt(segundo["monto"]), 90000.0, places=2)
		self.assertTrue(segundo["descuento_hermanos"])

	def test_paquete_mes_en_diciembre_rechazado(self) -> None:
		ns = insert_socio(dni="88001008", email="col.bad@example.com", categoria=CATEGORIA_NO_SOCIO)
		self._inscribir(ns.name, GRUPO_MT_NS)
		with self.assertRaises(frappe.ValidationError):
			monto_paquete_colonia(
				socio_name=ns.name,
				actividad=EDICION_TITULO,
				periodo=PERIODO_DICIEMBRE,
				paquete=PAQUETE_MES,
			)

	def test_colonia_excluida_de_cobranza_mensual(self) -> None:
		ns = insert_socio(dni="88001009", email="col.mens@example.com", categoria=CATEGORIA_NO_SOCIO)
		self._inscribir(ns.name, GRUPO_MT_NS)
		items = build_invoice_items_for_socio(ns.name, incluir_actividades=True)
		codes = {row["item_code"] for row in items}
		self.assertFalse(any(c.startswith("ICDPE-COLONIA-") for c in codes))

	def test_guest_no_puede_crear_edicion(self) -> None:
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				crear_edicion_colonia(titulo="Colonia Guest Forbidden")
		finally:
			frappe.set_user("Administrator")
