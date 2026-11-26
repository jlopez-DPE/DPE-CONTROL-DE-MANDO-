// prueba_disparo.test.js — La prueba TEMPORAL del disparador con «_» final (Fase 0, tanda 1, cambio 8; 26/11/2026).
//
// Prueba_Disparo.js vive solo en el clon y solo mientras dure la prueba: cuando se borre, se borra este archivo con él.
// Aquí no se contesta la pregunta (eso solo lo sabe Apps Script de verdad): se cuida que la prueba no estorbe.
//   - ninguna de sus funciones es pública;
//   - crea UN disparador, una sola vez, y lo borra corra o no corra;
//   - nunca toca el disparador del cargador ni impide que el cargador cargue;
//   - sin el archivo de la prueba, el cargador queda exactamente como estaba.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');

const WMS = path.resolve(__dirname, '..', 'WMS - CLON');
const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'CorreoAcceso', 'EmpleadoSIC', 'Nivel'];
const T0 = Date.parse('2026-11-26T17:30:00Z');       // la 1:30 p. m. en Santo Domingo
const MIN = 60000;
const BASE = ['Config.js', 'Auth.js', 'Controller_Usuarios.js', 'Controller_Exportador.js', 'Controller_Mando.js'];

function wms(conPrueba) {
  const gas = crearGas({ archivos: conPrueba === false ? BASE : BASE.concat(['Prueba_Disparo.js']) });
  gas.hoja('WMS_Usuarios', [CABECERA, ['1', 'Admin Uno', 'clave-de-prueba-1', '101,102,202,203', 'ADMIN', true, 'conteo', '', '', '', '']]);
  gas.props.set('WS_URL_DPE', 'ws-dpe');
  gas.props.set('WS_URL_SIC', 'ws-opt');
  const w = { gas, ahora: T0 };
  gas.reloj = () => w.ahora;
  gas.ctx.__ahora = () => w.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  gas.ctx.CacheService.getScriptCache().put('wms_tok_t1', JSON.stringify({ id: '1', verMoneda: true, verIA: false, almacenes: [] }), 21600);
  const raiz = new gas.drive.Carpeta('WMS instantaneas', null);
  gas.props.set('EXPORT_FOLDER_ID', raiz.getId());
  raiz.createFolder('centro_mando');
  gas.ctx._mandoInstalarDisparador_();
  w.cargador = () => gas.disparadores.find((t) => t.fn === 'mandoCargarPublicacion');
  w.pasada = () => gas.ctx.mandoCargarPublicacion({ triggerUid: w.cargador().uid, authMode: gas.ctx.ScriptApp.AuthMode.FULL });
  w.prueba = () => JSON.parse(gas.props.get('F0_PRUEBA_DISPARO') || 'null');
  w.dePrueba = () => gas.disparadores.filter((t) => t.fn === 'f0PruebaObjetivo_');
  w.diagnostico = () => JSON.parse(JSON.stringify(gas.ctx.mandoAdmin('t1', 'estado'))).cargador;
  return w;
}

