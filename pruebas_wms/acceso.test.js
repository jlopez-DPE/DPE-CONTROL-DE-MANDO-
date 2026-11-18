// acceso.test.js — El acceso del WMS en el servidor (Auth.js), pasos 2 y 3 del 18/11/2026.
//
// Corre el Auth.js de verdad con un Apps Script de mentira (gas_falso.js). La hoja de usuarios es INVENTADA aquí:
// estas pruebas no cargan nunca la hoja real ni ninguna clave real.
//
// Qué cuidan:
//   - la clave deja de vivir en texto: se guarda su huella y la clave vieja se convierte sola al entrar;
//   - un solo mensaje para todo lo que falle, exista o no el usuario;
//   - la espera por intentos (5 libres; 1, 2, 4… hasta 60 minutos) sin escribir la hoja en cada fallo;
//   - la sesión que se comprueba y se cierra;
//   - el código por correo: apagado por defecto, de un solo uso, con sus topes, y nunca guardado en texto;
//   - que nada del acceso salga en la instantánea de Drive ni en la bitácora.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');

const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];
const FALLO = 'Usuario o clave incorrectos.';
const CODIGO_GENERICO = 'Si el usuario está registrado, le llegará un código a su correo.';
const CODIGO_MALO = 'El código no es válido o ya venció. Pide uno nuevo.';
const T0 = Date.parse('2026-11-18T14:00:00Z');
const MIN = 60000;
// Lo que devuelve el WMS nace en otro contexto (vm): se compara por su contenido.
const igual = (real, esperado, mensaje) => assert.deepStrictEqual(JSON.parse(JSON.stringify(real === undefined ? null : real)), esperado, mensaje);

/** Un WMS de mentira con seis usuarios inventados y un reloj que la prueba adelanta. */
function wms(props) {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Controller_Exportador.js'] });
  const hoja = gas.hoja('WMS_Usuarios', [
    CABECERA,
    ['7', 'Encargado Uno', 'clave-vieja-7', '101,102', 'ALMACEN', true, 'recepcion,conteo', 'uno@prueba.test'],
    ['ADM', 'Admin Dos', 'Adm1n-texto', '101,102,202,203', 'ADMIN', true, '', 'dos@prueba.test'],
    ['9', 'Inactivo Tres', 'x9-inactivo', '101', 'ALMACEN', false, '', 'tres@prueba.test'],
    ['20', 'Compartido A', 'a20-texto', '202', 'ALMACEN', true, '', 'compartido@prueba.test'],
    ['21', 'Compartido B', 'b21-texto', '203', 'ALMACEN', true, '', 'compartido@prueba.test'],
    ['30', 'Nueva Sin Clave', '', '101', 'ALMACEN', true, '', 'nueva@prueba.test'],
    ['40', 'Clave De Numeros', '482913', '101', 'ALMACEN', true, '', 'numeros@prueba.test'],
  ]);
  Object.entries(props || {}).forEach(([k, v]) => gas.props.set(k, v));
  const w = { gas, hoja, ahora: T0 };
  gas.reloj = () => w.ahora;
  gas.ctx.__ahora = () => w.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  w.pasan = (min) => { w.ahora += min * MIN; };
  w.entrar = (u, p) => gas.ctx.verificarCredenciales(u, p);
  w.col = (nombre) => hoja.v[0].indexOf(nombre);
  w.fila = (id) => hoja.v.findIndex((r, i) => i > 0 && String(r[0]) === String(id));
  w.celda = (id, nombre) => { const c = w.col(nombre); const v = c < 0 ? '' : hoja.v[w.fila(id)][c]; return v === undefined ? '' : v; };
  w.poner = (id, nombre, valor) => { hoja.v[w.fila(id)][w.col(nombre)] = valor; };
  w.log = () => { const h = gas.hojas.get('WMS_Log_Accesos'); return h ? h.v.slice(1) : []; };
  w.codigoDelCorreo = (i) => { const c = gas.correos[i === undefined ? gas.correos.length - 1 : i]; return /\b(\d{6})\b/.exec(c.body)[1]; };
  // Todo lo que quedó escrito en el libro, para buscar secretos.
  w.todoElLibro = () => JSON.stringify([...gas.hojas.values()].map((h) => h.v));
  return w;
}
const CON_CODIGO = { ACCESO_CODIGO_ACTIVO: 'SI' };

// ── La clave ─────────────────────────────────────────────────────────────────

