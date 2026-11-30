// login.test.js — La pantalla de acceso del WMS (Modal_Login.html) y lo que hace el cliente con ella (Global_JS.html).
//
// Paso 1 del acceso (18/11/2026): la pantalla. Pasos 2 y 3: la sesión que se retoma al refrescar y el panel «Crea tu clave»
// (el código que llega por correo). Estas pruebas cuidan:
//   - que la pantalla conserve lo que Global_JS busca por id y no traiga dependencias nuevas;
//   - que entrar siga llamando verificarCredenciales(usuario, clave), que el botón diga «Entrando…» mientras espera,
//     y que un fallo del servidor o de la red se diga en vez de dejar la pantalla esperando;
//   - que el token se guarde solo en la pestaña, se compruebe al refrescar y se cierre en el servidor al salir;
//   - que el panel del código pida, guarde y entre, y que su enlace solo se vea cuando el servidor lo enciende.
// Ejecuta el código de verdad del cliente con un `document` y un `google.script.run` de mentira. No toca la hoja de usuarios.
// Lo que hace el servidor con todo esto está en acceso.test.js.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const WMS = path.resolve(__dirname, '..', 'WMS - CLON');
const modal = fs.readFileSync(path.join(WMS, 'Modal_Login.html'), 'utf8');
const globalJs = fs.readFileSync(path.join(WMS, 'Global_JS.html'), 'utf8');
const guion = (html) => (html.match(/<script>([\s\S]*?)<\/script>/g) || []).map((s) => s.replace(/^<script>|<\/script>$/g, '')).join('\n');

/** ¿Ese elemento nace con la clase «hidden» en la pantalla de verdad? */
function ocultoAlNacer(id) {
  const i = modal.indexOf('id="' + id + '"');
  if (i < 0) return false;
  const m = /class="([^"]*)"/.exec(modal.slice(modal.lastIndexOf('<', i), modal.indexOf('>', i) + 1));
  return !!m && m[1].split(/\s+/).includes('hidden');
}

/**
 * Un navegador de mentira: elementos por id que recuerdan lo que se les pone (y nacen ocultos si así nacen en la pantalla),
 * un sessionStorage, y un servidor que contesta cuando se le dice.
 *   opciones.token   un token que la pestaña ya tenía guardado (como al refrescar)
 *   opciones.codigo  'si' si el servidor encendió el código por correo
 */
function navegador(opciones) {
  opciones = opciones || {};
  const elementos = {};
  const elemento = (id) => (elementos[id] = elementos[id] || {
    id, value: '', innerText: '', innerHTML: '', type: 'password', disabled: false, dataset: {}, enfocado: 0,
    clases: new Set(ocultoAlNacer(id) ? ['hidden'] : []),
    get classList() {
      const c = this.clases;
      return { add: (x) => c.add(x), remove: (x) => c.delete(x), contains: (x) => c.has(x), toggle: (x, f) => ((f === undefined ? !c.has(x) : f) ? c.add(x) : c.delete(x)) };
    },
    addEventListener() {},
    focus() { this.enfocado++; },
  });
  if (opciones.codigo) elemento('modalLogin').dataset.codigo = opciones.codigo;
  const guardado = {};
  if (opciones.token) guardado.wms_sesion = opciones.token;
  const llamadas = [];     // los argumentos de cada verificarCredenciales
  const servidor = [];     // [función, ...argumentos] de todo lo que se le pidió al servidor
  let pendiente = null;
  const cadena = () => {
    const c = { ok: null, mal: null };
    const p = new Proxy(c, {
      get(t, nombre) {
        if (nombre === 'withSuccessHandler') return (f) => { t.ok = f; return p; };
        if (nombre === 'withFailureHandler') return (f) => { t.mal = f; return p; };
        return (...args) => { servidor.push([nombre, ...args]); if (nombre === 'verificarCredenciales') llamadas.push(args); pendiente = t; };
      },
    });
    return p;
  };
  const ctx = vm.createContext({
    console: { log() {}, warn() {}, error() {} },
    document: { getElementById: elemento, querySelectorAll: () => [], addEventListener() {} },
    google: { script: { get run() { return cadena(); } } },
    sessionStorage: {
      getItem: (k) => (k in guardado ? guardado[k] : null),
      setItem: (k, v) => { guardado[k] = String(v); },
      removeItem: (k) => { delete guardado[k]; },
    },
    setTimeout: () => 0,
  });
  vm.runInContext(guion(modal) + '\n' + guion(globalJs), ctx, { filename: 'cliente-wms' });
  // Lo que pasa después de entrar (cargar datos, abrir el tablero) no es de esta prueba.
  vm.runInContext('initData = function () {}; nav = function () {};', ctx);
  const correr = (nombre, ...args) => vm.runInContext(nombre, ctx)(...args);
  return {
    el: elemento, llamadas, servidor, ctx, guardado, correr,
    oculto: (id) => elemento(id).classList.contains('hidden'),
    entrar(usuario, clave) {
      elemento('user').value = usuario; elemento('pass').value = clave;
      let evitado = false;
      correr('doLogin', { preventDefault() { evitado = true; } });
      return evitado;
    },
    responder(r) { const c = pendiente; pendiente = null; if (c.ok) c.ok(r); },
    fallar() { const c = pendiente; pendiente = null; if (c.mal) c.mal(new Error('sin red')); },
    usuario: () => vm.runInContext('currentUser', ctx),
  };
}
const TOKEN = '11111111-2222-3333-4444-555555555555';
const USUARIO = { id: '7', name: 'Encargado Uno', almacenes: ['101'], rol: 'ALMACEN', vistas: ['recepcion', 'conteo'], email: '', verMoneda: false, verIA: false, token: TOKEN };
const evento = () => ({ preventDefault() {} });

