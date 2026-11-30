// usuarios.test.js — La pestaña «Usuarios y roles» en el servidor (Controller_Usuarios.js), 23/11/2026.
//
// Corre Auth.js y Controller_Usuarios.js de verdad con un Apps Script de mentira. La hoja de usuarios es INVENTADA aquí:
// nunca se carga la hoja real ni una clave real.
//
// Qué cuidan:
//   - solo los usuarios de ADMIN_USUARIOS (1 y 2 si no existe), activos y ADMIN, usan la pestaña; se revisa en el servidor;
//   - ninguna respuesta ni la bitácora llevan una clave, su huella, su sal ni un código;
//   - guardar escribe solo las celdas que cambian, deja su renglón en la bitácora y no pisa un cambio ajeno;
//   - nadie se deja fuera: ni quitarse ADMIN, ni desactivarse, ni dejar el WMS sin ADMIN activo;
//   - usuario nuevo sin clave; pedir clave nueva (y que la persona la cree con el código); quitar el bloqueo; desactivar.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const { crearGas } = require('./gas_falso');

const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion',
  'CorreoAcceso', 'EmpleadoSIC', 'ClaveSalV1', 'ClaveHashV1', 'CodigoHash', 'CodigoExpira', 'CodigoIntentos', 'BloqueoHasta'];
const T0 = Date.parse('2026-11-23T20:00:00Z');
const MIN = 60000;
const igual = (real, esperado, mensaje) => assert.deepStrictEqual(JSON.parse(JSON.stringify(real === undefined ? null : real)), esperado, mensaje);
const TODAS = 'dashboard, conteo, recepcion, ciclico, monitor, logistica';

function wms(props) {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Controller_Usuarios.js'] });
  const hoja = gas.hoja('WMS_Usuarios', [
    CABECERA,
    ['1', 'Admin Uno', 'Uno-texto-2026', '101,102,202,203', 'ADMIN', true, TODAS, 'uno@prueba.test'],
    ['2', 'Admin Dos', 'Dos-texto-2026', '101,102,202,203', 'ADMIN', true, TODAS, 'dos@prueba.test'],
    ['5', 'Otro Admin', 'Cinco-2026x', '101', 'ADMIN', true, TODAS, 'cinco@prueba.test'],
    ['15', 'Almacen Pegado', 'Quince-2026x', 101102, 'ALMACEN', true, 'conteo, recepcion, compras', 'compartido@prueba.test'],
    ['16', 'Almacen Bloqueado', 'Dieciseis-26x', '202', 'ALMACEN', true, 'conteo', 'compartido@prueba.test'],
    ['2034', 'Ya Inactivo', 'Inactivo-26x', '203', 'ALMACEN', false, 'conteo', 'inactivo@prueba.test'],
    ['21', 'Compras Sin Correo', 'Compras-26x', '101,102', 'COMPRAS', true, 'monitor, logistica', ''],
  ]);
  gas.props.set('WS_URL_DPE', 'ws-dpe');
  gas.props.set('WS_URL_SIC', 'ws-opt');
  Object.entries(props || {}).forEach(([k, v]) => gas.props.set(k, v));
  const w = { gas, hoja, ahora: T0 };
  gas.reloj = () => w.ahora;
  gas.ctx.__ahora = () => w.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  const cache = gas.ctx.CacheService.getScriptCache();
  for (const id of ['1', '2', '5', '15']) cache.put('wms_tok_t' + id, JSON.stringify({ id, verMoneda: true, almacenes: [] }), 21600);
  w.col = (n) => hoja.v[0].indexOf(n);
  w.fila = (id) => hoja.v.findIndex((r, i) => i > 0 && String(r[0]) === String(id));
  w.celda = (id, n) => { const c = w.col(n); const v = c < 0 ? '' : hoja.v[w.fila(id)][c]; return v === undefined ? '' : v; };
  w.poner = (id, n, v) => { hoja.v[w.fila(id)][w.col(n)] = v; };
  w.c = (nombre, ...args) => gas.ctx[nombre](...args);
  w.inicio = (tok) => w.c('usuariosAdmInicio', tok || 't2');
  w.u = (id, tok) => w.inicio(tok).usuarios.find((u) => u.id === String(id));
  w.cambios = () => { const h = gas.hojas.get('WMS_Usuarios_Cambios'); return h ? h.v.slice(1).map((r) => r.map(String)) : []; };
  w.todoElLibro = () => JSON.stringify([...gas.hojas.values()].map((h) => h.v));
  // Una clave con huella para el usuario 1: entra una vez con su clave en texto (Auth.js guarda la huella).
  w.entrar = (u, p) => gas.ctx.verificarCredenciales(u, p);
  return w;
}
const guardar = (w, datos, tok) => w.c('usuariosAdmGuardar', tok || 't2', JSON.parse(JSON.stringify(datos)));
const accion = (w, id, que, tok) => w.c('usuariosAdmAccion', tok || 't2', id, que);
function datosDe(u) {
  return { id: u.id, nombre: u.nombre, correoAcceso: u.correoAcceso, rol: u.rol, almacenes: u.almacenes.slice(), pantallas: u.pantallas.slice(),
           montos: u.montos, ia: u.ia, version: u.version };
}

