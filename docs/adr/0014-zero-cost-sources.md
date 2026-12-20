# ADR-0014: Catálogo de fuentes de costo cero y política de acceso

- **Estado**: Aceptada (reemplaza ADR-0005; modificada por [ADR-0016](0016-firecrawl-optional-free-tier.md))
- **Fecha**: 2026-12-19

## Contexto

Se amplía el conjunto de fuentes (LinkedIn, reclutadores, portales de empresas, Greenhouse, Lever, Ashby, Teamtailor, GetOnBoard, Bumeran, Computrabajo, agregadores remotos, importación manual) con la restricción de no usar servicios pagos ni evadir controles de acceso.

## Decisión

- Se mantiene el puerto `SourceAdapter` (sólo **adquiere** datos crudos) y la separación de etapas.
- Cada adaptador declara: tipo (`snapshot` / `search` / `feed` / `import`), mecanismo autorizado, campos de fecha y su confianza, enlace de postulación, límites de tasa y obligaciones de atribución. El catálogo vive en `docs/SOURCES_POLICY.md`.
- Mecanismos admitidos: APIs públicas gratuitas documentadas, feeds RSS oficiales, datos estructurados `JobPosting` (JSON-LD) de páginas que el usuario aporta, **alertas por email que el usuario recibe** (importación de `.eml`; IMAP o Gmail API como opciones posteriores, siempre con credenciales locales del usuario), exportaciones oficiales de datos e importación manual.
- **Firecrawl queda fuera del alcance** (servicio pago).
- Fuentes sin API pública (LinkedIn, Bumeran, Computrabajo, Indeed) **sólo** mediante alertas por email e importación manual. Nunca scraping, sesiones privadas ni evasión de CAPTCHA o límites.
- Se respetan los términos de cada API: atribución y enlace al original (Remotive, Himalayas, Remote OK, Jobicy), frecuencia máxima (Remotive ≤ 4 consultas/día) y no redistribución (uso personal).

## Alternativas evaluadas

- **Scraping de portales sin API**: mayor cobertura, viola términos y arriesga bloqueos.
- **Agregadores pagos** (APIs comerciales de empleo, scrapers en la nube): cobertura amplia, contradice el costo cero.

## Consecuencias

+ Cobertura amplia sin costo: ATS por empresa + agregadores + búsquedas regionales (GetOnBoard).
- Las fuentes más usadas en Argentina dependen de alertas por email: más esfuerzo manual.
- Hay que mantener una lista de empresas a seguir (los ATS son por empresa).
