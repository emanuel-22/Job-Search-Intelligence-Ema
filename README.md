# Job Search Intelligence System Ema (JSIS Ema)

Sistema personal para **descubrir, centralizar, evaluar, priorizar y gestionar oportunidades laborales**, con costo operativo cero y sin perder el control de las decisiones de postulación.

> Estado: **Iteración 0 + redefinición de alcance v0.2** ✅ · Ver el [roadmap](docs/ROADMAP.md).

## Qué hace (MVP)

Cuatro módulos sobre un perfil profesional versionado:

- **Job Discovery**: botón *"Buscar nuevas oportunidades"* que busca de forma incremental en fuentes **autorizadas y gratuitas** (portales ATS de empresas, GetOnBoard, agregadores remotos, importación manual), desde la última búsqueda exitosa de cada fuente, con deduplicación, normalización y verificación de fechas ([catálogo de fuentes](docs/SOURCES_POLICY.md)).
- **Job Matching**: score de **compatibilidad estimada** 0–100 con un motor **determinista** y explicable; IA opcional (Ollama local o Claude) con la misma interfaz ([por qué](docs/adr/0012-zero-cost-ai-providers.md)).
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

Si un puerto ya está ocupado, cambiar `BACKEND_HOST_PORT`, `FRONTEND_HOST_PORT` o `DB_HOST_PORT` en `.env`.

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

### Problemas frecuentes

- **`/health/ready` responde `"database": "unreachable"`**: mirá `docker compose logs backend`. Si dice `password authentication failed`, el volumen de PostgreSQL se creó con otra contraseña (PostgreSQL sólo lee `POSTGRES_PASSWORD` la primera vez). Alineala con: `docker compose exec db psql -U jsi -d jsi -c "ALTER USER jsi WITH PASSWORD '<la de tu .env>'"`, o borrá el volumen con `docker compose down -v` (**borra los datos**).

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
- Los servicios sólo escuchan en `127.0.0.1`.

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
