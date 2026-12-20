# Job Search Intelligence System Ema (JSIS Ema)

Sistema personal para **descubrir, centralizar, evaluar, priorizar y gestionar oportunidades laborales**, con costo operativo cero y sin perder el control de las decisiones de postulación.

> Estado: **MVP completo** (Iteraciones 0–7 ✅) · Ver el [roadmap](docs/ROADMAP.md).

## Qué hace (MVP)

Cuatro módulos sobre un perfil profesional versionado:

- **Job Discovery**: botón *"Buscar nuevas oportunidades"* que busca de forma incremental en fuentes **autorizadas y gratuitas** (portales ATS de empresas, GetOnBoard, agregadores remotos, importación manual), desde la última búsqueda exitosa de cada fuente, con deduplicación, normalización y verificación de fechas ([catálogo de fuentes](docs/SOURCES_POLICY.md)).
- **Job Matching**: score de **compatibilidad estimada** 0–100 con un motor **determinista** y explicable, más un modo asistido en el que pegás un paquete en tu propio Claude/ChatGPT/Gemini ([cómo se calcula](docs/SCORING.md), [por qué](docs/adr/0012-zero-cost-ai-providers.md)).
- **Application Tracker**: estados de candidatura con historial, export CSV y reporte HTML.
- **Career Intelligence**: skills más solicitadas y brechas recurrentes en las vacantes analizadas.

Funciona **100 % local y sin servicios pagos**. Cualquier proveedor de IA externo requiere opt-in explícito.

Lo que **no** hace: postular, enviar CVs ni mensajes automáticamente; scraping no autorizado; automatizar sesiones personales.

## Stack

