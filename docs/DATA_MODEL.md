# Modelo de datos

> Estado: v0.2. Perfil (Iteración 1) y Job Discovery sin búsquedas (Iteración 2) implementados; el resto es diseño. Se implementa con SQLAlchemy 2.0 + Alembic de forma incremental desde la Iteración 1. Los cambios respecto de la implementación se registran aquí.

## Convenciones

- PK `id` `UUID` generado en la aplicación.
- Fechas `timestamptz` en **UTC** (ADR-0015). La zona `America/Argentina/Buenos_Aires` sólo se usa en presentación.
- `created_at` / `updated_at` en todas las tablas.
- Enums como `text` + `CHECK` (SQLAlchemy `Enum(native_enum=False)`).
- `JSONB` sólo para datos de esquema variable (payload crudo, desglose del score, snapshot del perfil, progreso).

## Diagrama (simplificado)

```
profiles 1─* profile_versions        (documento JSONB del perfil + historial inmutable)
profile_sources                       cv_documents          (registros independientes: un solo usuario)
skill 1─* skill_alias                 (catálogo de skills: Iteración 4)

source 1─1 source_sync_state          company 1─* company_alias
source 1─* raw_document 1─* job_sighting *─1 job_posting *─1 company
search_run 1─* search_run_source *─1 source
search_run 1─* job_sighting
job_posting 1─* job_requirement       job_posting 1─* job_skill *─1 skill
job_posting 1─* posting_discard
job_posting 1─* evaluation *─1 profile_version
evaluation 1─* requirement_assessment *─1 job_requirement
job_posting 1─0..1 application 1─* application_event
ai_call *─1 search_run | evaluation (opcionales)
```

## Núcleo: perfil (implementado en la Iteración 1)

El perfil se guarda como **un documento JSON validado** (`ProfileDocument`, Pydantic) dentro de una fila de `profiles`, y cada cambio deja una copia inmutable en `profile_versions`.

| Tabla | Campos principales |
|---|---|
| `profiles` | id, document JSONB, document_hash (SHA-256 del JSON canónico), current_version, created_at/updated_at. Una sola fila. |
| `profile_versions` | profile_id (FK, cascade), version (único por perfil), document JSONB, document_hash, change_note, created_at — **inmutable** |
| `profile_sources` | key (único), kind (`cv_file` / `linkedin_export` / `website` / `certificates_url` / `platform_profile` / `other`, CHECK), label, url **o** file_path (CHECK: exactamente uno; ruta relativa a `data/private`, sin `..`), notes, last_imported_at |
| `cv_documents` | key (único), label, file_path (en `data/private`), language (`es` / `en`), focus_tags text[] |

Contenido del documento (`backend/app/modules/profile/schemas.py`):

| Sección | Campos |
|---|---|
| `basics` | full_name, headline, summary, location, email, phone, website_url, linkedin_url |
| `experience[]` | key, company, role, location, work_mode, start/end (`YYYY-MM`), is_current, description, achievements[], skills[], source_keys[] |
| `education[]` | key, institution, degree, field, status (completed / in_progress / unknown), start/end, notes, source_keys[] |
| `certifications[]` | key, name, issuer, platform, category, issued, credential_url, source_keys[] |
| `languages[]` | name, level (CEFR A1–C2 / native / unknown), notes |
| `skills[]` | name, category (technical / tool / methodology / soft / domain), level 1–5, **evidence[]** (keys de experiencia, formación o certificación) |
| `preferences` | target_roles[], seniority[], work_modes[], allowed_locations[], relocation, min/target_salary, salary_currency, salary_period, excluded_companies[], excluded_keywords[], north_star |
| `review_notes[]` | preguntas abiertas para la revisión manual |

Reglas de validación ("nada se inventa"):
- Cada skill debe citar evidencia existente en el mismo documento; cada `source_keys` debe existir en `profile_sources`.
- Keys únicas entre experiencia, formación y certificaciones; un puesto actual no tiene fecha de fin; campos desconocidos se rechazan (`extra="forbid"`).
- Una fuente citada por el perfil no se puede borrar (409).
- Guardar el mismo contenido no crea versión: sólo cambia la versión si cambia el hash.

**Por qué un documento y no tablas por sección** (cambio respecto del diseño v0.2):
- Es lo que se revisa y edita como unidad (YAML ↔ UI) y lo que cada evaluación necesita congelar como versión; con tablas habría que reconstruir el snapshot uniendo 8 tablas.
- Un solo usuario y pocos cientos de ítems: no hay consultas relacionales sobre el perfil que justifiquen la normalización.
- Contrapartida: la integridad la garantiza Pydantic, no claves foráneas. Si el matching (Iteración 4) necesita consultar skills por SQL, se agregará el catálogo `skill` / `skill_alias` y una proyección derivada del documento.
- `profile_sources` y `cv_documents` sí son tablas, porque se administran por separado (formulario de enlaces, archivos) y no versionan con el contenido.

## Job Discovery

