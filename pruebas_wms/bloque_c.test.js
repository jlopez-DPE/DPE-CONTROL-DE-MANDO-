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

// ── C6 · El conteo (30/11/2026) ─────────────────────────────────────────────────────────────────────────────────────

const CONTEO = ['obtenerDetalleConteo', 'getEstadoLogistico', 'getHeaderInfoRapido', 'guardarAvanceConteo', 'registrarImpresionConteo',
  'agregarProductoExtraConteo', 'calcularDiferencias', 'guardarYFinalizar', 'cerrarConRecuento', 'cerrarConAjuste', 'guardarReferenciaSIC',
  'cancelarConteo', 'enviarHojaConteoManual'];

/** Cada puerta del conteo, llamada como la llama la página (el token lo pone el envoltorio, de primero). */
function llamadasDelConteo(w, usuarioDeLaPagina) {
  const u = usuarioDeLaPagina;
  return {
    obtenerDetalleConteo: (t) => w.c.obtenerDetalleConteo(t, 'CIC-PRUEBA-101'),
    getEstadoLogistico: (t) => w.c.getEstadoLogistico(t, 'CIC-PRUEBA-101'),
    getHeaderInfoRapido: (t) => w.c.getHeaderInfoRapido(t, 'CIC-PRUEBA-101'),
    guardarAvanceConteo: (t) => w.c.guardarAvanceConteo(t, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 9, total: 9 }]),
    registrarImpresionConteo: (t) => w.c.registrarImpresionConteo(t, 'CIC-PRUEBA-101', 'Pedro', u),
    agregarProductoExtraConteo: (t) => w.c.agregarProductoExtraConteo(t, 'CIC-PRUEBA-101', { articuloId: 'A9', descripcion: 'Extra de prueba' }),
    calcularDiferencias: (t) => w.c.calcularDiferencias(t, 'CIC-PRUEBA-101'),
    guardarYFinalizar: (t) => w.c.guardarYFinalizar(t, 'CIC-PRUEBA-101', [], 'Cierre Usuario', u),
    cerrarConRecuento: (t) => w.c.cerrarConRecuento(t, 'CIC-PRUEBA-101', 'Decisión Usuario', u, [{ articuloId: 'A1' }]),
    cerrarConAjuste: (t) => w.c.cerrarConAjuste(t, 'CIC-PRUEBA-101', 'Decisión Usuario', u, []),     // la página manda un dato de más: sobra
    guardarReferenciaSIC: (t) => w.c.guardarReferenciaSIC(t, 'CIC-PRUEBA-101', 'AJ-1'),
    cancelarConteo: (t) => w.c.cancelarConteo(t, 'CIC-PRUEBA-101', 'prueba', u),
    enviarHojaConteoManual: (t) => w.c.enviarHojaConteoManual(t, 'CIC-PRUEBA-101', 'alguien@prueba.test'),
  };
}

/** Dos renglones en el conteo de prueba del 101. */
function conRenglones(w) {
  const det = w.gas.hojas.get('WMS_Conteos_Detalle');
  det.appendRow(['d1', 'CIC-PRUEBA-101', "'A1", 'Producto de prueba', 'CAJAS', 0, '', '', '', '', 0, '', '', 1, 0, '[]', '']);
  det.appendRow(['d2', 'CIC-PRUEBA-101', "'A2", 'Otro producto de prueba', 'CAJAS', 0, '', '', '', '', 0, '', '', 1, 0, '[]', '']);
  return det;
}

