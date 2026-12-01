/**
 * ============================================================================
 * Controller_Mando.js — El Centro de mando, M1 «Ver» (25/11/2026)
 * ============================================================================
 * Plan: planificacion/centro-de-mando/plan.md. Lo que toca de lo que ya existía: planificacion/centro-de-mando/choques_fase0.md.
 *
 * QUÉ HACE
 *
 *   El cierre (cierre_semanal/mando.py) deja en Drive un archivo, centro_mando.json, en cada revisión. Aquí:
 *     1. EL CARGADOR lo lee con su propio disparador y lo guarda en dos hojas: WMS_Alertas (un renglón por caso) y
 *        WMS_KPI_Diario (la foto de los indicadores). El cierre nunca escribe en el WMS.
 *     2. LAS PORTADAS se arman de esas hojas, una por nivel, SOLO PARA MIRAR: 3 Encargado de Almacén, 4 Coordinador,
 *        5 Encargado de Sucursal, 6 Directiva y Admin · Repartir. Nadie toma, firma ni resuelve nada todavía (eso es M2).
 *
 * LA REGLA DE TODO «mando*» (no se negocia)
 *
 *   - Cada función pública valida el token EN EL SERVIDOR, con lo mismo que usan hoy el Dashboard y «Usuarios y roles»
 *     (la caché wms_tok_<token>) y releyendo la fila del usuario. Sin token válido NO DEVUELVE NADA.
 *   - Filtra por los almacenes del usuario, salvo el nivel 6 y el Admin, que ven todo.
 *   - A los niveles 1 a 3 no les manda NINGÚN monto ni los topes de firma: la portada se arma sin ellos y, por si acaso,
 *     _mandoSinDinero_ los borra del objeto antes de devolverlo. No basta con no pintarlos.
 *   - El Admin (usuarios de ADMIN_USUARIOS: 1 y 2) ve «Repartir» y puede abrir cualquier portada EN LECTURA.
 *   - El Centro de mando se abre por NIVEL (columna «Nivel» de WMS_Usuarios). Un usuario sin nivel no lo ve. Los niveles
 *     1 y 2 no tienen portada aquí: su día vive en la mini app del servicio de recepción.
 *   - M1 no escribe nada, salvo el cargador (las dos hojas y su estado). No consulta el SIC.
 *   - El día que exista _sesion_ (Fase 0), _mandoSesion_ pasa a usarla, en la subida que se coordine.
 *
 * DE DÓNDE LEE EL ARCHIVO
 *
 *   De la carpeta de la propiedad MANDO_FOLDER_ID. Si no existe, de la subcarpeta «centro_mando» de la carpeta de las
 *   instantáneas (EXPORT_FOLDER_ID): así el clon no necesita ninguna propiedad nueva.
 *
 * SI ALGO LLEGA MAL
 *
 *   Un archivo roto, o de otra versión de formato, NO se carga: las hojas se quedan con lo último bueno y queda anotado
 *   (MANDO_ESTADO.falla). Si el dato tiene más de una hora, cada portada lo avisa: es el caso de la laptop apagada.
 *
 * LOS VENCIDOS Y EL REZAGO (decisión del 25/11/2026)
 *
 *   «Críticos vencidos» (meta 0) NO cuenta el rezago: es lo crítico del día a día que pasó su plazo. El rezago va aparte,
 *   con sus críticos y con el avance de su tanda (tanda_total y tanda_cerrados; valen 0 mientras el cierre no tenga fecha
 *   de arranque). Las cuentas las hace el cierre y llegan en el archivo: aquí no se recalculan.
 *
 * EL CUIDADO DEL CARGADOR
 *
 *   mandoAdmin (solo el Admin): el estado, cargar ahora y quitar el reloj (el disparador). En la pantalla va abajo, en la
 *   sección «Mantenimiento», cerrada; la portada no lo pide: se consulta al abrir esa sección.
 *   El reloj NO se instala desde la pantalla (dirección, 01/12/2026): uno creado desde el web app queda amarrado a la
 *   versión publicada ese día. Se instala desde el menú del libro. «Mantenimiento» enseña cuándo corrió por última vez
 *   y qué versión corre: cada subida trae un sello (WMS_Sello.js) y el reloj anota el suyo en cada vuelta.
 *
 * LAS FUNCIONES QUE TERMINAN EN «_» NO SE PUEDEN LLAMAR DESDE EL NAVEGADOR.
 * ============================================================================
 */

var MANDO_FORMATO = 2;             // 2 (25/11/2026): «criticos_vencidos» ya no cuenta el rezago; llegan rezago_criticos y la tanda
var MANDO_ARCHIVO = 'centro_mando.json';
var MANDO_SUBCARPETA = 'centro_mando';
var MANDO_PROP_CARPETA = 'MANDO_FOLDER_ID';
var MANDO_PROP_ESTADO = 'MANDO_ESTADO';
var MANDO_CONFIRMA_QUITAR = 'QUITAR';       // lo que la página manda cuando el Admin confirmó que quiere quitar el reloj
var MANDO_PROP_DISPARO = 'MANDO_DISPARO';   // cuándo corrió el disparador por última vez y con qué código (aparte del estado: lo escribe otra ejecución)
var MANDO_HOJA_CASOS = 'WMS_Alertas';
var MANDO_HOJA_KPI = 'WMS_KPI_Diario';
var MANDO_VIEJO_MIN = 60;          // con el dato más viejo que esto, la portada avisa
var MANDO_CADA_MIN = 5;            // cada cuánto mira el disparador si hay archivo nuevo
var MANDO_DISPARADOR = 'mandoCargarPublicacion';
var MANDO_COL_CASOS = ['CasoID', 'Regla', 'Tipo', 'QuePaso', 'Edificio', 'AlmacenID', 'Area', 'Referencia', 'Producto', 'Productos', 'Diferencia',
  'Detectado', 'HorasHabiles', 'Plazo', 'VenceEn', 'Vencido', 'Rezago', 'Critico', 'Naturaleza', 'Monto', 'EnEsperaDe', 'NivelActual', 'ConResponsable'];
var MANDO_COL_KPI = ['Fecha', 'AlmacenID', 'Dimension', 'Clave', 'Indicador', 'Valor', 'Meta', 'Numerador', 'Denominador'];
var MANDO_KPI_LEER = 900;          // los últimos renglones de WMS_KPI_Diario que se leen para una portada (la foto de hoy va al final)
// Las portadas ya armadas se guardan en la caché del script hasta la carga siguiente (o 6 horas). La sal cambia cuando cambia
// lo que lleva una portada: así una versión nueva de este archivo no sirve lo que armó la anterior.
var MANDO_CACHE_SAL = 'p1';
var MANDO_CACHE_SEG = 21600;
var MANDO_CACHE_MAX = 80000;       // la caché no guarda textos de más de 100 KB: una portada más grande se arma cada vez
var MANDO_INDICADORES = [['abiertos', 'Casos abiertos'], ['criticos', 'Críticos'], ['vencidos', 'Vencidos'], ['criticos_vencidos', 'Críticos vencidos, sin el rezago'],
  ['rezago', 'Rezago'], ['rezago_criticos', 'Rezago: críticos'], ['tanda_total', 'Tanda del rezago: casos'], ['tanda_cerrados', 'Tanda del rezago: ya cerrados'],
  ['del_dia', 'Del día a día'], ['perdida_casos', 'Casos de pérdida'], ['perdida_rd', 'Pérdida abierta, RD$'],
  ['por_cerrar_casos', 'Casos por cerrar'], ['por_cerrar_rd', 'Por cerrar, RD$'], ['con_responsable', 'Casos con responsable'],
  ['en_espera_casos', 'Casos en espera de política'], ['en_espera_rd', 'En espera de política, RD$']];
