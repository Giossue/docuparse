# Excel como datos consultables

- **Estado:** cerrada, salvo medir con el agente
- **Rama:** `excel`

## Specs

- **S1.** Cada hoja se guarda como tabla, con sus filas y el tipo de cada columna: número, fecha o texto. Los códigos conservan sus ceros iniciales.
- **S2.** Los títulos de encima, las unidades y las notas de debajo no se pierden ni se confunden con datos.
- **S3.** `search` encuentra una tabla por su título, sus columnas y las etiquetas de sus filas, y la marca como tabla.
- **S4.** `query_table` filtra, ordena, suma y agrupa. El agente elige nombres y valores, nunca escribe SQL.
- **S5.** Cada respuesta lleva documento, fecha y notas, y respeta `max_tokens`.
- **S6.** Una petición mal hecha explica qué corregir.
- **S7.** Un archivo dañado, vacío o desmesurado se rechaza con el motivo.

**Fuera de alcance:** `.xls` antiguo, gráficos, dos tablas una al lado de la otra y encabezados de varias filas.

## Tasks

- [x] **T1** Lector de Excel · S1, S2, S7
- [x] **T2** Tablas en la base, con aislamiento · S1
- [x] **T3** `query_table` y marca en `search` · S3, S4, S5, S6
- [x] **T4** Comprobar cifras con el Excel oficial del INEC
- [ ] **T5** Medir con el agente

## Log

- **L1** Petición original: "si", al orden fecha, mapa y Excel. El tipo por columna sigue la tabla de productos del buscador anterior del usuario.
- **L2** Canasta básica del INEC, octubre de 2026: Guayaquil, 855,45 USD. La suma de los grupos coincide con el total publicado en Guayaquil, Quito, Loja y el nacional. `python -m evals.official` lo comprueba.
- **L3** El archivo advierte de que la serie no es comparable desde julio de 2026. Por eso las notas acompañan a cada respuesta y no solo a la descripción de la tabla.
- **L4** Variante A, 6 preguntas propias sobre tablas: 6 de 6 en el top 5, 4 en primer lugar.
- **L5** Hoja sintética de 50.000 filas: 3,4 s para leerla, 0,4 s para guardarla, 343 ms para filtrar por código y 227 ms para sumar por ciudad. No hay índice por valor.
- **L6** Las fórmulas usan el último resultado que guardó Excel. Un archivo creado por otro programa puede no tenerlo, y la celda queda vacía.
- **L7** Riesgo conocido: sumar una columna que incluye subtotales duplica cifras. La herramienta lo advierte, pero no lo impide.
