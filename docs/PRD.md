# PRD — Job Search Intelligence System (JSIS)

> Estado: **v0.1 (Iteración 0)** · Responsable: titular del repositorio · Última revisión: 2026-12-19

## 1. Problema

Buscar trabajo de forma eficaz exige revisar a diario muchas fuentes heterogéneas, evaluar cada vacante contra el propio perfil, recordar a qué se postuló y aprender qué pide el mercado. Hecho a mano es lento, inconsistente y difícil de medir.

## 2. Objetivos

| # | Objetivo | Métrica de éxito |
|---|---|---|
| O1 | Centralizar las vacantes relevantes publicadas en las últimas 24 h | 1 reporte diario confirmado, sin duplicados |
| O2 | Priorizar con una evaluación **explicable** de compatibilidad | Cada score tiene desglose por requisito y justificación |
| O3 | Mantener el control y registro de candidaturas | 100 % de postulaciones con estado e historial |
| O4 | Detectar brechas y tendencias en las vacantes analizadas | Ranking de skills demandadas y faltantes (R1) |
| O5 | Ser un proyecto de portfolio defendible | Documentación, ADRs, tests y CI verdes |

### No-objetivos

- **No** postular, enviar CVs, mensajes ni correos automáticamente.
- **No** hacer scraping no autorizado, evadir controles de acceso ni automatizar sesiones privadas (p. ej. LinkedIn logueado).
- **No** estimar probabilidad de contratación: el score es **compatibilidad estimada**.
- **No** es un producto multiusuario (single-user, local-first).

## 3. Usuario

Un único usuario: profesional de sistemas en búsqueda activa, con perfil técnico y funcional, que quiere decidir rápido dónde postular y qué aprender.

## 4. Requerimientos funcionales

### RF-1 Perfil profesional
- RF-1.1 Gestionar experiencia, formación, cursos/certificaciones, competencias técnicas y blandas, herramientas, idiomas, preferencias, rangos salariales, restricciones geográficas y de presencialidad.
- RF-1.2 Versionar el perfil: cada evaluación referencia la versión usada.
- RF-1.3 Importar CVs (PDF/DOCX), export oficial de LinkedIn y sitio personal como **borrador** que el usuario revisa y corrige (R1).
- RF-1.4 Gestionar varios **CV base** (p. ej. "Backend", "Analista funcional", "IA aplicada").

### RF-2 Descubrimiento
- RF-2.1 Arquitectura de adaptadores por fuente (ver `SOURCES_POLICY.md`).
- RF-2.2 Etapas separadas: adquisición → extracción → normalización → almacenamiento → evaluación.
- RF-2.3 Importación manual de enlaces, texto y archivos.
- RF-2.4 Deduplicación entre fuentes y ejecuciones.

### RF-3 Ejecución diaria
- RF-3.1 Ejecución configurable, por defecto 07:30 `America/Argentina/Buenos_Aires`.
- RF-3.2 Sólo vacantes publicadas (o republicadas) en las 24 h previas al inicio de la ejecución.
- RF-3.3 Distinguir fecha de publicación, republicación, descubrimiento y postulación. Todo en UTC.
- RF-3.4 Si la fecha no es verificable → `fecha no confirmada`, fuera del reporte confirmado.
- RF-3.5 Registrar errores, resultados, duración, consumo de APIs y estado; reintentos controlados; sin ejecuciones simultáneas.

### RF-4 Evaluación
- RF-4.1 Score 0–100, prioridad, requisitos cumplidos / parciales / no cumplidos / sin información, competencias transferibles, brechas, CV base recomendado, justificación y recomendación.
- RF-4.2 Filtros excluyentes separados de preferencias ponderadas.
- RF-4.3 Salidas del LLM estructuradas y validadas antes de almacenar; contenido externo tratado como dato no confiable.
- RF-4.4 Puntaje explicable, configurable y reproducible (ver `SCORING.md`).

### RF-5 Dashboard
Resumen 24 h, tabla con filtros (puesto, empresa, modalidad, prioridad, compatibilidad) y buscador, detalle, historial de ejecuciones, gestión de postulaciones, estadísticas, análisis de habilidades, configuración del perfil. Export CSV y reporte HTML diario.

Campos mínimos por oportunidad: empresa, puesto, fecha de publicación, ubicación, modalidad, descripción, fuente, enlace original, canal de postulación, correo publicado, enlace de postulación externa, compatibilidad, prioridad, CV recomendado, estado de candidatura.

### RF-6 Inteligencia de mercado (R1/R2)
Skills más solicitadas, brechas recurrentes, tendencias por puesto, roles con mayor compatibilidad, requisitos de experiencia, modalidades, salarios publicados, oportunidades de capacitación. Siempre rotulado como **"en las vacantes analizadas"**, nunca como conclusión del mercado general.

### RF-7 Candidaturas
Estados: Nueva · Sin postulación registrada · Postulada/Pendiente · En entrevista · Oferta recibida · Rechazada · Descartada · Vacante cerrada · Falta confirmar disponibilidad. Historial de cambios. Futura sincronización con Google Sheets.

## 5. Requerimientos no funcionales

| Id | Requerimiento |
|---|---|
| RNF-1 Privacidad | Datos personales fuera de Git; ningún envío externo sin configuración explícita (`ALLOW_EXTERNAL_LLM`). |
| RNF-2 Costo | Funciona 100 % offline con datos de prueba y LLM mock. Límites diarios de llamadas/USD. |
| RNF-3 Reproducibilidad | `docker compose up` levanta todo; dependencias con lockfile. |
| RNF-4 Calidad | Tests unitarios e integración, lint, CI. |
| RNF-5 Observabilidad | Logging estructurado JSON; métricas por ejecución. |
| RNF-6 Accesibilidad | WCAG 2.2 AA como objetivo: navegación por teclado, contraste, semántica. |
| RNF-7 Seguridad | Secretos sólo por variables de entorno; servicios expuestos en `127.0.0.1`. |

## 6. Criterios de aceptación del MVP

Ver `BACKLOG.md` (sección "Criterios de aceptación"). Resumen: CA-INGEST-1, CA-DATE-1/2, CA-RUN-1/2, CA-EVAL-1..4, CA-PRIV-1, CA-UI-1, CA-REP-1, CA-SEC-1.

## 7. Supuestos y decisiones pendientes

- Single-user sin autenticación (ADR-0007).
- Pendiente: empresas iniciales a seguir en portales ATS; pesos por defecto del scoring; normalización salarial (moneda, bruto/neto, período); despliegue futuro.
