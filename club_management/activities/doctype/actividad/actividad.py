"""Catálogo de actividades del club."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class Actividad(Document):
	def validate(self) -> None:
		self._validate_temporada()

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
