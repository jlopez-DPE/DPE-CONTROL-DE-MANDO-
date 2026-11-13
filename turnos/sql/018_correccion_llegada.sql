-- 018_correccion_llegada.sql - «Reabrir para corregir» deja constancia (05/11/2026, correcciones antes de la prueba con cinco teléfonos).
--   Al confirmar, el encargado ya vio lo esperado: si reabre el conteo de la llegada, ya no se cuenta a ciegas.
--   rec.reapertura: cada vez que se reabre: el motivo (de la lista), la nota (obligatoria con «otro»), quién y cuándo.
--   rec.linea_version: las cantidades de cada línea por versión. La 1 es el conteo original (a ciegas), guardada al reabrir por primera vez;
--             cada corrección después de ver lo esperado es una versión nueva con quién, cuándo y la reapertura que la permitió. Nunca se pisa.
--   rec.linea.corregida: la línea cambió después de ver lo esperado (la marca que ve el encargado y el expediente).
--   aud.correcciones: las versiones con su motivo, para Excel.

IF OBJECT_ID('[{p}rec].reapertura') IS NULL
CREATE TABLE [{p}rec].reapertura (
    reapertura_id  int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    rec_id         nvarchar(30) NOT NULL CONSTRAINT fk_{p}reapertura_rec REFERENCES [{p}rec].recepcion (rec_id),
    motivo         nvarchar(20) NOT NULL,                -- error_teclear, no_contado, aparecio_mas, otro
    nota           nvarchar(200) NOT NULL DEFAULT '',
    por            nvarchar(20) NOT NULL,
    en             datetimeoffset(0) NOT NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}reapertura_rec')
    CREATE INDEX ix_{p}reapertura_rec ON [{p}rec].reapertura (rec_id, reapertura_id);
GO

IF OBJECT_ID('[{p}rec].linea_version') IS NULL
CREATE TABLE [{p}rec].linea_version (
    version_id     int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    linea_id       nvarchar(36) NOT NULL CONSTRAINT fk_{p}linea_version_linea REFERENCES [{p}rec].linea (linea_id),
    rec_id         nvarchar(30) NOT NULL,
    version        int NOT NULL,
    recibido       float NULL,
    averiado       float NULL,
    origen         nvarchar(12) NOT NULL,                -- original | correccion
    reapertura_id  int NULL CONSTRAINT fk_{p}linea_version_reapertura REFERENCES [{p}rec].reapertura (reapertura_id),
    por            nvarchar(20) NULL,
    en             datetimeoffset(0) NULL,
    CONSTRAINT ux_{p}linea_version UNIQUE (linea_id, version)
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}linea_version_rec')
    CREATE INDEX ix_{p}linea_version_rec ON [{p}rec].linea_version (rec_id, linea_id, version);
GO

IF COL_LENGTH('[{p}rec].linea', 'corregida') IS NULL
    ALTER TABLE [{p}rec].linea ADD corregida bit NOT NULL CONSTRAINT df_{p}linea_corregida DEFAULT 0;
GO

IF OBJECT_ID('[{p}aud].correcciones', 'V') IS NOT NULL DROP VIEW [{p}aud].correcciones;
GO
CREATE VIEW [{p}aud].correcciones AS
SELECT v.version_id, v.rec_id, r.almacen, r.proveedor_nombre, l.linea_id, l.master_id, l.descripcion, l.umb, v.version, v.origen, v.recibido, v.averiado,
       v.por, v.en, a.reapertura_id, a.motivo, a.nota, a.por AS reabierta_por, a.en AS reabierta_en
FROM [{p}rec].linea_version v
JOIN [{p}rec].linea l ON l.linea_id = v.linea_id
JOIN [{p}rec].recepcion r ON r.rec_id = v.rec_id
LEFT JOIN [{p}rec].reapertura a ON a.reapertura_id = v.reapertura_id;
GO
