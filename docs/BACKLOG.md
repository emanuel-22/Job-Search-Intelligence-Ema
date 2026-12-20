# Backlog priorizado

> v0.2 (2026-12-19). Prioridad MoSCoW. Historias: *Como usuario quiero… para…*. Los criterios de aceptación (CA) son verificables por tests.

## MVP (Must)

### E0 — Fundaciones ✅
- [x] Estructura, documentación, ADRs, backend con config/logging/health, frontend, Docker Compose, lint/tests, CI.
- [x] Redefinición de alcance v0.2 (PRD, ADRs 0011–0015, catálogo de fuentes).

### E1 — Perfil profesional (Iteración 1) — ✅
- [x] US-1.1 Registrar mis **fuentes de perfil** (CVs, exportación de LinkedIn, sitio web, enlace de certificados, perfil de Platzi) sin que salgan de mi máquina.
- [x] US-1.2 Obtener un **borrador** de perfil estructurado a partir de esas fuentes, que pueda revisar y corregir.
- [~] US-1.3 Editar cada sección (experiencia, formación, certificaciones, skills, idiomas, preferencias). *Parcial: se edita el YAML y se reimporta (o `PUT /api/v1/profile`); la UI muestra el perfil y administra enlaces. Formularios por sección: pendiente.*
- [x] US-1.4 Que cada cambio cree una versión del perfil.
- [x] US-1.5 Registrar varios CV base con etiquetas de foco.
- [x] US-1.6 Configuración: proveedor `rules` por defecto, parámetros de búsqueda (`FIRST_SEARCH_DAYS=7`, `SEARCH_OVERLAP_MINUTES=60`), configuración de Anthropic conservada como opcional.

### E2 — Discovery: ingesta y calidad (Iteración 2) — ✅
- [x] US-2.1 Puerto `SourceAdapter` y adaptador de importación manual (texto, URL, archivo). *Texto pegado, página guardada (.html, con JSON-LD `JobPosting`) y archivo .json/.yaml con varias vacantes; la URL se guarda pero no se descarga (lectura de portales: R1).*
- [x] US-2.2 Normalizar empresa, puesto, ubicación y modalidad.
- [x] US-2.3 Detectar duplicados y enlaces equivalentes.
- [x] US-2.4 Clasificar fechas (publicación, actualización, republicación) y su confianza.
- [x] US-2.5 Detectar contenido que no es una vacante y registrar el motivo de descarte (reversible). *También detecta textos que indican búsqueda cerrada. El cierre por ausencia en 2 fotos (CA-QUAL-3) y la verificación de enlaces 404/410 se implementaron en la Iteración 3.*

### E3 — Discovery: búsqueda bajo demanda (Iteración 3) — ✅
- [x] US-3.1 Botón "Buscar nuevas oportunidades" que busca desde la última ejecución exitosa de cada fuente. *También `jsi search run`.*
- [x] US-3.2 Ver el progreso por fuente y el resultado de cada búsqueda. *Panel en /vacantes con sondeo cada 2 s e historial.*
- [x] US-3.3 Búsqueda por período personalizado. *Máximo 90 días; no mueve cursores.*
- [x] US-3.4 Adaptadores GetOnBoard, Greenhouse, Lever, Ashby, Himalayas, Remotive con lista de seguimiento configurable. *Página /fuentes: agregar por URL de empleos, habilitar, editar búsquedas, eliminar.*
- [x] US-3.5 Detectar vacantes cerradas y enlaces inválidos. *Cierre por ausencia en 2 fotos exitosas; verificación de hasta 30 enlaces Greenhouse/Lever por búsqueda con sus APIs oficiales.*
- [~] US-3.6 Armar la lista de seguimiento importando un subconjunto del registro de empleadores de career-ops (CC BY 4.0, con atribución) y startups de Startups Argentina con ATS detectado. *career-ops: `jsi sources import-registry` sobre un archivo descargado. Startups Argentina: por ahora sólo agregando la URL de empleos de cada startup; la detección automática del ATS a partir del sitio pasa a R1.*

### E4 — Job Matching (Iteración 4) — ✅
- [x] US-4.1 Filtros excluyentes según mis preferencias, con motivo. *Modalidad, ubicación (la mudanza convierte la exclusión en ajuste), salario por moneda sin tipo de cambio (`alternative_min_salaries`), empresas y palabras excluidas. Las excluidas quedan descartadas en forma reversible; si las restaurás, no se vuelven a descartar.*
- [x] US-4.2 Extracción de requisitos por reglas y diccionario de skills. *`config/skills.yaml`: 106 skills en familias y 8 familias de rol; secciones ES/EN, años, idiomas CEFR (inglés B2 implícito si la vacante está en inglés), formación.*
- [x] US-4.3 Score configurable y explicable, prioridad y recomendación. *`config/scoring.yaml`; detalle con desglose en /vacantes, badges y orden "Mayor compatibilidad". Reevaluación sólo si cambió la vacante, el perfil o la configuración.*
- [x] US-4.4 CV base recomendado. *Por `focus_tags` del CV frente al rol y las skills pedidas; desempata el idioma de la vacante.*
- [x] US-4.5 Ajustes de scoring por **alineación con mi objetivo profesional** y **señales de alerta** (red flags) configurables. *También resta cuando el rol es aquello de lo que el objetivo se aleja ("más que desarrollo").*
- [x] US-4.6 Proveedor asistido: exportar un paquete de evaluación para Claude/ChatGPT/Gemini e importar la respuesta validada. *Panel en /vacantes y `jsi matching export-pending` / `import`. Perfil redactado; citas y evidencias validadas (lo inventado pasa a "sin información"). El skill de Claude Code queda para R1.*

