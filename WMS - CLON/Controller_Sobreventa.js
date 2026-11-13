/**
 * ============================================================================
 * CONTROLLER_SOBREVENTA.JS — Capa de sobreventa para la Auditoría de Packing
 * ============================================================================
 * Un packing dice qué se pidió, qué se montó y qué se facturó. No dice si el
 * almacén TENÍA eso cuando se generó. Esta capa reconstruye la existencia que
 * el SIC mostraba al momento de generar cada packing y marca SOBREVENTA cuando
 * lo despachado (montado o facturado, lo mayor) superó lo disponible.
 *
 *   Existía    = existencia al inicio del día del packing, en el edificio
 *   Disponible = existía + entradas de ese día
 *   Quedó      = disponible − despachado en esta línea
 *   Sobreventa = quedó < 0
 *
 * Viene del módulo de auditoría de Victor (Existencias.js): misma definición,
 * misma normalización a artículo master vía TinvArticulosDependientes.Factor,
 * mismos documentos anulados excluidos por su estado. Con UNA diferencia, que
 * es la que importa:
 *
 * EL 101 Y EL 102 SON UN SOLO ALMACÉN
 *
 *   Mismo edificio, dos libros: DPE (101) y Optimar (102). La mercancía se
 *   compra a veces por Optimar y se traslada al 101 cuando hace falta
 *   facturar por DPE — y ese traslado se registra el día de la factura, no el
 *   día del packing. Mirar solo el 101 marca sobreventa a mercancía que
 *   estaba en el edificio desde antes: el 03/09/2026 el 101 tenía 0.4 fardos
 *   de pañal PULL XL, el 102 tenía 44 desde el día anterior, y el packing
 *   despachó 8. Eso no es sobreventa. Aquí lo que HABÍA se suma sobre los dos
 *   libros; se muestra el desglose para que se vea de dónde salió.
 *
 *   Los traslados internos entre 101 y 102 (clases 27/28/29/30) no cuentan
 *   como «entradas del día» cuando se miran juntos: es la misma mercancía
 *   cambiando de libro. Para el 202 y el 203, que van solos, un traslado que
 *   llega sí es una entrada.
 *
 * CÓMO SE CALCULA — Y POR QUÉ ASÍ
 *
 *   La consulta original reconstruía desde cero sumando todo el kardex del
 *   artículo desde 2020: 6-7 segundos POR packing. Un rango de 30 días son
 *   cien packings, diez minutos, y UrlFetch corta al minuto. Meter todos los
 *   packings en una sola consulta tampoco alcanzó: la unión "movimientos ×
 *   packings" tardaba 41 s para una semana.
 *
 *   Aquí van TRES consultas ligeras y la resta se hace en este archivo:
 *     1. Artículos de cada packing, con su master, su factor y su fecha.
 *     2. Existencia ACTUAL de esos masters en esos almacenes (ambas bases).
 *     3. Movimientos desde el inicio del rango, ya sin anulados, agregados
 *        por (master, almacén, día, entrada/salida, interno o no).
 *   Existencia al generar = actual − lo movido desde el día del packing.
 *   Toca días de movimientos, no años. 30 días, todas las sucursales: unos
 *   4 segundos en total contra 187 de la versión directa.
 *
 *   Tres detalles de rendimiento que no son cosméticos:
 *     - El filtro de artículos va sobre d.ArticuloID crudo (indexable) vía la
 *       CTE Familia (master + sus dependientes). Filtrar sobre
 *       COALESCE(dep.MasterID, d.ArticuloID) tardaba 32 s donde esto tarda 1.
 *     - Los joins de estado comparan TRY_CAST(DocumentoID AS bigint) contra la
 *       clave numérica del documento. Al revés —CAST(clave AS varchar)— el
 *       índice de la clave no se usa: 8 s contra 3 s.
 *     - La existencia actual se busca por lista IN de masters, no por CTE:
 *       con la CTE el optimizador tardaba entre 4 y 30 s según el plan.
 *     - Los pares (almacén del packing → almacenes de su grupo) entran a la
 *       CTE Claves como tabla VALUES. Con un CROSS APPLY el optimizador perdió
 *       la estimación y la consulta de movimientos tardó 303 s; así, 2 s.
 *
 * QUÉ RECONSTRUYE
 *
 *   La existencia que el ERP MOSTRABA ese día: su saldo corriente menos lo
 *   movido después. Cuando el saldo corriente del ERP no cuadra con la suma de
 *   su kardex (pasa, por décimas, y es justo lo que mide la Cartera
 *   Reincidente), esta cifra sigue al ERP, no al kardex. Es la correcta para
 *   esta pregunta: la sobreventa se decide con lo que el sistema decía tener.
 *
 *   La fecha del packing (FechaEnvio) no trae hora —0 de 402 en 90 días—, así
 *   que "desde el día del packing" es exacto al día. «Existía» coincide con el
 *   «balance inicial» del reporte de movimientos del SIC para ese día, y
 *   «Quedó» con su «balance final» cuando ese despacho fue lo único del día.
 *
 * INSTALACIÓN: este archivo y cinco líneas en getReportePackingList. Si el
 * archivo no está, el reporte de packing funciona igual, sin la capa.
 * ============================================================================
 */