test('C6 · el conteo: sin sesión ninguna de sus trece funciones contesta, ni escribe, ni manda correo', () => {
  const w = wms();
  conRenglones(w);
  const foto = () => JSON.stringify([w.gas.hojas.get('WMS_Conteos_Header').v, w.gas.hojas.get('WMS_Conteos_Detalle').v]);
  const antes = foto();
  const llamadas = llamadasDelConteo(w, '1');
  assert.deepStrictEqual(Object.keys(llamadas).sort(), CONTEO.slice().sort(), 'están las trece');
  CONTEO.forEach((n) => {
    assert.strictEqual(typeof w.c[n + '_'], 'function', n + '_ existe y es privada');
    sinSesionNoContesta(w, llamadas[n]);
  });
  // Con la firma de antes (el conteo donde ahora va el token), tampoco.
  assert.throws(() => w.c.guardarAvanceConteo('CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 9, total: 9 }]), VENCIDA);
  assert.throws(() => w.c.cancelarConteo('CIC-PRUEBA-101', 'prueba', '1'), VENCIDA);
  assert.throws(() => w.c.enviarHojaConteoManual('CIC-PRUEBA-101', 'alguien@prueba.test'), VENCIDA);
  assert.strictEqual(foto(), antes, 'ni una celda cambió en los conteos');
  assert.deepStrictEqual(w.gas.correos, [], 'ni salió ningún correo');
});

test('C6 · el conteo: con sesión, cada puerta le pasa al trabajo lo de antes, con el usuario de la sesión', () => {
  const w = wms();
  const vistos = [];
  CONTEO.forEach((n) => { w.c[n + '_'] = (...a) => { vistos.push([n].concat(a)); return { success: true }; }; });
  const t7 = w.entrar('7');
  const llamadas = llamadasDelConteo(w, '1');          // la página dice que es el usuario 1; la sesión es del 7
  CONTEO.forEach((n) => llamadas[n](t7));
  // Guardar un renglón le pasa además al trabajo la libreta de los tiempos, con lo que tardó la sesión ya anotado (aquí solo
  // «cache»: la persona se leyó en la primera llamada y no se vuelve a la hoja hasta 30 segundos después).
  // Desde el bloque E le pasa también el usuario de la sesión (para la auditoría), no el que diga la página.
  const guardar = vistos.find((v) => v[0] === 'guardarAvanceConteo');
  assert.deepStrictEqual(Object.keys(guardar[3]), ['cache']);
  assert.strictEqual(guardar[4], '7');
  guardar.length = 3;
  assert.deepStrictEqual(plano(vistos), [
    ['obtenerDetalleConteo', 'CIC-PRUEBA-101'],
    ['getEstadoLogistico', 'CIC-PRUEBA-101'],
    ['getHeaderInfoRapido', 'CIC-PRUEBA-101'],
    ['guardarAvanceConteo', 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 9, total: 9 }]],
    ['registrarImpresionConteo', 'CIC-PRUEBA-101', 'Pedro', '7'],
    ['agregarProductoExtraConteo', 'CIC-PRUEBA-101', { articuloId: 'A9', descripcion: 'Extra de prueba' }, '7'],     // con el usuario, para la auditoría (bloque E)
    ['calcularDiferencias', 'CIC-PRUEBA-101'],
    ['guardarYFinalizar', 'CIC-PRUEBA-101', [], 'Cierre Usuario', '7'],
    ['cerrarConRecuento', 'CIC-PRUEBA-101', 'Decisión Usuario', '7', [{ articuloId: 'A1' }]],
    ['cerrarConAjuste', 'CIC-PRUEBA-101', 'Decisión Usuario', '7'],
    ['guardarReferenciaSIC', 'CIC-PRUEBA-101', 'AJ-1', '7'],
    ['cancelarConteo', 'CIC-PRUEBA-101', 'prueba', '7'],
    ['enviarHojaConteoManual', 'CIC-PRUEBA-101', 'alguien@prueba.test'],
  ]);
});

