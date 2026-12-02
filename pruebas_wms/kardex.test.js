// kardex.test.js — El Kárdex cruza cada venta con SU factura (plan con visto bueno de la dirección el 01/12/2026).
//
// Hasta ese día el Kárdex comparaba el número del movimiento (11 cifras: sucursal + número de factura) con el
// «DocumentoID» de la factura (12 cifras): no cruzaba ninguna, y todas las ventas salían «sin dato» y con el tipo «OTRO».
// Aquí el SIC no entra: se mira la consulta que el Kárdex arma y lo que hace con las filas que le llegan. Lo que esa
// consulta trae de verdad se mide con planificacion/kardex/medir_kardex.js, fuera de horas de trabajo.
// El producto, sus dependientes y los movimientos son INVENTADOS aquí.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const SKU = '001002010001', DEP = '001002010009';

/** Un WMS con el SIC de mentira: anota cada consulta y contesta según cuál sea. */
function wms(o) {
  o = o || {};
  const gas = crearGas({ archivos: SERVIDOR });
  gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); gas.props.set('WS_URL_SIC', 'http://sic-de-prueba');
  gas.props.set('DB_NAME_DPE', 'dbDPE'); gas.props.set('DB_NAME_SIC', 'dbOPT');
  const w = { gas, c: gas.ctx, consultas: [] };
  gas.sql = (q) => {
    w.consultas.push(q);
    if (/SaldoInicial/.test(q)) return [{ SaldoInicial: 100 }];
    if (/TinvArticulosDependientes/.test(q) && !/MovimientosBase/.test(q)) {
      if (o.sinDependientes === 'falla') throw new Error('el SIC no contestó');
      return [{ Art: '', Factor: 1, N: 1 }].concat(o.sinDependientes ? [] : [{ Art: DEP + '   ', Factor: 0.01, N: null }]);
    }
    return o.movimientos || [
      { MovimientoID: 1, Fecha: '2026-11-03 09:00:00', ClaseMovimientoID: 6, TipoMovimiento: 'Despacho a clientes', Accion: 'Salida', Referencia: '10110039432', Observacion: '', Cantidad: 10, Costo: 50, AuditVentas: 'NORMAL', MargenPct: 12.5, AuditTraslado: 'N/A' },
      { MovimientoID: 2, Fecha: '2026-11-04 09:00:00', ClaseMovimientoID: 6, TipoMovimiento: 'Despacho a clientes', Accion: 'Salida', Referencia: '10110039433', Observacion: '', Cantidad: 5, Costo: 50, AuditVentas: 'SIN_DATO', MargenPct: null, AuditTraslado: 'N/A' },
      { MovimientoID: 3, Fecha: '2026-11-05 09:00:00', ClaseMovimientoID: 2, TipoMovimiento: 'Entrada por compra', Accion: 'Entrada', Referencia: '55', Observacion: '', Cantidad: 40, Costo: 50, AuditVentas: 'N/A', MargenPct: null, AuditTraslado: 'N/A' },
      { MovimientoID: 4, Fecha: '2026-11-06 09:00:00', ClaseMovimientoID: 9, TipoMovimiento: 'Ajuste de inventario', Accion: 'Salida', Referencia: '77', Observacion: '', Cantidad: 1, Costo: 50, AuditVentas: 'N/A', MargenPct: null, AuditTraslado: 'N/A' }];
  };
  w.kardex = () => JSON.parse(JSON.stringify(w.c.getReporteKardex_({ sku: SKU, suc: '101', ini: '2026-11-01', fin: '2026-11-30' })));
  w.movs = () => w.consultas.filter((q) => /MovimientosBase/.test(q) && /AuditVentas/.test(q))[0];
  return w;
}

