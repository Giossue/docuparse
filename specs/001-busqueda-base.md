# 001 Búsqueda base

- **Estado:** brote
- **Depende de:** ninguna
- **Tareas:** [tasks/001](tasks/001-busqueda-base.md)

## Problema

Hace falta un buscador sin IA que sirva de base al agente y de referencia para medir cualquier mejora.

## Comportamiento esperado

El agente envía una o varias consultas y recibe secciones ordenadas por relevancia, sin el texto completo. Después lee solo las que elige.

- `search(queries, filters, max_tokens)`: ID, ruta, fragmento y tamaño de cada sección.
- `read(section_id, max_tokens)`: contenido de una sección con su ubicación en la fuente.

## Criterios de aceptación

- [ ] **C1.** "administración" y "administracion" devuelven los mismos resultados.
- [ ] **C2.** Un código o nombre con un error de tipeo encuentra su sección.
- [ ] **C3.** Una pregunta natural devuelve resultados aunque no coincidan todas sus palabras.
- [ ] **C4.** Ninguna respuesta supera `max_tokens`, e indica si omitió contenido.
- [ ] **C5.** Un cliente nunca recibe secciones de otro, y añadir datos a uno no altera el orden de resultados de otro.
- [ ] **C6.** Existe una evaluación repetible con preguntas y respuestas conocidas.

## Fuera de alcance

Extracción de archivos, memoria, vectores y consultas sobre tablas.

## Preguntas abiertas

- ¿Se acerca la estimación de tokens (un token por cada tres bytes) al consumo real del agente?
- ¿Qué tamaño de sección funciona mejor?
- ¿Cuántas preguntas necesita la evaluación para distinguir una mejora real del ruido?

## Aprendizajes

- **2026-12-26:** la evaluación tiene 64 preguntas sobre 74 secciones de dos clientes ficticios (una tienda y una academia). Las 17 de tipo `vocabulario` no comparten ninguna raíz con su respuesta, así que BM25 solo no puede resolverlas por la vía directa.
- **Límite conocido:** los documentos y las preguntas tienen el mismo autor y son pocos y cortos. Sirven para comparar variantes durante el desarrollo, no para afirmar que el sistema funciona con documentos reales.
- **2026-12-26, acentos:** poner `unaccent` antes de `spanish_stem`, la receta habitual, rompe plurales: "administración" y "administraciones" dejan de coincidir. En 25 pares de singular y plural fallaban 7, frente a 4 con el stemmer nativo. `docuparse.fold` quita los acentos pero restaura "-ción" y "-sión": 4 fallos y ninguna diferencia por acentos. Siguen sin coincidir "almacén/almacenes", "día/días", "interés/intereses" y "examen/exámenes".
- **2026-12-26, aislamiento:** con una partición por cliente, cargar cientos de secciones en uno no cambia las puntuaciones de otro. El agente solo tiene permiso sobre la tabla principal, no sobre las particiones.
- **2026-12-26, rendimiento:** con 30.000 secciones sintéticas en un cliente, la búsqueda tarda entre 4 y 9 ms en el equipo de desarrollo y usa el índice BM25.
- **2026-12-26, errores de tipeo:** una palabra que el cliente no usa se cambia por la más parecida de su vocabulario. Puede equivocarse ("plata" se parece a "planta"), así que la versión corregida pesa la mitad y se informará al agente.
- **2026-12-26, variante A (BM25 solo, pregunta tal cual):** 70 % de las 56 preguntas con respuesta en el top 5. Son 39 de 39 cuando comparten palabras con el documento y 0 de 17 en `vocabulario`. MRR 0,66. En 6 de las 8 preguntas sin respuesta devuelve secciones igualmente: BM25 no sabe abstenerse, eso le toca al agente. Una búsqueda ocupa de media unos 358 tokens estimados.
- **2026-12-26, planes de consulta:** en tablas pequeñas Postgres puede puntuar sin el índice, y ese camino redondea distinto. `rank_sections` fuerza el índice para que los empates no se muevan.
- **2026-12-26, variante B (BM25 + agente):** Claude Sonnet 5.6 acierta 17 de 17 en `vocabulario`, donde BM25 solo acertaba 0, y se abstiene en 7 de 8 sin respuesta. El fallo (Q052) es discutible: explica que las criptomonedas no figuran entre los medios aceptados, pero lo marca como respondido. En 14 de las 17 bastó una búsqueda, con casi cinco reformulaciones de media. Promedio por pregunta: 6,8 s, unos 8.900 tokens de entrada y 0,02 USD a precio de API.
- **Límites de esa medida:** una sola pasada, 74 secciones, y las preguntas las escribió un modelo de la misma familia que las responde. No se midieron las otras 39 preguntas. Datos en `evals/results/2026-12-26-agent.jsonl`.
