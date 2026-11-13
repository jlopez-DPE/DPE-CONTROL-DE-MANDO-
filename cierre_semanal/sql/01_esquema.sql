/* ============================================================================
   AuditoriaCierre · el esquema
   ----------------------------------------------------------------------------
   La base del cierre semanal, tal como la declara
   cierre_semanal/DICCIONARIO_DATOS.md. Cinco capas:

       ctl    control     hasta donde se leyo, que umbral rige, que dia es habil
       stg    crudo       copia de cada extraccion, sin convertir
       foto   fotos       la existencia de cada dia y la foto de cada corte
       mod    modelo      dimensiones, hechos y derivadas, ya convertido
       aud    bitacora    reglas, hallazgos, avisos y el acta

   NO se ejecuta contra ninguna base del SIC. Esta base vive aparte: el ERP se
   lee y nunca se escribe.

   Convenciones, y el porque de cada una:
     · empresa char(3) en toda llave natural — los numeros de documento se
       repiten entre DPE y OPT y entre anios.
     · articulo_id varchar(20) — el largo del ERP; los ceros a la izquierda se
       conservan porque 1615 y 001015030001 son articulos distintos.
     · cantidades decimal(18,4) — el ERP las guarda en float y por eso aparecen
       residuos como 6.9999999; la conversion se hace una sola vez, al entrar.
     · dinero en columnas rd_* — el nombre lleva RD$ en las vistas para que
       _stripMoney del WMS las esconda a quien no tiene permiso.
     · fechas en hora local de Santo Domingo; nada se guarda en UTC.
     · nada se borra: lo que desaparece del origen se marca con
       borrado_en_origen_ts.

   Idempotente: se puede volver a correr. No borra nada existente.
   ============================================================================ */

/* ── La base ─────────────────────────────────────────────────────────────────
   Si se crea en la instancia del ERP, sigue siendo una base APARTE: ni una sola
   tabla del cierre vive dentro de dbSICdPlasticosEdison2020 ni de dbSICOptimar. */
IF DB_ID('AuditoriaCierre') IS NULL
    CREATE DATABASE AuditoriaCierre;
GO

USE AuditoriaCierre;
GO

IF SCHEMA_ID('ctl')  IS NULL EXEC('CREATE SCHEMA ctl');
IF SCHEMA_ID('stg')  IS NULL EXEC('CREATE SCHEMA stg');
IF SCHEMA_ID('foto') IS NULL EXEC('CREATE SCHEMA foto');
IF SCHEMA_ID('mod')  IS NULL EXEC('CREATE SCHEMA mod');
IF SCHEMA_ID('aud')  IS NULL EXEC('CREATE SCHEMA aud');
GO

/* ════════════════════════════════════════════════════════════════════════════
   ctl · control
   ════════════════════════════════════════════════════════════════════════════ */

IF OBJECT_ID('ctl.extraccion') IS NULL
CREATE TABLE ctl.extraccion (
    extraccion_id   bigint IDENTITY(1,1) PRIMARY KEY,
    fuente          varchar(10)  NOT NULL,           -- ERP_DPE · ERP_OPT · WMS · N8N
    tabla_origen    varchar(60)  NOT NULL,
    modo            varchar(12)  NOT NULL,           -- incremental · completa
    marca_desde     datetime2(0) NULL,
    marca_hasta     datetime2(0) NULL,
    filas_leidas    int          NOT NULL DEFAULT 0,
    filas_cargadas  int          NOT NULL DEFAULT 0, -- si no coinciden, R00 falla
    inicio_ts       datetime2(0) NOT NULL,
    fin_ts          datetime2(0) NULL,
    estado          varchar(12)  NOT NULL,           -- corriendo · ok · error
    error           varchar(500) NULL,
    huella_lote     char(64)     NULL
);
GO

IF OBJECT_ID('ctl.marca_agua') IS NULL
CREATE TABLE ctl.marca_agua (
    fuente             varchar(10) NOT NULL,
    tabla_origen       varchar(60) NOT NULL,
    ultimo_rowid       bigint       NULL,            -- RowID es creciente en todo el SIC
    ultimo_modificado  datetime2(0) NULL,
    actualizado_ts     datetime2(0) NOT NULL,
    CONSTRAINT pk_marca_agua PRIMARY KEY (fuente, tabla_origen)
);
GO

/* Todo umbral vive aqui, versionado. Ningun numero escrito en el codigo. */
IF OBJECT_ID('ctl.parametro') IS NULL
CREATE TABLE ctl.parametro (
    clave          varchar(60)  NOT NULL,
    vigente_desde  datetime2(0) NOT NULL,
    valor          varchar(200) NOT NULL,
    tipo           varchar(12)  NOT NULL,            -- numero · texto · hora · lista
    vigente_hasta  datetime2(0) NULL,
    aprobado_por   varchar(60)  NULL,
    CONSTRAINT pk_parametro PRIMARY KEY (clave, vigente_desde)
);
GO

/* De aqui salen los vencimientos en horas habiles. */
IF OBJECT_ID('ctl.calendario_operativo') IS NULL
CREATE TABLE ctl.calendario_operativo (
    fecha           date        NOT NULL PRIMARY KEY,
    semana_id       char(8)     NOT NULL,            -- 2026-W38
    es_habil        bit         NOT NULL,
    es_feriado      bit         NOT NULL DEFAULT 0,
    inicio_jornada  time(0)     NOT NULL,
    fin_jornada     time(0)     NOT NULL,
    es_dia_corte    bit         NOT NULL DEFAULT 0,
    corte_ts        datetime2(0) NULL
);
GO

IF OBJECT_ID('ctl.acuerdo_prestamo') IS NULL
CREATE TABLE ctl.acuerdo_prestamo (
    contraparte            varchar(80)   NOT NULL,
    vigente_desde          date          NOT NULL,
    plazo_dias             int           NOT NULL,
    tolerancia_rd          decimal(18,2) NOT NULL DEFAULT 0,
    tiene_acuerdo_escrito  bit           NOT NULL DEFAULT 0,
    vigente_hasta          date          NULL,
    aprobado_por           varchar(60)   NULL,
    CONSTRAINT pk_acuerdo_prestamo PRIMARY KEY (contraparte, vigente_desde)
);
GO

