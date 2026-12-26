# Word

- **Estado:** cerrada
- **Rama:** `word`

## Specs

- **S1.** El documento se divide por estilos de título si los tiene; si no, por artículos o cláusulas; si no, por los párrafos cortos en negrita.
- **S2.** La numeración automática se calcula y aparece en el texto, porque los contratos se citan por ella ("cláusula 4.2").
- **S3.** Los contratos se dividen por cláusulas, también en PDF.
- **S4.** No se pierde texto visible: tablas, recuadros, notas al pie y texto insertado. Lo eliminado con control de cambios no reaparece, y se avisa.
- **S5.** Sin ningún título, el texto se corta entre párrafos en partes manejables.
- **S6.** Los `.doc` y `.xls` antiguos se rechazan explicando cómo convertirlos.

**Fuera de alcance:** encabezados y pies de página, imágenes, comentarios y tablas de Word como datos calculables.

## Tasks

- [x] **T1** Lector de Word · S1, S2, S4, S5, S6
- [x] **T2** Cláusulas de contrato · S3
- [x] **T3** Probar con un Word oficial

## Log

- **L1** Petición original: "si hazlo", al orden aislar la lectura, Word e instalación.
- **L2** Los dos Word oficiales probados, una guía de igualdadgenero.gob.ec y un formato de la UPSE, no usan ningún estilo de título. Depender de ellos los habría dejado en un solo bloque.
- **L3** El formato de la UPSE mezcla números automáticos con otros escritos a mano. Los calculados coinciden con los escritos ("6.1", "viene de 5.1") tras aplicar una regla de Word: mostrar "2.3" ya gasta el 2.
- **L4** Un título sin texto debajo se pierde si nadie lo guarda. Ahora forma su propia sección, también en PDF.
- **L5** Las cláusulas se probaron con textos inventados. Falta un contrato real.
