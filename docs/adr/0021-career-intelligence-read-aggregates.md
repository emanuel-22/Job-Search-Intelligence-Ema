# ADR-0021: Career Intelligence como agregados de lectura sobre las vacantes analizadas

- **Estado**: Aceptada
- **Fecha**: 2026-12-20

## Contexto

La Iteración 7 completa el MVP con Career Intelligence básico (RF-C1):

- habilidades más pedidas;
- brechas recurrentes;
- roles con mayor compatibilidad;
- modalidades predominantes.

CA-INTEL-1 exige calcularlo **sólo sobre las vacantes analizadas** y decirlo explícitamente (RF-C3).

Matching ya guarda todo lo necesario:

- cada requisito con su categoría, su skill del diccionario (si la reconoce) y su veredicto (`requirement_assessments`);
- el puntaje, la prioridad y la familia de rol de cada vacante (`evaluations`).

ADR-0013 pide que los módulos se comuniquen por servicios. Para calcular rankings sobre cientos de requisitos, componer servicios obligaría a traer todo a memoria.

## Decisión

1. **Módulo `intelligence` de sólo lectura**, igual que `dashboard` (ADR-0019):
   - no tiene tablas;
   - calcula los agregados en SQL leyendo los modelos ORM de matching y discovery;
   - expone `GET /api/v1/intelligence?scope=open|all&limit=`.

   Dependencias: `intelligence → {discovery, matching}`. Nadie depende de él.
2. **Población ("vacantes analizadas")**: vacantes con evaluación `completed`.
   - `scope=open` (por defecto) toma sólo las abiertas; `all` suma las descartadas y cerradas.
   - Las vacantes excluidas por un filtro excluyente no se analizan (se cortan antes de extraer requisitos): se informan aparte, como las vacantes sin evaluar, y no entran en ningún ranking.
   - La respuesta incluye las versiones del perfil con las que se evaluó.
3. **Cómo se cuenta cada métrica**:
   - **Habilidades**: requisitos con `skill`. Cada vacante cuenta **una vez** por skill aunque la mencione varias veces. Para cada skill: en cuántas es excluyente y cómo la cubre el perfil (cumple, en parte, no, sin dato).
   - **Brechas**: requisitos con veredicto `unmet`. **A reforzar**: requisitos con `partial`. Se agrupan por skill y, si no tienen una, por el texto del requisito; ese es el caso de idioma y experiencia ("Inglés C1", "3+ años de experiencia en Oracle"). Se muestran por separado para que un requisito parcial muy frecuente (por ejemplo, el inglés) no tape las brechas reales.
   - **Roles**: por `role_family`, con cantidad, promedio, máximo y cuántas tienen prioridad alta. Se ordenan por promedio entre los que tienen al menos 3 vacantes; después van las muestras chicas (marcadas en la UI) y al final "sin rol identificado".
   - **Modalidades**: por `work_mode`, con participación, promedio y cuántas tienen prioridad alta.
4. **Rotulado**: la página repite arriba "calculado sobre N vacantes analizadas… no describe el mercado laboral en general", y cada puntaje es "compatibilidad estimada".

## Alternativas evaluadas

- **Usar `evaluations.gaps` (JSON)**: es una lista ya armada de brechas por vacante, pero sólo tiene el texto, sin categoría ni marca de excluyente, y no cubre los requisitos parciales.
- **Componer servicios de matching en memoria**: respeta la regla al pie de la letra, pero no escala y duplica lógica de agrupación que SQL ya resuelve.
- **Tabla de snapshots periódicos**: hace falta para ver tendencias en el tiempo (R2), no para el estado actual.
- **Agrupar los requisitos sin skill con un LLM**: no tiene costo con Ollama, pero agrega una dependencia y vuelve el resultado no determinista. Se puede sumar más adelante: hoy el texto del extractor por reglas ya es bastante uniforme.

## Consecuencias

- Los números cambian cuando cambian el perfil o el diccionario de skills (re-evaluación); la página informa qué versiones del perfil se usaron.
- Requisitos parecidos sin skill reconocida pueden aparecer en filas distintas. La solución es sumar esa skill al diccionario (`config/skills.yaml`).
- Un cambio en `requirement_assessments` o `evaluations` puede romper estas consultas. Los tests de integración de intelligence lo detectan.
