/**
 * Importar.gs - Trae los resultados desde dos CSV en Drive.
 *
 * POR QUE EXISTE ESTA VIA
 *
 *   El diseno original era que el motor publicara solo, con un POST a la Web
 *   App. No se pudo: el administrador del dominio tiene desactivado el acceso
 *   "cualquier persona" para aplicaciones web, y con acceso "dominio" el
 *   motor tendria que autenticarse con una credencial OAuth propia que hoy no
 *   existe. Las de clasp no sirven -alcanzan drive.metadata.readonly y el
 *   script necesita spreadsheets-.
 *
 *   Asi que el motor deja dos CSV, alguien los sube a Drive, y este menu los
 *   importa. Son dos pasos manuales y ninguna credencial nueva.
 *
 *   Cuando exista el cliente OAuth, doPost vuelve a ser el camino y esto
 *   queda como respaldo. La hoja no se entera de la diferencia: las dos vias
 *   escriben lo mismo.
 *
 * EL MOTOR SIGUE SIENDO LA UNICA FUENTE
 *
 *   Aqui no se calcula nada, igual que en doPost. Se leen los CSV que el
 *   motor escribio y se copian tal cual.
 */

var PATRON_HALLAZGOS = 'hallazgos_';
var PATRON_INDICADORES = 'indicadores_';


function importarDesdeDrive() {
  var ui = SpreadsheetApp.getUi();
  try {
    var h = archivoMasReciente(PATRON_HALLAZGOS);
    var i = archivoMasReciente(PATRON_INDICADORES);
    if (!h || !i) {
      ui.alert('No se encontraron los CSV',
               'Hay que subir a Drive los dos archivos que escribe el motor:\n' +
               '  hallazgos_FECHA.csv\n  indicadores_FECHA.csv\n\n' +
               'Estan en data/salida/ de la carpeta del motor.',
               ui.ButtonSet.OK);
      return;
    }

    // El trabajo lo hace importar(), en Disparador.gs, para que el menu y el
    // disparador no tengan cada uno su version de la misma logica.
    var r = importar(h, i);
    if (!r.ok) {
      ui.alert('No se importo', r.mensaje, ui.ButtonSet.OK);
      return;
    }
    PropertiesService.getScriptProperties().setProperty(CLAVE_ULTIMO, h.getId());
    ui.alert('Importado',
             'Conteo ' + r.conteo + '\n' +
             r.hallazgos + ' hallazgos, ' + r.indicadores + ' indicadores.\n\n' +
             'Archivos: ' + r.archivos,
             ui.ButtonSet.OK);
  } catch (err) {
    ui.alert('No se pudo importar', String(err), ui.ButtonSet.OK);
  }
}


/** El CSV mas nuevo cuyo nombre empiece por el patron. */
function archivoMasReciente(patron) {
  var it = DriveApp.searchFiles(
      'title contains "' + patron + '" and trashed = false');
  var mejor = null;
  while (it.hasNext()) {
    var f = it.next();
    if (f.getName().indexOf(patron) !== 0) { continue; }
    if (!mejor || f.getLastUpdated() > mejor.getLastUpdated()) { mejor = f; }
  }
  return mejor;
}


/**
 * Lee el CSV a objetos, respetando las cabeceras del motor.
 *
 * El motor escribe con BOM para que Excel no rompa los acentos; hay que
 * quitarlo o la primera cabecera queda con un caracter invisible delante y
 * la columna "conteo" no se encuentra nunca.
 */
function leerCsv(archivo) {
  var texto = archivo.getBlob().getDataAsString('UTF-8');
  if (texto.charCodeAt(0) === 0xFEFF) { texto = texto.slice(1); }
  var filas = Utilities.parseCsv(texto);
  if (filas.length < 2) { return []; }
  var cols = filas.shift();
  return filas.map(function (fila) {
    var o = {};
    cols.forEach(function (c, k) {
      var v = fila[k];
      // Los numeros llegan como texto; el tablero los necesita numericos para
      // poder formatearlos y sumarlos.
      if (c === 'diferencia' || c === 'valor') {
        var n = parseFloat(String(v).replace(/,/g, ''));
        v = isNaN(n) ? v : n;
      }
      o[c] = v;
    });
    return o;
  });
}
