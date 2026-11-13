-- 011_entrada_erp.sql - La entrada del ERP ligada a la REC (corte 3, C4; 28/10/2026): cuando Compras registra la
-- recepción de compra en el SIC con el id de la REC en Referencia (o, si lo olvida, por la OC cuando la coincidencia
-- es única), el servicio la liga, termina la reserva de la OC (ajuste 8) y manda la copia rec.entrada_erp al WMS.
-- Si pasan N días hábiles sin ligarse, Compras recibe la tarea (entrada_erp = avisada). El viaje que cumplió el turno
-- queda en la REC (viaje_id).

IF COL_LENGTH('[{p}rec].recepcion', 'viaje_id') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD viaje_id nvarchar(36) NULL;
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_erp') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_erp nvarchar(12) NOT NULL CONSTRAINT df_{p}recepcion_entrada_erp DEFAULT 'pendiente';   -- pendiente, avisada, ligada
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_erp_id') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_erp_id int NULL;                   -- RecepcionID del SIC
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_erp_base') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_erp_base nvarchar(8) NULL;        -- DPE u OPT
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_erp_fecha') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_erp_fecha date NULL;
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_erp_factura') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_erp_factura nvarchar(25) NULL;
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_erp_fuente') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_erp_fuente nvarchar(12) NULL;     -- referencia u oc
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_erp_en') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_erp_en datetimeoffset(0) NULL;
IF COL_LENGTH('[{p}rec].recepcion', 'entrada_avisada_en') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD entrada_avisada_en datetimeoffset(0) NULL;
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}recepcion_entrada')
    CREATE INDEX ix_{p}recepcion_entrada ON [{p}rec].recepcion (estado, entrada_erp);
GO
