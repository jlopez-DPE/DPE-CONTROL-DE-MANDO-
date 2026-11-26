/**
 * ============================================================================
 * CONTROLLER_TURNOS.JS — Turnos de llegada: recogida, cola y atención
 * ============================================================================
 * Etapa 2, corte 1 (planificacion/etapa-02/plan.md). Almacenes 101, 202 y 203.
 *
 * EL CHOFER SE REGISTRA SOLO
 *   Escanea el QR de la puerta, llena una página del servicio de turnos (turnos/,
 *   Python) y recibe su número. turnosRecoger(), con un disparador cada minuto,
 *   trae esos turnos a la pestaña WMS_Recepcion_Llegada con sus fotos en Drive.
 *
 * EL ALMACÉN LO ATIENDE
 *   La cola (Recepción → «Cola de llegadas») lista los turnos en espera. Al
 *   atender, el encargado elige proveedor y OC, marca lo que trae la factura y
 *   crea la REC con crearTareaConteo('Recepcion', …), igual que hoy.
 *
 * SEGURIDAD
 *   Todas las funciones que la pantalla llama exigen el token de sesión: el
 *   usuario sale del token, no del navegador. Las internas terminan en «_».
 *   Las fotos de facturas quedan privadas en Drive y se muestran por el servidor.
 *
 * TRANSPORTE (propiedad TURNOS_TRANSPORTE)
 *   HTTP  (por omisión): UrlFetchApp contra TURNOS_URL con TURNOS_API_CLAVE.
 *   DRIVE (solo pruebas): una carpeta que sincroniza turnos/puente.py. Solo
 *   corre en el libro del clon; en cualquier otro libro sale con error.
 *
 * LAS REGLAS (validar, estados, lo pendiente, armar la REC) están en
 * Turnos_Logica.js como funciones puras, probadas con Node.
 */

var TURNOS_HOJA = 'WMS_Recepcion_Llegada';
// El libro del clon «WMS - CLON». El puente DRIVE no corre en ningún otro (producción incluida).
var TURNOS_LIBRO_CLON = '1sOyml0r3a_1GG6kvfThGUHFJO2GCjv7HgtA18ahyQrc';
var TURNOS_EXT = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp' };
var TURNOS_LIMITE_RECOGIDA_MS = 4 * 60 * 1000;   // el límite de Apps Script por ejecución es 6 min
// 15/10/2026: las fotos se bajan por partes. Una vuelta baja hasta este cupo; el turno entra a la cola
// desde la primera vuelta y lo que falte queda anotado en Fotos como {pendiente: true}.
var TURNOS_FOTOS_POR_VUELTA = 12, TURNOS_BYTES_POR_VUELTA = 12 * 1024 * 1024;

function _turnosProps_() {
  var p = PropertiesService.getScriptProperties();
  return {
    url: String(p.getProperty('TURNOS_URL') || '').replace(/\/+$/, ''),
    urlServicio: String(p.getProperty('TURNOS_URL_SERVICIO') || '').replace(/\/+$/, ''),   // 30/10: la que manda el servicio en cada vuelta (cambia sola con la IP)
    clave: p.getProperty('TURNOS_API_CLAVE') || '',
    horario: p.getProperty('TURNOS_HORARIO') || 'L-V 07:00-19:00',
    activo: String(p.getProperty('TURNOS_ACTIVO') || 'NO').toUpperCase().trim(),
    transporte: String(p.getProperty('TURNOS_TRANSPORTE') || 'HTTP').toUpperCase().trim(),
    puente: p.getProperty('TURNOS_PUENTE_CARPETA') || '',
    carpetaFotos: p.getProperty('DRIVE_FOLDER_ID') || '',
    proveedoresMin: parseInt(p.getProperty('TURNOS_PROVEEDORES_MIN'), 10) || 15,   // cada cuánto se manda la lista de proveedores
    cursor: parseInt(p.getProperty('TURNOS_CURSOR'), 10) || 0                      // hasta qué cambio del servicio se aplicó (HTTP)
  };
}

// ── La pestaña ───────────────────────────────────────────────────────────────
function _turnosHoja_() {
  var sh = getWmsSheet().getSheetByName(TURNOS_HOJA);
  if (!sh) throw new Error('Falta la pestaña ' + TURNOS_HOJA + '. Se crea con «Actualizar estructura» del menú WMS Admin.');
  return sh;
}

function _turnosLeer_() {
  var sh = _turnosHoja_(), v = sh.getDataRange().getValues(), enc = (v[0] || []).map(String), filas = [];
  // Corte 1.1: las columnas nuevas van al final; si la pestaña es anterior, se le agregan los encabezados que falten.
  var faltan = TURNOS_COLUMNAS.filter(function (c) { return enc.indexOf(c) < 0; });
  if (faltan.length && enc.length) {
    sh.getRange(1, enc.length + 1, 1, faltan.length).setValues([faltan]);
    enc = enc.concat(faltan);
  }
  for (var i = 1; i < v.length; i++) {
    if (v[i].join('') === '') continue;
    filas.push({ n: i + 1, crudo: v[i], o: turnosFilaAObjeto(enc, v[i]) });
  }
  return { sh: sh, enc: enc, filas: filas };
}

function _turnosBuscar_(datos, campo, valor) {
  var buscado = String(valor == null ? '' : valor).trim();
  if (!buscado) return null;
  for (var i = 0; i < datos.filas.length; i++) {
    if (String(datos.filas[i].o[campo]).trim() === buscado) return datos.filas[i];
  }
  return null;
}

function _turnosGuardar_(datos, fila, cambios) {
  var vals = turnosObjetoAFila(datos.enc, cambios, fila.crudo);
  datos.sh.getRange(fila.n, 1, 1, datos.enc.length).setValues([vals]);
  for (var k in cambios) fila.o[k] = cambios[k];
  fila.crudo = vals;
}

function _turnosAgregar_(datos, obj) {
  var vals = turnosObjetoAFila(datos.enc, obj, null);
  datos.sh.getRange(datos.sh.getLastRow() + 1, 1, 1, datos.enc.length).setValues([vals]);
}

function _turnosConBloqueo_(fn) {
  var l = LockService.getScriptLock();
  if (!l.tryLock(30000)) throw new Error('El WMS está ocupado. Intente de nuevo en unos segundos.');
  try { return fn(); } finally { l.releaseLock(); }
}

function _turnosJSON_(v, porOmision) {
  if (v && typeof v === 'object') return v;
  try { var r = JSON.parse(String(v || '')); return r == null ? porOmision : r; } catch (e) { return porOmision; }
}

function _turnosFecha_(v) {
  if (v instanceof Date) return isNaN(v.getTime()) ? null : v;
  if (!v) return null;
  var d = new Date(String(v).replace(' ', 'T'));
  return isNaN(d.getTime()) ? null : d;
}

