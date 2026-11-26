/**
 * ============================================================================
 * TURNOS_LOGICA.JS — Reglas de los turnos de llegada, sin Google
 * ============================================================================
 * Etapa 2, corte 1 (planificacion/etapa-02/plan.md).
 *
 * Todo lo que se puede decidir sin tocar hojas, Drive ni el SIC vive aquí,
 * como funciones puras: validaciones del turno, horario de recogida, estados,
 * lo pendiente de una OC, el armado de la REC, la clave de duplicado, la
 * consulta de OC y el mapeo fila ↔ objeto. Controller_Turnos.js las usa en el
 * WMS y pruebas_wms/*.test.js las prueba con Node (`node --test`).
 *
 * Las validaciones son las mismas del servicio (turnos/validar.py): las dos se
 * prueban contra turnos/casos_validacion.json.
 *
 * El bloque final exporta a Node solo si existe `module`; Apps Script lo ignora.
 */

var TURNOS_ESTADOS = {
  ESPERA: 'En espera', ATENCION: 'En atención', ATENDIDO: 'Atendido',
  RECHAZADO: 'Rechazado sin OC', CANCELADO: 'Cancelado'
};
var TURNOS_MOTIVOS = { NO_TIENE: 'No tiene placa', NO_SE_VE: 'No se ve la placa', OTRO: 'Otro' };
var TURNOS_ALMACENES = ['101', '202', '203'];
var TURNOS_COLUMNAS = [
  'TurnoID', 'ServicioID', 'Origen', 'Puerta', 'Almacen', 'NumeroTurno', 'FechaTurno', 'HoraLlegada',
  'Chofer', 'Placa', 'PlacaMotivo', 'PlacaMotivoTexto', 'FacturaProveedor', 'Fotos', 'Estado',
  'Base', 'ProveedorID', 'ProveedorNombre', 'ProveedorRNC', 'OC_JSON', 'Productos_JSON', 'ConteoID',
  'AtendidoPor', 'AtencionInicio', 'AtencionFin', 'MotivoCierre', 'ClaveDuplicado', 'RecogidoEn', 'Actualizado',
  // Corte 1.1 (15/10/2026). Van al final: _turnosHoja_() agrega a la pestaña los encabezados que falten.
  'ProveedorChofer', 'EmpresaTexto', 'HoraEstimada', 'FueraDeHorario', 'HoraSalida', 'SalidaOrigen', 'CanceladoPor',
  // Corte 2 (19/10/2026): dónde se atendió el turno: 'Servicio' (la mini app) o vacío (esta cola). Su REC es de solo lectura aquí.
  'AtendidoEn'
];
// Columnas de texto que Sheets convertiría en número o fecha si no se les pone el apóstrofo.
var TURNOS_COLS_TEXTO = { Placa: 1, FacturaProveedor: 1, NumeroTurno: 1, FechaTurno: 1, ProveedorRNC: 1, Puerta: 1, Almacen: 1, ProveedorChofer: 1 };
// Lo que el servicio entiende por estado de la cola (su `estado_cola`), según el Estado de la pestaña.
var TURNOS_ESTADO_CODIGO = { 'En espera': 'espera', 'En atención': 'atencion', 'Atendido': 'atendido', 'Rechazado sin OC': 'rechazado', 'Cancelado': 'cancelado' };
var TURNOS_MOTIVO_ME_VOY = 'Se fue sin ser atendido', TURNOS_MOTIVO_FUERA_HORARIO = 'Fuera de horario';
var TURNOS_ESPERADAS_DIAS = 30;      // OC abiertas de estos días van al servicio con sus productos (llegadas probables, D14)
var TURNOS_COMENTARIO_NO_ESPERADO = 'No esperado – pendiente de autorización de Compras';

// ── Validaciones (mismas reglas que turnos/validar.py) ─────────────────────
// 14/10/2026: el NCF ya no se pide. El documento (número) de la factura es obligatorio.
function turnosNormalizarFactura_(v) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().toUpperCase(); }

/**
 * Para comparar facturas (D11, 15/10/2026): mayúsculas, solo letras y números, y sin ceros a la
 * izquierda del número completo. «6231-2333», «6231 2333» y «06231-2333» son la misma; los ceros
 * internos se quedan («A31-006168» → «A31006168»).
 */
function turnosClaveFactura_(v) { return turnosNormalizarFactura_(v).replace(/[^A-Z0-9]/g, '').replace(/^0+/, ''); }

function turnosNormalizarPlaca_(v) { return String(v == null ? '' : v).replace(/[\s.\-]+/g, '').toUpperCase(); }

/** El motivo como texto de la lista; '' si no hay; null si no está en la lista. */
function turnosMotivoPlaca_(v) {
  var s = String(v == null ? '' : v).trim();
  if (!s) return '';
  if (TURNOS_MOTIVOS[s.toUpperCase()]) return TURNOS_MOTIVOS[s.toUpperCase()];
  for (var k in TURNOS_MOTIVOS) if (TURNOS_MOTIVOS[k].toLowerCase() === s.toLowerCase()) return TURNOS_MOTIVOS[k];
  return null;
}

function turnosValidarPlaca_(placa, motivo, texto) {
  var p = turnosNormalizarPlaca_(placa), m = turnosMotivoPlaca_(motivo);
  var t = String(texto == null ? '' : texto).replace(/\s+/g, ' ').trim();
  var err = {};
  if (m === null) { err.placa_motivo = 'El motivo no está en la lista.'; m = ''; }
  if (p && m) err.placa = 'Escriba la placa o elija un motivo, no las dos cosas.';
  else if (!p && !m) err.placa = 'Falta la placa. Si no la tiene o no se ve, elija el motivo.';
  else if (p) {
    if (!/\d/.test(p)) err.placa = 'Eso no parece una placa. Si no la tiene o no se ve, elija el motivo.';
    else if (!/^[A-Z0-9]{3,10}$/.test(p)) err.placa = 'La placa solo lleva letras y números (de 3 a 10).';
  }
  if (m === 'Otro') {
    if (t.length < 3) err.placa_motivo_texto = 'Explique el motivo (al menos 3 letras).';
    else if (t.length > 80) err.placa_motivo_texto = 'El motivo es muy largo (máximo 80).';
  } else { t = ''; }
  return { placa: m ? '' : p, motivo: m, motivoTexto: t, errores: err };
}

function turnosValidarChofer_(v) {
  var n = String(v == null ? '' : v).replace(/\s+/g, ' ').trim();
  if (n.length < 3 || !/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/.test(n)) return { valor: n, error: 'Escriba el nombre del chofer.' };
  if (n.length > 80) return { valor: n, error: 'El nombre es muy largo (máximo 80).' };
  return { valor: n, error: null };
}

function turnosValidarFactura_(v) {
  var f = turnosNormalizarFactura_(v);
  if (!f) return { valor: '', error: 'Falta el número (documento) de la factura.' };
  if (!/^[A-Z0-9][A-Z0-9 .\/_-]{0,39}$/.test(f)) return { valor: f, error: 'El documento de la factura solo lleva letras, números, espacios, puntos, barras y guiones (máximo 40).' };
  // D12 (15/10/2026): sin un número no es un documento («NO TIENE», «CONDUCE», «PRUEBA» aparecían en las REC).
  if (!/\d/.test(f)) return { valor: f, error: 'Escriba el número de la factura: tiene que llevar al menos un dígito.' };
  if (!turnosClaveFactura_(f)) return { valor: f, error: 'El documento de la factura no puede ser solo ceros.' };
  return { valor: f, error: null };
}

/** El turno que registra el encargado (sin QR): mismas reglas que el formulario del chofer. */
function turnosValidarRegistro_(d) {
  d = d || {};
  var err = {}, c = turnosValidarChofer_(d.chofer), f = turnosValidarFactura_(d.factura);
  var p = turnosValidarPlaca_(d.placa, d.placaMotivo, d.placaMotivoTexto);
  if (c.error) err.chofer = c.error;
  if (f.error) err.factura = f.error;
  for (var k in p.errores) err[k] = p.errores[k];
  return { datos: { chofer: c.valor, factura: f.valor, placa: p.placa, placaMotivo: p.motivo, placaMotivoTexto: p.motivoTexto }, errores: err };
}

// ── Horario de recogida ─────────────────────────────────────────────────────
var _TURNOS_DIAS = { D: 0, L: 1, M: 2, X: 3, J: 4, V: 5, S: 6 };

