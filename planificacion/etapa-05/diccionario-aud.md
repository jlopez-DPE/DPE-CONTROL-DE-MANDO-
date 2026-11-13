# Diccionario de las vistas `aud` (etapa 5, E6 · 02/11/2026; etapa 6, F0 · 10/11/2026; 022 · 10/11/2026)

Las vistas del esquema `aud` de la base `Recepcion` (`turnos/sql/016_aud.sql`; `020_auditoria.sql` agrega lo que lee el bot de auditoría de la etapa 6) son el contrato de **solo lectura** con la auditoría y el análisis: Excel por ODBC con el login `aud_lector`, el bot de auditoría (otro prompt) y cualquier consulta que no deba tocar las tablas. No exponen fotos ni documentos (los bytes), direcciones de Telegram, correos, huellas, hashes ni tokens. En la base de pruebas existen con el prefijo de cada banco (`p_<banco>_aud`); el login solo existe en la base real.

Convenciones: las fechas con hora son `datetimeoffset` (zona −04:00) salvo las del turno, que son texto ISO (como las guarda `turnos.turnos`); `*_por` es el `usuario_id` del WMS (el nombre está en `aud.usuarios`); RD$ es a precio de la OC (`costo_oc`) en `lineas` y a costo del SIC (`costo_foto`) en los conteos.

## Lo de prueba: `es_prueba` (022, 10/11/2026)

Turnos, viajes y RECs llevan la marca `es_prueba`, y todo lo que cuelga de ellos la hereda. Lo marcado es prueba, no operación: el cierre no lo juzga, no lo cuenta y no lo reporta.

- **Qué queda de prueba:** lo creado antes de `piloto.inicio` (`turnos/parametros/piloto.json`). Mientras esté vacío, todo es prueba.
  - La marca nace puesta: el valor por defecto de la columna lo decide con `turnos.prueba_al_crear()`, que lee `piloto.inicio` de `turnos.meta`.
  - Al fijar el inicio, el servicio marca lo anterior y lo deja en la bitácora (entidad `piloto`, acción `antes_del_piloto`). Nunca desmarca solo.
- **La marca del Admin:** durante el piloto (hasta `piloto.fin`, vacío = sigue), el Admin marca una REC como prueba desde su ficha («Más acciones»), con motivo. Marca también su turno y queda en la bitácora (`marcada_prueba`, con el motivo).
- **Quitar la marca (024):** el Admin también la quita desde la ficha, con motivo obligatorio.
  - Quita la de la REC, la de su turno y la de su viaje (si no, la REC la heredaría de ellos). Lo demás cuelga de la REC y la sigue.
  - Queda en la bitácora (`desmarcada_prueba`). `prueba_manual = 1` dice que lo decidió el Admin, y el barrido de `piloto.inicio` ya no lo toca.
  - No se quita si la factura de la REC ya está en una REC de verdad.
- **La factura (023):** el índice único de `clave_factura` y la consulta del servicio no cuentan las RECs de prueba. Un camión de verdad con la factura de una REC de prueba entra sin rechazo.
- **Cómo se hereda:**
  - REC: la suya, la de su turno o la de su viaje.
  - Turno: la suya, la de su viaje o la de su REC.
  - Viaje: la suya.
  - Conteo: el de su REC o, sin REC, el de su viaje.
  - Líneas, OC por línea, conteos y sus líneas, diferencias, ajustes, investigaciones, entregas, fotos, documentos y correcciones: el de su REC o su conteo.
  - Avisos y movimientos: el de su entidad (`recepcion`, `turno`, `viaje`, `conteo`, `diferencia`, `linea`). Los de usuarios, del día o de la jornada van en 0.
  - Copias: el de su REC o su turno.
- **Dónde está:**
  - `es_prueba` (bit) es la última columna de `recepciones`, `lineas`, `lineas_oc`, `turnos`, `turno_eventos`, `viajes`, `conteos`, `conteo_lineas`, `diferencias`, `ajustes`, `investigaciones`, `entregas`, `avisos`, `movimientos`, `copias`, `documentos`, `fotos` y `correcciones`.
  - `recepciones`, `turnos` y `viajes` traen además `prueba_motivo`, `prueba_por` (`sistema` o el `usuario_id` del Admin) y `prueba_en`. Cuando la marca viene heredada, el motivo lo dice («de un turno o un viaje de prueba») y `prueba_por` y `prueba_en` van en NULL.
  - `aud.salud` trae `piloto.inicio` (ISO con zona, o vacío) y `piloto.fin` (AAAA-MM-DD, o vacío).

