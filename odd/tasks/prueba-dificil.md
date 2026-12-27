# Prueba difícil

- **Estado:** en curso, a la espera de autorización para los agentes
- **Rama:** `prueba-dificil`

## Specs

- **S1.** Pocos documentos, pero que se confunden: la ley de datos personales y su reglamento, la de consumidores y el Código del Trabajo.
- **S2.** 20 preguntas con cálculos, excepciones, cruces entre leyes, un artículo derogado que sigue impreso y dos sin respuesta. Las respuestas se fijan antes de medir.
- **S3.** Se compara agente con agente: mismas herramientas e instrucciones, y solo cambia la búsqueda.
- **S4.** Los lectores no pierden ningún artículo de las cuatro leyes.

## Tasks

- [x] **T1** Leer las cuatro leyes completas · S4
- [x] **T2** Preguntas y respuestas · S1, S2
- [x] **T3** Medir la búsqueda sola
- [ ] **T4** Medir los dos agentes, 40 ejecuciones · S3

## Log

- **L1** Petición original: "ok, fusiona y no tan grande, compleja si".
- **L2** El Código del Trabajo descubrió tres fallos del lector: perdía los artículos 1 a 7, por estar bajo "Disposiciones fundamentales"; no separaba los añadidos por reformas (152.1); y no reconocía los que no tienen número, como el del teletrabajo. Ahora: 77, 90, 95 y 537 artículos, sin faltar ninguno, más 19 añadidos y 41 sin número.
- **L3** Búsqueda sola, primer lugar / entre los 5 primeros, 18 preguntas: BM25, 9 / 13; vectores, 14 / 18; ambos, 12 / 17.
- **L4** Las preguntas las escribimos nosotros, con las leyes delante. El reglamento y la ley de consumidores son copias publicadas por terceros.