test('C6 · guardar un renglón: guarda lo mismo que antes y dice cuánto tardó cada parte', () => {
  const w = wms();
  const det = conRenglones(w);
  const renglon = (id) => det.v.find((f) => f[0] === id);
  const t7 = w.entrar('7'), t9 = w.entrar('9');
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  assert.ok(r.ms && Number.isInteger(r.ms.sesion) && Number.isInteger(r.ms.trabajo) && r.ms.sesion >= 0 && r.ms.trabajo >= 0, 'trae lo que tardó la sesión y el guardado: ' + JSON.stringify(r));
  // Y cada paso de las dos partes, en su orden (versión 133: para saber en qué se van los 0.8 s de la sesión y los 3 s de guardar;
  // desde el bloque E, el guardado lee solo lo necesario y sus pasos son otros).
  assert.deepStrictEqual(Object.keys(r.ms.pasos), ['cache', 'abrir', 'medidas', 'leer', 'usuario', 'renovar', 'encabezado', 'bloqueo', 'ubicar', 'candado', 'renglon', 'escribir', 'asentar']);
  assert.ok(Object.values(r.ms.pasos).every((n) => Number.isInteger(n) && n >= 0), JSON.stringify(r.ms.pasos));
  assert.deepStrictEqual([renglon('d2')[9], renglon('d2')[12]], [3, 3.5], 'lo digitado y el total, en sus columnas');
  assert.deepStrictEqual([renglon('d1')[9], renglon('d1')[12]], ['', ''], 'el otro renglón no se tocó');
  // Un conteo cerrado sigue sin dejar guardar, y la respuesta también trae los tiempos.
  w.gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[0] === 'CIC-PRUEBA-202')[5] = 'Cerrado';
  const cerrado = plano(w.c.guardarAvanceConteo(t9, 'CIC-PRUEBA-202', [{ detalleId: 'd1', cantidad: 8, total: 8 }]));
  assert.strictEqual(cerrado.success, false); assert.match(cerrado.msg, /Tarea cerrada/); assert.ok(cerrado.ms);
  assert.deepStrictEqual([renglon('d1')[9], renglon('d1')[12]], ['', ''], 'y no escribió');
});

test('C6 · finalizar: por dentro llama a los trabajos (no vuelve a pedir sesión) y encuentra la diferencia', () => {
  const w = wms();
  const det = conRenglones(w);
  const t7 = w.entrar('7');
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]);
  const r = plano(w.c.guardarYFinalizar(t7, 'CIC-PRUEBA-101', [], 'Cierre Usuario', 'admin'));
  assert.deepStrictEqual([r.success, r.status, r.items.length], [true, 'DIFERENCIA', 2], JSON.stringify(r));
  assert.deepStrictEqual(r.items.map((i) => [i.articuloId, i.diferencia, i.tieneDiferencia]).sort(), [['A1', 0, false], ['A2', 3.5, true]]);
  assert.strictEqual(det.v.find((f) => f[0] === 'd2')[14], 3.5, 'la diferencia quedó escrita en su columna');
  // El reporte de discrepancias de la pantalla (calcularDiferencias) da lo mismo por su puerta.
  assert.strictEqual(plano(w.c.calcularDiferencias(t7, 'CIC-PRUEBA-101')).hayDiferencias, true);
});

test('C6 · cancelar un conteo: «solo el usuario 1» ya no se puede fingir desde el navegador', () => {
  const w = wms();
  const estado = (id) => String(w.gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[0] === id)[5]);
  const t7 = w.entrar('7'), t1 = w.entrar('1');
  // Antes bastaba mandar «1» en el puesto del usuario. Ahora ese puesto se ignora.
  const no = plano(w.c.cancelarConteo(t7, 'CIC-PRUEBA-101', 'prueba', '1'));
  assert.strictEqual(no.success, false); assert.match(no.msg, /No autorizado/);
  assert.strictEqual(estado('CIC-PRUEBA-101'), 'Pendiente', 'nada cambió');
  // El usuario 1 cancela, mande lo que mande la página.
  const si = plano(w.c.cancelarConteo(t1, 'CIC-PRUEBA-101', 'prueba', '7'));
  assert.strictEqual(si.success, true, JSON.stringify(si));
  assert.strictEqual(estado('CIC-PRUEBA-101'), 'Cancelado');
});