function _turnosTxt_(v) { return String(v == null ? '' : v).replace(/^'/, '').trim(); }

function _turnosHoy_() { return Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd'); }

function _turnosHtml_(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// ── Sesión y permisos ────────────────────────────────────────────────────────
/** El usuario del token (no del navegador): id, nombre, rol, almacenes y vistas. */
function _turnosSesion_(token) {
  var raw = token ? CacheService.getScriptCache().get('wms_tok_' + String(token)) : null;
  if (!raw) throw new Error('La sesión venció: vuelva a entrar al WMS.');
  var s = JSON.parse(raw), id = String(s.id || '').trim();
  var v = getWmsSheet().getSheetByName(SHEET_USUARIOS).getDataRange().getValues();
  // Misma lectura que Auth.js: A id, B nombre, E rol, F activo, G vistas.
  var r = null;
  for (var i = 1; i < v.length; i++) if (String(v[i][0]).toUpperCase().trim() === id.toUpperCase()) { r = v[i]; break; }
  if (!r) throw new Error('Usuario no encontrado.');
  var activo = r[5];
  if (!activo || /^(FALSE|NO|0)$/i.test(String(activo).trim())) throw new Error('El usuario está inactivo.');
  var vistas = String(r[6] || '').toLowerCase().split(',').map(function (x) { return x.trim(); }).filter(String);
  if (!vistas.length) vistas = ['dashboard', 'recepcion', 'conteo', 'ciclico', 'logistica'];   // el mismo respaldo de Auth.js
  var rol = String(r[4] || '').toUpperCase().trim();
  return { id: String(r[0]).trim(), nombre: String(r[1] || r[0]), rol: rol, esAdmin: rol === 'ADMIN',
           almacenes: (s.almacenes || []).map(String), vistas: vistas };
}

function _turnosExigirAlmacen_(u, almacen) {
  var a = _turnosTxt_(almacen);
  if (TURNOS_ALMACENES.indexOf(a) < 0) throw new Error('El almacén ' + a + ' no recibe turnos.');
  if (u.esAdmin) return a;
  if (u.vistas.indexOf('recepcion') < 0) throw new Error('No tiene la vista de Recepción.');
  if (u.almacenes.indexOf(a) < 0) throw new Error('No tiene permiso en el almacén ' + a + '.');
  return a;
}

function _turnosNombres_() {
  var v = getWmsSheet().getSheetByName(SHEET_USUARIOS).getDataRange().getValues(), m = {};
  for (var i = 1; i < v.length; i++) m[String(v[i][0]).trim()] = String(v[i][1] || v[i][0]);
  return m;
}

/**
 * Corte 2 (F1): WMS_Usuarios para el servicio de recepción, SIN la contraseña (col C). Es una copia: el WMS sigue
 * siendo el dueño de los usuarios, roles y almacenes; el servicio agrega las funciones y el vínculo de Telegram.
 */
function _turnosUsuariosWMS_() {
  var v = getWmsSheet().getSheetByName(SHEET_USUARIOS).getDataRange().getValues(), enc = v[0] || [];
  var iCorreo = enc.map(function (h) { return String(h).toUpperCase().trim(); }).indexOf('EMAILNOTIFICACION');
  var lista = [];
  for (var i = 1; i < v.length; i++) {
    var r = v[i];
    if (String(r[0] == null ? '' : r[0]).trim() === '') continue;
    lista.push({ id: String(r[0]).trim(), nombre: String(r[1] || r[0]), almacenes: String(r[3] == null ? '' : r[3]), rol: String(r[4] || '').trim(),
                 activo: r[5] === true || String(r[5]).toUpperCase() === 'TRUE', vistas: String(r[6] || ''),
                 correo: iCorreo >= 0 ? String(r[iCorreo] || '') : '' });
  }
  return lista;
}

// ── Transportes ──────────────────────────────────────────────────────────────
function _turnosTransporte_(p) {
  if (p.transporte === 'DRIVE') {
    if (getWmsSheet().getId() !== TURNOS_LIBRO_CLON) {
      throw new Error('TURNOS_TRANSPORTE = DRIVE es un puente de pruebas y solo corre en el libro del clon. ' +
                      'Este libro es otro: no se recoge nada. Use HTTP.');
    }
    if (!p.puente) throw new Error('Falta la propiedad TURNOS_PUENTE_CARPETA (carpeta del puente).');
    return _turnosPorDrive_(p.puente);
  }
  if (p.transporte !== 'HTTP') throw new Error('TURNOS_TRANSPORTE debe ser HTTP o DRIVE (es «' + p.transporte + '»).');
  if (!p.url || !p.clave) throw new Error('Faltan las propiedades TURNOS_URL o TURNOS_API_CLAVE.');
  return _turnosPorHttp_(p.url, p.clave);
}

function _turnosPorHttp_(url, clave) {
  function pedir(metodo, ruta, cuerpo) {
    var op = { method: metodo, muteHttpExceptions: true, followRedirects: false, headers: { 'X-Turnos-Clave': clave } };
    if (cuerpo) { op.contentType = 'application/json'; op.payload = JSON.stringify(cuerpo); }
    return UrlFetchApp.fetch(url + ruta, op);
  }
  function detalle(r) {
    var j = _turnosJSON_(r.getContentText(), {});
    return (j && j.error && j.error.mensaje) ? ' (' + j.error.mensaje + ')' : '';
  }
  return {
    nombre: 'HTTP',
    listar: function (limite) {
      var r = pedir('get', '/api/v1/turnos?estado=nuevo&limite=' + limite);
      if (r.getResponseCode() !== 200) throw new Error('el servicio respondió HTTP ' + r.getResponseCode() + ' al listar' + detalle(r));
      return (_turnosJSON_(r.getContentText(), {}).turnos) || [];
    },
    /** Corte 1.1: una sola llamada por vuelta. carga = turnosCargaSincronizar(...) + {cursor, limite}. */
    sincronizar: function (carga) {
      var r = pedir('post', '/api/v1/sincronizar', carga);
      if (r.getResponseCode() !== 200) throw new Error('el servicio respondió HTTP ' + r.getResponseCode() + ' al sincronizar' + detalle(r));
      var j = _turnosJSON_(r.getContentText(), {});
      return { nuevos: j.nuevos || [], cambios: j.cambios || [], cursor: j.cursor || 0, avisos: j.avisos || [], ventanas: j.ventanas || null,
               copias: j.copias || [], atencion: j.atencion || null, oc_enlaces: j.oc_enlaces || null, motivos_diferencia: j.motivos_diferencia || null, decisiones: null,
               base_url: j.base_url || null, funciones: j.funciones || null };     // etapa 5 (E7): las funciones de recepción por usuario
    },
    /** Corte 3, C5: una decisión del módulo Diferencias; por HTTP el servicio contesta al momento con la fila. */
    decision: function (d) {
      var rutas = { decidir: '/api/v1/diferencias/' + encodeURIComponent(d.id) + '/decidir', aprobar: '/api/v1/ajustes/' + encodeURIComponent(d.id) + '/aprobar',
                    rechazar: '/api/v1/ajustes/' + encodeURIComponent(d.id) + '/rechazar', referencia: '/api/v1/ajustes/' + encodeURIComponent(d.id) + '/referencia',
                    tomar_investigacion: '/api/v1/investigaciones/' + encodeURIComponent(d.id) + '/tomar', cerrar_investigacion: '/api/v1/investigaciones/' + encodeURIComponent(d.id) + '/cerrar' };
      var r = pedir('post', rutas[d.accion], d), j = _turnosJSON_(r.getContentText(), {});
      if (r.getResponseCode() === 200 && j.ok) return { ok: true, mensaje: '', fila: j.diferencia || null, clave: d.clave };
      return { ok: false, mensaje: (j && j.error && j.error.mensaje) || ('el servicio respondió HTTP ' + r.getResponseCode()), clave: d.clave };
    },
    /** 29/10: revocar el QR de una OC; el servicio contesta al momento con la dirección nueva. */
    ocRevocar: function (d) {
      var r = pedir('post', '/api/v1/oc/revocar', { almacen: d.almacen, orden: d.id, usuario: d.usuario }), j = _turnosJSON_(r.getContentText(), {});
      if (r.getResponseCode() === 200 && j.ok) return { ok: true, mensaje: '', enlace: j.enlace, clave: d.clave };
      return { ok: false, mensaje: (j && j.error && j.error.mensaje) || ('el servicio respondió HTTP ' + r.getResponseCode()), clave: d.clave };
    },
    aplicadoCambio: function () { /* por HTTP basta con guardar el cursor */ },
    aplicadaCopia: function () { /* el acuse va en copias_aplicadas de la próxima sincronización */ },
    recFoto: function (recId, f) {
      var r = pedir('get', '/api/v1/recs/' + encodeURIComponent(recId) + '/fotos/' + encodeURIComponent(f.foto_id));
      if (r.getResponseCode() !== 200) throw new Error('foto de la REC: HTTP ' + r.getResponseCode());
      return r.getBlob();
    },
    evento: function (e) {
      var r = pedir('post', '/api/v1/turnos/' + encodeURIComponent(e.turno_id) + '/eventos', e);
      if (r.getResponseCode() !== 200) throw new Error('evento ' + e.tipo + ': HTTP ' + r.getResponseCode() + detalle(r));
    },
    proveedores: function (almacen, lista, generado) {
      var r = pedir('post', '/api/v1/proveedores', { almacen: String(almacen), generado: generado, proveedores: lista });
      if (r.getResponseCode() !== 200) throw new Error('proveedores del ' + almacen + ': HTTP ' + r.getResponseCode() + detalle(r));
    },
    usuarios: function (lista, generado) {
      var r = pedir('post', '/api/v1/usuarios', { generado: generado, usuarios: lista });
      if (r.getResponseCode() !== 200) throw new Error('usuarios: HTTP ' + r.getResponseCode() + detalle(r));
    },
    foto: function (t, f) {
      var r = pedir('get', '/api/v1/turnos/' + encodeURIComponent(t.id) + '/fotos/' + encodeURIComponent(f.id));
      if (r.getResponseCode() !== 200) throw new Error('foto: HTTP ' + r.getResponseCode());
      return r.getBlob();
    },
    confirmar: function (t, wmsId, pendientes) {
      var r = pedir('post', '/api/v1/turnos/' + encodeURIComponent(t.id) + '/confirmar', { wms_id: wmsId, fotos_pendientes: pendientes || [] });
      if (r.getResponseCode() !== 200) throw new Error('confirmar: HTTP ' + r.getResponseCode() + detalle(r));
    }
  };
}

/** Solo pruebas. La carpeta la llena turnos/puente.py (pendientes/, fotos/) y aquí se escribe confirmados/. */
function _turnosPorDrive_(carpetaId) {
  var raiz = DriveApp.getFolderById(carpetaId);
  function sub(nombre) {
    var it = raiz.getFoldersByName(nombre);
    if (!it.hasNext()) throw new Error('Falta la subcarpeta «' + nombre + '» del puente.');
    return it.next();
  }
  var pend = sub('pendientes'), fotos = sub('fotos'), conf = sub('confirmados');
  // Corte 1.1: las carpetas nuevas las crea el puente; si faltan (puente viejo) se crean aquí.
  function subOCrear(nombre) {
    var it = raiz.getFoldersByName(nombre);
    return it.hasNext() ? it.next() : raiz.createFolder(nombre);
  }
  function existe(carpeta, nombre) { return carpeta.getFilesByName(nombre).hasNext(); }
  /** Crea o reescribe un JSON; no toca el archivo si el contenido es el mismo (Drive no vuelve a sincronizar). */
  function escribir(carpeta, nombre, obj) {
    var cuerpo = JSON.stringify(obj), it = carpeta.getFilesByName(nombre);
    if (!it.hasNext()) { carpeta.createFile(nombre, cuerpo, 'application/json'); return true; }
    var f = it.next();
    if (f.getBlob().getDataAsString('UTF-8') === cuerpo) return false;
    f.setContent(cuerpo);
    return true;
  }
  function listar(limite) {
    var lista = [], it = pend.getFiles();
    while (it.hasNext()) {
      var f = it.next();
      if (!/\.json$/.test(f.getName())) continue;
      var t = _turnosJSON_(f.getBlob().getDataAsString('UTF-8'), null);
      if (!t || !t.id || existe(conf, t.id + '.json')) continue;      // a medio sincronizar, o ya confirmado
      lista.push(t);
    }
    lista.sort(function (a, b) { return String(a.llegada).localeCompare(String(b.llegada)); });
    return lista.slice(0, limite);
  }
  return {
    nombre: 'DRIVE',
    listar: listar,
    sincronizar: function (carga) {
      var estado = subOCrear('estado'), cambiosDir = subOCrear('cambios');
      escribir(estado, 'cola.json', { cola: carga.cola || {}, recs_abiertas: carga.recs_abiertas || {} });
      escribir(estado, 'copias.json', { aplicadas: carga.copias_aplicadas || [] });      // el puente las marca y retira sus archivos
      var cambios = [], it = cambiosDir.getFiles();
      while (it.hasNext()) {
        var f = it.next();
        if (!/\.json$/.test(f.getName())) continue;
        var c = _turnosJSON_(f.getBlob().getDataAsString('UTF-8'), null);
        if (c && c.tipo) { c._archivo = f; cambios.push(c); }
      }
      cambios.sort(function (a, b) { return (a.seq || 0) - (b.seq || 0); });
      var copias = [], ic = subOCrear('copias').getFiles();
      while (ic.hasNext()) {
        var fc = ic.next();
        if (!/\.json$/.test(fc.getName())) continue;
        var cc = _turnosJSON_(fc.getBlob().getDataAsString('UTF-8'), null);
        if (cc && cc.tipo) copias.push(cc);
      }
      copias.sort(function (a, b) { return (a.seq || 0) - (b.seq || 0); });
      var avisos = [], ventanas = null, atencion = null, ocEnlaces = null, motivosDif = null, decisiones = null, baseUrl = null, funciones = null, ia = estado.getFilesByName('avisos.json');
      if (ia.hasNext()) {
        var av = _turnosJSON_(ia.next().getBlob().getDataAsString('UTF-8'), {});
        avisos = av.avisos || []; ventanas = av.ventanas || null; atencion = av.atencion || null; ocEnlaces = av.oc_enlaces || null;
        motivosDif = av.motivos_diferencia || null; decisiones = av.decisiones || null; baseUrl = av.base_url || null; funciones = av.funciones || null;
      }
      return { nuevos: listar(carga.limite || 20), cambios: cambios, cursor: 0, avisos: avisos, ventanas: ventanas, copias: copias, atencion: atencion, oc_enlaces: ocEnlaces,
               motivos_diferencia: motivosDif, decisiones: decisiones, base_url: baseUrl, funciones: funciones };
    },
    /** Corte 3, C5: la decisión queda en decisiones/<clave>.json; el puente la aplica y deja el resultado en estado/avisos.json. */
    decision: function (d) {
      subOCrear('decisiones').createFile(String(d.clave || Utilities.getUuid()) + '.json', JSON.stringify(d), 'application/json');
      return { ok: null, enviada: true, clave: d.clave };
    },
    /** 29/10: revocar el QR de una OC por el puente: decisiones/<clave>.json con accion oc_revocar; la dirección nueva llega como copia oc.enlace. */
    ocRevocar: function (d) {
      subOCrear('decisiones').createFile(String(d.clave || Utilities.getUuid()) + '.json', JSON.stringify(d), 'application/json');
      return { ok: null, enviada: true, clave: d.clave };
    },
    aplicadoCambio: function (c) { if (c && c._archivo) { try { c._archivo.setTrashed(true); } catch (e) { /* ya no está */ } } },
    aplicadaCopia: function () { /* el acuse queda en estado/copias.json en la próxima vuelta; el puente retira el archivo */ },
    recFoto: function (recId, f) {
      var it = fotos.getFilesByName('rec_' + recId + '_' + f.foto_id + '.' + (TURNOS_EXT[f.tipo] || 'img'));
      if (!it.hasNext()) throw new Error('la foto de la REC todavía no está en el puente');
      return it.next().getBlob();
    },
    evento: function (e) { subOCrear('eventos').createFile(Utilities.getUuid() + '.json', JSON.stringify(e), 'application/json'); },
    proveedores: function (almacen, lista, generado) {
      escribir(subOCrear('proveedores'), String(almacen) + '.json', { almacen: String(almacen), generado: generado, proveedores: lista });
    },
    usuarios: function (lista, generado) {
      escribir(subOCrear('usuarios'), 'usuarios.json', { generado: generado, usuarios: lista });
    },
    foto: function (t, f) {
      var it = fotos.getFilesByName(t.id + '_' + f.id + '.' + (TURNOS_EXT[f.tipo] || 'img'));
      if (!it.hasNext()) throw new Error('la foto todavía no está en el puente');
      return it.next().getBlob();
    },
    confirmar: function (t, wmsId, pendientes) {
      // Con fotos pendientes la confirmación se reescribe en cada avance; el puente borra las fotos que ya no están en la lista.
      var cuerpo = JSON.stringify({ wms_id: wmsId, fotos_pendientes: pendientes || [] }), it = conf.getFilesByName(t.id + '.json');
      if (!it.hasNext()) { conf.createFile(t.id + '.json', cuerpo, 'application/json'); return; }
      var f = it.next();
      if (f.getBlob().getDataAsString('UTF-8') !== cuerpo) f.setContent(cuerpo);
    }
  };
}

function _turnosSha256_(blob) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, blob.getBytes())
    .map(function (b) { return ('0' + ((b + 256) % 256).toString(16)).slice(-2); }).join('');
}

// ── Recogida (disparador cada minuto) ────────────────────────────────────────
/**
 * Trae los turnos nuevos del servicio. Idempotente: un turno nunca se escribe dos veces
 * (se busca su ServicioID antes de bajar las fotos y otra vez dentro del bloqueo de escritura).
 */
function turnosRecoger(e) {
  var p = _turnosProps_();
  if (p.activo !== 'SI') return { omitido: 'TURNOS_ACTIVO no es SI' };
  var ahora = new Date();
  var dia = Number(Utilities.formatDate(ahora, SCRIPT_TIMEZONE, 'u')) % 7;      // 1 = lunes … 7 = domingo → 0
  if (!turnosEnHorario(p.horario, dia, Utilities.formatDate(ahora, SCRIPT_TIMEZONE, 'HH:mm'))) return { omitido: 'fuera de horario' };
  if (!_turnosTomarRecogida_()) return { omitido: 'otra recogida en curso' };
  var res = { vistos: 0, escritos: 0, confirmados: 0, fotosCompletadas: 0, cambios: 0, copias: 0, errores: [] };
  var cupo = { fotos: 0, bytes: 0, t0: Date.now() };          // el cupo de fotos de esta vuelta, compartido por todos los turnos
  try {
    _turnosHoja_();
    var tr = _turnosTransporte_(p);
    if (!p.carpetaFotos) throw new Error('Falta la propiedad DRIVE_FOLDER_ID (carpeta de las fotos).');
    var carpeta = DriveApp.getFolderById(p.carpetaFotos);
    res.fotosCompletadas = _turnosCompletarFotos_(tr, carpeta, cupo, res.errores);
    // Corte 1.1: una sola llamada: va el estado de la cola, vienen los turnos nuevos y los cambios del servicio.
    var carga = turnosCargaSincronizar(_turnosLeer_().filas.map(function (f) { return f.o; }), _turnosFechasCola_());
    carga.cursor = p.cursor;
    carga.limite = 20;
    // Corte 2: las REC manuales abiertas (lo pendiente por las dos vías) y el acuse de las copias ya aplicadas.
    carga.recs_abiertas = _turnosRecsAbiertasPorAlmacen_();
    carga.copias_aplicadas = _turnosCopiasAplicadas_();
    var sinc = tr.sincronizar(carga);
    if (sinc.atencion) PropertiesService.getScriptProperties().setProperty('TURNOS_ATENCION', JSON.stringify(sinc.atencion));
    // 30/10: la dirección del servicio viaja en cada vuelta (la PC cambia de IP): queda en TURNOS_URL_SERVICIO y manda sobre TURNOS_URL para los enlaces de las OC.
    var baseServicio = turnosBaseServicio(sinc.base_url);
    if (baseServicio && baseServicio !== p.urlServicio) PropertiesService.getScriptProperties().setProperty('TURNOS_URL_SERVICIO', baseServicio);
    res.cambios = _turnosAplicarCambios_(sinc.cambios || [], tr, res.errores);
    if (sinc.cursor && sinc.cursor !== p.cursor) PropertiesService.getScriptProperties().setProperty('TURNOS_CURSOR', String(sinc.cursor));
    CacheService.getScriptCache().put('turnos_avisos', JSON.stringify(sinc.avisos || []), 21600);
    // Las ventanas P90 por proveedor (llegadas.json del servicio): las usa la publicación de proveedores para las esperadas.
    if (sinc.ventanas) CacheService.getScriptCache().put('turnos_ventanas', JSON.stringify(sinc.ventanas), 21600);
    // Corte 3, C2: los enlaces de las OC con QR ({almacén: {orden: url}}), para el módulo «Imprimir OC».
    // Corte 3, C5: los motivos de las diferencias (para decidir) y, por el puente, el resultado de cada decisión enviada.
    if (sinc.motivos_diferencia) CacheService.getScriptCache().put('turnos_motivos_dif', JSON.stringify(sinc.motivos_diferencia), 21600);
    // Etapa 5 (E7, D1): las funciones de recepción por usuario ({usuario_id: [{funcion, almacenes}]}): quién decide, aprueba o investiga en Diferencias.
    if (sinc.funciones) CacheService.getScriptCache().put('turnos_funciones', JSON.stringify(sinc.funciones), 21600);
    if (sinc.decisiones) CacheService.getScriptCache().put('turnos_decisiones', JSON.stringify(sinc.decisiones), 21600);
    var lista = sinc.nuevos || [];
    res.vistos = lista.length;
    for (var i = 0; i < lista.length; i++) {
      if (_turnosSinTiempo_(cupo)) { res.errores.push('se cortó por tiempo; sigue en la próxima vuelta'); break; }
      var t = lista[i];
      try {
        var r = _turnosRecogerUno_(tr, carpeta, t, cupo);
        if (r.escrito) res.escritos++;
        tr.confirmar(t, r.turnoId, r.pendientes);
        res.confirmados++;
      } catch (err) {
        res.errores.push('turno ' + (t.numero || '?') + ' del ' + (t.almacen || '?') + ': ' + err.message);
      }
    }
    // Corte 2: las copias del servicio (la REC y el turno atendidos en la mini app), después de los turnos nuevos: así la fila ya existe.
    res.copias = _turnosAplicarCopias_(sinc.copias || [], tr, carpeta, res.errores);
    _turnosAnotarRecogida_(tr.nombre, res.errores[0] || '');
  } catch (err) {
    res.errores.push(err.message);
    _turnosAnotarRecogida_(p.transporte, err.message);
  } finally {
    _turnosSoltarRecogida_();
  }
  return res;
}

/** Hoy y ayer: lo que va en la sincronización (un turno de anoche puede seguir abierto a primera hora). */
function _turnosFechasCola_() {
  var hoy = new Date();
  return [Utilities.formatDate(hoy, SCRIPT_TIMEZONE, 'yyyy-MM-dd'), Utilities.formatDate(new Date(hoy.getTime() - 86400000), SCRIPT_TIMEZONE, 'yyyy-MM-dd')];
}

/**
 * Los cambios que nacieron en el servicio (la salida por QR, «me voy»): se aplican a la fila si todavía
 * corresponden; la salida llega además a la REC (col. M) y al historial de Logística. Devuelve cuántos aplicó.
 */
function _turnosAplicarCambios_(cambios, tr, errores) {
  var n = 0;
  cambios.forEach(function (c) {
    try {
      var aplicado = _turnosConBloqueo_(function () {
        var datos = _turnosLeer_(), f = _turnosBuscar_(datos, 'ServicioID', c.turno_id) || _turnosBuscar_(datos, 'TurnoID', c.wms_id);
        if (!f) return null;
        var cambiosFila = turnosAplicarCambio(f.o, c);
        if (!cambiosFila) return null;
        _turnosGuardar_(datos, f, cambiosFila);
        return { o: f.o, tipo: c.tipo };
      });
      if (aplicado) {
        n++;
        if (aplicado.tipo === 'salida' && _turnosTxt_(aplicado.o.ConteoID)) _turnosSalidaREC_(_turnosTxt_(aplicado.o.ConteoID), aplicado.o);
      }
      tr.aplicadoCambio(c);
    } catch (err) {
      errores.push('cambio ' + (c.tipo || '?') + ' del turno ' + (c.numero || c.turno_id || '?') + ': ' + err.message);
    }
  });
  return n;
}

/**
 * La hora de salida del turno llega a la REC: a la columna M de la cabecera (la L no se toca, es el
 * contador de recuentos) y al historial de Logística: a la última fila de esa REC, o a una fila nueva
 * con los datos del turno si Logística todavía no guardó nada.
 */
function _turnosSalidaREC_(conteoId, o) {
  var salida = _turnosFecha_(o.HoraSalida);
  if (!salida) return;
  var hhmm = Utilities.formatDate(salida, SCRIPT_TIMEZONE, 'HH:mm');
  var ss = getWmsSheet(), shH = ss.getSheetByName(SHEET_HEADER), h = shH.getDataRange().getValues(), fila = null;
  for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(conteoId)) { fila = i; break; }
  if (fila === null) return;
  if (!String(h[fila][12] || '').trim()) shH.getRange(fila + 1, 13).setValue(hhmm);
  var shHist = ss.getSheetByName(SHEET_HISTORIAL_LOG);
  if (!shHist) return;
  var v = shHist.getDataRange().getValues(), ultima = -1;
  for (var k = 1; k < v.length; k++) if (String(v[k][1]) === String(conteoId)) ultima = k;
  if (ultima >= 0) {
    if (!String(v[ultima][9] || '').trim()) shHist.getRange(ultima + 1, 10).setValue(hhmm);
    return;
  }
  var llegada = _turnosFecha_(o.HoraLlegada), referencia = String(h[fila][3] || ''), partes = referencia.split(' - ');
  shHist.appendRow([new Date(), conteoId, referencia, partes.length >= 2 ? partes[1] : 'General', h[fila][4],
                    'Turno ' + _turnosTxt_(o.NumeroTurno) + (String(o.SalidaOrigen || '') === 'QR' ? ' (salida por QR)' : ''),
                    _turnosPlacaTexto_({ placa: _turnosTxt_(o.Placa), placaMotivo: String(o.PlacaMotivo || ''), placaMotivoTexto: String(o.PlacaMotivoTexto || '') }),
                    String(o.Chofer || ''), llegada ? Utilities.formatDate(llegada, SCRIPT_TIMEZONE, 'HH:mm') : '', hhmm,
                    _turnosTxt_(o.FacturaProveedor), '', '', '', '', '']);
}

/** Avisa al servicio de una acción del WMS (llamado, espera, atendido, rechazado, cancelado, salida). Nunca lanza: la acción ya está hecha. */
function _turnosAvisar_(o, tipo, hora, usuarioId, extra) {
  var e = turnosEvento(o || {}, tipo, hora, usuarioId, extra);
  if (!e) return false;
  try {
    var p = _turnosProps_();
    if (p.activo !== 'SI') return false;
    _turnosTransporte_(p).evento(e);
    return true;
  } catch (err) {
    _turnosAnotarRecogida_('evento', 'evento ' + tipo + ': ' + err.message);
    return false;
  }
}

// ── Publicación de proveedores (disparador propio, cada TURNOS_PROVEEDORES_MIN) ──────────────────────
/**
 * Manda al servicio, por almacén, los proveedores con OC abierta: cuántas OC, líneas y unidades les faltan
 * (para la duración estimada) y sus OC recientes con los productos principales (llegadas probables, D14).
 * Va en su propio disparador y con su propio candado: no retrasa la recogida de cada minuto (la vuelta del
 * 15/10 tardó 53 s por esto). Dos consultas por almacén: el resumen por proveedor (unas 30 filas) y el detalle
 * solo de las OC de los últimos 30 días; de esas, la mercancía va si la OC está dentro de la ventana P90 del
 * proveedor (las ventanas las manda el servicio en la sincronización).
 */
function turnosPublicarProveedores() {
  var p = _turnosProps_();
  if (p.activo !== 'SI') return { omitido: 'TURNOS_ACTIVO no es SI' };
  var ahora = new Date();
  var dia = Number(Utilities.formatDate(ahora, SCRIPT_TIMEZONE, 'u')) % 7;
  if (!turnosEnHorario(p.horario, dia, Utilities.formatDate(ahora, SCRIPT_TIMEZONE, 'HH:mm'))) return { omitido: 'fuera de horario' };
  var cache = CacheService.getScriptCache();
  if (cache.get('turnos_publicando')) return { omitido: 'otra publicación en curso' };
  cache.put('turnos_publicando', String(Date.now()), 300);
  var res = { listas: 0, almacenes: {}, errores: [] };
  try {
    var tr = _turnosTransporte_(p), cfg = getDbConfig_(), hoy = _turnosHoy_(), generado = ahora.toISOString();
    var ventanas = _turnosJSON_(cache.get('turnos_ventanas'), null), desde = turnosRestarDias(hoy, TURNOS_ESPERADAS_DIAS);
    TURNOS_ALMACENES.forEach(function (alm) {
      var t0 = Date.now(), medida = {};
      try {
        var resumen = ejecutarConsultaSQL_(turnosSqlProveedoresResumen(cfg.dbDpe, alm));
        medida.msResumen = Date.now() - t0;
        var t1 = Date.now(), recientes = turnosLineasDesdeSQL(ejecutarConsultaSQL_(turnosSqlOCsAbiertas(cfg.dbDpe, alm, desde)));
        medida.msRecientes = Date.now() - t1;
        var lista = turnosArmarProveedores(resumen, recientes, hoy, ventanas);
        var t2 = Date.now();
        tr.proveedores(alm, lista, generado);
        medida.msEnvio = Date.now() - t2;
        medida.proveedores = lista.length;
        medida.lineasRecientes = recientes.length;
        medida.conEsperadas = lista.filter(function (x) { return x.esperadas.length; }).length;
        res.listas++;
      } catch (err) {
        res.errores.push('proveedores del ' + alm + ': ' + err.message);
      }
      medida.msTotal = Date.now() - t0;
      res.almacenes[alm] = medida;
    });
    // Corte 2 (F1): la copia de WMS_Usuarios, sin contraseñas, en el mismo disparador.
    try {
      var usuarios = _turnosUsuariosWMS_();
      tr.usuarios(usuarios, generado);
      res.usuarios = usuarios.length;
    } catch (err) {
      res.errores.push('usuarios: ' + err.message);
    }
    cache.put('turnos_prov_pub', String(Date.now()), 21600);
  } catch (err) {
    res.errores.push(err.message);
  } finally {
    cache.remove('turnos_publicando');
  }
  if (res.errores.length) _turnosAnotarRecogida_('proveedores', res.errores[0]);
  return res;
}

/** Para correr desde el editor: publica las listas y deja los tiempos por almacén en el registro. */
function turnosProbarProveedores() {
  var r = turnosPublicarProveedores();
  if (typeof Logger !== 'undefined') Logger.log('Proveedores: ' + JSON.stringify(r));
  return r;
}

/** Los minutos del disparador de proveedores: Apps Script solo acepta 1, 5, 10, 15 o 30. */
function _turnosMinutosDisparador_(min) {
  var permitidos = [1, 5, 10, 15, 30], m = parseInt(min, 10) || 15, mejor = 15;
  permitidos.forEach(function (x) { if (Math.abs(x - m) < Math.abs(mejor - m)) mejor = x; });
  return mejor;
}

function _turnosRecogerUno_(tr, carpeta, t, cupo) {
  if (!t || !t.id) throw new Error('turno sin id');
  if (TURNOS_ALMACENES.indexOf(String(t.almacen)) < 0) throw new Error('el almacén ' + t.almacen + ' no recibe turnos');
  var previo = _turnosBuscar_(_turnosLeer_(), 'ServicioID', t.id);
  if (previo) return { turnoId: previo.o.TurnoID, escrito: false, pendientes: _turnosFotosPendientes_(previo.o.Fotos) };
  var todas = (t.fotos || []).map(function (f, i) { return { f: f, i: i }; });
  var bajada = _turnosBajarFotos_(tr, carpeta, t, todas, cupo);
  var fotos = todas.map(function (p) {
    var h = bajada.hechas.filter(function (x) { return x.i === p.i; })[0];
    return h ? h.foto : _turnosFotoPendiente_(p.f);
  });
  return _turnosConBloqueo_(function () {
    var datos = _turnosLeer_(), otra = _turnosBuscar_(datos, 'ServicioID', t.id);
    if (otra) {                                  // otra recogida lo escribió mientras se bajaban las fotos
      bajada.archivos.forEach(function (a) { try { a.setTrashed(true); } catch (x) { /* nada */ } });
      return { turnoId: otra.o.TurnoID, escrito: false, pendientes: _turnosFotosPendientes_(otra.o.Fotos) };
    }
    var id = Utilities.getUuid(), ahora = new Date();
    _turnosAgregar_(datos, turnosFilaDesdeServicio(t, id, fotos, ahora));
    SpreadsheetApp.flush();
    return { turnoId: id, escrito: true, pendientes: _turnosFotosPendientes_(fotos) };
  });
}

function _turnosSinTiempo_(cupo) { return Date.now() - cupo.t0 > TURNOS_LIMITE_RECOGIDA_MS; }

/** ¿Cabe otra foto en esta vuelta? La primera siempre cabe; después manda el cupo de cantidad, de peso y de tiempo. */
function _turnosCupoLleno_(cupo, bytes) {
  if (!cupo.fotos) return false;
  return cupo.fotos >= TURNOS_FOTOS_POR_VUELTA || cupo.bytes + (Number(bytes) || 0) > TURNOS_BYTES_POR_VUELTA || _turnosSinTiempo_(cupo);
}

/** Lo que queda anotado en Fotos mientras una foto no se ha bajado: sin id de Drive, con el id del servicio. */
function _turnosFotoPendiente_(f) {
  return { id: '', pendiente: true, servicioId: f.id, tipo: f.tipo || '', bytes: f.bytes || 0, sha256: f.sha256 || '', nombre: '' };
}

/** Los ids (del servicio) de las fotos pendientes de un JSON Fotos. */
function _turnosFotosPendientes_(fotos) {
  return _turnosJSON_(fotos, []).filter(function (f) { return f && f.pendiente; }).map(function (f) { return String(f.servicioId || ''); });
}

/**
 * Baja a Drive las fotos de `pendientes` ([{f: foto del servicio, i: posición}]) hasta llenar el cupo.
 * Si una foto falla, se borra lo que esta llamada creó y se vuelve a lanzar el error.
 * Devuelve {hechas: [{i, foto}], archivos}.
 */
function _turnosBajarFotos_(tr, carpeta, t, pendientes, cupo) {
  var hechas = [], archivos = [];
  try {
    for (var k = 0; k < pendientes.length; k++) {
      var p = pendientes[k], f = p.f;
      if (_turnosCupoLleno_(cupo, f.bytes)) break;
      var blob = tr.foto(t, f);
      if (f.sha256 && _turnosSha256_(blob) !== f.sha256) throw new Error('la foto ' + (p.i + 1) + ' llegó incompleta');
      var nombre = 'LLEGADA_' + t.fecha + '_' + t.almacen + '-' + t.numero + '_' + (p.i + 1) + '.' + (TURNOS_EXT[f.tipo] || 'img');
      var archivo = carpeta.createFile(blob.setName(nombre));
      // Fotos de facturas (datos fiscales del proveedor): sin enlace público (D3). Se ven por turnoFoto().
      try { archivo.setSharing(DriveApp.Access.PRIVATE, DriveApp.Permission.NONE); } catch (err) { /* hereda la carpeta */ }
      archivos.push(archivo);
      cupo.fotos++;
      cupo.bytes += blob.getBytes().length;
      hechas.push({ i: p.i, foto: { id: archivo.getId(), url: archivo.getUrl(), nombre: nombre, bytes: f.bytes || 0, sha256: f.sha256 || '', servicioId: f.id } });
    }
  } catch (err) {
    archivos.forEach(function (a) { try { a.setTrashed(true); } catch (x) { /* nada */ } });
    throw err;
  }
  return { hechas: hechas, archivos: archivos };
}

/**
 * Las fotos que quedaron pendientes en vueltas anteriores se bajan primero, dentro del cupo de la
 * vuelta. Cada avance se guarda en la fila y se reconfirma al servicio con las que faltan.
 * Devuelve cuántas fotos bajó.
 */
function _turnosCompletarFotos_(tr, carpeta, cupo, errores) {
  var datos = _turnosLeer_(), n = 0;
  for (var i = 0; i < datos.filas.length; i++) {
    var o = datos.filas[i].o, lista = _turnosJSON_(o.Fotos, []);
    var pend = lista.map(function (f, k) { return { f: f, i: k }; }).filter(function (p) { return p.f && p.f.pendiente; });
    if (!pend.length) continue;
    if (_turnosCupoLleno_(cupo, pend[0].f.bytes)) break;
    var t = { id: _turnosTxt_(o.ServicioID), almacen: _turnosTxt_(o.Almacen), numero: _turnosTxt_(o.NumeroTurno),
              fecha: o.FechaTurno instanceof Date ? Utilities.formatDate(o.FechaTurno, SCRIPT_TIMEZONE, 'yyyy-MM-dd') : _turnosTxt_(o.FechaTurno) };
    var turnoId = String(o.TurnoID);
    try {
      var bajada = _turnosBajarFotos_(tr, carpeta, t, pend.map(function (p) {
        return { f: { id: p.f.servicioId, tipo: p.f.tipo, bytes: p.f.bytes, sha256: p.f.sha256 }, i: p.i };
      }), cupo);
      if (!bajada.hechas.length) break;
      var restantes = _turnosConBloqueo_(function () {
        var d2 = _turnosLeer_(), f2 = _turnosBuscar_(d2, 'TurnoID', turnoId);
        if (!f2) throw new Error('la fila del turno ya no está');
        var actual = _turnosJSON_(f2.o.Fotos, []);
        bajada.hechas.forEach(function (h) { actual[h.i] = h.foto; });
        _turnosGuardar_(d2, f2, { Fotos: JSON.stringify(actual), Actualizado: new Date() });
        return _turnosFotosPendientes_(actual);
      });
      n += bajada.hechas.length;
      tr.confirmar(t, turnoId, restantes);
    } catch (err) {
      errores.push('fotos del turno ' + t.numero + ' del ' + t.almacen + ': ' + err.message);
    }
  }
  return n;
}

/** Una sola recogida a la vez, sin retener el bloqueo de escritura mientras se bajan fotos. */
function _turnosTomarRecogida_() {
  return _turnosConBloqueo_(function () {
    var c = CacheService.getScriptCache();
    if (c.get('turnos_recogiendo')) return false;
    c.put('turnos_recogiendo', String(Date.now()), 300);
    return true;
  });
}

function _turnosSoltarRecogida_() { CacheService.getScriptCache().remove('turnos_recogiendo'); }

function _turnosAnotarRecogida_(transporte, error) {
  var c = CacheService.getScriptCache(), previo = _turnosJSON_(c.get('turnos_estado'), {}), ahora = new Date().toISOString();
  c.put('turnos_estado', JSON.stringify({
    transporte: transporte, cuando: ahora, ultimaOk: error ? (previo.ultimaOk || '') : ahora, ultimoError: error || ''
  }), 21600);
}

function _turnosEstadoServicio_() {
  var p = _turnosProps_(), e = _turnosJSON_(CacheService.getScriptCache().get('turnos_estado'), {});
  return { activo: p.activo === 'SI', transporte: p.transporte, horario: p.horario, ultimaOk: e.ultimaOk || '', ultimoError: e.ultimoError || '', cuando: e.cuando || '' };
}

/**
 * Deja el disparador como dice TURNOS_ACTIVO: con SI lo instala (cada minuto), con otra cosa lo
 * quita. Idempotente: llamarla de más solo alinea el disparador con la propiedad.
 */
function turnosSincronizarDisparador() {
  var p = _turnosProps_(), todos = ScriptApp.getProjectTriggers();
  var recoger = todos.filter(function (t) { return t.getHandlerFunction() === 'turnosRecoger'; });
  var publicar = todos.filter(function (t) { return t.getHandlerFunction() === 'turnosPublicarProveedores'; });
  var msg;
  if (p.activo === 'SI') {
    recoger.slice(1).forEach(function (t) { ScriptApp.deleteTrigger(t); });
    if (!recoger.length) ScriptApp.newTrigger('turnosRecoger').timeBased().everyMinutes(1).create();
    // La lista de proveedores va aparte (corte 1.1, 15/10): no retrasa la recogida.
    var cada = _turnosMinutosDisparador_(p.proveedoresMin);
    publicar.forEach(function (t) { ScriptApp.deleteTrigger(t); });        // se recrea por si cambió TURNOS_PROVEEDORES_MIN
    ScriptApp.newTrigger('turnosPublicarProveedores').timeBased().everyMinutes(cada).create();
    msg = 'Disparadores de turnos activos: recogida cada minuto y proveedores cada ' + cada + ' min, horario ' + p.horario + ', transporte ' + p.transporte + '.';
  } else {
    recoger.concat(publicar).forEach(function (t) { ScriptApp.deleteTrigger(t); });
    msg = 'Disparadores de turnos retirados (TURNOS_ACTIVO no es SI).';
  }
  if (typeof Logger !== 'undefined') Logger.log(msg);      // el editor no muestra lo que devuelve una función: solo el registro
  return msg;
}

/**
 * Para correr desde el editor de Apps Script: hace una recogida y deja el resultado en el
 * «Registro de ejecución» (lo que devuelve una función no se ve ahí). Debe terminar con errores: [].
 */
function turnosProbarRecogida() {
  var p = _turnosProps_();
  var r = turnosRecoger();
  if (typeof Logger !== 'undefined') {
    Logger.log('Propiedades: transporte ' + p.transporte + ', activo ' + p.activo + ', horario ' + p.horario +
               ', carpeta del puente ' + (p.puente ? 'sí' : 'NO') + ', carpeta de fotos ' + (p.carpetaFotos ? 'sí' : 'NO') + ', cada ' + p.proveedoresMin + ' min la lista de proveedores.');
    Logger.log('Recogida: ' + JSON.stringify(r));
    Logger.log('Estado del servicio: ' + JSON.stringify(_turnosEstadoServicio_()));
  }
  return r;
}

// ── Corte 2 (F2, 19/10/2026): la atención en la mini app y las copias del servicio ───────────────────────────
/** Dónde se atiende cada almacén según el servicio (lo manda en cada sincronización): 'wms' o 'miniapp'. */
function _turnosModoAtencion_(almacen) {
  var m = _turnosJSON_(PropertiesService.getScriptProperties().getProperty('TURNOS_ATENCION'), {});
  return (m && m[_turnosTxt_(almacen)]) === 'miniapp' ? 'miniapp' : 'wms';
}

/** Con el almacén en la mini app, los turnos que vinieron del servicio no se tocan aquí. Los manuales (sin QR) sí: el servicio no los conoce. */
function _turnosExigirModoWms_(o) {
  if (_turnosTxt_(o.ServicioID) && _turnosModoAtencion_(o.Almacen) === 'miniapp') {
    throw new Error('El almacén ' + _turnosTxt_(o.Almacen) + ' se atiende en la mini app de recepción: aquí la cola es de solo lectura.');
  }
}

/**
 * ¿Esta REC (o la REC padre de este recuento) la lleva el servicio? Entonces aquí es de solo lectura: el conteo,
 * las fotos, los cierres y la referencia del SIC se hacen en la mini app y llegan como copias. Devuelve el mensaje o null.
 */
function turnosBloqueoREC_(conteoId) {
  var id = _turnosTxt_(conteoId);
  if (!id) return null;
  var mapa = _turnosDeRECs_();
  // F7: la raíz se sigue por ConteoPadreID con turnosRaizServicio (pura, probada en Node); el Header solo se lee si el id no está en el mapa.
  var h = mapa[id] ? null : getWmsSheet().getSheetByName(SHEET_HEADER).getDataRange().getValues();
  if (!turnosRaizServicio(id, mapa, h)) return null;
  return 'La ' + id + ' la lleva el servicio de recepción (mini app): aquí es de solo lectura. El conteo, las fotos y el cierre se hacen allá.';
}

/** Los seq de las copias ya aplicadas (los últimos 200): se acusan en cada sincronización; el servicio ignora los repetidos. */
function _turnosCopiasAplicadas_() {
  var l = _turnosJSON_(PropertiesService.getScriptProperties().getProperty('TURNOS_COPIAS_APLICADAS'), []);
  return Array.isArray(l) ? l : [];
}

function _turnosAnotarCopiasAplicadas_(seqs) {
  var l = _turnosCopiasAplicadas_();
  seqs.forEach(function (x) { if (l.indexOf(x) < 0) l.push(x); });
  PropertiesService.getScriptProperties().setProperty('TURNOS_COPIAS_APLICADAS', JSON.stringify(l.slice(-200)));
}

/** Las REC manuales abiertas por almacén (recs_abiertas de la sincronización): las del servicio no van, ya las tiene. */
function _turnosRecsAbiertasPorAlmacen_() {
  var ss = getWmsSheet(), h = ss.getSheetByName(SHEET_HEADER).getDataRange().getValues(), d = ss.getSheetByName(SHEET_DETALLE).getDataRange().getValues();
  var mapa = _turnosDeRECs_(), salida = {};
  var esDelServicio = function (id) { var m = mapa[id]; return !!(m && m.atendidoEn === TURNOS_ATENDIDO_EN_SERVICIO); };
  TURNOS_ALMACENES.forEach(function (alm) { salida[alm] = turnosRecsAbiertas(h, d, alm, esDelServicio); });
  return salida;
}

/** Aplica las copias del servicio (en orden) y acusa las aplicadas. Devuelve cuántas aplicó. */
function _turnosAplicarCopias_(copias, tr, carpeta, errores) {
  var n = 0, hechas = [];
  (copias || []).forEach(function (c) {
    try {
      var r = _turnosConBloqueo_(function () { return _turnosAplicarCopia_(c, tr, carpeta); });
      if (r.aplicada) { n++; hechas.push(Number(c.seq)); tr.aplicadaCopia(c); }
      if (r.nota) errores.push('copia ' + (c.tipo || '?') + ' ' + (c.seq || '') + ': ' + r.nota);
    } catch (err) {
      errores.push('copia ' + (c.tipo || '?') + ' ' + (c.seq || '') + ' (' + (c.rec_id || c.turno_id || '?') + '): ' + err.message);
    }
  });
  if (hechas.length) { _turnosAnotarCopiasAplicadas_(hechas); SpreadsheetApp.flush(); }
  return n;
}

/**
 * Una copia. Idempotente: la REC no se escribe dos veces, el estado del turno se vuelve a poner igual, una foto ya bajada no se repite.
 *   rec.crear     la REC entera (Header + Detalle con DetalleID del servicio) y la fila del turno (ConteoID, Atendido, OC_JSON, Productos_JSON)
 *   turno.estado  la fila del turno (atención, espera, rechazado, cancelado, quién lo tiene)
 *   rec.cancelar  la REC a Cancelado con su motivo
 *   rec.fotos     las fotos nuevas de la REC (avería, conduce) a Drive y a Transporte_Datos.fotos
 */
function _turnosAplicarCopia_(c, tr, carpeta) {
  var ss = getWmsSheet(), ahora = new Date(), datos = c.datos || {};
  var hoja = _turnosLeer_(), f = c.turno_id ? _turnosBuscar_(hoja, 'ServicioID', c.turno_id) : null;
  if (c.tipo === 'rec.crear') {
    var shH = ss.getSheetByName(SHEET_HEADER), h = shH.getDataRange().getValues(), existe = false;
    for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(datos.rec_id)) { existe = true; break; }
    if (!existe) {
      var transporte = {};
      for (var k in (datos.transporte || {})) transporte[k] = datos.transporte[k];
      // Las fotos de la factura las tiene esta hoja (las bajó al recoger el turno): van a la REC como en _turnosCompletarREC_.
      var delTurno = f ? _turnosJSON_(f.o.Fotos, []).map(function (x) { return x && x.url; }).filter(String) : [];
      transporte.fotos = delTurno.concat(transporte.fotos || []);
      shH.appendRow(turnosHeaderDesdeCopia(c, transporte));
      var filas = turnosDetalleDesdeCopia(c), shD = ss.getSheetByName(SHEET_DETALLE);
      if (filas.length) shD.getRange(shD.getLastRow() + 1, 1, filas.length, filas[0].length).setValues(filas);
    }
    if (f) _turnosGuardar_(hoja, f, turnosFilaDesdeCopia(c, ahora));
    return { aplicada: true, nota: f ? '' : 'el turno ' + c.turno_id + ' no está en esta hoja; la REC se escribió igual' };
  }
  if (c.tipo === 'turno.estado') {
    if (!f) return { aplicada: true, nota: 'el turno ' + c.turno_id + ' no está en esta hoja' };
    _turnosGuardar_(hoja, f, turnosFilaDesdeCopia(c, ahora));
    return { aplicada: true };
  }
  if (c.tipo === 'rec.cancelar') {
    var shH2 = ss.getSheetByName(SHEET_HEADER), h2 = shH2.getDataRange().getValues();
    for (var j = 1; j < h2.length; j++) {
      if (String(h2[j][0]) !== String(datos.rec_id)) continue;
      if (!/^Cancelad/.test(String(h2[j][5]))) {
        var cierre = datos.fecha_cierre ? new Date(datos.fecha_cierre) : ahora;
        shH2.getRange(j + 1, 6).setValue('Cancelado');
        shH2.getRange(j + 1, 9).setValue(isNaN(cierre.getTime()) ? ahora : cierre);
        shH2.getRange(j + 1, 10).setValue('CANCELADO (servicio de recepción): ' + String(datos.motivo || ''));
      }
      return { aplicada: true };
    }
    return { aplicada: true, nota: 'la ' + datos.rec_id + ' no está en el Header' };
  }
  if (c.tipo === 'rec.fotos') return _turnosFotosREC_(c, tr, carpeta);
  if (c.tipo === 'conteo.foto_sic' || c.tipo === 'conteo.capturado') return _turnosAplicarConteo_(c);
  if (c.tipo === 'rct.crear') {
    var shH3 = ss.getSheetByName(SHEET_HEADER), h3 = shH3.getDataRange().getValues();
    for (var k2 = 1; k2 < h3.length; k2++) if (String(h3[k2][0]) === String(datos.conteo_id)) return { aplicada: true };
    shH3.appendRow(turnosHeaderRecuentoDesdeCopia(c));
    var filasR = turnosDetalleRecuentoDesdeCopia(c), shD3 = ss.getSheetByName(SHEET_DETALLE);
    if (filasR.length) shD3.getRange(shD3.getLastRow() + 1, 1, filasR.length, filasR[0].length).setValues(filasR);
    return { aplicada: true };
  }
  if (c.tipo === 'conteo.cerrado_ajuste' || c.tipo === 'conteo.referencia_sic' || c.tipo === 'conteo.investigacion') return _turnosAplicarHeaderConteo_(c);
  if (c.tipo === 'rec.llegada') return _turnosAplicarLlegada_(c);
  if (c.tipo === 'rec.entrega') return _turnosHistorialDesdeCopia_(c, null, null);
  if (c.tipo === 'rec.entrada_erp') return _turnosAplicarEntradaERP_(c);
  if (c.tipo === 'diferencia.fila') return _turnosAplicarDiferencia_(c);
  if (c.tipo === 'oc.enlace') return _turnosAplicarOcEnlace_(c);
  if (c.tipo === 'rec.no_esperado') {
    var shD5 = ss.getSheetByName(SHEET_DETALLE), d5 = shD5.getDataRange().getValues(), por5 = {};
    for (var j5 = 1; j5 < d5.length; j5++) if (String(d5[j5][1]) === String(datos.rec_id)) por5[String(d5[j5][0]).trim()] = j5 + 1;
    (datos.lineas || []).forEach(function (l) { var r5 = por5[String(l.detalle_id)]; if (r5) shD5.getRange(r5, 12).setValue(String(l.comentario || '')); });
    return { aplicada: true };
  }
  return { aplicada: true, nota: 'tipo de copia desconocido (' + c.tipo + '): esta versión del WMS no lo aplica' };
}

