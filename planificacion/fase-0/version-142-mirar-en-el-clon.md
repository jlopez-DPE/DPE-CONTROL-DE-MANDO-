# Versión 142 del clon — lo que hay que mirar (4 minutos, sin consola)

Reemplaza a las hojas de la 139 y de la 140, que no se llegaron a mirar: aquí va todo junto.

**Qué trae la 142 (y la 141):**

- **El Kárdex enseña el margen de cada venta.** Antes todas salían «sin dato».
- **«Quitar el reloj» pregunta antes** y deja su fila en la auditoría.
- **Los correos del clon ya no salen.** Se anotan en la hoja `WMS_Auditoria`.

**Qué traían la 139 y la 140, que siguen sin mirar:**

- El Monitor se carga al abrirlo.
- «Mantenimiento» dice cuándo dio el reloj su última vuelta y qué versión corre. Ya no instala el reloj.
- A quien no ve montos: las diferencias de un conteo sin dinero, el tablero «Calidad» sin dinero y el Expediente sin
  ventas con merma.
- Guardar un renglón tarda medio segundo.

**Lo que ya se probó solo, dentro del clon:** las pruebas S, E, F y G de la autoprueba. Eso no hay que repetirlo.

**Lo que solo se ve con los ojos** es lo de abajo. Antes de empezar: recarga el clon con **Ctrl + Shift + R**.

---

## 1 · La página arranca (20 segundos)

- Sale la pantalla de acceso. Entra como Admin.
- **Debe salir** tu pantalla de siempre, sin ningún aviso de error.

## 2 · El Monitor y el Kárdex (1 minuto)

- Pulsa **Monitor Global** en el menú de la izquierda.
- **Debe decir** «Cargando…» un momento y después salir el Monitor con sus pestañas.
- Abre la pestaña **Kárdex**, busca un producto que se venda mucho y pulsa **Buscar**.
- **Debe salir** su Kárdex, y **en las ventas, el porcentaje de margen** (antes no salía ninguno).
- Ve a otra pantalla y vuelve al Monitor. **Debe salir al momento,** sin «Cargando…».

## 3 · «Mantenimiento» (1 minuto)

- Abre **Centro de mando**. Baja hasta el final y abre **Mantenimiento**.
- **Debe decir:**
  - «Reloj: instalado».
  - «Última vuelta del reloj: a las …» (una hora de hace menos de 10 minutos).
  - «Versión que corre el reloj: la del 1/12, … · la misma de esta página».
  - «Señal del reloj: correcta».
- **No debe haber** ningún botón que diga «Instalar».
- Pulsa **«Quitar el reloj»**. **Debe preguntar** «¿Quitar el reloj del Centro de mando?». **Contesta Cancelar.**
- El botón debe seguir ahí y nada debe cambiar.

## 4 · Con un usuario que no ve montos (1 minuto)

- Entra con un usuario **que no vea montos** (PRB1, o un usuario de almacén que tenga el Monitor).
- **Kárdex** del mismo producto: **no deben salir** los porcentajes de margen.
- **Reportes** → **Expediente de producto** → escribe el producto → **Generar** → **Ver el detalle técnico**.
- En **Cerco transaccional**: **no debe salir** la ficha «N ventas con merma» ni la tabla «Ventas con merma».

## 5 · El aviso de «Sin guardar» (1 minuto)

- Abre un conteo que esté en «Conteo Iniciado» (cualquiera de prueba).
- **Apaga el wifi.** Escribe una cantidad en un renglón y sal de la casilla.
- **Debe salir** debajo, en ámbar, «Guardando otra vez…». A los 20 segundos pasa a rojo: «Sin guardar · tocar para
  reintentar».
- **Enciende el wifi,** espera 10 segundos y toca el aviso rojo. **Debe irse.**

---

**Aparte, cuando quieras (3 minutos):** el reingreso con la sesión vencida. Su hoja: `reingreso-mirar-en-el-clon.md`.

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí. Si es el 3, dime lo que dice la línea
«Versión que corre el reloj».
