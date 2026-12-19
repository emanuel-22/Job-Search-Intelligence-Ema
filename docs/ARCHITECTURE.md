# Arquitectura

> Estado: v0.1 · Las decisiones relevantes están registradas en [`adr/`](adr/).

## 1. Vista de contexto

```
   Usuario ──► Dashboard (Next.js) ──► API REST (FastAPI) ──► PostgreSQL
                                          │
           cron 07:30 ART ──► CLI `jsi run-daily`
                                          │
              ┌───────────────────────────┼──────────────────────────┐
              ▼                           ▼                          ▼
    Fuentes autorizadas          Proveedor LLM (opt-in)      Archivos locales
  (APIs ATS, import manual,      Mock (default) / Anthropic   data/private/
   alertas, Firecrawl*)                                       (CVs, reportes)
```

## 2. Estilo arquitectónico

**Monolito modular** con **puertos y adaptadores** sólo donde hay variabilidad real (fuentes, LLM, fetchers web, exportadores). Cada módulo sigue la misma estructura interna:

```
modules/<name>/
  models.py       # ORM (SQLAlchemy) — persistencia
  schemas.py      # Pydantic — contratos de entrada/salida de la API
  repository.py   # acceso a datos (consultas)
  service.py      # casos de uso / lógica de negocio
  router.py       # endpoints FastAPI (delgados: validan y delegan)
```

Regla de dependencias: `router → service → repository → models`. Los servicios dependen de **puertos** (`Protocol`), no de implementaciones concretas; la composición se hace en un único lugar (dependencias de FastAPI / CLI).

## 3. Módulos

| Módulo | Responsabilidad | Explícitamente NO hace |
|---|---|---|
| `profile` | CRUD, versionado, importación a borrador | Enviar datos fuera sin opt-in |
| `sources` | Adaptadores: obtener datos crudos | Interpretar o puntuar |
| `ingestion` | Extraer, normalizar, fechar, deduplicar, persistir | Llamar al LLM para puntuar |
| `jobs` | Consultas y filtros de vacantes | — |
| `evaluation` | Filtros excluyentes, clasificación de requisitos, scoring, validación | Decidir postulaciones |
| `applications` | Estados e historial | Enviar CVs o mensajes |
| `runs` | Orquestar la ejecución diaria, lock, reintentos, métricas | — |
| `reports` | CSV y HTML | — |
| `analytics` | Agregaciones históricas (R1) | Generalizar al mercado |

## 4. Pipeline de descubrimiento

```
acquire ──► extract ──► normalize ──► dedupe/store ──► evaluate
RawDocument  JobDraft    JobPosting    JobPosting +     Evaluation +
(hash)                   (canónica)    JobSighting      RequirementAssessment
```

- Cada etapa es **idempotente** y persiste su salida: se puede re-procesar sin volver a descargar.
- `acquire` guarda el contenido crudo con `content_hash`; si el hash ya existe, no se re-extrae.
- `normalize` clasifica la fecha (`confirmed` / `estimated` / `unknown`) — ver ADR-0006.
- `dedupe` busca por `source+external_id` → `canonical_url` → `fingerprint`.

## 5. Ejecución diaria

1. cron del host: `30 7 * * * docker compose run --rm backend jsi run-daily` (con `CRON_TZ=America/Argentina/Buenos_Aires` o el equivalente en UTC 10:30).
2. Toma un **advisory lock** de PostgreSQL; si está tomado, termina con `skipped_locked`.
3. Calcula la ventana `[started_at − 24h, started_at)` en UTC.
4. Ejecuta cada fuente habilitada de forma aislada (el fallo de una no corta el resto), con reintentos acotados (backoff exponencial, máx. 3).
5. Evalúa las vacantes nuevas respetando el presupuesto LLM.
6. Registra `search_run` y `search_run_source` (resultados, duplicados, fechas no confirmadas, errores, duración, llamadas/tokens).
7. Genera el reporte HTML diario.

## 6. Motor de evaluación

Ver [`SCORING.md`](SCORING.md). Principio central (ADR-0003): **el LLM clasifica, el código puntúa.**

## 7. Seguridad y privacidad

- Servicios publicados sólo en `127.0.0.1`. Sin autenticación en MVP (single-user, ADR-0007).
- Secretos únicamente por variables de entorno (`.env` fuera de Git); `SecretStr` evita filtrarlos en logs.
- Doble llave para LLM externos: `LLM_PROVIDER != mock` **y** `ALLOW_EXTERNAL_LLM=true`.
- Redacción opcional de PII antes de enviar texto a un proveedor externo.
- Contenido externo = **datos no confiables**: delimitado en el prompt, sin tools disponibles para el modelo, salida restringida por esquema y validada.

## 8. Stack y versiones (verificadas el 2026-12-19)

| Capa | Tecnología |
|---|---|
| Backend | Python 3.13, FastAPI 0.162, Pydantic 2.14, pydantic-settings 2.15, SQLAlchemy 2.0.59, Alembic 1.20, psycopg 3.3, structlog 26, Typer 0.29 |
| Tooling backend | uv 0.14, Ruff 0.17, pytest 9.2 |
| Base de datos | PostgreSQL 18 |
| Frontend | Next.js 16.5 (App Router), React 19.3, TypeScript 5, Tailwind CSS 4.3 |
| Tooling frontend | npm, ESLint 10, Prettier 3, Vitest 5, Testing Library |
| Infra | Docker, Docker Compose, GitHub Actions |
| IA | SDK oficial `anthropic` (Iteración 4), proveedor mock propio |

Nota: TypeScript 7 (compilador nativo) ya existe, pero se mantiene TS 5 porque es la versión que `create-next-app` 16 configura y soporta.

## 9. Estructura del repositorio

```
backend/   app/{config,db,logging_config,health,main,cli}.py, app/core/, app/modules/, tests/
frontend/  src/app/ (App Router), src/test/
docs/      PRD, ARCHITECTURE, ROADMAP, DATA_MODEL, BACKLOG, SCORING, SOURCES_POLICY, adr/
data/      private/ (gitignored)
```
