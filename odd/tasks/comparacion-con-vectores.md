# Comparación con vectores

- **Estado:** en curso, a la espera de la clave de OpenAI
- **Rama:** `comparacion-vectores`

## Specs

- **S1.** Se comparan BM25, vectores y ambos fusionados, con las mismas preguntas y secciones.
- **S2.** El rival es fuerte: `text-embedding-3-large`, fragmentos de 1.500 caracteres con 200 de solape y su ruta, y búsqueda exacta.
- **S3.** La clave tiene un nombre propio, `DOCUPARSE_OPENAI_API_KEY`, para no usar otra por accidente, y nunca se escribe ni se muestra.
- **S4.** Repetir la comparación no vuelve a pagar lo ya calculado.
- **S5.** El producto sigue sin embeddings. Si los vectores ganan con claridad, se decide después.

## Tasks

- [x] **T1** Programa de comparación · S1, S2, S3, S4
- [ ] **T2** Medir y registrar el resultado, también si es malo para BM25 · S5
- [ ] **T3** Decidir si hace falta medir vectores + agente. Requiere autorización

## Log

- **L1** Petición original: "no, un modelo local no, usemos el de open ai".
- **L2** Se envían a OpenAI los textos de la evaluación, ficticios o publicados por el Estado, y las preguntas: 295 fragmentos y 107 preguntas, unos 90.000 tokens estimados.
- **L3** Antes de medir: las preguntas `vocabulario` de los clientes ficticios se escribieron sin palabras en común con su respuesta, así que BM25 obtiene 0 de 17 por diseño y los vectores ganarán ahí. Lo que decide es el conjunto de preguntas publicadas por otros.
