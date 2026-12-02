/**
 * ============================================================================
 * SETUP_CLON.JS — Poblar el entorno de pruebas desde producción
 * ============================================================================
 * El clon nace vacío: sin hojas, sin usuarios, sin datos. El login falla con
 * «No existe la hoja WMS_Usuarios» porque literalmente no existe.
 *
 * Este archivo la crea y trae los datos. Se ejecuta a mano, desde el menú.
 *
 * SOLO LEE DE PRODUCCIÓN. NUNCA ESCRIBE.
 *
 *   Todo el acceso al origen pasa por una única variable, `origen`, y sobre
 *   ella solo se llaman getSheetByName() y copyTo(). No hay ni una escritura
 *   en este archivo que apunte al origen, y no debe haberla nunca: el día que
 *   alguien invierta los parámetros de una copia, el entorno de pruebas se
 *   lleva por delante el sistema real.
 *
 *   El primer guardarraíl comprueba que el origen NO sea este mismo libro.
 *   Copiar un libro sobre sí mismo no da error: borra cada hoja y la
 *   reemplaza consigo misma, y el registro dice «copiado» con toda calma.
 *
 * POR QUÉ copyTo Y NO getValues/setValues
 *
 *   WMS_Conteos_Detalle pasa de 4,300 filas por 17 columnas. Moverlas celda a
 *   celda son ~73,000 valores viajando a la memoria del script y de vuelta,
 *   con seis minutos de límite. copyTo duplica la hoja del lado del servidor:
 *   es una llamada y no depende del tamaño.
 *
 * LAS CONTRASEÑAS VIAJAN
 *
 *   WMS_Usuarios lleva la columna Password. Copiarla trae las credenciales
 *   reales al entorno de pruebas, que casi siempre se comparte con más gente
 *   y se protege menos. Está avisado al terminar, y `anonimizarUsuarios()`
 *   las sustituye por una sola clave conocida si el clon va a tocar más
 *   manos que las tuyas.
 * ============================================================================
 */

var CLAVE_ORIGEN = 'SHEET_ORIGEN';

// Las hojas de datos, en orden de dependencia: primero las que dan de alta
// gente y catálogo, después las operativas.
var CLON_HOJAS = [
  'WMS_Config',
  'WMS_Usuarios',
  'WMS_Maestro_Proveedores',
  'WMS_Maestro_Productos',
  'WMS_Conteos_Header',
  'WMS_Conteos_Detalle',
  'WMS_Logistica_Historial'
];

var CLON_PASS_PRUEBA = 'prueba123';


/**
 * Punto de entrada. Crea la estructura y trae los datos de producción.
 */