/**
 * Corte 2 (F5). Lo recibido en la llegada: Detalle Q (Cantidad_Recibida_Logistica) y K (Cantidad_Averiada) por DetalleID,
 * el conduce en Transporte_Datos.docs y la fila del historial de Logística (las 16 columnas de guardarLogisticaAlmacen).
 */
function _turnosAplicarLlegada_(c) {
  var datos = c.datos || {}, ss = getWmsSheet(), shH = ss.getSheetByName(SHEET_HEADER), shD = ss.getSheetByName(SHEET_DETALLE);
  var h = shH.getDataRange().getValues(), fila = -1;
  for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(datos.rec_id)) { fila = i; break; }
  if (fila < 0) return { aplicada: true, nota: 'la ' + datos.rec_id + ' no está en el Header: lo recibido no se escribió' };
  var d = shD.getDataRange().getValues(), por = {};
  for (var j = 1; j < d.length; j++) if (String(d[j][1]) === String(datos.rec_id)) por[String(d[j][0]).trim()] = j + 1;
  (datos.lineas || []).forEach(function (l) {
    var r = por[String(l.detalle_id)];
    if (!r) return;
    shD.getRange(r, 17).setValue(Number(l.recibido) || 0);
    shD.getRange(r, 11).setValue(Number(l.averiado) || 0);
    // 04/11: lo esperado al confirmar (baja si otra REC del servicio recibió parte de la misma OC) y su reparto por OC
    if (l.esperado !== undefined && l.esperado !== null) shD.getRange(r, 6).setValue(Number(l.esperado) || 0);
    if (Array.isArray(l.ordenes) && l.ordenes.length) shD.getRange(r, 16).setValue(JSON.stringify(l.ordenes));
  });
  var transporte = _turnosJSON_(h[fila][13], {}) || {};
  transporte.docs = transporte.docs || [];
  (datos.docs_extra || []).forEach(function (x) { if (transporte.docs.indexOf(x) < 0) transporte.docs.push(x); });
  shH.getRange(fila + 1, 14).setValue(JSON.stringify(transporte));
  return _turnosHistorialDesdeCopia_(c, transporte, h[fila]);
}

