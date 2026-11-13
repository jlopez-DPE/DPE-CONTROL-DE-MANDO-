# Contrato de la API del servicio de turnos

Etapa 2, corte 1, ampliado en el corte 1.1 (15/10/2026). Implementación: `turnos/servicio.py`. Pruebas: `turnos/banco_turnos.py`, `turnos/banco_corte11.py` y `pruebas_wms/recoger.test.js`.

## Reglas generales

- **Base:** la dirección del servicio (en el WMS, propiedad `TURNOS_URL`). En esta PC: `http://<IP>:8080`.
- **Formato:** JSON en UTF-8. Las horas van en ISO 8601 con zona, por ejemplo `2026-10-14T08:15:00-04:00` (República Dominicana, UTC−4 todo el año).
- **IDs:** UUID en texto.
- **Errores:** siempre con esta forma:

  ```json
  {"error": {"codigo": "datos_invalidos", "mensaje": "texto para personas", "campos": {"factura": "..."}}}
  ```

  `campos` aparece solo cuando el error es de un campo.

| Código HTTP | `codigo` | Cuándo |
|---|---|---|
| 400 | `datos_invalidos` | Datos o parámetros que no cumplen las reglas |
| 401 | `clave_invalida` | Falta la clave o es errada. El mensaje es el mismo en los dos casos |
| 404 | `no_existe` | Turno, foto o código de puerta inexistente |
| 409 | `ya_confirmado` | El turno ya fue confirmado por otra fila del WMS |
| 409 | `sin_turno` | No se da turno (solo con `negar_fuera_de_horario` encendido en el almacén, D13). Trae `motivo`, `vuelva` y `estimacion` |
| 409 | `estado_no_permite` | «Me voy» con el turno fuera de espera, o la salida sin estar atendido |
| 404 | `sin_turno_propio` | `mi-turno`, `me-voy` o `salida` sin cookie ni token válidos |
| 413 | `muy_grande` | El envío pasa del tope técnico (25 MB por omisión) |
| 415 | `no_es_imagen` | Un archivo que no es JPEG, PNG ni WebP |
| 429 | `demasiados_intentos` | Pasó un límite por IP. Incluye `reintentar_en` (segundos) cuando aplica |
| 500 | `error_interno` | Error del servidor. El detalle va al log, nunca a la respuesta |

---

## Página pública (la del QR)

### `GET /t/<puerta>-<código>`

Devuelve el formulario del chofer en HTML. **Corte 1.1:** si el teléfono trae la cookie del turno (ver abajo), devuelve la vista del turno (número, cuántos hay delante, llamado, «Me voy», «Registrar salida»; **desde el 28/10 sin la hora estimada de atención**: se calcula y se guarda en el turno para el almacén y el WMS, pero al chofer no se le dice); con `?nuevo=1` vuelve al formulario.
- `puerta`: `101`, `202` o `203`.
- `código`: 10 caracteres aleatorios por puerta, creados por `turnos/qr.py`.
- Si la puerta o el código no existen, responde 404 con una página genérica, sin pistas.
- Límite: 60 aperturas por minuto e IP. Al pasarlo, 429.

### `POST /t/<puerta>-<código>`

Registra el turno. Cuerpo `multipart/form-data`:

| Campo | Obligatorio | Regla |
|---|---|---|
| `envio_id` | Sí | UUID que genera el navegador. Un reintento con el mismo `envio_id` devuelve el **mismo** turno (200) |
| `chofer` | Sí | De 3 a 80 caracteres, con al menos una letra |
| `placa` | Sí, salvo que haya motivo | Se pasa a mayúsculas y se le quitan espacios, guiones y puntos. Tiene que tener al menos un dígito y entre 3 y 10 letras o números |
| `placa_motivo` | Sí, salvo que haya placa | `NO_TIENE`, `NO_SE_VE` u `OTRO`; también se aceptan los textos «No tiene placa», «No se ve la placa» y «Otro». No puede venir junto con la placa |
| `placa_motivo_texto` | Solo con `OTRO` | De 3 a 80 caracteres |
| `factura` | Sí | El número (documento) de la factura del proveedor. Se pasa a mayúsculas con un solo espacio entre palabras. Hasta 40 caracteres: letras, números, espacio, `.`, `/`, `_` y `-`; empieza con letra o número y **lleva al menos un dígito** (D12, 15/10). **Desde el 14/10/2026 no se pide NCF**. Para detectar una factura repetida, el WMS la reduce a letras y números sin ceros a la izquierda (D11): `A31-006168` → `A31006168`, `0009744` → `9744` |
| `proveedor_id` | No | El id de un proveedor de la lista del almacén (`/empresas`). Si no está en la lista, se ignora |
| `empresa_texto` | No | Lo que el chofer escribió si no eligió de la lista. Hasta 60 caracteres. Solo se guarda sin `proveedor_id` |
| `fotos` | Sí, una o más | Sin tope de cantidad (`TURNOS_FOTOS_MAX=0`; se puede poner uno). JPEG, PNG o WebP, verificados por los primeros bytes. Máximo **5 MB por foto y 25 MB** el envío entero (15/10) |
| `sitio_web` | No | Campo trampa: si viene lleno, se responde 400 |
| `ocs` | No | **C9 (29/10):** las OC que el chofer marcó en «¿Qué orden de compra trae?» (el campo repetido, una OC por valor). Solo se pregunta si el proveedor elegido avisó que venía (`en_camino` en `/empresas`). El turno cumple el viaje que contiene alguna de esas OC |
| `ocs_ninguna` | No | `1` si marcó «Ninguna de estas»: el turno no cumple ningún viaje avisado. Sin `ocs` ni `ocs_ninguna`, cumple el más viejo del proveedor, como antes |

**Respuestas:**

- **201, turno nuevo:**

  ```json
  {"ok": true, "repetido": false, "token": "<id>.<firma>",
   "turno": {"id": "6f1c…", "numero": 3, "almacen": "101", "fecha": "2026-10-14", "hora": "08:15", "estado": "espera"},
   "estimacion": {"delante": 2, "fuera_de_horario": false, "motivo": null,
                  "sin_hora_motivo": null, "mensaje": "", "antes_de_apertura": false, "apertura": "10:00", "vuelva": null}}
  ```

  Además deja la cookie `turno_<puerta>` (HttpOnly, `SameSite=Lax`, ruta `/t/`, válida hasta las 06:00 del día siguiente) con el mismo `token`. La página guarda el `token` en `localStorage` y lo manda en la cabecera `X-Turno-Token` si el navegador pierde la cookie.
  - `estimacion.hora` es `null` cuando el almacén no tiene parámetros o no hay `duraciones.json` (`sin_hora_motivo` lo dice); `delante` siempre viene.
  - `fuera_de_horario: true` con `motivo` `cierre` o `dia_sin_recepcion`: el turno **se da igual** (D13) y el WMS lo marca; `mensaje` dice «Puede que hoy no alcancemos a atenderle; el encargado le confirmará».
  - `antes_de_apertura: true` (16/10/2026): el chofer se registró antes de la apertura del almacén y nadie está en atención; la hora sale desde la apertura (`apertura`, HH:MM: la de `almacenes.json` o la real de ese día de la semana que dejó la recalibración en `aperturas.json`) y `mensaje` empieza con «La recepción de proveedores empieza después de la carga de nuestros camiones, normalmente a partir de las 10:00.». Si ya hay un camión en atención antes de abrir, la cola sale de esa atención y la marca va en `false`.

