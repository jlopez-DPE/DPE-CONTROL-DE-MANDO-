# Corte 3 · Lo que queda en tus manos (28/10/2026)

El código del corte 3 está completo en la rama `corte-3` (commit 9d7e041) y en el clon V40 @94: C1 (agenda en la TV), C2 (la OC con QR y «voy de camino»), C3 (el conteo provisional) y C4 (la entrada del ERP ligada). Lo que sigue no es código: son datos que solo tú tienes, un recorrido contigo en el clon, decisiones y tres condiciones fuera del servicio. Está en orden de urgencia.

---

## 1. Diez minutos en esta PC (antes del recorrido)

### 1.1 Vincular Telegram a alguien de Compras y a un aprobador

El aviso «Entrada en el ERP pendiente» (C4) va a las personas con rol `COMPRAS` o función `compras`, y escala a la función `aprobador_ajustes`. En la copia de usuarios del clon nadie con rol Compras tiene Telegram vinculado: el servicio ya emitió uno el 28/10 a las 13:54 por una REC de prueba del 19/10 y quedó «sin destinatarios» (está en la bitácora, no se perdió nada).

1. En esta PC abre `http://127.0.0.1:8080/app/dev` (sesión de desarrollo) → «Vínculos».
2. Junto al usuario de Compras (en el clon: Carla, o tu alias con rol COMPRAS) toca **Generar código** y pásaselo; la persona abre el bot `@‹bot de recepción›` y manda el código.
3. Lo mismo para quien hará de gerencia: asígnale la función `aprobador_ajustes` desde la misma pantalla.

### 1.2 Las coordenadas de los almacenes (decisión 3 del plan)

Sin ellas la hora estimada de llegada no se calcula y la página del chofer le pide el tiempo a mano (30 min / 1 h / 2 h / más tarde). Cómo sacarlas: en Google Maps, clic derecho sobre la puerta de recepción del almacén → el primer renglón del menú son los dos números (latitud, longitud); se copian con un clic. Van en `turnos/parametros/almacenes.json`, dentro de cada almacén:

```json
"101": {
  "apertura": "10:00",
  "cierre": "17:00",
  "ubicacion": [18.4861, -69.9312],
  ...
}
```

Valida y listo (el servicio relee el archivo solo):

```bash
turnos\.venv\Scripts\python turnos\parametros.py
```

Del chofer nunca se guardan coordenadas: solo la distancia en km y la hora estimada (ya decidido así en el código; confírmalo).

### 1.3 El plazo de Compras (opcional)

Por omisión la tarea a Compras sale al **segundo día hábil** después de recibida la REC. Para cambiarlo, crea `turnos/parametros/entradas.json`:

```json
{"dias_habiles": 2}
```

Sábados, domingos y los feriados de `almacenes.json` no cuentan. Para forzar la tarea en el recorrido pon `0` un momento y vuelve a `2` después.

### 1.4 Credenciales del SIC en `turnos/.env`

Pendiente desde el corte 2: hoy el servicio toma `SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD` y `SQL_DRIVER` del `.env` de la raíz. Cópialas a `turnos/.env` (mismos nombres; opcional `OPT_DATABASE` si Optimar no es `dbSICOptimar`). El servicio solo lee: la conexión lleva `ApplicationIntent=ReadOnly` y rechaza cualquier sentencia que no sea SELECT.

### 1.5 Cada vez que cambie la IP de esta PC (otro Wi-Fi o el router)

```bash
turnos\.venv\Scripts\python turnos\preparar.py --actualizar-ip
```

```bash
turnos\.venv\Scripts\python turnos\qr.py
```

```bash
turnos\.venv\Scripts\python turnos\qr.py --tv
```

Después reinicia las dos pestañas (Ctrl-C y volver a correr): `turnos\.venv\Scripts\python turnos\correr.py` (servicio) y `turnos\.venv\Scripts\python turnos\puente.py` (puente). Los QR de la puerta y de la TV cambian de dirección: hay que reimprimirlos. **Las OC con QR también** (30/10): no hace falta revocarlas; el WMS pone la IP de hoy al imprimir (`TURNOS_URL`), así que basta reimprimir las que estén en uso. La dirección del servicio le llega al WMS sola en la vuelta siguiente (`base_url` en `estado/avisos.json`; el WMS la guarda en `TURNOS_URL_SERVICIO`), así que los enlaces «Imprimir» de las OC salen con la IP nueva sin tocar nada en el clon; `TURNOS_URL` queda solo de respaldo (probado el 30/10 con la OC 10102396). La red del celular tiene que ser la misma que la de la PC y estar marcada como **privada** en Windows (DPE-OPT lo está; DPE-DETALLE era pública y el firewall bloqueaba python.exe).

