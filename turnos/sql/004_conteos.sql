-- 004_conteos.sql - El conteo de existencia y los recuentos (corte 2, F3; 19/10/2026): el conteo con su
-- foto del SIC, las líneas contadas a ciegas y las diferencias (las menores se cierran solas; las demás
-- las decide F4). El conteo de existencia lleva el mismo ID que la REC; los recuentos RCT-yyyyMMdd-HHmm-NNN.

IF OBJECT_ID('[{p}rec].conteo') IS NULL
CREATE TABLE [{p}rec].conteo (
    conteo_id       nvarchar(30) NOT NULL PRIMARY KEY,         -- REC-… (existencia) o RCT-… (recuento)
    rec_id          nvarchar(30) NOT NULL CONSTRAINT fk_{p}conteo_rec REFERENCES [{p}rec].recepcion (rec_id),
    tipo            nvarchar(12) NOT NULL,                     -- existencia, recuento
    numero          int NOT NULL,                              -- 1 = existencia, 2 = primer recuento… (aquí vive el contador)
    padre_id        nvarchar(30) NULL,
    almacen         nvarchar(10) NOT NULL,
    estado          nvarchar(30) NOT NULL,                     -- Por tomar, Tomado, Iniciado, Finalizado, Con diferencia, Recontado, Cerrado con ajuste, En investigación, Cerrado, Cancelado
    asignado_a      nvarchar(20) NULL,
    tomado_en       datetimeoffset(0) NULL,
    iniciado_en     datetimeoffset(0) NULL,
    finalizado_en   datetimeoffset(0) NULL,
    cerrado_en      datetimeoffset(0) NULL,
    motivo_cierre   nvarchar(300) NULL,
    referencia_sic  nvarchar(60) NULL,
    cerrado_por     nvarchar(20) NULL,
    contado_por     nvarchar(20) NULL,                         -- quien finalizó (el recuento lo hace otra persona)
    creado_en       datetimeoffset(0) NOT NULL,
    creado_por      nvarchar(20) NOT NULL DEFAULT ''
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}conteo_rec')
    CREATE INDEX ix_{p}conteo_rec ON [{p}rec].conteo (rec_id, numero);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}conteo_almacen')
    CREATE INDEX ix_{p}conteo_almacen ON [{p}rec].conteo (almacen, estado);
GO

IF OBJECT_ID('[{p}rec].conteo_linea') IS NULL
CREATE TABLE [{p}rec].conteo_linea (
    conteo_id      nvarchar(30) NOT NULL CONSTRAINT fk_{p}conteo_linea_conteo REFERENCES [{p}rec].conteo (conteo_id),
    master_id      nvarchar(20) NOT NULL,
    detalle_id     nvarchar(36) NOT NULL,                      -- el DetalleID en el WMS: el linea_id de la REC, o uno nuevo en el recuento
    linea_id       nvarchar(36) NULL,
    orden          int NOT NULL DEFAULT 0,
    descripcion    nvarchar(200) NOT NULL DEFAULT '',
    umb            nvarchar(40) NOT NULL DEFAULT '',
    stock_foto     float NULL,                                 -- la foto del SIC al iniciar (una sola vez)
    costo_foto     float NULL,
    foto_en        datetimeoffset(0) NULL,
    contado_presentaciones nvarchar(max) NULL,                -- JSON [{articulo_id, factor, cantidad}]
    fisico_total   float NULL,                                 -- al master
    diferencia     float NULL,                                 -- físico − foto
    impacto_rd     float NULL,                                 -- diferencia × costo
    contado_por    nvarchar(20) NULL,
    contado_en     datetimeoffset(0) NULL,
    estado_linea   nvarchar(16) NOT NULL DEFAULT 'sin_contar', -- sin_contar, contada, cerrada, menor, a_recontar, persistente, ajuste, investigacion
    CONSTRAINT pk_{p}conteo_linea PRIMARY KEY (conteo_id, master_id)
);
GO

IF OBJECT_ID('[{p}rec].diferencia') IS NULL
CREATE TABLE [{p}rec].diferencia (
    dif_id        nvarchar(36) NOT NULL PRIMARY KEY,
    rec_id        nvarchar(30) NOT NULL,
    almacen       nvarchar(10) NOT NULL,
    master_id     nvarchar(20) NOT NULL,
    conteo_id     nvarchar(30) NOT NULL,                       -- el último conteo que la midió
    cantidad      float NOT NULL,
    impacto_rd    float NOT NULL,
    motivo_id     nvarchar(30) NULL,
    motivo_texto  nvarchar(300) NULL,
    salida        nvarchar(16) NULL,                           -- ajuste, investigacion
    estado        nvarchar(24) NOT NULL,                       -- Menor, Persistente, Ajuste propuesto, Ajuste aprobado, Ajuste rechazado, Ajustada, En investigación, Investigada, Vencida
    creada_en     datetimeoffset(0) NOT NULL,
    decidida_por  nvarchar(20) NULL,
    decidida_en   datetimeoffset(0) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}diferencia_master')
    CREATE INDEX ix_{p}diferencia_master ON [{p}rec].diferencia (almacen, master_id, creada_en);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}diferencia_rec')
    CREATE INDEX ix_{p}diferencia_rec ON [{p}rec].diferencia (rec_id, estado);
GO
