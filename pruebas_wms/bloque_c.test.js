// bloque_c.test.js — Fase 0, tanda 2, bloque C: sesión en las funciones que llama el navegador (26/11/2026).
//
// Cada función migrada tiene su PUERTA (el nombre de siempre: recibe el token de primero y pide la sesión) y su TRABAJO
// (privado, termina en «_»). Aquí se cuida, función por función:
//   - sin token, con un token inventado o con la sesión vencida, la puerta no contesta;
//   - el usuario sale de la sesión: lo que mande el navegador en el puesto del usuario se ignora;
//   - la página la llama por el envoltorio y está en la lista de las que reciben el token.
// Los usuarios y los conteos son INVENTADOS aquí.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const PAGINA = fs.readFileSync(path.join(WMS, 'Global_JS.html'), 'utf8');
const VENCIDA = { message: 'Tu sesión venció. Vuelve a entrar.' };
const plano = (x) => (x === null || x === undefined ? null : JSON.parse(JSON.stringify(x)));

const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];
const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID',
  'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot',
  'Costo_Snapshot', 'Conteo_Cajas', 'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja',
  'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];

function wms() {
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo,recepcion,ciclico,logistica,monitor', ''],
    ['7', 'Almacén 101', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'conteo,recepcion', ''],
    ['9', 'Almacén 202', 'clave-de-prueba-9', '202', 'ALMACEN', true, 'conteo', ''],
    ['11', 'Inactivo', 'clave-de-prueba-11', '101', 'ALMACEN', false, 'conteo', '']]);
  const hoy = new Date().toISOString().slice(0, 10) + ' 08:00:00';
  gas.hoja('WMS_Conteos_Header', [HEADER,
    ['CIC-PRUEBA-101', hoy, 'CICLICO', 'Cíclico de prueba', '101', 'Pendiente', '7', 'Media', '', '', '', '', '', '', '', '', ''],
    ['CIC-PRUEBA-202', hoy, 'CICLICO', 'Cíclico de prueba', '202', 'Pendiente', '9', 'Media', '', '', '', '', '', '', '', '', ''],
    ['CIC-PRUEBA-203', hoy, 'CICLICO', 'Cíclico de prueba', '203', 'Pendiente', '1', 'Media', '', '', '', '', '', '', '', '', '']]);
  gas.hoja('WMS_Conteos_Detalle', [DETALLE]);
  const cache = gas.ctx.CacheService.getScriptCache();
  const w = { gas, c: gas.ctx };
  w.entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  w.vencer = (t) => cache.remove('wms_tok_' + t);
  return w;
}

/** Sin sesión, la puerta no contesta: sin token, con basura, con un token inventado, vencido o de un usuario inactivo. */
function sinSesionNoContesta(w, llamar) {
  const vencido = w.entrar('7');
  w.vencer(vencido);
  for (const t of [undefined, null, '', 'inventado', w.c.Utilities.getUuid(), vencido, w.entrar('11')]) {
    assert.throws(() => llamar(t), VENCIDA, 'con el token ' + JSON.stringify(t));
  }
}

/** La página la llama por el envoltorio, y el envoltorio le pone el token. */
function vaPorElEnvoltorio(nombre, pagina) {
  assert.match(PAGINA, new RegExp('\\b' + nombre + ':\\s*1\\b'), nombre + ' está en la lista de las que reciben el token');
  const texto = fs.readFileSync(path.join(WMS, pagina), 'utf8');
  assert.match(texto, new RegExp("runGoogleScript\\(\\s*'" + nombre + "'"), pagina + ' la llama por el envoltorio');
  assert.ok(!new RegExp('google\\.script\\.run[^;]{0,300}\\.' + nombre + '\\(').test(texto), pagina + ' no la llama directo');
}

// ── C2 · Mis tareas ─────────────────────────────────────────────────────────────────────────────────────────────────

test('C2 · obtenerMisConteos: sin sesión no contesta', () => {
  const w = wms();
  sinSesionNoContesta(w, (t) => w.c.obtenerMisConteos(t, '7', '', '45dias'));
  sinSesionNoContesta(w, (t) => w.c.obtenerMisConteos(t, 'admin', '', 'todo'));
});