## Cómo entrar desde Excel

1. La instancia tiene que estar en **modo mixto** (decisión D6): `turnos\modo_mixto.ps1` como administrador (reinicia `MSSQL$SQLEXPRESS`), después `turnos\preparar.py` (deja `TURNOS_AUD_CLAVE` en `turnos\.env`) y `turnos\preparar_base.py` (crea el login `aud_lector` con esa clave y el `GRANT SELECT ON SCHEMA::aud`).
2. Excel → **Datos → Obtener datos → Desde base de datos → Desde SQL Server**: servidor `localhost\SQLEXPRESS`, base `Recepcion`; en credenciales, **Base de datos**: usuario `aud_lector`, la clave de `turnos\.env`.
3. En el navegador elegir las vistas `aud.*` (las tablas `rec`, `id`, `bit`, `turnos`, `av` y `copia` no se ven: el login no tiene permiso).
4. Pendiente de este corte: la prueba hecha en Excel con capturas, cuando la instancia pase a modo mixto (requiere una consola de administrador, que esta sesión no tiene).

## Las vistas

### `aud.recepciones` — una fila por REC

| Columna | Qué es |
|---|---|
| `rec_id` | La REC (`REC-aaaammdd-HHMM-nnn`). |
| `turno_id`, `viaje_id` | El turno de la puerta y, si avisó «voy de camino», el viaje. |
| `almacen`, `proveedor_id`, `proveedor_nombre`, `proveedor_rnc`, `factura`, `referencia` | Lo de la cabecera; `referencia` es la que lleva el WMS («REC - proveedor - dd/mm»). |
| `estado` | Creada, Existencia pendiente/en curso/con diferencia/cerrada, Llegada en curso, Llegada contada, Recibida, Cancelada. |
| `creada_en`, `creada_por`, `encargado_id` | Quién atendió y creó la REC. |
| `placa`, `placa_motivo`, `chofer`, `hora_llegada`, `hora_salida`, `salida_origen` | El transporte; la salida por `qr` o `miniapp`. |
| `llegada_iniciada_en`, `llegada_contada_en`, `llegada_contada_por` | La llegada en dos pasos (etapa 5). |
| `recibida_en`, `recibida_por`, `cerrada_en`, `cancelada_motivo`, `cancelada_por` | El cierre. |
| `entrada_erp`, `entrada_erp_id`, `entrada_erp_base`, `entrada_erp_fecha`, `entrada_erp_factura`, `entrada_erp_fuente`, `entrada_erp_en`, `entrada_avisada_en` | La entrada del ERP: `pendiente`, `avisada` (Compras recibió la tarea) o `ligada` (RecepcionID del SIC, base DPE/OPT, por `referencia` u `oc`). |
| `productos`, `no_esperados` | Cuántas líneas vinieron y cuántas eran no esperadas. |
| `entrega_tipo`, `entrega_faltantes`, `entrega_sobrantes`, `entrega_confirmada_por` | La entrega (completa, incompleta, sobrante) al confirmar. |
| `confirmar_delegado_a`, `confirmar_delegado_en`, `confirmar_delegado_motivo` | 07/11 (020): la confirmación pasó a quien contó la llegada por ausencia de los encargados: a quién, cuándo y por qué (`ausentes`: todos marcados ausentes; `sin_respuesta`: nadie confirmó en `llegada.confirmar.ausencia_min`). NULL lo normal. La R23 del cierre. |
| `entrega_sin_firma`, `entrega_testigo_id`, `entrega_testigo_confirmado_en` | 07/11 (020): el chofer se negó a firmar el conduce: 1 con la foto sin firma, el testigo del equipo y cuándo confirmó. La R24 del cierre. |

### `aud.lineas` — una fila por producto de la REC

