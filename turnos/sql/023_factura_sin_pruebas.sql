-- 023_factura_sin_pruebas.sql - Una factura de prueba no bloquea una real (decisión del usuario, 10/11/2026).
--   La factura única de la REC (clave_factura: RNC|documento o DPE:proveedor|documento) no cuenta las RECs marcadas como
--   prueba (es_prueba = 1, la 022). Un camión de verdad con la misma factura que una REC de prueba entra sin rechazo y sin
--   R16. Entre RECs de verdad sigue siendo única. La consulta del servicio (repositorio_rec.crear y existe_clave) dice lo mismo.
IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ux_{p}recepcion_factura' AND object_id = OBJECT_ID('[{p}rec].recepcion'))
    DROP INDEX ux_{p}recepcion_factura ON [{p}rec].recepcion;
GO
CREATE UNIQUE INDEX ux_{p}recepcion_factura ON [{p}rec].recepcion (clave_factura)
    WHERE estado <> 'Cancelada' AND clave_factura <> '' AND es_prueba = 0;
GO
