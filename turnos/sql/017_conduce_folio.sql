-- 017_conduce_folio.sql - El conduce de devolución lo decide el encargado (04/11/2026, plan-conduce-devolucion.md).
--   rec.folio: la secuencia de cada serie (DEV-101, DEV-202…): el último número dado; nunca vuelve a empezar.
--   rec.documento: folio (DEV-101-000123), único cuando existe; los conduces anteriores se quedan sin él.
--   rec.linea: devuelto (lo que volvió en el camión: ya restado de recibido, como la columna Q del WMS), devuelto_motivo
--             (el motivo de turnos/parametros/devoluciones.json) y devuelto_nota (la de «Otro»).
--   aud.lineas y aud.documentos: con las columnas nuevas.

IF OBJECT_ID('[{p}rec].folio') IS NULL
CREATE TABLE [{p}rec].folio (
    serie   nvarchar(20) NOT NULL PRIMARY KEY,          -- DEV-<almacén>
    ultimo  int NOT NULL
);
GO

IF COL_LENGTH('[{p}rec].documento', 'folio') IS NULL
    ALTER TABLE [{p}rec].documento ADD folio nvarchar(24) NULL;
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ux_{p}documento_folio')
    CREATE UNIQUE INDEX ux_{p}documento_folio ON [{p}rec].documento (folio) WHERE folio IS NOT NULL;
GO

IF COL_LENGTH('[{p}rec].linea', 'devuelto') IS NULL
    ALTER TABLE [{p}rec].linea ADD devuelto float NULL, devuelto_motivo nvarchar(60) NULL, devuelto_nota nvarchar(200) NULL;
GO

IF OBJECT_ID('[{p}aud].lineas', 'V') IS NOT NULL DROP VIEW [{p}aud].lineas;
GO
CREATE VIEW [{p}aud].lineas AS
SELECT l.linea_id, l.rec_id, r.almacen, r.proveedor_nombre, r.estado AS rec_estado, l.orden, l.master_id, l.descripcion, l.umb, l.esperado, l.vino, l.no_esperado,
       l.autorizacion, l.autorizado_por, l.autorizado_en, l.recibido, l.averiado, l.sobrante, l.sobrante_tipo, l.recibido_por, l.recibido_en, l.costo_oc, l.comentario,
       CASE WHEN l.recibido IS NULL OR l.no_esperado = 1 THEN NULL WHEN l.esperado - l.recibido > 0 THEN l.esperado - l.recibido ELSE 0 END AS falta,
       CASE WHEN l.costo_oc IS NULL OR l.recibido IS NULL OR l.no_esperado = 1 THEN NULL WHEN l.esperado - l.recibido > 0 THEN (l.esperado - l.recibido) * l.costo_oc ELSE 0 END AS falta_rd,
       CASE WHEN l.costo_oc IS NULL THEN NULL ELSE ISNULL(l.averiado, 0) * l.costo_oc END AS averiado_rd,
       STUFF((SELECT ', ' + o.orden_oc FROM [{p}rec].linea_oc o WHERE o.linea_id = l.linea_id ORDER BY o.fecha_oc, o.orden_oc FOR XML PATH('')), 1, 2, '') AS ocs,
       l.devuelto, l.devuelto_motivo, l.devuelto_nota
FROM [{p}rec].linea l JOIN [{p}rec].recepcion r ON r.rec_id = l.rec_id;
GO

IF OBJECT_ID('[{p}aud].documentos', 'V') IS NOT NULL DROP VIEW [{p}aud].documentos;
GO
CREATE VIEW [{p}aud].documentos AS
SELECT d.documento_id, d.rec_id, d.tipo, d.numero, d.lineas, d.nombre, d.mime, d.bytes, d.sha256, d.creado_por, d.creado_en, d.origen, d.folio
FROM [{p}rec].documento d;
GO