| Columna | Qué es |
|---|---|
| `linea_id`, `rec_id`, `almacen`, `proveedor_nombre`, `rec_estado`, `orden` | La línea y su REC. |
| `master_id`, `descripcion`, `umb` | El producto (master del SIC). |
| `esperado`, `vino`, `no_esperado`, `autorizacion`, `autorizado_por`, `autorizado_en`, `comentario` | Lo esperado de las OC; si vino; el no esperado y su decisión (pendiente, autorizado, rechazado; «desde el bot» en el comentario). |
| `recibido`, `averiado`, `recibido_por`, `recibido_en` | Lo que se quedó de lo contado en la llegada (a ciegas): desde el 04/11, lo que volvió en el camión ya está restado, como la columna Q del WMS; `averiado` es la avería que se quedó (la K). |
| `sobrante`, `sobrante_tipo` | Lo que llegó de más y qué se hizo: `bonificacion` (entró) o `devuelto` (volvió en el camión). |
| `costo_oc` | El costo unitario en la OC (SIC), guardado al confirmar. |
| `falta`, `falta_rd`, `averiado_rd` | Lo que faltó (esperado − recibido, nunca negativo) y su valor; lo averiado valorado. NULL sin precio o sin contar. |
| `ocs` | Las OC de la línea en una celda («10102401, 10102405»). |
| `devuelto`, `devuelto_motivo`, `devuelto_nota` | 04/11: lo que volvió en el camión por decisión del encargado (o el no esperado rechazado por Compras), el motivo (el `id` de `turnos/parametros/devoluciones.json`) y la nota de «Otro». Lo contado de verdad es `recibido + devuelto`. Lo devuelto cuenta como `falta`. |

### `aud.lineas_oc` — el reparto de cada línea por OC
`linea_id`, `rec_id`, `master_id`, `orden_oc`, `fecha_oc`, `pendiente_sic` (lo pendiente de la OC al crear la REC), `esperado` (lo asignado a esa OC), `recibido` (lo repartido al confirmar, de la OC más vieja a la más nueva).

### `aud.turnos` — una fila por turno de la puerta
`turno_id`, `puerta`, `almacen`, `fecha`, `numero`, `llegada`, `chofer`, `placa`, `placa_motivo`, `placa_motivo_texto`, `factura`, `estado` (nuevo/entregado al WMS), `entregado_en`, `wms_id`, `proveedor_id`, `proveedor_nombre`, `empresa_texto`, `estado_cola` (espera, atencion, atendido, rechazado, cancelado), `hora_estimada`, `delante`, `fuera_de_horario`, `llamado_en`, `atencion_inicio`, `atencion_fin`, `salida`, `salida_origen`, `cancelado_por`, `atendido_por`, `viaje_id`, `ocs_declaradas` (las OC que el chofer marcó en la puerta; `ninguna` si dijo no traer), `rec_lineas`, `rec_unidades`, `creado`, `actualizado`, `fotos` (cuántas tomó el chofer), `rec_id` (la REC viva del turno).

### `aud.turno_eventos` — los eventos del turno
`evento_turno_id`, `turno_id`, `almacen`, `numero`, `tipo` (llamado, espera, atendido, rechazado, cancelado, salida), `hora`, `usuario`, `origen` (miniapp, wms, qr), `wms_id`, `recibido`.

### `aud.viajes` — «voy de camino»
`viaje_id`, `almacen`, `proveedor_id`, `proveedor_nombre`, `fecha`, `avisado_en`, `distancia_km`, `llegada_estimada`, `estimacion_fuente` (ubicacion, manual, ninguna), `estado` (en_camino, llego, vencido, cancelado), `turno_id`, `llego_en`, `vencido_en`, `cancelado_en`, `cancelado_por`, `codigo_origen` (la OC cuyo QR se escaneó), `ligado_por`, `ordenes` (las OC del viaje en una celda).

