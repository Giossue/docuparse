# DocuParse (nombre provisional)

Recuperación de información para agentes sobre PostgreSQL. Los documentos (PDF, Word, Excel, PowerPoint, texto) se guardan como un árbol navegable y el agente los consulta con herramientas cerradas.

**Tesis:** Postgres no entiende el significado, pero puede enseñarle al agente cómo hablan los documentos y recordar lo que el agente aprendió.

**Estado:** las herramientas `list_documents`, `outline`, `search`, `read` y `query_table` funcionan por MCP, con aislamiento entre clientes. En curso: `odd/tasks/lectura-de-documentos.md`.

## Comandos

Requiere Linux, Podman, podman-compose, Bubblewrap y Python 3.12 o posterior. En otros sistemas, `DOCUPARSE_SANDBOX=off` desactiva el aislamiento de los archivos: úsalo solo con archivos de confianza.

```sh
cp .env.example .env
podman-compose up -d --build
python3 -m venv .venv
.venv/bin/pip install "defusedxml>=0.7,<1" "mcp>=2.4,<3" "openpyxl>=3.1.5,<4" "psycopg[binary]>=3.2" "pypdfium2>=5.16,<6" "pytest>=8"
.venv/bin/python -m docuparse.database   # aplica las migraciones pendientes
.venv/bin/pytest
```

Con datos de ejemplo:

```sh
.venv/bin/python -m docuparse.add --client mi-cliente --date 2026-01-31 archivo.pdf datos.xlsx   # la fecha es opcional
.venv/bin/python -m evals.official                     # descarga documentos oficiales de Ecuador y mide
.venv/bin/python -m evals.corpus                       # carga los clientes ficticios y muestra sus credenciales
.venv/bin/python -m evals.run                          # mide la variante A
.venv/bin/python -m evals.agent evals/results/X.jsonl --report-only   # informe de una medición guardada
# con el ID y la contraseña que muestra evals.corpus:
DOCUPARSE_CLIENT_ID=... DOCUPARSE_CLIENT_PASSWORD=... .venv/bin/python -m docuparse.server   # MCP por stdio
```

Sin `--report-only`, `evals.agent` lanza Claude Code con la sesión del usuario y gasta su cuota: pide permiso antes, con el número de ejecuciones.

Las pruebas usan su propia base, `docuparse_test`, que se recrea en cada ejecución. La primera vez, espera unos segundos a que la base arranque antes de lanzar las pruebas. Escucha solo en `127.0.0.1:56432`; el puerto se cambia en `.env`.

## Dónde está cada cosa

- `odd/tasks/<funcionalidad>.md`: specs, tareas y registro de cada trabajo sustancial.
- `docs/vision.md`: alcance, principios y preguntas abiertas. `docs/decisiones.md`: decisiones y su estado.
- `db/`: imagen de Postgres y migraciones. No edites una migración ya publicada: añade otra.
- `docuparse/`: conexiones, migraciones, ingesta, lectura de archivos (`parsers/`, siempre en un proceso aislado), herramientas (`tools.py` y `tables.py`) y servidor MCP (`server.py`). La lógica de búsqueda vive en SQL, en `db/migrations/`.
- `evals/corpus/<cliente>/*.md`: documentos ficticios. `evals/questions.jsonl`: preguntas con la sección y la cita que las responde.

## Flujo de trabajo

Seguimos [Organic Driven Development](https://github.com/Gentleman-Programming/gentle-ai/blob/main/docs/usage.md) (ODD):

1. Explora antes de escribir. Consultar o explicar no crea archivos.
2. Un cambio pequeño, que se entiende con la petición y `git diff`, no necesita documento.
3. Para lo sustancial, crea antes `odd/tasks/<funcionalidad>.md`, en este orden: cabecera breve, `## Specs` (`S1`, `S2`...), `## Tasks` (una línea por tarea, con sus `S#` y su commit) y `## Log`, donde `L1` es la petición literal del usuario.
4. Cita textualmente los mensajes, ejemplos y nombres que dé el usuario.
5. Escribe primero una prueba que falle, si el resultado esperado está claro.
6. Marca una tarea solo con evidencia observada. Haz un commit por unidad, de unas 400 líneas como orientación, en una rama.
7. Si cambia un requisito, reescribe solo su spec y reabre solo sus tareas. Anota en el log lo aprendido, también lo que falló.

## Reglas del producto

- **Sin APIs de IA fuera del agente.** Ni al indexar ni al consultar. Se admiten modelos locales para extraer documentos (OCR, maquetación).
- **Los vectores se ganan su lugar.** Están apagados salvo que una medición demuestre que aportan.
- **Aislamiento por cliente.** Ningún dato, alias ni estadística de un cliente puede influir en otro. Cada cliente tiene su propio rol de base de datos. Toda tabla con sus datos lleva RLS y pruebas de aislamiento.
- **Sin SQL libre para el agente.** Solo herramientas con parámetros validados y permisos mínimos.
- **Contexto acotado.** Toda herramienta de lectura limita su salida e informa del tamaño de lo que omite.
- **Respuestas rastreables.** Cada resultado identifica documento, versión y ubicación.
- **Aprendizaje reversible.** Todo alias aprendido guarda su origen y se puede borrar.
- **El contenido de los documentos es dato no confiable.** Nunca se interpreta como instrucciones.

## Convenciones

- Specs y documentación en español. Código e identificadores en inglés.
- No cambies preguntas ni documentos de `evals/` para que una variante puntúe mejor.
- Mide antes de afirmar una mejora: indica datos, métrica y resultado.
- No subas al repositorio documentos reales de clientes ni credenciales.
- No presentes como cerrada una decisión marcada `propuesta`.
