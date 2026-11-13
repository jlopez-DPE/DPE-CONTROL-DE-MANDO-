/* ============================================================================
   AUDITORÍA DE PACKING LIST  ·  con la capa de sobreventa
   ----------------------------------------------------------------------------
   Todo lo que hoy hace el WMS, en un solo script: el reporte de packing
   (pedido / cargado / facturado, con su calidad, su alerta y su estado) más la
   reconstrucción de la existencia que el ERP mostraba el día en que se generó
   cada packing.

   SOLO LEE. Las tablas #temporales viven en tempdb y desaparecen al cerrar la
   ventana; ninguna base del ERP se toca.

   CÓMO SE DECIDE LA SOBREVENTA
       EXISTÍA  = existencia del edificio al inicio del día del packing
       QUEDÓ    = EXISTÍA + entradas de ese día − lo despachado en la línea
       SOBREVENTA = QUEDÓ < 0, y solo si esa línea despachó algo

   DOS COSAS QUE NO SON DETALLE
       · El 101 y el 102 son el mismo edificio con dos libros. Se miran juntos,
         y un traslado entre ellos (clases 27-30) no cuenta como entrada del día.
         El 202 y el 203 van solos.
       · La existencia se reconstruye hacia atrás: la de hoy menos todo lo movido
         desde el día del packing. Es lo que el ERP decía tener ese día, que es
         la pregunta correcta para juzgar una sobreventa. Reconstruir sumando el
         kardex desde 2020 tardaba 6-7 segundos POR PACKING; así son segundos
         para todo el rango.

   Las cantidades se reconstruyen en unidades del master y se devuelven en las
   unidades del código de cada línea (de ahí el Factor).

   Equivale a:  Controller_Reportes.gs · getReportePackingList
                Controller_Sobreventa.gs · _sobreventaEnriquecer
   Verificado contra el WMS renglón por renglón (banco: verificar_sql_packing.py).
   ============================================================================ */

SET NOCOUNT ON;

DECLARE @FechaInicio date = '2026-09-01';
DECLARE @FechaFin    date = '2026-09-15';
DECLARE @Sucursal    varchar(10) = '101';   -- '101' o '102' → el edificio (101+102)
                                            -- '202', '203' → ese almacén
                                            -- ''            → todas

/* Si las bases se llaman distinto, cámbialo en todo el script:
   dbSICdPlasticosEdison2020 = DPE      dbSICOptimar = OPT                     */

IF OBJECT_ID('tempdb..#Lineas')  IS NOT NULL DROP TABLE #Lineas;
IF OBJECT_ID('tempdb..#ArtPed')  IS NOT NULL DROP TABLE #ArtPed;
IF OBJECT_ID('tempdb..#Grupo')   IS NOT NULL DROP TABLE #Grupo;
IF OBJECT_ID('tempdb..#Claves')  IS NOT NULL DROP TABLE #Claves;
IF OBJECT_ID('tempdb..#Familia') IS NOT NULL DROP TABLE #Familia;
IF OBJECT_ID('tempdb..#Exist')   IS NOT NULL DROP TABLE #Exist;
IF OBJECT_ID('tempdb..#Mov')     IS NOT NULL DROP TABLE #Mov;
IF OBJECT_ID('tempdb..#Libro')   IS NOT NULL DROP TABLE #Libro;
IF OBJECT_ID('tempdb..#Recon')   IS NOT NULL DROP TABLE #Recon;

/* ── 1. Los renglones del packing ────────────────────────────────────────────
   Uno por envío × pedido × artículo, con lo pedido, lo cargado (confirmado) y
   lo facturado. Las dos bases por separado: los envíos de Optimar (IDs
   102xxxxx) viven en dbSICOptimar.                                           */
