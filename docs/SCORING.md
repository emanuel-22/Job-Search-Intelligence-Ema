# Motor de evaluación y scoring

> Estado: v1.0, implementado en la Iteración 4. Decisiones base: [ADR-0003](adr/0003-hybrid-scoring.md), [ADR-0012](adr/0012-zero-cost-ai-providers.md), [ADR-0017](adr/0017-ai-subscriptions-and-free-tiers.md) y [ADR-0018](adr/0018-matching-config-files-and-current-evaluation.md).
> Código: `backend/app/modules/matching/` · Configuración: `backend/config/scoring.yaml` y `backend/config/skills.yaml`.

## Principios

1. **El extractor clasifica, el código puntúa.** El extractor por defecto es el motor de **reglas** (determinista, costo cero). El proveedor **asistido** (Claude/ChatGPT/Gemini usados a mano por la persona) entrega veredictos que se validan; ningún extractor devuelve el número final.
2. **Explicable**: cada punto del score se rastrea a un requisito, a una evidencia del perfil o a un ajuste con nombre.
3. **Reproducible** (CA-MATCH-1): misma vacante + misma versión de perfil + misma configuración → mismo score. Cada evaluación guarda esas versiones; si ninguna cambió, no se recalcula.
4. **Configurable**: pesos, ajustes, umbrales y diccionario en YAML con `version` explícita.
5. **Honesto**: es *compatibilidad estimada*, no probabilidad de contratación. Ante la duda, `unknown`: no se inventan experiencias, certificaciones ni requisitos.

## Etapas

```
JobPosting ──► 1. Filtros excluyentes ──(excluida)──► Evaluation(status=excluded, motivos)
                     │                                 + descarte reversible filter_*
                     ▼ (pasa)
               2. Extracción de requisitos (reglas o asistente)
                     ▼
               3. Veredicto por requisito + evidencia del perfil
                     ▼
               4. Validación anti-alucinación (sólo asistente)
                     ▼
               5. Score base + ajustes con nombre
                     ▼
               6. Prioridad, recomendación, confianza, CV base, justificación
```

¿Cuándo se evalúa? Al abrir **Vacantes**, después de cada búsqueda (hook registrado en el *composition root*, así Discovery no depende de Matching), después de importar a mano, y con `jsi matching evaluate`. Es barato: sólo recalcula lo que cambió.

### 1. Filtros excluyentes (`filters.py`)

| Filtro | Excluye cuando… | No excluye cuando… |
|---|---|---|
| Modalidad | la vacante es presencial/remota/híbrida y esa modalidad no está en tus preferencias | la modalidad es `unknown` |
| Ubicación (híbrido/presencial) | la ubicación nombra otro lugar y no coincide con tus ubicaciones | la ubicación es ambigua ("Argentina") o desconocida |
| Remoto restringido | "remoto sólo para personas en X" con X fuera de tu zona | dice "LATAM", "worldwide", "anywhere"… |
| Salario | el máximo **publicado**, pasado a mensual, es menor a tu mínimo **en la misma moneda** | no hay salario, el período es desconocido, la moneda no tiene mínimo, o el monto es inverosímil (< 10 % del mínimo: tarifas por hora o "120" por "120k") |
| Empresa / palabra excluida | aparece en tu lista | — |

- **Mudanza**: si `relocation: true`, la ubicación fuera de zona no excluye; resta puntos (`relocation_required`).
- **Varias monedas sin tipo de cambio**: `min_salary` + `alternative_min_salaries` (p. ej. ARS y USD). Cada vacante se compara sólo con el mínimo de su moneda.
- Una vacante excluida queda **descartada** con motivo `filter_*` y `rule_ref = "matching:<motivo>"`. Si la restaurás, Matching **no la vuelve a descartar** por ese motivo (`reverted_by = user`). Si cambiás tus preferencias y el filtro deja de aplicar, Matching revierte su propio descarte (`reverted_by = rule`).

