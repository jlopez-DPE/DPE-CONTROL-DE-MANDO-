# Diccionario de datos del servicio de recepción
Base `Recepcion` (SQL Server Express, nivel de compatibilidad 120) en `localhost\SQLEXPRESS`. Generado desde `INFORMATION_SCHEMA` con `generar_diccionario.py` el 20/10/2026 (corte 2, F7); el propósito de cada tabla viene del plan (`etapa-03/plan.md`, sección 2). Los scripts que la crean están en `turnos/sql/` y se aplican con `preparar_base.py`; cada uno queda anotado en `bit.version`.
**Convenciones.** Las fechas de `turnos.*` son texto ISO con zona (`-04:00`), como en el SQLite del que se migraron; las de los esquemas nuevos son `datetimeoffset(0)`. Los JSON van en `nvarchar(max)` y los interpreta Python. Los ID de REC y RCT tienen la forma `REC-yyyyMMdd-HHmm-NNN`; los demás son uuid en texto o IDENTITY. **PK** marca la clave primaria.
| Esquema | Para qué |
|---|---|
| `turnos` | los turnos del corte 1 y 1.1 |
| `rec` | el proceso de la recepción (corte 2) |
| `id` | identidad: usuarios del WMS, funciones, vínculos, sesiones |
| `av` | eventos y avisos |
| `copia` | los cambios hacia el WMS |
| `bit` | bitácora, versiones del esquema, errores |

## Esquema `turnos`

### `turnos.aperturas_reales` <span style='font-weight:normal'>(2 filas hoy)</span>

El primer «Atender» de cada día y almacén: la apertura real que la recalibración aprende.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **almacen** (PK) | `nvarchar(10)` | no |  |
| **fecha** (PK) | `nvarchar(10)` | no |  |
| primer_atender | `nvarchar(25)` | no |  |
| turno_id | `nvarchar(36)` | sí |  |

### `turnos.cambios` <span style='font-weight:normal'>(5 filas hoy)</span>

Lo que nació en el servicio y el WMS debe aplicar (la salida por QR o desde la mini app, «me voy»); el WMS avanza con un cursor.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **seq** (PK) | `int` | no |  |
| turno_id | `nvarchar(36)` | no |  |
| tipo | `nvarchar(20)` | no |  |
| hora | `nvarchar(25)` | no |  |
| creado | `nvarchar(25)` | no |  |

### `turnos.contadores` <span style='font-weight:normal'>(7 filas hoy)</span>

El número de turno por almacén y día.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **puerta** (PK) | `nvarchar(20)` | no |  |
| **fecha** (PK) | `nvarchar(10)` | no |  |
| ultimo | `int` | no |  |

### `turnos.eventos` <span style='font-weight:normal'>(20 filas hoy)</span>

Los eventos del turno (llamado, espera, atendido, rechazado, cancelado, salida) con su origen (wms, miniapp, qr); únicos por turno, tipo y segundo.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **id** (PK) | `int` | no |  |
| turno_id | `nvarchar(36)` | no |  |
| tipo | `nvarchar(20)` | no |  |
| hora | `nvarchar(25)` | no |  |
| usuario | `nvarchar(60)` | no | `''` |
| wms_id | `nvarchar(60)` | sí |  |
| origen | `nvarchar(12)` | no |  |
| recibido | `nvarchar(25)` | no |  |

### `turnos.fotos` <span style='font-weight:normal'>(16 filas hoy)</span>

Las fotos de la factura del turno; los bytes se retiran 30 días después de entregadas al WMS (quedan en Drive).

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **id** (PK) | `nvarchar(36)` | no |  |
| turno_id | `nvarchar(36)` | no |  |
| orden | `int` | no |  |
| tipo | `nvarchar(40)` | no |  |
| bytes | `int` | no |  |
| sha256 | `nvarchar(64)` | no |  |
| datos | `varbinary(max)` | sí |  |

### `turnos.intentos` <span style='font-weight:normal'>(3 filas hoy)</span>

Los límites por IP de la página del chofer.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| huella | `nvarchar(40)` | no |  |
| tipo | `nvarchar(20)` | no |  |
| ts | `float` | no |  |

### `turnos.intentos_turno` <span style='font-weight:normal'>(2 filas hoy)</span>

