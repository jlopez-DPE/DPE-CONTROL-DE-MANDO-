# Etapa 5 · Plan técnico: el bot de recepción y la mini app por rol

Escrito el 02/11/2026 a partir de `prompt-recepcion-por-rol.md` y del código tal como está hoy (rama `corte-3`, clon V40 @98). Cubre solo el lado de recepción; lo que el lado de auditoría va a necesitar queda preparado en las secciones 9 y 10. Las once decisiones abiertas se tomaron el mismo 02/11 (sección 14) y están incorporadas al texto. **No se programa nada hasta el visto bueno al plan completo.**

---

## 0. Lo que hay hoy, medido en el código

- **22 tipos de evento** en `avisos.json`, todos con el mismo peso: `turno.nuevo`, `turno.rechazado`, `conteo.asignar`, `conteo.recuento`, `conteo.tomado`, `diferencia.decidir`, `ajuste.aprobar`, `ajuste.referencia`, `investigacion.asignada`, `investigacion.vence`, `no_esperado.autorizar`, `entrega.incompleta`, `entrega.sobrante`, `diferencia.menor_acumulada`, `llegada.lista`, `resumen.diario`, `vinculo.nuevo`, `respaldo.fallido`, `viaje.en_camino`, `viaje.vencido`, `entrada.pendiente`, `entrada.ligada`. Los emiten `atencion.py`, `existencia.py`, `recibo.py`, `resolucion.py`, `entradas.py`, `viajes.py`, `resumen.py` y `bot.py`.
- **Hasta tres mensajes por evento**: el aviso, el recordatorio («Recordatorio · …») y el escalamiento («Sin atender desde hace N min · …»), cada uno un mensaje nuevo; el escalamiento excluye a quien ya recibió el aviso. Al actuar, los mensajes se **editan** («lo tomó Pedro a las 10:45»), no se borran. Ningún mensaje controla el sonido.
- **Los textos** llevan el `REC-…`/`RCT-…` y el almacén siempre; son de una línea larga con separadores «·».
- **El inicio** («Para usted ahora») lista hasta 30 tareas y debajo «Hoy en el almacén» con 5 tarjetas y sus números, aunque sean cero; «Administración» para el ADMIN.
- **Pantallas del almacén que enseñan cantidades**: Atender (`turno.html`: el pendiente de cada producto), la ficha (`recepcion.html`: esperado por línea y por OC), la llegada recibida (`llegada.html`: esperado contra recibido). El conteo ya es a ciegas.
- **Permisos** (`identidad.ACCIONES`): `decidir_diferencia` lo tiene el rol ALMACEN; `aprobar_ajuste`, GERENCIA o la función `aprobador_ajustes`; `salida` («Camión salió») cualquiera con `atender`. ADMIN puede todo. Funciones de hoy: `auditor`, `aprobador_ajustes`, `compras`, `contabilidad`.
- **Usuarios reales en la copia de `WMS_Usuarios`** (solo activos, sin contraseña): en el 101 están **Lidia Caso (6)** y **Clara Inventada (7)**, rol ALMACEN, almacenes 101 y 102; Compras del 101/102 es **Rosa Ficticia (A6)** con la función `compras`; **Raúl Patrón (2)** es ADMIN con la función `auditor`. No hay nadie con rol GERENCIA ni FINANZAS, ni con la función `contabilidad` o `aprobador_ajustes`.
- **La llegada** es un solo paso: quien cuenta confirma, el servicio clasifica (completa, incompleta, sobrante) y lo que llegó de más lo decide el mismo en la puerta.
- **El WMS**: `Controller_Diferencias.js` deja decidir a cualquiera con la vista Recepción; el servicio vuelve a comprobar con `decidir_diferencia` (ALMACEN).
- **Datos**: esquemas `turnos`, `id`, `av`, `rec`, `copia`, `bit` (la bitácora `bit.movimiento` es de solo agregar). SQL Server Express 17, base en compatibilidad 120, **autenticación solo Windows** (`IsIntegratedSecurityOnly = 1`). Google Drive para escritorio está montado en `G:\Mi unidad`.
- **Salud**: `/api/v1/salud` devuelve `ok`, la hora, las puertas y los avisos de parámetros; nada del respaldo, del bot ni del SIC.
- **n8n**: el flujo `turnos/n8n/avisos_recepcion.json` entrega `enviar` y `editar`; no sabe borrar ni silenciar.

---

## 1. La división entre los dos bots

