# ADR-0010: Idiomas: código en inglés, documentación en español

- **Estado**: Aceptada
- **Fecha**: 2026-12-19

## Contexto

El proyecto es de portfolio (audiencia internacional en código) y a la vez personal (el titular trabaja en español).

## Decisión

Identificadores, comentarios de código, mensajes de commit y nombres de API en **inglés**. Documentación (`docs/`, README) en **español**. La UI inicial en español; i18n se evalúa en R2.

## Alternativas evaluadas

- **Todo en inglés**: máxima visibilidad, menor comodidad para documentar decisiones.
- **Todo en español**: código menos legible para revisores internacionales.

## Consecuencias

+ Código idiomático y documentación cómoda.
- Mezcla de idiomas que hay que mantener consistente (regla registrada en CLAUDE.md).