var SOBREVENTA_TOL = 0.0005;        // tolerancia para no marcar decimales flotantes
var SOBREVENTA_MAX_DIAS = 120;      // más allá de esto el rango es demasiado grande para una consulta
var SOBREVENTA_SI = 'SÍ';
var SOBREVENTA_SIN_DATO = 'sin dato';

// El 101 y el 102 son el mismo almacén con dos libros. Los demás van solos.
var SOBREVENTA_LIGADOS = { 101: [101, 102], 102: [101, 102] };
// Traslados DPE↔OPT: la misma mercancía cambiando de libro dentro del edificio.
var SOBREVENTA_CLASES_INTERNAS = '27,28,29,30';

function _sobreventaGrupo(alm) { return SOBREVENTA_LIGADOS[alm] || [alm]; }


/**
 * Enriquece las filas del reporte de packing con la existencia al generar y la
 * marca de sobreventa. Devuelve {packings, lineas, avisos}; si la capa no se
 * puede calcular, deja las filas marcadas «sin dato» y lo dice en avisos.
 */
function _sobreventaEnriquecer(data, fIni, fFin, suc, config) {
  var avisos = [];
  var res = { packings: 0, lineas: 0, avisos: avisos };
  if (!data || !data.length) return res;

  var dias = Math.round((_sobreventaFecha(fFin) - _sobreventaFecha(fIni)) / 86400000);
  if (dias > SOBREVENTA_MAX_DIAS) {
    avisos.push('La capa de sobreventa no se calculó: el rango tiene ' + dias + ' días y el máximo es ' +
                SOBREVENTA_MAX_DIAS + '. Acorte el rango para verla.');
    data.forEach(_sobreventaSinDato);
    return res;
  }

  var recon;
  try {
    recon = _sobreventaReconstruir(fIni, fFin, _sobreventaAlmacenes(suc), config);
  } catch (e) {
    avisos.push('La capa de sobreventa no se pudo calcular (' + e.message + '). El resto del reporte es válido.');
    data.forEach(_sobreventaSinDato);
    return res;
  }

  var packingsCon = {};
  data.forEach(function (row) {
    var x = recon[String(row['PACKING']).trim() + '|' + cleanID(row['CODIGO'])];
    if (!x) { _sobreventaSinDato(row); return; }
    var desp = Math.max(parseFloat(row['CNF']) || 0, parseFloat(row['FAC']) || 0);
    var existia = _sobreventaRed(x.propio + x.par);
    var disp = _sobreventaRed(existia + x.entr);
    var quedo = _sobreventaRed(disp - desp);
    // Una línea que no despachó nada (packing descartado) no sobrevende, aunque el
    // sistema ya estuviera en negativo ese día.
    var sobre = desp > SOBREVENTA_TOL && quedo < -SOBREVENTA_TOL;
    row['EXIST_GEN'] = existia;                 // lo que había en el edificio
    row['EXIST_PROPIO'] = _sobreventaRed(x.propio);
    row['EXIST_PAR'] = x.alm_par ? _sobreventaRed(x.par) : '';
    row['ALM_PAR'] = x.alm_par || '';
    row['ENTR_DIA'] = _sobreventaRed(x.entr);
    row['DISP'] = disp;
    row['DIF'] = quedo;
    row['SOBREVENTA'] = sobre ? SOBREVENTA_SI : '';
    if (sobre) { res.lineas++; packingsCon[String(row['PACKING'])] = 1; }
  });
  res.packings = Object.keys(packingsCon).length;
  return res;
}


/**
 * Las tres consultas y la resta. Devuelve, por 'EnvioID|ARTICULO' y en
 * unidades del artículo del pedido:
 *   propio  existencia al generar en el almacén del packing
 *   par     existencia al generar en el almacén ligado (102 para el 101), o 0
 *   alm_par el almacén ligado, o ''
 *   entr    entradas del día del packing en el grupo, sin traslados internos
 */
