/**
 * ============================================================================
 * WMS - MANUAL DE USO (Controller_Manual.gs)
 * ============================================================================
 * El mismo manual de la Plataforma Comercial (77_Manual.gs), puesto en el WMS: lecciones con fotos numeradas de las
 * pantallas reales, casos prácticos y una prueba final; cada persona ve las lecciones de las pantallas que su usuario
 * puede abrir y marca lo que aprendió; quien administra ve el avance del equipo.
 *
 *   - View_Manual.html: las lecciones (texto fijo) y el motor (índice, búsqueda, fotos, casos, prueba, avance).
 *   - ManImg_<id>.html: cada foto (data URI WebP dentro de <script type="text/plain">) y Manual_Capturas.html (las
 *     marcas numeradas). Las genera el capturador con el simulador local: el WMS de verdad con datos inventados.
 *   - Hoja WMS_Capacitacion: una fila por persona y lección (Llave = usuario|leccion). Escritor único: este archivo.
 * Lee y escribe solo su hoja; no consulta el SIC.
 *
 * Lo que cambia frente a la Comercial:
 *   - La llave es el USUARIO, no el correo: en el WMS hay correos que comparten dos personas.
 *   - El WMS no tiene «guardia»: la sesión es el token que da el acceso (caché wms_tok_…), comprobado aquí contra la
 *     hoja de usuarios en cada llamada.
 *   - Las páginas de cada quien son su columna PermisosVista (dashboard, recepcion, ciclico, conteo, monitor, logistica…).
 * Las funciones que terminan en «_» no se pueden llamar desde el navegador.
 * ============================================================================
 */

var MANUAL_HOJA = 'WMS_Capacitacion';
var MANUAL_ENC = ['Llave', 'UsuarioID', 'Leccion', 'Estado', 'Puntaje', 'Intentos', 'Fecha'];
var MANUAL_APROBADA = 80;   // % de la prueba final para darla por aprobada

// Lecciones que cuentan para el avance. pagina: solo para quien puede abrir esa pantalla ('' = todos).
// roles: además, solo para esos roles (vacío = cualquiera con la pantalla).
var MANUAL_LECCIONES = [
  { id: 'como-usar', titulo: 'Cómo usar este manual', pagina: '' },
  { id: 'idea', titulo: 'El WMS en 1 minuto', pagina: '' },
  { id: 'pantalla', titulo: 'Conoce la pantalla', pagina: '' },
  { id: 'entrar', titulo: 'Entrar y salir', pagina: '' },
  { id: 'tareas', titulo: 'Mis tareas', pagina: 'conteo' },
  { id: 'contar', titulo: 'Contar una tarea', pagina: 'conteo' },
  { id: 'nocuadra', titulo: 'Cuando no cuadra', pagina: 'conteo' },
  { id: 'recibir', titulo: 'Recibir mercancía', pagina: 'recepcion' },
  { id: 'ciclico', titulo: 'Crear un conteo', pagina: 'ciclico' },
  { id: 'logistica', titulo: 'Cerrar la recepción', pagina: 'logistica' },
  { id: 'cierre-compras', titulo: 'El cierre de Compras', pagina: 'logistica', roles: ['COMPRAS', 'ADMIN'] },
  { id: 'monitor', titulo: 'Los reportes', pagina: 'monitor' },
  { id: 'casos', titulo: 'Casos prácticos', pagina: '' },
  { id: 'prueba', titulo: 'Prueba final', pagina: '' }
];

// ----------------------------------------------------------------------------
// Llamadas desde el navegador (todos los roles con sesión)
// ----------------------------------------------------------------------------

/** Lo que el manual necesita al abrir: tus lecciones, tu avance y las marcas de las fotos (sin las imágenes). */
function webApp_manualInicio(token) {
  try {
    var ctx = _manualContexto_(token);
    if (!ctx.ok) return ctx;
    var lec = manualLeccionesDe_(ctx.pages, ctx.rol);
    return { ok: true, rol: ctx.rol, nombre: ctx.nombre, lecciones: lec, avance: manualAvance_(lec, _manualFilas_(), ctx.id),
             capturas: _manualCapturas_(), verEquipo: manualVeEquipo_(ctx.rol), aprobada: MANUAL_APROBADA, paginas: ctx.pages };
  } catch (e) {
    return { ok: false, error: e.message };
  }
}

