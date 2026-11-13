# Etapa 5 · Cómo probar lo que se hizo (03/11/2026)

La etapa 5 está en la rama `etapa-5` (último commit fc4596d) y en el clon V40 @99. La prueba va en cuatro niveles, del más seguro al más real: las pruebas automáticas, las pantallas con datos de mentira, un camión de prueba con el bot real, y lo que va fuera del bot (el WMS y los datos). Cada paso dice qué tienes que ver.

Antes de empezar, dos cosas:

- **Tu Telegram es el único vinculado** (Raúl Patrón, usuario 2) y en desarrollo tienes todos los roles y funciones (`TURNOS_DEV_TODAS_FUNCIONES=2`). En tu chat llega la suma de lo que reciben el almacén, la oficina y la auditoría. Para ver lo de un solo rol usa la mini app en esta PC con `?como=` (pasos 3 y 4.9) o lee el día simulado (paso 2).
- **Los correos no salen a nadie**: en desarrollo se escriben como HTML en `turnos\datos\salida\`, con sus adjuntos en una carpeta `…_adjuntos` al lado. Nada de esto toca el ERP ni el WMS original.

---

## 0. Arrancar (5 minutos)

Hoy la PC está en 192.168.7.150, la misma dirección de los QR impresos: no hay que regenerar nada. Si cambia, el servicio lo avisa al arrancar con los comandos (los de la guía del corte 3, §1.5).

Dos pestañas de terminal en la carpeta del proyecto, un comando en cada una (hoy ya los dejé corriendo):

```bash
turnos\.venv\Scripts\python turnos\correr.py
```

```bash
turnos\.venv\Scripts\python turnos\puente.py
```

En la del servicio tienes que ver «Bot de Telegram: escuchando por getUpdates» y «Serving on http://0.0.0.0:8080», sin el aviso de la IP. El aviso de los feriados de 2027 es normal (está pendiente). El puente puede tardar 40 segundos en su primera vuelta.

**Uno de cada uno, nunca dos.** Windows deja que dos servicios abran el mismo puerto sin quejarse, y los dos mandan cada aviso: el 03/11 en Telegram llegó todo repetido. Desde ese día el servicio, el puente y el escenario del paso 3 toman un candado al arrancar. Si ya corre otro sobre la misma base, el segundo no arranca y dice cuál corre:

> Ya corre otro servicio de turnos sobre la base Recepcion (PID 12092, desde las 09:44 del 03/11). Dos a la vez mandan cada aviso dos veces por Telegram. Use el que ya corre, o ciérrelo con Ctrl-C en su pestaña y arranque este otra vez.

Si ves ese mensaje, no hay nada roto: ya lo tenías corriendo. El candado lo suelta Windows cuando el programa termina, también si cierras la pestaña con la ×. Para ver qué hay corriendo:

```bash
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Select-Object ProcessId, CreationDate, CommandLine
```

Cada programa sale dos veces (el lanzador del entorno virtual y su hijo, con la misma hora).

Al arrancar en horario el servicio te puede mandar avisos reales que tenía pendientes: «Hoy en el 101» después de las 9:45, un «¿Ya salió el camión?» de una recepción vieja, o «Turnos en espera al cierre» después de las 17:00. Es lo esperado.

El celular tiene que estar en el Wi-Fi DPE-OPT: los botones del bot abren `http://192.168.7.150:8080/...`.

## 1. Las pruebas automáticas (sin mirar, unos minutos)

Desde la carpeta del proyecto:

```bash
& "C:\Program Files\Git\bin\bash.exe" turnos/regresion.sh
```

Corre los 28 bancos uno tras otro, las pruebas del WMS y `banco_render`. Tienes que ver una línea «ok» por banco y al final «REGRESIÓN: todo en verde». Nada sale de la PC: los bancos usan un Telegram falso, un SIC de mentira y la base de pruebas. Si un banco sale «FALLO», el detalle queda en `turnos\datos\regresion.log`; mándame su nombre.

## 2. Leer lo entregado (10 minutos)

