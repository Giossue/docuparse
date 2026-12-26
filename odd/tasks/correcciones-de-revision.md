# Correcciones de la revisión

- **Estado:** en curso
- **Rama:** `odd-y-revision`

## Specs

- **S1.** Quien tenga las credenciales de un cliente no puede leer datos de otro, tampoco cambiando ajustes de la sesión.
- **S2.** Una palabra muy larga en la consulta no provoca un error de base de datos.
- **S3.** Una sección sin texto se puede leer.
- **S4.** Si la búsqueda alcanza su tope de resultados, la respuesta lo dice.
- **S5.** El fragmento de un resultado hallado por corrección muestra la frase que coincide.
- **S6.** Las pruebas no pueden borrar una base que no sea de pruebas.
- **S7.** Dos actualizaciones simultáneas del vocabulario de un cliente no fallan.
- **S8.** Las pruebas de acentos y de fragmentos fallan si no hay resultados o si se devuelve otra frase.

**Descartado o aplazado**

- "Inyección SQL" en `database.py`: falso positivo. Solo ejecuta los archivos de migración del repositorio.
- Identificadores de sección estables, ingestas fuera de orden y altas simultáneas de un cliente: se tratarán al diseñar la actualización de documentos. Hoy solo escribe un proceso.
- Correcciones que no caben en la respuesta: exige consultas con decenas de erratas. Se acepta.
- Empates en el corte de 50 resultados: el orden sale del índice y es repetible con los mismos datos.

## Tasks

- [ ] **T1** Un rol de base de datos por cliente, sin ajuste de sesión · S1
- [ ] **T2** Resto de correcciones de búsqueda y lectura · S2, S3, S4, S5, S7
- [ ] **T3** Reforzar las pruebas · S6, S8

## Log

- **L1** Petición original: "Sí, hazlo esas dos cosas" (medir el agente y abrir y fusionar el PR). La revisión automática de Sourcery terminó después de fusionar el PR #1 y señaló 17 puntos.