| Evento de hoy | Destino | Cómo queda |
|---|---|---|
| `turno.nuevo` | Recepción | Mensaje 2 «Atender a», con la regla de «le toca» |
| `viaje.en_camino` | Recepción + oficina | Mensaje 1 al almacén (si hay qué contar) y etapa «viene de camino» a Compras y Contabilidad |
| `conteo.asignar` (existencia) | Recepción | Mensaje 3, solo si quien creó la REC eligió «Avisar al equipo» |
| `conteo.asignar` (provisional) | Recepción | Dentro del mensaje 1 («Contar ahora») |
| `llegada.lista` | Recepción | Mensaje 4, a todo el equipo (hoy solo al que atendió) |
| `conteo.recuento` | Recepción | Mensaje 7, sin sonido, escala a los encargados a las 24 h hábiles |
| `diferencia.decidir` | Recepción y auditoría | Al almacén solo el aviso (mensaje 8, uno por recepción); al auditor por el bot de auditoría |
| `no_esperado.autorizar` | Recepción | Compras, botones en el mensaje, recordatorio a las 4 h, sin escalamiento. «Rechazar» no pide nota: el bot emite el **conduce de devolución en PDF** (sección 5.5) |
| `turno.rechazado`, `viaje.vencido` | Oficina | Pasan a ser la etapa «excepción», solo a Compras |
| `entrega.incompleta`, `entrega.sobrante` | Oficina | Los reemplaza la etapa «finalizada» (y el correo al finalizar) |
| `entrada.pendiente` | Auditoría | Se muda (`bot: "auditoria"`) |
| `ajuste.aprobar` | Auditoría, sin botones | Se quitan Aprobar/Rechazar del bot; gerencia aprueba en el WMS |
| `ajuste.referencia`, `investigacion.asignada`, `investigacion.vence`, `diferencia.menor_acumulada` | Auditoría | Se mudan |
| `resumen.diario` | Auditoría | Desaparece del bot de recepción; mientras dure la transición le llega al ADMIN como «(auditoría)» |
| `respaldo.fallido`, `vinculo.nuevo`, `conteo.tomado`, `entrada.ligada` | Se quitan | La falla la ve n8n en `/salud`; los vínculos están en «Vínculos»; «tomado» pasa a ser el borrado del mensaje; la entrada ligada se ve en la ficha de oficina (decisión D5) |

**Transición.** En `avisos.json` cada evento lleva `bot: "recepcion" | "auditoria"`. Mientras `transicion_auditoria` sea `true`, los de auditoría se siguen emitiendo por el bot de recepción **solo al ADMIN**, con el prefijo «(auditoría)» y solo el botón [Ver]; cuando sea `false`, el evento se registra igual en `av.evento` (para las vistas `aud`) pero no sale ningún mensaje. Nada queda sin destino en ningún momento.

---

## 2. El motor de avisos (`eventos.py`, `repositorio_av.py`, `salidas.py`, `telegram_api.py`, n8n)

Lo que cambia para todos los roles:

1. **Dos líneas por destinatario.** `emitir` recibe `mensaje = {"linea1", "linea2"}` en vez de un texto plano; el almacén se agrega a la línea 2 solo si el destinatario tiene más de un almacén. Sin `REC-…` ni `RCT-…` en el texto (el id sigue en el `callback_data` del botón). Los textos viejos (`texto_*`) se reemplazan por `mensajes.py`, un solo módulo con todos los textos del bot de recepción, que es de donde se genera el catálogo (sección 12).
2. **Sonido.** `suena` por evento en `avisos.json`; viaja como `disable_notification` a Telegram y a n8n. Columna nueva `av.aviso.suena`.
3. **Un mensaje por cosa.**
   - Al tomar o atender: `atender()` programa un **borrado** (`deleteMessage`, clase nueva `borrado`) en los chats de los demás; si Telegram lo niega (más de 48 h), se edita a una línea gris sin botones. El mensaje de quien actuó se edita a esa misma línea (decisión D2).
   - El **recordatorio** borra el aviso anterior y lo manda de nuevo abajo (una sola fila por destinatario visible a la vez).
   - El **escalamiento** manda el mensaje con sonido a `escalar_a` aunque ya lo tuvieran (hoy los excluye), borrándoles el suyo.
4. **Supresión por la mini app.** `emitir(..., excluir=[actor])` cuando la acción que dispara el evento vino de la mini app (`origen = "miniapp"`): la pantalla ya le ofrece el paso siguiente (la ficha lo hace con `principal`). Desde el bot o el WMS no se excluye a nadie.
5. **Plazos en horas hábiles.** `escalar_habiles_h` (nuevo) cuenta con el calendario del almacén (`almacenes.json`: apertura, cierre, `dias_sin_recepcion`, feriados). Solo lo usa el mensaje 7.
6. **`avisos.json` nuevo**: por evento `bot`, `para` (la regla de destinatarios: rol, función, por almacén), `suena`, `recordar_min`, `escalar_min` o `escalar_habiles_h`, `escalar_a`, `informativo`, `boton`. Los plazos, destinatarios y sonido se cambian sin tocar código; el servicio ya relee el archivo solo. `por_omision` deja de escalar al ADMIN.
7. **Telegram**: `delete_message` y `disable_notification` en `telegram_api.py`; el simulado (`telegram_falso.py`) registra `deleteMessage`, guarda `disable_notification` y simula el «más de 48 h» para probar la edición de respaldo.
8. **n8n**: el flujo acepta `tipo: "borrar"` y `suena`; `probar_flujo.js` prueba los tres tipos. En esta PC se sigue con la salida directa.
9. **Vigilante por minuto** (`jornada.py`, nuevo, lo llama el hilo de `correr.py`): el mensaje 6 (30 min después de recibir sin salida), el 9 (9:45 en días hábiles), el 10 (a la hora de cierre del almacén) y nada más. «Le toca» no es del vigilante: se dispara en `atencion.py` cuando un turno deja el muelle.
10. **Documentos y adjuntos.** Un aviso puede llevar `adjuntos` (ids de `rec.documento` o de `rec.foto`): por Telegram sale como documento (`sendDocument`, multipart con la biblioteca estándar; el simulado lo registra); por correo, como archivos adjuntos. Para n8n el paquete lleva solo `{nombre, tipo, url}` de cada adjunto y el flujo los baja del servicio con la clave de la API (`TURNOS_API_CLAVE` en las variables de n8n) antes de mandarlos: el webhook no carga los bytes. En desarrollo, el correo a archivo guarda los adjuntos en una carpeta junto al HTML.