Nota: el puente recién arrancado puede tardar 40 segundos en imprimir su primera vuelta (Drive baja los archivos que el WMS acaba de reescribir). No es un cuelgue.

---

## 2. El recorrido del corte 3 en el clon (conmigo, una tarde)

Antes: servicio y puente corriendo, el 101 en `"atencion_en": "miniapp"`, el celular en DPE-OPT, tu usuario de almacén vinculado a Telegram, 1.1 hecho.

| # | Qué haces | Qué debe pasar (lo que yo verifico contigo) |
|---|---|---|
| 1 | **Imprimir la OC.** En el clon: Recepción → cola de llegadas → **«Imprimir OC con QR»** → busca el proveedor (3 letras o el id) → elige una OC abierta → se abre la impresión (la sirve el servicio) → imprimir en papel o PDF | La hoja trae cabecera, líneas del SIC, el QR y las instrucciones al chofer. El QR apunta a `http://<IP de esta PC>:8080/oc/<número de OC>-<código>` (29/10: el servicio guarda solo la huella del código; la dirección vive en `WMS_OC_Enlaces` y reimprimir da el mismo QR; «Nuevo QR» en el mismo módulo lo revoca si se filtró). **Las OC impresas antes del 29/10 hay que reimprimirlas** |
| 2 | **«Voy de camino».** Escanea el QR con el celular (misma red) → la página muestra la OC, sus productos y las otras OC abiertas del proveedor → marca si trae otra → toca **Voy de camino** → sin HTTPS el navegador no da la ubicación: elige **1 h** | La página dice «Avisado a las HH:MM». En la **TV** suena y aparece el proveedor en la sección **En camino** con la OC, la hora del aviso y la llegada estimada (30/10: la TV se rediseñó por tipo de orden; `?tema=oscuro` para el tema oscuro). Telegram: aviso a los ALMACEN con **Ver** y **Tomar el conteo**. Mini app → inicio: «Preparar la llegada» |
| 3 | **Contar antes de que llegue (C3).** Toca «Tomar el conteo» (o en `/app/viaje/…` → «Contar ahora (provisional)») → Iniciar → cuenta a ciegas → **Terminar el conteo provisional** | Rótulo morado «PROVISIONAL · hasta que llegue el camión». Al terminar: «Vale cuando el camión registre su turno». En el WMS **no aparece nada** (el provisional nunca viaja) |
| 4 | **Llega el camión.** Escanea el QR de la puerta con el mismo proveedor → **29/10 (C9):** al elegir la empresa, la puerta pregunta «¿Qué orden de compra trae?» con las OC avisadas: marca la del viaje → turno → atiéndelo en la mini app | TV: el proveedor pasa a «llegó». Telegram: el aviso del turno dice «Dice traer la OC …». En la pantalla del turno: «Avisó a las … con la OC …» y los productos de esa OC **ya marcados**; si hay otro viaje en camino del proveedor, la tarjeta «¿Qué viaje avisado cumple este camión?» para corregirlo antes de crear la REC. Al crear la REC, el conteo **hereda el provisional** y queda finalizado solo (ficha: «contado antes de la llegada (provisional)»). En el clon: Header y Detalle con la foto y lo contado, como siempre |
| 4b | **Dos camiones del mismo proveedor (C9, 29/10).** Repite 2 desde dos celulares con dos OC distintas del mismo proveedor (en menos de 30 min: ya no se juntan) → en la puerta, el segundo camión marca su OC | Dos viajes en la TV y dos conteos provisionales. El turno cumple el viaje de la OC marcada, no el más viejo; el otro sigue «en camino» hasta que llegue su camión. Si el chofer no contesta o se equivoca, el encargado lo corrige en la pantalla del turno. Si el primer camión ya se recibió y Compras no ha registrado su entrada, el conteo del segundo (provisional o de la REC) suma esa mercancía y avisa «cuéntela también»: no sale un sobrante falso |
| 5 | **Variante.** Repite 2 y 4 con otro viaje sin iniciar el provisional | La REC nace con un conteo nuevo por tomar, avisado al equipo; el provisional queda «Cancelado: no se había iniciado». Si hubiera habido una venta entre el conteo y la llegada, el motivo diría «stock cambió» |
| 6 | **La llegada.** Cuenta la llegada y confirma. **29/10:** si el conteo del estante no cuadró, la llegada igual está lista: el recuento es el paso 5 de la ficha y no frena nada | REC «Recibida». Ficha: paso 7 **«Entrada en el ERP: Compras la registra en el SIC con REC-… en Referencia»** (pendiente). Si quedó recuento, la ficha lo muestra como paso actual después de «Camión salió»; la pantalla del recuento dice por qué existe y avisa si la entrada del ERP no está ligada todavía |
| 7 | **La entrada del ERP (C4).** Aquí el SIC es el de verdad y solo se lee: **no se registra nada de prueba en el ERP**. Dos maneras honestas de verlo: (a) hacer la REC del clon contra una OC real que Compras vaya a recibir ese día y esperar su entrada real (se liga **por OC** si es la única); (b) cuando Compras empiece a poner el id de la REC en Referencia en producción, ver la liga **por referencia**. En los dos casos el servicio revisa cada 10 minutos | Ficha: «Ligada el dd/mm · entrada N (DPE) por OC/referencia». Telegram a quien recibió. En el clon: Header **columna P** con `[{"doc":"Entrada SIC","entryID":"N",…}]`, **Q «Exportado ERP»**, una fila en `WMS_Logistica_Historial`; la REC desaparece de lo pendiente de Logística. En el siguiente turno del proveedor la OC ya no aparece reservada |
| 8 | **La tarea a Compras.** Con `entradas.json` en `0` (1.3) y una REC recibida sin entrada, espera la siguiente vuelta (≤ 10 min) | Telegram a Compras: «Entrada en el ERP pendiente · … · ponga REC-… en Referencia» con **Ver REC**. Inicio de Compras: «Registrar la entrada en el ERP». Ficha: el paso 6 pasa a actual. Recordatorio a las 24 h; escalamiento al aprobador a las 72 h. Cuando se ligue, la tarea se cierra sola y el mensaje se edita |
| 8b | **Las diferencias, en el WMS (C5).** Con una REC cuyo recuento dejó diferencias (la de GRUPO PPF del 28/10 tiene tres): en el clon, Recepción → pestaña **Diferencias** → abre una → decide con motivo y salida; si pide gerencia, aprueba con tu usuario; registra la referencia del SIC; o investiga, toma y cierra | La fila cambia de estado en la pestaña `WMS_Diferencias`; el Header de la REC recibe «Cerrado con Ajuste» y la referencia como siempre; en Telegram llegan los avisos con «Ver» (sin botones de decisión) y la mini app muestra la diferencia con «se decide en el WMS». Por el puente, cada decisión se confirma en la vuelta siguiente (hasta un minuto) |
| 9 | **El viaje que no llega.** Un aviso sin turno; a la hora siguiente al cierre + 2 h (tarea de cada hora) | TV: «no vino». Telegram: «el aviso venció». El provisional, si lo había, queda «Cancelado: viaje vencido» |

