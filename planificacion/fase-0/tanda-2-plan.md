# Fase 0 · Segunda tanda: que ninguna función conteste sin sesión — plan

**Fecha:** 26/11/2026. **Estado:** con visto bueno de la dirección el 26/11/2026, por la tarde. Sus decisiones y lo que
agregó están al final («Decidido por la dirección»), y mandan sobre lo que este plan proponía.

El encargo es de la dirección (26/11/2026, mediodía): la sesión que se renueva con el uso, `_sesion_` en todas las
funciones públicas, y `WMS_Auditoria` con `CasoID` y candados. Entran además dos cosas ya decididas: el % de margen del
Kárdex cuenta como monto, y las tres funciones de menú del clon llevan guardia.

Todo se queda en el clon: nada sube al original hasta que el Centro de Mando esté completo.

## Lo que medí

Sobre el clon (versión 128) y sobre un ensayo del original (versión 140 más la tanda 1). Solo lectura. Los dos
medidores están aquí: `medir_tanda2.py` y `medir_tanda2_riesgo.py`.

| Qué son | Clon | Original | Qué propongo |
|---|---|---|---|
| Ya privadas (terminan en «_») | 245 | 120 | Nada |
| De antes de la sesión (entrar, salir, pedir el código, cambiar la clave) | 7 | 7 | Siguen públicas, como hoy |
| Las llama el navegador | 80 | 61 | Siguen públicas y empiezan por `_sesion_` |
| · de ellas, ya miran la sesión | 35 | 16 | Pasan a usar `_sesion_` (hoy cada módulo la lee a su manera) |
| · de ellas, **no la miran** | **45** | **45** | Es el trabajo de fondo de esta tanda |
| De disparador | 14 | 11 | Siguen públicas, con la guardia de disparador |
| Del menú del libro | 8 | 5 | Siguen públicas, con la guardia de menú |
| Internas (el navegador no las nombra) | 464 | 400 | Privadas: «_» al final |
| **Total** | **818** | **604** | |

Hoy el navegador puede llamar a 573 funciones del clon (484 del original). Al terminar serían unas 120, todas con
sesión o con guardia.

## Ocho cosas que encontré

1. **Parecer privada no es serlo.** 333 funciones empiezan con «_» pero no terminan con «_»: son públicas
   (`_stripMoney`, `_tokenAlmacenes`, `_expUsuarioToken`…).
2. **Las 45 sin sesión son las que más importan.** Crear, guardar, cerrar y cancelar un conteo (14, en
   `Controller_Inventario.js`); recepción (5); logística (4); exportar a Excel y mandar PDF por correo (8); catálogos y
   búsquedas (4); el Monitor (4); y cuatro sueltas. Dos de las 45 son falsas alarmas: su nombre coincide con el de una
   función de la página. La lista sale con `medir_tanda2.py --lista navegador`.
3. **Doce funciones creen al navegador cuando les dice quién es el usuario** (`crearTareaCiclico`,
   `crearInventarioPorClase`, `crearInventarioGeneral`, `crearTareaRecepcion`, `guardarYFinalizar`, `cerrarConRecuento`,
   `cerrarConAjuste`, `cancelarConteo`, `registrarImpresionConteo`, `guardarLogisticaAlmacen`,
   `cerrarConciliacionCompras`, `obtenerMisConteos`). **Cinco más escriben sin saber quién** (`guardarAvanceConteo`,
   `calcularDiferencias`, `guardarReferenciaSIC`, `agregarProductoExtraConteo`, `enviarHojaConteoManual`).
4. **La sesión se lee en diez lugares de siete archivos, cada uno a su manera, y ninguno la renueva.** Acceso,
   Reportes, Centro de mando, Usuarios, Manual, Turnos y Expediente.
5. **No hay candados donde más se escribe.** `Controller_Inventario.js`, `Controller_Recepcion.js`,
   `Controller_Logistica.js` y `Controller_ConteosCierre.js` no usan ninguno. Y `WMS_Auditoria` todavía no existe.
6. **De las 464 internas, 377 se renombran solas** (una definición y solo llamadas: 1,844 menciones). **87 piden
   mirarlas una por una:** su nombre aparece también entre comillas, como llave de un objeto o pasado como valor.
7. **26 no las llama nadie desde el servidor.** Seis son pruebas (`TEST_*`), unas doce se corren a mano desde el editor
   (`instalarTriggers`, `instalarDisparadorExportacion`, `verificarExportador`, las de turnos…) y el resto parece
   código muerto. Las que se corren a mano probablemente no pueden ser privadas: si el editor no las ofrece para un
   activador, tampoco las ofrecerá para ejecutarlas. Lo confirmo en el clon antes de tocarlas.
8. **Los disparadores** (probado el 26/11 en el clon): uno creado por código sí puede llamar a una función privada; pero
   el editor no ofrece funciones privadas al agregar un activador, y en el original los activadores se crean a mano.

## Cómo propongo hacerlo

**1. Un solo lector de sesión: `_sesion_(token, permiso, almacen)`.**

- Lee la sesión, relee la fila del usuario (activo, rol, almacenes, permisos, nivel) y la **renueva: 6 horas desde esta
  llamada**. Devuelve quién es, o lanza «Tu sesión venció. Vuelve a entrar.»
- El usuario sale siempre de ahí, nunca de lo que mande el navegador. Las doce funciones del punto 3 conservan su
  parámetro (para no tocar las pantallas), pero lo ignoran.
- Si se pide un permiso de pantalla o un almacén que la persona no tiene: «No tienes permiso para esto.»

**2. El navegador manda el token siempre, en un solo lugar.**

- `runGoogleScript` lo pone como primer dato de cada llamada. Las llamadas sueltas que hoy no pasan por ahí
  (`Global_JS.html`, `Modal_ExtraEjecucion.html`) pasan a usarlo. Las de antes de entrar no llevan token.
- Las 35 que hoy ya reciben el token a mano (30 de primero; cinco de último, entre ellas `getReporteSeguro`) dejan de
  recibirlo a mano en el mismo commit que su pantalla: si no, llegaría dos veces.
- **Si la sesión se perdió, la pantalla pide la clave ahí mismo y repite la llamada.** La persona no pierde lo que
  estaba haciendo. Es lo que cumple «nadie debe quedar fuera a mitad del turno» aunque la caché de Google suelte una
  sesión antes de tiempo.

**3. Las internas, privadas.** No reciben token: no tiene sentido pedirles sesión. Se renombran con el guion de la
tanda 1, crecido: mide cada nombre, cambia solo definiciones y llamadas, y se detiene si una cuenta no da lo medido.
Las 87 dudosas, a mano y de una en una.

**4. Disparadores, menú y mantenimiento, con guardia.** Las funciones de disparador conservan su nombre y llevan
`_esDisparoReal_` (la que ya tiene la copia a Drive). Las del menú y las que se corren a mano en el editor llevan
`_esMenuDelLibro_`. Las tres del clon (`prepararClon`, `anonimizarUsuarios`, `olvidarOrigenDelClon`), también.

**5. `WMS_Auditoria` y los candados, juntos.**

- Hoja nueva, solo se le agregan filas: `Fecha`, `UsuarioID`, `Accion`, `ConteoID`, `DetalleID`, `Campo`, `Antes`,
  `Despues`, `Motivo`, `CasoID`.
- `_auditar_(sesion, accion, datos)` escribe la fila **dentro del mismo candado** que el cambio.
- Nueve acciones: cambiar una cantidad contada, finalizar, mandar a recuento, ajustar, guardar la referencia del SIC,
  cancelar, imprimir, guardar la recepción de logística y cerrar la conciliación de Compras.
- Candado del script alrededor de cada una de esas escrituras, corto: si está ocupado más de 10 segundos, la pantalla
  dice «Otra persona está guardando. Intenta de nuevo.»
- ~~La hoja no viaja en la copia al cierre~~ **La hoja sí viaja en la copia** (decisión del 26/11: es su respaldo de
  cada noche) y el cierre la ignora desde el mismo cambio: no puede tumbar la carga.

