# Excel como datos consultables

- **Estado:** cerrada, salvo T7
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
- [x] **T5** Medir con el agente, 12 preguntas
- [x] **T6** Calcular sobre varias columnas a la vez · S4
- [ ] **T7** Repetir T09 con el agente tras T6

## Log

- **L1** Petición original: "si", al orden fecha, mapa y Excel. El tipo por columna sigue la tabla de productos del buscador anterior del usuario.
- **L2** Canasta básica del INEC, octubre de 2026: Guayaquil, 855,45 USD. La suma de los grupos coincide con el total publicado en Guayaquil, Quito, Loja y el nacional. `python -m evals.official` lo comprueba.
- **L3** El archivo advierte de que la serie no es comparable desde julio de 2026. Por eso las notas acompañan a cada respuesta y no solo a la descripción de la tabla.
- **L4** Variante A, 6 preguntas propias sobre tablas: 6 de 6 en el top 5, 4 en primer lugar.
- **L5** Hoja sintética de 50.000 filas: 3,4 s para leerla, 0,4 s para guardarla, 343 ms para filtrar por código y 227 ms para sumar por ciudad. No hay índice por valor.
- **L6** Las fórmulas usan el último resultado que guardó Excel. Un archivo creado por otro programa puede no tenerlo, y la celda queda vacía.
- **L7** Riesgo conocido: sumar una columna que incluye subtotales duplica cifras. La herramienta lo advierte, pero no lo impide.
- **L8** Agente con 12 preguntas, una pasada con Claude Sonnet 5.6: 13,2 s, unos 21.700 tokens de entrada y 0,04 USD de media a precio de API. Las cifras de la clave se leyeron directamente del Excel antes de ejecutar.
  - **Según la clave: 7 de 12.** Fallan T01, T02, T07, T09 y T10.
  - **Revisadas a mano: 11 de 12.** En T01, T02, T07 y T10 el agente usó el boletín de noviembre, más reciente que el Excel de octubre, e indicó la fecha. Sus cifras coinciden con la Tabla 6 del PDF. La clave no fijaba la fecha; se deja como estaba y se explica aquí.
  - **El fallo real es T09**, el promedio de 2023: la herramienta no podía operar sobre los meses de una misma fila. El agente lo reconoció y no inventó la cifra. T6 lo resuelve en la herramienta (775,60), sin repetir aún la pregunta.
  - No cayó en la trampa de los subtotales (T07): sumar todas las filas daría 2.570,22.
- **L9** Los informes de mediciones antiguas perdían aciertos al recargar documentos, porque solo guardaban el identificador de la sección. Ahora guardan el documento y la ruta citados. Las tres mediciones anteriores no los tienen: valen las cifras anotadas en su momento.
- **L10** Revisión del PR #5. Corregido, con prueba: primera columna sin nombre que se perdía, códigos que Excel muestra con ceros (`0012`), porcentajes sin indicar, filas sueltas tomadas por notas, títulos asignados a la tabla anterior, hojas de una sola columna, etiquetas de listas largas que no se podían buscar, fechas escritas de otra forma, páginas fuera de rango y la versión en cada respuesta.
- **L11** Al añadir esas etiquetas, `código 0604` bajó al séptimo puesto: BM25 castiga las secciones largas. Los códigos de una pregunta ahora también se buscan solos y se fusionan. Tablas: 11 de 11 en el top 5, MRR 0,89. Los demás conjuntos no cambian.
- **L12** Sin índice por valor: dos millones de celdas, el máximo admitido, rondarían los 3 s según la medida de L5. Cabe en el límite de 10 s. Falsos positivos: la columna sin nombre a la derecha ya se conservaba, y la consulta SQL se compone con identificadores y literales escapados.
