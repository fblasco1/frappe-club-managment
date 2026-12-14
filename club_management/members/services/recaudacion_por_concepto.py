"""Informe de recaudación imputada por concepto del informe de cobranza.

Spec: `club_management/specs/informe_rendicion_cobranza_secretaria.md` (fase 2)
"""

from __future__ import annotations

import unicodedata
from datetime import date
from typing import Any

import frappe
from frappe import _
from frappe.utils import flt, getdate, today

from club_management.members.services.cobranza_manual import (
	SALES_INVOICE_DOCTYPE,
	_campo_periodo_cobro,
	_campo_socio_en,
	erpnext_cobranza_disponible,
	label_concepto_historial,
)
from club_management.members.services.concepto_informe_label import (
	agrupacion_tipo_concepto,
)
from club_management.members.services.modos_pago_desk import DESK_MODOS_PAGO_COBRANZA
from club_management.members.services.socio_operaciones_secretaria import (
	ensure_secretaria_operacion_access,
)
from club_management.scripts.informe_concepto_cobranza import concepto_informe_desde_pe

_AGRUPACIONES_VALIDAS = frozenset({"Cuota", "Arancel", "CTO COMP", "Federativa", "Otro"})
VISTA_PAGOS_DIA = "Pagos del día"


def _label_medio(mode: str) -> str:
	for row in DESK_MODOS_PAGO_COBRANZA:
		if row["value"] == mode:
			return _(row["label"])
	return mode


def _fold_sort_key(value: str | None) -> str:
	text = unicodedata.normalize("NFKD", value or "")
	return "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()


def _parse_filters(filters: dict[str, Any] | None) -> dict[str, Any]:
	raw = filters or {}
	fecha_desde = getdate(raw.get("fecha_desde") or today())
	fecha_hasta = getdate(raw.get("fecha_hasta") or today())
	if fecha_hasta < fecha_desde:
		fecha_desde, fecha_hasta = fecha_hasta, fecha_desde
	agrupaciones = [
		val for val in parse_actividades_filtro(raw.get("agrupacion")) if val in _AGRUPACIONES_VALIDAS
	]
	medios_pago = parse_actividades_filtro(raw.get("medio_pago"))
	return {
		"fecha_desde": fecha_desde,
		"fecha_hasta": fecha_hasta,
		"periodo_cobro": (raw.get("periodo_cobro") or "").strip(),
		"agrupacion": agrupaciones[0] if len(agrupaciones) == 1 else "",
		"agrupaciones": agrupaciones,
		"solo_cuotas_sociales": bool(raw.get("solo_cuotas_sociales")),
		"medio_pago": medios_pago[0] if len(medios_pago) == 1 else "",
		"medios_pago": medios_pago,
		"actividades": parse_actividades_filtro(raw.get("actividades")),
		"grupos": parse_actividades_filtro(raw.get("grupos")),
		# Por defecto True: filtrar actividades (ej. sin Colonia) conserva cuotas / otros.
		"incluir_sin_actividad": _parse_bool_flag(raw.get("incluir_sin_actividad"), default=True),
	}


def _parse_bool_flag(raw: Any, *, default: bool = True) -> bool:
	"""Normaliza Check / Select Sí|No / bool / '0'|'1' de filtros Desk."""
	if raw is None or raw == "":
		return default
	if isinstance(raw, bool):
		return raw
	if isinstance(raw, (int, float)):
		return bool(raw)
	text = str(raw).strip().lower()
	# Query Report omite Check=0; el filtro UI usa Select "Sí"/"No" (ambos truthy).
	if text in ("0", "false", "no", "off", "n"):
		return False
	if text in ("1", "true", "yes", "si", "sí", "on", "s"):
		return True
	return default


def parse_actividades_filtro(raw: Any) -> list[str]:
	"""Normaliza el MultiSelectList de actividades (lista, JSON o texto)."""
	if not raw:
		return []
	values: Any = raw
	if isinstance(raw, str):
		text = raw.strip()
		if not text:
			return []
		if text.startswith("["):
			try:
				parsed = frappe.parse_json(text)
			except Exception:
				parsed = None
			values = parsed if isinstance(parsed, list) else [text]
		else:
			values = [part.strip() for part in text.split(",") if part.strip()]
	if not isinstance(values, list):
		return []
	out: list[str] = []
	for value in values:
		if isinstance(value, dict):
			value = value.get("value") or value.get("name") or ""
		text = str(value or "").strip()
		if text and text not in out:
			out.append(text)
	return out


