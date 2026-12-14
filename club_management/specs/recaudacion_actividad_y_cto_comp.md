# Spec: Segmentación por actividad en Dashboard, Cobranza por fechas agrupada y unificación de Cuotas Complementarias

## Contexto

1. En el dashboard principal de Secretaría (`Socios`), la card **Tasa de cobrabilidad del mes** y el gráfico **Tendencia de recaudación** deben permitir segmentar la recaudación por **actividad**, incluyendo tanto el modo **solo actividad** (ej. solamente Colonia de Verano) como **excluir actividad** (ej. todo el club sin Colonia de Verano).
2. En el reporte **Cobranza por fechas**, las líneas de totales al pie se vuelven extensas cuando hay muchos conceptos; deben agruparse por **actividad** en filas colapsables (`indent: 0` para la actividad, `indent: 1` para cada concepto dentro de esa actividad). Además, el reporte debe permitir filtrar por **actividad** y por **grupo** (`Grupo Actividad`), además de por tipo.
3. En **Cuotas Complementarias (CTO COMP)** se estaban generando distintos conceptos para una misma cuota complementaria por variaciones de escritura, typos, espacios y sufijos de período `(MM/YYYY)`. Se debe unificar la canonicalización tanto al guardar `Cargo Socio` / catálogo de actividades como al etiquetar conceptos en reportes e historial.

---

## Feature 1: Segmentación por actividad en el dashboard principal

### Scenario: Filtrar cobrabilidad y tendencia con selector múltiple de actividades

Given facturas emitidas y cobros registrados en el mes para:
  - Cuota social (sin actividad)
  - Arancel de `Colonia de Verano`
  - Arancel y CTO COMP de `Basquet`
When Secretaría consulta `get_recaudacion_mes_payload` o `get_recaudacion_tendencia_payload` con `actividades=["Colonia de Verano"]` e `incluir_sin_actividad=False`
Then `emitido` y `recaudado` incluyen únicamente las líneas pertenecientes a `Colonia de Verano`.

When consulta con `actividades=["Basquet"]` e `incluir_sin_actividad=True` (equivalente a destildar `Colonia de Verano` en el selector múltiple)
Then `emitido` y `recaudado` incluyen Cuotas sociales y líneas de `Basquet` y excluyen `Colonia de Verano`.

And en la UI del dashboard el filtro de actividades es un **selector múltiple con checkboxes** (incluyendo la opción `Sin actividad (cuotas / otros)` y botones `Todas` / `Ninguna`), sin selector separado `Segmento`, y sin duplicar `Detalle` cuando la vista es `Aranceles`.

### Scenario: Sin actividad seleccionada se mantiene el total completo

Given las mismas facturas y cobros del mes
When Secretaría consulta sin `actividad` (o `actividad=""`)
Then el resultado coincide con el total completo del período
And el payload expone `actividades_disponibles` para poblar el selector en el dashboard.

### Scenario: Seguridad en endpoints whitelisted del dashboard

Given un usuario `Guest` o sin rol `Secretaria` / `System Manager`
When invoca `get_cobrabilidad` o `get_tendencia_recaudacion` con parámetros de actividad
Then el endpoint rechaza la solicitud con `PermissionError`.

---

## Feature 2: Reporte Cobranza por fechas — totales colapsables por actividad y filtro por grupo

### Scenario: Filtrar cobranza por grupo de actividad

Given cobros imputados a:
  - Arancel de un equipo del grupo `Grupo A` de `Basquet`
  - CTO COMP del `Grupo A` de `Basquet`
  - Arancel de un equipo del grupo `Grupo B` de `Basquet`
  - Cuota social
When Secretaría ejecuta el reporte con `grupos=["Grupo A"]`
Then solo se incluyen las líneas y totales del `Grupo A`
And se excluyen las líneas del `Grupo B` y la Cuota social.

### Scenario: Filtrar por actividades + Tipo (cuotas/otros viven en Tipo)

Given cobros imputados a:
  - Cuota social
  - Arancel de `Basquet`
  - Arancel de `Colonia de Verano`
  - Un concepto "Otro" / mora sin actividad
When Secretaría ejecuta **Cobranza por fechas** con `actividades=["Basquet"]` y **Tipo vacío**
Then el total incluye Cuota social + Basquet + Otros, y **excluye** Colonia
  (Tipo vacío = todos los tipos, incluidas las líneas sin actividad).

When ejecuta con `actividades=["Basquet"]` y `agrupacion=["Arancel"]` (o Arancel + CTO COMP, sin Cuota/Otro)
Then solo quedan líneas de Basquet de esos tipos; se excluyen Cuota social, mora/otros y Colonia.

