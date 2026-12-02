# Fase 0 · Primera tanda: cerrar la puerta del servidor — plan

**Fecha:** 26/11/2026. **Estado:** con visto bueno de la dirección el 26/11/2026 (las tres decisiones: sí). Los cambios
0 a 8 están hechos en el repositorio, un commit por cambio. Cómo quedó, al final de este documento.

El encargo es de la dirección (26/11/2026): quitar del alcance del navegador lo más peligroso, sin cambiar lo que ve ni
hace ningún usuario. Desde ese día la Fase 0 la hago yo, con el dueño del WMS; ya no hay otra persona.

**Nada sube al original hasta que el Centro de Mando esté completo** (decisión de la dirección, 26/11/2026, mediodía).
La tanda 1 se queda en el clon; M1 también. El paquete del original no se arma todavía y las dos fotos del original ya
no corren prisa. (Este plan decía que la tanda 1 era «lo que falta para que M1 suba al original»: ya no es así.)

## Lo que medí

Sobre el clon (versión 126) y sobre el original (lo bajado del editor el 24/11, igual a su versión 140). Solo lectura.

| # | Función | Dónde (original) | Llamadas en el servidor (original · clon) | ¿La nombra el navegador? |
|---|---|---|---|---|
| 1 | `ejecutarConsultaSQL` | `Config.js:46` | 88 en 17 archivos · 93 en 18 | No |
| 2 | `getDbConfig` | `Config.js:18` | 48 en 17 · 51 en 18 | No |
| 3 | `exportarInstantanea` | `Controller_Exportador.js:147` | 1 · 1 | No |
| 4 | `getEmailsPorAlmacen` | `Auth.js:894` | 7 en 3 · 7 en 3 | No |
| 5 | `sincronizarMaestrosDesdeSQL` | `Controller_Maestros.js:443` | 2 (el menú) · 2 | No |
| 6 | `configurarConexionSIC` | `Setup_Conexion.js:47` | 0 (solo un texto de error en `Auth.js`) | No |
| 7 | `enviarHojaConteoManual` | `Controller_Notificaciones.js:78` | 0 | **Sí:** `JS_Ejecucion.html` (el botón «Enviar») |
| 8 | Las `getReporte*` | 35 funciones | 12 llamadas de otras funciones (correos, PDF) | 31 por su nombre, a través de `getReporteSeguro`. **Una directa:** `getReporteKardex` (`JS_Monitor.html:594`) |

- En el clon, `ejecutarConsultaSQL` aparece 94 veces contando comentarios (es el número del encargo); en el original, 89.
- El único lugar que llama funciones por su nombre es `getReporteSeguro` (`globalThis[nombre]`). No hay `eval` ni `doPost`.
- Disparadores que instala el código: `exportarInstantaneaADrive` y dos `triggerReporteSeguimiento*`. Los demás `trigger*`
  se instalan a mano: cuáles hay en el original lo dirán las fotos del dueño del WMS.
- En las pruebas del WMS estos nombres aparecen 15 veces en 5 archivos: poco que ajustar.

## Cinco cosas que encontré y que cambian el encargo

1. **`getReporteSeguro` no exige sesión.** Quita los montos a quien no los puede ver (lo decide el token, en el servidor),
   pero **le entrega el reporte sin montos a cualquiera**, con o sin token. El encargo dice: «si no lo hace, eso entra
   aquí». Entra: sin una sesión viva, no contesta.
   - Efecto para la gente: la sesión dura 6 horas. Hoy, pasada esa hora, los reportes salen sin montos y sin avisar.
     Con el cambio dirán «Tu sesión venció: vuelve a entrar». Es el único cambio que alguien puede notar.
2. **`getReporteKardex` la llama el navegador directo**, sin token (la pantalla Kárdex del Monitor). Es la única.
   - **Propongo** pasarla por `getReporteSeguro`: una línea en `JS_Monitor.html` y una entrada más en la lista. La pantalla
     no cambia (no enseña montos). Así las 34 `getReporte*` quedan privadas.
   - Si no, se queda pública esta tanda y va a la siguiente, con `_sesion_`.