### E5 — Dashboard (Iteración 5) — ✅
- [x] US-5.1 Tabla con filtros (puesto, empresa, modalidad, prioridad, compatibilidad) y buscador. *Buscador por puesto o empresa; modalidad, prioridad (incluye "Sin evaluar"), compatibilidad mínima y fuente; orden por fecha o compatibilidad; paginación de 25. Filtra, ordena y pagina en la base (ADR-0019). El estado vive en la URL: sobrevive a recargas y se puede guardar como marcador.*
- [x] US-5.2 Detalle con todos los campos mínimos y desglose del score. *Empresa, puesto, fecha con su confianza y origen, ubicación, modalidad, tipo de empleo, salario, fuentes, enlace original, canal y enlace de postulación, correo publicado. El estado de candidatura llega con el tracker (Iteración 6).*
- [x] US-5.3 Pestañas "Fecha no verificada" y "Descartadas"; historial de búsquedas. *Pestañas WAI-ARIA navegables con flechas, Inicio y Fin. Página /busquedas con métricas por fuente y enlace a las vacantes que trajo cada búsqueda. Resumen arriba del listado: abiertas por prioridad y qué trajo la última búsqueda.*

### E6 — Application Tracker (Iteración 6) — ✅
- [x] US-6.1 Cambiar el estado de candidatura con historial y nota. *Máquina de estados con transiciones permitidas, notas sin cambio de estado y correcciones marcadas (ADR-0020). Fecha del hecho (puede ser anterior), CV usado y fecha de postulación. Panel en el detalle de cada vacante, filtro "Candidatura" en el listado y página /candidaturas con conteos por estado.*
- [x] US-6.2 Export CSV (respeta filtros) y reporte HTML de una búsqueda. *CSV con los filtros, pestaña y orden actuales, protegido contra fórmulas. Reporte HTML desde /busquedas: se ve en una pestaña nueva o se guarda en `data/private/reports/`.*

### E7 — Career Intelligence básico (Iteración 7) — ✅
- [x] US-7.1 Ver las skills más solicitadas y mis brechas recurrentes en las vacantes analizadas. *Página /inteligencia: habilidades más pedidas (cada vacante cuenta una vez) con la cobertura de tu perfil; brechas (no cumplís) y "a reforzar" (cumplís en parte) por separado (ADR-0021).*
- [x] US-7.2 Ver los roles con mayor compatibilidad y las modalidades predominantes. *Promedio, máximo y prioridad alta por rol (avisa cuando hay pocas vacantes) y por modalidad. Todo rotulado "sobre N vacantes analizadas" (CA-INTEL-1), sólo abiertas o todas.*

## Release 1 (Should) · Release 2 (Could)

Ver [`ROADMAP.md`](ROADMAP.md).

## Criterios de aceptación del MVP

| Id | Criterio |
|---|---|
| CA-SEARCH-1 | Primera búsqueda de una fuente: ventana `[inicio − 7 días, inicio)`. Siguientes: `[cursor − 60 min, inicio)`. |
| CA-SEARCH-2 | Si una fuente falla, su cursor no cambia y la siguiente búsqueda cubre su período completo; las demás fuentes avanzan. |
| CA-SEARCH-3 | Una búsqueda personalizada no modifica ningún cursor. |
| CA-SEARCH-4 | Con una búsqueda activa, iniciar otra devuelve `409` con el id de la activa. |
| CA-SEARCH-5 | Una búsqueda sin heartbeat reciente al reiniciar el backend queda `interrupted` y sus cursores sin cambios. |
| CA-SEARCH-6 | El progreso por fuente y los totales (nuevas, actualizadas, duplicadas, descartadas, fecha no verificada, errores, duración) se pueden consultar durante y después de la búsqueda. |
| CA-QUAL-1 | La misma vacante en dos fuentes, o con URLs equivalentes (tracking distinto), produce 1 `job_posting` y 2 `job_sighting`. |
| CA-QUAL-2 | Un cambio de `source_updated_at` o de contenido actualiza la vacante existente; no crea una nueva ni la cuenta como nueva. |
| CA-QUAL-3 | Una vacante ausente en 2 fotos exitosas consecutivas de su fuente queda `closed` con `closed_at`. |
| CA-QUAL-4 | Un texto que no es una vacante queda descartado con motivo `not_a_job`, y el descarte se puede revertir. |
| CA-DATE-1 | Una vacante sin fecha verificable no cuenta como nueva y aparece en "Fecha no verificada". |
| CA-MATCH-1 | Con `LLM_PROVIDER=rules`, misma vacante + misma versión de perfil → mismo score exacto. |
| CA-MATCH-2 | Una vacante presencial fuera de la zona permitida queda `excluded` con motivo explícito. |
| CA-PRIV-1 | Con `ALLOW_EXTERNAL_LLM=false` no se realiza ninguna llamada a un proveedor de IA externo (test). |
| CA-UI-1 | El dashboard permite iniciar una búsqueda, ver su progreso, filtrar, buscar, ver el detalle y cambiar el estado de candidatura; navegable por teclado. |
| CA-REP-1 | Export CSV con filtros aplicados; reporte HTML de una búsqueda en `data/private/reports/`. |
| CA-INTEL-1 | El ranking de skills demandadas y brechas se calcula sólo sobre vacantes analizadas y lo indica explícitamente. |
| CA-SEC-1 | Ningún test, fixture ni commit contiene datos personales reales; `.env` y `data/private/` en `.gitignore`. |

## Definición de Hecho (DoD)

- Código con tests (unitarios; integración si toca BD o HTTP, con respuestas grabadas, sin red) y CI verde.
- Lint y formato sin errores.
- Documentación actualizada (y ADR si hubo una decisión arquitectónica).
- Sin secretos ni datos personales en el diff.