**6. El margen del Kárdex.** A quien no ve montos no le llega el % de margen ni su alerta, y la pantalla no pinta esa
columna.

**7. Una prueba que lo cuide para siempre.** Recorre todas las funciones públicas del servidor y falla si alguna no
empieza por `_sesion_` o por una guardia, salvo las siete de antes de entrar. Nadie podrá agregar después una función
abierta sin que las pruebas lo digan.

## Los cambios, en seis bloques

Un commit por cambio, primero en el clon, y una prueba dentro del clon al final de cada bloque.

| Bloque | Qué | Cuántas | Qué puede notar la gente |
|---|---|---|---|
| A | `_sesion_` con renovación; los siete lectores pasan a usarlo | 35 funciones | La sesión ya no se corta a las 6 horas de haber entrado, sino a las 6 de no usar el WMS |
| B | Las internas, privadas. Por módulo, de menor a mayor riesgo | 464 (377 solas, 87 a mano) | Nada |
| C | El token en un solo lugar; `_sesion_` en las 45 que no la miran. Por pantalla: conteo, cíclico, recepción, logística, monitor, tareas | 45 funciones y 11 páginas | Con la sesión vencida, la pantalla pide la clave y sigue. Nadie puede actuar a nombre de otro |
| D | Guardias: disparadores, menú, mantenimiento y las tres del clon | unas 30 (cuatro ya la tienen) | Nada |
| E | `WMS_Auditoria`, `_auditar_` y los candados en las nueve acciones | 9 acciones | Si dos personas guardan a la vez, una espera unos segundos |
| F | El margen del Kárdex, y la prueba que recorre todas las públicas | 1 pantalla | Quien no ve montos deja de ver el % de margen |

El orden importa: A no rompe nada y ya da la renovación. B es grande pero no cambia lo que hace nadie. C es donde la
gente puede notar algo, y va pantalla por pantalla para poder volver atrás una sola.

## Cómo sé que no rompí nada

- **Pruebas del WMS** (325 hoy): por cada función del bloque C, que no conteste sin sesión, que no conteste con la
  sesión de otro almacén y que tome el usuario de la sesión; que la sesión se renueve con el uso y venza a las 6 horas
  sin uso; que cada acción deje su fila en `WMS_Auditoria`; que dos escrituras a la vez no se pisen.
- **La prueba del punto 7**, que recorre todas las públicas.
- **Sobras:** que no quede ninguna mención de un nombre viejo, como en la tanda 1.
- **Dentro del clon,** con la misma hoja de la tanda 1, crecida: la consola sin sesión contra **todas** las públicas
  (hoy probó 22 nombres; probaría unas 120), el recorrido por pantalla con dos roles y una jornada de trabajo normal
  mirando que nadie quede fuera.
- **Cuánto tarda:** `_sesion_` relee los usuarios en cada llamada (unos 0.3 segundos, medido en el Centro de mando). Lo
  mido antes y después en el guardado de un conteo, que es la llamada que más se repite.
- **El cierre:** la copia de la noche después del bloque E, que la acepte.

## Lo que no entra (la dirección no lo ha nombrado)

`FechaCierre` y `UsuarioCierre` en todo cierre, congelar la diferencia al cerrar, el contador de recuentos en su
columna, los identificadores sin choque, que no se pueda editar un conteo cerrado, los cuatro errores de reportes, las
claves en texto, las fotos compartidas, el acceso del web app y bajar ADMINs.

## Lo que necesito

1. **Visto bueno a este plan y a su orden** (A a F).
2. **Seis decisiones:**

| # | La pregunta | Lo que propongo |
|---|---|---|
| 1 | Las 464 internas: ¿privadas, en vez de pedirles sesión? | Sí. No reciben token; privadas es más fuerte que con sesión |
| 2 | ¿El token viaja siempre como primer dato, puesto por un solo envoltorio? | Sí. Las 35 que hoy lo reciben en otro puesto cambian con su pantalla |
| 3 | ¿`_sesion_` relee los usuarios en cada llamada (un usuario desactivado pierde el acceso al instante, y cuesta unos 0.3 segundos), o los guarda hasta un minuto? | Releer siempre, como en el Centro de mando. Si el guardado de un conteo se siente lento, lo traigo medido |
| 4 | Los disparadores del original: ¿conservan el nombre y llevan guardia, o se le da al original el permiso de crearlos por código para poder volverlos privados? | Guardia. Dar un permiso nuevo obliga a autorizar otra vez el WMS publicado |
| 5 | `WMS_Auditoria`: ¿fuera de la copia que va al cierre, por ahora? | Sí. El cierre la puede leer más adelante, cuando haga falta |
| 6 | Las seis pruebas `TEST_*` y el código que nadie llama: ¿los vuelvo privados y ya, o los borro? | Privados. Borrar es otra conversación |

3. **Dos miradas de un minuto en el clon,** cuando toque el bloque D:
   - En el editor, la lista de funciones para «Ejecutar»: si ofrece alguna terminada en «_».
   - Correr desde el editor una función con la guardia de menú, para confirmar que la deja pasar.

## Decidido por la dirección (26/11/2026, por la tarde)

**Visto bueno al plan y a su orden (A a F).** Las seis decisiones:

| # | La decisión | Qué cambia de lo que proponía |
|---|---|---|
| 1 | Las 464 internas, privadas | Nada |
| 2 | El token, siempre de primero y por un solo envoltorio, **incluidas las llamadas directas a `google.script.run` y el `runGS` del Manual** | Nada: ya iban |
| 3 | Releer los usuarios en cada llamada | Nada |
| 4 | Activadores del original: guardia, no permiso nuevo | Nada |
| 5 | **`WMS_Auditoria` SÍ va en la copia** (es el respaldo de cada noche) **y el cierre la ignora en el mismo cambio.** Se leerá cuando M4 necesite los patrones por persona | Yo proponía dejarla fuera de la copia. Va dentro |
| 6 | Las pruebas `TEST_*` y el código sin llamadas: privados, no borrados | Nada |

**Sobre `WMS_Auditoria`, antes de programarla:**

- **No una fila por cada autoguardado.** Solo cuando cambia el valor de una línea, con el antes y el después.
- La dirección pide saber **cuántas filas por día** se esperan. Va en «Cuántas filas», abajo.

### Cuántas filas tendría `WMS_Auditoria`

Medido el 26/11/2026 en la base del cierre, sobre los últimos 60 días del WMS (solo lectura):

| Qué | Lo medido |
|---|---|
| Días con conteos | 42 |
| Renglones contados por día | Promedio 17 · mediana 13 · nueve de cada diez días, menos de 32 · el día más cargado, 117 (22/10) |
| Conteos por día | Promedio 4 · el día más cargado, 13 |
| De qué son | 383 renglones de conteos y 313 de recepciones |

- La pantalla guarda **un renglón por vez, cuando la persona cambia el dato y sale de la casilla**. No guarda por reloj.
  Un renglón con varias presentaciones (cajas y unidades) se guarda una vez por casilla: dos o tres cambios.
- Con la regla de la dirección (una fila solo si el valor cambia), cada renglón contado deja de una a tres filas, y cada
  conteo, unas tres más (imprimir, finalizar y cómo se cerró).

| | Filas esperadas |
|---|---|
| Un día normal | **Unas 50** |
| El día más cargado de los últimos 60 | Unas 300 |
| Un año | Unas 12 mil (120 mil celdas: la hoja aguanta 10 millones) |

Es una estimación. El número de verdad lo mido en el clon cuando el bloque E esté dentro, contando un conteo completo.

**Lo que la dirección agregó a la tanda 2:**

| Bloque | Qué | Antes de hacerlo |
|---|---|---|
| G | **Claves:** `ACCESO_ACEPTAR_TEXTO=NO` y `ACCESO_BORRAR_TEXTO=SI` | Comprobar que ningún usuario activo se queda sin poder entrar |
| H | **Fotos y documentos de logística nuevos:** sin «cualquiera con el enlace» | Ver quién abre hoy esos enlaces y cómo los verá después |

**Para una tanda 3 (integridad), solo anotado:** `FechaCierre` y `UsuarioCierre` en todo cierre, el contador de
recuentos fuera de la columna L, los identificadores sin choque, no editar conteos cerrados y los dos correos rotos.

