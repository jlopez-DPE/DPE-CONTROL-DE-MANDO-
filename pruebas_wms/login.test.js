// login.test.js — La pantalla de acceso del WMS (Modal_Login.html) y lo que hace doLogin/logout (Global_JS.html).
//
// Paso 1 del acceso (18/11/2026): cambió la pantalla, no cómo se valida. Estas pruebas cuidan las dos cosas:
//   - que la pantalla nueva conserve lo que Global_JS busca por id y no traiga dependencias nuevas;
//   - que entrar siga llamando verificarCredenciales(usuario, clave), que el botón diga «Entrando…» mientras espera,
//     y que un fallo del servidor o de la red se diga en vez de dejar la pantalla esperando.
// Ejecuta el código de verdad del cliente con un `document` y un `google.script.run` de mentira. No toca la hoja de usuarios.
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

/** Un navegador de mentira: elementos por id que recuerdan lo que se les pone, y un servidor que contesta cuando se le dice. */
function navegador() {
  const elementos = {};
  const elemento = (id) => (elementos[id] = elementos[id] || {
    id, value: '', innerText: '', innerHTML: '', type: 'password', disabled: false, dataset: {},
    clases: new Set(id === 'modalLogin' || id === 'loginError' ? ['hidden'] : []),
    get classList() {
      const c = this.clases;
      return { add: (x) => c.add(x), remove: (x) => c.delete(x), contains: (x) => c.has(x), toggle: (x, f) => ((f === undefined ? !c.has(x) : f) ? c.add(x) : c.delete(x)) };
    },
    addEventListener() {},
  });
  const llamadas = [];
  let pendiente = null;
  const cadena = () => {
    const c = {
      ok: null, mal: null,
      withSuccessHandler(f) { c.ok = f; return c; },
      withFailureHandler(f) { c.mal = f; return c; },
      verificarCredenciales(u, p) { llamadas.push([...arguments]); pendiente = c; },
    };
    return c;
  };
  const ctx = vm.createContext({
    console: { log() {}, warn() {}, error() {} },
    document: { getElementById: elemento, querySelectorAll: () => [], addEventListener() {} },
    google: { script: { get run() { return cadena(); } } },
    setTimeout: () => 0,
  });
  vm.runInContext(guion(modal) + '\n' + guion(globalJs), ctx, { filename: 'cliente-wms' });
  // Lo que pasa después de entrar (cargar datos, abrir el tablero) no es de esta prueba.
  vm.runInContext('initData = function () {}; nav = function () {};', ctx);
  return {
    el: elemento, llamadas, ctx,
    entrar(usuario, clave) {
      elemento('user').value = usuario; elemento('pass').value = clave;
      let evitado = false;
      vm.runInContext('doLogin', ctx)({ preventDefault() { evitado = true; } });
      return evitado;
    },
    responder(r) { const c = pendiente; pendiente = null; c.ok(r); },
    fallar() { const c = pendiente; pendiente = null; c.mal(new Error('sin red')); },
    usuario: () => vm.runInContext('currentUser', ctx),
  };
}
const USUARIO = { id: '7', name: 'Encargado Uno', almacenes: ['101'], rol: 'ALMACEN', vistas: ['recepcion', 'conteo'], email: '', verMoneda: false, verIA: false, token: 't' };

test('la pantalla conserva lo que el cliente busca por id', () => {
  for (const id of ['modalLogin', 'user', 'pass', 'loginError', 'loginBtn', 'loginVer']) {
    assert.strictEqual((modal.match(new RegExp('id="' + id + '"', 'g')) || []).length, 1, 'id ' + id);
  }
  assert.match(modal, /<form onsubmit="doLogin\(event\)"/);
  assert.match(modal, /<input id="pass"[^>]*type="password"[^>]*autocomplete="current-password"/);
  assert.match(modal, /<input id="user"[^>]*autocomplete="username"/);
  assert.match(modal, /<button id="loginBtn" type="submit"/);
  assert.match(modal, /<button type="button" id="loginVer"/, '«Mostrar» no envía el formulario');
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
  assert.ok(n.el('loginError').classList.contains('hidden'), 'el error anterior se quita al volver a intentar');
});

test('clave mala: se dice lo que contestó el servidor y se puede volver a intentar', () => {
  const n = navegador();
  n.el('modalLogin').classList.remove('hidden');
  n.entrar('admin', 'mala');
  n.responder({ success: false, msg: 'Contraseña incorrecta.' });
  assert.strictEqual(n.el('loginBtn').disabled, false);
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrar');
  assert.strictEqual(n.el('loginError').innerText, 'Contraseña incorrecta.');
  assert.ok(!n.el('loginError').classList.contains('hidden'));
  assert.ok(!n.el('modalLogin').classList.contains('hidden'), 'sigue en el acceso');
  assert.strictEqual(n.usuario(), null);
});

test('si el servidor o la red fallan, se dice y no se queda esperando', () => {
  const n = navegador();
  n.entrar('admin', 'x1');
  n.fallar();
  assert.strictEqual(n.el('loginBtn').disabled, false);
  assert.strictEqual(n.el('loginBtn').innerText, 'Entrar');
  assert.strictEqual(n.el('loginError').innerText, 'No se pudo conectar. Intenta de nuevo.');
  assert.ok(!n.el('loginError').classList.contains('hidden'));
});

test('clave buena: entra, guarda al usuario y quita el acceso', () => {
  const n = navegador();
  n.el('modalLogin').classList.remove('hidden');
  n.entrar('7', 'x1');
  n.responder({ success: true, user: USUARIO });
  assert.ok(n.el('modalLogin').classList.contains('hidden'));
  assert.strictEqual(n.usuario().id, '7');
  assert.strictEqual(n.el('userName').innerText, 'Encargado Uno');
  assert.strictEqual(n.el('loginBtn').disabled, false);
});

test('«Mostrar» enseña la clave y «Ocultar» la esconde', () => {
  const n = navegador();
  const ver = vm.runInContext('loginVerClave', n.ctx);
  ver();
  assert.strictEqual(n.el('pass').type, 'text');
  assert.strictEqual(n.el('loginVer').innerText, 'Ocultar');
  ver();
  assert.strictEqual(n.el('pass').type, 'password');
  assert.strictEqual(n.el('loginVer').innerText, 'Mostrar');
});

test('cerrar sesión vuelve al acceso con los campos vacíos y la clave oculta', () => {
  const n = navegador();
  n.entrar('7', 'x1');
  n.responder({ success: true, user: USUARIO });
  vm.runInContext('loginVerClave', n.ctx)();
  assert.strictEqual(n.el('pass').type, 'text');
  vm.runInContext('logout', n.ctx)();
  assert.ok(!n.el('modalLogin').classList.contains('hidden'));
  assert.strictEqual(n.el('user').value, '');
  assert.strictEqual(n.el('pass').value, '');
  assert.strictEqual(n.el('pass').type, 'password');
  assert.strictEqual(n.el('loginVer').innerText, 'Mostrar');
  assert.strictEqual(n.usuario(), null);
});