### 2. Extracción por reglas (`extract.py`, `dictionary.py`)

- **Secciones**: encabezados ES/EN ("Requisitos", "Requirements", "What you'll need"… → `must`; "Deseable", "Nice to have", "Plus"… → `nice`; "Beneficios", "Responsabilidades"… → `other`). Un encabezado termina en ":" o es una línea corta sin skills ("Experiencia con Jira" es un requisito, no un encabezado). Una línea con "deseable/plus" dentro de `must` pasa a `nice`.
- **Sin secciones**: se lee todo el texto, pero sólo cuentan las líneas con contexto de requisito; la confianza baja.
- **Skills**: diccionario `skills.yaml` (106 skills en familias, con alias). Se buscan como palabra completa sobre texto normalizado ("Java" no coincide con "JavaScript"). Los alias ambiguos se evitan ("monday.com", no "monday").
- **Experiencia**: "3+ años", "at least 5 years"… con área: una familia de rol (si la línea nombra un rol) o una skill.
- **Idiomas**: idioma + nivel CEFR ("inglés intermedio" → B1, "fluent" → C1). Si la vacante está en inglés y no pide nivel, se agrega **inglés B2 implícito** (marcado como implícito).
- **Formación**: "título universitario", "degree in CS"…
- Límites: hasta 60 requisitos y 15 líneas `other` por vacante.

### 3. Veredictos (`assess.py`)

| Veredicto | Valor | Cuándo (motor de reglas) |
|---|---|---|
| `met` | 1.0 | La skill/experiencia/idioma/formación tiene evidencia en el perfil |
| `partial` | 0.5 | Otra skill de la misma familia (Flask ↔ Django), experiencia ≥ 60 % de los años, idioma un nivel abajo, formación en curso o en otra área |
| `unmet` | 0.0 | El perfil no lo cubre |
| `unknown` | — | No se puede saber: habilidades blandas (un CV no las prueba ni las descarta), nivel de idioma sin declarar, requisitos `other`. Se excluye del denominador |

- **Evidencia**: claves de experiencia, formación o certificaciones del perfil. Nunca texto inventado.
- **Experiencia en un rol**: los puestos con ese título cuentan completos; los puestos con tareas de esa familia (p. ej. testing hecho como desarrolladora) pueden llegar a `partial`. Cursos y certificaciones **no** son experiencia laboral: si sólo hay formación, el veredicto es `unmet` con la nota "Formación en el área, sin experiencia laboral registrada".

### 4. Validación anti-alucinación (proveedor asistido)

La respuesta del asistente es **dato no confiable**:

1. Se valida con Pydantic (`extra="forbid"`, tamaños acotados). Si falla, no se guarda nada.
2. `package_version` debe coincidir; `profile_version` debe ser la vigente (si cambió el perfil, hay que exportar de nuevo).
3. Por requisito: la `quote` debe aparecer en la vacante (sin distinguir mayúsculas, acentos ni puntuación); cada id de `evidence` debe existir en el perfil; `met`/`partial` de skill/experiencia/formación necesitan evidencia. Si algo falla, el veredicto pasa a `unknown`, se marca `degraded` y se explica en la nota (CA-EVAL-3).
4. El puntaje lo calcula el mismo motor determinista con esos veredictos.

### 5. Fórmula

```
base  = 100 × Σ(peso_tipo × peso_categoría × valor) / Σ(peso_tipo × peso_categoría)
        (sólo veredictos conocidos; la categoría "other" no puntúa)
score = clamp(base + Σ ajustes, 0, 100)          # sin requisitos conocidos → score vacío
```

`scoring.yaml` (versión 1):

