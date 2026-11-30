/**
 * ============================================================================
 * WMS UNIFIED V16.16 - MOTOR DE AUTOMATIZACIÓN (Controller_Automation.gs)
 * ============================================================================
 * Responsabilidad: Ejecución programada de reportes y envío de alertas por correo.
 * ACTUALIZACIÓN: 
 * - Notificaciones Generales: A todos los usuarios de la sucursal.
 * - Reporte Monitor (Fugas): Exclusivo Administradores.
 * - Corrección de lectura de claves JSON para Reporte Packing.
 */

// Configuración de Sucursales Activas para iteración automática diaria
const SUCURSALES_ACTIVAS = ['101', '102', '202', '203'];

/**
 * Estados que se consideran "finalizados" — excluidos del monitoreo de tiempo.
 * Cualquier estado NO listado aquí será monitoreado por vencimiento (72h/120h).
 */
const ESTADOS_CERRADOS = new Set([
  'Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Cancelado',
  'Cancelado - No Cumplimiento', 'Exportado ERP', 'Completado', 'Ajustado'
]);

// Configuración de Grupos para Reportes de Calidad (Consolidados)
const GRUPOS_REPORTE = [
  { id: '101,102', nombre: 'DPE Principal + Optimar' },
  { id: '202', nombre: 'San Cristóbal' },
  { id: '203', nombre: 'Rancheros' }
];

/**
 * ----------------------------------------------------------------------------
 * 1. TRIGGERS PRINCIPALES (Vincular estos al Reloj del Proyecto)
 * ----------------------------------------------------------------------------
 */

function triggerReporteMatutino() {
  SUCURSALES_ACTIVAS.forEach(suc => {
    try {
      procesarEnvioReporte_('STOCK', suc);
      procesarEnvioReporte_('AUDIT_ENTRADAS', suc);
    } catch (e) {
      Logger.log(`❌ Error Matutino Sucursal ${suc}: ${e.message}`);
    }
  });
}

function triggerReporteVespertino() {
  SUCURSALES_ACTIVAS.forEach(suc => {
    try {
      procesarEnvioReporte_('AJUSTES_DIA', suc);
      procesarEnvioReporte_('PACKING_LIST', suc);
    } catch (e) {
      Logger.log(`❌ Error Vespertino Sucursal ${suc}: ${e.message}`);
    }
  });
}

function triggerReporteCalidadSemanal() {
  ejecutarReporteCalidadMasivo_("Semanal");
}

/**
 * TRIGGER PRINCIPAL: Reporte Semanal de Conteos (PDF) — uno por AlmacenID
 * Vincular al reloj los viernes o el primer día hábil de la semana siguiente.
 * Genera un reporte independiente por almacén y lo envía solo a los usuarios
 * que tienen acceso a ese almacén.
 */
function triggerReporteSemanalConteos() {
  const hoy    = new Date();
  const semana = calcularSemanaISO_(hoy);   // FIX: getWeekNumber_ no estaba definida
  const anio   = hoy.getFullYear();

  SUCURSALES_ACTIVAS.forEach(almacenId => {
    try {
      generarYEnviarReporteSemanalConteos_(semana, anio, almacenId);
    } catch (e) {
      Logger.log('❌ Error Reporte Semanal Almacén ' + almacenId + ': ' + e.message);
    }
  });
}

/**
 * TRIGGER: Verificar vencimiento de conteos (72h advertencia / 120h auto-cancelación).
 * Vincular al reloj cada 4 horas.
 */
function triggerVerificarVencimientoConteos() {
  try {
    verificarVencimientoConteos_();
  } catch (e) {
    Logger.log('❌ Error verificarVencimientoConteos_: ' + e.message);
  }
}

/**
 * ----------------------------------------------------------------------------
 * 1B. SEGUIMIENTO Y VALIDACIÓN DE CONTEOS — AUTOMATIZADO (Semanal + Mensual)
 * ----------------------------------------------------------------------------
 * Reusa el motor del reporte ejecutivo ya desplegado:
 *   getReporteSeguimientoConteos_(filtros)  (Controller_Reportes.js)
 *   enviarSeguimientoPDF_(payload, email)   (Controller_Reportes.js)
 * En ambas cadencias: los CONTEOS son del período (semana/mes) y los AJUSTES
 * ERP son ACUMULADOS DEL AÑO. Se ocultan las filas de impacto 0 (solo detalle;
 * la exactitud/calidad se calcula sobre TODO lo contado). Envío consolidado
 * (Admins/Gerencia) + un PDF por sucursal (usuarios del almacén).
 */

// Mapa de ámbito para el encabezado del PDF (mismo criterio que la vista web)
const SEG_AMBITO_MAP = {
  '':     'Consolidado (todas las sucursales)',
  '101':  'DPE-Principal (101)',
  '102':  'Optimar (102)',
  '202':  'DPE-San Cristóbal (202)',
  '203':  'DPE-Rancheros (203)'
};

/**
 * Núcleo común: genera y envía un PDF de Seguimiento para un período dado.
 * @param almacenId  AlmacenID (string) o null/'' = consolidado (todas).
 * @param conteoInicio,conteoFin  'yyyy-MM-dd' — rango de los CONTEOS del período.
 * @param etiquetaPeriodo  texto para el encabezado (ej. "Julio 2026").
 */
function generarYEnviarSeguimientoPeriodo_(almacenId, conteoInicio, conteoFin, etiquetaPeriodo) {
  const anio = new Date(conteoFin + 'T00:00:00').getFullYear();
  const ajusteInicio = anio + '-01-01';   // ajustes ERP acumulados del año
  const ajusteFin    = conteoFin;

  const filtros = {
    conteoInicio: conteoInicio,
    conteoFin:    conteoFin,
    ajusteInicio: ajusteInicio,
    ajusteFin:    ajusteFin,
    sucursal:     almacenId || ''
  };

  const res = getReporteSeguimientoConteos_(filtros);
  if (!res || !res.data) { Logger.log('⚠️ Seguimiento ' + etiquetaPeriodo + ' (' + (almacenId || 'consolidado') + '): sin datos.'); return; }

  // Ocultar filas de impacto 0 en el detalle (la calidad/KPIs quedan intactos)
  const dataFiltrada = res.data.filter(function(r) { return Math.abs(parseFloat(r['41_IMPACTO_RD']) || 0) > 0.001; });

  const ambito = almacenId ? (SEG_AMBITO_MAP[almacenId] || ('Sucursal ' + almacenId)) : SEG_AMBITO_MAP[''];
  const payload = {
    kpis:       res.kpis,
    data:       dataFiltrada,
    calidad:    res.calidad,
    ajustesERP: { rango: ajusteInicio + ' → ' + ajusteFin },
    ambito:     ambito,
    conteoRango: etiquetaPeriodo
  };

  const dests = almacenId ? getEmailsDeAlmacen_(almacenId) : getEmailsAdminsOnly_();
  if (!dests || dests.length === 0) { Logger.log('⚠️ Seguimiento ' + etiquetaPeriodo + ' (' + (almacenId || 'consolidado') + '): sin destinatarios.'); return; }

  enviarSeguimientoPDF_(payload, dests.join(','));
  Logger.log('✅ Seguimiento ' + etiquetaPeriodo + ' (' + (almacenId || 'consolidado') + ') → ' + dests.length + ' dest.');
}

/**
 * TRIGGER SEMANAL — vincular al reloj Sábado ~7am (o vía instalarTriggers()).
 * Conteos = semana en curso (lunes → hoy); Ajustes ERP = acumulado del año.
 */