Lo que no se puede probar sin P2: la ubicación del celular (solo con HTTPS) y que el chofer abra la página desde la calle (la IP de esta PC no sale de la red local).

Lo pendiente del corte 2 que este recorrido cubre de paso: F2 (atención en la mini app), F3 (conteo), F5 (llegada) y F7 (el WMS en solo lectura). Siguen aparte F4 (una diferencia de más de RD$ 5,000 aprobada por gerencia) y los casos 8.x de `resultados-pruebas.md`.

---

## 3. Decisiones que necesito (plan §11)

| # | Decisión | Qué hay hoy en el código | Lo que te propongo |
|---|---|---|---|
| 1 | **P1:** plazo que se le pide a Compras para emitir la OC antes del despacho, y quién lo mide | Nada: es una regla de trabajo | 1 día antes del despacho. Medirlo cada mes con el Excel (`python planificacion/etapa-03/tiempos_oc_erp.py`): el % de OC entradas el mismo día tiene que bajar del 55% |
| 2 | **P2:** con quién de TI y cuándo; mientras, ¿seguimos con la IP de esta PC? | La IP de esta PC, pestañas, QR reimpresos a cada cambio | Pedir ya la reunión con TI (ver §4). Mientras, pedir IP fija en DPE-OPT para dejar de reimprimir QR |
| 3 | Coordenadas de cada almacén; guardar solo distancia y hora del chofer | `ubicacion` vacía; solo distancia y hora | Hecho en 1.2; confirma lo segundo |
| 4 | ¿El chofer puede cancelar el viaje («no voy»)? | Sí: desde su página, y el encargado desde la mini app | Dejarlo así |
| 5 | ¿El viaje vence al cierre + 2 h o al final del día? | Cierre del almacén + 2 h (parámetro) | Dejarlo así |
| 6 | «Voy de camino»: ¿Telegram además de la TV? | Las dos cosas (aviso informativo a ALMACEN; suena la TV) | Dejarlo así y medir si molesta |
| 7 | **C4:** N = 2 días hábiles; escalar a `aprobador_ajustes` a las 72 h. ¿Referencia obligatoria o basta la liga por OC? | 2 días hábiles; escala a `aprobador_ajustes`; liga por OC si es única, nunca a ciegas | Referencia obligatoria **como regla de Compras** (se mide: % ligadas por referencia vs por OC en el resumen semanal), sin bloquear la liga por OC |
| 8 | ¿Las OC «sin plazo conocido» salen en la TV? | Salen, marcadas «sin plazo conocido», con tope de 8 | Dejarlo así |