var MANDO_PORTADAS = ['encargado', 'coordinador', 'sucursal', 'directiva', 'repartir'];
var MANDO_PORTADA_DE = { 3: 'encargado', 4: 'coordinador', 5: 'sucursal', 6: 'directiva' };
var MANDO_NIVEL_DE = { encargado: 3, coordinador: 4, sucursal: 5, directiva: 6, repartir: 0 };
var MANDO_EDIFICIO_DE = { '101': '101', '102': '101' };      // el 101 y el 102 son un mismo edificio
var MANDO_ORDEN_EDIFICIOS = ['101', '202', '203'];

// ── Piezas ───────────────────────────────────────────────────────────────────

function _mandoTxt_(v) {
  if (v instanceof Date) return Utilities.formatDate(v, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm');
  return String(v == null ? '' : v).trim();
}
function _mandoNum_(v) { return (v === '' || v === null || v === undefined || isNaN(Number(v))) ? null : Number(v); }
function _mandoSi_(v) { return v === true || String(v).toUpperCase() === 'TRUE'; }
/** Un texto para la hoja: con apóstrofo delante, para que Sheets no lo vuelva fecha, número ni fórmula. */
function _mandoT_(s) { s = String(s == null ? '' : s); return s === '' ? '' : "'" + s; }
function _mandoN_(x) { var n = _mandoNum_(x); return n === null ? '' : n; }

function _mandoEstado_() {
  var raw = PropertiesService.getScriptProperties().getProperty(MANDO_PROP_ESTADO), e = null;
  try { e = raw ? JSON.parse(raw) : null; } catch (err) { e = null; }
  return (e && typeof e === 'object') ? e : {};
}
function _mandoGuardarEstado_(e) { PropertiesService.getScriptProperties().setProperty(MANDO_PROP_ESTADO, JSON.stringify(e)); }

/** El edificio de un almacén (el 101 y el 102 van juntos). */
function _mandoEdificio_(almacen) { var a = String(almacen == null ? '' : almacen).trim(); return MANDO_EDIFICIO_DE[a] || a; }
/** Los edificios de una lista de almacenes, sin repetir y en el orden de siempre. */
function _mandoEdificios_(almacenes) {
  var vistos = {}, out = [];
  (almacenes || []).forEach(function (a) { var e = _mandoEdificio_(a); if (e && !vistos[e]) { vistos[e] = 1; out.push(e); } });
  return out.sort(function (a, b) {
    var i = MANDO_ORDEN_EDIFICIOS.indexOf(a), j = MANDO_ORDEN_EDIFICIOS.indexOf(b);
    return (i < 0 ? 99 : i) - (j < 0 ? 99 : j) || (a < b ? -1 : a > b ? 1 : 0);
  });
}

// ── La sesión ────────────────────────────────────────────────────────────────

/**
 * El usuario de la sesión, releído de la hoja: {id, nivel, admin, almacenes, edificios} o null (sin token, sesión vencida,
 * usuario inactivo). Es la única puerta de las funciones públicas de este archivo.
 */
function _mandoSesion_(token, pasos) {
  // Fase 0, tanda 2 (26/11/2026): la sesión la lee _sesionLeer_, como en todo el WMS (relee al usuario y la renueva).
  // pasos (opcional): se llena con lo que tardó cada parte de leer la sesión; lo usa la llamada vacía ('eco') para medir.
  var s = _sesionLeer_(token, pasos);
  if (!s) return null;
  var admin = _usuAdmins_().indexOf(String(s.id).toUpperCase()) >= 0 && s.rol === 'ADMIN';
  return { id: s.id, nivel: s.nivel || 0, admin: admin, almacenes: s.almacenes, edificios: _mandoEdificios_(s.almacenes) };
}

/** Qué portada le toca: la de su nivel; el Admin, la que pida (en lectura) o «Repartir». '' = no tiene. */
function _mandoCualPortada_(s, pedida) {
  pedida = String(pedida == null ? '' : pedida);
  if (s.admin && MANDO_PORTADAS.indexOf(pedida) >= 0) return pedida;
  return MANDO_PORTADA_DE[s.nivel] || (s.admin ? 'repartir' : '');
}

// ── El cargador ──────────────────────────────────────────────────────────────

function _mandoCarpeta_() {
  var p = PropertiesService.getScriptProperties(), id = String(p.getProperty(MANDO_PROP_CARPETA) || '').trim();
  if (id) return DriveApp.getFolderById(id);
  var exp = String(p.getProperty(EXPORT_PROP_CARPETA) || '').trim();
  if (!exp) throw new Error('falta la propiedad ' + MANDO_PROP_CARPETA + ' (o ' + EXPORT_PROP_CARPETA + ' con la subcarpeta «' + MANDO_SUBCARPETA + '»)');
  var it = DriveApp.getFolderById(exp).getFoldersByName(MANDO_SUBCARPETA);
  if (!it.hasNext()) throw new Error('no existe la subcarpeta «' + MANDO_SUBCARPETA + '» en la carpeta de las instantáneas');
  return it.next();
}

/** El archivo más nuevo de la carpeta: {archivo, actualizado (ms)} o null. */
function _mandoArchivo_(carpeta) {
  var it = carpeta.getFilesByName(MANDO_ARCHIVO), mejor = null, t = -1;
  while (it.hasNext()) {
    var f = it.next(), u = 0;
    try { u = f.getLastUpdated().getTime(); } catch (e) { u = 0; }
    if (u > t) { mejor = f; t = u; }
  }
  return mejor ? { archivo: mejor, actualizado: t } : null;
}

/** null si lo leído sirve; si no, por qué no. */
function _mandoRevisar_(d) {
  if (!d || typeof d !== 'object' || Array.isArray(d)) return 'no trae lo que se espera';
  if (d.formato !== MANDO_FORMATO) return 'es de otra versión de formato (trae la ' + String(d.formato).substring(0, 12) + ' y este WMS entiende la ' + MANDO_FORMATO + ')';
  if (!Array.isArray(d.casos) || !d.revision || !_mandoNum_(d.revision.hora_ms) || !d.revision.hora || !d.kpi_edificio || !d.kpi_edificio.todos ||
      !d.movimiento || !Array.isArray(d.movimiento.dias) || !d.linea_base || !d.montos || !Array.isArray(d.edificios)) return 'le faltan bloques';
  for (var i = 0; i < d.casos.length; i++) if (!d.casos[i] || !d.casos[i].id || !d.casos[i].que) return 'trae un caso sin número o sin texto (el ' + (i + 1) + ')';
  return null;
}

function _mandoHoja_(nombre, columnas) {
  var ss = getWmsSheet_(), h = ss.getSheetByName(nombre);
  if (!h) { h = ss.insertSheet(nombre); try { h.setFrozenRows(1); } catch (e) {} }
  return h;
}

/** Escribe `filas` desde la fila `desde` y deja en blanco lo que hubiera debajo: una sola escritura, sin borrar antes. */
function _mandoPoner_(hoja, desde, filas, ancho) {
  var total = Math.max(filas.length, hoja.getLastRow() - desde + 1);
  if (total <= 0) return;
  var m = filas.slice();
  while (m.length < total) { var vacia = []; for (var k = 0; k < ancho; k++) vacia.push(''); m.push(vacia); }
  var hay = hoja.getMaxRows();
  if (desde + total - 1 > hay) hoja.insertRowsAfter(hay, desde + total - 1 - hay);
  hoja.getRange(desde, 1, total, ancho).setValues(m);
}

function _mandoFilaDeCaso_(c) {
  return [_mandoT_(c.id), _mandoT_(c.regla), _mandoT_(c.tipo), _mandoT_(c.que), _mandoT_(c.edificio), _mandoN_(c.almacen), _mandoT_(c.area), _mandoT_(c.ref),
    _mandoT_(c.producto), _mandoN_(c.productos), _mandoN_(c.dif), _mandoT_(c.detectado), _mandoN_(c.horas), _mandoT_(c.plazo), _mandoN_(c.vence_en),
    c.vencido === true, c.rezago === true, c.critico === true, _mandoT_(c.naturaleza), _mandoN_(c.monto), _mandoT_(c.en_espera_de), _mandoN_(c.nivel_actual),
    c.con_responsable === true];
}

function _mandoCasoDeFila_(r) {
  return { id: _mandoTxt_(r[0]), regla: _mandoTxt_(r[1]), tipo: _mandoTxt_(r[2]), que: _mandoTxt_(r[3]), edificio: _mandoTxt_(r[4]), almacen: _mandoNum_(r[5]),
    area: _mandoTxt_(r[6]), ref: _mandoTxt_(r[7]), producto: _mandoTxt_(r[8]), productos: _mandoNum_(r[9]) || 0, dif: _mandoNum_(r[10]), detectado: _mandoTxt_(r[11]),
    horas: _mandoNum_(r[12]) || 0, plazo: _mandoTxt_(r[13]), vence_en: _mandoNum_(r[14]) || 0, vencido: _mandoSi_(r[15]), rezago: _mandoSi_(r[16]),
    critico: _mandoSi_(r[17]), naturaleza: _mandoTxt_(r[18]), monto: _mandoNum_(r[19]) || 0, en_espera_de: _mandoTxt_(r[20]), nivel_actual: _mandoNum_(r[21]) || 0,
    con_responsable: _mandoSi_(r[22]) };
}

/** La foto de los indicadores como renglones de WMS_KPI_Diario: primero los de cada edificio (son la historia), después lo demás. */
function _mandoFilasKpi_(d) {
  var fecha = _mandoT_(String(d.revision.hora).substring(0, 10)), edificio = [], otros = [];
  var fila = function (alm, dim, clave, ind, valor, meta, num, den) {
    return [fecha, _mandoT_(alm), dim, _mandoT_(clave), _mandoT_(ind), typeof valor === 'string' ? _mandoT_(valor) : _mandoN_(valor),
      _mandoN_(meta), _mandoN_(num), _mandoN_(den)];
  };
  var claves = Object.keys(d.kpi_edificio).filter(function (k) { return k !== 'todos'; });
  _mandoEdificios_(claves).concat(['todos']).forEach(function (ed) {
    var k = d.kpi_edificio[ed] || {};
    MANDO_INDICADORES.forEach(function (ind) {
      var c = ind[0], meta = c === 'criticos_vencidos' ? 0 : (c === 'con_responsable' ? 100 : '');
      edificio.push(fila(ed, 'edificio', c, ind[1], k[c], meta, c === 'con_responsable' ? k[c] : '', c === 'con_responsable' ? k.abiertos : ''));
    });
  });
  var mv = d.movimiento;
  otros.push(fila('todos', 'movimiento', 'ventana', 'desde', String(mv.desde || '')), fila('todos', 'movimiento', 'ventana', 'hasta', String(mv.hasta || '')));
  (mv.dias || []).forEach(function (x) {
    otros.push(fila('todos', 'movimiento', x.dia, 'dia', 1));
    ['nacen', 'nacen_criticos', 'cierran'].forEach(function (que) {
      Object.keys(x[que] || {}).forEach(function (ed) { otros.push(fila(ed, 'movimiento', x.dia, que, x[que][ed])); });
    });
  });
  ['siguen', 'siguen_criticos'].forEach(function (que) {
    Object.keys(mv[que] || {}).forEach(function (ed) { otros.push(fila(ed, 'movimiento', 'siguen', que, mv[que][ed])); });
  });
  var lb = d.linea_base;
  ['fecha', 'periodo', 'fuente', 'nota_merma'].forEach(function (k) { otros.push(fila('todos', 'linea_base', 'texto', k, String(lb[k] == null ? '' : lb[k]))); });
  Object.keys(lb.metas || {}).forEach(function (k) { otros.push(fila('todos', 'linea_base', 'meta', k, lb.metas[k])); });
  Object.keys(lb.total || {}).forEach(function (k) {
    var v = lb.total[k];
    if (Array.isArray(v)) otros.push(fila('todos', 'linea_base', 'total', k, '', '', v[0], v[1])); else otros.push(fila('todos', 'linea_base', 'total', k, v));
  });
  Object.keys(lb.edificio || {}).forEach(function (ed) {
    Object.keys(lb.edificio[ed]).forEach(function (k) { otros.push(fila(ed, 'linea_base', 'edificio', k, lb.edificio[ed][k])); });
  });
  (lb.faltantes || []).forEach(function (x) { otros.push(fila('todos', 'linea_base', 'faltantes', x.articulo, x.rd, '', x.lineas)); });
  (lb.repiten || []).forEach(function (x) { otros.push(fila('todos', 'linea_base', 'repiten', x.articulo, x.veces)); });
  (lb.senales || []).forEach(function (x) { otros.push(fila('todos', 'linea_base', 'senal:' + x.clave, x.texto, x.rd, '', x.lineas)); });
  (lb.meses || []).forEach(function (x) { otros.push(fila('todos', 'linea_base', 'meses', x.mes, x.rd)); });
  return edificio.concat(otros);
}

function _mandoEscribirCasos_(d) {
  var hoja = _mandoHoja_(MANDO_HOJA_CASOS), filas = [MANDO_COL_CASOS.slice()];
  d.casos.forEach(function (c) { filas.push(_mandoFilaDeCaso_(c)); });
  _mandoPoner_(hoja, 1, filas, MANDO_COL_CASOS.length);
}

/**
 * La foto de hoy va al final de WMS_KPI_Diario y se reescribe en cada carga. Los renglones «edificio» de los días anteriores
 * quedan arriba, sin tocarse: son la historia que usará M4. Lo demás (movimiento y línea base) solo existe en la foto de hoy.
 */
function _mandoEscribirKpi_(d, filasKpi) {
  var hoja = _mandoHoja_(MANDO_HOJA_KPI), ancho = MANDO_COL_KPI.length, fecha = String(d.revision.hora).substring(0, 10);
  if (hoja.getLastRow() < 1) hoja.getRange(1, 1, 1, ancho).setValues([MANDO_COL_KPI.slice()]);
  var ultima = hoja.getLastRow(), previas = ultima > 1 ? hoja.getRange(2, 1, ultima - 1, 3).getValues() : [], desde = 2 + previas.length;
  for (var i = 0; i < previas.length; i++) {
    if (_mandoTxt_(previas[i][2]) !== 'edificio' || _mandoTxt_(previas[i][0]).substring(0, 10) === fecha) { desde = 2 + i; break; }
  }
  _mandoPoner_(hoja, desde, filasKpi || _mandoFilasKpi_(d), ancho);
}

function _mandoFalla_(estado, texto, ahora, archivoMs) {
  estado.falla = String(texto).substring(0, 240);
  estado.falla_ms = ahora;
  estado.falla_archivo_ms = archivoMs || 0;
  _mandoGuardarEstado_(estado);
  Logger.log('[Centro de mando] no se cargó: ' + estado.falla);
  return { ok: false, nuevo: false, texto: 'No se cargó: ' + estado.falla + '. Se queda lo último bueno.' };
}

/**
 * Lee el archivo y, si es nuevo y sirve, lo guarda en las dos hojas dentro del candado del script (un instante).
 * Devuelve {ok, nuevo, texto}. Nunca lanza: lo que falle queda anotado y las hojas se quedan con lo último bueno.
 */
function _mandoCargar_() {
  var ahora = _accesoAhora_(), estado = _mandoEstado_(), leido = null;
  try { leido = _mandoArchivo_(_mandoCarpeta_()); }
  catch (err) { return _mandoFalla_(estado, 'no se pudo abrir la carpeta del Centro de mando (' + String(err && err.message || err).substring(0, 120) + ')', ahora, 0); }
  if (!leido) return _mandoFalla_(estado, 'no hay ningún ' + MANDO_ARCHIVO + ' en la carpeta', ahora, 0);
  if (estado.archivo_ms && leido.actualizado === estado.archivo_ms) return { ok: true, nuevo: false, texto: 'Sin archivo nuevo desde la última carga.' };
  if (estado.falla_archivo_ms && leido.actualizado === estado.falla_archivo_ms) return { ok: false, nuevo: false, texto: 'El archivo sigue siendo el que no se pudo cargar: ' + estado.falla };
  var d = null;
  try { d = JSON.parse(leido.archivo.getBlob().getDataAsString()); }
  catch (err) { return _mandoFalla_(estado, 'el archivo llegó roto (no se puede leer)', ahora, leido.actualizado); }
  var mal = _mandoRevisar_(d);
  if (mal) return _mandoFalla_(estado, 'el archivo ' + mal, ahora, leido.actualizado);
  if (estado.hora_ms && Number(d.revision.hora_ms) < Number(estado.hora_ms)) {
    return _mandoFalla_(estado, 'el archivo es de una revisión más vieja que la que ya está cargada', ahora, leido.actualizado);
  }
  // La portada lee solo los últimos MANDO_KPI_LEER renglones de WMS_KPI_Diario: una foto más grande se leería cortada.
  var filasKpi = _mandoFilasKpi_(d);
  if (filasKpi.length > MANDO_KPI_LEER) {
    return _mandoFalla_(estado, 'el archivo trae más indicadores (' + filasKpi.length + ') de los que este WMS lee (' + MANDO_KPI_LEER + ')', ahora, leido.actualizado);
  }
  var candado = LockService.getScriptLock();
  if (!candado.tryLock(8000)) return { ok: false, nuevo: false, texto: 'El WMS está ocupado: se carga en la próxima vuelta.' };
  try {
    _mandoEscribirCasos_(d);
    _mandoEscribirKpi_(d, filasKpi);
    _mandoGuardarEstado_({
      formato: d.formato, hora: String(d.revision.hora), hora_ms: Number(d.revision.hora_ms), ejecucion: d.revision.ejecucion, cada_min: Number(d.revision.cada_min) || 30,
      fecha: String(d.revision.hora).substring(0, 10), archivo_ms: leido.actualizado, cargado_ms: ahora, casos: d.casos.length,
      fecha_arranque: String(d.fecha_arranque || ''), plazo_dias: Number(d.plazo_dias) || 7, rezago_dias: Number(d.rezago_dias) || 10,
      topes: (d.montos.topes || []).map(Number), edificios: d.edificios.map(function (e) { return { id: String(e.id), nombre: String(e.nombre) }; }),
      linea_base: String((d.linea_base || {}).fecha || ''),
      falla: '', falla_ms: 0, falla_archivo_ms: 0
    });
  } catch (err) {
    return _mandoFalla_(estado, 'no se pudieron escribir las hojas (' + String(err && err.message || err).substring(0, 120) + ')', ahora, 0);
  } finally { try { candado.releaseLock(); } catch (e) {} }
  _mandoCalentar_();      // las portadas de siempre quedan armadas con esta carga: abrir una no espera a leer las hojas
  return { ok: true, nuevo: true, texto: 'Cargada la revisión de las ' + String(d.revision.hora).substring(11, 16) + ': ' + d.casos.length + ' casos.' };
}

/**
 * ¿La llamó un disparador de verdad? Hay dos maneras de saberlo:
 *   1. El disparador que dice ser existe en el proyecto y es el del Centro de mando (_mandoPorLista_). Pide el permiso de
 *      disparadores.
 *   2. Si el proyecto no tiene ese permiso (el WMS original declara los suyos a mano y no lo trae): por el sobre
 *      (_mandoPorSobre_).
 */
function _mandoEsDisparo_(e) {
  if (!e || typeof e !== 'object' || !e.triggerUid) return { pasa: false, lista: null, sobre: false };
  var lista = _mandoPorLista_(e), sobre = _mandoPorSobre_(e);
  return { pasa: lista === null ? sobre : lista, lista: lista, sobre: sobre };   // qué dijo cada manera, y cuál manda
}
/** La primera manera: true o false; null si este proyecto no deja mirar sus disparadores. */
function _mandoPorLista_(e) {
  var lista = null;
  try { lista = ScriptApp.getProjectTriggers(); } catch (err) { return null; }
  return lista.some(function (t) { return t.getHandlerFunction() === MANDO_DISPARADOR && String(t.getUniqueId()) === String(e.triggerUid); });
}
/**
 * La segunda manera: el sobre que Apps Script le arma a un disparador trae `authMode` como un valor suyo, un objeto que se
 * escribe «FULL». El navegador solo puede mandar textos, números, listas y objetos simples, y ninguno de esos se escribe
 * «FULL» siendo objeto.
 */
function _mandoPorSobre_(e) {
  try {
    var a = e.authMode;
    return !!a && typeof a === 'object' && !Array.isArray(a) && String(a) === 'FULL';
  } catch (err) { return false; }
}
/** Cómo venía el sobre del disparador, en pocas letras (para decirlo si un día llega distinto). */
function _mandoSobre_(e) {
  try { return (typeof e.authMode) + ':' + String(e.authMode).substring(0, 20) + (Array.isArray(e.authMode) ? ':lista' : ''); } catch (err) { return 'ilegible'; }
}

/**
 * Lo que corre el disparador. Es pública porque un disparador la tiene que encontrar, pero SOLO hace algo si la llama su
 * disparador: desde el navegador no carga nada ni devuelve datos. El Admin carga a mano con mandoAdmin(token, 'cargar').
 *
 * En cada disparo que pasa la guardia se anota cuándo fue y qué dice LA SEGUNDA MANERA de ese mismo sobre (`vale`), aunque
 * haya pasado por la primera: así, donde las dos funcionan (el clon), se comprueba con un disparador de verdad la que
 * usará un proyecto sin permiso de disparadores (el original). «Mantenimiento» lo enseña como «Señal del disparador».
 */
function mandoCargarPublicacion(e) {
  var g = _mandoEsDisparo_(e);
  if (!g.pasa) return null;
  try {
    PropertiesService.getScriptProperties().setProperty(MANDO_PROP_DISPARO,
      JSON.stringify({ ms: _accesoAhora_(), sobre: _mandoSobre_(e), vale: g.sobre, lista: g.lista, sello: _mandoSello_() }));
  } catch (err) { /* anotar el disparo no es motivo para no cargar */ }
  return _mandoCargar_().texto;
}

/**
 * El sello del código que está corriendo: «AAAA-MM-DD HH:MM:SS versión», el momento de la subida. Lo escribe quien sube,
 * en WMS_Sello.js. Vacío si esa subida no lo trajo. El reloj corre el código con que se instaló (el del editor, si se
 * instaló desde el libro; una versión publicada, si se creó desde el web app): por eso su sello puede no ser el de la página.
 */
function _mandoSello_() { return (typeof WMS_SELLO === 'string') ? WMS_SELLO.substring(0, 40) : ''; }

function _mandoDisparadores_() {
  return ScriptApp.getProjectTriggers().filter(function (t) { return t.getHandlerFunction() === MANDO_DISPARADOR; });
}

/** El instalador propio del Centro de mando (instalarTriggers no se toca). Se puede correr las veces que haga falta. */
function _mandoInstalarDisparador_() {
  _mandoDisparadores_().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger(MANDO_DISPARADOR).timeBased().everyMinutes(MANDO_CADA_MIN).create();
  return 'Disparador del Centro de mando instalado: mira si hay archivo nuevo cada ' + MANDO_CADA_MIN + ' minutos.';
}

/** Quita el reloj y lo deja anotado en WMS_Auditoria, a nombre de quien lo quitó (dirección, 01/12/2026). */
function _mandoQuitarDisparador_(usuarioId) {
  var l = _mandoDisparadores_(), anotado = true;
  l.forEach(function (t) { ScriptApp.deleteTrigger(t); });
  try {
    _conCandado_(function () {
      _auditar_(usuarioId || 'ADMIN', 'mando_quitar_reloj', { campo: 'Reloj del Centro de mando', antes: l.length + ' instalado(s)', despues: 'ninguno',
                                                              motivo: 'Quitado desde «Mantenimiento». Se reinstala desde el menú del libro.' });
      return { success: true };
    });
  } catch (e) { anotado = false; }
  return 'Relojes del Centro de mando retirados: ' + l.length + '. Para volver a ponerlo: el menú del libro.' +
    (anotado ? '' : ' OJO: no se pudo anotar en WMS_Auditoria.');
}

/** Cómo está el cargador, sin direcciones ni números de carpeta. */
function _mandoDiagnostico_() {
  var e = _mandoEstado_(), carpeta = 'sí', disparadores = 0, d = null;
  try { _mandoCarpeta_(); } catch (err) { carpeta = 'NO: ' + String(err && err.message || err).substring(0, 140); }
  try { disparadores = _mandoDisparadores_().length; } catch (err) { disparadores = -1; }   // -1: el proyecto no tiene permiso de mirar sus disparadores
  try { d = JSON.parse(PropertiesService.getScriptProperties().getProperty(MANDO_PROP_DISPARO) || 'null'); } catch (err) { d = null; }
  var ms = d && Number(d.ms) ? Number(d.ms) : 0;
  return { carpeta: carpeta, disparadores: disparadores, cargado_ms: e.cargado_ms || 0, hora: e.hora || '', casos: e.casos || 0, falla: e.falla || '', falla_ms: e.falla_ms || 0,
    disparo_ms: ms, disparo: ms ? Utilities.formatDate(new Date(ms), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss') : '', hace_min: ms ? Math.round((_accesoAhora_() - ms) / 60000) : null,
    sobre: d && d.sobre ? String(d.sobre).substring(0, 40) : '',
    // Qué código corrió el reloj en su última vuelta y cuál corre esta página (dirección, 01/12/2026: «Mantenimiento enseña
    // cuándo corrió el reloj por última vez y qué versión corre»). Un reloj de antes de esta función no anota sello.
    reloj_sello: ms && d.sello ? String(d.sello).substring(0, 40) : '', pagina_sello: _mandoSello_(),
    // La señal del disparador: qué dijo la segunda manera de la guardia la última vez que corrió (null si todavía no ha corrido).
    senal: !ms ? null : (d.vale === true || (d.vale === undefined && d.sobre === 'object:FULL')),
    cada_min: MANDO_CADA_MIN };
}

// ── Lo que lee una portada ───────────────────────────────────────────────────

function _mandoLeerCasos_() {
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_CASOS), out = [];
  if (!h || h.getLastRow() < 2) return out;
  var v = h.getRange(2, 1, h.getLastRow() - 1, MANDO_COL_CASOS.length).getValues();
  for (var i = 0; i < v.length; i++) if (_mandoTxt_(v[i][0]) !== '') out.push(_mandoCasoDeFila_(v[i]));
  return out;
}

/** La foto de `fecha`: {edificio: {ed: {clave: valor}}, movimiento, lineaBase}. */
function _mandoLeerKpi_(fecha) {
  var out = { edificio: {}, movimiento: { desde: '', hasta: '', dias: [], siguen: {}, siguen_criticos: {} },
    lineaBase: { metas: {}, total: {}, edificio: {}, faltantes: [], repiten: [], senales: [], meses: [] } };
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_KPI);
  if (!h || h.getLastRow() < 2) return out;
  var ultima = h.getLastRow(), desde = Math.max(2, ultima - MANDO_KPI_LEER + 1), v = h.getRange(desde, 1, ultima - desde + 1, MANDO_COL_KPI.length).getValues();
  var dias = {}, lb = out.lineaBase;
  for (var i = 0; i < v.length; i++) {
    var r = v[i], dim = _mandoTxt_(r[2]);
    if (!dim || _mandoTxt_(r[0]).substring(0, 10) !== fecha) continue;
    var alm = _mandoTxt_(r[1]), clave = _mandoTxt_(r[3]), ind = _mandoTxt_(r[4]), num = _mandoNum_(r[5]);
    if (dim === 'edificio') { (out.edificio[alm] = out.edificio[alm] || {})[clave] = num === null ? 0 : num; continue; }
    if (dim === 'movimiento') {
      if (clave === 'ventana') { out.movimiento[ind] = _mandoTxt_(r[5]).substring(0, 10); continue; }
      if (clave === 'siguen') { out.movimiento[ind][alm] = num || 0; continue; }
      var x = dias[clave] = dias[clave] || { dia: clave, nacen: {}, nacen_criticos: {}, cierran: {} };
      if (ind !== 'dia') x[ind][alm] = num || 0;
      continue;
    }
    if (dim !== 'linea_base') continue;
    if (clave === 'texto') lb[ind] = _mandoTxt_(r[5]);
    else if (clave === 'meta') lb.metas[ind] = num;
    else if (clave === 'total') lb.total[ind] = num === null && _mandoNum_(r[7]) !== null ? [_mandoNum_(r[7]), _mandoNum_(r[8])] : num;
    else if (clave === 'edificio') (lb.edificio[alm] = lb.edificio[alm] || {})[ind] = num === null ? _mandoTxt_(r[5]) : num;
    else if (clave === 'faltantes') lb.faltantes.push({ articulo: ind, rd: num, lineas: _mandoNum_(r[7]) });
    else if (clave === 'repiten') lb.repiten.push({ articulo: ind, veces: num });
    else if (clave === 'meses') lb.meses.push({ mes: ind, rd: num });
    else if (clave.indexOf('senal:') === 0) lb.senales.push({ clave: clave.substring(6), texto: ind, rd: num, lineas: _mandoNum_(r[7]) });
  }
  out.movimiento.dias = Object.keys(dias).sort().map(function (k) { return dias[k]; });
  return out;
}