> **Implementado en la Iteración 2** (`backend/app/modules/discovery/`): `sources`, `raw_documents`, `companies`, `company_aliases`, `job_postings`, `job_sightings`, `posting_discards`. Las tablas usan nombres en plural, como las del perfil. **Iteración 3:** `source_sync_state`, `search_runs`, `search_run_sources`, `job_postings.link_checked_at` y la FK `job_sightings.search_run_id`. `job_requirement` y `job_skill` llegan en la Iteración 4.
>
> Diferencias con el diseño:
> - `job_postings.link_key`: identidad del enlace (`greenhouse:<id>`, `lever:<empresa>/<uuid>`, `ashby:<board>/<uuid>`, `linkedin:<id>`, `getonbrd:<slug>` o `url:<url canónica>`), además de `canonical_url`.
> - `job_postings.source_id` (fuente de origen) y `content_hash` (hash de los campos de contenido, para detectar actualizaciones).
> - `job_sightings.matched_by` (`external_id` / `link` / `fingerprint` / `content`): explica por qué se consideró la misma vacante. `search_run_id` es nulo en importaciones manuales (FK con `ON DELETE SET NULL`).
> - La migración crea la fuente `manual` (kind `import`).

| Tabla | Campos principales |
|---|---|
| `source` | key (único), kind (`snapshot` / `search` / `feed` / `import`), adapter, config JSONB (board, consultas), enabled, attribution, rate_limit |
| `source_sync_state` | source_id, **last_success_window_end** (cursor), last_attempt_at, last_success_at, consecutive_failures, last_error |
| `company` · `company_alias` | nombre canónico y alias normalizados |
| `raw_document` | source_id, external_id, url, content_hash (único por fuente), fetched_at, payload |
| `job_posting` | company_id, company_name_raw, title, title_normalized, seniority, location, location_normalized, work_mode (remote / hybrid / onsite / unknown), employment_type, description, salary_min/max/currency/period, canonical_url, fingerprint, apply_channel (external_url / email / platform / unknown), apply_url, apply_email, **posted_at**, **source_updated_at**, **reposted_at**, **first_discovered_at**, **last_seen_at**, **closed_at**, date_confidence (confirmed / estimated / unknown), date_source, status (open / closed / discarded), link_status (ok / invalid / unchecked), missing_snapshot_count |
| `job_sighting` | job_posting_id, source_id, raw_document_id, search_run_id, external_id, source_url, seen_at, change (new / updated / unchanged / reposted) |
| `posting_discard` | job_posting_id, reason (ver catálogo), detail, rule_ref, discarded_at, reverted_at |
| `job_requirement` | job_posting_id, text, kind (must / nice), category (skill / experience / language / education / other), source_quote |
| `job_skill` | job_posting_id, skill_id, required |

### Catálogo de motivos de descarte

`duplicate` · `closed` · `invalid_link` · `not_a_job` · `filter_work_mode` · `filter_location` · `filter_salary` · `filter_excluded_company` · `filter_excluded_keyword` · `filter_language` · `filter_seniority` · `manual`. Los descartes son **reversibles** (`reverted_at`).

### Búsquedas

| Tabla | Campos principales |
|---|---|
| `search_run` | trigger (manual / scheduled*), mode (incremental / custom), status (queued / running / succeeded / partial / failed / interrupted), requested_sources[], custom_from, custom_to, started_at, finished_at, heartbeat_at, totals JSONB, error_summary — índice único parcial: una sola fila `queued`/`running` |
| `search_run_source` | search_run_id, source_id, status (pending / running / succeeded / failed / skipped), window_start, window_end, attempts, fetched, new_postings, updated, reposted, duplicates, discarded, unconfirmed_date, errors, duration_ms, api_calls |

\* `scheduled` reservado para el futuro.

Implementación (Iteración 3):
- No hay `requested_sources[]`: las fuentes de una búsqueda quedan en sus filas de `search_run_sources` (con `position`).
- `search_run_sources` agrega `started_at`, `finished_at`, `out_of_window` (ítems nuevos publicados antes de la ventana), `closed` y `error`.
- `totals` suma los contadores de las fuentes más `sources_failed`, `sources_skipped`, `links_checked`, `links_invalid` y `link_api_calls`.
- Exclusión mutua: índice único parcial `uq_search_runs_single_active` **y** `pg_try_advisory_lock` durante la ejecución (API y CLI no pueden buscar a la vez).
- Un hilo actualiza `heartbeat_at` cada 15 s; una búsqueda activa sin heartbeat por más de 90 s pasa a `interrupted` (al iniciar el backend o al pedir una búsqueda nueva).