SELECT * INTO #Lineas FROM (
    SELECT 'DPE' AS Base, env.EnvioID, CAST(env.Fecha AS date) AS FechaRuta,
           CAST(env.FechaEnvio AS date) AS FE, env.SucursalID AS Alm, env.Estado AS EstadoRuta,
           COALESCE(ch.Nombre, 'Sin Chofer Asignado') AS Chofer, COALESCE(veh.Nombre, '-') AS Vehiculo,
           ed.DocumentoID AS PedidoID, CAST(p.Fecha AS date) AS FechaPedido,
           pd.ArticuloID, art.Nombre AS Descripcion,
           f.DocumentoID AS FacturaID, CAST(f.Fecha AS date) AS FechaFactura,
           ISNULL(pd.Cantidad, 0) AS Cant_Pedida, ISNULL(pdc.Cantidad, 0) AS Cant_Confirmada,
           ISNULL(fd.Cantidad, 0) AS Cant_Facturada
    FROM dbSICdPlasticosEdison2020.dbo.TvenFacturasEnviosDetalle ed WITH (NOLOCK)
    JOIN dbSICdPlasticosEdison2020.dbo.TvenFacturasEnvios env WITH (NOLOCK) ON ed.EnvioID = env.EnvioID
    JOIN dbSICdPlasticosEdison2020.dbo.TvenPedidosDetalle pd WITH (NOLOCK) ON pd.DocumentoID = ed.DocumentoID
    JOIN dbSICdPlasticosEdison2020.dbo.TvenPedidos p WITH (NOLOCK) ON p.DocumentoID = ed.DocumentoID
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TvenPedidosDetalleConfirmados pdc WITH (NOLOCK)
           ON pdc.DocumentoID = pd.DocumentoID AND pdc.ArticuloID = pd.ArticuloID
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TvenPedidosFacturas pf WITH (NOLOCK) ON pf.DocumentoIDPedido = pd.DocumentoID
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TvenFacturas f WITH (NOLOCK) ON f.DocumentoID = pf.DocumentoIDFactura
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TvenFacturasDetalle fd WITH (NOLOCK)
           ON fd.DocumentoID = f.DocumentoID AND fd.ArticuloID = pd.ArticuloID
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TsupChoferes ch WITH (NOLOCK) ON ch.ChoferID = env.ChoferID
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TsupVehiculos veh WITH (NOLOCK) ON veh.VehiculoID = env.VehiculoID
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TinvArticulos art WITH (NOLOCK) ON art.ArticuloID = pd.ArticuloID
    WHERE env.Fecha >= @FechaInicio AND env.Fecha < DATEADD(day, 1, @FechaFin)
      AND ( (@Sucursal IN ('101','102') AND (env.SucursalID IN (101,102) OR env.SucursalID IS NULL))
         OR (@Sucursal NOT IN ('101','102') AND @Sucursal <> '' AND env.SucursalID = TRY_CAST(@Sucursal AS int))
         OR (@Sucursal = '') )

    UNION ALL

    SELECT 'OPT', env.EnvioID, CAST(env.Fecha AS date),
           CAST(env.FechaEnvio AS date), env.SucursalID, env.Estado,
           COALESCE(ch.Nombre, 'Sin Chofer Asignado'), COALESCE(veh.Nombre, '-'),
           ed.DocumentoID, CAST(p.Fecha AS date),
           pd.ArticuloID, art.Nombre,
           f.DocumentoID, CAST(f.Fecha AS date),
           ISNULL(pd.Cantidad, 0), ISNULL(pdc.Cantidad, 0), ISNULL(fd.Cantidad, 0)
    FROM dbSICOptimar.dbo.TvenFacturasEnviosDetalle ed WITH (NOLOCK)
    JOIN dbSICOptimar.dbo.TvenFacturasEnvios env WITH (NOLOCK) ON ed.EnvioID = env.EnvioID
    JOIN dbSICOptimar.dbo.TvenPedidosDetalle pd WITH (NOLOCK) ON pd.DocumentoID = ed.DocumentoID
    JOIN dbSICOptimar.dbo.TvenPedidos p WITH (NOLOCK) ON p.DocumentoID = ed.DocumentoID
    LEFT JOIN dbSICOptimar.dbo.TvenPedidosDetalleConfirmados pdc WITH (NOLOCK)
           ON pdc.DocumentoID = pd.DocumentoID AND pdc.ArticuloID = pd.ArticuloID
    LEFT JOIN dbSICOptimar.dbo.TvenPedidosFacturas pf WITH (NOLOCK) ON pf.DocumentoIDPedido = pd.DocumentoID
    LEFT JOIN dbSICOptimar.dbo.TvenFacturas f WITH (NOLOCK) ON f.DocumentoID = pf.DocumentoIDFactura
    LEFT JOIN dbSICOptimar.dbo.TvenFacturasDetalle fd WITH (NOLOCK)
           ON fd.DocumentoID = f.DocumentoID AND fd.ArticuloID = pd.ArticuloID
    LEFT JOIN dbSICOptimar.dbo.TsupChoferes ch WITH (NOLOCK) ON ch.ChoferID = env.ChoferID
    LEFT JOIN dbSICOptimar.dbo.TsupVehiculos veh WITH (NOLOCK) ON veh.VehiculoID = env.VehiculoID
    LEFT JOIN dbSICOptimar.dbo.TinvArticulos art WITH (NOLOCK) ON art.ArticuloID = pd.ArticuloID
    WHERE env.Fecha >= @FechaInicio AND env.Fecha < DATEADD(day, 1, @FechaFin)
      AND ( (@Sucursal IN ('101','102') AND (env.SucursalID IN (101,102) OR env.SucursalID IS NULL))
         OR (@Sucursal NOT IN ('101','102') AND @Sucursal <> '' AND env.SucursalID = TRY_CAST(@Sucursal AS int))
         OR (@Sucursal = '') )
) q;

