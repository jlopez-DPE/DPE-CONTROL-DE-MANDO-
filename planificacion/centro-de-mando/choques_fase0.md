# Choques entre la Fase 0 y el Centro de mando (M1 a M4)

**Lista de control interna.** **Fecha:** 26/11/2026 (primera versión: 24/11/2026).

**Cambio de plan del 26/11/2026:** la Fase 0 ya no la hace otra persona. La hago yo, con el dueño del WMS, que es el único
que publica. Este documento se escribió para esa otra persona (por eso habla de «tú»): **ya no hay a quién avisar**. Lo
que pedía coordinar entre dos, ahora se hace en orden: primero la Fase 0, después M1. Se queda como lista de control: lo
que M1 tocó, las reglas de hojas y columnas, y el orden de las subidas. El plan de la primera tanda de la Fase 0 está en
`planificacion/fase-0/tanda-1-plan.md`.

Los dos trabajos tocan el mismo proyecto de Apps Script. Esta lista dice qué no renombrar sin revisar, qué hojas y
columnas no mover y en qué orden subir.

**Dónde está cada etapa (26/11/2026):**

- **M1 «Ver» está en el clon desde el 25/11/2026** (implementación V40; versión 126 desde el 26/11) y el cierre de la
  laptop publica en cada revisión. Lo que tocó de los archivos que ya existían está en la sección F, línea por línea.
- **Al original no ha subido nada de M1, y nada sube hasta que el Centro de Mando esté completo** (decisión de la
  dirección, 26/11/2026, mediodía). Ni M1 ni la tanda 1 de la Fase 0: las dos se quedan en el clon (sección G).
- **La primera tanda de la Fase 0 está en el clon desde el 26/11/2026 a las 12:01 p. m.** (implementación V40; versión
  128 desde las 12:58 p. m.; un commit por cambio; sección I). La prueba dentro del clon pasó ese mismo día
  (`planificacion/fase-0/tanda-1-resultados.md`). El paquete del original no se arma todavía.
- M2, M3 y M4 no están programados.

## Cómo está el código hoy

- El 24/11 bajé el editor del WMS original (`clasp pull` a una carpeta aparte, solo lectura). Son 70 archivos.
- Es **igual a la versión 140** publicada el 23/11 e **igual a `codigo_snapshot/`** del paquete. Nadie ha cambiado nada.
- Los números de línea de abajo son de esa versión. Antes de usarlos, vuelve a bajar y compara.
- El clon de pruebas **no es una copia del original**: tiene 12 archivos que el original no tiene (9 de turnos,
  diferencias e instalación del clon, y los 3 de M1) y 15 distintos. Nunca se copia la carpeta del clon al original. Cada
  subida sale de «lo bajado del original + los archivos que cambian».

## Tres cosas que tumban algo si no se coordinan

1. **`WMS_Auditoria` deja al cierre sin datos del WMS.**
   - El exportador copia toda hoja que empiece por `WMS_` (`_expoEntra`, `Controller_Exportador.js:72`).
   - El cierre rechaza la instantánea **entera** si trae una hoja que no conoce. Pasó el 23/11 con `WMS_Usuarios_Cambios`:
     19 horas sin datos.
   - Antes de crear `WMS_Auditoria` en el original, avisa un día antes. Yo la declaro en el cierre y después tú la creas.
   - Vale para **cualquier** hoja nueva `WMS_*`, también las de prueba.
2. **Una columna nueva en medio de una hoja rompe el WMS y el cierre.**
   - El código lee las hojas por posición (columna A, B, C…).
   - El cierre exige las columnas declaradas, en su orden, al principio de cada hoja. Lo que venga después no le molesta.
   - `UsuarioCierre`, el contador de recuentos y lo que agregues: **siempre al final**. No insertar, no reordenar, no
     renombrar las que ya existen.
3. **Renombrar una función que yo llamo rompe mi código al subir.**
   - El paquete propone agregar `_` al final de 411 funciones. Varias las uso (tabla A).
   - Si renombras una de la tabla A, avisa el nombre nuevo antes de subir.

## A. Funciones que M1 a M4 van a llamar

No las cambio. Si cambian de nombre o de parámetros, se rompe lo mío.

La columna «Etapa» dice **M1 (ya)** cuando el código de M1 la llama hoy. Las demás son de las etapas que faltan.

