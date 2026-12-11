"""Colonia de temporada: alta de edición, inscripción y cobro de paquetes."""

from __future__ import annotations

from typing import Any

import frappe
from frappe import _
from frappe.utils import add_months, flt, formatdate, getdate, today

from club_management.activities.data.colonia_verano_aranceles import (
	COND_LABEL,
	COND_NS,
	COND_S,
	EDICION_CODIGO,
	EDICION_TITULO,
	FECHA_FIN,
	FECHA_INICIO,
	GRUPOS_EDICION,
	MESES_ANTIGUEDAD_SOCIO,
	PCT_HERMANOS,
	PERIODO_LABEL,
	TURNO_JC,
	TURNO_LABEL,
	TURNO_MT,
	colonia_verano_item_specs,
	item_code_colonia,
	paquetes_disponibles,
	precio_oficial,
)
from club_management.activities.services.deporte_icdpe_items import sync_arancel_items
from club_management.members.doctype.socio.socio import CATEGORIA_NO_SOCIO
from club_management.members.services.socio_operaciones_secretaria import (
	ensure_secretaria_operacion_access,
)

ACTIVIDAD_DOCTYPE = "Actividad"
GRUPO_DOCTYPE = "Grupo Actividad"
INSCRIPCION_DOCTYPE = "Inscripcion Actividad"
CARGO_DOCTYPE = "Cargo Socio"
TIPO_CARGO_COLONIA = "Colonia"

_TURNO_FROM_GRUPO: dict[str, str] = {
	"Mañana o Tarde": TURNO_MT,
	"Jornada Completa": TURNO_JC,
}
_COND_FROM_LABEL: dict[str, str] = {
	"No Socio": COND_NS,
	"Socio": COND_S,
}


def sync_items_colonia_verano() -> list[dict[str, str]]:
	"""Crea/actualiza ítems de paquetes de la edición Verano 2026-2027."""
	from club_management.setup.icdpe_create_service_items import _ensure_uom

	_ensure_uom("Servicio")
	return sync_arancel_items(colonia_verano_item_specs())


def _crear_edicion_colonia_core(
	*,
	titulo: str = EDICION_TITULO,
	fecha_inicio: str = FECHA_INICIO,
	fecha_fin: str = FECHA_FIN,
	edicion_codigo: str = EDICION_CODIGO,
) -> dict[str, Any]:
	"""Alta atómica sin chequeo de rol (uso interno / patch / tests con permisos)."""
	title = (titulo or "").strip()
	if not title:
		frappe.throw(_("Indique el nombre de la edición."), frappe.ValidationError)
	if not fecha_inicio or not fecha_fin:
		frappe.throw(_("Indique fecha de inicio y fin de la temporada."), frappe.ValidationError)
	if getdate(fecha_fin) < getdate(fecha_inicio):
		frappe.throw(_("La fecha de fin no puede ser anterior al inicio."), frappe.ValidationError)
	if frappe.db.exists(ACTIVIDAD_DOCTYPE, title):
		frappe.throw(_("Ya existe una actividad con el nombre {0}.").format(title), frappe.ValidationError)

	savepoint = "alta_colonia_temporada"
	frappe.db.savepoint(savepoint)
	try:
		if edicion_codigo == EDICION_CODIGO:
			sync_items_colonia_verano()
		else:
			sync_arancel_items(
				colonia_verano_item_specs(edicion_codigo=edicion_codigo, edicion_titulo=title)
			)

		doc = frappe.get_doc(
			{
				"doctype": ACTIVIDAD_DOCTYPE,
				"titulo": title,
				"habilitada": 1,
				"usa_grupos": 1,
				"admite_no_socios": 1,
				"es_temporada": 1,
				"fecha_inicio": fecha_inicio,
				"fecha_fin": fecha_fin,
				"tipo_inscripcion_portal": "variante_grupo",
			}
		)
		doc.insert(ignore_permissions=True)

		grupos: list[dict[str, str]] = []
		for idx, (grupo_titulo, _turno, condicion) in enumerate(GRUPOS_EDICION):
			grupo = frappe.get_doc(
				{
					"doctype": GRUPO_DOCTYPE,
					"actividad": doc.name,
					"titulo": grupo_titulo,
					"condicion_socio": condicion,
					"habilitada": 1,
					"orden": (idx + 1) * 10,
				}
			)
			grupo.insert(ignore_permissions=True)
			grupos.append({"name": grupo.name, "titulo": grupo.titulo, "condicion_socio": condicion})
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise

	return {
		"name": doc.name,
		"titulo": doc.titulo,
		"fecha_inicio": str(doc.fecha_inicio),
		"fecha_fin": str(doc.fecha_fin),
		"grupos": grupos,
		"edicion_codigo": edicion_codigo,
	}