// ── Quién entra ─────────────────────────────────────────────────────────────

test('solo los usuarios 1 y 2 usan la pestaña; otro ADMIN, el almacén y una sesión vencida, no', () => {
  const w = wms();
  assert.strictEqual(w.c('usuariosAdmPuedo', 't1'), true);
  assert.strictEqual(w.c('usuariosAdmPuedo', 't2'), true);
  assert.strictEqual(w.c('usuariosAdmPuedo', 't5'), false, 'otro ADMIN no');
  assert.strictEqual(w.c('usuariosAdmPuedo', 't15'), false);
  assert.strictEqual(w.c('usuariosAdmPuedo', 'nada'), false);
  assert.strictEqual(w.c('usuariosAdmPuedo', ''), false);
  for (const tok of ['t5', 't15', 'nada']) {
    assert.strictEqual(w.inicio(tok).ok, false);
    assert.strictEqual(guardar(w, { id: '15', nombre: 'X', rol: 'ADMIN', almacenes: ['101'] }, tok).ok, false);
    assert.strictEqual(accion(w, '16', 'desbloquear', tok).ok, false);
    assert.strictEqual(w.c('usuariosAdmHistorial', tok, '15').ok, false);
  }
  assert.strictEqual(w.celda('15', 'Rol'), 'ALMACEN', 'nada cambió');
});

test('la lista sale de la propiedad ADMIN_USUARIOS, y además hay que estar activo y ser ADMIN', () => {
  let w = wms({ ADMIN_USUARIOS: '2' });
  assert.strictEqual(w.c('usuariosAdmPuedo', 't1'), false);
  assert.strictEqual(w.c('usuariosAdmPuedo', 't2'), true);
  w = wms({ ADMIN_USUARIOS: '1, 2, 15' });
  assert.strictEqual(w.c('usuariosAdmPuedo', 't15'), false, 'el 15 está en la lista pero no es ADMIN');
  w = wms();
  w.poner('1', 'Activo', false);
  assert.strictEqual(w.c('usuariosAdmPuedo', 't1'), false, 'inactivo, no');
});

test('ninguna respuesta lleva claves, huellas, sales ni códigos', () => {
  const w = wms({ ACCESO_CODIGO_ACTIVO: 'SI' });
  assert.ok(w.entrar('1', 'Uno-texto-2026').success);              // el 1 queda con huella
  const huella = String(w.celda('1', 'ClaveHashV1')), sal = String(w.celda('1', 'ClaveSalV1'));
  assert.ok(huella && sal);
  const r = w.inicio();
  const texto = JSON.stringify(r);
  for (const secreto of ['Uno-texto-2026', 'Dos-texto-2026', 'Quince-2026x', huella, sal]) assert.ok(!texto.includes(secreto), 'no sale ' + secreto.slice(0, 4) + '…');
  assert.ok(!/Clave(Sal|Hash)|Codigo|Password/i.test(Object.keys(r.usuarios[0]).join(',')));
  assert.strictEqual(w.u('1').clave, 'huella');
  assert.strictEqual(w.u('2').clave, 'texto');
});