// ── La pantalla ──────────────────────────────────────────────────────────────

test('la pantalla conserva lo que el cliente busca por id', () => {
  const ids = ['modalLogin', 'user', 'pass', 'loginError', 'loginBtn', 'loginVer',
    'loginPanelEntrar', 'loginPanelClave', 'accesoLink', 'accesoQuien', 'accesoPedirBtn', 'accesoConCodigo', 'accesoCodigo', 'accesoClave',
    'accesoVer', 'accesoGuardarBtn', 'accesoYaTengo', 'accesoOtro', 'accesoAviso', 'accesoSub', 'accesoPista'];
  for (const id of ids) {
    assert.strictEqual((modal.match(new RegExp('id="' + id + '"', 'g')) || []).length, 1, 'id ' + id);
  }
  assert.match(modal, /<form onsubmit="doLogin\(event\)"/);
  assert.match(modal, /<input id="pass"[^>]*type="password"[^>]*autocomplete="current-password"/);
  assert.match(modal, /<input id="user"[^>]*autocomplete="username"/);
  assert.match(modal, /<label for="user"[^>]*>Usuario o correo<\/label>/);
  assert.match(modal, /<button id="loginBtn" type="submit"/);
  assert.match(modal, /<button type="button" id="loginVer"/, '«Mostrar» no envía el formulario');
  assert.match(modal, /<input id="accesoCodigo"[^>]*inputmode="numeric"[^>]*autocomplete="one-time-code"[^>]*maxlength="6"/);
  assert.match(modal, /<input id="accesoClave"[^>]*type="password"[^>]*autocomplete="new-password"/);
  for (const id of ['accesoVer', 'accesoYaTengo', 'accesoOtro']) assert.match(modal, new RegExp('<button type="button" id="' + id + '"'), id + ' no envía ningún formulario');
});

test('la pantalla arranca oculta y no trae dependencias nuevas', () => {
  const raiz = /<div id="modalLogin" class="([^"]*)"/.exec(modal)[1].split(/\s+/);
  assert.ok(raiz.includes('hidden') && raiz.includes('fixed') && raiz.includes('z-50'));
  assert.ok(!raiz.includes('flex'), 'en la raíz, «flex» pelearía con «hidden»');
  assert.doesNotMatch(modal, /<script[^>]+src=|<link|https?:\/\//, 'ni scripts, ni hojas de estilo, ni direcciones de fuera');
  assert.match(modal, /Plataforma Operativa WMS/);
  assert.match(modal, /Iniciar sesión/);
  // Lo que se lee en la pantalla (sin etiquetas, estilos ni guiones): ninguna cifra del negocio antes de entrar.
  const visible = modal.replace(/<!--[\s\S]*?-->|<script[\s\S]*?<\/script>/g, '').replace(/<[^>]+>/g, ' ');
  assert.doesNotMatch(visible, /\d/, 'sin cifras del negocio antes de entrar');
});