Los intentos fuera de horario, con o sin turno (para medir).

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **id** (PK) | `nvarchar(36)` | no |  |
| puerta | `nvarchar(20)` | no |  |
| almacen | `nvarchar(10)` | no |  |
| momento | `nvarchar(25)` | no |  |
| hora_estimada | `nvarchar(25)` | sí |  |
| empresa_texto | `nvarchar(120)` | no | `''` |
| proveedor_id | `nvarchar(20)` | no | `''` |
| motivo | `nvarchar(40)` | no |  |
| turno_id | `nvarchar(36)` | sí |  |

### `turnos.meta` <span style='font-weight:normal'>(5 filas hoy)</span>

Valores sueltos del servicio: el cursor del WMS, el offset de Telegram, el último respaldo, el último resumen diario.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **clave** (PK) | `nvarchar(50)` | no |  |
| valor | `nvarchar(400)` | no |  |

### `turnos.pantallas` <span style='font-weight:normal'>(3 filas hoy)</span>

El código de la pantalla de TV de cada almacén.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **almacen** (PK) | `nvarchar(10)` | no |  |
| codigo | `nvarchar(20)` | no |  |
| activa | `bit` | no | `1` |
| creada | `nvarchar(25)` | no |  |

### `turnos.proveedores_almacen` <span style='font-weight:normal'>(51 filas hoy)</span>

La lista de proveedores con OC abierta por almacén (para «dice venir de» y las llegadas probables).

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **almacen** (PK) | `nvarchar(10)` | no |  |
| **proveedor_id** (PK) | `nvarchar(20)` | no |  |
| nombre | `nvarchar(160)` | no |  |
| nombre_busca | `nvarchar(160)` | no |  |
| ocs | `int` | no | `0` |
| lineas | `int` | no | `0` |
| unidades | `float` | no | `0` |
| esperadas | `nvarchar(max)` | sí |  |
| generado | `nvarchar(25)` | no |  |

### `turnos.puertas` <span style='font-weight:normal'>(3 filas hoy)</span>

El código de cada puerta (el del QR); se rota con qr.py.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **puerta** (PK) | `nvarchar(20)` | no |  |
| almacen | `nvarchar(10)` | no |  |
| codigo | `nvarchar(20)` | no |  |
| activa | `bit` | no | `1` |
| creada | `nvarchar(25)` | no |  |

### `turnos.turnos` <span style='font-weight:normal'>(10 filas hoy)</span>

Un turno por camión: lo que registró el chofer por el QR (o el encargado sin QR), su estado en la cola, la atención, la salida y el tamaño de la REC. Fechas como texto ISO (−04:00).

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **id** (PK) | `nvarchar(36)` | no |  |
| envio_id | `nvarchar(60)` | no |  |
| puerta | `nvarchar(20)` | no |  |
| almacen | `nvarchar(10)` | no |  |
| fecha | `nvarchar(10)` | no |  |
| numero | `int` | no |  |
| llegada | `nvarchar(25)` | no |  |
| chofer | `nvarchar(120)` | no |  |
| placa | `nvarchar(30)` | no |  |
| placa_motivo | `nvarchar(40)` | no |  |
| placa_motivo_texto | `nvarchar(120)` | no |  |
| factura | `nvarchar(60)` | no |  |
| ip_huella | `nvarchar(40)` | no |  |
| estado | `nvarchar(12)` | no | `'nuevo'` |
| entregado_en | `nvarchar(25)` | sí |  |
| wms_id | `nvarchar(60)` | sí |  |
| fotos_completas_en | `nvarchar(25)` | sí |  |
| creado | `nvarchar(25)` | no |  |
| proveedor_id | `nvarchar(20)` | no | `''` |
| proveedor_nombre | `nvarchar(160)` | no | `''` |
| empresa_texto | `nvarchar(120)` | no | `''` |
| estado_cola | `nvarchar(12)` | no | `'espera'` |
| hora_estimada | `nvarchar(25)` | sí |  |
| delante | `int` | sí |  |
| fuera_de_horario | `bit` | no | `0` |
| llamado_en | `nvarchar(25)` | sí |  |
| atencion_inicio | `nvarchar(25)` | sí |  |
| atencion_fin | `nvarchar(25)` | sí |  |
| salida | `nvarchar(25)` | sí |  |
| salida_origen | `nvarchar(10)` | no | `''` |
| cancelado_por | `nvarchar(10)` | no | `''` |
| actualizado | `nvarchar(25)` | sí |  |
| rec_lineas | `int` | sí |  |
| rec_unidades | `float` | sí |  |
| atendido_por | `nvarchar(20)` | no | `''` |

