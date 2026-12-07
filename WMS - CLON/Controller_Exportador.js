/**
 * ============================================================================
 * EXPORTADOR DE INSTANTÁNEAS (Controller_Exportador.gs)
 * ============================================================================
 *
 * PARA QUÉ
 *
 *   El cierre semanal necesita leer las hojas del WMS todas las noches, y hoy
 *   eso depende de que alguien baje un .xlsx a mano. Este módulo hace que el
 *   propio WMS arme la instantánea: una copia fiel de sus hojas, en texto,
 *   con la hora en que se tomó.
 *
 * POR QUÉ EL WMS Y NO EL MOTOR
 *
 *   El dominio tiene desactivado el acceso «cualquier persona» para
 *   aplicaciones web, así que el motor no puede entrar a buscar. Cuando el que
 *   tiene los permisos es el que empuja, no hace falta credencial nueva: el
 *   disparador corre con la cuenta de quien lo instala. Es el mismo camino que
 *   ya funcionó para el tablero.
 *
 * LO QUE NUNCA SALE
 *
 *   La contraseña de WMS_Usuarios no se copia, y la hoja de caché del
 *   dashboard tampoco: no es dato, es un sobrante de pantalla.
 *
 * ESTE MÓDULO NO ESCRIBE EN NINGUNA HOJA DEL WMS
 *
 *   Solo lee. Lo único que escribe es el archivo de la instantánea en Drive.
 *   Si algún día alguien le agrega una escritura al WMS, deja de ser un
 *   exportador y se convierte en un riesgo.
 */

var EXPORT_PREFIJO = 'WMS_';
// La bitácora del acceso (quién entró, quién pidió un código) tampoco es dato del WMS, ni el avance de cada quien en el manual,
// ni la bitácora de «Usuarios y roles» (24/11/2026: al llegar sin declarar, el cierre rechazó la instantánea entera desde el 23/11).
// WMS_Alertas y WMS_KPI_Diario (25/11/2026, Centro de mando M1): las llena el WMS con lo que le publica el cierre. Son salida
// del cierre: devolvérselas sería darle la vuelta al círculo. Se excluyen en el mismo cambio en que se crean.
// WMS_Diferencias y WMS_OC_Enlaces (26/11/2026): las llena el módulo de turnos con lo que le manda el servicio de recepción; el
// WMS solo las enseña. El cierre ya lee esos datos del servicio, que es su dueño, y los enlaces de entrada de cada orden de
// compra no tienen por qué salir del libro. El cierre las ignora desde el 25/11; desde hoy tampoco viajan en la copia.
// WMS_Mando_Extra (03/12/2026, rediseño R1): lo que el formato 3 del cierre trae de más (12 meses, agendas). También es salida
// del cierre: se excluye en el mismo cambio en que se crea.
var EXPORT_HOJAS_FUERA = { 'WMS_Dashboard_Cache': true, 'WMS_Log_Accesos': true, 'WMS_Capacitacion': true, 'WMS_Usuarios_Cambios': true,
                           'WMS_Alertas': true, 'WMS_KPI_Diario': true, 'WMS_Diferencias': true, 'WMS_OC_Enlaces': true,
                           'WMS_Mando_Extra': true };
// Lo que el motor local publica en el libro (indicadores, productos, UOM,
// calibracion, bitacora) no es dato del WMS: es su propia salida. Copiarlo de
// vuelta seria darle la vuelta al circulo, y ademas ninguna regla lo lee.
var EXPORT_PREFIJOS_FUERA = ['WMS_Motor_'];
// De los usuarios no sale nada del acceso: ni la clave, ni su huella, ni el código, ni la espera (ver Auth.js).
var EXPORT_COLUMNAS_FUERA = { 'WMS_Usuarios': {
  'Password': true, 'ClaveSalV1': true, 'ClaveHashV1': true, 'CodigoHash': true, 'CodigoExpira': true, 'CodigoIntentos': true, 'BloqueoHasta': true
} };
var EXPORT_PROP_CARPETA = 'EXPORT_FOLDER_ID';   // carpeta de Drive donde se deja el archivo
var EXPORT_COPIAS = 14;                          // instantáneas que se conservan
var EXPORT_HORA = 19;                            // la hora de la foto del cierre
var EXPORT_MAX_FILAS = 5000;                     // tope por página cuando se pide por partes

/**
 * El valor tal como se ve, no como JavaScript lo imagina.
 *
 * Las fechas se escriben con el mismo patrón siempre, porque una fecha que se
 * serializa distinta en cada corrida hace que toda la hoja parezca cambiada.
 * Los números van con todos sus dígitos: recortarlos aquí sería inventar
 * precisión que el WMS no tiene, o perder la que sí tiene.
 */
