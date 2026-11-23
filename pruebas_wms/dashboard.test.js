// dashboard.test.js — El servidor del Dashboard (Controller_Dashboard.js) con un Apps Script de mentira (23/11/2026).
//
// google.script.run no entrega una respuesta que lleve un objeto Date: el navegador recibe null y el Dashboard se queda
// vacío. La hora de la copia guardada sale de la hoja, y Sheets puede devolverla como fecha. Aquí la hoja devuelve fechas
// de verdad y se comprueba que la respuesta sale solo con texto, números y listas, y que los montos siguen fuera para
// quien no los ve.
//
// 23/11/2026, tarde: a las 08:08 el SIC no contestó durante el recálculo y la copia se guardó en cero por 12 horas. Las
// pruebas de abajo hacen fallar al SIC (con error y vacío) y comprueban que la copia buena se queda, que la falla se dice
// sin detalles del servidor, que se reintenta a los 15 minutos, que el 🔄 recalcula de verdad y que no se recalcula dos
// veces a la vez.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { crearGas } = require('./gas_falso');

function hayFecha(v) {
  if (v instanceof Date || Object.prototype.toString.call(v) === '[object Date]') return true;
  if (v && typeof v === 'object') return Object.keys(v).some((k) => hayFecha(v[k]));
  return false;
}

const INV = { kpis: { valorInventario: 1500000, totalSkus: 120, skusAgotados: 9, skusCriticos: 4, coberturaProm: 30, compraSugerida: 80000 },
  semaforo: [{ label: 'Normal', count: 100 }], porAlmacen: { 101: { kpis: { valorInventario: 900000, totalSkus: 80, compraSugerida: 50000 }, semaforo: [], topCriticos: [{ id: 'A1', valor: 10, compraSug: 5 }] } },
  topCriticos: [{ id: 'A1', nombre: 'Producto', valor: 10, compraSug: 5 }] };

function filasCopia(hora, meta) {
  // Como la deja Sheets: la columna C vuelve como fecha.
  return [
    ['_meta', meta || '{}', hora],
    ['inventario', JSON.stringify(INV), hora],
    ['ventas', JSON.stringify([{ mes: '2026-11', dpe: 100, optimar: 50, total: 150, costo: 90 }]), hora],
    ['merma', JSON.stringify({ totalMerma6M: 700, series: [{ mes: '2026-11', entrada: 10, salida: 20, neto: -10 }] }), hora],
    ['transito', JSON.stringify([{ proveedor: 'P', monto: 300, ordenes: 2, dias: 4 }]), hora],
    ['ops', JSON.stringify({ kpis: {}, tareasPorEstado: [], tendencia: [] }), hora],
    ['auditoria', JSON.stringify({ erp: {}, facturacion: { montoRiesgo: 1234 } }), hora],
  ];
}

// hace: minutos que tiene la copia de la hoja (null = no hay hoja). El SIC no responde salvo que la prueba ponga gas.sql.
function servidor(opciones) {
  const o = Object.assign({ hace: 0, meta: '{}' }, opciones || {});
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Controller_Dashboard.js'] });
  gas.sql = () => { throw new Error('esta prueba no consulta el SIC'); };
  gas.props.set('WS_URL_DPE', 'https://sic.prueba/dpe');
  gas.props.set('WS_URL_SIC', 'https://sic.prueba/sic');
  gas.correr("var SQL_AJUSTES_MANUALES = '8, 9';");          // vive en Controller_Reportes.js
  if (o.hace !== null) gas.hoja('WMS_Dashboard_Cache', filasCopia(new Date(Date.now() - o.hace * 60000), o.meta));
  const cache = gas.ctx.CacheService.getScriptCache();
  cache.put('wms_tok_con', JSON.stringify({ id: '1', verMoneda: true }), 600);
  cache.put('wms_tok_sin', JSON.stringify({ id: '2', verMoneda: false }), 600);
  return gas;
}

// Un SIC que contesta, por el texto de la consulta.
function sicBueno(sql) {
  if (/SELECT Semaforo, AlmacenID/.test(sql)) return [{ Semaforo: 'Normal', AlmacenID: '101', SkuCnt: '10', Valor: '1000', CobProm: '20', CompraSug: '0' }];
  if (/AS VentaTotal/.test(sql)) return [{ Mes: '2026-11', VentaTotal: '100', CostoTotal: '60', Empresa: 'DPE' }];
  if (/MontoAbs/.test(sql)) return [{ Mes: '2026-11', Accion: 'Salida', MontoAbs: '50' }];
  if (/Sin Proveedor/.test(sql)) return [{ Proveedor: 'P', Ordenes: '1', Monto: '10', DiasMin: '3' }];
  if (/COUNT\(\*\) AS TL/.test(sql)) return [{ TL: '10', BM: '1', SP: '0', MR: '5' }];
  return [];
}