def _empty_informe(
	fecha_desde: date,
	fecha_hasta: date,
	actividades: list[str] | None = None,
	grupos: list[str] | None = None,
	*,
	incluir_sin_actividad: bool = True,
) -> dict[str, Any]:
	return {
		"fecha_desde": str(fecha_desde),
		"fecha_hasta": str(fecha_hasta),
		"lineas": [],
		"por_concepto": [],
		"por_actividad": [],
		"por_medio": [],
		"total": 0.0,
		"actividades": list(actividades or []),
		"grupos": list(grupos or []),
		"incluir_sin_actividad": bool(incluir_sin_actividad),
	}


def _catalogo_actividades() -> dict[str, Any]:
	"""Ítem y textos de concepto → Actividad y Grupo Actividad (arancel, grupo, equipo, CTO COMP)."""
	from club_management.scripts.informe_concepto_cobranza import (
		canonicalizar_titulo_cuota_complementaria,
		es_cuota_complementaria,
	)

	items: dict[str, str] = {}
	exactos: dict[str, str] = {}
	contenidos: list[tuple[str, str]] = []
	grupo_items: dict[str, str] = {}
	grupo_exactos: dict[str, str] = {}
	grupo_contenidos: list[tuple[str, str]] = []

	def _vincular(texto: str | None, actividad: str, *, contenido: bool = False) -> None:
		if not texto or not actividad:
			return
		variantes = [texto]
		if es_cuota_complementaria(texto):
			variantes.append(canonicalizar_titulo_cuota_complementaria(texto))
		for raw_txt in variantes:
			clave = _fold_sort_key(raw_txt)
			if not clave:
				continue
			exactos.setdefault(clave, actividad)
			if contenido and len(clave) >= 8:
				contenidos.append((clave, actividad))

	def _vincular_grupo(texto: str | None, grupo: str, *, contenido: bool = False) -> None:
		if not texto or not grupo:
			return
		variantes = [texto]
		if es_cuota_complementaria(texto):
			variantes.append(canonicalizar_titulo_cuota_complementaria(texto))
		for raw_txt in variantes:
			clave = _fold_sort_key(raw_txt)
			if not clave:
				continue
			grupo_exactos.setdefault(clave, grupo)
			if contenido and len(clave) >= 8:
				grupo_contenidos.append((clave, grupo))

	for row in frappe.get_all(
		"Actividad",
		fields=["name", "titulo", "item", "titulo_cuota_complementaria", "es_temporada"],
	):
		actividad = row.name
		if row.item:
			items[row.item] = actividad
		es_temp = bool(getattr(row, "es_temporada", 0)) or not row.item
		_vincular(row.titulo, actividad, contenido=es_temp)
		_vincular(row.titulo_cuota_complementaria, actividad, contenido=True)

	grupo_actividad: dict[str, str] = {}
	grupos_por_actividad: dict[str, list[dict[str, Any]]] = {}
	for row in frappe.get_all(
		"Grupo Actividad",
		fields=["name", "titulo", "actividad", "item", "titulo_cuota_complementaria"],
	):
		if not row.actividad:
			continue
		grupo_actividad[row.name] = row.actividad
		grupos_por_actividad.setdefault(row.actividad, []).append(row)
		if row.item:
			items[row.item] = row.actividad
			grupo_items[row.item] = row.name
		_vincular(row.titulo_cuota_complementaria, row.actividad, contenido=True)
		_vincular_grupo(row.titulo_cuota_complementaria, row.name, contenido=True)

	# Actividades de temporada (ej. Colonia de Verano 2026-2027): sus paquetes no viven en
	# Actividad.item ni Grupo Actividad.item, sino como ítems con prefijo "{TITULO} - …".
	for act_row in frappe.get_all(
		"Actividad",
		filters={"es_temporada": 1},
		fields=["name", "titulo"],
	):
		titulo_act = (act_row.titulo or act_row.name or "").strip()
		if not titulo_act:
			continue
		prefix_upper = f"{titulo_act.upper()} - "
		temp_items = frappe.get_all(
			"Item",
			filters={"is_stock_item": 0, "item_name": ["like", f"{prefix_upper}%"]},
			fields=["name", "item_name"],
		)
		grupos_act = grupos_por_actividad.get(act_row.name) or []
		for it in temp_items:
			items[it.name] = act_row.name
			_vincular(it.item_name, act_row.name)
			folded_name = f" - {_fold_sort_key(it.item_name)} - "
			for grp in grupos_act:
				partes = [
					_fold_sort_key(p.strip())
					for p in (grp.titulo or "").split("/")
					if p.strip()
				]
				if partes and all(f" - {parte} - " in folded_name for parte in partes):
					grupo_items[it.name] = grp.name
					_vincular_grupo(it.item_name, grp.name)
					break

	for row in frappe.get_all(
		"Equipo Actividad",
		fields=["grupo_actividad", "item", "titulo_cuota_complementaria"],
	):
		actividad = grupo_actividad.get(row.grupo_actividad or "")
		if not actividad:
			continue
		if row.item:
			items[row.item] = actividad
			if row.grupo_actividad:
				grupo_items[row.item] = row.grupo_actividad
		_vincular(row.titulo_cuota_complementaria, actividad, contenido=True)
		if row.grupo_actividad:
			_vincular_grupo(row.titulo_cuota_complementaria, row.grupo_actividad, contenido=True)

	# Pases únicos de Gimnasio Fitness (quincena, entrenamiento por hora, personalizado)
	# no están en Actividad.item ni Grupo Actividad.item: vincularlos desde GYM_ITEM_CODES.
	from club_management.activities.data.otras_actividades_aranceles_icdpe import GYM_ITEM_CODES

	if frappe.db.exists("Actividad", "Gimnasio Fitness"):
		for gym_code in GYM_ITEM_CODES:
			items.setdefault(gym_code, "Gimnasio Fitness")

	if items:
		for it in frappe.get_all(
			"Item",
			filters={"name": ["in", list(items)]},
			fields=["name", "item_name"],
		):
			_vincular(it.item_name, items[it.name])
			if it.name in grupo_items:
				_vincular_grupo(it.item_name, grupo_items[it.name])

	return {
		"items": items,
		"exactos": exactos,
		"contenidos": contenidos,
		"grupo_items": grupo_items,
		"grupo_exactos": grupo_exactos,
		"grupo_contenidos": grupo_contenidos,
	}


