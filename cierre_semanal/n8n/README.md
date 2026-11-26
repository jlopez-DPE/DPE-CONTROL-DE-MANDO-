# n8n · el bot de auditoría (etapa 6, F3)

`avisos_auditoria.json` **solo entrega** lo que decide la PC (`cierre_semanal/bot_auditoria.py`) y guarda los toques de [Revisado]. No decide, no recuerda y no escala.

## Un bot, un disparador (decisión del 11/11/2026)

El bot de auditoría **es el mismo «Cierre Diario DPE»**. Telegram le entrega las novedades de un bot a **un solo** flujo, y ese flujo ya existe: es el del cierre, el que contesta los botones del paquete.

Por eso `avisos_auditoria.json` **no es un flujo aparte y no trae disparador de Telegram**: son 11 nodos que se **pegan dentro del flujo del cierre**.

- **No se importa como flujo propio con un disparador de Telegram.** Al activarlo le quitaría el bot al flujo del cierre y los botones del paquete dejarían de contestar.
- **Lo que separa las dos cosas es el prefijo del botón.** Todo botón de auditoría sale con `callback_data` que empieza por `aud:` ([Revisado] es `aud:revisado:<hallazgo>`). Los del paquete del cierre no empiezan así.
- **La rama del cierre no cambia.** Entre el disparador y su primer nodo va el filtro «Solo lo del cierre», que deja pasar todo tal cual menos lo que empieza por `aud:`.

```
                                      ┌─► Auditoría · Revisado o /start ─► Auditoría · contestar el toque
Telegram (el disparador que ya hay) ──┤
                                      └─► Solo lo del cierre ─► [el primer nodo de la rama del paquete, como está hoy]

Auditoría · webhook de la PC ─► validar token y armar ─► … (no depende del disparador)
```

## Lo que hace

**Desde la PC** (`POST <webhook>` con la cabecera `X-Cierre-Token`):

| `tipo` | Qué hace | Qué devuelve |
|---|---|---|
| `enviar` | `sendMessage` | `{ok, mensaje_id}` |
| `editar` | `editMessageText` (sin botones) | `{ok, mensaje_id}` |
| `borrar` | `deleteMessage` | `{ok, mensaje_id}` |
| `buzon` | Entrega los toques de [Revisado] y vacía el buzón | `{ok, revisados: [{hallazgo_id, usuario, chat, ts}]}` |

- Los botones: con `url`, un enlace ([Ver la recepción], [Abrir en el WMS]); si no, `callback_data = aud:accion:datos`. La PC manda `{accion, datos}` y el prefijo `aud:` lo pone el flujo.
- `suena: false` → `disable_notification`.
- Sin vista previa de enlaces (`disable_web_page_preview`): desde F4, el cierre diario de control lleva el enlace de cada bandera dentro del texto. Los informes (cierre diario, semana y mes) usan este mismo `enviar`; no se editan ni se borran después.
- Token o chat malo: 401.

**Desde Telegram** (el disparador del flujo del cierre):

| Llega | Quién lo contesta |
|---|---|
| Un botón del paquete del cierre (compras, ventas, «Más», un almacén…) | La rama del cierre, como hoy. Auditoría no lo toca |
| [Revisado] (`aud:revisado:<hallazgo>`) | Auditoría: queda en el buzón y contesta «Anotado». No llega a la rama del cierre |
| Otro botón `aud:` que el flujo no conoce | Auditoría contesta «Ese botón ya no está en uso». No llega a la rama del cierre |
| `/start` | Los dos: la rama del cierre hace lo de siempre y auditoría contesta con el número de chat, para el alta en `destinatarios.json` |
| Texto suelto | La rama del cierre, como hoy |

- **El buzón** vive en los datos del flujo con su propia llave (`aud_buzon`): no toca lo que el flujo del cierre guarda ahí (el paquete, la página de cada chat). La PC lo recoge en cada vuelta: el hecho queda «Justificada» con quién lo revisó, y el mensaje se edita a «✓ revisado por … · hh:mm».

