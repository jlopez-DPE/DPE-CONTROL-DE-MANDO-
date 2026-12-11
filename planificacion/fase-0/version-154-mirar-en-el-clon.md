# Versión 154 del clon: lo que hay que mirar (5 minutos, sin consola)

**Qué trae la 154** (M2, pieza 4.7: a quién se le asignan los conteos; quien opera eligió las cuatro recomendadas el
09/12):

- **«Mis tareas» dice de quién es cada tarea abierta:** «Tuya», «Usuario N» o «Por asignar». Primero salen las tuyas,
  después las por asignar y al final las de otras personas.
- **«Asignar» y «Reasignar»** en cada tarea abierta, para el Asistente (nivel 2), el Encargado (nivel 3), los niveles 4 y
  5 y los Admin. Sale una lista con las personas activas del almacén, por número.
- **«Enviar a Recuento» deja la tarea nueva por asignar.** Antes quedaba a nombre de quien la pedía.
- **Quien contó el original no cuenta su recuento.** El recuento le dice «Lo cuenta otra persona: tú contaste el
  original», se le abre solo para leer, y la lista de «Asignar» no lo trae.
- **Si nadie asigna el recuento,** lo toma la primera persona que guarda un número en él.
- **El recuento que pidió el Centro de mando no se reasigna aquí:** ya tiene su persona.

**Lo que ya se probó solo:**
- La orden de antes de subir: 23 de 23 pasos (11/12, 8:39 a. m.; 565 pruebas de Node, la página en 451,864 bytes).
- Dentro del clon, las autopruebas S, E y M: S 13, E 35 y M 33, todas bien (8:56 a. m.). La F y la G no prueban nada
  de lo que cambia (Mis tareas, Inventario y el correo de una tarea nueva): corren solas esta noche.

**Lo que probaron las pruebas de esta PC y tú no tienes que repetir:**
- Que quien contó no puede guardar, agregar productos ni finalizar el recuento, ni el de un recuento de un recuento. No
  se escribe nada.
- Quién puede asignar y a quién: los niveles 1 y 6 y la gente de otro almacén no pueden. No se puede asignar a quien
  contó, a alguien inactivo ni a alguien de otro almacén.
- Cada asignación deja su fila en la auditoría, con el antes y el después.
- La página: el cuadro, la lista sin quien contó, la tarjeta que cambia después de asignar, sin montos y con la consola
  limpia.

**Publicada:** en la V40 del clon el viernes 11/12 a las 8:56 a. m. (commit `75ea527`; 88 archivos, 0 diferencias). Si hay que volver atrás: `volver-la-v40-a-la-153.md`.

**Ojo:**
- **Va después de tu prueba de la 153.**
- Las tareas que crees aquí se cancelan solas a las 120 horas. No hace falta tocarlas.

---

## 1 · Mis tareas (1 minuto)

- Entra al clon con tu usuario y toca **Mis Tareas**, almacén **101**.
- Cada tarea abierta dice debajo de su nombre **«Tuya»**, **«Usuario …»** o **«Por asignar»**, y a la derecha
  **«Asignar»** o **«Reasignar»**.
- Las tuyas salen primero en cada columna.

## 2 · Un recuento por asignar (3 minutos)

- **Conteo Cíclico** → busca un producto cualquiera del 101, márcalo y toca **Crear Tarea**.
- En **Mis Tareas** ábrelo, pon un número que seguro no cuadra (por ejemplo, 99999) y toca **Finalizar**.
- En la ventana de diferencias toca **Enviar a Recuento** y confirma. Dice **«… generado, por asignar»**.
- En la columna **Recuentos** sale la tarea nueva con **«Por asignar»** y, debajo, **«Lo cuenta otra persona: tú
  contaste el original»**.
- Ábrela: se abre solo para leer (no deja escribir). Vuelve.

## 3 · Asignarlo (1 minuto)

- En esa misma tarea toca **«Asignar»**. Sale **«No salen quienes contaron el original»**, y tu número **no** está en la
  lista.
- Toca **PRB2** (o cualquiera). El cuadro se cierra y la tarea dice **«Usuario PRB2»**.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
