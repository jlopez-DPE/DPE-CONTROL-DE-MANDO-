/**
 * ============================================================================
 * AUDITORÍA Y CANDADO (Fase 0, tanda 2, bloque E; 30/11/2026)
 * ============================================================================
 * WMS_Auditoria dice quién cambió qué: una fila por cada cambio de verdad, con el antes y el después. Si el valor no
 * cambió, no hay fila (decisión de la dirección del 26/11/2026: no una fila por cada autoguardado).
 *
 * - Solo se le agregan filas, y solo desde aquí (_auditar_), dentro del mismo candado que el cambio que cuenta.
 * - Nace protegida: la editan la cuenta dueña del libro y la cuenta con la que corre el WMS; nadie más.
 * - Viaja en la copia de cada noche (es su respaldo) y el cierre semanal la ignora (extraer_wms.py, IGNORAR).
 * - CasoID: para que M2 anote las acciones de un caso del Centro de mando sin cambiar la hoja después.
 *
 * El candado es el del script, uno para todo el WMS, y se toma SOLO alrededor de la escritura y de su fila de auditoría:
 * lo lento (leer para ubicar, el SIC, Drive, los correos) va fuera. Si está ocupado más de 10 segundos, la acción no se
 * hace y la pantalla dice «Otra persona está guardando. Intenta de nuevo.»
 */

var AUDITORIA_HOJA = 'WMS_Auditoria';
var AUDITORIA_COLUMNAS = ['Fecha', 'UsuarioID', 'Accion', 'ConteoID', 'DetalleID', 'Campo', 'Antes', 'Despues', 'Motivo', 'CasoID'];
var CANDADO_ESPERA_MS = 10000;
var CANDADO_OCUPADO = 'Otra persona está guardando. Intenta de nuevo.';

/**
 * Corre `escribir` con el candado del script y deja asentado lo escrito antes de soltarlo (el siguiente lee lo nuevo).
 * Devuelve lo que devuelva `escribir`. Si el candado sigue ocupado a los 10 segundos, no corre nada y devuelve
 * { success: false, ocupado: true, msg }.
 *
 * `escribir` debe ser corto y no llamar a nada que tome el candado por su cuenta (acceso, turnos, usuarios): el candado
 * del script no se anida, y quien lo suelta dentro lo suelta para todos. Un _conCandado_ dentro de otro sí se puede: el
 * de dentro corre con el candado que ya tiene la llamada y no lo suelta.
 */
var _CANDADO_TOMADO_ = 0;      // cuántos _conCandado_ lleva abiertos esta llamada (cada llamada del navegador empieza en cero)

function _conCandado_(escribir) {
  if (_CANDADO_TOMADO_ > 0) {
    _CANDADO_TOMADO_++;
    try { return escribir(); } finally { _CANDADO_TOMADO_--; }
  }
  var candado = LockService.getScriptLock();
  if (!candado.tryLock(CANDADO_ESPERA_MS)) return { success: false, ocupado: true, msg: CANDADO_OCUPADO };
  _CANDADO_TOMADO_ = 1;
  try {
    var r = escribir();
    SpreadsheetApp.flush();
    return r;
  } finally {
    _CANDADO_TOMADO_ = 0;
    candado.releaseLock();
  }
}

/** La hoja de auditoría. Si no existe, la crea con sus columnas, al final del libro, y la protege. */
function _auditoriaHoja_() {
  var ss = getWmsSheet_(), sh = ss.getSheetByName(AUDITORIA_HOJA);
  if (sh) return sh;
  sh = ss.insertSheet(AUDITORIA_HOJA, ss.getSheets().length);
  sh.getRange(1, 1, 1, AUDITORIA_COLUMNAS.length).setValues([AUDITORIA_COLUMNAS]);
  sh.setFrozenRows(1);
  _auditoriaProteger_(sh);
  return sh;
}

/**
 * Protege la hoja: quedan como editores la cuenta dueña del libro y la cuenta con la que corre el WMS (Google no deja
 * quitar a ninguna de las dos); los demás solo leen. No usa nada que pida un permiso nuevo al proyecto. Si no se puede
 * proteger, lo anota y sigue: la auditoría no se pierde por eso. Devuelve si quedó protegida.
 */
function _auditoriaProteger_(sh) {
  try {
    var p = sh.protect().setDescription('WMS_Auditoria: la escribe el WMS. Solo la cuenta dueña la edita.');
    p.removeEditors(p.getEditors());
    if (p.canDomainEdit()) p.setDomainEdit(false);
    return true;
  } catch (e) {
    Logger.log('WMS_Auditoria quedó sin proteger: ' + e.message);
    return false;
  }
}

/** Un texto que empieza como una fórmula se guarda como texto: lo que escribe una persona no se ejecuta en la hoja. */
function _auditoriaValor_(v) {
  if (v === null || v === undefined) return '';
  if (typeof v === 'string' && /^[=+\-@]/.test(v)) return "'" + v;
  return v;
}

/**
 * Anota en WMS_Auditoria. SIEMPRE dentro de _conCandado_, junto a la escritura que cuenta.
 *   usuario  la sesión (lo que devuelve _sesion_) o el número del usuario
 *   accion   cantidad · finalizar · recuento · ajuste · referencia_sic · cancelar · imprimir · recepcion_fisica · cierre_compras
 *   datos    un cambio, o una lista: { conteoId, detalleId, campo, antes, despues, motivo, casoId }
 * Devuelve cuántas filas agregó.
 */
function _auditar_(usuario, accion, datos) {
  var lista = (Array.isArray(datos) ? datos : [datos]).filter(function (d) { return d && typeof d === 'object'; });
  if (!lista.length) return 0;
  var id = (usuario && typeof usuario === 'object') ? usuario.id : usuario;
  var quien = String(id === null || id === undefined ? '' : id).trim();
  var sh = _auditoriaHoja_(), ahora = new Date();
  lista.forEach(function (d) {
    sh.appendRow([ahora, quien, String(accion || ''), _auditoriaValor_(d.conteoId), _auditoriaValor_(d.detalleId), String(d.campo || ''),
                  _auditoriaValor_(d.antes), _auditoriaValor_(d.despues), _auditoriaValor_(d.motivo), _auditoriaValor_(d.casoId)]);
  });
  return lista.length;
}

/** ¿El mismo valor? «Sin contar» (vacío) no es lo mismo que cero; 12 y «12» sí son lo mismo. */
function _mismoValor_(a, b) {
  var va = (a === null || a === undefined) ? '' : a, vb = (b === null || b === undefined) ? '' : b;
  if (va === vb) return true;
  if (va === '' || vb === '') return false;
  var na = Number(va), nb = Number(vb);
  if (!isNaN(na) && !isNaN(nb)) return na === nb;
  return String(va).trim() === String(vb).trim();
}
