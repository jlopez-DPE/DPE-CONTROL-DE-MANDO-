/* =========================================================================
   OC abiertas antiguas, para que Compras las cierre (etapa 2, ajuste D6)

   Qué entra: OC con Estado = 'Abierta' (único estado abierto según Q0), con
   fecha de cabecera anterior al corte, y con algo pendiente en 101, 202 o 203.
   Corte = hoy menos 180 días, en formato 'YYYYMMDD'. El que se usó para el CSV
   del 13/10/2026 es '20260416'. Para volver a correrla, cambiar las dos
   apariciones de '20260416' por la fecha de hoy menos 180 días.

   Pendiente (regla D9, como R04): por OC, almacén y artículo,
     (Cantidad + CantidadOferta de las líneas)
     - (Cantidad + CantidadOferta de las entradas con ese OrdenID y artículo).
   Las líneas repetidas de un mismo artículo se suman antes de restar, para no
   descontar dos veces la misma entrada.

   Monto pendiente: (Cantidad - Cantidad recibida) x costo promedio de la línea,
   solo si la línea trae Costo > 0. Sin ITBIS. La oferta no suma monto: no se
   paga. Si ninguna línea de la OC trae costo, el monto queda vacío (NULL).

   Reglas del SIC: solo SELECT, sin comentarios de línea ni CTE, subconsultas
   en el FROM, fechas 'YYYYMMDD', SQL Server 2014.
   ========================================================================= */
SELECT x.SucursalID AS Almacen,
       oc.ProveedorID,
       pr.Nombre AS Proveedor,
       x.OrdenID AS OC,
       CONVERT(varchar(10), oc.Fecha, 120) AS Fecha,
       DATEDIFF(day, oc.Fecha, GETDATE()) AS DiasAbierta,
       COUNT(*) AS Lineas,
       ROUND(SUM(x.Pendiente), 2) AS CantidadPendiente,
       ROUND(SUM(CASE WHEN x.Costo > 0 THEN x.PendientePagado * x.Costo END), 2) AS MontoPendiente
FROM (
    SELECT l.OrdenID, l.SucursalID, l.ArticuloID, l.Costo,
           (l.Cantidad + l.Oferta) - (ISNULL(r.RecCantidad, 0) + ISNULL(r.RecOferta, 0)) AS Pendiente,
           CASE WHEN l.Cantidad - ISNULL(r.RecCantidad, 0) > 0
                THEN l.Cantidad - ISNULL(r.RecCantidad, 0) ELSE 0 END AS PendientePagado
    FROM (
        SELECT d.OrdenID, d.SucursalID, d.ArticuloID,
               SUM(d.Cantidad) AS Cantidad,
               SUM(ISNULL(d.CantidadOferta, 0)) AS Oferta,
               SUM(d.Cantidad * ISNULL(d.Costo, 0)) / NULLIF(SUM(d.Cantidad), 0) AS Costo
        FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK)
        INNER JOIN dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras o WITH (NOLOCK) ON o.OrdenID = d.OrdenID
        WHERE o.Estado = 'Abierta' AND o.Fecha < '20260416' AND d.SucursalID IN (101, 202, 203)
        GROUP BY d.OrdenID, d.SucursalID, d.ArticuloID
    ) l
    LEFT JOIN (
        SELECT rm.OrdenID, rd.ArticuloID,
               SUM(rd.Cantidad) AS RecCantidad,
               SUM(ISNULL(rd.CantidadOferta, 0)) AS RecOferta
        FROM dbSICdPlasticosEdison2020.dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK)
        INNER JOIN dbSICdPlasticosEdison2020.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rm.RecepcionID = rd.RecepcionID
        INNER JOIN (
            SELECT a.OrdenID FROM dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras a WITH (NOLOCK)
            WHERE a.Estado = 'Abierta' AND a.Fecha < '20260416'
        ) ab ON ab.OrdenID = rm.OrdenID
        GROUP BY rm.OrdenID, rd.ArticuloID
    ) r ON r.OrdenID = l.OrdenID AND r.ArticuloID = l.ArticuloID
) x
INNER JOIN dbSICdPlasticosEdison2020.dbo.TsupOrdenesCompras oc WITH (NOLOCK) ON oc.OrdenID = x.OrdenID
LEFT JOIN dbSICdPlasticosEdison2020.dbo.TsupProveedores pr WITH (NOLOCK) ON pr.ProveedorID = oc.ProveedorID
WHERE x.Pendiente > 0.01
GROUP BY x.SucursalID, oc.ProveedorID, pr.Nombre, x.OrdenID, oc.Fecha
ORDER BY x.SucursalID, oc.Fecha, x.OrdenID;