- **409 `sin_turno`:** solo si el almacén tiene `negar_fuera_de_horario: true` en `almacenes.json`. `{"error": {"codigo": "sin_turno", "mensaje": "Hoy ya no alcanzamos a atenderle. Vuelva el 15/10.", "motivo": "cierre", "vuelva": "2026-10-15", "estimacion": {...}}}`. El intento queda registrado para medir, sin número.

- **200, reintento:** el mismo cuerpo, con `"repetido": true`.
- **Errores:** 400, 404, 413, 415 o 429.

**Límites por IP:** 6 envíos por minuto y 30 por hora.

**Numeración:** por puerta y por día local. El primer turno de cada día es el 1. No se repite aunque lleguen varios envíos a la vez.

### `GET /t/<puerta>-<código>/empresas?q=<texto>` (corte 1.1)

Hasta **8** proveedores con OC abierta en ese almacén cuyo nombre contiene `q` (sin tildes ni mayúsculas): `{"empresas": [{"id": "8", "nombre": "PLASTIFAR SA"}]}`. Con menos de 3 letras devuelve `[]`. Nunca entrega la lista completa. La lista la manda el WMS (`POST /api/v1/proveedores`). Límite: 20 búsquedas por minuto e IP. **C9 (29/10):** si ese proveedor avisó que venía ese día, trae `en_camino`: `[{"ordenes": ["10102400"], "avisado_hora": "09:00"}]`, un elemento por viaje en camino (sin ids), y el formulario pregunta qué OC trae el camión. **02/11:** trae además `ocs`, sus últimas 5 OC abiertas (`[{"orden": "10102402", "fecha": "2026-10-29"}]`, la más nueva primero), así la puerta pregunta qué OC trae aunque la empresa no haya avisado; lo marcado va en `ocs` del `POST /t/…` como siempre.

### `GET /t/<puerta>-<código>/mi-turno` (corte 1.1)

Con la cookie o `X-Turno-Token`. El estado del propio turno, con la posición y la hora recalculadas:

```json
{"id": "…", "numero": 3, "almacen": "101", "fecha": "2026-10-14", "hora": "08:15", "estado": "espera", "llamado": false, "llamado_en": null,
 "salida": null, "cancelado_por": "", "puede_irse": true, "puede_salir": false, "empresa": "PLASTIFAR SA",
 "estimacion": {"delante": 1, "hora": "09:10", "fuera_de_horario": false, "mensaje": "…"}}
```

`estado`: `espera`, `atencion` (llamado: la página vibra y suena), `atendido`, `rechazado` o `cancelado`. 404 `sin_turno_propio` sin cookie ni token, con un token de otra puerta, o si el turno es de antes de ayer. Límite: 30 por minuto e IP (la página pregunta cada 45 s; cada 15 s cuando el chofer es el siguiente o el que le sigue).

### `POST /t/<puerta>-<código>/me-voy` (corte 1.1)

El chofer se va sin ser atendido. Solo con el turno en espera: 200 con el estado (`cancelado`, `cancelado_por: "chofer"`); si no, 409 `estado_no_permite`. El WMS lo recibe como cambio `me_voy` en la sincronización y cancela el turno con el motivo «Se fue sin ser atendido».

### `POST /t/<puerta>-<código>/salida` (corte 1.1)

El chofer registra su salida al volver a escanear el QR. Solo con el turno atendido: 200 con el estado (`salida: "HH:MM"`); repetirla devuelve lo mismo; sin estar atendido, 409 `estado_no_permite`. El WMS lo recibe como cambio `salida` y lo lleva a la pestaña, a la col. M de la REC y al historial de Logística.

---

## La OC con QR y «voy de camino» (corte 3, C2, 28/10/2026)

### `GET /oc/<código>` · `POST /oc/<código>` · `POST /oc/<código>/cancelar` · `GET /oc/<código>/qr.png` · `GET /oc/<código>/imprimir`

Públicas como `/t/`, con los mismos límites por IP. El código (12 letras, sin 0/O ni 1/l/I) lo crea el servicio por cada OC esperada que manda el WMS (por HTTP en `POST /api/v1/proveedores`; por DRIVE, el puente al aplicar `proveedores/<almacén>.json`: `viajes.asegurar_enlaces`, la misma función) y lo devuelve en esa respuesta (`enlaces`) y en `sincronizar` (`oc_enlaces`: `{almacén: {orden: url}}`; por el puente va en `estado/avisos.json`). Sin el código, 404 sin pistas. **02/11:** si el WMS no mandó la mercancía de la OC en `esperadas` (fuera de la ventana de días del proveedor), la página del chofer y el viaje la toman del SIC (`productos_sic`: lo que falta por entregar). **C3 (28/10):** el JSON del viaje (`viaje` en la respuesta del aviso, `/app/viaje/<id>`) trae `conteo`: `{conteo_id (PRV-…), estado, asignado_a, lineas, contadas, heredado_por, descartado_motivo}` o `null`; el conteo provisional no sale por `sincronizar` (nunca viaja al WMS).

- `GET /oc/<código>`: la página del chofer: proveedor, OC y su mercancía, las otras OC abiertas del mismo proveedor en ese almacén («¿Trae también estas?») y el botón **«Voy de camino»**. Si ya avisó hoy, ve su aviso y puede cancelarlo. Sin nombre ni placa.
- `POST /oc/<código>` (`otras[]`, y `lat`+`lon` o `manual` = 30/60/120/mas): crea el **viaje** (`turnos.viaje` + `viaje_oc`) o lo junta al del mismo proveedor avisado hace menos de 30 min (**C9, 29/10:** solo si repite alguna OC o avisa desde el mismo teléfono; con OC distintas desde otro teléfono es otro viaje, y la página de la OC muestra solo el viaje que la trae). Con la ubicación del celular y la del almacén (`almacenes.json`: `ubicacion`) calcula la hora estimada: distancia en línea recta × `factor_calle` ÷ `velocidad_kmh` (`citas.json`, bloque `eta`; mínimo 10 min); **guarda solo la distancia y la hora, nunca las coordenadas**. Responde `{"ok": true, "viaje": {...}}` (201 nuevo, 200 si se juntó). Emite `viaje.en_camino` (informativo, ALMACEN del almacén, botón Ver → `/app/viaje/<id>`).
- `POST …/cancelar`: el chofer cancela su aviso del día (`cancelado`, `cancelado_por = chofer`).
- `GET …/qr.png`: el QR del enlace (segno, en el servicio). `GET …/imprimir`: la OC para imprimir: cabecera, las líneas del SIC (cantidad y pendiente; si el SIC no está, lo esperado que mandó el WMS), el QR inline y las instrucciones para el chofer. La abre el módulo «Imprimir OC con QR» del WMS en el navegador de Compras (mismo origen que el QR: sin contenido mixto).

El viaje: `en_camino` → `llego` (el turno del QR de la puerta del mismo proveedor y almacén ese día lo cumple: `turnos.turnos.viaje_id`, el aviso se edita «Llegó: turno N»; **C9:** el que contiene la OC declarada en la puerta, el más viejo si el chofer no contestó, ninguno si dijo «ninguna»; `viaje.ligado_por` dice cómo: `puerta:oc`, `puerta:proveedor` o el id del encargado que lo corrigió) | `vencido` (cierre del almacén + 2 h sin turno; el hilo de tareas lo revisa cada hora; emite `viaje.vencido`) | `cancelado`. En la TV el viaje es el origen `en_camino` de la agenda (el de mayor confianza, con la hora del aviso, la llegada estimada, las OC y la mercancía; suena al entrar uno nuevo); la agenda trae además `oc_emitidas` (las OC abiertas con «posible llegada en X–Y días» para los proveedores con plazo). En la mini app: la tarea «Preparar la llegada» en el inicio, `/app/viaje/<id>` y «Cancelar el viaje» (ALMACEN del almacén); el turno muestra el aviso que lo precedió.

