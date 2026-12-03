"""Reclasifica líneas CTO FED facturadas como ICDPE-CARGO-VARIOS.

Spec: `club_management/specs/reclasificar_federativa_cargo_varios.md`

    # Dry-run
    bench --site <site> execute \\
      club_management.scripts.reclasificar_federativa_cargo_varios.run \\
      --kwargs '{"periodo": "10/2026", "dry_run": true}'

    # Apply local
    bench --site <site> execute \\
      club_management.scripts.reclasificar_federativa_cargo_varios.run \\
      --kwargs '{"periodo": "10/2026", "dry_run": false, "confirm": "local-dev"}'

    # Apply prod
    bench --site gestion.icdpedroechague.com.ar execute \\
      club_management.scripts.reclasificar_federativa_cargo_varios.run \\
      --kwargs '{"periodo": "10/2026", "dry_run": false, "confirm": "APPLY_PROD"}'
"""

from __future__ import annotations

from typing import Any

import frappe
from frappe import _

from club_management.members.services.cobranza_manual import (
	SALES_INVOICE_DOCTYPE,
	resolve_cost_center_item,
)
from club_management.members.services.federativa_item import (
	ITEM_CARGO_VARIOS,
	item_es_cuota_federativa,
	resolve_item_federativa_desde_titulo,
	titulo_es_cuota_federativa,
)
from club_management.scripts.bulk_io import CONFIRM_LOCAL, CONFIRM_PROD, ensure_bulk_apply_allowed

DEFAULT_PERIODO = "10/2026"


def inventariar_si_federativa_como_cargo_varios(
	periodo: str = DEFAULT_PERIODO,
) -> list[dict[str, Any]]:
	"""Líneas SI con FED mal etiquetada como CARGO-VARIOS en el período."""
	periodo = (periodo or DEFAULT_PERIODO).strip()
	rows = frappe.db.sql(
		"""
		SELECT sii.name AS sii_name,
		       si.name AS si_name,
		       si.socio,
		       si.periodo_cobro,
		       si.outstanding_amount,
		       si.grand_total,
		       sii.item_code,
		       sii.item_name,
		       sii.amount,
		       sii.rate,
		       sii.cost_center,
		       sii.description
		FROM "tabSales Invoice Item" sii
		INNER JOIN "tabSales Invoice" si
			ON si.name = sii.parent AND si.docstatus = 1
		WHERE si.periodo_cobro = %s
		  AND sii.item_code = %s
		ORDER BY si.socio, si.name, sii.idx
		""",
		(periodo, ITEM_CARGO_VARIOS),
		as_dict=True,
	)
	out: list[dict[str, Any]] = []
	for row in rows:
		desc = row.get("description") or ""
		if not titulo_es_cuota_federativa(desc):
			continue
		target = resolve_item_federativa_desde_titulo(desc, socio=row.get("socio"))
		out.append(
			{
				**dict(row),
				"target_item": target,
			}
		)
	return out


def inventariar_cargos_federativa_como_varios() -> list[dict[str, Any]]:
	"""Cargo Socio con título FED e ítem CARGO-VARIOS."""
	if not frappe.db.exists("DocType", "Cargo Socio"):
		return []
	rows = frappe.get_all(
		"Cargo Socio",
		filters={"item": ITEM_CARGO_VARIOS, "estado": ["!=", "Cancelado"]},
		fields=["name", "socio", "titulo", "tipo_cargo", "item", "estado", "modo_cobro"],
		order_by="modified desc",
	)
	out: list[dict[str, Any]] = []
	for row in rows:
		titulo = (row.titulo or "").strip()
		# Solo títulos FED reales (excluye CTO COMP mal tipados como Federativa).
		if not titulo_es_cuota_federativa(titulo):
			continue
		target = resolve_item_federativa_desde_titulo(titulo, socio=row.socio)
		if not target:
			continue
		out.append({**dict(row), "target_item": target})
	return out


