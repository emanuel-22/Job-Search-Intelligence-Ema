# Modelo de datos

> Estado: v0.1 (diseño). Se implementa con SQLAlchemy 2.0 + Alembic a partir de la Iteración 1. Puede ajustarse durante la implementación; los cambios relevantes se registran aquí.

## Convenciones

- PK `id` de tipo `UUID` (generado en la aplicación) — evita exponer conteos y facilita importaciones.
- Todas las fechas son `timestamptz` en **UTC**. La zona `America/Argentina/Buenos_Aires` sólo se usa en presentación y scheduling.
- `created_at` / `updated_at` en todas las tablas.
- Enums como `text` + `CHECK` (o `Enum` de SQLAlchemy con `native_enum=False`) para facilitar migraciones.
- Datos semiestructurados en `JSONB` sólo cuando el esquema es variable (payload crudo, desglose del score, snapshot del perfil).

## Diagrama (simplificado)

```
profile 1─* profile_version
profile 1─* experience | education | certification | language | profile_skill *─1 skill 1─* skill_alias
profile 1─1 preferences
profile 1─* cv_document

source 1─* raw_document 1─* job_sighting *─1 job_posting
search_run 1─* search_run_source *─1 source
search_run 1─* job_sighting
job_posting 1─* job_requirement
job_posting 1─* job_skill *─1 skill
job_posting 1─* evaluation *─1 profile_version
evaluation 1─* requirement_assessment *─1 job_requirement
evaluation *─1 cv_document (recomendado)
llm_call *─1 search_run (opcional) / evaluation (opcional)
job_posting 1─0..1 application 1─* application_event
```

## Perfil

| Tabla | Campos principales |
|---|---|
| `profile` | full_name, headline, summary, location, website_url, linkedin_url |
| `profile_version` | profile_id, version (int), snapshot JSONB, created_at — **inmutable** |
| `experience` | company, role, start_date, end_date, is_current, description, achievements[] |
| `education` | institution, degree, field, status (completed / in_progress), start/end |
| `certification` | name, issuer, issued_at, expires_at, url |
| `language` | name, level (CEFR A1–C2 / native) |
| `skill` | canonical_name (único), category (technical / soft / tool / methodology) |
| `skill_alias` | skill_id, alias (único, normalizado) |
| `profile_skill` | skill_id, level (1–5), years, evidence (texto/ids de experiencia) |
| `preferences` | work_modes[], allowed_locations[], relocation, min_salary, target_salary, currency, period, target_roles[], seniority[], excluded_companies[], excluded_keywords[] |
| `cv_document` | label, focus_tags[], file_path (en `data/private`), extracted_text |

## Descubrimiento

| Tabla | Campos principales |
|---|---|
| `source` | key (único), kind (fixture / manual / greenhouse / …), config JSONB, enabled, compliance_notes |
| `raw_document` | source_id, external_id, url, content_hash (único por fuente), fetched_at, payload JSONB / text |
| `job_posting` | company, title, location, work_mode (remote / hybrid / onsite / unknown), employment_type, description, seniority, salary_min, salary_max, salary_currency, salary_period, canonical_url, fingerprint (índice), apply_channel (external_url / email / platform / unknown), apply_url, apply_email, **posted_at**, **reposted_at**, **first_discovered_at**, **date_confidence** (confirmed / estimated / unknown), date_source (api_field / relative_text / none), status (open / closed) |
| `job_sighting` | job_posting_id, source_id, raw_document_id, search_run_id, external_id, source_url, seen_at |
| `job_requirement` | job_posting_id, text, kind (must / nice), category (skill / experience / language / education / other), source_quote |
| `job_skill` | job_posting_id, skill_id, required (bool) |

### Las cuatro fechas

| Fecha | Dónde | Significado |
|---|---|---|
| Publicación original | `job_posting.posted_at` | Lo que declara la fuente |
| Republicación | `job_posting.reposted_at` | Si la fuente informa una nueva publicación |
| Descubrimiento | `job_posting.first_discovered_at` / `job_sighting.seen_at` | Cuándo la vio el sistema |
| Postulación | `application.applied_at` | Cuándo el usuario registró su postulación |

## Evaluación

| Tabla | Campos principales |
|---|---|
| `evaluation` | job_posting_id, profile_version_id, scoring_config_version, prompt_version, provider, model, status (completed / excluded / pending_budget / failed), score (0–100, null si excluida), priority (high / medium / low / excluded), hard_filter_reasons[], recommendation (apply / consider / skip), recommended_cv_id, transferable_skills[], gaps[], rationale, breakdown JSONB |
| `requirement_assessment` | evaluation_id, job_requirement_id, verdict (met / partial / unmet / unknown), evidence_profile_refs[], evidence_quote, notes, degraded (bool: el validador corrigió la salida del LLM) |
| `llm_call` | provider, model, purpose, input_tokens, output_tokens, estimated_cost_usd, latency_ms, status, error, search_run_id, evaluation_id |

Cache de evaluación: clave única `(job_posting_id, content_hash, profile_version_id, scoring_config_version, prompt_version, model)`.

## Candidaturas

| Tabla | Campos principales |
|---|---|
| `application` | job_posting_id (único), status, applied_at, cv_used_id, notes |
| `application_event` | application_id, from_status, to_status, occurred_at, note |

Estados (`application.status`): `new`, `no_application`, `applied_pending`, `interviewing`, `offer_received`, `rejected`, `discarded`, `closed`, `availability_pending`.

## Ejecuciones

| Tabla | Campos principales |
|---|---|
| `search_run` | trigger (cron / manual), status (running / succeeded / partial / failed / skipped_locked), started_at, finished_at, window_start, window_end, error_summary |
| `search_run_source` | search_run_id, source_id, status, fetched, new_postings, duplicates, unconfirmed_date, errors, attempts, duration_ms, api_calls |

## Deduplicación

1. Misma fuente + `external_id` → misma vacante.
2. `canonical_url` normalizada (sin parámetros de tracking, esquema/host en minúsculas).
3. `fingerprint = sha256(normalize(company) | normalize(title) | normalize(location or work_mode))`.

Una coincidencia agrega un `job_sighting`; no crea un nuevo `job_posting`. Si una fuente reporta una fecha más reciente para una vacante conocida, se registra como `reposted_at`.