/** Todo lo cargado: {estado, casos, kpi, movimiento, lineaBase}, o null si todavía no hay ninguna carga buena. */
function _mandoDatos_() {
  var estado = _mandoEstado_();
  // Lo cargado con otra versión del formato no se enseña: sus cuentas significan otra cosa. Se espera a la carga siguiente.
  if (!_mandoHayDatos_(estado)) return null;
  var k = _mandoLeerKpi_(estado.fecha);
  return { estado: estado, casos: _mandoLeerCasos_(), kpi: k.edificio, movimiento: k.movimiento, lineaBase: k.lineaBase };
}

// ── Las portadas (solo lectura) ──────────────────────────────────────────────

function _mandoSuma_(objeto, edificios) {
  var n = 0;
  edificios.forEach(function (e) { n += Number((objeto || {})[e]) || 0; });
  return n;
}
function _mandoDiasDesde_(texto, hasta) {
  var a = String(texto).substring(0, 10).split('-'), b = String(hasta).substring(0, 10).split('-');
  if (a.length !== 3 || b.length !== 3) return 0;
  return Math.round((Date.UTC(+b[0], +b[1] - 1, +b[2]) - Date.UTC(+a[0], +a[1] - 1, +a[2])) / 86400000);
}
/** Un caso como va en una lista. `dinero`: si lleva el monto y si es pérdida o por cerrar (solo niveles 4 a 6). */
function _mandoCasoLista_(c, dinero) {
  var o = { id: c.id, que: c.que, ref: c.ref, producto: c.producto, productos: c.productos, dif: c.dif, area: c.area, edificio: c.edificio,
    critico: c.critico, vence_en: c.vence_en, vencido: c.vencido };
  if (dinero) { o.monto = c.monto; o.naturaleza = c.naturaleza; }
  return o;
}
function _mandoPorPlazo_(a, b) { return (a.vence_en - b.vence_en) || ((b.critico ? 1 : 0) - (a.critico ? 1 : 0)) || (a.id < b.id ? -1 : 1); }
function _mandoMovimiento_(mv, edificios) {
  var dias = (mv.dias || []).map(function (x) { return { dia: x.dia, nacen: _mandoSuma_(x.nacen, edificios), cierran: _mandoSuma_(x.cierran, edificios) }; });
  var nacen = 0, cierran = 0;
  dias.forEach(function (x) { nacen += x.nacen; cierran += x.cierran; });
  return { desde: mv.desde, hasta: mv.hasta, dias: dias, nacen: nacen, cierran: cierran, siguen: _mandoSuma_(mv.siguen, edificios) };
}
/**
 * El rezago de uno o varios edificios, aparte de lo del día a día: cuántos casos, cuántos críticos y cómo va su tanda
 * (tanda = los que había el día del arranque; cerrados = los de esa tanda que ya se cerraron; los dos en 0 si no hay tanda).
 */