Lo que no cambia: el despachador cada 5 s, los reintentos, la bitácora, `/pendientes`, la salida por correo a archivo en desarrollo.

---

## 3. `avisos.json`: el catálogo nuevo

| Evento | Bot | A quién | Suena | Recordatorio | Escala | Botón | Se cierra cuando |
|---|---|---|---|---|---|---|---|
| `viaje.en_camino` (msj 1) | recepción | ALMACEN del almacén | sí | 30 min, uno | no | Contar ahora (toma el provisional) | alguien lo toma, el turno llega o el viaje vence |
| `turno.nuevo` (msj 2) | recepción | ALMACEN | solo si le toca | no | no | Atender | alguien lo atiende |
| `conteo.asignar` (msj 3) | recepción | ALMACEN | sí | 10 min | 30 min → `encargado` | Tomar | alguien lo toma |
| `llegada.lista` (msj 4) | recepción | ALMACEN | sí | 20 min | 60 min → `encargado` | Contar la llegada | empieza la llegada (primera línea guardada) |
| `llegada.confirmar` (msj 5, nuevo) | recepción | `encargado` | sí | 20 min | no | Confirmar | un encargado confirma |
| `salida.pendiente` (msj 6, nuevo) | recepción | `encargado` | no | no | no | Camión salió | se marca la salida (mini app o QR) |
| `conteo.recuento` (msj 7) | recepción | ALMACEN menos quien contó | no | no (va en el msj 9) | 24 h hábiles → `encargado` | Tomar | alguien lo toma |
| `diferencias.aviso` (msj 8, nuevo) | recepción | ALMACEN | no | no | no | — | se deciden todas las de la REC |
| `jornada.manana` (msj 9, nuevo) | recepción | ALMACEN | no | informativo | — | Ver el día | — |
| `jornada.cierre` (msj 10, nuevo) | recepción | `encargado` | sí | no | no | Cancelar turnos · Ver | se cancelan o se atienden |
| `etapa.en_camino` (nuevo) | recepción | `compras`, `contabilidad` | sí | informativo | — | Ver | — |
| `etapa.llego` (nuevo, + correo) | recepción | `compras`, `contabilidad` | sí | informativo | — | Ver | — |
| `etapa.contando` (nuevo) | recepción | `compras`, `contabilidad` | sí | informativo | — | Ver | — |
| `etapa.recibiendo` (nuevo) | recepción | `compras`, `contabilidad` | sí | informativo | — | Ver | — |
| `etapa.finalizada` (nuevo, + correo) | recepción | `compras`, `contabilidad` | sí | informativo | — | Ver | — |
| `etapa.excepcion` (nuevo) | recepción | `compras` | sí | informativo | — | Ver | — |
| `no_esperado.autorizar` | recepción | COMPRAS / `compras` | sí | 4 h | no | Autorizar · Rechazar | Compras decide |
| `conduce.devolucion` (nuevo, documento) | recepción | `encargado` del almacén y COMPRAS / `compras` | no | informativo | — | (el PDF) | — |
| `diferencia.decidir` | auditoría | `auditor` | — | — | — | Ver | se decide (en el WMS) |
| `ajuste.aprobar` | auditoría | GERENCIA / `aprobador_ajustes` | — | — | — | Ver | se aprueba o rechaza (en el WMS) |
| `ajuste.referencia`, `investigacion.asignada`, `investigacion.vence`, `diferencia.menor_acumulada`, `entrada.pendiente`, `resumen.diario` | auditoría | (como hoy) | — | — | — | Ver | (como hoy) |

Los roles de oficina reciben por la función (`compras`, `contabilidad`) **o** por el rol del WMS (COMPRAS; GERENCIA y FINANZAS para las vistas de oficina), como ya hace `identidad.destinatarios`. Los de `bot: "auditoria"` no llevan recordatorio ni escalamiento en este bot.

---

## 4. Rol Operativo (almacén del 101)

### 4.1 La función `encargado`

- Se agrega a `identidad.FUNCIONES` y a «Vínculos y funciones» (ADMIN la asigna por almacén).
- Al instalar: Lidia Caso (6) y Clara Inventada (7) con `encargado` en el 101; en desarrollo también el usuario 2. Un script `turnos/preparar_funciones.py` lo deja hecho y registra quién lo asignó.
- Acciones nuevas en `ACCIONES`: `confirmar_llegada`, `camion_salio` (hoy «salida» la hace cualquiera con `atender`), `cancelar_turnos_cierre`: solo `encargado` (por almacén) y ADMIN. `decidir_diferencia` pasa a la función `auditor` (ningún rol); el ADMIN conserva su llave universal, así que también decide (D1). `aprobar_ajuste` sigue en GERENCIA o `aprobador_ajustes`.

### 4.2 Las reglas, mensaje por mensaje

