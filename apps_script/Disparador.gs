/**
 * Disparador.gs - Importa sola la ultima salida del motor.
 *
 * POR QUE ESTE CAMINO Y NO LA WEB APP
 *
 *   El dominio cierra la Web App por dos lados: no permite acceso "cualquier
 *   persona", y ademas fuerza "ejecutar como el usuario que accede". Aunque
 *   se resolviera lo primero, el script correria con los permisos de quien
 *   llama, y el motor no tiene ninguno.
 *
 *   Con un disparador el sentido se invierte: en vez de que el motor empuje
 *   desde fuera, la hoja va a buscar. Y como el disparador corre con la
 *   cuenta de quien lo instala, tiene todos los permisos que hacen falta sin
 *   pedir credencial nueva a nadie.
 *
 *   Con Google Drive para escritorio, el motor escribe en la carpeta
 *   sincronizada y el ciclo se cierra solo.
 *
 * NO REIMPORTA LO MISMO DOS VECES
 *
 *   Se guarda el id del ultimo archivo procesado. Sin eso, un disparador cada
 *   quince minutos reescribiria la hoja noventa y seis veces al dia y la
 *   bitacora dejaria de servir para lo unico que sirve: saber cuando entro
 *   dato nuevo.
 */

var CLAVE_ULTIMO = 'ULTIMO_HALLAZGOS_ID';
var MINUTOS_POR_DEFECTO = 15;


function instalarDisparador() {
  quitarDisparador();
  ScriptApp.newTrigger('importarAutomatico')
      .timeBased()
      .everyMinutes(MINUTOS_POR_DEFECTO)
      .create();
  var msg = 'Disparador instalado: revisa Drive cada ' + MINUTOS_POR_DEFECTO +
            ' minutos e importa si hay una salida nueva.';
  try {
    SpreadsheetApp.getUi().alert(msg);
  } catch (err) {
    Logger.log(msg);
  }
}


function quitarDisparador() {
  var n = 0;
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'importarAutomatico') {
      ScriptApp.deleteTrigger(t);
      n++;
    }
  });
  return n;
}


/**
 * Lo que corre el disparador. Sin dialogos: en un disparador no hay nadie
 * mirando y getUi() falla.
 */
function importarAutomatico() {
  var h = archivoMasReciente(PATRON_HALLAZGOS);
  if (!h) {
    Logger.log('No hay archivo de hallazgos en Drive.');
    return;
  }
  var props = PropertiesService.getScriptProperties();
  if (props.getProperty(CLAVE_ULTIMO) === h.getId()) {
    Logger.log('Sin novedades: ' + h.getName() + ' ya se importo.');
    return;
  }
  var i = archivoMasReciente(PATRON_INDICADORES);
  if (!i) {
    Logger.log('Hay hallazgos pero no indicadores; se espera al par completo.');
    return;
  }

  var r = importar(h, i);
  if (r.ok) {
    props.setProperty(CLAVE_ULTIMO, h.getId());
    Logger.log('Importado ' + r.conteo + ': ' + r.hallazgos + ' hallazgos.');
  } else {
    Logger.log('No se importo: ' + r.mensaje);
  }
}


/**
 * El trabajo de verdad, sin interfaz. Lo usan el menu y el disparador.
 *
 * Devuelve un resultado en vez de levantar, porque el disparador no tiene a
 * quien avisarle: lo unico que puede hacer con un error es anotarlo y no
 * marcar el archivo como procesado, para reintentar en la proxima vuelta.
 */
function importar(archivoHallazgos, archivoIndicadores) {
  var hallazgos = leerCsv(archivoHallazgos);
  var indicadores = leerCsv(archivoIndicadores);
  if (!hallazgos.length) {
    return {ok: false, mensaje: 'el archivo de hallazgos no tiene filas'};
  }
  var conteo = String(hallazgos[0].conteo);
  var mezclados = hallazgos.filter(function (f) {
    return String(f.conteo) !== conteo;
  });
  if (mezclados.length) {
    return {ok: false, mensaje: 'el archivo trae mas de un conteo (' + conteo +
                                ' y otros); se concatenaron dos salidas'};
  }
  var indiceOtro = indicadores.filter(function (f) {
    return String(f.conteo) !== conteo;
  });
  if (indiceOtro.length) {
    return {ok: false, mensaje: 'los indicadores son de otro conteo que los ' +
                                'hallazgos; los archivos no son del mismo par'};
  }

  var escritos = {};
  escritos.Hallazgos = reemplazar(HOJA_HALLAZGOS, COLUMNAS.Hallazgos,
                                  hallazgos, conteo);
  escritos.Indicadores = reemplazar(HOJA_INDICADORES, COLUMNAS.Indicadores,
                                    indicadores, conteo);
  bitacora(conteo, hallazgos[0].generado || '', escritos);
  construirTablero();
  return {ok: true, conteo: conteo, hallazgos: escritos.Hallazgos,
          indicadores: escritos.Indicadores,
          archivos: archivoHallazgos.getName() + ' y ' + archivoIndicadores.getName()};
}