function _sobreventaReconstruir(fIni, fFin, almacenes, config) {
  var desde = String(fIni).substring(0, 10), hasta = String(fFin).substring(0, 10);
  var cab = _sobreventaCabecera(desde, hasta, almacenes, config);

  var art = ejecutarConsultaSQL(_sobreventaSQLArticulos(cab)) || [];
  if (!art.length) return {};
  // Los masters y almacenes que hacen falta salen de la primera consulta,
  // con el almacén ligado incluido; la existencia se busca por lista IN.
  var masters = {}, alms = {}, presentes = {};
  art.forEach(function (r) {
    masters[cleanID(r['MasterID'])] = 1;
    presentes[parseInt(r['Alm'], 10)] = 1;
    _sobreventaGrupo(parseInt(r['Alm'], 10)).forEach(function (a) { alms[a] = 1; });
  });
  var exi = ejecutarConsultaSQL(_sobreventaSQLExistencia(Object.keys(masters), Object.keys(alms), config)) || [];
  var mov = ejecutarConsultaSQL(_sobreventaSQLMovimientos(cab, desde, config, Object.keys(presentes))) || [];

  var exist = {};
  exi.forEach(function (r) { exist[cleanID(r['MasterID']) + '|' + parseInt(r['Alm'], 10)] = parseFloat(r['Exist']) || 0; });

  var movs = {};
  mov.forEach(function (r) {
    var k = cleanID(r['MasterID']) + '|' + parseInt(r['Alm'], 10);
    (movs[k] = movs[k] || []).push({ dia: String(r['Dia']).substring(0, 10), entrada: String(r['Accion']) === 'Entrada',
                                     interno: String(r['Interno']) === '1', firmada: parseFloat(r['Firmada']) || 0 });
  });

  // Existencia de un (master, almacén) al inicio del día `fe`.
  var alDia = function (master, alm, fe) {
    var k = master + '|' + alm, desdeFE = 0;
    (movs[k] || []).forEach(function (m) { if (m.dia >= fe) desdeFE += m.firmada; });
    return (exist[k] || 0) - desdeFE;
  };

  var out = {};
  art.forEach(function (r) {
    var master = cleanID(r['MasterID']), alm = parseInt(r['Alm'], 10);
    var fe = String(r['FE']).substring(0, 10), factor = parseFloat(r['Factor']) || 1;
    var grupo = _sobreventaGrupo(alm), ligado = grupo.length > 1;
    var propio = alDia(master, alm, fe), par = 0, almPar = '';
    grupo.forEach(function (a) { if (a !== alm) { par += alDia(master, a, fe); almPar = String(a); } });
    // Entradas del día en todo el grupo; si el grupo son dos libros, un
    // traslado entre ellos no es una entrada al edificio.
    var entr = 0;
    grupo.forEach(function (a) {
      (movs[master + '|' + a] || []).forEach(function (m) {
        if (m.dia === fe && m.entrada && !(ligado && m.interno)) entr += m.firmada;
      });
    });
    out[String(r['EnvioID']).trim() + '|' + cleanID(r['Articulo'])] = {
      propio: propio / factor, par: par / factor, alm_par: almPar, entr: entr / factor
    };
  });
  return out;
}


function _sobreventaRed(v) { return Math.round(v * 1000) / 1000; }

function _sobreventaSinDato(row) {
  row['EXIST_GEN'] = ''; row['EXIST_PROPIO'] = ''; row['EXIST_PAR'] = ''; row['ALM_PAR'] = '';
  row['ENTR_DIA'] = ''; row['DISP'] = ''; row['DIF'] = '';
  row['SOBREVENTA'] = SOBREVENTA_SIN_DATO;
}

/** Mismo criterio que el reporte de packing: 101 y 102 son el mismo almacén. */
function _sobreventaAlmacenes(suc) {
  suc = String(suc || '').trim();
  if (suc === '101' || suc === '102') return [101, 102];
  if (suc) return [parseInt(suc, 10)];
  return [];
}

function _sobreventaFecha(iso) {
  var d = new Date(String(iso).substring(0, 10) + 'T00:00:00');
  return isNaN(d.getTime()) ? new Date() : d;
}


// ───────────────────────────── las consultas ───────────────────────────────

/**
 * CTEs comunes: los packings del rango y sus artículos normalizados a master.
 * Los packings viven en las dos bases —los de Optimar (102xxxxx, desde agosto
 * de 2026) en dbSICOptimar— y el reporte de packing los muestra todos, así
 * que aquí también se leen las dos. Los IDs no chocan (101xxxxx / 102xxxxx).
 */
