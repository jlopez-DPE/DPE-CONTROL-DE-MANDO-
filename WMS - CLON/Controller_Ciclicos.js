/**
 * ============================================================================
 * Controller_Ciclicos.js — Los cíclicos del día (M2, pieza 4.8, 09/12/2026)
 * ============================================================================
 * Plan: planificacion/centro-de-mando/m2-bloque4-plan.md, sección «4.8». Quien opera, 09/12/2026 («a, a, a, a»):
 *   1. Entran las alertas, los sensibles cada semana, los A cada mes y los B cada 3 meses.
 *   2. Tope de 12 familias por edificio al día; las alertas primero.
 *   3. El botón «Crear los cíclicos de hoy» crea las tareas POR ASIGNAR, de hasta 6 familias cada una (se asignan con 4.7).
 *   4. Lo que no se cuenta vuelve mañana arriba.
 *
 * DE DÓNDE SALE LA LISTA
 *
 *   La arma el cierre (cierre_semanal/m2_ciclicos.py) una vez al día y llega en centro_mando.json, en la parte «ciclicos»,
 *   que el cargador del Centro de mando guarda en WMS_Mando_Extra. Trae, por edificio (el 101 y el 102 son uno: se cuenta en
 *   el 101), las familias en orden con su motivo; más de las 12, de reserva. Aquí se toman las primeras 12 que NO estén ya en
 *   una tarea abierta de este WMS (la copia que lee el cierre es la del original). Una lista de otro día no se enseña.
 *   La puerta lee la lista de la hoja, nunca la que manda la página (dirección, 07/12/2026: «el cierre publica quién puede
 *   qué»).
 *
 * LAS PUERTAS
 *
 *   ciclicosDelDia(token, almacen): lo que enseña la caja de «Mis tareas». Niveles 2 a 5 y el Admin, en sus almacenes.
 *   crearCiclicosDelDia(token, almacen): crea las tareas de hoy de ese almacén, una sola vez al día (dentro del candado se
 *     vuelve a mirar). Cada tarea deja su fila en WMS_Auditoria («creacion»). Un solo correo por todas.
 *
 * Sin montos: la lista no trae ninguno. LAS FUNCIONES QUE TERMINAN EN «_» NO SE PUEDEN LLAMAR DESDE EL NAVEGADOR.
 * ============================================================================
 */

var CICLICOS_NIVELES = [2, 3, 4, 5];
var CICLICOS_REF = 'Cíclicos del día';
var CICLICOS_TOPE = 12;
var CICLICOS_LOTE = 6;
var CICLICOS_EDIFICIO_DE = { '101': '101', '102': '101', '202': '202', '203': '203' };
var CICLICOS_ORDEN = ['101', '202', '203'];
var CICLICOS_MOTIVOS = ['alerta', 'sensible', 'clase_a', 'clase_b'];
var CICLICOS_NO_LLEGA = 'La lista de hoy todavía no llega: la arma el cierre a primera hora.';
var CICLICOS_NO_PUEDE = 'Los cíclicos del día son del Asistente y del Encargado de Almacén.';
var CICLICOS_SIN_SIC = 'No se pudo leer el SIC (la unidad de cada producto). Intenta de nuevo en un momento.';

