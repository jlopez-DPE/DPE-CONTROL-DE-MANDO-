/**
 * ============================================================================
 * AUTOPRUEBA DEL CLON (01/12/2026) — SOLO DEL CLON. NO VIAJA AL WMS ORIGINAL.
 * ============================================================================
 * El clon se prueba solo: un reloj propio corre aquí dentro, con las hojas de verdad y el SIC de verdad, lo que antes
 * pegaba una persona en la consola. Deja en Drive solo «bien» o «mal» por renglón, cuentas y tiempos: ningún dato.
 *
 * CÓMO SE DISPARA
 *   - Un reloj cada 5 minutos, instalado UNA vez desde el menú del libro (así corre «Encabezado»: el código recién
 *     subido, antes de publicarlo). Lo instala autopruebaMenu().
 *   - Corre cuando ve código nuevo (WMS_SELLO, que escribe la subida en WMS_Sello.js) o cuando encuentra
 *     un pedido en su carpeta de Drive (pedido.json: { id, pruebas: ['S', 'E', 'M', 'F', 'G'] }).
 *   - Si no hay sello nuevo ni pedido, termina enseguida: no gasta la cuota diaria de Google.
 *
 * LAS CONDICIONES DE LA DIRECCIÓN (01/12/2026)
 *   - Se niega a correr fuera del clon: compara la huella del libro (un SHA-256, no su identificador).
 *   - Para probar las puertas crea sesiones SIN clave, y solo de PRB1, PRB2 y PRB3. Nunca de una persona.
 *   - La sesión de prueba dura minutos (AUTOPRUEBA_SESION_S), no 6 horas, por si falla el borrado. Se borra al terminar
 *     cada prueba y, por si una vuelta muere, al empezar la vuelta siguiente del reloj.
 *   - El token nunca sale del servidor: ni a Drive ni al resultado (del resultado se quita todo lo que parezca uno).
 *   - No sale ningún correo: el correo del clon no sale nunca (su puerta, al final de este archivo); si la puerta no está
 *     puesta en esa ejecución, la prueba no corre.
 *   - Lo pesado contra el SIC (las pruebas F y G) corre antes de las 7 a. m. o después de las 7 p. m., y con freno.
 *   - Los conteos «AUTOPRUEBA» no crecen sin fin: quedan como mucho AUTOPRUEBA_TOPE_CONTEOS; el más viejo se borra.
 *   - Todo es privado (termina en «_») menos autopruebaMenu, que solo corre desde el menú del libro.
 *   - Cada corrida deja su fila en WMS_Auditoria.
 */

var AUTOPRUEBA_HUELLA_CLON = 'e8cba141708e0537b8e49f0d91ec97d34df3a16944aa31bf6f138c9a58268b88';   // SHA-256 del libro del clon
var AUTOPRUEBA_NO_ES_EL_CLON = 'La autoprueba solo corre en el clon.';
var AUTOPRUEBA_MARCA = 'AUTOPRUEBA';                 // quién firma en WMS_Auditoria y cómo empieza la referencia de sus conteos
var AUTOPRUEBA_USUARIOS = ['PRB1', 'PRB2', 'PRB3'];  // los únicos usuarios con los que entra
var AUTOPRUEBA_VISTAS = 'dashboard,recepcion,ciclico,conteo,monitor,logistica';   // las pantallas que la instalación les pone
var AUTOPRUEBA_SESION_S = 120;                       // lo que dura una sesión de prueba
var AUTOPRUEBA_TOPE_CONTEOS = 3;                     // cuántos conteos «AUTOPRUEBA» quedan en las hojas, como mucho
var AUTOPRUEBA_RELOJ = 'autopruebaReloj_';
var AUTOPRUEBA_CADA_MIN = 5;
var AUTOPRUEBA_SEGUIR_MS = 20000;                    // tras una prueba, solo empieza otra en la misma vuelta si van menos de 20 s:
                                                     // con 90 s, la F empezó detrás de una E de 73 s y no le dio tiempo (01/12, 4:20 p. m.)
var AUTOPRUEBA_INTENTOS = 2;                         // una prueba que no termina (el tope de 6 minutos de Google) se intenta dos veces
var AUTOPRUEBA_SUBCARPETA = 'autoprueba';            // dentro de la carpeta de la copia de cada noche
var AUTOPRUEBA_PEDIDO = 'pedido.json';
var AUTOPRUEBA_RESULTADOS = 30;                      // resultados que se conservan en Drive
var AUTOPRUEBA_PROP_CARPETA = 'AUTOPRUEBA_CARPETA_ID';
var AUTOPRUEBA_PROP_ESTADO = 'AUTOPRUEBA_ESTADO';
var AUTOPRUEBA_PROP_PEDIDO = 'AUTOPRUEBA_PEDIDO_ATENDIDO';   // el id del último pedido atendido (el archivo no siempre se puede tirar)
var AUTOPRUEBA_CACHE_MERMA = 'autoprueba_merma';     // lo que la prueba F le deja a la G: productos vendidos con merma esta semana

// Dirección, 01/12/2026: «F, G y toda prueba que pida reportes pesados al SIC corren fuera de horas de trabajo (antes de
// las 7 a. m. o después de las 7 p. m.), salvo que yo pida otra cosa. Es el mismo servicio del WMS original.» Y el freno:
// «si la primera llamada va lenta, no piden nada más».
var AUTOPRUEBA_PESADAS = ['F', 'G'];                 // las que le piden reportes pesados al SIC
var AUTOPRUEBA_TRABAJO_DESDE = 7;                    // las horas de trabajo: de las 7:00 a las 18:59, todos los días
var AUTOPRUEBA_TRABAJO_HASTA = 19;
var AUTOPRUEBA_LENTO_MS = 120000;                    // el freno: un reporte que pasa de 2 minutos (lo normal son 40 segundos)
var AUTOPRUEBA_LENTO_EXPEDIENTE_MS = 180000;         // y un Expediente que pasa de 3 (son unas 16 consultas)
var AUTOPRUEBA_CACHE_FRENO = 'autoprueba_sic_lento'; // el freno puesto: por 15 minutos nadie le pide nada pesado al SIC
var AUTOPRUEBA_FRENO_S = 900;

// Dirección, 01/12/2026: la entrada del menú del libro que desactiva a PRB3 un minuto, para ver el reingreso sin consola.
var AUTOPRUEBA_REINGRESO = 'PRB3';
var AUTOPRUEBA_REINGRESO_MS = 60000;
var AUTOPRUEBA_PROP_REINGRESO = 'AUTOPRUEBA_PRB3_INACTIVO';

var AUTOPRUEBA_TOPE_MS = 300000;                     // una vuelta del reloj no empieza nada lento pasados 5 minutos (Google corta a los 6)

var _AUTOPRUEBA_TOKENS_ = [];                        // los tokens que creó ESTA ejecución (para borrarlos y para que no salgan)
var _AUTOPRUEBA_HASTA_ = 0;                          // hasta cuándo puede seguir esta vuelta (0 = sin tope: no la corre el reloj)

/** ¿Le quedan a esta vuelta al menos `ms` milisegundos antes de su tope? */
function _autopruebaQuedaTiempo_(ms) { return !_AUTOPRUEBA_HASTA_ || Date.now() + (ms || 0) < _AUTOPRUEBA_HASTA_; }

/** Las pruebas que hay. Cada una recibe el anotador y no devuelve nada. */
function _autopruebaPruebas_() { return { S: _autopruebaS_, E: _autopruebaE_, M: _autopruebaM_, F: _autopruebaF_, G: _autopruebaG_ }; }

/**
 * El sello de la subida (WMS_Sello.js, que escribe quien sube). Vacío si esa subida no trajo sello. Es el mismo sello
 * que «Mantenimiento» enseña como la versión que corre el reloj del Centro de mando: ese archivo sí viaja al original.
 */
function _autopruebaSello_() { return (typeof WMS_SELLO === 'string') ? WMS_SELLO : ''; }

function _autopruebaJson_(texto) { try { return texto ? JSON.parse(texto) : null; } catch (e) { return null; } }

function _autopruebaAhora_() { return Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyyMMdd_HHmmss'); }

/** ¿Este libro es el del clon? Por su huella: aquí no está escrito el identificador de ningún libro. */
function _autopruebaEsElClon_() {
  try {
    var d = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, _accesoBytes_(String(getWmsSheet_().getId())));
    return d.map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('') === AUTOPRUEBA_HUELLA_CLON;
  } catch (e) { return false; }
}

/** Un mensaje de fuera (un error, lo que contestó una función), sin direcciones ni identificadores y corto. */
function _autopruebaLimpio_(x) {
  return String(x == null ? '' : (x.message || x))
    .replace(/https?:\/\/\S+/gi, '<dirección>')
    .replace(/\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b/g, '<dirección>')
    .replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi, '<id>')
    .replace(/\s+/g, ' ').trim().slice(0, 90);
}

// ── El menú del libro: instalar o quitar el reloj ────────────────────────────────────────────────────────────────────

function _autopruebaRelojes_() {
  return ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === AUTOPRUEBA_RELOJ; });
}

/** Pública porque el menú la busca por su nombre. Solo corre desde el menú del libro, y solo en el clon. */
function autopruebaMenu() {
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  var ui = SpreadsheetApp.getUi();
  if (!_autopruebaEsElClon_()) { ui.alert(AUTOPRUEBA_NO_ES_EL_CLON); return; }
  var r = ui.alert('Autoprueba del clon',
    'SÍ: instalar (o reinstalar) el reloj de la autoprueba y preparar los usuarios de prueba.\n' +
    'NO: quitar el reloj.\nCancelar: no hacer nada.', ui.ButtonSet.YES_NO_CANCEL);
  var texto;
  try {
    if (r === ui.Button.YES) texto = _autopruebaInstalar_();
    else if (r === ui.Button.NO) texto = _autopruebaQuitar_();
    else return;
  } catch (e) { texto = 'No se pudo: ' + e.message; }
  ui.alert('Autoprueba del clon', texto, ui.ButtonSet.OK);
}

/** Deja listo lo que la autoprueba necesita: las pantallas de PRB1 a PRB3, su carpeta en Drive y el reloj. Se puede repetir. */
function _autopruebaInstalar_() {
  if (!_autopruebaEsElClon_()) throw new Error(AUTOPRUEBA_NO_ES_EL_CLON);
  var lineas = [];
  var u = _autopruebaPrepararUsuarios_();
  lineas.push(u.faltan.length ? 'FALTAN usuarios de prueba en WMS_Usuarios: ' + u.faltan.join(', ') + '.'
                              : 'Usuarios de prueba: ' + AUTOPRUEBA_USUARIOS.join(', ') + (u.cambiados.length ? ' (pantallas puestas a ' + u.cambiados.join(', ') + ').' : ' (ya tenían sus pantallas).'));
  _autopruebaCarpeta_(true);
  lineas.push('Carpeta de resultados en Drive: lista.');
  _autopruebaRelojes_().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger(AUTOPRUEBA_RELOJ).timeBased().everyMinutes(AUTOPRUEBA_CADA_MIN).create();
  lineas.push('Reloj instalado: cada ' + AUTOPRUEBA_CADA_MIN + ' minutos.');
  _conCandado_(function () {
    _auditar_(AUTOPRUEBA_MARCA, 'autoprueba_instalar', { campo: 'Reloj', antes: '', despues: 'cada ' + AUTOPRUEBA_CADA_MIN + ' minutos', motivo: 'Desde el menú del libro' });
    return { success: true };
  });
  return lineas.join('\n');
}

function _autopruebaQuitar_() {
  var l = _autopruebaRelojes_();
  l.forEach(function (t) { ScriptApp.deleteTrigger(t); });
  _conCandado_(function () {
    _auditar_(AUTOPRUEBA_MARCA, 'autoprueba_quitar', { campo: 'Reloj', antes: l.length ? 'instalado' : '', despues: '', motivo: 'Desde el menú del libro' });
    return { success: true };
  });
  return l.length ? 'Reloj de la autoprueba retirado.' : 'No había reloj de la autoprueba.';
}

/**
 * A PRB1, PRB2 y PRB3 les pone las pantallas que las pruebas necesitan (decisión de la dirección del 01/12/2026). Solo
 * toca la celda de PermisosVista de esas tres filas; de la hoja lee la columna de los números y esa celda: nunca la clave.
 */
function _autopruebaPrepararUsuarios_() {
  var sh = getWmsSheet_().getSheetByName(SHEET_USUARIOS), faltan = [], cambiados = [];
  if (!sh || sh.getLastRow() < 2) return { faltan: AUTOPRUEBA_USUARIOS.slice(), cambiados: cambiados };
  var cab = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(function (h) { return String(h).toUpperCase().trim(); });
  var colVistas = cab.indexOf('PERMISOSVISTA') + 1;
  if (colVistas < 1) throw new Error('WMS_Usuarios no tiene la columna PermisosVista.');
  var ids = sh.getRange(2, 1, sh.getLastRow() - 1, 1).getValues();
  AUTOPRUEBA_USUARIOS.forEach(function (id) {
    var fila = 0;
    for (var i = 0; i < ids.length; i++) { if (String(ids[i][0]).toUpperCase().trim() === id) { fila = i + 2; break; } }
    if (!fila) { faltan.push(id); return; }
    _conCandado_(function () {
      var celda = sh.getRange(fila, colVistas), antes = String(celda.getValue() == null ? '' : celda.getValue()).trim();
      if (String(sh.getRange(fila, 1).getValue()).toUpperCase().trim() !== id || antes === AUTOPRUEBA_VISTAS) return { success: true };
      celda.setValue(AUTOPRUEBA_VISTAS);
      _auditar_(AUTOPRUEBA_MARCA, 'autoprueba_instalar', { detalleId: id, campo: 'PermisosVista', antes: antes, despues: AUTOPRUEBA_VISTAS, motivo: 'Pantallas del usuario de prueba' });
      cambiados.push(id);
      return { success: true };
    });
  });
  if (cambiados.length) _sesionInvalidar_();
  return { faltan: faltan, cambiados: cambiados };
}

/** La carpeta de la autoprueba en Drive (dentro de la de la copia de cada noche). Con `crear`, la hace si falta. */
function _autopruebaCarpeta_(crear) {
  var props = PropertiesService.getScriptProperties(), id = props.getProperty(AUTOPRUEBA_PROP_CARPETA);
  if (id) { try { return DriveApp.getFolderById(id); } catch (e) { /* la borraron: se busca otra vez */ } }
  if (!crear) return null;
  var raizId = props.getProperty(EXPORT_PROP_CARPETA);
  if (!raizId) throw new Error('Falta la carpeta de Drive de la copia de cada noche (' + EXPORT_PROP_CARPETA + ').');
  var raiz = DriveApp.getFolderById(raizId), it = raiz.getFoldersByName(AUTOPRUEBA_SUBCARPETA);
  var c = it.hasNext() ? it.next() : raiz.createFolder(AUTOPRUEBA_SUBCARPETA);
  props.setProperty(AUTOPRUEBA_PROP_CARPETA, c.getId());
  return c;
}

// ── El reloj ─────────────────────────────────────────────────────────────────────────────────────────────────────────

/**
 * Lo que corre cada 5 minutos. Privada: su reloj se crea por código (_autopruebaInstalar_) y el navegador no la ve.
 * Sin sello nuevo ni pedido termina enseguida: lee una propiedad y mira si hay un archivo de pedido.
 */
/** ¿Es hora de trabajo? Entonces lo pesado contra el SIC espera. */
function _autopruebaHoraDeTrabajo_() {
  var h = Number(Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'HH'));
  return h >= AUTOPRUEBA_TRABAJO_DESDE && h < AUTOPRUEBA_TRABAJO_HASTA;
}

/**
 * Lo que la autoprueba tiene por hacer: una cola de corridas. Cada corrida es de una subida (un sello) o de un pedido, y
 * lleva sus pruebas pendientes. `visto` es el último sello que entró a la cola; `ultimo`, el último que quedó probado entero.
 */
