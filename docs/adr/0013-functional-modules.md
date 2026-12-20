# ADR-0013: Cuatro módulos funcionales sobre un núcleo de perfil

- **Estado**: Aceptada (complementa ADR-0001)
- **Fecha**: 2026-12-19

## Contexto

El producto se organiza alrededor de cuatro capacidades: descubrir, evaluar, seguir candidaturas e inteligencia de carrera. La organización técnica anterior (9 módulos) no reflejaba esa visión de producto.

## Decisión

El monolito modular (ADR-0001) se organiza en:

```
app/modules/
  profile/       # núcleo compartido: perfil, fuentes del perfil, preferencias, CV base
  discovery/     # Job Discovery: sources/, ingestion/, quality/, search/
  matching/      # Job Matching: hard_filters, extraction, scorer, cv_recommendation, ai/
  tracker/       # Application Tracker: estados, historial, exportaciones
  intelligence/  # Career Intelligence: demanda de skills, brechas, capacitación
```

Reglas de dependencia: `discovery` no depende de `matching`; `matching` lee vacantes y perfil; `tracker` e `intelligence` leen de los demás. La comunicación entre módulos se hace mediante servicios públicos de cada módulo, nunca accediendo a sus tablas desde otro módulo.

## Alternativas evaluadas

- **Mantener 9 módulos técnicos**: granularidad fina, pero dispersa la visión de producto.
- **Un módulo por fuente o por entidad**: demasiados límites para un único desarrollador.

## Consecuencias

+ El código refleja el lenguaje del producto (útil en entrevistas y para el backlog).
+ Límites claros si algún módulo crece.
- Algunos submódulos (p. ej. `discovery/ingestion`) serán grandes; se dividen internamente.
