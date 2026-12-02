# Centro de mando · M2, bloque 1 — «Quién responde» (5 minutos, en el clon)

**Qué trae:**

- En **Centro de mando → «Admin · Repartir»** hay una sección nueva, abajo y cerrada: **«Quién responde»**.
- Ahí se pone, por almacén: el dueño de cada área, la escalera (nivel 4 y nivel 5), la segunda firma y qué usuario del
  SIC es cada persona.
- Con esa tabla, el cierre le pone **dueño a cada caso**. «Repartir» dice quién es, por su número.
- Las personas salen **solo por su número de usuario**. No hay nombres.

**Lo que ya se probó solo, en esta PC:** las puertas, los rechazos, los avisos y el camino entero (el WMS deja la tabla,
el cierre la lee y el WMS enseña los dueños). Eso no hay que repetirlo.

**Lo que solo se ve con los ojos** es lo de abajo. Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

---

## 1 · Poner la tabla de prueba (1 minuto)

- Abre **el libro del clon** (la hoja de cálculo, no la página del WMS).
- Menú **WMS Admin V15** → **🧪 Entorno de pruebas** → **Centro de mando: poner los responsables de prueba**.
- Pregunta «¿Continuar?». Contesta **Sí**.
- **Debe salir** un resumen con estos renglones:
  - «Usuarios de prueba de Facturación: creados FAC101, FAC202, FAC203 (sin clave).»
  - «Niveles: puestos a …»
  - `«Quién responde»: … datos puestos; … ya estaban.`
- Si dice **«NO existen en este libro»** o **«NO se pudieron poner»**: no pasa nada, sigue. Copia ese renglón y me lo
  pegas al final.

**Ojo:** desde ese momento el usuario 2 es de nivel 4. Al entrar cae en la portada del Coordinador.

## 2 · Abrir «Quién responde» (1 minuto)

- Entra al clon **como Admin**. Abre **Centro de mando**.
- Arriba, donde dice «Admin · solo lectura», pulsa **Admin · Repartir**.
- Baja y abre **Quién responde**.
- **Debe salir:**
  - **«2 avisos · no impiden guardar»**: el usuario 2 está dos veces en la escalera, y el usuario 27 del SIC de OPT está
    cruzado con más de una persona. Los dos son lo que decidió la dirección.
  - Los botones **101, 102, 202 y 203**.
  - «Dueños del 101», «Escalera y firmas del 101», «Usuarios del SIC» y «Cambios de los últimos 7 días».

## 3 · Poner un dueño y una segunda firma (2 minutos)

- Pulsa **203**.
- En **Dueños del 203**, renglón **Despacho**, casilla **Dueño**: elige a alguien que diga **«sin nivel»**, «nivel 1» o
  «nivel 2» (por ejemplo, PRB1).
  - **Debe decir** «Guardado.» y salir un aviso nuevo: ese usuario es dueño de Despacho del 203 y no tiene nivel (o es
    de nivel 1 o 2).
- En **Escalera y firmas del 203**, casilla **Segunda firma · alterno**: elige el **2031**.
  - **Debe decir** «Guardado.» y salir otro aviso: el usuario 2031 tiene la segunda firma del 203 y es también su
    Encargado de Almacén.
- Arriba **debe decir «4 avisos · no impiden guardar».**
- En **Segunda firma · titular**, elige el **2**.
  - **No debe guardar.** Sale en rojo: «El nivel 4 (Coordinador de Operaciones) no firma ajustes…». La casilla vuelve
    a como estaba.
- Baja a **Cambios de los últimos 7 días**: arriba deben estar tus dos cambios, con tu número de usuario, cómo estaba
  y cómo quedó.

## 4 · Las filas en `WMS_Auditoria` (30 segundos)

- En el libro del clon, abre la hoja **WMS_Auditoria** y baja al final.
- **Debe haber** una fila por cada cambio: `mando_areas` (el dueño) y `mando_config` (la segunda firma), con tu
  número, el antes y el después.
- Más arriba están las de la tabla de prueba, a nombre de **CLON**.
- El intento rechazado (el usuario 2 como titular) **no debe tener fila.**

## 5 · Como alguien que no es Admin (1 minuto)

- Sal y entra con un usuario que **no sea el 1 ni el 2** (PRB1 sirve).
- **F12** → **Console** → donde dice **top**, elige **userHtmlFrame**.
- Pega esto:

```js
(() => {
  if (typeof google === 'undefined' || !google.script || !google.script.run || typeof currentUser === 'undefined') {
    console.log('AQUÍ NO. Arriba de la consola, donde dice «top», elige «userHtmlFrame» y vuelve a pegar.'); return;
  }
  if (!currentUser || !currentUser.token) { console.log('Entra primero al WMS y vuelve a pegar.'); return; }
  const probar = (nombre, args, texto) => google.script.run
    .withSuccessHandler(() => console.log('MAL  ' + texto + ' → CONTESTÓ'))
    .withFailureHandler((e) => console.log('OK   ' + texto + ' → RECHAZADO: ' + String((e && e.message) || e).slice(0, 80)))[nombre](...args);
  probar('mandoTablas', [currentUser.token], 'mirar «Quién responde»');
  probar('mandoTablaGuardar', [currentUser.token, { tabla: 'areas', llave: { Area: 'Despacho', AlmacenID: '203' }, campo: 'Dueno', valor: '2031' }], 'guardar un dueño');
})();
```

- **Debe decir,** dos veces: **«OK … → RECHAZADO: No tienes permiso para esto.»**
- Si ese usuario abre el Centro de mando, **no debe ver** «Quién responde».

## 6 · Dejar la tabla como estaba (30 segundos)

- En el libro del clon, corre otra vez **Centro de mando: poner los responsables de prueba** → **Sí**.
- **Debe decir** `«Quién responde»: 2 datos puestos`. La tabla vuelve a la confirmada por la dirección.

---

## Lo que NO vas a ver todavía

- **El dueño en «Repartir» tarda:** el reloj del clon saca la tabla en su próxima vuelta (cada 5 minutos), y el cierre
  la usa en su revisión siguiente (cada 30 minutos, a las :15 y a las :45). Después de eso, cada celda de «Repartir»
  dice «Dueño: …» y la ficha «Sin dueño» baja casi a cero.
- Al pie de «Quién responde» va el camino: «La tabla salió para el cierre el …» y «La última revisión cargada usó la
  tabla que salió el …».
- **Mover un caso de dueño y asignar en bloque** llegan en los bloques siguientes.

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí. Y el renglón del paso 1, si salió.
