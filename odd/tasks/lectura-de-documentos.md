# Lectura de documentos reales

- **Estado:** cerrada
- **Rama:** `lectura-de-documentos`

## Specs

- **S1.** Un PDF con texto se divide según su estructura: libros, títulos, capítulos y artículos en normas; tamaño de letra en los demás.
- **S2.** En la Ley Orgánica de Protección de Datos Personales de Ecuador se recuperan sus 77 artículos, cada uno en su sección, con su capítulo y sin duplicados. Incluye el 37, que el PDF oficial escribe "Ar. 37.-".
- **S3.** Los artículos de otras leyes citados en las reformas no se confunden con los propios.
- **S4.** Cabeceras, pies de página e índices no aparecen en el texto.
- **S5.** Si no hay estructura reconocible, se guarda una sección por página.
- **S6.** Cada sección conserva sus páginas, y `search` y `read` las muestran.
- **S7.** Un PDF escaneado, cifrado, dañado o demasiado grande se rechaza con un mensaje claro. El OCR queda fuera por ahora.
- **S8.** Leer documentos no usa modelos de IA ni servicios externos.
- **S9.** Las hojas de Excel se guardan como datos y el agente puede filtrarlas y sumarlas sin escribir SQL.
- **S10.** Un documento de Word se divide por sus estilos de título.
- **S11.** Las tablas de un PDF quedan en la sección donde aparecen en la página. En el boletín del INEC, la "Tabla 5" pertenece a la sección 3.4.

**Documentos de prueba:** ley (PDF, 40 páginas), boletín del IPC del INEC de noviembre de 2026 (PDF, 17 páginas) y canasta básica del INEC de octubre de 2026 (Excel). No se copian al repositorio: se descargan de su fuente oficial y se comprueba su huella.

## Tasks

- [x] **T1** Lector de PDF · S1, S3, S4, S5, S7, S8
- [x] **T2** Páginas en la base de datos y en las herramientas, y comando para añadir archivos · S6
- [x] **T3** Evaluación con los documentos oficiales · S2
- [x] **T4** Excel como datos consultables · S9 · ver `excel.md`
- [x] **T5** Word · S10 · ver `word.md`
- [x] **T6** Ordenar el texto por su posición en la página · S11

## Log

- **L1** Petición original: "1. ok. agarra algún documento del estado ecuatoriano para probar".
- **L2** Docling se descarta por ahora: su variante ligera ocupa 312 MB y la detección de títulos necesita modelos y PyTorch. `pypdfium2` lee la ley en menos de un segundo y expone el tamaño y el grosor de la letra.
- **L3** No apareció ningún Word oficial descargable en las búsquedas ni en la página de pliegos del SERCOP.
- **L4** 2026-12-26: el lector recupera los 77 artículos de la ley en unos 0,4 s, también el 37 ("Ar. 37.-"). `python -m evals.official` lo comprueba en cada ejecución.
- **L5** Variante A con 20 preguntas sobre los documentos oficiales: 14 en el top 5. Son 12 de 12 literales y naturales, 2 de 2 con errores de tipeo y 0 de 6 coloquiales ("hackearon a la empresa, ¿cuándo me tienen que avisar?"). Las coloquiales le tocan al agente, y aún no se han medido con él.
- **L6** Errores que solo aparecieron con documentos reales o al escribir las pruebas: símbolos matemáticos partidos que Postgres rechaza, un título que invadía el artículo siguiente y un filtro de cabeceras que borraba texto repetido en mitad de la página.
- **L7** La búsqueda corregida ya no se fusiona con la original, la sustituye. Fusionarlas contaba dos veces las palabras comunes y enterraba "portavilidad". Dar el mismo peso a ambas no bastó.
- **L8** Límites conocidos: las tablas de un PDF se guardan como texto corrido y los artículos muy largos ocupan una sola sección. `pypdfium2` procesa archivos ajenos en el mismo proceso que tiene acceso de administrador a la base: antes de aceptar archivos de terceros hay que aislarlo.
- **L9** 2026-12-26, variante B con los documentos oficiales: 19 de 20 respuestas correctas, 5 de 6 coloquiales, y se abstiene en 2 de 2. Una sola pasada con Claude Sonnet 5.6: 8,7 s, unos 13.000 tokens de entrada y 0,03 USD de media a precio de API. Datos en `evals/results/2026-12-26-agent-official.jsonl`.
- **L10** El fallo (E18, "¿dónde se puso más caro todo este mes?") encontró la sección correcta, pero no la tabla con las cifras por ciudad: el lector la había colocado en la 3.6. De ahí sale S11. "Este mes" también era ambiguo, porque el boletín es de noviembre.
- **L11** En 4 de las 20 respuestas la cita no coincide letra por letra con el texto, aunque el fragmento sí existe. En E01 y E19 el modelo reproduce casi todo el pasaje; el PDF contiene erratas como "ínteroperable". Una verificación de citas útil tendrá que tolerar diferencias pequeñas y señalarlas.
- **L12** 2026-12-26: las líneas se ordenan por su posición, columna a columna. La Tabla 5 queda en la 3.4 y la ley sale idéntica, sección por sección. Las tablas siguen siendo texto corrido.