- [catalogo-mensajes.md](catalogo-mensajes.md): cada mensaje con sus dos líneas, a quién va, si suena, recordatorio, escalamiento y botones. Es lo que va a leer la gente: revisa los textos.
- [jornada-simulada.md](jornada-simulada.md): un día del 101 con nueve personas y cuántos mensajes recibe cada una. Los encargados reciben 12 avisos distintos y la meta era 8; recortar más es decisión tuya.
- [capturas/](capturas/): 28 imágenes, 14 pantallas por rol en claro y en oscuro.

## 3. Todas las pantallas por rol, con datos de mentira (15 minutos)

Un día inventado del 101 (siete camiones de PLASTIFAR, cada uno en un paso distinto). No manda nada a Telegram ni toca la base de desarrollo. En una tercera terminal:

```bash
turnos\.venv\Scripts\python turnos\escenario_capturas.py --puerto 8098
```

Imprime la lista de pantallas con su dirección. En el navegador de esta PC abre primero la sesión de la persona y después las pantallas de la lista:

| Persona | Sesión | Qué revisar |
|---|---|---|
| Pedro, encargado | `http://127.0.0.1:8098/app/dev` | Inicio con máximo 3 tareas, «Del equipo · N sin tomar» y «Camiones hoy» en una línea cada uno. La ficha con sus pasos. La llegada a ciegas, sin lo esperado. «Confirmar la llegada» que contó Ana, con esperado contra recibido. Diferencias solo de consulta. Ningún RD$ en ninguna pantalla. |
| Ana, del equipo | `http://127.0.0.1:8098/app/dev?como=8` | No ve «por confirmar». En la llegada su botón dice «Terminé de contar», no «Confirmar recibido». |
| Carla, Compras | `http://127.0.0.1:8098/app/dev?como=20` | El inicio de oficina, «Camiones de hoy» por etapa. La ficha de oficina con la línea de tiempo, la REC con «Copiar» y el RD$ a precio de la OC. |
| Rosa, auditora | `http://127.0.0.1:8098/app/dev?como=40` | El expediente: línea de tiempo, banderas, evidencia plegada, avisos con su tiempo de respuesta. |

Agrega `?tema=oscuro` a cualquier dirección para ver el tema oscuro. Ctrl-C en esa terminal para pararlo.

## 4. Un camión de prueba con el bot real (40 minutos)

Lo que hagas aquí queda en la base de desarrollo y en el clon; no toca el ERP ni producción. Usa un proveedor con OC abierta en el 101 (la página del chofer solo ofrece esos) y una factura inventada que lleve algún número, por ejemplo `PRUEBA-0311`.

**4.1 La puerta, como chofer.** En la PC abre `turnos\qr\imprimir.html` y escanea con el celular el QR del 101. Llena la empresa, el chofer, la placa, la factura y la foto de la factura; marca la OC si la ofrece.
Tienes que ver en Telegram «Atender a ‹proveedor›» con el turno, la hora y la OC (suena si el muelle está libre y no hay nadie delante), y «‹proveedor› llegó al 101» de la oficina. En `turnos\datos\salida\` aparece el correo «llegó» con la foto de la factura adjunta.

**4.2 Atender.** Toca «Atender». La pantalla del turno va en tres pasos: el proveedor, los productos de la factura (marca los que trae) y «Lo que llegó sin OC». En el tercero busca un producto cualquiera y agrégalo: es el no esperado de la prueba. Toca «Crear la recepción».
Tienes que ver que el mensaje «Atender…» queda en una línea gris con ✓, y que llega «No esperado de ‹proveedor›» con «Autorizar · Rechazar». No lo toques todavía.

**4.3 El estante.** La ficha pregunta quién cuenta: «Contar yo», o «Avisar al equipo» (te llega «Contar el estante de …» con «Tomar», porque en desarrollo también eres del equipo). Cuenta uno a uno con «Guardar y siguiente». Para probar las diferencias, en un producto pon una cantidad muy distinta de la real, por ejemplo 0. Toca «Finalizar conteo».
Tienes que ver «· contando el estante» de la oficina. Si la diferencia pasa de RD$ 200 nace un recuento: llega «Recontar 1 producto de …» (en el 101 de desarrollo puedes recontar tú mismo). Recuenta con la misma cantidad equivocada: la diferencia queda persistente y llega «(auditoría) Decidir la diferencia de …». Se decide en el WMS, en el paso 6. El recuento no frena la llegada.

**4.4 La llegada.** Llega «Contar lo que baja de …» con «Contar la llegada». Cuenta a ciegas: la pantalla no muestra lo esperado. Pon menos de lo facturado en un producto para que la entrega salga incompleta. «¿Algo dañado?» pide foto. Toca «Confirmar recibido»: el servicio clasifica la entrega y, como es incompleta, pide la foto del conduce firmado.
Tienes que ver «· recibiendo del camión» y «· recepción finalizada» con «incompleta» de la oficina, y el correo «finalizada» en `turnos\datos\salida\` con las fotos, el conduce y el RD$ de lo que faltó a precio de la OC.

**4.5 El no esperado.** Vuelve a «No esperado de …» y toca «Rechazar». No pide nota.
Tienes que ver «Conduce de devolución · ‹proveedor›» con el PDF adjunto, que va a los encargados y a Compras. Ábrelo: es el conduce para imprimir y firmar. La ficha de la recepción también lo trae. Si rechazas antes de contar la llegada, el PDF sale al confirmar.

**4.6 La salida.** A los 30 minutos de recibida llega «¿Ya salió el camión de …?» con «Salió». Tócalo, o usa «Camión salió» en la ficha. El mensaje queda en línea gris.

**4.7 La oficina, en la PC.** Abre `http://127.0.0.1:8080/app/dev` (tu sesión) y después `http://127.0.0.1:8080/app/?vista=oficina`. En «Camiones de hoy» abre tu camión: la línea de tiempo por etapa, la REC con «Copiar», lo que faltó en unidades y RD$, y el conduce.

