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
  // No se confía en lo que quedó guardado al entrar: manda la hoja.
  const t = w.abrir('7');
  w.fila('7')[4] = 'GERENCIA'; w.fila('7')[3] = '203'; w.fila('7')[6] = 'monitor';
  const d = w.leer(t);
  assert.deepStrictEqual([d.rol, d.almacenes, d.vistas, d.moneda], ['GERENCIA', ['203'], ['monitor'], true], 'el cambio vale desde la llamada siguiente');
  assert.deepStrictEqual(w.guardada(t), { id: '7', verMoneda: true, verIA: true, almacenes: ['203'] }, 'y la sesión guardada queda al día, con su llave y su «id» de siempre');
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

test('un usuario desactivado pierde la sesión al instante; si la hoja se lee mal un momento, nadie queda fuera', () => {
  const w = wms();
  const t = w.abrir('7');
  assert.ok(w.leer(t));
  w.fila('7')[5] = false;
  assert.strictEqual(w.leer(t), null, 'desactivado: sin sesión, en cada llamada');
  assert.throws(() => w.sesion(t), VENCIDA);
  assert.ok(w.guardada(t), 'lo guardado no se borra: si fue un error y lo reactivan, sigue trabajando sin volver a entrar');
  w.fila('7')[5] = true;
  assert.strictEqual(w.leer(t).id, '7');
  // La hoja de usuarios vacía un instante (un mal rato de Sheets): esa llamada no pasa, pero la sesión no se pierde.
  const filas = w.hoja.v.splice(1);
  assert.strictEqual(w.leer(t), null, 'sin usuarios a la vista, esa llamada no pasa');
  w.hoja.v.push(...filas);
  assert.strictEqual(w.leer(t).id, '7', 'y a la siguiente, sigue dentro');
  // Si la hoja no se deja leer, sale ESE error: no se le dice a la persona que su sesión venció.
  const leer = w.hoja.getRange;
  w.hoja.getRange = () => { throw new Error('Servicio no disponible: Hojas de cálculo'); };
  assert.throws(() => w.leer(t), { message: 'Servicio no disponible: Hojas de cálculo' });
  w.hoja.getRange = leer;
  assert.strictEqual(w.leer(t).id, '7');
  assert.strictEqual(w.leer(w.abrir('9')), null, 'un usuario inactivo no tiene sesión aunque alguien le guarde una');
  for (const inactivo of ['NO', 'FALSE', 0, '', 'inactivo']) {
    const otra = w.abrir('ADM');
    w.fila('ADM')[5] = inactivo;
    assert.strictEqual(w.leer(otra), null, 'inactivo escrito como ' + JSON.stringify(inactivo));
    w.fila('ADM')[5] = true;
  }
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
  assert.deepStrictEqual(Object.keys(pasos), ['cache', 'abrir', 'medidas', 'leer', 'usuario', 'renovar'], 'los seis pasos, en su orden');
  assert.ok(Object.values(pasos).every((n) => Number.isInteger(n) && n >= 0), JSON.stringify(pasos));
  // Por la puerta también; y una sesión que no existe deja anotado solo el primer paso.
  const p2 = {};
  assert.strictEqual(plano(w.gas.ctx._sesion_(t, '', undefined, p2)).id, '7');
  assert.strictEqual(Object.keys(p2).length, 6);
  const p3 = {};
  assert.strictEqual(w.gas.ctx._sesionLeer_('no-existe', p3), null);
  assert.deepStrictEqual(Object.keys(p3), ['cache']);
});
