# Choques entre la Fase 0 y el Centro de mando (M1 a M4)

**Para:** la persona que hace la Fase 0 (seguridad y trazabilidad del WMS).
**De:** quien hará M1 a M4. **Fecha:** 24/11/2026. **Nada de esto está programado todavía.**

Los dos vamos a tocar el mismo proyecto de Apps Script. Esta lista dice qué no renombrar sin avisar, qué hojas y columnas
no mover y cuándo hay que hablar antes de subir.

## Cómo está el código hoy

- El 24/11 bajé el editor del WMS original (`clasp pull` a una carpeta aparte, solo lectura). Son 70 archivos.
- Es **igual a la versión 140** publicada el 23/11 e **igual a `codigo_snapshot/`** del paquete. Nadie ha cambiado nada.
- Los números de línea de abajo son de esa versión. Antes de usarlos, vuelve a bajar y compara.
- El clon de pruebas **no es una copia del original**: tiene 9 archivos propios (turnos, diferencias, instalación del clon) y
  10 distintos. Nunca se copia la carpeta del clon al original. Cada subida sale de «lo bajado del original + los archivos
  que cambian».

## Tres cosas que tumban algo si no se coordinan

1. **`WMS_Auditoria` deja al cierre sin datos del WMS.**
   - El exportador copia toda hoja que empiece por `WMS_` (`_expoEntra`, `Controller_Exportador.js:72`).
   - El cierre rechaza la instantánea **entera** si trae una hoja que no conoce. Pasó el 23/11 con `WMS_Usuarios_Cambios`:
     19 horas sin datos.
   - Antes de crear `WMS_Auditoria` en el original, avísame un día antes. Yo la declaro en el cierre y después tú la creas.
   - Vale para **cualquier** hoja nueva `WMS_*`, también las de prueba.
2. **Una columna nueva en medio de una hoja rompe el WMS y el cierre.**
   - El código lee las hojas por posición (columna A, B, C…).
   - El cierre exige las columnas declaradas, en su orden, al principio de cada hoja. Lo que venga después no le molesta.
   - `UsuarioCierre`, el contador de recuentos y lo que agregues: **siempre al final**. No insertar, no reordenar, no
     renombrar las que ya existen.
3. **Renombrar una función que yo llamo rompe mi código al subir.**
   - El paquete propone agregar `_` al final de 411 funciones. Varias las uso (tabla A).
   - Si renombras una de la tabla A, dime el nombre nuevo antes de subir.

## A. Funciones que M1 a M4 van a llamar

No las cambio. Si cambian de nombre o de parámetros, se rompe lo mío.

