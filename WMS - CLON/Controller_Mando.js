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
 * M2 «ACTUAR», BLOQUE 1: QUIÉN RESPONDE (02/12/2026; plan: planificacion/centro-de-mando/m2-plan.md)
 *
 *   Tres hojas que llena el Admin en «Repartir» (mandoTablas y mandoTablaGuardar, al final de este archivo): los dueños por
 *   área y almacén, la configuración por almacén (niveles 4 y 5, segunda firma, quién registra en el SIC) y qué usuario del
 *   SIC es cada persona. Las personas van SOLO por su número de usuario del WMS. Cada cambio deja su fila en WMS_Auditoria.
 *   El reloj que carga lo publicado le deja además al cierre, en la misma carpeta, las tres hojas (mando_wms.json) cuando
 *   cambiaron: con ellas el cierre le pone a cada caso su dueño, su seguimiento y su nivel, y vuelven en centro_mando.json.
 *
 * M2 «ACTUAR», BLOQUE 2: EL BUZÓN (02/12/2026)
 *
 *   mandoAccion (al final de este archivo): una acción sobre un caso queda en WMS_Mando_Buzon con quién y cuándo los pone
 *   el servidor. El mismo reloj deja mando_buzon.json para el cierre, que decide si entra (cierre_semanal/m2.py). Sin
 *   botones todavía: las pantallas son el bloque 4.
 *
 * LAS FUNCIONES QUE TERMINAN EN «_» NO SE PUEDEN LLAMAR DESDE EL NAVEGADOR.
 * ============================================================================
 */

var MANDO_FORMATO = 2;             // 2 (25/11/2026): «criticos_vencidos» ya no cuenta el rezago; llegan rezago_criticos y la tanda
// Lo que entra del cierre (03/12/2026, rediseño R1). El 3 es el 2 con más cosas: el código corto de cada caso (CAS-0142), los
// 12 meses de cada indicador, los artículos sensibles, la agenda de hoy y la de recepción (la lista de la TV). Lo de siempre
// se guarda igual que con el 2 y el estado sigue diciendo «formato 2»: una versión publicada de antes (la 144) lee las hojas
// como siempre y no ve nada raro; lo nuevo va aparte (WMS_Mando_Extra y la columna Codigo, al final de WMS_Alertas).
// Dirección, 03/12/2026: «en ningún momento puede salir el aviso de dato viejo».
var MANDO_FORMATOS = [2, 3];
var MANDO_HOJA_EXTRA = 'WMS_Mando_Extra';
var MANDO_COL_EXTRA = ['Clave', 'Parte', 'Texto'];
var MANDO_EXTRA_TROZO = 45000;     // una celda de Sheets guarda hasta 50,000 caracteres: lo largo va en trozos
var MANDO_EXTRAS = ['series', 'sensibles', 'agenda_hoy', 'agenda_tv', 'ajustes', 'm2_repartir', 'ciclicos'];   // 'ajustes': la 146 (04/12/2026); 'm2_repartir': pieza 4.5
// 'ciclicos' (M2, pieza 4.8, 09/12/2026): el plan de cíclicos del día que arma el cierre; lo leen las puertas de Controller_Ciclicos.js
var MANDO_ARCHIVO = 'centro_mando.json';
var MANDO_SUBCARPETA = 'centro_mando';
var MANDO_PROP_CARPETA = 'MANDO_FOLDER_ID';
var MANDO_PROP_ESTADO = 'MANDO_ESTADO';
var MANDO_CONFIRMA_QUITAR = 'QUITAR';       // lo que la página manda cuando el Admin confirmó que quiere quitar el reloj
var MANDO_PROP_DISPARO = 'MANDO_DISPARO';   // cuándo corrió el disparador por última vez y con qué código (aparte del estado: lo escribe otra ejecución)
var MANDO_HOJA_CASOS = 'WMS_Alertas';
var MANDO_HOJA_KPI = 'WMS_KPI_Diario';
var MANDO_VIEJO_MIN = 60;          // con el dato más viejo que esto, la portada avisa (si el cierre no dice su próxima vuelta)
// Dirección, 04/12/2026: «el cierre publica en el archivo a qué hora es su próxima vuelta, y el WMS avisa solo si ya pasó
// esa hora (con un margen). Fuera de horario: «Actualizado vie 6:10 p. m.», sin franja.» El margen cubre lo que tarda la
// vuelta en publicar, los 5 minutos del reloj que la carga y un pulso corrido de minuto.
var MANDO_MARGEN_MIN = 40;
var MANDO_CADA_MIN = 5;            // cada cuánto mira el disparador si hay archivo nuevo
var MANDO_DISPARADOR = 'mandoCargarPublicacion';
var MANDO_COL_CASOS = ['CasoID', 'Regla', 'Tipo', 'QuePaso', 'Edificio', 'AlmacenID', 'Area', 'Referencia', 'Producto', 'Productos', 'Diferencia',
  'Detectado', 'HorasHabiles', 'Plazo', 'VenceEn', 'Vencido', 'Rezago', 'Critico', 'Naturaleza', 'Monto', 'EnEsperaDe', 'NivelActual', 'ConResponsable',
  'Dueno', 'Seguimiento',            // M2, bloque 1 (02/12/2026): al final. Un archivo del cierre de antes no las trae y quedan vacías
  'Codigo',                          // R1 (03/12/2026): el código corto (CAS-0142), que pone el cierre. Al final: la 144 lee solo las 25 primeras
  'M2Estado', 'M2Texto',             // M2, bloque 2: en qué paso va el caso, como lo contestó el cierre (vacías mientras siga «abierto»). Después del código: la 146 lee 26
  // M2, pieza 4.2 (08/12/2026): dónde está en la escalera, quién lo tiene y hasta cuándo, y quién puede qué ({usuario:
  // [acciones]}, como lo publica el cierre) y quién contó. Al final: la 149 lee 28. Sin montos.
  'M2Paso', 'M2Nivel', 'M2Tiene', 'M2Vence', 'M2Marcado', 'M2Vencio', 'M2Puede', 'M2Contaron',
  // M2, pieza 4.4 (08/12/2026): si el ajuste lleva segunda firma (no · tope · conto), como lo publica el cierre en los
  // casos de ajuste. Al final: la 150 lee 36. Sin montos.
  'M2Segunda',
  // M2, bloque 4 (08/12/2026): la comparación con el conteo anterior de los casos de conteo, como la arma el cierre (JSON,
  // solo cantidades). Al final: la 151 lee 37.
  'M2Cmp',
  // M2, pieza 4.6 (09/12/2026): en qué va el recuento pedido desde el caso (a quién, el paso y su texto), como lo publica
  // el cierre (JSON). Al final: la 152 lee 38. Sin montos.
  'M2Recuento'];
var MANDO_COL_KPI = ['Fecha', 'AlmacenID', 'Dimension', 'Clave', 'Indicador', 'Valor', 'Meta', 'Numerador', 'Denominador'];
var MANDO_KPI_LEER = 900;          // los últimos renglones de WMS_KPI_Diario que se leen para una portada (la foto de hoy va al final)
// Las portadas ya armadas se guardan en la caché del script hasta la carga siguiente (o 6 horas). La sal cambia cuando cambia
// lo que lleva una portada: así una versión nueva de este archivo no sirve lo que armó la anterior.
var MANDO_CACHE_SAL = 'q2';        // q2 (09/12/2026, M2 pieza 4.6: el recuento pedido en la guía)
// q1 (08/12/2026, M2 bloque 4: la comparación con el conteo anterior en la guía)
// p9 (08/12/2026, M2 pieza 4.4: el seguimiento y la segunda firma en la guía)
// p8 (08/12/2026, M2 pieza 4.3: el almacén de cada caso en la guía; p7, pieza 4.2: el dueño, el paso y quién puede qué)
// p6 (04/12/2026, la 146: los ajustes en la guía); p5: las cuatro portadas con el molde de la guía (mandoGuia) también se guardan aquí, en trozos
// p4 (03/12/2026): arriba, solo el día a día; el rezago de la Sucursal también lleva su dinero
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
  return _mandoQuien_(s);
}
/** Lo que el Centro de mando necesita de una sesión ya leída. */
function _mandoQuien_(s) {
  return { id: s.id, nivel: s.nivel || 0, admin: _mandoEsAdmin_(s), almacenes: s.almacenes, edificios: _mandoEdificios_(s.almacenes) };
}

/** ¿Es el Admin del Centro de mando? Los números de ADMIN_USUARIOS (1 y 2), y solo con el rol ADMIN. */
function _mandoEsAdmin_(s) {
  return !!s && _usuAdmins_().indexOf(String(s.id).toUpperCase()) >= 0 && s.rol === 'ADMIN';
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
  if (MANDO_FORMATOS.indexOf(d.formato) < 0) {
    return 'es de otra versión de formato (trae la ' + String(d.formato).substring(0, 12) + ' y este WMS entiende la ' + MANDO_FORMATOS.join(' y la ') + ')';
  }
  if (!Array.isArray(d.casos) || !d.revision || !_mandoNum_(d.revision.hora_ms) || !d.revision.hora || !d.kpi_edificio || !d.kpi_edificio.todos ||
      !d.movimiento || !Array.isArray(d.movimiento.dias) || !d.linea_base || !d.montos || !Array.isArray(d.edificios)) return 'le faltan bloques';
  for (var i = 0; i < d.casos.length; i++) if (!d.casos[i] || !d.casos[i].id || !d.casos[i].que) return 'trae un caso sin número o sin texto (el ' + (i + 1) + ')';
  if (d.formato === 3) {
    // Lo nuevo puede faltar (el cierre no pudo armar una parte: la portada lo dice), pero si viene tiene que ser lo que es.
    var malo = MANDO_EXTRAS.filter(function (k) { return d[k] !== undefined && d[k] !== null && typeof d[k] !== 'object'; });
    if (malo.length) return 'trae «' + malo[0] + '» de una forma que no se entiende';
    if (d.series && (typeof d.series.edificios !== 'object' || !d.series.al)) return 'trae los 12 meses sin su fecha o sin sus sucursales';
  }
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
  var cols = hoja.getMaxColumns();           // una hoja a la que alguien le quitó columnas: se le ponen las que falten
  if (ancho > cols) hoja.insertColumnsAfter(cols, ancho - cols);
  hoja.getRange(desde, 1, total, ancho).setValues(m);
}

function _mandoFilaDeCaso_(c) {
  return [_mandoT_(c.id), _mandoT_(c.regla), _mandoT_(c.tipo), _mandoT_(c.que), _mandoT_(c.edificio), _mandoN_(c.almacen), _mandoT_(c.area), _mandoT_(c.ref),
    _mandoT_(c.producto), _mandoN_(c.productos), _mandoN_(c.dif), _mandoT_(c.detectado), _mandoN_(c.horas), _mandoT_(c.plazo), _mandoN_(c.vence_en),
    c.vencido === true, c.rezago === true, c.critico === true, _mandoT_(c.naturaleza), _mandoN_(c.monto), _mandoT_(c.en_espera_de), _mandoN_(c.nivel_actual),
    c.con_responsable === true, _mandoT_(c.dueno), _mandoT_(c.seguimiento), _mandoT_(String(c.codigo || '').substring(0, 16)),
    _mandoT_(c.m2_estado), _mandoT_(c.m2_texto),
    _mandoT_(c.m2_paso), _mandoN_(c.m2_nivel), _mandoT_(c.m2_tiene), _mandoT_(c.m2_vence), c.m2_marcado === true, c.m2_vencio === true,
    _mandoT_(_mandoPuedeTexto_(c.m2_puede)), _mandoT_(_mandoGenteLimpia_(c.m2_contaron).join(',')), _mandoSegundaLimpia_(c.m2_segunda),
    _mandoT_(_mandoCmpTexto_(c.m2_cmp)), _mandoT_(_mandoRecuentoTexto_(c.m2_recuento))];
}

function _mandoCasoDeFila_(r) {
  return { id: _mandoTxt_(r[0]), regla: _mandoTxt_(r[1]), tipo: _mandoTxt_(r[2]), que: _mandoTxt_(r[3]), edificio: _mandoTxt_(r[4]), almacen: _mandoNum_(r[5]),
    area: _mandoTxt_(r[6]), ref: _mandoTxt_(r[7]), producto: _mandoTxt_(r[8]), productos: _mandoNum_(r[9]) || 0, dif: _mandoNum_(r[10]), detectado: _mandoTxt_(r[11]),
    horas: _mandoNum_(r[12]) || 0, plazo: _mandoTxt_(r[13]), vence_en: _mandoNum_(r[14]) || 0, vencido: _mandoSi_(r[15]), rezago: _mandoSi_(r[16]),
    critico: _mandoSi_(r[17]), naturaleza: _mandoTxt_(r[18]), monto: _mandoNum_(r[19]) || 0, en_espera_de: _mandoTxt_(r[20]), nivel_actual: _mandoNum_(r[21]) || 0,
    con_responsable: _mandoSi_(r[22]), dueno: _mandoTxt_(r[23]), seguimiento: _mandoTxt_(r[24]), codigo: _mandoTxt_(r[25]),
    m2_estado: _mandoTxt_(r[26]), m2_texto: _mandoTxt_(r[27]),
    m2_paso: _mandoTxt_(r[28]), m2_nivel: _mandoNum_(r[29]) || 0, m2_tiene: _mandoTxt_(r[30]), m2_vence: _mandoTxt_(r[31]), m2_marcado: _mandoSi_(r[32]),
    m2_vencio: _mandoSi_(r[33]), m2_puede: _mandoPuedeDe_(r[34]), m2_contaron: _mandoGenteLimpia_(_mandoTxt_(r[35]).split(',')),
    m2_segunda: _mandoSegundaLimpia_(r[36]), m2_cmp: _mandoCmpDe_(r[37]), m2_recuento: _mandoRecuentoDe_(r[38]) };
}

/**
 * M2, pieza 4.6 (09/12/2026): el recuento pedido desde el caso, como lo publica el cierre (m2_buzon.recuentos): a quién
 * (número de usuario), en qué va (pedido · en_curso · hecho · no_hecho), su texto y desde cuándo. Cualquier otra cosa, null.
 */
var MANDO_RECUENTO_ESTADOS = ['pedido', 'en_curso', 'hecho', 'no_hecho'];
function _mandoRecuentoLimpio_(x) {
  if (!x || typeof x !== 'object' || Array.isArray(x) || MANDO_RECUENTO_ESTADOS.indexOf(String(x.estado || '')) < 0) return null;
  return { a: _mandoId_(x.a).substring(0, 20), estado: String(x.estado), texto: _mandoTxt_(x.texto).substring(0, 200),
           desde: _mandoTxt_(x.desde).substring(0, 16) };
}
function _mandoRecuentoTexto_(x) { var r = _mandoRecuentoLimpio_(x); return r ? JSON.stringify(r) : ''; }
function _mandoRecuentoDe_(celda) {
  var t = _mandoTxt_(celda);
  if (!t) return null;
  try { return _mandoRecuentoLimpio_(JSON.parse(t)); } catch (e) { return null; }
}

/**
 * M2, pieza 4.4: si el ajuste lleva segunda firma, como lo publica el cierre (m2.necesita_segunda_firma): «no», «tope» (pasa
 * del tope del almacén) o «conto» (el Encargado de Almacén contó la línea). Cualquier otra cosa, vacío: la pantalla no adivina.
 * Al nivel 3 le llega solo «si» o «no» (_mandoSegundaSinPorque_): el tope es dinero.
 */
var MANDO_SEGUNDA = ['no', 'tope', 'conto'];
function _mandoSegundaLimpia_(v) {
  var s = _mandoTxt_(v).toLowerCase();
  return MANDO_SEGUNDA.indexOf(s) >= 0 ? s : '';
}
/**
 * M2, bloque 4 (08/12/2026): la comparación con el conteo anterior de un caso de conteo, como la arma el cierre
 * (cierre_semanal/m2_comparar.py): el conteo anterior, entradas, salidas, lo que debería haber, el conteo actual, hasta 5
 * documentos del tramo y cuál mueve casi lo mismo que la diferencia. Solo cantidades, fechas y números de documento: la
 * pantalla no calcula nada. Se limpia campo por campo; si no tiene la forma esperada, null (y la ventana no la enseña).
 */
var MANDO_CMP_LARGO = 4000;
var MANDO_CMP_DOCS = 5;
function _mandoCmpLimpia_(c) {
  if (!c || typeof c !== 'object' || c.v !== 1) return null;
  var n = function (x) { var v = _mandoNum_(x); return v === null ? null : Math.round(v * 100) / 100; };
  var t = function (x, largo) { return _mandoTxt_(x).substring(0, largo || 80); };
  var f = function (x) { var s = _mandoTxt_(x); return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : ''; };
  var act = c.actual || {}, ant = c.anterior || {};
  var o = { v: 1, umb: t(c.umb, 20), actual: { fecha: f(act.fecha), cantidad: n(act.cantidad) } };
  if (!o.actual.fecha || o.actual.cantidad === null) return null;
  if (c.sin_anterior === true) { o.sin_anterior = true; return o; }
  o.anterior = { fecha: f(ant.fecha), cantidad: n(ant.cantidad), kardex: n(ant.kardex) };
  o.actual.kardex = n(act.kardex);
  ['entradas', 'salidas', 'deberia', 'dif_ventana', 'sin_reflejo', 'hoy_vs_sic'].forEach(function (k) { o[k] = n(c[k]); });
  var faltan = [o.anterior.cantidad, o.anterior.kardex, o.actual.kardex, o.entradas, o.salidas, o.deberia, o.dif_ventana, o.sin_reflejo, o.hoy_vs_sic];
  if (!o.anterior.fecha || faltan.some(function (x) { return x === null; })) return null;
  o.que_entra = t(c.que_entra, 120);
  o.que_sale = t(c.que_sale, 120);
  o.docs = (Array.isArray(c.docs) ? c.docs : []).slice(0, MANDO_CMP_DOCS).map(function (d) {
    d = (d && typeof d === 'object') ? d : {};
    return { texto: t(d.texto), sub: t(d.sub), q: n(d.q) || 0, anulada: d.anulada === true };
  });
  o.mas_docs = Math.max(0, Math.round(_mandoNum_(c.mas_docs) || 0));
  var m = _mandoNum_(c.marca);
  o.marca = (m !== null && m === Math.floor(m) && m >= 0 && m < o.docs.length) ? m : null;
  return o;
}
function _mandoCmpTexto_(c) {
  var o = _mandoCmpLimpia_(c);
  if (!o) return '';
  var s = JSON.stringify(o);
  return s.length <= MANDO_CMP_LARGO ? s : '';
}
function _mandoCmpDe_(celda) {
  var s = _mandoTxt_(celda);
  if (!s) return null;
  try { return _mandoCmpLimpia_(JSON.parse(s)); } catch (e) { return null; }
}

