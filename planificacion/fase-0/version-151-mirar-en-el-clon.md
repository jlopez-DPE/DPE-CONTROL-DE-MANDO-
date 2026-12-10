# Versión 151 del clon: lo que hay que mirar (5 minutos, sin consola)

**Qué trae la 151** (M2, la comparación con el conteo anterior; quien opera dijo «a, empieza» el 08/12):

- **En la ventana de cada caso de conteo**, debajo de los datos, sale **«Comparación con el conteo anterior»**:
  - el conteo anterior validado de ese producto en esa sucursal, lo que entró y lo que salió desde entonces, lo que
    debería haber, el conteo de ahora y la diferencia del tramo;
  - hasta 5 documentos del tramo, con el que mueve casi lo mismo que la diferencia resaltado en amarillo;
  - una conclusión de una línea.
- **La arma el cierre en cada revisión** con lo que ya lee del SIC. La ventana dice «Leída del SIC en la revisión de
  las …». Al abrirla no se le pregunta nada al SIC.
- **La ve todo el que vea el caso**, también el nivel 3. Solo cantidades: no lleva RD$.
- **No escribe nada.** Es solo para mirar y decidir mejor.

**Lo que ya se probó solo:**
- La orden de antes de subir: 20 de 20 pasos (10/12, 12:56 p. m.; 547 pruebas de Node, la página en 444,865 bytes). La
  primera vez salió 19 de 20 por un error de la propia orden, no del WMS: se arregló (`antes_de_subir.test.js`).
- Dentro del clon, las autopruebas S, E y M: S 13, E 35 y M 33, todas bien (1:05 p. m.). La F y la G no prueban nada
  de lo que cambia (solo cambian el Centro de mando y el sello): corren solas esta noche.

**Lo que probaron las pruebas de esta PC y tú no tienes que repetir:**
- Las cinco conclusiones, el caso sin conteo anterior y el caso sin comparación, cada uno con su texto.
- Con los casos de hoy: 112 de los 115 casos de conteo traen la comparación. En 6 de ellos se cotejó con el SIC: igual.
- Lo que no tiene la forma esperada no se guarda y la ventana no lo enseña.
- Al nivel 3 no le llega ningún monto. A 390 px no hay desplazamiento de lado.

**Publicada:** en la V40 del clon el jueves 10/12 a la 1:06 p. m. (commit `e317fbc`; 88 archivos, 0 diferencias). Si hay que volver atrás: `volver-la-v40-a-la-150.md`.

**Ojo:** la comparación llega con la primera revisión después de subir. Si abres el clon antes, los casos salen sin
ella: espera la revisión siguiente.

---

## 1 · Un caso de conteo (2 minutos)

- Recarga el clon con **Ctrl + Shift + R**, entra y toca **Centro de mando**.
- Arriba, en **«Ver como»**, elige **Coordinador**.
- En la bandeja de hoy, toca un caso con **Origen: Conteo** (si no sale ninguno, toca «Ver los …» primero).
- Debajo de los datos del caso sale **«Comparación con el conteo anterior»**.
  - Dice **«Leída del SIC en la revisión de las …»**, con la misma hora que «Actualizado …» arriba de la portada.

## 2 · Que la cuenta dé (2 minutos)

En ese mismo caso:

- **Conteo anterior + Entradas − Salidas** = **Debería haber**.
- **Conteo actual − Debería haber** = **Diferencia del tramo**.
- Abajo, la conclusión. Si un documento está resaltado en amarillo, la conclusión lo nombra.
- Si el producto no tiene un conteo anterior validado, en vez de la tabla sale una sola frase: «no hay con qué
  comparar».

## 3 · El nivel 3 (1 minuto)

- En **«Ver como»**, elige **Encargado**.
- Abre un caso de conteo: la comparación sale igual, sin ningún RD$ en toda la ventana.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí. Si una cuenta no da, dime el número del
caso (CAS-…).