## Qué hay que hacer en n8n

1. **Guardar una copia del flujo del cierre** antes de tocarlo: abrirlo → menú de los tres puntos → **Download**.
2. **Pegar los nodos:** abrir `avisos_auditoria.json` con el Bloc de notas, copiar todo, y en el flujo del cierre hacer clic en el lienzo vacío y pegar (Ctrl+V). Aparecen 11 nodos, abajo. No usar «Import from file» sobre un flujo nuevo.
3. **Cablear el disparador** (son tres conexiones, a mano):
   - borrar la flecha que hoy sale del disparador de Telegram hacia el primer nodo de la rama del paquete (el que busca la sección);
   - disparador → **«Solo lo del cierre»** → ese mismo primer nodo;
   - disparador → **«Auditoría · Revisado o /start»**.
4. **El disparador** tiene que recibir `message` y `callback_query` (hoy ya recibe los botones; `message` hace falta para `/start`). Si la rama del cierre lee el disparador por su nombre, sigue funcionando: el disparador no cambia.
5. **Variables del servidor de n8n**, nunca en el flujo ni en el chat:
   - `N8N_AUDITORIA_TOKEN`: el mismo valor que `N8N_AUDITORIA_TOKEN` del `.env` de la raíz;
   - `AUDITORIA_BOT_TOKEN`: el token del bot «Cierre Diario DPE» (el mismo de la credencial de Telegram del flujo).
   - Los nodos las leen con `$env.…`. Si ese n8n no deja leer el entorno desde los nodos y usa «Variables», se cambia `$env.` por `$vars.` en los tres nodos que las usan.
6. **Guardar** y dejar el flujo activo. Copiar la URL de producción de «Auditoría · webhook de la PC» a `N8N_AUDITORIA_WEBHOOK` del `.env` de la raíz.
7. **Probar los dos botones** antes de prender el bot:
   - tocar un botón de un paquete del cierre: contesta como siempre;
   - mandar `/start` al bot: contesta con el número de chat;
   - en la PC, `python cierre_semanal/bot_auditoria.py --seco` muestra lo que mandaría sin mandar nada.
8. **El buzón** solo guarda en las ejecuciones del flujo activo, no en las de prueba del editor.

En la PC el bot nace **apagado** (`ctl.parametro auditoria.bot_activo = 0`): cada vuelta del ciclo dice lo que mandaría, sin mandar nada. Se prende con el visto bueno y la marcha blanca (`auditoria.marcha_blanca_hasta`): hasta esa fecha, todo va solo al Admin. Prendido y sin `N8N_AUDITORIA_WEBHOOK`, el bot no arranca y lo dice (código 78).

**Lo que no pude ver desde aquí:** el flujo del cierre no está en el repositorio. No sé el nombre de su primer nodo ni qué hace con un botón que no conoce; por eso el filtro lo protege de los `aud:` en vez de confiar en que los ignore. Con una exportación de ese flujo (Download) se arma un solo archivo con las dos cosas y se prueba con su código de verdad.

## El código de los nodos

Vive legible en tres archivos y `armar_auditoria.js` lo mete en el JSON:

```
node cierre_semanal/n8n/armar_auditoria.js
```

`auditoria_validar.js` (lo que manda la PC), `auditoria_toque.js` ([Revisado] y `/start`) y `auditoria_filtro.js` («Solo lo del cierre»). Después de tocar cualquiera hay que volver a armar: la prueba falla si el JSON no está al día.

## Probarlo aquí

```
node cierre_semanal/n8n/probar_flujo_auditoria.js
```

