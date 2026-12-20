# ADR-0018: Matching con configuración en archivos versionados y una evaluación vigente por vacante

- **Estado**: Aceptada
- **Fecha**: 2026-12-20

## Contexto

El diseño inicial del modelo de datos preveía para el matching:

- tablas `skill` / `skill_alias`, `job_requirement` y `job_skill`;
- una tabla `evaluation` con caché por combinación de versiones;
- una tabla `ai_call` para registrar llamadas a proveedores de IA.

Al implementar la Iteración 4 se constató lo siguiente:

- El diccionario de skills y los pesos son **configuración** de una sola persona: se editan a mano, conviene revisarlos en Git y deben estar versionados para que el score sea reproducible.
- Los requisitos y sus veredictos cambian **juntos**: si cambia la vacante, el perfil o la configuración, se recalculan ambos.
- Por ahora no hay proveedores de IA por API (sólo reglas y el proveedor asistido manual de ADR-0017), así que no hay llamadas que registrar.

## Decisión

1. **Configuración en YAML versionado**: `backend/config/skills.yaml` (skills, familias, alias y familias de rol) y `backend/config/scoring.yaml` (pesos, ajustes, señales de alerta, umbrales). Cada archivo tiene `version` y se valida con Pydantic al cargarse.
2. **Una evaluación vigente por vacante** (`evaluations.job_posting_id` único). Cada evaluación guarda las entradas con las que se calculó:
   - `posting_content_hash` y `profile_version`;
   - `scoring_version` y `skills_version`;
   - `extractor` y `extractor_version`.

   Una evaluación está *vigente* si todas coinciden con el estado actual; si no, se recalcula y reemplaza a la anterior.
3. **Requisitos guardados junto con su veredicto** en `requirement_assessments` (texto, tipo, categoría, cita, veredicto, evidencia, nota, `implicit`, `degraded`). No se crean `job_requirement` ni `job_skill`.
4. **Sin `ai_call`** hasta que exista un proveedor por API.
5. Los descartes por filtros de preferencias reutilizan `posting_discards` (motivos `filter_*`, `rule_ref = "matching:…"`). Se agrega `reverted_by` (`rule` / `user`) para que una regla nunca repita un descarte que la persona revirtió.

## Alternativas evaluadas

- **Catálogo de skills en tablas**: permite editarlo desde la UI y consultarlo por SQL, pero exige migraciones de datos, pantallas de edición y otro mecanismo de versionado. Se puede derivar más adelante desde el YAML.
- **Historial de evaluaciones** (una fila por cálculo): permite comparar extractores en el tiempo, pero multiplica filas sin un caso de uso actual. Lo cubrirán los snapshots de Career Intelligence (R1/R2).
- **Tabla `job_requirement` separada**: normaliza mejor, pero obliga a sincronizar dos tablas que siempre cambian juntas.

## Consecuencias

+ Reproducibilidad simple: la vigencia es una comparación de cinco valores (CA-MATCH-1).
+ La configuración se revisa en Git y cada cambio exige subir su `version`.
+ Menos tablas y menos código de sincronización.
- Editar el diccionario requiere tocar un archivo y reiniciar el backend (está cacheado).
- Career Intelligence agregará skills desde `requirement_assessments.skill` en lugar de `job_skill`.
- Se pierde la evaluación anterior al recalcular. Una evaluación asistida se conserva y re-puntúa si sólo cambió la configuración.
