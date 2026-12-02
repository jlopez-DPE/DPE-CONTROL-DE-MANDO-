# Diccionario de datos — base analítica `AuditoriaCierre`

Cierre semanal ERP (SIC) ↔ WMS. Versión 1, 2026-09-23.
Estado: **definición**. Todavía no hay código; esto es lo que se va a construir.

Este documento fija, columna por columna, qué se guarda, de dónde sale, de qué
tipo es y qué regla lo consume. Las columnas del ERP están tomadas de
`INFORMATION_SCHEMA` del 23/09/2026, no de memoria; las del WMS, de los
encabezados del export del 28/08/2026. Lo que todavía no está decidido aparece
marcado **(pendiente)** y no se implementa hasta cerrarlo.

Documentos hermanos: el plan de reglas R00–R15 y el modelo por capas (en el
historial del proyecto), `cierre_semanal/MODELO_ER.mmd` con el diagrama de
relaciones (Mermaid, comprobado con mermaid 11), y
`WMS - CLON/INSTALAR_EN_WMS_ORIGINAL.md` para la parte que ya vive en el WMS.

---

## 0. Cómo leer este diccionario

- **Origen** dice la tabla y la columna exactas del SIC, la hoja y la columna
  del WMS, o «derivado» si se calcula aquí.
- **Reglas** dice qué reglas del checklist leen esa columna. Una columna que no
  alimenta ninguna regla ni ningún informe no se guarda.
- `NN` = no admite nulo.
- Los cinco esquemas son los ya acordados: `ctl` control, `stg` crudo, `foto`
  fotos, `mod` modelo, `aud` bitácora.

### Convenciones que valen para toda la base

| Tema | Regla |
|---|---|
| **Empresa** | `empresa char(3) NN` con valores `DPE` / `OPT`. Va en **toda** llave natural: los números de documento se repiten entre las dos bases y entre años. |
| **Código de artículo** | `articulo_id varchar(20)` (el largo del ERP). Se normaliza una sola vez al pasar de `stg` a `mod`: sin comillas, sin espacios, en mayúsculas — el WMS los escribe con apóstrofo inicial y el ERP a veces con espacios. Los ceros a la izquierda **se conservan**: `1615` y `001015030001` son artículos distintos. |
| **Documento** | `documento_id varchar(15)`, igual que el ERP. `documento bigint` es el número corto (`TinvMovimientos.Documento`). |
| **Cantidades** | `decimal(18,4)`. El ERP las guarda en `float` y por eso aparecen residuos como `6.9999999`: la conversión se hace una sola vez, al entrar a `mod`, y desde ahí las comparaciones son exactas. Tolerancia de comparación en `ctl.parametro`, no en el código. |
| **Dinero** | Columnas `rd_*`. `rd_costo decimal(18,4)` (unitario), `rd_valor decimal(18,2)` (total). El nombre lleva `RD$` en las vistas para que `_stripMoney` del WMS las esconda a quien no tiene permiso. |
| **Fechas** | `fecha date` para la fecha del documento; `*_ts datetime2(0)` para momentos reales. Todo en hora local de Santo Domingo (UTC−4, sin horario de verano). Nada se guarda en UTC: una fecha ISO leída en UTC cae el día anterior. |
| **Vacío ≠ cero** | Un renglón de conteo sin físico tecleado guarda `NULL`, nunca 0. Es la diferencia entre «contó y había cero» y «no contó». |
| **Historia** | Las tablas marcadas «con historia» llevan `vigente_desde datetime2(0) NN`, `vigente_hasta datetime2(0) NULL` y `es_vigente bit`. Una regla tiene que poder reproducirse tal como la vio la foto. |
| **Nada se borra** | Lo que desaparece del origen se marca con `borrado_en_origen_ts`. |
| **Trazabilidad** | Toda fila de `stg`, `foto` y `mod` lleva el `extraccion_id` o el `ejecucion_id` que la escribió. |

---

## 1. `ctl` — control

Lo escribe solo el orquestador. Permanente.

### `ctl.extraccion`
Un renglón por lote de extracción.

| Columna | Tipo | Origen | Notas |
|---|---|---|---|
| extraccion_id | bigint IDENTITY NN | — | Llave |
| fuente | varchar(10) NN | — | `ERP_DPE` · `ERP_OPT` · `WMS` · `N8N` |
| tabla_origen | varchar(60) NN | — | Nombre en el origen |
| modo | varchar(12) NN | — | `incremental` · `completa` · `historia` (una vez: lo anterior a la primera carga) · `revision` (relectura de lo que puede cambiar) · `foto` |
| marca_desde / marca_hasta | datetime2(0) | — | Ventana pedida |
| filas_leidas / filas_cargadas | int NN | — | Si no coinciden, R00 falla |
| inicio_ts / fin_ts | datetime2(0) NN | — | |
| estado | varchar(12) NN | — | `corriendo` · `ok` · `error` |
| error | varchar(500) | — | |
| huella_lote | char(64) | — | SHA-256 del conjunto; R00 la compara |

### `ctl.marca_agua`
Hasta dónde se leyó cada tabla. Llave: fuente + tabla_origen.

| Columna | Tipo | Notas |
|---|---|---|
| ultimo_rowid | bigint | `RowID` es creciente en todas las tablas del SIC |
| ultimo_modificado | datetime2(0) | Para los cambios |
| actualizado_ts | datetime2(0) NN | |

### `ctl.parametro`
Todo umbral vive aquí, versionado. Nada de números escritos en el código.

| Columna | Tipo | Notas |
|---|---|---|
| clave | varchar(60) NN | |
| valor | varchar(200) NN | |
| tipo | varchar(12) NN | `numero` · `texto` · `hora` · `lista` |
| vigente_desde / vigente_hasta | datetime2(0) | |
| aprobado_por | varchar(60) | |

Valores de arranque (los que fijaste el 21/09; los provisionales se recalibran en la marcha blanca):

| clave | valor | origen del valor |
|---|---|---|
| `corte.dia` / `corte.hora` | viernes / 18:00 | decisión |
| `foto.hora` | 19:00 | decisión (corte + 1 h) |
| `congelamiento.hora` | viernes 17:00 | decisión |
| `jornada.inicio` / `jornada.fin` | 08:00 / 18:00 | decisión |
| `alcance.almacenes` | 101, 102, 202, 203 | decisión (el 204 queda fuera) |
| `traslado.transito_dias` | 1 | medido: con 5 días salen los mismos 3 casos |
| `interempresa.ventana_dias` | 0 (mismo día) | medido: 131 de 132 parean el mismo día |
| `ruta.transito_dias` | 1 | decisión |
| `recepcion.tolerancia` | 0 | decisión |
| `ajuste.umbral_aprobacion_rd` | 1000 | decisión |
| `cruce.tolerancia` | unidad mínima de venta del artículo | medido: con «1 caja» se escapan 2 de 7 pares |
| `provisional.dias` | 7 | decisión |
| `prestamo.dias_advertencia` / `dias_bloqueante` | 70 / 100 | **provisional**, medido en 2026; sin acuerdo escrito |
| `prestamo.tolerancia_rd` | 1000 | provisional |
| `escalamiento.horas` | 24 / 48 / 72 | decisión, en horas hábiles |
| `retrodatado.dias` | 1 | decisión |

### `ctl.calendario_operativo`
Un renglón por día. De aquí salen los vencimientos en horas hábiles.

| Columna | Tipo | Notas |
|---|---|---|
| fecha | date NN | Llave |
| semana_id | char(8) NN | `2026-W38` |
| es_habil / es_feriado | bit NN | Feriado → el corte pasa al siguiente día hábil |
| inicio_jornada / fin_jornada | time(0) NN | 08:00 / 18:00 |
| es_dia_corte | bit NN | |
| corte_ts | datetime2(0) | El momento exacto del corte de esa semana |

### `ctl.acuerdo_prestamo`

| Columna | Tipo | Notas |
|---|---|---|
| contraparte | varchar(80) NN | Hoy solo `Desechables S.M. SRL` |
| plazo_dias | int NN | **(pendiente)** el acordado; mientras tanto 70/100 medidos |
| tolerancia_rd | decimal(18,2) NN | |
| tiene_acuerdo_escrito | bit NN | Hoy `0`: el hallazgo sale marcado «sin acuerdo escrito» |
| vigente_desde / vigente_hasta / aprobado_por | | |

### `ctl.aprobador`

| Columna | Tipo | Notas |
|---|---|---|
| usuario | varchar(60) NN | `Raúl Patrón`, `Ana Ejemplo` |
| correo / whatsapp | varchar(120) | Con esto n8n valida que un «APROBADO» venga de quien puede |
| puede_aprobar_ajuste | bit NN | |
| monto_maximo_rd | decimal(18,2) | NULL = sin tope |
| vigente_desde / vigente_hasta | | |

---

## 2. `stg` — copia cruda

Nunca se edita. Retención 90 días, **salvo las extracciones que entraron en una
foto de corte, que son permanentes** (sin ellas no se puede reproducir un
dictamen).

**Columnas de control en todas:** `extraccion_id bigint NN`, `empresa char(3)`,
`extraido_ts datetime2(0) NN`, `hash_fila char(64)` (para saber si cambió),
`rowid_origen bigint` (o `fila_hoja int` en el WMS).

Las columnas del origen se copian **con su tipo y su nombre original**. Lo que
sigue es lo que se copia de cada tabla; lo que no está en la lista no se lee.

### Del ERP (las dos bases, `dbSICdPlasticosEdison2020` y `dbSICOptimar`)

| Tabla destino | Origen | Columnas que se copian | Modo | Reglas |
|---|---|---|---|---|
| `stg.erp_movimiento_det` | `TinvMovimientosDetalle` | RowID, ArticuloID, AlmacenID, MovimientoID, ClaseMovimientoID, Referencia, Costo, Cantidad, MODIFICADO | Incremental por RowID, **más revisión diaria** (ver `foto`) | Casi todas |
| `stg.erp_movimiento` | `TinvMovimientos` | RowID, MovimientoID, Documento, Descripcion, Fecha, Registros, SucursalID, DocumentoID, MODIFICADO | Incremental | R02, R03, R05, R10, R15 |
| `stg.erp_transaccion` | `TinvTransacciones` | RowID, TransaccionID, ClaseMovimientoID, SucursalID, Fecha, Observacion, Estado, CostoTotal, Registros, Cantidades, MODIFICADO | Incremental | R01, R10, R11, R12, R15 |
| `stg.erp_recepcion` | `TsupRecepcionMercancias` | RowID, RecepcionID, Fecha, FechaFactura, OrdenID, FacturaID, ComprobanteFiscalID, ReferenciaID, ProveedorID, SucursalID, Estado, Observacion, Registros, Cantidades, MODIFICADO | Incremental | R04 |
| `stg.erp_recepcion_det` | `TsupRecepcionMercanciasDetalle` | RowID, RecepcionID, Registro, ArticuloID, Costo, Cantidad, CantidadOferta, Ordenado, Recibido, Pendiente, MODIFICADO | Incremental | R04 |
| `stg.erp_envio` | `TvenFacturasEnvios` | RowID, EnvioID, Fecha, FechaEnvio, ChoferID, VehiculoID, SucursalID, Estado, Bultos, ComentarioRuta, FechaCerradaRuta, Modificado | Incremental | R05, R06 |
| `stg.erp_envio_det` | `TvenFacturasEnviosDetalle` | RowID, EnvioID, Registro, DocumentoID, Estado, Nota, Bultos, FechaEntrega, Hora, EstadoRecepcion, Modificado | Incremental | R05, R06 |
| `stg.erp_pedido` | `TvenPedidos` | RowID, PedidoID, SucursalID, Fecha, ClienteID, Estado, DocumentoID, Registros, Cantidades, MODIFICADO | Incremental | R06 |
| `stg.erp_pedido_det` | `TvenPedidosDetalle` | RowID, PedidoID, SucursalID, Registro, ArticuloID, Cantidad, CantidadOferta, DocumentoID, MODIFICADO | Incremental | R06 |
| `stg.erp_pedido_factura` | `TvenPedidosFacturas` | RowID, DocumentoIDPedido, DocumentoIDFactura, MODIFICADO | Incremental | R06 |
| `stg.erp_factura` | `TvenFacturas` | RowID, FacturaID, SucursalID, Fecha, ClienteID, Estado, DocumentoID, DocPedidoID, MODIFICADO | Incremental | R06, R07 |
| `stg.erp_factura_det` | `TvenFacturasDetalle` | RowID, FacturaID, SucursalID, Registro, ArticuloID, Cantidad, DocumentoID, MODIFICADO | Incremental | R06, R07 |
| `stg.erp_existencia` | `TinvArticulosAlmacenes` | RowID, AlmacenID, ArticuloID, Exist, MODIFICADO | **Completa** cada corrida | R13 |
| `stg.erp_cat_articulo` | `TinvArticulos` | ArticuloID, Nombre, ClaseID, ClaseSubID, LineaID, MedidaID, ProveedorID, CostoPromedio, Activo, RowID, MODIFICADO | Completa diaria | Todas |
| `stg.erp_cat_dependiente` | `TinvArticulosDependientes` | RowID, ArticuloID, MasterID, Cantidad, Factor, MODIFICADO | Completa diaria | R03, R09, R10 |
| `stg.erp_cat_clase` | `TinvClases` | ClaseID, Nombre | Completa diaria | Familia |
| `stg.erp_cat_clase_sub` | `TinvClasesSub` | ClaseID, ClaseSubID, Nombre | Completa diaria | Familia (llave doble; los nombres vienen con espacio al final) |
| `stg.erp_cat_linea` | `TinvLineas` | LineaID, Nombre | Completa diaria | Informe |
| `stg.erp_cat_medida` | `TinvMedidas` | MedidaID, Nombre, Unidades, Factor, esFloat | Completa diaria | R09, unidad en plural |
| `stg.erp_cat_almacen` | `TinvAlmacenes` | AlmacenID, Nombre, Activo | Completa diaria | Alcance |
| `stg.erp_cat_clase_mov` | `TinvClaseMovimientos` | ClaseMovimientoID, Nombre, Accion, Transaccional, Fisico | Completa diaria | Signo del kardex |
| `stg.erp_cat_proveedor` | `TsupProveedores` | ProveedorID, Nombre, RNC | Completa diaria | R04 |

Dos cosas aprendidas que quedan escritas aquí porque cambian la extracción:

1. **`TinvMovimientosDetalle.MODIFICADO` es la fecha del documento, sin hora
   real.** Para «cuándo se registró de verdad» se usa
   `TinvTransacciones.MODIFICADO`, que sí trae la hora. R15 depende de esto.
2. **La extracción completa diaria de catálogos y existencias** es lo que
   permite detectar lo borrado en el origen comparando llaves.

### Del WMS (hojas de cálculo, **todo como texto**)

Extracción completa en cada corrida. Las columnas se guardan con el nombre de la
hoja, tal cual, y la conversión ocurre al pasar a `mod`.

| Tabla destino | Hoja | Columnas (en orden) |
|---|---|---|
| `stg.wms_conteo_header` | WMS_Conteos_Header | ConteoID, FechaCreacion, TipoOrigen, ReferenciaOrigen, AlmacenID, Estado, UsuarioAsignado, Prioridad, FechaCierre, MotivoCierre, ReferenciaERP_Cierre, HoraLlegada, HoraSalida, Transporte_Datos, ConteoPadreID, EntradaERP_Datos, Estado_Logistica |
| `stg.wms_conteo_detalle` | WMS_Conteos_Detalle | DetalleID, ConteoID, ArticuloID, Descripcion, UMB_Principal, Cantidad_Esperada, Stock_Snapshot, Costo_Snapshot, Conteo_Cajas, Conteo_Unidades, Cantidad_Averiada, Comentario_Linea, Total_Convertido, Factor_Caja, Diferencia, Metadata_Ordenes, Cantidad_Recibida_Logistica |
| `stg.wms_logistica` | WMS_Logistica_Historial | Fecha Registro, Conteo ID, Referencia, Proveedor, Almacén, Usuario, Placa Vehículo, Nombre Chofer, Hora Llegada, Hora Salida, Documentos, Total Esperado, Total Recibido, Diferencia Global, Total Averías, URLs Fotos |
| `stg.wms_usuario` | WMS_Usuarios | UsuarioID, NombreCompleto, Almacenes, Rol, Activo, PermisosVista, EmailNotificacion — **`Password` no se copia** |
| `stg.wms_producto` | WMS_Maestro_Productos | ArticuloID, Nombre, Linea, Clase, SubClase, ProveedorID, Activo, EsDependiente, MasterID, UMB |
| `stg.wms_proveedor` | WMS_Maestro_Proveedores | ProveedorID, Nombre |
| `stg.wms_config` | WMS_Config | Clave, Valor, Descripción |
| `stg.wms_cruce` | WMS_Cruces_Frecuentes | La matriz de cruces que alimenta al Expediente |
| `stg.wms_accion` | WMS_Expediente_Acciones | Lo que el Expediente dejó anotado |
| `stg.wms_llegada` | WMS_Recepcion_Llegada | Un turno de llegada de proveedor por fila (QR o encargado), con su estado, la OC elegida y la REC que creó. Llave `TurnoID`. Desde el corte 1.1 (15/10/2026) trae además `ProveedorChofer`, `EmpresaTexto`, `HoraEstimada`, `FueraDeHorario`, `HoraSalida`, `SalidaOrigen` (`QR` o `WMS`) y `CanceladoPor`; se lee por encabezado, así que una pestaña vieja (29 columnas) también carga |

`WMS_Dashboard_Cache` no se copia: es caché del propio WMS. Las dos hojas del
Expediente las crea el módulo cuando hacen falta, y `WMS_Recepcion_Llegada` llega
con los turnos de la etapa 2: las tres son opcionales, así que la extracción
tiene que aguantar que no existan todavía. Ninguna regla lee los turnos aún.

### De n8n

| Tabla | Columnas |
|---|---|
| `stg.msg_aprobacion` | mensaje_id, canal (`correo` · `whatsapp`), remitente, asunto, cuerpo, recibido_ts, evidencia_uri, hash_mensaje |

### La extracción del WMS, tal como está construida

`cierre_semanal/extraer_wms.py` ya hace esta capa, con banco de pruebas en
`cierre_semanal/banco_extraccion.py` (18 comprobaciones). Mientras no exista la
base, cada extracción aterriza en disco con la misma forma que tendrá la tabla:

- **Un directorio por extracción**, `data/stg/wms/<extraccion_id>/`, y dentro
  un `.jsonl.gz` por hoja. Cada fila lleva `fila_hoja`, `hash_fila` y `valores`
  (todo texto, tal como vino).
- **`data/stg/wms/registro.json`** es el embrión de `ctl.extraccion`: fuente,
  origen, horas de inicio y fin, filas leídas contra filas cargadas, columnas,
  huella por hoja, huella del lote y los reparos que bloquearían R00.
- **La fuente es intercambiable** (`export`, `sheets`, `webapp`). Solo cambia de
  dónde salen las filas; la validación, las huellas y el registro son los mismos.

Tres reglas que salieron de los datos, no del diseño:

1. **La huella ignora la cola del punto flotante.** El WMS guarda
   `246.6001100000002` y al volver a serializarlo escribe `246.60011000000023`.
   Comparando el texto crudo salían **844 renglones «cambiados» que nadie tocó**.
   La fila se guarda tal como vino; lo que se redondea (a 6 decimales) es la
   huella, y solo cuando el valor trae punto decimal, para que los códigos
   conserven sus ceros.
2. **La comparación va por llave natural**, no por número de fila: `ConteoID`,
   `DetalleID`, `ArticuloID`, `Conteo ID + Fecha Registro`. Comparando por
   posición, dos filas distintas en el mismo renglón se leían como una edición.
3. **La huella se recalcula al leer.** Si mañana cambia la regla, las
   extracciones viejas se comparan igual, porque los valores crudos siguen ahí.

Comprobado sobre los dos exports reales: extraer dos veces el mismo archivo da
cero cambios, y del 30/04 al 28/08 hay 2,440 renglones de detalle y 472 conteos
nuevos, ninguno modificado y ninguno desaparecido.

---

## 3. `foto` — lo que el ERP no guarda

Solo se inserta. Permanente. **Esta capa existe porque la existencia guardada no
es historia:** reconstruir el pasado desde `Exist` empuja hacia atrás el
descuadre de hoy.

### `foto.existencia_diaria`
Grano: día × empresa × almacén × artículo. Solo filas con saldo, kardex o
movimiento distinto de cero.

| Columna | Tipo | Origen | Reglas |
|---|---|---|---|
| fecha | date NN | — | |
| empresa / almacen_id / articulo_id | | | |
| exist_guardada | decimal(18,4) | `TinvArticulosAlmacenes.Exist`, leída en el momento de la foto. **NULL en la foto de un día pasado**: el ERP la pisa con cada movimiento y no guarda historia | R13 |
| saldo_kardex | decimal(18,4) NN | Acumulado de `mod.fct_movimiento` desde el primer movimiento | R08, R09, R13 |
| descuadre | decimal(18,4) | `exist_guardada − saldo_kardex`; NULL cuando no hay existencia que comparar (no cero: cero sería «cuadra») | R13 |
| tuvo_movimiento | bit NN | | |
| extraccion_id | bigint NN | | R00 |

**Volumen medido** en la simulación de 8 semanas (54 días, 4 almacenes, las dos
empresas): entre 1,014 y 1,047 filas por día, promedio **1,031** → ~376 mil
filas al año. SQL Express sobra. La primera foto real (30/09/2026): **1,097
filas**, 1,030 con existencia guardada, **161 descuadradas**, 10 en negativo.

**Quién la dispara.** Decidido el 30/09/2026: **n8n**, en local, a `foto.hora`
(19:00), corriendo `cargar.py --foto`. No el Programador de tareas de Windows.

**Cómo se toma** (`cargar.py --foto`, cada día a `foto.hora`): primero el
incremental del kardex, luego la **revisión**, luego la lectura de `Exist` y la
suma. Si la existencia se lee a las 19:00 y el kardex se cargó a las 14:00,
cada movimiento de la tarde saldría como descuadre. Una foto ya tomada no se
pisa; `--rehacer` la repite y deja una extracción nueva. `--foto-desde/--foto-hasta`
toma fotos de días pasados solo con el saldo del kardex. **La foto de hoy se
puede rehacer cuantas veces haga falta; la de un día pasado que se tomó en vivo,
nunca**: trae la existencia guardada de ese día, que el ERP ya no conserva, y
`cargar_foto` se niega (ver «Lo que enseñó el segundo día»).

**De dónde sale `saldo_kardex`.** De la suma de `mod.fct_movimiento` **desde el
primer movimiento (2019)**, cargado una sola vez con `cargar.py --historia`:
633 mil renglones de los cuatro almacenes, 3 minutos. Se eligió sumar hacia
adelante y no calcular hacia atrás desde la existencia de hoy porque eso
arrastra el descuadre de hoy al pasado (el −24 de la bandeja del 203 que nunca
existió). Con la historia cargada, el incremental deja de filtrar por fecha: un
movimiento retrofechado a 2025 también tiene que entrar. Se comprobó contra el
ERP: mismas filas, mismo primer movimiento, y sobre los 30 artículos con más
movimiento el saldo hasta ayer coincide al diezmilésimo (29 de 30; el otro
difiere 0.0008 por redondeo a cuatro decimales sobre 8,945 renglones
fraccionarios).

