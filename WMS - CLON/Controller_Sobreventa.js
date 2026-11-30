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
 * INSTALACIÓN: este archivo y cinco líneas en getReportePackingList_. Si el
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

function _sobreventaGrupo_(alm) { return SOBREVENTA_LIGADOS[alm] || [alm]; }


/**
 * Enriquece las filas del reporte de packing con la existencia al generar y la
 * marca de sobreventa. Devuelve {packings, lineas, avisos}; si la capa no se
 * puede calcular, deja las filas marcadas «sin dato» y lo dice en avisos.
 */
function _sobreventaEnriquecer_(data, fIni, fFin, suc, config) {
  var avisos = [];
  var res = { packings: 0, lineas: 0, avisos: avisos };
  if (!data || !data.length) return res;

  var dias = Math.round((_sobreventaFecha_(fFin) - _sobreventaFecha_(fIni)) / 86400000);
  if (dias > SOBREVENTA_MAX_DIAS) {
    avisos.push('La capa de sobreventa no se calculó: el rango tiene ' + dias + ' días y el máximo es ' +
                SOBREVENTA_MAX_DIAS + '. Acorte el rango para verla.');
    data.forEach(_sobreventaSinDato_);
    return res;
  }

  var recon;
  try {
    recon = _sobreventaReconstruir_(fIni, fFin, _sobreventaAlmacenes_(suc), config);
  } catch (e) {
    avisos.push('La capa de sobreventa no se pudo calcular (' + e.message + '). El resto del reporte es válido.');
    data.forEach(_sobreventaSinDato_);
    return res;
  }

  var packingsCon = {};
  data.forEach(function (row) {
    var x = recon[String(row['PACKING']).trim() + '|' + cleanID_(row['CODIGO'])];
    if (!x) { _sobreventaSinDato_(row); return; }
    var desp = Math.max(parseFloat(row['CNF']) || 0, parseFloat(row['FAC']) || 0);
    var existia = _sobreventaRed_(x.propio + x.par);
    var disp = _sobreventaRed_(existia + x.entr);
    var quedo = _sobreventaRed_(disp - desp);
    // Una línea que no despachó nada (packing descartado) no sobrevende, aunque el
    // sistema ya estuviera en negativo ese día.
    var sobre = desp > SOBREVENTA_TOL && quedo < -SOBREVENTA_TOL;
    row['EXIST_GEN'] = existia;                 // lo que había en el edificio
    row['EXIST_PROPIO'] = _sobreventaRed_(x.propio);
    row['EXIST_PAR'] = x.alm_par ? _sobreventaRed_(x.par) : '';
    row['ALM_PAR'] = x.alm_par || '';
    row['ENTR_DIA'] = _sobreventaRed_(x.entr);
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
function _sobreventaReconstruir_(fIni, fFin, almacenes, config) {
  var desde = String(fIni).substring(0, 10), hasta = String(fFin).substring(0, 10);
  var cab = _sobreventaCabecera_(desde, hasta, almacenes, config);

  var art = ejecutarConsultaSQL_(_sobreventaSQLArticulos_(cab)) || [];
  if (!art.length) return {};
  // Los masters y almacenes que hacen falta salen de la primera consulta,
  // con el almacén ligado incluido; la existencia se busca por lista IN.
  var masters = {}, alms = {}, presentes = {};
  art.forEach(function (r) {
    masters[cleanID_(r['MasterID'])] = 1;
    presentes[parseInt(r['Alm'], 10)] = 1;
    _sobreventaGrupo_(parseInt(r['Alm'], 10)).forEach(function (a) { alms[a] = 1; });
  });
  var exi = ejecutarConsultaSQL_(_sobreventaSQLExistencia_(Object.keys(masters), Object.keys(alms), config)) || [];
  var mov = ejecutarConsultaSQL_(_sobreventaSQLMovimientos_(cab, desde, config, Object.keys(presentes))) || [];

  var exist = {};
  exi.forEach(function (r) { exist[cleanID_(r['MasterID']) + '|' + parseInt(r['Alm'], 10)] = parseFloat(r['Exist']) || 0; });

  var movs = {};
  mov.forEach(function (r) {
    var k = cleanID_(r['MasterID']) + '|' + parseInt(r['Alm'], 10);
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
    var master = cleanID_(r['MasterID']), alm = parseInt(r['Alm'], 10);
    var fe = String(r['FE']).substring(0, 10), factor = parseFloat(r['Factor']) || 1;
    var grupo = _sobreventaGrupo_(alm), ligado = grupo.length > 1;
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
    out[String(r['EnvioID']).trim() + '|' + cleanID_(r['Articulo'])] = {
      propio: propio / factor, par: par / factor, alm_par: almPar, entr: entr / factor
    };
  });
  return out;
}


function _sobreventaRed_(v) { return Math.round(v * 1000) / 1000; }

function _sobreventaSinDato_(row) {
  row['EXIST_GEN'] = ''; row['EXIST_PROPIO'] = ''; row['EXIST_PAR'] = ''; row['ALM_PAR'] = '';
  row['ENTR_DIA'] = ''; row['DISP'] = ''; row['DIF'] = '';
  row['SOBREVENTA'] = SOBREVENTA_SIN_DATO;
}

/** Mismo criterio que el reporte de packing: 101 y 102 son el mismo almacén. */
function _sobreventaAlmacenes_(suc) {
  suc = String(suc || '').trim();
  if (suc === '101' || suc === '102') return [101, 102];
  if (suc) return [parseInt(suc, 10)];
  return [];
}

function _sobreventaFecha_(iso) {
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
function _sobreventaCabecera_(desde, hasta, almacenes, config) {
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
function _sobreventaSQLArticulos_(cab) {
  return cab + " SELECT ap.EnvioID, ap.ArticuloID AS Articulo, ap.MasterID, ap.Factor, " +
         "CONVERT(varchar(10), Env.FE, 120) AS FE, Env.Alm FROM ArtPed ap JOIN Env ON Env.EnvioID=ap.EnvioID";
}

/**
 * 2. Existencia actual de cada (master, almacén), sumando las dos bases.
 * Por lista IN y no por la CTE: con la CTE el optimizador recomputaba los
 * packings del rango para buscar la existencia y tardaba entre 4 y 30 s según
 * el humor del plan; la lista IN es una lectura indexada de un segundo.
 */
function _sobreventaSQLExistencia_(masters, almacenes, config) {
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
function _sobreventaSQLMovimientos_(cab, desde, config, presentes) {
  var D = config.dbDpe;
  var pares = {};
  (presentes || []).forEach(function (a) {
    a = parseInt(a, 10); if (isNaN(a)) return;
    _sobreventaGrupo_(a).forEach(function (b) { pares[a + ',' + b] = 1; });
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



// ═══════════════════════════════════════════════════════════════════════════
// CAPA DE CARGA (17/11/2026)
// El packing dice qué se pidió y qué se cargó. Esta capa lo lee línea por línea
// (una línea es un producto dentro de un pedido) y contesta tres preguntas:
//
//   1. ¿Se cargó?  Solo en un packing cerrado («Completado»). Cargado es lo
//      mayor entre lo confirmado y lo facturado.
//        NO CARGO   no se cargó nada de lo pedido
//        A MEDIAS   se cargó menos de lo pedido
//        COMPLETA   se cargó todo
//      Un packing abierto o anulado no se juzga (ABIERTO / ANULADA).
//   2. ¿Había?  Con lo que la capa de sobreventa reconstruyó para ese día
//      (existía + entradas, en el edificio):
//        HABIA           alcanzaba para lo pedido en la línea: ¿no cupo o no estaba?
//        NO ALCANZABA    había, pero menos de lo pedido
//        SIN EXISTENCIA  el sistema ya estaba en cero
//   3. ¿Se contó después?  Con los conteos del WMS (no las recepciones) del
//      producto —su código master o cualquiera de sus dependientes— en el mismo
//      edificio, desde el primer packing del período en que se quedó:
//        EN CONTEO   está en un conteo abierto
//        DIFERENCIA  el último conteo cerrado dio una unidad o más de diferencia
//        CUADRO      el último conteo cerrado cuadró
//        SIN CONTAR  nadie lo ha contado desde entonces
//
// Además, los días hábiles de pedido a factura (DIAS_HAB) y si llegó en plazo
// (PLAZO: A TIEMPO / TARDE / SIN FACTURA).
//
// No escribe nada: agrega columnas a las filas y cinco tarjetas. El conteo se
// crea desde la pantalla con crearCiclicoDesdeConteosCierre_, que ya existe.
//
// INSTALACIÓN: este bloque, cuatro columnas en la consulta de
// getReportePackingList_ (ALM, ESTADO_RUTA, F_PEDIDO, F_FACTURA) y su llamada.
// Usa, si están, getDatosArticulosBatch_ (Controller_Inventario) y _ccLeerWMS_
// (Controller_ConteosCierre); sin ellos esas columnas dicen «SIN DATO» y el
// resto sale igual.
// ═══════════════════════════════════════════════════════════════════════════

var CARGA_TOL = 0.0005;
var CARGA_PLAZO_FACTURA = 2;      // días hábiles de pedido a factura para «a tiempo»
var CARGA_DIF_MINIMA = 1;         // menos de una unidad en un conteo es residuo de decimales
var CARGA_CONTEO_ABIERTO = { 'Abierto': 1, 'Conteo Iniciado': 1 };
// Días no laborables además del sábado y el domingo: los del calendario del cierre. Falta cargar 2027.
var CARGA_FERIADOS = { '2026-01-01': 1, '2026-01-05': 1, '2026-01-21': 1, '2026-01-26': 1, '2026-02-27': 1, '2026-04-03': 1,
                       '2026-05-04': 1, '2026-06-04': 1, '2026-08-16': 1, '2026-09-24': 1, '2026-11-09': 1, '2026-12-25': 1 };

function _cargaNum_(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
function _cargaFecha_(v) { var m = /^\d{4}-\d{2}-\d{2}/.exec(String(v === null || v === undefined ? '' : v)); return m ? m[0] : ''; }
function _cargaEdificio_(alm) { return (String(alm) === '101' || String(alm) === '102') ? ['101', '102'] : [String(alm)]; }

/**
 * Días hábiles de `a` a `b` ('YYYY-MM-DD'): cada día después de `a` hasta `b`
 * inclusive, sin sábados, domingos ni feriados. El mismo día da 0; de viernes
 * a lunes da 1.
 */
function _cargaHabiles_(a, b) {
  a = _cargaFecha_(a); b = _cargaFecha_(b);
  if (!a || !b || b <= a) return 0;
  var d = new Date(a + 'T00:00:00Z'), fin = new Date(b + 'T00:00:00Z'), n = 0, vueltas = 0;
  while (d < fin && vueltas < 3660) {
    d.setUTCDate(d.getUTCDate() + 1); vueltas++;
    var dia = d.getUTCDay();
    if (dia !== 0 && dia !== 6 && !CARGA_FERIADOS[d.toISOString().substring(0, 10)]) n++;
  }
  return n;
}

/** Los dependientes de una lista de masters: para reconocer un conteo hecho con otro código del mismo producto. */
function _cargaSqlFamilia_(masters, config) {
  var lm = masters.map(function (m) { return "'" + String(m).replace(/'/g, "''") + "'"; }).join(',');
  return "SELECT ArticuloID AS Art, MasterID AS Master FROM " + config.dbDpe +
         ".dbo.TinvArticulosDependientes WITH (NOLOCK) WHERE MasterID IN (" + lm + ")";
}

/**
 * Enriquece las filas del reporte de packing con la carga, la existencia, el
 * plazo de la factura y el conteo. Devuelve {kpis, avisos}.
 */
function _packingCarga_(data, config) {
  var res = { kpis: {}, avisos: [] };
  if (!data || !data.length) return res;
  var hoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd');

  // 1. Cada línea (packing, pedido, código) una vez. Un pedido con dos facturas
  //    llega en dos filas: lo facturado se suma por factura y solo la primera
  //    fila cuenta (las demás van con REPETIDA = 1).
  var lineas = {}, orden = [];
  data.forEach(function (row) {
    var k = String(row['PACKING']).trim() + '|' + String(row['PEDIDO']).trim() + '|' + cleanID_(row['CODIGO']);
    var l = lineas[k];
    if (!l) { l = lineas[k] = { filas: [], ped: 0, cnf: 0, fac: 0, facturas: {} }; orden.push(k); }
    l.filas.push(row);
    l.ped = Math.max(l.ped, _cargaNum_(row['PED']));
    l.cnf = Math.max(l.cnf, _cargaNum_(row['CNF']));
    var f = String(row['FACTURA'] || '-');
    if (!l.facturas[f]) { l.facturas[f] = 1; l.fac += _cargaNum_(row['FAC']); }
  });

  var cuenta = { lineas: 0, nada: 0, medias: 0 };
  var packings = {}, pedidos = {}, pendientes = [];
  orden.forEach(function (k) {
    var l = lineas[k], r0 = l.filas[0];
    var ruta = String(r0['ESTADO_RUTA'] || '').trim();
    var cargado = Math.max(l.cnf, l.fac);
    var carga = ruta === 'Completado'
      ? ((l.ped <= CARGA_TOL || cargado >= l.ped - CARGA_TOL) ? 'COMPLETA' : (cargado <= CARGA_TOL ? 'NO CARGO' : 'A MEDIAS'))
      : (/^Anulad/i.test(ruta) ? 'ANULADA' : 'ABIERTO');
    var juzgada = carga === 'COMPLETA' || carga === 'NO CARGO' || carga === 'A MEDIAS';
    var incompleta = carga === 'NO CARGO' || carga === 'A MEDIAS';

    var exist = '';
    if (incompleta) {
      var disp = r0['DISP'];
      exist = (disp === '' || disp === undefined || disp === null) ? 'SIN DATO'
            : (_cargaNum_(disp) <= CARGA_TOL ? 'SIN EXISTENCIA' : (_cargaNum_(disp) >= l.ped - CARGA_TOL ? 'HABIA' : 'NO ALCANZABA'));
    }

    var fp = _cargaFecha_(r0['F_PEDIDO']), ff = _cargaFecha_(r0['F_FACTURA']);
    var facturado = String(r0['FACTURA'] || '-') !== '-' && ff !== '';
    var dias = '', plazo = '';
    if (fp && carga !== 'ANULADA') {
      if (facturado) { dias = _cargaHabiles_(fp, ff); plazo = dias <= CARGA_PLAZO_FACTURA ? 'A TIEMPO' : 'TARDE'; }
      else if (juzgada) { dias = _cargaHabiles_(fp, hoy); plazo = 'SIN FACTURA'; }
    }

    l.filas.forEach(function (row, i) {
      row['REPETIDA'] = i ? 1 : 0;
      row['CARGA'] = carga; row['EXIST'] = exist; row['DIAS_HAB'] = dias; row['PLAZO'] = plazo;
      row['MASTER'] = ''; row['MASTER_NOMBRE'] = ''; row['UMB'] = '';
      row['CONTADO'] = ''; row['CONTEO'] = ''; row['CONTEO_FECHA'] = ''; row['CONTEO_DIF'] = '';
    });

    if (juzgada) {
      cuenta.lineas++;
      if (carga === 'NO CARGO') cuenta.nada++;
      if (carga === 'A MEDIAS') cuenta.medias++;
      var pk = String(r0['PACKING']).trim();
      if (!packings[pk]) packings[pk] = { incompleto: false };
      if (incompleta) packings[pk].incompleto = true;
      var pd = String(r0['PEDIDO']).trim();
      if (plazo === 'A TIEMPO' || plazo === 'TARDE') pedidos[pd] = plazo;
    }
    if (incompleta) pendientes.push(l);
  });

  var cerrados = Object.keys(packings).length;
  var completos = Object.keys(packings).filter(function (p) { return !packings[p].incompleto; }).length;
  var facturados = Object.keys(pedidos).length;
  var aTiempo = Object.keys(pedidos).filter(function (p) { return pedidos[p] === 'A TIEMPO'; }).length;
  res.kpis['% No cargado'] = cuenta.lineas ? Math.round(1000 * cuenta.nada / cuenta.lineas) / 10 : 0;
  res.kpis['Líneas no cargadas'] = cuenta.nada;
  res.kpis['Cargadas a medias'] = cuenta.medias;
  res.kpis['Packing completos'] = completos + ' de ' + cerrados;
  res.kpis['Facturado a tiempo'] = aTiempo + ' de ' + facturados;
  if (!pendientes.length) return res;

  // 2. El producto de cada línea que se quedó: su master, con su nombre y su unidad.
  var codigos = {};
  pendientes.forEach(function (l) { codigos[cleanID_(l.filas[0]['CODIGO'])] = 1; });
  var info = {};
  if (typeof getDatosArticulosBatch_ === 'function') {
    try { info = getDatosArticulosBatch_(Object.keys(codigos), '') || {}; } catch (e) { info = {}; }
  }
  if (!Object.keys(info).length) res.avisos.push('No se pudo leer el catálogo de artículos: cada producto que se quedó sale con el código del pedido.');
  var productos = {};
  pendientes.forEach(function (l) {
    var r0 = l.filas[0], cod = cleanID_(r0['CODIGO']), x = info[cod] || {};
    var master = x.masterId || cod, alm = String(r0['ALM'] || '').trim();
    var k = master + '|' + alm, p = productos[k];
    if (!p) p = productos[k] = { master: master, alm: alm, primera: '', lineas: [] };
    var f = _cargaFecha_(r0['FECHA']);
    if (f && (!p.primera || f < p.primera)) p.primera = f;
    p.lineas.push(l);
    l.filas.forEach(function (row) {
      row['MASTER'] = master;
      row['MASTER_NOMBRE'] = x.masterDesc || row['DESC'] || '';
      row['UMB'] = x.masterUmb || '';
    });
  });

  // 3. ¿Se contó después? Los conteos del WMS, por el master de cada código contado.
  var conteos = null;
  if (typeof _ccLeerWMS_ === 'function') {
    try { conteos = _ccLeerWMS_(); }
    catch (e2) { res.avisos.push('No se pudieron leer los conteos del WMS (' + e2.message + '): la columna de conteo queda sin dato.'); }
  } else {
    res.avisos.push('Este WMS no tiene el lector de conteos (Controller_ConteosCierre): la columna de conteo queda sin dato.');
  }
  var porMaster = {};
  if (conteos && conteos.lineas && conteos.lineas.length) {
    var familia = {}, masters = {};
    Object.keys(productos).forEach(function (k) { masters[productos[k].master] = 1; familia[productos[k].master] = productos[k].master; });
    try {
      (ejecutarConsultaSQL_(_cargaSqlFamilia_(Object.keys(masters), config)) || []).forEach(function (r) {
        familia[cleanID_(r['Art'])] = cleanID_(r['Master']);
      });
    } catch (e3) {
      res.avisos.push('No se pudieron leer los códigos dependientes: un conteo hecho con otro código del mismo producto no se reconoce.');
    }
    conteos.lineas.forEach(function (l) {
      var m = familia[l.codigo];
      if (!m || !l.cab || l.cab.origen !== 'conteo' || /^Cancelad/i.test(String(l.cab.estado))) return;
      (porMaster[m] = porMaster[m] || []).push(l);
    });
  }
  Object.keys(productos).forEach(function (k) {
    var p = productos[k], estado = 'SIN DATO', id = '', fecha = '', dif = '';
    if (conteos) {
      var edificio = _cargaEdificio_(p.alm);
      var cand = (porMaster[p.master] || []).filter(function (l) { return edificio.indexOf(String(l.cab.alm)) >= 0; });
      var abierto = cand.filter(function (l) { return CARGA_CONTEO_ABIERTO[l.cab.estado]; })[0];
      var hechos = cand.filter(function (l) {
        return !CARGA_CONTEO_ABIERTO[l.cab.estado] && l.contado && String(l.cab.momento || '').substring(0, 10) >= p.primera;
      }).sort(function (a, b) { return String(a.cab.momento) < String(b.cab.momento) ? -1 : (String(a.cab.momento) > String(b.cab.momento) ? 1 : 0); });
      if (abierto) {
        estado = 'EN CONTEO'; id = abierto.conteo; fecha = String(abierto.cab.creado || '').substring(0, 10);
      } else if (hechos.length) {
        var ult = hechos[hechos.length - 1], suma = 0, mayor = 0;
        hechos.forEach(function (l) {
          if (l.conteo !== ult.conteo) return;
          suma += _cargaNum_(l.diferencia); mayor = Math.max(mayor, Math.abs(_cargaNum_(l.diferencia)));
        });
        estado = mayor >= CARGA_DIF_MINIMA ? 'DIFERENCIA' : 'CUADRO';
        id = ult.conteo; fecha = String(ult.cab.momento || '').substring(0, 10); dif = Math.round(suma * 1000) / 1000;
      } else {
        estado = 'SIN CONTAR';
      }
    }
    p.lineas.forEach(function (l) {
      l.filas.forEach(function (row) { row['CONTADO'] = estado; row['CONTEO'] = id; row['CONTEO_FECHA'] = fecha; row['CONTEO_DIF'] = dif; });
    });
  });
  return res;
}
