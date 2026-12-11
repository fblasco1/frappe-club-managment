# Spec: Colonia de temporada (Verano / Invierno)

El club dicta **Colonia de Verano** y **Colonia de Invierno**. Asisten alumnos
**socios** y **no socios**. Cada edición es una `Actividad` distinta (p. ej.
`Colonia de Verano 2026-2027`), no una actividad permanente con hijos.

Cobro: **paquetes** (día / semana / quincena / mes / temporada), no cuota mensual.
Los ítems viven bajo ingresos puntuales (`ICDPE-COLONIAS` / prefijo `ICDPE-COLONIA-`).
La inscripción **no** genera línea en la cobranza periódica mensual.

**Referencia arancelaria:** edición Verano 2026-2027 (PDF «Aranceles 2027»).

**Relacionado:** `gimnasio_cobro_socios_no_socios.md` (grupos `condicion_socio`,
practicantes No Socio), `catalogo_actividades_alta_guiada.md`,
`cargo_extra_conceptos_y_facturacion.md`, `recargos_mora_dos_tramos.md`
(colonias **exentas** de mora).

---

## Modelo

### Actividad de temporada

| Campo | Rol |
|-------|-----|
| `titulo` | Nombre de la edición (`Colonia de Verano 2026-2027`) |
| `es_temporada` | `1` — marca actividad de temporada |
| `fecha_inicio` / `fecha_fin` | Vigencia de la edición (requeridos si `es_temporada`) |
| `usa_grupos` | `1` |
| `admite_no_socios` | `1` |
| `item` | vacío (no hay arancel mensual de actividad) |
| `tipo_inscripcion_portal` | `variante_grupo` (turno + condición) |

### Grupos (igual patrón que Gimnasio)

Cuatro `Grupo Actividad` por edición; `item` vacío (el cobro es por paquete):

| Grupo | `condicion_socio` |
|-------|-------------------|
| `Mañana o Tarde / No Socio` | `No Socio` |
| `Mañana o Tarde / Socio` | `Socio` |
| `Jornada Completa / No Socio` | `No Socio` |
| `Jornada Completa / Socio` | `Socio` |

Reglas de inscripción (además de `Inscripcion Actividad` actuales):

- Practicante `No Socio`: solo grupos `No Socio` (tarifa de lista del PDF).
- Regla de antigüedad para grupo `Socio`: configurable desde `Actividad`
  (`meses_antiguedad_socio` y `antiguedad_socio_estricta`, ver
  `actividad_regla_antiguedad.md`). Por defecto es flexible (Secretaría decide
  al inscribir); si Secretaría activa bloqueo estricto con N meses (p. ej. 6),
  un socio con menos antigüedad solo puede inscribirse en grupos `No Socio`.

### Paquetes y períodos (Verano 2026-2027)

| Período | Fechas | Paquetes disponibles |
|---------|--------|----------------------|
| `diciembre` | 2026-12-14 … 2026-12-30 | `dia`, `semana_3`, `semana_5`, `quincena` |
| `enero` | 2027-01-04 … 2027-01-29 | `dia`, `semana_5`, `quincena`, `mes` |
| `febrero` | 2027-02-01 … 2027-02-12 | `dia`, `semana_3`, `semana_5`, `quincena` |
| `temporada` | toda la edición | `temporada` |

Precios oficiales (ya incluyen 20 % socio, 5 % quincena, 10 % mes, 15 % temporada):

#### Diciembre — DIA / SEM3 / SEM5 / QUIN

| Turno | Condición | DIA | SEM3 | SEM5 | QUIN |
|-------|-----------|-----|------|------|------|
| Mañana o Tarde | No Socio | 20.000 | 60.000 | 100.000 | 209.000 |
| Jornada Completa | No Socio | 30.000 | 90.000 | 150.000 | 313.500 |
| Mañana o Tarde | Socio | 16.000 | 48.000 | 80.000 | 167.200 |
| Jornada Completa | Socio | 24.000 | 72.000 | 120.000 | 250.800 |

#### Enero — DIA / SEM5 / QUIN / MES

| Turno | Condición | DIA | SEM5 | QUIN | MES |
|-------|-----------|-----|------|------|-----|
| Mañana o Tarde | No Socio | 20.000 | 100.000 | 190.000 | 360.000 |
| Jornada Completa | No Socio | 30.000 | 150.000 | 285.000 | 540.000 |
| Mañana o Tarde | Socio | 16.000 | 80.000 | 152.000 | 288.000 |
| Jornada Completa | Socio | 24.000 | 120.000 | 228.000 | 432.000 |

#### Febrero — DIA / SEM3 / SEM5 / QUIN

| Turno | Condición | DIA | SEM3 | SEM5 | QUIN |
|-------|-----------|-----|------|------|------|
| Mañana o Tarde | No Socio | 20.000 | 60.000 | 100.000 | 152.000 |
| Jornada Completa | No Socio | 30.000 | 90.000 | 150.000 | 228.000 |
| Mañana o Tarde | Socio | 16.000 | 48.000 | 80.000 | 121.600 |
| Jornada Completa | Socio | 24.000 | 72.000 | 120.000 | 182.400 |

