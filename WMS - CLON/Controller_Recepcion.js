/**
 * ============================================================================
 * WMS UNIFIED V16.6 - CONTROLADOR DE RECEPCIÓN (Controller_Recepcion.gs)
 * ============================================================================
 * Responsabilidad: Gestión de Órdenes de Compra (OC) y Traslados Entrantes.
 * MIGRACIÓN API SOAP: 100% integrado.
 * BLINDAJE SQL: 
 * - Se inyectó WITH (NOLOCK) exhaustivo.
 * - Se corrigió el casteo de ProveedorID a INT para prevenir errores 500
 * por fallos de conversión de tipos en SQL Server.
 */

/**
 * ----------------------------------------------------------------------------
 * 1. DISPATCHER PRINCIPAL (OCs vs TRASLADOS)
 * ----------------------------------------------------------------------------
 */

// ── Las puertas de «Recepción» (Fase 0, tanda 2, C4; 26/11/2026) ─────────────────────────────────────────────────────
// Cada una pide la sesión (el token lo pone el envoltorio del navegador, de primero) y llama a su trabajo, que termina
// en «_». Crear la recepción comprueba además que el almacén sea de la persona, e ignora el usuario que mandaba la página.

function getOrdenesPendientes(token, idOrigen, sucursalDestino) {
  _sesion_(token);
  return getOrdenesPendientes_(idOrigen, sucursalDestino);
}

function getSucursalesVirtuales(token) {
  _sesion_(token);
  return getSucursalesVirtuales_();
}

function getProductosProveedor(token, proveedorId) {
  _sesion_(token);
  return getProductosProveedor_(proveedorId);
}

function crearTareaRecepcion(token, items, provNombre, suc, usuarioIgnorado) {
  const s = _sesion_(token, '', suc);
  return crearTareaRecepcion_(items, provNombre, suc, s.id);
}

function enviarReporteTransito(token, sucursalId, emailOpcional) {
  _sesion_(token);
  return enviarReporteTransito_(sucursalId, emailOpcional);
}

function getOrdenesPendientes_(idOrigen, sucursalDestino) {
  const idClean = String(idOrigen).trim().toUpperCase();
  
  // Lista de IDs de sucursales conocidas
  const sucursales = ['101', '102', '202', '203', '301'];
  
  // A. Si el ID seleccionado es una sucursal, buscamos TRASLADOS (DESPACHOS)
  if (sucursales.includes(idClean) || idClean.startsWith('SUCURSAL')) {
      const sucOrigen = idClean.replace('SUCURSAL', '').trim();
      return getTrasladosEntrantes_(sucursalDestino, sucOrigen); 
  }
  
  // B. Si no, buscamos ÓRDENES DE COMPRA
  return getOrdenesCompraSQL_(idClean, sucursalDestino);
}

/**
 * ----------------------------------------------------------------------------
 * 2. LÓGICA DE TRASLADOS (DESPACHOS)
 * ----------------------------------------------------------------------------
 */

function getTrasladosEntrantes_(sucursalDestino, sucursalOrigenFiltro) {
  const config = getDbConfig_();

  try {
    const sucDestinoSafe = parseInt(sucursalDestino) || 0;
    const sucOrigenSafe = parseInt(sucursalOrigenFiltro) || 0;

    const q =
      "WITH DatosUnificados AS ( " +
        "SELECT 'Edison2020' AS OrigenDB, c.DespachoID, c.Fecha, c.AlmacenDestinoID, c.AlmacenAcopioID, c.Observacion, c.Recibida, d.ArticuloID, d.Cantidad AS CantidadDespachada " +
        "FROM " + config.dbDpe + ".dbo.TinvDespachoMercanciasDetalle d WITH (NOLOCK) " +
        "INNER JOIN " + config.dbDpe + ".dbo.TinvDespachoMercancias c WITH (NOLOCK) ON d.DespachoID = c.DespachoID " +
        "WHERE c.Estado <> 'Anulada' " +
        "UNION ALL " +
        "SELECT 'Optimar' AS OrigenDB, c.DespachoID, c.Fecha, c.AlmacenDestinoID, c.AlmacenAcopioID, c.Observacion, c.Recibida, d.ArticuloID, d.Cantidad AS CantidadDespachada " +
        "FROM " + config.dbSic + ".dbo.TinvDespachoMercanciasDetalle d WITH (NOLOCK) " +
        "INNER JOIN " + config.dbSic + ".dbo.TinvDespachoMercancias c WITH (NOLOCK) ON d.DespachoID = c.DespachoID " +
        "WHERE c.Estado <> 'Anulada' " +
      ") " +
      "SELECT u.DespachoID, CAST(u.Fecha AS DATE) AS Fecha, u.ArticuloID, a.Nombre AS Descripcion, u.CantidadDespachada AS Pendiente, u.Observacion " +
      "FROM DatosUnificados u " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) ON u.ArticuloID = a.ArticuloID " +
      "WHERE u.AlmacenDestinoID = " + sucDestinoSafe + " " +
        "AND u.AlmacenAcopioID = " + sucOrigenSafe + " " +
        "AND ISNULL(u.Recibida, 0) = 0 " +
        "AND u.Fecha >= DATEADD(day, -60, GETDATE()) " +
      "ORDER BY u.Fecha DESC";

    const rows = ejecutarConsultaSQL_(q);
    return rows.map(function(row) {
      var fechaStr = row['Fecha'] || '';
      if (fechaStr) fechaStr = String(fechaStr).split(' ')[0];

      return {
        ordenId: String(row['DespachoID'] || ''),
        articuloId: String(row['ArticuloID'] || '').trim(),
        pendiente: parseFloat(row['Pendiente']) || 0,
        descripcion: row['Descripcion'] || 'Sin Descripción',
        referencia: row['Observacion'] || 'Despacho Interno',
        fecha: fechaStr,
        tipo: 'TRASLADO'
      };
    });

  } catch (e) {
    Logger.log("Error WS Traslados (Despacho): " + e.message);
    throw new Error("Error consultando despachos: " + e.message);
  }
}

