# Versión 153 del clon: lo que hay que mirar (5 minutos, sin consola)

**Qué trae la 153** (M2, pieza 4.6: el recuento pedido desde el caso y el ajuste con el conteo del WMS; quien opera
dijo «a, a, a, a» el 09/12):

- **«Pedir recuento» crea la tarea.** Cuando el cierre lo acepta, el WMS crea una tarea de recuento en Inventario:
  asignada a la persona elegida, del almacén del caso, con su producto y colgada de su conteo. Una sola vez.
- **La ventana del caso dice en qué va:** «Recuento pedido al usuario N», «… · abierto», «Recontado por el usuario
  N: la diferencia sigue» o «El recuento del usuario N no se hizo: el WMS lo canceló».
- **«Pedir el ajuste» pide la causa,** con la misma lista de «Justificar». La confirmación la dice.
- **El número del SIC de un conteo «Cerrado con ajuste» entra solo desde el caso.** Cuando el cierre acepta «Ajustado
  en el SIC», el WMS lo copia al conteo. La pantalla del conteo ya no lo acepta: dice «Este conteo se ajusta desde el
  Centro de mando, con sus firmas».
- **«Cerrar con ajuste», «Cerrar con recuento» y el número del SIC piden que el conteo sea de tu almacén.** Los Admin
  pasan, como en todo el WMS.
- **En el menú del libro del clon:** «Recuento: PRB1 dueño de Inventario del 101 (poner o quitar)», para la prueba
  de abajo.

**Lo que ya se probó solo:**
- La orden de antes de subir: 21 de 21 pasos (10/12, 2:25 p. m.; 558 pruebas de Node, la página en 445,413 bytes). El
  banco en vivo de la Auditoría de documentos lo cortó el freno (el SIC iba lento): no prueba nada de lo que cambia.
- Dentro del clon, las autopruebas S, E y M: S 13, E 35 y M 33, todas bien (2:41 p. m.). La E prueba el cierre de
  conteos, que es lo que cambia en Inventario. La F y la G (reportes y Expediente) no: corren solas esta noche.

**Lo que probaron las pruebas de esta PC y tú no tienes que repetir:**
- El cierre, con un caso de verdad, dentro de una transacción que se deshace: la tarea abierta, la cerrada sin
  cuadrar (el caso vuelve a su dueño), la cancelada a las 120 horas, la de otra persona o de antes, el caso que ya se
  cerró y la capa de prueba.
- El servidor: la tarea nace una sola vez y solo en el WMS que la pidió; si llega incompleta no se crea y lo dice; si
  falla, se intenta con la revisión siguiente. El número del SIC solo va al conteo cerrado con ajuste que no tiene uno.
- La pantalla del conteo: las tres funciones con y sin el almacén, y el número bloqueado.
- La página: el cuadro de la causa del ajuste y la línea del recuento, sin montos y con la consola limpia.

**Publicada:** en la V40 del clon el jueves 10/12 a las 2:41 p. m. (commit `ff42b23`; 88 archivos, 0 diferencias).
El cierre exige la causa del ajuste desde las 3:21 p. m. del mismo día (`AJUSTAR_PIDE_CAUSA`). Si hay que volver atrás: `volver-la-v40-a-la-152.md`.

**Ojo:**
- **Va después de tu prueba de la 152.**
- **En el clon, la tarea no mueve el caso.** El cierre lee los conteos del WMS original, no los del clon. Por eso aquí el
  caso se queda en «Recuento pedido al usuario …». Que el caso vuelva a su dueño se probó en el banco del cierre y se
  verá el día del original.
- La tarea que se cree en el clon se cancela sola a las 120 horas. No hace falta tocarla.
- El día que se publique, pongo en el cierre que un ajuste sin causa ya no entra (`AJUSTAR_PIDE_CAUSA`).

---

## 1 · PRB1 como dueño (1 minuto)

- En **el libro del clon** (la hoja de cálculo), menú **WMS Admin V15** → **🧪 Entorno de pruebas** →
  **«Recuento: PRB1 dueño de Inventario del 101 (poner o quitar)»**. Pregunta: di que sí.
- Dice **«PRB1 es dueño de Inventario del 101 (antes: …)»**. Anota el número de «antes».

## 2 · Pedir el recuento como PRB1 (2 minutos, después de la revisión siguiente)

- Entra al clon como **PRB1** y toca **Centro de mando**.
- Abre un caso de conteo del 101 y toca **«Pedir recuento»**. Elige a **PRB2**; si no sale en la lista, a cualquiera.
  Di que sí.
- En la ventana del mismo caso, toca **«Pedir el ajuste»**: sale la lista de causas. Elige una y toca **Seguir**: la
  confirmación dice la causa. Toca **No**: no lo mandes.

## 3 · La tarea en Inventario (1 minuto, después de la revisión siguiente)

- Recarga. El caso dice **«Recuento pedido al usuario …»**.
- En **Inventario**, hay una tarea de **Recuento** nueva del **101**, asignada a esa persona, con el producto del caso.
  Su referencia empieza con **«Centro de mando ·»**.

## 4 · Devolver el dueño (1 minuto)

- La misma opción del menú del paso 1. Pregunta: di que sí.
- Dice **«Listo: el dueño de Inventario del 101 vuelve a ser …»**, con el número que anotaste.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