test('la clave en texto entra como antes y queda guardada su huella, no otra copia del texto', () => {
  const w = wms();
  const r = w.entrar('7', 'clave-vieja-7');
  assert.strictEqual(r.success, true);
  igual({ id: r.user.id, name: r.user.name, almacenes: r.user.almacenes, rol: r.user.rol, vistas: r.user.vistas, email: r.user.email, verMoneda: r.user.verMoneda, verIA: r.user.verIA },
    { id: '7', name: 'Encargado Uno', almacenes: ['101', '102'], rol: 'ALMACEN', vistas: ['recepcion', 'conteo'], email: 'uno@prueba.test', verMoneda: false, verIA: false });
  assert.match(r.user.token, /^[0-9a-f-]{36}$/);
  igual(Object.keys(r.user).sort(), ['almacenes', 'email', 'id', 'name', 'rol', 'token', 'verIA', 'verMoneda', 'vistas'], 'al navegador no viaja nada más');
  assert.match(String(w.celda('7', 'ClaveHashV1')), /^v1\$500\$[A-Za-z0-9+\/]{43}=$/, 'la huella tiene el formato v1$vueltas$base64');
  assert.match(String(w.celda('7', 'ClaveSalV1')), /^[0-9a-f-]{36}$/, 'cada usuario tiene su sal');
  assert.strictEqual(w.celda('7', 'Password'), 'clave-vieja-7', 'el texto se deja mientras dure el cambio (para poder volver atrás)');
  assert.strictEqual(w.celda('ADM', 'ClaveHashV1'), '', 'a los demás no se les toca la fila');
});

test('con la huella guardada ya no se mira el texto de la hoja', () => {
  const w = wms();
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  w.poner('7', 'Password', 'otra-cosa-escrita-a-mano');
  assert.strictEqual(w.entrar('7', 'otra-cosa-escrita-a-mano').msg, FALLO, 'escribir una clave en la hoja ya no sirve');
  assert.ok(w.entrar('7', 'clave-vieja-7').success, 'vale la clave cuya huella está guardada');
});

test('dos usuarios con la misma clave no tienen la misma huella', () => {
  const w = wms();
  w.poner('ADM', 'Password', 'clave-vieja-7');
  assert.ok(w.entrar('7', 'clave-vieja-7').success && w.entrar('ADM', 'clave-vieja-7').success);
  assert.notStrictEqual(w.celda('7', 'ClaveHashV1'), w.celda('ADM', 'ClaveHashV1'));
});

test('una clave de puros números (que la hoja guarda como número) sigue entrando', () => {
  const w = wms();
  assert.strictEqual(typeof w.celda('40', 'Password'), 'number');
  assert.ok(w.entrar('40', '482913').success);
  assert.ok(w.entrar(40, 482913).success, 'y ya con huella, igual');
});

test('un solo mensaje para todo lo que falla: no dice si el usuario existe', () => {
  const w = wms();
  const casos = [['no-existe', 'x'], ['7', 'mala'], ['7', ''], ['9', 'x9-inactivo'], ['30', ''], ['30', 'cualquiera'], ['', ''], [null, undefined],
    ['compartido@prueba.test', 'a20-texto'], ['nadie@prueba.test', 'x']];
  for (const [u, p] of casos) {
    const r = w.entrar(u, p);
    igual(r, { success: false, msg: FALLO }, JSON.stringify([u, p]));
  }
});

test('se entra con el usuario o con el correo; un correo compartido no identifica a nadie', () => {
  const w = wms();
  assert.strictEqual(w.entrar('adm', 'Adm1n-texto').user.id, 'ADM', 'el usuario no distingue mayúsculas');
  assert.strictEqual(w.entrar('  UNO@Prueba.Test ', 'clave-vieja-7').user.id, '7', 'el correo tampoco, ni los espacios');
  assert.strictEqual(w.entrar('compartido@prueba.test', 'a20-texto').msg, FALLO);
  assert.strictEqual(w.entrar('20', 'a20-texto').user.id, '20', 'quien comparte correo entra con su usuario');
  assert.strictEqual(w.entrar('21', 'b21-texto').user.id, '21');
});

test('ACCESO_ACEPTAR_TEXTO = NO: la clave en texto deja de valer; la que ya tiene huella sigue', () => {
  const w = wms();
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  w.gas.props.set('ACCESO_ACEPTAR_TEXTO', 'NO');
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  assert.strictEqual(w.entrar('ADM', 'Adm1n-texto').msg, FALLO);
  assert.strictEqual(w.celda('ADM', 'ClaveHashV1'), '');
});

test('ACCESO_BORRAR_TEXTO = SI: al convertir, el texto sale de la hoja y la celda no queda vacía', () => {
  const w = wms({ ACCESO_BORRAR_TEXTO: 'SI' });
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  const celda = String(w.celda('7', 'Password'));
  assert.match(celda, /^sin-texto-[0-9a-f-]{36}$/, 'queda un valor al azar: una celda vacía sería una puerta abierta en la versión vieja');
  assert.ok(!w.todoElLibro().includes('clave-vieja-7'), 'la clave ya no está en ninguna parte del libro');
  assert.ok(w.entrar('7', 'clave-vieja-7').success, 'y se sigue entrando con ella');
  assert.strictEqual(w.entrar('7', celda).msg, FALLO, 'lo que quedó en la celda no es una clave');
});