/**
 * ----------------------------------------------------------------------------
 * 3. LÓGICA DE COMPRAS
 * ----------------------------------------------------------------------------
 */

function getOrdenesCompraSQL_(pid, suc) {
  const config = getDbConfig_();

  try {
    // BLINDAJE: El ID del proveedor en SQL es un INT, no un VARCHAR. 
    // Lo parseamos a entero para no enviar comillas en la consulta.
    const provSafe = parseInt(pid) || 0;
    const sucSafe = parseInt(suc) || 0;

    const q =
      "WITH OrdenesConEstatus AS ( " +
        "SELECT OrderDet.OrdenID, Orders.ProveedorID, OrderDet.SucursalID, " +
          "CAST(OrderDet.FechaInicio AS DATE) AS FechaOrden, OrderDet.ArticuloID, " +
          "Inventory.Nombre AS NombreArticulo, OrderDet.Cantidad AS CantidadOrden, " +
          "ISNULL(( " +
            "SELECT SUM(TRD.Cantidad) FROM " + config.dbDpe + ".dbo.TsupRecepcionMercanciasDetalle TRD WITH (NOLOCK) " +
            "JOIN " + config.dbDpe + ".dbo.TsupRecepcionMercancias TRM WITH (NOLOCK) ON TRD.RecepcionID = TRM.RecepcionID " +
            "WHERE TRM.OrdenID = OrderDet.OrdenID AND TRD.ArticuloID = OrderDet.ArticuloID " +
          "), 0) AS TotalRecibido, Orders.ReferenciaID " +
        "FROM " + config.dbDpe + ".dbo.TsupOrdenesComprasDetalle AS OrderDet WITH (NOLOCK) " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos AS Inventory WITH (NOLOCK) ON OrderDet.ArticuloID = Inventory.ArticuloID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TsupOrdenesCompras AS Orders WITH (NOLOCK) ON OrderDet.OrdenID = Orders.OrdenID " +
        "WHERE CAST(OrderDet.FechaInicio AS DATE) > DATEADD(day, -31, GETDATE()) " +
      ") " +
      "SELECT OrdenID, ArticuloID, (CantidadOrden - TotalRecibido) AS Pendiente, NombreArticulo, ReferenciaID, FechaOrden " +
      "FROM OrdenesConEstatus " +
      "WHERE (CantidadOrden - TotalRecibido) > 0.01 " +
        "AND ProveedorID = " + provSafe + " " + // Sin comillas
        "AND SucursalID = " + sucSafe + " " +
      "ORDER BY FechaOrden DESC";

    const rows = ejecutarConsultaSQL_(q);
    return rows.map(function(row) {
      var fechaStr = row['FechaOrden'] || '';
      if (fechaStr) fechaStr = String(fechaStr).split(' ')[0];

      return {
        ordenId: row['OrdenID'] || '',
        articuloId: row['ArticuloID'] || '',
        pendiente: parseFloat(row['Pendiente']) || 0,
        descripcion: row['NombreArticulo'] || '',
        referencia: row['ReferenciaID'] || '',
        fecha: fechaStr,
        tipo: 'PO'
      };
    });

  } catch (e) {
    Logger.log("Error WS OCs: " + e.message);
    throw new Error("Error consultando OCs: " + e.message);
  }
}

