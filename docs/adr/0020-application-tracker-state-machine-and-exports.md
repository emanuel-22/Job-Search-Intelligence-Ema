# ADR-0020: Application Tracker con máquina de estados e historial; exportaciones en el módulo de lectura

- **Estado**: Aceptada
- **Fecha**: 2026-12-20

## Contexto

La Iteración 6 agrega:

- el estado de candidatura de cada vacante (RF-T1);
- el historial de cambios con fecha, nota y CV usado (RF-T2);
- el export CSV del listado y el reporte HTML de una búsqueda (RF-T3, CA-REP-1).

Hay que resolver tres cosas:

- **Qué cambios de estado se permiten.** Lo que hace falta es poder corregir errores sin perder el historial.
- **Cómo se relaciona "Descartada" del tracker con los descartes de discovery.**
- **En qué módulo viven las exportaciones**, que combinan datos de discovery, matching y tracker.

## Decisión

1. **Módulo `tracker`** con dos tablas:
   - `applications`: una por vacante, creada con el primer evento;
   - `application_events`: historial de sólo agregado (*append-only*).

   Una vacante sin fila está, implícitamente, en estado **`new`** ("Nueva"). El estado actual es una copia del `to_status` del último evento: así los listados filtran por estado sin leer el historial.
2. **Máquina de estados explícita** (`tracker/states.py`), con tabla de transiciones normales:

   | Desde | Hacia |
   |---|---|
   | Nueva | Sin postulación registrada · Falta confirmar disponibilidad · Postulada/Pendiente · Descartada · Vacante cerrada |
   | Sin postulación registrada | Falta confirmar disponibilidad · Postulada/Pendiente · Descartada · Vacante cerrada |
   | Falta confirmar disponibilidad | Sin postulación registrada · Postulada/Pendiente · Descartada · Vacante cerrada |
   | Postulada/Pendiente | En entrevista · Oferta recibida · Rechazada · Vacante cerrada |
   | En entrevista | Oferta recibida · Rechazada · Vacante cerrada |
   | Oferta recibida | Rechazada · Vacante cerrada |
   | Descartada | Sin postulación registrada · Falta confirmar disponibilidad (reconsiderar) |
   | Rechazada, Vacante cerrada | — (estados finales) |

   El historial registra tres tipos de evento:
   - **Nota**: se registra el mismo estado con una nota obligatoria (por ejemplo, "segunda entrevista").
   - **Corrección**: marcada explícitamente, permite pasar a cualquier estado salvo `new`. Queda visible como corrección: el historial no se reescribe. Si corrige hacia un estado previo a postularse, borra `applied_at` y el CV usado.
   - **Transición inválida**: devuelve `422` con los estados permitidos.
3. **Fechas**:
   - cada evento guarda `occurred_at` (cuándo pasó, puede ser anterior, nunca futura) y `recorded_at` (cuándo se registró, tomado del `Clock`);
   - el orden del historial lo da `position`, porque dos eventos pueden compartir marca de tiempo;
   - `applied_at` es el `occurred_at` del primer paso a "Postulada/Pendiente" (ADR-0015).
4. **CV usado**: se guarda la clave del CV base (`cv_documents.key`), validada contra el perfil al registrarla. Es una clave y no una FK, así reimportar el perfil no rompe el historial.
5. **"Descartada" del tracker es independiente del descarte de discovery**:
   - *Descartada (por mí)* en el tracker: decidí no postularme. La vacante sigue en el listado y se puede filtrar por candidatura.
   - *Descartada* en discovery: el dato no sirve (duplicada, no es una vacante, filtro excluyente). La vacante sale del listado activo.

   Del mismo modo, "Vacante cerrada" es una decisión registrada. No se deriva automáticamente del cierre detectado por discovery, para no cambiar el historial sin una acción del dueño. La UI muestra ambos datos.
6. **Las exportaciones viven en `dashboard`** (el módulo de lectura de ADR-0019), no en `tracker`:
   - `GET /api/v1/opportunities/export.csv` reutiliza exactamente los filtros del listado;
   - `GET|POST /api/v1/reports/searches/{run_id}`: el GET muestra el reporte y el POST lo guarda en `data/private/reports/`.

   La dirección de dependencias queda `dashboard → {discovery, matching, tracker}`, y `tracker → {discovery, profile}`.
7. **El contenido de terceros es no confiable también al exportar**:
   - CSV: las celdas que empiezan con `=`, `+`, `-`, `@`, tab o CR se prefijan con `'` (*CSV injection*). Lleva BOM UTF-8 para que Excel muestre los acentos.
   - HTML: plantillas Jinja2 con *autoescape*. Los enlaces sólo se generan si son `http(s)` (nunca `javascript:`). El reporte no carga recursos externos y se sirve con una `Content-Security-Policy` que prohíbe scripts y formularios.
   - El reporte contiene datos personales: sólo se escribe bajo `data/private/` (ignorado por git).

## Alternativas evaluadas

- **Estados libres (cualquier cambio permitido)**: es lo más simple, pero permite historiales sin sentido ("En entrevista" sin postulación) y pierde el valor de la máquina de estados.
- **Máquina estricta sin correcciones**: obliga a editar la base a mano ante un error de carga.
- **Deshacer borrando el último evento**: es simple, pero un historial que se puede borrar deja de ser un registro confiable.
- **Unificar "Descartada" con el descarte de discovery**: son decisiones distintas (calidad del dato contra interés personal), y mezclarlas confundiría las pestañas y los motivos.
- **Exportaciones en `tracker`**: tracker tendría que depender de matching para el puntaje y la prioridad, y duplicar los filtros del listado.
- **Formatear el HTML a mano con `html.escape`**: no suma dependencias, pero es fácil olvidar un escape. Jinja2 (BSD, gratuito) escapa por defecto.

## Consecuencias

- Se agrega la dependencia `jinja2`.
- El listado muestra y filtra por estado de candidatura. "Nueva" equivale a "sin registro".
- La app sólo registra lo que el dueño hizo en otro lado: no envía postulaciones, CVs ni mensajes (PRD, no-objetivos).
- El CSV usa coma como separador (RFC 4180). Excel en configuración regional argentina puede esperar `;`: Google Sheets y LibreOffice lo detectan solos; en Excel se usa "Datos → Desde texto/CSV".