test('el secreto del proyecto se crea solo, no se escribe en el libro y sin él las huellas no sirven', () => {
  const w = wms();
  assert.ok(!w.gas.props.has('CLAVE_PEPPER'));
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  const pepper = w.gas.props.get('CLAVE_PEPPER');
  assert.ok(pepper && pepper.length >= 60);
  assert.ok(!w.todoElLibro().includes(pepper));
  w.gas.props.set('ACCESO_ACEPTAR_TEXTO', 'NO');
  w.gas.props.set('CLAVE_PEPPER', 'otro-secreto');
  assert.strictEqual(w.entrar('7', 'clave-vieja-7').msg, FALLO, 'la huella sola (la hoja copiada a otro lado) no deja entrar');
});

// ── Que un tropiezo de la hoja no deje a nadie fuera ─────────────────────────

test('una hoja con las columnas vacías recortadas: se le hace sitio y se entra', () => {
  const w = wms();
  w.hoja.maxCols = CABECERA.length;
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  assert.strictEqual(w.hoja.maxCols, CABECERA.length + 6);
  assert.match(String(w.celda('7', 'ClaveHashV1')), /^v1\$500\$/);
});

test('si la hoja no se deja escribir, quien tiene la clave buena entra igual y los intentos se siguen contando', () => {
  const w = wms();
  const original = w.hoja.getRange.bind(w.hoja);
  w.hoja.getRange = (...a) => { const r = original(...a); r.setValue = () => { throw new Error('hoja protegida'); }; r.setValues = () => { throw new Error('hoja protegida'); }; return r; };
  const r = w.entrar('7', 'clave-vieja-7');
  assert.strictEqual(r.success, true, 'la clave es la buena: entra');
  assert.strictEqual(w.celda('7', 'ClaveHashV1'), '', 'la huella queda para la próxima vez');
  igual(w.log().map((x) => x[1]), ['CLAVE_SIN_CONVERTIR', 'ENTRO']);
  for (let i = 0; i < 5; i++) assert.strictEqual(w.entrar('ADM', 'mala').msg, FALLO);
  assert.match(w.entrar('ADM', 'mala').msg, /^Demasiados intentos\. Espera 1 min/);
  assert.match(w.entrar('ADM', 'Adm1n-texto').msg, /^Demasiados intentos/, 'la espera vale aunque no se haya podido escribir en la hoja');
  w.pasan(1.1);
  assert.ok(w.entrar('ADM', 'Adm1n-texto').success);
});

test('si la huella no se puede calcular, la clave en texto sigue entrando (nadie se queda fuera por el cambio)', () => {
  const w = wms();
  w.gas.ctx.Utilities.computeHmacSha256Signature = () => { throw new Error('servicio caído'); };
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  assert.strictEqual(w.entrar('7', 'mala').msg, FALLO);
  assert.strictEqual(w.entrar('no-existe', 'x').msg, FALLO);
  assert.strictEqual(w.celda('7', 'ClaveHashV1'), '');
});

// ── La espera por intentos ───────────────────────────────────────────────────

test('cinco fallos no cuestan; desde el sexto se espera 1, 2, 4… hasta 60 minutos', () => {
  const w = wms();
  for (let i = 0; i < 5; i++) assert.strictEqual(w.entrar('7', 'mala').msg, FALLO);
  assert.strictEqual(w.celda('7', 'BloqueoHasta'), '', 'los fallos libres no escriben la hoja');
  const esperas = [];
  for (let i = 0; i < 9; i++) {
    const r = w.entrar('7', 'mala');
    const m = /^Demasiados intentos\. Espera (\d+) min y vuelve a probar\.$/.exec(r.msg);
    assert.ok(m, r.msg);
    esperas.push(Number(m[1]));
    w.pasan(Number(m[1]) + 0.1);
  }
  igual(esperas, [1, 2, 4, 8, 16, 32, 60, 60, 60]);
});

test('durante la espera no entra ni la clave buena, y la hoja no se escribe en cada intento', () => {
  const w = wms();
  for (let i = 0; i < 6; i++) w.entrar('7', 'mala');
  const hasta = w.celda('7', 'BloqueoHasta');
  assert.strictEqual(hasta, new Date(T0 + MIN).toISOString(), 'la espera queda en la fila del usuario');
  let escrituras = 0;
  const original = w.hoja.getRange.bind(w.hoja);
  w.hoja.getRange = (...a) => { const r = original(...a); const sv = r.setValue.bind(r); r.setValue = (v) => { escrituras++; return sv(v); }; return r; };
  for (let i = 0; i < 20; i++) assert.match(w.entrar('7', i % 2 ? 'mala' : 'clave-vieja-7').msg, /^Demasiados intentos\. Espera 1 min/);
  assert.strictEqual(escrituras, 0, 'veinte intentos durante la espera: ninguna escritura');
  assert.strictEqual(w.celda('7', 'BloqueoHasta'), hasta, 'y la espera no se alarga');
  assert.strictEqual(w.celda('7', 'ClaveHashV1'), '', 'ni se convierte la clave');
  w.pasan(1.1);
  assert.ok(w.entrar('7', 'clave-vieja-7').success, 'pasado el minuto, la clave buena entra');
  assert.strictEqual(w.celda('7', 'BloqueoHasta'), '', 'y la espera se borra');
  for (let i = 0; i < 5; i++) assert.strictEqual(w.entrar('7', 'mala').msg, FALLO, 'entrar bien pone los fallos en cero');
});