test('lo que muestra: almacenes pegados, pantallas que no existen, bloqueo, correo compartido y quién soy', () => {
  const w = wms();
  w.poner('16', 'BloqueoHasta', new Date(T0 + 30 * MIN).toISOString());
  const r = w.inicio('t2');
  assert.strictEqual(r.ok, true);
  assert.strictEqual(r.yo, '2');
  igual(r.roles.map((x) => x.id), ['ADMIN', 'COMPRAS', 'ALMACEN', 'GERENCIA', 'FINANZAS']);
  igual(r.almacenes.map((a) => a.id), ['101', '102', '202', '203', '301']);
  const u15 = w.u('15');
  igual(u15.almacenes, ['101', '102'], 'el 101102 que Sheets guardó como número');
  igual(u15.pantallas, ['conteo', 'recepcion']);
  igual(u15.pantallasRaras, ['compras']);
  assert.strictEqual(u15.correoCompartido, 2);
  assert.strictEqual(u15.veMontos, false);
  assert.ok(w.u('16').bloqueadoHasta);
  assert.strictEqual(w.u('15').bloqueadoHasta, '');
  assert.strictEqual(w.u('2').soyYo, true);
  assert.strictEqual(w.u('1').soyYo, false);
  assert.strictEqual(w.u('2034').activo, false);
  assert.strictEqual(w.u('1').adminUsuarios, true);
  assert.strictEqual(w.u('5').adminUsuarios, false);
});

// ── Guardar ─────────────────────────────────────────────────────────────────

test('guardar cambia solo lo que cambió, lo anota y arregla el almacén pegado y la pantalla que no existe', () => {
  const w = wms();
  const d = datosDe(w.u('15'));
  d.rol = 'COMPRAS';
  d.pantallas = ['dashboard', 'monitor', 'logistica'];
  d.montos = 'no';
  const antesNombre = w.celda('15', 'NombreCompleto');
  const r = guardar(w, d);
  assert.strictEqual(r.ok, true, r.error);
  assert.strictEqual(w.celda('15', 'Rol'), 'COMPRAS');
  assert.strictEqual(w.celda('15', 'PermisosVista'), 'dashboard, monitor, logistica');
  assert.strictEqual(w.celda('15', 'Almacenes'), '101,102', 'queda en texto con coma');
  assert.strictEqual(w.celda('15', 'VerMoneda'), 'NO', 'la columna nace al usar «No»');
  assert.strictEqual(w.celda('15', 'NombreCompleto'), antesNombre);
  assert.strictEqual(r.usuario.veMontos, false, 'COMPRAS con «No»: sin montos');
  igual(r.cambios.map((c) => c.que), ['Rol', 'Almacenes', 'Pantallas', 'Ve montos']);
  const bit = w.cambios();
  assert.strictEqual(bit.length, 4);
  igual(bit[0].slice(1), ['2', '15', 'Rol', 'ALMACEN', 'COMPRAS']);
  igual(bit[2].slice(3), ['Pantallas', 'conteo, recepcion, compras', 'dashboard, monitor, logistica']);
  assert.match(bit[0][0], /^2026-11-23 \d\d:\d\d:\d\d$/);
  assert.strictEqual(w.col('VerIA'), -1, 'VerIA no hacía falta: no se agrega');
});

test('sin cambios no escribe nada; con datos malos, tampoco', () => {
  const w = wms();
  const d = datosDe(w.u('16'));
  const r = guardar(w, d);
  assert.strictEqual(r.ok, true);
  assert.strictEqual(r.cambios.length, 0);
  assert.strictEqual(w.cambios().length, 0);
  for (const [cambio, msg] of [[{ rol: 'JEFE' }, /cinco roles/], [{ almacenes: [] }, /al menos un almacén/], [{ almacenes: ['999'] }, /no existe/],
    [{ nombre: '  ' }, /nombre/], [{ nombre: '=HYPERLINK("x")' }, /no puede empezar/], [{ correoAcceso: 'sin-arroba' }, /correo/]]) {
    const r2 = guardar(w, Object.assign({}, d, cambio));
    assert.strictEqual(r2.ok, false);
    assert.match(r2.error, msg);
  }
  assert.strictEqual(w.cambios().length, 0);
});

test('si otro cambió el usuario mientras lo tenías abierto, no se guarda', () => {
  const w = wms();
  const d = datosDe(w.u('16'));
  w.poner('16', 'Rol', 'COMPRAS');                                  // alguien lo cambió en la hoja
  d.almacenes = ['202', '203'];
  const r = guardar(w, d);
  assert.strictEqual(r.ok, false);
  assert.match(r.error, /cambió este usuario/);
  assert.strictEqual(w.celda('16', 'Almacenes'), 202);
});

