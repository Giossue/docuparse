# Lectura aislada de archivos

- **Estado:** en curso
- **Rama:** `lectura-aislada`

## Specs

- **S1.** Los archivos se abren en un proceso aparte que no puede leer las credenciales, conectarse a la base ni a la red, ni escribir en el disco.
- **S2.** Si no se puede aislar, no se lee el archivo. Quien confíe en sus archivos puede desactivarlo de forma explícita.
- **S3.** Un archivo que agota el tiempo o la memoria se rechaza con un mensaje, sin afectar a los demás.
- **S4.** Lo que devuelve el proceso aislado se valida: es tan poco fiable como el archivo.
- **S5.** El resultado es idéntico al de leer sin aislar.

## Tasks

- [ ] **T1** Ejecutar los lectores dentro de Bubblewrap · S1, S2, S3
- [ ] **T2** Validar la respuesta · S4, S5

## Log

- **L1** Petición original: "si hazlo", al orden aislar la lectura, Word e instalación. El riesgo lo señaló la revisión del PR #2: un PDF malicioso que explotara `pypdfium2` tendría acceso de administrador a la base.
- **L2** Se elige Bubblewrap: es el aislador de Flatpak, está en los repositorios de las distribuciones y no necesita permisos de administrador. Landlock no exige instalar nada, pero no corta toda la red.