Si no cambias nada, los 4, 5, 6 y 8 quedan como están. Para el 7 solo necesito el sí.

---

## 4. Las tres condiciones fuera del servicio

**P1 · Compras.** Reunión con Compras y Victor: (a) la OC se emite al menos un día antes del despacho; (b) la OC se imprime desde el WMS con su QR y se le envía al proveedor (correo a mano por ahora; el envío automático quedó para después); (c) al registrar la recepción en el SIC se pone el **id de la REC en Referencia** (lo muestra la ficha de la mini app y la tarea de Telegram; cabe: 25 caracteres, el id tiene 21; hoy ese campo lleva la factura repetida, que ya va en FacturaID).

**P2 · TI.** Lo que hay que pedir, en una sola reunión:
1. Un **nombre fijo** para el servicio (por ejemplo `recepcion.optimarrd.com`) y un **certificado HTTPS**. Sin HTTPS el celular no da la ubicación y la mini app no entra en Telegram.
2. Que el servicio quede **dentro de la red donde está el SIC** (solo lectura) y publicado por el firewall solo en su puerto.
3. Dónde correrá: hoy en esta PC con SQL Server Express; para producción, una máquina que no se apague, con las tareas programadas (las del cierre semanal están rechazadas desde el 07/10 con 0x800710E0: también para TI).
4. El dominio bloquea las Web Apps públicas de Apps Script (`optimarrd.com`): por eso el WMS **empuja** y el servicio nunca entra a buscar; conviene decirlo para que no lo «arreglen».

**P3 · Los ocho ajustes de control** (`etapa-03/plan.md` §13) los construyo yo antes de la subida, pero necesitan de ti **quién es quién por almacén**: la función `encargado` (atiende, decide diferencias, cuenta la llegada; nunca decide una línea que contó), `supervisor_recepcion` (recibe los escalamientos en vez de todos los ADMIN) y `admin_recepcion` (los ADMIN del WMS dejan de tener poderes especiales en el servicio sin ella). El 8 (la reserva termina al ligarse la entrada) ya quedó hecho con la C4. El 6 (`recuento_misma_persona` apagado en producción) es automático.

---

## 5. Lo que no toco hasta que digas

- **Producción no se toca:** el WMS original sigue en la versión 127 (16/10); todo esto vive en el clon V40 @94 y en esta PC.
- La subida a producción tiene su lista aparte en `etapa-02/subida-produccion.md` (paso 0b: los ajustes de control).
- Fuera del corte (plan §12): el envío automático de la OC por correo, la cita acordada por el proveedor, la capacidad por franja, renombrar la carpeta `turnos/`, cualquier escritura en el ERP.

## 6. Para el final del proceso (anotado el 29/10; no ahora)

- **La identidad de quien decide en el WMS.** Hoy el módulo Diferencias (y «Nuevo QR») manda el `UsuarioID` de la sesión del WMS y el servicio vuelve a comprobar el permiso con su copia de usuarios. Al final: el token de sesión del WMS validado en el servidor (que el servicio pueda comprobar que ese usuario sí está en esa sesión), no solo el id.
- **Si los no esperados y el sobrante retenido también se deciden en el WMS** (hoy Compras lo hace en la mini app). Es el mismo patrón de C5; medio día.
