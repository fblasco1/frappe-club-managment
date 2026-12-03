"""Resolución y endurecimiento del ítem de cuota federativa.

Spec: `club_management/specs/reclasificar_federativa_cargo_varios.md`,
`club_management/specs/cargo_extra_conceptos_y_facturacion.md`.
"""

from __future__ import annotations

import re
from typing import Any

import frappe
from frappe import _

from club_management.scripts.informe_concepto_cobranza import (
	normalizar_concepto_informe,
	resolver_item_codes_concepto,
)

ITEM_CARGO_VARIOS = "ICDPE-CARGO-VARIOS"
PREFIX_FEDERATIVA = "ICDPE-CUOTA-FEDERATIVA-"

_FED_TITULO_RE = re.compile(
	r"(C\.?\s*FED|CTO\s+FED|CUOTA\s+FEDER|FEDERATIVA)",
	re.I,
)


def titulo_es_cuota_federativa(texto: str | None) -> bool:
	"""True si el título/descripción corresponde a cuota federativa (no CTO COMP)."""
	norm = normalizar_concepto_informe(texto)
	if not norm:
		return False
	if norm.startswith("CTO COMP") or "CTO COMP" in norm:
		return False
	if "CTO FED" in norm or norm.startswith("C FED") or norm.startswith("C.FED"):
		return True
	if "CUOTA FEDER" in norm or "FEDERATIVA" in norm:
		return True
	return bool(_FED_TITULO_RE.search(norm))


def item_es_cuota_federativa(item_code: str | None) -> bool:
	code = (item_code or "").strip()
	return code.startswith(PREFIX_FEDERATIVA)


_FALLBACK_FED_ITEMS: tuple[str, ...] = (
	"ICDPE-CUOTA-FEDERATIVA-basquet-masculino",
	"ICDPE-CUOTA-FEDERATIVA-basquet-femenino",
	"ICDPE-CUOTA-FEDERATIVA-voley",
)


def _primer_item_federativa_existente(codes: tuple[str, ...] | list[str]) -> str | None:
	for code in codes:
		if item_es_cuota_federativa(code) and frappe.db.exists("Item", code):
			return code
	for code in codes:
		if code and frappe.db.exists("Item", code):
			return code
	for code in _FALLBACK_FED_ITEMS:
		if frappe.db.exists("Item", code):
			return code
	return None


def resolve_item_federativa_desde_titulo(
	titulo: str | None,
	*,
	socio: str | None = None,
) -> str | None:
	"""Ítem canónico FED desde título; None si no es federativa o no resuelve."""
	if not titulo_es_cuota_federativa(titulo):
		return None
	# Forzar camino federativa: «CTO FED» ≡ «C FED» para el resolver del informe.
	norm_titulo = re.sub(r"(?i)^CTO\s+FED\b", "C FED", (titulo or "").strip())
	codes = resolver_item_codes_concepto(norm_titulo, socio_name=socio)
	# Nunca aceptar arancel/otros: solo códigos FED (+ fallback canónico).
	fed_only = [c for c in codes if item_es_cuota_federativa(c)]
	return _primer_item_federativa_existente(fed_only)


def asegurar_item_federativa_en_cargo(doc: Any) -> str | None:
	"""Remapea `doc.item` a FED canónico si el cargo es federativa.

	Returns el ítem efectivo (posiblemente remapeado), o None si no aplica.
	"""
	tipo = (getattr(doc, "tipo_cargo", None) or "").strip()
	titulo = (getattr(doc, "titulo", None) or "").strip()
	# Título manda: CTO COMP u otro no-FED no se remapea aunque tipo diga Federativa.
	if titulo:
		es_fed = titulo_es_cuota_federativa(titulo)
	else:
		es_fed = tipo == "Cuota Federativa"
	if not es_fed:
		return None

	actual = (getattr(doc, "item", None) or "").strip()
	if item_es_cuota_federativa(actual):
		return actual

	resolved = resolve_item_federativa_desde_titulo(
		titulo or tipo,
		socio=getattr(doc, "socio", None),
	)
	if not resolved:
		frappe.throw(
			_(
				"La cuota federativa debe usar un ítem ICDPE-CUOTA-FEDERATIVA-* "
				"(no se pudo resolver desde el título «{0}»)."
			).format(titulo or tipo),
			frappe.ValidationError,
		)
	doc.item = resolved
	return resolved


def item_code_efectivo_cargo(
	*,
	item_code: str | None,
	titulo: str | None,
	socio: str | None = None,
	tipo_cargo: str | None = None,
) -> str:
	"""Ítem a usar al facturar / armar deuda: remapea FED-as-VARIOS."""
	code = (item_code or "").strip()
	titulo_s = (titulo or "").strip()
	tipo = (tipo_cargo or "").strip()
	if titulo_s:
		es_fed = titulo_es_cuota_federativa(titulo_s)
	else:
		es_fed = tipo == "Cuota Federativa"
	if not es_fed:
		return code
	if item_es_cuota_federativa(code):
		return code
	resolved = resolve_item_federativa_desde_titulo(titulo_s or tipo, socio=socio)
	if resolved:
		return resolved
	if not code or code == ITEM_CARGO_VARIOS:
		frappe.throw(
			_(
				"No se pudo resolver ítem federativa para «{0}»; "
				"use ICDPE-CUOTA-FEDERATIVA-*."
			).format(titulo_s or tipo),
			frappe.ValidationError,
		)
	return code
