// montos_diferencias.test.js — El costo y el impacto de las diferencias de un conteo son montos (decisión de la dirección
// del 01/12/2026): «se quitan costoUnitario e impactoFinanciero a quien no ve montos. El servidor puede seguir usándolos
// para decidir; solo no los manda.»
// Y el dinero del tablero «Calidad» del Monitor (la misma decisión, punto 6b): «que el servidor no mande el dinero a quien
// no ve montos». La letra ABC se queda: de una clase no sale el monto.
// Los usuarios, el conteo y los productos son INVENTADOS aquí.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');
const L = require(path.resolve(__dirname, '..', 'WMS - CLON', 'Turnos_Logica.js'));

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const plano = (x) => (x === null || x === undefined ? null : JSON.parse(JSON.stringify(x)));
const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];
const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID', 'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot', 'Costo_Snapshot', 'Conteo_Cajas',
  'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja', 'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];
const TIENE = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

/** Un conteo ya contado, con tres diferencias de distinto tamaño en dinero: −2 × 25, +1 × 300 y −5 × 12. */
function wms() {
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101', 'ADMIN', true, 'conteo', ''],
    ['7', 'Almacén 101', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'conteo', ''],
    ['20', 'Compras de Prueba', 'clave-de-prueba-20', '101', 'COMPRAS', true, 'conteo', ''],
    ['21', 'Almacén que sí ve montos', 'clave-de-prueba-21', '101', 'ALMACEN', true, 'conteo', '']]);
  gas.hojas.get('WMS_Usuarios').v[0].push('VerMoneda');
  gas.hojas.get('WMS_Usuarios').v[4].push('TRUE');           // a este almacén la hoja le da los montos
  gas.hoja('WMS_Conteos_Header', [HEADER, ['CIC-PRUEBA-101', '2026-12-01 08:00:00', 'Ciclico', 'Cíclico de prueba', '101', 'Conteo Iniciado', '7', 'Media', '', '', '', '', '', '', '', '', '']]);
  gas.hoja('WMS_Conteos_Detalle', [DETALLE,
    ['d1', 'CIC-PRUEBA-101', "'A1", 'Producto uno', 'CAJAS', 0, 10, 25, '', 8, 0, '', 8, 1, 0, '[]', ''],
    ['d2', 'CIC-PRUEBA-101', "'A2", 'Producto dos', 'CAJAS', 0, 4, 300, '', 5, 0, '', 5, 1, 0, '[]', ''],
    ['d3', 'CIC-PRUEBA-101', "'A3", 'Producto tres', 'CAJAS', 0, 20, 12, '', 15, 0, '', 15, 1, 0, '[]', ''],
    ['d4', 'CIC-PRUEBA-101', "'A4", 'Producto cuatro', 'CAJAS', 0, 7, 40, '', 7, 0, '', 7, 1, 0, '[]', '']]);
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  const cache = gas.ctx.CacheService.getScriptCache();
  const w = { gas, c: gas.ctx };
  w.entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  return w;
}