function triggerReporteSeguimientoSemanal() {
  const tz  = SCRIPT_TIMEZONE;
  const hoy = new Date();
  const dow = (hoy.getDay() || 7);                 // 1=Lun … 7=Dom
  const lunes = new Date(hoy);
  lunes.setDate(hoy.getDate() - (dow - 1));
  const cIni = Utilities.formatDate(lunes, tz, 'yyyy-MM-dd');
  const cFin = Utilities.formatDate(hoy,   tz, 'yyyy-MM-dd');
  const etq  = 'Semana ' + calcularSemanaISO_(hoy) + ' (' + cIni + ' → ' + cFin + ')';

  try { generarYEnviarSeguimientoPeriodo_(null, cIni, cFin, etq); }
  catch (e) { Logger.log('❌ Seguimiento Semanal consolidado: ' + e.message); }

  SUCURSALES_ACTIVAS.forEach(function(a) {
    try { generarYEnviarSeguimientoPeriodo_(a, cIni, cFin, etq); }
    catch (e) { Logger.log('❌ Seguimiento Semanal ' + a + ': ' + e.message); }
  });
}

/**
 * TRIGGER MENSUAL — vincular al reloj día 1 ~7am (o vía instalarTriggers()).
 * Conteos = MES RECIÉN CERRADO (mes anterior); Ajustes ERP = acumulado del año.
 */
function triggerReporteSeguimientoMensual() {
  const tz  = SCRIPT_TIMEZONE;
  const hoy = new Date();
  const primeroEste = new Date(hoy.getFullYear(), hoy.getMonth(), 1);
  const finPrev = new Date(primeroEste.getTime() - 24 * 3600000);     // último día del mes anterior
  const iniPrev = new Date(finPrev.getFullYear(), finPrev.getMonth(), 1);
  const cIni = Utilities.formatDate(iniPrev, tz, 'yyyy-MM-dd');
  const cFin = Utilities.formatDate(finPrev, tz, 'yyyy-MM-dd');
  const MESES = ['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto','Septiembre','Octubre','Noviembre','Diciembre'];
  const etq  = MESES[finPrev.getMonth()] + ' ' + finPrev.getFullYear();

  try { generarYEnviarSeguimientoPeriodo_(null, cIni, cFin, etq); }
  catch (e) { Logger.log('❌ Seguimiento Mensual consolidado: ' + e.message); }

  SUCURSALES_ACTIVAS.forEach(function(a) {
    try { generarYEnviarSeguimientoPeriodo_(a, cIni, cFin, etq); }
    catch (e) { Logger.log('❌ Seguimiento Mensual ' + a + ': ' + e.message); }
  });
}

/**
 * INSTALADOR DE TRIGGERS (correr UNA vez desde el editor de Apps Script).
 * Crea/gestiona los disparadores de Seguimiento sin configurarlos a mano.
 * Borra primero cualquier duplicado de las funciones gestionadas.
 */