**4.8 El expediente.** Copia el número de la REC desde la ficha de oficina y abre `http://127.0.0.1:8080/app/expediente/‹REC›`. Tienes que ver todo lo que pasó con quién, cuándo y desde dónde; las banderas (incompleta, no esperado rechazado, diferencias con su RD$); la evidencia plegada; y cuánto tardaste en responder cada aviso.
El enlace de un solo uso, el que pedirá el bot de auditoría: en PowerShell, desde la carpeta del proyecto, con tu número de REC en lugar del de ejemplo. La clave se lee del `.env` y no se muestra.

```bash
$k = ((Select-String -Path turnos\.env -Pattern '^TURNOS_API_CLAVE=').Line -split '=', 2)[1]; Invoke-RestMethod -Method Post http://127.0.0.1:8080/api/v1/expediente/enlace -Headers @{ 'X-Turnos-Clave' = $k } -ContentType 'application/json' -Body '{"rec_id": "REC-20261103-0000-001"}'
```

Abre la `url` que devuelve en el celular: entra sin sesión. Ábrela otra vez: «Enlace vencido».

**4.9 Lo mismo, visto por otra persona.** En la PC, `http://127.0.0.1:8080/app/dev?como=7` es Pedro, encargado: ni un RD$ en ninguna pantalla. `http://127.0.0.1:8080/app/dev?como=A6` es Casandra, de Compras: el inicio de oficina. Vuelve a ti con `http://127.0.0.1:8080/app/dev`.

**4.10 Opcional: la llegada en dos pasos.** «Confirmar la llegada» solo sale cuando cuenta alguien del 101 que no es encargado, y hoy los dos del 101 lo son. En `http://127.0.0.1:8080/app/vinculos` quítale a Pedro la función `encargado` (la ×). Con un segundo camión, cuenta la llegada como Pedro (`?como=7`): su botón dice «Terminé de contar». Te llega «Confirmar la llegada de … · la contó Pedro» y confirmas tú. Después devuélvele la función:

```bash
turnos\.venv\Scripts\python turnos\preparar_funciones.py
```

**4.11 Opcional: el borrado de los demás.** Con un solo Telegram vinculado solo ves tu línea gris. Para ver que a los demás se les borra el mensaje, vincula un segundo Telegram: en Vínculos, «Generar código» junto a Santa o Pedro, y desde ese Telegram se le manda el código a `@‹bot de recepción›`. Esa persona va a recibir los avisos de prueba.

## 5. Lo que sale solo, a su hora (solo mirar)