- Corre los tres nodos Code tal cual, con un `$getWorkflowStaticData` de mentira, y revisa la forma del flujo.
- **Los dos tipos de botón**, con los nodos cableados como quedan en n8n (`armarIntegrado`): 13 botones del paquete llegan a la rama del cierre tal cual y auditoría no los toca; los `aud:` no llegan a la rama del cierre; `/start` llega a los dos lados; y lo que el flujo del cierre guarda en sus datos queda intacto.
- `banco_flujo_auditoria.py` lo corre dentro de la regresión del cierre.
- Lo que no se puede probar aquí (Telegram de verdad, los datos estáticos de n8n y la rama del cierre de verdad) se verifica al pegarlo, con el paso 7.

---

# n8n · la salud: el latido, el silencio y el cierre (etapa 6, F5)

`salud_recepcion.json`. n8n no puede entrar a la PC, así que la PC empuja: cada 5 minutos `vigilante_salud.py` le manda el latido, y n8n avisa por el bot de auditoría al Admin y a la lista de fallas.

## Lo que hace

| Pasa | n8n hace |
|---|---|
| Una alerta del servicio aparece en **2 latidos seguidos** | Un mensaje **con sonido** a cada destino: «🔴 Falla en recepción · … · desde las 10:05» |
| La misma alerta sigue abierta | Nada: no se repite cada 5 minutos |
| La alerta falta en **2 latidos seguidos** | Edita el mismo mensaje: «✓ resuelto · 10:20 · duró 15 min» |
| Una alerta de un solo latido | Nada |
| Sin latido por más de **15 minutos** dentro del horario (L–V, 09:00–17:00 mientras el servicio esté en la laptop; 07:00–19:00 en el servidor) | «🔴 Sin señal de recepción · El servicio no responde o la PC está apagada». Al volver el latido, lo edita con cuánto duró |
| La última vuelta completa del cierre tiene más de **45 minutos**, o la corta más de **20**, en su horario | «🔴 El cierre no está corriendo · la última vuelta completa terminó a las 09:58 (hace 52 min)» |
| La última vuelta completa terminó con error | «🔴 El cierre terminó con error · … salió con código 1» |

- **La misma alerta con otros números es la misma** («Telegram sin señal desde hace 12 min» y «… 17 min»).
- **Nada de lo que sale lleva direcciones, claves ni el detalle de un error.** La PC ya lo limpia antes de mandar; el flujo lo vuelve a limpiar.
- **Fines de semana y feriados:** el latido dice si hoy es hábil y cuál es el próximo día hábil. Los días de en medio no se vigilan.
- **La PC que acaba de encender:** el cierre no se juzga hasta que lleve mandando latidos, sin cortes, el mismo tiempo de su tope.
- **La vuelta corta que nunca corrió** (su tarea sin programar) no se vigila.

## El latido

`POST <webhook>` con la cabecera `X-Cierre-Token`. El cuerpo, y nada más:

```json
{"ok": true, "alertas": [], "hora": "2026-11-10T16:08:31-04:00",
 "cierre": {"completa": "2026-11-10T16:01:41-04:00", "corta": "2026-11-10T16:09:45-04:00", "completa_codigo": 0},
 "destinos": ["<chat>", "<chat>"], "habil": true, "proximo_habil": "2026-11-11"}
```

- `destinos` son los chats del Admin y de la lista de fallas de `destinatarios.json`. El flujo recuerda la última lista: si la PC se apaga, sabe a quién avisar. `destinos_respaldo`, en «Parámetros», es para cuando nunca llegó ninguna.
- Con el token malo, o sin `N8N_SALUD_TOKEN` en n8n, contesta 401 y no guarda nada.

## Los dos modos: un solo parámetro

En el nodo **«Parámetros»**, `modo`:

- **`empujado`** (hoy): la PC manda el latido. El reloj del flujo (cada 5 minutos) solo mira si hay silencio.
- **`directo`**: el reloj consulta `url_salud` con la clave `RECEPCION_API_CLAVE` de n8n. Es para cuando el servicio esté en un servidor que n8n alcance. El latido de la PC, si sigue llegando, solo aporta las horas del cierre y a quién avisar.

Cambiar de modo es cambiar esa palabra (y poner `url_salud`). En el mismo nodo están el horario, los 15 minutos de silencio, los 2 latidos y los topes del cierre. Los mismos valores están en `cierre_semanal/juez_salud.py`, para el modo local.