| Función | Dónde (versión 140) | Para qué la uso | Etapa | Lo que propone el paquete |
|---|---|---|---|---|
| `getWmsSheet` | `Config.js:168` | Abrir el libro en toda función nueva | M1 | Privatizar |
| `limpiarID` | `Config.js:172` | Comparar números de usuario | M1 | Privatizar |
| `SCRIPT_TIMEZONE` | `Config.js:12` | Fechas | M1 | No cambia |
| `_accesoLibro_` | `Auth.js:102` | Leer `WMS_Usuarios` | M1 | Ya es privada |
| `_accesoFilaDeId_` | `Auth.js:192` | La fila del usuario de la sesión | M1 | Ya es privada |
| `_accesoActivo_` | `Auth.js:96` | Saber si el usuario está activo | M1 | Ya es privada |
| `_accesoColumna_` | `Auth.js:112` | Leer la columna «Nivel» por su nombre | M1 | Ya es privada |
| `_accesoCelda_` | `Auth.js:147` | Leer la celda «Nivel» | M1 | Ya es privada |
| `_accesoProp_` | `Auth.js:87` | Leer propiedades del script | M1 | Ya es privada |
| `_tokenPuedeVerMoneda` | `Auth.js:825` | Montos, mientras no exista `_sesion_` | M1 | Privatizar |
| `_tokenAlmacenes` | `Auth.js:850` | Limitar por almacén | M1 | Privatizar y usarla más |
| `_usuAdmins_` | `Controller_Usuarios.js:45` | Saber quién es Admin (usuarios 1 y 2) | M1 | Ya es privada |
| `_usuQuien_` | `Controller_Usuarios.js:51` | Validar la sesión de un Admin | M2 | Ya es privada |
| `usuariosAdmPuedo` | `Controller_Usuarios.js:64` | El navegador pregunta si enseña «Repartir» | M2 | Queda pública con `_sesion_` |
| `include` | `Main.js:20` | Cargar las pantallas nuevas | M1 | Queda pública |
| `crearCiclicoDesdeConteosCierre` | `Controller_ConteosCierre.js:645` | «Recontar» crea el conteo por aquí | M2 | Queda pública con `_sesion_`; deja de recibir el usuario del navegador |
| `getReporteSeguro` | `Controller_Reportes.js:2552` | Un caso abre el reporte que ya existe | M2 | Queda como única puerta de los reportes |
| `_REPORTES_PERMITIDOS` | `Controller_Reportes.js:2525` | La lista de reportes que se pueden abrir | M2 | Cambia al privatizar las `getReporte*` |
| `exportarInstantaneaADrive` | `Controller_Exportador.js:188` | Por aquí le llega al cierre lo que hace la gente | M2 | Queda pública con guardia de disparador |
| `obtenerMisConteos` | `Controller_Dashboard.js:300` | Los conteos del día en las portadas 1 a 3 | Sin etapa | Queda pública con `_sesion_`; cambia sus parámetros |
| `verificarVencimientoConteos` | `Controller_Automation.js:229` | No la llamo: las portadas enseñan su regla de 120 horas | — | Privatizar. Si cambia la regla, dímelo |

**En el navegador** (no son funciones del servidor, pero mis pantallas las usan):

| Función o variable | Dónde | Para qué la uso | Etapa |
|---|---|---|---|
| `runGoogleScript` | `Global_JS.html:459` | Todas mis llamadas al servidor | M1 |
| `nav` | `Global_JS.html:188` | Abrir la pantalla | M1 |
| `showLoader` | `Global_JS.html:453` | El «Procesando…» | M1 |
| `currentUser` | `Global_JS.html:3` | Usuario, token, almacenes y nivel | M1 |
| `generarReporteVisual` | `JS_Monitor.html:816` | Abrir un reporte desde un caso | M2 |
| `expedienteDesdeCartera` | `JS_Monitor.html:1888` | Abrir el Expediente de un producto | M2 |
| `ccierreExpediente` | `JS_Monitor.html:1458` | Lo mismo, con almacén | M2 |
| `repo-sucursal` (id) | `View_Monitor.html:438` | El almacén del reporte | M2 |

## B. Funciones que ya existen y que M1 a M4 van a modificar

Si tú también las tocas, hay que subir en orden (sección F).

| Función | Dónde | Qué le cambio | Etapa |
|---|---|---|---|
| `accesoEntrar` (navegador) | `Global_JS.html:85` | El botón «Centro de mando» en `navPermisos` (`:130`) y la pantalla de entrada en `inicio` (`:157`) | M1 |
| `_accesoUsuario_` | `Auth.js:347` | Agrega `nivel` a lo que recibe el navegador | M1 |
| `usuariosAdmInicio` | `Controller_Usuarios.js:148` | Manda el nivel de cada usuario | M1 |
| `usuariosAdmGuardar` | `Controller_Usuarios.js:183` | Guarda el nivel | M1 |
| `_usuFicha_` | `Controller_Usuarios.js:120` | Incluye el nivel en la ficha | M1 |
| `_usuValidar_` | `Controller_Usuarios.js:310` | Valida el nivel (1 a 6 o vacío) | M1 |
| `EXPORT_HOJAS_FUERA` | `Controller_Exportador.js:35` | Saca `WMS_Alertas` y `WMS_KPI_Diario` de la instantánea | M1 |
| `doGet` | `Main.js:7` | Lee `?caso=` para el botón del bot | M3 |