| Cuándo | Mensaje | Qué hacer |
|---|---|---|
| 9:45, días hábiles | «Hoy en el 101» sin sonido: camiones esperados, recuentos y diferencias | Nada |
| 17:00, cierre del 101 | «Turnos en espera al cierre», si quedó alguien en la cola | «Cancelar turnos» o «Ver»; la oficina recibe «turno cancelado al cierre» |
| 18:30 | El resumen diario: en Telegram con «(auditoría)» y por correo en `turnos\datos\salida\resumen_‹fecha›.html` | Nada |
| 2 días hábiles después de recibida | «(auditoría) Registrar la entrada en el SIC de …», si nadie la registró con la REC en Referencia | Nada en la prueba |

## 6. El WMS (clon V40 @99): quién decide las diferencias

Con el puente corriendo, abre el clon con tu usuario ADMIN → Recepción → pestaña Diferencias. La diferencia del paso 4.3 aparece con los botones para decidir, porque eres ADMIN. Decide, por ejemplo con una investigación. Tienes que ver que el aviso «Decidir la diferencia» queda en línea gris en Telegram y que la ficha de la recepción muestra la salida.
Con un usuario que no sea ADMIN ni tenga la función `auditor`, la misma pantalla dice «La diferencia la decide el auditor (o un ADMIN). Usted solo la consulta.» y no trae botones. Las funciones le llegan al WMS en la vuelta siguiente del puente.

## 7. Los datos: `/salud`, el respaldo a Drive y Excel

**7.1 `/salud`.** En PowerShell, desde la carpeta del proyecto:

```bash
$k = ((Select-String -Path turnos\.env -Pattern '^TURNOS_API_CLAVE=').Line -split '=', 2)[1]; Invoke-RestMethod http://127.0.0.1:8080/api/v1/salud -Headers @{ 'X-Turnos-Clave' = $k } | ConvertTo-Json -Depth 6
```

Tienes que ver `ok`, la lista de `alertas` (vacía si todo va bien) y un bloque por cosa: base, respaldo, respaldo_copia, copias_wms, telegram, avisos_bot, sic y version.

**7.2 El respaldo y su copia en Drive.** El servicio respalda solo si el último tiene más de 23 horas. Para probarlo a mano:

```bash
turnos\.venv\Scripts\python turnos\respaldo.py
```

Tienes que ver el `.bak` nuevo en `C:\ProgramData\Recepcion\respaldos` y su copia en `G:\Mi unidad\Recepcion\respaldos` (la carpeta se crea sola la primera vez; Drive tiene que estar abierto). En `/salud`, el bloque `respaldo_copia` trae la hora.

**7.3 El modo mixto y Excel.** Este paso pide administrador, por eso quedó para ti.

1. Para el servicio con Ctrl-C en su pestaña: el script reinicia SQL Server.
2. Abre PowerShell como administrador (clic derecho → Ejecutar como administrador), ve a la carpeta del proyecto y corre:

   ```bash
   powershell -ExecutionPolicy Bypass -File turnos\modo_mixto.ps1
   ```

   Tiene que decir «LoginMode: 1 -> 2» y que reinició el servicio de SQL. Para volver atrás, el mismo comando con `-Revertir`.
3. Arranca otra vez el servicio (paso 0). El login `aud_lector` ya existe; no hace falta crear nada.
4. Comprueba el login. En la sección 3 tiene que decir «aud_lector entra y lee aud.salud»:

   ```bash
   turnos\.venv\Scripts\python turnos\banco_aud.py
   ```

5. En Excel: Datos → Obtener datos → De una base de datos → Desde una base de datos de SQL Server. Servidor `localhost\SQLEXPRESS`, base `Recepcion`. En las credenciales elige «Base de datos», usuario `aud_lector` y la clave de `TURNOS_AUD_CLAVE` en `turnos\.env` (ábrelo con el Bloc de notas y no la compartas). Si Excel avisa que no puede cifrar la conexión, acepta conectar sin cifrado: es local. Tienes que ver solo las 20 vistas del esquema `aud`. En `aud.recepciones` está tu camión de prueba; las columnas se explican en [diccionario-aud.md](diccionario-aud.md).

## 8. Si algo no sale como dice

Mira la pestaña del servicio (ahí salen los errores), `turnos\datos\regresion.log` si fue en el paso 1, y las `alertas` de `/salud`. Dime el paso y lo que viste.
