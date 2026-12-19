# ADR-0002: SQLAlchemy 2.0 síncrono con psycopg 3

- **Estado**: Aceptada
- **Fecha**: 2026-12-19

## Contexto

FastAPI soporta endpoints síncronos y asíncronos. La carga de la API es mínima (un usuario); el trabajo intensivo en I/O está en el pipeline batch, no en la API.

## Decisión

Usar la API **síncrona** de SQLAlchemy 2.0 (estilo `select()` tipado, `Mapped[]`) con el driver psycopg 3. Endpoints `def` (FastAPI los ejecuta en un threadpool). Alembic para migraciones.

## Alternativas evaluadas

- **SQLAlchemy async + asyncpg**: mejor concurrencia, pero agrega complejidad (lazy loading prohibido, sesiones async, tests más complejos) sin necesidad real.
- **SQLModel**: menos código, pero mezcla modelos ORM y de API y va por detrás de SQLAlchemy en funcionalidades.

## Consecuencias

+ Código más simple de leer, depurar y testear.
+ Migración futura a async es posible módulo a módulo.
- Si el pipeline necesita alta concurrencia HTTP, se resolverá dentro del pipeline (p. ej. httpx con concurrencia acotada), no en la capa ORM.