test('nadie se deja fuera a sí mismo: ni quitarse ADMIN, ni desactivarse, ni anularse la clave', () => {
  const w = wms({ ACCESO_CODIGO_ACTIVO: 'SI' });
  const yo = datosDe(w.u('2'));
  yo.rol = 'ALMACEN';
  assert.match(guardar(w, yo).error, /a ti mismo/);
  assert.match(accion(w, '2', 'desactivar').error, /a ti mismo/);
  assert.match(accion(w, '2', 'pedir_clave').error, /propia clave/);
  assert.strictEqual(w.celda('2', 'Rol'), 'ADMIN');
  assert.strictEqual(w.celda('2', 'Activo'), true);
  assert.strictEqual(w.cambios().length, 0);
});

test('respaldo: la cuenta de ADMIN activos que impide dejar el WMS sin ninguno', () => {
  const w = wms();
  assert.strictEqual(w.gas.correr('_usuAdminsActivos_(_accesoLibro_())'), 3);
  assert.strictEqual(accion(w, '5', 'desactivar').ok, true);
  assert.strictEqual(accion(w, '1', 'desactivar').ok, true);
  assert.strictEqual(w.gas.correr('_usuAdminsActivos_(_accesoLibro_())'), 1, 'queda solo quien desactiva');
});

test('usuario nuevo: número sin repetir, sin clave en texto y que no entra hasta crear su clave', () => {
  const w = wms({ ACCESO_CODIGO_ACTIVO: 'SI' });
  const base = { nuevo: true, nombre: 'Persona Nueva', rol: 'ALMACEN', almacenes: ['203'], pantallas: ['conteo', 'recepcion'], montos: 'rol', ia: 'rol', correoAcceso: 'Nueva@Prueba.test' };
  assert.match(guardar(w, Object.assign({}, base, { id: '15' })).error, /Ya hay un usuario/);
  assert.match(guardar(w, Object.assign({}, base, { id: 'con espacio' })).error, /sin espacios/);
  const r = guardar(w, Object.assign({}, base, { id: '3001' }));
  assert.strictEqual(r.ok, true, r.error);
  assert.strictEqual(r.usuario.id, '3001');
  assert.strictEqual(r.usuario.clave, 'nada');
  assert.strictEqual(r.usuario.activo, true);
  assert.strictEqual(w.celda('3001', 'CorreoAcceso'), 'nueva@prueba.test');
  assert.match(String(w.celda('3001', 'Password')), /^sin-texto-/);
  assert.strictEqual(w.celda('3001', 'Almacenes'), '203', 'en texto');
  assert.strictEqual(w.entrar('3001', '').success, false);
  assert.strictEqual(w.entrar('3001', String(w.celda('3001', 'Password'))).success, false, 'el relleno al azar no sirve de clave');
  igual(w.cambios()[0].slice(1, 4), ['2', '3001', 'Usuario nuevo']);
  assert.match(guardar(w, Object.assign({}, base, { id: '3002' })).error, /ya es del usuario 3001/, 'un correo de acceso es de una sola fila');
});

// ── Acceso ──────────────────────────────────────────────────────────────────

test('quitar el bloqueo deja volver a intentar', () => {
  const w = wms();
  for (let i = 0; i < 7; i++) w.entrar('16', 'mala-' + i);
  assert.match(w.entrar('16', 'Dieciseis-26x').msg, /Demasiados intentos/);
  assert.ok(w.u('16').bloqueadoHasta);
  const r = accion(w, '16', 'desbloquear');
  assert.strictEqual(r.ok, true);
  assert.strictEqual(r.usuario.bloqueadoHasta, '');
  assert.strictEqual(w.entrar('16', 'Dieciseis-26x').success, true);
  igual(w.cambios()[0].slice(3, 4), ['Bloqueo']);
});

test('pedir clave nueva: la vieja deja de servir y la persona crea otra con el código, escribiendo su número', () => {
  const w = wms({ ACCESO_CODIGO_ACTIVO: 'SI' });
  assert.ok(w.entrar('1', 'Uno-texto-2026').success);              // con huella
  const r = accion(w, '1', 'pedir_clave');
  assert.strictEqual(r.ok, true, r.error);
  assert.strictEqual(r.usuario.clave, 'nada');
  assert.strictEqual(w.celda('1', 'ClaveHashV1'), '');
  assert.strictEqual(w.entrar('1', 'Uno-texto-2026').success, false, 'la clave vieja ya no entra');
  // La persona pide el código con su número y crea la clave nueva.
  assert.ok(w.gas.ctx.accesoSolicitarCodigo('1'));
  const correo = w.gas.correos[w.gas.correos.length - 1];
  assert.strictEqual(correo.to, 'uno@prueba.test');
  const codigo = /\b(\d{6})\b/.exec(correo.body)[1];
  const r2 = w.gas.ctx.accesoRestablecerClave('1', codigo, 'Nueva-clave-2026');
  assert.strictEqual(r2.success, true, r2.msg);
  assert.strictEqual(w.entrar('1', 'Nueva-clave-2026').success, true);
  assert.ok(!w.todoElLibro().includes('Uno-texto-2026'), 'la clave vieja no quedó en ninguna hoja');
  assert.ok(!JSON.stringify(w.cambios()).match(/Nueva-clave|\b\d{6}\b/), 'la bitácora no lleva claves ni códigos');
});