function _autopruebaEstado_(props) {
  var e = _autopruebaJson_(props.getProperty(AUTOPRUEBA_PROP_ESTADO)) || {};
  if (!Array.isArray(e.cola)) {
    // El estado de antes del 01/12/2026 por la noche: una sola corrida, sin cola.
    var una = (Array.isArray(e.pendientes) && e.pendientes.length)
      ? [{ sello: String(e.sello || ''), pedido: String(e.pedido || ''), corrida: String(e.corrida || _autopruebaAhora_()), pendientes: e.pendientes.map(String), intentos: e.intentos || {}, ahora: false }] : [];
    e = { ultimo: String(e.ultimo || ''), visto: String(e.sello || e.ultimo || ''), cola: una };
  }
  e.cola = e.cola.filter(function (c) { return c && Array.isArray(c.pendientes) && c.pendientes.length; });
  return e;
}

function autopruebaReloj_(e) {
  var t0 = Date.now();
  if (!_esDisparoReal_(e, AUTOPRUEBA_RELOJ)) return 'Solo la corre su reloj.';
  if (!_autopruebaEsElClon_()) return AUTOPRUEBA_NO_ES_EL_CLON;
  var cache = CacheService.getScriptCache(), props = PropertiesService.getScriptProperties();
  _autopruebaBarrer_();                                         // sesiones de prueba de una vuelta que murió
  _autopruebaReingresoVigilar_(props);                          // si el menú del reingreso dejó a PRB3 desactivado, lo reactiva
  if (cache.get('autoprueba_corriendo')) return 'Otra vuelta sigue corriendo.';
  var estado = _autopruebaEstado_(props), sello = _autopruebaSello_(), nombres = Object.keys(_autopruebaPruebas_()), cambio = false;
  // Código nuevo: todas las pruebas. Lo que esperaba de una subida anterior ya no vale: se prueba este código.
  if (sello && sello !== estado.visto && sello !== estado.ultimo) {
    estado.cola = estado.cola.filter(function (c) { return !!c.pedido; });
    estado.cola.push({ sello: sello, pedido: '', corrida: _autopruebaAhora_(), pendientes: nombres.slice(), intentos: {}, ahora: false });
    estado.visto = sello;
    cambio = true;
  }
  // En horas de trabajo lo pesado espera, salvo en un pedido que diga «ahora» (eso lo decide la dirección).
  var deDia = _autopruebaHoraDeTrabajo_();
  var siguiente = function () {
    for (var i = 0; i < estado.cola.length; i++) {
      var c = estado.cola[i];
      for (var j = 0; j < c.pendientes.length; j++) {
        if (!(deDia && !c.ahora && AUTOPRUEBA_PESADAS.indexOf(c.pendientes[j]) >= 0)) return { c: c, nombre: c.pendientes[j] };
      }
    }
    return null;
  };
  if (!siguiente()) {
    var pedido = _autopruebaPedido_(nombres);                   // un pedido: se mira cuando no hay nada que correr ya
    if (pedido) {
      estado.cola.push({ sello: sello, pedido: pedido.id, corrida: _autopruebaAhora_(), pendientes: pedido.pruebas, intentos: {}, ahora: pedido.ahora === true });
      cambio = true;
    }
  }
  var sig = siguiente();
  if (!sig) {
    if (cambio) props.setProperty(AUTOPRUEBA_PROP_ESTADO, JSON.stringify(estado));
    try { cache.put('autoprueba_vacio_ms', String(Date.now() - t0), 21600); } catch (err) {}
    return estado.cola.length ? 'Lo pesado espera a que pasen las horas de trabajo.' : 'Nada que probar.';
  }
  cache.put('autoprueba_corriendo', '1', 360);
  _AUTOPRUEBA_HASTA_ = t0 + AUTOPRUEBA_TOPE_MS;
  try {
    while (sig) {
      var c = sig.c, nombre = sig.nombre;
      c.intentos = c.intentos || {};
      c.intentos[nombre] = (c.intentos[nombre] || 0) + 1;
      props.setProperty(AUTOPRUEBA_PROP_ESTADO, JSON.stringify(estado));       // si esta vuelta muere, la que sigue lo sabe
      var res = c.intentos[nombre] > AUTOPRUEBA_INTENTOS
        ? { prueba: nombre, bien: 0, mal: 1, sin_dato: 0, ms: 0,
            renglones: ['MAL  la prueba no terminó en ' + AUTOPRUEBA_INTENTOS + ' intentos (el tope de tiempo de Google): no se intenta más'] }
        : _autopruebaCorrer_(nombre);
      _autopruebaEscribir_(c, res);
      c.pendientes.splice(c.pendientes.indexOf(nombre), 1);
      if (!c.pendientes.length) {
        if (!c.pedido) estado.ultimo = c.sello;                                // este código ya quedó probado entero
        estado.cola.splice(estado.cola.indexOf(c), 1);
      }
      props.setProperty(AUTOPRUEBA_PROP_ESTADO, JSON.stringify(estado));
      if (Date.now() - t0 > AUTOPRUEBA_SEGUIR_MS) break;                      // lo que falta, en la vuelta siguiente
      sig = siguiente();
    }
  } finally {
    _autopruebaBarrer_();
    try { cache.remove('autoprueba_corriendo'); } catch (err2) {}
  }
  return 'Probado.';
}

/**
 * El pedido que dejaron en Drive ({ id, pruebas }), o null. Un pedido se atiende una vez: se intenta tirar el archivo y se
 * recuerda su id. 02/12/2026: Drive solo deja tirar a la papelera a quien es dueño del archivo, y el pedido lo escribe la
 * PC con su cuenta. El clon no podía tirarlo, la vuelta se caía ahí y ningún pedido llegó a correr. Ahora, si no se puede
 * tirar, el archivo se queda, y lo que evita atenderlo dos veces es su id (la PC le pone uno nuevo a cada pedido).
 */
function _autopruebaPedido_(nombres) {
  var carpeta = _autopruebaCarpeta_(false);
  if (!carpeta) return null;
  var props = PropertiesService.getScriptProperties(), atendido = String(props.getProperty(AUTOPRUEBA_PROP_PEDIDO) || '');
  var it = carpeta.getFilesByName(AUTOPRUEBA_PEDIDO);
  while (it.hasNext()) {
    var archivo = it.next(), p = _autopruebaJson_(archivo.getBlob().getDataAsString());
    try { archivo.setTrashed(true); } catch (e) { /* no es del clon: se queda, y su id ya no se atiende otra vez */ }
    if (!p || typeof p !== 'object') continue;
    var id = String(p.id == null ? '' : p.id).replace(/[^A-Za-z0-9_.-]/g, '').slice(0, 40) || 'pedido';
    if (id === atendido) continue;
    props.setProperty(AUTOPRUEBA_PROP_PEDIDO, id);
    atendido = id;
    var pruebas = (Array.isArray(p.pruebas) ? p.pruebas : []).map(String).filter(function (n, i, l) { return nombres.indexOf(n) >= 0 && l.indexOf(n) === i; });
    if (!pruebas.length) continue;
    // ahora: true es la orden expresa de la dirección de correr lo pesado en horas de trabajo. Sin ella, lo pesado espera.
    return { id: id, pruebas: pruebas, ahora: p.ahora === true };
  }
  return null;
}

/** Quien anota: OK o MAL por renglón, un dato suelto, o «sin dato» cuando la prueba no pudo decir nada. */
function _autopruebaAnotador_() {
  var R = { lineas: [], bien: 0, mal: 0, sinDato: 0 };
  R.ok = function (bien, texto) { if (bien) R.bien++; else R.mal++; R.lineas.push((bien ? 'OK   ' : 'MAL  ') + texto); return !!bien; };
  R.dato = function (texto) { R.lineas.push('     ' + texto); };
  R.nada = function (texto) { R.sinDato++; R.lineas.push('s/d  ' + texto); };
  return R;
}

/** Corre una prueba, con el correo del clon sin salir y sus sesiones borradas al terminar, y deja su fila en WMS_Auditoria. */
function _autopruebaCorrer_(nombre) {
  var t0 = Date.now(), R = _autopruebaAnotador_(), correo = _autopruebaApagarCorreo_();
  if (!correo.apagado) {
    R.ok(false, 'no se pudo apagar el correo de esta ejecución: la prueba no corrió y no se creó nada');
  } else {
    var filaAntes = _autopruebaAuditoriaFilas_();
    try { _autopruebaPruebas_()[nombre](R); }
    catch (e) { R.ok(false, 'la prueba se detuvo: ' + _autopruebaLimpio_(e)); }
    finally { _autopruebaBarrer_(); }
    var n = correo.cuenta();
    R.dato('correos que habrían salido y no salieron: ' + n);
    if (n > 0 && correo.porLaPuerta) {
      // Dirección, 01/12/2026: «Se anotan (para quién y asunto) donde la autoprueba los pueda comprobar.»
      var anotados = _autopruebaCorreosAnotados_(filaAntes + 1);
      R.ok(anotados.length >= n && anotados.every(function (a) { return a.asunto !== '' && a.para !== ''; }),
           'los ' + n + ' correos de esta prueba no salieron y quedaron anotados en WMS_Auditoria, con para quién y asunto (hay ' + anotados.length + ')');
    }
  }
  try {
    _conCandado_(function () {
      _auditar_(AUTOPRUEBA_MARCA, 'autoprueba', { campo: nombre, antes: '', despues: 'bien ' + R.bien + ' · mal ' + R.mal + ' · sin dato ' + R.sinDato, motivo: _autopruebaSello_() });
      return { success: true };
    });
  } catch (e2) { R.dato('no se pudo anotar la corrida en WMS_Auditoria'); }
  return { prueba: nombre, bien: R.bien, mal: R.mal, sin_dato: R.sinDato, ms: Date.now() - t0, renglones: R.lineas };
}

/** Cuántas filas tiene WMS_Auditoria ahora (0 si todavía no existe). */
function _autopruebaAuditoriaFilas_() {
  try { var sh = getWmsSheet_().getSheetByName(AUDITORIA_HOJA); return sh ? sh.getLastRow() : 0; } catch (e) { return 0; }
}

/** Los correos anotados en WMS_Auditoria desde esa fila: [{ para, asunto }]. */
function _autopruebaCorreosAnotados_(desdeFila) {
  var sh = getWmsSheet_().getSheetByName(AUDITORIA_HOJA), ultima = sh ? sh.getLastRow() : 0;
  if (!sh || ultima < desdeFila || desdeFila < 2) desdeFila = Math.max(2, desdeFila);
  if (!sh || ultima < desdeFila) return [];
  return sh.getRange(desdeFila, 1, ultima - desdeFila + 1, AUDITORIA_COLUMNAS.length).getValues()
    .filter(function (f) { return String(f[2]) === CORREO_CLON_ACCION; })
    .map(function (f) { return { para: String(f[8] == null ? '' : f[8]).trim(), asunto: String(f[7] == null ? '' : f[7]).trim() }; });
}

/**
 * El correo del clon ya no sale nunca: lo para su puerta (más abajo, «El correo del clon no sale»). Aquí se comprueba que
 * esa puerta está puesta en ESTA ejecución. Si no lo está, se intenta apagar el correo a la manera de antes; y si tampoco
 * se puede, la prueba no corre. Devuelve { apagado, porLaPuerta, cuenta() }.
 */
function _autopruebaApagarCorreo_() {
  var c = { apagado: false, porLaPuerta: false, n: 0 }, desde = _CORREO_CLON_.anotados.length;
  try { c.porLaPuerta = _CORREO_CLON_.puesto === true && MailApp.sendEmail === _CORREO_CLON_.puerta && _autopruebaEsElClon_(); } catch (e0) { c.porLaPuerta = false; }
  c.apagado = c.porLaPuerta;
  c.cuenta = function () { return c.porLaPuerta ? _CORREO_CLON_.anotados.length - desde : c.n; };
  if (c.apagado) return c;
  var mudo = function () { c.n++; };
  try { MailApp.sendEmail = mudo; c.apagado = (MailApp.sendEmail === mudo); } catch (e) { c.apagado = false; }
  if (!c.apagado) {
    try {
      globalThis.MailApp = { sendEmail: mudo, getRemainingDailyQuota: function () { return 0; } };
      c.apagado = (MailApp.sendEmail === mudo);
    } catch (e2) { c.apagado = false; }
  }
  return c;
}

/** Deja el resultado de una prueba en Drive. De lo escrito se quita todo lo que parezca un token o un identificador. */
function _autopruebaEscribir_(estado, res) {
  var vacio = null;
  try { vacio = Number(CacheService.getScriptCache().get('autoprueba_vacio_ms')) || null; } catch (e) {}
  var cuerpo = { version: 1, sello: estado.sello || '', pedido: estado.pedido || '', corrida: estado.corrida, escrito: _autopruebaAhora_(),
                 intento: (estado.intentos || {})[res.prueba] || 1, reloj_en_vacio_ms: vacio,
                 prueba: res.prueba, bien: res.bien, mal: res.mal, sin_dato: res.sin_dato, ms: res.ms, renglones: res.renglones };
  var texto = JSON.stringify(cuerpo, null, 1);
  _AUTOPRUEBA_TOKENS_.forEach(function (t) { texto = texto.split(t).join('<token>'); });
  texto = texto.replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi, '<id>');
  var carpeta = _autopruebaCarpeta_(true);
  carpeta.createFile('resultado_' + estado.corrida + '_' + res.prueba + '.json', texto, 'application/json');
  var viejos = [], it = carpeta.getFiles();
  while (it.hasNext()) { var f = it.next(); if (f.getName().indexOf('resultado_') === 0) viejos.push(f); }
  viejos.sort(function (a, b) { return b.getName().localeCompare(a.getName()); });
  for (var i = AUTOPRUEBA_RESULTADOS; i < viejos.length; i++) viejos[i].setTrashed(true);
}

// ── Las sesiones de prueba ───────────────────────────────────────────────────────────────────────────────────────────

/**
 * Entra como un usuario de prueba, SIN clave. Solo PRB1, PRB2 y PRB3, y solo en el clon. La sesión vive
 * AUTOPRUEBA_SESION_S segundos; el token no sale de aquí. Devuelve { id, token, u } para _autopruebaLlamar_.
 */
function _autopruebaEntrar_(usuarioId) {
  usuarioId = String(usuarioId == null ? '' : usuarioId).toUpperCase().trim();
  if (AUTOPRUEBA_USUARIOS.indexOf(usuarioId) < 0) throw new Error('La autoprueba solo entra como un usuario de prueba.');
  if (!_autopruebaEsElClon_()) throw new Error(AUTOPRUEBA_NO_ES_EL_CLON);
  var L = _sesionLibro_(), fila = L ? _accesoFilaDeId_(L, usuarioId) : -1;
  if (fila < 1 || !_accesoActivo_(L.data[fila][5])) throw new Error('Falta el usuario de prueba ' + usuarioId + ' (o está inactivo) en WMS_Usuarios del clon.');
  var token = Utilities.getUuid(), S = { id: usuarioId, token: token, u: _accesoUsuario_(L, fila, token) };
  _AUTOPRUEBA_TOKENS_.push(token);
  var cache = CacheService.getScriptCache(), vivas = _autopruebaJson_(cache.get('autoprueba_vivas')) || [];
  vivas.push(token);
  cache.put('autoprueba_vivas', JSON.stringify(vivas), 600);     // para que la vuelta siguiente del reloj las borre si esta muere
  _autopruebaRefrescar_(S);
  return S;
}

/**
 * Guarda (otra vez) la sesión de prueba por AUTOPRUEBA_SESION_S segundos y recién leída: así la puerta no vuelve a la hoja
 * de usuarios ni la renueva por 6 horas, que es lo que hace con la sesión de una persona.
 */
function _autopruebaRefrescar_(S) {
  var cache = CacheService.getScriptCache();
  cache.put('wms_tok_' + S.token, _sesionGuardada_(S.u, _accesoAhora_(), String(cache.get(SESION_LLAVE_CAMBIO) || '')), AUTOPRUEBA_SESION_S);
}

/** Llama a una función pública con la sesión de prueba: el token va de primero (o de último, como en getReporteSeguro). */
function _autopruebaLlamar_(S, nombre, args, tokenAlFinal) {
  var f = globalThis[nombre];
  if (typeof f !== 'function') throw new Error('No existe la función ' + nombre + '.');
  _autopruebaRefrescar_(S);
  return f.apply(null, tokenAlFinal ? (args || []).concat([S.token]) : [S.token].concat(args || []));
}

/** La misma llamada con un token cualquiera y sin tocar la sesión: para probar que una sesión cerrada ya no pasa. */
function _autopruebaLlamarCon_(token, nombre, args) {
  return globalThis[nombre].apply(null, [token].concat(args || []));
}

