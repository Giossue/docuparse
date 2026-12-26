# Correcciones de la revisión

- **Estado:** cerrada (dos rondas)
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

- [x] **T1** Un rol de base de datos por cliente, sin ajuste de sesión · S1
- [x] **T2** Resto de correcciones de búsqueda y lectura · S2, S3, S4, S5, S7
- [x] **T3** Reforzar las pruebas · S6, S8

## Log

- **L1** Petición original: "Sí, hazlo esas dos cosas" (medir el agente y abrir y fusionar el PR). La revisión automática de Sourcery terminó después de fusionar el PR #1 y señaló 17 puntos.
- **L2** Prueba en vacío: "administración" no aparecía en ningún documento, así que su prueba comparaba dos listas vacías. Ahora usa un documento que la contiene.
- **L3** Evidencia: 131 pruebas. Quitar cada corrección de S1, S2, S5 o S7 hace fallar su prueba.
- **L4** Los roles de Postgres son comunes a todo el servidor: dos instalaciones en el mismo servidor compartirían los roles de sus clientes. Usa un servidor por instalación.
- **L5** Segunda ronda, PR #2: 29 avisos. Corregidos, con prueba: roles con el nombre de la base (sustituye a L4), documentos que se borraban al releer un PDF sin contenido, archivos que se pisaban por tener el mismo nombre, páginas sin texto que se perdían sin avisar, PDF dañados a mitad de lectura, títulos legales en minúsculas, anexos que reinician la numeración, cabeceras en documentos de dos páginas y `more` cuando no había más resultados.
- **L6** Aplazado: aislar el lector de PDF en un proceso sin acceso a la base (requisito antes de aceptar archivos de terceros) y las cargas fuera de orden. No se corrige: compatibilidad con servidores antiguos y bloqueos de migración, porque aún no hay instalaciones; ni ejecutar dos evaluaciones a la vez sobre el mismo archivo.
- **L7** Falsos positivos: "inyección SQL" en `clients.py`, que ya escapa identificadores y literales, y "inyección de comandos" en `evals/agent.py`, que no usa un intérprete. Los avisos sobre rutas de `AGENTS.md` se referían a `main`; este cambio ya las actualiza.
