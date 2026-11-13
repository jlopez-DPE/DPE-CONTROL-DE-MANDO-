-- 003_recepcion.sql - La recepcion como proceso del servicio (corte 2, F2; 19/10/2026): la REC con sus
-- lineas y sus OC, las fotos nuevas, las REC manuales abiertas del WMS (para lo pendiente por las dos
-- vias), la secuencia de IDs REC-/RCT- y los cambios que viajan al WMS (esquema copia).
-- Los conteos, las diferencias y la entrega llegan en F3-F5 con sus propios scripts.

IF SCHEMA_ID('{p}rec') IS NULL EXEC('CREATE SCHEMA [{p}rec]');
GO
IF SCHEMA_ID('{p}copia') IS NULL EXEC('CREATE SCHEMA [{p}copia]');
GO

IF OBJECT_ID('[{p}rec].secuencia_id') IS NULL
CREATE TABLE [{p}rec].secuencia_id (
    prefijo nvarchar(4) NOT NULL,                      -- REC, RCT
    minuto  nvarchar(13) NOT NULL,                     -- yyyyMMdd-HHmm
    ultimo  int NOT NULL,
    CONSTRAINT pk_{p}secuencia_id PRIMARY KEY (prefijo, minuto)
);
GO

IF OBJECT_ID('[{p}rec].recepcion') IS NULL
CREATE TABLE [{p}rec].recepcion (
    rec_id            nvarchar(30) NOT NULL PRIMARY KEY,   -- REC-yyyyMMdd-HHmm-NNN, el mismo formato del WMS
    turno_id          nvarchar(36) NULL,
    almacen           nvarchar(10) NOT NULL,
    proveedor_id      nvarchar(20) NOT NULL DEFAULT '',
    proveedor_nombre  nvarchar(160) NOT NULL DEFAULT '',
    proveedor_rnc     nvarchar(30) NOT NULL DEFAULT '',
    factura           nvarchar(60) NOT NULL DEFAULT '',
    clave_factura     nvarchar(90) NOT NULL DEFAULT '',   -- RNC|documento o DPE:proveedor|documento
    estado            nvarchar(30) NOT NULL,              -- Creada, Existencia pendiente, ..., Recibida, Cancelada
    referencia        nvarchar(160) NOT NULL,             -- REC - <proveedor> - dd/MM (el cierre parte este texto)
    creada_en         datetimeoffset(0) NOT NULL,
    creada_por        nvarchar(20) NOT NULL,              -- UsuarioID del WMS que la creo
    encargado_id      nvarchar(20) NOT NULL DEFAULT '',
    placa             nvarchar(30) NOT NULL DEFAULT '',
    placa_motivo      nvarchar(40) NOT NULL DEFAULT '',
    chofer            nvarchar(120) NOT NULL DEFAULT '',
    hora_llegada      datetimeoffset(0) NULL,
    hora_salida       datetimeoffset(0) NULL,
    salida_origen     nvarchar(10) NOT NULL DEFAULT '',
    cerrada_en        datetimeoffset(0) NULL,
    cancelada_motivo  nvarchar(200) NULL,
    cancelada_por     nvarchar(20) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ux_{p}recepcion_factura')
    CREATE UNIQUE INDEX ux_{p}recepcion_factura ON [{p}rec].recepcion (clave_factura) WHERE estado <> 'Cancelada' AND clave_factura <> '';
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}recepcion_almacen')
    CREATE INDEX ix_{p}recepcion_almacen ON [{p}rec].recepcion (almacen, estado);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}recepcion_turno')
    CREATE INDEX ix_{p}recepcion_turno ON [{p}rec].recepcion (turno_id);
GO