**La revisión, o lo que el incremental no ve** (`cargar.py --revisar`, y la foto
lo hace sola). El incremental por RowID solo trae renglones nuevos. Pero el ERP
**edita en sitio** los de tránsito de ruta (clase 26): escribe la cantidad
mientras el envío está abierto y la pone en cero al cerrarlo, en la misma fila.
Al día siguiente de la primera carga, **7 de los 30 artículos con más movimiento
ya diferían del ERP** por eso (+1, +1, +5, −1, −0.9: ventas de la tienda 203 en
tránsito). La revisión relee (a) todo lo de los últimos 60 días y (b) los
renglones de clase 26 que aquí siguen con cantidad, de cualquier fecha; corrige
en `stg` y en `mod` lo que cambió (cantidad, firmada, costo, valor), y marca con
`borrado_en_origen_ts` lo que ya no está en el ERP —comparando los RowID de todo
el alcance, que pesan poco—. La primera corrida corrigió **86 renglones**; la
segunda, cero. Una edición manual de hace más de 60 días no se ve, y eso queda
dicho. La suma del saldo excluye lo marcado como borrado.

### `foto.corte`
Una por semana.

| Columna | Tipo | Notas |
|---|---|---|
| semana_id | char(8) NN | Llave |
| corte_ts | datetime2(0) NN | Viernes 18:00 |
| foto_ts | datetime2(0) NN | 19:00 — **este es el momento que decide si un movimiento es de la semana** |
| extracciones | varchar(max) NN | Los `extraccion_id` incluidos |
| filas_por_tabla | varchar(max) NN | Conteo por tabla y por hoja; R00 lo compara |
| huella_conjunto | char(64) NN | |
| version_parametros / version_reglas | int NN | Con qué se dictaminó |

---

## 4. `mod` — el modelo conciliable

### Dimensiones

**`mod.dim_articulo`** (con historia)

| Columna | Tipo | Origen | Notas |
|---|---|---|---|
| articulo_id | varchar(20) NN | `TinvArticulos.ArticuloID` | Normalizado |
| nombre | varchar(60) | `.Nombre` | |
| linea / clase / subclase | varchar(60) | Catálogos | La **Clase** agrupa de verdad (22 valores); la **Línea** solo tiene 3 (la marca); la **Subclase** separa |
| familia_prefijo | char(6) | Derivado | Los 6 primeros del código |
| subclase_es_rubro | bit NN | Derivado | 1 si la subclase tiene más de 60 artículos: entonces no sirve como familia |
| unidad | varchar(30) | `TinvMedidas.Nombre` | En plural, para el texto de los hallazgos |
| es_fraccionable | bit NN | Derivado (`cargar.py`: `derivar_fraccionable`, tras cada carga del kardex) | 0 si en 12 meses tiene ≥5 movimientos y ninguno fraccionado → R09. El 30/09/2026: **117** artículos no se fraccionan |
| unidad_minima_venta | decimal(18,4) | `TinvArticulosDependientes.Factor` o la menor venta en 12 meses | Tolerancia de los pares de cruce (R10) |
| master_id / factor_a_master | | `TinvArticulosDependientes` | Para comparar caja contra unidad |
| proveedor_id / activo | | | |

**`mod.dim_almacen`**

| Columna | Tipo | Notas |
|---|---|---|
| almacen_id | int NN | |
| nombre | varchar(60) | |
| empresa_libro | char(3) NN | El 101 es DPE y el 102 es OPT |
| edificio | varchar(10) NN | **101 y 102 = `SEDE`**: mismo edificio, libros separados. R08 evalúa por libro y por edificio |
| en_alcance | bit NN | 101, 102, 202, 203 |

La sucursal **no** es una propiedad del almacén: `TsysSucursalesAlmacenes` dice
qué almacenes puede operar cada sucursal (la 101 opera seis), así que la
sucursal viaja en cada movimiento (`TinvMovimientos.SucursalID`), no en la
dimensión.

**`mod.dim_clase_movimiento`**

| Columna | Tipo | Notas |
|---|---|---|
| clase_id | int NN | |
| nombre / accion | varchar | `Entrada` / `Salida`: de ahí sale el signo |
| grupo_operativo | varchar(24) NN | compra · venta · devolución · traslado almacén · traslado empresa · ajuste manual · toma física · decimales · tránsito ruta · préstamo · avería |
| es_manual | bit NN | 17, 18, 19 |
| fuera_del_dinero | bit NN | 8, 9 y 23: cuentan como ajuste pero su RD$ va aparte |

**`mod.dim_usuario`**: usuario, nombre, área, rol, correo, whatsapp,
puede_justificar (`advertencia` / `bloqueante`), puede_aprobar, puede_firmar.
Se arma con `WMS_Usuarios` (sin la contraseña) más los aprobadores de `ctl`.

**`mod.dim_proveedor`**: proveedor_id, nombre.

### Hechos

**`mod.fct_movimiento`** — grano: renglón del kardex (empresa + RowID). Es la
tabla grande: ~318 renglones por día en el alcance, ~2,200 por semana.

| Columna | Tipo | Origen | Reglas |
|---|---|---|---|
| empresa + rowid_origen | | Llave natural | |
| movimiento_id | bigint NN | `MovimientoID` | El que une detalle y cabecera |
| documento / documento_id | | `TinvMovimientos.Documento` / `.DocumentoID` | |
| sucursal_id | int | `.SucursalID` | |
| transaccion_id | int | Enlace con `fct_transaccion`, con guarda de ±2 días | R01, R10 |
| articulo_id / almacen_id / clase_id | | | |
| cantidad | decimal(18,4) NN | `.Cantidad` | Como viene |
| cantidad_firmada | decimal(18,4) NN | Derivado | Con el signo de `Accion` |
| cantidad_master | decimal(18,4) | Derivado | Convertida a la unidad del master |
| referencia | varchar(250) | `.Referencia` | En préstamos solo repite el documento |
| rd_costo / rd_valor | decimal | `.Costo` | |
| fecha_documento | date NN | `TinvMovimientos.Fecha` | |
| modificado | datetime2(0) | `.MODIFICADO` | Es la fecha del documento, no la hora real |
| **visto_primera_vez_ts** | datetime2(0) NN | Derivado | Cuándo lo vio **esta** base por primera vez. Con esto se decide si entró antes de la foto |
| semana_id | char(8) NN | Derivado | |
| borrado_en_origen_ts | datetime2(0) | | |

**`mod.fct_transaccion`** (con historia) — transacción × versión:
transaccion_id, clase, sucursal, fecha, estado, registros, cantidades,
rd_costo_total, observacion, **registrado_ts** (`MODIFICADO`, con hora real),
lectura_obs (los tipos que reconoce el lector de observaciones),
hallazgo_citado, documento_aprobado. Reglas: R01, R10, R11, R15.

**`mod.fct_recepcion_erp`** — renglón de compra: recepcion_id, registro, orden,
factura, ncf, referencia, proveedor, sucursal, fecha, fecha_factura,
articulo_id, cantidad, cantidad_oferta, **cantidad_total** (`Cantidad +
CantidadOferta`, que es lo que entra al kardex), ordenado, recibido, pendiente,
rd_costo, estado. Regla R04.

**`mod.fct_envio`** (con historia) — envío × factura × versión: envio_id, fecha,
fecha_envio, fecha_cerrada_ruta, estado, chofer, vehiculo, sucursal,
documento_id (el **pedido**, no la factura: de los 7,122 renglones de detalle de
2026, 7,118 son pedidos y solo 5 coinciden con una factura), estado_linea,
fecha_entrega, estado_recepcion. Reglas R05, R06.

**`mod.fct_packing`** — envío × pedido × artículo, la línea de packing entera
como la lee el Expediente (`_expSqlPacking`): fecha, fecha_envio, almacen_id,
estado_ruta, cliente_id, fecha_pedido, pedida, cargada (confirmada), facturada
(sin anuladas), facturada_anulada, factura, sin_cobrar, **lectura** (`OK` ·
`DESCARTADO` · `SIN FACTURA` · `FACTURADO DE MENOS` · `FACTURADO DE MÁS` ·
`FACTURA ANULADA` · **`PEDIDO DUPLICADO`**), pedido_gemelo, factura_gemela, y
lo que R06 escribe: existia, entradas, quedo, sobreventa. Se carga con
`cargar.py --envios` (`--desde/--hasta` acotan; sin ellos, 60 días) y se
actualiza en sitio por su llave. Entran también, de cualquier fecha, los envíos
con tránsito de ruta con cantidad: R05 los necesita. Regla R06. Cargado el
30/09/2026: **21,087 líneas de 2026** (36 sin factura, 18 con gemelo facturado).

> Añadido el 22/09: un pedido cargado y sin facturar cuyo cliente recibió el
> mismo código y la misma cantidad en otro pedido facturado a ±1 día es el mismo
> camión contado dos veces. En 2026, de 16 pedidos del 101 cargados sin factura,
> 10 son duplicados. Sin esta columna R06 dispara 10 falsos bloqueantes al año.
> Y dos cosas que hay que recordar: **el kardex solo conoce la factura**, y el
> estado «Tránsito» de un pedido no significa que esté en la calle.

**`mod.fct_conteo_wms`** (con historia) — renglón de conteo × versión:
conteo_id, raiz_id, padre_id, tipo_origen, **origen** (`conteo` / `recepción`,
resuelto siguiendo la cadena hasta la raíz), almacen_id, estado, en_curso,
**momento** (fecha y hora del cierre o de la creación), articulo_id, teorico,
fisico, **contado bit** (vacío no es cero), diferencia, reemplazado_por,
esperada, recibida_logistica, entrada_erp, referencia_erp_cierre. Regla R12.

**`mod.fct_recepcion_wms`** - la tarea de recepción del WMS (`TipoOrigen =
Recepcion`), una fila por tarea, actualizada en sitio por `conteo_id`:
fecha_registro, fecha, almacen_id, referencia, proveedor, estado,
**estado_logistica** (`Exportado ERP` cuando Compras la cerró), placa, chofer,
documentos (JSON), fotos (cuántas), **entradas_tecleadas** (JSON `[{doc,
entryID, fileUrl}]`: lo que Compras tecleó), **ordenes** (JSON: las órdenes que
citan sus renglones), esperado, recibido (NULL si Logística no confirmó ningún
renglón), averias, lineas. Los renglones viven en `fct_conteo_wms` (`esperada`,
`recibida_logistica`). Se carga con `cargar.py --conteos` (y `--recepciones`).
Regla R04. Cargada el 30/09/2026: 326 tareas, 23 sin confirmar por Logística.

**`mod.fct_prestamo`** — movimiento de préstamo (clases 15 y 16): empresa,
fecha, documento, clase, rd_valor, contraparte (**hoy se lee de la observación:
el ERP no tiene campo**, y aparece escrita de 6 maneras distintas). Regla R11.

**`mod.fct_aprobacion`** — mensaje de aprobación: canal, remitente,
recibido_ts, documento_citado, **valida bit** (remitente en `ctl.aprobador` y
documento existente), evidencia_uri, hash_mensaje. Regla R10.

### Derivadas

Se recalculan en cada ejecución y guardan su `ejecucion_id`. La lógica ya existe
en el clon del WMS: esto es portarla, no inventarla.

| Tabla | Grano | Qué resuelve | Reglas |
|---|---|---|---|
| `mod.der_traslado_par` | renglón de salida | Salida ↔ entrada: `cuadra` · `clase equivocada` · `código cambiado` · `entrada duplicada` · `misma empresa` · `sin entrada` · `en tránsito` | R02, R03 |
| `mod.der_recepcion_conc` | recepción × artículo | WMS ↔ compra del ERP: `conciliado` · `brecha` · `sin entrada` · `sin recepción` · `registrada antes de llegar` | R04 |
| `mod.der_ruta` | envío × artículo | cargado / facturado / en tránsito / estado del envío | R05, R06 |
| `mod.der_devolucion_ciclo` | factura × artículo | factura → devolución → reingreso | R07 |
| `mod.der_saldo_estado` | artículo × almacén × día | negativo por libro y por edificio, fracción imposible, descuadre nuevo o heredado | R08, R09, R13 |
| `mod.der_ajuste_control` | documento manual | auditable, conteo citado, hallazgo citado, aprobación, neto del par de cruce, tolerancia aplicada | R10, R11, R14 |
| `mod.der_conteo_vigente` | artículo × almacén | El último conteo que vale, con la regla ya corregida: gana el **más reciente por hora**, no el último que cuadró | R12 |

---

## 5. `aud` — la bitácora

El estado se actualiza; los eventos solo se agregan. Permanente.

### `aud.regla`

| Columna | Tipo | Notas |
|---|---|---|
| regla_id | char(4) NN | `R00`…`R15` |
| version | int NN | Un dictamen guarda con qué versión se emitió |
| nombre | varchar(120) NN | |
| severidad_base | char(1) NN | `B` bloqueante · `A` advertencia |
| escalamiento | varchar(200) | Días → severidad |
| parametros | varchar(400) | Las claves de `ctl.parametro` que usa |
| area_responsable | varchar(40) NN | |
| sla_horas_habiles | int NN | |
| activa | bit NN | En marcha blanca, activa pero sin bloquear |

### `aud.ejecucion`
tipo (`nocturna` · `miercoles` · `precierre` · `corte` · `verificacion`),
**modo** (`marcha_blanca` = detecta pero no bloquea ni avisa), semana_id,
extracciones usadas, version_reglas, inicio_ts, fin_ts, estado, error.

### `aud.hallazgo`
El corazón de la bitácora. **La huella** (`regla + empresa + almacén +
documento + artículo`) es lo que hace que reejecutar actualice en vez de
duplicar.

| Columna | Tipo | Notas |
|---|---|---|
| hallazgo_id | bigint IDENTITY NN | |
| huella | char(64) NN | Única |
| **codigo_citable** | varchar(12) NN | `H38-0012`: semana + secuencia. Es lo que el personal escribe en la observación del ajuste, y lo que el lector reconoce |
| regla_id / regla_version | | |
| semana_hecho / semana_detectada | char(8) | Distintas cuando algo se registra tarde |
| severidad_actual | char(1) NN | |
| estado | varchar(24) NN | `Abierta` · `En investigación` · `Cerrada` · `Justificada` · `Reabierta` · **`Desaparecida – revisar`** |
| **es_heredado** | bit NN | Existía antes del arranque: plazo propio, no bloquea la primera semana |
| **arrastrado_desde** | char(8) | La semana en que nació |
| empresa / almacen_id / articulo_id | | |
| documento_erp / conteo_wms | | |
| cantidad_esperada / cantidad_observada / diferencia | decimal(18,4) | |
| unidad | varchar(30) | En plural |
| rd_impacto | decimal(18,2) | Lo esconde `_stripMoney` |
| detectado_ts / visto_ultima_vez_ts | datetime2(0) | |
| **vence_ts** | datetime2(0) | Calculado en **horas hábiles** con `ctl.calendario_operativo` |
| nivel_escalamiento | tinyint | 0 responsable · 1 supervisor · 2 gerencia |
| responsable / area | | |
| causa_raiz | char(2) | Catálogo `F1`–`F7` |
| resolucion / documento_correctivo / evidencia_uri | | |
| **aprobacion_id** | bigint | Enlace con `fct_aprobacion` |
| justificacion / aprobado_por / cerrado_por / verificado_en | | |

Reglas de cierre, que son de negocio y por eso viven aquí:

- **Cerrada** exige documento correctivo o evidencia **y** una reejecución
  posterior que ya no detecte la condición.
- **Justificada** exige texto y un aprobador distinto del responsable. Un
  bloqueante justificado nunca deja la semana como «Limpia».
- **Si desaparece sin acción registrada no se cierra solo**: queda como
  `Desaparecida – revisar`. Es el caso del 202, donde los residuos
  «desaparecieron» porque alguien metió un ajuste manual el mismo día.

### `aud.hallazgo_renglon`
hallazgo_id, articulo_id, cantidad_erp, cantidad_wms, diferencia. Para los
documentos de varios renglones.

### `aud.hallazgo_evento`
Solo se agrega (el permiso de la base lo garantiza): evento_id, hallazgo_id, ts,
usuario, accion, estado_antes, estado_despues, detalle.

### `aud.notificacion`
hallazgo_id, canal, destinatario, motivo (`nace` · `escala` · `dictamen`),
enviado_ts, estado_envio. **Un aviso por motivo, nunca por reejecución.**

### `aud.linea_base`
fecha_arranque, ejecucion_id, hallazgos heredados por regla, rd_total heredado.
Lo medido al 27/07/2026 como referencia: 28 negativos por edificio, 10 fracciones
imposibles, 27 provisionales sin reversar, 63 saldos guardados ≠ kardex.

### `aud.cierre_semana`
semana_id, inicio, fin, corte_ts, estado (`Abierta` · `Precierre` · `Congelada`
· `Limpio` · `Con excepciones` · `No cerrada` · `Reabierta`), foto (semana_id de
`foto.corte`), version_reglas, **firma_analista**, **firma_gerente**,
aprobacion_excepciones, acta_pdf, huella_acta, reabierta_por, reabierta_motivo.

---

## 6. Vistas y permisos

| Vista | Para qué |
|---|---|
| `vw_hallazgo_abierto` | Sin columnas `rd_*` |
| `vw_hallazgo_con_dinero` | Con ellas |
| `vw_estado_semana` | El tablero del cierre |
| `vw_dictamen_responsable` | Lo de cada quien, para el aviso de las 07:00 |
| `vw_monitor` | La que leerá el WMS |

Tres usuarios de base de datos:

- `lector_sic`: **solo lectura** sobre las bases del SIC. Es el único que las toca.
- `orquestador`: escribe en `AuditoriaCierre`; sobre `foto` y
  `aud.hallazgo_evento` solo puede **insertar**, así la inmutabilidad la
  garantiza el permiso y no la buena voluntad del código.
- `consulta`: solo las vistas.

La base vive **local** mientras se calibra; la instancia 24/7 se elige después.
No va en la instancia del ERP.

---

## 7. Volumen y retención

| Tabla | Volumen medido | Retención |
|---|---|---|
| `stg.*` | El kardex incremental son ~2,200 renglones/semana; los catálogos, 1,644 artículos y 660 dependientes por corrida completa | 90 días; las de corte, permanente |
| `foto.existencia_diaria` | 1,031 filas/día (medido en 54 días) → ~376 mil/año | Permanente |
| `mod.fct_movimiento` | ~318 filas/día en el alcance | Permanente |
| `aud.hallazgo` | 18 a 27 bloqueantes nuevos por semana en la simulación (83 la primera, por el arranque) | Permanente |

---

## 8. Qué columna sostiene cada regla

| Regla | Dónde se evalúa | Columnas decisivas |
|---|---|---|
| R00 completitud | `ctl.extraccion`, `foto.corte` | filas_leidas vs filas_cargadas, huella_lote |
| R01 documentos abiertos | `mod.fct_transaccion` | estado ≠ `Completa`, registros |
| R02 traslado sin recibir | `der_traslado_par` | dias_transito vs `traslado.transito_dias` |
| R03 traslado entre empresas | `der_traslado_par` | estado del pareo, clase, cantidad_master |
| R04 recepción ↔ compra | `der_recepcion_conc` | cantidad_total, recibido, fecha vs fecha del WMS |
| R05 tránsito de ruta | `der_ruta` | cantidad en clase 26 ≥ 1 con envío abierto |
| R06 despacho sin factura | `fct_packing` | lectura, **pedido_gemelo** |
| R07 devolución incompleta | `der_devolucion_ciclo` | reingreso, cantidades, sucursal |
| R08 saldo negativo | `der_saldo_estado` | saldo por libro **y** por edificio |
| R09 fracción imposible | `der_saldo_estado` + `dim_articulo` | es_fraccionable, parte decimal |
| R10 ajuste fuera de control | `der_ajuste_control` | auditable, aprobacion_id, neto del par vs unidad_minima_venta |
| R11 provisional / préstamo | `der_ajuste_control`, `fct_prestamo` | días sin reverso; saldo neto FIFO por contraparte |
| R12 conteo sin reflejo | `der_conteo_vigente` + `fct_movimiento` | diferencia ≠ 0 sin ajuste del ERP en ±3 días |
| R13 saldo guardado | `foto.existencia_diaria` | descuadre nuevo contra la foto anterior |
| R14 decimales | `fct_movimiento` clase 23 | ≥1 unidad o ≥RD$500 |
| R15 retrodatado | `fct_transaccion.registrado_ts`, `fct_movimiento.visto_primera_vez_ts` | registrado después de `foto.corte.foto_ts` |

---

## 9. Lo que queda abierto

1. **El plazo acordado con Desechables SM** (`ctl.acuerdo_prestamo.plazo_dias`).
   Mientras no esté, corre con 70/100 días medidos y el hallazgo sale marcado
   «sin acuerdo escrito».
2. **La contraparte del préstamo** no tiene campo en el ERP. Dos caminos:
   que el lector la saque de la observación (como hoy) o que se escriba con un
   formato fijo. Hasta decidirlo, `fct_prestamo.contraparte` se llena por lector
   y puede quedar en blanco.
3. **Los correos y WhatsApp de los aprobadores**, para que n8n valide un
   «APROBADO».
4. **R06, R07, R01 al corte y R13 por semana** no se pudieron simular hacia
   atrás: sus umbrales se calibran en la marcha blanca.

## 10. Lo que sigue

1. La extracción automática del WMS (hoy es un export a mano; sin ella R00
   bloquea toda semana, como pasó en las 4 últimas de la simulación).
2. Con eso, R12 —la brecha más grande entre las dos fuentes: 16 conteos
   «Cerrado con Ajuste» en el WMS con 35 renglones que nunca llegaron al ERP.
3. Marcha blanca de 2 a 4 semanas: las reglas corren en modo
   `marcha_blanca`, detectan y no bloquean, y los umbrales se calibran contra
   la línea de comparación de la simulación.

## 9. Las reglas que ya corren contra la base (30/09/2026)

`reglas.py` corre R12, R02, R03 y R04 contra `AuditoriaCierre` y escribe en
`aud.hallazgo` (con huella, código citable, plazo en horas hábiles) y en las
tablas derivadas. `--reglas R02,R04` elige cuáles; `--desde/--hasta` es el
rango (sin él, la última semana). Reejecutar el mismo rango **no duplica**: los
hallazgos se tocan (`sigue`), las derivadas se rehacen para ese rango.

### El pareo vive en `pareo.py`, y es el del WMS

`pareo.py` es el port, como funciones puras, de tres piezas del WMS clon que ya
tenían banco contra el ERP: `_expConciliarInter` (el pareo entre empresas del
Expediente), `_trasInternos` y `_trasEntreEmpresas` (Seguimiento de traslados)
y `_recepConciliar` + `_recepFilas` (Auditoría de recepciones). No toca base ni
ERP: entran listas y salen listas. Tres decisiones del port: las cantidades van
**sin convertir a master** (como en el WMS); el redondeo imita a `Math.round`
de JS (el empate va hacia +∞); los códigos se recorren **ordenados**, porque en
JS el orden de las llaves de un objeto depende de si el código parece número.

**Paridad medida** (`banco_pareo.py`): los mismos rangos que el clon grabó
contra el ERP el 28/09/2026, corridos aquí con los datos de la base:

| Grabación del WMS | Filas | Iguales en llave y estado |
|---|---|---|
| traslados, septiembre | 103 | **100 %** (aquí 15 más: un documento del 28/09 entrado después) |
| traslados, enero–junio | 828 | **99.5 %** |
| recepciones, enero–agosto | 1,419 | **98.8 %** |
| recepciones, agosto 101 | 121 | 92.6 % — la última semana de agosto estaba abierta en el WMS al grabar |