/* ── 2. Artículo del packing con su master y su factor ──────────────────────
   El catálogo de equivalencias es uno solo: vive en DPE también para los
   renglones de Optimar.                                                      */
SELECT DISTINCT l.EnvioID, l.Alm, l.FE, l.ArticuloID,
       COALESCE(dep.MasterID, l.ArticuloID) AS MasterID,
       COALESCE(dep.Factor, 1) AS Factor
INTO #ArtPed
FROM #Lineas l
LEFT JOIN dbSICdPlasticosEdison2020.dbo.TinvArticulosDependientes dep WITH (NOLOCK)
       ON dep.ArticuloID = l.ArticuloID;

/* ── 3. El grupo de almacenes: el 101 y el 102 son el mismo edificio ───────── */
SELECT Origen, Alm, CASE WHEN Origen IN (101,102) THEN 1 ELSE 0 END AS Ligado
INTO #Grupo
FROM (
    SELECT DISTINCT a.Alm AS Origen, a.Alm AS Alm FROM #ArtPed a
    UNION
    SELECT a.Alm, g.Alm FROM #ArtPed a JOIN (VALUES (101,102),(102,101)) g(Origen, Alm) ON g.Origen = a.Alm
) x;

/* ── 4. La familia de cada master: él mismo y sus dependientes ─────────────── */
SELECT DISTINCT a.MasterID, g.Alm INTO #Claves
FROM #ArtPed a JOIN #Grupo g ON g.Origen = a.Alm;

SELECT MasterID, ArticuloID, Alm INTO #Familia FROM (
    SELECT c.MasterID, c.MasterID AS ArticuloID, c.Alm FROM #Claves c
    UNION
    SELECT c.MasterID, dep.ArticuloID, c.Alm
    FROM #Claves c
    JOIN dbSICdPlasticosEdison2020.dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.MasterID = c.MasterID
) f;

/* ── 5. La existencia de hoy, en unidades del master ─────────────────────────
   Los dos libros se suman: el mismo master puede tener saldo en cada uno.    */
SELECT MasterID, Alm, SUM(Exist) AS Exist
INTO #Exist
FROM (
    SELECT aa.ArticuloID AS MasterID, aa.AlmacenID AS Alm, aa.Exist
    FROM dbSICdPlasticosEdison2020.dbo.TinvArticulosAlmacenes aa WITH (NOLOCK)
    JOIN #Claves c ON c.MasterID = aa.ArticuloID AND c.Alm = aa.AlmacenID
    UNION ALL
    SELECT aa.ArticuloID, aa.AlmacenID, aa.Exist
    FROM dbSICOptimar.dbo.TinvArticulosAlmacenes aa WITH (NOLOCK)
    JOIN #Claves c ON c.MasterID = aa.ArticuloID AND c.Alm = aa.AlmacenID
) x
GROUP BY MasterID, Alm;