// M2, pieza 4.7 (09/12/2026, quien opera): el recuento ya no queda a nombre de nadie: nace por asignar. Lo que esta
// prueba cuidaba sigue igual: nunca a nombre del que mandó la página.
test('C6 · cerrar con recuento: el recuento nace por asignar, nunca a nombre del que mandó la página', () => {
  const w = wms();
  conRenglones(w);
  w.c.getDatosArticulosBatch_ = () => ({});            // el SIC no entra en esta prueba
  w.c.notificarCreacionTarea_ = () => {};
  w.c.notificarCierreConteo_ = () => {};
  const t7 = w.entrar('7');
  const r = plano(w.c.cerrarConRecuento(t7, 'CIC-PRUEBA-101', 'Decisión Usuario', '9', [{ articuloId: 'A2', descripcion: 'Otro producto de prueba' }]));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  const h = w.gas.hojas.get('WMS_Conteos_Header').v;
  const padre = h.find((f) => f[0] === 'CIC-PRUEBA-101'), hijo = h.find((f) => String(f[14]) === 'CIC-PRUEBA-101');
  assert.strictEqual(String(padre[5]), 'Cerrado', 'el conteo queda cerrado');
  assert.ok(hijo, 'y nace su recuento');
  assert.deepStrictEqual([String(hijo[2]), String(hijo[4]), String(hijo[6])], ['Recuento', '101', ''], 'por asignar (4.7), no a nombre del que mandó la página (9)');
});

test('C6 · imprimir la hoja: el correo de inicio dice el usuario de la sesión', () => {
  const w = wms();
  conRenglones(w);
  w.c.getStocksBatch_ = () => ({});                    // el SIC no entra en esta prueba
  w.c.getDbConfig_ = () => ({ emailRecipients: 'avisos@prueba.test' });
  const t7 = w.entrar('7');
  const r = plano(w.c.registrarImpresionConteo(t7, 'CIC-PRUEBA-101', 'Pedro', 'admin'));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  assert.strictEqual(String(w.gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[0] === 'CIC-PRUEBA-101')[5]), 'Conteo Iniciado');
  assert.strictEqual(w.gas.correos.length, 1);
  assert.match(w.gas.correos[0].htmlBody, /Responsable: Pedro<br>Usuario: 7</, 'el usuario es el de la sesión, no «admin»');
});

test('C6 · las páginas llaman a las trece por el envoltorio, y el servidor llama a los trabajos', () => {
  ['obtenerDetalleConteo', 'getEstadoLogistico', 'getHeaderInfoRapido', 'guardarAvanceConteo', 'registrarImpresionConteo', 'calcularDiferencias',
    'guardarYFinalizar', 'guardarReferenciaSIC', 'cancelarConteo', 'enviarHojaConteoManual'].forEach((n) => vaPorElEnvoltorio(n, 'JS_Ejecucion.html'));
  vaPorElEnvoltorio('agregarProductoExtraConteo', 'Modal_ExtraEjecucion.html');
  vaPorElEnvoltorio('obtenerDetalleConteo', 'Modal_ExtraEjecucion.html');
  // Cerrar con recuento o con ajuste: la página arma el nombre y lo manda por el envoltorio.
  ['cerrarConRecuento', 'cerrarConAjuste'].forEach((n) => assert.match(PAGINA, new RegExp('\\b' + n + ':\\s*1\\b'), n + ' está en la lista'));
  assert.match(PAGINA, /const method = accion === 'recuento' \? 'cerrarConRecuento' : 'cerrarConAjuste';\s*const res = await runGoogleScript\(method, currentTaskId, "Decisión Usuario", currentUser\.id, itemsParaRecuento\);/);
  // Ninguna página llama directo (sin el envoltorio) a ninguna de las trece.
  fs.readdirSync(WMS).filter((f) => f.endsWith('.html')).forEach((f) => {
    const texto = fs.readFileSync(path.join(WMS, f), 'utf8');
    CONTEO.forEach((n) => assert.ok(!new RegExp('google\\.script\\.run[^;]{0,400}\\.' + n + '\\(').test(texto), f + ' llama directo a ' + n));
  });
  // El servidor, por dentro, llama a los trabajos.
  const servidor = SERVIDOR.map((a) => fs.readFileSync(path.join(WMS, a), 'utf8')).join('\n');
  assert.match(servidor, /const saveRes = guardarAvanceConteo_\(conteoId, updates, null, uid\);/);     // desde el bloque E, con el usuario (para la auditoría)
  assert.match(servidor, /const diffRes = calcularDiferencias_\(conteoId\);/);
  assert.match(servidor, /const dataDiff = calcularDiferencias_\(currentId\);/);
  assert.match(servidor, /const headerInfo = getHeaderInfoRapido_\(currentId\);/);
  CONTEO.forEach((n) => {
    const llamadasALaPuerta = servidor.split('\n').filter((l) => new RegExp('(^|[^A-Za-z0-9_$.])' + n + '\\(').test(l) && !/^\s*(\/\/|\*)/.test(l) && !new RegExp('^function ' + n + '\\(').test(l));
    assert.deepStrictEqual(llamadasALaPuerta, [], 'nadie en el servidor llama a la puerta de ' + n);
  });
});

