/*
  Etapa 1 · Consultas del levantamiento de recepción y de los tiempos por proveedor
  ---------------------------------------------------------------------------
  Todas son SELECT. Compatibles con SQL Server 2014 y con el servicio SOAP:
  sin CTE, sin comentarios de doble guion, sin STRING_AGG ni TRIM.
  Las del SIC se corren de a una, con WITH (NOLOCK), acotadas por fecha y con
  un tiempo límite de 60 s en la conexión de solo lectura (src/sic.py).

  Fechas: siempre como literal 'YYYYMMDD' ('20250901'). Con columnas datetime
  y una sesión en español, '20250901' se puede leer como 9 de enero.

  Estado:
    Visto bueno del 13/10/2026 con orden fijo: Q1 primero (se muestra el
    resultado antes de seguir); Q1d solo si Q1c encuentra disparadores; Q0
    antes de Q5; Q2, Q3 y Q4 después de revisar Q1.
    Q1a, Q1b y Q1c ejecutadas el 13/10/2026: 278, 57 y 7 filas, menos de 2 s
    cada una. Q1c no encontró disparadores, así que Q1d no se corrió. Las
    definiciones de los valores por omisión vinieron vacías (NULL): la cuenta
    no tiene permiso para verlas.
    L1 a L3 (base local del cierre, no el SIC): ejecutadas el 12/10/2026.
  La copia del WMS que se usa es la instantánea que el WMS deja en Drive
  (archivo JSON comprimido; se lee con Python, no con SQL).
*/


/* =========================================================================
   Q1 · Metadatos: columnas, bitácoras y disparadores de las tablas de compra
   Sin filas de datos. Sirve para el mapeo de B1 y para saber qué guarda
   el SIC cuando Compras re-guarda una OC.
   ========================================================================= */

/* Q1a · Columnas de cabecera y líneas de OC, entradas y proveedores, en las dos bases */
SELECT 'DPE' AS Base, c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, c.ORDINAL_POSITION
FROM dbSICdPlasticosEdison2020.INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_NAME IN ('TsupOrdenesCompras', 'TsupOrdenesComprasDetalle', 'TsupRecepcionMercancias',
                       'TsupRecepcionMercanciasDetalle', 'TsupProveedores')
UNION ALL
SELECT 'OPT', c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, c.ORDINAL_POSITION
FROM dbSICOptimar.INFORMATION_SCHEMA.COLUMNS c
WHERE c.TABLE_NAME IN ('TsupOrdenesCompras', 'TsupOrdenesComprasDetalle', 'TsupRecepcionMercancias',
                       'TsupRecepcionMercanciasDetalle', 'TsupProveedores')
ORDER BY 1, 2, 6;

/* Q1b · ¿Existe alguna tabla de bitácora o historial que registre cambios de OC? Solo nombres. */
SELECT 'DPE' AS Base, t.TABLE_NAME
FROM dbSICdPlasticosEdison2020.INFORMATION_SCHEMA.TABLES t
WHERE t.TABLE_NAME LIKE '%Bitac%' OR t.TABLE_NAME LIKE '%Audit%' OR t.TABLE_NAME LIKE '%Hist%'
   OR t.TABLE_NAME LIKE '%Log%' OR t.TABLE_NAME LIKE 'TsupOrden%'
UNION ALL
SELECT 'OPT', t.TABLE_NAME
FROM dbSICOptimar.INFORMATION_SCHEMA.TABLES t
WHERE t.TABLE_NAME LIKE '%Bitac%' OR t.TABLE_NAME LIKE '%Audit%' OR t.TABLE_NAME LIKE '%Hist%'
   OR t.TABLE_NAME LIKE '%Log%' OR t.TABLE_NAME LIKE 'TsupOrden%'
ORDER BY 1, 2;

/* Q1c · Disparadores y valores por omisión de la cabecera y las líneas de OC (DPE):
   dicen si MODIFICADO o FechaInicio los pone el motor o la aplicación. */
SELECT 'TRIGGER' AS Tipo, OBJECT_NAME(tr.parent_id, DB_ID('dbSICdPlasticosEdison2020')) AS Tabla, tr.name AS Nombre,
       CAST(tr.is_disabled AS int) AS Desactivado, NULL AS Columna, NULL AS Definicion
FROM dbSICdPlasticosEdison2020.sys.triggers tr
WHERE tr.parent_id IN (OBJECT_ID('dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras'),
                       OBJECT_ID('dbSICdPlasticosEdison2020.dbo.TsupOrdenesComprasDetalle'))