## Esquema `rec`

### `rec.ajuste` <span style='font-weight:normal'>(0 filas hoy)</span>

El ajuste propuesto para una diferencia: si pide gerencia, quién aprobó o rechazó, la referencia del SIC.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **ajuste_id** (PK) | `nvarchar(36)` | no |  |
| dif_id | `nvarchar(36)` | no |  |
| rec_id | `nvarchar(30)` | no |  |
| conteo_id | `nvarchar(30)` | no |  |
| almacen | `nvarchar(10)` | no |  |
| master_id | `nvarchar(20)` | no |  |
| cantidad | `float` | no |  |
| monto_rd | `float` | no |  |
| requiere_gerencia | `bit` | no | `0` |
| estado | `nvarchar(12)` | no |  |
| propuesto_por | `nvarchar(20)` | no |  |
| propuesto_en | `datetimeoffset` | no |  |
| aprobado_por | `nvarchar(20)` | sí |  |
| aprobado_en | `datetimeoffset` | sí |  |
| rechazado_por | `nvarchar(20)` | sí |  |
| rechazado_en | `datetimeoffset` | sí |  |
| rechazado_motivo | `nvarchar(300)` | sí |  |
| referencia_sic | `nvarchar(60)` | sí |  |
| referencia_por | `nvarchar(20)` | sí |  |
| referencia_en | `datetimeoffset` | sí |  |

### `rec.conteo` <span style='font-weight:normal'>(2 filas hoy)</span>

El conteo de existencia (REC-…) y sus recuentos (RCT-…): estado, quién lo tiene, quién contó, cierre, referencia del SIC.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **conteo_id** (PK) | `nvarchar(30)` | no |  |
| rec_id | `nvarchar(30)` | no |  |
| tipo | `nvarchar(12)` | no |  |
| numero | `int` | no |  |
| padre_id | `nvarchar(30)` | sí |  |
| almacen | `nvarchar(10)` | no |  |
| estado | `nvarchar(30)` | no |  |
| asignado_a | `nvarchar(20)` | sí |  |
| tomado_en | `datetimeoffset` | sí |  |
| iniciado_en | `datetimeoffset` | sí |  |
| finalizado_en | `datetimeoffset` | sí |  |
| cerrado_en | `datetimeoffset` | sí |  |
| motivo_cierre | `nvarchar(300)` | sí |  |
| referencia_sic | `nvarchar(60)` | sí |  |
| cerrado_por | `nvarchar(20)` | sí |  |
| contado_por | `nvarchar(20)` | sí |  |
| creado_en | `datetimeoffset` | no |  |
| creado_por | `nvarchar(20)` | no | `''` |

### `rec.conteo_linea` <span style='font-weight:normal'>(8 filas hoy)</span>

Una línea por producto del conteo: la foto del SIC (stock y costo), lo contado por presentación, el físico, la diferencia y su impacto.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **conteo_id** (PK) | `nvarchar(30)` | no |  |
| **master_id** (PK) | `nvarchar(20)` | no |  |
| detalle_id | `nvarchar(36)` | no |  |
| linea_id | `nvarchar(36)` | sí |  |
| orden | `int` | no | `0` |
| descripcion | `nvarchar(200)` | no | `''` |
| umb | `nvarchar(40)` | no | `''` |
| stock_foto | `float` | sí |  |
| costo_foto | `float` | sí |  |
| foto_en | `datetimeoffset` | sí |  |
| contado_presentaciones | `nvarchar(max)` | sí |  |
| fisico_total | `float` | sí |  |
| diferencia | `float` | sí |  |
| impacto_rd | `float` | sí |  |
| contado_por | `nvarchar(20)` | sí |  |
| contado_en | `datetimeoffset` | sí |  |
| estado_linea | `nvarchar(16)` | no | `'sin_contar'` |

### `rec.diferencia` <span style='font-weight:normal'>(4 filas hoy)</span>

