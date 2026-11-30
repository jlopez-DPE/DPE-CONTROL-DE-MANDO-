/**
 * ============================================================================
 * WMS UNIFIED V10.1 - MÓDULO DE AUTENTICACIÓN Y USUARIOS (Auth.gs)
 * ============================================================================
 * Responsabilidad: validar a quien entra, abrir y comprobar su sesión, leer roles y permisos.
 *
 * EL ACCESO (pasos 2 y 3, 18/11/2026), con las reglas del acceso de la Plataforma Comercial:
 *
 *   - LA CLAVE NO SE GUARDA EN TEXTO. Se guarda su huella: HMAC-SHA256 dado ACCESO_ITER vueltas, con una sal propia de cada
 *     usuario (columna ClaveSalV1) y un secreto del proyecto (la Script Property CLAVE_PEPPER, que se crea sola la primera
 *     vez). Formato: v1$vueltas$base64, en la columna ClaveHashV1.
 *   - La clave que hoy está en texto en la columna Password se convierte sola la primera vez que su dueño entra con ella.
 *     El texto se deja (para poder volver a la versión anterior) hasta que ACCESO_BORRAR_TEXTO = SI.
 *   - UN SOLO MENSAJE para todo lo que falle (usuario que no existe, inactivo, sin clave o clave mala): no dice si el usuario
 *     existe, y tarda lo mismo.
 *   - ESPERA POR INTENTOS: los primeros 5 fallos no cuestan; desde el sexto hay que esperar 1, 2, 4… hasta 60 minutos.
 *     Los contadores van en CacheService; la hoja solo se escribe cuando empieza una espera (columna BloqueoHasta).
 *     Para quitarle la espera a alguien, se borra su celda BloqueoHasta.
 *   - LA SESIÓN es la de siempre (token en CacheService, 6 horas), y ahora se puede comprobar y cerrar: refrescar la página
 *     ya no saca al usuario.
 *   - CÓDIGO POR CORREO para crear o recuperar la clave: 6 dígitos, 15 minutos, 5 intentos, guardado como huella. Un usuario
 *     nuevo nace sin clave y la crea él mismo; nadie escribe claves ajenas. Solo existe si ACCESO_CODIGO_ACTIVO = SI.
 *
 *   - ALTA POR CORREO (18/11/2026): quien llega nuevo no tiene usuario, solo su correo. Lo escribe, el WMS lo busca en las
 *     fichas de empleado del SIC y le manda el código; al usarlo nace su usuario con el nombre y el almacén de su ficha,
 *     rol de almacén y lo mínimo de pantallas. Solo si ACCESO_ALTA_ACTIVA = SI. Ver «EL ALTA POR CORREO», abajo.
 *
 * Se entra con el usuario o con el correo. Cada persona tiene un correo de acceso (columna CorreoAcceso), que es solo suyo.
 * El correo de avisos (EmailNotificacion) lo pueden compartir varios usuarios: para ENTRAR, un correo compartido no dice
 * quién es; para PEDIR EL CÓDIGO sí se resuelve (va a uno de ellos) y al usar el código queda como el correo de acceso de ese.
 * La columna EmpleadoSIC dice de qué ficha de empleado es cada usuario (empresa y número: DPE-30).
 *
 * Script Properties (todas opcionales):
 *   CLAVE_PEPPER           el secreto del proyecto; se crea solo. Si se borra o se cambia, ninguna clave guardada sirve.
 *   ACCESO_ACEPTAR_TEXTO   NO = deja de aceptar la clave en texto de la columna Password (por defecto SI, mientras dure el cambio).
 *   ACCESO_BORRAR_TEXTO    SI = al guardar la huella de una clave, quita su texto de la hoja (por defecto NO).
 *   ACCESO_CODIGO_ACTIVO   SI = el código por correo funciona y su enlace se ve en la pantalla (por defecto NO: no sale ningún correo).
 *   ACCESO_CORREO_PRUEBA   un correo: todos los códigos van a esa dirección (para probar en el clon sin escribirle al personal).
 *   ACCESO_ALTA_ACTIVA     SI = quien tiene su correo en su ficha de empleado del SIC puede crearse el usuario (por defecto NO).
 *   ACCESO_ALTA_VISTAS     las pantallas con las que nace ese usuario (por defecto: recepcion,conteo).
 *
 * Nunca se guarda ni se anota la clave, el código ni el token. En la bitácora (WMS_Log_Accesos) va el usuario y lo que pasó.
 * Las funciones que terminan en «_» no se pueden llamar desde el navegador.
 */

const SHEET_USUARIOS = 'WMS_Usuarios';

var ACCESO_ITER = 500;                 // vueltas de la huella de la clave
var ACCESO_ITER_CODIGO = 50;           // vueltas de la huella del código
var ACCESO_FALLOS_LIBRES = 5;          // fallos que no cuestan
var ACCESO_ESPERA_MAX_MIN = 60;        // la espera más larga
var ACCESO_SESION_S = 21600;           // la sesión dura 6 horas, como antes
var ACCESO_CACHE_S = 21600;            // lo más que CacheService guarda algo (6 horas)
var ACCESO_CODIGO_MIN = 15;            // minutos que vale un código
var ACCESO_CODIGO_INTENTOS = 5;        // intentos de un mismo código
var ACCESO_CODIGO_INTENTOS_DIA = 15;   // intentos de código por persona al día
var ACCESO_CODIGO_ESPERA_S = 60;       // un pedido por persona cada minuto
var ACCESO_CODIGOS_USUARIO_DIA = 3;    // pedidos por usuario al día
var ACCESO_CODIGOS_HORA = 20;          // pedidos por hora en todo el WMS
var ACCESO_CODIGOS_DIA = 100;          // pedidos por día en todo el WMS
var ACCESO_CUOTA_RESERVA = 30;         // correos del día que se dejan para los avisos del WMS
var ACCESO_LOG_SIN_USUARIO_HORA = 30;  // renglones por hora en la bitácora de pedidos que no se reconocieron
var ACCESO_CLAVE_MIN = 8;
var ACCESO_MSG_FALLO = 'Usuario o clave incorrectos.';
var ACCESO_MSG_CODIGO = 'Si tu correo está registrado, te llegará un código.';
var ACCESO_MSG_CODIGO_MALO = 'El código no es válido o ya venció. Pide uno nuevo.';
var ACCESO_MSG_CODIGO_APAGADO = 'El código por correo todavía no está activo. Pide ayuda a un administrador.';
var ACCESO_COLUMNAS = ['ClaveSalV1', 'ClaveHashV1', 'CodigoHash', 'CodigoExpira', 'CodigoIntentos', 'BloqueoHasta', 'CorreoAcceso', 'EmpleadoSIC'];
var ACCESO_HOJA_LOG = 'WMS_Log_Accesos';
var ACCESO_RE_CORREO = /^[^@\s,;]+@[^@\s,;]+\.[A-Za-z]{2,}$/;

// EL ALTA POR CORREO (18/11/2026). Quien llega nuevo no tiene usuario: escribe su correo, el WMS lo busca en las fichas de
// empleado del SIC (Recursos Humanos) de las dos empresas y, si está, le manda el código; al usarlo se crea su usuario con el
// nombre y el almacén de la ficha, el rol de almacén y lo mínimo de pantallas. Solo si ACCESO_ALTA_ACTIVA = SI.
// La consulta es FIJA: lo que la persona escribe nunca entra en el SQL (se compara aquí, contra la lista que devuelve).
// De la ficha solo se leen estas cuatro columnas; la tabla trae también cédula y salario, y no se tocan.
// Va una vez por empresa, por el mismo servicio que usan los reportes (el de DPE), nombrando la base: %BASE% es el nombre
// de la base de esa empresa, que sale de la configuración del proyecto y nunca de lo que alguien escribe.
var ACCESO_SQL_FICHAS = "SELECT e.EmpleadoID, e.SucursalID, e.Nombre, e.Correo FROM %BASE%.dbo.TrhnEmpleadosMaestra e WHERE e.Activo = 1 AND e.Correo LIKE '%@%'";
var ACCESO_FICHAS_CACHE_S = 600;       // la lista de fichas se guarda diez minutos
var ACCESO_ALTA_ROL = 'ALMACEN';       // el rol con el que nace un usuario creado por correo (sin montos)
var ACCESO_ALTA_VISTAS = 'recepcion,conteo';   // sus pantallas (o las de la Script Property ACCESO_ALTA_VISTAS)
// La sucursal de la ficha dice el almacén. El 101 y el 102 son el mismo edificio: quien es de uno trabaja los dos libros.
var ACCESO_ALTA_ALMACENES = { '101': '101,102', '102': '101,102', '202': '202', '203': '203' };

function _accesoAhora_() { return Date.now(); }
function _accesoProp_(k) { return String(PropertiesService.getScriptProperties().getProperty(k) || '').trim(); }
function _accesoSi_(k, porDefecto) {
  var v = _accesoProp_(k).toUpperCase();
  return v === '' ? porDefecto : (v === 'SI' || v === 'SÍ' || v === 'TRUE' || v === '1');
}
/** Para la pantalla de acceso: 'si' cuando el código por correo está encendido (entonces se ve su enlace). */
function _accesoCodigoActivo_() { return _accesoSi_('ACCESO_CODIGO_ACTIVO', false) ? 'si' : 'no'; }