test('las diferencias de un conteo, a quien no ve montos: sin el costo ni el impacto, en el mismo orden, y la respuesta lo dice', () => {
  const w = wms();
  const admin = plano(w.c.calcularDiferencias(w.entrar('1'), 'CIC-PRUEBA-101'));
  const almacen = plano(w.c.calcularDiferencias(w.entrar('7'), 'CIC-PRUEBA-101'));
  // Al Admin le llega todo, ordenado por el tamaño del impacto: +300, −60, −50, 0.
  assert.deepStrictEqual(admin.items.map((i) => [i.articuloId, i.diferencia, i.costoUnitario, i.impactoFinanciero]), [['A2', 1, 300, 300], ['A3', -5, 12, -60], ['A1', -2, 25, -50], ['A4', 0, 40, 0]]);
  assert.strictEqual(admin.sinMontos, undefined);
  // Al almacén: las mismas filas, en ese mismo orden (el servidor sí usó el impacto para ordenar), sin las dos llaves.
  assert.strictEqual(almacen.sinMontos, true);
  assert.deepStrictEqual(almacen.items.map((i) => [i.articuloId, i.teorico, i.fisico, i.diferencia, i.tieneDiferencia]), [['A2', 4, 5, 1, true], ['A3', 20, 15, -5, true], ['A1', 10, 8, -2, true], ['A4', 7, 7, 0, false]]);
  almacen.items.forEach((i) => assert.ok(!TIENE(i, 'costoUnitario') && !TIENE(i, 'impactoFinanciero'), 'le llegó un monto de ' + i.articuloId));
  assert.ok(!/costo|impacto/i.test(JSON.stringify(almacen)), 'ninguna llave de costo ni de impacto en lo que viaja');
  assert.deepStrictEqual([almacen.hayDiferencias, almacen.esPrimerConteo], [admin.hayDiferencias, admin.esPrimerConteo]);
});

test('quién ve montos lo dice la hoja de usuarios: Compras por su rol y el almacén que la hoja marca, sí; el almacén, no', () => {
  const w = wms();
  for (const [id, ve] of [['1', true], ['20', true], ['21', true], ['7', false]]) {
    const r = plano(w.c.calcularDiferencias(w.entrar(id), 'CIC-PRUEBA-101'));
    assert.strictEqual(r.items.every((i) => TIENE(i, 'costoUnitario') && TIENE(i, 'impactoFinanciero')), ve, 'usuario ' + id);
    assert.strictEqual(r.sinMontos === true, !ve, 'usuario ' + id);
  }
});

test('al finalizar con diferencias pasa lo mismo; y sin diferencias la respuesta no cambia', () => {
  let w = wms();
  const almacen = plano(w.c.guardarYFinalizar(w.entrar('7'), 'CIC-PRUEBA-101', [], {}, '1'));
  assert.deepStrictEqual([almacen.success, almacen.status, almacen.sinMontos, almacen.items.length], [true, 'DIFERENCIA', true, 4]);
  almacen.items.forEach((i) => assert.ok(!TIENE(i, 'costoUnitario') && !TIENE(i, 'impactoFinanciero')));
  w = wms();
  const admin = plano(w.c.guardarYFinalizar(w.entrar('1'), 'CIC-PRUEBA-101', [], {}, '7'));
  assert.deepStrictEqual([admin.status, admin.sinMontos, admin.items[0].impactoFinanciero], ['DIFERENCIA', undefined, 300]);
  // Sin diferencias: se finaliza, y en la respuesta no hay lista ni marca.
  w = wms();
  const todo = [{ detalleId: 'd1', cantidad: 10, total: 10 }, { detalleId: 'd2', cantidad: 4, total: 4 }, { detalleId: 'd3', cantidad: 20, total: 20 }];
  const r = plano(w.c.guardarYFinalizar(w.entrar('7'), 'CIC-PRUEBA-101', todo, {}, '1'));
  assert.deepStrictEqual(r, { success: true, status: 'OK', msg: 'Conteo Finalizado' });
});

test('el servidor sigue teniendo el costo para lo suyo (el correo del cierre), y el filtro no rompe con una respuesta rara', () => {
  const w = wms();
  w.c.calcularDiferencias(w.entrar('7'), 'CIC-PRUEBA-101');
  const dentro = plano(w.c.calcularDiferencias_('CIC-PRUEBA-101'));
  assert.deepStrictEqual(dentro.items.map((i) => i.impactoFinanciero), [300, -60, -50, 0], 'el trabajo, por dentro, los sigue calculando');
  assert.match('_diferenciasSinMontos_', /_$/);
  const sin = { moneda: false };
  assert.strictEqual(w.c._diferenciasSinMontos_(null, sin), null);
  assert.deepStrictEqual(plano(w.c._diferenciasSinMontos_({ success: false, msg: 'x' }, sin)), { success: false, msg: 'x' });
  assert.deepStrictEqual(plano(w.c._diferenciasSinMontos_({ items: [null, { a: 1, costoUnitario: 2 }] }, sin)), { items: [null, { a: 1 }], sinMontos: true });
  assert.deepStrictEqual(plano(w.c._diferenciasSinMontos_({ items: [{ costoUnitario: 2 }] }, { moneda: true })), { items: [{ costoUnitario: 2 }] });
  // Sin sesión, por si alguien la llama mal: se trata como quien no ve montos.
  assert.deepStrictEqual(plano(w.c._diferenciasSinMontos_({ items: [{ costoUnitario: 2 }] }, undefined)), { items: [{}], sinMontos: true });
});

