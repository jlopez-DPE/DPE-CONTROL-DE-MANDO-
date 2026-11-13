/**
 * Codigo.gs - Recibe los resultados del motor y los deja en la hoja.
 *
 * El motor corre local: Apps Script no alcanza el SQL Server on-premise y
 * ademas corta a los seis minutos. Lo que llega aqui ya viene analizado y
 * verificado. Este script no calcula nada, y esa es su virtud.
 *
 * POR QUE ESTE LADO EXISTE
 *
 *   La alternativa era que el motor escribiera a la hoja con una cuenta de
 *   servicio. Eso obliga a guardar un JSON de credenciales de Google en la
 *   misma maquina que ya guarda las del SIC. Con esta Web App solo viaja una
 *   URL y un token, y ademas aqui se valida el formato antes de escribir: si
 *   el motor manda basura, la hoja no se corrompe.
 *
 * ANTES DE USARLO
 *
 *   1. Propiedades del script: agregar TOKEN con un valor largo y aleatorio.
 *      Ese mismo valor va en el .env del motor. Nunca en el codigo.
 *   2. Implementar como aplicacion web, ejecutando como "yo" y con acceso
 *      "cualquier persona". Sin eso Apps Script devuelve HTML de login en vez
 *      de JSON, y el motor lo reporta como tal.
 *   3. Proteger las hojas Hallazgos e Indicadores: son salida del motor, no
 *      un lugar donde escribir a mano.
 */

var HOJA_HALLAZGOS = 'Hallazgos';
var HOJA_INDICADORES = 'Indicadores';
var HOJA_BITACORA = 'Bitacora';

var COLUMNAS = {
  Hallazgos: ['conteo', 'generado', 'familia', 'articulo', 'producto', 'unidad',
              'diferencia', 'valor', 'causa', 'confianza', 'veredicto',
              'pruebas_falladas', 'razonamiento', 'contra'],
  Indicadores: ['conteo', 'generado', 'indicador', 'valor', 'detalle']
};

// Columnas que Sheets NO puede reinterpretar.
//
// Las de fecha, porque las convierte a Date sola y a partir de ahi
// '2026-08-26' deja de ser igual a si mismo.
//
// Y 'articulo', que es peor: los codigos del ERP son varchar(12) con ceros a
// la izquierda. Sheets ve '002026020002', decide que es un numero, y guarda
// 2026020002 -mostrandolo como '2,026,020,002'-. Los ceros no se recuperan.
// No es cosmetico: cruzar por el codigo mutilado contra el ERP devuelve
// vacio, sin dar error.
var COLUMNAS_TEXTO = ['conteo', 'generado', 'generado_por_el_motor', 'articulo'];


/**
 * La misma fecha, siempre escrita igual.
 *
 * Sheets convierte a Date cualquier cosa que parezca fecha al escribirla, aun
 * llegando como texto. Al releerla, String(celda) da 'Fri Aug 26 2026 00:00:00
 * GMT-0400' y el CSV sigue trayendo '2026-08-26'. El conteo deja de coincidir
 * consigo mismo: reemplazar() no encuentra las filas viejas y las duplica, y
 * el encabezado imprime la fecha larga de JavaScript.
 *
 * Por eso el conteo nunca se compara ni se muestra crudo: pasa por aqui.
 */
function comoTexto(v) {
  if (v instanceof Date) {
    var patron = (v.getHours() || v.getMinutes())
        ? 'yyyy-MM-dd HH:mm' : 'yyyy-MM-dd';
    return Utilities.formatDate(v, Session.getScriptTimeZone(), patron);
  }
  return String(v);
}


function doPost(e) {
  try {
    if (!e || !e.postData || !e.postData.contents) {
      return responder(false, 'Sin cuerpo en la peticion');
    }
    var datos = JSON.parse(e.postData.contents);

    var esperado = PropertiesService.getScriptProperties().getProperty('TOKEN');
    if (!esperado) {
      return responder(false, 'El script no tiene TOKEN configurado');
    }
    if (datos.token !== esperado) {
      return responder(false, 'Token invalido');
    }

    var problemas = validar(datos);
    if (problemas.length) {
      return responder(false, 'Paquete rechazado: ' + problemas.join('; '));
    }

    var conteo = datos.meta.conteo;
    var escritos = {};
    escritos.Hallazgos = reemplazar(HOJA_HALLAZGOS, COLUMNAS.Hallazgos,
                                    datos.hallazgos, conteo);
    escritos.Indicadores = reemplazar(HOJA_INDICADORES, COLUMNAS.Indicadores,
                                      datos.indicadores, conteo);
    bitacora(conteo, datos.meta.generado, escritos);

    // El tablero se rehace aqui y no con un boton: si publicar y actualizar
    // son dos pasos, tarde o temprano se hace el primero y no el segundo, y
    // la gerencia mira cifras del conteo anterior sin saberlo.
    try {
      construirTablero();
    } catch (err) {
      return responder(true, 'Publicado, pero el tablero no se pudo rehacer: ' +
                       err.message, {conteo: conteo, filas: escritos});
    }

    return responder(true, 'Publicado', {conteo: conteo, filas: escritos});
  } catch (err) {
    return responder(false, 'Error: ' + err.message);
  }
}


/**
 * Comprueba el paquete antes de tocar la hoja.
 *
 * Un envio a medias es peor que un envio fallido: deja el tablero mezclando
 * dos conteos y nadie se entera mirando.
 */
