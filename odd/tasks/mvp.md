# MVP

- **Estado:** en curso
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
- [ ] **T5** Documentos reales de cuatro sectores, y arreglar lo que fallen los lectores · S6
- [ ] **T6** Instalación limpia de principio a fin · S7
- [ ] **T7** Documentación final · S8
- [ ] **T8** Medir con el agente. Requiere autorización, con el número de ejecuciones · S6

## Log

- **L1** Petición original: "hazlo, y no, consigue cualquier cosa en internet, quiero que ahora ya sabiendo la idea, termines un MVP, loopea hasta conseguirlo".
- **L2** Erratas con 103.260 palabras distintas: una pregunta con una errata pasa de 243 a 64 ms, y con tres, de 879 a 184 ms. En 160 erratas inventadas, las correcciones son idénticas.
- **L3** Al reemplazar una tienda entera 8 veces, 2 de 50 preguntas cambiaban de puesto, porque BM25 seguía contando las secciones borradas. `VACUUM` parecía bastar, pero una prueba mostró que las puntuaciones seguían distintas. Ahora, al terminar de añadir o borrar, se reconstruye el índice de ese cliente sin bloquear las búsquedas: 1,4 s con 18.000 secciones.
- **L4** PowerPoint se lee sin librerías nuevas: título, texto, tablas, SmartArt y notas del orador. En CSV, los números y fechas se convierten solo si toda la columna coincide; "1.234" y "5.678" se quedan como texto, porque no se sabe si son miles o decimales.