Cada diferencia por línea con su estado (Menor, Persistente, Ajuste…, En investigación, Vencida, Ajustada, Investigada), motivo y salida.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **dif_id** (PK) | `nvarchar(36)` | no |  |
| rec_id | `nvarchar(30)` | no |  |
| almacen | `nvarchar(10)` | no |  |
| master_id | `nvarchar(20)` | no |  |
| conteo_id | `nvarchar(30)` | no |  |
| cantidad | `float` | no |  |
| impacto_rd | `float` | no |  |
| motivo_id | `nvarchar(30)` | sí |  |
| motivo_texto | `nvarchar(300)` | sí |  |
| salida | `nvarchar(16)` | sí |  |
| estado | `nvarchar(24)` | no |  |
| creada_en | `datetimeoffset` | no |  |
| decidida_por | `nvarchar(20)` | sí |  |
| decidida_en | `datetimeoffset` | sí |  |

### `rec.entrega` <span style='font-weight:normal'>(0 filas hoy)</span>

Cómo llegó la entrega (completa, incompleta, sobrante), el conduce, y la decisión de Compras sobre el sobrante.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **rec_id** (PK) | `nvarchar(30)` | no |  |
| tipo | `nvarchar(12)` | no |  |
| declarada | `nvarchar(12)` | no | `''` |
| nota | `nvarchar(300)` | no | `''` |
| foto_conduce_id | `nvarchar(36)` | sí |  |
| faltantes | `int` | no | `0` |
| sobrantes | `int` | no | `0` |
| confirmada_por | `nvarchar(20)` | no |  |
| confirmada_en | `datetimeoffset` | no |  |
| decision_compras | `nvarchar(12)` | sí |  |
| decision_nota | `nvarchar(300)` | sí |  |
| decidido_por | `nvarchar(20)` | sí |  |
| decidido_en | `datetimeoffset` | sí |  |

### `rec.foto` <span style='font-weight:normal'>(0 filas hoy)</span>

Las fotos de la REC (avería, conduce, otra) con su hash; url_wms cuando el WMS la subió a Drive.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **foto_id** (PK) | `nvarchar(36)` | no |  |
| rec_id | `nvarchar(30)` | no |  |
| uso | `nvarchar(12)` | no |  |
| linea_id | `nvarchar(36)` | sí |  |
| tipo | `nvarchar(40)` | no |  |
| bytes | `int` | no |  |
| sha256 | `nvarchar(64)` | no |  |
| datos | `varbinary(max)` | sí |  |
| subida_por | `nvarchar(20)` | no |  |
| subida_en | `datetimeoffset` | no |  |
| url_wms | `nvarchar(400)` | sí |  |

### `rec.investigacion` <span style='font-weight:normal'>(1 filas hoy)</span>

La investigación de una diferencia: auditor, vencimiento (3 días hábiles), avisos, hallazgo y acción.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **inv_id** (PK) | `nvarchar(36)` | no |  |
| dif_id | `nvarchar(36)` | no |  |
| rec_id | `nvarchar(30)` | no |  |
| conteo_id | `nvarchar(30)` | no |  |
| almacen | `nvarchar(10)` | no |  |
| master_id | `nvarchar(20)` | no |  |
| estado | `nvarchar(12)` | no |  |
| abierta_por | `nvarchar(20)` | no |  |
| abierta_en | `datetimeoffset` | no |  |
| vence_en | `datetimeoffset` | no |  |
| auditor_id | `nvarchar(20)` | sí |  |
| tomada_en | `datetimeoffset` | sí |  |
| cerrada_por | `nvarchar(20)` | sí |  |
| cerrada_en | `datetimeoffset` | sí |  |
| hallazgo | `nvarchar(500)` | sí |  |
| accion | `nvarchar(12)` | sí |  |
| aviso_previo | `bit` | no | `0` |
| aviso_vencida | `bit` | no | `0` |

### `rec.linea` <span style='font-weight:normal'>(4 filas hoy)</span>

