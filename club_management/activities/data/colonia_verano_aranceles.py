"""Aranceles oficiales Colonia de Verano 2026-2027 (spec colonia_temporada.md)."""

from __future__ import annotations

from dataclasses import dataclass

from club_management.activities.data.arancel_item_spec import ArancelItemSpec

EDICION_TITULO = "Colonia de Verano 2026-2027"
EDICION_CODIGO = "V2627"
FECHA_INICIO = "2026-12-14"
FECHA_FIN = "2027-02-12"
# Mismo CC que el ítem genérico ICDPE-COLONIAS del catálogo de ingresos.
CC_COLONIAS = "Iniciacion Deportiva - ICDPE"

TURNO_MT = "manana_tarde"
TURNO_JC = "jornada_completa"
COND_NS = "no_socio"
COND_S = "socio"

PERIODO_DICIEMBRE = "diciembre"
PERIODO_ENERO = "enero"
PERIODO_FEBRERO = "febrero"
PERIODO_TEMPORADA = "temporada"

PAQUETE_DIA = "dia"
PAQUETE_SEM3 = "semana_3"
PAQUETE_SEM5 = "semana_5"
PAQUETE_QUIN = "quincena"
PAQUETE_MES = "mes"
PAQUETE_TEMP = "temporada"

TURNO_LABEL: dict[str, str] = {
	TURNO_MT: "Mañana o Tarde",
	TURNO_JC: "Jornada Completa",
}
COND_LABEL: dict[str, str] = {
	COND_NS: "No Socio",
	COND_S: "Socio",
}
TURNO_CODE: dict[str, str] = {TURNO_MT: "MT", TURNO_JC: "JC"}
COND_CODE: dict[str, str] = {COND_NS: "NS", COND_S: "S"}
PAQUETE_CODE: dict[str, str] = {
	PAQUETE_DIA: "DIA",
	PAQUETE_SEM3: "SEM3",
	PAQUETE_SEM5: "SEM5",
	PAQUETE_QUIN: "QUIN",
	PAQUETE_MES: "MES",
	PAQUETE_TEMP: "TEMP",
}
PERIODO_LABEL: dict[str, str] = {
	PERIODO_DICIEMBRE: "Diciembre 2026",
	PERIODO_ENERO: "Enero 2027",
	PERIODO_FEBRERO: "Febrero 2027",
	PERIODO_TEMPORADA: "Temporada completa",
}

# (periodo, turno, condicion, paquete) → rate
COLONIA_VERANO_RATES: dict[tuple[str, str, str, str], float] = {
	# Diciembre: dia / semana_3 / semana_5 / quincena
	(PERIODO_DICIEMBRE, TURNO_MT, COND_NS, PAQUETE_DIA): 20000.0,
	(PERIODO_DICIEMBRE, TURNO_MT, COND_NS, PAQUETE_SEM3): 60000.0,
	(PERIODO_DICIEMBRE, TURNO_MT, COND_NS, PAQUETE_SEM5): 100000.0,
	(PERIODO_DICIEMBRE, TURNO_MT, COND_NS, PAQUETE_QUIN): 209000.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_NS, PAQUETE_DIA): 30000.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_NS, PAQUETE_SEM3): 90000.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_NS, PAQUETE_SEM5): 150000.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_NS, PAQUETE_QUIN): 313500.0,
	(PERIODO_DICIEMBRE, TURNO_MT, COND_S, PAQUETE_DIA): 16000.0,
	(PERIODO_DICIEMBRE, TURNO_MT, COND_S, PAQUETE_SEM3): 48000.0,
	(PERIODO_DICIEMBRE, TURNO_MT, COND_S, PAQUETE_SEM5): 80000.0,
	(PERIODO_DICIEMBRE, TURNO_MT, COND_S, PAQUETE_QUIN): 167200.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_S, PAQUETE_DIA): 24000.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_S, PAQUETE_SEM3): 72000.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_S, PAQUETE_SEM5): 120000.0,
	(PERIODO_DICIEMBRE, TURNO_JC, COND_S, PAQUETE_QUIN): 250800.0,
	# Enero: dia / semana_5 / quincena / mes
	(PERIODO_ENERO, TURNO_MT, COND_NS, PAQUETE_DIA): 20000.0,
	(PERIODO_ENERO, TURNO_MT, COND_NS, PAQUETE_SEM5): 100000.0,
	(PERIODO_ENERO, TURNO_MT, COND_NS, PAQUETE_QUIN): 190000.0,
	(PERIODO_ENERO, TURNO_MT, COND_NS, PAQUETE_MES): 360000.0,
	(PERIODO_ENERO, TURNO_JC, COND_NS, PAQUETE_DIA): 30000.0,
	(PERIODO_ENERO, TURNO_JC, COND_NS, PAQUETE_SEM5): 150000.0,
	(PERIODO_ENERO, TURNO_JC, COND_NS, PAQUETE_QUIN): 285000.0,
	(PERIODO_ENERO, TURNO_JC, COND_NS, PAQUETE_MES): 540000.0,
	(PERIODO_ENERO, TURNO_MT, COND_S, PAQUETE_DIA): 16000.0,
	(PERIODO_ENERO, TURNO_MT, COND_S, PAQUETE_SEM5): 80000.0,
	(PERIODO_ENERO, TURNO_MT, COND_S, PAQUETE_QUIN): 152000.0,
	(PERIODO_ENERO, TURNO_MT, COND_S, PAQUETE_MES): 288000.0,
	(PERIODO_ENERO, TURNO_JC, COND_S, PAQUETE_DIA): 24000.0,
	(PERIODO_ENERO, TURNO_JC, COND_S, PAQUETE_SEM5): 120000.0,
	(PERIODO_ENERO, TURNO_JC, COND_S, PAQUETE_QUIN): 228000.0,
	(PERIODO_ENERO, TURNO_JC, COND_S, PAQUETE_MES): 432000.0,
	# Febrero: dia / semana_3 / semana_5 / quincena
	(PERIODO_FEBRERO, TURNO_MT, COND_NS, PAQUETE_DIA): 20000.0,
	(PERIODO_FEBRERO, TURNO_MT, COND_NS, PAQUETE_SEM3): 60000.0,
	(PERIODO_FEBRERO, TURNO_MT, COND_NS, PAQUETE_SEM5): 100000.0,
	(PERIODO_FEBRERO, TURNO_MT, COND_NS, PAQUETE_QUIN): 152000.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_NS, PAQUETE_DIA): 30000.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_NS, PAQUETE_SEM3): 90000.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_NS, PAQUETE_SEM5): 150000.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_NS, PAQUETE_QUIN): 228000.0,
	(PERIODO_FEBRERO, TURNO_MT, COND_S, PAQUETE_DIA): 16000.0,
	(PERIODO_FEBRERO, TURNO_MT, COND_S, PAQUETE_SEM3): 48000.0,
	(PERIODO_FEBRERO, TURNO_MT, COND_S, PAQUETE_SEM5): 80000.0,
	(PERIODO_FEBRERO, TURNO_MT, COND_S, PAQUETE_QUIN): 121600.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_S, PAQUETE_DIA): 24000.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_S, PAQUETE_SEM3): 72000.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_S, PAQUETE_SEM5): 120000.0,
	(PERIODO_FEBRERO, TURNO_JC, COND_S, PAQUETE_QUIN): 182400.0,
	# Temporada completa
	(PERIODO_TEMPORADA, TURNO_MT, COND_NS, PAQUETE_TEMP): 663000.0,
	(PERIODO_TEMPORADA, TURNO_JC, COND_NS, PAQUETE_TEMP): 994500.0,
	(PERIODO_TEMPORADA, TURNO_MT, COND_S, PAQUETE_TEMP): 530400.0,
	(PERIODO_TEMPORADA, TURNO_JC, COND_S, PAQUETE_TEMP): 795600.0,
}

