/**
 * ============================================================================
 * Controller_Usuarios.js — La pestaña «Usuarios y roles» (23/11/2026)
 * ============================================================================
 * Para administrar a los usuarios del WMS desde el WMS: rol, almacenes, pantallas, montos e IA, quitar un bloqueo,
 * pedir una clave nueva, desactivar y crear usuarios. Plan: planificacion/usuarios-roles/plan.md.
 *
 * QUIÉN ENTRA: solo los números de la propiedad del script ADMIN_USUARIOS (si no existe, «1,2»: el dueño del WMS y quien lo opera), y
 * solo si además están activos y son ADMIN. Se revisa aquí en CADA llamada con la sesión (la caché wms_tok_… que da
 * el acceso); el navegador solo esconde el botón.
 *
 * DECISIONES DEL 23/11: roles fijos (los cinco que el código entiende) y, por usuario, pantallas, almacenes, montos
 * e IA; la pestaña puede quitar un bloqueo y pedir una clave nueva, pero nunca muestra ni escribe una clave; las bajas
 * son solo desactivar.
 *
 * LO QUE NO SE NEGOCIA:
 *  - Ninguna respuesta lleva la clave, su huella, su sal ni el código por correo. Solo se dice si hay huella.
 *  - Nadie se deja fuera a sí mismo: no se puede quitar el rol ADMIN, desactivar ni pedir clave a uno mismo, ni dejar
 *    el WMS sin ningún ADMIN activo.
 *  - Se escriben solo las celdas que cambian, con el candado del script, releyendo la fila: si otro la cambió mientras
 *    tanto (la «versión» no coincide), no se guarda.
 *  - Cada cambio queda en la hoja WMS_Usuarios_Cambios (fecha, quién, a quién, qué, antes, después).
 *  - Las columnas base se leen y escriben por su lugar, igual que _accesoUsuario_ (Auth.js): 0 número, 1 nombre,
 *    2 clave en texto, 3 almacenes, 4 rol, 5 activo, 6 pantallas. Las demás, por su nombre.
 *
 * EL NIVEL (25/11/2026, Centro de mando M1): la columna «Nivel» (1 a 6, o vacía) decide la portada de cada persona en el
 * Centro de mando. Se guarda aquí, con el mismo candado y la misma bitácora. La columna se agrega AL FINAL de la hoja la
 * primera vez que hace falta: nunca en medio (Auth.js lee las primeras por su lugar, y el cierre exige las suyas en orden).
 * ============================================================================
 */

var USU_ROLES = {
  ADMIN:    { txt: 'Todo el WMS y todos los almacenes. Ve montos.', pantallas: ['dashboard', 'conteo', 'recepcion', 'ciclico', 'monitor', 'logistica'] },
  COMPRAS:  { txt: 'Cierra las recepciones en Logística. Ve montos.', pantallas: ['dashboard', 'monitor', 'logistica'] },
  ALMACEN:  { txt: 'Cuenta, recibe y anota en Logística. Sin montos.', pantallas: ['conteo', 'recepcion', 'ciclico', 'logistica'] },
  GERENCIA: { txt: 'Mira tableros y reportes. Ve montos.', pantallas: ['dashboard', 'monitor'] },
  FINANZAS: { txt: 'Mira tableros y reportes. Ve montos.', pantallas: ['dashboard', 'monitor'] }
};
var USU_PANTALLAS = ['dashboard', 'conteo', 'recepcion', 'ciclico', 'monitor', 'logistica'];
var USU_HOJA_CAMBIOS = 'WMS_Usuarios_Cambios';
var USU_ADMIN_POR_OMISION = '1,2';
var USU_COL = { id: 0, nombre: 1, clave: 2, almacenes: 3, rol: 4, activo: 5, vistas: 6 };
var USU_RE_ID = /^[A-Za-z0-9][A-Za-z0-9_-]{0,19}$/;
var USU_NO_ES_TUYA = 'Esta pantalla es solo para los administradores de usuarios.';

