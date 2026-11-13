# Catálogo de mensajes del bot de recepción (etapa 5 · generado el 07/11/2026 10:32 por `turnos/catalogo_mensajes.py`)

Cada mensaje tiene dos líneas: qué hacer o qué pasó (con el proveedor) y el contexto. El almacén va al final de la línea 2 solo para quien no tiene exactamente esa puerta. Al atender, el mensaje de quien actuó se edita a una línea gris y los de los demás se borran; el recordatorio reemplaza al anterior; el escalamiento sale con sonido. A quién, el sonido y los plazos salen de `turnos/parametros/avisos.json`; los textos, de `turnos/mensajes.py` (aquí con datos de ejemplo).


## Operativo (el almacén)

| Nº | Evento | Texto en Telegram | A quién | Sonido | Recordatorio | Escalamiento | Canales | Botones | Nota |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `viaje.en_camino` | **Contar antes de que llegue PLASTIFAR SA**<br>3 productos · llega ~09:05 | ALMACEN | sí | 30 min | — | telegram | Contar ahora · Ver | Solo cuando hay conteo provisional que tomar (D11). |
| 2 | `turno.nuevo` | **Atender a PLASTIFAR SA**<br>Turno 3 · llegó 09:10 · OC 10102401 | ALMACEN | sí | — | — | telegram | Atender | Suena solo cuando le toca (muelle libre y nadie delante); al liberarse el muelle vuelve a salir con sonido. |
| 3 | `conteo.asignar` | **Contar el estante de PLASTIFAR SA**<br>3 productos · turno 3 | ALMACEN | sí | 10 min | 30 min → función encargado | telegram | Tomar | Lo pide quien atendió («Avisar al equipo»); a todos menos a quien lo pidió. |
| 4 | `llegada.lista` | **Contar lo que baja de PLASTIFAR SA**<br>3 productos · turno 3 | ALMACEN | sí | 20 min | 60 min → función encargado | telegram | Contar la llegada | Cuando el estante terminó; no a quien lo contó (está en la mini app). |
| 5 | `llegada.confirmar` | **Confirmar la llegada de PLASTIFAR SA**<br>la contó Otto · 3 productos | función encargado | sí | 20 min | — | telegram | Confirmar | A los encargados, cuando quien contó la llegada no puede confirmarla. |
| 6 | `salida.pendiente` | **¿Ya salió el camión de PLASTIFAR SA?**<br>recibido a las 10:30 | función encargado | no | — | — | telegram | Salió | 30 minutos después de recibir sin salida, solo al encargado que confirmó esa llegada (06/11; si ya no tiene vínculo activo, a los demás encargados); se cierra con la salida (mini app, bot o QR). |
| 7 | `conteo.recuento` | **Recontar 1 producto de PLASTIFAR SA**<br>contó Otto | ALMACEN | no | — | 24 h hábiles → función encargado | telegram | Tomar | No lo recibe quien contó el estante. |
| 8 | `diferencias.aviso` | **Diferencias en la recepción de PLASTIFAR SA**<br>VASO #7, BANDEJA #1 | ALMACEN | no | — | — | telegram | — | Uno por recepción; se cierra cuando se deciden todas en el WMS. |
| 9 | `jornada.manana` | **Hoy en el 101**<br>2 camiones esperados · 1 recuento pendiente | ALMACEN | no | — | — | telegram | — | informativo (se cierra solo). A las 9:45 en días hábiles. |
| 10 | `jornada.cierre` | **Turnos en espera al cierre**<br>2 turnos: PLASTIFAR SA, Camión de hielo | función encargado | sí | — | — | telegram | Cancelar turnos · Ver | A la hora de cierre del almacén, si quedan turnos en espera; se cierra solo cuando la cola queda vacía. |
| 11 | `devolucion.pendiente` | **Devolver CUCHARA SOPERA de PLASTIFAR SA**<br>Compras lo rechazó · cree el conduce antes de que salga el camión | función encargado | sí | — | — | telegram | Ver | 04/11: a los encargados, cuando Compras rechaza un no esperado de una REC ya recibida y el camión sigue en el patio: el conduce lo hace el encargado en la ficha. |
|  | `no_esperado.retenido` | **Lo sin OC de PLASTIFAR SA quedó retenido: Compras no decidió**<br>CUCHARA SOPERA · el camión ya salió | función encargado | no | — | — | telegram | Ver | informativo (se cierra solo). 07/11: el camión salió con lo sin OC todavía sin decidir: al encargado que confirmó (o a quien contó, si confirmó por ausencia), sin sonido. |
|  | `llegada.confirmar_ausencia` | **Confirmar la llegada de PLASTIFAR SA · por ausencia de los encargados**<br>usted la contó · 3 productos | (lo dice el código) | sí | — | — | telegram | Confirmar | 07/11: a quien contó la llegada, si ningún encargado la confirmó en 40 min (llegada.confirmar.ausencia_min). Con los encargados marcados ausentes no sale: pasa directo a la confirmación. |
|  | `conduce.testigo` | **Confirma que el chofer de PLASTIFAR SA se negó a firmar**<br>lo pide Pedro · factura A-1023 | (lo dice el código) | sí | — | — | telegram | Confirmo | 07/11: el chofer se negó a firmar el conduce: al testigo del equipo que eligió quien confirmó; hasta que toque «Confirmo», la entrega queda sin firma, con el testigo pendiente. |