- **Msj 1, contar antes de que llegue.** Se emite al avisar «voy de camino» si el viaje tiene mercancía que contar (nace el provisional); «Contar ahora» = tomar el provisional. Un viaje sin OC con mercancía no avisa al almacén (nada que contar; decisión D11). Se cierra cuando alguien lo toma, cuando el turno del viaje se registra en la puerta (`viajes.cumplir_con_turno`) o cuando vence.
- **Msj 2, «Atender» suena cuando le toca.** Muelle libre = turnos en `atencion` < `capacidad` del almacén. Al registrar el turno: con muelle ocupado, el mensaje sale **sin sonido**; con muelle libre, con sonido. Cuando un turno deja el muelle (atendido, rechazado, cancelado o soltado), `atencion.py` busca el siguiente en espera por hora de llegada y le **reenvía** su mensaje con sonido (borra el silencioso). Sin recordatorio ni escalamiento durante el día.
- **Msj 3, quién cuenta el estante.** `existencia.nacer` deja de avisar. Después de crear la REC, la pantalla pregunta «¿Quién cuenta el estante? Lo cuento yo / Avisar al equipo» (`POST /app/recepcion/<id>/estante`). «Lo cuento yo» toma el conteo para esa persona y abre la pantalla de conteo, sin mensaje; «Avisar al equipo» emite el mensaje 3. Si la REC heredó el conteo provisional, no hay pregunta: la ficha lo dice y la llegada queda lista.
- **Msj 4, contar lo que baja.** Al terminar el conteo del estante (o al heredar el provisional), a todo el equipo del almacén menos quien acaba de terminarlo en la mini app. Se cierra al guardar la primera línea de la llegada (hoy se cierra al confirmar).
- **Msj 5 y la llegada en dos pasos.** La llegada se parte: (a) **contar** la llegada, cualquiera del equipo, a ciegas, como hoy, hasta «Terminé de contar» (todo contado, averías con foto): la REC pasa al estado nuevo **«Llegada contada»**; (b) **confirmar**, un encargado: ve esperado contra recibido, la clasificación que calcula el servicio (completa, incompleta, con sobrante), decide qué se hace con lo que llegó de más (bonificación o vuelve en el camión) y pone el conduce si falta mercancía; la REC queda «Recibida» y viaja al WMS como hoy. Si quien contó es encargado, al terminar pasa derecho a la confirmación, sin mensaje. Con la clasificación sigue la regla del 21/10 (D3): el servicio la calcula; si el encargado marca otra, la pantalla le dice en qué renglón no cuadra y no deja confirmar hasta corregir. Lo que vuelve en el camión (sobrante marcado como devuelto) genera el conduce de devolución en PDF (sección 5.5).
- **Msj 6.** 30 min después de «Recibida» sin salida: a los encargados, sin sonido. «Camión salió» solo encargados o el chofer con su QR.
- **Msj 7, el recuento.** Sin sonido, sin recordatorio; entra en el mensaje 9 de la mañana; a las 24 h hábiles escala a los encargados.
- **Msj 8, diferencias en la recepción.** Cuando el recuento confirma diferencias: un mensaje por REC a todo el almacén (productos, sin cantidades en dinero), sin botón. Se cierra (se borra) cuando todas sus diferencias salen de pendientes. La decisión es del auditor en el WMS; su aviso va por el bot de auditoría.
- **Msj 9, «Hoy en el 101».** 9:45 en días hábiles: camiones esperados (viajes avisados, citas y probables de `citas.py`), recuentos pendientes, recepciones con diferencias abiertas; botón «Ver el día». Si no hay nada, no se manda.
- **Msj 10, turnos al cierre.** A la hora de cierre del almacén, si quedan turnos en espera o en atención: a los encargados, con sonido. «Cancelar turnos» los cancela con el motivo «fin del día» (la página del chofer lo muestra en su siguiente consulta, como cualquier cancelación). «Ver» abre Camiones de hoy.
- **Lo que el almacén nunca ve**: dinero, el stock del SIC, lo esperado mientras cuenta, y los anuncios de etapa.

### 4.3 Las cantidades ocultas (`identidad.cantidades_visibles(perfil, rec)`)

Una sola regla, usada por las plantillas y por las respuestas JSON: las cantidades esperadas (pendiente de la OC, esperado por línea y por OC, sobrantes) se muestran si el perfil **no es solo ALMACEN** (ADMIN, oficina, auditor), si la REC ya está **Recibida**, o si el perfil es **encargado** del almacén y la REC está en **«Llegada contada»** (la pantalla de confirmación). Se aplica en:

- Atender (`turno.html` y `atencion.productos`): la lista de productos sin la columna de pendiente ni el pendiente por OC.
- La ficha (`recepcion.html`): sin esperado hasta confirmar; el resumen de la llegada solo con lo contado.
- La llegada (`llegada.html`, `/llegada/<id>/resumen`): los faltantes sin cantidades (ya), los sobrantes con cantidad solo en la confirmación del encargado.
- El conteo (`conteo.html`): ya no muestra esperado ni stock ni costo; el resultado al finalizar se da en cantidades.
- Diferencias (`diferencia.html`, `diferencias.html`): sin montos para el almacén.

Un **banco de ocultamiento** (`banco_ocultamiento.py`) recorre todas las pantallas y respuestas JSON como un usuario ALMACEN sin funciones, antes de confirmar la llegada, y falla si aparece cualquier esperado, pendiente, stock, costo o RD$.

### 4.4 Pantallas