// ── Quién llama ────────────────────────────────────────────────────────────────

/** Los números que pueden usar la pestaña (propiedad ADMIN_USUARIOS; si no existe, 1 y 2). */
function _usuAdmins_() {
  return (_accesoProp_('ADMIN_USUARIOS') || USU_ADMIN_POR_OMISION).split(',')
    .map(function (s) { return String(s).trim().toUpperCase(); }).filter(Boolean);
}

/** El usuario de la sesión, si puede usar la pestaña: {id, L, fila}; si no, {error}. */
function _usuQuien_(token) {
  // Fase 0, tanda 2 (26/11/2026): la sesión la lee _sesionLeer_ (relee al usuario y la renueva). Un administrador
  // desactivado ya no tiene sesión: se le dice que venció, como a cualquiera.
  var s = _sesionLeer_(token);
  if (!s) return { error: SESION_VENCIDA };
  var id = String(s.id).trim();
  if (_usuAdmins_().indexOf(id.toUpperCase()) < 0 || s.rol !== 'ADMIN') return { error: USU_NO_ES_TUYA };
  // Esta pestaña sí trabaja con la hoja entera (quita bloqueos, pide claves): la lee ella, después de saber quién llama.
  var L = _accesoLibro_();
  var fila = L ? _accesoFilaDeId_(L, id) : -1;
  if (fila < 1 || !_accesoActivo_(L.data[fila][USU_COL.activo]) || _usuRol_(L.data[fila]) !== 'ADMIN') return { error: USU_NO_ES_TUYA };
  return { id: id, L: L, fila: fila };
}

/** Para el menú: ¿esta sesión ve el botón de la pestaña? */
function usuariosAdmPuedo(token) {
  try { return !_usuQuien_(token).error; } catch (e) { return false; }
}

// ── Leer una fila ──────────────────────────────────────────────────────────────

function _usuTexto_(v, largo) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().substring(0, largo || 200); }
function _usuRol_(r) { return String(r[USU_COL.rol] == null ? '' : r[USU_COL.rol]).toUpperCase().trim(); }

/** Almacenes como los lee el acceso: «101, 102» o 101102 pegado (todos son de 3 dígitos). */
function _usuAlmacenes_(v) {
  var raw = String(v == null ? '' : v).trim();
  if (!raw) return [];
  var l = raw.indexOf(',') >= 0 ? raw.split(',').map(function (s) { return s.trim(); }).filter(Boolean) : (raw.match(/\d{3}/g) || [raw]);
  return l.filter(function (x, i) { return l.indexOf(x) === i; });
}

/** Las pantallas de la fila: las que el WMS conoce y las que no (estas se quitan al guardar). */
function _usuPantallas_(v) {
  var l = String(v == null ? '' : v).toLowerCase().split(',').map(function (s) { return s.trim(); }).filter(Boolean);
  return { conocidas: USU_PANTALLAS.filter(function (p) { return l.indexOf(p) >= 0; }),
           raras: l.filter(function (p, i) { return USU_PANTALLAS.indexOf(p) < 0 && l.indexOf(p) === i; }) };
}

/** «Según el rol», «Sí» o «No» de una columna VerMoneda o VerIA (vacía o sin columna = según el rol). */
function _usuSiNo_(L, fila, nombre) {
  var c = L.col(nombre);
  if (c < 0) return 'rol';
  var raw = String(L.data[fila][c] == null ? '' : L.data[fila][c]).toUpperCase().trim();
  if (raw === 'TRUE' || raw === 'SI' || raw === 'SÍ' || raw === '1') return 'si';
  if (raw === 'FALSE' || raw === 'NO' || raw === '0') return 'no';
  return 'rol';
}

