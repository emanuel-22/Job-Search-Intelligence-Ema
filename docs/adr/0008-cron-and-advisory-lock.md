# ADR-0008: Programación con cron y advisory lock de PostgreSQL

- **Estado**: Reemplazada por [ADR-0011](0011-on-demand-incremental-search.md)
- **Fecha**: 2026-12-19

## Contexto

Se necesita una ejecución diaria configurable (07:30 ART), sin ejecuciones simultáneas, con reintentos controlados.

## Decisión

Un comando CLI `jsi run-daily` (Typer) invocado por cron del host vía `docker compose run --rm backend jsi run-daily`. Exclusión mutua con `pg_try_advisory_lock`: si otra ejecución lo tiene, la nueva termina como `skipped_locked`. Reintentos por fuente con backoff exponencial acotado (tenacity).

## Alternativas evaluadas

- **Celery/RQ + Redis**: robusto, pero agrega dos servicios para una tarea diaria.
- **APScheduler dentro de la API**: acopla el scheduling al proceso web y complica el lock con varias réplicas.
- **Lock por archivo**: no funciona entre contenedores.

## Consecuencias

+ Cero infraestructura adicional; fácil de ejecutar a mano.
+ El lock vive donde viven los datos.
- Depende de que el host esté encendido a la hora programada (aceptable para uso personal).