/**
 * Corte 3 (C4). La entrada del ERP que el servicio ligó a la REC: P (EntradaERP_Datos con el entryID del SIC), Q «Exportado ERP»
 * (el paso de Logística que tecleaba Compras) y la fila del historial. Lo que Compras ya tecleó no se pisa.
 */
function _turnosAplicarEntradaERP_(c) {
  var datos = c.datos || {}, ss = getWmsSheet(), shH = ss.getSheetByName(SHEET_HEADER), h = shH.getDataRange().getValues(), fila = -1;
  for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(datos.rec_id)) { fila = i; break; }
  if (fila < 0) return { aplicada: true, nota: 'la ' + datos.rec_id + ' no está en el Header: la entrada no se escribió' };
  var e = turnosEntradaErpParaHeader(c, h[fila][15], h[fila][16]);
  if (e.p !== null) shH.getRange(fila + 1, 16).setValue(e.p);
  if (e.q !== null) shH.getRange(fila + 1, 17).setValue(e.q);
  var r = _turnosHistorialDesdeCopia_(c, null, h[fila]);
  if (e.nota) r.nota = e.nota;
  return r;
}

/** Una fila en WMS_Logistica_Historial desde la copia (llegada o decisión de Compras). Idempotente por REC + usuario + documentos. */
function _turnosHistorialDesdeCopia_(c, transporte, cab) {
  var datos = c.datos || {}, hst = datos.historial || {}, ss = getWmsSheet(), shHist = ss.getSheetByName(SHEET_HISTORIAL_LOG);
  if (!shHist) return { aplicada: true, nota: 'sin la pestaña ' + SHEET_HISTORIAL_LOG };
  var v = shHist.getDataRange().getValues();
  for (var k = 1; k < v.length; k++) {
    if (String(v[k][1]) === String(datos.rec_id) && String(v[k][5]) === String(hst.usuario || '') && String(v[k][10]) === String(hst.documentos || '')) return { aplicada: true };
  }
  if (!cab) {
    var h = ss.getSheetByName(SHEET_HEADER).getDataRange().getValues();
    for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(datos.rec_id)) { cab = h[i]; break; }
  }
  if (!transporte && cab) transporte = _turnosJSON_(cab[13], {}) || {};
  var fecha = hst.fecha ? new Date(hst.fecha) : new Date();
  var num = function (x) { return (x === null || x === undefined || x === '') ? '' : Number(x); };
  shHist.appendRow([isNaN(fecha.getTime()) ? new Date() : fecha, String(datos.rec_id), String(hst.referencia || (cab ? cab[3] : '')), String(hst.proveedor || 'General'),
                    String(hst.almacen || datos.almacen || (cab ? cab[4] : '')), String(hst.usuario || ''), String(hst.placa || ''), String(hst.chofer || ''),
                    String(hst.hora_llegada || ''), String(hst.hora_salida || ''), String(hst.documentos || ''),
                    num(hst.total_esperado), num(hst.total_recibido), num(hst.diferencia_global), num(hst.total_averias),
                    (((transporte && transporte.fotos) || [])).join('\n')]);
  return { aplicada: true };
}