test('un nombre que no existe espera igual que uno que existe (no se nota la diferencia)', () => {
  const w = wms();
  const visto = (u) => { const m = []; for (let i = 0; i < 7; i++) m.push(w.entrar(u, 'mala').msg); return m; };
  igual(visto('no-existe'), visto('ADM'));
  assert.strictEqual(w.entrar('otro-que-no-existe', 'x').msg, FALLO, 'la espera es de cada nombre, no de todos');
});

test('la espera es de la persona: da igual que escriba su usuario o su correo', () => {
  const w = wms();
  for (let i = 0; i < 3; i++) w.entrar('7', 'mala');
  for (let i = 0; i < 3; i++) w.entrar('uno@prueba.test', 'mala');
  assert.match(w.entrar('7', 'clave-vieja-7').msg, /^Demasiados intentos/);
});

test('un administrador quita la espera borrando la celda BloqueoHasta', () => {
  const w = wms();
  for (let i = 0; i < 6; i++) w.entrar('7', 'mala');
  assert.match(w.entrar('7', 'clave-vieja-7').msg, /^Demasiados intentos/);
  w.poner('7', 'BloqueoHasta', '');
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
});

test('si la hoja convirtió la espera en fecha, se entiende igual', () => {
  const w = wms();
  for (let i = 0; i < 6; i++) w.entrar('7', 'mala');
  w.poner('7', 'BloqueoHasta', new Date(T0 + 30 * MIN));
  assert.strictEqual(w.entrar('7', 'clave-vieja-7').msg, 'Demasiados intentos. Espera 30 min y vuelve a probar.');
});

// ── La sesión ────────────────────────────────────────────────────────────────

test('la sesión se puede comprobar: devuelve al mismo usuario con el mismo token', () => {
  const w = wms();
  const u = w.entrar('ADM', 'Adm1n-texto').user;
  const r = w.gas.ctx.accesoVerificarSesion(u.token);
  assert.strictEqual(r.success, true);
  igual(JSON.parse(JSON.stringify(r.user)), JSON.parse(JSON.stringify(u)));
  assert.strictEqual(r.user.verMoneda, true, 'el permiso se vuelve a leer de la hoja');
});

test('un token inventado, vacío o con otra forma no abre nada', () => {
  const w = wms();
  w.entrar('7', 'clave-vieja-7');
  for (const t of ['', null, undefined, 'x', '7', '00000000-0000-0000-0000-000000000000', { a: 1 }, "' OR 1=1"]) {
    igual(w.gas.ctx.accesoVerificarSesion(t), { success: false }, String(t));
  }
});

test('cerrar sesión mata el token en el servidor', () => {
  const w = wms();
  const t = w.entrar('7', 'clave-vieja-7').user.token;
  assert.ok(w.gas.ctx._tokenAlmacenes(t).length === 2);
  igual(w.gas.ctx.accesoCerrarSesion(t), { success: true });
  igual(w.gas.ctx.accesoVerificarSesion(t), { success: false });
  igual(w.gas.ctx._tokenAlmacenes(t), [], 'los módulos que miran el token tampoco lo aceptan');
});

test('si desactivan al usuario, su sesión no se retoma', () => {
  const w = wms();
  const t = w.entrar('7', 'clave-vieja-7').user.token;
  w.poner('7', 'Activo', false);
  igual(w.gas.ctx.accesoVerificarSesion(t), { success: false });
  igual(w.gas.ctx._tokenAlmacenes(t), [], 'y el token se borra');
});

test('la sesión dura seis horas, como antes', () => {
  const w = wms();
  const t = w.entrar('7', 'clave-vieja-7').user.token;
  w.pasan(359);
  assert.strictEqual(w.gas.ctx.accesoVerificarSesion(t).success, true);
  w.pasan(2);
  igual(w.gas.ctx.accesoVerificarSesion(t), { success: false });
});

// ── El código por correo ─────────────────────────────────────────────────────

test('apagado (como viene): no sale ningún correo ni se escribe nada', () => {
  const w = wms();
  const antes = w.todoElLibro();
  const r = { success: false, msg: 'El código por correo todavía no está activo. Pide ayuda a un administrador.' };
  igual(w.gas.ctx.accesoSolicitarCodigo('30'), r);
  igual(w.gas.ctx.accesoSolicitarCodigo('no-existe'), r, 'lo mismo exista o no');
  igual(w.gas.ctx.accesoRestablecerClave('30', '123456', 'ClaveNueva123'), r);
  assert.strictEqual(w.gas.correos.length, 0);
  assert.strictEqual(w.todoElLibro(), antes);
  assert.strictEqual(w.gas.ctx._accesoCodigoActivo_(), 'no', 'y la pantalla no enseña el enlace');
});

