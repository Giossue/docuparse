# DocuParse

[Read it in English](README.md)

Búsqueda de documentos para agentes de IA sobre PostgreSQL, **sin APIs de embeddings**.

Añades tus PDF, Word, Excel, PowerPoint, CSV, textos y páginas HTML guardadas, y un agente como Claude Code los consulta por [MCP](https://modelcontextprotocol.io): ve qué hay, busca, lee solo las secciones que necesita, calcula sobre las tablas y cita documento, ruta y página.

> **Estado: primera versión usable (MVP).** Está probado con documentos reales de salud, derecho, comercio y docencia, pero con pocos de cada uno. No lo uses como única fuente para decisiones legales, médicas o económicas.

## Empezar

Necesitas Linux, Python 3.12 o posterior, [Podman](https://podman.io) o Docker, y [Bubblewrap](https://github.com/containers/bubblewrap) (paquete `bubblewrap` en la mayoría de distribuciones).

```sh
python3 -m venv ~/docuparse && . ~/docuparse/bin/activate
pip install git+https://github.com/Giossue/docuparse

docuparse start
docuparse add --client mi-empresa mis-documentos/
docuparse connect mi-empresa
```

`start` prepara la base de datos; la primera vez tarda unos minutos. `add` acepta archivos o carpetas, y dice qué no pudo leer. `connect` muestra la configuración que debes pegar en tu agente.

En Claude Code basta con guardarla en la carpeta donde lo uses. Contiene una contraseña: no la subas a un repositorio.

```sh
docuparse connect mi-empresa > .mcp.json
```

La primera vez, Claude Code te pedirá que apruebes el servidor.

Después, pregúntale con normalidad: *"¿con cuántos días de aviso puedo terminar el contrato?"*.

## Qué archivos lee

| Archivo | Cómo lo guarda |
|---|---|
| PDF con texto, Word (`.docx`) | Por artículos, cláusulas o títulos, con la página si es PDF |
| PowerPoint (`.pptx`) | Una sección por diapositiva, con tablas y notas del orador |
| Excel (`.xlsx`) y CSV | Como tablas: el agente puede filtrar, sumar y promediar |
| Texto y Markdown | Por títulos o artículos |
| HTML guardado (`.html`, `.htm`) | Por títulos o artículos. Las tablas se guardan como texto. Se omiten los scripts y las hojas de estilo. |

## Comandos

| Comando | Qué hace |
|---|---|
| `docuparse add --client X archivo...` | Añade archivos o carpetas enteras, o reemplaza los que tengan el mismo nombre. `--date 2026-01-31` guarda la fecha del documento |
| `docuparse list [--client X]` | Muestra los clientes, o los documentos de uno |
| `docuparse remove --client X nombre...` | Elimina documentos. Con `--all`, el cliente entero |
| `docuparse connect X` | Muestra la configuración para conectar un agente a ese cliente. Con `--learn`, puede aprender palabras |
| `docuparse memory X` | Muestra las palabras que aprendió |
| `docuparse forget --client X 3` | Borra la palabra aprendida número 3 |
| `docuparse stop` | Apaga la base sin borrar nada |

Un *cliente* es un espacio aislado: una empresa, un departamento o un proyecto. Un agente solo ve los documentos del suyo.

Las contraseñas se crean solas en `~/.config/docuparse/env`. **Guarda una copia:** sin ese archivo no podrás abrir tus datos. Conserva también tus documentos originales, porque DocuParse no hace copias de seguridad.

Para actualizar:

```sh
pip install --force-reinstall git+https://github.com/Giossue/docuparse
docuparse start
```

## Qué puede hacer el agente

| Herramienta | Para qué |
|---|---|
| `list_documents` | Ver qué documentos hay, con su fecha y tamaño |
| `outline` | Ver el índice de un documento sin leerlo |
| `search` | Buscar secciones por sus palabras, con tolerancia a erratas y acentos |
| `read` | Leer una sección |
| `query_table` | Filtrar, ordenar, sumar y agrupar una hoja de Excel |

Todas son de solo lectura y respetan un límite de tokens.

Si lo conectas con `--learn`, tiene además `remember`: guarda las palabras propias de tu negocio. Si alguien explica que "la hoja rosa" es la nota de crédito, la próxima búsqueda ya lo sabe. No lo uses en un agente que atienda al público: podrían enseñarle cosas falsas.

## Cómo funciona

- **Los documentos se dividen por su estructura:** artículos de una ley, cláusulas de un contrato, títulos de un manual u hojas de cálculo. Se hace con reglas, sin modelos de IA.
- **La búsqueda es BM25 dentro de Postgres**, con [`pg_textsearch`](https://github.com/timescale/pg_textsearch), adaptada al español: si recibe una sola frase, busca también las otras formas de cada palabra y sus sinónimos, con diccionarios abiertos.
- **El significado lo pone el agente:** prueba varias formas de decir lo mismo y reformula con lo que encuentra.

## Resultados

Con documentos públicos: leyes de Ecuador, datos del INEC y del Ministerio de Agricultura, una guía médica, modelos de contrato y material docente. Agente: Claude Sonnet 5.6, una sola pasada.

| Preguntas | DocuParse: BM25 + agente | Vectores de OpenAI, sin agente |
|---|---|---|
| Publicadas por consultoras ecuatorianas (17) | 17 | 17 |
| Escritas por nosotros (20) | 19 | 19 |
| Difíciles, sobre cuatro leyes parecidas (20) | 20 | 18 de 18 con respuesta |
| Sobre 10 documentos reales de cuatro negocios (24) | 23 según la clave; 24 tras revisarlas a mano | No medido |
| Sobre una hoja de Excel (11) | 6 según la clave; 10 tras revisarlas a mano | 10 |

El agente es parte del sistema, no un añadido: sin él, BM25 encuentra 12 de las 17 publicadas. Lo que cierra la diferencia es que prueba varias formas de preguntar. A los vectores (`text-embedding-3-large`) solo se les pidió dejar la sección correcta entre las 5 primeras; al agente, además, responder. No hemos medido vectores con agente ni colecciones grandes.

Con palabras internas que ningún modelo puede adivinar, el agente respondió 0 de 8 preguntas antes de que alguien se las explicara y 8 de 8 después. Se escribieron para probar la memoria, así que no miden cuánto ganaría un negocio real.

Cuenta como acierto citar una sección correcta. En las de Excel también debe coincidir la cifra: en cuatro, el agente usó datos más recientes que nuestra clave. El detalle, con los fallos, está en [`odd/tasks/`](odd/tasks), y se puede repetir con `evals/`.

## Límites conocidos

- No lee documentos escaneados (OCR), ni los formatos antiguos `.doc`, `.xls` y `.ppt`.
- Las tablas de PDF, Word y PowerPoint se guardan como texto; solo las de Excel y CSV se pueden calcular.
- Responde con lo que dicen tus documentos. Si están desactualizados, la respuesta también.

## Seguridad

- Cada cliente tiene su propio usuario de base de datos, sin acceso a los demás. No puede cambiar documentos; solo añadir palabras aprendidas si lo conectas con `--learn`.
- Los archivos se abren en un proceso aislado, sin red ni acceso a tus carpetas o contraseñas.
- La base solo escucha en tu equipo.
- Lo que el agente lee se envía al proveedor de su modelo, como en cualquier conversación.

## Colaborar

Para colaborar, en español o en inglés, mira [`CONTRIBUTING.md`](CONTRIBUTING.md). Las reglas completas del código están en [`AGENTS.md`](AGENTS.md). La visión y las decisiones, en [`docs/`](docs).

## Licencia

[Apache-2.0](LICENSE), salvo dos archivos con datos de diccionarios, en `docuparse/migrations/`:

- `016_word_families.sql`, de [MorphyNet](https://github.com/kbatsuren/MorphyNet): CC BY-SA 3.0.
- `017_synonyms.sql`, del WordNet español ([MCR 3.0](http://adimen.si.ehu.es/web/MCR/)): CC BY 3.0.