/**
 * Corte 2 (F4). La decisión sobre la diferencia, en el Header del conteo que la midió: Estado (F), FechaCierre (I),
 * MotivoCierre (J) y ReferenciaERP_Cierre (K). Solo las llaves que vienen; la col. L nunca.
 */
function _turnosAplicarHeaderConteo_(c) {
  var datos = c.datos || {}, shH = getWmsSheet().getSheetByName(SHEET_HEADER), h = shH.getDataRange().getValues(), fila = -1;
  for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(datos.conteo_id)) { fila = i; break; }
  if (fila < 0) return { aplicada: true, nota: 'el conteo ' + datos.conteo_id + ' no está en el Header' };
  if (datos.estado_wms) shH.getRange(fila + 1, 6).setValue(String(datos.estado_wms));
  if (datos.fecha_cierre) { var fc = new Date(datos.fecha_cierre); if (!isNaN(fc.getTime())) shH.getRange(fila + 1, 9).setValue(fc); }
  if (datos.motivo_cierre !== undefined) shH.getRange(fila + 1, 10).setValue(String(datos.motivo_cierre || ''));
  if (datos.referencia_sic !== undefined) shH.getRange(fila + 1, 11).setValue(String(datos.referencia_sic || ''));
  return { aplicada: true };
}

/**
 * Corte 2 (F3). La foto del SIC (Stock_Snapshot G, Costo_Snapshot H) o lo contado (Conteo_Unidades J, Total_Convertido M,
 * Diferencia O) de cada línea por su DetalleID, y el Header (Estado F, FechaCierre I, MotivoCierre J). Nunca la col. L.
 */
