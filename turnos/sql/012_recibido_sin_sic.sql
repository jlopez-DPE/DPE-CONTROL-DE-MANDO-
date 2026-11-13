-- 012_recibido_sin_sic.sql - Corte 3 (29/10/2026): el teórico del recuento es la foto del SIC al iniciar el recuento más lo
-- recibido por REC del servicio cuya entrada todavía no está ligada en el SIC (está en el estante y el SIC no lo sabe).
-- Se guarda por línea, junto con la foto, con el detalle (REC, cantidad, fecha) para la evidencia.
-- Idempotente. {p} es el prefijo de esquema (vacío en la base real, p_<banco>_ en Recepcion_pruebas).

IF COL_LENGTH('[{p}rec].conteo_linea', 'recibido_sin_sic') IS NULL
    ALTER TABLE [{p}rec].conteo_linea ADD recibido_sin_sic float NULL, sin_sic_detalle nvarchar(max) NULL;
GO
