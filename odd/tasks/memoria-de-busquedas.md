# Memoria de búsquedas

- **Estado:** implementada y medida con 8 palabras; queda T5
- **Rama:** `memoria-de-busquedas`

Cada negocio tiene palabras propias que ningún modelo puede adivinar: apodos, nombres internos o nombres antiguos. Si alguien explica una, el agente la guarda, y las siguientes sesiones ya la entienden. Ejemplo: "la hoja rosa" es la "nota de crédito".

## Specs

- **S1.** Lo aprendido con una pregunta sirve en otras distintas que usen esa palabra.
- **S2.** No cambia el orden de los resultados. Aparece aparte, en `remembered`, con la sección donde comprobarlo.
- **S3.** Solo se guarda si el documento lo respalda: la explicación debe usar palabras de esa sección, y la sección no debe usar ya la palabra nueva.
- **S4.** Guarda cuándo se aprendió y cuántas veces se confirmó. El administrador lo revisa con `docuparse memory` y lo borra con `docuparse forget`; el agente no puede borrar.
- **S5.** Si la sección desaparece o deja de decir eso, no se muestra. Si se borra el documento, se borra también.
- **S6.** La memoria de un cliente no se ve ni se cambia desde otro.
- **S7.** Se mide con preguntas distintas de las que se usaron para enseñar.
- **S8.** Solo aprende el agente que se conecta con `--learn`. El que atiende al público puede usar la memoria, pero no escribirla.
- **S9.** No se guardan correos ni números largos, como cédulas o teléfonos.

**Fuera de alcance:** entrenar modelos, compartir lo aprendido entre clientes y cambiar el orden de los resultados.

**Riesgos que quedan**

- Un agente con `--learn` puede guardar algo falso si una persona lo engaña. Queda limitado a señalar una sección real, y se puede borrar.
- Un nombre propio no se detecta como dato personal. Las instrucciones lo prohíben, pero no lo impiden.

## Tasks

- [x] **T1** Guardar, recordar y borrar, con aislamiento · S1 a S6, S9
- [x] **T2** Herramienta `remember`, solo con `--learn` · S8
- [x] **T3** Preguntas que no se pueden contestar sin conocer la palabra · S7
- [x] **T4** Medir con el agente, 24 ejecuciones: `python -m evals.memory` · S7
- [ ] **T5** Medir qué pasa si le enseñan algo falso, y si guarda de más en conversaciones normales. Requiere autorización · S3, S8

## Log

- **L1** Petición original: "y cómo podríamos mejorarlo nosotros, piensa en mucas posibilidades, no te quedes con la primera opción, debemos innovar, usar cosas mezcladas, no pasa nada".
- **L2** **2026-12-26:** la variante B resuelve 17 de 17 preguntas de vocabulario sin memoria. Con esta evaluación, la memoria no puede mejorar los aciertos. Antes de implementarla hacen falta preguntas con vocabulario privado que B falle.
- **L3** 2026-12-26, el usuario acepta pausarla y pasar a leer documentos reales: "1. ok. agarra algún documento del estado ecuatoriano para probar".
- **L4** 2026-12-27, se retoma tras explicar que un estudio de leyes polacas mejora con notas sobre los artículos: "genial, me encanta, sigamos".
- **L5** Cambio respecto al diseño en pausa: aquel guardaba la consulta entera y subía su sección en los resultados. En `familias-de-palabras.md` vimos que mezclar ayudas en el orden perjudica al agente, así que ahora es una pista aparte. Por eso ya no hace falta un mínimo de confirmaciones.
- **L6** El riesgo de enseñar cosas falsas está estudiado: [ataques y defensas](https://arxiv.org/html/2601.05504) y [estudio sistemático](https://arxiv.org/pdf/2606.04329). De ahí salen S3, S4 y S8. Solo leímos sus resúmenes.
- **L7** La primera versión de las preguntas no servía: con 64 secciones, el resto de la frase bastaba para encontrar la respuesta sin conocer el apodo. Se rehicieron antes de gastar ninguna ejecución.
- **L8** Sin agente, comprobado: tras enseñar las 8 palabras, las 8 preguntas nuevas reciben la pista correcta. Las 83 búsquedas de `evals.replay` no cambian. Con 900 palabras guardadas, consultar la memoria cuesta unos 8 ms.
- **L9** 2026-12-27, el usuario autoriza las 24 ejecuciones ("ok"). Claude Sonnet 5.6, una pasada:

  | Paso | Aciertos | Tokens de entrada | Secciones leídas por pregunta |
  |---|---|---|---|
  | 8 preguntas sin memoria | 0 de 8 | 18.446 | 3 |
  | 8 conversaciones donde se explica la palabra | 8 de 8 | 18.118 | 1 |
  | Las 8 preguntas con memoria | 8 de 8 | 17.008 | 1,3 |

- **L10** Guardó las 8 palabras, cada una con la sección correcta, y ninguna de más. Sin memoria no inventó: dijo que no conocía la palabra y pidió aclararla. Con memoria, siempre aclara a qué se refiere el apodo.
- **L11** Dos respuestas estaban en una sección distinta de la enseñada, y también las encontró.
- **L12** Límites: las preguntas se escribieron para que no se pudieran contestar sin la palabra, así que el salto de 0 a 8 muestra que el mecanismo funciona, no cuánto ganaría un negocio real. Son 64 secciones, un solo modelo y nadie intentó engañarlo. Resultados en `evals/results/2026-12-27-memory/`.
