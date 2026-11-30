/**
 * ============================================================================
 * CONTROLLER_SALDOS.JS — 🧭 Saldos negativos y descuadres del ERP
 * ============================================================================
 * El ERP lleva dos cosas que deberían decir lo mismo: la existencia GUARDADA
 * de cada artículo por almacén (TinvArticulosAlmacenes.Exist, la que valida
 * facturas y la que el WMS toma como teórico) y el KARDEX, la suma de sus
 * documentos. Este módulo mide tres cosas distintas que se ven igual en una
 * pantalla con un número negativo:
 *
 *   1. NEGATIVO EN EL KARDEX. El edificio cerró días con más salidas que
 *      entradas registradas: se facturó o se trasladó antes de registrar la
 *      entrada. La mercancía estaba en físico y faltaba en el sistema.
 *   2. DESCUADRE DEL SALDO GUARDADO. La existencia guardada no cuadra con la
 *      suma de su kardex. Ningún documento lo explica; un conteo contra ese
 *      teórico encuentra una diferencia que es del registro, no del físico.
 *   3. NEGATIVO GUARDADO HOY. Puede venir de 1 o de 2, y se decide mirando el
 *      kardex.
 *
 * POR QUÉ HACE FALTA
 *
 *   La bandeja de aluminio mediana JR en el 203 salía «existía −24 unidades»
 *   el 18/06/2026. No existió: ese día el kardex empezó en 0 y cerró en 5
 *   cajas, y el conteo de recepción del WMS lo confirma con 5.00. El −24 era
 *   el descuadre de HOY (guardado −0.12, kardex +0.36) empujado hacia atrás
 *   por una reconstrucción que partía de la existencia guardada.
 *
 * DESDE CUÁNDO
 *
 *   El ERP no guarda historia de la existencia. Pero hay fotos de ella:
 *   el teórico de cada toma física del ERP (TinvTomaFisicaDetalle) y el
 *   Stock_Snapshot de cada conteo del WMS. Cada foto se compara con el kardex
 *   de ese día. Como muchos renglones del kardex no traen hora, una foto
 *   «cuadra» si coincide con el saldo al empezar o al cerrar el día, es
 *   «ambigua» si cae dentro de lo que se movió ese día, y «no cuadra» si no.
 *   El descuadre apareció entre la última foto que cuadraba y la primera que
 *   ya no. En el 101 y el 102 el Stock_Snapshot del WMS no siempre es del
 *   mismo libro: si no cuadra con el libro ni con el edificio, no se usa.
 *
 * EL 101 Y EL 102 SON UN EDIFICIO
 *
 *   Los negativos se miden sobre el edificio: una venta del 101 cubierta con
 *   existencia del 102 no es un negativo, es un cambio de libro. Los
 *   descuadres se miden por libro, porque cada empresa guarda su existencia.
 *
 * CÓMO SE CALCULA
 *
 *   Por artículo: una consulta con el kardex agregado por almacén y día, la
 *   existencia guardada y el teórico de cada toma física (≈1 s), y otra con
 *   los documentos de los días en que empezó y terminó cada episodio.
 *   Listado de un almacén: el saldo total del kardex y la existencia por
 *   artículo (≈1.5 s) y el saldo corrido por día con funciones de ventana
 *   (≈2 s). La suma del kardex incluye todos sus renglones: así es como cuadra
 *   con la existencia guardada en 1,879 de los 1,889 artículos del 203.
 *
 * DINERO: solo en claves con «RD$» (ver _stripMoney_).
 * INSTALACIÓN: este archivo, una línea en _REPORTES_PERMITIDOS, la opción del
 * selector y el render en JS_Monitor. El Expediente lo usa si está presente.
 * ============================================================================
 */

var SALDOS_TOL = 0.005;
var SALDOS_LIGADOS = { 101: [101, 102], 102: [101, 102] };
var SALDOS_ALMACENES = [101, 102, 202, 203];
var SALDOS_MAX_EPISODIOS = 20;
var SALDOS_MAX_FOTOS = 40;

