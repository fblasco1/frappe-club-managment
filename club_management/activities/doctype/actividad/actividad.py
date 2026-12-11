"""Catálogo de actividades del club."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class Actividad(Document):
	def validate(self) -> None:
		self._validate_temporada()
		self._validate_regla_antiguedad()

	def _validate_regla_antiguedad(self) -> None:
		meses = int(self.meses_antiguedad_socio or 0)
		if meses < 0:
			frappe.throw(
				_("La antigüedad mínima de socio (meses) no puede ser negativa."),
				frappe.ValidationError,
			)
		if meses == 0:
			self.antiguedad_socio_estricta = 0

	def _validate_temporada(self) -> None:
		if not int(self.es_temporada or 0):
			return
		if not self.fecha_inicio or not self.fecha_fin:
			frappe.throw(
				_("Indique fecha de inicio y fin para la actividad de temporada."),
				frappe.ValidationError,
			)
		if getdate(self.fecha_fin) < getdate(self.fecha_inicio):
			frappe.throw(
				_("La fecha de fin no puede ser anterior al inicio."),
				frappe.ValidationError,
			)