| Pantalla | Cambio |
|---|---|
| **Inicio** (`inicio.html`) | Como máximo 3 tareas (primero lo que tiene a medias), cada una con su botón. Debajo, dos líneas: «Del equipo · N sin tomar» (conteos por tomar y llegadas listas de su almacén que nadie tomó) y «Camiones hoy · N» (abre Camiones). Sin números en cero, sin «Hoy en el almacén», sin Administración (el ADMIN la conserva en su inicio). |
| **Camiones de hoy** (`camiones.html`, reemplaza a `cola.html`) | En camino (viajes), en la puerta (espera y atención), en patio (recibidos sin salida; «Camión salió» solo encargados); los recibidos, plegados. Sin facturas ni montos. `/app/cola` redirige. |
| **Atender** (`turno.html`) | Con OC marcada por el chofer (viaje o puerta): la OC con sus productos premarcados y «Crear la recepción» en un toque. Sin OC: tres pasos, uno por pantalla (`?paso=1` proveedor, `2` productos, `3` no esperados). Chofer y factura en una línea plegada. Nunca el pendiente de la OC. Al crear la REC, la pregunta de quién cuenta. |
| **Ficha** (`recepcion.html`, `ficha.py`) | Lo hecho en una línea, el paso actual en grande, lo que falta en gris. Pasos: atención · estante · llegada (contar) · confirmación del encargado · salida · recuento · diferencias · entrada en el ERP. Productos e historial plegados. Sin dinero; sin esperado antes de confirmar. |
| **Conteo** (`conteo.html`, `captura.js`) | Cabecera de una línea, buscador, **un producto a la vez** (siguiente/anterior, saltar con el buscador; la captura por línea con `fetch` sigue). El recuento dice por qué existe (plegado) y marca lo que llegó sin entrada en el SIC (ya). Resultado en cantidades. |
| **Llegada** (`llegada.html`) | Contar: lo recibido; «¿Algo dañado?» abre averiado y foto; los no esperados en un paso aparte; «Terminé de contar». Confirmar (encargado, con el conteo cerrado): esperado contra recibido, clasificación, sobrantes, conduce, «Confirmar la llegada». |
| **Diferencias** (`diferencias.html`, `diferencia.html`) | Solo consulta, por recepción: producto, cantidad, estado y quién la tiene. Sin montos ni botones. |

---

## 5. Roles Compras y Contabilidad

### 5.1 Anuncios de etapa (`etapa.*`)

Un mensaje por etapa, con sonido, botón [Ver] que abre la ficha de oficina. Se emiten desde el proceso que ya existe: `viajes.avisar` (en camino), `almacen.crear_turno` vía `atencion.turno_nuevo` (llegó), `existencia.tomar` del conteo de existencia (contando; no si heredó el provisional), `recibo.guardar` primera línea (recibiendo), `recibo.confirmar` (finalizada: completa, incompleta o con sobrante y cuántos productos), `viajes.vencer` / `atencion.rechazar` / `jornada.cierre` (excepciones, solo Compras).

### 5.2 Correos (`correos.py`, nuevo; salen por el canal `correo` del avisador)

- **Al llegar**: la foto de la factura (adjunta, D8), las OC, el chofer y la placa.
- **Al finalizar**: la REC con el texto «Compras: al registrar la entrada en el SIC, ponga <REC> en Referencia»; la factura, las OC, las horas de llegada y salida, quién confirmó; por producto esperado, recibido, averiado y **el valor en RD$ de lo faltante y lo averiado a precio de la OC** (columna `Costo` de `TsupOrdenesComprasDetalle`, confirmada en el SIC; solo SELECT, se lee al confirmar y se guarda en `rec.linea.costo_oc` para no volver a consultar); los no esperados y su estado; lo que llegó de más y qué se decidió; las fotos de la factura, del conduce firmado y de las averías, y el conduce de devolución en PDF si lo hubo, **todos como adjuntos** (D8).
- Destinatarios: funciones `compras` y `contabilidad`, y los roles COMPRAS y FINANZAS con correo. En desarrollo a archivo (`turnos/datos/salida/`, con los adjuntos en una carpeta al lado); en producción por n8n, que baja cada adjunto del servicio por su URL con la clave de la API y lo adjunta (sección 2, punto 10).

### 5.3 Ficha de oficina (`/app/oficina/<rec_id>`, solo lectura)

- Etapas con su hora, la foto de la factura, las OC; después de confirmada la llegada, esperado, recibido y averiado por producto con fotos y RD$ de lo faltante y lo averiado; la REC con un botón «Copiar»; el estado de la entrada en el SIC (pendiente o ligada con su número).
- Nunca los conteos del estante ni las diferencias de inventario.
- `/app/oficina/viaje/<id>` y `/app/oficina/turno/<id>` muestran las etapas conocidas hasta ahí y redirigen a la REC cuando existe (los anuncios «viene de camino» y «llegó» ocurren antes de la REC).
- Permiso nuevo `ver_oficina`: roles COMPRAS, GERENCIA, FINANZAS; funciones `compras`, `contabilidad`, `aprobador_ajustes`; ADMIN.
- El inicio de la oficina: «Camiones de hoy» por etapa; para Compras, arriba, «Por autorizar · N no esperados».
- Se quita de la ficha el bloque de «sobrante retenido» para Compras (`decidir_sobrante` queda solo para lo recibido antes del 21/10, por la API).

### 5.4 Tareas

- **Compras**: Autorizar / Rechazar en el mismo mensaje, sin abrir nada. «Rechazar» no pide nota (D4): la línea queda «rechazada desde el bot por <nombre>» y el servicio emite el conduce de devolución (5.5). Desde la ficha de oficina se puede escribir una nota, opcional. Recordatorio a las 4 h, sin escalamiento.
- **Contabilidad**: ninguna.

### 5.5 El conduce de devolución (PDF)

