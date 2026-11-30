// sesion.test.js — _sesion_: el único lector de la sesión (Fase 0, tanda 2, bloque A; 26/11/2026).
//
// Corre Auth.js de verdad con un Apps Script de mentira. Los usuarios son INVENTADOS aquí: nunca se carga la hoja real.
// Qué cuida:
//   - sin token, con basura o con un token que nadie abrió: no hay sesión;
//   - la sesión dice quién es con lo que la hoja dice HOY (rol, almacenes, pantallas, montos, nivel);
//   - se renueva con cada uso: vence a las 6 horas de NO usarla, no a las 6 de haber entrado;
//   - un usuario desactivado la pierde al instante, y su token deja de servir;
//   - el permiso de pantalla y el almacén se comprueban aquí; el rol ADMIN pasa los dos;
//   - nada de lo que se puede devolver al navegador trae la clave.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { crearGas } = require('./gas_falso');

const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'CorreoAcceso', 'EmpleadoSIC', 'Nivel'];
const T0 = Date.parse('2026-11-26T12:00:00Z');       // las 8:00 a. m. en Santo Domingo
const HORA = 3600000, MIN = 60000;
const VENCIDA = { message: 'Tu sesión venció. Vuelve a entrar.' }, SIN_PERMISO = { message: 'No tienes permiso para esto.' };
/** Lo que devuelve el servidor, como llegaría al navegador (los objetos del Apps Script de mentira son de otro mundo para assert). */
const plano = (x) => (x === null || x === undefined ? null : JSON.parse(JSON.stringify(x)));

function wms() {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js'] });
  const hoja = gas.hoja('WMS_Usuarios', [CABECERA,
    ['7', 'Encargado Uno', 'clave-de-prueba-7', '101,102', 'Almacen', true, 'recepcion,conteo', '', '', '', 3],
    ['ADM', 'Admin Dos', 'clave-de-prueba-adm', '101,102,202,203', 'ADMIN', true, '', '', '', '', ''],
    ['9', 'Inactivo Tres', 'clave-de-prueba-9', '101', 'ALMACEN', false, '', '', '', '', ''],
    ['12', 'Compras Cuatro', 'clave-de-prueba-12', 202, 'COMPRAS', true, 'logistica', '', '', '', 4],
    ['15', '', 'clave-de-prueba-15', 101102, 'ALMACEN', true, '', '', '', '', ''],
  ]);
  // Qué columnas de la hoja de usuarios se leen: [desde, hasta], como en las pruebas del manual.
  const leidas = [], rango = hoja.getRange.bind(hoja), todo = hoja.getDataRange.bind(hoja);
  hoja.getRange = (f, c, nf, nc) => { leidas.push([c, c + (nc || 1) - 1]); return rango(f, c, nf, nc); };
  hoja.getDataRange = () => { leidas.push([1, hoja.getLastColumn()]); return todo(); };
  const w = { gas, hoja, leidas, ahora: T0 };
  gas.reloj = () => w.ahora;
  gas.ctx.__ahora = () => w.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  const cache = gas.ctx.CacheService.getScriptCache();
  /** Abre una sesión como la deja el acceso al entrar (la clave no se prueba aquí). */
  w.abrir = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  w.guardada = (t) => JSON.parse(cache.get('wms_tok_' + t) || 'null');
  w.fila = (id) => hoja.v.find((r) => String(r[0]) === String(id));
  w.cruda = (t) => gas.ctx._sesionLeer_(t);          // con lo escondido (la hoja leída)
  w.leer = (t) => plano(gas.ctx._sesionLeer_(t));
  w.sesion = (...a) => plano(gas.ctx._sesion_(...a));
  return w;
}

test('sin token, con basura o con un token que nadie abrió, no hay sesión', () => {
  const w = wms();
  for (const t of [undefined, null, '', 0, {}, [], 'x', 'wms_tok_', w.gas.ctx.Utilities.getUuid(), 'a'.repeat(65)]) {
    assert.strictEqual(w.leer(t), null, 'sin sesión con ' + JSON.stringify(t));
    assert.throws(() => w.sesion(t), VENCIDA);
  }
  // Una sesión guardada sin usuario, o con un usuario que no está en la hoja, tampoco vale.
  const cache = w.gas.ctx.CacheService.getScriptCache();
  cache.put('wms_tok_sin-id', JSON.stringify({ verMoneda: true }), 21600);
  cache.put('wms_tok_fantasma', JSON.stringify({ id: '999' }), 21600);
  cache.put('wms_tok_rota', '{esto no es json', 21600);
  for (const t of ['sin-id', 'fantasma', 'rota']) assert.strictEqual(w.leer(t), null, t);
});

