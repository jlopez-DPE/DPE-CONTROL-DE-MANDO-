/**
 * ============================================================================
 * WMS UNIFIED - MÓDULO DE CONFIGURACIÓN Y UTILIDADES (Config.gs)
 * ============================================================================
 * MIGRACIÓN API SOAP: Se eliminó la clase Jdbc.
 * Conexión mediante UrlFetchApp + XmlService hacia el middleware .ASMX.
 * SEGURIDAD: URLs y credenciales protegidas vía PropertiesService.
 */

// --- CONFIGURACIÓN GLOBAL ---
const APP_NAME = "WMS DPE Unified v11.0";
const SCRIPT_TIMEZONE = Session.getScriptTimeZone();

/**
 * Obtiene la configuración desde Script Properties (Variables de entorno).
 * Asegúrate de crear estas propiedades en la configuración del proyecto de Apps Script.
 */
function getDbConfig_() {
  const scriptProps = PropertiesService.getScriptProperties();
  
  const config = {
    wsUrlDpe: scriptProps.getProperty('WS_URL_DPE'),
    wsUrlSic: scriptProps.getProperty('WS_URL_SIC'),
    wsConn: scriptProps.getProperty('WS_CONN') || '0',
    dbDpe: scriptProps.getProperty('DB_NAME_DPE') || 'Edison2020',
    dbSic: scriptProps.getProperty('DB_NAME_SIC') || 'dbSICoptimar',
    folderId: scriptProps.getProperty('DRIVE_FOLDER_ID') || '',
    emailRecipients: scriptProps.getProperty('EMAIL_NOTIFICATIONS') || ''
  };

  if (!config.wsUrlDpe || !config.wsUrlSic) {
    throw new Error("⛔ Error Crítico: Faltan las propiedades 'WS_URL_DPE' o 'WS_URL_SIC' en la configuración del proyecto (Script Properties).");
  }
  
  return config;
}

/**
 * ============================================================================
 * FUNCIÓN CORE: Ejecuta consulta SQL contra el Web Service SOAP (.ASMX)
 * ============================================================================
 * @param {string} sql - Consulta SQL a ejecutar.
 * @param {string} [wsUrlOverride] - Opcional. URL de la API (por defecto DPE).
 * @return {Array<Object>} Array de objetos {columna: valor}.
 */
function ejecutarConsultaSQL_(sql, wsUrlOverride) {
  const config = getDbConfig_();
  // Por defecto usa la URL de DPE, pero permite inyectar la de Optimar si se requiere
  const url = wsUrlOverride || config.wsUrlDpe;
  const conn = config.wsConn;

  // 1. Construir el sobre SOAP estricto (SOAP 1.1)
  const soapPayload = 
    '<?xml version="1.0" encoding="utf-8"?>' +
    '<soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" ' +
    'xmlns:xsd="http://www.w3.org/2001/XMLSchema" ' +
    'xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">' +
      '<soap:Body>' +
        '<ExecSpDataSet xmlns="http://tempuri.org/">' +
          '<conn>' + conn + '</conn>' +
          '<tSQL>' + escapeXml_(sql) + '</tSQL>' +
        '</ExecSpDataSet>' +
      '</soap:Body>' +
    '</soap:Envelope>';

  // 2. Configurar la petición HTTP
  const options = {
    method: 'post',
    contentType: 'text/xml; charset=utf-8',
    headers: {
      'SOAPAction': 'http://tempuri.org/ExecSpDataSet'
    },
    payload: soapPayload,
    muteHttpExceptions: true // Capturar respuestas de error para debug
  };

  // 3. Ejecutar la petición
  const response = UrlFetchApp.fetch(url, options);
  const statusCode = response.getResponseCode();
  const responseText = response.getContentText();

  // 4. Manejo de errores HTTP
  if (statusCode !== 200) {
    // Extraemos el XML del error completo para ver el faultstring de SQL Server
    throw new Error('[WS-HTTP-' + statusCode + '] Error en servidor API: ' + responseText);
  }

  // 5. Parsear XML y extraer datos
  return parsearRespuestaSOAP_(responseText);
}

/**
 * ============================================================================
 * PARSER XML AVANZADO CON NAMESPACES
 * ============================================================================
 * @param {string} xmlText - Texto XML respuesta del ASMX.
 * @return {Array<Object>} Array de objetos para iterar.
 */