Dos cosas que hubo que fijar para poder comparar: el «hoy» de cada grabación
(traslados 28/09; recepciones **28/08**, la fecha del export: decide «en
tránsito» y «pendiente de Compras»), y que el `_recepUnicos` del WMS mete
objetos como llave de un `{}` y **solo conserva la primera cabecera** — aquí se
conservan todas y la llave de paridad no compara por eso.

### R02 / R03 — `mod.der_traslado_par`

Todos los pares, también los que cuadran (que son la mayoría): 756 entre
almacenes y 484 entre empresas en 2026. Lo estricto de Victor va en la regla y
no en el pareo: `traslado.transito_dias` (1) decide qué es «en tránsito» y qué
«sin recibir»; `interempresa.ventana_dias` (0) hace que un pareo que **cuadró
con días de por medio** sea hallazgo A.

Hallazgos 2026: **R02** 37 recibidos tarde (más de 1 día hábil: 202→101 13,
101→202 8, 101→203 8, 203→101 6) y 4 sin recibir; **R03** 19 con clase
equivocada, 9 que cuadran pero la entrada está fechada **un día antes** de la
salida, 8 corregidos en la misma empresa, y 18 B (código cambiado, duplicadas,
sin salida, salida con otra clase).

### R04 — `mod.der_recepcion_conc`

Una fila por tarea del WMS y artículo, más las entradas del ERP que ningún WMS
registró: 1,552 en 2026. Estados: `CONCILIADO` 896 · `SIN REGISTRO WMS` 472 ·
`EN WMS SIN ERP` 77 · `SIN CONFIRMAR EN WMS` 39 · `BRECHA` 33 · `RECIBIDO EN
CERO` 32 · `CANCELADA CON ENTRADA ERP` 3. `dias_erp_antes` es cuántos días
antes de que el WMS la recibiera el ERP registró la compra; **253 renglones (90
recepciones) están registrados antes de llegar**: 46 recepciones 1–2 días, 31
de 3 a 6, 13 de 7 o más. Esos días el sistema mostró mercancía que no había
llegado. Es hallazgo A aunque concilie.

La compra del ERP se carga **completa cada vez** (`cargar.py --recepciones`):
una recepción se edita después de creada y son 13 mil renglones en siete años.
La entrada del ERP se liga al kardex por `documento_id` en DPE y por
`referencia = 'RECEPCION: id'` en OPT. 472 compras del ERP sin recepción en el
WMS, concentradas en el 101 (marzo 63, mayo 96, julio 57): antes de acusar hay
que mirar si el WMS del 101 se usó esos meses.

### R05 — `mod.der_ruta` (30/09/2026)

La clase 26 (tránsito de ruta) casi siempre va en cero; cuando trae cantidad
descuenta de verdad. R05 evalúa **todos** los tránsitos con cantidad hasta la
fecha, de cualquier año (un envío abierto desde 2025 sigue descontando hoy), y
rehace `der_ruta` entera: son decenas de filas. El efecto es en unidades del
master, como en el Expediente (`pareo.estado_ruta`): tránsito + facturado −
cargado, cuando es positivo. Estados: `CUADRA` · `RESIDUO DECIMAL` (menos de
una unidad del master) · `EN RUTA` (abierto y dentro de `ruta.transito_dias`,
que Victor fijó en 1) · `ENVÍO ABIERTO` (B) · `ENVÍO CERRADO SIN REVERSO` (A) ·
`SIN ENVÍO` (A). Los envíos vienen de `mod.fct_envio` (con historia; `cargar.py
--envios` los trae completos cada vez, porque el estado y la fecha de cierre de
ruta se editan) y lo cargado y facturado de `fct_packing`.

El 30/09/2026: **87 tránsitos con cantidad**: 58 residuos decimales, 16 en
envíos cerrados sin reverso (el 10102520 del 30/09, 15 renglones y 69
unidades; el 10200003 del 25/08), 11 en envíos abiertos —entre ellos los dos
zombis de 2025: **10100672 (201 unidades desde el 04/02/2025)** y 10100963
(10)— y 2 que cuadran. 27 hallazgos.

Y un dato que hay que saber: las servilletas AGUILA del envío 10102268 (+15
exactos el 15/09) **ya no están**: el ERP puso ese tránsito en cero entre el
15/09 y el 30/09 con el envío todavía «Abierto», y la revisión del kardex
(`--revisar`) lo trajo a la base. Sin la revisión, R05 lo seguiría acusando.

### R06 — la línea de packing y la sobreventa

Lo cargado sin factura (o facturado de menos, o con la factura anulada) es
mercancía que salió y el kardex no sabe: hallazgo B, pasado un día hábil desde
el envío (`ruta.transito_dias`), esté abierto o completado: el camión de la
tarde se factura a la mañana siguiente. Lo facturado de más también es B: el
kardex descontó lo que no se cargó. El **pedido duplicado** (otro pedido del
mismo cliente con el mismo código facturado a ±1 día, `_expSqlGemelos` en una
segunda consulta solo con los candidatos) queda escrito y **no dispara**: en
2026 son 18 renglones, 16 de ellos el fantasma del envío 10102048.

La **sobreventa** se juzga con la existencia del edificio (101+102 juntos; el
202 y el 203 solos) al inicio del día del envío, **sumada hacia adelante desde
la base** (`existencia_familia`: el master y sus dependientes, en unidades del
master), más las entradas de ese día sin los traslados entre los dos libros:
`quedó = existía + entradas − max(cargado, facturado)`; sobreventa si quedó < 0
y la línea despachó algo. El script SQL del WMS reconstruye lo mismo **hacia
atrás** desde la existencia de hoy; por eso el banco no exige paridad en esa
columna, la reporta: sobre agosto–septiembre del 101, el WMS marca 7, aquí 9,
coinciden 5. Un despacho con sobreventa es hallazgo A aunque tenga factura.

2026: **21,043 líneas**, 34 sin factura (28 en febrero), **612 facturadas de
más** (480 entre mayo y julio: pedido 50, cargado 50, facturado 65 — dos
facturas del mismo pedido), 27 sobreventas (10 en el 101 en agosto). 673
hallazgos. Reejecutar el mismo rango no duplica.

**Paridad medida** (`banco_packing_base.py`): las tres grabaciones del reporte
de packing del WMS (25/09/2026), comparadas con `fct_packing` y los mismos
rótulos (`pareo.rotulos_packing`: CALIDAD, AUDIT, ESTADO):

| Grabación | Filas | Iguales en cantidades y rótulos |
|---|---|---|
| 101, 16/08–15/09 | 1,619 | **100 %** |
| todas, 01–07/09 | 670 | **100 %** |
| 101, 01–15/09 | 860 | **100 %** |

**Costo.** R06 sobre el año entero tarda 20 minutos (juzga la sobreventa de
cada línea; miles de combinaciones artículo × día); sobre una semana, **33
segundos**. El año es costo de una sola vez.

### R08, R09 y R13 — `mod.der_saldo_estado` (30/09/2026)

Sobre `foto.existencia_diaria` del día (sin fecha, la última foto con
existencia guardada), una fila por artículo × almacén con algo que decir:

* **R08 saldo negativo**: `negativo_libro` si el kardex del almacén está bajo
  −0.005; `negativo_edificio` si la suma de los libros del mismo artículo en el
  edificio (101+102) lo está. El hallazgo va **en el libro que miente**: si la
  suma es negativa, al menos un libro lo está, y el otro no recibe uno propio
  por «tu edificio está en negativo». La lectura dice si el otro libro lo cubre.
  Bloqueante apenas ocurre (Victor).
* **R09 fracción imposible**: decimales en el saldo de un artículo con
  `es_fraccionable = 0`. Bloqueante.
* **R13 saldo guardado descuadrado**: `|exist_guardada − saldo_kardex| >
  0.005`. `descuadre_nuevo` = la foto anterior con existencia no lo tenía. Solo
  se juzga con una foto de hoy. Bloqueante, área Sistemas, 48 h.

La primera foto (30/09): **8 negativos** por libro (los mismos 8 por edificio),
**5 fracciones imposibles**, **70 descuadres**. La segunda corrida: 0 nuevos,
todos «siguen».

### La línea base: el día uno todo es heredado

Decisión de Victor: lo existente al arrancar es «heredado» con plazo propio.
La primera corrida de cada regla es su línea base (`aud.linea_base`: fecha de
arranque, regla, cuántos) y todo lo que nace en ella lleva `es_heredado = 1` y
`arrastrado_desde` = su semana. Se aplicó el 30/09/2026 a las nueve reglas,
también a lo que las seis primeras ya habían escrito: **2,245 hallazgos
heredados** (R04 909, R06 673, R12 457, R13 70, R03 55, R02 41, R05 27, R08 8,
R09 5). Lo heredado **no cierra la semana**: se cuenta aparte y va en el acta.

### Desaparecida

Un hallazgo abierto que la corrida de su regla **no volvió a ver** queda
«Desaparecida» (con evento y `verificado_en`), no cerrado: el 21/09 en el 202
los residuos «desaparecieron» porque alguien metió un ajuste manual. Solo se
juzga lo que la corrida cubrió: con rango, los hallazgos de las semanas que el
rango cubre **desde su lunes**; las reglas de la foto y R05 cubren todo. (El banco lo prueba con una foto
fabricada en enero de 2025 y acotada a esa semana: sin acotar, marcaría los
reales de hoy.)

### El cierre de semana — `aud.cierre_semana` y `foto.corte`

```
python reglas.py --cerrar 2026-W40                                   # precierre: calcula y escribe
python reglas.py --cerrar 2026-W40 --analista "..." --gerente "..."  # con las dos firmas
python reglas.py --cerrar 2026-W40 --analista ... --gerente ... --aprobacion "APROBADO ..."
python reglas.py --reabrir 2026-W40 --por "..." --motivo "..."
```

La semana va de lunes a viernes por `ctl.calendario_operativo`; el corte es el
viernes a `corte.hora` (18:00) y la foto de corte una hora después
(`foto.corte`: las extracciones de la semana, las filas por tabla y su huella).
El estado lo decide **lo nuevo** —de esa semana o arrastrado de una anterior—
que siga abierto: un bloqueante (B) → `No cerrada`, por más firmas que traiga;
solo advertencias (A) → `Con excepciones`, que exige las dos firmas **y** la
aprobación de gerencia escrita; nada → `Limpio` con las dos firmas. Sin las dos
firmas queda en `Precierre` con el estado calculado a la vista. Reabrir deja
nombre y motivo, y la firma anterior queda escrita.

`banco_cierre.py` prueba las tres reglas sobre la foto real y sobre una foto
fabricada (negativo por libro y por edificio, descuadre nuevo y viejo), la
línea base de las nueve reglas, Desaparecida, y el cierre en sus siete estados.

### Las transacciones — `mod.fct_transaccion` (01/10/2026)

`TinvTransacciones` es el documento manual del ERP: trae la **observación**, el
**estado** y, en `MODIFICADO`, la **hora real de registro**, que el kardex no
tiene. `cargar.py --transacciones` la trae **completa cada vez** (5,077 en
siete años; cambian de `Abierta` a `Completa` y la observación se corrige) a
`stg.erp_transaccion` y a `mod.fct_transaccion` con historia. La observación
pasa por el lector de `src/lectura.py` y deja escrito: `lectura_obs` (los tipos
que reconoce), `conteo_citado`, `documento_citado`, `hallazgo_citado`
(`H38-0012`) y `auditable`. La foto (`--foto`) la refresca sola.

Cada movimiento manual queda enlazado con su transacción
(`fct_movimiento.transaccion_id`): mismo número, misma sucursal y a **±2 días**.
Sin la guarda de fecha, un número que se repite en otro año arrastra la
observación equivocada. En 2026 el enlace cubre el **100 %** (425 de 425).

`control_ajustes.py` tiene las decisiones como funciones puras:

* **`auditable`** — es `_expAuditable` del Expediente: las tomas físicas no se
  juzgan; sin observación, no; si cita el conteo o el documento de origen, sí;
  si nombra el artículo o al responsable, sí; si explica con seis palabras o
  más que digan algo, sí; lo demás es plantilla. **Paridad con el WMS: 43 de 43
  observaciones reales con el mismo veredicto.**
* **`saldo_fifo`** — el saldo de préstamos en dinero con antigüedad FIFO.
* **`clasificar_retro`**, `es_provisional`, `contraparte`, `citas`, `familia`.

### R01, R10, R11, R14 y R15 (01/10/2026)

| Regla | Qué mira | 2026 |
|---|---|---|
| **R01** documentos abiertos | transacciones que no están `Completa`, de cualquier fecha: existen y no han movido el kardex | **37**, la más vieja de marzo de 2020 |
| **R10** ajuste fuera de control | por documento manual (17, 18, 19) a `mod.der_ajuste_control`: más de RD$ 1,000 sin aprobación (B), no auditable (A); y el **par de cruce** descuadrado (B) | 213 ajustes: **147 sin aprobación**, 71 no auditables, **33 pares descuadrados** |
| **R11** provisional y préstamo | por **renglón**, lo declarado provisional sin reverso en 7 días (B); y el saldo FIFO de préstamos por contraparte: A a los 70 días, B a los 100, tolerancia RD$ 1,000 | 251 provisionales, **128 sin reversar**; 3 saldos de préstamo |
| **R14** decimales | clase 23 con una unidad o más, o RD$ 500 o más (A) | 0 |
| **R15** retrodatado | registrado después de la foto de corte de la semana de su fecha (B: la reabre), o con más de 1 día hábil de atraso (A) | 3 (2 reabren) |

Lo que conviene saber de cada una:

* **R10 sin aprobación**: hoy son todos, porque no hay dónde registrarla.
  `mod.fct_aprobacion` y `ctl.aprobador` están vacías: las llena n8n con los
  «APROBADO + documento» de Raúl Patrón y Ana Ejemplo.
* **R10 par de cruce**: entradas y salidas manuales del mismo día, edificio y
  familia (la subclase si agrupa; el prefijo de seis si es un rubro); el neto,
  en unidades del master, contra la unidad mínima de venta del master.
* **R11 préstamos** (`mod.fct_prestamo`, `mod.der_prestamo_saldo`): la
  contraparte sale de la observación — el ERP no tiene campo —. DPE con
  Desechables SM: RD$ 63,242 a favor; DPE sin identificar: RD$ 37,573; **OPT
  sin identificar: RD$ 630,498 en contra**, los préstamos de entrada de 2020 y
  2022 que nunca se cancelaron. El FIFO conserva el neto: el banco comprueba que
  el saldo es lo prestado menos lo devuelto.
* **R15**: `MODIFICADO` es la última modificación, no solo el alta: una
  transacción de una semana cerrada que alguien edita hoy también reabre.

Las cinco tienen su línea base del 01/10/2026 (R01 37, R10 208, R11 130, R14 0,
R15 3). `banco_ajustes.py` prueba las funciones puras, la paridad de
«auditable» y lo que las reglas escribieron.

### R07 — la devolución de tres vías, `mod.der_devolucion_ciclo` (01/10/2026)

`cargar.py --devoluciones` trae `TvenDevoluciones` (+detalle) de los últimos 90
días (o `--desde`) a `mod.fct_devolucion`: una fila por devolución y artículo,
con su master y su factor, lo devuelto, y lo que la **factura de origen** traía
**de toda la familia del master** (en unidades del master). Esto último no es un
detalle: se factura la caja y se devuelve la unidad. Comparando artículo contra
artículo, **514 devoluciones de 2026 saldrían «devueltas de más»** sin serlo.

R07 arma una fila por devolución y master y la concilia en tres vías
(`pareo.bandera_devolucion`, el port de `_expDevoluciones` del Expediente):

| Bandera | Qué es | Severidad |
|---|---|---|
| `SIN REINGRESO` | se devolvió y la clase 7 no reingresó nada al kardex | B |
| `REINGRESO DESCUADRADO` | reingresó otra cantidad | B |
| `DEVUELTA DE MÁS` | devolvió más de lo que la factura traía | B |
| `SIN FACTURA DE ORIGEN` | la factura que cita no existe | A |
| `EN OTRA SUCURSAL` | se devolvió en una sucursal lo facturado en otra | A |

Una sola bandera por fila, la de mayor efecto. El reingreso se busca en el
kardex por `doc_kardex` (sucursal + devolución) con la clase 7.

2026 (hasta el 30/09): **2,854 filas**, 2,848 concilian. **7 hallazgos**: 6 «en
otra sucursal» y 1 «sin reingreso». El ERP reingresa solo: el riesgo que queda
no es el reingreso que falta, es el reingreso automático de mercancía que nadie
inspeccionó. **Paridad con el WMS: 2,854 de 2,854 filas con la misma bandera**
(`banco_devoluciones.py` pasa las filas de la base por `_expDevoluciones` en
node), y completitud contra el ERP en cantidad de devoluciones y en unidades.

**La guarda del kardex.** Una devolución del día de la última carga del kardex,
o posterior, todavía no puede tener su reingreso en la base: queda `PENDIENTE
DE KARDEX` en `der_devolucion_ciclo`, sin hallazgo. El 01/10, con las
devoluciones cargadas ese día y el kardex del día anterior, **14 de 15 «sin
reingreso» eran falsas**.

### Lo que enseñó el segundo día (01/10/2026)

La primera corrida «del día siguiente» —la que hará n8n— dejó la semana 40 con
**94 bloqueantes**. Reales eran **6**. Todo lo demás salía de cruzar dos cosas
que no tenían la misma edad, o de mirar media semana. Lo que cambió:

1. **`cargar.py --diario`** corre todas las cargas en el orden que las reglas
   necesitan (62 s): la instantánea nueva del WMS desde Drive
   (`instantanea_nueva`: solo si no estaba extraída, y avisa si la más reciente
   tiene más de 36 horas), conteos, tareas de recepción, clases, artículos,
   kardex, revisión, transacciones, compras, envíos, packing, devoluciones y, al
   final, **la foto del día, que se vuelve a tomar** (una foto de la mañana
   contra un kardex de la tarde da descuadres que no existen). Si un paso falla
   lo dice y sigue: una fuente caída no deja el día sin foto.
2. **`reglas.py` sin fechas mira cinco semanas enteras, desde un lunes**
   (`--semanas`). Un hallazgo solo se vuelve a mirar si la corrida cubre su
   semana; con una ventana corta, la recepción que Compras cierra a las tres
   semanas quedaba abierta para siempre. Tarda **3 min 49 s**. Lo más viejo se
   repasa con `--desde 2026-01-01` (el domingo).
3. **«Desaparecida» solo juzga semanas completas**: las que el rango cubre
   desde su lunes. La corrida del jueves 24/09 al 01/10 marcó desaparecidos 41
   heredados de la semana 39 que eran del lunes, martes y miércoles.
4. **R04 parea con margen y emite solo el rango**: las tareas del WMS se leen
   desde 35 días antes (y 3 después) y las compras con su ventana. Una compra
   del 24/09 cuya tarea era del 22/09 salía «sin registro en el WMS». El banco
   comprueba que una semana sola da las mismas filas que dentro de abril a
   septiembre. La paridad con el WMS se mide con `margen=0`, que es como lee él.
5. **R04 no acusa donde el WMS no llega**: una compra del ERP del último día con
   actividad del WMS en la base, o posterior, queda pendiente (lo dice la
   corrida: «31 entradas del 21/09 en adelante: no se juzgan»). Es la misma
   guarda de R07, del otro lado. **Hoy el WMS de la base es el libro del clon,
   y el clon se quedó en el 21/09**: hasta que el exportador esté instalado en
   el WMS de producción, R04 y R12 no ven nada posterior. Por eso salieron de la
   línea base de R04 55 «sin registro» del 21/09 en adelante (909 → **854**).
6. **R06 espera un día hábil antes de acusar «sin factura», esté el envío
   abierto o completado.** El camión se completa en la tarde y se factura a la
   mañana siguiente: el envío 10102523 se completó el 30/09 a las 18:04 y sus
   facturas son del 01/10 a las 09:07; la corrida de las 09:06 levantó 45
   bloqueantes que un minuto después no existían. En septiembre, de 1,131
   facturas de packing: **346 el día del envío, 609 al día siguiente**, 75 a
   los dos y 101 a los tres (viernes a lunes).
7. **Una foto pasada tomada en vivo no se rehace.** Su existencia guardada no
   está en ningún otro sitio. `banco_foto.py` rehacía «la de ayer» para probar
   la foto sin existencia y el 01/10 le borró la suya a la del 30/09. Se
   reconstruyó con lo escrito ese día —el kardex visto hasta las 11:52
   (`visto_primera_vez_ts`) y los descuadres que R13 anotó—, comprobando las
   1,097 filas del lote original y el saldo de las 82 filas de
   `der_saldo_estado`; lo guardado de las filas sin descuadre anotado es exacto
   hasta 0.005. `cargar_foto` ahora se niega, y el banco usa un día sin foto en
   vivo.
8. **`banco_cierre.py` ya no supone una base recién nacida** ni prueba el
   cierre sobre la semana en curso (al limpiar borraba el precierre real):
   usa la primera semana del calendario y mide contra lo que había al empezar.

Con todo eso, dos corridas seguidas del día dan **0 nuevos y 0 desaparecidos**
en las reglas de rango, y el precierre de la semana 40 dice lo que hay: `No
cerrada`, **7 bloqueantes** (3 ajustes manuales sin aprobación, R10; 4
descuadres nuevos entre lo guardado y el kardex, R13), 1,990 + 560 heredados
aparte.

**R13 se mueve con la hora de la foto.** Tres fotos tomadas el 01/10 entre las
09:06 y las 10:00, en plena operación, dieron cada una 2 o 3 descuadres nuevos
y 2 o 3 desaparecidos: el ERP escribe el kardex y lo guardado en momentos
distintos, y una foto a media venta los ve a medias. La foto que juzga es la de
la noche, con el almacén cerrado; las de día sirven para probar, no para
acusar.

### R12 por asunto, no por conteo (02/10/2026)

R12 buscaba, para cada conteo «Cerrado con Ajuste», un ajuste del ERP que
cuadrara con **ese** conteo. Dos fallas, las mismas que tenía el módulo del WMS
«Conteos y cómo se cerró cada diferencia» y que se corrigieron allá el 01/10:

* una diferencia también se cierra con un **conteo posterior que cuadra**;
* si nadie la cerró, el conteo siguiente del mismo producto vuelve a medir la
  **misma** diferencia, y el ajuste que llega después hay que compararlo con esa
  última medición. El 001016010004 dio +5 el 26/08 y +6 el 01/09; el ERP ajustó
  +5 el 30/09: el +5 salía ajustado y el +6 bloqueante.

Ahora R12 decide con `cierre_conteos.py`, el port del módulo (función pura:
recibe los renglones contados y los ajustes, no lee de ninguna parte). Un
**asunto** es la diferencia de un producto en un almacén desde que aparece
hasta que un ajuste la cubre o un conteo cuadra. R12 dice **una cosa por
asunto**, en su última fila «cerrada con ajuste» (`para_r12`):

| Cómo terminó | R12 |
|---|---|
| ajustado o recontado y cuadró, a tiempo | nada |
| ajustado tarde (más de 3 días hábiles) | advertencia |
| sin cerrar, vuelto a ver por otro conteo, o ajustado solo en parte | bloqueante |

**Paridad con el WMS** (`banco_conteos_base.py`): el módulo corrido en node
sobre las hojas de la instantánea que la base cargó, con los ajustes de la
base: **1,443 de 1,443 filas** con el mismo estado, el mismo cierre, los mismos
días, lo mismo que queda y la misma lectura. (Dos filas difieren en una
milésima en la cifra: la base guarda la diferencia con cuatro decimales y
−0.0875 justo redondea distinto.)

