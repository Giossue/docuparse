# Familias de palabras y sinónimos

- **Estado:** corregida tras medir con el agente; queda T7
- **Rama:** `familias-de-palabras` y `agente-prueba-dificil`

## Specs

- **S1.** Buscar una palabra encuentra también sus otras formas y su sustantivo: `devolverlos` encuentra "devolución".
- **S2.** Los sinónimos ayudan, pero pesan mucho menos que la palabra escrita.
- **S3.** Solo se añaden palabras que ese cliente usa. Los diccionarios son iguales para todos y no contienen nada de los documentos.
- **S4.** Ni al guardar ni al buscar se usa un modelo de IA. Los datos añadidos permiten uso comercial.
- **S5.** Cada mejora se mide también con preguntas públicas que no escribimos nosotros. Se anota lo que no funcionó.
- **S6.** La búsqueda que escribe un agente no empeora. Es la que importa: el producto es BM25 + agente.

## Tasks

- [x] **T1** Investigar por qué fallan y qué hacen otros · S5
- [x] **T2** Probar variantes fuera del producto · S5
- [x] **T3** Familias, sinónimos y palabras vacías en la búsqueda · S1, S2, S3, S4
- [x] **T4** Evaluación pública repetible, `evals/public.py` · S5
- [x] **T5** Medir con el agente las 20 preguntas difíciles · S6 · ver `prueba-dificil.md`
- [x] **T6** Ampliar solo cuando llega una única frase, y `evals/replay.py` · S6
- [ ] **T7** Las filas borradas siguen contando en las estadísticas de BM25. Medir cuánto afecta al reemplazar documentos

## Log

- **L1** Petición original: "Nop. ajpra te toca investigar en papers, open sources para que mejoresmos. ese 13 de 18 no e gustó nada".
- **L2** Causas encontradas en las preguntas falladas:
  - La raíz que calcula Postgres separa familias: `devolver`, `devuelven` y `devolución` dan `devolv`, `devuelv` y `devolu`; `notificar` y `notificación`, `notific` y `notif`.
  - Error nuestro: al quitar las tildes, 77 palabras vacías dejaban de reconocerse. "Más", "sí" o "están" contaban como palabras raras y decidían el orden.
  - Vocabulario distinto: la persona dice "tienda" y la ley dice "proveedor".
- **L3** Lo que dicen los estudios:
  - [MessIRve](https://arxiv.org/abs/2409.05994): BM25 en español queda muy por debajo de los vectores (0,18 frente a 0,48). No es un problema solo nuestro.
  - [BSARD](https://arxiv.org/abs/2301.12847), leyes belgas con preguntas de ciudadanos: BM25 mejora si castiga menos los textos largos (`b` = 0,2).
  - [GreekBarRetrieval](https://arxiv.org/abs/2608.18752): lo que más ayuda a BM25 es que un modelo reformule la pregunta. Es lo que ya hace nuestro agente.
- **L4** Elegido: familias con peso 0,5, sinónimos con peso 0,1 y `b` = 0,4 en vez de 0,75. Los pesos vecinos dan resultados parecidos.
- **L5** Probado y descartado: premiar que las palabras estén juntas; ampliar la pregunta con palabras de los primeros resultados (RM3); una lista larga de palabras vacías, que borra "horas" o "empleo"; y vecinos según vectores de palabras (fastText), que ayudan en unas preguntas y empeoran otras.
- **L6** Búsqueda sola, sin agente. Primer lugar / entre los 5 primeros:

  | Preguntas | Antes | Ahora | Vectores |
  |---|---|---|---|
  | Ficticias (56) | 35 / 39 | 37 / 41 | 54 / 56 |
  | Oficiales nuestras (20) | 13 / 14 | 12 / 14 | 17 / 19 |
  | Publicadas por otros (17) | 5 / 10 | 6 / 12 | 14 / 17 |
  | Tablas de Excel (11) | 9 / 11 | 10 / 11 | 4 / 10 |
  | Word (3) | 1 / 3 | 2 / 3 | 3 / 3 |
  | Difíciles (18) | 9 / 13 | 12 / 15 | 14 / 18 |

- **L7** Preguntas públicas, dentro de Postgres:

  | Conjunto | Medida | Antes | Ahora |
  |---|---|---|---|
  | MIRACL, Wikipedia (648) | nDCG@10 | 0,320 | 0,359 |
  | | entre los 5 primeros | 62,7 % | 65,9 % |
  | xPQA, compradores de Amazon (793) | nDCG@10 | 0,495 | 0,512 |
  | | entre los 5 primeros | 66,1 % | 67,1 % |

- **L8** Límites de la medición: vimos los resultados de todos los conjuntos mientras elegíamos los pesos, así que ninguno es del todo ajeno. Una pregunta oficial bajó del primer lugar.
- **L9** Siguen fuera de los 5 primeros H06, H07 y H18: "se fue sin avisar" es "abandonare intempestivamente el trabajo" en la ley. Eso no lo resuelve un diccionario; lo resuelve el agente al reformular.
- **L10** De paso, la búsqueda se aceleró: Postgres tardaba 300 ms en compilar cada consulta (JIT). Sin eso, la mediana en las cuatro leyes baja de 563 a 73 ms. Buscar familias y sinónimos cuesta unos 3 ms.
- **L11** Los sinónimos hacen que más búsquedas devuelvan algo, aunque no haya respuesta. El agente ya debe comprobar lo que lee.
- **L12** Datos: familias de [MorphyNet](https://github.com/kbatsuren/MorphyNet) (CC BY-SA 3.0) y sinónimos del WordNet español, [MCR 3.0](http://adimen.si.ehu.es/web/MCR/) (CC BY 3.0). Ambas permiten uso comercial citando la fuente; los archivos lo indican.
- **L13** Error de método: L4 se eligió enviando la pregunta tal cual, algo que ningún agente hace. Al repetir las búsquedas que escribió el agente, lo fusionado en el PR #10 las empeoraba. Sección correcta en primer lugar / entre los 5 primeros / MRR, 83 búsquedas:

  | Versión | Búsquedas del agente | Pregunta tal cual (125) |
  |---|---|---|
  | Antes del PR #10 | 56 / 77 / 0,78 | 74 / 90 / 0,66 |
  | PR #10 | 52 / 70 / 0,73 | 79 / 96 / 0,70 |
  | Ahora | 58 / 74 / 0,78 | 79 / 96 / 0,70 |

- **L14** Causa: el agente ya envía sinónimos y términos legales, y los nuestros se sumaban como ruido. Envía varias frases en 139 de 142 búsquedas. Ahora las familias y los sinónimos solo se añaden si llega una sola frase.
- **L15** Consecuencia: para el agente, los diccionarios aportan muy poco. Lo que sí le queda del PR #10 es la velocidad y `b` = 0,4, que da más primeros lugares y menos entre los 5 primeros; la diferencia es de 2 o 3 preguntas y no permite afirmar una mejora.
- **L16** En la fila "antes", las palabras vacías y JIT ya estaban corregidos. Ninguno de los dos cambia el orden en las búsquedas del agente.
- **L17** Una prueba daba 43 en vez de 41 según las que corrieran antes: `pg_textsearch` sigue contando las filas deshechas, incluso tras `VACUUM`. La prueba reconstruye el índice. En el producto podría pasar al reemplazar documentos (T7).