### `POST /api/v1/oc/enlaces` `{"almacen", "ordenes": [...], "qr": true, "usuario"}`

Con la clave de la API: el enlace de cada OC (`{orden: {codigo, url, qr_png?}}`, `qr_png` como data URI si `qr` es true) y anota quién lo pidió para imprimir (`oc_enlace.impreso_por/impreso_en`). El WMS no lo necesita para imprimir (usa los enlaces de `sincronizar`); queda para otros usos.

## Pantalla de la TV (corte 1.1, D14)

### `GET /pantalla/<almacén>-<código>` y `GET /pantalla/<almacén>-<código>/datos`

El código lo crea `qr.py --tv` (`turnos/qr/pantallas.txt`) y es distinto del QR. La página se actualiza sola cada 10 s con `/datos`. **30/10:** la página se rediseñó por tipo de orden (tarjetas con los números del día; en atención y en espera para los choferes; en camino, con cita, probables, sin cita y OC emitidas; la línea del día y mañana abajo), tema claro por omisión y `?tema=oscuro` para el oscuro; el JSON gana `proveedor` en cada turno y en el llamado, y `en_patio`; **02/11:** los turnos llevan `ocs` (las OC declaradas en la puerta), `sin_oc`, `chofer`, `placa` (o el motivo de no tenerla), `ocs_detalle` (las OC declaradas con sus productos, o todas las abiertas del proveedor si no marcó ninguna) y `viaje` (`{avisado_hora, llegada_hora, distancia_km, ordenes}` o `null`); la factura no viaja. Cada esperado de `agenda.franjas[].esperados[]` lleva `ocs_detalle` (`[{orden, fecha?, dias?, productos: [{articulo, nombre, cantidad, umb}], mas}]`: las OC del viaje avisado, o todas las abiertas del proveedor según el WMS) para la ventana del detalle:

```json
{"almacen": "101", "hora": "10:00",
 "en_espera": [{"numero": 4, "llegada": "09:50", "espera_min": 10, "proveedor": "PLASTIFAR SA", "ocs": ["10102400"]}],
 "en_atencion": [{"numero": 3, "desde": "09:40", "minutos": 20, "proveedor": "COMERCIAL MIDA", "ocs": []}],
 "llamado": {"numero": 3, "llamado_en": "2026-10-14T09:40:00-04:00", "hace_seg": 1200, "proveedor": "COMERCIAL MIDA"},
 "atendidos_hoy": 2, "en_patio": 1,
 "agenda": {"fecha": "2026-10-28", "dia": "miércoles", "esperados": 2, "sin_cita": 1, "no_vinieron": 0,
            "franjas": [{"desde": "10:00", "hasta": "12:00", "etiqueta": "10:00–12:00", "actual": false, "camiones": 1, "capacidad": 2, "llena": false,
                         "esperados": [{"proveedor": "COMERCIAL MIDA", "origen": "sin_cita", "estado": "en_atencion", "hora_llegada": "10:35", "numero": 1, "fuera_de_franja": false, "productos": [], "mas": 0, "orden": null}]},
                        {"desde": "14:00", "hasta": "16:00", "etiqueta": "14:00–16:00", "actual": true, "camiones": 2, "capacidad": 2, "llena": false,
                         "esperados": [{"proveedor": "FUNDAS RODRIGUEZ", "origen": "por_oc", "estado": "esperado", "orden": "10102390", "dias": 11, "plazo": 9.0, "productos": [{"nombre": "FUNDA 30x40", "cantidad": 50, "umb": "PAQUETE"}], "mas": 0},
                                       {"proveedor": "PLASTIFAR SA", "origen": "habitual", "estado": "llego", "hora_llegada": "14:12", "numero": 3, "fuera_de_franja": false, "productos": [{"nombre": "VASO 7", "cantidad": 80, "umb": "CAJA"}], "mas": 2, "orden": "10102400"}]},
                        {"desde": "17:00", "hasta": null, "etiqueta": "después de las 17:00", "actual": false, "camiones": 0, "capacidad": null, "llena": false, "esperados": []}]},
 "manana": {"fecha": "2026-10-29", "dia": "jueves", "esperados": [{"proveedor": "PLASTIFAR SA", "origen": "habitual", "hora": "14:36", "franja": "12:26–16:25", "orden": null}]},
 "avisos": ["Faltan horarios en almacenes.json (…)"]}
```

- De los turnos solo va el número y la hora: ni chofer, ni placa, ni factura.
- **`agenda` (C1, 28/10/2026; antes `llegadas_probables`, que se retiró):** las franjas del horario del almacén (`almacenes.json`, de la apertura al cierre en tramos de 2 h, y «después del cierre») con los proveedores esperados hoy y su estado. `origen`: `acordada` (C2), `por_oc` (proveedor con plazo real cuya OC abierta tiene hoy entre P25 y P75 días; trae la orden y la mercancía que manda el WMS), `habitual` (viene ese día de semana en 1 de cada 3 semanas o más, en su franja de siempre) o `sin_cita` (un turno de un proveedor no previsto, en la franja en que llegó). `estado` por el turno del QR: `esperado`, `llego` (con `hora_llegada`, `numero` y `fuera_de_franja` si llegó en otra franja: entonces se muestra en la que llegó), `en_atencion`, `atendido`, `salio`, `no_vino` (la franja cerró sin turno). `capacidad` = muelles × (minutos de la franja ÷ duración estimada del turno); `llena` cuando los camiones la pasan. `manana`: lo esperado el siguiente día hábil. Los parámetros salen de `turnos/parametros/citas.json`, que `citas.py` rehace desde el SIC (solo SELECT) los lunes a las 06:00 y al arrancar si tiene más de 7 días.
- Límite: 30 consultas por minuto e IP.

---

## API privada (para el WMS)

**Clave:** toda llamada lleva la cabecera `X-Turnos-Clave: <TURNOS_API_CLAVE>`.
- Se compara en tiempo constante.
- Sin clave configurada en el servicio, toda llamada responde 401.
- Con 10 claves erradas en un minuto, esa IP recibe 429 durante un minuto, aunque después mande la clave buena.

### `GET /api/v1/salud`

```json
{"ok": true, "hora_servidor": "2026-10-14T08:15:00-04:00", "puertas": ["101", "202", "203"]}
```

### `GET /api/v1/turnos`

| Parámetro | Por omisión | Valores |
|---|---|---|
| `estado` | `nuevo` | `nuevo` (sin confirmar), `entregado` o `todos` |
| `puerta` | todas | `101`, `202` o `203` |
| `limite` | 20 | De 1 a 100 |

Respuesta 200, con los turnos en orden de llegada:

```json
{"turnos": [<turno>, ...], "hay_mas": false, "hora_servidor": "..."}
```

**El turno:**

```json
{
  "id": "6f1c…", "puerta": "101", "almacen": "101", "numero": 3, "fecha": "2026-10-14",
  "llegada": "2026-10-14T08:15:02-04:00",
  "chofer": "Juan Paulino", "placa": "L421883", "placa_motivo": "", "placa_motivo_texto": "",
  "factura": "90541310",
  "fotos": [{"id": "a2…", "tipo": "image/jpeg", "bytes": 214332, "sha256": "…", "nombre": "turno-101-2026-10-14-1.jpg"}],
  "estado": "nuevo", "entregado_en": null, "wms_id": null
}
```