function instalarTriggers() {
  const GESTIONADAS = ['triggerReporteSeguimientoSemanal', 'triggerReporteSeguimientoMensual'];
  ScriptApp.getProjectTriggers().forEach(function(t) {
    if (GESTIONADAS.indexOf(t.getHandlerFunction()) >= 0) ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('triggerReporteSeguimientoSemanal')
    .timeBased().onWeekDay(ScriptApp.WeekDay.SATURDAY).atHour(7).create();
  ScriptApp.newTrigger('triggerReporteSeguimientoMensual')
    .timeBased().onMonthDay(1).atHour(7).create();
  Logger.log('✅ Triggers instalados: Seguimiento Semanal (Sáb ~7am) + Mensual (día 1 ~7am).');
  return 'Triggers de Seguimiento instalados (Semanal Sáb 7am, Mensual día 1 7am).';
}

/**
 * Lógica central: recorre todos los conteos activos, envía alertas y cancela los vencidos.
 * - > 72h (y < 120h): envía email de advertencia UNA sola vez por conteo.
 * - > 120h: cambia estado a "Cancelado - No Cumplimiento", registra cierre, envía email final.
 */
function verificarVencimientoConteos_() {
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName('WMS_Conteos_Header');
  if (!shH) { Logger.log('⚠️ WMS_Conteos_Header no encontrada.'); return; }

  // PropertiesService guarda qué conteos ya recibieron la advertencia de 72h
  const props = PropertiesService.getScriptProperties();
  const warned72h = JSON.parse(props.getProperty('WARNED_72H') || '{}');

  const ahora = new Date();
  const data = shH.getDataRange().getValues();
  let huboCambios = false;

  for (let i = 1; i < data.length; i++) {
    const row = data[i];
    const id = String(row[0]).trim();
    if (!id) continue;

    const estado = String(row[5]).trim();
    if (ESTADOS_CERRADOS.has(estado)) continue;  // Ya está cerrado, ignorar

    const fechaCreacion = row[1] instanceof Date ? row[1] : new Date(row[1]);
    if (isNaN(fechaCreacion.getTime())) continue;

    const horasTranscurridas = (ahora.getTime() - fechaCreacion.getTime()) / 3600000;
    const almacenId = String(row[4]).trim();
    const sucursalNombre = (typeof SUCURSAL_MAP !== 'undefined' ? SUCURSAL_MAP[almacenId] : null) || ('Almacén ' + almacenId);

    if (horasTranscurridas >= 120) {
      // ── AUTO-CANCELACIÓN ──────────────────────────────────────────────────
      shH.getRange(i + 1, 6).setValue('Cancelado - No Cumplimiento');
      shH.getRange(i + 1, 9).setValue(Utilities.formatDate(ahora, Session.getScriptTimeZone(), 'yyyy-MM-dd HH:mm:ss'));
      Logger.log(`🔴 Conteo ${id} cancelado automáticamente (${Math.floor(horasTranscurridas)}h)`);

      const emails = getEmailsDeAlmacen_(almacenId);
      if (emails.length > 0) {
        MailApp.sendEmail({
          to: emails.join(','),
          subject: `🔴 [WMS] Conteo Cancelado por Vencimiento — ${id}`,
          htmlBody: generarHtmlAlertaVencimiento_(row, 'CANCELADO', horasTranscurridas, sucursalNombre),
          name: 'WMS DPE Unified'
        });
        Logger.log(`📧 Email cancelación enviado (${emails.length} dest.) → ${id}`);
      }
      delete warned72h[id]; // Limpiar del tracker de advertencias
      huboCambios = true;

    } else if (horasTranscurridas >= 72 && !warned72h[id]) {
      // ── ADVERTENCIA 72H (solo si no se ha enviado antes) ─────────────────
      const emails = getEmailsDeAlmacen_(almacenId);
      if (emails.length > 0) {
        MailApp.sendEmail({
          to: emails.join(','),
          subject: `⚠️ [WMS] Conteo en Riesgo de Vencimiento — ${id}`,
          htmlBody: generarHtmlAlertaVencimiento_(row, 'ADVERTENCIA', horasTranscurridas, sucursalNombre),
          name: 'WMS DPE Unified'
        });
        Logger.log(`⚠️ Email advertencia 72h enviado (${emails.length} dest.) → ${id}`);
      }
      warned72h[id] = ahora.toISOString();
      huboCambios = true;
    }
  }

  // Persistir cambios en el tracker (y limpiar entradas > 10 días)
  const limite10d = new Date(ahora.getTime() - 10 * 24 * 3600000).toISOString();
  Object.keys(warned72h).forEach(k => { if (warned72h[k] < limite10d) delete warned72h[k]; });
  props.setProperty('WARNED_72H', JSON.stringify(warned72h));

  Logger.log(`✅ verificarVencimientoConteos_ completado. Cambios: ${huboCambios}`);
}

/**
 * Genera el HTML del email de alerta de vencimiento.
 * @param {Array}  row            - Fila cruda de WMS_Conteos_Header
 * @param {string} tipo           - 'ADVERTENCIA' | 'CANCELADO'
 * @param {number} horas          - Horas transcurridas desde la creación
 * @param {string} sucursalNombre - Nombre legible de la sucursal
 */
function generarHtmlAlertaVencimiento_(row, tipo, horas, sucursalNombre) {
  const id          = String(row[0]);
  const tipoConteo  = String(row[2]);
  const referencia  = String(row[3]);
  const usuario     = String(row[6]);
  const fechaCreacion = row[1] instanceof Date
    ? Utilities.formatDate(row[1], Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm')
    : String(row[1]);

  const esAdvertencia   = tipo === 'ADVERTENCIA';
  const horasEnteras    = Math.floor(horas);
  const horasRestantes  = Math.max(0, Math.round(120 - horas));
  const colorPrincipal  = esAdvertencia ? '#f59e0b' : '#ef4444';
  const bgAlerta        = esAdvertencia ? '#fffbeb' : '#fef2f2';
  const borderAlerta    = esAdvertencia ? '#fcd34d' : '#fca5a5';
  const textoColor      = esAdvertencia ? '#92400e' : '#991b1b';
  const icono           = esAdvertencia ? '⚠️' : '🔴';
  const titulo          = esAdvertencia ? 'Conteo en Riesgo de Vencimiento' : 'Conteo Cancelado — No Cumplimiento';
  const subtitulo       = esAdvertencia
    ? `Quedan aproximadamente <strong>${horasRestantes} horas</strong> para el cierre automático`
    : 'El conteo fue cerrado automáticamente por superar las <strong>120 horas</strong> sin finalizar';

  const mensajeAccion = esAdvertencia
    ? `<strong>Acción requerida:</strong> Finalice o justifique este conteo antes de las ${horasRestantes}h restantes. Si no se toma acción, el sistema lo cancelará automáticamente.`
    : `<strong>El conteo ha sido cerrado automáticamente.</strong> Para revisarlo o reabrirlo, contacte al administrador del sistema.`;

  return `
<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:#f1f5f9;font-family:Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;padding:24px 0;">
<tr><td align="center">
<table width="580" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 4px 12px rgba(0,0,0,0.08);">

  <!-- HEADER -->
  <tr><td style="background:${colorPrincipal};padding:22px 28px;text-align:center;">
    <div style="font-size:28px;margin-bottom:6px;">${icono}</div>
    <h1 style="color:#ffffff;margin:0;font-size:20px;font-weight:700;">${titulo}</h1>
    <p style="color:#ffffff;opacity:.9;margin:6px 0 0;font-size:13px;">${subtitulo}</p>
  </td></tr>

  <!-- DATOS DEL CONTEO -->
  <tr><td style="padding:24px 28px;">
    <table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;font-size:13px;">
      <tr style="background:#f8fafc;"><td style="padding:10px 14px;color:#64748b;width:42%;font-weight:600;border-bottom:1px solid #e2e8f0;">ID Conteo</td>
          <td style="padding:10px 14px;font-weight:700;color:${colorPrincipal};font-family:monospace;border-bottom:1px solid #e2e8f0;">${id}</td></tr>
      <tr><td style="padding:10px 14px;color:#64748b;border-bottom:1px solid #e2e8f0;">Tipo</td>
          <td style="padding:10px 14px;font-weight:600;border-bottom:1px solid #e2e8f0;">${tipoConteo}</td></tr>
      <tr style="background:#f8fafc;"><td style="padding:10px 14px;color:#64748b;border-bottom:1px solid #e2e8f0;">Referencia</td>
          <td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;">${referencia}</td></tr>
      <tr><td style="padding:10px 14px;color:#64748b;border-bottom:1px solid #e2e8f0;">Sucursal</td>
          <td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;">${sucursalNombre}</td></tr>
      <tr style="background:#f8fafc;"><td style="padding:10px 14px;color:#64748b;border-bottom:1px solid #e2e8f0;">Responsable</td>
          <td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;">${usuario}</td></tr>
      <tr><td style="padding:10px 14px;color:#64748b;border-bottom:1px solid #e2e8f0;">Fecha Creación</td>
          <td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;">${fechaCreacion}</td></tr>
      <tr style="background:#f8fafc;"><td style="padding:10px 14px;color:#64748b;">Tiempo Transcurrido</td>
          <td style="padding:10px 14px;font-weight:700;color:${colorPrincipal};">${horasEnteras}h ${Math.round((horas % 1) * 60)}m</td></tr>
    </table>
  </td></tr>

  <!-- MENSAJE DE ACCIÓN -->
  <tr><td style="padding:0 28px 24px;">
    <div style="background:${bgAlerta};border:1px solid ${borderAlerta};border-radius:8px;padding:14px 16px;font-size:13px;color:${textoColor};line-height:1.5;">
      ${mensajeAccion}
    </div>
  </td></tr>

  <!-- REGLA DE NEGOCIO -->
  <tr><td style="padding:0 28px 24px;">
    <table width="100%" cellpadding="8" style="background:#f8fafc;border-radius:8px;font-size:11px;color:#64748b;border:1px solid #e2e8f0;">
      <tr><td style="text-align:center;border-bottom:1px solid #e2e8f0;font-weight:700;color:#334155;padding-bottom:6px;" colspan="2">Regla de Proceso — Conteos Activos</td></tr>
      <tr><td style="color:#f59e0b;font-weight:700;width:30%;">⚠ + 72 horas</td><td>Alerta enviada a todo el equipo de la sucursal</td></tr>
      <tr style="background:#fff;"><td style="color:#ef4444;font-weight:700;">🔴 + 120 horas</td><td>Cancelación automática — "No Cumplimiento de Proceso"</td></tr>
    </table>
  </td></tr>

  <!-- FOOTER -->
  <tr><td style="background:#0f172a;padding:14px;text-align:center;font-size:11px;color:#475569;">
    WMS DPE Unified — Notificación automática del sistema · No responder a este correo
  </td></tr>

</table>
</td></tr>
</table>
</body></html>`;
}

function triggerReporteCalidadMensual() {
  ejecutarReporteCalidadMasivo_("Mensual");
}

function ejecutarReporteCalidadMasivo_(frecuencia) {
  GRUPOS_REPORTE.forEach(grupo => {
    try {
      procesarEnvioReporte_('CALIDAD_ABC', grupo.id, frecuencia);
    } catch (e) {
      Logger.log(`❌ Error Calidad ${grupo.id}: ${e.message}`);
    }
  });
}

/**
 * ----------------------------------------------------------------------------
 * 2. LÓGICA DE PROCESAMIENTO Y ENVÍO
 * ----------------------------------------------------------------------------
 */

function procesarEnvioReporte_(tipoReporte, sucursalTarget, frecuencia) {
  let destinatarios = [];

  // --- LÓGICA DE DESTINATARIOS (REGLA DE NEGOCIO ACTUALIZADA) ---
  
  if (tipoReporte === 'CALIDAD_ABC') {
      // CASO A: Reporte Monitor Global (Fugas) -> SOLO ADMINS
      destinatarios = getEmailsAdminsOnly_();
      Logger.log(`🔒 Reporte Calidad: Enviando solo a ADMINS (${destinatarios.length} encontrados).`);
      
  } else {
      // CASO B: Reportes Operativos (Stock, Packing, Ajustes) -> TODOS LOS USUARIOS DE LA SUCURSAL
      if (sucursalTarget.includes(',')) {
          const sucs = sucursalTarget.split(',');
          sucs.forEach(s => {
              const mails = getEmailsPorAlmacen_(s.trim());
              destinatarios = [...destinatarios, ...mails];
          });
          destinatarios = [...new Set(destinatarios)]; // Eliminar duplicados
      } else {
          destinatarios = getEmailsPorAlmacen_(sucursalTarget);
      }
      Logger.log(`📧 Reporte ${tipoReporte}: Enviando a equipo sucursal ${sucursalTarget} (${destinatarios.length} dest.)`);
  }
  
  if (destinatarios.length === 0) {
    Logger.log(`⚠️ Salto envío ${tipoReporte} Target ${sucursalTarget}: Sin destinatarios válidos.`);
    return;
  }

  let htmlBody = "";
  let subject = "";
  const hoy = new Date();

  // 2. Selección de Estrategia
  switch (tipoReporte) {
    
    case 'STOCK':
      const dataStock = getReporteStock_({}); // Llama a Controller_Reportes.js
      if (!dataStock || !dataStock.data || dataStock.data.length === 0) return;
      
      const stockRelevante = dataStock.data
          .filter(i => {
             // Acceso seguro a claves numéricas del nuevo reporte de stock
             const s101 = i["05_S101"] || 0;
             const s102 = i["06_S102"] || 0;
             const s202 = i["07_S202"] || 0;
             const s203 = i["08_S203"] || 0;
             const total = i["10_TOTAL"] || 0;

             if (sucursalTarget === '101') return s101 > 0;
             if (sucursalTarget === '102') return s102 > 0;
             if (sucursalTarget === '202') return s202 > 0;
             if (sucursalTarget === '203') return s203 > 0;
             return total > 0;
          })
          .sort((a, b) => (b["10_TOTAL"] || 0) - (a["10_TOTAL"] || 0));

      if (stockRelevante.length === 0) return;
      subject = `📦 Stock Amanecer - Sucursal ${sucursalTarget}`;
      htmlBody = generarHtmlStock_(stockRelevante, sucursalTarget);
      break;

    case 'PACKING_LIST':
      // Usamos el reporte de Auditoría Packing (V16.13)
      const dataPack = getReportePackingList_({ dias: 2, sucursal: sucursalTarget }); 
      if (!dataPack || !dataPack.data || dataPack.data.length === 0) return;
      
      // Filtramos solo alertas o pendientes críticos.
      // FIX: getReportePackingList_ devuelve claves SIN prefijo (ESTADO/AUDIT/DIAS).
      const alertasPacking = dataPack.data.filter(r =>
          String(r["ESTADO"]).includes('DESCARTADO') ||
          String(r["AUDIT"]).includes('ALERTA') ||
          (parseFloat(r["DIAS"]) > 3) // Alerta simple de días
      );
      
      if (alertasPacking.length === 0) return; 
      
      subject = `🚨 Alerta Packing List - ${sucursalTarget} (${alertasPacking.length} Casos)`;
      htmlBody = generarHtmlPacking_(alertasPacking, sucursalTarget);
      break;

    case 'AJUSTES_DIA':
      const dataAj = getReporteAjustes_({ anio: hoy.getFullYear(), mes: hoy.getMonth() }); // Llama a Controller_Reportes.js
      if (!dataAj || !dataAj.data) return;
      
      const hoyString = Utilities.formatDate(hoy, Session.getScriptTimeZone(), "yyyy-MM-dd");
      const ajustesHoy = dataAj.data.filter(r => {
          // Ajustar claves según retorno de getReporteAjustes_
          return String(r["1_FECHA"]) === hoyString && String(r["2_SUC"]) === String(sucursalTarget);
      });
      if (ajustesHoy.length === 0) return;
      subject = `📉 Ajustes de Inventario Hoy - ${sucursalTarget}`;
      htmlBody = generarHtmlAjustes_(ajustesHoy, sucursalTarget);
      break;

    case 'AUDIT_ENTRADAS':
      const dataAudit = getReporteAuditoriaERP_(/^\d+$/.test(String(sucursalTarget)) ? { sucursal: String(sucursalTarget) } : {}); // Llama a Controller_Reportes.js
      if (!dataAudit || !dataAudit.data || dataAudit.data.length === 0) return;
      
      // Estados de Controller_AuditoriaRecepciones que piden revisar la factura del proveedor.
      const ESTADOS_ALERTA = ['BRECHA', 'EN WMS SIN ERP', 'SIN REGISTRO WMS', 'CANCELADA CON ENTRADA ERP'];
      const pendientesWMS = dataAudit.data.filter(i => ESTADOS_ALERTA.indexOf(String(i['05_ESTADO'])) >= 0);

      if (pendientesWMS.length === 0) return;
      subject = `🛡️ Auditoría Entradas ERP - ${sucursalTarget}`;
      htmlBody = generarHtmlAuditEntradas_(pendientesWMS, sucursalTarget);
      break;

    case 'CALIDAD_ABC':
      let filtrosABC = {
          anio: hoy.getFullYear(),
          mes: '', 
          sucursal: sucursalTarget 
      };
      
      let resultadoABC = getDashboardCalidad_(filtrosABC); // Llama a Controller_Monitor.js
      let tituloReporte = `Reporte ${frecuencia} de Calidad Inventario (YTD ${hoy.getFullYear()})`;
      let mensajeAlerta = "";

      if (!resultadoABC || !resultadoABC.items || resultadoABC.items.length === 0) {
          filtrosABC = { anio: '', mes: '', sucursal: sucursalTarget };
          resultadoABC = getDashboardCalidad_(filtrosABC);
          
          if (resultadoABC && resultadoABC.items && resultadoABC.items.length > 0) {
              tituloReporte = `Reporte Histórico 12 Meses (Sin actividad reciente)`;
              mensajeAlerta = "⚠️ <strong>ALERTA DE GESTIÓN:</strong> Sin actividad reciente. Se muestra histórico 12M.";
          }
      }
      
      subject = `📊 [WMS] ${tituloReporte} - ${sucursalTarget}`;
      htmlBody = generarHtmlCalidadABC_(resultadoABC, sucursalTarget, tituloReporte, mensajeAlerta);
      break;
  }

  // 3. Enviar Correo
  if (htmlBody) {
    MailApp.sendEmail({
      to: destinatarios.join(','),
      subject: subject,
      htmlBody: htmlBody
    });
    Logger.log(`📧 Correo enviado a ${destinatarios.length} destinatarios.`);
  }
}

/**
 * HELPER: Obtener correos de usuarios con acceso a un almacén específico.
 * Devuelve emails de todos los usuarios activos cuyo campo Almacenes contiene almacenId.
 */
function getEmailsDeAlmacen_(almacenId) {
  try {
    const ss = getWmsSheet_();
    const sheet = ss.getSheetByName('WMS_Usuarios');
    if (!sheet) return [];
    const data = sheet.getDataRange().getValues();
    const emails = [];
    for (let i = 1; i < data.length; i++) {
      const row = data[i];
      const activo  = (row[5] === true || String(row[5]).toUpperCase() === 'TRUE');
      const email   = String(row[7]).trim();
      const almacenes = String(row[3]).split(',').map(a => a.trim());
      if (activo && email.includes('@') && almacenes.includes(String(almacenId).trim())) {
        emails.push(email);
      }
    }
    return [...new Set(emails)];
  } catch (e) { return []; }
}

/**
 * HELPER: Obtener Correos de Administradores
 */
function getEmailsAdminsOnly_() {
  try {
    const ss = getWmsSheet_();
    const sheet = ss.getSheetByName('WMS_Usuarios');
    if (!sheet) return [];
    
    const data = sheet.getDataRange().getValues();
    const emails = [];
    
    for (let i = 1; i < data.length; i++) {
        const row = data[i];
        const rol = String(row[4]).toUpperCase().trim();
        const activo = (row[5] === true || String(row[5]).toUpperCase() === 'TRUE');
        const email = String(row[7]).trim();
        
        if (activo && rol === 'ADMIN' && email.includes('@')) {
            emails.push(email);
        }
    }
    return [...new Set(emails)];
  } catch (e) {
    return [];
  }
}


/**
 * ----------------------------------------------------------------------------
 * 3. GENERADORES DE HTML (TEMPLATES)
 * ----------------------------------------------------------------------------
 */

function generarHtmlStock_(data, sucursal) {
  const items = data.slice(0, 50);
  let rows = "";
  items.forEach(i => {
    let stockLocal = 0;
    // Mapeo claves V16.7
    if (sucursal === '101') stockLocal = i["05_S101"];
    else if (sucursal === '102') stockLocal = i["06_S102"];
    else if (sucursal === '202') stockLocal = i["07_S202"];
    else if (sucursal === '203') stockLocal = i["08_S203"];
    
    rows += `
      <tr style="border-bottom: 1px solid #eee;">
        <td style="padding:5px; font-size:11px; font-family:monospace;">${i["02_ID"]}</td>
        <td style="padding:5px; font-size:11px;">${i["01_DESC"]}</td>
        <td style="padding:5px; font-size:11px; text-align:right; color:#64748b;">${i["98_LINEA"] || '-'}</td>
        <td style="padding:5px; font-size:12px; font-weight:bold; text-align:right; color:#1e40af;">${formatNum_(stockLocal)}</td>
      </tr>`;
  });

  return `
    <div style="font-family: Arial, sans-serif; color: #333;">
      <h3 style="color: #2563eb; border-bottom: 2px solid #2563eb; padding-bottom: 5px;">📦 Top 50 Stock - Sucursal ${sucursal}</h3>
      <p style="font-size: 11px; color: #666;">Corte: ${new Date().toLocaleString()}</p>
      <table style="width: 100%; border-collapse: collapse; margin-top: 10px;">
        <thead style="background-color: #f8fafc; text-align: left; font-size: 10px; color: #475569;">
          <tr>
            <th style="padding:8px;">SKU</th>
            <th style="padding:8px;">Producto</th>
            <th style="padding:8px; text-align:right;">Línea</th>
            <th style="padding:8px; text-align:right;">Cant.</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function generarHtmlPacking_(data, sucursal) {
  let rows = "";
  // Mapeo Claves V16.13 (Controller_Reportes.js)
  // "01_CHOFER", "03_FECHA", "04_PACKING", "10_DESC", "12_C_CONF", "13_C_FACT", "08_ESTADO"
  data.forEach(i => {
    rows += `
      <tr style="border-bottom: 1px solid #fee2e2; background-color: #fff1f2;">
        <td style="padding:5px; font-size:11px;">${i["03_FECHA"]}</td>
        <td style="padding:5px; font-size:11px;">${i["04_PACKING"]}</td>
        <td style="padding:5px; font-size:11px;">${i["01_CHOFER"]}</td>
        <td style="padding:5px; font-size:11px;">${i["10_DESC"]}</td>
        <td style="padding:5px; font-size:11px; text-align:right;">${formatNum_(i["12_C_CONF"])} / ${formatNum_(i["13_C_FACT"])}</td>
        <td style="padding:5px; font-size:11px; color:#dc2626; font-weight:bold;">${i["08_ESTADO"]}</td>
      </tr>`;
  });

  return `
    <div style="font-family: Arial, sans-serif; color: #333;">
      <h3 style="color: #dc2626; border-bottom: 2px solid #dc2626; padding-bottom: 5px;">🚨 Alertas Packing List</h3>
      <table style="width: 100%; border-collapse: collapse; border: 1px solid #fecaca; margin-top: 10px;">
        <thead style="background-color: #fee2e2; color: #991b1b; font-size: 11px;">
          <tr>
            <th style="padding:8px; text-align:left;">Fecha</th>
            <th style="padding:8px; text-align:left;">Ruta</th>
            <th style="padding:8px; text-align:left;">Chofer</th>
            <th style="padding:8px; text-align:left;">Producto</th>
            <th style="padding:8px; text-align:right;">Conf/Fact</th>
            <th style="padding:8px; text-align:left;">Estado</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function generarHtmlAjustes_(data, sucursal) {
  let rows = "";
  let totalAbs = 0;
  
  // Claves V16.7: "1_FECHA", "2_SUC", "3_MOTIVO", "4_PROD", "5_CANT", "6_USER"
  data.forEach(i => {
    // Nota: El reporte de ajustes actual (getReporteAjustes_) no devuelve valor monetario
    // por seguridad, así que mostramos solo cantidad.
    const cant = i["5_CANT"];
    totalAbs += Math.abs(cant);
    const color = cant < 0 ? "#dc2626" : "#16a34a";
    
    rows += `
      <tr style="border-bottom: 1px solid #eee;">
        <td style="padding:5px; font-size:11px;">${i["3_MOTIVO"]}</td>
        <td style="padding:5px; font-size:11px;">${i["4_PROD"]}</td>
        <td style="padding:5px; font-size:11px; text-align:right;">${i["6_USER"]}</td>
        <td style="padding:5px; font-size:12px; font-weight:bold; text-align:right; color:${color};">${formatNum_(cant)}</td>
      </tr>`;
  });

  return `
    <div style="font-family: Arial, sans-serif; color: #333;">
      <h3 style="color: #ea580c; border-bottom: 2px solid #ea580c; padding-bottom: 5px;">📉 Ajustes de Inventario - Hoy</h3>
      <p style="font-size: 11px;">Total Movimiento Absoluto (Unidades): <strong>${formatNum_(totalAbs)}</strong></p>
      <table style="width: 100%; border-collapse: collapse; margin-top: 10px;">
        <thead style="background-color: #fff7ed; color: #9a3412; font-size: 11px;">
          <tr>
            <th style="padding:8px; text-align:left;">Motivo</th>
            <th style="padding:8px; text-align:left;">Producto</th>
            <th style="padding:8px; text-align:right;">Usuario</th>
            <th style="padding:8px; text-align:right;">Cant.</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function generarHtmlAuditEntradas_(data, sucursal) {
  let rows = "";
  // Claves de Controller_AuditoriaRecepciones
  const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  data.forEach(i => {
    rows += `
      <tr style="border-bottom: 1px solid #eee;">
        <td style="padding:5px; font-size:11px;">${esc(i["01_FECHA"])}</td>
        <td style="padding:5px; font-size:11px; font-weight:bold;">${esc(i["06_ENTRY_IDS"])}<br><span style="font-weight:normal; color:#666;">${esc(i["07_CONTEO"])}</span></td>
        <td style="padding:5px; font-size:11px;">${esc(i["02_ARTICULO"])} ${esc(i["03_DESCRIPCION"])}<br><span style="color:#666;">${esc(i["13_PROVEEDOR"])}</span></td>
        <td style="padding:5px; font-size:11px;">ERP ${esc(i["10_QTY_ERP_TOT"])} · WMS ${esc(i["11_QTY_WMS"])}</td>
        <td style="padding:5px; font-size:11px; color:#dc2626; font-weight:bold;">${esc(i["05_ESTADO"])}<br><span style="font-weight:normal; color:#333;">${esc(i["21_LECTURA"])}</span></td>
      </tr>`;
  });

  return `
    <div style="font-family: Arial, sans-serif; color: #333;">
      <h3 style="color: #7c3aed; border-bottom: 2px solid #7c3aed; padding-bottom: 5px;">🛡️ Auditoría de Entradas ERP</h3>
      <table style="width: 100%; border-collapse: collapse; margin-top: 10px;">
        <thead style="background-color: #f3e8ff; color: #6b21a8; font-size: 11px;">
          <tr>
            <th style="padding:8px; text-align:left;">Fecha</th>
            <th style="padding:8px; text-align:left;">Entrada ERP / Recepción WMS</th>
            <th style="padding:8px; text-align:left;">Artículo y proveedor</th>
            <th style="padding:8px; text-align:left;">Cantidades</th>
            <th style="padding:8px; text-align:left;">Estado y qué revisar</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function generarHtmlCalidadABC_(data, sucursal, titulo, alertaOpcional) {
  const totalItems = data.items ? data.items.length : 0;
  const itemsA = data.resumen ? data.resumen.A : 0;
  const itemsB = data.resumen ? data.resumen.B : 0;
  
  const bloqueAlerta = alertaOpcional ? `
    <div style="background-color: #fef2f2; border: 1px solid #fecaca; color: #b91c1c; padding: 15px; margin-bottom: 20px; border-radius: 6px; font-size: 12px; text-align: center;">
        ${alertaOpcional}
    </div>
  ` : "";

  let rows = "";
  
  if (totalItems > 0) {
      const topItems = data.items.slice(0, 500);
      
      topItems.forEach(i => {
        let colorClase = "#64748b"; 
        let bgClase = "#f1f5f9";
        if (i.clase_abc === 'A') { colorClase = "#b91c1c"; bgClase = "#fef2f2"; } 
        if (i.clase_abc === 'B') { colorClase = "#c2410c"; bgClase = "#fff7ed"; } 

        const bultos = i.impactoBultos;
        const colorBultos = bultos < 0 ? "#dc2626" : "#334155";
        const dinero = i.impactoDinero;

        const histM1 = i.impM1 !== 0 ? `<span style="color:#64748b; font-size:9px;">M-1: ${formatNum_(i.impM1)}</span><br>` : "";
        const histM2 = i.impM2 !== 0 ? `<span style="color:#94a3b8; font-size:9px;">M-2: ${formatNum_(i.impM2)}</span>` : "";

        rows += `
          <tr style="border-bottom: 1px solid #eee;">
            <td style="padding:8px; text-align:center;">
                <span style="background-color:${bgClase}; color:${colorClase}; padding:2px 6px; border-radius:4px; font-weight:bold; font-size:10px;">${i.clase_abc}</span>
            </td>
            <td style="padding:8px;">
                <div style="font-weight:bold; font-size:11px; color:#334155;">${i.descripcion}</div>
                <div style="font-size:10px; color:#94a3b8; font-family:monospace;">${i.articuloId}</div>
            </td>
            <td style="padding:8px; text-align:right;">
                ${histM1}${histM2}
            </td>
            <td style="padding:8px; text-align:right; font-weight:bold; font-size:12px; color:${colorBultos};">
                ${formatNum_(bultos)}
            </td>
            <td style="padding:8px; text-align:right; font-size:11px; color:#64748b;">
                ${formatMoney_(dinero)}
            </td>
          </tr>`;
      });
  } else {
      rows = `<tr><td colspan="5" style="padding:20px; text-align:center; color:#94a3b8; font-style:italic;">No hay datos para mostrar en este periodo.</td></tr>`;
  }

  return `
    <div style="font-family: 'Segoe UI', Arial, sans-serif; background-color: #f8fafc; padding: 20px;">
      <div style="max-width: 700px; margin: 0 auto; background-color: white; border-radius: 8px; overflow: hidden; border: 1px solid #e2e8f0;">
        <div style="background-color: #1e293b; padding: 20px; text-align: center;">
          <h2 style="margin: 0; color: white; font-size: 18px;">${titulo}</h2>
          <p style="margin: 5px 0 0 0; color: #94a3b8; font-size: 12px;">Sucursales: ${sucursal}</p>
        </div>
        <div style="padding: 20px;">
            ${bloqueAlerta}
            <div style="display: flex; border: 1px solid #e2e8f0; border-radius: 6px; margin-bottom: 20px;">
                <div style="flex: 1; padding: 10px; text-align: center; border-right: 1px solid #e2e8f0;">
                    <div style="font-size: 9px; font-weight: bold; color: #ef4444; text-transform: uppercase;">Críticos (A)</div>
                    <div style="font-size: 16px; font-weight: 900; color: #1e293b;">${itemsA}</div>
                </div>
                <div style="flex: 1; padding: 10px; text-align: center; border-right: 1px solid #e2e8f0;">
                    <div style="font-size: 9px; font-weight: bold; color: #f97316; text-transform: uppercase;">Riesgo (B)</div>
                    <div style="font-size: 16px; font-weight: 900; color: #1e293b;">${itemsB}</div>
                </div>
                <div style="flex: 1; padding: 10px; text-align: center;">
                    <div style="font-size: 9px; font-weight: bold; color: #64748b; text-transform: uppercase;">Total Items</div>
                    <div style="font-size: 16px; font-weight: 900; color: #1e293b;">${totalItems}</div>
                </div>
            </div>
            <h3 style="margin: 0 0 15px 0; font-size: 13px; color: #334155; text-transform: uppercase; border-bottom: 2px solid #e2e8f0; padding-bottom: 5px;">
                Top 500 Productos (Impacto Bultos)
            </h3>
            <table style="width: 100%; border-collapse: collapse;">
                <thead style="background-color: #f1f5f9; color: #475569; font-size: 10px; text-transform: uppercase;">
                <tr>
                    <th style="padding: 8px; text-align: center; width: 40px;">Clas</th>
                    <th style="padding: 8px; text-align: left;">Producto</th>
                    <th style="padding: 8px; text-align: right;">Historial</th>
                    <th style="padding: 8px; text-align: right;">Total 12M</th>
                    <th style="padding: 8px; text-align: right;">Dinero ($)</th>
                </tr>
                </thead>
                <tbody>${rows}</tbody>
            </table>
        </div>
        <div style="background-color: #f1f5f9; padding: 15px; text-align: center; font-size: 10px; color: #94a3b8;">
          Generado automáticamente por WMS Unified V16
        </div>
      </div>
    </div>
  `;
}

/**
 * ============================================================================
 * REPORTE SEMANAL DE CONTEOS — PDF + EMAIL AUTOMÁTICO
 * ============================================================================
 */
/**
 * Genera y envía el reporte semanal de conteos.
 * @param {number} semana  - Número de semana ISO del año.
 * @param {number} anio    - Año.
 * @param {string} almacenId - ID del almacén a filtrar (ej. '101'). Si es null/undefined, incluye todos.
 */
function generarYEnviarReporteSemanalConteos_(semana, anio, almacenId) {
  const config = getDbConfig_();
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName('WMS_Conteos_Header');
  const shD = ss.getSheetByName('WMS_Conteos_Detalle');

  if (!shH || !shD) {
    Logger.log('❌ Reporte Semanal: No se encontraron las hojas de conteos.');
    return;
  }

  const filtrarPorAlmacen = almacenId && String(almacenId).trim() !== '';
  const almacenLabel = filtrarPorAlmacen
    ? (SUCURSAL_MAP[almacenId] || ('Almacén ' + almacenId))
    : 'Todas las Sucursales';

  // --- 1. CALCULAR RANGO DE FECHAS DE LA SEMANA ---
  const { fechaInicio, fechaFin } = getRangoDeSemana_(semana, anio);
  const fDesde = Utilities.formatDate(fechaInicio, Session.getScriptTimeZone(), 'yyyy-MM-dd');
  const fHasta = Utilities.formatDate(fechaFin,   Session.getScriptTimeZone(), 'yyyy-MM-dd');

  // --- 2. LEER CONTEOS DE LA SEMANA ---
  const dataH = shH.getDataRange().getValues().slice(1);
  const dataD = shD.getDataRange().getValues().slice(1);

  // Mapa de diferencias por conteoId
  const diffMap = {};
  dataD.forEach(r => {
    const cid = String(r[1]).trim();
    if (!diffMap[cid]) diffMap[cid] = { items: 0, conDiff: 0, impacto: 0 };
    diffMap[cid].items++;
    const diff = parseFloat(r[14]) || 0;
    const costo = parseFloat(r[7]) || 0;
    if (Math.abs(diff) > 0.001) {
      diffMap[cid].conDiff++;
      diffMap[cid].impacto += diff * costo;
    }
  });

  const conteosEnSemana = [];
  const skusContadosEnSemana = new Set();

  dataH.forEach(r => {
    const fechaRow = r[1] instanceof Date ? r[1] : new Date(r[1]);
    if (isNaN(fechaRow)) return;
    if (fechaRow < fechaInicio || fechaRow > fechaFin) return;

    const id    = String(r[0]).trim();
    const sucId = String(r[4]).trim();

    // Filtrar por almacén si se especificó
    if (filtrarPorAlmacen && sucId !== String(almacenId).trim()) return;

    const metrics = diffMap[id] || { items: 0, conDiff: 0, impacto: 0 };

    conteosEnSemana.push({
      id:         id,
      padreId:    String(r[14] || '').trim(),   // Para jerarquía master→hijo
      tipo:       String(r[2]),
      referencia: String(r[3]),
      sucursal:   SUCURSAL_MAP[sucId] || ('Almacén ' + sucId),
      fecha:      Utilities.formatDate(fechaRow, Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm'),
      estado:     String(r[5]),
      totalItems: metrics.items,
      itemsDiff:  metrics.conDiff,
      impacto:    metrics.impacto,
      impactoFmt: formatMoney_(metrics.impacto)
    });

    // Registrar SKUs que tuvieron conteo en la semana
    dataD.filter(d => String(d[1]).trim() === id).forEach(d => {
      const artId = String(d[2]).replace(/'/g,'').trim().toUpperCase();
      skusContadosEnSemana.add(sucId + '|' + artId);
    });
  });

  // --- 3. DETALLE DE DIFERENCIAS (top 100 por impacto) ---
  const diferencias = [];
  dataD.forEach(r => {
    const cid = String(r[1]).trim();
    const conteo = conteosEnSemana.find(c => c.id === cid);
    if (!conteo) return;
    const diff = parseFloat(r[14]) || 0;
    if (Math.abs(diff) < 0.001) return;
    const costo = parseFloat(r[7]) || 0;
    const impacto = diff * costo;
    diferencias.push({
      conteoId: cid,
      articuloId: String(r[2]).replace(/'/g,'').trim(),
      descripcion: String(r[3]),
      sucursal: conteo.sucursal,
      teorico: parseFloat(r[6]) || 0,
      fisico:  parseFloat(r[12]) || 0,
      diferencia: diff,
      costoFmt: formatMoney_(costo),
      impacto: impacto,
      impactoFmt: formatMoney_(impacto)
    });
  });
  diferencias.sort((a, b) => Math.abs(b.impacto) - Math.abs(a.impacto));
  const diferenciasTop = diferencias.slice(0, 100);

  // --- 4. PRODUCTOS RECIBIDOS SIN CONTEO ---
  const sinContar = [];
  try {
    // Condición extra de almacén en SQL si se especificó
    const filtroAlmacenSQL = filtrarPorAlmacen ? "AND d.AlmacenID = " + parseInt(almacenId) + " " : "";

    const qRecibidos =
      "SET LANGUAGE Spanish; " +
      "WITH Recibidos AS ( " +
        "SELECT d.ArticuloID, d.AlmacenID, d.Cantidad, d.CostoUltimo, d.MODIFICADO, cm.Nombre AS TipoMov " +
        "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "WHERE cm.Accion = 'Entrada' " +
          "AND (cm.Nombre LIKE '%Compra%' OR cm.Nombre LIKE '%Traslado%' OR cm.Nombre LIKE '%Recep%') " +
          "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fDesde + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fHasta + " 23:59:59', 120) " +
          filtroAlmacenSQL +
        "UNION ALL " +
        "SELECT d.ArticuloID, d.AlmacenID, d.Cantidad, d.CostoUltimo, d.MODIFICADO, cm.Nombre AS TipoMov " +
        "FROM " + config.dbSic + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
        "JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
        "WHERE cm.Accion = 'Entrada' " +
          "AND (cm.Nombre LIKE '%Compra%' OR cm.Nombre LIKE '%Traslado%' OR cm.Nombre LIKE '%Recep%') " +
          "AND d.MODIFICADO >= CONVERT(DATETIME, '" + fDesde + " 00:00:00', 120) " +
          "AND d.MODIFICADO <= CONVERT(DATETIME, '" + fHasta + " 23:59:59', 120) " +
          filtroAlmacenSQL +
      ") " +
      "SELECT r.ArticuloID, MAX(a.Nombre) AS Nombre, MAX(ISNULL(lin.Nombre,'S/L')) AS Linea, " +
        "r.AlmacenID, SUM(r.Cantidad) AS TotalCantidad, MAX(r.CostoUltimo) AS Costo, " +
        "MAX(r.TipoMov) AS TipoMov, MAX(CONVERT(varchar(10), r.MODIFICADO, 120)) AS UltimaFecha " +
      "FROM Recibidos r " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) ON r.ArticuloID = a.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON a.LineaID = lin.LineaID " +
      "GROUP BY r.ArticuloID, r.AlmacenID " +
      "ORDER BY (MAX(r.CostoUltimo) * SUM(r.Cantidad)) DESC";

    const rowsRec = ejecutarConsultaSQL_(qRecibidos);
    rowsRec.forEach(function(row) {
      const sucId = String(row['AlmacenID']).trim();
      const artId = String(row['ArticuloID']).trim().toUpperCase();
      const key = sucId + '|' + artId;
      if (!skusContadosEnSemana.has(key)) {
        const cant  = parseFloat(row['TotalCantidad']) || 0;
        const costo = parseFloat(row['Costo']) || 0;
        sinContar.push({
          articuloId: artId,
          descripcion: String(row['Nombre'] || ''),
          linea: String(row['Linea'] || ''),
          sucursal: SUCURSAL_MAP[sucId] || ('Almacén ' + sucId),
          cantidad: formatNum_(cant),
          costoFmt: formatMoney_(costo),
          valorFmt: formatMoney_(cant * costo),
          tipoMov: String(row['TipoMov'] || ''),
          fecha: String(row['UltimaFecha'] || '')
        });
      }
    });
  } catch (e) {
    Logger.log('⚠ Error consultando recibidos sin contar: ' + e.message);
  }

  // --- 5. KPIs GLOBALES + RESUMEN POR TIPO ---
  const totalImpacto   = diferencias.reduce((s, d) => s + d.impacto, 0);
  const conteosConDiff = conteosEnSemana.filter(c => c.itemsDiff > 0).length;
  const conteosOK      = conteosEnSemana.filter(c => c.itemsDiff === 0 && ESTADOS_CERRADOS.has(c.estado) && !c.estado.includes('Cancel')).length;

  // Resumen por tipo de tarea
  const TIPOS_REPORTE = ['Recepcion', 'Ciclico', 'Recuento'];
  const resumenPorTipo = {};
  TIPOS_REPORTE.forEach(function(t) {
    resumenPorTipo[t] = { total: 0, ok: 0, conDiff: 0, cancelado: 0, abierto: 0, impacto: 0, impactoFmt: '' };
  });
  conteosEnSemana.forEach(function(c) {
    const key = TIPOS_REPORTE.includes(c.tipo) ? c.tipo : 'Ciclico';
    const r   = resumenPorTipo[key];
    r.total++;
    r.impacto += c.impacto;
    if (c.estado.includes('Cancel'))                                              r.cancelado++;
    else if (c.itemsDiff > 0)                                                     r.conDiff++;
    else if (ESTADOS_CERRADOS.has(c.estado))                                      r.ok++;
    else                                                                           r.abierto++;
  });
  TIPOS_REPORTE.forEach(function(t) { resumenPorTipo[t].impactoFmt = formatMoney_(resumenPorTipo[t].impacto); });

  // Jerarquía master→hijo: separar masters (padreId vacío) de hijos
  const mastersMap = {};
  conteosEnSemana.forEach(function(c) {
    if (!c.padreId) mastersMap[c.id] = { master: c, hijos: [] };
  });
  conteosEnSemana.forEach(function(c) {
    if (c.padreId && mastersMap[c.padreId]) mastersMap[c.padreId].hijos.push(c);
    else if (c.padreId && !mastersMap[c.padreId]) mastersMap[c.id] = { master: c, hijos: [] }; // Huérfano → tratar como master
  });
  const conteosJerarquicos = Object.values(mastersMap).sort(function(a, b) {
    return a.master.tipo.localeCompare(b.master.tipo) || a.master.id.localeCompare(b.master.id);
  });

  const reportData = {
    semana:       semana,
    anio:         anio,
    periodoDesde: fDesde,
    periodoHasta: fHasta,
    sucursales:   almacenLabel,
    almacenId:    almacenId || '',
    generadoEn:   Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'dd/MM/yyyy HH:mm'),
    kpi: {
      totalConteos:   conteosEnSemana.length,
      finalizados:    conteosOK,
      conDiferencias: conteosConDiff,
      impactoTotal:   formatMoney_(totalImpacto),
      sinContar:      sinContar.length
    },
    resumenPorTipo:    resumenPorTipo,       // Nuevo: tabla resumen por tipo
    conteosJerarquicos: conteosJerarquicos, // Nuevo: masters con sus hijos
    conteos:     conteosEnSemana,           // Mantener para compatibilidad
    diferencias: diferenciasTop,
    sinContar:   sinContar
  };

  // --- 6. GENERAR PDF ---
  const template = HtmlService.createTemplateFromFile('PDF_Template_Semanal');
  template.data = reportData;
  const htmlContent = template.evaluate().getContent();
  const blob = Utilities.newBlob(htmlContent, 'text/html', 'ReporteSemanal.html');
  const sufijoPDF = filtrarPorAlmacen ? '_A' + almacenId : '_GLOBAL';
  const pdf  = blob.getAs('application/pdf')
                   .setName('WMS_Reporte_Semanal_S' + semana + '_' + anio + sufijoPDF + '.pdf');

  // --- 7. ENVIAR: si hay almacén específico → usuarios de ese almacén; si no → solo admins ---
  const destinatarios = filtrarPorAlmacen
    ? getEmailsDeAlmacen_(almacenId)
    : getEmailsAdminsOnly_();

  if (destinatarios.length === 0) {
    Logger.log('⚠ Reporte Semanal ' + almacenLabel + ': Sin destinatarios.');
    return;
  }

  const asunto = '[WMS] Reporte Semanal S' + semana + '/' + anio + ' — ' + almacenLabel +
                 ' (' + conteosEnSemana.length + ' conteos, ' + sinContar.length + ' sin contar)';
  const cuerpo = 'Reporte Semanal de Conteos — Semana ' + semana + ' / ' + anio + '\n' +
                 'Almacén: ' + almacenLabel + '\n\n' +
                 '• Total conteos: '          + conteosEnSemana.length + '\n' +
                 '• Con diferencias: '        + conteosConDiff + '\n' +
                 '• Impacto financiero: '     + formatMoney_(totalImpacto) + '\n' +
                 '• Prods. recibidos sin contar: ' + sinContar.length + '\n\n' +
                 'WMS DPE Unified V16';

  MailApp.sendEmail({
    to: destinatarios.join(','),
    subject: asunto,
    body: cuerpo,
    attachments: [pdf]
  });

  Logger.log('✅ Reporte S' + semana + '/' + anio + ' [' + almacenLabel + '] → ' + destinatarios.length + ' destinatarios.');
}

/**
 * Calcula el número de semana ISO (1–53) de una fecha dada.
 * Definición ISO 8601: la semana comienza el lunes y la semana 1 contiene el primer jueves del año.
 */
function calcularSemanaISO_(fecha) {
  const d = new Date(Date.UTC(fecha.getFullYear(), fecha.getMonth(), fecha.getDate()));
  const dayNum = d.getUTCDay() || 7;          // 1=Lun … 7=Dom
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);  // Mover al jueves de la misma semana ISO
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil((((d - yearStart) / 86400000) + 1) / 7);
}

/**
 * Calcula el rango lunes–domingo de una semana ISO del año.
 * Usa UTC para evitar desfases de zona horaria en Apps Script.
 * Guard: si semana/anio son inválidos devuelve la semana actual.
 */
function getRangoDeSemana_(semana, anio) {
  // Guard contra NaN / undefined (evita retornar epoch 1969-12-31)
  const s = parseInt(semana);
  const y = parseInt(anio);
  if (isNaN(s) || isNaN(y) || s < 1 || s > 53) {
    const hoy = new Date();
    return getRangoDeSemana_(calcularSemanaISO_(hoy), hoy.getFullYear());
  }

  // Lunes de la semana ISO 1 del año (jan4 siempre cae en la semana 1)
  const jan4 = new Date(Date.UTC(y, 0, 4));
  const dayOfWeek = (jan4.getUTCDay() || 7);  // 1=Lun … 7=Dom
  const lunes1 = new Date(jan4);
  lunes1.setUTCDate(jan4.getUTCDate() - (dayOfWeek - 1));

  const fechaInicio = new Date(lunes1);
  fechaInicio.setUTCDate(lunes1.getUTCDate() + (s - 1) * 7);
  fechaInicio.setUTCHours(0, 0, 0, 0);

  const fechaFin = new Date(fechaInicio);
  fechaFin.setUTCDate(fechaInicio.getUTCDate() + 6);
  fechaFin.setUTCHours(23, 59, 59, 999);

  return { fechaInicio, fechaFin };
}

// Helpers locales para formato
function formatNum_(n) { return new Intl.NumberFormat('en-US').format(n); }
function formatMoney_(n) { return new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(n); }