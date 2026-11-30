/**
 * ============================================================================
 * CONTEOS Y CÓMO SE CERRÓ CADA DIFERENCIA (Controller_ConteosCierre.gs)
 * ============================================================================
 *
 * QUÉ RESPONDE
 *
 *   Qué se contó en un rango, qué diferencia arrojó cada renglón, y —lo que no
 *   responde ningún otro reporte— CÓMO se cerró esa diferencia. Hay dos formas
 *   de cerrarla y las dos cuentan:
 *
 *     · con un AJUSTE en el ERP, que corrige el libro;
 *     · con otro CONTEO posterior que cuadró, que dice que la diferencia no
 *       existía: alguien contó mal, o la mercancía apareció.
 *
 *   Y una tercera posibilidad, que es la que importa: que no se cerrara de
 *   ninguna de las dos formas.
 *
 * POR QUÉ NO BASTA CON MIRAR EL ERP
 *
 *   La Reconciliación Conteo → ERP ya compara contra los ajustes. Pero un
 *   recuento que cuadra cierra el asunto igual de bien, y mirando solo el ERP
 *   ese renglón sale «pendiente de postear» para siempre. De 4,511 renglones de
 *   conteo, 2,408 arrojaron diferencia: decidir cuáles siguen vivos mirando una
 *   sola vía deja fuera a los que se resolvieron contando otra vez.
 *
 * CÓMO SE RECONOCE EL AJUSTE
 *
 *   Del mismo master, en el mismo edificio (el 101 y el 102 son uno), posterior
 *   al cierre, y que CUADRE en cantidad y en signo: contar de menos se corrige
 *   sacando. Que exista otro ajuste del mismo código no prueba nada — en nueve
 *   meses casi siempre hay alguno.
 *
 * CÓMO SE RECONOCE EL RECUENTO
 *
 *   Otro conteo del mismo código y almacén, cerrado después de este, con el
 *   renglón contado. Si cuadró, la diferencia se cerró; si volvió a salir con
 *   diferencia, eso es reincidencia y se dice.
 *
 * UNA FILA POR PRODUCTO Y CADENA
 *
 *   Un recuento (ConteoPadreID) es el mismo asunto que su padre, no otro. Si el
 *   producto dio diferencia en el padre y en el hijo, la fila es UNA: la del
 *   último conteo de la cadena que arrojó diferencia, con la trayectoria
 *   completa (−10 → −5) y si SUBIÓ, BAJÓ o CUADRÓ.
 *
 * EL CIERRE SE DECIDE POR PRODUCTO
 *
 *   Una diferencia sigue viva hasta que algo la cierra: un ajuste que la cubre
 *   o un conteo que cuadra. Si antes de eso el producto se vuelve a contar —una
 *   recepción nueva, otra cadena—, ese conteo vuelve a medir la MISMA
 *   diferencia: ya trae la anterior adentro. El ajuste se busca contra esa
 *   última medición, y lo que se decide lo dicen TODAS las filas del producto:
 *   el 001016010004 dio +5 el 26/08 y +6 el 01/09, el ERP ajustó +5 el 30/09, y
 *   antes el +5 salía «ajustado» y el +6 «sin cerrar». Cada cadena sigue
 *   teniendo su fila; el dinero abierto se cuenta una vez, en la más reciente.
 *
 * EL AJUSTE EN PARTE
 *
 *   Si ningún asiento cuadra solo, varios del mismo signo pueden cuadrar
 *   juntos. Si no llegan pero cubren la mitad o más, la fila sale «ajustado en
 *   parte» y dice cuánto queda: el +6 ajustado con +5 deja +1 abierto.
 */

var CCIERRE_CLASES_AJUSTE = '8,9,17,18';   // tomas físicas y ajustes manuales
var CCIERRE_DIAS_HABILES = 3;              // ventana para considerar el ajuste «a tiempo»
var CCIERRE_TOL = 0.001;                   // menos de esto es residuo de decimales
var CCIERRE_MARGEN_PCT = 0.02;             // el ERP redondea y el WMS no
var CCIERRE_MARGEN_MIN = 0.5;
var CCIERRE_MAX_DIAS = 400;                // tope del rango
var CCIERRE_LAG = 60;                      // días que se miran después del rango para el cierre
var CCIERRE_MAX_MASTERS = 3000;            // más que esto y la consulta va sin filtro de masters
// Un ajuste que cubre menos de la mitad de la diferencia no prueba que sea de
// ella: en nueve meses casi todo código tiene algún ajuste chico. Desde la mitad
// se dice «ajustado en parte» y cuánto queda.
var CCIERRE_PARCIAL_MIN = 0.5;

// Un fisico que multiplica al teorico por cincuenta no es mercancia, es un
// dedazo: alguien tecleo 100000 donde iban 100. Dieciseis renglones de 2,388
// concentraban RD$205 de los RD$230 millones; marcandolos, lo que queda abierto
// son RD$25 millones, que es una cifra que se puede mirar.
var CCIERRE_DUDOSO_VECES = 50;
var CCIERRE_DUDOSO_SIN_TEORICO = 1000;

var CCIERRE_ABIERTOS = { 'Abierto': 1, 'Conteo Iniciado': 1 };
var CCIERRE_CANCELADOS = { 'Cancelado': 1, 'Cancelado - No Cumplimiento': 1 };

function _ccRed_(n) { return Math.round((parseFloat(n) || 0) * 1000) / 1000; }

/**
 * ¿El físico tecleado es creíble frente al teórico?
 *
 * Hacen falta las DOS condiciones: que multiplique al teórico y que sea grande
 * en unidades. Solo con la proporción, un teórico de 0.0001 —residuo de
 * decimales, que en estos datos abunda— convierte un físico de 0.32 en
 * «dudoso»: marcaba 83 renglones normales de 95.
 */
function _ccDudoso_(teorico, fisico) {
  if (fisico === null || fisico === undefined) return false;
  var t = Math.max(parseFloat(teorico) || 0, 1), f = Math.abs(parseFloat(fisico) || 0);
  return f >= CCIERRE_DUDOSO_SIN_TEORICO && (f / t) >= CCIERRE_DUDOSO_VECES;
}
function _ccNum_(v) {
  if (v === '' || v === null || v === undefined) return null;
  var n = parseFloat(String(v).replace(/,/g, ''));
  return isNaN(n) ? null : n;
}
function _ccTxt_(v) { return String(v === null || v === undefined ? '' : v).trim(); }

