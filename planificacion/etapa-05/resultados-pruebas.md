# Etapa 5 · Resultados de las pruebas

Rama `etapa-5`. Pruebas corridas en esta PC: Python 3.14.7 (`turnos\.venv`), Node v24, SQL Server Express 17 (`Recepcion_pruebas`, un prefijo por banco).

## E0 · El motor de avisos (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| El motor por rol: catálogo, dos líneas, borrado, edición gris, recordatorio que reemplaza, escalamiento con sonido, supresión, «le toca», horas hábiles, adjuntos, transición, resumen, n8n | `turnos\.venv\Scripts\python turnos\banco_avisos.py` | **en verde** (10 secciones) |
| El flujo de n8n (nodo Code y forma del flujo) | `node turnos\n8n\probar_flujo.js` | **en verde** (36 comprobaciones) |
| Los bancos de siempre, adaptados al motor nuevo: bot, identidad, conteos, llegada, navegación, diferencias, entradas, viajes, corte 1.1, mini app, turnos, atención, recepción, repositorio, citas, respaldo, estimador, recalibrar, migración | `turnos\.venv\Scripts\python turnos\banco_<x>.py` | **todos en verde** |
| WMS (sin cambios en E0) | `node --test pruebas_wms/` · `node turnos/banco_render.js` | **en verde** |

### Lo que cambió en los bancos de siempre (y por qué)

- **Textos**: los filtros por texto («Conteo de existencia», «Llegada lista», «Recuento», «Dice traer la OC») pasan a las dos líneas nuevas («Contar el estante de», «Contar lo que baja de», «Recontar N productos de», «OC …»).
- **Al atender**: ya no se editan todos los mensajes; se edita el de quien actuó y se borran los demás (`tg.borrados`, `rav.visibles(evento) == []`). El recordatorio no lleva el prefijo «Recordatorio ·»: reemplaza al anterior.
- **Transición**: `diferencia.decidir`, `ajuste.aprobar`, `ajuste.referencia`, `investigacion.*`, `diferencia.menor_acumulada` y `entrada.pendiente` son del bot de auditoría: en la transición le llegan solo al ADMIN con «(auditoría)», sin recordatorio ni escalamiento. Pedro, Rosa, Luis, Gloria y Carla ya no los reciben por este bot; el inicio de Carla no muestra «Registrar la entrada en el ERP».
- **`turno.nuevo`** ya no tiene recordatorio ni escalamiento durante el día.
- **`banco_bot`**: sus plazos de prueba siguen a `avisos.json` (escala a `encargado`, no al ADMIN); el `/pendientes` de Ana conserva su copia en el chat (la pide ella).

## E1 · Operativo: las reglas (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| Las reglas del almacén: «le toca», ¿quién cuenta el estante?, la llegada en dos pasos (terminar, reabrir, confirmar), el recuento sin sonido con escalamiento en horas hábiles, ¿ya salió el camión?, «Hoy en el 101», los turnos al cierre, permisos de encargado, supresión, líneas grises | `turnos\.venv\Scripts\python turnos\banco_e1.py` | **43 de 43** |
| Mensaje 8 al almacén y su cierre cuando se deciden todas | dentro de `banco_diferencias.py` | **en verde** |
| Los bancos de siempre | todos | **en verde** (abajo, lo que cambió) |

### Lo que cambió en los bancos de siempre (E1)

- **Pedro es encargado del 101** en `escenario_capturas`, `banco_conteos`, `banco_entradas`, `banco_llegada` y `banco_atencion`: confirma la llegada y marca la salida.
- **«Avisar al equipo»**: `banco_conteos` pide el aviso con `POST /app/recepcion/<rec>/estante` (antes salía solo al crear la REC) y espera el mensaje en Ana, no en Pedro (que lo pidió); la REC 4 y la REC 6 ya no nacen avisadas.
- **Quién decide** (D1): en `banco_diferencias` decide Ana con la función `auditor` en el 101 (Pedro, ALMACEN, ya no); Pedro sigue sin poder tomar investigaciones.
- **El mensaje 1** («Contar antes de que llegue», «Contar ahora» primero) en `banco_viajes` y `banco_conteos`.
- **Las líneas grises** («✓ Lo atiende usted · 10:00», «✓ Lo tomó usted») en `banco_atencion` y `banco_conteos`.
- **Lección del banco E1**: el teórico del estante suma lo recibido por REC sin entrada en el SIC (C9): el segundo camión del día se cuenta con lo que dejó el primero (540 y 330, no 50 y 30); las sesiones de la mini app caducan al saltar días en el reloj.

## E2 · Operativo: las pantallas y el ocultamiento (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| El ocultamiento: ninguna respuesta a Operativo trae lo esperado, el pendiente, el stock, el costo ni lo que llegó de más antes de confirmar; el encargado lo ve al confirmar; la oficina y el ADMIN siempre; recibida, todos | `turnos\.venv\Scripts\python turnos\banco_ocultamiento.py` | **26 de 26** |
| `captura.js` (un producto a la vez, anterior/siguiente, «¿Algo dañado?») con el DOM de mentira | `node turnos\banco_render.js` | **en verde** |
| Los bancos de siempre con las pantallas nuevas (02/11, última corrida): identidad 57, bot 37, avisos 115, E1 43, ocultamiento 26, conteos 156, llegada 77, navegación 124, diferencias 78, entradas 45, viajes 104, corte 1.1 86, mini app 42, turnos 77, atención 88, recepción 98, repositorio 26, citas 30, respaldo 14, estimador 60, recalibración 37, migración 14 | `turnos\.venv\Scripts\python turnos\banco_<x>.py` | **todos en verde** |
| WMS (sin cambios en E2; la prueba de atención con fechas relativas) | `node --test "pruebas_wms/*.test.js"` | **78 de 78** |

