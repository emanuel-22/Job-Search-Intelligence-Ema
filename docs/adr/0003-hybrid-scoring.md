# ADR-0003: Scoring híbrido: el LLM clasifica, el código puntúa

- **Estado**: Aceptada
- **Fecha**: 2026-12-19

## Contexto

Se requiere un score 0–100 explicable, reproducible y configurable, sin inventar información. Pedirle al LLM un número directamente produce valores poco estables, no auditables y difíciles de calibrar.

## Decisión

El LLM (o la heurística mock) **sólo** extrae requisitos y clasifica cada uno como met/partial/unmet/unknown con evidencia. Un **scorer determinista** calcula el puntaje con pesos versionados en `scoring.yaml`. Filtros excluyentes deterministas se aplican antes. Detalle en `docs/SCORING.md`.

## Alternativas evaluadas

- **Score directo del LLM**: simple, pero no reproducible ni explicable.
- **Sólo reglas/keywords**: reproducible, pero pobre con sinónimos y requisitos implícitos.
- **Embeddings + similitud**: útil para matching, pero un coseno no explica qué requisito falta.

## Consecuencias

+ Cada punto es trazable a un requisito y su evidencia.
+ Se pueden recalibrar pesos sin volver a llamar al LLM.
+ Validación anti-alucinación sobre evidencias.
- Más código propio que mantener; la calidad depende de la extracción de requisitos.
