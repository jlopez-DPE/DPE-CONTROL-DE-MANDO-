/**
 * Tablero.gs - Arma la vista que mira la gerencia.
 *
 * NO CALCULA NADA
 *
 *   Los indicadores llegan ya calculados desde el motor. Este archivo los
 *   ordena y los pinta. Si el tablero recalculara por su cuenta habria dos
 *   versiones del mismo numero -la del motor y la de la hoja- y tarde o
 *   temprano dejarian de coincidir, sin que nadie sepa cual creer.
 *
 *   La unica excepcion es el estatus por familia, y se calcula con la misma
 *   regla que el redactor en Python: manda el hallazgo mas debil. Una familia
 *   con cinco referencias conciliadas y una en investigacion no esta
 *   conciliada.
 *
 * LO PRIMERO QUE SE VE ES SI EL DATO ESTA FRESCO
 *
 *   El motor corre a mano, cuando hay algo que investigar. Un tablero que
 *   muestra cifras de hace tres semanas sin decirlo es peor que no tener
 *   tablero, asi que la antiguedad va arriba y se pone en rojo sola.
 */

var HOJA_TABLERO = 'Tablero';
var DIAS_PARA_AVISAR = 7;

var COLOR = {
  titulo:  '#0E141A',
  suave:   '#55606A',
  linea:   '#DBDEDB',
  fondo:   '#F2F3F1',
  bueno:   '#2E6B4F',
  aviso:   '#BC5215',
  malo:    '#A62B1F',
  dato:    '#0369A1'
};
var ESTATUS_COLOR = {
  'CONCILIADO': COLOR.bueno,
  'CONCILIACIÓN PENDIENTE': COLOR.aviso,
  'EN INVESTIGACIÓN': COLOR.dato
};
var VEREDICTO_COLOR = {
  'CONFIRMADA': COLOR.bueno,
  'DEBILITADA': COLOR.aviso,
  'REFUTADA': COLOR.malo,
  'NO VERIFICABLE': COLOR.suave
};
// Mismo orden que redactor.estatus_familia: manda el mas debil
var PESO_ESTATUS = {'CONFIRMADA': 0, 'DEBILITADA': 1, 'REFUTADA': 2,
                    'NO VERIFICABLE': 2};
var ESTATUS_DE = ['CONCILIADO', 'CONCILIACIÓN PENDIENTE', 'EN INVESTIGACIÓN'];


function onOpen() {
  SpreadsheetApp.getUi()
      .createMenu('Tablero')
      .addItem('Importar resultados desde Drive', 'importarDesdeDrive')
      .addItem('Actualizar tablero', 'construirTablero')
      .addSeparator()
      .addItem('Importar sola cada 15 min', 'instalarDisparador')
      .addItem('Dejar de importar sola', 'quitarDisparador')
      .addSeparator()
      .addItem('Ver ultimas publicaciones', 'verBitacora')
      .addItem('Verificar configuracion', 'verificarConfiguracion')
      .addToUi();
}


function leerHoja(nombre) {
  var hoja = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(nombre);
  if (!hoja || hoja.getLastRow() < 2) { return []; }
  var datos = hoja.getDataRange().getValues();
  var cols = datos.shift();
  return datos.map(function (fila) {
    var o = {};
    cols.forEach(function (c, i) { o[c] = fila[i]; });
    return o;
  });
}


/** El conteo mas reciente publicado, que es el que la gerencia quiere ver. */
function conteoVigente(hallazgos) {
  var conteos = hallazgos.map(function (h) { return comoTexto(h.conteo); });
  return conteos.sort().pop();
}


function estatusFamilia(filas) {
  var peor = 0;
  filas.forEach(function (f) {
    var p = PESO_ESTATUS[f.veredicto];
    if (p === undefined) { p = 2; }
    if (p > peor) { peor = p; }
  });
  return ESTATUS_DE[peor];
}


