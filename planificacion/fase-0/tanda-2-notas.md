# Fase 0 · Segunda tanda — notas para cuando toque

**Fecha:** 26/11/2026. **Estado:** apuntes. No hay plan ni visto bueno todavía: nada de esto se programa.

Aquí se guarda lo que la primera tanda dejó dicho o encontrado para la segunda (la de `_sesion_`: que cada función
pública pida una sesión viva).

## Decidido por la dirección (26/11/2026)

1. **La sesión se renueva con cada uso.** Dura 6 horas desde la **última acción**, no desde que la persona entró.
2. **Nadie debe quedar fuera a mitad del turno.** Cuando todas las funciones pidan sesión, una sesión vencida corta el
   trabajo: por eso la renovación va antes, o en el mismo cambio, que la exigencia.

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
  trae la lista `data`, así que el quitador de montos no la toca. Hay que decidir si eso es un monto.
- **En el clon hay tres funciones de menú que el original no tiene** (`prepararClon`, `anonimizarUsuarios`,
  `olvidarOrigenDelClon`). Son públicas. El clon solo abre con la cuenta de su dueño, pero conviene ponerles la guardia de
  menú cuando se cierre el resto.
- **En el original los disparadores se crean a mano, en el editor** (no trae el permiso para crearlos por código). Lo que
  decide cómo se cierran las funciones de disparador allí es si el editor ofrece una función terminada en «_» al agregar
  un activador. Se mira en el clon (parte 3 de la hoja de prueba de la tanda 1).

Lo que **no** es de la Fase 0 sigue fuera: `WMS_Auditoria`, los candados, `FechaCierre` y `UsuarioCierre`, el contador de
recuentos, los correos rotos, las claves, las fotos compartidas, el acceso del web app y bajar ADMINs.