def _actividad_de_linea(
	item_code: str | None,
	concepto: str,
	catalogo: dict[str, Any],
) -> str | None:
	code = (item_code or "").strip()
	if code and code in catalogo.get("items", {}):
		return catalogo["items"][code]
	clave = _fold_sort_key(concepto)
	if clave in catalogo.get("exactos", {}):
		return catalogo["exactos"][clave]
	mejor: str | None = None
	mejor_len = 0
	for texto, actividad in catalogo.get("contenidos", []):
		if texto in clave and len(texto) > mejor_len:
			mejor = actividad
			mejor_len = len(texto)
	return mejor


def _grupo_de_linea(
	item_code: str | None,
	concepto: str,
	catalogo: dict[str, Any],
) -> str | None:
	code = (item_code or "").strip()
	if code and code in catalogo.get("grupo_items", {}):
		return catalogo["grupo_items"][code]
	clave = _fold_sort_key(concepto)
	if clave in catalogo.get("grupo_exactos", {}):
		return catalogo["grupo_exactos"][clave]
	mejor: str | None = None
	mejor_len = 0
	for texto, grupo in catalogo.get("grupo_contenidos", []):
		if texto in clave and len(texto) > mejor_len:
			mejor = grupo
			mejor_len = len(texto)
	return mejor


def _linea_pasa_filtros(
	concepto: str,
	*,
	agrupacion: str = "",
	agrupaciones: list[str] | None = None,
	solo_cuotas_sociales: bool = False,
) -> bool:
	tipo = agrupacion_tipo_concepto(concepto)
	if solo_cuotas_sociales and tipo != "Cuota":
		return False
	if agrupaciones:
		if tipo not in agrupaciones:
			return False
	elif agrupacion and tipo != agrupacion:
		return False
	return True