/**
 * Helper para el Frontend: Retorna Sucursales formateadas como Proveedores.
 */
function getSucursalesVirtuales_() {
    return [
        { id: '101', nombre: '🏢 SUCURSAL 101 - DPE PRINCIPAL' },
        { id: '102', nombre: '🏢 SUCURSAL 102 - OPTIMAR' },
        { id: '202', nombre: '🏢 SUCURSAL 202 - SAN CRISTÓBAL' },
        { id: '203', nombre: '🏢 SUCURSAL 203 - RANCHEROS' },
        { id: '301', nombre: '🏢 SUCURSAL 301 - PROYECTOS' }
    ];
}

/**
 * ----------------------------------------------------------------------------
 * 4. FUNCIONES AUXILIARES Y REPORTES LEGACY
 * ----------------------------------------------------------------------------
 */

/**
 * Productos de un proveedor.
 * V17: usa el catálogo EN VIVO (Controller_Maestros) en lugar del snapshot de
 * la hoja, así un artículo recién dado de alta en SIC ya se puede recepcionar.
 * Sin tope de resultados.
 */
function getProductosProveedor_(proveedorId) {
  if (['101','102','202','203','301'].includes(String(proveedorId))) return [];

  const targetProv = String(proveedorId).trim();
  if (!targetProv) return [];

  const cat = getCatalogoProductos_(false);

  return (cat.items || [])
    .filter(p => p.activo && p.esMaster && String(p.proveedorId).trim() === targetProv)
    .map(p => ({
      articuloId:  p.articuloId,
      descripcion: p.descripcion,
      umb:         p.umb,
      linea:       p.linea,
      clase:       p.clase
    }));
}

function crearTareaRecepcion_(items, provNombre, suc, uid) {
  const referencia = "REC - " + provNombre + " - " + Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "dd/MM");
  if (typeof crearTareaConteo_ !== 'function') throw new Error("Error: Controller_Inventario no cargado.");
  return crearTareaConteo_('Recepcion', referencia, items, suc, uid);
}

/**
 * REPORTE DE TRÁNSITO GLOBAL (Refactorizado con NOLOCK)
 */
function enviarReporteTransito_(sucursalId, emailOpcional) {
  try {
    const items = getReporteTransitoGlobal_(sucursalId);
    if (items.length === 0) return { success: false, msg: "No hay tránsito (0-31 días)." };

    const htmlBody = generarHtmlReporteTransito_(items, sucursalId);
    let destinatarios = [];
    
    if (emailOpcional && emailOpcional.includes('@')) destinatarios.push(emailOpcional);
    else destinatarios = getEmailsPorAlmacen_(sucursalId);
      
    if (destinatarios.length === 0) return { success: false, msg: "Sin destinatarios configurados." };

    MailApp.sendEmail({
      to: destinatarios.join(','),
      subject: `[WMS] 📦 Reporte de Tránsito - Alm. ${sucursalId}`,
      htmlBody: htmlBody
    });

    return { success: true, msg: `Reporte enviado a: ${destinatarios.length} destinatario(s).` };

  } catch (e) {
    Logger.log("Error envío tránsito: " + e.message);
    return { success: false, msg: e.message };
  }
}