IF OBJECT_ID('ctl.aprobador') IS NULL
CREATE TABLE ctl.aprobador (
    usuario               varchar(60)  NOT NULL,
    vigente_desde         date         NOT NULL,
    correo                varchar(120) NULL,
    whatsapp              varchar(40)  NULL,
    puede_aprobar_ajuste  bit          NOT NULL DEFAULT 0,
    monto_maximo_rd       decimal(18,2) NULL,        -- NULL = sin tope
    vigente_hasta         date         NULL,
    CONSTRAINT pk_aprobador PRIMARY KEY (usuario, vigente_desde)
);
GO

/* ════════════════════════════════════════════════════════════════════════════
   stg · la copia cruda. Nunca se edita. 90 dias, salvo las de un corte.
   Las del WMS van TODAS como texto: los codigos con sus ceros y las fechas sin
   convertir. La conversion ocurre una sola vez, al pasar a mod.
   ════════════════════════════════════════════════════════════════════════════ */

IF OBJECT_ID('stg.wms_hoja') IS NULL
CREATE TABLE stg.wms_hoja (
    extraccion_id  bigint        NOT NULL,
    hoja           varchar(60)   NOT NULL,
    fila_hoja      int           NOT NULL,
    hash_fila      char(64)      NOT NULL,           -- huella canonica: ver el diccionario
    valores        nvarchar(max) NOT NULL,           -- el renglon entero como JSON de texto
    extraido_ts    datetime2(0)  NOT NULL,
    CONSTRAINT pk_wms_hoja PRIMARY KEY (extraccion_id, hoja, fila_hoja)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_wms_hoja_hoja')
    CREATE INDEX ix_wms_hoja_hoja ON stg.wms_hoja (hoja, hash_fila);
GO

IF OBJECT_ID('stg.erp_movimiento_det') IS NULL
CREATE TABLE stg.erp_movimiento_det (
    extraccion_id   bigint       NOT NULL,
    empresa         char(3)      NOT NULL,
    rowid_origen    bigint       NOT NULL,
    articulo_id     varchar(20)  NOT NULL,
    almacen_id      int          NOT NULL,
    movimiento_id   bigint       NOT NULL,
    clase_id        int          NOT NULL,
    referencia      varchar(250) NULL,
    costo           float        NULL,
    cantidad        float        NOT NULL,
    modificado      datetime2(3) NULL,               -- es la fecha del documento, sin hora real
    hash_fila       char(64)     NULL,
    extraido_ts     datetime2(0) NOT NULL,
    CONSTRAINT pk_erp_movimiento_det PRIMARY KEY (empresa, rowid_origen)
);
GO

IF OBJECT_ID('stg.erp_movimiento') IS NULL
CREATE TABLE stg.erp_movimiento (
    extraccion_id  bigint       NOT NULL,
    empresa        char(3)      NOT NULL,
    rowid_origen   bigint       NOT NULL,
    movimiento_id  bigint       NOT NULL,
    documento      bigint       NULL,
    descripcion    varchar(60)  NULL,
    fecha          datetime2(3) NOT NULL,
    registros      int          NULL,
    sucursal_id    int          NULL,
    documento_id   varchar(15)  NULL,
    modificado     datetime2(3) NULL,
    extraido_ts    datetime2(0) NOT NULL,
    CONSTRAINT pk_erp_movimiento PRIMARY KEY (empresa, rowid_origen)
);
GO

/* La transaccion es la unica que trae la hora REAL de registro: de ella sale R15. */
IF OBJECT_ID('stg.erp_transaccion') IS NULL
CREATE TABLE stg.erp_transaccion (
    extraccion_id   bigint       NOT NULL,
    empresa         char(3)      NOT NULL,
    transaccion_id  int          NOT NULL,
    clase_id        int          NOT NULL,
    sucursal_id     int          NULL,
    fecha           datetime2(3) NOT NULL,
    observacion     varchar(255) NULL,
    estado          varchar(15)  NULL,
    costo_total     float        NULL,
    registros       int          NULL,
    cantidades      float        NULL,
    modificado      datetime2(3) NULL,
    extraido_ts     datetime2(0) NOT NULL,
    CONSTRAINT pk_erp_transaccion PRIMARY KEY (empresa, transaccion_id, clase_id)
);
GO
-- La compra del ERP. COMPLETA cada vez, no incremental: una recepcion se edita
-- despues de creada (Transito -> Completa; Recibido y Pendiente cambian), y son
-- 6,700 cabeceras y 13,100 renglones en siete anos. stg guarda la ultima copia.
IF OBJECT_ID('stg.erp_recepcion') IS NULL
CREATE TABLE stg.erp_recepcion (
    extraccion_id   bigint       NOT NULL,
    empresa         char(3)      NOT NULL,
    rowid_origen    bigint       NOT NULL,
    recepcion_id    int          NOT NULL,
    fecha           datetime2(3) NOT NULL,
    fecha_factura   datetime2(3) NULL,
    orden_id        varchar(30)  NULL,
    factura_id      varchar(30)  NULL,
    ncf             varchar(30)  NULL,
    referencia_id   varchar(60)  NULL,
    proveedor_id    int          NULL,
    sucursal_id     int          NULL,
    estado          varchar(15)  NULL,
    observacion     varchar(255) NULL,
    registros       int          NULL,
    cantidades      float        NULL,
    modificado      datetime2(3) NULL,
    extraido_ts     datetime2(0) NOT NULL,
    CONSTRAINT pk_erp_recepcion PRIMARY KEY (empresa, recepcion_id)
);
GO
IF OBJECT_ID('stg.erp_recepcion_det') IS NULL
CREATE TABLE stg.erp_recepcion_det (
    extraccion_id   bigint       NOT NULL,
    empresa         char(3)      NOT NULL,
    rowid_origen    bigint       NOT NULL,
    recepcion_id    int          NOT NULL,
    registro        int          NOT NULL,
    articulo_id     varchar(20)  NOT NULL,
    costo           float        NULL,
    cantidad        float        NOT NULL,
    cantidad_oferta float        NULL,
    ordenado        float        NULL,
    recibido        float        NULL,
    pendiente       float        NULL,
    modificado      datetime2(3) NULL,
    extraido_ts     datetime2(0) NOT NULL,
    CONSTRAINT pk_erp_recepcion_det PRIMARY KEY (empresa, rowid_origen)
);
GO
-- Los envios de ruta. COMPLETA cada vez: el estado y la fecha de cierre de
-- ruta se editan despues de creado el envio, y son 2,500 envios y 15,000
-- renglones en total. stg guarda la ultima copia; mod.fct_envio lleva historia.
IF OBJECT_ID('stg.erp_envio') IS NULL
CREATE TABLE stg.erp_envio (
    extraccion_id       bigint       NOT NULL,
    empresa             char(3)      NOT NULL,
    rowid_origen        bigint       NOT NULL,
    envio_id            bigint       NOT NULL,
    fecha               datetime2(3) NULL,
    fecha_envio         datetime2(3) NULL,
    chofer_id           int          NULL,
    vehiculo_id         int          NULL,
    sucursal_id         int          NULL,
    estado              varchar(20)  NULL,
    bultos              varchar(60)  NULL,
    comentario_ruta     varchar(255) NULL,
    fecha_cerrada_ruta  datetime2(3) NULL,
    modificado          datetime2(3) NULL,
    extraido_ts         datetime2(0) NOT NULL,
    CONSTRAINT pk_erp_envio PRIMARY KEY (empresa, envio_id)
);
GO
IF OBJECT_ID('stg.erp_envio_det') IS NULL
CREATE TABLE stg.erp_envio_det (
    extraccion_id     bigint       NOT NULL,
    empresa           char(3)      NOT NULL,
    rowid_origen      bigint       NOT NULL,
    envio_id          bigint       NOT NULL,
    registro          int          NULL,
    documento_id      varchar(15)  NOT NULL,        -- el PEDIDO
    estado            varchar(20)  NULL,
    nota              varchar(255) NULL,
    bultos            float        NULL,
    fecha_entrega     datetime2(3) NULL,
    hora              varchar(10)  NULL,
    estado_recepcion  varchar(15)  NULL,
    modificado        datetime2(3) NULL,
    extraido_ts       datetime2(0) NOT NULL,
    CONSTRAINT pk_erp_envio_det PRIMARY KEY (empresa, rowid_origen)
);
GO

IF OBJECT_ID('stg.erp_existencia') IS NULL
CREATE TABLE stg.erp_existencia (
    extraccion_id  bigint        NOT NULL,
    empresa        char(3)       NOT NULL,
    almacen_id     int           NOT NULL,
    articulo_id    varchar(20)   NOT NULL,
    exist          float         NOT NULL,
    modificado     datetime2(3)  NULL,
    extraido_ts    datetime2(0)  NOT NULL,
    CONSTRAINT pk_erp_existencia PRIMARY KEY (extraccion_id, empresa, almacen_id, articulo_id)
);
GO

/* Los mensajes con «APROBADO» que deja n8n. */
IF OBJECT_ID('stg.msg_aprobacion') IS NULL
CREATE TABLE stg.msg_aprobacion (
    mensaje_id     varchar(80)   NOT NULL PRIMARY KEY,
    canal          varchar(10)   NOT NULL,           -- correo · whatsapp
    remitente      varchar(120)  NOT NULL,
    asunto         varchar(200)  NULL,
    cuerpo         nvarchar(max) NULL,
    recibido_ts    datetime2(0)  NOT NULL,
    evidencia_uri  varchar(400)  NULL,
    hash_mensaje   char(64)      NULL
);
GO

/* ════════════════════════════════════════════════════════════════════════════
   foto · lo que el ERP no guarda. Solo se inserta. Permanente.
   Existe porque la existencia guardada NO es historia: reconstruir el pasado
   desde Exist empuja hacia atras el descuadre de hoy.
   ════════════════════════════════════════════════════════════════════════════ */

IF OBJECT_ID('foto.existencia_diaria') IS NULL
CREATE TABLE foto.existencia_diaria (
    fecha            date          NOT NULL,
    empresa          char(3)       NOT NULL,
    almacen_id       int           NOT NULL,
    articulo_id      varchar(20)   NOT NULL,
    exist_guardada   decimal(18,4) NULL,               -- NULL en una foto de un dia pasado: el ERP no guarda historia
    saldo_kardex     decimal(18,4) NOT NULL,
    descuadre        decimal(18,4) NULL,               -- exist_guardada - saldo_kardex; NULL si no hay exist que comparar
    tuvo_movimiento  bit           NOT NULL DEFAULT 0,
    extraccion_id    bigint        NOT NULL,
    CONSTRAINT pk_existencia_diaria PRIMARY KEY (fecha, empresa, almacen_id, articulo_id)
);
GO
-- Una base creada antes del 30/09/2026 tenia descuadre NOT NULL.
IF EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS
           WHERE TABLE_SCHEMA = 'foto' AND TABLE_NAME = 'existencia_diaria'
             AND COLUMN_NAME = 'descuadre' AND IS_NULLABLE = 'NO')
    ALTER TABLE foto.existencia_diaria ALTER COLUMN descuadre decimal(18,4) NULL;
