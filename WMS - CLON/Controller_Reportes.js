/**
 * ============================================================================
 * WMS UNIFIED V16.14 - CONTROLADOR DE REPORTES (AUDITORÍA & BI)
 * ============================================================================
 * MIGRACIÓN API SOAP: Se eliminó el uso de Jdbc en todas las funciones.
 * BLINDAJE SQL 4.0:
 * - Se corrigió el error "Invalid column name 'UsuarioID'". Como la tabla
 * TinvMovimientos no posee esta columna, se inyecta un valor por defecto.
 *
 * AJUSTES MANUALES / DIFERENCIAS (confirmado con tabla TinvClaseMovimientos):
 *   1  = Ajuste/Transacción manual
 *   8  = ENTRADA DIF. TOMA FISICA
 *   9  = SALIDA DIF. TOMA FISICA
 *   15 = PRESTAMO SALIDA
 *   16 = PRESTAMO ENTRADA
 *   17 = AJUSTES INVENTARIO POSITIVO
 *   18 = AJUSTES INVENTARIO NEGATIVO
 *   19 = AVERIAS DE INVENTARIO
 *   20 = USO DE COMBUSTIBLE
 *   22 = (ajuste manual)
 *   23 = (ajuste manual)
 *
 * TRASLADOS 101↔102 (NO son ajustes generales, se mantienen aparte):
 *   27-30 = Ajustes de entrada/salida por traslado entre sucursales
 */

// Constante reutilizable: ClaseMovimientoIDs de ajustes manuales/diferencias
const SQL_AJUSTES_MANUALES = "1, 8, 9, 15, 16, 17, 18, 19, 20, 22, 23";

/**
 * 1. REPORTE STOCK FISICO
 */
function getReporteStock_(filtros) {
  const config = getDbConfig_();

  try {
    const suc = String(filtros.sucursal || '').trim();
    var condiciones = [];
    if (filtros.linea && filtros.linea !== "") condiciones.push("lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'");
    if (filtros.clase && filtros.clase !== "") condiciones.push("cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'");
    if (filtros.texto && filtros.texto.length > 2) {
        const t = filtros.texto.replace(/'/g, "''");
        condiciones.push("(COALESCE(dep.MasterID, ib.ArticuloID) LIKE '%" + t + "%' OR art.Nombre LIKE '%" + t + "%')");
    }

    const whereClause = condiciones.length > 0 ? "AND " + condiciones.join(" AND ") : "";

    const q =
      "WITH " +
        "ArticuloCostosConsolidados AS ( " +
          "SELECT art_opt.ArticuloID, art_opt.CostoUltimo FROM " + config.dbSic + ".dbo.TinvArticulos art_opt WITH (NOLOCK) " +
          "WHERE EXISTS (SELECT 1 FROM " + config.dbSic + ".dbo.TsupLiquidacionMercanciasDetalle li WITH (NOLOCK) WHERE li.ArticuloID = art_opt.ArticuloID) " +
          "UNION ALL " +
          "SELECT art_dpe.ArticuloID, art_dpe.CostoUltimo FROM " + config.dbDpe + ".dbo.TinvArticulos art_dpe WITH (NOLOCK) " +
          "WHERE NOT EXISTS (SELECT 1 FROM " + config.dbSic + ".dbo.TsupLiquidacionMercanciasDetalle li_opt WITH (NOLOCK) WHERE li_opt.ArticuloID = art_dpe.ArticuloID) " +
        "), " +
        "InventarioBruto AS ( " +
          (suc === '102'
            ? "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID = 102 "
            : suc
              ? "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID = " + parseInt(suc) + " "
              : "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID NOT IN (204, 102) " +
                "UNION ALL " +
                "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID = 102 "
          ) +
        ") " +
      "SELECT TOP 5000 " +
        "MAX(ISNULL(art_m.Nombre, art.Nombre)) AS NombreMasterArticulo, COALESCE(dep.MasterID, ib.ArticuloID) AS MasterArticuloID, " +
        "MAX(COALESCE(lin.Nombre, 'SIN LINEA')) AS LineaMaster, MAX(COALESCE(cls.Nombre, 'SIN CLASE')) AS ClaseMaster, " +
        "MAX(COALESCE(med.Nombre, 'UND')) AS UMBMaster, " +
        "SUM(ib.Exist / COALESCE(dep.Factor, 1)) AS TotalExistencia, " +
        "SUM(CASE WHEN ib.AlmacenID = 101 THEN ib.Exist / COALESCE(dep.Factor, 1) ELSE 0 END) AS S101, " +
        "SUM(CASE WHEN ib.AlmacenID = 102 THEN ib.Exist / COALESCE(dep.Factor, 1) ELSE 0 END) AS S102, " +
        "SUM(CASE WHEN ib.AlmacenID = 202 THEN ib.Exist / COALESCE(dep.Factor, 1) ELSE 0 END) AS S202, " +
        "SUM(CASE WHEN ib.AlmacenID = 203 THEN ib.Exist / COALESCE(dep.Factor, 1) ELSE 0 END) AS S203, " +
        "MAX(acc.CostoUltimo) AS CostoUnitario " +
      "FROM InventarioBruto ib " +
      "INNER JOIN ArticuloCostosConsolidados acc ON ib.ArticuloID = acc.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON ib.ArticuloID = art.ArticuloID " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON art.ArticuloID = dep.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvMedidas med WITH (NOLOCK) ON art.MedidaID = med.MedidaID " +
      "WHERE art.Activo = 1 " + whereClause + " " +
      "GROUP BY COALESCE(dep.MasterID, ib.ArticuloID)";

    const rows = ejecutarConsultaSQL_(q);
    var rawData = [];

    rows.forEach(function(row) {
      const stock = parseFloat(row['TotalExistencia']) || 0;
      const costo = parseFloat(row['CostoUnitario']) || 0;

      rawData.push({
        desc: row['NombreMasterArticulo'] || '',
        id: row['MasterArticuloID'] || '',
        linea: row['LineaMaster'] || '',
        clase: row['ClaseMaster'] || '',
        umb: row['UMBMaster'] || 'UND',
        total: stock,
        s101: parseFloat(row['S101']) || 0,
        s102: parseFloat(row['S102']) || 0,
        s202: parseFloat(row['S202']) || 0,
        s203: parseFloat(row['S203']) || 0,
        valor: stock * costo
      });
    });

    // 2. Cálculo Pareto (ABC)
    rawData.sort((a, b) => b.valor - a.valor);
    const totalValorInventario = rawData.reduce((sum, item) => sum + item.valor, 0);
    let valorAcumulado = 0;

    rawData.forEach(item => {
        valorAcumulado += item.valor;
        const pct = totalValorInventario > 0 ? (valorAcumulado / totalValorInventario) : 0;
        if (pct <= 0.80) item.abc = 'A';
        else if (pct <= 0.95) item.abc = 'B';
        else if (pct <= 0.99) item.abc = 'C';
        else item.abc = 'D';
        if (item.total <= 0) item.abc = 'D';
    });

    // 3. Reordenamiento Final
    rawData.sort((a, b) => {
        const lineaComp = a.linea.localeCompare(b.linea);
        if (lineaComp !== 0) return lineaComp;
        const claseComp = a.clase.localeCompare(b.clase);
        if (claseComp !== 0) return claseComp;
        return b.total - a.total; 
    });

    // 4. Mapeo a Salida JSON
    const finalData = rawData.map(item => ({
        "01_DESC": item.desc,
        "02_ID": item.id,
        "03_CLASIF": item.abc,
        "04_UMB": item.umb,
        "05_S101": parseFloat(item.s101.toFixed(2)),
        "06_S102": parseFloat(item.s102.toFixed(2)),
        "07_S202": parseFloat(item.s202.toFixed(2)),
        "08_S203": parseFloat(item.s203.toFixed(2)),
        "09_T_101_102": parseFloat((item.s101 + item.s102).toFixed(2)),
        "10_TOTAL": parseFloat(item.total.toFixed(2)),
        "98_LINEA": item.linea, 
        "99_CLASE": item.clase
    }));

    return {
      kpis: { 
          "Total SKUs": rawData.length, 
          "Total Unidades": Math.round(rawData.reduce((s, i) => s + i.total, 0)),
          "Valorizado": Math.round(totalValorInventario)
      },
      data: finalData
    };

  } catch (e) { throw new Error("Error Stock: " + e.message); }
}

/**
 * 2. REPORTE ROTACIÓN & COBERTURA
 */
/**
 * 2. REPORTE DE ROTACIÓN Y COBERTURA (v2 — Herramienta de Compras)
 *
 * Métricas por artículo maestro:
 *   - Stock físico total + por sucursal (101/102/202/203)
 *   - Tránsito pendiente + fecha ETA estimada
 *   - Ventas netas últimas 3M / 6M / 12M (ambas BDs, sin clientes internos)
 *   - Demanda diaria (base 6M — más estable)
 *   - Días de cobertura (stock físico) y con tránsito
 *   - Punto de reorden (LT × DemandaDiaria + 15d seguridad)
 *   - Fecha estimada de agotamiento
 *   - Indicador de rotación (Ventas12M / Stock)
 *   - Tendencia: % cambio promedio mensual reciente (3M vs 6M)
 *   - Semáforo: AGOTADO / CRÍTICO / BAJO / NORMAL / ALTO / EXCESO / SIN MOVIMIENTO
 *   - Compra sugerida (neteada con tránsito) e inversión estimada
 *   - Clasificación ABC por valor de ventas anuales
 *
 * Lead times: Optimar = 60 días | DPE/Otras = 45 días
 * Umbrales:   Exceso > 180 días | Alto 120–180d | Normal 60–120d | Bajo/Crítico < LT
 */
function getReporteRotacion_(filtros) {
  const config = getDbConfig_();
  try {
    const suc     = String(filtros.sucursal || '').trim();
    // Detectar modo combinado 101+102
    const esCombinado = suc === '101+102';
    const sucInt      = (!suc || esCombinado) ? 0 : parseInt(suc);
    const linea   = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g,"''") + "'" : '';
    const clase   = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g,"''") + "'" : '';

    // Filtro inventario:
    //   - sin filtro / combinado → incluir todas (sin restricción adicional en InvMaster)
    //   - sucursal única         → AND ib.AlmacenID = X
    const almFilterInv = sucInt ? " AND ib.AlmacenID = " + sucInt : '';

    // Sucursal 102 = Optimar (dbSic), resto = DPE (dbDpe)
    const esOptimar = sucInt === 102;
    const esDpe     = sucInt === 101 || sucInt === 202 || sucInt === 203;
    // Incluir cada BD en la UNION de ventas
    //   combinado (101+102) → ambas BDs, sin filtro de almacén en ventas
    //   sin filtro          → ambas BDs
    //   102 solo            → solo dbSic
    //   101/202/203 solo    → solo dbDpe
    const incDpe = !suc || esCombinado || !esOptimar;
    const incSic = !suc || esCombinado || esOptimar;
    // Filtro de sucursal sobre TvenFacturas (solo cuando es sucursal única)
    // TvenFacturas usa SucursalID, no AlmacenID
    const almFilterVta = (suc && !esCombinado) ? " AND vf.SucursalID = " + sucInt : '';

    // ── Clientes internos/traslados excluidos de ventas (lista canónica 10) ──
    const EXCLUIR_CLIENTES = "1045, 2343, 1239, 1268, 1053, 2167, 1434, 1733, 371, 5542";

    // ── Bloque ventas netas por BD, con filtro opcional de almacén ─────
    function buildVentasBlock(db, almVtaFilter) {
      return (
        "SELECT vf.Fecha, vfd.ArticuloID, " +
          "(vfd.Cantidad - ISNULL(dev_agg.CantDevuelta, 0)) AS CantidadNeta " +
        "FROM " + db + ".dbo.TvenFacturas vf WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TvenFacturasDetalle vfd WITH (NOLOCK) " +
          "ON vf.DocumentoID = vfd.DocumentoID AND vf.FacturaID = vfd.FacturaID " +
        "LEFT JOIN ( " +
          "SELECT dev.DocumentoIDFactura, dd.ArticuloID, SUM(dd.Cantidad) AS CantDevuelta " +
          "FROM " + db + ".dbo.TvenDevoluciones dev WITH (NOLOCK) " +
          "JOIN " + db + ".dbo.TvenDevolucionesDetalle dd WITH (NOLOCK) ON dev.DocumentoID = dd.DocumentoID " +
          "WHERE dev.DocumentoIDFactura IS NOT NULL " +
          "GROUP BY dev.DocumentoIDFactura, dd.ArticuloID " +
        ") dev_agg ON vf.DocumentoID = dev_agg.DocumentoIDFactura AND vfd.ArticuloID = dev_agg.ArticuloID " +
        "WHERE vf.Estado = 'Completa' " +
          "AND vf.Fecha >= DATEADD(MONTH, -12, GETDATE()) " +
          "AND vfd.Cantidad > 0 " +
          "AND vf.ClienteID NOT IN (" + EXCLUIR_CLIENTES + ")" +
          almVtaFilter + " "
      );
    }

    // ── Bloque inventario físico por BD (respeta filtro de sucursal) ───
    function buildInventarioBlock() {
      if (esCombinado) {
        // 101 (DPE Principal) + 102 (Optimar)
        return (
          "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
          "WHERE Exist <> 0 AND AlmacenID = 101 " +
          "UNION ALL " +
          "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
          "WHERE Exist <> 0 AND AlmacenID = 102 "
        );
      } else if (esOptimar) {
        // Solo Optimar (102)
        return "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
               "WHERE Exist <> 0 AND AlmacenID = 102 ";
      } else if (esDpe) {
        // Solo almacén DPE específico
        return "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
               "WHERE Exist <> 0 AND AlmacenID = " + sucInt + " ";
      }
      // Todas las sucursales
      return (
        "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
        "WHERE Exist <> 0 AND AlmacenID NOT IN (204, 102) " +
        "UNION ALL " +
        "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
        "WHERE Exist <> 0 AND AlmacenID = 102 "
      );
    }

    const q =
      "WITH " +
      // ── 1. Catálogo maestro con factor y costo ──────────────────────
      "CatArt AS ( " +
        "SELECT ISNULL(dep.MasterID, art.ArticuloID) AS MasterID, " +
          "MAX(ISNULL(artm.Nombre, art.Nombre)) AS Nombre, " +
          "MAX(ISNULL(lin.Nombre,'SIN LINEA')) AS Linea, " +
          "MAX(ISNULL(cls.Nombre,'SIN CLASE')) AS Clase, " +
          "MAX(ISNULL(dep.Factor,1)) AS Factor " +
        "FROM " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON art.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos artm WITH (NOLOCK) ON dep.MasterID = artm.ArticuloID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
        "WHERE art.Activo = 1" + linea + clase + " " +
        "GROUP BY ISNULL(dep.MasterID, art.ArticuloID) " +
      "), " +
      // ── 2. Costo priorizado (Optimar si tiene liquidación) ──────────
      "CostoBase AS ( " +
        "SELECT art_o.ArticuloID, art_o.CostoUltimo AS CostoUnit, 'Optimar' AS Origen " +
        "FROM " + config.dbSic + ".dbo.TinvArticulos art_o WITH (NOLOCK) " +
        "WHERE EXISTS (SELECT 1 FROM " + config.dbSic + ".dbo.TsupLiquidacionMercanciasDetalle li WITH (NOLOCK) WHERE li.ArticuloID = art_o.ArticuloID) " +
        "UNION ALL " +
        "SELECT art_d.ArticuloID, art_d.CostoUltimo, 'DPE' " +
        "FROM " + config.dbDpe + ".dbo.TinvArticulos art_d WITH (NOLOCK) " +
        "WHERE NOT EXISTS (SELECT 1 FROM " + config.dbSic + ".dbo.TsupLiquidacionMercanciasDetalle lo WITH (NOLOCK) WHERE lo.ArticuloID = art_d.ArticuloID) " +
      "), " +
      "Costo AS ( " +
        "SELECT ISNULL(dep.MasterID, cb.ArticuloID) AS MasterID, " +
          "MAX(cb.CostoUnit) AS CostoUnit, MAX(cb.Origen) AS OrigenCosto " +
        "FROM CostoBase cb " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON cb.ArticuloID = dep.ArticuloID " +
        "GROUP BY ISNULL(dep.MasterID, cb.ArticuloID) " +
      "), " +
      // ── 3. Inventario físico por sucursal ───────────────────────────
      "InvBruto AS ( " + buildInventarioBlock() + "), " +
      "InvMaster AS ( " +
        "SELECT ISNULL(dep.MasterID, ib.ArticuloID) AS MasterID, ib.AlmacenID AS Suc, " +
          "SUM(ib.Exist / ISNULL(dep.Factor,1)) AS Stock " +
        "FROM InvBruto ib " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON ib.ArticuloID = dep.ArticuloID " +
        "WHERE 1=1" + almFilterInv + " " +
        "GROUP BY ISNULL(dep.MasterID, ib.ArticuloID), ib.AlmacenID " +
      "), " +
      "InvTot AS ( " +
        "SELECT MasterID, " +
          "SUM(Stock) AS StockTotal, " +
          "SUM(CASE WHEN Suc=101 THEN Stock ELSE 0 END) AS S101, " +
          "SUM(CASE WHEN Suc=102 THEN Stock ELSE 0 END) AS S102, " +
          "SUM(CASE WHEN Suc=202 THEN Stock ELSE 0 END) AS S202, " +
          "SUM(CASE WHEN Suc=203 THEN Stock ELSE 0 END) AS S203 " +
        "FROM InvMaster GROUP BY MasterID " +
      "), " +
      // ── 4. Tránsito (órdenes abiertas DPE, excluye zombies >90d) ────
      "Transito AS ( " +
        "SELECT ISNULL(dep.MasterID, od.ArticuloID) AS MasterID, " +
          "SUM((od.Cantidad - ISNULL(rec.TotalRec,0)) / ISNULL(dep.Factor,1)) AS EnTransito, " +
          "MIN(CONVERT(varchar(10), DATEADD(DAY,45,CAST(oc.Fecha AS DATE)), 120)) AS ETA " +
        "FROM " + config.dbDpe + ".dbo.TsupOrdenesComprasDetalle od WITH (NOLOCK) " +
        "JOIN " + config.dbDpe + ".dbo.TsupOrdenesCompras oc WITH (NOLOCK) ON od.OrdenID = oc.OrdenID " +
        "LEFT JOIN ( " +
          "SELECT rm.OrdenID, rd.ArticuloID, SUM(rd.Cantidad) AS TotalRec " +
          "FROM " + config.dbDpe + ".dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK) " +
          "JOIN " + config.dbDpe + ".dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rd.RecepcionID = rm.RecepcionID " +
          "GROUP BY rm.OrdenID, rd.ArticuloID " +
        ") rec ON od.ArticuloID = rec.ArticuloID AND od.OrdenID = rec.OrdenID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON od.ArticuloID = dep.ArticuloID " +
        "WHERE oc.Estado = 'Abierta' " +
          "AND (od.Cantidad - ISNULL(rec.TotalRec,0)) > 0 " +
          "AND DATEDIFF(DAY, CAST(oc.Fecha AS DATE), GETDATE()) <= 90 " +
        "GROUP BY ISNULL(dep.MasterID, od.ArticuloID) " +
      "), " +
      // ── 5. Ventas por ventana de tiempo (3M / 6M / 12M) ─────────────
      "VentasRaw AS ( " +
        (incDpe ? buildVentasBlock(config.dbDpe, almFilterVta) : '') +
        (incDpe && incSic ? "UNION ALL " : '') +
        (incSic ? buildVentasBlock(config.dbSic, almFilterVta) : '') +
      "), " +
      "VentasMaster AS ( " +
        "SELECT ISNULL(dep.MasterID, vr.ArticuloID) AS MasterID, vr.Fecha, " +
          "vr.CantidadNeta * ISNULL(dep.Factor,1) AS Unidades " +
        "FROM VentasRaw vr " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON vr.ArticuloID = dep.ArticuloID " +
        "WHERE vr.CantidadNeta > 0 " +
      "), " +
      "Ventas AS ( " +
        "SELECT MasterID, " +
          "SUM(CASE WHEN Fecha >= DATEADD(MONTH,-3,GETDATE())  THEN Unidades ELSE 0 END) AS V3M, " +
          "SUM(CASE WHEN Fecha >= DATEADD(MONTH,-6,GETDATE())  THEN Unidades ELSE 0 END) AS V6M, " +
          "SUM(Unidades) AS V12M, " +
          "MAX(Fecha) AS UltVenta " +
        "FROM VentasMaster " +
        "GROUP BY MasterID " +
      ") " +
      // ── Resultado final ──────────────────────────────────────────────
      "SELECT TOP 3000 " +
        "cat.MasterID AS MasterArticuloID, " +
        "cat.Nombre, cat.Linea, cat.Clase, " +
        "co.OrigenCosto, co.CostoUnit, " +
        // Stock
        "ISNULL(inv.StockTotal,0) AS StockTotal, " +
        "ISNULL(inv.S101,0) AS S101, ISNULL(inv.S102,0) AS S102, " +
        "ISNULL(inv.S202,0) AS S202, ISNULL(inv.S203,0) AS S203, " +
        // Tránsito
        "ISNULL(tr.EnTransito,0) AS EnTransito, " +
        "ISNULL(tr.ETA,'') AS ETA, " +
        // Ventas
        "ISNULL(v.V3M,0) AS V3M, " +
        "ISNULL(v.V6M,0) AS V6M, " +
        "ISNULL(v.V12M,0) AS V12M, " +
        "CONVERT(varchar(10), v.UltVenta, 120) AS UltVenta, " +
        "DATEDIFF(DAY, v.UltVenta, GETDATE()) AS DiasUltVenta " +
      "FROM CatArt cat " +
      "LEFT JOIN Costo  co  ON cat.MasterID = co.MasterID " +
      "LEFT JOIN InvTot inv ON cat.MasterID = inv.MasterID " +
      "LEFT JOIN Transito tr ON cat.MasterID = tr.MasterID " +
      "LEFT JOIN Ventas   v  ON cat.MasterID = v.MasterID " +
      "WHERE (ISNULL(inv.StockTotal,0) > 0 OR ISNULL(v.V12M,0) > 0) " +
      "ORDER BY " +
        "CASE " +
          "WHEN ISNULL(inv.StockTotal,0)=0 AND ISNULL(v.V12M,0)>0 THEN 1 " +  // AGOTADO
          "WHEN ISNULL(v.V6M,0)>0 AND (ISNULL(inv.StockTotal,0)/(v.V6M/182.0)) < 45 THEN 2 " + // CRÍTICO
          "WHEN ISNULL(v.V6M,0)>0 AND (ISNULL(inv.StockTotal,0)/(v.V6M/182.0)) < 68 THEN 3 " + // BAJO
          "WHEN ISNULL(v.V6M,0)=0 THEN 7 " +  // SIN MOVIMIENTO
          "ELSE 4 " +
        "END, " +
        "ISNULL(inv.StockTotal,0) * ISNULL(co.CostoUnit,0) DESC " +
      // Sin sucursal (o 101+102) el optimizador cruzaba las ~80 mil líneas de factura de las dos bases
      // con el agregado de devoluciones por bucles anidados: 278 s y el API devolvía 524. Con cruces
      // por hash son 2-4 s con el mismo resultado; las sucursales sueltas siguen en 1-2 s (medido 16/10/2026).
      "OPTION (HASH JOIN)";

    const rows = ejecutarConsultaSQL_(q);
    if (!rows || rows.length === 0) return { kpis: {}, data: [], resumenABC: {} };

    // ─────────────────────────────────────────────────────────────────
    // POST-PROCESS EN GAS: calcular métricas derivadas y ABC
    // ─────────────────────────────────────────────────────────────────

    // Lead times en días según origen
    const LT = { 'Optimar': 60, 'DPE': 45, 'default': 45 };
    const DIAS_EXCESO = 180;
    const DIAS_ALTO   = 120;
    const MESES_SEG   = 0.5;  // Stock de seguridad = 0.5 mes

    // 1° pasada: calcular valor ventas para ABC
    const totalValorVentas = rows.reduce(function(sum, r) {
      return sum + (parseFloat(r['V12M']||0) * parseFloat(r['CostoUnit']||0));
    }, 0);

    // Ordenar por valor ventas desc para ABC acumulado
    var rowsParaABC = rows.slice().sort(function(a,b) {
      return (parseFloat(b['V12M']||0)*parseFloat(b['CostoUnit']||0))
           - (parseFloat(a['V12M']||0)*parseFloat(a['CostoUnit']||0));
    });
    var abcAcum = 0;
    var abcMap = {};
    rowsParaABC.forEach(function(r) {
      var valVta = parseFloat(r['V12M']||0) * parseFloat(r['CostoUnit']||0);
      abcAcum += valVta;
      var pct = totalValorVentas > 0 ? abcAcum / totalValorVentas : 0;
      var abc = valVta === 0 ? 'D' : pct <= 0.80 ? 'A' : pct <= 0.95 ? 'B' : 'C';
      abcMap[r['MasterArticuloID']] = abc;
    });

    var data = [];
    var kpiCritico = 0, kpiAgotado = 0, kpiExceso = 0;
    var totalInversion = 0, totalExceso = 0, totalValorInv = 0;
    var resumenABC = { A: 0, B: 0, C: 0, D: 0 };

    rows.forEach(function(r) {
      var id      = r['MasterArticuloID'] || '';
      var stock   = parseFloat(r['StockTotal'] || 0);
      var transito = parseFloat(r['EnTransito'] || 0);
      var v3m     = parseFloat(r['V3M']  || 0);
      var v6m     = parseFloat(r['V6M']  || 0);
      var v12m    = parseFloat(r['V12M'] || 0);
      var costo   = parseFloat(r['CostoUnit'] || 0);
      var origen  = r['OrigenCosto'] || 'DPE';

      var lt       = LT[origen] || LT['default'];
      var demDia6m = v6m > 0 ? v6m / 182.0 : 0;
      var demDia3m = v3m > 0 ? v3m / 91.0  : 0;
      var demDia12m= v12m> 0 ? v12m/ 365.0 : 0;

      // Días de cobertura
      var diasCob      = demDia6m > 0 ? parseFloat((stock            / demDia6m).toFixed(1)) : null;
      var diasCobTrans = demDia6m > 0 ? parseFloat(((stock+transito) / demDia6m).toFixed(1)) : null;

      // Punto de reorden (LT × demanda + seguridad)
      var puntoReorden = demDia6m > 0 ? Math.ceil(demDia6m * lt + demDia6m * 30 * MESES_SEG) : null;

      // Tendencia % (promedio mensual 3M vs 6M)
      var tendPct = null;
      if (v6m > 0) {
        var prom3 = v3m  / 3.0;
        var prom6 = v6m  / 6.0;
        tendPct = parseFloat(((prom3 - prom6) / prom6 * 100).toFixed(1));
      }

      // Rotación anual
      var rotacion = stock > 0 ? parseFloat((v12m / stock).toFixed(2)) : null;

      // Fecha estimada agotamiento
      var fechaAgot = null;
      if (diasCob !== null && stock > 0) {
        var d = new Date();
        d.setDate(d.getDate() + Math.floor(diasCob));
        fechaAgot = d.toISOString().split('T')[0];
      }

      // Semáforo
      var semaforo;
      if (demDia6m === 0) {
        semaforo = 'SIN MOVIMIENTO';
      } else if (stock <= 0) {
        semaforo = 'AGOTADO';
      } else if (diasCob < lt) {
        semaforo = 'CRITICO';
      } else if (diasCob < lt * 1.5) {
        semaforo = 'BAJO';
      } else if (diasCob > DIAS_EXCESO) {
        semaforo = 'EXCESO';
      } else if (diasCob > DIAS_ALTO) {
        semaforo = 'ALTO';
      } else {
        semaforo = 'NORMAL';
      }

      // Compra sugerida (neteada con tránsito)
      var compraSugerida = 0;
      if (demDia6m > 0) {
        var stockDisp = stock + transito;
        var seg = demDia6m * 30 * MESES_SEG;
        var puntoReo = demDia6m * lt + seg;
        if (stockDisp < puntoReo) {
          compraSugerida = Math.ceil((demDia6m * 90 + seg) - stockDisp);
          compraSugerida = Math.max(0, compraSugerida);
        }
      }

      // Valor exceso (stock > 6 meses de venta = v6m)
      var valorExceso = (v6m > 0 && stock > v6m) ? parseFloat(((stock - v6m) * costo).toFixed(2)) : 0;
      var valorInv    = parseFloat((stock * costo).toFixed(2));
      var inversionSug= parseFloat((compraSugerida * costo).toFixed(2));

      var abc = abcMap[id] || 'D';
      resumenABC[abc]++;

      if (semaforo === 'CRITICO')  kpiCritico++;
      if (semaforo === 'AGOTADO')  kpiAgotado++;
      if (semaforo === 'EXCESO')   kpiExceso++;
      totalInversion += inversionSug;
      totalExceso    += valorExceso;
      totalValorInv  += valorInv;

      data.push({
        '1_ID':          id,
        '2_NOMBRE':      r['Nombre']  || '',
        '3_LINEA':       r['Linea']   || '',
        '4_CLASE':       r['Clase']   || '',
        '5_ORIGEN':      origen,
        '6_ABC':         abc,
        '7_COSTO':       costo,
        // Stock
        '8_STOCK':       parseFloat(stock.toFixed(2)),
        '9_S101':        parseFloat((parseFloat(r['S101']||0)).toFixed(2)),
        '10_S102':       parseFloat((parseFloat(r['S102']||0)).toFixed(2)),
        '11_S202':       parseFloat((parseFloat(r['S202']||0)).toFixed(2)),
        '12_S203':       parseFloat((parseFloat(r['S203']||0)).toFixed(2)),
        // Tránsito
        '13_TRANSITO':   parseFloat(transito.toFixed(2)),
        '14_ETA':        r['ETA'] || '',
        '15_STOCK_DISP': parseFloat((stock + transito).toFixed(2)),
        // Ventas
        '16_V3M':        parseFloat(v3m.toFixed(2)),
        '17_V6M':        parseFloat(v6m.toFixed(2)),
        '18_V12M':       parseFloat(v12m.toFixed(2)),
        '19_ULT_VENTA':  r['UltVenta'] || '',
        '20_DIAS_ULT':   parseInt(r['DiasUltVenta'] || 9999),
        // Cobertura
        '21_DIAS_COB':        diasCob,
        '22_DIAS_COB_TRANS':  diasCobTrans,
        '23_LT':              lt,
        '24_PUNTO_REORDEN':   puntoReorden,
        '25_FECHA_AGOT':      fechaAgot,
        // Indicadores
        '26_ROTACION':   rotacion,
        '27_TEND_PCT':   tendPct,
        '28_SEMAFORO':   semaforo,
        // Valor
        '29_VALOR_INV':  valorInv,
        '30_VALOR_EXCESO': valorExceso,
        // Compra
        '31_COMPRA_SUG':   compraSugerida,
        '32_INVERSION_SUG': inversionSug
      });
    });

    return {
      kpis: {
        'Artículos':        data.length,
        'AGOTADOS':         kpiAgotado,
        'CRÍTICOS':         kpiCritico,
        'EXCESOS':          kpiExceso,
        'Valor Inventario': Math.round(totalValorInv),
        'Exceso $':         Math.round(totalExceso),
        'Compra Sugerida $':Math.round(totalInversion)
      },
      resumenABC: resumenABC,
      data: data
    };

  } catch (e) { throw new Error("Error Rotación: " + e.message); }
}

/**
 * 3. AUDITORÍA PACKING LIST (LOGÍSTICA INVERSA)
 */