| Función | Dónde (versión 140) | Para qué la uso | Etapa | Lo que propone el paquete |
|---|---|---|---|---|
| `getWmsSheet` | `Config.js:168` | Abrir el libro para leer y escribir `WMS_Alertas` y `WMS_KPI_Diario` | M1 (ya) | Privatizar |
| `SCRIPT_TIMEZONE` | `Config.js:12` | La fecha de hoy en el cargador | M1 (ya) | No cambia |
| `_accesoLibro_` | `Auth.js:102` | Leer `WMS_Usuarios` en cada llamada | M1 (ya) | Ya es privada |
| `_accesoFilaDeId_` | `Auth.js:192` | La fila del usuario de la sesión | M1 (ya) | Ya es privada |
| `_accesoActivo_` | `Auth.js:96` | Saber si el usuario sigue activo | M1 (ya) | Ya es privada |
| `_accesoUsuario_` | `Auth.js:347` | Almacenes y nivel del usuario, releídos de la hoja | M1 (ya) | Ya es privada. También la modifico (tabla B) |
| `_accesoCelda_` | `Auth.js:147` | Leer la celda «Nivel» por el nombre de la columna | M1 (ya) | Ya es privada |
| `_accesoAhora_` | `Auth.js:86` | La hora, para saber si el dato tiene más de una hora | M1 (ya) | Ya es privada |
| `_usuAdmins_` | `Controller_Usuarios.js:45` | Saber quién es Admin (usuarios 1 y 2) | M1 (ya) | Ya es privada |
| `_usuRol_` | `Controller_Usuarios.js:71` | El rol de la fila: el Admin además tiene que tener rol ADMIN | M1 (ya) | Ya es privada |
| `_usuColumna_` | `Controller_Usuarios.js:345` | Crear la columna «Nivel», al final, la primera vez que se guarda un nivel | M1 (ya) | Ya es privada |
| `usuariosAdmPuedo` | `Controller_Usuarios.js:64` | El navegador pregunta si enseña el botón al Admin | M1 (ya) | Queda pública con `_sesion_` |
| `EXPORT_PROP_CARPETA` | `Controller_Exportador.js:44` | La carpeta de Drive: el archivo del cierre va en su subcarpeta `centro_mando` | M1 (ya) | No cambia |
| `include` | `Main.js:20` | Cargar las pantallas nuevas | M1 (ya) | Queda pública |
| La sesión en caché, `wms_tok_<token>` | `Auth.js` | De ahí saco el número del usuario; lo demás lo releo de la hoja | M1 (ya) | Ver la tabla E |
| `limpiarID` | `Config.js:172` | Comparar números de usuario | M2 | Privatizar |
| `_accesoColumna_` | `Auth.js:112` | Leer columnas por su nombre | M2 | Ya es privada |
| `_accesoProp_` | `Auth.js:87` | Leer propiedades del script | M2 | Ya es privada |
| `_usuQuien_` | `Controller_Usuarios.js:51` | Validar la sesión de un Admin | M2 | Ya es privada |

**Dos que M1 al final no usa:** `_tokenPuedeVerMoneda` (`Auth.js:825`) y `_tokenAlmacenes` (`Auth.js:850`). M1 no se fía de
lo que guardó la sesión al entrar: relee los almacenes y el nivel de `WMS_Usuarios` en cada llamada, y los montos van por
nivel (del 4 en adelante), no por «ve montos». Por M1 las puedes privatizar o cambiar sin avisar.

| Función | Dónde (versión 140) | Para qué la uso | Etapa | Lo que propone el paquete |
|---|---|---|---|---|
| `crearCiclicoDesdeConteosCierre` | `Controller_ConteosCierre.js:645` | «Recontar» crea el conteo por aquí | M2 | Queda pública con `_sesion_`; deja de recibir el usuario del navegador |
| `getReporteSeguro` | `Controller_Reportes.js:2552` | Un caso abre el reporte que ya existe | M2 | Queda como única puerta de los reportes |
| `_REPORTES_PERMITIDOS` | `Controller_Reportes.js:2525` | La lista de reportes que se pueden abrir | M2 | Cambia al privatizar las `getReporte*` |
| `exportarInstantaneaADrive` | `Controller_Exportador.js:188` | Por aquí le llega al cierre lo que hace la gente | M2 | Queda pública con guardia de disparador |
| `obtenerMisConteos` | `Controller_Dashboard.js:300` | Los conteos del día en las portadas 1 a 3 | Sin etapa | Queda pública con `_sesion_`; cambia sus parámetros |
| `verificarVencimientoConteos` | `Controller_Automation.js:229` | No la llamo: las portadas enseñan su regla de 120 horas | — | Privatizar. Si cambia la regla, avísalo |

**En el navegador** (no son funciones del servidor, pero mis pantallas las usan):

| Función o variable | Dónde | Para qué la uso | Etapa |
|---|---|---|---|
| `runGoogleScript` | `Global_JS.html:459` | Todas mis llamadas al servidor (`mandoPortada`, `mandoAdmin`) | M1 (ya) |
| `nav` | `Global_JS.html:188` | Abrir la pantalla | M1 (ya) |
| `currentUser` | `Global_JS.html:3` | El token y el nivel | M1 (ya) |
| `showLoader` | `Global_JS.html:453` | El «Procesando…» | M2 |
| `generarReporteVisual` | `JS_Monitor.html:816` | Abrir un reporte desde un caso | M2 |
| `expedienteDesdeCartera` | `JS_Monitor.html:1888` | Abrir el Expediente de un producto | M2 |
| `ccierreExpediente` | `JS_Monitor.html:1458` | Lo mismo, con almacén | M2 |
| `repo-sucursal` (id) | `View_Monitor.html:438` | El almacén del reporte | M2 |

## B. Funciones que ya existen y que M1 a M4 van a modificar

Si tú también las tocas, hay que subir en orden (sección F).

| Función | Dónde | Qué le cambio | Etapa |
|---|---|---|---|
| `accesoEntrar` (navegador) | `Global_JS.html:85` | El botón «Centro de mando», la pantalla de entrada (`inicio`, `:157`) y limpiar la portada del usuario anterior. Detalle en F | M1 (hecho en el clon) |
| `logout` (navegador) | `Global_JS.html:164` | Una línea: borra la portada al salir (puede traer montos). **No estaba en esta tabla el 24/11** | M1 (hecho en el clon) |
| `_accesoUsuario_` | `Auth.js:347` | Agrega `nivel` a lo que recibe el navegador | M1 (hecho en el clon) |
| `usuariosAdmInicio` | `Controller_Usuarios.js:148` | Manda la lista de niveles (`niveles`) | M1 (hecho en el clon) |
| `usuariosAdmGuardar` | `Controller_Usuarios.js:183` | Guarda el nivel y lo anota en la bitácora; crea la columna «Nivel» al final si no existe | M1 (hecho en el clon) |
| `_usuFicha_` | `Controller_Usuarios.js:120` | Incluye el nivel en la ficha | M1 (hecho en el clon) |
| `_usuValidar_` | `Controller_Usuarios.js:310` | Valida el nivel (1 a 6 o vacío) | M1 (hecho en el clon) |
| `_usuVersion_` | `Controller_Usuarios.js:111` | El nivel entra en la «versión» de la ficha: si dos Admin la cambian a la vez, el segundo se entera. **No estaba en esta tabla el 24/11** | M1 (hecho en el clon) |
| `EXPORT_HOJAS_FUERA` | `Controller_Exportador.js:35` | Saca de la instantánea `WMS_Alertas` y `WMS_KPI_Diario` (M1) y, desde el 26/11, `WMS_Diferencias` y `WMS_OC_Enlaces` (el módulo de turnos) | M1 (hecho en el clon) |
| `doGet` | `Main.js:7` | Lee `?caso=` para el botón del bot | M3 |

