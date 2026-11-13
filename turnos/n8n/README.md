# n8n · el flujo de entrega de avisos (corte 2, F6)

`avisos_recepcion.json` es el flujo que **solo entrega** lo que el servicio de recepción decide: recibe un paquete por webhook, lo manda por Telegram o por correo y **responde con el ID del mensaje**. No tiene Telegram Trigger, no espera, no recuerda, no escala: todo eso vive en el servicio (`eventos.py`, `avisos.json`). Es el ajuste 1 y 2 del visto bueno del 16/10/2026.

En esta PC no hay n8n: el servicio usa la salida directa (`TURNOS_SALIDA=telegram`, correos a `turnos/datos/salida/`). El flujo se prueba aquí con `node turnos/n8n/probar_flujo.js`, que corre el nodo Code con los paquetes reales de `SalidaN8n`, y de verdad al importarlo en el servidor.

## El paquete que manda el servicio (`salidas.SalidaN8n`)

`POST <webhook>` con la cabecera `X-Turnos-Token: <TURNOS_N8N_TOKEN>` y este JSON:

```json
{"tipo": "enviar", "aviso_id": 12, "evento_id": "…", "evento": "conteo.asignar", "canal": "telegram",
 "destinatario": {"telegram_id": "5551"}, "texto": "<b>Conteo de existencia</b> · 101 · PLASTIFAR · 8 productos\nREC-…",
 "html": null, "botones": [{"texto": "Tomar", "accion": "tomar", "datos": "REC-…", "url": null}], "mensaje_id": null}
```

- `tipo`: `enviar` o `editar` (con `mensaje_id`, para «Lo tomó Pedro a las 10:45»).
- `canal`: `telegram` (`destinatario.telegram_id`) o `correo` (`destinatario.correo`, y `html` cuando el aviso trae su propio cuerpo, como el resumen diario).
- `botones`: cada uno va como `callback_data = accion:datos` (recortado a 64) o como enlace si trae `url`. Los toques los recibe **el bot del servicio**, no n8n.

Respuesta esperada por el servicio: `{"ok": true, "mensaje_id": "43"}`. Con `{"ok": false, "definitivo": true, …}` o un `401/403/400` el aviso queda fallido sin reintentos; con cualquier otro error (500, sin respuesta) el servicio reintenta con espera creciente.

## Importarlo en el servidor

1. n8n → **Workflows → Import from file** → `avisos_recepcion.json`.
2. Variables de entorno de n8n (nunca en el flujo ni en el chat):
   - `TURNOS_N8N_TOKEN`: el mismo valor que `TURNOS_N8N_TOKEN` en el `.env` del servicio;
   - `TURNOS_BOT_TOKEN`: el token del bot de producción (el mismo del servicio, que es quien recibe los botones);
   - `TURNOS_CORREO_DESDE`: el remitente de los correos.
3. Credencial **SMTP recepción** en el nodo «Correo» (el servidor de correo de la empresa).
4. Activar el flujo y copiar la URL de producción del webhook a `TURNOS_N8N_WEBHOOK` del servicio, con `TURNOS_SALIDA=n8n`.
5. Probar con un aviso real: un `/pendientes` desde el bot no pasa por n8n; un evento del proceso (por ejemplo, un turno nuevo con el almacén en `miniapp`) sí.

## Los nodos

`Webhook del servicio` → `Validar token y elegir canal` (Code) → `¿Token válido?` → `¿Lleva adjuntos?` (→ `Bajar adjuntos`, Code) → `¿Telegram o correo?` → `¿Documento?` → `Telegram (sendMessage / editMessageText / deleteMessage)` | `Telegram (sendDocument)` → `Responder con el ID del mensaje` | `Correo` → `Responder correo entregado` | `Rechazar (401)`.

El primer nodo Code es el que decide la forma, y es la misma que `salidas._botones_telegram`: arma el cuerpo de `sendMessage`, `editMessageText` (teclado vacío, para quitar los botones) o `deleteMessage`, o el correo (destinatario, asunto «Recepción · <evento>», HTML).

## Etapa 5 (02/11/2026): borrar, sonido y adjuntos

- `tipo: "borrar"` → `deleteMessage` (al atender, el mensaje se borra en los chats de los demás). Telegram solo lo permite 48 h; si contesta 400, el servicio manda un `editar` con la línea gris. Por eso los dos nodos de Telegram tienen **Never Error**: devuelven el cuerpo de Telegram aunque sea 400, y «Responder con el ID del mensaje» pasa `ok`, `error_code`, `description` y `definitivo` (400 y 403) al servicio.
- `suena: false` → `disable_notification: true`.
- E3 (02/11): los adjuntos también pueden ser la foto de la factura que el chofer tomó en la puerta (`/api/v1/turnos/<id>/fotos/<id>`) y el conduce de devolución en PDF (`/api/v1/recs/<rec>/documentos/<id>`); el nodo «Bajar adjuntos» no distingue: baja cada URL con la clave y la adjunta tal cual.
- `adjuntos: [{nombre, tipo, url}]`: el webhook no carga bytes. `Bajar adjuntos` pide cada URL al servicio con la cabecera `X-Turnos-Clave` (variable de n8n **`TURNOS_API_CLAVE`**, la misma del `.env` del servicio) y los deja como binarios `adj0`, `adj1`… (hasta 10). Con adjuntos, el Telegram sale como `sendDocument` (el texto de caption, el primer adjunto como documento) y el correo los lleva como archivos adjuntos. n8n tiene que alcanzar al servicio por la red local; si no, el aviso queda fallido con ese error y el servicio reintenta.
- Variables de n8n: `TURNOS_N8N_TOKEN`, `TURNOS_BOT_TOKEN`, `TURNOS_CORREO_DESDE` y, desde esta etapa, `TURNOS_API_CLAVE`.
- Aquí no hay n8n: `node turnos/n8n/probar_flujo.js` prueba el nodo Code y la forma del flujo; los nodos de adjuntos y `sendDocument` se verifican al importar el flujo en el servidor (es la única parte que no se puede probar en esta PC).