function getReportePackingList_(filtros) {
  const config = getDbConfig_();

  try {
    var fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().setDate(new Date().getDate()-30))).split(' ')[0];
    var fFin = filtros.fechaFin || formatDateISO_(new Date()).split(' ')[0];
    // Un rango al revés devuelve cero filas y se lee como "no hubo rutas".
    // Se invierte y se avisa, igual que hace la Cartera.
    var avisosRango = [];
    if (String(fIni) > String(fFin)) {
      var tmp = fIni; fIni = fFin; fFin = tmp;
      avisosRango.push('El rango estaba al revés: INICIO (' + fFin + ') era posterior a FIN (' + fIni + '). Se invirtieron para poder calcular.');
    }

    var filtroSucursalSQL = "";
    const suc = String(filtros.sucursal || "").trim();
    if (suc === '101' || suc === '102') {
        filtroSucursalSQL = "AND (env.SucursalID IN (101, 102) OR env.SucursalID IS NULL)";
    } else if (suc !== "") {
        filtroSucursalSQL = "AND env.SucursalID = " + suc;
    }

    function buildPackingBlock(db, fechaIni, fechaFin, filtroSuc) {
      return "SELECT '" + db + "' AS OrigenDB, env.EnvioID, env.SucursalID AS Alm, CONVERT(varchar(10), env.Fecha, 120) AS FechaRuta, env.Estado AS EstadoRuta, " +
        "COALESCE(ch.Nombre, 'Sin Chofer Asignado') AS Chofer, COALESCE(veh.Nombre, '-') AS Vehiculo, " +
        "ed.DocumentoID AS PedidoID, CONVERT(varchar(10), p.Fecha, 120) AS FechaPedido, " +
        "pd.ArticuloID, art.Nombre AS Descripcion, f.DocumentoID AS FacturaID, CONVERT(varchar(10), f.Fecha, 120) AS FechaFactura, " +
        "ISNULL(pd.Cantidad, 0) AS Cant_Pedida, ISNULL(pdc.Cantidad, 0) AS Cant_Confirmada, ISNULL(fd.Cantidad, 0) AS Cant_Facturada " +
        "FROM " + db + ".dbo.TvenFacturasEnviosDetalle AS ed WITH (NOLOCK) " +
        "INNER JOIN " + db + ".dbo.TvenFacturasEnvios AS env WITH (NOLOCK) ON ed.EnvioID = env.EnvioID " +
        "INNER JOIN " + db + ".dbo.TvenPedidosDetalle AS pd WITH (NOLOCK) ON ed.DocumentoID = pd.DocumentoID " +
        "INNER JOIN " + db + ".dbo.TvenPedidos AS p WITH (NOLOCK) ON ed.DocumentoID = p.DocumentoID " +
        "LEFT JOIN " + db + ".dbo.TvenPedidosDetalleConfirmados AS pdc WITH (NOLOCK) ON pd.DocumentoID = pdc.DocumentoID AND pd.ArticuloID = pdc.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TvenPedidosFacturas AS pf WITH (NOLOCK) ON pd.DocumentoID = pf.DocumentoIDPedido " +
        "LEFT JOIN " + db + ".dbo.TvenFacturas AS f WITH (NOLOCK) ON pf.DocumentoIDFactura = f.DocumentoID " +
        "LEFT JOIN " + db + ".dbo.TvenFacturasDetalle AS fd WITH (NOLOCK) ON f.DocumentoID = fd.DocumentoID AND pd.ArticuloID = fd.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TsupChoferes AS ch WITH (NOLOCK) ON env.ChoferID = ch.ChoferID " +
        "LEFT JOIN " + db + ".dbo.TsupVehiculos AS veh WITH (NOLOCK) ON env.VehiculoID = veh.VehiculoID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos AS art WITH (NOLOCK) ON pd.ArticuloID = art.ArticuloID " +
        "WHERE env.Fecha >= CONVERT(DATETIME, '" + fechaIni + " 00:00:00', 120) " +
          "AND env.Fecha <= CONVERT(DATETIME, '" + fechaFin + " 23:59:59', 120) " + filtroSuc + " ";
    }

    // Sin CTE: el bloque va como subconsulta en el FROM (mismo resultado).
    const q =
      "SELECT EnvioID, Alm, FechaRuta, EstadoRuta, Chofer, Vehiculo, PedidoID, FechaPedido, FechaFactura, " +
        "COALESCE(CAST(FacturaID AS VARCHAR), '-') AS FacturaID, " +
        "ArticuloID, COALESCE(Descripcion, 'Articulo Desconocido') AS Descripcion, " +
        "CASE WHEN FechaFactura IS NOT NULL THEN DATEDIFF(DAY, FechaPedido, FechaFactura) ELSE DATEDIFF(DAY, FechaPedido, GETDATE()) END AS Dias_Ciclo, " +
        "Cant_Pedida, Cant_Confirmada, Cant_Facturada, " +
        "CASE WHEN EstadoRuta = 'Completado' AND Cant_Confirmada = 0 AND Cant_Facturada = 0 THEN 'NO ENTREGADO' " +
          "WHEN Cant_Facturada = Cant_Pedida THEN '100% COMPLETO' WHEN Cant_Facturada = 0 THEN 'PENDIENTE FACT' " +
          "WHEN Cant_Facturada < Cant_Pedida THEN 'CORTE' WHEN Cant_Facturada > Cant_Pedida THEN 'EXCEDENTE' ELSE '-' END AS Calidad, " +
        "CASE WHEN Cant_Facturada = Cant_Confirmada THEN 'OK' " +
          "WHEN Cant_Facturada > 0 AND Cant_Confirmada = 0 THEN 'ALERTA: Fact s/Conf' " +
          "WHEN Cant_Facturada < Cant_Confirmada THEN 'ALERTA: Cargado NO Cobrado' " +
          "WHEN Cant_Facturada > Cant_Confirmada THEN 'ALERTA: Fact > Cargado' ELSE '-' END AS Audit, " +
        "CASE WHEN EstadoRuta = 'Completado' AND Cant_Confirmada = 0 AND Cant_Facturada = 0 THEN 'DESCARTADO' " +
          "WHEN EstadoRuta = 'Anulada' THEN 'ANULADA' WHEN FacturaID IS NULL THEN 'EN RUTA' ELSE 'PROCESADO' END AS Estatus, " +
        "CASE WHEN (EstadoRuta = 'Completado' AND Cant_Confirmada = 0 AND Cant_Facturada = 0) THEN 9 ELSE 1 END AS Sort_Index " +
      "FROM ( " +
        buildPackingBlock(config.dbDpe, fIni, fFin, filtroSucursalSQL) +
        "UNION ALL " +
        buildPackingBlock(config.dbSic, fIni, fFin, filtroSucursalSQL) +
      ") AS AuditoriaRuta " +
      "ORDER BY Chofer ASC, FechaRuta DESC, EnvioID DESC, Sort_Index ASC, Descripcion ASC";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    var kpiEnRuta = 0, kpiAlertas = 0, kpiDescartados = 0;

    rows.forEach(function(row) {
      const st = row['Estatus'] || "PROCESADO";
      if (st === 'EN RUTA') kpiEnRuta++;
      if (st === 'DESCARTADO') kpiDescartados++;
      if (String(row['Audit'] || '').includes('ALERTA')) kpiAlertas++;

      const fRuta = row['FechaRuta'] ? String(row['FechaRuta']).split(' ')[0] : "-";
      const valDias = row['Dias_Ciclo'] !== undefined ? row['Dias_Ciclo'] : "...";

      data.push({
        "CHOFER": row['Chofer'] || "Sin Asignar",
        "VEHICULO": row['Vehiculo'] || "-",
        "FECHA": fRuta,
        "PACKING": row['EnvioID'] || "-",
        "PEDIDO": row['PedidoID'] || "-",
        "FACTURA": row['FacturaID'] || "-",
        "DIAS": valDias,
        "ESTADO": st,
        "CODIGO": row['ArticuloID'] || "-",
        "DESC": row['Descripcion'] || "Item",
        "PED": parseFloat(row['Cant_Pedida']) || 0,
        "CNF": parseFloat(row['Cant_Confirmada']) || 0,
        "FAC": parseFloat(row['Cant_Facturada']) || 0,
        "AUDIT": row['Audit'] || "-",
        "CALIDAD": row['Calidad'] || "-",
        // Para la capa de carga (Controller_Sobreventa.js): almacén del packing, estado de la ruta y las dos fechas.
        "ALM": row['Alm'] !== undefined && row['Alm'] !== null ? String(row['Alm']).trim() : "",
        "ESTADO_RUTA": row['EstadoRuta'] || "",
        "F_PEDIDO": row['FechaPedido'] ? String(row['FechaPedido']).substring(0, 10) : "",
        "F_FACTURA": row['FechaFactura'] ? String(row['FechaFactura']).substring(0, 10) : ""
      });
    });

    // Capa de sobreventa (Controller_Sobreventa.js): reconstruye la existencia
    // que el SIC tenía al generar cada packing y marca lo despachado por encima.
    // Si el módulo no está instalado, el reporte sale igual que antes.
    var kpis = { "En Ruta": kpiEnRuta, "Alertas Audit": kpiAlertas, "Descartados": kpiDescartados };
    var sobre = (typeof _sobreventaEnriquecer_ === 'function') ? _sobreventaEnriquecer_(data, fIni, fFin, suc, config) : null;
    if (sobre) { kpis['Packings con sobreventa'] = sobre.packings; kpis['Líneas sobrevendidas'] = sobre.lineas; }
    // Capa de carga (Controller_Sobreventa.js): qué se cargó de cada línea, cuánto tardó la factura y si el producto que se
    // quedó se contó después. Si la capa no está o falla, el reporte sale igual que antes y lo dice.
    var carga = null;
    if (typeof _packingCarga_ === 'function') {
      try { carga = _packingCarga_(data, config); }
      catch (eCarga) { carga = { kpis: {}, avisos: ['La capa de carga no se pudo calcular (' + eCarga.message + '). El resto del reporte es válido.'] }; }
    }
    if (carga) Object.keys(carga.kpis || {}).forEach(function (k) { kpis[k] = carga.kpis[k]; });
    return { kpis: kpis, data: data, avisos: avisosRango.concat(sobre ? sobre.avisos : [], carga ? carga.avisos : []) };

  } catch (e) { throw new Error("Error Packing: " + e.message); }
}

/**
 * 4. HUESOS (INVENTARIO INMÓVIL)
 */
function getReporteHuesos_(filtros) {
  const config = getDbConfig_();
  try {
    const dias  = parseInt(filtros.dias) || 90;
    const suc   = String(filtros.sucursal || '').trim();
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g,"''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g,"''") + "'" : '';
    const almFilter = suc ? " AND ia.AlmacenID = " + parseInt(suc) : " AND ia.AlmacenID NOT IN (204)";

    const q =
      "WITH UltimaSalida AS ( " +
        "SELECT d.ArticuloID, MAX(d.MODIFICADO) AS Ultima " +
        "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "WHERE cm.Accion = 'Salida' " +
        "GROUP BY d.ArticuloID " +
        "UNION ALL " +
        "SELECT d2.ArticuloID, MAX(d2.MODIFICADO) AS Ultima " +
        "FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle d2 WITH (NOLOCK) " +
        "JOIN " + config.dbSic + ".dbo.TinvClaseMovimientos cm2 WITH (NOLOCK) ON d2.ClaseMovimientoID = cm2.ClaseMovimientoID " +
        "WHERE cm2.Accion = 'Salida' " +
        "GROUP BY d2.ArticuloID " +
      "), " +
      "UltSalidaMax AS ( " +
        "SELECT ArticuloID, MAX(Ultima) AS UltimaSalida FROM UltimaSalida GROUP BY ArticuloID " +
      "), " +
      "UltimoMov AS ( " +
        "SELECT ArticuloID, MAX(MODIFICADO) AS UltimoMovimiento " +
        "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle WITH (NOLOCK) " +
        "GROUP BY ArticuloID " +
        "UNION ALL " +
        "SELECT ArticuloID, MAX(MODIFICADO) AS UltimoMovimiento " +
        "FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle WITH (NOLOCK) " +
        "GROUP BY ArticuloID " +
      "), " +
      "UltMovMax AS ( " +
        "SELECT ArticuloID, MAX(UltimoMovimiento) AS UltimoMovimiento FROM UltimoMov GROUP BY ArticuloID " +
      "), " +
      "Stock AS ( " +
        "SELECT ia.ArticuloID, ia.AlmacenID, SUM(ia.Exist) AS Qty " +
        "FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes ia WITH (NOLOCK) " +
        "WHERE ia.Exist > 0" + almFilter + " " +
        "GROUP BY ia.ArticuloID, ia.AlmacenID " +
        "UNION ALL " +
        "SELECT ia2.ArticuloID, ia2.AlmacenID, SUM(ia2.Exist) AS Qty " +
        "FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes ia2 WITH (NOLOCK) " +
        "WHERE ia2.Exist > 0 AND ia2.AlmacenID = 102 " +
        (suc === '102' ? "" : (suc ? "AND 1=0 " : "")) +
        "GROUP BY ia2.ArticuloID, ia2.AlmacenID " +
      "), " +
      "StockTot AS ( " +
        "SELECT ArticuloID, SUM(Qty) AS Stock FROM Stock GROUP BY ArticuloID " +
      ") " +
      "SELECT TOP 2000 " +
        "ISNULL(lin.Nombre, 'SIN LINEA') AS Linea, " +
        "ISNULL(cls.Nombre, 'SIN CLASE') AS Clase, " +
        "a.Nombre AS Descripcion, " +
        "st.ArticuloID AS ID, " +
        "st.Stock, " +
        "ISNULL(a.CostoUltimo, 0) AS CostoUnit, " +
        "st.Stock * ISNULL(a.CostoUltimo, 0) AS ValorStock, " +
        "CONVERT(varchar(10), us.UltimaSalida, 120) AS UltimaSalida, " +
        "CONVERT(varchar(10), um.UltimoMovimiento, 120) AS UltimoMovimiento, " +
        "DATEDIFF(DAY, us.UltimaSalida, GETDATE()) AS DiasUltSalida, " +
        "DATEDIFF(DAY, um.UltimoMovimiento, GETDATE()) AS DiasUltMov " +
      "FROM StockTot st " +
      "JOIN " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) ON st.ArticuloID = a.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
      "LEFT JOIN UltSalidaMax us ON st.ArticuloID = us.ArticuloID " +
      "LEFT JOIN UltMovMax um ON st.ArticuloID = um.ArticuloID " +
      "WHERE a.Activo = 1 " + linea + clase + " " +
        "AND (us.UltimaSalida IS NULL OR us.UltimaSalida < DATEADD(DAY, -" + dias + ", GETDATE())) " +
      "ORDER BY CASE WHEN us.UltimaSalida IS NULL THEN 9999 ELSE DATEDIFF(DAY, us.UltimaSalida, GETDATE()) END DESC, " +
              "st.Stock * ISNULL(a.CostoUltimo, 0) DESC";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let kpiFantasma = 0, kpiInmovil = 0, totalValor = 0;

    rows.forEach(function(row) {
      var diasSalida = row['DiasUltSalida'] !== null && row['DiasUltSalida'] !== undefined
                      ? parseInt(row['DiasUltSalida']) : 9999;
      var diasMov    = row['DiasUltMov']   !== null && row['DiasUltMov']   !== undefined
                      ? parseInt(row['DiasUltMov'])    : 9999;
      var stock  = parseFloat(row['Stock'])      || 0;
      var costo  = parseFloat(row['CostoUnit'])  || 0;
      var valor  = parseFloat(row['ValorStock']) || 0;
      totalValor += valor;

      // Categorías de alerta:
      // FANTASMA: tiene stock pero NUNCA tuvo salida (posible inexistencia física)
      // INMÓVIL: tuvo salida alguna vez pero hace más de N días
      var alerta;
      if (diasSalida >= 9999) {
        alerta = 'FANTASMA';
        kpiFantasma++;
      } else {
        alerta = 'INMOVIL';
        kpiInmovil++;
      }

      data.push({
        '1_LINEA':       row['Linea']        || 'SIN LINEA',
        '2_CLASE':       row['Clase']        || 'SIN CLASE',
        '3_ID':          row['ID']           || '',
        '4_DESC':        row['Descripcion']  || '',
        '5_STOCK':       stock,
        '6_COSTO':       costo,
        '7_VALOR':       parseFloat(valor.toFixed(2)),
        '8_ULT_SALIDA':  row['UltimaSalida'] ? String(row['UltimaSalida']).split(' ')[0] : 'NUNCA',
        '9_ULT_MOV':     row['UltimoMovimiento'] ? String(row['UltimoMovimiento']).split(' ')[0] : 'NUNCA',
        '10_DIAS_SAL':   diasSalida === 9999 ? 9999 : diasSalida,
        '11_DIAS_MOV':   diasMov    === 9999 ? 9999 : diasMov,
        '12_ALERTA':     alerta
      });
    });

    var kpisHuesos = {
      'Sin Movimiento':      data.length,
      'FANTASMA (Sin salida)': kpiFantasma,
      'Valor Inmovilizado $':  Math.round(totalValor)
    };
    kpisHuesos['INMÓVIL (+' + dias + 'd)'] = kpiInmovil;

    return { kpis: kpisHuesos, data: data };

  } catch (e) { throw new Error("Error Huesos: " + e.message); }
}

/**
 * 5. AUDITORÍA ENTRADAS ERP
 * Recepciones del WMS contra las entradas de compra del ERP, renglón a renglón,
 * con la factura del proveedor al lado. La lógica vive en
 * Controller_AuditoriaRecepciones (getReporteAuditoriaRecepciones_).
 */
function getReporteAuditoriaERP_(filtros) {
  try { return getReporteAuditoriaRecepciones_(filtros); }
  catch (e) { throw new Error("Error Auditoría ERP: " + e.message); }
}

/**
 * 6. BITÁCORA DE AJUSTES (BUG DE ESQUEMA DE BASE DE DATOS CORREGIDO)
 * Se elimina la búsqueda de d.UsuarioID y se inyecta 'Sistema' por defecto.
 */
function getReporteAjustes_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date()).split(' ')[0];
    const fFin = filtros.fechaFin || fIni;
    const suc = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const artId = String(filtros.articuloId || '').trim();
    const artFilter = artId
      ? " AND (d.ArticuloID LIKE '%" + artId.replace(/'/g, "''") + "%' OR a.Nombre LIKE '%" + artId.replace(/'/g, "''") + "%')"
      : '';

    // C5: consolidar DPE + Optimar (UNION ALL). Almacenes disjuntos
    // (DPE 101/202/203, Optimar 102) -> el filtro por sucursal enruta a la BD correcta.
    function buildAjusteBlock(db) {
      return "SELECT " +
          "d.MODIFICADO AS _Ord, " +
          "CONVERT(varchar(10), d.MODIFICADO, 120) as Fecha, " +
          "d.AlmacenID as Sucursal, " +
          "cm.Nombre as Motivo, " +
          "cm.Accion as Accion, " +
          "ISNULL(lin.Nombre, 'SIN LINEA') AS Linea, " +
          "ISNULL(cls.Nombre, 'SIN CLASE') AS Clase, " +
          "ISNULL(art_m.Nombre, a.Nombre) as Producto, " +
          "d.ArticuloID as Codigo, " +
          "d.Cantidad, " +
          "ISNULL(art_m.CostoUltimo, a.CostoUltimo) * ISNULL(dep.Factor, 1) AS CostoUnit " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON d.ArticuloID = a.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
        "WHERE d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          "AND d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") " +
          almFilter + artFilter + " ";
    }

    const q =
      "SELECT TOP 3000 * FROM ( " +
        buildAjusteBlock(config.dbDpe) +
        "UNION ALL " +
        buildAjusteBlock(config.dbSic) +
      ") AjustesUnion " +
      "ORDER BY _Ord DESC";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    var impactoNeto = 0;
    const porMotivo = {};

    rows.forEach(function(row) {
      const cant    = parseFloat(row['Cantidad'])  || 0;
      const costo   = parseFloat(row['CostoUnit']) || 0;
      const accion  = String(row['Accion'] || '').toLowerCase();
      // Entradas = positivo (ganancia/recovery), Salidas = negativo (pérdida)
      const signo   = accion === 'entrada' ? 1 : -1;
      const impacto = parseFloat((signo * Math.abs(cant) * costo).toFixed(2));
      const motivo  = row['Motivo'] || '';
      impactoNeto  += impacto;

      if (!porMotivo[motivo]) porMotivo[motivo] = { movs: 0, impacto: 0 };
      porMotivo[motivo].movs++;
      porMotivo[motivo].impacto += impacto;

      data.push({
        "0_LINEA":   row['Linea']    || 'SIN LINEA',
        "1_CLASE":   row['Clase']    || 'SIN CLASE',
        "1_SUC":     parseInt(row['Sucursal']) || 0,
        "2_FECHA":   row['Fecha']    || '',
        "3_CODIGO":  row['Codigo']   || '',
        "4_PROD":    row['Producto'] || '',
        "5_MOTIVO":  motivo,
        "5_ACCION":  row['Accion']   || '',
        "6_CANT":    accion === 'entrada' ? Math.abs(cant) : -Math.abs(cant),
        "7_IMPACTO": impacto
      });
    });

    Object.keys(porMotivo).forEach(function(k) {
      porMotivo[k].impacto = parseFloat(porMotivo[k].impacto.toFixed(2));
    });

    return {
      kpis: { "Movimientos": data.length, "Impacto Neto RD$": parseFloat(impactoNeto.toFixed(2)) },
      porMotivo: porMotivo,
      data: data
    };

  } catch (e) {
    throw new Error("Error Ajustes: " + e.message);
  }
}

/**
 * 7. ERI POR CONTEO
 * Calcula el índice de exactitud de inventario de cada conteo cerrado/finalizado.
 * Fuente: WMS_Conteos_Header + WMS_Conteos_Detalle (Google Sheets).
 */
function getReporteERI_(filtros) {
  try {
    const ss = getWmsSheet_();
    const shH = ss.getSheetByName('WMS_Conteos_Header');
    const shD = ss.getSheetByName('WMS_Conteos_Detalle');
    if (!shH || shH.getLastRow() <= 1) return { kpis: { 'ERI Global': 'N/A', 'Conteos': 0, 'ERI < 95%': 0 }, data: [] };

    const dataH = shH.getDataRange().getDisplayValues().slice(1);
    const dataD = shD && shD.getLastRow() > 1 ? shD.getDataRange().getValues().slice(1) : [];

    const ESTADOS_MEDIBLES = new Set(['Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Exportado ERP', 'Completado', 'Ajustado']);

    // Métricas por conteo
    const metrics = {};
    dataD.forEach(r => {
      const cid = String(r[1]).trim();
      if (!metrics[cid]) metrics[cid] = { total: 0, diff: 0 };
      metrics[cid].total++;
      const fisico = parseFloat(r[12] || 0);
      const sistema = parseFloat(r[6] || 0);
      if (Math.abs(sistema - fisico) > 0.01) metrics[cid].diff++;
    });

    const fIni = filtros.fechaInicio ? new Date(filtros.fechaInicio + 'T00:00:00') : new Date(new Date().getTime() - 90 * 24 * 3600000);
    const fFin = filtros.fechaFin   ? new Date(filtros.fechaFin   + 'T23:59:59') : new Date();
    const suc  = String(filtros.sucursal || '').trim();

    const data = [];
    let sumaERI = 0, cntERI = 0, bajosERI = 0;

    dataH.forEach(r => {
      const id  = String(r[0]).trim();
      const est = String(r[5]).trim();
      if (!ESTADOS_MEDIBLES.has(est)) return;
      if (suc && String(r[4]).trim() !== suc) return;

      const fCreacion = r[1] ? new Date(r[1]) : null;
      if (fCreacion && (fCreacion < fIni || fCreacion > fFin)) return;

      const m   = metrics[id] || { total: 0, diff: 0 };
      const eri = m.total > 0 ? parseFloat(((m.total - m.diff) / m.total * 100).toFixed(1)) : null;

      if (eri !== null) {
        sumaERI += eri;
        cntERI++;
        if (eri < 95) bajosERI++;
      }

      data.push({
        '1_FECHA':     r[1] ? String(r[1]).split(' ')[0] : '',
        '2_ID':        id,
        '3_TIPO':      r[2] || '',
        '4_REFERENCIA':r[3] || '',
        '5_ALMACEN':   r[4] || '',
        '6_ESTADO':    est,
        '7_USUARIO':   r[6] || '',
        '8_ITEMS':     m.total,
        '9_DIFFS':     m.diff,
        '10_ERI':      eri !== null ? eri : null
      });
    });

    // Ordenar: peores ERI primero
    data.sort((a, b) => {
      const ea = a['10_ERI'] !== null ? a['10_ERI'] : 100;
      const eb = b['10_ERI'] !== null ? b['10_ERI'] : 100;
      return ea - eb;
    });

    // Formato de visualización después de ordenar
    data.forEach(d => { d['10_ERI'] = d['10_ERI'] !== null ? d['10_ERI'] + '%' : 'N/A'; });

    const eriGlobal = cntERI > 0 ? (sumaERI / cntERI).toFixed(1) : 0;
    return {
      kpis: { 'ERI Global': eriGlobal + '%', 'Conteos Analizados': cntERI, 'ERI < 95%': bajosERI },
      data: data
    };
  } catch(e) { throw new Error("Error ERI: " + e.message); }
}


/**
 * 8. MERMA POR CLASE (Ajustes Positivos y Negativos) — con detalle de producto
 * Agrupa por Línea → Clase → TipoAjuste → Almacén → Producto Master.
 * Usa cm.Accion para clasificar correctamente Entradas vs Salidas.
 */
function getReporteMermaClase_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 30 * 24 * 3600000)).split(' ')[0];
    const fFin = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];

    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'" : '';
    const suc   = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';

    function buildMermaBlock(db) {
      return "SELECT " +
        "ISNULL(cls.Nombre, 'SIN CLASE') AS Clase, " +
        "ISNULL(lin.Nombre, 'SIN LINEA') AS Linea, " +
        "cm.Nombre AS TipoAjuste, " +
        "d.AlmacenID, " +
        "COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster, " +
        "MAX(ISNULL(art_m.Nombre, art.Nombre)) AS NombreProducto, " +
        "MAX(ISNULL(art_m.CostoUltimo, art.CostoUltimo)) AS CostoUnit, " +
        "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE 0 END) AS TotalPositivo, " +
        "SUM(CASE WHEN cm.Accion <> 'Entrada' THEN d.Cantidad ELSE 0 END) AS TotalNegativo, " +
        "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE -d.Cantidad END) AS NetoAjuste " +
      "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
      "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
      "JOIN " + db + ".dbo.TinvArticulos art WITH (NOLOCK) ON d.ArticuloID = art.ArticuloID " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
      "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
      "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
      "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
      "WHERE d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") " +
        "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
        almFilter + linea + clase + " " +
      "GROUP BY cls.Nombre, lin.Nombre, cm.Nombre, d.AlmacenID, COALESCE(dep.MasterID, d.ArticuloID) ";
    }

    const q =
      "WITH MermaConsolidada AS ( " +
        buildMermaBlock(config.dbDpe) +
        "UNION ALL " +
        buildMermaBlock(config.dbSic) +
      ") " +
      "SELECT TOP 3000 Linea, Clase, TipoAjuste, AlmacenID, ArticuloMaster, " +
        "MAX(NombreProducto) AS NombreProducto, " +
        "MAX(CostoUnit) AS CostoUnit, " +
        "SUM(TotalPositivo) AS TotalPositivo, " +
        "SUM(TotalNegativo) AS TotalNegativo, " +
        "SUM(NetoAjuste) AS NetoAjuste " +
      "FROM MermaConsolidada " +
      "GROUP BY Linea, Clase, TipoAjuste, AlmacenID, ArticuloMaster " +
      "ORDER BY Linea, Clase, TipoAjuste, MAX(NombreProducto)";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let totalPos = 0, totalNeg = 0;
    let totalNetoRD = 0;

    rows.forEach(function(r) {
      const pos   = parseFloat(r['TotalPositivo']) || 0;
      const neg   = parseFloat(r['TotalNegativo']) || 0;
      const neto  = parseFloat(r['NetoAjuste'])    || 0;
      const costo = parseFloat(r['CostoUnit'])     || 0;
      const netoRD = parseFloat((neto * costo).toFixed(2));
      totalPos += pos;
      totalNeg += neg;
      totalNetoRD += netoRD;
      data.push({
        '0_ID':     r['ArticuloMaster']  || '',
        '1_PROD':   r['NombreProducto']  || '',
        '2_LINEA':  r['Linea']           || 'SIN LINEA',
        '3_CLASE':  r['Clase']           || 'SIN CLASE',
        '4_TIPO':   r['TipoAjuste']      || '',
        '5_ALM':    parseInt(r['AlmacenID']) || 0,
        '6_POS':    parseFloat(pos.toFixed(2)),
        '7_NEG':    parseFloat(neg.toFixed(2)),
        '8_NETO':   parseFloat(neto.toFixed(2)),
        '9_COSTO':  parseFloat(costo.toFixed(2)),
        '10_NETORD': netoRD
      });
    });

    return {
      kpis: {
        'Total Ajustes +': Math.round(totalPos),
        'Total Ajustes -': Math.round(totalNeg),
        'Neto': Math.round(totalPos - totalNeg),
        'Neto RD$': Math.round(totalNetoRD),
        'Productos Afectados': new Set(data.map(d => d['0_ID'])).size
      },
      data: data
    };
  } catch(e) { throw new Error("Error Merma: " + e.message); }
}


/**
 * 9. INVENTARIO EN TRÁNSITO (101↔102)
 * Detecta ajustes ClaseMovimientoID 27-30 sin movimiento complementario
 * en la misma semana ISO (PENDIENTE = posible tránsito no recibido).
 */
function getReporteTransito_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 90 * 24 * 3600000)).split(' ')[0];
    const fFin = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];
    const suc  = String(filtros.sucursal || '').trim();
    const sucFilter = suc ? " AND OrderDet.SucursalID = " + parseInt(suc) : '';
    const linea = filtros.linea ? " AND Lines.Nombre = '" + filtros.linea.replace(/'/g,"''") + "'" : '';
    const clase = filtros.clase ? " AND Cls.Nombre = '" + filtros.clase.replace(/'/g,"''") + "'" : '';

    const q =
      "WITH OrdenesConEstatus AS ( " +
        "SELECT " +
          "OrderDet.OrdenID, " +
          "ISNULL(Sup.Nombre, 'Sin Proveedor') AS Proveedor, " +
          "Orders.ReferenciaID, " +
          "OrderDet.SucursalID, " +
          "CAST(Orders.Fecha AS DATE) AS FechaOrden, " +
          "OrderDet.ArticuloID, " +
          "ISNULL(art_m.Nombre, Inv.Nombre) AS NombreArticulo, " +
          "ISNULL(Lines.Nombre, 'SIN LINEA') AS Linea, " +
          "ISNULL(Cls.Nombre, 'SIN CLASE') AS Clase, " +
          "ISNULL(ISNULL(art_m.CostoUltimo, Inv.CostoUltimo), 0) AS CostoUnit, " +
          "OrderDet.Cantidad AS CantOrden, " +
          "ISNULL(Rec.TotalRecibido, 0) AS TotalRecibido, " +
          "(OrderDet.Cantidad - ISNULL(Rec.TotalRecibido, 0)) AS Pendiente " +
        "FROM " + config.dbDpe + ".dbo.TsupOrdenesComprasDetalle AS OrderDet WITH (NOLOCK) " +
        "JOIN " + config.dbDpe + ".dbo.TsupOrdenesCompras AS Orders WITH (NOLOCK) ON OrderDet.OrdenID = Orders.OrdenID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos AS Inv WITH (NOLOCK) ON OrderDet.ArticuloID = Inv.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON OrderDet.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas AS Lines WITH (NOLOCK) ON Inv.LineaID = Lines.LineaID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases AS Cls WITH (NOLOCK) ON Inv.ClaseID = Cls.ClaseID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TsupProveedores AS Sup WITH (NOLOCK) ON Orders.ProveedorID = Sup.ProveedorID " +
        "LEFT JOIN ( " +
          "SELECT TRM.OrdenID, TRD.ArticuloID, SUM(TRD.Cantidad) AS TotalRecibido " +
          "FROM " + config.dbDpe + ".dbo.TsupRecepcionMercanciasDetalle AS TRD WITH (NOLOCK) " +
          "JOIN " + config.dbDpe + ".dbo.TsupRecepcionMercancias AS TRM WITH (NOLOCK) ON TRD.RecepcionID = TRM.RecepcionID " +
          "GROUP BY TRM.OrdenID, TRD.ArticuloID " +
        ") AS Rec ON OrderDet.ArticuloID = Rec.ArticuloID AND OrderDet.OrdenID = Rec.OrdenID " +
        "WHERE Orders.Estado = 'Abierta' " +
          "AND CAST(Orders.Fecha AS DATE) >= '" + fIni + "' " +
          "AND CAST(Orders.Fecha AS DATE) <= '" + fFin + "' " +
          sucFilter + linea + clase + " " +
      ") " +
      "SELECT TOP 2000 " +
        "OrdenID, Proveedor, ReferenciaID, SucursalID, FechaOrden, " +
        "ArticuloID, NombreArticulo, Linea, Clase, CostoUnit, " +
        "CantOrden, TotalRecibido, Pendiente, " +
        "Pendiente * CostoUnit AS MontoPendiente, " +
        "DATEDIFF(DAY, FechaOrden, GETDATE()) AS DiasAntiguedad " +
      "FROM OrdenesConEstatus " +
      "WHERE Pendiente > 0.001 " +
      "ORDER BY Proveedor, OrdenID, NombreArticulo";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    var totalPendiente = 0, totalMonto = 0;
    var ordenes = new Set(), proveedores = new Set();

    rows.forEach(function(r) {
      var pendiente = parseFloat(r['Pendiente']) || 0;
      var monto     = parseFloat(r['MontoPendiente']) || 0;
      totalPendiente += pendiente;
      totalMonto     += monto;
      ordenes.add(String(r['OrdenID']));
      proveedores.add(String(r['Proveedor']));

      data.push({
        '1_PROVEEDOR':    r['Proveedor']     || 'Sin Proveedor',
        '2_ORDEN':        r['OrdenID']       || '',
        '3_REF':          r['ReferenciaID']  || '',
        '4_FECHA_ORDEN':  r['FechaOrden'] ? String(r['FechaOrden']).split(' ')[0] : '',
        '5_DIAS':         parseInt(r['DiasAntiguedad']) || 0,
        '6_SUC':          parseInt(r['SucursalID']) || 0,
        '7_LINEA':        r['Linea']         || 'SIN LINEA',
        '8_CLASE':        r['Clase']         || 'SIN CLASE',
        '9_ID':           r['ArticuloID']    || '',
        '10_DESC':        r['NombreArticulo'] || '',
        '11_CANT_ORD':    parseFloat(r['CantOrden'])      || 0,
        '12_RECIBIDO':    parseFloat(r['TotalRecibido'])  || 0,
        '13_PENDIENTE':   parseFloat(pendiente.toFixed(2)),
        '14_COSTO':       parseFloat(r['CostoUnit'])      || 0,
        '15_MONTO':       parseFloat(monto.toFixed(2))
      });
    });

    return {
      kpis: {
        'Líneas Pendientes': data.length,
        'Órdenes Abiertas':  ordenes.size,
        'Proveedores':       proveedores.size,
        'Monto en Tránsito $': Math.round(totalMonto)
      },
      data: data
    };
  } catch(e) { throw new Error("Error Tránsito: " + e.message); }
}


