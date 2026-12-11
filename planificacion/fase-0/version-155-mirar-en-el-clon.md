# Versión 155 del clon: lo que hay que mirar (5 minutos, sin consola)

**Qué trae la 155** (M2, pieza 4.8: el plan de cíclicos del día; quien opera eligió «a, a, a, a» el 09/12):

- **«Mis tareas» trae arriba una caja: «Los cíclicos de hoy».** Dice cuántos productos tocan hoy en el almacén del menú y
  por qué. Los motivos son: con alerta, sensibles, clase A y clase B.
- **La lista la arma el cierre a primera hora**, una vez al día, y no cambia en el día. Entran, en este orden:
  1. los productos con una alerta abierta (sobreventa, saldo negativo, saldo con decimales, existencia descuadrada);
  2. los 20 sensibles que no se cuentan hace una semana;
  3. los clase A que no se cuentan hace un mes;
  4. los clase B que no se cuentan hace tres meses.
- **Tope de 12 productos por almacén al día** (el 101 y el 102 son uno). Lo que ya está en una tarea abierta no entra.
- **«Ver la lista»** enseña cada producto con su motivo y cuándo se contó por última vez.
- **Un botón, «Crear los cíclicos de hoy».** Crea las tareas por asignar, de hasta 6 productos cada una, y se asignan como
  en la 154. Se puede tocar una sola vez al día por almacén: después la caja dice «ya están creados».
- Lo que no se cuente hoy vuelve mañana arriba de la lista, solo.
- **Solo la ven** el Asistente (nivel 2), el Encargado (nivel 3), los niveles 4 y 5 y los Admin. El nivel 1 no la ve.

**Lo que ya se probó solo:**
- La orden de antes de subir: 25 de 25 pasos (11/12, 10:06 a. m.; 573 pruebas de Node, la página en 456,775 bytes). La
  primera vez salió 24 de 25: el banco de la asignación (la 4.7) no conocía la llamada de los cíclicos. Se arregló.
- Dentro del clon, las autopruebas S, E y M: S 13, E 35 y M 33, todas bien (10:15 a. m.). La F y la G no prueban nada
  de lo que cambia (Mis tareas y el Centro de mando): corren solas esta noche.

**Lo que probaron las pruebas de esta PC y tú no tienes que repetir:**
- Que los niveles 1 y 6 y la gente de otro almacén no pueden ver la lista ni crear las tareas. No se escribe nada.
- Que con la lista de otro día no se crea nada, y que si el SIC no contesta tampoco.
- Que si dos personas tocan el botón a la vez, salen las tareas una sola vez.
- Que cada tarea deja su fila en la auditoría y que sale un solo correo por todas.
- La página: la caja, la lista, el botón, la caja después de crear, sin montos y con la consola limpia.

**Publicada:** en la V40 del clon el viernes 11/12 a las 10:16 a. m. (commit `6e91904`; 89 archivos, 0 diferencias). Si hay que volver atrás: `volver-la-v40-a-la-154.md`.

**Ojo:**
- **Va después de tu prueba de la 154.**
- Al tocar el botón sale **un correo** a la gente del 101 del clon, como cuando se crea un cíclico a mano.
- Las tareas que crees aquí se cancelan solas a las 120 horas. No hace falta tocarlas.
- **La lista sale de los conteos del WMS original**, no de los del clon. Un producto que cuentes hoy en el clon puede volver
  mañana: es lo esperado.

---

## 1 · La caja (1 minuto)

- Entra al clon con tu usuario y toca **Mis Tareas**, almacén **101**.
- Arriba de las columnas sale **«Los cíclicos de hoy · Almacén 101: … productos (…)»**, con el botón **«Crear los cíclicos
  de hoy»**.
- Toca **«Ver la lista»**: cada producto dice su motivo y **«contado el …»** o **«nunca contado»**. No hay ningún RD$.
- Si dice **«La lista de hoy todavía no llega»**, espera a la próxima vuelta del cierre (cada 30 minutos) y vuelve a entrar.

## 2 · Crear (2 minutos)

- Toca **«Crear los cíclicos de hoy»**. Sale **«Listo: … tareas con … productos, por asignar.»**
- La caja ahora dice **«ya están creados, … tareas»**.
- En la columna **Cíclicos** salen las tareas nuevas, **«Por asignar»**, con el nombre **«Cíclicos del día (fecha de hoy) ·
  1 de …»**.

## 3 · Asignar y otro almacén (2 minutos)

- En una de ellas toca **«Asignar»** y elige **PRB2** (o cualquiera). La tarea dice **«Usuario PRB2»**.
- Cambia el menú a **202**: la caja enseña la lista del 202, con su botón. **No lo toques.**

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
