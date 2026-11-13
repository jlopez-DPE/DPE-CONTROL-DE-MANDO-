-- 010_conteo_provisional.sql - El conteo provisional (corte 3, C3; 28/10/2026): nace del viaje avisado por el
-- chofer («voy de camino»), antes del turno y sin REC; se cuenta con las pantallas de siempre y, cuando nace la
-- REC del turno que cumplió el viaje, se confirma (pasa a ser el conteo 1 de la REC, con lo contado tal cual, si
-- el stock del SIC no cambió) o se descarta (stock cambió, viaje vencido o cancelado, no se había iniciado).
-- Un conteo provisional nunca viaja al WMS.

IF COL_LENGTH('[{p}rec].conteo', 'provisional') IS NULL
    ALTER TABLE [{p}rec].conteo ADD provisional bit NOT NULL CONSTRAINT df_{p}conteo_provisional DEFAULT 0;
IF COL_LENGTH('[{p}rec].conteo', 'viaje_id') IS NULL
    ALTER TABLE [{p}rec].conteo ADD viaje_id nvarchar(36) NULL;
IF COL_LENGTH('[{p}rec].conteo', 'proveedor_nombre') IS NULL
    ALTER TABLE [{p}rec].conteo ADD proveedor_nombre nvarchar(160) NULL;            -- solo el provisional (no tiene REC)
IF COL_LENGTH('[{p}rec].conteo', 'confirmado_en') IS NULL
    ALTER TABLE [{p}rec].conteo ADD confirmado_en datetimeoffset(0) NULL;
IF COL_LENGTH('[{p}rec].conteo', 'descartado_motivo') IS NULL
    ALTER TABLE [{p}rec].conteo ADD descartado_motivo nvarchar(200) NULL;
IF COL_LENGTH('[{p}rec].conteo', 'heredado_de') IS NULL
    ALTER TABLE [{p}rec].conteo ADD heredado_de nvarchar(30) NULL;                  -- en el conteo de la REC: el provisional que heredó
IF COL_LENGTH('[{p}rec].conteo', 'heredado_por') IS NULL
    ALTER TABLE [{p}rec].conteo ADD heredado_por nvarchar(30) NULL;                 -- en el provisional: el conteo de la REC que lo heredó
GO

-- El provisional no tiene REC: rec_id pasa a admitir NULL (la llave foránea se quita y se vuelve a poner).
IF EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = 'fk_{p}conteo_rec')
    ALTER TABLE [{p}rec].conteo DROP CONSTRAINT fk_{p}conteo_rec;
GO
ALTER TABLE [{p}rec].conteo ALTER COLUMN rec_id nvarchar(30) NULL;
GO
IF NOT EXISTS (SELECT 1 FROM sys.foreign_keys WHERE name = 'fk_{p}conteo_rec')
    ALTER TABLE [{p}rec].conteo ADD CONSTRAINT fk_{p}conteo_rec FOREIGN KEY (rec_id) REFERENCES [{p}rec].recepcion (rec_id);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}conteo_viaje')
    CREATE INDEX ix_{p}conteo_viaje ON [{p}rec].conteo (viaje_id) WHERE viaje_id IS NOT NULL;
GO
