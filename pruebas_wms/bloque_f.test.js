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

// ── La regla general (dirección, 30/11/2026 por la tarde): «todo lo que sale del costo o del precio es monto» ─────────
// Tres reportes más traían columnas así con un nombre que _stripMoney_ no reconoce. Cada uno las declara (res._monto).
// Aquí corre el reporte de verdad, con renglones de la consulta inventados.
const FILTROS = { fechaInicio: '2026-11-01', fechaFin: '2026-11-30', anio: 2026, sucursal: '101' };
const REPORTES_CON_MONTO = [
  { nombre: 'getReporteAuditoriaFacturacion',
    sic: [{ Fecha: '2026-11-08', SucursalID: 101, DocumentoID: 7001, ArticuloID: 'A1', Nombre: 'Producto de prueba', Linea: 'LINEA', Cantidad: 10, VentaNeta: 987.65,
            PrecioUnit: 98.765, CostoBase: 114.5, PrecioMin: 135.9, Precio_L1: 151.2, Precio_L3: 142.3, Precio_L5: 133.4, MargenBrutoPct: -13.7, MargenVsMinPct: -27.3 }],
    columnas: ['08_VENTA_NETA', '15_MARGEN_BRUTO%', '16_MARGEN_VS_MIN%', '17_ESTADO'], tarjetas: ['Bajo Costo (crítico)', 'Bajo Mínimo', 'Documentos Afectados', 'Sin Precio Lista'],
    listas: ['docsAfectados'], secretos: [/987\.65/, /98\.76/, /114\.5/, /135\.9/, /-13\.7/, /-27\.3/, /BAJO COSTO/] },
  { nombre: 'getReporteExposicionClase',
    sic: [{ Linea: 'LINEA', Clase: 'CLASE UNO', Mes: 3, Bruta: 5000, Neta: -1234.5, Movs: 7 }, { Linea: 'LINEA', Clase: 'CLASE DOS', Mes: 11, Bruta: 800, Neta: -77.7, Movs: 2 }],
    columnas: ['06_PCT_FUGA', '10_ENE', '12_MAR', '20_NOV'], tarjetas: ['Top Clase'], listas: [], secretos: [/1234\.5/, /77\.7/, /24\.7/, /5000/] },
  { nombre: 'getReporteDevolucionesRetro',
    sic: [{ Suc: 101, Doc: 7001, FechaDoc: '2026-11-01', Registro: '2026-11-09', DiasAtras: 8, NetoDoc: 4321.5, NetoLinea: 4321.5, Precio: 86.43, Usuario: 'u12',
            Codigo: 'A1', Producto: 'Producto de prueba', Clase: 'CLASE', Cantidad: 50 }],
    columnas: ['7_NETO_DOC'], tarjetas: [], listas: [], secretos: [/4321\.5/, /86\.43/] },
];

