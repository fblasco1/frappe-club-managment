"""Catálogo jerárquico para el workspace Gestión de Actividades."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import frappe
from frappe.utils import flt

ACTIVIDAD_DOCTYPE = "Actividad"
GRUPO_DOCTYPE = "Grupo Actividad"
EQUIPO_DOCTYPE = "Equipo Actividad"
INSCRIPCION_DOCTYPE = "Inscripcion Actividad"
ARANCEL_DOCTYPES = frozenset({ACTIVIDAD_DOCTYPE, GRUPO_DOCTYPE, EQUIPO_DOCTYPE})


def get_catalog_payload() -> dict[str, Any]:
	"""Árbol actividad → grupos → equipos con aranceles y cuota complementaria resueltos."""
	actividades = frappe.get_all(
		ACTIVIDAD_DOCTYPE,
		filters={"habilitada": 1},
		fields=[
			"name",
			"titulo",
			"item",
			"monto_cuota_complementaria",
			"titulo_cuota_complementaria",
			"usa_grupos",
			"orden",
			"descripcion",
		],
		order_by="orden asc, titulo asc",
	)
	grupos = frappe.get_all(
		GRUPO_DOCTYPE,
		filters={"habilitada": 1},
		fields=[
			"name",
			"titulo",
			"actividad",
			"item",
			"monto_cuota_complementaria",
			"titulo_cuota_complementaria",
			"orden",
		],
		order_by="orden asc, titulo asc",
	)
	equipos = frappe.get_all(
		EQUIPO_DOCTYPE,
		filters={"habilitada": 1},
		fields=[
			"name",
			"titulo",
			"grupo_actividad",
			"item",
			"monto_cuota_complementaria",
			"titulo_cuota_complementaria",
			"orden",
		],
		order_by="orden asc, titulo asc",
	)

	grupos_by_actividad: dict[str, list[dict[str, Any]]] = {}
	for grupo in grupos:
		grupos_by_actividad.setdefault(grupo["actividad"], []).append(grupo)

	equipos_by_grupo: dict[str, list[dict[str, Any]]] = {}
	for equipo in equipos:
		equipos_by_grupo.setdefault(equipo["grupo_actividad"], []).append(equipo)

	catalog = []
	for actividad in actividades:
		act_row = _format_actividad_row(actividad)
		act_row["grupos"] = []
		actividad_item = actividad.get("item") or ""
		act_cto = flt(actividad.get("monto_cuota_complementaria") or 0)
		act_cto_titulo = (actividad.get("titulo_cuota_complementaria") or "").strip()
		for grupo in grupos_by_actividad.get(actividad["name"], []):
			grupo_row = _format_grupo_row(grupo)
			grupo_item = grupo.get("item") or ""
			grupo_cto = flt(grupo.get("monto_cuota_complementaria") or 0)
			grupo_cto_titulo = (grupo.get("titulo_cuota_complementaria") or "").strip()
			grupo_row["equipos"] = [
				_format_equipo_row(
					equipo,
					grupo_item=grupo_item,
					actividad_item=actividad_item,
					grupo_cto=grupo_cto,
					actividad_cto=act_cto,
					grupo_cto_titulo=grupo_cto_titulo,
					actividad_cto_titulo=act_cto_titulo,
				)
				for equipo in equipos_by_grupo.get(grupo["name"], [])
			]
			act_row["grupos"].append(grupo_row)
		catalog.append(act_row)

	return {"actividades": catalog}


def create_actividad(*, titulo: str, usa_grupos: int = 0) -> dict[str, str]:
	"""Crea una Actividad habilitada (nombre = titulo)."""
	title = (titulo or "").strip()
	if not title:
		frappe.throw(frappe._("Indique el nombre de la actividad."))
	if frappe.db.exists(ACTIVIDAD_DOCTYPE, title):
		frappe.throw(frappe._("Ya existe una actividad con el nombre {0}.").format(title))

	doc = frappe.get_doc(
		{
			"doctype": ACTIVIDAD_DOCTYPE,
			"titulo": title,
			"habilitada": 1,
			"usa_grupos": 1 if usa_grupos else 0,
		}
	)
	doc.insert()
	return {"name": doc.name, "titulo": doc.titulo}


def create_grupo(
	*,
	actividad: str,
	titulo: str,
	monto: float | int | str | None = None,
) -> dict[str, Any]:
	"""Crea un Grupo Actividad; con `monto` > 0 crea además su arancel propio."""
	_ensure_actividad(actividad)
	title = (titulo or "").strip()
	if not title:
		frappe.throw(frappe._("Indique el nombre del grupo / tira."))

	doc = frappe.get_doc(
		{
			"doctype": GRUPO_DOCTYPE,
			"actividad": actividad,
			"titulo": title,
			"habilitada": 1,
		}
	)
	doc.insert()
	result: dict[str, Any] = {"name": doc.name, "titulo": doc.titulo}
	if flt(monto) > 0:
		actividad_titulo = frappe.db.get_value(ACTIVIDAD_DOCTYPE, actividad, "titulo") or actividad
		result["item"] = _crear_y_asignar_arancel(
			GRUPO_DOCTYPE,
			doc.name,
			nombre_arancel(actividad_titulo, title),
			flt(monto),
		)
	return result


ACTIVIDAD_MODOS = frozenset({"unica", "grupos"})
ARANCEL_MODOS = frozenset({"nuevo", "existente", "ninguno"})


def create_actividad_guiada(
	*,
	titulo: str,
	modo: str = "unica",
	arancel_modo: str = "nuevo",
	monto: float | int | str | None = None,
	item: str | None = None,
	grupos: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
	"""Alta en un paso: actividad + arancel (cuota única) o actividad + grupos con su arancel.

	Todo o nada: si falla cualquier paso se revierte lo creado en esta llamada.
	"""
	if modo not in ACTIVIDAD_MODOS:
		frappe.throw(frappe._("Modo de actividad inválido."))
	if arancel_modo not in ARANCEL_MODOS:
		frappe.throw(frappe._("Opción de arancel inválida."))
	grupos = grupos or []
	if modo == "grupos" and not grupos:
		frappe.throw(frappe._("Agregue al menos un grupo / tira."))

	savepoint = "alta_actividad_guiada"
	frappe.db.savepoint(savepoint)
	try:
		created = create_actividad(titulo=titulo, usa_grupos=1 if modo == "grupos" else 0)
		actividad = created["name"]
		result: dict[str, Any] = {**created, "item": "", "grupos": []}

		if modo == "unica":
			if arancel_modo == "nuevo" and flt(monto) > 0:
				result["item"] = _crear_y_asignar_arancel(
					ACTIVIDAD_DOCTYPE, actividad, nombre_arancel(created["titulo"]), flt(monto)
				)
			elif arancel_modo == "existente":
				if not (item or "").strip():
					frappe.throw(frappe._("Seleccione el arancel existente."))
				set_arancel(doctype=ACTIVIDAD_DOCTYPE, name=actividad, item=item, rate=monto)
				result["item"] = item
		else:
			for row in grupos:
				result["grupos"].append(
					create_grupo(
						actividad=actividad,
						titulo=(row or {}).get("titulo") or "",
						monto=(row or {}).get("monto"),
					)
				)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		raise
	return result


def nombre_arancel(actividad_titulo: str, grupo_titulo: str | None = None) -> str:
	base = frappe._("Cuota mensual {0}").format((actividad_titulo or "").strip())
	if (grupo_titulo or "").strip():
		return f"{base} — {grupo_titulo.strip()}"
	return base


def suggest_arancel_item_code(nombre: str) -> str:
	"""Código `ARANCEL-…` en mayúsculas, sin acentos y único en `Item`."""
	ascii_name = (
		unicodedata.normalize("NFKD", nombre or "").encode("ascii", "ignore").decode("ascii")
	)
	slug = re.sub(r"[^A-Z0-9]+", "-", ascii_name.upper()).strip("-") or "ACTIVIDAD"
	base = f"ARANCEL-{slug}"[:120]
	code = base
	suffix = 2
	while frappe.db.exists("Item", code):
		code = f"{base}-{suffix}"
		suffix += 1
	return code


def _crear_y_asignar_arancel(doctype: str, name: str, item_name: str, monto: float) -> str:
	item_code = create_arancel_item(item_code="", item_name=item_name, standard_rate=monto)["item"]
	set_arancel(doctype=doctype, name=name, item=item_code, rate=monto)
	return item_code


def create_equipo(*, grupo_actividad: str, titulo: str) -> dict[str, str]:
	"""Crea un Equipo Actividad bajo el grupo indicado."""
	_ensure_grupo(grupo_actividad)
	title = (titulo or "").strip()
	if not title:
		frappe.throw(frappe._("Indique el nombre del equipo / categoría."))

	doc = frappe.get_doc(
		{
			"doctype": EQUIPO_DOCTYPE,
			"grupo_actividad": grupo_actividad,
			"titulo": title,
			"habilitada": 1,
		}
	)
	doc.insert()
	return {"name": doc.name, "titulo": doc.titulo}


def set_cuota_complementaria(
	*,
	doctype: str,
	name: str,
	monto: float | int | str | None = None,
	titulo: str | None = None,
) -> dict[str, Any]:
	"""Persiste tarifa / concepto CTO COMP en Actividad / Grupo / Equipo."""
	if doctype not in ARANCEL_DOCTYPES:
		frappe.throw(frappe._("DocType no soportado para cuota complementaria."))
	if not frappe.db.exists(doctype, name):
		frappe.throw(frappe._("Documento no encontrado."), frappe.DoesNotExistError)
	monto_value = flt(monto)
	if monto_value < 0:
		frappe.throw(frappe._("El monto de cuota complementaria no puede ser negativo."))
	values: dict[str, Any] = {"monto_cuota_complementaria": monto_value}
	if titulo is not None:
		titulo_clean = (titulo or "").strip()
		if titulo_clean:
			from club_management.scripts.informe_concepto_cobranza import (
				canonicalizar_titulo_cuota_complementaria,
				es_cuota_complementaria,
			)

			if es_cuota_complementaria(titulo_clean):
				titulo_clean = canonicalizar_titulo_cuota_complementaria(titulo_clean)
		values["titulo_cuota_complementaria"] = titulo_clean
	frappe.db.set_value(doctype, name, values, update_modified=True)
	titulo_actual = (
		values.get("titulo_cuota_complementaria")
		if titulo is not None
		else (frappe.db.get_value(doctype, name, "titulo_cuota_complementaria") or "")
	)
	return {
		"doctype": doctype,
		"name": name,
		"monto": monto_value,
		"titulo": titulo_actual or "",
	}


def set_arancel(
	*,
	doctype: str,
	name: str,
	item: str | None = None,
	rate: float | int | str | None = None,
) -> dict[str, Any]:
	"""Actualiza ítem de arancel y tarifa estándar ERPNext."""
	if doctype not in ARANCEL_DOCTYPES:
		frappe.throw(frappe._("DocType no soportado para arancel."))
	if not frappe.db.exists(doctype, name):
		frappe.throw(frappe._("Documento no encontrado."), frappe.DoesNotExistError)

	previous_item = (frappe.db.get_value(doctype, name, "item") or "").strip()
	item_code = (item or "").strip() or previous_item
	if not item_code or not frappe.db.exists("Item", item_code):
		frappe.throw(frappe._("Ítem ERPNext inválido."))

	if rate is None:
		rate_value = _resolve_item_rate(item_code)
	else:
		rate_value = flt(rate)
		if rate_value < 0:
			frappe.throw(frappe._("La tarifa no puede ser negativa."))
		if rate_value == 0 and item_code != previous_item:
			resolved = _resolve_item_rate(item_code)
			if resolved > 0:
				rate_value = resolved

	frappe.db.set_value(doctype, name, "item", item_code, update_modified=True)
	frappe.db.set_value("Item", item_code, "standard_rate", rate_value, update_modified=True)
	_upsert_item_selling_price(item_code, rate_value)

	item_name = frappe.db.get_value("Item", item_code, "item_name") or item_code
	return {
		"doctype": doctype,
		"name": name,
		"item": item_code,
		"item_name": item_name,
		"rate": rate_value,
	}


def default_arancel_item_group() -> str:
	return (
		frappe.db.get_value("Item Group", {"name": "Ingresos por Actividades Deportivas"}, "name")
		or frappe.db.get_value("Item Group", {"name": ["like", "ICDPE / Aranceles%"]}, "name")
		or frappe.db.get_value("Item Group", {"name": ["like", "ICDPE%"]}, "name")
		or frappe.db.get_value("Item Group", {}, "name")
		or "All Item Groups"
	)


def _default_selling_price_list() -> str | None:
	return (
		frappe.get_single_value("Selling Settings", "selling_price_list")
		or frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
	)


def _upsert_item_selling_price(item_code: str, rate: float) -> None:
	"""Sincroniza `Item Price` en la lista de venta estándar (panel Secretaría)."""
	price_list = _default_selling_price_list()
	if not price_list:
		return

	existing = frappe.db.get_value(
		"Item Price",
		{"item_code": item_code, "price_list": price_list},
		"name",
	)
	if existing:
		frappe.db.set_value("Item Price", existing, "price_list_rate", rate, update_modified=True)
		return

	frappe.get_doc(
		{
			"doctype": "Item Price",
			"price_list": price_list,
			"item_code": item_code,
			"price_list_rate": rate,
		}
	).insert(ignore_permissions=True)


def create_arancel_item(
	*,
	item_code: str,
	item_name: str,
	standard_rate: float | int | str = 0,
) -> dict[str, Any]:
	"""Crea un Item de servicio ICDPE para aranceles; sin código lo genera desde el nombre."""
	title = (item_name or item_code or "").strip()
	if not title:
		frappe.throw(frappe._("Indique el nombre del arancel."))
	code = (item_code or "").strip() or suggest_arancel_item_code(title)
	if frappe.db.exists("Item", code):
		frappe.throw(frappe._("Ya existe un ítem con el código {0}.").format(code))

	rate_value = flt(standard_rate)
	if rate_value < 0:
		frappe.throw(frappe._("La tarifa no puede ser negativa."))

	doc = frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": title,
			"item_group": default_arancel_item_group(),
			"is_stock_item": 0,
			"is_sales_item": 1,
			"stock_uom": "Servicio",
			"standard_rate": 0,
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.set_value("Item", code, "standard_rate", rate_value, update_modified=True)
	_upsert_item_selling_price(code, rate_value)
	return {"item": doc.name, "rate": rate_value}


def update_actividad(
	*,
	name: str,
	titulo: str | None = None,
	usa_grupos: int | None = None,
	habilitada: int | None = None,
	orden: int | None = None,
	descripcion: str | None = None,
) -> dict[str, Any]:
	"""Actualiza metadatos de una actividad desde el panel Desk."""
	_ensure_actividad(name)
	doc = frappe.get_doc(ACTIVIDAD_DOCTYPE, name)

	if usa_grupos is not None and doc.usa_grupos and not int(usa_grupos):
		if _count_inscripciones_activas({"actividad": name, "grupo_actividad": ["is", "set"]}):
			frappe.throw(
				frappe._(
					"No se puede desactivar grupos/tiras: hay inscripciones activas con grupo."
				)
			)

	if habilitada is not None and not int(habilitada):
		if _count_inscripciones_activas({"actividad": name}):
			frappe.throw(
				frappe._(
					"No se puede deshabilitar la actividad: hay inscripciones activas."
				)
			)

	if titulo is not None:
		new_title = (titulo or "").strip()
		if not new_title:
			frappe.throw(frappe._("Indique el nombre de la actividad."))
		if new_title != doc.titulo:
			frappe.rename_doc(ACTIVIDAD_DOCTYPE, doc.name, new_title, force=True)
			doc = frappe.get_doc(ACTIVIDAD_DOCTYPE, new_title)

	if usa_grupos is not None:
		doc.usa_grupos = 1 if int(usa_grupos) else 0
	if habilitada is not None:
		doc.habilitada = 1 if int(habilitada) else 0
	if orden is not None:
		doc.orden = int(orden)
	if descripcion is not None:
		doc.descripcion = descripcion

	doc.save(ignore_permissions=True)
	return {
		"name": doc.name,
		"titulo": doc.titulo,
		"usa_grupos": bool(doc.usa_grupos),
		"habilitada": bool(doc.habilitada),
		"orden": doc.orden,
		"descripcion": doc.descripcion or "",
	}


def update_grupo(
	*,
	name: str,
	titulo: str | None = None,
	orden: int | None = None,
	habilitada: int | None = None,
) -> dict[str, str]:
	"""Actualiza un Grupo Actividad; renombra si cambia el título."""
	_ensure_grupo(name)
	doc = frappe.get_doc(GRUPO_DOCTYPE, name)

	if habilitada is not None and not int(habilitada):
		if _count_inscripciones_activas({"grupo_actividad": name}):
			frappe.throw(
				frappe._("No se puede deshabilitar el grupo: hay inscripciones activas.")
			)

	if titulo is not None:
		new_title = (titulo or "").strip()
		if not new_title:
			frappe.throw(frappe._("Indique el nombre del grupo / tira."))
		doc.titulo = new_title

	if orden is not None:
		doc.orden = int(orden)
	if habilitada is not None:
		doc.habilitada = 1 if int(habilitada) else 0

	new_name = doc._build_name()
	if new_name != doc.name:
		doc.save(ignore_permissions=True)
		frappe.rename_doc(GRUPO_DOCTYPE, doc.name, new_name, force=True)
		doc = frappe.get_doc(GRUPO_DOCTYPE, new_name)
	else:
		doc.save(ignore_permissions=True)

	return {"name": doc.name, "titulo": doc.titulo}


def update_equipo(
	*,
	name: str,
	titulo: str | None = None,
	orden: int | None = None,
	habilitada: int | None = None,
) -> dict[str, str]:
	"""Actualiza un Equipo Actividad; renombra si cambia el título."""
	if not frappe.db.exists(EQUIPO_DOCTYPE, name):
		frappe.throw(frappe._("Equipo no encontrado."), frappe.DoesNotExistError)
	doc = frappe.get_doc(EQUIPO_DOCTYPE, name)

	if habilitada is not None and not int(habilitada):
		if _count_inscripciones_activas({"equipo_actividad": name}):
			frappe.throw(
				frappe._("No se puede deshabilitar el equipo: hay inscripciones activas.")
			)

	if titulo is not None:
		new_title = (titulo or "").strip()
		if not new_title:
			frappe.throw(frappe._("Indique el nombre del equipo / categoría."))
		doc.titulo = new_title

	if orden is not None:
		doc.orden = int(orden)
	if habilitada is not None:
		doc.habilitada = 1 if int(habilitada) else 0

	new_name = doc._build_name()
	if new_name != doc.name:
		doc.save(ignore_permissions=True)
		frappe.rename_doc(EQUIPO_DOCTYPE, doc.name, new_name, force=True)
		doc = frappe.get_doc(EQUIPO_DOCTYPE, new_name)
	else:
		doc.save(ignore_permissions=True)

	return {"name": doc.name, "titulo": doc.titulo}


def _format_actividad_row(row: dict[str, Any]) -> dict[str, Any]:
	item = row.get("item") or ""
	monto_cto = flt(row.get("monto_cuota_complementaria") or 0)
	return {
		"name": row["name"],
		"titulo": row.get("titulo") or row["name"],
		"usa_grupos": bool(row.get("usa_grupos")),
		"orden": row.get("orden") or 0,
		"descripcion": row.get("descripcion") or "",
		"item": item,
		"rate": _resolve_item_rate(item),
		"monto_cuota_complementaria": monto_cto,
		"titulo_cuota_complementaria": (row.get("titulo_cuota_complementaria") or "").strip(),
	}


def _format_grupo_row(row: dict[str, Any]) -> dict[str, Any]:
	item = row.get("item") or ""
	monto_cto = flt(row.get("monto_cuota_complementaria") or 0)
	return {
		"name": row["name"],
		"titulo": row.get("titulo") or row["name"],
		"actividad": row.get("actividad"),
		"item": item,
		"rate": _resolve_item_rate(item),
		"monto_cuota_complementaria": monto_cto,
		"titulo_cuota_complementaria": (row.get("titulo_cuota_complementaria") or "").strip(),
	}


def _format_equipo_row(
	row: dict[str, Any],
	*,
	grupo_item: str = "",
	actividad_item: str = "",
	grupo_cto: float = 0.0,
	actividad_cto: float = 0.0,
	grupo_cto_titulo: str = "",
	actividad_cto_titulo: str = "",
) -> dict[str, Any]:
	item = row.get("item") or ""
	equipo_cto = flt(row.get("monto_cuota_complementaria") or 0)
	equipo_cto_titulo = (row.get("titulo_cuota_complementaria") or "").strip()
	arancel = resolve_arancel_efectivo_from_chain(
		equipo_item=item,
		grupo_item=grupo_item,
		actividad_item=actividad_item,
	)
	cto = resolve_cuota_complementaria_from_chain(
		equipo_monto=equipo_cto,
		grupo_monto=grupo_cto,
		actividad_monto=actividad_cto,
		equipo_titulo=equipo_cto_titulo,
		grupo_titulo=grupo_cto_titulo,
		actividad_titulo=actividad_cto_titulo,
	)
	return {
		"name": row["name"],
		"titulo": row.get("titulo") or row["name"],
		"grupo_actividad": row.get("grupo_actividad"),
		"item": item,
		"rate": _resolve_item_rate(item),
		"arancel": arancel,
		"monto_cuota_complementaria": equipo_cto,
		"titulo_cuota_complementaria": equipo_cto_titulo,
		"cuota_complementaria": cto,
	}


def format_arancel_resumen_texto(arancel: dict[str, Any] | None) -> str:
	"""Texto plano para Desk (sin markup HTML de Currency / formatters)."""
	data = arancel or {}
	item = (data.get("item") or "").strip()
	if not item:
		return str(frappe._("Sin arancel asignado (equipo / grupo / actividad)."))
	label = (data.get("item_name") or item).strip()
	rate = flt(data.get("rate") or 0)
	origen = (data.get("origen") or "Sin arancel").strip()
	# Monto como número localizable, nunca HTML.
	rate_label = f"{rate:,.2f}".rstrip("0").rstrip(".")
	return str(
		frappe._("Arancel efectivo: {0} — ${1} (origen: {2})").format(label, rate_label, origen)
	)


def _arancel_payload(item_code: str, origen: str) -> dict[str, Any]:
	code = (item_code or "").strip()
	if not code:
		payload = {"item": "", "item_name": "", "rate": 0.0, "origen": "Sin arancel"}
		payload["resumen_texto"] = format_arancel_resumen_texto(payload)
		return payload
	item_name = frappe.db.get_value("Item", code, "item_name") or code
	payload = {
		"item": code,
		"item_name": item_name,
		"rate": _resolve_item_rate(code),
		"origen": origen,
	}
	payload["resumen_texto"] = format_arancel_resumen_texto(payload)
	return payload


def resolve_arancel_efectivo_from_chain(
	*,
	equipo_item: str | None = None,
	grupo_item: str | None = None,
	actividad_item: str | None = None,
) -> dict[str, Any]:
	"""Cascada de cobro: equipo → grupo → actividad."""
	if (equipo_item or "").strip():
		return _arancel_payload(equipo_item or "", "Equipo")
	if (grupo_item or "").strip():
		return _arancel_payload(grupo_item or "", "Grupo")
	if (actividad_item or "").strip():
		return _arancel_payload(actividad_item or "", "Actividad")
	return _arancel_payload("", "Sin arancel")


def resolve_cuota_complementaria_from_chain(
	*,
	equipo_monto: float | int | None = None,
	grupo_monto: float | int | None = None,
	actividad_monto: float | int | None = None,
	equipo_titulo: str | None = None,
	grupo_titulo: str | None = None,
	actividad_titulo: str | None = None,
) -> dict[str, Any]:
	"""Cascada CTO COMP: equipo → grupo → actividad (monto > 0 cuenta como definido)."""
	eq = flt(equipo_monto or 0)
	if eq > 0:
		return {
			"monto": eq,
			"titulo": (equipo_titulo or "").strip(),
			"origen": "Equipo",
		}
	gr = flt(grupo_monto or 0)
	if gr > 0:
		return {
			"monto": gr,
			"titulo": (grupo_titulo or "").strip(),
			"origen": "Grupo",
		}
	act = flt(actividad_monto or 0)
	if act > 0:
		return {
			"monto": act,
			"titulo": (actividad_titulo or "").strip(),
			"origen": "Actividad",
		}
	return {"monto": 0.0, "titulo": "", "origen": "Sin cuota complementaria"}


def resolve_cuota_complementaria_efectiva_equipo(equipo_name: str) -> dict[str, Any]:
	"""Cuota complementaria efectiva para un Equipo Actividad (cascada)."""
	name = (equipo_name or "").strip()
	if not name or not frappe.db.exists(EQUIPO_DOCTYPE, name):
		frappe.throw(frappe._("Equipo no encontrado."), frappe.DoesNotExistError)

	equipo = frappe.db.get_value(
		EQUIPO_DOCTYPE,
		name,
		["monto_cuota_complementaria", "titulo_cuota_complementaria", "grupo_actividad"],
		as_dict=True,
	)
	grupo_monto = 0.0
	actividad_monto = 0.0
	grupo_titulo = ""
	actividad_titulo = ""
	grupo_name = (equipo.grupo_actividad or "").strip() if equipo else ""
	if grupo_name and frappe.db.exists(GRUPO_DOCTYPE, grupo_name):
		grupo = frappe.db.get_value(
			GRUPO_DOCTYPE,
			grupo_name,
			["monto_cuota_complementaria", "titulo_cuota_complementaria", "actividad"],
			as_dict=True,
		)
		grupo_monto = flt(grupo.monto_cuota_complementaria) if grupo else 0.0
		grupo_titulo = (grupo.titulo_cuota_complementaria or "").strip() if grupo else ""
		actividad_name = (grupo.actividad or "").strip() if grupo else ""
		if actividad_name and frappe.db.exists(ACTIVIDAD_DOCTYPE, actividad_name):
			act = frappe.db.get_value(
				ACTIVIDAD_DOCTYPE,
				actividad_name,
				["monto_cuota_complementaria", "titulo_cuota_complementaria"],
				as_dict=True,
			)
			actividad_monto = flt(act.monto_cuota_complementaria) if act else 0.0
			actividad_titulo = (
				(act.titulo_cuota_complementaria or "").strip() if act else ""
			)

	return resolve_cuota_complementaria_from_chain(
		equipo_monto=flt(equipo.monto_cuota_complementaria) if equipo else 0.0,
		grupo_monto=grupo_monto,
		actividad_monto=actividad_monto,
		equipo_titulo=(equipo.titulo_cuota_complementaria or "").strip() if equipo else "",
		grupo_titulo=grupo_titulo,
		actividad_titulo=actividad_titulo,
	)


def resolve_arancel_efectivo_equipo(equipo_name: str) -> dict[str, Any]:
	"""Arancel efectivo de cobro para un Equipo Actividad (cascada)."""
	name = (equipo_name or "").strip()
	if not name or not frappe.db.exists(EQUIPO_DOCTYPE, name):
		frappe.throw(frappe._("Equipo no encontrado."), frappe.DoesNotExistError)

	equipo = frappe.db.get_value(
		EQUIPO_DOCTYPE,
		name,
		["item", "grupo_actividad"],
		as_dict=True,
	)
	grupo_item = ""
	actividad_item = ""
	grupo_name = (equipo.grupo_actividad or "").strip() if equipo else ""
	if grupo_name and frappe.db.exists(GRUPO_DOCTYPE, grupo_name):
		grupo = frappe.db.get_value(
			GRUPO_DOCTYPE,
			grupo_name,
			["item", "actividad"],
			as_dict=True,
		)
		grupo_item = (grupo.item or "") if grupo else ""
		actividad_name = (grupo.actividad or "").strip() if grupo else ""
		if actividad_name and frappe.db.exists(ACTIVIDAD_DOCTYPE, actividad_name):
			actividad_item = frappe.db.get_value(ACTIVIDAD_DOCTYPE, actividad_name, "item") or ""

	return resolve_arancel_efectivo_from_chain(
		equipo_item=(equipo.item or "") if equipo else "",
		grupo_item=grupo_item,
		actividad_item=actividad_item,
	)


def _resolve_item_rate(item_code: str) -> float:
	if not item_code or not frappe.db.exists("Item", item_code):
		return 0.0
	return flt(frappe.db.get_value("Item", item_code, "standard_rate"))


def resolve_item_arancel_rate(item_code: str) -> float:
	"""Tarifa estándar del ítem ERP para el panel de actividades."""
	return _resolve_item_rate((item_code or "").strip())


def _ensure_actividad(name: str) -> None:
	if not frappe.db.exists(ACTIVIDAD_DOCTYPE, name):
		frappe.throw(frappe._("Actividad no encontrada."), frappe.DoesNotExistError)


def _ensure_grupo(name: str) -> None:
	if not frappe.db.exists(GRUPO_DOCTYPE, name):
		frappe.throw(frappe._("Grupo no encontrado."), frappe.DoesNotExistError)


def _count_inscripciones_activas(filters: dict[str, Any]) -> int:
	return frappe.db.count(INSCRIPCION_DOCTYPE, {**filters, "estado": "Activa"})