test('la pantalla le pregunta al servidor dos cosas al armarse (si el código está encendido y la dirección para recargar), y no se rompe si no puede', () => {
  const trozos = modal.match(/<\?[\s\S]*?\?>/g) || [];
  assert.strictEqual(trozos.length, 2, 'dos trozos de plantilla');
  assert.strictEqual(trozos[0], "<?= typeof _accesoCodigoActivo_ === 'function' ? _accesoCodigoActivo_() : 'no' ?>");
  assert.ok(modal.includes('data-codigo="' + trozos[0] + '"'));
  // 30/11/2026: la dirección del WMS, para que «No soy esa persona» recargue la página entera. Si el servidor no la sabe, va vacía.
  assert.strictEqual(trozos[1], "<?= typeof _accesoUrl_ === 'function' ? _accesoUrl_() : '' ?>");
  assert.ok(modal.includes('href="' + trozos[1] + '">No soy esa persona: entrar con otro usuario</a>'), 'va de último en el enlace, que nace escondido');
  assert.ok(ocultoAlNacer('accesoLink') && ocultoAlNacer('loginPanelClave') && ocultoAlNacer('accesoConCodigo') && ocultoAlNacer('accesoAviso') && ocultoAlNacer('accesoOtro') && ocultoAlNacer('loginOtro'));
});

test('el enlace «¿Primera vez o se te olvidó la clave?» solo se ve cuando el código está encendido', () => {
  assert.ok(navegador().oculto('accesoLink'), 'sin dato del servidor: oculto');
  assert.ok(navegador({ codigo: 'no' }).oculto('accesoLink'));
  assert.ok(!navegador({ codigo: 'si' }).oculto('accesoLink'));
});

// ── Entrar ───────────────────────────────────────────────────────────────────

test('entrar valida igual que antes: verificarCredenciales(usuario, clave)', () => {
  const n = navegador();
  assert.ok(n.entrar('admin', 'x1'), 'el formulario no recarga la página');
  assert.deepStrictEqual(n.llamadas, [['admin', 'x1']]);
});

test('mientras el servidor contesta, el botón lo dice y no se puede pulsar', () => {
  const n = navegador();
  n.el('loginError').classList.remove('hidden');
  n.entrar('admin', 'x1');
  assert.strictEqual(n.el('loginBtn').disabled, true);
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrando…');
  assert.ok(n.oculto('loginError'), 'el error anterior se quita al volver a intentar');
});

test('clave mala: se dice lo que contestó el servidor y se puede volver a intentar', () => {
  const n = navegador();
  n.el('modalLogin').classList.remove('hidden');
  n.entrar('admin', 'mala');
  n.responder({ success: false, msg: 'Usuario o clave incorrectos.' });
  assert.strictEqual(n.el('loginBtn').disabled, false);
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrar');
  assert.strictEqual(n.el('loginError').innerText, 'Usuario o clave incorrectos.');
  assert.ok(!n.oculto('loginError'));
  assert.ok(!n.oculto('modalLogin'), 'sigue en el acceso');
  assert.strictEqual(n.usuario(), null);
  assert.deepStrictEqual(n.guardado, {}, 'no se guarda nada en la pestaña');
});

test('si el servidor o la red fallan, se dice y no se queda esperando', () => {
  const n = navegador();
  n.entrar('admin', 'x1');
  n.fallar();
  assert.strictEqual(n.el('loginBtn').disabled, false);
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrar');
  assert.strictEqual(n.el('loginError').innerText, 'No se pudo conectar. Intenta de nuevo.');
  assert.ok(!n.oculto('loginError'));
});