def _patch_si_line(row: dict[str, Any]) -> dict[str, Any]:
	target = row.get("target_item")
	if not target or not item_es_cuota_federativa(target):
		return {
			"sii_name": row["sii_name"],
			"si_name": row["si_name"],
			"action": "sin_target",
			"description": row.get("description"),
		}
	item_name = frappe.db.get_value("Item", target, "item_name") or target
	cost_center = resolve_cost_center_item(target) or row.get("cost_center")
	values: dict[str, Any] = {
		"item_code": target,
		"item_name": item_name,
	}
	if cost_center:
		values["cost_center"] = cost_center
	frappe.db.set_value(
		"Sales Invoice Item",
		row["sii_name"],
		values,
		update_modified=False,
	)
	return {
		"sii_name": row["sii_name"],
		"si_name": row["si_name"],
		"socio": row.get("socio"),
		"action": "patched",
		"from_item": ITEM_CARGO_VARIOS,
		"to_item": target,
		"amount": row.get("amount"),
	}


def _patch_cargo(row: dict[str, Any]) -> dict[str, Any]:
	target = row.get("target_item")
	if not target or not item_es_cuota_federativa(target):
		return {"cargo": row["name"], "action": "sin_target", "titulo": row.get("titulo")}
	frappe.db.set_value(
		"Cargo Socio",
		row["name"],
		"item",
		target,
		update_modified=True,
	)
	return {
		"cargo": row["name"],
		"action": "patched",
		"from_item": ITEM_CARGO_VARIOS,
		"to_item": target,
		"titulo": row.get("titulo"),
	}


def run(
	*,
	periodo: str = DEFAULT_PERIODO,
	dry_run: bool = True,
	confirm: str = "",
	remap_cargos: bool = True,
) -> dict[str, Any]:
	"""Inventaría y opcionalmente reclasifica FED-as-VARIOS del período."""
	ensure_bulk_apply_allowed(dry_run=dry_run, confirm=confirm)
	si_rows = inventariar_si_federativa_como_cargo_varios(periodo)
	cargo_rows = inventariar_cargos_federativa_como_varios() if remap_cargos else []

	result: dict[str, Any] = {
		"dry_run": dry_run,
		"periodo": periodo,
		"si_candidatas": len(si_rows),
		"cargo_candidatos": len(cargo_rows),
		"si_actualizadas": 0,
		"cargos_actualizados": 0,
		"si_sample": si_rows[:10],
		"cargo_sample": cargo_rows[:10],
		"si_detalle": [],
		"cargo_detalle": [],
	}

	if dry_run:
		print(frappe.as_json(result, indent=2))
		return result

	si_detalle: list[dict[str, Any]] = []
	for row in si_rows:
		si_detalle.append(_patch_si_line(row))
	cargo_detalle: list[dict[str, Any]] = []
	for row in cargo_rows:
		cargo_detalle.append(_patch_cargo(row))

	if not getattr(frappe.flags, "in_test", False):
		frappe.db.commit()
	frappe.clear_cache(doctype=SALES_INVOICE_DOCTYPE)
	if remap_cargos:
		frappe.clear_cache(doctype="Cargo Socio")

	result["si_detalle"] = si_detalle
	result["cargo_detalle"] = cargo_detalle
	result["si_actualizadas"] = sum(1 for r in si_detalle if r.get("action") == "patched")
	result["cargos_actualizados"] = sum(
		1 for r in cargo_detalle if r.get("action") == "patched"
	)
	# Segunda pasada: inventario residual
	result["si_restantes"] = len(inventariar_si_federativa_como_cargo_varios(periodo))
	result["cargos_restantes"] = (
		len(inventariar_cargos_federativa_como_varios()) if remap_cargos else 0
	)
	print(frappe.as_json(result, indent=2))
	return result


def run_prod_dry(periodo: str = DEFAULT_PERIODO) -> dict[str, Any]:
	return run(periodo=periodo, dry_run=True)


def run_prod_apply(periodo: str = DEFAULT_PERIODO) -> dict[str, Any]:
	return run(periodo=periodo, dry_run=False, confirm=CONFIRM_PROD)


def run_local_apply(periodo: str = DEFAULT_PERIODO) -> dict[str, Any]:
	return run(periodo=periodo, dry_run=False, confirm=CONFIRM_LOCAL)
