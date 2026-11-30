// bloque_f.test.js — Fase 0, tanda 2, bloque F (30/11/2026): el % de margen del Kárdex cuenta como un monto.
//
// Decisión de la dirección del 26/11/2026: a quien no ve montos no le llega el % de margen de cada venta ni su alerta
// (margen de más, venta bajo el costo, margen normal), y la pantalla no pone esas columnas.
// Los usuarios, el producto y los movimientos son INVENTADOS aquí.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const plano = (x) => (x === null || x === undefined ? null : JSON.parse(JSON.stringify(x)));
const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];

/** Un Kárdex como el que arma getReporteKardex_: tres ventas con su auditoría, un traslado y una compra. */
const KARDEX = () => ({
  saldoInicial: 100, sku: 'A1', sucursal: 'DPE - Principal', rango: { inicio: '2026-11-01', fin: '2026-11-30' }, totales: { entradas: 50, salidas: 37 },
  resumenOperaciones: [{ tipo: 'VENTA', neto: -37 }],
  movimientos: [
    { id: 1, fecha: '2026-11-03 09:00:00', tipo: 'VENTA', tipoDesc: 'Venta', claseId: 6, referencia: '9001', observacion: '', entrada: 0, salida: 10, saldo: 90, usuario: 'Sistema', auditVentas: 'ALERTA_ROJO', margenPct: 187.5, auditTraslado: 'N/A' },
    { id: 2, fecha: '2026-11-04 09:00:00', tipo: 'VENTA', tipoDesc: 'Venta', claseId: 6, referencia: '9002', observacion: '', entrada: 0, salida: 12, saldo: 78, usuario: 'Sistema', auditVentas: 'ALERTA_NARANJA', margenPct: -6.2, auditTraslado: 'N/A' },
    { id: 3, fecha: '2026-11-05 09:00:00', tipo: 'VENTA', tipoDesc: 'Venta', claseId: 6, referencia: '9003', observacion: '', entrada: 0, salida: 15, saldo: 63, usuario: 'Sistema', auditVentas: 'NORMAL', margenPct: 31.4, auditTraslado: 'N/A' },
    { id: 4, fecha: '2026-11-06 09:00:00', tipo: 'OTRO', tipoDesc: 'Traslado', claseId: 27, referencia: '77', observacion: '', entrada: 0, salida: 0, saldo: 63, usuario: 'Sistema', auditVentas: 'N/A', margenPct: null, auditTraslado: 'PENDIENTE' },
    { id: 5, fecha: '2026-11-07 09:00:00', tipo: 'COMPRA', tipoDesc: 'COMPRA (AUDITAR)', claseId: 2, referencia: '55', observacion: '', entrada: 50, salida: 0, saldo: 113, usuario: 'Sistema', auditVentas: 'N/A', margenPct: null, auditTraslado: 'N/A' },
  ],
});

function wms() {
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo,monitor', ''],
    ['7', 'Almacén 101', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'conteo,monitor', ''],
    ['20', 'Compras de Prueba', 'clave-de-prueba-20', '101', 'COMPRAS', true, 'monitor', '']]);
  const cache = gas.ctx.CacheService.getScriptCache();
  const w = { gas, c: gas.ctx };
  w.entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  w.c.getReporteKardex_ = () => KARDEX();          // el SIC no entra en esta prueba: el Kárdex ya armado
  return w;
}