test('un usuario nuevo, sin clave, crea la suya con el código y entra de una vez', () => {
  const w = wms(CON_CODIGO);
  assert.strictEqual(w.gas.ctx._accesoCodigoActivo_(), 'si');
  assert.strictEqual(w.entrar('30', 'ClaveNueva123').msg, FALLO, 'antes de crearla no entra con nada');
  igual(w.gas.ctx.accesoSolicitarCodigo('30'), { success: true, msg: CODIGO_GENERICO });
  assert.strictEqual(w.gas.correos.length, 1);
  const correo = w.gas.correos[0];
  assert.strictEqual(correo.to, 'nueva@prueba.test');
  assert.strictEqual(correo.subject, 'Tu código para entrar al WMS');
  assert.doesNotMatch(correo.body + correo.htmlBody, /https?:|href=/, 'el correo no trae enlaces');
  const codigo = w.codigoDelCorreo();
  assert.ok(correo.htmlBody.includes(codigo));
  assert.match(String(w.celda('30', 'CodigoHash')), /^c1\$50\$/, 'en la hoja queda la huella del código');
  assert.strictEqual(w.celda('30', 'CodigoExpira'), new Date(T0 + 15 * MIN).toISOString());
  assert.ok(!w.todoElLibro().includes(codigo), 'el código no queda escrito en ninguna hoja, ni en la bitácora');

  const r = w.gas.ctx.accesoRestablecerClave('30', codigo, 'ClaveNueva123');
  assert.strictEqual(r.success, true);
  assert.strictEqual(r.user.id, '30');
  assert.strictEqual(w.gas.ctx.accesoVerificarSesion(r.user.token).success, true, 'queda con la sesión abierta');
  assert.strictEqual(w.celda('30', 'CodigoHash'), '', 'el código se gasta');
  assert.match(String(w.celda('30', 'ClaveHashV1')), /^v1\$500\$/);
  assert.ok(!w.todoElLibro().includes('ClaveNueva123'), 'la clave nueva nunca toca la hoja');
  assert.ok(w.entrar('30', 'ClaveNueva123').success, 'y después entra con su clave');
  igual(w.gas.ctx.accesoRestablecerClave('30', codigo, 'OtraClave456'), { success: false, msg: CODIGO_MALO }, 'el mismo código no sirve dos veces');
});

test('quien olvidó la clave la cambia con el código, y la vieja deja de servir', () => {
  const w = wms(CON_CODIGO);
  assert.ok(w.entrar('7', 'clave-vieja-7').success);
  w.gas.ctx.accesoSolicitarCodigo('uno@prueba.test');
  assert.ok(w.gas.ctx.accesoRestablecerClave('7', w.codigoDelCorreo(), 'MiClaveNueva9').success, 'se pide con el correo y se usa con el usuario: es la misma persona');
  assert.strictEqual(w.entrar('7', 'clave-vieja-7').msg, FALLO);
  assert.ok(w.entrar('7', 'MiClaveNueva9').success);
});

test('pedir un código contesta lo mismo si el usuario no existe, está inactivo o no tiene correo; y no sale correo', () => {
  const w = wms(CON_CODIGO);
  w.poner('ADM', 'EmailNotificacion', 'sin arroba');
  for (const quien of ['no-existe', '9', 'ADM', 'compartido@prueba.test', 'nadie@prueba.test']) {
    igual(w.gas.ctx.accesoSolicitarCodigo(quien), { success: true, msg: CODIGO_GENERICO }, quien);
  }
  assert.strictEqual(w.gas.correos.length, 0);
  assert.strictEqual(w.celda('9', 'CodigoHash'), '');
});

test('quien comparte correo pide el código con su usuario y le llega al correo compartido', () => {
  const w = wms(CON_CODIGO);
  w.gas.ctx.accesoSolicitarCodigo('21');
  assert.strictEqual(w.gas.correos[0].to, 'compartido@prueba.test');
  assert.ok(w.gas.ctx.accesoRestablecerClave('21', w.codigoDelCorreo(), 'ClaveDelB21x').success);
  assert.strictEqual(w.celda('20', 'ClaveHashV1'), '', 'al otro usuario del mismo correo no se le toca nada');
});

test('la clave nueva pide ocho caracteres o más, con letras y números (y no gasta el código)', () => {
  const w = wms(CON_CODIGO);
  w.gas.ctx.accesoSolicitarCodigo('30');
  const codigo = w.codigoDelCorreo();
  for (const mala of ['', 'corta1', 'sololetrassinnumero', '1234567890', 'a1'.repeat(51)]) {
    igual(w.gas.ctx.accesoRestablecerClave('30', codigo, mala), { success: false, msg: 'La clave debe tener 8 caracteres o más, con letras y números.' }, mala);
  }
  assert.ok(w.gas.ctx.accesoRestablecerClave('30', codigo, 'Buena1234').success);
});