## Importarlo

En orden (26/11/2026). Lo que es de n8n lo hace quien lo administra; ningún valor va en el flujo ni en el chat.

0. **Inventar el token del latido:** una clave larga al azar. Va igual en dos lugares: en n8n (paso 2) y en el `.env` de la PC (paso 3).
1. n8n → **Workflows → Import from file** → `salud_recepcion.json`.
2. **Variables del servidor de n8n** (su entorno; hay que reiniciar n8n para que las lea):
   - `N8N_SALUD_TOKEN`: el token del paso 0;
   - `AUDITORIA_BOT_TOKEN`: el token del bot «Cierre Diario DPE», el mismo que ya usa el flujo del cierre (el flujo de salud solo manda y edita: no tiene disparador de Telegram y no le quita el suyo a nadie);
   - `RECEPCION_API_CLAVE`: solo para el modo directo; hoy no hace falta.
   - Los nodos las leen con `$env.…`. Si ese n8n no deja leer el entorno desde los nodos y usa «Variables», se crean ahí y se cambia `$env.` por `$vars.` en los tres nodos que las usan.
3. **Activar el flujo** y copiar la URL de producción del nodo «Latido de la PC» (termina en `/webhook/salud-recepcion`). En el `.env` de la raíz de la PC van **dos variables**: `N8N_SALUD_WEBHOOK` (esa URL) y `N8N_SALUD_TOKEN` (el token del paso 0).
4. **Lo que recuerda** (las alertas abiertas, los ID de sus mensajes, el último latido) vive en los datos del flujo y solo se guarda en las ejecuciones del flujo activo, no en las de prueba del editor.
5. **A quién avisa:** `cierre_semanal/parametros/destinatarios.json` (se copia de `destinatarios.ejemplo.json`; no se versiona) con el Admin o la lista de fallas. Sin él, el latido sale con cero destinos y el flujo no tiene a quién escribirle.
6. En la PC, como administrador: `programar_latido.ps1` registra **solo** «Cierre semanal - latido» (sin sesión iniciada, al iniciar el sistema y cada 5 minutos). Antes comprueba las dos variables del `.env`, que haya a quién avisar y que un latido de prueba llegue; si falta algo, lo dice y no registra nada.
   - `programar_tareas.ps1` registra todas las tareas del cierre, también «Cierre semanal - vuelta corta», que no debe correr mientras la recepción del servicio esté en pausa.
   - **Con la recepción en pausa** (`recepcion.reglas_activas` distinto de 1) el latido no le pregunta al servicio ni lo reporta como falla (25/11/2026): sale con `ok` y sin alertas, y sigue llevando las horas del cierre.

## El código de los nodos

Vive legible en cuatro archivos y `armar_salud.js` lo mete en el JSON:

```
node cierre_semanal/n8n/armar_salud.js
```

`salud_parametros.js`, `salud_juzgar.js` (el juicio), `salud_mensajes.js` y `salud_anotar.js`. Después de tocar cualquiera hay que volver a armar: la prueba falla si el JSON no está al día.

## Probarlo aquí

```
node cierre_semanal/n8n/probar_salud.js
```

- Corre los nodos Code tal cual, con un reloj de mentira, sobre los 24 casos de `casos_salud.json`: ok, alerta, alerta resuelta, silencio, silencio fuera de horario, vuelve, la misma alerta tres veces seguidas, una alerta de un solo latido, el cierre parado y los bordes.
- `banco_vigilante_salud.py` lo corre dentro de la regresión y compara, paso a paso, lo que decide el flujo con lo que decide `juez_salud.py` (el mismo juicio en Python).
- **Sin el flujo:** `python cierre_semanal/vigilante_salud.py --sin-n8n` juzga en la PC y manda por el bot de auditoría a la lista de fallas. El silencio no se ve desde ahí: una PC apagada no se vigila a sí misma.