function prepararClon() {
  var ui = SpreadsheetApp.getUi();
  var destino = SpreadsheetApp.getActiveSpreadsheet();
  var props = PropertiesService.getScriptProperties();

  var origenId = props.getProperty(CLAVE_ORIGEN);
  if (!origenId) {
    var r = ui.prompt(
      'ID de la hoja de producción',
      'Pega el ID del Spreadsheet del WMS original.\n\n' +
      'Está en su URL, entre /d/ y /edit:\n' +
      'docs.google.com/spreadsheets/d/ESTO_DE_AQUI/edit\n\n' +
      'Se guarda en las propiedades del script para no volver a pedirlo.',
      ui.ButtonSet.OK_CANCEL);
    if (r.getSelectedButton() !== ui.Button.OK) { return; }
    origenId = String(r.getResponseText() || '').trim();
    if (!origenId) { ui.alert('Sin ID no se puede copiar nada.'); return; }
  }

  // GUARDARRAIL: el origen no puede ser este mismo libro. Copiar un libro
  // sobre si mismo borra cada hoja y la reemplaza consigo misma, sin dar
  // error y con el registro diciendo que todo salio bien.
  if (origenId === destino.getId()) {
    ui.alert('Origen y destino son el mismo libro',
             'El ID que diste es el de ESTA hoja. Copiar un libro sobre sí ' +
             'mismo no da error: borra cada hoja y la reemplaza consigo ' +
             'misma. No se hizo nada.', ui.ButtonSet.OK);
    return;
  }

  var origen;
  try {
    origen = SpreadsheetApp.openById(origenId);
  } catch (err) {
    ui.alert('No se pudo abrir el origen',
             'ID: ' + origenId + '\n\n' + String(err) + '\n\n' +
             'Comprueba el ID y que tu usuario tenga acceso a esa hoja.',
             ui.ButtonSet.OK);
    return;
  }

  var conf = ui.alert(
    'Confirmar copia',
    'ORIGEN  (solo lectura):  ' + origen.getName() + '\n' +
    'DESTINO (se reemplaza):  ' + destino.getName() + '\n\n' +
    'Se van a reemplazar las hojas de datos del destino con las del origen.\n' +
    'El origen NO se toca.\n\n¿Continuar?',
    ui.ButtonSet.YES_NO);
  if (conf !== ui.Button.YES) { return; }

  props.setProperty(CLAVE_ORIGEN, origenId);

  // Primero la estructura, para que existan las hojas que no esten en el
  // origen y las columnas nuevas del esquema vigente.
  var log = [];
  try {
    crearEstructuraBaseDatos_();
    log.push('Estructura verificada');
  } catch (err) {
    log.push('Estructura: ' + err.message);
  }

  var copiadas = 0, vacias = [];
  CLON_HOJAS.forEach(function (nombre) {
    try {
      var n = _clonCopiarHoja_(origen, destino, nombre);
      if (n === null) { vacias.push(nombre + ' (no está en el origen)'); return; }
      log.push(nombre + ': ' + n + ' filas');
      copiadas++;
    } catch (err) {
      log.push(nombre + ': ERROR ' + err.message);
    }
  });

  var aviso = '';
  var us = destino.getSheetByName('WMS_Usuarios');
  if (us && us.getLastRow() > 1) {
    aviso = '\n\nOJO: WMS_Usuarios trae las contraseñas reales de producción. ' +
            'Si este clon lo va a usar más gente, ejecuta ' +
            '«Anonimizar usuarios del clon» desde el menú.';
  }

  ui.alert('Clon preparado',
           copiadas + ' hojas copiadas desde «' + origen.getName() + '».\n\n' +
           log.join('\n') +
           (vacias.length ? '\n\nNo estaban en el origen:\n' + vacias.join('\n') : '') +
           aviso,
           ui.ButtonSet.OK);
}


/**
 * Duplica una hoja del origen al destino, reemplazando la que hubiera.
 *
 * copyTo() trabaja del lado del servidor: no trae las celdas a la memoria del
 * script, asi que el tamaño de WMS_Conteos_Detalle deja de importar.
 *
 * Devuelve el numero de filas copiadas, o null si la hoja no esta en el origen.
 */
function _clonCopiarHoja_(origen, destino, nombre) {
  var hOrigen = origen.getSheetByName(nombre);
  if (!hOrigen) { return null; }

  var copia = hOrigen.copyTo(destino);          // se llama "Copia de <nombre>"
  var previa = destino.getSheetByName(nombre);
  if (previa && previa.getSheetId() !== copia.getSheetId()) {
    destino.deleteSheet(previa);
  }
  copia.setName(nombre);
  return Math.max(0, copia.getLastRow() - 1);
}


/**
 * Sustituye las contraseñas del clon por una sola conocida.
 *
 * No toca UsuarioID ni Rol: se sigue entrando con el mismo usuario y con los
 * mismos permisos, que es lo que hace falta para probar. Lo unico que cambia
 * es la clave, y solo en el clon.
 */
