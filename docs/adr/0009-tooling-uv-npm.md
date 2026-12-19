# ADR-0009: Tooling: uv para Python y npm para el frontend

- **Estado**: Aceptada
- **Fecha**: 2026-12-19

## Contexto

Se busca reproducibilidad (lockfiles), velocidad y bajo número de herramientas.

## Decisión

**uv** gestiona Python, dependencias y lockfile (`uv.lock`), con grupos de dependencias de desarrollo. **npm** (incluido con Node) para el frontend con `package-lock.json`. Ruff para lint+formato Python; ESLint + Prettier para TypeScript.

## Alternativas evaluadas

- **pip + requirements.txt**: universal, pero sin lock robusto ni gestión de versiones de Python.
- **Poetry / pnpm**: maduros, pero agregan herramientas sin beneficio decisivo aquí.

## Consecuencias

+ Instalaciones rápidas y reproducibles; mismo flujo local, en Docker y en CI.
- uv no viene preinstalado: se puede usar vía la imagen Docker oficial (`make backend-test-docker`).