### Lo que cambió en los bancos de siempre (E2)

- **La ficha tiene 8 pasos** (la confirmación del encargado después de la llegada): `banco_navegacion` corre los índices y espera «confirmacion» pendiente u omitido.
- **El inicio corto**: solo 3 tareas (lo que Pedro tiene a medias); «Contar la llegada» queda en las listas («Y N más»); «Hoy en el 101» se comprueba por `data-equipo` (conteos por tomar + llegadas listas sin empezar) y `data-camiones` (en camino + en la puerta + en patio); ya no existen las tarjetas «Conteos por tomar o en curso», «Llegadas listas para contar» ni «Diferencias abiertas» (`banco_llegada`, `banco_diferencias`).
- **Las tarjetas de «a medias»** dicen el turno y el proveedor de su REC (`contexto_rec`), como las de los avisos.
- **La ficha pinta todos los pasos «actual»** (el camión listo y la diferencia abierta a la vez): el primero en grande, los demás como fila.

### Detalle de `banco_e1.py`

1. Usuarios: Santa y Pedro encargados; Ana y Otto del equipo; Carla de Compras.
2. «Atender» suena cuando le toca: A con el muelle libre suena; Ana lo atiende (su mensaje en gris, los demás borrados); B entra sin sonido; al crear la REC de A, a B le toca y el mismo mensaje vuelve a salir con sonido.
3. ¿Quién cuenta el estante?: «Lo cuento yo» toma sin mensaje; «Avisar al equipo» manda el mensaje 3 a los demás (no a quien lo pidió) y escala a los encargados a los 30 min.
4. La llegada en dos pasos: mensaje 4 a todos menos quien terminó el estante; al guardar la primera línea se retira; el resumen del equipo sin esperado ni sobrantes; terminar exige todo contado y la foto de cada avería (los dos reclamos juntos); «Llegada contada» y mensaje 5 a los encargados; Otto no confirma ni corrige; Pedro reabre, Otto corrige y vuelve a terminar; Pedro confirma con el conduce (incompleta); el encargado que cuenta confirma de una vez, sin mensaje 5.
5. ¿Ya salió el camión?: a los 31 min, a los encargados sin sonido; Otto no marca la salida; Pedro desde el bot; el chofer con su QR.
6. El recuento sin sonido, sin recordatorio, escala a las 24 h hábiles; «Hoy en el 101» a las 9:46 con el recuento pendiente, una vez por día, no el sábado.
7. Los turnos al cierre: a las 17:01 a los encargados con sonido; Otto no cancela; Santa cancela desde el bot (fin del día), el chofer lo ve; al día siguiente otro aviso que se cierra solo cuando la cola queda vacía.

### Detalle de `banco_avisos.py`

1. Dos líneas por destinatario: `mensajes.py`, `componer`, el almacén solo a quien no tiene exactamente esa puerta, prefijo y sufijo.
2. El catálogo entero (18 eventos del bot de recepción): a quién, sonido, recordatorio (borra y reenvía: un solo mensaje vivo por chat), escalamiento (con sonido y etiqueta, reemplaza el que tenían), canales (`etapa.llego` y `etapa.finalizada` también por correo), informativo, y al atender la edición gris de quien actuó y el borrado de los demás.
3. Más de 48 h: Telegram niega el borrado y queda la línea gris sin botones.
4. Supresión (`excluir`): quien terminó el paso en la mini app no recibe el siguiente, pero sí el escalamiento si es encargado.
5. «Le toca» (`reemitir`): el turno entra sin sonido; al liberarse el muelle, el mismo mensaje vuelve a salir abajo con sonido y el silencioso se borra.
6. Horas hábiles: viernes 11:00 + 24 h = martes (lunes feriado); sábado no cuenta; sin calendario, horas corridas.
7. Adjuntos: el conduce como documento por Telegram (caption, sin sonido); el correo con sus archivos al lado; las URL para n8n.
8. Transición: `diferencia.decidir` y `ajuste.aprobar` solo al ADMIN con «(auditoría)»; por correo no se transiciona; con `false` se registra y no sale nada.
9. El resumen diario: reglas puras; sobre la base, en la transición, solo al ADMIN por Telegram.
10. El flujo de n8n: 13 nodos y `probar_flujo.js`.

