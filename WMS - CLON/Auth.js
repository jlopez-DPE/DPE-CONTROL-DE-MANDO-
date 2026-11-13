/**
 * ============================================================================
 * WMS UNIFIED V10.1 - MÓDULO DE AUTENTICACIÓN Y USUARIOS (Auth.gs)
 * ============================================================================
 * Responsabilidad: Validar credenciales, leer roles y gestionar permisos.
 */

const SHEET_USUARIOS = 'WMS_Usuarios';

/**
 * Valida usuario y contraseña contra la hoja de configuración.
 * Usado por el Modal de Login en Frontend.
 * * @param {string} u - Usuario (ID)
 * @param {string} p - Contraseña
 * @return {Object} { success: boolean, msg: string, user: Object }
 */
function verificarCredenciales(u, p) {
  const ss = getWmsSheet(); // De Config.gs
  const hoja = ss.getSheetByName(SHEET_USUARIOS);
  
  if (!hoja) {
    return { success: false, msg: "Error Crítico: No existe la hoja " + SHEET_USUARIOS };
  }
  
  // Obtener datos (evitando cabecera)
  const data = hoja.getDataRange().getValues();
  // Estructura Hoja: [0]ID, [1]Nombre, [2]Pass, [3]Almacenes, [4]Rol, [5]Activo, [6]Vistas
  
  // Búsqueda insensible a mayúsculas
  const targetUser = String(u).toUpperCase().trim();
  const userRow = data.find(r => String(r[0]).toUpperCase().trim() === targetUser);
  
  if (!userRow) {
    return { success: false, msg: "Usuario no encontrado." };
  }
  
  const isActive = userRow[5]; // Col F
  const storedPass = String(userRow[2]); // Col C
  
  if (!isActive) {
    return { success: false, msg: "El usuario está inactivo. Contacte al administrador." };
  }
  
  if (storedPass !== String(p)) {
    return { success: false, msg: "Contraseña incorrecta." };
  }

  // Parseo de Almacenes (CSV a Array)
  // Soporta dos formatos:
  //   Texto:  "101, 102, 202, 203"  → split por coma
  //   Número: 101102  (Sheets lo guarda como número con separador de miles) → regex /\d{3}/g
  const rawAlm = String(userRow[3] || '').trim();
  let almacenes;
  if (rawAlm.includes(',')) {
    // Formato texto con comas: "101,102,202,203"
    almacenes = rawAlm.split(',').map(s => s.trim()).filter(Boolean);
  } else {
    // Número concatenado (p.ej. 101102 → ["101","102"])
    // Todos los IDs de almacén son 3 dígitos (101,102,202,203)
    almacenes = rawAlm.match(/\d{3}/g) || (rawAlm ? [rawAlm] : []);
  }

  // Parseo de Vistas/Permisos
  // Ejemplo: "dashboard,conteo"
  const vistasRaw = String(userRow[6] || '').toLowerCase().split(',').map(s => s.trim());
  const vistas = (vistasRaw.length > 0 && vistasRaw[0] !== '')
                 ? vistasRaw
                 : ['dashboard', 'recepcion', 'conteo', 'ciclico', 'logistica']; // Default fallback

  // Email + VerMoneda: buscar dinámicamente por cabecera
  const headerRow = data[0] || [];
  const emailIdx = headerRow.findIndex(h => String(h).toUpperCase().trim() === 'EMAILNOTIFICACION');
  const email = emailIdx >= 0 ? String(userRow[emailIdx] || '') : '';
  const rolU = String(userRow[4] || '').trim();
  const verMoneda = _calcularVerMoneda(rolU, headerRow, userRow);
  const verIA     = _calcularVerIA(rolU, headerRow, userRow);   // C6: ¿puede usar Sugerencias IA?

  // Token de sesión (server-side): mapea token → {id, verMoneda, verIA} en caché (6h).
  // El cliente lo envía en cada llamada de reporte; el permiso NO se confía del cliente.
  const token = Utilities.getUuid();
  try {
    CacheService.getScriptCache().put('wms_tok_' + token,
      JSON.stringify({ id: String(userRow[0]).trim(), verMoneda: verMoneda, verIA: verIA, almacenes: almacenes }), 21600);
  } catch (e) {}

  return {
    success: true,
    user: {
      id: String(userRow[0]).trim(),         // Siempre string para comparaciones consistentes
      name: userRow[1],
      almacenes: almacenes,
      rol: rolU,                             // Trimmed; comparaciones usan .toUpperCase()
      vistas: vistas,
      email: email,
      verMoneda: verMoneda,                  // ¿puede ver valores en moneda?
      verIA: verIA,                          // C6: ¿puede usar Sugerencias IA? (UX; el gate real es server-side)
      token: token
    }
  };
}