/**
 * Para la pantalla de acceso: la dirección de este WMS, para recargarlo entero cuando en un reingreso entra otra persona
 * («No soy esa persona»). Manda la propiedad WMS_URL si alguien la puso; si no, la que dice Apps Script. '' si no se sabe:
 * entonces la pantalla se limpia en su sitio, sin recargar.
 */
function _accesoUrl_() {
  var buena = function (u) { u = String(u == null ? '' : u).trim(); return /^https:\/\/script\.google\.com\/[^\s"'<>]+$/.test(u) ? u : ''; };
  try {
    var puesta = buena(_accesoProp_('WMS_URL'));
    if (puesta) return puesta;
    return buena(ScriptApp.getService().getUrl());
  } catch (e) { return ''; }
}

/** Activo es lo de siempre (la casilla marcada); una casilla vacía o un «FALSE», «NO», «0» escritos como texto es inactivo. */
function _accesoActivo_(v) {
  if (!v) return false;
  return !/^(FALSE|FALSO|NO|0|INACTIVO)$/i.test(String(v).trim());
}

/** La hoja de usuarios leída una vez: sus filas, su cabecera y dónde está cada columna por nombre. */
function _accesoLibro_() {
  var hoja = getWmsSheet_().getSheetByName(SHEET_USUARIOS);
  if (!hoja) return null;
  var data = hoja.getDataRange().getValues();
  var L = { hoja: hoja, data: data, enc: (data[0] || []).map(function (h) { return String(h).toUpperCase().trim(); }) };
  L.col = function (n) { return L.enc.indexOf(String(n).toUpperCase()); };
  return L;
}

/** La columna de un dato del acceso. Si la hoja todavía no la tiene, se agregan al final las que falten (una vez). */
function _accesoColumna_(L, nombre) {
  var i = L.col(nombre);
  if (i >= 0) return i;
  var candado = LockService.getScriptLock();
  try { candado.waitLock(10000); } catch (e) {}
  try {
    var ancho = Math.max(L.hoja.getLastColumn(), 1);
    L.enc = L.hoja.getRange(1, 1, 1, ancho).getValues()[0].map(function (h) { return String(h).toUpperCase().trim(); });
    var faltan = ACCESO_COLUMNAS.filter(function (c) { return L.enc.indexOf(c.toUpperCase()) < 0; });
    if (faltan.length) {
      // Si a la hoja le recortaron las columnas vacías, primero se le hace sitio (escribir fuera de la hoja da error).
      var sitio = L.hoja.getMaxColumns();
      if (sitio < ancho + faltan.length) L.hoja.insertColumnsAfter(sitio, ancho + faltan.length - sitio);
      L.hoja.getRange(1, ancho + 1, 1, faltan.length).setValues([faltan]);
      faltan.forEach(function (c) { L.enc.push(c.toUpperCase()); });
    }
    L.data.forEach(function (r) { while (r.length < L.enc.length) r.push(''); });
  } finally { try { candado.releaseLock(); } catch (e) {} }
  return L.col(nombre);
}

/**
 * Escribe unas celdas de la fila de un usuario (nunca la fila entera) y las deja también en lo leído.
 * Los textos van con apóstrofo delante para que la hoja no los convierta en fecha, número ni fórmula.
 */
function _accesoEscribir_(L, fila, cambios) {
  Object.keys(cambios).forEach(function (nombre) {
    var c = nombre === 'Password' ? 2 : _accesoColumna_(L, nombre);
    if (c < 0) return;
    var v = cambios[nombre];
    L.hoja.getRange(fila + 1, c + 1).setValue(typeof v === 'string' && v !== '' ? "'" + v : v);
    L.data[fila][c] = v;
  });
}

function _accesoCelda_(L, fila, nombre) {
  var c = L.col(nombre);
  return c >= 0 && L.data[fila][c] != null ? L.data[fila][c] : '';
}

/**
 * Las filas de los usuarios que tienen ese correo en una columna (ninguna si lo escrito no es un correo).
 * Hay dos columnas: CorreoAcceso (el correo con el que esa persona entra; es de una sola fila) y EmailNotificacion
 * (a donde le llegan los avisos del WMS; la pueden compartir varios usuarios).
 */
function _accesoFilasDeCorreo_(L, entrada, columna) {
  var T = String(entrada == null ? '' : entrada).toUpperCase().trim(), iCorreo = L.col(columna || 'EMAILNOTIFICACION'), filas = [];
  if (iCorreo < 0 || T.indexOf('@') < 1) return filas;
  for (var i = 1; i < L.data.length; i++) {
    if (String(L.data[i][iCorreo] || '').toUpperCase().trim() === T) filas.push(i);
  }
  return filas;
}

/** El correo al que se le escribe a un usuario por el acceso: el suyo de acceso o, si no tiene, el de avisos. */
function _accesoCorreoDeFila_(L, fila) {
  return String(_accesoCelda_(L, fila, 'CorreoAcceso') || _accesoCelda_(L, fila, 'EMAILNOTIFICACION') || '').trim();
}

/**
 * La fila del usuario que alguien escribió en el acceso: por su usuario o por su correo. Devuelve -1 si no está.
 * El correo de acceso manda. Un correo de avisos que comparten dos usuarios activos no identifica a ninguno al entrar
 * (si solo uno de ellos está activo, es ese); al pedir el código sí se resuelve: ver _accesoDestino_.
 */
function _accesoBuscar_(L, entrada) {
  var T = String(entrada == null ? '' : entrada).toUpperCase().trim();
  if (!T) return -1;
  for (var i = 1; i < L.data.length; i++) {
    var id = String(L.data[i][0] == null ? '' : L.data[i][0]).toUpperCase().trim();
    if (id !== '' && id === T) return i;
  }
  var esActiva = function (f) { return _accesoActivo_(L.data[f][5]); };
  var propio = _accesoFilasDeCorreo_(L, T, 'CORREOACCESO');
  if (propio.length) return propio.filter(esActiva)[0] || propio[0];
  var porCorreo = _accesoFilasDeCorreo_(L, T, 'EMAILNOTIFICACION');
  if (porCorreo.length === 1) return porCorreo[0];
  var activos = porCorreo.filter(esActiva);
  return activos.length === 1 ? activos[0] : -1;
}

function _accesoFilaDeId_(L, id) {
  var T = String(id == null ? '' : id).toUpperCase().trim();
  if (!T) return -1;
  for (var i = 1; i < L.data.length; i++) {
    if (String(L.data[i][0] == null ? '' : L.data[i][0]).toUpperCase().trim() === T) return i;
  }
  return -1;
}

// ── Huellas ──────────────────────────────────────────────────────────────────

/** El secreto del proyecto. Se crea solo la primera vez y no se imprime nunca. */
function _accesoPepper_() {
  var p = PropertiesService.getScriptProperties(), v = p.getProperty('CLAVE_PEPPER');
  if (v) return v;
  var candado = LockService.getScriptLock();
  try { candado.waitLock(10000); } catch (e) {}
  try {
    v = p.getProperty('CLAVE_PEPPER');
    if (!v) { v = Utilities.getUuid() + Utilities.getUuid(); p.setProperty('CLAVE_PEPPER', v); }
  } finally { try { candado.releaseLock(); } catch (e) {} }
  return v;
}

function _accesoBytes_(s) { return Utilities.newBlob(String(s)).getBytes(); }

/** La huella de un secreto (clave o código): HMAC-SHA256 con el secreto del proyecto, dado `vueltas` vueltas. */
function _accesoEnvolver_(secreto, sal, vueltas, prefijo) {
  var llave = _accesoBytes_(_accesoPepper_());
  var h = Utilities.computeHmacSha256Signature(_accesoBytes_(String(secreto) + '|' + String(sal)), llave);
  for (var i = 1; i < vueltas; i++) h = Utilities.computeHmacSha256Signature(h, llave);
  return (prefijo || 'v1') + '$' + vueltas + '$' + Utilities.base64Encode(h);
}

/** Compara dos textos sin salir antes en la primera letra distinta. */
function _accesoIgual_(a, b) {
  a = String(a); b = String(b);
  var d = a.length ^ b.length, n = Math.max(a.length, b.length);
  for (var i = 0; i < n; i++) d |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return d === 0;
}

/** Una huella corta de un texto, para las llaves de la caché (nunca el texto mismo). */
function _accesoHuella_(s) {
  return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, _accesoBytes_(s))).replace(/[^A-Za-z0-9]/g, '').substring(0, 24);
}