// ── C7 · El Monitor (30/11/2026) ────────────────────────────────────────────────────────────────────────────────────

const MONITOR = ['getTrazabilidadJerarquica', 'getDashboardCalidad', 'buscarProductosSQL', 'enviarKardexPDF', 'enviarReportePDF', 'enviarSeguimientoPDF',
  'exportarTablaExcel', 'exportarExcelSeguimientoInventario', 'exportarExcelSeguimientoDetalle', 'exportarExcelDevolucionesRetro', 'exportarExcelMovRetro',
  'exportarExcelNotasRetro', 'crearCiclicoDesdeConteosCierre'];

/** Cada puerta del Monitor, llamada como la llama la página (el token lo pone el envoltorio, de primero). */
function llamadasDelMonitor(w) {
  return {
    getTrazabilidadJerarquica: (t) => w.c.getTrazabilidadJerarquica(t, { anio: 2026, mes: 10 }),
    getDashboardCalidad: (t) => w.c.getDashboardCalidad(t, { anio: 2026 }),
    buscarProductosSQL: (t) => w.c.buscarProductosSQL(t, 'tapas'),
    enviarKardexPDF: (t) => w.c.enviarKardexPDF(t, { titulo: 'Kárdex de prueba' }, 'alguien@prueba.test'),
    enviarReportePDF: (t) => w.c.enviarReportePDF(t, { titulo: 'Reporte de prueba' }, 'alguien@prueba.test'),
    enviarSeguimientoPDF: (t) => w.c.enviarSeguimientoPDF(t, { titulo: 'Seguimiento de prueba' }, 'alguien@prueba.test'),
    exportarTablaExcel: (t) => w.c.exportarTablaExcel(t, { titulo: 'Tabla de prueba', filas: [] }),
    exportarExcelSeguimientoInventario: (t) => w.c.exportarExcelSeguimientoInventario(t, [{ a: 1 }]),
    exportarExcelSeguimientoDetalle: (t) => w.c.exportarExcelSeguimientoDetalle(t, [{ a: 2 }]),
    exportarExcelDevolucionesRetro: (t) => w.c.exportarExcelDevolucionesRetro(t, [{ a: 3 }]),
    exportarExcelMovRetro: (t) => w.c.exportarExcelMovRetro(t, [{ a: 4 }]),
    exportarExcelNotasRetro: (t) => w.c.exportarExcelNotasRetro(t, [{ a: 5 }]),
    crearCiclicoDesdeConteosCierre: (t) => w.c.crearCiclicoDesdeConteosCierre(t, [{ codigo: 'A1', alm: '101', producto: 'Producto de prueba', umb: 'CAJAS' }], '1', 'Conteo de prueba'),
  };
}

