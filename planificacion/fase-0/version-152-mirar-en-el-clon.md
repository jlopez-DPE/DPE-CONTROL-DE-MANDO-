# Versión 152 del clon: lo que hay que mirar (5 minutos, sin consola)

**Qué trae la 152** (M2, pieza 4.5: Repartir completo; quien opera dijo «a, a, b» el 08/12):

- **En «Repartir», arriba de «Quién responde»,** una sección nueva: **«Tanda y política»**. Solo la ve el Admin.
  - **Fecha de la tanda:** lo que se detectó antes de esa fecha y sigue abierto entra a la tanda, con 20 días hábiles
    desde ella. Manda en la escalera y en las portadas de esta capa. Vacía: sin tanda, como hoy.
  - **Esperan una decisión de política:** cada grupo, con sus casos y su monto. Hoy es uno: 17 compras del 202.
  - **Decisiones:** las de los últimos 14 días, con quién, cuándo y por qué.
- **La decisión la registra el usuario 1.** En el clon también PRB1 a PRB3. «b» manda cada caso a su dueño con 7 días
  hábiles desde la decisión. «c» los acepta por política y su monto va al resumen de la Directiva.
- **En el menú del libro del clon:** «Política: registrar «b» como PRB2», para la prueba de abajo.

**Lo que ya se probó solo:**
- La orden de antes de subir: 21 de 21 pasos (10/12, 1:37 p. m.; 553 pruebas de Node, la página en 445,005 bytes). La
  primera vez salió 20 de 21 por un banco que esperaba la fecha del 08/12 escrita a mano, no por el WMS: se arregló.
- Dentro del clon, las autopruebas S, E y M: S 13, E 35 y M 33, todas bien (1:45 p. m.). La F y la G no prueban nada
  de lo que cambia (el Centro de mando, el envoltorio y una opción del menú del clon): corren solas esta noche.

**Lo que probaron las pruebas de esta PC y tú no tienes que repetir:**
- El cierre, con los casos de hoy, dentro de una transacción que se deshace: la fecha que llega, una «b», una «c» y
  las que no entran (otra persona, un grupo que ya no espera, una segunda decisión).
- La página: la sección cerrada al entrar, «Guardar» sin fecha, la pregunta antes de guardar, b o c, el porqué de 10
  letras o más, la línea de confirmación, «No» y la decisión mandada. A 390 px, sin desplazamiento de lado.
- Quien no es Admin no ve la sección, y si la pide por la consola, el servidor la rechaza.

**Publicada:** en la V40 del clon el jueves 10/12 a la 1:46 p. m. (commit `71052ee`; 88 archivos, 0 diferencias). Si hay que volver atrás: `volver-la-v40-a-la-151.md`.

**Ojo:**
- **Va después de tu prueba de la 150** (devolver uno de los casos que te subieron por vencidos). Al poner la fecha,
  «Te subieron por vencidos» se vacía: esos casos vuelven a su dueño con sus 20 días.
- Lo que hagas aquí lo aplica la revisión siguiente: la respuesta llega en menos de 40 minutos.

---

## 1 · Poner la fecha (2 minutos)

- Recarga el clon con **Ctrl + Shift + R**, entra y toca **Centro de mando**. Debe abrir en **Repartir**.
- Abajo, toca **«Tanda y política»**.
- En **Fecha de la tanda**, pon la fecha y toca **Guardar**. Pregunta antes: di que sí.
  - Sale **«Guardada la fecha: …»** y, debajo, que sale para el cierre en la próxima vuelta del reloj.

## 2 · Lo que hizo la revisión (1 minuto, después de la revisión siguiente)

- Recarga, abre otra vez **«Tanda y política»**.
- Debajo de la fecha dice **«La revisión de las … usó el …: N casos en la tanda, que vencen el …»**.
- En la portada de Repartir, el avance de la tanda ya no dice «La tanda todavía no arranca».

## 3 · La decisión «b» como PRB2 (2 minutos)

- En **el libro del clon** (la hoja de cálculo), menú **WMS Admin V15** → **🧪 Entorno de pruebas** →
  **«Política: registrar «b» como PRB2»**.
- Te dice el grupo y sus casos, y pregunta. Di que sí: dice **«Recibida»**.
- Después de la revisión siguiente, en **«Tanda y política»**: el grupo ya no espera, y en **Decisiones** sale «b»,
  usuario PRB2, con su porqué.
- Esos casos salen ahora con su dueño (Logística del 202) y 7 días hábiles.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