**Lo nuevo que M1 agregó dentro de archivos que ya existían** (nombres que ya no están libres):

- `Auth.js`: la lista `ACCESO_NIVELES` y la función `_accesoNivel_(L, fila)`.
- `Controller_Usuarios.js`: `_usuNivelTexto_(n)`.
- `Index.html`: el título `menu-analisis-titulo` («Análisis»), el botón `nav-mando` y el `include('View_Mando')`.
- `View_Usuarios.html` y `JS_Usuarios.html`: el campo `usu-v-nivel`.

No toqué `instalarTriggers` (`Controller_Automation.js:211`). El disparador del Centro de mando tiene su propio instalador
(`_mandoInstalarDisparador_`). Desde el 01/12/2026 ya no se llama desde «Mantenimiento»: solo desde el menú del libro
(punto 4 de la sección G).

## C. Archivos que tocamos los dos

| Archivo | Lo que hace la Fase 0 (según el paquete) | Lo que hago yo | Riesgo |
|---|---|---|---|
| `Global_JS.html` | Un solo envoltorio que manda el token (`:459`, y las llamadas directas de `:48`, `:67` y `:209-220`) | `accesoEntrar` (`:85` a `:160`) y una línea en `logout` (`:164`). **M1 ya lo tocó en el clon: ver F** | **Alto.** Mismo bloque |
| `Controller_Exportador.js` | Privatizar `exportarInstantanea`; guardia en `exportarInstantaneaADrive`; `WMS_Auditoria` | `EXPORT_HOJAS_FUERA` (`:35`). **M1 ya lo tocó en el clon: ver F** | **Alto.** Misma línea |
| `Auth.js` | `_sesion_`; privatizar `_token*`, `getPermisosUsuario` y `getEmailsPorAlmacen`; claves | `_accesoUsuario_` (`:347`) y, encima, `ACCESO_NIVELES` y `_accesoNivel_` (14 líneas en total) | Medio |
| `Controller_Usuarios.js` | `_sesion_` en las cinco `usuariosAdm*` | El campo «Nivel» (26 líneas) | Medio |
| `View_Usuarios.html`, `JS_Usuarios.html` | Poco o nada | El campo «Nivel» (5 y 17 líneas) | Bajo |
| `Controller_ConteosCierre.js` | Sesión, candado y auditoría en `crearCiclicoDesdeConteosCierre` | La llamo desde «Recontar» (M2) | Medio |
| `Index.html` | Poco o nada | El título «Análisis», un botón del menú y un `include` (5 líneas) | Bajo |
| `Main.js` | Límite de intentos | `doGet` lee `?caso=` | Bajo |
| `WMS_Setup.js` | Guardia en el menú | Quizá la definición de las hojas nuevas (`crearEstructuraBaseDatos`, `:74`) | Bajo |
| `Controller_Inventario.js` | Casi todo: sesión, candados, auditoría, `FechaCierre`, `UsuarioCierre` | No lo toco | Cambia las hojas: ver D |
| `Controller_Dashboard.js` | `obtenerMisConteos` con sesión | No lo toco | — |
| `Controller_Automation.js` | Guardias en los `trigger*`; los dos correos rotos | No lo toco | — |
| `appsscript.json` | El acceso del web app | No lo toco | El del clon es distinto y nunca se sube |

**Archivos nuevos míos:** `Controller_Mando.js`, `View_Mando.html` y `JS_Mando.html`. Mis funciones empiezan por `mando`
(públicas) o `_mando…_` (privadas). No uses esos nombres. Tampoco las constantes `MANDO_…` ni, en el navegador, `VistaMando`
y las clases de estilo `md-…`.

**Las tres funciones públicas de M1** (las únicas que el navegador puede llamar):

| Función | Qué hace | Cómo se cuida |
|---|---|---|
| `mandoPortada(token, vista, edificio)` | Devuelve la portada del usuario de la sesión. Solo lee | Sin token válido no devuelve nada. Relee `WMS_Usuarios`: usuario activo, almacenes y nivel. `vista` solo se le respeta al Admin; `edificio`, solo si es de los suyos. A los niveles 1 a 3 no les manda montos ni topes |
| `mandoAdmin(token, accion)` | Estado del cargador (con la última vuelta del reloj y la versión que corre), «cargar ahora», quitar el reloj, las cifras para el cotejo y una llamada vacía para medir. No instala el reloj | Solo los usuarios 1 y 2 con rol ADMIN. A los demás no les devuelve nada |
| `mandoCargarPublicacion(e)` | La función del disparador: carga el archivo del cierre | Solo corre si la llama su propio disparador: lo reconoce por la lista de disparadores del proyecto (`e.triggerUid`) o, donde no se puede listar (el original), por el sobre del disparo. Llamada desde el navegador no hace nada |

El día que exista `_sesion_`, las dos primeras cambian su primera línea para usarla. La tercera es la guardia de
disparador que pide el paquete para las `trigger*`.

## D. Hojas

