/**
 * ============================================================================
 * WMS UNIFIED V15.3 - MOTOR DE NOTIFICACIONES Y REPORTES
 * ============================================================================
 * Responsabilidad: Generación de correos HTML para Alertas, Reportes y Cierres.
 * ACTUALIZADO V15.3: Soporte para Logística (Doble Verdad) y Trazabilidad de Usuarios.
 */

// --- 1. NOTIFICACIÓN DE CREACIÓN (Recepción / Cíclico) ---
function notificarCreacionTarea_(tipo, id, referencia, almacen, usuarioCreador) {
  const destinatarios = getEmailsPorAlmacen_(almacen);
  
  // Debug para verificar envío
  console.log(`Intentando notificar a: ${destinatarios.length} personas. Almacén: ${almacen}`);

  if (destinatarios.length === 0) return;

  const asunto = `🔔 Nueva Tarea WMS: ${tipo} en ${almacen}`;
  
  const html = `
    <div style="font-family: 'Segoe UI', Arial, sans-serif; color: #333; max-width: 600px; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden;">
      <div style="background-color: #2563eb; color: white; padding: 20px; text-align: center;">
        <h2 style="margin: 0; font-size: 20px;">Nueva Operación Iniciada</h2>
      </div>
      <div style="padding: 25px;">
        <p style="font-size: 16px;">Se ha generado una nueva tarea en el almacén <strong>${almacen}</strong>.</p>
        
        <table style="width: 100%; border-collapse: collapse; margin-top: 20px; font-size: 14px;">
          <tr style="border-bottom: 1px solid #eee;"><td style="padding: 10px; color: #64748b;">Tipo:</td><td style="padding: 10px; font-weight: bold;">${tipo}</td></tr>
          <tr style="border-bottom: 1px solid #eee;"><td style="padding: 10px; color: #64748b;">ID Tarea:</td><td style="padding: 10px; font-weight: bold; font-family: monospace;">${id}</td></tr>
          <tr style="border-bottom: 1px solid #eee;"><td style="padding: 10px; color: #64748b;">Referencia:</td><td style="padding: 10px; font-weight: bold;">${referencia}</td></tr>
          <tr><td style="padding: 10px; color: #64748b;">Responsable:</td><td style="padding: 10px; font-weight: bold;">${usuarioCreador || 'Por asignar'}</td></tr>
        </table>
        
        <div style="text-align: center; margin-top: 30px;">
          <a href="https://docs.google.com/spreadsheets/d/${SpreadsheetApp.getActiveSpreadsheet().getId()}" style="background-color: #2563eb; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 14px;">Ir al Sistema WMS</a>
        </div>
      </div>
      <div style="background-color: #f8fafc; padding: 15px; text-align: center; font-size: 11px; color: #94a3b8; border-top: 1px solid #e2e8f0;">
        WMS DPE Unified | Notificación Automática
      </div>
    </div>
  `;

  try {
    MailApp.sendEmail({
      to: destinatarios.join(','),
      subject: asunto,
      htmlBody: html
    });
    console.log("✅ Correo enviado exitosamente.");
  } catch(e) { 
    console.error("❌ Error enviando correo creación: " + e.message);
  }
}

// --- 2. NOTIFICACIÓN DE CIERRE (Reporte con Historial) ---
function notificarCierreConteo_(conteoId, almacen, esCierreFinal) {
  const destinatarios = getEmailsPorAlmacen_(almacen);
  if (destinatarios.length === 0) return;

  const hiloReportes = construirHiloReportes_(conteoId); 
  const titulo = esCierreFinal ? "✅ Reporte Final de Cierre" : "⚠️ Reporte de Discrepancias (Preliminar)";
  const colorHeader = esCierreFinal ? "#10b981" : "#f97316"; // Verde o Naranja

  const htmlBody = generarHtmlCorreoReporte_(titulo, conteoId, hiloReportes, colorHeader);

  try {
    MailApp.sendEmail({
      to: destinatarios.join(','),
      subject: `[WMS] ${esCierreFinal ? 'Finalizado' : 'Discrepancia'} - ${conteoId}`,
      htmlBody: htmlBody
    });
  } catch(e) { Logger.log("Error enviando reporte cierre: " + e.message); }
}

