# ADR-0006: Modelo de fechas en UTC con nivel de confianza

- **Estado**: Reemplazada por [ADR-0015](0015-dates-model-v2.md)
- **Fecha**: 2026-12-19

## Contexto

El reporte diario sólo debe incluir vacantes de las últimas 24 h, pero muchas fuentes dan fechas ambiguas (relativas, sólo 'actualizado', o ninguna). Además hay que distinguir publicación, republicación, descubrimiento y postulación.

## Decisión

Almacenar todo en `timestamptz` UTC. Campos separados `posted_at`, `reposted_at`, `first_discovered_at` (y `job_sighting.seen_at`), `application.applied_at`. Cada vacante tiene `date_confidence` (`confirmed` / `estimated` / `unknown`) y `date_source`. La ventana es `[run_started_at − 24h, run_started_at)`; sólo `confirmed` entra al reporte confirmado. El tiempo se obtiene de un `Clock` inyectable para testear la ventana.

## Alternativas evaluadas

- **Usar la fecha de descubrimiento como publicación**: simple, pero falsea el criterio de 24 h.
- **Descartar vacantes sin fecha**: se perderían oportunidades válidas.

## Consecuencias

+ El usuario sabe qué está verificado y qué no.
+ Tests deterministas de la ventana temporal.
- Más campos y lógica de clasificación por fuente.