function anonimizarUsuarios() {
  var ui = SpreadsheetApp.getUi();
  var hoja = SpreadsheetApp.getActiveSpreadsheet().getSheetByName('WMS_Usuarios');
  if (!hoja || hoja.getLastRow() < 2) {
    ui.alert('No hay usuarios que anonimizar.');
    return;
  }
  var cab = hoja.getRange(1, 1, 1, hoja.getLastColumn()).getValues()[0];
  var col = -1;
  cab.forEach(function (c, i) {
    if (String(c).toLowerCase().indexOf('password') >= 0 ||
        String(c).toLowerCase().indexOf('contrase') >= 0) { col = i + 1; }
  });
  if (col < 0) { ui.alert('No se encontró la columna de contraseña.'); return; }

  var n = hoja.getLastRow() - 1;
  var conf = ui.alert('Anonimizar ' + n + ' usuarios',
    'Todas las contraseñas de ESTE libro pasan a «' + CLON_PASS_PRUEBA + '».\n' +
    'Los usuarios y sus roles no cambian.\n\n' +
    'Producción no se toca.\n\n¿Continuar?', ui.ButtonSet.YES_NO);
  if (conf !== ui.Button.YES) { return; }

  var valores = [];
  for (var i = 0; i < n; i++) { valores.push([CLON_PASS_PRUEBA]); }
  hoja.getRange(2, col, n, 1).setValues(valores);
  ui.alert('Listo', n + ' contraseñas sustituidas por «' + CLON_PASS_PRUEBA +
           '».\nEntra con tu mismo UsuarioID.', ui.ButtonSet.OK);
}


/** Olvida el origen guardado, para volver a preguntarlo. */
function olvidarOrigenDelClon() {
  PropertiesService.getScriptProperties().deleteProperty(CLAVE_ORIGEN);
  SpreadsheetApp.getUi().alert('Origen olvidado. La próxima copia lo volverá a pedir.');
}


// ══ M2, bloque 1 · Los responsables de prueba (02/12/2026) ═════════════════════════════════════════════════════════════
//
// Decisión de la dirección del 01/12/2026: una función SOLO DEL CLON que, desde el menú del libro, pone los niveles de la
// tabla de responsables confirmada, crea tres usuarios de prueba de Facturación y llena las tres hojas de «Quién
// responde» (Controller_Mando.js). La tabla es la de planificacion/centro-de-mando/m2-plan.md, «Responsables confirmados
// por la dirección (01/12/2026)». Las personas van solo por su número.
//
//   - Solo desde el menú del libro. Antes de tocar nada comprueba que el libro es el clon; si no lo es, se niega.
//   - Este archivo no viaja al original. En el original, los niveles y los usuarios nuevos los pone la dirección a mano.
//   - Deja una fila en WMS_Auditoria por cada cosa que cambia, a nombre de «CLON».
//   - Correrla dos veces no duplica nada: solo escribe lo que falta o es distinto. Sirve también para volver a dejar la
//     tabla como la confirmó la dirección después de probar.
//   - Los usuarios de prueba de Facturación nacen SIN clave (como los que crea «Usuarios y roles»): nadie entra con ellos
//     hasta que alguien les pida una.

var CLON_MANDO_MARCA = 'CLON';
var CLON_MANDO_MOTIVO = 'Función solo del clon (M2, bloque 1)';
var CLON_MANDO_ALMACENES = ['101', '102', '202', '203'];
var CLON_MANDO_NIVELES = { 3: ['6', '7', '2021', '2031', '5', 'A6', '2023', '60'], 4: ['2'], 5: ['10', 'A2', 'A11', '2034'] };
// Usuarios de prueba: no son de ninguna persona. El del 101 lleva también el 102.
var CLON_MANDO_FACTURACION = [
  { id: 'FAC101', nombre: 'Facturación de prueba · 101 y 102', almacenes: '101,102' },
  { id: 'FAC202', nombre: 'Facturación de prueba · 202', almacenes: '202' },
  { id: 'FAC203', nombre: 'Facturación de prueba · 203', almacenes: '203' }];