// Helper interno para reporte tránsito
function getReporteTransitoGlobal_(sucursalId) {
  const config = getDbConfig_();

  try {
    const sucSafe = parseInt(sucursalId) || 0;

    const q =
      "WITH OrdenesConEstatus AS ( " +
        "SELECT OrderDet.OrdenID, Suppliers.Nombre AS NombreProveedor, Orders.ReferenciaID, OrderDet.SucursalID, " +
          "CAST(OrderDet.FechaInicio AS DATE) AS FechaOrden, OrderDet.ArticuloID, " +
          "Inventory.Nombre AS NombreArticulo, ISNULL(Lines.Nombre, 'SIN LINEA') AS NombreLinea, " +
          "ISNULL(Inventory.CostoUltimo, 0) AS CostoUnitario, OrderDet.Cantidad AS CantidadOrden, " +
          "ISNULL(Receipts.TotalRecibido, 0) AS TotalRecibido, " +
          "(OrderDet.Cantidad - ISNULL(Receipts.TotalRecibido, 0)) AS Pendiente " +
        "FROM " + config.dbDpe + ".dbo.TsupOrdenesComprasDetalle AS OrderDet WITH (NOLOCK) " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos AS Inventory WITH (NOLOCK) ON OrderDet.ArticuloID = Inventory.ArticuloID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas AS Lines WITH (NOLOCK) ON Inventory.LineaID = Lines.LineaID " +
        "LEFT JOIN ( " +
          "SELECT TRM.OrdenID, TRD.ArticuloID, SUM(TRD.Cantidad) AS TotalRecibido " +
          "FROM " + config.dbDpe + ".dbo.TsupRecepcionMercanciasDetalle AS TRD WITH (NOLOCK) " +
          "INNER JOIN " + config.dbDpe + ".dbo.TsupRecepcionMercancias AS TRM WITH (NOLOCK) ON TRD.RecepcionID = TRM.RecepcionID " +
          "GROUP BY TRM.OrdenID, TRD.ArticuloID " +
        ") AS Receipts ON OrderDet.ArticuloID = Receipts.ArticuloID AND OrderDet.OrdenID = Receipts.OrdenID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TsupOrdenesCompras AS Orders WITH (NOLOCK) ON OrderDet.OrdenID = Orders.OrdenID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TsupProveedores AS Suppliers WITH (NOLOCK) ON Orders.ProveedorID = Suppliers.ProveedorID " +
        "WHERE CAST(OrderDet.FechaInicio AS DATE) >= DATEADD(day, -45, GETDATE()) " +
      ") " +
      "SELECT OrdenID, NombreProveedor, NombreLinea, ArticuloID, NombreArticulo, Pendiente, " +
        "CostoUnitario, (Pendiente * CostoUnitario) AS MontoPendiente, FechaOrden, " +
        "DATEDIFF(day, FechaOrden, GETDATE()) AS DiasAntiguedad " +
      "FROM OrdenesConEstatus " +
      "WHERE Pendiente > 0.01 AND SucursalID = " + sucSafe + " " +
        "AND DATEDIFF(day, FechaOrden, GETDATE()) BETWEEN 0 AND 31 " +
      "ORDER BY DiasAntiguedad DESC";

    const rows = ejecutarConsultaSQL_(q);
    return rows.map(function(row) {
      var fechaStr = row['FechaOrden'] || '';
      if (fechaStr) fechaStr = String(fechaStr).split(' ')[0];

      return {
        ordenId: row['OrdenID'] || '',
        proveedor: row['NombreProveedor'] || 'Sin Proveedor',
        linea: row['NombreLinea'] || '',
        articuloId: row['ArticuloID'] || '',
        descripcion: row['NombreArticulo'] || '',
        pendiente: parseFloat(row['Pendiente']) || 0,
        monto: parseFloat(row['MontoPendiente']) || 0,
        fecha: fechaStr,
        antiguedad: parseInt(row['DiasAntiguedad']) || 0
      };
    });

  } catch (e) {
    Logger.log("Error WS Tránsito: " + e.message);
    throw new Error("Fallo al generar reporte: " + e.message);
  }
}

function ejecutarReporteSemanalAutomatico_() {
  const sucursalesActivas = ['101', '102', '202', '203']; 
  const logResumen = [];

  sucursalesActivas.forEach(suc => {
    try {
      const resultado = enviarReporteTransito_(suc);
      if (resultado.success) {
        logResumen.push(`✅ Sucursal ${suc}: Enviado correctamente.`);
      } else {
        logResumen.push(`⚠️ Sucursal ${suc}: ${resultado.msg}`);
      }
    } catch (e) {
      logResumen.push(`❌ Sucursal ${suc}: Error ${e.message}`);
    }
  });
  Logger.log("Resumen Ejecución Automática:\n" + logResumen.join('\n'));
}

/**
 * ============================================================================
 * PRUEBA UNITARIA: Controller_Recepcion
 * ============================================================================
 */
function TEST_Controller_Recepcion_() {
  Logger.log("=== INICIANDO PRUEBA DE CONTROLLER_RECEPCION ===");
  try {
    Logger.log("Probando getTrasladosEntrantes_ (Destino: 101, Origen: 202)...");
    const traslados = getTrasladosEntrantes_("101", "202");
    Logger.log("✅ Traslados obtenidos exitosamente: " + traslados.length);

    // Cambiamos el valor PR001 por 1 (un INT válido) para la prueba
    Logger.log("Probando getOrdenesCompraSQL_ (Proveedor Ficticio ID: 8, Sucursal 101)...");
    const ocs = getOrdenesCompraSQL_("1", "101");
    Logger.log("✅ Órdenes de compra obtenidas exitosamente: " + ocs.length);

    Logger.log("=== PRUEBA FINALIZADA CON ÉXITO ===");
  } catch (error) {
    Logger.log("❌ ERROR DURANTE LA PRUEBA:");
    Logger.log(error.message);
  }
}