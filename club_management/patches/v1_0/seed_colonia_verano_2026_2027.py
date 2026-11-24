"""Seed idempotente: Colonia de Verano 2026-2027 + ítems de paquetes."""

from __future__ import annotations


def execute() -> None:
	from club_management.activities.services.colonia_temporada import (
		ensure_seed_colonia_verano_2026_2027,
	)

	ensure_seed_colonia_verano_2026_2027()