test('un código equivocado dice lo mismo que un usuario que no existe; al quinto, el código se quema', () => {
  const w = wms(CON_CODIGO);
  w.gas.ctx.accesoSolicitarCodigo('30');
  const codigo = w.codigoDelCorreo();
  const otro = codigo === '000000' ? '000001' : '000000';
  igual(w.gas.ctx.accesoRestablecerClave('no-existe', codigo, 'Buena1234'), { success: false, msg: CODIGO_MALO });
  igual(w.gas.ctx.accesoRestablecerClave('7', codigo, 'Buena1234'), { success: false, msg: CODIGO_MALO }, 'el código de uno no sirve para otro');
  igual(w.gas.ctx.accesoRestablecerClave('30', '12345', 'Buena1234'), { success: false, msg: CODIGO_MALO });
  for (let i = 1; i <= 5; i++) {
    igual(w.gas.ctx.accesoRestablecerClave('30', otro, 'Buena1234'), { success: false, msg: CODIGO_MALO });
    assert.strictEqual(w.celda('30', 'CodigoIntentos'), i < 5 ? i : '');
  }
  assert.strictEqual(w.celda('30', 'CodigoHash'), '');
  igual(w.gas.ctx.accesoRestablecerClave('30', codigo, 'Buena1234'), { success: false, msg: CODIGO_MALO }, 'ya ni el bueno');
  assert.strictEqual(w.celda('30', 'ClaveHashV1'), '');
});

test('el código vale quince minutos', () => {
  const w = wms(CON_CODIGO);
  w.gas.ctx.accesoSolicitarCodigo('30');
  const codigo = w.codigoDelCorreo();
  w.pasan(15.1);
  igual(w.gas.ctx.accesoRestablecerClave('30', codigo, 'Buena1234'), { success: false, msg: CODIGO_MALO });
  assert.strictEqual(w.celda('30', 'CodigoHash'), '');
  w.gas.ctx.accesoSolicitarCodigo('30');
  w.pasan(14.9);
  assert.ok(w.gas.ctx.accesoRestablecerClave('30', w.codigoDelCorreo(), 'Buena1234').success);
});

test('un pedido por minuto, tres por usuario al día; un código nuevo anula el anterior', () => {
  const w = wms(CON_CODIGO);
  assert.ok(w.gas.ctx.accesoSolicitarCodigo('30').success);
  const primero = w.codigoDelCorreo();
  igual(w.gas.ctx.accesoSolicitarCodigo('30'), { success: false, msg: 'Espera un minuto antes de pedir otro código.' });
  igual(w.gas.ctx.accesoSolicitarCodigo('no-existe'), { success: true, msg: CODIGO_GENERICO });
  igual(w.gas.ctx.accesoSolicitarCodigo('no-existe'), { success: false, msg: 'Espera un minuto antes de pedir otro código.' }, 'el minuto es de lo que se escribió, exista o no');
  assert.strictEqual(w.gas.correos.length, 1);
  w.pasan(1.1);
  assert.ok(w.gas.ctx.accesoSolicitarCodigo('30').success);
  assert.strictEqual(w.gas.correos.length, 2);
  const segundo = w.codigoDelCorreo();
  if (primero !== segundo) igual(w.gas.ctx.accesoRestablecerClave('30', primero, 'Buena1234'), { success: false, msg: CODIGO_MALO });
  w.pasan(1.1);
  assert.ok(w.gas.ctx.accesoSolicitarCodigo('nueva@prueba.test').success);
  assert.strictEqual(w.gas.correos.length, 3);
  w.pasan(1.1);
  igual(w.gas.ctx.accesoSolicitarCodigo('30'), { success: true, msg: CODIGO_GENERICO }, 'el cuarto contesta igual…');
  assert.strictEqual(w.gas.correos.length, 3, '…pero no sale');
  assert.ok(w.gas.ctx.accesoRestablecerClave('30', w.codigoDelCorreo(), 'Buena1234').success, 'y el tercero sigue valiendo');
});

test('veinte pedidos por hora en todo el WMS', () => {
  const w = wms(CON_CODIGO);
  for (let i = 0; i < 25; i++) w.hoja.appendRow(['U' + i, 'Persona ' + i, '', '101', 'ALMACEN', true, '', 'p' + i + '@prueba.test']);
  for (let i = 0; i < 25; i++) igual(w.gas.ctx.accesoSolicitarCodigo('U' + i), { success: true, msg: CODIGO_GENERICO });
  assert.strictEqual(w.gas.correos.length, 20);
});

test('se deja cuota de correo para los avisos del WMS', () => {
  const w = wms(CON_CODIGO);
  w.gas.cuotaCorreo = 30;
  igual(w.gas.ctx.accesoSolicitarCodigo('30'), { success: true, msg: CODIGO_GENERICO });
  assert.strictEqual(w.gas.correos.length, 0);
  assert.strictEqual(w.celda('30', 'CodigoHash'), '');
});