- Sin placa, `placa` va vacía y `placa_motivo` lleva el texto de la lista: «No tiene placa», «No se ve la placa» u «Otro».
- La lista nunca trae los bytes de las fotos.

### `GET /api/v1/turnos/<id>`

Un turno: 200, o 404 `no_existe`.

### `GET /api/v1/turnos/<id>/fotos/<foto_id>`

- **200:** los bytes de la foto, con `Content-Type` y la cabecera `X-Sha256`. El WMS verifica el sha256 antes de guardarla.
- **404:** si no existe, o si ya se retiró del servicio. Las fotos se retiran a los `TURNOS_RETENER_DIAS` (30) de entregado el turno; desde la entrega, el original vive en Drive.

### `POST /api/v1/turnos/<id>/confirmar`

Cuerpo: `{"wms_id": "<UUID de la fila en WMS_Recepcion_Llegada>", "fotos_pendientes": ["<foto_id>", …]}`. Se lee como JSON aunque falte `Content-Type`. `fotos_pendientes` (15/10) son las fotos que el WMS todavía no bajó: las baja por partes (12 fotos o 12 MB por vuelta) y reconfirma con las que faltan hasta mandar `[]`. Mientras queden pendientes el servicio no retira las fotos; la retención de 30 días cuenta desde que están completas.

| Caso | Respuesta |
|---|---|
| Primera confirmación | 200 `{"id", "estado": "entregado", "entregado_en", "wms_id", "repetido": false, "fotos_completas": true}` |
| La misma, otra vez (mismo `wms_id`) | 200, con `"repetido": true` (y `fotos_completas` pasa a `true` si la lista de pendientes vino vacía) |
| Con otro `wms_id` | 409 `ya_confirmado`, con el `wms_id` que quedó |
| `wms_id` que no es UUID | 400 |
| Turno inexistente | 404 |

---

### `POST /api/v1/sincronizar` (corte 1.1)

Una llamada por vuelta del WMS, en lugar de `GET /api/v1/turnos`. Cuerpo:

```json
{"cursor": 17, "limite": 20,
 "cola": {"101": [{"servicio_id": "6f1c…", "wms_id": "<TurnoID>", "estado": "atencion", "atencion_inicio": "…", "atencion_fin": null,
                   "salida": null, "proveedor_id": "8", "proveedor_nombre": "PLASTIFAR SA"}]}}
```

- `cola`: el estado de los turnos de hoy y ayer según el WMS (`estado`: `espera`, `atencion`, `atendido`, `rechazado`, `cancelado`). El servicio repara lo que algún evento perdido dejó distinto.
- Respuesta 200: `{"nuevos": [<turno>…], "hay_mas", "cambios": [{"seq", "turno_id", "wms_id", "tipo": "salida" | "me_voy", "hora", "almacen", "numero", "fecha"}], "cursor", "reparados", "avisos": [...], "ventanas": {"general": 10.5, "por_proveedor": {"8": 10.0}}, "base_url": "http://192.168.7.154:8080", "hora_servidor"}`. El WMS aplica los `cambios`, guarda el `cursor` (propiedad `TURNOS_CURSOR`), muestra los `avisos` en la cola y guarda las `ventanas` (el P90 de días de la OC a la llegada, general y por id de proveedor, de `llegadas.json`) para la lista de proveedores. **30/10:** `base_url` es la dirección del servicio en ese momento; el WMS la guarda en la propiedad `TURNOS_URL_SERVICIO` cuando cambia y arma con ella los enlaces «Imprimir» de las OC (antes que `TURNOS_URL`), así un cambio de IP de la PC no exige tocar el clon.
- Lo que nació en el servicio manda: si el WMS informa «en espera» un turno que el chofer canceló («me voy») o «atendido» sin la salida que el chofer registró por QR, el servicio no cede y vuelve a mandar el cambio.

**Corte 2 (F2, 19/10/2026).** El cuerpo admite además:

- `recs_abiertas`: `{"101": [{"conteoId", "estado", "entradaERP", "estadoLogistica", "lineas": [{"masterId", "esperado", "recibido", "ordenes": [{"orden", "cantidad"}]}]}]}`: las REC de Recepción **manuales** (creadas en el WMS) abiertas y sin entrada ERP, por almacén; el servicio las guarda en `rec.rec_wms_abierta` y con ellas calcula lo pendiente por las dos vías. Solo se reemplazan los almacenes que vienen en el paquete; las REC del servicio no van (ya las tiene).
- `copias_aplicadas`: `[seq, …]`, el acuse de las copias que el WMS ya aplicó (los últimos 200; repetir un `seq` no hace nada).

Y la respuesta trae además:

- `copias`: `[{"seq", "tipo", "rec_id", "turno_id", "almacen", "datos", "creado_en"}]`, lo que el servicio copia al WMS, en orden, hasta `limite` por vuelta. Tipos de F2: `turno.estado` (`datos`: `turno_id, wms_id, estado, estado_wms, atendido_por, atencion_inicio, atencion_fin, motivo_cierre?, cancelado_por, proveedor_id, proveedor_nombre, hora`), `rec.crear` (`datos`: la REC entera: `rec_id, referencia, almacen, creada_por, creada_en, turno_id, transporte, lineas: [{detalle_id, master_id, descripcion, umb, esperado, vino, comentario, ordenes}]` y `turno: {estado, estado_wms, atencion_fin, conteo_id, proveedor_id, proveedor_nombre, proveedor_rnc, clave_duplicado, oc_json, productos_json, rec_lineas, rec_unidades}`), `rec.cancelar` (`rec_id, motivo, fecha_cierre`) y `rec.fotos` (`rec_id, fotos: [{foto_id, uso, tipo, bytes, sha256}]`; el WMS las baja de `GET /api/v1/recs/<id>/fotos/<foto_id>`). El WMS las aplica después de recoger los turnos nuevos (así la fila del turno ya existe), marca la fila con `AtendidoEn = Servicio` y acusa en la sincronización siguiente. Cada copia es idempotente: la REC no se escribe dos veces y una foto ya bajada no se repite.
- `atencion`: `{"101": "miniapp", "202": "wms", …}`, dónde se atiende cada almacén (`atencion_en` de `almacenes.json`). El WMS lo guarda en la propiedad `TURNOS_ATENCION`: con `miniapp`, su cola es de solo lectura para los turnos que vinieron del servicio (los registrados sin QR se siguen atendiendo ahí) y deja de reparar el estado de esos turnos desde su hoja; con `wms`, todo sigue como en el corte 1.1 y el «llamado» del WMS cierra el aviso del bot.

**Copias de F3 (19/10/2026):** `conteo.foto_sic` (`conteo_id, rec_id, estado_wms: "Conteo Iniciado", iniciado_en, lineas: [{detalle_id, master_id, stock, costo}]` → Detalle G y H, Header F si estaba Abierto), `conteo.capturado` (`conteo_id, rec_id, finalizado_en, header: {estado_wms, fecha_cierre, motivo_cierre}, lineas: [{detalle_id, master_id, contado, total, diferencia}]` → Detalle J, M y O; Header F, I y J; `Finalizado` + fecha de cierre, con el motivo «Diferencias menores (n renglones) cerradas sin ajuste» si las hubo, o `Cerrado` + «Reenvío n/3: n renglones con diferencia relevante, a recuento (no frena la llegada)» cuando nace un recuento; sin RD$ desde el 29/10) y `rct.crear` (`conteo_id` RCT-…, `rec_id`, `padre_id`, `referencia` «Recuento de <padre>», `almacen`, `creada_por`, `creada_en`, `lineas: [{detalle_id, master_id, descripcion, umb}]` → fila del Header con `TipoOrigen=Recuento` y `ConteoPadreID`, Detalle con esperado 0). La col. L del Header nunca se escribe: el contador de recuentos vive en `rec.conteo.numero`.