/**
 * 'YYYY-MM-DD HH:mm:ss' de una celda de fecha, venga como Date o como texto.
 *
 * En la hoja viva `getValues()` devuelve un Date y `String(fecha)` da
 * «Tue Sep 01 2026 17:00:00 GMT-0400»: comparado contra un rango 'YYYY-MM-DD'
 * queda siempre fuera, y el reporte sale vacío teniendo diferencias. El texto
 * se toma tal cual, sin `new Date`, que lo leería en UTC y correría el día.
 * Es la misma regla de `_expMomento_` del Expediente, escrita aquí para que el
 * módulo no dependa de otro controlador.
 */
function _ccMomento_(v) {
  if (v === '' || v === null || v === undefined) return '';
  if (typeof v === 'string') {
    var m = /^(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?/.exec(v.trim());
    if (m) return m[1] + ' ' + (m[2] || '00') + ':' + (m[3] || '00') + ':' + (m[4] || '00');
    var f = new Date(v);
    return isNaN(f.getTime()) ? '' : Utilities.formatDate(f, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  }
  if (typeof v.getTime === 'function') return isNaN(v.getTime()) ? '' : Utilities.formatDate(v, SCRIPT_TIMEZONE, 'yyyy-MM-dd HH:mm:ss');
  return '';
}
function _ccEdificio_(alm) { return (String(alm) === '101' || String(alm) === '102') ? 'SEDE' : String(alm); }
function _ccDia_(f) { var p = String(f).substring(0, 10).split('-'); return Math.round(Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000); }
function _ccSumar_(f, n) { var d = new Date(String(f).substring(0, 10) + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().substring(0, 10); }
function _ccDdMm_(f) { var p = _ccTxt_(f).substring(0, 10).split('-'); return p.length === 3 ? p[2] + '/' + p[1] : _ccTxt_(f); }

/**
 * Días hábiles entre dos fechas: el fin de semana no cuenta para un plazo.
 * El día que se cuenta es el de salida, no el de llegada: de lunes a miércoles
 * van dos (lunes y martes), y de viernes a lunes va uno (el viernes).
 */
function _ccHabiles_(a, b) {
  var d1 = _ccDia_(a), d2 = _ccDia_(b), n = 0;
  for (var d = d1; d < d2; d++) {
    var dia = (d % 7 + 11) % 7;   // el día 0 del epoch fue jueves (getUTCDay = 4)
    if (dia !== 0 && dia !== 6) n++;
  }
  return n;
}

/**
 * Los ajustes del ERP del período, por master y edificio, con su signo. Con
 * `masters`, solo los de esos masters: la historia de un asunto puede empezar
 * meses antes del rango, y traer todos los ajustes de esos meses sería traer
 * las tomas físicas completas.
 */
function _ccSqlAjustes_(desde, hasta, config, masters) {
  var filtro = '';
  if (masters && masters.length && masters.length <= CCIERRE_MAX_MASTERS) {
    filtro = "AND COALESCE(dep.MasterID, d.ArticuloID) IN (" +
             masters.map(function (m) { return "'" + String(m).replace(/'/g, "''") + "'"; }).join(',') + ") ";
  }
  var bloque = function (emp, base) {
    return "SELECT '" + emp + "' AS Empresa, COALESCE(dep.MasterID, d.ArticuloID) AS Master, d.AlmacenID AS Alm, " +
           "CONVERT(varchar(10), m.Fecha, 120) AS Fecha, m.Documento AS Doc, d.ClaseMovimientoID AS Clase, " +
           "SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE -d.Cantidad END * COALESCE(dep.Factor, 1)) AS Cant " +
           "FROM " + base + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
           "JOIN " + base + ".dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID " +
           "JOIN " + base + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID " +
           "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID " +
           "WHERE d.ClaseMovimientoID IN (" + CCIERRE_CLASES_AJUSTE + ") AND d.AlmacenID NOT IN (0,204) " +
           "AND m.Fecha >= '" + desde + "' AND m.Fecha < DATEADD(day, 1, '" + hasta + "') " + filtro +
           "GROUP BY COALESCE(dep.MasterID, d.ArticuloID), d.AlmacenID, CONVERT(varchar(10), m.Fecha, 120), m.Documento, d.ClaseMovimientoID";
  };
  return bloque('DPE', config.dbDpe) + " UNION ALL " + bloque('OPT', config.dbSic);
}

/** El master de cada código, para juntar un dependiente con el suyo. */
function _ccSqlMasters_(config) {
  return "SELECT ArticuloID AS Art, MasterID AS Master FROM " + config.dbDpe +
         ".dbo.TinvArticulosDependientes WITH (NOLOCK)";
}

/**
 * Los renglones de conteo del WMS con su cabecera, ya convertidos.
 * Un renglón sin cantidad tecleada NO es un cero: es que nadie lo contó.
 */
function _ccLeerWMS_() {
  var ss = getWmsSheet_();
  var shH = ss.getSheetByName('WMS_Conteos_Header');
  var shD = ss.getSheetByName('WMS_Conteos_Detalle');
  if (!shH || shH.getLastRow() <= 1) return { cab: {}, lineas: [] };

  var cab = {};
  shH.getDataRange().getValues().slice(1).forEach(function (r) {
    var id = _ccTxt_(r[0]);
    if (!id) return;
    var creado = _ccMomento_(r[1]), cerro = _ccMomento_(r[8]);
    cab[id] = { id: id, creado: creado.substring(0, 10), tipo: _ccTxt_(r[2]), alm: _ccTxt_(r[4]),
                estado: _ccTxt_(r[5]), usuario: _ccTxt_(r[6]), cierre: cerro.substring(0, 10),
                motivo: _ccTxt_(r[9]), padre: _ccTxt_(r[14]),
                momento: cerro || creado };
  });
  // El origen es el de la RAÍZ de la cadena: un recuento de un recuento de una
  // recepción sigue siendo una recepción.
  var raiz = function (id) {
    var visto = {}, c = id;
    while (cab[c] && cab[c].padre && !visto[c]) { visto[c] = 1; c = cab[c].padre; }
    return c;
  };
  Object.keys(cab).forEach(function (id) {
    cab[id].raiz = raiz(id);
    var r = cab[cab[id].raiz] || cab[id];
    cab[id].origen = /recep/i.test(r.tipo) ? 'recepción' : 'conteo';
  });

  var lineas = [];
  if (shD && shD.getLastRow() > 1) {
    shD.getDataRange().getValues().slice(1).forEach(function (r) {
      var c = cab[_ccTxt_(r[1])];
      if (!c) return;
      var contado = _ccTxt_(r[8]) !== '' || _ccTxt_(r[9]) !== '';
      lineas.push({ conteo: c.id, codigo: cleanID_(r[2]), producto: _ccTxt_(r[3]), umb: _ccTxt_(r[4]),
                    teorico: _ccNum_(r[6]), costo: _ccNum_(r[7]) || 0, fisico: _ccNum_(r[12]),
                    contado: contado, diferencia: contado ? _ccNum_(r[14]) : null, cab: c });
    });
  }
  return { cab: cab, lineas: lineas };
}

/**
 * El reporte. Una fila por renglón contado con diferencia, y cómo se cerró.
 */
function getReporteConteosCierre_(filtros) {
  filtros = filtros || {};
  var config = getDbConfig_();
  var hoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd');
  var desde = _ccTxt_(filtros.fechaInicio).substring(0, 10) || _ccSumar_(hoy, -30);
  var hasta = _ccTxt_(filtros.fechaFin).substring(0, 10) || hoy;
  var avisos = [];
  if (desde > hasta) { var t = desde; desde = hasta; hasta = t; avisos.push('El rango estaba al revés: se invirtió para poder calcular.'); }
  if (_ccDia_(hasta) - _ccDia_(desde) > CCIERRE_MAX_DIAS) {
    throw new Error('El rango tiene ' + (_ccDia_(hasta) - _ccDia_(desde)) + ' días y el máximo es ' + CCIERRE_MAX_DIAS + '.');
  }
  var suc = _ccTxt_(filtros.sucursal);
  var almacenes = suc === '101' || suc === '102' ? ['101', '102'] : suc ? [suc] : [];

  var wms = _ccLeerWMS_();
  if (!wms.lineas.length) return { kpis: { 'Sin datos del WMS': 0 }, data: [], avisos: ['El WMS no devolvió conteos.'] };

  // El master de cada código.
  var master = {};
  (ejecutarConsultaSQL_(_ccSqlMasters_(config)) || []).forEach(function (r) {
    master[cleanID_(r.Art)] = cleanID_(r.Master);
  });
  var delMaster = function (c) { return master[c] || c; };

  // Los conteos CERRADOS de cada código y almacén, en orden. De aquí salen los
  // asuntos (ver abajo) y los recuentos.
  var cerrado = function (c) { return !CCIERRE_ABIERTOS[c.estado] && !CCIERRE_CANCELADOS[c.estado]; };
  var difDe = function (l) { return l.diferencia === null ? null : _ccRed_(l.diferencia); };
  var conDif = function (l) { return Math.abs(difDe(l)) > CCIERRE_TOL; };
  var fechaDe = function (l) { return l.cab.cierre || l.cab.creado; };
  var porCodigo = {};
  wms.lineas.forEach(function (l) {
    if (!l.contado || !cerrado(l.cab) || difDe(l) === null) return;
    var k = l.codigo + '|' + l.cab.alm;
    (porCodigo[k] = porCodigo[k] || []).push(l);
  });
  var porMomento = function (a, b) { return a.cab.momento < b.cab.momento ? -1 : a.cab.momento > b.cab.momento ? 1 : 0; };

  // Los productos con algo que decir en el rango, y desde cuándo hay que mirar
  // el ERP para entender su historia: un asunto puede haber empezado meses antes
  // del rango, y saber si aquella diferencia se ajustó decide si la de ahora es
  // la misma o es otra.
  var claves = [], masters = {}, desdeAjustes = desde, hastaAjustes = hasta;
  Object.keys(porCodigo).forEach(function (k) {
    var pasos = porCodigo[k].sort(porMomento);
    if (almacenes.length && almacenes.indexOf(pasos[0].cab.alm) < 0) return;
    if (!pasos.some(function (x) { var f = fechaDe(x); return conDif(x) && f >= desde && f <= hasta; })) return;
    claves.push(k);
    masters[delMaster(pasos[0].codigo)] = 1;
    var f0 = fechaDe(pasos[0]), fN = fechaDe(pasos[pasos.length - 1]);
    if (f0 && f0 < desdeAjustes) desdeAjustes = f0;
    if (fN && fN > hastaAjustes) hastaAjustes = fN;
  });

  // Los ajustes del ERP de esos masters, desde el primer conteo de su historia
  // hasta el último + el lag.
  var ajustes = {};
  if (claves.length) {
    (ejecutarConsultaSQL_(_ccSqlAjustes_(desdeAjustes, _ccSumar_(hastaAjustes, CCIERRE_LAG), config, Object.keys(masters))) || []).forEach(function (r) {
      var k = cleanID_(r.Master) + '|' + _ccEdificio_(r.Alm);
      (ajustes[k] = ajustes[k] || []).push({ fecha: _ccTxt_(r.Fecha).substring(0, 10), doc: _ccTxt_(r.Doc),
                                             clase: _ccTxt_(r.Clase), cant: parseFloat(r.Cant) || 0 });
    });
  }

  var fmtDif = function (d) { return d > 0 ? '+' + d : d < 0 ? '−' + Math.abs(d) : '0'; };

  /**
   * Lo que el ERP ajustó de una diferencia entre dos fechas.
   *
   * Un asiento que cuadra en cantidad y signo; si no lo hay, varios del mismo
   * signo que juntos cuadran; y si no llegan, cuánto cubrieron. Un asiento de
   * signo contrario, o más grande que lo que queda, no es de esta diferencia.
   * `hastaF` cierra la ventana: si otro conteo volvió a ver la diferencia, el
   * ajuste de ese mismo día es del otro conteo (salvo que ese conteo cuadrara:
   * entonces el ajuste fue lo que la hizo cuadrar).
   */
  var ajustesDe = function (l, dif, desdeF, hastaF, incluyeHasta) {
    var margen = Math.max(CCIERRE_MARGEN_MIN, Math.abs(dif) * CCIERRE_MARGEN_PCT);
    var cand = (ajustes[delMaster(l.codigo) + '|' + _ccEdificio_(l.cab.alm)] || []).filter(function (a) {
      return a.fecha >= desdeF && (!hastaF || (incluyeHasta ? a.fecha <= hastaF : a.fecha < hastaF));
    }).sort(function (a, b) { return a.fecha < b.fecha ? -1 : a.fecha > b.fecha ? 1 : 0; });
    var uno = cand.filter(function (a) { return Math.abs(a.cant - dif) <= margen; })[0];
    if (uno) return { completo: true, docs: [uno], suma: _ccRed_(uno.cant), fecha: uno.fecha, resto: 0 };
    var docs = [], suma = 0;
    for (var i = 0; i < cand.length; i++) {
      var a = cand[i];
      if (a.cant * dif <= 0 || Math.abs(suma + a.cant) > Math.abs(dif) + margen) continue;
      docs.push(a); suma += a.cant;
      if (Math.abs(suma - dif) <= margen) return { completo: true, docs: docs, suma: _ccRed_(suma), fecha: a.fecha, resto: 0 };
    }
    if (!docs.length) return null;
    return { completo: false, docs: docs, suma: _ccRed_(suma), fecha: docs[docs.length - 1].fecha, resto: _ccRed_(dif - suma) };
  };
  var nombrarDocs = function (aj) { return aj.docs.map(function (a) { return a.doc; }).join(' + '); };
  // El de siempre: UN asiento que cuadra con la diferencia de esa fila. Con
  // `antesDe`, solo los de días anteriores: si el siguiente conteo todavía vio
  // la diferencia, el ajuste de ese mismo día es del siguiente.
  var buscarAjuste = function (l, dif, desdeF, antesDe) {
    var margen = Math.max(CCIERRE_MARGEN_MIN, Math.abs(dif) * CCIERRE_MARGEN_PCT);
    return (ajustes[delMaster(l.codigo) + '|' + _ccEdificio_(l.cab.alm)] || []).filter(function (a) {
      return a.fecha >= desdeF && (!antesDe || a.fecha < antesDe) && Math.abs(a.cant - dif) <= margen;
    }).sort(function (a, b) { return a.fecha < b.fecha ? -1 : 1; })[0] || null;
  };

  // ── Los asuntos ──
  // Una diferencia es un asunto hasta que algo la cierra: un ajuste del ERP que
  // la cubre o un conteo que cuadra. Si el producto se vuelve a contar ANTES de
  // eso, el conteo nuevo no es otro problema: vuelve a medir el mismo, y su
  // diferencia ya trae la anterior adentro (el teórico no cambió, nadie lo
  // corrigió). Antes cada cadena era una fila: el 26/08 una recepción del
  // 001016010004 dio +5 y el 01/09 otra dio +6; el ERP ajustó +5 el 30/09 y el
  // +5 viejo salía «ajustado» mientras el +6 —la medición vigente— salía «sin
  // cerrar», y el dinero se sumaba dos veces. Los recuentos de una misma cadena
  // (ConteoPadreID) son siempre el mismo asunto, como antes.
  var episodios = [];
  var anotar = function (ep, s) {
    ep.pasos.push(s);
    if (conDif(s)) { ep.ult = s; ep.cuadrado = false; } else { ep.cuadrado = true; }
  };
  claves.forEach(function (k) {
    var ep = null, dueno = {};
    porCodigo[k].forEach(function (s) {
      // Una cadena pertenece entera al asunto donde empezó: su recuento va con
      // ella aunque en medio otro conteo haya cerrado y abierto otro asunto.
      // Partirla cambiaba la fila y el recuento que la cerró.
      var suyo = dueno[s.cab.raiz];
      if (suyo) { anotar(suyo, s); return; }
      if (ep) {
        var cerroAntes = ep.cuadrado ||
          (ep.ult && !!(function (aj) { return aj && aj.completo; })(ajustesDe(ep.ult, difDe(ep.ult), fechaDe(ep.ult), fechaDe(s), false)));
        if (cerroAntes) ep = null;
      }
      if (!ep) { ep = { k: k, pasos: [], ult: null, cuadrado: true }; episodios.push(ep); }
      dueno[s.cab.raiz] = ep;
      anotar(ep, s);
    });
  });

  var data = [], kpi = { total: 0, ajustado: 0, tarde: 0, parcial: 0, recontado: 0, reincidente: 0, sin_cerrar: 0,
                         rd_abierto: 0, dudosos: 0, rd_dudoso: 0,
                         cadenas: 0, subio: 0, bajo: 0, cuadro_cadena: 0 };
  episodios.forEach(function (ep) {
    var pasos = ep.pasos;

    // ── Cómo terminó el asunto ──
    // Se decide UNA vez, con la última medición, y lo dicen todas sus filas: si
    // el ERP ajustó el producto, ninguna de sus filas puede seguir «sin cerrar».
    var iDef = -1;
    pasos.forEach(function (x, i) { if (conDif(x)) iDef = i; });
    if (iDef < 0) return;
    var def = pasos[iDef], difDef = difDe(def);
    var cerrador = pasos[iDef + 1] || null;              // solo puede ser un conteo que cuadró
    var despues = porCodigo[ep.k].filter(function (x) { return x.cab.momento > def.cab.momento && pasos.indexOf(x) < 0; })[0] || null;
    var finVentana = cerrador ? fechaDe(cerrador) : despues ? fechaDe(despues) : null;
    var aj = ajustesDe(def, difDef, fechaDe(def), finVentana, !!cerrador);
    var completo = aj && aj.completo ? aj : null;
    var parcial = aj && !aj.completo && Math.abs(aj.suma) >= Math.abs(difDef) * CCIERRE_PARCIAL_MIN ? aj : null;
    // Un ajuste que no alcanza para decir nada, o de signo contrario: no cierra,
    // pero tampoco es cierto que «nadie lo ajustó».
    var chico = aj && !completo && !parcial ? aj : null;
    if (!aj) {
      var sueltos = (ajustes[delMaster(def.codigo) + '|' + _ccEdificio_(def.cab.alm)] || []).filter(function (a) {
        return a.fecha >= fechaDe(def) && (!finVentana || a.fecha < finVentana);
      }).sort(function (a, b) { return a.fecha < b.fecha ? -1 : 1; });
      if (sueltos.length) chico = { docs: sueltos, suma: _ccRed_(sueltos.reduce(function (t, a) { return t + a.cant; }, 0)),
                                    fecha: sueltos[sueltos.length - 1].fecha };
    }
    var desenlace = completo ? 'ajuste' : cerrador ? 'cuadro' : parcial ? 'parcial' : 'abierto';
    var conQue = function (a) {
      return a.docs.length > 1 ? 'con ' + a.docs.length + ' asientos (' + nombrarDocs(a) + ')' : 'con el ' + a.docs[0].doc;
    };

    // ── Una fila por cadena, como siempre ──
    var cadenas = [], porRaiz = {};
    pasos.forEach(function (x) {
      var r = x.cab.raiz;
      if (!porRaiz[r]) { porRaiz[r] = []; cadenas.push(porRaiz[r]); }
      porRaiz[r].push(x);
    });
    var filas = [];
    cadenas.forEach(function (cad) {
      // El renglón definitivo es el ÚLTIMO de la cadena que arrojó diferencia. Lo
      // que venga después en la cadena solo puede ser un recuento que cuadró.
      var iUlt = -1;
      cad.forEach(function (x, i) { if (conDif(x)) iUlt = i; });
      if (iUlt < 0) return;
      var l = cad[iUlt], c = l.cab, dif = difDe(l);
      var cierre = fechaDe(l);
      if (!cierre || cierre < desde || cierre > hasta) return;
      kpi.total++;
      var esDef = l === def;

      // ── La trayectoria dentro de la cadena ──
      var enCadena = cad[iUlt + 1] || null;                // existe solo si la cadena cuadró después
      var anterior = iUlt > 0 ? difDe(cad[iUlt - 1]) : null;
      var trayectoria = cad.map(function (x) { return fmtDif(difDe(x)); }).join(' → ');
      var evolucion = '';
      if (enCadena) evolucion = 'CUADRÓ';
      else if (anterior !== null) {
        if (Math.abs(anterior) <= CCIERRE_TOL) evolucion = 'APARECIÓ';
        else if (anterior * dif < 0) evolucion = 'CAMBIÓ DE SIGNO';
        else if (Math.abs(Math.abs(dif) - Math.abs(anterior)) <= CCIERRE_TOL) evolucion = 'IGUAL';
        else evolucion = Math.abs(dif) > Math.abs(anterior) ? 'SUBIÓ' : 'BAJÓ';
      }
      if (cad.length > 1) kpi.cadenas++;
      if (evolucion === 'SUBIÓ' || evolucion === 'APARECIÓ') kpi.subio++;
      if (evolucion === 'BAJÓ') kpi.bajo++;
      if (evolucion === 'CUADRÓ') kpi.cuadro_cadena++;

      // Los pasos anteriores que el ERP ya había ajustado: sin esto, «nadie lo
      // ajustó» sería falso para el −10 del padre cuando lo abierto es el −5 del hijo.
      var previos = [];
      for (var i = 0; i < iUlt; i++) {
        var p = cad[i], dp = difDe(p);
        if (Math.abs(dp) <= CCIERRE_TOL) continue;
        var ap = buscarAjuste(p, dp, fechaDe(p), fechaDe(cad[i + 1]));
        if (ap) previos.push(fmtDif(dp) + ' de ' + p.conteo + ' con ' + ap.doc + ' el ' + _ccDdMm_(ap.fecha));
      }

      // ── Como siempre: un ajuste que cuadra con ESTA fila, o un recuento ──
      // Lo que así sale cerrado se queda como estaba. Hay casos en que el asunto
      // diría otra cosa —un recuento tecleado 186 donde iba 1.86, y el ajuste de
      // +1.86 que cerró la diferencia real— y ahí la fila tiene razón.
      var estado, cerro_con = '', cerro_fecha = '', dias = '', lectura = '', queda = 0;
      var propio = buscarAjuste(l, dif, cierre, null);
      var otro = enCadena || (porCodigo[l.codigo + '|' + c.alm] || []).filter(function (x) {
        return x.cab.raiz !== c.raiz && x.cab.momento > c.momento;
      })[0] || null;
      var otroCuadro = !!(otro && !conDif(otro));
      // Una cadena anterior a la última medición: otro conteo lo volvió a medir.
      var medido = esDef ? '' : 'El conteo ' + def.conteo + ' del ' + _ccDdMm_(fechaDe(def)) + ' lo volvió a medir (' + fmtDif(difDef) + ')';
      if (propio) {
        dias = _ccHabiles_(cierre, propio.fecha); cerro_con = 'ajuste ' + propio.doc; cerro_fecha = propio.fecha;
        if (dias <= CCIERRE_DIAS_HABILES) {
          estado = 'AJUSTADO'; kpi.ajustado++;
          lectura = 'El ERP lo ajustó con el ' + propio.doc + ' el ' + _ccDdMm_(propio.fecha) + '.';
        } else {
          estado = 'AJUSTADO TARDE'; kpi.tarde++;
          lectura = 'El ajuste ' + propio.doc + ' cuadra, pero entró ' + dias + ' días hábiles después del cierre.';
        }
      } else if (otroCuadro) {
        estado = 'RECONTADO Y CUADRÓ'; cerro_con = otro.conteo; cerro_fecha = fechaDe(otro);
        dias = _ccHabiles_(cierre, cerro_fecha || cierre);
        lectura = (enCadena ? 'El recuento ' : 'El conteo ') + otro.conteo + ' del ' + _ccDdMm_(cerro_fecha) +
                  ' volvió a contarlo y cuadró: la diferencia no era de mercancía.';
        kpi.recontado++;
      // ── Lo que antes quedaba abierto: lo decide el producto ──
      } else if (desenlace === 'ajuste') {
        dias = _ccHabiles_(cierre, completo.fecha);
        cerro_con = 'ajuste ' + nombrarDocs(completo); cerro_fecha = completo.fecha;
        if (dias <= CCIERRE_DIAS_HABILES) {
          estado = 'AJUSTADO'; kpi.ajustado++;
          lectura = esDef ? 'El ERP lo ajustó ' + conQue(completo) + ' el ' + _ccDdMm_(completo.fecha) + '.'
                          : medido + ' y el ERP lo ajustó ' + conQue(completo) + ' el ' + _ccDdMm_(completo.fecha) + '.';
        } else {
          estado = 'AJUSTADO TARDE'; kpi.tarde++;
          lectura = esDef ? 'El ajuste ' + nombrarDocs(completo) + ' cuadra, pero entró ' + dias + ' días hábiles después del cierre.'
                          : medido + ' y el ERP lo ajustó ' + conQue(completo) + ' el ' + _ccDdMm_(completo.fecha) + ', ' + dias +
                            ' días hábiles después de este conteo.';
        }
      } else if (desenlace === 'cuadro') {
        estado = 'RECONTADO Y CUADRÓ'; cerro_con = cerrador.conteo; cerro_fecha = fechaDe(cerrador);
        dias = _ccHabiles_(cierre, cerro_fecha || cierre);
        lectura = (cerrador.cab.raiz === c.raiz ? 'El recuento ' : 'El conteo ') + cerrador.conteo + ' del ' + _ccDdMm_(cerro_fecha) +
                  ' volvió a contarlo y cuadró: la diferencia no era de mercancía.';
        kpi.recontado++;
      } else if (desenlace === 'parcial') {
        estado = 'AJUSTADO EN PARTE'; cerro_con = 'ajuste ' + nombrarDocs(parcial); cerro_fecha = parcial.fecha;
        dias = _ccHabiles_(cierre, parcial.fecha); queda = parcial.resto;
        lectura = (esDef ? '' : medido + '. ') + 'El ERP ajustó ' + fmtDif(parcial.suma) + ' de ' + fmtDif(difDef) + ' ' +
                  conQue(parcial) + ' el ' + _ccDdMm_(parcial.fecha) + ': quedan ' + fmtDif(parcial.resto) + ' sin ajustar.';
        kpi.parcial++;
      } else if (!esDef) {
        var sig = pasos[pasos.indexOf(l) + 1];
        estado = 'RECONTADO, SIGUE'; cerro_con = sig.conteo; cerro_fecha = fechaDe(sig); queda = dif;
        dias = _ccHabiles_(cierre, cerro_fecha || cierre);
        lectura = 'El conteo ' + sig.conteo + ' del ' + _ccDdMm_(cerro_fecha) + ' lo volvió a contar y salió ' +
                  _ccRed_(difDe(sig)) + ': la diferencia sigue ahí.';
        kpi.reincidente++;
      } else {
        estado = 'SIN CERRAR'; queda = dif;
        lectura = chico ? 'El ERP ajustó ' + fmtDif(chico.suma) + ' ' + conQue(chico) + ' el ' + _ccDdMm_(chico.fecha) +
                          ', pero este conteo dio ' + fmtDif(difDef) + ': el ajuste no lo cubre.'
                        : 'Nadie lo ajustó en el ERP ni lo volvió a contar.';
        kpi.sin_cerrar++;
      }
      var prefijo = '';
      if (cad.length > 1) {
        prefijo = 'Contado ' + cad.length + ' veces desde ' + cad[0].conteo + ': ' + trayectoria +
                  ' (' + evolucion.toLowerCase() + '). ';
      }
      if (previos.length) prefijo += 'Antes, el ERP había ajustado el ' + previos.join(' y el ') + '. ';

      var dudoso = _ccDudoso_(l.teorico, l.fisico);
      if (dudoso) { kpi.dudosos++; kpi.rd_dudoso += Math.abs(dif * l.costo); }
      var fila = {
        '01_CIERRE': cierre,
        '02_CONTEO': l.conteo,
        '03_ORIGEN': c.origen,
        '04_ESTADO_CONTEO': c.estado,
        '05_ALM': c.alm,
        '06_CODIGO': l.codigo,
        '07_PRODUCTO': l.producto,
        '08_UMB': l.umb,
        '09_TEORICO': l.teorico === null ? '' : _ccRed_(l.teorico),
        '10_FISICO': l.fisico === null ? '' : _ccRed_(l.fisico),
        '11_DIFERENCIA': _ccRed_(dif),
        '12_RD$': Math.round(dif * l.costo * 100) / 100,
        '13_CIERRE_DIF': estado,
        '14_CERRO_CON': cerro_con,
        '15_CERRO_FECHA': cerro_fecha,
        '16_DIAS': dias,
        '17_USUARIO': c.usuario,
        '18_LECTURA': prefijo + lectura + (dudoso ? ' Ojo: el fisico tecleado no es creible frente al teorico.' : ''),
        '19_ALERTA': dudoso ? 'FISICO DUDOSO' : '',
        '20_EVOLUCION': evolucion,
        '21_TRAYECTORIA': cad.length > 1 ? trayectoria : '',
        '22_VECES': cad.length,
        '23_CONTEO_RAIZ': cad[0].conteo !== l.conteo ? cad[0].conteo : '',
        '24_QUEDA': _ccRed_(queda),
        '25_VIGENTE': ''
      };
      fila._costo = l.costo; fila._dudoso = dudoso;
      filas.push(fila);
      data.push(fila);
    });

    // El dinero abierto del producto se cuenta UNA vez: en la fila más reciente
    // del asunto que cae en el rango, que es la medición vigente. Antes el +5 de
    // una recepción y el +6 de la siguiente sumaban once cajas.
    var abiertas = filas.filter(function (f) { return /SIN CERRAR|SIGUE|EN PARTE/.test(f['13_CIERRE_DIF']); });
    if ((desenlace === 'abierto' || desenlace === 'parcial') && abiertas.length) {
      var vig = abiertas.reduce(function (a, f) { return f['01_CIERRE'] >= a['01_CIERRE'] ? f : a; });
      vig['25_VIGENTE'] = 'SÍ';
      if (!vig._dudoso) kpi.rd_abierto += Math.abs(vig['24_QUEDA'] * vig._costo);
    }
    filas.forEach(function (f) { delete f._costo; delete f._dudoso; });
  });

  data.sort(function (a, b) { return a['01_CIERRE'] < b['01_CIERRE'] ? 1 : a['01_CIERRE'] > b['01_CIERRE'] ? -1 : 0; });

  // ── Por qué no hay filas, cuando no las hay ──
  // Un cero puede querer decir tres cosas y no son la misma: que ningún conteo
  // cerró en el rango, que cerraron y todos cuadraron, o que lo que se contó
  // sigue abierto. Sin decir cuál, un reporte vacío parece un reporte roto.
  var cerradosEnRango = 0, abiertosEnRango = 0, ultimoCierre = '', ultimoId = '';
  Object.keys(wms.cab).forEach(function (id) {
    var c = wms.cab[id];
    if (almacenes.length && almacenes.indexOf(c.alm) < 0) return;
    if (CCIERRE_CANCELADOS[c.estado]) return;
    if (CCIERRE_ABIERTOS[c.estado]) {
      if (c.creado && c.creado >= desde && c.creado <= hasta) abiertosEnRango++;
      return;
    }
    var f = c.cierre || c.creado;
    if (!f) return;
    if (f > ultimoCierre) { ultimoCierre = f; ultimoId = id; }
    if (f >= desde && f <= hasta) cerradosEnRango++;
  });
  var plural = function (n, uno, varios) { return n + ' ' + (n === 1 ? uno : varios); };
  if (abiertosEnRango) {
    avisos.push(plural(abiertosEnRango, 'conteo del rango sigue abierto', 'conteos del rango siguen abiertos') +
                ': un conteo sin cerrar todavía no tiene cifra final y no entra aquí.');
  }
  if (!data.length) {
    if (!cerradosEnRango) {
      avisos.push('Ningún conteo cerró entre el ' + _ccDdMm_(desde) + ' y el ' + _ccDdMm_(hasta) + '.' +
                  (ultimoCierre ? ' El último que cerró fue ' + ultimoId + ', el ' + _ccDdMm_(ultimoCierre) + '.' : ''));
    } else {
      avisos.push(cerradosEnRango === 1
        ? 'El único conteo que cerró en el rango no arrojó diferencia: cuadró.'
        : cerradosEnRango + ' conteos cerraron en el rango y ninguno arrojó diferencia.');
    }
  }

  return {
    kpis: {
      'Renglones con diferencia': kpi.total,
      'Ajustados a tiempo': kpi.ajustado,
      'Ajustados tarde': kpi.tarde,
      'Ajustados en parte': kpi.parcial,
      'Recontados y cuadraron': kpi.recontado,
      'Recontados y siguen': kpi.reincidente,
      'Sin cerrar': kpi.sin_cerrar,
      'RD$ sin cerrar': Math.round(kpi.rd_abierto * 100) / 100,
      'Renglones con fisico dudoso': kpi.dudosos,
      'RD$ de los dudosos': Math.round(kpi.rd_dudoso * 100) / 100,
      'Recontados en cadena': kpi.cadenas,
      'Subió en el recuento': kpi.subio,
      'Bajó en el recuento': kpi.bajo,
      'Cuadró en el recuento': kpi.cuadro_cadena
    },
    conteos: { cerrados_en_rango: cerradosEnRango, abiertos_en_rango: abiertosEnRango,
               ultimo_cierre: ultimoCierre, ultimo_conteo: ultimoId },
    avisos: avisos,
    data: data
  };
}

// ═══════════════════════════════════════════════════════════════════════════
// MANDAR A CONTAR LO QUE QUEDÓ ABIERTO (08/10/2026)
// Desde el reporte se marcan productos —todos los «sin cerrar» de un golpe, o
// uno a uno— y se crea un conteo cíclico con ellos. El conteo del WMS es por
// almacén, así que sale UNO por cada almacén que haya entre lo marcado. Un
// producto que ya está en un conteo abierto no se vuelve a asignar: contarlo
// dos veces a la vez no cierra nada, y se dice cuál conteo lo tiene.
// Escribe las mismas filas que crearTareaCiclico (Controller_Inventario), con
// un ID que lleva segundos y almacén para que dos conteos del mismo minuto no
// choquen.
// ═══════════════════════════════════════════════════════════════════════════

function crearCiclicoDesdeConteosCierre_(items, usuarioId, nombre) {
  try {
    if (!usuarioId) return { success: false, msg: 'Falta el usuario que crea el conteo.' };
    if (!items || !items.length) return { success: false, msg: 'No hay productos marcados.' };

    // 1. Un producto por almacén: el mismo producto puede venir en varias filas
    //    (una por cadena de conteos) y se cuenta una vez.
    var porAlm = {}, orden = [];
    items.forEach(function (i) {
      var codigo = cleanID_(i.codigo), alm = _ccTxt_(i.alm);
      if (!codigo || !alm) return;
      if (!porAlm[alm]) { porAlm[alm] = { lista: [], visto: {} }; orden.push(alm); }
      if (porAlm[alm].visto[codigo]) return;
      porAlm[alm].visto[codigo] = 1;
      porAlm[alm].lista.push({ codigo: codigo, producto: _ccTxt_(i.producto), umb: _ccTxt_(i.umb) || 'UNIDAD' });
    });
    if (!orden.length) return { success: false, msg: 'Ningún producto marcado trae código y almacén.' };

    // 2. Lo que ya está en un conteo abierto se deja fuera, con el nombre del conteo.
    var abierto = {};
    _ccLeerWMS_().lineas.forEach(function (l) {
      if (CCIERRE_ABIERTOS[l.cab.estado]) abierto[l.codigo + '|' + l.cab.alm] = l.conteo;
    });
    var omitidos = [];
    orden.forEach(function (alm) {
      porAlm[alm].lista = porAlm[alm].lista.filter(function (p) {
        var en = abierto[p.codigo + '|' + alm];
        if (en) omitidos.push({ codigo: p.codigo, producto: p.producto, alm: alm, conteo: en });
        return !en;
      });
    });

    // 3. Un conteo por almacén, en «Abierto», ciego (sin cantidad esperada).
    var ss = getWmsSheet_();
    var shH = ss.getSheetByName('WMS_Conteos_Header'), shD = ss.getSheetByName('WMS_Conteos_Detalle');
    var now = new Date();
    var sello = Utilities.formatDate(now, SCRIPT_TIMEZONE, 'yyyyMMdd-HHmmss');
    var base = _ccTxt_(nombre) || 'Seguimiento de conteo · sin cerrar · ' + Utilities.formatDate(now, SCRIPT_TIMEZONE, 'dd/MM/yyyy');
    var tareas = [];
    orden.forEach(function (alm) {
      var lista = porAlm[alm].lista;
      if (!lista.length) return;
      var id = 'CIC-' + sello + '-' + alm;
      var desc = orden.length > 1 ? base + ' · alm ' + alm : base;
      var maestro = getDatosArticulosBatch_(lista.map(function (p) { return p.codigo; }), alm) || {};
      shH.appendRow([id, formatDateISO_(now), 'Ciclico', desc, alm, 'Abierto', usuarioId, 'Media', '', '', '']);
      var filas = lista.map(function (p) {
        var info = maestro[p.codigo] || {};
        return [Utilities.getUuid(), id, "'" + p.codigo, p.producto, info.umb || p.umb, 0, '', '', '', '', 0, '', '', 1, 0, '[]'];
      });
      shD.getRange(shD.getLastRow() + 1, 1, filas.length, filas[0].length).setValues(filas);
      // El correo al almacén es cortesía: si falla, el conteo ya existe y se dice que existe.
      try { notificarCreacionTarea_('Conteo Cíclico', id, desc, alm, usuarioId); } catch (e) { /* sin correo */ }
      tareas.push({ id: id, alm: alm, productos: lista.length });
    });
    if (!tareas.length) {
      return { success: false, msg: 'Todos los productos marcados ya están en un conteo abierto.', omitidos: omitidos };
    }
    return { success: true, tareas: tareas, omitidos: omitidos };
  } catch (e) {
    return { success: false, msg: e.message };
  }
}

// ═══════════════════════════════════════════════════════════════════════════
// DIAGNÓSTICO — se corre desde el editor de Apps Script, sin tocar nada.
// Dice qué hoja está leyendo, cómo vienen las celdas (valor y tipo) y en qué
// filtro se queda cada renglón. Existe porque el reporte salió vacío en el WMS
// dando 2,382 renglones contra la instantánea: lo que se lee no siempre es lo
// que se grabó.
// ═══════════════════════════════════════════════════════════════════════════

function verificarConteosCierre() {
  var desde = '2026-09-01', hasta = '2026-09-30';
  var L = [];
  var di = function (t) { L.push(t); Logger.log(t); };

  var ss = getWmsSheet_();
  di('LIBRO: ' + ss.getName() + '  ' + ss.getId());
  di('URL:   ' + ss.getUrl());
  var nombres = ss.getSheets().map(function (h) { return h.getName(); });
  di('HOJAS: ' + nombres.length + ' → ' + nombres.join(', '));

  var shH = ss.getSheetByName('WMS_Conteos_Header');
  var shD = ss.getSheetByName('WMS_Conteos_Detalle');
  if (!shH || !shD) { di('FALTA una de las dos hojas de conteos.'); return L.join('\n'); }
  di('Cabeceras: ' + (shH.getLastRow() - 1) + ' filas, ' + shH.getLastColumn() + ' columnas');
  di('Detalle:   ' + (shD.getLastRow() - 1) + ' filas, ' + shD.getLastColumn() + ' columnas');

  var enc = shH.getRange(1, 1, 1, shH.getLastColumn()).getValues()[0];
  di('ENCABEZADO CABECERA: ' + enc.map(function (v, i) { return i + '=' + v; }).join(' | '));
  var encD = shD.getRange(1, 1, 1, shD.getLastColumn()).getValues()[0];
  di('ENCABEZADO DETALLE:  ' + encD.map(function (v, i) { return i + '=' + v; }).join(' | '));

  var tipo = function (v) { return v instanceof Date ? 'Date' : (v === '' ? 'vacío' : typeof v); };
  var filas = shH.getDataRange().getValues().slice(1);
  var ult = filas.slice(-3);
  ult.forEach(function (r, i) {
    di('CABECERA ' + (filas.length - 2 + i) + ': id=' + r[0] +
       ' | creado=' + tipo(r[1]) + ' «' + r[1] + '» → «' + _ccMomento_(r[1]) + '»' +
       ' | cierre=' + tipo(r[8]) + ' «' + r[8] + '» → «' + _ccMomento_(r[8]) + '»' +
       ' | alm=' + tipo(r[4]) + ' «' + r[4] + '»' +
       ' | estado=«' + r[5] + '»');
  });

  // Los filtros de la cabecera, uno por uno.
  var wms = _ccLeerWMS_();
  var ids = Object.keys(wms.cab);
  var vivos = 0, enRango = 0, estados = {};
  ids.forEach(function (id) {
    var c = wms.cab[id];
    estados[c.estado] = (estados[c.estado] || 0) + 1;
    if (CCIERRE_ABIERTOS[c.estado] || CCIERRE_CANCELADOS[c.estado]) return;
    vivos++;
    var cierre = c.cierre || c.creado;
    if (cierre && cierre >= desde && cierre <= hasta) enRango++;
  });
  di('CABECERAS leídas: ' + ids.length + ' | ni abiertas ni canceladas: ' + vivos +
     ' | con cierre entre ' + desde + ' y ' + hasta + ': ' + enRango);
  di('ESTADOS: ' + JSON.stringify(estados));

  // Los filtros del detalle.
  var leidas = wms.lineas.length, deEsasEnRango = 0, contadas = 0, conDif = 0;
  wms.lineas.forEach(function (l) {
    var c = l.cab;
    if (CCIERRE_ABIERTOS[c.estado] || CCIERRE_CANCELADOS[c.estado]) return;
    var cierre = c.cierre || c.creado;
    if (!cierre || cierre < desde || cierre > hasta) return;
    deEsasEnRango++;
    if (!l.contado) return;
    contadas++;
    var dif = l.diferencia === null ? null : _ccRed_(l.diferencia);
    if (dif !== null && Math.abs(dif) > CCIERRE_TOL) conDif++;
  });
  di('RENGLONES leídos: ' + leidas + ' | de conteos del rango: ' + deEsasEnRango +
     ' | contados: ' + contadas + ' | con diferencia: ' + conDif);

  var res = getReporteConteosCierre_({ fechaInicio: desde, fechaFin: hasta });
  di('EL REPORTE DEVUELVE: ' + res.data.length + ' filas | ' + JSON.stringify(res.kpis));
  if ((res.avisos || []).length) di('AVISOS: ' + res.avisos.join(' '));
  return L.join('\n');
}

// ── La puerta de «mandar a contar» (Fase 0, tanda 2, C7; 30/11/2026) ─────────────────────────────────────────────────
// Pide la sesión. El conteo queda a nombre de quien tiene la sesión: lo que mande la página en ese puesto se ignora.
// Como al crear un cíclico, cada almacén de lo marcado tiene que ser de la persona (el rol ADMIN los tiene todos). En la
// copia del WMS del 30/11/2026, de 1,262 conteos ninguno lo creó alguien que no tuviera ese almacén.
function crearCiclicoDesdeConteosCierre(token, items, usuarioIgnorado, nombre) {
  var s = _sesion_(token);
  if (s.rol !== 'ADMIN') {
    var ajenos = {};
    (Array.isArray(items) ? items : []).forEach(function (i) {
      var a = _ccTxt_(i && i.alm);
      if (a && s.almacenes.indexOf(a) < 0) ajenos[a] = 1;
    });
    var lista = Object.keys(ajenos).sort();
    if (lista.length) {
      return { success: false, msg: 'No tienes ' + (lista.length === 1 ? 'el almacén ' : 'los almacenes ') + lista.join(', ') +
               ' entre los tuyos: ese conteo lo crea quien lo tenga.' };
    }
  }
  return crearCiclicoDesdeConteosCierre_(items, s.id, nombre);
}