function _mandoSegundaSinPorque_(g) {
  ((g && Array.isArray(g.casos)) ? g.casos : []).forEach(function (c) { if (c.m2_segunda === 'tope' || c.m2_segunda === 'conto') c.m2_segunda = 'si'; });
  return g;
}

// M2, pieza 4.2 (08/12/2026): quién puede qué, como lo publica el cierre (cierre_semanal/m2.py, puede): {usuario: [acciones]}.
// Se guarda limpio: solo números de usuario y acciones que este WMS conoce (MANDO_ACCIONES), en su orden. Lo demás no entra.
var MANDO_PUEDE_LARGO = 8000;      // una celda guarda hasta 50,000 caracteres; un caso con más gente que esto se queda sin botones

function _mandoGenteLimpia_(lista) {
  var out = [];
  (Array.isArray(lista) ? lista : []).forEach(function (x) {
    var u = (typeof x === 'string' || typeof x === 'number') ? _mandoId_(x) : '';
    if (u && u.length <= 20 && /^[A-Z0-9._-]+$/.test(u) && out.indexOf(u) < 0) out.push(u);
  });
  return out;
}
function _mandoPuedeLimpio_(p) {
  var out = {};
  if (!p || typeof p !== 'object' || Array.isArray(p)) return out;
  _mandoGenteLimpia_(Object.keys(p)).forEach(function (u) {
    var de = null;
    Object.keys(p).forEach(function (k) { if (_mandoId_(k) === u && de === null) de = p[k]; });
    var acciones = Object.keys(MANDO_ACCIONES).filter(function (a) { return Array.isArray(de) && de.indexOf(a) >= 0; });
    if (acciones.length) out[u] = acciones;
  });
  return out;
}
function _mandoPuedeTexto_(p) {
  var o = _mandoPuedeLimpio_(p);
  if (!Object.keys(o).length) return '';
  var t = JSON.stringify(o);
  return t.length <= MANDO_PUEDE_LARGO ? t : '';
}
function _mandoPuedeDe_(celda) {
  var t = _mandoTxt_(celda);
  if (!t) return {};
  try { return _mandoPuedeLimpio_(JSON.parse(t)); } catch (e) { return {}; }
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

/**
 * Lo que trae de más el formato 3, en WMS_Mando_Extra: una fila por trozo (Clave, Parte, Texto). Con un archivo del formato 2
 * la hoja se vacía (si existe): así nunca se enseña un año o una agenda de otra revisión. Devuelve las claves guardadas.
 */
function _mandoEscribirExtra_(d) {
  var filas = [MANDO_COL_EXTRA.slice()], claves = [];
  if (d.formato === 3) {
    MANDO_EXTRAS.forEach(function (k) {
      var x = k === MANDO_EXTRA_REPARTIR ? _mandoRepartirDe_(d.m2) : d[k];     // pieza 4.5: va dentro del bloque «m2»
      if (x === undefined || x === null) return;
      var texto = JSON.stringify(x), n = 0;
      for (var i = 0; i < texto.length; i += MANDO_EXTRA_TROZO) filas.push([k, n++, "'" + texto.substring(i, i + MANDO_EXTRA_TROZO)]);
      claves.push(k);
    });
  }
  var ss = getWmsSheet_();
  if (filas.length === 1 && !ss.getSheetByName(MANDO_HOJA_EXTRA)) return claves;     // formato 2 y nunca hubo hoja: nada que hacer
  _mandoPoner_(_mandoHoja_(MANDO_HOJA_EXTRA), 1, filas, MANDO_COL_EXTRA.length);
  return claves;
}

/** Lo guardado por _mandoEscribirExtra_: {series, sensibles, agenda_hoy, agenda_tv, ajustes, m2_repartir, ciclicos}; lo que no está, no viene. */
function _mandoLeerExtra_() {
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_EXTRA), trozos = {}, out = {};
  if (!h || h.getLastRow() < 2) return out;
  h.getRange(2, 1, h.getLastRow() - 1, MANDO_COL_EXTRA.length).getValues().forEach(function (r) {
    var k = _mandoTxt_(r[0]);
    if (MANDO_EXTRAS.indexOf(k) < 0) return;
    (trozos[k] = trozos[k] || [])[Number(r[1]) || 0] = String(r[2] == null ? '' : r[2]);
  });
  Object.keys(trozos).forEach(function (k) {
    try { out[k] = JSON.parse(trozos[k].join('')); } catch (err) { /* un trozo perdido: esa parte no se enseña */ }
  });
  return out;
}

/** ¿El dato es viejo? Con la próxima vuelta que publicó el cierre: si ya pasó, más el margen. Sin ella: más de una hora. */
function _mandoViejo_(estado, ahora) {
  var px = Number(estado && estado.proxima_ms) || 0;
  if (px > 0) return ahora > px + MANDO_MARGEN_MIN * 60000;
  return Math.round((ahora - Number(estado && estado.hora_ms || 0)) / 60000) > MANDO_VIEJO_MIN;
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
    var extra = _mandoEscribirExtra_(d);
    // M2, bloque 2: lo que el cierre decidió de cada acción va a su fila del buzón. Si eso falla, la carga sigue: las
    // respuestas vuelven a venir en el archivo siguiente (el cierre contesta las de 14 días en cada vuelta).
    try { _mandoBuzonRespuestas_(d.m2); } catch (errM2) { Logger.log('[Centro de mando] respuestas del buzón: ' + String(errM2 && errM2.message || errM2).substring(0, 120)); }
    _mandoGuardarEstado_({
      // «formato» es la forma de las hojas, que con el 3 no cambia: una portada publicada de antes la sigue enseñando.
      formato: MANDO_FORMATO, formato_archivo: d.formato, extra: extra, hora: String(d.revision.hora), hora_ms: Number(d.revision.hora_ms), ejecucion: d.revision.ejecucion, cada_min: Number(d.revision.cada_min) || 30,
      fecha: String(d.revision.hora).substring(0, 10), archivo_ms: leido.actualizado, cargado_ms: ahora, casos: d.casos.length,
      proxima: String(d.revision.proxima || ''), proxima_ms: Number(d.revision.proxima_ms) || 0,
      fecha_arranque: String(d.fecha_arranque || ''), plazo_dias: Number(d.plazo_dias) || 7, rezago_dias: Number(d.rezago_dias) || 10,
      topes: (d.montos.topes || []).map(Number), edificios: d.edificios.map(function (e) { return { id: String(e.id), nombre: String(e.nombre) }; }),
      linea_base: String((d.linea_base || {}).fecha || ''),
      // Las áreas que trae esta revisión y cómo leyó el cierre la tabla de responsables (M2, bloque 1). Un archivo de antes no los trae.
      areas: (Array.isArray(d.areas) ? d.areas : []).map(function (a) { return String(a).substring(0, 40); }).slice(0, 40),
      responsables: _mandoResponsablesDe_(d.responsables),
      falla: '', falla_ms: 0, falla_archivo_ms: 0
    });
  } catch (err) {
    return _mandoFalla_(estado, 'no se pudieron escribir las hojas (' + String(err && err.message || err).substring(0, 120) + ')', ahora, 0);
  } finally { try { candado.releaseLock(); } catch (e) {} }
  _mandoCalentar_();      // las portadas de siempre quedan armadas con esta carga: abrir una no espera a leer las hojas
  // M2, pieza 4.6: lo aceptado que le toca al WMS (la tarea de recuento, el número del SIC). Después de la carga y fuera
  // de su candado: si falla, la carga ya quedó, y lo que no se hizo se intenta con el archivo siguiente.
  var tr = { recuentos: 0, referencias: 0, reintentar: 0, no_se_pudo: 0 };
  try { tr = _mandoTrabajosM2_(d.m2, ahora); } catch (errT) { Logger.log('[Centro de mando] trabajos de M2: ' + String(errT && errT.message || errT).substring(0, 120)); }
  return { ok: true, nuevo: true, texto: 'Cargada la revisión de las ' + String(d.revision.hora).substring(11, 16) + ': ' + d.casos.length + ' casos.' +
    (tr.recuentos ? ' Tareas de recuento creadas: ' + tr.recuentos + '.' : '') + (tr.referencias ? ' Números del SIC copiados: ' + tr.referencias + '.' : '') +
    (tr.reintentar ? ' Sin hacer todavía (se intenta con la próxima revisión): ' + tr.reintentar + '.' : '') +
    (tr.no_se_pudo ? ' No se pudieron hacer: ' + tr.no_se_pudo + ' (la columna Hecho del buzón dice por qué).' : '') };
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
  var texto = _mandoCargar_().texto;
  // M2, bloque 1: si la tabla de responsables cambió, el mismo reloj le deja al cierre el archivo con las tres hojas.
  try { _mandoWmsSacar_(false); } catch (err2) { /* queda pendiente: sale en la vuelta siguiente */ }
  // M2, bloque 2: y las acciones nuevas del buzón (mando_buzon.json), si las hay.
  try { _mandoBuzonSacar_(false); } catch (err3) { /* queda pendiente: sale en la vuelta siguiente */ }
  return texto;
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
  // Solo las columnas que la hoja tiene: una hoja de antes del bloque 1 de M2 puede no llegar a «Dueno» y «Seguimiento».
  var v = h.getRange(2, 1, h.getLastRow() - 1, Math.min(MANDO_COL_CASOS.length, h.getMaxColumns())).getValues();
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
 * `casos` (solo lo pasan las portadas que llevan montos: Coordinador, Sucursal y Directiva): además, su dinero, con la
 * pérdida y lo que está por cerrar por separado (dirección, 02/12/2026: «el rezago sale con su monto, aparte de lo del
 * día»; 03/12/2026: en su propia línea, debajo y aparte, en las cinco portadas). Se suma de los casos de esos mismos
 * edificios, sin lo que espera política: los mismos que cuenta `total`. `conSinAlmacen` (la Directiva, que lo ve todo):
 * también los casos sin almacén, que ya no cuentan arriba (ahí va solo el día a día) y si no se perderían de los dos lados.
 */
function _mandoRezago_(D, edificios, casos, conSinAlmacen) {
  var r = { total: 0, criticos: 0, tanda: 0, cerrados: 0 };
  edificios.forEach(function (ed) {
    var k = D.kpi[ed] || {};
    r.total += Number(k.rezago) || 0; r.criticos += Number(k.rezago_criticos) || 0;
    r.tanda += Number(k.tanda_total) || 0; r.cerrados += Number(k.tanda_cerrados) || 0;
  });
  if (casos) {
    var din = _mandoDinero_(casos.filter(function (c) { return conSinAlmacen || edificios.indexOf(c.edificio) >= 0; }), true);
    Object.keys(din).forEach(function (k) { r[k] = din[k]; });
  }
  return r;
}
/**
 * El dinero de unos casos, con la pérdida y lo que está por cerrar por separado, sin lo que espera política (no es de nadie
 * hasta que se decida). `rezago`: true, solo el rezago; false, solo el día a día. Dirección, 03/12/2026: «Pérdida abierta»
 * y «Por cerrar» son solo del día a día; el rezago va en su propia línea, con su dinero.
 */
function _mandoDinero_(casos, rezago) {
  var per = 0, cer = 0, o = { perdida_rd: 0, perdida_casos: 0, por_cerrar_rd: 0, por_cerrar_casos: 0 };
  casos.forEach(function (c) {
    if (c.en_espera_de || !c.rezago !== !rezago) return;
    if (c.naturaleza === 'perdida') { per += Number(c.monto) || 0; o.perdida_casos++; }
    else if (c.naturaleza === 'por_cerrar') { cer += Number(c.monto) || 0; o.por_cerrar_casos++; }
  });
  o.perdida_rd = Math.round(per * 100) / 100;
  o.por_cerrar_rd = Math.round(cer * 100) / 100;
  return o;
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
  return { grupos: grupos, cuenta: total, rezago: _mandoRezago_(D, edificios, casos),
    lineaBase: { fecha: lb.fecha || '', repetidos: (lb.total || {}).repetidos, repiten: (lb.repiten || []).slice(0, 5), senales: lb.senales || [] } };
}

function _mandoPortadaSucursal_(D, ed, casos) {
  var k = D.kpi[ed] || {};
  var suyos = casos.filter(function (c) { return c.edificio === ed; });
  var dia = suyos.filter(function (c) { return !c.en_espera_de && !c.rezago; }).sort(_mandoPorPlazo_);
  return {
    dinero: _mandoDinero_(suyos, false),             // solo el día a día (03/12/2026); el rezago, con su dinero, en `rezago`
    cuenta: { criticos_vencidos: k.criticos_vencidos || 0, por_resolver: dia.length, vencidos: dia.filter(function (c) { return c.vencido; }).length, rezago: k.rezago || 0 },
    rezago: _mandoRezago_(D, [ed], suyos),
    casos: dia.map(function (c) { return _mandoCasoLista_(c, true); }),
    espera: _mandoEspera_(casos.filter(function (c) { return c.edificio === ed; }), D.estado.fecha, true),
    meta: _mandoMetaEdificio_(D, ed),
    topes: (D.estado.topes || []).slice(0, 2)
  };
}

function _mandoPortadaDirectiva_(D, edificios, casos) {
  // Arriba y por sucursal, la pérdida y lo por cerrar son solo del día a día (dirección, 03/12/2026); el rezago va en su
  // propia línea, con su dinero, y con los casos sin almacén: lo de arriba más el rezago es lo que se veía antes.
  var lb = D.lineaBase, tot = lb.total || {}, criticos = 0, dia = _mandoDinero_(casos, false);
  var sucursales = edificios.map(function (ed) {
    var k = D.kpi[ed] || {}, e = (lb.edificio || {})[ed] || {}, d = _mandoDinero_(casos.filter(function (c) { return c.edificio === ed; }), false);
    criticos += k.criticos_vencidos || 0;
    return { edificio: ed, merma_pct: e.merma_pct, exactitud: e.exactitud, tolerancia: e.tolerancia, perdida_rd: d.perdida_rd, por_cerrar_rd: d.por_cerrar_rd,
      criticos_vencidos: k.criticos_vencidos || 0, rezago: k.rezago || 0, abiertos: k.abiertos || 0,
      con_responsable: k.abiertos ? Math.round((k.con_responsable || 0) * 100 / k.abiertos) : 0 };
  });
  return {
    dinero: { perdida_rd: dia.perdida_rd, perdida_casos: dia.perdida_casos, por_cerrar_rd: dia.por_cerrar_rd, por_cerrar_casos: dia.por_cerrar_casos,
      merma_rd: tot.merma_rd, faltantes_rd: tot.faltantes_rd, sobrantes_rd: tot.sobrantes_rd, nota_merma: lb.nota_merma || '', fecha: lb.fecha || '', periodo: lb.periodo || '' },
    decisiones: _mandoEspera_(casos, D.estado.fecha, true),
    sucursales: sucursales,
    cuenta: { criticos_vencidos: criticos },
    rezago: _mandoRezago_(D, edificios, casos, true),
    metas: lb.metas || {},
    faltantes: (lb.faltantes || []).slice(0, 5), top20_pct: tot.top20_pct, meses: lb.meses || []
  };
}

