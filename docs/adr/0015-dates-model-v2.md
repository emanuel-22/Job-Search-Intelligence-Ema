# ADR-0015: Modelo de fechas v2: publicación, actualización, republicación, descubrimiento y postulación

- **Estado**: Aceptada (reemplaza ADR-0006)
- **Fecha**: 2026-12-19

## Contexto

Con la búsqueda incremental (ADR-0011) la ventana ya no es "24 h". Además hay que distinguir una publicación **actualizada** (cambio de contenido) de una **republicada**, y no confundir ninguna de las dos con una vacante nueva.

## Decisión

Fechas en `timestamptz` UTC, obtenidas mediante el `Clock` inyectable:

| Campo | Significado |
|---|---|
| `posted_at` | Publicación original declarada por la fuente |
| `source_updated_at` | Última actualización declarada por la fuente (no la convierte en nueva) |
| `reposted_at` | Republicación: la fuente informa una nueva fecha de publicación para la misma vacante, o reaparece tras estar cerrada |
| `first_discovered_at` / `last_seen_at` | Primera y última vez que el sistema la vio |
| `closed_at` | Cuándo se detectó como cerrada |
| `application.applied_at` | Postulación del usuario |

- `date_confidence`: `confirmed` (timestamp explícito de la fuente), `estimated` (texto relativo, fecha de un email de alerta), `unknown`.
- Una vacante es **nueva en una búsqueda** si su `posted_at` o `reposted_at` cae en la ventana de la fuente y la fecha es `confirmed`. Las `estimated`/`unknown` se muestran en la pestaña **"Fecha no verificada"**.
- Un cambio de `source_updated_at` o del contenido sólo actualiza la vacante existente (y dispara una re-evaluación); nunca crea una nueva.

## Alternativas evaluadas

- **Mantener el modelo v1**: no distingue actualización de republicación.
- **Usar la fecha de descubrimiento como publicación**: falsea la novedad.

## Consecuencias

+ Separación clara entre novedades reales, actualizaciones y fechas no verificables.
- Más campos y reglas por fuente (cada adaptador debe mapear sus fechas).
