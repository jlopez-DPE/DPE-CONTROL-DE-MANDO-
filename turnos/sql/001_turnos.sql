-- 001_turnos.sql - El esquema del servicio de turnos en SQL Server (corte 2, F0; 16/10/2026).
-- Lo que estaba en SQLite, tabla por tabla y con los mismos nombres de columna.
-- {p} es el prefijo de esquema: vacio en la base real; p_<banco>_ en Recepcion_pruebas.
-- Las fechas y horas de estas tablas se conservan como texto ISO con zona (+/-04:00),
-- igual que en SQLite: el codigo y la pagina del chofer recortan y comparan esos textos.
-- Nivel de compatibilidad 120: sin JSON, sin STRING_AGG, sin CREATE OR ALTER.

IF SCHEMA_ID('{p}turnos') IS NULL EXEC('CREATE SCHEMA [{p}turnos]');
GO
IF SCHEMA_ID('{p}bit') IS NULL EXEC('CREATE SCHEMA [{p}bit]');
GO

IF OBJECT_ID('[{p}bit].version') IS NULL
CREATE TABLE [{p}bit].version (
    script   nvarchar(80) NOT NULL PRIMARY KEY,
    aplicado datetimeoffset(0) NOT NULL
);
GO

IF OBJECT_ID('[{p}turnos].meta') IS NULL
CREATE TABLE [{p}turnos].meta (
    clave nvarchar(50) NOT NULL PRIMARY KEY,
    valor nvarchar(400) NOT NULL
);
GO

IF OBJECT_ID('[{p}turnos].puertas') IS NULL
CREATE TABLE [{p}turnos].puertas (
    puerta  nvarchar(20) NOT NULL PRIMARY KEY,
    almacen nvarchar(10) NOT NULL,
    codigo  nvarchar(20) NOT NULL UNIQUE,
    activa  bit NOT NULL DEFAULT 1,
    creada  nvarchar(25) NOT NULL
);
GO

IF OBJECT_ID('[{p}turnos].contadores') IS NULL
CREATE TABLE [{p}turnos].contadores (
    puerta nvarchar(20) NOT NULL,
    fecha  nvarchar(10) NOT NULL,
    ultimo int NOT NULL,
    CONSTRAINT pk_{p}contadores PRIMARY KEY (puerta, fecha)
);
GO

IF OBJECT_ID('[{p}turnos].turnos') IS NULL
CREATE TABLE [{p}turnos].turnos (
    id                 nvarchar(36) NOT NULL PRIMARY KEY,
    envio_id           nvarchar(60) NOT NULL UNIQUE,
    puerta             nvarchar(20) NOT NULL,
    almacen            nvarchar(10) NOT NULL,
    fecha              nvarchar(10) NOT NULL,
    numero             int NOT NULL,
    llegada            nvarchar(25) NOT NULL,
    chofer             nvarchar(120) NOT NULL,
    placa              nvarchar(30) NOT NULL,
    placa_motivo       nvarchar(40) NOT NULL,
    placa_motivo_texto nvarchar(120) NOT NULL,
    factura            nvarchar(60) NOT NULL,
    ip_huella          nvarchar(40) NOT NULL,
    estado             nvarchar(12) NOT NULL DEFAULT 'nuevo',
    entregado_en       nvarchar(25) NULL,
    wms_id             nvarchar(60) NULL,
    fotos_completas_en nvarchar(25) NULL,
    creado             nvarchar(25) NOT NULL,
    -- corte 1.1
    proveedor_id       nvarchar(20) NOT NULL DEFAULT '',
    proveedor_nombre   nvarchar(160) NOT NULL DEFAULT '',
    empresa_texto      nvarchar(120) NOT NULL DEFAULT '',
    estado_cola        nvarchar(12) NOT NULL DEFAULT 'espera',
    hora_estimada      nvarchar(25) NULL,
    delante            int NULL,
    fuera_de_horario   bit NOT NULL DEFAULT 0,
    llamado_en         nvarchar(25) NULL,
    atencion_inicio    nvarchar(25) NULL,
    atencion_fin       nvarchar(25) NULL,
    salida             nvarchar(25) NULL,
    salida_origen      nvarchar(10) NOT NULL DEFAULT '',
    cancelado_por      nvarchar(10) NOT NULL DEFAULT '',
    actualizado        nvarchar(25) NULL,
    rec_lineas         int NULL,
    rec_unidades       float NULL,
    CONSTRAINT uq_{p}turnos_numero UNIQUE (puerta, fecha, numero)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}turnos_estado')
    CREATE INDEX ix_{p}turnos_estado ON [{p}turnos].turnos (estado, llegada);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}turnos_cola')
    CREATE INDEX ix_{p}turnos_cola ON [{p}turnos].turnos (almacen, fecha, estado_cola);
