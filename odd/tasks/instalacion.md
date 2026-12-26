# Instalación sencilla

- **Estado:** cerrada, salvo T4
- **Rama:** `instalacion`

## Specs

- **S1.** Una persona nueva instala, añade documentos y conecta su agente con cuatro órdenes, sin editar archivos.
- **S2.** Las contraseñas se generan solas, solo las lee su dueño y nunca se reemplazan.
- **S3.** Se pueden listar, reemplazar y eliminar documentos desde la línea de órdenes.
- **S4.** La configuración para el agente solo contiene las credenciales de su cliente.
- **S5.** Cada error dice qué hacer.
- **S6.** El README explica qué es, cómo empezar, qué resultados hay y qué límites tiene, sin exagerar.

## Tasks

- [x] **T1** Paquete instalable y orden `docuparse` · S1, S2, S4, S5
- [x] **T2** `list` y `remove` · S3
- [x] **T3** README · S6
- [ ] **T4** Publicar en PyPI y ofrecer la imagen ya construida. Requiere autorización del usuario

## Log

- **L1** Petición original: "si hazlo", al orden aislar la lectura, Word e instalación. Eliminar documentos venía de la primera petición: "agregar, modificar, eliminar, actualizar, como aislar".
- **L2** Recorrido completo en un entorno nuevo, con otro contenedor y otra configuración: instalar, `start`, `add` de PDF, Word y Excel, `connect`, consultar por MCP solo con esa configuración, apagar, encender y eliminar. Los datos se conservan. La instalación tardó 17 s. No se midió la primera construcción de la imagen, porque ya había partes descargadas.
- **L3** Con `DOCUPARSE_DB_HOST` se puede usar una base en otro equipo, y entonces se exige cifrado. Solo se ha probado en local.