**Copias de F4 (19/10/2026), todas sobre el Header del conteo que midió la diferencia (el recuento), con las llaves que vengan:** `conteo.cerrado_ajuste` (`conteo_id, estado_wms: "Cerrado con Ajuste", fecha_cierre, motivo_cierre` = los motivos del catálogo → F, I y J; nace cuando todas las diferencias del conteo están decididas y alguna salió a ajuste aprobado), `conteo.referencia_sic` (`conteo_id, referencia_sic` → K; cuando todos los ajustes aprobados tienen su referencia; el conteo queda «Cerrado») y `conteo.investigacion` (`conteo_id, estado_wms: "Finalizado", motivo_cierre` «En investigación (auditor X, vence dd/mm): motivo», y al cerrar «Investigación cerrada (fecha): hallazgo» → F y J; R12 no lo cuenta como ajuste hasta que lo sea). Si una investigación termina en ajuste, nace `conteo.cerrado_ajuste` sobre el mismo conteo.

**Copias y API del 29/10/2026 (C7 y C8):** `conteo.foto_sic` lleva por línea `recibido_sin_sic` (lo recibido por REC sin entrada en el SIC que el recuento suma al teórico); `diferencia.fila` tiene dos columnas más al final, `RecibidoSinSIC` y `SinEntradaSIC` («REC-… · 100 el 29/10 · sin entrada en el SIC; …»). `oc.enlace` (`{orden, almacen, url, creado_en, revocaciones, revocado}` → una fila por OC y almacén en `WMS_OC_Enlaces`; la única vez que el código del QR viaja en claro; `sincronizar` y `estado/avisos.json` ya no llevan `oc_enlaces`). `POST /api/v1/oc/enlaces` devuelve el código y el QR solo para los enlaces que nacen en esa llamada (`nuevo: true`); los que ya existían vuelven como `existente: true` sin código. `POST /api/v1/oc/revocar` (`almacen, orden, usuario`) → 200 `{ok, enlace: {orden, almacen, codigo, url, ruta, revocaciones}}`, 400 si la OC no tiene enlace; por el puente, `decisiones/<clave>.json` con `{accion: "oc_revocar", almacen, id: <orden>, usuario, clave}` y el resultado en `estado/avisos.json` → `decisiones[clave].enlace`. La dirección pública es `/oc/<número de OC>-<código>` (16 caracteres de `secrets.token_urlsafe(12)`); el servicio guarda solo la huella SHA-256.

**Copia y API de C5 (28/10/2026):** `diferencia.fila` (`{dif_id, fila: {DifID, ConteoID, RecuentoID, Proveedor, AlmacenID, ArticuloID, Descripcion, UMB, Cantidad, ImpactoRD, StockSIC, Fisico, ContadoPor, FechaMedida, Estado, Motivo, MotivoTexto, Salida, DecididoPor, FechaDecision, AjusteID, EstadoAjuste, RequiereGerencia, AprobadoPor, FechaAprobacion, RechazadoMotivo, ReferenciaSIC, InvID, EstadoInvestigacion, Auditor, VenceInvestigacion, Hallazgo, AccionInvestigacion, FechaCierre, Actualizado}}` → una fila por DifID en `WMS_Diferencias`, al nacer la diferencia y en cada cambio; idempotente). `sincronizar` trae además `motivos_diferencia` (la lista para decidir). Las decisiones del WMS: `POST /api/v1/diferencias/<dif_id>/decidir` (`usuario, motivo_id, salida (ajuste|investigacion), texto?, referencia?`), `POST /api/v1/ajustes/<ajuste_id>/aprobar` (`usuario`), `/rechazar` (`usuario, motivo`), `/referencia` (`usuario, referencia`), `POST /api/v1/investigaciones/<inv_id>/tomar` (`usuario`), `/cerrar` (`usuario, hallazgo, accion_inv (ajuste|traslado|nada), referencia?`): 200 `{ok, diferencia: <fila>}`, 400 `{error: {codigo: decision|datos_invalidos, mensaje}}`, 403 `usuario_desconocido`. Por el puente, lo mismo como `decisiones/<clave>.json` (`{accion, id, usuario, clave, …campos}`) con el resultado en `estado/avisos.json` → `decisiones[clave]`.

**Copia de C4 (28/10/2026):** `rec.entrada_erp` (cuando el servicio liga la recepción del SIC a la REC: `rec_id, almacen, entrada: {id, base (DPE|OPT), fecha, factura, orden, fuente (referencia|oc), referencia}, entrada_erp_datos: [{doc: "Entrada SIC", entryID, fileUrl: null, fuente, base, fecha}], estado_logistica: "Exportado ERP", historial: {fecha, referencia, proveedor, almacen, usuario, documentos}` → el WMS escribe la columna P del Header con `entrada_erp_datos` (si Compras ya la había tecleado, no la pisa), la Q «Exportado ERP» y una fila en `WMS_Logistica_Historial`; idempotente). Nada del servicio escribe en el ERP.

**Copias de F5 (19/10/2026):** `rec.llegada` (al «Confirmar recibido»: `rec_id, lineas: [{detalle_id, master_id, recibido, averiado}]` → Detalle Q y K; `docs_extra: ["conduce"]` → `Transporte_Datos.docs`; `entrega: {tipo, nota, faltantes, sobrantes}`; `historial: {fecha, referencia, proveedor, almacen, usuario «Nombre (mini app)», placa, chofer, hora_llegada, hora_salida, documentos, total_esperado, total_recibido, diferencia_global, total_averias}` → una fila de `WMS_Logistica_Historial` con las 16 columnas de `guardarLogisticaAlmacen` y las URL de las fotos que el WMS ya tiene; idempotente por REC + usuario + documentos), `rec.entrega` (cuando Compras decide el sobrante: `historial` con usuario «Compras: Nombre» y documentos «Sobrante aceptado/devuelto por Compras: nota» → otra fila del historial) y `rec.no_esperado` (cuando Compras autoriza o rechaza un no esperado: `lineas: [{detalle_id, comentario, autorizacion}]` → `Comentario_Linea`). Las fotos de avería y del conduce viajan como `rec.fotos`.

### `GET /api/v1/recs/<rec_id>/fotos/<foto_id>` (corte 2, F2)

Las fotos nuevas de una REC del servicio (avería, conduce, otra), con la clave de la API, cabecera `X-Sha256`. Las de la factura siguen en el turno.

### `POST /api/v1/turnos/<id>/eventos` (corte 1.1)

`{"tipo": "llamado" | "espera" | "atendido" | "rechazado" | "cancelado" | "salida", "hora": "ISO", "usuario": "7", "wms_id": "<TurnoID>", "proveedor_id"?: "8", "proveedor_nombre"?: "…", "lineas"?: 4, "unidades"?: 125.5}`. El `atendido` lleva el proveedor confirmado y el **tamaño de la REC** que creó el WMS (líneas y unidades esperadas): con eso la recalibración conserva la escalera por unidades con datos reales. El WMS lo manda en el momento de cada acción; idempotente por (turno, tipo, hora) → `{"ok": true, "repetido": bool, "turno": {...}}`. 400 con un tipo desconocido u hora ilegible; 404 si el turno no existe. Si la llamada falla, la acción del WMS no se deshace: la siguiente sincronización la repara.