// Por almacén, en el orden de CLON_MANDO_ALMACENES.
var CLON_MANDO_ENCARGADO = ['6', '7', '2021', '2031'];                  // Inventario, Almacén y Despacho
var CLON_MANDO_LOGISTICA = ['A6', 'A6', '2023', '60'];                  // el caso con una recepción del WMS
var CLON_MANDO_SIN_RECEPCION = ['5', '5', '', ''];                      // la compra que entró al SIC sin recepción, o antes de ella
var CLON_MANDO_FACTURA = ['FAC101', 'FAC101', 'FAC202', 'FAC203'];
var CLON_MANDO_NIVEL5 = ['10', 'A2', 'A11', '2034'];                    // también el titular de la segunda firma
var CLON_MANDO_ALTERNO = ['1', '1', '10', '10'];
// Qué usuario del SIC es cada persona: [usuario del WMS, empresa, usuario del SIC]. El 27 de Optimar lo comparten dos.
var CLON_MANDO_SIC = [['5', 'DPE', '20'], ['A6', 'DPE', '10'], ['A6', 'OPT', '10'], ['2', 'DPE', '47'], ['2', 'OPT', '22'], ['32', 'DPE', '32'], ['32', 'OPT', '23'],
  ['5', 'OPT', '27'], ['A6', 'OPT', '27']];

function _clonEsElClon_() { return typeof _autopruebaEsElClon_ === 'function' && _autopruebaEsElClon_() === true; }

/** Pública porque el menú la busca por su nombre. Solo corre desde el menú del libro, y solo en el clon. */
function clonResponsablesDePrueba() {
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  var ui = SpreadsheetApp.getUi();
  if (!_clonEsElClon_()) { ui.alert('Esto solo corre en el clon.'); return; }
  var r = ui.alert('Responsables de prueba · Centro de mando',
    'Pone los niveles de la tabla de responsables, crea tres usuarios de prueba de Facturación (sin clave) y llena «Quién responde».\n\n' +
    'Solo escribe lo que falte o sea distinto. Cada cambio queda en WMS_Auditoria.\n\n¿Continuar?', ui.ButtonSet.YES_NO);
  if (r !== ui.Button.YES) return;
  var texto;
  try { texto = _clonResponsables_(); } catch (e) { texto = 'No se pudo: ' + e.message; }
  ui.alert('Responsables de prueba', texto, ui.ButtonSet.OK);
}

/** Lo que hace la función del menú. Devuelve el resumen, sin nombres: solo números de usuario y cuentas. */
function _clonResponsables_() {
  if (!_clonEsElClon_()) throw new Error('Esto solo corre en el clon.');
  var u = _clonMandoUsuarios_(), t = _clonMandoTablas_(), lineas = [];
  lineas.push('Usuarios de prueba de Facturación: ' + (u.creados.length ? 'creados ' + u.creados.join(', ') + ' (sin clave).' : 'ya existían.'));
  lineas.push('Niveles: ' + (u.niveles.length ? 'puestos a ' + u.niveles.join(', ') + '.' : 'ya estaban.'));
  if (u.faltan.length) lineas.push('NO existen en este libro (quedan sin nivel): ' + u.faltan.join(', ') + '.');
  lineas.push('«Quién responde»: ' + t.puestos + ' datos puestos; ' + t.iguales + ' ya estaban.');
  if (t.mal.length) lineas.push('NO se pudieron poner ' + t.mal.length + ':\n· ' + t.mal.slice(0, 12).join('\n· ') + (t.mal.length > 12 ? '\n· …' : ''));
  if (t.puestos) lineas.push('La tabla sale para el cierre en la próxima vuelta del reloj del Centro de mando.');
  return lineas.join('\n');
}