#### Temporada completa

| Turno | Condición | TEMPORADA |
|-------|-----------|-----------|
| Mañana o Tarde | No Socio | 663.000 |
| Jornada Completa | No Socio | 994.500 |
| Mañana o Tarde | Socio | 530.400 |
| Jornada Completa | Socio | 795.600 |

### Descuento hermanos

**10 %** a partir del **segundo** alumno del mismo `grupo_familiar` con
inscripción activa en la misma edición, al generar el cargo del paquete.
El primero paga tarifa de lista; el 2.º, 3.º, … pagan × 0,90.

### Cobro

Secretaría cobra un paquete creando `Cargo Socio` `modo_cobro = Unico`
(`tipo_cargo` = concepto de colonia), que factura al insertar (igual que
pases del gimnasio). Opcionalmente registra el pago en el mismo paso.

### Ítems

Códigos: `ICDPE-COLONIA-V2627-{MT|JC}-{NS|S}-{DIA|SEM3|SEM5|QUIN|MES|TEMP}`.

Hoja de ingresos: puntuales (`LEAF_PUNTUALES` vía prefijo `ICDPE-COLONIA-`).
Centro de costo: `Iniciacion Deportiva - ICDPE` (mismo que el ítem genérico
`ICDPE-COLONIAS`).

---

## Scenario: alta de edición de temporada

Given rol Secretaria
When crea la edición «Colonia de Verano 2026-2027» como actividad de temporada
  con fechas 2026-12-14 … 2027-02-12
Then existe `Actividad` con ese título, `es_temporada = 1`, `usa_grupos = 1`,
  `admite_no_socios = 1`, `item` vacío
And existen los cuatro grupos Socio/No Socio × turnos con `item` vacío
And existen los ítems de paquete de la edición con los precios oficiales.

---

## Scenario: no se puede crear temporada sin fechas

Given alta de temporada sin `fecha_inicio` o `fecha_fin`
When se guarda
Then se rechaza con error de validación.

---

## Scenario: inscripción No Socio

Given practicante `categoria = No Socio`
And edición de colonia habilitada
When se lo inscribe en «Mañana o Tarde / No Socio»
Then la `Inscripcion Actividad` queda `Activa`.

Given el mismo practicante
When se lo intenta inscribir en un grupo `Socio`
Then se rechaza.

---

## Scenario: inscripción Socio con antigüedad ≥ 6 meses

Given socio con `fecha_alta` hace ≥ 6 meses
When se lo inscribe en «Jornada Completa / Socio»
Then la inscripción queda `Activa`.

---

## Scenario: socio sin antigüedad de 6 meses

Given socio con `fecha_alta` hace menos de 6 meses
When se lo intenta inscribir en un grupo `Socio` de la colonia
Then se rechaza
And sí puede inscribirse en el grupo `No Socio` del mismo turno.

---

## Scenario: cobro de paquete

Given alumno con inscripción activa en «Mañana o Tarde / No Socio»
When Secretaría cobra paquete `diciembre` / `semana_5`
Then se crea `Cargo Socio` único con monto **100.000**
And se genera `Sales Invoice` submitted
And el ítem es el canónico de ese paquete.

---

## Scenario: cobro socio con tarifa de lista Socio

Given inscripción activa en grupo Socio (antigüedad OK)
When cobra `enero` / `mes` turno Mañana o Tarde
Then el monto es **288.000**.

---

## Scenario: descuento hermanos 10 % desde el segundo

Given dos alumnos del mismo `grupo_familiar` con inscripción activa en la edición
When se cobra el paquete del **segundo** (por orden de inscripción / name)
Then el monto es tarifa de lista × 0,90
And el primero pagó (o paga) tarifa completa.

---

## Scenario: paquete inválido para el período

Given período `diciembre`
When se intenta cobrar `mes`
Then se rechaza (paquete no disponible en ese período).

---

## Scenario: colonia no entra en cobranza mensual

Given inscripción activa en colonia de temporada
When se arma `build_invoice_items_for_socio` del mes
Then **no** aparece línea de arancel de esa inscripción.

---

## Scenario: permisos

Given usuario sin rol Secretaria ni System Manager
When llama al alta de edición o al cobro de paquete
Then recibe error de permisos.

---

## Artefactos

| Pieza | Ubicación |
|-------|-----------|
| Spec | este archivo |
| Datos / precios | `activities/data/colonia_verano_aranceles.py` |
| Servicio | `activities/services/colonia_temporada.py` |
| API Desk | `activities/api/colonia_temporada.py` |
| Campos Actividad | `activities/doctype/actividad/actividad.json` + `.py` |
| Patch seed | `patches/v1_0/seed_colonia_verano_2026_2027.py` |
| Tests | `activities/tests/test_colonia_temporada.py` |