/**
 * 10. PRODUCTOS OBSOLETOS / CANDIDATOS A DESACTIVAR
 * Considera la relación Master/Dependiente: si un dependiente no tiene movimiento
 * pero su Master sí, NO se considera obsoleto (el Kardex se registra en el Master).
 * Umbral configurable vía filtros.dias (default 180 días).
 */
function getReporteObsoletos_(filtros) {
  const config = getDbConfig_();
  try {
    const dias = parseInt(filtros.dias) || 180;
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'" : '';

    const q =
      "WITH UltimoMovimiento AS ( " +
        "SELECT ArticuloID, MAX(MODIFICADO) AS UltimaFecha " +
        "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle WITH (NOLOCK) " +
        "GROUP BY ArticuloID " +
        "UNION ALL " +
        "SELECT ArticuloID, MAX(MODIFICADO) AS UltimaFecha " +
        "FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle WITH (NOLOCK) " +
        "GROUP BY ArticuloID " +
      "), " +
      "UltMovMax AS ( " +
        "SELECT ArticuloID, MAX(UltimaFecha) AS UltimaFecha " +
        "FROM UltimoMovimiento GROUP BY ArticuloID " +
      "), " +
      "StockDpe AS ( " +
        "SELECT ArticuloID, SUM(Exist) AS Stock " +
        "FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
        "WHERE Exist > 0 AND AlmacenID NOT IN (204, 102) " +
        "GROUP BY ArticuloID " +
      "), " +
      "StockSic AS ( " +
        "SELECT ArticuloID, SUM(Exist) AS Stock " +
        "FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
        "WHERE Exist > 0 AND AlmacenID = 102 " +
        "GROUP BY ArticuloID " +
      "), " +
      "StockConsolidado AS ( " +
        "SELECT ArticuloID, SUM(Stock) AS Stock FROM ( " +
          "SELECT ArticuloID, Stock FROM StockDpe " +
          "UNION ALL " +
          "SELECT ArticuloID, Stock FROM StockSic " +
        ") x GROUP BY ArticuloID " +
      "), " +
      "Dependientes AS ( " +
        "SELECT ArticuloID, MasterID " +
        "FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) " +
      ") " +
      "SELECT TOP 2000 " +
        "COALESCE(dep.MasterID, s.ArticuloID) AS MasterID, " +
        "MAX(ISNULL(art_m.Nombre, art.Nombre)) AS Nombre, " +
        "MAX(ISNULL(cls.Nombre, 'SIN CLASE')) AS Clase, " +
        "MAX(ISNULL(lin.Nombre, 'SIN LINEA')) AS Linea, " +
        "SUM(s.Stock) AS Stock, " +
        "MAX(ISNULL(art_m.CostoUltimo, art.CostoUltimo)) AS CostoUnit, " +
        "SUM(s.Stock) * MAX(ISNULL(art_m.CostoUltimo, art.CostoUltimo)) AS ValorInventario, " +
        "CONVERT(varchar(10), MAX(COALESCE(um.UltimaFecha, um_master.UltimaFecha)), 120) AS UltimaFecha, " +
        "DATEDIFF(DAY, MAX(COALESCE(um.UltimaFecha, um_master.UltimaFecha)), GETDATE()) AS DiasInmovil " +
      "FROM StockConsolidado s " +
      "JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON s.ArticuloID = art.ArticuloID " +
      "LEFT JOIN Dependientes dep ON art.ArticuloID = dep.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
      "LEFT JOIN UltMovMax um        ON s.ArticuloID = um.ArticuloID " +
      "LEFT JOIN UltMovMax um_master ON dep.MasterID  = um_master.ArticuloID " +
      "WHERE art.Activo = 1 " + linea + clase + " " +
      "GROUP BY COALESCE(dep.MasterID, s.ArticuloID) " +
      "HAVING DATEDIFF(DAY, MAX(COALESCE(um.UltimaFecha, um_master.UltimaFecha)), GETDATE()) >= " + dias + " " +
        "OR MAX(COALESCE(um.UltimaFecha, um_master.UltimaFecha)) IS NULL " +
      "ORDER BY DiasInmovil DESC, ValorInventario DESC";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let totalValor = 0;
    let count365 = 0;

    rows.forEach(function(r) {
      const diasInmovil = parseInt(r['DiasInmovil']) || 9999;
      const stock = parseFloat(r['Stock']) || 0;
      const valor = parseFloat(r['ValorInventario']) || 0;
      totalValor += valor;
      if (diasInmovil >= 365) count365++;

      const categoria = diasInmovil >= 365 ? 'OBSOLETO' : 'CANDIDATO';

      data.push({
        '1_CATEGORIA':  categoria,
        '2_LINEA':      r['Linea']     || '',
        '3_CLASE':      r['Clase']     || '',
        '4_DESC':       r['Nombre']    || '',
        '5_ID':         r['MasterID']  || '',
        '6_ULT_MOV':    r['UltimaFecha'] ? String(r['UltimaFecha']).split(' ')[0] : 'NUNCA',
        '7_DIAS':       diasInmovil === 9999 ? 9999 : diasInmovil,
        '8_STOCK':      parseFloat(stock.toFixed(2)),
        '9_VALOR':      parseFloat(valor.toFixed(2))
      });
    });

    return {
      kpis: {
        'Candidatos a Desactivar': data.length,
        'Obsoletos (+365d)':       count365,
        'Valor Inmovilizado $':    Math.round(totalValor)
      },
      data: data
    };
  } catch(e) { throw new Error("Error Obsoletos: " + e.message); }
}


/**
 * 12. KARDEX DIARIO
 * Muestra los movimientos de inventario agrupados por Día + Producto Master
 * + Tipo de Movimiento. Incluye entradas, salidas y neto.
 * Fuentes: TinvMovimientosDetalle en DPE y SIC.
 * Filtros: fechaInicio, fechaFin, sucursal, linea, clase.
 * Default: últimos 7 días.
 */
function getReporteKardexDiario_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 7 * 24 * 3600000)).split(' ')[0];
    const fFin = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];
    const suc  = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'" : '';

    function buildKardexBlock(db) {
      return (
        "SELECT " +
          "CONVERT(varchar(10), d.MODIFICADO, 23) AS Fecha, " +
          "d.AlmacenID, " +
          "COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster, " +
          "MAX(ISNULL(art_m.Nombre, art.Nombre)) AS Nombre, " +
          "MAX(ISNULL(lin.Nombre, 'SIN LINEA')) AS Linea, " +
          "MAX(ISNULL(cls.Nombre, 'SIN CLASE')) AS Clase, " +
          "cm.Nombre AS TipoMovimiento, " +
          "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE 0 END) AS Entradas, " +
          "SUM(CASE WHEN cm.Accion <> 'Entrada' THEN d.Cantidad ELSE 0 END) AS Salidas, " +
          "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE -d.Cantidad END) AS Neto, " +
          "COUNT(*) AS NumMov " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "JOIN " + db + ".dbo.TinvArticulos art WITH (NOLOCK) ON d.ArticuloID = art.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
        "WHERE d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          almFilter + linea + clase + " " +
        "GROUP BY CONVERT(varchar(10), d.MODIFICADO, 23), d.AlmacenID, " +
          "COALESCE(dep.MasterID, d.ArticuloID), cm.Nombre "
      );
    }

    const q =
      "WITH KardexConsolidado AS ( " +
        buildKardexBlock(config.dbDpe) +
        "UNION ALL " +
        buildKardexBlock(config.dbSic) +
      ") " +
      "SELECT TOP 3000 " +
        "Fecha, AlmacenID, ArticuloMaster, " +
        "MAX(Nombre) AS Nombre, MAX(Linea) AS Linea, MAX(Clase) AS Clase, " +
        "TipoMovimiento, " +
        "SUM(Entradas) AS Entradas, SUM(Salidas) AS Salidas, " +
        "SUM(Neto) AS Neto, SUM(NumMov) AS NumMov " +
      "FROM KardexConsolidado " +
      "GROUP BY Fecha, AlmacenID, ArticuloMaster, TipoMovimiento " +
      "ORDER BY Fecha DESC, MAX(Nombre), AlmacenID";

    const rows = ejecutarConsultaSQL_(q);
    // Agrupar por Producto Master — estructura: producto con movimientos anidados
    const productMap = {};
    let totalEnt = 0, totalSal = 0;

    rows.forEach(function(r) {
      const artId = r['ArticuloMaster'] || '';
      const ent   = parseFloat(r['Entradas']) || 0;
      const sal   = parseFloat(r['Salidas'])  || 0;
      const neto  = parseFloat(r['Neto'])     || 0;
      const nmov  = parseInt(r['NumMov'])     || 0;
      totalEnt += ent;
      totalSal += sal;

      if (!productMap[artId]) {
        productMap[artId] = {
          id: artId,
          nombre: r['Nombre']  || '',
          linea:  r['Linea']   || '',
          clase:  r['Clase']   || '',
          totalEnt: 0, totalSal: 0, totalNeto: 0, totalMov: 0,
          movimientos: []
        };
      }
      const p = productMap[artId];
      p.totalEnt  += ent;
      p.totalSal  += sal;
      p.totalNeto += neto;
      p.totalMov  += nmov;
      p.movimientos.push({
        fecha: r['Fecha']          || '',
        alm:   parseInt(r['AlmacenID']) || 0,
        tipo:  r['TipoMovimiento'] || '',
        ent:   parseFloat(ent.toFixed(2)),
        sal:   parseFloat(sal.toFixed(2)),
        neto:  parseFloat(neto.toFixed(2)),
        nmov:  nmov
      });
    });

    const data = Object.values(productMap);
    // Ordenar: mayor impacto absoluto primero
    data.sort(function(a, b) { return Math.abs(b.totalNeto) - Math.abs(a.totalNeto); });
    // Movimientos de cada producto: más reciente primero
    data.forEach(function(p) {
      p.movimientos.sort(function(a, b) { return b.fecha.localeCompare(a.fecha); });
      p.totalEnt  = parseFloat(p.totalEnt.toFixed(2));
      p.totalSal  = parseFloat(p.totalSal.toFixed(2));
      p.totalNeto = parseFloat(p.totalNeto.toFixed(2));
    });

    return {
      kpis: {
        'Productos con Movimiento': data.length,
        'Total Entradas': Math.round(totalEnt),
        'Total Salidas':  Math.round(totalSal),
        'Neto':           Math.round(totalEnt - totalSal)
      },
      data: data
    };
  } catch(e) { throw new Error("Error Kardex Diario: " + e.message); }
}


/**
 * 13. KARDEX SEMANAL (Resumen por ISO Week × Producto Master)
 * Agrupa todos los movimientos por semana ISO y Artículo Master.
 * Separa Entradas, Salidas, Ajustes Positivos y Ajustes Negativos.
 * Fuentes: TinvMovimientosDetalle en DPE y SIC.
 * Default: últimas 4 semanas.
 */
function getReporteKardexSemanal_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 28 * 24 * 3600000)).split(' ')[0];
    const fFin = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];
    const suc  = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'" : '';

    function buildSemanalBlock(db) {
      return (
        "SELECT " +
          "YEAR(d.MODIFICADO) AS Anio, " +
          "DATEPART(ISO_WEEK, d.MODIFICADO) AS SemanaISO, " +
          "COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster, " +
          "MAX(ISNULL(art_m.Nombre, art.Nombre)) AS Nombre, " +
          "MAX(ISNULL(lin.Nombre, 'SIN LINEA')) AS Linea, " +
          "MAX(ISNULL(cls.Nombre, 'SIN CLASE')) AS Clase, " +
          // Entradas y Salidas = movimientos de recepción/despacho (no ajustes manuales)
          "SUM(CASE WHEN cm.Accion = 'Entrada' AND d.ClaseMovimientoID NOT IN (" + SQL_AJUSTES_MANUALES + ") THEN d.Cantidad ELSE 0 END) AS Entradas, " +
          "SUM(CASE WHEN cm.Accion <> 'Entrada' AND d.ClaseMovimientoID NOT IN (" + SQL_AJUSTES_MANUALES + ") THEN d.Cantidad ELSE 0 END) AS Salidas, " +
          // Ajustes manuales separados
          "SUM(CASE WHEN d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") AND cm.Accion = 'Entrada' THEN d.Cantidad ELSE 0 END) AS AjPos, " +
          "SUM(CASE WHEN d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") AND cm.Accion <> 'Entrada' THEN d.Cantidad ELSE 0 END) AS AjNeg, " +
          "SUM(d.Cantidad) AS Neto, " +
          "COUNT(*) AS NumMov " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "JOIN " + db + ".dbo.TinvArticulos art WITH (NOLOCK) ON d.ArticuloID = art.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
        "WHERE d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          almFilter + linea + clase + " " +
        "GROUP BY YEAR(d.MODIFICADO), DATEPART(ISO_WEEK, d.MODIFICADO), " +
          "COALESCE(dep.MasterID, d.ArticuloID) "
      );
    }

    const q =
      "WITH KardexSemanal AS ( " +
        buildSemanalBlock(config.dbDpe) +
        "UNION ALL " +
        buildSemanalBlock(config.dbSic) +
      ") " +
      "SELECT TOP 2000 " +
        "Anio, SemanaISO, " +
        "CAST(Anio AS varchar(4)) + '-W' + RIGHT('0' + CAST(SemanaISO AS varchar(2)), 2) AS Semana, " +
        "ArticuloMaster, MAX(Nombre) AS Nombre, MAX(Linea) AS Linea, MAX(Clase) AS Clase, " +
        "SUM(Entradas) AS Entradas, SUM(Salidas) AS Salidas, " +
        "SUM(AjPos) AS AjPos, SUM(AjNeg) AS AjNeg, " +
        "SUM(Neto) AS Neto, SUM(NumMov) AS NumMov " +
      "FROM KardexSemanal " +
      "GROUP BY Anio, SemanaISO, ArticuloMaster " +
      "ORDER BY Anio DESC, SemanaISO DESC, MAX(Nombre)";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let totalEnt = 0, totalSal = 0, totalAjPos = 0, totalAjNeg = 0;

    rows.forEach(function(r) {
      const ent   = parseFloat(r['Entradas']) || 0;
      const sal   = parseFloat(r['Salidas'])  || 0;
      const ajPos = parseFloat(r['AjPos'])    || 0;
      const ajNeg = parseFloat(r['AjNeg'])    || 0;
      totalEnt   += ent;
      totalSal   += sal;
      totalAjPos += ajPos;
      totalAjNeg += ajNeg;
      data.push({
        '1_SEMANA':  r['Semana']         || '',
        '2_ID':      r['ArticuloMaster'] || '',
        '3_DESC':    r['Nombre']         || '',
        '4_LINEA':   r['Linea']          || '',
        '5_CLASE':   r['Clase']          || '',
        '6_ENT':     parseFloat(ent.toFixed(2)),
        '7_SAL':     parseFloat(sal.toFixed(2)),
        '8_AJ_POS':  parseFloat(ajPos.toFixed(2)),
        '9_AJ_NEG':  parseFloat(ajNeg.toFixed(2)),
        '10_NETO':   parseFloat((parseFloat(r['Neto']) || 0).toFixed(2)),
        '11_NMOV':   parseInt(r['NumMov']) || 0
      });
    });

    return {
      kpis: {
        'Registros':      data.length,
        'Entradas':       Math.round(totalEnt),
        'Salidas':        Math.round(totalSal),
        'Aj. Positivos':  Math.round(totalAjPos),
        'Aj. Negativos':  Math.round(totalAjNeg)
      },
      data: data
    };
  } catch(e) { throw new Error("Error Kardex Semanal: " + e.message); }
}


/**
 * 15. REPORTE SEMANAL — CIERRES WMS vs AJUSTES ERP
 * Compara las diferencias de conteos "Cerrado con Ajuste" vs los ajustes
 * reales registrados en el ERP (ClaseMovimientoID 8,9,17,18,23) en el mismo
 * período y almacén. Permite detectar diferencias no ajustadas en el sistema.
 *
 * Filtros: fechaInicio, fechaFin, sucursal
 * Default: últimos 7 días.
 */
function getReporteCierresVsERP_(filtros) {
  const config = getDbConfig_();

  const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 7 * 24 * 3600000)).split(' ')[0];
  const fFin = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];
  const suc  = String(filtros.sucursal || '').trim();

  // Constante específica: solo tipos de ajuste usados para conciliar diferencias de conteo
  const SQL_CONCILIACION = "8, 9, 17, 18, 23";

  try {
    // ── PARTE 1: WMS — conteos Cerrado con Ajuste con diferencias ────────────
    const ss = getWmsSheet_();
    const shH = ss.getSheetByName('WMS_Conteos_Header');
    const shD = ss.getSheetByName('WMS_Conteos_Detalle');
    if (!shH || shH.getLastRow() <= 1) return { kpis: {}, data: [] };

    const dataH = shH.getDataRange().getValues().slice(1);
    const dataD = shD && shD.getLastRow() > 1 ? shD.getDataRange().getValues().slice(1) : [];

    const fIniDate = new Date(fIni + 'T00:00:00');
    const fFinDate = new Date(fFin + 'T23:59:59');

    // Todos los estados que representan un conteo finalizado
    const ESTADOS_CERRADO = new Set(['Cerrado con Ajuste', 'Finalizado', 'Cerrado', 'Exportado ERP', 'Completado', 'Ajustado']);

    // Construir mapa padre → hijo para navegar cadena de recuentos
    const childOf = {};  // parentId → childId
    dataH.forEach(function(r) {
      const parentId = String(r[14] || '').trim();
      if (parentId) childOf[parentId] = String(r[0]).trim();
    });

    function getFinalConteoId(startId) {
      var current = startId;
      var safety = 0;
      while (childOf[current] && safety < 10) { current = childOf[current]; safety++; }
      return current;
    }

    // Recopilar conteos RAÍZ (sin padre) en el período con estado cerrado
    // Mapear finalConteoId → { originalId, fecha, almacen }
    const conteosMap = {};

    dataH.forEach(function(r) {
      const estado = String(r[5]).trim();
      if (!ESTADOS_CERRADO.has(estado)) return;
      const almacen = String(r[4]).trim();
      if (suc && almacen !== suc) return;
      const parentId = String(r[14] || '').trim();
      if (parentId) return; // solo raíces
      const fechaRef = r[8] ? new Date(r[8]) : (r[1] ? new Date(r[1]) : null);
      if (!fechaRef || fechaRef < fIniDate || fechaRef > fFinDate) return;
      const id = String(r[0]).trim();
      const finalId = getFinalConteoId(id);
      conteosMap[finalId] = {
        originalId: id,
        fecha: String(r[8] || r[1] || '').split(' ')[0],
        almacen: almacen
      };
    });

    // Recolectar diferencias desde el ÚLTIMO conteo de cada cadena
    const wmsDiffs = {};
    dataD.forEach(function(r) {
      const cid = String(r[1]).trim();
      if (!conteosMap[cid]) return;
      const meta  = conteosMap[cid];
      const artId = String(r[2]).replace(/'/g, '').trim();
      const diff  = parseFloat(r[14]) || 0;   // index 14 = diferencia calculada
      if (Math.abs(diff) < 0.001) return;

      if (!wmsDiffs[artId]) {
        wmsDiffs[artId] = { diffWMS: 0, desc: String(r[3] || ''),
                            conteoId: meta.originalId,
                            fecha: meta.fecha, almacen: meta.almacen };
      }
      wmsDiffs[artId].diffWMS += diff;
    });

    if (Object.keys(wmsDiffs).length === 0) {
      return { kpis: { 'Sin Cierres con Ajuste': 0 }, data: [] };
    }

    // ── PARTE 2: ERP — ajustes de conciliación en el mismo período ───────────
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';

    function buildERP(db) {
      return (
        "SELECT COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster, " +
          "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE -d.Cantidad END) AS CantidadNeta " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "WHERE d.ClaseMovimientoID IN (" + SQL_CONCILIACION + ") " +
          "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          almFilter + " " +
        "GROUP BY COALESCE(dep.MasterID, d.ArticuloID) "
      );
    }

    const qERP =
      "WITH ERPAjustes AS (" +
        buildERP(config.dbDpe) +
        "UNION ALL " +
        buildERP(config.dbSic) +
      ") " +
      "SELECT ArticuloMaster, SUM(CantidadNeta) AS CantidadNeta " +
      "FROM ERPAjustes " +
      "GROUP BY ArticuloMaster";

    const erpRows = ejecutarConsultaSQL_(qERP);
    const erpMap = {};
    erpRows.forEach(function(r) {
      const id = String(r['ArticuloMaster'] || '').trim();
      erpMap[id] = parseFloat(r['CantidadNeta']) || 0;
    });

    // ── PARTE 3: Cruzar y construir resultado ────────────────────────────────
    const data = [];
    let sinAjuste = 0, conciliados = 0, brechas = 0;

    Object.entries(wmsDiffs).forEach(function([artId, wms]) {
      const ajusteERP = erpMap[artId] !== undefined ? erpMap[artId] : null;
      const brecha = ajusteERP !== null ? parseFloat((wms.diffWMS - ajusteERP).toFixed(2)) : null;

      let estado;
      if (ajusteERP === null) {
        estado = 'SIN AJUSTE ERP'; sinAjuste++;
      } else if (Math.abs(brecha) < 0.01) {
        estado = 'CONCILIADO'; conciliados++;
      } else {
        estado = 'BRECHA'; brechas++;
      }

      data.push({
        '1_FECHA':      wms.fecha,
        '2_ALM':        wms.almacen,
        '3_CONTEO':     wms.conteoId,
        '4_ID':         artId,
        '5_DESC':       wms.desc,
        '6_DIFF_WMS':   parseFloat(wms.diffWMS.toFixed(2)),
        '7_AJ_ERP':     ajusteERP !== null ? parseFloat(ajusteERP.toFixed(2)) : '-',
        '8_BRECHA':     brecha !== null ? brecha : '-',
        '9_ESTADO':     estado
      });
    });

    // Ordenar: brechas y sin ajuste primero
    const order = { 'BRECHA': 0, 'SIN AJUSTE ERP': 1, 'CONCILIADO': 2 };
    data.sort((a, b) => (order[a['9_ESTADO']] || 0) - (order[b['9_ESTADO']] || 0));

    return {
      kpis: {
        'Productos con Diferencia WMS': data.length,
        'Sin Ajuste ERP':   sinAjuste,
        'Brechas Parciales': brechas,
        'Conciliados':      conciliados
      },
      data: data
    };
  } catch(e) { throw new Error("Error CierresVsERP: " + e.message); }
}

// ═══════════════════════════════════════════════════════════════════════════
// FASE B — REPORTES DE AUDITORÍA (aditivos; reusan patrones getReporte*)
// Todos devuelven { kpis:{Etiqueta:valor}, data:[{'NN_CAMPO':val}] } y usan el
// render/PDF/CSV GENÉRICO (claves con prefijo numérico de orden).
// ═══════════════════════════════════════════════════════════════════════════

/**
 * R1. RECONCILIACIÓN CONTEO → ERP (pendientes de postear).
 * Cruza la diferencia PROPUESTA por los conteos WMS vs los ajustes APLICADOS en el
 * ERP (SQL_CONCILIACION), por (AlmacenID + ArticuloMaster). Estados:
 *   PENDIENTE DE POSTEAR (conteo sin ajuste) / BRECHA / AJUSTE SIN CONTEO / CONCILIADO.
 * Consolida variantes a MasterID en AMBOS lados. Ventana ERP extendida por lag
 * (el posteo suele ocurrir días después del cierre del conteo).
 */
function getReporteReconciliacionConteoERP_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 30 * 24 * 3600000)).split(' ')[0];
    const fFin = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];
    const suc  = String(filtros.sucursal || '').trim();
    const lagDias = parseInt(filtros.lagDias) || 30;          // captar posteos tardíos al ERP
    const SQL_CONCILIACION = "8, 9, 17, 18, 23";              // solo ajustes por diferencia de conteo
    const fFinERP = formatDateISO_(new Date(new Date(fFin + 'T00:00:00').getTime() + lagDias * 24 * 3600000)).split(' ')[0];

    // ── PARTE 1: WMS — diferencias de los conteos cerrados en el rango ──────────
    const ss = getWmsSheet_();
    const shH = ss.getSheetByName('WMS_Conteos_Header');
    const shD = ss.getSheetByName('WMS_Conteos_Detalle');
    if (!shH || shH.getLastRow() <= 1) return { kpis: { 'Sin datos WMS': 0 }, data: [] };
    const dataH = shH.getDataRange().getValues().slice(1);
    const dataD = shD && shD.getLastRow() > 1 ? shD.getDataRange().getValues().slice(1) : [];
    const fIniDate = new Date(fIni + 'T00:00:00');
    const fFinDate = new Date(fFin + 'T23:59:59');
    const ESTADOS_CERRADO = new Set(['Cerrado con Ajuste', 'Finalizado', 'Cerrado', 'Exportado ERP', 'Completado', 'Ajustado', 'Cancelado - No Cumplimiento']);

    const childOf = {};
    dataH.forEach(function(r){ const p = String(r[14]||'').trim(); if (p) childOf[p] = String(r[0]).trim(); });
    const getFinal = function(id){ var c=id, s=0; while (childOf[c] && s<10){ c=childOf[c]; s++; } return c; };

    const conteosMap = {};  // finalId -> {originalId, fecha, almacen}
    dataH.forEach(function(r){
      if (!ESTADOS_CERRADO.has(String(r[5]).trim())) return;
      const alm = String(r[4]).trim();
      if (suc && alm !== suc) return;
      if (String(r[14]||'').trim()) return;                   // solo raíces
      const fRef = r[8] ? new Date(r[8]) : (r[1] ? new Date(r[1]) : null);
      if (!fRef || fRef < fIniDate || fRef > fFinDate) return;
      const id = String(r[0]).trim();
      conteosMap[getFinal(id)] = { originalId: id, fecha: String(r[8]||r[1]||'').split(' ')[0], almacen: alm };
    });

    const wmsRaw = {};  // 'alm|artId' -> {diff, desc, conteoId, fecha, almacen, artId}
    dataD.forEach(function(r){
      const cid = String(r[1]).trim();
      if (!conteosMap[cid]) return;
      const meta = conteosMap[cid];
      const artId = cleanID_(r[2]);
      if (!artId) return;
      const diff = parseFloat(r[14]) || 0;
      if (Math.abs(diff) < 0.001) return;
      const k = meta.almacen + '|' + artId;
      if (!wmsRaw[k]) wmsRaw[k] = { diff: 0, desc: String(r[3]||''), conteoId: meta.originalId, fecha: meta.fecha, almacen: meta.almacen, artId: artId };
      wmsRaw[k].diff += diff;
    });

    // Resolver artId -> Master + Costo + Nombre (batch, ambas BDs)
    const codigos = [], seen = {};
    Object.keys(wmsRaw).forEach(function(k){ const a = wmsRaw[k].artId; if (!seen[a]){ seen[a]=true; codigos.push(a); } });
    const masterInfo = _reconMasterInfo_(codigos, config);

    // Re-keyear WMS por (almacen, master)
    const wmsDiffs = {};  // 'alm|master' -> {diffWMS, desc, conteoId, fecha, almacen, costo}
    Object.keys(wmsRaw).forEach(function(k){
      const w = wmsRaw[k];
      const mi = masterInfo[w.artId] || { master: w.artId, costo: 0, nombre: w.desc };
      const kk = w.almacen + '|' + mi.master;
      if (!wmsDiffs[kk]) wmsDiffs[kk] = { diffWMS: 0, desc: mi.nombre || w.desc, conteoId: w.conteoId, fecha: w.fecha, almacen: w.almacen, costo: mi.costo };
      wmsDiffs[kk].diffWMS += w.diff;
    });

    // ── PARTE 2: ERP — ajustes aplicados por (almacen, master) ──────────────────
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const buildERP = function(db){
      return "SELECT d.AlmacenID, COALESCE(dep.MasterID, d.ArticuloID) AS Master, " +
        "SUM(CASE WHEN cm.Accion='Entrada' THEN d.Cantidad WHEN cm.Accion='Salida' THEN -d.Cantidad ELSE 0 END) AS Neta " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "WHERE d.ClaseMovimientoID IN (" + SQL_CONCILIACION + ") " +
          "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFinERP + " 23:59:59', 120) " +
          almFilter + " " +
        "GROUP BY d.AlmacenID, COALESCE(dep.MasterID, d.ArticuloID)";
    };
    const qERP = "WITH E AS (" + buildERP(config.dbDpe) + " UNION ALL " + buildERP(config.dbSic) + ") " +
      "SELECT AlmacenID, Master, SUM(Neta) AS Neta FROM E GROUP BY AlmacenID, Master";
    const erpMap = {};  // 'alm|master' -> neta
    ejecutarConsultaSQL_(qERP).forEach(function(r){ erpMap[String(r['AlmacenID']).trim() + '|' + cleanID_(r['Master'])] = parseFloat(r['Neta']) || 0; });

    // ── PARTE 3: cruzar unión de llaves ────────────────────────────────────────
    const allKeys = {};
    Object.keys(wmsDiffs).forEach(function(k){ allKeys[k]=true; });
    Object.keys(erpMap).forEach(function(k){ allKeys[k]=true; });

    const data = [];
    let nConc=0, nBrecha=0, nPend=0, nSinConteo=0, rdPend=0;
    Object.keys(allKeys).forEach(function(k){
      const w = wmsDiffs[k];
      const parts = k.split('|');
      const diffWMS = w ? parseFloat(w.diffWMS.toFixed(2)) : 0;
      const ajERP = (erpMap[k] !== undefined) ? parseFloat(erpMap[k].toFixed(2)) : null;
      const costo = w ? w.costo : 0;
      let estado, brecha = null, rdPendiente = 0;
      if (w && Math.abs(diffWMS) >= 0.001 && ajERP === null) {
        estado = 'PENDIENTE DE POSTEAR'; nPend++; rdPendiente = parseFloat((diffWMS*costo).toFixed(2)); rdPend += rdPendiente;
      } else if (!w && ajERP !== null && Math.abs(ajERP) >= 0.001) {
        estado = 'AJUSTE SIN CONTEO'; nSinConteo++;
      } else if (ajERP !== null) {
        brecha = parseFloat((diffWMS - ajERP).toFixed(2));
        if (Math.abs(brecha) < 0.01) { estado = 'CONCILIADO'; nConc++; }
        else { estado = 'BRECHA'; nBrecha++; }
      } else { return; }
      data.push({
        '1_FECHA':   w ? w.fecha : '',
        '2_ALM':     parseInt(parts[0]) || parts[0],
        '3_CONTEO':  w ? w.conteoId : '—',
        '4_ID':      parts[1],
        '5_DESC':    w ? w.desc : '',
        '6_DIFF_WMS': diffWMS,
        '7_AJ_ERP':  ajERP !== null ? ajERP : '-',
        '8_BRECHA':  brecha !== null ? brecha : '-',
        '9_COSTO':   parseFloat((costo||0).toFixed(2)),
        '10_RD_PENDIENTE': rdPendiente,
        '11_ESTADO': estado
      });
    });
    const order = { 'PENDIENTE DE POSTEAR':0, 'BRECHA':1, 'AJUSTE SIN CONTEO':2, 'CONCILIADO':3 };
    data.sort(function(a,b){ const d=(order[a['11_ESTADO']]||0)-(order[b['11_ESTADO']]||0); if(d) return d; return Math.abs(b['10_RD_PENDIENTE'])-Math.abs(a['10_RD_PENDIENTE']); });

    return {
      kpis: {
        'Llaves Analizadas': data.length,
        'Pendientes de Postear': nPend,
        'RD$ Pendiente de Postear': parseFloat(rdPend.toFixed(2)),
        'Brechas Parciales': nBrecha,
        'Ajustes sin Conteo': nSinConteo,
        'Conciliados': nConc,
        '% Conciliación': data.length ? parseFloat((nConc / data.length * 100).toFixed(1)) + '%' : '0%'
      },
      data: data
    };
  } catch(e) { throw new Error("Error Reconciliación Conteo-ERP: " + e.message); }
}

