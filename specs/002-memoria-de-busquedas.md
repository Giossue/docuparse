# 002 Memoria de búsquedas

- **Estado:** semilla
- **Depende de:** [001 Búsqueda base](001-busqueda-base.md)

## Problema

Cuando el usuario y el documento usan palabras distintas, el agente reformula hasta acertar. Ese aprendizaje se pierde y la siguiente sesión repite el esfuerzo.

## Comportamiento esperado

Si una búsqueda falla y el agente acaba citando una sección, la consulta original queda como candidata a alias de esa sección. Con suficientes confirmaciones, el alias influye en las búsquedas futuras de ese cliente.

Ejemplo: "devuelven la plata" termina asociado a "Políticas > Devoluciones > Plazos".

## Criterios de aceptación

- [ ] **C1.** Un alias confirmado mejora la posición de su sección en consultas parecidas, no solo idénticas.
- [ ] **C2.** Un alias sin confirmar no altera los resultados.
- [ ] **C3.** Un alias nunca pesa más que una coincidencia exacta en el título o el contenido.
- [ ] **C4.** Cada alias guarda origen, fecha y confirmaciones, y se puede borrar.
- [ ] **C5.** Si la sección cambia o se elimina, sus alias se revisan o se eliminan.
- [ ] **C6.** Los alias de un cliente no afectan a otro.
- [ ] **C7.** La mejora se mide con preguntas que no se usaron para aprender.

## Fuera de alcance

Entrenar modelos y compartir aprendizaje entre clientes.

## Riesgos

- **Aprender errores:** una cita equivocada refuerza una mala asociación.
- **Bucle de refuerzo:** lo que sale primero se cita más y sube todavía más.
- **Datos sensibles:** las consultas pueden contener información personal.

## Preguntas abiertas

- ¿Qué cuenta como confirmación: la cita, la valoración del usuario o ambas?
- ¿Cuántas confirmaciones hacen falta y cuándo caduca un alias?
- ¿Cómo se eliminan los datos personales de una consulta antes de guardarla?

## Aprendizajes

Ninguno todavía.