def get_informe_recaudacion_por_concepto(filters: dict[str, Any] | None = None) -> dict[str, Any]:
	"""Recaudación imputada en un rango, con etiquetas del informe manual."""
	ensure_secretaria_operacion_access()
	parsed = _parse_filters(filters)
	fecha_desde = parsed["fecha_desde"]
	fecha_hasta = parsed["fecha_hasta"]
	def _vacio() -> dict[str, Any]:
		return _empty_informe(
			fecha_desde,
			fecha_hasta,
			parsed["actividades"],
			parsed["grupos"],
			incluir_sin_actividad=parsed["incluir_sin_actividad"],
		)

	if not erpnext_cobranza_disponible():
		return _vacio()

	campo_socio = _campo_socio_en(SALES_INVOICE_DOCTYPE)
	campo_periodo = _campo_periodo_cobro()

	pe_filters: dict[str, Any] = {
		"docstatus": 1,
		"payment_type": "Receive",
		"posting_date": ["between", [fecha_desde, fecha_hasta]],
	}
	if parsed["medios_pago"]:
		pe_filters["mode_of_payment"] = ["in", parsed["medios_pago"]]

	pe_rows = frappe.get_all(
		"Payment Entry",
		filters=pe_filters,
		fields=[
			"name",
			"posting_date",
			"mode_of_payment",
			"paid_amount",
			"received_amount",
			"reference_no",
			"remarks",
		],
		order_by="posting_date asc, creation asc",
	)
	if not pe_rows:
		return _vacio()

	pe_names = [row.name for row in pe_rows]
	refs = frappe.get_all(
		"Payment Entry Reference",
		filters={
			"parent": ["in", pe_names],
			"parenttype": "Payment Entry",
			"reference_doctype": SALES_INVOICE_DOCTYPE,
		},
		fields=["parent", "reference_name", "allocated_amount"],
	)
	refs_by_pe: dict[str, list[Any]] = {}
	invoice_names: set[str] = set()
	for ref in refs:
		refs_by_pe.setdefault(ref.parent, []).append(ref)
		invoice_names.add(ref.reference_name)

	if not invoice_names:
		return _vacio()

	invoice_fields = ["name", "customer"]
	if campo_socio:
		invoice_fields.append(campo_socio)
	if campo_periodo:
		invoice_fields.append(campo_periodo)

	invoice_meta: dict[str, dict[str, Any]] = {}
	for inv in frappe.get_all(
		SALES_INVOICE_DOCTYPE,
		filters={"name": ["in", list(invoice_names)]},
		fields=invoice_fields,
	):
		if parsed["periodo_cobro"] and campo_periodo:
			if (inv.get(campo_periodo) or "").strip() != parsed["periodo_cobro"]:
				continue
		invoice_meta[inv.name] = inv

	if not invoice_meta:
		return _vacio()

	lineas_by_inv: dict[str, list[dict[str, Any]]] = {}
	item_codes: set[str] = set()
	for row in frappe.get_all(
		"Sales Invoice Item",
		filters={"parent": ["in", list(invoice_meta)]},
		fields=["parent", "item_code", "description", "amount"],
		order_by="idx asc",
	):
		lineas_by_inv.setdefault(row.parent, []).append(row)
		if row.item_code:
			item_codes.add(row.item_code)

	item_name_by_code: dict[str, str] = {}
	if item_codes:
		for it in frappe.get_all(
			"Item",
			filters={"name": ["in", list(item_codes)]},
			fields=["name", "item_name"],
		):
			item_name_by_code[it.name] = it.item_name or ""

	socio_ids = {
		invoice_meta[name].get(campo_socio)
		for name in invoice_meta
		if campo_socio and invoice_meta.get(name, {}).get(campo_socio)
	}
	socio_names: dict[str, dict[str, Any]] = {}
	if socio_ids:
		socio_fields = ["name", "nombre", "apellido", "categoria"]
		meta = frappe.get_meta("Socio")
		if meta.has_field("numero_socio"):
			socio_fields.append("numero_socio")
		if meta.has_field("nro_socio_padron"):
			socio_fields.append("nro_socio_padron")
		for s in frappe.get_all(
			"Socio",
			filters={"name": ["in", list(socio_ids)]},
			fields=socio_fields,
		):
			socio_names[s.name] = s

	lineas: list[dict[str, Any]] = []
	por_concepto: dict[str, float] = {}
	por_medio: dict[str, float] = {}
	actividad_por_concepto: dict[str, str] = {}
	total = 0.0
	pe_by_name = {row.name: row for row in pe_rows}
	seleccion_actividades = set(parsed["actividades"])
	seleccion_grupos = set(parsed["grupos"])
	catalogo_actividades = _catalogo_actividades()

	def _add_concepto(concepto: str, amount: float, *, actividad: str | None = None) -> None:
		por_concepto[concepto] = por_concepto.get(concepto, 0.0) + flt(amount)
		if actividad:
			actividad_por_concepto.setdefault(concepto, actividad)

	for pe_name, ref_rows in refs_by_pe.items():
		pe = pe_by_name.get(pe_name)
		if not pe:
			continue
		mode = pe.mode_of_payment or _("Sin medio")

		for ref in ref_rows:
			if ref.reference_name not in invoice_meta:
				continue
			allocated = flt(ref.allocated_amount)
			if allocated <= 0:
				continue

			inv = invoice_meta[ref.reference_name]
			inv_socio = inv.get(campo_socio) if campo_socio else None
			socio = socio_names.get(inv_socio or "") or {}
			apellido = (socio.get("apellido") or "").strip()
			nombre = (socio.get("nombre") or "").strip()
			label = f"{apellido}, {nombre}".strip(", ") or (inv_socio or "")
			periodo = (inv.get(campo_periodo) or "").strip() if campo_periodo else ""
			nro_socio = socio.get("numero_socio") or socio.get("nro_socio_padron") or ""
			categoria = socio.get("categoria")

			inv_lineas = lineas_by_inv.get(ref.reference_name) or []

			def _append(concepto: str, amount: float, *, item_code: str | None = None) -> None:
				if not _linea_pasa_filtros(
					concepto,
					agrupacion=parsed["agrupacion"],
					agrupaciones=parsed["agrupaciones"],
					solo_cuotas_sociales=parsed["solo_cuotas_sociales"],
				):
					return
				actividad = _actividad_de_linea(item_code, concepto, catalogo_actividades)
				if seleccion_actividades:
					if not actividad:
						if not parsed["incluir_sin_actividad"]:
							return
					elif actividad not in seleccion_actividades:
						return
				if seleccion_grupos:
					grupo = _grupo_de_linea(item_code, concepto, catalogo_actividades)
					if grupo not in seleccion_grupos:
						return
				nonlocal total
				amount_f = flt(amount)
				total += amount_f
				por_medio[mode] = por_medio.get(mode, 0.0) + amount_f
				_add_concepto(concepto, amount_f, actividad=actividad)
				lineas.append(
					{
						"concepto_informe": concepto,
						"actividad": actividad or "",
						"posting_date": pe.posting_date,
						"socio": inv_socio,
						"nro_socio": str(nro_socio) if nro_socio is not None else "",
						"socio_label": label,
						"apellido": apellido,
						"nombre": nombre,
						"periodo": periodo,
						"mode_of_payment": mode,
						"paid_amount": amount_f,
						"payment_entry": pe_name,
						"sales_invoice": ref.reference_name,
					}
				)

			concepto_pe = concepto_informe_desde_pe(pe.reference_no, getattr(pe, "remarks", None))

			def _label_linea(line: Any) -> str:
				return label_concepto_historial(
					line.item_code,
					line.description,
					categoria_socio=categoria,
					item_name=item_name_by_code.get(line.item_code or "") or None,
				)

			def _match_linea_pe(concepto: str) -> Any | None:
				pe_u = (concepto or "").strip().upper()
				if not pe_u:
					return None
				for line in inv_lineas:
					label_u = _label_linea(line).upper()
					desc_u = (line.description or "").strip().upper()
					name_u = (item_name_by_code.get(line.item_code or "") or "").strip().upper()
					if pe_u in label_u or label_u in pe_u:
						return line
					if pe_u in desc_u or pe_u in name_u:
						return line
					if "CUOTA SOCIAL" in pe_u and "CUOTA SOCIAL" in label_u:
						return line
				return None

			line_total = sum(flt(line.amount) for line in inv_lineas)

			if concepto_pe:
				matched = _match_linea_pe(concepto_pe)
				if matched:
					_append(_label_linea(matched), allocated, item_code=matched.item_code)
					continue
				if len(inv_lineas) == 1:
					_append(
						_label_linea(inv_lineas[0]),
						allocated,
						item_code=inv_lineas[0].item_code,
					)
					continue
				# PE indica concepto pero no hay match de línea: etiquetar sin genéricos
				concepto = label_concepto_historial(
					None,
					concepto_pe,
					categoria_socio=categoria,
				)
				_append(concepto, allocated)
				continue

			if not inv_lineas or line_total <= 0:
				concepto = _("Sin concepto")
				_append(concepto, allocated)
				continue

			if len(inv_lineas) == 1:
				_append(
					_label_linea(inv_lineas[0]),
					allocated,
					item_code=inv_lineas[0].item_code,
				)
				continue

			acumulado = 0.0
			for idx, line in enumerate(inv_lineas):
				if idx == len(inv_lineas) - 1:
					parte = flt(allocated - acumulado)
				else:
					parte = flt(allocated * (flt(line.amount) / line_total))
					acumulado += parte
				_append(_label_linea(line), parte, item_code=line.item_code)

	lineas.sort(
		key=lambda row: (
			_fold_sort_key(row.get("concepto_informe")),
			_fold_sort_key(row.get("apellido")),
			_fold_sort_key(row.get("nombre")),
			str(row.get("payment_entry") or ""),
		)
	)

	def _concepto_sort_key(name: str) -> tuple[int, str]:
		if agrupacion_tipo_concepto(name) == "Cuota":
			return (0, _fold_sort_key(name))
		return (1, _fold_sort_key(name))

	por_concepto_sorted = [
		{"concepto": k, "total": flt(v)}
		for k, v in sorted(por_concepto.items(), key=lambda item: _concepto_sort_key(item[0]))
	]

	label_cuotas = _("Cuotas sociales")
	label_otros = _("Otros conceptos")
	grupos_totales: dict[str, dict[str, Any]] = {}
	for row in por_concepto_sorted:
		concepto = row["concepto"]
		act = actividad_por_concepto.get(concepto)
		if act:
			grupo_key = act
		elif agrupacion_tipo_concepto(concepto) == "Cuota":
			grupo_key = label_cuotas
		else:
			grupo_key = label_otros
		bucket = grupos_totales.setdefault(
			grupo_key,
			{"actividad": grupo_key, "total": 0.0, "conceptos": []},
		)
		bucket["total"] = flt(bucket["total"]) + flt(row["total"])
		bucket["conceptos"].append(row)

	def _actividad_sort_key(name: str) -> tuple[int, str]:
		if name == label_cuotas:
			return (0, "")
		if name == label_otros:
			return (2, "")
		return (1, _fold_sort_key(name))

	por_actividad = [
		grupos_totales[k] for k in sorted(grupos_totales, key=_actividad_sort_key)
	]

	return {
		"fecha_desde": str(fecha_desde),
		"fecha_hasta": str(fecha_hasta),
		"lineas": lineas,
		"por_concepto": por_concepto_sorted,
		"por_actividad": por_actividad,
		"por_medio": [
			{"mode_of_payment": k, "total": flt(v)} for k, v in sorted(por_medio.items())
		],
		"total": flt(total),
		"actividades": list(parsed["actividades"]),
		"grupos": list(parsed["grupos"]),
		"incluir_sin_actividad": bool(parsed["incluir_sin_actividad"]),
	}