### `aud.conteos` — el conteo del estante, los recuentos y los provisionales
`conteo_id` (REC-… el del estante, RCT-… los recuentos, PRV-… los provisionales), `rec_id`, `tipo` (existencia, recuento), `numero`, `padre_id`, `almacen`, `estado` (Por tomar, Tomado, Iniciado, Finalizado, Con diferencia, Recontado, Cerrado con ajuste, En investigación, Cerrado, Cancelado, Confirmado), `provisional`, `viaje_id`, `proveedor_nombre`, `asignado_a`, `tomado_en`, `iniciado_en` (la foto del SIC), `finalizado_en`, `cerrado_en`, `motivo_cierre`, `referencia_sic`, `cerrado_por`, `contado_por`, `creado_en`, `creado_por`, `confirmado_en`, `descartado_motivo`, `heredado_de`, `heredado_por`, `productos`, `impacto_rd` (la suma de |impacto| de sus líneas).

### `aud.conteo_lineas` — cada producto contado
`conteo_id`, `rec_id`, `conteo_tipo`, `conteo_numero`, `almacen`, `master_id`, `detalle_id`, `linea_id`, `orden`, `descripcion`, `umb`, `stock_foto` (la existencia del SIC al iniciar), `costo_foto`, `foto_en`, `recibido_sin_sic` (lo recibido por otras REC sin entrada en el SIC, sumado al teórico), `sin_sic_detalle`, `contado_presentaciones` (JSON por presentación), `fisico_total` (al master), `diferencia` (físico − teórico), `impacto_rd`, `contado_por`, `contado_en`, `estado_linea` (sin_contar, contada, cerrada, menor, a_recontar, persistente, ajuste, investigacion).

### `aud.diferencias`
`dif_id`, `rec_id`, `almacen`, `master_id`, `conteo_id` (el último que la midió), `cantidad`, `impacto_rd`, `motivo_id`, `motivo_nombre`, `motivo_texto`, `salida` (ajuste, investigacion), `estado` (Menor, Persistente, Ajuste propuesto/aprobado/rechazado, Ajustada, En investigación, Investigada, Vencida), `creada_en`, `decidida_por`, `decidida_en`, `proveedor_nombre`.

### `aud.ajustes`
`ajuste_id`, `dif_id`, `rec_id`, `conteo_id`, `almacen`, `master_id`, `cantidad`, `monto_rd`, `requiere_gerencia`, `estado`, `propuesto_por`, `propuesto_en`, `aprobado_por`, `aprobado_en`, `rechazado_por`, `rechazado_en`, `rechazado_motivo`, `referencia_sic`, `referencia_por`, `referencia_en`.

### `aud.investigaciones`
`inv_id`, `dif_id`, `rec_id`, `conteo_id`, `almacen`, `master_id`, `estado`, `abierta_por`, `abierta_en`, `vence_en`, `auditor_id`, `tomada_en`, `cerrada_por`, `cerrada_en`, `hallazgo`, `accion`, `aviso_previo`, `aviso_vencida`.

### `aud.entregas` — la confirmación de la llegada
`rec_id`, `almacen`, `proveedor_nombre`, `tipo` (completa, incompleta, sobrante), `declarada`, `nota`, `foto_conduce_id`, `faltantes`, `sobrantes`, `confirmada_por`, `confirmada_en`, `decision_compras`, `decision_nota`, `decidido_por`, `decidido_en` (solo lo recibido antes del 21/10: hoy lo de más se decide en la puerta), `sin_firma`, `testigo_id`, `testigo_confirmado_en` (07/11, 020: el chofer se negó a firmar y quién lo atestiguó).

### `aud.avisos` — cada mensaje del bot, con su evento
| Columna | Qué es |
|---|---|
| `evento_id`, `tipo`, `entidad`, `entidad_id`, `almacen`, `creado_en` | El evento (`turno.nuevo`, `conteo.asignar`, `llegada.lista`, `etapa.*`, `conduce.devolucion`…) y a qué pertenece. |
| `atendido_en`, `atendido_por`, `atendido_con` | Quién lo cerró y con qué acción (`sistema` + `informativo` cuando se cierra solo al salir; `etapa5` lo retirado al arrancar). |
| `aviso_id`, `destinatario_id`, `canal` (telegram, correo), `clase` (aviso, recordatorio, escalamiento, edicion, borrado), `estado` (pendiente, enviado, retirado, cancelado, fallido), `programado_para`, `enviado_en`, `intentos`, `error`, `suena`, `texto` | Cada mensaje. Sin la dirección (chat de Telegram o correo). |
| `tiempo_respuesta_min` | Minutos entre la salida del aviso (clase `aviso`) y la atención por una persona; NULL en los informativos y en lo que cerró el sistema. |

