# 001 Búsqueda base

- **Estado:** brote
- **Depende de:** ninguna
- **Tareas:** [tasks/001](tasks/001-busqueda-base.md)

## Problema

Hace falta un buscador sin IA que sirva de base al agente y de referencia para medir cualquier mejora.

## Comportamiento esperado

El agente envía una o varias consultas y recibe secciones ordenadas por relevancia, sin el texto completo. Después lee solo las que elige.

- `search(queries, filters, max_tokens)`: ID, ruta, fragmento y tamaño de cada sección.
- `read(section_id, max_tokens)`: contenido de una sección con su ubicación en la fuente.

## Criterios de aceptación

- [ ] **C1.** "administración" y "administracion" devuelven los mismos resultados.
- [ ] **C2.** Un código o nombre con un error de tipeo encuentra su sección.
- [ ] **C3.** Una pregunta natural devuelve resultados aunque no coincidan todas sus palabras.
- [ ] **C4.** Ninguna respuesta supera `max_tokens`, e indica si omitió contenido.
- [ ] **C5.** Un cliente nunca recibe secciones de otro, y añadir datos a uno no altera el orden de resultados de otro.
- [ ] **C6.** Existe una evaluación repetible con preguntas y respuestas conocidas.

## Fuera de alcance

Extracción de archivos, memoria, vectores y consultas sobre tablas.

## Preguntas abiertas

- ¿Cómo se cuentan los tokens sin depender de un modelo concreto?
- ¿Qué tamaño de sección funciona mejor?
- ¿Cuántas preguntas necesita la evaluación para distinguir una mejora real del ruido?

## Aprendizajes

- **2026-12-26:** la evaluación tiene 64 preguntas sobre 74 secciones de dos clientes ficticios (una tienda y una academia). Las 17 de tipo `vocabulario` no comparten ninguna raíz con su respuesta, así que BM25 solo no puede resolverlas por la vía directa.
- **Límite conocido:** los documentos y las preguntas tienen el mismo autor y son pocos y cortos. Sirven para comparar variantes durante el desarrollo, no para afirmar que el sistema funciona con documentos reales.
