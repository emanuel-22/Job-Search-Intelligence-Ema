.DEFAULT_GOAL := help
UV_IMAGE := ghcr.io/astral-sh/uv:0.14-python3.13-trixie-slim

help: ## Mostrar comandos disponibles
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'

up: ## Levantar todo el stack (db, backend, frontend)
	docker compose up --build -d

down: ## Detener el stack
	docker compose down

logs: ## Ver logs del stack
	docker compose logs -f

backend-test: ## Lint + tests del backend (requiere uv local)
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest

backend-test-docker: ## Lint + tests del backend dentro de un contenedor (sin uv local)
	docker run --rm --user "$$(id -u):$$(id -g)" -e UV_CACHE_DIR=/tmp/uvc -e UV_PROJECT_ENVIRONMENT=/tmp/venv \
	  -v "$$PWD/backend":/app -w /app $(UV_IMAGE) sh -c "uv sync -q && uv run ruff check . && uv run pytest"

frontend-test: ## Lint, typecheck y tests del frontend
	cd frontend && npm run lint && npm run typecheck && npm test

test: backend-test frontend-test ## Todos los tests
