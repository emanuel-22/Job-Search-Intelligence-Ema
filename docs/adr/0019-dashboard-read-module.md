# ADR-0019: Módulo de lectura `dashboard` para el listado de oportunidades

- **Estado**: Aceptada
- **Fecha**: 2026-12-20

## Contexto

El dashboard de la Iteración 5 necesita filtrar, ordenar y paginar las vacantes combinando datos de dos módulos:

- de **discovery**: pestaña, texto, modalidad, fuente y búsqueda que trajo la vacante;
- de **matching**: prioridad, compatibilidad mínima y orden por compatibilidad.

En la Iteración 4 el frontend pedía primero 50 vacantes a discovery y después sus puntajes a matching. Ordenar por compatibilidad o filtrar por prioridad sólo era correcto dentro de esas 50.

Las reglas de dependencia (ADR-0013) dicen:

- discovery no conoce a matching;
- matching depende de discovery y del perfil;
- en la Iteración 6, tracker va a sumar al listado el estado de candidatura.

Si el listado viviera en matching, matching tendría que depender de tracker. Si viviera en discovery, discovery tendría que conocer a matching.

## Decisión

1. Se crea **`app/modules/dashboard/`**, un módulo **sólo de lectura**:
   - no tiene tablas ni escribe nada;
   - expone `GET /api/v1/opportunities` (listado) y `GET /api/v1/opportunities/summary` (resumen).
2. **Filtrado, orden y paginación en la base de datos**: una consulta de vacantes con `LEFT JOIN` a su evaluación vigente. Los conteos por pestaña aplican los mismos filtros.
3. **Excepción acotada a "entre módulos sólo servicios públicos"**:
   - el repositorio de dashboard puede leer los modelos ORM de los módulos de los que depende;
   - reutiliza los helpers de consulta que discovery publica (`apply_view`, `apply_text_query`, `newest_first`), así la definición de cada pestaña existe en un solo lugar;
   - la conversión a la respuesta usa funciones públicas de los otros módulos (`posting_summary`, `MatchingService.score_out`, `run_out`).
4. Dirección de dependencias: `dashboard → {discovery, matching}` y, desde la Iteración 6, también `→ tracker`. Ningún módulo depende de dashboard.
5. Los endpoints anteriores (`GET /api/v1/postings`, `GET /api/v1/matching/scores`, `/ranking`) se mantienen para la CLI y para otros clientes.

## Alternativas evaluadas

- **Filtrar en el navegador**: es lo más simple, pero obliga a traer todas las vacantes y no escala; el orden por compatibilidad quedaba mal con la paginación.
- **Listado en matching**: matching ya une vacantes con evaluaciones, pero quedaría acoplado a tracker en la Iteración 6.
- **Vista materializada o tabla de lectura (CQRS completo)**: es más rápida con muchos datos, pero hay que mantenerla sincronizada. Con cientos de vacantes, una consulta con índices alcanza.
- **Componer llamadas a servicios en lugar de SQL**: respeta la regla al pie de la letra, pero impide paginar y ordenar en la base.

## Consecuencias

- El frontend hace una sola petición por página y el orden "Mayor compatibilidad" es correcto sobre todas las vacantes.
- Un cambio en las columnas de `job_postings` o `evaluations` puede romper las consultas de dashboard. Los tests de integración de dashboard lo detectan.
- Las prioridades se filtran con la evaluación guardada. La vista pide evaluar lo pendiente antes de cargar el listado, así que normalmente está vigente; la respuesta incluye `current` por si no lo está.