function _mandoRezago_(D, edificios) {
  var r = { total: 0, criticos: 0, tanda: 0, cerrados: 0 };
  edificios.forEach(function (ed) {
    var k = D.kpi[ed] || {};
    r.total += Number(k.rezago) || 0; r.criticos += Number(k.rezago_criticos) || 0;
    r.tanda += Number(k.tanda_total) || 0; r.cerrados += Number(k.tanda_cerrados) || 0;
  });
  return r;
}
function _mandoMetaEdificio_(D, ed) {
  var lb = D.lineaBase, e = (lb.edificio || {})[ed] || {}, k = D.kpi[ed] || {}, m = lb.metas || {};
  return { fecha: lb.fecha || '', exactitud: [e.exactitud, m.exactitud], tolerancia: [e.tolerancia, m.tolerancia], merma_pct: [e.merma_pct, m.merma],
    criticos_vencidos: [k.criticos_vencidos || 0, m.criticos_vencidos], con_responsable: [k.abiertos ? Math.round((k.con_responsable || 0) * 100 / k.abiertos) : 0, m.con_responsable] };
}
/** Lo que espera una decisión de política, junto por política: una sola decisión, tenga los casos que tenga. */
function _mandoEspera_(casos, hoy, dinero) {
  var por = {};
  casos.forEach(function (c) {
    if (!c.en_espera_de) return;
    var x = por[c.en_espera_de] = por[c.en_espera_de] || { de: c.en_espera_de, casos: 0, rd: 0, dias: 0, desde: '', edificios: {} };
    var dia = String(c.detectado || '').substring(0, 10);
    x.casos++; x.rd += c.monto; x.dias = Math.max(x.dias, _mandoDiasDesde_(c.detectado, hoy)); x.edificios[c.edificio] = 1;
    if (dia && (!x.desde || dia < x.desde)) x.desde = dia;   // desde cuándo espera la más vieja
  });
  return Object.keys(por).sort().map(function (k) {
    var x = por[k], o = { de: x.de, casos: x.casos, dias: x.dias, desde: x.desde, edificios: Object.keys(x.edificios).sort() };
    if (dinero) o.rd = Math.round(x.rd * 100) / 100;
    return o;
  });
}