test('clave buena: entra, guarda al usuario y quita el acceso', () => {
  const n = navegador();
  n.el('modalLogin').classList.remove('hidden');
  n.entrar('7', 'x1');
  n.responder({ success: true, user: USUARIO });
  assert.ok(n.oculto('modalLogin'));
  assert.strictEqual(n.usuario().id, '7');
  assert.strictEqual(n.el('userName').innerText, 'Encargado Uno');
  assert.strictEqual(n.el('loginBtn').disabled, false);
});

test('«Mostrar» enseña la clave y «Ocultar» la esconde', () => {
  const n = navegador();
  n.correr('loginVerClave');
  assert.strictEqual(n.el('pass').type, 'text');
  assert.strictEqual(n.el('loginVer').innerText, 'Ocultar');
  n.correr('loginVerClave');
  assert.strictEqual(n.el('pass').type, 'password');
  assert.strictEqual(n.el('loginVer').innerText, 'Mostrar');
  n.correr('accesoVerClave');
  assert.strictEqual(n.el('accesoClave').type, 'text', 'la clave nueva tiene su propio «Mostrar»');
  assert.strictEqual(n.el('pass').type, 'password');
});

test('cerrar sesión vuelve al acceso con los campos vacíos y la clave oculta', () => {
  const n = navegador();
  n.entrar('7', 'x1');
  n.responder({ success: true, user: USUARIO });
  n.correr('loginVerClave');
  assert.strictEqual(n.el('pass').type, 'text');
  n.correr('logout');
  assert.ok(!n.oculto('modalLogin'));
  assert.strictEqual(n.el('user').value, '');
  assert.strictEqual(n.el('pass').value, '');
  assert.strictEqual(n.el('pass').type, 'password');
  assert.strictEqual(n.el('loginVer').innerText, 'Mostrar');
  assert.strictEqual(n.usuario(), null);
  assert.ok(!n.oculto('loginPanelEntrar') && n.oculto('loginPanelClave'), 'y en el panel de «Iniciar sesión»');
});

// ── La sesión en la pestaña ──────────────────────────────────────────────────

test('al entrar, el token se guarda en la pestaña; al cerrar sesión se borra y se cierra en el servidor', () => {
  const n = navegador();
  n.entrar('7', 'x1');
  n.responder({ success: true, user: USUARIO });
  assert.deepStrictEqual(n.guardado, { wms_sesion: TOKEN }, 'solo el token: ni la clave ni los datos del usuario');
  n.correr('logout');
  assert.deepStrictEqual(n.guardado, {});
  assert.deepStrictEqual(n.servidor[n.servidor.length - 1], ['accesoCerrarSesion', TOKEN]);
});

test('al refrescar con la sesión viva, entra sin pedir la clave', () => {
  const n = navegador({ token: TOKEN });
  n.el('modalLogin').classList.remove('hidden');
  n.correr('accesoRetomar');
  assert.deepStrictEqual(n.servidor, [['accesoVerificarSesion', TOKEN]]);
  assert.strictEqual(n.el('loginBtn').disabled, true);
  assert.strictEqual(n.el('loginBtn').innerText, 'Comprobando tu sesión…');
  n.responder({ success: true, user: USUARIO });
  assert.strictEqual(n.usuario().id, '7');
  assert.ok(n.oculto('modalLogin'));
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrar');
  assert.deepStrictEqual(n.guardado, { wms_sesion: TOKEN });
  assert.strictEqual(n.llamadas.length, 0, 'no se pidió la clave');
});

test('al refrescar con la sesión vencida, se queda en el acceso y olvida el token', () => {
  const n = navegador({ token: TOKEN });
  n.el('modalLogin').classList.remove('hidden');
  n.correr('accesoRetomar');
  n.responder({ success: false });
  assert.strictEqual(n.usuario(), null);
  assert.ok(!n.oculto('modalLogin'));
  assert.strictEqual(n.el('loginBtn').disabled, false);
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrar');
  assert.deepStrictEqual(n.guardado, {});
  assert.ok(n.oculto('loginError'), 'sin regaño: solo se pide entrar');
});

test('sin token guardado no se le pregunta nada al servidor', () => {
  const n = navegador();
  n.correr('accesoRetomar');
  assert.deepStrictEqual(n.servidor, []);
  assert.strictEqual(n.el('loginBtn').disabled, false);
});

