# Roadmap

> v0.2 (2026-12-19). Desarrollo incremental: cada iteración entrega su API **y una interfaz mínima usable**, con tests verdes, explicación de decisiones y **checkpoint de aprobación** antes de seguir.

## MVP — costo cero, búsqueda bajo demanda

| Iter. | Entregable | Módulo | Aprendizaje principal | Estado |
|---|---|---|---|---|
| 0 | Documentación, ADRs, esqueleto, Docker Compose, CI, `/health` | — | Spec-driven, ADRs, uv, Compose | ✅ |
| 0.1 | Redefinición de alcance: PRD v0.2, ADRs 0011–0015, catálogo de fuentes verificado | — | Gestión del cambio, ADRs que reemplazan ADRs | ✅ |
| 1 | Ajuste de configuración (`rules`, parámetros de búsqueda); modelo de perfil, fuentes del perfil y CV base; Alembic; importación YAML; **borrador de tu perfil a partir de tus CVs y enlaces**; página de perfil | Perfil | SQLAlchemy 2.0, migraciones, Pydantic v2 | ✅ |
| 2 | Puerto `SourceAdapter`; importación manual (texto/URL/archivo); normalización; equivalencia de URLs; deduplicación; fechas v2; detección de no-vacante; motivos de descarte; lista básica | Discovery | Ports & adapters, idempotencia, UTC | ✅ |
| 3 | Búsqueda bajo demanda: cursores por fuente, lock, segundo plano, progreso, heartbeat; adaptadores **GetOnBoard, Greenhouse, Lever, Ashby, Himalayas, Remotive**; lista de seguimiento desde career-ops y Startups Argentina; detección de cierre; botón con progreso | Discovery | Concurrencia, integración de APIs, resiliencia | ✅ (Startups Argentina con detección de ATS → R1) |
| 4 | Matching determinista: filtros excluyentes, extracción por reglas, diccionario de skills, scorer configurable (alineación y red flags), CV recomendado; detalle con desglose; proveedor asistido copiar/pegar (ADR-0017) | Matching | Diseño de algoritmos explicables | ✅ (skill de Claude Code para el proveedor asistido → R1) |
| 5 | Dashboard: filtros, buscador, pestañas "Fecha no verificada" y "Descartadas", historial de búsquedas | Dashboard (lectura, ADR-0019) | Next.js App Router, accesibilidad | ✅ (estado de candidatura en el detalle → Iteración 6) |
| 6 | Application Tracker: estados + historial, CSV, reporte HTML de una búsqueda | Tracker (+ exportaciones en Dashboard, ADR-0020) | Máquinas de estado, exportaciones | ✅ |
| 7 | Career Intelligence básico: skills más pedidas, brechas recurrentes, roles más compatibles, modalidades → **MVP completo** | Intelligence (lectura, ADR-0021) | SQL analítico, visualización | ✅ |

## Release 1 — más fuentes y IA opcional

- Alertas por email (LinkedIn, Bumeran, Computrabajo, Indeed) — mecanismo según D4.
- Adaptadores: Teamtailor, Workable, Recruitee, SmartRecruiters, Personio, Jobicy, Remote OK, We Work Remotely; JSON-LD de portales de empresas.
- Firecrawl opcional en su plan gratuito (ADR-0016) y evaluación de HiringRoom.
- Importación automática de CV (PDF/DOCX), exportación de LinkedIn y sitio web desde la app.
- Proveedores de IA opcionales: prueba de recursos de **Ollama**; **Gemini (nivel gratuito)** y skill de **Claude Code** con la suscripción (ADR-0017); implementación de **Anthropic** (configuración ya conservada).
- Career Intelligence: requisitos de experiencia, salarios publicados, catálogo de capacitación.

## Release 2 — inteligencia e integraciones

- Tendencias por tipo de puesto en el tiempo y recomendaciones de capacitación.
- Sincronización con Google Sheets.
- Tarea programada reutilizando `SearchService` (sin rediseño).
- Hacker News "Who is hiring?", otros proveedores de IA (OpenAI, Gemini) vía el mismo puerto.
- E2E con Playwright, auditoría de accesibilidad, autenticación si se despliega fuera de localhost.