GO
/* Medido: ~1,031 filas por dia en el alcance (101, 102, 202, 203) → ~376 mil al anio. */

IF OBJECT_ID('foto.corte') IS NULL
CREATE TABLE foto.corte (
    semana_id           char(8)       NOT NULL PRIMARY KEY,
    corte_ts            datetime2(0)  NOT NULL,      -- viernes 18:00
    foto_ts             datetime2(0)  NOT NULL,      -- 19:00: decide de que semana es un movimiento
    extracciones        nvarchar(max) NULL,
    filas_por_tabla     nvarchar(max) NULL,
    huella_conjunto     char(64)      NULL,
    version_parametros  int           NOT NULL DEFAULT 1,
    version_reglas      int           NOT NULL DEFAULT 1
);
GO

/* ════════════════════════════════════════════════════════════════════════════
   mod · el modelo conciliable
   ════════════════════════════════════════════════════════════════════════════ */

IF OBJECT_ID('mod.dim_articulo') IS NULL
CREATE TABLE mod.dim_articulo (
    articulo_id          varchar(20)   NOT NULL,
    vigente_desde        datetime2(0)  NOT NULL,
    nombre               varchar(60)   NULL,
    linea                varchar(60)   NULL,
    clase                varchar(60)   NULL,
    subclase             varchar(60)   NULL,
    familia_prefijo      char(6)       NULL,
    subclase_es_rubro    bit           NOT NULL DEFAULT 0,   -- mas de 60 articulos: no sirve como familia
    unidad               varchar(30)   NULL,                 -- en plural, para el texto de los hallazgos
    es_fraccionable      bit           NOT NULL DEFAULT 1,
    unidad_minima_venta  decimal(18,4) NULL,                 -- tolerancia de los pares de cruce
    master_id            varchar(20)   NULL,
    factor_a_master      decimal(18,6) NULL,
    proveedor_id         int           NULL,
    activo               bit           NOT NULL DEFAULT 1,
    vigente_hasta        datetime2(0)  NULL,
    es_vigente           bit           NOT NULL DEFAULT 1,
    borrado_en_origen_ts datetime2(0)  NULL,
    CONSTRAINT pk_dim_articulo PRIMARY KEY (articulo_id, vigente_desde)
);
GO

