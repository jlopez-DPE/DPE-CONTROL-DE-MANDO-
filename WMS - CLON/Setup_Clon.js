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