/**
 * Determina si un usuario puede ver valores en MONEDA (RD$/costos).
 * Regla: columna 'VerMoneda' explícita (TRUE/FALSE) manda; si está vacía, por ROL
 * (ADMIN, GERENCIA, FINANZAS, COMPRAS ven; ALMACEN y demás NO).
 */
function _calcularVerMoneda(rol, headerRow, userRow) {
  const ROLES_MONEDA = ['ADMIN', 'GERENCIA', 'FINANZAS', 'COMPRAS'];
  const idx = (headerRow || []).findIndex(h => String(h).toUpperCase().trim() === 'VERMONEDA');
  if (idx >= 0) {
    const raw = String(userRow[idx] == null ? '' : userRow[idx]).toUpperCase().trim();
    if (raw === 'TRUE' || raw === 'SI' || raw === 'SÍ' || raw === '1') return true;
    if (raw === 'FALSE' || raw === 'NO' || raw === '0') return false;
  }
  return ROLES_MONEDA.indexOf(String(rol).toUpperCase().trim()) >= 0;
}

/**
 * C6: Determina si un usuario puede USAR las Sugerencias IA.
 * Mismo criterio que moneda por defecto (ADMIN, GERENCIA, FINANZAS, COMPRAS),
 * con override por columna opcional 'VerIA' (TRUE/FALSE) en WMS_Usuarios.
 * Se gatea igual que moneda porque la IA razona sobre datos agregados que
 * incluyen magnitudes financieras; roles de piso (ALMACEN) no la usan.
 */
function _calcularVerIA(rol, headerRow, userRow) {
  const ROLES_IA = ['ADMIN', 'GERENCIA', 'FINANZAS', 'COMPRAS'];
  const idx = (headerRow || []).findIndex(h => String(h).toUpperCase().trim() === 'VERIA');
  if (idx >= 0) {
    const raw = String(userRow[idx] == null ? '' : userRow[idx]).toUpperCase().trim();
    if (raw === 'TRUE' || raw === 'SI' || raw === 'SÍ' || raw === '1') return true;
    if (raw === 'FALSE' || raw === 'NO' || raw === '0') return false;
  }
  return ROLES_IA.indexOf(String(rol).toUpperCase().trim()) >= 0;
}

/**
 * Server-side: ¿el token de sesión tiene permiso de ver moneda? (no confía en el cliente)
 */
function _tokenPuedeVerMoneda(token) {
  if (!token) return false;
  try {
    const raw = CacheService.getScriptCache().get('wms_tok_' + String(token));
    if (!raw) return false;
    return JSON.parse(raw).verMoneda === true;
  } catch (e) { return false; }
}

/**
 * C6 · Server-side: ¿el token de sesión tiene permiso de usar IA? (no confía en el cliente)
 */
function _tokenPuedeVerIA(token) {
  if (!token) return false;
  try {
    const raw = CacheService.getScriptCache().get('wms_tok_' + String(token));
    if (!raw) return false;
    return JSON.parse(raw).verIA === true;
  } catch (e) { return false; }
}

/**
 * Server-side: almacenes permitidos según el token (para validar el scope del Dashboard).
 * Devuelve [] si no hay token válido.
 */
function _tokenAlmacenes(token) {
  if (!token) return [];
  try {
    const raw = CacheService.getScriptCache().get('wms_tok_' + String(token));
    if (!raw) return [];
    const a = JSON.parse(raw).almacenes;
    return Array.isArray(a) ? a.map(String) : [];
  } catch (e) { return []; }
}

/**
 * Recupera los almacenes permitidos para un usuario específico.
 * Útil para filtrar tareas en el backend sin confiar ciegamente en el frontend.
 * * @param {string} usuarioId 
 * @return {Array<string>} Lista de IDs de almacén (ej: ['101', '102'])
 */