/**
 * Marca una lección. d = {estado: 'hecha'|'vista'|'pendiente', puntaje?}. Ver otra vez no deshace lo aprendido y se
 * guarda el mejor puntaje.
 */
function webApp_manualMarcar(token, leccion, d) {
  try {
    var ctx = _manualContexto_(token);
    if (!ctx.ok) return ctx;
    d = d || {};
    var id = _manualTexto_(leccion);
    var lec = manualLeccionesDe_(ctx.pages, ctx.rol);
    if (!lec.some(function(l) { return l.id === id; })) return { ok: false, error: 'Lección inexistente' };
    if (['hecha', 'vista', 'pendiente'].indexOf(d.estado) < 0) return { ok: false, error: 'Estado inválido' };
    var candado = LockService.getScriptLock();
    candado.waitLock(15000);
    try {
      var sh = _manualHoja_();
      var datos = sh.getLastRow() > 1 ? sh.getRange(2, 1, sh.getLastRow() - 1, MANUAL_ENC.length).getValues() : [];
      var llave = ctx.id + '|' + id;
      var i = -1;
      for (var k = 0; k < datos.length; k++) if (_manualTexto_(datos[k][0]) === llave) { i = k; break; }
      var prev = i >= 0 ? { Estado: _manualTexto_(datos[i][3]), Puntaje: datos[i][4], Intentos: datos[i][5] } : null;
      var fila = manualFila_(prev, ctx.id, id, d, Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss'));
      if (fila) {
        // La llave y el usuario van como texto: un usuario «7» no debe volverse el número 7.
        var escrita = fila.map(function(v, c) { return (c === 0 || c === 1 || c === 6) ? "'" + v : v; });
        if (i >= 0) sh.getRange(i + 2, 1, 1, MANUAL_ENC.length).setValues([escrita]);
        else sh.getRange(sh.getLastRow() + 1, 1, 1, MANUAL_ENC.length).setValues([escrita]);
      }
    } finally {
      try { candado.releaseLock(); } catch (e2) {}
    }
    return { ok: true, avance: manualAvance_(lec, _manualFilas_(), ctx.id) };
  } catch (e) {
    return { ok: false, error: e.message };
  }
}

/** Una foto del manual (data URI), solo de las que están en Manual_Capturas. */
function webApp_manualImagen(token, id) {
  try {
    var ctx = _manualContexto_(token);
    if (!ctx.ok) return ctx;
    id = _manualTexto_(id);
    if (!/^[a-z0-9_]{1,40}$/.test(id)) return { ok: false, error: 'Imagen inválida' };
    if (!_manualCapturas_()[id]) return { ok: false, error: 'Imagen no disponible' };
    return { ok: true, id: id, src: _manualContenido_('ManImg_' + id) };
  } catch (e) {
    return { ok: false, error: e.message };
  }
}

/** Quien administra: el avance de cada usuario activo del WMS. */
function webApp_manualEquipo(token) {
  try {
    var ctx = _manualContexto_(token);
    if (!ctx.ok) return ctx;
    if (!manualVeEquipo_(ctx.rol)) return { ok: false, error: 'Solo quien administra el WMS' };
    var filas = _manualFilas_();
    var usuarios = _manualUsuarios_().filter(function(u) { return u.activo && u.id; }).map(function(u) {
      var av = manualAvance_(manualLeccionesDe_(u.pages, u.rol), filas, u.id);
      return { id: u.id, nombre: u.nombre, rol: u.rol, hechas: av.hechas, total: av.total, pct: av.pct, prueba: av.prueba, ultima: av.ultima };
    });
    return { ok: true, usuarios: manualOrdenEquipo_(usuarios), aprobada: MANUAL_APROBADA };
  } catch (e) {
    return { ok: false, error: e.message };
  }
}

// ----------------------------------------------------------------------------
// Puras (la prueba las corre en Node)
// ----------------------------------------------------------------------------

/** Las lecciones que aplican a quien puede abrir `pages` con el rol `rol`. */
function manualLeccionesDe_(pages, rol) {
  var p = pages || [], r = String(rol || '').toUpperCase();
  return MANUAL_LECCIONES.filter(function(l) {
    if (l.pagina && p.indexOf(l.pagina) < 0) return false;
    return !l.roles || l.roles.indexOf(r) >= 0;
  }).map(function(l) { return { id: l.id, titulo: l.titulo }; });
}

/** ¿Ve el avance del equipo? Quien administra el WMS. */
function manualVeEquipo_(rol) {
  return String(rol || '').toUpperCase() === 'ADMIN';
}

/** Avance de una persona: {total, hechas, pct, siguiente, porLeccion, prueba, ultima}. */
function manualAvance_(lecciones, filas, usuario) {
  var yo = _manualId_(usuario), por = {};
  (filas || []).forEach(function(r) {
    if (_manualId_(r.UsuarioID) !== yo) return;
    por[_manualTexto_(r.Leccion)] = { estado: _manualTexto_(r.Estado), puntaje: r.Puntaje === '' || r.Puntaje === null || r.Puntaje === undefined ? null : Number(r.Puntaje),
                                      intentos: Number(r.Intentos) || 0, fecha: _manualTexto_(r.Fecha).slice(0, 10) };
  });
  var lec = lecciones || [];
  var hechas = lec.filter(function(l) { return (por[l.id] || {}).estado === 'hecha'; }).length;
  var sig = lec.filter(function(l) { return (por[l.id] || {}).estado !== 'hecha'; })[0];
  var fechas = Object.keys(por).map(function(k) { return por[k].fecha; }).filter(function(f) { return f; }).sort();
  return { total: lec.length, hechas: hechas, pct: lec.length ? Math.round(100 * hechas / lec.length) : 0, siguiente: sig ? sig.id : '',
           porLeccion: por, prueba: por.prueba && por.prueba.puntaje !== null ? por.prueba.puntaje : null, ultima: fechas.pop() || '' };
}

/**
 * La fila nueva de WMS_Capacitacion, o null si no cambia nada. Ver otra vez una lección aprendida no la deshace y se
 * guarda el mejor puntaje; cada puntaje enviado cuenta como un intento.
 */
function manualFila_(prev, usuario, leccion, d, ahora) {
  var estado = d.estado;
  if (prev && prev.Estado === 'hecha' && estado === 'vista') estado = 'hecha';
  var trae = d.puntaje !== undefined && d.puntaje !== null && d.puntaje !== '';
  var nuevo = trae ? Math.max(0, Math.min(100, Math.round(Number(d.puntaje) || 0))) : null;
  var antes = prev && prev.Puntaje !== '' && prev.Puntaje !== null && prev.Puntaje !== undefined ? Number(prev.Puntaje) : null;
  var puntaje = nuevo === null ? (antes === null ? '' : antes) : (antes !== null && antes > nuevo ? antes : nuevo);
  var intentos = (prev ? Number(prev.Intentos) || 0 : 0) + (trae ? 1 : 0);
  if (prev && prev.Estado === estado && String(prev.Puntaje === null || prev.Puntaje === undefined ? '' : prev.Puntaje) === String(puntaje) && !trae) return null;
  return [_manualId_(usuario) + '|' + leccion, _manualId_(usuario), leccion, estado, puntaje, intentos, ahora];
}

/** El equipo: primero quien menos lleva (para ayudarle), luego por nombre. */
function manualOrdenEquipo_(usuarios) {
  return (usuarios || []).slice().sort(function(a, b) { return a.pct - b.pct || String(a.nombre).localeCompare(String(b.nombre)); });
}

// ----------------------------------------------------------------------------
// Privadas
// ----------------------------------------------------------------------------

function _manualTexto_(v) { return String(v === null || v === undefined ? '' : v).trim(); }

/** El usuario como llave: texto, sin espacios y en mayúsculas (como lo compara el acceso). */
function _manualId_(v) { return _manualTexto_(v).toUpperCase(); }

/** Los usuarios del WMS con lo que el manual necesita: nunca la clave ni nada del acceso. */
function _manualUsuarios_() {
  var hoja = getWmsSheet_().getSheetByName(SHEET_USUARIOS);
  if (!hoja || hoja.getLastRow() < 2) return [];
  // Solo las columnas A a G menos la C (la clave): A usuario, B nombre, D almacenes, E rol, F activo, G pantallas.
  var ab = hoja.getRange(2, 1, hoja.getLastRow() - 1, 2).getValues(), dg = hoja.getRange(2, 4, hoja.getLastRow() - 1, 4).getValues();
  return ab.map(function(r, i) {
    var vistas = String(dg[i][3] || '').toLowerCase().split(',').map(function(x) { return x.trim(); }).filter(String);
    if (!vistas.length) vistas = ['dashboard', 'recepcion', 'conteo', 'ciclico', 'logistica'];   // el mismo respaldo del acceso
    var activo = dg[i][2];
    return { id: _manualId_(r[0]), nombre: _manualTexto_(r[1]), rol: _manualTexto_(dg[i][1]).toUpperCase(), pages: vistas,
             activo: !!activo && !/^(FALSE|FALSO|NO|0|INACTIVO)$/i.test(String(activo).trim()) };
  });
}

/** Quién llama: el usuario del token de sesión, comprobado contra la hoja (activo, rol y pantallas de hoy). */
function _manualContexto_(token) {
  // Fase 0, tanda 2 (26/11/2026): la sesión la lee _sesionLeer_, como en todo el WMS (relee al usuario y la renueva).
  // Los datos del manual se siguen tomando con su propio lector, que nunca toca la columna de la clave.
  var s = _sesionLeer_(token);
  if (!s) return { ok: false, error: SESION_VENCIDA };
  var id = _manualId_(s.id);
  var u = _manualUsuarios_().filter(function(x) { return x.id === id; })[0];
  if (!u || !u.activo) return { ok: false, error: SESION_VENCIDA };
  return { ok: true, id: u.id, nombre: u.nombre, rol: u.rol, pages: u.pages };
}

/** Las filas de WMS_Capacitacion como objetos ([] sin la hoja). */
function _manualFilas_() {
  var sh = getWmsSheet_().getSheetByName(MANUAL_HOJA);
  if (!sh || sh.getLastRow() < 2) return [];
  return sh.getRange(2, 1, sh.getLastRow() - 1, MANUAL_ENC.length).getValues().map(function(r) {
    var o = {};
    MANUAL_ENC.forEach(function(c, i) { o[c] = r[i]; });
    return o;
  });
}

/** WMS_Capacitacion; la crea con sus encabezados si no existe. Se llama bajo el candado. */
function _manualHoja_() {
  var ss = getWmsSheet_();
  var sh = ss.getSheetByName(MANUAL_HOJA);
  if (!sh) {
    sh = ss.insertSheet(MANUAL_HOJA);
    sh.getRange(1, 1, 1, MANUAL_ENC.length).setValues([MANUAL_ENC]);
  }
  return sh;
}

/** Las marcas de las fotos: {id: {titulo, w, h, marcas: [{n, x, y, w, h, t}]}} ({} si no hay). */
function _manualCapturas_() {
  try { return JSON.parse(_manualContenido_('Manual_Capturas') || '{}'); } catch (e) { return {}; }
}

/** Contenido de un .html de datos sin su envoltura <script> (HtmlService no acepta datos sueltos). */
function _manualContenido_(archivo) {
  var t = HtmlService.createHtmlOutputFromFile(archivo).getContent();
  var m = /<script[^>]*>([\s\S]*?)<\/script>/.exec(t);
  return (m ? m[1] : t).trim();
}
