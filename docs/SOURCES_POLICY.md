# Política y catálogo de fuentes

> Decisión base: [ADR-0014](adr/0014-zero-cost-sources.md). Todas las fuentes listadas tienen **costo USD 0**.
> Endpoints y campos marcados ✔ fueron **probados en vivo el 2026-12-19**; los marcados ⚠ deben verificarse antes de implementar su adaptador.

## 1. Reglas generales

1. Sólo mecanismos autorizados: APIs públicas documentadas, feeds RSS oficiales, datos estructurados (`JobPosting` JSON-LD) de páginas que el usuario aporta, alertas por email que el usuario recibe, exportaciones oficiales de datos e importación manual.
2. Prohibido: scraping contra los términos de uso, evadir login/CAPTCHA/límites de tasa, usar cookies o sesiones privadas, automatizar cuentas personales.
3. Respetar `robots.txt`, límites de tasa y obligaciones de atribución; `User-Agent` genérico sin datos personales.
4. Uso personal: no se redistribuyen vacantes a terceros. Se conserva siempre el enlace a la publicación original.
5. Ante la duda sobre los términos de una fuente, no se implementa hasta verificarlos.

## 2. Tipos de fuente

| Tipo | Cómo funciona | Ventana de búsqueda (ADR-0011) | Detección de cierre |
|---|---|---|---|
| `snapshot` | La API devuelve **todas** las vacantes abiertas de una empresa | Se descarga la foto completa y se filtra por fecha | Ausente en 2 fotos exitosas consecutivas |
| `search` | Búsqueda por palabras clave/filtros, paginada por fecha | Se pagina hasta pasar el inicio de la ventana | Verificación del enlace (404/410) |
| `feed` | RSS/JSON con las últimas publicaciones | Se filtra por fecha | Verificación del enlace |
| `import` | El usuario aporta texto, URL, archivo o email | No aplica (se procesa lo importado) | Verificación del enlace |

## 3. De dónde sale cada búsqueda — catálogo

### 3.1 ATS (portales oficiales de empresas) — tipo `snapshot`, por empresa

| Fuente | Endpoint público (sin clave) | Fecha de publicación | Actualización | Enlace de postulación | Estado | Cuándo |
|---|---|---|---|---|---|---|
| **Greenhouse** | `boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true` | `first_published` ✔ | `updated_at` ✔ | `absolute_url` ✔ | ✔ probado | **MVP** |
| **Lever** | `api.lever.co/v0/postings/{company}?mode=json` | `createdAt` ✔ | — | `hostedUrl`, `applyUrl` ✔ | ✔ probado | **MVP** |
| **Ashby** | `api.ashbyhq.com/posting-api/job-board/{board}` | `publishedAt` ✔ | — | `jobUrl`, `applyUrl` ✔ | ✔ probado | **MVP** |
| **Teamtailor** | `{empresa}.teamtailor.com/jobs.rss` (la API oficial exige clave de la empresa) | `pubDate` ⚠ | — | `link` ⚠ | ⚠ documentado sólo por terceros | R1 |
| **Workable** | `apply.workable.com/api/v1/widget/accounts/{cuenta}` | ⚠ | ⚠ | ⚠ | ⚠ endpoint no documentado oficialmente | R1 |
| **Recruitee** | `{empresa}.recruitee.com/api/offers` | ⚠ | ⚠ | ⚠ | ⚠ | R1 |
| **SmartRecruiters** | `api.smartrecruiters.com/v1/companies/{empresa}/postings` | ⚠ | ⚠ | ⚠ | ⚠ | R1 |
| **Personio** | `{empresa}.jobs.personio.de/xml` | ⚠ | ⚠ | ⚠ | ⚠ | R1 |
| **HiringRoom** | Portal por empresa (`{empresa}.hiringroom.com`), muy usado en Argentina/LatAm | ⚠ | ⚠ | ⚠ | ⚠ sin API pública conocida; **revisar términos antes** | R1 (evaluar) |
| **Otros portales de empresas** | JSON-LD `JobPosting` de una URL que el usuario aporta; si no lo tiene, Firecrawl (opcional, ADR-0016) sobre dominios permitidos | `datePosted` | — | `url` | ⚠ no todos lo publican | R1 |

Limitación común: hay que saber **qué empresas seguir** (lista configurable, ver §4).

### 3.2 Bolsas y agregadores con API pública

