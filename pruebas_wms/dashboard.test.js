// dashboard.test.js — El servidor del Dashboard (Controller_Dashboard.js) con un Apps Script de mentira (23/11/2026).
//
// google.script.run no entrega una respuesta que lleve un objeto Date: el navegador recibe null y el Dashboard se queda
// vacío. La hora de la copia guardada sale de la hoja, y Sheets puede devolverla como fecha. Aquí la hoja devuelve fechas
// de verdad y se comprueba que la respuesta sale solo con texto, números y listas, y que los montos siguen fuera para
// quien no los ve. No consulta el SIC: la copia de la hoja está fresca y no se recalcula.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { crearGas } = require('./gas_falso');

function hayFecha(v) {
  if (v instanceof Date || Object.prototype.toString.call(v) === '[object Date]') return true;
  if (v && typeof v === 'object') return Object.keys(v).some((k) => hayFecha(v[k]));
  return false;
}

function servidor() {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Controller_Dashboard.js'] });
  gas.sql = () => { throw new Error('esta prueba no consulta el SIC'); };
  const ahora = new Date();
  const inv = { kpis: { valorInventario: 1500000, totalSkus: 120, skusAgotados: 9, skusCriticos: 4, coberturaProm: 30, compraSugerida: 80000 },
    semaforo: [{ label: 'Normal', count: 100 }], porAlmacen: { 101: { kpis: { valorInventario: 900000, totalSkus: 80, compraSugerida: 50000 }, semaforo: [], topCriticos: [{ id: 'A1', valor: 10, compraSug: 5 }] } },
    topCriticos: [{ id: 'A1', nombre: 'Producto', valor: 10, compraSug: 5 }] };
  // Como la deja Sheets: la columna C vuelve como fecha.
  gas.hoja('WMS_Dashboard_Cache', [
    ['_meta', '{}', ahora],
    ['inventario', JSON.stringify(inv), ahora],
    ['ventas', JSON.stringify([{ mes: '2026-11', dpe: 100, optimar: 50, total: 150, costo: 90 }]), ahora],
    ['merma', JSON.stringify({ totalMerma6M: 700, series: [{ mes: '2026-11', entrada: 10, salida: 20, neto: -10 }] }), ahora],
    ['transito', JSON.stringify([{ proveedor: 'P', monto: 300, ordenes: 2, dias: 4 }]), ahora],
    ['ops', JSON.stringify({ kpis: {}, tareasPorEstado: [], tendencia: [] }), ahora],
    ['auditoria', JSON.stringify({ erp: {}, facturacion: { montoRiesgo: 1234 } }), ahora],
  ]);
  const cache = gas.ctx.CacheService.getScriptCache();
  cache.put('wms_tok_con', JSON.stringify({ id: '1', verMoneda: true }), 600);
  cache.put('wms_tok_sin', JSON.stringify({ id: '2', verMoneda: false }), 600);
  return gas;
}

test('la respuesta del Dashboard no lleva fechas: la hora de la copia sale como texto ISO', () => {
  const gas = servidor();
  const r = gas.correr('getDashboardBI("con")');
  assert.ok(r && r.inventario && r.ventas, 'trae sus secciones');
  assert.strictEqual(hayFecha(r), false, 'ningún objeto Date en la respuesta');
  assert.strictEqual(typeof r._cachedAt, 'string');
  assert.ok(!isNaN(new Date(r._cachedAt).getTime()), 'el navegador puede leer la hora');
  assert.strictEqual(r.inventario.kpis.valorInventario, 1500000, 'con permiso, los montos llegan');
});

test('sin permiso de montos, el dinero sigue fuera y la respuesta tampoco lleva fechas', () => {
  const gas = servidor();
  const r = gas.correr('getDashboardBI("sin")');
  assert.strictEqual(hayFecha(r), false);
  assert.strictEqual(r.inventario.kpis.valorInventario, null);
  assert.strictEqual(r.inventario.kpis.totalSkus, 120, 'las cantidades sí llegan');
  assert.strictEqual(r.ventas[0].dpe, null);
  assert.strictEqual(r.merma.totalMerma6M, null);
  assert.strictEqual(r.transito[0].monto, null);
  assert.strictEqual(r.auditoria.facturacion.montoRiesgo, null);
  assert.strictEqual(r.inventario.porAlmacen['101'].topCriticos[0].compraSug, null);
});

test('sin sesión, tampoco hay montos', () => {
  const gas = servidor();
  const r = gas.correr('getDashboardBI("")');
  assert.strictEqual(r.inventario.kpis.valorInventario, null);
});