/** Los tres usuarios de prueba de Facturación y los niveles. De WMS_Usuarios no se lee la columna de la clave. */
function _clonMandoUsuarios_() {
  var sh = getWmsSheet_().getSheetByName(SHEET_USUARIOS), out = { creados: [], niveles: [], faltan: [] };
  var L = _sesionLibro_();
  if (!sh || !L) throw new Error('No existe la hoja de usuarios.');
  if (L.col('Nivel') < 0) {
    // La columna «Nivel» va al final de la hoja, nunca en medio.
    var ancho = Math.max(sh.getLastColumn(), 1);
    if (sh.getMaxColumns() < ancho + 1) sh.insertColumnsAfter(sh.getMaxColumns(), 1);
    sh.getRange(1, ancho + 1).setValue('Nivel');
    L = _sesionLibro_();
  }
  var colNivel = L.col('Nivel');
  CLON_MANDO_FACTURACION.forEach(function (f) {
    if (_accesoFilaDeId_(L, f.id) > 0) return;
    var r = _conCandado_(function () {
      var ids = sh.getRange(1, 1, sh.getLastRow(), 1).getValues();
      for (var i = 1; i < ids.length; i++) if (String(ids[i][0]).toUpperCase().trim() === f.id) return { success: false };     // alguien lo creó mientras tanto
      var fila = L.enc.map(function () { return ''; });
      fila[0] = "'" + f.id; fila[1] = "'" + f.nombre; fila[2] = "'sin-texto-" + Utilities.getUuid();      // sin clave en texto
      fila[3] = "'" + f.almacenes; fila[4] = "'ALMACEN"; fila[5] = true; fila[6] = "'conteo"; fila[colNivel] = 3;
      sh.appendRow(fila);
      _auditar_(CLON_MANDO_MARCA, 'clon_responsables', { detalleId: f.id, campo: 'Usuario de prueba de Facturación', antes: '', despues: 'creado, sin clave · nivel 3 · ' + f.almacenes, motivo: CLON_MANDO_MOTIVO });
      return { success: true };
    });
    if (r && r.success) out.creados.push(f.id);
  });
  L = _sesionLibro_();
  Object.keys(CLON_MANDO_NIVELES).forEach(function (n) {
    CLON_MANDO_NIVELES[n].forEach(function (id) {
      var fila = _accesoFilaDeId_(L, id), antes = fila > 0 ? _accesoNivel_(L, fila) : 0;
      if (fila < 1) { out.faltan.push(id); return; }
      if (antes === Number(n)) return;
      var r = _conCandado_(function () {
        if (String(sh.getRange(fila + 1, 1).getValue()).toUpperCase().trim() !== id) return { success: false };                 // la hoja se movió: no se toca
        sh.getRange(fila + 1, colNivel + 1).setValue(Number(n));
        _auditar_(CLON_MANDO_MARCA, 'clon_responsables', { detalleId: id, campo: 'Nivel', antes: antes || '', despues: Number(n), motivo: CLON_MANDO_MOTIVO });
        return { success: true };
      });
      if (r && r.success) out.niveles.push(id);
    });
  });
  if (out.creados.length || out.niveles.length) _sesionInvalidar_();      // las sesiones releen la hoja: el nivel vale al instante
  return out;
}

