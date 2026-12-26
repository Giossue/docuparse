# Mapa de documentos y fechas

- **Estado:** cerrada
- **Rama:** `mapa-de-documentos`

## Specs

- **S1.** `list_documents` muestra qué documentos hay, con título, colección, fecha y tamaño, sin leer su contenido.
- **S2.** `outline` muestra el índice de un documento, con el tamaño y las páginas de cada sección, para leer solo lo necesario.
- **S3.** Ambas respetan `max_tokens` y permiten continuar donde se cortaron, sin perder ni repetir entradas.
- **S4.** Cada documento puede llevar su fecha. Se indica al añadirlo; no se adivina a partir del archivo.
- **S5.** `search`, `read` y `list_documents` muestran esa fecha, y el agente sabe que puede existir una versión posterior.
- **S6.** Cambiar solo la fecha no crea otra versión ni cambia los identificadores de las secciones.

## Tasks

- [x] **T1** Fecha en la base, la ingesta y el comando · S4, S6
- [x] **T2** Fecha en las herramientas · S5
- [x] **T3** `list_documents` y `outline` · S1, S2, S3

## Log

- **L1** Petición original: "como hacer que el agente vea en primero una lista de lo que hay antes de leer todo y agotar su contexto". Retomada con: "si", al orden fecha, mapa y Excel.
- **L2** La fecha surge de una prueba: el PDF oficial de la ley es de 2021 y, según una fuente secundaria, su artículo 43 se reformó en 2026. Nada se lo advertía al agente.
- **L3** El índice completo de la ley (100 secciones) ocupa 2.661 tokens estimados; leerla entera, 46.037.
- **L4** Algunas pruebas confirmaban sus datos sin querer: si `put_document` era la primera operación, su transacción era la exterior. Ahora la base de pruebas abre la suya antes, y la suite comprueba al final que no queda nada.
- **L5** El agente no se ha medido con estas herramientas ni con las nuevas instrucciones sobre fechas.
- **L6** Revisión del PR #4. Corregido: un contenido nuevo sin fecha heredaba la del anterior, que es justo el engaño que esta función quería evitar; cada respuesta se lee de una sola versión de los datos; la lista muestra la versión. Sin cambios: si un documento se reemplaza entre dos páginas de un índice, el agente puede notarlo por `version`. Falso positivo: el cursor de `outline` ya cuenta en el presupuesto, porque la respuesta recortada es la que se validó en el paso anterior.