test('la sesión dice quién es con lo que la hoja dice hoy', () => {
  const w = wms();
  const s = w.leer(w.abrir('7'));
  assert.deepStrictEqual([s.id, s.nombre, s.rol, s.almacenes, s.vistas, s.moneda, s.ia, s.nivel],
    ['7', 'Encargado Uno', 'ALMACEN', ['101', '102'], ['recepcion', 'conteo'], false, false, 3]);
  const c = w.leer(w.abrir('12'));
  assert.deepStrictEqual([c.rol, c.almacenes, c.vistas, c.moneda, c.nivel], ['COMPRAS', ['202'], ['logistica'], true, 4], 'Compras ve montos; un almacén guardado como número');
  const sinNombre = w.leer(w.abrir('15'));
  assert.deepStrictEqual([sinNombre.nombre, sinNombre.almacenes, sinNombre.nivel], ['15', ['101', '102'], 0], 'sin nombre vale su usuario; 101102 son dos almacenes; sin nivel es 0');
  assert.deepStrictEqual(sinNombre.vistas, ['dashboard', 'recepcion', 'conteo', 'ciclico', 'logistica'], 'sin pantallas anotadas, las de siempre');
});

test('relee la hoja como mucho cada 30 segundos por persona: entre una lectura y otra vale lo que leyó', () => {
  const w = wms();
  const t = w.abrir('7');
  assert.strictEqual(w.leer(t).rol, 'ALMACEN');              // la primera llamada lee la hoja
  const lecturas = w.leidas.length;
  // Alguien cambia la hoja A MANO (no desde «Usuarios y roles»).
  w.fila('7')[4] = 'GERENCIA'; w.fila('7')[3] = '203'; w.fila('7')[6] = 'monitor';
  for (const seg of [0, 5, 29]) {
    w.ahora = T0 + seg * 1000;
    const s = w.leer(t);
    assert.deepStrictEqual([s.rol, s.almacenes, s.vistas, s.moneda], ['ALMACEN', ['101', '102'], ['recepcion', 'conteo'], false], 'a los ' + seg + ' s vale lo leído');
  }
  assert.strictEqual(w.leidas.length, lecturas, 'y en esas llamadas no se volvió a la hoja de usuarios');
  // Pasados los 30 segundos, manda la hoja otra vez.
  w.ahora = T0 + 30 * 1000;
  const d = w.leer(t);
  assert.deepStrictEqual([d.rol, d.almacenes, d.vistas, d.moneda], ['GERENCIA', ['203'], ['monitor'], true], 'a los 30 s vale el cambio');
  assert.ok(w.leidas.length > lecturas, 'esa vez sí leyó la hoja');
  const g = w.guardada(t);
  assert.deepStrictEqual([g.id, g.verMoneda, g.verIA, g.almacenes, g.t, g.u.rol, g.u.token], ['7', true, true, ['203'], T0 + 30 * 1000, 'GERENCIA', undefined],
    'la sesión guardada queda al día, con su llave y su «id» de siempre, lo que se sabe de la persona y cuándo se leyó; sin el token dentro');
  assert.ok(!/clave-de-prueba/.test(JSON.stringify(g)), 'y sin ninguna clave');
});

test('guardar en «Usuarios y roles» vale al instante: todas las sesiones releen en su llamada siguiente', () => {
  const w = wms();
  const t = w.abrir('7'), otro = w.abrir('12');
  w.leer(t); w.leer(otro);
  const lecturas = w.leidas.length;
  w.fila('7')[4] = 'GERENCIA';
  w.ahora = T0 + 2000;
  assert.strictEqual(w.leer(t).rol, 'ALMACEN', 'sin el sello, todavía vale lo leído');
  w.gas.ctx._sesionInvalidar_();                              // lo que hace «Usuarios y roles» al guardar
  assert.strictEqual(w.leer(t).rol, 'GERENCIA', 'a quien le cambiaron algo le vale ya');
  assert.strictEqual(w.leer(otro).rol, 'COMPRAS', 'los demás releen una vez, y siguen igual');
  const despues = w.leidas.length;
  assert.ok(despues > lecturas);
  w.leer(t); w.leer(otro);
  assert.strictEqual(w.leidas.length, despues, 'y ya no vuelven a la hoja hasta los 30 segundos');
  // Otro guardado, otro sello: se relee otra vez.
  w.gas.ctx._sesionInvalidar_();
  w.leer(t);
  assert.ok(w.leidas.length > despues);
});