/** Llena las tres hojas de «Quién responde» con la tabla confirmada, por las mismas reglas con que guarda el Admin. */
function _clonMandoTablas_() {
  var out = { puestos: 0, iguales: 0, mal: [] }, usuarios = _mandoUsuarios_(), estado = _mandoEstado_(), T = _mandoTablasLeer_();
  var poner = function (tabla, llave, campo, valor) {
    var v = _mandoTablaValidar_({ tabla: tabla, llave: llave, campo: campo, valor: valor }, T, usuarios, estado);
    if (v.error) { out.mal.push(_clonMandoDonde_(tabla, llave, campo) + ': ' + v.error); return; }
    var r = _conCandado_(function () {
      var c = _mandoTablaEscribir_(v);
      if (c.error) return { success: false, error: c.error };
      if (c.igual) return { success: true, igual: true };
      _auditar_(CLON_MANDO_MARCA, MANDO_TABLAS[tabla].accion, { campo: _mandoCambioTexto_(v), antes: c.antes, despues: c.despues, motivo: CLON_MANDO_MOTIVO });
      _mandoWmsPendiente_();
      return { success: true };
    });
    if (!r || !r.success) { out.mal.push(_clonMandoDonde_(tabla, llave, campo) + ': ' + ((r && (r.error || r.msg)) || 'no se guardó')); return; }
    if (r.igual) out.iguales++; else out.puestos++;
    // Lo que se va poniendo cuenta para validar lo siguiente (el alterno contra su titular), sin volver a leer las hojas.
    var def = MANDO_TABLAS[tabla], fila = T[tabla].filter(function (x) { return def.llave.every(function (k) { return _mandoId_(x[k]) === _mandoId_(v.llave[k]); }); })[0];
    if (!fila) { fila = {}; def.llave.forEach(function (k) { fila[k] = v.llave[k]; }); def.campos.forEach(function (k) { fila[k] = ''; }); T[tabla].push(fila); }
    fila[campo] = v.valor;
  };
  CLON_MANDO_ALMACENES.forEach(function (alm, i) {
    ['Inventario', 'Almacén', 'Despacho'].forEach(function (a) { poner('areas', { Area: a, AlmacenID: alm }, 'Dueno', CLON_MANDO_ENCARGADO[i]); });
    ['Saldos', 'Sistemas'].forEach(function (a) { poner('areas', { Area: a, AlmacenID: alm }, 'Dueno', '2'); });
    poner('areas', { Area: 'Logística', AlmacenID: alm }, 'Dueno', CLON_MANDO_LOGISTICA[i]);
    poner('areas', { Area: 'Logística', AlmacenID: alm }, 'DuenoSinRecepcion', CLON_MANDO_SIN_RECEPCION[i]);
    poner('areas', { Area: 'Logística', AlmacenID: alm }, 'Seguimiento', '2');
    poner('areas', { Area: 'Facturación', AlmacenID: alm }, 'Dueno', CLON_MANDO_FACTURA[i]);
    poner('areas', { Area: 'Facturación', AlmacenID: alm }, 'Seguimiento', '2');
    var c = { AlmacenID: alm };
    poner('config', c, 'Nivel4', '2');
    poner('config', c, 'Nivel5', CLON_MANDO_NIVEL5[i]);
    poner('config', c, 'FirmaTitular', CLON_MANDO_NIVEL5[i]);
    poner('config', c, 'FirmaAlterno', CLON_MANDO_ALTERNO[i]);
    poner('config', c, 'FirmaDesde', 5000);
    poner('config', c, 'RegistraSIC', '2');
    poner('config', c, 'RegistraSICAlterno', '32');
  });
  // El cruce con el SIC: la fila que ya existe no se toca (si alguien le puso fecha de fin, se queda con ella).
  CLON_MANDO_SIC.forEach(function (s) {
    var ya = T.sic.some(function (x) { return _mandoId_(x.UsuarioID) === _mandoId_(s[0]) && x.Empresa === s[1] && String(x.UsuarioSIC) === s[2]; });
    if (ya) { out.iguales++; return; }
    poner('sic', { UsuarioID: s[0], Empresa: s[1], UsuarioSIC: s[2] }, 'Hasta', '');
  });
  return out;
}

function _clonMandoDonde_(tabla, llave, campo) {
  if (tabla === 'areas') return campo + ' de ' + llave.Area + ' del ' + llave.AlmacenID;
  if (tabla === 'config') return campo + ' del ' + llave.AlmacenID;
  return 'usuario ' + llave.UsuarioID + ' = ' + llave.Empresa + ' ' + llave.UsuarioSIC;
}