| Hoja | Quién la crea | Qué cuidar |
|---|---|---|
| `WMS_Auditoria` | Fase 0 | Avisar antes de crearla (punto 1). Pido que nazca con una columna `CasoID`, para que M2 anote ahí las acciones de un caso sin cambiar la hoja después |
| `WMS_Usuarios` | Existe | `Auth.js` y `Controller_Usuarios.js` leen las 7 primeras columnas por posición: número, nombre, clave, almacenes, rol, activo y pantallas. El cierre declara 8 en orden. La columna «Nivel» va **al final**: la crea «Usuarios y roles» la primera vez que se guarda un nivel. **En el clon ya existe** (se guardó el primer nivel el 25/11/2026; la copia de esa noche la trae al final y sin la clave). En el original todavía no. El cierre ya la conoce (`extraer_wms.py`, `AL_FINAL`) |
| `WMS_Conteos_Header` | Existe (17 columnas, A a Q) | El código las lee por letra y el cierre exige las 17 en ese orden. `UsuarioCierre` y el contador de recuentos: columnas R, S… |
| `WMS_Conteos_Detalle` | Existe (17 columnas, A a Q) | Igual |
| `WMS_Logistica_Historial` | Existe (16 columnas) | Igual |
| `WMS_Maestro_Productos` | Existe (10 columnas) | Igual |
| `WMS_Maestro_Proveedores` | Existe (2 columnas) | Igual |
| `WMS_Usuarios_Cambios` | Existe desde el 23/11 | El cierre ya la conoce. Su exclusión del exportador está en el clon y **falta en el original** (sección G) |
| `WMS_Log_Accesos`, `WMS_Capacitacion`, `WMS_Dashboard_Cache` | Existen | Ya están fuera de la instantánea |
| `WMS_Alertas`, `WMS_KPI_Diario` | M1 | Las crea el cargador la primera vez que carga. Son salida del cierre: están fuera de la instantánea (`EXPORT_HOJAS_FUERA`) y el cierre las ignora (`extraer_wms.py`, `IGNORAR`) desde el mismo cambio. Solo las escribe el cargador, con candado corto (`LockService`, hasta 8 segundos de espera). `WMS_Alertas` se reescribe entera en cada carga; en `WMS_KPI_Diario` se reescribe la foto de hoy y quedan arriba los indicadores por edificio de los días anteriores |
| `WMS_Diferencias`, `WMS_OC_Enlaces` | El módulo de turnos (hoy solo en el clon) | Las llena el WMS con lo que le manda el servicio de recepción; el WMS solo las enseña. El cierre las **ignora** desde el 25/11/2026 (`extraer_wms.py`, `IGNORAR`; lo comprueba `banco_extraccion.py`): las diferencias ya las lee del servicio, que es su dueño, y `WMS_OC_Enlaces` no es inventario (son los enlaces de entrada de cada orden de compra). Así, el día que el módulo suba al original, la instantánea no se rechaza. **Desde el 26/11/2026 tampoco viajan en la copia del clon:** están en `EXPORT_HOJAS_FUERA` (versión 126). Los enlaces de entrada ya no salen del libro. En el original esa línea va con lo pendiente de la sección G |
| `WMS_Mando_Areas`, `WMS_Mando_Config`, `WMS_Mando_SIC` | M2, bloque 1 (02/12/2026) | «Quién responde». Nacen con el primer dato que se guarda (mirar no las crea). Solo las escriben las puertas del Admin, con el candado y su fila en `WMS_Auditoria`. **Viajan en la copia de cada noche** (son dato del WMS: es su respaldo) y el cierre las ignora desde el mismo cambio (`extraer_wms.py`, `IGNORAR`): al cierre le llegan por `mando_wms.json`, no por la copia. `WMS_Alertas` gana dos columnas al final (`Dueno`, `Seguimiento`) |
| `WMS_Casos` | M2, bloque 2 | Se declara en el cierre en el mismo cambio |
| `WMS_TR_*` | Transportación | Prefijo nuevo: se excluye o se declara antes de crear la primera |

## E. El contrato que M2 necesita de la Fase 0

M1 (solo mirar) puede empezar sin esto. M2 no. Si al llegar a M2 no existe, lo digo y paro.

| Pieza | Lo que dice el paquete | Lo que pido además |
|---|---|---|
| `_sesion_(token, permiso, almacen)` | Devuelve `{id, rol, almacenes, moneda, ia}` o lanza. Relee `WMS_Usuarios` | Que devuelva también `nivel` (1 a 6; 0 si está vacío), leído de la columna «Nivel» por su nombre. Que acepte `permiso` vacío: el Centro de mando se abre por nivel, no por `PermisosVista` |
| `_auditar_(sesion, accion, datos)` | Una fila en `WMS_Auditoria`, dentro del mismo candado que la escritura | Que `datos` acepte el número del caso (columna `CasoID`) |
| Candado | `LockService.getScriptLock()` en toda escritura | Candados cortos: el Dashboard y el acceso usan el mismo candado del script |
| El token en el navegador | Un solo envoltorio que lo manda siempre | Saber **antes** si el token irá como primer parámetro automático. Hoy lo paso a mano (`runGoogleScript('usuariosAdmPuedo', currentUser.token)`). El día que cambie el envoltorio, cambian en la misma subida las cinco `usuariosAdm*` y las mías, o el token llega dos veces |
| La sesión en caché | `wms_tok_<token>` con `id`, `verMoneda`, `verIA` y `almacenes` | Que la llave `wms_tok_<token>` y el campo `id` no cambien: es lo único que M1 lee de ahí mientras no exista `_sesion_` (lo demás lo relee de `WMS_Usuarios`) |
| Propiedades del script | — | M1 usa tres propias: `MANDO_ESTADO` (la hora y el número de la última revisión cargada; la escribe el cargador), `MANDO_DISPARO` (cuándo corrió el disparador y cómo llegó su aviso; también la escribe el cargador) y `MANDO_FOLDER_ID` (opcional: la carpeta del archivo, si no es la subcarpeta `centro_mando` de `EXPORT_FOLDER_ID`). **M2, bloque 1, suma dos:** `MANDO_WMS` (si la tabla de «Quién responde» tiene cambios sin salir hacia el cierre y cuándo salió la última; la escribe el WMS) y `MANDO_ORIGEN` (la pone una persona: solo donde diga `original` el archivo sale marcado como de verdad; sin ella, todo es de prueba). No uses esos nombres |