| Fuente | Endpoint | Tipo | Fecha | Enlace | Condiciones de uso | Relevancia | Cuándo |
|---|---|---|---|---|---|---|---|
| **GetOnBoard** | `getonbrd.com/api/v0/search/jobs?query=…` (pública, gratuita, sin clave) | `search` | `published_at` ✔ | URL de la vacante (a menudo se postula en GetOnBoard) | Términos §7.1: pueden limitar o bloquear el acceso | **Alta**: LatAm, tech, trae modalidad, seniority y salario ✔ | **MVP** |
| **Himalayas** | `himalayas.app/jobs/api/search?q=…&sort=recent&country=AR` o `&worldwide=true` (20 por página; el feed general tiene más de 120.000 avisos, por eso se usa la búsqueda) | `search` | `pubDate` ✔ | `applicationLink` ✔ (usarlo sin modificar) | Atribución; términos de API | Media-alta: remoto con restricción por ubicación/zona horaria | **MVP** |
| **Remotive** | `remotive.com/api/remote-jobs` | `feed` | `publication_date` ✔ | `url` ✔ | Atribución + enlace a Remotive; **≤ 4 consultas/día**; vacantes con **24 h de demora** ✔ | Media: remoto | **MVP** |
| **Jobicy** | `jobicy.com/api/v2/remote-jobs` | `feed` | ⚠ | ⚠ | Atribución; ~1 consulta/hora ⚠ | Media: remoto | R1 |
| **Remote OK** | `remoteok.com/api` | `feed` | ⚠ | ⚠ | Atribución y enlace al original ⚠ | Media: remoto | R1 |
| **We Work Remotely** | `weworkremotely.com/remote-jobs.rss` ✔ | `feed` | `pubDate` | `link` | ⚠ verificar términos | Media: remoto | R1 |
| **Hacker News "Who is hiring?"** | API de Algolia `hn.algolia.com/api/v1/…` ✔ | `feed` mensual | Fecha del comentario | Texto libre | Contenido de usuarios (texto no estructurado) | Baja-media | R2 |
| **Arbeitnow** | `arbeitnow.com/api/job-board-api` ✔ | `feed` | ⚠ | ⚠ | ⚠ | Baja: mayormente Alemania | Descartada por ahora |

### 3.3 Fuentes sin API pública — sólo alertas por email e importación manual

| Fuente | Mecanismo autorizado | Fecha | Enlace original | Limitaciones | Cuándo |
|---|---|---|---|---|---|
| **LinkedIn Jobs** | Alertas por email que recibe el usuario; importación manual de enlaces y texto. La API de LinkedIn es sólo para socios ATS; el scraping está prohibido | Fecha del email → `estimated` | URL de LinkedIn; enlace externo sólo si figura en el texto. "Solicitud sencilla" no tiene enlace externo | Sin API | Manual: **MVP** · Alertas: R1 |
| **Publicaciones de reclutadores** (posts de LinkedIn u otras redes) | Pegar texto + enlace manualmente | La que indique el usuario | Email o enlace del texto | Manual | **MVP** |
| **Startups Argentina** (383 startups, 415 vacantes al 2026-12-19) | Sin API abierta. Su **MCP** requiere cuenta y está pensado para usarse desde Claude/ChatGPT: el usuario busca ahí e importa en JSIS las vacantes elegidas. Sus términos no mencionan acceso automatizado → no se automatiza salvo permiso expreso (se puede solicitar) | Antigüedad del aviso → `estimated` | URL del aviso; sitio web de la empresa | Su herramienta de CV (Radar) procesa datos con OpenAI | Manual/MCP: **MVP** · Automático: sólo con permiso |
| **Bumeran / ZonaJobs** | Alertas por email; importación manual | `estimated` | URL del aviso | Sin API pública; términos sobre acceso automatizado no verificados → no se automatiza | Manual: **MVP** · Alertas: R1 |
| **Computrabajo** | Alertas por email; importación manual | `estimated` | URL del aviso | Sin API; el aviso legal restringe el uso de datos de terceros | Manual: **MVP** · Alertas: R1 |
| **Indeed** | Alertas por email; importación manual | `estimated` | URL del aviso | Sin API pública para búsqueda | R1 |

### 3.4 Descartadas

| Fuente | Motivo |
|---|---|
| APIs comerciales de empleo / scrapers en la nube | Pagas |
| Scraping de LinkedIn, Bumeran, Computrabajo, Indeed | Viola términos de uso y arriesga las cuentas del usuario |

## 4. Lista de seguimiento (empresas a seguir en ATS)

Fuentes para armarla (Iteración 3):

| Origen | Qué aporta | Condiciones |
|---|---|---|
| **Registro de empleadores de career-ops** (`employers/boards/<ats>/*.ndjson`) | Más de 50.000 empresas con su ATS y *board token* (`ats`, `board`, `careers_url`, `name`, `website`, `countries`) | Licencia **CC BY 4.0**: citar la fuente (crédito a career-ops y su autor) en `docs/` y en la UI de configuración. Se importa un subconjunto filtrado y se versiona el origen |
| **Directorio de Startups Argentina** | Startups argentinas con su sitio web | Carga asistida: a partir del sitio de cada startup se detecta su ATS (Greenhouse, Lever, Ashby…) y se lee su API oficial |
| Configuración manual | Empresas que elijas | — |

