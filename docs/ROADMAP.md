# Roadmap

Desarrollo incremental: cada iteración termina con demo funcionando, tests verdes, explicación de decisiones y **checkpoint de aprobación** antes de pasar a la siguiente.

## MVP — vertical slice end-to-end (sin APIs pagas)

| Iter. | Entregable | Épicas | Aprendizaje principal | Estado |
|---|---|---|---|---|
| 0 | Documentación, ADRs, esqueleto backend/frontend, Docker Compose, CI, `/health` | E0 | Spec-driven, ADRs, uv, Compose | ✅ |
| 1 | Modelo de datos (perfil), Alembic, API de perfil, seed ficticio, versionado | E1 | SQLAlchemy 2.0, migraciones, Pydantic v2 | ⏳ |
| 2 | Pipeline de ingesta: Fixture, Manual, Greenhouse; normalización, dedup, fechas | E2 | Ports & adapters, idempotencia, UTC | ⏳ |
| 3 | `jsi run-daily`, advisory lock, reintentos, métricas, cron | E3 | Concurrencia, observabilidad | ⏳ |
| 4 | Motor de evaluación: filtros, scorer, mock, Anthropic, validación, presupuesto | E4 | Structured outputs, prompt injection, costos | ⏳ |
| 5 | Dashboard: resumen 24 h, tabla + filtros, detalle, candidaturas, historial | E5 | Next.js App Router, accesibilidad, cliente tipado | ⏳ |
| 6 | Export CSV, reporte HTML diario → **MVP completo** | E6 | Jinja2, exportaciones | ⏳ |

## Release 1 — perfil real y más fuentes

- E7 Importación de CV (PDF/DOCX) y export de LinkedIn a borrador revisable.
- E8 Fuentes: Lever, Ashby, Remotive, alertas de LinkedIn (`.eml`), Firecrawl con allowlist.
- E9 Analítica: skills demandadas, brechas recurrentes, estadísticas de compatibilidad, modalidades, salarios.
- E10 Recomendación de CV base mejorada.

## Release 2 — inteligencia e integraciones

- E11 Tendencias por rol en el tiempo y recomendaciones de capacitación.
- E12 Sincronización con Google Sheets.
- E13 E2E con Playwright, auditoría de accesibilidad (axe), i18n de UI.
- E14 Autenticación si se despliega fuera de localhost.

## Ideas a evaluar (sin compromiso)

- Embeddings para matching semántico de skills (pgvector) — sólo si el matching por alias resulta insuficiente.
- Batch API del proveedor LLM para reducir costos de evaluación diaria.