And en la UI **no** hay un selector aparte `Incluir sin actividad`.
And el MultiSelect **Tipo** agrupa las opciones en el desplegable:
  - **Cargos asociados a actividad**: `Arancel deportivo` (valor `Arancel`), `CTO COMP`, `Federativa`
  - **Cargos no asociados a actividad**: `Cuota`, `Otro` (cuotas sociales / mora / otros)
And el filtro **Actividades** aclara: con Tipo vacío se suman también cuotas y otros; para ver solo la actividad, elegir Tipo Arancel/CTO COMP/Federativa.

### Scenario: Paquetes de Colonia (temporada) son Arancel de actividad

Given un cobro del ítem/paquete
  `"COLONIA DE VERANO 2026-2027 - DICIEMBRE 2026 - JORNADA COMPLETA - SOCIO - SEM3"`
  vinculado a la Actividad de temporada `Colonia de Verano 2026-2027`
When se calcula `agrupacion_tipo_concepto` sobre esa etiqueta
Then el tipo es `Arancel` (no `Otro`)
And al filtrar **Cobranza por fechas** con `agrupacion=["Arancel"]` la línea se incluye
And en los totales por actividad figura bajo `Colonia de Verano 2026-2027`, no bajo `Otros conceptos`.
And análogamente los pases `GIMNASIO FITNESS - …` se tipifican como `Arancel`.

### Scenario: Totales agrupados por actividad en estructura colapsable

Given cobros imputados de múltiples conceptos pertenecientes a `Basquet`, `Voley` y `Cuota Social`
When se genera `get_recaudacion_por_concepto_report_data`
Then las líneas de detalle tienen `indent: 0`
And al pie, bajo `— Totales por actividad y concepto —`, existe una fila padre por cada actividad (y `Cuotas sociales` / `Otros conceptos` cuando no corresponden a una actividad) con `indent: 0`, `is_total_group: 1` y el subtotal de esa actividad en `paid_amount`
And debajo de cada fila padre existen las filas de cada concepto perteneciente a esa actividad con `indent: 1` y su subtotal en `paid_amount`.

---

## Feature 3: Unificación canónica de Cuotas Complementarias (CTO COMP)

### Scenario: Canonicalización de variantes, typos, espacios y períodos

Given variantes de una misma cuota complementaria:
  - `"CTO COMP BASQUET TIRA A/B/FLEX (08/2026)"`
  - `"CTO COMP BASQ TIRA A y B"`
  - `"CTO COMP BASQUE TIRA A/B/FLEX"`
  - `"CTO COMP BASQUET TIA A/B/FLEX"`
  - `"CTO COMP BASQUET TIRA A/B/FLEZ (09/2026)"`
When se canonicaliza el título o se calcula `label_concepto_historial`
Then todas resuelven exactamente a `"CTO COMP BASQ TIRA A/B/FLEX"`.

And análogamente:
  - `"CTO COMP BASQ/FEM"`, `"CTO COMP BASQUET ESC/FEM (08/2026)"`, `"CTO COMP BASQUET ESC"` → `"CTO COMP BASQ ESC/FEM"`
  - `"CTO COMP FUTBOL TABI/FAFI (08/2026)"`, `"CTO COMP FUTBOL FAFI/TABI"` → `"CTO COMP FUTBOL FAFI/TABI"`
  - `"CTO COMP FUT ESC (08/2026)"`, `"CTO COMP FUTBOL ESC"` → `"CTO COMP FUTBOL ESC"`
  - `"CTO COMP PATIN INTEMERDIO (09/2026)"` → `"CTO COMP PATIN INTERMEDIO"`
  - `"CTO COMP PATIN AVANZADO  (09/2026)"` → `"CTO COMP PATIN AVANZADO"`
  - `"CTO COMP VOLEY  (09/2026)"` → `"CTO COMP VOLEY"`

### Scenario: Normalización al guardar `Cargo Socio` y en catálogo de actividades

Given Secretaría crea un `Cargo Socio` con título `"CTO COMP BASQUET TIRA A/B/FLEX (09/2026) "`
When el documento se valida/guarda
Then `cargo.titulo` persiste normalizado como `"CTO COMP BASQ TIRA A/B/FLEX"`.

Given Secretaría actualiza el título CTO COMP desde `set_cuota_complementaria` con `"CTO COMP FUTBOL TABI/FAFI"`
Then persiste normalizado como `"CTO COMP FUTBOL FAFI/TABI"`.