/* ── 6. Todo lo movido desde el inicio del rango ─────────────────────────────
   Sin documentos anulados ni cancelados: el estado se busca en el documento que
   originó el movimiento, según su clase. El filtro de artículos va sobre
   d.ArticuloID crudo (indexable) a través de #Familia; con
   COALESCE(dep.MasterID, d.ArticuloID) el índice no se usa y tarda treinta
   veces más. Los joins comparan TRY_CAST(DocumentoID AS bigint) contra la clave
   numérica, no al revés, por lo mismo.                                        */
SELECT u.MasterID, u.Alm, CAST(u.FMov AS date) AS Dia, cm.Accion,
       CASE WHEN u.ClaseMovimientoID IN (27,28,29,30) THEN 1 ELSE 0 END AS Interno,
       SUM(CASE WHEN cm.Accion = 'Entrada' THEN u.Cant ELSE -u.Cant END) AS Firmada
INTO #Mov
FROM (
    SELECT b.MasterID, b.Alm, b.Cant, b.ClaseMovimientoID, b.FMov,
           COALESCE(
               CASE WHEN b.ClaseMovimientoID = 6 THEN f.Estado END,
               CASE WHEN b.ClaseMovimientoID = 2 THEN r.Estado END,
               CASE WHEN b.ClaseMovimientoID = 3 THEN dev.Estado END,
               CASE WHEN b.ClaseMovimientoID IN (5,10,13,27,28,29,30) THEN dsp.Estado END,
               CASE WHEN b.ClaseMovimientoID = 1 THEN trx.Estado END,
               'V') AS EstadoDoc
    FROM (
        SELECT fa.MasterID, d.AlmacenID AS Alm, d.Cantidad * COALESCE(dep.Factor, 1) AS Cant,
               d.ClaseMovimientoID, m.DocumentoID, d.MODIFICADO AS FMov
        FROM dbSICdPlasticosEdison2020.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
        JOIN #Familia fa ON fa.ArticuloID = d.ArticuloID AND fa.Alm = d.AlmacenID
        JOIN dbSICdPlasticosEdison2020.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
        LEFT JOIN dbSICdPlasticosEdison2020.dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID
        WHERE d.MODIFICADO >= @FechaInicio AND m.DocumentoID IS NOT NULL
        UNION ALL
        SELECT fa.MasterID, d.AlmacenID, d.Cantidad * COALESCE(dep.Factor, 1),
               d.ClaseMovimientoID, m.DocumentoID, d.MODIFICADO
        FROM dbSICOptimar.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
        JOIN #Familia fa ON fa.ArticuloID = d.ArticuloID AND fa.Alm = d.AlmacenID
        JOIN dbSICOptimar.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
        LEFT JOIN dbSICOptimar.dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID
        WHERE d.MODIFICADO >= @FechaInicio AND m.DocumentoID IS NOT NULL
    ) b
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TvenFacturas f WITH (NOLOCK)
           ON TRY_CAST(b.DocumentoID AS bigint) = f.FacturaID AND b.ClaseMovimientoID = 6
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TsupRecepcionMercancias r WITH (NOLOCK)
           ON TRY_CAST(b.DocumentoID AS bigint) = r.RecepcionID AND b.ClaseMovimientoID = 2
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TvenDevoluciones dev WITH (NOLOCK)
           ON TRY_CAST(b.DocumentoID AS bigint) = dev.DevolucionID AND b.ClaseMovimientoID = 3
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TinvDespachoMercancias dsp WITH (NOLOCK)
           ON TRY_CAST(b.DocumentoID AS bigint) = dsp.DespachoID AND b.ClaseMovimientoID IN (5,10,13,27,28,29,30)
    LEFT JOIN dbSICdPlasticosEdison2020.dbo.TinvTransacciones trx WITH (NOLOCK)
           ON TRY_CAST(b.DocumentoID AS bigint) = trx.TransaccionID AND b.ClaseMovimientoID = 1
) u
JOIN dbSICdPlasticosEdison2020.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = u.ClaseMovimientoID
WHERE u.EstadoDoc NOT IN ('C','N','Anulado','Cancelado')
GROUP BY u.MasterID, u.Alm, CAST(u.FMov AS date), cm.Accion,
         CASE WHEN u.ClaseMovimientoID IN (27,28,29,30) THEN 1 ELSE 0 END;

