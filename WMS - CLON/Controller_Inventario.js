/**
 * ============================================================================
 * WMS UNIFIED V16.7 - MOTOR DE INVENTARIO (Controller_Inventario.gs)
 * ============================================================================
 * Responsabilidad: Lógica core de conteos, snapshots, stock y cierres.
 * MIGRACIÓN API SOAP: Integración total.
 * BLINDAJE SQL: Se añadió WITH (NOLOCK) en todas las lecturas a tablas 
 * maestras (TinvArticulos, TinvArticulosDependientes, TinvArticulosAlmacenes) 
 * para garantizar 0% de bloqueos en la base de datos principal.
 */

const SHEET_HEADER = 'WMS_Conteos_Header';
const SHEET_DETALLE = 'WMS_Conteos_Detalle';

// Helper local para normalizar IDs
function cleanID_(id) {
  return String(id || "").replace(/['"]/g, '').trim().toUpperCase();
}

/**
 * ============================================================================
 * #REGION 1: CREACIÓN DE TAREAS (WRITE)
 * ============================================================================
 */

// ── Las puertas de «Cíclico» (Fase 0, tanda 2, C3; 26/11/2026) ───────────────────────────────────────────────────────
// Cada una pide la sesión (el token lo pone el envoltorio del navegador, de primero), comprueba que el almacén sea de la
// persona y llama a su trabajo, que termina en «_». El último dato es el usuario que mandaba la página: se queda en su
// puesto para no tocar la pantalla y SE IGNORA. El usuario que queda anotado en el conteo es el de la sesión.

function crearTareaCiclico(token, descripcion, items, almacen, usuarioIgnorado) {
  const s = _sesion_(token, '', almacen);
  return crearTareaCiclico_(descripcion, items, almacen, s.id);
}

function crearInventarioPorClase(token, clase, linea, almacen, usuarioIgnorado) {
  const s = _sesion_(token, '', almacen);
  return crearInventarioPorClase_(clase, linea, almacen, s.id);
}

function crearInventarioGeneral(token, linea, almacen, usuarioIgnorado) {
  const s = _sesion_(token, '', almacen);
  return crearInventarioGeneral_(linea, almacen, s.id);
}

function crearTareaCiclico_(descripcion, items, almacen, usuarioId) {
  try {
    const ss = getWmsSheet_();
    const sheetHeader = ss.getSheetByName(SHEET_HEADER);
    const sheetDetalle = ss.getSheetByName(SHEET_DETALLE);
    
    const now = new Date();
    const id = 'CIC-' + Utilities.formatDate(now, SCRIPT_TIMEZONE, 'yyyyMMdd-HHmm');
    
    sheetHeader.appendRow([id, formatDateISO_(now), 'Ciclico', descripcion, almacen, 'Abierto', usuarioId, 'Media', '', '', '']);
    
    const artIds = items.map(i => i.articuloId);
    const datosMaestros = getDatosArticulosBatch_(artIds, almacen); 

    const filasDetalle = items.map(i => {
      const artIdLimpio = cleanID_(i.articuloId);
      const info = datosMaestros[artIdLimpio] || {};
      const umbReal = info.umb || i.umb || 'UNIDAD'; 

      return [
        Utilities.getUuid(), id, "'" + i.articuloId, i.descripcion, umbReal, 
        0, '', '', '', '', 0, '', '', 1, 0, '[]'
      ];
    });
    
    if(filasDetalle.length > 0) {
      sheetDetalle.getRange(sheetDetalle.getLastRow() + 1, 1, filasDetalle.length, filasDetalle[0].length).setValues(filasDetalle);
    }

    notificarCreacionTarea_('Conteo Cíclico', id, descripcion, almacen, usuarioId);
    
    return { success: true, id: id };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

/**
 * ----------------------------------------------------------------------------
 * INVENTARIO POR CLASE
 * Crea un conteo cíclico con todos los productos Masters de una clase.
 * V17: lee el catálogo EN VIVO (Controller_Maestros) en vez del snapshot de la
 * hoja, para que un producto nuevo en SIC quede incluido sin sincronizar antes.
 * ----------------------------------------------------------------------------
 */
function crearInventarioPorClase_(clase, linea, almacen, usuarioId) {
  try {
    if (!clase) return { success: false, msg: 'Debe seleccionar una Clase.' };
    const ss = getWmsSheet_();

    const cat = getCatalogoProductos_(false);
    if (!cat.items || cat.items.length === 0) {
      return { success: false, msg: 'No se pudo obtener el catálogo de productos. ' + (cat.error || '') };
    }

    const claseU = clase.toUpperCase().trim();
    const lineaU = (linea || '').toUpperCase().trim();

    const items = cat.items.filter(function(p) {
      if (!p.activo || !p.esMaster) return false;
      if (String(p.clase).toUpperCase().trim() !== claseU) return false;
      if (lineaU && String(p.linea).toUpperCase().trim() !== lineaU) return false;
      return true;
    }).map(function(p) {
      return { articuloId: p.articuloId, descripcion: p.descripcion, umb: p.umb || 'UNIDAD' };
    });

    if (items.length === 0) return { success: false, msg: 'No se encontraron productos Masters activos para la clase: ' + clase };

    const now  = new Date();
    const id   = 'CIC-' + Utilities.formatDate(now, SCRIPT_TIMEZONE, 'yyyyMMdd-HHmmss') + '-' + Math.floor(Math.random() * 99);
    const desc = 'Inventario Clase: ' + clase;

    const shH = ss.getSheetByName(SHEET_HEADER);
    const shD = ss.getSheetByName(SHEET_DETALLE);

    shH.appendRow([id, formatDateISO_(now), 'Ciclico', desc, almacen, 'Abierto', usuarioId, 'Media', '', '', '']);

    const filas = items.map(function(i) {
      return [Utilities.getUuid(), id, "'" + i.articuloId, i.descripcion, i.umb, 0, '', '', '', '', 0, '', '', 1, 0, '[]'];
    });
    if (filas.length > 0) shD.getRange(shD.getLastRow() + 1, 1, filas.length, filas[0].length).setValues(filas);

    notificarCreacionTarea_('Conteo por Clase', id, desc, almacen, usuarioId);
    return { success: true, id: id, totalItems: items.length };

  } catch(e) { return { success: false, msg: e.message }; }
}


/**
 * ----------------------------------------------------------------------------
 * INVENTARIO GENERAL
 * Crea un conteo Master (tipo "General") + un conteo hijo CIC por cada Clase.
 * Opcionalmente filtrado por Línea.
 * V17: lee el catálogo EN VIVO (Controller_Maestros) en vez del snapshot.
 * ----------------------------------------------------------------------------
 */
function crearInventarioGeneral_(linea, almacen, usuarioId) {
  try {
    const ss = getWmsSheet_();

    const cat = getCatalogoProductos_(false);
    if (!cat.items || cat.items.length === 0) {
      return { success: false, msg: 'No se pudo obtener el catálogo de productos. ' + (cat.error || '') };
    }

    const lineaU = (linea || '').toUpperCase().trim();

    // Agrupar Masters activos por Clase
    const porClase = {};
    cat.items.forEach(function(p) {
      if (!p.activo || !p.esMaster) return;
      if (lineaU && String(p.linea).toUpperCase().trim() !== lineaU) return;

      const clase = String(p.clase || 'SIN CLASE').trim();
      if (!porClase[clase]) porClase[clase] = [];
      porClase[clase].push({ articuloId: p.articuloId, descripcion: p.descripcion, umb: p.umb || 'UNIDAD' });
    });

    const clases = Object.keys(porClase).sort();
    if (clases.length === 0) return { success: false, msg: 'No se encontraron clases con productos Masters activos.' };

    const now      = new Date();
    const masterId = 'GEN-' + Utilities.formatDate(now, SCRIPT_TIMEZONE, 'yyyyMMdd-HHmm');
    const descMaster = (linea ? 'Inventario General · ' + linea : 'Inventario General') +
                       ' — ' + Utilities.formatDate(now, SCRIPT_TIMEZONE, 'dd/MM/yyyy HH:mm');

    const shH = ss.getSheetByName(SHEET_HEADER);
    const shD = ss.getSheetByName(SHEET_DETALLE);

    // Fila master (col 15 = parentId, vacío porque es el master)
    shH.appendRow([masterId, formatDateISO_(now), 'General', descMaster, almacen, 'Abierto', usuarioId, 'Alta', '', '', '', '', '', '', '']);

    let totalItems = 0;

    clases.forEach(function(clase, idx) {
      const items = porClase[clase];
      if (!items || items.length === 0) return;

      // Pequeña pausa cada 10 clases para no timeout en Sheets con muchos writes
      if (idx > 0 && idx % 10 === 0) Utilities.sleep(150);

      const childId   = 'CIC-' + Utilities.formatDate(now, SCRIPT_TIMEZONE, 'yyyyMMdd-HHmmss') + '-' + String(idx + 1).padStart(3, '0');
      const descChild = 'Clase: ' + clase;

      shH.appendRow([childId, formatDateISO_(now), 'Ciclico', descChild, almacen, 'Abierto', usuarioId, 'Media', '', '', '', '', '', '', masterId]);

      const filas = items.map(function(i) {
        return [Utilities.getUuid(), childId, "'" + i.articuloId, i.descripcion, i.umb, 0, '', '', '', '', 0, '', '', 1, 0, '[]'];
      });
      if (filas.length > 0) shD.getRange(shD.getLastRow() + 1, 1, filas.length, filas[0].length).setValues(filas);

      totalItems += items.length;
    });

    notificarCreacionTarea_('Inventario General', masterId, descMaster, almacen, usuarioId);
    return { success: true, id: masterId, clases: clases.length, totalItems: totalItems };

  } catch(e) { return { success: false, msg: e.message }; }
}


function crearTareaConteo_(tipo, ref, items, suc, uid, parentId) {
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const shD = ss.getSheetByName(SHEET_DETALLE);
  
  const prefix = (tipo === 'Recepcion') ? 'REC-' : (tipo === 'Recuento' ? 'RCT-' : 'CNT-');
  const id = prefix + Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "yyyyMMdd-HHmm") + "-" + Math.floor(Math.random() * 999);
  
  shH.appendRow([id, new Date(), tipo, ref, suc, 'Abierto', uid, 'Alta', '', '', '', '', '', '', parentId || '']);
  
  const artIds = items.map(i => i.articuloId);
  const masterData = getDatosArticulosBatch_(artIds, suc);
  const rows = [];
  const consolidados = {}; 
  
  items.forEach(i => {
    const artIdLimpio = cleanID_(i.articuloId);
    const info = masterData[artIdLimpio];
    const masterId = (info && info.masterId) ? cleanID_(info.masterId) : artIdLimpio;
    
    if (!consolidados[masterId]) {
      consolidados[masterId] = {
        desc: (info && info.masterDesc) ? info.masterDesc : i.descripcion,
        umb: (info && info.masterUmb) ? info.masterUmb : 'UNIDAD',
        esperado: 0,
        ordenes: [] 
      };
    }
    
    const factorItem = (info && info.factor) ? info.factor : 1;
    consolidados[masterId].esperado += (i.cantidadEsperada || 0) * factorItem;
    if (i.ordenes) consolidados[masterId].ordenes.push(...i.ordenes);
  });
  
  Object.keys(consolidados).forEach(k => {
    const m = consolidados[k];
    rows.push([
      Utilities.getUuid(), id, "'" + k, m.desc, m.umb, m.esperado, 
      '', '', '', '', 0, '', '', 1, 0, JSON.stringify(m.ordenes)
    ]);
  });
  
  if (rows.length > 0) shD.getRange(shD.getLastRow() + 1, 1, rows.length, rows[0].length).setValues(rows);

  notificarCreacionTarea_(tipo, id, ref, suc, uid);
  return { success: true, conteoId: id };
}

// ── Las puertas del conteo (Fase 0, tanda 2, C6; 30/11/2026) ─────────────────────────────────────────────────────────
// Las once funciones de este archivo que llama la pantalla del conteo. Cada una pide la sesión (el token lo pone el
// envoltorio del navegador, de primero) y llama a su trabajo, que termina en «_». Donde la página mandaba el usuario, ese
// puesto se conserva y SE IGNORA: el usuario es el de la sesión. Por eso «solo el usuario 1 cancela» ya no depende de lo
// que diga el navegador. Las otras funciones del servidor llaman a los trabajos, no a estas puertas.

function obtenerDetalleConteo(token, conteoId) {
  _sesion_(token);
  return obtenerDetalleConteo_(conteoId);
}

function getEstadoLogistico(token, conteoId) {
  _sesion_(token);
  return getEstadoLogistico_(conteoId);
}

function registrarImpresionConteo(token, conteoId, responsable, usuarioIgnorado) {
  const s = _sesion_(token);
  return registrarImpresionConteo_(conteoId, responsable, s.id);
}

// Guardar un renglón es lo que más se llama en todo el WMS. La respuesta dice cuánto tardó cada parte en el servidor
// (ms.sesion: comprobar la sesión; ms.trabajo: guardar; ms.pasos: cada paso de las dos), para medirlo sin adivinar.
function guardarAvanceConteo(token, conteoId, updates) {
  const t0 = Date.now(), pasos = {};
  const s = _sesion_(token, '', undefined, pasos);
  const t1 = Date.now();
  const r = guardarAvanceConteo_(conteoId, updates, pasos, s.id);
  if (r && typeof r === 'object') r.ms = { sesion: t1 - t0, trabajo: Date.now() - t1, pasos: pasos };
  return r;
}

function agregarProductoExtraConteo(token, conteoId, prod) {
  const s = _sesion_(token);
  return agregarProductoExtraConteo_(conteoId, prod, s.id);
}

function calcularDiferencias(token, conteoId) {
  const s = _sesion_(token);
  return _diferenciasSinMontos_(calcularDiferencias_(conteoId), s);
}

function guardarYFinalizar(token, conteoId, updates, cierreData, usuarioIgnorado) {
  const s = _sesion_(token);
  return _diferenciasSinMontos_(guardarYFinalizar_(conteoId, updates, cierreData, s.id), s);
}

/**
 * Decisión de la dirección del 01/12/2026: el costo y el impacto de las diferencias de un conteo son montos. A quien no
 * ve montos no le llegan, y la respuesta lo dice (sinMontos) para que la pantalla no ponga esas dos columnas ni el total.
 * El servidor los sigue usando para decidir (el orden de la lista sale del impacto); solo no los manda.
 */
function _diferenciasSinMontos_(res, sesion) {
  if (!res || typeof res !== 'object' || !Array.isArray(res.items) || (sesion && sesion.moneda === true)) return res;
  res.items.forEach(function (i) { if (i && typeof i === 'object') { delete i.costoUnitario; delete i.impactoFinanciero; } });
  res.sinMontos = true;
  return res;
}

// M2, pieza 4.6 (09/12/2026). Dirección, 07/12/2026: «Cerrar con ajuste», «Cerrar con recuento» y la referencia del SIC
// piden además que el almacén del conteo sea de quien entró. El Admin pasa, como en todo el WMS (_sesion_).
function cerrarConRecuento(token, conteoId, motivo, usuarioIgnorado, itemsParaRecuento) {
  const s = _sesion_(token);
  const no = _conteoNoEsDeTuAlmacen_(s, conteoId);
  if (no) return { success: false, msg: no };
  return cerrarConRecuento_(conteoId, motivo, s.id, itemsParaRecuento);
}

function cerrarConAjuste(token, conteoId, motivo, usuarioIgnorado) {
  const s = _sesion_(token);
  const no = _conteoNoEsDeTuAlmacen_(s, conteoId);
  if (no) return { success: false, msg: no };
  return cerrarConAjuste_(conteoId, motivo, s.id);
}

function guardarReferenciaSIC(token, conteoId, referenciaSic) {
  const s = _sesion_(token);
  const no = _conteoNoEsDeTuAlmacen_(s, conteoId);
  if (no) return { success: false, msg: no };
  return guardarReferenciaSIC_(conteoId, referenciaSic, s.id);
}

/** Por qué esa sesión no puede cerrar ese conteo (su almacén no es de los suyos), o '' si puede o si el conteo no existe. */
function _conteoNoEsDeTuAlmacen_(s, conteoId) {
  if (!s || s.rol === 'ADMIN') return '';
  const shH = getWmsSheet_().getSheetByName(SHEET_HEADER);
  const enc = shH ? _conteoEncabezado_(shH, conteoId) : null;
  const almacen = enc ? String(enc.almacen == null ? '' : enc.almacen).trim() : '';
  if (!almacen || (s.almacenes || []).indexOf(almacen) >= 0) return '';
  return 'Este conteo es del almacén ' + almacen + ', que no está entre los tuyos.';
}

// ── M2, pieza 4.7 (09/12/2026): a quién se le asignan los conteos ──────────────────────────────────────────────────────
// Quien opera, 09/12/2026 (las cuatro recomendadas):
//   1. La asignación solo impide una cosa: quien contó el conteo de origen no cuenta ni finaliza su recuento. Lo demás
//      sigue como hoy: la tarea dice de quién es, y en «Mis tareas» salen primero las tuyas.
//   2. Se asigna y se reasigna en Inventario («Mis tareas»): los niveles 2 a 5 y el Admin, en sus almacenes.
//   3. «Cerrar con recuento» deja la tarea por asignar (sin persona). La toma a quien se la asignen o, si nadie la asigna,
//      quien empieza a contarla (que no puede ser quien contó el de origen).
//   4. El plan de cíclicos del día va aparte, después.
// «Quién contó» es lo mismo que mira el cierre (m2_buzon): los asignados del conteo de origen y de toda su cadena.

var CONTEO_RECUENTO_OTRA = 'Este recuento lo cuenta otra persona: tú contaste el conteo de origen.';
var CONTEO_CADENA_MAX = 12;                  // lo más que se sube por la cadena de un recuento (padre, abuelo…)
var CONTEO_ASIGNAN_NIVELES = [2, 3, 4, 5];   // Asistente, Encargado de Almacén, Coordinador, Encargado de Sucursal (la Directiva solo mira)
var CONTEO_REF_MANDO = /^Centro de mando ·/; // el recuento que pidió el Centro de mando (4.6) ya tiene su persona: el cierre lo sigue por ella

/** Un número de usuario como lo compara el WMS: sin espacios, sin el apóstrofo de texto, en mayúsculas. */
function _conteoUsuario_(x) { return String(x == null ? '' : x).trim().replace(/^'/, '').toUpperCase(); }

/**
 * Quién contó antes que este recuento: los asignados de su padre, de su abuelo… hasta el primero. [] si no es un recuento.
 * Si todos esos conteos ya están cerrados (lo normal: un conteo se cierra al mandarlo a recuento), su asignado ya no
 * cambia y la lista se recuerda 6 horas: guardar un renglón no vuelve a subir por la cadena.
 */
function _conteoContaronAntes_(shH, enc) {
  if (!enc || !enc.padre) return [];
  var cache = null, llave = 'wms_ct_' + enc.clave;
  try { cache = CacheService.getScriptCache(); var v = cache.get(llave); if (v) return JSON.parse(v); } catch (e) { cache = null; }
  var out = [], visto = {}, padre = enc.padre, cerrados = true;
  for (var i = 0; i < CONTEO_CADENA_MAX && padre; i++) {
    var clave = cleanID_(padre);
    if (!clave || visto[clave]) break;
    visto[clave] = 1;
    var p = _conteoEncabezadoRapido_(shH, padre);
    if (!p) break;
    if (!_conteoCerrado_(p.estado)) cerrados = false;
    var u = _conteoUsuario_(p.valores[6]);
    if (u && out.indexOf(u) < 0) out.push(u);
    padre = p.padre;
  }
  if (cerrados && cache) { try { cache.put(llave, JSON.stringify(out), CONTEO_FILA_RECORDADA_S); } catch (e) { /* se vuelve a leer */ } }
  return out;
}

/** '' si esa persona puede contar ese conteo; si es un recuento y ella contó el de origen, por qué no. */
function _conteoRecuentoNoEsTuyo_(shH, enc, usuarioId) {
  if (!enc || !enc.padre) return '';
  var yo = _conteoUsuario_(usuarioId);
  return yo && _conteoContaronAntes_(shH, enc).indexOf(yo) >= 0 ? CONTEO_RECUENTO_OTRA : '';
}

/** Quién está activo en un almacén: [números de usuario]. Solo números: la sesión no lee la columna de la clave. */
function _conteoGenteDe_(almacen) {
  var out = [], L = _sesionLibro_(), a = String(almacen == null ? '' : almacen).trim();
  if (!L || !a) return out;
  for (var i = 1; i < L.data.length; i++) {
    var id = _conteoUsuario_(L.data[i][0]);
    if (!id || !_accesoActivo_(L.data[i][5])) continue;
    if (_accesoUsuario_(L, i, '').almacenes.indexOf(a) >= 0 && out.indexOf(id) < 0) out.push(id);
  }
  return out;
}

/** '' si esta sesión puede asignar ese conteo; si no, por qué. */
function _conteoAsignarNo_(s, enc, conteoId) {
  if (!enc) return 'Ese conteo no existe. Vuelve a Mis tareas.';
  var admin = !!s && s.rol === 'ADMIN';
  if (!admin && CONTEO_ASIGNAN_NIVELES.indexOf(Number(s && s.nivel) || 0) < 0) return 'Asignar conteos es del Asistente y del Encargado de Almacén.';
  var alm = String(enc.almacen == null ? '' : enc.almacen).trim();
  if (!admin && alm && (s.almacenes || []).indexOf(alm) < 0) return 'Este conteo es del almacén ' + alm + ', que no está entre los tuyos.';
  if (_conteoCerrado_(enc.estado)) return 'Este conteo ya está cerrado.';
  if (CONTEO_REF_MANDO.test(String(enc.valores[3] == null ? '' : enc.valores[3]).trim())) return 'Este recuento lo pidió el Centro de mando para una persona: no se reasigna aquí.';
  return _conteoBloqueoREC_(conteoId, enc) || '';
}

/**
 * PUERTA (4.7). A quién se le puede asignar un conteo. {ok, conteo, almacen, asignado, personas, contaron} u {ok: false,
 * error}. personas: los activos del almacén del conteo, sin quienes contaron el de origen (si es un recuento). Solo números.
 */
function conteoPersonas(token, conteoId) {
  var s = _sesion_(token);
  var shH = getWmsSheet_().getSheetByName(SHEET_HEADER);
  var enc = shH ? _conteoEncabezado_(shH, conteoId) : null;
  var no = _conteoAsignarNo_(s, enc, conteoId);
  if (no) return { ok: false, error: no };
  var contaron = _conteoContaronAntes_(shH, enc), alm = String(enc.almacen == null ? '' : enc.almacen).trim();
  return { ok: true, conteo: String(enc.valores[0]), almacen: alm, asignado: _conteoUsuario_(enc.valores[6]), contaron: contaron,
           personas: _conteoGenteDe_(alm).filter(function (p) { return contaron.indexOf(p) < 0; }) };
}

/**
 * PUERTA (4.7). Asignar o reasignar un conteo abierto a una persona (su número de usuario). {ok, texto} u {ok: false, error}.
 * Dentro del candado se vuelve a leer el conteo (¿lo cerraron?, ¿ya era de esa persona?) y queda su fila en WMS_Auditoria
 * con el antes y el después.
 */
function conteoAsignar(token, conteoId, persona) {
  var s = _sesion_(token);
  var shH = getWmsSheet_().getSheetByName(SHEET_HEADER);
  var enc = shH ? _conteoEncabezado_(shH, conteoId) : null;
  var no = _conteoAsignarNo_(s, enc, conteoId);
  if (no) return { ok: false, error: no };
  var p = _conteoUsuario_(persona);
  if (!p || p.length > 30) return { ok: false, error: 'Falta a quién se le asigna.' };
  if (_conteoContaronAntes_(shH, enc).indexOf(p) >= 0) return { ok: false, error: 'El usuario ' + p + ' contó el conteo de origen: el recuento lo cuenta otra persona.' };
  var alm = String(enc.almacen == null ? '' : enc.almacen).trim();
  if (_conteoGenteDe_(alm).indexOf(p) < 0) return { ok: false, error: 'El usuario ' + p + ' no está activo en el almacén ' + alm + '.' };
  var r = _conCandado_(function () {
    var ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { ok: false, error: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    if (_conteoCerrado_(ahora.estado)) return { ok: false, error: 'Este conteo ya está cerrado.' };
    var antes = _conteoUsuario_(ahora.valores[6]);
    if (antes === p) return { ok: true, texto: 'Ya estaba asignado al usuario ' + p + '.' };
    shH.getRange(enc.fila, 7).setValue(p);
    _auditar_(s.id, 'asignacion', { conteoId: ahora.valores[0], campo: 'UsuarioAsignado', antes: antes, despues: p,
                                    motivo: antes ? 'Reasignado en Mis tareas' : 'Asignado en Mis tareas' });
    return { ok: true, texto: (antes ? 'Reasignado' : 'Asignado') + ' al usuario ' + p + '.' };
  });
  return (r && r.ocupado) ? { ok: false, error: r.msg } : r;
}

function cancelarConteo(token, conteoId, motivo, usuarioIgnorado) {
  const s = _sesion_(token);
  return cancelarConteo_(conteoId, motivo, s.id);
}

/**
 * ============================================================================
 * #REGION 2: LECTURA DE DETALLE Y DEPENDENCIAS (READ)
 * ============================================================================
 */

function obtenerDetalleConteo_(conteoId) {
  const ss = getWmsSheet_();
  const sh = ss.getSheetByName(SHEET_DETALLE);
  
  const data = sh.getDataRange().getValues(); 
  const targetKey = cleanID_(conteoId);
  
  const masters = [];
  const masterIds = [];

  for(let i=1; i<data.length; i++) {
    const rowId = cleanID_(data[i][1]); 
    
    if(rowId === targetKey) {
      const artIdRaw = String(data[i][2]);
      const artId = artIdRaw.replace(/'/g,'').trim(); 
      const artIdKey = cleanID_(artId);
      
      masterIds.push(artIdKey);
      
      masters.push({
        detalleId: data[i][0], 
        articuloId: artId,
        articuloIdKey: artIdKey,
        descripcion: data[i][3], 
        umb: data[i][4],
        cantidadEsperada: safeFloat_(data[i][5]),
        snapshot: safeFloat_(data[i][6]),
        conteoUnidades: data[i][9], 
        cantidadAveriada: safeFloat_(data[i][10]),
        totalMaster: safeFloat_(data[i][12]),
        dependientes: []
      });
    }
  }

  if (masters.length > 0) {
    const deps = getDependientesDeMasters_(masterIds);
    masters.forEach(m => { 
      if (deps[m.articuloIdKey]) {
        m.dependientes = deps[m.articuloIdKey];
      }
    });
  }
  
  masters.sort((a, b) => {
     if (a.cantidadEsperada > 0 && b.cantidadEsperada === 0) return -1;
     if (a.cantidadEsperada === 0 && b.cantidadEsperada > 0) return 1;
     return 0;
  });

  return masters;
}

function getDependientesDeMasters_(masterIds) {
  if (!masterIds || masterIds.length === 0) return {};

  const config = getDbConfig_();
  const map = {};

  try {
    const uniqueIds = [...new Set(masterIds)].map(function(i) { return "'" + cleanID_(i) + "'"; }).join(',');

    const q =
      "SELECT d.MasterID, d.ArticuloID, a.Nombre, m.Nombre as UMB, d.Factor " +
      "FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes d WITH (NOLOCK) " +
      "INNER JOIN " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) ON d.ArticuloID = a.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvMedidas m WITH (NOLOCK) ON a.MedidaID = m.MedidaID " +
      "WHERE d.MasterID IN (" + uniqueIds + ") AND d.ArticuloID <> d.MasterID " +
      "ORDER BY d.Factor DESC";

    const rows = ejecutarConsultaSQL_(q);

    rows.forEach(function(row) {
      const mid = cleanID_(row['MasterID']);
      if (!map[mid]) map[mid] = [];

      map[mid].push({
        articuloId: String(row['ArticuloID'] || '').trim(),
        descripcion: row['Nombre'] || '',
        umb: row['UMB'] || 'UNIDAD',
        factor: parseFloat(row['Factor']) || 1
      });
    });
    return map;
  } catch (e) {
    Logger.log("Error Dependientes WS: " + e.message);
    return {};
  }
}

function getDatosArticulosBatch_(ids, suc) {
  if (!ids || ids.length === 0) return {};
  const config = getDbConfig_();
  const res = {};

  try {
    const uniqueIds = [...new Set(ids)].map(function(i) { return "'" + cleanID_(i) + "'"; }).join(',');

    const q =
      "SELECT " +
        "a.ArticuloID, a.Nombre, " +
        "ISNULL(m.Nombre, 'UNIDAD') as UMB_Real, " +
        "ISNULL(d.Factor, 1) as FactorReal, " +
        "ISNULL(d.MasterID, a.ArticuloID) as MasterID, " +
        "master.Nombre as MasterNombre, " +
        "ISNULL(masterMed.Nombre, 'UNIDAD') as MasterUMB " +
      "FROM " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvMedidas m WITH (NOLOCK) ON a.MedidaID = m.MedidaID " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) d ON a.ArticuloID = d.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos master WITH (NOLOCK) ON master.ArticuloID = ISNULL(d.MasterID, a.ArticuloID) " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvMedidas masterMed WITH (NOLOCK) ON master.MedidaID = masterMed.MedidaID " +
      "WHERE a.ArticuloID IN (" + uniqueIds + ")";

    const rows = ejecutarConsultaSQL_(q);
    rows.forEach(function(row) {
      res[cleanID_(row['ArticuloID'])] = {
        umb: row['UMB_Real'] || 'UNIDAD',
        factor: parseFloat(row['FactorReal']) || 1,
        masterId: cleanID_(row['MasterID']),
        masterDesc: row['MasterNombre'] || '',
        masterUmb: row['MasterUMB'] || 'UNIDAD'
      };
    });
    return res;
  } catch (e) { return {}; }
}

/**
 * ============================================================================
 * #REGION 3: STOCK ENGINE Y SNAPSHOTS
 * ============================================================================
 */

function capturarSnapshotSiNoExiste_(conteoId, usuarioId) {
  const bloqueoSrv = turnosBloqueoREC_(conteoId); if (bloqueoSrv) return { success: false, msg: bloqueoSrv, isBlocked: true };   // corte 2: REC de la mini app
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const shD = ss.getSheetByName(SHEET_DETALLE);

  const dataH = shH.getDataRange().getValues();
  const key = cleanID_(conteoId);
  const rowIdx = dataH.findIndex(r => cleanID_(r[0]) === key);

  if (rowIdx === -1) return { success: false, msg: "Header no encontrado" };

  const rowHeader = dataH[rowIdx];
  const estadoActual = String(rowHeader[5]);
  const almacenId = String(rowHeader[4]).trim();
  const yaImpresa = (estado) => estado === 'Conteo Iniciado' || estado === 'Finalizado' || estado === 'Cerrado' || estado === 'Cerrado con Ajuste';

  if (yaImpresa(estadoActual)) {
      return { success: false, msg: "La hoja ya fue impresa previamente. Acción bloqueada.", isBlocked: true };
  }

  // ¿Quedó a medias una foto anterior? Si otra pantalla la está tomando ahora, se espera. Si murió, se toma ENTERA otra
  // vez: todo el conteo sale de una sola lectura del SIC, no de dos momentos distintos.
  const props = PropertiesService.getScriptProperties(), llave = _conteoFotoLlave_(key);
  const marca = _conteoFotoAMedias_(key);
  if (marca && Date.now() - marca < CONTEO_FOTO_VIVA_MS) return { success: false, msg: CONTEO_FOTO_EN_CURSO, isBlocked: true };
  const rehacer = marca !== null;

  const dataD = shD.getDataRange().getValues();
  const itemsToUpdate = [];
  const artIds = [];

  for (let i = 1; i < dataD.length; i++) {
    const valSnap = dataD[i][6];
    if (cleanID_(dataD[i][1]) === key && (rehacer || valSnap === "" || valSnap == null)) {
        let artId = String(dataD[i][2]).replace(/'/g,'');
        if(artId) {
            artIds.push(artId);
            itemsToUpdate.push({ rowIndex: i + 1, artIdKey: cleanID_(artId) });
        }
    }
  }

  // 1. Las existencias y los costos se leen del SIC UNA sola vez, fuera del candado (es lo lento). Si el SIC no contesta,
  //    no se imprime nada: antes la foto se guardaba en ceros.
  let stocks = {};
  if (itemsToUpdate.length > 0) {
    try { stocks = getStocksBatch_(artIds, almacenId, true); }
    catch (e) { return { success: false, msg: 'No se pudieron leer las existencias del SIC. No se imprimió nada: intenta de nuevo. (' + e.message + ')' }; }
  }

  // 2. La marca «a medias», dentro del candado. Desde aquí el conteo no se puede contar ni finalizar hasta que la foto
  //    quede completa. Dentro se vuelve a mirar: si otra persona la imprimió (o la está imprimiendo), esta no sigue.
  const empezo = _conCandado_(function () {
    const ahora = _conteoFila_(shH, rowIdx + 1);
    if (ahora.clave !== key) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    if (yaImpresa(ahora.estado)) return { success: false, msg: "La hoja ya fue impresa previamente. Acción bloqueada.", isBlocked: true };
    const otra = _conteoFotoAMedias_(key);
    if (otra && otra !== marca && Date.now() - otra < CONTEO_FOTO_VIVA_MS) return { success: false, msg: CONTEO_FOTO_EN_CURSO, isBlocked: true };
    props.setProperty(llave, String(Date.now()));
    return { success: true };
  });
  if (!empezo.success) return empezo.ocupado ? { success: false, msg: empezo.msg, isBlocked: true, ocupado: true } : empezo;

  try {
    // 3. Por partes: tramos de renglones seguidos, de 500 en 500. Cada parte queda asentada antes de seguir con la otra.
    let k = 0;
    while (k < itemsToUpdate.length) {
      const inicio = itemsToUpdate[k].rowIndex, valores = [];
      while (k < itemsToUpdate.length && valores.length < CONTEO_FOTO_PARTE && itemsToUpdate[k].rowIndex === inicio + valores.length) {
        const data = stocks[itemsToUpdate[k].artIdKey];
        valores.push([(data && data.stock !== undefined) ? data.stock : 0, (data && data.costo !== undefined) ? data.costo : 0]);
        k++;
      }
      shD.getRange(inicio, 7, valores.length, 2).setValues(valores);
      SpreadsheetApp.flush();
    }

    // 4. Completa: el estado, quitar la marca y la fila de auditoría, dentro del candado.
    const r = _conCandado_(function () {
      const ahora = _conteoFila_(shH, rowIdx + 1);
      if (ahora.clave !== key) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
      shH.getRange(rowIdx + 1, 6).setValue('Conteo Iniciado');
      props.deleteProperty(llave);
      _auditar_(usuarioId, 'imprimir', { conteoId: ahora.valores[0], campo: 'Estado', antes: ahora.valores[5], despues: 'Conteo Iniciado',
                                         motivo: rehacer ? 'La foto de existencias anterior quedó a medias: se tomó entera otra vez' : '' });
      return { success: true, count: itemsToUpdate.length };
    });
    if (r.success) return r;
    props.setProperty(llave, '0');       // no se pudo completar: queda a medias, y se puede reimprimir ya
    return r.ocupado ? { success: false, msg: r.msg, isBlocked: true, ocupado: true } : r;
  } catch (e) {
    // Quedó a medias: la marca se queda (como muerta, para poder reimprimir ya) y el conteo no se cuenta hasta entonces.
    try { props.setProperty(llave, '0'); } catch (e2) {}
    return { success: false, msg: 'La hoja no terminó de imprimirse y quedó a medias (' + e.message + '). Vuelve a imprimirla.', isBlocked: true };
  }
}

function registrarImpresionConteo_(conteoId, responsable, usuarioId) {
  const snapRes = capturarSnapshotSiNoExiste_(conteoId, usuarioId);
  if (!snapRes.success) {
      if (snapRes.isBlocked) return { success: false, msg: snapRes.msg };
      return { success: false, msg: "Error al capturar inventario: " + snapRes.msg };
  }

  try {
    const config = getDbConfig_();
    const emailDestino = config.emailRecipients;
    if (emailDestino) {
      MailApp.sendEmail({
        to: emailDestino,
        subject: `[WMS] Inicio Conteo - ${conteoId}`,
        htmlBody: `<h3>Hoja de Conteo Impresa</h3><p>Tarea: ${conteoId}<br>Responsable: ${responsable}<br>Usuario: ${usuarioId}</p>`
      });
    }
  } catch (e) {
    Logger.log("Fallo envío correo (no crítico): " + e.message);
  }

  return { success: true, msg: "Listo" };
}

// estricto (30/11/2026): si el SIC no contesta, la falla sale en vez de devolver vacío. Lo usa la foto de existencias al
// imprimir: un vacío se guardaba como existencia cero en todos los renglones.
function getStocksBatch_(ids, almacenTarget, estricto) {
  if (!ids || ids.length === 0) return {};
  const config = getDbConfig_();
  const res = {};

  try {
    const uniqueIds = [...new Set(ids)].map(function(i) { return "'" + cleanID_(i) + "'"; }).join(',');

    const q =
      "WITH " +
        "ArticuloCostosConsolidados AS ( " +
          "SELECT art_opt.ArticuloID, art_opt.CostoUltimo FROM " + config.dbSic + ".dbo.TinvArticulos art_opt WITH (NOLOCK) " +
          "WHERE EXISTS (SELECT 1 FROM " + config.dbSic + ".dbo.TsupLiquidacionMercanciasDetalle li WITH (NOLOCK) WHERE li.ArticuloID = art_opt.ArticuloID) " +
          "UNION ALL " +
          "SELECT art_dpe.ArticuloID, art_dpe.CostoUltimo FROM " + config.dbDpe + ".dbo.TinvArticulos art_dpe WITH (NOLOCK) " +
          "WHERE NOT EXISTS (SELECT 1 FROM " + config.dbSic + ".dbo.TsupLiquidacionMercanciasDetalle li_opt WITH (NOLOCK) WHERE li_opt.ArticuloID = art_dpe.ArticuloID) " +
        "), " +
        "InventarioBruto AS ( " +
          "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID NOT IN (204, 102) " +
          "UNION ALL " +
          "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE Exist <> 0 AND AlmacenID = 102 " +
        ") " +
      "SELECT " +
        "COALESCE(dep.MasterID, ib.ArticuloID) AS MasterArticuloID, " +
        "SUM(CASE WHEN ib.AlmacenID IN (101, 102) THEN ib.Exist / COALESCE(dep.Factor, 1) ELSE 0 END) AS Stock101_102, " +
        "SUM(CASE WHEN ib.AlmacenID = 202 THEN ib.Exist / COALESCE(dep.Factor, 1) ELSE 0 END) AS Stock202, " +
        "SUM(CASE WHEN ib.AlmacenID = 203 THEN ib.Exist / COALESCE(dep.Factor, 1) ELSE 0 END) AS Stock203, " +
        "MAX(acc.CostoUltimo) AS CostoConsolidado " +
      "FROM InventarioBruto ib " +
      "INNER JOIN ArticuloCostosConsolidados acc ON ib.ArticuloID = acc.ArticuloID " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON ib.ArticuloID = art.ArticuloID " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON art.ArticuloID = dep.ArticuloID " +
      "WHERE art.Activo = 1 " +
        "AND (ib.ArticuloID IN (" + uniqueIds + ") OR dep.MasterID IN (" + uniqueIds + ")) " +
      "GROUP BY COALESCE(dep.MasterID, ib.ArticuloID)";

    const rows = ejecutarConsultaSQL_(q);
    const target = String(almacenTarget).trim();

    rows.forEach(function(row) {
      const id = cleanID_(row['MasterArticuloID']);
      const s101 = parseFloat(row['Stock101_102']) || 0;
      const s202 = parseFloat(row['Stock202']) || 0;
      const s203 = parseFloat(row['Stock203']) || 0;

      var finalStock = 0;
      if (target === '101' || target === '102') finalStock = s101;
      else if (target === '202') finalStock = s202;
      else if (target === '203') finalStock = s203;
      else finalStock = s101;

      res[id] = { stock: finalStock, costo: parseFloat(row['CostoConsolidado']) || 0 };
    });
    return res;
  } catch (e) {
    Logger.log("Error Stock WS: " + e.message);
    if (estricto) throw e;
    return {};
  }
}

/**
 * ============================================================================
 * #REGION 4: CIERRE Y ACTUALIZACIÓN (WRITE)
 * ============================================================================
 */

// Un conteo en uno de estos estados ya no admite cambios en sus renglones.
const CONTEO_ESTADOS_CERRADOS = ['Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Cancelado', 'Cancelado - No Cumplimiento',
                                 'Exportado ERP', 'Completado', 'Ajustado'];
const CONTEO_COLS_ENCABEZADO = 15;      // hasta ConteoPadreID: lo que se lee de la fila de un conteo
const CONTEO_COLS_RENGLON = 13;         // hasta Total_Convertido: lo que se lee de un renglón antes de escribirlo

function _conteoCerrado_(estado) {
  return CONTEO_ESTADOS_CERRADOS.indexOf(String(estado == null ? '' : estado).trim()) >= 0;
}

// La foto de las existencias que se guarda al imprimir (decisión de la dirección del 30/11/2026): se lee del SIC una sola
// vez, se escribe por partes y se marca completa al final. Mientras no esté completa, el conteo lleva la marca «a medias»
// (una propiedad del proyecto, con la hora en que empezó) y no se puede contar ni finalizar hasta reimprimirlo.
const CONTEO_FOTO_PARTE = 500;                    // renglones por parte
const CONTEO_FOTO_VIVA_MS = 6 * 60 * 1000;        // lo más que dura una llamada: una marca más vieja es de una foto que murió
const CONTEO_FOTO_A_MEDIAS = 'La hoja de este conteo quedó a medias al imprimir. Vuelve a imprimirla para poder contar.';
const CONTEO_FOTO_EN_CURSO = 'La hoja de este conteo se está imprimiendo en otra pantalla. Espera unos minutos y vuelve a intentar.';

function _conteoFotoLlave_(clave) { return 'FOTO_A_MEDIAS_' + clave; }

/**
 * ¿La foto de las existencias de este conteo quedó a medias? null si no; si sí, la hora (en milisegundos) en que empezó la
 * que no terminó, o 0 si se sabe que murió. Al completarse la foto, la marca se quita en el mismo candado que pasa el
 * conteo a «Conteo Iniciado»: un conteo en ese estado nunca la tiene.
 */
function _conteoFotoAMedias_(clave) {
  const v = PropertiesService.getScriptProperties().getProperty(_conteoFotoLlave_(clave));
  return (v === null || v === undefined) ? null : (Number(v) || 0);
}

/** Lo que llega de la pantalla como cantidad: un número, o undefined si no vino. null = vino otra cosa (no se guarda). */
function _conteoNumero_(x) {
  if (x === undefined) return undefined;
  if (typeof x === 'number') return isFinite(x) ? x : null;
  if (typeof x === 'string' && x.trim() !== '' && isFinite(Number(x))) return Number(x);
  return null;
}

/**
 * El encabezado de un conteo leyendo solo lo necesario: la columna de los números de conteo (para ubicarlo) y después su
 * fila. Devuelve null si no existe; si no, { fila, valores, estado, tipo, almacen, padre }.
 */
function _conteoEncabezado_(shH, conteoId) {
  const n = shH.getLastRow(), clave = cleanID_(conteoId);
  if (n < 2 || !clave) return null;
  const ids = shH.getRange(2, 1, n - 1, 1).getValues();
  let fila = 0;
  for (let i = 0; i < ids.length; i++) { if (cleanID_(ids[i][0]) === clave) { fila = i + 2; break; } }
  return fila ? _conteoFila_(shH, fila) : null;
}

/** La fila de un conteo, tal como está ahora mismo en la hoja (una lectura corta). */
function _conteoFila_(shH, fila) {
  const v = shH.getRange(fila, 1, 1, CONTEO_COLS_ENCABEZADO).getValues()[0];
  return { fila: fila, valores: v, clave: cleanID_(v[0]), estado: String(v[5] == null ? '' : v[5]).trim(), tipo: String(v[2] == null ? '' : v[2]).trim(),
           almacen: v[4], padre: String(v[14] == null ? '' : v[14]).trim() };
}

/**
 * Dentro del candado: los renglones `filas` (números de fila de la hoja) como están ahora mismo, hasta la columna
 * `columnas`. Devuelve { fila: valores }. Un conteo suele ir en renglones seguidos: los lee de una sola vez.
 */
function _renglonesAhora_(shD, filas, columnas) {
  const ahora = {};
  if (!filas.length) return ahora;
  const desde = Math.min.apply(null, filas), hasta = Math.max.apply(null, filas);
  if (hasta - desde + 1 <= 4 * filas.length + 50) {
    const bloque = shD.getRange(desde, 1, hasta - desde + 1, columnas).getValues();
    filas.forEach(f => { ahora[f] = bloque[f - desde]; });
  } else {
    filas.forEach(f => { ahora[f] = shD.getRange(f, 1, 1, columnas).getValues()[0]; });
  }
  return ahora;
}

/**
 * ¿Este conteo lo lleva el servicio de recepción (mini app)? Solo puede pasar con una recepción o con un recuento, que
 * sigue a su padre: un conteo cíclico o general sin padre nunca está en la cola de llegadas, y para ese no se lee nada.
 */
function _conteoBloqueoREC_(conteoId, enc) {
  if (!enc.padre && !/^recepci/i.test(enc.tipo) && !/^REC-/i.test(enc.clave)) return null;
  return turnosBloqueoREC_(conteoId);
}

/**
 * Lo que se recuerda de dónde está cada conteo y cada renglón (01/12/2026). Medido dentro del clon: de los 1,941 ms que
 * tardaba guardar un renglón, 454 se iban en ubicar el conteo (leer entera su columna de números) y 679 en ubicar el
 * renglón (leer dos columnas enteras de la hoja de renglones). La fila recordada NUNCA se usa a ciegas: se lee y se
 * comprueba que sigue siendo de ese conteo o de ese renglón. Si alguien borró filas más arriba y ya no cuadra, se busca
 * como siempre y se recuerda la nueva.
 */
const CONTEO_FILA_RECORDADA_S = 21600;      // 6 horas: lo más que deja la caché
const CONTEO_FILAS_RECORDADAS_MAX = 50;     // un guardado de más renglones (finalizar) los ubica como siempre, de una leída
const CONTEO_RENGLONES_RECORDADOS_MAX = 1000;   // de un conteo se recuerdan, como mucho, sus primeros mil renglones

/** El encabezado de un conteo, empezando por la fila donde estaba la última vez. null si no existe. */
function _conteoEncabezadoRapido_(shH, conteoId) {
  const clave = cleanID_(conteoId);
  if (!clave || clave.length > 100) return _conteoEncabezado_(shH, conteoId);
  const cache = CacheService.getScriptCache(), llave = 'wms_fh_' + clave;
  let fila = 0;
  try { fila = Number(cache.get(llave)) || 0; } catch (e) { fila = 0; }
  if (fila >= 2) {
    try { const recordado = _conteoFila_(shH, fila); if (recordado.clave === clave) return recordado; } catch (e) { /* esa fila ya no existe */ }
  }
  const enc = _conteoEncabezado_(shH, conteoId);
  if (enc) { try { cache.put(llave, String(enc.fila), CONTEO_FILA_RECORDADA_S); } catch (e) {} }
  return enc;
}

/**
 * En qué fila está cada renglón que se quiere guardar. Primero lo recordado, comprobado leyendo esas filas (su DetalleID y
 * su ConteoID); si algo no se recordaba o ya no cuadra, como siempre: las dos columnas de todos los renglones (y si un
 * identificador se repitiera, vale el último, como antes). Devuelve { lineas } o { error }.
 */
function _conteoUbicarRenglones_(shD, pedido, ids, claveConteo) {
  const cache = CacheService.getScriptCache();
  const recordable = ids.length <= CONTEO_FILAS_RECORDADAS_MAX && ids.every(id => id.length <= 100);
  const llaves = ids.map(id => 'wms_fd_' + id);
  if (recordable) {
    let recordado = {};
    try { recordado = cache.getAll(llaves) || {}; } catch (e) { recordado = {}; }
    const filas = ids.map((id, k) => Number(recordado[llaves[k]]) || 0);
    if (filas.every(f => f >= 2)) {
      let ahora = null;
      try { ahora = _renglonesAhora_(shD, filas, 2); } catch (e) { ahora = null; }
      if (ahora && ids.every((id, k) => { const v = ahora[filas[k]]; return !!v && String(v[0]).trim() === id && cleanID_(v[1]) === claveConteo; })) {
        return { lineas: ids.map((id, k) => { pedido[id].fila = filas[k]; return pedido[id]; }) };
      }
    }
  }
  const nD = shD.getLastRow();
  const ab = nD > 1 ? shD.getRange(2, 1, nD - 1, 2).getValues() : [];
  const filaDe = {};
  for (let i = 0; i < ab.length; i++) filaDe[String(ab[i][0]).trim()] = i + 2;
  const lineas = [];
  for (let k = 0; k < ids.length; k++) {
    const l = pedido[ids[k]];
    l.fila = filaDe[l.id];
    if (!l.fila) return { error: 'Un renglón ya no está en este conteo. Vuelve a abrir el conteo.' };
    if (cleanID_(ab[l.fila - 2][1]) !== claveConteo) return { error: 'Ese renglón no es de este conteo. Vuelve a abrir el conteo.' };
    lineas.push(l);
  }
  // Ya que se leyeron las dos columnas, se recuerdan de una vez todos los renglones de ESTE conteo: quien cuenta guarda
  // cada renglón una vez, y así solo el primer guardado del conteo paga esta lectura.
  if (recordable) {
    const recordar = {};
    let n = 0;
    for (let i = 0; i < ab.length && n < CONTEO_RENGLONES_RECORDADOS_MAX; i++) {
      if (cleanID_(ab[i][1]) !== claveConteo) continue;
      const id = String(ab[i][0]).trim();
      if (id && id.length <= 100) { recordar['wms_fd_' + id] = String(i + 2); n++; }
    }
    try { cache.putAll(recordar, CONTEO_FILA_RECORDADA_S); } catch (e) {}
  }
  return { lineas: lineas };
}

/**
 * Guardar renglones de un conteo (lo que más se llama en todo el WMS). Bloque E de la Fase 0, 30/11/2026:
 *
 * - Lee solo lo necesario: del encabezado, la columna de los números y la fila del conteo; de los renglones, las dos
 *   columnas que dicen cuál es cada uno y de qué conteo. Antes leía enteras las dos hojas (y otra vez el encabezado).
 * - El conteo tiene que existir y estar abierto, y cada renglón tiene que ser de ese conteo: si no, no se escribe nada.
 * - El candado, solo alrededor de la escritura y de su fila de auditoría. Dentro se vuelve a mirar el estado del conteo y
 *   el renglón, como están en ese instante.
 * - Solo se escribe (y se anota en WMS_Auditoria) lo que cambia de verdad.
 *
 * pasos (opcional) se llena con lo que tardó cada parte, en milisegundos. usuarioId es el de la sesión.
 */
function guardarAvanceConteo_(conteoId, updates, pasos, usuarioId) {
  let t0 = Date.now();
  const marca = (n) => { if (pasos) { const t = Date.now(); pasos[n] = t - t0; t0 = t; } };
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const enc = _conteoEncabezadoRapido_(shH, conteoId);
  marca('encabezado');                               // ubicar el conteo (por la fila recordada, comprobada) y leer su fila
  if (!enc) return { success: false, msg: 'Ese conteo no existe. Vuelve a Mis Tareas y ábrelo de nuevo.' };
  if (_conteoCerrado_(enc.estado)) return { success: false, cerrado: true, msg: "Tarea cerrada. No se pueden guardar cambios." };
  const bloqueoSrv = _conteoBloqueoREC_(conteoId, enc); if (bloqueoSrv) return { success: false, msg: bloqueoSrv, isBlocked: true };   // corte 2: REC de la mini app
  const noTuyo = _conteoRecuentoNoEsTuyo_(shH, enc, usuarioId); if (noTuyo) return { success: false, noEsTuyo: true, msg: noTuyo };   // 4.7: el recuento, otra persona
  // Con la foto de existencias a medias no se cuenta ni se finaliza (la marca solo puede estar si el conteo no ha
  // llegado a «Conteo Iniciado»: para los que ya están contando no se lee nada).
  const sinIniciar = enc.estado !== 'Conteo Iniciado';
  if (sinIniciar && _conteoFotoAMedias_(enc.clave) !== null) return { success: false, fotoAMedias: true, msg: CONTEO_FOTO_A_MEDIAS };
  marca('bloqueo');                                  // ¿es una recepción que lleva la mini app? ¿quedó la foto a medias?

  // Lo que manda la pantalla: por renglón, lo digitado y el total, que son números. Otra cosa no se escribe en la hoja
  // (un texto que empiece por «=» sería una fórmula). Si un renglón viene dos veces, vale lo último.
  const pedido = {};
  const lista = Array.isArray(updates) ? updates : [];
  for (let k = 0; k < lista.length; k++) {
    const u = lista[k];
    const id = (u && typeof u === 'object') ? String(u.detalleId == null ? '' : u.detalleId).trim() : '';
    if (!id) return { success: false, msg: 'Falta el renglón que se quiere guardar.' };
    const cantidad = _conteoNumero_(u.cantidad), total = _conteoNumero_(u.total);
    if (cantidad === null || total === null) return { success: false, msg: 'La cantidad tiene que ser un número.' };
    pedido[id] = { id: id, cantidad: cantidad, total: total };
  }
  const ids = Object.keys(pedido);
  if (!ids.length) return { success: true, cambios: 0 };

  // Ubicar los renglones: por la fila recordada de cada uno (comprobada) o, si no, por las dos columnas de todos.
  const shD = ss.getSheetByName(SHEET_DETALLE);
  const ubicados = _conteoUbicarRenglones_(shD, pedido, ids, enc.clave);
  if (ubicados.error) return { success: false, msg: ubicados.error };
  const lineas = ubicados.lineas;
  marca('ubicar');                                   // saber en qué fila está cada renglón

  const esperado = Date.now();
  const r = _conCandado_(function () {
    if (pasos) { pasos.candado = Date.now() - esperado; t0 = Date.now(); }     // lo que hubo que esperar a otro
    // Como están ahora mismo: el conteo (¿lo cerraron mientras tanto?) y cada renglón (el antes).
    const ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    if (_conteoCerrado_(ahora.estado)) return { success: false, cerrado: true, msg: "Tarea cerrada. No se pueden guardar cambios." };
    if (sinIniciar && ahora.estado !== 'Conteo Iniciado' && _conteoFotoAMedias_(enc.clave) !== null) return { success: false, fotoAMedias: true, msg: CONTEO_FOTO_A_MEDIAS };
    const renglones = _renglonesAhora_(shD, lineas.map(l => l.fila), CONTEO_COLS_RENGLON);
    const cambios = [];
    for (let k = 0; k < lineas.length; k++) {
      const l = lineas[k];
      const v = renglones[l.fila];
      if (String(v[0]).trim() !== l.id || cleanID_(v[1]) !== enc.clave) {
        return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
      }
      l.antesCantidad = v[9]; l.antesTotal = v[12];
    }
    marca('renglon');                                // dentro del candado: el estado del conteo y los renglones, como están ahora
    lineas.forEach(l => {
      const cambiaCantidad = l.cantidad !== undefined && !_mismoValor_(l.antesCantidad, l.cantidad);
      const cambiaTotal = l.total !== undefined && !_mismoValor_(l.antesTotal, l.total);
      if (cambiaCantidad) shD.getRange(l.fila, 10).setValue(l.cantidad);
      if (cambiaTotal) shD.getRange(l.fila, 13).setValue(l.total);
      // Una fila de auditoría por renglón que cambió: lo contado es el total; si solo cambió lo digitado, eso.
      if (cambiaTotal) cambios.push({ conteoId: enc.valores[0], detalleId: l.id, campo: 'Total_Convertido', antes: l.antesTotal, despues: l.total });
      else if (cambiaCantidad) cambios.push({ conteoId: enc.valores[0], detalleId: l.id, campo: 'Conteo_Unidades', antes: l.antesCantidad, despues: l.cantidad });
    });
    if (cambios.length) _auditar_(usuarioId, 'cantidad', cambios);
    // 4.7: un conteo por asignar (el recuento recién nacido) queda de quien guarda el primer cambio.
    if (cambios.length && !_conteoUsuario_(ahora.valores[6]) && _conteoUsuario_(usuarioId)) {
      shH.getRange(enc.fila, 7).setValue(_conteoUsuario_(usuarioId));
      _auditar_(usuarioId, 'asignacion', { conteoId: ahora.valores[0], campo: 'UsuarioAsignado', antes: '', despues: _conteoUsuario_(usuarioId),
                                           motivo: 'Lo tomó al empezar a contar' });
    }
    marca('escribir');                               // las celdas que cambiaron y su fila de auditoría
    return { success: true, cambios: cambios.length };
  });
  marca('asentar');                                  // el candado asienta lo escrito (una sola vez) y se suelta
  return r;
}

function agregarProductoExtraConteo_(conteoId, prod, usuarioId) {
  // Bloque E (decisión de la dirección del 30/11/2026): agregar un producto a un conteo es la décima acción auditada.
  // El renglón nuevo y su fila de auditoría van dentro del candado, y dentro se mira si el producto ya está: dos personas
  // que agregan el mismo a la vez no lo duplican.
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const enc = _conteoEncabezado_(shH, conteoId);
  if (!enc) return { success: false, msg: 'Ese conteo no existe. Vuelve a Mis Tareas y ábrelo de nuevo.' };
  const noTuyo = _conteoRecuentoNoEsTuyo_(shH, enc, usuarioId); if (noTuyo) return { success: false, noEsTuyo: true, msg: noTuyo };   // 4.7
  const abierto = (estado) => estado === 'Abierto' || estado === 'Alta';
  if (!abierto(enc.estado)) {
      return { success: false, msg: "No se pueden agregar items después de imprimir o cerrar." };
  }
  if (!prod || typeof prod !== 'object' || !String(prod.articuloId == null ? '' : prod.articuloId).trim()) {
      return { success: false, msg: 'Falta el producto que se quiere agregar.' };
  }

  const shD = ss.getSheetByName(SHEET_DETALLE);
  const targetId = String(prod.articuloId).trim();
  return _conCandado_(function () {
    const ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    if (!abierto(ahora.estado)) return { success: false, msg: "No se pueden agregar items después de imprimir o cerrar." };
    // ¿Ya está en la lista? Las dos columnas que lo dicen (el conteo y el artículo) de todos los renglones.
    const filas = shD.getLastRow();
    const bc = filas > 1 ? shD.getRange(2, 2, filas - 1, 2).getValues() : [];
    if (bc.some(r => cleanID_(r[0]) === enc.clave && String(r[1]).includes(targetId))) {
        return { success: false, msg: "El producto ya está en la lista." };
    }
    const detalleId = Utilities.getUuid();
    shD.appendRow([
      detalleId, ahora.valores[0], "'" + targetId, _auditoriaValor_(prod.descripcion), _auditoriaValor_(prod.umb || 'UNIDAD'),
      0, '', '', '', '', 0, 'Extra Manual', '', 1, 0, '[]'
    ]);
    _auditar_(usuarioId, 'agregar_producto', { conteoId: ahora.valores[0], detalleId: detalleId, campo: 'ArticuloID', antes: '', despues: targetId, motivo: 'Extra Manual' });
    return { success: true, msg: "Producto agregado." };
  });
}

function calcularDiferencias_(conteoId) {
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const shD = ss.getSheetByName(SHEET_DETALLE);
  const key = cleanID_(conteoId);
  
  const dataH = shH.getDataRange().getValues();
  const headerRow = dataH.find(r => cleanID_(r[0]) === key);
  const padreId = headerRow ? headerRow[14] : null; 
  
  const mapPrevDiff = {};
  if (padreId) {
    const dataPadre = shD.getDataRange().getValues().filter(r => cleanID_(r[1]) === cleanID_(padreId));
    dataPadre.forEach(r => { mapPrevDiff[cleanID_(r[2])] = parseFloat(r[14]) || 0; });
  }

  const data = shD.getDataRange().getValues();
  const diffs = [];
  let hayDiff = false;
  
  for (let i = 1; i < data.length; i++) {
    if (cleanID_(data[i][1]) === key) {
      const artId = String(data[i][2]).replace(/'/g,'');
      const artIdKey = cleanID_(artId);
      
      const teorico = parseFloat(data[i][6]) || 0;
      const fisico = parseFloat(data[i][12]) || 0;
      const costo = parseFloat(data[i][7]) || 0;
      const diff = fisico - teorico;
      
      shD.getRange(i+1, 15).setValue(diff);
      const tiene = Math.abs(diff) > 0.001;
      if(tiene) hayDiff = true;

      diffs.push({
        articuloId: artId, 
        descripcion: data[i][3], 
        umb: data[i][4],
        teorico: teorico, 
        fisico: fisico, 
        diferencia: diff, 
        diferenciaAnterior: mapPrevDiff[artIdKey],
        costoUnitario: costo, 
        impactoFinanciero: diff * costo, 
        tieneDiferencia: tiene
      });
    }
  }
  diffs.sort((a,b) => Math.abs(b.impactoFinanciero) - Math.abs(a.impactoFinanciero));
  return { hayDiferencias: hayDiff, items: diffs, esPrimerConteo: !padreId };
}

function guardarYFinalizar_(conteoId, updates, cierreData, uid) {
  const saveRes = guardarAvanceConteo_(conteoId, updates, null, uid);
  if (!saveRes.success) return saveRes;

  const diffRes = calcularDiferencias_(conteoId);
  const shH = getWmsSheet_().getSheetByName(SHEET_HEADER);
  const enc = _conteoEncabezado_(shH, conteoId);

  if (diffRes.hayDiferencias) {
    // Incluir el contador de reenvíos actual para que el modal lo muestre
    const numReenvios = enc ? (parseInt(enc.valores[11]) || 0) : 0;
    return {
      success: true, status: 'DIFERENCIA',
      items: diffRes.items, esPrimerConteo: diffRes.esPrimerConteo,
      numReenvios: numReenvios,
      msg: "Diferencias encontradas."
    };
  }

  if (!enc) return { success: false, msg: 'Error al finalizar' };
  // Bloque E (30/11/2026): el cambio de estado y su fila de auditoría, dentro del candado; el correo, fuera.
  let almacen = enc.almacen;
  const r = _conCandado_(function () {
    const ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    if (_conteoCerrado_(ahora.estado)) return { success: false, cerrado: true, msg: "Tarea cerrada. No se pueden guardar cambios." };
    shH.getRange(enc.fila, 6).setValue('Finalizado');
    shH.getRange(enc.fila, 9).setValue(new Date());
    almacen = ahora.almacen;
    _auditar_(uid, 'finalizar', { conteoId: ahora.valores[0], campo: 'Estado', antes: ahora.valores[5], despues: 'Finalizado' });
    return { success: true, status: 'OK', msg: 'Conteo Finalizado' };
  });
  if (r.success) notificarCierreConteo_(conteoId, almacen, true);
  return r;
}

/**
 * Reenviar a Recuento — máximo 3 veces.
 * Col 12 (index 11) = contador de reenvíos.
 * Al alcanzar el límite obliga a usar cerrarConAjuste().
 */
function cerrarConRecuento_(conteoId, motivo, uid, itemsParaRecuento) {
  const bloqueoSrv = turnosBloqueoREC_(conteoId); if (bloqueoSrv) return { success: false, msg: bloqueoSrv, isBlocked: true };   // corte 2: REC de la mini app
  const MAX_REENVIOS = 3;
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const enc = _conteoEncabezado_(shH, conteoId);

  if (!enc) return { success: false, msg: "Tarea no encontrada." };

  // Bloque E (30/11/2026): el contador, el estado, la nota y su fila de auditoría, dentro del candado. El contador se
  // lee ahí dentro: dos reenvíos a la vez no cuentan como uno. Crear el recuento (que consulta el SIC) y el correo, fuera.
  let nuevoContador = 0, suc = enc.almacen;
  const r = _conCandado_(function () {
    const ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    // -- Leer y validar contador de reenvíos (col 12, índice 11) --
    const numReenvios = parseInt(ahora.valores[11]) || 0;
    if (numReenvios >= MAX_REENVIOS) {
      return {
        success: false,
        limitAlcanzado: true,
        reenvios: numReenvios,
        msg: `Este conteo ya fue reenviado a recuento ${numReenvios} veces (límite: ${MAX_REENVIOS}). ` +
             `Debe proceder con "Cerrar con Ajuste" para registrar las diferencias.`
      };
    }
    nuevoContador = numReenvios + 1;
    // -- Actualizar estado, nota y contador --
    shH.getRange(enc.fila, 6).setValue('Cerrado');
    shH.getRange(enc.fila, 10).setValue(`Reenvío ${nuevoContador}/${MAX_REENVIOS}: ${motivo}`);
    shH.getRange(enc.fila, 12).setValue(nuevoContador);  // contador en col 12
    suc = ahora.almacen;
    _auditar_(uid, 'recuento', { conteoId: ahora.valores[0], campo: 'Estado', antes: ahora.valores[5], despues: 'Cerrado',
                                 motivo: `Reenvío ${nuevoContador}/${MAX_REENVIOS}: ${motivo}` });
    return { success: true };
  });
  if (!r.success) return r;

  crearTareaRecuentoInterno_(conteoId, itemsParaRecuento, uid, suc);

  try {
    notificarCierreConteo_(conteoId, suc, false);
  } catch(e) { Logger.log("Error notificación recuento: " + e.message); }

  return {
    success: true,
    reenvios: nuevoContador,
    restantes: MAX_REENVIOS - nuevoContador,
    porAsignar: true,
    msg: `Recuento ${nuevoContador}/${MAX_REENVIOS} generado, por asignar. ` +
         (nuevoContador === MAX_REENVIOS
           ? '⚠️ Esta fue la última oportunidad de recuento. El próximo cierre debe ser con Ajuste.'
           : `Reenvíos restantes: ${MAX_REENVIOS - nuevoContador}.`)
  };
}

function cerrarConAjuste_(conteoId, motivo, uid) {
  const bloqueoSrv = turnosBloqueoREC_(conteoId); if (bloqueoSrv) return { success: false, msg: bloqueoSrv, isBlocked: true };   // corte 2: REC de la mini app
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const enc = _conteoEncabezado_(shH, conteoId);
  if (!enc) return { success: false, msg: "Error al cerrar tarea." };

  // Bloque E (30/11/2026): el estado, el motivo y su fila de auditoría, dentro del candado; el correo, fuera.
  let almacen = enc.almacen;
  const r = _conCandado_(function () {
    const ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    shH.getRange(enc.fila, 6).setValue('Cerrado con Ajuste');
    shH.getRange(enc.fila, 10).setValue(_auditoriaValor_(motivo));       // lo que escribe una persona entra como texto, nunca como fórmula
    almacen = ahora.almacen;
    _auditar_(uid, 'ajuste', { conteoId: ahora.valores[0], campo: 'Estado', antes: ahora.valores[5], despues: 'Cerrado con Ajuste', motivo: motivo });
    return { success: true, msg: "Ajuste registrado y reporte enviado." };
  });
  if (!r.success) return r;

  try {
      notificarCierreConteo_(conteoId, almacen, true);
  } catch(e) { Logger.log("Error notificación ajuste: " + e.message); }
  return r;
}

var REF_SIC_DESDE_EL_MANDO = 'Este conteo se ajusta desde el Centro de mando, con sus firmas.';
function guardarReferenciaSIC_(conteoId, referenciaSic, usuarioId) {
  const bloqueoSrv = turnosBloqueoREC_(conteoId); if (bloqueoSrv) return { success: false, msg: bloqueoSrv, isBlocked: true };   // corte 2: REC de la mini app
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const enc = _conteoEncabezado_(shH, conteoId);
  if (!enc) return { success: false, msg: "Error: Tarea no encontrada." };

  // Bloque E (30/11/2026): la referencia y su fila de auditoría, dentro del candado. Si es la misma, no se escribe ni se anota.
  // M2, pieza 4.6 (09/12/2026, quien opera: 2a): la de un conteo «Cerrado con Ajuste» entra solo desde su caso del Centro de
  // mando, con sus firmas (el WMS la copia cuando el cierre acepta «Ajustado en el SIC»: _mandoCopiarReferencia_).
  return _conCandado_(function () {
    const ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    if (ahora.estado === 'Cerrado con Ajuste') return { success: false, msg: REF_SIC_DESDE_EL_MANDO };
    if (!_mismoValor_(ahora.valores[10], referenciaSic)) {
      shH.getRange(enc.fila, 11).setValue(_auditoriaValor_(referenciaSic));    // entra como texto, nunca como fórmula
      _auditar_(usuarioId, 'referencia_sic', { conteoId: ahora.valores[0], campo: 'ReferenciaERP_Cierre', antes: ahora.valores[10], despues: referenciaSic });
    }
    return { success: true, msg: "Referencia SIC guardada correctamente." };
  });
}

/**
 * ============================================================================
 * CANCELAR CONTEO — EXCLUSIVO USUARIO ID 1
 * ============================================================================
 * Permite cancelar cualquier conteo independientemente de su estado.
 * Solo el usuario con ID "1" tiene este permiso.
 */
function cancelarConteo_(conteoId, motivo, uid) {
  const bloqueoSrv = turnosBloqueoREC_(conteoId); if (bloqueoSrv) return { success: false, msg: bloqueoSrv, isBlocked: true };   // corte 2: REC de la mini app
  if (String(uid).trim() !== '1') {
    return { success: false, msg: "No autorizado. Solo el administrador principal puede cancelar conteos." };
  }

  const ss = getWmsSheet_();
  const shH = ss.getSheetByName(SHEET_HEADER);
  const enc = _conteoEncabezado_(shH, conteoId);

  if (!enc) {
    return { success: false, msg: "Tarea no encontrada." };
  }

  // Bloque E (30/11/2026): el estado, la fecha, la nota y su fila de auditoría, dentro del candado. El estado previo es
  // el que tiene el conteo en ese instante.
  const r = _conCandado_(function () {
    const ahora = _conteoFila_(shH, enc.fila);
    if (ahora.clave !== enc.clave) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
    const estadoAnterior = String(ahora.valores[5]);
    const ts = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "yyyy-MM-dd HH:mm:ss");

    shH.getRange(enc.fila, 6).setValue('Cancelado');
    shH.getRange(enc.fila, 9).setValue(new Date());
    shH.getRange(enc.fila, 10).setValue('CANCELADO [' + ts + ']: ' + (motivo || 'Sin motivo') + ' (Estado previo: ' + estadoAnterior + ')');
    _auditar_(uid, 'cancelar', { conteoId: ahora.valores[0], campo: 'Estado', antes: ahora.valores[5], despues: 'Cancelado', motivo: motivo || 'Sin motivo' });
    PropertiesService.getScriptProperties().deleteProperty(_conteoFotoLlave_(enc.clave));      // si tenía la foto a medias, ya no importa
    return { success: true, msg: "Conteo " + conteoId + " cancelado exitosamente." };
  });
  if (r.success) Logger.log('⚠️ Conteo ' + conteoId + ' CANCELADO por UID=' + uid + '. Motivo: ' + motivo);
  return r;
}

// 4.7 (09/12/2026, quien opera): el recuento nace por asignar, sin persona. uid se queda en la firma (lo pasa quien la
// llama) pero ya no se usa: antes la tarea quedaba de quien la pedía, y 527 de 607 recuentos los hizo quien contó.
function crearTareaRecuentoInterno_(padreId, itemsDiff, uid, suc) {
  const items = itemsDiff.map(i => ({ articuloId: i.articuloId, descripcion: i.descripcion, cantidadEsperada: 0, ordenes: [] }));
  crearTareaConteo_('Recuento', `Recuento de ${padreId}`, items, suc, '', padreId);
}

function crearTareaInventarioGeneral_(almacen, descripcion, usuarioId) {
  const config = getDbConfig_();
  try {
    const almacenSafe = parseInt(almacen) || 0;

    const q =
      "SELECT DISTINCT a.ArticuloID, a.Nombre, m.Nombre as UMB " +
      "FROM " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvMedidas m WITH (NOLOCK) ON a.MedidaID = m.MedidaID " +
      "INNER JOIN " + config.dbDpe + ".dbo.TinvArticulosAlmacenes st WITH (NOLOCK) ON a.ArticuloID = st.ArticuloID " +
      "WHERE a.Activo = 1 AND st.AlmacenID = " + almacenSafe + " " +
      "ORDER BY a.Nombre";

    const rows = ejecutarConsultaSQL_(q);
    const items = rows.map(function(row) {
      return {
        articuloId: String(row['ArticuloID'] || '').trim(),
        descripcion: row['Nombre'] || '',
        umb: row['UMB'] || 'UNIDAD',
        cantidadEsperada: 0
      };
    });

    if (items.length === 0) return { success: false, msg: "No se encontraron productos en este almacén." };

    const resultado = crearTareaConteo_('Inventario General', descripcion, items, almacen, usuarioId);
    return resultado;

  } catch (e) {
    Logger.log("Error Inventario General: " + e.message);
    return { success: false, msg: e.message };
  }
}

function getEstadoLogistico_(conteoId) {
  const ss = getWmsSheet_();
  const sh = ss.getSheetByName('WMS_Conteos_Header');
  const data = sh.getDataRange().getValues();
  const row = data.find(r => String(r[0]).trim() === String(conteoId).trim());
  
  if (row && row.length > 16) {
    return row[16]; 
  }
  return '';
}

/**
 * ============================================================================
 * PRUEBA UNITARIA: Controller_Inventario
 * ============================================================================
 */
function TEST_Controller_Inventario_() {
  Logger.log("=== INICIANDO PRUEBA DE CONTROLLER_INVENTARIO ===");
  try {
    Logger.log("Probando getDependientesDeMasters_ (Buscando factores de conversión)...");
    const testIds = ["002026010004", "002001010016"]; // Ajusta con IDs reales de tu BD
    const dependientes = getDependientesDeMasters_(testIds);
    Logger.log("✅ Dependencias obtenidas. Resultado de las llaves: " + Object.keys(dependientes).join(", "));
    
    Logger.log("Probando getStocksBatch_ (Destino: 101)...");
    const stocks = getStocksBatch_(testIds, "101");
    Logger.log("✅ Stocks obtenidos exitosamente.");
    if(Object.keys(stocks).length > 0) {
      const sampleKey = Object.keys(stocks)[0];
      Logger.log("📦 Muestra de Stock para " + sampleKey + ": " + JSON.stringify(stocks[sampleKey]));
    }

    Logger.log("=== PRUEBA FINALIZADA CON ÉXITO ===");
  } catch (error) {
    Logger.log("❌ ERROR DURANTE LA PRUEBA:");
    Logger.log(error.message);
  }
}