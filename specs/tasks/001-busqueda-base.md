# Tareas: 001 Búsqueda base

- **Spec:** [001 Búsqueda base](../001-busqueda-base.md)
- **Estado:** en curso

| ID | Tarea | Cumple | Depende de | Estado |
|---|---|---|---|---|
| T1 | Confirmar alojamiento, lenguaje, sector y documentos | - | - | hecha |
| T2 | Crear los documentos de prueba y las preguntas con respuesta conocida | C6 | T1 | hecha |
| T3 | Levantar Postgres con las extensiones de forma reproducible | - | T1 | hecha |
| T4 | Crear el esquema de clientes, colecciones, documentos y secciones, con aislamiento | C5 | T3 | hecha |
| T5 | Configurar la búsqueda en español, con y sin acentos | C1 | T3 | hecha |
| T6 | Implementar la búsqueda BM25 con coincidencia parcial de palabras | C3 | T4, T5 | hecha |
| T7 | Añadir tolerancia a errores de tipeo y combinar los rankings | C2 | T6 | hecha |
| T8 | Exponer `search` y `read` con límite de tokens | C4 | T7 | hecha |
| T9 | Automatizar la evaluación y medir las variantes A y B | C6 | T2, T8 | en curso: A medida; B, una pasada de 25 preguntas |
| T10 | Registrar aprendizajes y decisiones, y revisar la spec | - | T9 | pendiente |

## Verificación

- **T2:** cada pregunta indica la sección que la responde. Incluye preguntas sin respuesta en los documentos.
- **T3:** un entorno limpio arranca siguiendo solo lo documentado en `AGENTS.md`.
- **T4:** una prueba intenta leer datos de otro cliente y falla. Otra añade datos a un cliente y comprueba que el orden de resultados del otro no cambia.
- **T5 a T8:** cada criterio de la spec tiene al menos una prueba automática.
- **T9:** dos ejecuciones de la variante A con los mismos datos dan el mismo resultado. La B usa un agente, así que se repite varias veces y se informa de la variación.

## Notas

T2 y T3 pueden avanzar en paralelo, igual que T4 y T5.
