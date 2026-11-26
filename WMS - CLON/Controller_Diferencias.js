/**
 * Controller_Diferencias.js - Las diferencias del servicio de recepción se deciden aquí, en la PC (corte 3, C5; 28/10/2026).
 *
 * La pestaña WMS_Diferencias la escribe el servicio (copia diferencia.fila, una fila por diferencia, idempotente por DifID):
 * aquí solo se lee. Cada acción (decidir, aprobar, rechazar, referencia del SIC, tomar o cerrar la investigación) viaja al
 * servicio con el UsuarioID de la sesión del WMS: por HTTP responde al momento; por el puente DRIVE (clon) queda en
 * decisiones/<clave>.json y el resultado vuelve en estado/avisos.json (decisiones), que turnosRecoger deja en caché.
 * El servicio vuelve a comprobar el permiso (quien contó no decide, el tope de gerencia, la referencia obligatoria…)
 * y manda las copias de siempre al Header. Nada de aquí escribe en el ERP.
 */
var SHEET_DIFERENCIAS = 'WMS_Diferencias';

function _difHoja_() {
  return getWmsSheet_().getSheetByName(SHEET_DIFERENCIAS);
}

function _difFilas_() {
  var sh = _difHoja_();
  if (!sh || sh.getLastRow() < 2) return [];
  var v = sh.getDataRange().getValues(), enc = v[0].map(String), out = [];
  for (var i = 1; i < v.length; i++) {
    var o = {};
    for (var j = 0; j < enc.length; j++) o[enc[j]] = (v[i][j] === null || v[i][j] === undefined) ? '' : v[i][j];
    if (String(o.DifID || '').trim()) out.push(o);
  }
  return out;
}

/** La lista del almacén: pendientes primero. filtro: 'pendientes' (por omisión) | 'todas'. */
function diferenciasListar(token, almacen, filtro) {
  var u = _turnosSesion_(token), alm = _turnosExigirAlmacen_(u, almacen);
  var filas = _difFilas_().filter(function (f) { return String(f.AlmacenID).trim() === alm; });
  if (filtro !== 'todas') filas = filas.filter(function (f) { return TURNOS_DIF_PENDIENTES.indexOf(String(f.Estado)) >= 0; });
  var cache = CacheService.getScriptCache();
  return { filas: turnosDiferenciasOrdenar_(filas), motivos: _turnosJSON_(cache.get('turnos_motivos_dif'), []) || [],
           transporte: String(PropertiesService.getScriptProperties().getProperty('TURNOS_TRANSPORTE') || 'HTTP').toUpperCase(),
           usuario: _difUsuarioConPermisos_(u, alm) };
}

/** Etapa 5 (E7, D1): el usuario de la sesión con lo que puede en Diferencias en ese almacén (las funciones las manda el servicio: caché turnos_funciones). */
function _difUsuarioConPermisos_(u, almacen) {
  var funciones = _turnosJSON_(CacheService.getScriptCache().get('turnos_funciones'), {}) || {};
  var p = turnosPermisosDiferencias_(u, funciones, almacen);
  return { id: u.id, rol: u.rol, esAdmin: !!u.esAdmin, puedeDecidir: p.puedeDecidir, puedeAprobar: p.puedeAprobar, puedeInvestigar: p.puedeInvestigar };
}

/** La fila de WMS_Diferencias a la que apunta una acción: por DifID (decidir), AjusteID (aprobar, rechazar, referencia) o InvID (investigación). */
function _difFilaDeAccion_(accion, id) {
  var col = (accion === 'decidir') ? 'DifID' : ((accion === 'tomar_investigacion' || accion === 'cerrar_investigacion') ? 'InvID' : 'AjusteID');
  return _difFilas_().filter(function (f) { return String(f[col] || '') === String(id); })[0] || null;
}