Lo que cambió en la bitácora, con los mismos datos: de **468 hallazgos** por
renglón (372 bloqueantes) a **234** (145 bloqueantes, 89 advertencias): 439
asuntos «cerrados con ajuste», 205 cerrados a tiempo. Los 234 que salieron no
se marcaron «Desaparecida» —nadie los cerró: eran la misma diferencia contada
otra vez, o una que un conteo posterior cuadró—; se retiraron y la línea base
de R12 quedó en 226.

De paso: un hallazgo «Desaparecida» que la corrida **vuelve a ver** ahora se
reabre. Antes se quedaba así para siempre y no contaba para la semana (un
descuadre de R13 que va y viene entre dos fotos).

`regla_r12.py` es la versión anterior a la base (lee la extracción y el ERP
directo, conteo por conteo); queda como referencia de la simulación de ocho
semanas y **no** es lo que corre el cierre.

### De qué libro del WMS lee la base

R04 y R12 son las dos únicas reglas que leen el WMS; las otras trece son ERP
puro. La base acepta instantáneas de **un solo libro**, el de `ctl.parametro
wms.libro_id` (versionado: el anterior queda con su `vigente_hasta` y quién lo
cambió en `aprobado_por`). Hasta el 01/10/2026 fue el clon (`WMS - CLON`);
**desde el 02/10/2026 a las 12:48 es el libro real**, «APP - Registro Compras y
Conteo Cíclicos» (`1lbIsEBi…k-c`). El exportador corre dentro del WMS original
y deja sus instantáneas en `G:\Mi unidad\WMS instantaneas\produccion`
(`WMS_INSTANTANEAS` en `.env`); el clon sigue dejando las suyas en la carpeta de
arriba y la base ya no las mira. El cambio salió limpio: el 100 % de los 4,657
renglones de conteo de la base estaban en el libro real, ninguno sobraba, y
entraron 21 nuevos del propio día. Una instantánea de otro libro en la carpeta se avisa y no se carga, y
`cargar_wms` toma la última extracción buena **de ese libro** (el registro de
extracciones anota de qué libro vino cada una).

El paso al WMS real es deliberado: `cargar.py --cambiar-libro-wms` compara la
instantánea del libro nuevo con lo que la base tiene (columnas, renglones de
conteo en los dos libros, solo en uno, cambiados de estado, hallazgos que citan
conteos que desaparecen) y, con `--confirmar --por "nombre"`, cambia de libro y
retira lo que solo existía en el anterior. Los pasos completos están en
`WMS - CLON/INSTALAR_EN_WMS_ORIGINAL.md`, «Pasar del clon al WMS real».

`reglas.py` avisa (`AVISO WMS:`) cuando la última instantánea tiene más de 36
horas o cuando el libro no registra un conteo desde más de 3 días hábiles antes
de su propia instantánea: R04 y R12 callan, y callar no es estar limpio. Hoy
dice: «el libro del WMS no registra un conteo desde el 2026-09-21».

Para n8n, cada noche después de que el WMS exporte (entre las 19:00 y las
20:00; el disparador de Apps Script no da el minuto exacto):

```
python cargar.py --diario
python reglas.py
```

**Lo que falta**: el acta en PDF, los flujos de n8n (el disparador, las alertas
y la captura de aprobaciones) y el exportador en el WMS de producción.

### El aviso del cierre — `notificar.py` y n8n (02/10/2026)

El n8n de la empresa (un servidor en la web; su dirección está en el `.env`) no vive en la PC del cierre
ni puede entrar a ella: no corre la carga ni lee la base. Sirve para lo que sí
alcanza: **repartir avisos**. Es la PC la que empuja, igual que el WMS empuja su
instantánea.

`python notificar.py`, después de `reglas.py`, arma **un resumen por corrida**
—el estado de la semana, lo nuevo por regla y los diez bloqueantes de más
peso— y lo manda al flujo «Cierre semanal — Pulso, reporte del día y avisos»
(webhook `cierre-semanal-aviso`, con el secreto en la cabecera
`X-Cierre-Token`). El flujo lo envía a un chat de Telegram.

* **Un aviso por hallazgo, nunca por reejecución**: `aud.notificacion` guarda
  una fila por hallazgo y motivo (`nace`).
* **Solo se marca lo avisado si n8n contestó que lo recibió.** Si el flujo está
  apagado o Telegram falla, la corrida siguiente lo reintenta.
* **Lo heredado no avisa**: se cuenta en el encabezado.
* `.env`: `N8N_CIERRE_WEBHOOK` y `N8N_CIERRE_TOKEN`. Sin la primera, muestra el
  mensaje y no marca nada (`--mostrar` hace lo mismo a propósito).
* El servidor de n8n rechaza (403) al agente por defecto de Python: el envío
  lleva su propio `User-Agent`.

Mientras se afina el proyecto la PC no queda encendida de noche: la carga, las
reglas y el aviso se corren a mano. El disparo nocturno se decide cuando el
cierre viva en un equipo siempre encendido.


### El pulso de cada media hora y el reporte del día — `pulso.py`, `ciclo.py` (02/10/2026)

El aviso no es un parte al final de la semana: es **progresivo**, y no lo da
todo de golpe. Sale un **resumen corto** y el detalle se pide con **botones**.

| Mensaje | Cuándo | Qué dice |
|---|---|---|
| **Pulso** (`python pulso.py`) | cada media hora, en horario de operación | el estado de la semana (cuántos bloqueantes y advertencias, y cuántos había en el pulso anterior), nuevos y resueltos desde entonces, y las cuentas del día, un dato por renglón |
| **Reporte del día** (`python pulso.py --dia`) | al terminar la jornada | lo mismo para el día entero, más lo que queda abierto regla por regla |

**El menú (04/10/2026).** La primera versión mandaba un bloque de texto con
todo y no se podía leer. Ahora cada mensaje lleva diez botones y al tocar uno
el mismo mensaje cambia a esa sección:

| Botón | Lo de hoy | Lo pendiente de la semana |
|---|---|---|
| 📦 Compras | entradas del ERP (proveedor, factura, renglones) y recepciones del WMS (confirmada por Logística, con entrada del ERP) | R04 |
| 🧾 Ventas | facturas, envíos de ruta, packing (sin factura, facturado de más), devoluciones | R05, R06, R07 |
| ⚖️ Ajustes | cada ajuste manual: almacén, RD$, clase, observación (o «sin observación») | R10 |
| 🔢 Conteos | cada conteo: estado, líneas, cuántas con diferencia | R12 |
| 🔁 Traslados | documentos por clase | R02, R03 |
| ⚠️ Extraños | — | R01, R08, R09, R11, R13, R14, R15 |
| 🆕 Nuevos | los hallazgos que nacieron hoy y siguen abiertos | — |
| 🚦 Semana | — | todo, regla por regla, y lo heredado aparte |
| 🏠 Resumen | vuelve al pulso | — |
| ➕ Ver más | la página siguiente de la sección que se está viendo | |

* **Cada regla vive en un solo botón** (`pulso.REGLAS_DE`); el banco lo
  comprueba, y que la suma de los botones sea la del encabezado.
* **Los renglones de un mismo documento se juntan en una tarjeta** desde tres
  («Envío 10102534 — 34 renglones»): el 04/10 cuatro envíos abiertos eran 90
  de los 181 bloqueantes. El encabezado sigue contando hallazgos, que es lo que
  cierra o no la semana; la sección dice además «90 renglones en 7 casos».
* **Cómo contesta el bot si n8n no ve la base**: la PC no manda solo el
  resumen, manda el **paquete** (`pulso.paquete`): todas las secciones ya
  redactadas. n8n guarda el último (datos estáticos del flujo) y contesta cada
  botón con la sección guardada. El detalle es tan fresco como el último pulso
  y cada sección lo dice al pie. Con la PC apagada el bot contesta lo último.
* **Quién puede usarlo**: solo los chats de la lista `PERMITIDOS` del nodo
  «Buscar la sección» (y del disparador de Telegram). El bot se encuentra por su
  nombre y lo que muestra es de la empresa: a un chat que no está en la lista no
  se le contesta nada.
* **Nada se queda en «… y 25 más»**: lo pendiente va en páginas de cinco casos
  (`compras`, `compras#2`, …, hasta doce) y «Ver más» pasa a la siguiente. n8n
  recuerda qué sección y página ve cada chat.
* **El filtro de chat del disparador de Telegram no sirve para botones**: solo
  mira los mensajes escritos, y un toque de botón (`callback_query`) lo descarta
  sin arrancar el flujo. Por eso la lista de autorizados vive en el nodo de
  código. Costó un «los botones no responden» el 04/10.
* **El día que se muestra** (`pulso.dia_operativo`): sábado, domingo y feriado no
  son días de operación (`ctl.calendario_operativo`). Un pulso que sale en uno
  de esos días muestra el último día hábil y lo dice arriba; `--fecha` muestra
  cualquier otro. Las tareas programadas solo corren de lunes a viernes.
* **`detalle.py`** escribe todo lo abierto en Excel (`data/cierre/`), una hoja
  por caso y otra por hallazgo, para filtrar y repartir.

### Un reporte operativo sin montos y tres gerenciales (06/10/2026, noche)

La persona que opera pidió más detalle operativo en el reporte del día («tareas
que quedaron abiertas y cuántos días tienen, traslados sin cerrar y desde
cuándo, packing list con sobreventas, compras sin registrar, y si está todo
bien dejarlo comentado») y luego separó los reportes: **el operativo no lleva
montos; el dinero va solo en los gerenciales, en tres versiones: día, semana
(con comparaciones y proyecciones) y mes.**

| Reporte | Módulo | Archivo | A quién | Cuándo |
|---|---|---|---|---|
| Operativo del día | `operativo.py` | `operativo_AAAA-MM-DD.pdf` | operacion | cada día hábil, 18:10 |
| Operativo de la semana | `operativo.py --semana` | `operativo_AAAA-Wnn.pdf` | operacion | una vez, al cerrar la semana; desde la semana 41 |
| Gerencial del día | `reporte.py` | `gerencial_AAAA-MM-DD.pdf` | gerencia | cada día hábil, 18:10 |
| Gerencial de la semana | `direccion.py` | `gerencial_AAAA-Wnn.pdf` | gerencia | una vez, al cerrar la semana (viernes 18:00) |
| Gerencial del mes | `mensual.py` | `gerencial_AAAA-MM.pdf` | gerencia | una vez, al cerrar el mes (su último día hábil, 18:00) |

`entrega.py` los arma y los manda por n8n (`tipo: documento`); cada envío queda
en `aud.pulso` como `pdf_op`, `pdf_ops`, `pdf_dia`, `pdf_dir` o `pdf_mes` (en
`semana_id` va la semana, o el mes como `AAAA-MM`). Hoy todas las audiencias
llegan al mismo chat.

**El operativo del día mide solo lo del día** (pedido el 06/10 por la tarde:
«que el operativo mida solo lo del día y lo acumulado aparte; también puede
tener un reporte semanal de lo que queda abierto»). Siete controles con fecha de
hoy (el lunes, también sábado y domingo): conteos del WMS que se abrieron o se
cerraron (el cierre de uno viejo se ve en `fct_conteo_wms`: la versión vigente
sin curso que reemplazó a una en curso), recepciones del WMS y compras del ERP
con su conciliación (las compras de hoy quedan «por cruzar con el WMS» hasta la
vuelta siguiente: `pareo` no juzga una entrada del día en que el WMS todavía
corre), traslados enviados o recibidos, packing, envíos de ruta con su
tránsito, ajustes manuales y devoluciones con su reingreso. Cada uno «Al día»,
«En curso» (algo de hoy sigue abierto dentro de su plazo) o «Revisar» (algo de
hoy ya es un problema). **Lo acumulado va aparte**, en una tabla al final: por
control, cuánto sigue abierto de cualquier fecha, cuánto está atrasado, lo más
viejo y lo que entró y salió desde el reporte anterior.

**El gerencial del día también mide solo lo del día** (pedido el mismo 06/10).
La pérdida de hoy se cuenta como la de la semana (`dinero.py`): faltantes que un
conteo midió por primera vez hoy y ajustes negativos sin justificar de hoy, así
que los días de una semana suman la pérdida de la semana. Un faltante que viene
de antes y se volvió a medir hoy no es pérdida de hoy: va en una nota. Al lado,
lo nuevo a vigilar (casos que nacieron hoy y siguen abiertos, con su naturaleza)
y lo que se resolvió hoy (casos que pasaron a desaparecida, cerrada o
justificada); debajo, los ajustes manuales de hoy. Lo acumulado (pérdida abierta
y su cambio desde ayer, a vigilar, lo que espera decisión, acciones críticas y
si la semana cierra) va aparte, al final, y la página cabe en una hoja. El
06/10 «resuelto hoy» sumó RD$ 1.23 M, de los que RD$ 1.04 M eran las compras a
Optimar que ese día pasaron a traspaso: lo resuelto incluye lo que dejó de
verse por un cambio de regla.

**Los productos en cada renglón** (pedido el mismo 06/10: «agrega más detalles
al operativo, por ejemplo el nombre del producto»). Debajo de cada tarea,
recepción, compra, traslado, envío, ajuste y devolución van sus productos
(`lista_productos`: los de mayor cantidad o diferencia primero, sin la
presentación, «y N más»); en los conteos, primero los que tienen diferencia; en
una recepción sin diferencias, lo recibido.

**El packing list es el envío de ruta** (aclarado el 07/10/2026). El flujo:
pedido, asignación de ruta, reparto en camiones y choferes; el packing list se
crea con el movimiento ENVIO RUTA (clase 26), que reserva el inventario sin
facturarlo y lo saca del sistema por un tiempo; se confirma lo que se montó y se
libera como factura. El operativo ya no cuenta líneas cargadas: cuenta packing
list (`operativo.packing_del_periodo`): los creados en el día y los de días
anteriores que se cerraron ese día (en `fct_envio`, la versión vigente
«Completado» que reemplazó a una «Abierto»), con sus pedidos, líneas,
confirmadas y facturadas. De los cerrados, lo que no se montó (pedido mayor que lo
confirmado en `fct_packing`) lleva una pregunta para el día siguiente según la
existencia del sistema ese día (`existia` + `entradas`, 101 y 102 juntos): sin
existencia, «revisar en físico y validar»; con existencia, «¿no cupo en el camión
o no estaba en físico?»; y dice si su reserva sigue puesta (`der_ruta` en
`ENVÍO CERRADO SIN REVERSO` o `ENVÍO ABIERTO`). En lo acumulado, el control de
R05 se llama «Packing list con reserva». El 06/10 hubo 11 packing list (6
cerrados y facturados, 5 abiertos) y 4 de días anteriores cerrados ese día; 11
productos no se montaron y 3 siguieron reservados (el 10102541 y el 10102542).

**Cada diferencia de conteo lleva su cantidad y su nivel** (`operativo.nivel`),
por lo que vale al último costo del kardex: **bajo** si vale menos de 200
pesos (`conteo.nivel_bajo_rd`; pedido el 07/10: «esos conteos muchos quedan como
diferencia 0.1 ... no los consideres como diferencia ... colócalo igual, pero
aclarando que no es relevante»), **crítico** desde 10,000 (`conteo.nivel_critico_rd`,
el mismo tope del ajuste sin justificar) y **medio** en medio. Sin costo conocido
decide la cantidad (menos de una unidad, bajo). Lo bajo se muestra marcado «no
relevante» y no cuenta: un conteo con solo diferencias bajas queda al día y fuera
de lo acumulado. De las 2,504 diferencias de conteo de 2026, el 17 % vale menos de
200 pesos y el 22 % desde 10,000. Es la vista del reporte: la regla de residuo
del cierre (menos de una unidad y de RD$ 500, `residuo.*`) no cambia.

**La foto de cada día** (`aud.pendiente_diario`: fecha, control, clave, desde,
vencido). `entrega.py` la guarda al mandar el operativo del día, aunque n8n no
lo reciba; `--mostrar` no la guarda. Con ella salen «entraron» y «salieron»
(contra la foto anterior) y el movimiento de la semana (al empezar, entraron,
salieron, quedan; lo que entró y salió dentro de la semana cuenta en las dos
columnas). La primera foto es del 06/10/2026, por eso el operativo de la semana
empieza con la 41.

**El operativo de la semana** trae las listas de lo que queda abierto, con los
días de cada pendiente: tareas del WMS (recuentos y conteos cíclicos en curso;
recepciones sin la confirmación de Logística o sin cerrar por Compras),
traslados sin recibir, compras del ERP sin recepción, conteos por ajustar
(agrupados por conteo; los residuos decimales como cuenta), envíos de ruta con
tránsito y devoluciones sin reingreso; además, el packing y los ajustes sin
justificar de la semana. Plazos: `traslado.transito_dias` y `ruta.transito_dias`
(1), `conteo.dias_abierto` (1, también para que Logística confirme una
recepción: supuesto por confirmar), `conteo.dias_habiles_reflejo` (3), registrar
una compra 3 (`pareo.RECEP_DIAS_ANTES`), cerrar una recepción 7
(`pareo.RECEP_DIAS_COMPRAS`). Las recepciones y compras salen de los casos de
R04 que la última vuelta vio; lo heredado del arranque va como cuenta.

**Las tablas derivadas se rehacen por ventana, y lo viejo queda congelado.**
`der_traslado_par`, `der_recepcion_conc` y `der_devolucion_ciclo` solo se
reescriben dentro de la ventana de la vuelta: la semana en curso en las vueltas
de media hora (`--semanas 1`), cinco semanas a las 18:10. `reglas.py` dice que
lo más viejo se repasa «el domingo, el año entero», pero esa tarea no está
programada en Windows. Una fila más vieja guarda el estado de la última vuelta
que la vio (casi siempre la del arranque, 30/09): el operativo la marca con «†»
y esa fecha. Lo mismo pasa con los casos: 1,581 heredados (R02 41, R03 53, R04
818, R06 669) no se vuelven a ver desde el 30/09 y siguen «Abierta»; el
operativo no los cuenta. Correr el repaso del año no es inocuo: un caso
heredado registrado con otra huella podría volver como nuevo y crítico. Hay que
probarlo aparte antes de programarlo.

**Las proyecciones** (`proyeccion.py`, funciones puras; gráficas en SVG en
`graficas.py`). La pérdida semanal va a saltos: de 40 semanas, la mitad dejó
menos de RD$ 7k y cinco más de RD$ 180k. Por eso no se traza una recta:
«semana típica» es la mediana de 26 semanas; «próximas 4 semanas» y el cierre
del mes salen de lo que sumaron de verdad los tramos de semanas seguidas
(`ventanas`, `resto_del_periodo`). La primera versión multiplicaba la semana
típica por las semanas que faltaban y dio «octubre cerraría en RD$ 41k» al lado
de «las próximas 4 semanas, RD$ 181k»: la semana típica deja fuera las semanas
grandes. La exactitud y el registro de compras siguen su recta solo si lo que
sube o baja supera el vaivén (`tendencia(...)["clara"]`); si no, la mediana.
`dinero.exactitud` y `dinero.compras_wms` aceptan `periodo` (`dinero.mes` para
el mensual).

Bancos nuevos: `banco_entrega.py` (n8n de mentira y conexión que no guarda:
dos PDF al día a su audiencia, el operativo sin «RD$», lo del día y lo
acumulado aparte, la foto de lo abierto una fila por pendiente, el operativo y
el gerencial de la semana, el del mes, n8n caído) y `banco_proyeccion.py`.
Dos bancos dependen de la hora y fallaron el 06/10 por la tarde sin que el
código cambiara: `banco_devoluciones.py` (una devolución del 02/10 entró al ERP
ese día y la vuelta de media hora no repasa la semana anterior; la de las 18:10
sí) y `banco_foto.py` (compara los tránsitos de ruta contra el ERP en vivo: un
envío cerrado después de la última carga difiere hasta la siguiente revisión).

### Pérdida, a vigilar y la vista de dirección (06/10/2026, tarde)

**De dónde salía el «dinero en riesgo».** Revisado caso por caso contra el
kardex: de RD$ 5.97 M (1.94 en riesgo + 4.03 en espera) solo RD$ 0.63 M tenía
cara de pérdida: los pañales Cinturín XL (002001010016) y L (002001010014) del
202, que el conteo del 02/10 encontró −189 y −182 fardos y el del 02/09 ya −162
y −149, sin ajuste en el ERP (es un solo asunto: `cierre_conteos` lo encadena).
Las compras a Optimar (RD$ 1.04 M) eran traspasos en papel. El resto, compras sin
registrar en el WMS. La persona que opera decidió:

* **Pérdida** = el monto de una discrepancia: faltante de conteo (R12 con
  diferencia negativa) y ajuste negativo sin justificación (clases 18 y 19 que
  `control_ajustes.auditable` no da por justificadas, menos lo que un ajuste
  positivo del mismo día, edificio y familia compensa; el que registra un conteo
  no cuenta). **A vigilar**: operaciones abiertas que todavía no son pérdida (R01
  a R07, R11, conteos abiertos, ajustes positivos sin justificar). Lo demás no es
  pérdida. `dinero.py` lo decide (`naturaleza`); la severidad no cambia.
* **Las compras a Optimar se concilian solas** (`reglas.traspasos_de_optimar`):
  una compra de DPE a OPTIMAR IMPORTACIONES que OPT facturó desde el 102 (clase
  6, mismo artículo y cantidad, ±5 días) queda «TRASPASO DE OPTIMAR» en
  `mod.der_recepcion_conc` y no es hallazgo. Se decide después de conciliar:
  la paridad con el WMS no cambia. Las 15 líneas de las entradas 10104815 y
  10104816 desaparecieron; la excepción «Compras a Optimar» se cerró
  (`vigente_hasta`).
* **El descuadre que repite un envío** (R13): si es la misma diferencia que un
  envío dejó en el tránsito (R05, visto en los últimos 10 días), queda
  «DESCUADRE DE UN ENVÍO», observación, citando el envío. 10 de los 11 críticos
  de R13 del 06/10 eran eso.
* **Ajustes sin justificar, hoy en cero**: de los 22 ajustes de salida de las
  últimas 9 semanas, 2 no explicaban su origen y los dos registraban la
  diferencia de un conteo.

**La vista de dirección** (`direccion.py`): una hoja carta por semana cerrada
(corte del viernes 18:00), comparada con las siete anteriores: pérdida de la
semana (faltantes por asunto en la semana de su primera medición, con su última
medición, más ajustes sin justificar), exactitud (último conteo de cada producto
en la semana, dentro de 1 unidad o 2 %), compras en el WMS (líneas del ERP con
recepción; sin traspasos de Optimar), pérdida abierta contra el valor del
inventario (foto × último costo), hasta cuatro decisiones (faltantes abiertos de
RD$ 25,000 o más, lo que espera política con el % de registro del almacén,
ajustes sin justificar de RD$ 10,000 o más), por almacén y lo que hay que
vigilar. Las semanas pasadas se recalculan con lo que se sabe hoy.

**El reporte del día** (`reporte.py`) separa pérdida abierta (en rojo) y a
vigilar; la tabla va de mayor a menor monto con su marca.

**La entrega** (`entrega.py`, paso «pdf» de `ciclo.py --dia`): el reporte del
día a «operacion» cada día hábil a las 18:10, y la vista de dirección a
«gerencia» una vez por semana (la primera vuelta de las 18:10 con la semana
cerrada). n8n recibe el PDF en base64 (`"tipo": "documento"`) y lo manda con
«Mandar el PDF» (sendDocument) y tres renglones de resumen. Con
`cierre.mensaje` = 0 el texto largo del cierre ya no sale. Cada envío queda en
`aud.pulso` (`pdf_dia`, `pdf_dir`); las columnas `rd_perdida` y `rd_vigilar`
reemplazan a `rd_riesgo` desde ese día. La vista de la semana 40 salió a mano
el 06/10 a las 12:44. `banco_dinero.py` prueba todo esto.