function _turnosAplicarConteo_(c) {
  var datos = c.datos || {}, ss = getWmsSheet(), shH = ss.getSheetByName(SHEET_HEADER), shD = ss.getSheetByName(SHEET_DETALLE);
  var h = shH.getDataRange().getValues(), fila = -1;
  for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(datos.conteo_id)) { fila = i; break; }
  if (fila < 0) return { aplicada: true, nota: 'el conteo ' + datos.conteo_id + ' no está en el Header' };
  var d = shD.getDataRange().getValues(), porDetalle = {};
  for (var j = 1; j < d.length; j++) if (String(d[j][1]) === String(datos.conteo_id)) porDetalle[String(d[j][0]).trim()] = j + 1;
  var faltan = 0;
  (datos.lineas || []).forEach(function (l) {
    var r = porDetalle[String(l.detalle_id)];
    if (!r) { faltan++; return; }
    if (c.tipo === 'conteo.foto_sic') {
      shD.getRange(r, 7).setValue(Number(l.stock) || 0);
      shD.getRange(r, 8).setValue(Number(l.costo) || 0);
    } else {
      shD.getRange(r, 10).setValue(Number(l.contado) || 0);
      shD.getRange(r, 13).setValue(Number(l.total) || 0);
      shD.getRange(r, 15).setValue(Number(l.diferencia) || 0);
    }
  });
  if (c.tipo === 'conteo.foto_sic') {
    if (['Abierto', 'Alta', ''].indexOf(String(h[fila][5] || '')) >= 0) shH.getRange(fila + 1, 6).setValue(String(datos.estado_wms || 'Conteo Iniciado'));
  } else {
    var cab = datos.header || {};
    if (cab.estado_wms) shH.getRange(fila + 1, 6).setValue(String(cab.estado_wms));
    if (cab.fecha_cierre) { var fc = new Date(cab.fecha_cierre); if (!isNaN(fc.getTime())) shH.getRange(fila + 1, 9).setValue(fc); }
    if (cab.motivo_cierre !== undefined) shH.getRange(fila + 1, 10).setValue(String(cab.motivo_cierre || ''));
  }
  return { aplicada: true, nota: faltan ? faltan + ' línea(s) de ' + datos.conteo_id + ' sin su DetalleID en el Detalle' : '' };
}

function _turnosFotosREC_(c, tr, carpeta) {
  var datos = c.datos || {}, ss = getWmsSheet(), shH = ss.getSheetByName(SHEET_HEADER), h = shH.getDataRange().getValues(), fila = -1;
  for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(datos.rec_id)) { fila = i; break; }
  if (fila < 0) return { aplicada: true, nota: 'la ' + datos.rec_id + ' no está en el Header: sus fotos no se bajaron' };
  if (!carpeta) throw new Error('falta la carpeta de fotos (DRIVE_FOLDER_ID)');
  var transporte = _turnosJSON_(h[fila][13], {}) || {};
  transporte.fotos = transporte.fotos || [];
  transporte.fotos_ids = transporte.fotos_ids || [];
  var nuevas = 0;
  (datos.fotos || []).forEach(function (foto) {
    if (!foto || !foto.foto_id || transporte.fotos_ids.indexOf(foto.foto_id) >= 0) return;
    var blob = tr.recFoto(String(datos.rec_id), foto);
    if (foto.sha256 && _turnosSha256_(blob) !== foto.sha256) throw new Error('la foto ' + foto.foto_id + ' llegó incompleta');
    var nombre = 'REC_' + datos.rec_id + '_' + (foto.uso || 'foto') + '_' + String(foto.foto_id).substring(0, 8) + '.' + (TURNOS_EXT[foto.tipo] || 'img');
    var archivo = carpeta.createFile(blob.setName(nombre));
    try { archivo.setSharing(DriveApp.Access.PRIVATE, DriveApp.Permission.NONE); } catch (err) { /* hereda la carpeta */ }
    transporte.fotos.push(archivo.getUrl());
    transporte.fotos_ids.push(foto.foto_id);
    nuevas++;
  });
  if (nuevas) shH.getRange(fila + 1, 14).setValue(JSON.stringify(transporte));
  return { aplicada: true };
}

// ── Cola ─────────────────────────────────────────────────────────────────────
function _turnosResumen_(o, ahoraMs, u, nombres) {
  var llegada = _turnosFecha_(o.HoraLlegada), atiende = _turnosTxt_(o.AtendidoPor);
  return {
    turnoId: String(o.TurnoID), numero: _turnosTxt_(o.NumeroTurno), origen: String(o.Origen || ''), almacen: _turnosTxt_(o.Almacen),
    llegadaMs: llegada ? llegada.getTime() : null, llegada: llegada ? Utilities.formatDate(llegada, SCRIPT_TIMEZONE, 'HH:mm') : '',
    fechaTurno: _turnosTxt_(o.FechaTurno instanceof Date ? Utilities.formatDate(o.FechaTurno, SCRIPT_TIMEZONE, 'yyyy-MM-dd') : o.FechaTurno),
    esperaMin: turnosEsperaMinutos(llegada ? llegada.getTime() : null, ahoraMs),
    chofer: String(o.Chofer || ''), placa: _turnosTxt_(o.Placa), placaMotivo: String(o.PlacaMotivo || ''),
    placaMotivoTexto: String(o.PlacaMotivoTexto || ''), factura: _turnosTxt_(o.FacturaProveedor),
    estado: String(o.Estado || ''), atendidoPor: atiende, atendidoPorNombre: atiende ? (nombres[atiende] || atiende) : '',
    esMio: !!u && atiende === u.id, fotos: _turnosJSON_(o.Fotos, []).filter(function (f) { return f && !f.pendiente; }).length,
    fotosPendientes: _turnosFotosPendientes_(o.Fotos).length, conteoId: _turnosTxt_(o.ConteoID),
    proveedorId: _turnosTxt_(o.ProveedorID), proveedorNombre: String(o.ProveedorNombre || ''),
    // Corte 1.1
    proveedorChofer: _turnosTxt_(o.ProveedorChofer), empresaChofer: String(o.EmpresaTexto || ''),
    horaEstimada: _turnosFecha_(o.HoraEstimada) ? Utilities.formatDate(_turnosFecha_(o.HoraEstimada), SCRIPT_TIMEZONE, 'HH:mm') : '',
    fueraDeHorario: String(o.FueraDeHorario || '').toUpperCase() === 'SI',
    horaSalida: _turnosFecha_(o.HoraSalida) ? Utilities.formatDate(_turnosFecha_(o.HoraSalida), SCRIPT_TIMEZONE, 'HH:mm') : '',
    salidaOrigen: String(o.SalidaOrigen || ''), canceladoPor: String(o.CanceladoPor || ''), motivoCierre: String(o.MotivoCierre || ''),
    // Corte 2, F7: los turnos del servicio (con QR) se retiran de esta cola cuando el almacén está en la mini app.
    delServicio: !!_turnosTxt_(o.ServicioID)
  };
}

/** Los turnos en espera y en atención del almacén, en orden de llegada, y el estado de la recogida. */
function turnosCola(token, almacen) {
  var u = _turnosSesion_(token), alm = _turnosExigirAlmacen_(u, almacen);
  var datos = _turnosLeer_(), ahora = Date.now(), nombres = _turnosNombres_();
  var lista = datos.filas
    .filter(function (f) { return _turnosTxt_(f.o.Almacen) === alm && (f.o.Estado === TURNOS_ESTADOS.ESPERA || f.o.Estado === TURNOS_ESTADOS.ATENCION); })
    .map(function (f) { return _turnosResumen_(f.o, ahora, u, nombres); })
    .sort(function (a, b) { return (a.llegadaMs || 0) - (b.llegadaMs || 0) || String(a.numero).localeCompare(String(b.numero)); });
  // Corte 1.1: «En patio»: atendidos de hoy y ayer que todavía no tienen hora de salida (el encargado marca «Camión salió»).
  var fechas = _turnosFechasCola_();
  var enPatio = datos.filas
    .filter(function (f) {
      var fecha = f.o.FechaTurno instanceof Date ? Utilities.formatDate(f.o.FechaTurno, SCRIPT_TIMEZONE, 'yyyy-MM-dd') : _turnosTxt_(f.o.FechaTurno);
      return _turnosTxt_(f.o.Almacen) === alm && f.o.Estado === TURNOS_ESTADOS.ATENDIDO && !_turnosFecha_(f.o.HoraSalida) && fechas.indexOf(fecha) >= 0;
    })
    .map(function (f) { return _turnosResumen_(f.o, ahora, u, nombres); })
    .sort(function (a, b) { return (a.llegadaMs || 0) - (b.llegadaMs || 0); });
  var avisos = _turnosJSON_(CacheService.getScriptCache().get('turnos_avisos'), []);
  // Corte 2, F7: con el almacén en la mini app, la cola del WMS se retira para los turnos del servicio (también «en patio»: la salida se marca allá);
  // quedan solo los turnos sin QR, que el servicio no conoce. Se informa cuántos del servicio hay.
  var modo = _turnosModoAtencion_(alm), delServicio = { espera: 0, atencion: 0, patio: 0 };
  if (modo === 'miniapp') {
    lista = lista.filter(function (t) { if (t.delServicio) { delServicio[t.estado === TURNOS_ESTADOS.ATENCION ? 'atencion' : 'espera']++; return false; } return true; });
    enPatio = enPatio.filter(function (t) { if (t.delServicio) { delServicio.patio++; return false; } return true; });
  }
  return { turnos: lista, enPatio: enPatio, avisos: Array.isArray(avisos) ? avisos : [], servicio: _turnosEstadoServicio_(), ahora: ahora, almacen: alm,
           atencion: modo, delServicio: delServicio };
}

/** «Camión salió»: la hora de salida la pone el encargado cuando el chofer no la registró por el QR. */
function turnoSalida(token, turnoId) {
  var u = _turnosSesion_(token);
  var r = _turnosConBloqueo_(function () {
    var datos = _turnosLeer_(), f = _turnosBuscar_(datos, 'TurnoID', turnoId);
    if (!f) throw new Error('No existe ese turno.');
    _turnosExigirAlmacen_(u, f.o.Almacen);
    _turnosExigirModoWms_(f.o);                 // F7: la salida de un turno del servicio se marca en la mini app
    var t = turnosTransicion(f.o.Estado, 'salida', { usuarioId: u.id, horaSalida: _turnosFecha_(f.o.HoraSalida) });
    if (!t.ok) throw new Error(t.error);
    var ahora = new Date();
    _turnosGuardar_(datos, f, { HoraSalida: ahora, SalidaOrigen: 'WMS', Actualizado: ahora });
    SpreadsheetApp.flush();
    return { o: f.o, ahora: ahora };
  });
  if (_turnosTxt_(r.o.ConteoID)) _turnosSalidaREC_(_turnosTxt_(r.o.ConteoID), r.o);
  _turnosAvisar_(r.o, 'salida', r.ahora, u.id);
  return { ok: true, horaSalida: Utilities.formatDate(r.ahora, SCRIPT_TIMEZONE, 'HH:mm') };
}

function _turnosDetalle_(o, u) {
  var r = _turnosResumen_(o, Date.now(), u, _turnosNombres_());
  r.fotosLista = _turnosJSON_(o.Fotos, []).map(function (f, i) { return { i: i, nombre: f.nombre || ('foto ' + (i + 1)), bytes: f.bytes || 0, pendiente: !!(f && f.pendiente) }; });
  return r;
}

/** Toma el turno (En espera → En atención). Volver a abrir el propio no cambia nada. Avisa al servicio del llamado fuera del bloqueo. */
function turnoAtender(token, turnoId) {
  var u = _turnosSesion_(token), d = _turnoAtenderBase_(token, turnoId);
  if (d._llamado) _turnosAvisar_(d._llamado.o, 'llamado', d._llamado.hora, u.id);
  delete d._llamado;
  return d;
}

function _turnoAtenderBase_(token, turnoId) {
  var u = _turnosSesion_(token);
  return _turnosConBloqueo_(function () {
    var datos = _turnosLeer_(), f = _turnosBuscar_(datos, 'TurnoID', turnoId);
    if (!f) throw new Error('No existe ese turno.');
    _turnosExigirAlmacen_(u, f.o.Almacen);
    _turnosExigirModoWms_(f.o);
    var t = turnosTransicion(f.o.Estado, 'atender', { usuarioId: u.id, atendidoPor: _turnosTxt_(f.o.AtendidoPor), esAdmin: u.esAdmin });
    if (!t.ok) throw new Error(t.error);
    var llamado = null;
    if (f.o.Estado === TURNOS_ESTADOS.ESPERA) {
      var ahora = new Date();
      _turnosGuardar_(datos, f, { Estado: t.nuevo, AtendidoPor: u.id, AtencionInicio: ahora, Actualizado: ahora });
      llamado = ahora;
    }
    var d = _turnosDetalle_(f.o, u);
    d._llamado = llamado ? { o: f.o, hora: llamado } : null;
    return d;
  });
}


/**
 * El catálogo compacto (código, descripción y unidad de los masters activos) para buscar productos no esperados
 * en el navegador. Una llamada por sesión en vez de una por cada búsqueda: cada búsqueda en el servidor pagaba
 * leer el catálogo entero de la caché (15/10: «muy lenta»). Sale de getCatalogoProductos (Controller_Maestros).
 */
function turnoCatalogoProductos(token) {
  _turnosSesion_(token);
  var cat = getCatalogoProductos(false) || {}, items = [];
  (cat.items || []).forEach(function (p) {
    if (!p || !p.activo || !p.esMaster) return;
    items.push({ articuloId: String(p.articuloId || '').trim(), descripcion: String(p.descripcion || ''), umb: String(p.umb || '') });
  });
  return { items: items, actualizado: cat.actualizado || '', fuente: cat.fuente || '' };
}