test('C2 · obtenerMisConteos: el usuario sale de la sesión, no de lo que mande el navegador', () => {
  const w = wms();
  const ids = (r) => plano(r).map((x) => x.id).sort();
  const t7 = w.entrar('7'), t9 = w.entrar('9'), t1 = w.entrar('1');
  assert.deepStrictEqual(ids(w.c.obtenerMisConteos(t7, '7', '', '45dias')), ['CIC-PRUEBA-101'], 'el del 101 ve lo del 101');
  assert.deepStrictEqual(ids(w.c.obtenerMisConteos(t9, '9', '', '45dias')), ['CIC-PRUEBA-202']);
  // Antes bastaba mandar «admin», o el usuario de otro, para ver lo ajeno. Ahora eso se ignora.
  assert.deepStrictEqual(ids(w.c.obtenerMisConteos(t7, 'admin', '', 'todo')), ['CIC-PRUEBA-101'], 'mandar «admin» ya no abre todos los almacenes');
  assert.deepStrictEqual(ids(w.c.obtenerMisConteos(t7, '9', '', '45dias')), ['CIC-PRUEBA-101'], 'ni mandar el usuario de otro');
  assert.deepStrictEqual(ids(w.c.obtenerMisConteos(t7, undefined, '', '45dias')), ['CIC-PRUEBA-101'], 'ni dejarlo vacío');
  assert.deepStrictEqual(ids(w.c.obtenerMisConteos(t1, '7', '', '45dias')), ['CIC-PRUEBA-101', 'CIC-PRUEBA-202', 'CIC-PRUEBA-203'], 'quien tiene los tres almacenes ve los tres, mande lo que mande');
});

test('C2 · obtenerMisConteos: el trabajo es privado y la página la llama por el envoltorio', () => {
  const w = wms();
  assert.strictEqual(typeof w.c.obtenerMisConteos_, 'function', 'el trabajo existe y es privado');
  vaPorElEnvoltorio('obtenerMisConteos', 'JS_Tareas.html');
});

// ── C3 · Cíclico ────────────────────────────────────────────────────────────────────────────────────────────────────

const SIN_PERMISO = { message: 'No tienes permiso para esto.' };

test('C3 · crear un cíclico, por clase o general: sin sesión no se crea nada', () => {
  const w = wms();
  const antes = w.gas.hojas.get('WMS_Conteos_Header').v.length;
  sinSesionNoContesta(w, (t) => w.c.crearTareaCiclico(t, 'Prueba', [{ articuloId: 'A1', descripcion: 'Producto de prueba' }], '101', '7'));
  sinSesionNoContesta(w, (t) => w.c.crearInventarioPorClase(t, 'CLASE', '', '101', '7'));
  sinSesionNoContesta(w, (t) => w.c.crearInventarioGeneral(t, '', '101', '7'));
  assert.strictEqual(w.gas.hojas.get('WMS_Conteos_Header').v.length, antes, 'no quedó ni un conteo');
});

test('C3 · crearTareaCiclico: el usuario que queda anotado es el de la sesión, y el almacén tiene que ser suyo', () => {
  const w = wms();
  w.c.getDatosArticulosBatch_ = () => ({});            // el SIC no entra en esta prueba
  const avisos = [];
  w.c.notificarCreacionTarea_ = (...a) => { avisos.push(a); };
  const t7 = w.entrar('7'), t1 = w.entrar('1');
  const items = [{ articuloId: 'A1', descripcion: 'Producto de prueba' }];
  // El navegador manda el usuario 9 en el puesto del usuario: se ignora.
  const r = plano(w.c.crearTareaCiclico(t7, 'Cíclico de prueba', items, '101', '9'));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  const fila = w.gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[0] === r.id);
  assert.deepStrictEqual([String(fila[4]), fila[5], String(fila[6])], ['101', 'Abierto', '7'], 'almacén, estado y el usuario de la SESIÓN');
  assert.strictEqual(avisos[0][4], '7', 'y el aviso de creación también lleva al de la sesión');
  // Un almacén que no es suyo: no se crea.
  const antes = w.gas.hojas.get('WMS_Conteos_Header').v.length;
  assert.throws(() => w.c.crearTareaCiclico(t7, 'En el 202', items, '202', '7'), SIN_PERMISO);
  assert.strictEqual(w.gas.hojas.get('WMS_Conteos_Header').v.length, antes, 'nada escrito');
  // Quien tiene ese almacén, sí.
  assert.strictEqual(plano(w.c.crearTareaCiclico(t1, 'En el 202', items, '202', '7')).success, true);
});