**Las vistas SQL** (`aud.vw_caso.naturaleza`, `aud.vw_cierre_ejecutivo.rd_perdida`
y `rd_vigilar`) clasifican igual que `dinero.naturaleza`; `banco_valor.py`
comprueba que cuadran con el bot.

### Se apaga el pulso; llega el reporte en PDF (06/10/2026)

La persona que opera rechazó dos formatos de mensaje por exceso de texto
(ayer salieron 15 mensajes y 1,398 palabras) y decidió: por Telegram, al
instante, solo lo que necesita acción el mismo día; todo lo demás, en un PDF
al final del día.

**El pulso, apagado** (`pulso.enviar` = 0). La vuelta de cada media hora sigue
corriendo (carga, R00, reglas: los datos y las edades siguen al día), pero
`pulso.py` no manda mensaje: le deja a n8n solo el paquete (`"tipo":
"paquete"`), y n8n lo guarda sin mandar nada («Guardar el paquete» devuelve
vacío). Así el bot contesta al día a quien le escriba. En `aud.pulso` esas
vueltas quedan como `paquete`. Tampoco sale el cierre del mediodía
(`ejecutivo.horas`). Las alertas de escalamiento, apagadas aparte
(`escalamiento.avisar_desde_nivel` = 0): la antigüedad va al reporte. El
cierre de las 18:10 (`ciclo.py --dia`) sigue saliendo hasta que el PDF lo
reemplace. `banco_envio.py` prueba el silencio.

**Qué iría al instante** (propuesta, sin construir): ajuste manual de RD$ 10,000
o más (14 en 9 semanas), conteo cerrado con diferencia de RD$ 25,000 o más (6 en
9 semanas), saldo negativo nuevo, registro que reabre una semana cerrada, fuente
caída; quizás un recordatorio a las 16:30 de compras del día sin recepción. Lo
que no: compras sin recibir (se juzgan al día siguiente; 46 abiertas, ninguna
resuelta), envíos (40 de 61 se fueron solos en menos de 24 h), existencia
descuadrada (13 de 24 igual).

**El reporte** (`reporte.py`, por ahora la primera página). Una hoja carta que se
lee en treinta segundos: el sello del estado, el dinero en riesgo y su cambio
contra el cierre de ayer, las **acciones** (casos críticos juntados por regla y
documento o conteo: los 7 productos de un conteo son una acción), las 8 con más
dinero con su almacén, área, antigüedad y monto, el reparto por área y por
almacén, el dinero de cada día de la semana, lo nuevo y lo resuelto del día y
lo que espera política. El HTML se imprime con Edge sin ventana, con
Bahnschrift y Segoe UI de Windows; PDF y HTML van a `data/cierre/` (no se
versiona). El área de cada regla (`AREA`) es una propuesta sin confirmar.

### De alerta operativa a control con dinero (05/10/2026, tarde)

Responde al documento «Mejoras para Bot»: el sistema contaba casos y no
decía cuánto valían; el semáforo vivía en rojo por dos políticas sin definir;
no había edad ni escalamiento; y nada revisaba las fuentes antes de juzgar.
Esquema en `sql/02_valor_y_control.sql`.

**El dinero en riesgo** (`aud.hallazgo.rd_impacto`, `costo_unitario`). Lo pone
`reglas.registrar`: el monto que la regla traiga (R07, R10, R11, R14; R01 y
R15 el de su transacción) o, si no, las unidades en juego (`en_riesgo` o
`diferencia`) al **último costo del artículo en el kardex** (`costo_de`). Es lo
que vale la mercancía cuya situación el ERP y el almacén no cuentan igual; **no
es una pérdida confirmada**. «En riesgo» en el bot = la suma de los casos
críticos que cuentan para el cierre. El lunes 05/10: RD$ 4.91 M en 32 casos,
de los que RD$ 3.86 M eran compras en espera de política.

**El tipo y el tercero** (`tipo`, `tercero`). El estado que la regla le dio
(`SIN REGISTRO WMS`, `ENVÍO ABIERTO`, `CONTEO SIN REFLEJO EN ERP`…, el
vocabulario de los reportes del WMS) y el proveedor o contraparte. Con eso el
botón «Por tipo» dice qué detectó el sistema sin leer el texto. No es la causa
raíz: `causa_raiz` (F1–F7) la pone quien resuelve, y todavía nadie la captura.

**El ABC** (`mod.der_abc`, `clase_abc`; `reglas.derivar_abc`, una vez al día).
Por lo que la **familia** (el master y sus códigos) vendió en `abc.meses` (12)
al costo, en los almacenes del cierre: A hasta el `abc.cortes` 80 %, B hasta el
95 %, C el resto y lo que no vendió. El 05/10: 42 familias A (RD$ 236 M de
294 M), 61 B, 902 C.

**La prioridad** (`pulso.prioridad`). El orden de las tarjetas ya no es «el
grupo más grande»: es dinero × peso del ABC (`prioridad.peso_abc`, 1.5 / 1.2 /
1.0) × (1 + `prioridad.peso_nivel` 0.25 × nivel de edad). **No cambia la
severidad**: crítico u observación lo sigue decidiendo la regla. Hacer que un
monto o una antigüedad vuelva crítico lo que no lo es (o al revés) es cambiar
el criterio de cierre que fijó Victor, y eso es decisión suya; el único caso
aprobado es el residuo.

**Lo que espera política** (`ctl.excepcion`, `aud.hallazgo.aislado_por`,
`reglas.aplicar_excepciones`). Una excepción dice regla, tipo, almacén y patrón
de tercero. Lo que cumple no cuenta como crítico ni entra en el dinero en
riesgo; el bot lo muestra **siempre** aparte (🧱), con su cuenta y su dinero.
Mientras haya algo aislado la semana no queda «Limpia»: a lo más «Con
excepciones», que aprueba gerencia. Se decide en cada corrida sobre todo lo
abierto; levantarla es ponerle `vigente_hasta`. Vigentes desde el 05/10:

| Excepción | Qué aísla | El 05/10 |
|---|---|---|
| Compras a Optimar Importaciones | R04 · SIN REGISTRO WMS · proveedor `OPTIMAR IMPORTACIONES%` | 2 entradas, 15 renglones, RD$ 1.04 M |
| Compras del 202 sin recepción en el WMS | R04 · SIN REGISTRO WMS · almacén 202 | 12 entradas, 32 renglones, RD$ 2.82 M |

El documento de mejoras daba por hecho que 24 de los 32 críticos eran de estas
dos cosas; eran 14. Los otros 18 (RD$ 1.05 M) siguen en el semáforo.

**La edad y el escalamiento** (`horas_habiles`, `nivel_escalamiento`;
`reglas.actualizar_edades`). Horas de reloj desde que se detectó —o se
reabrió—, **sin contar sábado, domingo ni feriado**: lo detectado el viernes a
las 13:00 cumple 24 horas hábiles el lunes a las 13:00. Niveles 1, 2 y 3 a las
24, 48 y 72 (`escalamiento.horas`). Lo aislado no escala. Al llegar a 48 y a 72
(`escalamiento.avisar_desde_nivel` = 2) sale una **alerta de escalamiento**: un
mensaje por nivel con los casos que lo cumplieron, a la audiencia `supervision`
(48) o `gerencia` (72); queda en `aud.notificacion` (`escala2`, `escala3`) y no
se repite. `vence_ts` (el plazo por regla, con jornada de 10 horas) quedó sin
uso: la edad es esta.

**R00, la salud de las fuentes** (`salud.py`, `ctl.salud`). Después de la carga
y antes de las reglas mira la base: cada tabla del ERP, por empresa, leída hace
menos de `r00.erp_minutos` (45) —si no, **bloquea**: las reglas no corren y el
mensaje sale con los casos de la vuelta anterior y un «OJO» que lo dice—; el
WMS exportando hace menos de `r00.wms_minutos` (90) y sin caída de filas
(`r00.caida_pct`, 10 %) —si no, avisa—; y la foto del día. La instantánea
truncada ya la rechazaba `extraer_wms` (filas declaradas contra filas llegadas).

**Los mensajes, por audiencia.** Cada mensaje lleva `audiencia` y n8n lo manda
a los chats de esa lista (tabla `AUDIENCIAS` en los dos nodos de código; hoy
las tres apuntan al mismo chat):

| Mensaje | Audiencia | Cuándo |
|---|---|---|
| Pulso | `operacion` | cada media hora |
| Cierre semanal (resumen ejecutivo) | `gerencia` | `ejecutivo.horas` (12:00) y 18:10 |
| Escalamiento a 48 h / a 72 h | `supervision` / `gerencia` | cuando un caso cumple el umbral |

El cierre semanal no trae el volumen del día: estado, dinero en riesgo, dónde
está, por almacén y lo que espera política. Es también el botón «Semana».
Botones nuevos: «Top riesgo» (los críticos de mayor a menor dinero),
«Almacenes» y «Por tipo».

**Vistas** (para Excel o un tablero): `aud.vw_caso` (un caso por fila),
`aud.vw_cierre_ejecutivo` (una fila: estado, casos, dinero, vencidos, en
espera) y `aud.vw_top_sku`. `banco_valor.py` comprueba que cuentan lo mismo que
el bot.

**Lo que el documento pedía y no se hizo, y por qué.** (1) Aprobar o ajustar
desde Telegram: en pausa en el propio documento; además el ERP es de solo
lectura: el bot nunca va a generar un ajuste ni un folio en el SIC. (2) Una
fórmula que cambie la severidad por monto o por edad: ver «La prioridad». (3)
Responsable de conteo y digitador en la tarjeta: la base no los tiene. (4) Sacar
el proceso de esta PC y leer el WMS sin Drive: es un plan (servidor que no se
duerme con acceso al ERP; API de Sheets con cuenta de servicio), no un cambio
de código de hoy.

### Lo que se comprobó después de activarlo (05/10/2026, 15:30 a 16:00)

**La salida de los mensajes tiene banco** (`banco_envio.py`). Los demás bancos
prueban el texto; ninguno probaba lo que `pulso.main()` hace después de armarlo,
y ahí fue donde falló el pulso de las 11:30. Este corre `main()` de verdad
contra la base con n8n de mentira (nada sale a Telegram; la dirección del
webhook se cambia por una que no existe) y con una conexión que no guarda: lo
escrito se mira dentro de la transacción y se deshace. Cubre el pulso, las
alertas de 48 y 72 horas (una por nivel, a su audiencia, sin repetirse), el
corte de `ejecutivo.horas`, la vuelta de las 18:10 y n8n caído. Se corre entre
vuelta y vuelta: escribe en las mismas tablas que el pulso, aunque lo deshaga.
**Antes de activar un mensaje nuevo, este banco.**

**Los parámetros nuevos están en `ctl.parametro`** (los siembra
`sql/02_valor_y_control.sql`; son los mismos valores que el código usa si la
fila falta). Nadie los ha aprobado: dicen «valor inicial, por confirmar».

| Clave | Valor | Qué mueve |
|---|---|---|
| `prioridad.peso_abc` | 1.5,1.2,1.0 | cuánto pesa un artículo A, B o C en el orden de los casos |
| `prioridad.peso_nivel` | 0.25 | cuánto suma cada nivel de edad |
| `escalamiento.horas` | 24,48,72 | los umbrales de edad (ya existía, de Victor) |
| `escalamiento.avisar_desde_nivel` | 2 | 2 = alerta a las 48 y a las 72; 1 = también a las 24; 0 = sin alertas |
| `ejecutivo.horas` | 12:00 | a qué horas sale el cierre semanal además del de las 18:10 (lista: «12:00,16:00») |
| `abc.meses` · `abc.cortes` | 12 · 80,95 | con cuántos meses de venta se clasifica y dónde cortan A y B |
| `r00.erp_minutos` · `r00.wms_minutos` · `r00.caida_pct` | 45 · 90 · 10 | cuándo R00 bloquea (ERP) o avisa (WMS, copia a medias) |

**Lo que el dinero en riesgo no es.** (1) No es pérdida: en R04, que el 05/10
era el 88 % del dinero, es mercancía que el ERP entró y de la que el WMS no
tiene recepción. (2) Suma casos, y dos reglas pueden ver las mismas unidades
desde dos lados. El 05/10 seis artículos tenían más de un hallazgo crítico;
solo en uno eran las mismas unidades (RD$ 16,156 de 1.05 M), el de abajo.

**Una entrada con fecha futura.** La entrada de compra 10104819 (101, factura
90540203) se registró el 02/10 con **fecha de factura 29/10/2026**, y el kardex
tomó esa fecha. La existencia guardada ya tiene las 4 unidades; el kardex «a
hoy» no. Por eso el mismo producto sale dos veces: R13 (guarda 46, el kardex
suma 42) y R04 (entrada sin recepción en el WMS). El descuadre se va solo el
29/10 o cuando Compras corrija la fecha. Es el único movimiento con fecha
futura en todo el kardex; no hay regla para eso (R15 mira lo retrodatado).

**El escalamiento y lo reabierto.** La edad de un hallazgo reabierto cuenta
desde que se reabrió. `aud.notificacion` admite un aviso por hallazgo y motivo
(`escala2`, `escala3`): si un hallazgo que ya se avisó a las 48 horas se cierra,
se reabre y vuelve a cumplir 48, **no** se avisa otra vez; se sigue viendo en el
pulso con su ⏰. Al 05/10 ningún hallazgo no heredado se ha reabierto nunca. Al
revés: si a un caso ya avisado se le suma un renglón nuevo, el caso se avisa
una vez más.

**R06: la sobreventa no baja la severidad** (`reglas.severidad_r06`). Un
`if sobre: sev = "A"` después de la lectura dejaba como observación una línea
cargada sin factura que además fuera sobreventa. Ninguna línea había caído en
las dos cosas; ahora la lectura crítica manda.

**R12: el conteo cerrado con ajuste es crítico desde el primer minuto, y hay
un interruptor para darle plazo** (`reglas.juicio_r12`, `conteo.reflejo_en_plazo`,
apagado). Los 3 días hábiles de Victor (`conteo.dias_habiles_reflejo`) solo
separan el ajuste que entró a tiempo del que entró tarde; mientras nadie ajusta,
`para_r12` dice B. El 05/10 a las 18:16 se habían cerrado con ajuste tres
conteos esa tarde (RCT-20261002-1146-779 del 202, CIC-20261001-0959 y
CIC-20261001-1018 del 203) y el semáforo pasó de 18 a 28 críticos y de RD$ 1.05
M a 1.70 M en una vuelta. Encendido, lo «SIN CERRAR» dentro de los 3 días
hábiles del conteo es observación «POR AJUSTAR, EN PLAZO» (a la vista, con su
dinero); al cuarto día, crítico; vuelto a ver o ajustado en parte no tienen
gracia. Probado contra la base en una transacción deshecha: apagado no cambia
nada; encendido, 12 hallazgos pasarían de B a A → 16 críticos y RD$ 1,046,618.
Lo decide Victor (es criterio de cierre). De paso, el texto del hallazgo dejó
de decir «el WMS lo cerró con ajuste el <fecha>»: esa fecha es la del conteo; la
base no sabe a qué hora lo cerraron.

**La laptop.** La PC del cierre es una Dell Precision 3551 (laptop). El 05/10
estuvo en espera moderna de 15:57 a 18:14 (System: Kernel-Power 506/507): no
corrieron los pulsos de 16:00 a 18:00; el de las 18:00 arrancó a las 18:03 en un
despertar de segundos, se congeló y terminó a las 18:16 al despertar de verdad
(la carga tardó 782 s de reloj); la tarea de las 18:10 la rechazó el
Programador (0x800710E0) y el cierre semanal se mandó a mano a las 18:24
(`python ciclo.py --dia`). Las tareas ya permiten batería; despertar la laptop
no sirve si está cerrada. Hubo además un pulso a las 18:30 que el disparador
(07:30 + 10 h 45 min) no debía dar; pendiente de ver si se repite.

**`banco_foto.py` comparaba de más.** Contaba las filas marcadas como borradas
en el origen (la base las conserva) contra el ERP, que ya no las tiene; de día
lo tapaba lo que entraba después de la carga. Ahora compara solo lo vivo.

**R05: el tránsito que se reversa no es un tránsito con cantidad.** Un envío
que descuenta −0.5 y lo devuelve con +0.5 dejaba en `mod.der_ruta` una fila con
tránsito cero (nueve el 05/10, todas «CUADRA», ninguna hallazgo). La consulta
ahora las deja fuera (`HAVING`), y `banco_packing_base.py`, que fallaba por
ellas desde la mañana, vuelve a pasar entero.

### Los conteos abiertos y el WMS de anoche (05/10/2026)

El lunes a las 11:00 el bot decía «Conteos: 0 abiertos» en el 101 mientras el
WMS mostraba un cíclico iniciado esa mañana y un recuento abierto desde el
viernes. Dos fallas distintas:

* **«Abiertos» contaba solo los que empezaron hoy.** Ahora son todos los que
  siguen abiertos, de cualquier día, con la fecha del más viejo; «cerrados»
  son los de hoy. Y entran los **recuentos de una recepción** (`origen =
  'recepcion'`, `tipo_origen = 'Recuento'`): el WMS los pone en «Recuentos» y
  el filtro anterior (`origen = 'conteo'`) los dejaba fuera. Lo único que no es
  conteo es la tarea de recepción misma (`tipo_origen = 'Recepcion'`).
* **El WMS de la base era el de anoche** (el exportador corre una vez al día).
  Lo que se hizo hoy en el WMS no puede aparecer. Ahora, si la instantánea es
  de antes de que empezara el día, el pulso no da ceros: dice «⏳ El WMS llega
  hasta el …», no cuenta los cerrados de hoy y los abiertos son los de esa
  hora. El mismo día se creó en el WMS original un activador del exportador
  cada 10 minutos; la carga salta una instantánea a medio bajar y usa la
  anterior.
* **Un conteo abierto tiene un día hábil de plazo** (`conteo.dias_abierto` =
  1): R12 lo marca como observación solo si sigue abierto al día hábil
  siguiente. Un cíclico que se está haciendo hoy no es un pendiente; los dos
  de la mañana del 05/10 se borraron (nacieron y no debían, ninguno avisado).

### Crítico y observación, por caso; residuos y aprobaciones (05/10/2026)

Decisiones de la persona que opera, sobre la explicación de los 103
«bloqueantes» del lunes:

* **Nombres.** Lo que la base llama `B` (bloqueante) y `A` (advertencia) se
  **muestra** como **crítico** y **observación**. «Bloqueante» se leía como
  que algo se detenía en la operación. La regla no cambia: un crítico abierto
  deja la semana sin cerrar. En la base, en el código de las reglas y en este
  diccionario siguen B y A.
* **Por caso.** El bot cuenta casos, no renglones (`pulso.casos`): un caso es
  lo que una acción resuelve, el documento (envío, entrada, ajuste, traslado),
  en R04 sin entrada la recepción del WMS, y si no, el hallazgo (en R12 cada
  producto de un conteo es su propia diferencia). Un caso es crítico si
  alguno de sus renglones lo es. Los 103 del lunes eran 43 casos (un envío
  abierto ponía 18). `aud.pulso.casos_b/casos_a` guardan la cuenta por caso;
  las filas anteriores contaban renglones y no se comparan.
* **Residuos** (`reglas.residuo_fn`, parámetros `residuo.unidades` = 1 y
  `residuo.rd` = 500): en R08, R12 y R13 una diferencia de menos de una unidad
  **y** de menos de RD$ 500 al último costo del kardex es observación, no
  crítico. El tope en dinero sostiene lo que vale: 0.993 cajas de envases #4
  son RD$ 6,931 y siguen críticas. R09 (fracción imposible) no cambia: el
  decimal es justamente lo que vigila. Al correrlo pasaron de B a A 98
  hallazgos abiertos, la mayoría heredados.
* **Aprobación de ajustes suspendida** (`ajuste.exigir_aprobacion` = 0): R10
  no exige aprobación sobre RD$ 1,000 hasta que exista la captura de
  aprobaciones (el sistema no las veía: ningún ajuste podía salir de crítico).
  Se justificaron 110 hallazgos (6 de la semana, 104 heredados) con ese motivo
  y 43 heredados que además no eran auditables bajaron a observación. Sigue
  vigente lo demás de R10: no auditable (observación) y par de cruce
  descuadrado (crítico). Volver a exigirla es poner el parámetro en 1.
* Un cambio de severidad deja su evento (`accion = 'severidad'`) en
  `aud.hallazgo_evento`.

### El filtro por almacén (05/10/2026)

Una quinta fila de botones: **Todos · 101+102 · 202 · 203**. Al tocar un
almacén, la sección que se está viendo se filtra a ese almacén; el ✓ marca el
activo.

* **101 y 102 van juntos**: son el mismo edificio con dos libros
  (`mod.dim_almacen.edificio`); uno solo devuelve media historia. Los filtros
  salen de `dim_almacen` (`pulso.filtros`), uno por edificio en alcance.
* En el ERP **la sucursal es el almacén** (compras, envíos y devoluciones
  traen `sucursal_id` = 101, 102, 202, 203; comprobado contra el kardex): el
  filtro usa `sucursal_id` donde no hay `almacen_id`.
* El paquete trae cada vista entera: `todos/compras`, `a203/compras#2`… (~55
  páginas). **Cada botón lleva en su dato el almacén, la sección y la página**:
  el mensaje sabe lo que muestra y n8n no guarda estado por chat.
* En la vista de un almacén el estado de la semana es el de todos (la semana
  cierra o no entera) y las cuentas son las del almacén; nuevos y resueltos se
  cuentan desde que empezó el día (el «a las 9:00 había…» es de todos).
* El banco comprueba que las cuentas del día de los tres filtros sumen las de
  «Todos» (con el viernes 02/10: 13 + 28 + 115 = 156 facturas) y que los
  hallazgos se repartan sin perder ninguno.
* **«Hoy» dice qué horas cuenta**: «Hoy · de 00:00 a 09:00», hasta la lectura
  del ERP. Lo pidió la persona al dudar de 47 facturas a las 9:00: eran 42 del
  203 (40 entre las 08:40 y las 08:59, números consecutivos) y 5 del 202.

### Los plazos se cuentan en días hábiles (04/10/2026)

R02/R03 («en tránsito» contra «sin recibir», `traslado.transito_dias`) y R05
(«en ruta» contra «envío abierto», `ruta.transito_dias`) contaban días de
calendario. El domingo 04/10 lo que salió el viernes amaneció vencido sin que
nadie pudiera recibirlo: **97 bloqueantes falsos** (90 renglones de cuatro
envíos y 7 de cinco traslados), 181 en el encabezado donde había 84.

* `reglas._dias_habiles_fn` cuenta con `ctl.calendario_operativo`; R05 la usa
  directo y R02/R03 la pasan a `pareo.py` como `dias_fn`.
* `pareo.py` sin `dias_fn` sigue contando días de calendario: es el port del
  WMS y su paridad no cambia. Lo estricto del cierre va en la regla, no en el
  pareo.
* Los 97 se borraron de `aud.hallazgo` (nacieron y desaparecieron el mismo día
  por el defecto, ninguno avisado); con días hábiles vuelven a nacer el martes
  si para entonces siguen abiertos.
* R11 (`provisional.dias`, 7) sigue en días de calendario: una semana es una
  semana.

