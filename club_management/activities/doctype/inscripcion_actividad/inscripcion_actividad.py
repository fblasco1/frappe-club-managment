"""Inscripción de un socio a una actividad (con grupo/tira y equipo opcional)."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from club_management.activities.permissions import assert_inscripcion_socio_matches_session


class InscripcionActividad(Document):
	def validate(self) -> None:
		assert_inscripcion_socio_matches_session(self)
		self._sync_socio_nombre()
		self._validate_actividad_grupo_equipo()
		self._validate_condicion_socio()
		self._validate_unica_activa()

	def _sync_socio_nombre(self) -> None:
		"""Lista/reporte: nombre legible (el Link Socio muestra el número)."""
		from club_management.members.doctype.socio.socio import format_socio_nombre_completo

		if not self.socio:
			self.socio_nombre = ""
			return
		row = frappe.db.get_value(
			"Socio",
			self.socio,
			["nombre_completo", "apellido", "nombre"],
			as_dict=True,
		)
		if not row:
			self.socio_nombre = ""
			return
		self.socio_nombre = (row.nombre_completo or "").strip() or format_socio_nombre_completo(
			row.apellido, row.nombre
		)

	def _validate_condicion_socio(self) -> None:
		"""Spec gimnasio + colonia_temporada + actividad_regla_antiguedad."""
		from club_management.members.doctype.socio.socio import CATEGORIA_NO_SOCIO

		es_no_socio = frappe.db.get_value("Socio", self.socio, "categoria") == CATEGORIA_NO_SOCIO
		act_cfg = frappe.db.get_value(
			"Actividad",
			self.actividad,
			[
				"es_temporada",
				"admite_no_socios",
				"meses_antiguedad_socio",
				"antiguedad_socio_estricta",
			],
			as_dict=True,
		) or {}
		es_temporada = int(act_cfg.get("es_temporada") or 0)
		admite_no_socios = int(act_cfg.get("admite_no_socios") or 0)
		if es_no_socio and not admite_no_socios:
			frappe.throw(
				_("La actividad {0} no admite practicantes No Socio.").format(self.actividad)
			)
		condicion = ""
		if self.grupo_actividad:
			condicion = (
				frappe.db.get_value("Grupo Actividad", self.grupo_actividad, "condicion_socio") or ""
			)
		if es_temporada:
			self._validate_condicion_colonia(
				es_no_socio=es_no_socio,
				condicion=condicion,
				meses_antiguedad=int(act_cfg.get("meses_antiguedad_socio") or 0),
				estricta=bool(int(act_cfg.get("antiguedad_socio_estricta") or 0)),
			)
			return
		if self.grupo_actividad:
			if condicion == "No Socio" and not es_no_socio:
				frappe.throw(
					_("El grupo {0} es solo para practicantes No Socio.").format(self.grupo_actividad)
				)
			if condicion == "Socio" and es_no_socio:
				frappe.throw(_("El grupo {0} es solo para socios.").format(self.grupo_actividad))
			if es_no_socio and condicion != "No Socio":
				frappe.throw(
					_("Un practicante No Socio solo puede inscribirse en grupos para No Socio.")
				)
		if not es_no_socio and (not self.grupo_actividad or condicion != "No Socio"):
			self._validate_antiguedad_socio(
				meses_antiguedad=int(act_cfg.get("meses_antiguedad_socio") or 0),
				estricta=bool(int(act_cfg.get("antiguedad_socio_estricta") or 0)),
				sugerir_no_socio=bool(admite_no_socios and condicion == "Socio"),
			)

	def _validate_condicion_colonia(
		self,
		*,
		es_no_socio: bool,
		condicion: str,
		meses_antiguedad: int = 0,
		estricta: bool = False,
	) -> None:
		"""Spec colonia_temporada.md + actividad_regla_antiguedad.md."""
		if es_no_socio and condicion != "No Socio":
			frappe.throw(
				_("Un practicante No Socio solo puede inscribirse en grupos para No Socio.")
			)
		if condicion == "Socio":
			if es_no_socio:
				frappe.throw(_("El grupo {0} es solo para socios.").format(self.grupo_actividad))
			self._validate_antiguedad_socio(
				meses_antiguedad=meses_antiguedad,
				estricta=estricta,
				sugerir_no_socio=True,
			)

	def _validate_antiguedad_socio(
		self,
		*,
		meses_antiguedad: int,
		estricta: bool,
		sugerir_no_socio: bool = False,
	) -> None:
		"""Evalúa la regla configurable de antigüedad de `Actividad`."""
		if meses_antiguedad <= 0:
			return
		from club_management.activities.services.colonia_temporada import (
			socio_tiene_antiguedad_colonia,
		)

		ref = self.fecha_inscripcion or None
		if socio_tiene_antiguedad_colonia(self.socio, reference_date=ref, meses=meses_antiguedad):
			return
		if sugerir_no_socio:
			msg = _(
				"Para el arancel de socio se requieren {0} meses de antigüedad; "
				"use el grupo No Socio (tarifa de lista)."
			).format(meses_antiguedad)
		else:
			msg = _(
				"Para inscribirse en {0} se requieren {1} meses de antigüedad."
			).format(self.actividad, meses_antiguedad)
		if estricta:
			frappe.throw(msg, frappe.ValidationError)
		detalle = _(
			"Excepción de antigüedad aprobada por {0}: el socio no alcanza los {1} meses "
			"requeridos para {2}."
		).format(frappe.session.user, meses_antiguedad, self.actividad)
		self.excepcion_antiguedad = 1
		self.excepcion_antiguedad_por = frappe.session.user
		self.excepcion_antiguedad_fecha = now_datetime()
		self.excepcion_antiguedad_detalle = detalle

	def after_insert(self) -> None:
		if not int(self.excepcion_antiguedad or 0):
			return
		detalle = (self.excepcion_antiguedad_detalle or "").strip() or _(
			"Excepción de antigüedad aprobada por {0} para {1}."
		).format(self.excepcion_antiguedad_por or frappe.session.user, self.actividad)
		self.add_comment("Comment", text=detalle)
		if self.socio and frappe.db.exists("Socio", self.socio):
			frappe.get_doc("Socio", self.socio).add_comment(
				"Comment",
				text=f"[{self.name}] {detalle}",
			)

	def _validate_actividad_grupo_equipo(self) -> None:
		actividad = frappe.db.get_value(
			"Actividad",
			self.actividad,
			["usa_grupos", "tipo_inscripcion_portal"],
			as_dict=True,
		)
		usa_grupos = actividad.usa_grupos if actividad else 0
		tipo_portal = actividad.tipo_inscripcion_portal if actividad else None
		if usa_grupos and not self.grupo_actividad and tipo_portal != "deporte":
			frappe.throw(
				_("La actividad {0} requiere elegir un grupo / tira.").format(self.actividad)
			)
		if self.grupo_actividad:
			grupo_actividad = frappe.db.get_value(
				"Grupo Actividad", self.grupo_actividad, "actividad"
			)
			if grupo_actividad != self.actividad:
				frappe.throw(_("El grupo no pertenece a la actividad seleccionada."))
		if self.equipo_actividad:
			if not self.grupo_actividad:
				frappe.throw(_("Debe indicar el grupo / tira antes del equipo."))
			grupo_equipo = frappe.db.get_value(
				"Equipo Actividad", self.equipo_actividad, "grupo_actividad"
			)
			if grupo_equipo != self.grupo_actividad:
				frappe.throw(_("El equipo no pertenece al grupo / tira seleccionado."))
		if not usa_grupos and (self.grupo_actividad or self.equipo_actividad):
			frappe.throw(
				_("La actividad {0} no utiliza grupos; quite grupo y equipo.").format(
					self.actividad
				)
			)

	def _validate_unica_activa(self) -> None:
		if self.estado != "Activa":
			return
		filters: dict = {"socio": self.socio, "estado": "Activa"}
		if self.grupo_actividad:
			filters["grupo_actividad"] = self.grupo_actividad
			if self.equipo_actividad:
				filters["equipo_actividad"] = self.equipo_actividad
		else:
			filters["actividad"] = self.actividad
			filters["grupo_actividad"] = ["is", "not set"]
		if not self.is_new():
			filters["name"] = ["!=", self.name]
		if frappe.db.exists("Inscripcion Actividad", filters):
			frappe.throw(_("Ya existe una inscripción activa equivalente para este socio."))
