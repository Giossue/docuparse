# Visión

## Problema

Los agentes que consultan documentos suelen depender de APIs de embeddings, gastar contexto leyendo de más y repetir los mismos errores de búsqueda. Además, tratan las hojas de cálculo como texto.

## Propuesta

Un sistema sobre PostgreSQL que:

1. Muestra al agente qué hay antes de que lea nada.
2. Explica por qué falla una búsqueda y qué vocabulario usan los documentos.
3. Recuerda qué búsquedas llevaron a cada sección.
4. Consulta las hojas de cálculo como datos y las relaciona con los documentos.
5. Comprueba que las citas existen en la fuente.

Está pensado para sectores distintos (tiendas, consultoras, abogados, médicos, profesores). El núcleo es genérico, pero se valida primero con un solo sector.

## Capacidades previstas

Cada una tendrá su archivo en `odd/tasks/` cuando le llegue el turno.

- Ingesta de documentos y actualización por sección
- Mapa de colecciones y documentos
- Vocabulario del corpus y fallos explicados
- Enriquecimiento perezoso: el agente anota lo que lee
- Consulta de tablas y puente con los documentos
- Verificación de citas

## Hipótesis principal

BM25 + agente + memoria puede igualar a BM25 + vectores + agente en preguntas nuevas, sin APIs de embeddings.

Se comparan estas variantes con las mismas preguntas:

| Variante | Composición |
|---|---|
| A | BM25 |
| B | A + agente |
| C | B + vocabulario y fallos explicados |
| D | C + memoria |
| E | BM25 + vectores + agente |

Se miden aciertos, tokens y latencia. Si D no alcanza a E, se reconsideran los vectores.

## Preguntas abiertas

- ¿Con qué documentos reales se validará? Se empieza con una tienda y una academia ficticias.
- ¿Qué sistema, arquitectura y versión de Postgres tiene el servidor propio?
- ¿Cuál será el nombre definitivo? "DocuParse" se parece a Docparser, un producto del mismo rubro.