test('ninguna función de la prueba es pública: el navegador no puede llamar a ninguna', () => {
  const texto = fs.readFileSync(path.join(WMS, 'Prueba_Disparo.js'), 'utf8');
  const nombres = [...texto.matchAll(/^function\s+([A-Za-z0-9_$]+)\s*\(/gm)].map((m) => m[1]);
  assert.ok(nombres.length >= 5, 'se leyeron sus funciones');
  assert.deepStrictEqual(nombres.filter((n) => !/_$/.test(n)), [], 'todas terminan en «_»');
  assert.ok(nombres.includes('f0PruebaObjetivo_'), 'el objetivo del disparador es privado: esa es la pregunta');
});

test('la primera pasada del cargador crea UN disparador de una vez hacia la privada; las siguientes no crean otro', () => {
  const w = wms();
  assert.strictEqual(w.prueba(), null, 'antes de la primera pasada no hay nada');
  assert.strictEqual(w.diagnostico().prueba.fin, 'todavía no empieza');
  w.pasada();
  assert.deepStrictEqual(w.dePrueba().map((t) => t.despues_ms), [60000], 'uno solo, a un minuto');
  assert.deepStrictEqual([w.prueba().creado, w.prueba().fin, w.prueba().pedido_ms], ['sí', '', T0]);
  w.ahora = T0 + 5 * MIN; w.pasada();
  w.ahora = T0 + 10 * MIN; w.pasada();
  assert.strictEqual(w.dePrueba().length, 1, 'sigue habiendo uno solo');
  assert.strictEqual(w.diagnostico().prueba.fin, 'esperando');
  assert.strictEqual(w.gas.disparadores.length, 2, 'el del cargador y el de la prueba, nada más');
});

test('si el disparador llama a la privada: anota que corrió, cuánto tardó, y borra su disparador (el del cargador queda)', () => {
  const w = wms();
  w.pasada();
  w.ahora = T0 + 75 * 1000;
  w.gas.ctx.f0PruebaObjetivo_({ triggerUid: w.dePrueba()[0].uid, authMode: w.gas.ctx.ScriptApp.AuthMode.FULL });
  assert.deepStrictEqual(w.gas.disparadores.map((t) => t.fn), ['mandoCargarPublicacion'], 'solo queda el del cargador');
  const d = w.diagnostico().prueba;
  assert.deepStrictEqual([d.creado, d.fin, d.tardo_s, d.sobre, d.quitados], ['sí', 'corrió', 75, 'object:FULL', 1]);
  w.ahora = T0 + 30 * MIN; w.pasada();
  assert.strictEqual(w.diagnostico().prueba.fin, 'corrió', 'las pasadas de después no lo cambian');
  assert.strictEqual(w.dePrueba().length, 0, 'ni crean otro');
});

test('si no corre en 15 minutos, la pasada siguiente borra el disparador y lo anota', () => {
  const w = wms();
  w.pasada();
  w.ahora = T0 + 15 * MIN; w.pasada();
  assert.strictEqual(w.diagnostico().prueba.fin, 'esperando', 'a los 15 minutos justos todavía espera');
  w.ahora = T0 + 20 * MIN; w.pasada();
  const d = w.diagnostico().prueba;
  assert.deepStrictEqual([d.creado, d.fin, d.tardo_s, d.quitados], ['sí', 'no corrió en 15 minutos', null, 1]);
  assert.deepStrictEqual(w.gas.disparadores.map((t) => t.fn), ['mandoCargarPublicacion'], 'solo queda el del cargador');
  w.ahora = T0 + 40 * MIN; w.pasada();
  assert.strictEqual(w.dePrueba().length, 0, 'y no se vuelve a crear');
});

test('si el proyecto no deja crear disparadores, lo anota y el cargador sigue cargando', () => {
  const w = wms();
  const sobre = { triggerUid: w.cargador().uid, authMode: w.gas.ctx.ScriptApp.AuthMode.FULL };
  w.gas.sinPermisoDeDisparadores = true;
  const texto = w.gas.ctx.mandoCargarPublicacion(sobre);
  assert.strictEqual(typeof texto, 'string', 'el cargador contestó: la prueba no lo tumbó');
  assert.match(w.prueba().creado, /^NO: You do not have permission/);
  assert.strictEqual(w.prueba().fin, 'no se pudo crear');
  w.ahora = T0 + 30 * MIN;
  assert.strictEqual(typeof w.gas.ctx.mandoCargarPublicacion(sobre), 'string', 'y las pasadas de después tampoco');
  assert.strictEqual(w.prueba().fin, 'no se pudo crear', 'no lo vuelve a intentar');
});

test('el navegador no la arranca: sin el sobre de un disparador el cargador no corre, y la prueba tampoco', () => {
  const w = wms();
  for (const e of [undefined, null, {}, { triggerUid: 'inventado' }, { authMode: 'FULL' }]) assert.strictEqual(w.gas.ctx.mandoCargarPublicacion(e), null);
  assert.strictEqual(w.prueba(), null);
  assert.strictEqual(w.dePrueba().length, 0);
});

test('el resultado viaja con las cifras para el cotejo, y sin el archivo de la prueba todo queda como estaba', () => {
  const pagina = fs.readFileSync(path.join(WMS, 'JS_Mando.html'), 'utf8');
  assert.match(pagina, /falla: k\.falla, prueba: k\.prueba \}/, 'la página manda cargador.prueba con las cifras');
  const w = wms(false);
  assert.strictEqual(typeof w.pasada(), 'string', 'el cargador carga igual');
  assert.strictEqual(w.prueba(), null, 'no deja ninguna propiedad');
  assert.strictEqual(w.gas.disparadores.length, 1, 'ni ningún disparador');
  assert.ok(!('prueba' in w.diagnostico()), 'y el diagnóstico no trae el dato');
});