function _mandoPortadaEncargado_(D, ed, casos) {
  var mios = casos.filter(function (c) { return c.edificio === ed && !c.en_espera_de; });
  var dia = mios.filter(function (c) { return !c.rezago; }).sort(_mandoPorPlazo_), rez = mios.filter(function (c) { return c.rezago; }), areas = {};
  rez.forEach(function (c) { areas[c.area] = (areas[c.area] || 0) + 1; });
  var z = _mandoRezago_(D, [ed]);
  return {
    casos: dia.map(function (c) { return _mandoCasoLista_(c, false); }),
    cuenta: { por_resolver: dia.length, vencen_hoy: dia.filter(function (c) { return !c.vencido && c.vence_en === 0; }).length,
      vencidos: dia.filter(function (c) { return c.vencido; }).length, en_espera: casos.filter(function (c) { return c.edificio === ed && c.en_espera_de; }).length },
    rezago: { total: rez.length, criticos: z.criticos, tanda: z.tanda, cerrados: z.cerrados,
      areas: Object.keys(areas).sort(function (a, b) { return areas[b] - areas[a] || (a < b ? -1 : 1); }).map(function (a) { return [a, areas[a]]; }) },
    avance: _mandoMovimiento_(D.movimiento, [ed]),
    meta: _mandoMetaEdificio_(D, ed)
  };
}

