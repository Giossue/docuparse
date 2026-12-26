# Mejoras de búsqueda

- **Estado:** cerrada, salvo T5
- **Rama:** `mejoras-de-busqueda`

## Specs

- **S1.** Un trozo de código encuentra su producto: `0600` lleva a `LIC-0600`.
- **S2.** Las palabras del título pesan más, solo si una medición lo justifica.
- **S3.** La evaluación incluye preguntas que no escribimos nosotros, copiadas literalmente y con su fuente.
- **S4.** Corregir erratas no debe dominar el tiempo de una búsqueda, tampoco con vocabularios grandes.

## Tasks

- [x] **T1** Trozos de código · S1
- [x] **T2** 20 preguntas publicadas por consultoras ecuatorianas · S3
- [x] **T3** Comparar pesos de título y aplicar el elegido · S2
- [x] **T4** No repetir la corrección de erratas en cada fila · S4
- [ ] **T5** Corregir erratas con vocabularios de decenas de miles de palabras · S4

## Log

- **L1** Petición original: "Sí, sigue nomás, con respecto a las preguntas investiga en internet /loop Necesito que acabes con eso". La idea de los trozos de código y de los pesos viene de un buscador de productos anterior del usuario.
- **L2** Preguntas publicadas, BM25 solo: 10 de 17 en el top 5, frente a 12 de 12 en las literales y naturales que escribimos nosotros. Nuestras preguntas eran demasiado fáciles.
- **L3** Peso del título, elegido con nuestras preguntas y confirmado con las publicadas. MRR con 0 / 0,5 / 1,5 / 5: ficticias 0,661 / 0,661 / 0,641 / 0,580; oficiales 0,575 / 0,675 / 0,675 / 0,700; publicadas 0,289 / 0,464 / 0,557 / 0,522. Se aplica 0,5. En las publicadas, el top 5 no mejora: 10 de 17. Un peso mayor iría mejor ahí, pero elegirlo por eso invalidaría la prueba.
- **L4** La corrección de erratas recalculaba la raíz de cada palabra para cada término: una búsqueda real tardaba 912 ms y ahora 44. La medida anterior de 4 a 9 ms se hizo casi sin vocabulario.
- **L5** Límite conocido: con 10.000 secciones y 48.930 palabras inventadas, cinco consultas tardan unos 0,8 s, y 3,2 s si cada una lleva una errata. La seguridad por filas impide usar el índice de trigramas, porque sus operadores no son `leakproof`.