- **Cuándo** (D4b): cuando Compras rechaza un no esperado (desde el bot o la ficha) y cuando el encargado confirma la llegada con un sobrante marcado «vuelve en el camión». Un conduce por recepción y evento, con todas las líneas que vuelven en ese momento.
- **Qué lleva**: el nombre de la empresa (`empresa.json`), «Conduce de devolución» con su número (`REC-… / n`), fecha y hora, proveedor y RNC, factura, OC, chofer, placa y turno; la tabla código · descripción · cantidad · UMB · motivo («No esperado: rechazado por Compras (<nombre>)» o «Llegó de más: no recibido»); quién lo emite; dos renglones de firma (entrega almacén / recibe chofer). **Sin montos**: es un conduce, no una nota de crédito.
- **Cómo se hace** (D4c): `conduce_pdf.py` con **fpdf2** instalado en `turnos\.venv` (pura Python, MIT, sin dependencias). Es la única biblioteca nueva de la etapa.
- **A dónde va**: se guarda en la tabla nueva `rec.documento` (id, `rec_id`, tipo, líneas, bytes, sha256, creado por y cuándo); sale como documento por Telegram (evento `conduce.devolucion`) a los encargados del almacén, que lo imprimen, y a Compras, como constancia; se descarga desde la ficha del almacén, la ficha de oficina y el expediente (`/app/rec/<id>/documento/<doc_id>`, con el permiso `ver`); va adjunto al correo «finalizada». No viaja al WMS (no es una foto de `rec.fotos`).

---

## 6. Rol Gerencial y rol Admin

- **Gerencial** (rol GERENCIA o función `aprobador_ajustes`): no recibe nada por este bot. `ajuste.aprobar` sin botones pasa al bot de auditoría; el resumen de las 18:30 desaparece. En la mini app ve la ficha de oficina y el expediente.
- **Admin**: solo los «(auditoría)» de la transición. Conserva «Vínculos y funciones» con la función `encargado`.

---

## 7. Lo que se quita y cómo funciona la transición

- Se quitan del código: `texto_*` repartidos (van a `mensajes.py`), los botones Aprobar/Rechazar del bot, la edición «lo tomó» (es el borrado), el resumen diario del bot de recepción (`resumen.py` queda y se emite como `bot: auditoria`), `vinculo.nuevo`, `entrada.ligada`, `entrega.incompleta`, `entrega.sobrante`, `respaldo.fallido` (sigue en la cola del WMS y en `/salud`), `turno.rechazado` y `viaje.vencido` como avisos propios (son excepciones de etapa).
- `rutas.json` pierde las acciones `aprobar`, `rechazar`, `referencia`, `investigar`, `sobrante` y gana `confirmar`, `salio`, `cancelar_turnos`, `ver_oficina`.
- `transicion_auditoria: true` desde el primer día; se apaga cuando el bot de auditoría cubra esos eventos (otro prompt). Mientras tanto el ADMIN recibe «(auditoría) …» con [Ver] y nada se pierde.
- Los eventos abiertos de tipos que desaparecen se cierran al arrancar la versión nueva con `atendido_con = "etapa5"` (sus mensajes se editan a la línea gris).

---

## 8. El WMS (clon V40)

1. **Permisos en Diferencias**: `sincronizar` devuelve `funciones: {usuario_id: [funcion, …]}` (solo las de recepción, sin datos personales); `turnosRecoger` lo deja en caché; `diferenciasListar` devuelve `usuario.puedeDecidir` (función `auditor` o ADMIN según D1) y `usuario.puedeAprobar` (GERENCIA o `aprobador_ajustes`); `JS_Diferencias.html` enseña los botones solo a quien puede y `diferenciaDecidir` lo comprueba antes de mandar. El servicio sigue comprobando (`decidir_diferencia` → `auditor`).
2. Nada más cambia en el WMS: el estado «Llegada contada» no viaja (las copias salen al confirmar, como hoy). Pruebas Node (`pruebas_wms/*.test.js`) y `banco_render.js` antes de cada push; despliegue en la implementación existente del clon (@99).

---

## 9. Expediente de una recepción (para el bot de auditoría)

- `/app/expediente/<rec_id>`, solo lectura: la línea de tiempo completa desde `bit.movimiento` (turno, viaje, REC, conteos, líneas, diferencias: quién, cuándo, desde dónde: mini app, bot, WMS, sistema); las banderas (incompleta, con sobrante, no esperado, recuento, diferencias, entrada pendiente, fuera de horario, sin OC); **plegado**: la evidencia (foto del SIC, conteo y recuento con quién, diferencias en unidades y RD$, fotos), los avisos enviados con su tiempo de respuesta (`av.evento.atendido_en − av.aviso.enviado_en`), las copias al WMS (`copia.cambio`), la entrada del ERP.
- Acceso: con sesión, ADMIN y Gerencial; o con un **enlace de un solo uso** (`id.enlace_expediente`: hash del token, `rec_id`, creado, vence a las 24 h, usado). Al abrirlo se consume y deja una cookie de 30 min para ese expediente (para que carguen las fotos).
- `POST /api/v1/expediente/enlace {"rec_id"}` con `X-Turnos-Clave` devuelve `{url, vence_en}`; es lo que el lado de auditoría va a pedir.

---

## 10. Datos

### 10.1 Vistas `aud` (`sql/016_aud.sql`)