for (const R of REPORTES_CON_MONTO) {
  test('F · ' + R.nombre.replace('getReporte', '') + ': lo que sale del costo o del precio no le llega a quien no ve montos', () => {
    const w = wms();
    w.gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); w.gas.props.set('WS_URL_SIC', 'http://sic-de-prueba'); w.gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
    w.gas.sql = () => R.sic.map((f) => Object.assign({}, f));
    // Quien ve montos lo recibe todo: las columnas declaradas existen de verdad (un nombre mal escrito en la declaración se nota aquí).
    const todo = plano(w.c.getReporteSeguro(R.nombre, FILTROS, w.entrar('1')));
    assert.ok(todo.data.length >= 1, 'el reporte trae filas');
    for (const k of R.columnas) assert.ok(todo.data.some((f) => Object.prototype.hasOwnProperty.call(f, k)), 'a quien ve montos le llega ' + k);
    for (const k of R.tarjetas) assert.ok(Object.prototype.hasOwnProperty.call(todo.kpis, k) && todo.kpis[k] !== '🔒', 'y la tarjeta ' + k);
    for (const k of R.listas) assert.ok(Array.isArray(todo[k]) && todo[k].length >= 1, 'y la lista ' + k);
    assert.strictEqual(todo._monto, undefined, 'la declaración no viaja al navegador');
    // Quien no ve montos: ni esas columnas, ni esas tarjetas, ni esas listas, ni ningún número que salga de ellas.
    const sin = plano(w.c.getReporteSeguro(R.nombre, FILTROS, w.entrar('7')));
    assert.strictEqual(sin.data.length, todo.data.length, 'las mismas filas');
    for (const k of R.columnas) assert.ok(sin.data.every((f) => !Object.prototype.hasOwnProperty.call(f, k)), 'sin ' + k);
    for (const k of R.tarjetas) assert.strictEqual(sin.kpis[k], '🔒', 'la tarjeta ' + k + ', con candado');
    for (const k of R.listas) assert.deepStrictEqual(sin[k], [], 'la lista ' + k + ', vacía');
    assert.strictEqual(sin._monto, undefined);
    const texto = JSON.stringify(sin);
    for (const s of R.secretos) assert.ok(!s.test(texto), 'en lo que viaja no queda ' + s);
    // Y nada más se pierde: las columnas que quedan son las de antes, menos las que _stripMoney_ ya quitaba y las declaradas.
    const quitadas = Object.keys(todo.data[0]).filter((k) => !Object.prototype.hasOwnProperty.call(sin.data[0], k));
    assert.ok(R.columnas.filter((k) => Object.prototype.hasOwnProperty.call(todo.data[0], k)).every((k) => quitadas.indexOf(k) >= 0));
    assert.ok(Object.keys(sin.data[0]).length >= 3, 'quedan las columnas que no son monto: ' + Object.keys(sin.data[0]).join(', '));
  });
}

test('F · _stripMoney_ quita lo que un reporte declara como monto, y solo eso', () => {
  const w = wms();
  const res = { kpis: { 'Filas': 2, 'Tope': 'CLASE UNO' }, data: [{ '01_A': 'x', '02_PCT': 5, '03_B': 1 }, { '01_A': 'y', '02_PCT': 9, '03_B': 2 }], extra: ['a', 'b'], otra: ['c'],
    _monto: { columnas: ['02_PCT'], tarjetas: ['Tope', 'No existe'], listas: ['extra', 'tampoco'] } };
  const r = plano(w.c._stripMoney_(res));
  assert.deepStrictEqual(r.data, [{ '01_A': 'x', '03_B': 1 }, { '01_A': 'y', '03_B': 2 }]);
  assert.deepStrictEqual(r.kpis, { 'Filas': 2, 'Tope': '🔒' }, 'una tarjeta declarada que no existe no se inventa');
  assert.deepStrictEqual([r.extra, r.otra], [[], ['c']]);
  // Una declaración rara no rompe nada.
  for (const raro of [null, 'x', 5, {}, { columnas: 'x', tarjetas: 3, listas: null }]) {
    assert.deepStrictEqual(plano(w.c._stripMoney_({ kpis: { A: 1 }, data: [{ '01_A': 'x' }], _monto: raro })).data, [{ '01_A': 'x' }]);
  }
});

// ── La hoja de prueba del clon ───────────────────────────────────────────────────────────────────────────────────────
/** Corre el texto de consola de la hoja de prueba del bloque F contra este servidor, como lo haría el navegador. */
function correrConsola(w, deLaPagina) {
  const vm = require('node:vm');
  const doc = fs.readFileSync(path.join(__dirname, '..', 'planificacion', 'fase-0', 'tanda-2-f-prueba-en-el-clon.md'), 'utf8');
  const bloque = /```js\r?\n([\s\S]*?)```/.exec(doc);
  assert.ok(bloque, 'la hoja de prueba trae el texto de la consola');
  const publicas = w.gas.correr('Object.getOwnPropertyNames(globalThis).filter(function (n) { return typeof globalThis[n] === "function" && !/_$/.test(n); })');
  const corredor = (ok, mal) => {
    const o = { withSuccessHandler: (f) => corredor(f, mal), withFailureHandler: (f) => corredor(ok, f) };
    publicas.forEach((n) => {
      o[n] = (...args) => setTimeout(() => {
        try { const r = w.gas.ctx[n](...JSON.parse(JSON.stringify(args))); if (ok) ok(r === undefined ? null : JSON.parse(JSON.stringify(r))); }
        catch (e) { if (mal) mal(e); }
      }, 0);
    });
    return o;
  };
  return new Promise((listo) => {
    const caja = Object.assign({ console: { log: (t) => listo(String(t)) }, setTimeout, clearTimeout, Date, Promise, String, Object, Array,
      google: { script: { run: corredor(null, null) } } }, deLaPagina || {});
    vm.runInContext(bloque[1], vm.createContext(caja));
  });
}