**Anotado para la tanda 3 el 02/12/2026** (dirección: «Expediente y Sobreventa: anótalos para la tanda 3, sin tocarlos
ahora»): el mismo filtro de anuladas que tenía el Kárdex sigue en `_expSqlHistoria_` (`Controller_Expediente.js`) y en
`_sobreventaSQLMovimientos_` (`Controller_Sobreventa.js`). Cruza cada movimiento con su documento y saca los que estén
en `C`, `N`, `Anulado` o `Cancelado`, estados que el SIC no usa: no saca nada. En el Kárdex se quitó ese día, medido
antes y después (`planificacion/kardex/plan.md`). Aquí hay que decidir lo mismo: quitarlo, no «arreglarlo».

**Sigue sin nombrarse** (fuera hasta que la dirección diga): congelar la diferencia al cerrar, los otros dos errores de
reportes (el de tránsito y la lectura de Optimar), el acceso del web app y bajar ADMINs.

**«Centro de Mando completo» quiere decir M1 a M4.** Transportación va aparte. Hasta entonces nada sube al original.

**El activador viejo `motorImportarAutomatico` del clon se borra.** Lo borra quien entra al editor del clon: yo no puedo
abrirlo.

## Decidido por la dirección (30/11/2026, mediodía)

Respuestas al informe del 30/11 (`prompt-informe-2026-11-30.md`). **El orden cambia: E (con el guardado rápido) → F → M2.**
D, G, H, C9 y C11 pasan al paquete de antes del original: se hacen entre las piezas de M2, con la revisión local y una
prueba de 5 minutos cada uno.

| # | La decisión | Cómo queda |
|---|---|---|
| 1 | **Sesión: releer como mucho cada 30 segundos por persona.** Guardar en «Usuarios y roles» invalida al instante a esa persona. Al releer, quien está inactivo o ya no existe pierde su sesión; si la hoja se lee mal, nada cambia. Medirlo en el clon antes de darlo por bueno; recortar más solo si todavía se nota | **Hecho** (commit `71de354`), en el clon como versión 135. Cambia la decisión 3 del 26/11 y una mía del bloque A (ya no se conserva la sesión del inactivo). Falta la medida dentro del clon |
| 2 | **C9 y C11, después de E.** Mientras exista la lista, la prueba que recorre las públicas la cruza con el servidor. **Antes del original, obligatorios** | **Hecha la prueba** (`pruebas_wms/publicas.test.js`, commit `d6f0765`): las 120 públicas clasificadas, toda puerta con `_sesion_` en la lista, y todo lo de la lista existe, recibe el token de primero y pide sesión |
| 3 | **Guardar un renglón entra en el bloque E, no en la tanda 3.** Primero el guardado rápido (leer solo lo necesario), después el candado, solo alrededor de la escritura y su fila de auditoría. En la misma función: que el renglón sea de ese conteo, y que el conteo exista y esté abierto. El autoguardado avisa si falla: reintenta solo y, si no puede, marca la casilla como no guardada. Antes, medir cuántos guardados se habrían rechazado | **Medido: ninguno** (abajo). Lo demás, en el bloque E |
| 4 | **Una prueba de 5 minutos por bloque, y un solo mensaje por bloque:** qué pegar en la consola, qué mirar y qué debe salir. Nada entre medio | Así desde hoy |
| 5 | **Revalorar una vez** los renglones abiertos con costo viejo. El antes y el después, en el informe | **Hecho** a las 12:57 p. m. (abajo) |
| a | **Reingreso:** el acceso sale con el usuario fijo; si entra otra persona, se recarga sin repetir nada; una sola pantalla de acceso aunque fallen varias llamadas: se encolan y se repiten en orden, una vez; nunca en bucle. Si falta, va antes de E | **Faltaban tres cosas y están hechas** (commit `5703f44`, versión 135): el usuario no iba fijo, lo pendiente se repetía todo a la vez y no en orden, y la otra persona entraba sin recargar. Falta verlo dentro del clon (la recarga de la página no se puede probar fuera) |
| b | **`WMS_Auditoria` protegida:** solo la cuenta dueña la edita | Anotado en el bloque E |
| c | Confirmar que lo demás está anotado con su bloque | Abajo: dos estaban; **tres no estaban y quedan anotadas ahora** |

### Lo que la dirección pidió confirmar (punto c)

| Qué | Bloque | ¿Estaba anotado? | Cómo queda anotado |
|---|---|---|---|
| El plan B de la guardia del editor | D | **No** (solo estaban las dos miradas en el clon) | Las 13 que se corren a mano llevan la guardia del menú. Primero se mira en el clon si el editor ofrece funciones terminadas en «_» y si deja pasar una con guardia. **Plan B, si el editor no las deja correr:** se ponen en el menú del libro (de donde la guardia sí deja pasar), y las que no deben estar a mano de nadie se vuelven privadas |
| El orden de las claves | G | **No** (solo «comprobar que nadie se queda fuera») | 1) Dentro del WMS, contar los usuarios activos que solo tienen la clave en texto (cuentas e identificadores, nunca la clave). 2) Esos entran una vez (su clave pasa a huella) o se les pide clave nueva. 3) `ACCESO_BORRAR_TEXTO=SI`. 4) Al final, `ACCESO_ACEPTAR_TEXTO=NO`. En ese orden: si se apaga primero el texto, quien no tiene huella se queda fuera |
| Dónde se muestran las fotos | H | **A medias** («ver quién abre hoy esos enlaces») | Antes de quitar «cualquiera con el enlace»: la lista de cada sitio donde hoy se enseña una foto o un documento (Logística y cierre de Compras, la cola de llegadas, los correos y los PDF), y cómo se verá en cada uno después |
| Los Activadores del original contra las funciones renombradas | Antes del original | Sí (en «Cómo va», bloque B) | Antes de cualquier subida, la lista de Activadores del original se compara con las 451 renombradas (`ejecutarReporteSemanalAutomatico` pudo ser de un activador puesto a mano) |
| `doGet` y `doPost` | D | **No** | `doGet` es la única entrada y es de «antes de entrar»; no hay `doPost`. La prueba que recorre las públicas falla si aparece uno. Quién puede abrir la página (el acceso del web app) sigue sin nombrarse |

### Cuántos guardados se habrían rechazado (medido el 30/11/2026, solo lectura)

En la historia del WMS original que guarda el cierre (cada versión de cada renglón, del 29/09 al 30/11/2026):

| Qué | Lo medido |
|---|---|
| Renglones de conteo | 5,466 (5,965 versiones) |
| Guardados vistos (el físico de un renglón cambió entre dos versiones) | 261 |
| Con el conteo en «Abierto» o «Conteo Iniciado» antes del cambio | 261 |
| **Con el conteo ya cerrado antes del cambio** | **0** |
| Renglones cuyo conteo no existe (última copia) | 0 |
| Identificadores de renglón repetidos | 0 |

**Las reglas nuevas no habrían rechazado ningún guardado.** Lo que la historia no deja ver: un guardado que no cambió nada, y
si alguna vez llegó un renglón con el número de otro conteo (con identificadores sin repetir y sin renglones huérfanos, la
pantalla siempre manda la pareja correcta).

### La revaloración de una sola vez (30/11/2026, 12:57 p. m.)

`cierre_semanal/revalorar_una_vez.py` (commit `be3ce0a`), entre dos vueltas del cierre, en una sola transacción.

| | Antes | Después |
|---|---|---|
| Renglones abiertos con un costo anterior | 44 (R04: 43; R06: 1), de las semanas 39 a 47 | 0 |
| Lo que suman esos 44 | RD$ 4,993,494.16 | RD$ 4,992,282.45 (−RD$ 1,211.71) |
| Pérdida abierta | RD$ 989,337.96 | RD$ 989,337.96 (igual: ninguno es de pérdida) |
| Todos los abiertos | RD$ 16,410,944.48 | RD$ 16,409,732.77 |