function _autopruebaSalir_(S) {
  try { CacheService.getScriptCache().remove('wms_tok_' + S.token); } catch (e) {}
}

/** Borra todas las sesiones de prueba: las de esta ejecución y las que dejó anotadas una vuelta anterior. */
function _autopruebaBarrer_() {
  var cache = CacheService.getScriptCache(), vivas = [];
  try { vivas = _autopruebaJson_(cache.get('autoprueba_vivas')) || []; } catch (e) { vivas = []; }
  vivas.concat(_AUTOPRUEBA_TOKENS_).forEach(function (t) { try { cache.remove('wms_tok_' + t); } catch (e) {} });
  try { cache.remove('autoprueba_vivas'); } catch (e2) {}
}

/** El mensaje con que falla `hacer`, o null si no falló. */
function _autopruebaError_(hacer) {
  try { hacer(); return null; } catch (e) { return String(e && e.message || e); }
}

// ── Lo que las pruebas leen de las hojas ─────────────────────────────────────────────────────────────────────────────

/** Los renglones de un conteo: [{ fila, detalleId, v }], con v = sus primeras 13 columnas. */
function _autopruebaRenglones_(shD, conteoId) {
  var n = shD.getLastRow(), clave = cleanID_(conteoId), lista = [];
  if (n < 2) return lista;
  var ab = shD.getRange(2, 1, n - 1, 2).getValues();
  for (var i = 0; i < ab.length; i++) if (cleanID_(ab[i][1]) === clave) lista.push({ fila: i + 2, detalleId: String(ab[i][0]).trim() });
  lista.forEach(function (r) { r.v = shD.getRange(r.fila, 1, 1, CONTEO_COLS_RENGLON).getValues()[0]; });
  return lista;
}