## F. Cuándo coordinar una subida

1. **El editor del original es uno solo.** `clasp push` sube el proyecto entero y borra del editor lo que no esté en tu
   carpeta. Antes de cada `push`: `clasp pull` a una carpeta limpia y comparar.
2. **Publicar una versión publica todo lo que haya en el editor.** También lo que el otro dejó a medias. Antes de publicar
   comparo el editor con la última versión publicada; si hay algo sin publicar que no es mío, paro y pregunto.
   - Por eso: nada a medias en el editor del original. Lo que no está listo vive en la copia de prueba.
3. **Avisar antes de subir.** Qué archivos y a qué hora. El otro contesta si tiene cambios en esos archivos.
4. **Avisar siempre, aunque no toque nada mío, cuando:**
   - se crea una hoja `WMS_*` o se agrega una columna a una hoja de la tabla D;
   - se renombra algo de la tabla A;
   - cambia `runGoogleScript` o cualquier llamada directa a `google.script.run` (el envoltorio del token);
   - cambia lo que guarda la sesión en caché;
   - cambia el acceso del web app (`appsscript.json`): la portada del Operario se usa desde el teléfono.
5. **Quién publica.** Un solo publicador del original: el dueño del WMS, o yo cuando él diga «súbelo al original»
   (decidido el 25/11/2026).
6. **A quién se avisa.** Desde el 26/11/2026, a nadie: la Fase 0 y M1 las hace la misma persona. Los «avisa» de este
   documento son ahora pasos de una lista: antes de una subida, una hoja nueva, una columna, un renombre o un cambio del
   envoltorio del token, se revisa aquí qué más toca.

**Orden decidido el 25/11/2026:**

1. Un solo publicador del original: el dueño del WMS, o yo cuando él diga «súbelo al original».
2. La primera tanda de la Fase 0 (las siete funciones más peligrosas y las `getReporte*`) sube primero.
   De la tabla A solo toca `_REPORTES_PERMITIDOS`, que yo no uso hasta M2.
3. **M1 sube después de esa tanda**, no antes: el original se sirve sin cuenta y M1 enseña pérdidas caso por caso.
   Si para entonces ya cambiaste `Global_JS.html` o `Controller_Exportador.js`, parto de tu versión y vuelvo a aplicar
   las líneas de abajo.
4. El envoltorio del token y `_sesion_` van juntos, en una subida avisada. Ese día adapto mis llamadas.

### Lo que M1 tocó en los dos archivos de riesgo alto (25 y 26/11/2026, solo en el clon)

Son líneas agregadas; no se movió ni se renombró nada. Los números son de la versión 140.

**`Global_JS.html`** (20 líneas, todas dentro de `accesoEntrar` y `logout`):

| Dónde | Qué se agregó |
|---|---|
| `accesoEntrar`, después de `currentUser = user;` (`:86`) | `VistaMando.limpiar()`: no queda nada de la portada del usuario anterior |
| `accesoEntrar`, después del bucle de `navPermisos` (`:141`) | Siete líneas: el botón `nav-mando` se enseña si el nivel es del 3 al 6, y el título «Análisis» si hay botón o Dashboard |
| `accesoEntrar`, la respuesta de `usuariosAdmPuedo` (`:148`) | El `.then` de una línea pasó a cinco: además de «Usuarios y roles», enseña `nav-mando` y el título al Admin |
| `accesoEntrar`, `const inicio` (`:157`) | Quien tiene nivel del 3 al 6 entra por `'mando'`; después de `nav(inicio)`, una línea llama a `VistaMando.cargar()` |
| `logout`, antes de `currentUser = null` (`:164`) | `VistaMando.limpiar()`: la portada puede traer montos |

No toqué `runGoogleScript` ni ninguna llamada directa a `google.script.run`. Mis dos llamadas pasan el token a mano, como
las de «Usuarios y roles».

**`Controller_Exportador.js`** (una constante, `:35`):

- Respecto a la versión 140, `EXPORT_HOJAS_FUERA` gana cinco hojas:
  - `'WMS_Usuarios_Cambios': true` (en el repositorio desde el 24/11; es lo pendiente de la sección G);
  - `'WMS_Alertas': true` y `'WMS_KPI_Diario': true` (M1, 25/11);
  - `'WMS_Diferencias': true` y `'WMS_OC_Enlaces': true` (26/11: las hojas del módulo de turnos, que hoy solo existe en
    el clon).
- La línea se partió en dos y lleva encima cinco líneas de comentario nuevas.
- Si agregas `WMS_Auditoria` a esa constante, es la misma línea: avisa y la subo yo con las mías, o súbela tú y parto
  de ahí.
- No toqué `exportarInstantanea`, `exportarInstantaneaADrive` ni `_expoEntra`. Leo `EXPORT_PROP_CARPETA` (`:44`) para
  encontrar la carpeta.

## G. Lo que tengo pendiente de subir al original

