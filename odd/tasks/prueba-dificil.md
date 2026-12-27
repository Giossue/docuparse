# Prueba difícil

- **Estado:** medida con nuestro agente; la comparación con vectores + agente está sin autorizar
- **Rama:** `prueba-dificil` y `agente-prueba-dificil`

## Specs

- **S1.** Pocos documentos, pero que se confunden: la ley de datos personales y su reglamento, la de consumidores y el Código del Trabajo.
- **S2.** 20 preguntas con cálculos, excepciones, cruces entre leyes, un artículo derogado que sigue impreso y dos sin respuesta. Las respuestas se fijan antes de medir.
- **S3.** Se compara agente con agente: mismas herramientas e instrucciones, y solo cambia la búsqueda.
- **S4.** Los lectores no pierden ningún artículo de las cuatro leyes.

## Tasks

- [x] **T1** Leer las cuatro leyes completas · S4
- [x] **T2** Preguntas y respuestas · S1, S2
- [x] **T3** Medir la búsqueda sola
- [x] **T4** Medir BM25 + agente, 20 ejecuciones
- [ ] **T5** Medir vectores + agente, 20 ejecuciones · S3. Requiere autorización

## Log

- **L1** Petición original: "ok, fusiona y no tan grande, compleja si".
- **L2** El Código del Trabajo descubrió tres fallos del lector: perdía los artículos 1 a 7, por estar bajo "Disposiciones fundamentales"; no separaba los añadidos por reformas (152.1); y no reconocía los que no tienen número, como el del teletrabajo. Ahora: 77, 90, 95 y 537 artículos, sin faltar ninguno, más 19 añadidos y 41 sin número.
- **L3** Búsqueda sola, primer lugar / entre los 5 primeros, 18 preguntas: BM25, 9 / 13; vectores, 14 / 18; ambos, 12 / 17.
- **L4** Las preguntas las escribimos nosotros, con las leyes delante. El reglamento y la ley de consumidores son copias publicadas por terceros.
- **L5** BM25 + agente (Claude Sonnet 5.6, una sola pasada, con la búsqueda del PR #10): **20 de 20**. Son 18 respuestas correctas y dos preguntas sin respuesta en las que lo dijo. Media por pregunta: 9,6 s y 20.261 tokens de entrada. Resultados en `evals/results/2026-12-26-agent-hard.jsonl`.
- **L6** Revisión a mano: además de la clave, comprobamos en las leyes los datos que el agente añadió por su cuenta (plazos, topes, recargos y excepciones). Todos aparecen en el artículo citado.
- **L7** Límites: no hay medición previa del agente con estas preguntas, así que el 20 de 20 no demuestra que la búsqueda nueva ayude. El modelo escribe términos legales desde la primera búsqueda ("abandono intempestivo"), y con documentos menos conocidos podría costarle más. Al acertarlas todas, este conjunto ya no sirve para comparar versiones por aciertos.