function _ciclicosCod_(x) { return String(x == null ? '' : x).replace(/['"]/g, '').trim().toUpperCase(); }
function _ciclicosTxt_(x) { return String(x == null ? '' : x).replace(/\s+/g, ' ').trim(); }

/** 'aaaa-mm-dd' de hoy, en la hora del libro. */
function _ciclicosHoy_() { return Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd'); }

/** 'Cíclicos del día 10/12/2026': el comienzo del nombre de las tareas de ese día (así se reconocen). */
function _ciclicosRef_(iso) {
  var p = String(iso).split('-');
  return CICLICOS_REF + ' ' + p[2] + '/' + p[1] + '/' + p[0];
}

function _ciclicosPuede_(s) {
  return !!s && (s.rol === 'ADMIN' || CICLICOS_NIVELES.indexOf(Number(s.nivel) || 0) >= 0);
}

/** Los edificios que mira esta sesión: el del almacén pedido, o los de sus almacenes (el Admin sin almacenes, los tres). */
function _ciclicosEdificiosDe_(s, almacen) {
  var a = String(almacen == null ? '' : almacen).trim();
  if (a) return CICLICOS_EDIFICIO_DE[a] ? [CICLICOS_EDIFICIO_DE[a]] : [];
  var mios = (s.almacenes || []).map(function (x) { return CICLICOS_EDIFICIO_DE[String(x).trim()]; }).filter(Boolean);
  if (!mios.length && s.rol === 'ADMIN') mios = CICLICOS_ORDEN.slice();
  return CICLICOS_ORDEN.filter(function (e) { return mios.indexOf(e) >= 0; });
}

/** La lista de hoy, como la publicó el cierre; null si no llegó o es de otro día. */
function _ciclicosPlan_() {
  var x = _mandoLeerExtra_().ciclicos;
  if (!x || typeof x !== 'object' || !x.edificios || typeof x.edificios !== 'object') return null;
  return String(x.fecha) === _ciclicosHoy_() ? x : null;
}

/**
 * Lo abierto en este WMS, de una sola lectura: {enTarea: {edificio: {código: true}}, delDia: {edificio: [tarea]}}.
 * «En tarea»: un renglón de un cíclico, un recuento o un inventario sin cerrar (una recepción cuenta lo que llegó, no el
 * estante). «Del día»: las tareas que ya creó hoy este botón (cualquier estado).
 */
function _ciclicosAbiertos_(hoyIso) {
  var ss = getWmsSheet_(), shH = ss.getSheetByName(SHEET_HEADER), shD = ss.getSheetByName(SHEET_DETALLE);
  var out = { enTarea: {}, delDia: {} }, abiertas = {}, ref = _ciclicosRef_(hoyIso);
  CICLICOS_ORDEN.forEach(function (e) { out.enTarea[e] = {}; out.delDia[e] = []; });
  if (!shH || shH.getLastRow() < 2) return out;
  var H = shH.getRange(2, 1, shH.getLastRow() - 1, Math.min(shH.getLastColumn(), 7)).getValues();
  var tareas = {};
  H.forEach(function (r) {
    var id = _ciclicosCod_(r[0]), e = CICLICOS_EDIFICIO_DE[String(r[4] == null ? '' : r[4]).trim()];
    if (!id || !e) return;
    var tipo = _ciclicosTxt_(r[2]).toUpperCase(), estado = _ciclicosTxt_(r[5]);
    var cerrado = CONTEO_ESTADOS_CERRADOS.indexOf(estado) >= 0 || /^CANCELADO/i.test(estado);
    if (!cerrado && tipo.indexOf('RECEP') < 0) abiertas[id] = e;
    if (_ciclicosTxt_(r[3]).indexOf(ref) === 0) {
      var t = { id: String(r[0]).trim(), nombre: _ciclicosTxt_(r[3]), estado: estado, asignado: _conteoUsuario_(r[6]), productos: 0 };
      out.delDia[e].push(t);
      tareas[id] = t;
    }
  });
  if (shD && shD.getLastRow() >= 2) {
    shD.getRange(2, 1, shD.getLastRow() - 1, 3).getValues().forEach(function (r) {
      var c = _ciclicosCod_(r[1]);
      if (abiertas[c]) out.enTarea[abiertas[c]][_ciclicosCod_(r[2])] = true;
      if (tareas[c]) tareas[c].productos++;
    });
  }
  return out;
}

/** Lo de un edificio: las tareas de hoy si ya se crearon; si no, las primeras 12 que no están en una tarea abierta. */
function _ciclicosDeEdificio_(plan, e, ab) {
  var tope = Math.max(1, Math.min(50, Number(plan.tope) || CICLICOS_TOPE));
  var x = plan.edificios[e] || {}, enTarea = ab.enTarea[e] || {}, creadas = ab.delDia[e] || [];
  var lista = [], fuera = 0, vistos = {};
  if (!creadas.length) {
    (Array.isArray(x.lista) ? x.lista : []).forEach(function (i) {
      var cod = _ciclicosCod_(i && i.codigo);
      if (!cod || vistos[cod] || CICLICOS_MOTIVOS.indexOf(String(i.motivo)) < 0) return;
      vistos[cod] = true;
      if (enTarea[cod]) { fuera++; return; }
      if (lista.length < tope) {
        lista.push({ codigo: cod, nombre: _ciclicosTxt_(i.nombre).substring(0, 80), motivo: String(i.motivo),
                     detalle: _ciclicosTxt_(i.detalle).substring(0, 80), ultimo: /^\d{4}-\d{2}-\d{2}$/.test(String(i.ultimo)) ? String(i.ultimo) : '' });
      }
    });
  }
  var cuenta = { alerta: 0, sensible: 0, clase_a: 0, clase_b: 0 };
  lista.forEach(function (i) { cuenta[i.motivo]++; });
  return { edificio: e, almacen: e, lista: lista, cuenta: cuenta, yaEnTarea: fuera, creadas: creadas,
           tareas: lista.length ? Math.ceil(lista.length / Math.max(1, Math.min(20, Number(plan.lote) || CICLICOS_LOTE))) : 0 };
}

/**
 * PUERTA (4.8). Lo que enseña la caja «Los cíclicos de hoy» de «Mis tareas». almacen: el del menú (vacío = los de la sesión).
 * {ok, hay, texto?, fecha, armado, tope, lote, edificios: [{edificio, almacen, lista, cuenta, yaEnTarea, creadas, tareas}]}
 * u {ok: false, error}.
 */
function ciclicosDelDia(token, almacen) {
  var s = _sesion_(token, '', almacen);
  if (!_ciclicosPuede_(s)) return { ok: false, error: CICLICOS_NO_PUEDE };
  var eds = _ciclicosEdificiosDe_(s, almacen);
  var plan = _ciclicosPlan_();
  if (!plan) return { ok: true, hay: false, texto: CICLICOS_NO_LLEGA, edificios: [] };
  var hoy = _ciclicosHoy_(), ab = _ciclicosAbiertos_(hoy);
  return { ok: true, hay: true, fecha: hoy, armado: _ciclicosTxt_(plan.armado).substring(11, 16),
           tope: Number(plan.tope) || CICLICOS_TOPE, lote: Number(plan.lote) || CICLICOS_LOTE,
           edificios: eds.map(function (e) { return _ciclicosDeEdificio_(plan, e, ab); }) };
}

/** Crea las tareas de una lista (ya revisada), por asignar, de `lote` en `lote`. Devuelve sus números. Llamar dentro del candado. */
function _ciclicosCrear_(lista, almacen, hoyIso, lote, usuarioId, datos) {
  var ss = getWmsSheet_(), shH = ss.getSheetByName(SHEET_HEADER), shD = ss.getSheetByName(SHEET_DETALLE);
  var ahora = new Date(), base = 'CIC-' + Utilities.formatDate(ahora, SCRIPT_TIMEZONE, 'yyyyMMdd-HHmmss') + '-D', ids = [];
  var n = Math.ceil(lista.length / lote);
  for (var k = 0; k < n; k++) {
    var parte = lista.slice(k * lote, (k + 1) * lote), id = base + (k + 1);
    var nombre = _ciclicosRef_(hoyIso) + ' · ' + (k + 1) + ' de ' + n;
    // Como crearTareaCiclico_, pero sin persona (4.7: nace por asignar) y con el nombre del día.
    shH.appendRow([id, formatDateISO_(ahora), 'Ciclico', nombre, almacen, 'Abierto', '', 'Media', '', '', '']);
    var filas = parte.map(function (i) {
      var d = datos[i.codigo] || {};
      return [Utilities.getUuid(), id, "'" + i.codigo, d.masterDesc || i.nombre || i.codigo, d.umb || 'UNIDAD', 0, '', '', '', '', 0, '', '', 1, 0, '[]'];
    });
    shD.getRange(shD.getLastRow() + 1, 1, filas.length, filas[0].length).setValues(filas);
    _auditar_(usuarioId, 'creacion', { conteoId: id, campo: 'Tarea', despues: parte.length + (parte.length === 1 ? ' producto' : ' productos'),
                                       motivo: CICLICOS_REF });
    ids.push(id);
  }
  return ids;
}

/**
 * PUERTA (4.8). Crea los cíclicos de hoy de un almacén (101, 202 o 203; el 102 va en el 101), por asignar. Una sola vez al
 * día: si ya se crearon, lo dice y no crea otras. {ok, ids, texto} u {ok: false, ya?, error}.
 */
function crearCiclicosDelDia(token, almacen) {
  var a = String(almacen == null ? '' : almacen).trim();
  var e = CICLICOS_EDIFICIO_DE[a];
  var s = _sesion_(token, '', e ? a : '');         // la sesión primero, siempre
  if (!_ciclicosPuede_(s)) return { ok: false, error: CICLICOS_NO_PUEDE };
  if (!e) return { ok: false, error: 'Elige el almacén en el menú: 101, 202 o 203.' };
  var plan = _ciclicosPlan_();
  if (!plan) return { ok: false, error: CICLICOS_NO_LLEGA };
  var hoy = _ciclicosHoy_(), lote = Math.max(1, Math.min(20, Number(plan.lote) || CICLICOS_LOTE));
  // Lo que se le pregunta al SIC (la unidad y el nombre de cada familia) va antes del candado: una sola consulta. Sin
  // respuesta no se crea nada: con «UNIDAD» por defecto se contaría en otra unidad (un producto que el SIC no conoce sí
  // sale con UNIDAD, como en crearTareaCiclico_).
  var codigos = ((plan.edificios[e] || {}).lista || []).map(function (i) { return _ciclicosCod_(i && i.codigo); }).filter(Boolean);
  var datos = {};
  try { datos = codigos.length ? (getDatosArticulosBatch_(codigos, e) || {}) : {}; } catch (err) { datos = {}; }
  if (codigos.length && !Object.keys(datos).length) return { ok: false, error: CICLICOS_SIN_SIC };
  var r = _conCandado_(function () {
    var x = _ciclicosDeEdificio_(plan, e, _ciclicosAbiertos_(hoy));
    if (x.creadas.length) {
      return { ok: false, ya: true, error: 'Los cíclicos de hoy del ' + e + ' ya se crearon: ' + x.creadas.length + (x.creadas.length === 1 ? ' tarea.' : ' tareas.') };
    }
    if (!x.lista.length) return { ok: false, error: 'Hoy no hay nada que contar en el ' + e + ': lo de la lista ya está en tareas abiertas.' };
    var ids = _ciclicosCrear_(x.lista, e, hoy, lote, s.id, datos);
    return { ok: true, ids: ids, productos: x.lista.length,
             texto: 'Listo: ' + ids.length + (ids.length === 1 ? ' tarea' : ' tareas') + ' con ' + x.lista.length + ' productos, por asignar.' };
  });
  if (r && r.ocupado) return { ok: false, error: r.msg };
  if (r && r.ok) {
    try {
      notificarCreacionTarea_(CICLICOS_REF, r.ids.join(', '), _ciclicosRef_(hoy) + ' · ' + r.productos + ' productos', e, '');
    } catch (err) { /* el correo no deshace las tareas */ }
  }
  return r;
}