function validar(datos) {
  var problemas = [];
  if (!datos.meta || !datos.meta.conteo) {
    problemas.push('falta meta.conteo');
  }
  ['hallazgos', 'indicadores'].forEach(function (k) {
    if (!Array.isArray(datos[k])) { problemas.push(k + ' no es una lista'); }
  });
  if (Array.isArray(datos.hallazgos) && datos.hallazgos.length === 0) {
    problemas.push('no hay hallazgos que publicar');
  }
  return problemas;
}


/**
 * Escribe las filas de un conteo, borrando antes las que ya tuviera.
 *
 * Reemplazar y no agregar: volver a correr el motor sobre el mismo conteo es
 * normal -se corrige el archivo de entrada y se repite- y cada corrida no
 * puede dejar un duplicado en el tablero.
 */
function reemplazar(nombre, columnas, filas, conteo) {
  var hoja = obtenerHoja(nombre, columnas);
  var ultima = hoja.getLastRow();
  if (ultima > 1) {
    var claves = hoja.getRange(2, 1, ultima - 1, 1).getValues();
    for (var i = claves.length - 1; i >= 0; i--) {
      if (comoTexto(claves[i][0]) === comoTexto(conteo)) {
        hoja.deleteRow(i + 2);
      }
    }
  }
  if (!filas.length) { return 0; }
  var matriz = filas.map(function (f) {
    return columnas.map(function (c) { return f[c] === undefined ? '' : f[c]; });
  });
  hoja.getRange(hoja.getLastRow() + 1, 1, matriz.length, columnas.length)
      .setValues(matriz);
  return matriz.length;
}


function obtenerHoja(nombre, columnas) {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hoja = libro.getSheetByName(nombre);
  if (!hoja) {
    hoja = libro.insertSheet(nombre);
  }
  if (hoja.getLastRow() === 0) {
    hoja.getRange(1, 1, 1, columnas.length).setValues([columnas])
        .setFontWeight('bold');
    hoja.setFrozenRows(1);
  }
  // Se marca en cada llamada, no solo al crear la hoja: una hoja creada antes
  // de esta regla sigue convirtiendo el conteo a fecha en cada importacion.
  columnas.forEach(function (c, k) {
    if (COLUMNAS_TEXTO.indexOf(c) >= 0) {
      hoja.getRange(1, k + 1, hoja.getMaxRows()).setNumberFormat('@');
    }
  });
  return hoja;
}


/**
 * Deja constancia de cada publicacion.
 *
 * Sirve para lo unico que el tablero no puede responder por si mismo: cuando
 * fue la ultima vez que estos numeros se actualizaron. Un tablero que muestra
 * cifras de hace cinco dias sin decirlo es peor que no tener tablero.
 */
function bitacora(conteo, generado, escritos) {
  var hoja = obtenerHoja(HOJA_BITACORA,
                         ['recibido', 'conteo', 'generado_por_el_motor',
                          'hallazgos', 'indicadores']);
  hoja.appendRow([new Date(), conteo, generado,
                  escritos.Hallazgos || 0, escritos.Indicadores || 0]);
}


function responder(ok, mensaje, extra) {
  var cuerpo = {ok: ok, mensaje: mensaje};
  if (extra) {
    Object.keys(extra).forEach(function (k) { cuerpo[k] = extra[k]; });
  }
  return ContentService.createTextOutput(JSON.stringify(cuerpo))
      .setMimeType(ContentService.MimeType.JSON);
}


/**
 * Comprobacion rapida desde el navegador: dice si el script esta vivo y
 * cuando recibio la ultima publicacion. No expone ningun dato del inventario.
 */
function doGet() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hoja = libro.getSheetByName(HOJA_BITACORA);
  var ultima = null;
  if (hoja && hoja.getLastRow() > 1) {
    var f = hoja.getRange(hoja.getLastRow(), 1, 1, 3).getValues()[0];
    ultima = {recibido: f[0], conteo: f[1], generado: f[2]};
  }
  return responder(true, 'Tablero activo', {ultima_publicacion: ultima});
}


/**
 * Diagnostico: dice que falta para que el motor pueda publicar.
 *
 * Se ejecuta desde el editor. No muestra el token, solo si esta puesto: un
 * secreto que se imprime en un log deja de ser un secreto.
 */
function verificarConfiguracion() {
  var props = PropertiesService.getScriptProperties();
  var token = props.getProperty('TOKEN');
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var lineas = [];

  lineas.push(token
      ? 'TOKEN configurado (' + token.length + ' caracteres)'
      : 'FALTA el TOKEN en Propiedades del script');
  lineas.push(libro
      ? 'Script enlazado a la hoja: ' + libro.getName()
      : 'El script NO esta enlazado a una hoja de calculo');

  [HOJA_HALLAZGOS, HOJA_INDICADORES, HOJA_BITACORA, HOJA_TABLERO].forEach(function (n) {
    var h = libro ? libro.getSheetByName(n) : null;
    lineas.push('  hoja ' + n + ': ' + (h ? h.getLastRow() + ' filas' : 'aun no existe'));
  });

  var texto = lineas.join('\n');
  Logger.log(texto);
  try {
    SpreadsheetApp.getUi().alert('Configuracion del tablero', texto,
                                 SpreadsheetApp.getUi().ButtonSet.OK);
  } catch (err) {
    // Ejecutado desde el editor y no desde la hoja: el Logger basta
  }
  return texto;
}