UNION ALL
SELECT 'DEFAULT', OBJECT_NAME(dc.parent_object_id, DB_ID('dbSICdPlasticosEdison2020')), dc.name, NULL, col.name, dc.definition
FROM dbSICdPlasticosEdison2020.sys.default_constraints dc
JOIN dbSICdPlasticosEdison2020.sys.columns col ON col.object_id = dc.parent_object_id AND col.column_id = dc.parent_column_id
WHERE dc.parent_object_id IN (OBJECT_ID('dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras'),
                              OBJECT_ID('dbSICdPlasticosEdison2020.dbo.TsupOrdenesComprasDetalle'));

/* Q1d · Solo si Q1c encuentra disparadores: su definición, de la misma base */
SELECT OBJECT_NAME(tr.parent_id, DB_ID('dbSICdPlasticosEdison2020')) AS Tabla, tr.name AS Disparador, m.definition AS Definicion
FROM dbSICdPlasticosEdison2020.sys.triggers tr
JOIN dbSICdPlasticosEdison2020.sys.sql_modules m ON m.object_id = tr.object_id
WHERE tr.parent_id IN (OBJECT_ID('dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras'),
                       OBJECT_ID('dbSICdPlasticosEdison2020.dbo.TsupOrdenesComprasDetalle'));


/* =========================================================================
   Q0 · Valores reales del estado de la cabecera de OC, por base
   Se corre antes de Q5: Q5 usa estos valores en vez de suponer 'Abierta'.
   ========================================================================= */
SELECT 'DPE' AS Base, oc.Estado, COUNT(*) AS OC
FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras oc WITH (NOLOCK)
GROUP BY oc.Estado
UNION ALL
SELECT 'OPT', oc.Estado, COUNT(*)
FROM dbSICOptimar.dbo.TsupOrdenesCompras oc WITH (NOLOCK)
GROUP BY oc.Estado
ORDER BY 1, 3 DESC;


/* =========================================================================
   Q2 · Cabeceras de OC de los últimos 13 meses (DPE)
   Todas las columnas de la cabecera más el largo de la observación con y sin
   espacios finales (LEN los ignora, DATALENGTH no). Incluye las OC viejas
   cuyas líneas tienen FechaInicio reciente: así se ven las re-guardadas.
   Volumen esperado: unos pocos miles de filas.
   ========================================================================= */
SELECT oc.*, LEN(oc.Observacion) AS ObsLargo, DATALENGTH(oc.Observacion) AS ObsBytes
FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras oc WITH (NOLOCK)
WHERE oc.Fecha >= '20250901'
   OR oc.OrdenID IN (SELECT d.OrdenID FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK)
                     WHERE d.FechaInicio >= '20250901')
ORDER BY oc.OrdenID;


/* =========================================================================
   Q3 · Líneas de OC resumidas por OC (DPE), mismo universo que Q2
   Lo que dice si una OC se re-guardó: FechaInicio de las líneas contra la
   fecha de la cabecera, MODIFICADO de las líneas y RowID fuera de secuencia.
   ========================================================================= */
SELECT d.OrdenID, COUNT(*) AS Lineas,
       MIN(d.RowID) AS RowIdMin, MAX(d.RowID) AS RowIdMax, MIN(d.Registro) AS RegMin, MAX(d.Registro) AS RegMax,
       MIN(d.FechaInicio) AS FechaInicioMin, MAX(d.FechaInicio) AS FechaInicioMax,
       MIN(d.FechaFin) AS FechaFinMin, MAX(d.FechaFin) AS FechaFinMax,
       MIN(d.MODIFICADO) AS ModificadoMin, MAX(d.MODIFICADO) AS ModificadoMax,
       MIN(d.SucursalID) AS SucursalMin, MAX(d.SucursalID) AS SucursalMax,
       SUM(d.Cantidad) AS Cantidad, SUM(ISNULL(d.CantidadOferta, 0)) AS Oferta
FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK)
WHERE d.OrdenID IN (SELECT oc.OrdenID FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras oc WITH (NOLOCK)
                    WHERE oc.Fecha >= '20250901')
   OR d.FechaInicio >= '20250901'
GROUP BY d.OrdenID
ORDER BY d.OrdenID;


/* =========================================================================
   Q4 · Lo mismo para Optimar (dbSICOptimar): Q2 y Q3
   El WMS no lee estas OC (solo consulta la base DPE); se piden para saber si
   existen y cuántas son, y medirlas por la entrada del SIC si las hay.
   ========================================================================= */
