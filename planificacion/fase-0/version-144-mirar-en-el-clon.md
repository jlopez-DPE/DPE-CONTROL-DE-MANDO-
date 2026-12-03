# Versión 144 del clon — lo que hay que mirar (10 minutos, sin consola)

Reemplaza a la hoja de la 143, que no se llegó a mirar: aquí va todo junto. Sirve también de ensayo del viernes: vas por
el mismo camino que en la presentación.

**Qué trae la 144:**

- **Centro de mando:** la «Pérdida abierta» y el «Por cerrar» de arriba son **solo del día a día**. El rezago va justo
  debajo, en su propia línea, con su dinero. Así en la Directiva y en la Sucursal.
- **Coordinador:** su recuadro «El rezago, aparte» dice ahora el dinero del rezago.
- **Por dentro, sin cambio en pantalla (03/12, rediseño R1, paso 1):** el WMS ya entiende el archivo del cierre de
  antes y el nuevo. Es lo que deja cambiar el cierre al formato nuevo sin que salga el aviso de dato viejo.

**Lo que traía la 143, sin mirar todavía:** el margen del Kárdex sin ITBIS y «Quién responde».

**Lo que ya se probó solo, dentro del clon:** las pruebas automáticas S y E (todo bien, 03/12 a las 3:42 p. m.); F y G
corren esta noche. Eso no hay que repetirlo.

**Publicada:** en la V40 del clon el 03/12 a las 3:43 p. m., con S y E (las reglas de estos días). Si F o G salen mal
esta noche, la V40 vuelve a la 143.

**Si solo tienes un minuto:** haz el paso 1 y el 2. En el 2, además, mira que **arriba a la derecha** diga «Revisado a
las …» con una hora de hace menos de media hora, y que **no salga** la franja amarilla «… el cierre no ha publicado
desde entonces».

**Antes de empezar:** recarga el clon con **Ctrl + Shift + R** y entra como **Admin**.

---

## 1 · La página y el Kárdex (1 minuto y medio)

- **Debe salir** tu pantalla de siempre, sin ningún aviso de error.
- **Monitor Global** → pestaña **Kárdex** → un producto que se venda mucho → **Buscar**.
- **Debe salir,** en las ventas, **el porcentaje de margen.**

## 2 · La Directiva (1 minuto y medio)

- Abre **Centro de mando** → arriba, el botón **6 · Directiva**.
- **Debajo de «Pérdida abierta»** debe decir «… casos abiertos **del día a día**».
- **Justo debajo de los tres montos,** en un recuadro de rayas: **«El rezago, aparte: pérdida RD$ … y por cerrar RD$ …
  No está en los montos de arriba.»**
- **En la tabla «Por sucursal»,** debajo del título, debe decir «… la pérdida y lo por cerrar, solo del día a día».

## 3 · Sucursal, Coordinador y Almacén (1 minuto y medio)

- Botón **5 · Encargado de Sucursal** → en «Sucursal», elige la **202**.
  - La frase de arriba debe decir «… de pérdida abierta **del día a día** …».
  - Debajo de las tres cifras, el recuadro **«El rezago, aparte: …»**.
- Botón **4 · Coordinador** → baja hasta el recuadro **«El rezago, aparte»**.
  - Su último renglón debe decir **«Su dinero: pérdida RD$ … y por cerrar RD$ …»**.
- Botón **3 · Encargado de Almacén** → en «Almacén», elige el **203**.
  - **No debe salir ni un RD$.**

## 4 · «Mantenimiento» (1 minuto)

- En **Admin · Repartir**, baja hasta el final y abre **Mantenimiento**.
- **Debe decir:** «Reloj: instalado», la última vuelta hace menos de 10 minutos y «Versión que corre el reloj: la del
  3/12, … · la misma de esta página».

## 5 · «Quién responde» (4 minutos)

- En **el libro del clon** (la hoja de cálculo): menú **WMS Admin V15** → **🧪 Entorno de pruebas** → **Centro de mando:
  poner los responsables de prueba** → **Sí**. Si un renglón dice «NO existen» o «NO se pudieron poner», sigue y me lo
  copias.
  - **Ojo:** desde ahí tu usuario es de nivel 4. Al entrar cae en la portada del Coordinador; «Admin · Repartir» sigue
    arriba.
- En la página: **Admin · Repartir** → abre **Quién responde**.
  - **Debe salir:** «2 avisos · no impiden guardar», los botones **101, 102, 202 y 203**, y «Cambios de los últimos 7
    días».
- Pulsa **203** → **Dueños del 203**, renglón **Despacho**, casilla **Dueño**: elige **PRB1**.
  - **Debe decir** «Guardado.».
- **Escalera y firmas del 203** → **Segunda firma · titular**: elige el **2**.
  - **No debe guardar.** Sale en rojo: «El nivel 4 (Coordinador de Operaciones) no firma ajustes…».
- **Para dejarlo como estaba:** en el libro, corre otra vez **Centro de mando: poner los responsables de prueba** →
  **Sí**.

## 6 · Con un usuario que no ve montos (1 minuto)

- Entra con **PRB1**.
- **Kárdex** del mismo producto: **no deben salir** los porcentajes de margen.
- **Centro de mando:** **no debe ver** «Quién responde» ni ningún RD$.

---

**Qué me dices:** «bien», o el número del paso que no salió como dice aquí.
