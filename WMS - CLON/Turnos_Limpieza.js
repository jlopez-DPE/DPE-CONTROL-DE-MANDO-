/**
 * Turnos_Limpieza.js - Borra del clon las pruebas del servicio de recepción hechas hasta el 03/11/2026
 * (planificacion/etapa-05/plan-pruebas-por-rol.md). SOLO EN EL LIBRO DEL CLON (TURNOS_LIBRO_CLON).
 *
 * Se corre a mano desde el editor de Apps Script:
 *   turnosLimpiarPruebasVer()      cuenta lo que borraría, hoja por hoja; no toca nada
 *   turnosLimpiarPruebasBorrar()   copia cada fila a la hoja «_pruebas_hasta_2026-11-03» y después la borra
 *
 * Qué borra:
 *   WMS_Recepcion_Llegada        las filas cuyo ServicioID es un turno de la lista
 *   WMS_Diferencias, WMS_OC_Enlaces   todas sus filas (solo las escribe el servicio)
 *   WMS_Conteos_Header (A), WMS_Conteos_Detalle (B), WMS_Logistica_Historial (B)
 *                                solo las filas cuyo ConteoID / REC está en la lista: las REC manuales del WMS se quedan
 * La lista la deja turnos/limpiar_pruebas.py en limpieza/ids.json de la carpeta del puente (TURNOS_PUENTE_CARPETA).
 */
var LIMPIEZA_RESPALDO = '_pruebas_hasta_2026-11-03';

function turnosLimpiarPruebasVer() {
  return _turnosLimpiar_(true);
}

function turnosLimpiarPruebasBorrar() {
  return _turnosLimpiar_(false);
}

function _limpiezaIds_(carpetaId) {
  var it = DriveApp.getFolderById(carpetaId).getFoldersByName('limpieza');
  if (!it.hasNext()) throw new Error('Falta la carpeta «limpieza» del puente: corra antes turnos/limpiar_pruebas.py --ver.');
  var f = it.next().getFilesByName('ids.json');
  if (!f.hasNext()) throw new Error('Falta limpieza/ids.json en el puente.');
  return JSON.parse(f.next().getBlob().getDataAsString('UTF-8'));
}

function _turnosLimpiar_(ver) {
  var ss = getWmsSheet_();
  if (ss.getId() !== TURNOS_LIBRO_CLON) throw new Error('Esta limpieza es solo para el libro del clon; este libro es otro. No se tocó nada.');
  var p = _turnosProps_();
  if (!p.puente) throw new Error('Falta la propiedad TURNOS_PUENTE_CARPETA.');
  var ids = _limpiezaIds_(p.puente), conteos = {}, turnos = {};
  (ids.conteos || []).forEach(function (x) { conteos[String(x).trim()] = true; });
  (ids.turnos || []).forEach(function (x) { turnos[String(x).trim()] = true; });
  var plan = [
    { hoja: TURNOS_HOJA, columna: 'ServicioID', en: turnos },
    { hoja: SHEET_DIFERENCIAS, todas: true },
    { hoja: 'WMS_OC_Enlaces', todas: true },
    { hoja: SHEET_HEADER, indice: 0, en: conteos },
    { hoja: SHEET_DETALLE, indice: 1, en: conteos },
    { hoja: SHEET_HISTORIAL_LOG, indice: 1, en: conteos }
  ];
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  var salida = ['Lista del ' + ids.generado + ': ' + (ids.recs || []).length + ' REC, ' + (ids.conteos || []).length + ' conteos, ' + (ids.turnos || []).length + ' turnos.'];
  try {
    var resp = null;
    plan.forEach(function (x) {
      var sh = ss.getSheetByName(x.hoja);
      if (!sh || sh.getLastRow() < 2) { salida.push(x.hoja + ': 0 filas'); return; }
      var v = sh.getDataRange().getValues(), enc = v[0].map(String);
      var col = x.columna ? enc.indexOf(x.columna) : x.indice;
      if (!x.todas && (col === undefined || col < 0)) throw new Error('La hoja ' + x.hoja + ' no tiene la columna ' + x.columna + '. No se tocó nada de esa hoja.');
      var filas = [];
      for (var i = 1; i < v.length; i++) {
        var vacia = v[i].every(function (c) { return c === '' || c === null; });
        if (vacia) continue;
        if (x.todas || x.en[String(v[i][col]).trim()]) filas.push(i);
      }
      salida.push(x.hoja + ': ' + filas.length + ' de ' + (v.length - 1) + ' filas' + (ver ? ' se borrarían' : ' borradas'));
      if (ver || !filas.length) return;
      // Primero la copia: el título, el encabezado y las filas, en la hoja de respaldo.
      resp = resp || ss.getSheetByName(LIMPIEZA_RESPALDO) || ss.insertSheet(LIMPIEZA_RESPALDO);
      var ancho = enc.length;
      if (resp.getMaxColumns() < ancho) resp.insertColumnsAfter(resp.getMaxColumns(), ancho - resp.getMaxColumns());
      var desde = resp.getLastRow() + 2;
      resp.getRange(desde, 1).setValue(x.hoja + ' · ' + filas.length + ' filas · ' + new Date());
      var bloque = [v[0]].concat(filas.map(function (i) { return v[i]; }));
      resp.getRange(desde + 1, 1, bloque.length, ancho).setValues(bloque);
      SpreadsheetApp.flush();
      // Después el borrado, de abajo hacia arriba y por tramos seguidos.
      for (var k = filas.length - 1; k >= 0;) {
        var fin = filas[k], ini = fin;
        while (k - 1 >= 0 && filas[k - 1] === ini - 1) { k--; ini--; }
        sh.deleteRows(ini + 1, fin - ini + 1);
        k--;
      }
    });
  } finally {
    lock.releaseLock();
  }
  Logger.log(salida.join('\n'));
  return salida;
}