function _sobreventaCabecera(desde, hasta, almacenes, config) {
  var D = config.dbDpe;
  var almF = almacenes.length ? ' AND e.SucursalID IN (' + almacenes.join(',') + ')' : '';
  var rango = "WHERE e.Fecha >= '" + desde + "' AND e.Fecha < DATEADD(day,1,'" + hasta + "')" + almF;
  var env = function (db) {
    return "SELECT e.EnvioID, e.FechaEnvio AS FE, e.SucursalID AS Alm " +
           "FROM " + db + ".dbo.TvenFacturasEnvios e WITH (NOLOCK) " + rango;
  };
  var art = function (db) {
    return "SELECT ed.EnvioID, pd.ArticuloID, COALESCE(dep.MasterID,pd.ArticuloID) AS MasterID, COALESCE(dep.Factor,1) AS Factor " +
           "FROM " + db + ".dbo.TvenFacturasEnviosDetalle ed WITH (NOLOCK) " +
           "JOIN " + db + ".dbo.TvenFacturasEnvios e WITH (NOLOCK) ON e.EnvioID=ed.EnvioID " +
           "JOIN " + db + ".dbo.TvenPedidosDetalle pd WITH (NOLOCK) ON pd.DocumentoID=ed.DocumentoID " +
           "LEFT JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID=pd.ArticuloID " +
           rango + " GROUP BY ed.EnvioID, pd.ArticuloID, COALESCE(dep.MasterID,pd.ArticuloID), COALESCE(dep.Factor,1)";
  };
  return ";WITH Env AS (" + env(D) + " UNION ALL " + env(config.dbSic) + "), " +
         "ArtPed AS (" + art(D) + " UNION ALL " + art(config.dbSic) + ")";
}

/** 1. Una fila por (packing, artículo): master, factor, fecha del packing, almacén. */
function _sobreventaSQLArticulos(cab) {
  return cab + " SELECT ap.EnvioID, ap.ArticuloID AS Articulo, ap.MasterID, ap.Factor, " +
         "CONVERT(varchar(10), Env.FE, 120) AS FE, Env.Alm FROM ArtPed ap JOIN Env ON Env.EnvioID=ap.EnvioID";
}

/**
 * 2. Existencia actual de cada (master, almacén), sumando las dos bases.
 * Por lista IN y no por la CTE: con la CTE el optimizador recomputaba los
 * packings del rango para buscar la existencia y tardaba entre 4 y 30 s según
 * el humor del plan; la lista IN es una lectura indexada de un segundo.
 */