function getPermisosUsuario(usuarioId) {
  const ss = getWmsSheet();
  const hoja = ss.getSheetByName(SHEET_USUARIOS);
  if (!hoja) return [];
  
  const data = hoja.getDataRange().getValues();
  const targetUser = limpiarID(usuarioId); // De Config.gs
  
  const user = data.find(r => limpiarID(r[0]) === targetUser);
  
  // Si existe y está activo (Col 5) -> retornar Almacenes (Col 3)
  if (user && user[5]) {
    const rawAlm = String(user[3] || '').trim();
    if (rawAlm.includes(',')) {
      return rawAlm.split(',').map(s => s.trim()).filter(Boolean);
    } else {
      // Número concatenado (p.ej. 101102 → ["101","102"])
      return rawAlm.match(/\d{3}/g) || (rawAlm ? [rawAlm] : []);
    }
  }

  return [];
}

/**
 * Obtiene los emails de los usuarios para notificaciones.
 * CORREGIDO: Busca específicamente la columna 'EmailNotificacion'.
 */
function getEmailsPorAlmacen(almacenId) {
  const ss = getWmsSheet();
  const hoja = ss.getSheetByName('WMS_Usuarios');
  if (!hoja) {
    Logger.log("❌ Error: No se encuentra la hoja WMS_Usuarios");
    return [];
  }
  
  const data = hoja.getDataRange().getValues();
  if (data.length <= 1) return [];

  // 1. Mapeo dinámico de columnas (para evitar errores si mueves columnas)
  const headers = data[0].map(h => String(h).toUpperCase().trim());
  const idxEmail = headers.indexOf('EMAILNOTIFICACION'); // Nombre exacto de tu columna (col H)
  const idxAlmacen = headers.indexOf('ALMACENES');
  const idxRol = headers.indexOf('ROL');
  const idxActivo = headers.indexOf('ACTIVO');

  if (idxEmail === -1) {
    Logger.log("❌ Error: No se encuentra la columna 'EmailNotificacion' en WMS_Usuarios");
    return [];
  }

  const emails = [];
  const target = String(almacenId).trim();

  // 2. Recorrer filas
  for (let i = 1; i < data.length; i++) {
    const row = data[i];
    
    // Verificar si está activo (True o "TRUE")
    const isActive = (row[idxActivo] === true || String(row[idxActivo]).toUpperCase() === 'TRUE');
    
    if (isActive) {
      const rol = String(row[idxRol]).toUpperCase();
      const permisosStr = String(row[idxAlmacen]);
      
      // Lógica: Es Admin O tiene el almacén en su lista (ej: "101,102" o número 101102)
      const almList = permisosStr.includes(',')
        ? permisosStr.split(',').map(s => s.trim())
        : (permisosStr.match(/\d{3}/g) || [permisosStr]);
      const tieneAcceso = (rol === 'ADMIN') || almList.includes(target);
      
      if (tieneAcceso) {
        const mail = String(row[idxEmail]).trim();
        if (mail && mail.includes('@')) {
          emails.push(mail);
        }
      }
    }
  }
  
  const unicos = [...new Set(emails)];
  Logger.log(`📧 Emails encontrados para almacén ${almacenId}: ${unicos.join(', ')}`);
  return unicos;
}

function probarNuevoWebService() {
  // La URL sale de las propiedades, no escrita aqui: antes esta funcion de prueba
  // seguia apuntando al servidor viejo aunque el proyecto ya estuviera migrado.
  const _base = PropertiesService.getScriptProperties().getProperty('WS_URL_DPE');
  if (!_base) throw new Error("Falta la propiedad 'WS_URL_DPE'. Ejecuta configurarConexionSIC().");
  const url = _base + "/ExecSpDataSet";
  const miConsultaSQL = "SELECT TOP 5 ArticuloID, Nombre FROM TinvArticulos";
  
  const payload = {
    "conn": "1", 
    "tSQL": miConsultaSQL // Nombre del parámetro corregido
  };

  const options = {
    "method": "post",
    "contentType": "application/x-www-form-urlencoded", 
    "payload": payload,
    "muteHttpExceptions": true,
    "validateHttpsCertificates": false 
  };

  try {
    const response = UrlFetchApp.fetch(url, options);
    Logger.log("Código de estado: " + response.getResponseCode());
    
    const xmlRespuesta = response.getContentText();
    Logger.log("Respuesta XML: " + xmlRespuesta);
    
  } catch (e) {
    Logger.log("Error de conexión: " + e.message);
  }
}
