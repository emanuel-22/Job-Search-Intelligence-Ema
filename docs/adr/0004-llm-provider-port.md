# ADR-0004: Puerto LLMProvider con mock por defecto

- **Estado**: Reemplazada por [ADR-0012](0012-zero-cost-ai-providers.md)
- **Fecha**: 2026-12-19

## Contexto

El sistema debe funcionar sin APIs pagas y sin enviar datos personales fuera sin consentimiento, pero también debe poder usar un LLM real (Anthropic como primer proveedor).

## Decisión

Definir un puerto `LLMProvider` (`Protocol`) con operaciones de alto nivel (p. ej. `extract_requirements`, `assess_requirements`) que reciben y devuelven modelos Pydantic. Implementaciones: `MockLLMProvider` (determinista, offline, default) y `AnthropicProvider` (SDK oficial `anthropic`, structured outputs, modelo configurable, default `claude-opus-5-5`). Activar un proveedor externo exige `LLM_PROVIDER=anthropic` **y** `ALLOW_EXTERNAL_LLM=true`. Toda salida se valida con Pydantic antes de persistir; cada llamada se registra en `llm_call` con tokens y costo estimado.

## Alternativas evaluadas

- **LangChain / frameworks de agentes**: abstracciones amplias que no se necesitan; ocultan lo que se quiere aprender.
- **Shim compatible OpenAI**: menor fidelidad a las capacidades de cada proveedor.

## Consecuencias

+ Tests y desarrollo 100 % offline.
+ Agregar otro proveedor = una clase nueva.
- Hay que mantener el mock razonablemente representativo.