function _mandoPortadaCoordinador_(D, edificios, casos) {
  var lb = D.lineaBase, total = { vencidos: 0, criticos_vencidos: 0, rezago: 0 };
  var grupos = edificios.map(function (ed) {
    var k = D.kpi[ed] || {};
    var venc = casos.filter(function (c) { return c.edificio === ed && !c.en_espera_de && !c.rezago && c.vencido; }).sort(_mandoPorPlazo_);
    total.vencidos += venc.length; total.criticos_vencidos += k.criticos_vencidos || 0; total.rezago += k.rezago || 0;
    return { edificio: ed, vencidos: venc.length, criticos_vencidos: k.criticos_vencidos || 0, rezago: k.rezago || 0, rezago_criticos: k.rezago_criticos || 0,
      casos: venc.map(function (c) { return _mandoCasoLista_(c, true); }) };
  });
  return { grupos: grupos, cuenta: total, rezago: _mandoRezago_(D, edificios),
    lineaBase: { fecha: lb.fecha || '', repetidos: (lb.total || {}).repetidos, repiten: (lb.repiten || []).slice(0, 5), senales: lb.senales || [] } };
}

function _mandoPortadaSucursal_(D, ed, casos) {
  var k = D.kpi[ed] || {};
  var dia = casos.filter(function (c) { return c.edificio === ed && !c.en_espera_de && !c.rezago; }).sort(_mandoPorPlazo_);
  return {
    dinero: { perdida_rd: k.perdida_rd || 0, perdida_casos: k.perdida_casos || 0, por_cerrar_rd: k.por_cerrar_rd || 0, por_cerrar_casos: k.por_cerrar_casos || 0 },
    cuenta: { criticos_vencidos: k.criticos_vencidos || 0, por_resolver: dia.length, vencidos: dia.filter(function (c) { return c.vencido; }).length, rezago: k.rezago || 0 },
    rezago: _mandoRezago_(D, [ed]),
    casos: dia.map(function (c) { return _mandoCasoLista_(c, true); }),
    espera: _mandoEspera_(casos.filter(function (c) { return c.edificio === ed; }), D.estado.fecha, true),
    meta: _mandoMetaEdificio_(D, ed),
    topes: (D.estado.topes || []).slice(0, 2)
  };
}

function _mandoPortadaDirectiva_(D, edificios, casos) {
  var lb = D.lineaBase, t = D.kpi.todos || {}, tot = lb.total || {}, criticos = 0;
  var sucursales = edificios.map(function (ed) {
    var k = D.kpi[ed] || {}, e = (lb.edificio || {})[ed] || {};
    criticos += k.criticos_vencidos || 0;
    return { edificio: ed, merma_pct: e.merma_pct, exactitud: e.exactitud, tolerancia: e.tolerancia, perdida_rd: k.perdida_rd || 0, por_cerrar_rd: k.por_cerrar_rd || 0,
      criticos_vencidos: k.criticos_vencidos || 0, rezago: k.rezago || 0, abiertos: k.abiertos || 0,
      con_responsable: k.abiertos ? Math.round((k.con_responsable || 0) * 100 / k.abiertos) : 0 };
  });
  return {
    dinero: { perdida_rd: t.perdida_rd || 0, perdida_casos: t.perdida_casos || 0, por_cerrar_rd: t.por_cerrar_rd || 0, por_cerrar_casos: t.por_cerrar_casos || 0,
      merma_rd: tot.merma_rd, faltantes_rd: tot.faltantes_rd, sobrantes_rd: tot.sobrantes_rd, nota_merma: lb.nota_merma || '', fecha: lb.fecha || '', periodo: lb.periodo || '' },
    decisiones: _mandoEspera_(casos, D.estado.fecha, true),
    sucursales: sucursales,
    cuenta: { criticos_vencidos: criticos },
    rezago: _mandoRezago_(D, edificios),
    metas: lb.metas || {},
    faltantes: (lb.faltantes || []).slice(0, 5), top20_pct: tot.top20_pct, meses: lb.meses || []
  };
}