/** ¿Cómo entra? 'huella' (clave protegida), 'texto' (la clave vieja todavía en texto) o 'nada' (la crea con el código). */
function _usuClave_(L, fila) {
  if (String(_accesoCelda_(L, fila, 'ClaveHashV1'))) return 'huella';
  var texto = String(L.data[fila][USU_COL.clave] == null ? '' : L.data[fila][USU_COL.clave]);
  return texto && texto.indexOf('sin-texto-') !== 0 ? 'texto' : 'nada';
}

function _usuBloqueo_(L, fila) {
  var ms = _accesoMs_(_accesoCelda_(L, fila, 'BloqueoHasta'));
  return ms > _accesoAhora_() ? new Date(ms).toISOString() : '';
}

/** La huella de lo que la pestaña muestra de una fila: si cambia entre abrir y guardar, otro la tocó. */
function _usuVersion_(L, fila) {
  var r = L.data[fila], datos = [r[USU_COL.nombre], r[USU_COL.almacenes], r[USU_COL.rol], r[USU_COL.activo], r[USU_COL.vistas],
    _usuSiNo_(L, fila, 'VerMoneda'), _usuSiNo_(L, fila, 'VerIA'), _accesoCelda_(L, fila, 'CorreoAcceso'), _usuClave_(L, fila), _accesoNivel_(L, fila)]
    .map(function (v) { return v instanceof Date ? v.toISOString() : String(v == null ? '' : v); }).join('|');
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, _accesoBytes_(datos))
    .slice(0, 8).map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('');
}

/** Lo que el navegador recibe de un usuario. Nunca la clave, su huella, su sal ni el código. */
function _usuFicha_(L, fila, yo) {
  var r = L.data[fila], id = String(r[USU_COL.id]).trim(), rol = _usuRol_(r), p = _usuPantallas_(r[USU_COL.vistas]);
  var correoAvisos = _usuTexto_(_accesoCelda_(L, fila, 'EmailNotificacion'), 120), correoAcceso = _usuTexto_(_accesoCelda_(L, fila, 'CorreoAcceso'), 120);
  var compartido = 0;
  if (correoAvisos) compartido = _accesoFilasDeCorreo_(L, correoAvisos, 'EMAILNOTIFICACION').length;
  return {
    id: id, nombre: _usuTexto_(r[USU_COL.nombre], 80), rol: rol, rolConocido: !!USU_ROLES[rol],
    almacenes: _usuAlmacenes_(r[USU_COL.almacenes]), pantallas: p.conocidas, pantallasRaras: p.raras,
    activo: _accesoActivo_(r[USU_COL.activo]),
    montos: _usuSiNo_(L, fila, 'VerMoneda'), ia: _usuSiNo_(L, fila, 'VerIA'),
    nivel: _accesoNivel_(L, fila),
    veMontos: _calcularVerMoneda_(rol, L.data[0] || [], r), usaIA: _calcularVerIA_(rol, L.data[0] || [], r),
    correoAvisos: correoAvisos, correoAcceso: correoAcceso, correoCompartido: compartido,
    clave: _usuClave_(L, fila), bloqueadoHasta: _usuBloqueo_(L, fila),
    soyYo: !!yo && id.toUpperCase() === String(yo).toUpperCase(),
    adminUsuarios: _usuAdmins_().indexOf(id.toUpperCase()) >= 0,
    version: _usuVersion_(L, fila)
  };
}

function _usuSucursales_() {
  var l = (typeof getSucursalesVirtuales_ === 'function') ? getSucursalesVirtuales_() : [];
  if (!l || !l.length) l = ['101', '102', '202', '203', '301'].map(function (a) { return { id: a, nombre: 'Almacén ' + a }; });
  return l.map(function (s) { return { id: String(s.id), nombre: String(s.nombre || s.id).replace(/^[^A-Za-z0-9]+/, '').trim() }; });
}

// ── Lo que pide la pantalla ────────────────────────────────────────────────────