test('C7 · el Monitor: sin sesión ninguna de sus trece funciones contesta, ni escribe, ni manda correo', () => {
  const w = wms();
  const llamados = [];
  MONITOR.forEach((n) => {
    assert.strictEqual(typeof w.c[n + '_'], 'function', n + '_ existe y es privada');
    w.c[n + '_'] = () => { llamados.push(n); return {}; };
  });
  const antes = JSON.stringify(w.gas.hojas.get('WMS_Conteos_Header').v);
  const llamadas = llamadasDelMonitor(w);
  assert.deepStrictEqual(Object.keys(llamadas).sort(), MONITOR.slice().sort(), 'están las trece');
  MONITOR.forEach((n) => sinSesionNoContesta(w, llamadas[n]));
  // Con la firma de antes (el primer dato donde ahora va el token), tampoco.
  assert.throws(() => w.c.enviarReportePDF({ titulo: 'x' }, 'alguien@prueba.test'), VENCIDA);
  assert.throws(() => w.c.crearCiclicoDesdeConteosCierre([{ codigo: 'A1', alm: '101' }], '1', 'x'), VENCIDA);
  assert.deepStrictEqual(llamados, [], 'ningún trabajo se llamó');
  assert.strictEqual(JSON.stringify(w.gas.hojas.get('WMS_Conteos_Header').v), antes, 'ni un conteo nuevo');
  assert.deepStrictEqual(w.gas.correos, [], 'ni salió ningún correo');
});

test('C7 · el Monitor: con sesión, cada puerta le pasa al trabajo lo de antes', () => {
  const w = wms();
  const vistos = [];
  MONITOR.forEach((n) => { w.c[n + '_'] = (...a) => { vistos.push([n].concat(a)); return { success: true }; }; });
  const t7 = w.entrar('7');
  const llamadas = llamadasDelMonitor(w);
  MONITOR.forEach((n) => llamadas[n](t7));
  assert.deepStrictEqual(plano(vistos), [
    ['getTrazabilidadJerarquica', { anio: 2026, mes: 10 }],
    ['getDashboardCalidad', { anio: 2026 }],
    ['buscarProductosSQL', 'tapas'],
    ['enviarKardexPDF', { titulo: 'Kárdex de prueba' }, 'alguien@prueba.test'],
    ['enviarReportePDF', { titulo: 'Reporte de prueba' }, 'alguien@prueba.test'],
    ['enviarSeguimientoPDF', { titulo: 'Seguimiento de prueba' }, 'alguien@prueba.test'],
    ['exportarTablaExcel', { titulo: 'Tabla de prueba', filas: [] }],
    ['exportarExcelSeguimientoInventario', [{ a: 1 }]],
    ['exportarExcelSeguimientoDetalle', [{ a: 2 }]],
    ['exportarExcelDevolucionesRetro', [{ a: 3 }]],
    ['exportarExcelMovRetro', [{ a: 4 }]],
    ['exportarExcelNotasRetro', [{ a: 5 }]],
    ['crearCiclicoDesdeConteosCierre', [{ codigo: 'A1', alm: '101', producto: 'Producto de prueba', umb: 'CAJAS' }], '7', 'Conteo de prueba'],   // el 7 de la sesión, no el «1» de la página
  ]);
});