function _mandoPortadaRepartir_(D, edificios, casos) {
  var vivos = casos.filter(function (c) { return !c.en_espera_de; }), celdas = {}, areas = {}, porEdificio = {}, sinAlmacen = 0, conDueno = 0;
  vivos.forEach(function (c) {
    if (c.con_responsable) conDueno++;
    if (edificios.indexOf(c.edificio) < 0) { sinAlmacen++; return; }
    var x = celdas[c.area + '|' + c.edificio] = celdas[c.area + '|' + c.edificio] || { casos: 0, rezago: 0, dias: 0, con_dueno: 0 };
    x.casos++; if (c.rezago) x.rezago++; if (c.con_responsable) x.con_dueno++;
    x.dias = Math.max(x.dias, Math.floor(c.horas / 24));
    areas[c.area] = (areas[c.area] || 0) + 1;
    var p = porEdificio[c.edificio] = porEdificio[c.edificio] || { casos: 0, rezago: 0 };
    p.casos++; if (c.rezago) p.rezago++;
  });
  var mv = _mandoMovimiento_(D.movimiento, edificios.concat(['sin'])), n = mv.dias.length || 1, t = D.kpi.todos || {};
  var sinDueno = 0;
  Object.keys(celdas).forEach(function (k) { if (!celdas[k].con_dueno) sinDueno++; });
  return {
    cuenta: { abiertos: vivos.length, sin_dueno: vivos.length - conDueno, del_dia: vivos.filter(function (c) { return !c.rezago; }).length,
      rezago: vivos.filter(function (c) { return c.rezago; }).length, celdas: Object.keys(celdas).length, celdas_sin_dueno: sinDueno },
    tanda: { total: Number(t.tanda_total) || 0, cerrados: Number(t.tanda_cerrados) || 0, criticos: Number(t.rezago_criticos) || 0 },
    areas: Object.keys(areas).sort(function (a, b) { return areas[b] - areas[a] || (a < b ? -1 : 1); }),
    celdas: celdas, porEdificio: porEdificio, sinAlmacen: sinAlmacen,
    movimiento: { desde: mv.desde, hasta: mv.hasta, dias: mv.dias, nacen: mv.nacen, cierran: mv.cierran, siguen: mv.siguen,
      por_dia: { nacen: Math.round(mv.nacen / n), quedan: Math.round(mv.siguen / n) } },
    espera: _mandoEspera_(casos, D.estado.fecha, false),
    en_espera: t.en_espera_casos || 0
  };
}

/** Quita del objeto todo lo que huela a dinero. Es la red de seguridad de los niveles 1 a 3: la portada ya se arma sin montos. */
function _mandoSinDinero_(o) {
  var RE = /(^|_)(monto|montos|rd|tope|topes|dinero|perdida|naturaleza|faltantes|sobrantes|meses)(_|$)|por_cerrar/i;
  var conDinero = function (v) { return typeof v === 'string' && /RD\$/i.test(v); };
  if (Array.isArray(o)) {
    for (var i = o.length - 1; i >= 0; i--) { if (conDinero(o[i])) o.splice(i, 1); else _mandoSinDinero_(o[i]); }
    return o;
  }
  if (!o || typeof o !== 'object') return o;
  Object.keys(o).forEach(function (k) {
    if (RE.test(k) || conDinero(o[k])) { delete o[k]; return; }
    _mandoSinDinero_(o[k]);
  });
  return o;
}

/**
 * La portada del usuario de la sesión. `vista` y `edificio` son lo que pide; el servidor decide lo que le toca:
 *   - sin token válido: null (no devuelve nada);
 *   - sin nivel (y sin ser Admin), o con nivel 1 o 2: {ok: false};
 *   - `vista` solo se le respeta al Admin (abre cualquier portada en lectura); a los demás, la de su nivel;
 *   - `edificio` solo se respeta si es uno de los suyos.
 */
function mandoPortada(token, vista, edificio) {
  var t0 = Date.now(), s = _mandoSesion_(token);
  if (!s) return null;
  var portada = _mandoCualPortada_(s, vista);
  if (!portada) return { ok: false, motivo: s.nivel ? 'sin_portada' : 'sin_nivel' };
  var nivel = MANDO_NIVEL_DE[portada], dinero = nivel >= 4, estado = _mandoEstado_();
  var r = { ok: true, portada: portada, nivel: nivel, admin: s.admin, vistas: s.admin ? MANDO_PORTADAS.slice() : [portada] };
  // Sin ninguna carga, o con una de otra versión del formato, no hay nada que enseñar: el Admin carga desde «Mantenimiento».
  if (!_mandoHayDatos_(estado)) { r.sinDatos = true; return JSON.parse(JSON.stringify(r)); }
  var todos = _mandoEdificios_((estado.edificios || []).map(function (e) { return e.id; }).filter(function (e) { return e !== 'sin'; }));
  var verTodo = s.admin || s.nivel === 6;
  var permitidos = verTodo ? todos : todos.filter(function (e) { return s.edificios.indexOf(e) >= 0; });
  var nombres = {};
  (estado.edificios || []).forEach(function (e) { nombres[e.id] = e.nombre; });
  var ed = permitidos.indexOf(String(edificio == null ? '' : edificio)) >= 0 ? String(edificio) : (permitidos[0] || '');
  r.edificios = permitidos.map(function (e) { return { id: e, nombre: nombres[e] || e }; });
  var ahora = _accesoAhora_(), min = Math.round((ahora - estado.hora_ms) / 60000);
  r.dato = { hora: estado.hora, hora_ms: estado.hora_ms, ejecucion: estado.ejecucion, cada_min: estado.cada_min || 30, minutos: min, viejo: min > MANDO_VIEJO_MIN,
    linea_base: estado.linea_base || '' };
  if (s.admin && estado.falla) r.dato.falla = estado.falla;
  var deUno = portada === 'encargado' || portada === 'sucursal';
  if (deUno) {
    r.edificio = ed;
    if (!ed) { r.sinEdificio = true; return JSON.parse(JSON.stringify(r)); }   // (no «sinAlmacen»: así se llama la cuenta de casos sin almacén de Repartir)
  }
  // Quién es y qué le toca ya se decidió arriba, con la hoja de usuarios. El cuerpo depende solo de la portada y de sus
  // edificios: se toma ya armado si esta misma carga ya lo armó.
  var c = _mandoCuerpoDe_(estado, portada, deUno ? [ed] : permitidos, null);
  Object.keys(c.cuerpo).forEach(function (k) { r[k] = c.cuerpo[k]; });
  if (!dinero) _mandoSinDinero_(r);
  r.ms = Date.now() - t0;
  if (s.admin) r.ya_armada = c.ya_armada;      // solo para «Mantenimiento»: si esta apertura leyó las hojas o no
  return JSON.parse(JSON.stringify(r));
}

/** ¿Hay una carga que se pueda enseñar? Lo cargado con otra versión del formato no: sus cuentas significan otra cosa. */
function _mandoHayDatos_(estado) { return !!(estado && estado.hora_ms && estado.formato === MANDO_FORMATO); }

/**
 * El cuerpo de una portada: lo que NO depende de quién la abre, sino de qué portada es y de qué edificios.
 *   - 3 y 5 (Encargado de Almacén y de Sucursal): un edificio. 4 (Coordinador): los edificios que se le dan.
 *   - 6 (Directiva) y Repartir: todo, también los casos sin almacén. Solo llegan aquí el nivel 6 y el Admin.
 * Se guarda ya armado (y, si la portada no lleva dinero, ya sin dinero) en la caché del script, con una llave que cambia
 * con cada carga: abrir una portada no vuelve a leer las hojas. `D`: lo cargado, si quien llama ya lo leyó (entonces no se
 * mira la caché: se arma y se guarda). Devuelve {cuerpo, ya_armada}.
 */