## E3 · Oficina: Compras y Contabilidad (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| La oficina: las reglas puras (costo por master, RD$ de lo faltante y lo averiado, lo que vuelve en el camión, las etapas, los camiones por etapa, quién ve el inicio de la oficina); «viene de camino» a la oficina siempre y al almacén solo con provisional (D11); «llegó» por Telegram y por correo con la foto de la factura adjunta; «Rechazar» desde el bot sin nota (D4) y el conduce que espera a que se cuente; «contando el estante» una sola vez; «recibiendo»; «finalizada» con el conduce de dos líneas (lo devuelto y el no esperado rechazado) como documento a Pedro y Carla, el costo de la OC en las líneas, el correo con RD$ 1,056.00 y 96.00 y cuatro adjuntos, la API y la mini app entregan el PDF; la ficha de oficina (etapas, Copiar, entrada en el SIC, por autorizar, productos con RD$, conduce, fotos; sin conteos ni diferencias; 403 al almacén); el inicio de la oficina (Por autorizar, camiones por etapa, el ADMIN con `?vista=oficina`); las excepciones solo a Compras; Gerencial en cero | `turnos\.venv\Scripts\python turnos\banco_oficina.py` | **66 de 66** |
| El motor con los adjuntos por canal y los informativos que no se atienden | `turnos\.venv\Scripts\python turnos\banco_avisos.py` | **115 de 115** (`probar_flujo.js` incluido) |
| Los bancos de siempre adaptados (abajo, lo que cambió): llegada, atención, viajes, navegación; y el resto sin cambios | `turnos\.venv\Scripts\python turnos\banco_<x>.py` | **todos en verde** (02/11, última corrida: identidad 57, bot 37, avisos 115, E1 43, ocultamiento 26, oficina 66, conteos 156, llegada 78, navegación 122, diferencias 78, entradas 45, viajes 104, corte 1.1 86, mini app 42, turnos 77, atención 89, recepción 98, repositorio 26, citas 30, respaldo 14, estimador 60, recalibración 37, migración 14) |
| WMS (sin cambios en E3) | `node --test "pruebas_wms/*.test.js"` · `node turnos/banco_render.js` | **78 de 78** · render en verde (17 pantallas, 11 rutas, 20 botones) |

### Lo que cambió en los bancos de siempre (E3)

- **`banco_llegada`**: el comentario del no esperado autorizado desde el bot dice «desde el bot»; Compras recibe por correo «llegó» (al registrarse el turno) y «recepción finalizada (incompleta)» con la REC para la Referencia (ya no «Entrega incompleta»); lo que llegó de más y no se recibió sale como «recepción finalizada · con sobrante» a Carla con [Ver] a la ficha de oficina y el conduce en PDF como documento a Pedro y Carla con los 20 VASO; la bonificación entra sin conduce; rechazar un no esperado ya no exige motivo (la nota es opcional) y dice que el conduce saldrá cuando se cuente cuánto llegó.
- **`banco_atencion`**: Carla (Compras) tiene Telegram; al registrarse un turno recibe «llegó al 101» por Telegram y por correo (tres avisos en vez de uno); «rechazado sin OC» es `etapa.excepcion` por Telegram (informativo), no un correo; en el 202 (modo wms) se filtra el mensaje «Atender» de Luis.
- **`banco_viajes`**: Carla (Compras) con Telegram; «no llegó» es `etapa.excepcion` a Compras (no al almacén).
- **`banco_navegacion`**: el botón `rechazar_ne` actúa desde el bot sin enlace (Pedro, del almacén, no es de Compras y el bot se lo dice); `rutas.json` lo deja en `null`.
- **`banco_render`**: el inicio de la oficina también puede ir sin «atrás».

### Lecciones de E3 (dos fallas que no eran del banco)

- **Los adjuntos de un evento iban también por Telegram** (como documento): «llegó» mandaba la foto de la factura al chat y «finalizada» el PDF dos veces. Ahora los adjuntos van siempre con el correo y por Telegram solo si el evento dice `adjuntos_telegram` (el conduce).
- **Atender el turno cancelaba el anuncio «llegó» si todavía no había salido**: `atencion.cerrar_eventos` cierra todo lo abierto del turno, y en el banco Pedro atendía antes del despacho. Un evento informativo ya no se atiende: se cierra solo al salir (y, si no tiene a quién ir, al nacer).

### Detalle de `banco_oficina.py`

1. Las reglas puras de `oficina.py`: el costo por unidad del master (Costo de la OC ÷ factor), los productos con RD$ (22 × 48 y 2 × 48) solo recibida, lo que vuelve en el camión (devuelto y no esperado rechazado ya contado, sin repetir lo que ya salió en un conduce; la bonificación no vuelve), las etapas en orden con su hora, el turno rechazado como excepción, «Camiones de hoy» por etapa, quién ve el inicio de la oficina.
2. Usuarios: Pedro encargado del 101, Ana del equipo, Carla (Compras), Marta (Finanzas), Gloria (Gerencia); todos con Telegram.
3. «Viene de camino»: PLASTIFAR (con mercancía en el SIC) a Carla y Marta con [Ver] y al almacén «Contar antes»; COMERCIAL MIDA (sin mercancía conocida) solo a la oficina (D11); la ficha de oficina del viaje; 403 para Pedro y Ana; Gloria y el ADMIN sí.
4. «Llegó al 101»: Telegram a Carla y Marta con [Ver]; correo a las dos (no a Gloria) con la OC, el chofer, la placa y la foto de la factura adjunta; Pedro recibe «Atender», no la etapa; la ficha del viaje redirige a la del turno (avisó, llegó, en la puerta).
5. La REC con un no esperado: Carla lo recibe con Autorizar / Rechazar; la ficha del turno redirige a la de la REC; la ficha de oficina lo enseña por autorizar con nota opcional y sin RD$; «Rechazar» desde el bot sin nota (comentario «desde el bot»; el bot dice que el conduce saldrá cuando se cuente); sin conduce todavía; el mensaje de Carla en gris (D2).
6. «Contando el estante» una sola vez aunque el conteo se suelte y se vuelva a tomar; Pedro no la recibe; la ficha de oficina dice que el estante se contó y por quién, sin cantidades; «recibiendo del camión · factura F-1» al guardar la primera línea, no la segunda.
7. «Recepción finalizada»: el costo de la OC en las líneas (48 y 1000; la cuchara sin precio), leído una sola vez; un conduce (REC / 1) con 20 BANDEJA devueltas y 4 CUCHARA rechazadas; como documento sin sonido a Pedro y Carla; «con sobrante: 1 producto» a Carla y Marta; el correo con la REC para la Referencia, RD$ 1,056.00 y 96.00, lo devuelto y el no esperado; cuatro adjuntos (factura, avería, conduce firmado, PDF); Gloria y el almacén sin nada; la API (clave, 401, 404) y la mini app (Carla, Pedro, Ana, Marta) entregan el PDF; la ficha del almacén lo ofrece; la ficha de oficina recibida con las etapas, el RD$, Copiar, la entrada pendiente, el conduce y las tres fotos.
8. El inicio de la oficina: Carla con «Por autorizar · 1» y los camiones por etapa (finalizadas, contando) sin «Hoy en el 101»; Gloria sin nada por autorizar; Pedro con su inicio; el ADMIN con `?vista=oficina`; Carla autoriza desde la ficha de oficina y vuelve a ella.
9. Las excepciones: «rechazado sin OC» con la nota solo a Carla con [Ver]; la ficha del turno rechazado en rojo; «turno cancelado al cierre» solo a Carla; el inicio de la oficina los lista en «Excepciones»; Gloria sigue en cero.