IF OBJECT_ID('[{p}rec].linea') IS NULL
CREATE TABLE [{p}rec].linea (
    linea_id       nvarchar(36) NOT NULL PRIMARY KEY,    -- es el DetalleID de la copia al WMS
    rec_id         nvarchar(30) NOT NULL CONSTRAINT fk_{p}linea_rec REFERENCES [{p}rec].recepcion (rec_id),
    orden          int NOT NULL,
    master_id      nvarchar(20) NOT NULL,
    descripcion    nvarchar(200) NOT NULL DEFAULT '',
    umb            nvarchar(40) NOT NULL DEFAULT '',
    esperado       float NOT NULL DEFAULT 0,            -- lo pendiente de las OC (suma de linea_oc.esperado)
    vino           bit NOT NULL DEFAULT 1,              -- marcado como que lo trae la factura
    no_esperado    bit NOT NULL DEFAULT 0,
    autorizacion   nvarchar(12) NOT NULL DEFAULT '',    -- no esperados: pendiente, autorizado, rechazado
    autorizado_por nvarchar(20) NULL,
    autorizado_en  datetimeoffset(0) NULL,
    recibido       float NULL,                          -- conteo de llegada (F5)
    averiado       float NULL,
    comentario     nvarchar(200) NOT NULL DEFAULT ''
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}linea_rec')
    CREATE INDEX ix_{p}linea_rec ON [{p}rec].linea (rec_id, orden);
GO

IF OBJECT_ID('[{p}rec].linea_oc') IS NULL
CREATE TABLE [{p}rec].linea_oc (
    linea_id      nvarchar(36) NOT NULL CONSTRAINT fk_{p}linea_oc_linea REFERENCES [{p}rec].linea (linea_id),
    orden_oc      nvarchar(30) NOT NULL,
    fecha_oc      nvarchar(10) NOT NULL DEFAULT '',
    pendiente_sic float NOT NULL DEFAULT 0,
    esperado      float NOT NULL DEFAULT 0,             -- lo asignado a esta OC, de la mas vieja a la mas nueva
    recibido      float NULL,
    CONSTRAINT pk_{p}linea_oc PRIMARY KEY (linea_id, orden_oc)
);
GO

IF OBJECT_ID('[{p}rec].foto') IS NULL
CREATE TABLE [{p}rec].foto (
    foto_id       nvarchar(36) NOT NULL PRIMARY KEY,
    rec_id        nvarchar(30) NOT NULL CONSTRAINT fk_{p}foto_rec REFERENCES [{p}rec].recepcion (rec_id),
    uso           nvarchar(12) NOT NULL,                 -- factura, averia, conduce, otro
    linea_id      nvarchar(36) NULL,
    tipo          nvarchar(40) NOT NULL,
    bytes         int NOT NULL,
    sha256        nvarchar(64) NOT NULL,
    datos         varbinary(max) NULL,
    subida_por    nvarchar(20) NOT NULL,
    subida_en     datetimeoffset(0) NOT NULL,
    url_wms       nvarchar(400) NULL
);
GO

IF OBJECT_ID('[{p}rec].rec_wms_abierta') IS NULL
CREATE TABLE [{p}rec].rec_wms_abierta (
    conteo_id        nvarchar(30) NOT NULL PRIMARY KEY,  -- la REC manual del WMS, no exportada
    almacen          nvarchar(10) NOT NULL,
    estado           nvarchar(40) NOT NULL DEFAULT '',
    entrada_erp      bit NOT NULL DEFAULT 0,
    estado_logistica nvarchar(40) NOT NULL DEFAULT '',
    lineas           nvarchar(max) NOT NULL,             -- JSON [{masterId, esperado, recibido, ordenes:[{orden, cantidad}]}]
    recibido_en      datetimeoffset(0) NOT NULL
);
GO

IF OBJECT_ID('[{p}copia].cambio') IS NULL
CREATE TABLE [{p}copia].cambio (
    seq         int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    tipo        nvarchar(30) NOT NULL,                   -- rec.crear, turno.estado, ...
    rec_id      nvarchar(30) NULL,
    turno_id    nvarchar(36) NULL,
    almacen     nvarchar(10) NOT NULL DEFAULT '',
    datos       nvarchar(max) NOT NULL,                  -- JSON con los valores completos de las celdas que toca
    creado_en   datetimeoffset(0) NOT NULL,
    aplicado_en datetimeoffset(0) NULL,
    aplicado_por nvarchar(10) NULL                       -- wms (HTTP), drive (puente)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}cambio_pendiente')
    CREATE INDEX ix_{p}cambio_pendiente ON [{p}copia].cambio (aplicado_en, seq);
GO

-- Quién tiene el turno (la mini app exige que la REC la cree quien lo atiende, como AtendidoPor en el WMS).
IF COL_LENGTH('[{p}turnos].turnos', 'atendido_por') IS NULL
    ALTER TABLE [{p}turnos].turnos ADD atendido_por nvarchar(20) NOT NULL DEFAULT '';
GO