def crear_edicion_colonia(
	*,
	titulo: str = EDICION_TITULO,
	fecha_inicio: str = FECHA_INICIO,
	fecha_fin: str = FECHA_FIN,
	edicion_codigo: str = EDICION_CODIGO,
) -> dict[str, Any]:
	"""Alta atómica de una edición de colonia (actividad + 4 grupos + ítems)."""
	ensure_secretaria_operacion_access()
	return _crear_edicion_colonia_core(
		titulo=titulo,
		fecha_inicio=fecha_inicio,
		fecha_fin=fecha_fin,
		edicion_codigo=edicion_codigo,
	)


def socio_tiene_antiguedad_colonia(
	socio_name: str,
	*,
	reference_date: str | None = None,
	meses: int = MESES_ANTIGUEDAD_SOCIO,
) -> bool:
	"""True si `fecha_alta` + `meses` ≤ fecha de referencia (si `meses <= 0`, siempre True)."""
	meses_req = int(meses or 0)
	if meses_req <= 0:
		return True
	fecha_alta = frappe.db.get_value("Socio", socio_name, "fecha_alta")
	if not fecha_alta:
		return False
	ref = getdate(reference_date or today())
	return add_months(getdate(fecha_alta), meses_req) <= ref


def parse_turno_condicion_grupo(grupo_titulo: str) -> tuple[str, str]:
	"""Devuelve `(turno_key, condicion_key)` desde el título del grupo."""
	parts = [p.strip() for p in (grupo_titulo or "").split("/")]
	if len(parts) != 2:
		frappe.throw(_("Grupo de colonia inválido: {0}.").format(grupo_titulo), frappe.ValidationError)
	turno_label, cond_label = parts[0], parts[1]
	turno = _TURNO_FROM_GRUPO.get(turno_label)
	condicion = _COND_FROM_LABEL.get(cond_label)
	if not turno or not condicion:
		frappe.throw(_("Grupo de colonia inválido: {0}.").format(grupo_titulo), frappe.ValidationError)
	return turno, condicion


def resolve_inscripcion_colonia_activa(socio_name: str, actividad: str) -> dict[str, Any] | None:
	rows = frappe.get_all(
		INSCRIPCION_DOCTYPE,
		filters={"socio": socio_name, "actividad": actividad, "estado": "Activa"},
		fields=["name", "grupo_actividad", "fecha_inscripcion"],
		order_by="fecha_inscripcion asc, name asc",
		limit_page_length=1,
	)
	return rows[0] if rows else None


def _indice_hermano_en_edicion(socio_name: str, actividad: str) -> int:
	"""0 = primer hermano en la edición; 1+ = 2.º, 3.º… del mismo grupo familiar."""
	grupo_familiar = frappe.db.get_value("Socio", socio_name, "grupo_familiar")
	if not grupo_familiar:
		return 0
	hermanos = frappe.get_all(
		"Socio",
		filters={"grupo_familiar": grupo_familiar},
		pluck="name",
	)
	if len(hermanos) <= 1:
		return 0
	inscriptos = frappe.get_all(
		INSCRIPCION_DOCTYPE,
		filters={
			"actividad": actividad,
			"estado": "Activa",
			"socio": ["in", hermanos],
		},
		fields=["socio", "fecha_inscripcion", "name"],
		order_by="fecha_inscripcion asc, name asc",
	)
	orden = [row.socio for row in inscriptos]
	try:
		return orden.index(socio_name)
	except ValueError:
		return 0