test('C3 · por clase y general: la puerta le pasa al trabajo el usuario de la sesión y cuida el almacén', () => {
  const w = wms();
  const vistos = [];
  w.c.crearInventarioPorClase_ = (...a) => { vistos.push(['clase'].concat(a)); return { success: true }; };
  w.c.crearInventarioGeneral_ = (...a) => { vistos.push(['general'].concat(a)); return { success: true }; };
  const t7 = w.entrar('7');
  w.c.crearInventarioPorClase(t7, 'CLASE', 'LINEA', '101', 'admin');
  w.c.crearInventarioGeneral(t7, 'LINEA', 101, '9');
  assert.deepStrictEqual(plano(vistos), [['clase', 'CLASE', 'LINEA', '101', '7'], ['general', 'LINEA', 101, '7']]);
  assert.throws(() => w.c.crearInventarioPorClase(t7, 'CLASE', '', '203', '7'), SIN_PERMISO);
  assert.throws(() => w.c.crearInventarioGeneral(t7, '', '203', '7'), SIN_PERMISO);
  assert.strictEqual(vistos.length, 2, 'en el almacén ajeno el trabajo ni se llamó');
});

test('C3 · el buscador de productos pide sesión, y las páginas lo llaman por el envoltorio', () => {
  const w = wms();
  w.c.buscarProductosAvanzadoEx_ = (f) => ({ items: [{ articuloId: 'A1', descripcion: 'Producto de prueba' }], total: 1, filtros: f });
  sinSesionNoContesta(w, (t) => w.c.buscarProductosAvanzadoEx(t, { texto: 'abc' }));
  sinSesionNoContesta(w, (t) => w.c.buscarProductosAvanzado(t, { texto: 'abc' }));
  const t7 = w.entrar('7');
  assert.deepStrictEqual(plano(w.c.buscarProductosAvanzadoEx(t7, { texto: 'abc' })).filtros, { texto: 'abc' }, 'los filtros llegan igual al trabajo');
  assert.deepStrictEqual(plano(w.c.buscarProductosAvanzado(t7, { texto: 'abc' })), [{ articuloId: 'A1', descripcion: 'Producto de prueba' }], 'la firma vieja sigue devolviendo la lista');
  vaPorElEnvoltorio('crearTareaCiclico', 'JS_Ciclico.html');
  vaPorElEnvoltorio('crearInventarioPorClase', 'JS_Ciclico.html');
  vaPorElEnvoltorio('crearInventarioGeneral', 'JS_Ciclico.html');
  vaPorElEnvoltorio('buscarProductosAvanzadoEx', 'JS_Ciclico.html');
  vaPorElEnvoltorio('buscarProductosAvanzado', 'JS_Turnos.html');
  vaPorElEnvoltorio('buscarProductosAvanzado', 'Modal_ExtraEjecucion.html');
});

// ── C4 · Recepción ──────────────────────────────────────────────────────────────────────────────────────────────────

test('C4 · Recepción: sin sesión ninguna de sus cinco funciones contesta, y no sale ningún correo', () => {
  const w = wms();
  const llamados = [];
  ['getOrdenesPendientes_', 'getSucursalesVirtuales_', 'getProductosProveedor_', 'crearTareaRecepcion_', 'enviarReporteTransito_'].forEach((n) => {
    assert.strictEqual(typeof w.c[n], 'function', n + ' existe y es privada');
    w.c[n] = (...a) => { llamados.push(n); return []; };
  });
  sinSesionNoContesta(w, (t) => w.c.getOrdenesPendientes(t, '8', '101'));
  sinSesionNoContesta(w, (t) => w.c.getSucursalesVirtuales(t));
  sinSesionNoContesta(w, (t) => w.c.getProductosProveedor(t, '8'));
  sinSesionNoContesta(w, (t) => w.c.crearTareaRecepcion(t, [], 'PROVEEDOR', '101', '7'));
  sinSesionNoContesta(w, (t) => w.c.enviarReporteTransito(t, '101', 'alguien@prueba.test'));
  assert.deepStrictEqual(llamados, [], 'ningún trabajo se llamó');
  assert.deepStrictEqual(w.gas.correos, [], 'ni salió ningún correo');
});

test('C4 · Recepción: con sesión, cada puerta le pasa al trabajo lo mismo que recibía antes', () => {
  const w = wms();
  const vistos = [];
  ['getOrdenesPendientes_', 'getSucursalesVirtuales_', 'getProductosProveedor_', 'crearTareaRecepcion_', 'enviarReporteTransito_'].forEach((n) => {
    w.c[n] = (...a) => { vistos.push([n].concat(a)); return { ok: n }; };
  });
  const t7 = w.entrar('7');
  w.c.getOrdenesPendientes(t7, '8', '101');
  w.c.getSucursalesVirtuales(t7);
  w.c.getProductosProveedor(t7, '8');
  w.c.crearTareaRecepcion(t7, [{ articuloId: 'A1' }], 'PROVEEDOR DE PRUEBA', '101', 'admin');
  w.c.enviarReporteTransito(t7, '101', '');
  assert.deepStrictEqual(plano(vistos), [
    ['getOrdenesPendientes_', '8', '101'],
    ['getSucursalesVirtuales_'],
    ['getProductosProveedor_', '8'],
    ['crearTareaRecepcion_', [{ articuloId: 'A1' }], 'PROVEEDOR DE PRUEBA', '101', '7'],     // el usuario es el de la sesión, no «admin»
    ['enviarReporteTransito_', '101', ''],
  ]);
  assert.throws(() => w.c.crearTareaRecepcion(t7, [], 'PROVEEDOR', '203', '7'), SIN_PERMISO, 'una recepción en un almacén que no es suyo');
  assert.strictEqual(vistos.length, 5);
});