test('si el servidor no contesta al retomar, el acceso queda listo para entrar', () => {
  const n = navegador({ token: TOKEN });
  n.correr('accesoRetomar');
  n.fallar();
  assert.strictEqual(n.el('loginBtn').disabled, false);
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrar');
  assert.strictEqual(n.usuario(), null);
});

test('si la persona ya entró mientras se comprobaba la sesión vieja, la respuesta tardía no la pisa', () => {
  const n = navegador({ token: TOKEN });
  n.correr('accesoRetomar');
  const tardia = n.ctx;   // la comprobación queda pendiente
  vm.runInContext('currentUser = { id: "otro", token: "t-nuevo" };', tardia);
  n.responder({ success: false });
  assert.strictEqual(n.usuario().id, 'otro');
  assert.deepStrictEqual(n.guardado, { wms_sesion: TOKEN }, 'ni borra lo guardado');
});

test('un navegador sin almacenamiento no rompe el acceso: solo se pierde el «refrescar sin salir»', () => {
  const n = navegador();
  vm.runInContext('sessionStorage = { getItem() { throw new Error("bloqueado"); }, setItem() { throw new Error("bloqueado"); }, removeItem() { throw new Error("bloqueado"); } };', n.ctx);
  n.correr('accesoRetomar');
  n.entrar('7', 'x1');
  n.responder({ success: true, user: USUARIO });
  assert.strictEqual(n.usuario().id, '7');
  n.correr('logout');
  assert.strictEqual(n.usuario(), null);
});

// ── El panel «Crea tu clave» ─────────────────────────────────────────────────

test('«¿Primera vez o se te olvidó la clave?» abre el panel con el usuario que ya se había escrito', () => {
  const n = navegador({ codigo: 'si' });
  n.el('user').value = 'uno@prueba.test';
  n.el('loginError').classList.remove('hidden');
  n.correr('accesoPanel', 'clave');
  assert.ok(n.oculto('loginPanelEntrar') && !n.oculto('loginPanelClave'));
  assert.strictEqual(n.el('accesoQuien').value, 'uno@prueba.test');
  assert.ok(n.oculto('loginError'), 'el error de antes no se arrastra');
  assert.ok(n.oculto('accesoConCodigo') && !n.oculto('accesoPedirBtn') && !n.oculto('accesoYaTengo') && n.oculto('accesoOtro'), 'primero solo se pide el código');
  assert.ok(n.oculto('accesoPista') && !n.oculto('accesoSub'));
});

test('pedir el código: llama al servidor con lo escrito y enseña dónde poner el código y la clave nueva', () => {
  const n = navegador({ codigo: 'si' });
  n.correr('accesoPanel', 'clave');
  n.el('accesoQuien').value = '  30 ';
  n.correr('accesoPedirCodigo', evento());
  assert.deepStrictEqual(n.servidor, [['accesoSolicitarCodigo', '30']]);
  assert.strictEqual(n.el('accesoPedirBtn').disabled, true);
  assert.strictEqual(n.el('accesoPedirBtn').innerText, 'Enviando…');
  n.responder({ success: true, msg: 'Si tu correo está registrado, te llegará un código.' });
  assert.strictEqual(n.el('accesoPedirBtn').disabled, false);
  assert.ok(!n.oculto('accesoConCodigo') && n.oculto('accesoPedirBtn') && n.oculto('accesoYaTengo') && !n.oculto('accesoOtro'));
  assert.strictEqual(n.el('accesoAviso').innerText, 'Si tu correo está registrado, te llegará un código.');
  assert.ok(!n.oculto('accesoAviso') && n.oculto('loginError'), 'es un aviso, no un error');
  assert.strictEqual(n.el('accesoCodigo').enfocado, 1, 'el cursor queda en el código');
  assert.ok(!n.oculto('accesoPista') && n.oculto('accesoSub'), 'y se dice qué hacer si no llega');
});