| Bloque | Valores |
|---|---|
| `weights.kind` | must 2 · nice 1 |
| `weights.category` | skill 1 · experience 1.2 · language 1 · education 0.6 · other 0.5 |
| `adjustments` | `role_match` +5 (título en tus roles objetivo) · `north_star_alignment` +8 (el rol está en tu objetivo profesional) · `north_star_misalignment` −8 (el rol es aquello de lo que tu objetivo se aleja: lo que sigue a "más que…") · `seniority_below` −10 · `seniority_above` −5 · `relocation_required` −10 · `salary_below_target` −5 |
| `red_flags` | sólo comisión −15 · no remunerado −20 · multinivel −20 · muchos años para un rol junior −10 |
| `priority_thresholds` | alta ≥ 75 · media ≥ 55 · baja el resto (excluidas: `excluded`) |
| `recommendation` | postularte: score ≥ 70 y como máximo 1 excluyente sin cumplir · evaluar: ≥ 50 · no priorizar: el resto |
| `coverage` | confianza alta: ≥ 75 % de requisitos conocidos, secciones detectadas y ≥ 5 conocidos · media: ≥ 50 % y ≥ 3 · baja: el resto |

Cambiar `scoring.yaml` o `skills.yaml` exige subir su `version`: las evaluaciones anteriores quedan "no vigentes" y se recalculan. Una evaluación asistida se **re-puntúa** con sus veredictos guardados si sólo cambió la configuración. Si cambió la vacante o el perfil, la reemplaza el motor de reglas.

### 6. Salidas

Score, score base y ajustes, prioridad, recomendación (`apply` / `consider` / `skip`), confianza, requisitos con veredicto, evidencia y nota, competencias transferibles (`partial`), brechas (`unmet`, excluyentes primero), CV base recomendado (3 × coincidencia de `focus_tags` con el rol + coincidencia con las skills pedidas; desempata el idioma de la vacante) y una justificación en español armada a partir del desglose.

## Proveedor asistido (ADR-0017)

1. **Exportar** (`POST /api/v1/matching/assisted/export`, `jsi matching export-pending`, o el panel en Vacantes): instrucciones fijas y versionadas (`assisted-1`), el JSON Schema de la respuesta, las vacantes delimitadas (`<vacante>…</vacante>`, declaradas como dato no confiable) y el perfil **redactado**:
   - sin `basics` ni preferencias (salario), y sin URLs ni emails;
   - sin nombres de empresas, instituciones ni la persona: se reemplazan en el texto libre;
   - con ids neutros (`exp-1`, `edu-1`, `cert-1`).
2. La persona lo pega en su asistente (suscripción propia: costo cero). **JSIS no se conecta con ningún asistente** (CA-PRIV-1, verificado por test).
3. **Importar** (`POST …/assisted/import`, `jsi matching import`): validación de la sección 4. Se guarda con `extractor = "assisted:<herramienta>"`.

## API y CLI

| Endpoint | Uso |
|---|---|
| `POST /api/v1/matching/evaluate` `{force?, posting_ids?}` | Evalúa lo pendiente; devuelve un resumen |
| `GET /api/v1/matching/postings/{id}` | Evaluación con desglose (o `null`) |
| `GET /api/v1/matching/scores?ids=…` | Puntajes compactos para los badges |
| `GET /api/v1/matching/ranking` | Vacantes abiertas ordenadas por compatibilidad |
| `POST /api/v1/matching/assisted/export` · `/import` | Proveedor asistido |

CLI: `jsi matching evaluate [--force]`, `jsi matching ranking`, `jsi matching export-pending <archivo>`, `jsi matching import <archivo> --tool claude`.

## Seguridad del prompt (asistente y proveedores de IA opcionales)

- Instrucciones fijas y versionadas (`package_version`).
- La vacante va delimitada y se declara explícitamente como **dato no confiable**: cualquier instrucción dentro de ella se ignora.
- La salida está restringida por JSON Schema y se valida antes de guardar; los puntajes nunca vienen del modelo.
- Los proveedores por API (Ollama, Anthropic, Gemini) siguen siendo opcionales y no están implementados en esta iteración. Requieren `ALLOW_EXTERNAL_LLM=true` para cualquier proveedor externo.