IF OBJECT_ID('mod.dim_almacen') IS NULL
CREATE TABLE mod.dim_almacen (
    almacen_id     int         NOT NULL PRIMARY KEY,
    nombre         varchar(60) NULL,
    empresa_libro  char(3)     NOT NULL,             -- el 101 es DPE, el 102 es OPT
    edificio       varchar(10) NOT NULL,             -- 101 + 102 = SEDE
    en_alcance     bit         NOT NULL DEFAULT 0
);
GO
/* La sucursal NO es propiedad del almacen: TsysSucursalesAlmacenes es muchos a
   muchos (la 101 opera seis). La sucursal viaja en cada movimiento. */

IF OBJECT_ID('mod.dim_clase_movimiento') IS NULL
CREATE TABLE mod.dim_clase_movimiento (
    clase_id          int         NOT NULL PRIMARY KEY,
    nombre            varchar(40) NULL,
    accion            varchar(10) NULL,              -- Entrada · Salida: de ahi el signo
    grupo_operativo   varchar(24) NULL,
    es_manual         bit         NOT NULL DEFAULT 0,   -- 17, 18, 19
    fuera_del_dinero  bit         NOT NULL DEFAULT 0    -- 8, 9 y 23: cuentan, pero su RD$ va aparte
);
GO

IF OBJECT_ID('mod.dim_usuario') IS NULL
CREATE TABLE mod.dim_usuario (
    usuario          varchar(60)  NOT NULL PRIMARY KEY,
    nombre           varchar(120) NULL,
    area             varchar(40)  NULL,
    rol              varchar(40)  NULL,
    correo           varchar(120) NULL,
    whatsapp         varchar(40)  NULL,
    puede_justificar varchar(12)  NULL,              -- advertencia · bloqueante
    puede_aprobar    bit          NOT NULL DEFAULT 0,
    puede_firmar     bit          NOT NULL DEFAULT 0
);
GO

IF OBJECT_ID('mod.dim_proveedor') IS NULL
CREATE TABLE mod.dim_proveedor (
    proveedor_id int          NOT NULL PRIMARY KEY,
    nombre       varchar(120) NULL,
    rnc          varchar(20)  NULL
);
GO

