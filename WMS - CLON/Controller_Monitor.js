/**
 * ============================================================================
 * WMS UNIFIED V16.15 - CONTROLADOR MONITOR GLOBAL (BACKEND)
 * ============================================================================
 * Responsabilidad: Trazabilidad, Dashboard Calidad y KARDEX AUDITABLE.
 * MIGRACIÓN API SOAP: Integración total.
 * BLINDAJE SQL: 
 * - Se aplicó WITH (NOLOCK) exhaustivo en todas las tablas transaccionales.
 * - Formatos de fecha ISO 120 para evitar errores HTTP 500 (multi-statement).
 * - CORRECCIÓN ESQUEMA: Se eliminó m.UsuarioID en Kardex para evitar error 
 * "Invalid column name 'UsuarioID'".
 */

const SUCURSAL_MAP = {
  '101': 'DPE - Principal',
  '102': 'Optimar',
  '202': 'DPE - San Cristóbal',
  '203': 'DPE - Rancheros'
};

// --- 1. TRAZABILIDAD JERÁRQUICA (Mantenido - Lee de Sheets) ---
function getTrazabilidadJerarquica_(filtros) {
  Logger.log("--- INICIO TRAZABILIDAD ---");
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName('WMS_Conteos_Header');
  const shD = ss.getSheetByName('WMS_Conteos_Detalle');
  
  if (!shH || shH.getLastRow() <= 1) return JSON.stringify([]);

  const dataH = shH.getDataRange().getValues().slice(1);
  const dataD = (shD && shD.getLastRow() > 1) ? shD.getDataRange().getValues().slice(1) : [];

  const metricsMap = {};
  dataD.forEach(row => {
    const tareaID = String(row[1]).trim();
    if (!metricsMap[tareaID]) metricsMap[tareaID] = { totalLines: 0, processedLines: 0 };
    const countVal = parseFloat(row[9] || 0); 
    const recVal = parseFloat(row[16] || 0);  
    metricsMap[tareaID].totalLines++;
    if (countVal > 0 || recVal > 0) metricsMap[tareaID].processedLines++;
  });

  const allTasks = {};
  const rootTasks = [];

  dataH.forEach(r => {
    const id = String(r[0]).trim();
    let fecha = r[1];
    if (!(fecha instanceof Date)) fecha = new Date(r[1]);

    const metrica = metricsMap[id] || { totalLines: 0, processedLines: 0 };
    
    const taskObj = {
      id: id,
      referencia: String(r[3]),
      tipo: String(r[2]),
      sucursalId: String(r[4]),
      sucursalNombre: SUCURSAL_MAP[String(r[4])] || ('Sucursal ' + r[4]),
      fecha: fecha,
      estado: String(r[5]),
      usuario: getNombreUsuarioLocal_(r[6]),
      padreId: String(r[14] || '').trim(),
      itemsProcesados: metrica.processedLines,
      totalItems: metrica.totalLines,
      progreso: 0,
      children: []
    };
    allTasks[id] = taskObj;
  });

  Object.values(allTasks).forEach(task => {
    if (task.padreId && allTasks[task.padreId] && task.padreId !== task.id) {
      allTasks[task.padreId].children.push(task);
    } else {
      rootTasks.push(task);
    }
  });

  const resultado = rootTasks.filter(root => {
    const rowAnio = String(root.fecha.getFullYear());
    const rowMes = String(root.fecha.getMonth());
    
    if (filtros.anio && rowAnio !== String(filtros.anio)) return false;
    if (filtros.mes !== "" && filtros.mes !== null && rowMes !== String(filtros.mes)) return false;
    if (filtros.sucursal && String(root.sucursalId) !== String(filtros.sucursal)) return false;
    if (filtros.semana && filtros.semana !== "") {
       const w = getWeekNumber_(root.fecha);
       if (String(w) !== String(filtros.semana)) return false;
    }
    return true;
  }).map(root => {
    let totalGlobal = root.totalItems;
    let procGlobal = root.itemsProcesados;

    root.children.forEach(child => {
        totalGlobal += child.totalItems;
        procGlobal += child.itemsProcesados;
        child.progreso = child.totalItems > 0 
            ? Math.round((child.itemsProcesados / child.totalItems) * 100) 
            : (child.estado === 'Finalizado' ? 100 : 0);
    });

    root.totalItems = totalGlobal;
    root.itemsProcesados = procGlobal;
    root.progreso = (totalGlobal > 0) ? Math.round((procGlobal / totalGlobal) * 100) : (['Finalizado','Cerrado','Exportado ERP'].includes(root.estado) ? 100 : 0);
    root.fecha = formatDateISO_(root.fecha);
    return root;
  });

  return JSON.stringify(resultado.reverse());
}