function construirTablero() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hallazgos = leerHoja(HOJA_HALLAZGOS);
  if (!hallazgos.length) {
    SpreadsheetApp.getUi().alert('Todavia no hay hallazgos publicados.');
    return;
  }
  var conteo = conteoVigente(hallazgos);
  var delConteo = hallazgos.filter(function (h) {
    return comoTexto(h.conteo) === conteo;
  });
  var indicadores = leerHoja(HOJA_INDICADORES).filter(function (i) {
    return comoTexto(i.conteo) === conteo;
  });

  var hoja = libro.getSheetByName(HOJA_TABLERO);
  if (!hoja) { hoja = libro.insertSheet(HOJA_TABLERO, 0); }
  hoja.clear();
  hoja.clearConditionalFormatRules();
  hoja.setHiddenGridlines(true);

  var f = 1;
  f = pintarEncabezado(hoja, f, conteo, delConteo);
  f = pintarIndicadores(hoja, f, indicadores);
  f = pintarFamilias(hoja, f, delConteo);
  f = pintarHallazgos(hoja, f, delConteo);

  hoja.setColumnWidth(1, 280);
  [2, 3, 4].forEach(function (c) { hoja.setColumnWidth(c, 130); });
  hoja.setColumnWidth(5, 190);
  hoja.setColumnWidth(6, 160);
  libro.setActiveSheet(hoja);
}


/**
 * Titulo y antiguedad del dato.
 *
 * La antiguedad va antes que cualquier cifra: si el motor no ha corrido en
 * tres semanas, eso es lo primero que hay que saber para leer lo de abajo.
 */
function pintarEncabezado(hoja, f, conteo, filas) {
  hoja.getRange(f, 1).setValue('INFORME DE DISCREPANCIAS')
      .setFontSize(16).setFontWeight('bold').setFontColor(COLOR.titulo);
  hoja.getRange(f, 5).setValue('Conteo ' + conteo)
      .setFontColor(COLOR.suave).setHorizontalAlignment('right');
  f++;

  var generado = filas.length ? comoTexto(filas[0].generado) : '';
  var dias = null;
  var fecha = new Date(generado);
  if (generado && !isNaN(fecha.getTime())) {
    dias = Math.floor((new Date() - fecha) / 86400000);
  }
  var texto = generado
      ? 'Analizado el ' + generado + (dias === null ? '' : ' · hace ' + dias + ' dias')
      : 'Sin fecha de analisis';
  var celda = hoja.getRange(f, 1, 1, 6).merge().setValue(texto);
  celda.setFontColor(dias !== null && dias > DIAS_PARA_AVISAR ? COLOR.malo : COLOR.suave);
  if (dias !== null && dias > DIAS_PARA_AVISAR) {
    celda.setValue(texto + '  —  el motor no corre desde hace ' + dias +
                   ' dias; estas cifras pueden estar vencidas')
         .setFontWeight('bold');
  }
  return f + 2;
}


/** Los indicadores tal como los calculo el motor, sin recalcular ninguno. */
function pintarIndicadores(hoja, f, indicadores) {
  if (!indicadores.length) { return f; }
  hoja.getRange(f, 1).setValue('INDICADORES')
      .setFontWeight('bold').setFontColor(COLOR.suave).setFontSize(9);
  f++;
  indicadores.forEach(function (i) {
    var esDinero = String(i.detalle).indexOf('RD$') >= 0;
    var valor = Number(i.valor);
    hoja.getRange(f, 1).setValue(i.indicador).setFontColor(COLOR.titulo);
    var c = hoja.getRange(f, 2).setValue(valor)
        .setFontWeight('bold').setHorizontalAlignment('right');
    if (esDinero) {
      c.setNumberFormat('"RD$" #,##0');
      c.setFontColor(valor < 0 ? COLOR.malo : COLOR.bueno);
    } else {
      c.setNumberFormat('#,##0');
    }
    hoja.getRange(f, 3, 1, 4).merge().setValue(
        String(i.detalle).replace('RD$', '').trim())
        .setFontColor(COLOR.suave).setFontSize(9);
    f++;
  });
  return f + 1;
}


