# ADR-0001: Monolito modular

- **Estado**: Aceptada
- **Fecha**: 2026-12-19

## Contexto

Sistema de un único usuario, desarrollado por una persona, con varios dominios (perfil, ingesta, evaluación, candidaturas, reportes). Se busca bajo costo operativo y límites claros entre módulos.

## Decisión

Un único backend FastAPI organizado en módulos (`app/modules/<dominio>`) con estructura interna uniforme (models, schemas, repository, service, router). Puertos y adaptadores sólo donde hay variabilidad real: fuentes, LLM, fetchers web y exportadores.

## Alternativas evaluadas

- **Microservicios**: aislamiento y escalado independiente, pero mucha complejidad operativa (red, despliegue, consistencia) sin beneficio para un usuario.
- **Hexagonal estricta en todo**: máxima pureza, pero demasiada ceremonia para módulos CRUD simples.

## Consecuencias

+ Un solo despliegue, transacciones locales, refactors baratos.
+ Los límites de módulo permiten extraer un servicio si algún día hace falta.
- Requiere disciplina para no acoplar módulos (revisión en cada iteración).