Reglas del cursor (`source_sync_state.last_success_window_end`):
- Sólo avanza si la fuente termina bien y la búsqueda es incremental. Si algún ítem no pudo guardarse, el cursor se queda en la fecha de publicación del primero de ellos, para volver a leerlo.
- Ventana: primera vez `[inicio − 7 días − extra, inicio)`; después `[cursor − 60 min − extra, inicio)`, con `extra = config.extra_lookback_hours` (Remotive: 48 h por su demora de 24 h).
- `config.min_interval_hours` omite la fuente si se consultó hace menos (Remotive: 6 h).
- Ítem ya conocido (misma fuente + `external_id`) y sin cambios: sólo actualiza `last_seen_at` (no crea un avistamiento por búsqueda). Conocido con cambios: pasa por el pipeline. Desconocido y publicado antes de la ventana: se omite (`out_of_window`).

### Fechas (ADR-0015)

| Fecha | Campo | Nota |
|---|---|---|
| Publicación | `posted_at` | Declarada por la fuente |
| Actualización | `source_updated_at` | No convierte la vacante en nueva |
| Republicación | `reposted_at` | Nueva fecha de publicación o reaparición tras cierre |
| Descubrimiento | `first_discovered_at`, `last_seen_at`, `job_sighting.seen_at` | Del sistema |
| Cierre | `closed_at` | 2 fotos sin aparecer o enlace 404/410 |
| Postulación | `application.applied_at` | Del usuario |

### Deduplicación y equivalencia de enlaces

1. Misma fuente + `external_id`.
2. URL canónica: esquema/host en minúsculas, sin parámetros de tracking (`utm_*`, `ref`, `trk`…), sin barra final, y extracción de IDs conocidos (Greenhouse `jobs/{id}`, Lever `{company}/{uuid}`, Ashby `{board}/{uuid}`, LinkedIn `jobs/view/{id}`).
3. `fingerprint = sha256(empresa_normalizada | puesto_normalizado | ubicación_o_modalidad)`.

4. Contenido idéntico (`content_hash`): el mismo texto pegado dos veces.

El fingerprint sólo se usa si se conoce la empresa: sin empresa, dos reclutadores con el mismo puesto genérico se fusionarían por error. Por eso un texto **distinto** sin enlace ni empresa se registra como vacante nueva.

Coincidencia → nuevo `job_sighting` (y actualización si cambió el contenido), nunca un nuevo `job_posting`.

Reglas de fusión (Iteración 2):
- Sólo el **mismo ítem reenviado por su fuente** (mismo `external_id`) puede sobrescribir campos. Cualquier otra coincidencia (otra fuente, una segunda pegada manual) sólo completa campos vacíos.
- Una fecha `confirmed` posterior en más de 1 día a la publicación original → `reposted_at` (republicación). Una fecha de mayor confianza para la misma publicación sólo mejora el registro.
- Si una regla había descartado la vacante como `not_a_job` y la nueva aparición sí pasa las reglas, el descarte se revierte y el contenido nuevo reemplaza al anterior. Los descartes `manual` nunca se revierten solos.
- Si estaba `closed` y vuelve a aparecer abierta → se reabre como republicada.
- (Iteración 3) Las coincidencias débiles (fingerprint, contenido) nunca unen dos vacantes con IDs de ATS distintos ni con distinto `external_id` de la misma fuente: una empresa puede publicar el mismo puesto varias veces.
- (Iteración 3) Textos largos se recortan al tamaño de su columna (por ejemplo, Himalayas lista decenas de países); los IDs de más de 200 caracteres se reemplazan por su hash `sha256:` (nunca se truncan).

## Job Matching

| Tabla | Campos principales |
|---|---|
| `evaluation` | job_posting_id, profile_version_id, scoring_config_version, extractor (rules / ollama / anthropic), extractor_version, model, status (completed / excluded / pending_budget / failed), score, priority (high / medium / low / excluded), recommendation (apply / consider / skip), recommended_cv_id, transferable_skills[], gaps[], rationale, confidence, breakdown JSONB |
| `requirement_assessment` | evaluation_id, job_requirement_id, verdict (met / partial / unmet / unknown), evidence_profile_refs[], evidence_quote, degraded |
| `ai_call` | provider, model, purpose, input_tokens, output_tokens, estimated_cost_usd, latency_ms, status, error — sólo para proveedores de IA |

Caché: única por `(job_posting_id, content_hash, profile_version_id, scoring_config_version, extractor, extractor_version, model)`.

## Application Tracker

| Tabla | Campos principales |
|---|---|
| `application` | job_posting_id (único), status, applied_at, cv_used_id, notes |
| `application_event` | application_id, from_status, to_status, occurred_at, note |

Estados: `new`, `no_application`, `applied_pending`, `interviewing`, `offer_received`, `rejected`, `discarded`, `closed`, `availability_pending`.

## Career Intelligence

Sin tablas propias en el MVP: **vistas/consultas agregadas** sobre `job_skill`, `job_requirement`, `requirement_assessment`, `evaluation` y `job_posting` (skills más solicitadas, brechas recurrentes, roles con mayor compatibilidad, modalidades). En R1/R2 se evalúa `learning_resource` (catálogo configurable de capacitación vinculado a skills) y snapshots periódicos para tendencias.