function pintarFamilias(hoja, f, filas) {
  var porFamilia = {};
  filas.forEach(function (h) {
    var k = h.familia || 'Sin familia';
    if (!porFamilia[k]) { porFamilia[k] = []; }
    porFamilia[k].push(h);
  });

  hoja.getRange(f, 1).setValue('POR FAMILIA')
      .setFontWeight('bold').setFontColor(COLOR.suave).setFontSize(9);
  f++;
  var cab = ['Familia', 'Items', 'Diferencia', 'Valor', 'Estatus'];
  hoja.getRange(f, 1, 1, cab.length).setValues([cab])
      .setBackground(COLOR.fondo).setFontWeight('bold')
      .setFontSize(9).setFontColor(COLOR.suave);
  f++;

  Object.keys(porFamilia).sort().forEach(function (fam) {
    var g = porFamilia[fam];
    var dif = 0, val = 0;
    g.forEach(function (h) {
      dif += Number(h.diferencia) || 0;
      val += Number(h.valor) || 0;
    });
    var est = estatusFamilia(g);
    hoja.getRange(f, 1, 1, 5).setValues([[fam, g.length, dif, val, est]]);
    hoja.getRange(f, 3).setNumberFormat('#,##0.00');
    hoja.getRange(f, 4).setNumberFormat('"RD$" #,##0')
        .setFontColor(val < 0 ? COLOR.malo : COLOR.bueno);
    hoja.getRange(f, 5).setFontColor(ESTATUS_COLOR[est] || COLOR.suave)
        .setFontWeight('bold').setFontSize(9);
    f++;
  });
  return f + 1;
}


/**
 * Los hallazgos, ordenados por lo que mas pesa en dinero.
 *
 * El veredicto va en su propia columna y con color porque es lo que dice
 * cuanto se le puede creer a la causa de al lado. Sin el, "Ajuste incorrecto"
 * se lee igual venga de un hallazgo confirmado o de uno que no sobrevivio.
 */
function pintarHallazgos(hoja, f, filas) {
  hoja.getRange(f, 1).setValue('HALLAZGOS')
      .setFontWeight('bold').setFontColor(COLOR.suave).setFontSize(9);
  f++;
  var cab = ['Producto', 'Diferencia', 'Valor', 'Causa', 'Confianza', 'Verificacion'];
  hoja.getRange(f, 1, 1, cab.length).setValues([cab])
      .setBackground(COLOR.fondo).setFontWeight('bold')
      .setFontSize(9).setFontColor(COLOR.suave);
  hoja.setFrozenRows(f);
  f++;

  var orden = filas.slice().sort(function (a, b) {
    return Math.abs(Number(b.valor) || 0) - Math.abs(Number(a.valor) || 0);
  });
  var inicio = f;
  orden.forEach(function (h) {
    var causa = h.veredicto === 'NO VERIFICABLE' || h.causa === 'Diferencia no explicada'
        ? 'Sin causa identificada' : h.causa;
    hoja.getRange(f, 1, 1, 6).setValues([[
      h.producto, Number(h.diferencia) || 0, Number(h.valor) || 0,
      causa, h.confianza, h.veredicto]]);
    hoja.getRange(f, 2).setNumberFormat('#,##0.00');
    hoja.getRange(f, 3).setNumberFormat('"RD$" #,##0')
        .setFontColor((Number(h.valor) || 0) < 0 ? COLOR.malo : COLOR.bueno);
    hoja.getRange(f, 6).setFontColor(VEREDICTO_COLOR[h.veredicto] || COLOR.suave)
        .setFontWeight('bold').setFontSize(9);
    // El razonamiento completo va en la nota: esta cuando se busca y no
    // estorba cuando no.
    if (h.razonamiento) {
      hoja.getRange(f, 4).setNote(String(h.razonamiento) +
          (h.contra ? '\n\nEn contra: ' + h.contra : ''));
    }
    f++;
  });
  hoja.getRange(inicio, 1, Math.max(orden.length, 1), 6)
      .setBorder(null, null, true, null, null, true, COLOR.linea,
                 SpreadsheetApp.BorderStyle.SOLID);
  return f;
}


function verBitacora() {
  var filas = leerHoja(HOJA_BITACORA);
  if (!filas.length) {
    SpreadsheetApp.getUi().alert('Todavia no se ha publicado nada.');
    return;
  }
  var ultimas = filas.slice(-5).reverse().map(function (f) {
    return '· ' + comoTexto(f.conteo) + '  recibido ' + f.recibido +
           '  (' + f.hallazgos + ' hallazgos)';
  }).join('\n');
  SpreadsheetApp.getUi().alert('Ultimas publicaciones', ultimas,
                               SpreadsheetApp.getUi().ButtonSet.OK);
}
