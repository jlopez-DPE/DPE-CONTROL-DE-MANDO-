# Fase 0 · Tanda 2 · Bloque C — sesión en las funciones que llama el navegador

**Fecha:** 26/11/2026. **Estado al 30/11/2026, 12:14 p. m.:** C1 a C6 probados dentro del clon; C7, C8 y C10 en el clon
(versión 134), esperando la prueba de 5 minutos que cierra el bloque. **C9 y C11, aplazados** (el porqué, en
`tanda-2-plan.md`). Es el detalle del bloque C del plan
aprobado (`tanda-2-plan.md`): cómo se hace y en qué orden. El mapa sale de `mapa_bloque_c.py`.

**Cómo va la cuenta (30/11/2026, con C7, C8 y C10):** las 78 funciones públicas que nombra alguna página piden sesión.
Ninguna recibe del navegador quién es el usuario y ninguna se llama sin el envoltorio. De ellas, 43 reciben el token del
envoltorio (la lista `WMS_CON_TOKEN`) y 35 todavía «a mano» desde su pantalla (C9).

## Lo que hay (clon, después de los bloques A y B)

| | Cuántas |
|---|---|
| Funciones públicas que nombra alguna página | 80 |
| Ya miran la sesión (30 reciben el token de primero; 5, de último) | 35 |
| **No la miran** | **45** (dos son falsas alarmas: `formatMoney` y `_stripMoney`) |
| De las 45, las llama además otra función del servidor | 16 (dos son las falsas alarmas) |
| Reciben del navegador quién es el usuario | 14 |
| Se llaman sin pasar por el envoltorio, o con el nombre armado en la página | 8 |

## Cómo se hace

**1. En el servidor, cada función se parte en dos: la puerta y el trabajo.**

- La puerta conserva el nombre de siempre, recibe el token de primero, pide la sesión y llama al trabajo.
- El trabajo es privado (`nombre_`), recibe la sesión y hace lo que la función hacía. El usuario sale de la sesión.
- Las otras funciones del servidor llaman al trabajo, no a la puerta: ellas ya saben quién es, o son un disparador.
- Las 14 que reciben «usuarioId» conservan ese puesto en la puerta, para no tocar las pantallas, pero lo ignoran.

**2. En el navegador, el token lo pone el envoltorio, y la migración va con una lista.**

- `runGoogleScript` pone el token de primero **solo a las funciones de una lista**, que crece pantalla por pantalla.
- Así cada pantalla es un commit que se puede volver atrás solo.
- Al final la lista se borra: el token va en toda llamada, menos en las cinco de antes de entrar.
- Las llamadas directas a `google.script.run` (`Global_JS.html`, `Modal_ExtraEjecucion.html`) y las que arman el
  nombre en la página (los Excel del Monitor, cerrar con ajuste o con recuento) pasan todas por el envoltorio.

**3. Si la sesión venció, la pantalla pide la clave ahí mismo y repite la llamada.**

- El envoltorio reconoce «Tu sesión venció. Vuelve a entrar.», abre el acceso encima de la pantalla y, al entrar,
  repite la llamada que falló. La persona no pierde lo que estaba haciendo.

**4. El permiso de pantalla, con cuidado.**

- Primer paso: toda función pide sesión viva. Eso ya cumple «ninguna función contesta sin sesión».
- Segundo paso, función por función: el permiso de la pantalla que la usa y el almacén del conteo o de la recepción.
  Una función que usan dos pantallas acepta cualquiera de las dos.
- Antes de exigir un permiso se mira cómo decide hoy el menú qué pantallas ve cada quien: un permiso mal puesto deja a
  alguien sin poder trabajar.
- **Cómo va (30/11/2026, con C6):** el primer paso está en las 28 funciones con puerta. El segundo solo donde el almacén
  llega como dato (crear un cíclico o una recepción). En el conteo y en Logística, donde habría que ir a buscar de qué
  almacén es la tarea, **no se exige todavía**: no hay con qué comprobar que nadie cuenta hoy tareas de un almacén que no
  tiene en su lista. Cuando `WMS_Auditoria` (bloque E) lleve unas semanas anotando quién toca qué, se decide con datos.

## El orden, de menor a mayor riesgo