No toco `instalarTriggers` (`Controller_Automation.js:211`). El disparador del Centro de mando tendrá su propio instalador.

## C. Archivos que tocamos los dos

| Archivo | Lo que hace la Fase 0 (según el paquete) | Lo que hago yo | Riesgo |
|---|---|---|---|
| `Global_JS.html` | Un solo envoltorio que manda el token (`:459`, y las llamadas directas de `:48`, `:67` y `:209-220`) | `accesoEntrar` (`:130`, `:157`) | **Alto.** Mismo bloque |
| `Controller_Exportador.js` | Privatizar `exportarInstantanea`; guardia en `exportarInstantaneaADrive`; `WMS_Auditoria` | `EXPORT_HOJAS_FUERA` (`:35`) | **Alto.** Misma línea |
| `Auth.js` | `_sesion_`; privatizar `_token*`, `getPermisosUsuario` y `getEmailsPorAlmacen`; claves | `_accesoUsuario_` (`:347`) | Medio |
| `Controller_Usuarios.js` | `_sesion_` en las cinco `usuariosAdm*` | El campo «Nivel» | Medio |
| `View_Usuarios.html`, `JS_Usuarios.html` | Poco o nada | El campo «Nivel» | Bajo |
| `Controller_ConteosCierre.js` | Sesión, candado y auditoría en `crearCiclicoDesdeConteosCierre` | La llamo desde «Recontar» | Medio |
| `Index.html` | Poco o nada | Un botón del menú y dos `include` | Bajo |
| `Main.js` | Límite de intentos | `doGet` lee `?caso=` | Bajo |
| `WMS_Setup.js` | Guardia en el menú | Quizá la definición de las hojas nuevas (`crearEstructuraBaseDatos`, `:74`) | Bajo |
| `Controller_Inventario.js` | Casi todo: sesión, candados, auditoría, `FechaCierre`, `UsuarioCierre` | No lo toco | Cambia las hojas: ver D |
| `Controller_Dashboard.js` | `obtenerMisConteos` con sesión | No lo toco | — |
| `Controller_Automation.js` | Guardias en los `trigger*`; los dos correos rotos | No lo toco | — |
| `appsscript.json` | El acceso del web app | No lo toco | El del clon es distinto y nunca se sube |

**Archivos nuevos míos:** `Controller_Mando.js`, `View_Mando.html` y `JS_Mando.html`. Mis funciones empiezan por `mando`
(públicas) o `_mando…_` (privadas). No uses esos nombres.

## D. Hojas

| Hoja | Quién la crea | Qué cuidar |
|---|---|---|
| `WMS_Auditoria` | Fase 0 | Avisar antes de crearla (punto 1). Pido que nazca con una columna `CasoID`, para que M2 anote ahí las acciones de un caso sin cambiar la hoja después |
| `WMS_Usuarios` | Existe | `Auth.js` y `Controller_Usuarios.js` leen las 7 primeras columnas por posición: número, nombre, clave, almacenes, rol, activo y pantallas. El cierre declara 8 en orden. La columna «Nivel» va **al final** |
| `WMS_Conteos_Header` | Existe (17 columnas, A a Q) | El código las lee por letra y el cierre exige las 17 en ese orden. `UsuarioCierre` y el contador de recuentos: columnas R, S… |
| `WMS_Conteos_Detalle` | Existe (17 columnas, A a Q) | Igual |
| `WMS_Logistica_Historial` | Existe (16 columnas) | Igual |
| `WMS_Maestro_Productos` | Existe (10 columnas) | Igual |
| `WMS_Maestro_Proveedores` | Existe (2 columnas) | Igual |
| `WMS_Usuarios_Cambios` | Existe desde el 23/11 | El cierre ya la conoce. Su exclusión del exportador está en el clon y **falta en el original** (sección G) |
| `WMS_Log_Accesos`, `WMS_Capacitacion`, `WMS_Dashboard_Cache` | Existen | Ya están fuera de la instantánea |
| `WMS_Alertas`, `WMS_KPI_Diario` | M1 | Son salida del cierre: salen de la instantánea en el mismo cambio |
| `WMS_Mando_Areas`, `WMS_Casos` | M2 | Se declaran en el cierre en el mismo cambio |
| `WMS_TR_*` | Transportación | Prefijo nuevo: se excluye o se declara antes de crear la primera |