3. **`enviarHojaConteoManual` sí la llama el navegador.** No se renombra en esta tanda: va a la siguiente, con `_sesion_`.
4. **`exportarHoja` es la misma puerta que `exportarInstantanea`:** entrega cualquier hoja `WMS_*` por partes, es pública
   y nadie la llama. No está en la tabla del encargo. **Propongo** volverla privada en el mismo cambio.
   - En ese archivo quedan además `instalarDisparadorExportacion`, `quitarDisparadorExportacion` y `verificarExportador`,
     públicas. No entregan datos; van con las 404 de la tanda siguiente.
5. **`configurarConexionSIC`: la forma que elijo.** Privada (`configurarConexionSIC_`) y una entrada en el menú del Sheet
   («Configurar conexión SIC»), con la guardia de menú. Desde el web app no hay menú: no corre.

## Los cambios, uno por commit

| Orden | Cambio | Qué queda |
|---|---|---|
| 0 | `Guardias.js` (archivo nuevo) | `_esDisparoReal_(e, funcion)`: las dos vías que ya usa `mandoCargarPublicacion` (la lista de disparadores y, donde no se puede listar, el sobre). `_esMenuDelLibro_()`: solo corre desde el menú del Sheet |
| 1 | `ejecutarConsultaSQL` → `ejecutarConsultaSQL_` | Todas sus llamadas, en el mismo commit |
| 2 | `getDbConfig` → `getDbConfig_` | Igual |
| 3 | `exportarInstantanea` → `exportarInstantanea_`; `exportarInstantaneaADrive(e)` con la guardia de disparador | `exportarHoja` → privada, si se aprueba |
| 4 | `getEmailsPorAlmacen` → `getEmailsPorAlmacen_` | — |
| 5 | `sincronizarMaestrosDesdeSQL` → privada; `wrapperSincronizacionSQL` con la guardia de menú | El menú sigue igual |
| 6 | `configurarConexionSIC` → privada; entrada de menú con guardia | En el original, `Setup_Conexion.js` trae los valores: se cambia solo el nombre de la función |
| 7 | Las `getReporte*` → privadas; `_REPORTES_PERMITIDOS` y `getReporteSeguro` en el mismo commit | El navegador sigue mandando los mismos nombres; el servidor busca `nombre_`. `getReporteSeguro` exige sesión. El Kárdex por `getReporteSeguro`, si se aprueba |
| 8 | La prueba del disparador con `_` final, en el clon | Solo para saberlo: en esta tanda ninguna función de disparador se renombra |

**Cómo renombro, para no equivocarme a mano:** un guion (`aplicar_tanda1.py <carpeta>`) que hace cada cambio por nombre
completo, en `.js` y `.html`, y dice cuántas veces cambió. El mismo guion arma después el paquete del original sobre un
`clasp pull` fresco. Antes de cada renombre busca el nombre en todo el proyecto: llamadas, textos, listas por nombre,
`.html` y el `runGS` de `View_Manual.html`.

## Cómo sé que no rompí nada

- **Pruebas del WMS** (311 hoy) y una nueva por cambio: la función vieja ya no existe para el navegador; la privada
  existe; `getReporteSeguro` no contesta sin sesión y quita montos a quien no los ve; la guardia de disparador y la de menú.