// ── Las puertas del conteo que viven aquí (Fase 0, tanda 2, C6; 30/11/2026) ──────────────────────────────────────────
// Piden la sesión y llaman a su trabajo. construirHiloReportes_ (los correos de cierre) llama a los trabajos.

function enviarHojaConteoManual(token, conteoId, targetEmail) {
  _sesion_(token);
  return enviarHojaConteoManual_(conteoId, targetEmail);
}

function getHeaderInfoRapido(token, id) {
  _sesion_(token);
  return getHeaderInfoRapido_(id);
}

// --- 3. ENVÍO MANUAL A USUARIO ---
function enviarHojaConteoManual_(conteoId, targetEmail) {
  const hiloReportes = construirHiloReportes_(conteoId);
  const htmlBody = generarHtmlCorreoReporte_("📋 Reporte de Estado Manual", conteoId, hiloReportes, "#3b82f6");
  
  MailApp.sendEmail({
    to: targetEmail,
    subject: `[WMS] Reporte Solicitado - ${conteoId}`,
    htmlBody: htmlBody
  });
  return { success: true };
}

// ============================================================================
// LÓGICA CORE: CONSTRUCCIÓN DEL HILO DE REPORTES (RECURSIVIDAD)
// ============================================================================

function construirHiloReportes_(conteoIdActual) {
  const reportes = [];
  let currentId = conteoIdActual;
  let seguridad = 0;

  // Retrocedemos en el árbol genealógico de los conteos
  while (currentId && seguridad < 6) { 
    
    // 1. Calcular discrepancias de ese conteo específico
    const dataDiff = calcularDiferencias_(currentId); 
    
    // 2. Obtener metadatos del header (Fecha, Usuario, PadreID)
    const headerInfo = getHeaderInfoRapido_(currentId); 
    
    if(dataDiff.items.length > 0) {
        reportes.push({
          id: currentId,
          fecha: headerInfo.fecha,
          referencia: headerInfo.referencia,
          usuario: headerInfo.usuario,
          items: dataDiff.items,
          totalImpacto: dataDiff.items.reduce((acc, i) => acc + i.impactoFinanciero, 0)
        });
    }

    // 3. Saltar al padre
    currentId = headerInfo.padreId; 
    seguridad++;
  }
  
  return reportes;
}

function getHeaderInfoRapido_(id) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sh = ss.getSheetByName('WMS_Conteos_Header');
  const data = sh.getDataRange().getValues();
  const cleanKey = String(id).trim().toUpperCase();
  
  // Buscar ID en columna A (índice 0)
  const row = data.find(r => String(r[0]).trim().toUpperCase() === cleanKey);
  
  if (!row) return { padreId: null, fecha: '-', referencia: '-', usuario: '-' };
  
  return {
    fecha: row[1], // Fecha Creación
    tipo: row[2], 
    referencia: row[3], // Referencia
    usuario: row[6], // Usuario Asignado
    padreId: row[14] // Columna O (Indice 14) es ConteoPadreID
  };
}

/**
 * GENERADOR DE HTML PROFESIONAL
 */
