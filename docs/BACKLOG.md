# Backlog priorizado

Prioridad MoSCoW. Formato de historias: *Como usuario quiero… para…*. Los criterios de aceptación (CA) son verificables por tests.

## MVP (Must)

### E0 — Fundaciones ✅
- [x] Estructura del repositorio y documentación base (PRD, arquitectura, modelo de datos, ADRs).
- [x] Backend FastAPI con configuración por entorno, logging estructurado y `/health`, `/health/ready`.
- [x] Frontend Next.js + Tailwind con página inicial accesible.
- [x] Docker Compose (db, backend, frontend) sólo en `127.0.0.1`, puertos configurables.
- [x] Lint/format (Ruff, ESLint, Prettier), tests (pytest, Vitest), CI en GitHub Actions.

### E1 — Perfil profesional (manual)
- US-1.1 Como usuario quiero cargar mi perfil desde un YAML/JSON para no tipearlo en formularios.
- US-1.2 Como usuario quiero editar cada sección del perfil (experiencia, formación, skills, idiomas, preferencias).
- US-1.3 Como usuario quiero que cada cambio cree una versión para saber con qué perfil se evaluó cada vacante.
- US-1.4 Como usuario quiero registrar varios CV base con etiquetas de foco.

### E2 — Ingesta
- US-2.1 Puerto `SourceAdapter` y adaptador Fixture.
- US-2.2 Importación manual de texto/URL/archivo.
- US-2.3 Adaptador Greenhouse para portales oficiales de empresas configuradas.
- US-2.4 Normalización (modalidad, ubicación, salario, canal de postulación).
- US-2.5 Clasificación de fechas y deduplicación.

### E3 — Ejecución diaria
- US-3.1 `jsi run-daily` con ventana de 24 h y advisory lock.
- US-3.2 Reintentos acotados y aislamiento de fallos por fuente.
- US-3.3 Registro de métricas por ejecución y por fuente; ejemplo de crontab.

### E4 — Evaluación
- US-4.1 Filtros excluyentes configurables.
- US-4.2 Scorer determinista con `scoring.yaml` versionado.
- US-4.3 Proveedor mock determinista.
- US-4.4 Proveedor Anthropic con structured outputs, validación, caché y presupuesto.
- US-4.5 CV base recomendado y recomendación de postulación.

### E5 — Dashboard
- US-5.1 Resumen de las últimas 24 h (confirmadas vs fecha no confirmada).
- US-5.2 Tabla con filtros (puesto, empresa, modalidad, prioridad, compatibilidad) y buscador.
- US-5.3 Detalle de oportunidad con todos los campos mínimos y desglose del score.
- US-5.4 Gestión de estado de candidatura con historial.
- US-5.5 Historial de ejecuciones.

### E6 — Reportes
- US-6.1 Export CSV (respeta filtros).
- US-6.2 Reporte HTML diario en `data/private/reports/`.

## Release 1 (Should) — E7 a E10 · Release 2 (Could) — E11 a E14

Ver [`ROADMAP.md`](ROADMAP.md).

## Criterios de aceptación del MVP

| Id | Criterio |
|---|---|
| CA-INGEST-1 | Dada una misma vacante en Fixture y Greenhouse, tras dos `run-daily` existe 1 `job_posting` y ≥ 2 `job_sighting`. |
| CA-DATE-1 | Una vacante sin fecha verificable queda `date_confidence=unknown`, no aparece en el reporte confirmado y sí en "fecha no confirmada". |
| CA-DATE-2 | Ejecución 07:30 ART (10:30 UTC): sólo entran vacantes con `posted_at`/`reposted_at` en `[10:30 UTC del día anterior, 10:30 UTC)`. |
| CA-RUN-1 | Dos `run-daily` concurrentes → el segundo termina con `skipped_locked` sin procesar. |
| CA-RUN-2 | Cada ejecución registra duración, resultados por fuente, errores y llamadas/tokens de API. |
| CA-EVAL-1 | Con `LLM_PROVIDER=mock`, misma vacante + misma versión de perfil → mismo score exacto. |
| CA-EVAL-2 | Vacante presencial fuera de la zona permitida → `excluded` con motivo explícito. |
| CA-EVAL-3 | Salida LLM que referencia un item de perfil inexistente → degradada a `unknown` y registrada. |
| CA-EVAL-4 | Superado el presupuesto diario → evaluaciones restantes `pending_budget`, sin llamadas externas. |
| CA-PRIV-1 | Con `ALLOW_EXTERNAL_LLM=false` no se realiza ninguna llamada externa de LLM (test). |
| CA-UI-1 | El dashboard permite filtrar, buscar, ver detalle con todos los campos mínimos y cambiar el estado de candidatura; navegable por teclado. |
| CA-REP-1 | Export CSV con filtros aplicados; reporte HTML diario generado en `data/private/reports/`. |
| CA-SEC-1 | Ningún test, fixture ni commit contiene datos personales reales; `.env` y `data/private/` en `.gitignore`. |

## Definición de Hecho (DoD)

- Código con tests (unitarios y, si toca BD o HTTP, de integración) y CI verde.
- Lint y formato sin errores.
- Documentación actualizada (y ADR si hubo una decisión arquitectónica).
- Sin secretos ni datos personales en el diff.