test('C7 · mandar a contar desde un reporte: a nombre de la sesión, y solo en almacenes de la persona', () => {
  const w = wms();
  const vistos = [];
  w.c.crearCiclicoDesdeConteosCierre_ = (...a) => { vistos.push(a); return { success: true, tareas: [] }; };
  const t7 = w.entrar('7'), t1 = w.entrar('1');
  const del101 = { codigo: 'A1', alm: '101', producto: 'Uno' }, del202 = { codigo: 'A2', alm: 202, producto: 'Dos' }, del203 = { codigo: 'A3', alm: '203', producto: 'Tres' };
  // Lo suyo: pasa, a su nombre.
  assert.strictEqual(plano(w.c.crearCiclicoDesdeConteosCierre(t7, [del101], 'admin', 'Prueba')).success, true);
  assert.deepStrictEqual(plano(vistos), [[[del101], '7', 'Prueba']]);
  // Con un almacén que no tiene: no se crea NINGUNO (ni el suyo), y se le dice cuál.
  const no = plano(w.c.crearCiclicoDesdeConteosCierre(t7, [del101, del202, del203], '7', 'Prueba'));
  assert.strictEqual(no.success, false);
  assert.strictEqual(no.msg, 'No tienes los almacenes 202, 203 entre los tuyos: ese conteo lo crea quien lo tenga.');
  assert.strictEqual(plano(w.c.crearCiclicoDesdeConteosCierre(t7, [del202], '7', 'Prueba')).msg, 'No tienes el almacén 202 entre los tuyos: ese conteo lo crea quien lo tenga.');
  assert.strictEqual(vistos.length, 1, 'el trabajo no se llamó');
  // El rol ADMIN los tiene todos.
  assert.strictEqual(plano(w.c.crearCiclicoDesdeConteosCierre(t1, [del101, del202, del203], '7', 'Prueba')).success, true);
  assert.deepStrictEqual(plano(vistos[1]), [[del101, del202, del203], '1', 'Prueba']);
  // Lo que no es una lista llega al trabajo tal cual: él contesta que no hay productos marcados.
  w.c.crearCiclicoDesdeConteosCierre(t7, null, '7', 'Prueba');
  assert.deepStrictEqual(plano(vistos[2]), [null, '7', 'Prueba']);
});

test('C7 · mandar a contar, de punta a punta: el conteo nace a nombre de quien tiene la sesión', () => {
  const w = wms();
  w.c.getDatosArticulosBatch_ = () => ({});            // el SIC no entra en esta prueba
  w.c.notificarCreacionTarea_ = () => {};
  const t7 = w.entrar('7');
  const r = plano(w.c.crearCiclicoDesdeConteosCierre(t7, [{ codigo: 'ZZ9', alm: '101', producto: 'Producto de prueba', umb: 'CAJAS' }], 'admin', 'Seguimiento de prueba'));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  const fila = w.gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[0] === r.tareas[0].id);
  assert.deepStrictEqual([String(fila[3]), String(fila[4]), String(fila[5]), String(fila[6])], ['Seguimiento de prueba', '101', 'Abierto', '7']);
});

test('C7 · las páginas llaman a las trece por el envoltorio, y los envíos automáticos llaman a los trabajos', () => {
  ['getTrazabilidadJerarquica', 'getDashboardCalidad', 'buscarProductosSQL', 'enviarKardexPDF', 'enviarReportePDF', 'enviarSeguimientoPDF', 'exportarTablaExcel',
    'exportarExcelSeguimientoInventario', 'exportarExcelSeguimientoDetalle', 'crearCiclicoDesdeConteosCierre'].forEach((n) => vaPorElEnvoltorio(n, 'JS_Monitor.html'));
  // Los tres Excel de lo retrofechado: la página arma el nombre y lo manda por el envoltorio.
  const monitor = fs.readFileSync(path.join(WMS, 'JS_Monitor.html'), 'utf8');
  ['exportarExcelDevolucionesRetro', 'exportarExcelMovRetro', 'exportarExcelNotasRetro'].forEach((n) => {
    assert.match(PAGINA, new RegExp('\\b' + n + ':\\s*1\\b'), n + ' está en la lista');
    assert.ok(monitor.indexOf("'" + n + "'") >= 0, 'la página arma el nombre ' + n);
  });
  assert.match(monitor, /const res = await runGoogleScript\(fn, currentReportData\);/);
  fs.readdirSync(WMS).filter((f) => f.endsWith('.html')).forEach((f) => {
    const texto = fs.readFileSync(path.join(WMS, f), 'utf8');
    MONITOR.forEach((n) => assert.ok(!new RegExp('google\\.script\\.run[^;]{0,400}\\.' + n + '\\(').test(texto), f + ' llama directo a ' + n));
  });
  const servidor = SERVIDOR.map((a) => fs.readFileSync(path.join(WMS, a), 'utf8')).join('\n');
  assert.match(servidor, /enviarSeguimientoPDF_\(payload, dests\.join\(','\)\);/, 'el envío automático del seguimiento llama al trabajo');
  assert.match(servidor, /resultadoABC = getDashboardCalidad_\(filtrosABC\);/, 'el reporte semanal del ABC llama al trabajo');
  MONITOR.forEach((n) => {
    const aLaPuerta = servidor.split('\n').filter((l) => new RegExp('(^|[^A-Za-z0-9_$.])' + n + '\\(').test(l) && !/^\s*(\/\/|\*)/.test(l) && !new RegExp('^function ' + n + '\\(').test(l));
    assert.deepStrictEqual(aLaPuerta, [], 'nadie en el servidor llama a la puerta de ' + n);
  });
});

