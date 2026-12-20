# ADR-0012: IA de costo cero: motor determinista primero, proveedores opcionales

- **Estado**: Aceptada (reemplaza ADR-0004)
- **Fecha**: 2026-12-19

## Contexto

Restricción económica: el sistema debe funcionar sin servicios pagos. Se mantiene el interés en integrar LLMs (Claude como primera opción paga, Ollama como opción local) sin que sean obligatorios.

## Decisión

- El puerto `AIProvider` (antes `LLMProvider`) se conserva con operaciones de alto nivel (`extract_requirements`, `assess_requirements`) que reciben y devuelven modelos Pydantic.
- Proveedores, en orden de prioridad de implementación:
  1. **`rules` (default)**: motor **determinista** de producción (no un mock): detección de secciones, diccionario de skills con alias ES/EN, búsqueda difusa, expresiones para años de experiencia, idiomas y formación. Gratis, offline, reproducible.
  2. **`ollama` (opcional, R1)**: modelo local vía API HTTP de Ollama, como apoyo a la extracción. Sujeto a una prueba de recursos (CPU sin GPU utilizable, RAM y disco disponibles).
  3. **`anthropic` (opcional, R1)**: SDK oficial `anthropic`, structured outputs, modelo configurable (`ANTHROPIC_MODEL`). **Se conserva su configuración** (`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, límites de presupuesto) pero se implementa después del motor determinista.
  4. OpenAI, Gemini u otros: sólo el puerto; sin implementación.
- **Doble llave** para cualquier proveedor externo: `LLM_PROVIDER` distinto de `rules`/`ollama` **y** `ALLOW_EXTERNAL_LLM=true` (se conservan los nombres de variables de la Iteración 0; el valor `mock` pasa a llamarse `rules`). Presupuesto diario (llamadas/USD) obligatorio para proveedores pagos.
- Cualquier proveedor sólo **clasifica**; el puntaje lo calcula el scorer determinista (ADR-0003). Toda salida se valida antes de persistir.

## Alternativas evaluadas

- **Anthropic como proveedor principal (ADR-0004)**: mejor calidad de extracción, pero implica costo por token.
- **Eliminar la configuración de Anthropic**: simplifica, pero el usuario decidió conservarla para uso opcional.
- **Ollama obligatorio**: costo cero, pero exige recursos (disco ~2–5 GB por modelo) y es lento en CPU.

## Consecuencias

+ El MVP funciona completo sin costo ni red.
+ Mejoras de IA incrementales y medibles contra el motor de reglas (misma interfaz, comparables).
- El diccionario de skills requiere mantenimiento.
- La calidad del matching sin LLM depende de reglas: se mitiga con revisión manual y ajustes de `scoring.yaml`.
