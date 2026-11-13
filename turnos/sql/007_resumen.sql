-- 007_resumen.sql - Corte 2, F6 (20/10/2026): el resumen diario y el correo con HTML propio.
-- Idempotente. {p} es el prefijo de esquema (vacío en la base real, p_<banco>_ en Recepcion_pruebas).

IF COL_LENGTH('[{p}av].aviso', 'html') IS NULL
    ALTER TABLE [{p}av].aviso ADD html nvarchar(max) NULL;
GO