### `POST /api/v1/proveedores` (corte 1.1)

`{"almacen": "101", "generado": "ISO", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "rnc": "…", "ocs": 2, "lineas": 5, "unidades": 525, "esperadas": [{"orden", "fecha", "dias", "productos": [{"articulo", "nombre", "cantidad", "umb"}], "mas"}]}]}` reemplaza la lista del almacén (máximo 2000). La manda el WMS desde su propio disparador (`turnosPublicarProveedores`, cada `TURNOS_PROVEEDORES_MIN` minutos, 15 por omisión, dentro del horario), con dos consultas por almacén: el resumen por proveedor y el detalle de las OC de los últimos 30 días; en `esperadas` van solo las OC cuya edad no pasa de la ventana P90 del proveedor (`ventanas` de la sincronización; sin ventanas, 30 días), con hasta 3 productos cada una. Sirve para la búsqueda de empresa del chofer, la duración por tamaño del estimador y las llegadas probables de la TV.

**El turno** (en `nuevos`, `GET /api/v1/turnos` y los eventos) suma desde el corte 1.1: `proveedor_id`, `proveedor_nombre`, `empresa_texto`, `estado_cola`, `estimacion: {hora, delante, fuera_de_horario}`, `llamado_en`, `atencion_inicio`, `atencion_fin`, `salida`, `salida_origen` (`qr` o `wms`), `cancelado_por` (`chofer` o `wms`), `rec_lineas`, `rec_unidades` y `fotos_completas_en`.

---

### `POST /api/v1/usuarios` (corte 2, F1)

La copia completa de `WMS_Usuarios` **sin la contraseña**, que el WMS manda en el mismo disparador de proveedores (cada `TURNOS_PROVEEDORES_MIN`). El WMS sigue siendo el dueño de usuarios, roles y almacenes; el servicio guarda la copia en `id.usuario_wms`, y un usuario que deja de venir queda inactivo (pierde el bot, la mini app y sus funciones).

```json
{"generado": "2026-10-19T10:00:00Z", "usuarios": [{"id": "7", "nombre": "Encargado Uno", "almacenes": "101,102", "rol": "ALMACEN", "activo": true, "vistas": "recepcion,logistica", "correo": "…"}]}
```

Respuesta: `{"ok": true, "recibidos": 23, "nuevos": 0, "cambiados": 1, "desactivados": 0}`. Una lista con alguna clave `password` se rechaza con 400. Por el puente DRIVE va en `usuarios/usuarios.json`.

### `POST /api/v1/telegram/<secreto>` (corte 2, F1; solo producción)

El webhook del bot: Telegram manda aquí cada update cuando `TURNOS_TELEGRAM_MODO=webhook`. No lleva la clave de la API; lleva el secreto en la ruta y en la cabecera `X-Telegram-Bot-Api-Secret-Token` (`TURNOS_TELEGRAM_WEBHOOK_SECRETO`); cualquier otra cosa es 404. En desarrollo el bot lee por `getUpdates` y esta ruta no se usa. **El servicio es el único receptor de Telegram**: comandos y botones se procesan aquí; n8n solo envía.

## La mini app (`/app`, corte 2, F1)

