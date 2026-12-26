# Lectura aislada de archivos

- **Estado:** cerrada
- **Rama:** `lectura-aislada`

## Specs

- **S1.** Los archivos se abren en un proceso aparte que no puede leer las credenciales, conectarse a la base ni a la red, ni escribir en el disco.
- **S2.** Si no se puede aislar, no se lee el archivo. Quien confíe en sus archivos puede desactivarlo de forma explícita.
- **S3.** Un archivo que agota el tiempo o la memoria se rechaza con un mensaje, sin afectar a los demás.
- **S4.** Lo que devuelve el proceso aislado se valida: es tan poco fiable como el archivo.
- **S5.** El resultado es idéntico al de leer sin aislar.

## Tasks

- [x] **T1** Ejecutar los lectores dentro de Bubblewrap · S1, S2, S3
- [x] **T2** Validar la respuesta · S4, S5

## Log

- **L1** Petición original: "si hazlo", al orden aislar la lectura, Word e instalación. El riesgo lo señaló la revisión del PR #2: un PDF malicioso que explotara `pypdfium2` tendría acceso de administrador a la base.
- **L2** Se elige Bubblewrap: es el aislador de Flatpak, está en los repositorios de las distribuciones y no necesita permisos de administrador. Landlock no exige instalar nada, pero no corta toda la red.
- **L3** Comprobado desde dentro: no se ven `.env`, el proyecto, la carpeta personal ni `/etc`; no hay conexión con la base ni con internet; no se puede escribir; y el entorno llega vacío. Es una prueba de la suite.
- **L4** La prueba de resultado idéntico evitó un error: aislado, ningún Excel se podía abrir, porque `openpyxl` mira la extensión del nombre.
- **L5** Costo: menos de 0,1 s por archivo. La ley tarda 0,63 s en total.
- **L6** Límites por archivo: 120 s, 3 GB de memoria y 100 MB de respuesta. Un fallo del núcleo de Linux o de Bubblewrap seguiría siendo un riesgo; para un servicio abierto al público convendría además una máquina virtual.
- **L7** Revisión del PR #6. Corregido, con prueba: enlaces simbólicos que llevaban a otro archivo, procesos que se multiplicaban, celdas imposibles en la respuesta, nombres de archivo con códigos de terminal y clientes vacíos tras un fallo. Se acepta: dentro se ve `/usr`, donde no debe haber secretos; las funciones `read_pdf` y similares leen sin aislar y solo las usa el proceso aislado.