Una línea por producto de la REC: esperado, vino, no esperado y su autorización, recibido, averiado, sobrante retenido.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **linea_id** (PK) | `nvarchar(36)` | no |  |
| rec_id | `nvarchar(30)` | no |  |
| orden | `int` | no |  |
| master_id | `nvarchar(20)` | no |  |
| descripcion | `nvarchar(200)` | no | `''` |
| umb | `nvarchar(40)` | no | `''` |
| esperado | `float` | no | `0` |
| vino | `bit` | no | `1` |
| no_esperado | `bit` | no | `0` |
| autorizacion | `nvarchar(12)` | no | `''` |
| autorizado_por | `nvarchar(20)` | sí |  |
| autorizado_en | `datetimeoffset` | sí |  |
| recibido | `float` | sí |  |
| averiado | `float` | sí |  |
| comentario | `nvarchar(200)` | no | `''` |
| sobrante | `float` | sí |  |
| recibido_por | `nvarchar(20)` | sí |  |
| recibido_en | `datetimeoffset` | sí |  |

### `rec.linea_oc` <span style='font-weight:normal'>(2 filas hoy)</span>

Lo que cada línea reserva y recibe de cada OC, de la más vieja a la más nueva.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **linea_id** (PK) | `nvarchar(36)` | no |  |
| **orden_oc** (PK) | `nvarchar(30)` | no |  |
| fecha_oc | `nvarchar(10)` | no | `''` |
| pendiente_sic | `float` | no | `0` |
| esperado | `float` | no | `0` |
| recibido | `float` | sí |  |

### `rec.motivo_diferencia` <span style='font-weight:normal'>(12 filas hoy)</span>

El catálogo de motivos (sección 9 del plan): si exige investigación (siempre o desde un monto) o texto.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **motivo_id** (PK) | `nvarchar(30)` | no |  |
| nombre | `nvarchar(120)` | no |  |
| exige_investigacion | `bit` | no | `0` |
| investigacion_desde_rd | `float` | sí |  |
| exige_texto | `bit` | no | `0` |
| activo | `bit` | no | `1` |
| orden | `int` | no | `0` |
| nota | `nvarchar(200)` | no | `''` |

### `rec.rec_wms_abierta` <span style='font-weight:normal'>(25 filas hoy)</span>

Las REC manuales abiertas del WMS (lo que manda en cada sincronización) para descontar lo pendiente de la OC por las dos vías.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **conteo_id** (PK) | `nvarchar(30)` | no |  |
| almacen | `nvarchar(10)` | no |  |
| estado | `nvarchar(40)` | no | `''` |
| entrada_erp | `bit` | no | `0` |
| estado_logistica | `nvarchar(40)` | no | `''` |
| lineas | `nvarchar(max)` | no |  |
| recibido_en | `datetimeoffset` | no |  |

### `rec.recepcion` <span style='font-weight:normal'>(1 filas hoy)</span>

La REC: proveedor, factura (clave única entre no canceladas), estado del proceso, encargado, transporte, llegada y salida, recibida.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **rec_id** (PK) | `nvarchar(30)` | no |  |
| turno_id | `nvarchar(36)` | sí |  |
| almacen | `nvarchar(10)` | no |  |
| proveedor_id | `nvarchar(20)` | no | `''` |
| proveedor_nombre | `nvarchar(160)` | no | `''` |
| proveedor_rnc | `nvarchar(30)` | no | `''` |
| factura | `nvarchar(60)` | no | `''` |
| clave_factura | `nvarchar(90)` | no | `''` |
| estado | `nvarchar(30)` | no |  |
| referencia | `nvarchar(160)` | no |  |
| creada_en | `datetimeoffset` | no |  |
| creada_por | `nvarchar(20)` | no |  |
| encargado_id | `nvarchar(20)` | no | `''` |
| placa | `nvarchar(30)` | no | `''` |
| placa_motivo | `nvarchar(40)` | no | `''` |
| chofer | `nvarchar(120)` | no | `''` |
| hora_llegada | `datetimeoffset` | sí |  |
| hora_salida | `datetimeoffset` | sí |  |
| salida_origen | `nvarchar(10)` | no | `''` |
| cerrada_en | `datetimeoffset` | sí |  |
| cancelada_motivo | `nvarchar(200)` | sí |  |
| cancelada_por | `nvarchar(20)` | sí |  |
| llegada_iniciada_en | `datetimeoffset` | sí |  |
| recibida_en | `datetimeoffset` | sí |  |
| recibida_por | `nvarchar(20)` | sí |  |

### `rec.secuencia_id` <span style='font-weight:normal'>(2 filas hoy)</span>

