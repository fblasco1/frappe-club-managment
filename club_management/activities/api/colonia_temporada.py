"""API Desk — colonia de temporada."""

from __future__ import annotations

from typing import Any

import frappe
from frappe import _

from club_management.activities.data.colonia_verano_aranceles import (
	PERIODO_DICIEMBRE,
	PERIODO_ENERO,
	PERIODO_FEBRERO,
	PERIODO_LABEL,
	PERIODO_TEMPORADA,
	paquetes_disponibles,
)
from club_management.activities.services.colonia_temporada import (
	cobrar_paquete_colonia,
	crear_edicion_colonia,
	monto_paquete_colonia,
	sync_items_colonia_verano,
)
from club_management.members.services.socio_operaciones_secretaria import (
	ensure_secretaria_operacion_access,
)


@frappe.whitelist()
def create_edicion_colonia_desk(
	titulo: str | None = None,
	fecha_inicio: str | None = None,
	fecha_fin: str | None = None,
) -> dict[str, Any]:
	ensure_secretaria_operacion_access()
	if not frappe.has_permission("Actividad", "create"):
		frappe.throw(_("No autorizado"), frappe.PermissionError)
	kwargs: dict[str, Any] = {}
	if titulo:
		kwargs["titulo"] = titulo
	if fecha_inicio:
		kwargs["fecha_inicio"] = fecha_inicio
	if fecha_fin:
		kwargs["fecha_fin"] = fecha_fin
	return crear_edicion_colonia(**kwargs)


@frappe.whitelist()
def list_colonias_temporada_desk() -> list[dict[str, Any]]:
	"""Ediciones de colonia habilitadas (actividades `es_temporada`)."""
	ensure_secretaria_operacion_access()
	rows = frappe.get_all(
		"Actividad",
		filters={"es_temporada": 1, "habilitada": 1},
		fields=["name", "titulo", "fecha_inicio", "fecha_fin"],
		order_by="fecha_inicio desc, titulo asc",
	)
	return rows


@frappe.whitelist()
def catalogo_paquetes_colonia_desk(periodo: str | None = None) -> dict[str, Any]:
	ensure_secretaria_operacion_access()
	periodos = [PERIODO_DICIEMBRE, PERIODO_ENERO, PERIODO_FEBRERO, PERIODO_TEMPORADA]
	if periodo:
		return {
			"periodos": [{"value": periodo, "label": PERIODO_LABEL.get(periodo, periodo)}],
			"paquetes": sorted(paquetes_disponibles(periodo)),
		}
	return {
		"periodos": [{"value": p, "label": PERIODO_LABEL[p]} for p in periodos],
		"paquetes_por_periodo": {p: sorted(paquetes_disponibles(p)) for p in periodos},
	}


@frappe.whitelist()
def preview_paquete_colonia_desk(
	socio: str,
	actividad: str,
	periodo: str,
	paquete: str,
) -> dict[str, Any]:
	ensure_secretaria_operacion_access()
	if not frappe.has_permission("Cargo Socio", "create"):
		frappe.throw(_("No autorizado"), frappe.PermissionError)
	return monto_paquete_colonia(
		socio_name=socio,
		actividad=actividad,
		periodo=periodo,
		paquete=paquete,
	)


@frappe.whitelist()
def cobrar_paquete_colonia_desk(
	socio: str,
	actividad: str,
	periodo: str,
	paquete: str,
	registrar_pago: int | str | None = 0,
	mode_of_payment: str | None = None,
) -> dict[str, Any]:
	ensure_secretaria_operacion_access()
	if not frappe.has_permission("Cargo Socio", "create"):
		frappe.throw(_("No autorizado"), frappe.PermissionError)
	if not socio or not frappe.db.exists("Socio", socio):
		frappe.throw(_("Socio no encontrado"), frappe.DoesNotExistError)
	frappe.has_permission("Socio", "read", doc=socio, throw=True)
	return cobrar_paquete_colonia(
		socio,
		actividad,
		periodo,
		paquete,
		registrar_pago=bool(int(registrar_pago or 0)),
		mode_of_payment=mode_of_payment,
	)


@frappe.whitelist()
def sync_items_colonia_verano_desk() -> list[dict[str, str]]:
	ensure_secretaria_operacion_access()
	if not frappe.has_permission("Item", "write"):
		frappe.throw(_("No autorizado"), frappe.PermissionError)
	return sync_items_colonia_verano()