- **Por qué 44 y no 114, y RD$ 1,212 y no RD$ 11,137:** no se cerró ninguno ni los volvió a ver su regla. En cuatro días
  el costo del maestro de 70 de esos renglones alcanzó al que tenían guardado (el maestro toma el precio de la última
  compra, que el kárdex ya traía). La diferencia del 26/11 era, en buena parte, cuestión de horas.
- Cada renglón lleva su evento «revalora» con el antes y el después. No cambió ningún estado ni corrió ninguna regla.
- **No es para siempre.** Lo abierto de semanas viejas se vuelve a quedar atrás cada vez que cambia un costo en el
  maestro: la vuelta de las 6:10 p. m. solo revalora cinco semanas. Para que no vuelva a pasar, esa vuelta tendría que
  revalorar todo lo abierto. Es una decisión de la dirección; no está hecho.

## Cómo va

### Bloque A — hecho y en el clon (26/11/2026, 1:48 p. m.; implementación V40, versión 129)

| Cambio | Commit | Qué hizo |
|---|---|---|
| A1 | `c52d901` | `_sesionLeer_` y `_sesion_` en `Auth.js`, con sus pruebas (`pruebas_wms/sesion.test.js`) |
| A2 | `80c962c` | Los lectores del acceso: la sesión al recargar, montos, IA y almacenes |
| A3 | `8ae86c9` | Los reportes leen la sesión una sola vez |
| A4 | `006a926` | La sesión no lee la columna de la clave, y no se pierde si la hoja se lee mal |
| A5 | `529471a` | Centro de mando |
| A6 | `16c93ac` | Usuarios y roles |
| A7 | `abe69da` | Manual |
| A8 | `af73932` | Turnos y Diferencias |
| A9 | `73c6bba` | Las acciones del Expediente |

- **La llave de la sesión ya solo la toca el acceso:** la guarda al entrar, la borra al salir y la lee `_sesionLeer_`.
- **La sesión se renueva con cada uso:** 6 horas desde la última llamada de cualquiera de estas 35 funciones. Las 45 que
  todavía no miran la sesión (bloque C) no la renuevan aún.
- **Tres cosas que cambiaron de paso, a propósito:**
  1. Quién ve montos, qué almacenes y qué pantallas tiene lo dice la hoja de hoy, no lo guardado al entrar. Un cambio
     de rol vale desde la llamada siguiente, sin volver a entrar.
  2. Un usuario desactivado deja de recibir reportes al instante (antes seguía hasta que venciera su sesión). Si lo
     reactivan antes de 6 horas, sigue sin volver a entrar.
  3. Un solo texto para la sesión vencida, en todos los módulos: «Tu sesión venció. Vuelve a entrar.»
- **Dos cuidados que no estaban en el plan:**
  1. El lector de sesión lee la hoja de usuarios en dos partes, saltando la columna de la clave. El Manual ya cuidaba
     eso; ahora lo cuida todo lo que pida sesión.
  2. Si la hoja de usuarios se lee mal un momento, esa llamada no pasa, pero la sesión no se borra: nadie queda fuera a
     mitad del turno por un mal rato de la hoja. Y si la hoja no se deja leer, sale ese error, no «sesión vencida».
- **Pruebas del WMS:** 333, todas pasan. Las comprobaciones de pantallas (auditoría, expediente, packing y Centro de
  mando), también.
- **Probado dentro del clon el 30/11/2026:** quien entra como Admin contestó «todo bien» (un reporte, el Centro de
  mando, Usuarios y roles, el Manual y un reporte con el usuario de almacén). La copia a Drive de la noche del 26/11 ya
  salió con este bloque y pasó la revisión del cierre.
- **Falta:** medir cuánto tarda ahora una llamada (sale en las «Cifras para el cotejo»; se pide con la prueba siguiente).

### Bloque B — hecho el 26/11/2026; en el clon desde el 30/11/2026 a las 9:30 a. m. (implementación V40, versión 130)

**451 funciones internas ya son privadas.** El navegador podía llamar a 573 funciones del clon; ahora, a 122.

| Qué | Cuántas | Cómo |
|---|---|---|
| Limpias (una definición y solo llamadas) | 351 | El guion, archivo por archivo: 25 commits |
| Dudosas, revisadas una por una | 86 | 15 commits. Eran: comprobaciones `typeof nombre === 'function'`, funciones pasadas como valor (`map`, `forEach`), llamadas dentro de plantillas de correo (`formatNum`), textos de registro, dos definiciones repetidas (`formatDateISO`, `formatNum`) y el `module.exports` de `Turnos_Logica.js` (55) |
| Pruebas `TEST_*` y código que nadie usa | 14 | 11 commits. Decisión 6: privadas, no borradas |
| **Total** | **451** | Un commit por archivo; las 333 pruebas pasan en cada uno |

- **El guion:** `aplicar_tanda2_b.py`. Lo medido al empezar quedó congelado en `tanda2_b_esperado.json`; antes de escribir
  compara cada nombre con eso y se detiene si una cuenta no da. Nunca se detuvo.
- **La comprobación que no depende del guion:** sobre el texto crudo de todo el clon (código, comentarios, comillas y
  páginas) no queda ni una mención del nombre viejo de ninguna de las 451. Solo se quedan, a propósito, las 55 llaves del
  `module.exports` de `Turnos_Logica.js`: las usan las pruebas en Node.
- **De paso se cerraron tres puertas que no se veían:** `crearTareaInventarioGeneral` (creaba un conteo sin sesión y
  nadie la usaba), `getDashboardKPIs` (la entrada vieja del tablero) e `iaEstadoWMS`.
- **Quedan públicas 13 internas: las que se corren a mano desde el editor.** Van al bloque D, con guardia:
  `instalarTriggers`, `instalarDisparadorExportacion`, `quitarDisparadorExportacion`, `verificarExportador`,
  `verificarConexionSIC`, `verificarConteosCierre`, `probarNuevoWebService`, `iaConfigurarKey_DESDE_EDITOR`,
  `turnosSincronizarDisparador`, `turnosProbarProveedores`, `turnosProbarRecogida`, `turnosLimpiarPruebasVer` y
  `turnosLimpiarPruebasBorrar`.
- **Un cuidado para el día del original:** `ejecutarReporteSemanalAutomatico` no la llama nadie y por el nombre pudo ser
  de un activador puesto a mano. En el clon no lo es. Antes de subir algo al original hay que mirar su lista de
  Activadores contra las funciones que cambiaron de nombre.
- **Fuera del WMS nadie las llama.** Varios programas del cierre nombran funciones del WMS, pero en sus comentarios (son
  su espejo en Python); la carpeta «16-Recepción y Conteo Cíclicos» es una copia vieja que no se toca.

### Bloque C — las 78 funciones que usan las pantallas piden sesión (30/11/2026, versión 134); C1 a C6 probados dentro del clon; C9 y C11, aplazados

**La versión 130 lleva juntos el bloque B y los pasos C1 a C5.** Antes de subir, el clon tenía exactamente lo de la
versión 129; después, la versión 130 quedó igual a la carpeta local (83 archivos). Volver atrás: apuntar la V40 a la 129.
La prueba dentro del clon está en `tanda-2-prueba-en-el-clon.md`: la consola (54 pruebas), el recorrido, el usuario que
sale de la sesión, la sesión vencida que no saca a nadie y lo que queda por mirar.

**Un error mío que la prueba en el clon encontró a los quince minutos (30/11/2026), arreglado en la versión 131:**

- «Recepción» pedía la lista de sucursales **al cargar la página, antes de que nadie entrara**. Desde el paso C4 esa
  lista pide sesión: la llamada fallaba y las sucursales no se cargaban (sin ellas no se puede recibir un traslado).
- Además el envoltorio tomaba ese fallo por una sesión vencida: le cambiaba el título al acceso («Tu sesión venció») y,
  cuando la persona entraba, la trataba como «otra persona».
- **El arreglo (commit `8583307`):** las sucursales se piden al entrar (`initData`), y el envoltorio no intenta un
  reingreso si no hay nadie dentro.
