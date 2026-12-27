# MVP

- **Estado:** cerrada
- **Ramas:** una por tarea

Cualquier persona con Linux puede instalarlo, añadir los documentos de su negocio y preguntarle a un agente, sin ayuda y sin sorpresas.

## Specs

- **S1.** Lee lo que un negocio tiene: PDF, Word, Excel, PowerPoint, CSV, texto y Markdown. Se puede añadir una carpeta entera.
- **S2.** Lo que no puede leer lo dice, archivo por archivo, y sigue con el resto.
- **S3.** Buscar tarda menos de 0,1 s con 100.000 palabras distintas, y menos de 0,3 s si hay varias erratas.
- **S4.** Reemplazar documentos deja la búsqueda igual que si se hubieran añadido por primera vez.
- **S5.** Se puede borrar un cliente entero, con su acceso.
- **S6.** Se prueba con documentos reales de internet de cuatro sectores: tienda, derecho, salud y educación. Las preguntas y respuestas se fijan antes de medir.
- **S7.** Siguiendo solo el README, en un entorno limpio, se llega a una respuesta por MCP.
- **S8.** El README dice qué hace, qué no hace y con qué se midió.

**Fuera de alcance:** OCR, `.doc` y `.xls` antiguos, interfaz web, publicar en PyPI y desplegar en un servidor.

## Tasks

- [x] **T1** Erratas más rápidas · S3
- [x] **T2** Limpieza al añadir y borrar · S4
- [x] **T3** PowerPoint, CSV, texto y Markdown · S1, S2
- [x] **T4** Carpetas y borrado de un cliente · S1, S2, S5
- [x] **T5** Documentos reales de cuatro sectores, y arreglar lo que fallen los lectores · S6
- [x] **T6** Instalación limpia de principio a fin · S7
- [x] **T7** Documentación final · S8
- [x] **T8** Medir con el agente, 24 ejecuciones, y probarlo en Claude Code · S6, S7

## Log

- **L1** Petición original: "hazlo, y no, consigue cualquier cosa en internet, quiero que ahora ya sabiendo la idea, termines un MVP, loopea hasta conseguirlo".
- **L2** Erratas con 103.260 palabras distintas: una pregunta con una errata pasa de 243 a 64 ms, y con tres, de 879 a 184 ms. En 160 erratas inventadas, las correcciones son idénticas.
- **L3** Al reemplazar una tienda entera 8 veces, 2 de 50 preguntas cambiaban de puesto, porque BM25 seguía contando las secciones borradas. `VACUUM` parecía bastar, pero una prueba mostró que las puntuaciones seguían distintas. Ahora, al terminar de añadir o borrar, se reconstruye el índice de ese cliente sin bloquear las búsquedas: 1,4 s con 18.000 secciones.
- **L4** PowerPoint se lee sin librerías nuevas: título, texto, tablas, SmartArt y notas del orador. En CSV, los números y fechas se convierten solo si toda la columna coincide; "1.234" y "5.678" se quedan como texto, porque no se sabe si son miles o decimales.
- **L5** Se leyeron 25 archivos públicos reales: ministerios de Salud, Trabajo y Producción, SERCOP, Zenodo y datosabiertos.gob.ec. Lo que descubrieron, ya corregido:
  - La guía de hipertensión del MSP quedaba con toda su parte clínica en una sola sección de 47.713 letras: sus títulos son negritas del mismo tamaño que el texto. Ahora los reconoce: de 17 a 75 secciones.
  - Las secciones de más de 8.000 letras se parten y dicen qué parte son.
  - Un acuerdo ministerial en Word era un escaneo pegado como imágenes, y se añadía casi vacío sin avisar. Ahora avisa.
  - Muchas diapositivas no marcan su título. Se toma el primer texto corto que no se repita en las demás.
  - Un `.csv` de datosabiertos.gob.ec era un Excel con otro nombre. Ahora el error lo dice.
- **L6** `evals/real`: 10 documentos de cuatro negocios y 24 preguntas, con las respuestas fijadas antes de medir. Búsqueda sola: 17 de 20 entre los 5 primeros. Las cuentas de precios se calcularon aparte, sin usar nuestros lectores.
- **L7** Con los títulos en negrita y las secciones partidas, `evals.replay` queda en 73 de 83 entre los 5 primeros, antes 74, con el mismo MRR (0,78).
- **L8** Instalación limpia desde GitHub, solo con el README: otro entorno, otra configuración y otro contenedor. De cero a consultar por MCP, 18 s, con la imagen base de Postgres ya descargada. Se añadió una carpeta con seis formatos y un archivo ilegible, se buscó, se filtró un CSV, se enseñó una palabra, se apagó y encendió sin perder nada, y se borró el cliente.
- **L9** Sin copia de seguridad propia: el README lo dice. Los documentos se pueden volver a añadir; solo se perderían las palabras aprendidas.
- **L10** `pip install --upgrade` desde GitHub no actualiza si el número de versión no cambia. Comprobado; el README usa `--force-reinstall`, que sí lo hace.
- **L11** 2026-12-27, el usuario autoriza las 24 ejecuciones ("Hazlo"). Claude Sonnet 5.6, una pasada: **23 de 24** según la clave y 24 tras revisarlas a mano. En R21 la respuesta es correcta, pero cita otra sección que también lo dice ("Esa crítica no tiene nota"). Acertó las tres cuentas de precios y dijo que no había respuesta en las cuatro que no la tienen, incluido el precio en blanco del modelo de contrato. Media: 7 s y 16.600 tokens de entrada. Resultados en `evals/results/2026-12-27-agent-real.jsonl`.
- **L12** Prueba en Claude Code normal, sin instrucciones especiales, en una carpeta con el `.mcp.json` que da `connect` y sin tocar la configuración del usuario: 4 preguntas más. Explicó qué documentos había, comparó el precio de dos tablas distintas, aprendió "el Quichi" cuando se le dijo que es el Quicentro Shopping y, en otra sesión, lo entendió.
- **L13** Límites: pocas preguntas, escritas por nosotros con los documentos delante, y colecciones de 2 a 4 documentos por negocio.