### `aud.movimientos` — la bitácora
`mov_id`, `ts`, `entidad` (recepcion, conteo, linea, diferencia, ajuste, investigacion, usuario, turno), `entidad_id`, `accion`, `de_estado`, `a_estado`, `actor_id`, `actor_origen` (miniapp, bot, wms, sistema, api, enlace), `datos` (JSON).

Etapa 6 (F0): el intento de crear una REC con una factura que ya está en otra queda con `entidad` = `turno`, `entidad_id` = el turno, `accion` = `factura_repetida`, `a_estado` = la REC que ya la tiene, `actor_id` = quien lo intentó y `datos` = `{rec_existente, factura, proveedor_id, proveedor_nombre, almacen, numero}`. La REC no se crea. La R16 del cierre.

### `aud.copias` — lo que viaja al WMS
`seq`, `tipo` (rec.crear, rec.fotos, rec.llegada, rec.no_esperado, rec.entrada_erp, turno.estado, oc.enlace…), `rec_id`, `turno_id`, `almacen`, `creado_en`, `aplicado_en`, `aplicado_por`, `datos_largo`, `datos` (JSON).

### `aud.documentos` — el conduce de devolución en PDF (sin los bytes)
`documento_id`, `rec_id`, `tipo` (conduce_devolucion), `numero` (REC / n), `folio` (04/11: el número del conduce, DEV-<almacén>-NNNNNN, consecutivo por almacén; vacío en los anteriores), `lineas` (JSON: master, descripción, cantidad, UMB, motivo, clase), `nombre`, `mime`, `bytes`, `sha256`, `creado_por`, `creado_en`, `origen` (miniapp, bot).

### `aud.fotos` — las fotos de la REC (sin los bytes)
`foto_id`, `rec_id`, `uso` (factura, averia, conduce, otro), `linea_id`, `tipo`, `bytes`, `sha256`, `subida_por`, `subida_en`, `url_wms`, `con_datos` (0 cuando la retención ya borró los bytes).

### `aud.usuarios` — la copia de WMS_Usuarios, sin datos de contacto
`usuario_id`, `nombre`, `rol` (ADMIN, ALMACEN, COMPRAS, GERENCIA, FINANZAS), `almacenes`, `activo`, `copiado_en`, `funciones` (las de recepción: `encargado 101`, `auditor`, `compras`, `contabilidad`, `aprobador_ajustes`), `con_telegram`.

### `aud.errores` — `bit.error`
`error_id`, `ts`, `donde` (p. ej. `respaldo copia`, `aviso <id>`), `detalle`.

### `aud.salud` — `turnos.meta`
`clave`, `valor`: `respaldo_ultimo`, `respaldo_archivo`, `respaldo_error`, `respaldo_copia_ultimo`, `respaldo_copia_destino`, `respaldo_copia_error`, `telegram_ultimo_en`, `telegram_offset`, `entrada_erp_revisado`, `jornada_manana_<alm>`, `jornada_cierre_<alm>`, `resumen_diario_*`, `agenda_dia` (el día en que se escribió `aud.agenda`), `conteos.recuento_misma_persona` (`1` o `0`, copia de `turnos/parametros/conteos.json`: con `1` la R18 del cierre va en «modo prueba»), `piloto.inicio` y `piloto.fin` (022)… Lo mismo que resume `GET /api/v1/salud`.

### `aud.agenda` — los camiones esperados el próximo día hábil (etapa 6, F0)
`fecha` (el próximo día hábil cuando se calculó), `almacen`, `proveedor`, `origen` (`en_camino`, `acordada`, `por_oc`, `habitual`), `hora` (la habitual, HH:MM, si se sabe), `franja` (P25–P75 de la hora), `orden` (la OC que se espera, si la hay), `calculado_en`. La escribe la jornada del servicio una vez por día a la `agenda_hora` de `avisos.json` (17:00), para todos los almacenes, desde `citas.json` y los proveedores del WMS (lo mismo que la TV de mañana); reemplaza lo de ese día y almacén. Es lo que lee «Lo que viene» del cierre de gerencia.