- **Una revisión de sobras:** que no quede ninguna mención del nombre viejo en `.js` ni en `.html`.
- **Bancos del cierre**, entre dos vueltas.
- **Dentro del clon.** Yo no puedo abrirlo (solo abre con la cuenta de su dueño). Lo hace quien entra como Admin:
  1. Un texto para pegar en la consola del navegador, sin sesión: prueba las funciones de la tabla y tres `getReporte*`,
     y dice cuáles contestan. Me pega el resultado.
  2. El recorrido de pantallas por rol. Le dejo la tabla para llenar: Dashboard, Recepción, Conteo cíclico, Mis tareas,
     ejecución de un conteo, Logística (Almacén y Compras), Monitor y Centro de Reportes (los 31), Expediente, Control de
     ajuste, Usuarios y roles, Manual y Centro de mando.
  3. Los disparadores: una corrida de cada uno después del cambio (correo de la mañana y de la tarde, vencimiento, copia a
     Drive y el cargador del Centro de mando). La copia a Drive y el cargador los veo yo desde la laptop.
- **El cierre recibe la copia sin rechazo:** lo compruebo yo con la copia de esa noche.

## El paquete para el original

**En pausa desde el 26/11/2026 (mediodía):** no se arma hasta que el Centro de Mando esté completo y la dirección lo
ordene. Lo de abajo es cómo se armará ese día.

- Sobre un `clasp pull` fresco de la versión 140, el mismo guion. Ni M1 ni el módulo de turnos.
- La lista de archivos que cambian y una comparación archivo por archivo contra lo bajado.
- Los pasos para volver atrás, en una pantalla, antes de subir.
- Sube solo con «súbelo al original». Publica el dueño del WMS.

## Lo que necesito

1. **Visto bueno a este plan.**
2. **Tres decisiones:** el Kárdex por `getReporteSeguro` (punto 2), `exportarHoja` privada (punto 4) y el mensaje de
   sesión vencida (punto 1).
3. **Las dos fotos del original** (las toma el dueño del WMS): Activadores y «Gestionar implementaciones».
4. **Un rato de alguien como Admin en el clon,** para la consola y el recorrido.

## Cómo quedó (26/11/2026)

**El visto bueno** llegó el 26/11 con cinco puntos: el Kárdex por `getReporteSeguro`, sí; `exportarHoja` privada, sí; el
mensaje «Tu sesión venció. Vuelve a entrar.», sí; el guion busca por nombre completo y se detiene si una cuenta no da lo
medido; y la sesión que se renueva con cada uso queda anotada para la tanda 2 (`tanda-2-notas.md`).

**Nadie de fuera llama a estas funciones.** Antes de renombrar revisé el cierre, el servicio de recepción, `src/`,
`apps_script/` y los flujos de n8n: ninguno nombra una función del WMS. El WMS no tiene API de ejecución y su única
entrada es `doGet`, que solo sirve la página.

| Cambio | Commit | Qué hizo |
|---|---|---|
| El guion | `8e3b359` | `aplicar_tanda1.py`: por nombre completo; se detiene si una cuenta no da lo medido |
| 0 | `878b282` | `Guardias.js`: `_esDisparoReal_` y `_esMenuDelLibro_` |
| 1 | `7aaaebd` | `ejecutarConsultaSQL_` |
| 2 | `1eebe28` | `getDbConfig_` |
| 3 | `9c54e2a` | `exportarInstantanea_` y `exportarHoja_`; `exportarInstantaneaADrive` con la guardia de disparador |
| 4 | `3706e78` | `getEmailsPorAlmacen_` |
| 5 | `78f94ba` | `sincronizarMaestrosDesdeSQL_`; su entrada del menú, con guardia |
| 6 | `e744d40` | `configurarConexionSIC_`; se corre desde el menú del libro («Configurar conexión SIC») |
| 7 | `82946cf` | Las 34 `getReporte*_`; `getReporteSeguro` pide sesión; el Kárdex entra por la puerta |
| 8 | `7653923` | La prueba del disparador con «_» final: `Prueba_Disparo.js`, temporal y solo en el clon |
| La hoja de prueba | `3c4bf2f` | `tanda-1-prueba-en-el-clon.md`: la consola, el recorrido y lo que queda por mirar |