/** «L-V 07:00-19:00» o varios tramos con «;»: «L-V 07:00-19:00; S 08:00-12:00». */
function turnosParsearHorario_(horario) {
  var tramos = String(horario || '').split(';').map(function (s) { return s.trim(); }).filter(String);
  if (!tramos.length) throw new Error('Horario vacío.');
  return tramos.map(function (t) {
    var m = /^([DLMXJVS](?:\s*[-,]\s*[DLMXJVS])*)\s+(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})$/i.exec(t);
    if (!m) throw new Error('Horario no válido: «' + t + '». Ejemplo: L-V 07:00-19:00');
    var dias = {}, partes = m[1].toUpperCase().replace(/\s+/g, '').split(',');
    partes.forEach(function (p) {
      if (p.indexOf('-') > 0) {
        var a = _TURNOS_DIAS[p[0]], b = _TURNOS_DIAS[p[2]];
        for (var i = a; ; i = (i + 1) % 7) { dias[i] = true; if (i === b) break; }
      } else { dias[_TURNOS_DIAS[p]] = true; }
    });
    var desde = Number(m[2]) * 60 + Number(m[3]), hasta = Number(m[4]) * 60 + Number(m[5]);
    if (desde >= hasta || hasta > 24 * 60) throw new Error('Horario no válido: «' + t + '».');
    return { dias: dias, desde: desde, hasta: hasta };
  });
}

/** diaSemana: 0 = domingo … 6 = sábado. hhmm: '07:30'. */
function turnosEnHorario_(horario, diaSemana, hhmm) {
  var m = /^(\d{1,2}):(\d{2})/.exec(String(hhmm || ''));
  if (!m) return false;
  var min = Number(m[1]) * 60 + Number(m[2]);
  return turnosParsearHorario_(horario).some(function (t) { return t.dias[diaSemana] && min >= t.desde && min < t.hasta; });
}

// ── Estados ─────────────────────────────────────────────────────────────────
/**
 * ¿Se puede? ctx: {usuarioId, atendidoPor, esAdmin, recCancelada}.
 * Devuelve {ok, nuevo, error}. Ver la tabla de la sección 5.4 del plan.
 */
function turnosTransicion_(estado, accion, ctx) {
  ctx = ctx || {};
  var E = TURNOS_ESTADOS, mio = String(ctx.atendidoPor || '') === String(ctx.usuarioId || '');
  var no = function (msg) { return { ok: false, nuevo: estado, error: msg }; };
  var si = function (nuevo) { return { ok: true, nuevo: nuevo, error: null }; };
  switch (accion) {
    case 'atender':
      if (estado === E.ESPERA) return si(E.ATENCION);
      if (estado === E.ATENCION && mio) return si(E.ATENCION);       // volver a abrir el propio
      return no(estado === E.ATENCION ? 'Otro usuario está atendiendo este turno.' : 'El turno ya no está en espera (' + estado + ').');
    case 'soltar':
      if (estado !== E.ATENCION) return no('El turno no está en atención.');
      return (mio || ctx.esAdmin) ? si(E.ESPERA) : no('Solo quien lo atiende, o un ADMIN, puede soltarlo.');
    case 'salida':                 // «Camión salió»: no cambia el estado; solo con el turno atendido y sin salida
      if (estado !== E.ATENDIDO) return no('La salida se registra cuando el turno ya está atendido (está ' + estado + ').');
      if (ctx.horaSalida) return no('Este turno ya tiene hora de salida.');
      return si(E.ATENDIDO);
    case 'crearREC':
    case 'rechazar':
      if (estado !== E.ATENCION) return no('Primero hay que tomar el turno con «Atender».');
      if (!mio) return no('Este turno lo está atendiendo otro usuario.');
      return si(accion === 'crearREC' ? E.ATENDIDO : E.RECHAZADO);
    case 'cancelar':
      if (estado === E.ESPERA) return si(E.CANCELADO);
      if (estado === E.ATENCION) return (mio || ctx.esAdmin) ? si(E.CANCELADO) : no('Este turno lo está atendiendo otro usuario.');
      if (estado === E.ATENDIDO) {
        if (!ctx.esAdmin) return no('Un turno atendido solo lo cancela un ADMIN.');
        return ctx.recCancelada ? si(E.CANCELADO) : no('Primero hay que cancelar su REC.');
      }
      return no('El turno ya está cerrado (' + estado + ').');
    default:
      return no('Acción desconocida: ' + accion);
  }
}

// ── Duplicados, referencia, transporte ──────────────────────────────────────
/** RNC|FACTURA (solo letras y números); sin RNC, DPE:<ProveedorID>|FACTURA. */
function turnosClaveDuplicado_(rnc, proveedorId, factura) {
  var r = String(rnc == null ? '' : rnc).replace(/\D/g, '');
  return (r ? r : 'DPE:' + String(proveedorId == null ? '' : proveedorId).trim()) + '|' + turnosClaveFactura_(factura);
}

/**
 * La referencia de siempre, «REC - <nombre> - dd/MM», que el cierre parte por « - »
 * (cargar.py:1258-1259). Un « - » dentro del nombre se cambia por « – » para no partirlo mal.
 */
function turnosReferenciaREC_(nombre, ddmm) {
  return 'REC - ' + String(nombre || '').trim().replace(/ - /g, ' – ') + ' - ' + ddmm;
}

/** Transporte_Datos de una REC de turno. El cierre lee placa, chofer, docs y fotos; lo demás lo ignora. */
function turnosTransporteDatos_(t, llegadaTexto) {
  var fotos = (t.fotos || []).map(function (f) { return f.url; }).filter(String);
  return JSON.stringify({
    placa: t.placa || '', chofer: t.chofer || '',
    docs: [t.factura].filter(function (x) { return !!x; }),
    fotos: fotos, turno: t.turnoId, llegada: llegadaTexto || '', placa_motivo: t.placaMotivo || ''
  });
}

function turnosEsperaMinutos_(llegadaMs, ahoraMs) {
  if (!llegadaMs) return null;
  return Math.max(0, Math.floor((ahoraMs - llegadaMs) / 60000));
}

