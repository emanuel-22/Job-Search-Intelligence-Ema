# PRD — Job Search Intelligence System Ema (JSIS)

> Estado: **v0.2** (redefinición de alcance aprobada el 2026-12-19) · Reemplaza a la v0.1.

## 1. Problema

Buscar trabajo eficazmente exige revisar muchas fuentes heterogéneas, evaluar cada vacante contra el propio perfil, recordar a qué se postuló y entender qué pide el mercado. Hecho a mano es lento, inconsistente y difícil de medir.

## 2. Objetivos

| # | Objetivo | Métrica de éxito |
|---|---|---|
| O1 | Descubrir y centralizar oportunidades nuevas bajo demanda, sin perder ninguna | Cada búsqueda cubre desde la última ejecución exitosa de cada fuente; 0 duplicados en la lista |
| O2 | Priorizar con una evaluación **explicable** de compatibilidad | Cada score tiene desglose por requisito y justificación |
| O3 | Mantener el control y registro de candidaturas | 100 % de postulaciones con estado e historial |
| O4 | Detectar brechas y tendencias en las vacantes analizadas | Ranking de skills demandadas y brechas recurrentes |
| O5 | Costo operativo **cero** | Ningún servicio pago requerido |
| O6 | Proyecto de portfolio defendible | Documentación, ADRs, tests y CI verdes |

### No-objetivos

- **No** postular, enviar CVs, mensajes ni correos automáticamente.
- **No** scraping no autorizado, evasión de controles de acceso/CAPTCHA/límites, ni automatización de sesiones privadas.
- **No** estimar probabilidad de contratación: el score es **compatibilidad estimada**.
- **No** requerir servicios pagos (LLM por tokens, scraping pago, bases de datos administradas, cloud).
- **No** tareas programadas por ahora (la arquitectura las permite a futuro).
- **No** multiusuario (single-user, local-first).

## 3. Usuario

Un único usuario: profesional de sistemas en búsqueda activa (perfil técnico y funcional) que quiere decidir rápido dónde postular y qué aprender.

## 4. Módulos y requerimientos funcionales

### 4.0 Núcleo: Perfil profesional

- RF-P1 Gestionar experiencia, formación, cursos y certificaciones, competencias técnicas y blandas, herramientas, idiomas, preferencias, rangos salariales y restricciones geográficas/de presencialidad.
- RF-P2 **Fuentes del perfil**, registradas como contexto y siempre locales:

  | Fuente | Mecanismo |
  |---|---|
  | CVs (PDF/DOCX) | Archivos en `data/private/profile/cv/` |
  | LinkedIn | Exportación oficial "Obtener una copia de tus datos" (ZIP con `Positions.csv`, `Skills.csv`, `Certifications.csv`, `Education.csv`…), nunca scraping |
  | Sitio web personal | URL propia; lectura de su contenido público |
  | Enlace de certificados | URL (p. ej. carpeta o perfil de credenciales) |
  | Publicaciones de certificados de Platzi | URL del perfil público o lista de certificados |

- RF-P3 Generar un **borrador** de perfil estructurado a partir de esas fuentes, siempre revisable y corregible manualmente. Nada se inventa: cada dato referencia su fuente.
  - MVP: el borrador inicial se arma de forma asistida (Claude Code lee los archivos locales y produce `data/private/profile/profile.yaml`), y la app lo importa.
  - R1: la app parsea CV y exportación de LinkedIn por sí misma.
- RF-P4 Versionar el perfil: cada evaluación referencia la versión usada.
- RF-P5 Gestionar varios **CV base** con etiquetas de foco.

### 4.1 Job Discovery

- RF-D1 Botón **"Buscar nuevas oportunidades"** que inicia una búsqueda sobre las fuentes habilitadas (todas o las seleccionadas).
- RF-D2 Búsqueda **incremental por fuente**: desde la última ejecución exitosa de cada fuente (con un solapamiento configurable) hasta el inicio de la búsqueda. Primera búsqueda: **7 días** (configurable).
- RF-D3 Búsqueda por **período personalizado**; no modifica el punto de partida de las búsquedas incrementales.
- RF-D4 Si una fuente falla, su período se vuelve a cubrir en la próxima búsqueda (sin pérdida). Reintentos acotados.
- RF-D5 Sin ejecuciones simultáneas: si hay una en curso, se informa y se muestra su progreso.
- RF-D6 Progreso visible por fuente (pendiente, en curso, completada, fallida) y resultados por búsqueda: encontradas, nuevas, actualizadas, duplicadas, descartadas, fecha no verificada, errores, duración.
- RF-D7 Fechas diferenciadas: publicación, actualización, republicación, descubrimiento, cierre y postulación (ADR-0015).
- RF-D8 Pestaña separada para oportunidades con **fecha no verificada**.
- RF-D9 Adaptadores extensibles por fuente (catálogo en `SOURCES_POLICY.md`); identificar el **enlace original de postulación** cuando sea posible.
- RF-D10 Importación manual de enlaces, textos y archivos.

### 4.2 Calidad de las oportunidades (parte de Job Discovery)

