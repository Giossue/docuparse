# Comparación con vectores

- **Estado:** medida; queda decidir T3
- **Rama:** `comparacion-vectores`

## Specs

- **S1.** Se comparan BM25, vectores y ambos fusionados, con las mismas preguntas y secciones.
- **S2.** El rival es fuerte: `text-embedding-3-large`, fragmentos de 1.500 caracteres con 200 de solape y su ruta, y búsqueda exacta.
- **S3.** La clave tiene un nombre propio, `DOCUPARSE_OPENAI_API_KEY`, para no usar otra por accidente, y nunca se escribe ni se muestra.
- **S4.** Repetir la comparación no vuelve a pagar lo ya calculado.
- **S5.** El producto sigue sin embeddings. Si los vectores ganan con claridad, se decide después.

## Tasks

- [x] **T1** Programa de comparación · S1, S2, S3, S4
- [x] **T2** Medir y registrar el resultado, también si es malo para BM25 · S5
- [ ] **T3** Decidir si hace falta medir vectores + agente. Requiere autorización

## Log

- **L1** Petición original: "no, un modelo local no, usemos el de open ai".
- **L2** Se envían a OpenAI los textos de la evaluación, ficticios o publicados por el Estado, y las preguntas: 295 fragmentos y 107 preguntas, unos 90.000 tokens estimados.
- **L3** Antes de medir: las preguntas `vocabulario` de los clientes ficticios se escribieron sin palabras en común con su respuesta, así que BM25 obtiene 0 de 17 por diseño y los vectores ganarán ahí. Lo que decide es el conjunto de preguntas publicadas por otros.
- **L4** Resultado, 2026-12-26. Aciertos en primer lugar / entre los 5 primeros:

  | Preguntas | BM25 | Vectores | Ambos |
  |---|---|---|---|
  | Ficticias (56) | 35 / 39 | 54 / 56 | 40 / 52 |
  | Oficiales nuestras (20) | 13 / 14 | 17 / 19 | 15 / 17 |
  | Publicadas por otros (17) | 5 / 10 | 14 / 17 | 10 / 16 |
  | Tablas de Excel (11) | 9 / 11 | 4 / 10 | 6 / 11 |
  | Word (3) | 1 / 3 | 3 / 3 | 1 / 3 |

- **L5** Los vectores ganan con claridad en la búsqueda sola. No es solo por las preguntas de vocabulario, diseñadas en contra de BM25: también ganan en las publicadas por otros, 17 frente a 10.
- **L6** BM25 gana en tablas. Los vectores no encontraron `código 0604` entre los 20 primeros. En erratas, acentos y códigos de producto empatan.
- **L7** Fusionarlos a partes iguales empeora a los vectores casi siempre. Si algún día se combinan, habrá que ponderar.
- **L8** Con agente, BM25 ya llegaba a 17 de 17 y 19 de 20 en esos conjuntos, así que hay poco margen para que los vectores mejoren los aciertos. Podrían ahorrar búsquedas y tokens, o ayudar con colecciones grandes; ninguna de las dos cosas está medida.
- **L9** Son 213 secciones en total y un solo modelo. 68.163 tokens enviados. Rangos por pregunta en `evals/results/2026-12-26-vectors.json`.