function generarHtmlCorreoReporte_(tituloPrincipal, idPrincipal, listaReportes, colorPrincipal) {
  
  // Mapa para consolidar la "Última Verdad"
  const mapaConsolidado = new Map(); 

  listaReportes.forEach((rep, index) => {
    rep.items.forEach(item => {
      if (!mapaConsolidado.has(item.articuloId)) {
        mapaConsolidado.set(item.articuloId, {
          ...item, 
          origenId: rep.id, 
          esReciente: (index === 0) 
        });
      }
    });
  });

  const itemsResumen = Array.from(mapaConsolidado.values())
                            .filter(i => Math.abs(i.diferencia) > 0.001)
                            .sort((a,b) => Math.abs(b.impactoFinanciero) - Math.abs(a.impactoFinanciero));

  const totalImpactoNeto = itemsResumen.reduce((acc, i) => acc + i.impactoFinanciero, 0);

  // Generación Tabla Resumen
  let filasResumen = "";
  if (itemsResumen.length === 0) {
    filasResumen = `<tr><td colspan="5" style="padding:15px; text-align:center; color:#16a34a; font-weight:bold;">✨ Inventario Cuadrado: No se requieren ajustes finales.</td></tr>`;
  } else {
    itemsResumen.forEach(i => {
      const colorImp = i.impactoFinanciero < 0 ? "#dc2626" : "#16a34a";
      const badgeOrigen = i.esReciente 
        ? "" 
        : `<div style="font-size:9px; background-color:#f1f5f9; color:#64748b; display:inline-block; padding:2px 4px; border-radius:3px; margin-top:2px;">⚠️ De: ${i.origenId}</div>`;

      filasResumen += `
        <tr style="border-bottom: 1px solid #e2e8f0; background-color: #fff;">
          <td style="padding: 10px; font-size: 12px;">
            <div style="font-weight: bold; color: #334155;">${i.descripcion}</div>
            <div style="font-size: 10px; color: #94a3b8; font-family: monospace;">${i.articuloId}</div>
            ${badgeOrigen}
          </td>
          <td style="padding: 10px; text-align: center; font-size: 12px; color: #64748b;">${formatNum_(i.teorico)}</td>
          <td style="padding: 10px; text-align: center; font-size: 12px; font-weight: bold; color: #0f172a;">${formatNum_(i.fisico)}</td>
          <td style="padding: 10px; text-align: center; font-size: 12px; font-weight: bold; color: ${i.diferencia < 0 ? '#dc2626' : '#16a34a'}; background-color: #f8fafc;">
            ${formatNum_(i.diferencia)}
          </td>
          <td style="padding: 10px; text-align: right; font-size: 13px; font-weight: bold; color: ${colorImp};">
            ${formatMoney_(i.impactoFinanciero)}
          </td>
        </tr>
      `;
    });
  }

  const htmlTablaResumen = `
    <div style="margin-bottom: 40px; border: 2px solid #334155; border-radius: 8px; overflow: hidden; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1);">
      <div style="background-color: #334155; color: white; padding: 15px 20px; border-bottom: 1px solid #1e293b;">
        <h3 style="margin: 0; font-size: 16px; text-transform: uppercase; letter-spacing: 1px;">📊 Resumen Consolidado de Ajustes</h3>
        <p style="margin: 5px 0 0 0; font-size: 11px; opacity: 0.8;">Este cuadro unifica los resultados de todos los recuentos.</p>
      </div>
      <table style="width: 100%; border-collapse: collapse;">
        <thead style="background-color: #f1f5f9; color: #475569; font-size: 10px; text-transform: uppercase;">
          <tr>
            <th style="text-align: left; padding: 10px;">Producto / Origen</th>
            <th style="text-align: center; padding: 10px;">Teórico</th>
            <th style="text-align: center; padding: 10px;">Físico Final</th>
            <th style="text-align: center; padding: 10px;">Ajuste Und.</th>
            <th style="text-align: right; padding: 10px;">Impacto Neto</th>
          </tr>
        </thead>
        <tbody>
          ${filasResumen}
        </tbody>
        <tfoot>
           <tr style="background-color: #e2e8f0; border-top: 2px solid #cbd5e1;">
              <td colspan="4" style="text-align: right; padding: 12px 10px; font-size: 12px; font-weight: bold; color: #334155; text-transform: uppercase;">Total Neto a Ajustar:</td>
              <td style="text-align: right; padding: 12px 10px; font-size: 16px; font-weight: 900; color: ${totalImpactoNeto < 0 ? '#dc2626' : '#16a34a'};">${formatMoney_(totalImpactoNeto)}</td>
           </tr>
        </tfoot>
      </table>
    </div>
  `;

  // Historial Detallado
  let contenidoTablasDetalle = "";

  listaReportes.forEach((rep, index) => {
    const esReciente = index === 0;
    const headerBg = esReciente ? colorPrincipal : "#94a3b8"; 
    const tituloSeccion = esReciente ? "DETALLE OPERATIVO ACTUAL" : `HISTORIAL: ${rep.id}`;
    const opacity = esReciente ? "1" : "0.7";
    
    let filas = "";
    rep.items.forEach(i => {
      const diffVal = parseFloat(i.diferencia);
      const colorDiff = diffVal < 0 ? "#dc2626" : (diffVal > 0 ? "#16a34a" : "#94a3b8");
      
      filas += `
        <tr style="border-bottom: 1px solid #f1f5f9;">
          <td style="padding: 8px; font-size: 11px;">
            <div style="font-weight: bold; color: #334155;">${i.descripcion}</div>
            <div style="font-size: 10px; color: #94a3b8;">${i.articuloId}</div>
          </td>
          <td style="padding: 8px; text-align: right; font-size: 11px;">${formatNum_(i.teorico)}</td>
          <td style="padding: 8px; text-align: right; font-size: 11px; font-weight: bold;">${formatNum_(i.fisico)}</td>
          <td style="padding: 8px; text-align: right; font-size: 11px; font-weight: bold; color: ${colorDiff};">${formatNum_(i.diferencia)}</td>
          <td style="padding: 8px; text-align: right; font-size: 11px; color: ${colorDiff};">${formatMoney_(i.impactoFinanciero)}</td>
        </tr>
      `;
    });

    contenidoTablasDetalle += `
      <div style="margin-bottom: 20px; border: 1px solid #e2e8f0; border-radius: 6px; overflow: hidden; opacity: ${opacity};">
        <div style="background-color: ${headerBg}; color: white; padding: 8px 15px; display: flex; justify-content: space-between; align-items: center;">
          <span style="font-weight: bold; font-size: 12px; text-transform: uppercase;">${tituloSeccion}</span>
          <span style="font-size: 10px;">${rep.usuario} - ${new Date(rep.fecha).toLocaleTimeString()}</span>
        </div>
        <table style="width: 100%; border-collapse: collapse;">
          <thead style="background-color: #f8fafc; color: #64748b; font-size: 10px;">
            <tr>
              <th style="text-align: left; padding: 8px;">Item</th>
              <th style="text-align: right; padding: 8px;">Teórico</th>
              <th style="text-align: right; padding: 8px;">Físico</th>
              <th style="text-align: right; padding: 8px;">Diff</th>
              <th style="text-align: right; padding: 8px;">$</th>
            </tr>
          </thead>
          <tbody>${filas}</tbody>
        </table>
      </div>
    `;
  });

  return `
    <div style="font-family: 'Segoe UI', Arial, sans-serif; background-color: #f3f4f6; padding: 30px 10px;">
      <div style="max-width: 850px; margin: 0 auto; background-color: white; border-radius: 12px; overflow: hidden; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1);">
        
        <div style="padding: 25px; border-bottom: 1px solid #e2e8f0;">
          <h1 style="margin: 0; color: #1e293b; font-size: 22px;">${tituloPrincipal}</h1>
          <p style="margin: 5px 0 0 0; color: #64748b; font-size: 13px;">Tarea Principal ID: <strong>${idPrincipal}</strong></p>
        </div>

        <div style="padding: 25px;">
          ${htmlTablaResumen}
          
          <h4 style="margin: 30px 0 15px 0; color: #94a3b8; font-size: 12px; text-transform: uppercase; border-bottom: 1px solid #e2e8f0; padding-bottom: 5px;">
            <i class="fa-solid fa-clock-rotate-left"></i> Historial Detallado
          </h4>
          
          ${contenidoTablasDetalle}
        </div>

        <div style="background-color: #1e293b; color: #94a3b8; padding: 15px; text-align: center; font-size: 11px;">
          WMS DPE Unified V15 | Reporte Generado Automáticamente
        </div>
      </div>
    </div>
  `;
}