// Helper R1: resolver artId -> {master, costo, nombre} en lotes, ambas BDs.
function _reconMasterInfo_(codigos, config) {
  const out = {};
  if (!codigos || !codigos.length) return out;
  const run = function(sql){ try { return ejecutarConsultaSQL_(sql); } catch(e){ return []; } };
  const dbs = [config.dbDpe, config.dbSic];
  for (let i = 0; i < codigos.length; i += 400) {
    const lote = codigos.slice(i, i+400).map(function(c){ return "'" + String(c).replace(/'/g,"''") + "'"; }).join(',');
    dbs.forEach(function(db){
      // Costo = del PROPIO artículo (a.CostoUltimo): la diff del WMS está en las
      // unidades de ese artículo, NO en las del master (evita sobrevalorar variantes
      // por Factor). Master solo se usa como LLAVE de agrupación. Dedupe del dep
      // (ArticuloID no es único en TinvArticulosDependientes → fan-out).
      run("SELECT a.ArticuloID, COALESCE(dep.MasterID, a.ArticuloID) AS Master, " +
          "a.CostoUltimo AS Costo, ISNULL(am.Nombre, a.Nombre) AS Nombre " +
          "FROM " + db + ".dbo.TinvArticulos a WITH (NOLOCK) " +
          "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON a.ArticuloID = dep.ArticuloID " +
          "LEFT JOIN " + db + ".dbo.TinvArticulos am WITH (NOLOCK) ON dep.MasterID = am.ArticuloID " +
          "WHERE a.ArticuloID IN (" + lote + ")")
        .forEach(function(r){
          const a = cleanID_(r['ArticuloID']);
          if (!out[a]) out[a] = { master: cleanID_(r['Master']), costo: parseFloat(r['Costo'])||0, nombre: String(r['Nombre']||'') };
        });
    });
  }
  return out;
}

/**
 * R2. EXPOSICIÓN POR CLASE/LÍNEA YTD — tendencia mensual.
 * Ajustes (SQL_AJUSTES_MANUALES) agrupados por Clase (y Línea) × mes del año.
 * BRUTA = SUM(Cantidad×costo) [churn/exposición]; NETA = SUM(signo×Cantidad×costo) [fuga].
 * Consolida variantes a MasterID. UNION ALL DPE+Optimar. Columnas mensuales ENE..(mes actual).
 */
function getReporteExposicionClase_(filtros) {
  const config = getDbConfig_();
  try {
    const hoy = new Date();
    const anio = filtros.anio ? parseInt(filtros.anio)
      : (filtros.fechaFin ? new Date(filtros.fechaFin + 'T00:00:00').getFullYear() : hoy.getFullYear());
    const suc = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g,"''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g,"''") + "'" : '';

    const build = function(db){
      return "SELECT ISNULL(lin.Nombre,'SIN LINEA') AS Linea, ISNULL(cls.Nombre,'SIN CLASE') AS Clase, " +
        "MONTH(d.MODIFICADO) AS Mes, " +
        "SUM(d.Cantidad * ISNULL(art_m.CostoUltimo, a.CostoUltimo)) AS Bruta, " +
        "SUM((CASE WHEN cm.Accion='Entrada' THEN 1 WHEN cm.Accion='Salida' THEN -1 ELSE 0 END) * d.Cantidad * ISNULL(art_m.CostoUltimo, a.CostoUltimo)) AS Neta, " +
        "COUNT(*) AS Movs " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON d.ArticuloID = a.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
        "WHERE d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") AND YEAR(d.MODIFICADO) = " + anio +
          almFilter + linea + clase + " " +
        "GROUP BY ISNULL(lin.Nombre,'SIN LINEA'), ISNULL(cls.Nombre,'SIN CLASE'), MONTH(d.MODIFICADO)";
    };
    const q = "WITH B AS (" + build(config.dbDpe) + " UNION ALL " + build(config.dbSic) + ") " +
      "SELECT Linea, Clase, Mes, SUM(Bruta) AS Bruta, SUM(Neta) AS Neta, SUM(Movs) AS Movs FROM B GROUP BY Linea, Clase, Mes";
    const rows = ejecutarConsultaSQL_(q);

    const MES = ['','ENE','FEB','MAR','ABR','MAY','JUN','JUL','AGO','SEP','OCT','NOV','DIC'];
    const maxMes = anio === hoy.getFullYear() ? (hoy.getMonth() + 1) : 12;
    const agg = {};  // 'linea||clase' -> {linea, clase, bruta, neta, movs, meses:{}}
    let totBruta=0, totNeta=0, totMovs=0;
    rows.forEach(function(r){
      const lineaN = r['Linea']||'SIN LINEA', claseN = r['Clase']||'SIN CLASE';
      const mes = parseInt(r['Mes'])||0;
      const bruta = parseFloat(r['Bruta'])||0, neta = parseFloat(r['Neta'])||0, movs = parseInt(r['Movs'])||0;
      const k = lineaN + '||' + claseN;
      if (!agg[k]) agg[k] = { linea: lineaN, clase: claseN, bruta:0, neta:0, movs:0, meses:{} };
      agg[k].bruta += bruta; agg[k].neta += neta; agg[k].movs += movs;
      agg[k].meses[mes] = (agg[k].meses[mes]||0) + neta;
      totBruta += bruta; totNeta += neta; totMovs += movs;
    });

    const data = Object.keys(agg).map(function(k){
      const a = agg[k];
      const row = {
        '01_LINEA': a.linea, '02_CLASE': a.clase, '03_MOVS': a.movs,
        '04_BRUTA_RD': parseFloat(a.bruta.toFixed(2)),
        '05_NETA_RD': parseFloat(a.neta.toFixed(2)),
        '06_PCT_FUGA': a.bruta > 0 ? parseFloat((Math.abs(a.neta)/a.bruta*100).toFixed(1)) : 0
      };
      for (let m = 1; m <= maxMes; m++) row[(9+m) + '_' + MES[m]] = parseFloat((a.meses[m]||0).toFixed(2));
      return row;
    }).sort(function(x,y){ return y['04_BRUTA_RD'] - x['04_BRUTA_RD']; });

    return {
      kpis: {
        'Exposición Bruta RD$': Math.round(totBruta),
        'Fuga Neta RD$': Math.round(totNeta),
        'Clases Afectadas': Object.keys(agg).length,
        'Movimientos': totMovs,
        'Top Clase': data.length ? data[0]['02_CLASE'] : '—',
        'Año': String(anio)
      },
      data: data,
      // Monto aunque el nombre no lo diga: el % de fuga sale de dos montos, cada mes trae RD$ netos, y la clase «top» lo
      // es por su monto.
      _monto: { columnas: ['06_PCT_FUGA'].concat(MES.slice(1, maxMes + 1).map(function (nombre, i) { return (10 + i) + '_' + nombre; })),
                tarjetas: ['Top Clase'] }
    };
  } catch(e) { throw new Error("Error Exposición Clase: " + e.message); }
}

/**
 * R3. AUDITORÍA DE RECEPCIÓN POR PROVEEDOR.
 * 100% desde WMS_Logistica_Historial. Dedupe por Conteo ID (última fecha).
 * Scorecard por proveedor: esperado vs recibido, % cumplimiento, averías, % sin foto,
 * tiempo de descarga (Hora Salida − Llegada). (NO es "lead time" de proveedor.)
 */
function getReporteRecepcionProveedor_(filtros) {
  try {
    const ss = getWmsSheet_();
    const sh = ss.getSheetByName('WMS_Logistica_Historial');
    if (!sh || sh.getLastRow() <= 1) return { kpis: { 'Sin recepciones': 0 }, data: [] };
    const rows = sh.getDataRange().getValues().slice(1);

    const fIni = filtros.fechaInicio ? new Date(filtros.fechaInicio + 'T00:00:00') : new Date(new Date().getTime() - 90*24*3600000);
    const fFin = filtros.fechaFin ? new Date(filtros.fechaFin + 'T23:59:59') : new Date();
    const suc = String(filtros.sucursal || '').trim();
    const provF = String(filtros.proveedor || '').trim().toUpperCase();

    const toMin = function(v){
      if (v == null || v === '') return null;
      if (Object.prototype.toString.call(v) === '[object Date]') return v.getHours()*60 + v.getMinutes();
      const m = String(v).match(/(\d{1,2}):(\d{2})/);
      return m ? parseInt(m[1])*60 + parseInt(m[2]) : null;
    };

    // Dedupe por Conteo ID [1], quedarse con la fila de mayor Fecha [0]
    const latest = {};
    rows.forEach(function(r){
      const f = r[0] ? new Date(r[0]) : null;
      if (!f || f < fIni || f > fFin) return;
      if (suc && String(r[4]).trim() !== suc) return;
      const cid = String(r[1]||'').trim() || ('_r' + Object.keys(latest).length);
      if (!latest[cid] || (latest[cid]._f && f > latest[cid]._f)) latest[cid] = { r: r, _f: f };
    });

    const prov = {};
    let totRec=0, totEsp=0, totRecv=0, totAver=0, totSinFoto=0;
    Object.keys(latest).forEach(function(cid){
      const r = latest[cid].r;
      const nombre = (String(r[3]||'General').trim()) || 'General';
      if (provF && nombre.toUpperCase().indexOf(provF) < 0) return;
      const esp = parseFloat(r[11])||0, recv = parseFloat(r[12])||0, aver = parseFloat(r[14])||0;
      const sinFoto = String(r[15]||'').trim() === '' ? 1 : 0;
      const ll = toMin(r[8]), sa = toMin(r[9]);
      let dwell = (ll!=null && sa!=null) ? (sa-ll) : null;
      if (dwell != null && dwell < 0) dwell += 24*60;
      const key = nombre.toUpperCase();
      if (!prov[key]) prov[key] = { nombre: nombre, recepciones:0, esperado:0, recibido:0, averias:0, sinFoto:0, dwellSum:0, dwellN:0 };
      const p = prov[key];
      p.recepciones++; p.esperado += esp; p.recibido += recv; p.averias += aver; p.sinFoto += sinFoto;
      if (dwell != null) { p.dwellSum += dwell; p.dwellN++; }
      totRec++; totEsp += esp; totRecv += recv; totAver += aver; totSinFoto += sinFoto;
    });

    const data = Object.keys(prov).map(function(k){
      const p = prov[k];
      const cumpl = p.esperado > 0 ? parseFloat((p.recibido/p.esperado*100).toFixed(1)) : 0;
      const averPct = p.recibido > 0 ? parseFloat((p.averias/p.recibido*100).toFixed(1)) : 0;
      const sinFotoPct = p.recepciones > 0 ? parseFloat((p.sinFoto/p.recepciones*100).toFixed(1)) : 0;
      let semaforo;
      if (p.esperado > 0 && cumpl >= 98 && averPct < 2) semaforo = 'OK';
      else if (p.esperado > 0 && cumpl >= 90) semaforo = 'REVISAR';
      else semaforo = 'ALERTA';
      return {
        '01_PROVEEDOR': p.nombre,
        '03_RECEPCIONES': p.recepciones,
        '04_ESPERADO': parseFloat(p.esperado.toFixed(2)),
        '05_RECIBIDO': parseFloat(p.recibido.toFixed(2)),
        '06_CUMPL_PCT': cumpl,
        '07_DIFERENCIA': parseFloat((p.recibido - p.esperado).toFixed(2)),
        '09_AVERIAS': parseFloat(p.averias.toFixed(2)),
        '10_AVERIA_PCT': averPct,
        '11_SIN_FOTO': p.sinFoto,
        '12_SIN_FOTO_PCT': sinFotoPct,
        '13_DESCARGA_MIN': p.dwellN > 0 ? Math.round(p.dwellSum/p.dwellN) : '-',
        '14_ESTADO': semaforo
      };
    }).sort(function(a,b){ return b['03_RECEPCIONES'] - a['03_RECEPCIONES']; });

    return {
      kpis: {
        'Recepciones': totRec,
        'Proveedores': data.length,
        '% Cumplimiento': totEsp > 0 ? parseFloat((totRecv/totEsp*100).toFixed(1)) + '%' : '0%',
        'Averías (und)': parseFloat(totAver.toFixed(2)),
        'Diferencia (und)': parseFloat((totRecv-totEsp).toFixed(2)),
        '% Sin Foto': totRec > 0 ? parseFloat((totSinFoto/totRec*100).toFixed(1)) + '%' : '0%'
      },
      data: data
    };
  } catch(e) { throw new Error("Error Recepción Proveedor: " + e.message); }
}

/**
 * R4a. AVERÍAS DE INVENTARIO (ClaseMovimientoID 19). UNION ALL DPE+Optimar.
 * Impacto siempre negativo (pérdida). Default: últimos 12 meses.
 */
function getReporteAverias_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 365*24*3600000)).split(' ')[0];
    const fFin = filtros.fechaFin || formatDateISO_(new Date()).split(' ')[0];
    const suc = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g,"''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g,"''") + "'" : '';

    const build = function(db){
      return "SELECT CONVERT(varchar(10), d.MODIFICADO, 120) AS Fecha, d.AlmacenID AS Suc, " +
        "ISNULL(lin.Nombre,'SIN LINEA') AS Linea, ISNULL(cls.Nombre,'SIN CLASE') AS Clase, " +
        "COALESCE(dep.MasterID, d.ArticuloID) AS Codigo, ISNULL(art_m.Nombre, a.Nombre) AS Producto, " +
        "d.Cantidad AS Cantidad, ISNULL(art_m.CostoUltimo, a.CostoUltimo) AS Costo " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON d.ArticuloID = a.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
        "WHERE d.ClaseMovimientoID = 19 " +
          "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          almFilter + linea + clase;
    };
    const q = "SELECT TOP 5000 * FROM (" + build(config.dbDpe) + " UNION ALL " + build(config.dbSic) + ") T ORDER BY Fecha DESC";
    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let totUnid=0, totRD=0; const prods={}, lineas={};
    rows.forEach(function(r){
      const cant = Math.abs(parseFloat(r['Cantidad'])||0);
      const costo = parseFloat(r['Costo'])||0;
      const imp = parseFloat((-cant*costo).toFixed(2));
      totUnid += cant; totRD += imp;
      prods[cleanID_(r['Codigo'])] = true; lineas[r['Linea']||'SIN LINEA'] = true;
      data.push({
        '0_LINEA': r['Linea']||'SIN LINEA', '1_CLASE': r['Clase']||'SIN CLASE',
        '2_SUC': parseInt(r['Suc'])||0, '3_FECHA': r['Fecha']||'',
        '4_CODIGO': cleanID_(r['Codigo']), '5_PROD': r['Producto']||'',
        '6_UNID': -cant, '7_COSTO': parseFloat(costo.toFixed(2)), '8_IMPACTO': imp
      });
    });
    return {
      kpis: {
        'Averías (movs)': data.length,
        'Unidades Averiadas': parseFloat(totUnid.toFixed(2)),
        'Pérdida RD$': parseFloat(totRD.toFixed(2)),
        'Productos Afectados': Object.keys(prods).length,
        'Líneas Afectadas': Object.keys(lineas).length
      },
      data: data
    };
  } catch(e) { throw new Error("Error Averías: " + e.message); }
}

/**
 * R4b. PRÉSTAMOS (ClaseMovimientoID 15 SALIDA / 16 ENTRADA). Netting por artículo
 * (Master). NO es cuadre inter-sucursal (ambos legs en el mismo almacén). Estado:
 * CUADRADO / PRÉSTAMO ABIERTO (prestado) / DESCUADRE (recibido de más). Default 24m.
 */
function getReportePrestamos_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 730*24*3600000)).split(' ')[0];
    const fFin = filtros.fechaFin || formatDateISO_(new Date()).split(' ')[0];
    const suc = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g,"''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g,"''") + "'" : '';

    const build = function(db){
      return "SELECT ISNULL(lin.Nombre,'SIN LINEA') AS Linea, ISNULL(cls.Nombre,'SIN CLASE') AS Clase, " +
        "d.AlmacenID AS Suc, COALESCE(dep.MasterID, d.ArticuloID) AS Codigo, " +
        "MAX(ISNULL(art_m.Nombre, a.Nombre)) AS Producto, MAX(ISNULL(art_m.CostoUltimo, a.CostoUltimo)) AS Costo, " +
        "SUM(CASE WHEN d.ClaseMovimientoID = 15 THEN d.Cantidad ELSE 0 END) AS SalidaU, " +
        "SUM(CASE WHEN d.ClaseMovimientoID = 16 THEN d.Cantidad ELSE 0 END) AS EntradaU " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON d.ArticuloID = a.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
        "WHERE d.ClaseMovimientoID IN (15,16) " +
          "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          almFilter + linea + clase + " " +
        "GROUP BY ISNULL(lin.Nombre,'SIN LINEA'), ISNULL(cls.Nombre,'SIN CLASE'), d.AlmacenID, COALESCE(dep.MasterID, d.ArticuloID)";
    };
    const q = "WITH P AS (" + build(config.dbDpe) + " UNION ALL " + build(config.dbSic) + ") " +
      "SELECT Linea, Clase, Suc, Codigo, MAX(Producto) AS Producto, MAX(Costo) AS Costo, " +
      "SUM(SalidaU) AS SalidaU, SUM(EntradaU) AS EntradaU FROM P GROUP BY Linea, Clase, Suc, Codigo";
    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let totSalU=0, totEntU=0, totSalRD=0, totEntRD=0, nDesc=0;
    rows.forEach(function(r){
      const salU = parseFloat(r['SalidaU'])||0, entU = parseFloat(r['EntradaU'])||0;
      const costo = parseFloat(r['Costo'])||0;
      const netoU = parseFloat((entU - salU).toFixed(2));
      const salRD = parseFloat((salU*costo).toFixed(2)), entRD = parseFloat((entU*costo).toFixed(2));
      const netoRD = parseFloat((netoU*costo).toFixed(2));
      totSalU += salU; totEntU += entU; totSalRD += salRD; totEntRD += entRD;
      let estado;
      if (Math.abs(netoU) < 0.01) estado = 'CUADRADO';
      else if (netoU < 0) { estado = 'PRÉSTAMO ABIERTO'; nDesc++; }
      else { estado = 'DESCUADRE (recibido)'; nDesc++; }
      data.push({
        '0_ID': cleanID_(r['Codigo']), '1_PROD': r['Producto']||'', '2_LINEA': r['Linea']||'SIN LINEA', '3_CLASE': r['Clase']||'SIN CLASE',
        '4_SUC': parseInt(r['Suc'])||0,
        '5_SALIDA_U': parseFloat(salU.toFixed(2)), '6_ENTRADA_U': parseFloat(entU.toFixed(2)), '7_NETO_U': netoU,
        '8_COSTO': parseFloat(costo.toFixed(2)), '9_SALIDA_RD': salRD, '10_ENTRADA_RD': entRD, '11_NETO_RD': netoRD,
        '12_ESTADO': estado
      });
    });
    data.sort(function(a,b){ return Math.abs(b['11_NETO_RD']) - Math.abs(a['11_NETO_RD']); });
    return {
      kpis: {
        'Salidas RD$': Math.round(totSalRD),
        'Entradas RD$': Math.round(totEntRD),
        'Descuadre RD$': parseFloat((totEntRD - totSalRD).toFixed(2)),
        'Salidas u': parseFloat(totSalU.toFixed(2)),
        'Entradas u': parseFloat(totEntU.toFixed(2)),
        'Artículos c/Descuadre': nDesc
      },
      data: data
    };
  } catch(e) { throw new Error("Error Préstamos: " + e.message); }
}

// ═══════════════════════════════════════════════════════════════════════════
// FASE C2 — AUDITORÍA DE MOVIMIENTOS RETROFECHADOS
// Detecta movimientos cuya FECHA DE DOCUMENTO (TinvMovimientos.Fecha) difiere de la
// FECHA DE REGISTRO real (TinvMovimientos.MODIFICADO = getdate() al insertar). El
// filtro de rango aplica al REGISTRO → "qué se registró en este período aunque
// tenga fecha vieja" (la trazabilidad que se pierde en el reporte del día).
// ═══════════════════════════════════════════════════════════════════════════

/**
 * C2·Vista A. Movimientos de inventario retrofechados, por Clase de Movimiento y
 * producto. Excluye TRÁNSITO DE RUTA (clase 26, desfase automático legítimo).
 * DPE por defecto (el fenómeno vive en 101/202/203); si sucursal=102 usa Optimar.
 */
function getReporteAuditMovimientos_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 7*24*3600000)).split(' ')[0];
    const fFin = filtros.fechaFin || formatDateISO_(new Date()).split(' ')[0];
    if (!/^\d{4}-\d{2}-\d{2}$/.test(fIni) || !/^\d{4}-\d{2}-\d{2}$/.test(fFin)) throw new Error("Fechas inválidas.");
    const suc = String(filtros.sucursal || '').trim();
    const db  = (suc === '102') ? config.dbSic : config.dbDpe;
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';

    const q =
      "SELECT TOP 3000 " +
        "CONVERT(varchar(10), m.Fecha, 120) AS FechaDoc, " +
        "CONVERT(varchar(19), m.MODIFICADO, 120) AS Registro, " +
        "DATEDIFF(day, m.Fecha, m.MODIFICADO) AS DiasAtras, " +
        "d.AlmacenID AS Sucursal, cm.Nombre AS ClaseMov, cm.Accion AS Accion, " +
        "m.DocumentoID AS Documento, m.Descripcion AS TipoDoc, " +
        "d.ArticuloID AS Codigo, ISNULL(art_m.Nombre, a.Nombre) AS Producto, " +
        "ISNULL(cls.Nombre, 'SIN CLASE') AS Clase, d.Cantidad AS Cantidad, " +
        "ISNULL(art_m.CostoUltimo, a.CostoUltimo) AS CostoUnit " +
      "FROM " + db + ".dbo.TinvMovimientos m WITH (NOLOCK) " +
      "JOIN " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID AND d.AlmacenID = m.SucursalID " +
      "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID " +
      "JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = d.ArticuloID " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
      "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
      "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
      "WHERE m.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND m.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
        "AND CONVERT(date, m.Fecha) <> CONVERT(date, m.MODIFICADO) " +
        "AND d.ClaseMovimientoID NOT IN (26) " + almFilter + " " +
      "ORDER BY DATEDIFF(day, m.Fecha, m.MODIFICADO) DESC";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let totExpos = 0, sumDias = 0, maxDias = 0; const porClase = {};
    rows.forEach(function(r) {
      const cant   = parseFloat(r['Cantidad']) || 0;
      const costo  = parseFloat(r['CostoUnit']) || 0;
      const accion = String(r['Accion'] || '').toLowerCase();
      const dias   = parseInt(r['DiasAtras']) || 0;
      const signo  = accion === 'entrada' ? 1 : -1;
      const imp    = parseFloat((signo * Math.abs(cant) * costo).toFixed(2));
      const clm    = r['ClaseMov'] || 'SIN CLASE MOV';
      totExpos += Math.abs(imp); sumDias += dias; if (dias > maxDias) maxDias = dias;
      porClase[clm] = (porClase[clm] || 0) + 1;
      data.push({
        '0_CLASE':    clm,
        '1_SUC':      parseInt(r['Sucursal']) || 0,
        '2_MES':      String(r['FechaDoc'] || '').substring(0, 7),
        '3_FECHADOC': r['FechaDoc'] || '',
        '4_REGISTRO': r['Registro'] || '',
        '5_DIASATRAS':dias,
        '6_DOC':      String(r['Documento'] || ''),
        '7_CODIGO':   cleanID_(r['Codigo']),
        '8_PROD':     r['Producto'] || '',
        '9_CLASEART': r['Clase'] || 'SIN CLASE',
        '10_CANT':    accion === 'entrada' ? Math.abs(cant) : -Math.abs(cant),
        '11_COSTO':   parseFloat(costo.toFixed(2)),
        '12_IMPACTO': imp
      });
    });
    let claseTop = '—', maxC = 0;
    Object.keys(porClase).forEach(function(k) { if (porClase[k] > maxC) { maxC = porClase[k]; claseTop = k; } });

    return {
      kpis: {
        'Movs Retrofechados': data.length,
        'Días Prom Desfase': data.length ? parseFloat((sumDias / data.length).toFixed(1)) : 0,
        'Días Máx': maxDias,
        'Exposición RD$': parseFloat(totExpos.toFixed(2)),
        'Clase Top': claseTop
      },
      data: data
    };
  } catch(e) { throw new Error("Error Auditoría Movimientos: " + e.message); }
}

/**
 * C2·Vista B DETALLADA. Devoluciones retrofechadas CON USUARIO y PRODUCTOS afectados.
 * Trae una fila por LÍNEA de producto (TvenDevolucionesDetalle) para poder desplegar
 * Usuario → Devolución → Productos, con subtotales por usuario (# operaciones + Neto).
 * Rango por REGISTRO (MODIFICADO). Filtra anuladas. DPE por defecto (102 = Optimar).
 */
function getReporteDevolucionesRetro_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 30*24*3600000)).split(' ')[0];
    const fFin = filtros.fechaFin || formatDateISO_(new Date()).split(' ')[0];
    if (!/^\d{4}-\d{2}-\d{2}$/.test(fIni) || !/^\d{4}-\d{2}-\d{2}$/.test(fFin)) throw new Error("Fechas inválidas.");
    const suc = String(filtros.sucursal || '').trim();
    const db  = (suc === '102') ? config.dbSic : config.dbDpe;
    const sucFilter = suc ? " AND dv.SucursalID = " + parseInt(suc) : '';

    const q =
      "SELECT TOP 5000 dv.SucursalID AS Suc, dv.DocumentoID AS Doc, " +
        "CONVERT(varchar(10), dv.Fecha, 120) AS FechaDoc, " +
        "CONVERT(varchar(19), dv.MODIFICADO, 120) AS Registro, " +
        "DATEDIFF(day, dv.Fecha, dv.MODIFICADO) AS DiasAtras, " +
        "CAST(dv.Neto AS decimal(18,2)) AS NetoDoc, ISNULL(u.UsuarioLogin, 'N/D') AS Usuario, " +
        "dd.ArticuloID AS Codigo, ISNULL(a.Nombre, dd.ArticuloID) AS Producto, " +
        "ISNULL(cls.Nombre, 'SIN CLASE') AS Clase, dd.Cantidad AS Cantidad, dd.Precio AS Precio, " +
        "CAST(dd.Neto AS decimal(18,2)) AS NetoLinea " +
      "FROM " + db + ".dbo.TvenDevoluciones dv WITH (NOLOCK) " +
      "LEFT JOIN " + db + ".dbo.TsysUsuarios u WITH (NOLOCK) ON u.UsuarioID = dv.OwnerUsuarioID " +
      "JOIN " + db + ".dbo.TvenDevolucionesDetalle dd WITH (NOLOCK) ON dd.DevolucionID = dv.DevolucionID AND dd.SucursalID = dv.SucursalID " +
      "LEFT JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = dd.ArticuloID " +
      "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
      "WHERE dv.Estado <> 'ANULADA' " +
        "AND dv.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND dv.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
        "AND CONVERT(date, dv.Fecha) <> CONVERT(date, dv.MODIFICADO) " + sucFilter + " " +
      "ORDER BY DATEDIFF(day, dv.Fecha, dv.MODIFICADO) DESC, dv.DocumentoID";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    const docs = {};                 // 'suc-doc' -> {neto, dias, usuario}
    const porUsuario = {};           // usuario -> #devoluciones (distintas)
    rows.forEach(function(r) {
      const usr  = String(r['Usuario'] || 'N/D');
      const suc2 = parseInt(r['Suc']) || 0;
      const doc  = String(r['Doc'] || '');
      const fdoc = r['FechaDoc'] || '';
      const dias = parseInt(r['DiasAtras']) || 0;
      const netoDoc = parseFloat(r['NetoDoc']) || 0;
      const dk = suc2 + '-' + doc;
      if (!docs[dk]) { docs[dk] = { neto: netoDoc, dias: dias, usuario: usr }; porUsuario[usr] = (porUsuario[usr] || 0) + 1; }
      data.push({
        '0_USUARIO':  usr,
        '1_SUC':      suc2,
        '2_MES':      fdoc.substring(0, 7),           // mes del documento (Fecha Orden)
        '3_DOC':      doc,
        '4_FECHADOC': fdoc,                            // Fecha Orden (documento)
        '5_REGISTRO': r['Registro'] || '',
        '6_DIASATRAS':dias,
        '7_NETO_DOC': parseFloat(netoDoc.toFixed(2)),  // Neto de la devolución (por documento)
        '8_CODIGO':   cleanID_(r['Codigo']),
        '9_PRODUCTO': r['Producto'] || '',
        '10_CLASE':   r['Clase'] || 'SIN CLASE',
        '11_CANTIDAD':parseFloat(r['Cantidad']) || 0,
        '12_PRECIO':  parseFloat((parseFloat(r['Precio']) || 0).toFixed(2)),
        '13_SUBTOTAL':parseFloat((parseFloat(r['NetoLinea']) || 0).toFixed(2))
      });
    });

    // KPIs sobre devoluciones DISTINTAS (no por línea)
    let totNeto = 0, sumDias = 0, maxDias = 0;
    Object.keys(docs).forEach(function(k) { totNeto += docs[k].neto; sumDias += docs[k].dias; if (docs[k].dias > maxDias) maxDias = docs[k].dias; });
    const nDocs = Object.keys(docs).length;
    let usrTop = '—', maxU = 0;
    Object.keys(porUsuario).forEach(function(k) { if (porUsuario[k] > maxU) { maxU = porUsuario[k]; usrTop = k; } });

    return {
      kpis: {
        'Devoluciones Retro': nDocs,
        'Líneas Afectadas': data.length,
        'Días Prom Desfase': nDocs ? parseFloat((sumDias / nDocs).toFixed(1)) : 0,
        'Días Máx': maxDias,
        'Neto RD$': parseFloat(totNeto.toFixed(2)),
        'Usuario Top': usrTop
      },
      data: data,
      _monto: { columnas: ['7_NETO_DOC'] }       // el neto en RD$ de cada devolución
    };
  } catch(e) { throw new Error("Error Devoluciones Retro: " + e.message); }
}

/**
 * C2·Vista C. NOTAS DE CRÉDITO / DÉBITO retrofechadas (TcliMovimientosCuentas,
 * Descripcion 'Nota de Credito'/'Nota de Debito'). Detecta notas cuya fecha de
 * documento difiere de la fecha de REGISTRO (MODIFICADO). Trae Cliente y el detalle
 * (referencia/NCF/débito/crédito). Rango por REGISTRO. Default 12 meses (excluye el
 * lote de migración 2025-01 con desfases de años). DPE por defecto (102 = Optimar).
 * NOTA: EmpleadoID no está poblado en esta tabla → no hay atribución de usuario.
 */
function getReporteNotasRetro_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 365*24*3600000)).split(' ')[0];
    const fFin = filtros.fechaFin || formatDateISO_(new Date()).split(' ')[0];
    if (!/^\d{4}-\d{2}-\d{2}$/.test(fIni) || !/^\d{4}-\d{2}-\d{2}$/.test(fFin)) throw new Error("Fechas inválidas.");
    const suc = String(filtros.sucursal || '').trim();
    const db  = (suc === '102') ? config.dbSic : config.dbDpe;
    const sucFilter = suc ? " AND m.SucursalID = " + parseInt(suc) : '';

    const q =
      "SELECT TOP 5000 m.SucursalID AS Suc, m.DocumentoID AS Doc, m.Descripcion AS Tipo, ISNULL(c.Nombre,'N/D') AS Cliente, " +
        "CONVERT(varchar(10), m.Fecha, 120) AS FechaDoc, CONVERT(varchar(19), m.MODIFICADO, 120) AS Registro, " +
        "DATEDIFF(day, m.Fecha, m.MODIFICADO) AS DiasAtras, " +
        "CASE WHEN m.Creditos >= m.Debitos THEN CAST(m.Creditos AS decimal(18,2)) ELSE CAST(m.Debitos AS decimal(18,2)) END AS Monto, " +
        "dd.ReferenciaID AS Referencia, dd.NCF AS NCF, dd.Descripcion AS DescDet, " +
        "CAST(dd.Debito AS decimal(18,2)) AS Debito, CAST(dd.Credito AS decimal(18,2)) AS Credito " +
      "FROM " + db + ".dbo.TcliMovimientosCuentas m WITH (NOLOCK) " +
      "LEFT JOIN " + db + ".dbo.TcliClientes c WITH (NOLOCK) ON c.ClienteID = m.ClienteID " +
      "LEFT JOIN " + db + ".dbo.TcliMovimientosCuentasDetalle dd WITH (NOLOCK) ON dd.MovimientoID = m.MovimientoID " +
      "WHERE m.Descripcion IN ('Nota de Credito', 'Nota de Debito') " +
        "AND m.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND m.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
        "AND CONVERT(date, m.Fecha) <> CONVERT(date, m.MODIFICADO) " + sucFilter + " " +
      "ORDER BY DATEDIFF(day, m.Fecha, m.MODIFICADO) DESC, m.DocumentoID";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    const docs = {};
    let nCred = 0, nDeb = 0;
    rows.forEach(function(r) {
      const tipo = String(r['Tipo'] || '');
      const suc2 = parseInt(r['Suc']) || 0;
      const doc  = String(r['Doc'] || '');
      const fdoc = r['FechaDoc'] || '';
      const dias = parseInt(r['DiasAtras']) || 0;
      const monto = parseFloat(r['Monto']) || 0;
      const dk = suc2 + '-' + doc;
      if (!docs[dk]) { docs[dk] = { monto: monto, dias: dias }; if (/credito/i.test(tipo)) nCred++; else nDeb++; }
      data.push({
        '0_TIPO':      tipo,
        '1_SUC':       suc2,
        '2_MES':       fdoc.substring(0, 7),
        '3_DOC':       doc,
        '4_CLIENTE':   r['Cliente'] || 'N/D',
        '5_FECHADOC':  fdoc,
        '6_REGISTRO':  r['Registro'] || '',
        '7_DIASATRAS': dias,
        '8_MONTO':     parseFloat(monto.toFixed(2)),
        '9_REFERENCIA':String(r['Referencia'] || ''),
        '10_NCF':      String(r['NCF'] || ''),
        '11_DESC_DET': String(r['DescDet'] || ''),
        '12_DEBITO':   parseFloat((parseFloat(r['Debito']) || 0).toFixed(2)),
        '13_CREDITO':  parseFloat((parseFloat(r['Credito']) || 0).toFixed(2))
      });
    });
    let totMonto = 0, sumDias = 0, maxDias = 0;
    Object.keys(docs).forEach(function(k) { totMonto += docs[k].monto; sumDias += docs[k].dias; if (docs[k].dias > maxDias) maxDias = docs[k].dias; });
    const nDocs = Object.keys(docs).length;
    return {
      kpis: {
        'Notas Retro': nDocs,
        'Notas Crédito': nCred,
        'Notas Débito': nDeb,
        'Días Prom Desfase': nDocs ? parseFloat((sumDias / nDocs).toFixed(1)) : 0,
        'Días Máx': maxDias,
        'Monto RD$': parseFloat(totMonto.toFixed(2))
      },
      data: data
    };
  } catch(e) { throw new Error("Error Notas Retro: " + e.message); }
}