/* ── 7. La existencia al inicio del día del packing, libro por libro ─────────
   Hacia atrás: lo que hay hoy menos todo lo movido desde ese día. Las entradas
   del día salen del mismo recorrido; si el grupo son dos libros, un traslado
   entre ellos no es una entrada al edificio.                                 */
SELECT k.EnvioID, k.ArticuloID, k.Factor, k.AlmG,
       CASE WHEN k.AlmG = k.Alm THEN 1 ELSE 0 END AS EsPropio,
       ISNULL(e.Exist, 0) - ISNULL(SUM(m.Firmada), 0) AS ExistAlDia,
       ISNULL(SUM(CASE WHEN m.Dia = k.FE AND m.Accion = 'Entrada'
                        AND (m.Interno = 0 OR k.Ligado = 0) THEN m.Firmada ELSE 0 END), 0) AS EntrDia
INTO #Libro
FROM (
    SELECT a.EnvioID, a.ArticuloID, a.MasterID, a.Factor, a.FE, a.Alm, g.Alm AS AlmG, g.Ligado
    FROM #ArtPed a JOIN #Grupo g ON g.Origen = a.Alm
) k
LEFT JOIN #Exist e ON e.MasterID = k.MasterID AND e.Alm = k.AlmG
LEFT JOIN #Mov m ON m.MasterID = k.MasterID AND m.Alm = k.AlmG AND m.Dia >= k.FE
GROUP BY k.EnvioID, k.ArticuloID, k.Factor, k.Alm, k.AlmG, e.Exist;

/* ── 8. El edificio: el libro propio, el ligado y las entradas del día ─────── */
SELECT EnvioID, ArticuloID, MAX(Factor) AS Factor,
       SUM(CASE WHEN EsPropio = 1 THEN ExistAlDia ELSE 0 END) AS Propio,
       SUM(CASE WHEN EsPropio = 0 THEN ExistAlDia ELSE 0 END) AS Par,
       MAX(CASE WHEN EsPropio = 0 THEN AlmG END) AS AlmPar,
       SUM(EntrDia) AS Entr
INTO #Recon
FROM #Libro
GROUP BY EnvioID, ArticuloID;