## E. El contrato que M2 necesita de la Fase 0

M1 (solo mirar) puede empezar sin esto. M2 no. Si al llegar a M2 no existe, lo digo y paro.

| Pieza | Lo que dice el paquete | Lo que pido además |
|---|---|---|
| `_sesion_(token, permiso, almacen)` | Devuelve `{id, rol, almacenes, moneda, ia}` o lanza. Relee `WMS_Usuarios` | Que devuelva también `nivel` (1 a 6; 0 si está vacío), leído de la columna «Nivel» por su nombre. Que acepte `permiso` vacío: el Centro de mando se abre por nivel, no por `PermisosVista` |
| `_auditar_(sesion, accion, datos)` | Una fila en `WMS_Auditoria`, dentro del mismo candado que la escritura | Que `datos` acepte el número del caso (columna `CasoID`) |
| Candado | `LockService.getScriptLock()` en toda escritura | Candados cortos: el Dashboard y el acceso usan el mismo candado del script |
| El token en el navegador | Un solo envoltorio que lo manda siempre | Saber **antes** si el token irá como primer parámetro automático. Hoy lo paso a mano (`runGoogleScript('usuariosAdmPuedo', currentUser.token)`). El día que cambie el envoltorio, cambian en la misma subida las cinco `usuariosAdm*` y las mías, o el token llega dos veces |
| La sesión en caché | `wms_tok_<token>` con `id`, `verMoneda`, `verIA` y `almacenes` | Que esos cuatro nombres no cambien. M1 los lee mientras no exista `_sesion_` |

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
   - cambia `runGoogleScript` o cualquier llamada directa a `google.script.run`;
   - cambia lo que guarda la sesión en caché;
   - cambia el acceso del web app (`appsscript.json`): la portada del Operario se usa desde el teléfono.
5. **Quién publica.** Hoy publico yo en el original cuando me dicen «súbelo al original». Quién publica lo de la Fase 0
   no está decidido: está en las preguntas abiertas del plan.

**Orden que propongo** (falta el acuerdo):

1. Sube primero lo pendiente de la sección G. Es una línea.
2. La primera tanda de la Fase 0 (las siete funciones más peligrosas y las `getReporte*`) puede ir cuando esté lista.
   De la tabla A solo toca `_REPORTES_PERMITIDOS`, que yo no uso hasta M2.
3. M1 sube `accesoEntrar` y `EXPORT_HOJAS_FUERA`. Si para entonces ya cambiaste `Global_JS.html` o
   `Controller_Exportador.js`, parto de tu versión.
4. El envoltorio del token y `_sesion_` van juntos, en una subida avisada. Ese día adapto mis llamadas.

## G. Lo que tengo pendiente de subir al original

- `Controller_Exportador.js:35`: agregar `'WMS_Usuarios_Cambios': true` a `EXPORT_HOJAS_FUERA`.
  - Está en el clon y en el repositorio (commit `c4e2f1f`). En el original no.
  - No urge: el cierre ya ignora esa hoja. Pero es la misma línea que vas a tocar para `WMS_Auditoria`.

## Lo que M1 a M4 no hacen

- No consultan el SIC desde el WMS. «Ajustado en el SIC» lo comprueba el cierre, no el WMS. No uso `getDbConfig` ni
  `ejecutarConsultaSQL`.
- No cierran ni renombran funciones que ya existen.
- No escriben en `WMS_Conteos_Header` ni en `WMS_Conteos_Detalle`, salvo al crear un recuento con la función que ya
  existe.
