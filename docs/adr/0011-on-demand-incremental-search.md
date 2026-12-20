# ADR-0011: Búsqueda incremental bajo demanda con cursores por fuente

- **Estado**: Aceptada (reemplaza ADR-0008)
- **Fecha**: 2026-12-19

## Contexto

Se decidió reemplazar la ejecución diaria programada (07:30) por una búsqueda que el usuario inicia con el botón **"Buscar nuevas oportunidades"**. La búsqueda debe cubrir el período transcurrido desde la última ejecución exitosa **de cada fuente**, no perder oportunidades si una fuente falla, impedir ejecuciones simultáneas y mostrar progreso. Las tareas programadas deben poder agregarse después sin rediseño.

## Decisión

- **Cursor por fuente** (`source_sync_state.last_success_window_end`).
  - Ventana incremental de cada fuente: `[cursor − SEARCH_OVERLAP_MINUTES, inicio_de_la_búsqueda)`.
  - Si la fuente nunca corrió: `[inicio − FIRST_SEARCH_DAYS (7), inicio)`.
  - El cursor **sólo avanza si la fuente terminó con éxito**; si falla, la próxima búsqueda vuelve a cubrir su período (no se pierden oportunidades). El solapamiento se resuelve con la deduplicación.
- **Búsqueda personalizada** (`mode=custom`, período elegido por el usuario): **no mueve los cursores**; es una consulta puntual.
- **Fuentes snapshot vs. búsqueda**: los ATS (Greenhouse, Lever, Ashby…) devuelven todas las vacantes abiertas; ahí la ventana es un **filtro por fecha** y la ausencia en fotos sucesivas indica cierre. Las fuentes de búsqueda (GetOnBoard) se consultan por fecha/paginación hasta pasar el inicio de la ventana.
- **Ejecución**: `POST /api/v1/search-runs` crea la ejecución y responde `202` con su id; el trabajo corre en segundo plano dentro del proceso del backend (`BackgroundTasks` + hilo). El progreso por fuente se persiste en la base y el frontend lo consulta por *polling* (`GET /api/v1/search-runs/{id}`).
- **Exclusión mutua**: índice único parcial "una sola ejecución activa" + `pg_try_advisory_lock`. Si ya hay una activa, la API responde `409` con el id en curso.
- **Robustez**: heartbeat periódico; al iniciar el backend, toda ejecución `running` sin heartbeat reciente pasa a `interrupted` (sus cursores no avanzaron).
- **Extensibilidad**: toda la lógica vive en `SearchService.start(trigger, mode, period)`. Una futura tarea programada (cron, `jsi search`) sólo invoca el mismo servicio con `trigger=scheduled`. No se implementa ahora.

## Alternativas evaluadas

- **Ventana fija de 24 h programada (ADR-0008)**: simple, pero pierde oportunidades si un día no se ejecuta o una fuente falla.
- **Un único cursor global**: más simple, pero el fallo de una fuente obligaría a re-ejecutar todas o perder datos.
- **Celery/RQ + Redis o websockets para el progreso**: más robusto/en tiempo real, pero agrega servicios innecesarios para un usuario; el polling cada 1–2 s es suficiente.

## Consecuencias

+ Ninguna fuente pierde períodos por fallos; búsquedas idempotentes.
+ Cero infraestructura adicional; scheduling futuro sin rediseño.
- Si el contenedor se reinicia a mitad de una búsqueda, hay que relanzarla (queda `interrupted`, sin pérdida).
- Las fuentes snapshot no permiten pedir "sólo lo nuevo": se descarga la foto completa y se filtra localmente.
