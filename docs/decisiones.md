# Decisiones

Estados: `propuesta` (pendiente de confirmar), `aceptada`, `reemplazada`.

| # | Decisión | Estado | Motivo |
|---|---|---|---|
| 1 | PostgreSQL como único almacén | aceptada | Es la premisa del proyecto |
| 2 | Sin APIs de IA fuera del agente | aceptada | Es la premisa del proyecto |
| 3 | La memoria de búsquedas es la primera apuesta | reemplazada por 14 | Es la idea más diferenciadora y la más incierta |
| 4 | PostgreSQL 18 | aceptada | Compatible con las extensiones elegidas |
| 5 | `pg_textsearch` para BM25 | aceptada | El ranking nativo no usa estadísticas globales. Licencia PostgreSQL. Con servidor propio se puede instalar |
| 6 | `pg_trgm`, `fuzzystrmatch`, `unaccent` y `ltree` | aceptada | Cubren errores de tipeo, acentos y jerarquía. Vienen con Postgres. `ltree` aún no se usa |
| 7 | Particionar por cliente | aceptada | Las estadísticas de `pg_textsearch` incluyen filas ocultas por RLS, pero son locales a cada partición |
| 8 | Docling para extraer documentos | reemplazada por 16 | Funciona en local y conserva la estructura |
| 9 | `pgvector` apagado por defecto | propuesta | Sin agente, los vectores ganan (17 de 17 frente a 12 de 17 en preguntas ajenas). Con agente, BM25 iguala esa cifra. Falta medir colecciones grandes |
| 10 | Servidor propio | aceptada | El usuario ya dispone de uno. El desarrollo es local; desplegar requiere su autorización expresa |
| 11 | Python | aceptada | Docling es una librería de Python |
| 12 | Evaluar con una tienda y una academia ficticias | aceptada | No hay documentos reales todavía, y el aislamiento necesita dos clientes |
| 13 | La lógica de búsqueda vive en SQL | aceptada | Es la premisa del proyecto, y cualquier lenguaje puede usarla |
| 14 | Leer documentos reales antes que la memoria | aceptada | El agente ya resuelve 17 de 17 preguntas de vocabulario sin memoria |
| 15 | Organic Driven Development (ODD) para el trabajo sustancial | aceptada | Un solo archivo por funcionalidad con specs, tareas y registro. Sin la copia en Engram, que no está instalado en este proyecto |
| 16 | `pypdfium2` y reglas propias para los PDF | aceptada | Recupera los 77 artículos de una ley real sin modelos de IA. Docling ligero ocupa 312 MB y necesita modelos para detectar títulos. Se reconsiderará para tablas y escaneos |
| 17 | Un rol de base de datos por cliente | aceptada | Un ajuste de sesión se puede cambiar; el rol con el que se entra, no |
| 18 | Licencia Apache-2.0 | aceptada | Permite uso comercial y protege frente a patentes, lo que facilita que otros adopten el proyecto |
| 19 | Las hojas de Excel se guardan como filas JSONB con el tipo de cada columna | aceptada | Cada archivo tiene columnas distintas y no conviene crear una tabla por hoja. El tipo permite sumar y comparar bien |
| 20 | Leer los archivos dentro de Bubblewrap | aceptada | Un archivo malicioso no alcanza las credenciales, la base ni la red. Si falta Bubblewrap no se lee nada, salvo con `DOCUPARSE_SANDBOX=off` |
| 21 | Una sola orden, `docuparse`, que gestiona la base en Podman o Docker | aceptada | Instalar Postgres con sus extensiones a mano es la mayor barrera para probar el proyecto |
| 22 | Familias de palabras y sinónimos de diccionarios abiertos | aceptada | Solo si llega una única frase: ahí sube de 13 a 15 las difíciles entre los 5 primeros. Con las varias frases que escribe un agente, empeoraba. Esos dos archivos conservan su licencia: CC BY-SA 3.0 y CC BY 3.0 |
| 23 | Lo aprendido se muestra como pista y nunca cambia el orden | aceptada | Mezclar ayudas en el orden empeoró las búsquedas del agente. Una pista se puede comprobar y borrar |
| 24 | El nombre es DocuParse | aceptada | Lo decide el usuario el 2026-12-27, sabiendo que se parece a Docparser, un producto del mismo rubro |