/* ── 9. El renglón con su lectura ──────────────────────────────────────────── */
SELECT
    l.Chofer                                        AS CHOFER,
    l.Vehiculo                                      AS VEHICULO,
    CONVERT(varchar(10), l.FechaRuta, 120)          AS FECHA,
    l.EnvioID                                       AS PACKING,
    l.PedidoID                                      AS PEDIDO,
    COALESCE(CAST(l.FacturaID AS varchar(30)), '-') AS FACTURA,
    CASE WHEN l.FechaFactura IS NOT NULL THEN DATEDIFF(DAY, l.FechaPedido, l.FechaFactura)
         ELSE DATEDIFF(DAY, l.FechaPedido, GETDATE()) END AS DIAS,
    l.ArticuloID                                    AS CODIGO,
    COALESCE(l.Descripcion, 'Articulo Desconocido') AS [DESC],
    l.Cant_Pedida                                   AS PED,
    l.Cant_Confirmada                               AS CNF,
    l.Cant_Facturada                                AS FAC,

    ROUND((r.Propio + r.Par) / NULLIF(r.Factor, 0), 3)                       AS EXIST_GEN,
    ROUND(r.Propio / NULLIF(r.Factor, 0), 3)                                 AS EXIST_PROPIO,
    CASE WHEN r.AlmPar IS NULL THEN NULL ELSE ROUND(r.Par / NULLIF(r.Factor, 0), 3) END AS EXIST_PAR,
    r.AlmPar                                                                 AS ALM_PAR,
    ROUND(r.Entr / NULLIF(r.Factor, 0), 3)                                   AS ENTR_DIA,
    ROUND(ROUND((r.Propio + r.Par) / NULLIF(r.Factor, 0), 3) + r.Entr / NULLIF(r.Factor, 0), 3) AS DISP,
    ROUND(ROUND(ROUND((r.Propio + r.Par) / NULLIF(r.Factor, 0), 3) + r.Entr / NULLIF(r.Factor, 0), 3)
          - (CASE WHEN l.Cant_Confirmada > l.Cant_Facturada THEN l.Cant_Confirmada ELSE l.Cant_Facturada END), 3) AS QUEDO,
    CASE WHEN (CASE WHEN l.Cant_Confirmada > l.Cant_Facturada THEN l.Cant_Confirmada ELSE l.Cant_Facturada END) > 0.0005
           AND ROUND(ROUND(ROUND((r.Propio + r.Par) / NULLIF(r.Factor, 0), 3) + r.Entr / NULLIF(r.Factor, 0), 3)
                     - (CASE WHEN l.Cant_Confirmada > l.Cant_Facturada THEN l.Cant_Confirmada ELSE l.Cant_Facturada END), 3) < -0.0005
         THEN 'SÍ' ELSE '' END                                               AS SOBREVENTA,

    /* Calidad del despacho: lo facturado contra lo pedido */
    CASE WHEN l.EstadoRuta = 'Completado' AND l.Cant_Confirmada = 0 AND l.Cant_Facturada = 0 THEN 'NO ENTREGADO'
         WHEN l.Cant_Facturada = l.Cant_Pedida THEN '100% COMPLETO'
         WHEN l.Cant_Facturada = 0 THEN 'PENDIENTE FACT'
         WHEN l.Cant_Facturada < l.Cant_Pedida THEN 'CORTE'
         WHEN l.Cant_Facturada > l.Cant_Pedida THEN 'EXCEDENTE'
         ELSE '-' END                                 AS CALIDAD,

    /* Alerta de auditoría: lo facturado contra lo que se cargó */
    CASE WHEN l.Cant_Facturada = l.Cant_Confirmada THEN 'OK'
         WHEN l.Cant_Facturada > 0 AND l.Cant_Confirmada = 0 THEN 'ALERTA: Fact s/Conf'
         WHEN l.Cant_Facturada < l.Cant_Confirmada THEN 'ALERTA: Cargado NO Cobrado'
         WHEN l.Cant_Facturada > l.Cant_Confirmada THEN 'ALERTA: Fact > Cargado'
         ELSE '-' END                                 AS AUDIT,

    CASE WHEN l.EstadoRuta = 'Completado' AND l.Cant_Confirmada = 0 AND l.Cant_Facturada = 0 THEN 'DESCARTADO'
         WHEN l.EstadoRuta = 'Anulada' THEN 'ANULADA'
         WHEN l.FacturaID IS NULL THEN 'EN RUTA'
         ELSE 'PROCESADO' END                         AS ESTADO
FROM #Lineas l
LEFT JOIN #Recon r ON r.EnvioID = l.EnvioID AND r.ArticuloID = l.ArticuloID
ORDER BY l.Chofer ASC, l.FechaRuta DESC, l.EnvioID DESC,
         CASE WHEN l.EstadoRuta = 'Completado' AND l.Cant_Confirmada = 0 AND l.Cant_Facturada = 0 THEN 9 ELSE 1 END ASC,
         l.Descripcion ASC;

/* Para verlo por packing en vez de por renglón:
       SELECT PACKING, FECHA, CHOFER, COUNT(*) AS Renglones,
              SUM(CASE WHEN SOBREVENTA = 'SÍ' THEN 1 ELSE 0 END) AS Sobrevendidas
       ...sobre el resultado anterior.
   Y los dos KPIs del WMS salen de aquí:
       packings con sobreventa = COUNT(DISTINCT PACKING) con SOBREVENTA = 'SÍ'
       líneas sobrevendidas    = COUNT(*) con SOBREVENTA = 'SÍ'                */