function contar(gas, respuesta) {
  const n = { llamadas: 0 };
  gas.sql = (sql) => { n.llamadas++; return respuesta(sql); };
  return n;
}

const SIC = ['inventario', 'ventas', 'merma', 'transito', 'auditoria'];
// Lo que sale del contexto de la prueba se pasa por JSON: sus listas no son del mismo Array que las de aqui.
const secciones = (r) => JSON.parse(JSON.stringify(r._fallas.map((f) => f.seccion).sort()));

test('la respuesta del Dashboard no lleva fechas: la hora de la copia sale como texto ISO', () => {
  const gas = servidor();
  const r = gas.correr('getDashboardBI("con")');
  assert.ok(r && r.inventario && r.ventas, 'trae sus secciones');
  assert.strictEqual(hayFecha(r), false, 'ningún objeto Date en la respuesta');
  assert.strictEqual(typeof r._cachedAt, 'string');
  assert.ok(!isNaN(new Date(r._cachedAt).getTime()), 'el navegador puede leer la hora');
  assert.strictEqual(r.inventario.kpis.valorInventario, 1500000, 'con permiso, los montos llegan');
  assert.strictEqual(r._fallas.length, 0, 'sin fallas anotadas');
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

test('si el SIC responde con error, la copia buena se queda y la falla se dice sin detalles del servidor', () => {
  const gas = servidor({ hace: 13 * 60 });                    // vencida: toca recalcular
  gas.sql = () => { throw new Error('[WS-HTTP-500] Error en servidor API: <soap:Fault>detalle interno del servidor</soap:Fault>'); };
  const r = gas.correr('getDashboardBI("con")');
  assert.strictEqual(r.inventario.kpis.valorInventario, 1500000, 'el inventario de la copia anterior, no ceros');
  assert.strictEqual(r.ventas[0].dpe, 100);
  assert.deepStrictEqual(secciones(r), SIC.slice().sort(), 'lo que viene del SIC queda sin actualizar');
  assert.ok(r._fallas.every((f) => !/detalle interno|soap/i.test(f.motivo)), 'el motivo no lleva el texto del servidor');
  assert.strictEqual(r._fallas.find((f) => f.seccion === 'inventario').motivo, 'el SIC respondió con error 500');
  assert.ok(new Date(r._horas.inventario) < new Date(r._cachedAt), 'la hora del inventario es la de la copia anterior');
  assert.strictEqual(hayFecha(r), false);
  const meta = gas.hojas.get('WMS_Dashboard_Cache').getDataRange().getValues().find((f) => f[0] === '_meta');
  assert.strictEqual(JSON.parse(meta[1]).fallas.length, 5, 'la falla queda anotada en la hoja');
});

test('si el SIC contesta vacío (sin error), también es falla: no se guardan ceros', () => {
  const gas = servidor({ hace: 13 * 60 });
  gas.sql = () => [];
  const r = gas.correr('getDashboardBI("con")');
  assert.strictEqual(r.inventario.kpis.valorInventario, 1500000);
  assert.strictEqual(r.transito[0].proveedor, 'P', 'tránsito tampoco se pisa con una lista vacía');
  assert.deepStrictEqual(secciones(r), SIC.slice().sort());
  assert.strictEqual(r._fallas.find((f) => f.seccion === 'inventario').motivo, 'el SIC no devolvió datos');
});

test('con fallas anotadas se reintenta a los 15 minutos, no a las 12 horas', () => {
  const gas = servidor({ hace: 13 * 60 });
  gas.sql = () => { throw new Error('Timeout'); };
  gas.correr('getDashboardBI("con")');
  const n = contar(gas, sicBueno);
  let r = gas.correr('getDashboardBI("con")');
  assert.strictEqual(n.llamadas, 0, 'recién fallado: no se vuelve a consultar en cada apertura');
  assert.ok(r._fallas.length > 0);
  // Pasan 16 minutos.
  const filas = gas.hojas.get('WMS_Dashboard_Cache').getDataRange().getValues()
    .map((f) => (f[0] === '_meta' ? [f[0], f[1], new Date(Date.now() - 16 * 60000)] : f));
  gas.hoja('WMS_Dashboard_Cache', filas);
  r = gas.correr('getDashboardBI("con")');
  assert.ok(n.llamadas > 0, 'a los 16 minutos se vuelve a intentar');
  assert.strictEqual(r._fallas.length, 0, 'el SIC ya contesta: sin fallas');
  assert.strictEqual(r.inventario.kpis.valorInventario, 1000, 'datos nuevos');
});

test('sin copia anterior, lo que falla queda vacío (no en cero) y el tablero igual responde', () => {
  const gas = servidor({ hace: null });
  gas.sql = () => { throw new Error('sin conexión'); };
  const r = gas.correr('getDashboardBI("con")');
  assert.ok(r, 'responde');
  assert.strictEqual(r.inventario, null);
  assert.strictEqual(r.ventas, null);
  assert.deepStrictEqual(secciones(r), SIC.slice().sort());
  assert.strictEqual(r._horas.inventario, '');
  assert.strictEqual(hayFecha(r), false);
});

test('una sección que revienta fuera de su consulta no tumba a las demás', () => {
  const gas = servidor({ hace: 13 * 60 });
  gas.correr("_biMerma = function () { throw new ReferenceError('SQL_AJUSTES_MANUALES is not defined'); };");
  contar(gas, sicBueno);
  const r = gas.correr('getDashboardBI("con")');
  assert.deepStrictEqual(secciones(r), ['merma'], 'solo la merma');
  assert.strictEqual(r.inventario.kpis.valorInventario, 1000, 'el inventario sí se actualizó');
  assert.strictEqual(r.merma.totalMerma6M, 700, 'la merma conserva su copia');
});

test('el 🔄 recalcula si la copia tiene más de 10 minutos; si es más nueva, no', () => {
  let gas = servidor({ hace: 2 });
  let n = contar(gas, sicBueno);
  let r = gas.correr('getDashboardBI("con", true)');
  assert.strictEqual(n.llamadas, 0);
  assert.strictEqual(r._forzado, false);
  gas = servidor({ hace: 11 });
  n = contar(gas, sicBueno);
  r = gas.correr('getDashboardBI("con", true)');
  assert.ok(n.llamadas > 0, 'recalculó');
  assert.strictEqual(r._forzado, true);
  assert.strictEqual(r.inventario.kpis.valorInventario, 1000);
  // Sin 🔄, una copia de 11 minutos sin fallas no se recalcula.
  gas = servidor({ hace: 11 });
  n = contar(gas, sicBueno);
  gas.correr('getDashboardBI("con")');
  assert.strictEqual(n.llamadas, 0);
});

test('el 🔄 sobre una copia con fallas recalcula aunque sea reciente', () => {
  const gas = servidor({ hace: 2, meta: JSON.stringify({ fallas: [{ seccion: 'inventario', motivo: 'el SIC no devolvió datos' }] }) });
  const n = contar(gas, sicBueno);
  const r = gas.correr('getDashboardBI("con", true)');
  assert.ok(n.llamadas > 0);
  assert.strictEqual(r._fallas.length, 0);
});

test('mientras otro recalcula, se entrega la copia que hay y no se consulta el SIC', () => {
  const gas = servidor({ hace: 13 * 60 });
  gas.ctx.CacheService.getScriptCache().put('bi_recalculando', '1', 360);
  const n = contar(gas, sicBueno);
  const r = gas.correr('getDashboardBI("con")');
  assert.strictEqual(n.llamadas, 0);
  assert.strictEqual(r._recalculando, true);
  assert.strictEqual(r.inventario.kpis.valorInventario, 1500000);
  // Al terminar, la marca se quita: el siguiente sí recalcula.
  gas.ctx.CacheService.getScriptCache().remove('bi_recalculando');
  gas.correr('getDashboardBI("con")');
  assert.ok(n.llamadas > 0);
  assert.strictEqual(gas.ctx.CacheService.getScriptCache().get('bi_recalculando'), null, 'la marca no queda puesta');
});

test('sin permiso de montos, la copia conservada tras una falla tampoco lleva montos', () => {
  const gas = servidor({ hace: 13 * 60 });
  gas.sql = () => [];
  const r = gas.correr('getDashboardBI("sin")');
  assert.strictEqual(r.inventario.kpis.valorInventario, null);
  assert.strictEqual(r.inventario.kpis.totalSkus, 120);
  assert.ok(r._fallas.length > 0, 'la falla sí se dice (no es dinero)');
});