test('pedir el código sin escribir quién, o con el servidor diciendo que no: se dice en rojo y no se avanza', () => {
  const n = navegador({ codigo: 'si' });
  n.correr('accesoPanel', 'clave');
  n.correr('accesoPedirCodigo', evento());
  assert.deepStrictEqual(n.servidor, [], 'sin usuario no se llama al servidor');
  assert.strictEqual(n.el('loginError').innerText, 'Escribe tu correo.');
  n.el('accesoQuien').value = '30';
  n.correr('accesoPedirCodigo', evento());
  n.responder({ success: false, msg: 'Espera un minuto antes de pedir otro código.' });
  assert.strictEqual(n.el('loginError').innerText, 'Espera un minuto antes de pedir otro código.');
  assert.ok(!n.oculto('loginError') && n.oculto('accesoAviso') && n.oculto('accesoConCodigo'));
  n.correr('accesoPedirCodigo', evento());
  n.fallar();
  assert.strictEqual(n.el('loginError').innerText, 'No se pudo conectar. Intenta de nuevo.');
  assert.strictEqual(n.el('accesoPedirBtn').disabled, false);
  assert.strictEqual(n.el('accesoPedirBtn').innerText, 'Enviar código');
});

test('con el código ya pedido, «Entrar» en el campo del usuario no pide otro; «Enviar otro código» sí', () => {
  const n = navegador({ codigo: 'si' });
  n.correr('accesoPanel', 'clave');
  n.el('accesoQuien').value = '30';
  n.correr('accesoPedirCodigo', evento());
  n.responder({ success: true, msg: 'ok' });
  n.correr('accesoPedirCodigo', evento());
  assert.strictEqual(n.servidor.length, 1, 'un código nuevo anularía el que acaba de llegar');
  assert.strictEqual(n.el('accesoCodigo').enfocado, 2);
  n.correr('accesoPedirCodigo', null, true);
  assert.deepStrictEqual(n.servidor[1], ['accesoSolicitarCodigo', '30']);
});

test('«Ya tengo un código» enseña el código y la clave nueva sin pedir nada al servidor', () => {
  const n = navegador({ codigo: 'si' });
  n.correr('accesoPanel', 'clave');
  n.correr('accesoEtapa', true);
  assert.ok(!n.oculto('accesoConCodigo') && n.oculto('accesoYaTengo') && !n.oculto('accesoOtro'));
  assert.deepStrictEqual(n.servidor, []);
});

test('guardar la clave: pide seis números, llama al servidor y entra de una vez', () => {
  const n = navegador({ codigo: 'si' });
  n.el('modalLogin').classList.remove('hidden');
  n.correr('accesoPanel', 'clave');
  n.correr('accesoEtapa', true);
  n.el('accesoQuien').value = '30';
  n.el('accesoCodigo').value = '12 34';
  n.el('accesoClave').value = 'ClaveNueva123';
  n.correr('accesoGuardarClave', evento());
  assert.deepStrictEqual(n.servidor, []);
  assert.strictEqual(n.el('loginError').innerText, 'El código tiene seis números.');
  n.el('accesoCodigo').value = ' 123 456 ';
  n.correr('accesoGuardarClave', evento());
  assert.deepStrictEqual(n.servidor, [['accesoRestablecerClave', '30', '123456', 'ClaveNueva123']]);
  assert.strictEqual(n.el('accesoGuardarBtn').disabled, true);
  assert.strictEqual(n.el('accesoGuardarBtn').innerText, 'Guardando…');
  assert.ok(n.oculto('loginError'));
  n.responder({ success: true, user: USUARIO });
  assert.strictEqual(n.usuario().id, '7');
  assert.ok(n.oculto('modalLogin'));
  assert.deepStrictEqual(n.guardado, { wms_sesion: TOKEN });
  assert.strictEqual(n.el('accesoClave').value, '', 'la clave escrita no se queda en la pantalla');
  assert.strictEqual(n.el('accesoCodigo').value, '');
  assert.strictEqual(n.el('accesoQuien').value, '');
  assert.ok(!n.oculto('loginPanelEntrar') && n.oculto('loginPanelClave'), 'al cerrar sesión se verá «Iniciar sesión»');
});