function _expoTexto_(v, mostrado) {
  if (v === null || v === undefined) return '';
  if (v instanceof Date) {
    // Una celda de solo hora (HoraLlegada, HoraSalida) no guarda una fecha: guarda
    // una fraccion de dia sobre el 30/12/1899. Al convertirla a Date, Sheets usa el
    // huso de aquella epoca -tiempo medio local, con minutos sueltos- y la hora sale
    // corrida: 08:15 se volvia 08:07:36. Para esas celdas vale lo que se ve.
    if (v.getFullYear() < 1900) return mostrado === undefined ? '' : String(mostrado);
    return Utilities.formatDate(v, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss.SSS');
  }
  if (typeof v === 'boolean') return v ? 'TRUE' : 'FALSE';
  return String(v);
}

/** ¿Esta hoja es dato del WMS, o algo que solo vive en el libro? */
function _expoEntra_(nombre) {
  if (nombre.indexOf(EXPORT_PREFIJO) !== 0 || EXPORT_HOJAS_FUERA[nombre]) return false;
  for (var i = 0; i < EXPORT_PREFIJOS_FUERA.length; i++) {
    if (nombre.indexOf(EXPORT_PREFIJOS_FUERA[i]) === 0) return false;
  }
  return true;
}

/** Las hojas que entran: las del WMS, menos las que no son dato. */
function _expoHojas_(libro) {
  return libro.getSheets().filter(function (h) { return _expoEntra_(h.getName()); });
}

/** Lee una hoja completa y devuelve {columnas, filas} en texto. */
function _expoLeerHoja_(hoja, desde, cantidad) {
  var nombre = hoja.getName();
  var ultimaFila = hoja.getLastRow();
  var ultimaCol = hoja.getLastColumn();
  if (ultimaFila < 1 || ultimaCol < 1) return { columnas: [], filas: [], total: 0 };

  var cabecera = hoja.getRange(1, 1, 1, ultimaCol).getValues()[0].map(_expoTexto_);
  var fuera = EXPORT_COLUMNAS_FUERA[nombre] || {};
  var indices = [];
  for (var i = 0; i < cabecera.length; i++) {
    if (cabecera[i] !== '' && !fuera[cabecera[i]]) indices.push(i);
  }

  var total = Math.max(0, ultimaFila - 1);
  var inicio = Math.max(2, desde || 2);
  var cuantas = Math.min(cantidad || EXPORT_MAX_FILAS, EXPORT_MAX_FILAS, ultimaFila - inicio + 1);
  var filas = [];
  if (cuantas > 0) {
    var rango = hoja.getRange(inicio, 1, cuantas, ultimaCol);
    var crudo = rango.getValues();
    var visto = rango.getDisplayValues();
    for (var f = 0; f < crudo.length; f++) {
      var fila = [];
      for (var k = 0; k < indices.length; k++) {
        fila.push(_expoTexto_(crudo[f][indices[k]], visto[f][indices[k]]));
      }
      filas.push(fila);
    }
  }
  return {
    columnas: indices.map(function (k) { return cabecera[k]; }),
    filas: filas, desde: inicio, total: total
  };
}

/**
 * La hoja entera, por páginas de EXPORT_MAX_FILAS.
 *
 * Antes la instantánea leía una sola página: una hoja de más de 5,000 renglones
 * llegaba cortada, el motor veía que el total declarado no cuadraba y la
 * rechazaba entera. El detalle de conteos del clon ya tiene 4,511; el del WMS
 * real tiene más.
 */
function _expoLeerTodo_(hoja) {
  var d = _expoLeerHoja_(hoja, 2, EXPORT_MAX_FILAS);
  var filas = d.filas;
  while (filas.length < d.total) {
    var p = _expoLeerHoja_(hoja, 2 + filas.length, EXPORT_MAX_FILAS);
    if (!p.filas.length) break;
    filas = filas.concat(p.filas);
  }
  return { columnas: d.columnas, filas: filas, total: d.total };
}

/**
 * La instantánea completa: todas las hojas, en texto, con su hora.
 *
 * `generado` es lo que el cierre usa como hora de extracción, y va en hora
 * local: una marca en UTC cae el día anterior y manda la foto a la semana
 * equivocada.
 */
function exportarInstantanea_() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hojas = {};
  var conteos = {};
  _expoHojas_(libro).forEach(function (h) {
    var d = _expoLeerTodo_(h);
    hojas[h.getName()] = { columnas: d.columnas, filas: d.filas, total: d.total };
    conteos[h.getName()] = d.total;
  });
  return {
    generado: Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss'),
    zona: SCRIPT_TIMEZONE,
    libro: libro.getName(),
    libro_id: libro.getId(),
    version: 1,
    hojas: hojas,
    conteos: conteos
  };
}

/**
 * Una hoja por partes, para el día en que el motor pueda pedirla directo.
 * Existe ya para que el formato sea el mismo por cualquier camino.
 */
function exportarHoja_(nombre, desde, cantidad) {
  var hoja = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(nombre);
  if (!hoja) throw new Error('No existe la hoja ' + nombre);
  if (!_expoEntra_(nombre)) throw new Error('Esa hoja no se exporta: ' + nombre);
  var d = _expoLeerHoja_(hoja, desde, cantidad);
  d.hoja = nombre;
  d.generado = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  return d;
}