test('F · el texto de la consola de la hoja de prueba: lo que debe salir con un usuario que ve montos y con uno que no', async () => {
  const w = wms();
  w.gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); w.gas.props.set('WS_URL_SIC', 'http://sic-de-prueba'); w.gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
  const de = (nombre) => REPORTES_CON_MONTO.find((r) => r.nombre === nombre).sic.map((f) => Object.assign({}, f));
  w.gas.sql = (sql) => (/MargenBrutoPct/.test(sql) ? de('getReporteAuditoriaFacturacion') : /NetoDoc/.test(sql) ? de('getReporteDevolucionesRetro') : /Bruta/.test(sql) ? de('getReporteExposicionClase') : []);
  const pantalla = (id, verMoneda) => {
    const token = w.entrar(id);
    return { currentUser: { token: token, verMoneda: verMoneda }, currentKardexData: plano(w.c.getReporteSeguro('getReporteKardex', { sku: 'A1', suc: '101' }, token)) };
  };
  const admin = (await correrConsola(w, pantalla('1', true))).split('\n');
  assert.deepStrictEqual(admin.slice(0, 5), [
    'Este usuario ve montos',
    'Kárdex · movimientos: 5 · con % de margen: 3 · con alerta de ventas: 3 · marca «sin margen» del servidor: no',
    'Auditoría de Facturación · filas: 1 · columnas de monto que llegan: 4 de 4 · tarjetas con candado: 0 de 4',
    'Exposición por clase · filas: 2 · columnas de monto que llegan: 2 de 2 · tarjetas con candado: 0 de 1',
    'Devoluciones retrofechadas · filas: 1 · columnas de monto que llegan: 1 de 1 · tarjetas con candado: 0 de 0']);
  assert.match(admin[5], /^FIN · /);
  const almacen = (await correrConsola(w, pantalla('7', false))).split('\n');
  assert.deepStrictEqual(almacen.slice(0, 5), [
    'Este usuario NO ve montos',
    'Kárdex · movimientos: 5 · con % de margen: 0 · con alerta de ventas: 0 · marca «sin margen» del servidor: sí',
    'Auditoría de Facturación · filas: 1 · columnas de monto que llegan: 0 de 4 · tarjetas con candado: 4 de 4',
    'Exposición por clase · filas: 2 · columnas de monto que llegan: 0 de 2 · tarjetas con candado: 1 de 1',
    'Devoluciones retrofechadas · filas: 1 · columnas de monto que llegan: 0 de 1 · tarjetas con candado: 0 de 0']);
  // No imprime ningún dato: ni un monto, ni un producto, ni un documento.
  assert.ok(!/987|114\.5|4321|1234|Producto de prueba|7001|u12/.test(admin.concat(almacen).join('\n')), 'solo cuentas');
  // Pegado sin un Kárdex en pantalla, lo dice y sigue con los reportes.
  const sin = (await correrConsola(w, { currentUser: { token: w.entrar('7'), verMoneda: false }, currentKardexData: null })).split('\n');
  assert.strictEqual(sin[1], 'Kárdex · no hay ninguno en pantalla: búscalo antes de pegar');
  assert.strictEqual(sin.length, 6);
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
