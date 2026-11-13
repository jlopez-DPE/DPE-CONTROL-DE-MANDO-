-- 015_etapa5.sql - Etapa 5 (02/11/2026): el bot de recepción y la mini app por rol.
--   av.aviso: suena (disable_notification al revés) y adjuntos (JSON: fotos o documentos que van con el mensaje).
--             clase gana «borrado» (deleteMessage, o la edición gris si Telegram lo niega); estado gana «retirado»
--             (el mensaje ya no está en el chat: lo borró el borrado, el recordatorio que lo reemplazó o la edición).
--   rec.recepcion: la llegada en dos pasos: «Llegada contada» (el equipo terminó de contar) antes de «Recibida»
--             (un encargado confirmó). llegada_contada_en / llegada_contada_por.
--   rec.linea: costo_oc, el costo de la OC en el SIC al confirmar (para el RD$ de lo faltante y lo averiado del correo).
--   rec.documento: los documentos que emite el servicio (el conduce de devolución en PDF), por recepción.
--   id.enlace_expediente: el enlace de un solo uso al expediente de una recepción (para el bot de auditoría).

IF COL_LENGTH('[{p}av].aviso', 'suena') IS NULL
    ALTER TABLE [{p}av].aviso ADD suena bit NOT NULL CONSTRAINT df_{p}aviso_suena DEFAULT 1;
IF COL_LENGTH('[{p}av].aviso', 'adjuntos') IS NULL
    ALTER TABLE [{p}av].aviso ADD adjuntos nvarchar(max) NULL;
GO

IF COL_LENGTH('[{p}rec].recepcion', 'llegada_contada_en') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD llegada_contada_en datetimeoffset(0) NULL, llegada_contada_por nvarchar(20) NULL;
IF COL_LENGTH('[{p}rec].linea', 'costo_oc') IS NULL
    ALTER TABLE [{p}rec].linea ADD costo_oc float NULL;
GO

IF OBJECT_ID('[{p}rec].documento') IS NULL
CREATE TABLE [{p}rec].documento (
    documento_id nvarchar(36) NOT NULL PRIMARY KEY,
    rec_id       nvarchar(30) NOT NULL CONSTRAINT fk_{p}documento_rec REFERENCES [{p}rec].recepcion (rec_id),
    tipo         nvarchar(24) NOT NULL,                 -- conduce_devolucion
    numero       int NOT NULL,                          -- correlativo dentro de la REC (REC-… / n)
    lineas       nvarchar(max) NULL,                    -- JSON: [{master_id, descripcion, cantidad, umb, motivo}]
    nombre       nvarchar(120) NOT NULL,                -- nombre del archivo
    mime         nvarchar(60) NOT NULL,
    bytes        int NOT NULL,
    sha256       nvarchar(64) NOT NULL,
    datos        varbinary(max) NULL,
    creado_por   nvarchar(20) NOT NULL,
    creado_en    datetimeoffset(0) NOT NULL,
    origen       nvarchar(10) NOT NULL DEFAULT 'miniapp' -- miniapp, bot, wms, sistema
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}documento_rec')
    CREATE INDEX ix_{p}documento_rec ON [{p}rec].documento (rec_id, numero);
GO

IF OBJECT_ID('[{p}id].enlace_expediente') IS NULL
CREATE TABLE [{p}id].enlace_expediente (
    token_hash nvarchar(64) NOT NULL PRIMARY KEY,
    rec_id     nvarchar(30) NOT NULL,
    creado_por nvarchar(20) NOT NULL DEFAULT 'api',
    creado_en  datetimeoffset(0) NOT NULL,
    vence_en   datetimeoffset(0) NOT NULL,
    usado_en   datetimeoffset(0) NULL,
    usado_ip   nvarchar(60) NULL
);
GO