/** El tablero «Calidad» ya armado (el SIC no entra en esta prueba): dos productos con su dinero y los RD$ de un mes. */
const CALIDAD = () => ({
  items: [{ articuloId: 'A2', descripcion: 'Producto dos', linea: 'LINEA', clase_prod: 'CLASE', clase_abc: 'A', impactoDinero: -500, impactoBultos: -5, impActual: 0, impM1: -5, impM2: 0, impM3: 0, estado: 'HISTORICO' },
          { articuloId: 'A1', descripcion: 'Producto uno', linea: 'LINEA', clase_prod: 'CLASE', clase_abc: 'B', impactoDinero: 120, impactoBultos: 2, impActual: 2, impM1: 0, impM2: 0, impM3: 0, estado: 'ACTIVO' }],
  resumen: { A: 1, B: 1, C: 0, D: 0 }, trend: { '2026-11': -500, '2026-12': 120 } });

test('el tablero «Calidad» del Monitor, a quien no ve montos: sin el dinero de cada producto y sin los RD$ por mes', () => {
  const w = wms();
  w.c.getDashboardCalidad_ = () => CALIDAD();
  const admin = plano(w.c.getDashboardCalidad(w.entrar('1'), { anio: '2026' }));
  assert.deepStrictEqual(admin, CALIDAD(), 'a quien ve montos le llega entero');
  const almacen = plano(w.c.getDashboardCalidad(w.entrar('7'), { anio: '2026' }));
  assert.deepStrictEqual([almacen.sinMontos, almacen.trend], [true, {}]);
  // Los mismos productos, en el mismo orden, con sus unidades y su letra ABC (de la letra no sale el monto).
  assert.deepStrictEqual(almacen.items.map((i) => [i.articuloId, i.clase_abc, i.impactoBultos, i.impM1, i.estado]), [['A2', 'A', -5, -5, 'HISTORICO'], ['A1', 'B', 2, 0, 'ACTIVO']]);
  almacen.items.forEach((i) => assert.ok(!TIENE(i, 'impactoDinero'), 'le llegó el dinero de ' + i.articuloId));
  assert.deepStrictEqual(almacen.resumen, { A: 1, B: 1, C: 0, D: 0 });
  assert.ok(!/500|120|dinero/i.test(JSON.stringify(almacen)), 'ni una cifra de dinero en lo que viaja');
  // Compras ve montos por su rol.
  assert.deepStrictEqual(plano(w.c.getDashboardCalidad(w.entrar('20'), {})), CALIDAD());
  // El filtro es privado y no rompe con una respuesta rara.
  assert.match('_calidadSinMontos_', /_$/);
  assert.strictEqual(w.c._calidadSinMontos_(null, { moneda: false }), null);
  assert.deepStrictEqual(plano(w.c._calidadSinMontos_({ items: [null, { a: 1, impactoDinero: 3 }] }, { moneda: false })), { items: [null, { a: 1 }], trend: {}, sinMontos: true });
  assert.deepStrictEqual(plano(w.c._calidadSinMontos_({ error: 'x' }, undefined)), { error: 'x', trend: {}, sinMontos: true });
});