// ═══════════════════════════════════════════════════════════════════════════
// C3 — DISPATCHER SEGURO DE REPORTES + STRIP DE MONEDA (server-side)
// El cliente llama getReporteSeguro(funcName, filtros, token). El permiso de ver
// moneda se resuelve del TOKEN (caché server), NO del cliente. Si no tiene permiso,
// se ELIMINAN las claves de dinero del payload → nunca viajan por la red.
// ═══════════════════════════════════════════════════════════════════════════

const _REPORTES_PERMITIDOS = {
  'getReporteStock':1, 'getReportePackingList':1, 'getReporteHuesos':1, 'getReporteRotacion':1,
  'getReporteAjustes':1, 'getReporteAuditoriaERP':1, 'getReporteERI':1, 'getReporteMermaClase':1,
  'getReporteTransito':1, 'getReporteObsoletos':1, 'getReporteCierresVsERP':1, 'getReporteKardexDiario':1,
  'getReporteKardexSemanal':1, 'getReporteKardexDetalle':1, 'getReporteFugaABC':1, 'getReporteAuditoriaFacturacion':1,
  'getReporteSeguimientoConteos':1, 'getReporteReconciliacionConteoERP':1, 'getReporteExposicionClase':1,
  'getReporteRecepcionProveedor':1, 'getReporteAverias':1, 'getReportePrestamos':1,
  'getReporteAuditMovimientos':1, 'getReporteDevolucionesRetro':1, 'getReporteNotasRetro':1,
  // Cartera Reincidente (Controller_Cartera.js). Calcula contra el ERP en las
  // dos empresas sobre el rango que se pida; no depende del motor local.
  'getReporteCarteraReincidente':1,
  // Expediente de producto (Controller_Expediente.js): el motor de investigación
  // sobre un artículo — qué le pasó y por qué, con veredicto.
  'getReporteExpediente':1,
  // Saldos negativos y descuadres del ERP (Controller_Saldos.js).
  'getReporteSaldos':1,
  // Seguimiento de traslados (Controller_Traslados.js): entre almacenes y entre
  // empresas, renglón a renglón, con las reglas del Expediente.
  'getReporteTraslados':1,
  // Conteos y cómo se cerró cada diferencia (Controller_ConteosCierre.js): por
  // ajuste del ERP o por un recuento posterior que cuadró.
  'getReporteConteosCierre':1,
  // Auditoría de documentos del SIC (Controller_AuditoriaDocumentos.js):
  // duplicados, anulados y rehechos, un caso por fila.
  'getReporteAuditoriaDocumentos':1,
  // El Kárdex de un producto (Controller_Monitor.js). Fase 0 (26/11/2026): era el único reporte que el navegador llamaba
  // directo, sin token; ahora entra por aquí como los demás.
  'getReporteKardex':1
};

function getReporteSeguro(funcName, filtros, token) {
  // Fase 0 (26/11/2026): las getReporte* son privadas (terminan en «_») y solo se llega a ellas por aquí. El navegador
  // sigue mandando el nombre de siempre; aquí se busca la función privada. Sin una sesión viva no contesta.
  if (!_REPORTES_PERMITIDOS[funcName] || typeof globalThis[funcName + '_'] !== 'function') {
    throw new Error("Reporte no permitido: " + funcName);
  }
  // Tanda 2 (26/11/2026): la sesión se lee UNA vez, con _sesionLeer_ (relee al usuario y la renueva). Quien ve montos lo
  // dice la hoja de hoy, no lo que quedó guardado al entrar.
  const sesion = _reporteSesionViva_(token);
  if (!sesion) throw new Error(SESION_VENCIDA);
  const res = globalThis[funcName + '_'](filtros || {}) || {};
  if (!sesion.moneda) _stripMoney_(res);
  delete res._monto;       // lo que el reporte declara como monto es para _stripMoney_: no viaja al navegador
  return res;
}

/** La sesión viva de ese token (la de _sesionLeer_), o null. Un token que no tiene forma de token ni se busca. */
function _reporteSesionViva_(token) {
  token = String(token == null ? '' : token);
  if (!/^[0-9a-f-]{36}$/i.test(token)) return null;
  return _sesionLeer_(token);          // si la hoja de usuarios no se puede leer, sale ese error: no es una sesión vencida
}

/**
 * Elimina las claves de DINERO (RD$/costos) de un resultado de reporte, dejando
 * intactas las de unidades/cantidades. Cubre data, calidad, kpis y estructuras
 * anidadas. (Los KPIs de dinero quedan en '🔒'.)
 */
function _stripMoney_(res) {
  const reKey = /IMPACTO|COSTO|PRECIO|SUBTOTAL|VALOR|EXPOSI|PERDIDA|BRUTA|RIESGO|MONTO|INVERSION|DEBITO|CREDITO|_RD($|_)|RD\$|NET[AO]_?RD|AJ_ERP/i;
  const reKpi = /RD\$|\$|Valor|Impacto|Neto RD|Monto|Exposici|Pérdida|Perdida|Riesgo|Inmovilizado|Bruta|Descuadre|Salidas RD|Entradas RD/i;
  const stripObj = function(o) { if (o && typeof o === 'object') Object.keys(o).forEach(function(k){ if (reKey.test(k)) delete o[k]; }); };
  const stripArr = function(a) { if (Array.isArray(a)) a.forEach(stripObj); };
  if (res.kpis && typeof res.kpis === 'object') Object.keys(res.kpis).forEach(function(k){ if (reKpi.test(k)) res.kpis[k] = '🔒'; });
  stripArr(res.data);
  stripArr(res.calidad);
  if (res.ajustesERP) stripArr(res.ajustesERP.data);
  // Cartera Reincidente: la evolución por año y por mes trae RD$ por período.
  if (res.evolucion) { stripArr(res.evolucion.anios); stripArr(res.evolucion.meses); }
  // Expediente de producto: dinero en la ficha, las señales, las cuatro pruebas de familia y los conteos.
  if (res.pruebas) Object.keys(res.pruebas).forEach(function(k){ stripArr(res.pruebas[k]); });
  stripObj(res.ficha); stripObj(res.senales); stripArr(res.conteos_wms); stripObj(res.residuo);
  if (res.transaccional) {
    ['traslados','devoluciones','packing','ventas','recepciones','rutas'].forEach(function(k){ stripArr(res.transaccional[k]); }); stripObj(res.transaccional.resumen);
    // Dirección, 01/12/2026 (punto 6c): «a quien no ve montos se le quitan la lista y también su cuenta. Decir cuántas
    // ventas fueron por debajo del costo o del mínimo es información de margen.» La marca le dice a la pantalla que no
    // ponga «0 ventas con merma»: no es que no hubo, es que no se le enseñan.
    if (Array.isArray(res.transaccional.ventas)) res.transaccional.ventas = [];
    if (res.transaccional.resumen && typeof res.transaccional.resumen === 'object') delete res.transaccional.resumen.ventas_con_merma;
    res.transaccional.sin_ventas = true;
  }
  if (res.cruces) { stripArr(res.cruces.evaluados); stripArr(res.cruces.candidatos); }
  if (res.alertaNoContados) { stripArr(res.alertaNoContados.items); res.alertaNoContados.impacto = 0; res.alertaNoContados.teorico = 0; }
  // Auditoría de documentos: los nombres de los usuarios del SIC viajan aparte y solo a quien ve moneda; las filas llevan «u12».
  if (res.personas) delete res.personas;
  // ...y el dinero de los pasos de cada caso (la ventana de trazabilidad).
  if (res.trazas) Object.keys(res.trazas).forEach(function(k){ stripArr(res.trazas[k]); });
  // Kárdex (Fase 0, bloque F; 30/11/2026): el % de margen de cada venta y su alerta cuentan como monto.
  if (Array.isArray(res.movimientos)) _kardexSinMargen_(res);
  // Regla general de la dirección (30/11/2026): «todo lo que sale del costo o del precio es monto (margen, % contra el
  // mínimo, utilidad)». Lo que no se reconoce por el nombre lo declara cada reporte en res._monto:
  //   columnas: llaves de cada fila de data · tarjetas: llaves de kpis · listas: listas enteras de la respuesta.
  const monto = res._monto;
  if (monto && typeof monto === 'object') {
    const columnas = Array.isArray(monto.columnas) ? monto.columnas : [];
    if (columnas.length && Array.isArray(res.data)) {
      res.data.forEach(function (fila) { if (fila && typeof fila === 'object') columnas.forEach(function (k) { delete fila[k]; }); });
    }
    (Array.isArray(monto.tarjetas) ? monto.tarjetas : []).forEach(function (k) {
      if (res.kpis && Object.prototype.hasOwnProperty.call(res.kpis, k)) res.kpis[k] = '🔒';
    });
    (Array.isArray(monto.listas) ? monto.listas : []).forEach(function (k) { if (Array.isArray(res[k])) res[k] = []; });
  }
  return res;
}


/**
 * 16. REPORTE FUGA ABC
 * Identifica los productos con mayores diferencias de inventario (ajustes
 * tipo 8,9,17,18,23) en los últimos N meses, ordenados por impacto económico.
 * Incluye tendencia mensual y alerta si el producto tuvo compras recientes
 * pero no registra diferencias (posible omisión de conteos).
 * Filtros: meses (default 12), sucursal, linea, clase.
 */
function getReporteFugaABC_(filtros) {
  const config = getDbConfig_();
  try {
    const meses = Math.min(parseInt(filtros.meses) || 12, 12);
    const suc   = String(filtros.sucursal || '').trim();
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'" : '';
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';

    // Período seleccionado para Aj.+/Aj.- (columnas de totales)
    // Si el usuario define fechaInicio/fechaFin se filtra por ese rango de meses (YYYY-MM).
    const fIni  = filtros.fechaInicio || null;
    const fFin  = filtros.fechaFin   || null;
    const mesIni = fIni ? fIni.substring(0, 7) : null;  // 'YYYY-MM'
    const mesFin = fFin ? fFin.substring(0, 7) : null;

    // Expresiones para TotalPos/TotalNeg limitadas al período elegido
    const totalPosExpr = (mesIni && mesFin)
      ? "SUM(CASE WHEN p.Mes >= '" + mesIni + "' AND p.Mes <= '" + mesFin + "' THEN p.DiferenciaPos ELSE 0 END)"
      : "SUM(p.DiferenciaPos)";
    const totalNegExpr = (mesIni && mesFin)
      ? "SUM(CASE WHEN p.Mes >= '" + mesIni + "' AND p.Mes <= '" + mesFin + "' THEN p.DiferenciaNeg ELSE 0 END)"
      : "SUM(p.DiferenciaNeg)";

    // Columnas pivote mensuales — tendencia NETA signada (Entradas − Salidas por mes)
    // Convención: Entradas positivo, Salidas negativo.
    // Valor negativo = pérdida neta ese mes; positivo = recuperación/ganancia neta.
    var monthlyCols = '';
    for (var i = 0; i < 12; i++) {
      monthlyCols +=
        "SUM(CASE WHEN p.Mes = CONVERT(varchar(7), DATEADD(MONTH, -" + i + ", GETDATE()), 120) " +
        "THEN (p.DiferenciaPos - p.DiferenciaNeg) ELSE 0 END) AS M" + (i < 10 ? "0" + i : i) + ", ";
    }

    function buildFugaDifsBlock(db) {
      return (
        "SELECT COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster, " +
          "CONVERT(varchar(7), d.MODIFICADO, 120) AS Mes, " +
          // Entradas de ajuste (Accion='Entrada', Cantidad > 0)
          "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE 0 END) AS DiferenciaPos, " +
          // Salidas de ajuste (Accion<>'Entrada', Cantidad como positivo para acumular)
          "SUM(CASE WHEN cm.Accion <> 'Entrada' THEN d.Cantidad ELSE 0 END) AS DiferenciaNeg, " +
          // Suma absoluta — solo usada para alerta de omisión de conteos
          "SUM(ABS(d.Cantidad)) AS DiferenciaAbs " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_f WITH (NOLOCK) ON COALESCE(dep.MasterID, d.ArticuloID) = art_f.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON art_f.LineaID = lin.LineaID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON art_f.ClaseID = cls.ClaseID " +
        "WHERE d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") " +
          "AND d.MODIFICADO >= DATEADD(MONTH, -" + meses + ", GETDATE()) " +
          almFilter + linea + clase + " " +
        "GROUP BY COALESCE(dep.MasterID, d.ArticuloID), CONVERT(varchar(7), d.MODIFICADO, 120) "
      );
    }

    function buildComprasRecientesBlock(db) {
      return (
        "SELECT DISTINCT COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "WHERE cm.Accion = 'Entrada' AND d.ClaseMovimientoID NOT IN (8, 9, 17, 18, 23) " +
          "AND d.MODIFICADO >= DATEADD(MONTH, -3, GETDATE()) " + almFilter
      );
    }

    const q =
      "WITH DifsPorMes AS ( " +
        buildFugaDifsBlock(config.dbDpe) +
        "UNION ALL " +
        buildFugaDifsBlock(config.dbSic) +
      "), " +
      "DifAgg AS ( " +
        "SELECT ArticuloMaster, Mes, " +
          "SUM(DiferenciaPos) AS DiferenciaPos, " +
          "SUM(DiferenciaNeg) AS DiferenciaNeg, " +
          "SUM(DiferenciaAbs) AS DiferenciaAbs " +
        "FROM DifsPorMes GROUP BY ArticuloMaster, Mes " +
      "), " +
      "ComprasAgg AS ( " +
        "SELECT DISTINCT ArticuloMaster FROM ( " +
          buildComprasRecientesBlock(config.dbDpe) +
          "UNION ALL " +
          buildComprasRecientesBlock(config.dbSic) +
        ") x " +
      ") " +
      "SELECT TOP 500 " +
        "p.ArticuloMaster, " +
        "MAX(art.Nombre) AS Nombre, " +
        "MAX(ISNULL(lin.Nombre, 'SIN LINEA')) AS Linea, " +
        "MAX(ISNULL(cls.Nombre, 'SIN CLASE')) AS Clase, " +
        "MAX(art.CostoUltimo) AS CostoUnit, " +
        monthlyCols +
        // Totales Aj.+/Aj.- filtrados al período elegido
        totalPosExpr + " AS TotalPos, " +
        totalNegExpr + " AS TotalNeg, " +
        // TotalDifs (suma absoluta 12m) solo para alerta de omisión de conteos
        "SUM(p.DiferenciaAbs) AS TotalDifs, " +
        "COUNT(DISTINCT p.Mes) AS MesesConDifs, " +
        // Diferencia neta últimos 3 meses — Entradas − Salidas (negativo = pérdida)
        "SUM(CASE WHEN p.Mes >= CONVERT(varchar(7), DATEADD(MONTH,-3,GETDATE()), 120) " +
          "THEN (p.DiferenciaPos - p.DiferenciaNeg) ELSE 0 END) AS DifUlt3Meses, " +
        "MAX(CASE WHEN cr.ArticuloMaster IS NOT NULL THEN 1 ELSE 0 END) AS TieneComprasRecientes " +
      "FROM DifAgg p " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON p.ArticuloMaster = art.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
      "LEFT JOIN ComprasAgg cr ON p.ArticuloMaster = cr.ArticuloMaster " +
      "GROUP BY p.ArticuloMaster " +
      "ORDER BY ABS(" + totalNegExpr + " - " + totalPosExpr + ") * MAX(art.CostoUltimo) DESC";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    let totalImpacto = 0, alertasSinConteo = 0;

    // Etiquetas de mes para el frontend (M00 = mes actual)
    const now = new Date();
    const monthLabels = [];
    for (var j = 0; j < 12; j++) {
      var d2 = new Date(now.getFullYear(), now.getMonth() - j, 1);
      monthLabels.push(
        d2.getFullYear() + '-' + String(d2.getMonth() + 1).padStart(2, '0')
      );
    }

    rows.forEach(function(r) {
      const totalPos  = parseFloat(r['TotalPos'])  || 0;
      const totalNeg  = parseFloat(r['TotalNeg'])  || 0;
      const totalDifs = parseFloat(r['TotalDifs']) || 0;
      const costoUnit = parseFloat(r['CostoUnit']  || 0);
      const difUlt3   = parseFloat(r['DifUlt3Meses']) || 0;
      const tieneCompras = parseInt(r['TieneComprasRecientes']) === 1;

      // Convención: Entradas positivo, Salidas negativo.
      // netoFuga negativo = pérdida (más salidas que entradas); positivo = ganancia/recuperación.
      const netoFuga  = parseFloat((totalPos - totalNeg).toFixed(2));
      // Impacto signado: negativo = costo de la pérdida; positivo = recuperación
      const impacto   = parseFloat((netoFuga * costoUnit).toFixed(2));
      totalImpacto += impacto;

      var alerta = '';
      // difUlt3 ahora es signado: 0 significa sin movimiento en últimos 3 meses
      if (tieneCompras && Math.abs(difUlt3) < 0.001 && totalDifs > 0) {
        alerta = 'REVISAR CONTEOS';
        alertasSinConteo++;
      } else if (tieneCompras && Math.abs(difUlt3) < 0.001 && totalDifs === 0) {
        alerta = 'SIN DIFERENCIAS';
        alertasSinConteo++;
      }

      // Tendencia: array [M00, M01, ..., M11]
      var trend = [];
      for (var k = 0; k < 12; k++) {
        var key = 'M' + (k < 10 ? '0' + k : k);
        trend.push(parseFloat(r[key]) || 0);
      }

      data.push({
        '1_ID':       r['ArticuloMaster'] || '',
        '2_DESC':     r['Nombre'] || '',
        '3_LINEA':    r['Linea'] || '',
        '4_CLASE':    r['Clase'] || '',
        '5_COSTO':    parseFloat(costoUnit.toFixed(2)),
        '6_POS':      parseFloat(totalPos.toFixed(2)),
        '7_NEG':      parseFloat(totalNeg.toFixed(2)),
        '8_TOTAL':    netoFuga,
        '9_IMPACTO':  impacto,
        '10_MESES':   parseInt(r['MesesConDifs']) || 0,
        '11_DIF_3M':  parseFloat(difUlt3.toFixed(2)),
        '12_ALERTA':  alerta,
        '13_TREND':   JSON.stringify(trend)
      });
    });

    return {
      kpis: {
        'Productos con Fugas': data.length,
        'Impacto Total $': Math.round(totalImpacto),
        'Alertas Sin Conteo': alertasSinConteo
      },
      data: data,
      monthLabels: monthLabels
    };
  } catch(e) { throw new Error("Error Fuga ABC: " + e.message); }
}


/**
 * 17. AUDITORÍA DE FACTURACIÓN — VENTAS BAJO PRECIO MÍNIMO
 * =========================================================
 * Detecta líneas de factura donde el precio de venta está por debajo del
 * precio mínimo o del costo. Precios obtenidos directamente de TinvArticulos:
 *   PrecioM  → precio mínimo (piso absoluto)
 *   Precio4  → L1  |  Precio3 → L2  |  Precio2 → L3
 *   Precio1  → L4  |  PrecioP → L5 (precio máximo de lista)
 * Todos multiplicados × 1.18 cuando Itbis = 1.
 *
 * Una fila por ArticuloID × DocumentoID. Incluye DocumentoID de facturas
 * que generaron márgenes bajo mínimo. Filtros: fechaInicio, fechaFin,
 * sucursal, soloAnomalias (default: true = solo BAJO MÍNIMO/BAJO COSTO).
 */
function getReporteAuditoriaFacturacion_(filtros) {
  const config  = getDbConfig_();
  try {
    const fIni    = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 30 * 24 * 3600000)).split(' ')[0];
    const fFin    = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];
    const suc     = String(filtros.sucursal || '').trim();
    const soloMin = filtros.soloAnomalias !== false;
    const sucFil  = suc ? "AND vf.SucursalID = " + parseInt(suc) : '';

    // ── Bloque de ventas por BD: agrupa por DocumentoID × ArticuloID ─────────
    // Los precios/costos vienen directamente de TinvArticulos — sin join extra.
    function buildBlock(db) {
      return (
        "SELECT " +
          "vf.DocumentoID, vf.SucursalID, " +
          "CONVERT(varchar(10), vf.Fecha, 120) AS Fecha, " +
          "vd.ArticuloID, " +
          "ISNULL(art.Nombre, '?') AS Nombre, " +
          "ISNULL(lin.Nombre, 'SIN LINEA') AS Linea, " +
          "SUM(vd.Cantidad)        AS Cantidad, " +
          "SUM(vd.Neto)            AS VentaNeta, " +
          // Costo y precios del artículo (MAX seguro: 1 fila por ArticuloID)
          "MAX(art.CostoUltimo)    AS CostoUltimo, " +
          "MAX(art.PrecioM)        AS PrecioM, " +
          "MAX(art.Precio4)        AS Precio4, " +
          "MAX(art.Precio3)        AS Precio3, " +
          "MAX(art.Precio2)        AS Precio2, " +
          "MAX(art.Precio1)        AS Precio1, " +
          "MAX(art.PrecioP)        AS PrecioP, " +
          "MAX(CAST(art.Itbis AS INT)) AS Itbis " +
        "FROM " + db + ".dbo.TvenFacturasDetalle vd WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TvenFacturas vf WITH (NOLOCK) " +
          "ON vf.DocumentoID = vd.DocumentoID AND vf.FacturaID = vd.FacturaID " +
        "JOIN " + db + ".dbo.TinvArticulos art WITH (NOLOCK) ON vd.ArticuloID = art.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
        "WHERE vf.Estado = 'Completa' " +
          "AND vf.Fecha >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND vf.Fecha <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          "AND vd.Cantidad > 0 " +
          sucFil + " " +
          "AND vf.ClienteID NOT IN (" + EXCLUIR_CLIENTES_BI + ") " +
        "GROUP BY vf.DocumentoID, vf.SucursalID, vf.Fecha, vd.ArticuloID, art.Nombre, lin.Nombre "
      );
    }

    // ── Query: UNION ambas BDs → Calc aplica ITBIS → filtro exterior ─────────
    const q =
      "WITH VentasRaw AS ( " +
        buildBlock(config.dbDpe) +
        "UNION ALL " +
        buildBlock(config.dbSic) +
      "), " +
      // Calc: precalcula FImp y PrecioUnit para usarlos en WHERE y SELECT final
      "Calc AS ( " +
        "SELECT *, " +
          "CASE WHEN Itbis = 1 THEN 1.18 ELSE 1.0 END AS FImp, " +
          "ROUND(VentaNeta / NULLIF(Cantidad, 0), 4) AS PrecioUnit " +
        "FROM VentasRaw " +
      ") " +
      "SELECT TOP 3000 " +
        "DocumentoID, SucursalID, Fecha, ArticuloID, Nombre, Linea, " +
        "Cantidad, VentaNeta, PrecioUnit, " +
        // Costo y precios con ITBIS incluido
        "ROUND(CostoUltimo * FImp, 4) AS CostoBase, " +
        "ROUND(PrecioM  * FImp, 4)   AS PrecioMin, " +  // piso absoluto
        "ROUND(Precio4  * FImp, 4)   AS Precio_L1, " +
        "ROUND(Precio3  * FImp, 4)   AS Precio_L2, " +
        "ROUND(Precio2  * FImp, 4)   AS Precio_L3, " +
        "ROUND(Precio1  * FImp, 4)   AS Precio_L4, " +
        "ROUND(PrecioP  * FImp, 4)   AS Precio_L5, " +
        // Márgenes
        "ROUND((PrecioUnit - CostoUltimo * FImp) / NULLIF(PrecioUnit, 0) * 100, 2)         AS MargenBrutoPct, " +
        "ROUND((PrecioUnit - PrecioM * FImp) / NULLIF(PrecioM * FImp, 0) * 100, 2)         AS MargenVsMinPct " +
      "FROM Calc " +
      (soloMin ? "WHERE PrecioUnit < PrecioM * FImp OR PrecioUnit < CostoUltimo * FImp " : "") +
      "ORDER BY MargenVsMinPct ASC";

    const rows = ejecutarConsultaSQL_(q);
    const data = [];
    const docsAfectados = new Set();
    let bajoCosto = 0, bajoMinimo = 0, sinPrecio = 0;

    rows.forEach(function(r) {
      const precioUnit  = parseFloat(r['PrecioUnit']     || 0);
      const costoBase   = parseFloat(r['CostoBase']      || 0);
      const precioMin   = parseFloat(r['PrecioMin']      || 0);
      const margenBruto = parseFloat(isNaN(r['MargenBrutoPct']) ? 'NaN' : r['MargenBrutoPct']);
      const margenMin   = parseFloat(isNaN(r['MargenVsMinPct'])  ? 'NaN' : r['MargenVsMinPct']);
      const docID       = r['DocumentoID'] || '';

      var estado;
      if (precioMin <= 0) {
        estado = 'SIN PRECIO LISTA'; sinPrecio++;
      } else if (precioUnit < costoBase) {
        estado = 'BAJO COSTO'; bajoCosto++; docsAfectados.add(docID);
      } else if (precioUnit < precioMin) {
        estado = 'BAJO MÍNIMO'; bajoMinimo++; docsAfectados.add(docID);
      } else {
        estado = 'OK';
      }

      data.push({
        '01_FECHA'         : r['Fecha']              || '',
        '02_SUC'           : parseInt(r['SucursalID']) || 0,
        '03_DOCUMENTO'     : docID,
        '04_ARTICULO'      : r['ArticuloID']         || '',
        '05_NOMBRE'        : r['Nombre']             || '',
        '06_LINEA'         : r['Linea']              || '',
        '07_CANTIDAD'      : parseFloat((parseFloat(r['Cantidad']  || 0)).toFixed(2)),
        '08_VENTA_NETA'    : parseFloat((parseFloat(r['VentaNeta'] || 0)).toFixed(2)),
        '09_PRECIO_REAL'   : parseFloat(precioUnit.toFixed(4)),
        '10_COSTO_BASE'    : parseFloat(costoBase.toFixed(4)),
        '11_PRECIO_MIN'    : parseFloat(precioMin.toFixed(4)),
        '12_PRECIO_L1'     : parseFloat((parseFloat(r['Precio_L1'] || 0)).toFixed(4)),
        '13_PRECIO_L3'     : parseFloat((parseFloat(r['Precio_L3'] || 0)).toFixed(4)),
        '14_PRECIO_L5'     : parseFloat((parseFloat(r['Precio_L5'] || 0)).toFixed(4)),
        '15_MARGEN_BRUTO%' : isNaN(margenBruto) ? null : parseFloat(margenBruto.toFixed(2)),
        '16_MARGEN_VS_MIN%': isNaN(margenMin)   ? null : parseFloat(margenMin.toFixed(2)),
        '17_ESTADO'        : estado
      });
    });

    return {
      kpis: {
        'Líneas Analizadas'    : data.length,
        'Bajo Costo (crítico)' : bajoCosto,
        'Bajo Mínimo'          : bajoMinimo,
        'Documentos Afectados' : docsAfectados.size,
        'Sin Precio Lista'     : sinPrecio
      },
      data: data,
      docsAfectados: Array.from(docsAfectados),
      // Todo esto sale del precio o del costo: la venta neta, los dos márgenes, el estado (precio contra costo y contra
      // mínimo), las tarjetas que cuentan esos estados y la lista de documentos afectados.
      _monto: { columnas: ['08_VENTA_NETA', '15_MARGEN_BRUTO%', '16_MARGEN_VS_MIN%', '17_ESTADO'],
                tarjetas: ['Bajo Costo (crítico)', 'Bajo Mínimo', 'Documentos Afectados', 'Sin Precio Lista'],
                listas: ['docsAfectados'] }
    };
  } catch(e) { throw new Error("Error Auditoría Facturación: " + e.message); }
}


/**
 * 18. KARDEX DETALLADO POR DOCUMENTO
 * Muestra los movimientos individuales (sin agrupar) incluyendo
 * MovimientoID y DocumentoID para auditar cada transacción.
 * Agrupa opcionalmente por Almacén y Día.
 * Filtros: fechaInicio, fechaFin, sucursal, linea, clase.
 * Default: últimos 7 días.
 */
function getReporteKardexDetalle_(filtros) {
  const config = getDbConfig_();
  try {
    const fIni = filtros.fechaInicio || formatDateISO_(new Date(new Date().getTime() - 7 * 24 * 3600000)).split(' ')[0];
    const fFin = filtros.fechaFin   || formatDateISO_(new Date()).split(' ')[0];
    const suc  = String(filtros.sucursal || '').trim();
    const almFilter = suc ? " AND d.AlmacenID = " + parseInt(suc) : '';
    const linea = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'" : '';
    const clase = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'" : '';

    function buildDetalleBlock(db) {
      return (
        "SELECT " +
          "d.MovimientoID, " +
          "m.DocumentoID, " +
          "CONVERT(varchar(10), d.MODIFICADO, 23) AS Fecha, " +
          "d.AlmacenID, " +
          "COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster, " +
          "ISNULL(art_m.Nombre, art.Nombre) AS Nombre, " +
          "ISNULL(lin.Nombre, 'SIN LINEA') AS Linea, " +
          "ISNULL(cls.Nombre, 'SIN CLASE') AS Clase, " +
          "cm.Nombre AS TipoMovimiento, " +
          "cm.Accion AS Accion, " +
          "d.Cantidad, " +
          "d.CostoUltimo AS Costo " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvMovimientos m WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "JOIN " + db + ".dbo.TinvArticulos art WITH (NOLOCK) ON d.ArticuloID = art.ArticuloID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
        "WHERE d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
          almFilter + linea + clase + " "
      );
    }

    const q =
      "WITH KardexDetalle AS ( " +
        buildDetalleBlock(config.dbDpe) +
        "UNION ALL " +
        buildDetalleBlock(config.dbSic) +
      ") " +
      "SELECT TOP 3000 " +
        "MovimientoID, DocumentoID, Fecha, AlmacenID, ArticuloMaster, " +
        "MAX(Nombre) AS Nombre, MAX(Linea) AS Linea, MAX(Clase) AS Clase, " +
        "TipoMovimiento, Accion, SUM(Cantidad) AS Cantidad, MAX(Costo) AS Costo " +
      "FROM KardexDetalle " +
      "GROUP BY MovimientoID, DocumentoID, Fecha, AlmacenID, ArticuloMaster, TipoMovimiento, Accion " +
      "ORDER BY Fecha DESC, AlmacenID, DocumentoID, MovimientoID";

    const rows = ejecutarConsultaSQL_(q);
    // Consolidar por Producto Master con movimientos anidados
    const productMap = {};
    let totalEnt = 0, totalSal = 0;

    rows.forEach(function(r) {
      const artId  = r['ArticuloMaster'] || '';
      const cant   = parseFloat(r['Cantidad']) || 0;
      const costo  = parseFloat(r['Costo'])    || 0;
      const accion = r['Accion'] || '';
      if (accion === 'Entrada') totalEnt += cant;
      else totalSal += cant;

      if (!productMap[artId]) {
        productMap[artId] = {
          id:      artId,
          nombre:  r['Nombre']  || '',
          linea:   r['Linea']   || '',
          clase:   r['Clase']   || '',
          totalEnt: 0, totalSal: 0, totalMov: 0,
          movimientos: []
        };
      }
      const p = productMap[artId];
      if (accion === 'Entrada') p.totalEnt += cant;
      else p.totalSal += cant;
      p.totalMov++;
      p.movimientos.push({
        fecha:  r['Fecha']          || '',
        alm:    parseInt(r['AlmacenID']) || 0,
        docId:  r['DocumentoID']    || '-',
        movId:  r['MovimientoID']   || '',
        tipo:   r['TipoMovimiento'] || '',
        accion: accion,
        cant:   parseFloat(cant.toFixed(2)),
        costo:  parseFloat(costo.toFixed(2))
      });
    });

    const data = Object.values(productMap);
    // Ordenar: mayor volumen total primero
    data.sort(function(a, b) { return (b.totalEnt + b.totalSal) - (a.totalEnt + a.totalSal); });
    data.forEach(function(p) {
      p.movimientos.sort(function(a, b) { return b.fecha.localeCompare(a.fecha); });
      p.totalEnt = parseFloat(p.totalEnt.toFixed(2));
      p.totalSal = parseFloat(p.totalSal.toFixed(2));
    });

    return {
      kpis: {
        'Productos': data.length,
        'Total Movimientos': rows.length,
        'Total Entradas': Math.round(totalEnt),
        'Total Salidas':  Math.round(totalSal)
      },
      data: data
    };
  } catch(e) { throw new Error("Error Kardex Detalle: " + e.message); }
}


/**
 * 13B. SEGUIMIENTO Y VALIDACIÓN DE CONTEOS E INVENTARIO
 * ---------------------------------------------------------------------------
 * Reporte integral que combina 4 lentes sobre TODOS los conteos (Cíclico,
 * Recuento, Recepción, General, por Clase):
 *   A. Validación / Calidad del conteo (Sheets, TODO lo contado).
 *   B. Ajustes reales aplicados en el SIC ERP (SQL, rango histórico propio).
 *   C. Consolidado final de cierre ("última verdad" = último conteo del producto).
 *   D. Tendencia por producto (serie unificada conteos + ajustes ERP).
 *
 * Dos rangos independientes:
 *   - filtros.conteoInicio / conteoFin : qué conteos analizar (por su fecha).
 *   - filtros.ajusteInicio / ajusteFin : histórico de ajustes ERP (puede ser
 *     mayor y anterior al rango de conteos, para medir comportamiento).
 * Otros: filtros.sucursal, filtros.tipo, filtros.conteoId (opcionales).
 *
 * Todas las diferencias se exponen en cantidad (unidades) y en RD$.
 * Devuelve { kpis, data, calidad, ajustesERP }.
 */