| Ruta | Quién | Qué |
|---|---|---|
| `GET /app/` | sesión | (21/10) **«Para usted ahora»**: las tareas de la persona por urgencia (lo que tiene a medias, los avisos abiertos que recibió, cada uno con verbo, contexto y la pantalla que abre según `rutas.json`) y **«Hoy en el almacén»** (cola, recepciones de hoy, conteos, llegadas listas, diferencias abiertas, con cantidad); administración al final para el ADMIN. Con más de un almacén, el selector arriba; `?almacen=` se recuerda en la cookie `alm_app` (12 h) |
| `POST /app/sesion` `{init_data}` | la página dentro de Telegram | verifica la firma de `initData` con el token del bot (24 h), exige vínculo activo, abre sesión de 12 h (cookie `sesion_app`, HttpOnly, SameSite=Lax, ruta `/app`). También vale la cabecera `X-Init-Data` en cada petición |
| `GET /app/pc/<token>` | el enlace que manda el bot con `/pc` | un solo uso, 10 minutos; abre sesión de PC de 12 h |
| `GET /app/dev` | solo desde `127.0.0.1` y con `TURNOS_DEV_USUARIO` | sesión de desarrollo como ese usuario; en cualquier otro caso 404 |
| `GET /app/salir` | sesión | cierra la sesión |
| `GET /app/yo` | sesión | el perfil (rol, almacenes, funciones, Telegram) y la sesión, en JSON |
| `GET /app/vinculos` · `POST …/codigo`, `…/desvincular`, `…/funcion` | ADMIN | códigos de vinculación (6 dígitos, 15 min, un uso), desvincular, asignar o quitar funciones (`auditor`, `aprobador_ajustes`, `compras`, `contabilidad`) con sus almacenes. Los formularios llevan el token `csrf` de la sesión |
| `GET /app/cola?almacen=` (F2) | ALMACEN del almacén, ADMIN | la cola del almacén (en espera y en atención, hoy y ayer) con «Atender», «Seguir» o «Ver»; si el almacén está en modo `wms` solo se ve |
| `POST /app/turno/<id>/atender`, `…/soltar`, `…/rechazar` (`nota`), `…/cancelar` (`motivo`) (F2) | quien atiende, o ADMIN | las mismas transiciones que `turnosTransicion` del WMS; cada una deja su copia `turno.estado`; rechazar avisa a Compras por correo (`turno.rechazado`) |
| `GET /app/turno/<id>` (F2) | sesión con el almacén | el turno: fotos, proveedor (el del turno, o búsqueda `?q=`/`?proveedor=`), los productos pendientes del proveedor por las dos vías dentro de la ventana P90 (`?desde=` para ir un mes más atrás), no esperados, «Crear REC», otras salidas |
| `POST /app/turno/<id>/rec` (`proveedor_id`, `marcados[]`, `no_esperados`, `desde`) (F2) | quien atiende | crea la REC (`REC-yyyyMMdd-HHmm-NNN`), la copia `rec.crear`, el evento «atendido» del turno; una factura repetida del mismo RNC se rechaza nombrando la REC |
| `POST /app/turno/<id>/viaje` (`viaje_id`, o vacío para «ninguno») (C9, 29/10) | quien atiende, o ADMIN | cambia qué viaje avisado cumple el turno antes de crear la REC: el que tenía vuelve a «en camino»; el elegido queda «llegó» con `ligado_por` = quien decidió. `GET /app/turno/<id>` trae el viaje ligado, las alternativas en camino del proveedor (`alternativas`) y lo que el chofer declaró en la puerta (`ocs_declaradas`, `sin_oc_declarada`) |
| `GET /app/recepcion/<rec_id>` (21/10; `GET /app/rec/<id>` redirige a ella) · `POST /app/rec/<id>/foto` (multipart `foto`, `uso`) · `POST …/cancelar` (`motivo`) · `GET …/foto/<foto_id>` (F2) | sesión con el almacén; cambios solo ALMACEN/ADMIN | la REC con sus líneas (vino / no vino / no esperado) y sus fotos nuevas; cada foto deja `rec.fotos`, cancelar deja `rec.cancelar` |
| `GET /app/recepciones` (21/10) | sesión con el almacén | las recepciones de hoy y las que siguen abiertas en el almacén recordado, cada una con su ficha |
| `GET /app/productos?q=` (F2) | sesión | masters activos del SIC por nombre o código (3 letras o más), para los no esperados |
| `GET /app/turno/<id>/foto/<foto_id>` (F2) | sesión con el almacén | una foto del turno |
| `GET /app/conteos?almacen=` (F3) | ALMACEN del almacén, ADMIN | los conteos de existencia y recuentos por tomar o en curso |
| `GET /app/conteo/<id>` (F3) | sesión con el almacén | el conteo: por tomar («Tomar»), tomado («Iniciar conteo», «Soltar»), iniciado (la captura a ciegas por master y presentaciones, «Guardar avance», «Finalizar conteo») o su resultado |
| `GET /app/diferencias?almacen=` (F4) | ALMACEN del almacén, ADMIN | las diferencias que alguien tiene que mover: por decidir, con ajuste por aprobar o sin referencia, en investigación o vencidas |
| `GET /app/diferencia/<dif_id>` (F4) | sesión con el almacén | físico, sistema, diferencia y RD$; el motivo (catálogo `rec.motivo_diferencia`) y la salida; el ajuste con su estado; la investigación con su vencimiento |
| `POST /app/diferencia/<dif_id>/decidir` (`motivo_id`, `salida`, `texto`, `referencia`) (F4) | ALMACEN del almacén (`decidir_diferencia`) | motivo obligatorio (OTRO con texto ≥ 10); «ajuste» no vale si el motivo exige investigación; hasta el tope (`conteos.json`, RD$ 5,000) el encargado lo aprueba y, con la referencia, queda Ajustada; más del tope queda propuesto para gerencia; «investigación» nace con 3 días hábiles |
| `POST /app/ajuste/<id>/aprobar`, `…/rechazar` (`motivo`) (F4) | GERENCIA o función `aprobador_ajustes` | aprobado → quien decidió recibe «falta la referencia»; rechazado → la diferencia vuelve a Persistente y se vuelve a avisar |
| `POST /app/ajuste/<id>/referencia` (`referencia`) (F4) | quien decidió, un ALMACEN del almacén o ADMIN | la referencia del SIC (forma de documento): la diferencia queda Ajustada |
| `POST /app/investigacion/<id>/tomar`, `…/cerrar` (`hallazgo`, `accion` ajuste/traslado/nada, `referencia`) (F4) | función `auditor` | tomar la asigna; cerrar con hallazgo (≥ 10) y acción; con «ajuste» nace el ajuste con las mismas reglas del tope |
| `GET /app/llegadas?almacen=` (F5) | ALMACEN del almacén, ADMIN | las REC por recibir, con su bloqueo si el conteo de existencia no terminó |
| `GET /app/llegada/<rec_id>` · `POST …/guardar`, `…/confirmar` (multipart: `r_<master>`, `a_<master>`, `foto_<master>`, `nota`, `conduce`, y desde el 21/10 `s_<master>` = `bonificacion` / `devuelto` por cada producto que llegó de más; `POST …/resumen` devuelve lo que la única confirmación muestra: sin contar, sin foto, faltantes (sin cantidad), sobrantes (con cantidad), si hace falta el conduce y si ya hay uno, ceros) (F5) | ALMACEN del almacén (`llegada`) | bloqueada hasta que el último conteo de la cadena esté Finalizado, Cerrado con ajuste, En investigación o Cerrado; la captura es a ciegas (sin esperado ni factura); guardar pone la REC en «Llegada en curso»; confirmar exige todo contado, foto por avería y conduce si no es completa; el servicio compara con lo esperado y decide completa / incompleta / con sobrante (si el encargado marcó otra cosa, le dice en qué renglones no cuadra); la REC queda «Recibida», lo recibido se reparte por OC y viaja al WMS |
| `POST /app/rec/<rec_id>/sobrante` (`decision` aceptar/devolver, `nota`) (F5) | COMPRAS o función `compras` | la decisión sobre un sobrante retenido de una REC anterior al 21/10; desde entonces lo que llega de más lo decide el almacén en la puerta y esta ruta lo rechaza |
| `POST /app/linea/<linea_id>/autorizar` (`decision` autorizado/rechazado, `nota`) (F5) | COMPRAS o función `compras` | autoriza o rechaza un no esperado retenido |
| `POST /app/conteo/<id>/tomar`, `…/soltar`, `…/iniciar`, `…/guardar`, `…/finalizar` (F3) | quien lo tiene (ALMACEN del almacén; el recuento, otra persona que quien contó) | las transiciones de 3.2; iniciar toma la foto del SIC una sola vez (copia `conteo.foto_sic`); guardar no copia nada; finalizar evalúa con el umbral de `conteos.json`, cierra las menores, deja las mayores a recuento (nace el RCT para otra persona, copia `rct.crear`) y copia `conteo.capturado` |

Sin sesión, las páginas devuelven 401 con la pantalla «Entrar» (que dentro de Telegram manda `initData` sola) y las peticiones JSON `{"error": {"codigo": "sin_sesion"}}`. Un 403 es «No tiene permiso».

**Avisos de F2:** `turno.nuevo` a los ALMACEN del almacén al registrarse un turno (con el botón **Atender** si el almacén está en `miniapp`; el botón toma el turno y manda un enlace de un solo uso `/app/pc/<token>?ir=/app/turno/<id>` que abre la mini app en ese turno); el aviso se cierra y se edita cuando alguien lo toma, cuando el WMS lo atiende (modo `wms`), cuando se suelta, se rechaza, se cancela o el chofer se va. `turno.rechazado` va por correo a `COMPRAS` y a la función `compras`.

**Avisos de F3:** `conteo.asignar` a los ALMACEN del almacén al nacer la REC («Conteo de existencia · 101 · PLASTIFAR · n productos», botón **Tomar** → toma el conteo y manda el enlace de un solo uso a `/app/conteo/<id>`; el mensaje de los demás se edita «lo tomó X a las hh:mm»; recordatorio a los 10 min y escalamiento al ADMIN a los 30); `conteo.recuento` a los ALMACEN menos quien contó; `diferencia.menor_acumulada` a la función `auditor` cuando un master junta RD$ 200 de menores en 30 días en un almacén (un aviso abierto a la vez por master).

**Avisos de F4:** `diferencia.decidir` (a quien hizo el recuento y al ADMIN; botón Decidir → enlace a la mini app), `ajuste.aprobar` (GERENCIA y función `aprobador_ajustes`; **Aprobar** aprueba desde el bot, **Rechazar** lleva a la mini app porque pide motivo), `ajuste.referencia` (a quien decidió; Registrar referencia → mini app), `investigacion.asignada` (función `auditor`; **Tomar** la toma desde el bot), `investigacion.vence` (el día hábil anterior al vencimiento al auditor; al vencer, al auditor y a `aprobador_ajustes`; la diferencia queda Vencida y sigue abierta). Los vencimientos los revisa el hilo de tareas cada hora.

**Avisos de F5:** `llegada.lista` al encargado que atendió el turno cuando el conteo de existencia terminó (botón Contar llegada → mini app; recordatorio 20 min, escalamiento al ADMIN a la hora); `no_esperado.autorizar` a COMPRAS y a la función `compras` al crear la REC (**Autorizar** vale desde el bot; **Rechazar** pide motivo en la mini app); `entrega.incompleta` a Compras por correo (informativo); `entrega.sobrante` a Compras (desde el 21/10 informativo, botón Ver: el almacén ya decidió en la puerta si lo que llegó de más es bonificación, que entra y Compras registra como oferta, o no se recibe y vuelve en el camión con conduce). Los eventos informativos (`"informativo": true` en `avisos.json`) se cierran solos cuando salió su último aviso. Las REC recibidas siguen reservando la OC por lo recibido durante 30 días (plan 4.5); la entrada al ERP la pone Compras en el WMS y el servicio no la ve todavía (corte 3).