function _mandoCuerpoDe_(estado, portada, edificios, D) {
  var todo = portada === 'directiva' || portada === 'repartir';
  var clave = 'mando_' + MANDO_CACHE_SAL + '_' + MANDO_FORMATO + '_' + estado.hora_ms + '_' + (estado.archivo_ms || 0) + '_' + portada + '_' + edificios.join('.');
  var cache = CacheService.getScriptCache(), texto = null;
  if (!D) {
    try { texto = cache.get(clave); } catch (err) { texto = null; }
    if (texto) { try { return { cuerpo: JSON.parse(texto), ya_armada: true }; } catch (err2) { texto = null; } }
    D = _mandoDatos_();
  }
  var casos = D.casos.filter(function (c) { return todo || edificios.indexOf(c.edificio) >= 0; });
  var cuerpo = portada === 'encargado' ? _mandoPortadaEncargado_(D, edificios[0], casos)
    : portada === 'sucursal' ? _mandoPortadaSucursal_(D, edificios[0], casos)
    : portada === 'coordinador' ? _mandoPortadaCoordinador_(D, edificios, casos)
    : portada === 'directiva' ? _mandoPortadaDirectiva_(D, edificios, casos) : _mandoPortadaRepartir_(D, edificios, casos);
  if (!(MANDO_NIVEL_DE[portada] >= 4)) _mandoSinDinero_(cuerpo);       // lo que se guarda de una portada sin montos ya va sin montos
  cuerpo = JSON.parse(JSON.stringify(cuerpo));
  try {
    texto = JSON.stringify(cuerpo);
    if (texto.length <= MANDO_CACHE_MAX) cache.put(clave, texto, MANDO_CACHE_SEG);   // una portada enorme no se guarda: se arma cada vez
  } catch (err3) { /* sin caché sigue funcionando: solo tarda más */ }
  return { cuerpo: cuerpo, ya_armada: false };
}

/**
 * Después de una carga: deja armadas las portadas de siempre (la 3 y la 5 de cada edificio, y la 4, la 6 y Repartir con
 * todos), para que la primera persona que abra no espere a que se lean las hojas. Devuelve cuántas dejó. Nunca lanza.
 */
function _mandoCalentar_() {
  try {
    var estado = _mandoEstado_();
    if (!_mandoHayDatos_(estado)) return 0;
    var D = _mandoDatos_(), n = 0;
    var todos = _mandoEdificios_((estado.edificios || []).map(function (e) { return e.id; }).filter(function (e) { return e !== 'sin'; }));
    todos.forEach(function (ed) { _mandoCuerpoDe_(estado, 'encargado', [ed], D); _mandoCuerpoDe_(estado, 'sucursal', [ed], D); n += 2; });
    ['coordinador', 'directiva', 'repartir'].forEach(function (p) { _mandoCuerpoDe_(estado, p, todos, D); n++; });
    return n;
  } catch (err) { return -1; }
}

/**
 * Las cifras de las cinco portadas, sin casos ni productos (solo cuentas y sumas), para cotejarlas con el cierre de la
 * misma revisión (cierre_semanal/cotejo_mando.py --cifras). Es lo mismo que arma cada portada, leído una sola vez de las
 * hojas; las portadas 3 y 5 van para cada edificio. Solo el Admin (ya ve todas las portadas, con montos).
 */
function _mandoCifras_() {
  var D = _mandoDatos_();
  if (!D) return null;
  var todos = _mandoEdificios_(D.estado.edificios.map(function (e) { return e.id; }).filter(function (e) { return e !== 'sin'; }));
  var contar = function (o) {
    return JSON.parse(JSON.stringify(o, function (k, v) {
      if (k === 'casos' && Array.isArray(v)) return v.length;                       // de una lista de casos, cuántos son
      return (k === 'faltantes' || k === 'repiten' || k === 'senales') ? undefined : v;   // nada con nombres de productos
    }));
  };
  var min = Math.round((_accesoAhora_() - D.estado.hora_ms) / 60000);
  var out = { origen: 'wms', revision: { ejecucion: D.estado.ejecucion, hora: D.estado.hora, formato: D.estado.formato },
    dato: { minutos: min, viejo: min > MANDO_VIEJO_MIN, falla: D.estado.falla || '' }, porEdificio: {} };
  out.repartir = contar(_mandoPortadaRepartir_(D, todos, D.casos));
  out.coordinador = contar(_mandoPortadaCoordinador_(D, todos, D.casos));
  out.directiva = contar(_mandoPortadaDirectiva_(D, todos, D.casos));
  todos.forEach(function (ed) {
    out.porEdificio[ed] = { encargado: contar(_mandoPortadaEncargado_(D, ed, D.casos)), sucursal: contar(_mandoPortadaSucursal_(D, ed, D.casos)) };
  });
  return out;
}

/**
 * El cuidado del cargador, solo para el Admin: 'estado', 'cargar' (ahora mismo), 'quitar' (el reloj: pide `confirma` y
 * deja su fila en WMS_Auditoria; instalarlo es cosa del menú del libro: dirección, 01/12/2026),
 * 'cifras' (las cuentas de las portadas, para el cotejo con el cierre) y 'eco' (una llamada vacía, para medir). Devuelve
 * {ok, texto, cargador} o null sin sesión de Admin.
 */
function mandoAdmin(token, accion, confirma) {
  var t0 = Date.now(), pasos = {}, s = _mandoSesion_(token, pasos);
  if (!s || !s.admin) return null;
  accion = String(accion || 'estado');
  var texto = '';
  // 'eco': no hace nada más que comprobar la sesión y contestar. Sirve para medir cuánto tarda una llamada cualquiera a este
  // WMS (ida y vuelta, que mide el navegador) aparte de lo que tarda el servidor en hacer algo (ms). Desde el 30/11/2026
  // dice además en qué se fue ese tiempo (pasos): leer la sesión guardada, abrir la hoja de usuarios, medirla, leerla,
  // armar al usuario y renovar la sesión. Es la misma comprobación que hace toda función con puerta.
  if (accion === 'eco') return { ok: true, texto: '', ms: Date.now() - t0, pasos: pasos };
  if (accion === 'cifras') {
    var cifras = _mandoCifras_();
    return { ok: !!cifras, texto: cifras ? '' : 'Todavía no hay ninguna revisión cargada.', cifras: cifras, cargador: _mandoDiagnostico_() };
  }
  try {
    if (accion === 'cargar') texto = _mandoCargar_().texto;
    else if (accion === 'quitar') {
      // Dirección, 01/12/2026: «"Quitar el reloj": se queda. Solo Admin, con confirmación y su fila en WMS_Auditoria.»
      if (String(confirma == null ? '' : confirma) !== MANDO_CONFIRMA_QUITAR) {
        return { ok: false, texto: 'Falta confirmar. Sin reloj, el Centro de mando deja de cargarse solo.', cargador: _mandoDiagnostico_() };
      }
      texto = _mandoQuitarDisparador_(s.id);
    }
    else if (accion !== 'estado') return { ok: false, texto: 'No conozco esa acción.' };
  } catch (err) {
    var m = String(err && err.message || err);
    // El WMS original declara sus permisos a mano y no trae el de tocar disparadores: ahí el reloj se quita en el editor.
    if (accion === 'quitar' && /permi|authoriz|autoriz/i.test(m)) {
      m = 'este proyecto no deja quitar relojes desde el WMS. Se hace en el editor: Activadores, función ' + MANDO_DISPARADOR;
    }
    return { ok: false, texto: 'No se pudo: ' + m.substring(0, 260), cargador: _mandoDiagnostico_() };
  }
  return { ok: true, texto: texto, cargador: _mandoDiagnostico_() };
}