SELECT oc.*, LEN(oc.Observacion) AS ObsLargo, DATALENGTH(oc.Observacion) AS ObsBytes
FROM dbSICOptimar.dbo.TsupOrdenesCompras oc WITH (NOLOCK)
WHERE oc.Fecha >= '20250901'
   OR oc.OrdenID IN (SELECT d.OrdenID FROM dbSICOptimar.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK)
                     WHERE d.FechaInicio >= '20250901')
ORDER BY oc.OrdenID;

SELECT d.OrdenID, COUNT(*) AS Lineas,
       MIN(d.RowID) AS RowIdMin, MAX(d.RowID) AS RowIdMax, MIN(d.Registro) AS RegMin, MAX(d.Registro) AS RegMax,
       MIN(d.FechaInicio) AS FechaInicioMin, MAX(d.FechaInicio) AS FechaInicioMax,
       MIN(d.FechaFin) AS FechaFinMin, MAX(d.FechaFin) AS FechaFinMax,
       MIN(d.MODIFICADO) AS ModificadoMin, MAX(d.MODIFICADO) AS ModificadoMax,
       MIN(d.SucursalID) AS SucursalMin, MAX(d.SucursalID) AS SucursalMax,
       SUM(d.Cantidad) AS Cantidad, SUM(ISNULL(d.CantidadOferta, 0)) AS Oferta
FROM dbSICOptimar.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK)
WHERE d.OrdenID IN (SELECT oc.OrdenID FROM dbSICOptimar.dbo.TsupOrdenesCompras oc WITH (NOLOCK)
                    WHERE oc.Fecha >= '20250901')
   OR d.FechaInicio >= '20250901'
GROUP BY d.OrdenID
ORDER BY d.OrdenID;


/* =========================================================================
   Q5 · Foto de las OC abiertas con más de 25 días (DPE), línea por línea
   Para el archivo foto_oc_abiertas.csv: cuando Compras re-guarde una, se
   compara el antes y el después campo por campo. «Más de 25 días» se mide
   por la cabecera o por la línea, lo que sea más viejo.
   El estado 'Abierta' se reemplaza por el o los valores abiertos que dé Q0.
   ========================================================================= */
SELECT oc.OrdenID, oc.Fecha AS FechaCabecera, oc.Estado, oc.ProveedorID, oc.ReferenciaID,
       LEN(oc.Observacion) AS ObsLargo, DATALENGTH(oc.Observacion) AS ObsBytes,
       d.RowID, d.Registro, d.ArticuloID, d.Cantidad, d.CantidadOferta, d.SucursalID,
       d.FechaInicio, d.FechaFin, d.MODIFICADO AS ModificadoLinea
FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras oc WITH (NOLOCK)
JOIN dbSICdPlasticosEdison2020.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK) ON d.OrdenID = oc.OrdenID
WHERE oc.Estado = 'Abierta'
  AND oc.Fecha >= '20250901'
  AND (oc.Fecha <= DATEADD(day, -25, GETDATE()) OR d.FechaInicio <= DATEADD(day, -25, GETDATE()))
ORDER BY oc.OrdenID, d.Registro;


/* =========================================================================
   L · Consultas a la base LOCAL del cierre (SQL Server de la PC, no el SIC)
   Ya ejecutadas el 12/10/2026. La base es una copia: mod.fct_recepcion_erp
   se recarga completa desde el SIC en cada vuelta (cargar.py --recepciones).
   ========================================================================= */

/* L1 · Columnas de las copias locales de entradas de compra y recepciones del WMS */
SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, ORDINAL_POSITION
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'mod' AND TABLE_NAME IN ('fct_recepcion_erp', 'fct_recepcion_wms')
ORDER BY TABLE_NAME, ORDINAL_POSITION;

/* L2 · Cobertura de la copia de entradas de compra, por empresa */
SELECT empresa, COUNT(*) AS renglones, COUNT(DISTINCT recepcion_id) AS entradas, MIN(fecha) AS desde, MAX(fecha) AS hasta,
       SUM(CASE WHEN ISNULL(orden_id, '') NOT IN ('', '0') THEN 1 ELSE 0 END) AS renglones_con_orden
FROM mod.fct_recepcion_erp
GROUP BY empresa;

/* L3 · Cobertura de las recepciones del WMS en la base */
SELECT COUNT(*) AS tareas, MIN(fecha) AS desde, MAX(fecha) AS hasta
FROM mod.fct_recepcion_wms;