/** Una diferencia con su evidencia: lo que el WMS ya tiene del conteo y del recuento en WMS_Conteos_Detalle. */
function diferenciaDetalle(token, difId) {
  var u = _turnosSesion_(token);
  var fila = _difFilas_().filter(function (f) { return String(f.DifID) === String(difId); })[0];
  if (!fila) throw new Error('Esa diferencia no está en la pestaña ' + SHEET_DIFERENCIAS + ' (todavía no llegó del servicio).');
  _turnosExigirAlmacen_(u, fila.AlmacenID);
  var d = getWmsSheet_().getSheetByName(SHEET_DETALLE).getDataRange().getValues(), art = String(fila.ArticuloID).trim(), ev = {};
  for (var i = 1; i < d.length; i++) {
    var cid = String(d[i][1]).trim(), a = String(d[i][2]).replace(/^'/, '').trim();
    if (a !== art) continue;
    var cual = cid === String(fila.ConteoID).trim() ? 'conteo' : (cid === String(fila.RecuentoID).trim() ? 'recuento' : null);
    if (!cual) continue;
    ev[cual] = { conteoId: cid, stock: d[i][6], costo: d[i][7], fisico: d[i][12] !== '' ? d[i][12] : d[i][9], diferencia: d[i][14], comentario: String(d[i][11] || '') };
  }
  var cache = CacheService.getScriptCache();
  return { fila: fila, evidencia: ev, motivos: _turnosJSON_(cache.get('turnos_motivos_dif'), []) || [] };
}

/**
 * Una acción sobre la diferencia, con el UsuarioID de la sesión. accion: decidir | aprobar | rechazar | referencia |
 * tomar_investigacion | cerrar_investigacion; id: el DifID, el AjusteID o el InvID según la acción; campos: lo del formulario.
 * HTTP: {ok, mensaje, fila} al momento (la fila se escribe aquí mismo). DRIVE: {enviada, clave}; el resultado se pide con diferenciasResultado.
 */
function diferenciaDecidir(token, accion, id, campos) {
  var u = _turnosSesion_(token);
  if (!u.esAdmin && u.vistas.indexOf('recepcion') < 0) throw new Error('No tiene la vista de Recepción.');
  var fila = _difFilaDeAccion_(accion, id);          // etapa 5 (E7, D1): quién decide, aprueba o investiga, antes de mandar (el servicio lo vuelve a comprobar)
  if (fila) {
    var porque = turnosPermisoAccionDif_(accion, _difUsuarioConPermisos_(u, fila.AlmacenID));
    if (porque) throw new Error(porque);
  }
  var cuerpo = turnosDecisionCuerpo_(accion, id, u.id, campos || {}, Utilities.getUuid());
  var r = _turnosTransporte_().decision(cuerpo);
  if (r && r.ok && r.fila) _turnosAplicarDiferencia_({ datos: { dif_id: r.fila.DifID, fila: r.fila } });
  return r;
}

/** Por DRIVE: el resultado de una decisión enviada (lo deja turnosRecoger en caché desde estado/avisos.json). */
function diferenciasResultado(token, clave) {
  _turnosSesion_(token);
  var todas = _turnosJSON_(CacheService.getScriptCache().get('turnos_decisiones'), {}) || {};
  var r = todas[String(clave)];
  if (r && r.ok && r.fila) _turnosAplicarDiferencia_({ datos: { dif_id: r.fila.DifID, fila: r.fila } });
  return r || null;
}

/** La copia diferencia.fila: una fila por DifID en WMS_Diferencias (se crea la pestaña si falta). */
function _turnosAplicarDiferencia_(c) {
  var datos = (c && c.datos) || {}, fila = datos.fila || {};
  if (!fila.DifID) return { aplicada: true, nota: 'copia diferencia.fila sin DifID' };
  var ss = getWmsSheet_(), sh = ss.getSheetByName(SHEET_DIFERENCIAS);
  if (!sh) {
    sh = ss.insertSheet(SHEET_DIFERENCIAS);
    sh.getRange(1, 1, 1, TURNOS_DIFERENCIAS_COLUMNAS.length).setValues([TURNOS_DIFERENCIAS_COLUMNAS.slice()]);
  } else if (sh.getLastColumn() < TURNOS_DIFERENCIAS_COLUMNAS.length) {
    sh.getRange(1, 1, 1, TURNOS_DIFERENCIAS_COLUMNAS.length).setValues([TURNOS_DIFERENCIAS_COLUMNAS.slice()]);   // 29/10: columnas nuevas al final
  }
  var valores = turnosFilaDiferencia_({ datos: datos }), n = sh.getLastRow();
  if (n >= 2) {
    var ids = sh.getRange(2, 1, n - 1, 1).getValues();
    for (var i = 0; i < ids.length; i++) {
      if (String(ids[i][0]) === String(fila.DifID)) {
        sh.getRange(i + 2, 1, 1, valores.length).setValues([valores]);
        return { aplicada: true };
      }
    }
  }
  sh.appendRow(valores);
  return { aplicada: true };
}