test('se renueva con cada uso: vence a las 6 horas de no usarla, no a las 6 de haber entrado', () => {
  const w = wms();
  const t = w.abrir('7');
  w.ahora = T0 + 5 * HORA;
  assert.ok(w.leer(t), 'a las 5 horas de entrar, viva');
  w.ahora = T0 + 10 * HORA;
  assert.ok(w.leer(t), 'a las 10 horas de entrar (5 desde el último uso), sigue viva');
  w.ahora = T0 + 16 * HORA - MIN;
  assert.ok(w.leer(t), 'un minuto antes de cumplir 6 horas sin uso, viva');
  w.ahora = T0 + 22 * HORA;
  assert.strictEqual(w.leer(t), null, 'a las 6 horas sin uso, vencida');
  assert.throws(() => w.sesion(t), VENCIDA);
  // Sin usarla, vence a las 6 horas de haber entrado, como antes.
  const quieta = w.abrir('ADM');
  w.ahora += 6 * HORA + MIN;
  assert.strictEqual(w.leer(quieta), null);
});

test('al releer, quien está inactivo o ya no existe pierde su sesión (se borra)', () => {
  const w = wms();
  const t = w.abrir('7');
  assert.ok(w.leer(t));
  // Lo desactivan a mano en la hoja: dentro de los 30 segundos todavía vale lo leído; al releer, se acabó.
  w.fila('7')[5] = false;
  w.ahora = T0 + 29 * 1000;
  assert.strictEqual(w.leer(t).id, '7', 'a los 29 s, con lo leído');
  w.ahora = T0 + 31 * 1000;
  assert.strictEqual(w.leer(t), null, 'al releer: sin sesión');
  assert.throws(() => w.sesion(t), VENCIDA);
  assert.strictEqual(w.guardada(t), null, 'y la sesión guardada se borró');
  w.fila('7')[5] = true;
  assert.strictEqual(w.leer(t), null, 'aunque lo reactiven, tiene que volver a entrar');
  // Desde «Usuarios y roles» (con el sello) es al instante.
  const adm = w.abrir('ADM');
  assert.ok(w.leer(adm));
  w.fila('ADM')[5] = false;
  w.gas.ctx._sesionInvalidar_();
  assert.strictEqual(w.leer(adm), null, 'desactivado desde «Usuarios y roles»: en la llamada siguiente');
  assert.strictEqual(w.guardada(adm), null);
  w.fila('ADM')[5] = true;
  // Quien ya no existe en la hoja.
  const c = w.abrir('12');
  assert.ok(w.leer(c));
  w.hoja.v.splice(w.hoja.v.findIndex((r) => String(r[0]) === '12'), 1);
  w.ahora += 31 * 1000;
  assert.strictEqual(w.leer(c), null);
  assert.strictEqual(w.guardada(c), null, 'su sesión también se borra');
  // Un usuario inactivo no tiene sesión aunque alguien le guarde una; y «inactivo» se escribe de varias maneras.
  assert.strictEqual(w.leer(w.abrir('9')), null);
  for (const inactivo of ['NO', 'FALSE', 0, '', 'inactivo']) {
    const otra = w.abrir('ADM');
    w.fila('ADM')[5] = inactivo;
    assert.strictEqual(w.leer(otra), null, 'inactivo escrito como ' + JSON.stringify(inactivo));
    w.fila('ADM')[5] = true;
  }
});

