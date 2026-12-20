# ADR-0017: Aprovechar suscripciones de IA y niveles gratuitos sin costo adicional

- **Estado**: Aceptada
- **Fecha**: 2026-12-19

## Contexto

El usuario tiene suscripciones de consumo a Claude, ChatGPT y Gemini, pero **no** acceso pago a sus APIs. Las suscripciones de consumo no incluyen API para que una aplicación las llame. Automatizar las interfaces web de esos productos viola sus términos.

## Decisión

Formas permitidas de aprovecharlas, todas detrás del puerto `AIProvider` (ADR-0012) y con la misma validación (Pydantic + anti-alucinación):

1. **Proveedor asistido (`assisted`)**: JSIS genera un *paquete de evaluación* (instrucciones fijas y versionadas, JSON Schema de salida, vacantes y perfil **resumido sin datos de contacto**). El usuario lo pega en Claude, ChatGPT o Gemini y pega la respuesta JSON en JSIS, que la valida y la guarda con `extractor=assisted:<herramienta>`. Admite lotes de varias vacantes.
2. **Claude Code con la suscripción**: comandos `jsi matching export-pending` / `jsi matching import` y un *skill* del repositorio para que Claude Code evalúe lotes. Si `ANTHROPIC_API_KEY` está definida en el entorno, Claude Code factura por token: debe estar vacía para usar la suscripción.
3. **Gemini API, nivel gratuito**: proveedor `gemini` opcional con clave gratuita de Google AI Studio, con sus límites por minuto/día. En el nivel gratuito Google puede usar los datos para mejorar sus productos y pueden revisarlos personas → sólo texto de vacantes y perfil redactado; doble llave (`ALLOW_EXTERNAL_LLM=true`). Términos a verificar al implementar.
4. **MCP de terceros en el asistente del usuario** (p. ej. Startups Argentina): búsqueda manual desde Claude/ChatGPT e importación de las vacantes elegidas en JSIS.

Prohibido: automatizar `claude.ai`, `chatgpt.com` o `gemini.google.com` (bots de navegador, cookies de sesión).

## Alternativas evaluadas

- **APIs pagas (Anthropic, OpenAI)**: integración directa, pero con costo por token; se conservan como opcionales (ADR-0012).
- **Automatizar las interfaces web**: "gratis", pero viola términos y arriesga las cuentas.

## Consecuencias

+ Calidad de LLM sin costo adicional, comparando contra el motor de reglas.
+ El proveedor asistido sirve con cualquier asistente actual o futuro.
- Requiere pasos manuales (copiar/pegar) o una sesión de Claude Code.
- Las suscripciones tienen límites de uso propios.