* **`aud.pulso`** guarda cada mensaje (tipo, hora, semana, abiertos, nuevos,
  resueltos, si llegó, texto). El pulso compara contra el último que **sí
  llegó** del mismo día; el primero, contra la medianoche. Un pulso perdido no
  pierde hallazgos: el siguiente abarca su ventana.
* **Cada mensaje dice de qué hora es cada fuente** («ERP de las 14:38 · WMS de
  las 12:47»). El ERP se lee en cada vuelta; el WMS es tan fresco como su última
  instantánea. Con el exportador solo de noche, la parte del WMS del pulso es
  la de anoche y el mensaje lo dice.
* El reporte del día marca `aud.notificacion` igual que `notificar.py`.
* La operación del día son **cuentas, no juicios**: los juicios son los
  hallazgos de las reglas.

**`ciclo.py` es la vuelta completa**: `cargar.py --diario` → `reglas.py`
(la semana en curso para el pulso, cinco semanas para el reporte del día) →
`pulso.py`. Medido el 02/10: 54 s de carga, 41 s de reglas, 1 s de mensaje. Lo
dispara el Programador de tareas de Windows de la PC del cierre (con
`pythonw.exe`, sin ventana); n8n no puede (no ve el ERP ni la base). Una vuelta a la vez (`logs/ciclo.lock`); la salida de
cada paso queda en `logs/ciclo_AAAA-MM-DD.log`, que no se versiona.

**Si algo falla, el mensaje sale y lo dice**: renglón «OJO: la carga falló en:
…» o «las reglas no corrieron: los hallazgos son de la vuelta anterior». Un
pulso puntual con datos viejos y sin avisarlo es peor que ninguno.

**La poda** (`cargar.podar_wms`, último paso de la carga diaria): de cada día
ya pasado, `stg.wms_hoja` conserva solo la última instantánea. Cada una pesa
~8 MB; con el WMS exportando cada media hora, sin poda la base (SQL Express,
tope de 10 GB) se llenaría en un par de meses. El renglón de `ctl.extraccion` y
el archivo en `data/stg/wms/<id>` quedan.

En n8n el flujo se llama «Cierre semanal — Pulso, reporte del día y avisos» y
tiene dos entradas: el webhook que recibe el paquete de la PC y el disparador
de Telegram que recibe los toques de botón. Todos los mensajes salen por
Telegram, con el bot propio «Cierre Diario DPE». **El correo se dejó fuera (decisión del
02/10/2026)**: n8n no tenía cuenta de Gmail y no se quiso montar una. `pulso.py` y
`notificar.py` siguen armando la versión HTML, que hoy nadie reparte.

## 11. La recepción del servicio y las OC del SIC (etapa 6, F1 · 10/11/2026)

`sql/03_recepcion.sql` (se puede correr las veces que haga falta). Lo carga `cargar.py --diario` con dos pasos nuevos,
después de compras y kardex: `cargar_oc.py` y `cargar_recepcion.py`.

**La conexión a Recepción** (`lector_recepcion.py`) es de solo lectura, en capas:

- La cadena abre con `ApplicationIntent=ReadOnly`.
- El seguro solo deja pasar un SELECT sobre vistas `aud.*`. Lo demás se niega y se anota en `ctl.escritura_negada`.
- En el servidor, la sesión toma la identidad de `aud_lector` (`EXECUTE AS USER … WITH COOKIE`), que solo tiene SELECT sobre `aud`.
- La conexión nunca confirma.

El cierre no nombra ninguna tabla del servicio; `banco_cargar_recepcion.py` lo revisa en el código.

| Tabla | Llave | Qué tiene |
|---|---|---|
| `ctl.extraccion` (+3 columnas) | — | `segundos`: lo que tardó la lectura. En cada lote de `RECEPCION`: `sic_cierre_ts`, la última lectura buena del SIC del cierre (compras y kardex, la más vieja de las cuatro), y `sic_servicio_ts`, la última revisión de entradas del servicio (`entrada_erp_revisado`). Las reglas de F2 no juzgan lo posterior a la más vieja de las dos |
| `ctl.escritura_negada` | `negada_id` | Cada sentencia que el seguro negó, con el motivo. La R00 la reporta en 24 h |
| `mod.fct_rec_recepcion` | `rec_id` | `aud.recepciones`, sin el chofer |
| `mod.fct_rec_linea` | `linea_id` | `aud.lineas` (dinero en `rd_costo_oc`, `rd_falta`, `rd_averiado`) |
| `mod.fct_rec_linea_oc` | `linea_id`, `orden_oc` | `aud.lineas_oc` |
| `mod.fct_rec_conteo`, `mod.fct_rec_conteo_linea` | `conteo_id` / `conteo_id`, `master_id` | `aud.conteos` y `aud.conteo_lineas` (con `stock_foto`) |
| `mod.fct_rec_diferencia`, `_ajuste`, `_investigacion`, `_correccion` | su id | Las vistas del mismo nombre |
| `mod.fct_rec_turno` | `turno_id` | `aud.turnos` (las horas en texto ISO pasan a hora local) |
| `mod.fct_rec_aviso` | `evento_id`, `aviso_id` | `aud.avisos` sin el texto; `aviso_id` 0 = evento sin aviso |
| `mod.fct_rec_movimiento` | `mov_id` | Solo `factura_repetida` y `llegada_reabierta` |
| `mod.dim_rec_usuario` | `usuario_id` | `aud.usuarios` (completa en cada carga) |
| `mod.fct_rec_agenda` | `fecha`, `almacen`, `proveedor` | `aud.agenda`: lo esperado el próximo día hábil |
| `mod.fct_oc` | `empresa`, `orden_id` | Las OC del SIC: el historial de 54 semanas (una vez por día) y las pendientes de cualquier fecha (cada vuelta): `pendiente`, líneas y unidades por recibir, `primera_entrada` |
| `mod.der_oc_plazo` | `proveedor_clave` | El plazo de cada proveedor con el cálculo de `citas.parametros_desde` (n, P25, mediana, P75, P90, `con_plazo`) y el de vigilancia: el P90 con la muestra mínima (5); si no, `oc.dias_sin_historial` (15) |
| `mod.v_oc_pendiente` (vista) | — | Las pendientes con su edad y su plazo; desde el 10/11 también `unidades_recibidas`, `con_entrada` e `importacion` |

**Cómo se carga la recepción:**

- **Incremental por fecha.** Se relee la ventana de `recepcion.dias_ventana` (45 días). Se suma lo que sigue abierto de cualquier fecha y lo que el cierre tenía por abierto y ya salió de la ventana: se relee por su llave.
- **Idempotente.** Va con MERGE por la llave y con la huella. Una fila sin cambios no se toca y conserva su `extraccion_id`.
- **Lo borrado.** Lo que desaparece del origen se marca con `borrado_en_origen_ts`.
- **Las fechas.** El `datetimeoffset` (−04:00) se convierte por instante a hora local sin zona.

**Parámetros nuevos (`ctl.parametro`):** `recepcion.dias_ventana`, `r00.recepcion_minutos`, `r00.feriados_dias`, `oc.semanas`, `oc.muestra_minima`, `oc.plazo_real_dias`, `oc.dias_sin_historial` y `oc.dias_fuera`.

**La R00** (`salud.py`) suma las fuentes `RECEPCION` y `FERIADOS`; todas avisan y ninguna bloquea:

- `/api/v1/salud` del servicio, con `RECEPCION_API_CLAVE` del `.env`;
- las vistas que no se pudieron leer o están viejas;
- las sentencias negadas;
- los feriados de `almacenes.json` y de `ctl.calendario_operativo` contra los próximos 60 días.

**La OC atrasada (regla del 10/11/2026, `cargar_oc.pendientes_vigiladas`).**

- **Atrasada:** la OC pendiente que no tuvo ninguna entrada en el SIC (ninguna recepción que no esté anulada; `fct_oc.unidades_recibidas`) y cuya edad pasó el plazo de su proveedor.
- **Con saldo pendiente:** la que tuvo una entrega parcial. No es atrasada: va en un solo renglón, «N OC con saldo pendiente», sin lista.
- **Fuera de la vigilancia:**
  - las de más de `oc.dias_fuera` (180) días;
  - las de importación: las de Optimar (`oc.empresas_importacion`) y las del almacén 102 (`oc.sucursales_importacion`), que tampoco entran en el P90;
  - las de un almacén fuera del alcance del cierre (el 204).

**Los feriados (10/11/2026).** `cargar.sincronizar_feriados` pasa los de `turnos/parametros/almacenes.json` a `ctl.calendario_operativo` (`es_feriado` = 1, `es_habil` = 0). Lo que sale de la lista vuelve a su día. Es el primer paso de `--diario`.

## 12. Las reglas de la recepción del servicio (etapa 6, F2 · 10/11/2026)

`sql/04_reglas_recepcion.sql` y `reglas_recepcion.py`. Corren dentro de `reglas.py` con un interruptor: `ctl.parametro recepcion.reglas_activas` (1 = corren). Usan el mismo `registrar`, la misma línea base y el mismo «Desaparecida».

| Regla | Sev. | Se enciende cuando | Se cierra sola cuando |
|---|---|---|---|
| R16 | B | El servicio rechazó una factura repetida (`fct_rec_movimiento`), o el SIC tiene dos entradas no anuladas del mismo proveedor con la misma factura (sin espacios, guiones, puntos ni barras) a `recepcion.factura_repetida_meses` (12) meses o menos una de otra, y una de ellas en la ventana | Es un hecho: se revisa (F3) |
| R17 | B | Una REC con líneas corregidas después de ver lo esperado (`fct_rec_correccion.origen = 'correccion'`), una por REC | Hecho |
| R18 | B (A «modo prueba») | La misma persona contó la línea en el estante y la recontó | Hecho. Mientras `recuento_misma_persona` esté en 1 (`mod.fct_rec_salud`), va en el estado «Modo prueba», con `modo_prueba = 1` y sin línea base; al pasar a 0 queda «Modo prueba cerrado» y la R18 arranca limpia |
| R19 | B | Investigación vencida y abierta | El servicio la cerró |
| R20 | B | Ajuste aprobado (o propuesto sin gerencia) sin referencia un día hábil después (`r20.horas`) | Llegó la referencia, o se rechazó |
| R21 | A | Diferencia persistente sin decidir dos días hábiles después (`r21.horas`) | Se decidió |
| R22 | A | Ajuste con gerencia, propuesto, sin respuesta dos días hábiles después (`r22.horas`) | Se aprobó o se rechazó |
| R23 | A | Confirmó quien contó (por ausencia de los encargados) | Hecho |
| R24 | A | El chofer se negó a firmar (el detalle dice si el testigo confirmó) | Hecho |
| R25 | A | Más de `patio.horas` (2) entre la atención y la salida, o sin salida | Hecho |
| R26 | A | Menores que suman `menor_acumulada_rd` (200) en `menor_acumulada_dias` (30) por master y almacén | Desaparecida cuando la ventana las deja atrás |
| R04 (línea base R04E) | B / A / B | RECs del servicio: ENTRADA DISTINTA DE LO RECIBIDO (la ligada no existe, otro proveedor, otra OC u otras cantidades al master con `recepcion.tolerancia_unidades`); ENTRADA PENDIENTE a las `recepcion.entrada_aviso_horas` (48) y ENTRADA PENDIENTE, VENCIDA a las `recepcion.entrada_vencida_horas` (120). La entrada que el SIC tiene con la REC en su referencia cuenta aunque el servicio no la ligue. R04 deja de juzgar esas tareas del WMS (salvo «registrada antes de llegar») | El servicio ligó la entrada y cuadra |
| R08 (R08N) | A | NEGATIVO AL CONTAR: `stock_foto` negativo | Hecho |
| R12 (R12R) | B | REFERENCIA QUE NO EXISTE: la referencia no es un ajuste (clases 8, 9, 17, 18) de ese master, en ese edificio (101 y 102 juntos) y por esa cantidad (`r12.referencia_margen_pct`, 2 %, o media unidad) | Ya cuadra |

**Fuentes de distinta edad.** R04 y R12 no juzgan lo que el servicio hizo después de la última lectura del SIC del cierre (`ctl.extraccion.sic_cierre_ts` del último lote de `aud.recepciones`). El plazo de la entrada pendiente se cuenta hasta esa lectura.

**El caso.** `documento_erp` = la REC. `conteo_wms` = el id del caso (la diferencia, el ajuste, la investigación, el turno). La huella lleva además ese id (`registrar` acepta `variante`), así que dos casos del mismo master en la misma REC no se mezclan. Las huellas de las reglas de antes no cambian.

Los bancos van por regla: `banco_r16.py` … `banco_r26.py` y `banco_r04_r08_r12.py`, con `apoyo_reglas_recepcion.py`.

### Lo de prueba, la factura a 12 meses y lo retenido (10/11/2026, antes de F3)

- **`es_prueba`** (`sql/05_prueba_y_r16.sql`; la 022 del servicio):
  - Doce `mod.fct_rec_*` llevan `es_prueba` (bit, 0 por omisión): recepcion, linea, linea_oc, conteo, conteo_linea, diferencia, ajuste, investigacion, correccion, turno, aviso y movimiento.
  - `cargar_recepcion` lo lee de las vistas `aud` (`ISNULL(es_prueba, 0)`).
  - **Qué es prueba:** lo anterior a `piloto.inicio` (hoy vacío: todo) y lo que el Admin marca durante el piloto. `mod.fct_rec_salud` trae `piloto.inicio` y `piloto.fin`.
  - **Las reglas no lo juzgan.** `reglas_recepcion.VIVO` exige `es_prueba = 0` (también la R18 y `mod.der_rec_entrada`). R04 no juzga la tarea del WMS de una REC de prueba (`reglas.r04`, ni «registrada antes de llegar»).
  - **Si se marca después:** lo abierto de una REC, turno, conteo, diferencia, ajuste o investigación que pasa a prueba queda «Justificada» (`justificar_pruebas`, evento `justifica`). Pasa antes que lo resuelto y que «Desaparecida».
  - **En la factura repetida del servicio** cuenta solo el turno que lo intentó: la REC que ya tenía la factura puede ser de prueba y el intento sigue siendo caso.
  - El banco es `banco_prueba_recepcion.py`.
- **`recepcion.factura_repetida_meses`** (12): R16 del SIC junta la misma factura del mismo proveedor solo si las entradas caen a 12 meses o menos una de otra (`repetidas_en_meses`, meses de calendario; el 31 cae en el último día del mes). La «001» de Optimar de 2021 y la de 2026 no son caso.
- **`entrega.retenidos`** (lista `tipo:clave`): lo que la vuelta de las 18:10 no manda aunque no haya salido. Las opciones que fuerzan el envío (`--mes`, `--direccion`, `--operativo-semana`) no lo miran.
  - El 10/11 quedó en `pdf_ops:2026-W45,pdf_dir:2026-W45,pdf_mes:2026-10`.
  - Los atrasados del 09/10 al 06/11 están guardados en `data/cierre/atrasados_2026-11-10` y no se mandan. El gerencial de octubre se manda a mano, con una nota.

## 13. El bot de auditoría (etapa 6, F3 · 10/11/2026)

`sql/06_bot_auditoria.sql`, `bot_auditoria.py` (el motor), `mensajes_auditoria.py` (los textos), `destinatarios.py` (quién recibe) y `n8n/avisos_auditoria.json` (la entrega). El ciclo lo corre después del mensaje, en cada vuelta.

| Rol | Qué recibe | Se cierra (se edita) cuando |
|---|---|---|
| Admin / auditor | Bandera alta: los hallazgos B, sin heredar ni modo prueba, de R16–R20, R04 (entrada distinta, vencida) y R12 (referencia que no existe). [Ver la recepción] (enlace de un solo uso del servicio) y [Revisado] en los hechos (R16, R17, R18) | Se cierra, se justifica (también por [Revisado]) o desaparece |
| Admin / auditor | Diferencias por decidir, una por REC | No quedan persistentes |
| Admin / auditor | Investigación, al abrirse; y el día hábil anterior al vencimiento | Se cierra |
| Gerencial | Aprobar ajuste (con gerencia, propuesto) y su recordatorio a la mañana siguiente (después de `auditoria.recordar_hora`) | Se aprueba, se rechaza o se registra |
| Compras (por almacén; el 101 y el 102 un edificio) | Entrada pendiente en el SIC (`mod.der_rec_entrada`: pendiente o vencida). Cada día hábil, el de ayer se borra y sale uno nuevo | Se liga («ligada · DPE 12345») o el SIC la tiene por la referencia |

- **`aud.mensaje`:** un renglón por mensaje y persona, con el ID que devuelve n8n (para editar y borrar), el estado (`enviado`, `fallido`, `resuelto`, `revisado`, `borrado`) y lo que dijo al cerrarse. Un `fallido` se reintenta en la vuelta siguiente; uno `enviado` no se repite. Si el hallazgo se reabre, sale uno nuevo.
- **`aud.revisado`:** cada toque de [Revisado] que la PC recoge del buzón del flujo: el hecho abierto queda «Justificada» (`cerrado_por = auditor`, evento `revisa`, la resolución dice quién); lo que no es un hecho, ya estaba cerrado o no existe se anota y no se toca.
- **Parámetros:**
  - `auditoria.bot_activo` (0 al nacer: el motor dice lo que haría y no manda ni escribe);
  - `auditoria.marcha_blanca_hasta` (AAAA-MM-DD; vacío = sigue: todo va solo al Admin con «(para Compras: …)»);
  - `auditoria.recordar_hora` (08:00);
  - `wms.url_diferencias` (vacío = sin [Abrir en el WMS]).
- **`.env` de la raíz:** `N8N_AUDITORIA_WEBHOOK` y `N8N_AUDITORIA_TOKEN` (el flujo), `RECEPCION_API_CLAVE` (el enlace del expediente).
- **Bancos:** `banco_mensajes_auditoria`, `banco_bot_auditoria` y `banco_flujo_auditoria` (que corre `n8n/probar_flujo_auditoria.js`).

## 14. El respaldo de AuditoriaCierre y el entorno del cierre (10/11/2026)

- **`respaldo_cierre.py`:**
  - `BACKUP DATABASE AuditoriaCierre … WITH COPY_ONLY, INIT, CHECKSUM` y `RESTORE VERIFYONLY … WITH CHECKSUM`;
  - en `C:\ProgramData\Recepcion\respaldos` (la carpeta de Recepción; `CIERRE_RESPALDO_DIR` la cambia), como `AuditoriaCierre_aaaammdd_HHMMSS.bak`;
  - conserva 7 y, en la copia afuera, 30: la misma carpeta que Recepción (`TURNOS_RESPALDO_COPIA_DIR` de `turnos/.env`, o `CIERRE_RESPALDO_COPIA_DIR`);
  - solo cuenta y rota los archivos con fecha (`AuditoriaCierre_para_pruebas.bak` es de paso, de `corrida_en_seco.py`);
  - si el último bueno tiene menos de 23 horas, no hace nada (salvo `--forzar`).
  - Con `TURNOS_RESPALDO_COPIA_EN_SESION=1` la copia la hace la tarea de la sesión (`turnos/copia_respaldo.py`, que también copia los `AuditoriaCierre_*.bak` fechados y lo anota en `turnos.meta` como `respaldo_copia_auditoriacierre_*`).
  - `--restaurar-en-pruebas` restaura el último en `AuditoriaCierre_pruebas` y compara tablas.
  - **La copia afuera va comprimida (11/11/2026):** `AuditoriaCierre_aaaammdd_HHMMSS.bak.zip`, un zip de la biblioteca estándar con el `.bak` adentro. Se comprime en una carpeta de paso, se comprueba (el zip se lee entero y lo de adentro pesa lo mismo que el original) y entonces se copia; si afuera estaba el mismo `.bak` sin comprimir, la comprimida lo reemplaza. La rotación de 30 cuenta las comprimidas y las sueltas de antes.
  - `--restaurar-copia` toma la última copia comprimida de afuera, la descomprime en `respaldos\restaurar`, la restaura en `AuditoriaCierre_pruebas`, compara tablas y borra lo descomprimido.
- **`ctl.respaldo`** (`sql/07`): un renglón por respaldo, con su archivo, tamaño, segundos, si quedó bueno y verificado, cuántos borró y la copia.
- **La tarea:** «Cierre semanal - respaldo» todos los días a las 18:45 y, si la PC estaba apagada, al encender (`programar_tareas.ps1`).
- **Tamaño medido:** 760 MB y unos 4 segundos. 7 aquí son unos 5.3 GB. En Google Drive, desde el 11/11, cada copia pesa 90 MB (el zip tarda 7 segundos): 30 son unos 2.7 GB en vez de 23.
- **El entorno:** el cierre corre con `cierre_semanal/.venv`, armado solo con `cierre_semanal/requirements.txt` (pandas, numpy, openpyxl, pyodbc y python-dotenv, con sus dependencias en las versiones del Python global de antes). Lo usan `programar_tareas.ps1` (`pythonw.exe`), `ciclo.py` (el mismo intérprete que lo corre) y `regresion.sh` (`CIERRE_PY` lo cambia).
- **python-dotenv:** hasta el 10/11 `base.py` y `src/sic.py` la cargaban dentro de un `try` y, sin ella, el cierre corría sin las claves del `.env`. Desde el 11/11 es obligatoria: sin ella ningún programa arranca (ver «Ninguna configuración que falte pasa en silencio», al final).

## 15. El cierre diario y la página de recepción (etapa 6, F4 · 10/11/2026)

`recepcion_cierre.py` (los números; solo lee), los informes de `mensajes_auditoria.py` y de `bot_auditoria.informes()`, `recepcion_pdf.py` (la página) y `sql/08_cierre_diario.sql` (solo parámetros: F4 no crea tablas). Un mismo cálculo para el mensaje y para el PDF.

**Los números** (nada de lo marcado como prueba cuenta: `reglas_recepcion.VIVO`):

| Función | Qué da | De dónde |
|---|---|---|
| `cerro(desde, hasta)` | Recepciones por almacén (por `recibida_en`); las entregas por proveedor: incompletas con lo que faltó (`rd_falta`, al costo de la OC), con sobrante, averías (`rd_averiado`) y líneas devueltas; diferencias confirmadas (las `Menor` van aparte); el patio: mediana y máximo entre `atencion_inicio` y `salida`, y cuántos sin salida | `mod.fct_rec_recepcion`, `_linea`, `_diferencia`, `_turno` |
| `decisiones(ahora)` | Lo que hoy espera a gerencia: ajustes con gerencia en `propuesto`; proveedores con `gerencia.incompletas_repetidas` (3) entregas incompletas en `gerencia.incompletas_dias` (30); investigaciones vencidas | `mod.fct_rec_ajuste`, `_recepcion`, `_investigacion` |
| `viene(hasta, hoy)` | Los camiones del día hábil siguiente (`aud.agenda`) y las OC atrasadas por proveedor: `cargar_oc.pendientes_vigiladas`, la regla de la decisión 7; las de entrega parcial, en un renglón | `mod.fct_rec_agenda`, `mod.fct_oc`, `mod.der_oc_plazo` |
| `control(desde, hasta)` | Las banderas de recepción que nacieron en el periodo, por tipo (R16–R26 y los tipos de recepción de R04, R08 y R12), sin lo heredado ni lo justificado por ser de prueba; lo de «modo prueba», aparte; lo que sigue abierto de antes; y lo que no es hallazgo (las «Baja» del plan): conteos previos descartados y avisos sin respuesta o fallidos | `aud.hallazgo`, `mod.fct_rec_conteo`, `_aviso` |
| `semana_control(desde, hasta, ahora)` | Cuadre a la primera (líneas del conteo del estante que cuadraron sin recuento), recuentos por cada 100 líneas, diferencias por motivo, tiempos de respuesta (mediana y el de 9 de cada 10) y entradas tardías (más de `recepcion.entrada_aviso_horas` hábiles) | `mod.fct_rec_conteo_linea`, `_diferencia`, `_aviso`, `_recepcion` |