- **Pruebas del WMS:** 332, todas pasan (eran 311). Sobras del nombre viejo: ninguna.
- **El guion, ensayado sobre una copia del original** (la versión 140 bajada el 24/11): los ocho cambios aplican y no
  quedan sobras. El paquete de verdad se arma sobre una bajada fresca, el día que la dirección lo ordene.
- **Las pruebas corren también sobre ese ensayo** (`WMS_DIR=<carpeta> node --test`): pasan las 14 de la Fase 0 (con el
  texto de la consola) y las de acceso, usuarios, tablero, manual y auditoría de documentos. Las únicas que no pasan son
  las de lo que el original todavía no tiene: el Centro de mando, el nivel y el módulo de turnos.
- **Los archivos que cambian en el original, según el ensayo: 24.** Uno nuevo (`Guardias.js`, 37 renglones) y 23 que
  cambian. La lista definitiva sale de la bajada fresca del día de la subida.

  | Archivo | Renglones que cambian |
  |---|---|
  | `Controller_Reportes.js` | 102 |
  | `Controller_Expediente.js`, `WMS_Setup.js` | 25 cada uno |
  | `Controller_Automation.js` | 13 |
  | `Controller_Monitor.js` | 12 |
  | `Controller_Inventario.js`, `Controller_Recepcion.js` | 9 cada uno |
  | `Controller_Dashboard.js` | 8 |
  | `Controller_Exportador.js`, `Controller_Maestros.js`, `Controller_Saldos.js` | 7 cada uno |
  | `Controller_AuditoriaRecepciones.js`, `Controller_Sobreventa.js` | 6 cada uno |
  | `Config.js`, `Controller_ConteosCierre.js` | 5 cada uno |
  | `Auth.js`, `Controller_Cartera.js`, `Controller_Notificaciones.js` | 4 cada uno |
  | `Controller_AuditoriaDocumentos.js`, `Controller_Traslados.js` | 3 cada uno |
  | `Setup_Conexion.js` | 2 (solo el nombre de la función; sus valores no se tocan) |
  | `Controller_Logistica.js`, `JS_Monitor.html` | 1 cada uno |

  Ninguna página cambia, salvo un renglón de `JS_Monitor.html` (el Kárdex entra por la puerta de los reportes).
- **Cómo volver atrás en el original:** `tanda-1-volver-atras.md` (borrador; se confirma con las dos fotos).
- **La prueba dentro del clon** va anotada en `tanda-1-resultados.md`. Al 26/11: la consola sin sesión, 31 de 31; las 13
  pantallas y los 31 reportes abren como Admin; y la prueba del disparador contestó que **sí**: un disparador creado
  por código puede llamar a una función privada.
- **La prueba del disparador (cambio 8)** contesta si un disparador creado por código puede llamar a una función
  privada. Falta la otra mitad, que es la que le importa al original (allí los disparadores se crean a mano en el
  editor, porque no trae el permiso para crearlos por código): si el editor ofrece una función terminada en «_» al
  agregar un activador. Se mira en el clon, en la parte 3 de la hoja de prueba.
- **En el clon desde el 26/11/2026 a las 12:01 p. m.:** implementación V40, versión 127. Antes de subir, el clon tenía
  exactamente lo de la versión 126; después, el editor y la versión 127 quedaron iguales a la carpeta local (84 archivos).
  Volver atrás en el clon: apuntar la V40 a la versión 126.
- **La prueba temporal del disparador se retiró el mismo día** (commit `272914f`; clon en la versión 128 desde las
  12:58 p. m.). La versión 128 es la tanda 1 sin la prueba.
- **Lo que falta:** la prueba dentro del clon (las tres partes; la hace esta semana quien entra al clon como Admin), una
  corrida de cada disparador y la copia de la noche.
- **Lo que ya no falta por ahora:** el paquete del original y las dos fotos. Esperan a que el Centro de Mando esté
  completo.
- **Después de la prueba en el clon:** el plan de la tanda 2 (`tanda-2-notas.md`). Plan primero, sin programar.