- **Por qué no lo vieron mis pruebas:** probaban cada función y el envoltorio por separado, no lo que una página pide
  sola al cargar. Quedaron dos pruebas nuevas, y una regla para lo que falta del bloque C: **antes de ponerle sesión a
  una función, buscar si alguna página la llama al cargar** (`DOMContentLoaded`) o antes de entrar.
- **Para que no dependa de acordarme (30/11/2026, 9:57 a. m.):** `pruebas_wms/manual/recorrido.js` abre la página de
  verdad en un Edge sin ventana, con un servidor de mentira que ahora exige la sesión como el de verdad. Recorre 14
  pantallas, la página recién cargada con la entrada por el formulario, y la sesión que vence con la pantalla abierta:
  **71 comprobaciones. Contra la versión 130 fallan 35, con el mismo texto que salió en el clon; con la 131 pasan todas.**
  Se corre antes de cada subida al clon, con las pruebas de Node (357) y `mando_local.js` (131). Lo que no cubre: lo que
  contesta el servidor de verdad (eso lo prueban las pruebas de Node y la consola dentro del clon) y las pantallas que no
  están en las fotos del manual (Dashboard, Kárdex, reportes, Expediente, Control de ajuste).

El detalle del bloque (cómo se hace y el orden) está en `tanda-2-bloque-c.md`.

| Paso | Commit | Qué |
|---|---|---|
| C1 | `c1781ea` | El envoltorio del navegador pone el token de primero a las funciones de una lista, y si el servidor dice «Tu sesión venció. Vuelve a entrar.» abre el acceso encima de la pantalla y repite la llamada |
| C2 | `de1a06d` | Mis tareas: `obtenerMisConteos` |
| C3 | `f2a3d04` | Cíclico: crear un cíclico, por clase o general, y el buscador de productos (5 funciones) |
| C4 | `0a5a78c` | Recepción: 5 funciones |
| C5 | `94a9fdb` | Logística: 4 funciones |
| C4, arreglo | `8583307` | Recepción ya no pide las sucursales antes de que alguien entre (versión 131) |
| C6 | `5267c37` | El conteo: 13 funciones (versión 132) |
| C6, medir | `47f65c0` | La sesión y el guardado dicen cuánto tarda cada paso (versión 133) |
| C7, C8 y C10 | `8841f1c` | El Monitor (13), las dos listas comunes y las dos falsas alarmas (versión 134) |
| C9 y C11 | — | **Aplazados** (ver abajo): que el token lo ponga siempre el envoltorio, y borrar la lista |

- **Con C1 a C5, de las 80 funciones que llama el navegador, 50 ya pedían sesión** (eran 35). Faltaban 30: el conteo
  (13), el Monitor (13), dos comunes y las dos falsas alarmas. (Con C6 son 63; ver abajo.)
- **Cada una quedó partida en puerta y trabajo.** La puerta pide la sesión; el trabajo es privado. Donde la página mandaba
  el usuario, se ignora: el conteo, la recepción y lo guardado en Logística quedan a nombre de quien está en la sesión.
- **Crear un cíclico o una recepción comprueba además el almacén:** tiene que ser uno de los de la persona.
- **Una puerta que se cerró de paso:** «Mis tareas» entregaba las tareas de todos los almacenes a quien mandara «admin»
  como usuario. Ya no.
- **Pruebas del WMS:** 354, todas pasan (`bloque_c.test.js` y `envoltorio.test.js` son nuevas).
- **La parada antes del conteo se cumplió.** El conteo (C6) es la pantalla que más se usa y la que más escribe: antes de
  tocarla, el patrón tenía que verse funcionando dentro del clon. Quien entra al clon probó el bloque A y, el 30/11/2026,
  la ronda del bloque B y de C1 a C5 (`tanda-2-resultados.md`): la consola 54 de 54, el recorrido, el usuario de la
  sesión, la sesión vencida, y las cifras del Centro de mando 140 de 140.

#### C6 — el conteo (30/11/2026; commit `5267c37`; en el clon desde las 11:11 a. m., versión 132)

Antes de subir, el clon tenía exactamente lo de la versión 131; después, la versión 132 quedó igual a la carpeta local
(83 archivos). Volver atrás: apuntar la V40 a la 131.

- **Las trece funciones de la pantalla del conteo piden sesión.** Con las 15 de antes van 28 con puerta; de las 80 que
  llama el navegador, **63 ya piden sesión**. Faltan 17: el Monitor (13), dos comunes y las dos falsas alarmas.
- **Lo que deja de creerle al navegador:** «solo el usuario 1 cancela un conteo» se decidía con el usuario que mandaba
  la página; bastaba mandar «1». Ahora sale de la sesión. Igual el recuento (queda a nombre de quien lo mandó a recontar)
  y el correo de «Inicio Conteo».
- **«Enviar» (el reporte por correo) ya no es una función abierta:** quien pudiera abrir la página del WMS podía, sin
  entrar, hacer que el WMS mandara ese correo a la dirección que quisiera.
- **Solo la sesión, todavía no el almacén.** Es el primer paso de los dos que dice `tanda-2-bloque-c.md`: ninguna función
  contesta sin sesión. Exigir además que el conteo sea de un almacén de la persona queda para cuando `WMS_Auditoria`
  (bloque E) enseñe quién toca qué: hoy no hay con qué comprobar que esa regla no deja a nadie sin poder contar.
- **Guardar un renglón dice cuánto tardó:** la respuesta trae `ms.sesion` (comprobar la sesión) y `ms.trabajo`
  (guardar). Es el «antes y después» del plan en una sola medida: antes tardaba `trabajo`; ahora, `sesion + trabajo`.
- **Agregar un producto ya no llama directo** (`Modal_ExtraEjecucion.html`). De paso: si la llamada fallaba, el botón se
  quedaba girando para siempre; ahora avisa y vuelve a su estado.
- **Pruebas:** 366 de Node (8 nuevas del conteo, y el texto de consola de la hoja de prueba, que ni con las trece puertas
  abiertas toca nada), 81 del recorrido de la página (guardar, agregar un producto, la sesión que vence a mitad de un
  conteo y el texto que mide el guardado) y 131 del Centro de mando.
- **La prueba dentro del clon:** `tanda-2-c6-prueba-en-el-clon.md`, seis partes.

**Lo que vi de paso y no toqué (para la tanda 3, integridad):**

- **El autoguardado del conteo no avisa si falla.** La pantalla manda el renglón y no mira la respuesta: si el servidor
  no guarda (se cayó la red, la tarea ya está cerrada), quien cuenta no se entera. Es de siempre, no de esta tanda.
- **Guardar un renglón no comprueba que el renglón sea de ese conteo.** Lo busca por su identificador en toda la hoja:
  con el número de un conteo abierto y el identificador de un renglón de uno cerrado, lo escribe. Va con «no editar
  conteos cerrados».
- **Si el conteo no aparece en la hoja, guarda igual:** la comprobación de «tarea cerrada» solo corre si lo encuentra.

**El paso C6 quedó probado dentro del clon el 30/11/2026** (`tanda-2-resultados.md`): la consola, 39 de 39; lo demás, dicho
por quien prueba. **Y lo que la medida enseñó:** la sesión agrega unos 0.8 segundos por llamada (entre 0.6 y 1.2), y guardar
un renglón ya tardaba unos 3 segundos en el servidor. Falta decidir cómo recortar lo de la sesión; los pasos salen con las
«Cifras para el cotejo» desde la versión 134.

#### C7, C8 y C10 — el Monitor, lo común y las falsas alarmas (30/11/2026; commit `8841f1c`; en el clon desde las 12:14 p. m., versión 134)

Antes de subir, el clon tenía exactamente lo de la versión 133; después, la versión 134 quedó igual a la carpeta local
(83 archivos). Volver atrás: apuntar la V40 a la 133.

- **Con esto, las 78 funciones públicas que nombra alguna página piden sesión.** Ninguna recibe del navegador quién es el
  usuario y ninguna se llama sin pasar por el envoltorio (`mapa_bloque_c.py`: 0 sin sesión). Eran 80; las dos falsas
  alarmas (`formatMoney` y `_stripMoney` del servidor) pasaron a ser privadas.