function _sobreventaSQLExistencia(masters, almacenes, config) {
  var lm = masters.map(function (m) { return "'" + String(m).replace(/'/g, "''") + "'"; }).join(',');
  var la = almacenes.map(function (a) { return parseInt(a, 10); }).filter(function (a) { return !isNaN(a); }).join(',');
  var ex = function (db) {
    return "SELECT aa.ArticuloID AS MasterID, aa.AlmacenID AS Alm, aa.Exist FROM " + db +
           ".dbo.TinvArticulosAlmacenes aa WITH (NOLOCK) WHERE aa.ArticuloID IN (" + lm + ") AND aa.AlmacenID IN (" + la + ")";
  };
  return "SELECT MasterID, Alm, SUM(Exist) AS Exist FROM (" + ex(config.dbDpe) + " UNION ALL " + ex(config.dbSic) +
         ") x GROUP BY MasterID, Alm";
}

/**
 * 3. Movimientos desde el inicio del rango, sin anulados, agregados por
 * (master, almacén, día, entrada/salida, interno). `Interno` marca los
 * traslados DPE↔OPT, que no son entradas al edificio cuando 101 y 102 se
 * miran juntos.
 *
 * `presentes` son los almacenes que aparecen en los packings del rango. Las
 * claves (master, almacén) se expanden al grupo de cada uno —101 trae 102 y
 * viceversa— con una tabla VALUES de pares (origen, almacén). Tiene que ser
 * VALUES: con un CROSS APPLY el optimizador perdió la estimación y la
 * consulta tardó 303 s donde esto tarda 2.
 */
function _sobreventaSQLMovimientos(cab, desde, config, presentes) {
  var D = config.dbDpe;
  var pares = {};
  (presentes || []).forEach(function (a) {
    a = parseInt(a, 10); if (isNaN(a)) return;
    _sobreventaGrupo(a).forEach(function (b) { pares[a + ',' + b] = 1; });
  });
  var valores = Object.keys(pares).map(function (p) { return '(' + p + ')'; }).join(',') || '(0,0)';
  var movs = function (db) {
    return "SELECT fa.MasterID, d.AlmacenID AS Alm, d.Cantidad*COALESCE(dep.Factor,1) AS Cant, " +
             "d.ClaseMovimientoID, m.DocumentoID, d.MODIFICADO AS FMov " +
           "FROM " + db + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
           "JOIN Familia fa ON fa.ArticuloID=d.ArticuloID AND fa.Alm=d.AlmacenID " +
           "JOIN " + db + ".dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID=d.MovimientoID " +
           "LEFT JOIN " + db + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID=d.ArticuloID " +
           "WHERE d.MODIFICADO >= '" + desde + "' AND m.DocumentoID IS NOT NULL";
  };
  return cab + ", Claves AS ( " +
      "SELECT DISTINCT ap.MasterID, g.Alm FROM ArtPed ap JOIN Env ON Env.EnvioID=ap.EnvioID " +
      "JOIN (VALUES " + valores + ") g(Origen,Alm) ON g.Origen=Env.Alm " +
    "), Familia AS ( " +
      "SELECT c.MasterID, c.MasterID AS ArticuloID, c.Alm FROM Claves c " +
      "UNION SELECT c.MasterID, dep.ArticuloID, c.Alm FROM Claves c " +
      "JOIN " + D + ".dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.MasterID=c.MasterID " +
    "), Base AS (" + movs(config.dbDpe) + " UNION ALL " + movs(config.dbSic) + "), " +
    "ConEstado AS ( " +
      "SELECT b.MasterID, b.Alm, b.Cant, b.ClaseMovimientoID, b.FMov, COALESCE( " +
        "CASE WHEN b.ClaseMovimientoID=6 THEN f.Estado END, CASE WHEN b.ClaseMovimientoID=2 THEN r.Estado END, " +
        "CASE WHEN b.ClaseMovimientoID=3 THEN dev.Estado END, CASE WHEN b.ClaseMovimientoID IN (5,10,13,27,28,29,30) THEN dsp.Estado END, " +
        "CASE WHEN b.ClaseMovimientoID=1 THEN trx.Estado END, 'V') AS EstadoDoc " +
      "FROM Base b " +
      "LEFT JOIN " + D + ".dbo.TvenFacturas f WITH (NOLOCK) ON TRY_CAST(b.DocumentoID AS bigint)=f.FacturaID AND b.ClaseMovimientoID=6 " +
      "LEFT JOIN " + D + ".dbo.TsupRecepcionMercancias r WITH (NOLOCK) ON TRY_CAST(b.DocumentoID AS bigint)=r.RecepcionID AND b.ClaseMovimientoID=2 " +
      "LEFT JOIN " + D + ".dbo.TvenDevoluciones dev WITH (NOLOCK) ON TRY_CAST(b.DocumentoID AS bigint)=dev.DevolucionID AND b.ClaseMovimientoID=3 " +
      "LEFT JOIN " + D + ".dbo.TinvDespachoMercancias dsp WITH (NOLOCK) ON TRY_CAST(b.DocumentoID AS bigint)=dsp.DespachoID AND b.ClaseMovimientoID IN (5,10,13,27,28,29,30) " +
      "LEFT JOIN " + D + ".dbo.TinvTransacciones trx WITH (NOLOCK) ON TRY_CAST(b.DocumentoID AS bigint)=trx.TransaccionID AND b.ClaseMovimientoID=1 " +
    ") " +
    "SELECT u.MasterID, u.Alm, CONVERT(varchar(10), u.FMov, 120) AS Dia, cm.Accion, " +
      "CASE WHEN u.ClaseMovimientoID IN (" + SOBREVENTA_CLASES_INTERNAS + ") THEN 1 ELSE 0 END AS Interno, " +
      "SUM(CASE WHEN cm.Accion='Entrada' THEN u.Cant ELSE -u.Cant END) AS Firmada " +
    "FROM ConEstado u JOIN " + D + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID=u.ClaseMovimientoID " +
    "WHERE u.EstadoDoc NOT IN ('C','N','Anulado','Cancelado') " +
    "GROUP BY u.MasterID, u.Alm, CONVERT(varchar(10), u.FMov, 120), cm.Accion, " +
      "CASE WHEN u.ClaseMovimientoID IN (" + SOBREVENTA_CLASES_INTERNAS + ") THEN 1 ELSE 0 END";
}