test('ACCESO_CORREO_PRUEBA: en el clon todos los códigos van a una sola dirección', () => {
  const w = wms({ ACCESO_CODIGO_ACTIVO: 'SI', ACCESO_CORREO_PRUEBA: 'pruebas@prueba.test' });
  w.gas.ctx.accesoSolicitarCodigo('30');
  assert.strictEqual(w.gas.correos.length, 1);
  assert.strictEqual(w.gas.correos[0].to, 'pruebas@prueba.test');
  assert.strictEqual(w.gas.correos[0].subject, '[prueba · usuario 30] Tu código para entrar al WMS');
  assert.ok(w.gas.ctx.accesoRestablecerClave('30', w.codigoDelCorreo(), 'Buena1234').success);
});

test('quien quedó esperando por intentos sale de la espera creando una clave nueva', () => {
  const w = wms(CON_CODIGO);
  for (let i = 0; i < 8; i++) { w.entrar('7', 'mala'); w.pasan(0.01); }
  assert.match(w.entrar('7', 'clave-vieja-7').msg, /^Demasiados intentos/);
  w.gas.ctx.accesoSolicitarCodigo('7');
  assert.ok(w.gas.ctx.accesoRestablecerClave('7', w.codigoDelCorreo(), 'Buena1234').success);
  assert.strictEqual(w.celda('7', 'BloqueoHasta'), '');
  assert.ok(w.entrar('7', 'Buena1234').success);
});

test('quince intentos de código al día para lo mismo que se escribió', () => {
  const w = wms(CON_CODIGO);
  for (let i = 0; i < 15; i++) assert.strictEqual(w.gas.ctx.accesoRestablecerClave('no-existe', '111111', 'Buena1234').msg, CODIGO_MALO);
  assert.match(w.gas.ctx.accesoRestablecerClave('no-existe', '111111', 'Buena1234').msg, /^Demasiados intentos/);
});

// ── Por qué no salió un código: la pantalla no lo dice, la bitácora sí ───────

test('pedir el código con un correo compartido: la pantalla contesta igual y la bitácora dice quiénes lo comparten', () => {
  const w = wms(CON_CODIGO);
  igual(w.gas.ctx.accesoSolicitarCodigo('Compartido@Prueba.test'), { success: true, msg: CODIGO_GENERICO });
  assert.strictEqual(w.gas.correos.length, 0, 'no se sabe para cuál de los dos es: no sale nada');
  igual(w.log().map((r) => [r[1], String(r[2]), r[3]]), [
    ['CODIGO_SIN_ENVIAR', '', 'el correo que se escribió lo comparten los usuarios 20 y 21: se pide con el usuario'],
  ]);
  w.pasan(1.1);
  igual(w.gas.ctx.accesoSolicitarCodigo('20'), { success: true, msg: CODIGO_GENERICO });
  assert.strictEqual(w.gas.correos.length, 1, 'con el usuario sí sale');
});

test('cada pedido que no envía deja su motivo en la bitácora, sin lo que se escribió', () => {
  const w = wms(CON_CODIGO);
  w.poner('ADM', 'EmailNotificacion', 'sin arroba');
  for (const quien of ['alguien-que-no-existe', 'nadie@prueba.test', '9', 'ADM']) w.gas.ctx.accesoSolicitarCodigo(quien);
  igual(w.log().map((r) => [r[1], String(r[2]), r[3]]), [
    ['CODIGO_SIN_ENVIAR', '', 'no se reconoció el usuario o el correo que se escribió'],
    ['CODIGO_SIN_ENVIAR', '', 'no se reconoció el usuario o el correo que se escribió'],
    ['CODIGO_SIN_ENVIAR', '9', 'el usuario está inactivo'],
    ['CODIGO_SIN_ENVIAR', 'ADM', 'sin un correo válido'],
  ]);
  const texto = JSON.stringify(w.log());
  assert.ok(!texto.includes('alguien-que-no-existe') && !texto.includes('nadie@prueba.test'), 'lo que alguien escribió (podría ser su clave, por error) no se anota');
});

test('si el correo no se pudo enviar, la bitácora dice a quién y por qué; la pantalla contesta igual', () => {
  const w = wms(CON_CODIGO);
  w.gas.ctx.MailApp.sendEmail = () => { throw new Error('Servicio no disponible: Correo'); };
  igual(w.gas.ctx.accesoSolicitarCodigo('30'), { success: true, msg: CODIGO_GENERICO });
  igual(w.log().map((r) => [r[1], String(r[2]), r[3]]), [['CODIGO_ERROR', '30', 'Servicio no disponible: Correo']]);
});

test('los pedidos que no se reconocen no llenan la bitácora: treinta renglones por hora', () => {
  const w = wms(CON_CODIGO);
  for (let i = 0; i < 45; i++) w.gas.ctx.accesoSolicitarCodigo('inventado-' + i);
  assert.strictEqual(w.log().length, 30);
});