La secuencia por prefijo y minuto que numera REC-… y RCT-….

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **prefijo** (PK) | `nvarchar(4)` | no |  |
| **minuto** (PK) | `nvarchar(13)` | no |  |
| ultimo | `int` | no |  |

## Esquema `id`

### `id.codigo_vinculacion` <span style='font-weight:normal'>(1 filas hoy)</span>

Los códigos de 6 dígitos para vincular: un solo uso, 15 minutos.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **codigo** (PK) | `nvarchar(6)` | no |  |
| usuario_id | `nvarchar(20)` | no |  |
| creado_por | `nvarchar(20)` | no |  |
| creado_en | `datetimeoffset` | no |  |
| vence_en | `datetimeoffset` | no |  |
| usado_en | `datetimeoffset` | sí |  |
| usado_por | `bigint` | sí |  |

### `id.funcion` <span style='font-weight:normal'>(1 filas hoy)</span>

Las funciones de recepción (auditor, aprobador_ajustes, compras, contabilidad) por usuario y almacenes.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **usuario_id** (PK) | `nvarchar(20)` | no |  |
| **funcion** (PK) | `nvarchar(20)` | no |  |
| almacenes | `nvarchar(60)` | no | `''` |
| asignada_por | `nvarchar(20)` | no |  |
| asignada_en | `datetimeoffset` | no |  |
| activa | `bit` | no | `1` |
| desactivada_en | `datetimeoffset` | sí |  |
| desactivada_por | `nvarchar(20)` | sí |  |

### `id.sesion_app` <span style='font-weight:normal'>(15 filas hoy)</span>

Las sesiones de la mini app (12 horas): origen telegram, pc o dev.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **sesion_id** (PK) | `nvarchar(36)` | no |  |
| usuario_id | `nvarchar(20)` | no |  |
| origen | `nvarchar(10)` | no |  |
| creada_en | `datetimeoffset` | no |  |
| vence_en | `datetimeoffset` | no |  |
| ultima_en | `datetimeoffset` | sí |  |
| cerrada_en | `datetimeoffset` | sí |  |
| ip | `nvarchar(45)` | sí |  |

### `id.sesion_pc` <span style='font-weight:normal'>(9 filas hoy)</span>

Los enlaces de un solo uso para seguir en la PC (10 minutos).

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **token_hash** (PK) | `nvarchar(64)` | no |  |
| usuario_id | `nvarchar(20)` | no |  |
| creada_en | `datetimeoffset` | no |  |
| vence_en | `datetimeoffset` | no |  |
| usada_en | `datetimeoffset` | sí |  |
| ip | `nvarchar(45)` | sí |  |

### `id.usuario_wms` <span style='font-weight:normal'>(23 filas hoy)</span>

La copia de WMS_Usuarios sin contraseña: nombre, rol, almacenes, correo, activo.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **usuario_id** (PK) | `nvarchar(20)` | no |  |
| nombre | `nvarchar(120)` | no |  |
| almacenes | `nvarchar(60)` | no | `''` |
| rol | `nvarchar(20)` | no | `''` |
| activo | `bit` | no | `1` |
| correo | `nvarchar(120)` | no | `''` |
| vistas | `nvarchar(200)` | no | `''` |
| copiado_en | `datetimeoffset` | no |  |
| visto_en | `datetimeoffset` | sí |  |

### `id.vinculo` <span style='font-weight:normal'>(1 filas hoy)</span>

El Telegram de cada usuario (uno por usuario y viceversa) y su baja.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **vinculo_id** (PK) | `int` | no |  |
| usuario_id | `nvarchar(20)` | no |  |
| telegram_id | `bigint` | no |  |
| telegram_nombre | `nvarchar(120)` | no | `''` |
| vinculado_en | `datetimeoffset` | no |  |
| desactivado_en | `datetimeoffset` | sí |  |
| desactivado_por | `nvarchar(20)` | sí |  |

## Esquema `av`

### `av.aviso` <span style='font-weight:normal'>(15 filas hoy)</span>

