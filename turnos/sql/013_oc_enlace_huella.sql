-- 013_oc_enlace_huella.sql - Corte 3 (29/10/2026): el QR de la OC lleva /oc/<número de OC>-<código al azar> y el servicio
-- guarda solo la huella SHA-256 del código (el WMS conserva la dirección en WMS_OC_Enlaces para reimprimir el mismo QR).
-- Los enlaces anteriores (/oc/<código>) dejan de valer: se borran y nacen de nuevo con el formato nuevo en la siguiente
-- sincronización de proveedores. revocado_en / revocado_por / revocaciones: cuando el código se filtró y nació otro.
-- Idempotente. {p} es el prefijo de esquema (vacío en la base real, p_<banco>_ en Recepcion_pruebas).

IF COL_LENGTH('[{p}turnos].oc_enlace', 'codigo_hash') IS NULL
BEGIN
    IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}oc_enlace_codigo')
        DROP INDEX ix_{p}oc_enlace_codigo ON [{p}turnos].oc_enlace;
    DELETE FROM [{p}turnos].oc_enlace;
    ALTER TABLE [{p}turnos].oc_enlace DROP COLUMN codigo;
    ALTER TABLE [{p}turnos].oc_enlace ADD codigo_hash nvarchar(64) NOT NULL DEFAULT '', revocado_en datetimeoffset(0) NULL,
                                          revocado_por nvarchar(40) NOT NULL DEFAULT '', revocaciones int NOT NULL DEFAULT 0;
END
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}oc_enlace_hash')
    CREATE UNIQUE INDEX ix_{p}oc_enlace_hash ON [{p}turnos].oc_enlace (codigo_hash);
GO