- RF-Q1 Detectar duplicados dentro de una fuente y entre fuentes; URLs duplicadas y enlaces equivalentes (canonicalización, IDs de ATS).
- RF-Q2 Normalizar empresas (alias), puestos (seniority, rol), ubicaciones y modalidades.
- RF-Q3 Identificar vacantes **cerradas** (ausentes en 2 fotos exitosas consecutivas o enlace 404/410), **enlaces inválidos** y **contenido que no es una vacante**.
- RF-Q4 Una publicación **actualizada** nunca se registra como vacante nueva.
- RF-Q5 Filtrar según perfil y preferencias.
- RF-Q6 Registrar el **motivo de descarte** de cada oportunidad; los descartes son reversibles.

### 4.3 Job Matching

- RF-M1 Score 0–100 (compatibilidad estimada), prioridad, requisitos cumplidos / parciales / no cumplidos / sin información, competencias transferibles, brechas, **CV base recomendado**, justificación y recomendación.
- RF-M2 Filtros excluyentes separados de preferencias ponderadas.
- RF-M3 Motor **determinista** por defecto (reglas, diccionario de skills); proveedores de IA opcionales (Ollama local, Claude) con la misma interfaz (ADR-0012).
- RF-M4 Puntaje explicable, configurable y reproducible (`SCORING.md`). Contenido externo tratado como dato no confiable.

### 4.4 Application Tracker

- RF-T1 Estados: Nueva · Sin postulación registrada · Postulada/Pendiente · En entrevista · Oferta recibida · Rechazada · Descartada · Vacante cerrada · Falta confirmar disponibilidad.
- RF-T2 Historial de cambios con fecha y nota; CV usado.
- RF-T3 Export CSV y reporte HTML de una búsqueda. Futuro: sincronización con Google Sheets.

### 4.5 Career Intelligence

- RF-C1 (MVP) Skills y tecnologías más solicitadas, brechas recurrentes, roles con mayor compatibilidad, modalidades predominantes.
- RF-C2 (R1/R2) Requisitos de experiencia, salarios publicados, tendencias por tipo de puesto, recomendaciones de capacitación.
- RF-C3 Siempre rotulado como **"en las vacantes analizadas"**, nunca como conclusión del mercado laboral general.

### 4.6 Dashboard

Resumen de la última búsqueda, botón de búsqueda con progreso, tabla con filtros (puesto, empresa, modalidad, prioridad, compatibilidad) y buscador, detalle, pestañas "Fecha no verificada" y "Descartadas", historial de búsquedas, candidaturas, estadísticas e inteligencia de carrera, configuración del perfil.

Campos mínimos por oportunidad: empresa, puesto, fecha de publicación, ubicación, modalidad, descripción, fuente, enlace original, canal de postulación, correo publicado, enlace de postulación externa, compatibilidad, prioridad, CV recomendado, estado de candidatura.

## 5. Requerimientos no funcionales

| Id | Requerimiento |
|---|---|
| RNF-1 Privacidad | Datos personales sólo en `data/private/` (gitignored) y en la base local; ningún envío a servicios externos sin `ALLOW_EXTERNAL_LLM=true`. |
| RNF-2 Costo cero | Ejecución local, software libre, APIs públicas gratuitas. Proveedores pagos sólo opcionales y con presupuesto. |
| RNF-3 Reproducibilidad | `docker compose up` levanta todo; dependencias con lockfile. |
| RNF-4 Calidad | Tests unitarios e integración, lint, CI. Tests sin red. |
| RNF-5 Observabilidad | Logging estructurado; métricas por búsqueda y por fuente. |
| RNF-6 Accesibilidad | Objetivo WCAG 2.2 AA. |
| RNF-7 Seguridad | Secretos sólo por variables de entorno; servicios en `127.0.0.1`. |
| RNF-8 Cumplimiento | Sólo fuentes autorizadas (`SOURCES_POLICY.md`), respetando términos, límites y atribución. |

## 6. Decisiones tomadas (2026-12-19)

| Id | Decisión |
|---|---|
| D1 | Una búsqueda personalizada **no** mueve los cursores de las fuentes. |
| D2 | Primera búsqueda: **7 días**. |
| D3 | Se empieza con la lista de seguimiento de ejemplo de `SOURCES_POLICY.md` §4. |
| D5 | Las fechas no verificadas van en una pestaña separada. |
| D6 | Cierre de una vacante: ausente en **2 fotos exitosas consecutivas** (o enlace 404/410). |
| D7 | Career Intelligence básico entra en el **MVP**. |
| IA | Motor determinista primero; se **conserva** la configuración de Anthropic como proveedor opcional. |
| IA asistida | Se aprovechan las suscripciones de Claude, ChatGPT y Gemini: proveedor asistido (copiar/pegar), Claude Code y nivel gratuito de Gemini (ADR-0017). |
| Fuentes | Firecrawl opcional en su plan gratuito (ADR-0016); Startups Argentina como fuente manual/MCP; registro de career-ops para la lista de seguimiento. |

## 7. Decisiones pendientes

- **D4** Mecanismo de alertas por email (R1): `.eml` manual, IMAP o Gmail API (ver `SOURCES_POLICY.md` §5).
- Normalización salarial (moneda, bruto/neto, período).
- Empresas definitivas a seguir.
- Prueba de recursos para Ollama (disco libre limitado).
