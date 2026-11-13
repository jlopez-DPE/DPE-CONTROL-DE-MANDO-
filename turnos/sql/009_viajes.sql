-- 009_viajes.sql - Corte 3, C2 (28/10/2026): la OC con QR y el aviso «voy de camino» del chofer.
-- oc_enlace: el código aleatorio del QR de cada OC (lo pide el WMS al imprimirla; sin él la dirección da 404).
-- viaje: el aviso del chofer con su hora estimada de llegada (solo distancia y hora, nunca coordenadas);
--   estado: en_camino -> llego (el turno del QR de la puerta lo cumple) | vencido (cerró el día sin turno) | cancelado.
-- viaje_oc: las OC que trae ese viaje, con la mercancía esperada en ese momento.
-- Idempotente. {p} es el prefijo de esquema (vacío en la base real, p_<banco>_ en Recepcion_pruebas).

IF OBJECT_ID('[{p}turnos].oc_enlace', 'U') IS NULL
CREATE TABLE [{p}turnos].oc_enlace (
    orden_id      nvarchar(20) NOT NULL,
    almacen       nvarchar(10) NOT NULL,
    proveedor_id  nvarchar(20) NOT NULL DEFAULT '',
    codigo        nvarchar(16) NOT NULL,
    creado_en     datetimeoffset(0) NOT NULL,
    impreso_en    datetimeoffset(0) NULL,
    impreso_por   nvarchar(40) NOT NULL DEFAULT '',
    anulado_en    datetimeoffset(0) NULL,
    CONSTRAINT pk_{p}oc_enlace PRIMARY KEY (orden_id, almacen)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}oc_enlace_codigo')
    CREATE UNIQUE INDEX ix_{p}oc_enlace_codigo ON [{p}turnos].oc_enlace (codigo);
GO

IF OBJECT_ID('[{p}turnos].viaje', 'U') IS NULL
CREATE TABLE [{p}turnos].viaje (
    viaje_id           nvarchar(36) NOT NULL PRIMARY KEY,
    almacen            nvarchar(10) NOT NULL,
    proveedor_id       nvarchar(20) NOT NULL DEFAULT '',
    proveedor_nombre   nvarchar(160) NOT NULL DEFAULT '',
    fecha              nvarchar(10) NOT NULL,                 -- el día del aviso (del almacén)
    avisado_en         datetimeoffset(0) NOT NULL,
    distancia_km       float NULL,
    llegada_estimada   datetimeoffset(0) NULL,
    estimacion_fuente  nvarchar(12) NOT NULL DEFAULT 'ninguna', -- ubicacion | manual | ninguna
    estado             nvarchar(12) NOT NULL,                 -- en_camino | llego | vencido | cancelado
    turno_id           nvarchar(36) NULL,
    llego_en           datetimeoffset(0) NULL,
    vencido_en         datetimeoffset(0) NULL,
    cancelado_en       datetimeoffset(0) NULL,
    cancelado_por      nvarchar(20) NOT NULL DEFAULT '',
    huella             nvarchar(40) NOT NULL DEFAULT '',
    codigo_origen      nvarchar(16) NOT NULL DEFAULT ''       -- el código de la OC que escaneó
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}viaje_dia')
    CREATE INDEX ix_{p}viaje_dia ON [{p}turnos].viaje (almacen, fecha, estado);
GO

IF OBJECT_ID('[{p}turnos].viaje_oc', 'U') IS NULL
CREATE TABLE [{p}turnos].viaje_oc (
    viaje_id            nvarchar(36) NOT NULL,
    orden_id            nvarchar(20) NOT NULL,
    marcada_por_chofer  bit NOT NULL DEFAULT 1,
    productos           nvarchar(max) NULL,                   -- JSON: lo esperado de esa OC cuando avisó
    CONSTRAINT pk_{p}viaje_oc PRIMARY KEY (viaje_id, orden_id)
);
GO

IF COL_LENGTH('[{p}turnos].turnos', 'viaje_id') IS NULL
    ALTER TABLE [{p}turnos].turnos ADD viaje_id nvarchar(36) NULL;
GO
