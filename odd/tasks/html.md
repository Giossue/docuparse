# Páginas HTML guardadas

- **Estado:** verificado
- **Rama:** `feat/read-saved-html`

## Specs

- **S1.** `docuparse add` acepta páginas `.html` y `.htm` guardadas, con su codificación declarada.
- **S2.** Los encabezados HTML forman las secciones. Sin encabezados, las leyes se dividen por artículos.
- **S3.** El lector conserva las filas de tablas como texto y omite menús, scripts, estilos y elementos ocultos.
- **S4.** El lector usa el proceso aislado existente y no descarga recursos.

## Tasks

- [x] **T1** Registrar el lector y verificar una ley, un artículo y una tabla · S1–S4

## Log

- **L1** [Petición #22](https://github.com/Giossue/docuparse/issues/22): “Many regulations and manuals are only published as web pages. `docuparse add page.html` should work with a saved page.”
- **L2** En la rama base fallaron los cuatro casos nuevos porque el lector no reconocía HTML.
- **L3** En Ubuntu 24.04 pasaron 364 pruebas con Bubblewrap, PostgreSQL 18 y `pg_textsearch` 1.7.0. La orden `docuparse add` guardó dos secciones de una página de prueba y `docuparse list` mostró el documento.
- **L4** Tras fusionar el PR #27, otros elementos ocultos sin etiqueta de cierre aún hacían perder el texto siguiente: el último de una lista, filas y celdas de tabla y definiciones. Fallaron 13 casos nuevos y ahora pasan. Lo que está dentro de algo oculto sigue sin guardarse.