/** Un momento guardado en la hoja (texto ISO; o fecha, si la hoja lo convirtió), en milisegundos. 0 si no hay. */
function _accesoMs_(v) {
  if (v && typeof v.getTime === 'function') return v.getTime() || 0;
  if (typeof v === 'number') return v;
  var n = Date.parse(String(v == null ? '' : v).replace(/^'/, '').trim());
  return isNaN(n) ? 0 : n;
}
function _accesoIso_(ms) { return new Date(ms).toISOString(); }
function _accesoDia_() { return Utilities.formatDate(new Date(_accesoAhora_()), SCRIPT_TIMEZONE, 'yyyyMMdd'); }

// ── La clave ─────────────────────────────────────────────────────────────────

/** ¿Es esta la clave de ese usuario? Si la clave todavía estaba en texto y es la buena, guarda su huella. */
function _accesoClaveBuena_(L, fila, clave) {
  var hash = String(_accesoCelda_(L, fila, 'ClaveHashV1')), sal = String(_accesoCelda_(L, fila, 'ClaveSalV1'));
  if (hash) {
    var vueltas = parseInt(hash.split('$')[1], 10) || ACCESO_ITER;
    return clave !== '' && _accesoIgual_(_accesoEnvolver_(clave, sal, vueltas), hash);
  }
  var texto = String(L.data[fila][2] == null ? '' : L.data[fila][2]);
  // 23/11/2026: el relleno al azar que queda en lugar de una clave anulada («sin-texto-…») nunca es una clave: quien
  // abre la hoja lo ve, y antes podía entrar escribiéndolo.
  if (texto.indexOf('sin-texto-') === 0) texto = '';
  _accesoRelleno_(clave);                                          // el mismo trabajo que cuando hay huella
  if (texto === '' || clave === '' || !_accesoSi_('ACCESO_ACEPTAR_TEXTO', true)) return false;
  if (!_accesoIgual_(clave, texto)) return false;
  // La clave es la buena: entra aunque su huella no se pueda guardar ahora (se intentará otra vez la próxima vez que entre).
  try {
    _accesoGuardarClave_(L, fila, clave);
    _accesoLog_('CLAVE_CONVERTIDA', String(L.data[fila][0]).trim(), 'la clave en texto pasó a huella');
  } catch (e) {
    _accesoLog_('CLAVE_SIN_CONVERTIR', String(L.data[fila][0]).trim(), String(e && e.message || e).substring(0, 120));
  }
  return true;
}

/** El trabajo de una huella, sin guardar nada: para que una respuesta no tarde menos cuando no hay huella que comparar. */
function _accesoRelleno_(clave) {
  try { _accesoEnvolver_(clave, 'relleno', ACCESO_ITER); } catch (e) {}
}

/**
 * Guarda la huella de una clave. El texto de la columna Password solo se quita si ACCESO_BORRAR_TEXTO = SI, y en su lugar
 * queda un valor al azar que nadie conoce: una celda vacía sería una puerta abierta si algún día se vuelve a la versión vieja.
 */
function _accesoGuardarClave_(L, fila, clave) {
  var sal = Utilities.getUuid();
  var cambios = { ClaveSalV1: sal, ClaveHashV1: _accesoEnvolver_(clave, sal, ACCESO_ITER) };
  if (_accesoSi_('ACCESO_BORRAR_TEXTO', false)) cambios.Password = 'sin-texto-' + Utilities.getUuid();
  _accesoEscribir_(L, fila, cambios);
}

function _accesoReglaClave_(clave) {
  if (clave.length < ACCESO_CLAVE_MIN || clave.length > 100 || !/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/.test(clave) || !/\d/.test(clave)) {
    return 'La clave debe tener ' + ACCESO_CLAVE_MIN + ' caracteres o más, con letras y números.';
  }
  return '';
}

// ── La espera por intentos ───────────────────────────────────────────────────

function _accesoLlave_(quien) { return _accesoHuella_('acc|' + String(quien).toUpperCase().trim()); }

/**
 * Minutos que le faltan por esperar a `quien`; 0 si puede probar.
 * La espera de un usuario que existe está en su fila (así un administrador la quita borrando la celda);
 * la de un nombre que no existe, en la caché. Desde fuera se ven iguales.
 */
function _accesoEspera_(L, fila, quien) {
  var hasta = parseInt(CacheService.getScriptCache().get('acc_b_' + _accesoLlave_(quien)) || '0', 10) || 0;
  if (fila > 0) hasta = Math.max(hasta, _accesoMs_(_accesoCelda_(L, fila, 'BloqueoHasta')));
  var falta = hasta - _accesoAhora_();
  return falta > 0 ? Math.ceil(falta / 60000) : 0;
}

/** Anota un fallo. Devuelve los minutos de la espera que empieza, o 0 si todavía no cuesta. */
function _accesoFallo_(L, fila, quien) {
  var cache = CacheService.getScriptCache(), k = _accesoLlave_(quien);
  var n = (parseInt(cache.get('acc_f_' + k) || '0', 10) || 0) + 1;
  cache.put('acc_f_' + k, String(n), ACCESO_CACHE_S);
  if (n <= ACCESO_FALLOS_LIBRES) return 0;
  var min = Math.min(ACCESO_ESPERA_MAX_MIN, Math.pow(2, n - ACCESO_FALLOS_LIBRES - 1));
  var hasta = _accesoAhora_() + min * 60000, enLaHoja = false;
  if (fila > 0) {
    try { _accesoEscribir_(L, fila, { BloqueoHasta: _accesoIso_(hasta) }); enLaHoja = true; } catch (e) {}
  }
  if (!enLaHoja) cache.put('acc_b_' + k, String(hasta), min * 60 + 60);   // sin fila (o si la hoja no se dejó escribir), en la caché
  return min;
}

function _accesoLimpiar_(L, fila, quien) {
  var cache = CacheService.getScriptCache(), k = _accesoLlave_(quien);
  cache.remove('acc_f_' + k);
  cache.remove('acc_b_' + k);
  if (fila > 0 && String(_accesoCelda_(L, fila, 'BloqueoHasta')) !== '') _accesoEscribir_(L, fila, { BloqueoHasta: '' });
}

/** Un contador con tope: true si todavía cabe uno más (y lo cuenta). La caché lo olvida a las 6 horas sin uso. */
function _accesoCupo_(llave, tope, segundos) {
  var cache = CacheService.getScriptCache(), n = parseInt(cache.get(llave) || '0', 10) || 0;
  if (n >= tope) return false;
  cache.put(llave, String(n + 1), Math.min(segundos, ACCESO_CACHE_S));
  return true;
}

// ── La sesión ────────────────────────────────────────────────────────────────

// El nivel en el Centro de mando (25/11/2026). Es la columna «Nivel» de WMS_Usuarios, que va AL FINAL de la hoja: 1 a 6, o
// vacía. El rol sigue decidiendo las pantallas; el nivel decide la portada del Centro de mando (Controller_Mando.js) y, ahí,
// si la persona recibe montos (del 4 en adelante).
var ACCESO_NIVELES = [
  { n: 1, nombre: 'Operario' }, { n: 2, nombre: 'Asistente de Encargado de Almacén' }, { n: 3, nombre: 'Encargado de Almacén' },
  { n: 4, nombre: 'Coordinador' }, { n: 5, nombre: 'Encargado de Sucursal' }, { n: 6, nombre: 'Directiva' }];

/** El nivel de la fila de un usuario: 1 a 6, o 0 si no tiene (celda vacía, hoja sin la columna, o algo que no es un nivel). */
function _accesoNivel_(L, fila) {
  var n = Number(String(_accesoCelda_(L, fila, 'Nivel')).trim());
  return (n >= 1 && n <= 6 && Math.floor(n) === n) ? n : 0;
}

/** El usuario como lo recibe el navegador: sin clave ni huellas. */
function _accesoUsuario_(L, fila, token) {
  var r = L.data[fila];
  // Almacenes: «101, 102» (texto con comas) o 101102 (un número que Sheets guardó pegado; todos son de 3 dígitos).
  var rawAlm = String(r[3] == null ? '' : r[3]).trim(), almacenes;
  if (rawAlm.indexOf(',') >= 0) almacenes = rawAlm.split(',').map(function (s) { return s.trim(); }).filter(Boolean);
  else almacenes = rawAlm.match(/\d{3}/g) || (rawAlm ? [rawAlm] : []);
  // Vistas: «dashboard,conteo»; vacío = las de siempre.
  var vistasRaw = String(r[6] || '').toLowerCase().split(',').map(function (s) { return s.trim(); });
  var vistas = (vistasRaw.length > 0 && vistasRaw[0] !== '') ? vistasRaw : ['dashboard', 'recepcion', 'conteo', 'ciclico', 'logistica'];
  var rol = String(r[4] || '').trim();
  return {
    id: String(r[0]).trim(),                 // siempre texto, para comparar igual en todos lados
    name: r[1],
    almacenes: almacenes,
    rol: rol,
    vistas: vistas,
    email: String(_accesoCelda_(L, fila, 'EMAILNOTIFICACION') || _accesoCelda_(L, fila, 'CorreoAcceso') || ''),
    verMoneda: _calcularVerMoneda_(rol, L.data[0] || [], r),   // ¿puede ver valores en moneda?
    verIA: _calcularVerIA_(rol, L.data[0] || [], r),           // ¿puede usar Sugerencias IA? (el permiso real se mira en el servidor)
    nivel: _accesoNivel_(L, fila),                            // su nivel en el Centro de mando (0 = sin nivel); el servidor lo relee en cada llamada
    token: token
  };
}

/** Abre la sesión: un token nuevo que vive en la caché del servidor. El permiso no se confía del navegador. */
function _accesoAbrirSesion_(L, fila) {
  var token = Utilities.getUuid(), u = _accesoUsuario_(L, fila, token);
  try {
    // Con la sesión va lo que se sabe de la persona y cuándo se leyó: _sesionLeer_ no vuelve a la hoja hasta 30 segundos
    // después, salvo que alguien guarde en «Usuarios y roles» (decisión del 30/11/2026).
    var cache = CacheService.getScriptCache();
    cache.put('wms_tok_' + token, _sesionGuardada_(u, _accesoAhora_(), String(cache.get(SESION_LLAVE_CAMBIO) || '')), ACCESO_SESION_S);
  } catch (e) {}
  return u;
}

/** La bitácora del acceso: quién y qué pasó. Nunca la clave, el código ni el token. */
function _accesoLog_(evento, usuarioId, detalle) {
  try {
    var ss = getWmsSheet_(), h = ss.getSheetByName(ACCESO_HOJA_LOG);
    if (!h) { h = ss.insertSheet(ACCESO_HOJA_LOG); h.appendRow(['Fecha', 'Evento', 'UsuarioID', 'Detalle']); }
    h.appendRow(["'" + Utilities.formatDate(new Date(_accesoAhora_()), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss'), String(evento), "'" + String(usuarioId || ''), String(detalle || '')]);
  } catch (e) { /* la bitácora nunca tumba un acceso */ }
}

/**
 * Valida usuario (o correo) y clave. La usa la pantalla de acceso.
 * @param {string} u - Usuario o correo
 * @param {string} p - Clave
 * @return {Object} { success: boolean, msg: string, user: Object }
 */
function verificarCredenciales(u, p) {
  var L = _accesoLibro_();
  if (!L) return { success: false, msg: 'Error Crítico: No existe la hoja ' + SHEET_USUARIOS };
  var clave = String(p == null ? '' : p);
  var fila = _accesoBuscar_(L, u);
  var id = fila > 0 ? String(L.data[fila][0]).trim() : '';
  var quien = fila > 0 ? 'u:' + id : 't:' + String(u == null ? '' : u).trim();

  // La cuenta de los intentos nunca decide sola: si la caché o la hoja fallan, manda la clave.
  var espera = 0;
  try { espera = _accesoEspera_(L, fila, quien); } catch (e) { espera = 0; }
  if (espera > 0) return { success: false, msg: 'Demasiados intentos. Espera ' + espera + ' min y vuelve a probar.' };

  var bien = false;
  if (fila > 0 && _accesoActivo_(L.data[fila][5])) bien = _accesoClaveBuena_(L, fila, clave);
  else _accesoRelleno_(clave);                                     // que tarde lo mismo cuando el usuario no existe

  if (!bien) {
    var min = 0;
    try { min = _accesoFallo_(L, fila, quien); } catch (e) { min = 0; }
    if (!min) return { success: false, msg: ACCESO_MSG_FALLO };
    _accesoLog_('ESPERA', id, 'demasiados intentos: ' + min + ' min');
    return { success: false, msg: 'Demasiados intentos. Espera ' + min + ' min y vuelve a probar.' };
  }
  try { _accesoLimpiar_(L, fila, quien); } catch (e) {}
  _accesoLog_('ENTRO', id, '');
  return { success: true, user: _accesoAbrirSesion_(L, fila) };
}

/** ¿Sigue viva esta sesión? La usa la pantalla al cargar, para no pedir la clave otra vez al refrescar. */
function accesoVerificarSesion(token) {
  token = String(token == null ? '' : token);
  if (!/^[0-9a-f-]{36}$/i.test(token)) return { success: false };
  var s = _sesionLeer_(token);                 // la misma lectura de todos: relee al usuario y renueva la sesión
  return s ? { success: true, user: s.usuario } : { success: false };
}

/** Cierra la sesión en el servidor: el token deja de servir. */
function accesoCerrarSesion(token) {
  token = String(token == null ? '' : token);
  if (/^[0-9a-f-]{36}$/i.test(token)) CacheService.getScriptCache().remove('wms_tok_' + token);
  return { success: true };
}

// ── _sesion_: el único lector de la sesión (Fase 0, tanda 2, bloque A; 26/11/2026) ───────────────────────────────────
//
// Hasta esta tanda cada módulo leía la caché de la sesión a su manera (diez lugares en siete archivos) y nadie la
// renovaba: a las 6 horas de haber entrado, se acababa. Ahora hay un solo lector:
//   - lee la sesión que dejó el acceso (caché wms_tok_<token>);
//   - relee la fila del usuario en WMS_Usuarios COMO MUCHO CADA 30 SEGUNDOS por persona (decisión del 30/11/2026: releer
//     en cada llamada costaba unos 0.8 segundos, medido en el clon). Entre una lectura y otra vale lo que se leyó;
//   - si alguien guarda en «Usuarios y roles», todos releen en su llamada siguiente: a quien le cambiaron algo le vale
//     al instante (un sello en la caché, SESION_LLAVE_CAMBIO, que esa pantalla mueve al guardar);
//   - RENUEVA la sesión cada vez que relee: 6 horas desde la última vez que la persona usó el WMS.
// El usuario sale siempre de aquí, nunca de un dato que mande el navegador.

var SESION_VENCIDA = 'Tu sesión venció. Vuelve a entrar.';
var SESION_SIN_PERMISO = 'No tienes permiso para esto.';
var SESION_RELEER_S = 30;                     // cada cuánto, como mucho, se vuelve a la hoja de usuarios por una persona
var SESION_LLAVE_CAMBIO = 'wms_usr_cambio';   // el sello que mueve «Usuarios y roles» al guardar

/** Lo que se guarda con la sesión: quién es (como lo dejó la hoja), cuándo se leyó y con qué sello. Nunca la clave. */
function _sesionGuardada_(u, cuando, sello) {
  var sinToken = {};
  for (var k in u) if (k !== 'token') sinToken[k] = u[k];
  return JSON.stringify({ id: u.id, verMoneda: u.verMoneda, verIA: u.verIA, almacenes: u.almacenes, u: sinToken, t: cuando, v: String(sello || '') });
}

/** «Usuarios y roles» guardó algo: todas las sesiones releen la hoja en su llamada siguiente. */
function _sesionInvalidar_() {
  try {
    CacheService.getScriptCache().put(SESION_LLAVE_CAMBIO, String(_accesoAhora_()) + '-' + Utilities.getUuid().substring(0, 8), ACCESO_SESION_S);
  } catch (e) { /* sin el sello, el cambio vale igual a los 30 segundos como mucho */ }
}

/**
 * La sesión de un token, o null (sin token, sesión vencida, usuario que ya no existe o está inactivo).
 * Devuelve {id, nombre, rol, almacenes, vistas, moneda, ia, nivel, token, usuario}:
 *   rol en mayúsculas; almacenes y vistas como listas de texto; moneda e ia, lo que la hoja dijo la última vez que se
 *   leyó (hace 30 segundos como mucho); usuario, el objeto que recibe el navegador al entrar (sin clave ni huellas).
 * Al releer: quien está inactivo o ya no existe PIERDE su sesión (se borra). Si la hoja se lee mal, nada cambia: se sigue
 * con lo que se sabía de la persona; y si no se sabía nada, sale el error de la hoja, que no es una sesión vencida.
 */
function _sesionLeer_(token, pasos) {
  // pasos (opcional): un objeto que se llena con lo que tardó cada parte, en milisegundos. Es solo para medir; sin él, la
  // función hace exactamente lo mismo. Cuando no hizo falta volver a la hoja, solo trae «cache».
  var t0 = Date.now(), marca = function (n) { if (pasos) { var t = Date.now(); pasos[n] = t - t0; t0 = t; } };
  token = String(token == null ? '' : token);
  if (!token || token.length > 64) return null;
  var cache = CacheService.getScriptCache(), llave = 'wms_tok_' + token, c = null, sello = '';
  try {
    var dos = cache.getAll([llave, SESION_LLAVE_CAMBIO]) || {};      // la sesión y el sello, en una sola llamada
    c = dos[llave] ? JSON.parse(dos[llave]) : null;
    sello = String(dos[SESION_LLAVE_CAMBIO] || '');
  } catch (e) { c = null; }
  marca('cache');                                    // leer la sesión guardada
  if (!c || !c.id) return null;
  var ahora = _accesoAhora_(), u = null;
  var sabido = c.u && typeof c.u === 'object' && String(c.u.id) === String(c.id) ? c.u : null;
  // ¿Vale lo que se leyó la última vez? Si fue hace menos de 30 segundos y nadie guardó en «Usuarios y roles» desde entonces.
  if (sabido && typeof c.t === 'number' && ahora >= c.t && ahora - c.t < SESION_RELEER_S * 1000 && String(c.v || '') === sello) {
    u = sabido;
  } else {
    var L = null, leida = false;
    // Una hoja sin ningún usuario no es «esta persona ya no existe»: es una mala lectura (siempre hay al menos un ADMIN).
    try { L = _sesionLibro_(pasos ? marca : null); leida = !!L && L.data.length > 1; } catch (e) {
      if (!sabido) throw e;                          // no se sabía nada de la persona: el error de la hoja sale tal cual
    }
    if (!leida) {
      if (!sabido) return null;                      // (la hoja de usuarios no existe y no se sabía nada)
      u = sabido;                                    // la hoja se leyó mal: nada cambia; se vuelve a intentar en la llamada siguiente
    } else {
      var fila = _accesoFilaDeId_(L, c.id);
      if (fila < 1 || !_accesoActivo_(L.data[fila][5])) {
        // Decisión del 30/11/2026: al releer, quien está inactivo o ya no existe pierde su sesión.
        try { cache.remove(llave); } catch (e) {}
        return null;
      }
      u = _accesoUsuario_(L, fila, token);
      marca('usuario');                              // armar al usuario con lo leído (sin llamadas a Google)
      // Renovar: 6 horas desde esta lectura, con lo que la hoja dice ahora. La llave y el campo «id» no cambian nunca.
      try { cache.put(llave, _sesionGuardada_(u, ahora, sello), ACCESO_SESION_S); } catch (e) { /* si la caché no deja renovar, la sesión sigue hasta que venza */ }
      marca('renovar');                              // volver a guardar la sesión, por 6 horas más
    }
  }
  var usuario = {};
  for (var k in u) usuario[k] = u[k];
  usuario.token = token;
  return { id: usuario.id, nombre: String(usuario.name == null || usuario.name === '' ? usuario.id : usuario.name), rol: String(usuario.rol || '').toUpperCase().trim(),
           almacenes: (usuario.almacenes || []).map(String), vistas: usuario.vistas || [], moneda: usuario.verMoneda === true, ia: usuario.verIA === true,
           nivel: usuario.nivel || 0, token: token, usuario: usuario };
}

/**
 * WMS_Usuarios para la sesión: todo MENOS la columna de la clave (la C). Esa solo la lee el acceso, al entrar y al
 * cambiar la clave. Son dos lecturas (de la A a la B, y de la D al final) armadas con la forma de _accesoLibro_, con la
 * C vacía: así las columnas siguen en su puesto de siempre.
 */
function _sesionLibro_(marca) {
  // marca (opcional): anota lo que tardó cada parte, para medir. Ver _sesionLeer_.
  var hoja = getWmsSheet_().getSheetByName(SHEET_USUARIOS);
  if (marca) marca('abrir');                         // abrir el libro y la hoja de usuarios
  if (!hoja) return null;
  var filas = hoja.getLastRow(), cols = hoja.getLastColumn();
  if (marca) marca('medidas');                       // cuántas filas y columnas tiene
  if (filas < 1) return null;
  var ab = hoja.getRange(1, 1, filas, 2).getValues();
  var resto = cols > 3 ? hoja.getRange(1, 4, filas, cols - 3).getValues() : [];
  if (marca) marca('leer');                          // las dos lecturas (todo menos la clave)
  var data = ab.map(function (r, i) { return [r[0], r[1], ''].concat(resto[i] || []); });
  var L = { data: data, enc: (data[0] || []).map(function (h) { return String(h).toUpperCase().trim(); }) };
  L.col = function (n) { return L.enc.indexOf(String(n).toUpperCase()); };
  return L;
}

/**
 * Quién llama, o lanza. Es la puerta de toda función pública que usa el navegador.
 *   permiso: una pantalla de PermisosVista ('recepcion', 'conteo'…). Vacío = basta con la sesión viva.
 *   almacen: si viene, la persona debe tenerlo entre los suyos.
 * El rol ADMIN pasa las dos comprobaciones, como en el resto del WMS.
 */
function _sesion_(token, permiso, almacen, pasos) {
  var s = _sesionLeer_(token, pasos);                // pasos: opcional, solo para medir
  if (!s) throw new Error(SESION_VENCIDA);
  if (s.rol === 'ADMIN') return s;
  if (permiso && s.vistas.indexOf(String(permiso).toLowerCase().trim()) < 0) throw new Error(SESION_SIN_PERMISO);
  if (almacen !== undefined && almacen !== null && String(almacen).trim() !== '' && s.almacenes.indexOf(String(almacen).trim()) < 0) {
    throw new Error(SESION_SIN_PERMISO);
  }
  return s;
}

// ── Las fichas de empleado del SIC ───────────────────────────────────────────

function _accesoJson_(raw) {
  try { return raw ? JSON.parse(raw) : null; } catch (e) { return null; }
}

/** Las palabras de un nombre, sin acentos y en mayúsculas, para comparar dos nombres. */
function _accesoPalabras_(s) {
  var t = String(s == null ? '' : s).toUpperCase();
  try { t = t.normalize('NFD').replace(/[̀-ͯ]/g, ''); } catch (e) {}
  return t.split(/[^A-Z]+/).filter(function (p) { return p.length >= 3; });
}

/** ¿Dos nombres parecen de la misma persona? (dos palabras en común). Solo desempata; nunca da acceso por sí sola. */
function _accesoMismoNombre_(a, b) {
  var pa = _accesoPalabras_(a), pb = _accesoPalabras_(b), n = 0;
  pa.forEach(function (p) { if (pb.indexOf(p) >= 0) n++; });
  return n >= 2;
}

/**
 * Las fichas de empleado activas que tienen correo, de las dos empresas: { fichas: [{e, i, s, n, c}], fallas: [], detalle }.
 * e = empresa (DPE u OPT), i = número de empleado, s = sucursal (almacén), n = nombre, c = correo.
 * Se guarda diez minutos; si alguna empresa no contestó, un minuto (para no golpear un SIC caído).
 */
function _accesoFichas_() {
  var cache = CacheService.getScriptCache(), guardado = _accesoJson_(cache.get('acc_fichas'));
  if (guardado && guardado.fichas) return guardado;
  var r = { fichas: [], fallas: [], detalle: '' }, empresas = [];
  try {
    var cfg = getDbConfig_();
    empresas = [['DPE', cfg.dbDpe], ['OPT', cfg.dbSic]];
  } catch (e) {
    r.fallas = ['DPE', 'OPT'];
    r.detalle = String(e && e.message || e).substring(0, 100);
  }
  empresas.forEach(function (par) {
    try {
      if (!/^[A-Za-z0-9_]+$/.test(String(par[1] || ''))) throw new Error('el nombre de la base de ' + par[0] + ' no es válido');
      ejecutarConsultaSQL_(ACCESO_SQL_FICHAS.replace('%BASE%', par[1])).forEach(function (f) {
        var correo = String(f.Correo || '').trim().toLowerCase(), numero = parseInt(String(f.EmpleadoID), 10);
        if (!ACCESO_RE_CORREO.test(correo) || isNaN(numero)) return;
        r.fichas.push({ e: par[0], i: numero, s: String(parseInt(String(f.SucursalID), 10) || ''), n: String(f.Nombre || '').replace(/\s+/g, ' ').trim(), c: correo });
      });
    } catch (e) {
      r.fallas.push(par[0]);
      if (!r.detalle) r.detalle = String(e && e.message || e).substring(0, 100);
    }
  });
  try { cache.put('acc_fichas', JSON.stringify(r), r.fallas.length ? 60 : ACCESO_FICHAS_CACHE_S); } catch (e) {}
  return r;
}

/**
 * La ficha de empleado que tiene ese correo: { estado: 'una', ficha } | 'ninguna' | 'varias' | 'error'.
 * La misma persona puede estar en las dos empresas con el mismo correo: si los nombres coinciden, vale la primera (DPE).
 */
function _accesoFichaDeCorreo_(correo) {
  var r = _accesoFichas_(), T = String(correo).toLowerCase();
  var m = r.fichas.filter(function (f) { return f.c === T; });
  if (m.length > 1 && m.every(function (f) { return _accesoMismoNombre_(f.n, m[0].n); })) m = [m[0]];
  if (m.length === 1) return { estado: 'una', ficha: m[0] };
  if (m.length > 1) return { estado: 'varias' };
  if (r.fallas.length) return { estado: 'error', detalle: r.fallas.join(' y ') + (r.detalle ? ': ' + r.detalle : '') };
  return { estado: 'ninguna' };
}

// ── El código por correo ─────────────────────────────────────────────────────

/** Seis dígitos sacados de un valor al azar del servidor. */
function _accesoCodigoNuevo_() {
  var azar = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, _accesoBytes_(Utilities.getUuid() + Utilities.getUuid())), num = 0;
  for (var i = 0; i < 6; i++) num = (num * 256 + (azar[i] & 255)) % 1000000;
  return ('000000' + num).slice(-6);
}

/**
 * A quién va el código de lo que alguien escribió. Devuelve una de tres cosas:
 *   { fila, correo }            un usuario que ya existe (`resuelto` si hizo falta decidir cuál; `ficha` si se supo su ficha)
 *   { alta: ficha, correo }     alguien que todavía no tiene usuario y sí tiene ficha de empleado: se le creará al usar el código
 *   { motivo, id }              no sale código; el motivo va a la bitácora (nunca a la pantalla)
 *
 * Un correo es de una sola persona. Si en la hoja lo tienen varios usuarios, el código va al que esté ligado a la ficha de
 * ese correo; si no, al que se llame como la ficha; si no, al primero. Al usar el código, el correo queda para ese usuario.
 */
function _accesoDestino_(L, t) {
  var T = String(t).toLowerCase(), esCorreo = ACCESO_RE_CORREO.test(T);
  var esActiva = function (f) { return _accesoActivo_(L.data[f][5]); };
  var idDe = function (f) { return String(L.data[f][0]).trim(); };

  var fila = _accesoBuscar_(L, t);
  if (fila > 0) {
    if (!esActiva(fila)) return { motivo: 'el usuario está inactivo', id: idDe(fila) };
    return { fila: fila, correo: esCorreo ? T : _accesoCorreoDeFila_(L, fila).toLowerCase() };
  }
  if (!esCorreo) return { motivo: 'no se reconoció el usuario o el correo que se escribió' };

  // Un correo que no identifica a una fila: o lo comparten varios usuarios, o no está en la hoja.
  var todas = _accesoFilasDeCorreo_(L, T, 'EMAILNOTIFICACION'), varios = todas.filter(esActiva);
  if (todas.length && !varios.length) return { motivo: 'los usuarios que tienen ese correo están inactivos' };

  var f = _accesoSi_('ACCESO_ALTA_ACTIVA', false) ? _accesoFichaDeCorreo_(T) : { estado: 'apagada' };
  var clave = f.estado === 'una' ? f.ficha.e + '-' + f.ficha.i : '';
  if (clave) {
    var iFicha = L.col('EMPLEADOSIC'), ligadas = [];
    for (var i = 1; iFicha >= 0 && i < L.data.length; i++) {
      if (String(L.data[i][iFicha] || '').trim().toUpperCase() === clave) ligadas.push(i);
    }
    if (ligadas.length) {
      var activas = ligadas.filter(esActiva);
      // Quien fue desactivado en el WMS no vuelve a entrar creándose otro usuario.
      if (!activas.length) return { motivo: 'el usuario de la ficha ' + clave + ' está inactivo', id: idDe(ligadas[0]) };
      return { fila: activas[0], correo: T, ficha: clave, resuelto: true };
    }
  }
  if (varios.length) {
    var porNombre = clave ? varios.filter(function (x) { return _accesoMismoNombre_(L.data[x][1], f.ficha.n); }) : [];
    var elegida = porNombre.length === 1 ? porNombre[0] : varios[0];
    return { fila: elegida, correo: T, ficha: clave, resuelto: true,
             nota: 'ese correo lo tienen los usuarios ' + varios.map(idDe).join(' y ') + ': al usar el código queda para el ' + idDe(elegida) };
  }
  if (clave) {
    if (!ACCESO_ALTA_ALMACENES[f.ficha.s]) return { motivo: 'la ficha ' + clave + ' no dice un almacén conocido' };
    return { alta: f.ficha, correo: T };
  }
  if (f.estado === 'varias') return { motivo: 'ese correo está en más de una ficha de empleado del SIC' };
  if (f.estado === 'error') return { motivo: 'no se pudieron consultar las fichas de empleado del SIC (' + f.detalle + ')' };
  if (f.estado === 'ninguna') return { motivo: 'ese correo no está en WMS_Usuarios ni en ninguna ficha de empleado activa del SIC' };
  return { motivo: 'no se reconoció el usuario o el correo que se escribió' };
}

/**
 * Pide un código para crear o recuperar la clave. La respuesta no dice si el usuario existe.
 * Solo funciona si ACCESO_CODIGO_ACTIVO = SI. Con ACCESO_ALTA_ACTIVA = SI, también sirve a quien todavía no tiene usuario
 * y tiene su correo en su ficha de empleado del SIC.
 * @return {Object} { success, msg }
 */
function accesoSolicitarCodigo(entrada) {
  if (!_accesoSi_('ACCESO_CODIGO_ACTIVO', false)) return { success: false, msg: ACCESO_MSG_CODIGO_APAGADO };
  var resp = { success: true, msg: ACCESO_MSG_CODIGO };
  var t = String(entrada == null ? '' : entrada).trim();
  if (!t || t.length > 120) return { success: false, msg: 'Escribe tu correo.' };
  var id = '';
  try {
    // Un pedido por minuto para lo mismo que se escribió, exista o no.
    var cache = CacheService.getScriptCache(), k = _accesoLlave_('cod|' + t);
    if (cache.get('acc_c1_' + k)) return { success: false, msg: 'Espera un minuto antes de pedir otro código.' };
    cache.put('acc_c1_' + k, '1', ACCESO_CODIGO_ESPERA_S);

    var L = _accesoLibro_();
    if (!L) return resp;
    // En la pantalla se contesta lo mismo, pero en la bitácora queda por qué no salió el código (nunca lo que se escribió).
    var d = _accesoDestino_(L, t);
    if (d.motivo) {
      if (d.id || _accesoCupo_('acc_lg', ACCESO_LOG_SIN_USUARIO_HORA, 3600)) _accesoLog_('CODIGO_SIN_ENVIAR', d.id || '', d.motivo);
      return resp;
    }
    var ficha = d.alta ? d.alta.e + '-' + d.alta.i : '';
    id = d.alta ? '' : String(L.data[d.fila][0]).trim();
    var quien = d.alta ? 'f:' + ficha : 'u:' + id, deQuien = d.alta ? 'la ficha ' + ficha : 'el usuario';
    if (!ACCESO_RE_CORREO.test(d.correo)) { _accesoLog_('CODIGO_SIN_ENVIAR', id, 'sin un correo válido'); return resp; }
    var dia = _accesoDia_();
    if (!_accesoCupo_('acc_cd_' + dia + _accesoLlave_(quien), ACCESO_CODIGOS_USUARIO_DIA, ACCESO_CACHE_S)) { _accesoLog_('CODIGO_SIN_ENVIAR', id, 'tope del día de ' + deQuien); return resp; }
    if (!_accesoCupo_('acc_ch', ACCESO_CODIGOS_HORA, 3600) || !_accesoCupo_('acc_cdia_' + dia, ACCESO_CODIGOS_DIA, ACCESO_CACHE_S)) { _accesoLog_('CODIGO_SIN_ENVIAR', id, 'tope del WMS'); return resp; }
    if (MailApp.getRemainingDailyQuota() <= ACCESO_CUOTA_RESERVA) { _accesoLog_('CODIGO_SIN_ENVIAR', id, 'queda poca cuota de correo'); return resp; }

    var codigo = _accesoCodigoNuevo_(), vence = _accesoAhora_() + ACCESO_CODIGO_MIN * 60000, guardar = ACCESO_CODIGO_MIN * 60 + 60;
    if (d.alta) {
      // Todavía no hay fila donde guardarlo: el código pendiente vive en la caché, con su ficha, hasta que se use o venza.
      cache.put('acc_alta_' + _accesoLlave_('alta|' + d.correo), JSON.stringify({
        h: _accesoEnvolver_(codigo, 'alta|' + d.correo, ACCESO_ITER_CODIGO, 'c1'), x: vence, n: 0, f: d.alta }), guardar);
    } else {
      _accesoEscribir_(L, d.fila, {
        CodigoHash: _accesoEnvolver_(codigo, 'cod|' + id, ACCESO_ITER_CODIGO, 'c1'), CodigoExpira: _accesoIso_(vence), CodigoIntentos: 0 });
      // Si hubo que decidir a qué usuario iba, se recuerda (solo el usuario, no el código) para cuando lo use.
      if (d.resuelto) cache.put('acc_dest_' + _accesoLlave_('dst|' + t), JSON.stringify({ id: id, c: d.correo, f: d.ficha || '' }), guardar);
    }
    var prueba = _accesoProp_('ACCESO_CORREO_PRUEBA');
    var m = _accesoCorreoCodigo_(d.alta ? d.alta.n : String(L.data[d.fila][1] || ''), codigo);
    MailApp.sendEmail({ to: prueba || d.correo, subject: (prueba ? '[prueba · ' + (d.alta ? 'ficha ' + ficha : 'usuario ' + id) + '] ' : '') + m.asunto,
                        body: m.texto, htmlBody: m.html, name: 'WMS' });
    var aDonde = prueba ? 'a la dirección de prueba' : 'a su correo';
    if (d.alta) _accesoLog_('ALTA_PEDIDA', '', 'ficha ' + ficha + ': código enviado ' + aDonde + ' para crear su usuario');
    else _accesoLog_('CODIGO_ENVIADO', id, aDonde + (d.nota ? ' · ' + d.nota : ''));
  } catch (e) {
    _accesoLog_('CODIGO_ERROR', String(id || ''), String(e && e.message || e).substring(0, 120));
  }
  return resp;
}

/** El correo del código: asunto, texto y HTML. Sin enlaces: el código se escribe en la pantalla donde se pidió. */
function _accesoCorreoCodigo_(nombre, codigo) {
  var saludo = nombre ? 'Hola, ' + nombre + '.' : 'Hola.';
  var texto = saludo + '\n\nTu código para crear o cambiar tu clave del WMS es:\n\n    ' + codigo +
    '\n\nEscríbelo en la pantalla del WMS donde lo pediste. Vale ' + ACCESO_CODIGO_MIN + ' minutos y sirve una sola vez.' +
    '\n\nSi no lo pediste, no hagas nada: tu clave sigue igual.\nNadie de la empresa te pedirá este código.';
  var e = function (s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); };
  var html = '<div style="font-family:Segoe UI,Arial,sans-serif;font-size:15px;color:#1e293b;line-height:1.5">' +
    '<p>' + e(saludo) + '</p><p>Tu código para crear o cambiar tu clave del WMS es:</p>' +
    '<p style="font-size:30px;font-weight:700;letter-spacing:6px;margin:16px 0">' + e(codigo) + '</p>' +
    '<p>Escríbelo en la pantalla del WMS donde lo pediste. Vale ' + ACCESO_CODIGO_MIN + ' minutos y sirve una sola vez.</p>' +
    '<p style="color:#64748b;font-size:13px">Si no lo pediste, no hagas nada: tu clave sigue igual.<br>Nadie de la empresa te pedirá este código.</p></div>';
  return { asunto: 'Tu código para entrar al WMS', texto: texto, html: html };
}

/**
 * Crea o cambia la clave con el código que llegó por correo y, si todo está bien, abre la sesión.
 * Si el código era de alguien que todavía no tenía usuario, aquí se le crea (con lo de su ficha de empleado).
 * @return {Object} { success, msg, user }
 */
function accesoRestablecerClave(entrada, codigo, claveNueva) {
  if (!_accesoSi_('ACCESO_CODIGO_ACTIVO', false)) return { success: false, msg: ACCESO_MSG_CODIGO_APAGADO };
  var clave = String(claveNueva == null ? '' : claveNueva);
  var regla = _accesoReglaClave_(clave);
  if (regla) return { success: false, msg: regla };
  var malo = { success: false, msg: ACCESO_MSG_CODIGO_MALO };
  var t = String(entrada == null ? '' : entrada).trim(), cod = String(codigo == null ? '' : codigo).replace(/\D/g, '');
  if (!_accesoCupo_('acc_ri_' + _accesoDia_() + _accesoLlave_('rst|' + t), ACCESO_CODIGO_INTENTOS_DIA, ACCESO_CACHE_S)) {
    return { success: false, msg: 'Demasiados intentos. Vuelve a probar más tarde o pide ayuda a un administrador.' };
  }
  var L = _accesoLibro_(), cache = CacheService.getScriptCache();
  var fila = L ? _accesoBuscar_(L, t) : -1, destino = null, llaveDestino = 'acc_dest_' + _accesoLlave_('dst|' + t);
  if (L && fila < 1) {
    // Lo que se escribió no identifica a una fila: ¿se decidió al pedir el código a qué usuario iba?
    destino = _accesoJson_(cache.get(llaveDestino));
    fila = destino && destino.id ? _accesoFilaDeId_(L, destino.id) : -1;
    if (fila < 1) destino = null;
  }
  if (L && fila < 1 && ACCESO_RE_CORREO.test(t.toLowerCase())) {
    // ¿O es de alguien que todavía no tiene usuario?
    var alta = _accesoCanjearAlta_(t.toLowerCase(), cod, clave);
    if (alta) return alta;
  }
  var hash = fila > 0 ? String(_accesoCelda_(L, fila, 'CodigoHash')) : '';
  if (fila < 1 || !_accesoActivo_(L.data[fila][5]) || cod.length !== 6 || !hash) {
    _accesoEnvolver_(cod, 'relleno', ACCESO_ITER_CODIGO, 'c1');   // que tarde lo mismo
    return malo;
  }
  var id = String(L.data[fila][0]).trim();
  var intentos = parseInt(_accesoCelda_(L, fila, 'CodigoIntentos'), 10) || 0;
  var sinCodigo = { CodigoHash: '', CodigoExpira: '', CodigoIntentos: '' };
  if (!(_accesoMs_(_accesoCelda_(L, fila, 'CodigoExpira')) > _accesoAhora_()) || intentos >= ACCESO_CODIGO_INTENTOS) {
    _accesoEscribir_(L, fila, sinCodigo);
    return malo;
  }
  if (!_accesoIgual_(_accesoEnvolver_(cod, 'cod|' + id, ACCESO_ITER_CODIGO, 'c1'), hash)) {
    intentos += 1;
    _accesoEscribir_(L, fila, intentos >= ACCESO_CODIGO_INTENTOS ? sinCodigo : { CodigoIntentos: intentos });
    _accesoLog_('CODIGO_MALO', id, 'intento ' + intentos + ' de ' + ACCESO_CODIGO_INTENTOS);
    return malo;
  }
  _accesoGuardarClave_(L, fila, clave);
  _accesoEscribir_(L, fila, sinCodigo);
  if (destino) {
    // Quien usó el código demostró que ese correo es suyo: desde ahora el correo es de este usuario (y se anota su ficha).
    var suyo = {};
    if (destino.c) suyo.CorreoAcceso = destino.c;
    if (destino.f && !String(_accesoCelda_(L, fila, 'EmpleadoSIC') || '')) suyo.EmpleadoSIC = destino.f;
    try { _accesoEscribir_(L, fila, suyo); } catch (e) {}
    cache.remove(llaveDestino);
  }
  _accesoLimpiar_(L, fila, 'u:' + id);
  _accesoLog_('CLAVE_CREADA', id, 'con el código del correo' + (destino && destino.c ? ' · ese correo queda como su correo de acceso' : ''));
  return { success: true, user: _accesoAbrirSesion_(L, fila) };
}

/**
 * Usa el código de alguien que todavía no tiene usuario. Devuelve null si para ese correo no hay un alta pendiente.
 * El usuario se crea aquí, y no al pedir el código: solo nace el usuario de quien demostró que el correo es suyo.
 */
function _accesoCanjearAlta_(correo, cod, clave) {
  var cache = CacheService.getScriptCache(), k = 'acc_alta_' + _accesoLlave_('alta|' + correo), p = _accesoJson_(cache.get(k));
  if (!p || !p.h || !p.f) return null;
  var malo = { success: false, msg: ACCESO_MSG_CODIGO_MALO }, ficha = p.f.e + '-' + p.f.i;
  var falta = Math.floor((Number(p.x) - _accesoAhora_()) / 1000);
  if (falta <= 0 || Number(p.n) >= ACCESO_CODIGO_INTENTOS) { cache.remove(k); return malo; }
  if (cod.length !== 6 || !_accesoIgual_(_accesoEnvolver_(cod, 'alta|' + correo, ACCESO_ITER_CODIGO, 'c1'), p.h)) {
    p.n = (Number(p.n) || 0) + 1;
    if (p.n >= ACCESO_CODIGO_INTENTOS) cache.remove(k); else cache.put(k, JSON.stringify(p), Math.min(falta + 60, ACCESO_CACHE_S));
    _accesoLog_('CODIGO_MALO', '', 'alta de la ficha ' + ficha + ': intento ' + p.n + ' de ' + ACCESO_CODIGO_INTENTOS);
    return malo;
  }
  var nuevo;
  try {
    nuevo = _accesoCrearUsuario_(p.f, correo);
    _accesoGuardarClave_(nuevo.L, nuevo.fila, clave);
  } catch (e) {
    // El código era bueno y se conserva: la persona puede volver a intentarlo cuando la hoja se deje escribir.
    _accesoLog_('ALTA_ERROR', '', 'ficha ' + ficha + ': ' + String(e && e.message || e).substring(0, 100));
    return { success: false, msg: 'No se pudo crear tu usuario. Avisa a un administrador.' };
  }
  cache.remove(k);
  var id = String(nuevo.L.data[nuevo.fila][0]).trim();
  if (nuevo.creado) {
    _accesoLog_('USUARIO_CREADO', id, 'desde la ficha ' + ficha + ' · almacén ' + ACCESO_ALTA_ALMACENES[p.f.s] + ' · rol ' + ACCESO_ALTA_ROL +
      (nuevo.parecido ? ' · OJO: se llama parecido al usuario ' + nuevo.parecido + ' (¿la misma persona?)' : ''));
  } else {
    _accesoLog_('CLAVE_CREADA', id, 'con el código del correo (su ficha ' + ficha + ' ya tenía usuario)');
  }
  return { success: true, user: _accesoAbrirSesion_(nuevo.L, nuevo.fila) };
}

/**
 * Crea en WMS_Usuarios el usuario de una ficha de empleado: su nombre, su almacén, el rol de almacén, lo mínimo de
 * pantallas, sin clave en texto. El usuario es la empresa y el número de empleado (DPE30): el del ERP no se puede saber
 * todavía, porque en el SIC los usuarios no están ligados a su ficha. Si la ficha ya tiene usuario, devuelve ese.
 * @return {Object} { L, fila, creado, parecido }
 */
function _accesoCrearUsuario_(ficha, correo) {
  var clave = ficha.e + '-' + ficha.i;
  // Las columnas se aseguran antes de tomar el candado (hacerlo dentro lo soltaría).
  var antes = _accesoLibro_();
  ['CorreoAcceso', 'EmpleadoSIC', 'ClaveHashV1'].forEach(function (c) { _accesoColumna_(antes, c); });
  var candado = LockService.getScriptLock();
  try { candado.waitLock(15000); } catch (e) {}
  try {
    var L = _accesoLibro_(), iFicha = L.col('EMPLEADOSIC'), iCorreo = L.col('CORREOACCESO'), i;
    if (iFicha < 0 || iCorreo < 0) throw new Error('faltan las columnas del acceso en ' + SHEET_USUARIOS);
    var usados = {}, parecido = '';
    for (i = 1; i < L.data.length; i++) {
      if (String(L.data[i][iFicha] || '').trim().toUpperCase() === clave) return { L: L, fila: i, creado: false };
      usados[String(L.data[i][0] == null ? '' : L.data[i][0]).trim().toUpperCase()] = true;
      if (!parecido && _accesoMismoNombre_(L.data[i][1], ficha.n)) parecido = String(L.data[i][0]).trim();
    }
    var id = ficha.e + ficha.i, n = 2;
    while (usados[id.toUpperCase()]) { id = ficha.e + ficha.i + '-' + n; n++; }
    var nueva = [];
    for (i = 0; i < L.enc.length; i++) nueva.push('');
    nueva[0] = id;                                                   // UsuarioID
    nueva[1] = ficha.n;                                              // NombreCompleto
    nueva[3] = ACCESO_ALTA_ALMACENES[ficha.s];                       // Almacenes (la clave en texto, columna 2, queda vacía)
    nueva[4] = ACCESO_ALTA_ROL;                                      // Rol
    nueva[5] = true;                                                 // Activo
    nueva[6] = _accesoProp_('ACCESO_ALTA_VISTAS') || ACCESO_ALTA_VISTAS;   // PermisosVista
    nueva[iCorreo] = correo;                                         // su correo de acceso (el de avisos queda vacío: no recibe avisos)
    nueva[iFicha] = clave;
    L.hoja.appendRow(nueva);
    var filaHoja = L.hoja.getLastRow();
    while (L.data.length < filaHoja) L.data.push(nueva.map(function () { return ''; }));
    L.data[filaHoja - 1] = nueva;
    return { L: L, fila: filaHoja - 1, creado: true, parecido: parecido };
  } finally { try { candado.releaseLock(); } catch (e) {} }
}

/**
 * Determina si un usuario puede ver valores en MONEDA (RD$/costos).
 * Regla: columna 'VerMoneda' explícita (TRUE/FALSE) manda; si está vacía, por ROL
 * (ADMIN, GERENCIA, FINANZAS, COMPRAS ven; ALMACEN y demás NO).
 */
function _calcularVerMoneda_(rol, headerRow, userRow) {
  const ROLES_MONEDA = ['ADMIN', 'GERENCIA', 'FINANZAS', 'COMPRAS'];
  const idx = (headerRow || []).findIndex(h => String(h).toUpperCase().trim() === 'VERMONEDA');
  if (idx >= 0) {
    const raw = String(userRow[idx] == null ? '' : userRow[idx]).toUpperCase().trim();
    if (raw === 'TRUE' || raw === 'SI' || raw === 'SÍ' || raw === '1') return true;
    if (raw === 'FALSE' || raw === 'NO' || raw === '0') return false;
  }
  return ROLES_MONEDA.indexOf(String(rol).toUpperCase().trim()) >= 0;
}

/**
 * C6: Determina si un usuario puede USAR las Sugerencias IA.
 * Mismo criterio que moneda por defecto (ADMIN, GERENCIA, FINANZAS, COMPRAS),
 * con override por columna opcional 'VerIA' (TRUE/FALSE) en WMS_Usuarios.
 * Se gatea igual que moneda porque la IA razona sobre datos agregados que
 * incluyen magnitudes financieras; roles de piso (ALMACEN) no la usan.
 */
function _calcularVerIA_(rol, headerRow, userRow) {
  const ROLES_IA = ['ADMIN', 'GERENCIA', 'FINANZAS', 'COMPRAS'];
  const idx = (headerRow || []).findIndex(h => String(h).toUpperCase().trim() === 'VERIA');
  if (idx >= 0) {
    const raw = String(userRow[idx] == null ? '' : userRow[idx]).toUpperCase().trim();
    if (raw === 'TRUE' || raw === 'SI' || raw === 'SÍ' || raw === '1') return true;
    if (raw === 'FALSE' || raw === 'NO' || raw === '0') return false;
  }
  return ROLES_IA.indexOf(String(rol).toUpperCase().trim()) >= 0;
}

/**
 * Server-side: ¿el token de sesión tiene permiso de ver moneda? (no confía en el cliente)
 */
function _tokenPuedeVerMoneda_(token) {
  // Fase 0, tanda 2 (26/11/2026): ya no se cree lo que quedó guardado al entrar; _sesionLeer_ relee la hoja y renueva.
  try { const s = _sesionLeer_(token); return !!(s && s.moneda); } catch (e) { return false; }
}

/**
 * C6 · Server-side: ¿el token de sesión tiene permiso de usar IA? (no confía en el cliente)
 */
function _tokenPuedeVerIA_(token) {
  try { const s = _sesionLeer_(token); return !!(s && s.ia); } catch (e) { return false; }
}

/**
 * Server-side: almacenes permitidos según el token (para validar el scope del Dashboard).
 * Devuelve [] si no hay token válido.
 */
function _tokenAlmacenes_(token) {
  try { const s = _sesionLeer_(token); return s ? s.almacenes.slice() : []; } catch (e) { return []; }
}

/**
 * Recupera los almacenes permitidos para un usuario específico.
 * Útil para filtrar tareas en el backend sin confiar ciegamente en el frontend.
 * * @param {string} usuarioId 
 * @return {Array<string>} Lista de IDs de almacén (ej: ['101', '102'])
 */
function getPermisosUsuario_(usuarioId) {
  const ss = getWmsSheet_();
  const hoja = ss.getSheetByName(SHEET_USUARIOS);
  if (!hoja) return [];
  
  const data = hoja.getDataRange().getValues();
  const targetUser = limpiarID_(usuarioId); // De Config.gs
  
  const user = data.find(r => limpiarID_(r[0]) === targetUser);
  
  // Si existe y está activo (Col 5) -> retornar Almacenes (Col 3)
  if (user && user[5]) {
    const rawAlm = String(user[3] || '').trim();
    if (rawAlm.includes(',')) {
      return rawAlm.split(',').map(s => s.trim()).filter(Boolean);
    } else {
      // Número concatenado (p.ej. 101102 → ["101","102"])
      return rawAlm.match(/\d{3}/g) || (rawAlm ? [rawAlm] : []);
    }
  }

  return [];
}

/**
 * Obtiene los emails de los usuarios para notificaciones.
 * CORREGIDO: Busca específicamente la columna 'EmailNotificacion'.
 */
function getEmailsPorAlmacen_(almacenId) {
  const ss = getWmsSheet_();
  const hoja = ss.getSheetByName('WMS_Usuarios');
  if (!hoja) {
    Logger.log("❌ Error: No se encuentra la hoja WMS_Usuarios");
    return [];
  }
  
  const data = hoja.getDataRange().getValues();
  if (data.length <= 1) return [];

  // 1. Mapeo dinámico de columnas (para evitar errores si mueves columnas)
  const headers = data[0].map(h => String(h).toUpperCase().trim());
  const idxEmail = headers.indexOf('EMAILNOTIFICACION'); // Nombre exacto de tu columna (col H)
  const idxAlmacen = headers.indexOf('ALMACENES');
  const idxRol = headers.indexOf('ROL');
  const idxActivo = headers.indexOf('ACTIVO');

  if (idxEmail === -1) {
    Logger.log("❌ Error: No se encuentra la columna 'EmailNotificacion' en WMS_Usuarios");
    return [];
  }

  const emails = [];
  const target = String(almacenId).trim();

  // 2. Recorrer filas
  for (let i = 1; i < data.length; i++) {
    const row = data[i];
    
    // Verificar si está activo (True o "TRUE")
    const isActive = (row[idxActivo] === true || String(row[idxActivo]).toUpperCase() === 'TRUE');
    
    if (isActive) {
      const rol = String(row[idxRol]).toUpperCase();
      const permisosStr = String(row[idxAlmacen]);
      
      // Lógica: Es Admin O tiene el almacén en su lista (ej: "101,102" o número 101102)
      const almList = permisosStr.includes(',')
        ? permisosStr.split(',').map(s => s.trim())
        : (permisosStr.match(/\d{3}/g) || [permisosStr]);
      const tieneAcceso = (rol === 'ADMIN') || almList.includes(target);
      
      if (tieneAcceso) {
        const mail = String(row[idxEmail]).trim();
        if (mail && mail.includes('@')) {
          emails.push(mail);
        }
      }
    }
  }
  
  const unicos = [...new Set(emails)];
  Logger.log(`📧 Emails encontrados para almacén ${almacenId}: ${unicos.join(', ')}`);
  return unicos;
}

function probarNuevoWebService() {
  // La URL sale de las propiedades, no escrita aqui: antes esta funcion de prueba
  // seguia apuntando al servidor viejo aunque el proyecto ya estuviera migrado.
  const _base = PropertiesService.getScriptProperties().getProperty('WS_URL_DPE');
  if (!_base) throw new Error("Falta la propiedad 'WS_URL_DPE'. Corre «Configurar conexión SIC» en el menú del libro.");
  const url = _base + "/ExecSpDataSet";
  const miConsultaSQL = "SELECT TOP 5 ArticuloID, Nombre FROM TinvArticulos";
  
  const payload = {
    "conn": "1", 
    "tSQL": miConsultaSQL // Nombre del parámetro corregido
  };

  const options = {
    "method": "post",
    "contentType": "application/x-www-form-urlencoded", 
    "payload": payload,
    "muteHttpExceptions": true,
    "validateHttpsCertificates": false 
  };

  try {
    const response = UrlFetchApp.fetch(url, options);
    Logger.log("Código de estado: " + response.getResponseCode());
    
    const xmlRespuesta = response.getContentText();
    Logger.log("Respuesta XML: " + xmlRespuesta);
    
  } catch (e) {
    Logger.log("Error de conexión: " + e.message);
  }
}
