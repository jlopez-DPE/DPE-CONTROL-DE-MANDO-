# Fase 0 · Segunda tanda — notas para cuando toque

**Fecha:** 26/11/2026. **Estado:** apuntes. La prueba de la tanda 1 dentro del clon pasó el mismo 26/11, y **el plan
de la tanda 2 ya está escrito: `tanda-2-plan.md`, a la espera del visto bueno.** Nada de esto se programa antes.

Aquí se guarda lo que la primera tanda dejó dicho o encontrado para la segunda (la de `_sesion_`: que cada función
pública pida una sesión viva).

## Decidido por la dirección (26/11/2026)

1. **La sesión se renueva con cada uso.** Dura 6 horas desde la **última acción**, no desde que la persona entró.
2. **Nadie debe quedar fuera a mitad del turno.** Cuando todas las funciones pidan sesión, una sesión vencida corta el
   trabajo: por eso la renovación va antes, o en el mismo cambio, que la exigencia.

## Decidido por la dirección (26/11/2026, mediodía)

1. **Lo que entra en la tanda 2:** la sesión que se renueva con el uso, `_sesion_` en todas las funciones públicas, y
   `WMS_Auditoria` con `CasoID` y candados.
2. **Cuándo:** después de la prueba de la tanda 1 dentro del clon (la hace esta semana quien entra como Admin).
   **Plan primero, sin programar.**
3. **El % de margen del Kárdex cuenta como monto:** solo lo ve quien ve montos. Va en esta tanda.
4. **`prepararClon`, `anonimizarUsuarios` y `olvidarOrigenDelClon` necesitan guardia antes de que alguien más entre al
   clon.** Hoy el clon solo abre con la cuenta de su dueño, y M2 se prueba así, sin piloto.
5. **Nada sube al original hasta que el Centro de Mando esté completo.** La tanda 2, como la 1, se queda en el clon.

### Cómo está hoy (medido en el clon, versión 126 más la tanda 1)

- La sesión se guarda una sola vez, al entrar: `Auth.js`, la caché del script, llave `wms_tok_<token>`, 6 horas
  (`ACCESO_SESION_S = 21600`). Nadie la vuelve a guardar: a las 6 horas de haber entrado, se acaba.
- La leen, cada uno por su cuenta, diez lugares en siete archivos: `Auth.js` (cuatro), `Controller_Reportes.js`
  (`_reporteSesionViva_`), `Controller_Mando.js`, `Controller_Manual.js`, `Controller_Usuarios.js`,
  `Controller_Turnos.js` y `Controller_Expediente.js`.
- Desde la tanda 1, `getReporteSeguro` ya no contesta sin sesión: dice «Tu sesión venció. Vuelve a entrar.»

### Lo que hay que resolver al planear

- **Un solo lugar que lea y renueve** (`_sesion_(token)`): lee la caché y la vuelve a guardar por 6 horas. Los diez
  lugares de arriba pasan a llamarlo.
- **6 horas es el tope de la caché de Apps Script.** No se puede guardar por más; renovar es volver a guardar.
- **La caché puede soltar una entrada antes de tiempo** (Google no la garantiza). Hoy casi no se nota, porque pocas
  funciones piden sesión. Cuando la pidan todas, hay que decidir qué pasa si la caché la pierde: o la pantalla vuelve a
  pedir la clave sin perder lo que la persona estaba haciendo, o la sesión se guarda en un sitio que no se borre solo.
- **El navegador debe saber que la sesión venció** y decirlo igual en todas las pantallas, con el mismo texto de la
  tanda 1.

## Lo que la tanda 1 dejó para esta

| Qué | Por qué no entró en la tanda 1 |
|---|---|
| `enviarHojaConteoManual` | La llama el navegador (`JS_Ejecucion.html`, el botón «Enviar»): no se puede volver privada; necesita sesión |
| `ejecutarSetupDesdeMenu` | Es del menú del libro, pero corre `crearEstructuraBaseDatos` antes de preguntar si hay menú |
| `verificarConexionSIC` | Pública; no entrega datos, pero prueba la conexión al SIC a quien la llame |
| `instalarDisparadorExportacion`, `quitarDisparadorExportacion`, `verificarExportador` | Públicas; no entregan datos, pero ponen y quitan el disparador de la copia |
| Las funciones de disparador (`trigger*`: correo de la mañana y de la tarde, vencimiento) | Depende de la prueba del disparador con «_» final (cambio 8 de la tanda 1): si un disparador puede llamar a una privada, se renombran; si no, llevan la guardia `_esDisparoReal_` |
| El resto de las funciones públicas (unas 400) | Son la tanda 2 propiamente: sesión en cada una |

### Visto de paso (no se tocó: la tanda 1 no cambia lo que ve nadie)

- **El Kárdex enseña el % de margen de cada venta** a cualquiera que tenga la pantalla, vea o no montos. Su respuesta no
  trae la lista `data`, así que el quitador de montos no la toca. **Decidido el 26/11 (mediodía): cuenta como monto.**
  Viaja en `movimientos[].margenPct` y `auditVentas`, y la pantalla lo pinta y lo exporta (`JS_Monitor.html`).
- **En el clon hay tres funciones de menú que el original no tiene** (`prepararClon`, `anonimizarUsuarios`,
  `olvidarOrigenDelClon`). Son públicas. **Decidido el 26/11 (mediodía): llevan guardia antes de que alguien más entre al
  clon.**
- **Un disparador creado por código sí puede llamar a una función privada** (probado en el clon el 26/11/2026: pedido a
  las 12:04:43, corrió a los 89 segundos con el sobre de un disparador de verdad). Donde el proyecto puede crear sus
  disparadores por código, las funciones de disparador se pueden renombrar con «_» y reinstalar.
- **El editor no ofrece funciones privadas al agregar un activador** (mirado en el clon el 26/11/2026: la lista de
  «Añadir activador» no enseña ninguna terminada en «_»).
- **En el original los disparadores se crean a mano, en el editor** (no trae el permiso para crearlos por código). Por
  lo de arriba, allí una función de disparador no puede llevar «_» si se sigue creando a mano. Hay dos caminos, y los
  decide la dirección al ver el plan: darle al original el permiso de disparadores y crearlos por código, o dejar el
  nombre y poner la guardia `_esDisparoReal_` (la que ya lleva `exportarInstantaneaADrive`).
- **Un activador creado desde el web app corre la versión publicada; uno creado en el editor corre el código del
  editor** («Encabezado»). En el clon, `mandoCargarPublicacion` dice «Versión 127» y los demás, «Encabezado».
- **Funciones de disparador que hoy son públicas y sin guardia, en el clon:** `turnosRecoger` y
  `turnosPublicarProveedores` (módulo de turnos; el original no lo tiene) y `mandoCargarPublicacion` (esta sí tiene su
  guardia propia).
- **En el clon hay un activador viejo que falla siempre:** `motorImportarAutomatico`, una función que no existe en el
  código. No es de la Fase 0; conviene borrarlo.

**Lo que la dirección no ha nombrado para la tanda 2** (sigue fuera hasta que lo diga): el envoltorio del token en el
navegador, `FechaCierre` y `UsuarioCierre`, el contador de recuentos, los correos rotos, las claves, las fotos
compartidas, el acceso del web app y bajar ADMINs. El envoltorio del token lo va a pedir `_sesion_` en todas las
funciones: se pregunta al presentar el plan.