// --- 2. DASHBOARD DE CALIDAD (FUGAS ABC) ---
function getDashboardCalidad_(filtros) {
  const config = getDbConfig_();
  const mapItems = {};
  const monthlyTrend = {};

  try {
    // ── Filtro de fecha ────────────────────────────────────────────────────────
    var dateWhere = '';
    if (filtros.anio && filtros.anio !== "") {
      dateWhere = " AND YEAR(d.MODIFICADO) = " + parseInt(filtros.anio);
      if (filtros.mes && filtros.mes !== "") {
        dateWhere += " AND MONTH(d.MODIFICADO) = " + (parseInt(filtros.mes) + 1);
      }
    } else {
      dateWhere = " AND d.MODIFICADO >= DATEADD(MONTH, -12, GETDATE())";
    }

    // ── Filtro de almacén (AlmacenID ≡ SucursalID en este sistema) ─────────────
    var almFilter = '';
    if (filtros.sucursal && String(filtros.sucursal).trim() !== "") {
      const rawSuc = String(filtros.sucursal).trim();
      if (rawSuc.includes(',')) {
        const ids = rawSuc.split(',').map(function(s){ return s.trim(); }).filter(function(s){ return s !== ''; });
        if (ids.length) almFilter = " AND d.AlmacenID IN (" + ids.join(',') + ")";
      } else {
        almFilter = " AND d.AlmacenID = " + parseInt(rawSuc);
      }
    }

    // ── Filtros de línea / clase (sobre el artículo maestro) ──────────────────
    const lineaFilter = filtros.linea ? " AND lin.Nombre = '" + filtros.linea.replace(/'/g, "''") + "'" : '';
    const claseFilter = filtros.clase ? " AND cls.Nombre = '" + filtros.clase.replace(/'/g, "''") + "'" : '';

    // ── Bloque SQL por BD — misma base que getReporteFugaABC_ ──────────────────
    // Usa TinvMovimientosDetalle + SQL_AJUSTES_MANUALES + COALESCE(MasterID, ArticuloID)
    function buildCalidadBlock(db) {
      return (
        "SELECT COALESCE(dep.MasterID, d.ArticuloID) AS ArticuloMaster, " +
          "CONVERT(varchar(7), d.MODIFICADO, 120) AS Mes, " +
          // Entradas de ajuste positivas; salidas de ajuste positivas → neto = Pos − Neg
          "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE 0 END) AS DiferenciaPos, " +
          "SUM(CASE WHEN cm.Accion <> 'Entrada' THEN d.Cantidad ELSE 0 END) AS DiferenciaNeg " +
        "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + db + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON d.ArticuloID = dep.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvArticulos art_f WITH (NOLOCK) ON COALESCE(dep.MasterID, d.ArticuloID) = art_f.ArticuloID " +
        "LEFT JOIN " + db + ".dbo.TinvLineas lin WITH (NOLOCK) ON art_f.LineaID = lin.LineaID " +
        "LEFT JOIN " + db + ".dbo.TinvClases cls WITH (NOLOCK) ON art_f.ClaseID = cls.ClaseID " +
        "WHERE d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") " +
          dateWhere + almFilter + lineaFilter + claseFilter + " " +
        "GROUP BY COALESCE(dep.MasterID, d.ArticuloID), CONVERT(varchar(7), d.MODIFICADO, 120) "
      );
    }

    const q =
      "WITH DifsPorMes AS ( " +
        buildCalidadBlock(config.dbDpe) +
        "UNION ALL " +
        buildCalidadBlock(config.dbSic) +
      "), " +
      "DifAgg AS ( " +
        "SELECT ArticuloMaster, Mes, " +
          "SUM(DiferenciaPos) AS DiferenciaPos, " +
          "SUM(DiferenciaNeg) AS DiferenciaNeg " +
        "FROM DifsPorMes GROUP BY ArticuloMaster, Mes " +
      ") " +
      "SELECT TOP 2000 " +
        "p.ArticuloMaster AS ArticuloID, " +
        "MAX(art.Nombre) AS Nombre, " +
        "MAX(ISNULL(lin.Nombre, 'SIN LINEA')) AS Linea, " +
        "MAX(ISNULL(cls.Nombre, 'SIN CLASE')) AS Clase, " +
        "p.Mes, " +
        "SUM(p.DiferenciaPos) AS DiferenciaPos, " +
        "SUM(p.DiferenciaNeg) AS DiferenciaNeg, " +
        // Costo maestro × Factor — idéntico a Fuga ABC
        "MAX(ISNULL(art_m.CostoUltimo, art.CostoUltimo) * ISNULL(dep.Factor, 1)) AS CostoUnit " +
      "FROM DifAgg p " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON p.ArticuloMaster = art.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID = lin.LineaID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cls WITH (NOLOCK) ON art.ClaseID = cls.ClaseID " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON p.ArticuloMaster = dep.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
      "GROUP BY p.ArticuloMaster, p.Mes";

    const rows = ejecutarConsultaSQL_(q);
    rows.forEach(function(row) {
      const id       = String(row['ArticuloID'] || '').trim();
      const dPos     = parseFloat(row['DiferenciaPos']) || 0;
      const dNeg     = parseFloat(row['DiferenciaNeg']) || 0;
      // Convención unificada con Fuga ABC: negativo = pérdida neta (más salidas que entradas)
      const neto     = dPos - dNeg;
      const costoUnit = parseFloat(row['CostoUnit']) || 0;
      const dinero   = neto * costoUnit;   // signado: negativo = costo de la pérdida

      // Mes: 'YYYY-MM' → 'YYYY-M' (sin cero) para compatibilidad con historiaBultos
      const mesStr = String(row['Mes'] || '');
      const parts  = mesStr.split('-');
      const keyMes = parseInt(parts[0]) + '-' + parseInt(parts[1]);

      if (!mapItems[id]) {
        mapItems[id] = {
          id: id,
          desc:  row['Nombre'] || '',
          linea: row['Linea']  || '',
          clase: row['Clase']  || '',
          totalDinero: 0,
          totalBultos: 0,
          historiaBultos: {},
          origen: 'HISTORICO'
        };
      }

      mapItems[id].totalDinero  += dinero;
      mapItems[id].totalBultos  += neto;
      mapItems[id].historiaBultos[keyMes] = (mapItems[id].historiaBultos[keyMes] || 0) + neto;
      monthlyTrend[keyMes] = (monthlyTrend[keyMes] || 0) + dinero;
    });
  } catch (e) {
    Logger.log("Error WS Dashboard Calidad: " + e.message);
  }

  // --- PARTE B: FUGAS VIVAS (Sheets) ---
  const esAnioActual = (!filtros.anio || String(filtros.anio) === String(new Date().getFullYear()));
  
  if (esAnioActual) {
      const ss = getWmsSheet_();
      const shH = ss.getSheetByName('WMS_Conteos_Header');
      const shD = ss.getSheetByName('WMS_Conteos_Detalle');
      
      if (shH && shD) {
          const dataH = shH.getDataRange().getValues();
          const activeTasks = new Set();
          
          const sucursalesFiltro = filtros.sucursal ? String(filtros.sucursal).split(',').map(s=>s.trim()) : [];

          for(let i=1; i<dataH.length; i++) {
              const row = dataH[i];
              if (!['Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Exportado ERP'].includes(row[5])) {
                  const sucRow = String(row[4]);
                  if (sucursalesFiltro.length === 0 || sucursalesFiltro.includes(sucRow)) {
                      activeTasks.add(String(row[0]).trim());
                  }
              }
          }

          const dataD = shD.getDataRange().getValues();
          const hoy = new Date();
          const keyMesActual = `${hoy.getFullYear()}-${hoy.getMonth() + 1}`;

          for(let i=1; i<dataD.length; i++) {
              const row = dataD[i];
              if (activeTasks.has(String(row[1]).trim())) {
                  const diffBultos = parseFloat(row[14]) || 0;
                  if (Math.abs(diffBultos) > 0.001) {
                      const costo = parseFloat(row[7]) || 0;
                      const impactoDinero = diffBultos * costo;
                      const artId = String(row[2]).replace(/'/g,'').trim();
                      
                      if (!mapItems[artId]) {
                          mapItems[artId] = {
                              id: artId,
                              desc: row[3] || 'Desconocido',
                              linea: 'ACTIVO',
                              clase: 'ACTIVO',
                              totalDinero: 0,
                              totalBultos: 0,
                              historiaBultos: {},
                              origen: 'ACTIVO'
                          };
                      }
                      mapItems[artId].totalDinero += impactoDinero;
                      mapItems[artId].totalBultos += diffBultos;
                      mapItems[artId].historiaBultos[keyMesActual] = (mapItems[artId].historiaBultos[keyMesActual] || 0) + diffBultos;
                      mapItems[artId].origen = 'ACTIVO';
                      monthlyTrend[keyMesActual] = (monthlyTrend[keyMesActual] || 0) + impactoDinero;
                  }
              }
          }
      }
  }

  const itemsSorted = Object.values(mapItems).sort((a,b) => Math.abs(b.totalDinero) - Math.abs(a.totalDinero));
  const totalValorAbs = itemsSorted.reduce((sum, i) => sum + Math.abs(i.totalDinero), 0);
  
  let acumulado = 0;
  const resumen = { A:0, B:0, C:0, D:0 };

  const itemsFinal = itemsSorted.map(i => {
      const valorAbs = Math.abs(i.totalDinero);
      acumulado += valorAbs;
      const pct = totalValorAbs > 0 ? (acumulado / totalValorAbs) : 0;
      
      let clase = 'C';
      if (pct <= 0.80) clase = 'A';
      else if (pct <= 0.95) clase = 'B';
      if (valorAbs < 100) clase = 'D';

      resumen[clase]++;

      const hoy = new Date();
      const getM = (offset) => {
          const d = new Date(hoy.getFullYear(), hoy.getMonth() - offset, 1);
          return i.historiaBultos[`${d.getFullYear()}-${d.getMonth() + 1}`] || 0;
      };

      return {
          articuloId: i.id,
          descripcion: i.desc,
          linea: i.linea,
          clase_prod: i.clase,
          clase_abc: clase,
          impactoDinero: i.totalDinero,
          impactoBultos: i.totalBultos,
          impActual: getM(0),
          impM1: getM(1),
          impM2: getM(2),
          impM3: getM(3),
          estado: i.origen
      };
  });

  return { items: itemsFinal, resumen: resumen, trend: monthlyTrend };
}

var KARDEX_FACTURAS_ANTES_DIAS = 30;      // las facturas se buscan desde 30 días antes de la ventana del Kárdex

/**
 * Para el margen del Kárdex (dirección, 01/12/2026): las líneas de factura del producto en la ventana, sumadas por
 * factura, de las dos empresas; y el factor del ITBIS.
 *   - Una venta puede facturarse con un código dependiente del producto (el kárdex la registra contra el principal):
 *     entran también esas líneas, convertidas a la unidad del principal con su factor.
 *   - Los dependientes y el ITBIS se leen aquí, en una consulta chica aparte. Medido contra el SIC el 01/12/2026: así el
 *     cruce de un año tarda 1 segundo; resolviéndolos dentro de la consulta grande, 40 segundos el de un mes.
 *   - El precio facturado lleva ITBIS: el costo se compara con ITBIS cuando el producto lo lleva, igual que en la
 *     Auditoría de Facturación y en el Expediente.
 * Devuelve { sql, fImp }. Si no se pueden leer los dependientes, sql es una tabla vacía: las ventas salen «sin dato»
 * antes que con un margen mal calculado.
 */
function _kardexFacturas_(skuSafe, fIni, config) {
  var VACIA = "SELECT '' AS Emp, 0 AS SucursalID, 0 AS FacturaID, CAST(NULL AS float) AS Neto, CAST(NULL AS float) AS Cantidad WHERE 1 = 0";
  var deps = [], itbis = false, leido = false;
  try {
    var filas = ejecutarConsultaSQL_(
      "SELECT '' AS Art, 1 AS Factor, MAX(CAST(a.Itbis AS int)) AS Itbis FROM " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) WHERE a.ArticuloID = '" + skuSafe + "' " +
      "UNION ALL SELECT RTRIM(d.ArticuloID) AS Art, d.Factor AS Factor, NULL AS Itbis FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes d WITH (NOLOCK) WHERE d.MasterID = '" + skuSafe + "'") || [];
    filas.forEach(function (r) {
      var art = String(r.Art == null ? '' : r.Art).replace(/[^A-Za-z0-9_.-]/g, ''), f = parseFloat(r.Factor);
      if (!art) { itbis = String(r.Itbis) === '1'; leido = true; return; }
      if (f > 0 && art !== skuSafe) deps.push({ art: art, factor: f });
    });
  } catch (e) { leido = false; }
  if (!leido) return { sql: VACIA, fImp: '1.0' };
  var lista = ["'" + skuSafe + "'"].concat(deps.map(function (d) { return "'" + d.art + "'"; })).join(',');
  var factor = deps.length ? 'CASE x.ArticuloID ' + deps.map(function (d) { return "WHEN '" + d.art + "' THEN " + d.factor.toFixed(8); }).join(' ') + ' ELSE 1 END' : '1';
  var bloque = function (emp, base) {
    return "SELECT '" + emp + "' AS Emp, x.SucursalID, x.FacturaID, SUM(x.Neto) AS Neto, SUM(x.Cantidad * " + factor + ") AS Cantidad " +
      "FROM " + base + ".dbo.TvenFacturas f WITH (NOLOCK) " +
      "JOIN " + base + ".dbo.TvenFacturasDetalle x WITH (NOLOCK) ON x.FacturaID = f.FacturaID AND x.SucursalID = f.SucursalID " +
      "WHERE f.Fecha >= DATEADD(day, -" + KARDEX_FACTURAS_ANTES_DIAS + ", CONVERT(DATETIME, '" + fIni + " 00:00:00', 120)) AND x.ArticuloID IN (" + lista + ") " +
      "GROUP BY x.SucursalID, x.FacturaID";
  };
  return { sql: bloque('DPE', config.dbDpe) + ' UNION ALL ' + bloque('OPT', config.dbSic), fImp: itbis ? '1.18' : '1.0' };
}

// --- 3. KARDEX PRODUCTO (AUDITORÍA AVANZADA + RESÚMENES) ---
function getReporteKardex_(sku, sucursal, fechaInicio, fechaFin) {
  // Fase 0 (26/11/2026): por getReporteSeguro llega un solo objeto {sku, suc, ini, fin}; el servidor la sigue llamando con los cuatro datos.
  if (sku && typeof sku === 'object') { fechaFin = sku.fin; fechaInicio = sku.ini; sucursal = sku.suc; sku = sku.sku; }
  const config = getDbConfig_();

  const skuSafe = String(sku).replace(/['";]/g, '').trim();
  const sucSafe = parseInt(sucursal) || 101;
  
  const hoy = new Date();
  const fFin = fechaFin ? String(fechaFin) : formatDateISO_(hoy).split(' ')[0];
  
  let fIni = "";
  if (fechaInicio) {
      fIni = String(fechaInicio);
  } else {
      const pasado = new Date();
      pasado.setDate(pasado.getDate() - 30);
      fIni = formatDateISO_(pasado).split(' ')[0];
  }

  try {
    // PASO A: SALDO INICIAL — UNION Edison2020 + Optimar (excluye docs cancelados/anulados)
    const qSaldo =
      "WITH MovimientosBase AS ( " +
        "SELECT d.Cantidad, d.ClaseMovimientoID, m.DocumentoID " +
        "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "INNER JOIN " + config.dbDpe + ".dbo.TinvMovimientos m WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID " +
        "WHERE d.ArticuloID = '" + skuSafe + "' AND d.AlmacenID = " + sucSafe + " " +
        "AND d.MODIFICADO < CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND m.DocumentoID IS NOT NULL " +
        "UNION ALL " +
        "SELECT d.Cantidad, d.ClaseMovimientoID, m.DocumentoID " +
        "FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "INNER JOIN " + config.dbSic + ".dbo.TinvMovimientos m WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID " +
        "WHERE d.ArticuloID = '" + skuSafe + "' AND d.AlmacenID = " + sucSafe + " " +
        "AND d.MODIFICADO < CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND m.DocumentoID IS NOT NULL " +
      "), " +
      "MovimientosConEstado AS ( " +
        "SELECT mb.Cantidad, mb.ClaseMovimientoID, " +
        "COALESCE(" +
          "CASE WHEN mb.ClaseMovimientoID = 6 THEN f.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID = 2 THEN r.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID = 3 THEN dev.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID IN (5, 10) THEN dsp.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID = 1 THEN trx.Estado END, " +
          "'V') AS EstadoDocumento " +
        // El documento se compara convirtiendo la REFERENCIA a numero, no la clave a texto:
        // CAST(clave AS VARCHAR) anulaba el indice de las cinco tablas (claves int) y la
        // consulta recorria facturas, recepciones, devoluciones, despachos y transacciones
        // enteras: mas de 110 s y el HTTP 524 de Cloudflare del 09/10/2026; asi, 1 s.
        // TRY_CAST deja NULL la referencia que no es numero, igual que antes: no cruza y queda 'V'.
        "FROM MovimientosBase mb " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TvenFacturas f WITH (NOLOCK) ON TRY_CAST(mb.DocumentoID AS bigint) = f.FacturaID AND mb.ClaseMovimientoID = 6 " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TsupRecepcionMercancias r WITH (NOLOCK) ON TRY_CAST(mb.DocumentoID AS bigint) = r.RecepcionID AND mb.ClaseMovimientoID = 2 " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TvenDevoluciones dev WITH (NOLOCK) ON TRY_CAST(mb.DocumentoID AS bigint) = dev.DevolucionID AND mb.ClaseMovimientoID = 3 " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvDespachoMercancias dsp WITH (NOLOCK) ON TRY_CAST(mb.DocumentoID AS bigint) = dsp.DespachoID AND mb.ClaseMovimientoID IN (5, 10) " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvTransacciones trx WITH (NOLOCK) ON TRY_CAST(mb.DocumentoID AS bigint) = trx.TransaccionID AND mb.ClaseMovimientoID = 1 " +
      ") " +
      "SELECT SUM(CASE WHEN cm.Accion = 'Entrada' THEN u.Cantidad ELSE (u.Cantidad * -1) END) AS SaldoInicial " +
      "FROM MovimientosConEstado u " +
      "JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON u.ClaseMovimientoID = cm.ClaseMovimientoID " +
      "WHERE u.EstadoDocumento NOT IN ('C', 'N', 'Anulado', 'Cancelado')";

    const rowsSaldo = ejecutarConsultaSQL_(qSaldo);
    let saldoInicial = 0;
    if (rowsSaldo.length > 0) {
        saldoInicial = parseFloat(rowsSaldo[0]['SaldoInicial']) || 0;
    }

    // PASO B: MOVIMIENTOS — UNION Edison2020 + Optimar + AUDITORÍA INTELIGENTE
    // Incluye: CostoUltimo para cálculo de margen, AuditVentas (margen facturación),
    // AuditTraslado (confirmación recepción por semana ISO para cls 27-30)
    // El margen de cada venta: su factura, por sucursal + número de factura (ver _kardexFacturas_).
    const fx = _kardexFacturas_(skuSafe, fIni, config);
    const costoImp = "(u.Costo * " + fx.fImp + ")";
    const qMovs =
      "WITH MovimientosBase AS ( " +
        "SELECT d.MovimientoID, d.MODIFICADO, d.ClaseMovimientoID, d.Cantidad, d.CostoUltimo AS Costo, " +
          "m.DocumentoID AS Referencia, d.Referencia AS Observacion, m.SucursalID AS SucDoc, 'DPE' AS Emp " +
        "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "INNER JOIN " + config.dbDpe + ".dbo.TinvMovimientos m WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID " +
        "WHERE d.ArticuloID = '" + skuSafe + "' AND d.AlmacenID = " + sucSafe + " " +
        "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
        "AND m.DocumentoID IS NOT NULL " +
        "UNION ALL " +
        "SELECT d.MovimientoID, d.MODIFICADO, d.ClaseMovimientoID, d.Cantidad, d.CostoUltimo AS Costo, " +
          "m.DocumentoID AS Referencia, d.Referencia AS Observacion, m.SucursalID AS SucDoc, 'OPT' AS Emp " +
        "FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "INNER JOIN " + config.dbSic + ".dbo.TinvMovimientos m WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID " +
        "WHERE d.ArticuloID = '" + skuSafe + "' AND d.AlmacenID = " + sucSafe + " " +
        "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fIni + " 00:00:00', 120) " +
        "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fFin + " 23:59:59', 120) " +
        "AND m.DocumentoID IS NOT NULL " +
      "), " +
      "MovimientosConEstado AS ( " +
        "SELECT mb.*, " +
        "COALESCE(" +
          "CASE WHEN mb.ClaseMovimientoID = 6 THEN f.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID = 2 THEN r.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID = 3 THEN dev.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID IN (5,10,13,27,28,29,30) THEN dsp.Estado END, " +
          "CASE WHEN mb.ClaseMovimientoID = 1 THEN trx.Estado END, " +
          "'V') AS EstadoDocumento " +
        // Misma regla que en el saldo: la referencia a numero, la clave intacta (ver arriba).
        "FROM MovimientosBase mb " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TvenFacturas f WITH (NOLOCK) ON TRY_CAST(mb.Referencia AS bigint) = f.FacturaID AND mb.ClaseMovimientoID = 6 " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TsupRecepcionMercancias r WITH (NOLOCK) ON TRY_CAST(mb.Referencia AS bigint) = r.RecepcionID AND mb.ClaseMovimientoID = 2 " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TvenDevoluciones dev WITH (NOLOCK) ON TRY_CAST(mb.Referencia AS bigint) = dev.DevolucionID AND mb.ClaseMovimientoID = 3 " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvDespachoMercancias dsp WITH (NOLOCK) ON TRY_CAST(mb.Referencia AS bigint) = dsp.DespachoID AND mb.ClaseMovimientoID IN (5,10,13,27,28,29,30) " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvTransacciones trx WITH (NOLOCK) ON TRY_CAST(mb.Referencia AS bigint) = trx.TransaccionID AND mb.ClaseMovimientoID = 1 " +
      ") " +
      "SELECT u.MovimientoID, CONVERT(varchar(19), u.MODIFICADO, 120) AS Fecha, cm.ClaseMovimientoID, " +
        "cm.Nombre AS TipoMovimiento, cm.Accion AS Accion, " +
        "u.Referencia, u.Observacion, u.Cantidad, u.Costo, 'Sistema' AS UsuarioID, " +

        // --- AUDITORÍA 1: VENTAS — Margen de facturación ---
        "CASE WHEN u.ClaseMovimientoID = 6 THEN " +
          "CASE " +
            "WHEN vd.Neto IS NULL OR ISNULL(vd.Cantidad,0) <= 0 OR ISNULL(u.Costo,0) <= 0 THEN 'SIN_DATO' " +
            "WHEN ((vd.Neto / vd.Cantidad) - " + costoImp + ") / " + costoImp + " * 100 >= 100 THEN 'ALERTA_ROJO' " +
            "WHEN ((vd.Neto / vd.Cantidad) - " + costoImp + ") / " + costoImp + " * 100 <= 0   THEN 'ALERTA_NARANJA' " +
            "ELSE 'NORMAL' END " +
        "ELSE 'N/A' END AS AuditVentas, " +

        "CASE WHEN u.ClaseMovimientoID = 6 AND vd.Neto IS NOT NULL AND ISNULL(vd.Cantidad,0) > 0 AND ISNULL(u.Costo,0) > 0 " +
          "THEN ROUND(((vd.Neto / vd.Cantidad) - " + costoImp + ") / " + costoImp + " * 100, 1) " +
          "ELSE NULL END AS MargenPct, " +

        // --- AUDITORÍA 2: TRASLADOS 27-30 — Confirmación por semana ISO ---
        // Sucursales 101/102 no tienen DocumentoID vinculado; se verifica si existe el movimiento
        // complementario (27↔28, 29↔30) para el mismo ArticuloID en la misma semana ISO del año.
        "CASE WHEN u.ClaseMovimientoID IN (27,28,29,30) THEN " +
          "CASE WHEN EXISTS ( " +
            "SELECT 1 FROM ( " +
              "SELECT dm.MovimientoID FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle dm WITH(NOLOCK) " +
              "WHERE dm.ArticuloID = '" + skuSafe + "' " +
              "AND dm.ClaseMovimientoID = CASE u.ClaseMovimientoID WHEN 27 THEN 28 WHEN 28 THEN 27 WHEN 29 THEN 30 WHEN 30 THEN 29 END " +
              "AND DATEPART(ISO_WEEK, dm.MODIFICADO) = DATEPART(ISO_WEEK, u.MODIFICADO) " +
              "AND YEAR(dm.MODIFICADO) = YEAR(u.MODIFICADO) " +
              "UNION ALL " +
              "SELECT dm.MovimientoID FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle dm WITH(NOLOCK) " +
              "WHERE dm.ArticuloID = '" + skuSafe + "' " +
              "AND dm.ClaseMovimientoID = CASE u.ClaseMovimientoID WHEN 27 THEN 28 WHEN 28 THEN 27 WHEN 29 THEN 30 WHEN 30 THEN 29 END " +
              "AND DATEPART(ISO_WEEK, dm.MODIFICADO) = DATEPART(ISO_WEEK, u.MODIFICADO) " +
              "AND YEAR(dm.MODIFICADO) = YEAR(u.MODIFICADO) " +
            ") AS paired " +
          ") THEN 'RECIBIDO' ELSE 'PENDIENTE' END " +
        "ELSE 'N/A' END AS AuditTraslado " +

      "FROM MovimientosConEstado u " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON u.ClaseMovimientoID = cm.ClaseMovimientoID " +
      // El cruce de la venta con su factura (01/12/2026). El movimiento de una venta lleva por documento la sucursal
      // (3 cifras) seguida del número de factura. Hasta ese día se comparaba con el «DocumentoID» de la factura, que es
      // otro número (12 cifras contra 11): no cruzaba ninguna y todas las ventas salían «sin dato». Medido contra el SIC:
      // de 8,349 ventas de 90 días, las 8,349 dan con su factura por sucursal + número.
      // vd trae una fila por factura (ya sumada): el cruce no puede repetir un movimiento.
      "LEFT JOIN (" + fx.sql + ") vd " +
        "ON u.ClaseMovimientoID = 6 AND vd.Emp = u.Emp AND vd.SucursalID = u.SucDoc " +
        "AND vd.FacturaID = TRY_CAST(SUBSTRING(CAST(u.Referencia AS varchar(40)), LEN(CAST(u.SucDoc AS varchar(10))) + 1, 40) AS int) " +
      "WHERE u.EstadoDocumento NOT IN ('C', 'N', 'Anulado', 'Cancelado') " +
      "ORDER BY u.MovimientoID ASC";

    const rowsMovs = ejecutarConsultaSQL_(qMovs);

    const movs = [];
    const resumenOps = {};

    let saldoAcumulado = saldoInicial;
    let totalEntradasPeriodo = 0;
    let totalSalidasPeriodo = 0;

    rowsMovs.forEach(function(row) {
      const accion = row['Accion'] || '';
      const cant = parseFloat(row['Cantidad']) || 0;
      const claseId = parseInt(row['ClaseMovimientoID']) || 0;
      const tipoMov = row['TipoMovimiento'] || 'Otro';

      var entrada = 0;
      var salida = 0;

      if (accion === 'Entrada') {
          entrada = cant;
          saldoAcumulado += cant;
          totalEntradasPeriodo += cant;
      } else {
          salida = cant;
          saldoAcumulado -= cant;
          totalSalidasPeriodo += cant;
      }

      if (!resumenOps[tipoMov]) {
          resumenOps[tipoMov] = { tipo: tipoMov, entradas: 0, salidas: 0, neto: 0 };
      }
      resumenOps[tipoMov].entradas += entrada;
      resumenOps[tipoMov].salidas += salida;
      resumenOps[tipoMov].neto += (entrada - salida);

      var tipoStd = 'OTRO';
      var tipoDesc = tipoMov;

      if (claseId === 2) {
          tipoStd = 'COMPRA';
          tipoDesc = 'COMPRA (AUDITAR)';
      } else if (claseId === 6) {
          // La clase 6 es la venta, se llame como se llame en el SIC (salía «OTRO»: su nombre no trae «Venta» ni «Factura»).
          tipoStd = 'VENTA';
      } else if (tipoDesc.includes('Ajuste') || tipoDesc.includes('Físico')) {
          tipoStd = 'AJUSTE';
      } else if (tipoDesc.includes('Venta') || tipoDesc.includes('Factura')) {
          tipoStd = 'VENTA';
      }

      // Campos de auditoría
      const auditVentas   = row['AuditVentas']   || 'N/A';
      const margenPct     = (row['MargenPct'] !== null && row['MargenPct'] !== undefined && row['MargenPct'] !== '')
                              ? parseFloat(row['MargenPct']) : null;
      const auditTraslado = row['AuditTraslado'] || 'N/A';

      movs.push({
        id: row['MovimientoID'] || '',
        fecha: row['Fecha'] || '',
        tipo: tipoStd,
        tipoDesc: tipoDesc,
        claseId: claseId,
        referencia: row['Referencia'] || '',
        observacion: row['Observacion'] || '',
        entrada: entrada,
        salida: salida,
        saldo: saldoAcumulado,
        usuario: row['UsuarioID'] || '',
        // Auditoría
        auditVentas:   auditVentas,
        margenPct:     margenPct,
        auditTraslado: auditTraslado
      });
    });

    const listaResumen = Object.values(resumenOps).sort(function(a, b) { return Math.abs(b.neto) - Math.abs(a.neto); });

    return {
        saldoInicial: saldoInicial,
        movimientos: movs,
        resumenOperaciones: listaResumen,
        totales: { entradas: totalEntradasPeriodo, salidas: totalSalidasPeriodo },
        rango: { inicio: fIni, fin: fFin },
        sku: skuSafe,
        sucursal: SUCURSAL_MAP[sucSafe] || sucSafe
    };

  } catch (e) { throw new Error("Error WS Kardex: " + e.message); }
}

// --- 4. BUSCADOR SQL (FILTRO MASTER) ---
function buscarProductosSQL_(texto) {
  if (!texto || texto.length < 3) return [];
  const config = getDbConfig_();
  try {
    const cleanTxt = texto.replace(/['";]/g, '');

    const q =
      "SELECT TOP 20 a.ArticuloID, a.Nombre " +
      "FROM " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) d ON a.ArticuloID = d.ArticuloID " +
      "WHERE a.Activo = 1 " +
        "AND (d.MasterID IS NULL OR d.MasterID = a.ArticuloID) " +
        "AND (a.ArticuloID LIKE '%" + cleanTxt + "%' OR a.Nombre LIKE '%" + cleanTxt + "%') " +
      "ORDER BY a.Nombre";

    const rows = ejecutarConsultaSQL_(q);
    return rows.map(function(row) {
      return { id: row['ArticuloID'] || '', nombre: row['Nombre'] || '' };
    });
  } catch (e) { return []; }
}

// --- 5. EXPORTAR PDF POR CORREO ---
function enviarKardexPDF_(dataReporte, emailDestino) {
  try {
    const template = HtmlService.createTemplateFromFile('PDF_Template_Kardex');
    template.data = dataReporte;
    
    const htmlBody = template.evaluate().getContent();
    const blob = Utilities.newBlob(htmlBody, "text/html", "Kardex.html");
    const pdf = blob.getAs("application/pdf").setName(`Kardex_${dataReporte.sku}_${dataReporte.rango.fin}.pdf`);
    
    MailApp.sendEmail({
      to: emailDestino,
      subject: `📄 Reporte Kardex: ${dataReporte.sku}`,
      body: "Adjunto encontrará el reporte de movimientos solicitado.",
      attachments: [pdf]
    });
    
    return { success: true, msg: "PDF enviado a " + emailDestino };
  } catch (e) {
    Logger.log(e);
    return { success: false, msg: "Error generando PDF: " + e.message };
  }
}

// --- HELPERS ---
function formatDateISO_(date) {
  if (!date) return '';
  return Utilities.formatDate(date, Session.getScriptTimeZone(), "yyyy-MM-dd HH:mm:ss");
}

function getWeekNumber_(d) {
    d = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay()||7));
    var yearStart = new Date(Date.UTC(d.getUTCFullYear(),0,1));
    return Math.ceil((((d - yearStart) / 86400000) + 1)/7);
}

function getNombreUsuarioLocal_(uid) {
  try {
    const ss = getWmsSheet_();
    const sh = ss.getSheetByName('WMS_Usuarios');
    const data = sh.getDataRange().getValues();
    const r = data.find(x => String(x[0]).toUpperCase() === String(uid).toUpperCase());
    return r ? r[1] : uid;
  } catch(e) { return uid; }
}

/**
 * ============================================================================
 * PRUEBA UNITARIA: Controller_Monitor
 * ============================================================================
 */
function TEST_Controller_Monitor_() {
  Logger.log("=== INICIANDO PRUEBA DE CONTROLLER_MONITOR ===");
  try {
    Logger.log("Probando BuscarProductosSQL (Texto: 'BOMBILLO')...");
    const prods = buscarProductosSQL_("BOMBILLO");
    Logger.log("✅ Productos obtenidos: " + prods.length);

    // Pruebas recomendadas por el usuario
    const testSkus = ["002001010016", "002026010004"];
    
    testSkus.forEach(skuTest => {
        Logger.log(`\nProbando Reporte Kardex para el producto recomendado ${skuTest} (Últimos 30 días, Sucursal 101)...`);
        
        const fechaHoy = new Date();
        const pasado = new Date();
        pasado.setDate(pasado.getDate() - 30);
        
        const fIni = Utilities.formatDate(pasado, Session.getScriptTimeZone(), "yyyy-MM-dd");
        const fFin = Utilities.formatDate(fechaHoy, Session.getScriptTimeZone(), "yyyy-MM-dd");

        const kardex = getReporteKardex_(skuTest, "101", fIni, fFin);
        Logger.log("✅ Kardex obtenido exitosamente.");
        Logger.log("📊 Saldo Inicial: " + kardex.saldoInicial);
        Logger.log("📊 Total Movimientos: " + kardex.movimientos.length);
        
        if(kardex.movimientos.length > 0) {
          Logger.log("📦 Muestra Movimiento: " + JSON.stringify(kardex.movimientos[0]));
        } else {
          Logger.log("⚠️ No se encontraron movimientos en este periodo para este SKU.");
        }
    });

    Logger.log("=== PRUEBA FINALIZADA CON ÉXITO ===");
  } catch (error) {
    Logger.log("❌ ERROR DURANTE LA PRUEBA:");
    Logger.log(error.message);
  }
}

// ── Las puertas del Monitor (Fase 0, tanda 2, C7; 30/11/2026) ────────────────────────────────────────────────────────
// Piden la sesión (el token lo pone el envoltorio del navegador, de primero) y llaman a su trabajo, que termina en «_».
// Los disparadores y las otras funciones del servidor llaman a los trabajos, no a estas puertas.

function getTrazabilidadJerarquica(token, filtros) {
  _sesion_(token);
  return getTrazabilidadJerarquica_(filtros);
}

/**
 * Fase 0, tanda 2, bloque F (decisión de la dirección del 26/11/2026): el % de margen de una venta cuenta como un monto.
 * A quien no ve montos no le llega ese % ni su alerta (margen de más, venta bajo el costo, margen normal): cada movimiento
 * del Kárdex sale como uno sin auditoría de ventas, y la respuesta lo dice (sinMargen) para que la pantalla tampoco ponga
 * esas dos columnas en el Excel. La auditoría de los traslados no es un monto: se queda.
 * La llama _stripMoney_ (Controller_Reportes.js), que es por donde pasa todo reporte de quien no ve montos.
 */
function _kardexSinMargen_(kardex) {
  if (!kardex || !Array.isArray(kardex.movimientos)) return kardex;
  kardex.movimientos.forEach(function (m) { if (m && typeof m === 'object') { m.auditVentas = 'N/A'; m.margenPct = null; } });
  kardex.sinMargen = true;
  return kardex;
}

function getDashboardCalidad(token, filtros) {
  const s = _sesion_(token);
  return _calidadSinMontos_(getDashboardCalidad_(filtros), s);
}

/**
 * Decisión de la dirección del 01/12/2026: el dinero del tablero «Calidad» no viaja a quien no ve montos: ni el impacto en
 * RD$ de cada producto ni los RD$ por mes de la gráfica. La respuesta lo dice (sinMontos) para que la pantalla no ponga la
 * gráfica ni el resumen en RD$. Las unidades llegan igual, y la letra ABC también: es una clase, de ella no sale el monto.
 * La lista viaja en el orden que el servidor le dio con el dinero.
 */
function _calidadSinMontos_(res, sesion) {
  if (!res || typeof res !== 'object' || (sesion && sesion.moneda === true)) return res;
  if (Array.isArray(res.items)) res.items.forEach(function (i) { if (i && typeof i === 'object') delete i.impactoDinero; });
  res.trend = {};
  res.sinMontos = true;
  return res;
}

function buscarProductosSQL(token, texto) {
  _sesion_(token);
  return buscarProductosSQL_(texto);
}

function enviarKardexPDF(token, dataReporte, emailDestino) {
  _sesion_(token);
  return enviarKardexPDF_(dataReporte, emailDestino);
}