test('si la hoja se lee mal, nada cambia: se sigue con lo que se sabía, y nadie pierde la sesión', () => {
  const w = wms();
  const t = w.abrir('7');
  assert.strictEqual(w.leer(t).id, '7');
  const antes = JSON.stringify(w.guardada(t));
  // La hoja no se deja leer justo cuando toca releer.
  const leer = w.hoja.getRange;
  w.hoja.getRange = () => { throw new Error('Servicio no disponible: Hojas de cálculo'); };
  w.ahora = T0 + 40 * 1000;
  assert.deepStrictEqual([w.leer(t).id, w.leer(t).rol], ['7', 'ALMACEN'], 'se sigue con lo que se sabía de la persona');
  assert.strictEqual(JSON.stringify(w.guardada(t)), antes, 'y la sesión guardada no se toca: en la llamada siguiente se vuelve a intentar');
  w.hoja.getRange = leer;
  assert.strictEqual(w.leer(t).id, '7');
  assert.strictEqual(w.guardada(t).t, T0 + 40 * 1000, 'en cuanto la hoja se deja leer, se relee');
  // La hoja llega vacía un instante (un mal rato de Sheets): eso es una mala lectura, no «el usuario ya no existe».
  const filas = w.hoja.v.splice(1);
  w.ahora += 40 * 1000;
  assert.strictEqual(w.leer(t).id, '7', 'sin ningún usuario a la vista no se saca a nadie');
  assert.ok(w.guardada(t), 'ni se borra su sesión');
  w.hoja.v.push(...filas);
  assert.strictEqual(w.leer(t).id, '7');
  // Si de la persona no se sabía nada (una sesión recién guardada, sin leer) y la hoja no se deja leer, sale ESE error:
  // no se le dice que su sesión venció.
  const nueva = w.abrir('ADM');
  w.hoja.getRange = () => { throw new Error('Servicio no disponible: Hojas de cálculo'); };
  assert.throws(() => w.leer(nueva), { message: 'Servicio no disponible: Hojas de cálculo' });
  w.hoja.getRange = leer;
  assert.strictEqual(w.leer(nueva).id, 'ADM');
});

test('la sesión vive 6 horas desde el último uso, con 30 segundos de menos como mucho', () => {
  const w = wms();
  const t = w.abrir('7');
  assert.ok(w.leer(t));                                       // lee la hoja y renueva
  w.ahora = T0 + 10 * 1000;
  assert.ok(w.leer(t));                                       // con lo leído: no renueva
  w.ahora = T0 + 6 * HORA - 1000;
  assert.ok(w.leer(t), 'un segundo antes de las 6 horas de la última lectura, viva (y esa llamada la renueva)');
  w.ahora = T0 + 12 * HORA - 2000;
  assert.ok(w.leer(t), 'renovada: 6 horas más');
  w.ahora = T0 + 18 * HORA + 5000;
  assert.strictEqual(w.leer(t), null, 'pasadas 6 horas sin uso, vencida');
});

test('_sesion_: el permiso de pantalla y el almacén se comprueban aquí; ADMIN pasa los dos', () => {
  const w = wms();
  const t = w.abrir('7');
  assert.strictEqual(w.sesion(t).id, '7', 'sin pedir permiso, basta la sesión viva');
  assert.strictEqual(w.sesion(t, 'recepcion').id, '7');
  assert.strictEqual(w.sesion(t, 'Recepcion ', '101').id, '7', 'la pantalla, sin importar mayúsculas ni espacios');
  assert.strictEqual(w.sesion(t, '', 102).id, '7', 'el almacén puede venir como número');
  assert.throws(() => w.sesion(t, 'logistica'), SIN_PERMISO, 'una pantalla que no tiene');
  assert.throws(() => w.sesion(t, 'recepcion', '203'), SIN_PERMISO, 'un almacén que no es suyo');
  assert.throws(() => w.sesion(t, '', '203'), SIN_PERMISO);
  const adm = w.abrir('ADM');
  assert.strictEqual(w.sesion(adm, 'logistica', '999').id, 'ADM', 'ADMIN pasa');
  assert.throws(() => w.sesion('nada', 'recepcion', '101'), VENCIDA, 'sin sesión, lo primero que se dice es que venció');
});