/* El grano: un renglon del kardex. ~318 filas por dia en el alcance. */
IF OBJECT_ID('mod.fct_movimiento') IS NULL
CREATE TABLE mod.fct_movimiento (
    empresa               char(3)       NOT NULL,
    rowid_origen          bigint        NOT NULL,
    movimiento_id         bigint        NOT NULL,
    documento             bigint        NULL,
    documento_id          varchar(15)   NULL,
    sucursal_id           int           NULL,
    transaccion_id        int           NULL,        -- se liga con guarda de +/- 2 dias
    articulo_id           varchar(20)   NOT NULL,
    almacen_id            int           NOT NULL,
    clase_id              int           NOT NULL,
    cantidad              decimal(18,4) NOT NULL,
    cantidad_firmada      decimal(18,4) NOT NULL,
    cantidad_master       decimal(18,4) NULL,
    referencia            varchar(250)  NULL,
    rd_costo              decimal(18,4) NULL,
    rd_valor              decimal(18,2) NULL,
    fecha_documento       date          NOT NULL,
    modificado            datetime2(3)  NULL,
    visto_primera_vez_ts  datetime2(0)  NOT NULL,    -- decide si entro antes de la foto
    semana_id             char(8)       NOT NULL,
    borrado_en_origen_ts  datetime2(0)  NULL,
    CONSTRAINT pk_fct_movimiento PRIMARY KEY (empresa, rowid_origen)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_fct_mov_art_alm_fecha')
    CREATE INDEX ix_fct_mov_art_alm_fecha ON mod.fct_movimiento (articulo_id, almacen_id, fecha_documento)
        INCLUDE (cantidad_firmada, clase_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_fct_mov_semana')
    CREATE INDEX ix_fct_mov_semana ON mod.fct_movimiento (semana_id, clase_id);
GO

IF OBJECT_ID('mod.fct_conteo_wms') IS NULL
CREATE TABLE mod.fct_conteo_wms (
    detalle_id          varchar(40)   NOT NULL,   -- la llave del renglon en el WMS
    vigente_desde       datetime2(0)  NOT NULL,
    conteo_id           varchar(40)   NOT NULL,
    articulo_id         varchar(20)   NOT NULL,
    raiz_id             varchar(40)   NULL,
    padre_id            varchar(40)   NULL,
    tipo_origen         varchar(20)   NULL,
    origen              varchar(12)   NULL,          -- conteo · recepcion (resuelto por la cadena)
    almacen_id          int           NULL,
    estado              varchar(30)   NULL,
    en_curso            bit           NOT NULL DEFAULT 0,
    momento             datetime2(0)  NULL,          -- con hora: decide cual es el ultimo conteo
    teorico             decimal(18,4) NULL,
    fisico              decimal(18,4) NULL,
    contado             bit           NOT NULL DEFAULT 0,   -- vacio NO es cero
    diferencia          decimal(18,4) NULL,
    reemplazado_por     varchar(40)   NULL,
    esperada            decimal(18,4) NULL,
    recibida_logistica  decimal(18,4) NULL,
    entrada_erp         nvarchar(max) NULL,          -- el JSON de entradas del ERP llega a 1,300 caracteres
    vigente_hasta       datetime2(0)  NULL,
    es_vigente          bit           NOT NULL DEFAULT 1,
    -- Por DetalleID y no por conteo+codigo: un conteo puede traer el mismo codigo
    -- dos veces (CIC-20260417-1439 lo hace). DetalleID es unico en las 4,511 filas.
    CONSTRAINT pk_fct_conteo_wms PRIMARY KEY (detalle_id, vigente_desde)
);
GO

-- Se busca por conteo y por codigo todo el tiempo: R12, el Expediente y el cerco.
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_conteo_wms_art')
    CREATE INDEX ix_conteo_wms_art ON mod.fct_conteo_wms (articulo_id, almacen_id, es_vigente)
        INCLUDE (conteo_id, momento, diferencia, contado);
GO

IF OBJECT_ID('mod.fct_recepcion_erp') IS NULL
CREATE TABLE mod.fct_recepcion_erp (
    empresa         char(3)       NOT NULL,
    recepcion_id    int           NOT NULL,
    registro        int           NOT NULL,
    articulo_id     varchar(20)   NOT NULL,
    orden_id        varchar(30)   NULL,
    factura         varchar(30)   NULL,
    ncf             varchar(30)   NULL,
    proveedor_id    int           NULL,
    sucursal_id     int           NULL,
    fecha           date          NULL,
    fecha_factura   date          NULL,
    cantidad        decimal(18,4) NULL,
    cantidad_oferta decimal(18,4) NULL,
    cantidad_total  decimal(18,4) NULL,               -- Cantidad + Oferta: lo que entra al kardex
    recibido        decimal(18,4) NULL,
    pendiente       decimal(18,4) NULL,
    rd_costo        decimal(18,4) NULL,
    estado          varchar(15)   NULL,
    CONSTRAINT pk_fct_recepcion_erp PRIMARY KEY (empresa, recepcion_id, registro)
);
GO
-- La tarea de recepcion del WMS (TipoOrigen = Recepcion), una fila por tarea:
-- lo que Compras tecleo (la entrada del ERP), lo que Logistica registro
-- (placa, chofer, documentos, fotos) y las sumas de sus renglones. Los
-- renglones viven en fct_conteo_wms (esperada, recibida_logistica).
IF OBJECT_ID('mod.fct_recepcion_wms') IS NULL
CREATE TABLE mod.fct_recepcion_wms (
    conteo_id           varchar(40)   NOT NULL PRIMARY KEY,
    fecha_registro      datetime2(0)  NULL,
    fecha               date          NULL,
    almacen_id          int           NULL,
    referencia          varchar(120)  NULL,
    proveedor           varchar(120)  NULL,
    estado              varchar(30)   NULL,
    estado_logistica    varchar(30)   NULL,
    placa               varchar(30)   NULL,
    chofer              varchar(80)   NULL,
    documentos          nvarchar(400) NULL,          -- JSON: los documentos que Logistica anoto
    fotos               int           NOT NULL DEFAULT 0,
    entradas_tecleadas  nvarchar(max) NULL,          -- JSON: [{doc, entryID, fileUrl}]
    ordenes             nvarchar(400) NULL,          -- JSON: las ordenes que citan los renglones
    esperado            decimal(18,4) NULL,
    recibido            decimal(18,4) NULL,          -- NULL si Logistica no confirmo ningun renglon
    averias             decimal(18,4) NULL,
    lineas              int           NOT NULL DEFAULT 0,
    extraccion_id       bigint        NOT NULL,
    cargado_ts          datetime2(0)  NOT NULL
);
GO
-- La transaccion del ERP (TinvTransacciones): el documento manual con su
-- observacion, su estado y la HORA REAL en que se registro (MODIFICADO), que es
-- lo que el kardex no trae. Con historia: Abierta -> Completa es un cambio.
IF OBJECT_ID('mod.fct_transaccion') IS NULL
CREATE TABLE mod.fct_transaccion (
    empresa          char(3)        NOT NULL,
    transaccion_id   int            NOT NULL,
    clase_id         int            NOT NULL,
    vigente_desde    datetime2(0)   NOT NULL,
    sucursal_id      int            NULL,
    fecha            date           NULL,
    estado           varchar(15)    NULL,
    registros        int            NULL,
    cantidades       decimal(18,4)  NULL,
    rd_costo_total   decimal(18,2)  NULL,
    observacion      nvarchar(500)  NULL,
    registrado_ts    datetime2(0)   NULL,            -- MODIFICADO: con hora real
    lectura_obs      varchar(300)   NULL,            -- los tipos que el lector reconoce en la observacion
    conteo_citado    varchar(40)    NULL,
    documento_citado varchar(30)    NULL,
    hallazgo_citado  varchar(12)    NULL,            -- H38-0012
    auditable        bit            NULL,            -- NULL = no aplica (toma fisica)
    vigente_hasta    datetime2(0)   NULL,
    es_vigente       bit            NOT NULL DEFAULT 1,
    CONSTRAINT pk_fct_transaccion PRIMARY KEY (empresa, transaccion_id, clase_id, vigente_desde)
);
GO
-- La devolucion de venta, por articulo, con su factura de origen. Lo facturado
-- va en unidades del MASTER y sumando la familia: la factura puede traer la
-- caja y la devolucion la unidad, y comparando el mismo codigo saldria
-- «devuelta de mas» en falso. Se recarga por rango y se actualiza en sitio.
IF OBJECT_ID('mod.fct_devolucion') IS NULL
CREATE TABLE mod.fct_devolucion (
    empresa           char(3)       NOT NULL,
    sucursal_id       int           NOT NULL,
    devolucion_id     int           NOT NULL,
    articulo_id       varchar(20)   NOT NULL,
    master_id         varchar(20)   NULL,
    factor            decimal(18,6) NULL,
    documento_id      varchar(15)   NULL,            -- el de la devolucion
    doc_kardex        varchar(15)   NULL,            -- sucursal + devolucion: asi la conoce el kardex (clase 7)
    fecha             date          NULL,
    estado            varchar(15)   NULL,
    factura_id        int           NULL,
    sucursal_factura  int           NULL,
    doc_factura       varchar(15)   NULL,            -- NULL = la factura de origen no existe
    devuelta          decimal(18,4) NULL,            -- en unidades del codigo
    facturada         decimal(18,4) NULL,            -- de la familia del master en la factura, en unidades del master
    rd_neto           decimal(18,2) NULL,
    observacion       varchar(255)  NULL,
    cargado_ts        datetime2(0)  NULL,
    CONSTRAINT pk_fct_devolucion PRIMARY KEY (empresa, sucursal_id, devolucion_id, articulo_id)
);
GO

IF OBJECT_ID('mod.fct_envio') IS NULL
CREATE TABLE mod.fct_envio (
    empresa             char(3)      NOT NULL,
    envio_id            bigint       NOT NULL,
    documento_id        varchar(15)  NOT NULL,        -- el PEDIDO, no la factura
    vigente_desde       datetime2(0) NOT NULL,
    fecha               date         NULL,
    fecha_envio         date         NULL,
    fecha_cerrada_ruta  date         NULL,
    estado              varchar(20)  NULL,
    chofer_id           int          NULL,
    vehiculo_id         int          NULL,
    sucursal_id         int          NULL,
    estado_linea        varchar(20)  NULL,
    fecha_entrega       datetime2(0) NULL,
    estado_recepcion    varchar(15)  NULL,
    vigente_hasta       datetime2(0) NULL,
    es_vigente          bit          NOT NULL DEFAULT 1,
    CONSTRAINT pk_fct_envio PRIMARY KEY (empresa, envio_id, documento_id, vigente_desde)
);
GO

IF OBJECT_ID('mod.fct_packing') IS NULL
CREATE TABLE mod.fct_packing (
    empresa         char(3)       NOT NULL,
    envio_id        bigint        NOT NULL,
    pedido          varchar(15)   NOT NULL,
    articulo_id     varchar(20)   NOT NULL,
    cliente_id      int           NULL,
    fecha_pedido    date          NULL,
    cargada         decimal(18,4) NULL,
    facturada       decimal(18,4) NULL,
    sin_cobrar      decimal(18,4) NULL,
    lectura         varchar(24)   NULL,              -- OK · SIN FACTURA · FACTURA ANULADA · PEDIDO DUPLICADO
    pedido_gemelo   varchar(15)   NULL,
    factura_gemela  varchar(15)   NULL,
    CONSTRAINT pk_fct_packing PRIMARY KEY (empresa, envio_id, pedido, articulo_id)
);
GO
-- La linea de packing entera (30/09/2026): lo que faltaba para no volver al
-- ERP por el envio, la calidad y la sobreventa. Guardado para bases ya creadas.
IF COL_LENGTH('mod.fct_packing', 'fecha') IS NULL
    ALTER TABLE mod.fct_packing ADD
        fecha              date          NULL,      -- la del envio (FechaRuta)
        fecha_envio        date          NULL,      -- FechaEnvio: el dia que se juzga la sobreventa
        almacen_id         int           NULL,
        estado_ruta        varchar(20)   NULL,
        pedida             decimal(18,4) NULL,
        facturada_anulada  decimal(18,4) NULL,
        factura            varchar(15)   NULL,
        existia            decimal(18,4) NULL,      -- del edificio, al inicio del dia del envio (unidades del codigo)
        entradas           decimal(18,4) NULL,      -- las del dia, sin traslados entre los dos libros
        quedo              decimal(18,4) NULL,
        sobreventa         bit           NULL,
        cargado_ts         datetime2(0)  NULL;
GO

IF OBJECT_ID('mod.fct_prestamo') IS NULL
CREATE TABLE mod.fct_prestamo (
    empresa      char(3)       NOT NULL,
    documento    varchar(30)   NOT NULL,
    clase_id     int           NOT NULL,             -- 15 salida · 16 entrada
    fecha        date          NOT NULL,
    rd_valor     decimal(18,2) NOT NULL,
    contraparte  varchar(80)   NULL,                 -- el ERP no tiene campo: sale de la observacion
    CONSTRAINT pk_fct_prestamo PRIMARY KEY (empresa, documento, clase_id)
);
GO

IF OBJECT_ID('mod.fct_aprobacion') IS NULL
CREATE TABLE mod.fct_aprobacion (
    aprobacion_id     bigint IDENTITY(1,1) PRIMARY KEY,
    canal             varchar(10)  NOT NULL,
    remitente         varchar(120) NOT NULL,
    recibido_ts       datetime2(0) NOT NULL,
    documento_citado  varchar(30)  NULL,
    valida            bit          NOT NULL DEFAULT 0,   -- remitente autorizado Y documento existente
    evidencia_uri     varchar(400) NULL,
    hash_mensaje      char(64)     NULL
);
GO

/* Las derivadas se recalculan en cada ejecucion y guardan su ejecucion_id.
   La logica ya existe en el clon del WMS: esto es portarla, no inventarla. */

IF OBJECT_ID('mod.der_saldo_estado') IS NULL
CREATE TABLE mod.der_saldo_estado (
    fecha               date          NOT NULL,
    articulo_id         varchar(20)   NOT NULL,
    almacen_id          int           NOT NULL,
    saldo               decimal(18,4) NOT NULL,
    saldo_edificio      decimal(18,4) NULL,
    negativo_libro      bit           NOT NULL DEFAULT 0,
    negativo_edificio   bit           NOT NULL DEFAULT 0,
    fraccion_imposible  bit           NOT NULL DEFAULT 0,
    descuadre           decimal(18,4) NULL,
    descuadre_nuevo     bit           NOT NULL DEFAULT 0,
    ejecucion_id        bigint        NOT NULL,
    CONSTRAINT pk_der_saldo_estado PRIMARY KEY (fecha, articulo_id, almacen_id)
);
GO

IF OBJECT_ID('mod.der_traslado_par') IS NULL
CREATE TABLE mod.der_traslado_par (
    par_id         bigint IDENTITY(1,1) PRIMARY KEY,
    empresa        char(3)       NOT NULL,
    documento      varchar(30)   NOT NULL,
    articulo_id    varchar(20)   NOT NULL,
    entre_empresas bit           NOT NULL DEFAULT 0,
    origen         int           NULL,
    destino        int           NULL,
    fecha_envio    date          NULL,
    fecha_recepcion date         NULL,
    enviado        decimal(18,4) NULL,
    recibido       decimal(18,4) NULL,
    pendiente      decimal(18,4) NULL,
    estado_pareo   varchar(32)   NOT NULL,
    doc_entrada    varchar(30)   NULL,
    lectura        varchar(300)  NULL,
    ejecucion_id   bigint        NOT NULL
);
GO

IF OBJECT_ID('mod.der_recepcion_conc') IS NULL
CREATE TABLE mod.der_recepcion_conc (
    conc_id         bigint IDENTITY(1,1) PRIMARY KEY,
    empresa         char(3)       NOT NULL,
    entrada_erp     varchar(30)   NULL,
    conteo_wms      varchar(40)   NULL,
    articulo_id     varchar(20)   NOT NULL,
    almacen_id      int           NULL,
    fecha           date          NULL,
    erp             decimal(18,4) NULL,
    wms             decimal(18,4) NULL,
    brecha          decimal(18,4) NULL,
    dias_erp_antes  int           NULL,
    estado          varchar(32)   NOT NULL,
    movio_en        varchar(30)   NULL,              -- si entro en otro almacen, cual
    lectura         varchar(400)  NULL,
    ejecucion_id    bigint        NOT NULL
);
GO

IF OBJECT_ID('mod.der_conteo_vigente') IS NULL
CREATE TABLE mod.der_conteo_vigente (
    articulo_id       varchar(20)   NOT NULL,
    almacen_id        int           NOT NULL,
    conteo_id         varchar(40)   NOT NULL,
    momento           datetime2(0)  NULL,            -- gana el mas reciente por HORA
    diferencia        decimal(18,4) NULL,
    reflejado_en_erp  bit           NOT NULL DEFAULT 0,
    estado_reflejo    varchar(34)   NULL,            -- AL DIA · REFLEJADO TARDE · SIN REFLEJO
    dias_tarde        int           NULL,
    ejecucion_id      bigint        NOT NULL,
    CONSTRAINT pk_der_conteo_vigente PRIMARY KEY (articulo_id, almacen_id)
);
GO

IF OBJECT_ID('mod.der_ajuste_control') IS NULL
CREATE TABLE mod.der_ajuste_control (
    empresa        char(3)       NOT NULL,
    documento      varchar(30)   NOT NULL,
    fecha          date          NULL,
    auditable      bit           NOT NULL DEFAULT 0,
    conteo_citado  varchar(40)   NULL,
    hallazgo_citado varchar(12)  NULL,
    neto_par       decimal(18,4) NULL,
    tolerancia     decimal(18,4) NULL,
    rd_total       decimal(18,2) NULL,
    aprobacion_id  bigint        NULL,
    ejecucion_id   bigint        NOT NULL,
    CONSTRAINT pk_der_ajuste_control PRIMARY KEY (empresa, documento)
);
GO

IF OBJECT_ID('mod.der_ruta') IS NULL
CREATE TABLE mod.der_ruta (
    ruta_id      bigint IDENTITY(1,1) PRIMARY KEY,
    empresa      char(3)       NOT NULL,
    envio_id     bigint        NOT NULL,
    articulo_id  varchar(20)   NOT NULL,
    dia          date          NULL,
    almacen_id   int           NULL,
    cargado      decimal(18,4) NULL,
    facturado    decimal(18,4) NULL,
    transito     decimal(18,4) NULL,
    efecto       decimal(18,4) NULL,
    estado_envio varchar(20)   NULL,
    estado       varchar(32)   NULL,
    ejecucion_id bigint        NOT NULL
);
GO

IF OBJECT_ID('mod.der_devolucion_ciclo') IS NULL
CREATE TABLE mod.der_devolucion_ciclo (
    ciclo_id     bigint IDENTITY(1,1) PRIMARY KEY,
    empresa      char(3)       NOT NULL,
    documento    varchar(30)   NOT NULL,
    articulo_id  varchar(20)   NULL,
    factura      varchar(30)   NULL,
    devuelta     decimal(18,4) NULL,
    facturada    decimal(18,4) NULL,
    reingresada  decimal(18,4) NULL,
    rd_neto      decimal(18,2) NULL,
    estado       varchar(32)   NULL,
    ejecucion_id bigint        NOT NULL
);
GO

IF OBJECT_ID('mod.der_prestamo_saldo') IS NULL
CREATE TABLE mod.der_prestamo_saldo (
    contraparte   varchar(80)   NOT NULL,
    empresa       char(3)       NOT NULL,
    semana_id     char(8)       NOT NULL,
    rd_saldo      decimal(18,2) NOT NULL,            -- saldo neto FIFO, en dinero
    dias_mas_viejo int          NULL,
    ejecucion_id  bigint        NOT NULL,
    CONSTRAINT pk_der_prestamo_saldo PRIMARY KEY (contraparte, empresa, semana_id)
);
GO

/* ════════════════════════════════════════════════════════════════════════════
   aud · la bitacora. El estado se actualiza; los eventos solo se agregan.
   ════════════════════════════════════════════════════════════════════════════ */

IF OBJECT_ID('aud.regla') IS NULL
CREATE TABLE aud.regla (
    regla_id          char(4)      NOT NULL,          -- R00 .. R15
    version           int          NOT NULL,
    nombre            varchar(120) NOT NULL,
    severidad_base    char(1)      NOT NULL,          -- B bloqueante · A advertencia
    escalamiento      varchar(200) NULL,
    parametros        varchar(400) NULL,
    area_responsable  varchar(40)  NULL,
    sla_horas_habiles int          NULL,
    activa            bit          NOT NULL DEFAULT 1,
    CONSTRAINT pk_regla PRIMARY KEY (regla_id, version)
);
GO

IF OBJECT_ID('aud.ejecucion') IS NULL
CREATE TABLE aud.ejecucion (
    ejecucion_id    bigint IDENTITY(1,1) PRIMARY KEY,
    tipo            varchar(16)  NOT NULL,            -- nocturna · miercoles · precierre · corte · verificacion
    modo            varchar(16)  NOT NULL,            -- marcha_blanca: detecta y no bloquea
    semana_id       char(8)      NULL,
    extracciones    nvarchar(max) NULL,
    version_reglas  int          NULL,
    inicio_ts       datetime2(0) NOT NULL,
    fin_ts          datetime2(0) NULL,
    estado          varchar(12)  NOT NULL,
    error           varchar(500) NULL
);
GO

/* La huella es lo que hace que reejecutar ACTUALICE en vez de duplicar. */
IF OBJECT_ID('aud.hallazgo') IS NULL
CREATE TABLE aud.hallazgo (
    hallazgo_id          bigint IDENTITY(1,1) PRIMARY KEY,
    huella               char(64)      NOT NULL,
    codigo_citable       varchar(12)   NOT NULL,      -- H38-0012: lo que el personal escribe en la observacion
    regla_id             char(4)       NOT NULL,
    regla_version        int           NOT NULL,
    semana_hecho         char(8)       NULL,
    semana_detectada     char(8)       NULL,
    severidad_actual     char(1)       NOT NULL,
    estado               varchar(24)   NOT NULL,      -- Abierta · En investigacion · Cerrada · Justificada · Reabierta · Desaparecida
    es_heredado          bit           NOT NULL DEFAULT 0,
    arrastrado_desde     char(8)       NULL,
    empresa              char(3)       NULL,
    almacen_id           int           NULL,
    articulo_id          varchar(20)   NULL,
    documento_erp        varchar(30)   NULL,
    conteo_wms           varchar(40)   NULL,
    cantidad_esperada    decimal(18,4) NULL,
    cantidad_observada   decimal(18,4) NULL,
    diferencia           decimal(18,4) NULL,
    unidad               varchar(30)   NULL,
    rd_impacto           decimal(18,2) NULL,
    detectado_ts         datetime2(0)  NOT NULL,
    visto_ultima_vez_ts  datetime2(0)  NULL,
    vence_ts             datetime2(0)  NULL,          -- en horas HABILES, del calendario
    nivel_escalamiento   tinyint       NOT NULL DEFAULT 0,
    responsable          varchar(60)   NULL,
    area                 varchar(40)   NULL,
    causa_raiz           char(2)       NULL,          -- F1 .. F7
    resolucion           varchar(400)  NULL,
    documento_correctivo varchar(30)   NULL,
    evidencia_uri        varchar(400)  NULL,
    aprobacion_id        bigint        NULL,
    justificacion        varchar(400)  NULL,
    aprobado_por         varchar(60)   NULL,
    cerrado_por          varchar(60)   NULL,
    verificado_en        bigint        NULL,          -- la ejecucion que ya no lo detecto
    CONSTRAINT uq_hallazgo_huella UNIQUE (huella),
    CONSTRAINT uq_hallazgo_codigo UNIQUE (codigo_citable)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_hallazgo_abierto')
    CREATE INDEX ix_hallazgo_abierto ON aud.hallazgo (estado, severidad_actual, vence_ts);
GO

IF OBJECT_ID('aud.hallazgo_renglon') IS NULL
CREATE TABLE aud.hallazgo_renglon (
    renglon_id   bigint IDENTITY(1,1) PRIMARY KEY,
    hallazgo_id  bigint        NOT NULL,
    articulo_id  varchar(20)   NULL,
    cantidad_erp decimal(18,4) NULL,
    cantidad_wms decimal(18,4) NULL,
    diferencia   decimal(18,4) NULL,
    CONSTRAINT fk_renglon_hallazgo FOREIGN KEY (hallazgo_id) REFERENCES aud.hallazgo (hallazgo_id)
);
GO

/* Solo se agrega. La inmutabilidad la garantiza el permiso, no la buena voluntad. */
IF OBJECT_ID('aud.hallazgo_evento') IS NULL
CREATE TABLE aud.hallazgo_evento (
    evento_id      bigint IDENTITY(1,1) PRIMARY KEY,
    hallazgo_id    bigint       NOT NULL,
    ts             datetime2(0) NOT NULL,
    usuario        varchar(60)  NULL,
    accion         varchar(40)  NOT NULL,
    estado_antes   varchar(24)  NULL,
    estado_despues varchar(24)  NULL,
    detalle        varchar(400) NULL,
    CONSTRAINT fk_evento_hallazgo FOREIGN KEY (hallazgo_id) REFERENCES aud.hallazgo (hallazgo_id)
);
GO

IF OBJECT_ID('aud.notificacion') IS NULL
CREATE TABLE aud.notificacion (
    notificacion_id bigint IDENTITY(1,1) PRIMARY KEY,
    hallazgo_id     bigint       NOT NULL,
    canal           varchar(10)  NOT NULL,
    destinatario    varchar(120) NULL,
    motivo          varchar(12)  NOT NULL,            -- nace · escala · dictamen
    enviado_ts      datetime2(0) NULL,
    estado_envio    varchar(12)  NULL,
    CONSTRAINT fk_notif_hallazgo FOREIGN KEY (hallazgo_id) REFERENCES aud.hallazgo (hallazgo_id),
    CONSTRAINT uq_notif_motivo UNIQUE (hallazgo_id, motivo)   -- un aviso por motivo, nunca por reejecucion
);
GO

IF OBJECT_ID('aud.linea_base') IS NULL
CREATE TABLE aud.linea_base (
    fecha_arranque date          NOT NULL,
    regla_id       char(4)       NOT NULL,
    heredados      int           NOT NULL DEFAULT 0,
    rd_total       decimal(18,2) NULL,
    ejecucion_id   bigint        NULL,
    CONSTRAINT pk_linea_base PRIMARY KEY (fecha_arranque, regla_id)
);
GO

IF OBJECT_ID('aud.cierre_semana') IS NULL
CREATE TABLE aud.cierre_semana (
    semana_id              char(8)       NOT NULL PRIMARY KEY,
    inicio                 date          NOT NULL,
    fin                    date          NOT NULL,
    corte_ts               datetime2(0)  NULL,
    estado                 varchar(20)   NOT NULL,    -- Abierta · Precierre · Congelada · Limpio · Con excepciones · No cerrada · Reabierta
    foto_semana_id         char(8)       NULL,
    version_reglas         int           NULL,
    firma_analista         varchar(60)   NULL,
    firma_gerente          varchar(60)   NULL,
    aprobacion_excepciones varchar(200)  NULL,
    acta_pdf               varchar(400)  NULL,
    huella_acta            char(64)      NULL,
    reabierta_por          varchar(60)   NULL,
    reabierta_motivo       varchar(300)  NULL
);
GO

PRINT 'AuditoriaCierre: esquema listo.';
GO