function parsearRespuestaSOAP_(xmlText) {
  const doc = XmlService.parse(xmlText);
  const root = doc.getRootElement();

  // Definición de Namespaces críticos
  const soapNs = XmlService.getNamespace('http://schemas.xmlsoap.org/soap/envelope/');
  const tempuriNs = XmlService.getNamespace('http://tempuri.org/');
  const diffgrNs = XmlService.getNamespace('urn:schemas-microsoft-com:xml-diffgram-v1');

  // Navegación DOM
  const body = root.getChild('Body', soapNs);
  if (!body) throw new Error('[WS-PARSE] No se encontró <soap:Body>');

  const dsResponse = body.getChild('ExecSpDataSetResponse', tempuriNs);
  if (!dsResponse) throw new Error('[WS-PARSE] No se encontró <ExecSpDataSetResponse>');

  const dsResult = dsResponse.getChild('ExecSpDataSetResult', tempuriNs);
  if (!dsResult) throw new Error('[WS-PARSE] No se encontró <ExecSpDataSetResult>');

  // Localizar el Diffgram
  let diffgram = dsResult.getChild('diffgram', diffgrNs);
  if (!diffgram) {
    const dataSetWrapper = dsResult.getChild('DataSet', tempuriNs);
    if (dataSetWrapper) {
      diffgram = dataSetWrapper.getChild('diffgram', diffgrNs);
    }
  }

  if (!diffgram) return []; // Sin datos (0 filas)

  // <NewDataSet> no tiene namespace (xmlns="")
  const newDataSetNs = XmlService.getNamespace('');
  const newDataSet = diffgram.getChild('NewDataSet', newDataSetNs);
  if (!newDataSet) return [];

  // Obtener filas dinámicamente
  const rowElements = newDataSet.getChildren();
  const results = [];

  for (let i = 0; i < rowElements.length; i++) {
    const rowEl = rowElements[i];
    const obj = {};
    const cols = rowEl.getChildren();
    
    for (let j = 0; j < cols.length; j++) {
      obj[cols[j].getName()] = cols[j].getText();
    }
    results.push(obj);
  }

  return results;
}

/**
 * Escapa caracteres XML para el payload SOAP.
 */
function escapeXml_(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

/**
 * Helpers y utilidades globales
 */
function getWmsSheet_() {
  return SpreadsheetApp.getActiveSpreadsheet();
}

function limpiarID_(valor) {
  return String(valor || "").trim().toUpperCase().replace(/['"]/g, '').replace(/\s/g, '');
}

function formatDateISO_(date) {
  if (!date) return '';
  return Utilities.formatDate(date, SCRIPT_TIMEZONE, "yyyy-MM-dd HH:mm:ss");
}

function safeFloat_(val) {
  const n = parseFloat(val);
  return isNaN(n) ? 0 : n;
}

/**
 * ============================================================================
 * PRUEBA UNITARIA: Validar Variables de Entorno y Conexión
 * ============================================================================
 * Ejecuta esta función manualmente desde el editor de Apps Script para 
 * confirmar que tus propiedades están bien configuradas y el WS responde.
 */
function TEST_Config_And_Connection_() {
  Logger.log("=== INICIANDO PRUEBA DE CONFIGURACIÓN Y CONEXIÓN ===");
  
  try {
    const config = getDbConfig_();
    Logger.log("✅ Propiedades de Script cargadas:");
    Logger.log("  - WS_URL_DPE: " + config.wsUrlDpe);
    Logger.log("  - WS_URL_SIC: " + config.wsUrlSic);
    
    Logger.log("--- Ejecutando Ping (SELECT TOP 1) a Base de Datos DPE ---");
    const testSql = "SELECT TOP 1 ArticuloID, Nombre FROM TinvArticulos";
    const result = ejecutarConsultaSQL_(testSql, config.wsUrlDpe);
    
    if (result && result.length > 0) {
      Logger.log("✅ Conexión EXITOSA. Parseo XML correcto.");
      Logger.log("📦 Muestra de datos: " + JSON.stringify(result[0]));
    } else {
      Logger.log("⚠️ Conexión establecida, pero no se devolvieron datos. Revisa la tabla.");
    }
    
    Logger.log("=== PRUEBA FINALIZADA CON ÉXITO ===");
  } catch (error) {
    Logger.log("❌ ERROR DURANTE LA PRUEBA:");
    Logger.log(error.message);
  }
}