Un aviso por destinatario y clase (aviso, recordatorio, escalamiento, edición): canal, texto, botones, hora programada, estado, ID del mensaje, HTML del correo.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **aviso_id** (PK) | `int` | no |  |
| evento_id | `nvarchar(36)` | no |  |
| destinatario_id | `nvarchar(20)` | no |  |
| canal | `nvarchar(10)` | no |  |
| direccion | `nvarchar(120)` | no |  |
| clase | `nvarchar(14)` | no |  |
| texto | `nvarchar(max)` | no |  |
| botones | `nvarchar(max)` | sí |  |
| programado_para | `datetimeoffset` | no |  |
| estado | `nvarchar(10)` | no | `'pendiente'` |
| intentos | `int` | no | `0` |
| proximo_intento | `datetimeoffset` | sí |  |
| mensaje_id | `nvarchar(60)` | sí |  |
| enviado_en | `datetimeoffset` | sí |  |
| error | `nvarchar(400)` | sí |  |
| html | `nvarchar(max)` | sí |  |

### `av.evento` <span style='font-weight:normal'>(9 filas hoy)</span>

Lo que pasó y alguien debe atender: tipo, entidad, almacén, datos, y quién lo atendió y cómo.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **evento_id** (PK) | `nvarchar(36)` | no |  |
| tipo | `nvarchar(40)` | no |  |
| entidad | `nvarchar(20)` | no |  |
| entidad_id | `nvarchar(60)` | no |  |
| almacen | `nvarchar(10)` | no | `''` |
| datos | `nvarchar(max)` | sí |  |
| creado_en | `datetimeoffset` | no |  |
| atendido_en | `datetimeoffset` | sí |  |
| atendido_por | `nvarchar(20)` | sí |  |
| atendido_con | `nvarchar(40)` | sí |  |

## Esquema `copia`

### `copia.cambio` <span style='font-weight:normal'>(7 filas hoy)</span>

Los cambios que el WMS aplica en sus hojas (rec.crear, conteo.capturado, rec.llegada…): JSON completo e idempotente, con el acuse.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **seq** (PK) | `int` | no |  |
| tipo | `nvarchar(30)` | no |  |
| rec_id | `nvarchar(30)` | sí |  |
| turno_id | `nvarchar(36)` | sí |  |
| almacen | `nvarchar(10)` | no | `''` |
| datos | `nvarchar(max)` | no |  |
| creado_en | `datetimeoffset` | no |  |
| aplicado_en | `datetimeoffset` | sí |  |
| aplicado_por | `nvarchar(10)` | sí |  |

## Esquema `bit`

### `bit.error` <span style='font-weight:normal'>(0 filas hoy)</span>

Los fallos del despachador y de la copia, con su reintento.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **error_id** (PK) | `int` | no |  |
| ts | `datetimeoffset` | no |  |
| donde | `nvarchar(60)` | no |  |
| detalle | `nvarchar(max)` | no |  |

### `bit.movimiento` <span style='font-weight:normal'>(35 filas hoy)</span>

La bitácora de solo agregar: entidad, acción, de → a, actor y origen. Un disparador rechaza UPDATE y DELETE.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **mov_id** (PK) | `bigint` | no |  |
| ts | `datetimeoffset` | no |  |
| entidad | `nvarchar(20)` | no |  |
| entidad_id | `nvarchar(60)` | no |  |
| accion | `nvarchar(40)` | no |  |
| de_estado | `nvarchar(30)` | sí |  |
| a_estado | `nvarchar(30)` | sí |  |
| actor_id | `nvarchar(20)` | sí |  |
| actor_origen | `nvarchar(10)` | no |  |
| datos | `nvarchar(max)` | sí |  |

### `bit.version` <span style='font-weight:normal'>(7 filas hoy)</span>

Los scripts de turnos/sql aplicados.

| Columna | Tipo | Nulo | Por omisión |
|---|---|---|---|
| **script** (PK) | `nvarchar(80)` | no |  |
| aplicado | `datetimeoffset` | no |  |

## Las copias al WMS (`copia.cambio.tipo`)

Lo que cada tipo escribe en las hojas está en `etapa-03/plan.md`, sección 4.2, y en `etapa-02/contrato-api.md` (F2 a F5): `turno.estado`, `rec.crear`, `rec.fotos`, `rec.cancelar`, `conteo.foto_sic`, `conteo.capturado`, `rct.crear`, `conteo.cerrado_ajuste`, `conteo.referencia_sic`, `conteo.investigacion`, `rec.llegada`, `rec.entrega`, `rec.no_esperado`. El servicio nunca escribe la columna L (`HoraLlegada`) del Header.