test('F · el Kárdex, a quien no ve montos: sin el % de margen de las ventas y sin su alerta', () => {
  const w = wms();
  const r = plano(w.c.getReporteSeguro('getReporteKardex', { sku: 'A1', suc: '101', ini: '2026-11-01', fin: '2026-11-30' }, w.entrar('7')));
  assert.strictEqual(r.sinMargen, true, 'la respuesta dice que va sin margen');
  assert.deepStrictEqual(r.movimientos.map((m) => [m.id, m.auditVentas, m.margenPct]), [[1, 'N/A', null], [2, 'N/A', null], [3, 'N/A', null], [4, 'N/A', null], [5, 'N/A', null]]);
  const texto = JSON.stringify(r);
  assert.ok(!/187\.5|-6\.2|31\.4|ALERTA_ROJO|ALERTA_NARANJA|NORMAL/.test(texto), 'ni un porcentaje ni una alerta de margen en lo que viaja');
  // Lo demás del Kárdex llega igual: las cantidades, los saldos y la auditoría de los traslados (no es un monto).
  const sinAudit = (k) => k.movimientos.map((m) => { const x = Object.assign({}, m); delete x.auditVentas; delete x.margenPct; return x; });
  assert.deepStrictEqual(sinAudit(r), sinAudit(KARDEX()));
  assert.deepStrictEqual([r.saldoInicial, r.totales, r.rango, r.sku, r.movimientos[3].auditTraslado], [100, { entradas: 50, salidas: 37 }, { inicio: '2026-11-01', fin: '2026-11-30' }, 'A1', 'PENDIENTE']);
});

test('F · a quien ve montos el Kárdex le llega entero', () => {
  const w = wms();
  for (const id of ['1', '20']) {
    const r = plano(w.c.getReporteSeguro('getReporteKardex', { sku: 'A1', suc: '101' }, w.entrar(id)));
    assert.deepStrictEqual(r, KARDEX(), 'usuario ' + id);
    assert.strictEqual(r.sinMargen, undefined);
  }
});

test('F · sin sesión el Kárdex no contesta, y el filtro no toca lo que no es un Kárdex', () => {
  const w = wms();
  for (const t of [undefined, '', 'inventado']) {
    assert.throws(() => w.c.getReporteSeguro('getReporteKardex', { sku: 'A1', suc: '101' }, t), { message: 'Tu sesión venció. Vuelve a entrar.' });
  }
  // _kardexSinMargen_ es privada y no rompe con una respuesta rara.
  assert.match('_kardexSinMargen_', /_$/);
  assert.strictEqual(w.c._kardexSinMargen_(null), null);
  assert.deepStrictEqual(plano(w.c._kardexSinMargen_({ data: [{ a: 1 }] })), { data: [{ a: 1 }] }, 'sin movimientos, se queda como está');
  assert.deepStrictEqual(plano(w.c._kardexSinMargen_({ movimientos: [null, { id: 1, auditVentas: 'NORMAL', margenPct: 5 }] })), { movimientos: [null, { id: 1, auditVentas: 'N/A', margenPct: null }], sinMargen: true });
  // Un reporte con filas en «data» (los demás) pasa por _stripMoney_ como antes: no gana la marca del Kárdex.
  const otro = plano(w.c._stripMoney_({ data: [{ ARTICULO: 'A1', COSTO: 5 }], kpis: {} }));
  assert.deepStrictEqual(otro, { data: [{ ARTICULO: 'A1' }], kpis: {} });
});

test('F · la pantalla no pone las dos columnas del margen en el Excel de quien no ve montos', () => {
  const pagina = fs.readFileSync(path.join(WMS, 'JS_Monitor.html'), 'utf8');
  const m = /async function exportarKardexExcel\(\) \{[\s\S]*?const cols = \[([\s\S]*?)\]\.filter\(([^\n]*)\);/.exec(pagina);
  assert.ok(m, 'la lista de columnas del Excel del Kárdex pasa por un filtro');
  assert.match(m[1], /k:'auditVentas'/); assert.match(m[1], /k:'margenPct'/);
  // El filtro, corrido de verdad: con la marca del servidor se van esas dos; sin ella, quedan todas.
  const cols = ['fecha', 'id', 'tipoDesc', 'referencia', 'observacion', 'entrada', 'salidaNeg', 'saldo', 'auditVentas', 'margenPct', 'auditTraslado', 'usuario'].map((k) => ({ k }));
  const filtro = (currentKardexData) => cols.filter(eval(m[2]));       // eslint-disable-line no-eval
  assert.deepStrictEqual(filtro({ sinMargen: true }).map((c) => c.k), ['fecha', 'id', 'tipoDesc', 'referencia', 'observacion', 'entrada', 'salidaNeg', 'saldo', 'auditTraslado', 'usuario']);
  assert.strictEqual(filtro({}).length, 12);
});
