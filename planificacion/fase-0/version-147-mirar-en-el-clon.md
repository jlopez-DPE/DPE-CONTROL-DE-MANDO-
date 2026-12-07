# Versión 147 del clon: lo que hay que mirar (2 minutos, sin consola)

**Qué trae la 147:** el buzón del Centro de mando (M2, bloque 2). Es el camino por donde una acción sobre un caso
(«recontar», «justificar», «firmar»…) llega al cierre y vuelve con su respuesta.

- Va **por dentro: todavía no hay botones.** Las pantallas son el bloque 4.
  - En la página todo se ve igual que en la 146.
- **Lo que hace hoy el buzón:**
  - Cada acción deja una fila en la pestaña `WMS_Mando_Buzon` del libro del clon.
  - El cierre la decide en su vuelta siguiente.
  - El WMS escribe en esa misma fila si entró o por qué no.
- Todo lo del clon se guarda como **prueba**, aparte de lo que leen los reportes de gerencia.

**Lo que ya se probó solo:**
- La orden de antes de subir: 16 pasos.
- Dentro del clon, la autoprueba nueva **M**: 19 bien el lunes 07/12 a las 10:26 a. m.
  - PRB1 pidió un recuento.
  - El cierre lo rechazó en su vuelta de las 10:13, porque PRB1 no es dueño de ningún caso.
  - El WMS escribió la respuesta en la fila.
- Las pruebas S y E: bien.
- La F y la G no hacía falta esperarlas: no prueban nada de lo que cambió.

**Lo que la M no prueba:** que el cierre rechace un recuento pedido a quien contó la línea. Para eso habría que entrar
como el dueño de un caso, que es una persona. Eso lo prueban las pruebas de esta PC.

**Publicada:** en la V40 del clon el lunes 07/12 a las 10:26 a. m. Si hay que volver atrás: `volver-la-v40-a-la-146.md`.

---

## 1 · La página, igual (20 segundos)

- Recarga el clon con **Ctrl + Shift + R** y entra como **Admin**.
- Abre **Centro de mando**: cae en **Admin · Repartir**, como en la 146.
  - No hay nada nuevo que ver en la página.

## 2 · El buzón en el libro (1 minuto)

- Abre **el libro del clon** (la hoja de cálculo) y ve a la pestaña **WMS_Mando_Buzon**.
- **Debe haber** al menos dos filas, las dos del usuario **PRB1**, con **Accion** «recontar» y **Datos**
  `{"persona":"PRB2"}`.
- En la fila de las **9:55 a. m.**:
  - **Estado:** «rechazada».
  - **Motivo:** «Esta acción la hace el dueño del caso, no tú.»
  - **Decidida:** 07/12 a las 10:15.
- La fila de las **10:25 a. m.** (más o menos) se queda con **Estado** vacío hasta la vuelta del cierre de las 10:43. Después dice lo mismo
  que la otra.

## 3 · La auditoría (30 segundos)

- Pestaña **WMS_Auditoria**, abajo del todo:
  - **Debe haber** una fila por cada acción.
  - **Accion:** «mando_accion».
  - **UsuarioID:** PRB1.
  - En **Despues**, el mismo número que la fila del buzón.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