Solo lectura, el contrato con la auditoría y el análisis: `aud.recepciones`, `aud.lineas`, `aud.turnos`, `aud.viajes`, `aud.conteos`, `aud.conteo_lineas`, `aud.diferencias`, `aud.ajustes`, `aud.investigaciones`, `aud.entregas`, `aud.avisos` (evento + aviso, con `tiempo_respuesta_min`), `aud.movimientos`, `aud.copias`, `aud.salud` (lo de `turnos.meta`). Sin fotos (bytes) ni direcciones de Telegram. Cada vista y columna documentada en `planificacion/etapa-05/diccionario-aud.md`. Se crean también en la base de pruebas con el prefijo, como todo lo demás.

**El login** (D6, aprobado): la instancia pasa a modo mixto en la fase E6, con el servicio parado: la clave `LoginMode = 2` en el registro de la instancia (`HKLM\SOFTWARE\Microsoft\Microsoft SQL Server\<instancia>\MSSQLServer`) y el reinicio de `MSSQL$SQLEXPRESS`; es reversible (`LoginMode = 1`). Después `preparar_base.py` crea el login `aud_lector` (contraseña generada por `preparar.py` en `turnos/.env` como `TURNOS_AUD_CLAVE`, nunca mostrada), su usuario en la base y `GRANT SELECT ON SCHEMA::aud`, y nada más: ni `rec`, ni `id`, ni `bit`. El banco `banco_aud.py` entra con ese login y comprueba que lee `aud` y que un `SELECT` sobre `rec` o un `UPDATE` fallan. Excel: Datos → Obtener datos → Desde SQL Server, servidor `localhost\SQLEXPRESS`, base `Recepcion`, credenciales de base de datos `aud_lector`, elegir las vistas `aud.*`; lo pruebo y lo documento con capturas en `diccionario-aud.md`. En la base de pruebas (prefijo) no se crea login.

### 10.2 Respaldo fuera de esta PC

`TURNOS_RESPALDO_COPIA_DIR = G:\Mi unidad\Recepcion\respaldos` (D7; la carpeta se crea si no existe y el valor se cambia en `turnos/.env`). Después del `RESTORE VERIFYONLY`, `respaldo.py` copia el `.bak`, comprueba el tamaño y conserva 30 en la copia; el resultado queda en `turnos.meta` (`respaldo_copia_ultimo`, `respaldo_copia_error`) y, si falla, en `bit.error` y el registro. La copia nunca frena el respaldo local. El banco usa una carpeta de prueba, no la de Drive.

### 10.3 `/api/v1/salud`

Con la clave de la API (n8n la manda en la cabecera). Devuelve `ok` y `alertas`, y por bloque: `base` (responde, ms), `respaldo` (último, archivo, error), `respaldo_copia` (último, error), `copias_wms` (pendientes, la más vieja y hace cuántos minutos), `telegram` (modo, último `getUpdates` o webhook: clave nueva `telegram_ultimo_en` en meta), `avisos` (último envío correcto, fallidos en 24 h), `sic` (última lectura buena, último error: `sic_lectura` guarda la marca), `hora`, `version`.

---

## 11. Riesgos

1. **Borrar en Telegram**: solo hasta 48 h y solo si el chat existe; después, la edición a la línea gris. Si la persona borró el chat, el borrado falla sin más y se anota.
2. **El sonido es por mensaje**: si la persona silenció el bot en su Telegram, `disable_notification = false` no lo despierta.
3. **La llegada en dos pasos** cambia el estado de la REC y a tres bancos grandes (`banco_llegada`, `banco_navegacion`, `banco_conteos`) y a la ficha; es el cambio con más código tocado. El WMS no lo nota.
4. **«Le toca»** depende de `capacidad` y de que los turnos cambien de estado por la mini app; en los almacenes en modo `wms` (202, 203) no aplica (no hay bot de atención ahí).
5. **Horas hábiles**: faltan los feriados de 2027 en `almacenes.json`.
6. **n8n** no se puede probar aquí de verdad (solo `probar_flujo.js`); el `borrar` se verifica en el servidor al importar.
7. **Adjuntos por n8n**: el webhook de n8n limita el cuerpo (16 MB por omisión); por eso los adjuntos viajan como URL y el flujo los baja del servicio con la clave. Si el servidor de n8n no alcanza al servicio por la red, los correos salen sin adjuntos y el aviso queda fallido con ese error.
8. **Las vistas `aud`** en la base de pruebas llevan prefijo; el diccionario documenta los nombres reales.
9. **El usuario de desarrollo** (todas las funciones) recibe todo: el día simulado usa usuarios de prueba por rol, no el 2. En la base real, Contabilidad y Gerencial quedan sin asignar hasta que me digas los nombres (D10): nadie recibe esos anuncios hasta entonces.
10. **Meta de mensajes** (almacén 8 o menos): con dos camiones, uno incompleto y otro con un no esperado, la proyección con estas reglas da Santa 7, Pedro 7, otra persona 6, Compras 9, Contabilidad 8, Gerencial 0, Admin solo transición. Lo que sube la cuenta es un recuento (msj 7 y 8), un camión sin salida marcada (msj 6) o turnos al cierre (msj 10): el banco lo mide con y sin.
11. **Rama**: `etapa-5` desde `corte-3`, commits pequeños, sin push al remoto (la regla 5 de siempre); `turnos/parametros/recalibracion.*` y `aperturas.json` cambiaron hoy por la recalibración de los lunes y se suben en el primer commit.
12. **Modo mixto**: el cambio pide reiniciar SQLEXPRESS (con el servicio de turnos parado, como cualquier `preparar_base.py`); la contraseña del login vive solo en `turnos/.env`. Si algún día la instancia se reinstala, `preparar_base.py` lo vuelve a dejar.
13. **fpdf2**: una biblioteca nueva en el venv; se fija la versión en `turnos/requisitos.txt` y el banco del conduce comprueba el PDF generado (texto y páginas) sin depender de un visor.

