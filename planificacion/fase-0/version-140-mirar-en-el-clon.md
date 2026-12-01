# Versión 140 del clon — lo que hay que mirar (3 minutos, sin consola)

Reemplaza a la hoja de la 139, que no se llegó a mirar: aquí va todo junto.

**Qué trae la 140:**

- **«Mantenimiento» ya no instala el reloj.** El botón «Instalar» se quitó: el reloj se instala desde el menú del libro.
- **«Mantenimiento» dice cuándo dio el reloj su última vuelta y qué versión corre.**
- **El Expediente, sin ventas con merma para quien no ve montos:** ni la tabla ni la cuenta.

**Qué traía la 139, que sigue sin mirar:**

- **El Monitor se carga al abrirlo.** Ya no viaja con la página: la página pesa la mitad.
- **Las diferencias de un conteo y el tablero «Calidad», sin dinero para quien no ve montos.**
- **Guardar un renglón tarda medio segundo** (eran dos o tres).

**Lo que ya se probó solo, dentro del clon:** las pruebas E, F y G de la autoprueba. Eso no hay que repetirlo.

**Lo que solo se ve con los ojos** es lo de abajo. Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

---

## 1 · La página arranca (20 segundos)

- Sale la pantalla de acceso. Entra como Admin.
- **Debe salir** tu pantalla de siempre, sin ningún aviso de error.

## 2 · El Monitor abre (40 segundos)

- Pulsa **Monitor Global** en el menú de la izquierda.
- **Debe decir** «Cargando…» un momento y después salir el Monitor con sus pestañas.
- Abre la pestaña **Kárdex**, busca un producto y pulsa **Buscar**. **Debe salir** su Kárdex.
- Ve a otra pantalla y vuelve al Monitor. **Debe salir al momento,** sin «Cargando…».

## 3 · «Mantenimiento» (40 segundos)

- Abre **Centro de mando**. Baja hasta el final y abre **Mantenimiento**.
- **Debe decir:**
  - «Reloj: instalado».
  - «Última vuelta del reloj: a las …» (una hora de hace menos de 10 minutos).
  - «Versión que corre el reloj: la del 1/12, … · la misma de esta página».
  - «Señal del reloj: correcta».
- **Los botones:** «Cargar ahora», «Quitar el reloj» y «Cifras para el cotejo». **No debe haber** ninguno que diga
  «Instalar». **No pulses «Quitar el reloj».**

## 4 · El Expediente, con un usuario que no ve montos (40 segundos)

- Entra con un usuario **que no vea montos** (PRB1, o un usuario de almacén que tenga el Monitor).
- Abre **Monitor Global** → **Reportes** → **Expediente de producto**.
- Escribe un producto que se venda mucho y pulsa **Generar**. Abre **Ver el detalle técnico**.
- En **Cerco transaccional**: **no debe salir** la ficha «N ventas con merma» ni la tabla «Ventas con merma».
- Lo demás del cerco (traslados, recepciones, packing) sale como siempre.

## 5 · El aviso de «Sin guardar» (1 minuto)

- Abre un conteo que esté en «Conteo Iniciado» (cualquiera de prueba).
- **Apaga el wifi.** Escribe una cantidad en un renglón y sal de la casilla.
- **Debe salir** debajo, en ámbar, «Guardando otra vez…». A los 20 segundos pasa a rojo: «Sin guardar · tocar para
  reintentar».
- **Enciende el wifi,** espera 10 segundos y toca el aviso rojo. **Debe irse.**

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí. Si es el 3, dime lo que dice la línea
«Versión que corre el reloj».