- **El Monitor (13):** la trazabilidad, las fugas ABC, el buscador del Kárdex, los tres PDF por correo, los seis Excel y
  «mandar a contar» desde un reporte. Los PDF mandaban un correo a la dirección que dijera el navegador, sin sesión.
- **«Mandar a contar» queda a nombre de quien tiene la sesión y solo en almacenes de la persona,** como crear un cíclico.
  Se miró antes en la copia del WMS original del 30/11/2026: de 1,262 conteos, ninguno lo creó alguien que no tuviera
  ese almacén (915 los creó un ADMIN). La regla no le quita nada a nadie.
- **Lo común (2):** las listas de líneas y de proveedores, que la página pide al entrar, van por el envoltorio.
- **Los envíos automáticos** (el seguimiento y el ABC semanal) llaman a los trabajos: no dependen de ninguna sesión.
- **Pruebas:** 375 de Node, 81 del recorrido de la página y 131 del Centro de mando.
- **La prueba dentro del clon, una sola para cerrar el bloque:** `tanda-2-c7-prueba-en-el-clon.md` (5 minutos).

#### C9 y C11 — aplazados (decisión mía del 30/11/2026, dicha a quien prueba; falta que la dirección la acepte)

- **Qué son:** que las 35 funciones que ya pedían sesión dejen de recibir el token «a mano» desde cada pantalla (cinco lo
  reciben de último) y lo ponga siempre el envoltorio; y borrar la lista. Es la decisión 2 de la dirección.
- **Decisión de la dirección del 30/11/2026: después de E, sí; y obligatorios antes de cualquier subida al original.**
- **Por qué después:** no cambian la seguridad (esas 35 ya la piden), tocan todas las pantallas (tablero, diferencias,
  Expediente, IA, Centro de mando, Manual, turnos, usuarios y los reportes) y obligarían a otro recorrido completo dentro
  del clon. El 30/11 quien prueba dijo que no siente avances: lo que sigue debe acercar a M2 y verse.
- **Qué propongo en su lugar:** seguir con el bloque E (la hoja de auditoría: quién cambió qué), que M2 necesita y que se
  ve, y con el D (guardias). C9 y C11 se hacen cuando el recorrido local cubra esas pantallas, sin cargarle la prueba a nadie.

### La página y el mebibyte (30/11/2026)

- **La versión 135 no arrancó en el clon** (la V40 volvió a la 133 a la 1:26 p. m.). La página entera había llegado a
  1,048,542 bytes, a 34 del mebibyte (1,048,576). **Causa probable, no probada: el peso.** El detalle, en
  `tanda-2-resultados.md`.
- **Versión 136 (commit `3966725`, 1:59 p. m.):** el contenido de la 135 con la página aligerada al servirla
  (`_aligerar_`, en `Main.js`): 1,009,687 bytes. Antes de subir, el clon tenía exactamente lo del commit `3190bdd`;
  después, la versión 136 quedó igual a la carpeta local (83 archivos). Volver atrás: apuntar la V40 a la 133.
- **Regla nueva antes de cada subida:** `pruebas_wms/pagina.test.js` (el peso de la página). Falla 8 KB antes del
  mebibyte: si falla, no se sube.
- **Decisión que falta, de la dirección:** cómo sacar peso de la carga inicial. Quedan 30 KB hasta donde la prueba falla y
  cada bloque agrega código (78 KB entre el 23 y el 30/11). Caminos: (a) que el Monitor se cargue solo al abrirlo (516 KB,
  la mitad de la página); (b) quitar también la sangría y los comentarios de los guiones (unos 185 KB; pide una herramienta
  que entienda JavaScript, porque dentro de una plantilla de texto la sangría sí cuenta); (c) las dos.

### Bloque E — hecho en esta PC el 30/11/2026 (commits `276ba67` y `77c1bb7`); sin subir al clon

**No está en el clon.** Sube cuando quien prueba conteste por la versión 136 (si la página carga): así cada versión
contesta una sola pregunta. La prueba, una sola y de 5 minutos: `tanda-2-e-prueba-en-el-clon.md`.

**1. Guardar un renglón, rápido** (decisión 3 del 30/11):

- Antes leía enteras las dos hojas de conteos (y otra vez los encabezados, y la cola de llegadas) para escribir dos
  celdas. Ahora lee la columna de los números de conteo, la fila del conteo y las dos columnas que ubican los renglones.
  En la prueba, con 400 renglones ajenos delante: menos de la quinta parte de las celdas. **Cuánto tarda de verdad, lo
  dirá la consola de la prueba dentro del clon** (antes: 3.3 s de mediana en el servidor).
- **El conteo tiene que existir y estar abierto.** Cerrado quiere decir: Finalizado, Cerrado, Cerrado con Ajuste,
  Cancelado, Cancelado - No Cumplimiento, Exportado ERP, Completado o Ajustado (antes solo miraba los tres primeros, y si
  el conteo no existía guardaba igual).
- **El renglón tiene que ser de ese conteo.** Si uno no lo es, o ya no existe, no se escribe ninguno.
- **Solo números.** Un texto en la cantidad no entra a la hoja (uno que empiece por «=» sería una fórmula).
- **Solo se escribe lo que cambia.** Un autoguardado con el mismo valor no escribe ni anota nada.
- Un conteo que no es una recepción ni un recuento no consulta la cola de llegadas: nunca está en ella.

**2. El candado** (`_conCandado_`, en `Auditoria.js`): el del script, 10 segundos; ocupado, la respuesta dice «Otra persona
está guardando. Intenta de nuevo.» Va **solo alrededor de la escritura y de su fila de auditoría**. Lo lento queda fuera:
ubicar el conteo y los renglones, el SIC, subir fotos a Drive, los correos, crear el recuento. Dentro se vuelve a leer la
fila como está en ese instante: el estado del conteo (si lo cerraron mientras se esperaba, no se guarda), el contador de
recuentos, el estado previo al cancelar, si la hoja ya fue impresa y las fotos que ya tenía la recepción.

**3. `WMS_Auditoria`** (`_auditar_`): `Fecha`, `UsuarioID`, `Accion`, `ConteoID`, `DetalleID`, `Campo`, `Antes`, `Despues`,
`Motivo`, `CasoID`. Nace sola con el primer cambio, al final del libro, y **protegida**: la editan la cuenta dueña del
libro y la cuenta con la que corre el WMS (Google no deja quitar a ninguna de las dos); nadie más. No usa ningún permiso
nuevo del proyecto. Viaja en la copia de cada noche y **el cierre la ignora** (`extraer_wms.py`, `IGNORAR`, en este mismo
cambio; su banco lo comprueba).

| Acción (`Accion`) | Qué anota |
|---|---|
| `cantidad` | Una fila por renglón que cambió: `Total_Convertido`, antes y después (si solo cambió lo digitado, `Conteo_Unidades`) |
| `imprimir` | `Estado`: de «Abierto» a «Conteo Iniciado» |
| `finalizar` | `Estado`: a «Finalizado» |
| `recuento` | `Estado`: a «Cerrado», con la nota «Reenvío n/3: motivo» |
| `ajuste` | `Estado`: a «Cerrado con Ajuste», con el motivo |
| `referencia_sic` | `ReferenciaERP_Cierre`, antes y después (si es la misma, nada) |
| `cancelar` | `Estado`: a «Cancelado», con el motivo |
| `recepcion_fisica` | Por renglón, lo recibido y lo averiado que cambió; y el transporte en corto (placa, chofer, documentos, cuántas fotos, las dos horas). Las direcciones de las fotos no van |
| `cierre_compras` | `Estado_Logistica`: a «Exportado ERP», con «documento → entrada del SIC» de cada uno |

**4. La pantalla del conteo avisa si el guardado falla:** reintenta sola a los 2, 5 y 10 segundos (el renglón, en ámbar:
«Guardando otra vez…»); si no puede, queda en rojo: «Sin guardar · tocar para reintentar», con el porqué. Si el conteo
está cerrado no insiste. **Con un renglón sin guardar no se deja finalizar.** Un renglón nunca tiene dos guardados en
camino: si cambia otra vez mientras tanto, al volver sale el último valor.