test('pedir clave nueva no hace nada si el código por correo está apagado, si no tiene correo o si está inactivo', () => {
  let w = wms();
  assert.match(accion(w, '15', 'pedir_clave').error, /apagado/);
  assert.strictEqual(w.celda('15', 'Password'), 'Quince-2026x', 'no se cambió nada');
  w = wms({ ACCESO_CODIGO_ACTIVO: 'SI' });
  assert.match(accion(w, '21', 'pedir_clave').error, /No tiene correo/);
  assert.strictEqual(w.celda('21', 'Password'), 'Compras-26x');
  assert.match(accion(w, '2034', 'pedir_clave').error, /inactivo/);
});

test('desactivar saca al usuario (su sesión deja de valer) y reactivar lo devuelve', () => {
  const w = wms();
  const s = w.entrar('15', 'Quince-2026x');
  assert.ok(s.success);
  assert.strictEqual(w.gas.ctx.accesoVerificarSesion(s.user.token).success, true);
  const r = accion(w, '15', 'desactivar');
  assert.strictEqual(r.ok, true);
  assert.strictEqual(r.usuario.activo, false);
  assert.strictEqual(w.gas.ctx.accesoVerificarSesion(s.user.token).success, false, 'al recargar, fuera');
  assert.strictEqual(w.entrar('15', 'Quince-2026x').success, false);
  assert.strictEqual(accion(w, '15', 'reactivar').usuario.activo, true);
  assert.strictEqual(w.entrar('15', 'Quince-2026x').success, true);
  igual(w.cambios().map((c) => c.slice(3)), [['Activo', 'sí', 'no'], ['Activo', 'no', 'sí']]);
});

test('lo que se guarda aquí vale al instante: la sesión de esa persona relee la hoja en su llamada siguiente (30/11/2026)', () => {
  const w = wms();
  const t = w.entrar('15', 'Quince-2026x').user.token;
  const vistas = () => JSON.parse(JSON.stringify(w.gas.ctx._sesionLeer_(t).vistas));
  assert.ok(vistas().indexOf('recepcion') >= 0, 'al entrar tiene «recepcion»');
  // Un cambio hecho a mano en la hoja espera a la relectura (30 segundos como mucho)...
  w.poner('15', 'PermisosVista', 'conteo, monitor');
  assert.ok(vistas().indexOf('monitor') < 0, 'a mano, todavía no');
  // ...y uno guardado desde la pantalla vale ya.
  const r = guardar(w, Object.assign(datosDe(w.u('15')), { pantallas: ['conteo'] }));
  assert.strictEqual(r.ok, true, JSON.stringify(r));
  igual(vistas(), ['conteo'], 'sin esperar');
  // Guardar sin cambiar nada no mueve el sello: nadie relee de más.
  const sello = w.gas.cache.get('wms_usr_cambio');
  assert.ok(sello, 'el sello quedó en la caché');
  igual(guardar(w, datosDe(w.u('15'))).cambios, []);
  assert.strictEqual(w.gas.cache.get('wms_usr_cambio'), sello);
  // Quitar un bloqueo también lo mueve (no cambia permisos, pero no cuesta nada).
  accion(w, '15', 'desbloquear');
  assert.notStrictEqual(w.gas.cache.get('wms_usr_cambio'), sello);
});

test('el historial de un usuario, del más nuevo al más viejo, solo el suyo', () => {
  const w = wms();
  accion(w, '15', 'desactivar');
  accion(w, '16', 'desactivar');
  accion(w, '15', 'reactivar');
  const h = w.c('usuariosAdmHistorial', 't2', '15');
  assert.strictEqual(h.ok, true);
  igual(h.filas.map((f) => [f.que, f.antes, f.despues, f.quien]), [['Activo', 'no', 'sí', '2'], ['Activo', 'sí', 'no', '2']]);
});