/** Productos para armar el conteo de prueba: los de los últimos conteos del clon, distintos entre sí. */
function _autopruebaProductos_(shD, cuantos) {
  var n = shD.getLastRow(), lista = [], vistos = {};
  if (n < 2) return lista;
  var desde = Math.max(2, n - 399), filas = shD.getRange(desde, 3, n - desde + 1, 3).getValues();
  for (var i = filas.length - 1; i >= 0 && lista.length < cuantos; i--) {
    var id = String(filas[i][0]).replace(/'/g, '').trim();
    if (id.length < 8 || vistos[id]) continue;
    if (lista.some(function (p) { return p.articuloId.indexOf(id) >= 0 || id.indexOf(p.articuloId) >= 0; })) continue;
    vistos[id] = true;
    lista.push({ articuloId: id, descripcion: String(filas[i][1]), umb: String(filas[i][2] || 'UNIDAD') });
  }
  return lista;
}

/** Las filas de WMS_Auditoria de un conteo (mira las últimas 300): [{ usuario, accion, campo, antes, despues }]. */
function _autopruebaAuditoria_(conteoId) {
  var sh = getWmsSheet_().getSheetByName(AUDITORIA_HOJA), lista = [];
  if (!sh || sh.getLastRow() < 2) return lista;
  var n = sh.getLastRow(), desde = Math.max(2, n - 299), clave = cleanID_(conteoId);
  sh.getRange(desde, 1, n - desde + 1, AUDITORIA_COLUMNAS.length).getValues().forEach(function (f) {
    if (cleanID_(f[3]) === clave) lista.push({ usuario: String(f[1]).trim(), accion: String(f[2]).trim(), campo: String(f[5]).trim(), antes: f[6], despues: f[7] });
  });
  return lista;
}

/**
 * Los conteos «AUTOPRUEBA» no crecen sin fin: deja los `dejar` más nuevos y borra los demás, con sus renglones. Solo toca
 * conteos cíclicos cuya referencia empieza por «AUTOPRUEBA » y que creó un usuario de prueba. Como mucho cinco por vez.
 */
function _autopruebaLimpiarConteos_(dejar) {
  var ss = getWmsSheet_(), shH = ss.getSheetByName(SHEET_HEADER), shD = ss.getSheetByName(SHEET_DETALLE);
  var n = shH.getLastRow(), mios = [], borrados = 0;
  var esMio = function (v) {
    return /^CIC-/.test(String(v[0]).trim()) && String(v[2]).trim() === 'Ciclico' && String(v[3]).indexOf(AUTOPRUEBA_MARCA + ' ') === 0 &&
           AUTOPRUEBA_USUARIOS.indexOf(String(v[6]).toUpperCase().trim()) >= 0;
  };
  if (n > 1) shH.getRange(2, 1, n - 1, 7).getValues().forEach(function (v, i) { if (esMio(v)) mios.push({ id: String(v[0]).trim(), fila: i + 2 }); });
  var sobran = mios.slice(0, Math.max(0, mios.length - dejar)).slice(0, 5);
  if (!sobran.length) return { habia: mios.length, borrados: 0 };
  _conCandado_(function () {
    sobran.slice().reverse().forEach(function (c) {            // de abajo hacia arriba: las filas de arriba no se mueven
      var ahora = _conteoFila_(shH, c.fila);
      if (ahora.clave !== cleanID_(c.id) || !esMio(ahora.valores)) return;      // la hoja cambió: este no se toca
      var nd = shD.getLastRow(), b = nd > 1 ? shD.getRange(2, 2, nd - 1, 1).getValues() : [];
      for (var k = b.length - 1; k >= 0; k--) if (cleanID_(b[k][0]) === ahora.clave) shD.deleteRow(k + 2);
      shH.deleteRow(c.fila);
      PropertiesService.getScriptProperties().deleteProperty(_conteoFotoLlave_(ahora.clave));
      _auditar_(AUTOPRUEBA_MARCA, 'autoprueba_limpiar', { conteoId: c.id, campo: 'Conteo', antes: ahora.estado, despues: '(borrado)',
                                                          motivo: 'Tope de ' + AUTOPRUEBA_TOPE_CONTEOS + ' conteos de prueba' });
      borrados++;
    });
    return { success: true };
  });
  return { habia: mios.length, borrados: borrados };
}

// ── Prueba E: guardar rápido, el candado y WMS_Auditoria ─────────────────────────────────────────────────────────────

/**
 * Lo que antes se pegaba en la consola para el bloque E, y un poco más: crea un cíclico con PRB1, le agrega un producto,
 * lo imprime (la foto de existencias sale del SIC), guarda un renglón varias veces y lo mide, prueba lo que se rechaza,
 * mira las filas de WMS_Auditoria, lo finaliza con una diferencia y lo cierra con ajuste. El conteo se queda en el clon.
 */
function _autopruebaE_(R) {
  var ss = getWmsSheet_(), shH = ss.getSheetByName(SHEET_HEADER), shD = ss.getSheetByName(SHEET_DETALLE);
  var limpieza = _autopruebaLimpiarConteos_(AUTOPRUEBA_TOPE_CONTEOS - 1);
  R.dato('conteos AUTOPRUEBA que había: ' + limpieza.habia + ' · borrados: ' + limpieza.borrados + ' · tope: ' + AUTOPRUEBA_TOPE_CONTEOS);
  var prods = _autopruebaProductos_(shD, 4);
  if (!R.ok(prods.length === 4, 'hay cuatro productos en los conteos del clon para armar el de prueba')) return;

  var S = _autopruebaEntrar_('PRB1'), almacen = String((S.u.almacenes || [])[0] || '');
  var llamar = function (nombre, args) { return _autopruebaLlamar_(S, nombre, args); };
  var items = prods.slice(0, 3).map(function (p) { return { articuloId: p.articuloId, descripcion: p.descripcion, umb: p.umb }; });
  if (!R.ok(!!almacen, 'PRB1 tiene un almacén')) return;

  // Crear en un almacén que no es suyo: la puerta no deja.
  var ajeno = ['101', '102', '202', '203'].filter(function (a) { return (S.u.almacenes || []).indexOf(a) < 0; })[0];
  if (ajeno) {
    var antesH = shH.getLastRow();
    var e1 = _autopruebaError_(function () { llamar('crearTareaCiclico', [AUTOPRUEBA_MARCA + ' no debe crearse', items, ajeno, '1']); });
    R.ok(e1 === SESION_SIN_PERMISO && shH.getLastRow() === antesH, 'crear un cíclico en un almacén que no es de PRB1 → no deja');
  }

  // El número de un cíclico lleva el minuto: si ya hay uno de este minuto, se espera al siguiente.
  var deEsteMinuto = function () { return _conteoEncabezado_(shH, 'CIC-' + Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyyMMdd-HHmm')); };
  if (deEsteMinuto()) Utilities.sleep((61 - new Date().getSeconds()) * 1000);
  if (!R.ok(!deEsteMinuto(), 'no hay otro cíclico creado en este mismo minuto')) return;

  var r = llamar('crearTareaCiclico', [AUTOPRUEBA_MARCA + ' E ' + _autopruebaAhora_(), items, almacen, '1']);
  if (!R.ok(!!r && r.success === true && /^CIC-/.test(String(r.id)), 'crear un cíclico de tres productos con PRB1')) return;
  var id = String(r.id), enc = _conteoEncabezado_(shH, id);
  R.ok(!!enc && enc.estado === 'Abierto' && String(enc.valores[6]).toUpperCase().trim() === 'PRB1',
       'queda «Abierto» y a nombre de PRB1, no del usuario que mandó la pantalla');
  R.ok(_autopruebaRenglones_(shD, id).length === 3, 'con sus tres renglones');

  var extra = prods[3];
  r = llamar('agregarProductoExtraConteo', [id, { articuloId: extra.articuloId, descripcion: extra.descripcion, umb: extra.umb }]);
  R.ok(!!r && r.success === true, 'agregarle un producto');
  r = llamar('agregarProductoExtraConteo', [id, { articuloId: extra.articuloId, descripcion: extra.descripcion, umb: extra.umb }]);
  R.ok(!!r && r.success === false && _autopruebaRenglones_(shD, id).length === 4, 'agregarlo otra vez → no lo duplica');

  var t = Date.now();
  r = llamar('registrarImpresionConteo', [id, AUTOPRUEBA_MARCA, '1']);
  var imprimio = !!r && r.success === true;
  R.ok(imprimio, 'imprimir: la foto de existencias sale del SIC' + (imprimio ? ' (' + (Date.now() - t) + ' ms)' : ' → ' + _autopruebaLimpio_(r && r.msg)));
  if (!imprimio) { R.dato('el conteo de prueba se queda abierto; lo borra una corrida posterior'); return; }
  enc = _conteoEncabezado_(shH, id);
  var filas = _autopruebaRenglones_(shD, id);
  R.ok(enc.estado === 'Conteo Iniciado' && _conteoFotoAMedias_(enc.clave) === null, 'queda en «Conteo Iniciado» y sin la marca de foto a medias');
  R.ok(filas.length === 4 && filas.every(function (f) { return typeof f.v[6] === 'number' && typeof f.v[7] === 'number'; }),
       'los cuatro renglones tienen su existencia y su costo guardados');
  r = llamar('registrarImpresionConteo', [id, AUTOPRUEBA_MARCA, '1']);
  R.ok(!!r && r.success === false, 'imprimirlo otra vez → no deja');

  // Guardar, como se usa de verdad: el primer guardado del conteo (el que ubica sus renglones), después los otros tres
  // renglones una vez cada uno, y el primero cinco veces más alternando el valor. Y uno más con el mismo valor.
  var d1 = filas[0].detalleId, trabajo = [], sesion = [], guardados = 0, conFila = 0, porPaso = {}, primero = null;
  var guardar = function (detalleId, val) {
    var x = llamar('guardarAvanceConteo', [id, [{ detalleId: detalleId, cantidad: val, total: val }]]);
    if (!(x && x.success === true)) return;
    guardados++;
    if (x.cambios === 1) conFila++;
    if (!x.ms) return;
    if (primero === null) { primero = x.ms.trabajo; return; }
    trabajo.push(x.ms.trabajo); sesion.push(x.ms.sesion);
    Object.keys(x.ms.pasos || {}).forEach(function (k) { (porPaso[k] = porPaso[k] || []).push(x.ms.pasos[k]); });
  };
  guardar(d1, 1);
  filas.slice(1).forEach(function (f) { guardar(f.detalleId, 1); });
  for (var i = 0; i < 5; i++) guardar(d1, i % 2);          // 0, 1, 0, 1, 0
  R.ok(guardados === 9, 'guardar nueve veces: los cuatro renglones, y el primero cinco veces más');
  R.ok(conFila === 9, 'cada guardado que cambia el valor dice que dejó una fila de auditoría');
  r = llamar('guardarAvanceConteo', [id, [{ detalleId: d1, cantidad: 0, total: 0 }]]);
  R.ok(!!r && r.success === true && r.cambios === 0, 'guardar el mismo valor → no deja fila');
  var mediana = function (l) { var o = l.slice().sort(function (a, b) { return a - b; }); return o.length ? o[Math.floor(o.length / 2)] : null; };
  var mt = mediana(trabajo), msn = mediana(sesion);
  R.dato('guardar, en el servidor: el primero del conteo ' + primero + ' ms · los demás, mediana ' + mt + ' ms · comprobar la sesión: mediana ' + msn + ' ms');
  R.dato('guardar, paso por paso (mediana en ms, sin el primero): ' + Object.keys(porPaso).map(function (k) { return k + ' ' + mediana(porPaso[k]); }).join(' · '));
  // Lo que guardar hacía antes del bloque E, medido ahora mismo en estas mismas hojas: leer entera la de conteos (dos
  // veces) y la de renglones. Un tope fijo de milisegundos no sirve: las hojas de Google no tardan lo mismo cada día.
  var antesDelE = [];
  for (var v = 0; v < 3; v++) {
    var tv = Date.now();
    shH.getDataRange().getValues(); shH.getDataRange().getValues(); shD.getDataRange().getValues();
    antesDelE.push(Date.now() - tv);
  }
  var ma = mediana(antesDelE);
  R.dato('leer las hojas enteras, que es lo que guardar hacía antes del bloque E: mediana ' + ma + ' ms');
  // (Por debajo de 25 ms no hay nada que comparar: es el ruido del reloj. Pasa en las pruebas de esta PC, donde las hojas no cuestan.)
  R.ok(mt !== null && (mt <= ma || mt < 25), 'guardar tarda menos que solo leer lo que antes leía (' + mt + ' ms contra ' + ma + ' ms)');

  // Lo que se rechaza, sin escribir nada.
  var rechaza = function (texto, args, patron) {
    var x = llamar('guardarAvanceConteo', args), msg = x && x.success === false ? String(x.msg || '') : '';
    R.ok(!!msg && patron.test(msg), texto + ' → ' + (msg && patron.test(msg) ? 'lo rechazó' : (x && x.success ? 'LO GUARDÓ' : 'no contestó como se esperaba')));
  };
  rechaza('un renglón que no existe', [id, [{ detalleId: 'renglon-que-no-existe', cantidad: 1, total: 1 }]], /ya no está en este conteo|no es de este conteo/);
  var nD = shD.getLastRow(), otro = null, ab = nD > 1 ? shD.getRange(2, 1, nD - 1, 2).getValues() : [];
  for (var k = 0; k < ab.length && !otro; k++) if (cleanID_(ab[k][1]) !== enc.clave && String(ab[k][0]).trim()) otro = { detalleId: String(ab[k][0]).trim(), fila: k + 2 };
  if (otro) {
    var antesOtro = JSON.stringify(shD.getRange(otro.fila, 10, 1, 4).getValues());
    rechaza('un renglón de otro conteo', [id, [{ detalleId: otro.detalleId, cantidad: 1, total: 1 }]], /no es de este conteo/);
    R.ok(JSON.stringify(shD.getRange(otro.fila, 10, 1, 4).getValues()) === antesOtro, 'y ese renglón ajeno quedó como estaba');
  } else R.nada('no hay renglones de otro conteo para probar el rechazo');
  rechaza('una cantidad que no es un número', [id, [{ detalleId: d1, cantidad: '=1+1', total: 1 }]], /tiene que ser un número/);
  rechaza('un conteo que no existe', ['CONTEO-QUE-NO-EXISTE', [{ detalleId: d1, cantidad: 1, total: 1 }]], /no existe/);

  // WMS_Auditoria: quién, qué, el antes y el después.
  var cuenta = function () {
    var c = {}, lista = _autopruebaAuditoria_(id);
    lista.forEach(function (a) { c[a.accion] = (c[a.accion] || 0) + 1; });
    return { c: c, lista: lista };
  };
  var aud = cuenta();
  R.ok(aud.c.agregar_producto === 1 && aud.c.imprimir === 1 && aud.c.cantidad === 9,
       'WMS_Auditoria: 1 fila de agregar, 1 de imprimir y 9 de cantidad (hay ' + (aud.c.agregar_producto || 0) + ', ' + (aud.c.imprimir || 0) + ' y ' + (aud.c.cantidad || 0) + ')');
  R.ok(aud.lista.length > 0 && aud.lista.every(function (a) { return a.usuario === 'PRB1'; }), 'todas a nombre de PRB1');
  var ultima = aud.lista.filter(function (a) { return a.accion === 'cantidad'; }).pop();
  R.ok(!!ultima && Number(ultima.antes) === 1 && Number(ultima.despues) === 0, 'la última de cantidad trae el antes (1) y el después (0)');
  var protegida = null;
  try { protegida = ss.getSheetByName(AUDITORIA_HOJA).getProtections(SpreadsheetApp.ProtectionType.SHEET).length > 0; } catch (e2) { protegida = null; }
  if (protegida === null) R.nada('no se pudo mirar si la hoja WMS_Auditoria está protegida'); else R.ok(protegida, 'la hoja WMS_Auditoria está protegida');

  // Finalizar con una diferencia de una unidad en un renglón, y cerrar con ajuste.
  var updates = _autopruebaRenglones_(shD, id).map(function (f, j) {
    var total = (Number(f.v[6]) || 0) + (j === 0 ? 1 : 0);
    return { detalleId: f.detalleId, cantidad: total, total: total };
  });
  r = llamar('guardarYFinalizar', [id, updates, {}, '1']);
  var itemsDif = (r && Array.isArray(r.items)) ? r.items : [];
  R.ok(!!r && r.success === true && r.status === 'DIFERENCIA', 'finalizar con un renglón distinto → avisa de la diferencia');
  R.ok(itemsDif.filter(function (x) { return x && x.tieneDiferencia; }).length === 1, 'la diferencia es de un solo renglón');
  // Decisión de la dirección del 01/12/2026: el costo y el impacto de la diferencia son montos.
  var conCosto = function (l) { return l.filter(function (x) { return x && (Object.prototype.hasOwnProperty.call(x, 'costoUnitario') || Object.prototype.hasOwnProperty.call(x, 'impactoFinanciero')); }).length; };
  R.ok(itemsDif.length === 4 && conCosto(itemsDif) === 0 && r.sinMontos === true,
       'a quien no ve montos (PRB1) la diferencia le llega sin el costo ni el impacto (le llegan ' + conCosto(itemsDif) + ' de ' + itemsDif.length + ' renglones con ellos)');
  var S2 = _autopruebaEntrar_('PRB2'), r2 = _autopruebaLlamar_(S2, 'calcularDiferencias', [id]), items2 = (r2 && Array.isArray(r2.items)) ? r2.items : [];
  _autopruebaSalir_(S2);
  R.ok(items2.length === 4 && conCosto(items2) === 4 && r2.sinMontos !== true, 'a quien ve montos (PRB2) le llega con su costo y su impacto');
  r = llamar('cerrarConAjuste', [id, AUTOPRUEBA_MARCA + ': cierre de la prueba', '1']);
  enc = _conteoEncabezado_(shH, id);
  R.ok(!!r && r.success === true && !!enc && enc.estado === 'Cerrado con Ajuste', 'cerrar con ajuste → queda «Cerrado con Ajuste»');
  aud = cuenta();
  R.ok(aud.c.ajuste === 1, 'y deja su fila de ajuste en WMS_Auditoria');
  r = llamar('guardarAvanceConteo', [id, [{ detalleId: d1, cantidad: 9, total: 9 }]]);
  R.ok(!!r && r.success === false && r.cerrado === true, 'un conteo cerrado ya no se deja guardar');

  // Con la sesión cerrada, la puerta no contesta.
  var token = S.token;
  _autopruebaSalir_(S);
  var e3 = _autopruebaError_(function () { _autopruebaLlamarCon_(token, 'guardarAvanceConteo', [id, [{ detalleId: d1, cantidad: 1, total: 1 }]]); });
  R.ok(e3 === SESION_VENCIDA, 'con la sesión de prueba cerrada, la puerta dice que la sesión venció');
}

/**
 * El tablero «Calidad» del Monitor (decisión de la dirección del 01/12/2026): el dinero no viaja a quien no ve montos. Se
 * pide el mes pasado, con un usuario que ve montos y con uno que no. La letra ABC sí llega a los dos.
 */
function _autopruebaCalidad_(R, conMontos, sinMontos) {
  if (!_autopruebaQuedaTiempo_(90000)) { R.nada('Calidad: no dio tiempo en esta vuelta del reloj'); return; }
  var tiene = function (o, k) { return !!o && Object.prototype.hasOwnProperty.call(o, k); };
  var antes = new Date(Date.now() - 20 * 86400000);
  var filtros = { sucursal: '', anio: Utilities.formatDate(antes, SCRIPT_TIMEZONE, 'yyyy'), mes: String(Number(Utilities.formatDate(antes, SCRIPT_TIMEZONE, 'M')) - 1), linea: '', clase: '' };
  var pedir = function (S) {
    var t = Date.now();
    try { return { r: _autopruebaLlamar_(S, 'getDashboardCalidad', [filtros]) || {}, ms: Date.now() - t }; }
    catch (e) { return { falla: _autopruebaLimpio_(e), ms: Date.now() - t }; }
  };
  var a = pedir(conMontos), b = pedir(sinMontos);
  if (a.falla || b.falla) { R.ok(false, 'Calidad: no contestó → ' + (a.falla || b.falla)); return; }
  var ia = Array.isArray(a.r.items) ? a.r.items : [], ib = Array.isArray(b.r.items) ? b.r.items : [];
  R.dato('Calidad: ' + ia.length + ' productos · ' + a.ms + ' ms con montos y ' + b.ms + ' ms sin ellos');
  if (!ia.length) { R.nada('Calidad: sin productos en ese mes, no dice nada'); return; }
  var conDinero = function (l) { return l.filter(function (i) { return tiene(i, 'impactoDinero'); }).length; };
  R.ok(ib.length === ia.length && ib.every(function (i, k) { return !!i && i.articuloId === ia[k].articuloId && i.clase_abc === ia[k].clase_abc; }),
       'Calidad: los mismos productos, en el mismo orden y con su letra ABC, para los dos');
  R.ok(conDinero(ia) === ia.length && a.r.sinMontos !== true, 'Calidad: a quien ve montos le llega el dinero de cada producto');
  R.ok(conDinero(ib) === 0 && Object.keys(b.r.trend || {}).length === 0 && b.r.sinMontos === true,
       'Calidad: a quien no ve montos no le llega el dinero de cada producto ni los RD$ por mes (le llegan ' + conDinero(ib) + ' con dinero)');
}

// ── Prueba F: lo que sale del costo o del precio es monto ────────────────────────────────────────────────────────────

/**
 * Lo que antes se pegaba dos veces en la consola para el bloque F: los tres reportes y el Kárdex, pedidos por la puerta
 * de los reportes con un usuario que ve montos (PRB2) y con uno que no (PRB1). Solo se cuentan filas y columnas.
 */
function _autopruebaF_(R) {
  var conMontos = _autopruebaEntrar_('PRB2'), sinMontos = _autopruebaEntrar_('PRB1');
  var bien = R.ok(conMontos.u.verMoneda === true, 'PRB2 ve montos');
  bien = R.ok(sinMontos.u.verMoneda !== true, 'PRB1 no ve montos') && bien;
  if (!bien) return;
  var tiene = function (o, k) { return !!o && Object.prototype.hasOwnProperty.call(o, k); };
  var fecha = function (d) { return Utilities.formatDate(d, SCRIPT_TIMEZONE, 'yyyy-MM-dd'); };
  var hoy = new Date(), fin = fecha(hoy), hace7 = fecha(new Date(hoy.getTime() - 7 * 86400000)), hace30 = fecha(new Date(hoy.getTime() - 30 * 86400000));
  // El freno: si hace poco el SIC iba lento, o una llamada no terminó, esta corrida no le pide nada.
  var puesto = _autopruebaFrenoPuesto_();
  if (puesto) { R.nada('no se le pide nada al SIC en esta corrida: hace menos de 15 minutos, ' + puesto); return; }
  var frenado = '';
  var pedir = function (S, nombre, filtros) {
    var x = _autopruebaPesada_(function () { return _autopruebaLlamar_(S, 'getReporteSeguro', [nombre, filtros], true); }, AUTOPRUEBA_LENTO_MS);
    if (x.freno) frenado = x.freno;
    return x;
  };
  // Cómo lee el SIC, por este servicio, una fecha escrita con guiones. El 01/12/2026 el Expediente de un producto con
  // ventas con merma traía 7 directo a la base y 0 por el servicio, y su consulta escribe las fechas con guiones.
  // Es una consulta sin tablas, y solo deja el dato.
  var fechas = _autopruebaPesada_(function () {
    return { filas: ejecutarConsultaSQL_("SELECT @@LANGUAGE AS Idioma, CONVERT(varchar(10), CAST('2026-02-01' AS datetime), 120) AS ConGuiones, " +
                                        "CONVERT(varchar(10), CAST('20260201' AS datetime), 120) AS Pegada") };
  }, AUTOPRUEBA_LENTO_MS);
  if (fechas.freno) frenado = fechas.freno;
  else if (fechas.falla) R.dato('fechas: la consulta de prueba no contestó → ' + fechas.falla);
  else {
    var ff = (fechas.r.filas || [])[0] || {};
    R.dato('fechas: por este servicio el SIC lee «2026-02-01» como ' + String(ff.ConGuiones) + ' y «20260201» como ' + String(ff.Pegada) +
           ' (idioma de la conexión: ' + String(ff.Idioma) + ')');
  }
  var REPORTES = [
    ['Auditoría de Facturación', 'getReporteAuditoriaFacturacion', { fechaInicio: hace7, fechaFin: fin },
      ['08_VENTA_NETA', '15_MARGEN_BRUTO%', '16_MARGEN_VS_MIN%', '17_ESTADO'], ['Bajo Costo (crítico)', 'Bajo Mínimo', 'Documentos Afectados', 'Sin Precio Lista']],
    ['Exposición por clase', 'getReporteExposicionClase', { anio: Number(Utilities.formatDate(hoy, SCRIPT_TIMEZONE, 'yyyy')) }, ['06_PCT_FUGA', '10_ENE'], ['Top Clase']],
    ['Devoluciones retrofechadas', 'getReporteDevolucionesRetro', { fechaInicio: hace30, fechaFin: fin }, ['7_NETO_DOC'], []]
  ];
  var ventas = [];            // productos de ventas de verdad, cada uno con la sucursal de su venta: para el Kárdex
  var merma = [];             // productos vendidos bajo el costo o el mínimo, con su sucursal: para el Expediente (prueba G)
  REPORTES.forEach(function (rep) {
    var titulo = rep[0], columnas = rep[3], tarjetas = rep[4];
    if (frenado) { R.nada(titulo + ': no se pidió (el freno)'); return; }
    if (!_autopruebaQuedaTiempo_(90000)) { R.nada(titulo + ': no dio tiempo en esta vuelta del reloj'); return; }
    var a = pedir(conMontos, rep[1], rep[2]);
    if (frenado) { R.nada(titulo + ': ' + frenado + ': no se le pide nada más al SIC en esta corrida'); return; }
    if (a.falla) { R.ok(false, titulo + ': no contestó → ' + a.falla); return; }
    var fa = Array.isArray(a.r.data) ? a.r.data : [];
    fa.slice(0, 40).forEach(function (f) {
      // Solo ventas que el reporte trae con su margen: son las que el Kárdex puede enseñar con margen.
      if (ventas.length < 3 && tiene(f, '04_ARTICULO') && f['15_MARGEN_BRUTO%'] !== null && f['15_MARGEN_BRUTO%'] !== undefined &&
          !ventas.some(function (v) { return v.sku === String(f['04_ARTICULO']).trim(); })) {
        ventas.push({ sku: String(f['04_ARTICULO']).trim(), suc: String(f['02_SUC'] == null ? '' : f['02_SUC']).trim() });
      }
    });
    fa.forEach(function (f) {
      if (merma.length < 3 && tiene(f, '04_ARTICULO') && /^BAJO /.test(String(f['17_ESTADO'] || '')) && f['02_SUC'] != null &&
          !merma.some(function (v) { return v.sku === String(f['04_ARTICULO']).trim(); })) {
        merma.push({ sku: String(f['04_ARTICULO']).trim(), suc: String(f['02_SUC']).trim() });
      }
    });
    // Con el SIC lento, una sola llamada puede comerse la vuelta (01/12, 4:50 p. m.: 256 s). La segunda no empieza si no
    // le va a dar tiempo de terminar.
    if (!_autopruebaQuedaTiempo_(Math.max(60000, Math.round(a.ms * 1.2)))) {
      R.nada(titulo + ': con montos tardó ' + Math.round(a.ms / 1000) + ' s y no dio tiempo de pedirlo sin montos en esta vuelta del reloj');
      return;
    }
    var b = pedir(sinMontos, rep[1], rep[2]);
    if (b.falla && frenado) { R.nada(titulo + ': ' + frenado + ': no se le pide nada más al SIC en esta corrida'); return; }
    if (b.falla) { R.ok(false, titulo + ': no contestó → ' + b.falla); return; }
    var fb = Array.isArray(b.r.data) ? b.r.data : [];
    R.dato(titulo + ': ' + fa.length + ' filas · ' + a.ms + ' ms con montos y ' + b.ms + ' ms sin ellos');
    R.ok(!tiene(a.r, '_monto') && !tiene(b.r, '_monto'), titulo + ': la lista de lo que es monto no viaja');
    if (!fa.length) { R.nada(titulo + ': sin filas en estos días, no dice nada de las columnas'); return; }
    // Las mismas filas para los dos. El reporte se pide dos veces sobre datos vivos, y entre una llamada y la otra puede
    // entrar una venta (el 01/12 a las 4:50 p. m. contar filas dio un MAL que no era del WMS). Por eso no se cuentan:
    // cada fila que vio quien ve montos tiene que estar entre las de quien no los ve, mirando las columnas que le
    // llegan a este. Se toleran 2 filas o el 1 %, que es lo que puede cambiar de verdad en ese rato.
    var llaves = fb.length ? Object.keys(fb[0]).sort() : [];
    var firma = function (f) { return JSON.stringify(llaves.map(function (k) { return (f && f[k] !== undefined) ? f[k] : null; })); };
    var deB = {}, faltan = 0;
    fb.forEach(function (f) { var s = firma(f); deB[s] = (deB[s] || 0) + 1; });
    fa.forEach(function (f) { var s = firma(f); if (deB[s] > 0) deB[s]--; else faltan++; });
    var deMas = fb.length - (fa.length - faltan);
    R.ok(fb.length > 0 && faltan <= Math.max(2, Math.ceil(fa.length * 0.01)),
         titulo + ': las filas de quien ve montos le llegan también a quien no los ve' +
         ((faltan || deMas) ? ' (entre una llamada y la otra cambiaron ' + (faltan + deMas) + ': ' + faltan + ' ya no están y ' + deMas + ' son nuevas)' : ''));
    var llegan = columnas.filter(function (c) { return fa.some(function (f) { return tiene(f, c); }); }).length;
    var seCuelan = columnas.filter(function (c) { return fb.some(function (f) { return tiene(f, c); }); }).length;
    R.ok(llegan === columnas.length, titulo + ': a quien ve montos le llegan sus ' + columnas.length + ' columnas de monto (llegan ' + llegan + ')');
    R.ok(seCuelan === 0, titulo + ': a quien no ve montos no le llega ninguna (llegan ' + seCuelan + ')');
    var ka = a.r.kpis || {}, kb = b.r.kpis || {}, estan = tarjetas.filter(function (k) { return tiene(ka, k); });
    if (estan.length) {
      R.ok(estan.every(function (k) { return ka[k] !== '🔒'; }) && estan.every(function (k) { return kb[k] === '🔒'; }),
           titulo + ': sus ' + estan.length + ' tarjetas de monto llevan candado solo para quien no ve montos');
    }
  });
  // Se queda en la caché del servidor (6 horas): de ahí lo toma la prueba G. No va a Drive ni al resultado.
  if (merma.length) { try { CacheService.getScriptCache().put(AUTOPRUEBA_CACHE_MERMA, JSON.stringify(merma), 21600); } catch (e) {} }

  if (frenado) { R.nada('Calidad: no se pidió (el freno)'); R.nada('Kárdex: no se pidió (el freno)'); return; }
  _autopruebaCalidad_(R, conMontos, sinMontos);

  // El Kárdex mira UN producto en UN almacén. Lo que se vendió con un código puede moverse en otro almacén (el 101 y el
  // 102 son el mismo edificio) o bajo el código del producto principal: se prueban varios productos (los de los conteos,
  // que son principales, y los de las ventas) en los cuatro almacenes, hasta dar con uno que tenga ventas con margen.
  var conMargen = function (l) { return l.filter(function (m) { return m && m.margenPct !== null && m.margenPct !== undefined; }).length; };
  var conAlerta = function (l) { return l.filter(function (m) { return m && m.auditVentas && m.auditVentas !== 'N/A'; }).length; };
  // Una venta a la que el Kárdex no le encontró su factura: la trae, pero «SIN_DATO» y sin margen.
  var sinFactura = function (l) { return l.filter(function (m) { return m && m.auditVentas === 'SIN_DATO'; }).length; };
  var movimientos = function (x) { return (x && x.r && Array.isArray(x.r.movimientos)) ? x.r.movimientos : []; };
  // El orden: primero los productos de las ventas, cada uno en la sucursal de SU venta; después los de los conteos en
  // el almacén de PRB1; después, de cada uno, el almacén hermano (101 y 102); y al final los demás almacenes.
  var ALMACENES = ['101', '102', '202', '203'], HERMANO = { '101': '102', '102': '101' }, productos = [], candidatos = [], vistos = {};
  var agregar = function (codigo, suyo) {
    codigo = String(codigo == null ? '' : codigo).trim();
    if (!codigo || productos.some(function (p) { return p.sku === codigo; })) return;
    productos.push({ sku: codigo, suc: ALMACENES.indexOf(String(suyo)) >= 0 ? String(suyo) : '' });
  };
  var candidato = function (sku, suc) {
    if (!suc || vistos[sku + '|' + suc]) return;
    vistos[sku + '|' + suc] = true;
    candidatos.push({ sku: sku, suc: suc });
  };
  ventas.forEach(function (v) { agregar(v.sku, v.suc); });
  _autopruebaProductos_(getWmsSheet_().getSheetByName(SHEET_DETALLE), 2).forEach(function (p) { agregar(p.articuloId, (sinMontos.u.almacenes || [])[0]); });
  productos.forEach(function (p) { candidato(p.sku, p.suc); });
  productos.forEach(function (p) { candidato(p.sku, HERMANO[p.suc]); });
  productos.forEach(function (p) { ALMACENES.forEach(function (a) { candidato(p.sku, a); }); });
  if (!candidatos.length) { R.nada('Kárdex: no hay un producto con el que probar'); return; }
  var elegido = null, ka = null, intentos = 0;
  for (var c = 0; c < candidatos.length && intentos < 12; c++) {
    if (!_autopruebaQuedaTiempo_(60000)) break;
    intentos++;
    var x = pedir(conMontos, 'getReporteKardex', { sku: candidatos[c].sku, suc: candidatos[c].suc, ini: hace30, fin: fin });
    if (frenado) { R.nada('Kárdex: ' + frenado + ': no se le pide nada más al SIC en esta corrida'); return; }
    if (x.falla) { R.ok(false, 'Kárdex: no contestó → ' + x.falla); return; }
    var mx = movimientos(x);
    if (mx.length && (!elegido || conMargen(mx) > conMargen(movimientos(ka)))) { elegido = candidatos[c]; ka = x; }
    // Con margen: ya está. Con ventas pero sin su factura: tampoco se sigue, que con otro producto pasaría lo mismo.
    if (conMargen(mx) > 0 || sinFactura(mx) > 0) break;
  }
  if (!intentos) { R.nada('Kárdex: no dio tiempo en esta vuelta del reloj'); return; }
  if (!elegido) { R.nada('Kárdex: en ' + intentos + ' intentos (producto y almacén) ninguno tuvo movimientos en 30 días, no dice nada'); return; }
  var kb = pedir(sinMontos, 'getReporteKardex', { sku: elegido.sku, suc: elegido.suc, ini: hace30, fin: fin });
  if (kb.falla && frenado) { R.nada('Kárdex: ' + frenado + ': no se le pide nada más al SIC en esta corrida'); return; }
  if (kb.falla) { R.ok(false, 'Kárdex: no contestó → ' + kb.falla); return; }
  var ma = movimientos(ka), mb = movimientos(kb);
  R.dato('Kárdex: ' + ma.length + ' movimientos en 30 días, ' + conMargen(ma) + ' con margen' + (sinFactura(ma) ? ' y ' + sinFactura(ma) + ' ventas sin su factura' : '') +
         ' · encontrado al intento ' + intentos + ' · ' + ka.ms + ' ms con montos y ' + kb.ms + ' ms sin ellos');
  R.ok(mb.length === ma.length, 'Kárdex: los mismos movimientos para los dos');
  if (conMargen(ma) === 0) {
    R.nada(sinFactura(ma) ? 'Kárdex: trae ' + sinFactura(ma) + ' ventas y a ninguna le sale el margen (no da con su factura): no dice nada de quien ve montos'
                          : 'Kárdex: ningún movimiento con margen (no hubo ventas), no dice nada de quien ve montos');
  }
  else R.ok(ka.r.sinMargen !== true, 'Kárdex: a quien ve montos le llega el % de margen (' + conMargen(ma) + ' movimientos)');
  R.ok(conMargen(mb) === 0 && conAlerta(mb) === 0 && kb.r.sinMargen === true, 'Kárdex: a quien no ve montos no le llega ni el margen ni la alerta de ventas');
}

// ── Prueba G: las ventas con merma del Expediente son información de margen ──────────────────────────────────────────

/**
 * Dirección, 01/12/2026 (punto 6c): «a quien no ve montos se le quitan la lista y también su cuenta. Decir cuántas ventas
 * fueron por debajo del costo o del mínimo es información de margen.» Se pide UN Expediente de 30 días por la puerta de
 * los reportes, con quien no ve montos (PRB1) y con quien sí (PRB2). El producto es uno que la prueba F vio vendido bajo el
 * costo o el mínimo esta semana; si no hay ninguno anotado, uno de los conteos del clon. Solo se cuentan filas.
 */
function _autopruebaG_(R) {
  var conMontos = _autopruebaEntrar_('PRB2'), sinMontos = _autopruebaEntrar_('PRB1');
  var bien = R.ok(conMontos.u.verMoneda === true, 'PRB2 ve montos');
  bien = R.ok(sinMontos.u.verMoneda !== true, 'PRB1 no ve montos') && bien;
  if (!bien) return;
  var tiene = function (o, k) { return !!o && typeof o === 'object' && Object.prototype.hasOwnProperty.call(o, k); };
  var fecha = function (d) { return Utilities.formatDate(d, SCRIPT_TIMEZONE, 'yyyy-MM-dd'); };
  var hoy = new Date(), fin = fecha(hoy), hace30 = fecha(new Date(hoy.getTime() - 30 * 86400000));
  var anotados = null;
  try { anotados = _autopruebaJson_(CacheService.getScriptCache().get(AUTOPRUEBA_CACHE_MERMA)); } catch (e) { anotados = null; }
  var producto = (Array.isArray(anotados) && anotados[0] && anotados[0].sku) ? { sku: String(anotados[0].sku), suc: String(anotados[0].suc || '') } : null;
  var deVenta = !!producto;
  if (!producto) {
    var deConteo = _autopruebaProductos_(getWmsSheet_().getSheetByName(SHEET_DETALLE), 1)[0];
    if (deConteo) producto = { sku: String(deConteo.articuloId), suc: String((sinMontos.u.almacenes || [])[0] || '') };
  }
  if (!producto) { R.nada('Expediente: no hay un producto con el que probar'); return; }
  // La diferencia va tecleada: así el Expediente investiga los 30 días que se le piden. Sin ella toma el último conteo
  // del producto en el WMS y termina la ventana en su fecha (en el clon los conteos son viejos: daba una ventana vacía
  // y cero ventas, y en esta PC, sin conteos, 7. No era el servicio del SIC ni las fechas).
  var filtros = { articuloId: producto.sku, fechaInicio: hace30, fechaFin: fin, sucursal: producto.suc, diferencia: '1' };
  // El freno: si hace poco el SIC iba lento (lo deja dicho la prueba F, o una llamada que no terminó), no se le pide nada.
  var puesto = _autopruebaFrenoPuesto_();
  if (puesto) { R.nada('Expediente: no se le pide nada al SIC en esta corrida: hace menos de 15 minutos, ' + puesto); return; }
  var frenado = '';
  var pedir = function (S) {
    var x = _autopruebaPesada_(function () { return _autopruebaLlamar_(S, 'getReporteSeguro', ['getReporteExpediente', filtros], true); }, AUTOPRUEBA_LENTO_EXPEDIENTE_MS);
    if (x.freno) frenado = x.freno;
    return x;
  };
  // Cuando el SIC no deja leer una parte, el Expediente lo dice en un aviso y sigue con el resto.
  var avisos = function (x) { return Array.isArray(x.r.avisos) ? x.r.avisos.map(String) : []; };
  var sinLeer = function (x) { return avisos(x).filter(function (t) { return /^No se pud/.test(t); }).length; };
  var sinLasVentas = function (x) { return avisos(x).some(function (t) { return /No se pudo leer las ventas/.test(t); }); };
  // Primero quien NO ve montos: es lo que esta prueba cuida.
  var b = pedir(sinMontos);
  if (b.falla && frenado) { R.nada('Expediente: ' + frenado + ': no se le pide nada más al SIC en esta corrida'); return; }
  if (b.falla) { R.ok(false, 'Expediente: no contestó → ' + b.falla); return; }
  var tb = b.r.transaccional;
  if (!tb || typeof tb !== 'object') { R.nada('Expediente: ese producto no dio un expediente con cerco (' + (Array.isArray(b.r.avisos) ? b.r.avisos.length : 0) + ' avisos), no dice nada'); return; }
  R.dato('Expediente de 30 días (' + (deVenta ? 'un producto vendido con merma esta semana' : 'un producto de los conteos') + '): ' + b.ms + ' ms sin montos');
  R.ok(Array.isArray(tb.ventas) && tb.ventas.length === 0 && tb.sin_ventas === true,
       'Expediente: a quien no ve montos no le llega la lista de ventas con merma (le llegan ' + (Array.isArray(tb.ventas) ? tb.ventas.length : '?') + '), y la respuesta lo dice');
  R.ok(!tiene(tb.resumen, 'ventas_con_merma'), 'Expediente: a quien no ve montos tampoco le llega su cuenta');
  var conRD = Object.keys(tb.resumen || {}).filter(function (k) { return /RD\$/.test(k); }).length;
  R.ok(conRD === 0, 'Expediente: ni los RD$ del resumen del cerco (le llegan ' + conRD + ')');
  if (frenado) { R.nada('Expediente: ' + frenado + ': no se pide con quien ve montos en esta corrida'); return; }
  if (!_autopruebaQuedaTiempo_(Math.max(60000, Math.round(b.ms * 1.5)))) { R.nada('Expediente: no dio tiempo de pedirlo con quien ve montos en esta vuelta del reloj'); return; }
  var a = pedir(conMontos);
  if (a.falla && frenado) { R.nada('Expediente: ' + frenado + ': no contestó a quien ve montos'); return; }
  if (a.falla) { R.ok(false, 'Expediente: no contestó a quien ve montos → ' + a.falla); return; }
  var ta = (a.r.transaccional && typeof a.r.transaccional === 'object') ? a.r.transaccional : {}, va = Array.isArray(ta.ventas) ? ta.ventas : [];
  var ven = a.r.ventana || {};
  R.dato('Expediente: ' + va.length + ' ventas con merma · ventana del ' + String(ven.desde || '?') + ' al ' + String(ven.hasta || '?') + ' · ' + a.ms + ' ms con montos' +
         ((sinLeer(a) || sinLeer(b)) ? ' · partes que el SIC no dejó leer: ' + sinLeer(a) + ' con montos y ' + sinLeer(b) + ' sin ellos' : ''));
  R.ok(ta.sin_ventas !== true && tiene(ta.resumen, 'ventas_con_merma') && Number(ta.resumen.ventas_con_merma) === va.length,
       'Expediente: a quien ve montos le llegan la lista y su cuenta, y coinciden');
  if (sinLasVentas(a)) R.nada('Expediente: el SIC no dejó leer las ventas de ese producto en esta corrida: no dice nada de la lista');
  else if (!va.length) R.nada('Expediente: ese producto no tuvo ventas con merma en la ventana que investigó el Expediente: a quien no ve montos la lista le habría llegado vacía igual');
  // Lo demás del cerco es lo mismo para los dos.
  var cuentas = function (t) { return ['traslados', 'devoluciones', 'packing', 'recepciones', 'rutas'].map(function (k) { return Array.isArray(t[k]) ? t[k].length : -1; }).join(','); };
  R.ok(cuentas(ta) === cuentas(tb), 'Expediente: el resto del cerco (traslados, devoluciones, packing, recepciones y rutas) llega igual a los dos');
}

// ── Prueba S: la sesión vuelve a la hoja de usuarios como mucho cada 30 segundos ─────────────────────────────────────

/**
 * Lo que antes se pegaba en la consola para la sesión (decisiones de la dirección del 30/11/2026): la sesión vuelve a la
 * hoja de usuarios como mucho cada SESION_RELEER_S segundos por persona; si alguien guarda en «Usuarios y roles», todos
 * releen en su llamada siguiente; y una sesión cerrada ya no pasa.
 * Todo con la sesión de prueba de PRB1: no se toca la hoja de usuarios ni la sesión de nadie. La lectura de verdad renueva
 * la sesión por 6 horas: aquí, después de cada lectura, se vuelve a guardar por minutos.
 * Para saber si una lectura volvió a la hoja se le pone a la sesión guardada una pantalla de más (la marca) que la hoja no
 * tiene: si la marca sigue, valió lo guardado; si desapareció, valió la hoja.
 * No se prueba aquí (lo cubren las pruebas de esta PC): que un usuario inactivo pierde su sesión. Pediría desactivar a
 * alguien en la hoja.
 */
function _autopruebaS_(R) {
  var S = _autopruebaEntrar_('PRB1'), cache = CacheService.getScriptCache(), llave = 'wms_tok_' + S.token, MARCA = 'autoprueba-marca';
  var sello = function () { var v = null; try { v = cache.get(SESION_LLAVE_CAMBIO); } catch (e) {} return String(v || ''); };
  // Deja la sesión de prueba como la habría dejado una lectura de hace `haceMs`, con ese sello y con la marca.
  var guardar = function (haceMs, conSello) {
    var u = {};
    for (var k in S.u) u[k] = S.u[k];
    u.vistas = (S.u.vistas || []).concat([MARCA]);
    cache.put(llave, _sesionGuardada_(u, _accesoAhora_() - haceMs, conSello), AUTOPRUEBA_SESION_S);
  };
  // Lee la sesión como lo hace toda puerta, y la deja otra vez por minutos.
  var leer = function () {
    var pasos = {}, t = Date.now(), s = null, falla = '';
    try { s = _sesionLeer_(S.token, pasos); } catch (e) { falla = _autopruebaLimpio_(e); }
    var ms = Date.now() - t;
    try { var cruda = cache.get(llave); if (cruda) cache.put(llave, cruda, AUTOPRUEBA_SESION_S); } catch (e2) {}
    return { s: s, ms: ms, falla: falla, pasos: pasos, releyo: Object.prototype.hasOwnProperty.call(pasos, 'leer') };
  };
  var conMarca = function (x) { return !!(x.s && (x.s.vistas || []).indexOf(MARCA) >= 0); };
  var mediana = function (l) { var o = l.slice().sort(function (a, b) { return a - b; }); return o.length ? o[Math.floor(o.length / 2)] : 0; };

  // 1. Recién leída: seis lecturas seguidas y ninguna vuelve a la hoja.
  guardar(0, sello());
  var seguidas = [];
  for (var i = 0; i < 6; i++) seguidas.push(leer());
  var rota = seguidas.filter(function (x) { return x.falla || !x.s; })[0];
  if (rota) { R.ok(false, 'la sesión de prueba no se dejó leer' + (rota.falla ? ' → ' + rota.falla : '')); return; }
  var sinVolver = seguidas.filter(function (x) { return !x.releyo; });
  R.ok(sinVolver.length === 6, 'de 6 lecturas seguidas de la sesión, ' + sinVolver.length + ' no volvieron a la hoja de usuarios');
  R.ok(seguidas.every(conMarca), 'mientras no vuelve a la hoja, vale lo que leyó la última vez');
  R.ok(String(seguidas[0].s.id) === 'PRB1' && seguidas[0].s.moneda === false && seguidas[0].s.token === S.token, 'la sesión dice quién es (PRB1, que no ve montos)');

  // 2. Casi en el plazo todavía no; pasado el plazo, vuelve a la hoja y vale lo que dice la hoja.
  guardar((SESION_RELEER_S - 5) * 1000, sello());
  var casi = leer();
  R.ok(!casi.releyo && conMarca(casi), 'con lo leído hace ' + (SESION_RELEER_S - 5) + ' segundos todavía no vuelve a la hoja');
  guardar((SESION_RELEER_S + 1) * 1000, sello());
  var vieja = leer();
  R.ok(vieja.releyo && !!vieja.s && !conMarca(vieja), 'con lo leído hace más de ' + SESION_RELEER_S + ' segundos vuelve a la hoja de usuarios, y vale lo que dice la hoja');
  var siguiente = leer();
  R.ok(!siguiente.releyo && !!siguiente.s && !conMarca(siguiente), 'y la lectura que sigue ya no vuelve a la hoja');

  // 3. «Usuarios y roles» guarda algo: el sello se mueve y una sesión recién leída relee en su llamada siguiente.
  var antes = sello();
  guardar(0, antes);
  _sesionInvalidar_();
  var movido = sello();
  R.ok(movido !== '' && movido !== antes, 'guardar en «Usuarios y roles» mueve el sello de las sesiones');
  var trasSello = leer();
  R.ok(trasSello.releyo && !!trasSello.s && !conMarca(trasSello), 'con el sello movido, una sesión recién leída vuelve a la hoja en su llamada siguiente');

  // 4. Cuánto tarda cada camino, medido en esta misma corrida.
  var msSin = mediana(sinVolver.map(function (x) { return x.ms; })), msCon = Math.min(vieja.ms, trasSello.ms);
  var pasos = function (x) { return Object.keys(x.pasos).map(function (k) { return k + ' ' + x.pasos[k]; }).join(', '); };
  R.dato('leer la sesión: sin volver a la hoja, mediana ' + msSin + ' ms · volviendo a la hoja, ' + vieja.ms + ' y ' + trasSello.ms + ' ms (' + pasos(vieja) + ')');
  if (Math.max(msSin, msCon) >= 25) R.ok(msSin < msCon, 'leer la sesión sin volver a la hoja tarda menos que volviendo (' + msSin + ' ms contra ' + msCon + ' ms)');
  else R.dato('los dos caminos tardan menos de 25 ms: no se comparan (es el ruido del reloj)');

  // 5. Lo que no es una sesión no pasa, y una sesión cerrada tampoco.
  var raros = ['', 'no-es-un-token', new Array(80).join('x'), Utilities.getUuid()];
  R.ok(raros.every(function (t) { var r = 'x'; try { r = _sesionLeer_(t); } catch (e) { r = 'error'; } return r === null; }), 'sin token, con basura o con un token que nadie abrió, no hay sesión');
  guardar(0, sello());
  accesoCerrarSesion(S.token);
  var cerrada = leer();
  R.ok(cerrada.s === null && !cerrada.falla && !cerrada.releyo, 'con la sesión cerrada ya no hay sesión, y ni se vuelve a la hoja');
  var puerta = '';
  try { _sesion_(S.token); puerta = 'pasó'; } catch (e) { puerta = String(e && e.message || e); }
  R.ok(puerta === SESION_VENCIDA, 'y la puerta dice que la sesión venció');
  var pagina = null;
  try { pagina = accesoVerificarSesion(S.token); } catch (e) { pagina = null; }
  R.ok(!!pagina && pagina.success === false, 'y a la página, cuando pregunta, se le dice que no hay sesión');
  R.dato('no se prueba aquí: que un usuario inactivo pierde su sesión (pediría desactivar a alguien en la hoja); lo cubren las pruebas de esta PC');
}

// ── M · el buzón del Centro de mando (M2, bloque 2) ──────────────────────────────────────────────────────────────────
//
// Dirección, 07/12/2026: «dale, haz la autoprueba M». La prueba de 5 minutos del bloque 2, sin consola: el camino de una
// acción de punta a punta, con PRB1.
//   IDA     la puerta mandoAccion: lo que rechaza no deja nada; lo que entra deja su fila en WMS_Mando_Buzon (con quién
//           tiene la sesión, no con lo que diga la página) y su fila en WMS_Auditoria; y mando_buzon.json sale hacia el
//           cierre, de la capa de prueba.
//   VUELTA  en la corrida siguiente de la M: lo que contestó el cierre, escrito en la fila del buzón.
// Lo que hay que saber:
//   - PRB1 no es dueño de ningún caso: el cierre tiene que RECHAZAR su pedido. Un rechazo no cambia el caso. Si el
//     cierre lo aceptara, es MAL.
//   - Para pasar la puerta, PRB1 lleva nivel 3 SOLO en su sesión de prueba (AUTOPRUEBA_SESION_S segundos). La hoja de
//     usuarios no se toca.
//   - Que el cierre rechace el recuento pedido a quien contó la línea no se prueba aquí: pediría entrar como el dueño de
//     un caso, que es una persona. Eso lo prueba esta PC (cierre_semanal/banco_m2_buzon.py).
//   - Como mucho AUTOPRUEBA_M_TOPE acciones esperan respuesta: con la PC apagada no se acumulan filas.
// Bloque 3 (la escalera, 07/12/2026): la puerta conoce «tomar» y «devolver_plazo», y PRB1 manda además un «devolver con
// plazo nuevo» en el mismo caso. PRB1 no tiene ningún caso que haya subido: el cierre también tiene que RECHAZARLO (el caso
// no ha subido, o lo tiene otra persona). Que la escalera suba y devuelva de verdad lo prueba esta PC
// (cierre_semanal/banco_m2_escalera.py).

var AUTOPRUEBA_PROP_M = 'AUTOPRUEBA_M_ACCIONES';     // [{id, ms, accion}]: las acciones de la M que esperan la respuesta del cierre
var AUTOPRUEBA_M_TOPE = 4;                           // dos por corrida: el recuento y la devolución con plazo nuevo
var AUTOPRUEBA_M_POR_CORRIDA = 2;
var AUTOPRUEBA_M_MOTIVO = 'autoprueba M';
var AUTOPRUEBA_M_QUE = { recontar: 'el recuento que pidió PRB1', devolver_plazo: 'la devolución con plazo nuevo que mandó PRB1' };
var AUTOPRUEBA_M_NIVEL = 3;                          // el nivel con que PRB1 pasa la puerta, solo en su sesión de prueba
var AUTOPRUEBA_M_MARGEN_MS = 15 * 60000;             // una revisión del cierre de 15 minutos después ya la tuvo que ver
var AUTOPRUEBA_M_OLVIDAR_MS = 14 * 86400000;         // lo que el WMS manda al cierre: las acciones de 14 días (MANDO_BUZON_DIAS)

function _autopruebaMLeer_() {
  var l = _autopruebaJson_(PropertiesService.getScriptProperties().getProperty(AUTOPRUEBA_PROP_M));
  return Array.isArray(l) ? l.filter(function (a) { return a && typeof a === 'object' && a.id; }) : [];
}
function _autopruebaMGuardar_(l) { PropertiesService.getScriptProperties().setProperty(AUTOPRUEBA_PROP_M, JSON.stringify(l)); }
function _autopruebaHora_(ms) { return Utilities.formatDate(new Date(ms), SCRIPT_TIMEZONE, 'dd/MM HH:mm'); }

/** Las filas del buzón: { n (cuántas hay), por: { AccionID: { columna: valor } } }, de las que lee el cierre. */
function _autopruebaBuzon_() {
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_BUZON), out = { n: 0, por: {} };
  if (!h || h.getLastRow() < 2) return out;
  var ancho = Math.max(h.getLastColumn(), 1), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
  var n = Math.min(h.getLastRow() - 1, MANDO_BUZON_LEER), v = h.getRange(h.getLastRow() - n + 1, 1, n, ancho).getValues();
  out.n = h.getLastRow() - 1;
  v.forEach(function (r) {
    var f = {};
    enc.forEach(function (c, i) { f[c] = r[i]; });
    if (_mandoTxt_(f.AccionID)) out.por[_mandoTxt_(f.AccionID)] = f;
  });
  return out;
}

/** mando_buzon.json tal como lo dejó el WMS en la carpeta del Centro de mando, o null. */
function _autopruebaArchivoBuzon_() {
  var it = _mandoCarpeta_().getFilesByName(MANDO_BUZON_ARCHIVO);
  while (it.hasNext()) {
    var f = it.next(), tirado = false;
    try { tirado = f.isTrashed(); } catch (e) { tirado = false; }
    if (!tirado) return _autopruebaJson_(f.getBlob().getDataAsString());
  }
  return null;
}

/**
 * VUELTA: lo que contestó el cierre a las acciones de corridas anteriores. Devuelve cuántas contestó bien. Las que siguen
 * sin respuesta se quedan esperando; pasada una revisión del cierre que ya las tuvo que ver, es MAL.
 */
function _autopruebaMVuelta_(R) {
  var lista = _autopruebaMLeer_(), quedan = [], contestadas = 0;
  if (!lista.length) { R.dato('vuelta: no hay acciones de una corrida anterior esperando al cierre'); return 0; }
  var b = _autopruebaBuzon_(), rev = Number(_mandoEstado_().hora_ms) || 0, ahora = _accesoAhora_();
  R.dato('vuelta: la última revisión del cierre que cargó el clon es de ' + (rev ? _autopruebaHora_(rev) : '(ninguna)'));
  lista.forEach(function (a) {
    var f = b.por[a.id], cuando = _autopruebaHora_(Number(a.ms) || 0), que = AUTOPRUEBA_M_QUE[a.accion] || AUTOPRUEBA_M_QUE.recontar;
    if (!f) { R.ok(false, 'vuelta: la acción de ' + cuando + ' ya no está en WMS_Mando_Buzon (el buzón solo agrega filas)'); return; }
    var est = _mandoTxt_(f.Estado), mot = _mandoTxt_(f.Motivo), dec = _mandoTxt_(f.Decidida);
    if (est === 'rechazada') {
      if (R.ok(mot !== '' && dec !== '', 'vuelta: el cierre rechazó ' + que + ' el ' + cuando + ' y lo contestó en su fila del buzón («' +
                 mot.substring(0, 70) + '»' + (dec ? ', decidido ' + dec : ', sin la hora') + ')')) contestadas++;
      return;
    }
    if (est === 'aceptada') { R.ok(false, 'vuelta: el cierre ACEPTÓ ' + que + ' el ' + cuando + ', y PRB1 no es dueño de ningún caso ni tiene uno que haya subido'); return; }
    if (ahora - (Number(a.ms) || 0) > AUTOPRUEBA_M_OLVIDAR_MS) { R.ok(false, 'vuelta: la acción de ' + cuando + ' pasó 14 días sin respuesta del cierre: se deja de esperar'); return; }
    quedan.push(a);
    if (rev > (Number(a.ms) || 0) + AUTOPRUEBA_M_MARGEN_MS) {
      R.ok(false, 'vuelta: el clon ya cargó la revisión de ' + _autopruebaHora_(rev) + ' y la acción de ' + cuando + ' sigue ' + (est ? '«' + est + '»' : 'sin respuesta'));
    } else {
      R.nada('vuelta: la acción de ' + cuando + ' espera la próxima vuelta del cierre' + (est ? ' (dice «' + est + '»)' : ''));
    }
  });
  _autopruebaMGuardar_(quedan);
  return contestadas;
}

/**
 * M2, pieza 4.2 (08/12/2026): lo que le llega a PRB1 (nivel 3 solo en su sesión de prueba) al abrir su portada. El plan:
 * «la autoprueba M comprueba que a PRB1 no le llega ninguna acción y que a nadie de nivel 1 a 3 le llega un monto».
 * PRB1 no es dueño de nada. Además: cada caso dice su dueño y su paso; lo que pueden hacer los demás no sale; y lo que
 * PRB1 mandó en 14 días le vuelve con lo que contestó el cierre, y solo eso.
 */
function _autopruebaMGuia_(R, S, edificio) {
  var g = null;
  try { g = _autopruebaLlamar_(S, 'mandoGuia', ['encargado', edificio]); } catch (e) { g = { ok: false, error: _autopruebaLimpio_(e) }; }
  if (!R.ok(!!g && g.ok === true && !!g.guia && Array.isArray(g.guia.casos),
            'PRB1 (nivel 3) abre su portada del ' + edificio + (g && g.ok ? '' : ' → ' + ((g && (g.error || g.motivo)) || 'no contestó')))) return;
  var cs = g.guia.casos, texto = JSON.stringify(g);
  // Lo de los demás, contado en la hoja: si la revisión cargada no trae quién puede qué, «ninguna acción» no prueba nada.
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_CASOS), enc = h ? h.getRange(1, 1, 1, Math.max(h.getLastColumn(), 1)).getValues()[0].map(String) : [];
  var deOtros = 0, mios = {};
  cs.forEach(function (c) { mios[c.id] = true; });
  if (enc.indexOf('M2Puede') >= 0) _mandoLeerCasos_().forEach(function (c) { if (mios[c.id] && Object.keys(c.m2_puede || {}).length) deOtros++; });
  if (!deOtros) {
    R.nada('la revisión que cargó el clon no trae quién puede qué en esos casos' + (enc.indexOf('M2Puede') < 0 ? ' (la hoja de casos todavía no tiene las columnas de la 4.2: ' +
           'el clon no ha cargado una revisión desde la subida)' : '') + ': «ninguna acción para PRB1» no se prueba esta vez');
  } else {
    var conAccion = cs.filter(function (c) { return !Array.isArray(c.puede) || c.puede.length > 0; });
    R.ok(!conAccion.length, 'a PRB1 no le llega ninguna acción en los ' + cs.length + ' casos de su portada (no es dueño de nada; otras personas tienen acciones en ' +
         deOtros + ' de ellos)' + (conAccion.length ? ': el ' + conAccion[0].id + ' trae ' + JSON.stringify(conAccion[0].puede) : ''));
    var conPaso = cs.filter(function (c) { return 'dueno' in c && !!c.m2_paso; }).length;
    R.ok(conPaso > 0, 'cada caso dice su dueño y su paso (' + conPaso + ' de ' + cs.length + ' con su paso en la escalera)');
  }
  R.ok(texto.indexOf('m2_puede') < 0 && texto.indexOf('m2_contaron') < 0 && cs.every(function (c) { return !('contaron' in c); }),
       'ni lo que pueden hacer los demás, ni quién contó');
  var dinero = _autopruebaDinero_(g, 'portada');
  R.ok(!dinero, 'al nivel 3 no le llega ningún monto' + (dinero ? ' (trae ' + dinero + ')' : ''));
  if (!R.ok(Array.isArray(g.mias), 'le llega lo que mandó en ' + MANDO_BUZON_DIAS + ' días')) return;
  var b = _autopruebaBuzon_(), esperadas = {}, n = 0;
  var desde = Utilities.formatDate(new Date(_accesoAhora_() - MANDO_BUZON_DIAS * 86400000), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  Object.keys(b.por).forEach(function (id) {
    var f = b.por[id], t = f.Fecha instanceof Date ? Utilities.formatDate(f.Fecha, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss') : _mandoTxt_(f.Fecha).substring(0, 19);
    if (_mandoId_(f.UsuarioID) === 'PRB1' && t >= desde) { esperadas[id] = _mandoTxt_(f.Estado); n++; }
  });
  var malas = g.mias.filter(function (a) { return !Object.prototype.hasOwnProperty.call(esperadas, a.id) || esperadas[a.id] !== a.estado; });
  var no = g.mias.filter(function (a) { return a.estado === 'rechazada'; }).length, env = g.mias.filter(function (a) { return !a.estado; }).length;
  R.ok(g.mias.length === Math.min(n, MANDO_MIAS_TOPE) && !malas.length,
       'son sus ' + n + ' acciones del buzón con lo que contestó el cierre (' + no + ' «No entró», ' + env + ' «Enviado»), y ninguna de otra persona' +
       (malas.length ? ': la ' + malas[0].id + ' no cuadra' : ''));
}

/** La primera llave o texto con dinero dentro de un objeto (la misma lista que la red de seguridad del Centro de mando), o ''. */
function _autopruebaDinero_(o, ruta) {
  var RE = /(^|_)(monto|montos|rd|tope|topes|dinero|perdida|naturaleza|faltantes|sobrantes|meses)(_|$)|por_cerrar/i;
  if (typeof o === 'string') return /RD\$/i.test(o) ? ruta : '';
  if (!o || typeof o !== 'object') return '';
  var ks = Object.keys(o);
  for (var i = 0; i < ks.length; i++) {
    var r = ruta + '.' + ks[i];
    if (!Array.isArray(o) && RE.test(ks[i])) return r;
    var x = _autopruebaDinero_(o[ks[i]], r);
    if (x) return x;
  }
  return '';
}

function _autopruebaM_(R) {
  var contestadas = _autopruebaMVuelta_(R);
  var d0 = { caso: 'AUTOPRUEBA', accion: 'recontar', datos: { persona: 'PRB2' } };
  var filas0 = _autopruebaBuzon_().n, pend0 = _mandoSalidaEstado_(MANDO_PROP_BUZON).pendiente;
  R.ok(_autopruebaError_(function () { mandoAccion('no-es-un-token', d0); }) === SESION_VENCIDA, 'sin sesión, la puerta del buzón dice que la sesión venció');
  var S = _autopruebaEntrar_('PRB1'), nivel = Number(S.u.nivel) || 0;
  if (_mandoEsAdmin_(S.u) || (nivel >= 3 && nivel <= 6)) R.dato('PRB1 ya tiene nivel ' + nivel + ' en la hoja: no se prueba el «sin permiso»');
  else {
    R.ok(_autopruebaError_(function () { _autopruebaLlamar_(S, 'mandoAccion', [d0]); }) === SESION_SIN_PERMISO,
         'PRB1 tal como está en la hoja (nivel ' + nivel + ') no tiene portada: la puerta dice «' + SESION_SIN_PERMISO + '»');
    var g0 = null;
    try { g0 = _autopruebaLlamar_(S, 'mandoGuia', ['encargado']); } catch (e) { g0 = null; }
    R.ok(!!g0 && g0.ok === false && !g0.guia && !g0.mias, 'y con ese nivel tampoco le llega una portada: ni casos, ni acciones, ni montos');
  }
  var u = {};
  for (var k in S.u) u[k] = S.u[k];
  u.nivel = AUTOPRUEBA_M_NIVEL;
  S.u = u;
  R.dato('PRB1 sigue con nivel ' + AUTOPRUEBA_M_NIVEL + ' solo en su sesión de prueba (' + AUTOPRUEBA_SESION_S + ' segundos): la hoja de usuarios no se toca');

  var mios = _mandoEdificios_(S.u.almacenes), casos = _mandoLeerCasos_();
  var caso = casos.filter(function (c) { return mios.indexOf(c.edificio) >= 0 && !c.m2_estado && !c.en_espera_de; })[0];
  var ajeno = casos.filter(function (c) { return c.edificio && mios.indexOf(c.edificio) < 0; })[0];
  if (!caso) { R.nada('no hay en la última revisión un caso abierto de los almacenes de PRB1 (' + mios.join(', ') + '): la ida no se prueba'); return; }
  var llamar = function (d) {
    var r = null;
    try { r = _autopruebaLlamar_(S, 'mandoAccion', [d]); } catch (e) { r = { ok: false, error: 'se cayó: ' + _autopruebaLimpio_(e) }; }
    return r || {};
  };
  var no = function (d, como) { var r = llamar(d); return r.ok === false && como.test(String(r.error || '')); };
  R.ok(no({ caso: caso.id, accion: 'borrar_todo' }, /^No conozco esa acción\.$/), 'una acción que no existe no entra');
  R.ok(no({ caso: caso.id, accion: 'recontar', datos: {} }, /^Falta a quién se le pide el recuento\.$/), 'un recuento sin a quién no entra');
  R.ok(no({ caso: 'AUTOPRUEBA-NO-EXISTE', accion: 'recontar', datos: { persona: 'PRB2' } }, /no está en la última revisión/), 'un caso que no está en la última revisión no entra');
  if (ajeno) R.ok(no({ caso: ajeno.id, accion: 'recontar', datos: { persona: 'PRB2' } }, /no es de tus almacenes/), 'un caso de otro almacén (el ' + ajeno.edificio + ') no entra');
  else R.dato('no hay en la última revisión un caso de otro almacén: «no es de tus almacenes» no se prueba esta vez');
  R.ok(no({ caso: caso.id, accion: 'devolver_plazo', datos: {} }, /^Falta el motivo\.$/), 'devolver con plazo nuevo sin motivo no entra (la puerta ya conoce las acciones de la escalera)');
  R.ok(no({ caso: 'AUTOPRUEBA-NO-EXISTE', accion: 'tomar' }, /no está en la última revisión/), '«tomarlo» un caso que no está en la última revisión no entra');
  R.ok(_autopruebaBuzon_().n === filas0 && _mandoSalidaEstado_(MANDO_PROP_BUZON).pendiente === pend0, 'nada de lo rechazado dejó fila en el buzón ni quedó por salir hacia el cierre');
  _autopruebaMGuia_(R, S, caso.edificio);

  var esperan = _autopruebaMLeer_();
  if (esperan.length + AUTOPRUEBA_M_POR_CORRIDA > AUTOPRUEBA_M_TOPE) {
    R.nada('ya hay ' + esperan.length + ' acciones de la M esperando al cierre (¿la PC está apagada?): no se mandan más hasta que contesten');
    return;
  }
  var filas1 = _autopruebaBuzon_().n, aud1 = _autopruebaAuditoriaFilas_(), pend1 = _mandoSalidaEstado_(MANDO_PROP_BUZON).pendiente;
  // La página manda además un usuario y un dato que un recuento no lleva: ninguno de los dos cuenta.
  var r = llamar({ caso: caso.id, accion: 'recontar', usuario: '1', datos: { persona: 'PRB2', usuario: '1', causa: 'no va' } });
  if (!R.ok(r.ok === true && /^Recibido\./.test(String(r.texto || '')) && !!r.id,
            'PRB1 pide un recuento a PRB2 en un caso del ' + caso.edificio + ' y la puerta dice «Recibido»' + (r.ok ? '' : ' → ' + _autopruebaLimpio_(r.error)))) return;
  var b = _autopruebaBuzon_(), f = b.por[r.id] || {};
  R.ok(b.n === filas1 + 1, 'una fila nueva en WMS_Mando_Buzon');
  R.ok(_mandoTxt_(f.UsuarioID) === 'PRB1' && _mandoTxt_(f.CasoID) === caso.id && _mandoTxt_(f.Accion) === 'recontar',
       'la fila dice quién (PRB1, el de la sesión, aunque la página diga otro), el caso y la acción');
  R.ok(_mandoTxt_(f.Datos) === JSON.stringify({ persona: 'PRB2' }), 'y solo el dato que lleva un recuento (a quién); lo demás que mandó la página, no');
  R.ok(!_mandoTxt_(f.Estado) && !_mandoTxt_(f.Motivo) && !_mandoTxt_(f.Decidida), 'sin respuesta todavía: esa la escribe la carga de lo que publica el cierre');
  var aud = [], sh = getWmsSheet_().getSheetByName(AUDITORIA_HOJA), ult = sh ? sh.getLastRow() : 0;
  if (sh && ult > aud1) aud = sh.getRange(Math.max(2, aud1 + 1), 1, ult - Math.max(2, aud1 + 1) + 1, AUDITORIA_COLUMNAS.length).getValues()
    .filter(function (x) { return String(x[2]) === 'mando_accion' && String(x[7]).trim() === r.id; });
  R.ok(aud.length === 1 && String(aud[0][1]).trim() === 'PRB1' && String(aud[0][9]).trim() === caso.id, 'su fila en WMS_Auditoria: quién, el número de la acción y el caso');
  R.ok(_mandoSalidaEstado_(MANDO_PROP_BUZON).pendiente === pend1 + 1, 'y queda anotada para salir hacia el cierre');
  var nuevas = [{ id: r.id, ms: _accesoAhora_(), accion: 'recontar' }];
  // La escalera (bloque 3): en el mismo caso, «devolver con plazo nuevo» con su motivo y un dato que no lleva.
  var r2 = llamar({ caso: caso.id, accion: 'devolver_plazo', datos: { motivo: AUTOPRUEBA_M_MOTIVO, persona: 'PRB3' } });
  if (R.ok(r2.ok === true && /^Recibido\./.test(String(r2.texto || '')) && !!r2.id,
           'PRB1 devuelve con plazo nuevo el mismo caso y la puerta dice «Recibido»' + (r2.ok ? '' : ' → ' + _autopruebaLimpio_(r2.error)))) {
    var f2 = _autopruebaBuzon_().por[r2.id] || {};
    R.ok(_mandoTxt_(f2.UsuarioID) === 'PRB1' && _mandoTxt_(f2.Accion) === 'devolver_plazo' && _mandoTxt_(f2.Datos) === JSON.stringify({ motivo: AUTOPRUEBA_M_MOTIVO }),
         'su fila dice PRB1, «devolver_plazo» y solo el motivo');
    nuevas.push({ id: r2.id, ms: _accesoAhora_(), accion: 'devolver_plazo' });
  }
  _autopruebaMGuardar_(_autopruebaMLeer_().concat(nuevas));

  var s = _mandoBuzonSacar_(false);
  R.ok(s.ok && s.nuevo, 'mando_buzon.json sale hacia el cierre' + (s.ok ? ' (' + s.filas + ' acciones de los últimos ' + MANDO_BUZON_DIAS + ' días)' : ' → ' + _autopruebaLimpio_(s.texto)));
  var arch = null;
  try { arch = _autopruebaArchivoBuzon_(); } catch (e) { arch = null; }
  var fila = (arch && Array.isArray(arch.filas)) ? arch.filas.filter(function (x) { return x && x.id === r.id; })[0] : null;
  R.ok(!!arch && arch.formato === MANDO_BUZON_FORMATO && arch.origen === 'prueba', 'el archivo es de la capa de prueba (origen «prueba»: en el clon nada cuenta como original)');
  R.ok(!!fila && fila.usuario === 'PRB1' && fila.caso === caso.id && fila.accion === 'recontar' && !!fila.datos && fila.datos.persona === 'PRB2',
       'y trae la acción de PRB1 como la lee el cierre');
  if (nuevas.length > 1) {
    var fila2 = (arch && Array.isArray(arch.filas)) ? arch.filas.filter(function (x) { return x && x.id === nuevas[1].id; })[0] : null;
    R.ok(!!fila2 && fila2.accion === 'devolver_plazo' && !!fila2.datos && fila2.datos.motivo === AUTOPRUEBA_M_MOTIVO, 'y la devolución con plazo nuevo, con su motivo');
  }
  R.ok(_mandoSalidaEstado_(MANDO_PROP_BUZON).enviado >= pend1 + 1, 'y la deja como salida');
  if (!contestadas) R.nada('la respuesta del cierre a esta acción se ve en la próxima corrida de la M, después de la próxima vuelta del cierre (node pruebas_wms/autoprueba.js pedir M)');
  _autopruebaSalir_(S);
}

// ── El freno de lo pesado contra el SIC ──────────────────────────────────────────────────────────────────────────────

/** El freno que haya puesto (un texto que dice por qué), o ''. */
function _autopruebaFrenoPuesto_() {
  var v = null;
  try { v = CacheService.getScriptCache().get(AUTOPRUEBA_CACHE_FRENO); } catch (e) { v = null; }
  return v ? String(v) : '';
}

/** Pone el freno por 15 minutos (con su porqué) o lo quita (sin texto). */
function _autopruebaFrenar_(texto) {
  try {
    var c = CacheService.getScriptCache();
    if (texto) c.put(AUTOPRUEBA_CACHE_FRENO, String(texto), AUTOPRUEBA_FRENO_S); else c.remove(AUTOPRUEBA_CACHE_FRENO);
  } catch (e) { /* sin caché no hay freno: la prueba sigue con su tope de tiempo */ }
}

/** ¿Ese error es del servicio del SIC (no contesta, se cae, tarda de más) y no del WMS? Un error de SQL es del WMS. */
function _autopruebaEsDelServicio_(mensaje) {
  return /\[WS-HTTP-(502|503|504|52\d)\]|\bTimeout\b|timed out|tiempo de espera|Address unavailable|DNS error/i.test(String(mensaje || ''));
}

/**
 * Una llamada pesada al SIC, con el freno. Antes de llamar deja dicho que hay una llamada en curso: si la vuelta muere
 * ahí, la siguiente lo sabe y no vuelve a pedir. Si la llamada pasa de `tope` milisegundos, o el servicio del SIC no
 * contesta, deja el freno puesto. Devuelve { r, ms } o { falla, ms }, y `freno` (el porqué) si quedó puesto.
 */
function _autopruebaPesada_(hacer, tope) {
  var t = Date.now(), out = {}, cruda = '';
  _autopruebaFrenar_('una llamada al SIC no terminó');
  try { out.r = hacer() || {}; } catch (e) { out.falla = _autopruebaLimpio_(e); cruda = String((e && e.message) || e); }
  out.ms = Date.now() - t;
  if (out.ms > tope) out.freno = 'una llamada al SIC tardó ' + Math.round(out.ms / 1000) + ' s';
  else if (out.falla && _autopruebaEsDelServicio_(cruda)) out.freno = 'el servicio del SIC no contestó';
  _autopruebaFrenar_(out.freno || '');
  return out;
}

// ── El reingreso: PRB3 desactivado un minuto ─────────────────────────────────────────────────────────────────────────

/**
 * Activa o desactiva a PRB3 en WMS_Usuarios (solo su celda «Activo»), lo anota en WMS_Auditoria y hace que todas las
 * sesiones relean. Al desactivar deja dicho cuándo fue y qué valor tenía, para poder reactivarlo si algo se cae.
 */
function _autopruebaReingresoPoner_(activo, motivo) {
  if (!_autopruebaEsElClon_()) throw new Error(AUTOPRUEBA_NO_ES_EL_CLON);
  var id = AUTOPRUEBA_REINGRESO, props = PropertiesService.getScriptProperties();
  var sh = getWmsSheet_().getSheetByName(SHEET_USUARIOS);
  if (!sh || sh.getLastRow() < 2) throw new Error('No está la hoja de usuarios.');
  var cab = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(function (h) { return String(h).toUpperCase().trim(); });
  var col = cab.indexOf('ACTIVO') + 1;
  if (col < 1) throw new Error('WMS_Usuarios no tiene la columna Activo.');
  var ids = sh.getRange(2, 1, sh.getLastRow() - 1, 1).getValues(), fila = 0;
  for (var i = 0; i < ids.length; i++) { if (String(ids[i][0]).toUpperCase().trim() === id) { fila = i + 2; break; } }
  if (!fila) throw new Error('Falta el usuario de prueba ' + id + ' en WMS_Usuarios del clon.');
  var guardado = _autopruebaJson_(props.getProperty(AUTOPRUEBA_PROP_REINGRESO));
  _conCandado_(function () {
    if (String(sh.getRange(fila, 1).getValue()).toUpperCase().trim() !== id) throw new Error('La fila de ' + id + ' se movió: no se toca.');
    var celda = sh.getRange(fila, col), antes = celda.getValue();
    if (!activo) {
      if (!_accesoActivo_(antes)) return { success: true };                  // ya estaba desactivado: no se pisa lo guardado
      props.setProperty(AUTOPRUEBA_PROP_REINGRESO, JSON.stringify({ ms: Date.now(), antes: antes === true ? true : String(antes) }));
      celda.setValue(false);
    } else {
      celda.setValue(guardado && guardado.antes !== undefined && _accesoActivo_(guardado.antes) ? guardado.antes : true);
      props.deleteProperty(AUTOPRUEBA_PROP_REINGRESO);
    }
    _auditar_(AUTOPRUEBA_MARCA, 'autoprueba_reingreso', { detalleId: id, campo: 'Activo', antes: String(antes), despues: String(celda.getValue()), motivo: String(motivo || '') });
    return { success: true };
  });
  _sesionInvalidar_();
}

/** En cada vuelta del reloj: si PRB3 quedó desactivado más tiempo del que debía, se reactiva. En vacío no abre ninguna hoja. */
function _autopruebaReingresoVigilar_(props) {
  var g = null;
  try { g = _autopruebaJson_(props.getProperty(AUTOPRUEBA_PROP_REINGRESO)); } catch (e) { g = null; }
  if (!g || !Number(g.ms) || Date.now() - Number(g.ms) < AUTOPRUEBA_REINGRESO_MS + 30000) return false;
  try { _autopruebaReingresoPoner_(true, 'la vuelta de la autoprueba: el menú no lo reactivó'); return true; } catch (e2) { return false; }
}

/**
 * Menú del libro del clon → «Reingreso: vencer la sesión de PRB3 un minuto» (dirección, 01/12/2026). Desactiva a PRB3,
 * espera un minuto y lo vuelve a activar. En ese minuto, la pantalla de PRB3 pierde su sesión en la llamada siguiente y
 * se ve el reingreso: «Tu sesión venció», el usuario fijo, lo pendiente en orden y «No soy esa persona».
 */
function autopruebaVencerPRB3() {
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  var ui = SpreadsheetApp.getUi();
  if (!_autopruebaEsElClon_()) { ui.alert(AUTOPRUEBA_NO_ES_EL_CLON); return; }
  var r = ui.alert('Probar el reingreso',
    AUTOPRUEBA_REINGRESO + ' se desactiva un minuto, para que su sesión venza, y después se vuelve a activar solo.\n\n' +
    '1. Antes de empezar: entra al WMS del clon como ' + AUTOPRUEBA_REINGRESO + ', en otra pestaña.\n' +
    '2. En ese minuto: pulsa «Mis Tareas» en el WMS. Debe salir «Tu sesión venció».\n' +
    '3. Espera a que aquí diga que volvió a estar activo, y entonces escribe su clave en el WMS.\n\n¿Empezar?', ui.ButtonSet.YES_NO);
  if (r !== ui.Button.YES) return;
  var texto;
  try {
    _autopruebaReingresoPoner_(false, 'menú del reingreso');
    try { Utilities.sleep(AUTOPRUEBA_REINGRESO_MS); } finally { _autopruebaReingresoPoner_(true, 'menú del reingreso'); }
    texto = AUTOPRUEBA_REINGRESO + ' volvió a estar activo. Ya puedes escribir su clave en el WMS.';
  } catch (e) {
    texto = 'No se pudo: ' + e.message + '\n\nSi ' + AUTOPRUEBA_REINGRESO + ' quedó desactivado, la autoprueba lo vuelve a activar en su vuelta siguiente (5 minutos).';
  }
  ui.alert('Probar el reingreso', texto, ui.ButtonSet.OK);
}

// ── M2, pieza 4.5: la decisión de política, como PRB2 ───────────────────────────────────────────────────────────────
//
// Quien opera, 08/12/2026 (respuesta 3, «b»): «En el clon, PRB1 a PRB3 también pueden registrar la decisión, como en la
// puerta de 4.3. La prueba quien opera con una de ellas, eligiendo b.» PRB2 no tiene clave: entra como entra la
// autoprueba (_autopruebaEntrar_), solo en el clon y solo desde el menú del libro, y pasa por las mismas puertas que la
// página (mandoPoliticas y mandoPolitica). La fila del buzón es la misma: el cierre la decide en su vuelta siguiente, en la
// capa de prueba. No hace nada sin el «Sí» de quien la corre.

var AUTOPRUEBA_POLITICA_QUIEN = 'PRB2';

/** Pública porque el menú la busca por su nombre. Solo corre desde el menú del libro, y solo en el clon. */
function autopruebaPoliticaB() {
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  var ui = SpreadsheetApp.getUi(), titulo = 'Política: registrar «b» como ' + AUTOPRUEBA_POLITICA_QUIEN;
  if (!_autopruebaEsElClon_()) { ui.alert(AUTOPRUEBA_NO_ES_EL_CLON); return; }
  var texto = '', S = null;
  try {
    S = _autopruebaEntrar_(AUTOPRUEBA_POLITICA_QUIEN);
    var P = _autopruebaLlamar_(S, 'mandoPoliticas', []), g = P && P.politica && (P.politica.esperan || [])[0];
    if (!g) texto = 'Nada espera una decisión de política en la última revisión cargada del clon.';
    else if (ui.alert(titulo, '¿Registrar «b» para los ' + g.casos + ' casos de «' + g.nombre + '», como ' + AUTOPRUEBA_POLITICA_QUIEN + '?\n\n' +
        'Van a su dueño con 7 días hábiles desde la decisión. Es una decisión de verdad en la capa de prueba del clon: el original no se toca.',
        ui.ButtonSet.YES_NO) === ui.Button.YES) {
      var r = _autopruebaLlamar_(S, 'mandoPolitica', [{ grupo: g.grupo, opcion: 'b', texto: 'Prueba de la 152: que los vea su dueño (registrada como ' + AUTOPRUEBA_POLITICA_QUIEN + ').' }]);
      texto = r && r.ok ? r.texto + '\n\nSe ve en Centro de mando → Repartir → «Tanda y política».' : 'No entró: ' + ((r && r.error) || 'sin respuesta') + '.';
    }
  } catch (e) {
    texto = 'No se pudo: ' + _autopruebaLimpio_(e);
  } finally {
    if (S) _autopruebaSalir_(S);
    _autopruebaBarrer_();
  }
  if (texto) ui.alert(titulo, texto, ui.ButtonSet.OK);
}

// ── M2, pieza 4.6 (09/12/2026): la prueba de 5 minutos de la 153 ───────────────────────────────────
//
// Plan: planificacion/centro-de-mando/m2-bloque4-plan.md, «4.6». Para pedir un recuento desde un caso hace falta ser su
// dueño. Por un rato, PRB1 queda como dueño de Inventario del 101 en «Quién responde» de este libro (lo aprobó la dirección
// el 07/12 para el punta a punta). La MISMA opción del menú lo quita y deja el dueño que había, que se guarda en una
// propiedad mientras tanto. Cada cambio pasa por la escritura de «Quién responde» (_mandoTablaEscribir_, con su candado),
// deja su fila en WMS_Auditoria y sale hacia el cierre como cualquier cambio de la tabla. Solo en el clon, y con el «Sí» de
// quien la corre.

var AUTOPRUEBA_DUENO_PROP = 'AUTOPRUEBA_DUENO_PREVIO';      // {dueno}: el que había antes de PRB1
var AUTOPRUEBA_DUENO = { tabla: 'areas', llave: { Area: 'Inventario', AlmacenID: '101' }, campo: 'Dueno', usuario: 'PRB1' };

/** Pública porque el menú la busca por su nombre. Solo corre desde el menú del libro, y solo en el clon. */
function autopruebaDuenoPRB1() {
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  var ui = SpreadsheetApp.getUi(), titulo = 'Recuento: ' + AUTOPRUEBA_DUENO.usuario + ' dueño de Inventario del 101';
  if (!_autopruebaEsElClon_()) { ui.alert(AUTOPRUEBA_NO_ES_EL_CLON); return; }
  var props = PropertiesService.getScriptProperties(), guardado = props.getProperty(AUTOPRUEBA_DUENO_PROP);
  var pregunta = guardado === null
    ? '¿Poner a ' + AUTOPRUEBA_DUENO.usuario + ' como dueño de Inventario del 101 en «Quién responde» del clon?\n\n' +
      'Es para la prueba de 5 minutos de la 153: como ' + AUTOPRUEBA_DUENO.usuario + ', «Pedir recuento» en un caso de conteo del 101. ' +
      'El dueño de ahora se guarda; esta misma opción lo devuelve.'
    : '¿Quitar a ' + AUTOPRUEBA_DUENO.usuario + ' y devolver el dueño de antes de la prueba?';
  if (ui.alert(titulo, pregunta, ui.ButtonSet.YES_NO) !== ui.Button.YES) return;
  var texto;
  try { texto = _autopruebaDuenoCambiar_(guardado); } catch (e) { texto = 'No se pudo: ' + _autopruebaLimpio_(e); }
  ui.alert(titulo, texto, ui.ButtonSet.OK);
}

/** Pone a PRB1 (guardado === null) o devuelve el dueño guardado. Devuelve el texto para quien la corrió. */
function _autopruebaDuenoCambiar_(guardado) {
  if (!_autopruebaEsElClon_()) throw new Error(AUTOPRUEBA_NO_ES_EL_CLON);
  var props = PropertiesService.getScriptProperties(), poner = guardado === null;
  var antes = poner ? '' : String((_autopruebaJson_(guardado) || {}).dueno || '');
  var r = _conCandado_(function () {
    var v = { tabla: AUTOPRUEBA_DUENO.tabla, llave: AUTOPRUEBA_DUENO.llave, campo: AUTOPRUEBA_DUENO.campo, valor: poner ? AUTOPRUEBA_DUENO.usuario : antes };
    var c = _mandoTablaEscribir_(v);
    if (c.error) return { success: false, msg: c.error };
    if (poner) props.setProperty(AUTOPRUEBA_DUENO_PROP, JSON.stringify({ dueno: c.igual ? AUTOPRUEBA_DUENO.usuario : c.antes }));
    else props.deleteProperty(AUTOPRUEBA_DUENO_PROP);
    if (!c.igual) {
      _auditar_(AUTOPRUEBA_MARCA, MANDO_TABLAS.areas.accion, { campo: _mandoCambioTexto_(v), antes: c.antes, despues: c.despues,
        motivo: 'Prueba de 5 minutos de la 153, desde el menú del libro' });
      _mandoWmsPendiente_();
    }
    return { success: true, antes: c.igual ? v.valor : c.antes, despues: v.valor };
  });
  if (!r || !r.success) throw new Error((r && r.msg) || CANDADO_OCUPADO);
  return poner
    ? AUTOPRUEBA_DUENO.usuario + ' es dueño de Inventario del 101 (antes: ' + (r.antes || 'nadie') + ').\n\nEn la revisión siguiente (hasta 30 minutos) sus casos del 101 ' +
      'le muestran «Pedir recuento». Al terminar, corre esta misma opción para devolverlo.'
    : 'Listo: el dueño de Inventario del 101 vuelve a ser ' + (r.despues || 'nadie') + '.';
}

// ── El correo del clon no sale ───────────────────────────────────────────────────────────────────────────────────────
//
// Dirección, 01/12/2026: «Correos de aviso en el clon: no se mandan a nadie. Se anotan (para quién y asunto) donde la
// autoprueba los pueda comprobar. Nadie tiene que vaciar nada.» Cada conteo que se creaba, se imprimía o se cerraba en el
// clon mandaba correo a las direcciones de aviso copiadas del original (16 para un almacén).
//
// Al cargarse este archivo (en cada ejecución) el envío de correo queda detrás de una puerta:
//   - en el clon, un aviso no sale: se anota en WMS_Auditoria (acción «correo_no_enviado»): el asunto, y para quién, con
//     el número de usuario de cada dirección (las personas van por su número) o la dirección tapada si no es de un usuario;
//   - el código de acceso que una persona pide para entrar sale SOLO si va a la dirección de quien prueba (la propiedad
//     ACCESO_CORREO_PRUEBA). A cualquier otra dirección no sale y se anota como los avisos (dirección, 02/12/2026);
//   - fuera del clon (si este archivo viajara por error al original), el correo sale como siempre.

var CORREO_CLON_ACCION = 'correo_no_enviado';
var _CORREO_CLON_ = { puesto: false, puerta: null, real: null, anotados: [] };

(function () {
  try {
    if (typeof MailApp === 'undefined' || !MailApp || typeof MailApp.sendEmail !== 'function') return;
    var real = MailApp.sendEmail;
    var puerta = function () { return _correoClonPuerta_(real, arguments); };
    MailApp.sendEmail = puerta;
    _CORREO_CLON_.real = real;
    _CORREO_CLON_.puerta = puerta;
    _CORREO_CLON_.puesto = (MailApp.sendEmail === puerta);
  } catch (e) { _CORREO_CLON_.puesto = false; }
})();

/** ¿Esa llamada viene del acceso (el código para entrar)? Se mira en la pila: el archivo Auth. */
function _correoClonEsDelAcceso_(pila) {
  return /\bAuth(\.js)?:\d+/.test(String(pila || ''));
}

/** De los argumentos de MailApp.sendEmail (las dos formas de llamarla): { para: [direcciones], asunto }. */
function _correoClonLeer_(args) {
  var a = args[0], o = (a && typeof a === 'object') ? a : { to: a, subject: args[1], cc: (args[3] || {}).cc, bcc: (args[3] || {}).bcc };
  var lista = function (v) { return String(v == null ? '' : v).split(/[,;]/).map(function (x) { return x.trim().toLowerCase(); }).filter(Boolean); };
  var para = lista(o.to).concat(lista(o.cc)).concat(lista(o.bcc)).filter(function (d, i, l) { return l.indexOf(d) === i; });
  return { para: para, asunto: String(o.subject == null ? '' : o.subject) };
}

/**
 * ¿Ese correo sale de verdad? Fuera del clon, siempre. En el clon, solo el código de acceso que va, entero, a la dirección
 * de quien prueba. Dirección, 02/12/2026: «sale solo si va a la dirección de quien prueba. Si fuera a cualquier otra
 * dirección, no sale y se anota como los avisos.»
 */
function _correoClonSale_(esClon, delAcceso, para, deQuienPrueba) {
  if (!esClon) return true;
  var prueba = String(deQuienPrueba == null ? '' : deQuienPrueba).trim().toLowerCase();
  return delAcceso === true && prueba !== '' && Array.isArray(para) && para.length === 1 && para[0] === prueba;
}

function _correoClonPuerta_(real, args) {
  var esClon = false, pila = '', prueba = '';
  try { esClon = _autopruebaEsElClon_(); } catch (e) { esClon = false; }
  if (!esClon) return real.apply(MailApp, args);
  try { pila = String(new Error().stack || ''); } catch (e1) { pila = ''; }
  var m = _correoClonLeer_(args), delAcceso = _correoClonEsDelAcceso_(pila);
  if (delAcceso) { try { prueba = String(PropertiesService.getScriptProperties().getProperty('ACCESO_CORREO_PRUEBA') || ''); } catch (e3) { prueba = ''; } }
  if (_correoClonSale_(true, delAcceso, m.para, prueba)) return real.apply(MailApp, args);
  _CORREO_CLON_.anotados.push({ para: m.para.length, asunto: m.asunto });
  try { _correoClonAnotar_(m); } catch (e2) { /* que no se pueda anotar no es motivo para mandarlo */ }
  return undefined;
}

/** Deja el correo que no salió en WMS_Auditoria: el asunto, y para quién, por número de usuario. */
function _correoClonAnotar_(m) {
  var porCorreo = {};
  try {
    var L = _sesionLibro_(), col = L ? L.col('EmailNotificacion') : -1;
    if (L && col >= 0) {
      for (var i = 1; i < L.data.length; i++) {
        String(L.data[i][col] == null ? '' : L.data[i][col]).split(/[,;]/).forEach(function (d) {
          d = d.trim().toLowerCase();
          if (d && !porCorreo[d]) porCorreo[d] = String(L.data[i][0]).trim();
        });
      }
    }
  } catch (e) { porCorreo = {}; }
  var quien = m.para.map(function (d) { return porCorreo[d] ? 'u' + porCorreo[d] : d.replace(/^(.{0,2})[^@]*(@.*)?$/, '$1…$2'); });
  quien = quien.filter(function (q, i, l) { return l.indexOf(q) === i; });
  _conCandado_(function () {
    _auditar_('CLON', CORREO_CLON_ACCION, { campo: 'para ' + m.para.length, antes: '', despues: m.asunto.substring(0, 200),
                                            motivo: (quien.join(', ') || 'nadie').substring(0, 400) });
    return { success: true };
  });
}
