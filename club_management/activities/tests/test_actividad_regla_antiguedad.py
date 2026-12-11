"""Reglas configurables de antigüedad por actividad (spec actividad_regla_antiguedad.md)."""

from __future__ import annotations

import frappe
from frappe.utils import add_months, today

from club_management.activities.data.colonia_verano_aranceles import EDICION_TITULO
from club_management.members.test_helpers import MembersTestCase, insert_socio

GRUPO_MT_NS = f"{EDICION_TITULO} / Mañana o Tarde / No Socio"
GRUPO_MT_S = f"{EDICION_TITULO} / Mañana o Tarde / Socio"


class TestActividadReglaAntiguedad(MembersTestCase):
	def setUp(self) -> None:
		super().setUp()
		from club_management.activities.services.colonia_temporada import (
			ensure_seed_colonia_verano_2026_2027,
		)

		ensure_seed_colonia_verano_2026_2027()

	def _set_regla(self, actividad: str, *, meses: int, estricta: int) -> None:
		frappe.db.set_value(
			"Actividad",
			actividad,
			{
				"meses_antiguedad_socio": meses,
				"antiguedad_socio_estricta": estricta,
			},
			update_modified=False,
		)

	def _inscribir(self, socio: str, actividad: str, grupo: str | None = None):
		payload = {
			"doctype": "Inscripcion Actividad",
			"socio": socio,
			"actividad": actividad,
			"estado": "Activa",
		}
		if grupo:
			payload["grupo_actividad"] = grupo
		return frappe.get_doc(payload).insert(ignore_permissions=True)

	def test_default_sin_regla_permite_socio_reciente(self) -> None:
		self._set_regla(EDICION_TITULO, meses=0, estricta=0)
		socio = insert_socio(
			dni="88101001",
			email="ant.default@example.com",
			fecha_alta=add_months(today(), -2),
		)
		ins = self._inscribir(socio.name, EDICION_TITULO, GRUPO_MT_S)
		self.assertEqual(ins.estado, "Activa")

	def test_regla_flexible_pide_confirmacion_y_audita_aprobacion(self) -> None:
		from club_management.activities.services.inscripcion_socio import (
			inscribir_actividades_desk,
		)

		self._set_regla(EDICION_TITULO, meses=6, estricta=0)
		socio = insert_socio(
			dni="88101002",
			email="ant.flex@example.com",
			fecha_alta=add_months(today(), -2),
		)
		selecciones = [{"actividad": EDICION_TITULO, "grupo": GRUPO_MT_S}]

		previo = inscribir_actividades_desk(
			socio.name, selecciones, confirmar_excepcion_antiguedad=False
		)
		self.assertEqual(previo["status"], "requiere_confirmacion_antiguedad")
		self.assertEqual(len(previo["advertencias"]), 1)
		self.assertEqual(previo["advertencias"][0]["meses_requeridos"], 6)
		self.assertFalse(
			frappe.db.exists(
				"Inscripcion Actividad",
				{"socio": socio.name, "actividad": EDICION_TITULO, "estado": "Activa"},
			)
		)

		ok = inscribir_actividades_desk(
			socio.name, selecciones, confirmar_excepcion_antiguedad=True
		)
		self.assertEqual(ok["status"], "ok")
		self.assertTrue(ok["excepcion_antiguedad_registrada"])
		ins = frappe.get_doc(
			"Inscripcion Actividad",
			{"socio": socio.name, "actividad": EDICION_TITULO, "estado": "Activa"},
		)
		self.assertEqual(int(ins.excepcion_antiguedad), 1)
		self.assertTrue(ins.excepcion_antiguedad_por)
		self.assertTrue(ins.excepcion_antiguedad_fecha)
		self.assertIn("6 meses", ins.excepcion_antiguedad_detalle)
		comments = frappe.get_all(
			"Comment",
			filters={"reference_doctype": "Socio", "reference_name": socio.name},
			pluck="content",
		)
		self.assertTrue(any(ins.name in (c or "") for c in comments))

	def test_regla_estricta_rechaza_sin_antiguedad_y_permite_no_socio(self) -> None:
		self._set_regla(EDICION_TITULO, meses=6, estricta=1)
		socio = insert_socio(
			dni="88101003",
			email="ant.strict@example.com",
			fecha_alta=add_months(today(), -2),
		)
		with self.assertRaises(frappe.ValidationError):
			self._inscribir(socio.name, EDICION_TITULO, GRUPO_MT_S)
		ins = self._inscribir(socio.name, EDICION_TITULO, GRUPO_MT_NS)
		self.assertEqual(ins.estado, "Activa")

	def test_regla_estricta_permite_socio_con_antiguedad(self) -> None:
		self._set_regla(EDICION_TITULO, meses=6, estricta=1)
		socio = insert_socio(
			dni="88101004",
			email="ant.ok@example.com",
			fecha_alta=add_months(today(), -8),
		)
		ins = self._inscribir(socio.name, EDICION_TITULO, GRUPO_MT_S)
		self.assertEqual(ins.estado, "Activa")

	def test_regla_estricta_en_actividad_no_temporada(self) -> None:
		act = frappe.get_doc(
			{
				"doctype": "Actividad",
				"titulo": "Actividad Test Antiguedad",
				"habilitada": 1,
				"usa_grupos": 0,
				"es_temporada": 0,
				"meses_antiguedad_socio": 3,
				"antiguedad_socio_estricta": 1,
			}
		).insert(ignore_permissions=True)
		socio_nuevo = insert_socio(
			dni="88101005",
			email="ant.notemp.new@example.com",
			fecha_alta=add_months(today(), -1),
		)
		with self.assertRaises(frappe.ValidationError):
			self._inscribir(socio_nuevo.name, act.name)

		socio_ok = insert_socio(
			dni="88101006",
			email="ant.notemp.ok@example.com",
			fecha_alta=add_months(today(), -4),
		)
		ins = self._inscribir(socio_ok.name, act.name)
		self.assertEqual(ins.estado, "Activa")

	def test_actividad_rechaza_meses_negativos(self) -> None:
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Actividad",
					"titulo": "Actividad Meses Negativos",
					"habilitada": 1,
					"meses_antiguedad_socio": -1,
				}
			).insert(ignore_permissions=True)