## E4 · Transición y limpieza (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| Lo abierto de los avisos retirados se cierra al arrancar (`atendido_con = etapa5`, la línea gris sin botones; la segunda vez no hay nada); los tipos retirados no están en `avisos.json` ni en `rutas.json`, ni los botones aprobar, rechazar, referencia, investigar y sobrante | `turnos\.venv\Scripts\python turnos\banco_avisos.py` (sección 11) | **119 de 119** |
| El vínculo nuevo ya no avisa al ADMIN | `turnos\.venv\Scripts\python turnos\banco_bot.py` | **37 de 37** |
| La entrada ligada ya no avisa a nadie (D5) | `turnos\.venv\Scripts\python turnos\banco_entradas.py` | **45 de 45** |
| Sin el botón `sobrante`; `rutas.json` coherente con el servicio | `turnos\.venv\Scripts\python turnos\banco_navegacion.py` | **116 de 116** |
| Los avisos de diferencias y ajustes solo con [Ver] | `turnos\.venv\Scripts\python turnos\banco_diferencias.py` | **78 de 78** |
| Estático: 15 botones y 26 eventos en `rutas.json`, 11 pantallas, 17 plantillas | `node turnos\banco_render.js` | **en verde** |

### Lo que cambió en los bancos de siempre (E4)

- **`banco_bot`**: `despachar` manda los 2 avisos del conteo; el «Vínculo nuevo · Ana» al Admin ya no existe.
- **`banco_entradas`**: al ligar la entrada del ERP nadie recibe mensaje (antes, quien recibió); la copia `rec.entrada_erp` al WMS sigue igual.
- **`banco_navegacion`**: el botón `sobrante` sale de la tabla de enlaces.
- **`banco_avisos`**: sección 11 nueva (arriba).

## E5 · El expediente de una recepción (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| Las reglas puras (banderas en orden, la línea de tiempo que mezcla ISO y datetime y dice quién y desde dónde, los avisos con tiempo de respuesta, recordatorios y fallidos, el resumen); una recepción completa (viaje, turno, REC con no esperado rechazado desde el bot, conteo 45 de 50 con recuento persistente, llegada incompleta con conduce, salida); el expediente para el ADMIN, Gerencia y la auditora (banderas, 20+ movimientos, la evidencia con la foto del SIC y la diferencia, los avisos con los 3 minutos de Pedro, fotos, conduce, ERP pendiente, copias); 403 para el almacén y Compras; la API del enlace (401, 404, 24 h), la cookie de 30 minutos (el expediente, sus fotos y su conduce; otro expediente no; el inicio no), 410 al segundo uso y a las 25 horas, 401 con cookie vencida o falsa | `turnos\.venv\Scripts\python turnos\banco_expediente.py` | **34 de 34** |
| Estático: 12 pantallas en `rutas.json`, 18 plantillas | `node turnos\banco_render.js` | **en verde** |