## Compras y Contabilidad (la oficina)

| Nº | Evento | Texto en Telegram | A quién | Sonido | Recordatorio | Escalamiento | Canales | Botones | Nota |
|---|---|---|---|---|---|---|---|---|---|
|  | `etapa.en_camino` | **🚚 PLASTIFAR SA viene al 101**<br>OC 10102401 · llega ~09:05 | COMPRAS, FINANZAS, función compras, función contabilidad | sí | — | — | telegram | Ver | informativo (se cierra solo). La primera de las cinco etapas (viene de camino, llegó, contando, recibiendo, finalizada): siempre que un chofer avisa con el QR de la OC (D11), aunque no haya nada que contar antes. Sin correo. |
|  | `etapa.llego` | **PLASTIFAR SA llegó al 101**<br>turno 3 · factura A-1023 | COMPRAS, FINANZAS, función compras, función contabilidad | sí | — | — | telegram, correo | Ver | informativo (se cierra solo). También por correo, con la foto de la factura adjunta. |
|  | `etapa.contando` | **PLASTIFAR SA · contando el estante**<br>3 productos | COMPRAS, FINANZAS, función compras, función contabilidad | sí | — | — | telegram | Ver | informativo (se cierra solo). Una vez por recepción. |
|  | `etapa.recibiendo` | **PLASTIFAR SA · recibiendo del camión**<br>factura A-1023 | COMPRAS, FINANZAS, función compras, función contabilidad | sí | — | — | telegram | Ver | informativo (se cierra solo). Al guardar la primera línea de la llegada. |
|  | `etapa.finalizada` | **PLASTIFAR SA · recepción finalizada**<br>incompleta: 2 productos | COMPRAS, FINANZAS, función compras, función contabilidad | sí | — | — | telegram, correo | Ver | informativo (se cierra solo). También por correo: la REC para la Referencia, RD$ a precio de la OC, fotos y conduce adjuntos. |
|  | `etapa.finalizada` | **PLASTIFAR SA · recepción finalizada**<br>incompleta: 2 productos · el chofer se negó a firmar · testigo: Ana | COMPRAS, FINANZAS, función compras, función contabilidad | sí | — | — | telegram, correo | Ver | informativo (se cierra solo). 07/11: cuando el chofer se negó a firmar el conduce (también en el correo de cierre). |
|  | `etapa.excepcion` | **PLASTIFAR SA no llegó**<br>el aviso de las 08:30 venció | COMPRAS, función compras | sí | — | — | telegram | Ver | informativo (se cierra solo). Solo Compras. También «rechazado sin OC» y «turno cancelado al cierre»: |
|  | `etapa.excepcion` | **PLASTIFAR SA · rechazado sin OC**<br>turno 3 · Trae mercancía sin OC | COMPRAS, función compras | sí | — | — | telegram | Ver | informativo (se cierra solo). |
|  | `etapa.excepcion` | **PLASTIFAR SA · turno cancelado al cierre**<br>turno 3 | COMPRAS, función compras | sí | — | — | telegram | Ver | informativo (se cierra solo). |
|  | `no_esperado.autorizar` | **No esperado de PLASTIFAR SA**<br>CUCHARA SOPERA · (5000) | COMPRAS, función compras | sí | 240 min | — | telegram | Autorizar · Rechazar | Solo Compras. «Rechazar» va sin nota (D4) y el servicio emite el conduce de devolución. |
|  | `no_esperado.autorizar` | **No esperado de PLASTIFAR SA**<br>CUCHARA SOPERA · (5000) · el camión sigue en el patio | COMPRAS, función compras | sí | 240 min | — | telegram | Autorizar · Rechazar | 07/11: con el camión todavía en el patio, el recordatorio sale a los 15 min (recordar_patio_min), no a las 4 h; al salir el camión vuelve el plazo normal. |
|  | `conduce.devolucion` | **Conduce de devolución DEV-101-000123 · PLASTIFAR SA**<br>2 productos vuelven en el camión · Avería en el transporte, No esperado rechazado por Compras | COMPRAS, función encargado, función compras | no | — | — | telegram | Ver | informativo (se cierra solo). Sale como documento (el PDF) al encargado que confirmó la llegada (06/11; sin vínculo activo, a los demás encargados), a Compras y a quien lo crea. |

## Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)

| Nº | Evento | Texto en Telegram | A quién | Sonido | Recordatorio | Escalamiento | Canales | Botones | Nota |
|---|---|---|---|---|---|---|---|---|---|
|  | `diferencia.decidir` | (auditoría) **Decidir la diferencia de PLASTIFAR SA**<br>VASO #7 −5 UNIDAD · RD$ 242 | Admin / auditor | sí | — | — | telegram | Decidir | Se decide en el WMS (solo la función auditor; el almacén no ve montos). |
|  | `conteo.corregido` | (auditoría) **Conteo corregido después de ver lo esperado · PLASTIFAR SA**<br>1 producto · Error al teclear | Admin / auditor | sí | — | — | telegram | Ver | informativo (se cierra solo). 05/11: bandera alta, al confirmar una llegada que se reabrió y cambió después de ver lo esperado; el expediente muestra el original y el corregido de cada línea. |
|  | `conduce.sin_firma` | (auditoría) **Chofer se negó a firmar · PLASTIFAR SA**<br>testigo: Ana · conduce sin firma | Admin / auditor | sí | — | — | telegram | Ver | informativo (se cierra solo). 07/11: el conduce quedó sin firma, con testigo. |
|  | `llegada.confirmo_conto` | (auditoría) **Confirmó quien contó · PLASTIFAR SA**<br>Otto · ningún encargado confirmó a tiempo | Admin / auditor | sí | — | — | telegram | Ver | informativo (se cierra solo). 07/11: la llegada la confirmó quien la contó, por ausencia de los encargados (marcados ausentes, o sin respuesta en 40 min). |
|  | `ajuste.aprobar` | (auditoría) **Aprobar el ajuste de PLASTIFAR SA · RD$ 4,800**<br>VASO #7 −5 UNIDAD · motivo: Entrada sin registrar | Admin / auditor (transición) · después: GERENCIA, función aprobador_ajustes | sí | — | — | telegram | Ver | Se aprueba en el WMS. |
|  | `ajuste.referencia` | (auditoría) **Registrar la referencia del SIC**<br>PLASTIFAR SA · VASO #7 −5 UNIDAD · ajuste aprobado | Admin / auditor | sí | — | — | telegram | Ver |  |
|  | `investigacion.asignada` | (auditoría) **Investigar la diferencia de PLASTIFAR SA**<br>VASO #7 −5 UNIDAD · vence el 03/11 | Admin / auditor | sí | — | — | telegram | Ver |  |
|  | `investigacion.vence` | (auditoría) **La investigación vence mañana (03/11)**<br>PLASTIFAR SA · VASO #7 −5 UNIDAD | Admin / auditor | sí | — | — | telegram | Ver | informativo (se cierra solo). El día antes y al vencer: |
|  | `investigacion.vence` | (auditoría) **Investigación vencida (03/11) · sigue abierta**<br>PLASTIFAR SA · VASO #7 −5 UNIDAD | Admin / auditor | sí | — | — | telegram | Ver | informativo (se cierra solo). |
|  | `diferencia.menor_acumulada` | (auditoría) **Diferencias menores acumuladas · VASO #7**<br>RD$ 1,230 en 30 días · (1652) | Admin / auditor | sí | — | — | telegram | — | informativo (se cierra solo). |
|  | `entrada.pendiente` | (auditoría) **Registrar la entrada en el SIC de PLASTIFAR SA**<br>recibida el 03/11 · hace 2 días hábiles · ponga `REC-20261103-0915-001` en Referencia | Admin / auditor (transición) · después: COMPRAS, función compras | sí | — | — | telegram | Ver REC | A Compras cuando pase al bot de auditoría; hoy, al ADMIN. |

## Las líneas grises (lo que queda en el chat de quien actuó)

| Nº | Evento | Texto en Telegram | A quién | Sonido | Recordatorio | Escalamiento | Canales | Botones | Nota |
|---|---|---|---|---|---|---|---|---|---|
|  | `—` | ✓ Lo tomó usted · 09:20 | — | — | — | — | — | — | El mensaje de quien actuó se edita a esto; los de los demás se borran (D2). |
|  | `—` | ✓ Lo tomó Otto · 09:20 | — | — | — | — | — | — |  |
|  | `—` | ✓ Atendido. | — | — | — | — | — | — | Cuando un aviso se retira sin edición propia (o al arrancar, lo de avisos que ya no existen). |
|  | `—` | ↓ Este aviso sigue más abajo. | — | — | — | — | — | — | Lo que deja el recordatorio o el escalamiento si Telegram no permite borrar. |

## Eventos de `avisos.json` sin texto propio aquí

- `resumen.diario`