test('el Kárdex cruza la venta con su factura por sucursal + número de factura, no por el «DocumentoID»', () => {
  const w = wms();
  const k = w.kardex();
  assert.strictEqual(k.error, undefined, JSON.stringify(k).substring(0, 200));
  const q = w.movs();
  assert.ok(q, 'armó la consulta de los movimientos');
  // El movimiento trae la sucursal de su documento y de qué empresa es.
  assert.ok(/m\.SucursalID AS SucDoc, 'DPE' AS Emp/.test(q) && /m\.SucursalID AS SucDoc, 'OPT' AS Emp/.test(q));
  // El cruce: la empresa, la sucursal, y el número de factura sacado del documento (lo que va después de la sucursal).
  assert.ok(q.indexOf("ON u.ClaseMovimientoID = 6 AND vd.Emp = u.Emp AND vd.SucursalID = u.SucDoc AND vd.FacturaID = TRY_CAST(SUBSTRING(CAST(u.Referencia AS varchar(40)), LEN(CAST(u.SucDoc AS varchar(10))) + 1, 40) AS int)") > 0, q.substring(q.indexOf('LEFT JOIN (SELECT'), q.indexOf('LEFT JOIN (SELECT') + 900));
  assert.ok(!/u\.Referencia = vd\.DocumentoID/.test(q), 'el cruce de antes ya no está');
  // Las facturas: de las dos empresas, una fila por factura, desde 30 días antes de la ventana.
  assert.ok(/FROM dbDPE\.dbo\.TvenFacturas f WITH \(NOLOCK\) JOIN dbDPE\.dbo\.TvenFacturasDetalle x WITH \(NOLOCK\) ON x\.FacturaID = f\.FacturaID AND x\.SucursalID = f\.SucursalID/.test(q));
  assert.ok(/FROM dbOPT\.dbo\.TvenFacturas f WITH \(NOLOCK\) JOIN dbOPT\.dbo\.TvenFacturasDetalle x/.test(q));
  assert.strictEqual((q.match(/GROUP BY x\.SucursalID, x\.FacturaID/g) || []).length, 2, 'sumadas por factura: el cruce no puede repetir un movimiento');
  assert.ok(/f\.Fecha >= DATEADD\(day, -30, CONVERT\(DATETIME, '2026-11-01 00:00:00', 120\)\)/.test(q));
  // El sitio del SIC no se toca: ni comentarios de línea ni dos sentencias.
  assert.ok(!/--|;/.test(q));
});

test('entran las líneas facturadas con un código dependiente, convertidas con su factor', () => {
  let w = wms();
  w.kardex();
  let q = w.movs();
  assert.ok(q.indexOf("x.ArticuloID IN ('" + SKU + "','" + DEP + "')") > 0, 'el producto y su dependiente (sin los espacios que trae el SIC)');
  assert.ok(q.indexOf("SUM(x.Cantidad * CASE x.ArticuloID WHEN '" + DEP + "' THEN 0.01000000 ELSE 1 END) AS Cantidad") > 0);
  // Los dependientes se leen aparte, en una consulta chica, ANTES de la grande.
  const chica = w.consultas.findIndex((x) => /TinvArticulosDependientes/.test(x) && !/MovimientosBase/.test(x));
  assert.ok(chica >= 0 && chica < w.consultas.indexOf(q) && w.consultas.length === 3, 'tres consultas: el saldo, la chica y los movimientos');
  assert.ok(!/TinvArticulosDependientes/.test(q), 'dentro de la grande no se resuelven: así tardaba 40 segundos');
  // Un producto sin dependientes.
  w = wms({ sinDependientes: true });
  w.kardex();
  q = w.movs();
  assert.ok(q.indexOf("x.ArticuloID IN ('" + SKU + "')") > 0 && /SUM\(x\.Cantidad \* 1\) AS Cantidad/.test(q));
});