/**
 * Deja la instantánea en Drive y borra las más viejas.
 *
 * Comprimida, porque son varios miles de filas y Drive guarda una copia por
 * noche. El nombre lleva la fecha y la hora: el cierre busca la última antes
 * del corte, no «la del archivo».
 */
function exportarInstantaneaADrive(e) {
  // Fase 0 (26/11/2026): es pública porque su disparador la busca por el nombre, pero solo corre si la llama su
  // disparador, o a mano desde el libro (su editor). Desde el navegador no hace nada.
  if (!_esDisparoReal_(e, 'exportarInstantaneaADrive') && !_esMenuDelLibro_()) throw new Error('Solo la corre su disparador.');
  var props = PropertiesService.getScriptProperties();
  var carpetaId = props.getProperty(EXPORT_PROP_CARPETA);
  if (!carpetaId) {
    throw new Error('Falta la propiedad ' + EXPORT_PROP_CARPETA +
                    ' (el ID de la carpeta de Drive donde se deja la instantánea)');
  }
  var carpeta = DriveApp.getFolderById(carpetaId);
  var datos = exportarInstantanea_();
  var sello = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyyMMdd_HHmm');
  var nombre = 'wms_instantanea_' + sello + '.json.gz';
  var crudo = Utilities.newBlob(JSON.stringify(datos), 'application/json', 'wms.json');
  var archivo = carpeta.createFile(Utilities.gzip(crudo, nombre));

  // Se conservan las últimas EXPORT_COPIAS: nada se pisa, lo viejo se retira.
  var viejas = [];
  var it = carpeta.getFiles();
  while (it.hasNext()) {
    var f = it.next();
    if (f.getName().indexOf('wms_instantanea_') === 0) viejas.push(f);
  }
  viejas.sort(function (a, b) { return b.getName().localeCompare(a.getName()); });
  for (var i = EXPORT_COPIAS; i < viejas.length; i++) viejas[i].setTrashed(true);

  Logger.log('Instantánea: ' + nombre + ' · ' + JSON.stringify(datos.conteos));
  return { archivo: nombre, id: archivo.getId(), conteos: datos.conteos,
           generado: datos.generado, conservadas: Math.min(viejas.length, EXPORT_COPIAS) };
}

/** Instala el disparador de las 19:00, la hora de la foto. Idempotente. */
function instalarDisparadorExportacion() {
  quitarDisparadorExportacion();
  ScriptApp.newTrigger('exportarInstantaneaADrive')
      .timeBased().atHour(EXPORT_HORA).everyDays(1).create();
  return 'Disparador instalado: exportarInstantaneaADrive, todos los días a las ' +
         EXPORT_HORA + ':00 (' + SCRIPT_TIMEZONE + ')';
}

function quitarDisparadorExportacion() {
  var n = 0;
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'exportarInstantaneaADrive') {
      ScriptApp.deleteTrigger(t); n++;
    }
  });
  return 'Disparadores retirados: ' + n;
}

/** Diagnóstico desde el editor: qué falta para que la exportación corra sola. */
function verificarExportador() {
  var props = PropertiesService.getScriptProperties();
  var carpetaId = props.getProperty(EXPORT_PROP_CARPETA);
  var lineas = [];
  lineas.push(carpetaId ? 'Carpeta de Drive configurada' :
              'FALTA la propiedad ' + EXPORT_PROP_CARPETA);
  if (carpetaId) {
    try {
      lineas.push('Carpeta: ' + DriveApp.getFolderById(carpetaId).getName());
    } catch (err) {
      lineas.push('La carpeta no se pudo abrir: ' + err.message);
    }
  }
  // En un proyecto que declara sus permisos a mano (oauthScopes) puede faltar
  // el de leer los disparadores: eso no impide exportar, y se ven en el menú
  // Activadores. El WMS original los declara así.
  try {
    var disparadores = ScriptApp.getProjectTriggers().filter(function (t) {
      return t.getHandlerFunction() === 'exportarInstantaneaADrive';
    });
    lineas.push(disparadores.length ? 'Disparador instalado' : 'Sin disparador (corre a mano)');
  } catch (err) {
    lineas.push('No se pudieron leer los disparadores (' + err.message + '): míralos en el menú Activadores');
  }
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  // El motor acepta instantáneas de UN libro: este nombre y este ID son los que
  // hay que darle al pasar del clon al WMS real (cargar.py --cambiar-libro-wms).
  lineas.push('Libro: ' + libro.getName() + ' · ID ' + libro.getId());
  lineas.push('Hojas que se exportarían: ' + _expoHojas_(libro).map(function (h) {
    return h.getName() + ' (' + Math.max(0, h.getLastRow() - 1) + ')';
  }).join(', '));
  Logger.log(lineas.join('\n'));
  return lineas.join('\n');
}
