# Spec: Reclasificar federativa emitida como ICDPE-CARGO-VARIOS

La cuota federativa (`CTO FED…` / `C FED…` / `CUOTA FEDER…`) debe facturarse
con ítem canónico `ICDPE-CUOTA-FEDERATIVA-*`, nunca como `ICDPE-CARGO-VARIOS`
(reservado a CTO COMP y cargos genéricos).

Cuando una SI ya emitida quedó con FED como VARIOS, un script de reclasificación
corrige `item_code` / `item_name` / `cost_center` **in-place** sin tocar montos,
outstanding ni Payment Entries.

**Relacionado:** `cargo_extra_conceptos_y_facturacion.md`, `informe_concepto_cobranza.md`.

---

## Scenario: inventario detecta FED-as-VARIOS y no CTO COMP

Given una `Sales Invoice` submitted con `periodo_cobro = 10/2026`
And una línea `ICDPE-CARGO-VARIOS` con description `CTO FED U15/U17 MASC`
And otra línea `ICDPE-CARGO-VARIOS` con description `CTO COMP BASQ TIRA A/B/FLEX`
When se inventaría el período `10/2026`
Then la línea FED aparece como candidata
And la línea CTO COMP **no** aparece.

---

## Scenario: apply reclasifica ítem sin cambiar montos

Given la candidata del scenario anterior (FED-as-VARIOS, SI Paid, outstanding 0)
When corre `reclasificar_federativa_cargo_varios.run` con `dry_run=False` y confirm válido
Then `item_code` de esa línea pasa a `ICDPE-CUOTA-FEDERATIVA-basquet-masculino`
  (vía `resolver_item_codes_concepto(description)`)
And `item_name` y `cost_center` se alinean al ítem destino
And `rate`, `amount`, `grand_total` y `outstanding_amount` de la SI no cambian
And los Payment Entries vinculados no se cancelan ni se re-crean
And la línea CTO COMP de la misma SI permanece `ICDPE-CARGO-VARIOS`.

---

## Scenario: apply es idempotente

Given ya se aplicó la reclasificación del período
When se vuelve a correr apply sobre el mismo período
Then `actualizadas = 0`
And el inventario de candidatas queda vacío.

---

## Scenario: Cargo Socio FED no persiste CARGO-VARIOS

Given un alta de `Cargo Socio` con `tipo_cargo = Cuota Federativa`
  o título que matchea federativa (`C FED…` / `CTO FED…` / `CUOTA FEDER…`)
And el ítem elegido es `ICDPE-CARGO-VARIOS`
When se valida el documento (o se factura / se arma la deuda mensual)
Then el ítem efectivo es canónico `ICDPE-CUOTA-FEDERATIVA-*` resuelto desde el título
And la línea de `Sales Invoice` emitida **no** usa `ICDPE-CARGO-VARIOS`.

---

## Artefactos

| Artefacto | Ubicación |
|-----------|-----------|
| Helper | `members/services/federativa_item.py` |
| Script | `scripts/reclasificar_federativa_cargo_varios.py` |
| Validate | `members/doctype/cargo_socio/cargo_socio.py` |
| Facturación | `members/services/cargo_socio.py`, `cargo_extra_prepago.py`, `cobranza_manual.py` |
| Tests | `tests/test_reclasificar_federativa_cargo_varios.py` |