test('la sesión nunca lee la columna de la clave, y nada de lo que devuelve la trae', () => {
  const w = wms();
  const t = w.abrir('7');
  w.leidas.length = 0;
  const s = w.cruda(t);
  w.sesion(t, 'recepcion', '101');
  w.gas.ctx.accesoVerificarSesion(t);
  assert.ok(w.leidas.length > 0, 'se leyó la hoja de usuarios');
  assert.ok(w.leidas.every(([desde, hasta]) => hasta < 3 || desde > 3), 'columnas leídas: ' + JSON.stringify(w.leidas));
  assert.ok(!/clave-de-prueba/.test(JSON.stringify(s)), 'la sesión, como viajaría, no trae ninguna clave');
  assert.deepStrictEqual(Object.keys(s).sort(), ['almacenes', 'ia', 'id', 'moneda', 'nivel', 'nombre', 'rol', 'token', 'usuario', 'vistas']);
  assert.ok(!/clave-de-prueba/.test(JSON.stringify(s.usuario)), 'ni el usuario que recibe el navegador');
});

test('accesoVerificarSesion sigue contestando igual', () => {
  const w = wms();
  const t = w.abrir('7');
  const r = JSON.parse(JSON.stringify(w.gas.ctx.accesoVerificarSesion(t)));
  assert.strictEqual(r.success, true);
  assert.deepStrictEqual([r.user.id, r.user.name, r.user.rol, r.user.token], ['7', 'Encargado Uno', 'Almacen', t]);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(w.gas.ctx.accesoVerificarSesion('no-es-un-token'))), { success: false });
});

test('para medir: la sesión dice cuánto tardó cada paso si se lo piden, y sin pedirlo hace lo mismo', () => {
  const w = wms();
  const t = w.abrir('7');
  const pasos = {};
  const con = plano(w.gas.ctx._sesionLeer_(t, pasos)), sin = w.leer(t);
  assert.deepStrictEqual(con, sin, 'la sesión es la misma, se mida o no');
  assert.deepStrictEqual(Object.keys(pasos), ['cache', 'abrir', 'medidas', 'leer', 'usuario', 'renovar'], 'cuando lee la hoja: los seis pasos, en su orden');
  assert.ok(Object.values(pasos).every((n) => Number.isInteger(n) && n >= 0), JSON.stringify(pasos));
  // Por la puerta también. Dentro de los 30 segundos no vuelve a la hoja: solo el primer paso.
  const p2 = {};
  assert.strictEqual(plano(w.gas.ctx._sesion_(t, '', undefined, p2)).id, '7');
  assert.deepStrictEqual(Object.keys(p2), ['cache'], 'con lo leído hace poco, solo se lee la sesión guardada');
  // Y pasados los 30 segundos, otra vez los seis.
  w.ahora = T0 + 31 * 1000;
  const p4 = {};
  w.gas.ctx._sesionLeer_(t, p4);
  assert.strictEqual(Object.keys(p4).length, 6);
  const p3 = {};
  assert.strictEqual(w.gas.ctx._sesionLeer_('no-existe', p3), null);
  assert.deepStrictEqual(Object.keys(p3), ['cache']);
});

test('la dirección del WMS para recargarlo entero: la propiedad WMS_URL si está, si no la de Apps Script, y nada que no sea una dirección', () => {
  const w = wms();
  const url = () => w.gas.ctx._accesoUrl_();
  assert.strictEqual(url(), '', 'sin propiedad y sin servicio a mano: no se sabe, y la pantalla se limpia en su sitio');
  w.gas.ctx.ScriptApp = Object.assign({}, w.gas.ctx.ScriptApp, { getService: () => ({ getUrl: () => 'https://script.google.com/macros/s/de-apps-script/exec' }) });
  assert.strictEqual(url(), 'https://script.google.com/macros/s/de-apps-script/exec');
  w.gas.props.set('WMS_URL', ' https://script.google.com/a/macros/ejemplo.test/s/puesta-a-mano/exec ');
  assert.strictEqual(url(), 'https://script.google.com/a/macros/ejemplo.test/s/puesta-a-mano/exec', 'manda la que alguien puso');
  for (const mala of ['javascript:alert(1)', 'http://script.google.com/x', 'https://otro.sitio.test/exec', 'https://script.google.com/x" onclick="y', 'no']) {
    w.gas.props.set('WMS_URL', mala);
    assert.strictEqual(url(), 'https://script.google.com/macros/s/de-apps-script/exec', 'una propiedad que no es una dirección del WMS no se usa: ' + mala);
  }
  w.gas.ctx.ScriptApp = Object.assign({}, w.gas.ctx.ScriptApp, { getService: () => ({ getUrl: () => null }) });
  assert.strictEqual(url(), '');
});