// ── C8 · Lo común: las dos listas que la página pide al entrar (30/11/2026) ──────────────────────────────────────────

test('C8 · filtros y proveedores: sin sesión no contestan; con sesión dan lo de siempre; la página las pide al entrar, por el envoltorio', () => {
  const w = wms();
  w.c.getFiltrosDisponibles_ = (...a) => ({ que: 'filtros', datos: a });
  w.c.getProveedoresCache_ = (...a) => ({ que: 'proveedores', datos: a });
  sinSesionNoContesta(w, (t) => w.c.getFiltrosDisponibles(t));
  sinSesionNoContesta(w, (t) => w.c.getProveedoresCache(t));
  const t7 = w.entrar('7');
  assert.deepStrictEqual(plano(w.c.getFiltrosDisponibles(t7)), { que: 'filtros', datos: [] });
  assert.deepStrictEqual(plano(w.c.getProveedoresCache(t7)), { que: 'proveedores', datos: [] });
  // La página: dentro de initData (que corre al entrar), por el envoltorio y ya no directo.
  ['getFiltrosDisponibles', 'getProveedoresCache'].forEach((n) => vaPorElEnvoltorio(n, 'Global_JS.html'));
  const initData = /function initData\(\) \{[\s\S]*?\r?\n    \}\r?\n/.exec(PAGINA)[0];
  assert.match(initData, /runGoogleScript\('getProveedoresCache'\)/);
  assert.match(initData, /runGoogleScript\('getFiltrosDisponibles'\)/);
  // El servidor, por dentro, llama a los trabajos.
  const maestros = fs.readFileSync(path.join(WMS, 'Controller_Maestros.js'), 'utf8');
  assert.match(maestros, /const proveedores = getProveedoresCache_\(\);/);
});

// ── C10 · Las dos falsas alarmas (30/11/2026) ───────────────────────────────────────────────────────────────────────

test('C10 · formatMoney y _stripMoney del servidor son privadas; la página conserva su propio formatMoney', () => {
  const w = wms();
  ['formatMoney', '_stripMoney'].forEach((n) => {
    assert.strictEqual(typeof w.c[n], 'undefined', n + ' ya no existe para el navegador');
    assert.strictEqual(typeof w.c[n + '_'], 'function', n + '_ existe y es privada');
  });
  const servidor = SERVIDOR.map((a) => fs.readFileSync(path.join(WMS, a), 'utf8')).join('\n');
  assert.ok(!/(^|[^A-Za-z0-9_$])formatMoney([^A-Za-z0-9_$]|$)/m.test(servidor), 'en el servidor no queda el nombre viejo de formatMoney');
  assert.ok(!/(^|[^A-Za-z0-9_$])_stripMoney([^A-Za-z0-9_$]|$)/m.test(servidor), 'ni el de _stripMoney');
  assert.match(PAGINA, /const formatMoney = \(num\) =>/, 'el formatMoney del navegador sigue en su sitio');
  // Quitar los montos sigue funcionando por la puerta de los reportes.
  assert.match(servidor, /if \(!sesion\.moneda\) _stripMoney_\(res\);/);
  assert.strictEqual(w.c.formatMoney_(1234.5), '$1,234.50');
});
