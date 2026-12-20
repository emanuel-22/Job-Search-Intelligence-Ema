# ADR-0005: Adaptadores de fuentes y política de cumplimiento

- **Estado**: Reemplazada por [ADR-0014](0014-zero-cost-sources.md)
- **Fecha**: 2026-12-19

## Contexto

Las vacantes provienen de fuentes heterogéneas, algunas con restricciones legales o de términos de uso. Se exige no hacer scraping no autorizado ni comprometer cuentas.

## Decisión

Puerto `SourceAdapter` cuya única responsabilidad es **adquirir** datos crudos (`RawDocument`). Extracción, normalización, deduplicación y evaluación son etapas separadas del pipeline. Cada adaptador declara su base de uso permitido en `docs/SOURCES_POLICY.md`. Fetchers web genéricos (Firecrawl) sólo sobre una allowlist de dominios.

## Alternativas evaluadas

- **Scraper genérico de cualquier sitio**: máxima cobertura, inaceptable por términos de uso y riesgo de bloqueo de cuentas.
- **Un adaptador que haga todo (fetch + parse + score)**: menos archivos, pero imposible de testear y re-procesar.

## Consecuencias

+ Nuevas fuentes sin tocar el resto del pipeline.
+ Re-procesamiento sin re-descargar.
- Menor cobertura de LinkedIn: se compensa con alertas oficiales e importación manual.