Nota: career-ops aplica una política de acceso más permisiva que JSIS (no trata `robots.txt` como barrera y lee portales como Computrabajo). JSIS sólo reutiliza su **registro de empresas→ATS**, no sus lectores de páginas.

### 4.1 Ejemplo inicial verificado

Ejemplo inicial para probar los adaptadores; el usuario la reemplaza por las empresas que le interesen. Verificado el 2026-12-19 (cantidad de vacantes abiertas en ese momento):

| ATS | Board | Vacantes |
|---|---|---|
| Greenhouse | `gitlab` | 228 |
| Greenhouse | `wildlifestudios` | 9 |
| Greenhouse | `nubank` | 0 (board existe) |
| Lever | `kavak` | 2 |
| Lever | `dlocal` | 0 (board existe) |
| Ashby | `ramp` | 183 |
| Ashby | `supabase` | 83 |
| Ashby | `linear` | 32 |
| Ashby | `posthog` | 6 |
| Ashby | `deel`, `vercel` | 0 (board existe) |

No usan Greenhouse/Lever con esos nombres (404): Mercado Libre, Globant, Ualá, Tiendanube, Bitso, Rappi, Satellogic, Toptal. Para empresas así se usará la importación manual o el JSON-LD de su portal (R1).

Búsquedas de ejemplo (implementadas con `jsi sources seed-examples` o el botón de /fuentes, a partir de los roles objetivo del perfil):
- GetOnBoard: `analista funcional`, `business analyst`, `product owner`, `scrum master`, `project manager`, `qa analyst` (hasta 3 páginas de 100 por búsqueda; se corta al llegar a avisos anteriores a la ventana).
- Himalayas: `business analyst`, `product owner`, `scrum master`, `project manager`, en Argentina y en todo el mundo (hasta 2 páginas).
- Remotive: listado general, como máximo cada 6 h, con 48 h extra de ventana.

### 4.2 Supuestos a verificar

- **Salarios de GetOnBoard:** la documentación de la API no se pudo leer (se carga con JavaScript). Se asume USD bruto mensual, como muestra el sitio. Confirmarlo antes de usar el salario en filtros excluyentes (Iteración 4).

### 4.3 Comportamiento del cliente HTTP

User-Agent genérico sin datos personales (`JSIS/0.1 (personal single-user job search; public APIs only)`), pausa de 0,5 s entre llamadas, hasta 2 reintentos con espera exponencial ante 429/5xx/timeouts (respeta `Retry-After`, máximo 60 s). 404/410 → la fuente falla con "no existe" y su cursor no avanza. Una búsqueda completa con las fuentes de ejemplo hace unas 30 llamadas.

## 5. Alertas por email (R1)

El sistema **nunca** entra al correo por su cuenta ni lo hace Claude. Opciones, en orden de simplicidad, todas con credenciales que quedan sólo en la máquina del usuario:

| Opción | Cómo funciona | Pros | Contras |
|---|---|---|---|
| **A. Importar `.eml`** (propuesta para empezar) | El usuario descarga los emails de alerta ("Descargar mensaje" en Gmail) y los arrastra al dashboard | Cero credenciales, control total | Manual |
| **B. IMAP de sólo lectura** | La app lee **sólo una etiqueta** (p. ej. `JSIS/Alertas`) usando una contraseña de aplicación de Google guardada en `.env` | Automático, simple | Requiere verificación en 2 pasos y contraseña de aplicación; da acceso amplio al buzón |
| **C. Gmail API (OAuth)** | Proyecto gratuito en Google Cloud, cliente OAuth "Escritorio", scope `gmail.readonly`; la app busca `label:JSIS/Alertas` con `messages.list`/`messages.get` | Permisos acotados y revocables, API oficial | Configuración inicial más larga; en modo "Testing" el token vence cada **7 días** (re-autorizar semanalmente) |

En los tres casos, un filtro de Gmail etiqueta automáticamente los emails de alertas (remitentes de LinkedIn, Bumeran, Computrabajo, Indeed) y el adaptador extrae título, empresa, ubicación y enlace de cada aviso. La fecha queda como `estimated` (fecha del email).

## 6. Clasificación de fechas

| `date_confidence` | Cuándo |
|---|---|
| `confirmed` | La fuente provee un timestamp explícito (✔ Greenhouse, Lever, Ashby, GetOnBoard, Himalayas, Remotive) |
| `estimated` | Fecha derivada: texto relativo ("hace 3 horas"), fecha del email de alerta |
| `unknown` | No hay forma de determinarla |

Sólo `confirmed` cuenta como **nueva** en una búsqueda; el resto va a la pestaña **"Fecha no verificada"** (ADR-0015).
