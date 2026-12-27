# Mejoras de búsqueda

- **Estado:** cerrada
- **Rama:** `mejoras-de-busqueda`

## Specs

- **S1.** Un trozo de código encuentra su producto: `0600` lleva a `LIC-0600`.
- **S2.** Las palabras del título pesan más, solo si una medición lo justifica.
- **S3.** La evaluación incluye preguntas que no escribimos nosotros, copiadas literalmente y con su fuente.
- **S4.** Corregir erratas no debe dominar el tiempo de una búsqueda, tampoco con vocabularios grandes.
- **S5.** El agente sabe de qué fecha es cada documento y puede avisar de que quizá haya una versión posterior.

## Tasks

- [x] **T1** Trozos de código · S1
- [x] **T2** 20 preguntas publicadas por consultoras ecuatorianas · S3
- [x] **T3** Comparar pesos de título y aplicar el elegido · S2
- [x] **T4** No repetir la corrección de erratas en cada fila · S4
- [x] **T5** Corregir erratas con vocabularios de decenas de miles de palabras · S4 · ver `mvp.md`, T1
- [x] **T6** Fecha de cada documento, visible en las herramientas · S5 · ver `mapa-de-documentos.md`

## Log

- **L1** Petición original: "Sí, sigue nomás, con respecto a las preguntas investiga en internet /loop Necesito que acabes con eso". La idea de los trozos de código y de los pesos viene de un buscador de productos anterior del usuario.
- **L2** Preguntas publicadas, BM25 solo: 10 de 17 en el top 5, frente a 12 de 12 en las literales y naturales que escribimos nosotros. Nuestras preguntas eran demasiado fáciles.
- **L3** Peso del título, elegido con nuestras preguntas y confirmado con las publicadas. MRR con 0 / 0,5 / 1,5 / 5: ficticias 0,661 / 0,661 / 0,641 / 0,580; oficiales 0,575 / 0,675 / 0,675 / 0,700; publicadas 0,289 / 0,464 / 0,557 / 0,522. Se aplica 0,5. En las publicadas, el top 5 no mejora: 10 de 17. Un peso mayor iría mejor ahí, pero elegirlo por eso invalidaría la prueba.
- **L4** La corrección de erratas recalculaba la raíz de cada palabra para cada término: una búsqueda real tardaba 912 ms y ahora 44. La medida anterior de 4 a 9 ms se hizo casi sin vocabulario.
- **L5** Límite conocido: con 10.000 secciones y 48.930 palabras inventadas, cinco consultas tardan unos 0,8 s, y 3,2 s si cada una lleva una errata. La seguridad por filas impide usar el índice de trigramas, porque sus operadores no son `leakproof`.
- **L6** Agente con las 20 preguntas publicadas: cita una sección correcta en 17 de 17 y se abstiene en 3 de 3. BM25 solo llegaba a 10 de 17. Una pasada con Claude Sonnet 5.6: 13,5 s, unos 19.200 tokens de entrada y 0,04 USD de media a precio de API. En preguntas amplias se aceptan varios artículos (hasta diez en W03). Se leyeron 9 respuestas y su contenido coincide con la ley cargada. Datos en `evals/results/2026-12-26-agent-published.jsonl`.
- **L7** La ley cargada es la edición de 2021. Según [NMS Law](https://nmslaw.com.ec/blog/2026/09/14/spdp-norma-vulneraciones-seguridad-datos-personales-ecuador/), una ley publicada el 22 de mayo de 2026 reformó su artículo 43 y añadió un destinatario de las notificaciones; no se ha comprobado en el Registro Oficial. La respuesta a W12 sería entonces fiel al documento, pero incompleta hoy. Hace falta guardar la fecha de cada documento y mostrársela al agente.
- **L8** Revisión del PR #3: corregidos los códigos que mezclan partes de otros, las tablas anchas entre columnas, el tiempo con páginas enormes y la descripción de `corrections`. Sin cambios: el bloqueo durante la migración, porque no hay instalaciones, y el vocabulario desactualizado, porque `docuparse.add` guarda documentos y vocabulario en la misma transacción.