test('un correo que tienen un usuario activo y otro inactivo es del activo', () => {
  const w = wms(CON_CODIGO);
  w.poner('21', 'Activo', false);
  assert.strictEqual(w.entrar('compartido@prueba.test', 'a20-texto').user.id, '20');
  igual(w.gas.ctx.accesoSolicitarCodigo('compartido@prueba.test'), { success: true, msg: CODIGO_GENERICO });
  assert.strictEqual(w.gas.correos.length, 1);
  assert.match(String(w.celda('20', 'CodigoHash')), /^c1\$50\$/);
  assert.strictEqual(w.celda('21', 'CodigoHash'), '');
});

// ── Lo que no sale ───────────────────────────────────────────────────────────

test('la instantánea de Drive no lleva nada del acceso', () => {
  const w = wms(CON_CODIGO);
  w.entrar('7', 'clave-vieja-7');
  for (let i = 0; i < 6; i++) w.entrar('ADM', 'mala');
  w.gas.ctx.accesoSolicitarCodigo('30');
  const foto = w.gas.ctx._expoLeerHoja(w.hoja);
  igual(foto.columnas, ['UsuarioID', 'NombreCompleto', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion']);
  const texto = JSON.stringify(foto);
  for (const secreto of ['clave-vieja-7', 'Adm1n-texto', 'v1$', 'c1$', String(w.celda('7', 'ClaveSalV1')), String(w.celda('ADM', 'BloqueoHasta'))]) {
    assert.ok(secreto && !texto.includes(secreto), secreto);
  }
  assert.strictEqual(w.gas.ctx._expoEntra('WMS_Log_Accesos'), false, 'la bitácora del acceso no es dato del WMS');
  assert.strictEqual(w.gas.ctx._expoEntra('WMS_Usuarios'), true);
});

test('la bitácora dice quién y qué pasó, y nunca la clave, el código ni el token', () => {
  const w = wms(CON_CODIGO);
  const token = w.entrar('7', 'clave-vieja-7').user.token;
  for (let i = 0; i < 6; i++) w.entrar('ADM', 'Mala-Clave-99');
  w.gas.ctx.accesoSolicitarCodigo('30');
  const codigo = w.codigoDelCorreo();
  w.gas.ctx.accesoRestablecerClave('30', codigo === '000000' ? '000001' : '000000', 'Buena1234');
  w.gas.ctx.accesoRestablecerClave('30', codigo, 'Buena1234');
  const log = w.log();
  igual(log.map((r) => [r[1], String(r[2])]), [
    ['CLAVE_CONVERTIDA', '7'], ['ENTRO', '7'], ['ESPERA', 'ADM'], ['CODIGO_ENVIADO', '30'], ['CODIGO_MALO', '30'], ['CLAVE_CREADA', '30'],
  ]);
  assert.strictEqual(log[0][0], '2026-11-18 10:00:00', 'con la hora de aquí');
  const texto = JSON.stringify(log);
  for (const secreto of ['clave-vieja-7', 'Mala-Clave-99', 'Buena1234', codigo, token, w.gas.props.get('CLAVE_PEPPER')]) {
    assert.ok(!texto.includes(secreto), 'la bitácora no lleva ' + secreto.slice(0, 3) + '…');
  }
});

test('las columnas del acceso se agregan una sola vez, al final, sin mover las que estaban', () => {
  const w = wms(CON_CODIGO);
  w.entrar('7', 'clave-vieja-7');
  w.entrar('ADM', 'Adm1n-texto');
  w.gas.ctx.accesoSolicitarCodigo('30');
  igual(w.hoja.v[0], CABECERA.concat(['ClaveSalV1', 'ClaveHashV1', 'CodigoHash', 'CodigoExpira', 'CodigoIntentos', 'BloqueoHasta']));
  igual(w.gas.ctx.getPermisosUsuario('7'), ['101', '102'], 'lo que lee la hoja por posición sigue igual');
  igual(w.gas.ctx.getEmailsPorAlmacen('202').sort(), ['compartido@prueba.test', 'dos@prueba.test']);
});

test('desde el navegador solo se pueden llamar las cinco funciones del acceso', () => {
  const fuente = fs.readFileSync(path.resolve(__dirname, '..', 'WMS - CLON', 'Auth.js'), 'utf8');
  const nombres = [...fuente.matchAll(/^function\s+([A-Za-z0-9_]+)\s*\(/gm)].map((m) => m[1]);
  const delAcceso = nombres.filter((n) => /acceso/i.test(n));
  const publicas = delAcceso.filter((n) => !/_$/.test(n));
  igual(publicas.sort(), ['accesoCerrarSesion', 'accesoRestablecerClave', 'accesoSolicitarCodigo', 'accesoVerificarSesion']);
  assert.ok(nombres.includes('verificarCredenciales'));
  assert.ok(delAcceso.length > 20, 'las demás terminan en «_»: Apps Script no deja llamarlas desde el navegador');
  assert.doesNotMatch(fuente, /Logger\.log\([^)]*(clave|codigo|token|pepper)/i, 'nada del acceso va al registro de ejecución');
});