/** Todo lo que la pestaña necesita al abrirse. */
function usuariosAdmInicio(token) {
  var q = _usuQuien_(token);
  if (q.error) return { ok: false, error: q.error };
  var L = q.L, usuarios = [];
  for (var i = 1; i < L.data.length; i++) {
    if (String(L.data[i][USU_COL.id] == null ? '' : L.data[i][USU_COL.id]).trim() === '') continue;
    usuarios.push(_usuFicha_(L, i, q.id));
  }
  return {
    ok: true, yo: q.id, usuarios: usuarios, almacenes: _usuSucursales_(), pantallas: USU_PANTALLAS, niveles: ACCESO_NIVELES,
    roles: Object.keys(USU_ROLES).map(function (r) { return { id: r, txt: USU_ROLES[r].txt, pantallas: USU_ROLES[r].pantallas }; }),
    codigoActivo: _accesoCodigoActivo_() === 'si'
  };
}

/** Los cambios de un usuario, del más nuevo al más viejo (hasta 30). */
function usuariosAdmHistorial(token, id) {
  var q = _usuQuien_(token);
  if (q.error) return { ok: false, error: q.error };
  var h = getWmsSheet_().getSheetByName(USU_HOJA_CAMBIOS), T = String(id == null ? '' : id).trim().toUpperCase(), filas = [];
  if (h && h.getLastRow() > 1) {
    var d = h.getRange(2, 1, h.getLastRow() - 1, 6).getValues();
    for (var i = d.length - 1; i >= 0 && filas.length < 30; i--) {
      if (String(d[i][2]).trim().toUpperCase() !== T) continue;
      filas.push({ fecha: d[i][0] instanceof Date ? Utilities.formatDate(d[i][0], SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm') : String(d[i][0]),
                   quien: String(d[i][1]), que: String(d[i][3]), antes: String(d[i][4]), despues: String(d[i][5]) });
    }
  }
  return { ok: true, filas: filas };
}

/**
 * Crea o cambia un usuario. d = {nuevo, id, nombre, correoAcceso, rol, almacenes[], pantallas[], montos, ia, version}.
 * Devuelve {ok, usuario, cambios: [{que, antes, despues}]} o {ok: false, error}.
 */
function usuariosAdmGuardar(token, d) {
  var q = _usuQuien_(token);
  if (q.error) return { ok: false, error: q.error };
  d = d || {};
  var v = _usuValidar_(d, q.L);
  if (v.error) return { ok: false, error: v.error };
  // Las columnas que falten se agregan ANTES de tomar el candado (hacerlo dentro lo soltaría: ver _accesoColumna_).
  // VerMoneda y VerIA solo hacen falta para «Sí» o «No» (sin la columna, todos van «según el rol»).
  _accesoColumna_(q.L, 'CorreoAcceso');
  if (v.montos !== 'rol') _usuColumna_(q.L, 'VerMoneda');
  if (v.ia !== 'rol') _usuColumna_(q.L, 'VerIA');
  if (v.nivel) _usuColumna_(q.L, 'Nivel');                  // el nivel del Centro de mando: la columna va al final de la hoja
  var candado = LockService.getScriptLock();
  try { candado.waitLock(15000); } catch (e) { return { ok: false, error: 'El WMS está ocupado. Intenta de nuevo en un momento.' }; }
  try {
    var L = _accesoLibro_(), fila, cambios = [];
    if (d.nuevo === true) {
      if (_accesoFilaDeId_(L, v.id) > 0) return { ok: false, error: 'Ya hay un usuario con el número ' + v.id + '.' };
      var otro = v.correoAcceso ? _accesoFilasDeCorreo_(L, v.correoAcceso, 'CORREOACCESO') : [];
      if (otro.length) return { ok: false, error: 'Ese correo de acceso ya es del usuario ' + String(L.data[otro[0]][0]).trim() + '.' };
      var nueva = [];
      for (var i = 0; i < L.enc.length; i++) nueva.push('');
      nueva[USU_COL.id] = "'" + v.id;
      nueva[USU_COL.nombre] = "'" + v.nombre;
      nueva[USU_COL.clave] = "'sin-texto-" + Utilities.getUuid();   // sin clave en texto: la crea con el código por correo
      nueva[USU_COL.almacenes] = "'" + v.almacenes.join(',');
      nueva[USU_COL.rol] = "'" + v.rol;
      nueva[USU_COL.activo] = true;
      nueva[USU_COL.vistas] = "'" + v.pantallas.join(', ');
      if (v.correoAcceso) nueva[L.col('CORREOACCESO')] = "'" + v.correoAcceso;
      if (v.montos !== 'rol') nueva[L.col('VERMONEDA')] = v.montos === 'si' ? 'SI' : 'NO';
      if (v.ia !== 'rol') nueva[L.col('VERIA')] = v.ia === 'si' ? 'SI' : 'NO';
      if (v.nivel) nueva[L.col('NIVEL')] = v.nivel;
      L.hoja.appendRow(nueva);
      L = _accesoLibro_();
      fila = _accesoFilaDeId_(L, v.id);
      cambios.push({ que: 'Usuario nuevo', antes: '', despues: v.nombre + ' · ' + v.rol + ' · ' + v.almacenes.join(',') + ' · ' + v.pantallas.join(', ') });
      if (v.nivel) cambios.push({ que: 'Nivel', antes: _usuNivelTexto_(0), despues: _usuNivelTexto_(v.nivel) });
    } else {
      fila = _accesoFilaDeId_(L, v.id);
      if (fila < 1) return { ok: false, error: 'No existe el usuario ' + v.id + '.' };
      if (String(d.version || '') !== _usuVersion_(L, fila)) return { ok: false, error: 'Alguien cambió este usuario mientras lo tenías abierto. Ciérralo y vuelve a abrirlo.' };
      var antes = _usuFicha_(L, fila, q.id);
      if (antes.soyYo && v.rol !== 'ADMIN') return { ok: false, error: 'No puedes quitarte el rol ADMIN a ti mismo.' };
      if (antes.rol === 'ADMIN' && v.rol !== 'ADMIN' && antes.activo && _usuAdminsActivos_(L) <= 1) return { ok: false, error: 'Es el único ADMIN activo: el WMS no puede quedarse sin ninguno.' };
      if (v.correoAcceso && v.correoAcceso !== antes.correoAcceso.toLowerCase()) {
        var deOtro = _accesoFilasDeCorreo_(L, v.correoAcceso, 'CORREOACCESO').filter(function (f) { return f !== fila; });
        if (deOtro.length) return { ok: false, error: 'Ese correo de acceso ya es del usuario ' + String(L.data[deOtro[0]][0]).trim() + '.' };
      }
      var celdas = [];   // [columna, valor para la hoja, que, antes, después]
      if (v.nombre !== antes.nombre) celdas.push([USU_COL.nombre, "'" + v.nombre, 'Nombre', antes.nombre, v.nombre]);
      if (v.rol !== antes.rol) celdas.push([USU_COL.rol, "'" + v.rol, 'Rol', antes.rol, v.rol]);
      var almAntes = String(L.data[fila][USU_COL.almacenes] == null ? '' : L.data[fila][USU_COL.almacenes]).trim();
      if (v.almacenes.join(',') !== antes.almacenes.join(',') || almAntes.indexOf(',') < 0 && antes.almacenes.length > 1) {
        celdas.push([USU_COL.almacenes, "'" + v.almacenes.join(','), 'Almacenes', antes.almacenes.join(','), v.almacenes.join(',')]);
      }
      if (v.pantallas.join(',') !== antes.pantallas.join(',') || antes.pantallasRaras.length) {
        celdas.push([USU_COL.vistas, "'" + v.pantallas.join(', '), 'Pantallas', antes.pantallas.concat(antes.pantallasRaras).join(', '), v.pantallas.join(', ')]);
      }
      if (v.montos !== antes.montos) celdas.push([L.col('VERMONEDA'), v.montos === 'rol' ? '' : (v.montos === 'si' ? 'SI' : 'NO'), 'Ve montos', _usuSiNoTexto_(antes.montos), _usuSiNoTexto_(v.montos)]);
      if (v.ia !== antes.ia) celdas.push([L.col('VERIA'), v.ia === 'rol' ? '' : (v.ia === 'si' ? 'SI' : 'NO'), 'Usa la IA', _usuSiNoTexto_(antes.ia), _usuSiNoTexto_(v.ia)]);
      if (v.correoAcceso !== antes.correoAcceso.toLowerCase()) celdas.push([L.col('CORREOACCESO'), v.correoAcceso ? "'" + v.correoAcceso : '', 'Correo de acceso', antes.correoAcceso, v.correoAcceso]);
      if (v.nivel !== null && v.nivel !== antes.nivel) celdas.push([L.col('NIVEL'), v.nivel || '', 'Nivel', _usuNivelTexto_(antes.nivel), _usuNivelTexto_(v.nivel)]);
      if (!celdas.length) return { ok: true, usuario: antes, cambios: [] };
      celdas.forEach(function (c) {
        if (c[0] < 0) throw new Error('falta la columna de «' + c[2] + '» en ' + SHEET_USUARIOS);
        L.hoja.getRange(fila + 1, c[0] + 1).setValue(c[1]);
        L.data[fila][c[0]] = typeof c[1] === 'string' && c[1].charAt(0) === "'" ? c[1].substring(1) : c[1];
        cambios.push({ que: c[2], antes: String(c[3]), despues: String(c[4]) });
      });
    }
    cambios.forEach(function (c) { _usuAnotar_(q.id, v.id, c.que, c.antes, c.despues); });
    _sesionInvalidar_();     // 30/11/2026: lo guardado vale al instante; las sesiones releen la hoja en su llamada siguiente
    return { ok: true, usuario: _usuFicha_(L, fila, q.id), cambios: cambios };
  } finally { try { candado.releaseLock(); } catch (e) {} }
}

/**
 * Las acciones del recuadro «Acceso»: 'desbloquear', 'pedir_clave', 'desactivar' o 'reactivar'.
 * Devuelve {ok, usuario, texto} o {ok: false, error}.
 */
function usuariosAdmAccion(token, id, accion) {
  var q = _usuQuien_(token);
  if (q.error) return { ok: false, error: q.error };
  accion = String(accion || '');
  if (['desbloquear', 'pedir_clave', 'desactivar', 'reactivar'].indexOf(accion) < 0) return { ok: false, error: 'Acción desconocida.' };
  // Las columnas del acceso, antes del candado.
  if (accion === 'pedir_clave') { _accesoColumna_(q.L, 'ClaveHashV1'); }
  var candado = LockService.getScriptLock();
  try { candado.waitLock(15000); } catch (e) { return { ok: false, error: 'El WMS está ocupado. Intenta de nuevo en un momento.' }; }
  try {
    var L = _accesoLibro_(), fila = _accesoFilaDeId_(L, id);
    if (fila < 1) return { ok: false, error: 'No existe el usuario ' + _usuTexto_(id, 20) + '.' };
    var u = _usuFicha_(L, fila, q.id), texto = '';
    if (accion === 'desbloquear') {
      var hasta = u.bloqueadoHasta;
      _accesoLimpiar_(L, fila, 'u:' + u.id);
      _usuAnotar_(q.id, u.id, 'Bloqueo', hasta ? 'bloqueado hasta ' + hasta : 'sin bloqueo', 'quitado');
      texto = 'Bloqueo quitado. Ya puede volver a intentar.';
    } else if (accion === 'pedir_clave') {
      if (u.soyYo) return { ok: false, error: 'Tu propia clave cámbiala con «¿Primera vez o se te olvidó la clave?».' };
      if (!u.activo) return { ok: false, error: 'Está inactivo: reactívalo primero.' };
      if (_accesoCodigoActivo_() !== 'si') return { ok: false, error: 'El código por correo está apagado: sin él no podría crear su clave. No se cambió nada.' };
      if (!ACCESO_RE_CORREO.test(_accesoCorreoDeFila_(L, fila))) return { ok: false, error: 'No tiene correo: ponle su correo de acceso primero. No se cambió nada.' };
      var antes = { huella: 'tenía clave', texto: 'tenía la clave vieja en texto', nada: 'no tenía clave' }[u.clave];
      _accesoEscribir_(L, fila, { ClaveHashV1: '', ClaveSalV1: '', Password: 'sin-texto-' + Utilities.getUuid() });
      _accesoLimpiar_(L, fila, 'u:' + u.id);
      _usuAnotar_(q.id, u.id, 'Clave', antes, 'anulada: la crea con el código por correo');
      _accesoLog_('CLAVE_ANULADA', u.id, 'pedida por el usuario ' + q.id + ' desde «Usuarios y roles»');
      texto = 'Su clave quedó anulada. Que entre con «¿Primera vez o se te olvidó la clave?» y escriba su número de usuario.';
    } else if (accion === 'desactivar') {
      if (u.soyYo) return { ok: false, error: 'No puedes desactivarte a ti mismo.' };
      if (!u.activo) return { ok: true, usuario: u, texto: 'Ya estaba inactivo.' };
      if (u.rol === 'ADMIN' && _usuAdminsActivos_(L) <= 1) return { ok: false, error: 'Es el único ADMIN activo: el WMS no puede quedarse sin ninguno.' };
      L.hoja.getRange(fila + 1, USU_COL.activo + 1).setValue(false);
      L.data[fila][USU_COL.activo] = false;
      _usuAnotar_(q.id, u.id, 'Activo', 'sí', 'no');
      texto = 'Desactivado: ya no puede entrar y, al recargar, el WMS lo saca.';
    } else {
      if (u.activo) return { ok: true, usuario: u, texto: 'Ya estaba activo.' };
      L.hoja.getRange(fila + 1, USU_COL.activo + 1).setValue(true);
      L.data[fila][USU_COL.activo] = true;
      _usuAnotar_(q.id, u.id, 'Activo', 'no', 'sí');
      texto = 'Reactivado.';
    }
    _sesionInvalidar_();     // 30/11/2026: desactivar (o reactivar) vale al instante, no a los 30 segundos
    return { ok: true, usuario: _usuFicha_(L, fila, q.id), texto: texto };
  } finally { try { candado.releaseLock(); } catch (e) {} }
}

// ── Piezas ─────────────────────────────────────────────────────────────────────

/** Revisa lo que llega del navegador y lo deja limpio, o dice qué está mal. */
function _usuValidar_(d, L) {
  var nuevo = d.nuevo === true;
  var id = _usuTexto_(d.id, 40);
  if (nuevo && !USU_RE_ID.test(id)) return { error: 'El número de usuario lleva letras o números (hasta 20), sin espacios.' };
  if (!id) return { error: 'Falta el número de usuario.' };
  var nombre = _usuTexto_(d.nombre, 80);
  if (!nombre) return { error: 'Escribe el nombre.' };
  if (/^[=+@-]/.test(nombre)) return { error: 'El nombre no puede empezar con =, +, - ni @.' };
  var rol = String(d.rol || '').toUpperCase().trim();
  if (!USU_ROLES[rol]) return { error: 'Elige uno de los cinco roles.' };
  var conocidos = _usuSucursales_().map(function (s) { return s.id; });
  var almacenes = (Array.isArray(d.almacenes) ? d.almacenes : []).map(function (a) { return String(a).trim(); })
    .filter(function (a, i, l) { return a && l.indexOf(a) === i; });
  if (!almacenes.length) return { error: 'Marca al menos un almacén.' };
  var raro = almacenes.filter(function (a) { return conocidos.indexOf(a) < 0; })[0];
  if (raro) return { error: 'El almacén ' + _usuTexto_(raro, 10) + ' no existe en el WMS.' };
  almacenes.sort();
  var pedidas = (Array.isArray(d.pantallas) ? d.pantallas : []).map(function (p) { return String(p).toLowerCase().trim(); });
  var pantallas = USU_PANTALLAS.filter(function (p) { return pedidas.indexOf(p) >= 0; });
  var montos = ['rol', 'si', 'no'].indexOf(d.montos) >= 0 ? d.montos : 'rol';
  var ia = ['rol', 'si', 'no'].indexOf(d.ia) >= 0 ? d.ia : 'rol';
  var correo = _usuTexto_(d.correoAcceso, 120).toLowerCase();
  if (correo && !ACCESO_RE_CORREO.test(correo)) return { error: 'El correo de acceso no se ve bien.' };
  // El nivel del Centro de mando: 1 a 6, o vacío (0). null = la pantalla no lo mandó: no se toca.
  var nivel = null;
  if (d.nivel !== undefined) {
    nivel = (d.nivel === '' || d.nivel === null) ? 0 : Number(d.nivel);
    if (!(nivel === 0 || (nivel >= 1 && nivel <= 6 && Math.floor(nivel) === nivel))) return { error: 'El nivel va del 1 al 6, o vacío.' };
  }
  return { id: id, nombre: nombre, rol: rol, almacenes: almacenes, pantallas: pantallas, montos: montos, ia: ia, correoAcceso: correo, nivel: nivel };
}

function _usuSiNoTexto_(v) { return { rol: 'según el rol', si: 'sí', no: 'no' }[v] || v; }

function _usuNivelTexto_(n) {
  var x = ACCESO_NIVELES.filter(function (v) { return v.n === Number(n); })[0];
  return x ? x.n + ' · ' + x.nombre : 'sin nivel';
}

function _usuAdminsActivos_(L) {
  var n = 0;
  for (var i = 1; i < L.data.length; i++) if (_accesoActivo_(L.data[i][USU_COL.activo]) && _usuRol_(L.data[i]) === 'ADMIN') n++;
  return n;
}

/** Una columna por su nombre; si la hoja no la tiene, se agrega al final (con su propio candado, un instante). */
function _usuColumna_(L, nombre) {
  var i = L.col(nombre);
  if (i >= 0) return i;
  var candado = LockService.getScriptLock();
  try { candado.waitLock(10000); } catch (e) {}
  try {
    var ancho = Math.max(L.hoja.getLastColumn(), 1);
    L.enc = L.hoja.getRange(1, 1, 1, ancho).getValues()[0].map(function (h) { return String(h).toUpperCase().trim(); });
    if (L.enc.indexOf(nombre.toUpperCase()) < 0) {
      if (L.hoja.getMaxColumns() < ancho + 1) L.hoja.insertColumnsAfter(L.hoja.getMaxColumns(), 1);
      L.hoja.getRange(1, ancho + 1).setValue(nombre);
      L.enc.push(nombre.toUpperCase());
    }
    L.data.forEach(function (r) { while (r.length < L.enc.length) r.push(''); });
  } finally { try { candado.releaseLock(); } catch (e) {} }
  return L.col(nombre);
}

/** Un renglón de la bitácora de la pestaña. Nunca una clave, un código ni una huella. */
function _usuAnotar_(quien, usuario, que, antes, despues) {
  var ss = getWmsSheet_(), h = ss.getSheetByName(USU_HOJA_CAMBIOS);
  if (!h) { h = ss.insertSheet(USU_HOJA_CAMBIOS); h.appendRow(['Fecha', 'Quien', 'Usuario', 'Que', 'Antes', 'Despues']); }
  var t = function (x) { var s = String(x == null ? '' : x).substring(0, 300); return s ? "'" + s : ''; };
  h.appendRow(["'" + Utilities.formatDate(new Date(_accesoAhora_()), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss'), t(quien), t(usuario), t(que), t(antes), t(despues)]);
}
