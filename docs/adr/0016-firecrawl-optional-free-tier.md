# ADR-0016: Firecrawl como adaptador opcional en su plan gratuito

- **Estado**: Aceptada (modifica ADR-0014)
- **Fecha**: 2026-12-19

## Contexto

El ADR-0014 excluyó Firecrawl por ser pago. Verificado el 2026-12-19: tiene un plan **gratuito de 1.000 créditos por mes** (renovables, sin tarjeta; 1 crédito por página). Es útil para portales de empleo de empresas sin API ni JSON-LD y para convertir PDF/DOCX a texto.

## Decisión

- Adaptador `firecrawl` **opcional** (Release 1), deshabilitado por defecto; requiere `FIRECRAWL_API_KEY` en `.env`.
- Sólo sobre una **lista de dominios permitidos** configurable. Firecrawl **no** amplía lo permitido: LinkedIn, Bumeran, Computrabajo, Indeed y cualquier sitio cuyos términos prohíban el acceso automatizado siguen excluidos.
- Contador de créditos por mes con tope configurable (default 900 de 1.000); al alcanzarlo, el adaptador se omite con estado `skipped` (no falla la búsqueda).
- Sólo se envían URLs de vacantes públicas; nunca datos del perfil.
- No se autohospeda por ahora (AGPL, requiere Redis + PostgreSQL + navegador; disco local limitado).

## Alternativas evaluadas

- **Mantenerlo excluido**: más simple, pero se pierden portales sin API.
- **Autohospedarlo**: sin límite de créditos, pero pesado para el equipo local.
- **Escribir un lector HTML propio**: costo cero, pero frágil y costoso de mantener por sitio.

## Consecuencias

+ Cubre portales sin API con costo cero dentro del límite mensual.
- Dependencia de un servicio externo y de su plan gratuito, que puede cambiar.
