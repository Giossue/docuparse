# DocuParse (nombre provisional)

Recuperación de información para agentes sobre PostgreSQL. Los documentos (PDF, Word, Excel, PowerPoint, texto) se guardan como un árbol navegable y el agente los consulta con herramientas cerradas.

**Tesis:** Postgres no entiende el significado, pero puede enseñarle al agente cómo hablan los documentos y recordar lo que el agente aprendió.

**Estado:** las herramientas `search` y `read` funcionan por MCP, con aislamiento entre clientes. Lo siguiente está en `specs/tasks/001-busqueda-base.md`.

## Comandos

Requiere Podman, podman-compose y Python 3.12 o posterior.

```sh
cp .env.example .env
podman-compose up -d --build
python3 -m venv .venv
.venv/bin/pip install "mcp>=2.4,<3" "psycopg[binary]>=3.2" "pytest>=8"
.venv/bin/python -m docuparse.database   # aplica las migraciones pendientes
.venv/bin/pytest
```

Con datos de ejemplo:

```sh
.venv/bin/python -m evals.corpus                       # carga los clientes ficticios y muestra sus ID
.venv/bin/python -m evals.run                          # mide la variante A
.venv/bin/python -m evals.agent evals/results/X.jsonl --report-only   # informe de una medición guardada
DOCUPARSE_CLIENT_ID=2 .venv/bin/python -m docuparse.server   # servidor MCP por stdio para un cliente
```

Sin `--report-only`, `evals.agent` lanza Claude Code con la sesión del usuario y gasta su cuota: pide permiso antes, con el número de ejecuciones.

Las pruebas usan su propia base, `docuparse_test`, que se recrea en cada ejecución. La primera vez, espera unos segundos a que la base arranque antes de lanzar las pruebas. Escucha solo en `127.0.0.1:56432`; el puerto se cambia en `.env`.

## Dónde está cada cosa

- `specs/README.md`: cómo nacen, crecen y se retiran las specs. Léelo antes de crear o cambiar una.
- `specs/000-vision.md`: alcance, principios y preguntas abiertas.
- `specs/NNN-nombre.md`: una capacidad por archivo.
- `specs/tasks/NNN-nombre.md`: tareas de cada spec, con su estado y verificación.
- `specs/decisiones.md`: decisiones y su estado.
- `db/`: imagen de Postgres y migraciones. No edites una migración ya publicada: añade otra.
- `docuparse/`: conexiones, migraciones, ingesta, herramientas (`tools.py`) y servidor MCP (`server.py`). La lógica de búsqueda vive en SQL, en `db/migrations/`.
- `evals/corpus/<cliente>/*.md`: documentos ficticios. `evals/questions.jsonl`: preguntas con la sección y la cita que las responde.

## Flujo de trabajo

1. Lee la spec de la capacidad que vas a tocar. Si no existe, crea una semilla con `specs/_plantilla.md`.
2. No implementes una spec en estado `semilla`. Primero debe tener criterios comprobables y pasar a `brote` con el visto bueno del usuario.
3. Trabaja desde `specs/tasks/`: toma la primera tarea sin dependencias pendientes y actualiza su estado.
4. Implementa lo mínimo que cumpla los criterios, con pruebas.
5. Si el código contradice la spec, para y decide cuál está mal. Actualiza ambos en el mismo cambio.
6. Anota lo aprendido en la spec, también los experimentos fallidos.

## Reglas del producto

- **Sin APIs de IA fuera del agente.** Ni al indexar ni al consultar. Se admiten modelos locales para extraer documentos (OCR, maquetación).
- **Los vectores se ganan su lugar.** Están apagados salvo que una medición demuestre que aportan.
- **Aislamiento por cliente.** Ningún dato, alias ni estadística de un cliente puede influir en otro. Toda tabla con datos de clientes lleva RLS y pruebas de aislamiento.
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