---

## 12. Pruebas

- `banco_avisos.py` (reescrito), por rol: quién recibe qué y con qué sonido, el borrado en los demás chats, la edición cuando Telegram niega el borrado, el recordatorio que reemplaza al anterior, el escalamiento con sonido, la supresión cuando la persona viene del paso anterior, «Atender» cuando le toca, los turnos al cierre, la transición `(auditoría)` encendida y apagada.
- `banco_jornada.py`: **un día simulado del 101 con dos camiones**, uno con entrega incompleta y otro con un no esperado, con Santa, Pedro, otra persona del almacén, Compras, Contabilidad, Gerencial y Admin; escribe la tabla de mensajes por persona en `resultados-pruebas.md`. Meta: almacén 8 o menos; Gerencial 0.
- `banco_ocultamiento.py`: ninguna respuesta a Operativo trae lo esperado ni lo pendiente antes de confirmar la llegada.
- `catalogo_mensajes.py` → `planificacion/etapa-05/catalogo-mensajes.md`, generado desde `mensajes.py` con datos de ejemplo, por rol.
- Capturas de cada pantalla por rol, en claro y oscuro (`escenario_capturas.py` con sesiones por rol; `/app/dev?como=<id>` solo en desarrollo), en `planificacion/etapa-05/capturas/`.
- Los bancos actuales en verde (`banco_llegada`, `banco_navegacion`, `banco_conteos`, `banco_viajes`, `banco_corte11`, `banco_miniapp`, `banco_turnos`, `banco_atencion`, `banco_recepcion`, `banco_diferencias`, `banco_entradas`, `banco_bot`, `banco_respaldo`), Node y `banco_render.js`.
- `banco_salud.py` y `banco_aud.py` (vistas, login si existe, respaldo con copia a una carpeta de prueba).

---

## 13. Fases, en orden (cada una con sus bancos en verde y su commit)

| Fase | Qué | Toca |
|---|---|---|
| E0 | El motor: `015_etapa5.sql` (suena, borrado, «Llegada contada», `encargado`, `llegada_contada_*`, `costo_oc`, `rec.documento`, `enlace_expediente`, `telegram_ultimo_en`), `avisos.json` nuevo, `eventos.py`, `repositorio_av.py`, `salidas.py` (documentos y adjuntos), `telegram_api.py` (`deleteMessage`, `sendDocument`, `disable_notification`), `telegram_falso.py`, n8n, `mensajes.py`, `banco_avisos` | motor |
| E1 | Operativo, reglas: `encargado`, permisos, «le toca», quién cuenta, llegada en dos pasos, msj 6–10 (`jornada.py`), supresión | proceso |
| E2 | Operativo, pantallas: inicio, camiones, atender en pasos, pregunta del estante, conteo uno a uno, llegada, diferencias, ocultamiento + `banco_ocultamiento` | mini app |
| E3 | Oficina: etapas, correos con adjuntos, ficha de oficina, inicio de oficina, no esperado desde el bot, el conduce de devolución en PDF (fpdf2) | oficina |
| E4 | Transición y limpieza: `bot: auditoria`, `(auditoría)`, lo que se quita, Gerencial 0 | avisos |
| E5 | Expediente y endpoint del enlace | auditoría |
| E6 | Datos: vistas `aud`, diccionario, modo mixto y login `aud_lector`, Excel, respaldo con copia a Drive, `/salud` | datos |
| E7 | WMS: permisos en Diferencias, pruebas Node, clon @99 | WMS |
| E8 | `banco_jornada`, catálogo, capturas por rol, `resultados-pruebas.md`, README de la etapa, memoria | cierre |

---

## 14. Decisiones tomadas el 02/11

- **D1.** En Diferencias del WMS deciden la función `auditor` **y cualquier ADMIN** (la llave universal se queda).
- **D2.** Al tomar una tarea, el mensaje de quien actuó se **edita** a una línea gris sin botones; el de los demás se borra.
- **D3.** La clasificación de la llegada la calcula el servicio y el encargado la confirma; si marca otra, la pantalla dice en qué renglón no cuadra y no deja confirmar.
- **D4.** «Rechazar» un no esperado desde el bot va **sin nota**; el bot emite el **conduce de devolución en PDF** para imprimirlo y que quede la constancia. **D4b.** El mismo conduce vale para lo que vuelve en el camión (sobrante devuelto). **D4c.** Se genera con **fpdf2** en `turnos\.venv`.
- **D5.** `entrada.ligada` sale del bot; se ve en la ficha de oficina y en el expediente.
- **D6.** La instancia pasa a **modo mixto** y se crea el login `aud_lector` con `SELECT` solo sobre `aud`.
- **D7.** Los respaldos se copian a `G:\Mi unidad\Recepcion\respaldos`.
- **D8.** Las fotos y el conduce van **adjuntos** a los correos.
- **D9.** Rama `etapa-5` desde `corte-3`, commits pequeños, sin push (la convención de los cortes anteriores).
- **D10.** Contabilidad y Gerencial: **usuarios de prueba por ahora**; en la base real quedan sin asignar hasta tener los nombres. Compras sigue siendo Casandra (A6).
- **D11.** Un «voy de camino» sin mercancía que contar **no avisa al almacén**; sí a la oficina.