test('el margen es sobre el precio sin ITBIS: (precio sin ITBIS − costo) / precio sin ITBIS (dirección, 02/12/2026)', () => {
  const w = wms();
  w.kardex();
  const q = w.movs();
  // El precio sin ITBIS de cada factura: su SubTotal menos su Descuento (el Neto lleva el ITBIS).
  assert.strictEqual((q.match(/SUM\(x\.SubTotal - x\.Descuento\) AS Venta/g) || []).length, 2, 'en las dos empresas');
  assert.ok(!/x\.Neto|vd\.Neto/.test(q), 'el Neto (con ITBIS) ya no entra');
  // Las tres fórmulas (rojo, naranja y el número): sobre el precio, con el costo tal cual (el del SIC no trae ITBIS).
  const margen = '((vd.Venta / vd.Cantidad) - u.Costo) / (vd.Venta / vd.Cantidad) * 100';
  assert.strictEqual(q.split(margen).length - 1, 3, 'las tres fórmulas, sobre el precio sin ITBIS');
  assert.ok(q.indexOf('WHEN ' + margen + ' >= 50 THEN \'ALERTA_ROJO\'') > 0, 'rojo desde el 50 % del precio (vender a dos veces el costo)');
  assert.ok(q.indexOf('WHEN ' + margen + ' <= 0 THEN \'ALERTA_NARANJA\'') > 0, 'naranja por debajo del costo');
  assert.ok(q.indexOf('ROUND(' + margen + ', 1)') > 0);
  assert.ok(!/1\.18|u\.Costo \* /.test(q), 'ni un 1.18 ni un costo multiplicado: el ITBIS no entra en ningún lado');
  assert.ok(!/\/ \(u\.Costo|\/ u\.Costo/.test(q), 'ninguna fórmula queda sobre el costo');
  // Sin precio (venta en cero) es «sin dato», no una división por cero.
  assert.ok(/WHEN ISNULL\(vd\.Venta,0\) <= 0 OR ISNULL\(vd\.Cantidad,0\) <= 0 OR ISNULL\(u\.Costo,0\) <= 0 THEN 'SIN_DATO'/.test(q));
  // La consulta chica ya no lee el ITBIS del producto: no hace falta.
  const chica = w.consultas.find((x) => /TinvArticulosDependientes/.test(x) && !/MovimientosBase/.test(x));
  assert.ok(!/Itbis/i.test(chica));
});

test('dentro de un mismo movimiento, el orden es el renglón tal como lo guardó el SIC (dirección, 02/12/2026)', () => {
  const w = wms();
  w.kardex();
  const q = w.movs();
  assert.strictEqual((q.match(/SELECT d\.MovimientoID, d\.RowID, /g) || []).length, 2, 'el renglón viaja de las dos empresas');
  assert.ok(/ORDER BY u\.MovimientoID ASC, u\.Emp ASC, u\.RowID ASC$/.test(q), 'por movimiento y, dentro, por su renglón');
});

test('si los dependientes no se pueden leer, el Kárdex sale igual y las ventas quedan «sin dato»: nunca con un margen mal calculado', () => {
  const w = wms({ sinDependientes: 'falla' });
  const k = w.kardex();
  assert.strictEqual(k.error, undefined);
  assert.strictEqual(k.movimientos.length, 4, 'los movimientos salen');
  const q = w.movs();
  assert.ok(/LEFT JOIN \(SELECT '' AS Emp, 0 AS SucursalID, 0 AS FacturaID, CAST\(NULL AS float\) AS Venta, CAST\(NULL AS float\) AS Cantidad WHERE 1 = 0\) vd/.test(q), 'la tabla de facturas va vacía');
  assert.ok(!/TvenFacturasDetalle/.test(q));
});

test('las ventas (clase 6) salen como «VENTA», se llame como se llame la clase en el SIC; lo demás, como antes', () => {
  const k = wms().kardex();
  assert.deepStrictEqual(k.movimientos.map((m) => [m.id, m.claseId, m.tipo]), [[1, 6, 'VENTA'], [2, 6, 'VENTA'], [3, 2, 'COMPRA'], [4, 9, 'AJUSTE']]);
  assert.deepStrictEqual(k.movimientos.map((m) => [m.auditVentas, m.margenPct]), [['NORMAL', 12.5], ['SIN_DATO', null], ['N/A', null], ['N/A', null]]);
  assert.deepStrictEqual([k.saldoInicial, k.movimientos.map((m) => m.saldo)], [100, [90, 85, 125, 124]], 'el saldo corre igual');
  // A quien no ve montos el margen sigue sin llegarle (bloque F), ahora que sí existe.
  const w = wms();
  w.gas.hoja('WMS_Usuarios', [['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'],
    ['7', 'Almacén 101', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'monitor', '']]);
  const t = w.c.Utilities.getUuid();
  w.c.CacheService.getScriptCache().put('wms_tok_' + t, JSON.stringify({ id: '7', verMoneda: false, verIA: false, almacenes: [] }), 21600);
  const r = JSON.parse(JSON.stringify(w.c.getReporteSeguro('getReporteKardex', { sku: SKU, suc: '101', ini: '2026-11-01', fin: '2026-11-30' }, t)));
  assert.deepStrictEqual([r.sinMargen, r.movimientos.map((m) => [m.tipo, m.auditVentas, m.margenPct])], [true, [['VENTA', 'N/A', null], ['VENTA', 'N/A', null], ['COMPRA', 'N/A', null], ['AJUSTE', 'N/A', null]]]);
});

test('el Kárdex enseña lo que tiene el kárdex del SIC: no mira el estado de ningún documento ni saca movimientos', () => {
  // Dirección, 02/12/2026: «El Kárdex enseña lo que tiene el kárdex del SIC. Quita ese filtro en el mismo arreglo del
  // Kárdex: no hace nada, y si alguien lo "arregla" después, escondería movimientos.»
  const w = wms();
  const k = w.kardex();
  assert.strictEqual(k.error, undefined);
  const saldo = w.consultas.filter((q) => /SaldoInicial/.test(q))[0], movs = w.movs();
  [saldo, movs].forEach((q) => {
    assert.ok(!/EstadoDocumento|MovimientosConEstado/.test(q), 'el paso que cruzaba el estado del documento ya no está');
    assert.ok(!/Anulad|Cancelad|NOT IN \('C'/.test(q), 'ninguna lista de estados que sacar');
    assert.ok(!/TsupRecepcionMercancias|TvenDevoluciones|TinvDespachoMercancias|TinvTransacciones/.test(q), 'no cruza recepciones, devoluciones, despachos ni transacciones');
    assert.ok(!/--|;/.test(q));
  });
  // El saldo: la suma de todos los movimientos de antes, sin condición alguna sobre el documento.
  assert.ok(!/TvenFacturas/.test(saldo), 'el saldo no toca las facturas');
  assert.ok(/FROM MovimientosBase u JOIN dbDPE\.dbo\.TinvClaseMovimientos cm WITH \(NOLOCK\) ON u\.ClaseMovimientoID = cm\.ClaseMovimientoID$/.test(saldo), 'y termina ahí: sin WHERE');
  // Los movimientos: las facturas entran solo por el cruce del margen (vd), que no saca nada (LEFT JOIN).
  assert.ok(/FROM MovimientosBase u LEFT JOIN dbDPE\.dbo\.TinvClaseMovimientos cm/.test(movs));
  assert.strictEqual((movs.match(/TvenFacturas f /g) || []).length, 2, 'las facturas, solo dentro del cruce del margen (una vez por empresa)');
  assert.ok(/\) vd ON u\.ClaseMovimientoID = 6 [^;]*AS int\) ORDER BY u\.MovimientoID ASC, u\.Emp ASC, u\.RowID ASC$/.test(movs), 'después del cruce del margen viene el orden: ningún WHERE');
  assert.strictEqual(k.movimientos.length, 4, 'salen todos los movimientos que llegan');
});