test('guardar la clave: lo que diga el servidor se dice, y se puede volver a intentar', () => {
  const n = navegador({ codigo: 'si' });
  n.correr('accesoPanel', 'clave');
  n.correr('accesoEtapa', true);
  n.el('accesoQuien').value = '30';
  n.el('accesoCodigo').value = '123456';
  n.el('accesoClave').value = 'corta';
  n.correr('accesoGuardarClave', evento());
  n.responder({ success: false, msg: 'La clave debe tener 8 caracteres o más, con letras y números.' });
  assert.strictEqual(n.el('loginError').innerText, 'La clave debe tener 8 caracteres o más, con letras y números.');
  assert.strictEqual(n.el('accesoGuardarBtn').disabled, false);
  assert.strictEqual(n.el('accesoGuardarBtn').innerText, 'Guardar y entrar');
  assert.strictEqual(n.el('accesoClave').value, 'corta', 'lo escrito se queda para corregirlo');
  assert.strictEqual(n.usuario(), null);
  n.correr('accesoGuardarClave', evento());
  n.fallar();
  assert.strictEqual(n.el('loginError').innerText, 'No se pudo conectar. Intenta de nuevo.');
});

test('«Volver» regresa a «Iniciar sesión» y borra el código y la clave que se habían escrito', () => {
  const n = navegador({ codigo: 'si' });
  n.correr('accesoPanel', 'clave');
  n.correr('accesoEtapa', true);
  n.el('accesoCodigo').value = '123456';
  n.el('accesoClave').value = 'ClaveNueva123';
  n.correr('accesoVerClave');
  n.correr('accesoMensaje', 'algo', false);
  n.correr('accesoPanel', 'entrar');
  assert.ok(!n.oculto('loginPanelEntrar') && n.oculto('loginPanelClave') && n.oculto('accesoConCodigo'));
  assert.strictEqual(n.el('accesoCodigo').value, '');
  assert.strictEqual(n.el('accesoClave').value, '');
  assert.strictEqual(n.el('accesoClave').type, 'password');
  assert.ok(n.oculto('accesoAviso') && n.oculto('loginError') && n.oculto('accesoPista'));
});

test('la pista de «¿No llega?» no dice si el usuario existe: es la misma para todos y no trae cifras', () => {
  assert.ok(modal.includes('<p id="accesoPista" class="hidden mt-1 text-xs text-slate-500">¿No llega? Mira en «no deseado» o avisa a tu encargado.</p>'));
  assert.ok(!modal.includes('pídelo con tu usuario'), 'quien llega nuevo no tiene usuario: el correo tiene que bastar');
  assert.match(modal, /<label for="accesoQuien"[^>]*>Tu correo<\/label>/);
});

// 23/11/2026: cada quien entra a una pantalla que tiene en PermisosVista, y el botón del Dashboard obedece ese permiso.
// Antes todos caían en el Dashboard y su botón se veía siempre: el almacén lo abría sin montos y lo veía vacío.
test('al entrar, cada quien cae en una pantalla permitida; el Dashboard solo si está en sus pantallas', () => {
  const casos = [
    [['recepcion', 'conteo'], 'conteo', true, 'tareas'],
    [['dashboard', 'monitor'], 'dashboard', false, ''],
    [['monitor', 'logistica'], 'logistica', true, 'logistica'],
    [['monitor'], 'monitor', true, ''],
    [['recepcion', 'ciclico'], 'recepcion', true, ''],
  ];
  for (const [vistas, pantalla, sinBoton, carga] of casos) {
    const n = navegador();
    vm.runInContext('__nav = []; __carga = []; nav = function (v) { __nav.push(v); }; ' +
      'cargarMisTareas = function () { __carga.push("tareas"); }; cargarTareasLogistica = function () { __carga.push("logistica"); };', n.ctx);
    n.entrar('7', 'x1');
    n.responder({ success: true, user: Object.assign({}, USUARIO, { vistas }) });
    assert.strictEqual(JSON.stringify(vm.runInContext('__nav', n.ctx)), JSON.stringify([pantalla]), 'con ' + vistas.join(',') + ' entra a ' + pantalla);
    assert.strictEqual(n.oculto('nav-dashboard'), sinBoton, 'con ' + vistas.join(',') + ' el botón del Dashboard ' + (sinBoton ? 'no se ve' : 'se ve'));
    assert.strictEqual(JSON.stringify(vm.runInContext('__carga', n.ctx)), JSON.stringify(carga ? [carga] : []), 'carga lo de su pantalla');
  }
});