**Desde el mediodía del 26/11/2026, nada sube al original hasta que el Centro de Mando esté completo.** Y ese día,
como siempre, solo cuando el dueño del WMS diga «súbelo al original». Lo de abajo es la lista de lo que espera; donde
dice que M1 «espera a la primera tanda de la Fase 0», ahora espera además al Centro de Mando completo.

**1. Una línea que ya podía ir (pendiente desde el 24/11):**

- `Controller_Exportador.js:35`: agregar `'WMS_Usuarios_Cambios': true` a `EXPORT_HOJAS_FUERA`.
  - Está en el repositorio desde el 24/11 (commit `1f51905`) y en el clon desde el 25/11: subió con M1. En el original no.
  - No urge: el cierre ya ignora esa hoja. Pero es la misma línea que vas a tocar para `WMS_Auditoria`.
- **Desde el 26/11 esa línea lleva también `'WMS_Diferencias': true` y `'WMS_OC_Enlaces': true`** (en el clon, versión 126).
  - En el original esas dos hojas todavía no existen: el módulo de turnos no ha subido.
  - Van en la misma subida que la línea. Así, el día que el módulo suba, ya están fuera de la copia.
  - Tampoco urge: el cierre las ignora desde el 25/11.

**2. M1 completo (en el clon desde el 25/11/2026; versión 126 desde el 26/11). Espera a la primera tanda de la Fase 0:**

| Qué | Archivos | De qué parte de la Fase 0 depende |
|---|---|---|
| Las portadas y el cargador | `Controller_Mando.js`, `View_Mando.html`, `JS_Mando.html` (nuevos) | De la primera tanda (cerrar las funciones que hoy contestan sin sesión): mientras el original se sirva sin cuenta, no se publican pérdidas caso por caso |
| El botón, el título «Análisis» y la entrada | `Index.html`, `Global_JS.html` | De lo que haya cambiado en `Global_JS.html` (el envoltorio del token): parto de esa versión |
| El nivel | `Auth.js`, `Controller_Usuarios.js`, `View_Usuarios.html`, `JS_Usuarios.html` | De nada. Sin el Centro de mando, el nivel no hace nada: puede subir solo si se quiere ir poniendo los niveles antes |
| Las hojas fuera de la instantánea | `Controller_Exportador.js` (la línea de arriba, con las dos hojas de M1 y las dos del módulo de turnos) | De si esa línea ya lleva `WMS_Auditoria` |

**Lo que hay que hacer en el original el día que suba** (no es código):

1. Crear la subcarpeta `centro_mando` en la carpeta de Drive de las instantáneas del original, o dar su número en la
   propiedad `MANDO_FOLDER_ID`. Solo la cuenta que ejecuta el WMS debe poder leerla; no se comparte por enlace.
2. Apuntar el cierre a esa carpeta (`MANDO_SALIDA` en el `.env`; admite dos carpetas separadas por `;`).
3. Crear el disparador **en el editor de Apps Script**: Activadores, función `mandoCargarPublicacion`, según tiempo,
   temporizador de minutos, cada 5 minutos. El original no deja crearlo desde el WMS: declara sus permisos a mano y no
   trae el de los disparadores. Después, entrar como Admin y abrir «Mantenimiento» (abajo, cerrada) y mirar «Última
   vuelta del reloj: a las…» y «Versión que corre el reloj: … la misma de esta página». Si a los diez minutos sigue en
   «todavía no ha corrido», el cargador no reconoció a su disparador: se quita y se avisa. En el clon esa señal se
   comprueba antes («Señal del reloj: correcta»).
4. Poner el nivel de cada persona en «Usuarios y roles». Hasta entonces solo los usuarios 1 y 2 ven el Centro de mando.
5. **M2, bloque 1:** poner la propiedad del script `MANDO_ORIGEN` = `original`. Sin ella, la tabla de responsables sale
   marcada como de prueba (el servidor decide el origen, no la página).
6. **M2, bloque 1:** llenar «Quién responde» a mano («Admin · Repartir»), con la tabla confirmada por la dirección
   (`m2-plan.md`). Antes hay que crear los tres usuarios de Facturación. El reloj del punto 3 deja `mando_wms.json` en
   la carpeta del punto 1, y el cierre le pone dueño a cada caso en su revisión siguiente.
   - **Para eso la cuenta que ejecuta el WMS tiene que ser editora de la carpeta del punto 1,** no solo lectora: ahora
     también escribe en ella. Si no puede, «Quién responde» lo dice al pie («La tabla no pudo salir para el cierre»).

**3. Lo que NO viaja en el paquete del original:**

- `Setup_Clon.js`, `WMS_Setup.js` (el menú de pruebas) y `appsscript.json`: como siempre.
- **La función solo del clon de M2** (decisión de la dirección del 01/12/2026): pone los niveles de la tabla de
  responsables, crea los usuarios de prueba de Facturación y llena `WMS_Mando_Areas` y la configuración por almacén.
  - Hecha el 02/12/2026: `clonResponsablesDePrueba`. Llena también el cruce con el SIC (`WMS_Mando_SIC`). En el menú
    del libro: «Entorno de pruebas» → «Centro de mando: poner los responsables de prueba».
  - Va en `Setup_Clon.js`, y su entrada de menú en `WMS_Setup.js`. Así queda fuera del paquete sin hacer nada más.
  - Lleva la guardia de menú, comprueba que el libro es el clon y se niega a correr si no, y deja su fila en
    `WMS_Auditoria`.
  - **Al armar el paquete del original, comprobar que no viaja:** ni la función ni su entrada de menú, ni los usuarios de
    prueba. En el original, los niveles y los usuarios nuevos los pone la dirección a mano (la lista está en
    `m2-plan.md`).

