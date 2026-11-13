-- 006_llegada.sql - La llegada (corte 2, F5; 19/10/2026): el conteo de llegada a ciegas vive en rec.linea (recibido,
-- averiado) y en rec.linea_oc.recibido; la entrega (completa, incompleta, con sobrante) y la decisión de Compras sobre
-- el sobrante en rec.entrega. La autorización de los no esperados ya tenía sus columnas en rec.linea (F2).

IF COL_LENGTH('[{p}rec].linea', 'sobrante') IS NULL
    ALTER TABLE [{p}rec].linea ADD sobrante float NULL, recibido_por nvarchar(20) NULL, recibido_en datetimeoffset(0) NULL;
GO
IF COL_LENGTH('[{p}rec].recepcion', 'llegada_iniciada_en') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD llegada_iniciada_en datetimeoffset(0) NULL, recibida_en datetimeoffset(0) NULL, recibida_por nvarchar(20) NULL;
GO

IF OBJECT_ID('[{p}rec].entrega') IS NULL
CREATE TABLE [{p}rec].entrega (
    rec_id            nvarchar(30) NOT NULL PRIMARY KEY CONSTRAINT fk_{p}entrega_rec REFERENCES [{p}rec].recepcion (rec_id),
    tipo              nvarchar(12) NOT NULL,                 -- completa, incompleta, sobrante
    declarada         nvarchar(12) NOT NULL DEFAULT '',      -- lo que marcó el encargado (coincide con tipo, o lo corrigió el servicio)
    nota              nvarchar(300) NOT NULL DEFAULT '',
    foto_conduce_id   nvarchar(36) NULL,
    faltantes         int NOT NULL DEFAULT 0,                -- renglones con recibido < esperado
    sobrantes         int NOT NULL DEFAULT 0,                -- renglones con recibido > esperado (retenidos)
    confirmada_por    nvarchar(20) NOT NULL,
    confirmada_en     datetimeoffset(0) NOT NULL,
    decision_compras  nvarchar(12) NULL,                     -- aceptar, devolver (solo con sobrante)
    decision_nota     nvarchar(300) NULL,
    decidido_por      nvarchar(20) NULL,
    decidido_en       datetimeoffset(0) NULL
);
GO