**Los informes del bot.** No suenan, no llevan botones y no se editan después (`bot_auditoria.INFORMES`). En `aud.mensaje` quedan con su `tipo` y la `clave` del periodo; uno `enviado` no se repite.

| Informe (`tipo`) | A quién | Cuándo | `clave` |
|---|---|---|---|
| `cierre_control` | Admin / auditor | En la vuelta del cierre (`ciclo.py --dia`, las 18:10 de un día hábil): las banderas del día por tipo, cada una con el enlace a su expediente | `cierre_control:AAAA-MM-DD` |
| `cierre_recepcion` | Gerencial | En la misma vuelta: cómo cerró el día, decisiones para usted y lo que viene | `cierre_recepcion:AAAA-MM-DD` |
| `semana_admin`, `semana_gerencial` | Admin / auditor y Gerencial | El lunes, en la primera vuelta después de `auditoria.recordar_hora`: la semana anterior. Si el lunes no salió, hasta `auditoria.informe_semana_dias` (4) días después | `semana_…:AAAA-Wnn` |
| `mes_gerencial` | Gerencial | El primer día hábil del mes: el mes anterior contra el de antes. Hasta el día `auditoria.informe_mes_dias` (7) | `mes_gerencial:AAAA-MM` |

- «El día» va desde el día siguiente al último hábil hasta hoy: el lunes cubre el fin de semana. En día no hábil no sale ningún informe.
- En marcha blanca van al Admin con «(para Gerencia: …)», como todo lo demás.
- Apagado (`auditoria.bot_activo = 0`): `python bot_auditoria.py --seco --dia --ver` muestra el texto de los informes de hoy, sin mandar nada y sin pedir enlaces al servicio.

**La página «Recepción» de los PDF gerenciales** (`recepcion_pdf.py`). Una hoja al final del gerencial del día (página 2), de la semana y del mes (página 3), con las mismas tres partes; en la semana y el mes, cada cifra con su cambio contra el periodo anterior. Los operativos no la llevan.

- **`recepcion.pagina_pdf`** (0 al nacer): con 1, `entrega.py` la agrega. Si la página no se puede armar, el gerencial sale sin ella y lo dice.
- **Para revisarla sin mandar nada:** `python entrega.py --mostrar --con-recepcion` (los gerenciales completos) o `python recepcion_pdf.py [--semana | --mes]` (la página sola, en `data/cierre/recepcion_*.pdf`).
- **Banco:** `banco_cierre_diario.py` (con `--ejemplos` escribe `planificacion/etapa-06/cierre-diario-ejemplo.md` y la captura de la página con su día sintético).

## 16. La salud: el latido, la vuelta corta y el cierre vigilado (etapa 6, F5 · 10/11/2026)

F5 no crea tablas ni parámetros en la base. Lo que deja son archivos en `logs/` (que no se versiona) y el flujo de n8n.

**La vuelta corta** (`ciclo.py --corta`, cada 10 minutos; plan, sección 3):

| Paso | Qué corre | Qué hace |
|---|---|---|
| carga | `cargar.py --corta` | El kardex incremental, las compras del ERP y la recepción del servicio, en ese orden. Nada más |
| salud | `salud.py` | La R00. Si bloquea, no se juzga |
| reglas | `reglas.py --recepcion` | R16 a R26 y lo de R04, R08 y R12 que juzga las RECs del servicio. Las reglas enteras, y su «Desaparecida», siguen en la vuelta completa |
| bot | `bot_auditoria.py` | Los mensajes por caso |

- Sin pulso y sin PDF. Medida el 10/11: 21 segundos (17 de carga).
- **Una vuelta a la vez** (`logs/ciclo.lock`, que ahora dice además qué vuelta es): la corta nunca espera; la completa espera hasta 3 minutos a una corta que esté corriendo.

**`logs/vueltas.json`** (lo escribe `ciclo.py` al terminar cada vuelta; de un golpe):

| Campo | Qué es |
|---|---|
| `completa`, `corta` | La última vuelta de cada clase |
| `.tipo` | `pulso`, `dia` o `corta` |
| `.inicio`, `.fin` | Hora de esta PC |
| `.codigo` | Con qué terminó la vuelta (0 = bien) |
| `.pasos` | El código de cada paso: `carga`, `salud`, `reglas`, `mensaje`, `bot`, `pdf` |

**El latido** (`vigilante_salud.py`, cada 5 minutos): lo que viaja a n8n, y nada más.

| Campo | Qué es |
|---|---|
| `ok`, `alertas[]` | De `/api/v1/salud` del servicio. Cada alerta, limpia (`juez_salud.limpiar`): sin lo que sigue a «: », sin direcciones y sin claves. Si el servicio no responde: `ok` en falso y «El servicio de recepción no responde» |
| `hora` | La de esta PC, con su zona |
| `cierre.completa`, `cierre.corta` | Cuándo terminó la última vuelta de cada clase. Una completa que terminó después cuenta también como la última corta. `corta` va vacía si nunca corrió |
| `cierre.completa_codigo` | El código de la última vuelta completa |
| `destinos[]` | Los chats del Admin y de la lista de fallas de `destinatarios.json` |
| `habil`, `proximo_habil` | De lunes a viernes sin los feriados de `almacenes.json` |

- El token de n8n va en la cabecera `X-Cierre-Token`. `.env` de la raíz: `N8N_SALUD_WEBHOOK` y `N8N_SALUD_TOKEN`.
- Deja un renglón por latido en `logs/latido_AAAA-MM-DD.log`.

**El juicio** (`n8n/salud_juzgar.js` en el flujo; `juez_salud.py` aquí, para el modo local). Lo que recuerda (en los datos del flujo, o en `logs/juez_salud.json`):

| Campo | Qué es |
|---|---|
| `ultimo`, `racha_desde` | El último latido y desde cuándo llegan sin cortes de más de 15 minutos |
| `destinos`, `dia_ultimo`, `habil_hoy`, `proximo_habil`, `cierre` | Lo último que dijo la PC |
| `alertas{clave}` | Cada alerta vista: `vistos`, `ausentes`, `desde`, `abierta`, `titulo`, `detalle` y `mensajes` (el chat y el ID de cada mensaje, para editarlo) |

- Las claves: `svc:<texto sin números ni plurales>` (del servicio), `silencio`, `cierre` (parado) y `cierre.error`.
- Los parámetros (los mismos en el nodo «Parámetros» y en `juez_salud.POR_OMISION`): `modo` (`empujado` o `directo`), `horario` (L–V, 09:00–17:00 mientras el servicio esté en la laptop; en el servidor, 07:00–19:00), `silencio_min` (15), `confirmar` (2), `resolver` (2), `cierre.completa` (07:30–18:10, 45 min), `cierre.corta` (07:05–18:55, 20 min), `cierre.avisar_error`.

**Las tareas** (`programar_tareas.ps1`): «Cierre semanal - vuelta corta» (L–V, cada 10 minutos de 07:05 a 18:55) y «Cierre semanal - latido» (sin sesión iniciada, al iniciar el sistema y cada 5 minutos, siempre).

**Banco:** `banco_vigilante_salud.py`, que corre también `n8n/probar_salud.js`.

### La vuelta que empezó otro día y los reportes del día a su hora (11/11/2026)

- **`logs/vueltas.json`, `abandonada`:** la última vuelta que se abandonó porque empezó otro día (la PC se durmió a media vuelta y revivió al día siguiente). Trae `tipo`, `inicio`, `fin` y `pasos.antes_de` (el paso que ya no corrió). No toca `completa` ni `corta`: no es una vuelta hecha.
- **`entrega.dia_desde`** (`sql/09_reportes_del_dia.sql`; 18:00): la hora del cierre.
  - `entrega.py`: el operativo y el gerencial del día no salen antes, y cada uno sale una sola vez por día (`aud.pulso`: `pdf_op` y `pdf_dia` con `enviado = 1` y `ts` de hoy). `--forzar-dia` salta las dos cosas; `--mostrar` no manda y no las mira.
  - `ciclo.py --dia`: si arranca antes, corre como una vuelta normal (`tipo` = `pulso` en el registro y en el candado). `--forzar` la deja ser la del cierre y le pasa `--forzar-dia` a `entrega.py`.
- Los reportes de la semana y del mes no cambian: ya salían una sola vez (`ya_salio`, por semana o por mes).

### El tope de la carga y la regresión «en vivo» (11/11/2026)

- **`ciclo.carga_tope_min`** (`sql/10_tope_de_la_carga.sql`; 20): los minutos que puede tardar la carga de la vuelta completa. Hoy tarda minuto y medio. La de la vuelta corta tiene 5 minutos, fijos. Si falta el parámetro o la base, valen 20; menos de 2 no se acepta.
- **Cómo se mide:** con la hora de verdad, mirada cada 5 segundos, no con el reloj del proceso. Una PC dormida ocho horas despierta con el tope ya pasado: la carga se detiene ahí, en vez de «terminar por tiempo» 37,945 segundos después como el 10/11.
- **Qué pasa si se pasa:** la carga se mata, la vuelta **termina con error** (código 124) y lo dice en `logs/ciclo.log`: «La carga pasó su tope de tiempo y se detuvo: la vuelta que empezó a las 09:30 termina aquí, con error (código 124). No juzga ni manda nada; la próxima vuelta lo hace todo de nuevo». Antes seguía con la R00, que no siempre bloqueaba.
- **Queda anotada** en `logs/vueltas.json` como la última vuelta de su clase, con `codigo` 124 y `pasos.carga` 124. El latido lo lleva (`completa_codigo`) y el flujo de salud avisa «el cierre terminó con error»; se resuelve solo cuando la siguiente vuelta termina bien.
- **Los otros pasos** (salud, reglas, mensaje, bot, PDF) usan el mismo reloj de verdad con sus topes de siempre; pasarse sigue sin detener la vuelta, como antes.
- **La regresión, en dos:** `regresion.sh` (la obligatoria, la que tiene que estar en verde para etiquetar) ya no corre `banco_foto` ni `banco_devoluciones`. Los dos comparan contra el ERP del momento y van a `regresion.sh --en-vivo` (o `regresion_en_vivo.sh`): informativa, termina en 0 y deja su registro en `logs/regresion_en_vivo.log`.

### Ninguna configuración que falte pasa en silencio (11/11/2026)

- **`configuracion.py`** (nuevo, sin dependencias): `cargar_env()` lee el `.env` de la raíz y **termina el programa con el código 78** si falta python-dotenv o el archivo; `exigir(*grupos)` hace lo mismo con las variables de cada grupo; `faltantes(*grupos)` las devuelve sin terminar (la R00). Lo que dice empieza por «FALTA CONFIGURACIÓN», nombra cada variable y para qué sirve, y nunca lleva un valor.
- **Los grupos:** `erp` (`SQL_SERVER`, `SQL_USER`, `SQL_PASSWORD`), `avisos` (`N8N_CIERRE_WEBHOOK`, `N8N_CIERRE_TOKEN`), `recepcion` (`RECEPCION_API_CLAVE`), `auditoria` (`N8N_AUDITORIA_WEBHOOK`, `N8N_AUDITORIA_TOKEN`; solo con `auditoria.bot_activo` = 1) y `salud` (`N8N_SALUD_WEBHOOK`, `N8N_SALUD_TOKEN`; el latido).
- **Quién exige qué:** `base.py`, al importarse, la librería y el archivo. `ciclo.py`: `erp`, `recepcion`, `avisos` (no la corta ni con `--mostrar`) y `auditoria` con el bot prendido. `cargar.py`: `erp`. `pulso.py`, `entrega.py` y `notificar.py`: `avisos` (no con `--mostrar`). `bot_auditoria.py`, prendido: `auditoria` y `recepcion`. `vigilante_salud.py`: `recepcion` y `salud` (con `--sin-n8n`, `auditoria`).
- **La vuelta que no arranca** queda en `logs/ciclo_<día>.log` y en `logs/vueltas.json` (`codigo` 78, `pasos.configuracion` 78). El latido que no arranca deja su renglón en `logs/latido_<día>.log`.
- **R00, fuente `CONFIGURACION`** (`ctl.salud`; `avisa` u `ok`): las variables de `erp`, `avisos` y `recepcion`; con el bot prendido, las de `auditoria` y los errores de `destinatarios.json`; y el último renglón del latido de hoy, si dice «FALTA CONFIGURACIÓN».
- **Del lado del servicio** es `turnos/config.py` (`faltantes`, `exigir`, el mismo código 78): lo usan `correr.py`, `puente.py`, `respaldo.py` y `copia_respaldo.py`.
- **Banco:** `banco_configuracion.py` (y `turnos/banco_configuracion.py`).

### Un bot, un disparador: los botones de auditoría llevan `aud:` (11/11/2026)

- El bot de auditoría es el mismo «Cierre Diario DPE». `n8n/avisos_auditoria.json` ya no es un flujo aparte: son 11 nodos **sin disparador de Telegram** que se pegan dentro del flujo del cierre.
- **`callback_data`:** la PC sigue mandando `{accion, datos}`; el flujo le pone el prefijo: `aud:revisado:<hallazgo_id>`. Los botones del paquete del cierre no empiezan por `aud:`.
- **«Solo lo del cierre»** (`n8n/auditoria_filtro.js`): entre el disparador y la rama del paquete; deja pasar todo tal cual menos los toques `aud:`.
- **El buzón** usa la llave `aud_buzon` de los datos del flujo, para no tocar lo que el flujo del cierre guarda ahí.
- El código de los nodos vive en `n8n/auditoria_validar.js`, `auditoria_toque.js` y `auditoria_filtro.js`; `n8n/armar_auditoria.js` arma el JSON y `n8n/probar_flujo_auditoria.js` lo prueba con los dos tipos de botón (`banco_flujo_auditoria.py` en la regresión).

## 17. La transición aviso por aviso, la semana simulada y el catálogo (etapa 6, F6 · 11/11/2026)

- **`transicion.py`:** qué releva a cada uno de los once avisos «de auditoría» del servicio (`AVISOS`: el tipo de mensaje del bot, o la regla cuya bandera lo releva) y la regla de la transición.
  - `leer()` lee `turnos/parametros/avisos.json` (`RECEPCION_PARAMETROS_DIR`): `transicion_auditoria`, `auditoria_cubre` y el `cubre_con` de cada evento. No hay copia en el cierre.
  - `servicio_manda(aviso, cfg)`: el servicio lo manda mientras la transición esté en `true` y el aviso no esté cubierto (está en la lista y, si lleva `cubre_con`, ese otro también). Es la misma regla que `turnos/eventos.sale_por_el_servicio`.
  - `retenido(candidato, cfg)`: el aviso por el que un mensaje del bot no sale todavía. `reglas_retenidas(cfg)`: las reglas que quedan fuera del cierre de control.
- **`bot_auditoria.correr`:** lo retenido ni sale ni se cierra; lo devuelve en `retenidos` y lo imprime («transición: el bot de recepción todavía manda 11 de 11…»).
- **`recepcion_cierre.control(…, fuera)`:** las reglas retenidas no van en la lista ni en las cuentas; `transicion` dice cuántos casos quedaron fuera por regla, y `mensajes_auditoria.cierre_control` lo pone al pie.
- **En el servicio:** `eventos.cubierto` y `eventos.sale_por_el_servicio` (funciones puras; `emitir` las usa), `cubre_con` en `avisos.json` (los tres avisos que salen como línea del cierre diario) y `Parametros.transicion_incompleta()` (lo dice al arrancar y en la cola del WMS).
- **Bancos:**
  - `banco_transicion.py` (cierre): la lista única, la misma regla con las 2,048 listas posibles (45,056 comparaciones contra el código del servicio) y el mismo día simulado con cinco configuraciones.
  - `turnos/banco_transicion.py` (servicio): los once avisos emitidos de verdad con las mismas cinco configuraciones.
  - `banco_semana_auditoria.py`: una semana simulada con el bot de verdad. Escribe `planificacion/etapa-06/semana-simulada.md` y `catalogo-auditoria.md`; lo que escribe sale solo del banco (sin la agenda ni las OC de verdad, y con los códigos de hallazgo renumerados), así que dos corridas dan los mismos archivos.

## 18. El Centro de mando del WMS: lo que el cierre publica (M1 «Ver» · 25/11/2026)

El plan está en `planificacion/centro-de-mando/plan.md`; de dónde sale cada cifra, en `datos_por_vista.md`; el cotejo de las portadas contra la base, en `cotejo_m1.md`.

- **`mando.py`** (nuevo; solo hace `SELECT`): en cada revisión de la vuelta completa arma **un archivo**, `centro_mando.json`, y lo deja en la carpeta de Drive que lee el WMS. El cierre **no escribe en las hojas del WMS**: solo deja el archivo. El WMS lo carga con su propio disparador (`Controller_Mando.js`).
  - `python mando.py`: arma y escribe, solo si `mando.publicar` = 1. `--mostrar`: dice lo que escribiría y no escribe. `--salida X`: escribe en la carpeta X aunque esté apagado (los bancos y la primera prueba).
  - **Completo o nada:** escribe uno temporal en la misma carpeta, lo vuelve a leer y lo cambia de un golpe (`os.replace`). Si algo falla, borra el temporal, el archivo anterior queda como estaba y el programa termina con 1 («MANDO NO PUBLICÓ: …»).
  - **La carpeta** va en `MANDO_SALIDA` (`.env`; grupo `mando` de `configuracion.py`). Admite varias separadas por `;`. Tiene que existir: el cierre no la crea. Con `mando.publicar` = 1 y sin la variable, la vuelta no arranca (código 78, como toda configuración que falta).
  - **Quién la ve (comprobado en Drive el 25/11/2026):** hoy es la subcarpeta `centro_mando` de la carpeta de instantáneas del clon. Tiene dos cuentas y nada más: la de esta laptop, que la escribe (dueña), y la que ejecuta el clon, que la lee. No está compartida por enlace. Para el original hará falta otra, dentro de `produccion`.
  - **En Drive el archivo es siempre el mismo:** Drive para escritorio sube cada reemplazo como una versión nueva del mismo archivo (no borra y crea), y llega a la nube unos 10 segundos después de escrito.
- **En la vuelta (`ciclo.py`):** el paso `mando` va después de `reglas` y antes de `mensaje`. No corre en la vuelta corta. Si R00 salta las reglas, publica igual (lo que haya en la base).
  - Si falla, los demás pasos corren y la vuelta termina con su código: `pasos.mando` en `logs/vueltas.json`, y el latido lo lleva en `completa_codigo` («el cierre terminó con error»). El latido no ganó campos. **Ojo (comprobado el 25/11/2026):** la tarea programada del latido no está instalada en esta PC (solo existen «pulso» y «reporte del día»; la etapa 6 quedó apagada), así que hoy ese código queda anotado en `logs/vueltas.json` y en el registro de la vuelta, pero no le llega a nadie.
- **Parámetros (`ctl.parametro`; los siembra `sql/11_mando.sql`):**

| Clave | Valor | Qué decide |
|---|---|---|
| `mando.publicar` | 1 desde el 25/11/2026 (nace en 0) | Si la vuelta completa publica el archivo |
| `mando.fecha_arranque` | vacía | Vacía: el rezago es lo que tiene más de `mando.rezago_dias` días hábiles. Con una fecha (`2026-12-01`): el rezago es lo detectado antes de ese día. La pone la dirección |
| `mando.plazo_dias` | 7 | Días hábiles para resolver un caso. Vencido: más |
| `mando.rezago_dias` | 10 | Días hábiles desde los que un caso es rezago, mientras no haya fecha de arranque |
| `mando.firma_topes` | 5000,25000 | Los topes de firma, en RD$. El WMS no se los manda a los niveles 1 a 3 |
| `mando.movimiento_dias` | 10 | Cuántos días hábiles lleva «cómo se mueven los casos» |

- **El archivo (formato 2 desde el 25/11/2026 por la tarde; el 1 contaba el rezago dentro de `criticos_vencidos`):**
  - **Cabecera:** `formato` (el WMS no carga otro), `generado`, `revision` (`ejecucion`, `hora`, `hora_ms`, `cada_min`: la hora es el inicio de la última ejecución de reglas que terminó bien, contra la que están medidas las edades), `fecha_arranque`, `plazo_dias`, `rezago_dias`, `edificios` (`101` = «101 y 102» juntos, `202`, `203` y, si hace falta, `sin`) y `areas`.
  - **`casos`:** un renglón por caso abierto de `aud.vw_caso`. `id`, `regla`, `tipo`, `que` (el texto operativo: sale de `QUE_PASO`, por regla y tipo), `edificio`, `almacen`, `area` (una de las seis del cierre; con «Saldos», siete desde el 02/12/2026: sección 21), `ref` (el documento o el conteo), `producto` (el del renglón de más dinero) y `productos`, `dif` (cantidad), `detectado`, `horas` (hábiles), `plazo`, `vence_en` (días hábiles; 0 = hoy), `vencido`, `rezago`, `critico` (severidad B), `naturaleza` (`perdida`, `por_cerrar` —lo que `vw_caso` llama «vigilar»— u `otro`), `monto`, `en_espera_de` (el nombre de la excepción de política), `nivel_actual` (3 en M1: el del dueño) y `con_responsable`. Desde el 02/12/2026 llevan además `dueno` y `seguimiento` (sección 21).
  - **`kpi_edificio`:** por edificio y `todos`: `abiertos`, `criticos`, `vencidos`, `criticos_vencidos` (lo crítico del día a día que pasó su plazo: **no cuenta el rezago**; meta 0), `rezago`, `rezago_criticos`, `tanda_total` y `tanda_cerrados` (la tanda del rezago: los casos detectados antes de `mando.fecha_arranque` que seguían abiertos ese día; `tanda_total` = el rezago abierto más los ya cerrados; los dos valen 0 mientras no haya fecha de arranque), `del_dia`, `perdida_casos`, `perdida_rd`, `por_cerrar_casos`, `por_cerrar_rd`, `con_responsable`, `en_espera_casos` y `en_espera_rd`.
  - **`movimiento`:** los últimos días hábiles completos antes de la revisión: por día y edificio, cuántos casos nacen (`nacen`, `nacen_criticos`) y cuántos se cierran (`cierran`); y de los que nacieron en la ventana, cuántos siguen abiertos (`siguen`).
  - **`repartir`:** el cuadro área × edificio: `casos`, `criticos`, `rezago`, `del_dia`, `vencidos` y `dias_mas_viejo`.
  - **`montos`:** los `topes` y los casos por tramo de monto, por edificio y en total (y lo mismo solo con la pérdida).
  - **`linea_base`:** `mando_linea_base.json` tal cual: los indicadores de conteo, **fijos al 23/11/2026** con su fuente, hasta M4.
- **Las reglas del archivo:**
  - Los plazos van en días **hábiles** y corren desde que se detecta el caso. Un día hábil cuenta 24 horas, como `aud.hallazgo.horas_habiles`.
  - Lo que espera una decisión de política (`aislado_por`) no cuenta como vencido ni como rezago, y va aparte en los indicadores.
  - Los montos viajan en el archivo. Quien los quita para los niveles 1 a 3 es el servidor del WMS.
  - **No lleva personas ni terceros:** ni el responsable (solo se cuenta si lo hay), ni proveedores, ni clientes.