function getReporteSeguimientoConteos_(filtros) {
  filtros = filtros || {};
  const config = getDbConfig_();
  try {
    // ─── Rangos de fecha ───────────────────────────────────────────────
    const hoy = new Date();
    const conteoIni = filtros.conteoInicio ? new Date(filtros.conteoInicio + 'T00:00:00')
                                           : new Date(hoy.getTime() - 90 * 24 * 3600000);
    const conteoFin = filtros.conteoFin ? new Date(filtros.conteoFin + 'T23:59:59') : new Date();
    const ajusteIniStr = filtros.ajusteInicio
      || Utilities.formatDate(new Date(conteoIni.getTime() - 180 * 24 * 3600000), SCRIPT_TIMEZONE, "yyyy-MM-dd");
    const ajusteFinStr = filtros.ajusteFin
      || Utilities.formatDate(conteoFin, SCRIPT_TIMEZONE, "yyyy-MM-dd");

    const sucF = String(filtros.sucursal || '').trim();
    const tipoF = String(filtros.tipo || '').trim().toLowerCase();
    const conteoIdF = String(filtros.conteoId || '').trim();
    // Normalizador robusto: sin acentos, espacios colapsados, mayúsculas.
    // Evita falsos negativos por la Ñ (p.ej. "PAÑALES") o espacios/casing.
    const normTxt = function(s) {
      return String(s || '').toUpperCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
    };
    const lineaF = normTxt(filtros.linea);
    const claseF = normTxt(filtros.clase);
    // Inventario General: incluir artículos con existencia SIC en las clases contadas
    // que NO se contaron (el ERP los pone en 0). Cíclico: dejar en false (solo hojas).
    const incluirNoContados = (filtros.incluirNoContados === true || filtros.incluirNoContados === 'true');
    // Modo Inventario General: teórico = existencia al FINAL del día 'desde' (por
    // movimientos), en vez del snapshot del conteo. Por defecto false (snapshot).
    const modoGeneral = (filtros.modoGeneral === true || filtros.modoGeneral === 'true');
    const fechaCorteGeneral = filtros.conteoInicio || Utilities.formatDate(conteoIni, SCRIPT_TIMEZONE, "yyyy-MM-dd");

    // ─── Lectura de conteos (Google Sheets) ────────────────────────────
    const ss = getWmsSheet_();
    const shH = ss.getSheetByName('WMS_Conteos_Header');
    const shD = ss.getSheetByName('WMS_Conteos_Detalle');
    if (!shH || shH.getLastRow() <= 1 || !shD || shD.getLastRow() <= 1) {
      return { kpis: { 'Conteos Analizados': 0, 'Productos Contados': 0 }, data: [], calidad: [], ajustesERP: { data: [], resumen: [] } };
    }

    const dataH = shH.getDataRange().getValues().slice(1);
    const dataD = shD.getDataRange().getValues().slice(1);

    // Estados que representan un conteo CERRADO (dato final válido).
    // 'Cancelado - No Cumplimiento' = cancelado por vencimiento (auto): SÍ muestra el
    // dato que arrojó. 'Cancelado' (a secas) = cancelado por el administrador: se EXCLUYE.
    const ESTADOS_CERRADOS = new Set(['Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Exportado ERP', 'Completado', 'Ajustado', 'Cancelado - No Cumplimiento']);
    const esCancelAdmin = function(est) { return est === 'Cancelado'; };

    // Mapa de encabezados (incluye ABIERTOS y recuentos)
    const headers = {}; // id -> {id, fecha:Date, estado, tipo, alm, padre}
    dataH.forEach(function(r) {
      const id = String(r[0] || '').trim();
      if (!id) return;
      const fRaw = r[8] || r[1]; // fin si existe, si no creación
      headers[id] = {
        id: id,
        fecha: fRaw ? new Date(fRaw) : null,
        estado: String(r[5] || '').trim(),
        tipo: String(r[2] || '').trim(),
        alm: String(r[4] || '').trim(),
        padre: String(r[14] || '').trim()
      };
    });

    // Raíz de la genealogía (recuento → padre → … → raíz)
    function rootOf(id) {
      let cur = headers[id], guard = 0;
      while (cur && cur.padre && headers[cur.padre] && guard < 12) { cur = headers[cur.padre]; guard++; }
      return cur ? cur.id : id;
    }

    // Incluir un EVENTO (raíz + sus recuentos) si CUALQUIER etapa cae en el
    // rango de fechas y pasa los filtros. Así un recuento hecho en el rango
    // arrastra su conteo raíz (aunque sea de días previos) para mostrar la
    // evolución completa, y no se pierde ningún conteo del período.
    const rootsIncluidas = {};
    const rootConteoIdF = conteoIdF ? rootOf(conteoIdF) : '';
    Object.keys(headers).forEach(function(id) {
      const hd = headers[id];
      if (hd.estado === 'Cancelado') return;
      const rid = rootOf(id);
      if (rootConteoIdF) { if (rid === rootConteoIdF) rootsIncluidas[rid] = true; return; }
      if (sucF && hd.alm !== sucF) return;
      if (tipoF && hd.tipo.toLowerCase().indexOf(tipoF) < 0) return;
      if (!hd.fecha || hd.fecha < conteoIni || hd.fecha > conteoFin) return;
      rootsIncluidas[rid] = true;
    });

    // Etapas por raíz (todas las etapas del evento, ordenadas por fecha) → stageIdx
    const etapasPorRoot = {}; // rootId -> [ids]
    Object.keys(headers).forEach(function(id) {
      if (headers[id].estado === 'Cancelado') return;
      const rid = rootOf(id);
      if (!rootsIncluidas[rid]) return;
      (etapasPorRoot[rid] = etapasPorRoot[rid] || []).push(id);
    });
    const stageIdx = {}; // conteoId -> índice 1-based dentro de su evento
    let totalEtapas = 0;
    Object.keys(etapasPorRoot).forEach(function(rid) {
      etapasPorRoot[rid].sort(function(a, b) {
        const fa = headers[a].fecha ? headers[a].fecha.getTime() : 0;
        const fb = headers[b].fecha ? headers[b].fecha.getTime() : 0;
        return fa - fb;
      });
      etapasPorRoot[rid].forEach(function(id, i) { stageIdx[id] = i + 1; totalEtapas++; });
    });

    // ─── Detalle por producto → lista PLANA de etapas (cronológica) ────
    // productos[cod] = { desc, stages: [ {fecha, estado, teorico, fisico, costo, dif, cerrado} ] }
    const productos = {};
    dataD.forEach(function(r) {
      const cid = String(r[1] || '').trim();
      const idx = stageIdx[cid];
      if (!idx) return; // conteo no incluido
      const cod = cleanID_(r[2]);
      if (!cod) return;
      const teorico = safeFloat_(r[6]);
      const costo   = safeFloat_(r[7]);
      const fisico  = safeFloat_(r[12]);
      const difStored = (r[14] === '' || r[14] === null || r[14] === undefined) ? null : safeFloat_(r[14]);
      const dif = difStored === null ? (fisico - teorico) : difStored;
      const estadoEt = headers[cid].estado;
      // Cerrado = estado final válido (incluye cancelado por vencimiento) con datos capturados.
      const cerrado = ESTADOS_CERRADOS.has(estadoEt) && (Math.abs(teorico) > 0 || Math.abs(fisico) > 0 || difStored !== null);
      const tieneDatos = Math.abs(teorico) > 0 || Math.abs(fisico) > 0 || difStored !== null;

      if (!productos[cod]) productos[cod] = { desc: String(r[3] || '').trim(), stages: [] };
      if (!productos[cod].desc) productos[cod].desc = String(r[3] || '').trim();
      productos[cod].stages.push({
        fecha: headers[cid].fecha, conteoId: cid, estado: estadoEt,
        almacen: String(headers[cid].alm || '').trim(),
        teorico: teorico, fisico: fisico, costo: costo, dif: dif,
        cerrado: cerrado, tieneDatos: tieneDatos
      });
    });

    const codigos = Object.keys(productos);
    const jerarquia = _seguimientoJerarquiaBatch_(codigos, config);
    const erp = _seguimientoAjustesERP_(ajusteIniStr, ajusteFinStr, sucF, config);
    const erpPorProd = erp.porProducto;

    // ─── Existencia y costo EN VIVO del SIC (base del ERP) ─────────────
    // El ERP aplica: Ajuste = (Físico contado − Existencia SIC) × CostoUltimo,
    // por artículo/almacén. Recalculamos con la MISMA base para que el Impacto
    // del reporte CONCUERDE con lo que se aplica al postear.
    const almSet = {};
    codigos.forEach(function(cod) { productos[cod].stages.forEach(function(s) { if (s.almacen) almSet[s.almacen] = true; }); });
    const sicLive = _seguimientoExistenciaBatch_(codigos, Object.keys(almSet), config);

    // Modo Inventario General: existencia al final del día 'desde' = existencia actual
    // − movimientos netos posteriores a esa fecha. Fallback per-clave a snapshot.
    const saldoBatch = modoGeneral
      ? _seguimientoSaldoBatch_(codigos, Object.keys(almSet), fechaCorteGeneral, sicLive.exist, config)
      : {};

    const round2 = function(n) { return parseFloat((n || 0).toFixed(2)); };

    // ─── Construcción por producto ─────────────────────────────────────
    const filas = [];
    const calMap = {};
    let totProductos = 0, totExactos = 0, totUndAjuste = 0, totImpacto = 0, totTeorico = 0, totFisico = 0;
    let nMejora = 0, nEmpeora = 0, nEstable = 0, nPend = 0, nNoContados = 0;

    codigos.forEach(function(cod) {
      const p = productos[cod];
      // Todas las etapas del producto, en orden cronológico
      const stages = p.stages.slice().sort(function(a, b) {
        const fa = a.fecha ? a.fecha.getTime() : 0, fb = b.fecha ? b.fecha.getTime() : 0;
        return fa - fb;
      });
      const closed = stages.filter(function(s) { return s.cerrado; });

      let final, difStages, nConteos, estadoFinal, tendencia, enProceso = false;
      const h = jerarquia[cod] || { linea: 'SIN CLASIFICAR', clase: 'SIN CLASIFICAR', subclase: 'SIN CLASIFICAR' };
      // Filtros de Línea / Clase (aplican a detalle, calidad y KPIs)
      if (lineaF && normTxt(h.linea) !== lineaF) return;
      if (claseF && normTxt(h.clase) !== claseF) return;
      const erpProd = erpPorProd[cod] || { movs: 0, und: 0, rd: 0 };

      if (closed.length > 0) {
        // Último conteo CERRADO = dato final. Si hay un recuento posterior sin
        // cerrar, se mantiene la base del conteo anterior (no se pone en 0).
        final = closed[closed.length - 1];
        difStages = closed.map(function(s) { return s.dif; });
        nConteos = closed.length;
        const lastF = final.fecha ? final.fecha.getTime() : 0;
        enProceso = stages.some(function(s) {
          return !s.cerrado && !esCancelAdmin(s.estado) && (s.fecha ? s.fecha.getTime() : 0) > lastF;
        });
        estadoFinal = enProceso ? ('Recuento en proceso · base: ' + final.estado) : final.estado;
      } else {
        // Sin ningún conteo cerrado todavía: pendiente.
        const conDatos = stages.filter(function(s) { return s.tieneDatos; });
        final = conDatos.length ? conDatos[conDatos.length - 1]
              : (stages.length ? stages[stages.length - 1] : { teorico: 0, fisico: 0, costo: 0, dif: 0, estado: 'Pendiente' });
        difStages = [];
        nConteos = 0;
        estadoFinal = final.estado || 'Pendiente';
      }

      // Fórmula ERP con COSTO ACTUAL (CostoUltimo del SIC).
      // Teórico según el modo:
      //  - Por defecto (snapshot): existencia capturada AL MOMENTO del conteo.
      //  - Inventario General (filtros.modoGeneral): existencia al FINAL del día
      //    'desde' (saldo por movimientos) — se resuelve en `saldoBatch`.
      const almFinal   = String(final.almacen || sucF || '').trim();
      const existKey   = cod + '|' + almFinal;
      const teoricoF   = (modoGeneral && saldoBatch[existKey] !== undefined) ? saldoBatch[existKey] : final.teorico;
      const costoLive  = (almFinal === '102') ? sicLive.costoSic[cod] : sicLive.costoDpe[cod];
      const costoF     = (costoLive !== undefined && costoLive !== null) ? costoLive
                        : (final.costo || Math.max.apply(null, stages.map(function(s) { return s.costo; }).concat([0])));
      const fisicoF    = final.fisico;
      const difFinal   = round2(fisicoF - teoricoF);   // (físico − existencia) × costo actual = método ERP
      const impacto    = round2(difFinal * costoF);
      const exacto     = Math.abs(difFinal) < 0.001;

      // ─── Tendencia sobre el ACUMULADO de ajustes ───────────────────────
      // Histórico = ajustes ERP netos ya aplicados (rango histórico).
      // Nuevo acumulado = histórico + ajuste actual propuesto (dif del conteo).
      // Mientras más cerca de 0 el acumulado, mejor. % mejora = reducción del |acumulado|.
      const histU  = erpProd.und;                 // acumulado histórico (unidades)
      const histRD = erpProd.rd;                  // acumulado histórico (RD$)
      const acumU  = closed.length ? round2(histU + difFinal) : round2(histU);
      const acumRD = closed.length ? round2(histRD + impacto) : round2(histRD);
      const hayHist = erpProd.movs > 0 || Math.abs(histU) > 0.001;
      let mejoraPct = '';
      if (closed.length === 0) {
        tendencia = 'PENDIENTE'; nPend++;
      } else if (!hayHist) {
        tendencia = 'NUEVO';                      // sin histórico previo: primer ajuste
      } else {
        const aH = Math.abs(histU), aN = Math.abs(acumU);
        mejoraPct = aH > 0 ? parseFloat(((aH - aN) / aH * 100).toFixed(1)) : (aN > 0 ? -100 : 0);
        if (aN < aH - 0.001) { tendencia = 'MEJORA'; nMejora++; }
        else if (aN > aH + 0.001) { tendencia = 'EMPEORA'; nEmpeora++; }
        else { tendencia = 'SE MANTIENE'; nEstable++; }
      }

      // Evolución textual: "C1: -5 → C2: -2 → C3: 0"
      const evolucion = closed.length
        ? closed.map(function(s, i) { return 'C' + (i + 1) + ': ' + round2(s.dif); }).join('  →  ')
        : 'Pendiente de conteo';

      // Acumular TODOS los productos (incl. pendientes = provisional) para que
      // los totales de pantalla/PDF/CSV/Excel sean consistentes y = base ERP.
      totProductos++;
      if (exacto) totExactos++;
      totUndAjuste += difFinal;
      totImpacto   += impacto;
      totTeorico   += teoricoF;
      totFisico    += fisicoF;
      const ck = h.linea + '||' + h.clase + '||' + h.subclase;
      if (!calMap[ck]) calMap[ck] = { linea: h.linea, clase: h.clase, subclase: h.subclase, contados: 0, exactos: 0, difUnd: 0, difRD: 0, teo: 0, fis: 0 };
      calMap[ck].contados++;
      if (exacto) calMap[ck].exactos++;
      calMap[ck].difUnd += difFinal;
      calMap[ck].difRD  += impacto;
      calMap[ck].teo    += teoricoF;
      calMap[ck].fis    += fisicoF;

      filas.push({
        '01_CODIGO':    cod,
        '02_DESC':      p.desc,
        '10_CONTEOS':   nConteos,
        '15_ESTADO':    estadoFinal,
        '20_EVOLUCION': evolucion,
        '21_DIF_C1':    difStages.length >= 1 ? round2(difStages[0]) : '',
        '22_DIF_C2':    difStages.length >= 2 ? round2(difStages[1]) : '',
        '23_DIF_C3':    difStages.length >= 3 ? round2(difStages[difStages.length - 1]) : '',
        '30_TEORICO':   round2(teoricoF),
        '31_FISICO':    round2(fisicoF),
        '40_DIF_UND':   round2(difFinal),
        '41_IMPACTO_RD':impacto,
        '50_COSTO':     round2(costoF),
        '55_AJ_ERP_UND':round2(erpProd.und),
        '56_AJ_ERP_RD': round2(erpProd.rd),
        '57_ACUM_HIST': round2(histU),
        '58_ACUM_NUEVO':acumU,
        '59_MEJORA_PCT':mejoraPct,
        '60_TENDENCIA': tendencia,
        '97_LINEA':     h.linea,
        '98_CLASE':     h.clase,
        '99_SUBCLASE':  h.subclase
      });
    });

    // ─── No contados con existencia ─────────────────────────────────────────
    // modoGeneral (Inventario General): artículos del ALMACÉN con existencia AL
    //   CORTE ≠ 0 que NO se contaron → el ERP los pone en 0. Se SUMAN al total
    //   (físico 0, teórico = existencia al corte, impacto = −existencia×costo),
    //   reproduciendo el ajuste que se postea al ERP.
    // snapshot (conteo cíclico): se reportan como ALERTA informativa (clases
    //   contadas, existencia actual), SIN afectar el Impacto de lo contado.
    const noContadosArr = [];
    let noContImpacto = 0, noContTeorico = 0;
    if (incluirNoContados) {
      const noCont = modoGeneral
        ? _seguimientoNoContadosGeneral_(codigos, Object.keys(almSet), fechaCorteGeneral, config)
        : _seguimientoNoContados_(codigos, Object.keys(almSet), config);
      noCont.forEach(function(nc) {
        const linea = nc.linea, clase = nc.clase, subclase = nc.subclase;
        if (lineaF && normTxt(linea) !== lineaF) return;
        if (claseF && normTxt(clase) !== claseF) return;
        const teo = round2(nc.exist);             // existencia (al corte en general, actual en snapshot)
        const dif = round2(0 - teo);              // físico 0 − existencia
        const imp = round2(dif * nc.costo);
        nNoContados++;
        noContImpacto += imp;
        noContTeorico += teo;
        if (modoGeneral) {
          // Fila real que SUMA al total (reproduce el "poner en 0" del ERP).
          totProductos++;
          totUndAjuste += dif;
          totImpacto   += imp;
          totTeorico   += teo;                    // físico 0 → totFisico sin cambio
          const ck = linea + '||' + clase + '||' + subclase;
          if (!calMap[ck]) calMap[ck] = { linea: linea, clase: clase, subclase: subclase, contados: 0, exactos: 0, difUnd: 0, difRD: 0, teo: 0, fis: 0 };
          calMap[ck].contados++;                  // cuenta como producto (NO exacto)
          calMap[ck].difUnd += dif;
          calMap[ck].difRD  += imp;
          calMap[ck].teo    += teo;
          filas.push({
            '01_CODIGO': nc.cod, '02_DESC': nc.desc, '10_CONTEOS': 0,
            '15_ESTADO': 'No contado (existe SIC)', '20_EVOLUCION': 'No contado',
            '21_DIF_C1': '', '22_DIF_C2': '', '23_DIF_C3': '',
            '30_TEORICO': teo, '31_FISICO': 0, '40_DIF_UND': dif, '41_IMPACTO_RD': imp,
            '50_COSTO': round2(nc.costo), '55_AJ_ERP_UND': 0, '56_AJ_ERP_RD': 0,
            '57_ACUM_HIST': 0, '58_ACUM_NUEVO': dif, '59_MEJORA_PCT': '', '60_TENDENCIA': 'NO CONTADO',
            '97_LINEA': linea, '98_CLASE': clase, '99_SUBCLASE': subclase
          });
        } else {
          noContadosArr.push({
            '01_CODIGO': nc.cod, '02_DESC': nc.desc,
            '30_TEORICO': teo, '40_DIF_UND': dif, '41_IMPACTO_RD': imp, '50_COSTO': round2(nc.costo),
            '97_LINEA': linea, '98_CLASE': clase, '99_SUBCLASE': subclase
          });
        }
      });
    }

    // Ordenar grupos por impacto agregado (los de mayor impacto arriba)
    const impLinea = {}, impClase = {};
    filas.forEach(function(f) {
      impLinea[f['97_LINEA']] = (impLinea[f['97_LINEA']] || 0) + Math.abs(f['41_IMPACTO_RD']);
      const ck = f['97_LINEA'] + '||' + f['98_CLASE'];
      impClase[ck] = (impClase[ck] || 0) + Math.abs(f['41_IMPACTO_RD']);
    });
    filas.sort(function(a, b) {
      const dl = (impLinea[b['97_LINEA']] || 0) - (impLinea[a['97_LINEA']] || 0); if (dl) return dl;
      const la = a['97_LINEA'].localeCompare(b['97_LINEA']); if (la) return la;
      const dc = (impClase[b['97_LINEA'] + '||' + b['98_CLASE']] || 0) - (impClase[a['97_LINEA'] + '||' + a['98_CLASE']] || 0); if (dc) return dc;
      const ca = a['98_CLASE'].localeCompare(b['98_CLASE']); if (ca) return ca;
      const sa = a['99_SUBCLASE'].localeCompare(b['99_SUBCLASE']); if (sa) return sa;
      return Math.abs(b['41_IMPACTO_RD']) - Math.abs(a['41_IMPACTO_RD']);
    });

    const calidad = Object.keys(calMap).map(function(k) {
      const c = calMap[k];
      return {
        '01_LINEA': c.linea, '02_CLASE': c.clase, '03_SUBCLASE': c.subclase,
        '04_CONTADOS': c.contados, '05_EXACTOS': c.exactos,
        '06_EXACTITUD': c.contados > 0 ? parseFloat((c.exactos / c.contados * 100).toFixed(1)) : 0,
        '07_DIF_UND': round2(c.difUnd), '08_DIF_RD': round2(c.difRD),
        '09_TEORICO': round2(c.teo), '10_FISICO': round2(c.fis)
      };
    }).sort(function(a, b) { return Math.abs(b['08_DIF_RD']) - Math.abs(a['08_DIF_RD']); });

    const exactitudGlobal = totProductos > 0 ? parseFloat((totExactos / totProductos * 100).toFixed(1)) : 0;

    // KPIs de no-contados según el modo:
    //  - General: ya SUMADOS al total → se muestran como desglose informativo.
    //  - Snapshot: RIESGO separado (no están en el total).
    const kpisNoCont = modoGeneral
      ? { 'No Contados (en 0)': nNoContados, 'Impacto No Contados RD$': round2(noContImpacto) }
      : { 'No Contados (existe SIC)': nNoContados, 'Riesgo Faltantes RD$': round2(noContImpacto) };

    return {
      kpis: Object.assign({
        'Conteos (etapas)': totalEtapas,
        'Productos Contados': totProductos
      }, kpisNoCont, {
        'Pendientes de Conteo': nPend,
        'Exactitud %': exactitudGlobal + '%',
        'Bultos Teórico': round2(totTeorico),
        'Bultos Físico': round2(totFisico),
        'Unidades a Ajustar': round2(totUndAjuste),
        'Impacto RD$': round2(totImpacto),
        'Ajuste ERP RD$': round2(erp.impactoNeto),
        'Mejoran': nMejora,
        'Empeoran': nEmpeora,
        'Se Mantienen': nEstable
      }),
      data: filas,
      calidad: calidad,
      // En modoGeneral los no-contados YA están sumados a data/totales → alerta en 0
      // (evita doble-conteo si un consumidor sumara alertaNoContados.impacto). En
      // snapshot es la alerta informativa real (no está en el total).
      alertaNoContados: modoGeneral
        ? { count: 0, impacto: 0, teorico: 0, items: [] }
        : { count: nNoContados, impacto: round2(noContImpacto), teorico: round2(noContTeorico), items: noContadosArr },
      ajustesERP: { data: erp.data, resumen: erp.resumen, rango: ajusteIniStr + ' → ' + ajusteFinStr }
    };
  } catch (e) {
    throw new Error("Error Seguimiento Conteos: " + e.message);
  }
}

/**
 * Helper: artículos con existencia SIC en las CLASES contadas que NO se contaron.
 * (Para "Inventario General": el ERP los pone en 0.) Devuelve
 * [{ cod, desc, exist, costo, linea, clase, subclase }] por (artículo × almacén).
 */
