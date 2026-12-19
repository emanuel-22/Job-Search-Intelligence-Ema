# Job Search Intelligence System Ema (JSIS Ema)

Sistema personal para **descubrir vacantes laborales a diario, evaluarlas contra un perfil profesional con IA explicable y gestionar candidaturas**, sin perder el control de las decisiones de postulación.

> Estado: **Iteración 0 — fundaciones** ✅ · Ver el [roadmap](docs/ROADMAP.md).

## Qué hace (MVP)

- Ingesta de vacantes desde fuentes **autorizadas** (portales oficiales de empresas, importación manual, fixtures) con deduplicación y verificación de fechas.
- Ejecución diaria a las 07:30 (America/Argentina/Buenos_Aires) que considera sólo las publicaciones de las últimas 24 h.
- Score de **compatibilidad estimada** 0–100: el LLM clasifica requisitos y un algoritmo determinista calcula el puntaje ([por qué](docs/adr/0003-hybrid-scoring.md)).
- Dashboard con filtros, detalle, seguimiento de candidaturas, export CSV y reporte HTML diario.
- Funciona **100 % offline** con datos de prueba y un proveedor LLM simulado. Claude (Anthropic) es opcional y requiere opt-in explícito.

Lo que **no** hace: postular, enviar CVs ni mensajes automáticamente; scraping no autorizado; automatizar sesiones personales.

## Stack

FastAPI · SQLAlchemy 2.0 · Alembic · Pydantic 2 · PostgreSQL 18 · Next.js 16 · React 19 · TypeScript · Tailwind CSS 4 · Docker Compose · uv · GitHub Actions. Detalle y versiones en [ARCHITECTURE.md](docs/ARCHITECTURE.md#8-stack-y-versiones-verificadas-el-2026-12-19).

## Inicio rápido

Requisitos: Docker con Compose. Opcionales para desarrollo local: [uv](https://docs.astral.sh/uv/) y Node.js ≥ 22.18.

cp .env.example .env          # ajustar contraseñas y, si hace falta, puertos del host  
docker compose up --build -d  # o: make up

| Servicio | URL por defecto |
|---|---|
| Frontend | http://127.0.0.1:3000 |
| API | http://127.0.0.1:8000 (`/health`, `/health/ready`) |
| Documentación OpenAPI | http://127.0.0.1:8000/docs |

Si un puerto ya está ocupado, cambiar `BACKEND_HOST_PORT`, `FRONTEND_HOST_PORT` o `DB_HOST_PORT` en `.env`.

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