## E6 · Datos: las vistas `aud`, el login, la copia del respaldo y `/salud` (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| Las 20 vistas `aud` con el prefijo (borrar_esquemas tira las vistas antes que las tablas), sin bytes, direcciones de Telegram, correos ni tokens, con las columnas calculadas; una recepción completa leída por ellas (productos, falta y RD$ a precio de la OC, OC en una celda, el turno con su REC y su foto, el viaje con sus OC, los conteos con la foto del SIC y la diferencia, `tiempo_respuesta_min` = 3 y NULL en los informativos, movimientos, copias, documentos y fotos sin bytes, usuarios con funciones y sin correo); el login `aud_lector` en la base real (hoy: «no puede entrar todavía: modo solo Windows», no cuenta como falla) | `turnos\.venv\Scripts\python turnos\banco_aud.py` | **23 de 23** |
| `/api/v1/salud`: 401 sin clave; todos los bloques; las alertas de arranque (sin respaldo, Telegram sin señal); cada alerta por separado (Telegram 11 min, respaldo de 27 h, respaldo fallido, copia fallida, aviso fallido en 24 h y su olvido a las 25 h, el SIC fallando y recuperándose, la copia al WMS sin aplicar 31 min); la marca `telegram_ultimo_en` en `turnos.meta` | `turnos\.venv\Scripts\python turnos\banco_salud.py` | **20 de 20** |
| El respaldo de siempre y, nuevo, la copia fuera de esta PC: mismo nombre y tamaño, meta, rotación a 30, el fallo de la copia que no frena el respaldo local (meta + `bit.error`), `correr_si_toca` con la copia en el registro | `turnos\.venv\Scripts\python turnos\banco_respaldo.py` | **19 de 19** |
| `016_aud.sql` y el login en la base real (`preparar_base.py`, servicio parado) | `turnos\.venv\Scripts\python turnos\preparar_base.py` | **aplicado el 02/11**: 20 vistas; `aud_lector` creado con `GRANT SELECT ON SCHEMA::aud`; la instancia sigue en modo solo Windows (pendiente: `modo_mixto.ps1` como administrador) |

## E7 · El WMS: los permisos en Diferencias (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| `turnosPermisosDiferencias` / `turnosPermisoAccionDif` (auditor por almacén, ADMIN todo, GERENCIA y aprobador aprueban, sin caché nadie decide salvo el ADMIN) y, en el recorrido del clon, las funciones por `sincronizar` a la caché, Pedro sin función no decide (`diferenciaDecidir` no manda), con `auditor` decide e investiga | `node --test "pruebas_wms/*.test.js"` | **79 de 79** |
| Estático | `node turnos\banco_render.js` | **en verde** |
| El `sincronizar` del servicio con `funciones` | `banco_corte11.py` · `banco_turnos.py` | **86 de 86** · **77 de 77** |
| El clon V40 | `clasp push --force` · `clasp deploy -i …` (la cuenta del clon) | **@99** |

## E8 · Cierre: catálogo, día simulado, capturas y regresión (02/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| El día simulado del 101: nueve personas, dos camiones de PLASTIFAR (el no esperado autorizado y el rechazado desde el bot con conduce en PDF, el estante, la llegada contada por el equipo y confirmada por la encargada, la incompleta con conduce, la salida), el turno sin atender al cierre y «Hoy en el 101»; la cuenta por persona contra las metas del plan (Gerencial 0, el Admin solo auditoría, en el chat 8 o menos) | `turnos\.venv\Scripts\python turnos\banco_jornada.py` | **20 de 20** (escribe `jornada-simulada.md`; la meta de 8 avisos distintos no se cumple para los encargados: 12) |
| El catálogo de mensajes con datos de ejemplo | `turnos\.venv\Scripts\python turnos\catalogo_mensajes.py` | **generado** (`catalogo-mensajes.md`) |
| Las capturas por rol, claro y oscuro, 375×812 a escala 2, por DevTools | `turnos\.venv\Scripts\python turnos\capturas_celular.py` (con el escenario en el 8098) | **28 de 28** |
| La regresión completa, un banco tras otro, más Node y render | `sh turnos/regresion.sh` | **27 bancos en verde** (1,601 comprobaciones), **Node 79 de 79**, render en verde. En la primera vuelta `banco_navegacion` dio 2 fallas por el séptimo camión del escenario de E8; ajustado y repetido: **117 de 117** |

Por banco: identidad 57 · bot 37 · avisos 119 · e1 43 · ocultamiento 26 · oficina 66 · expediente 34 · aud 23 · salud 20 · jornada 20 · conteos 156 · llegada 78 · navegación 117 · diferencias 78 · entradas 45 · viajes 104 · corte11 86 · miniapp 42 · turnos 77 · atención 89 · recepción 98 · repositorio 26 · citas 30 · respaldo 19 · estimador 60 · recalibrar 37 · migración 14.

## Después del cierre · Un solo servicio por base (03/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| El candado de `instancia.py`: dentro de un proceso (por programa y por base, soltado se vuelve a tomar), entre procesos (quién lo tiene; con el hijo matado queda libre) y los tres programas de verdad (`correr.py`, `puente.py --una-vez`, `escenario_capturas.py --nombre binst_esc`) sobre `Recepcion_pruebas`, sin token de Telegram: salen en menos de un segundo con «Ya corre otro …» y el PID, sin abrir el puerto, el bot ni las tablas | `turnos\.venv\Scripts\python turnos\banco_instancia.py` | **17 de 17** |
| La regresión completa con el banco nuevo | `sh turnos/regresion.sh` | **28 bancos en verde** (1,618 comprobaciones), **Node 79 de 79**, render en verde |
| El botón «¿Trae algo sin OC? Agregarlo (paso 3)» del turno (03/11): el script armaba la dirección con `{{ url_for(...) }}` dentro de comillas, y el escape de HTML la dejaba en `?proveedor=33&amp;paso=3`; el servidor no veía `paso` y devolvía el paso 2 («no pasa nada»). Ahora va con `\|tojson`. `banco_ocultamiento` sigue el botón como el navegador (falla con el código viejo por el `&amp;`), y en el navegador integrado, contra un escenario aparte, el clic lleva al paso 3 y la búsqueda de productos responde | `turnos\.venv\Scripts\python turnos\banco_ocultamiento.py` | **27 de 27**; navegación 117, atención 89, mini app 42 y turnos 77 en verde |