GO

IF OBJECT_ID('[{p}turnos].fotos') IS NULL
CREATE TABLE [{p}turnos].fotos (
    id       nvarchar(36) NOT NULL PRIMARY KEY,
    turno_id nvarchar(36) NOT NULL CONSTRAINT fk_{p}fotos_turno REFERENCES [{p}turnos].turnos (id),
    orden    int NOT NULL,
    tipo     nvarchar(40) NOT NULL,
    bytes    int NOT NULL,
    sha256   nvarchar(64) NOT NULL,
    datos    varbinary(max) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}fotos_turno')
    CREATE INDEX ix_{p}fotos_turno ON [{p}turnos].fotos (turno_id, orden);
GO

IF OBJECT_ID('[{p}turnos].intentos') IS NULL
CREATE TABLE [{p}turnos].intentos (
    huella nvarchar(40) NOT NULL,
    tipo   nvarchar(20) NOT NULL,
    ts     float NOT NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}intentos')
    CREATE INDEX ix_{p}intentos ON [{p}turnos].intentos (huella, tipo, ts);
GO

IF OBJECT_ID('[{p}turnos].eventos') IS NULL
CREATE TABLE [{p}turnos].eventos (
    id       int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    turno_id nvarchar(36) NOT NULL CONSTRAINT fk_{p}eventos_turno REFERENCES [{p}turnos].turnos (id),
    tipo     nvarchar(20) NOT NULL,
    hora     nvarchar(25) NOT NULL,
    usuario  nvarchar(60) NOT NULL DEFAULT '',
    wms_id   nvarchar(60) NULL,
    origen   nvarchar(12) NOT NULL,
    recibido nvarchar(25) NOT NULL,
    CONSTRAINT uq_{p}eventos UNIQUE (turno_id, tipo, hora)
);
GO

IF OBJECT_ID('[{p}turnos].cambios') IS NULL
CREATE TABLE [{p}turnos].cambios (
    seq      int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    turno_id nvarchar(36) NOT NULL,
    tipo     nvarchar(20) NOT NULL,
    hora     nvarchar(25) NOT NULL,
    creado   nvarchar(25) NOT NULL
);
GO

IF OBJECT_ID('[{p}turnos].intentos_turno') IS NULL
CREATE TABLE [{p}turnos].intentos_turno (
    id            nvarchar(36) NOT NULL PRIMARY KEY,
    puerta        nvarchar(20) NOT NULL,
    almacen       nvarchar(10) NOT NULL,
    momento       nvarchar(25) NOT NULL,
    hora_estimada nvarchar(25) NULL,
    empresa_texto nvarchar(120) NOT NULL DEFAULT '',
    proveedor_id  nvarchar(20) NOT NULL DEFAULT '',
    motivo        nvarchar(40) NOT NULL,
    turno_id      nvarchar(36) NULL
);
GO

IF OBJECT_ID('[{p}turnos].pantallas') IS NULL
CREATE TABLE [{p}turnos].pantallas (
    almacen nvarchar(10) NOT NULL PRIMARY KEY,
    codigo  nvarchar(20) NOT NULL UNIQUE,
    activa  bit NOT NULL DEFAULT 1,
    creada  nvarchar(25) NOT NULL
);
GO

IF OBJECT_ID('[{p}turnos].proveedores_almacen') IS NULL
CREATE TABLE [{p}turnos].proveedores_almacen (
    almacen      nvarchar(10) NOT NULL,
    proveedor_id nvarchar(20) NOT NULL,
    nombre       nvarchar(160) NOT NULL,
    nombre_busca nvarchar(160) NOT NULL,
    ocs          int NOT NULL DEFAULT 0,
    lineas       int NOT NULL DEFAULT 0,
    unidades     float NOT NULL DEFAULT 0,
    esperadas    nvarchar(max) NULL,
    generado     nvarchar(25) NOT NULL,
    CONSTRAINT pk_{p}proveedores_almacen PRIMARY KEY (almacen, proveedor_id)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}proveedores_busca')
    CREATE INDEX ix_{p}proveedores_busca ON [{p}turnos].proveedores_almacen (almacen, nombre_busca);
GO

IF OBJECT_ID('[{p}turnos].aperturas_reales') IS NULL
CREATE TABLE [{p}turnos].aperturas_reales (
    almacen        nvarchar(10) NOT NULL,
    fecha          nvarchar(10) NOT NULL,
    primer_atender nvarchar(25) NOT NULL,
    turno_id       nvarchar(36) NULL,
    CONSTRAINT pk_{p}aperturas_reales PRIMARY KEY (almacen, fecha)
);
GO
