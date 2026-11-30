/**
 * ============================================================================
 * CONTROLLER_AUDITORIADOCUMENTOS.JS — 🧬 Auditoría de documentos del SIC
 * ============================================================================
 * Tres cosas que se ven igual en una lista de documentos y no son lo mismo:
 *
 *   1. DUPLICADOS. Dos documentos vivos con los mismos artículos y las mismas
 *      cantidades: dos pedidos, dos facturas, dos transacciones de inventario,
 *      dos recepciones con el mismo comprobante, dos devoluciones.
 *   2. ANULADOS Y BORRADOS. El pedido que se cancela cuando ya tenía orden de
 *      despacho, y el documento que el rastro dice que se creó y ya no existe.
 *   3. REHECHOS. El que se cancela y aparece otra vez, igual o con cambios; la
 *      transacción que deshace a otra con otra cantidad; la recepción que se
 *      vuelve a escribir días después de creada.
 *
 * QUÉ GUARDA EL SIC Y QUÉ NO
 *
 *   El rastro (TsysRows) anota quién creó y quién modificó cada documento, con
 *   hora, y nada más: no anota la cancelación ni el borrado, y no dice qué
 *   cambió. Por eso este reporte dice siempre de dónde sale cada dato: «creado»
 *   es del rastro; «fecha» y «dueño» son del documento, cuando el programa que
 *   lo hizo no dejó rastro (pasa al facturar un pedido y en el punto de venta).
 *   De una recepción reescrita se sabe quién y cuándo, no qué traía antes.
 *
 * CÓMO SE CALCULA
 *
 *   El WMS no puede bajar un año de documentos para compararlos en memoria. El
 *   SQL resume cada documento en una firma (renglones, unidades y una suma de
 *   comprobación de artículo y cantidad) y devuelve solo los que comparten
 *   firma con otro. De esos candidatos se traen los renglones y aquí se
 *   confirma que son iguales de verdad: la suma de comprobación puede coincidir
 *   por casualidad, los renglones no.
 *
 *   El rango manda sobre la fecha del documento. Donde la pareja puede estar
 *   lejos se mira alrededor: 45 días en inventario, un año en el comprobante
 *   repetido y en la devolución repetida. En la recepción reescrita el rango
 *   es el de la MODIFICACIÓN, que es lo que pasó en esos días.
 *
 * LOS NIVELES (los mismos de los reportes de conteo)
 *
 *   CRÍTICO      sin corregir y de RD$ 10,000 o más; o un documento borrado; o
 *                una recepción reescrita sin autorización cerca, por otro
 *                usuario o a más de 7 días.
 *   OBSERVACIÓN  sin corregir o por confirmar, de menos de RD$ 10,000.
 *   SIN EFECTO   un duplicado que no movió nada: ni inventario, ni la cuenta del
 *                cliente o del proveedor. Sale en gris, entre lo que hay que
 *                atender (alguien lo tiene que anular), nunca como crítico.
 *   CORREGIDO    el duplicado ya se deshizo: una de las facturas se anuló, o
 *                tiene una devolución o una nota de crédito que la cubre casi
 *                entera, o la transacción ya se reversó. No sale en la lista:
 *                tiene su filtro.
 *   INFORMATIVO  explicado, no era un problema: salió en una sola factura, es
 *                una factura repartida en dos recepciones, un traslado que se
 *                repite, un pedido rehecho igual.
 *   BAJO         menos de RD$ 200.
 *
 *   Solo los tres primeros llegan al usuario. INFORMATIVO y BAJO se clasifican
 *   para apartarlos de lo que hay que atender, pero no se devuelven: ni lista,
 *   ni filtro, ni Excel. La ayuda dice cuántos quedaron fuera.
 *
 *   «Tiene devolución» no es «se corrigió»: en 2026, el 44 % de las
 *   devoluciones y el 70 % de las notas de crédito cubren menos del 95 % de su
 *   factura. Un duplicado con una corrección por menos sigue abierto, y lo dice
 *   (CORREGIDO EN PARTE).
 *
 * EL CLIENTE GENÉRICO
 *
 *   Por el cliente genérico pasa todo el que compra sin cuenta: dos facturas
 *   suyas iguales el mismo día son, casi siempre, dos personas que compraron lo
 *   mismo. Solo se toman como duplicado si se hicieron casi a la vez (un minuto
 *   o menos entre una y la siguiente: SEG_GENERICO), que es como se ve una
 *   factura repetida por error. Lo mismo para sus pedidos.
 *
 *   Se le reconoce por el nombre («GENERICO» en TcliClientes: hay seis en D'
 *   Plásticos Edison) y, por si alguno no lo dice, por cantidad: más de 300
 *   pedidos o 500 facturas en un año. Antes era solo por cantidad, y los cuatro
 *   genéricos chicos salían como clientes normales, con sus facturas iguales
 *   como duplicadas.
 *
 * FUERA A PROPÓSITO
 *
 *   Los ajustes por decimales (clase 23).
 *   Los traslados entre empresas que se repiten salen como informativos: su
 *   pareo es el del reporte de traslados.
 *
 * LA PANTALLA
 *
 *   La tabla sirve para encontrar el caso: nivel, qué pasó, con quién, monto
 *   y fecha. La historia se cuenta al tocarlo, en una ventana con la línea de
 *   tiempo del caso (`trazas`). Cada paso dice de qué clase es: lo anotó el
 *   SIC, lo dedujo el reporte, o el SIC no lo guarda. Así la ventana no
 *   aparenta saber quién canceló o quién borró.
 *
 * LO QUE HIZO CADA DOCUMENTO (13/11/2026, pedido del usuario)
 *
 *   «Lo que realmente debemos medir es qué documento duplicado movió el
 *   inventario o afectó al cliente; los que no, se pueden mostrar, pero no en
 *   un estado tan crítico.» El SIC guarda una factura por partes y sin una sola
 *   transacción: a veces se corta a la mitad y queda una factura «Completa» que
 *   no sacó el inventario, no se le cargó al cliente y tiene su comprobante
 *   fiscal sin cerrar (la 101010039472 del 05/11). Por eso de cada documento de
 *   un duplicado se mira: si movió el kardex, si está en la cuenta del cliente
 *   (o del proveedor), si se cobró, y sus correcciones. Con eso:
 *     - cobrado dos veces: CRÍTICO siempre (decisión del usuario);
 *     - la corrección que creó un efecto (una devolución sobre una factura que
 *       no había movido nada): CRÍTICO siempre;
 *     - lo que no movió nada: SIN EFECTO, y lo que corresponde es anularlo;
 *     - el resto (cargado sin cobrar, solo inventario, proveedor): su monto.
 *   La ventana enseña la tabla «Lo que hizo cada documento» (`efectos`) y «Lo
 *   que corresponde» según el efecto. La tarjeta de dinero suma solo lo que le
 *   tocó a un cliente o a un proveedor.
 *
 * LOS PRODUCTOS Y SUS AJUSTES (12/11/2026, pedido del usuario)
 *
 *   Al tocar un documento de la ventana salen sus productos con la cantidad
 *   (`productos`). Y debajo de la línea del caso va otra: los ajustes de
 *   inventario que se les hicieron a esos productos desde el primer documento
 *   del caso hasta hoy (`ajustes`). Un duplicado saca del libro mercancía que
 *   sigue en el almacén; si después alguien la «encuentra» con un ajuste, el
 *   error de facturación quedó tapado en el inventario, y eso es lo que esta
 *   línea deja ver.
 *
 *   Ajuste es: ajuste positivo (17), ajuste negativo (18) y toma física (8 y
 *   9). Sin averías (19) ni decimales (23): lo decidió el usuario. El 101 y el
 *   102 se miran juntos (un edificio, dos libros); el 202 y el 203, cada uno
 *   por su lado. Un código hijo y su padre son el mismo producto: se comparan
 *   en unidades del padre. En los casos de inventario, las transacciones del
 *   propio caso no salen como ajuste. «Misma cantidad» marca el ajuste que es
 *   exactamente por lo que trae un documento del caso: es una pista, no una
 *   prueba. De una toma física el SIC no guarda quién la hizo, y se dice así.
 *   Ninguna de las dos listas lleva montos.
 *
 * DINERO: solo en claves con «MONTO» o «_RD» (ver _stripMoney_), también en los
 * pasos. Los textos no llevan montos. NOMBRES DE USUARIO: las filas y los
 * pasos llevan «u12»; el diccionario `personas` viaja aparte y _stripMoney_ lo
 * quita a quien no ve moneda.
 * INSTALACIÓN: este archivo, una línea en _REPORTES_PERMITIDOS, dos en
 * _stripMoney_, el corte en Controller_IA, la opción del selector y el render
 * en JS_Monitor.
 * ============================================================================
 */

var ADOC = {
  MAX_DIAS: 366,
  DIAS_DEFECTO: 30,
  MONTO_MINIMO: 200,           // menos de esto es BAJO: no cuenta
  MONTO_CRITICO: 10000,        // desde aquí, y sin corregir, es CRÍTICO
  PARTE_CORREGIDA: 0.95,       // la devolución o la nota de crédito cubre la factura desde esta parte de su monto
  MIN_PROBABLE: 10,            // minutos entre dos documentos de venta: «probable duplicado»
  SEG_GENERICO: 60,            // un cliente genérico solo duplica si entre un documento y el siguiente igual hay estos segundos o menos
  NOMBRE_GENERICO: ['%GENERIC%', '%GENÉRIC%'],   // así se reconoce al cliente genérico por su nombre
  DIAS_INVENTARIO: 30,         // dos transacciones iguales a estos días o menos
  DIAS_PROBABLE_INV: 3,
  DIAS_REVERSO: 45,            // la contraria con el mismo contenido
  DIAS_REVERSO_DISTINTO: 7,    // la contraria con otra cantidad
  DIAS_ATRAS: 365,             // comprobante repetido y devolución repetida
  DIAS_REHECHO: 3,             // el reemplazo de un cancelado, a ± estos días
  DIAS_OTRO_CLIENTE: 1,
  PARECIDO: 0.6,               // parte de los artículos que comparten el cancelado y su reemplazo
  RENGLONES_OTRO_CLIENTE: 3,
  MOSTRADOR_PEDIDOS: 300,
  MOSTRADOR_FACTURAS: 500,
  SEG_NACIO_CANCELADO: 5,
  MIN_AUT_ANTES: 5,
  MIN_AUT_DESPUES: 1,
  DIAS_REESCRITA_GRAVE: 7,
  MIN_BORRADO_SEGUIDO: 10,
  MIN_PROGRAMA: 30,            // el programa abierto antes de crear un documento que luego se borró
  MAX_PROGRAMAS: 40,
  CLASE_DECIMALES: 23,
  ENTRE_EMPRESAS: { 27: 1, 28: 1, 29: 1, 30: 1 },
  CONTRARIA: { 17: 18, 18: 17, 15: 16, 16: 15, 24: 25, 25: 24, 11: 14, 14: 11, 8: 9, 9: 8 },
  MAX_PASOS_DOC: 6,            // documentos que caben en la ventana de un caso antes de resumir los de en medio
  MAX_LISTA: 900,
  MAX_OBS: 110,
  // Los ajustes de inventario de los productos de un caso: clase de movimiento → cómo se llama y su signo. Sin averías
  // (19) ni decimales (23): decisión del usuario del 12/11/2026.
  AJUSTE: { 8: ['Toma física', 1], 9: ['Toma física', -1], 17: ['Ajuste positivo', 1], 18: ['Ajuste negativo', -1] },
  EDIFICIO: { 101: [101, 102], 102: [101, 102] },   // el 101 y el 102 son un mismo almacén con dos libros
  ALMACEN_OPT: 102,            // el almacén cuyo libro está en la base de Optimar
  ALMACENES_FUERA: '0, 204',
  DIAS_GUARDA_AJUSTE: 45       // el número de una transacción se repite entre años: se liga a su movimiento a ± estos días
};

var ADOC_QUE = {
  D1: 'Pedido duplicado y facturado dos veces',
  D3: 'Factura duplicada',
  D4: 'Transacción de inventario duplicada',
  D5: 'Recepción con el comprobante repetido',
  D7: 'Devolución repetida',
  A1: 'Pedido cancelado con orden de despacho',
  A3: 'Documento borrado',
  R1: 'Pedido cancelado y rehecho igual',
  R2: 'Pedido cancelado y rehecho con cambios',
  R2C: 'Pedido cancelado y rehecho a otro cliente',
  R4: 'Reverso que no cuadra',
  M1: 'Recepción reescrita'
};
var ADOC_GRUPO = { D: 'Duplicados', A: 'Anulados y borrados', R: 'Rehechos', M: 'Reescritos' };
var ADOC_ORDEN = { 'CRÍTICO': 0, 'OBSERVACIÓN': 1, 'SIN EFECTO': 2, 'CORREGIDO': 3, 'INFORMATIVO': 4, 'BAJO': 5 };


// ══════════════════════════ Utilidades ═════════════════════════════════════