**F6 (20/10/2026): el resumen diario y la salida n8n.** El evento `resumen.diario` nace a la hora de `avisos.json` (`resumen_diario_hora`, 18:30) una vez por día (meta `resumen_diario_ultimo`; los días sin recepción de `almacenes.json` solo si hubo actividad): por **correo** a las funciones `compras` y `contabilidad` y al rol FINANZAS, por **Telegram** a la función `aprobador_ajustes` y al rol GERENCIA. Texto corto (un almacén por renglón: turnos, REC, conteos, diferencias, recibidas, no esperados; y «Abierto: …») y un HTML propio para el correo (`av.aviso.html`, columna nueva del script `007_resumen.sql`); en desarrollo el correo queda en `turnos/datos/salida/correo_*.html` y además `resumen_<fecha>.html`. **El paquete a n8n** (`salidas.SalidaN8n`): `{tipo: enviar|editar, aviso_id, evento_id, evento, canal: telegram|correo, destinatario: {telegram_id}|{correo}, texto, html, botones: [{texto, accion, datos, url}], mensaje_id}` con la cabecera `X-Turnos-Token`; n8n responde `{ok, mensaje_id}` (401/403/400 o `{ok:false, definitivo:true}` = fallo definitivo; lo demás se reintenta). El flujo está en `turnos/n8n/avisos_recepcion.json` (README al lado) y se prueba con `node turnos/n8n/probar_flujo.js`.

**F7 (20/10/2026): el WMS en solo lectura, la cola retirada y las pantallas de trabajo.** `GET /app/captura.js` (público) sirve el módulo de la captura a ciegas. `POST /app/conteo/<id>/guardar` y `POST /app/llegada/<rec>/guardar` con la cabecera `X-Requested-With: fetch` guardan **una línea** y responden JSON: `{ok, guardadas: [master…], contados, total, ceros: [master…], estado}` o `{ok: false, error}` con 400; sin la cabecera siguen redirigiendo. Las páginas de captura marcan cada producto con `data-producto data-m data-estado (sin_contar|guardado|cero) data-contado data-cero`; nada de eso mira el esperado ni el stock. `POST /app/turno/<id>/salida` («Camión salió» desde la mini app, solo con el almacén en `miniapp`) registra la salida con `salida_origen = miniapp` y deja el cambio `salida` de siempre para el WMS. La cola (`GET /app/cola`) trae `patio` (atendidos sin salida). `?tema=oscuro|claro` fuerza el tema (las capturas y las pruebas); dentro de Telegram manda `themeParams`. **En el WMS:** `turnosCola` devuelve `delServicio: {espera, atencion, patio}` y, con el almacén en `miniapp`, **no lista** los turnos del servicio (ni en patio); `turnoSalida` los rechaza; `obtenerMisConteos` y `getRecepcionesPendientesLogistica` traen `servicio: true` para las REC (y recuentos) del servicio, que se abren en solo lectura con la insignia «mini app»; la raíz se resuelve con `turnosRaizServicio(conteoId, mapa, filasHeader)` (Turnos_Logica.js).

**Navegación (21/10).** Toda pantalla sale con su dirección «atrás» (`pagina()` en `miniapp.py`; solo el inicio no la lleva): fuera de Telegram es la flecha de la cabecera, dentro el BackButton nativo va a esa dirección (no al historial): tarea → ficha → inicio; las listas → inicio; el turno → la cola. `turnos/plantillas/app/rutas.json` es la única fuente de qué pantalla abre cada botón del bot (`acciones`) y cada evento (`eventos`); `servicio.py` arma con él los enlaces de un solo uso (`/app/pc/<token>?ir=…`) y `banco_render.js` y `banco_navegacion.py` comprueban que cada pantalla es una ruta GET y que todos los botones y eventos están. Las pantallas de tarea llevan el contexto arriba (turno · proveedor · paso), la tarea en medio, una acción principal y lo secundario (fotos, cancelar, soltar) en «Más acciones». `POST /app/turno/<id>/salida` acepta `volver` (dentro de `/app`) para regresar a la ficha.

**El bot** (`/start`, `/start v_<código>`, `/vincular <código>`, `/pendientes`, `/pc`, `/ayuda`) y los botones de los avisos (`accion:datos` en `callback_data`, siempre con `answerCallbackQuery`) no son rutas HTTP del servicio: llegan por `getUpdates` o por el webhook de arriba.

## Cómo lo usa el WMS: entrega única

En `Controller_Turnos.js`, `turnosRecoger()` corre cada minuto dentro de `TURNOS_HORARIO`:

1. `GET /api/v1/turnos?estado=nuevo&limite=20`.
2. Por cada turno:
   - si ya hay una fila con ese `ServicioID`, solo confirma;
   - si no, baja las fotos y verifica su sha256;
   - las guarda en Drive, sin enlace público;
   - vuelve a buscar el `ServicioID`, ahora dentro del bloqueo, y escribe la fila con `TurnoID = Utilities.getUuid()`.
3. `POST …/confirmar` con ese `TurnoID`.

Qué pasa si algo falla:
- **Falla una foto:** no se escribe nada y no se confirma; el turno se reintenta al minuto siguiente.
- **Falla la confirmación:** la fila ya existe, así que la vuelta siguiente solo reconfirma.

En ningún caso hay dos filas para el mismo turno.

## Transporte DRIVE (solo pruebas)

Con `TURNOS_TRANSPORTE = DRIVE`, el WMS no llama a la API: lee una carpeta que llena `turnos/puente.py`.

**Contenido de la carpeta:**

| Ruta | Qué es | Quién la escribe |
|---|---|---|
| `pendientes/<id>.json` | El turno, con la misma forma de arriba | El puente |
| `fotos/<id>_<foto_id>.<ext>` | Las fotos | El puente |
| `confirmados/<id>.json` | `{"wms_id": …, "fotos_pendientes": [...]}`; se reescribe al completar fotos | El WMS |
| `hecho/<id>.json` | Las confirmaciones que el puente ya pasó al servicio | El puente |
| `eventos/<uuid>.json` | Un evento del WMS (corte 1.1) | El WMS; el puente lo aplica y lo borra |
| `estado/cola.json` | El estado de la cola, cada vuelta | El WMS |
| `estado/avisos.json`, `estado/cursor.json` | Los avisos de parámetros; hasta qué cambio exportó el puente | El puente |
| `cambios/<seq>.json` | La salida por QR y «me voy» | El puente; el WMS lo aplica y lo tira |
| `proveedores/<almacén>.json` | La lista de proveedores con OC abierta | El WMS |
| `usuarios/usuarios.json` | `WMS_Usuarios` sin contraseña (corte 2, F1) | El WMS |
| `copias/<seq>.json` | Una copia del servicio (`rec.crear`, `turno.estado`, `rec.cancelar`, `rec.fotos`; corte 2, F2) | El puente; el WMS la aplica |
| `estado/copias.json` | `{"aplicadas": [seq, …]}`, el acuse del WMS; el puente marca y retira los archivos | El WMS |
| `fotos/rec_<rec_id>_<foto_id>.<ext>` | Las fotos nuevas de una REC del servicio | El puente |
| `estado/cola.json` (corte 2) | trae además `recs_abiertas`; `estado/avisos.json` trae además `atencion` y, desde el 30/10, `base_url` (la dirección del servicio) | El WMS / el puente |

El WMS solo acepta este transporte en el libro del clon. En cualquier otro libro, producción incluida, la recogida sale con error y no lee nada.
