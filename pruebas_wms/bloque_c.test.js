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