function _mandoPortadaRepartir_(D, edificios, casos) {
  var vivos = casos.filter(function (c) { return !c.en_espera_de; }), celdas = {}, areas = {}, porEdificio = {}, sinAlmacen = 0, conDueno = 0;
  vivos.forEach(function (c) {
    if (c.con_responsable) conDueno++;
    if (edificios.indexOf(c.edificio) < 0) { sinAlmacen++; return; }
    var x = celdas[c.area + '|' + c.edificio] = celdas[c.area + '|' + c.edificio] || { casos: 0, rezago: 0, dias: 0, con_dueno: 0, duenos: [] };
    x.casos++; if (c.rezago) x.rezago++; if (c.con_responsable) x.con_dueno++;
    if (c.dueno && x.duenos.indexOf(c.dueno) < 0) x.duenos.push(c.dueno);      // M2, bloque 1: quiénes son, por su número
    x.dias = Math.max(x.dias, Math.floor(c.horas / 24));
    areas[c.area] = (areas[c.area] || 0) + 1;
    var p = porEdificio[c.edificio] = porEdificio[c.edificio] || { casos: 0, rezago: 0 };
    p.casos++; if (c.rezago) p.rezago++;
  });
  var mv = _mandoMovimiento_(D.movimiento, edificios.concat(['sin'])), n = mv.dias.length || 1, t = D.kpi.todos || {};
  var sinDueno = 0;
  Object.keys(celdas).forEach(function (k) { if (!celdas[k].con_dueno) sinDueno++; celdas[k].duenos.sort(); });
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
  r.dato = { hora: estado.hora, hora_ms: estado.hora_ms, ejecucion: estado.ejecucion, cada_min: estado.cada_min || 30, minutos: min, viejo: _mandoViejo_(estado, ahora),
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

// ══ Rediseño R2 a R5 · las cuatro portadas con el molde de la guía (03/12/2026) ═════════════════════════════════════════
//
// Plan: planificacion/centro-de-mando/rediseno/propuesta.md, sección 8. La forma: maqueta.html y recepcion.html de esa
// carpeta (la guía visual del 23/11, casi calcada). Dirección, 03/12/2026: «R2 a R5: las cuatro portadas con el molde de la
// guía. Admin · Repartir sin cambios.» y «La agenda de recepción de la semana, con la lista de la TV, solo para mirar.»
//
// mandoGuia es otra puerta, al lado de mandoPortada (que sigue igual: la usan Repartir y el cotejo con el cierre). Devuelve
// lo que la página necesita para pintar la portada como la maqueta: los casos de sus edificios (con su código corto), la
// línea base, el movimiento, los 12 meses, los sensibles, la agenda de hoy y, para los niveles 3 a 5, la agenda de
// recepción de la semana. Las mismas reglas de siempre:
//   - es una PUERTA (va en la lista del envoltorio, WMS_CON_TOKEN): sin sesión no pasa de la primera línea; quién es y qué
//     le toca lo decide el servidor (_mandoCualPortada_);
//   - cada quien recibe solo sus edificios (la Directiva y el Admin, todo);
//   - al nivel 3 no le llega ningún monto: se arma sin ellos y _mandoSinDinero_ pasa por encima. Por eso los 12 meses van en
//     «por_mes» y no en «meses» (la red de seguridad borra toda llave «meses»: la de la línea base es dinero).

var MANDO_GUIA_CAMPOS = ['id', 'codigo', 'regla', 'tipo', 'que', 'edificio', 'almacen', 'area', 'ref', 'producto', 'productos', 'dif', 'monto', 'detectado',
  'plazo', 'vence_en', 'vencido', 'rezago', 'critico', 'naturaleza', 'en_espera_de', 'nivel_actual',
  // M2, pieza 4.2 (08/12/2026): el dueño y el paso de cada caso, para todos. m2_puede y m2_contaron se guardan con la guía
  // armada pero NUNCA salen así: mandoGuia los cambia por lo de quien abre (_mandoGuiaDePersona_).
  'dueno', 'm2_estado', 'm2_texto', 'm2_paso', 'm2_nivel', 'm2_tiene', 'm2_vence', 'm2_marcado', 'm2_vencio', 'm2_puede', 'm2_contaron',
  // M2, pieza 4.4 (08/12/2026): quién da seguimiento (el grupo del Coordinador) y si el ajuste lleva segunda firma.
  'seguimiento', 'm2_segunda',
  // M2, bloque 4 (08/12/2026): la comparación con el conteo anterior (solo cantidades: la ve también el nivel 3).
  'm2_cmp',
  // M2, pieza 4.6 (09/12/2026): en qué va el recuento pedido (sin montos: lo ven todos).
  'm2_recuento'];
var MANDO_GUIA_PORTADAS = ['encargado', 'coordinador', 'sucursal', 'directiva'];
var MANDO_TROZO_CACHE = 90000;    // la caché guarda hasta 100 KB por llave: lo grande va en trozos

/** Las cuatro portadas: lo que pinta la página. Repartir no pasa por aquí (contesta {usar: 'portada'}). */
function mandoGuia(token, vista, edificio) {
  var s = _mandoQuien_(_sesion_(token)), t0 = Date.now();
  var portada = _mandoCualPortada_(s, vista);
  if (!portada) return { ok: false, motivo: s.nivel ? 'sin_portada' : 'sin_nivel' };
  var r = { ok: true, portada: portada, nivel: MANDO_NIVEL_DE[portada], admin: s.admin, vistas: s.admin ? MANDO_PORTADAS.slice() : [portada] };
  if (MANDO_GUIA_PORTADAS.indexOf(portada) < 0) { r.usar = 'portada'; return r; }
  var estado = _mandoEstado_();
  if (!_mandoHayDatos_(estado)) { r.sinDatos = true; return JSON.parse(JSON.stringify(r)); }
  var todos = _mandoEdificios_((estado.edificios || []).map(function (e) { return e.id; }).filter(function (e) { return e !== 'sin'; }));
  var permitidos = (s.admin || s.nivel === 6) ? todos : todos.filter(function (e) { return s.edificios.indexOf(e) >= 0; });
  var nombres = {};
  (estado.edificios || []).forEach(function (e) { nombres[e.id] = e.nombre; });
  var deUno = portada === 'encargado' || portada === 'sucursal';
  var ed = permitidos.indexOf(String(edificio == null ? '' : edificio)) >= 0 ? String(edificio) : (permitidos[0] || '');
  r.edificios = permitidos.map(function (e) { return { id: e, nombre: nombres[e] || e }; });
  var ahoraG = _accesoAhora_(), min = Math.round((ahoraG - estado.hora_ms) / 60000);
  r.dato = { hora: estado.hora, hora_ms: estado.hora_ms, ejecucion: estado.ejecucion, cada_min: estado.cada_min || 30, minutos: min, viejo: _mandoViejo_(estado, ahoraG),
    linea_base: estado.linea_base || '', formato: estado.formato_archivo || estado.formato };
  if (s.admin && estado.falla) r.dato.falla = estado.falla;
  if (deUno) {
    r.edificio = ed;
    if (!ed) { r.sinEdificio = true; return JSON.parse(JSON.stringify(r)); }
  }
  var g = _mandoGuiaDe_(estado, portada, deUno ? [ed] : (portada === 'directiva' ? todos : permitidos), null);
  r.guia = _mandoGuiaDePersona_(g.guia, s.id);      // M2, pieza 4.2: sus acciones, y nada de las de los demás
  r.mias = _mandoMisAcciones_(s.id, ahoraG);         // lo que mandó en 14 días, con la respuesta del cierre («Enviado» / «No entró»)
  r.causas = MANDO_CAUSAS.map(function (x) { return [x[0], x[1]]; });       // pieza 4.3: la lista de «Justificar» y «Causa encontrada»
  r.gente = _mandoGenteParaRecuento_(r.guia);      // pieza 4.3: a quién se le puede pedir un recuento, solo donde le toca pedirlo
  if (!(r.nivel >= 4)) _mandoSinDinero_(r);
  r.ms = Date.now() - t0;
  if (s.admin) r.ya_armada = g.ya_armada;
  return JSON.parse(JSON.stringify(r));
}

/**
 * M2, pieza 4.2 (08/12/2026). Dirección, 07/12/2026: «El cierre publica quién puede qué: sí.» La guía armada (la misma para
 * todos los de esa portada) trae de cada caso quién puede qué (m2_puede) y quién contó (m2_contaron). Aquí se cambian por
 * lo de quien abre: `puede`, sus acciones (vacío si no tiene ninguna), y `contaron` solo si puede pedir el recuento (a
 * ellos no se les pide). Lo de los demás no sale nunca. Cambia la guía que recibe (es una copia de esa llamada).
 */
function _mandoGuiaDePersona_(guia, usuario) {
  var yo = _mandoId_(usuario);
  ((guia && Array.isArray(guia.casos)) ? guia.casos : []).forEach(function (c) {
    var p = _mandoPuedeLimpio_(c.m2_puede), mias = (yo && p[yo]) ? p[yo] : [];
    c.puede = mias;
    if (mias.indexOf('recontar') >= 0) c.contaron = _mandoGenteLimpia_(c.m2_contaron);
    delete c.m2_puede;
    delete c.m2_contaron;
  });
  return guia;
}

/**
 * M2, pieza 4.3 (08/12/2026): para «Pedir recuento», quién está activo en cada almacén donde esta persona puede pedirlo
 * (algún caso de la guía con «recontar» entre sus acciones): {almacen: [números]}. Sin ese botón, {}: la lista no sale.
 * La página quita a quienes contaron la línea (c.contaron); la puerta lo vuelve a mirar.
 */
function _mandoGenteParaRecuento_(guia) {
  var alms = {};
  ((guia && Array.isArray(guia.casos)) ? guia.casos : []).forEach(function (c) {
    if (c.almacen && Array.isArray(c.puede) && c.puede.indexOf('recontar') >= 0) alms[String(c.almacen)] = 1;
  });
  var k = Object.keys(alms);
  return k.length ? _mandoGenteDe_(k) : {};
}

/**
 * M2, pieza 4.2: lo que esta persona mandó en los últimos MANDO_BUZON_DIAS días, la más nueva primero:
 * [{id, fecha, caso, accion, estado, motivo, decidida}]. Sin estado: todavía no lo ve el cierre («Enviado»); «rechazada»
 * con su motivo: «No entró». Solo sus filas del buzón; los datos que mandó no vuelven. Nunca lanza: sin hoja, [].
 */
var MANDO_MIAS_TOPE = 200;
function _mandoMisAcciones_(usuario, ahora) {
  var yo = _mandoId_(usuario), out = [];
  if (!yo) return out;
  try {
    var h = getWmsSheet_().getSheetByName(MANDO_HOJA_BUZON);
    if (!h || h.getLastRow() < 2) return out;
    var ancho = Math.max(h.getLastColumn(), 1), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
    var col = {};
    MANDO_BUZON_COLS.forEach(function (k) { col[k] = enc.indexOf(k); });
    if (col.AccionID < 0 || col.UsuarioID < 0) return out;
    var n = Math.min(h.getLastRow() - 1, MANDO_BUZON_LEER), v = h.getRange(h.getLastRow() - n + 1, 1, n, ancho).getValues();
    var desde = Utilities.formatDate(new Date((ahora || _accesoAhora_()) - MANDO_BUZON_DIAS * 86400000), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
    var de = function (r, k) { return col[k] < 0 ? '' : r[col[k]]; };
    for (var i = v.length - 1; i >= 0 && out.length < MANDO_MIAS_TOPE; i--) {
      var r = v[i], f = de(r, 'Fecha');
      var ts = f instanceof Date ? Utilities.formatDate(f, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss') : _mandoTxt_(f).substring(0, 19);
      if (_mandoId_(de(r, 'UsuarioID')) !== yo || !_mandoTxt_(de(r, 'AccionID')) || ts < desde) continue;
      var est = _mandoTxt_(de(r, 'Estado'));
      out.push({ id: _mandoTxt_(de(r, 'AccionID')), fecha: ts.substring(0, 16), caso: _mandoTxt_(de(r, 'CasoID')), accion: _mandoTxt_(de(r, 'Accion')),
        estado: Object.prototype.hasOwnProperty.call(MANDO_BUZON_ESTADOS, est) ? est : '', motivo: _mandoTxt_(de(r, 'Motivo')).substring(0, 400),
        decidida: _mandoTxt_(de(r, 'Decidida')).substring(0, 16) });
    }
  } catch (err) { return []; }
  return out;
}

/** Lo de una portada, ya armado (de la caché, en trozos) o armado ahora y guardado. {guia, ya_armada}. */
function _mandoGuiaDe_(estado, portada, edificios, D, extra) {
  var clave = 'mandog_' + MANDO_CACHE_SAL + '_' + estado.hora_ms + '_' + (estado.archivo_ms || 0) + '_' + portada + '_' + edificios.join('.');
  var cache = CacheService.getScriptCache();
  if (!D) {
    var texto = _mandoCacheLeer_(cache, clave);
    if (texto) { try { return { guia: JSON.parse(texto), ya_armada: true }; } catch (err) { /* se arma otra vez */ } }
    D = _mandoDatos_();
  }
  // Copia ANTES de quitar el dinero: lo armado comparte objetos con D y con los extras, y _mandoCalentar_ arma la del
  // nivel 3 antes que la del Coordinador con los mismos (03/12/2026: sin la copia, la del 4 salía sin la merma en RD$).
  var g = JSON.parse(JSON.stringify(_mandoGuiaArmar_(D, portada, edificios, extra || _mandoLeerExtra_())));
  if (!(MANDO_NIVEL_DE[portada] >= 4)) _mandoSegundaSinPorque_(_mandoSinDinero_(g));
  try { _mandoCacheGuardar_(cache, clave, JSON.stringify(g)); } catch (err2) { /* sin caché sigue funcionando: solo tarda más */ }
  return { guia: g, ya_armada: false };
}

function _mandoCacheGuardar_(cache, clave, texto) {
  var o = {}, n = Math.ceil(texto.length / MANDO_TROZO_CACHE);
  if (n > 8) return;                                   // más de 720 KB: no se guarda
  for (var i = 0; i < n; i++) o[clave + '#' + i] = texto.substring(i * MANDO_TROZO_CACHE, (i + 1) * MANDO_TROZO_CACHE);
  o[clave + '#n'] = String(n);
  cache.putAll(o, MANDO_CACHE_SEG);
}
function _mandoCacheLeer_(cache, clave) {
  var n = 0;
  try { n = Number(cache.get(clave + '#n')) || 0; } catch (err) { return null; }
  if (!n) return null;
  var llaves = [];
  for (var i = 0; i < n; i++) llaves.push(clave + '#' + i);
  var t = cache.getAll(llaves), partes = [];
  for (var j = 0; j < n; j++) { if (typeof t[llaves[j]] !== 'string') return null; partes.push(t[llaves[j]]); }
  return partes.join('');
}

/**
 * Lo que pinta una portada con el molde de la guía. `edificios`: los suyos (la Directiva, todos; sus casos sin almacén
 * también). Los 12 meses y la línea base, solo de sus edificios y del total. La agenda de recepción, solo a los niveles 3 a 5.
 */
function _mandoGuiaArmar_(D, portada, edificios, extra) {
  var todo = portada === 'directiva', lb = D.lineaBase || {}, ex = extra || {};
  var casos = D.casos.filter(function (c) { return todo || edificios.indexOf(c.edificio) >= 0; }).map(function (c) {
    var o = {};
    MANDO_GUIA_CAMPOS.forEach(function (k) { o[k] = c[k] === undefined ? null : c[k]; });
    return o;
  });
  var suyos = function (obj) {
    var o = {};
    Object.keys(obj || {}).forEach(function (k) { if (todo || k === 'todos' || edificios.indexOf(k) >= 0) o[k] = obj[k]; });
    return o;
  };
  var series = null;
  if (ex.series && ex.series.edificios) {
    var eds = {};
    Object.keys(suyos(ex.series.edificios)).forEach(function (k) {
      var x = ex.series.edificios[k] || {};
      eds[k] = { por_mes: x.meses || {}, total: x.total || {} };
    });
    series = { al: ex.series.al, lista: ex.series.meses || [], ed: eds };
  }
  var agendaTv = null;
  if (portada !== 'directiva' && ex.agenda_tv && ex.agenda_tv.edificios) {
    agendaTv = JSON.parse(JSON.stringify(ex.agenda_tv));
    agendaTv.edificios = suyos(agendaTv.edificios);
    delete agendaTv.edificios.todos;
  }
  var ah = ex.agenda_hoy || null;
  // Los ajustes cerrados sin firma (04/12/2026, solo para mirar): cada quien los de sus sucursales; el Encargado de Sucursal,
  // solo los que llevarían su firma; la Directiva no los ve (no tiene «Recepción y conteos»). El valor va en «monto».
  var ajustes = null;
  if (portada !== 'directiva' && ex.ajustes && Array.isArray(ex.ajustes.filas)) {
    ajustes = { copia: ex.ajustes.copia || '', dias: Number(ex.ajustes.dias) || 30, filas: ex.ajustes.filas.filter(function (f) {
      return edificios.indexOf(String(f.edificio)) >= 0 && (portada !== 'sucursal' || f.firma === 'sucursal');
    }) };
  }
  return {
    revision: { hora: D.estado.hora, ejecucion: D.estado.ejecucion },
    plazo_dias: D.estado.plazo_dias, rezago_dias: D.estado.rezago_dias,
    casos: casos,
    linea_base: { fecha: lb.fecha || '', periodo: lb.periodo || '', metas: lb.metas || {}, total: lb.total || {}, edificio: suyos(lb.edificio),
      faltantes: lb.faltantes || [], repiten: lb.repiten || [], senales: lb.senales || [], meses: lb.meses || [] },
    movimiento: D.movimiento,
    series: series,
    sensibles: ex.sensibles || [],
    agenda_hoy: ah ? { copia: ah.copia || '', abiertas: (ah.abiertas || []).filter(function (a) { return todo || edificios.indexOf(a.edificio) >= 0; }) } : null,
    agenda_tv: agendaTv,
    ajustes: ajustes
  };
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
    var extra = _mandoLeerExtra_();      // las cuatro portadas con el molde de la guía (R2 a R5)
    todos.forEach(function (ed) { _mandoGuiaDe_(estado, 'encargado', [ed], D, extra); _mandoGuiaDe_(estado, 'sucursal', [ed], D, extra); n += 2; });
    _mandoGuiaDe_(estado, 'coordinador', todos, D, extra); _mandoGuiaDe_(estado, 'directiva', todos, D, extra); n += 2;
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
  var ahoraC = _accesoAhora_(), min = Math.round((ahoraC - D.estado.hora_ms) / 60000);
  var out = { origen: 'wms', revision: { ejecucion: D.estado.ejecucion, hora: D.estado.hora, formato: D.estado.formato },
    dato: { minutos: min, viejo: _mandoViejo_(D.estado, ahoraC), falla: D.estado.falla || '' }, porEdificio: {} };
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
    if (accion === 'cargar') {
      texto = _mandoCargar_().texto;
      // «Cargar ahora» hace lo mismo que una vuelta del reloj: también le deja al cierre la tabla de responsables, si cambió.
      var sale = _mandoWmsSacar_(false);
      if (sale.nuevo) texto += ' La tabla de responsables salió para el cierre.';
      else if (!sale.ok) texto += ' La tabla de responsables no pudo salir para el cierre: ' + sale.texto;
      var buzon = _mandoBuzonSacar_(false);
      if (buzon.nuevo) texto += ' Las acciones del buzón salieron para el cierre.';
      else if (!buzon.ok) texto += ' Las acciones del buzón no pudieron salir para el cierre: ' + buzon.texto;
    }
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

// ══ M2 «Actuar», bloque 1 · Quién responde (02/12/2026) ═════════════════════════════════════════════════════════════════
//
// Plan: planificacion/centro-de-mando/m2-plan.md, con visto bueno de la dirección el 01/12/2026.
//
// TRES HOJAS, que llena el Admin en «Repartir»:
//   WMS_Mando_Areas    una fila por área y almacén: el dueño; el otro dueño, donde hay dos (Logística del 101 y del 102: el de
//                      la compra que entró al SIC sin recepción, o antes de ella); y quién da seguimiento.
//   WMS_Mando_Config   una fila por almacén: el nivel 4, el nivel 5 (puede ir vacío: la escalera se lo salta), el titular y el
//                      alterno de la segunda firma y desde qué monto, y quién registra «Ajustado en el SIC» y su alterno.
//   WMS_Mando_SIC      qué usuario del SIC es cada persona, por empresa. Un usuario del SIC puede estar en más de una persona
//                      (compartido). El día que deja de estarlo, la fila se queda con su fecha de fin: no se borra.
//
// LAS REGLAS
//   - Las personas van solo por su número de usuario del WMS. Aquí no hay ningún nombre, ni se manda ninguno al navegador.
//   - Solo el Admin (ADMIN_USUARIOS con rol ADMIN): a cualquier otra sesión el servidor le contesta que no tiene permiso.
//   - Se guarda una celda por llamada, dentro del candado, releyendo la hoja: si otra persona la cambió mientras tanto, no
//     se escribe. Lo que no cambia no deja fila.
//   - Cada cambio deja su fila en WMS_Auditoria (mando_areas, mando_config, mando_sic). De ahí sale el resumen semanal de
//     la Directiva (lo envía M3; mandoTablas ya trae los de los últimos siete días).
//   - CUATRO AVISOS QUE NO BLOQUEAN: un dueño de nivel 1 o 2 (o sin nivel); alguien dos veces en una escalera; la segunda
//     firma en manos del Encargado de Almacén; un usuario del SIC cruzado con más de una persona.
//   - LO QUE SÍ SE RECHAZA, porque no puede ser: el nivel 4 (Coordinador de Operaciones) como titular o alterno de la
//     segunda firma (nunca firma ajustes), un alterno que es la misma persona que su titular, y un segundo dueño igual al
//     primero.
//
// LO QUE SALE HACIA EL CIERRE
//   El reloj que carga lo publicado (cada 5 minutos) deja en la misma carpeta mando_wms.json, con las tres hojas, cuando
//   cambiaron. No sale con cada guardado. El origen lo pone este servidor, no la página: «prueba» en cualquier libro, salvo
//   donde la propiedad MANDO_ORIGEN diga «original».

var MANDO_HOJA_AREAS = 'WMS_Mando_Areas';
var MANDO_HOJA_CONFIG = 'WMS_Mando_Config';
var MANDO_HOJA_SIC = 'WMS_Mando_SIC';
var MANDO_ALMACENES = ['101', '102', '202', '203'];
var MANDO_AREAS = ['Inventario', 'Almacén', 'Despacho', 'Saldos', 'Logística', 'Sistemas', 'Facturación'];
var MANDO_AREAS_ENCARGADO = ['Inventario', 'Almacén', 'Despacho'];     // las del Encargado de Almacén, que es quien da el visto bueno
var MANDO_EMPRESAS = ['DPE', 'OPT'];
var MANDO_TABLAS = {
  areas: { hoja: MANDO_HOJA_AREAS, accion: 'mando_areas', llave: ['Area', 'AlmacenID'], campos: ['Dueno', 'DuenoSinRecepcion', 'Seguimiento'] },
  config: { hoja: MANDO_HOJA_CONFIG, accion: 'mando_config', llave: ['AlmacenID'],
    campos: ['Nivel4', 'Nivel5', 'FirmaTitular', 'FirmaAlterno', 'FirmaDesde', 'RegistraSIC', 'RegistraSICAlterno'] },
  sic: { hoja: MANDO_HOJA_SIC, accion: 'mando_sic', llave: ['UsuarioID', 'Empresa', 'UsuarioSIC'], campos: ['Hasta'] }
};
var MANDO_CAMPO_TEXTO = { Dueno: 'Dueño', DuenoSinRecepcion: 'Dueño de la compra sin recepción', Seguimiento: 'Seguimiento', Nivel4: 'Nivel 4', Nivel5: 'Nivel 5',
  FirmaTitular: 'Segunda firma, titular', FirmaAlterno: 'Segunda firma, alterno', FirmaDesde: 'Segunda firma, desde RD$',
  RegistraSIC: 'Registra «Ajustado en el SIC»', RegistraSICAlterno: 'Registra «Ajustado en el SIC», alterno', Hasta: 'Hasta' };
var MANDO_WMS_ARCHIVO = 'mando_wms.json';        // lo que el WMS le deja al cierre, en la carpeta de centro_mando.json
var MANDO_WMS_FORMATO = 1;
var MANDO_PROP_WMS = 'MANDO_WMS';                // {pendiente, enviado, enviado_ms, falla}: los cambios que hay y los que ya salieron
var MANDO_PROP_ORIGEN = 'MANDO_ORIGEN';
var MANDO_CAMBIOS_DIAS = 7;
var MANDO_CAMBIOS_LEER = 800;                    // los últimos renglones de WMS_Auditoria donde se buscan los cambios de la semana
var MANDO_CAMBIOS_TOPE = 80;

// ── Piezas ───────────────────────────────────────────────────────────────────

/** Un número de usuario para comparar: sin espacios y en mayúsculas («a6» y «A6» son la misma persona). */
function _mandoId_(v) { return String(v == null ? '' : v).trim().toUpperCase(); }
function _mandoMismo_(a, b) { return _mandoId_(a) !== '' && _mandoId_(a) === _mandoId_(b); }
function _mandoHoy_() { return Utilities.formatDate(new Date(_accesoAhora_()), SCRIPT_TIMEZONE, 'yyyy-MM-dd'); }

/** De dónde es lo que se hace en este libro: «original» solo donde alguien lo puso a mano en las propiedades; si no, «prueba». */
function _mandoOrigen_() {
  var v = '';
  try { v = String(PropertiesService.getScriptProperties().getProperty(MANDO_PROP_ORIGEN) || '').trim().toLowerCase(); } catch (e) { v = ''; }
  return v === 'original' ? 'original' : 'prueba';
}

/** Los usuarios del WMS, SIN nombres ni claves: {id, nivel, activo}. La columna de la clave ni se lee (_sesionLibro_). */
function _mandoUsuarios_() {
  var L = _sesionLibro_(), out = [];
  if (!L) return out;
  for (var i = 1; i < L.data.length; i++) {
    var id = String(L.data[i][0] == null ? '' : L.data[i][0]).trim();
    if (id) out.push({ id: id, nivel: _accesoNivel_(L, i), activo: _accesoActivo_(L.data[i][5]) });
  }
  return out;
}
function _mandoUsuarioDe_(usuarios, v) {
  var T = _mandoId_(v);
  for (var i = 0; T && i < usuarios.length; i++) if (_mandoId_(usuarios[i].id) === T) return usuarios[i];
  return null;
}

/** Una celda de una tabla, como texto (o número, el monto). Una fecha que Sheets volvió fecha sale «AAAA-MM-DD». */
function _mandoCelda_(campo, x) {
  if (campo === 'FirmaDesde') { var n = _mandoNum_(x); return n === null ? '' : n; }
  if (x instanceof Date) return Utilities.formatDate(x, SCRIPT_TIMEZONE, 'yyyy-MM-dd');
  var s = String(x == null ? '' : x).trim();
  if (campo === 'AlmacenID' || campo === 'UsuarioSIC') return /^\d+(\.0+)?$/.test(s) ? String(parseInt(s, 10)) : s;
  return campo === 'Hasta' ? s.substring(0, 10) : s;
}
function _mandoIgual_(campo, a, b) {
  if (campo === 'FirmaDesde') return _mandoNum_(a) === _mandoNum_(b);
  return _mandoId_(a) === _mandoId_(b);
}

/** Una tabla como lista de {columna: valor}. Sin la hoja, vacía. Las columnas se buscan por su nombre, estén donde estén. */
function _mandoTablaLeer_(clave) {
  var T = MANDO_TABLAS[clave], cols = T.llave.concat(T.campos), h = getWmsSheet_().getSheetByName(T.hoja), out = [];
  if (!h || h.getLastRow() < 2) return out;
  var v = h.getRange(1, 1, h.getLastRow(), Math.max(h.getLastColumn(), 1)).getValues();
  var enc = v[0].map(function (x) { return String(x).trim(); }), idx = cols.map(function (c) { return enc.indexOf(c); });
  for (var i = 1; i < v.length; i++) {
    var o = {}, conLlave = true;
    cols.forEach(function (c, k) { o[c] = _mandoCelda_(c, idx[k] < 0 ? '' : v[i][idx[k]]); });
    T.llave.forEach(function (c) { if (o[c] === '') conLlave = false; });
    if (conLlave) out.push(o);
  }
  return out;
}
function _mandoTablasLeer_() { return { areas: _mandoTablaLeer_('areas'), config: _mandoTablaLeer_('config'), sic: _mandoTablaLeer_('sic') }; }

/** La hoja de una tabla, con sus columnas. Si no existe, nace aquí. */
function _mandoTablaHoja_(clave) {
  var T = MANDO_TABLAS[clave], cols = T.llave.concat(T.campos), ss = getWmsSheet_(), h = ss.getSheetByName(T.hoja);
  if (!h) { h = ss.insertSheet(T.hoja); try { h.setFrozenRows(1); } catch (e) {} }
  if (h.getLastRow() < 1) h.getRange(1, 1, 1, cols.length).setValues([cols]);
  return h;
}

function _mandoAreasConocidas_(estado, T) {
  var out = MANDO_AREAS.slice(), ya = out.map(_mandoId_);
  var mas = ((estado && estado.areas) || []).concat(((T && T.areas) || []).map(function (a) { return a.Area; }));
  mas.forEach(function (a) { a = String(a == null ? '' : a).trim(); if (a && ya.indexOf(_mandoId_(a)) < 0) { out.push(a); ya.push(_mandoId_(a)); } });
  return out;
}

// ── Los avisos (no bloquean) ─────────────────────────────────────────────────

/**
 * Los cuatro avisos de «Repartir». Función pura: T = {areas, config, sic} como las lee _mandoTablaLeer_; usuarios =
 * [{id, nivel, activo}]; hoy = «AAAA-MM-DD». Devuelve [{tipo, texto}], uno por persona y motivo (no uno por celda).
 */
function _mandoAvisos_(T, usuarios, hoy) {
  var out = [], cfg = {}, juntos = {}, orden = [];
  var juntar = function (tipo, id, donde) {
    var k = tipo + '|' + _mandoId_(id);
    if (!juntos[k]) { juntos[k] = { tipo: tipo, id: String(id).trim(), donde: [] }; orden.push(k); }
    if (juntos[k].donde.indexOf(donde) < 0) juntos[k].donde.push(donde);
  };
  (T.config || []).forEach(function (c) { cfg[c.AlmacenID] = c; });
  (T.areas || []).forEach(function (a) {
    var donde = a.Area + ' del ' + a.AlmacenID, c = cfg[a.AlmacenID] || {};
    [a.Dueno, a.DuenoSinRecepcion].forEach(function (id) {
      if (!id) return;
      var u = _mandoUsuarioDe_(usuarios, id);
      if (!u || !u.activo) juntar('dueno_no_esta', id, donde);
      else if (u.nivel === 1 || u.nivel === 2) juntar('dueno_nivel_' + u.nivel, id, donde);
      else if (!u.nivel) juntar('dueno_sin_nivel', id, donde);
      if (_mandoMismo_(id, c.Nivel4)) juntar('dueno_y_nivel4', id, donde);
      if (_mandoMismo_(id, c.Nivel5)) juntar('dueno_y_nivel5', id, donde);
    });
  });
  (T.config || []).forEach(function (c) {
    if (_mandoMismo_(c.Nivel4, c.Nivel5)) juntar('nivel4_y_nivel5', c.Nivel4, 'del ' + c.AlmacenID);
    var encargados = (T.areas || []).filter(function (a) { return a.AlmacenID === c.AlmacenID && MANDO_AREAS_ENCARGADO.indexOf(a.Area) >= 0 && a.Dueno; })
      .map(function (a) { return a.Dueno; });
    [c.FirmaTitular, c.FirmaAlterno].forEach(function (id) {
      if (id && encargados.some(function (e) { return _mandoMismo_(e, id); })) juntar('firma_encargado', id, 'del ' + c.AlmacenID);
    });
  });
  var TEXTO = {
    dueno_no_esta: function (j) { return 'El usuario ' + j.id + ' es dueño de ' + j.donde.join(', ') + ' y no existe o está inactivo en el WMS.'; },
    dueno_nivel_1: function (j) { return 'El usuario ' + j.id + ' es dueño de ' + j.donde.join(', ') + ' y es de nivel 1: ese nivel no tiene portada en el Centro de mando.'; },
    dueno_nivel_2: function (j) { return 'El usuario ' + j.id + ' es dueño de ' + j.donde.join(', ') + ' y es de nivel 2: ese nivel no tiene portada en el Centro de mando.'; },
    dueno_sin_nivel: function (j) { return 'El usuario ' + j.id + ' es dueño de ' + j.donde.join(', ') + ' y no tiene nivel: no ve el Centro de mando.'; },
    dueno_y_nivel4: function (j) { return 'El usuario ' + j.id + ' está dos veces en la escalera: es dueño y nivel 4 de ' + j.donde.join(', ') + '. Sus casos vencidos suben directo al nivel 5.'; },
    dueno_y_nivel5: function (j) { return 'El usuario ' + j.id + ' está dos veces en la escalera: es dueño y nivel 5 de ' + j.donde.join(', ') + '.'; },
    nivel4_y_nivel5: function (j) { return 'El usuario ' + j.id + ' está dos veces en la escalera: es el nivel 4 y el nivel 5 ' + j.donde.join(', ') + '.'; },
    firma_encargado: function (j) { return 'El usuario ' + j.id + ' tiene la segunda firma ' + j.donde.join(', ') + ' y es también su Encargado de Almacén: firmaría dos veces el mismo ajuste.'; }
  };
  var TIPO = { dueno_no_esta: 'dueno', dueno_nivel_1: 'dueno', dueno_nivel_2: 'dueno', dueno_sin_nivel: 'dueno', dueno_y_nivel4: 'escalera', dueno_y_nivel5: 'escalera',
    nivel4_y_nivel5: 'escalera', firma_encargado: 'firma' };
  orden.forEach(function (k) { var j = juntos[k]; out.push({ tipo: TIPO[j.tipo], texto: TEXTO[j.tipo](j) }); });
  // Un usuario del SIC cruzado con más de una persona. Solo lo vigente: una fila con fecha de fin ya pasada es historia.
  var porSic = {}, llaves = [];
  (T.sic || []).forEach(function (r) {
    if (r.Hasta && hoy && r.Hasta < hoy) return;
    var k = r.Empresa + '|' + r.UsuarioSIC;
    if (!porSic[k]) { porSic[k] = []; llaves.push(k); }
    if (!porSic[k].some(function (x) { return _mandoMismo_(x, r.UsuarioID); })) porSic[k].push(r.UsuarioID);
  });
  llaves.forEach(function (k) {
    if (porSic[k].length < 2) return;
    var p = k.split('|');
    out.push({ tipo: 'sic', texto: 'El usuario ' + p[1] + ' del SIC de ' + p[0] + ' está cruzado con más de una persona: los usuarios ' + porSic[k].join(' y ') +
      '. Lo que ese usuario registre en el SIC se toma como hecho por todos ellos.' });
  });
  return out;
}

// ── Lo que quedó guardado para el resumen semanal de la Directiva ────────────

/** Los cambios a las tres tablas de los últimos siete días, del más nuevo al más viejo: de WMS_Auditoria, que solo crece. */
function _mandoCambios_() {
  var h = getWmsSheet_().getSheetByName(AUDITORIA_HOJA), out = [];
  if (!h || h.getLastRow() < 2) return out;
  var n = Math.min(h.getLastRow() - 1, MANDO_CAMBIOS_LEER), v = h.getRange(h.getLastRow() - n + 1, 1, n, AUDITORIA_COLUMNAS.length).getValues();
  var desde = _accesoAhora_() - MANDO_CAMBIOS_DIAS * 86400000, acciones = Object.keys(MANDO_TABLAS).map(function (k) { return MANDO_TABLAS[k].accion; });
  acciones.push('mando_arranque', 'mando_politica');      // pieza 4.5: la fecha de la tanda y las decisiones de política también
  for (var i = v.length - 1; i >= 0 && out.length < MANDO_CAMBIOS_TOPE; i--) {
    if (acciones.indexOf(String(v[i][2])) < 0) continue;
    var ms = v[i][0] instanceof Date ? v[i][0].getTime() : Date.parse(String(v[i][0]));
    if (!(ms >= desde)) continue;
    out.push({ fecha: _mandoTxt_(v[i][0]), quien: String(v[i][1]), campo: String(v[i][5]), antes: String(v[i][6]), despues: String(v[i][7]) });
  }
  return out;
}

// ── Lo que sale hacia el cierre ──────────────────────────────────────────────

function _mandoWmsEstado_() {
  var e = null;
  try { e = JSON.parse(PropertiesService.getScriptProperties().getProperty(MANDO_PROP_WMS) || 'null'); } catch (err) { e = null; }
  e = (e && typeof e === 'object') ? e : {};
  return { pendiente: Number(e.pendiente) || 0, enviado: Number(e.enviado) || 0, enviado_ms: Number(e.enviado_ms) || 0, falla: String(e.falla || '') };
}
function _mandoWmsGuardar_(e) { PropertiesService.getScriptProperties().setProperty(MANDO_PROP_WMS, JSON.stringify(e)); }
/** Anota que las tablas cambiaron y hay que sacarlas. Va DENTRO del candado, junto a la escritura. */
function _mandoWmsPendiente_() { var e = _mandoWmsEstado_(); e.pendiente++; _mandoWmsGuardar_(e); }

/** Lo que el cierre le devolvió sobre la tabla (en centro_mando.json): con cuál trabajó. null si el archivo es de antes. */
function _mandoResponsablesDe_(r) {
  if (!r || typeof r !== 'object' || Array.isArray(r)) return null;
  return { estado: String(r.estado || '').substring(0, 20), generado: String(r.generado || '').substring(0, 19), generado_ms: Number(r.generado_ms) || 0,
    registro: String(r.registro || '').substring(0, 20) };
}

/**
 * Deja mando_wms.json en la carpeta del Centro de mando, con las tres hojas, si cambiaron desde la última vez (o si
 * `forzar`). Escribe sobre el archivo que haya: no crea otro con el mismo nombre. Devuelve {ok, nuevo, texto}; nunca lanza.
 */
function _mandoWmsSacar_(forzar) {
  var e = _mandoWmsEstado_(), visto = e.pendiente;
  if (!forzar && !(visto > e.enviado)) return { ok: true, nuevo: false, texto: '' };
  try {
    var ahora = _accesoAhora_(), hojas = {}, T = _mandoTablasLeer_();
    Object.keys(MANDO_TABLAS).forEach(function (k) {
      var cols = MANDO_TABLAS[k].llave.concat(MANDO_TABLAS[k].campos);
      var filas = T[k].map(function (r) { return cols.map(function (c) { return r[c]; }); });
      hojas[MANDO_TABLAS[k].hoja] = { columnas: cols, filas: filas, total: filas.length };
    });
    // Pieza 4.5: con la tabla viaja la fecha de la tanda de esta capa ('' = sin tanda). El cierre la guarda en su capa
    // (cierre_semanal/mando.py, leer_tabla; m2_buzon.antes).
    var cuerpo = JSON.stringify({ formato: MANDO_WMS_FORMATO, origen: _mandoOrigen_(),
      generado: Utilities.formatDate(new Date(ahora), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss'), generado_ms: ahora, hojas: hojas,
      capa: { fecha_arranque: _mandoArranque_() } });
    _mandoDejarArchivo_(MANDO_WMS_ARCHIVO, cuerpo);       // sobre todos los que se llamen así; uno nuevo, solo si no hay (08/12/2026)
    // El estado se mueve dentro del candado: un guardado que llegó mientras tanto no se pierde (queda pendiente).
    var r = _conCandado_(function () { var x = _mandoWmsEstado_(); x.enviado = visto; x.enviado_ms = ahora; x.falla = ''; _mandoWmsGuardar_(x); return { success: true }; });
    return { ok: true, nuevo: true, texto: r && r.ocupado ? 'salió; se vuelve a mandar en la vuelta siguiente' : '' };
  } catch (err) {
    var m = String(err && err.message || err).substring(0, 140);
    try { var y = _mandoWmsEstado_(); y.falla = m; _mandoWmsGuardar_(y); } catch (e2) {}
    return { ok: false, nuevo: false, texto: m };
  }
}

// ── Guardar una celda ────────────────────────────────────────────────────────

/**
 * Revisa lo que llega del navegador: {tabla, llave, campo, valor}. Devuelve lo mismo, ya limpio, o {error}. No escribe.
 * T: las tablas como están ahora; usuarios: los del WMS.
 */
function _mandoTablaValidar_(d, T, usuarios, estado) {
  d = d || {};
  var tabla = String(d.tabla || ''), def = MANDO_TABLAS[tabla];
  if (!def) return { error: 'No conozco esa tabla.' };
  var campo = String(d.campo || '');
  if (def.campos.indexOf(campo) < 0) return { error: 'Ese dato no se puede cambiar aquí.' };
  var ll = (d.llave && typeof d.llave === 'object') ? d.llave : {}, llave = {};
  if (tabla === 'areas') {
    var pedida = _mandoId_(ll.Area), area = _mandoAreasConocidas_(estado, T).filter(function (a) { return _mandoId_(a) === pedida; })[0];
    if (!pedida || !area) return { error: 'Esa área no está en el Centro de mando.' };
    llave.Area = area;
  }
  if (tabla === 'sic') {
    var u = _mandoUsuarioDe_(usuarios, ll.UsuarioID);
    if (!u) return { error: 'No existe ese usuario del WMS.' };
    llave.UsuarioID = u.id;
    llave.Empresa = _mandoId_(ll.Empresa);
    if (MANDO_EMPRESAS.indexOf(llave.Empresa) < 0) return { error: 'La empresa es DPE u OPT.' };
    var n = String(ll.UsuarioSIC == null ? '' : ll.UsuarioSIC).trim();
    if (!/^\d{1,6}$/.test(n) || Number(n) < 1) return { error: 'El usuario del SIC es un número.' };
    llave.UsuarioSIC = String(Number(n));
  } else {
    llave.AlmacenID = String(ll.AlmacenID == null ? '' : ll.AlmacenID).trim();
    if (MANDO_ALMACENES.indexOf(llave.AlmacenID) < 0) return { error: 'Ese almacén no es del Centro de mando.' };
  }
  var crudo = d.valor === null || d.valor === undefined ? '' : d.valor, valor;
  if (campo === 'FirmaDesde') {
    if (String(crudo).trim() === '') valor = '';
    else {
      valor = Number(crudo);
      if (isNaN(valor) || valor < 0 || valor > 1e9) return { error: 'El monto va en RD$, sin letras: 5000.' };
      valor = Math.round(valor * 100) / 100;
    }
  } else if (campo === 'Hasta') {
    valor = String(crudo).trim();
    if (valor !== '') {
      var p = /^(\d{4})-(\d{2})-(\d{2})$/.exec(valor), f = p ? new Date(Date.UTC(Number(p[1]), Number(p[2]) - 1, Number(p[3]))) : null;
      if (!f || f.getUTCMonth() !== Number(p[2]) - 1 || f.getUTCDate() !== Number(p[3])) return { error: 'La fecha de fin va como 2026-12-31.' };
    }
  } else {
    valor = '';
    if (String(crudo).trim() !== '') {
      var quien = _mandoUsuarioDe_(usuarios, crudo);
      if (!quien) return { error: 'No existe el usuario ' + String(crudo).trim().substring(0, 20) + ' en el WMS.' };
      if (!quien.activo) return { error: 'El usuario ' + quien.id + ' está inactivo: no puede quedar de responsable.' };
      valor = quien.id;
    }
  }
  // Lo que no puede ser: se mira la fila como quedaría con este cambio.
  var fila = (T[tabla] || []).filter(function (r) { return def.llave.every(function (c) { return _mandoId_(r[c]) === _mandoId_(llave[c]); }); })[0] || {};
  var q = {};
  def.campos.forEach(function (c) { q[c] = c === campo ? valor : fila[c]; });
  if (tabla === 'config') {
    if (_mandoMismo_(q.Nivel4, q.FirmaTitular) || _mandoMismo_(q.Nivel4, q.FirmaAlterno)) {
      return { error: 'El nivel 4 (Coordinador de Operaciones) no firma ajustes: no puede ser titular ni alterno de la segunda firma.' };
    }
    if (_mandoMismo_(q.FirmaTitular, q.FirmaAlterno)) return { error: 'El alterno de la segunda firma tiene que ser otra persona que el titular.' };
    if (_mandoMismo_(q.RegistraSIC, q.RegistraSICAlterno)) return { error: 'El alterno de quien registra en el SIC tiene que ser otra persona.' };
  }
  if (tabla === 'areas' && _mandoMismo_(q.Dueno, q.DuenoSinRecepcion)) return { error: 'El segundo dueño tiene que ser otra persona que el primero.' };
  return { tabla: tabla, llave: llave, campo: campo, valor: valor };
}

/** Cómo se llama un cambio en WMS_Auditoria: «Dueño · Logística del 101», «Usuario del SIC · DPE 20 · usuario 5». Sin nombres. */
function _mandoCambioTexto_(v) {
  if (v.tabla === 'areas') return MANDO_CAMPO_TEXTO[v.campo] + ' · ' + v.llave.Area + ' del ' + v.llave.AlmacenID;
  if (v.tabla === 'config') return MANDO_CAMPO_TEXTO[v.campo] + ' · almacén ' + v.llave.AlmacenID;
  return 'Usuario del SIC · ' + v.llave.Empresa + ' ' + v.llave.UsuarioSIC + ' · usuario ' + v.llave.UsuarioID;
}

/**
 * Escribe la celda. SIEMPRE dentro de _conCandado_. Relee la hoja: si lo que hay no es lo que la pantalla tenía
 * (`antesPantalla`; undefined = no se compara), no escribe. Devuelve {error} · {igual: true} · {antes, despues}.
 */
function _mandoTablaEscribir_(v, antesPantalla) {
  var T = MANDO_TABLAS[v.tabla], cols = T.llave.concat(T.campos), h = _mandoTablaHoja_(v.tabla);
  var datos = h.getRange(1, 1, Math.max(h.getLastRow(), 1), Math.max(h.getLastColumn(), cols.length)).getValues();
  var enc = datos[0].map(function (x) { return String(x).trim(); });
  while (enc.length && enc[enc.length - 1] === '') enc.pop();
  cols.forEach(function (c) { if (enc.indexOf(c) < 0) { enc.push(c); h.getRange(1, enc.length).setValue(c); } });   // una columna que alguien borró
  var fila = -1;
  for (var i = 1; i < datos.length && fila < 0; i++) {
    var es = T.llave.every(function (c) { return _mandoId_(_mandoCelda_(c, datos[i][enc.indexOf(c)])) === _mandoId_(v.llave[c]); });
    if (es) fila = i;
  }
  var col = enc.indexOf(v.campo), antes = fila < 0 ? '' : _mandoCelda_(v.campo, datos[fila][col]);
  if (antesPantalla !== undefined && antesPantalla !== null && !_mandoIgual_(v.campo, antesPantalla, antes)) {
    return { error: 'Otra persona cambió ese dato mientras lo tenías abierto. Aquí está como quedó.' };
  }
  var nueva = fila < 0 && v.tabla === 'sic';          // cruzar a alguien con un usuario del SIC es un cambio aunque no lleve fecha de fin
  if (!nueva && _mandoIgual_(v.campo, antes, v.valor)) return { igual: true };
  var paraHoja = v.campo === 'FirmaDesde' ? v.valor : _mandoT_(v.valor);
  if (fila < 0) {
    var renglon = enc.map(function () { return ''; });
    T.llave.forEach(function (c) { renglon[enc.indexOf(c)] = _mandoT_(v.llave[c]); });
    renglon[col] = paraHoja;
    h.appendRow(renglon);
  } else {
    h.getRange(fila + 1, col + 1).setValue(paraHoja);
  }
  if (v.tabla === 'sic') {
    return nueva ? { antes: 'sin cruzar', despues: v.valor ? 'cruzado hasta el ' + v.valor : 'cruzado' }
                 : { antes: antes ? 'hasta el ' + antes : 'sin fecha de fin', despues: v.valor ? 'hasta el ' + v.valor : 'sin fecha de fin' };
  }
  return { antes: antes, despues: v.valor };
}

/** Todo lo que «Quién responde» enseña: las tres tablas, los avisos, a quién se puede elegir y los cambios de la semana. */
function _mandoTablasTodo_() {
  var T = _mandoTablasLeer_(), usuarios = _mandoUsuarios_(), estado = _mandoEstado_(), w = _mandoWmsEstado_(), r = estado.responsables || {};
  return JSON.parse(JSON.stringify({
    ok: true, areas: T.areas, config: T.config, sic: T.sic, avisos: _mandoAvisos_(T, usuarios, _mandoHoy_()),
    usuarios: usuarios, almacenes: MANDO_ALMACENES.slice(), areasConocidas: _mandoAreasConocidas_(estado, T), empresas: MANDO_EMPRESAS.slice(),
    cambios: _mandoCambios_(), dias: MANDO_CAMBIOS_DIAS,
    // Cómo va el camino al cierre: si hay cambios sin salir, cuándo salió la última tabla y con cuál trabajó la última revisión.
    cierre: { pendiente: w.pendiente > w.enviado, enviado_ms: w.enviado_ms,
      enviado: w.enviado_ms ? Utilities.formatDate(new Date(w.enviado_ms), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss') : '', falla: w.falla,
      usada: r.generado || '', usada_ms: r.generado_ms || 0, estado: r.estado || '', registro: r.registro || '', origen: _mandoOrigen_() }
  }));
}

/**
 * PUERTA. Las tres tablas de «Quién responde», para el Admin: {ok, areas, config, sic, avisos, usuarios, almacenes,
 * areasConocidas, empresas, cambios, cierre}. Sin sesión, «Tu sesión venció»; sin ser el Admin, «No tienes permiso».
 */
function mandoTablas(token) {
  var s = _sesion_(token);
  if (!_mandoEsAdmin_(s)) throw new Error(SESION_SIN_PERMISO);
  return _mandoTablasTodo_();
}

/**
 * PUERTA. Guarda UNA celda de una de las tres tablas. d = {tabla: 'areas'|'config'|'sic', llave: {…}, campo, valor, antes}:
 *   areas   llave {Area, AlmacenID}                campo Dueno · DuenoSinRecepcion · Seguimiento
 *   config  llave {AlmacenID}                      campo Nivel4 · Nivel5 · FirmaTitular · FirmaAlterno · FirmaDesde · RegistraSIC · RegistraSICAlterno
 *   sic     llave {UsuarioID, Empresa, UsuarioSIC} campo Hasta (vacío = vigente). Si la fila no existe, nace: es cruzar a esa persona.
 * `antes`: lo que la pantalla enseñaba; si ya no es eso, no se guarda. Devuelve lo de mandoTablas más {guardado}, o
 * {ok: false, error} con las tablas como están. Deja su fila en WMS_Auditoria.
 */
function mandoTablaGuardar(token, d) {
  var s = _sesion_(token);
  if (!_mandoEsAdmin_(s)) throw new Error(SESION_SIN_PERMISO);
  var v = _mandoTablaValidar_(d, _mandoTablasLeer_(), _mandoUsuarios_(), _mandoEstado_());      // lo lento, fuera del candado
  var falla = function (texto) { var t = _mandoTablasTodo_(); t.ok = false; t.error = texto; return t; };
  if (v.error) return falla(v.error);
  var r = _conCandado_(function () {
    var c = _mandoTablaEscribir_(v, d ? d.antes : undefined);
    if (c.error) return { success: false, error: c.error };
    if (c.igual) return { success: true, igual: true };
    _auditar_(s, MANDO_TABLAS[v.tabla].accion, { campo: _mandoCambioTexto_(v), antes: c.antes, despues: c.despues });
    _mandoWmsPendiente_();
    return { success: true };
  });
  if (!r || r.ocupado) return falla((r && r.msg) || CANDADO_OCUPADO);
  if (!r.success) return falla(r.error);
  var todo = _mandoTablasTodo_();
  todo.guardado = !r.igual;
  return todo;
}

// ══ M2 «Actuar», bloque 2 · El buzón (02/12/2026) ═════════════════════════════════════════════════════════════════════════
//
// Plan: planificacion/centro-de-mando/m2-plan.md. Decisión 1 de la dirección del 01/12/2026: «Buzón: WMS_Mando_Buzon, como
// propones. El archivo a Drive no sale con cada acción: lo saca cada 5 minutos el disparador que ya carga lo publicado, si
// hay filas nuevas. Misma carpeta y mismo acceso que centro_mando.json.»
//
// QUÉ HACE AQUÍ
//   mandoAccion (puerta): alguien hace algo sobre un caso (recontar, justificar, firmar…). Queda UNA fila en WMS_Mando_Buzon
//   con quién (el de la sesión, nunca el que diga la página), cuándo (la hora de aquí, como texto) y qué. Si entra lo decide
//   el cierre (cierre_semanal/m2.py), que sabe quién contó la línea, quién firma y si el documento del SIC cuadra. Aquí se
//   revisa que se pueda leer, que el caso sea de los almacenes de esa persona y, desde la pieza 4.3 (08/12/2026), que la
//   acción esté entre las que el cierre publicó para esa persona en ese caso (_mandoPuertaNo_).
//   El reloj de 5 minutos deja mando_buzon.json (las acciones de los últimos 14 días) cuando hay alguna nueva. El cierre toma
//   cada una una sola vez (por origen y número; cierre_semanal/m2_buzon.py) y contesta en centro_mando.json.
//   La carga de ese archivo escribe lo que contestó en la fila de cada acción (Estado, Motivo, Decidida) y, en
//   WMS_Alertas, en qué paso va cada caso (M2Estado, M2Texto).
//   El origen («prueba» u «original») lo pone este servidor (_mandoOrigen_), no la página.
//
// Los botones están en la ventana del caso (JS_Mando_Guia.html, pieza 4.3); las bandejas por próxima acción son la 4.4.

var MANDO_HOJA_BUZON = 'WMS_Mando_Buzon';
// Las tres últimas las llena la carga de centro_mando.json con lo que contestó el cierre (_mandoBuzonRespuestas_). Vacías:
// el cierre todavía no la ha visto.
var MANDO_BUZON_COLS = ['AccionID', 'Fecha', 'UsuarioID', 'CasoID', 'Accion', 'Datos', 'Estado', 'Motivo', 'Decidida', 'Hecho'];
// «Hecho» (pieza 4.6, 09/12/2026): lo que hizo el WMS con una acción aceptada (la tarea de recuento que creó, o a qué
// conteos copió el número del SIC). Al final: un libro con el buzón de antes la agrega la primera vez (_mandoBuzonColHecho_).
var MANDO_BUZON_ESTADOS = { pendiente: 1, aceptada: 1, rechazada: 1 };    // los de m2.accion (cierre_semanal/sql/15_m2.sql)
var MANDO_BUZON_ARCHIVO = 'mando_buzon.json';     // lo lee cierre_semanal/m2_buzon.py (ARCHIVO_BUZON)
var MANDO_BUZON_FORMATO = 1;
var MANDO_PROP_BUZON = 'MANDO_BUZON';             // {pendiente, enviado, enviado_ms, falla}, como MANDO_WMS
var MANDO_PROP_ARCHIVO = 'MANDO_ARCHIVO|';        // + carpeta|nombre → el número del archivo que el WMS creó ahí (_mandoDejarArchivo_)
var MANDO_BUZON_DIAS = 14;                        // las acciones de cuántos días salen en el archivo
var MANDO_BUZON_LEER = 3000;                      // los últimos renglones de la hoja que se leen para el archivo
// Lo que lleva cada acción: `pide` (sin eso no se guarda) y `puede` (si viene, se guarda). Lo demás que mande la página, no.
// Los nombres son los de cierre_semanal/m2.py (ACCIONES), y los datos, los que lee m2.decidir.
// tomar y devolver_plazo son de la escalera (M2, bloque 3, 07/12/2026): el cierre decide si el caso ya subió a quien las pide.
var MANDO_ACCIONES = {
  recontar: { pide: ['persona'] }, justificar: { pide: ['causa'], puede: ['texto'] }, aprobar: {}, ajustar: { pide: ['causa'], puede: ['texto'] }, visto_bueno: {}, firmar: {},
  devolver: { pide: ['motivo'] }, ajustado_sic: { pide: ['documento'] }, investigar: {}, causa_encontrada: { pide: ['causa'], puede: ['texto'] },
  perdida_confirmada: {}, tomar: {}, devolver_plazo: { pide: ['motivo'] }
};
var MANDO_DATO_LARGO = { persona: 20, causa: 120, texto: 300, motivo: 300, documento: 15 };
var MANDO_DATO_FALTA = { persona: 'Falta a quién se le pide el recuento.', causa: 'Falta la causa.', motivo: 'Falta el motivo.',
  documento: 'Falta el número del documento del SIC.' };
// Pieza 4.6 (09/12/2026, quien opera, respuesta 3a): «Pedir el ajuste» también lleva su causa, de la misma lista.
// M2, pieza 4.3 (08/12/2026): la lista de causas de «Justificar» y «Causa encontrada». Dirección, 07/12/2026: «Unas 8, más
// «Otra» con texto obligatorio. Para cada causa, si es de registro (no se perdió nada) o física (sí se perdió).» Es la
// propuesta del 07/12 (planificacion/centro-de-mando/m2-bloque4-plan.md, «La lista de causas»), que la maqueta aprobada
// trae tal cual; su visto bueno de la dirección sigue pendiente (pregunta 5 del informe del 07/12, 12:55): cambiarla es
// cambiar esta lista. [texto, tipo]: «reg» de registro, «fis» física. Al cierre viaja el texto de la causa.
var MANDO_CAUSAS = [
  ['Error de conteo: el recuento lo corrigió', 'reg'], ['Está en el código hermano (cruce de códigos)', 'reg'],
  ['Error de captura: dígito, unidad, empaque o factor', 'reg'], ['Documento sin registrar: compra, devolución o traslado', 'reg'],
  ['Facturado y todavía en el piso', 'reg'], ['Despachado sin factura, o sobreventa', 'fis'], ['Avería, merma o vencido', 'fis'],
  ['Faltante del proveedor', 'fis'], ['Otra', 'fis']];
var MANDO_CAUSA_OTRA = 'Otra';
var MANDO_OTRA_MIN = 10;          // «Otra» lleva un texto de 10 letras o más

/** Lo que salió hacia el cierre por una propiedad (MANDO_BUZON): {pendiente, enviado, enviado_ms, falla}. */
function _mandoSalidaEstado_(prop) {
  var e = null;
  try { e = JSON.parse(PropertiesService.getScriptProperties().getProperty(prop) || 'null'); } catch (err) { e = null; }
  e = (e && typeof e === 'object') ? e : {};
  return { pendiente: Number(e.pendiente) || 0, enviado: Number(e.enviado) || 0, enviado_ms: Number(e.enviado_ms) || 0, falla: String(e.falla || '') };
}
function _mandoSalidaGuardar_(prop, e) { PropertiesService.getScriptProperties().setProperty(prop, JSON.stringify(e)); }
/** Anota que hay una acción nueva por salir. Va DENTRO del candado, junto a la fila. */
function _mandoBuzonPendiente_() { var e = _mandoSalidaEstado_(MANDO_PROP_BUZON); e.pendiente++; _mandoSalidaGuardar_(MANDO_PROP_BUZON, e); }

/** La hoja del buzón, con sus columnas. Si no existe, nace aquí. */
function _mandoBuzonHoja_() {
  var ss = getWmsSheet_(), h = ss.getSheetByName(MANDO_HOJA_BUZON);
  if (!h) { h = ss.insertSheet(MANDO_HOJA_BUZON); try { h.setFrozenRows(1); } catch (e) {} }
  if (h.getLastRow() < 1) h.getRange(1, 1, 1, MANDO_BUZON_COLS.length).setValues([MANDO_BUZON_COLS.slice()]);
  return h;
}

/**
 * Revisa lo que llega del navegador: {caso, accion, datos}. Devuelve {caso, accion, datos} ya limpio, o {error}. Función
 * pura: no lee hojas ni decide si esa persona puede hacerlo (eso lo decide el cierre, con lo que sabe de cada caso).
 */
function _mandoAccionValidar_(d) {
  if (!d || typeof d !== 'object' || Array.isArray(d)) return { error: 'No llegó la acción.' };
  var accion = String(d.accion == null ? '' : d.accion).trim();
  var def = Object.prototype.hasOwnProperty.call(MANDO_ACCIONES, accion) ? MANDO_ACCIONES[accion] : null;
  if (!def) return { error: 'No conozco esa acción.' };
  var caso = typeof d.caso === 'string' || typeof d.caso === 'number' ? String(d.caso).trim() : '';
  if (!caso) return { error: 'Falta el caso.' };
  if (caso.length > 200) return { error: 'Ese caso no existe.' };
  var vino = (d.datos && typeof d.datos === 'object' && !Array.isArray(d.datos)) ? d.datos : {}, datos = {};
  var pide = def.pide || [], campos = pide.concat(def.puede || []);
  for (var i = 0; i < campos.length; i++) {
    var k = campos[i], x = vino[k];
    var v = (typeof x === 'string' || typeof x === 'number') ? String(x).replace(/[\u0000-\u001f\u007f]+/g, ' ').trim() : '';
    if (k === 'persona') v = _mandoId_(v);
    if (v.length > MANDO_DATO_LARGO[k]) return { error: 'Demasiado largo: hasta ' + MANDO_DATO_LARGO[k] + ' letras.' };
    if (k === 'documento' && v && !/^\d+$/.test(v)) return { error: 'El documento del SIC es un número, sin letras ni espacios.' };
    if (v) datos[k] = v;
    else if (pide.indexOf(k) >= 0) return { error: MANDO_DATO_FALTA[k] };
  }
  if (datos.causa !== undefined) {           // pieza 4.3: la causa es una de la lista, y «Otra» dice cuál
    var causa = MANDO_CAUSAS.filter(function (x) { return x[0] === datos.causa; })[0];
    if (!causa) return { error: 'Esa causa no está en la lista.' };
    if (causa[0] === MANDO_CAUSA_OTRA && String(datos.texto || '').length < MANDO_OTRA_MIN) return { error: '«Otra» lleva un texto de ' + MANDO_OTRA_MIN + ' letras o más.' };
  }
  return { caso: caso, accion: accion, datos: datos };
}

/**
 * M2, pieza 4.3 (08/12/2026). Dirección, 07/12/2026: «La puerta del WMS rechaza lo que no puede ser, y el cierre vuelve a
 * comprobar todo al recibir la acción.» Lo que puede cada quien en cada caso lo publica el cierre (m2_puede, pieza 4.2,
 * con las reglas de m2.decidir): si la acción no está entre las suyas, no entra. El recuento se le pide a alguien activo de
 * ese almacén que no contó la línea. Devuelve el porqué, o '' si pasa.
 * Quien opera, 08/12/2026 (opción a): PRB1 a PRB3, y solo en el clon, pasan al cierre aunque no puedan, y el cierre los
 * rechaza: así la autoprueba M sigue probando el camino entero del buzón. En el original Autoprueba_Clon.js no viaja: ni
 * AUTOPRUEBA_USUARIOS ni _autopruebaEsElClon_ existen y nadie se salta la puerta.
 */
function _mandoPuertaNo_(s, c, v) {
  if (_mandoPruebaDelClon_(s)) return '';
  var yo = _mandoId_(s.id), p = _mandoPuedeLimpio_(c.m2_puede), mias = p[yo] || [];
  if (!Object.keys(p).length) return 'Todavía no se sabe quién puede actuar en este caso. Vuelve a mirar después de la próxima revisión.';
  if (mias.indexOf(v.accion) < 0) return mias.length ? 'Eso no te toca en este caso ahora.' : 'En este caso no te toca ningún paso ahora.';
  if (v.accion === 'recontar') {
    var persona = _mandoId_(v.datos.persona);
    if (_mandoGenteLimpia_(c.m2_contaron).indexOf(persona) >= 0) return 'Esa persona contó la línea: el recuento lo hace otra.';
    if (!c.almacen) return 'Este caso no tiene almacén: el recuento no se puede pedir desde aquí.';
    var gente = _mandoGenteDe_([c.almacen])[String(c.almacen)] || [];
    if (gente.indexOf(persona) < 0) return 'El usuario ' + persona + ' no está activo en el almacén ' + c.almacen + '.';
  }
  return '';
}
/** ¿Es PRB1, PRB2 o PRB3 dentro del clon? Fuera del clon (o en el original, sin la autoprueba) siempre no. */
function _mandoPruebaDelClon_(s) {
  if (typeof AUTOPRUEBA_USUARIOS === 'undefined' || typeof _autopruebaEsElClon_ !== 'function') return false;
  return AUTOPRUEBA_USUARIOS.indexOf(_mandoId_(s && s.id)) >= 0 && _autopruebaEsElClon_() === true;
}

/**
 * Quién está activo en cada almacén: {almacen: [números de usuario]}, de los almacenes pedidos. Solo números: ni nombres ni
 * claves (_sesionLibro_ no lee la columna de la clave). Para «Pedir recuento» (a quién se le puede pedir) y su puerta.
 */
function _mandoGenteDe_(almacenes) {
  var out = {}, L = _sesionLibro_(), pedidos = {};
  (almacenes || []).forEach(function (a) { var k = String(a == null ? '' : a).trim(); if (k && k !== 'null') { pedidos[k] = 1; out[k] = []; } });
  if (!L || !Object.keys(pedidos).length) return out;
  for (var i = 1; i < L.data.length; i++) {
    var id = _mandoId_(L.data[i][0]);
    if (!id || !_accesoActivo_(L.data[i][5])) continue;
    _accesoUsuario_(L, i, '').almacenes.forEach(function (a) { if (pedidos[a] && out[a].indexOf(id) < 0) out[a].push(id); });
  }
  return out;
}

/**
 * PUERTA. Una acción sobre un caso: d = {caso, accion, datos: {persona, causa, texto, motivo, documento}}. Para quien tiene
 * portada (niveles 3 a 6, o el Admin), sobre un caso de la última revisión cargada y de sus almacenes (el nivel 6 y el
 * Admin, de todos). Devuelve {ok: true, id, texto} o {ok: false, error}. Sin sesión, «Tu sesión venció»; sin portada, «No
 * tienes permiso». Deja su fila en WMS_Mando_Buzon y otra en WMS_Auditoria.
 */
function mandoAccion(token, d) {
  var s = _sesion_(token), admin = _mandoEsAdmin_(s), nivel = Number(s.nivel) || 0;
  if (!admin && !(nivel >= 3 && nivel <= 6)) throw new Error(SESION_SIN_PERMISO);
  var v = _mandoAccionValidar_(d);
  if (v.error) return { ok: false, error: v.error };
  var c = null, casos = _mandoLeerCasos_();
  for (var i = 0; i < casos.length && !c; i++) if (casos[i].id === v.caso) c = casos[i];
  if (!c) return { ok: false, error: 'Ese caso ya no está en la última revisión: puede que ya se haya cerrado.' };
  if (!admin && nivel !== 6 && _mandoEdificios_(s.almacenes).indexOf(c.edificio) < 0) return { ok: false, error: 'Ese caso no es de tus almacenes.' };
  var no = _mandoPuertaNo_(s, c, v);
  if (no) return { ok: false, error: no };
  var ahora = _accesoAhora_(), fecha = Utilities.formatDate(new Date(ahora), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  var r = _conCandado_(function () {
    var h = _mandoBuzonHoja_(), id = String(ahora) + '-' + h.getLastRow();      // dentro del candado: dos acciones nunca tienen el mismo
    h.appendRow([_mandoT_(id), _mandoT_(fecha), _mandoT_(s.id), _mandoT_(v.caso), _mandoT_(v.accion), _mandoT_(JSON.stringify(v.datos))]);
    _auditar_(s, 'mando_accion', { campo: v.accion, casoId: v.caso, despues: id });
    _mandoBuzonPendiente_();
    return { success: true, id: id };
  });
  if (!r || r.ocupado) return { ok: false, error: (r && r.msg) || CANDADO_OCUPADO };
  return { ok: true, id: r.id, texto: 'Recibido. El cierre lo revisa en su próxima vuelta: la respuesta llega en menos de 40 minutos.' };
}

/** Las acciones de los últimos MANDO_BUZON_DIAS días, como las lee el cierre: [{id, ts, usuario, caso, accion, datos}]. */
function _mandoBuzonFilas_(ahora) {
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_BUZON), out = [];
  if (!h || h.getLastRow() < 2) return out;
  var ancho = Math.max(h.getLastColumn(), 1), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
  var n = Math.min(h.getLastRow() - 1, MANDO_BUZON_LEER), v = h.getRange(h.getLastRow() - n + 1, 1, n, ancho).getValues();
  var col = {}, desde = Utilities.formatDate(new Date(ahora - MANDO_BUZON_DIAS * 86400000), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  MANDO_BUZON_COLS.forEach(function (c) { col[c] = enc.indexOf(c); });
  var de = function (r, c) { return col[c] < 0 ? '' : r[col[c]]; };
  v.forEach(function (r) {
    var f = de(r, 'Fecha'), ts = f instanceof Date ? Utilities.formatDate(f, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss') : _mandoTxt_(f).substring(0, 19);
    var fila = { id: _mandoTxt_(de(r, 'AccionID')), ts: ts, usuario: _mandoId_(de(r, 'UsuarioID')), caso: _mandoTxt_(de(r, 'CasoID')), accion: _mandoTxt_(de(r, 'Accion')), datos: {} };
    if (!fila.id || !fila.usuario || !fila.caso || !fila.accion || ts < desde) return;
    try { var d = JSON.parse(_mandoTxt_(de(r, 'Datos')) || '{}'); if (d && typeof d === 'object' && !Array.isArray(d)) fila.datos = d; } catch (e) { fila.datos = {}; }
    out.push(fila);
  });
  return out;
}

/**
 * Escribe un archivo en la carpeta del Centro de mando, sobre el que haya con ese nombre (no crea otro igual).
 * 08/12/2026: el 07/12 dos vueltas del clon crearon mando_buzon.json a la vez y en Drive quedaron dos con el mismo nombre.
 * El WMS escribía en uno y el cierre leía el otro (Drive para escritorio baja el segundo como «mando_buzon (1).json»), y no
 * vio ninguna acción nueva en un día. Desde entonces: escribe sobre TODOS los que se llamen así (un duplicado que ya existe
 * queda igual al bueno) y crea uno solo si no hay ninguno, dentro del candado y recordando cuál creó. La búsqueda por nombre
 * de Drive puede tardar en ver un archivo que otra vuelta acaba de crear; la búsqueda por su número, no.
 */
function _mandoDejarArchivo_(nombre, cuerpo) {
  if (_mandoEscribirTodos_(nombre, cuerpo)) return;
  var r = _conCandado_(function () {
    if (!_mandoEscribirTodos_(nombre, cuerpo)) {
      var carpeta = _mandoCarpeta_(), f = carpeta.createFile(nombre, cuerpo, 'application/json');
      PropertiesService.getScriptProperties().setProperty(MANDO_PROP_ARCHIVO + carpeta.getId() + '|' + nombre, f.getId());
    }
    return { success: true };
  });
  if (r && r.ocupado) throw new Error('No se pudo dejar ' + nombre + ' ahora (candado ocupado): sale en la vuelta siguiente.');
}

/** Escribe sobre cada archivo vivo con ese nombre en la carpeta: el que recuerda haber creado y los que halla por nombre. Cuántos. */
function _mandoEscribirTodos_(nombre, cuerpo) {
  var carpeta = _mandoCarpeta_(), vistos = {}, n = 0;
  var escribir = function (f) {
    var id = f.getId(), tirado = false;
    if (vistos[id]) return;
    vistos[id] = true;
    try { tirado = f.isTrashed(); } catch (e1) { tirado = false; }
    if (!tirado) { f.setContent(cuerpo); n++; }
  };
  var recordado = PropertiesService.getScriptProperties().getProperty(MANDO_PROP_ARCHIVO + carpeta.getId() + '|' + nombre);
  var suyo = null;
  if (recordado) { try { suyo = DriveApp.getFileById(recordado); } catch (e2) { suyo = null; /* ya no existe o no se abre: se busca por nombre */ } }
  if (suyo) escribir(suyo);         // si Drive no deja escribirlo, el error sale (no se crea otro en su lugar)
  var it = carpeta.getFilesByName(nombre);
  while (it.hasNext()) escribir(it.next());
  return n;
}

/**
 * Deja mando_buzon.json en la carpeta del Centro de mando si hay acciones nuevas desde la última vez (o si `forzar`).
 * Devuelve {ok, nuevo, filas, texto}; nunca lanza: lo que falle queda anotado y sale en la vuelta siguiente.
 */
function _mandoBuzonSacar_(forzar) {
  var e = _mandoSalidaEstado_(MANDO_PROP_BUZON), visto = e.pendiente;
  if (!forzar && !(visto > e.enviado)) return { ok: true, nuevo: false, filas: 0, texto: '' };
  try {
    var ahora = _accesoAhora_(), filas = _mandoBuzonFilas_(ahora);
    _mandoDejarArchivo_(MANDO_BUZON_ARCHIVO, JSON.stringify({ formato: MANDO_BUZON_FORMATO, origen: _mandoOrigen_(),
      generado: Utilities.formatDate(new Date(ahora), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss'), generado_ms: ahora, filas: filas }));
    // El estado se mueve dentro del candado: una acción que llegó mientras tanto no se pierde (queda pendiente).
    var r = _conCandado_(function () {
      var x = _mandoSalidaEstado_(MANDO_PROP_BUZON); x.enviado = visto; x.enviado_ms = ahora; x.falla = ''; _mandoSalidaGuardar_(MANDO_PROP_BUZON, x); return { success: true };
    });
    return { ok: true, nuevo: true, filas: filas.length, texto: r && r.ocupado ? 'salió; se vuelve a mandar en la vuelta siguiente' : '' };
  } catch (err) {
    var m = String(err && err.message || err).substring(0, 140);
    try { var y = _mandoSalidaEstado_(MANDO_PROP_BUZON); y.falla = m; _mandoSalidaGuardar_(MANDO_PROP_BUZON, y); } catch (e2) {}
    return { ok: false, nuevo: false, filas: 0, texto: m };
  }
}

/**
 * Lo que contestó el cierre (el bloque «m2» de centro_mando.json: {origen, acciones: [{id, estado, motivo, decidida}]}) va
 * a la fila de cada acción en el buzón: Estado, Motivo y Decidida. Solo si es de este origen: lo que el cierre decidió para
 * «prueba» no se escribe en «original», ni al revés. Una fila que el archivo no trae no se toca; un estado que no se conoce
 * no se escribe. Solo se escriben esas tres columnas (las demás se quedan como las dejó mandoAccion), y solo si algo
 * cambió. La llama la carga, dentro de su candado. Devuelve cuántas filas cambiaron.
 */
function _mandoBuzonRespuestas_(m) {
  if (!m || typeof m !== 'object' || !Array.isArray(m.acciones) || String(m.origen || '') !== _mandoOrigen_()) return 0;
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_BUZON);
  if (!h || h.getLastRow() < 2) return 0;
  var ancho = Math.max(h.getLastColumn(), 1), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
  var cId = enc.indexOf('AccionID'), cEst = enc.indexOf('Estado');
  if (cId < 0 || cEst < 0 || enc[cEst + 1] !== 'Motivo' || enc[cEst + 2] !== 'Decidida') return 0;     // una hoja que no es la de este código
  var dice = {};
  m.acciones.forEach(function (a) {
    var e = a && typeof a === 'object' ? String(a.estado || '') : '';
    if (a && _mandoTxt_(a.id) && Object.prototype.hasOwnProperty.call(MANDO_BUZON_ESTADOS, e)) {
      dice[_mandoTxt_(a.id)] = [e, _mandoTxt_(a.motivo).substring(0, 400), _mandoTxt_(a.decidida).substring(0, 16)];
    }
  });
  var n = Math.min(h.getLastRow() - 1, MANDO_BUZON_LEER), desde = h.getLastRow() - n + 1;
  var v = h.getRange(desde, 1, n, ancho).getValues(), nuevo = [], cambian = 0;
  for (var i = 0; i < v.length; i++) {
    var tiene = [_mandoTxt_(v[i][cEst]), _mandoTxt_(v[i][cEst + 1]), _mandoTxt_(v[i][cEst + 2])], r = dice[_mandoTxt_(v[i][cId])];
    if (r && (r[0] !== tiene[0] || r[1] !== tiene[1] || r[2] !== tiene[2])) { tiene = r; cambian++; }
    nuevo.push(tiene.map(_mandoT_));      // como texto: «2026-12-02 10:00» no se vuelve fecha
  }
  if (cambian) h.getRange(desde, cEst + 1, n, 3).setValues(nuevo);
  return cambian;
}

// ══ M2 «Actuar», pieza 4.6 · lo que el WMS hace con lo aceptado (09/12/2026) ═════════════════════════════════════════
//
// Plan: planificacion/centro-de-mando/m2-bloque4-plan.md, «4.6». Quien opera, 09/12/2026: «a, a, a, a».
//   1. La tarea de recuento nace cuando el cierre acepta «Pedir recuento»: aquí, al cargar la revisión que trae la
//      respuesta, con lo que manda el cierre (m2.acciones[].tarea: a quién, el almacén, el producto, el conteo del caso y
//      la referencia con que el cierre la reconoce después en la copia del WMS). Va asignada a esa persona, cuelga del
//      conteo del caso y no cuenta para el tope de 3 reenvíos del conteo. Se crea como cualquier recuento
//      (crearTareaConteo_), con su correo de aviso.
//   2. El número del SIC de un conteo «Cerrado con ajuste» entra solo desde el caso, con sus firmas: cuando el cierre
//      acepta «Ajustado en el SIC», se copia a los conteos del caso que estén en este WMS, si no tienen ya uno
//      (m2.acciones[].referencia). La pantalla del conteo ya no lo acepta (guardarReferenciaSIC_).
// Cada uno se hace una sola vez: la columna Hecho del buzón lo dice. Fuera del candado de la carga: crear la tarea consulta
// el SIC, como al reenviar un conteo a recuento. Lo que falla se vuelve a intentar con el archivo siguiente.

var MANDO_HECHO_CREANDO = 'creando|';        // + la hora (ms): se está haciendo; pasados 30 minutos, se vuelve a intentar
var MANDO_HECHO_REINTENTO_MS = 30 * 60000;
var MANDO_TRABAJOS_TOPE = 5;                 // cuántas cosas hace una carga (crear una tarea puede consultar el SIC)

/** La columna «Hecho» del buzón (1, 2…). Un buzón de antes de la 4.6 no la tiene: se le pone después de «Decidida». */
function _mandoBuzonColHecho_(h) {
  var ancho = Math.max(h.getLastColumn(), 1), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
  if (enc.indexOf('Hecho') >= 0) return enc.indexOf('Hecho') + 1;
  var d = enc.indexOf('Decidida');
  if (d < 0) return 0;
  h.getRange(1, d + 2).setValue('Hecho');
  return d + 2;
}

/** ¿Esa celda «Hecho» deja hacerlo? Vacía, o «creando» de hace más de 30 minutos (quedó a medias). */
function _mandoHechoPendiente_(hecho, ahoraMs) {
  var x = _mandoTxt_(hecho);
  if (!x) return true;
  if (x.indexOf(MANDO_HECHO_CREANDO) !== 0) return false;
  var desde = Number(x.substring(MANDO_HECHO_CREANDO.length));
  return !(desde > 0) || ahoraMs - desde > MANDO_HECHO_REINTENTO_MS;
}

/**
 * Lo de `lista` que todavía falta hacer, leyendo el buzón UNA vez: [{a, fila}], en el orden de la lista. Cada acción tiene
 * que estar en este buzón (las del clon no están en el original, ni al revés) y ser la que debe ser: «recontar» para una
 * tarea, «ajustado_sic» para un número del SIC.
 */
function _mandoTrabajosPendientes_(h, col, lista, ahoraMs) {
  var ancho = Math.max(h.getLastColumn(), col), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
  var cId = enc.indexOf('AccionID'), cAcc = enc.indexOf('Accion');
  if (cId < 0 || cAcc < 0 || h.getLastRow() < 2) return [];
  var n = Math.min(h.getLastRow() - 1, MANDO_BUZON_LEER), desde = h.getLastRow() - n + 1, v = h.getRange(desde, 1, n, ancho).getValues(), fila = {};
  for (var i = 0; i < v.length; i++) fila[_mandoTxt_(v[i][cId])] = { fila: desde + i, accion: _mandoTxt_(v[i][cAcc]), hecho: v[i][col - 1] };
  return lista.filter(function (a) {
    var f = fila[_mandoTxt_(a.id)];
    return f && f.accion === (a.tarea ? 'recontar' : 'ajustado_sic') && _mandoHechoPendiente_(f.hecho, ahoraMs);
  }).map(function (a) { return { a: a, fila: fila[_mandoTxt_(a.id)].fila }; });
}

/**
 * Dentro del candado: vuelve a leer ESA fila (una lectura corta) y, si sigue siendo esa acción y sigue sin hacerse, la
 * marca «creando». Devuelve {fila, col, usuario, caso}; si no, {success: false}.
 */
function _mandoTrabajoTomar_(h, col, p, ahoraMs) {
  var ancho = Math.max(h.getLastColumn(), col), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
  var cId = enc.indexOf('AccionID'), cUsr = enc.indexOf('UsuarioID'), cCaso = enc.indexOf('CasoID');
  if (cId < 0 || cUsr < 0 || p.fila > h.getLastRow()) return { success: false };
  var r = h.getRange(p.fila, 1, 1, ancho).getValues()[0];
  if (_mandoTxt_(r[cId]) !== _mandoTxt_(p.a.id) || !_mandoHechoPendiente_(r[col - 1], ahoraMs)) return { success: false };
  h.getRange(p.fila, col).setValue(_mandoT_(MANDO_HECHO_CREANDO + ahoraMs));
  return { success: true, fila: p.fila, col: col, usuario: _mandoId_(r[cUsr]), caso: cCaso < 0 ? '' : _mandoTxt_(r[cCaso]) };
}

/** Dentro del candado: lo que quedó hecho (vacío: se vuelve a intentar) y su fila de auditoría. */
function _mandoTrabajoAnotar_(h, toma, res) {
  h.getRange(toma.fila, toma.col).setValue(_mandoT_(String(res.hecho || '').substring(0, 200)));
  if (res.auditar) _auditar_(toma.usuario, res.auditar.accion, res.auditar.datos);
  return { success: true };
}

/** La tarea de recuento que pidió el dueño: la crea como cualquier recuento, asignada a la persona que eligió. */
function _mandoCrearRecuento_(t, toma) {
  var persona = _mandoId_(t.persona), almacen = _mandoTxt_(t.almacen).substring(0, 10), ref = _mandoTxt_(t.referencia).substring(0, 120);
  var padre = _mandoTxt_(t.padre).substring(0, 40);
  var items = (Array.isArray(t.articulos) ? t.articulos : []).slice(0, 20).map(function (x) {
    return { articuloId: _mandoTxt_(x && x.articulo).substring(0, 30), descripcion: _mandoTxt_(x && x.nombre).substring(0, 120), cantidadEsperada: 0, ordenes: [] };
  }).filter(function (x) { return x.articuloId; });
  if (!persona || !/^\d+$/.test(almacen) || !ref || !items.length) return { hecho: 'No se creó: la tarea llegó incompleta del cierre.', falla: 'tarea incompleta' };
  var r = crearTareaConteo_('Recuento', ref, items, almacen, persona, padre);
  if (!r || !r.success || !r.conteoId) return { hecho: '', falla: 'crearTareaConteo_ no la creó' };
  return { hecho: String(r.conteoId), auditar: { accion: 'recuento_m2', datos: { conteoId: r.conteoId, campo: 'UsuarioAsignado', antes: '', despues: persona,
    motivo: 'Pedido en el Centro de mando (' + ref + ')', casoId: toma.caso } } };
}

/** «Ajustado en el SIC»: el número va a los conteos del caso que estén en este WMS, cerrados con ajuste y sin número. */
function _mandoCopiarReferencia_(rf, toma) {
  var doc = _mandoTxt_(rf.documento);
  if (!/^\d{1,15}$/.test(doc)) return { hecho: 'No se copió: el documento no es un número.', falla: 'documento' };
  var ids = (Array.isArray(rf.conteos) ? rf.conteos : []).map(function (x) { return _mandoTxt_(x).substring(0, 40); }).filter(Boolean).slice(0, 10);
  var r = _conCandado_(function () {
    var shH = getWmsSheet_().getSheetByName(SHEET_HEADER), puestas = [], ya = [];
    ids.forEach(function (id) {
      var enc = shH ? _conteoEncabezado_(shH, id) : null;
      if (!enc || enc.estado !== 'Cerrado con Ajuste') return;
      if (_mandoTxt_(enc.valores[10])) { ya.push(enc.valores[0]); return; }
      shH.getRange(enc.fila, 11).setValue(_auditoriaValor_(doc));
      _auditar_(toma.usuario, 'referencia_sic', { conteoId: enc.valores[0], campo: 'ReferenciaERP_Cierre', antes: '', despues: doc,
        motivo: 'Desde el Centro de mando, con sus firmas', casoId: toma.caso });
      puestas.push(enc.valores[0]);
    });
    return { success: true, puestas: puestas, ya: ya };
  });
  if (!r || !r.success) return { hecho: '', falla: (r && r.msg) || 'candado ocupado' };
  return { hecho: r.puestas.length ? 'Número ' + doc + ' copiado a ' + r.puestas.join(', ') + '.'
    : (r.ya.length ? 'Ya tenían número del SIC: ' + r.ya.join(', ') + '.' : 'Ningún conteo del caso está en este WMS cerrado con ajuste.') };
}

/**
 * Lo aceptado que le toca al WMS, de lo que contestó el cierre (m2 de centro_mando.json): {recuentos, referencias, fallas}.
 * Solo lo de esta capa (el origen); como mucho MANDO_TRABAJOS_TOPE por carga.
 */
function _mandoTrabajosM2_(m, ahoraMs) {
  var out = { recuentos: 0, referencias: 0, reintentar: 0, no_se_pudo: 0 };
  if (!m || typeof m !== 'object' || !Array.isArray(m.acciones) || String(m.origen || '') !== _mandoOrigen_()) return out;
  var obj = function (x) { return !!x && typeof x === 'object' && !Array.isArray(x); };
  var lista = m.acciones.filter(function (a) { return obj(a) && a.estado === 'aceptada' && _mandoTxt_(a.id) && (obj(a.tarea) || obj(a.referencia)); });
  var h = lista.length ? getWmsSheet_().getSheetByName(MANDO_HOJA_BUZON) : null;
  if (!h || h.getLastRow() < 2) return out;
  var col = _conCandado_(function () { return _mandoBuzonColHecho_(h); });
  if (!(col > 0)) return out;                   // sin «Decidida» no es el buzón que se espera; o el candado, ocupado
  var pendientes = _mandoTrabajosPendientes_(h, col, lista, ahoraMs).slice(0, MANDO_TRABAJOS_TOPE);
  for (var i = 0; i < pendientes.length; i++) {
    var p = pendientes[i], a = p.a;
    var toma = _conCandado_(function () { return _mandoTrabajoTomar_(h, col, p, ahoraMs); });
    if (!toma || !toma.fila) continue;          // otra carga lo tomó mientras tanto, o el candado estaba ocupado
    var res;
    try { res = obj(a.tarea) ? _mandoCrearRecuento_(a.tarea, toma) : _mandoCopiarReferencia_(a.referencia, toma); }
    catch (err) { res = { hecho: '', falla: String(err && err.message || err).substring(0, 120) }; }
    _conCandado_(function () { return _mandoTrabajoAnotar_(h, toma, res); });
    // Sin «hecho»: se vuelve a intentar con el archivo siguiente. Con «hecho» y falla: no se puede (la columna dice por qué).
    if (res.falla) { if (res.hecho) out.no_se_pudo++; else out.reintentar++; Logger.log('[Centro de mando] ' + (obj(a.tarea) ? 'recuento' : 'número del SIC') + ': ' + res.falla); }
    else if (obj(a.tarea)) out.recuentos++;
    else out.referencias++;
  }
  return out;
}

// ══ M2 «Actuar», pieza 4.5 · Repartir completo: la fecha de la tanda y la decisión de política (08/12/2026) ══════════════
//
// Plan: planificacion/centro-de-mando/m2-bloque4-plan.md, «4.5». Quien opera, 08/12/2026: «a, a, b».
//   1. Una sola fecha por capa. La que se pone aquí manda en todo lo de esa capa: la escalera y las portadas (el rezago
//      aparte y el avance de la tanda). Vive en la propiedad MANDO_FECHA_ARRANQUE de este libro y viaja al cierre con la
//      tabla de «Quién responde» (mando_wms.json, «capa»). La de M1 (mando.fecha_arranque) deja de usarse. En el original
//      sigue vacía hasta ese día.
//   2. La decisión de política, sobre el grupo entero, con su texto: «b» los manda a su dueño con 7 días hábiles desde la
//      decisión, como un caso nuevo; «c» los acepta y su monto queda congelado para el resumen de la Directiva. La
//      registra el usuario 1; en el clon, también PRB1 a PRB3 (como en la puerta de 4.3). Entra por el buzón (acción
//      «politica», caso «politica|<grupo>») y la decide el cierre (cierre_semanal/m2_buzon.py, antes), que vuelve a
//      comprobar quién es, que el grupo siga esperando en esa capa y que no tenga ya una decisión.
// Lo que contestó el cierre (m2.fecha y m2.politica de centro_mando.json) lo guarda la carga con los extras (m2_repartir).
// Tres puertas: mandoPoliticas (leer), mandoArranqueGuardar (la fecha; solo el Admin) y mandoPolitica (la decisión).

var MANDO_PROP_ARRANQUE = 'MANDO_FECHA_ARRANQUE';
var MANDO_ARRANQUE_MIN = '2026-09-30';            // no antes de la línea base
var MANDO_ARRANQUE_DIAS = 30;                     // ni más de 30 días hacia adelante
var MANDO_EXTRA_REPARTIR = 'm2_repartir';
// El contrato con el cierre (cierre_semanal/m2.py): ACCION_POLITICA, PREFIJO_GRUPO, QUIEN_DECIDE_POLITICA, OPCIONES_POLITICA,
// TEXTO_POLITICA_MIN y lo que lee decidir_politica. Lo comprueba pruebas_wms/mando.test.js.
var MANDO_ACCION_POLITICA = 'politica';
var MANDO_PREFIJO_POLITICA = 'politica|';
var MANDO_POLITICA_QUIEN = '1';
var MANDO_POLITICA_OPCIONES = ['b', 'c'];
var MANDO_POLITICA_DATOS = ['opcion', 'texto'];
var MANDO_POLITICA_MIN = 10;
var MANDO_POLITICA_MAX = 300;                     // como cualquier texto del buzón (MANDO_DATO_LARGO)
var MANDO_POLITICA_FILAS = 20;                    // cuántas decisiones mandadas (las de 14 días) enseña Repartir

/** ¿Es una fecha de verdad, «AAAA-MM-DD»? */
function _mandoFechaValida_(v) {
  var p = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(v == null ? '' : v).trim());
  if (!p) return false;
  var f = new Date(Date.UTC(Number(p[1]), Number(p[2]) - 1, Number(p[3])));
  return f.getUTCFullYear() === Number(p[1]) && f.getUTCMonth() === Number(p[2]) - 1 && f.getUTCDate() === Number(p[3]);
}
/** «AAAA-MM-DD» más n días de calendario. */
function _mandoMasDias_(dia, n) {
  var p = String(dia).split('-');
  return new Date(Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]) + n)).toISOString().substring(0, 10);
}

/** La fecha de la tanda de esta capa: «AAAA-MM-DD», o '' (sin tanda). Lo que no sea una fecha cuenta como vacío. */
function _mandoArranque_() {
  var v = '';
  try { v = String(PropertiesService.getScriptProperties().getProperty(MANDO_PROP_ARRANQUE) || '').trim(); } catch (e) { v = ''; }
  return _mandoFechaValida_(v) ? v : '';
}

/** Revisa la fecha que llega de la página: '' (sin tanda) o una fecha de verdad entre el 30/09/2026 y 30 días después de `hoy`. {valor} o {error}. Pura. */
function _mandoArranqueValidar_(v, hoy) {
  var s = String(v == null ? '' : v).trim();
  if (s === '') return { valor: '' };
  if (!_mandoFechaValida_(s)) return { error: 'La fecha va como 2026-12-10.' };
  if (s < MANDO_ARRANQUE_MIN) return { error: 'La fecha no puede ser antes del 30/09/2026.' };
  if (s > _mandoMasDias_(hoy, MANDO_ARRANQUE_DIAS)) return { error: 'La fecha no puede ser más de ' + MANDO_ARRANQUE_DIAS + ' días hacia adelante.' };
  return { valor: s };
}

/**
 * Lo que la carga guarda de la pieza 4.5, del bloque «m2» de centro_mando.json: {fecha, politica}, limpio y corto. Solo si
 * es de este origen, como las respuestas del buzón. null si no trae nada (un cierre de antes): entonces no se guarda.
 */
function _mandoRepartirDe_(m) {
  if (!m || typeof m !== 'object' || String(m.origen || '') !== _mandoOrigen_()) return null;
  var f = m.fecha && typeof m.fecha === 'object' ? m.fecha : null, p = m.politica && typeof m.politica === 'object' ? m.politica : null;
  if (!f && !p) return null;
  var txt = function (x, n) { return _mandoTxt_(x).substring(0, n); };
  var num = function (x) { var v = Number(x); return isFinite(v) ? v : 0; };
  var rd = function (x) { return Math.round(num(x) * 100) / 100; };
  var lista = function (l, n) { return (Array.isArray(l) ? l : []).filter(function (x) { return x && typeof x === 'object'; }).slice(0, n); };
  var out = { fecha: null, politica: null };
  if (f) {
    out.fecha = { fecha: _mandoFechaValida_(f.fecha) ? String(f.fecha) : '', fuente: txt(f.fuente, 20), cambio: f.cambio === true,
      tanda_casos: Math.max(0, Math.round(num(f.tanda_casos))), tanda_vence: txt(f.tanda_vence, 16) };
  }
  if (p) {
    var n = p.nuevas && typeof p.nuevas === 'object' ? p.nuevas : {};
    out.politica = { estado: txt(p.estado, 20),
      esperan: lista(p.esperan, 40).map(function (x) {
        return { grupo: txt(x.grupo, 40), nombre: txt(x.nombre, 120), casos: Math.max(0, Math.round(num(x.casos))), monto: rd(x.monto), desde: txt(x.desde, 10),
          edificios: (Array.isArray(x.edificios) ? x.edificios : []).slice(0, 10).map(function (e) { return txt(e, 10); }) };
      }),
      decididas: lista(p.decididas, 10).map(function (x) {
        return { grupo: txt(x.grupo, 40), nombre: txt(x.nombre, 120), opcion: MANDO_POLITICA_OPCIONES.indexOf(txt(x.opcion, 1)) >= 0 ? txt(x.opcion, 1) : '',
          usuario: _mandoId_(x.usuario).substring(0, 20), cuando: txt(x.cuando, 16), texto: txt(x.texto, MANDO_POLITICA_MAX),
          casos: Math.max(0, Math.round(num(x.casos))), monto: rd(x.monto) };
      }),
      nuevas: { aceptadas: Math.round(num(n.aceptadas)), rechazadas: Math.round(num(n.rechazadas)), casos: Math.round(num(n.casos)) } };
  }
  return out;
}

/** ¿Esta persona registra decisiones de política? El usuario 1; en el clon, también PRB1 a PRB3 (_mandoPruebaDelClon_). */
function _mandoDecidePolitica_(s) {
  return !!s && (_mandoId_(s.id) === MANDO_POLITICA_QUIEN || _mandoPruebaDelClon_(s));
}

/**
 * Las decisiones de política que se mandaron desde aquí en MANDO_BUZON_DIAS días, la más nueva primero:
 * [{id, fecha, usuario, grupo, opcion, texto, estado, motivo, decidida}]. Estado '' es que el cierre todavía no la vio.
 */
function _mandoPoliticaFilas_(ahora) {
  var h = getWmsSheet_().getSheetByName(MANDO_HOJA_BUZON), out = [];
  if (!h || h.getLastRow() < 2) return out;
  var ancho = Math.max(h.getLastColumn(), 1), enc = h.getRange(1, 1, 1, ancho).getValues()[0].map(function (x) { return String(x).trim(); });
  var col = {};
  MANDO_BUZON_COLS.forEach(function (k) { col[k] = enc.indexOf(k); });
  if (col.AccionID < 0 || col.Accion < 0 || col.CasoID < 0) return out;
  var n = Math.min(h.getLastRow() - 1, MANDO_BUZON_LEER), v = h.getRange(h.getLastRow() - n + 1, 1, n, ancho).getValues();
  var desde = Utilities.formatDate(new Date((ahora || _accesoAhora_()) - MANDO_BUZON_DIAS * 86400000), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  var de = function (r, k) { return col[k] < 0 ? '' : r[col[k]]; };
  for (var i = v.length - 1; i >= 0 && out.length < MANDO_POLITICA_FILAS; i--) {
    var r = v[i], caso = _mandoTxt_(de(r, 'CasoID')), f = de(r, 'Fecha');
    if (_mandoTxt_(de(r, 'Accion')) !== MANDO_ACCION_POLITICA || caso.indexOf(MANDO_PREFIJO_POLITICA) !== 0) continue;
    var ts = f instanceof Date ? Utilities.formatDate(f, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss') : _mandoTxt_(f).substring(0, 19);
    if (ts < desde) continue;
    var d = {};
    try { d = JSON.parse(_mandoTxt_(de(r, 'Datos')) || '{}') || {}; } catch (e) { d = {}; }
    var est = _mandoTxt_(de(r, 'Estado'));
    out.push({ id: _mandoTxt_(de(r, 'AccionID')), fecha: ts.substring(0, 16), usuario: _mandoId_(de(r, 'UsuarioID')), grupo: caso.substring(MANDO_PREFIJO_POLITICA.length),
      opcion: MANDO_POLITICA_OPCIONES.indexOf(String(d.opcion)) >= 0 ? String(d.opcion) : '', texto: _mandoTxt_(d.texto).substring(0, MANDO_POLITICA_MAX),
      estado: Object.prototype.hasOwnProperty.call(MANDO_BUZON_ESTADOS, est) ? est : '', motivo: _mandoTxt_(de(r, 'Motivo')).substring(0, 400),
      decidida: _mandoTxt_(de(r, 'Decidida')).substring(0, 16) });
  }
  return out;
}

/**
 * Lo que enseña «Tanda y política» en Repartir: la fecha guardada y la que usó la última revisión, los grupos que esperan
 * una decisión, las decisiones que el cierre ya aplicó y las mandadas desde aquí. Con montos solo para el Admin (o un nivel
 * 4 a 6); a los demás (PRB1 a PRB3 en el clon), sin ellos.
 */
function _mandoPoliticasTodo_(s) {
  var estado = _mandoEstado_(), rep = _mandoLeerExtra_()[MANDO_EXTRA_REPARTIR] || {}, w = _mandoWmsEstado_(), hoy = _mandoHoy_();
  var admin = _mandoEsAdmin_(s), pol = rep.politica || null, fecha = rep.fecha || null;
  var out = {
    ok: true, origen: _mandoOrigen_(), revision: _mandoHayDatos_(estado) ? String(estado.hora || '') : '',
    arranque: { valor: _mandoArranque_(), puede: admin, min: MANDO_ARRANQUE_MIN, max: _mandoMasDias_(hoy, MANDO_ARRANQUE_DIAS),
      pendiente: w.pendiente > w.enviado, falla: w.falla, usada: fecha },
    politica: pol ? { estado: pol.estado, esperan: pol.esperan || [], decididas: pol.decididas || [] } : null,
    mandadas: _mandoPoliticaFilas_(),
    puede: _mandoDecidePolitica_(s), quien: MANDO_POLITICA_QUIEN, opciones: MANDO_POLITICA_OPCIONES.slice(), texto: [MANDO_POLITICA_MIN, MANDO_POLITICA_MAX]
  };
  if (!(admin || Number(s.nivel) >= 4)) _mandoSinDinero_(out);
  return JSON.parse(JSON.stringify(out));
}

/**
 * PUERTA. Lo de «Tanda y política» (Repartir). Para el Admin y para quien registra las decisiones de política
 * (_mandoDecidePolitica_). Sin sesión, «Tu sesión venció»; a los demás, «No tienes permiso».
 */
function mandoPoliticas(token) {
  var s = _sesion_(token);
  if (!_mandoEsAdmin_(s) && !_mandoDecidePolitica_(s)) throw new Error(SESION_SIN_PERMISO);
  return _mandoPoliticasTodo_(s);
}

/**
 * PUERTA. Guarda la fecha de la tanda de esta capa (solo el Admin). `fecha`: «AAAA-MM-DD» o '' (sin tanda). `antes`: la
 * que la pantalla enseñaba; si ya no es esa, no se guarda. Deja su fila en WMS_Auditoria y la tabla de «Quién responde»
 * queda pendiente de salir: el reloj de 5 minutos la lleva al cierre con la fecha. Devuelve lo de mandoPoliticas más
 * {guardado}, o {ok: false, error}.
 */
function mandoArranqueGuardar(token, fecha, antes) {
  var s = _sesion_(token);
  if (!_mandoEsAdmin_(s)) throw new Error(SESION_SIN_PERMISO);
  var falla = function (texto) { var t = _mandoPoliticasTodo_(s); t.ok = false; t.error = texto; return t; };
  var v = _mandoArranqueValidar_(fecha, _mandoHoy_());
  if (v.error) return falla(v.error);
  var r = _conCandado_(function () {
    var habia = _mandoArranque_();
    if (antes !== undefined && antes !== null && String(antes).trim() !== habia) return { success: false, error: 'Otra persona cambió la fecha mientras la tenías abierta. Aquí está como quedó.' };
    if (habia === v.valor) return { success: true, igual: true };
    var p = PropertiesService.getScriptProperties();
    if (v.valor) p.setProperty(MANDO_PROP_ARRANQUE, v.valor); else p.deleteProperty(MANDO_PROP_ARRANQUE);
    _auditar_(s, 'mando_arranque', { campo: 'Fecha de la tanda', antes: habia || 'sin fecha', despues: v.valor || 'sin fecha' });
    _mandoWmsPendiente_();
    return { success: true };
  });
  if (!r || r.ocupado) return falla((r && r.msg) || CANDADO_OCUPADO);
  if (!r.success) return falla(r.error);
  var todo = _mandoPoliticasTodo_(s);
  todo.guardado = !r.igual;
  return todo;
}

/**
 * Revisa la decisión que llega de la página: {grupo, opcion, texto}. `esperan`: los grupos que la última revisión publicó
 * esperando una decisión. Devuelve {grupo, opcion, texto, casos, nombre} o {error}. Pura.
 */
function _mandoPoliticaValidar_(d, esperan) {
  if (!d || typeof d !== 'object' || Array.isArray(d)) return { error: 'No llegó la decisión.' };
  var grupo = typeof d.grupo === 'string' || typeof d.grupo === 'number' ? String(d.grupo).trim() : '';
  if (!grupo || grupo.length > 40) return { error: 'Falta el grupo.' };
  var opcion = String(d.opcion == null ? '' : d.opcion).trim().toLowerCase();
  if (MANDO_POLITICA_OPCIONES.indexOf(opcion) < 0) return { error: 'Elige b o c.' };
  var texto = typeof d.texto === 'string' ? d.texto.replace(/[\u0000-\u001f\u007f]+/g, ' ').trim() : '';
  if (texto.length < MANDO_POLITICA_MIN) return { error: 'El texto lleva ' + MANDO_POLITICA_MIN + ' letras o más: di por qué.' };
  if (texto.length > MANDO_POLITICA_MAX) return { error: 'Demasiado largo: hasta ' + MANDO_POLITICA_MAX + ' letras.' };
  var g = (Array.isArray(esperan) ? esperan : []).filter(function (x) { return x && String(x.grupo) === grupo; })[0];
  if (!g || !(Number(g.casos) > 0)) return { error: 'Ese grupo ya no tiene casos que esperen una decisión.' };
  return { grupo: grupo, opcion: opcion, texto: texto, casos: Number(g.casos), nombre: String(g.nombre || '') };
}

/**
 * PUERTA. La decisión de política sobre un grupo entero: d = {grupo, opcion: 'b'|'c', texto}. La registra el usuario 1 (en
 * el clon, también PRB1 a PRB3); el grupo tiene que estar esperando en la última revisión cargada y sin otra decisión
 * mandada que el cierre todavía no haya visto. Deja su fila en WMS_Mando_Buzon y otra en WMS_Auditoria. Devuelve lo de
 * mandoPoliticas más {id, texto}, o {ok: false, error}.
 */
function mandoPolitica(token, d) {
  var s = _sesion_(token);
  if (!_mandoEsAdmin_(s) && !_mandoDecidePolitica_(s)) throw new Error(SESION_SIN_PERMISO);
  var falla = function (texto) { var t = _mandoPoliticasTodo_(s); t.ok = false; t.error = texto; return t; };
  if (!_mandoDecidePolitica_(s)) return falla('La decisión de política la registra el usuario ' + MANDO_POLITICA_QUIEN + '.');
  var pol = (_mandoLeerExtra_()[MANDO_EXTRA_REPARTIR] || {}).politica || {};
  var v = _mandoPoliticaValidar_(d, pol.esperan);
  if (v.error) return falla(v.error);
  var ahora = _accesoAhora_(), fecha = Utilities.formatDate(new Date(ahora), SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  var r = _conCandado_(function () {
    var espera = _mandoPoliticaFilas_(ahora).filter(function (x) { return x.grupo === v.grupo && (x.estado === '' || x.estado === 'pendiente'); });
    if (espera.length) return { success: false, error: 'Ese grupo ya tiene una decisión mandada: el cierre la revisa en su próxima vuelta.' };
    var h = _mandoBuzonHoja_(), id = String(ahora) + '-' + h.getLastRow();
    h.appendRow([_mandoT_(id), _mandoT_(fecha), _mandoT_(s.id), _mandoT_(MANDO_PREFIJO_POLITICA + v.grupo), _mandoT_(MANDO_ACCION_POLITICA),
      _mandoT_(JSON.stringify({ opcion: v.opcion, texto: v.texto }))]);
    _auditar_(s, 'mando_politica', { campo: 'Decisión de política · ' + (v.nombre || 'grupo ' + v.grupo), casoId: MANDO_PREFIJO_POLITICA + v.grupo,
      despues: v.opcion + ' · ' + v.casos + (v.casos === 1 ? ' caso' : ' casos') });
    _mandoBuzonPendiente_();
    return { success: true, id: id };
  });
  if (!r || r.ocupado) return falla((r && r.msg) || CANDADO_OCUPADO);
  if (!r.success) return falla(r.error);
  var todo = _mandoPoliticasTodo_(s);
  todo.id = r.id;
  todo.texto = 'Recibida. El cierre la revisa en su próxima vuelta: la respuesta llega en menos de 40 minutos.';
  return todo;
}