// Helpers de formato
function formatNum_(n) { return new Intl.NumberFormat('en-US').format(n); }
function formatMoney_(n) { return new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(n); }

/**
 * REPORTE DE TRÁNSITO (GLOBAL)
 * Genera reporte de tránsito (Incoming) ESTRUCTURAL.
 */
function generarHtmlReporteTransito_(items, sucursalId) {
  // A. Buckets para Dashboard
  const buckets = { '0-7': 0, '8-15': 0, '16-23': 0, '24-31': 0 };
  const mapData = {}; 

  items.forEach(item => {
    const d = item.antiguedad;
    if (d <= 7) buckets['0-7']++;
    else if (d <= 15) buckets['8-15']++;
    else if (d <= 23) buckets['16-23']++;
    else buckets['24-31']++;

    // Nivel 1: Proveedor
    if (!mapData[item.proveedor]) mapData[item.proveedor] = {}; 

    // Nivel 2: Producto (Agrupador)
    const prodKey = item.articuloId;
    if (!mapData[item.proveedor][prodKey]) {
      mapData[item.proveedor][prodKey] = {
        descripcion: item.descripcion,
        totalPendiente: 0,
        detalles: []
      };
    }
    mapData[item.proveedor][prodKey].totalPendiente += item.pendiente;
    mapData[item.proveedor][prodKey].detalles.push({
        oc: item.ordenId,
        fecha: item.fecha,
        cant: item.pendiente,
        antiguedad: item.antiguedad
    });
  });

  const proveedoresSorted = Object.keys(mapData).sort();

  // DASHBOARD BUCKETS
  let htmlBuckets = `
    <table style="width: 100%; border-collapse: collapse; margin-bottom: 25px;">
      <tr style="background-color: #1e293b; color: white;">
        <th style="padding: 8px; text-align: center; border: 1px solid #334155; width: 25%;">0-7 Días</th>
        <th style="padding: 8px; text-align: center; border: 1px solid #334155; width: 25%;">8-15 Días</th>
        <th style="padding: 8px; text-align: center; border: 1px solid #334155; width: 25%;">16-23 Días</th>
        <th style="padding: 8px; text-align: center; border: 1px solid #334155; width: 25%; background-color: #dc2626;">24-31 Días</th>
      </tr>
      <tr style="background-color: white;">
        <td style="padding: 10px; text-align: center; border: 1px solid #e2e8f0; font-size: 16px; font-weight: bold; color: #3b82f6;">${buckets['0-7']}</td>
        <td style="padding: 10px; text-align: center; border: 1px solid #e2e8f0; font-size: 16px; font-weight: bold; color: #3b82f6;">${buckets['8-15']}</td>
        <td style="padding: 10px; text-align: center; border: 1px solid #e2e8f0; font-size: 16px; font-weight: bold; color: #f59e0b;">${buckets['16-23']}</td>
        <td style="padding: 10px; text-align: center; border: 1px solid #e2e8f0; font-size: 16px; font-weight: bold; color: #dc2626;">${buckets['24-31']}</td>
      </tr>
    </table>
  `;

  // DETALLE
  let htmlDetalle = "";

  proveedoresSorted.forEach(provName => {
    htmlDetalle += `
      <tr style="background-color: #e2e8f0;">
        <td colspan="4" style="padding: 10px; border-top: 2px solid #94a3b8; border-bottom: 1px solid #cbd5e1;">
             <span style="font-weight: 800; font-size: 14px; color: #1e293b; text-transform: uppercase;">🏢 ${provName}</span>
        </td>
      </tr>
    `;

    const productosObj = mapData[provName];
    const productosSorted = Object.keys(productosObj).sort((a,b) => productosObj[a].descripcion.localeCompare(productosObj[b].descripcion));

    productosSorted.forEach(artId => {
        const prod = productosObj[artId];
        htmlDetalle += `
            <tr style="background-color: #f1f5f9; border-bottom: 1px solid #e2e8f0;">
                <td colspan="3" style="padding: 8px 10px;">
                    <div style="font-weight: bold; color: #334155; font-size: 12px;">${prod.descripcion}</div>
                    <div style="font-size: 10px; color: #64748b; font-family: monospace;">${artId}</div>
                </td>
                <td style="padding: 8px 10px; text-align: right;">
                    <span style="background-color: #dbeafe; color: #1e40af; padding: 3px 8px; border-radius: 4px; font-weight: bold; font-size: 12px;">
                        Total: ${formatNum_(prod.totalPendiente)}
                    </span>
                </td>
            </tr>
        `;
        prod.detalles.sort((a,b) => b.antiguedad - a.antiguedad);
        prod.detalles.forEach(det => {
            const esCritico = det.antiguedad > 23;
            const colorAnt = esCritico ? "#dc2626" : "#94a3b8";
            htmlDetalle += `
                <tr style="background-color: #ffffff; border-bottom: 1px solid #f8fafc;">
                    <td style="padding: 4px 10px 4px 30px; font-size: 11px; color: #64748b; width: 30%;">
                        <span style="color:#cbd5e1;">↳</span> OC: <strong>${det.oc}</strong>
                    </td>
                    <td style="padding: 4px 10px; font-size: 11px; color: #64748b; text-align: left; width: 30%;">
                        Fecha: ${det.fecha}
                    </td>
                    <td style="padding: 4px 10px; font-size: 11px; color: ${colorAnt}; font-weight: ${esCritico ? 'bold':'normal'}; text-align: center; width: 20%;">
                        ${det.antiguedad} días
                    </td>
                    <td style="padding: 4px 10px; font-size: 11px; color: #334155; font-weight: bold; text-align: right; width: 20%;">
                        Cant: ${formatNum_(det.cant)}
                    </td>
                </tr>
            `;
        });
    });
  });

  return `
    <div style="font-family: 'Segoe UI', Arial, sans-serif; background-color: #f3f4f6; padding: 20px;">
      <div style="max-width: 800px; margin: 0 auto; background-color: white; border-radius: 8px; overflow: hidden; box-shadow: 0 10px 20px -5px rgba(0, 0, 0, 0.1);">
        <div style="padding: 25px; border-bottom: 1px solid #e2e8f0; background-color: #0f172a; color: white;">
          <h1 style="margin: 0; font-size: 20px;">📦 Reporte de Tránsito (Incoming)</h1>
          <p style="margin: 5px 0 0 0; font-size: 13px; opacity: 0.8;">Sucursal: <strong>${sucursalId}</strong> | Consolidado Logístico</p>
        </div>
        <div style="padding: 25px;">
          <h3 style="margin: 0 0 15px 0; color: #334155; font-size: 13px; text-transform: uppercase; font-weight: bold;">Items por Antigüedad</h3>
          ${htmlBuckets}
          <h3 style="margin: 0 0 15px 0; color: #334155; font-size: 13px; text-transform: uppercase; font-weight: bold;">Detalle Operativo</h3>
          <table style="width: 100%; border-collapse: collapse;">
            <tbody>${htmlDetalle}</tbody>
          </table>
        </div>
        <div style="background-color: #f8fafc; padding: 15px; text-align: center; font-size: 10px; color: #94a3b8; border-top: 1px solid #e2e8f0;">WMS DPE Unified V15</div>
      </div>
    </div>
  `;
}

