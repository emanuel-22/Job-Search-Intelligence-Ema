# Arquitectura

> Estado: v0.2 · Decisiones en [`adr/`](adr/README.md).

## 1. Vista de contexto

```
  Usuario ──► Dashboard (Next.js) ──► API REST (FastAPI) ──► PostgreSQL
              botón "Buscar nuevas          │
              oportunidades" + progreso     │ SearchService (segundo plano)
                                            ▼
        ┌──────────────────────┬────────────┴────────────┬─────────────────────┐
        ▼                      ▼                         ▼                     ▼
  APIs públicas gratuitas   Importación manual     Proveedor de IA        Archivos locales
  (ATS, GetOnBoard,         (texto, URL, archivo,  rules (default) /      data/private/
   agregadores remotos)      .eml de alertas)      ollama / anthropic*    (CVs, exports)
                                                    (* opcional, opt-in)
```

## 2. Estilo arquitectónico

**Monolito modular** (ADR-0001) organizado en **cuatro módulos funcionales sobre un núcleo de perfil** (ADR-0013). Puertos y adaptadores sólo donde hay variabilidad real: fuentes (`SourceAdapter`), IA (`AIProvider`), reloj (`Clock`).

```
app/
  core/            # clock, errores, utilidades de texto, redacción de PII
  modules/
    profile/       # núcleo: perfil, fuentes del perfil, preferencias, CV base, versiones
    discovery/     # Job Discovery
      sources/     #   puerto SourceAdapter + adaptadores (manual, greenhouse, lever, ashby, getonboard, …)
      ingestion/   #   extract → normalize → dedupe → store
      quality/     #   cierre, enlaces inválidos, no-vacante, motivos de descarte
      search/      #   SearchService, cursores, ejecuciones, progreso
    matching/      # Job Matching: hard_filters, extraction, scorer, cv_recommendation, ai/{rules,ollama,anthropic}
    dashboard/     # sólo lectura (ADR-0019): listado filtrado, resumen, export CSV y reporte HTML (ADR-0020)
    tracker/       # Application Tracker: máquina de estados de candidatura e historial (ADR-0020)
    intelligence/  # sólo lectura (ADR-0021): skills más pedidas, brechas, roles y modalidades
```

Estructura interna de cada (sub)módulo: `models.py` (ORM) · `schemas.py` (Pydantic) · `repository.py` · `service.py` · `router.py`. Dependencias: `router → service → repository → models`. Entre módulos sólo se usan servicios públicos. Excepción: el módulo de lectura `dashboard` consulta en SQL los modelos de discovery, matching y tracker para filtrar y paginar en la base (ADR-0019, ADR-0020); `intelligence` hace lo mismo para calcular agregados (ADR-0021).

## 3. Búsqueda incremental bajo demanda (ADR-0011)

```
[Botón] ─POST /api/v1/search-runs {mode, sources?, period?}─► 202 {run_id}
                                                     │  409 si hay una activa
                        SearchService (segundo plano)
                        para cada fuente (aislada):
                          ventana = [cursor − overlap, inicio)   (o 7 días la primera vez)
                          acquire → extract → normalize → dedupe/store → quality → matching
                          éxito → cursor = inicio · fallo → cursor sin cambios
[Dashboard] ─GET /api/v1/search-runs/{id} (polling)─► progreso por fuente y totales
```

- Estados de una búsqueda: `queued → running → succeeded | partial | failed | interrupted`.
- Estados por fuente: `pending → running → succeeded | failed | skipped`.
- Exclusión mutua: índice único parcial (una búsqueda activa) + advisory lock de PostgreSQL.
- Heartbeat: al iniciar el backend, las búsquedas `running` sin heartbeat reciente pasan a `interrupted`.
- Reintentos por fuente con backoff exponencial acotado (máx. 3).
- Futuro: una tarea programada sólo llama a `SearchService.start(trigger="scheduled")`.

## 4. Pipeline de una fuente

```
acquire ──► extract ──► normalize ──► dedupe/store ──► quality ──► matching
RawDocument  JobDraft    empresa,      JobPosting +     cierre,       Evaluation
(hash)                   puesto,       JobSighting      inválida,
                         ubicación,                     no-vacante,
                         modalidad,                     descarte
                         fechas
```

- Idempotente: `RawDocument.content_hash` evita re-procesar contenido idéntico.
- Deduplicación: `source + external_id` → URL canónica (sin tracking, IDs de ATS) → `fingerprint` (empresa + puesto + ubicación normalizados).
- Una actualización de contenido o de `source_updated_at` modifica la vacante existente y dispara re-evaluación; nunca crea una nueva.

## 5. Job Matching (ADR-0003, ADR-0012)

**La IA (o las reglas) clasifica; el código puntúa.** Proveedor por defecto: `rules` (determinista). Detalle en [`SCORING.md`](SCORING.md).

## 6. Seguridad y privacidad

- Servicios publicados sólo en `127.0.0.1`; single-user sin autenticación (ADR-0007).
- Secretos por variables de entorno; `SecretStr` evita filtrarlos en logs.
- Doble llave para IA externa: `LLM_PROVIDER=anthropic` **y** `ALLOW_EXTERNAL_LLM=true`, con presupuesto diario.
- Contenido externo = datos no confiables (delimitado, sin tools, salida validada).
- Credenciales de email (R1), si se usan, sólo en `.env`/`data/private`, con permisos de sólo lectura y acotados a una etiqueta.

## 7. Stack y versiones (verificadas el 2026-12-19)

| Capa | Tecnología |
|---|---|
| Backend | Python 3.13, FastAPI 0.162, Pydantic 2.14, pydantic-settings 2.15, SQLAlchemy 2.0.59, Alembic 1.20, psycopg 3.3, structlog 26, Typer 0.29 |
| Tooling backend | uv 0.14, Ruff 0.17, pytest 9.2 |
| Base de datos | PostgreSQL 18 |
| Frontend | Next.js 16.5 (App Router), React 19.3, TypeScript 5, Tailwind CSS 4.3, Vitest 5 |
| Infra | Docker, Docker Compose, GitHub Actions |
| IA (opcional) | Ollama (local), SDK oficial `anthropic` |
| Candidatas (a justificar al usarlas) | `rapidfuzz` (similitud difusa de skills, MIT), `pypdf` y `python-docx` (CVs, R1) |

TypeScript 7 existe, pero se mantiene TS 5 por ser el que soporta `create-next-app` 16.

## 8. Recursos del entorno local

CPU de 16 hilos, 17 GB de RAM, GPU integrada AMD (no aprovechable por Ollama) y **~22 GB libres en disco (96 % usado)**. Implicancias: Ollama sólo en CPU (lento, modelos de 3–8B), y conviene liberar espacio antes de descargar modelos o acumular imágenes Docker.