test('C4 · Recepción: la página las llama por el envoltorio, y el servidor llama a los trabajos', () => {
  ['getOrdenesPendientes', 'getSucursalesVirtuales', 'getProductosProveedor', 'crearTareaRecepcion', 'enviarReporteTransito']
    .forEach((n) => vaPorElEnvoltorio(n, 'JS_Recepcion.html'));
  const servidor = SERVIDOR.map((a) => fs.readFileSync(path.join(WMS, a), 'utf8')).join('\n');
  assert.match(servidor, /getSucursalesVirtuales_\(\) : \[\]/, 'Usuarios y roles pide las sucursales al trabajo');
  assert.match(servidor, /const resultado = enviarReporteTransito_\(suc\);/, 'el envío automático llama al trabajo');
});

// ── C5 · Logística ──────────────────────────────────────────────────────────────────────────────────────────────────

const LOGISTICA = ['getRecepcionesPendientesLogistica', 'obtenerDetalleCierreLogistico', 'guardarLogisticaAlmacen', 'cerrarConciliacionCompras'];

test('C5 · Logística: sin sesión ninguna de sus cuatro funciones contesta ni escribe', () => {
  const w = wms();
  const llamados = [];
  LOGISTICA.forEach((n) => {
    assert.strictEqual(typeof w.c[n + '_'], 'function', n + '_ existe y es privada');
    w.c[n + '_'] = () => { llamados.push(n); return {}; };
  });
  sinSesionNoContesta(w, (t) => w.c.getRecepcionesPendientesLogistica(t, '7', '101'));
  sinSesionNoContesta(w, (t) => w.c.obtenerDetalleCierreLogistico(t, 'REC-PRUEBA'));
  sinSesionNoContesta(w, (t) => w.c.guardarLogisticaAlmacen(t, 'REC-PRUEBA', {}, [], [], [], '7'));
  sinSesionNoContesta(w, (t) => w.c.cerrarConciliacionCompras(t, 'REC-PRUEBA', [], '7'));
  assert.deepStrictEqual(llamados, [], 'ningún trabajo se llamó');
});

test('C5 · Logística: el usuario que llega al trabajo es el de la sesión, mande lo que mande la página', () => {
  const w = wms();
  const vistos = [];
  LOGISTICA.forEach((n) => { w.c[n + '_'] = (...a) => { vistos.push([n].concat(a)); return { success: true }; }; });
  const t7 = w.entrar('7');
  w.c.getRecepcionesPendientesLogistica(t7, 'admin', '101');
  w.c.obtenerDetalleCierreLogistico(t7, 'REC-PRUEBA');
  w.c.guardarLogisticaAlmacen(t7, 'REC-PRUEBA', { placa: 'A123456' }, ['DOC-1'], [{ id: 'd1', q: 3 }], [], '9');
  w.c.cerrarConciliacionCompras(t7, 'REC-PRUEBA', [{ doc: 'DOC-1' }], 'Anon');
  assert.deepStrictEqual(plano(vistos), [
    ['getRecepcionesPendientesLogistica', '7', '101'],
    ['obtenerDetalleCierreLogistico', 'REC-PRUEBA'],
    ['guardarLogisticaAlmacen', 'REC-PRUEBA', { placa: 'A123456' }, ['DOC-1'], [{ id: 'd1', q: 3 }], [], '7'],
    ['cerrarConciliacionCompras', 'REC-PRUEBA', [{ doc: 'DOC-1' }], '7'],
  ]);
});

test('C5 · Logística: la página las llama por el envoltorio, y el cierre de Compras pide el detalle al trabajo', () => {
  LOGISTICA.forEach((n) => vaPorElEnvoltorio(n, 'JS_Logistica.html'));
  const servidor = fs.readFileSync(path.join(WMS, 'Controller_Logistica.js'), 'utf8');
  assert.match(servidor, /const dataItems = obtenerDetalleCierreLogistico_\(recepcionId\);/);
});
