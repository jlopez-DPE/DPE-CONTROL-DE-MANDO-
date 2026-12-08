# Versión 148 del clon: lo que hay que mirar (3 minutos, sin consola)

**Qué trae la 148:** la puerta del buzón conoce las dos acciones de la escalera (M2, bloque 3):

- **«Tomarlo»:** el nivel 5 se queda con un caso que le subió.
- **«Devolver con plazo nuevo»:** quien tiene un caso que subió se lo devuelve a su dueño con 3 días más. Pide un motivo.

Lo demás de la escalera ya corre en el cierre desde el 07/12 a las 11:43. El cierre calcula en cada vuelta quién tiene
cada caso y cuándo le vence, y lo sube si vence.

- Va **por dentro: todavía no hay botones.** Las pantallas son el bloque 4.
  - En la página todo se ve igual que en la 147.
- Todo lo del clon se guarda como **prueba**, aparte de lo que leen los reportes de gerencia.

**Lo que ya se probó solo:**
- La orden de antes de subir: 19 pasos, todos bien.
- Dentro del clon, la autoprueba **M**, ahora con una acción más.
  - PRB1 pide un recuento y además devuelve con plazo nuevo el mismo caso.
  - El cierre rechaza las dos: PRB1 no es dueño de nada ni tiene un caso que le haya subido.
  - Resultado: la primera vez, al subir, salió **MAL**: el cierre no contestaba nada en el buzón. No era la
    148: el 07/12 se habían creado en Drive dos archivos del buzón con el mismo nombre y el cierre leía el que no se
    actualizaba. Se arregló el cierre en esta PC a las 9:31 a. m. (lee el más nuevo); el arreglo del WMS va en la 149.
  - Después del arreglo: **todo OK, 26 bien, 0 sin dato** (corrida de las 10:10 a. m.). El cierre contestó las
    acciones pendientes del 07/12 y del 08/12.
- Las pruebas S y E: S 13 bien y E 35 bien, con el sello de la 148.
- La F y la G no hace falta esperarlas: no prueban nada de lo que cambió.

**Lo que la M no prueba:** que un caso que subió vuelva a su dueño cuando quien lo tiene lo devuelve. Para eso hay
que entrar como quien tiene el caso, que es una persona. Lo prueban las pruebas de esta PC
(`banco_m2_escalera.py`, 77 bien). Con los botones (bloque 4), lo pruebas tú en uno de tus casos.

**Subida:** martes 08/12/2026, 9:02 a. m. (commit 73929c0).
**Publicada:** martes 08/12/2026, 10:12 a. m., en la V40 (pasó de la 147 a la 148; lo publicado es igual a lo
subido, 0 diferencias). Si hay que volver atrás: `volver-la-v40-a-la-147.md`.

---

## 1 · La página, igual (20 segundos)

- Recarga el clon con **Ctrl + Shift + R** y entra como **Admin**.
- Abre **Centro de mando**: cae en **Admin · Repartir**, como en la 147.
  - No hay nada nuevo que ver en la página.

## 2 · El buzón en el libro (2 minutos)

- Abre **el libro del clon** (la hoja de cálculo) y ve a la pestaña **WMS_Mando_Buzon**, abajo del todo.
- **Debe haber** dos filas seguidas de **PRB1**, del mismo minuto y del mismo caso:
  - Una con **Accion** «recontar» y **Datos** `{"persona":"PRB2"}`.
  - Otra con **Accion** «devolver_plazo» y **Datos** `{"motivo":"autoprueba M"}`.
- Después de la vuelta del cierre que le sigue (menos de 40 minutos), las dos dicen:
  - **Estado:** «rechazada».
  - **Decidida:** la hora de esa vuelta.
  - **Motivo** de la de «devolver_plazo»: uno de estos tres, según en qué paso está el caso:
    - «El rezago no sube: sigue con su dueño.» (el más probable: la mayoría de los casos abiertos son rezago).
    - «El caso no ha subido: sigue con su dueño.»
    - «Esta acción la hace quien tiene el caso ahora, no tú.»
  - Si dice «La escalera todavía no corre en este caso.», **no está bien**: dímelo.

## 3 · La auditoría (30 segundos)

- Pestaña **WMS_Auditoria**, abajo del todo:
  - **Debe haber** una fila por cada una de las dos acciones.
  - **Accion:** «mando_accion».
  - **UsuarioID:** PRB1.
  - En **Despues**, el mismo número que su fila del buzón.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