/**
 * Notificación Almacén -> Compras
 * Confirma recepción física, fotos y documentos.
 */
function notificarRecepcionFisica_(recepcionId, almacenId, transporte, docs, nombreUsuario, items, fotosUrls) {
  const destinatarios = getEmailsPorAlmacen_(almacenId);
  if (destinatarios.length === 0) return;

  // Construir filas de la tabla de items
  let filasItems = "";
  let totalQ = 0;
  
  items.forEach(i => {
    const rec = i.recibido || 0;
    const esp = i.esperado || 0;
    const diff = rec - esp;
    const ave = i.averiado || 0;
    totalQ += rec;
    
    // Estilo condicional
    let colorDiff = "#64748b"; // Gris
    let sign = "";
    if(diff < 0) { colorDiff = "#dc2626"; } // Rojo falta
    if(diff > 0) { colorDiff = "#2563eb"; sign="+"; } // Azul sobra
    
    let colorAve = ave > 0 ? "#dc2626" : "#cbd5e1";

    filasItems += `
      <tr style="border-bottom: 1px solid #f1f5f9;">
        <td style="padding: 8px; font-size: 11px; color: #334155;">
            <strong>${i.descripcion}</strong><br>
            <span style="font-family:monospace; color:#94a3b8;">${i.articuloId}</span>
        </td>
        <td style="padding: 8px; text-align: center; font-size: 11px;">${esp}</td>
        <td style="padding: 8px; text-align: center; font-size: 11px; font-weight: bold; background-color: #f8fafc;">${rec}</td>
        <td style="padding: 8px; text-align: center; font-size: 11px; color: ${colorDiff}; font-weight: bold;">${diff !== 0 ? sign+diff : '-'}</td>
        <td style="padding: 8px; text-align: center; font-size: 11px; color: ${colorAve}; font-weight: bold;">${ave > 0 ? ave : '-'}</td>
      </tr>
    `;
  });

  // Sección de Links de Fotos
  let linksHtml = "";
  if(fotosUrls && fotosUrls.length > 0) {
      linksHtml = `<div style="margin-top: 15px; padding: 10px; background-color: #eff6ff; border-radius: 5px;">
        <strong style="color: #1e40af; font-size: 12px;">📸 Evidencia Fotográfica:</strong><br>
        <ul style="font-size: 11px; margin-top: 5px; padding-left: 20px;">
            ${fotosUrls.map((url, idx) => `<li><a href="${url}" target="_blank">Ver Foto ${idx+1}</a></li>`).join('')}
        </ul>
      </div>`;
  }

  const html = `
    <div style="font-family: 'Segoe UI', Arial, sans-serif; color: #333; max-width: 650px; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden;">
      <div style="background-color: #3b82f6; color: white; padding: 15px; text-align: center;">
        <h2 style="margin: 0; font-size: 18px;">📦 Recepción Física Confirmada</h2>
        <p style="margin: 5px 0 0 0; font-size: 12px; opacity: 0.9;">${recepcionId} | Almacén ${almacenId}</p>
      </div>
      
      <div style="padding: 20px;">
        
        <table style="width: 100%; margin-bottom: 20px; font-size: 12px; border-collapse: collapse;">
            <tr>
                <td style="width: 50%; padding: 10px; background-color: #f8fafc; border-radius: 5px; vertical-align: top;">
                    <strong style="color: #475569;">🚚 Datos Transporte</strong><br>
                    Placa: <b>${transporte.placa}</b><br>
                    Chofer: ${transporte.chofer}<br>
                    Llegada: ${transporte.horaLlegada || '-'}
                </td>
                <td style="width: 50%; padding: 10px; vertical-align: top;">
                    <strong style="color: #475569;">📄 Documentos</strong>
                    <ul style="margin: 5px 0 0 0; padding-left: 15px; color: #334155;">
                        ${docs.map(d => `<li>${d}</li>`).join('')}
                    </ul>
                </td>
            </tr>
        </table>

        <h4 style="margin: 0 0 10px 0; color: #1e293b; font-size: 14px; border-bottom: 2px solid #e2e8f0; padding-bottom: 5px;">Desglose de Mercancía</h4>
        <table style="width: 100%; border-collapse: collapse;">
            <thead style="background-color: #f1f5f9; color: #64748b; font-size: 10px; text-transform: uppercase;">
                <tr>
                    <th style="text-align: left; padding: 8px;">Producto</th>
                    <th style="text-align: center; padding: 8px;">Esp</th>
                    <th style="text-align: center; padding: 8px;">Rec (Q)</th>
                    <th style="text-align: center; padding: 8px;">Diff</th>
                    <th style="text-align: center; padding: 8px;">Avería (K)</th>
                </tr>
            </thead>
            <tbody>
                ${filasItems}
            </tbody>
            <tfoot>
                <tr style="background-color: #e2e8f0; font-weight: bold;">
                    <td style="padding: 8px; font-size: 11px;">TOTAL RECIBIDO</td>
                    <td colspan="4" style="padding: 8px; text-align: center; font-size: 12px; color: #0f172a;">${totalQ} Unidades</td>
                </tr>
            </tfoot>
        </table>

        ${linksHtml}

        <div style="margin-top: 30px; border-top: 1px solid #eee; padding-top: 10px; font-size: 11px; color: #94a3b8; text-align: right;">
          Registrado por: <strong>${nombreUsuario}</strong>
        </div>
      </div>
    </div>
  `;

  try {
    MailApp.sendEmail({
      to: destinatarios.join(','),
      subject: `[WMS] Recepción ${recepcionId} - ${almacenId}`,
      htmlBody: html
    });
  } catch(e) { Logger.log("Error envío correo logistica: " + e.message); }
}

