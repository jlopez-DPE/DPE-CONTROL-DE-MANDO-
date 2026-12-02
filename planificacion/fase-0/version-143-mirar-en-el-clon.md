# Versión 143 del clon — lo que hay que mirar (dos partes de 5 minutos, sin consola)

Reemplaza a la hoja de la 142 y a la de «Quién responde» (M2, bloque 1), que no se llegaron a mirar. Aquí va todo junto.
Las dos partes se pueden hacer en momentos distintos.

**Qué trae la 143:**

- **Kárdex:** el margen de cada venta se calcula sobre el precio **sin ITBIS**. Los porcentajes salen más bajos que en la
  142.
- **Kárdex:** los renglones de una misma venta salen en el orden del SIC. Enseña todo lo que tiene el kárdex del SIC.
- **Centro de mando:** la sección **«Quién responde»**, solo para el Admin.
- **En el clon,** el código de acceso por correo solo sale a la dirección de quien prueba.

**Lo que traía la 142, sin mirar todavía:** el margen en el Kárdex, el Monitor que se carga al abrirlo, «Mantenimiento»
con la última vuelta del reloj, «Quitar el reloj» que pregunta antes, y nada de montos para quien no los ve.

**Lo que ya se probó solo, dentro del clon:** las pruebas S, E, F y G de la autoprueba (todo OK). Eso no hay que
repetirlo.

**Publicada:** el 02/12/2026 a las 7:19 p. m., versión 143.

**Antes de empezar:** recarga el clon con **Ctrl + Shift + R**.

---

# Parte 1 · El WMS (5 minutos)

## 1 · La página arranca (20 segundos)

- Entra como Admin.
- **Debe salir** tu pantalla de siempre, sin ningún aviso de error.

## 2 · El Monitor y el Kárdex (1 minuto y medio)

- Pulsa **Monitor Global** en el menú de la izquierda.
- **Debe decir** «Cargando…» un momento y después salir el Monitor.
- Abre la pestaña **Kárdex**, busca un producto que se venda mucho y pulsa **Buscar**.
- **Debe salir,** en las ventas, **el porcentaje de margen.**
- Ve a otra pantalla y vuelve al Monitor. **Debe salir al momento,** sin «Cargando…».

## 3 · «Mantenimiento» (1 minuto)

- Abre **Centro de mando**. Baja hasta el final y abre **Mantenimiento**.
- **Debe decir:**
  - «Reloj: instalado».
  - «Última vuelta del reloj: a las …» (hace menos de 10 minutos).
  - «Versión que corre el reloj: la del 2/12, … · la misma de esta página».
- **No debe haber** ningún botón que diga «Instalar».
- Pulsa **«Quitar el reloj»**. **Debe preguntar** «¿Quitar el reloj del Centro de mando?». **Contesta Cancelar.**
- Nada debe cambiar.

## 4 · Con un usuario que no ve montos (1 minuto y medio)

- Entra con **PRB1** (no ve montos).
- **Kárdex** del mismo producto: **no deben salir** los porcentajes de margen.
- **Reportes** → **Expediente de producto** → escribe el producto → **Generar** → **Ver el detalle técnico**.
- En **Cerco transaccional**: **no debe salir** «Ventas con merma».

---

# Parte 2 · «Quién responde» (5 minutos)

## 5 · Poner la tabla de prueba (1 minuto)

- Abre **el libro del clon** (la hoja de cálculo, no la página).
- Menú **WMS Admin V15** → **🧪 Entorno de pruebas** → **Centro de mando: poner los responsables de prueba** → **Sí**.
- **Debe salir** un resumen. Si algún renglón dice **«NO existen»** o **«NO se pudieron poner»**, sigue y me lo copias.
- **Ojo:** desde ahí el usuario 2 es de nivel 4. Al entrar cae en la portada del Coordinador.

## 6 · Abrir «Quién responde» (1 minuto)

- Entra **como Admin** → **Centro de mando** → arriba, **Admin · Repartir**.
- Baja y abre **Quién responde**.
- **Debe salir:** «2 avisos · no impiden guardar», los botones **101, 102, 202 y 203**, y «Cambios de los últimos 7
  días».

## 7 · Poner un dueño y una segunda firma (2 minutos)

- Pulsa **203**.
- **Dueños del 203**, renglón **Despacho**, casilla **Dueño**: elige **PRB1**.
  - **Debe decir** «Guardado.» y salir un aviso nuevo.
- **Escalera y firmas del 203**, casilla **Segunda firma · titular**: elige el **2**.
  - **No debe guardar.** Sale en rojo: «El nivel 4 (Coordinador de Operaciones) no firma ajustes…».
- **Cambios de los últimos 7 días:** arriba debe estar el dueño que pusiste, con tu número.

## 8 · Como alguien que no es Admin (30 segundos)

- Entra con **PRB1** y abre **Centro de mando**.
- **No debe ver** «Quién responde».

## 9 · Dejar la tabla como estaba (30 segundos)

- En el libro del clon, corre otra vez **Centro de mando: poner los responsables de prueba** → **Sí**.
- **Debe decir** que puso los datos. La tabla vuelve a la que confirmó la dirección.

---

**Lo que no vas a ver todavía:** el dueño de cada caso en «Repartir» tarda hasta 35 minutos (el reloj del clon saca la
tabla cada 5 minutos y el cierre la lee cada 30).

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
