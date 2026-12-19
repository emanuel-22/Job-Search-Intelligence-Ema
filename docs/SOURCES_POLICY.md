# Política de fuentes de información

> Decisión base: [ADR-0005](adr/0005-source-adapters-and-compliance.md).

## Reglas generales (aplican a todo adaptador)

1. **Sólo fuentes autorizadas**: APIs públicas documentadas, feeds oficiales, alertas que el usuario recibe, exportaciones oficiales de datos, importaciones manuales y sitios cuyo acceso automatizado esté permitido.
2. **Prohibido**: scraping de sitios que lo prohíben en sus términos, evadir login/CAPTCHA/rate limits, usar cookies o sesiones privadas del usuario, automatizar cuentas personales (p. ej. LinkedIn logueado).
3. Respetar `robots.txt`, límites de tasa y un `User-Agent` genérico e identificable (sin datos personales).
4. Cada adaptador documenta: origen, base legal/uso permitido, campos de fecha disponibles y su confiabilidad.
5. Firecrawl (u otro fetcher web) sólo sobre dominios de una **allowlist** configurable.
6. Ante la duda sobre los términos de una fuente → no se implementa hasta verificarlo.

## Catálogo

| Fuente | Mecanismo | Estado | Fecha disponible | Confianza esperada |
|---|---|---|---|---|
| Fixtures | Archivos JSON ficticios en el repo | MVP | Controlada | confirmed |
| Importación manual | Texto, URL o archivo cargado por el usuario | MVP | La que indique el usuario o el contenido | según dato |
| Greenhouse Job Board API | API pública por empresa (`boards-api.greenhouse.io`) | MVP | Campos de publicación/actualización (verificar en la Iteración 2) | confirmed / estimated |
| Lever Postings API | API pública por empresa | R1 | `createdAt` | confirmed |
| Ashby Job Board API | API pública por empresa | R1 | A verificar | — |
| Remotive | API pública de empleos remotos | R1 | `publication_date` | confirmed |
| Alertas de LinkedIn Jobs | Emails de alerta que recibe el usuario, exportados como `.eml` | R1 | Fecha del email (aprox.) | estimated |
| Perfil de LinkedIn | Export oficial "Obtener una copia de tus datos" | R1 | n/a | n/a |
| Publicaciones de reclutadores | Import manual de texto/enlace | MVP (manual) | La que indique el usuario | según dato |
| Firecrawl | Búsqueda/extracción en dominios en allowlist | R1 (opcional) | Del contenido | estimated / unknown |

## Clasificación de fechas

| `date_confidence` | Cuándo |
|---|---|
| `confirmed` | La fuente provee un timestamp explícito de publicación/republicación |
| `estimated` | Fecha derivada (texto relativo "hace 3 horas", fecha de email de alerta) |
| `unknown` | No hay forma de determinarla |

Sólo `confirmed` dentro de la ventana de 24 h entra al **reporte diario confirmado**. Las demás se muestran en la vista "fecha no confirmada".