- **Del lado del WMS:** el cargador guarda el archivo en dos hojas, `WMS_Alertas` (un renglón por caso) y `WMS_KPI_Diario` (la foto de los indicadores; los de cada edificio quedan de historia). **Esas dos hojas no vuelven al cierre:** están fuera del exportador del WMS (`EXPORT_HOJAS_FUERA`) y en `IGNORAR` de `extraer_wms.py`. **En el clon desde el 25/11/2026** (implementación V40, versión 125). El cargador corre con un disparador propio cada 5 minutos: en el clon se instala desde la portada del Admin; en el original se crea en el editor (Activadores, función `mandoCargarPublicacion`), porque ese proyecto declara sus permisos a mano y no trae el de crear disparadores desde el código.
  - **`WMS_Usuarios` gana la columna «Nivel»**, al final. `extraer_wms.py` la declara en `AL_FINAL` (las columnas que van después de las ocho obligatorias). Una instantánea con o sin ella se acepta.
- **Bancos y cotejo:**
  - `banco_mando.py`: las piezas puras, un caso vencido / en espera / de rezago con y sin fecha de arranque, el plazo que salta sábados y domingos, el archivo completo o nada, `kpi_edificio` contra la cuenta directa sobre `aud.vw_caso`, y el paso dentro de la vuelta.
  - `cotejo_mando.py` (no es un banco; solo lee): las cifras que enseña cada portada del WMS contra la base, el archivo y la línea base de la misma revisión. Las cifras de las portadas salen de `pruebas_wms/manual/mando_local.js --cifras`.

## 19. Con qué costo se valora un faltante (25/11/2026)

Decisión de la dirección: **el monto de un faltante es lo que costará su ajuste en el ERP.** Se revalora lo abierto; lo cerrado queda igual. El 25/11 quedó escrito, probado y apagado (`valor.costo_fuente` = `kardex`). **La dirección lo mandó prender el 26/11/2026**, con el valor del inventario al mismo costo: la hora exacta es el `vigente_desde` de la fila `maestro` de `valor.costo_fuente`.

- **Lo que pasaba:** `costo_de` tomaba el costo del último movimiento del kárdex, de cualquier clase. Si lo último era una compra, el monto saltaba al precio de esa compra. El 25/11 la pérdida abierta del 202 subió RD$ 212 mil con los mismos 71 casos: dos entradas de compra a la empresa hermana.
- **Lo que se midió antes de cambiar:**
  - El ERP le pone a cada movimiento, también a un ajuste, el `CostoUltimo` del maestro de artículos (`TinvArticulos`): de los 258 artículos con movimiento en diez días, los 258 lo llevan.
  - Contra 845 renglones de ajuste de 400 días, el método de antes acierta en el 98.0 %. «El último costo que no sea de una compra» (la primera propuesta) acierta en el 94.2 %: no se usó.
  - Los maestros de DPE y de Optimar traen el mismo costo (1,678 artículos, ninguno distinto). Se lee el de DPE, como el catálogo.
- **`mod.costo_articulo`** (nueva; `sql/12_costo_maestro.sql`). La llena `cargar.cargar_costos` en cada vuelta completa (paso «costo del maestro», después del catálogo), esté prendido o no.

| Columna | Qué es |
|---|---|
| `articulo_id` | El artículo. Llave. Uno sin costo en el maestro (cero o vacío) no tiene fila |
| `rd_costo` | El `CostoUltimo` de la última lectura |
| `leido_ts` | Cuándo se leyó |
| `desde_ts` | Desde cuándo el cierre ve ese costo |
| `rd_costo_antes` | El costo anterior: con qué explicar un salto en el monto de lo abierto |

  - Si el ERP contesta menos de la mitad de los costos que había, no se toca nada y el paso falla («PASOS QUE FALLARON»): un maestro leído a medias no borra los costos.
- **`valor.costo_fuente`** (`ctl.parametro`): `kardex` (como hasta el 25/11) o `maestro`. Cualquier otro valor es `kardex`. La hora de la fila `maestro` (`vigente_desde`) es la hora del cambio.
- **`reglas.costo_de`**: con `maestro`, el costo de `mod.costo_articulo`; si el artículo no tiene, el del kárdex. Con `kardex`, el de siempre. `reglas.costo_kardex` y `reglas.costo_maestro` dan cada uno por separado.
- **Lo abierto se revalora, lo cerrado no:**
  - `aud.hallazgo`: `registrar` refresca `rd_impacto` y `costo_unitario` solo de lo que la regla vuelve a ver. Lo cerrado guarda el monto con que se cerró.
  - `dinero.faltantes` (los gerenciales): un asunto abierto va a `costo_de`; uno cerrado, a `costo_kardex`, como antes.
- **El aviso** (`dinero.cambio_de_valoracion` y `texto_del_cambio`): el primer gerencial del día que sale después del cambio lleva una línea arriba y en su mensaje. Hasta que ese sale, la dice también el bot en «Inicio» y «Semana» (no en las vistas de un solo almacén). La línea da cuánto cambia la pérdida abierta solo por el cambio (`pulso.perdida_al_kardex`).
  - **Las palabras son de la dirección (26/11/2026):** «Desde el [fecha], cada faltante abierto vale lo que costará ajustarlo en el SIC. Solo por eso la pérdida abierta baja RD$ [monto]. El valor del inventario también se calcula con ese costo: el % de merma se ve un poco más alto sin que haya más faltantes. Lo cerrado no cambia.» La fecha, el monto y el sentido («baja» o «sube», «más alto» o «más bajo») se calculan al armarla.
  - El pie de los tres gerenciales dice a qué costo va la pérdida (`dinero.como_se_valora`): «al costo del artículo en el SIC (lo cerrado, al último costo del kardex)». Apagado, dice lo de siempre.
- **El valor del inventario va al mismo costo** (dirección, 26/11/2026: «un solo costo en todo el cierre»). `dinero.valor_inventario` multiplica la existencia de la última foto por `reglas.costo_de`: el del maestro si está prendido, y el del kárdex si no o si el artículo no tiene. Apagado da lo mismo que la consulta de antes, almacén por almacén. Es el denominador del % de merma de los gerenciales de la semana y del mes (faltantes sin resolver sobre el inventario).
- **Lo que cambia al prenderlo** (medido el 25/11 dentro de una transacción que se deshizo):
  - Pérdida abierta: RD$ 1,048,424.42 → 989,345.99 (−59,078.43). A vigilar: −8,178.89.
  - 361 hallazgos abiertos cambian de monto; casi todos por centavos (el kárdex guarda el costo con menos decimales). Los que mueven la cifra son dos pañales del 202.
  - Faltantes sin resolver del gerencial de la semana: RD$ 1,299,949 → 1,240,871.
  - Lo cerrado (934 hallazgos, RD$ 10.79 M) no cambia.
  - El inventario (medido el 26/11 con la foto de ese día): RD$ 66.89 M → 61.64 M (−7.9 %). El % de merma (faltantes sin resolver sobre el inventario): 1.94 % → 2.01 %, sin un solo faltante más.
- **Banco:** `banco_valoracion.py` (todo dentro de una transacción que se deshace: no prende nada ni manda nada).

## 20. El latido con la recepción en pausa (25/11/2026)

Decisión de la dirección: mientras el servicio de recepción esté en pausa, el latido no lo reporta como falla.

- **`vigilante_salud.recepcion_en_pausa()`**: lee `recepcion.reglas_activas` (`salud.pausada`). En pausa, `armar` no le pregunta al servicio y el latido sale con `ok` y sin alertas; las horas del cierre viajan igual. Si la base no contesta, no se sabe: pregunta como siempre.
- El latido conserva sus siete campos. La pausa queda dicha en su renglón del registro («recepción en pausa: no se le pregunta»).
- **`programar_latido.ps1`** registra solo esa tarea (`programar_tareas.ps1` las registra todas, también la vuelta corta). Antes comprueba, y si falta algo no registra nada: las dos variables del `.env`, que haya a quién avisar y que un latido de prueba llegue a n8n.
- **Al 25/11 no está encendido.** Faltan `N8N_SALUD_WEBHOOK` y `N8N_SALUD_TOKEN` en el `.env` (el flujo `n8n/salud_recepcion.json` sin importar) y no existe `parametros/destinatarios.json`: el latido saldría con cero destinos.
- **Banco:** `banco_vigilante_salud.py`, sección 4.

## 21. «Quién responde»: el dueño de cada caso (M2 «Actuar», bloque 1 · 02/12/2026)

El plan y las decisiones de la dirección están en `planificacion/centro-de-mando/m2-plan.md`. Las personas van **solo por su número de usuario del WMS**: ni en el archivo ni en la base viaja un nombre.

- **De dónde sale el dueño:** de una tabla que se lleva en el WMS («Quién responde», en «Admin · Repartir»). El cierre no la guarda en su base: la lee en cada revisión.
  - El WMS la deja en **`mando_wms.json`**, en la misma carpeta de `centro_mando.json`, cada vez que cambia (su reloj de 5 minutos).
  - **Cada carpeta de `MANDO_SALIDA` lleva los dueños de SU tabla:** la tabla del clon no decide los dueños del original.
  - Sin ese archivo, o si no se puede leer, el cierre publica igual: los casos salen sin dueño y `responsables.estado` lo dice.
  - **La cuenta que ejecuta el WMS tiene que poder escribir en esa carpeta** (antes le bastaba leer). En la del clon ya puede: es editora (comprobado en Drive el 02/12/2026; siguen siendo dos cuentas y nada más).
- **`mando_wms.json`** (formato 1): `formato`, `origen` (`prueba` u `original`: lo pone el servidor del WMS), `generado`, `generado_ms` y `hojas`. De cada hoja, `columnas`, `filas` y `total`. El cierre las lee **por nombre de columna:**

| Hoja | Lo que el cierre lee | Para qué |
|---|---|---|
| `WMS_Mando_Areas` | `Area`, `AlmacenID`, `Dueno`, `DuenoSinRecepcion`, `Seguimiento` | El dueño de un caso es el de su área y su almacén |
| `WMS_Mando_Config` | `AlmacenID`, `Nivel4` | Quién es el nivel 4 de cada almacén |
| `WMS_Mando_SIC` | `UsuarioID`, `Empresa`, `UsuarioSIC`, `Hasta` | Qué usuario del SIC es cada persona, por empresa (y hasta cuándo) |

- **Las reglas del dueño (`mando.dueno_de`):**
  - Lo que espera una decisión de política no es de nadie.
  - **Logística tiene dos dueños por tipo de caso:** la compra que entró al SIC sin recepción, o antes de ella (R04, tipos «SIN REGISTRO WMS» y «REGISTRADA ANTES DE LLEGAR»), es de `DuenoSinRecepcion`; lo demás, de `Dueno`.
  - **El caso nunca es de quien registró su entrada en el SIC:** pasa al otro dueño de la fila. Si el usuario del SIC que la registró lo comparten varias personas, el caso no es de ninguna y va al nivel 4 del almacén. Si no se puede saber quién la registró, se queda con el de la regla.
  - `nivel_actual` es 4 cuando el dueño es el nivel 4 del almacén (si vence, sube directo al 5); si no, 3.
- **Quién registró una entrada** (`mando.quien_registro`): se le pregunta al SIC, solo lectura y directo a la base, por el rastro de la fila (`TsysRows`: tabla `TinvMovimientos`, estado 1 = creación). Tope de 20 s; si la primera empresa no contesta, a la otra no se le pregunta.
  - Solo se pregunta por lo nuevo: lo ya sabido queda en `logs/mando_registro.json` (no va en git) y se le quita lo de los casos que se cierran.
  - Si el SIC no contesta, `responsables.registro` = `sin_sic` y cada caso se queda con lo ya sabido.
- **Lo que gana `centro_mando.json`** (el formato sigue siendo el 2: un WMS de antes lo carga igual):
  - En cada caso: `dueno` y `seguimiento` (números de usuario del WMS, o vacío), `nivel_actual` y `con_responsable` (un caso tiene responsable si tiene dueño).
  - `kpi_edificio[*].con_responsable`: recontado con los dueños.
  - El bloque `responsables`: `estado` (`ok`, `sin_tabla` o `ilegible`), `generado` y `generado_ms` (de qué tabla salió), `origen`, `registro` (`ok`, `sin_sic` o vacío), `con_dueno` y `por_registro` (cuántos cambiaron de dueño por quién registró).
- **El área «Saldos»** (decisión de la dirección del 01/12/2026): R08, R09 y R14 dejan Inventario. R13 se queda en Sistemas.
  - En `reglas.py`, en las semillas de `cargar.py` y en `sql/13_saldos.sql` (aplicado el 02/12/2026): cambia `aud.regla.area_responsable` y `aud.hallazgo.area` de todos los renglones de esas tres reglas, también los cerrados (un renglón que desaparece y vuelve se reabre con el área que tenía).
  - También en `reglas_recepcion.py` (`AREA`): el «negativo al contar» de la recepción del servicio es R08 y nacería en «Saldos». Hoy esas reglas están en pausa y no hay ningún renglón de ese tipo.
  - ~~El reporte del día en PDF no cambia~~ **Cambió el 02/12/2026** (dirección: «una sola lista de áreas para todo. Que el PDF la lea de donde la lee el Centro de mando, no de una lista propia. R13 se queda en Sistemas.»):
    - `reporte.py` ya no tiene su lista `AREA` (la propuesta del 06/10/2026, nunca confirmada). El área de cada acción del PDF es la de sus hallazgos (`aud.hallazgo.area`, que viene de `aud.regla`), con el nombre que le da el Centro de mando (`mando.area_de`). Un caso sin área sale «Sin área», como en el Centro de mando.
    - `pulso.hallazgos_abiertos` trae también `h.area`.
    - `banco_entrega.py` lo prueba («El área del PDF es la del Centro de mando»; la prueba falla contra el código de antes).
    - El mismo día, antes y después del cambio, `banco_entrega.py` falla en «el día lleno cabe en una hoja» (2 hojas aun con 2 renglones por tabla). No es de este cambio: con el `reporte.py` de antes falla igual.
- **Las tres hojas viajan en la copia de cada noche** (son dato del WMS: es su respaldo) y el cierre las ignora (`extraer_wms.py`, `IGNORAR`). No las necesita de ahí: le llegan por `mando_wms.json`. Sin esa línea, la copia entera se rechazaría.
- **Del lado del WMS:** `WMS_Alertas` gana dos columnas al final, `Dueno` y `Seguimiento`. El código de antes lee las 23 primeras por posición y no las ve.
- **Bancos:**
  - `banco_mando.py`, secciones 7 (con un SIC de mentira) y 7b (contra la base y el SIC). Si el SIC no contesta la pregunta del 7b, termina con el código 4: bien, con salvedad.
  - `pruebas_wms/manual/ida_y_vuelta.js`: el WMS de verdad deja su tabla, `mando.py --salida` la lee y el mismo WMS carga lo publicado.
  - Los dos corren con `node pruebas_wms/antes_de_subir.js` desde el 02/12/2026. `banco_mando.py` no corría ahí, y por eso estuvo fallando del 30/11 al 02/12 sin que nadie lo viera (a la R09 le faltaba su texto operativo).
  - `cotejo_mando.py`: «Sin dueño» sale del archivo cuando se usó una tabla; si no, de la base, como en M1.

## 22. R28: la factura anulada con movimiento en el kárdex (02/12/2026)

Decisión de la dirección del 02/12/2026, con visto bueno al plan (`planificacion/kardex/regla-anuladas-plan.md`) el mismo día. El código está en `anuladas.py`.

- **Qué es caso,** por factura anulada y producto (`anuladas.juzgar`):
  - **SALIDA SIN REVERSAR** (crítico, B; cuenta como **pérdida**): la anulada tiene su salida de venta en el kárdex y lo devuelto contra ella no la cubre.
  - **DEVOLUCIÓN SIN SALIDA** (observación, A; **no** es pérdida, naturaleza «otro»): una devolución hecha contra la anulada metió mercancía, la anulada no la sacó, y ninguna factura que la reemplazó la cubre.
  - Una diferencia de una diezmilésima o menos no es caso.
- **La llave entera en cada cruce** (dirección: «tipo de documento + sucursal + número, nunca por el número solo»): el kárdex guarda el documento como la sucursal seguida del número, sin decir de qué clase es.
  - La salida de una factura: `TinvMovimientos.Documento` = sucursal+número, de esa sucursal, con clase 6.
  - La devolución de una factura: `TvenDevoluciones` por `FacturaID` + `SucursalIDfactura`. Su entrada: el número de la devolución, de su sucursal, con clase 7.
  - La factura que la reemplazó: `TvenFacturas` por `SucursalID` + `FacturaID`.
- **La factura que la reemplazó** (`anuladas.cubrir`): «Completa», del mismo cliente y sucursal, fechada desde un día antes de la anulada hasta un día después de **esa** devolución, y cuya salida de cada producto cubra lo devuelto. Se mira devolución por devolución, y lo que una factura cubre se le descuenta: la misma mercancía no cubre dos devoluciones.
  - Solo cuenta para la devolución sin salida. Una factura nueva con su propia salida no reversa la salida de la anulada: sería la misma mercancía saliendo dos veces (decidido al programarlo).
- **`mod.der_factura_anulada`** (`sql/14_anuladas.sql`): un renglón por anulada y producto con algo en el kárdex. Columnas: `salio` (clase 6), `metio` (clase 7 de sus devoluciones), `con_otra` (lo devuelto que cubre una factura que la reemplazó), `otra_factura` y `devoluciones` (sucursal-número), `cliente_id` (**solo el número**), `almacen_id` y `costo` (los del movimiento del kárdex).
  - La rehace `cargar.py --diario` (paso «facturas anuladas del SIC», después de las devoluciones), o `cargar.py --anuladas`, o `anuladas.py --cargar`. `anuladas.py --medir` hace las consultas sin escribir.
  - Lee el SIC solo con `SELECT`, directo a la base, con freno de 20 s por consulta. Una empresa que no contesta se queda con lo de su última lectura buena (`ctl.extraccion`, `tabla_origen` = `TvenFacturas.anuladas`).
  - Ventana: `r28.dias` = 400 (`ctl.parametro`).
- **El caso:** uno por factura anulada (`documento_erp` = «sucursal-número»; en el Centro de mando, «Factura anulada 203-…»), un renglón por producto. Área **Sistemas**, plazo de 70 horas hábiles (7 días). Monto: la diferencia por el costo del movimiento del kárdex. El cliente va en `tercero`, solo por su número.
  - **Sin línea base:** lo del primer día es caso.
  - Se cierra solo («Desaparecida») cuando deja de cumplirse, pero solo si su factura sigue en la ventana: lo que sale de los 400 días no desaparece por eso.
  - Lo de un almacén fuera del alcance del cierre no abre caso (se cuenta aparte).
- **Textos** (`mando.QUE_PASO`): «Factura anulada con su salida en el kárdex» y «Devolución contra una factura anulada que no salió».
- **La naturaleza** está en dos lugares que deben decir lo mismo: `dinero.naturaleza` y `aud.vw_caso` (`sql/14_anuladas.sql`, y la misma línea en `sql/02_valor_y_control.sql`).
- **Lo que encontró el 02/12/2026** (SIC de verdad, 400 días: 66 anuladas de DPE y 4 de OPT; la consulta más lenta, 1.2 s): 4 casos, todos DEVOLUCIÓN SIN SALIDA del 203.
  - Las 3 devoluciones que la dirección mandó como primeros casos (1, 0.5 y 1 unidades).
  - Una cuarta: una anulada con dos devoluciones del mismo producto (0.1 y 0.1) y una sola factura del mismo cliente que sacó 0.1. La medición del 02/12 por la mañana usaba esa misma factura para cubrir las dos; con «lo que cubre se descuenta», no alcanza.
  - Ninguna salida sin reversar: la de Optimar la reversó su devolución.
- **Banco:** `banco_r28.py` (piezas puras, las consultas, la carga con un SIC de mentira, la regla contra la base en una transacción que se deshace y, contra el SIC de verdad, los casos de hoy). Corre en `node pruebas_wms/antes_de_subir.js`; si el SIC no contesta termina con el código 4.

## 23. El buzón: las acciones sobre los casos (M2 «Actuar», bloque 2 · 02/12/2026)

Plan con visto bueno de la dirección el 01/12/2026 (`planificacion/centro-de-mando/m2-plan.md`). Los botones son el bloque 4: hasta entonces nadie deja acciones desde una pantalla.

- **El camino de una acción:**
  1. En el WMS, la puerta `mandoAccion` deja una fila en `WMS_Mando_Buzon` (quién y cuándo los pone el servidor) y otra en `WMS_Auditoria`.
  2. El reloj de 5 minutos deja `mando_buzon.json` en la carpeta del Centro de mando (las acciones de 14 días, solo si hay alguna nueva).
  3. En su vuelta de cada 30 minutos, `mando.py` pasa cada carpeta por `m2_buzon.atender`: toma lo nuevo, lo decide con el motor (`m2.py`) y contesta en `centro_mando.json`.
  4. El WMS, al cargar ese archivo, escribe la respuesta en la fila de cada acción y el paso de cada caso en `WMS_Alertas`.
- **La capa `m2`** (`sql/15_m2.sql`; se puede correr las veces que haga falta). No toca `aud.hallazgo`: el estado de M2 va aparte.
  - `m2.accion`: cada fila del buzón, una sola vez por origen y número. `estado`: `pendiente`, `aceptada` o `rechazada`; `motivo`: por qué no entró, o qué espera.
  - `m2.caso`: en qué paso va cada caso, por origen; el valor congelado al firmar.
  - `m2.evento`: una fila por acción aceptada (de qué paso a qué paso).
  - «prueba» y «original» son capas aparte: lo que se hace en el clon no mueve un caso del original.
- **Una vuelta (`m2_buzon.atender`)** va en una sola transacción. Si algo falla, no queda nada de esa vuelta, el Centro de mando se publica igual (sin respuestas nuevas) y la salida de `mando.py` lo dice. Sin la capa: «M2: falta la capa (sql/15_m2.sql)».
- **Lo que gana `centro_mando.json`** (el formato sigue siendo el 2):
  - En cada caso: `m2_estado` y `m2_texto` (vacíos mientras siga «abierto» en M2).
  - El bloque `m2`: `estado` (`ok`, `sin_buzon`, `ilegible`, `sin_capa` o `falla`), `origen`, cuántas `tomadas`, `aceptadas`, `rechazadas`, `esperan` y `descartadas`; `acciones` (de 14 días: `id`, `estado`, `motivo`, `decidida`) y `casos` (`estado`, `texto`, `monto_congelado`).
  - El valor congelado se llama `monto_congelado` a propósito: la red del WMS para los niveles 1 a 3 (`_mandoSinDinero_`) quita toda llave con «monto». Hoy el WMS no lo guarda en ninguna hoja.
- **Del lado del WMS:**
  - `WMS_Alertas` gana `M2Estado` y `M2Texto` al final.
  - `WMS_Mando_Buzon` lleva `Estado`, `Motivo` y `Decidida` después de `Datos`. Solo se escriben si la respuesta es del origen de ese WMS y el estado es uno de los tres de `m2.accion`.
  - `WMS_Mando_Buzon` viaja en la copia de cada noche y el cierre la ignora (`extraer_wms.py`, `IGNORAR`).
- **Bancos:**
  - `banco_m2.py`: el motor, sin base.
  - `banco_m2_buzon.py`: el archivo, y contra la base dentro de una transacción que se deshace: tomar, procesar, quién contó, el documento del SIC, y una vuelta entera con `atender` (también una que falla a medio camino).
  - `banco_mando.py`, sección 7: con M2, cada carpeta pasa por su buzón y la salida lo dice.
  - `pruebas_wms/mando.test.js`: la puerta, el archivo, las respuestas y el contrato con el cierre.
