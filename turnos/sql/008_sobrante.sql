-- 008_sobrante.sql - Corte 2, F7 (21/10/2026): lo que llega de más lo decide el almacén en la puerta.
-- sobrante_tipo: 'bonificacion' (entra, Compras la registra como oferta) o 'devuelto' (no se recibe, vuelve en el camión).
-- Idempotente. {p} es el prefijo de esquema (vacío en la base real, p_<banco>_ en Recepcion_pruebas).

IF COL_LENGTH('[{p}rec].linea', 'sobrante_tipo') IS NULL
    ALTER TABLE [{p}rec].linea ADD sobrante_tipo nvarchar(12) NULL;
GO