def monto_paquete_colonia(
	*,
	socio_name: str,
	actividad: str,
	periodo: str,
	paquete: str,
	aplicar_hermanos: bool = True,
) -> dict[str, Any]:
	"""Resuelve ítem y monto (con descuento hermanos si corresponde)."""
	ins = resolve_inscripcion_colonia_activa(socio_name, actividad)
	if not ins or not ins.grupo_actividad:
		frappe.throw(
			_("El alumno debe tener inscripción activa en la colonia."),
			frappe.ValidationError,
		)
	grupo_titulo = frappe.db.get_value(GRUPO_DOCTYPE, ins.grupo_actividad, "titulo") or ""
	turno, condicion = parse_turno_condicion_grupo(grupo_titulo)
	disponibles = paquetes_disponibles(periodo)
	if paquete not in disponibles:
		frappe.throw(
			_("El paquete {0} no está disponible en {1}.").format(
				paquete, PERIODO_LABEL.get(periodo, periodo)
			),
			frappe.ValidationError,
		)
	rate = precio_oficial(periodo, turno, condicion, paquete)
	if rate is None:
		frappe.throw(_("No hay tarifa oficial para ese paquete."), frappe.ValidationError)

	item_code = item_code_colonia(
		edicion_codigo=EDICION_CODIGO,
		turno=turno,
		condicion=condicion,
		paquete=paquete,
		periodo=periodo,
	)
	indice = _indice_hermano_en_edicion(socio_name, actividad) if aplicar_hermanos else 0
	descuento_hermanos = indice >= 1
	monto = flt(rate * (1 - PCT_HERMANOS / 100.0), 2) if descuento_hermanos else flt(rate, 2)
	return {
		"item_code": item_code,
		"monto_lista": flt(rate, 2),
		"monto": monto,
		"descuento_hermanos": descuento_hermanos,
		"indice_hermano": indice,
		"turno": turno,
		"condicion": condicion,
		"grupo_actividad": ins.grupo_actividad,
		"inscripcion": ins.name,
	}


def cobrar_paquete_colonia(
	socio_name: str,
	actividad: str,
	periodo: str,
	paquete: str,
	*,
	registrar_pago: bool = False,
	mode_of_payment: str | None = None,
) -> dict[str, Any]:
	"""Crea `Cargo Socio` único por el paquete y opcionalmente registra el pago."""
	ensure_secretaria_operacion_access()
	if not frappe.db.exists("Socio", socio_name):
		frappe.throw(_("Socio no encontrado"), frappe.DoesNotExistError)
	if not frappe.db.exists(ACTIVIDAD_DOCTYPE, actividad):
		frappe.throw(_("Actividad no encontrada"), frappe.DoesNotExistError)
	if not int(frappe.db.get_value(ACTIVIDAD_DOCTYPE, actividad, "es_temporada") or 0):
		frappe.throw(_("La actividad no es de temporada."), frappe.ValidationError)

	detalle = monto_paquete_colonia(
		socio_name=socio_name,
		actividad=actividad,
		periodo=periodo,
		paquete=paquete,
	)
	item_code = detalle["item_code"]
	if not frappe.db.exists("Item", item_code):
		sync_items_colonia_verano()
		if not frappe.db.exists("Item", item_code):
			frappe.throw(_("Falta el ítem {0}.").format(item_code), frappe.ValidationError)

	hoy = today()
	titulo = _(
		"Colonia {periodo} {paquete} — {turno} ({condicion})"
	).format(
		periodo=PERIODO_LABEL.get(periodo, periodo),
		paquete=paquete,
		turno=TURNO_LABEL.get(detalle["turno"], detalle["turno"]),
		condicion=COND_LABEL.get(detalle["condicion"], detalle["condicion"]),
	)
	if detalle["descuento_hermanos"]:
		titulo = f"{titulo} (−{int(PCT_HERMANOS)}% hermanos)"

	cargo = frappe.get_doc(
		{
			"doctype": CARGO_DOCTYPE,
			"socio": socio_name,
			"titulo": f"{titulo} {formatdate(hoy)}",
			"tipo_cargo": TIPO_CARGO_COLONIA,
			"modo_cobro": "Unico",
			"item": item_code,
			"monto": detalle["monto"],
			"fecha_desde": hoy,
		}
	)
	cargo.insert(ignore_permissions=True)
	cargo.reload()

	payment_entry = None
	if registrar_pago:
		if not cargo.sales_invoice:
			frappe.throw(_("El cargo no generó factura; no se puede registrar el pago."), frappe.ValidationError)
		from club_management.members.services.cobranza_manual import registrar_cobro_manual

		payment_entry = registrar_cobro_manual(
			socio_name,
			cargo.sales_invoice,
			mode_of_payment=mode_of_payment or "Cash",
		)

	return {
		"cargo": cargo.name,
		"sales_invoice": cargo.sales_invoice,
		"payment_entry": payment_entry,
		"monto": detalle["monto"],
		"monto_lista": detalle["monto_lista"],
		"item_code": item_code,
		"descuento_hermanos": detalle["descuento_hermanos"],
	}


def ensure_seed_colonia_verano_2026_2027() -> dict[str, Any]:
	"""Idempotente: crea la edición si no existe (patch / migrate)."""
	if frappe.db.exists(ACTIVIDAD_DOCTYPE, EDICION_TITULO):
		sync_items_colonia_verano()
		return {"name": EDICION_TITULO, "created": False}
	return {**_crear_edicion_colonia_core(), "created": True}