**Lo que cambia de lo de antes, además de lo pedido (para que la dirección lo sepa):**

- El motivo del ajuste y la referencia del SIC se guardan como texto: lo que escribe una persona no se ejecuta en la hoja.
- Al imprimir, la foto de las existencias se escribe por tramos de renglones seguidos (las mismas celdas y valores): el
  candado dura poco aunque el conteo traiga miles de renglones.
- Si el candado está ocupado al guardar una recepción física, las fotos ya subieron a Drive y quedan sueltas (al
  reintentar suben otra vez). Es raro; se anota.

**Lo que no entra (no estaba en las nueve acciones):** crear un conteo, agregar un producto a un conteo y exigir que el
conteo sea de un almacén de la persona. Con `WMS_Auditoria` ya se podrá medir esto último.

**Pruebas:** 418 de Node (20 del bloque E: `pruebas_wms/bloque_e.test.js`, que también corre el texto de consola de la
hoja de prueba contra el servidor de aquí), 95 del recorrido de la página (9 del autoguardado que falla) y 131 del Centro
de mando. **La página pesa 1,015,877 bytes:** el aviso del autoguardado sumó 5.9 KB y quedan 24.5 KB hasta donde la
prueba del peso falla.

### Bloque F — hecho en esta PC el 30/11/2026; sin subir al clon

**No está en el clon.** Sube junto con el bloque E, cuando quien prueba conteste por la versión 136. Su prueba, de 3
minutos: `tanda-2-f-prueba-en-el-clon.md` (pide un usuario de prueba que no vea montos).

- **El Kárdex, a quien no ve montos, llega sin el % de margen de cada venta y sin su alerta** (margen de más, venta bajo
  el costo, margen normal). Lo quita el servidor (`_kardexSinMargen_`, que llama `_stripMoney_`: por ahí pasa todo reporte
  de quien no ve montos) y lo dice en la respuesta (`sinMargen`). La auditoría de los traslados no es un monto: se queda.
- **La pantalla:** sin esos datos no pinta la etiqueta del porcentaje ni el renglón en rojo o naranja, y el Excel del
  Kárdex sale sin las columnas `Audit_Ventas` y `Margen%`. El PDF por correo se arma con lo que tiene la pantalla.
- **La otra mitad del bloque F** («la prueba que recorre todas las públicas») ya estaba: `pruebas_wms/publicas.test.js`
  (30/11).
- **Pruebas:** 424 de Node (4 del bloque F: `pruebas_wms/bloque_f.test.js`), 95 del recorrido y 131 del Centro de mando.

**Para que la dirección decida (no lo toqué):** el reporte «Auditoría de Facturación (Margen)» también trae dos columnas
de margen (`15_MARGEN_BRUTO%` y `16_MARGEN_VS_MIN%`) que hoy le llegan a quien no ve montos: `_stripMoney_` le quita el
precio y el costo, y esas dos no. La decisión del 26/11 nombra el Kárdex. ¿Esas también?

## Decidido por la dirección (30/11/2026, por la tarde)

Respuestas al informe de las 3:20 p. m. (`prompt-informe-2026-11-30-tarde.md`). **El orden que sale de aquí:** que la
versión 136 cargue en el clon → E y F juntos → el Monitor se carga al abrirlo (y se quita el parche que aligera) → M2,
que ya nace cargándose al abrirlo.

| # | La decisión | Cómo queda |
|---|---|---|
| 1 | **Peso: el Monitor se carga al abrirlo.** Regla desde hoy: M2, M3 y M4 también se cargan al abrirlos, no en la página principal. La función que entrega cada módulo pide sesión y solo sirve los archivos de una lista fija. Antes, que la 136 cargue en el clon | **Sin empezar.** Espera la respuesta por la 136. Va después de subir E y F |
| 2 | **Lo que aligera la página al servirla: aceptado como parche.** Se quita cuando el Monitor cargue al abrirlo. Mientras dure: medir cuánto suma al abrir, y confirmar que en el marcado no hay `<pre>`, `<textarea>` ni texto donde los espacios cuenten | **Confirmado y medido** (abajo). El dato de dentro del clon lo trae la consola de la prueba de E |
| 3 | **Todo lo que sale del costo o del precio es monto** (margen, % contra el mínimo, utilidad). Revisar todos los reportes y decir qué columnas hay | **Hecho** (abajo): tres reportes más, además del Kárdex. Cinco cosas quedan para que la dirección decida |
| 4 | **Bloque E, aceptado con dos cambios.** (a) Las existencias que se guardan al imprimir se leen una sola vez, se escriben por partes y se marcan completas al final; a medias, el conteo no se puede contar ni finalizar hasta reimprimirlo. (b) Agregar un producto a un conteo es la décima acción auditada | **Hechos** (commit `92d6649`; abajo) |
| 5 | **E y F: una sola versión, un solo mensaje con las dos pruebas** | Así suben |
| 6 | **La vuelta de las 6:10 p. m. revalora todo lo abierto.** Un evento solo cuando el valor cambia. Un caso que ya tiene firma no cambia de valor (con M2, el monto decide quién firma) | **Hecho** (commit `70d5162`; abajo). Corre desde la vuelta de hoy, si esa vuelta corre: el viernes 27/11 no corrió (abajo) |
| 7 | **Los bancos corren antes de cada subida** | **Hecho:** `node pruebas_wms/antes_de_subir.js`, una sola orden (abajo) |

**Anotado para después:**

- **Tanda 3:** que un texto no se vuelva fórmula aplica a todo lo que se escribe en el WMS, no solo al conteo. (Hoy lo
  cumplen: las cantidades del conteo, el motivo del ajuste, la referencia del SIC, lo recibido y lo averiado de la
  recepción, la descripción de un producto agregado y todo lo que entra a `WMS_Auditoria`.)
- **El día del original:** decidir qué cuentas quedan como editoras de `WMS_Auditoria`. Google no deja quitar ni a la
  cuenta dueña del libro ni a la cuenta con la que corre el WMS.

### 2 · El parche que aligera la página

- **Lo que no hay en el marcado de la página** (los 30 archivos; lo que está fuera de los guiones y los estilos): ningún
  `<pre>`, ningún `<textarea>`, ningún `white-space: pre`, ningún `contenteditable` y ningún valor de atributo que ocupe
  más de un renglón. Si algún día hubiera un `<pre>` o un `<textarea>`, salen byte por byte. `pagina.test.js` falla si
  aparece cualquiera de lo demás.
- **Cuánto suma:** aligerar la página entera lleva **7.8 ms** en esta PC (armarla sin aligerar, 8.0 ms). Dentro del clon
  lo mide el servidor en cada carga y la página trae el dato (`WMS_ALIGERAR_MS`): sale en la consola de la prueba de E.
- **Se quita** cuando el Monitor se cargue al abrirlo (punto 1): la página bajará a la mitad sin él.

### 3 · Lo que sale del costo o del precio — la revisión de los reportes

Revisé los 32 reportes que pasan por la puerta común (`getReporteSeguro`), con un rastreo desde cada costo, precio o
valor en RD$ de la consulta hasta las columnas que el reporte entrega, y después a mano.

**Columnas que le llegaban a quien no ve montos, ya quitadas** (commits `23b3451` y `2121e40`):

| Reporte | Qué le llegaba | Por qué es monto |
|---|---|---|
| Kárdex | El % de margen de cada venta y su alerta | Precio contra costo |
| Auditoría de Facturación | `08_VENTA_NETA`, `15_MARGEN_BRUTO%`, `16_MARGEN_VS_MIN%`, `17_ESTADO`; las tarjetas «Bajo Costo (crítico)», «Bajo Mínimo», «Sin Precio Lista» y «Documentos Afectados»; la lista de documentos afectados | La venta en RD$, los dos márgenes, y el estado, que sale de comparar el precio con el costo y con el mínimo |
| Exposición por clase | `06_PCT_FUGA`, las columnas de cada mes (`10_ENE`, `11_FEB`…) y la tarjeta «Top Clase» | El % es la fuga neta entre la bruta, las dos en RD$; cada mes trae RD$ netos; la clase «top» lo es por su monto |
| Devoluciones retrofechadas | `7_NETO_DOC` | El neto en RD$ de cada devolución |