FastAPI · SQLAlchemy 2.0 · Alembic · Pydantic 2 · PostgreSQL 18 · Next.js 16 · React 19 · TypeScript · Tailwind CSS 4 · Docker Compose · uv · GitHub Actions. Detalle y versiones en [ARCHITECTURE.md](docs/ARCHITECTURE.md#8-stack-y-versiones-verificadas-el-2026-12-19).

## Inicio rápido

Requisitos: Docker con Compose. Opcionales para desarrollo local: [uv](https://docs.astral.sh/uv/) y Node.js ≥ 22.18.

```bash
cp .env.example .env          # ajustar contraseñas y, si hace falta, puertos del host
docker compose up --build -d  # o: make up (aplica las migraciones al iniciar el backend)
```

| Servicio | URL por defecto |
|---|---|
| Frontend | http://127.0.0.1:3000 |
| API | http://127.0.0.1:8000 (`/health`, `/health/ready`) |
| Documentación OpenAPI | http://127.0.0.1:8000/docs |
| pgAdmin (opcional, `make pgadmin`) | http://127.0.0.1:5050 |

Si un puerto ya está ocupado, cambiar `BACKEND_HOST_PORT`, `FRONTEND_HOST_PORT`, `DB_HOST_PORT` o `PGADMIN_HOST_PORT` en `.env`. `make down` detiene todo, pgAdmin incluido.

### Cargar tu perfil

1. Guardá tus CVs en `data/private/profile/cv/` (carpeta ignorada por Git).
2. Escribí `data/private/profile/profile.yaml` con el formato de [`backend/tests/fixtures/profile_example.yaml`](backend/tests/fixtures/profile_example.yaml) (datos ficticios).
3. Importalo (cada cambio de contenido crea una versión nueva):

```bash
docker compose exec backend jsi profile import data/private/profile/profile.yaml --note "motivo del cambio"
docker compose exec backend jsi profile export data/private/profile/export.yaml   # copia del perfil actual
```

4. Revisalo en http://127.0.0.1:3000/perfil. Ahí también podés agregar o quitar **enlaces** (sitio web, certificados, perfiles en plataformas). Registrar un enlace no hace que el sistema entre a esa página.

### Importar vacantes

En http://127.0.0.1:3000/vacantes podés pegar el texto de un aviso, elegir una página guardada con Ctrl+S (.html) o un archivo .json con varias vacantes. También desde la terminal:

```bash
docker compose exec backend jsi postings import data/private/vacantes.json   # o .html / .txt
```

Formato del JSON: una lista de objetos con `text` o `html` y, opcionalmente, `url`, `title`, `company`, `location`, `work_mode` (`remote`/`hybrid`/`onsite`), `posted_on` (AAAA-MM-DD) y `origin`. Los enlaces se guardan pero no se visitan.

Las vacantes se ordenan en tres pestañas: **Vacantes** (fecha confirmada por la fuente), **Fecha no verificada** (la mayoría de las importaciones manuales) y **Descartadas** (siempre reversibles).

### Buscar vacantes en fuentes

1. En http://127.0.0.1:3000/fuentes cargá las fuentes de ejemplo o agregá empresas pegando su página de empleos de Greenhouse, Lever o Ashby (por ejemplo `https://jobs.lever.co/empresa`).
2. En /vacantes, **Buscar nuevas oportunidades**. Cada fuente busca desde su última búsqueda exitosa (la primera vez, los últimos 7 días) y se ve el progreso por fuente. Si una fuente falla, la próxima búsqueda vuelve a cubrir su período.
3. Para mirar hacia atrás, **Buscar en un período personalizado** (no cambia el punto de partida de las búsquedas normales).

Desde la terminal:

```bash
docker compose exec backend jsi sources seed-examples
docker compose exec backend jsi sources add https://boards.greenhouse.io/empresa --label "Empresa"
docker compose exec backend jsi search run                      # incremental
docker compose exec backend jsi search run --from 2026-12-01 --to 2026-12-15 -s getonbrd
```

**Registro de career-ops.** Descargá un archivo de `employers/boards/<ats>/` de https://github.com/career-ops-hq/career-ops (licencia CC BY 4.0, autor Santiago Fernández de Valderrama y colaboradores) a `data/private/` e importá un subconjunto:

```bash
docker compose exec backend jsi sources import-registry data/private/greenhouse-a.ndjson --name acme
```

Cada fuente importada guarda la atribución, que se muestra en /fuentes. Sin filtros, se rechazan más de 50 tableros a la vez.

### Evaluar vacantes (matching)

Al abrir **Vacantes**, y después de cada búsqueda o importación, JSIS evalúa contra tu perfil las vacantes nuevas o que cambiaron. Cada vacante muestra su compatibilidad estimada. **Mayor compatibilidad** ordena por puntaje, y el detalle explica el cálculo:
- requisitos cumplidos con su evidencia en tu perfil;
- ajustes;
- CV sugerido.

Las vacantes que no cumplen tus preferencias (por ejemplo, presencial fuera de tu zona) pasan a **Descartadas** con el motivo; si restaurás una, no se vuelve a descartar. Pesos y diccionario: `backend/config/scoring.yaml` y `skills.yaml`. Si los cambiás, subí su `version` y reiniciá el backend.

**Evaluación asistida (opcional, costo cero):** en Vacantes → *Evaluación asistida*:
1. Generá el paquete (tu perfil va resumido, sin nombre, contacto, empresas ni salario).
2. Pegalo en tu asistente.
3. Pegá la respuesta JSON en JSIS.

JSIS valida citas y evidencias, y recalcula el puntaje con sus propias reglas.

```bash
docker compose exec backend jsi matching evaluate            # --force para recalcular todo
docker compose exec backend jsi matching ranking --limit 20
docker compose exec backend jsi matching export-pending data/private/paquete.txt --limit 5
docker compose exec backend jsi matching import data/private/respuesta.json --tool claude
```

### Usar el dashboard

En **Vacantes**:
- **Resumen**: vacantes abiertas por prioridad y qué trajo la última búsqueda. Cada número es un atajo al filtro correspondiente.
- **Filtros**: puesto o empresa, modalidad, prioridad, compatibilidad mínima y fuente; orden por fecha o por compatibilidad; páginas de 25.
- Los filtros quedan en la dirección de la página (por ejemplo `/vacantes?priority=high&sort=fit`): podés recargar o guardar la búsqueda como marcador.
- **Pestañas**: con Tab llegás a la pestaña activa y con las flechas cambiás de pestaña.

En **Búsquedas** está el historial completo, con los resultados por fuente y un enlace a las vacantes que trajo cada búsqueda.

### Registrar candidaturas y exportar

- En el detalle de cada vacante, el panel **Candidatura** registra lo que hiciste:
  - el estado (por ejemplo "Postulada/Pendiente");
  - la fecha (puede ser anterior a hoy);
  - el CV usado;
  - una nota.
- Para dejar sólo una nota, elegí el mismo estado. Si cargaste algo por error, marcá **Corregir un error**: queda en el historial como corrección.
- La app sólo lleva el registro: **nunca se postula ni escribe por vos**.
- **Candidaturas** lista todo lo registrado, con conteos por estado.
- En **Vacantes**, **Exportar CSV** descarga el listado con los filtros actuales (todas las páginas).
- En **Búsquedas**, cada búsqueda tiene su **reporte HTML**: **Ver reporte HTML** lo abre en una pestaña nueva y **Guardar reporte** lo escribe en `data/private/reports/` (excluido de Git).

### Inteligencia de carrera

En **Inteligencia** ves, sobre las vacantes que la app analizó:
- las habilidades más pedidas;
- las brechas que se repiten y lo que cumplís sólo en parte;
- los roles con mayor compatibilidad;
- las modalidades.

Por defecto cuenta las vacantes abiertas; con **Todas** suma las descartadas y cerradas. Describe esas vacantes, no el mercado laboral en general.

### Ver la base de datos (pgAdmin)

El puerto 5432 no se abre en el navegador: PostgreSQL usa su propio protocolo, no HTTP. Para mirar los datos hay un cliente web opcional:

```bash
make pgadmin        # o: docker compose --profile tools up -d pgadmin
```

La primera vez descarga la imagen (unos 170 MB) y tarda alrededor de un minuto en arrancar. La conexión ya viene configurada en [`docker/pgadmin/servers.json`](docker/pgadmin/servers.json), sin contraseña.

1. Abrí http://127.0.0.1:5050 (o el puerto de `PGADMIN_HOST_PORT`). No pide usuario: corre en modo escritorio y sólo escucha en tu máquina.
2. A la izquierda, abrí **Job Search Intelligence → JSI (local)** e ingresá la contraseña `POSTGRES_PASSWORD` de tu `.env`. Si marcás que la recuerde, queda guardada en el volumen `pgadmin-data`, no en el repositorio.
3. Recorrida sugerida:
   - **Schemas → public → Tables**: las tablas. Clic derecho → *View/Edit Data* para ver filas.
   - **Tools → Query Tool**: para escribir consultas SQL.
   - Clic derecho en la base `jsi` → **ERD For Database**: el diagrama de tablas y relaciones.

Usá sólo consultas de lectura (`SELECT`): los cambios hechos a mano no pasan por las reglas de la app. El detalle de cada tabla está en [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md). Para detener pgAdmin: `make pgadmin-down`.

Alternativa por consola: `docker compose exec db psql -U jsi -d jsi`.

### Problemas frecuentes

- **`/health/ready` responde `"database": "unreachable"`**: mirá `docker compose logs backend`. Si dice `password authentication failed`, el volumen de PostgreSQL se creó con otra contraseña (PostgreSQL sólo lee `POSTGRES_PASSWORD` la primera vez). Alineala con: `docker compose exec db psql -U jsi -d jsi -c "ALTER USER jsi WITH PASSWORD '<la de tu .env>'"`, o borrá el volumen con `docker compose down -v` (**borra los datos**).
- **http://127.0.0.1:5050 no carga justo después de `make pgadmin`**: pgAdmin todavía está arrancando. Esperá un minuto; si sigue sin responder, mirá `docker compose --profile tools logs pgadmin`.

## Desarrollo

```bash
make help                 # lista de comandos
make backend-test         # lint + tests del backend (uv local)
make backend-test-docker  # lo mismo, sin instalar uv (usa la imagen oficial)
make frontend-test        # lint + typecheck + tests del frontend
```

Frontend en modo desarrollo: `cd frontend && npm install && npm run dev`.

## Privacidad

- Los datos personales (CVs, exports, reportes) viven en `data/private/`, excluido de Git, y en el volumen de PostgreSQL.
- Ningún dato se envía a un proveedor LLM externo salvo que `LLM_PROVIDER=anthropic` **y** `ALLOW_EXTERNAL_LLM=true`.
- Los servicios sólo escuchan en `127.0.0.1`, pgAdmin incluido.

## Documentación

| Documento | Contenido |
|---|---|
| [PRD](docs/PRD.md) | Problema, objetivos, requerimientos |
| [Arquitectura](docs/ARCHITECTURE.md) | Módulos, pipeline, seguridad, stack |
| [Modelo de datos](docs/DATA_MODEL.md) | Entidades, fechas, deduplicación |
| [Scoring](docs/SCORING.md) | Motor de evaluación explicable |
| [Política de fuentes](docs/SOURCES_POLICY.md) | Fuentes autorizadas y confianza de fechas |
| [Backlog](docs/BACKLOG.md) | Historias y criterios de aceptación |
| [Roadmap](docs/ROADMAP.md) | Iteraciones y releases |
| [ADRs](docs/adr/README.md) | Decisiones de arquitectura |