- **La autoprueba del clon** (decisión de la dirección del 01/12/2026; `planificacion/fase-0/autoprueba.md`): el clon
  se prueba solo, con un reloj propio. Es solo del clon.
  - No viaja `Autoprueba_Clon.js`. Desde el 01/12/2026 por la noche ese archivo trae además dos cosas que son solo
    del clon: **la puerta del correo** (en el clon ningún aviso sale: se anota en `WMS_Auditoria`) y la entrada de
    menú del **reingreso** (`autopruebaVencerPRB3`, que desactiva a PRB3 un minuto). En el original el correo sale
    como siempre; y si el archivo viajara por error, también: la puerta comprueba que el libro es el del clon.
  - **El sello SÍ viaja** desde el 01/12/2026: `WMS_Sello.js` (`var WMS_SELLO`, la fecha y la hora de la subida; no
    está en git, lo escribe `node pruebas_wms/autoprueba.js sellar`). Lo lee «Mantenimiento» para decir qué versión
    corre el reloj. **Al subir al original hay que sellar antes;** si no, «Mantenimiento» dice «esta subida no trajo
    sello» y no puede comparar.
  - **Al armar el paquete del original, comprobar que no viaja nada suyo:** ni ese archivo, ni `autopruebaMenu`,
    ni un reloj `autopruebaReloj_`, ni las propiedades `AUTOPRUEBA_*`, ni los usuarios PRB1 a PRB3 con sus pantallas.
  - Aunque viajara, se niega a correr: compara la huella del libro con la del clon.

**4. Los relojes del original** (regla de la dirección del 01/12/2026):

- **Los relojes se instalan desde el libro** (su menú o su editor), nunca desde el web app.
  - Medido el 26/11 (`tanda-1-resultados.md`): un reloj instalado desde el libro dice «Encabezado» y corre el código
    del editor. Uno instalado desde el web app se queda con la versión publicada de ese día: el del Centro de mando
    del clon decía «Versión 127».
  - En el clon, el menú del libro trae «Reinstalar el reloj del Centro de mando» (`menuRelojMando`, en `WMS_Setup.js`,
    que no viaja). El original no deja crear relojes por código: allí se crea a mano en el editor, en «Activadores».
  - **Decidido el 01/12/2026** (respuesta al informe de las 3:50 p. m.): «El botón "instalar" de "Mantenimiento": se
    quita. Los relojes se instalan desde el menú del libro. En su lugar, Mantenimiento enseña cuándo corrió el reloj
    por última vez y qué versión corre.» Hecho en la versión 140 del clon:
    - `mandoAdmin` ya no tiene la acción `instalar` y la página no trae ese botón. «Quitar el reloj» sigue, cuando hay
      uno instalado (sirve para pararlo; volver a ponerlo es del menú del libro).
    - **«Quitar el reloj», decidido el 01/12/2026 por la noche:** «se queda. Solo Admin, con confirmación y su fila en
      WMS_Auditoria. Reinstalarlo, siempre desde el libro.» La página pregunta antes; el servidor solo lo quita si
      llega la confirmación (`mandoAdmin(token, 'quitar', 'QUITAR')`) y deja la fila `mando_quitar_reloj` a nombre
      de quien lo quitó. `Controller_Mando.js` usa ahora `Auditoria.js` (viaja junto, es del bloque E).
    - Cada subida trae un sello (`WMS_Sello.js`). El reloj anota el suyo en cada vuelta (`MANDO_DISPARO.sello`) y
      «Mantenimiento» lo compara con el de la página: «la misma de esta página», «más vieja: se reinstala desde el
      menú del libro», «más nueva: hay código subido sin publicar» o «una anterior» (un reloj de antes de los sellos).
    - **En el original** hace falta una entrada en el menú de SU libro que llame a `_mandoInstalarDisparador_`
      (`menuRelojMando` está en `WMS_Setup.js`, que no viaja) o crearlo a mano en el editor.
- **El código se sube y se publica en el mismo momento.** Un reloj en «Encabezado» corre lo subido aunque no esté
  publicado: entre subir y publicar, los relojes correrían código que las pantallas todavía no tienen.
  - En el clon ese rato existe a propósito: es cuando corre la autoprueba, antes de publicar.

El cierre no espera nada de esto: desde el 25/11 ya ignora las hojas nuevas (las dos de M1 y las dos del módulo de
turnos) y acepta la columna «Nivel», así que ninguna subida de M1 puede dejarlo sin datos del WMS.

## H. El tamaño del código y lo que tarda una llamada (medido el 25/11/2026)

El tiempo de apertura quedó **aceptado para M1** (dirección, 25/11). Bajarlo más ya no es del Centro de mando: es del WMS
entero, y por eso va aquí.

| | Original (versión 140) | Clon (versión 125) |
|---|---|---|
| Servidor (`.js`) | 27 archivos · 1,304,496 bytes · 23,446 líneas | 33 · 1,533,204 · 27,205 |
| Página al abrir (`Index.html` y lo que incluye) | 24 archivos · 897,861 bytes | 30 · 1,037,847 |
| Página que se pide después (plantillas de PDF, fotos del manual) | 18 · 677,404 | 18 · 677,404 |

- **Tres archivos son la mitad del servidor del original** (639,086 bytes, el 49 %): `Controller_Expediente.js` (261,671),
  `Controller_Reportes.js` (244,754) y `Controller_AuditoriaDocumentos.js` (132,661).
- **Un archivo es más de la mitad de la página al abrir:** `JS_Monitor.html` (488,506 bytes, el 54 %).
- **M1 agrega** 50,291 bytes al servidor (+3.9 %) y 63,277 a la página al abrir (+7.0 %).
- El clon lleva además el módulo de turnos y diferencias, que no está en el original: 170,372 bytes de servidor y 67,143
  de página.