## Correcciones antes de la prueba con cinco teléfonos (05/11/2026)

Antes y después: [capturas/correcciones-05-11-antes-despues.png](capturas/correcciones-05-11-antes-despues.png), con cuatro pantallas: la diferencia, la confirmación con «Reabrir», la línea ya corregida y el expediente.

| Prueba | Comando | Resultado |
|---|---|---|
| **1 · Diferencias sin montos.** La diferencia dice «La decide el auditor en el WMS» (ya no «Por su monto, la decide el encargado»). Pedro recorre 11 pantallas del almacén: inicio, diferencias, una diferencia, la ficha, los conteos de la REC y del recuento, la llegada, las listas y la cola. Ninguna trae `RD$`, `costo`, `monto`, la cifra 1,022 ni el impacto. El expediente y la oficina le dan 302 o 403. Los mensajes de Telegram de Pedro y Ana tampoco traen dinero | `turnos\.venv\Scripts\python turnos\banco_diferencias.py` | **en verde** |
| **1 · En el WMS decide solo el auditor**: el encargado no decide, no aprueba y no investiga. El auditor decide en su almacén y el ADMIN en todos. Gerencia o `aprobador_ajustes` aprueban. En el servicio, un ajuste de más de RD$ 5,000 queda «Ajuste propuesto» hasta que gerencia lo aprueba | `node --test pruebas_wms/*.test.js` · `banco_diferencias.py` | **en verde** |
| **2 · Reabrir con constancia (llegada A del 101).** Pedro intenta cambiar el VASO (480 → 470) sin reabrir y no procede. Reabrir sin motivo no procede: no deja reapertura ni versiones. «Otro» sin nota, tampoco. Con «Error al teclear», el conteo de Otto queda como versión 1 (VASO 480 con 3 dañados, BANDEJA 300). Otto corrige solo el VASO a 490: versión 2 con la reapertura, el original intacto, la BANDEJA sin marca. La confirmación marca «corregida después de ver lo esperado» y el formulario pide el motivo. Al confirmar, «(auditoría) Conteo corregido después de ver lo esperado · PLASTIFAR SA · 1 producto · Error al teclear» con [Ver] le llega solo al Admin. Ya recibida, no se reabre. El expediente del Admin muestra 480 y 490 con el motivo y la bandera | `turnos\.venv\Scripts\python turnos\banco_e1.py` | **51 de 51** |
| **2 · El expediente, reglas puras.** De cada línea salen el original (versión 1, o «sin contar») y la última corrección, con el motivo y quién. La línea que volvió a su valor original no cuenta. La bandera va primera, con cuántos productos. La línea de tiempo muestra la reapertura con su nota, «recibido 480 → 490 · Otro» y «Lo esperado bajó» (antes, «No esperado: 490») | `turnos\.venv\Scripts\python turnos\banco_expediente.py` | **38 de 38** |
| **2 · El esquema 018** en `Recepcion_pruebas`: `/salud` dice `018_correccion_llegada.sql` | `turnos\.venv\Scripts\python turnos\banco_salud.py` | **20 de 20** |
| **3 · «Viene de camino» a la oficina.** Corre `_avisar_oficina`, el código del QR de la OC. Llega a Carla (Compras) y Josefa (Contabilidad) por Telegram, con sonido y [Ver], sin correo: «🚚 PLASTIFAR SA viene al 101» / «OC 10102401 · llega ~10:40», sin repetir «· almacén 101». Es informativo y se cierra solo. Las cinco etapas, en orden | `turnos\.venv\Scripts\python turnos\banco_avisos.py` | **127 de 127** |
| **4 · Admin / auditor** en la documentación: el PDF de procesos (10 páginas, revisado en imagen: el carril, la etapa 9 y la tabla de roles y de avisos), el catálogo de mensajes y el README | `pdf_procesos.py` · `turnos\.venv\Scripts\python turnos\catalogo_mensajes.py` | **generados** (34 mensajes en el catálogo) |
| Las capturas: la diferencia, la confirmación con el formulario de reabrir abierto, la línea corregida y el expediente con los dos valores | `capturas_celular.py --solo diferencia,llegada_confirmar,llegada_reabrir,llegada_corregida,expediente_corregido` (escenario en el 8097) | **5 de 5** |
| El 018 en la base real, con el servicio parado. El 06/11 se reinició el servicio con la IP nueva de esta PC (`preparar.py --actualizar-ip`, `qr.py`, `qr.py --tv`) | `turnos\.venv\Scripts\python turnos\preparar_base.py` | **aplicado el 06/11**: `bit.version` llega a `018_correccion_llegada.sql` |
| La regresión completa | `sh turnos/regresion.sh` | **30 bancos en verde** (1,756 comprobaciones), **Node 79 de 79**, render en verde. En la primera vuelta `banco_navegacion` dio 2 fallas: la llegada H del escenario agrega una recepción y un camión en patio. Se ajustó a 8 recepciones, 2 por confirmar y 7 en patio, y quedó en **119 de 119** |

Por banco: identidad 59 · rol 34 · bot 37 · avisos 127 · e1 51 · ocultamiento 28 · oficina 66 · expediente 38 · aud 23 · salud 20 · instancia 17 · jornada 20 · conteos 156 · llegada 97 · devolución 43 · navegación 119 · diferencias 79 · entradas 45 · viajes 104 · corte11 86 · miniapp 42 · turnos 77 · atención 92 · recepción 110 · repositorio 26 · citas 30 · respaldo 19 · estimador 60 · recalibrar 37 · migración 14.

