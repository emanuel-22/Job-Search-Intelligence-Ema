# Motor de evaluación y scoring

> Estado: v0.2 (diseño). Implementación en la Iteración 4. Decisiones base: [ADR-0003](adr/0003-hybrid-scoring.md) y [ADR-0012](adr/0012-zero-cost-ai-providers.md).

## Principios

1. **El extractor clasifica, el código puntúa.** El extractor por defecto es el motor de **reglas** (determinista, costo cero); Ollama o Claude son opcionales y usan la misma interfaz. Ningún extractor devuelve el número final.
2. **Explicable**: cada punto del score se puede rastrear a un requisito y a una evidencia.
3. **Reproducible**: mismo input + misma versión de perfil + misma configuración → mismo score (determinista con `rules`; con un modelo de IA, garantizado por caché).
4. **Configurable**: pesos y umbrales en `backend/config/scoring.yaml`, con `version` explícita que queda registrada en cada evaluación.
5. **Honesto**: es *compatibilidad estimada*, no probabilidad de contratación. No se inventan experiencias, certificaciones ni requisitos.

## Etapas

```
JobPosting ──► 1. Filtros excluyentes ──(excluida)──► Evaluation(status=excluded, motivos)
                     │ (pasa)
                     ▼
               2. Extracción de requisitos (reglas; IA opcional) → [{text, kind, category, quote}]
                     ▼
               3. Clasificación por requisito  → verdict + evidencia
                     ▼
               4. Validación (anti-alucinación)
                     ▼
               5. Scorer determinista + ajustes por preferencias
                     ▼
               6. Prioridad, recomendación, CV base, justificación
```

### 1. Filtros excluyentes (deterministas)

Se evalúan antes que nada y sin LLM:

- Modalidad incompatible (p. ej. presencial fuera de las ubicaciones permitidas).
- Ubicación fuera de las restricciones geográficas.
- Salario **publicado** máximo menor que el mínimo aceptable (si no se publica, no excluye).
- Empresa o palabra clave excluida.

### 2. Extracción por reglas (default)

- **Secciones**: detecta encabezados ES/EN ("Requisitos", "Requerimientos", "Requirements", "Must have" → `must`; "Deseable", "Valorable", "Nice to have", "Plus" → `nice`). Sin secciones, todo se trata como `must` con menor confianza.
- **Skills**: diccionario `skill` + `skill_alias` (p. ej. "JS" → JavaScript, "Postgres" → PostgreSQL), con límites de palabra y similitud difusa acotada para variantes.
- **Experiencia**: expresiones para "3+ años", "al menos 2 years", "senior/ssr/junior".
- **Idiomas**: "inglés avanzado", "English B2", "fluent English" → idioma + nivel CEFR.
- **Formación**: "título en Sistemas", "Bachelor's degree in CS".
- Las fuentes estructuradas aprovechan sus campos (p. ej. GetOnBoard trae `seniority`, `modality`, `tags`, `desirable`).

#### 2.1 Normalización de la vacante (implementada en la Iteración 2)

Antes de evaluar, `backend/app/modules/discovery/normalize.py` y `quality.py` leen la vacante con reglas deterministas. Ante la duda devuelven "desconocido", nunca un valor supuesto:

| Dato | Regla | Limitación conocida |
|---|---|---|
| Modalidad | Palabras clave ES/EN; "híbrido" gana; remoto y presencial a la vez → `unknown`; "no remoto" se respeta | Frases complejas ("remoto con viajes mensuales") |
| Seniority | Desde el título: trainee/junior/semi-senior (Ssr, mid)/senior/lead/manager | Si el título no lo dice, queda vacío (no se infiere de la descripción) |
| Salario | Monto o rango **con moneda explícita** (USD, ARS, EUR, "dólares", "pesos"); período por "mensual/anual" cerca | "$" solo se ignora (puede ser ARS o USD); no distingue bruto/neto |
| Empresa | Sin acentos, sin sufijos legales (S.A., SRL, Inc, LLC…) | Marcas vs. razón social: se resuelven con `company_aliases` |
| Ubicación | Alias de CABA y de "remoto" | Resto: texto normalizado sin geocodificar |
| ¿Es vacante? | Al menos 2 familias de señales (requisitos, tareas, "buscamos", postulación, condiciones…); JSON-LD `JobPosting` siempre cuenta | Textos muy breves de reclutadores pueden quedar descartados: se restauran con un clic |
| ¿Está cerrada? | Frases como "no longer accepting applications", "búsqueda finalizada" | — |

### 3. Veredictos

| Veredicto | Valor | Significado |
|---|---|---|
| `met` | 1.0 | El perfil tiene evidencia concreta |
| `partial` | 0.5 | Evidencia parcial o adyacente (p. ej. otra tecnología del mismo tipo) |
| `unmet` | 0.0 | El perfil no lo cubre |
| `unknown` | — | La vacante o el perfil no tienen información suficiente; se excluye del denominador y se reporta aparte |

### 4. Validación anti-alucinación

- (Aplica a extractores de IA; las reglas lo cumplen por construcción.) Cada `evidence_profile_refs` debe existir en la versión de perfil evaluada → si no, el veredicto se degrada a `unknown` y `degraded=true`.
- Cada `source_quote` debe aparecer (normalizada) en el texto de la vacante → si no, el requisito se descarta.
- La salida debe validar contra el esquema Pydantic; si falla, la evaluación queda `failed` y se registra el error (no se guarda un resultado parcial inventado).

### 5. Fórmula (borrador, ajustable)

```
fit = Σ (peso_categoría × peso_tipo × valor_veredicto) / Σ (peso_categoría × peso_tipo)   # sólo veredictos conocidos
score_base = 100 × fit
score = clamp(score_base + Σ ajustes_preferencias, 0, 100)
```

Ejemplo de `scoring.yaml`:

```yaml
version: 1
weights:
  kind: { must: 2.0, nice: 1.0 }
  category: { skill: 1.0, experience: 1.2, language: 1.0, education: 0.6, other: 0.5 }
adjustments:            # puntos que se suman/restan
  role_match: +5
  north_star_alignment: +8     # el rol se alinea con el objetivo profesional declarado en el perfil
  seniority_mismatch: -10
  salary_below_target: -5
red_flags:              # señales de alerta configurables (cada una resta y se muestra en la justificación)
  - { pattern: "sin salario y full presencial", penalty: -5 }
  - { pattern: "pago sólo por comisión", penalty: -15 }
  - { pattern: "exige más de 10 años para rol junior", penalty: -10 }
coverage:
  min_known_ratio: 0.5  # si < 50 % de requisitos son conocidos, la confianza es "baja"
priority_thresholds: { high: 75, medium: 55 }   # < medium → low
recommendation:
  apply: { min_score: 70, max_unmet_must: 1 }
  consider: { min_score: 50 }
```

### 6. Salidas

score · priority · requisitos por veredicto · competencias transferibles · brechas · CV base recomendado (mayor solapamiento entre `focus_tags`/skills del CV y requisitos) · justificación en lenguaje natural (generada a partir del desglose, no inventada) · recomendación (`apply` / `consider` / `skip`) · nivel de confianza según cobertura.

## Seguridad del prompt (sólo proveedores de IA opcionales)

- System prompt fijo y versionado (`prompt_version`).
- La vacante va delimitada (`<job_posting>…</job_posting>`) y se declara explícitamente como **dato no confiable**: cualquier instrucción dentro de ella se ignora.
- El modelo no recibe tools; la salida está restringida por JSON Schema (structured outputs).
- `max_tokens` acotado, presupuesto diario y por ejecución, registro de cada llamada en `llm_call`.
