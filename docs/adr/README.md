# Architecture Decision Records

Formato: MADR simplificado (Contexto · Decisión · Alternativas · Consecuencias). Un ADR aceptado no se edita: se reemplaza o modifica con uno nuevo y sólo se actualiza su estado.

| # | Decisión | Estado |
|---|---|---|
| [0001](0001-modular-monolith.md) | Monolito modular | Aceptada |
| [0002](0002-sync-sqlalchemy.md) | SQLAlchemy 2.0 síncrono con psycopg 3 | Aceptada |
| [0003](0003-hybrid-scoring.md) | Scoring híbrido: el LLM clasifica, el código puntúa | Aceptada |
| [0004](0004-llm-provider-port.md) | Puerto LLMProvider con mock por defecto | Reemplazada por [ADR-0012](0012-zero-cost-ai-providers.md) |
| [0005](0005-source-adapters-and-compliance.md) | Adaptadores de fuentes y política de cumplimiento | Reemplazada por [ADR-0014](0014-zero-cost-sources.md) |
| [0006](0006-dates-and-confidence.md) | Modelo de fechas en UTC con nivel de confianza | Reemplazada por [ADR-0015](0015-dates-model-v2.md) |
| [0007](0007-single-user-local-first.md) | Single-user, local-first y privacidad | Aceptada |
| [0008](0008-cron-and-advisory-lock.md) | Programación con cron y advisory lock de PostgreSQL | Reemplazada por [ADR-0011](0011-on-demand-incremental-search.md) |
| [0009](0009-tooling-uv-npm.md) | Tooling: uv para Python y npm para el frontend | Aceptada |
| [0010](0010-languages.md) | Idiomas: código en inglés, documentación en español | Aceptada |
| [0011](0011-on-demand-incremental-search.md) | Búsqueda incremental bajo demanda con cursores por fuente | Aceptada (reemplaza ADR-0008) |
| [0012](0012-zero-cost-ai-providers.md) | IA de costo cero: motor determinista primero, proveedores opcionales | Aceptada (reemplaza ADR-0004) |
| [0013](0013-functional-modules.md) | Cuatro módulos funcionales sobre un núcleo de perfil | Aceptada (complementa ADR-0001) |
| [0014](0014-zero-cost-sources.md) | Catálogo de fuentes de costo cero y política de acceso | Aceptada (reemplaza ADR-0005; modificada por [ADR-0016](0016-firecrawl-optional-free-tier.md)) |
| [0015](0015-dates-model-v2.md) | Modelo de fechas v2: publicación, actualización, republicación, descubrimiento y postulación | Aceptada (reemplaza ADR-0006) |
| [0016](0016-firecrawl-optional-free-tier.md) | Firecrawl como adaptador opcional en su plan gratuito | Aceptada (modifica ADR-0014) |
| [0017](0017-ai-subscriptions-and-free-tiers.md) | Aprovechar suscripciones de IA y niveles gratuitos sin costo adicional | Aceptada |
| [0018](0018-matching-config-files-and-current-evaluation.md) | Matching con configuración en archivos versionados y una evaluación vigente por vacante | Aceptada |
| [0019](0019-dashboard-read-module.md) | Módulo de lectura `dashboard` para el listado de oportunidades | Aceptada |
| [0020](0020-application-tracker-state-machine-and-exports.md) | Application Tracker con máquina de estados e historial; exportaciones en el módulo de lectura | Aceptada |
| [0021](0021-career-intelligence-read-aggregates.md) | Career Intelligence como agregados de lectura sobre las vacantes analizadas | Aceptada |