Hay algo que choca con el punto 4 y no se tocó: la función `auditor` se le puede asignar a cualquier usuario, no solo al Admin. En los bancos, Ana (ALMACEN) la tiene, y con ella decide diferencias en el WMS y ve el expediente. Hoy el código lo permite. Si «Admin / auditor» tiene que ser una sola persona, falta una regla que lo exija; queda a decisión del usuario.

## Dos ajustes más: el auditor fuera del almacén y menos mensajes a los encargados (06/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| **1 · Las asignaciones prohibidas.** `auditor` a Ana (rol ALMACEN) se rechaza: «No se puede: Ana es del almacén (rol ALMACEN). El auditor decide lo que cuenta el almacén, así que no puede ser del almacén.». `auditor` al Admin cuando es encargado del 101 se rechaza: «… quítele antes la función encargado.». Al revés, `encargado` a la Auditora se rechaza: «… quítele antes la función auditor.». Quitada la de encargado, el Admin sí puede ser auditor. `encargado` a Pedro sigue permitido, y las demás combinaciones no cambian | `turnos\.venv\Scripts\python turnos\banco_identidad.py` | **en verde** |
| **1 · Lo que ya estaba en la base.** Se meten dos funciones viejas que chocan: Ana auditora y la Auditora encargada del 101. `funciones_en_conflicto` lista las dos. Al arrancar salen dos `AVISO` (`correr.avisos_funciones`), uno por persona, y nada se borra solo. Quitadas a mano, la lista queda vacía | `banco_identidad.py` | **en verde** |
| **1 · «Vínculos y funciones».** `auditor` a Ana y a Pedro se rechaza con el mensaje en rojo y no se asigna. El Admin sí puede ser auditor, pero entonces no puede ser encargado. Una función vieja que choca sale en el recuadro rojo de arriba y desaparece al quitarla | `turnos\.venv\Scripts\python turnos\banco_miniapp.py` | **en verde** |
| **1 · Los bancos sin auditores del almacén.** Ana deja de ser auditora y decide la Auditora (rol ADMIN, sin Telegram); la API rechaza `auditor` a Ana. Luis (ALMACEN del 203) deja su lugar a la Auditora. El usuario de desarrollo con las dos funciones (como en la base real) sale en la lista de lo que choca | `banco_diferencias.py` · `banco_avisos.py` · `banco_rol.py` | **en verde** |
| **1 · La base real al arrancar**: «AVISO: Raúl Patrón (#2, ADMIN) tiene auditor, encargado (101): auditor y también es encargado…». No se quitó | `turnos\.venv\Scripts\python turnos\correr.py` | **listado** (queda para el usuario) |
| **2 · Solo al encargado que confirmó.** Cuando confirmó Pedro, «¿Ya salió?» le llega solo a él, y el conduce le llega a él y a Compras (Carla), no a Santa. Si confirmó el Admin o no se sabe quién, les llega a los dos encargados. Si Pedro ya no tiene vínculo, le llega a Santa, y el conduce también a Compras | `turnos\.venv\Scripts\python turnos\banco_avisos.py` (sección 13) | **en verde** |
| **2 · En la llegada A del 101**: Pedro confirmó las dos REC y «¿Ya salió?» le llega solo a él, dos veces. Su «Camión salió» lo deja en gris y no hay otro mensaje que borrar. La salida por QR del chofer de B retira solo el de Pedro | `turnos\.venv\Scripts\python turnos\banco_e1.py` | **en verde** |
| **2 · El día simulado del 101.** «¿Ya salió?» de A va solo a Santa, que la confirmó, y ella marca la salida desde el bot. El conduce de B va solo a Pedro, que la confirmó, y a Carla. **Santa: 13 mensajes, suenan 11** (antes 15, suenan 11). **Pedro: 14 mensajes, suenan 11** (antes 15, suenan 11). Los dos que se quitaron no sonaban: «¿Ya salió?» y el conduce van sin sonido. La tabla tiene una columna nueva, «De esos, suenan» | `turnos\.venv\Scripts\python turnos\banco_jornada.py` | **en verde** ([jornada-simulada.md](jornada-simulada.md)) |
| El catálogo de mensajes y el PDF de procesos: la tabla de avisos y la regla del auditor en la tabla de roles | `catalogo_mensajes.py` · `pdf_procesos.py` | **generados** |
| La regresión completa | `sh turnos/regresion.sh` | **30 bancos en verde** (1,777 comprobaciones), **Node 79 de 79**, render en verde |

Por banco: identidad 70 · rol 35 · bot 37 · avisos 130 · e1 51 · ocultamiento 28 · oficina 66 · expediente 38 · aud 23 · salud 20 · instancia 17 · jornada 20 · conteos 156 · llegada 97 · devolución 43 · navegación 119 · diferencias 80 · entradas 45 · viajes 104 · corte11 86 · miniapp 47 · turnos 77 · atención 92 · recepción 110 · repositorio 26 · citas 30 · respaldo 19 · estimador 60 · recalibrar 37 · migración 14.

Queda para el usuario: correr `turnos\modo_mixto.ps1` como administrador para el login de Excel (`aud_lector`). Y quitarle a Raúl Patrón una de las dos funciones en «Vínculos y funciones».

## Tres mejoras antes del piloto (07/11/2026)

| Prueba | Comando | Resultado |
|---|---|---|
| **1 · Lo sin OC con el camión en el patio.** Pedro crea la REC con la CUCHARA sin OC. A Carla le llega «No esperado de PLASTIFAR SA · … · el camión sigue en el patio», y el recordatorio queda a los 15 min, no a las 4 h. A los 16 min sale el recordatorio, con sonido, y el anterior se borra. Pedro confirma con la CUCHARA todavía retenida. Cuando el camión sale (botón del bot), el recordatorio vuelve a las 4 h desde que nació y sin la frase. A Pedro, que confirmó, le llega sin sonido «Lo sin OC de PLASTIFAR SA quedó retenido: Compras no decidió»; a Santa no. Carla autoriza después y el recordatorio se cancela | `turnos\.venv\Scripts\python turnos\banco_piloto.py` | **en verde** |
| **2 · El chofer se negó a firmar.** Los testigos posibles son Ana, Otto y Santa; Pedro no, porque es quien confirma. Sin testigo, o con él mismo de testigo, no confirma. Sin ninguna foto pide «la foto del conduce sin firma». Con la foto y Ana de testigo, la entrega queda incompleta, «sin firma, testigo pendiente». A Ana le llega «Confirma que el chofer de PLASTIFAR SA se negó a firmar» · lo pide Pedro, con [Confirmo] y sonido. Al Admin, «(auditoría) Chofer se negó a firmar · PLASTIFAR SA» · testigo: Ana. A Compras le llegan «recepción finalizada» y el correo de cierre con «el chofer se negó a firmar · testigo: Ana». Otto no puede confirmar por Ana. Ana toca [Confirmo] y su mensaje queda en gris. El expediente muestra la bandera «(confirmó)» y la línea de tiempo. En una entrega completa la opción no procede | `banco_piloto.py` | **en verde** |
| **3 · Los dos encargados ausentes.** Otto no puede marcar a Pedro ni marcarse él mismo, porque no es encargado; una fecha pasada no vale. El Admin marca a Santa desde «Vínculos y funciones» y Pedro se marca desde su inicio. Ana cuenta y termina, y la confirmación pasa directo a ella, sin mensaje a nadie; su pantalla es la de confirmar. El Admin recibe «(auditoría) Confirmó quien contó · PLASTIFAR SA · Ana · los encargados estaban marcados ausentes». «¿Ya salió?» le llega a Ana y ella marca la salida desde el bot. El expediente muestra la bandera y la línea de tiempo. Al final, «Quitar la ausencia» y «Ya volví» | `banco_piloto.py` | **en verde** |
| **3 · Nadie confirma en 40 min.** A los 39 min no pasa nada. A los 40, a Otto le llega «Confirmar la llegada de PLASTIFAR SA · por ausencia de los encargados», con sonido, [Confirmar] y la tarea en su inicio; no se repite. Otto confirma una entrega incompleta que devuelve 3 por vencidos. Se retiran los dos «Confirmar». El conduce en PDF va a Otto y a Compras, no a Santa ni a Pedro. El Admin recibe «… ningún encargado confirmó a tiempo» y «¿Ya salió?» va a Otto. Si quien contó ya no tiene vínculo, la confirmación la hace Ana | `banco_piloto.py` | **en verde** (46 comprobaciones) |
| Los plazos en `avisos.json`: `recordar_patio_min` 15 y `ausencia_min` 40. Los avisos nuevos van en el catálogo de `banco_avisos`: `no_esperado.retenido` es de los encargados y no suena. Los que van a una persona concreta llevan `_nota` | `banco_avisos.py` | **en verde** (134) |
| **El día simulado, un caso de cada una.** A: a Carla le llegan el no esperado y su recordatorio con «el camión sigue en el patio»; el camión sale sin decidir y a Santa, que confirmó, le llega «quedó retenido»; Carla autoriza a las 10:40. B: el chofer no firma, Ana es la testigo y confirma. Día 2: Santa y Pedro ausentes; Otto atiende, cuenta y confirma el resto del VASO (20), recibe «¿Ya salió?» y marca la salida | `turnos\.venv\Scripts\python turnos\banco_jornada.py` | **en verde** (29). Ahora los encargados reciben más: Santa 16 mensajes (suenan 13) y Pedro 16 (suenan 13). La diferencia es el «Atender» del camión D, que también les llega estando ausentes |
| El esquema 019 en la base real | `turnos\.venv\Scripts\python turnos\preparar_base.py` | **aplicado el 07/11**. Al arrancar, la regla de los 40 min tomó una llegada de prueba del 04/11 contada por PRB1 (`REC-20261104-1255-001`): la confirmación pasó a PRB1 y le llegó el mensaje |
| La regresión completa, con `banco_piloto` agregado | `sh turnos/regresion.sh` | **31 bancos en verde** (1,841 comprobaciones), **Node 79 de 79**, render en verde |

Por banco: identidad 70 · rol 35 · bot 37 · avisos 134 · e1 51 · piloto 46 · ocultamiento 28 · oficina 66 · expediente 38 · aud 23 · salud 20 · instancia 17 · jornada 29 · conteos 156 · llegada 97 · devolución 43 · navegación 124 · diferencias 80 · entradas 45 · viajes 104 · corte11 86 · miniapp 47 · turnos 77 · atención 92 · recepción 110 · repositorio 26 · citas 30 · respaldo 19 · estimador 60 · recalibrar 37 · migración 14.
