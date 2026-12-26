# Memoria de búsquedas

- **Estado:** en pausa desde el 2026-12-26
- **Para retomarla:** hacen falta preguntas con vocabulario privado que el agente falle sin memoria.

## Specs

Cuando el usuario y el documento usan palabras distintas, el agente reformula hasta acertar. Ese aprendizaje se pierde y la siguiente sesión repite el esfuerzo.

Si una búsqueda falla y el agente acaba citando una sección, la consulta original queda como candidata a alias de esa sección. Con suficientes confirmaciones, el alias influye en las búsquedas futuras de ese cliente.

Ejemplo: "devuelven la plata" termina asociado a "Políticas > Devoluciones > Plazos".

- **S1.** Un alias confirmado mejora la posición de su sección en consultas parecidas, no solo idénticas.
- **S2.** Un alias sin confirmar no altera los resultados.
- **S3.** Un alias nunca pesa más que una coincidencia exacta en el título o el contenido.
- **S4.** Cada alias guarda origen, fecha y confirmaciones, y se puede borrar.
- **S5.** Si la sección cambia o se elimina, sus alias se revisan o se eliminan.
- **S6.** Los alias de un cliente no afectan a otro.
- **S7.** La mejora se mide con preguntas que no se usaron para aprender.

**Fuera de alcance:** entrenar modelos y compartir aprendizaje entre clientes.

**Riesgos**

- **Aprender errores:** una cita equivocada refuerza una mala asociación.
- **Bucle de refuerzo:** lo que sale primero se cita más y sube todavía más.
- **Datos sensibles:** las consultas pueden contener información personal.

**Preguntas abiertas**

- **¿Sigue teniendo sentido este problema?** Con sinónimos comunes, el agente ya acierta casi siempre a la primera (ver el log de `busqueda-base.md`). La memoria podría aportar más con vocabulario que ningún modelo puede adivinar: apodos internos, siglas propias o nombres antiguos de productos.
- ¿Conviene pedir revisión de un alias pasado un tiempo, en vez de borrarlo? Engram lo hace así con sus memorias.
- ¿Qué cuenta como confirmación: la cita, la valoración del usuario o ambas?
- ¿Cuántas confirmaciones hacen falta y cuándo caduca un alias?
- ¿Cómo se eliminan los datos personales de una consulta antes de guardarla?

## Tasks

Sin tareas mientras esté en pausa.

## Log

- **L1** Petición original: "y cómo podríamos mejorarlo nosotros, piensa en mucas posibilidades, no te quedes con la primera opción, debemos innovar, usar cosas mezcladas, no pasa nada".
- **L2** **2026-12-26:** la variante B resuelve 17 de 17 preguntas de vocabulario sin memoria. Con esta evaluación, la memoria no puede mejorar los aciertos. Antes de implementarla hacen falta preguntas con vocabulario privado que B falle.
- **L3** 2026-12-26, el usuario acepta pausarla y pasar a leer documentos reales: "1. ok. agarra algún documento del estado ecuatoriano para probar".