| # | Pantalla | Funciones | Escriben |
|---|---|---|---|
| C1 | El envoltorio, la lista y el reingreso | — | — |
| C2 | Mis tareas | `obtenerMisConteos` | No |
| C3 | Cíclico | `crearTareaCiclico`, `crearInventarioPorClase`, `crearInventarioGeneral`, `buscarProductosAvanzadoEx`, `buscarProductosAvanzado` | Tres |
| C4 | Recepción | `getOrdenesPendientes`, `getProductosProveedor`, `getSucursalesVirtuales`, `crearTareaRecepcion`, `enviarReporteTransito` | Una, y un correo |
| C5 | Logística | `getRecepcionesPendientesLogistica`, `obtenerDetalleCierreLogistico`, `guardarLogisticaAlmacen`, `cerrarConciliacionCompras` | Dos |
| C6 | Conteo | `obtenerDetalleConteo`, `getEstadoLogistico`, `getHeaderInfoRapido`, `guardarAvanceConteo`, `calcularDiferencias`, `guardarReferenciaSIC`, `guardarYFinalizar`, `cerrarConRecuento`, `cerrarConAjuste`, `cancelarConteo`, `registrarImpresionConteo`, `agregarProductoExtraConteo`, `enviarHojaConteoManual` | Ocho, y dos correos |
| C7 | Monitor | `getTrazabilidadJerarquica`, `getDashboardCalidad`, `buscarProductosSQL`, `enviarKardexPDF`, `enviarReportePDF`, `enviarSeguimientoPDF`, los seis Excel, `crearCiclicoDesdeConteosCierre` | Siete, y tres correos |
| C8 | Lo común | `getFiltrosDisponibles`, `getProveedoresCache` | No |
| C9 | Las 35 que ya llevan token | Tablero, Diferencias, Expediente, IA, Centro de mando, Manual, Turnos, Usuarios y `getReporteSeguro`: dejan de recibirlo a mano; las cinco que lo reciben de último pasan a primero | — |
| C10 | Falsas alarmas | `formatMoney` y `_stripMoney` del servidor, privadas: el navegador tiene las suyas | — |
| C11 | El cierre | La lista se borra: el token va siempre. La prueba que recorre todas las públicas | — |

El conteo (C6) es el que más se usa y el que más escribe: va después de tres pantallas más simples, con el patrón ya
probado dentro del clon.

## Cómo se prueba cada pantalla

- Por función: sin token no contesta; con el token de otra persona, el usuario que queda anotado es el de la sesión y no
  el que mandó el navegador; con la sesión vencida la pantalla pide la clave y la llamada se repite.
- La pantalla, con las comprobaciones de DOM de mentira donde existen, y dentro del clon por quien entra como Admin y con
  un usuario de almacén.
- Antes y después: cuánto tarda guardar un renglón de un conteo.
- **La página entera, antes de cada subida al clon (desde el 30/11/2026):** `node pruebas_wms/manual/recorrido.js`. Abre
  el WMS de verdad en un Edge sin ventana, con un servidor de mentira que exige la sesión igual que el de verdad
  (`simulador.js` lee la lista `WMS_CON_TOKEN`). Recorre las 14 pantallas de las fotos del manual, la página recién
  cargada con la entrada por el formulario, y la sesión que vence con la pantalla abierta. En cada una: ninguna función
  con puerta llegó sin sesión, a nadie se le pidió la clave otra vez, la consola quedó limpia y la pantalla trae lo suyo.
  Con `WMS_DIR=<carpeta>` corre contra otra versión bajada del clon.

## Qué mirar antes de ponerle puerta a una función

Lo que enseñó el error de la versión 130 (30/11/2026):

1. **Quién la llama al cargar la página.** `DOMContentLoaded` y el código suelto de cada `JS_*.html` corren antes de que
   alguien entre. Hoy hay tres: el de `Global_JS.html` (retoma la sesión), el de `JS_Recepcion.html` (pedía las
   sucursales; ya espera a `initData`) y el de `JS_Monitor.html` (arma los filtros y espera, mirando cada segundo, a que
   `initData` llene `mapFiltros`; no llama al servidor).
2. **`initData()`** (al entrar) pide `getProveedoresCache` y `getFiltrosDisponibles` con `google.script.run` directo: son
   el paso C8 y hay que pasarlas por el envoltorio en ese mismo cambio.
3. **Las llamadas directas** a `google.script.run` que no pasan por `runGoogleScript`: no llevan el token.
4. Correr el recorrido: si algo de eso se escapó, sale en «ninguna función con puerta llegó sin sesión».
