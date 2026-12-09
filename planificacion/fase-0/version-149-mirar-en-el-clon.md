# Versión 149 del clon: lo que hay que mirar (5 minutos, sin consola)

**Qué trae la 149:**

- **El Centro de mando se carga al abrirlo, como el Monitor** (M2, pieza 4.1). Ya no viaja con la página principal,
  que baja de 599 KB a 443 KB: así caben los botones de M2.
  - La primera vez que se abre tarda un poco más y dice «Cargando…». Después se ve igual que en la 148.
  - Si no llega, dice «No se pudo cargar esta pantalla» con «Intentar de nuevo».
- **El buzón ya no se puede partir en dos archivos.** El 07/12 dos vueltas del clon crearon el archivo del buzón a la
  vez. En Drive quedaron dos con el mismo nombre, y el cierre leía el que no se actualizaba: un día sin ver las acciones.
  - El cierre ya lee el más nuevo desde el 08/12 a las 9:31 a. m. (en esta PC, sin subir nada).
  - El WMS ahora escribe en todos los que se llamen igual y no crea un segundo.
- **Cada caso sabe quién puede hacer qué** (M2, pieza 4.2; quien opera eligió el 08/12 que vaya en esta versión).
  **No se ve nada todavía:** lo van a usar los botones de la pieza 4.3.
  - El cierre lo publica desde la vuelta de las 10:43 a. m. del 08/12: 336 de 354 casos dicen quién puede actuar y
    qué puede hacer, y 207 dicen quién contó. Sin montos.
  - A cada persona le llegan solo sus acciones, y lo que mandó en los últimos 14 días con la respuesta del cierre.

**Lo que ya se probó solo:**
- La orden de antes de subir: 19 de 19 pasos (09/12, 8:57 a. m.; 538 pruebas de Node, la página en 443,920 bytes).
- Dentro del clon, las autopruebas S, E y M: S 13, E 35 y M 31, todas bien (9:15 a. m.).
  - La M dejó un «sin dato» en lo nuevo («quién puede qué»): el clon aún no había cargado una revisión con el código
    de la 149. Por eso no se publicó todavía.
  - Se repitió después de la vuelta del cierre de las 9:22 a. m.: M 33, todas bien (9:35 a. m.). A PRB1 no le llega
    ninguna acción en los 171 casos de su portada, y otras personas sí tienen acciones en esos casos.
- La F y la G no hace falta esperarlas: no prueban nada de lo que cambió.

**Lo que probaron las pruebas de esta PC y tú no tienes que repetir:**
- Quien tiene portada (niveles 3 a 6) entra por el Centro de mando; el módulo se pide una sola vez.
- Quien no tiene portada ni siquiera lo pide.
- Si el módulo falla, «Intentar de nuevo» lo carga y pinta la portada.
- A nadie le llegan las acciones de otra persona ni quién contó, si no puede pedir un recuento.
- A los niveles 1 a 3 no les llega ningún monto. La autoprueba M lo vuelve a mirar dentro del clon con PRB1.

**Publicada:** en la V40 del clon el miércoles 09/12 a las 9:36 a. m. (commit `d11baf1`; 88 archivos, 0 diferencias). Si hay que volver atrás: `volver-la-v40-a-la-148.md`.

---

## 1 · Abrir el Centro de mando (1 minuto)

- Recarga el clon con **Ctrl + Shift + R** y entra como **Admin**.
- Toca **Centro de mando** en el menú.
  - Puede decir **«Cargando…»** un momento.
  - Después cae en **Admin · Repartir**, como en la 148.

## 2 · Las cuatro portadas (3 minutos)

- Arriba, en **«Ver como»**, abre una por una: **Encargado de Almacén**, **Coordinador**, **Encargado de Sucursal** y
  **Directiva**.
  - Cada una debe verse **igual que ayer**: el semáforo, la bandeja y la agenda.
  - Ninguna debe quedarse en «Cargando…» ni decir «No se pudo cargar esta pantalla».
- Vuelve a **Repartir**.

## 3 · Ir y volver (30 segundos)

- Ve a otra pantalla (por ejemplo **Conteo**) y vuelve a **Centro de mando**.
  - Esta vez **no** debe decir «Cargando…»: ya estaba cargado.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
