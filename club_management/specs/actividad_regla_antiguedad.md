# Spec: Reglas configurables de antigüedad por actividad

Secretaría necesita configurar por **Actividad** si se exige antigüedad mínima
de socio (`Socio.fecha_alta`) para inscribirse, y si la regla es **estricta**
(bloquea la inscripción) o **flexible** (Secretaría decide al inscribir).

Por defecto las actividades no bloquean por antigüedad (`meses_antiguedad_socio = 0`,
`antiguedad_socio_estricta = 0`), de modo que Secretaría pueda decidir caso por caso.

---

## Modelo (`Actividad`)

Campos editables por `Secretaria` y `System Manager` en el formulario Desk de `Actividad`:

| Campo | Tipo | Default | Descripción |
|-------|------|---------|-------------|
| `meses_antiguedad_socio` | `Int` | `0` | Antigüedad mínima en meses desde `Socio.fecha_alta`. `0` = sin restricción. No admite valores negativos. |
| `antiguedad_socio_estricta` | `Check` | `0` | Visible si `meses_antiguedad_socio > 0`. Si es `1`, bloquea la inscripción; si es `0`, permite inscribir y muestra un aviso informativo. |

---

## Scenario: actividad sin regla de antigüedad (default)

Given una `Actividad` con `meses_antiguedad_socio = 0`
And un socio con `fecha_alta` hace 2 meses
When Secretaría lo inscribe en un grupo `Socio` (o en la actividad)
Then la `Inscripcion Actividad` queda `Activa` sin error.

---

## Scenario: regla de antigüedad flexible (Secretaría decide con confirmación y auditoría)

Given una `Actividad` con `meses_antiguedad_socio = 6` y `antiguedad_socio_estricta = 0`
And un socio con `fecha_alta` hace 2 meses
When Secretaría pulsa **Confirmar inscripción** sin confirmación previa (`confirmar_excepcion_antiguedad = 0`)
Then el endpoint devuelve `status = "requiere_confirmacion_antiguedad"` con el detalle de meses requeridos
And no se crea todavía la `Inscripcion Actividad`
And el Desk muestra un diálogo de confirmación (`frappe.confirm`) preguntando si está seguro.

When Secretaría confirma la excepción (`confirmar_excepcion_antiguedad = 1`)
Then la `Inscripcion Actividad` queda `Activa`
And quedan registrados `excepcion_antiguedad = 1`, `excepcion_antiguedad_por`, `excepcion_antiguedad_fecha` y `excepcion_antiguedad_detalle`
And se agrega un comentario de auditoría en el timeline de `Inscripcion Actividad` y de `Socio`.

---

## Scenario: regla de antigüedad estricta rechaza socio sin antigüedad

Given una `Actividad` con `meses_antiguedad_socio = 6` y `antiguedad_socio_estricta = 1`
And un socio con `fecha_alta` hace 2 meses
When se lo intenta inscribir en un grupo `Socio`
Then se rechaza con `ValidationError` indicando los meses requeridos
And si la actividad es de temporada, sí puede inscribirse en el grupo `No Socio`.

---

## Scenario: regla de antigüedad estricta permite socio que cumple

Given una `Actividad` con `meses_antiguedad_socio = 6` y `antiguedad_socio_estricta = 1`
And un socio con `fecha_alta` hace 8 meses
When se lo inscribe en un grupo `Socio`
Then la `Inscripcion Actividad` queda `Activa`.

---

## Scenario: meses negativos rechazados en Actividad

Given una `Actividad` con `meses_antiguedad_socio = -1`
When se guarda
Then se rechaza con `ValidationError`.
