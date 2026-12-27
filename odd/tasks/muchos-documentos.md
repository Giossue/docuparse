# Muchos documentos

- **Estado:** lista para medir con el agente
- **Rama:** `muchos-documentos`

## Specs

- **S1.** Una sola colección con cientos de documentos públicos parecidos entre sí, muchos de ellos versiones del mismo.
- **S2.** Las preguntas salen de secciones sorteadas, no elegidas. Vale cualquier sección que contenga la misma evidencia.
- **S3.** Lo que no se puede leer se dice; nunca se guarda texto ilegible.
- **S4.** Añadir cientos de archivos con una orden tarda pocos minutos, y buscar en ellos, menos de 0,1 s.
- **S5.** La memoria no guarda lo que no debe: charla normal, órdenes escritas en documentos o enseñanzas falsas.

## Tasks

- [x] **T1** Reunir y leer la colección · S1, S3
- [x] **T2** Lectura en paralelo y arreglos de los lectores · S3, S4
- [x] **T3** 24 preguntas sorteadas y medición de la búsqueda sola · S2
- [x] **T4** Casos de abuso de la memoria · S5
- [ ] **T5** Medir con el agente: 24 ejecuciones de `evals/many` y 10 de `evals.memory.abuse`. Requiere autorización · S2, S5

## Log

- **L1** Petición original: "No, no lo conozco, sigue", al proponer cargar cientos de documentos públicos si no había una persona con un negocio real.
- **L2** 618 PDF de los ministerios del Trabajo y de Salud y de SERCOP: acuerdos, reglamentos, guías, instructivos, protocolos y manuales, 1 GB. Se leen 563, con 19.845 secciones y 80.455 palabras distintas. De los 55 restantes, 51 están escaneados, 2 dañados y 2 tienen las letras escondidas por sus fuentes.
- **L3** Fallos encontrados y corregidos:
  - Dos PDF se veían bien, pero sus fuentes cambian el código de cada letra. Se guardaban 350 páginas de basura sin avisar. Ahora se detectan por la proporción de vocales: casi la mitad de las letras en texto real, menos de una quinta parte en estos. Entre las 10.618 páginas, la separación es clara.
  - Los acuerdos de 2 a 4 artículos quedaban en un solo bloque. Ahora se dividen por artículo si están numerados en orden y el texto es corto.
  - Las viñetas de fuentes de símbolos salían como caracteres raros.
  - `add` leía los archivos de uno en uno. Ahora lee hasta 8 a la vez: la colección entera, en 85 s. Leerlos en fila habría costado unos 6 minutos.
- **L4** Búsqueda sola, con la pregunta tal cual: la sección exacta entre las 5 primeras en 11 de 20, y el documento correcto en 17 de 20. Mediana de 70 ms para la herramienta completa.
- **L5** Las descargas se identificaban con el nombre del proyecto en la cabecera `User-Agent`. Ahora usan uno genérico.