/** Una foto del turno, en base64: las fotos no son públicas. */
function turnoFoto(token, turnoId, indice) {
  var u = _turnosSesion_(token);
  var f = _turnosBuscar_(_turnosLeer_(), 'TurnoID', turnoId);
  if (!f) throw new Error('No existe ese turno.');
  _turnosExigirAlmacen_(u, f.o.Almacen);
  var foto = _turnosJSON_(f.o.Fotos, [])[parseInt(indice, 10) || 0];
  if (foto && foto.pendiente) throw new Error('Esa foto todavía se está bajando del servicio: vuelva a abrir el turno en un minuto.');
  if (!foto || !foto.id) throw new Error('El turno no tiene esa foto.');
  var blob = DriveApp.getFileById(foto.id).getBlob();
  return { nombre: foto.nombre || '', tipo: blob.getContentType(), base64: Utilities.base64Encode(blob.getBytes()) };
}

function turnoSoltar(token, turnoId) {
  var u = _turnosSesion_(token), r = _turnoSoltarBase_(token, turnoId);
  _turnosAvisar_(r._o, 'espera', r._hora, u.id);
  delete r._o; delete r._hora;
  return r;
}

function _turnoSoltarBase_(token, turnoId) {
  var u = _turnosSesion_(token);
  return _turnosConBloqueo_(function () {
    var datos = _turnosLeer_(), f = _turnosBuscar_(datos, 'TurnoID', turnoId);
    if (!f) throw new Error('No existe ese turno.');
    _turnosExigirAlmacen_(u, f.o.Almacen);
    _turnosExigirModoWms_(f.o);
    var t = turnosTransicion(f.o.Estado, 'soltar', { usuarioId: u.id, atendidoPor: _turnosTxt_(f.o.AtendidoPor), esAdmin: u.esAdmin });
    if (!t.ok) throw new Error(t.error);
    if (_turnosTxt_(f.o.ConteoID)) throw new Error('Este turno ya tiene su REC (' + _turnosTxt_(f.o.ConteoID) + '): termine con «Crear REC».');
    var ahora = new Date();
    _turnosGuardar_(datos, f, { Estado: t.nuevo, AtendidoPor: '', AtencionInicio: '', Actualizado: ahora });
    return { ok: true, _o: f.o, _hora: ahora };
  });
}

function turnoCancelar(token, turnoId, motivo) {
  var u = _turnosSesion_(token), r = _turnoCancelarBase_(token, turnoId, motivo);
  _turnosAvisar_(r._o, 'cancelado', r._hora, u.id);
  delete r._o; delete r._hora;
  return r;
}

function _turnoCancelarBase_(token, turnoId, motivo) {
  var u = _turnosSesion_(token), m = String(motivo || '').replace(/\s+/g, ' ').trim();
  if (m.length < 3) throw new Error('Escriba el motivo de la cancelación.');
  return _turnosConBloqueo_(function () {
    var datos = _turnosLeer_(), f = _turnosBuscar_(datos, 'TurnoID', turnoId);
    if (!f) throw new Error('No existe ese turno.');
    _turnosExigirAlmacen_(u, f.o.Almacen);
    _turnosExigirModoWms_(f.o);
    var conteo = _turnosTxt_(f.o.ConteoID), recCancelada = false;
    if (conteo) recCancelada = /^Cancelado/.test(_turnosEstadoREC_(conteo));
    if (conteo && f.o.Estado === TURNOS_ESTADOS.ATENCION) throw new Error('Este turno ya tiene su REC (' + conteo + '): termine con «Crear REC».');
    var t = turnosTransicion(f.o.Estado, 'cancelar', { usuarioId: u.id, atendidoPor: _turnosTxt_(f.o.AtendidoPor), esAdmin: u.esAdmin, recCancelada: recCancelada });
    if (!t.ok) throw new Error(t.error);
    var ahora = new Date();
    _turnosGuardar_(datos, f, { Estado: t.nuevo, MotivoCierre: m + ' (canceló ' + u.id + ')', AtencionFin: ahora, Actualizado: ahora,
                                AtendidoPor: _turnosTxt_(f.o.AtendidoPor) || u.id, CanceladoPor: 'WMS' });
    return { ok: true, _o: f.o, _hora: ahora };
  });
}

function _turnosEstadoREC_(conteoId) {
  var h = getWmsSheet().getSheetByName(SHEET_HEADER).getDataRange().getValues();
  for (var i = 1; i < h.length; i++) if (String(h[i][0]) === String(conteoId)) return String(h[i][5] || '');
  return '';
}

/** Turno que registra el encargado, sin QR (chofer sin celular). Serie aparte: M1, M2… por almacén y día. */
function turnoRegistrarManual(token, almacen, datos) {
  var u = _turnosSesion_(token), alm = _turnosExigirAlmacen_(u, almacen);
  var v = turnosValidarRegistro(datos);
  if (Object.keys(v.errores).length) return { ok: false, errores: v.errores };
  return _turnosConBloqueo_(function () {
    var hoja = _turnosLeer_(), hoy = _turnosHoy_(), ahora = new Date();
    var n = hoja.filas.filter(function (f) {
      var fecha = f.o.FechaTurno instanceof Date ? Utilities.formatDate(f.o.FechaTurno, SCRIPT_TIMEZONE, 'yyyy-MM-dd') : _turnosTxt_(f.o.FechaTurno);
      return f.o.Origen === 'Encargado' && _turnosTxt_(f.o.Almacen) === alm && fecha === hoy;
    }).length;
    var obj = { TurnoID: Utilities.getUuid(), ServicioID: '', Origen: 'Encargado', Puerta: alm, Almacen: alm, NumeroTurno: 'M' + (n + 1),
                FechaTurno: hoy, HoraLlegada: ahora, Chofer: v.datos.chofer, Placa: v.datos.placa, PlacaMotivo: v.datos.placaMotivo,
                PlacaMotivoTexto: v.datos.placaMotivoTexto, FacturaProveedor: v.datos.factura, Fotos: '[]',
                Estado: TURNOS_ESTADOS.ESPERA, Base: 'DPE', RecogidoEn: ahora, Actualizado: ahora };
    _turnosAgregar_(hoja, obj);
    return { ok: true, turno: _turnosResumen_(obj, Date.now(), u, {}) };
  });
}

// ── OC del proveedor ─────────────────────────────────────────────────────────
/** REC del almacén con líneas que citan alguna de esas OC (para descontar lo ya cargado). */
function _turnosRecsAbiertas_(almacen, ordenes, excluir) {
  var ss = getWmsSheet();
  var h = ss.getSheetByName(SHEET_HEADER).getDataRange().getValues();
  var d = ss.getSheetByName(SHEET_DETALLE).getDataRange().getValues();
  var recs = {};
  for (var i = 1; i < h.length; i++) {
    var r = h[i], id = String(r[0]);
    if (String(r[2]).trim() !== 'Recepcion' || String(r[4]).trim() !== String(almacen) || id === excluir) continue;
    recs[id] = { conteoId: id, estado: String(r[5] || ''), entradaERP: String(r[15] || '').trim().length > 5,
                 estadoLogistica: String(r[16] || ''), lineas: [] };
  }
  for (var j = 1; j < d.length; j++) {
    var x = d[j], rec = recs[String(x[1])];
    if (!rec) continue;
    var ords = _turnosJSON_(x[15], []);
    if (!Array.isArray(ords)) continue;
    var rel = ords.filter(function (o) { return o && ordenes[String(o.orden)]; });
    if (!rel.length) continue;
    rec.lineas.push({ masterId: cleanID(x[2]), esperado: x[5], recibido: (x[16] === '' || x[16] === null) ? null : x[16], ordenes: rel });
  }
  return Object.keys(recs).map(function (k) { return recs[k]; }).filter(function (r) { return r.lineas.length; });
}

function _turnosLeerOCs_(proveedorId, almacen, excluirConteo) {
  var cfg = getDbConfig_(), pid = parseInt(proveedorId, 10);
  if (!pid) throw new Error('Elija un proveedor.');
  var prov = ejecutarConsultaSQL_(turnosSqlProveedor(cfg.dbDpe, pid))[0];
  if (!prov) throw new Error('El proveedor ' + pid + ' no existe en el SIC.');
  var lineas = turnosLineasDesdeSQL(ejecutarConsultaSQL_(turnosSqlOCs(cfg.dbDpe, pid, almacen)));
  var ordenes = {};
  lineas.forEach(function (l) { ordenes[l.orden] = true; });
  return {
    proveedor: { id: String(pid), nombre: String(prov.Nombre || '').trim(), rnc: String(prov.RNC || '').trim() },
    filas: turnosCalcularPendiente(lineas, _turnosRecsAbiertas_(almacen, ordenes, excluirConteo || ''))
  };
}

function _turnosTomado_(f, u) {
  if (f.o.Estado !== TURNOS_ESTADOS.ATENCION || _turnosTxt_(f.o.AtendidoPor) !== u.id) {
    throw new Error('Tome el turno con «Atender» antes de seguir.');
  }
}

/**
 * Las OC abiertas del proveedor en el almacén del turno, con lo pendiente, de los últimos `meses`
 * meses (por omisión 1). El botón «Buscar un mes más atrás» vuelve a llamar con un mes más; la
 * respuesta dice cuántas OC abiertas quedan antes de esa fecha.
 */
function turnoOCs(token, turnoId, proveedorId, meses) {
  var u = _turnosSesion_(token);
  var f = _turnosBuscar_(_turnosLeer_(), 'TurnoID', turnoId);
  if (!f) throw new Error('No existe ese turno.');
  var alm = _turnosExigirAlmacen_(u, f.o.Almacen);
  _turnosTomado_(f, u);
  var m = Math.max(1, Math.min(240, parseInt(meses, 10) || 1));
  var info = _turnosLeerOCs_(proveedorId, alm, _turnosTxt_(f.o.ConteoID));
  var hoy = _turnosHoy_(), r = turnosOCsDesde(info.filas, turnosRestarMeses(hoy, m), hoy);
  return { proveedor: info.proveedor, ocs: r.ocs, masAntiguas: r.masAntiguas, desde: r.desde, meses: m };
}

// ── Crear la REC ─────────────────────────────────────────────────────────────
/**
 * sel: {proveedorId, ocs: [orden], marcados: [{orden, masterId}], noEsperados: [{articuloId, descripcion}]}
 * Las OC se vuelven a leer del SIC aquí: lo que manda el navegador no es la verdad.
 * El ConteoID se escribe en el turno apenas crearTareaConteo lo devuelve, antes de todo lo demás:
 * si algo falla después, un reintento termina con esa misma REC y no crea otra.
 */
function turnoCrearREC(token, turnoId, sel) {
  var u = _turnosSesion_(token);
  sel = sel || {};
  var previa = _turnosBuscar_(_turnosLeer_(), 'TurnoID', turnoId);
  if (!previa) throw new Error('No existe ese turno.');
  var alm = _turnosExigirAlmacen_(u, previa.o.Almacen);
  _turnosExigirModoWms_(previa.o);
  var info = _turnosLeerOCs_(sel.proveedorId, alm, _turnosTxt_(previa.o.ConteoID));     // SIC, fuera del bloqueo

  var res = _turnosConBloqueo_(function () {
    var datos = _turnosLeer_(), f = _turnosBuscar_(datos, 'TurnoID', turnoId);
    var conteoId = _turnosTxt_(f.o.ConteoID);
    if (conteoId && f.o.Estado !== TURNOS_ESTADOS.ATENCION) return { ok: true, conteoId: conteoId, yaExistia: true };
    if (!conteoId || _turnosTxt_(f.o.AtendidoPor) !== u.id) {
      var tr = turnosTransicion(f.o.Estado, 'crearREC', { usuarioId: u.id, atendidoPor: _turnosTxt_(f.o.AtendidoPor), esAdmin: u.esAdmin });
      if (!tr.ok) throw new Error(tr.error);
    }

    var clave = turnosClaveDuplicado(info.proveedor.rnc, info.proveedor.id, _turnosTxt_(f.o.FacturaProveedor));
    var dup = datos.filas.filter(function (x) {
      return String(x.o.TurnoID) !== String(f.o.TurnoID) && String(x.o.ClaveDuplicado) === clave && x.o.Estado !== TURNOS_ESTADOS.CANCELADO;
    })[0];
    if (dup) {
      var d = _turnosResumen_(dup.o, Date.now(), u, _turnosNombres_());
      return { ok: false, error: 'Esa factura ya está registrada: ' + info.proveedor.nombre + ', factura ' + _turnosTxt_(f.o.FacturaProveedor) +
               ' (turno ' + d.numero + ' del ' + d.fechaTurno + ', ' + d.estado + (d.conteoId ? ', ' + d.conteoId : '') + ').', duplicado: d };
    }

    var armado = turnosArmarItemsREC(info.filas, sel);
    if (armado.errores.length) throw new Error(armado.errores.join(' '));
    var ahora = new Date();
    var referencia = turnosReferenciaREC(info.proveedor.nombre, Utilities.formatDate(ahora, SCRIPT_TIMEZONE, 'dd/MM'));

    if (!conteoId) {
      var r = crearTareaConteo('Recepcion', referencia, armado.items, alm, u.id);
      if (!r || !r.conteoId) throw new Error('No se pudo crear la REC.');
      conteoId = r.conteoId;
      _turnosGuardar_(datos, f, { ConteoID: conteoId, ProveedorID: info.proveedor.id, ProveedorNombre: info.proveedor.nombre,
                                  ProveedorRNC: info.proveedor.rnc, ClaveDuplicado: clave, Actualizado: ahora });
      SpreadsheetApp.flush();
    }

    _turnosCompletarREC_(conteoId, f.o, armado.comentarios);

    var ocs = [], vistas = {};
    info.filas.forEach(function (x) {
      if ((sel.ocs || []).map(String).indexOf(x.orden) >= 0 && !vistas[x.orden]) { vistas[x.orden] = true; ocs.push({ orden: x.orden, fecha: x.fecha, referencia: x.referencia }); }
    });
    var fin = new Date();
    _turnosGuardar_(datos, f, { Estado: TURNOS_ESTADOS.ATENDIDO, ProveedorID: info.proveedor.id, ProveedorNombre: info.proveedor.nombre,
                                ProveedorRNC: info.proveedor.rnc, ClaveDuplicado: clave, OC_JSON: JSON.stringify(ocs),
                                Productos_JSON: JSON.stringify(armado.productos), AtencionFin: fin, Actualizado: fin });
    SpreadsheetApp.flush();
    return { ok: true, conteoId: conteoId, referencia: referencia, _o: f.o, _hora: fin, _tamano: turnosTamanoREC(armado.items) };
  });
  if (res._o) {
    _turnosAvisar_(res._o, 'atendido', res._hora, u.id, { proveedorId: info.proveedor.id, proveedorNombre: info.proveedor.nombre,
                                                           lineas: res._tamano.lineas, unidades: res._tamano.unidades });
  }
  delete res._o; delete res._hora; delete res._tamano;
  return res;
}