/**
 * Notificación Compras -> Admin/Almacén
 * Reporte Final con Comparativa OC vs Real.
 */
function notificarCierreFinalRecepcion_(recepcionId, almacenId, conciliacion, items, usuarioAccion) {
  const destinatarios = getEmailsPorAlmacen_(almacenId);
  if (destinatarios.length === 0) return;

  let totalEsperado = 0;
  let totalRecibido = 0;
  let totalAveriado = 0;
  
  let filasItems = "";
  
  items.forEach(i => {
    totalEsperado += (i.esperado || 0);
    // V15.3: Usamos explícitamente el campo 'recibido' (Logística), NO el 'auditado' (Conteo)
    const recibidoReal = (i.recibido || 0);
    totalRecibido += recibidoReal;
    totalAveriado += (i.averiado || 0);
    
    // Resaltar discrepancias (OC vs Real)
    const diff = recibidoReal - i.esperado;
    const colorDiff = diff !== 0 ? (diff < 0 ? '#dc2626' : '#2563eb') : '#94a3b8';
    
    filasItems += `
      <tr style="border-bottom: 1px solid #eee;">
        <td style="padding: 5px;">
          <div style="font-weight: bold; color: #334155;">${i.descripcion}</div>
          <div style="font-size: 10px; color: #94a3b8;">${i.articuloId}</div>
        </td>
        <td style="text-align: right; padding: 5px;">${formatNum_(i.esperado)}</td>
        <td style="text-align: right; padding: 5px; font-weight: bold;">${formatNum_(recibidoReal)}</td>
        <td style="text-align: right; padding: 5px; color: ${colorDiff}; font-weight: bold;">${diff !== 0 ? formatNum_(diff) : '-'}</td>
        <td style="text-align: right; padding: 5px; color: #dc2626;">${i.averiado > 0 ? i.averiado : '-'}</td>
      </tr>
    `;
  });

  let filasDocs = "";
  conciliacion.forEach(c => {
    const link = c.fileUrl ? `<a href="${c.fileUrl}" style="color: #2563eb; font-weight: bold;">[Ver Adjunto]</a>` : '';
    filasDocs += `
      <tr style="background-color: #f0fdf4;">
        <td style="padding: 8px; font-weight: bold;">${c.doc}</td>
        <td style="padding: 8px; font-family: monospace; color: #166534;">${c.entryID}</td>
        <td style="padding: 8px;">${link}</td>
      </tr>
    `;
  });

  const html = `
    <div style="font-family: 'Segoe UI', sans-serif; color: #333; max-width: 750px; border: 1px solid #ccc; margin: 0 auto;">
      <div style="background-color: #166534; color: white; padding: 20px; text-align: center;">
        <h2 style="margin: 0;">✅ Recepción Finalizada y Conciliada</h2>
        <p style="margin: 5px 0 0 0; font-size: 12px;">ID: ${recepcionId} | Alm: ${almacenId}</p>
      </div>
      
      <div style="padding: 20px;">
        
        <h3 style="color: #166534; border-bottom: 2px solid #166534; padding-bottom: 5px; margin-top: 0;">1. Entradas ERP (SIC)</h3>
        <table style="width: 100%; border-collapse: collapse; margin-bottom: 20px; font-size: 13px;">
          ${filasDocs}
        </table>

        <h3 style="color: #1e40af; border-bottom: 2px solid #1e40af; padding-bottom: 5px;">2. Balance de Mercancía (OC vs Real)</h3>
        <table style="width: 100%; border-collapse: collapse; font-size: 12px;">
          <thead style="background-color: #f1f5f9; color: #64748b;">
            <tr>
              <th style="text-align: left; padding: 5px;">Producto</th>
              <th style="text-align: right; padding: 5px;">OC (Esp)</th>
              <th style="text-align: right; padding: 5px;">Real (Log)</th>
              <th style="text-align: right; padding: 5px;">Diff</th>
              <th style="text-align: right; padding: 5px;">Avería</th>
            </tr>
          </thead>
          <tbody>${filasItems}</tbody>
          <tfoot>
            <tr style="background-color: #e2e8f0; font-weight: bold;">
              <td style="padding: 8px;">TOTALES</td>
              <td style="text-align: right; padding: 8px;">${formatNum_(totalEsperado)}</td>
              <td style="text-align: right; padding: 8px;">${formatNum_(totalRecibido)}</td>
              <td style="text-align: right; padding: 8px;"></td>
              <td style="text-align: right; padding: 8px; color: #dc2626;">${formatNum_(totalAveriado)}</td>
            </tr>
          </tfoot>
        </table>

        <div style="margin-top: 30px; border-top: 1px solid #eee; padding-top: 15px; text-align: right; font-size: 12px; color: #64748b;">
          <p style="margin: 0;">Cierre Fiscal realizado por: <strong>${usuarioAccion || 'Usuario Compras'}</strong></p>
          <p style="margin: 5px 0 0 0; font-size: 10px;">WMS DPE Unified V15.3</p>
        </div>
      </div>
    </div>
  `;

  try {
    MailApp.sendEmail({
      to: destinatarios.join(','),
      subject: `[WMS] Cierre Final SIC - ${recepcionId}`,
      htmlBody: html
    });
  } catch(e) { Logger.log("Error envío correo cierre final: " + e.message); }
}