GRUPOS_EDICION: tuple[tuple[str, str, str], ...] = (
	# (titulo_grupo, turno_key, condicion_socio)
	("Mañana o Tarde / No Socio", TURNO_MT, "No Socio"),
	("Mañana o Tarde / Socio", TURNO_MT, "Socio"),
	("Jornada Completa / No Socio", TURNO_JC, "No Socio"),
	("Jornada Completa / Socio", TURNO_JC, "Socio"),
)

PCT_HERMANOS = 10.0
MESES_ANTIGUEDAD_SOCIO = 6


@dataclass(frozen=True)
class ColoniaPaqueteKey:
	periodo: str
	turno: str
	condicion: str
	paquete: str


def item_code_colonia(
	*,
	edicion_codigo: str,
	turno: str,
	condicion: str,
	paquete: str,
	periodo: str,
) -> str:
	"""Código canónico; el período se incluye salvo temporada (paquete=temporada)."""
	tc = TURNO_CODE[turno]
	cc = COND_CODE[condicion]
	pc = PAQUETE_CODE[paquete]
	if periodo == PERIODO_TEMPORADA:
		return f"ICDPE-COLONIA-{edicion_codigo}-{tc}-{cc}-{pc}"
	periodo_code = {
		PERIODO_DICIEMBRE: "DIC",
		PERIODO_ENERO: "ENE",
		PERIODO_FEBRERO: "FEB",
	}[periodo]
	return f"ICDPE-COLONIA-{edicion_codigo}-{periodo_code}-{tc}-{cc}-{pc}"


def item_name_colonia(
	*,
	edicion_titulo: str,
	periodo: str,
	turno: str,
	condicion: str,
	paquete: str,
) -> str:
	periodo_txt = PERIODO_LABEL[periodo]
	turno_txt = TURNO_LABEL[turno].upper()
	cond_txt = COND_LABEL[condicion].upper()
	paq_txt = PAQUETE_CODE[paquete]
	return f"{edicion_titulo.upper()} - {periodo_txt.upper()} - {turno_txt} - {cond_txt} - {paq_txt}"


def colonia_verano_item_specs(
	*,
	edicion_codigo: str = EDICION_CODIGO,
	edicion_titulo: str = EDICION_TITULO,
) -> tuple[ArancelItemSpec, ...]:
	specs: list[ArancelItemSpec] = []
	for (periodo, turno, condicion, paquete), rate in sorted(COLONIA_VERANO_RATES.items()):
		specs.append(
			ArancelItemSpec(
				item_code_colonia(
					edicion_codigo=edicion_codigo,
					turno=turno,
					condicion=condicion,
					paquete=paquete,
					periodo=periodo,
				),
				item_name_colonia(
					edicion_titulo=edicion_titulo,
					periodo=periodo,
					turno=turno,
					condicion=condicion,
					paquete=paquete,
				),
				rate,
				CC_COLONIAS,
			)
		)
	return tuple(specs)


def precio_oficial(
	periodo: str,
	turno: str,
	condicion: str,
	paquete: str,
) -> float | None:
	return COLONIA_VERANO_RATES.get((periodo, turno, condicion, paquete))


def paquetes_disponibles(periodo: str) -> frozenset[str]:
	return frozenset(p for (per, _t, _c, p) in COLONIA_VERANO_RATES if per == periodo)