/** Transporte_Datos de la REC (sin tocar la col L, que es el contador de recuentos) y los comentarios de los no esperados. */
function _turnosCompletarREC_(conteoId, o, comentarios) {
  var ss = getWmsSheet(), shH = ss.getSheetByName(SHEET_HEADER), h = shH.getDataRange().getValues();
  var llegada = _turnosFecha_(o.HoraLlegada);
  var transporte = turnosTransporteDatos({
    turnoId: String(o.TurnoID), placa: _turnosTxt_(o.Placa), placaMotivo: String(o.PlacaMotivo || ''), chofer: String(o.Chofer || ''),
    factura: _turnosTxt_(o.FacturaProveedor), fotos: _turnosJSON_(o.Fotos, [])
  }, llegada ? Utilities.formatDate(llegada, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm') : '');
  for (var i = 1; i < h.length; i++) {
    if (String(h[i][0]) === String(conteoId)) {
      if (String(h[i][13]) !== transporte) shH.getRange(i + 1, 14).setValue(transporte);
      break;
    }
  }
  var ids = Object.keys(comentarios || {});
  if (!ids.length) return;
  var shD = ss.getSheetByName(SHEET_DETALLE), d = shD.getDataRange().getValues();
  for (var j = 1; j < d.length; j++) {
    if (String(d[j][1]) !== String(conteoId)) continue;
    var art = cleanID(d[j][2]);
    if (comentarios[art] && String(d[j][11]) !== comentarios[art]) shD.getRange(j + 1, 12).setValue(comentarios[art]);
  }
}

// ── Rechazo sin OC ───────────────────────────────────────────────────────────
function turnoRechazarSinOC(token, turnoId, nota) {
  var u = _turnosSesion_(token);
  var o = _turnosConBloqueo_(function () {
    var datos = _turnosLeer_(), f = _turnosBuscar_(datos, 'TurnoID', turnoId);
    if (!f) throw new Error('No existe ese turno.');
    _turnosExigirAlmacen_(u, f.o.Almacen);
    _turnosExigirModoWms_(f.o);
    if (_turnosTxt_(f.o.ConteoID)) throw new Error('Este turno ya tiene su REC (' + _turnosTxt_(f.o.ConteoID) + ').');
    var t = turnosTransicion(f.o.Estado, 'rechazar', { usuarioId: u.id, atendidoPor: _turnosTxt_(f.o.AtendidoPor), esAdmin: u.esAdmin });
    if (!t.ok) throw new Error(t.error);
    var ahora = new Date();
    _turnosGuardar_(datos, f, { Estado: t.nuevo, MotivoCierre: String(nota || '').trim() || 'Llegó sin OC', AtencionFin: ahora, Actualizado: ahora });
    SpreadsheetApp.flush();
    return f.o;
  });
  _turnosAvisar_(o, 'rechazado', _turnosFecha_(o.AtencionFin) || new Date(), u.id);
  var alm = _turnosTxt_(o.Almacen);
  var dest = turnosDestinatariosCompras(getWmsSheet().getSheetByName(SHEET_USUARIOS).getDataRange().getValues(), alm);
  if (!dest.length) {
    return { ok: true, correos: 0, aviso: 'El rechazo quedó registrado, pero no hay usuarios COMPRAS activos con el almacén ' + alm + ': no se envió correo.' };
  }
  var fotos = _turnosJSON_(o.Fotos, []).filter(function (f) { return f && f.id && !f.pendiente; }), adjuntos = [], enlaces = [];
  fotos.slice(0, 3).forEach(function (f) {
    try { var a = DriveApp.getFileById(f.id); adjuntos.push(a.getBlob()); enlaces.push(a.getUrl()); } catch (e) { /* sin acceso a la foto */ }
  });
  var r = _turnosResumen_(o, Date.now(), u, _turnosNombres_());
  var fila = function (k, v) { return '<tr><td style="padding:6px 10px;color:#64748b">' + k + '</td><td style="padding:6px 10px;font-weight:bold">' + _turnosHtml_(v) + '</td></tr>'; };
  var html = '<div style="font-family:Segoe UI,Arial,sans-serif;max-width:620px">' +
    '<h2 style="color:#b91c1c">Llegada rechazada: sin OC</h2>' +
    '<p>El almacén <b>' + _turnosHtml_(alm) + '</b> rechazó una entrega porque no había OC abierta para ella.</p><table>' +
    fila('Turno', r.numero + ' (' + r.origen + ')') + fila('Llegada', r.fechaTurno + ' ' + r.llegada) + fila('Chofer', r.chofer) +
    fila('Placa', r.placa || ('Sin placa: ' + r.placaMotivo + (r.placaMotivoTexto ? ' (' + r.placaMotivoTexto + ')' : ''))) +
    fila('Factura', r.factura || '—') + fila('Motivo', o.MotivoCierre) + fila('Rechazó', u.nombre) + '</table>' +
    (enlaces.length ? '<p>Foto de la factura: ' + enlaces.map(function (e, i) { return '<a href="' + _turnosHtml_(e) + '">foto ' + (i + 1) + '</a>'; }).join(' · ') +
     ' (también va adjunta).</p>' : '<p>El turno no tiene foto de la factura.</p>') +
    '<p style="color:#64748b;font-size:12px">WMS · turnos de llegada</p></div>';
  MailApp.sendEmail({ to: dest.join(','), subject: '[WMS] Llegada rechazada sin OC · Almacén ' + alm + ' · Turno ' + r.numero, htmlBody: html, attachments: adjuntos });
  return { ok: true, correos: dest.length };
}

// ── Logística: las REC que vienen de un turno ────────────────────────────────
/** {ConteoID: datos del turno} para Controller_Logistica.js. Vacío si la pestaña no existe. */
function _turnosDeRECs_() {
  var sh = getWmsSheet().getSheetByName(TURNOS_HOJA);
  if (!sh || sh.getLastRow() < 2) return {};
  var v = sh.getDataRange().getValues(), enc = v[0].map(String), mapa = {};
  for (var i = 1; i < v.length; i++) {
    var o = turnosFilaAObjeto(enc, v[i]), c = _turnosTxt_(o.ConteoID);
    if (!c) continue;
    var ll = _turnosFecha_(o.HoraLlegada), sal = _turnosFecha_(o.HoraSalida);
    mapa[c] = { turnoId: String(o.TurnoID), numero: _turnosTxt_(o.NumeroTurno), origen: String(o.Origen || ''),
                chofer: String(o.Chofer || ''), placa: _turnosTxt_(o.Placa), placaMotivo: String(o.PlacaMotivo || ''),
                placaMotivoTexto: String(o.PlacaMotivoTexto || ''), factura: _turnosTxt_(o.FacturaProveedor),
                llegada: ll ? Utilities.formatDate(ll, SCRIPT_TIMEZONE, 'HH:mm') : '',
                // Corte 1.1: la salida la registra el chofer por el QR o el encargado con «Camión salió»; Logística la ve en solo lectura.
                horaSalida: sal ? Utilities.formatDate(sal, SCRIPT_TIMEZONE, 'HH:mm') : '', salidaOrigen: String(o.SalidaOrigen || ''),
                // Corte 2: 'Servicio' si el turno se atendió en la mini app; su REC es de solo lectura en esta hoja.
                atendidoEn: String(o.AtendidoEn || '') };
  }
  return mapa;
}

/** Lo que va en placa en el historial y en el correo: la placa, o el motivo de que no la haya. */
function _turnosPlacaTexto_(t) {
  return t.placa || ('Sin placa: ' + (t.placaMotivo || '?') + (t.placaMotivoTexto ? ' (' + t.placaMotivoTexto + ')' : ''));
}

// ── Corte 3, C2: imprimir la OC con su QR («voy de camino») ─────────────────
/**
 * Las OC abiertas del almacén cuyo proveedor casa con `q`, con su enlace (lo manda el servicio en cada sincronización).
 * La impresión la sirve el servicio (<enlace>/imprimir: líneas del SIC y QR en el mismo origen); aquí solo se elige la OC.
 */
function turnosOcsImprimibles(token, almacen, q) {
  var u = _turnosSesion_(token), alm = _turnosExigirAlmacen_(u, almacen);
  var texto = String(q || '').replace(/\s+/g, ' ').trim();
  if (texto.length < 3 && !/^\d+$/.test(texto)) return { ocs: [], sinEnlaces: false };
  var cfg = getDbConfig_();
  var lineas = turnosLineasDesdeSQL(ejecutarConsultaSQL_(turnosSqlOCsAbiertas(cfg.dbDpe, alm, turnosRestarDias(_turnosHoy_(), 120))));
  var enlaces = _turnosOcEnlaces_(alm);
  return { ocs: turnosOcsParaImprimir(lineas, enlaces, texto, 40), sinEnlaces: !Object.keys(enlaces).length };
}

/**
 * 29/10: {orden: url} de WMS_OC_Enlaces para un almacén (reimprimir da el mismo QR; el servicio ya no manda la lista).
 * 30/10: la dirección guardada lleva la IP de cuando nació; se le pone el origen del TURNOS_URL actual (turnosEnlaceConBase),
 * así un cambio de IP de la PC no obliga a revocar los QR: solo a reimprimir.
 */
function _turnosOcEnlaces_(almacen) {
  var sh = getWmsSheet().getSheetByName('WMS_OC_Enlaces'), out = {};
  if (!sh || sh.getLastRow() < 2) return out;
  var pr = _turnosProps_(), base = pr.urlServicio || pr.url;          // 30/10: primero la que manda el servicio; si no ha llegado, TURNOS_URL
  var v = sh.getRange(2, 1, sh.getLastRow() - 1, 3).getValues();
  for (var i = 0; i < v.length; i++) if (String(v[i][1]) === String(almacen) && v[i][2]) out[String(v[i][0])] = turnosEnlaceConBase(String(v[i][2]), base);
  return out;
}

/** 29/10: la copia oc.enlace (la única vez que el código viaja en claro): una fila por OC y almacén en WMS_OC_Enlaces; revocar la reemplaza. */
function _turnosAplicarOcEnlace_(c) {
  var d = (c && c.datos) || {};
  if (!d.orden || !d.url) return { aplicada: true, nota: 'copia oc.enlace sin orden o sin url' };
  var ss = getWmsSheet(), sh = ss.getSheetByName('WMS_OC_Enlaces');
  if (!sh) {
    sh = ss.insertSheet('WMS_OC_Enlaces');
    sh.getRange(1, 1, 1, TURNOS_OC_ENLACES_COLUMNAS.length).setValues([TURNOS_OC_ENLACES_COLUMNAS.slice()]);
  }
  var valores = turnosFilaOcEnlace(c), n = sh.getLastRow();
  if (n >= 2) {
    var ids = sh.getRange(2, 1, n - 1, 2).getValues();
    for (var i = 0; i < ids.length; i++) {
      if (String(ids[i][0]) === String(d.orden) && String(ids[i][1]) === String(d.almacen)) {
        sh.getRange(i + 2, 1, 1, valores.length).setValues([valores]);
        return { aplicada: true };
      }
    }
  }
  sh.appendRow(valores);
  return { aplicada: true };
}

/**
 * 29/10: el QR de la OC se filtró: el servicio genera otro código (el impreso deja de servir al instante). Por HTTP la dirección
 * nueva vuelve al momento y se guarda aquí; por DRIVE llega como copia oc.enlace en la próxima recogida.
 */
function turnosOcRevocar(token, almacen, orden) {
  var u = _turnosSesion_(token), alm = _turnosExigirAlmacen_(u, almacen);
  if (!u.esAdmin && u.vistas.indexOf('recepcion') < 0) throw new Error('No tiene la vista de Recepción.');
  var r = _turnosTransporte_().ocRevocar({ accion: 'oc_revocar', almacen: alm, id: String(orden || '').trim(), usuario: u.id, clave: Utilities.getUuid() });
  if (r && r.ok && r.enlace) _turnosAplicarOcEnlace_({ datos: { orden: r.enlace.orden, almacen: alm, url: r.enlace.url, creado_en: new Date().toISOString(), revocaciones: r.enlace.revocaciones } });
  return r;
}