// ── Lo pendiente de las OC ──────────────────────────────────────────────────
function _turnosNum_(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
function _turnosR4_(v) { return Math.round(v * 10000) / 10000; }

/**
 * Lo pendiente por OC y master, en unidades del master.
 *
 * lineasOC: filas de la consulta (turnosSqlOCs_), una por OC y artículo:
 *   {orden, fecha, referencia, articuloId, masterId, factor, descripcion, masterNombre, umb,
 *    cantidad, oferta, recCantidad, recOferta}
 * Pendiente del SIC (regla D9, como R04) = ((cantidad + oferta) − (recCantidad + recOferta)) × factor.
 *
 * recs: REC del almacén, de Header + Detalle:
 *   {conteoId, estado, entradaERP (bool), estadoLogistica, lineas: [{masterId, esperado, recibido, ordenes: [{orden, cantidad?}]}]}
 * Se descuenta lo que está en REC no canceladas y sin entrada en el SIC (sin EntradaERP_Datos ni
 * «Exportado ERP»): lo recibido de Logística si existe, si no lo esperado. Si la REC guardó la cantidad
 * por OC ({orden, cantidad}), esa es el tope; si no, se reparte de la OC más vieja a la más nueva.
 *
 * Devuelve una fila por OC y master: {orden, fecha, referencia, masterId, descripcion, umb, articulos,
 * pendienteSIC, reservado, pendiente, recs}.
 */
function turnosCalcularPendiente_(lineasOC, recs) {
  var porClave = {}, orden = [];
  (lineasOC || []).forEach(function (l) {
    var master = String(l.masterId || l.articuloId).replace(/'/g, '').trim();
    var k = String(l.orden) + '|' + master;
    var pend = (_turnosNum_(l.cantidad) + _turnosNum_(l.oferta)) - (_turnosNum_(l.recCantidad) + _turnosNum_(l.recOferta));
    if (!porClave[k]) {
      porClave[k] = { orden: String(l.orden), fecha: String(l.fecha || ''), referencia: l.referencia || '', masterId: master,
                      descripcion: l.masterNombre || l.descripcion || '', umb: l.umb || '', articulos: [],
                      pendienteSIC: 0, reservado: 0, pendiente: 0, recs: [] };
      orden.push(k);
    }
    porClave[k].pendienteSIC += Math.max(0, pend) * (_turnosNum_(l.factor) || 1);
    if (porClave[k].articulos.indexOf(String(l.articuloId)) < 0) porClave[k].articulos.push(String(l.articuloId));
  });
  var resto = {};
  orden.forEach(function (k) { resto[k] = porClave[k].pendienteSIC; });

  (recs || []).slice().sort(function (a, b) { return String(a.conteoId).localeCompare(String(b.conteoId)); })
    .forEach(function (rec) {
      if (/^Cancelado/.test(String(rec.estado || ''))) return;
      if (rec.entradaERP || String(rec.estadoLogistica || '').trim() === 'Exportado ERP') return;
      (rec.lineas || []).forEach(function (ln) {
        var master = String(ln.masterId).replace(/'/g, '').trim();
        var recibido = (ln.recibido === null || ln.recibido === undefined || ln.recibido === '') ? null : _turnosNum_(ln.recibido);
        var queda = recibido !== null ? recibido : _turnosNum_(ln.esperado);
        var ocs = (ln.ordenes || []).map(function (o) { return { orden: String(o.orden), cantidad: (o.cantidad === undefined || o.cantidad === null || o.cantidad === '') ? null : _turnosNum_(o.cantidad) }; })
          .filter(function (o) { return porClave[o.orden + '|' + master]; })
          .sort(function (a, b) { return porClave[a.orden + '|' + master].fecha.localeCompare(porClave[b.orden + '|' + master].fecha) || a.orden.localeCompare(b.orden); });
        ocs.forEach(function (o) {
          if (queda <= 0) return;
          var k = o.orden + '|' + master;
          var tope = o.cantidad !== null ? o.cantidad : resto[k];
          var toma = Math.max(0, Math.min(queda, tope, resto[k]));
          if (toma > 0) {
            porClave[k].reservado += toma;
            resto[k] -= toma;
            queda -= toma;
            if (porClave[k].recs.indexOf(rec.conteoId) < 0) porClave[k].recs.push(rec.conteoId);
          }
        });
      });
    });

  return orden.map(function (k) {
    var f = porClave[k];
    f.pendienteSIC = _turnosR4_(f.pendienteSIC);
    f.reservado = _turnosR4_(f.reservado);
    f.pendiente = _turnosR4_(Math.max(0, f.pendienteSIC - f.reservado));
    return f;
  });
}

/** 'yyyy-MM-dd' menos `meses` meses de calendario (el 31/03 menos 1 mes es el 28 o 29/02). */
function turnosRestarMeses_(hoyISO, meses) {
  var a = Number(String(hoyISO).substring(0, 4)), m = Number(String(hoyISO).substring(5, 7)) - 1, d = Number(String(hoyISO).substring(8, 10));
  var total = a * 12 + m - (Number(meses) || 0), ya = Math.floor(total / 12), ym = total - ya * 12;
  var ultimo = new Date(Date.UTC(ya, ym + 1, 0)).getUTCDate();
  var p2 = function (n) { return (n < 10 ? '0' : '') + n; };
  return ya + '-' + p2(ym + 1) + '-' + p2(Math.min(d, ultimo));
}

/**
 * Las OC con algo pendiente desde `desdeISO` (fecha de la OC), las más recientes primero, y cuántas
 * más antiguas quedan (14/10/2026: en vez de mostrarlas todas, un botón busca un mes más atrás).
 */
function turnosOCsDesde_(filas, desdeISO, hoyISO) {
  var ocs = {}, lista = [];
  (filas || []).forEach(function (f) {
    if (f.pendiente <= 0.01) return;
    if (!ocs[f.orden]) { ocs[f.orden] = { orden: f.orden, fecha: f.fecha, referencia: f.referencia, lineas: [] }; lista.push(ocs[f.orden]); }
    ocs[f.orden].lineas.push(f);
  });
  var hoy = Date.parse(String(hoyISO || desdeISO).substring(0, 10) + 'T00:00:00Z');
  lista.forEach(function (o) { o.dias = Math.round((hoy - Date.parse(String(o.fecha).substring(0, 10) + 'T00:00:00Z')) / 86400000); });
  lista.sort(function (a, b) { return String(b.fecha).localeCompare(String(a.fecha)) || String(b.orden).localeCompare(String(a.orden)); });
  var desde = String(desdeISO).substring(0, 10);
  var dentro = lista.filter(function (o) { return String(o.fecha).substring(0, 10) >= desde; });
  return { ocs: dentro, masAntiguas: lista.length - dentro.length, desde: desde };
}

/**
 * Los ítems de la REC y el JSON de productos del turno.
 * filas: la salida de turnosCalcularPendiente_ (recalculada en el servidor).
 * sel: {ocs: [orden], marcados: [{orden, masterId}], noEsperados: [{articuloId, descripcion}]}
 * Devuelve {items, productos, comentarios: {articuloId: texto}, errores: []}.
 */
function turnosArmarItemsREC_(filas, sel) {
  sel = sel || {};
  var errores = [], ocs = (sel.ocs || []).map(String), porClave = {};
  (filas || []).forEach(function (f) { porClave[f.orden + '|' + f.masterId] = f; });
  if (!ocs.length) errores.push('Elija al menos una OC.');
  var marcados = {}, items = [], productos = [], comentarios = {};
  (sel.marcados || []).forEach(function (m) {
    var k = String(m.orden) + '|' + String(m.masterId).replace(/'/g, '').trim();
    if (ocs.indexOf(String(m.orden)) < 0) { errores.push('El producto ' + m.masterId + ' es de la OC ' + m.orden + ', que no está elegida.'); return; }
    var f = porClave[k];
    if (!f || f.pendiente <= 0.01) { errores.push('El producto ' + m.masterId + ' ya no tiene pendiente en la OC ' + m.orden + '.'); return; }
    if (marcados[k]) return;
    marcados[k] = true;
    items.push({ articuloId: f.masterId, cantidadEsperada: f.pendiente, descripcion: f.descripcion, ordenes: [{ orden: f.orden, cantidad: f.pendiente }] });
  });
  if (!items.length && !errores.length) errores.push('Marque al menos un producto que traiga la factura.');
  (filas || []).forEach(function (f) {
    if (ocs.indexOf(f.orden) < 0 || f.pendiente <= 0.01) return;
    productos.push({ articuloId: f.articulos.join(','), masterId: f.masterId, descripcion: f.descripcion, orden: f.orden,
                     pendiente: f.pendiente, vino: !!marcados[f.orden + '|' + f.masterId], noEsperado: false });
  });
  var mastersMarcados = {};
  items.forEach(function (i) { mastersMarcados[i.articuloId] = true; });
  var vistos = {};
  (sel.noEsperados || []).forEach(function (n) {
    var id = String(n.articuloId || '').replace(/'/g, '').trim();
    if (!/^[A-Za-z0-9]{1,20}$/.test(id)) { errores.push('Código de producto no válido: ' + n.articuloId); return; }
    if (vistos[id]) return;
    vistos[id] = true;
    items.push({ articuloId: id, cantidadEsperada: 0, descripcion: String(n.descripcion || ''), ordenes: [] });
    productos.push({ articuloId: id, masterId: id, descripcion: String(n.descripcion || ''), orden: '', pendiente: 0, vino: true, noEsperado: true });
    comentarios[id] = mastersMarcados[id] ? 'Incluye no esperado: ' + id : TURNOS_COMENTARIO_NO_ESPERADO;
  });
  return { items: items, productos: productos, comentarios: comentarios, errores: errores };
}

// ── Consulta de OC (reglas del SIC: sin CTE ni '--', subconsultas en el FROM) ─
/**
 * OC 'Abierta' de un proveedor en una sucursal, sin límite de fecha, con lo pendiente con oferta.
 * db: el prefijo de la base (config.dbDpe). Una fila por OC y artículo.
 */
function turnosSqlOCs_(db, proveedorId, sucursal) {
  var p = parseInt(proveedorId, 10) || 0, s = parseInt(sucursal, 10) || 0, d = String(db);
  if (!/^[A-Za-z0-9_]+$/.test(d)) throw new Error('Nombre de base no válido.');
  return "SELECT x.OrdenID, CONVERT(varchar(10), oc.Fecha, 120) AS Fecha, oc.ReferenciaID, x.ArticuloID, a.Nombre AS Descripcion, " +
    "ISNULL(dep.MasterID, x.ArticuloID) AS MasterID, ISNULL(dep.Factor, 1) AS Factor, m.Nombre AS MasterNombre, " +
    "ISNULL(med.Nombre, 'UNIDAD') AS UMB, x.Cantidad, x.Oferta, ISNULL(r.RecCantidad, 0) AS RecCantidad, ISNULL(r.RecOferta, 0) AS RecOferta " +
    "FROM (SELECT d.OrdenID, d.ArticuloID, SUM(d.Cantidad) AS Cantidad, SUM(ISNULL(d.CantidadOferta, 0)) AS Oferta " +
    "FROM " + d + ".dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK) " +
    "INNER JOIN " + d + ".dbo.TsupOrdenesCompras o WITH (NOLOCK) ON o.OrdenID = d.OrdenID " +
    "WHERE o.Estado = 'Abierta' AND o.ProveedorID = " + p + " AND d.SucursalID = " + s + " " +
    "GROUP BY d.OrdenID, d.ArticuloID) x " +
    "INNER JOIN " + d + ".dbo.TsupOrdenesCompras oc WITH (NOLOCK) ON oc.OrdenID = x.OrdenID " +
    "LEFT JOIN (SELECT rm.OrdenID, rd.ArticuloID, SUM(rd.Cantidad) AS RecCantidad, SUM(ISNULL(rd.CantidadOferta, 0)) AS RecOferta " +
    "FROM " + d + ".dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK) " +
    "INNER JOIN " + d + ".dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rm.RecepcionID = rd.RecepcionID " +
    "INNER JOIN (SELECT o2.OrdenID FROM " + d + ".dbo.TsupOrdenesCompras o2 WITH (NOLOCK) " +
    "WHERE o2.Estado = 'Abierta' AND o2.ProveedorID = " + p + ") ab ON ab.OrdenID = rm.OrdenID " +
    "GROUP BY rm.OrdenID, rd.ArticuloID) r ON r.OrdenID = x.OrdenID AND r.ArticuloID = x.ArticuloID " +
    "LEFT JOIN " + d + ".dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = x.ArticuloID " +
    "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + d + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON dep.ArticuloID = x.ArticuloID " +
    "LEFT JOIN " + d + ".dbo.TinvArticulos m WITH (NOLOCK) ON m.ArticuloID = ISNULL(dep.MasterID, x.ArticuloID) " +
    "LEFT JOIN " + d + ".dbo.TinvMedidas med WITH (NOLOCK) ON med.MedidaID = m.MedidaID " +
    "WHERE (x.Cantidad + x.Oferta) - (ISNULL(r.RecCantidad, 0) + ISNULL(r.RecOferta, 0)) > 0.01 " +
    "ORDER BY oc.Fecha DESC, x.OrdenID, x.ArticuloID";
}

function turnosSqlProveedor_(db, proveedorId) {
  var d = String(db);
  if (!/^[A-Za-z0-9_]+$/.test(d)) throw new Error('Nombre de base no válido.');
  return "SELECT TOP 1 ProveedorID, Nombre, RNC FROM " + d + ".dbo.TsupProveedores WITH (NOLOCK) WHERE ProveedorID = " + (parseInt(proveedorId, 10) || 0);
}

/**
 * Las líneas de OC 'Abierta' con algo pendiente en una sucursal, de todos los proveedores, con el nombre y el
 * RNC del proveedor. Una fila por OC y artículo. `desdeISO` ('yyyy-MM-dd', opcional) limita a las OC con
 * fecha de cabecera desde ese día. Sin CTE ni comentarios de línea; la fecha va como literal 'YYYYMMDD'.
 */
function turnosSqlOCsAbiertas_(db, sucursal, desdeISO) {
  var s = parseInt(sucursal, 10) || 0, d = String(db);
  if (!/^[A-Za-z0-9_]+$/.test(d)) throw new Error('Nombre de base no válido.');
  var desde = String(desdeISO || '').replace(/-/g, '');
  if (desde && !/^\d{8}$/.test(desde)) throw new Error('Fecha no válida: ' + desdeISO);
  return "SELECT x.OrdenID, CONVERT(varchar(10), oc.Fecha, 120) AS Fecha, oc.ReferenciaID, oc.ProveedorID, pr.Nombre AS ProveedorNombre, pr.RNC, " +
    "x.ArticuloID, a.Nombre AS Descripcion, ISNULL(dep.MasterID, x.ArticuloID) AS MasterID, ISNULL(dep.Factor, 1) AS Factor, m.Nombre AS MasterNombre, " +
    "ISNULL(med.Nombre, 'UNIDAD') AS UMB, x.Cantidad, x.Oferta, ISNULL(r.RecCantidad, 0) AS RecCantidad, ISNULL(r.RecOferta, 0) AS RecOferta " +
    "FROM (SELECT d.OrdenID, d.ArticuloID, SUM(d.Cantidad) AS Cantidad, SUM(ISNULL(d.CantidadOferta, 0)) AS Oferta " +
    "FROM " + d + ".dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK) " +
    "INNER JOIN " + d + ".dbo.TsupOrdenesCompras o WITH (NOLOCK) ON o.OrdenID = d.OrdenID " +
    "WHERE o.Estado = 'Abierta' AND d.SucursalID = " + s + (desde ? " AND o.Fecha >= '" + desde + "'" : "") + " " +
    "GROUP BY d.OrdenID, d.ArticuloID) x " +
    "INNER JOIN " + d + ".dbo.TsupOrdenesCompras oc WITH (NOLOCK) ON oc.OrdenID = x.OrdenID " +
    "LEFT JOIN " + d + ".dbo.TsupProveedores pr WITH (NOLOCK) ON pr.ProveedorID = oc.ProveedorID " +
    "LEFT JOIN (SELECT rm.OrdenID, rd.ArticuloID, SUM(rd.Cantidad) AS RecCantidad, SUM(ISNULL(rd.CantidadOferta, 0)) AS RecOferta " +
    "FROM " + d + ".dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK) " +
    "INNER JOIN " + d + ".dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rm.RecepcionID = rd.RecepcionID " +
    "INNER JOIN (SELECT o2.OrdenID FROM " + d + ".dbo.TsupOrdenesCompras o2 WITH (NOLOCK) WHERE o2.Estado = 'Abierta') ab ON ab.OrdenID = rm.OrdenID " +
    "GROUP BY rm.OrdenID, rd.ArticuloID) r ON r.OrdenID = x.OrdenID AND r.ArticuloID = x.ArticuloID " +
    "LEFT JOIN " + d + ".dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = x.ArticuloID " +
    "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + d + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON dep.ArticuloID = x.ArticuloID " +
    "LEFT JOIN " + d + ".dbo.TinvArticulos m WITH (NOLOCK) ON m.ArticuloID = ISNULL(dep.MasterID, x.ArticuloID) " +
    "LEFT JOIN " + d + ".dbo.TinvMedidas med WITH (NOLOCK) ON med.MedidaID = m.MedidaID " +
    "WHERE (x.Cantidad + x.Oferta) - (ISNULL(r.RecCantidad, 0) + ISNULL(r.RecOferta, 0)) > 0.01 " +
    "ORDER BY oc.ProveedorID, oc.Fecha DESC, x.OrdenID, x.ArticuloID";
}

/**
 * El resumen por proveedor de las OC abiertas con pendiente de una sucursal: cuántas OC, cuántas líneas y
 * cuántas unidades del master faltan. Una fila por proveedor (unas 30 en el 101) en vez de una por línea
 * (862): es lo que pesa en Apps Script, no el SQL. Deriva de turnosSqlOCsAbiertas_, sin CTE.
 */
function turnosSqlProveedoresResumen_(db, sucursal) {
  var interior = turnosSqlOCsAbiertas_(db, sucursal).replace(/ ORDER BY oc\.ProveedorID, oc\.Fecha DESC, x\.OrdenID, x\.ArticuloID$/, '');
  return "SELECT q.ProveedorID, MIN(q.ProveedorNombre) AS ProveedorNombre, MIN(q.RNC) AS RNC, COUNT(DISTINCT q.OrdenID) AS OCs, COUNT(*) AS Lineas, " +
    "SUM(((q.Cantidad + q.Oferta) - (q.RecCantidad + q.RecOferta)) * q.Factor) AS Unidades " +
    "FROM (" + interior + ") q GROUP BY q.ProveedorID ORDER BY q.ProveedorID";
}

/** Días de edad hasta los que una OC abierta del proveedor es una llegada probable: su P90 (ventanas del servicio) o el general. */
function turnosVentanaDias_(ventanas, proveedorId) {
  var v = ventanas || {}, por = v.por_proveedor || {}, p = por[String(proveedorId)];
  if (p != null && isFinite(Number(p))) return Math.max(1, Number(p));
  if (v.general != null && isFinite(Number(v.general))) return Math.max(1, Number(v.general));
  return TURNOS_ESPERADAS_DIAS;
}

/** Filas de la consulta (claves como las devuelve el SIC) → lineasOC de turnosCalcularPendiente_. */
function turnosLineasDesdeSQL_(rows) {
  return (rows || []).map(function (r) {
    var l = { orden: String(r.OrdenID), fecha: String(r.Fecha || '').substring(0, 10), referencia: r.ReferenciaID == null ? '' : String(r.ReferenciaID),
              articuloId: String(r.ArticuloID), masterId: String(r.MasterID), factor: _turnosNum_(r.Factor) || 1,
              descripcion: r.Descripcion || '', masterNombre: r.MasterNombre || '', umb: r.UMB || '',
              cantidad: _turnosNum_(r.Cantidad), oferta: _turnosNum_(r.Oferta), recCantidad: _turnosNum_(r.RecCantidad), recOferta: _turnosNum_(r.RecOferta) };
    if (r.ProveedorID !== undefined) {
      l.proveedorId = String(r.ProveedorID == null ? '' : r.ProveedorID).trim();
      l.proveedorNombre = String(r.ProveedorNombre == null ? '' : r.ProveedorNombre).replace(/\s+/g, ' ').trim();
      l.rnc = String(r.RNC == null ? '' : r.RNC).trim();
    }
    return l;
  });
}

/** 'yyyy-MM-dd' de hace `dias` días. */
function turnosRestarDias_(hoyISO, dias) {
  return new Date(new Date(hoyISO + 'T00:00:00').getTime() - dias * 86400000).toISOString().substring(0, 10);
}

/**
 * La lista que se manda al servicio (POST /api/v1/proveedores): por proveedor, cuántas OC abiertas,
 * cuántas líneas y cuántas unidades (del master) le faltan por llegar, y sus OC recientes con los productos
 * principales para las «llegadas probables» de la pantalla (D14).
 *
 * resumen: filas de turnosSqlProveedoresResumen_ (ProveedorID, ProveedorNombre, RNC, OCs, Lineas, Unidades).
 * lineasRecientes: turnosLineasDesdeSQL_(turnosSqlOCsAbiertas_(db, suc, turnosRestarDias_(hoy, 30))): solo las OC
 *   de los últimos 30 días, de donde salen las esperadas.
 * ventanas: {general, por_proveedor: {id: P90}} que manda el servicio (llegadas.json): la mercancía de una OC va
 *   solo si su edad no pasa del P90 del proveedor (o del general; sin ventanas, 30 días).
 */
function turnosArmarProveedores_(resumen, lineasRecientes, hoyISO, ventanas) {
  var hoy = new Date(hoyISO + 'T00:00:00'), prov = {};
  (resumen || []).forEach(function (r) {
    var pid = String(r.ProveedorID == null ? '' : r.ProveedorID).trim();
    if (!pid) return;
    prov[pid] = { id: pid, nombre: String(r.ProveedorNombre == null ? '' : r.ProveedorNombre).replace(/\s+/g, ' ').trim() || ('Proveedor ' + pid),
                  rnc: String(r.RNC == null ? '' : r.RNC).trim(), ocs: parseInt(r.OCs, 10) || 0, lineas: parseInt(r.Lineas, 10) || 0,
                  unidades: _turnosR4_(_turnosNum_(r.Unidades)), esperadas: {} };
  });
  (lineasRecientes || []).forEach(function (l) {
    var pend = (l.cantidad + l.oferta) - (l.recCantidad + l.recOferta);
    if (pend <= 0) return;
    var pid = String(l.proveedorId || ''), p = prov[pid];
    if (!p) return;                                           // el resumen manda: sin proveedor en él no hay esperadas
    var dias = Math.round((hoy - new Date(l.fecha + 'T00:00:00')) / 86400000);
    if (dias > turnosVentanaDias_(ventanas, pid)) return;
    var unidades = pend * (l.factor || 1);
    var e = p.esperadas[l.orden] || (p.esperadas[l.orden] = { orden: l.orden, fecha: l.fecha, dias: dias, productos: [] });
    var master = String(l.masterId || l.articuloId), ya = null;
    e.productos.forEach(function (x) { if (x.articulo === master) ya = x; });
    if (ya) ya.cantidad += unidades;
    else e.productos.push({ articulo: master, nombre: l.masterNombre || l.descripcion || master, cantidad: unidades, umb: l.umb || '' });
  });
  return Object.keys(prov).map(function (pid) {
    var p = prov[pid];
    var esperadas = Object.keys(p.esperadas).map(function (k) { return p.esperadas[k]; }).sort(function (a, b) { return a.fecha < b.fecha ? 1 : (a.fecha > b.fecha ? -1 : 0); })
      .map(function (e) {
        var prods = e.productos.slice().sort(function (a, b) { return b.cantidad - a.cantidad; });
        return { orden: e.orden, fecha: e.fecha, dias: e.dias,
                 productos: prods.slice(0, 3).map(function (x) { return { articulo: x.articulo, nombre: x.nombre, cantidad: _turnosR4_(x.cantidad), umb: x.umb }; }),
                 mas: Math.max(0, prods.length - 3) };
      });
    return { id: p.id, nombre: p.nombre, rnc: p.rnc, ocs: p.ocs, lineas: p.lineas, unidades: p.unidades, esperadas: esperadas };
  }).sort(function (a, b) { return a.nombre.localeCompare(b.nombre); });
}

// ── Corte 3, C2: la OC con QR («voy de camino») ─────────────────────────────
/**
 * Las OC abiertas de un proveedor para el módulo «Imprimir OC con QR»: agrupa las líneas de turnosLineasDesdeSQL_ por OC,
 * casa el proveedor con `q` (nombre, 3 letras o más, o el id exacto) y pone a cada OC el enlace que mandó el servicio
 * (enlaces = {orden: url}, de sincronizar / estado/avisos.json). Las más nuevas primero; hasta `tope`.
 */
function turnosOcsParaImprimir_(lineas, enlaces, q, tope) {
  var texto = String(q == null ? '' : q).replace(/\s+/g, ' ').trim().toUpperCase();
  if (texto.length < 3 && !/^\d+$/.test(texto)) return [];     // 3 letras o más, o el id del proveedor (que puede ser de 1 o 2 cifras)
  var por = {};
  (lineas || []).forEach(function (l) {
    var nombre = String(l.proveedorNombre || '').toUpperCase();
    if (nombre.indexOf(texto) < 0 && String(l.proveedorId || '') !== texto) return;
    var o = por[l.orden] || (por[l.orden] = { orden: l.orden, fecha: l.fecha, proveedorId: l.proveedorId || '', proveedorNombre: l.proveedorNombre || '', rnc: l.rnc || '',
                                             lineas: 0, pendientes: 0, enlace: (enlaces || {})[l.orden] || '' });
    o.lineas++;
    if ((l.cantidad + l.oferta) - (l.recCantidad + l.recOferta) > 0) o.pendientes++;
  });
  return Object.keys(por).map(function (k) { return por[k]; })
    .sort(function (a, b) { return a.fecha < b.fecha ? 1 : (a.fecha > b.fecha ? -1 : String(b.orden).localeCompare(String(a.orden))); })
    .slice(0, tope || 40);
}

// ── Corte 1.1: lo que va y viene del servicio además de los turnos ──────────
function turnosEstadoCodigo_(estado) { return TURNOS_ESTADO_CODIGO[String(estado || '').trim()] || ''; }

function _turnosISO_(v) {
  if (v instanceof Date) return isNaN(v.getTime()) ? null : v.toISOString();
  if (!v) return null;
  var d = new Date(String(v).replace(' ', 'T'));
  return isNaN(d.getTime()) ? null : d.toISOString();
}

/**
 * La carga de POST /api/v1/sincronizar: el estado de la cola según el WMS, de los turnos de hoy y de
 * ayer que vinieron del servicio (con ServicioID). `objetos`: las filas como objetos (turnosFilaAObjeto_).
 */
function turnosCargaSincronizar_(objetos, fechas) {
  var cola = {};
  (objetos || []).forEach(function (o) {
    var sid = String(o.ServicioID || '').replace(/^'/, '').trim();
    if (!sid) return;
    var fecha = o.FechaTurno instanceof Date ? o.FechaTurno.toISOString().substring(0, 10) : String(o.FechaTurno || '').replace(/^'/, '').trim();
    if (fechas && fechas.indexOf(fecha) < 0) return;
    var alm = String(o.Almacen || '').replace(/^'/, '').trim();
    (cola[alm] = cola[alm] || []).push({
      servicio_id: sid, wms_id: String(o.TurnoID || ''), estado: turnosEstadoCodigo_(o.Estado),
      atencion_inicio: _turnosISO_(o.AtencionInicio), atencion_fin: _turnosISO_(o.AtencionFin), salida: _turnosISO_(o.HoraSalida),
      proveedor_id: String(o.ProveedorID || '').replace(/^'/, '').trim() || null, proveedor_nombre: String(o.ProveedorNombre || '').trim() || null
    });
  });
  return { cola: cola };
}

/** El evento que se manda al servicio en el momento de una acción. null si el turno no vino del servicio. */
function turnosEvento_(o, tipo, hora, usuarioId, extra) {
  var sid = String(o.ServicioID || '').replace(/^'/, '').trim();
  if (!sid) return null;
  var e = { turno_id: sid, tipo: tipo, hora: _turnosISO_(hora || new Date()), usuario: String(usuarioId || ''), wms_id: String(o.TurnoID || ''), origen: 'wms' };
  if (extra && extra.proveedorId) { e.proveedor_id = String(extra.proveedorId); e.proveedor_nombre = String(extra.proveedorNombre || ''); }
  // El tamaño de la REC (líneas y unidades esperadas): con él la recalibración conserva la escalera por unidades con datos reales.
  if (extra && extra.lineas != null) { e.lineas = Number(extra.lineas) || 0; e.unidades = _turnosR4_(Number(extra.unidades) || 0); }
  return e;
}

/** Líneas y unidades esperadas de los items que van a crearTareaConteo_ (para el evento «atendido»). */
function turnosTamanoREC_(items) {
  var unidades = 0;
  (items || []).forEach(function (i) { unidades += _turnosNum_(i.cantidadEsperada); });
  return { lineas: (items || []).length, unidades: _turnosR4_(unidades) };
}

/**
 * Un cambio que nació en el servicio ({tipo: 'salida' | 'me_voy', hora}) → lo que hay que escribir en la
 * fila del turno, o null si ya no aplica (el turno cambió antes de que llegara).
 */
function turnosAplicarCambio_(o, cambio) {
  var hora = cambio && cambio.hora ? new Date(cambio.hora) : null;
  if (!hora || isNaN(hora.getTime())) return null;
  if (cambio.tipo === 'salida') {
    if (o.Estado !== TURNOS_ESTADOS.ATENDIDO || o.HoraSalida) return null;
    return { HoraSalida: hora, SalidaOrigen: 'QR', Actualizado: new Date() };
  }
  if (cambio.tipo === 'me_voy') {
    if (o.Estado !== TURNOS_ESTADOS.ESPERA) return null;
    return { Estado: TURNOS_ESTADOS.CANCELADO, MotivoCierre: TURNOS_MOTIVO_ME_VOY, CanceladoPor: 'Chofer', AtencionFin: hora, Actualizado: new Date() };
  }
  return null;
}

// ── Correo a Compras ────────────────────────────────────────────────────────
/** Correos de los usuarios activos con rol COMPRAS y ese almacén. valores: la hoja WMS_Usuarios con encabezado. */
function turnosDestinatariosCompras_(valores, almacen) {
  if (!valores || valores.length < 2) return [];
  var enc = valores[0].map(function (h) { return String(h).toUpperCase().trim(); });
  var iRol = enc.indexOf('ROL'), iAlm = enc.indexOf('ALMACENES'), iAct = enc.indexOf('ACTIVO'), iMail = enc.indexOf('EMAILNOTIFICACION');
  if (iRol < 0 || iAlm < 0 || iMail < 0) return [];
  var salida = [];
  valores.slice(1).forEach(function (r) {
    var activo = iAct < 0 || r[iAct] === true || String(r[iAct]).toUpperCase() === 'TRUE';
    if (!activo || String(r[iRol]).toUpperCase().trim() !== 'COMPRAS') return;
    var a = String(r[iAlm] == null ? '' : r[iAlm]).trim();
    var lista = a.indexOf(',') >= 0 ? a.split(',').map(function (s) { return s.trim(); }) : (a.match(/\d{3}/g) || [a]);
    var mail = String(r[iMail] || '').trim();
    if (lista.indexOf(String(almacen)) >= 0 && mail.indexOf('@') > 0 && salida.indexOf(mail) < 0) salida.push(mail);
  });
  return salida;
}

// ── Filas ↔ objetos (por encabezado, no por posición) ───────────────────────
function turnosFilaAObjeto_(encabezado, fila) {
  var o = {};
  encabezado.forEach(function (h, i) { if (h) o[h] = fila[i] === undefined ? '' : fila[i]; });
  return o;
}

/** Valor listo para la hoja: texto con apóstrofo en las columnas que Sheets convertiría. */
function turnosValorCelda_(columna, v) {
  if (v === null || v === undefined) return '';
  if (TURNOS_COLS_TEXTO[columna] && v !== '' && typeof v !== 'object') {
    var s = String(v);
    return s.charAt(0) === "'" ? s : "'" + s;
  }
  return v;
}

/**
 * La fila entera para setValues. Lo que no viene en `obj` se toma de `previa`, también con el
 * apóstrofo: getValues devuelve «123456» sin él, y reescribirlo así lo volvería número.
 */
function turnosObjetoAFila_(encabezado, obj, previa) {
  return encabezado.map(function (h, i) {
    if (h && Object.prototype.hasOwnProperty.call(obj, h)) return turnosValorCelda_(h, obj[h]);
    return previa ? turnosValorCelda_(h, previa[i]) : '';
  });
}

/** El turno de la API del servicio → la fila nueva de WMS_Recepcion_Llegada. */
function turnosFilaDesdeServicio_(t, turnoId, fotosGuardadas, ahora) {
  var llegada = t.llegada ? new Date(t.llegada) : ahora;
  // El chofer pudo irse («Me voy») antes de que el WMS tomara el turno: nace cancelado, no en espera.
  var seFue = t.estado_cola === 'cancelado' && t.cancelado_por === 'chofer';
  return {
    TurnoID: turnoId, ServicioID: t.id, Origen: 'QR', Puerta: String(t.puerta || t.almacen), Almacen: String(t.almacen),
    NumeroTurno: String(t.numero), FechaTurno: String(t.fecha), HoraLlegada: llegada, Chofer: t.chofer || '',
    Placa: t.placa || '', PlacaMotivo: t.placa_motivo || '', PlacaMotivoTexto: t.placa_motivo_texto || '',
    FacturaProveedor: t.factura || '', Fotos: JSON.stringify(fotosGuardadas || []),
    Estado: seFue ? TURNOS_ESTADOS.CANCELADO : TURNOS_ESTADOS.ESPERA, Base: 'DPE', RecogidoEn: ahora, Actualizado: ahora,
    MotivoCierre: seFue ? TURNOS_MOTIVO_ME_VOY : '', CanceladoPor: seFue ? 'Chofer' : '',
    AtencionFin: seFue && t.atencion_fin ? new Date(t.atencion_fin) : '',
    // Corte 1.1: la empresa que dijo el chofer y la estimación que vio.
    ProveedorChofer: t.proveedor_id || '', EmpresaTexto: t.proveedor_nombre || t.empresa_texto || '',
    HoraEstimada: (t.estimacion && t.estimacion.hora) ? new Date(t.estimacion.hora) : '',
    FueraDeHorario: (t.estimacion && t.estimacion.fuera_de_horario) ? 'SI' : ''
  };
}


// ── Corte 2 (F2, 19/10/2026): lo que el servicio copia aquí y lo que esta hoja le manda ──────────────────────
var TURNOS_ATENDIDO_EN_SERVICIO = 'Servicio';

function turnosJSONSeguro_(v, porOmision) {
  if (v && typeof v === 'object') return v;
  try { var r = JSON.parse(String(v || '')); return r == null ? porOmision : r; } catch (e) { return porOmision; }
}

/**
 * Las REC de Recepción del almacén que todavía reservan OC y que son de esta hoja (no del servicio): abiertas,
 * sin entrada ERP, con sus líneas y sus OC. Van en cada sincronización (recs_abiertas): con ellas el servicio
 * calcula lo pendiente por las dos vías. h y d: WMS_Conteos_Header y WMS_Conteos_Detalle con encabezado.
 */
function turnosRecsAbiertas_(h, d, almacen, esDelServicio) {
  var recs = {};
  for (var i = 1; i < h.length; i++) {
    var r = h[i], id = String(r[0] == null ? '' : r[0]).trim();
    if (!id || String(r[2]).trim() !== 'Recepcion' || String(r[4]).trim() !== String(almacen)) continue;
    var estado = String(r[5] || '');
    if (/^Cancelad/.test(estado)) continue;
    if (String(r[15] || '').trim().length > 5 || String(r[16] || '').trim() === 'Exportado ERP') continue;
    if (esDelServicio && esDelServicio(id)) continue;
    recs[id] = { conteoId: id, estado: estado, entradaERP: false, estadoLogistica: String(r[16] || ''), lineas: [] };
  }
  for (var j = 1; j < d.length; j++) {
    var x = d[j], rec = recs[String(x[1])];
    if (!rec) continue;
    var ords = turnosJSONSeguro_(x[15], []);
    if (!Array.isArray(ords) || !ords.length) continue;
    rec.lineas.push({
      masterId: String(x[2]).replace(/'/g, '').trim(), esperado: Number(x[5]) || 0,
      recibido: (x[16] === '' || x[16] === null || x[16] === undefined) ? null : Number(x[16]),
      ordenes: ords.map(function (o) { return { orden: String(o.orden), cantidad: (o.cantidad === undefined || o.cantidad === null || o.cantidad === '') ? null : Number(o.cantidad) }; })
    });
  }
  return Object.keys(recs).map(function (k) { return recs[k]; }).filter(function (r) { return r.lineas.length; });
}

/** Lo que cambia en la fila del turno por una copia del servicio (turno.estado, o la parte «turno» de rec.crear). */
function turnosFilaDesdeCopia_(c, ahora) {
  var t = c.tipo === 'rec.crear' ? (c.datos && c.datos.turno) : c.datos;
  if (!t) return null;
  var fecha = function (v) { var d = v ? new Date(v) : null; return (d && !isNaN(d.getTime())) ? d : ''; };
  var o = { Actualizado: ahora || new Date() };
  if (t.estado_wms) o.Estado = String(t.estado_wms);
  if (t.atendido_por !== undefined) o.AtendidoPor = String(t.atendido_por || '');
  if (t.atencion_inicio !== undefined) o.AtencionInicio = fecha(t.atencion_inicio);
  if (t.atencion_fin !== undefined) o.AtencionFin = fecha(t.atencion_fin);
  if (t.motivo_cierre !== undefined) o.MotivoCierre = String(t.motivo_cierre || '');
  if (t.estado === 'cancelado') o.CanceladoPor = t.cancelado_por === 'chofer' ? 'Chofer' : TURNOS_ATENDIDO_EN_SERVICIO;
  if (t.proveedor_id) { o.ProveedorID = String(t.proveedor_id); o.ProveedorNombre = String(t.proveedor_nombre || ''); }
  if (t.proveedor_rnc !== undefined) o.ProveedorRNC = String(t.proveedor_rnc || '');
  if (t.clave_duplicado) o.ClaveDuplicado = String(t.clave_duplicado);
  if (t.oc_json) o.OC_JSON = JSON.stringify(t.oc_json);
  if (t.productos_json) o.Productos_JSON = JSON.stringify(t.productos_json);
  if (t.conteo_id) o.ConteoID = String(t.conteo_id);
  if (c.tipo === 'rec.crear' && c.datos.creada_por && !o.AtendidoPor) o.AtendidoPor = String(c.datos.creada_por);
  if (t.estado === 'atencion' || t.estado === 'atendido' || t.conteo_id) o.AtendidoEn = TURNOS_ATENDIDO_EN_SERVICIO;
  return o;
}

/** La fila de WMS_Conteos_Header de una REC del servicio (rec.crear): la misma forma que crearTareaConteo_. */
function turnosHeaderDesdeCopia_(c, transporte) {
  var d = c.datos, creada = new Date(d.creada_en);
  return [String(d.rec_id), isNaN(creada.getTime()) ? new Date() : creada, 'Recepcion', String(d.referencia || ''), String(d.almacen), 'Abierto',
          String(d.creada_por || ''), 'Alta', '', '', '', '', '', JSON.stringify(transporte || d.transporte || {}), '', '', ''];
}

/** Las filas de WMS_Conteos_Detalle de una REC del servicio: DetalleID = el linea_id del servicio, Metadata_Ordenes con cantidad por OC. */
function turnosDetalleDesdeCopia_(c) {
  return (c.datos.lineas || []).map(function (l) {
    return [String(l.detalle_id), String(c.datos.rec_id), "'" + String(l.master_id), String(l.descripcion || ''), String(l.umb || 'UNIDAD'),
            Number(l.esperado) || 0, '', '', '', '', 0, String(l.comentario || ''), '', 1, 0, JSON.stringify(l.ordenes || [])];
  });
}

/** La fila de WMS_Conteos_Header de un recuento del servicio (rct.crear): como crearTareaRecuentoInterno_, con ConteoPadreID. */
function turnosHeaderRecuentoDesdeCopia_(c) {
  var d = c.datos, creada = new Date(d.creada_en);
  return [String(d.conteo_id), isNaN(creada.getTime()) ? new Date() : creada, 'Recuento', String(d.referencia || ('Recuento de ' + d.padre_id)), String(d.almacen), 'Abierto',
          String(d.creada_por || ''), 'Alta', '', '', '', '', '', '', String(d.padre_id || ''), '', ''];
}

/** Las filas de Detalle del recuento: solo las líneas recontadas, esperado 0, DetalleID del servicio. */
function turnosDetalleRecuentoDesdeCopia_(c) {
  return (c.datos.lineas || []).map(function (l) {
    return [String(l.detalle_id), String(c.datos.conteo_id), "'" + String(l.master_id), String(l.descripcion || ''), String(l.umb || 'UNIDAD'), 0, '', '', '', '', 0, '', '', 1, 0, '[]'];
  });
}

/**
 * Corte 2, F7: ¿la raíz de este conteo (la REC, siguiendo ConteoPadreID) la lleva el servicio de recepción? `mapa` es el de
 * _turnosDeRECs_() (ConteoID → {atendidoEn}) y `filasHeader` las filas crudas de WMS_Conteos_Header (A = ConteoID, O = ConteoPadreID).
 * Hasta 10 niveles; sin filas, solo mira el mapa.
 */
function turnosRaizServicio_(conteoId, mapa, filasHeader) {
  var id = String(conteoId == null ? '' : conteoId).trim(), vistos = 0;
  while (id && vistos < 10) {
    var m = mapa && mapa[id];
    if (m) return m.atendidoEn === TURNOS_ATENDIDO_EN_SERVICIO;
    var padre = '';
    for (var i = 1; i < (filasHeader || []).length; i++) {
      if (String(filasHeader[i][0] == null ? '' : filasHeader[i][0]).trim() === id) { padre = String(filasHeader[i][14] == null ? '' : filasHeader[i][14]).trim(); break; }
    }
    id = padre; vistos++;
  }
  return false;
}

/**
 * Corte 3 (C4). Lo que la copia rec.entrada_erp escribe en el Header: P (EntradaERP_Datos, la lista con entryID como la que
 * teclea Compras) y Q (Estado_Logistica «Exportado ERP»). Si Compras ya había tecleado P, no se pisa; si Q ya decía
 * Exportado ERP, no se toca. {p, q, nota}: null = no escribir.
 */
function turnosEntradaErpParaHeader_(c, valorP, valorQ) {
  var d = (c && c.datos) || {}, ya = String(valorP || '').trim().length > 5;
  var lista = Array.isArray(d.entrada_erp_datos) ? d.entrada_erp_datos : [];
  return { p: ya ? null : JSON.stringify(lista),
           q: String(valorQ || '').trim() === 'Exportado ERP' ? null : String(d.estado_logistica || 'Exportado ERP'),
           nota: ya ? 'Compras ya había registrado la entrada en la REC; se deja lo tecleado' : '' };
}

// ── Corte 3, C5: las diferencias se deciden en el WMS (pestaña WMS_Diferencias) ──
var TURNOS_DIFERENCIAS_COLUMNAS = ['DifID', 'ConteoID', 'RecuentoID', 'Proveedor', 'AlmacenID', 'ArticuloID', 'Descripcion', 'UMB', 'Cantidad', 'ImpactoRD', 'StockSIC', 'Fisico',
                                   'ContadoPor', 'FechaMedida', 'Estado', 'Motivo', 'MotivoTexto', 'Salida', 'DecididoPor', 'FechaDecision',
                                   'AjusteID', 'EstadoAjuste', 'RequiereGerencia', 'AprobadoPor', 'FechaAprobacion', 'RechazadoMotivo', 'ReferenciaSIC',
                                   'InvID', 'EstadoInvestigacion', 'Auditor', 'VenceInvestigacion', 'Hallazgo', 'AccionInvestigacion', 'FechaCierre', 'Actualizado',
                                   'RecibidoSinSIC', 'SinEntradaSIC'];   // 29/10: lo recibido por REC sin entrada en el SIC que el recuento sumó al teórico, y su detalle
var TURNOS_DIF_PENDIENTES = ['Persistente', 'Ajuste propuesto', 'Ajuste aprobado', 'En investigación', 'Vencida'];
var TURNOS_DIF_ACCIONES = ['decidir', 'aprobar', 'rechazar', 'referencia', 'tomar_investigacion', 'cerrar_investigacion'];

// ── 29/10: la dirección del QR de cada OC vive en WMS_OC_Enlaces (el servicio guarda solo la huella del código) ──
var TURNOS_OC_ENLACES_COLUMNAS = ['OrdenID', 'AlmacenID', 'URL', 'Creado', 'Revocaciones', 'Actualizado'];

/** La fila de WMS_OC_Enlaces desde la copia oc.enlace ({datos: {orden, almacen, url, creado_en, revocaciones}}). */
function turnosFilaOcEnlace_(c) {
  var d = (c && c.datos) || {};
  return [String(d.orden || ''), String(d.almacen || ''), String(d.url || ''), d.creado_en || '', Number(d.revocaciones || 0), new Date()];
}

/**
 * 30/10: la dirección guardada en WMS_OC_Enlaces lleva la IP que tenía el servicio cuando nació el enlace; la PC cambia de IP
 * con el DHCP, así que al usarla se cambia el origen (http://ip:puerto) por el TURNOS_URL actual y se conserva la ruta
 * (/oc/<orden>-<código>). Sin TURNOS_URL, o si la dirección no es de una OC, se devuelve tal cual.
 */
function turnosEnlaceConBase_(url, base) {
  var u = String(url || ''), b = String(base || '').replace(/\/+$/, '');
  var m = u.match(/^[a-z][a-z0-9+.-]*:\/\/[^\/]+(\/oc\/.*)$/i);
  if (!b || !m) return u;
  return b + m[1];
}

/** 30/10: la dirección del servicio que viaja en sincronizar / estado/avisos.json (base_url): http(s)://host[:puerto], sin barra final; '' si no vale. */
function turnosBaseServicio_(v) {
  var s = String(v || '').trim().replace(/\/+$/, '');
  return /^https?:\/\/[A-Za-z0-9.\-]+(:[0-9]{2,5})?$/.test(s) ? s : '';
}

/** La fila de WMS_Diferencias desde la copia diferencia.fila ({datos: {dif_id, fila: {columna: valor}}}), en el orden de las columnas. */
function turnosFilaDiferencia_(c) {
  var f = (c && c.datos && c.datos.fila) || {};
  return TURNOS_DIFERENCIAS_COLUMNAS.map(function (k) { var v = f[k]; return (v === null || v === undefined) ? '' : v; });
}

/** Pendientes primero (en el orden en que hay que atenderlas), y dentro de cada grupo la más vieja primero. */
function turnosDiferenciasOrdenar_(filas) {
  var peso = function (f) { var i = TURNOS_DIF_PENDIENTES.indexOf(String(f.Estado)); return i < 0 ? 9 : i; };
  return (filas || []).slice().sort(function (a, b) { return peso(a) - peso(b) || String(a.FechaMedida || '').localeCompare(String(b.FechaMedida || '')); });
}

/** Lo que viaja al servicio por una acción del módulo: {accion, id, usuario, clave, …campos}. Rechaza una acción desconocida. */
/**
 * Etapa 5 (E7; decisión D1 del 02/11): quién puede qué en Diferencias. usuario: el de _turnosSesion_ (id, rol, esAdmin);
 * funciones: lo que manda el servicio en sincronizar ({usuario_id: [{funcion, almacenes}]}, en la caché turnos_funciones);
 * almacen: el de la diferencia. Decide la función auditor (y cualquier ADMIN); aprueba GERENCIA o aprobador_ajustes (o ADMIN);
 * investiga el auditor. El servicio vuelve a comprobarlo al recibir la decisión (decidir_diferencia, aprobar_ajuste, investigar).
 */
function turnosPermisosDiferencias_(usuario, funciones, almacen) {
  var u = usuario || {}, mias = (funciones && funciones[String(u.id || '')]) || [], alm = String(almacen || '').trim();
  function tiene(f) {
    for (var i = 0; i < mias.length; i++) {
      var x = mias[i] || {}, nombre = typeof x === 'string' ? x : x.funcion, alms = typeof x === 'string' ? '' : String(x.almacenes || '');
      if (nombre !== f) continue;
      if (!alm || !alms.trim() || alms.split(',').map(function (a) { return a.trim(); }).indexOf(alm) >= 0) return true;
    }
    return false;
  }
  var rol = String(u.rol || '').toUpperCase(), admin = !!u.esAdmin || rol === 'ADMIN';
  return { puedeDecidir: admin || tiene('auditor'), puedeAprobar: admin || rol === 'GERENCIA' || tiene('aprobador_ajustes'), puedeInvestigar: admin || tiene('auditor') };
}

/** La acción de Diferencias contra los permisos: '' si puede; si no, por qué no (el texto que ve la persona). */
function turnosPermisoAccionDif_(accion, permisos) {
  var p = permisos || {};
  if (accion === 'decidir') return p.puedeDecidir ? '' : 'La diferencia la decide el auditor (o un ADMIN).';
  if (accion === 'aprobar' || accion === 'rechazar') return p.puedeAprobar ? '' : 'El ajuste lo aprueba gerencia (o un ADMIN).';
  if (accion === 'tomar_investigacion' || accion === 'cerrar_investigacion') return p.puedeInvestigar ? '' : 'La investigación es del auditor (o de un ADMIN).';
  return '';
}

function turnosDecisionCuerpo_(accion, id, usuarioId, campos, clave) {
  var a = String(accion || '').trim(), ident = String(id || '').trim();
  if (TURNOS_DIF_ACCIONES.indexOf(a) < 0) throw new Error('Acción desconocida: ' + a);
  if (!ident) throw new Error('Falta el id de la diferencia, del ajuste o de la investigación.');
  var c = { accion: a, id: ident, usuario: String(usuarioId || ''), clave: String(clave || ''), origen: 'wms' };
  var permitidos = ['motivo_id', 'salida', 'texto', 'referencia', 'motivo', 'hallazgo', 'accion_inv'];
  permitidos.forEach(function (k) { if (campos && campos[k] !== undefined && campos[k] !== null && String(campos[k]) !== '') c[k] = String(campos[k]); });
  return c;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    turnosEntradaErpParaHeader: turnosEntradaErpParaHeader_,
    TURNOS_DIFERENCIAS_COLUMNAS: TURNOS_DIFERENCIAS_COLUMNAS, TURNOS_DIF_PENDIENTES: TURNOS_DIF_PENDIENTES, TURNOS_DIF_ACCIONES: TURNOS_DIF_ACCIONES,
    TURNOS_OC_ENLACES_COLUMNAS: TURNOS_OC_ENLACES_COLUMNAS, turnosFilaOcEnlace: turnosFilaOcEnlace_, turnosEnlaceConBase: turnosEnlaceConBase_, turnosBaseServicio: turnosBaseServicio_,
    turnosFilaDiferencia: turnosFilaDiferencia_, turnosDiferenciasOrdenar: turnosDiferenciasOrdenar_, turnosDecisionCuerpo: turnosDecisionCuerpo_,
    turnosPermisosDiferencias: turnosPermisosDiferencias_, turnosPermisoAccionDif: turnosPermisoAccionDif_,
    TURNOS_ESTADOS: TURNOS_ESTADOS, TURNOS_MOTIVOS: TURNOS_MOTIVOS, TURNOS_COLUMNAS: TURNOS_COLUMNAS, TURNOS_ALMACENES: TURNOS_ALMACENES,
    TURNOS_COMENTARIO_NO_ESPERADO: TURNOS_COMENTARIO_NO_ESPERADO,
    turnosNormalizarFactura: turnosNormalizarFactura_, turnosClaveFactura: turnosClaveFactura_, turnosNormalizarPlaca: turnosNormalizarPlaca_,
    turnosMotivoPlaca: turnosMotivoPlaca_, turnosValidarPlaca: turnosValidarPlaca_, turnosValidarChofer: turnosValidarChofer_,
    turnosValidarFactura: turnosValidarFactura_, turnosValidarRegistro: turnosValidarRegistro_,
    turnosParsearHorario: turnosParsearHorario_, turnosEnHorario: turnosEnHorario_, turnosTransicion: turnosTransicion_,
    turnosClaveDuplicado: turnosClaveDuplicado_, turnosReferenciaREC: turnosReferenciaREC_, turnosTransporteDatos: turnosTransporteDatos_,
    turnosEsperaMinutos: turnosEsperaMinutos_, turnosCalcularPendiente: turnosCalcularPendiente_, turnosRestarMeses: turnosRestarMeses_, turnosOCsDesde: turnosOCsDesde_,
    turnosArmarItemsREC: turnosArmarItemsREC_, turnosSqlOCs: turnosSqlOCs_, turnosSqlProveedor: turnosSqlProveedor_,
    turnosLineasDesdeSQL: turnosLineasDesdeSQL_, turnosDestinatariosCompras: turnosDestinatariosCompras_, turnosOcsParaImprimir: turnosOcsParaImprimir_,
    turnosFilaAObjeto: turnosFilaAObjeto_, turnosValorCelda: turnosValorCelda_, turnosObjetoAFila: turnosObjetoAFila_,
    turnosFilaDesdeServicio: turnosFilaDesdeServicio_,
    TURNOS_MOTIVO_ME_VOY: TURNOS_MOTIVO_ME_VOY, TURNOS_MOTIVO_FUERA_HORARIO: TURNOS_MOTIVO_FUERA_HORARIO,
    turnosSqlOCsAbiertas: turnosSqlOCsAbiertas_, turnosSqlProveedoresResumen: turnosSqlProveedoresResumen_, turnosVentanaDias: turnosVentanaDias_,
    turnosRestarDias: turnosRestarDias_, turnosArmarProveedores: turnosArmarProveedores_, turnosEstadoCodigo: turnosEstadoCodigo_,
    turnosCargaSincronizar: turnosCargaSincronizar_, turnosEvento: turnosEvento_, turnosAplicarCambio: turnosAplicarCambio_,
    turnosTamanoREC: turnosTamanoREC_, turnosRaizServicio: turnosRaizServicio_,
    TURNOS_ATENDIDO_EN_SERVICIO: TURNOS_ATENDIDO_EN_SERVICIO, turnosJSONSeguro: turnosJSONSeguro_, turnosRecsAbiertas: turnosRecsAbiertas_,
    turnosFilaDesdeCopia: turnosFilaDesdeCopia_, turnosHeaderDesdeCopia: turnosHeaderDesdeCopia_, turnosDetalleDesdeCopia: turnosDetalleDesdeCopia_,
    turnosHeaderRecuentoDesdeCopia: turnosHeaderRecuentoDesdeCopia_, turnosDetalleRecuentoDesdeCopia: turnosDetalleRecuentoDesdeCopia_
  };
}