function _adocLista_(xs) { return xs.map(function (x) { return "'" + String(x).replace(/'/g, "''") + "'"; }).join(','); }
function _adocNum_(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
function _adocIso_(v) { var s = String(v || '').substring(0, 10); return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : ''; }
function _adocYmd_(iso) { return iso.replace(/-/g, ''); }
function _adocSumar_(iso, n) { var d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().substring(0, 10); }
function _adocDias_(a, b) { return Math.round((new Date(String(b).substring(0, 10) + 'T00:00:00Z') - new Date(String(a).substring(0, 10) + 'T00:00:00Z')) / 86400000); }
function _adocT_(s) { return s ? new Date(String(s).substring(0, 19).replace(' ', 'T') + 'Z').getTime() : NaN; }
function _adocMin_(a, b) { return (_adocT_(b) - _adocT_(a)) / 60000; }
function _adocDia_(s) { return String(s || '').substring(0, 10); }
function _adocHora_(s) { s = String(s || ''); return s.length >= 16 ? s.substring(8, 10) + '/' + s.substring(5, 7) + ' ' + s.substring(11, 16) : s.length >= 10 ? s.substring(8, 10) + '/' + s.substring(5, 7) : '—'; }
function _adocFechaCorta_(s) { s = String(s || ''); return s.length >= 10 ? s.substring(8, 10) + '/' + s.substring(5, 7) + '/' + s.substring(0, 4) : '—'; }
function _adocCant_(x) { x = _adocNum_(x); return Math.abs(x) >= 0.01 || x === 0 ? String(Math.round(x * 100) / 100) : x.toFixed(4); }
function _adocUnicos_(xs) { var v = {}, out = []; xs.forEach(function (x) { if (x !== '' && x !== null && x !== undefined && !v[x]) { v[x] = 1; out.push(x); } }); return out; }
function _adocRango_(col, a, b) { return col + " >= '" + a + "' AND " + col + " < '" + b + "'"; }

/** Corre la consulta por trozos cuando la lista es larga y junta los resultados. `armar` recibe el trozo. */
function _adocPorTrozos_(lista, armar, ctx) {
  var out = [];
  for (var i = 0; i < lista.length; i += ADOC.MAX_LISTA) out = out.concat(_adocSql_(armar(lista.slice(i, i + ADOC.MAX_LISTA)), ctx));
  return out;
}
function _adocSql_(sql, ctx) {
  var t0 = new Date().getTime();
  var filas = ejecutarConsultaSQL_(sql) || [];
  if (ctx) { ctx.consultas += 1; ctx.ms += new Date().getTime() - t0; }
  return filas;
}

/** La firma de un documento: sus artículos con la cantidad sumada. `clave` es la firma exacta; `arts`, la de artículos. */
function _adocFirmaDe_(pares) {
  var arts = Object.keys(pares || {}).sort();
  return {
    pares: pares || {},
    n: arts.length,
    arts: arts.join(';'),
    clave: arts.map(function (a) { return a + '=' + pares[a].toFixed(4); }).join(';')
  };
}
var ADOC_SIN_FIRMA = { pares: {}, n: 0, arts: '', clave: '' };

function _adocContenido_(firma, n, ctx) {
  var arts = Object.keys(firma.pares).sort(function (a, b) { return Math.abs(firma.pares[b]) - Math.abs(firma.pares[a]) || (a < b ? -1 : 1); });
  var txt = arts.slice(0, n).map(function (a) { ctx.ids.A[a] = 1; return _adocCant_(firma.pares[a]) + ' × {{A:' + a + '}}'; }).join('; ');
  return txt + (arts.length > n ? ' … y ' + (arts.length - n) + ' más' : '');
}
function _adocUsr_(ctx, u) {
  if (u === undefined || u === null || u === '') return '—';
  var k = (ctx.emp === 'OPT' ? 'uO' : 'u') + parseInt(u, 10);
  ctx.ids.U[parseInt(u, 10)] = 1;
  return k;
}
function _adocSeparacion_(min) {
  min = Math.abs(min);
  if (isNaN(min)) return '';
  if (min < 1) return Math.round(min * 60) + ' s';
  if (min < 90) return Math.round(min) + ' min';
  if (min < 48 * 60) return (Math.round(min / 6) / 10) + ' h';
  return Math.round(min / 1440) + ' días';
}

/** El nivel de un caso: `tipo` es 'explicado', 'abierto' (sin corregir o por confirmar) o un nivel fijo. */
function _adocNivel_(tipo, monto, sinPiso) {
  if (ADOC_ORDEN[tipo] !== undefined) return tipo;
  if (tipo === 'corregido') return 'CORREGIDO';
  if (tipo === 'explicado') return 'INFORMATIVO';
  if (!sinPiso && monto !== null && Math.abs(monto) < ADOC.MONTO_MINIMO) return 'BAJO';
  return monto !== null && Math.abs(monto) >= ADOC.MONTO_CRITICO ? 'CRÍTICO' : 'OBSERVACIÓN';
}


// ══════════════════════════ Consultas ══════════════════════════════════════
// Solo lectura, WITH (NOLOCK), por fecha, sin CTE: subconsultas en el FROM.

/** Una fila por documento: n artículos, u unidades, fx firma exacta, fa firma de artículos. */
function _adocFirmaSql_(T, det, cab, llaves, cant, donde) {
  var on = llaves.map(function (k) { return 'c.' + k + ' = d.' + k; }).join(' AND ');
  var kd = llaves.map(function (k) { return 'd.' + k; }).join(', ');
  var kx = llaves.map(function (k) { return 'x.' + k; }).join(', ');
  return "(SELECT " + kx + ", COUNT(*) AS n, SUM(x.q) AS u, CHECKSUM_AGG(CHECKSUM(x.a, x.q)) AS fx, CHECKSUM_AGG(CHECKSUM(x.a)) AS fa FROM (" +
    "SELECT " + kd + ", RTRIM(d.ArticuloID) AS a, CAST(SUM(" + cant + ") AS decimal(18,4)) AS q FROM " + T + det + " d WITH (NOLOCK) " +
    "JOIN " + T + cab + " c WITH (NOLOCK) ON " + on + " WHERE " + donde + " GROUP BY " + kd + ", RTRIM(d.ArticuloID)) x GROUP BY " + kx + ")";
}

/**
 * Los clientes genéricos: por su nombre ('G') y, por si alguno no lo dice, los que compran muchísimas veces al año
 * ('P' por pedidos, 'F' por facturas).
 */
function _adocSqlGenericos_(T, a, b) {
  var nombre = ADOC.NOMBRE_GENERICO.map(function (x) { return "UPPER(Nombre) LIKE '" + x + "'"; }).join(' OR ');
  return "SELECT 'G' AS t, ClienteID AS Cli, 0 AS n FROM " + T + "TcliClientes WITH (NOLOCK) WHERE " + nombre +
    " UNION ALL SELECT 'P' AS t, ClienteID AS Cli, COUNT(*) AS n FROM " + T + "TvenPedidos WITH (NOLOCK) WHERE " + _adocRango_('Fecha', a, b) +
    " GROUP BY ClienteID HAVING COUNT(*) > " + ADOC.MOSTRADOR_PEDIDOS +
    " UNION ALL SELECT 'F' AS t, ClienteID AS Cli, COUNT(*) AS n FROM " + T + "TvenFacturas WITH (NOLOCK) WHERE " + _adocRango_('Fecha', a, b) +
    " GROUP BY ClienteID HAVING COUNT(*) > " + ADOC.MOSTRADOR_FACTURAS;
}

/**
 * Dentro de un grupo de documentos iguales del mismo cliente y día: los segundos desde el anterior y hasta el siguiente.
 * De un cliente genérico solo vuelven los que tienen otro igual a SEG_GENERICO segundos o menos; los demás no viajan.
 */
function _adocVecinosSql_(grupo) {
  var orden = " OVER (PARTITION BY " + grupo + " ORDER BY p.Fecha, p.RowID)";
  return "DATEDIFF(second, LAG(p.Fecha)" + orden + ", p.Fecha) AS antes, DATEDIFF(second, p.Fecha, LEAD(p.Fecha)" + orden + ") AS despues ";
}
function _adocCercaSql_(genericos) {
  return genericos.length ? " AND (z.Cli NOT IN (" + _adocLista_(genericos) + ") OR z.antes <= " + ADOC.SEG_GENERICO + " OR z.despues <= " + ADOC.SEG_GENERICO + ")" : "";
}

function _adocSqlPedidosGemelos_(T, d1, d2, genericos) {
  var grupo = "p.ClienteID, CONVERT(varchar(8), p.Fecha, 112), s.n, s.u, s.fx";
  var f = _adocFirmaSql_(T, 'TvenPedidosDetalle', 'TvenPedidos', ['PedidoID', 'SucursalID'], 'd.Cantidad', _adocRango_('c.Fecha', d1, d2));
  return "SELECT z.RowID, z.Num, z.Suc, z.Fecha, z.Cli, z.Usu, z.Estado, z.Neto, z.Doc FROM (" +
    "SELECT p.RowID, p.PedidoID AS Num, p.SucursalID AS Suc, CONVERT(varchar(19), p.Fecha, 120) AS Fecha, p.ClienteID AS Cli, p.OwnerUsuarioID AS Usu, " +
    "RTRIM(p.Estado) AS Estado, p.Neto, RTRIM(p.DocumentoID) AS Doc, " +
    "COUNT(*) OVER (PARTITION BY " + grupo + ") AS g, " + _adocVecinosSql_(grupo) +
    "FROM " + T + "TvenPedidos p WITH (NOLOCK) JOIN " + f + " s ON s.PedidoID = p.PedidoID AND s.SucursalID = p.SucursalID " +
    "WHERE " + _adocRango_('p.Fecha', d1, d2) + " AND RTRIM(p.Estado) <> 'Cancelado') z WHERE z.g > 1" + _adocCercaSql_(genericos);
}

function _adocSqlFacturasGemelas_(T, d1, d2, genericos) {
  var grupo = "p.ClienteID, CONVERT(varchar(8), p.Fecha, 112), s.n, s.u, s.fx";
  var f = _adocFirmaSql_(T, 'TvenFacturasDetalle', 'TvenFacturas', ['FacturaID', 'SucursalID'], 'd.Cantidad', _adocRango_('c.Fecha', d1, d2));
  return "SELECT z.RowID, z.Num, z.Suc, z.Fecha, z.Cli, z.Usu, z.Estado, z.Neto, z.Doc, z.Ped FROM (" +
    "SELECT p.RowID, p.FacturaID AS Num, p.SucursalID AS Suc, CONVERT(varchar(19), p.Fecha, 120) AS Fecha, p.ClienteID AS Cli, p.OwnerUsuarioID AS Usu, " +
    "RTRIM(p.Estado) AS Estado, p.Neto, RTRIM(p.DocumentoID) AS Doc, RTRIM(ISNULL(p.DocPedidoID, '')) AS Ped, " +
    "COUNT(*) OVER (PARTITION BY " + grupo + ") AS g, " + _adocVecinosSql_(grupo) +
    "FROM " + T + "TvenFacturas p WITH (NOLOCK) JOIN " + f + " s ON s.FacturaID = p.FacturaID AND s.SucursalID = p.SucursalID " +
    "WHERE " + _adocRango_('p.Fecha', d1, d2) + " AND RTRIM(p.Estado) <> 'Anulada') z WHERE z.g > 1" + _adocCercaSql_(genericos);
}

/** Transacciones con gemela (misma clase, misma firma) o con una contraria que mueve los mismos artículos. */
function _adocSqlTransacciones_(T, a, b) {
  var f = _adocFirmaSql_(T, 'TinvTransaccionesDetalle', 'TinvTransacciones', ['TransaccionID', 'ClaseMovimientoID'], 'd.Cantidad', _adocRango_('c.Fecha', a, b));
  var par = "CASE t.ClaseMovimientoID WHEN 18 THEN 17 WHEN 16 THEN 15 WHEN 25 THEN 24 WHEN 14 THEN 11 WHEN 9 THEN 8 ELSE t.ClaseMovimientoID END";
  return "SELECT z.RowID, z.Num, z.Clase, z.Suc, z.Fecha, z.Estado, z.Costo, z.Obs FROM (" +
    "SELECT t.RowID, t.TransaccionID AS Num, t.ClaseMovimientoID AS Clase, t.SucursalID AS Suc, CONVERT(varchar(19), t.Fecha, 120) AS Fecha, RTRIM(t.Estado) AS Estado, " +
    "t.CostoTotal AS Costo, LEFT(RTRIM(ISNULL(t.Observacion, '')), 160) AS Obs, " +
    "COUNT(*) OVER (PARTITION BY t.ClaseMovimientoID, s.n, s.u, s.fx) AS gx, " +
    "MIN(t.ClaseMovimientoID) OVER (PARTITION BY " + par + ", s.n, s.fa) AS cmin, MAX(t.ClaseMovimientoID) OVER (PARTITION BY " + par + ", s.n, s.fa) AS cmax " +
    "FROM " + T + "TinvTransacciones t WITH (NOLOCK) JOIN " + f + " s ON s.TransaccionID = t.TransaccionID AND s.ClaseMovimientoID = t.ClaseMovimientoID " +
    "WHERE " + _adocRango_('t.Fecha', a, b) + ") z " +
    "WHERE (z.gx > 1 AND z.Clase <> " + ADOC.CLASE_DECIMALES + ") OR (z.cmin <> z.cmax AND z.Clase IN (" + Object.keys(ADOC.CONTRARIA).join(',') + "))";
}

function _adocSqlRecepcionesNcf_(T, a, b) {
  var ncf = "RTRIM(ISNULL(r.ComprobanteFiscalID, ''))";
  return "SELECT z.RowID, z.Num, z.Fecha, z.FechaFac, z.Orden, z.Fac, z.NCF, z.Prov, z.Estado, z.Neto, z.Suc FROM (" +
    "SELECT r.RowID, r.RecepcionID AS Num, CONVERT(varchar(19), r.Fecha, 120) AS Fecha, CONVERT(varchar(10), r.FechaFactura, 120) AS FechaFac, r.OrdenID AS Orden, " +
    "RTRIM(ISNULL(r.FacturaID, '')) AS Fac, " + ncf + " AS NCF, r.ProveedorID AS Prov, RTRIM(r.Estado) AS Estado, r.Neto, r.SucursalID AS Suc, " +
    "COUNT(*) OVER (PARTITION BY r.ProveedorID, " + ncf + ") AS g " +
    "FROM " + T + "TsupRecepcionMercancias r WITH (NOLOCK) WHERE " + _adocRango_('r.Fecha', a, b) + " AND " + ncf + " <> '') z WHERE z.g > 1";
}

/** Cada modificación tardía (un día o más después de creada) de las recepciones que se tocaron en el rango. */
function _adocSqlRecepcionesReescritas_(T, d1, d2) {
  var tabla = "'TsupRecepcionMercancias'";
  return "SELECT r.RowID, r.RecepcionID AS Num, CONVERT(varchar(19), r.Fecha, 120) AS Fecha, r.OrdenID AS Orden, RTRIM(ISNULL(r.FacturaID, '')) AS Fac, " +
    "RTRIM(ISNULL(r.ComprobanteFiscalID, '')) AS NCF, r.ProveedorID AS Prov, RTRIM(r.Estado) AS Estado, r.Neto, r.SucursalID AS Suc, " +
    "CONVERT(varchar(19), c.Fecha, 120) AS Creada, c.UsuarioID AS Creo, CONVERT(varchar(19), m.Fecha, 120) AS Modificada, m.UsuarioID AS Modifico, " +
    "CONVERT(varchar(19), (SELECT MAX(d.MODIFICADO) FROM " + T + "TsupRecepcionMercanciasDetalle d WITH (NOLOCK) WHERE d.RecepcionID = r.RecepcionID), 120) AS DetMod " +
    "FROM " + T + "TsysRows m WITH (NOLOCK) " +
    "JOIN " + T + "TsysRows c WITH (NOLOCK) ON c.Tabla = m.Tabla AND c.RowID = m.RowID AND c.RowEstadoID = 1 " +
    "JOIN " + T + "TsupRecepcionMercancias r WITH (NOLOCK) ON r.RowID = m.RowID " +
    "WHERE m.Tabla = " + tabla + " AND m.RowEstadoID = 2 AND m.Fecha >= DATEADD(day, 1, c.Fecha) " +
    "AND m.RowID IN (SELECT m2.RowID FROM " + T + "TsysRows m2 WITH (NOLOCK) WHERE m2.Tabla = " + tabla + " AND m2.RowEstadoID = 2 AND " + _adocRango_('m2.Fecha', d1, d2) + ")";
}

function _adocSqlAutorizaciones_(T, a, b) {
  return "SELECT CONVERT(varchar(19), Fecha, 120) AS Fecha FROM " + T + "TsysAccesos WITH (NOLOCK) WHERE Fecha >= '" + a + "' AND Fecha <= '" + b + "' " +
    "AND RTRIM(Modulo) = 'Autorizaciones' AND RTRIM(Titulo) = 'RECEPCION DE MERCANCIA'";
}

function _adocSqlDevolucionesGemelas_(T, a, b) {
  var f = _adocFirmaSql_(T, 'TvenDevolucionesDetalle', 'TvenDevoluciones', ['DevolucionID', 'SucursalID'], 'd.Cantidad', _adocRango_('c.Fecha', a, b));
  var df = "RTRIM(ISNULL(v.DocumentoIDFactura, ''))";
  return "SELECT z.RowID, z.Num, z.Suc, z.Fecha, z.Usu, z.Neto, z.Doc, z.DocFac FROM (" +
    "SELECT v.RowID, v.DevolucionID AS Num, v.SucursalID AS Suc, CONVERT(varchar(19), v.Fecha, 120) AS Fecha, v.OwnerUsuarioID AS Usu, v.Neto, " +
    "RTRIM(v.DocumentoID) AS Doc, " + df + " AS DocFac, COUNT(*) OVER (PARTITION BY " + df + ", s.n, s.u, s.fx) AS g " +
    "FROM " + T + "TvenDevoluciones v WITH (NOLOCK) JOIN " + f + " s ON s.DevolucionID = v.DevolucionID AND s.SucursalID = v.SucursalID " +
    "WHERE " + _adocRango_('v.Fecha', a, b) + " AND " + df + " <> '') z WHERE z.g > 1";
}

function _adocSqlCancelados_(T, d1, d2) {
  var f = _adocFirmaSql_(T, 'TvenPedidosDetalle', 'TvenPedidos', ['PedidoID', 'SucursalID'], 'd.Cantidad', _adocRango_('c.Fecha', d1, d2) + " AND RTRIM(c.Estado) = 'Cancelado'");
  return "SELECT p.RowID, p.PedidoID AS Num, p.SucursalID AS Suc, CONVERT(varchar(19), p.Fecha, 120) AS Fecha, p.ClienteID AS Cli, p.OwnerUsuarioID AS Usu, p.Neto, " +
    "RTRIM(p.DocumentoID) AS Doc, CONVERT(varchar(19), p.MODIFICADO, 120) AS Modificado, s.n " +
    "FROM " + T + "TvenPedidos p WITH (NOLOCK) JOIN " + f + " s ON s.PedidoID = p.PedidoID AND s.SucursalID = p.SucursalID " +
    "WHERE " + _adocRango_('p.Fecha', d1, d2) + " AND RTRIM(p.Estado) = 'Cancelado'";
}

/**
 * Cada cancelado contra los vivos del mismo cliente a ± DIAS_REHECHO: cuántos artículos comparten y cuántos con la misma
 * cantidad. OPTION (HASH JOIN) no es adorno: sin él, un rango de un mes tarda 23 s y uno de un año 2 s, porque con pocos
 * cancelados el servidor elige recorrer los renglones una vez por pareja. Con él, 2–3 s en los dos.
 */
function _adocSqlCanceladosParecidos_(T, d1, d2, a, b) {
  var det = function (donde) {
    return "(SELECT d.PedidoID, d.SucursalID, RTRIM(d.ArticuloID) AS a, CAST(SUM(d.Cantidad) AS decimal(18,4)) AS q FROM " + T + "TvenPedidosDetalle d WITH (NOLOCK) " +
      "JOIN " + T + "TvenPedidos c WITH (NOLOCK) ON c.PedidoID = d.PedidoID AND c.SucursalID = d.SucursalID WHERE " + donde +
      " GROUP BY d.PedidoID, d.SucursalID, RTRIM(d.ArticuloID))";
  };
  var dia = "CONVERT(varchar(8), c.Fecha, 112)";
  return "SELECT z.rc, z.rv, z.Num, z.Suc, z.Fecha, z.Cli, z.Usu, z.Estado, z.Neto, z.Doc, z.comunes, z.iguales, " +
    "(SELECT COUNT(DISTINCT RTRIM(x.ArticuloID)) FROM " + T + "TvenPedidosDetalle x WITH (NOLOCK) WHERE x.PedidoID = z.Num AND x.SucursalID = z.Suc) AS nv FROM (" +
    "SELECT c.RowID AS rc, v.RowID AS rv, v.PedidoID AS Num, v.SucursalID AS Suc, CONVERT(varchar(19), v.Fecha, 120) AS Fecha, v.ClienteID AS Cli, v.OwnerUsuarioID AS Usu, " +
    "RTRIM(v.Estado) AS Estado, v.Neto, RTRIM(v.DocumentoID) AS Doc, COUNT(*) AS comunes, SUM(CASE WHEN dc.q = dv.q THEN 1 ELSE 0 END) AS iguales " +
    "FROM " + T + "TvenPedidos c WITH (NOLOCK) " +
    "JOIN " + T + "TvenPedidos v WITH (NOLOCK) ON v.ClienteID = c.ClienteID AND v.Fecha >= DATEADD(day, -" + ADOC.DIAS_REHECHO + ", " + dia + ") " +
    "AND v.Fecha < DATEADD(day, " + (ADOC.DIAS_REHECHO + 1) + ", " + dia + ") AND RTRIM(v.Estado) <> 'Cancelado' AND " + _adocRango_('v.Fecha', a, b) + " " +
    "JOIN " + det(_adocRango_('c.Fecha', d1, d2) + " AND RTRIM(c.Estado) = 'Cancelado'") + " dc ON dc.PedidoID = c.PedidoID AND dc.SucursalID = c.SucursalID " +
    "JOIN " + det(_adocRango_('c.Fecha', a, b) + " AND RTRIM(c.Estado) <> 'Cancelado'") + " dv ON dv.PedidoID = v.PedidoID AND dv.SucursalID = v.SucursalID AND dv.a = dc.a " +
    "WHERE " + _adocRango_('c.Fecha', d1, d2) + " AND RTRIM(c.Estado) = 'Cancelado' " +
    "GROUP BY c.RowID, v.RowID, v.PedidoID, v.SucursalID, v.Fecha, v.ClienteID, v.OwnerUsuarioID, v.Estado, v.Neto, v.DocumentoID) z OPTION (HASH JOIN)";
}

/** Cancelados de tres renglones o más con un vivo de OTRO cliente y la misma firma, a ± un día. */
function _adocSqlCanceladosOtroCliente_(T, d1, d2, a, b) {
  var fc = _adocFirmaSql_(T, 'TvenPedidosDetalle', 'TvenPedidos', ['PedidoID', 'SucursalID'], 'd.Cantidad', _adocRango_('c.Fecha', d1, d2) + " AND RTRIM(c.Estado) = 'Cancelado'");
  var fv = _adocFirmaSql_(T, 'TvenPedidosDetalle', 'TvenPedidos', ['PedidoID', 'SucursalID'], 'd.Cantidad', _adocRango_('c.Fecha', a, b) + " AND RTRIM(c.Estado) <> 'Cancelado'");
  return "SELECT c.RowID AS rc, v.RowID AS rv, v.PedidoID AS Num, v.SucursalID AS Suc, CONVERT(varchar(19), v.Fecha, 120) AS Fecha, v.ClienteID AS Cli, v.OwnerUsuarioID AS Usu, " +
    "RTRIM(v.Estado) AS Estado, v.Neto, RTRIM(v.DocumentoID) AS Doc " +
    "FROM " + T + "TvenPedidos c WITH (NOLOCK) JOIN " + fc + " sc ON sc.PedidoID = c.PedidoID AND sc.SucursalID = c.SucursalID " +
    "JOIN " + fv + " sv ON sv.n = sc.n AND sv.u = sc.u AND sv.fx = sc.fx " +
    "JOIN " + T + "TvenPedidos v WITH (NOLOCK) ON v.PedidoID = sv.PedidoID AND v.SucursalID = sv.SucursalID " +
    "WHERE " + _adocRango_('c.Fecha', d1, d2) + " AND RTRIM(c.Estado) = 'Cancelado' AND sc.n >= " + ADOC.RENGLONES_OTRO_CLIENTE + " " +
    "AND v.ClienteID <> c.ClienteID AND ABS(DATEDIFF(day, c.Fecha, v.Fecha)) <= " + ADOC.DIAS_OTRO_CLIENTE;
}

function _adocSqlOrdenesDespacho_(T, docs) {
  return "SELECT RTRIM(c.DocumentoID) AS Doc, RTRIM(ISNULL(c.Estado, '')) AS EstadoOD, CONVERT(varchar(19), c.Inicio, 120) AS Inicio, CONVERT(varchar(19), c.Confirmada, 120) AS Confirmada, " +
    "CONVERT(varchar(19), c.Facturada, 120) AS Facturada FROM " + T + "TvenPedidosConfirmados c WITH (NOLOCK) WHERE c.DocumentoID IN (" + _adocLista_(docs) + ")";
}

/** Lo que el rastro dice que se creó en el rango y ya no existe, con sus vecinos de numeración. */
function _adocSqlBorrados_(T, d1, d2) {
  var uno = function (tabla, llave, t) {
    return "SELECT '" + t + "' AS t, r.RowID, r.UsuarioID AS Usu, CONVERT(varchar(19), r.Fecha, 120) AS Fecha, " +
      "(SELECT TOP 1 CAST(x." + llave + " AS varchar(30)) + '|' + CAST(x.SucursalID AS varchar(10)) FROM " + T + tabla + " x WITH (NOLOCK) WHERE x.RowID < r.RowID ORDER BY x.RowID DESC) AS Antes, " +
      "(SELECT TOP 1 CAST(x." + llave + " AS varchar(30)) FROM " + T + tabla + " x WITH (NOLOCK) WHERE x.RowID > r.RowID ORDER BY x.RowID) AS Despues " +
      "FROM " + T + "TsysRows r WITH (NOLOCK) WHERE r.Tabla = '" + tabla + "' AND r.RowEstadoID = 1 AND " + _adocRango_('r.Fecha', d1, d2) + " " +
      "AND NOT EXISTS (SELECT 1 FROM " + T + tabla + " f WITH (NOLOCK) WHERE f.RowID = r.RowID)";
  };
  return uno('TvenFacturas', 'FacturaID', 'F') + " UNION ALL " + uno('TvenDevoluciones', 'DevolucionID', 'V') + " UNION ALL " + uno('TvenFacturasEnvios', 'EnvioID', 'E');
}

/**
 * El programa que tenía abierto quien creó cada documento borrado: su último acceso en la media hora anterior. Va aparte y
 * con la hora escrita: como subconsulta de los borrados tardaba 11 s; así, 0.1 s por documento.
 */
function _adocSqlProgramas_(T, borrados) {
  return borrados.map(function (r, i) {
    var hasta = String(r.Fecha).substring(0, 19);
    var desde = new Date(_adocT_(hasta) - ADOC.MIN_PROGRAMA * 60000).toISOString().substring(0, 19).replace('T', ' ');
    return "SELECT " + i + " AS i, (SELECT TOP 1 RTRIM(a.Titulo) FROM " + T + "TsysAccesos a WITH (NOLOCK) WHERE a.UsuarioID = " + parseInt(r.Usu, 10) +
      " AND a.Fecha <= '" + hasta + "' AND a.Fecha >= '" + desde + "' ORDER BY a.Fecha DESC) AS Programa";
  }).join(" UNION ALL ");
}

function _adocSqlPedidosFacturas_(T, docs) {
  return "SELECT RTRIM(pf.DocumentoIDPedido) AS p, RTRIM(pf.DocumentoIDFactura) AS f FROM " + T + "TvenPedidosFacturas pf WITH (NOLOCK) WHERE pf.DocumentoIDPedido IN (" + _adocLista_(docs) + ")";
}

/** De cada factura: su monto, estado, fecha y dueño ('F'); sus devoluciones ('D') y sus notas de crédito ('N'), con fecha y monto. */
function _adocSqlFacturasYCorrecciones_(T, docs) {
  var lista = _adocLista_(docs);
  var clave = "CAST(f.SucursalID AS varchar(10)) + CAST(f.FacturaID AS varchar(20))";
  var fecha = function (c) { return "CONVERT(varchar(19), " + c + ", 120) AS Fecha"; };
  return "SELECT 'F' AS t, RTRIM(f.DocumentoID) AS Doc, f.Neto AS Neto, RTRIM(f.Estado) AS Estado, " + fecha('f.Fecha') + ", f.OwnerUsuarioID AS Usu, '' AS Ref " +
    "FROM " + T + "TvenFacturas f WITH (NOLOCK) WHERE f.DocumentoID IN (" + lista + ") " +
    "UNION ALL SELECT 'D' AS t, RTRIM(v.DocumentoIDFactura) AS Doc, v.Neto AS Neto, '' AS Estado, " + fecha('v.Fecha') + ", v.OwnerUsuarioID AS Usu, RTRIM(v.DocumentoID) AS Ref " +
    "FROM " + T + "TvenDevoluciones v WITH (NOLOCK) WHERE v.DocumentoIDFactura IN (" + lista + ") " +
    "UNION ALL SELECT 'N' AS t, RTRIM(f.DocumentoID) AS Doc, n.Creditos AS Neto, '' AS Estado, " + fecha('n.Fecha') + ", 0 AS Usu, '' AS Ref FROM " + T + "TcliTransacciones n WITH (NOLOCK) " +
    "JOIN " + T + "TvenFacturas f WITH (NOLOCK) ON RTRIM(CAST(n.FacturaID AS varchar(30))) = " + clave + " " +
    "WHERE f.DocumentoID IN (" + lista + ") AND RTRIM(n.TipoTransaccion) = 'Nota de Credito'";
}

/** Los renglones de los candidatos, sumados por artículo. `ids` = { P: [RowID], F: [...], X: [...], R: [...], V: [...] }. */
function _adocSqlRenglones_(T, t, ids) {
  var F = {
    P: ['TvenPedidosDetalle', 'TvenPedidos', ['PedidoID', 'SucursalID'], 'd.Cantidad'],
    F: ['TvenFacturasDetalle', 'TvenFacturas', ['FacturaID', 'SucursalID'], 'd.Cantidad'],
    X: ['TinvTransaccionesDetalle', 'TinvTransacciones', ['TransaccionID', 'ClaseMovimientoID'], 'd.Cantidad'],
    R: ['TsupRecepcionMercanciasDetalle', 'TsupRecepcionMercancias', ['RecepcionID'], 'd.Cantidad + ISNULL(d.CantidadOferta, 0)'],
    V: ['TvenDevolucionesDetalle', 'TvenDevoluciones', ['DevolucionID', 'SucursalID'], 'd.Cantidad']
  }[t];
  var on = F[2].map(function (k) { return 'c.' + k + ' = d.' + k; }).join(' AND ');
  return "SELECT '" + t + "' AS t, c.RowID AS r, RTRIM(d.ArticuloID) AS a, CAST(SUM(" + F[3] + ") AS decimal(18,4)) AS q FROM " + T + F[0] + " d WITH (NOLOCK) " +
    "JOIN " + T + F[1] + " c WITH (NOLOCK) ON " + on + " WHERE c.RowID IN (" + ids.join(',') + ") GROUP BY c.RowID, RTRIM(d.ArticuloID)";
}

function _adocSqlRastro_(T, tabla, t, ids) {
  return "SELECT '" + t + "' AS t, RowID AS r, UsuarioID AS Usu, CONVERT(varchar(19), Fecha, 120) AS Fecha FROM " + T + "TsysRows WITH (NOLOCK) " +
    "WHERE Tabla = '" + tabla + "' AND RowEstadoID = 1 AND RowID IN (" + ids.join(',') + ")";
}

function _adocSqlNombres_(T, ids) {
  var partes = [];
  var k = function (o) { return Object.keys(o); };
  if (k(ids.C).length) partes.push("SELECT 'C' AS t, CAST(ClienteID AS varchar(60)) AS k, RTRIM(Nombre) AS n FROM " + T + "TcliClientes WITH (NOLOCK) WHERE ClienteID IN (" + _adocLista_(k(ids.C)) + ")");
  if (k(ids.P).length) partes.push("SELECT 'P' AS t, CAST(ProveedorID AS varchar(60)) AS k, RTRIM(Nombre) AS n FROM " + T + "TsupProveedores WITH (NOLOCK) WHERE ProveedorID IN (" + _adocLista_(k(ids.P)) + ")");
  if (k(ids.U).length) partes.push("SELECT 'U' AS t, CAST(UsuarioID AS varchar(60)) AS k, RTRIM(UsuarioLogin) AS n FROM " + T + "TsysUsuarios WITH (NOLOCK) WHERE UsuarioID IN (" + _adocLista_(k(ids.U)) + ")");
  if (k(ids.A).length) partes.push("SELECT 'A' AS t, CAST(RTRIM(ArticuloID) AS varchar(60)) AS k, RTRIM(Nombre) AS n FROM " + T + "TinvArticulos WITH (NOLOCK) WHERE ArticuloID IN (" + _adocLista_(k(ids.A)) + ")");
  if (k(ids.K).length) partes.push("SELECT 'K' AS t, CAST(ClaseMovimientoID AS varchar(60)) AS k, RTRIM(Nombre) AS n FROM " + T + "TinvClaseMovimientos WITH (NOLOCK) WHERE ClaseMovimientoID IN (" + _adocLista_(k(ids.K)) + ")");
  return partes.join(" UNION ALL ");
}

/** Los códigos hijos, con su padre y el factor que los lleva a unidades del padre. */
function _adocSqlDependientes_(T) {
  return "SELECT RTRIM(ArticuloID) AS a, RTRIM(MasterID) AS m, Factor AS f FROM " + T + "TinvArticulosDependientes WITH (NOLOCK) ORDER BY RowID";
}

/**
 * Los renglones de ajuste (las clases de ADOC.AJUSTE) de unos artículos desde una fecha, con la transacción que los
 * hizo. Una toma física no tiene transacción: su Tx no llega.
 */
function _adocSqlAjustes_(T, desde, codigos) {
  return "SELECT d.AlmacenID AS Alm, RTRIM(d.ArticuloID) AS a, CONVERT(varchar(19), d.MODIFICADO, 120) AS Fecha, d.ClaseMovimientoID AS Clase, " +
    "CAST(d.Cantidad AS decimal(18,4)) AS q, d.MovimientoID AS Mov, m.Documento AS Num, m.SucursalID AS Suc, t.RowID AS Tx " +
    "FROM " + T + "TinvMovimientosDetalle d WITH (NOLOCK) JOIN " + T + "TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID " +
    "LEFT JOIN " + T + "TinvTransacciones t WITH (NOLOCK) ON t.TransaccionID = m.Documento AND t.SucursalID = m.SucursalID AND t.ClaseMovimientoID = d.ClaseMovimientoID " +
    "AND ABS(DATEDIFF(day, t.Fecha, d.MODIFICADO)) <= " + ADOC.DIAS_GUARDA_AJUSTE + " " +
    "WHERE d.ClaseMovimientoID IN (" + Object.keys(ADOC.AJUSTE).join(', ') + ") AND d.MODIFICADO >= '" + desde + "' " +
    "AND d.AlmacenID NOT IN (" + ADOC.ALMACENES_FUERA + ") AND d.ArticuloID IN (" + _adocLista_(codigos) + ")";
}

/** De las transacciones de ajuste: su observación ('O') y, del rastro, quién las creó ('Q'). */
function _adocSqlAjustesQuien_(T, ids) {
  return "SELECT 'O' AS t, RowID AS r, 0 AS Usu, '' AS Fecha, LEFT(RTRIM(ISNULL(Observacion, '')), " + ADOC.MAX_OBS + ") AS Obs FROM " + T + "TinvTransacciones WITH (NOLOCK) " +
    "WHERE RowID IN (" + ids.join(',') + ") " +
    "UNION ALL SELECT 'Q' AS t, RowID AS r, UsuarioID AS Usu, CONVERT(varchar(19), Fecha, 120) AS Fecha, '' AS Obs FROM " + T + "TsysRows WITH (NOLOCK) " +
    "WHERE Tabla = 'TinvTransacciones' AND RowEstadoID = 1 AND RowID IN (" + ids.join(',') + ")";
}

/** El nombre y la unidad de medida de unos artículos. */
function _adocSqlArticulos_(T, codigos) {
  return "SELECT RTRIM(a.ArticuloID) AS k, RTRIM(a.Nombre) AS n, RTRIM(ISNULL(med.Nombre, '')) AS u FROM " + T + "TinvArticulos a WITH (NOLOCK) " +
    "LEFT JOIN " + T + "TinvMedidas med WITH (NOLOCK) ON med.MedidaID = a.MedidaID WHERE a.ArticuloID IN (" + _adocLista_(codigos) + ")";
}

/** El nombre de entrada de unos usuarios. Nunca las columnas de clave. */
function _adocSqlLogins_(T, ids) {
  return "SELECT UsuarioID AS k, RTRIM(UsuarioLogin) AS n FROM " + T + "TsysUsuarios WITH (NOLOCK) WHERE UsuarioID IN (" + ids.join(',') + ")";
}

/**
 * Lo que hizo cada documento de los duplicados: una fila por cada cosa que hizo (columna e), y una fila 'Doc' por cada
 * documento que existe. t es la clase de documento:
 *   'F' factura (k = su DocumentoID): Inv salió del kardex · Cli cargo en la cuenta del cliente · Cob cobro aplicado ·
 *       Abierto su comprobante fiscal quedó sin cerrar (la factura se guardó a medias).
 *   'D' devolución de una de esas facturas (Fac = la factura): Inv entró al kardex · Cli crédito en la cuenta del cliente.
 *   'N' nota de crédito de una de esas facturas (Fac = la factura; k = su número): siempre acredita al cliente.
 *   'V' devolución duplicada (k = su DocumentoID): Inv y Cli como 'D'.
 *   'X' transacción de inventario (k = su RowID): Inv llegó al kardex con su clase.
 *   'R' recepción (k = su RowID): Inv entró al kardex · Cli cargo en la cuenta del proveedor.
 * Las llaves, medidas contra el SIC el 13/11/2026: el kardex de una factura es TinvMovimientos con Documento = sucursal
 * seguida del número; el cargo, TcliMovimientosCuentas con su DocumentoID, que no tiene índice: se busca por la fecha
 * (sí lo tiene) y ahí por el documento; el cobro, el detalle de la cuenta con ReferenciaID = sucursal + número en un
 * «RECIBO DE INGRESO»; el comprobante, TconDocumentosFiscales por su clase (ClaseNCFID) y el documento, que es su índice.
 * Va como filtros unidos y no como columnas calculadas: así son 1.6 s para el año; con CASE WHEN EXISTS en el SELECT,
 * el servidor elegía otro plan y tardaba 14.5 s.
 */
function _adocSqlEfectos_(T, F, V, X, R) {
  var partes = [];
  var ref = "CAST(f.SucursalID AS varchar(10)) + CAST(f.FacturaID AS varchar(20))";
  var enCuenta = function (doc, fecha) {
    return "EXISTS (SELECT 1 FROM " + T + "TcliMovimientosCuentas c WITH (NOLOCK) WHERE c.Fecha >= DATEADD(day, -1, " + fecha + ") AND c.Fecha < DATEADD(day, 4, " + fecha + ") " +
      "AND c.DocumentoID = " + doc + ")";
  };
  var factura = function (e, cond) {
    return "SELECT 'F' AS t, '" + e + "' AS e, RTRIM(f.DocumentoID) AS k, RTRIM(f.Estado) AS Estado, '' AS Fac FROM " + T + "TvenFacturas f WITH (NOLOCK) " +
      "WHERE f.DocumentoID IN (" + _adocLista_(F) + ")" + (cond ? " AND " + cond : "");
  };
  var devolucion = function (t, e, donde, cond) {
    return "SELECT '" + t + "' AS t, '" + e + "' AS e, RTRIM(v.DocumentoID) AS k, '' AS Estado, RTRIM(v.DocumentoIDFactura) AS Fac FROM " + T + "TvenDevoluciones v WITH (NOLOCK) " +
      "WHERE " + donde + (cond ? " AND " + cond : "");
  };
  var entro = "(EXISTS (SELECT 1 FROM " + T + "TinvMovimientos m WITH (NOLOCK) WHERE m.DocumentoID = v.DocumentoID AND m.SucursalID = v.SucursalID) " +
    "OR EXISTS (SELECT 1 FROM " + T + "TinvMovimientos m WITH (NOLOCK) WHERE m.Documento = CAST(CAST(v.SucursalID AS varchar(10)) + CAST(v.DevolucionID AS varchar(20)) AS bigint) " +
    "AND m.SucursalID = v.SucursalID))";
  var devoluciones = function (t, donde) {
    return [devolucion(t, 'Doc', donde), devolucion(t, 'Inv', donde, entro), devolucion(t, 'Cli', donde, enCuenta('v.DocumentoID', 'v.Fecha'))];
  };
  if (F.length) {
    partes.push(factura('Doc'),
      factura('Inv', "EXISTS (SELECT 1 FROM " + T + "TinvMovimientos m WITH (NOLOCK) WHERE m.Documento = CAST(" + ref + " AS bigint) AND m.SucursalID = f.SucursalID)"),
      factura('Cli', enCuenta('f.DocumentoID', 'f.Fecha')),
      factura('Cob', "EXISTS (SELECT 1 FROM " + T + "TcliMovimientosCuentasDetalle d WITH (NOLOCK) JOIN " + T + "TcliMovimientosCuentas c WITH (NOLOCK) ON c.MovimientoID = d.MovimientoID " +
        "WHERE d.ReferenciaID = " + ref + " AND c.Descripcion IN ('RECIBO DE INGRESO', 'EFECTIVO-C'))"),
      factura('Abierto', "EXISTS (SELECT 1 FROM " + T + "TconDocumentosFiscales x WITH (NOLOCK) WHERE x.ComprobanteID = f.ClaseNCFID AND x.DocumentoID = f.DocumentoID " +
        "AND x.Tabla = 'TvenFacturas' AND x.ClaseGastoID IS NULL)"));
    partes = partes.concat(devoluciones('D', "v.DocumentoIDFactura IN (" + _adocLista_(F) + ")"));
    partes.push("SELECT 'N' AS t, 'Doc' AS e, RTRIM(CAST(n.TransaccionID AS varchar(20))) AS k, '' AS Estado, RTRIM(f.DocumentoID) AS Fac " +
      "FROM " + T + "TcliTransacciones n WITH (NOLOCK) JOIN " + T + "TvenFacturas f WITH (NOLOCK) ON n.FacturaID = " + ref + " " +
      "WHERE f.DocumentoID IN (" + _adocLista_(F) + ") AND n.TipoTransaccion = 'Nota de Credito'");
  }
  if (V.length) partes = partes.concat(devoluciones('V', "v.DocumentoID IN (" + _adocLista_(V) + ")"));
  if (X.length) {
    var tx = function (e, cond) {
      return "SELECT 'X' AS t, '" + e + "' AS e, CAST(t.RowID AS varchar(20)) AS k, RTRIM(t.Estado) AS Estado, '' AS Fac FROM " + T + "TinvTransacciones t WITH (NOLOCK) " +
        "WHERE t.RowID IN (" + X.join(',') + ")" + (cond ? " AND " + cond : "");
    };
    partes.push(tx('Doc'), tx('Inv', "EXISTS (SELECT 1 FROM " + T + "TinvMovimientos m WITH (NOLOCK) JOIN " + T + "TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID " +
      "WHERE m.Documento = t.TransaccionID AND m.SucursalID = t.SucursalID AND d.ClaseMovimientoID = t.ClaseMovimientoID " +
      "AND m.Fecha >= DATEADD(day, -" + ADOC.DIAS_GUARDA_AJUSTE + ", t.Fecha) AND m.Fecha < DATEADD(day, " + (ADOC.DIAS_GUARDA_AJUSTE + 1) + ", t.Fecha))"));
  }
  if (R.length) {
    var rec = function (e, cond) {
      return "SELECT 'R' AS t, '" + e + "' AS e, CAST(r.RowID AS varchar(20)) AS k, RTRIM(r.Estado) AS Estado, '' AS Fac FROM " + T + "TsupRecepcionMercancias r WITH (NOLOCK) " +
        "WHERE r.RowID IN (" + R.join(',') + ")" + (cond ? " AND " + cond : "");
    };
    partes.push(rec('Doc'),
      rec('Inv', "EXISTS (SELECT 1 FROM " + T + "TinvMovimientos m WITH (NOLOCK) WHERE m.Documento = r.RecepcionID AND m.SucursalID = r.SucursalID AND m.Descripcion LIKE 'RECEPCION%')"),
      rec('Cli', "EXISTS (SELECT 1 FROM " + T + "TsupMovimientosCuentas s WITH (NOLOCK) WHERE s.Documento = r.RecepcionID AND s.ProveedorID = r.ProveedorID AND s.Descripcion LIKE 'RECEPCION%')"));
  }
  return partes.join(" UNION ALL ");
}


// ══════════════════════════ Una empresa ════════════════════════════════════

/**
 * Audita una empresa en el rango. Devuelve { casos, cancelados, fuera }.
 * Va por fases para hacer pocas consultas: candidatos, enlaces, renglones,
 * rastro; con todo en la mano se arman los casos, y al final los nombres.
 */
function _adocEmpresa_(emp, db, desde, hasta, ctxGlobal) {
  var T = db + '.dbo.';
  var ctx = { emp: emp, ids: { C: {}, P: {}, U: {}, A: {}, K: {} }, consultas: 0, ms: 0 };
  var d1 = _adocYmd_(desde), d2 = _adocYmd_(_adocSumar_(hasta, 1));
  var enRango = function (fecha) { var d = _adocDia_(fecha); return d >= desde && d <= hasta; };
  var q = function (sql) { return _adocSql_(sql, ctx); };
  var fuera = { decimales: 0, pedidosGemelosSinDobleFactura: 0, coincidenciaDeSuma: 0 };

  // ── Fase 1 · candidatos ──────────────────────────────────────────────────
  var generico = { P: {}, F: {} };
  q(_adocSqlGenericos_(T, _adocYmd_(_adocSumar_(hasta, -364)), d2)).forEach(function (r) {
    if (r.t === 'G') { generico.P[r.Cli] = 1; generico.F[r.Cli] = 1; } else generico[r.t][r.Cli] = 1;
  });

  var P = q(_adocSqlPedidosGemelos_(T, d1, d2, Object.keys(generico.P)));
  var Fa = q(_adocSqlFacturasGemelas_(T, d1, d2, Object.keys(generico.F)));
  var X = q(_adocSqlTransacciones_(T, _adocYmd_(_adocSumar_(desde, -ADOC.DIAS_REVERSO)), _adocYmd_(_adocSumar_(hasta, ADOC.DIAS_REVERSO + 1))));
  var N = q(_adocSqlRecepcionesNcf_(T, _adocYmd_(_adocSumar_(desde, -ADOC.DIAS_ATRAS)), d2));
  var M = q(_adocSqlRecepcionesReescritas_(T, d1, d2));
  var V = q(_adocSqlDevolucionesGemelas_(T, _adocYmd_(_adocSumar_(desde, -ADOC.DIAS_ATRAS)), d2));
  var C = q(_adocSqlCancelados_(T, d1, d2));
  var a3 = _adocYmd_(_adocSumar_(desde, -ADOC.DIAS_REHECHO)), b3 = _adocYmd_(_adocSumar_(hasta, ADOC.DIAS_REHECHO + 1));
  var CP = C.length ? q(_adocSqlCanceladosParecidos_(T, d1, d2, a3, b3)) : [];
  var CO = C.length ? q(_adocSqlCanceladosOtroCliente_(T, d1, d2, a3, b3)) : [];
  var B = q(_adocSqlBorrados_(T, d1, d2));
  var conUsuario = B.filter(function (r) { return r.Usu !== undefined && r.Usu !== '' && r.Fecha; }).slice(0, ADOC.MAX_PROGRAMAS);
  if (conUsuario.length) q(_adocSqlProgramas_(T, conUsuario)).forEach(function (r) { if (r.Programa) conUsuario[parseInt(r.i, 10)].Programa = r.Programa; });

  // Grupos de NCF y de devolución: solo los que tocan el rango.
  var gruposDe = function (filas, llave) {
    var g = {};
    filas.forEach(function (r) { var k = llave(r); (g[k] = g[k] || []).push(r); });
    return Object.keys(g).map(function (k) { return g[k]; }).filter(function (xs) { return xs.length > 1 && xs.some(function (r) { return enRango(r.Fecha); }); });
  };
  var gruposN = gruposDe(N, function (r) { return r.Prov + '|' + r.NCF; });
  var gruposV = gruposDe(V, function (r) { return r.DocFac; });

  // Recepciones reescritas: las que tienen una modificación tardía dentro del rango.
  var recM = {};
  M.forEach(function (r) {
    var x = recM[r.RowID] = recM[r.RowID] || { cab: r, mods: {}, creada: r.Creada, creo: r.Creo };
    if (r.Creada < x.creada) { x.creada = r.Creada; x.creo = r.Creo; }
    x.mods[r.Modificada + '|' + r.Modifico] = { fecha: r.Modificada, usu: r.Modifico };
  });
  var listaM = Object.keys(recM).map(function (k) {
    var x = recM[k];
    x.mods = Object.keys(x.mods).map(function (m) { return x.mods[m]; })
      .filter(function (m) { return _adocT_(m.fecha) - _adocT_(x.creada) >= 86400000; })
      .sort(function (a, b) { return a.fecha < b.fecha ? -1 : 1; });
    return x;
  }).filter(function (x) { return x.mods.some(function (m) { return enRango(m.fecha); }); });
  var aut = [];
  if (listaM.length) {
    var mn = null, mx = null;
    listaM.forEach(function (x) { x.mods.forEach(function (m) { if (!mn || m.fecha < mn) mn = m.fecha; if (!mx || m.fecha > mx) mx = m.fecha; }); });
    var antes = new Date(_adocT_(mn) - ADOC.MIN_AUT_ANTES * 60000).toISOString().substring(0, 19).replace('T', ' ');
    var despues = new Date(_adocT_(mx) + ADOC.MIN_AUT_DESPUES * 60000).toISOString().substring(0, 19).replace('T', ' ');
    aut = q(_adocSqlAutorizaciones_(T, antes, despues)).map(function (r) { return _adocT_(r.Fecha); }).sort(function (a, b) { return a - b; });
  }

  // El mejor reemplazo de cada cancelado: el más parecido en artículo y cantidad; a igualdad, en artículos.
  var cancelado = {};
  C.forEach(function (c) { cancelado[c.RowID] = { cab: c, n: parseInt(c.n, 10) || 0, mejor: null, otro: null }; });
  CP.forEach(function (r) {
    var c = cancelado[r.rc];
    if (!c) return;
    var nv = parseInt(r.nv, 10) || 0, comunes = parseInt(r.comunes, 10) || 0, iguales = parseInt(r.iguales, 10) || 0;
    var jp = iguales / (c.n + nv - iguales), ja = comunes / (c.n + nv - comunes);
    if (!c.mejor || jp > c.mejor.jp || (jp === c.mejor.jp && ja > c.mejor.ja) || (jp === c.mejor.jp && ja === c.mejor.ja && parseInt(r.rv, 10) < parseInt(c.mejor.v.rv, 10))) {
      c.mejor = { jp: jp, ja: ja, v: r };
    }
  });
  CO.forEach(function (r) {
    var c = cancelado[r.rc];
    if (c && !(c.mejor && c.mejor.jp === 1) && (!c.otro || parseInt(r.rv, 10) < parseInt(c.otro.rv, 10))) c.otro = r;
  });

  // ── Fase 2 · enlaces ─────────────────────────────────────────────────────
  var docsPed = _adocUnicos_(P.map(function (r) { return r.Doc; }).concat(
    Object.keys(cancelado).map(function (k) { var c = cancelado[k]; return c.mejor && c.mejor.ja >= ADOC.PARECIDO ? c.mejor.v.Doc : ''; }),
    Object.keys(cancelado).map(function (k) { return cancelado[k].otro ? cancelado[k].otro.Doc : ''; })));
  var facturasDe = {};
  if (docsPed.length) {
    _adocPorTrozos_(docsPed, function (trozo) { return _adocSqlPedidosFacturas_(T, trozo); }, ctx)
      .forEach(function (r) { var xs = facturasDe[r.p] = facturasDe[r.p] || []; if (xs.indexOf(r.f) < 0) xs.push(r.f); });
  }
  var docsFac = _adocUnicos_(Fa.map(function (r) { return r.Doc; }).concat(
    [].concat.apply([], Object.keys(facturasDe).map(function (k) { return facturasDe[k]; })),
    [].concat.apply([], gruposV.map(function (g) { return g.map(function (r) { return r.DocFac; }); }))));
  var factura = {}, corregida = {}, correccion = {}, devuelto = {}, acreditado = {};
  if (docsFac.length) {
    _adocPorTrozos_(docsFac, function (trozo) { return _adocSqlFacturasYCorrecciones_(T, trozo); }, ctx).forEach(function (r) {
      if (r.t === 'F') { factura[r.Doc] = { neto: _adocNum_(r.Neto), estado: r.Estado || '', fecha: r.Fecha || '', usu: r.Usu }; return; }
      // La devolución manda sobre la nota de crédito; de cada clase, la primera.
      var clase = r.t === 'D' ? 'devolución' : 'nota de crédito', ya = correccion[r.Doc];
      if (r.t === 'D') devuelto[r.Doc] = (devuelto[r.Doc] || 0) + _adocNum_(r.Neto); else acreditado[r.Doc] = (acreditado[r.Doc] || 0) + _adocNum_(r.Neto);
      if (r.t === 'D' || !corregida[r.Doc]) corregida[r.Doc] = clase;
      if (!ya || (clase === 'devolución' && ya.tipo !== clase) || (ya.tipo === clase && (r.Fecha || '') < ya.fecha)) {
        correccion[r.Doc] = { tipo: clase, fecha: r.Fecha || '', ref: r.Ref || '' };
      }
    });
  }
  // Una factura queda corregida si se anuló o si lo devuelto o lo acreditado la cubre casi entera. De devolución y nota
  // de crédito se toma la mayor, no la suma: a veces la nota es la cara contable de la misma devolución.
  var anulada = function (f) { return !!factura[f] && factura[f].estado === 'Anulada'; };
  var cubierta = function (f) {
    if (!corregida[f]) return false;
    var x = factura[f];
    return !x || !(x.neto > 0) || Math.max(devuelto[f] || 0, acreditado[f] || 0) >= ADOC.PARTE_CORREGIDA * x.neto;
  };
  var noCubre = function () { return paso('mal', 'La corrección no cubre el duplicado', '', 'Es por menos de lo que se facturó'); };
  var docsCanc = _adocUnicos_(C.map(function (c) { return c.Doc; }));
  var despacho = {};
  if (docsCanc.length) {
    _adocPorTrozos_(docsCanc, function (trozo) { return _adocSqlOrdenesDespacho_(T, trozo); }, ctx).forEach(function (r) { if (!despacho[r.Doc]) despacho[r.Doc] = r; });
  }

  // ── Fase 3 · renglones de los candidatos ─────────────────────────────────
  var quiero = { P: {}, F: {}, X: {}, R: {}, V: {} };
  P.forEach(function (r) { quiero.P[r.RowID] = 1; });
  Fa.forEach(function (r) { quiero.F[r.RowID] = 1; });
  X.forEach(function (r) { quiero.X[r.RowID] = 1; });
  gruposN.forEach(function (g) { g.forEach(function (r) { quiero.R[r.RowID] = 1; }); });
  listaM.forEach(function (x) { quiero.R[x.cab.RowID] = 1; });
  gruposV.forEach(function (g) { g.forEach(function (r) { quiero.V[r.RowID] = 1; }); });
  Object.keys(cancelado).forEach(function (k) {
    var c = cancelado[k];
    var conReemplazo = c.mejor && c.mejor.ja >= ADOC.PARECIDO;
    if (conReemplazo) { quiero.P[k] = 1; quiero.P[c.mejor.v.rv] = 1; }
    if (c.otro) { quiero.P[k] = 1; quiero.P[c.otro.rv] = 1; }
    // El cancelado con orden de despacho es un caso aunque no tenga reemplazo: sus renglones son los productos que enseña.
    if (despacho[c.cab.Doc]) quiero.P[k] = 1;
  });
  var renglones = { P: {}, F: {}, X: {}, R: {}, V: {} };
  Object.keys(quiero).forEach(function (t) {
    var ids = Object.keys(quiero[t]);
    if (!ids.length) return;
    _adocPorTrozos_(ids, function (trozo) { return _adocSqlRenglones_(T, t, trozo); }, ctx).forEach(function (r) {
      var o = renglones[t][r.r] = renglones[t][r.r] || {};
      o[r.a] = _adocNum_(r.q);
    });
  });
  var firma = function (t, rowId) { return renglones[t][rowId] ? _adocFirmaDe_(renglones[t][rowId]) : ADOC_SIN_FIRMA; };

  // ── Fase 4 · el rastro: quién y cuándo creó ──────────────────────────────
  var rastro = { P: {}, X: {}, R: {} };
  var idsRastroP = _adocUnicos_(Object.keys(quiero.P).concat(Object.keys(cancelado)));
  var idsRastroX = Object.keys(quiero.X);
  var anotar = function (r) { var a = rastro[r.t][r.r]; if (!a || r.Fecha < a.fecha) rastro[r.t][r.r] = { fecha: r.Fecha, usu: r.Usu }; };
  if (idsRastroP.length) _adocPorTrozos_(idsRastroP, function (trozo) { return _adocSqlRastro_(T, 'TvenPedidos', 'P', trozo); }, ctx).forEach(anotar);
  if (idsRastroX.length) _adocPorTrozos_(idsRastroX, function (trozo) { return _adocSqlRastro_(T, 'TinvTransacciones', 'X', trozo); }, ctx).forEach(anotar);
  var idsRastroR = _adocUnicos_([].concat.apply([], gruposN.map(function (g) { return g.map(function (r) { return r.RowID; }); })));
  if (idsRastroR.length) _adocPorTrozos_(idsRastroR, function (trozo) { return _adocSqlRastro_(T, 'TsupRecepcionMercancias', 'R', trozo); }, ctx).forEach(anotar);

  // ── Los casos ────────────────────────────────────────────────────────────
  var casos = [];
  // Un caso lleva su trazabilidad: los pasos con hora van en orden; los que no la tienen son la conclusión y van al final.
  // `prod` dice qué documentos del caso tienen renglones: [el número con que sale en la ventana, la clase de documento,
  // su RowID]. Aquí se cambia por los renglones (`productos`: documento → { artículo: cantidad }). `inicio` es el día del
  // primer paso con hora: desde ahí se buscan los ajustes de inventario de esos productos.
  var caso = function (o) {
    o.emp = emp;
    o.id = o.id || (o.alerta + '-' + emp + '-' + o.docs.join('-'));
    var conHora = [], sinHora = [];
    (o.pasos || []).forEach(function (x, i) { if (!x) return; x.i = i; (x.ts ? conHora : sinHora).push(x); });
    conHora.sort(function (a, b) { return a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : a.i - b.i; });
    o.pasos = conHora.concat(sinHora).map(function (x) { delete x.i; return x; });
    o.inicio = _adocDia_(conHora.length ? conHora[0].ts : o.fecha);
    o.productos = {};
    (o.prod || []).forEach(function (x) { var r = renglones[x[1]][x[2]]; if (r && x[0] !== undefined && x[0] !== null) o.productos[String(x[0])] = r; });
    delete o.prod;
    casos.push(o);
    return o;
  };
  var prodDe = function (t, filas, etiqueta) { return filas.map(function (r) { return [r[etiqueta], t, r.RowID]; }); };
  // Las transacciones de un caso de inventario: no salen como «ajuste» de sus propios productos.
  var propiosDe = function (xs) { var o = {}; xs.forEach(function (x) { if (x) o[x.r.Num + '|' + x.r.Suc + '|' + x.clase] = 1; }); return o; };
  // Un paso. t: 'ok' lo anotó el SIC · 'det' lo dedujo el reporte · 'anu' se canceló, se anuló o se volvió a escribir ·
  // 'mal' lo que está mal o sigue sin corregir · 'nada' lo que el SIC no guarda. Los textos no llevan montos.
  var paso = function (t, titulo, ts, detalle, doc, extra) {
    var x = { t: t, titulo: titulo, ts: ts || '', nota: '', detalle: detalle || '', doc: doc === undefined || doc === null ? '' : String(doc) };
    if (extra) Object.keys(extra).forEach(function (k) { x[k] = extra[k]; });
    return x;
  };
  // «Usuario» es quien dice el rastro; «dueño», el del documento cuando el programa no dejó rastro.
  var pasoPedido = function (r, t, titulo, antes) {
    var c = rastro.P[r.RowID];
    return c ? paso(t, titulo, c.fecha, (antes || '') + 'Usuario: ' + _adocUsr_(ctx, c.usu), r.Num)
      : paso(t, titulo, r.Fecha, (antes || '') + 'Dueño: ' + _adocUsr_(ctx, r.Usu) + ' · sin rastro de creación', r.Num);
  };
  var pasoFactura = function (f, titulo, doc) {
    var x = factura[f];
    return paso('ok', titulo, x ? x.fecha : '', x && x.usu ? 'Dueño: ' + _adocUsr_(ctx, x.usu) : '', doc);
  };
  var pasoCorreccion = function (docs) {
    for (var i = 0; i < docs.length; i++) {
      var x = correccion[docs[i]];
      if (x) return paso('ok', 'Se corrigió con ' + x.tipo, x.fecha, (x.ref ? 'Devolución ' + x.ref + ' de' : 'De') + ' la factura ' + docs[i]);
    }
    return paso('ok', 'Ya se corrigió', '', 'Tiene devolución o nota de crédito');
  };
  var sinCorregir = function () { return paso('mal', 'Sin corregir hasta hoy', '', 'No hay devolución ni nota de crédito'); };
  var quienPedido = function (r) {
    var c = rastro.P[r.RowID];
    return c ? 'creado ' + _adocHora_(c.fecha) + ' por ' + _adocUsr_(ctx, c.usu) : 'fecha ' + _adocHora_(r.Fecha) + ' · dueño ' + _adocUsr_(ctx, r.Usu);
  };
  var cuandoPedido = function (r) { var c = rastro.P[r.RowID]; return c ? c.fecha : r.Fecha; };
  var usuPedido = function (r) { var c = rastro.P[r.RowID]; return _adocUsr_(ctx, c ? c.usu : r.Usu); };
  var agrupar = function (filas, llave) {
    var g = {}, orden = [];
    filas.forEach(function (r) { var k = llave(r); if (k === null) return; if (!g[k]) { g[k] = []; orden.push(k); } g[k].push(r); });
    return orden.map(function (k) { return g[k]; }).filter(function (xs) { return xs.length > 1; });
  };
  var corrige = function (docs) { for (var i = 0; i < docs.length; i++) if (corregida[docs[i]]) return corregida[docs[i]]; return ''; };

  // De un cliente genérico, dos documentos iguales solo son un caso si se hicieron casi a la vez. Su grupo del día se
  // parte en tandas: documentos seguidos con SEG_GENERICO segundos o menos entre uno y el siguiente. Solo cuentan las
  // tandas de dos o más; un documento suelto, o dos iguales con horas de por medio, son ventas distintas.
  var tandas = function (grupos, esGenerico) {
    var salida = [];
    grupos.forEach(function (g) {
      if (!esGenerico[g[0].Cli]) { salida.push(g); return; }
      var orden = g.slice().sort(function (a, b) { return a.Fecha < b.Fecha ? -1 : a.Fecha > b.Fecha ? 1 : a.RowID - b.RowID; });
      var tanda = [orden[0]];
      for (var i = 1; i <= orden.length; i++) {
        if (i < orden.length && _adocT_(orden[i].Fecha) - _adocT_(orden[i - 1].Fecha) <= ADOC.SEG_GENERICO * 1000) { tanda.push(orden[i]); continue; }
        if (tanda.length > 1) salida.push(tanda);
        if (i < orden.length) tanda = [orden[i]];
      }
    });
    return salida;
  };
  var notaGenerico = ' Es un cliente genérico: cuenta porque se hicieron casi a la vez.';

  // D1 · pedidos gemelos, los dos con factura
  var candP = P.length;
  var gruposP = agrupar(P, function (r) { var f = firma('P', r.RowID); return f.n ? r.Cli + '|' + _adocDia_(r.Fecha) + '|' + f.clave : null; });
  gruposP.forEach(function (g) { candP -= g.length; });
  tandas(gruposP, generico.P).forEach(function (g) {
    g.forEach(function (r) { r.facturas = facturasDe[r.Doc] || []; r.cuando = cuandoPedido(r); });
    if (g.filter(function (r) { return r.facturas.length; }).length < 2) { fuera.pedidosGemelosSinDobleFactura += 1; return; }
    g.sort(function (a, b) { return a.cuando < b.cuando ? -1 : a.cuando > b.cuando ? 1 : a.RowID - b.RowID; });
    var min = _adocMin_(g[0].cuando, g[g.length - 1].cuando);
    var todas = _adocUnicos_([].concat.apply([], g.map(function (r) { return r.facturas; })));
    var misma = todas.some(function (f) { return g.every(function (r) { return r.facturas.indexOf(f) >= 0; }); });
    var corr = corrige(todas);
    var anuladas = todas.filter(anulada);
    // Los cobros que siguen en pie: pedidos con una factura viva que nada cubre. Con menos de dos, ya no hay duplicado.
    var enPie = g.filter(function (r) { return r.facturas.some(function (f) { return !anulada(f) && !cubierta(f); }); }).length;
    var monto = g.slice(1).reduce(function (s, r) { return s + _adocNum_(r.Neto); }, 0);
    var f0 = firma('P', g[0].RowID), tipo, estado, lectura;
    if (misma) { tipo = 'explicado'; estado = 'MISMA FACTURA'; lectura = 'Los pedidos salieron en la misma factura: no se cobró dos veces. Queda un pedido de más en el sistema.'; }
    else if (enPie < 2) { tipo = 'corregido'; estado = 'CORREGIDO'; lectura = 'Se facturaron por separado y ' + (anuladas.length ? 'una de las facturas se anuló' : 'una de las facturas tiene ' + corr + ' que la cubre') + ': el duplicado ya se corrigió.'; }
    else if (corr) { tipo = 'abierto'; estado = 'CORREGIDO EN PARTE'; lectura = 'Una de las facturas tiene ' + corr + ', pero por menos de lo facturado: el duplicado sigue sin corregir del todo.'; }
    else if (min <= ADOC.MIN_PROBABLE) { tipo = 'abierto'; estado = 'PROBABLE SIN CORREGIR'; lectura = 'Creados con ' + _adocSeparacion_(min) + ' de diferencia y facturados por separado, sin devolución ni nota de crédito: probable duplicado cobrado dos veces.'; }
    else { tipo = 'abierto'; estado = 'A CONFIRMAR'; lectura = 'Creados con ' + _adocSeparacion_(min) + ' de diferencia y facturados por separado, sin devolución ni nota de crédito: puede ser un segundo pedido de verdad.'; }
    if (generico.P[g[0].Cli]) lectura += notaGenerico;
    ctx.ids.C[g[0].Cli] = 1;
    var pasos = g.map(function (r, i) {
      return pasoPedido(r, i ? 'det' : 'ok', 'Pedido ' + r.Num + (i ? ', idéntico' : ' creado'), i ? 'Mismo cliente, mismos productos y cantidades. ' : '');
    });
    if (misma) {
      var juntos = todas.filter(function (f) { return g.every(function (r) { return r.facturas.indexOf(f) >= 0; }); })[0];
      pasos.push(pasoFactura(juntos, 'Salieron juntos en la factura ' + juntos, ''));
      pasos.push(paso('det', 'No se cobró dos veces', '', 'Queda un pedido de más en el sistema'));
    } else {
      g.forEach(function (r) { r.facturas.forEach(function (f) { pasos.push(pasoFactura(f, 'Factura ' + f + ' del pedido ' + r.Num, r.Num)); }); });
      anuladas.forEach(function (f) { pasos.push(paso('anu', 'Factura ' + f + ' anulada', '', 'El SIC no guarda cuándo ni quién la anuló')); });
      if (corr) pasos.push(pasoCorreccion(todas));
      if (enPie >= 2) pasos.push(corr ? noCubre() : sinCorregir());
    }
    caso({
      pasos: pasos, prod: prodDe('P', g, 'Num'),
      efe: misma ? null : { t: 'F', docs: [].concat.apply([], g.map(function (r) { return r.facturas.map(function (f) { return [f, 'Factura ' + f + ' (pedido ' + r.Num + ')']; }); })) },
      revisar: misma ? 'Cancelar el pedido que sobra.' : enPie < 2 ? 'Nada: ya se corrigió.' : corr ? 'Confirmar con ventas si falta devolver el resto.'
        : 'Confirmar con ventas si el cliente pidió dos veces o se le cobró doble.',
      alerta: 'D1', fecha: _adocDia_(g[0].Fecha), suc: g[0].Suc, quien: '{{C:' + g[0].Cli + '}}', docs: g.map(function (r) { return r.Num; }), monto: monto,
      separacion: _adocSeparacion_(min), usuarios: _adocUnicos_(g.map(usuPedido)), tipo: tipo, estado: estado, lectura: lectura,
      contenido: f0.n + ' renglones: ' + _adocContenido_(f0, 3, ctx),
      detalle: g.map(function (r) { return 'Pedido ' + r.Num + ' (suc. ' + r.Suc + ') · ' + quienPedido(r) + ' · ' + (r.Estado || 'sin estado') + ' · factura ' + (r.facturas.join(', ') || '—'); })
    });
  });
  fuera.coincidenciaDeSuma += Math.max(0, candP);

  // D3 · facturas gemelas
  tandas(agrupar(Fa, function (r) { var f = firma('F', r.RowID); return f.n ? r.Cli + '|' + _adocDia_(r.Fecha) + '|' + f.clave : null; }), generico.F).forEach(function (g) {
    g.sort(function (a, b) { return a.Fecha < b.Fecha ? -1 : a.Fecha > b.Fecha ? 1 : a.RowID - b.RowID; });
    var min = _adocMin_(g[0].Fecha, g[g.length - 1].Fecha);
    var corr = corrige(g.map(function (r) { return r.Doc; }));
    var peds = g.map(function (r) { return r.Ped; }).filter(function (p) { return p && p !== '0'; });
    var monto = g.slice(1).reduce(function (s, r) { return s + _adocNum_(r.Neto); }, 0);
    var f0 = firma('F', g[0].RowID), tipo, estado, lectura;
    // Las facturas que siguen en pie sin nada que las cubra. Con menos de dos, ya no hay duplicado.
    var enPie = g.filter(function (r) { return !cubierta(r.Doc); }).length;
    if (enPie < 2) { tipo = 'corregido'; estado = 'CORREGIDO'; lectura = 'Una de las facturas tiene ' + corr + ' que la cubre: duplicado ya corregido.'; }
    else if (corr) { tipo = 'abierto'; estado = 'CORREGIDO EN PARTE'; lectura = 'Una de las facturas tiene ' + corr + ', pero por menos de lo facturado: el duplicado sigue sin corregir del todo.'; }
    else if (peds.length === g.length && _adocUnicos_(peds).length === g.length) { tipo = 'explicado'; estado = 'NACIÓ EN LOS PEDIDOS'; lectura = 'Cada factura sale de un pedido distinto (' + peds.join(', ') + '): el duplicado nació en los pedidos y se cuenta ahí (D1).'; }
    else if (min <= ADOC.MIN_PROBABLE) { tipo = 'abierto'; estado = 'PROBABLE SIN CORREGIR'; lectura = 'Hechas con ' + _adocSeparacion_(min) + ' de diferencia, sin devolución ni nota de crédito: probable doble facturación.'; }
    else { tipo = 'abierto'; estado = 'A CONFIRMAR'; lectura = 'Hechas con ' + _adocSeparacion_(min) + ' de diferencia, sin devolución ni nota de crédito: puede ser otra compra igual.'; }
    if (generico.F[g[0].Cli]) lectura += notaGenerico;
    ctx.ids.C[g[0].Cli] = 1;
    var deLosPedidos = estado === 'NACIÓ EN LOS PEDIDOS';
    var pasos = g.map(function (r, i) {
      return paso(i ? 'det' : 'ok', 'Factura ' + r.Doc + (i ? ', idéntica' : ''), r.Fecha,
        (i ? 'Mismo cliente, mismos productos y cantidades. ' : '') + 'Dueño: ' + _adocUsr_(ctx, r.Usu) + (r.Ped && r.Ped !== '0' ? ' · del pedido ' + r.Ped : ' · directa'), r.Doc);
    });
    if (corr) pasos.push(pasoCorreccion(g.map(function (r) { return r.Doc; })));
    if (corr && enPie >= 2) pasos.push(noCubre());
    if (!corr) pasos.push(deLosPedidos ? paso('det', 'Cada una viene de un pedido distinto', '', 'Pedidos ' + peds.join(' y ') + ': el duplicado nació ahí') : sinCorregir());
    caso({
      pasos: pasos, prod: prodDe('F', g, 'Doc'),
      efe: deLosPedidos ? null : { t: 'F', docs: g.map(function (r) { return [r.Doc, 'Factura ' + r.Doc + (r.Ped && r.Ped !== '0' ? ' (pedido ' + r.Ped + ')' : '')]; }) },
      revisar: enPie < 2 ? 'Nada: ya se corrigió.' : corr ? 'Confirmar con ventas si falta devolver el resto.' : deLosPedidos ? 'Se revisa en el caso de los pedidos.'
        : 'Confirmar si fue otra compra igual o una doble facturación.',
      alerta: 'D3', fecha: _adocDia_(g[0].Fecha), suc: g[0].Suc, quien: '{{C:' + g[0].Cli + '}}', docs: g.map(function (r) { return r.Doc; }), monto: monto,
      separacion: _adocSeparacion_(min), usuarios: _adocUnicos_(g.map(function (r) { return _adocUsr_(ctx, r.Usu); })), tipo: tipo, estado: estado, lectura: lectura,
      contenido: f0.n + ' renglones: ' + _adocContenido_(f0, 3, ctx),
      detalle: g.map(function (r) { return 'Factura ' + r.Doc + ' (suc. ' + r.Suc + ') · fecha ' + _adocHora_(r.Fecha) + ' · dueño ' + _adocUsr_(ctx, r.Usu) + ' · ' + (r.Ped && r.Ped !== '0' ? 'del pedido ' + r.Ped : 'directa'); })
    });
  });

  // D4 y R4 · transacciones de inventario
  var tx = X.map(function (r) {
    var f = firma('X', r.RowID), c = rastro.X[r.RowID];
    return { r: r, id: parseInt(r.RowID, 10), clase: parseInt(r.Clase, 10), dia: _adocDia_(r.Fecha), f: f, costo: _adocNum_(r.Costo), creado: c ? c.fecha : '', creo: c ? c.usu : '' };
  }).filter(function (x) { return x.f.n > 0; }).sort(function (a, b) { return a.id - b.id; });
  var lineaTx = function (x) {
    return 'Transacción ' + x.r.Num + ' (suc. ' + x.r.Suc + ') · fecha ' + _adocFechaCorta_(x.r.Fecha) + ' · ' +
      (x.creado ? 'creada ' + _adocHora_(x.creado) + ' por ' + _adocUsr_(ctx, x.creo) : 'sin rastro de creación') + ' · ' + (x.r.Estado || 'sin estado') + ' · «' +
      (String(x.r.Obs || '').substring(0, ADOC.MAX_OBS) || 'sin observación') + '»';
  };
  var pasoTx = function (x, t, titulo, antes) {
    return paso(t, titulo, x.creado || x.r.Fecha, (antes || '') + (x.creado ? 'Usuario: ' + _adocUsr_(ctx, x.creo) : 'Sin rastro de creación') +
      ' · «' + (String(x.r.Obs || '').substring(0, ADOC.MAX_OBS) || 'sin observación') + '»', x.r.Num);
  };
  var porGemela = {}, porArticulos = {};
  tx.forEach(function (x) {
    (porGemela[x.clase + '|' + x.f.clave] = porGemela[x.clase + '|' + x.f.clave] || []).push(x);
    if (ADOC.CONTRARIA[x.clase]) { var k = Math.min(x.clase, ADOC.CONTRARIA[x.clase]) + '|' + x.f.arts; (porArticulos[k] = porArticulos[k] || []).push(x); }
  });
  Object.keys(porGemela).forEach(function (k) {
    var g = porGemela[k];
    for (var i = 0; i < g.length; i++) for (var j = i + 1; j < g.length; j++) {
      var a = g[i], b = g[j], dias = Math.abs(_adocDias_(a.dia, b.dia));
      if (dias > ADOC.DIAS_INVENTARIO || !(enRango(a.dia) || enRango(b.dia))) continue;
      if (a.clase === ADOC.CLASE_DECIMALES) { fuera.decimales += 1; continue; }
      var contraria = ADOC.CONTRARIA[a.clase];
      var reverso = contraria ? (porGemela[contraria + '|' + a.f.clave] || []).filter(function (c) { return Math.abs(_adocDias_(a.dia, c.dia)) <= ADOC.DIAS_REVERSO; })[0] : null;
      var tipo, estado, lectura;
      if (ADOC.ENTRE_EMPRESAS[a.clase]) { tipo = 'explicado'; estado = 'TRASLADO REPETIDO'; lectura = 'Es un traslado entre empresas: se repite el mismo surtido a los ' + dias + ' días. Probable legítimo; su pareo está en el reporte de traslados.'; }
      else if (reverso) { tipo = 'corregido'; estado = 'YA REVERSADA'; lectura = 'Existe una transacción contraria con el mismo contenido (la ' + reverso.r.Num + '): una de las dos ya se reversó.'; }
      else if (dias <= ADOC.DIAS_PROBABLE_INV) { tipo = 'abierto'; estado = 'PROBABLE SIN CORREGIR'; lectura = 'Misma clase, mismo contenido, a ' + dias + ' días y sin reverso: probable duplicado sin corregir.'; }
      else { tipo = 'abierto'; estado = 'A CONFIRMAR'; lectura = 'Misma clase y contenido a ' + dias + ' días, sin reverso. Se confirma con la observación.'; }
      ctx.ids.K[a.clase] = 1;
      var entreEmpresas = !!ADOC.ENTRE_EMPRESAS[a.clase];
      caso({
        pasos: [pasoTx(a, 'ok', 'Transacción ' + a.r.Num + ' creada'),
          pasoTx(b, 'det', 'Transacción ' + b.r.Num + ', idéntica', 'Misma clase y mismo contenido, ' + dias + ' días después. '),
          entreEmpresas ? paso('det', 'Es un traslado entre empresas', '', 'Se repite el mismo surtido')
            : reverso ? pasoTx(reverso, 'ok', 'La transacción ' + reverso.r.Num + ' la deshace', 'Clase contraria, mismo contenido. ')
            : paso('mal', 'Sin reverso', '', 'Ninguna transacción contraria con el mismo contenido')],
        prod: [a, b].concat(reverso && !entreEmpresas ? [reverso] : []).map(function (x) { return [x.r.Num, 'X', x.r.RowID]; }),
        propios: propiosDe([a, b, reverso]),
        efe: entreEmpresas ? null : { t: 'X', docs: [a, b].map(function (x) { return [String(x.r.RowID), 'Transacción ' + x.r.Num]; }) },
        revisar: entreEmpresas ? 'Ver su pareo en el reporte de traslados.' : reverso ? 'Nada: una ya se deshizo.' : 'Leer la observación y confirmar si son dos movimientos de verdad.',
        alerta: 'D4', fecha: b.dia, suc: a.r.Suc, quien: '{{K:' + a.clase + '}}', docs: [a.r.Num, b.r.Num], monto: a.costo, separacion: dias + ' días',
        usuarios: _adocUnicos_([a, b].map(function (x) { return x.creado ? _adocUsr_(ctx, x.creo) : ''; })), tipo: tipo, estado: estado, lectura: lectura,
        contenido: a.f.n + ' renglones: ' + _adocContenido_(a.f, 3, ctx), detalle: [lineaTx(a), lineaTx(b)]
      });
    }
  });
  Object.keys(porArticulos).forEach(function (k) {
    var g = porArticulos[k];
    for (var i = 0; i < g.length; i++) for (var j = i + 1; j < g.length; j++) {
      var a = g[i], b = g[j];
      if (b.clase !== ADOC.CONTRARIA[a.clase] || a.f.clave === b.f.clave) continue;
      if (Math.abs(_adocDias_(a.dia, b.dia)) > ADOC.DIAS_REVERSO_DISTINTO || !(enRango(a.dia) || enRango(b.dia))) continue;
      var distintos = Object.keys(a.f.pares).filter(function (x) { return a.f.pares[x] !== b.f.pares[x]; });
      distintos.slice(0, 4).forEach(function (x) { ctx.ids.A[x] = 1; });
      ctx.ids.K[a.clase] = 1; ctx.ids.K[b.clase] = 1;
      caso({
        pasos: [pasoTx(a, 'ok', 'Transacción ' + a.r.Num + ' creada'), pasoTx(b, 'ok', 'Transacción ' + b.r.Num + ', la contraria'),
          paso('mal', 'Las cantidades no cuadran', '', distintos.slice(0, 3).map(function (x) { return '{{A:' + x + '}}: ' + _adocCant_(a.f.pares[x]) + ' contra ' + _adocCant_(b.f.pares[x]); }).join('; ') +
            (distintos.length > 3 ? ' … y ' + (distintos.length - 3) + ' más' : ''))],
        prod: [a, b].map(function (x) { return [x.r.Num, 'X', x.r.RowID]; }), propios: propiosDe([a, b]),
        revisar: 'Confirmar con inventario si el reverso debía ser por la misma cantidad.',
        alerta: 'R4', fecha: b.dia, suc: a.r.Suc, quien: '{{K:' + a.clase + '}} y {{K:' + b.clase + '}}', docs: [a.r.Num, b.r.Num], monto: Math.abs(a.costo - b.costo),
        separacion: Math.abs(_adocDias_(a.dia, b.dia)) + ' días', usuarios: _adocUnicos_([a, b].map(function (x) { return x.creado ? _adocUsr_(ctx, x.creo) : ''; })),
        tipo: 'abierto', estado: 'A CONFIRMAR',
        lectura: 'El mismo surtido en sentido contrario con otra cantidad: puede ser un reverso mal hecho o dos ajustes independientes del mismo conteo.',
        contenido: 'No cuadra: ' + distintos.slice(0, 4).map(function (x) { return '{{A:' + x + '}}: ' + _adocCant_(a.f.pares[x]) + ' contra ' + _adocCant_(b.f.pares[x]); }).join('; ') +
          (distintos.length > 4 ? ' … y ' + (distintos.length - 4) + ' más' : ''),
        detalle: [lineaTx(a), lineaTx(b)]
      });
    }
  });

  // D5 · el mismo comprobante del mismo proveedor en dos recepciones
  gruposN.forEach(function (g) {
    g.sort(function (a, b) { return parseInt(a.Num, 10) - parseInt(b.Num, 10); });
    var fs = g.map(function (r) { return firma('R', r.RowID); });
    var iguales = fs[0].n > 0 && fs.every(function (f) { return f.clave === fs[0].clave; });
    var comun = fs.every(function (f) { return f.n; }) ? Object.keys(fs[0].pares).filter(function (a) { return fs.every(function (f) { return f.pares[a] !== undefined; }); }) : [];
    var tipo, estado, lectura, monto;
    if (iguales) { tipo = 'abierto'; estado = 'MISMO CONTENIDO'; monto = g.slice(1).reduce(function (s, r) { return s + _adocNum_(r.Neto); }, 0); lectura = 'Mismo comprobante y mismo contenido: probable recepción registrada dos veces.'; }
    else if (comun.length) { tipo = 'abierto'; estado = 'COMPARTEN ARTÍCULOS'; monto = Math.min.apply(null, g.map(function (r) { return _adocNum_(r.Neto); })); lectura = 'Mismo comprobante, contenidos distintos con ' + comun.length + ' artículos en común: puede ser la factura repartida en dos entradas, o una corrección. Se confirma con la factura.'; }
    else { tipo = 'explicado'; estado = 'FACTURA REPARTIDA'; monto = g.reduce(function (s, r) { return s + _adocNum_(r.Neto); }, 0); lectura = 'Mismo comprobante y artículos distintos: una factura repartida en dos recepciones, o un comprobante mal tecleado.'; }
    var ultima = g.map(function (r) { return r.Fecha; }).sort().pop();
    ctx.ids.P[g[0].Prov] = 1;
    var enOrden = g.map(function (r) { var c = rastro.R[r.RowID]; return { r: r, c: c, ts: c ? c.fecha : r.Fecha }; })
      .sort(function (a, b) { return a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : parseInt(a.r.Num, 10) - parseInt(b.r.Num, 10); });
    var pasos = enOrden.map(function (x, i) {
      return paso(i ? 'det' : 'ok', 'Recepción ' + x.r.Num + (i ? ' con el mismo comprobante' : ' creada'), x.ts,
        (x.c ? 'Usuario: ' + _adocUsr_(ctx, x.c.usu) : 'Sin rastro de creación') + ' · factura ' + (x.r.Fac || '—'), x.r.Num);
    });
    // Un comprobante que se repite en decenas de recepciones no cabe en una ventana ni hace falta: las tres primeras, las
    // dos últimas y cuántas hay en medio.
    if (pasos.length > ADOC.MAX_PASOS_DOC) {
      var enMedio = pasos.slice(3, pasos.length - 2);
      pasos = pasos.slice(0, 3).concat([paso('det', '… y ' + enMedio.length + ' recepciones más', enMedio[0].ts, 'Con el mismo comprobante')], pasos.slice(pasos.length - 2));
    }
    pasos.push(iguales ? paso('mal', 'Traen lo mismo', '', 'Mismos artículos y cantidades')
      : comun.length ? paso('det', 'Comparten ' + comun.length + ' artículos', '', 'El resto del contenido es distinto')
      : paso('det', 'Traen artículos distintos', '', g.length > 2 ? 'Parece una factura repartida en varias entradas' : 'Parece una factura repartida en dos entradas'));
    if (g.length > ADOC.MAX_PASOS_DOC) pasos.push(paso('det', 'Son ' + g.length + ' recepciones con este comprobante', '', 'Tantas juntas suelen ser un comprobante genérico, no una factura'));
    caso({
      pasos: pasos, prod: prodDe('R', g, 'Num'),
      // Con contenidos distintos (una factura repartida, una corrección) dos cargos al proveedor pueden ser legítimos: la
      // tabla se enseña, pero no se juzga.
      efe: tipo === 'explicado' ? null : { t: 'R', docs: g.map(function (r) { return [String(r.RowID), 'Recepción ' + r.Num]; }), soloInfo: !iguales },
      revisar: iguales ? 'Confirmar con Compras si la mercancía entró una sola vez.' : comun.length ? 'Comparar las dos recepciones con la factura del proveedor.' : 'Nada si la factura llegó en dos partes.',
      alerta: 'D5', fecha: _adocDia_(ultima), suc: g[0].Suc, quien: '{{P:' + g[0].Prov + '}}', docs: g.map(function (r) { return r.Num; }), monto: monto,
      separacion: Math.abs(_adocDias_(g[0].Fecha, g[g.length - 1].Fecha)) + ' días', usuarios: [], tipo: tipo, estado: estado, lectura: lectura,
      contenido: 'Comprobante ' + g[0].NCF,
      detalle: g.map(function (r, i) {
        return 'Recepción ' + r.Num + ' (suc. ' + r.Suc + ') · ' + _adocFechaCorta_(r.Fecha) + ' · factura ' + (r.Fac || '—') + (r.FechaFac ? ' del ' + _adocHora_(r.FechaFac) : '') +
          ' · orden ' + (parseInt(r.Orden, 10) || '—') + ' · ' + fs[i].n + ' renglones: ' + _adocContenido_(fs[i], 2, ctx);
      })
    });
  });

  // M1 · recepciones reescritas
  var hayAut = function (fecha) {
    var t = _adocT_(fecha), a = t - ADOC.MIN_AUT_ANTES * 60000, b = t + ADOC.MIN_AUT_DESPUES * 60000;
    for (var i = 0; i < aut.length; i++) { if (aut[i] > b) return false; if (aut[i] >= a) return true; }
    return false;
  };
  listaM.forEach(function (x) {
    var r = x.cab, f = firma('R', r.RowID), ult = x.mods[x.mods.length - 1];
    var dias = (_adocT_(ult.fecha) - _adocT_(x.creada)) / 86400000;
    var reescrito = !!r.DetMod && _adocT_(r.DetMod) - _adocT_(x.creada) >= 86400000;
    var otro = x.mods.some(function (m) { return parseInt(m.usu, 10) !== parseInt(x.creo, 10); });
    var auts = x.mods.map(function (m) { return hayAut(m.fecha); });
    var sinAut = !auts.some(function (a) { return a; });
    var grave = reescrito && (sinAut || otro || dias > ADOC.DIAS_REESCRITA_GRAVE);
    var motivos = [];
    if (sinAut) motivos.push('sin autorización cerca');
    if (otro) motivos.push('por otro usuario');
    ctx.ids.P[r.Prov] = 1;
    var pasos = [paso('ok', 'Recepción ' + r.Num + ' creada', x.creada, 'Usuario: ' + _adocUsr_(ctx, x.creo), r.Num)].concat(x.mods.map(function (m, i) {
      var ultima = i === x.mods.length - 1;
      return paso('anu', ultima && reescrito ? 'Renglones vueltos a escribir' : ultima ? 'Encabezado modificado' : 'Recepción modificada', m.fecha,
        Math.round((_adocT_(m.fecha) - _adocT_(x.creada)) / 86400000) + ' días después. Usuario: ' + _adocUsr_(ctx, m.usu) + (auts[i] ? ' · con autorización' : ''), r.Num);
    }));
    if (sinAut) pasos.push(paso('mal', 'Sin autorización cerca', '', 'Nadie abrió «Recepción de mercancía» en esos minutos'));
    pasos.push(paso('nada', 'Qué cambió', '', 'El SIC no guarda lo que traía antes'));
    caso({
      pasos: pasos, prod: [[r.Num, 'R', r.RowID]],
      revisar: 'Preguntar a Compras qué se cambió y por qué.',
      alerta: 'M1', fecha: _adocDia_(ult.fecha), suc: r.Suc, quien: '{{P:' + r.Prov + '}}', docs: [r.Num], monto: _adocNum_(r.Neto), separacion: Math.round(dias) + ' días',
      usuarios: _adocUnicos_([_adocUsr_(ctx, x.creo)].concat(x.mods.map(function (m) { return _adocUsr_(ctx, m.usu); }))),
      tipo: grave ? 'CRÍTICO' : 'OBSERVACIÓN', estado: reescrito ? 'RENGLONES REESCRITOS' : 'SOLO EL ENCABEZADO',
      lectura: (reescrito ? 'Los renglones se volvieron a escribir ' : 'Se modificó el encabezado ') + Math.round(dias) + ' días después de creada' +
        (motivos.length ? ', ' + motivos.join(' y ') : '') + '. Qué cambió no se puede saber con el SIC: se confirma con Compras.',
      contenido: 'Hoy trae ' + f.n + ' renglones: ' + _adocContenido_(f, 2, ctx),
      detalle: ['Recepción ' + r.Num + ' (suc. ' + r.Suc + ') · creada ' + _adocHora_(x.creada) + ' por ' + _adocUsr_(ctx, x.creo) + ' · factura ' + (r.Fac || '—') +
        ' · comprobante ' + (r.NCF || '—') + ' · orden ' + (parseInt(r.Orden, 10) || '—')]
        .concat(x.mods.map(function (m, i) {
          return 'Modificada ' + _adocHora_(m.fecha) + ' por ' + _adocUsr_(ctx, m.usu) + ' (' + Math.round((_adocT_(m.fecha) - _adocT_(x.creada)) / 86400000) + ' días después) · ' +
            (auts[i] ? 'con autorización «Recepción de mercancía» a menos de ' + ADOC.MIN_AUT_ANTES + ' min' : 'sin autorización cerca');
        }))
    });
  });

  // D7 · dos devoluciones iguales de la misma factura
  gruposV.forEach(function (g0) {
    agrupar(g0, function (r) { var f = firma('V', r.RowID); return f.n ? f.clave : null; }).forEach(function (g) {
      if (!g.some(function (r) { return enRango(r.Fecha); })) return;
      g.sort(function (a, b) { return a.Fecha < b.Fecha ? -1 : a.Fecha > b.Fecha ? 1 : a.RowID - b.RowID; });
      var min = _adocMin_(g[0].Fecha, g[g.length - 1].Fecha);
      var total = g.reduce(function (s, r) { return s + _adocNum_(r.Neto); }, 0);
      var fac = factura[g[0].DocFac], f0 = firma('V', g[0].RowID);
      var deMas = !!fac && fac.neto > 0 && total > fac.neto + 1;
      var pasos = (fac ? [pasoFactura(g[0].DocFac, 'Factura ' + g[0].DocFac, '')] : []).concat(g.map(function (r, i) {
        return paso(i ? 'det' : 'ok', 'Devolución ' + r.Doc + (i ? ', idéntica' : ''), r.Fecha,
          (i ? 'Misma factura, mismos productos y cantidades. ' : '') + 'Dueño: ' + _adocUsr_(ctx, r.Usu), r.Doc);
      }));
      pasos.push(deMas ? paso('mal', 'Suman más que la factura', '', 'Se devolvió más de lo facturado') : paso('det', 'Caben dentro de lo facturado', '', 'Puede ser una devolución en dos partes'));
      caso({
        pasos: pasos, prod: prodDe('V', g, 'Doc'),
        efe: { t: 'V', docs: g.map(function (r) { return [r.Doc, 'Devolución ' + r.Doc]; }) },
        revisar: deMas ? 'Confirmar con ventas cuánto se devolvió de verdad.' : 'Confirmar si fue una devolución en dos partes.',
        alerta: 'D7', fecha: _adocDia_(g[g.length - 1].Fecha), suc: g[0].Suc, quien: 'Factura ' + g[0].DocFac, docs: g.map(function (r) { return r.Doc; }),
        monto: g.slice(1).reduce(function (s, r) { return s + _adocNum_(r.Neto); }, 0), separacion: _adocSeparacion_(min),
        usuarios: _adocUnicos_(g.map(function (r) { return _adocUsr_(ctx, r.Usu); })), tipo: 'abierto', estado: deMas ? 'DEVUELTO DE MÁS' : 'A CONFIRMAR',
        lectura: deMas ? 'Las devoluciones suman más que la factura: se devolvió más de lo facturado.'
          : 'Dos devoluciones iguales de la misma factura con ' + _adocSeparacion_(min) + ' de diferencia. Caben dentro de lo facturado: puede ser una devolución en dos partes.',
        contenido: f0.n + ' renglones: ' + _adocContenido_(f0, 3, ctx),
        detalle: g.map(function (r) { return 'Devolución ' + r.Doc + ' (suc. ' + r.Suc + ') · fecha ' + _adocHora_(r.Fecha) + ' · dueño ' + _adocUsr_(ctx, r.Usu); })
      });
    });
  });

  // Cancelados: A1 (con orden de despacho), R1 (rehecho igual), R2 (rehecho con cambios), R2C (a otro cliente)
  var cancelados = { total: 0, nacieron: 0, despues: 0, sinRastro: 0, conDespacho: 0 };
  Object.keys(cancelado).forEach(function (k) {
    var c = cancelado[k], r = c.cab, cr = rastro.P[r.RowID];
    var nacio = !!cr && !!r.Modificado && Math.abs(_adocT_(r.Modificado) - _adocT_(cr.fecha)) <= ADOC.SEG_NACIO_CANCELADO * 1000;
    cancelados.total += 1;
    if (!cr) cancelados.sinRastro += 1; else if (nacio) cancelados.nacieron += 1; else cancelados.despues += 1;
    var lineaC = 'Cancelado ' + r.Num + ' (suc. ' + r.Suc + ') · ' + quienPedido(r) + (r.Modificado ? ' · último cambio ' + _adocHora_(r.Modificado) : '') + ' · ' + c.n + ' renglones' +
      (nacio ? ' · nació cancelado (borrador)' : '');
    var lineaV = function (v) {
      var fs = facturasDe[v.Doc] || [];
      return 'Vivo ' + v.Num + ' (suc. ' + v.Suc + ') · ' + quienPedido({ RowID: v.rv, Fecha: v.Fecha, Usu: v.Usu }) + ' · ' + (v.Estado || 'sin estado') + ' · factura ' + (fs.join(', ') || '—');
    };
    var creado = function () { return pasoPedido(r, 'ok', 'Pedido ' + r.Num + ' creado'); };
    var seCancelo = function () {
      if (nacio) return paso('anu', 'Nació cancelado', cr.fecha, 'Era un borrador', r.Num);
      var x = paso('anu', 'Pedido ' + r.Num + ' cancelado', r.Modificado || '', 'El SIC no guarda quién lo canceló', r.Num);
      if (r.Modificado) x.nota = 'último cambio';
      return x;
    };
    var elVivo = function (v) {
      var ps = [pasoPedido({ RowID: v.rv, Num: v.Num, Fecha: v.Fecha, Usu: v.Usu }, 'ok', 'Pedido ' + v.Num + ' creado')];
      (facturasDe[v.Doc] || []).forEach(function (f) { ps.push(pasoFactura(f, 'Factura ' + f + ' del pedido ' + v.Num, v.Num)); });
      return ps;
    };
    var od = despacho[r.Doc];
    if (od) {
      cancelados.conDespacho += 1;
      ctx.ids.C[r.Cli] = 1;
      caso({
        pasos: [creado(), paso('ok', 'Orden de despacho', od.Inicio || '', od.Confirmada ? 'Confirmada el ' + _adocHora_(od.Confirmada) : 'Sin confirmar', r.Num), seCancelo()],
        prod: [[r.Num, 'P', r.RowID]],
        revisar: 'Preguntar al almacén si llegó a preparar el pedido.',
        alerta: 'A1', fecha: _adocDia_(r.Fecha), suc: r.Suc, quien: '{{C:' + r.Cli + '}}', docs: [r.Num], monto: _adocNum_(r.Neto), separacion: '', usuarios: [usuPedido(r)],
        tipo: 'OBSERVACIÓN', estado: 'CON ORDEN DE DESPACHO',
        lectura: 'El pedido se canceló cuando ya tenía orden de despacho' + (od.Confirmada ? ' confirmada' : '') + ': el almacén pudo haberlo preparado. El SIC no guarda quién lo canceló ni por qué.',
        contenido: '',
        detalle: [lineaC, 'Orden de despacho ' + (od.EstadoOD || 'sin estado') + ' · inicio ' + _adocHora_(od.Inicio) + (od.Confirmada ? ' · confirmada ' + _adocHora_(od.Confirmada) : '') +
          (od.Facturada ? ' · facturada ' + _adocHora_(od.Facturada) : '')]
      });
    }
    var fc = firma('P', r.RowID);
    if (c.mejor && c.mejor.ja >= ADOC.PARECIDO && fc.n) {
      var v = c.mejor.v, fv = firma('P', v.rv);
      var igual = fv.n > 0 && fc.clave === fv.clave;
      var cambio = _adocNum_(v.Neto) - _adocNum_(r.Neto);
      var otroUsu = usuPedido(r) !== usuPedido({ RowID: v.rv, Usu: v.Usu });
      var min = _adocMin_(cuandoPedido(r), cuandoPedido({ RowID: v.rv, Fecha: v.Fecha }));
      ctx.ids.C[r.Cli] = 1;
      if (igual) {
        caso({
          pasos: [creado(), seCancelo()].concat(elVivo(v), [paso('det', 'Es idéntico al cancelado', '', 'Mismo cliente, mismos productos y cantidades')]),
          prod: [[r.Num, 'P', r.RowID], [v.Num, 'P', v.rv]],
          revisar: 'Nada: se rehízo igual.',
          alerta: 'R1', fecha: _adocDia_(r.Fecha), suc: r.Suc, quien: '{{C:' + r.Cli + '}}', docs: [r.Num, v.Num], monto: _adocNum_(r.Neto), separacion: _adocSeparacion_(min),
          usuarios: _adocUnicos_([usuPedido(r), usuPedido({ RowID: v.rv, Usu: v.Usu })]), tipo: 'explicado', estado: 'REHECHO IGUAL',
          lectura: 'Se canceló y existe uno vivo idéntico del mismo cliente' + (otroUsu ? ', de otro usuario' : '') + '. No cambió nada: queda como constancia.',
          contenido: fc.n + ' renglones: ' + _adocContenido_(fc, 3, ctx), detalle: [lineaC, lineaV(v)]
        });
      } else if (fv.n) {
        var quitados = Object.keys(fc.pares).filter(function (a) { return fv.pares[a] === undefined; });
        var nuevos = Object.keys(fv.pares).filter(function (a) { return fc.pares[a] === undefined; });
        var cambian = Object.keys(fc.pares).filter(function (a) { return fv.pares[a] !== undefined && fv.pares[a] !== fc.pares[a]; });
        cambian.slice(0, 3).forEach(function (a) { ctx.ids.A[a] = 1; });
        caso({
          pasos: [creado(), seCancelo()].concat(elVivo(v), [paso('det', 'No es igual al cancelado', '',
            quitados.length + ' quitados, ' + nuevos.length + ' nuevos, ' + cambian.length + ' con otra cantidad', '', { CAMBIO_RD: Math.round(cambio * 100) / 100 })]),
          prod: [[r.Num, 'P', r.RowID], [v.Num, 'P', v.rv]],
          revisar: nacio ? 'Nada: el primero era un borrador.' : 'Ver si el cambio de monto es el esperado.',
          alerta: 'R2', fecha: _adocDia_(r.Fecha), suc: r.Suc, quien: '{{C:' + r.Cli + '}}', docs: [r.Num, v.Num], monto: _adocNum_(r.Neto), cambio: cambio, separacion: _adocSeparacion_(min),
          usuarios: _adocUnicos_([usuPedido(r), usuPedido({ RowID: v.rv, Usu: v.Usu })]),
          tipo: nacio ? 'explicado' : _adocNivel_('abierto', cambio), estado: nacio ? 'BORRADOR REHECHO' : 'REHECHO CON CAMBIOS',
          lectura: nacio ? 'El cancelado era un borrador (nació cancelado) y el pedido se hizo después con cambios.'
            : 'Se canceló y se rehízo con cambios' + (otroUsu ? ' por otro usuario' : '') + ': ' + (cambio > 0.005 ? 'el nuevo vale más' : cambio < -0.005 ? 'el nuevo vale menos' : 'vale lo mismo') +
              '. Parece una corrección del pedido; se confirma que el cambio sea el esperado.',
          contenido: quitados.length + ' artículos quitados, ' + nuevos.length + ' nuevos, ' + cambian.length + ' con otra cantidad' +
            (cambian.length ? ' (' + cambian.slice(0, 3).map(function (a) { return '{{A:' + a + '}}: ' + _adocCant_(fc.pares[a]) + ' → ' + _adocCant_(fv.pares[a]); }).join('; ') + ')' : ''),
          detalle: [lineaC, lineaV(v)]
        });
      }
    }
    if (c.otro && fc.n && fc.clave === firma('P', c.otro.rv).clave) {
      var o = c.otro;
      ctx.ids.C[r.Cli] = 1; ctx.ids.C[o.Cli] = 1;
      caso({
        pasos: [creado(), seCancelo()].concat(elVivo(o), [paso('det', 'Idéntico, de otro cliente', '', '{{C:' + r.Cli + '}} → {{C:' + o.Cli + '}}')]),
        prod: [[r.Num, 'P', r.RowID], [o.Num, 'P', o.rv]],
        revisar: nacio ? 'Nada: el primero era un borrador.' : 'Confirmar que el cambio de cliente sea el correcto.',
        alerta: 'R2C', fecha: _adocDia_(r.Fecha), suc: r.Suc, quien: '{{C:' + r.Cli + '}} → {{C:' + o.Cli + '}}', docs: [r.Num, o.Num], monto: _adocNum_(r.Neto),
        separacion: _adocSeparacion_(_adocMin_(cuandoPedido(r), cuandoPedido({ RowID: o.rv, Fecha: o.Fecha }))),
        usuarios: _adocUnicos_([usuPedido(r), usuPedido({ RowID: o.rv, Usu: o.Usu })]), tipo: nacio ? 'explicado' : 'abierto', estado: 'MISMO CONTENIDO, OTRO CLIENTE',
        lectura: 'Se canceló y existe un pedido vivo idéntico de otro cliente a un día o menos: el pedido cambió de cliente.' + (nacio ? ' El cancelado era un borrador.' : ' Se confirma que el cambio de cliente sea el correcto.'),
        contenido: fc.n + ' renglones: ' + _adocContenido_(fc, 3, ctx), detalle: [lineaC, lineaV(o)]
      });
    }
  });

  // A3 · documentos borrados
  var NOMBRE_T = { F: 'Factura', V: 'Devolución', E: 'Envío de ruta' };
  B.sort(function (a, b) { return a.Fecha < b.Fecha ? -1 : 1; });
  B.forEach(function (r) {
    var antes = String(r.Antes || '').split('|');
    var seguido = B.filter(function (o) { return o !== r && o.t === r.t && String(o.Usu) === String(r.Usu) && Math.abs(_adocMin_(o.Fecha, r.Fecha)) <= ADOC.MIN_BORRADO_SEGUIDO; }).length;
    var o = r.t === 'E' ? 'o' : 'a';
    caso({
      id: 'A3-' + emp + '-' + r.t + r.RowID,
      pasos: [paso('ok', NOMBRE_T[r.t] + ' cread' + o, r.Fecha, 'Usuario: ' + _adocUsr_(ctx, r.Usu) + (r.Programa ? ' · tenía abierto «' + r.Programa + '»' : '')),
        paso('mal', 'Ya no existe', '', 'Su número iría entre la ' + (antes[0] || '—') + ' y la ' + (r.Despues || '—')),
        paso('nada', 'Quién l' + o + ' borró y qué traía', '', 'El SIC no lo guarda')],
      revisar: 'Preguntar a quien l' + o + ' creó qué documento era y por qué se quitó.',
      alerta: 'A3', fecha: _adocDia_(r.Fecha), suc: antes[1] || '', quien: NOMBRE_T[r.t] + ' borrad' + o, docs: ['entre ' + (antes[0] || '—') + ' y ' + (r.Despues || '—')], monto: null,
      separacion: '', usuarios: [_adocUsr_(ctx, r.Usu)], tipo: 'CRÍTICO', estado: 'BORRADO',
      lectura: 'El rastro dice que se creó y la fila ya no existe' + (r.Programa ? '; quien la creó tenía abierto «' + r.Programa + '»' : '') +
        (seguido ? '. Hubo ' + (seguido + 1) + ' borradas seguidas del mismo usuario' : '') + '. El SIC no guarda qué traía ni quién la borró.',
      contenido: '',
      detalle: [NOMBRE_T[r.t] + ' creada ' + _adocHora_(r.Fecha) + ' por ' + _adocUsr_(ctx, r.Usu) + ' · su número va entre la ' + (antes[0] || '—') + ' y la ' + (r.Despues || '—') +
        (antes[1] ? ' (suc. ' + antes[1] + ')' : '')]
    });
  });

  // ── Fase 5 · los nombres ─────────────────────────────────────────────────
  var nombres = { C: {}, P: {}, U: {}, A: {}, K: {} };
  var sqlN = _adocSqlNombres_(T, ctx.ids);
  if (sqlN) q(sqlN).forEach(function (r) { nombres[r.t][String(r.k).trim()] = String(r.n || '').trim(); });
  var poner = function (s) {
    return String(s || '').replace(/\{\{([CPAK]):([^}]*)\}\}/g, function (m, t, k) {
      var n = nombres[t][String(k).trim()];
      return t === 'A' ? (n ? n.substring(0, 40) : k) : (n || (t === 'K' ? 'clase ' + k : '(sin nombre) ' + k));
    });
  };
  casos.forEach(function (c) {
    c.quien = poner(c.quien); c.contenido = poner(c.contenido); c.lectura = poner(c.lectura);
    c.detalle = c.detalle.map(poner);
    c.pasos.forEach(function (x) { x.titulo = poner(x.titulo); x.detalle = poner(x.detalle); });
  });
  var personas = {};
  Object.keys(nombres.U).forEach(function (u) { personas[(emp === 'OPT' ? 'uO' : 'u') + u] = nombres.U[u]; });

  ctxGlobal.consultas += ctx.consultas; ctxGlobal.ms += ctx.ms;
  return { casos: casos, cancelados: cancelados, fuera: fuera, personas: personas };
}


// ══════════════════════════ Productos y ajustes ════════════════════════════

/** La unidad de medida del catálogo, limpia: viene en mayúscula y a veces con un salto de línea pegado («PAQUETES\n»). */
function _adocUnidad_(medida) { return String(medida || '').replace(/\s+/g, ' ').trim().toLowerCase(); }

/**
 * Los productos de cada documento de los casos y los ajustes de inventario que se les hicieron desde que empezó el caso
 * hasta hoy. Se hace con los casos que ya se van a devolver, no con los candidatos. Devuelve, por la llave del caso:
 *
 *   productos[caso][documento] = [[artículo, cantidad], …]
 *   ajustes[caso] = [{ t, titulo, ts, detalle, lineas: [[artículo, cantidad con signo, 1 si es la de un documento], …] }, …]
 *                   t: 'up' entró · 'down' salió · 'mix' las dos cosas (una toma física)
 *   articulos[artículo] = [nombre, unidad de medida, su padre si es un código hijo]
 *   personas['u12'] = nombre de entrada de quien hizo un ajuste
 *
 * Cada caso mira los almacenes de su edificio (ADOC.EDIFICIO) y compara en unidades del código padre. Nada lleva montos.
 */
function _adocProductosYAjustes_(casos, config, ctx, avisos) {
  var out = { productos: {}, ajustes: {}, articulos: {}, personas: {} };
  var con = casos.filter(function (c) { return c.productos && Object.keys(c.productos).length; });
  if (!con.length) return out;
  var T = { DPE: config.dbDpe + '.dbo.', OPT: config.dbSic + '.dbo.' };
  var NOMBRE = { DPE: "D' Plásticos Edison", OPT: 'Optimar' };
  var EMPRESAS = ['DPE', 'OPT'];
  var uKey = function (emp, u) { return (emp === 'OPT' ? 'uO' : 'u') + parseInt(u, 10); };

  // Hijos y padres. Si el catálogo de una empresa no se puede leer vale el de la otra: es el mismo.
  var dep = {};
  var depDe = function (emp) {
    if (dep[emp]) return dep[emp];
    var m = {};
    try {
      _adocSql_(_adocSqlDependientes_(T[emp]), ctx).forEach(function (r) {
        var a = String(r.a || '').trim(), p = String(r.m || '').trim();
        if (a && p && a !== p && !m[a]) m[a] = { m: p, f: _adocNum_(r.f) || 1 };
      });
    } catch (e) { m = dep[emp === 'OPT' ? 'DPE' : 'OPT'] || {}; }
    return (dep[emp] = m);
  };
  // Un padre puede ser hijo de otro (pasa en cuatro códigos): se sube hasta tres veces.
  var padre = function (emp, a) {
    var d = depDe(emp), m = a, f = 1;
    for (var i = 0; i < 3 && d[m]; i++) { f *= d[m].f; m = d[m].m; }
    return { m: m, f: f };
  };

  // Cada caso: los almacenes de su edificio y lo que trae cada documento, en unidades del padre.
  var prep = con.map(function (c) {
    var s = parseInt(c.suc, 10);
    var x = { c: c, alm: ADOC.EDIFICIO[s] || (isNaN(s) ? [] : [s]), porDoc: {}, padres: {}, pasos: [] };
    Object.keys(c.productos).forEach(function (doc) {
      var o = x.porDoc[doc] = {};
      Object.keys(c.productos[doc]).forEach(function (a) {
        var p = padre(c.emp, a);
        o[p.m] = (o[p.m] || 0) + c.productos[doc][a] * p.f;
        x.padres[p.m] = 1;
      });
    });
    return x;
  });

  // Los ajustes, de cada libro una vez. El de Optimar solo tiene el 102; el de D' Plásticos Edison, los demás almacenes.
  var porLlave = {};
  EMPRESAS.forEach(function (emp) {
    var mios = prep.filter(function (x) { return x.alm.some(function (a) { return (a === ADOC.ALMACEN_OPT) === (emp === 'OPT'); }); });
    if (!mios.length) return;
    try {
      var padres = {}, desde = '';
      mios.forEach(function (x) {
        Object.keys(x.padres).forEach(function (m) { padres[m] = 1; });
        var d = _adocIso_(x.c.inicio);
        if (d && (!desde || d < desde)) desde = d;
      });
      if (!desde) return;
      var codigos = Object.keys(padres);
      Object.keys(depDe(emp)).forEach(function (a) { if (!padres[a] && padres[padre(emp, a).m]) codigos.push(a); });
      _adocPorTrozos_(codigos, function (trozo) { return _adocSqlAjustes_(T[emp], _adocYmd_(desde), trozo); }, ctx).forEach(function (r) {
        var clase = parseInt(r.Clase, 10), def = ADOC.AJUSTE[clase], a = String(r.a || '').trim();
        if (!def || !a) return;
        var p = padre(emp, a), q = _adocNum_(r.q) * def[1], llave = parseInt(r.Alm, 10) + '|' + p.m;
        (porLlave[llave] = porLlave[llave] || []).push({
          emp: emp, a: a, m: p.m, q: q, qm: q * p.f, fecha: r.Fecha || '', clase: clase, mov: String(r.Mov === undefined ? '' : r.Mov),
          num: String(r.Num === undefined ? '' : r.Num), suc: String(r.Suc === undefined ? '' : r.Suc),
          tx: r.Tx === undefined || r.Tx === '' || isNaN(parseInt(r.Tx, 10)) ? '' : String(parseInt(r.Tx, 10))
        });
      });
    } catch (e) {
      avisos.push('No se pudieron leer los ajustes de inventario de ' + NOMBRE[emp] + ' (' + String(e.message).substring(0, 120) + '): la línea de ajustes puede estar incompleta.');
    }
  });

  // Los ajustes de cada caso: los de sus productos, en sus almacenes, desde el día de su primer paso. Un paso por
  // movimiento; dentro, una línea por artículo.
  var txs = { DPE: {}, OPT: {} }, codigos = { DPE: {}, OPT: {} };
  prep.forEach(function (x) {
    var c = x.c, movs = {}, orden = [];
    Object.keys(c.productos).forEach(function (doc) { Object.keys(c.productos[doc]).forEach(function (a) { codigos[c.emp][a] = 1; }); });
    x.alm.forEach(function (alm) {
      Object.keys(x.padres).forEach(function (m) {
        (porLlave[alm + '|' + m] || []).forEach(function (f) {
          if (_adocDia_(f.fecha) < c.inicio) return;
          if (f.emp === c.emp && c.propios && c.propios[f.num + '|' + f.suc + '|' + f.clase]) return;
          var k = f.emp + '|' + f.mov, p = movs[k];
          if (!p) { p = movs[k] = { emp: f.emp, clase: f.clase, num: f.num, ts: f.fecha, tx: f.tx, lineas: {} }; orden.push(k); }
          if (f.fecha && f.fecha < p.ts) p.ts = f.fecha;
          if (!p.tx && f.tx) p.tx = f.tx;
          var l = p.lineas[f.a] = p.lineas[f.a] || { a: f.a, m: f.m, q: 0, qm: 0 };
          l.q += f.q; l.qm += f.qm;
        });
      });
    });
    x.pasos = orden.map(function (k) {
      var p = movs[k], sube = false, baja = false;
      var lineas = Object.keys(p.lineas).map(function (a) {
        var l = p.lineas[a];
        var igual = Object.keys(x.porDoc).some(function (doc) { var v = x.porDoc[doc][l.m]; return v !== undefined && Math.abs(Math.abs(v) - Math.abs(l.qm)) < 0.005; });
        return [l.a, Math.round(l.q * 10000) / 10000, igual ? 1 : 0];
      }).filter(function (l) { return Math.abs(l[1]) >= 0.00005; })
        .sort(function (a, b) { return b[2] - a[2] || Math.abs(b[1]) - Math.abs(a[1]) || (a[0] < b[0] ? -1 : 1); });
      lineas.forEach(function (l) { if (l[1] > 0) sube = true; else baja = true; codigos[p.emp][l[0]] = 1; });
      if (lineas.length && p.tx) txs[p.emp][p.tx] = 1;
      return { t: sube && baja ? 'mix' : baja ? 'down' : 'up', titulo: ADOC.AJUSTE[p.clase][0] + (p.num ? ' ' + p.num : ''), ts: p.ts, detalle: '', lineas: lineas,
        emp: p.emp, tx: p.tx, toma: p.clase === 8 || p.clase === 9 };
    }).filter(function (p) { return p.lineas.length; })
      .sort(function (a, b) { return a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : a.titulo < b.titulo ? -1 : 1; });
  });

  // Quién hizo cada ajuste y con qué observación. Una toma física no tiene transacción: el SIC no guarda quién la hizo.
  var obs = { DPE: {}, OPT: {} }, quien = { DPE: {}, OPT: {} }, sinLeer = {};
  EMPRESAS.forEach(function (emp) {
    var ids = Object.keys(txs[emp]);
    if (!ids.length) return;
    try {
      _adocPorTrozos_(ids, function (trozo) { return _adocSqlAjustesQuien_(T[emp], trozo); }, ctx).forEach(function (r) {
        if (r.t === 'O') { obs[emp][r.r] = String(r.Obs || '').trim(); return; }
        var ya = quien[emp][r.r];
        if (!ya || String(r.Fecha || '') < ya.fecha) quien[emp][r.r] = { usu: r.Usu, fecha: String(r.Fecha || '') };
      });
      var usuarios = {};
      Object.keys(quien[emp]).forEach(function (k) { var u = parseInt(quien[emp][k].usu, 10); if (!isNaN(u)) usuarios[u] = 1; });
      if (Object.keys(usuarios).length) {
        _adocSql_(_adocSqlLogins_(T[emp], Object.keys(usuarios)), ctx).forEach(function (r) { out.personas[uKey(emp, r.k)] = String(r.n || '').trim(); });
      }
    } catch (e) { sinLeer[emp] = true; }
  });
  prep.forEach(function (x) {
    x.pasos.forEach(function (p) {
      if (p.toma) { p.detalle = 'El SIC no guarda quién la hizo'; return; }
      var qn = p.tx ? quien[p.emp][p.tx] : null, o = p.tx ? obs[p.emp][p.tx] : '';
      p.detalle = (sinLeer[p.emp] ? 'No se pudo leer quién lo hizo' : qn && !isNaN(parseInt(qn.usu, 10)) ? 'Usuario: ' + uKey(p.emp, qn.usu) : 'Sin rastro de quién lo hizo') +
        (sinLeer[p.emp] ? '' : ' · ' + (o ? '«' + o + '»' : 'sin observación'));
    });
  });

  // Los nombres y las unidades. Los catálogos de las dos empresas son el mismo: lo que ya se leyó no se vuelve a pedir.
  EMPRESAS.forEach(function (emp) {
    var lista = Object.keys(codigos[emp]).filter(function (a) { return !out.articulos[a]; });
    if (!lista.length) return;
    try {
      _adocPorTrozos_(lista, function (trozo) { return _adocSqlArticulos_(T[emp], trozo); }, ctx).forEach(function (r) {
        var a = String(r.k || '').trim();
        if (a && !out.articulos[a]) out.articulos[a] = [String(r.n || '').trim() || a, _adocUnidad_(r.u)];
      });
    } catch (e) {
      avisos.push('No se pudieron leer los nombres de los productos de ' + NOMBRE[emp] + ': salen con su código.');
    }
    // El padre va con el artículo: con él la pantalla junta el producto de un documento con su ajuste.
    lista.forEach(function (a) {
      var x = out.articulos[a] = out.articulos[a] || [a, ''], p = padre(emp, a).m;
      if (p !== a && x.length < 3) x.push(p);
    });
  });

  prep.forEach(function (x) {
    var o = out.productos[x.c.id] = {};
    Object.keys(x.c.productos).forEach(function (doc) {
      var pares = x.c.productos[doc];
      o[doc] = Object.keys(pares).map(function (a) { return [a, Math.round(pares[a] * 10000) / 10000]; })
        .sort(function (p, q) { return Math.abs(q[1]) - Math.abs(p[1]) || (p[0] < q[0] ? -1 : 1); });
    });
    if (x.pasos.length) out.ajustes[x.c.id] = x.pasos.map(function (p) { return { t: p.t, titulo: p.titulo, ts: p.ts, detalle: p.detalle, lineas: p.lineas }; });
  });
  return out;
}


// ══════════════════════════ Lo que hizo cada documento ═════════════════════

/**
 * Un duplicado se mide por lo que hizo, no por existir (pedido del usuario, 13/11/2026). Cada tipo de efecto:
 *   pill: el color de su etiqueta en la pantalla · critico: siempre CRÍTICO, sin importar el monto · dinero: entra en la
 *   tarjeta «Cobrado o cargado de más» (dinero de un cliente o de un proveedor afectado de más).
 * «Cobrado dos veces siempre crítico» lo decidió el usuario; la corrección que creó un efecto también lo es (14/05/2026:
 * una devolución sobre una factura que no había movido nada metió al inventario mercancía que nunca salió). Lo que no
 * movió nada es «sin efecto»: se enseña en gris para que alguien lo anule, nunca como crítico.
 */
var ADOC_EFECTO = {
  cobrado:    { pill: 'mal', critico: true, dinero: true },
  mala:       { pill: 'mal', critico: true, dinero: true },
  cargado:    { pill: 'mal', dinero: true },
  proveedor:  { pill: 'mal', dinero: true },
  acreditado: { pill: 'mal', dinero: true },
  inventario: { pill: 'amb' },
  parte:      { pill: 'amb', dinero: true },
  sin:        { pill: 'gris' },
  corregido:  { dinero: true },
  info:       { dinero: true }
};

/** Lo que hizo cada documento de los duplicados que se devuelven. Deja en cada caso `efecto` (ver _adocLeerEfecto_). */
function _adocEfectos_(casos, config, ctx, avisos) {
  var NOMBRE = { DPE: "D' Plásticos Edison", OPT: 'Optimar' };
  ['DPE', 'OPT'].forEach(function (emp) {
    var mios = casos.filter(function (c) { return c.emp === emp && c.efe && c.efe.docs.length; });
    if (!mios.length) return;
    var listas = { F: [], V: [], X: [], R: [] };
    mios.forEach(function (c) { c.efe.docs.forEach(function (d) { if (listas[c.efe.t].indexOf(d[0]) < 0) listas[c.efe.t].push(d[0]); }); });
    var D = { F: {}, D: {}, N: {}, V: {}, X: {}, R: {} };
    try {
      var largo = Math.max(listas.F.length, listas.V.length, listas.X.length, listas.R.length);
      for (var i = 0; i < largo; i += ADOC.MAX_LISTA) {
        var corte = function (xs) { return xs.slice(i, i + ADOC.MAX_LISTA); };
        var filas = _adocSql_(_adocSqlEfectos_((emp === 'OPT' ? config.dbSic : config.dbDpe) + '.dbo.', corte(listas.F), corte(listas.V), corte(listas.X), corte(listas.R)), ctx);
        var doc = {};
        filas.forEach(function (r) {
          if (r.e !== 'Doc') return;
          var x = { k: String(r.k || '').trim(), estado: String(r.Estado || '').trim(), inv: false, cli: r.t === 'N', cob: false, abierto: false };
          var fac = String(r.Fac || '').trim();
          doc[r.t + '|' + x.k] = x;
          if (r.t === 'D' || r.t === 'N') (D[r.t][fac] = D[r.t][fac] || []).push(x); else D[r.t][x.k] = x;
        });
        filas.forEach(function (r) {
          var x = doc[r.t + '|' + String(r.k || '').trim()];
          if (x && r.e !== 'Doc') x[{ Inv: 'inv', Cli: 'cli', Cob: 'cob', Abierto: 'abierto' }[r.e]] = true;
        });
      }
    } catch (e) {
      avisos.push('No se pudo leer lo que hizo cada documento en ' + NOMBRE[emp] + ' (' + String(e.message).substring(0, 120) + '): esos casos tienen el nivel de siempre.');
      return;
    }
    mios.forEach(function (c) { c.efecto = _adocLeerEfecto_(c, D); });
  });
}

/**
 * La lectura de un caso por lo que hicieron sus documentos. Devuelve { tipo, n, cols, filas, doble, nota, hacer } o null
 * si falta algún documento (entonces el caso se queda como estaba). `filas` = [[etiqueta, efecto 1, efecto 2…, aviso]],
 * con 1, 0 o null (no aplica); `doble` = las columnas que siguen duplicadas.
 */
function _adocLeerEfecto_(c, D) {
  var t = c.efe.t, docs = c.efe.docs;
  if (docs.some(function (d) { return !D[t][d[0]]; })) return null;
  var e = { tipo: '', n: 0, cols: [], filas: [], doble: [], nota: '', hacer: '' };
  var abierto = c.tipo !== 'corregido';

  if (t === 'F') {
    e.cols = ['Inventario', 'Cliente', 'Cobro'];
    var fs = docs.map(function (d) { return { doc: d[0], et: d[1], x: D.F[d[0]] }; });
    var vivas = fs.filter(function (o) { return o.x.estado !== 'Anulada'; });
    var corr = function (o) {
      return (D.D[o.doc] || []).map(function (d) { return { et: 'Devolución ' + d.k + ' de la ' + o.doc, nombre: 'la devolución ' + d.k, inv: d.inv, cli: d.cli }; })
        .concat((D.N[o.doc] || []).map(function (n) { return { et: 'Nota de crédito ' + n.k + ' de la ' + o.doc, nombre: 'la nota de crédito ' + n.k, inv: false, cli: true }; }));
    };
    var cuenta = function (f) { return vivas.filter(f).length; };
    var inv = cuenta(function (o) { return o.x.inv; }), cli = cuenta(function (o) { return o.x.cli; });
    var cob = cuenta(function (o) { return o.x.cli && o.x.cob; });
    var devInv = cuenta(function (o) { return corr(o).some(function (d) { return d.inv; }); });
    var devCli = cuenta(function (o) { return corr(o).some(function (d) { return d.cli; }); });
    // Una corrección que creó un efecto: devolución que metió al inventario lo que la factura no sacó, o cualquier
    // corrección sobre una factura que no movió nada. (No se juzga el crédito sobre una factura sin cargo que sí movió
    // inventario: en el contado el cobro está en la caja, no en la cuenta.)
    var mala = vivas.filter(function (o) { return corr(o).some(function (d) { return (d.inv && !o.x.inv) || (!o.x.inv && !o.x.cli); }); })[0];
    var dobInv = inv - devInv >= 2, dobCli = cli - devCli >= 2;
    // La factura que se deshace: la que se guardó a medias, si la hay; si no, la última.
    var conEfecto = vivas.filter(function (o) { return o.x.inv || o.x.cli; });
    var deshacer = (conEfecto.filter(function (o) { return o.x.abierto; })[0] || conEfecto[conEfecto.length - 1] || {}).doc;
    var vacia = vivas.filter(function (o) { return !o.x.inv && !o.x.cli; })[0];
    if (mala) {
      var cm = corr(mala).filter(function (d) { return (d.inv && !mala.x.inv) || (!mala.x.inv && !mala.x.cli); })[0];
      e.tipo = 'mala';
      e.nota = 'La factura ' + mala.doc + ' no movió el inventario' + (mala.x.cli ? '' : ' ni se le cargó al cliente') + ', y aun así se le hizo ' + cm.nombre +
        (cm.inv ? ': metió al inventario mercancía que nunca salió' : '') + (cm.cli && !mala.x.cli ? (cm.inv ? ' y' : ':') + ' le acreditó al cliente un cargo que no existía' : '') + '.';
      e.hacer = 'Con Contabilidad: reversar ' + cm.nombre + ' y anular la factura ' + mala.doc + '.';
    } else if (abierto && dobCli && cob >= 2) {
      e.tipo = 'cobrado'; e.n = cob; e.doble = (dobInv ? [0] : []).concat([1, 2]);
      e.nota = 'Las ' + cli + ' facturas ' + (dobInv ? 'salieron del inventario, ' : '') + 'se le cargaron al cliente y ' + (cob === cli ? 'todas' : cob) + ' tienen un cobro aplicado.';
      e.hacer = (dobInv ? 'Devolución de la factura ' + deshacer + ' (vuelve el inventario y se quita el cargo)' : 'Nota de crédito a la factura ' + deshacer) +
        ' y devolverle al cliente lo que pagó de más, o aplicárselo a otra factura.';
    } else if (abierto && dobCli) {
      e.tipo = 'cargado'; e.n = cli - devCli; e.doble = (dobInv ? [0] : []).concat([1]);
      e.nota = 'Las ' + cli + ' facturas ' + (dobInv ? 'movieron el inventario y ' : '') + 'están en la cuenta del cliente. Todavía no las ha pagado todas.';
      e.hacer = (dobInv ? 'Devolución' : 'Nota de crédito') + ' de la factura ' + deshacer + ' antes de que el cliente la pague.';
    } else if (abierto && dobInv) {
      e.tipo = 'inventario'; e.n = inv - devInv; e.doble = [0];
      e.nota = 'Las ' + inv + ' facturas sacaron la mercancía del inventario; al cliente se le cargó ' + (cli ? 'una sola' : 'ninguna en su cuenta (si es de contado, lo cobrado está en la caja)') + '.';
      e.hacer = 'Devolución de la factura ' + deshacer + ' para que vuelva el inventario. Si es de contado, revisar en el cierre de caja si se cobró dos veces.';
    } else if (!abierto) {
      e.tipo = 'corregido';
    } else if (inv >= 2 || cli >= 2 || vivas.length < 2) {
      e.tipo = 'parte';
      e.nota = 'Una de las facturas tiene corrección, pero no la cubre del todo.';
    } else if (!vacia) {
      // Cada factura movió una cosa distinta (una solo el inventario, otra solo la cuenta): no hay una que anular.
      e.tipo = 'info';
      e.nota = 'Cada factura movió una cosa distinta: se revisa con Contabilidad.';
    } else {
      e.tipo = 'sin';
      e.nota = 'La factura ' + vacia.doc + (vacia.x.abierto ? ' se quedó a medio guardar: ' : ' ') + 'no movió el inventario ni se le cargó al cliente. ' +
        'Sí gastó su comprobante fiscal y sale en la lista de ventas.';
      e.hacer = 'Anular la factura ' + vacia.doc + '. No usar devolución ni nota de crédito: meterían al inventario mercancía que nunca salió.';
    }
    fs.forEach(function (o) {
      e.filas.push([o.et + (o.x.estado === 'Anulada' ? ' · anulada' : o.x.abierto ? ' · a medio guardar' : ''), o.x.inv ? 1 : 0, o.x.cli ? 1 : 0, o.x.cob ? 1 : 0, '']);
      corr(o).forEach(function (d) {
        var malaEsta = o === mala && ((d.inv && !o.x.inv) || (!o.x.inv && !o.x.cli));
        e.filas.push([d.et, d.inv ? 1 : 0, d.cli ? 1 : 0, null, malaEsta ? 'no correspondía' : '']);
      });
    });
  } else if (t === 'V') {
    e.cols = ['Inventario', 'Cliente'];
    var vs = docs.map(function (d) { return { et: d[1], x: D.V[d[0]] }; });
    var vi = vs.filter(function (o) { return o.x.inv; }).length, vc = vs.filter(function (o) { return o.x.cli; }).length;
    if (vc >= 2) {
      e.tipo = 'acreditado'; e.n = vc; e.doble = (vi >= 2 ? [0] : []).concat([1]);
      e.nota = 'Las ' + vc + ' devoluciones le acreditaron al cliente' + (vi >= 2 ? ' y metieron la mercancía al inventario' : '') + '.';
      e.hacer = 'Confirmar con ventas cuánto se devolvió de verdad; la devolución que sobra se reversa.';
    } else if (vi >= 2) {
      e.tipo = 'inventario'; e.n = vi; e.doble = [0];
      e.nota = 'Las ' + vi + ' devoluciones metieron la mercancía al inventario; al cliente se le acreditó ' + (vc ? 'una' : 'ninguna') + '.';
    } else {
      e.tipo = 'sin';
      e.nota = 'Solo una de las devoluciones movió algo: la otra no metió mercancía al inventario ni le acreditó al cliente.';
      e.hacer = 'Anular la devolución que no movió nada.';
    }
    vs.forEach(function (o) { e.filas.push([o.et, o.x.inv ? 1 : 0, o.x.cli ? 1 : 0, '']); });
  } else if (t === 'X') {
    e.cols = ['Inventario'];
    var xs = docs.map(function (d) { return { et: d[1], x: D.X[d[0]] }; });
    var xi = xs.filter(function (o) { return o.x.inv; }).length;
    if (!abierto) e.tipo = 'corregido';
    else if (xi >= 2) { e.tipo = 'inventario'; e.n = xi; e.doble = [0]; e.nota = 'Las ' + xi + ' transacciones llegaron al kardex.'; }
    else {
      var quieta = xs.filter(function (o) { return !o.x.inv; })[0];
      e.tipo = 'sin';
      e.nota = 'La ' + quieta.et.toLowerCase() + ' no llegó al kardex (está «' + (quieta.x.estado || 'sin estado') + '»): no movió el inventario.';
      e.hacer = 'Anular la ' + quieta.et.toLowerCase() + ': no movió nada.';
    }
    xs.forEach(function (o) { e.filas.push([o.et + (o.x.estado && o.x.estado !== 'Completa' ? ' · ' + o.x.estado.toLowerCase() : ''), o.x.inv ? 1 : 0, '']); });
  } else {
    e.cols = ['Inventario', 'Proveedor'];
    var rs = docs.map(function (d) { return { et: d[1], x: D.R[d[0]] }; });
    var ri = rs.filter(function (o) { return o.x.inv; }).length, rp = rs.filter(function (o) { return o.x.cli; }).length;
    var donde = (ri >= 2 ? ' y entraron al inventario' : ri === 1 ? '; al inventario entró una' : '; ninguna entró al inventario');
    if (c.efe.soloInfo) {
      e.tipo = 'info';
      e.nota = rp + ' de las ' + rs.length + ' recepciones están en la cuenta del proveedor' + donde + '. Traen contenidos distintos: puede ser una factura repartida.';
    } else if (rp >= 2) {
      e.tipo = 'proveedor'; e.n = rp; e.doble = (ri >= 2 ? [0] : []).concat([1]);
      e.nota = 'Las ' + rp + ' recepciones están en la cuenta del proveedor con el mismo comprobante' + donde + '.';
      e.hacer = 'Confirmar con Compras antes de pagar: la cuenta del proveedor tiene esta factura ' + rp + ' veces.';
    } else if (ri >= 2) {
      e.tipo = 'inventario'; e.n = ri; e.doble = [0];
      e.nota = 'Las ' + ri + ' recepciones entraron al inventario; al proveedor se le cargó ' + (rp ? 'una' : 'ninguna') + '.';
    } else {
      e.tipo = 'sin';
      e.nota = 'Solo una de las recepciones movió algo.';
      e.hacer = 'Anular la recepción que no movió nada.';
    }
    rs.forEach(function (o) { e.filas.push([o.et, o.x.inv ? 1 : 0, o.x.cli ? 1 : 0, '']); });
  }
  return e;
}

/** La etiqueta corta del efecto: va junto al título del caso y en la columna 20_EFECTO del Excel. */
function _adocEtiquetaEfecto_(e) {
  if (!e) return '';
  return {
    cobrado: 'Cobrado ' + e.n + ' veces', mala: 'La corrección no corresponde', cargado: 'Cargado ' + e.n + ' veces, sin cobrar',
    proveedor: 'Cargado ' + e.n + ' veces al proveedor', acreditado: 'Acreditado ' + e.n + ' veces al cliente', inventario: 'Inventario ' + e.n + ' veces',
    parte: 'Corregido en parte', sin: 'Sin efecto: anular'
  }[e.tipo] || '';
}


// ══════════════════════════ El reporte ═════════════════════════════════════

/**
 * 🧬 Auditoría de documentos del SIC: duplicados, anulados y rehechos.
 * Filtros: fechaInicio, fechaFin (por defecto los últimos 30 días; máximo un
 * año), sucursal (102 = Optimar; 101, 202, 203 = D' Plásticos Edison; vacío =
 * las dos empresas), texto.
 * Devuelve { kpis, data, trazas, productos, ajustes, articulos, resumen, personas, avisos, nota }. `trazas` trae, por la
 * llave de cada caso (columna 18_CASO), los pasos de su trazabilidad; `productos` y `ajustes`, lo que trae cada documento
 * y los ajustes de inventario de esos productos (ver _adocProductosYAjustes_).
 */
function getReporteAuditoriaDocumentos_(filtros) {
  filtros = filtros || {};
  var config = getDbConfig_();
  var hoy = Utilities.formatDate(new Date(), SCRIPT_TIMEZONE, 'yyyy-MM-dd');
  var desde = _adocIso_(filtros.fechaInicio) || _adocSumar_(hoy, -ADOC.DIAS_DEFECTO);
  var hasta = _adocIso_(filtros.fechaFin) || hoy;
  var avisos = [];
  if (desde > hasta) { var t = desde; desde = hasta; hasta = t; avisos.push('El rango estaba al revés: se invirtió para poder calcular.'); }
  if (_adocDias_(desde, hasta) > ADOC.MAX_DIAS) {
    throw new Error('El rango tiene ' + _adocDias_(desde, hasta) + ' días y el máximo es ' + ADOC.MAX_DIAS + '. Acorte el rango.');
  }
  var suc = String(filtros.sucursal || '').trim();
  var empresas = suc === '102' ? ['OPT'] : suc ? ['DPE'] : ['DPE', 'OPT'];

  var ctx = { consultas: 0, ms: 0 };
  var casos = [], personas = {};
  var cancelados = { total: 0, nacieron: 0, despues: 0, sinRastro: 0, conDespacho: 0 };
  var fuera = { decimales: 0, pedidosGemelosSinDobleFactura: 0, coincidenciaDeSuma: 0 };
  empresas.forEach(function (emp) {
    var r;
    try { r = _adocEmpresa_(emp, emp === 'OPT' ? config.dbSic : config.dbDpe, desde, hasta, ctx); }
    catch (e) {
      if (emp === 'DPE' || empresas.length === 1) throw new Error('Error Auditoría de documentos: ' + e.message);
      avisos.push('No se pudo auditar Optimar (' + String(e.message).substring(0, 160) + '). Lo que se ve es solo D\' Plásticos Edison.');
      return;
    }
    casos = casos.concat(r.casos);
    Object.keys(r.cancelados).forEach(function (k) { cancelados[k] += r.cancelados[k]; });
    Object.keys(r.fuera).forEach(function (k) { fuera[k] += r.fuera[k]; });
    Object.keys(r.personas).forEach(function (k) { personas[k] = r.personas[k]; });
  });

  if (suc && suc !== '102') casos = casos.filter(function (c) { return String(c.suc) === suc || c.suc === ''; });
  var SIN_PISO = { M1: 1, A1: 1, A3: 1 };
  casos.forEach(function (c) {
    var base = c.alerta === 'R2' && c.cambio !== undefined ? c.cambio : c.monto;
    c.nivel = _adocNivel_(c.tipo, base === undefined ? null : base, !!SIN_PISO[c.alerta]);
  });
  // Lo que hizo cada documento de los duplicados (13/11/2026). Cobrado dos veces y la corrección que creó un efecto son
  // siempre críticos, aunque valgan poco; lo que no movió nada pasa a SIN EFECTO; lo demás se queda con el nivel de su
  // monto. Lo explicado no se mira: no se devuelve. Si el SIC no responde, los niveles son los de siempre y se avisa.
  try { _adocEfectos_(casos.filter(function (c) { return c.efe && c.nivel !== 'INFORMATIVO'; }), config, ctx, avisos); }
  catch (e) { avisos.push('No se pudo leer lo que hizo cada documento (' + String(e.message).substring(0, 160) + '): los niveles son los de siempre.'); }
  casos.forEach(function (c) {
    var e = c.efecto;
    if (!e || c.nivel === 'INFORMATIVO') return;
    if (ADOC_EFECTO[e.tipo].critico) c.nivel = 'CRÍTICO';
    else if (e.tipo === 'sin' && (c.nivel === 'CRÍTICO' || c.nivel === 'OBSERVACIÓN')) c.nivel = 'SIN EFECTO';
    if (e.hacer) c.revisar = e.hacer;
    if (e.nota) c.lectura += ' ' + e.nota;
  });
  // Los que no eran un problema (INFORMATIVO) y los de muy poco monto (BAJO) NO SE DEVUELVEN: ni a la pantalla ni al
  // Excel. Tuvieron su filtro («Explicados») y el usuario lo quitó el 11/11/2026: «no me aporta absolutamente nada».
  // Se siguen clasificando para no confundirlos con lo que hay que atender, y se cuentan para que la ayuda diga
  // cuántos quedaron fuera.
  fuera.explicados = casos.filter(function (c) { return c.nivel === 'INFORMATIVO'; }).length;
  fuera.menores = casos.filter(function (c) { return c.nivel === 'BAJO'; }).length;
  casos = casos.filter(function (c) { return c.nivel !== 'INFORMATIVO' && c.nivel !== 'BAJO'; });
  var texto = String(filtros.texto || '').trim().toUpperCase();
  if (texto.length > 2) {
    casos = casos.filter(function (c) {
      return [c.quien, c.docs.join(' '), c.estado, c.alerta, c.detalle.join(' ')].join(' ').toUpperCase().indexOf(texto) >= 0;
    });
  }
  casos.sort(function (a, b) {
    return ADOC_ORDEN[a.nivel] - ADOC_ORDEN[b.nivel] || Math.abs(b.monto || 0) - Math.abs(a.monto || 0) || (a.fecha < b.fecha ? 1 : a.fecha > b.fecha ? -1 : 0) ||
      (a.alerta < b.alerta ? -1 : a.alerta > b.alerta ? 1 : 0) || (String(a.docs[0]) < String(b.docs[0]) ? -1 : 1);
  });

  var cuenta = function (f) { return casos.filter(f).length; };
  var cuentan = casos.filter(function (c) { return c.nivel === 'CRÍTICO' || c.nivel === 'OBSERVACIÓN'; });
  var porAlerta = {};
  casos.forEach(function (c) {
    var a = porAlerta[c.alerta] = porAlerta[c.alerta] || { que: ADOC_QUE[c.alerta], grupo: ADOC_GRUPO[c.alerta.charAt(0)], total: 0, criticos: 0, observacion: 0, sinEfecto: 0, corregidos: 0, informativos: 0, bajos: 0 };
    a.total += 1;
    a[{ 'CRÍTICO': 'criticos', 'OBSERVACIÓN': 'observacion', 'SIN EFECTO': 'sinEfecto', 'CORREGIDO': 'corregidos', 'INFORMATIVO': 'informativos', 'BAJO': 'bajos' }[c.nivel]] += 1;
  });
  // La tarjeta de dinero: lo que sigue abierto y le tocó el dinero a un cliente o a un proveedor. Un duplicado que solo
  // movió el inventario o que no movió nada no suma; uno del que no se pudo leer el efecto, sí (como antes).
  var sinCorregir = cuentan.filter(function (c) { return c.alerta.charAt(0) === 'D' && (!c.efecto || ADOC_EFECTO[c.efecto.tipo].dinero); });
  var efectos = {};
  casos.forEach(function (c) {
    if (c.efecto) efectos[c.id] = { tipo: c.efecto.tipo, etiqueta: _adocEtiquetaEfecto_(c.efecto), cols: c.efecto.cols, filas: c.efecto.filas, doble: c.efecto.doble, nota: c.efecto.nota };
  });
  var trazas = {};
  casos.forEach(function (c) { trazas[c.id] = c.pasos; });

  // Los productos de cada documento y los ajustes de inventario que se les hicieron después. Si no se pueden leer, la
  // lista de casos sale igual y lo dice.
  var extra = { productos: {}, ajustes: {}, articulos: {}, personas: {} };
  try { extra = _adocProductosYAjustes_(casos, config, ctx, avisos); }
  catch (e) { avisos.push('No se pudieron leer los productos de los casos ni sus ajustes de inventario (' + String(e.message).substring(0, 160) + '). La lista de casos está completa.'); }
  Object.keys(extra.personas).forEach(function (k) { if (!personas[k]) personas[k] = extra.personas[k]; });
  var mismaCantidad = function (aj) { return aj.filter(function (p) { return p.lineas.some(function (l) { return l[2]; }); }).length; };
  var resumenAjustes = function (c) {
    var aj = extra.ajustes[c.id];
    if (!aj) return '';
    var iguales = mismaCantidad(aj);
    return aj.length + (aj.length === 1 ? ' ajuste' : ' ajustes') + (iguales ? ', ' + iguales + ' por la misma cantidad' : '');
  };

  return {
    // Tres tarjetas: lo que hay que mirar y cuánto dinero es. El resto de las cuentas va en `resumen` y en los botones.
    kpis: {
      'Críticos': cuenta(function (c) { return c.nivel === 'CRÍTICO'; }),
      'Por revisar': cuenta(function (c) { return c.nivel === 'OBSERVACIÓN'; }),
      'Cobrado o cargado de más RD$': Math.round(sinCorregir.reduce(function (s, c) { return s + (c.monto || 0); }, 0) * 100) / 100
    },
    avisos: avisos,
    trazas: trazas,
    efectos: efectos,
    productos: extra.productos,
    ajustes: extra.ajustes,
    articulos: extra.articulos,
    resumen: {
      desde: desde, hasta: hasta, empresas: empresas, porAlerta: porAlerta, cancelados: cancelados, fuera: fuera,
      cuentas: {
        corregidos: cuenta(function (c) { return c.nivel === 'CORREGIDO'; }),
        duplicadosSinCorregir: sinCorregir.length, reescritas: cuenta(function (c) { return c.alerta === 'M1'; }), borrados: cuenta(function (c) { return c.alerta === 'A3'; }),
        conAjustes: cuenta(function (c) { return !!extra.ajustes[c.id]; }),
        conAjusteIgual: cuenta(function (c) { return !!extra.ajustes[c.id] && mismaCantidad(extra.ajustes[c.id]) > 0; }),
        sinEfecto: cuenta(function (c) { return c.nivel === 'SIN EFECTO'; }),
        cobradoDosVeces: cuenta(function (c) { return !!c.efecto && c.efecto.tipo === 'cobrado'; }),
        correccionesQueNoCorresponden: cuenta(function (c) { return !!c.efecto && c.efecto.tipo === 'mala'; })
      },
      umbrales: { minimo: ADOC.MONTO_MINIMO, critico: ADOC.MONTO_CRITICO, minutos: ADOC.MIN_PROBABLE, diasInventario: ADOC.DIAS_INVENTARIO, diasRehecho: ADOC.DIAS_REHECHO },
      consultas: ctx.consultas, ms: ctx.ms
    },
    personas: personas,
    nota: 'Cada fila es un caso, no un documento: dos pedidos iguales son un caso. «Creado» sale del rastro del SIC; «fecha» y «dueño», del documento, cuando el programa no dejó rastro. ' +
      'El SIC no anota quién cancela ni quién borra, y de una recepción reescrita no guarda qué traía antes. ' +
      'De un cliente genérico, dos facturas o dos pedidos iguales solo cuentan si se hicieron con ' + ADOC.SEG_GENERICO + ' segundos o menos de diferencia. ' +
      'Las flechas moradas marcan los casos cuyos productos tuvieron después un ajuste de inventario (ajuste positivo, ajuste negativo o toma física, ' +
      'desde el primer documento del caso hasta hoy; el 101 y el 102 se miran juntos). «Misma cantidad» es una pista, no una prueba. ' +
      'Un duplicado se mide por lo que hizo: si sacó el inventario, si se le cargó al cliente (o al proveedor) y si se cobró. Cobrado dos veces es crítico siempre; ' +
      'lo que no movió nada sale en gris como «sin efecto» (se anula); la tarjeta de dinero suma solo lo cobrado o cargado de más.',
    data: casos.map(function (c) {
      return {
        '01_NIVEL': c.nivel,
        '02_ALERTA': c.alerta,
        '03_QUE_PASO': ADOC_QUE[c.alerta],
        '04_FECHA': c.fecha,
        '05_EMPRESA': c.emp,
        '06_SUCURSAL': c.suc === '' ? '' : String(c.suc),
        '07_CON_QUIEN': c.quien,
        '08_DOCUMENTOS': c.docs.join(' · '),
        '09_MONTO_RD': c.monto === null || c.monto === undefined ? '' : Math.round(c.monto * 100) / 100,
        '10_SEPARACION': c.separacion || '',
        '11_USUARIOS': c.usuarios.join(' · '),
        '12_ESTADO': c.estado,
        '13_LECTURA': c.lectura,
        '14_CONTENIDO': c.contenido || '',
        '15_DETALLE': c.detalle.join('\n'),
        // Siempre presente: el Excel toma las columnas de la primera fila.
        '16_CAMBIO_RD': c.cambio === undefined ? '' : Math.round(c.cambio * 100) / 100,
        '17_QUE_REVISAR': c.revisar || '',
        // La llave del caso: con ella la pantalla busca sus pasos en `trazas`, y sus productos y ajustes.
        '18_CASO': c.id,
        // Para el Excel: cuántos ajustes de inventario tuvieron sus productos desde que empezó el caso.
        '19_AJUSTES': resumenAjustes(c),
        // Lo que hizo el duplicado («Cobrado 2 veces», «Sin efecto: anular»…); vacío si no aplica o ya se corrigió.
        '20_EFECTO': _adocEtiquetaEfecto_(c.efecto)
      };
    })
  };
}