function _saldosLista_(xs) { return xs.map(function (x) { return "'" + String(x).replace(/'/g, "''") + "'"; }).join(','); }
function _saldosEdificioDe_(alm) { var g = SALDOS_LIGADOS[alm]; return g ? g.join('+') : String(alm); }
function _saldosRed_(n) { return Math.round((parseFloat(n) || 0) * 10000) / 10000; }
function _saldosDias_(a, b) { return Math.round((new Date(b + 'T00:00:00Z') - new Date(a + 'T00:00:00Z')) / 86400000); }
function _saldosIso_(v) { var s = String(v || '').substring(0, 10); return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : null; }


// ══════════════════════════ Consultas ══════════════════════════════════════

/** K: kardex por almacén y día · E: existencia guardada por almacén · T: teórico de cada toma física. */
function _saldosSqlArticulo_(grupo, almacenes, config) {
  var D = config.dbDpe, g = _saldosLista_(grupo), la = almacenes.join(',');
  var sg = "CASE WHEN cm.Accion = 'Entrada' THEN 1 ELSE -1 END", f = "COALESCE(dep.Factor, 1)";
  var k = function (db) {
    return "SELECT d.AlmacenID AS Alm, CONVERT(varchar(10), d.MODIFICADO, 120) AS Dia, " +
      "SUM(" + sg + " * d.Cantidad * " + f + ") AS Neto, " +
      "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad * " + f + " ELSE 0 END) AS Entradas, " +
      "SUM(CASE WHEN cm.Accion = 'Entrada' AND d.ClaseMovimientoID NOT IN (27,28,29,30) THEN d.Cantidad * " + f + " ELSE 0 END) AS EntradasExternas, " +
      "SUM(CASE WHEN cm.Accion <> 'Entrada' THEN d.Cantidad * " + f + " ELSE 0 END) AS Salidas, " +
      "SUM(CASE WHEN d.ClaseMovimientoID IN (8,9) THEN " + sg + " * d.Cantidad * " + f + " ELSE 0 END) AS NetoToma " +
      "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
      "JOIN " + D + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID " +
      "LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID " +
      "WHERE d.ArticuloID IN (" + g + ") AND d.AlmacenID IN (" + la + ") GROUP BY d.AlmacenID, CONVERT(varchar(10), d.MODIFICADO, 120)";
  };
  var e = function (db) {
    return "SELECT aa.AlmacenID AS Alm, SUM(aa.Exist * COALESCE(dep.Factor, 1)) AS Neto FROM " + db + ".dbo.TinvArticulosAlmacenes aa WITH (NOLOCK) " +
      "LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = aa.ArticuloID " +
      "WHERE aa.ArticuloID IN (" + g + ") AND aa.AlmacenID IN (" + la + ") GROUP BY aa.AlmacenID";
  };
  var t = function (db) {
    return "SELECT h.SucursalID AS Alm, CONVERT(varchar(10), h.Fecha, 120) AS Dia, CAST(h.TransaccionID AS varchar(30)) AS Doc, " +
      "SUM(td.Teorico * COALESCE(dep.Factor, 1)) AS Neto FROM " + db + ".dbo.TinvTomaFisica h WITH (NOLOCK) " +
      "JOIN " + db + ".dbo.TinvTomaFisicaDetalle td WITH (NOLOCK) ON td.TransaccionID = h.TransaccionID " +
      "LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = td.ArticuloID " +
      "WHERE td.ArticuloID IN (" + g + ") AND h.SucursalID IN (" + la + ") GROUP BY h.SucursalID, h.Fecha, h.TransaccionID";
  };
  return "SELECT 'K' AS Tipo, Alm, Dia, '' AS Doc, SUM(Neto) AS Neto, SUM(Entradas) AS Entradas, SUM(EntradasExternas) AS EntradasExternas, " +
      "SUM(Salidas) AS Salidas, SUM(NetoToma) AS NetoToma FROM (" + k(D) + " UNION ALL " + k(config.dbSic) + ") x GROUP BY Alm, Dia " +
    "UNION ALL SELECT 'E' AS Tipo, Alm, '' AS Dia, '' AS Doc, SUM(Neto) AS Neto, 0, 0, 0, 0 FROM (" + e(D) + " UNION ALL " + e(config.dbSic) + ") y GROUP BY Alm " +
    "UNION ALL SELECT 'T' AS Tipo, Alm, Dia, Doc, SUM(Neto) AS Neto, 0, 0, 0, 0 FROM (" + t(D) + " UNION ALL " + t(config.dbSic) + ") z GROUP BY Alm, Dia, Doc";
}

/** Los documentos de ciertos (almacén, día): los que abrieron y cerraron cada episodio. */
function _saldosSqlDocs_(grupo, pares, config) {
  var D = config.dbDpe, g = _saldosLista_(grupo);
  var cond = pares.map(function (p) {
    return "(d.AlmacenID = " + parseInt(p[0], 10) + " AND d.MODIFICADO >= '" + p[1] + "' AND d.MODIFICADO < DATEADD(day,1,'" + p[1] + "'))";
  }).join(' OR ');
  var b = function (db, emp) {
    return "SELECT '" + emp + "' AS Emp, d.AlmacenID AS Alm, CONVERT(varchar(10), d.MODIFICADO, 120) AS Dia, CAST(m.DocumentoID AS varchar(30)) AS Doc, " +
      "cm.Nombre AS Clase, SUM(CASE WHEN cm.Accion = 'Entrada' THEN 1 ELSE -1 END * d.Cantidad * COALESCE(dep.Factor, 1)) AS Neto " +
      "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) JOIN " + db + ".dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID " +
      "JOIN " + D + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID " +
      "LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID " +
      "WHERE d.ArticuloID IN (" + g + ") AND (" + cond + ") GROUP BY d.AlmacenID, CONVERT(varchar(10), d.MODIFICADO, 120), m.DocumentoID, cm.Nombre";
  };
  return b(D, 'DPE') + ' UNION ALL ' + b(config.dbSic, 'OPT');
}

/** Listado 1: saldo total del kardex (K) y existencia guardada (E) por master y almacén. */
function _saldosSqlListadoTotales_(almacenes, config) {
  var D = config.dbDpe, la = almacenes.join(',');
  var k = function (db) {
    return "SELECT COALESCE(dep.MasterID, d.ArticuloID) AS Master, d.AlmacenID AS Alm, " +
      "SUM(CASE WHEN cm.Accion = 'Entrada' THEN 1 ELSE -1 END * d.Cantidad * COALESCE(dep.Factor, 1)) AS Cant " +
      "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) JOIN " + D + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID " +
      "LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID " +
      "WHERE d.AlmacenID IN (" + la + ") GROUP BY COALESCE(dep.MasterID, d.ArticuloID), d.AlmacenID";
  };
  var e = function (db) {
    return "SELECT COALESCE(dep.MasterID, aa.ArticuloID) AS Master, aa.AlmacenID AS Alm, aa.Exist * COALESCE(dep.Factor, 1) AS Cant " +
      "FROM " + db + ".dbo.TinvArticulosAlmacenes aa WITH (NOLOCK) LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = aa.ArticuloID " +
      "WHERE aa.AlmacenID IN (" + la + ") AND aa.Exist <> 0";
  };
  return "SELECT 'K' AS Tipo, Master, Alm, SUM(Cant) AS Cant FROM (" + k(D) + " UNION ALL " + k(config.dbSic) + ") x GROUP BY Master, Alm " +
         "UNION ALL SELECT 'E' AS Tipo, Master, Alm, SUM(Cant) AS Cant FROM (" + e(D) + " UNION ALL " + e(config.dbSic) + ") y GROUP BY Master, Alm";
}

/** Listado 2: saldo corrido por día del edificio y lo que pasó en negativo dentro del período. */
function _saldosSqlListadoEpisodios_(almacenes, desde, hasta, config) {
  var D = config.dbDpe, la = almacenes.join(','), tol = SALDOS_TOL;
  var lin = function (db) {
    return "SELECT COALESCE(dep.MasterID, d.ArticuloID) AS Master, CASE WHEN d.AlmacenID IN (101,102) THEN 101 ELSE d.AlmacenID END AS Edif, " +
      "CAST(d.MODIFICADO AS date) AS Dia, CASE WHEN cm.Accion = 'Entrada' THEN 1 ELSE -1 END * d.Cantidad * COALESCE(dep.Factor, 1) AS F " +
      "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) JOIN " + D + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID " +
      "LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID WHERE d.AlmacenID IN (" + la + ")";
  };
  return ";WITH Lin AS (" + lin(D) + " UNION ALL " + lin(config.dbSic) + "), " +
    "Dia AS (SELECT Master, Edif, Dia, SUM(F) AS Neto FROM Lin GROUP BY Master, Edif, Dia), " +
    "Corr AS (SELECT Master, Edif, Dia, Neto, SUM(Neto) OVER (PARTITION BY Master, Edif ORDER BY Dia ROWS UNBOUNDED PRECEDING) AS Saldo, " +
      "LEAD(Dia) OVER (PARTITION BY Master, Edif ORDER BY Dia) AS Sig FROM Dia), " +
    "Marca AS (SELECT *, CASE WHEN Saldo < -" + tol + " THEN 1 ELSE 0 END AS Neg, " +
      "LAG(CASE WHEN Saldo < -" + tol + " THEN 1 ELSE 0 END) OVER (PARTITION BY Master, Edif ORDER BY Dia) AS NegPrev FROM Corr), " +
    "Tramo AS (SELECT *, CASE WHEN Dia < '" + desde + "' THEN CAST('" + desde + "' AS date) ELSE Dia END AS TIni, " +
      "CASE WHEN Sig IS NULL OR Sig > DATEADD(day,1,'" + hasta + "') THEN DATEADD(day,1,CAST('" + hasta + "' AS date)) ELSE Sig END AS TFin FROM Marca) " +
    "SELECT Master, Edif, " +
      "SUM(CASE WHEN Neg = 1 AND ISNULL(NegPrev,0) = 0 AND Dia BETWEEN '" + desde + "' AND '" + hasta + "' THEN 1 ELSE 0 END) AS Episodios, " +
      "SUM(CASE WHEN Neg = 1 AND TFin > TIni AND Dia <= '" + hasta + "' THEN DATEDIFF(day, TIni, TFin) ELSE 0 END) AS DiasNegativo, " +
      "MIN(CASE WHEN Neg = 1 AND TFin > TIni AND Dia <= '" + hasta + "' THEN CONVERT(varchar(10), TIni, 120) END) AS PrimerNegativo, " +
      "MIN(CASE WHEN TFin > TIni AND Dia <= '" + hasta + "' THEN Saldo END) AS Minimo " +
    "FROM Tramo GROUP BY Master, Edif " +
    "HAVING SUM(CASE WHEN Neg = 1 AND TFin > TIni AND Dia <= '" + hasta + "' THEN 1 ELSE 0 END) > 0";
}


// ══════════════════════════ La serie de saldo ══════════════════════════════

/** Saldo por día de un libro o de un edificio: inicio y cierre de cualquier día por prefijos. */
function _saldosSerie_(porDia) {
  var dias = Object.keys(porDia).sort(), f = dias.map(function (d) { return porDia[d]; }), acum = [], s = 0;
  f.forEach(function (x) { s += x.neto; acum.push(s); });
  var buscar = function (dia, incluir) {   // cuántos días son < dia (o <= dia)
    var lo = 0, hi = dias.length;
    while (lo < hi) { var mid = (lo + hi) >> 1; if (incluir ? dias[mid] <= dia : dias[mid] < dia) lo = mid + 1; else hi = mid; }
    return lo;
  };
  var vacio = { neto: 0, entradas: 0, externas: 0, salidas: 0, toma: 0 };
  return {
    dias: dias, acum: acum,
    inicio: function (dia) { var i = buscar(dia, false); return i ? acum[i - 1] : 0; },
    cierre: function (dia) { var i = buscar(dia, true); return i ? acum[i - 1] : 0; },
    delDia: function (dia) { var i = buscar(dia, false); return i < dias.length && dias[i] === dia ? f[i] : vacio; },
    total: function () { return acum.length ? acum[acum.length - 1] : 0; }
  };
}

/** Una foto del saldo guardado contra el kardex de ese día. */
function _saldosJuzgar_(valor, serie, dia, excluirToma) {
  var x = serie.delDia(dia), ini = serie.inicio(dia), cie = ini + x.neto - (excluirToma ? x.toma : 0);
  if (Math.abs(valor - ini) <= SALDOS_TOL || Math.abs(valor - cie) <= SALDOS_TOL) return { estado: 'cuadra', inicio: ini, cierre: cie };
  var ambiguo = valor >= ini - x.salidas - SALDOS_TOL && valor <= ini + x.entradas + SALDOS_TOL;
  return { estado: ambiguo ? 'ambiguo' : 'no cuadra', inicio: ini, cierre: cie };
}

/** El Stock_Snapshot de cada conteo del WMS de estos códigos, en unidades del master. */
function _saldosFotosWMS_(factor, almacenes) {
  var ss = getWmsSheet_(), shH = ss.getSheetByName('WMS_Conteos_Header'), shD = ss.getSheetByName('WMS_Conteos_Detalle');
  if (!shH || !shD || shH.getLastRow() <= 1 || shD.getLastRow() <= 1) return [];
  var almSet = {}; almacenes.forEach(function (a) { almSet[parseInt(a, 10)] = 1; });
  var cab = {};
  shH.getDataRange().getValues().slice(1).forEach(function (r) {
    var id = String(r[0] || '').trim(); if (!id) return;
    var c = r[1], dia = '', hora = '';
    if (c instanceof Date && !isNaN(c.getTime())) { var t = Utilities.formatDate(c, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm'); dia = t.substring(0, 10); hora = t.substring(11, 16); }
    else if (typeof c === 'string' && /^\d{4}-\d{2}-\d{2}/.test(c.trim())) { dia = c.trim().substring(0, 10); hora = c.trim().substring(11, 16); }
    cab[id] = { dia: dia, hora: hora, alm: parseInt(r[4], 10), estado: String(r[5] || '').trim() };
  });
  var out = [];
  shD.getDataRange().getValues().slice(1).forEach(function (r) {
    var cod = cleanID_(r[2]); if (factor[cod] === undefined) return;
    var h = cab[String(r[1] || '').trim()];
    if (!h || !h.dia || h.estado === 'Cancelado' || (almacenes.length && !almSet[h.alm])) return;
    if (r[6] === '' || r[6] === null || r[6] === undefined || isNaN(parseFloat(r[6]))) return;
    out.push({ alm: h.alm, dia: h.dia, hora: h.hora, doc: String(r[1]).trim(), valor: parseFloat(r[6]) * factor[cod] });
  });
  return out;
}


// ══════════════════════════ La auditoría de un artículo ════════════════════

/**
 * Descuadre por libro con su «desde cuándo», fotos, episodios negativos del
 * edificio con sus documentos, y una historia para reconstruir existencias
 * según el kardex. `factor` es {código: factor} del grupo del master.
 * Devuelve { resultado (serializable), historia (funciones para el Expediente) }.
 */
function _saldosAuditarArticulo_(master, factor, almacenes, fotosWMS, hoy, config) {
  var grupo = Object.keys(factor).sort();
  var alms = almacenes.length ? almacenes : SALDOS_ALMACENES;
  var rows = ejecutarConsultaSQL_(_saldosSqlArticulo_(grupo, alms, config)) || [];
  var libros = {}, guardado = {}, tomas = [];
  rows.forEach(function (r) {
    var a = parseInt(r.Alm, 10), tipo = String(r.Tipo);
    if (tipo === 'K') {
      (libros[a] = libros[a] || {})[String(r.Dia).substring(0, 10)] = { neto: parseFloat(r.Neto) || 0, entradas: parseFloat(r.Entradas) || 0,
        externas: parseFloat(r.EntradasExternas) || 0, salidas: parseFloat(r.Salidas) || 0, toma: parseFloat(r.NetoToma) || 0 };
    } else if (tipo === 'E') guardado[a] = (guardado[a] || 0) + (parseFloat(r.Neto) || 0);
    else tomas.push({ alm: a, dia: String(r.Dia).substring(0, 10), doc: String(r.Doc), valor: parseFloat(r.Neto) || 0 });
  });
  var series = {}, edif = {};
  Object.keys(libros).forEach(function (a) {
    series[a] = _saldosSerie_(libros[a]);
    var k = _saldosEdificioDe_(parseInt(a, 10)), tgt = edif[k] = edif[k] || {};
    Object.keys(libros[a]).forEach(function (d) {
      var x = libros[a][d], y = tgt[d] = tgt[d] || { neto: 0, entradas: 0, externas: 0, salidas: 0, toma: 0 };
      Object.keys(y).forEach(function (c) { y[c] += x[c]; });
    });
  });
  var sEdif = {}; Object.keys(edif).forEach(function (k) { sEdif[k] = _saldosSerie_(edif[k]); });
  var serieDe = function (a) { return series[a] || _saldosSerie_({}); };

  var res = { master: master, libros: [], edificios: [], fotos: [], episodios: [], resumen: '' };
  var todos = {}; Object.keys(libros).concat(Object.keys(guardado)).forEach(function (a) { todos[a] = 1; });
  Object.keys(todos).map(Number).sort(function (a, b) { return a - b; }).forEach(function (a) {
    var k = serieDe(a).total(), g = guardado[a] || 0;
    res.libros.push({ almacen: a, guardado: _saldosRed_(g), kardex: _saldosRed_(k), descuadre: _saldosRed_(g - k) });
  });
  Object.keys(sEdif).forEach(function (k) {
    var g = 0; k.split('+').forEach(function (a) { g += guardado[a] || 0; });
    res.edificios.push({ edificio: k, guardado: _saldosRed_(g), kardex: _saldosRed_(sEdif[k].total()), descuadre: _saldosRed_(g - sEdif[k].total()) });
  });

  tomas.forEach(function (t) {
    var j = _saldosJuzgar_(t.valor, serieDe(t.alm), t.dia, true);
    res.fotos.push({ dia: t.dia, hora: '', almacen: t.alm, fuente: 'toma física del ERP', doc: t.doc, guardado: _saldosRed_(t.valor),
                     kardex_inicio: _saldosRed_(j.inicio), kardex_cierre: _saldosRed_(j.cierre), estado: j.estado });
  });
  (fotosWMS || []).forEach(function (f) {
    var j = _saldosJuzgar_(f.valor, serieDe(f.alm), f.dia, false), k = _saldosEdificioDe_(f.alm), estado = j.estado;
    if (estado !== 'cuadra' && k.indexOf('+') >= 0) {
      // En el 101/102 el Stock_Snapshot puede ser del edificio o de otro libro: si no cuadra con ninguno no se usa.
      estado = sEdif[k] && _saldosJuzgar_(f.valor, sEdif[k], f.dia, false).estado === 'cuadra' ? 'cuadra con el edificio' : 'no comparable';
    }
    res.fotos.push({ dia: f.dia, hora: f.hora, almacen: f.alm, fuente: 'conteo del WMS', doc: f.doc, guardado: _saldosRed_(f.valor),
                     kardex_inicio: _saldosRed_(j.inicio), kardex_cierre: _saldosRed_(j.cierre), estado: estado });
  });
  res.fotos.sort(function (a, b) { var x = a.dia + a.hora, y = b.dia + b.hora; return x < y ? -1 : x > y ? 1 : 0; });

  // desde: fechas ISO (paridad con el motor en Python); desde_texto: lo que se lee, con el documento que lo prueba.
  var fechaTxt = function (d) { var p = String(d).split('-'); return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : d; };
  var cita = function (f) { return f.fuente + ' ' + f.doc; };
  res.libros.forEach(function (lb) {
    if (Math.abs(lb.descuadre) <= SALDOS_TOL) { lb.desde = 'cuadra'; lb.desde_texto = 'cuadra'; return; }
    var fs = res.fotos.filter(function (f) { return f.almacen === lb.almacen && (f.estado === 'cuadra' || f.estado === 'no cuadra'); });
    var ok = fs.filter(function (f) { return f.estado === 'cuadra'; });
    if (!fs.length) { lb.desde = 'sin fotos del saldo guardado para fecharlo'; lb.desde_texto = lb.desde; return; }
    if (!ok.length) {
      lb.desde = 'ya no cuadraba en la foto más antigua, del ' + fs[0].dia; lb.primera_sin_cuadrar = fs[0].dia;
      lb.desde_texto = 'ya no cuadraba en la foto más antigua, del ' + fechaTxt(fs[0].dia) + ' (' + cita(fs[0]) + ')';
      return;
    }
    var ult = ok[ok.length - 1];
    var despues = fs.filter(function (f) { return f.estado === 'no cuadra' && (f.dia + f.hora) > (ult.dia + ult.hora); });
    lb.cuadraba = ult.dia; lb.primera_sin_cuadrar = despues.length ? despues[0].dia : '';
    lb.desde = despues.length ? 'entre el ' + ult.dia + ' y el ' + despues[0].dia : 'después del ' + ult.dia;
    lb.desde_texto = despues.length
      ? 'entre el ' + fechaTxt(ult.dia) + ' (' + cita(ult) + ', cuadraba) y el ' + fechaTxt(despues[0].dia) + ' (' + cita(despues[0]) + ', ya no)'
      : 'después del ' + fechaTxt(ult.dia) + ' (' + cita(ult) + ', la última foto que cuadra)';
  });
  if (res.fotos.length > SALDOS_MAX_FOTOS) res.fotos = res.fotos.slice(-SALDOS_MAX_FOTOS);

  var pares = {};
  Object.keys(sEdif).forEach(function (k) {
    var s = sEdif[k], eps = [], abierto = null;
    s.dias.forEach(function (dia, i) {
      var saldo = s.acum[i];
      if (saldo < -SALDOS_TOL) {
        if (!abierto) abierto = { edificio: k, inicio: dia, minimo: saldo };
        else abierto.minimo = Math.min(abierto.minimo, saldo);
      } else if (abierto) {
        abierto.fin = dia; abierto.dias = _saldosDias_(abierto.inicio, dia); eps.push(abierto); abierto = null;
      }
    });
    if (abierto) { abierto.fin = ''; abierto.dias = _saldosDias_(abierto.inicio, hoy); abierto.sigue = true; eps.push(abierto); }
    eps.slice(-SALDOS_MAX_EPISODIOS).forEach(function (e) {
      e.minimo = _saldosRed_(e.minimo); e.sigue = !!e.sigue; e.abrio = []; e.cerro = [];
      res.episodios.push(e);
      k.split('+').forEach(function (a) { pares[a + '|' + e.inicio] = [a, e.inicio]; if (e.fin) pares[a + '|' + e.fin] = [a, e.fin]; });
    });
  });
  if (Object.keys(pares).length) {
    var docs = ejecutarConsultaSQL_(_saldosSqlDocs_(grupo, Object.keys(pares).map(function (x) { return pares[x]; }), config)) || [];
    var elegir = function (e, dia, signo) {
      var alms2 = e.edificio.split('+').map(Number);
      return docs.filter(function (d) { return String(d.Dia).substring(0, 10) === dia && alms2.indexOf(parseInt(d.Alm, 10)) >= 0 && signo * (parseFloat(d.Neto) || 0) > 0; })
        .sort(function (a, b) { return (Math.abs(parseFloat(b.Neto)) - Math.abs(parseFloat(a.Neto))) || (String(a.Doc) < String(b.Doc) ? -1 : 1); }).slice(0, 3)
        .map(function (d) { return { doc: String(d.Doc), clase: String(d.Clase || '').trim(), almacen: parseInt(d.Alm, 10), cantidad: _saldosRed_(d.Neto) }; });
    };
    res.episodios.forEach(function (e) { e.abrio = elegir(e, e.inicio, -1); if (e.fin) e.cerro = elegir(e, e.fin, 1); });
  }
  res.episodios.sort(function (a, b) { return a.inicio < b.inicio ? 1 : a.inicio > b.inicio ? -1 : 0; });

  var desc = res.libros.filter(function (l) { return Math.abs(l.descuadre) > SALDOS_TOL; });
  var abiertos = res.episodios.filter(function (e) { return e.sigue; });
  var partes = [];
  if (abiertos.length) partes.push('El kardex del ' + abiertos[0].edificio + ' está en negativo desde el ' + abiertos[0].inicio + ': hay salidas registradas sin la entrada que las cubra.');
  desc.forEach(function (l) { partes.push('En el ' + l.almacen + ' el ERP guarda ' + l.guardado + ' y su kardex suma ' + l.kardex + ': descuadre de ' + l.descuadre + ', ' + l.desde + '.'); });
  if (res.episodios.length && !abiertos.length) partes.push('Cerró días en negativo ' + res.episodios.length + (res.episodios.length === 1 ? ' vez' : ' veces') + ' y se cubrió; el último desde el ' + res.episodios[0].inicio + '.');
  res.resumen = partes.length ? partes.join(' ') : 'El saldo guardado cuadra con el kardex y el edificio nunca cerró un día en negativo.';

  var historia = {
    almacenes: Object.keys(todos).map(Number),
    alInicio: function (a, dia) { return serieDe(a).inicio(dia); },
    alCierre: function (a, dia) { return serieDe(a).cierre(dia); },
    entradas: function (a, dia, sinInternos) { var x = serieDe(a).delDia(dia); return sinInternos ? x.externas : x.entradas; },
    juzgarFoto: function (valor, a, dia) { return _saldosJuzgar_(valor, serieDe(a), dia, false); }
  };
  return { resultado: res, historia: historia };
}


// ══════════════════════════ El reporte ═════════════════════════════════════

/**
 * Filtros: sucursal (101 trae el 102), fechaInicio y fechaFin (período en que
 * se buscan días en negativo). Descuadres y negativos de hoy no dependen del
 * período.
 */
function getReporteSaldos_(filtros) {
  filtros = filtros || {};
  var config = getDbConfig_(), avisos = [];
  var hoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd');
  var hasta = _saldosIso_(filtros.fechaFin) || hoy, desde = _saldosIso_(filtros.fechaInicio) || (hasta.substring(0, 4) + '-01-01');
  if (desde > hasta) { var t = desde; desde = hasta; hasta = t; avisos.push('El rango estaba al revés y se invirtió.'); }
  var suc = parseInt(String(filtros.sucursal || '').replace(/\+.*$/, ''), 10);
  var almacenes = suc ? (SALDOS_LIGADOS[suc] || [suc]) : SALDOS_ALMACENES;
  if (suc && SALDOS_LIGADOS[suc]) avisos.push('El ' + suc + ' se consultó con el ' + SALDOS_LIGADOS[suc].filter(function (a) { return a !== suc; }).join(', ') + ': los negativos se miden sobre el edificio.');

  var tot = ejecutarConsultaSQL_(_saldosSqlListadoTotales_(almacenes, config)) || [];
  var eps = ejecutarConsultaSQL_(_saldosSqlListadoEpisodios_(almacenes, desde, hasta, config)) || [];
  var art = {};
  var fila = function (m, edif) {
    var k = m + '|' + edif;
    return art[k] = art[k] || { codigo: m, edificio: edif, libros: {}, dias_en_negativo: 0, episodios: 0, primer_negativo: '', minimo: '' };
  };
  tot.forEach(function (r) {
    var m = cleanID_(r.Master), a = parseInt(r.Alm, 10), x = fila(m, _saldosEdificioDe_(a));
    var lb = x.libros[a] = x.libros[a] || { kardex: 0, guardado: 0 };
    if (String(r.Tipo) === 'K') lb.kardex += parseFloat(r.Cant) || 0; else lb.guardado += parseFloat(r.Cant) || 0;
  });
  eps.forEach(function (r) {
    var m = cleanID_(r.Master), e = parseInt(r.Edif, 10), x = fila(m, _saldosEdificioDe_(e));
    x.dias_en_negativo = parseInt(r.DiasNegativo, 10) || 0; x.episodios = parseInt(r.Episodios, 10) || 0;
    x.primer_negativo = String(r.PrimerNegativo || '').substring(0, 10); x.minimo = _saldosRed_(r.Minimo);
  });

  var marcadas = [];
  Object.keys(art).forEach(function (k) {
    var x = art[k], g = 0, kx = 0, descLibros = [];
    Object.keys(x.libros).forEach(function (a) {
      var lb = x.libros[a]; g += lb.guardado; kx += lb.kardex;
      if (Math.abs(lb.guardado - lb.kardex) > SALDOS_TOL) descLibros.push(a + ': ' + (lb.guardado - lb.kardex > 0 ? '+' : '') + _saldosRed_(lb.guardado - lb.kardex));
    });
    x.guardado = _saldosRed_(g); x.kardex = _saldosRed_(kx); x.descuadre = _saldosRed_(g - kx); x.libros_descuadrados = descLibros.join(' · ');
    if (descLibros.length || x.guardado < -SALDOS_TOL || x.kardex < -SALDOS_TOL || x.dias_en_negativo > 0) marcadas.push(x);
  });
  if (!marcadas.length) return { kpis: { 'Artículos auditados': Object.keys(art).length }, data: [], avisos: avisos.concat(['Ningún saldo negativo ni descuadrado en esos almacenes.']) };

  var nombres = {};
  for (var i = 0; i < marcadas.length; i += 500) {
    var bloque = marcadas.slice(i, i + 500).map(function (x) { return x.codigo; });
    (ejecutarConsultaSQL_("SELECT a.ArticuloID, a.Nombre, cl.Nombre AS Clase, a.CostoPromedio FROM " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) " +
      "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases cl WITH (NOLOCK) ON cl.ClaseID = a.ClaseID WHERE a.ArticuloID IN (" + _saldosLista_(bloque) + ")") || [])
      .forEach(function (r) { nombres[cleanID_(r.ArticuloID)] = r; });
  }
  var num = function (n) { return (n > 0 ? '+' : '') + _saldosRed_(n); };
  var data = marcadas.map(function (x) {
    var n = nombres[x.codigo] || {}, costo = parseFloat(n.CostoPromedio) || 0, lect = [];
    if (x.kardex < -SALDOS_TOL) lect.push('El kardex está en ' + num(x.kardex) + ': hay salidas registradas sin la entrada que las cubra.');
    else if (x.guardado < -SALDOS_TOL) lect.push('El ERP guarda ' + num(x.guardado) + ' pero su kardex suma ' + num(x.kardex) + ': el negativo es del saldo guardado, no de los documentos.');
    if (x.libros_descuadrados && !(x.guardado < -SALDOS_TOL && x.kardex >= -SALDOS_TOL)) lect.push('El saldo guardado no cuadra con su kardex (' + x.libros_descuadrados + '). El Expediente dice desde cuándo.');
    if (x.dias_en_negativo > 0 && x.kardex >= -SALDOS_TOL) lect.push('Estuvo ' + x.dias_en_negativo + ' días en negativo en el período y se cubrió: salidas antes que la entrada.');
    return { codigo: x.codigo, producto: String(n.Nombre || '').trim(), clase: String(n.Clase || '').trim(), almacen: x.edificio,
             guardado: x.guardado, kardex: x.kardex, descuadre: x.descuadre, libros_descuadrados: x.libros_descuadrados,
             'RD$ descuadre': Math.round(x.descuadre * costo),
             negativo_guardado: x.guardado < -SALDOS_TOL ? 'sí' : '', negativo_kardex: x.kardex < -SALDOS_TOL ? 'sí' : '',
             dias_en_negativo: x.dias_en_negativo, episodios: x.episodios, primer_negativo: x.primer_negativo, minimo: x.minimo, lectura: lect.join(' ') };
  });
  var peso = function (r) { return (r.negativo_kardex ? 4 : 0) + (r.negativo_guardado ? 2 : 0) + (r.libros_descuadrados ? 1 : 0); };
  data.sort(function (a, b) { return (peso(b) - peso(a)) || (Math.abs(b['RD$ descuadre']) - Math.abs(a['RD$ descuadre'])) || (b.dias_en_negativo - a.dias_en_negativo); });

  var cuenta = function (fn) { return data.filter(fn).length; };
  var kpis = {
    'Kardex en negativo hoy': cuenta(function (r) { return r.negativo_kardex; }),
    'Negativo solo en el saldo guardado': cuenta(function (r) { return r.negativo_guardado && !r.negativo_kardex; }),
    'Saldos descuadrados': cuenta(function (r) { return r.libros_descuadrados; }),
    'Días en negativo en el período': cuenta(function (r) { return r.dias_en_negativo > 0; }),
    'RD$ del descuadre': data.reduce(function (s, r) { return s + Math.abs(r['RD$ descuadre']); }, 0)
  };
  var resumen = {
    'Kardex en negativo hoy': 'Artículos cuyo edificio tiene hoy más salidas que entradas registradas: falta registrar una entrada o sobra una salida.',
    'Negativo solo en el saldo guardado': 'El ERP guarda un negativo que sus documentos no sostienen: es descuadre del registro.',
    'Saldos descuadrados': 'La existencia guardada no cuadra con la suma de su kardex. Un conteo contra ese teórico encuentra una diferencia que no es física.',
    'Días en negativo en el período': 'Artículos que cerraron al menos un día del ' + desde + ' al ' + hasta + ' con el edificio en negativo.',
    'RD$ del descuadre': 'El descuadre de los saldos guardados al costo promedio, en valor absoluto.'
  };
  return { kpis: kpis, resumen: resumen, data: data, avisos: avisos, periodo: { desde: desde, hasta: hasta, almacenes: almacenes } };
}