Los otros 28 no traen nada así: lo que tienen de dinero ya lleva un nombre que el filtro reconoce (los más nuevos, con
«RD$» en el nombre de la columna).

**Cómo queda hecho:** cada reporte declara lo que es monto aunque su nombre no lo diga, y el filtro de siempre lo quita.
Una prueba corre cada uno de esos reportes de verdad: a quien ve montos le llega todo y a quien no, nada de eso.

**Para que la dirección decida (no lo toqué):**

| Dónde | Qué | Por qué no lo toqué |
|---|---|---|
| Expediente de producto, «ventas» | El estado de cada línea (BAJO COSTO, BAJO MÍNIMO, SIN COBRO). La lista solo trae las líneas vendidas bajo costo o bajo mínimo: su sola presencia lo dice | El Expediente usa esa lista en sus pruebas y en su lectura. Hay que mirar qué se rompe antes de quitarla |
| El reporte de diferencias de un conteo (al finalizar) | `costoUnitario` e `impactoFinanciero` de cada renglón, a cualquiera que tenga sesión | Es la pantalla del conteo, la que más se usa. Quitarlo cambia lo que ve el almacén al finalizar |
| Monitor, «Calidad» (fugas) | El dinero de cada producto y de cada mes, a cualquiera que tenga sesión. La pantalla lo esconde; el servidor lo manda | No pasa por la puerta de los reportes: tiene la suya |
| Rotación | `6_ABC`: la letra sale del valor vendido | Es una letra, no un monto |
| Auditoría de documentos | `01_NIVEL` (CRÍTICO desde RD$ 10,000…) | Así lo decidió la dirección: el nivel dice la gravedad sin decir el monto |

### 4 · Los dos cambios del bloque E

**a. La foto de las existencias al imprimir** (`capturarSnapshotSiNoExiste_`):

- **Se lee una sola vez:** una consulta al SIC por impresión, antes de escribir nada.
- **Se escribe por partes:** tramos de renglones seguidos, de 500 en 500. Cada parte queda asentada antes de la otra.
- **Se marca completa al final:** el conteo pasa a «Conteo Iniciado» en el mismo candado que quita la marca.
- **Mientras tanto lleva la marca «foto a medias»** (una propiedad del proyecto, con la hora). Con ella **no se puede
  contar ni finalizar**: guardar un renglón contesta «La hoja de este conteo quedó a medias al imprimir. Vuelve a
  imprimirla para poder contar.»
- **Al reimprimir, la foto se toma entera otra vez:** todo el conteo sale de una sola lectura, no de dos momentos.
- Si otra pantalla la está imprimiendo en ese momento, se espera. Cancelar el conteo quita la marca.
- **De paso, algo que estaba mal:** si el SIC no contestaba, la foto se guardaba en ceros en todos los renglones y el
  conteo quedaba «iniciado». Ahora no se imprime nada y lo dice.

**b. Agregar un producto a un conteo, décima acción auditada** (`agregar_producto`): el renglón nuevo y su fila de
auditoría van dentro del candado, y ahí dentro se mira si el producto ya está (dos personas a la vez no lo duplican). A
un conteo que no existe ya no se le agrega nada.

### 6 · La vuelta de las 6:10 p. m. revalora todo lo abierto

- `reglas.py --revalorar`, que `ciclo.py` pasa solo en la vuelta del cierre. Va entero o no va; si falla, no tumba la
  corrida y lo dice en el registro.
- **Qué toca:** lo abierto que se valora por costo, heredado o no, cuyo monto ya no es su diferencia por el costo de hoy.
- **Un evento solo cuando el valor cambia:** el que está al día ni se toca ni deja evento.
- **Un caso con firma no cambia de valor.** Una firma es un evento «firma» en la historia del caso. Hoy no hay ninguno:
  **M2 lo escribirá ahí** al cargar lo que la gente firme en el WMS. Con firma, tampoco lo cambia la regla que vuelve a
  ver el caso. Si el caso se cierra y vuelve a aparecer, se valora de nuevo.
- **Medido hoy** (solo lectura, 3:36 p. m.): tocaría 8 renglones de 2,725 abiertos (1 no heredado y 7 heredados), RD$
  5,832 menos.
- Lo que no cambia: la regla que vuelve a ver un caso sin firma lo sigue revalorando cada media hora, sin evento, como
  desde el 25/11. Si la dirección quiere también ese evento, se agrega.

**Ojo: la vuelta de las 6:10 p. m. puede no correr, y no avisa.** La revaloración viaja en ella.

- **El viernes 27/11 no corrió.** La PC estuvo apagada o dormida entre las 6 y las 7:51 p. m. (no hay pulso a las 6:25,
  6:55 ni 7:25). Al volver, el Programador de tareas lanzó a la vez el pulso atrasado y el reporte del día (este, a las
  7:51:32 p. m., con resultado 0). El pulso tomó el candado primero (su vuelta empieza a las 7:51:41) y la del cierre,
  al ver otra vuelta corriendo, terminó sin hacer nada: `ciclo.py` contesta «otra vuelta sigue corriendo: esta no
  arranca» con código 0 y no deja renglón en el registro. La vuelta completa solo espera a una corta, no a un pulso.
- **Es la causa probable, no probada:** el Programador no guarda su historial en esta PC, así que no hay un renglón que
  lo diga. Lo que sí hay: la hora de arranque de la tarea, su resultado 0 y que ese día no existe «reporte del día» en
  el registro. Los días 19, 20 y 23/11 la PC también volvió después de las 6:10 y la vuelta del cierre sí corrió, tarde
  (entre las 6:33 y las 6:38 p. m.).
- **También puede pasar con la PC encendida.** Los pulsos cambian de minuto cada vez que la PC vuelve; hoy salen a los
  :07 y :37. El de las 6:07 dura hoy de 84 a 131 segundos y termina antes de las 6:10. Si un día tarda más de tres
  minutos, la del cierre se pierde igual: el 27/11 los pulsos duraron hasta 211 segundos y el 26/11 uno duró 432.
- **Propuesta, sin programar (espera el visto bueno):** que la vuelta del cierre espere hasta 20 minutos a que termine
  el pulso en vez de rendirse, y que deje un renglón en el registro cuando una vuelta no arranca. No cambia textos ni
  destinatarios: evita que el reporte del día y la revaloración se pierdan en silencio.

### 7 · Los bancos, antes de cada subida

`node pruebas_wms/antes_de_subir.js` corre, en orden: las pruebas de Node, el recorrido de la página, el Centro de mando
en local, los tres bancos del dibujo, los tres bancos del cierre que corren módulos del WMS, y los tres bancos en vivo
contra el SIC (solo lectura). Los que tocan la base del cierre o el SIC esperan a que pase la vuelta del cierre. Al
final dice «LISTO PARA SUBIR» o «NO SUBIR» y por qué. Con `--sin-sic` (si el SIC no contesta) lo dice, y la subida va con
esa salvedad escrita.

**Las dos primeras corridas (30/11/2026):** la primera (4:10 p. m.) dijo **NO SUBIR: 2 de 12 no pasan**, y los dos eran de verdad. Uno, un quinto banco roto por un cambio de nombre: `banco_auditoria_documentos.js` buscaba `_stripMoney` por su texto. Otro no era código: el caso real que trae el banco del Expediente había cambiado (el ajuste del recuento del 12/11 ya llegó al SIC). Corregidos los dos, la segunda (4:18 p. m.) dijo **LISTO PARA SUBIR: pasan los 12 pasos** — 433 pruebas de Node, 95 comprobaciones del recorrido, 131 del Centro de mando, 49, 114 y 130 de los bancos del dibujo, los tres bancos del cierre y, en vivo contra el SIC, Packing 47, Expediente 14 y Auditoría de documentos 75. La página pesa 1,016,080 bytes: quedan 24,304 hasta donde la prueba falla. La orden entera tarda unos seis minutos, más lo que espere a la vuelta del cierre.