**Lo medido en el clon** (25/11, una portada con 319 casos, ya armada):

- Abrir tarda 3.5 a 3.9 segundos. De eso, el Centro de mando pone 0.67 a 0.85 en el servidor.
- Los ~2.9 segundos que quedan son de la llamada al WMS, haga lo que haga.
- **La llamada vacía, medida el 26/11/2026 (versión 127):** 3.7 y 3.3 segundos de ida y vuelta, con 0.7 y 0.8 en el
  servidor (`eco`: comprueba la sesión y contesta). **El piso de cualquier llamada al clon es de unos 3 segundos**: casi
  todo lo que tarda en abrir una portada no es del Centro de mando.
- Mi sospecha, todavía sin probar: Apps Script carga todo el código del servidor en cada llamada (1.3 MB en el
  original). El `eco` dio lo que la sospecha esperaba; para probarla haría falta medir el mismo `eco` en un proyecto con
  menos código. Si es eso, bajar el tiempo pasa por partir o aligerar los tres archivos grandes.
- **El arranque de la página pesa más que la portada.** El 26/11, recién recargada la página, la primera portada tardó
  18.5 y 13.3 segundos en abrir (1.1 y 0.6 en el servidor). Sin recargar, ese mismo día, tres portadas seguidas
  abrieron en 3.8, 4.1 y 4.9 segundos (1.4, 0.8 y 1.2 en el servidor), con la llamada vacía en 3.3 (0.4 en el
  servidor). Los 10 a 15 segundos de más son de la página del WMS pidiendo sus datos de inicio: la portada espera su
  turno. No lo medí por dentro; es lo que dicen estas cifras.
- **La relectura de usuarios en cada llamada se queda** (dirección, 25/11): cuesta unos 0.3 segundos y evita que un
  usuario desactivado siga viendo hasta un minuto.
- **«Cifras para el cotejo» se queda** (dirección, 25/11): solo Admin, dentro de «Mantenimiento».

## I. La primera tanda de la Fase 0: qué quedó cerrado (26/11/2026)

El plan está en `planificacion/fase-0/tanda-1-plan.md`; la prueba dentro del clon, en
`planificacion/fase-0/tanda-1-prueba-en-el-clon.md`; lo que pasa a la segunda tanda, en
`planificacion/fase-0/tanda-2-notas.md`. El guion que hace los renombres (y que arma el paquete del original) es
`planificacion/fase-0/aplicar_tanda1.py`.

**Privadas: el navegador ya no puede llamarlas** (el nombre termina en «_»; todas sus llamadas cambiaron en el mismo commit):

| Antes | Ahora | Menciones cambiadas en el clon |
|---|---|---|
| `ejecutarConsultaSQL` | `ejecutarConsultaSQL_` | 94 |
| `getDbConfig` | `getDbConfig_` | 52 |
| `exportarInstantanea` | `exportarInstantanea_` | 2 |
| `exportarHoja` | `exportarHoja_` | 1 |
| `getEmailsPorAlmacen` | `getEmailsPorAlmacen_` | 8 |
| `sincronizarMaestrosDesdeSQL` | `sincronizarMaestrosDesdeSQL_` | 3 |
| `configurarConexionSIC` | `configurarConexionSIC_` | 3, y el texto de un error |
| Las 34 `getReporte*` | `getReporte*_` | El navegador sigue mandando el nombre de siempre; `getReporteSeguro` busca `nombre_` |

**Siguen públicas, con guardia** (alguien las busca por su nombre; `Guardias.js`):

| Función | Guardia | Qué contesta a quien no debe |
|---|---|---|
| `exportarInstantaneaADrive(e)` | `_esDisparoReal_`: su disparador, o alguien desde el libro | «Solo la corre su disparador.» |
| `wrapperSincronizacionSQL` | `_esMenuDelLibro_` | «Solo desde el menú del libro.» |
| `menuConfigurarConexionSIC` (nueva, entrada «Configurar conexión SIC») | `_esMenuDelLibro_` | «Solo desde el menú del libro.» |
| `getReporteSeguro` | La lista `_REPORTES_PERMITIDOS` (32 nombres: los 31 del Centro de Reportes y el Kárdex) y una sesión viva | «Reporte no permitido» · «Tu sesión venció. Vuelve a entrar.» |

**A la segunda tanda:** `enviarHojaConteoManual` (la llama el navegador), `ejecutarSetupDesdeMenu`, `verificarConexionSIC`,
tres del exportador (`instalarDisparadorExportacion`, `quitarDisparadorExportacion`, `verificarExportador`), las funciones
de disparador (`trigger*`) y el resto de las públicas. Y la sesión que se renueva con cada uso.

**Lo que esto cambia para M1 a M4:**

- Dentro del servidor se llama a `ejecutarConsultaSQL_` y a `getDbConfig_`. Los nombres de antes ya no existen.
- Un reporte nuevo se llama `getReporteAlgo_` y se agrega a `_REPORTES_PERMITIDOS` con su nombre sin «_».
- Los archivos de M1 del clon ya llevan los nombres nuevos: cuando M1 suba al original, sube sobre la tanda 1.
- La prueba temporal del disparador (`Prueba_Disparo.js`) estuvo en el clon una hora, el 26/11, y ya se retiró (versión
  128). Contestó que un disparador creado por código sí puede llamar a una función privada.

## Lo que M1 a M4 no hacen

- No consultan el SIC desde el WMS. «Ajustado en el SIC» lo comprueba el cierre, no el WMS. No uso `getDbConfig` ni
  `ejecutarConsultaSQL`.
- No cierran ni renombran funciones que ya existen.
- No escriben en `WMS_Conteos_Header` ni en `WMS_Conteos_Detalle`, salvo al crear un recuento con la función que ya
  existe.