def get_recaudacion_por_concepto_report_columns() -> list[dict[str, Any]]:
	return [
		{"label": _("Concepto"), "fieldname": "concepto_informe", "fieldtype": "Data", "width": 200},
		{"label": _("Fecha cobro"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Nº socio"), "fieldname": "nro_socio", "fieldtype": "Data", "width": 90},
		{"label": _("Socio"), "fieldname": "socio_label", "fieldtype": "Data", "width": 180},
		{"label": _("Período"), "fieldname": "periodo", "fieldtype": "Data", "width": 80},
		{"label": _("Medio"), "fieldname": "mode_of_payment", "fieldtype": "Data", "width": 120},
		{"label": _("Monto"), "fieldname": "paid_amount", "fieldtype": "Currency", "width": 110},
		{
			"label": _("Payment Entry"),
			"fieldname": "payment_entry",
			"fieldtype": "Link",
			"options": "Payment Entry",
			"width": 140,
		},
	]


def get_recaudacion_por_concepto_report_data(
	filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
	informe = get_informe_recaudacion_por_concepto(filters)
	rows: list[dict[str, Any]] = []
	for linea in informe["lineas"]:
		rows.append(
			{
				"concepto_informe": linea.get("concepto_informe"),
				"posting_date": linea.get("posting_date"),
				"nro_socio": linea.get("nro_socio"),
				"socio_label": linea.get("socio_label"),
				"periodo": linea.get("periodo"),
				"mode_of_payment": _label_medio(str(linea.get("mode_of_payment") or "")),
				"paid_amount": linea.get("paid_amount"),
				"payment_entry": linea.get("payment_entry"),
				"indent": 0,
			}
		)

	por_actividad = informe.get("por_actividad") or []
	if por_actividad:
		rows.append(
			{
				"concepto_informe": _("— Totales por actividad y concepto —"),
				"posting_date": None,
				"nro_socio": "",
				"socio_label": "",
				"periodo": "",
				"mode_of_payment": "",
				"paid_amount": None,
				"payment_entry": "",
				"indent": 0,
				"is_total_header": 1,
			}
		)
		for grupo in por_actividad:
			rows.append(
				{
					"concepto_informe": grupo["actividad"],
					"posting_date": None,
					"nro_socio": "",
					"socio_label": "",
					"periodo": "",
					"mode_of_payment": "",
					"paid_amount": grupo["total"],
					"payment_entry": "",
					"indent": 0,
					"is_total_group": 1,
				}
			)
			for row in grupo.get("conceptos") or []:
				rows.append(
					{
						"concepto_informe": _("Total {0}").format(row["concepto"]),
						"posting_date": None,
						"nro_socio": "",
						"socio_label": "",
						"periodo": "",
						"mode_of_payment": "",
						"paid_amount": row["total"],
						"payment_entry": "",
						"indent": 1,
						"is_total_item": 1,
					}
				)
	return rows


def get_recaudacion_por_concepto_report_summary(
	filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
	informe = get_informe_recaudacion_por_concepto(filters)
	summary: list[dict[str, Any]] = [
		{"value": informe["total"], "label": _("Total recaudado"), "datatype": "Currency"},
	]
	for row in informe["por_medio"]:
		summary.append(
			{
				"value": row["total"],
				"label": _label_medio(row["mode_of_payment"]),
				"datatype": "Currency",
			}
		)
	return summary


def get_recaudacion_unificada_report_columns(
	filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
	if (filters or {}).get("vista") == VISTA_PAGOS_DIA:
		columns = get_recaudacion_por_concepto_report_columns()
		by_field = {column["fieldname"]: column for column in columns}
		order = (
			"socio_label",
			"nro_socio",
			"posting_date",
			"concepto_informe",
			"periodo",
			"mode_of_payment",
			"paid_amount",
			"payment_entry",
		)
		return [by_field[fieldname] for fieldname in order]
	return get_recaudacion_por_concepto_report_columns()


def get_recaudacion_unificada_report_data(
	filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
	"""Normaliza filtros legado (`fecha` / vista Pagos del día) a rango Desde–Hasta."""
	raw = dict(filters or {})
	if raw.get("fecha") and not raw.get("fecha_desde"):
		raw["fecha_desde"] = raw["fecha"]
		raw["fecha_hasta"] = raw.get("fecha_hasta") or raw["fecha"]
	return get_recaudacion_por_concepto_report_data(raw)


def get_recaudacion_unificada_report_summary(
	filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
	raw = dict(filters or {})
	if raw.get("fecha") and not raw.get("fecha_desde"):
		raw["fecha_desde"] = raw["fecha"]
		raw["fecha_hasta"] = raw.get("fecha_hasta") or raw["fecha"]
	return get_recaudacion_por_concepto_report_summary(raw)
