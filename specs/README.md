# Specs orgánicas

Una spec es un documento vivo: empieza pequeña, crece con evidencia y se poda cuando sobra. Describe **qué** debe cumplirse y **por qué**. El cómo solo aparece si condiciona el resultado.

## Ciclo de vida

| Estado | Significado | Para avanzar |
|---|---|---|
| `semilla` | Idea con un problema claro | Criterios comprobables y visto bueno del usuario |
| `brote` | Lista para implementar o en curso | Criterios cumplidos y con pruebas |
| `madura` | Describe lo que el sistema hace hoy | Se mantiene al día con el código |
| `podada` | Descartada o reemplazada | Conserva el motivo y el enlace a su reemplazo |

## Reglas

1. **Crece bajo demanda.** No escribas specs detalladas de algo que no toca todavía.
2. **Una capacidad por archivo.** Si cubre dos cosas que pueden avanzar por separado, divídela.
3. **Criterios comprobables.** "Es rápido" no sirve; una condición que se pueda probar, sí.
4. **Las dudas se escriben.** Van en "Preguntas abiertas", no se resuelven con suposiciones.
5. **Spec y código cambian juntos.**
6. **Podar es avanzar.** Un experimento fallido se documenta y se cierra.

## Tareas

Cada spec que se va a implementar tiene un archivo con el mismo nombre en `tasks/`, creado desde `tasks/_plantilla.md`.

- Se pueden esbozar en `semilla`, pero no se ejecutan hasta que la spec esté en `brote`.
- Cada criterio (`C1`, `C2`...) tiene al menos una tarea que lo cumple.
- Una tarea es un resultado verificable, no una actividad.
- Estados: `pendiente`, `en curso`, `bloqueada: motivo`, `hecha`. Solo es `hecha` si pasó su verificación.
- Si una tarea revela que la spec está mal, se corrige antes la spec.

## Crear una spec

Copia `_plantilla.md` a `NNN-nombre.md` con el siguiente número libre y añádela al índice. Los números no se reutilizan.

## Índice

| Spec | Estado | Tareas |
|---|---|---|
| [000 Visión](000-vision.md) | Documento guía | - |
| [001 Búsqueda base](001-busqueda-base.md) | `brote` | [Tareas](tasks/001-busqueda-base.md) |
| [002 Memoria de búsquedas](002-memoria-de-busquedas.md) | `semilla` | Cuando le toque |