function _seguimientoNoContados_(codigosContados, almacenes, config) {
  const out = [];
  if (!codigosContados || !codigosContados.length || !almacenes || !almacenes.length) return out;
  const contadosSet = {}; codigosContados.forEach(function(c) { contadosSet[c] = true; });
  const almDpe = almacenes.filter(function(a) { return String(a) !== '102' && !isNaN(parseInt(a)); }).map(function(a) { return parseInt(a); });
  const use102 = almacenes.indexOf('102') >= 0 || almacenes.indexOf(102) >= 0;
  const run = function(sql) { try { return ejecutarConsultaSQL_(sql); } catch (e) { return []; } };
  const inList = codigosContados.map(function(c) { return "'" + String(c).replace(/'/g, "''") + "'"; });

  // ClaseIDs de los artículos contados (alcance del conteo), por empresa
  const claseIdsDe = function(db) {
    const set = {};
    for (let i = 0; i < inList.length; i += 400) {
      run("SELECT DISTINCT ClaseID FROM " + db + ".dbo.TinvArticulos WITH (NOLOCK) WHERE ArticuloID IN (" + inList.slice(i, i + 400).join(',') + ") AND ClaseID IS NOT NULL")
        .forEach(function(r) { const id = parseInt(r['ClaseID']); if (!isNaN(id)) set[id] = true; });
    }
    return Object.keys(set);
  };

  const fetchNoCont = function(db, almList, claseIds) {
    if (!claseIds.length || !almList.length) return;
    run("SELECT aa.ArticuloID, aa.Exist, a.CostoUltimo, a.Nombre, " +
        "ISNULL(lin.Nombre,'SIN CLASIFICAR') AS Linea, ISNULL(cls.Nombre,'SIN CLASIFICAR') AS Clase, ISNULL(csub.Nombre,'SIN SUBCLASE') AS SubClase " +
        "FROM " + db + ".dbo.TinvArticulosAlmacenes aa WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON aa.ArticuloID = a.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
        "LEFT JOIN " + db + ".dbo.TinvClasesSub csub WITH (NOLOCK) ON a.ClaseID = csub.ClaseID AND a.ClaseSubID = csub.ClaseSubID " +
        "WHERE aa.AlmacenID IN (" + almList.join(',') + ") AND a.ClaseID IN (" + claseIds.join(',') + ") AND aa.Exist <> 0")
      .forEach(function(r) {
        const cod = cleanID_(r['ArticuloID']);
        if (contadosSet[cod]) return;                 // ya contado → no es faltante
        out.push({ cod: cod, desc: String(r['Nombre'] || ''), exist: parseFloat(r['Exist']) || 0,
          costo: parseFloat(r['CostoUltimo']) || 0, linea: r['Linea'], clase: r['Clase'], subclase: r['SubClase'] });
      });
  };

  if (almDpe.length) fetchNoCont(config.dbDpe, almDpe, claseIdsDe(config.dbDpe));
  if (use102)        fetchNoCont(config.dbSic, [102], claseIdsDe(config.dbSic));
  return out;
}

/**
 * Helper (modo Inventario General): artículos del ALMACÉN con EXISTENCIA AL CORTE
 * distinta de 0 que NO se contaron. El ERP, al subir una toma física general, los
 * pone en 0 → ajuste = (0 − existencia_al_corte) × CostoUltimo.
 *
 * Existencia al corte = Exist ACTUAL − movimientos netos POSTERIORES al corte
 * (Entrada +, Salida −). Esto RECUPERA la existencia al final del día 'desde'
 * aunque el ajuste YA se haya posteado (el posteo baja el Exist actual a 0; su
 * propia Salida de "dif. toma física" se resta y devuelve el valor original).
 * Por eso NO se filtra por Exist<>0 en vivo: también se traen artículos con
 * movimiento posterior al corte (así los ya-ajustados no se pierden).
 *
 * Alcance = todo el almacén (toma GENERAL), no solo las clases contadas.
 * Devuelve [{ cod, desc, exist(=saldo al corte), costo, linea, clase, subclase }].
 * NOTA: no excluye documentos anulados en la ventana posterior (aproximación);
 * validar numéricamente contra el Kardex. Fallback seguro: si la query falla,
 * devuelve [] y el reporte no suma faltantes (no rompe).
 */
function _seguimientoNoContadosGeneral_(codigosContados, almacenes, fechaCorte, config) {
  const out = [];
  if (!almacenes || !almacenes.length) return out;
  // Guard de formato de fecha (anti-inyección): fechaCorte se interpola en SQL.
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(fechaCorte))) return out;
  const contadosSet = {}; (codigosContados || []).forEach(function(c) { contadosSet[c] = true; });
  const almDpe = almacenes.filter(function(a) { return String(a) !== '102' && !isNaN(parseInt(a)); }).map(function(a) { return parseInt(a); });
  const use102 = almacenes.indexOf('102') >= 0 || almacenes.indexOf(102) >= 0;
  const run = function(sql) { try { return ejecutarConsultaSQL_(sql); } catch (e) { return []; } };
  const corte = "CONVERT(DATETIME, '" + fechaCorte + " 23:59:59', 120)";

  const fetchDb = function(db, almList) {
    if (!almList.length) return;
    const inAlm = almList.join(',');
    // Movimientos posteriores al corte PRE-AGREGADOS una sola vez (tabla derivada +
    // LEFT JOIN), en vez de subconsulta correlacionada por fila → una pasada, sin
    // riesgo de timeout en Consolidado. CASE de 3 ramas explícito: una Acción nueva
    // (ni Entrada ni Salida) suma 0, no invierte el signo silenciosamente.
    const sql =
      "SELECT aa.ArticuloID, aa.Exist, a.CostoUltimo, a.Nombre, " +
      "ISNULL(lin.Nombre,'SIN CLASIFICAR') AS Linea, ISNULL(cls.Nombre,'SIN CLASIFICAR') AS Clase, ISNULL(csub.Nombre,'SIN SUBCLASE') AS SubClase, " +
      "ISNULL(m.neto, 0) AS neto " +
      "FROM " + db + ".dbo.TinvArticulosAlmacenes aa WITH (NOLOCK) " +
      "JOIN " + db + ".dbo.TinvArticulos a WITH (NOLOCK) ON aa.ArticuloID = a.ArticuloID " +
      "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
      "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
      "LEFT JOIN " + db + ".dbo.TinvClasesSub csub WITH (NOLOCK) ON a.ClaseID = csub.ClaseID AND a.ClaseSubID = csub.ClaseSubID " +
      "LEFT JOIN (SELECT d.ArticuloID, d.AlmacenID, " +
      "                  SUM(CASE WHEN cm.Accion='Entrada' THEN d.Cantidad WHEN cm.Accion='Salida' THEN -d.Cantidad ELSE 0 END) AS neto " +
      "           FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
      "           JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
      "           WHERE d.AlmacenID IN (" + inAlm + ") AND d.MODIFICADO > " + corte + " " +
      "           GROUP BY d.ArticuloID, d.AlmacenID) m ON m.ArticuloID = aa.ArticuloID AND m.AlmacenID = aa.AlmacenID " +
      "WHERE aa.AlmacenID IN (" + inAlm + ") AND (aa.Exist <> 0 OR m.ArticuloID IS NOT NULL)";
    run(sql).forEach(function(r) {
      const cod = cleanID_(r['ArticuloID']);
      if (contadosSet[cod]) return;                              // ya contado → no es faltante
      const saldo = (parseFloat(r['Exist']) || 0) - (parseFloat(r['neto']) || 0);
      if (Math.abs(saldo) < 0.001) return;                       // existencia al corte ≈ 0 → sin ajuste
      out.push({ cod: cod, desc: String(r['Nombre'] || ''), exist: parseFloat(saldo.toFixed(4)),
        costo: parseFloat(r['CostoUltimo']) || 0, linea: r['Linea'], clase: r['Clase'], subclase: r['SubClase'] });
    });
  };
  if (almDpe.length) fetchDb(config.dbDpe, almDpe);
  if (use102)        fetchDb(config.dbSic, [102]);
  return out;
}

/**
 * Helper: EXISTENCIA AL CORTE (modo Inventario General) por (ArticuloID, AlmacenID).
 * existencia_al_corte = existencia ACTUAL − movimientos netos POSTERIORES a fechaCorte
 * (Entrada +, Salida −). Reproduce la existencia al final del día 'desde'.
 * Devuelve { 'cod|alm': saldo }. Requiere existNow (mapa de existencia actual).
 * NOTA: no excluye documentos anulados en la ventana posterior (aproximación);
 * validar numéricamente contra el Kardex antes de usar en producción.
 */
function _seguimientoSaldoBatch_(codigos, almacenes, fechaCorte, existNow, config) {
  const saldo = {};
  if (!codigos || codigos.length === 0) return saldo;
  // Guard de formato de fecha (anti-inyección): fechaCorte se interpola en SQL.
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(fechaCorte))) return saldo;
  almacenes = almacenes || [];
  const almDpe = almacenes.filter(function(a) { return String(a) !== '102' && !isNaN(parseInt(a)); }).map(function(a) { return parseInt(a); });
  const use102 = almacenes.indexOf('102') >= 0 || almacenes.indexOf(102) >= 0;
  const CHUNK = 400;
  const run = function(sql) { try { return ejecutarConsultaSQL_(sql); } catch (e) { return []; } };
  const neto = {};
  const cond = " AND d.MODIFICADO > CONVERT(DATETIME, '" + fechaCorte + " 23:59:59', 120) ";
  for (let i = 0; i < codigos.length; i += CHUNK) {
    const lote = codigos.slice(i, i + CHUNK).map(function(c) { return "'" + String(c).replace(/'/g, "''") + "'"; }).join(',');
    if (almDpe.length) {
      run("SELECT d.ArticuloID, d.AlmacenID, SUM(CASE WHEN cm.Accion='Entrada' THEN d.Cantidad WHEN cm.Accion='Salida' THEN -d.Cantidad ELSE 0 END) AS neto " +
          "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
          "JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
          "WHERE d.ArticuloID IN (" + lote + ") AND d.AlmacenID IN (" + almDpe.join(',') + ")" + cond +
          "GROUP BY d.ArticuloID, d.AlmacenID")
        .forEach(function(r) { neto[cleanID_(r['ArticuloID']) + '|' + String(r['AlmacenID']).trim()] = parseFloat(r['neto']) || 0; });
    }
    if (use102) {
      run("SELECT d.ArticuloID, d.AlmacenID, SUM(CASE WHEN cm.Accion='Entrada' THEN d.Cantidad WHEN cm.Accion='Salida' THEN -d.Cantidad ELSE 0 END) AS neto " +
          "FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
          "JOIN " + config.dbSic + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
          "WHERE d.ArticuloID IN (" + lote + ") AND d.AlmacenID = 102" + cond +
          "GROUP BY d.ArticuloID, d.AlmacenID")
        .forEach(function(r) { neto[cleanID_(r['ArticuloID']) + '|' + String(r['AlmacenID']).trim()] = parseFloat(r['neto']) || 0; });
    }
  }
  Object.keys(existNow || {}).forEach(function(k) {
    saldo[k] = parseFloat(((existNow[k] || 0) - (neto[k] || 0)).toFixed(4));
  });
  return saldo;
}

/**
 * Helper: existencia EN VIVO (TinvArticulosAlmacenes.Exist) por (ArticuloID, AlmacenID)
 * y CostoUltimo (TinvArticulos) — la MISMA base que usa el ERP para aplicar el conteo.
 * Devuelve { exist:{'cod|alm':num}, costoDpe:{cod:num}, costoSic:{cod:num} }.
 */
function _seguimientoExistenciaBatch_(codigos, almacenes, config) {
  const exist = {}, costoDpe = {}, costoSic = {};
  if (!codigos || codigos.length === 0) return { exist: exist, costoDpe: costoDpe, costoSic: costoSic };
  almacenes = almacenes || [];
  const almDpe = almacenes.filter(function(a) { return String(a) !== '102' && !isNaN(parseInt(a)); }).map(function(a) { return parseInt(a); });
  const use102 = almacenes.indexOf('102') >= 0 || almacenes.indexOf(102) >= 0;
  const CHUNK = 400;
  const run = function(sql) { try { return ejecutarConsultaSQL_(sql); } catch (e) { return []; } };

  for (let i = 0; i < codigos.length; i += CHUNK) {
    const lote = codigos.slice(i, i + CHUNK).map(function(c) { return "'" + String(c).replace(/'/g, "''") + "'"; }).join(',');

    if (almDpe.length) {
      run("SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
          "WHERE ArticuloID IN (" + lote + ") AND AlmacenID IN (" + almDpe.join(',') + ")")
        .forEach(function(r) { exist[cleanID_(r['ArticuloID']) + '|' + String(r['AlmacenID']).trim()] = parseFloat(r['Exist']) || 0; });
    }
    if (use102) {
      run("SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
          "WHERE ArticuloID IN (" + lote + ") AND AlmacenID = 102")
        .forEach(function(r) { exist[cleanID_(r['ArticuloID']) + '|' + String(r['AlmacenID']).trim()] = parseFloat(r['Exist']) || 0; });
    }
    run("SELECT ArticuloID, CostoUltimo FROM " + config.dbDpe + ".dbo.TinvArticulos WITH (NOLOCK) WHERE ArticuloID IN (" + lote + ")")
      .forEach(function(r) { costoDpe[cleanID_(r['ArticuloID'])] = parseFloat(r['CostoUltimo']) || 0; });
    if (use102) {
      run("SELECT ArticuloID, CostoUltimo FROM " + config.dbSic + ".dbo.TinvArticulos WITH (NOLOCK) WHERE ArticuloID IN (" + lote + ")")
        .forEach(function(r) { costoSic[cleanID_(r['ArticuloID'])] = parseFloat(r['CostoUltimo']) || 0; });
    }
  }
  return { exist: exist, costoDpe: costoDpe, costoSic: costoSic };
}

/**
 * Helper: resuelve jerarquía Línea/Clase/SubClase por ArticuloID (lotes de 400).
 * SubClase usa la clave compuesta (ClaseID AND ClaseSubID).
 */
function _seguimientoJerarquiaBatch_(codigos, config) {
  const mapa = {};
  if (!codigos || codigos.length === 0) return mapa;
  const CHUNK = 400;
  for (let i = 0; i < codigos.length; i += CHUNK) {
    const lote = codigos.slice(i, i + CHUNK)
      .map(function(c) { return "'" + String(c).replace(/'/g, "''") + "'"; })
      .join(',');
    const q =
      "SELECT a.ArticuloID, " +
        "ISNULL(lin.Nombre, 'SIN CLASIFICAR') AS Linea, " +
        "ISNULL(cls.Nombre, 'SIN CLASIFICAR') AS Clase, " +
        "ISNULL(csub.Nombre, 'SIN SUBCLASE') AS SubClase " +
      "FROM " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClasesSub csub WITH (NOLOCK) ON a.ClaseID = csub.ClaseID AND a.ClaseSubID = csub.ClaseSubID " +
      "WHERE a.ArticuloID IN (" + lote + ")";
    try {
      const rows = ejecutarConsultaSQL_(q);
      rows.forEach(function(row) {
        mapa[cleanID_(row['ArticuloID'])] = {
          linea:    row['Linea']    || 'SIN CLASIFICAR',
          clase:    row['Clase']    || 'SIN CLASIFICAR',
          subclase: row['SubClase'] || 'SIN SUBCLASE'
        };
      });
    } catch (e) { /* lote fallido → productos quedan SIN CLASIFICAR */ }
  }
  return mapa;
}

/**
 * Helper: ajustes reales del SIC ERP en un rango, con SubClase.
 * Reutiliza SQL_AJUSTES_MANUALES. Devuelve detalle, resumen por jerarquía,
 * agregado por producto y el impacto neto RD$.
 */
function _seguimientoAjustesERP_(fIni, fFin, sucF, config) {
  const almFilter = sucF ? " AND d.AlmacenID = " + parseInt(sucF) : '';
  const q =
    "SELECT TOP 5000 " +
      "CONVERT(varchar(10), d.MODIFICADO, 120) as Fecha, " +
      "d.AlmacenID as Sucursal, cm.Nombre as Motivo, cm.Accion as Accion, " +
      "ISNULL(lin.Nombre, 'SIN CLASIFICAR') AS Linea, " +
      "ISNULL(cls.Nombre, 'SIN CLASIFICAR') AS Clase, " +
      "ISNULL(csub.Nombre, 'SIN SUBCLASE') AS SubClase, " +
      "ISNULL(art_m.Nombre, a.Nombre) as Producto, d.ArticuloID as Codigo, d.Cantidad, " +
      "ISNULL(art_m.CostoUltimo, a.CostoUltimo) * ISNULL(dep.Factor, 1) AS CostoUnit " +
    "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
    "JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
    "JOIN " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) ON d.ArticuloID = a.ArticuloID " +
    "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON a.ClaseID = cls.ClaseID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvClasesSub csub WITH (NOLOCK) ON a.ClaseID = csub.ClaseID AND a.ClaseSubID = csub.ClaseSubID " +
    "WHERE d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
      "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
      "AND d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") " + almFilter + " " +
    "ORDER BY d.MODIFICADO DESC";

  const data = [];
  const porProducto = {};
  const resMap = {};
  let impactoNeto = 0;

  let rows = [];
  try { rows = ejecutarConsultaSQL_(q); } catch (e) { rows = []; }

  rows.forEach(function(row) {
    const cant   = parseFloat(row['Cantidad'])  || 0;
    const costo  = parseFloat(row['CostoUnit']) || 0;
    const accion = String(row['Accion'] || '').toLowerCase();
    const signo  = accion === 'entrada' ? 1 : -1;
    const undSig = signo * Math.abs(cant);
    const impacto = parseFloat((undSig * costo).toFixed(2));
    impactoNeto += impacto;
    const cod = cleanID_(row['Codigo']);

    if (!porProducto[cod]) porProducto[cod] = { movs: 0, und: 0, rd: 0 };
    porProducto[cod].movs++;
    porProducto[cod].und += undSig;
    porProducto[cod].rd  += impacto;

    const linea = row['Linea'] || 'SIN CLASIFICAR';
    const clase = row['Clase'] || 'SIN CLASIFICAR';
    const subc  = row['SubClase'] || 'SIN SUBCLASE';
    const rk = linea + '||' + clase + '||' + subc;
    if (!resMap[rk]) resMap[rk] = { linea: linea, clase: clase, subclase: subc, movs: 0, und: 0, rd: 0 };
    resMap[rk].movs++;
    resMap[rk].und += undSig;
    resMap[rk].rd  += impacto;

    data.push({
      '01_LINEA': linea, '02_CLASE': clase, '03_SUBCLASE': subc,
      '04_FECHA': row['Fecha'] || '', '05_SUC': parseInt(row['Sucursal']) || 0,
      '06_CODIGO': row['Codigo'] || '', '07_PROD': row['Producto'] || '',
      '08_MOTIVO': row['Motivo'] || '', '09_CANT': undSig,
      '10_IMPACTO': impacto
    });
  });

  const resumen = Object.keys(resMap).map(function(k) {
    const r = resMap[k];
    return {
      '01_LINEA': r.linea, '02_CLASE': r.clase, '03_SUBCLASE': r.subclase,
      '04_MOVS': r.movs, '05_UND': parseFloat(r.und.toFixed(2)), '06_RD': parseFloat(r.rd.toFixed(2))
    };
  }).sort(function(a, b) { return Math.abs(b['06_RD']) - Math.abs(a['06_RD']); });

  return { data: data, resumen: resumen, porProducto: porProducto, impactoNeto: impactoNeto };
}

/**
 * 13C. EXPORTAR EXCEL — Archivo para SUBIR AL ERP (plantilla oficial)
 * Formato EXACTO de "Plantilla Sistema - INVENTARIO A SUBIR":
 *   ArticuloID | Cantidad | Costo | Referencia | Ubicacion
 * Cantidad = FÍSICO CONTADO (existencia real). El ERP calcula el ajuste solo.
 * Incluye TODOS los productos contados (también los exactos). Código como texto
 * (conserva ceros a la izquierda). Devuelve el xlsx en base64. Hoja "INVENTARIO".
 */
function exportarExcelSeguimientoInventario_(data) {
  try {
    if (!data || !data.length) return { success: false, msg: "No hay datos para exportar." };

    const fechaHoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd");
    const nombre = "WMS_INVENTARIO_A_SUBIR_" + fechaHoy;
    const ssTmp = SpreadsheetApp.create(nombre);
    const sh = ssTmp.getSheets()[0];
    sh.setName('INVENTARIO');

    // Encabezados EXACTOS de la plantilla del ERP
    const filas = [["ArticuloID", "Cantidad", "Costo", "Referencia", "Ubicacion"]];
    data.forEach(function(r) {
      filas.push([
        String(r['01_CODIGO'] != null ? r['01_CODIGO'] : ''),
        safeFloat_(r['31_FISICO']),   // Cantidad = físico contado (existencia real)
        '', '', ''                    // Costo / Referencia / Ubicacion vacíos (los llena el ERP)
      ]);
    });

    const rango = sh.getRange(1, 1, filas.length, 5);
    // Columna ArticuloID como TEXTO para conservar ceros a la izquierda
    sh.getRange(1, 1, filas.length, 1).setNumberFormat('@');
    rango.setValues(filas);
    sh.getRange(1, 1, 1, 5).setFontWeight('bold');
    SpreadsheetApp.flush();

    // Exportar como XLSX vía endpoint de exportación
    const url = "https://docs.google.com/spreadsheets/d/" + ssTmp.getId() + "/export?format=xlsx";
    const resp = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } });
    const blob = resp.getBlob();
    const base64 = Utilities.base64Encode(blob.getBytes());

    // Limpiar archivo temporal
    try { DriveApp.getFileById(ssTmp.getId()).setTrashed(true); } catch (e) {}

    return {
      success: true,
      fileName: nombre + ".xlsx",
      mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      base64: base64,
      registros: data.length
    };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * 13D. EXPORTAR EXCEL — Detalle del reporte de Seguimiento (profesional)
 * xlsx real con las columnas EN EL MISMO ORDEN que la pantalla/PDF (no el CSV
 * desordenado). Encabezado con estilo, código como texto, números formateados.
 */
function exportarExcelSeguimientoDetalle_(data) {
  try {
    if (!data || !data.length) return { success: false, msg: "No hay datos para exportar." };

    // Columnas en el orden del reporte (pantalla/PDF) + formato por columna
    const COLS = [
      { k: '01_CODIGO',     l: 'Código',       t: 'text' },
      { k: '02_DESC',       l: 'Producto',     t: 'text' },
      { k: '97_LINEA',      l: 'Línea',        t: 'text' },
      { k: '98_CLASE',      l: 'Clase',        t: 'text' },
      { k: '99_SUBCLASE',   l: 'SubClase',     t: 'text' },
      { k: '10_CONTEOS',    l: 'Conteos',      t: 'int'  },
      { k: '15_ESTADO',     l: 'Estado',       t: 'text' },
      { k: '20_EVOLUCION',  l: 'Evolución',    t: 'text' },
      { k: '21_DIF_C1',     l: 'Dif C1',       t: 'num'  },
      { k: '22_DIF_C2',     l: 'Dif C2',       t: 'num'  },
      { k: '23_DIF_C3',     l: 'Dif Final',    t: 'num'  },
      { k: '30_TEORICO',    l: 'Teórico',      t: 'num'  },
      { k: '31_FISICO',     l: 'Físico',       t: 'num'  },
      { k: '40_DIF_UND',    l: 'Ajuste Und',   t: 'num'  },
      { k: '41_IMPACTO_RD', l: 'Impacto RD$',  t: 'money'},
      { k: '55_AJ_ERP_UND', l: 'Aj.ERP Und',   t: 'num'  },
      { k: '56_AJ_ERP_RD',  l: 'Aj.ERP RD$',   t: 'money'},
      { k: '57_ACUM_HIST',  l: 'Acum. Hist.',  t: 'num'  },
      { k: '58_ACUM_NUEVO', l: 'Acum. Nuevo',  t: 'num'  },
      { k: '59_MEJORA_PCT', l: 'Mejora %',     t: 'num'  },
      { k: '60_TENDENCIA',  l: 'Tendencia',    t: 'text' }
    ];

    const fechaHoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd");
    const nombre = "WMS_Seguimiento_Detalle_" + fechaHoy;
    const ssTmp = SpreadsheetApp.create(nombre);
    const sh = ssTmp.getSheets()[0];
    sh.setName('Seguimiento');

    const nCol = COLS.length;
    const filas = [ COLS.map(function(c) { return c.l; }) ];
    data.forEach(function(r) {
      filas.push(COLS.map(function(c) {
        const v = r[c.k];
        if (c.t === 'text') return String(v == null ? '' : v);
        if (v === '' || v == null) return '';
        return safeFloat_(v);
      }));
    });

    const rango = sh.getRange(1, 1, filas.length, nCol);
    sh.getRange(1, 1, filas.length, 1).setNumberFormat('@'); // Código como texto
    // Formatos numéricos por columna
    for (let ci = 0; ci < nCol; ci++) {
      const t = COLS[ci].t;
      if (filas.length > 1 && (t === 'num' || t === 'int' || t === 'money')) {
        const fmt = t === 'int' ? '0' : (t === 'money' ? '#,##0.00' : '#,##0.00');
        sh.getRange(2, ci + 1, filas.length - 1, 1).setNumberFormat(fmt);
      }
    }
    rango.setValues(filas);

    // Encabezado profesional (slate) + congelar + ancho
    const head = sh.getRange(1, 1, 1, nCol);
    head.setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold').setHorizontalAlignment('center');
    sh.setFrozenRows(1);
    sh.autoResizeColumns(1, nCol);
    SpreadsheetApp.flush();

    const url = "https://docs.google.com/spreadsheets/d/" + ssTmp.getId() + "/export?format=xlsx";
    const resp = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } });
    const base64 = Utilities.base64Encode(resp.getBlob().getBytes());
    try { DriveApp.getFileById(ssTmp.getId()).setTrashed(true); } catch (e) {}

    return {
      success: true,
      fileName: nombre + ".xlsx",
      mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      base64: base64,
      registros: data.length
    };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * Exportador xlsx GENÉRICO (todas las descargas del Monitor). Reusa el patrón de
 * exportarExcelSeguimientoDetalle_: SpreadsheetApp -> export?format=xlsx -> base64.
 * payload = { fileName, sheetName, columns:[{k,l,t}], data:[{...}] }.
 *   t: 'text' | 'int' | 'num' | 'money'. Si no viene t: 1ª columna = text (conserva
 *   ceros del código); el resto se intenta como número y cae a texto si no es numérico.
 */
function exportarTablaExcel_(payload) {
  try {
    payload = payload || {};
    const cols = payload.columns || [];
    const data = payload.data || [];
    if (!cols.length || !data.length) return { success: false, msg: "No hay datos para exportar." };

    // Tipo por columna (DATA-DRIVEN, corrige texto→0 y fechas/códigos rotos):
    //  text  → 1ª col, clave de código/id/doc, o CUALQUIER valor no-numérico (letras, guiones, fechas)
    //  int/num → solo si TODOS los valores son números puros
    const isNumStr = function(v) { return /^-?\d+(\.\d+)?$/.test(String(v).trim()); };
    const meta = cols.map(function(c, idx) {
      if (c.t) return c.t;                                   // tipo explícito manda
      const k = String(c.k || '').toUpperCase();
      if (idx === 0 || /COD|_ID|DOC|REFERENCIA|SERIE|NCF|PLACA/.test(k)) return 'text';
      let sawNum = false, allInt = true, isTxt = false;
      for (let i = 0; i < data.length; i++) {
        const v = data[i][c.k];
        if (v === '' || v == null) continue;
        if (typeof v === 'number') { sawNum = true; if (!Number.isInteger(v)) allInt = false; continue; }
        if (isNumStr(v)) { sawNum = true; if (String(v).indexOf('.') >= 0) allInt = false; continue; }
        isTxt = true; break;                                  // valor con letras/guiones → texto
      }
      return (isTxt || !sawNum) ? 'text' : (allInt ? 'int' : 'num');
    });

    const nombre = String(payload.fileName || ('WMS_Export_' + Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd")))
      .replace(/[\\/:*?"<>|]/g, '_');
    const ssTmp = SpreadsheetApp.create(nombre);
    const sh = ssTmp.getSheets()[0];
    sh.setName(String(payload.sheetName || 'Datos').replace(/[\\/?*\[\]:]/g, '_').substring(0, 90) || 'Datos');

    const nCol = cols.length;
    const filas = [ cols.map(function(c) { return c.l || c.k; }) ];
    data.forEach(function(r) {
      filas.push(cols.map(function(c, idx) {
        const v = r[c.k];
        if (meta[idx] === 'text') return String(v == null ? '' : v);
        if (v === '' || v == null) return '';
        return safeFloat_(v);
      }));
    });

    // Formatos: texto ('@', conserva ceros/fechas) en columna completa; numéricos en filas de datos
    for (let ci = 0; ci < nCol; ci++) {
      if (meta[ci] === 'text') sh.getRange(1, ci + 1, filas.length, 1).setNumberFormat('@');
      else if (filas.length > 1) sh.getRange(2, ci + 1, filas.length - 1, 1).setNumberFormat(meta[ci] === 'int' ? '#,##0' : '#,##0.00');
    }
    sh.getRange(1, 1, filas.length, nCol).setValues(filas);

    const head = sh.getRange(1, 1, 1, nCol);
    head.setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold').setHorizontalAlignment('center');
    sh.setFrozenRows(1);
    sh.autoResizeColumns(1, nCol);
    SpreadsheetApp.flush();

    const url = "https://docs.google.com/spreadsheets/d/" + ssTmp.getId() + "/export?format=xlsx";
    const resp = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } });
    const base64 = Utilities.base64Encode(resp.getBlob().getBytes());
    try { DriveApp.getFileById(ssTmp.getId()).setTrashed(true); } catch (e) {}

    return {
      success: true,
      fileName: nombre + ".xlsx",
      mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      base64: base64,
      registros: data.length
    };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * Exportador xlsx ORGANIZADO para Devoluciones Retrofechadas (audit_mov_dev).
 * Jerárquico: por Usuario (subtotal # devoluciones + Neto), cada devolución con su
 * cabecera, y sus productos indentados debajo. Gran total al final. Tipos correctos
 * (código/fechas como texto, montos como número).
 */
function exportarExcelDevolucionesRetro_(data) {
  try {
    if (!data || !data.length) return { success: false, msg: "No hay datos para exportar." };

    // Agrupar preservando orden: Usuario → Devolución (suc-doc) → productos
    const usuarios = [], uIdx = {};
    data.forEach(function(r) {
      const usr = r['0_USUARIO'] || 'N/D';
      if (uIdx[usr] === undefined) { uIdx[usr] = usuarios.length; usuarios.push({ usr: usr, devs: [], dIdx: {}, neto: 0 }); }
      const U = usuarios[uIdx[usr]];
      const dk = r['1_SUC'] + '-' + r['3_DOC'];
      if (U.dIdx[dk] === undefined) {
        U.dIdx[dk] = U.devs.length;
        U.devs.push({ suc: r['1_SUC'], mes: r['2_MES'], doc: r['3_DOC'], fdoc: r['4_FECHADOC'], reg: r['5_REGISTRO'], dias: r['6_DIASATRAS'], neto: r['7_NETO_DOC'] || 0, prods: [] });
        U.neto += (r['7_NETO_DOC'] || 0);
      }
      U.devs[U.dIdx[dk]].prods.push(r);
    });
    usuarios.sort(function(a, b) { return b.neto - a.neto; });

    const HEAD = ['Usuario', 'Suc', 'Mes', 'Documento', 'Fecha Orden', 'Fecha Registro', 'Días Atrás', 'Neto Devol. RD$', 'Código', 'Producto', 'Clase', 'Cantidad', 'Precio', 'Subtotal RD$'];
    const nCol = HEAD.length;
    const filas = [HEAD.slice()];
    const styleRows = [];   // {row, type}
    let grandNeto = 0, grandDev = 0;

    usuarios.forEach(function(U) {
      grandDev += U.devs.length; grandNeto += U.neto;
      U.devs.sort(function(a, b) { return b.dias - a.dias; });
      U.devs.forEach(function(d) {
        d.prods.forEach(function(p) {   // repetir valores de cabecera en CADA fila (tabla completa)
          filas.push([U.usr, d.suc, d.mes, d.doc, d.fdoc, d.reg, d.dias, d.neto,
                      p['8_CODIGO'], p['9_PRODUCTO'], p['10_CLASE'], p['11_CANTIDAD'], p['12_PRECIO'], p['13_SUBTOTAL']]);
        });
      });
      filas.push(['TOTAL ' + U.usr, '', '', U.devs.length + ' devol.', '', '', '', parseFloat(U.neto.toFixed(2)), '', '', '', '', '', '']);
      styleRows.push({ row: filas.length, type: 'total' });
    });
    filas.push(['GRAN TOTAL', '', '', grandDev + ' devol.', '', '', '', parseFloat(grandNeto.toFixed(2)), '', '', '', '', '', '']);
    styleRows.push({ row: filas.length, type: 'grand' });

    const nombre = "WMS_Devoluciones_Retro_" + Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd");
    const ssTmp = SpreadsheetApp.create(nombre);
    const sh = ssTmp.getSheets()[0];
    sh.setName('Devoluciones Retro');

    // Formatos por columna (1-based): texto = 1..6,9,10,11 ; num = 7,8,12,13,14
    [1, 2, 3, 4, 5, 6, 9, 10, 11].forEach(function(c) { sh.getRange(1, c, filas.length, 1).setNumberFormat('@'); });
    sh.getRange(1, 1, filas.length, nCol).setValues(filas);
    if (filas.length > 1) {
      sh.getRange(2, 7, filas.length - 1, 1).setNumberFormat('#,##0');       // Días
      [8, 12, 13, 14].forEach(function(c) { sh.getRange(2, c, filas.length - 1, 1).setNumberFormat('#,##0.00'); });
    }

    // Estilos
    sh.getRange(1, 1, 1, nCol).setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold').setHorizontalAlignment('center');
    styleRows.forEach(function(f) {
      if (f.type === 'dev')   sh.getRange(f.row, 1, 1, 8).setBackground('#f1f5f9').setFontWeight('bold');
      if (f.type === 'total') sh.getRange(f.row, 1, 1, nCol).setBackground('#e2e8f0').setFontWeight('bold');
      if (f.type === 'grand') sh.getRange(f.row, 1, 1, nCol).setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold');
    });
    sh.setFrozenRows(1);
    sh.autoResizeColumns(1, nCol);
    SpreadsheetApp.flush();

    const url = "https://docs.google.com/spreadsheets/d/" + ssTmp.getId() + "/export?format=xlsx";
    const resp = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } });
    const base64 = Utilities.base64Encode(resp.getBlob().getBytes());
    try { DriveApp.getFileById(ssTmp.getId()).setTrashed(true); } catch (e) {}
    return {
      success: true, fileName: nombre + ".xlsx",
      mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      base64: base64, registros: data.length
    };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * Exportador xlsx ORGANIZADO para Movimientos Retrofechados (audit_mov).
 * Jerárquico: por Clase de Movimiento (subtotal # docs + Impacto), cada documento con
 * su cabecera, y sus productos indentados. Gran total al final. Tipos correctos.
 */
function exportarExcelMovRetro_(data) {
  try {
    if (!data || !data.length) return { success: false, msg: "No hay datos para exportar." };

    const clases = [], cIdx = {};
    data.forEach(function(r) {
      const cl = r['0_CLASE'] || 'SIN CLASE';
      if (cIdx[cl] === undefined) { cIdx[cl] = clases.length; clases.push({ cl: cl, docs: [], dIdx: {}, impacto: 0 }); }
      const C = clases[cIdx[cl]];
      const dk = r['1_SUC'] + '-' + r['6_DOC'];
      if (C.dIdx[dk] === undefined) {
        C.dIdx[dk] = C.docs.length;
        C.docs.push({ suc: r['1_SUC'], mes: r['2_MES'], doc: r['6_DOC'], fdoc: r['3_FECHADOC'], reg: r['4_REGISTRO'], dias: r['5_DIASATRAS'], impacto: 0, prods: [] });
      }
      const D = C.docs[C.dIdx[dk]];
      D.prods.push(r);
      D.impacto += (r['12_IMPACTO'] || 0);
      C.impacto += (r['12_IMPACTO'] || 0);
    });
    clases.sort(function(a, b) { return Math.abs(b.impacto) - Math.abs(a.impacto); });

    const HEAD = ['Clase Mov.', 'Suc', 'Mes', 'Documento', 'Fecha Orden', 'Fecha Registro', 'Días Atrás', 'Impacto Doc RD$', 'Código', 'Producto', 'Clase Art.', 'Cantidad', 'Costo', 'Impacto RD$'];
    const nCol = HEAD.length;
    const filas = [HEAD.slice()];
    const styleRows = [];
    let grandImp = 0, grandDoc = 0;

    clases.forEach(function(C) {
      grandDoc += C.docs.length; grandImp += C.impacto;
      C.docs.sort(function(a, b) { return b.dias - a.dias; });
      C.docs.forEach(function(d) {
        const impDoc = parseFloat(d.impacto.toFixed(2));
        d.prods.forEach(function(p) {   // repetir valores de cabecera en CADA fila (tabla completa)
          filas.push([C.cl, d.suc, d.mes, d.doc, d.fdoc, d.reg, d.dias, impDoc,
                      p['7_CODIGO'], p['8_PROD'], p['9_CLASEART'], p['10_CANT'], p['11_COSTO'], p['12_IMPACTO']]);
        });
      });
      filas.push(['TOTAL ' + C.cl, '', '', C.docs.length + ' docs', '', '', '', parseFloat(C.impacto.toFixed(2)), '', '', '', '', '', '']);
      styleRows.push({ row: filas.length, type: 'total' });
    });
    filas.push(['GRAN TOTAL', '', '', grandDoc + ' docs', '', '', '', parseFloat(grandImp.toFixed(2)), '', '', '', '', '', '']);
    styleRows.push({ row: filas.length, type: 'grand' });

    const nombre = "WMS_Movimientos_Retro_" + Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd");
    const ssTmp = SpreadsheetApp.create(nombre);
    const sh = ssTmp.getSheets()[0];
    sh.setName('Movimientos Retro');

    [1, 2, 3, 4, 5, 6, 9, 10, 11].forEach(function(c) { sh.getRange(1, c, filas.length, 1).setNumberFormat('@'); });
    sh.getRange(1, 1, filas.length, nCol).setValues(filas);
    if (filas.length > 1) {
      sh.getRange(2, 7, filas.length - 1, 1).setNumberFormat('#,##0');
      [8, 12, 13, 14].forEach(function(c) { sh.getRange(2, c, filas.length - 1, 1).setNumberFormat('#,##0.00'); });
    }
    sh.getRange(1, 1, 1, nCol).setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold').setHorizontalAlignment('center');
    styleRows.forEach(function(f) {
      if (f.type === 'dev')   sh.getRange(f.row, 1, 1, 8).setBackground('#f1f5f9').setFontWeight('bold');
      if (f.type === 'total') sh.getRange(f.row, 1, 1, nCol).setBackground('#e2e8f0').setFontWeight('bold');
      if (f.type === 'grand') sh.getRange(f.row, 1, 1, nCol).setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold');
    });
    sh.setFrozenRows(1);
    sh.autoResizeColumns(1, nCol);
    SpreadsheetApp.flush();

    const url = "https://docs.google.com/spreadsheets/d/" + ssTmp.getId() + "/export?format=xlsx";
    const resp = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } });
    const base64 = Utilities.base64Encode(resp.getBlob().getBytes());
    try { DriveApp.getFileById(ssTmp.getId()).setTrashed(true); } catch (e) {}
    return {
      success: true, fileName: nombre + ".xlsx",
      mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      base64: base64, registros: data.length
    };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * Exportador xlsx ORGANIZADO para Notas de Crédito/Débito Retrofechadas (audit_notas).
 * Jerárquico: por Tipo (subtotal # notas + Monto), cada nota con su cabecera repetida
 * en cada fila de detalle (referencias/NCF). Gran total al final. Tipos correctos.
 */
function exportarExcelNotasRetro_(data) {
  try {
    if (!data || !data.length) return { success: false, msg: "No hay datos para exportar." };

    const tipos = [], tIdx = {};
    data.forEach(function(r) {
      const t = r['0_TIPO'] || 'NOTA';
      if (tIdx[t] === undefined) { tIdx[t] = tipos.length; tipos.push({ t: t, notas: [], nIdx: {}, monto: 0 }); }
      const T = tipos[tIdx[t]];
      const dk = r['1_SUC'] + '-' + r['3_DOC'];
      if (T.nIdx[dk] === undefined) {
        T.nIdx[dk] = T.notas.length;
        T.notas.push({ suc: r['1_SUC'], mes: r['2_MES'], doc: r['3_DOC'], cli: r['4_CLIENTE'], fdoc: r['5_FECHADOC'], reg: r['6_REGISTRO'], dias: r['7_DIASATRAS'], monto: r['8_MONTO'] || 0, dets: [] });
        T.monto += (r['8_MONTO'] || 0);
      }
      if (r['9_REFERENCIA'] || r['10_NCF']) T.notas[T.nIdx[dk]].dets.push(r);
    });
    tipos.sort(function(a, b) { return b.monto - a.monto; });

    const HEAD = ['Tipo', 'Suc', 'Mes', 'Documento', 'Cliente', 'Fecha Orden', 'Fecha Registro', 'Días Atrás', 'Monto Nota RD$', 'Referencia', 'NCF', 'Descripción', 'Débito', 'Crédito'];
    const nCol = HEAD.length;
    const filas = [HEAD.slice()];
    const styleRows = [];
    let grandMonto = 0, grandNota = 0;

    tipos.forEach(function(T) {
      grandNota += T.notas.length; grandMonto += T.monto;
      T.notas.sort(function(a, b) { return b.dias - a.dias; });
      T.notas.forEach(function(d) {
        const dets = d.dets.length ? d.dets : [null];   // al menos 1 fila aunque no haya detalle
        dets.forEach(function(p) {
          filas.push([T.t, d.suc, d.mes, d.doc, d.cli, d.fdoc, d.reg, d.dias, d.monto,
                      p ? p['9_REFERENCIA'] : '', p ? p['10_NCF'] : '', p ? p['11_DESC_DET'] : '',
                      p ? p['12_DEBITO'] : '', p ? p['13_CREDITO'] : '']);
        });
      });
      filas.push(['TOTAL ' + T.t, '', '', T.notas.length + ' notas', '', '', '', '', parseFloat(T.monto.toFixed(2)), '', '', '', '', '']);
      styleRows.push({ row: filas.length, type: 'total' });
    });
    filas.push(['GRAN TOTAL', '', '', grandNota + ' notas', '', '', '', '', parseFloat(grandMonto.toFixed(2)), '', '', '', '', '']);
    styleRows.push({ row: filas.length, type: 'grand' });

    const nombre = "WMS_Notas_CD_Retro_" + Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd");
    const ssTmp = SpreadsheetApp.create(nombre);
    const sh = ssTmp.getSheets()[0];
    sh.setName('Notas CD Retro');

    [1, 2, 3, 4, 5, 6, 7, 10, 11, 12].forEach(function(c) { sh.getRange(1, c, filas.length, 1).setNumberFormat('@'); });
    sh.getRange(1, 1, filas.length, nCol).setValues(filas);
    if (filas.length > 1) {
      sh.getRange(2, 8, filas.length - 1, 1).setNumberFormat('#,##0');
      [9, 13, 14].forEach(function(c) { sh.getRange(2, c, filas.length - 1, 1).setNumberFormat('#,##0.00'); });
    }
    sh.getRange(1, 1, 1, nCol).setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold').setHorizontalAlignment('center');
    styleRows.forEach(function(f) {
      if (f.type === 'total') sh.getRange(f.row, 1, 1, nCol).setBackground('#e2e8f0').setFontWeight('bold');
      if (f.type === 'grand') sh.getRange(f.row, 1, 1, nCol).setBackground('#334155').setFontColor('#ffffff').setFontWeight('bold');
    });
    sh.setFrozenRows(1);
    sh.autoResizeColumns(1, nCol);
    SpreadsheetApp.flush();

    const url = "https://docs.google.com/spreadsheets/d/" + ssTmp.getId() + "/export?format=xlsx";
    const resp = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } });
    const base64 = Utilities.base64Encode(resp.getBlob().getBytes());
    try { DriveApp.getFileById(ssTmp.getId()).setTrashed(true); } catch (e) {}
    return {
      success: true, fileName: nombre + ".xlsx",
      mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      base64: base64, registros: data.length
    };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * 14. PDF
 */
function enviarReportePDF_(payload, email) {
    try {
        var TITULO_MAP = {
          'stock':'Stock Físico','rotacion':'Rotación','packing':'Packing List',
          'huesos':'Inventario Inmóvil','ajustes':'Ajustes','audit_erp':'Auditoría ERP',
          'eri':'ERI','merma_clase':'Merma','transito':'Tránsito','obsoletos':'Obsoletos',
          'cierres_vs_erp':'Cierres vs ERP','kardex_diario':'Kardex Diario',
          'kardex_semanal':'Kardex Semanal','kardex_detalle':'Kardex Detalle',
          'fuga_abc':'Fuga ABC','audit_fact':'Auditoría Facturación',
          'seg_conteos':'Seguimiento y Validación de Conteos',
          'recon_conteo_erp':'Reconciliación Conteo → ERP','exposicion_clase':'Exposición por Clase/Línea (YTD)',
          'recep_prov':'Auditoría de Recepción por Proveedor','averias':'Averías de Inventario',
          'prestamos':'Préstamos — Conciliación',
          'audit_mov':'Movimientos Retrofechados','audit_mov_dev':'Devoluciones Retrofechadas por Usuario',
          'audit_notas':'Notas de Crédito/Débito Retrofechadas'
        };
        var tipoLimpio = TITULO_MAP[payload.tipo] || payload.tipo || 'Reporte';
        var fechaHoy = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "yyyy-MM-dd");

        const t = HtmlService.createTemplateFromFile('PDF_Template_Reporte');
        t.data = payload.data; t.kpis = payload.kpis; t.titulo = payload.tipo;
        const html = t.evaluate().setTitle(tipoLimpio).getContent();
        const blob = Utilities.newBlob(html, "text/html", "Reporte.html")
                     .getAs("application/pdf")
                     .setName("WMS_" + tipoLimpio.replace(/ /g,'_') + "_" + fechaHoy + ".pdf");
        MailApp.sendEmail({
          to: email,
          subject: "📊 WMS V16 — " + tipoLimpio + " (" + fechaHoy + ")",
          body: "Adjunto encontrará el reporte de " + tipoLimpio + " solicitado.\n\nGenerado: " + fechaHoy + "\nRegistros: " + (payload.data ? payload.data.length : 0),
          attachments: [blob]
        });
        return { success: true, msg: "Reporte enviado a " + email };
    } catch(e) { return { success: false, msg: e.message }; }
}

/**
 * 14B. PDF DASHBOARD — Seguimiento y Validación de Conteos
 * ---------------------------------------------------------------------------
 * Genera un PDF profesional y detallado (estilo dashboard) agrupado por
 * Línea → Clase → SubClase con subtotales y totales. Cada bloque de SubClase
 * se mantiene íntegro en la página (page-break-inside:avoid) salvo que su
 * cantidad de productos lo impida. Se envía por correo como adjunto.
 * payload = { kpis, data, calidad, ajustesERP:{rango} }
 */
function enviarSeguimientoPDF_(payload, email) {
  try {
    payload = payload || {};
    const data = payload.data || [];
    const kpis = payload.kpis || {};
    const calidad = payload.calidad || [];
    const rango = (payload.ajustesERP && payload.ajustesERP.rango) || '';
    const ambito = payload.ambito || 'Consolidado (todas las sucursales)';
    const conteoRango = payload.conteoRango || '—';
    const fechaHoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd");
    const emitido = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, "yyyy-MM-dd HH:mm") + ' AST';

    const nf  = function(v){ return (parseFloat(v)||0).toLocaleString('en-US',{minimumFractionDigits:0,maximumFractionDigits:2}); };
    const rd  = function(v){ var n=parseFloat(v)||0; return (n<0?'-':'')+'RD$ '+Math.abs(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}); };
    // Helpers con signo explícito (+/-) → legibles en escala de grises / daltonismo
    const nfS = function(v){ var n=parseFloat(v)||0; return (n>0?'+':'')+nf(n); };
    const rdS = function(v){ var n=parseFloat(v)||0; var s=(n<0?'-':(n>0?'+':'')); return s+'RD$ '+Math.abs(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}); };
    const esc = function(s){ return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); };
    const cls = function(n){ n=parseFloat(n)||0; return n<0?'neg':(n>0?'pos':'zero'); };

    // Agrupar SOLO Línea → Clase. impRDabs = exposición BRUTA (suma de |impacto|).
    const tree = {}; const grand = { ajU:0, impRD:0, impRDabs:0, erpU:0, erpRD:0, teo:0, fis:0, n:0, ex:0 };
    function newAgg(){ return { ajU:0, impRD:0, impRDabs:0, erpU:0, erpRD:0, teo:0, fis:0, n:0, ex:0 }; }
    function add(a,r){ var imp=parseFloat(r['41_IMPACTO_RD'])||0; a.ajU+=parseFloat(r['40_DIF_UND'])||0; a.impRD+=imp; a.impRDabs+=Math.abs(imp); a.erpU+=parseFloat(r['55_AJ_ERP_UND'])||0; a.erpRD+=parseFloat(r['56_AJ_ERP_RD'])||0; a.teo+=parseFloat(r['30_TEORICO'])||0; a.fis+=parseFloat(r['31_FISICO'])||0; a.n++; if(r['10_CONTEOS']>0 && Math.abs(parseFloat(r['40_DIF_UND'])||0)<0.001) a.ex++; }
    data.forEach(function(r){
      const L=r['97_LINEA']||'SIN CLASIFICAR', C=r['98_CLASE']||'SIN CLASIFICAR';
      const tl = tree[L] || (tree[L]={name:L, agg:newAgg(), clases:{}});
      const cl = tl.clases[C] || (tl.clases[C]={name:C, agg:newAgg(), rows:[]});
      cl.rows.push(r); add(tl.agg,r); add(cl.agg,r); add(grand,r);
    });
    const byImp = function(a,b){ return Math.abs(b.agg.impRD)-Math.abs(a.agg.impRD); };
    const lineas = Object.keys(tree).map(function(k){ return tree[k]; }).sort(byImp);

    // ── KPIs ejecutivos: DINERO primero, negativos en rojo ──
    const kpiCard = function(label, val, c){ return '<div class="kpi '+(c||'')+'"><span class="kl">'+esc(label)+'</span><span class="kv">'+val+'</span></div>'; };
    const moneyCls = function(n){ return n<0?'danger':(n>0?'ok':'purple'); };
    let kpiHtml =
      kpiCard('Impacto NETO RD$', rd(grand.impRD), moneyCls(grand.impRD)) +
      kpiCard('Exposición BRUTA RD$', rd(grand.impRDabs), 'purple') +
      kpiCard('Ya Ajustado en ERP', rd(grand.erpRD), moneyCls(grand.erpRD)) +
      kpiCard('Bultos Teórico (Sistema)', nf(grand.teo), '') +
      kpiCard('Bultos Físico (Contado)', nf(grand.fis), 'ok') +
      kpiCard('Unidades Netas a Ajustar', nfS(grand.ajU), '') +
      kpiCard('Exactitud Global', esc(kpis['Exactitud %'] || '—'), 'ok') +
      kpiCard('Pendientes de Conteo', esc(kpis['Pendientes de Conteo'] != null ? kpis['Pendientes de Conteo'] : 0), 'warn') +
      kpiCard('Productos Contados', String(grand.n), '');

    // ── Banda ejecutiva (resumen arriba, sin paginar al final) ──
    const execHtml = '<div class="exec"><strong>Resumen:</strong> se validaron <strong>'+grand.n+'</strong> productos, exactitud global <strong>'+esc(kpis['Exactitud %']||'—')+'</strong>. '+
      'Bultos: <strong>'+nf(grand.fis)+'</strong> físico (contado) vs <strong>'+nf(grand.teo)+'</strong> teórico (sistema). '+
      'Ajuste <strong>NETO</strong> a inventario <strong>'+rd(grand.impRD)+'</strong> ('+nfS(grand.ajU)+' und) &nbsp;·&nbsp; Exposición <strong>BRUTA</strong> (magnitud total de diferencias) <strong>'+rd(grand.impRDabs)+'</strong>. '+
      'Ya reflejado en ERP: <strong>'+rd(grand.erpRD)+'</strong>. Pendientes de recuento: <strong>'+esc(kpis['Pendientes de Conteo']!=null?kpis['Pendientes de Conteo']:0)+'</strong>.</div>';

    // ── Leyenda de Tendencia + jerga ──
    const legendHtml = '<div class="legend"><strong>Tendencia:</strong>'+
      '<span class="sw" style="background:#15803d"></span>MEJORA'+
      '<span class="sw" style="background:#dc2626"></span>EMPEORA'+
      '<span class="sw" style="background:#475569"></span>SE MANTIENE'+
      '<span class="sw" style="background:#4338ca"></span>NUEVO (1er conteo)'+
      '<span class="sw" style="background:#b45309"></span>PENDIENTE'+
      ' &nbsp;·&nbsp; <strong>acum</strong> = ajuste acumulado de conteos · <strong>base:</strong> = conteo de referencia vigente</div>';

    const noteHtml = '<div class="note">Cifras en RD$ a costo (CostoUltimo), sin ITBIS. Impacto RD$ = Ajuste Und × costo unitario. Signo: negativo = faltante/merma · positivo = sobrante.</div>';

    // ── Colgroup canónico de 11 columnas (alinea detalle y tablas de total) ──
    const CG = '<colgroup><col style="width:8%"><col style="width:18%"><col style="width:4%"><col style="width:7%"><col style="width:7%"><col style="width:9%"><col style="width:12%"><col style="width:7%"><col style="width:12%"><col style="width:8%"><col style="width:8%"></colgroup>';
    const SUPER = '<tr class="sup"><th colspan="5"></th><th colspan="2" class="hi">Conteo — A Ajustar</th><th colspan="2" class="hi3">Movimiento ERP</th><th colspan="2"></th></tr>';
    const THEAD = '<th>Código</th><th>Producto</th><th class="ctr">CNT</th><th class="num">Teórico</th><th class="num">Físico</th>'+
      '<th class="num hi">Ajuste Und</th><th class="num hi">Impacto RD$</th><th class="num hi3">Aj.ERP Und</th><th class="num hi3">Aj.ERP RD$</th><th>Estado</th><th class="ctr">Tendencia</th>';
    const HEADFULL = '<thead>'+SUPER+'<tr>'+THEAD+'</tr></thead>';

    // ── Subtotal alineado (11 col): impacto NETO + línea BRUTO ──
    function subtotalRow(label, agg, lvlClass){
      return '<tr class="'+lvlClass+'">'+
        '<td colspan="3">'+esc(label)+'</td>'+
        '<td class="num">'+nf(agg.teo)+'</td>'+
        '<td class="num b">'+nf(agg.fis)+'</td>'+
        '<td class="num '+cls(agg.ajU)+'">'+nfS(agg.ajU)+'</td>'+
        '<td class="num '+cls(agg.impRD)+'">'+rdS(agg.impRD)+'<div class="mini">bruto '+rd(agg.impRDabs)+'</div></td>'+
        '<td class="num '+cls(agg.erpU)+'">'+nfS(agg.erpU)+'</td>'+
        '<td class="num '+cls(agg.erpRD)+'">'+rdS(agg.erpRD)+'</td>'+
        '<td colspan="2" class="mini">'+agg.n+' prod · '+agg.ex+' exactos</td>'+
      '</tr>';
    }

    const rowHtml = function(r){
      var tnd = String(r['60_TENDENCIA']||'');
      var pct = (r['59_MEJORA_PCT']===''||r['59_MEJORA_PCT']==null) ? null : parseFloat(r['59_MEJORA_PCT']);
      var tndTxt = tnd + (pct!=null && (tnd==='MEJORA'||tnd==='EMPEORA') ? ' '+Math.abs(pct)+'%' : '');
      return '<tr>'+
        '<td class="mono">'+esc(r['01_CODIGO'])+'</td>'+
        '<td class="desc">'+esc(r['02_DESC'])+'</td>'+
        '<td class="ctr">'+esc(r['10_CONTEOS'])+'</td>'+
        '<td class="num">'+nf(r['30_TEORICO'])+'</td>'+
        '<td class="num b">'+nf(r['31_FISICO'])+'</td>'+
        '<td class="num b hi2 '+cls(r['40_DIF_UND'])+'">'+nfS(r['40_DIF_UND'])+'</td>'+
        '<td class="num b hi2 '+cls(r['41_IMPACTO_RD'])+'">'+rdS(r['41_IMPACTO_RD'])+'</td>'+
        '<td class="num '+cls(r['55_AJ_ERP_UND'])+'">'+nfS(r['55_AJ_ERP_UND'])+'</td>'+
        '<td class="num '+cls(r['56_AJ_ERP_RD'])+'">'+rdS(r['56_AJ_ERP_RD'])+'</td>'+
        '<td class="est">'+esc(r['15_ESTADO'])+'</td>'+
        '<td class="ctr t-'+tnd.toLowerCase().replace(/ /g,'')+'">'+esc(tndTxt)+'<div class="mini">acum '+nfS(r['58_ACUM_NUEVO'])+'</div></td>'+
      '</tr>';
    };

    // ── Top 10 mayor exposición ──
    const topArr = data.slice().sort(function(a,b){ return Math.abs(parseFloat(b['41_IMPACTO_RD'])||0)-Math.abs(parseFloat(a['41_IMPACTO_RD'])||0); }).slice(0,10);
    let topRows = '';
    topArr.forEach(function(r){
      var imp=parseFloat(r['41_IMPACTO_RD'])||0;
      var pctB = grand.impRDabs>0 ? (Math.abs(imp)/grand.impRDabs*100).toFixed(1) : '0.0';
      topRows += '<tr>'+
        '<td class="mono">'+esc(r['01_CODIGO'])+'</td>'+
        '<td class="desc">'+esc(r['02_DESC'])+'</td>'+
        '<td>'+esc(r['97_LINEA'])+' · '+esc(r['98_CLASE'])+'</td>'+
        '<td class="num '+cls(r['40_DIF_UND'])+'">'+nfS(r['40_DIF_UND'])+'</td>'+
        '<td class="num b '+cls(imp)+'">'+rdS(imp)+'</td>'+
        '<td class="num">'+pctB+'%</td>'+
      '</tr>';
    });
    const topHtml = (data.length ? ('<h2>Top 10 — Mayor Exposición (RD$)</h2><table class="dt top"><thead><tr>'+
      '<th>Código</th><th>Producto</th><th>Línea · Clase</th><th class="num">Ajuste Und</th><th class="num">Impacto RD$</th><th class="num">% Bruto</th>'+
      '</tr></thead><tbody>'+topRows+'</tbody></table>') : '');

    let cuerpo = '';
    lineas.forEach(function(tl){
      cuerpo += '<div class="linea-block">'+
        '<div class="linea-h"><span>'+esc(tl.name)+'</span>'+
          '<span class="rt">Neto '+rdS(tl.agg.impRD)+' &nbsp;·&nbsp; Bruto '+rd(tl.agg.impRDabs)+' &nbsp;·&nbsp; '+nfS(tl.agg.ajU)+' und &nbsp;·&nbsp; '+tl.agg.n+' prod</span></div>';
      const clases = Object.keys(tl.clases).map(function(k){ return tl.clases[k]; }).sort(byImp);
      clases.forEach(function(cl){
        cl.rows.sort(function(a,b){ return Math.abs(parseFloat(b['41_IMPACTO_RD'])||0)-Math.abs(parseFloat(a['41_IMPACTO_RD'])||0); });
        const avoid = cl.rows.length <= 16 ? ' avoid' : '';
        let filas = ''; cl.rows.forEach(function(r){ filas += rowHtml(r); });
        cuerpo += '<div class="clase-card'+avoid+'">'+
          '<div class="clase-h"><span>'+esc(cl.name)+'</span><span class="rt '+cls(cl.agg.impRD)+'">'+rdS(cl.agg.impRD)+'</span></div>'+
          '<table class="dt">'+CG+HEADFULL+'<tbody>'+
            filas +
            subtotalRow('Subtotal · '+cl.name, cl.agg, 'clase-t')+
          '</tbody></table></div>';
      });
      cuerpo += '<table class="dt tt">'+CG+'<tbody>'+subtotalRow('TOTAL LÍNEA · '+tl.name, tl.agg, 'linea-t')+'</tbody></table></div>';
    });

    const totalHtml = '<table class="dt tt">'+CG+'<tbody>'+subtotalRow('TOTAL GENERAL A AJUSTAR', grand, 'grand-t')+'</tbody></table>';

    let calHtml = '';
    if (calidad && calidad.length){
      const qa = function(){ return { c:0, e:0, u:0, r:0 }; };
      const qadd = function(a,c){ a.c+=parseFloat(c['04_CONTADOS'])||0; a.e+=parseFloat(c['05_EXACTOS'])||0; a.u+=parseFloat(c['07_DIF_UND'])||0; a.r+=parseFloat(c['08_DIF_RD'])||0; };
      const exf = function(a){ return a.c>0 ? (a.e/a.c*100).toFixed(1) : 0; };
      const qtree = {}; const qg = qa();
      calidad.forEach(function(c){
        const L=c['01_LINEA']||'SIN CLASIFICAR', C=c['02_CLASE']||'SIN CLASIFICAR';
        const tl = qtree[L] || (qtree[L]={ agg:qa(), clases:{} });
        const cl = tl.clases[C] || (tl.clases[C]=qa());
        qadd(tl.agg,c); qadd(cl,c); qadd(qg,c);
      });
      let qrows = '';
      Object.keys(qtree).sort(function(a,b){ return Math.abs(qtree[b].agg.r)-Math.abs(qtree[a].agg.r); }).forEach(function(L){
        const tl = qtree[L];
        qrows += '<tr class="linea-t"><td>'+esc(L)+'</td><td class="ctr">'+tl.agg.c+'</td><td class="ctr">'+tl.agg.e+'</td><td class="ctr">'+exf(tl.agg)+'%</td><td class="num">'+nfS(tl.agg.u)+'</td><td class="num '+cls(tl.agg.r)+'">'+rdS(tl.agg.r)+'</td></tr>';
        Object.keys(tl.clases).sort(function(a,b){ return Math.abs(tl.clases[b].r)-Math.abs(tl.clases[a].r); }).forEach(function(C){
          const cl = tl.clases[C]; const ex=parseFloat(exf(cl)); const ec=ex<90?'neg':(ex<98?'warn2':'pos');
          qrows += '<tr><td style="padding-left:18px">↳ '+esc(C)+'</td><td class="ctr">'+cl.c+'</td><td class="ctr">'+cl.e+'</td><td class="ctr '+ec+'">'+ex+'%</td><td class="num '+cls(cl.u)+'">'+nfS(cl.u)+'</td><td class="num '+cls(cl.r)+'">'+rdS(cl.r)+'</td></tr>';
        });
      });
      qrows += '<tr class="grand-t"><td>TOTAL GENERAL</td><td class="ctr">'+qg.c+'</td><td class="ctr">'+qg.e+'</td><td class="ctr">'+exf(qg)+'%</td><td class="num">'+nfS(qg.u)+'</td><td class="num">'+rdS(qg.r)+'</td></tr>';
      calHtml = '<h2>Calidad del Inventario por Línea / Clase</h2><table class="dt cal"><thead><tr>'+
        '<th>Línea / Clase</th><th class="ctr">Contados</th><th class="ctr">Exactos</th><th class="ctr">Exactitud</th><th class="num">Dif. Und</th><th class="num">Dif. RD$</th>'+
        '</tr></thead><tbody>'+qrows+'</tbody></table>';
    }

    const signHtml = '<table class="sign"><tr>'+
      '<td><span class="ln"></span>Preparado por<span class="rol">Analista de Inventario</span></td>'+
      '<td><span class="ln"></span>Revisado por<span class="rol">Jefe de Almacén · WMS</span></td>'+
      '<td><span class="ln"></span>Aprobado por<span class="rol">Gerencia Financiera</span></td>'+
      '</tr></table>';

    const html =
      '<html><head><meta charset="utf-8"><style>'+
      '@page{ size:A4 landscape; margin:16px; }'+
      "*{ box-sizing:border-box; } body{ font-family:'Segoe UI',Arial,Helvetica,sans-serif; color:#1e293b; font-size:10px; margin:0; -webkit-print-color-adjust:exact; print-color-adjust:exact; }"+
      '.hd{ display:flex; justify-content:space-between; align-items:flex-end; border-bottom:3px solid #334155; padding-bottom:10px; margin-bottom:12px; }'+
      '.hd h1{ font-size:21px; margin:0; color:#0f172a; letter-spacing:.3px; } .hd .s{ color:#64748b; font-size:11px; margin-top:2px; } .hd .m{ text-align:right; color:#475569; font-size:9px; line-height:1.55; }'+
      '.kpis{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px; }'+
      '.kpi{ flex:1 1 132px; border:1px solid #e2e8f0; border-top:3px solid #94a3b8; border-radius:7px; padding:8px 10px; background:#fff; }'+
      '.kpi .kl{ display:block; font-size:8px; text-transform:uppercase; color:#64748b; font-weight:700; letter-spacing:.5px; }'+
      '.kpi .kv{ display:block; font-size:15px; font-weight:800; color:#0f172a; margin-top:2px; white-space:nowrap; }'+
      '.kpi.purple{ border-top-color:#7c3aed; } .kpi.purple .kv{ color:#6d28d9; }'+
      '.kpi.ok{ border-top-color:#16a34a; } .kpi.ok .kv{ color:#15803d; }'+
      '.kpi.warn{ border-top-color:#d97706; } .kpi.warn .kv{ color:#b45309; }'+
      '.kpi.danger{ border-top-color:#dc2626; } .kpi.danger .kv{ color:#dc2626; }'+
      '.exec{ background:#f8fafc; border-left:4px solid #334155; padding:9px 12px; margin-bottom:10px; font-size:10px; line-height:1.55; color:#334155; }'+
      '.legend{ margin:0 0 6px; font-size:8.5px; color:#475569; } .legend .sw{ display:inline-block; width:9px; height:9px; margin:0 3px 0 8px; vertical-align:middle; border-radius:2px; }'+
      '.note{ font-size:8.5px; color:#64748b; margin:0 0 8px; font-style:italic; }'+
      'h2{ font-size:12.5px; color:#0f172a; margin:14px 0 6px; padding-left:8px; border-left:4px solid #334155; text-transform:uppercase; letter-spacing:.5px; page-break-after:avoid; }'+
      '.dt{ width:100%; border-collapse:collapse; table-layout:fixed; }'+
      '.dt.cal, .dt.top{ table-layout:auto; }'+
      '.dt thead{ display:table-header-group; }'+
      '.dt th{ background:#334155; color:#e2e8f0; font-size:8px; text-transform:uppercase; letter-spacing:.3px; padding:5px 5px; text-align:left; }'+
      '.dt th.num{ text-align:right; } .dt th.ctr{ text-align:center; } .dt th.hi{ background:#1e293b; color:#fde68a; } .dt th.hi3{ background:#1e293b; color:#93c5fd; }'+
      '.dt .sup th{ font-size:7.5px; padding:2px 5px; text-align:center; letter-spacing:.5px; }'+
      '.dt td{ padding:3.5px 5px; border-bottom:1px solid #eef2f7; font-size:9px; overflow:hidden; text-overflow:ellipsis; }'+
      '.dt tbody tr{ page-break-inside:avoid; }'+
      '.dt tbody tr:nth-child(even) td{ background:#f8fafc; }'+
      '.dt tbody tr td.hi2{ background:#fff7ed; }'+
      '.dt .num{ text-align:right; font-family:"Courier New",monospace; font-size:9px; white-space:nowrap; } .dt .ctr{ text-align:center; font-size:9px; } .dt .est{ font-size:8.5px; color:#334155; }'+
      '.dt .mono{ font-family:"Courier New",monospace; font-weight:normal; font-size:9px; white-space:nowrap; color:#334155; }'+
      '.dt .desc{ font-size:9.5px; word-break:break-word; color:#334155; } .dt .b{ font-weight:bold; } .dt .mini{ font-size:8px; color:#64748b; font-weight:normal; }'+
      '.neg{ color:#dc2626; } .pos{ color:#15803d; } .zero{ color:#64748b; } .warn2{ color:#b45309; }'+
      '.t-mejora{ color:#15803d; font-weight:bold; } .t-empeora{ color:#dc2626; font-weight:bold; } .t-semantiene{ color:#475569; } .t-nuevo{ color:#4338ca; } .t-pendiente{ color:#b45309; } .t-nocontado{ color:#e11d48; font-weight:bold; }'+
      '.linea-block{ margin-bottom:16px; }'+
      '.linea-h{ display:flex; justify-content:space-between; align-items:center; background:#1e293b; color:#fff; font-weight:700; font-size:14px; text-transform:uppercase; letter-spacing:.4px; padding:7px 12px; page-break-after:avoid; page-break-inside:avoid; }'+
      '.linea-h .rt{ font-weight:600; font-size:10px; color:#cbd5e1; }'+
      '.clase-card{ border:1px solid #e2e8f0; border-top:none; margin-bottom:6px; }'+
      '.clase-card.avoid{ page-break-inside:avoid; }'+
      '.clase-h{ display:flex; justify-content:space-between; align-items:center; background:#eef2f7; color:#334155; font-weight:600; font-size:11px; text-transform:uppercase; letter-spacing:.3px; padding:4px 12px; border-left:4px solid #64748b; page-break-after:avoid; page-break-inside:avoid; }'+
      '.clase-h .rt{ font-weight:800; font-size:11px; }'+
      '.dt tbody tr.clase-t td{ background:#e2e8f0; font-weight:600; color:#334155; border-top:2px solid #94a3b8; font-size:9.5px; }'+
      '.tt{ margin-top:2px; page-break-inside:avoid; } .tt td{ font-weight:800; }'+
      '.dt tbody tr.linea-t td{ background:#475569; color:#fff; font-size:11px; font-weight:700; }'+
      '.dt tbody tr.grand-t td{ background:#0f172a; color:#fff; font-size:11px; font-weight:800; padding:10px 6px; border-top:3px solid #f59e0b; }'+
      '.dt tbody tr.grand-t td.num{ font-size:11px; }'+
      '.sign{ width:100%; margin-top:24px; border-collapse:collapse; page-break-inside:avoid; }'+
      '.sign td{ width:33.33%; text-align:center; font-size:8.5px; color:#475569; padding:0 14px; vertical-align:bottom; }'+
      '.sign .ln{ display:block; border-top:1px solid #94a3b8; margin:34px 12px 4px; } .sign .rol{ display:block; font-size:7.5px; color:#94a3b8; }'+
      '.foot{ margin-top:14px; text-align:center; color:#94a3b8; font-size:8px; border-top:1px solid #e2e8f0; padding-top:7px; }'+
      '</style></head><body>'+
      '<div class="hd"><div><h1>Seguimiento y Validación de Conteos</h1>'+
        '<div class="s">Reporte Ejecutivo para Gerencia Financiera · WMS DPE Unified V16</div></div>'+
        '<div class="m">Ámbito: <strong>'+esc(ambito)+'</strong><br>Período de conteo: <strong>'+esc(conteoRango)+'</strong><br>Histórico ajustes ERP: <strong>'+esc(rango)+'</strong><br>Emitido: <strong>'+emitido+'</strong> · Productos: <strong>'+data.length+'</strong></div></div>'+
      '<div class="kpis">'+kpiHtml+'</div>'+
      execHtml +
      legendHtml +
      calHtml +
      topHtml +
      '<h2>Detalle por Producto — Ajuste final e Impacto</h2>'+
      noteHtml +
      cuerpo + totalHtml +
      signHtml +
      '<div class="foot">Reporte confidencial · WMS DPE Unified V16 · Ámbito: '+esc(ambito)+' · Uso exclusivo interno</div>'+
      '</body></html>';

    const blob = Utilities.newBlob(html, "text/html", "Seguimiento.html")
                 .getAs("application/pdf")
                 .setName("WMS_Seguimiento_Conteos_" + fechaHoy + ".pdf");
    MailApp.sendEmail({
      to: email,
      subject: "📊 WMS V16 — Seguimiento y Validación de Conteos (" + fechaHoy + ")",
      body: "Adjunto el reporte de Seguimiento y Validación de Conteos.\n\nProductos: " + data.length + "\nGenerado: " + fechaHoy,
      attachments: [blob]
    });
    return { success: true, msg: "PDF enviado a " + email };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * ============================================================================
 * PRUEBA UNITARIA: Controller_Reportes
 * ============================================================================
 */
function TEST_Controller_Reportes_() {
  Logger.log("=== INICIANDO PRUEBA DE CONTROLLER_REPORTES ===");
  try {
    const fechaHoy = new Date();
    const primerDiaMes = new Date(fechaHoy.getFullYear(), fechaHoy.getMonth(), 1);
    
    const filtros = {
      fechaInicio: Utilities.formatDate(primerDiaMes, Session.getScriptTimeZone(), "yyyy-MM-dd"),
      fechaFin: Utilities.formatDate(fechaHoy, Session.getScriptTimeZone(), "yyyy-MM-dd")
    };
    
    Logger.log(`Probando getReporteAjustes_ desde ${filtros.fechaInicio} hasta ${filtros.fechaFin}...`);
    
    const resultado = getReporteAjustes_(filtros);
    
    Logger.log("✅ getReporteAjustes_ ejecutado exitosamente. Se ha saltado el error de esquema.");
    Logger.log(`📊 KPIs retornados: ${JSON.stringify(resultado.kpis)}`);
    if (resultado.data && resultado.data.length > 0) {
      Logger.log("📦 Muestra del primer registro: " + JSON.stringify(resultado.data[0]));
    } else {
      Logger.log("⚠️ La consulta no arrojó movimientos, pero la petición al API funcionó perfectamente.");
    }
  } catch (error) {
    Logger.log("❌ ERROR DURANTE LA PRUEBA:");
    Logger.log(error.message);
  }
}

// ── Las puertas de los Excel y los PDF del Monitor (Fase 0, tanda 2, C7; 30/11/2026) ─────────────────────────────────
// Piden la sesión (el token lo pone el envoltorio del navegador, de primero) y llaman a su trabajo, que termina en «_».
// El envío automático del seguimiento (Controller_Automation) llama al trabajo.

function exportarExcelSeguimientoInventario(token, data) {
  _sesion_(token);
  return exportarExcelSeguimientoInventario_(data);
}

function exportarExcelSeguimientoDetalle(token, data) {
  _sesion_(token);
  return exportarExcelSeguimientoDetalle_(data);
}

function exportarTablaExcel(token, payload) {
  _sesion_(token);
  return exportarTablaExcel_(payload);
}

function exportarExcelDevolucionesRetro(token, data) {
  _sesion_(token);
  return exportarExcelDevolucionesRetro_(data);
}

function exportarExcelMovRetro(token, data) {
  _sesion_(token);
  return exportarExcelMovRetro_(data);
}

function exportarExcelNotasRetro(token, data) {
  _sesion_(token);
  return exportarExcelNotasRetro_(data);
}

function enviarReportePDF(token, payload, email) {
  _sesion_(token);
  return enviarReportePDF_(payload, email);
}

function enviarSeguimientoPDF(token, payload, email) {
  _sesion_(token);
  return enviarSeguimientoPDF_(payload, email);
}
