// envoltorio.test.js — El envoltorio del navegador: el token y el reingreso (Fase 0, tanda 2, bloque C; 26/11/2026).
//
// Corre el trozo de verdad de Global_JS.html (entre «El token y el reingreso» y «fin del token y el reingreso») con un
// navegador de mentira: un google.script.run que llama a un servidor inventado aquí y un document con lo justo.
// Qué cuida:
//   - una función que no está en la lista se llama como siempre, sin token;
//   - una que sí está recibe el token de primero, puesto por el envoltorio;
//   - si el servidor dice «Tu sesión venció. Vuelve a entrar.», se abre el acceso ENCIMA y, al entrar la misma persona,
//     la llamada se repite con el token nuevo; la pantalla (el usuario en memoria) no se rehace;
//   - varias llamadas que vencen a la vez esperan un solo reingreso;
//   - si entra otra persona, lo pendiente no se repite a su nombre;
//   - si la persona sale, lo pendiente se suelta; y un error que no es de sesión pasa tal cual.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const PAGINA = fs.readFileSync(path.join(WMS, 'Global_JS.html'), 'utf8');
const BLOQUE = /\/\/ ── El token y el reingreso[\s\S]*?\/\/ ── fin del token y el reingreso/.exec(PAGINA);
const VENCIDA = 'Tu sesión venció. Vuelve a entrar.';
const turno = () => new Promise((r) => setTimeout(r, 5));

function navegador(funcionesConToken) {
  assert.ok(BLOQUE, 'Global_JS.html trae el bloque del token y el reingreso');
  const elementos = {};
  const elemento = (id) => {
    if (!elementos[id]) {
      const clases = new Set(id === 'modalLogin' ? ['hidden'] : []);
      elementos[id] = { id, value: '', innerText: '', readOnly: false, attrs: {}, getAttribute(a) { return this.attrs[a] === undefined ? null : this.attrs[a]; }, classList: {
        add: (c) => clases.add(c), remove: (c) => clases.delete(c), contains: (c) => clases.has(c),
        toggle: (c, si) => ((si === undefined ? !clases.has(c) : si) ? clases.add(c) : clases.delete(c)) } };
    }
    return elementos[id];
  };
  const n = { servidor: {}, llamadas: [], entradas: [], tokensGuardados: [], elemento, traza: [], salidas: 0, demora: 0 };
  const corredor = (ok, mal) => new Proxy({}, { get: (_, nombre) => {
    if (nombre === 'withSuccessHandler') return (f) => corredor(f, mal);
    if (nombre === 'withFailureHandler') return (f) => corredor(ok, f);
    return (...args) => { n.traza.push('sale:' + JSON.stringify(args[args.length - 1])); return setTimeout(() => {
      n.llamadas.push([nombre, JSON.parse(JSON.stringify(args))]);
      n.traza.push('vuelve:' + JSON.stringify(args[args.length - 1]));
      try {
        if (typeof n.servidor[nombre] !== 'function') throw new Error('Script function not found: ' + nombre);
        const r = n.servidor[nombre](...args);
        if (ok) ok(r === undefined ? null : JSON.parse(JSON.stringify(r)));
      } catch (e) { if (mal) mal(e); }
    }, n.demora); };
  } });
  const caja = {
    google: { script: { run: corredor(null, null) } },
    document: { getElementById: elemento },
    accesoToken: (t) => { if (t !== undefined) n.tokensGuardados.push(t); return t || ''; },
    accesoEntrar: (u) => { n.entradas.push(u.id); },
    accesoPanel: () => {}, showLoader: () => {}, setTimeout, Promise, Error, String,
    // Salir, como en la página: suelta lo pendiente, borra el token y deja a nadie dentro.
    logout: () => { n.salidas++; vm.runInContext("accesoSoltarReingreso(); accesoToken(''); currentUser = null;", caja); },
  };
  vm.createContext(caja);
  vm.runInContext('let currentUser = { id: "7", name: "Persona Siete", token: "token-viejo", vistas: ["conteo"] };', caja);
  vm.runInContext(BLOQUE[0], caja);
  (funcionesConToken || []).forEach((f) => vm.runInContext('WMS_CON_TOKEN[' + JSON.stringify(f) + '] = 1;', caja));
  n.correr = (codigo) => vm.runInContext(codigo, caja);
  n.llamar = (nombre, ...args) => { caja.__args = args; return vm.runInContext('runGoogleScript(' + JSON.stringify(nombre) + ', ...__args)', caja); };
  n.usuario = () => JSON.parse(vm.runInContext('JSON.stringify(currentUser)', caja));
  n.accesoAbierto = () => !elemento('modalLogin').classList.contains('hidden');
  n.entra = (u) => { caja.__u = u; vm.runInContext('accesoDespuesDeEntrar(__u)', caja); };
  /** Un servidor con sesiones: solo vale el token que esté en `vivos`. */
  n.conSesiones = (vivos) => {
    n.servidor.guardarAlgo = (token, dato) => { if (!vivos.has(token)) throw new Error(VENCIDA); return { ok: true, dato, token }; };
  };
  return n;
}

test('una función que no está en la lista se llama como siempre, sin token', async () => {
  const n = navegador(['otra']);
  n.servidor.buscar = (texto, n2) => ({ texto, n2 });
  assert.deepStrictEqual(await n.llamar('buscar', 'abc', 3), { texto: 'abc', n2: 3 });
  assert.deepStrictEqual(n.llamadas, [['buscar', ['abc', 3]]]);
});

test('una función de la lista recibe el token de primero, puesto por el envoltorio', async () => {
  const n = navegador(['guardarAlgo']);
  n.conSesiones(new Set(['token-viejo']));
  assert.deepStrictEqual(await n.llamar('guardarAlgo', 'dato'), { ok: true, dato: 'dato', token: 'token-viejo' });
  assert.deepStrictEqual(n.llamadas, [['guardarAlgo', ['token-viejo', 'dato']]]);
  assert.strictEqual(n.accesoAbierto(), false);
});

test('sesión vencida: el acceso se abre encima y, al entrar la misma persona, la llamada se repite con el token nuevo', async () => {
  const n = navegador(['guardarAlgo']);
  const vivos = new Set();                       // el token viejo ya no vale
  n.conSesiones(vivos);
  let resultado = null, error = null;
  const promesa = n.llamar('guardarAlgo', { renglon: 5, cantidad: 12 }).then((r) => { resultado = r; }, (e) => { error = e; });
  await turno();
  assert.strictEqual(n.accesoAbierto(), true, 'se abrió el acceso');
  assert.strictEqual(n.elemento('loginTitulo').innerText, 'Tu sesión venció');
  assert.match(n.elemento('loginSub').innerText, /seguir donde estabas/);
  assert.strictEqual(n.elemento('user').value, '7', 'con su usuario ya puesto');
  assert.strictEqual(n.elemento('user').readOnly, true, 'y FIJO: no se puede cambiar');
  assert.strictEqual(n.elemento('loginOtro').classList.contains('hidden'), false, 'se ve «No soy esa persona»');
  assert.strictEqual(resultado, null, 'la llamada espera');
  vivos.add('token-nuevo');
  n.entra({ id: '7', name: 'Persona Siete', token: 'token-nuevo', vistas: ['conteo', 'recepcion'] });
  await promesa;
  assert.strictEqual(error, null);
  assert.deepStrictEqual(resultado, { ok: true, dato: { renglon: 5, cantidad: 12 }, token: 'token-nuevo' }, 'se repitió con el mismo dato y el token nuevo');
  assert.strictEqual(n.accesoAbierto(), false, 'el acceso se cerró');
  assert.strictEqual(n.elemento('loginTitulo').innerText, 'Iniciar sesión', 'y vuelve a su título de siempre');
  assert.strictEqual(n.elemento('user').readOnly, false, 'el usuario deja de estar fijo');
  assert.strictEqual(n.elemento('loginOtro').classList.contains('hidden'), true, 'y «No soy esa persona» se esconde');
  assert.deepStrictEqual(n.usuario(), { id: '7', name: 'Persona Siete', token: 'token-nuevo', vistas: ['conteo'] }, 'la pantalla no se rehízo: solo cambió el token');
  assert.deepStrictEqual(n.entradas, [], 'no se entró de cero');
  assert.deepStrictEqual(n.tokensGuardados, ['token-nuevo'], 'y el token nuevo quedó guardado para el refrescar');
  assert.deepStrictEqual(n.llamadas.map((l) => l[1][0]), ['token-viejo', 'token-nuevo']);
});

test('varias llamadas que vencen a la vez: una sola pantalla de acceso, y se repiten en orden, de una en una y una sola vez', async () => {
  const n = navegador(['guardarAlgo']);
  const vivos = new Set();
  n.conSesiones(vivos);
  n.demora = 3;                                    // el servidor tarda: si salieran todas a la vez, se vería en la traza
  const promesas = [1, 2, 3].map((i) => n.llamar('guardarAlgo', i));
  await new Promise((r) => setTimeout(r, 30));
  assert.strictEqual(n.accesoAbierto(), true);
  assert.strictEqual(n.llamadas.length, 3, 'las tres vencieron');
  // Con el acceso abierto, lo que la persona alcance a disparar NO sale al servidor: se pone a la cola, detrás.
  promesas.push(n.llamar('guardarAlgo', 4));
  await new Promise((r) => setTimeout(r, 20));
  assert.strictEqual(n.llamadas.length, 3, 'la cuarta no salió: espera en la cola');
  n.traza.length = 0;
  vivos.add('token-nuevo');
  n.entra({ id: '7', token: 'token-nuevo' });
  // Mientras se repite lo pendiente, lo nuevo también va detrás.
  promesas.push(n.llamar('guardarAlgo', 5));
  assert.deepStrictEqual((await Promise.all(promesas)).map((r) => r.dato), [1, 2, 3, 4, 5]);
  assert.deepStrictEqual(n.traza, ['sale:1', 'vuelve:1', 'sale:2', 'vuelve:2', 'sale:3', 'vuelve:3', 'sale:4', 'vuelve:4', 'sale:5', 'vuelve:5'],
    'en el orden en que llegaron, y cada una sale cuando la anterior volvió');
  assert.strictEqual(n.llamadas.length, 8, 'tres que vencieron y cinco repetidas, cada una una sola vez');
  assert.strictEqual(n.correr('accesoReingreso'), null, 'al terminar no queda nada pendiente');
  // Y lo que venga después sale directo, como siempre.
  assert.strictEqual((await n.llamar('guardarAlgo', 6)).dato, 6);
});

test('si entra otra persona, lo pendiente no se repite a su nombre: entra de cero', async () => {
  const n = navegador(['guardarAlgo']);
  const vivos = new Set();
  n.conSesiones(vivos);
  let error = null;
  const promesa = n.llamar('guardarAlgo', 'dato de la 7').catch((e) => { error = e; });
  await turno();
  vivos.add('token-de-otra');
  n.entra({ id: '9', name: 'Persona Nueve', token: 'token-de-otra' });
  await promesa;
  assert.match(String(error && error.message), /Entró otra persona/);
  assert.strictEqual(n.salidas, 1, 'la pantalla se limpia como al salir: nada de la persona anterior queda a la vista');
  assert.deepStrictEqual(n.entradas, ['9'], 'la otra persona entra de cero');
  assert.strictEqual(n.llamadas.length, 1, 'la llamada de la primera no se repitió');
  assert.strictEqual(n.elemento('user').readOnly, false);
});

test('«No soy esa persona»: suelta lo pendiente, limpia la pantalla y dice si hay adónde recargar', async () => {
  const n = navegador(['guardarAlgo']);
  n.conSesiones(new Set());
  const errores = [];
  const promesas = [1, 2].map((i) => n.llamar('guardarAlgo', i).catch((e) => { errores.push(String(e.message)); }));
  await turno();
  assert.strictEqual(n.accesoAbierto(), true);
  // Sin dirección adonde recargar (el servidor no la supo): se queda en el acceso limpio y el enlace no navega.
  assert.strictEqual(n.correr('accesoOtraPersona()'), false);
  await Promise.all(promesas);
  assert.deepStrictEqual(errores, ['Entró otra persona: lo que estaba a medias no se guardó.', 'Entró otra persona: lo que estaba a medias no se guardó.']);
  assert.strictEqual(n.salidas, 1);
  assert.strictEqual(n.correr('currentUser'), null, 'nadie queda dentro');
  assert.deepStrictEqual([n.elemento('loginTitulo').innerText, n.elemento('user').readOnly, n.elemento('loginOtro').classList.contains('hidden')], ['Iniciar sesión', false, true]);
  assert.strictEqual(n.llamadas.length, 2, 'nada se repitió');
  // Con la dirección del WMS en el enlace, deja que el enlace recargue la página entera.
  n.elemento('loginOtroEnlace').attrs.href = 'https://script.google.com/macros/s/de-prueba/exec';
  assert.strictEqual(n.correr('accesoOtraPersona()'), true);
  n.elemento('loginOtroEnlace').attrs.href = 'no';
  assert.strictEqual(n.correr('accesoOtraPersona()'), false, 'algo que no es una dirección no cuenta');
});

test('si el token nuevo tampoco vale, sale el error: no se queda pidiendo la clave en círculo', async () => {
  const n = navegador(['guardarAlgo']);
  n.conSesiones(new Set());
  let error = null;
  const promesa = n.llamar('guardarAlgo', 1).catch((e) => { error = e; });
  await turno();
  n.entra({ id: '7', token: 'token-que-tampoco' });
  await promesa;
  assert.match(String(error && error.message), /Tu sesión venció/);
  assert.strictEqual(n.llamadas.length, 2);
  assert.strictEqual(n.accesoAbierto(), false, 'por esa llamada no se vuelve a pedir la clave: nunca en bucle');
  assert.strictEqual(n.correr('accesoReingreso'), null);
});

test('si la persona sale con algo pendiente, se suelta; y un error que no es de sesión pasa tal cual', async () => {
  const n = navegador(['guardarAlgo', 'fallar']);
  n.conSesiones(new Set());
  let error = null;
  const promesa = n.llamar('guardarAlgo', 1).catch((e) => { error = e; });
  await turno();
  n.correr('accesoSoltarReingreso()');
  await promesa;
  assert.match(String(error && error.message), /Saliste del WMS/);
  assert.strictEqual(n.elemento('loginTitulo').innerText, 'Iniciar sesión');
  n.correr('accesoSoltarReingreso()');           // sin nada pendiente no hace nada
  n.servidor.fallar = () => { throw new Error('Tarea cerrada. No se pueden guardar cambios.'); };
  await assert.rejects(n.llamar('fallar'), /Tarea cerrada/);
  assert.strictEqual(n.accesoAbierto(), true, 'el acceso sigue como lo dejó la sesión vencida; el otro error no lo tocó');
});

test('sin nadie dentro (la página recién cargada), una llamada que pide sesión falla y ya: no abre el reingreso ni toca el acceso', async () => {
  // El error del 30/11/2026: «Recepción» pedía las sucursales al cargar la página; el envoltorio lo tomó por una sesión
  // vencida, cambió el título del acceso y, cuando la persona entró, la trató como «otra persona».
  const n = navegador(['guardarAlgo']);
  n.conSesiones(new Set());
  n.correr('currentUser = null');
  await assert.rejects(n.llamar('guardarAlgo', 1), /Tu sesión venció/);
  assert.strictEqual(n.accesoAbierto(), false, 'el envoltorio no abrió el acceso');
  assert.strictEqual(n.elemento('loginTitulo').innerText, '', 'ni le cambió el título');
  assert.deepStrictEqual(n.llamadas, [['guardarAlgo', ['', 1]]], 'la llamada salió una vez, sin token, y no se repitió');
  // Y entrar después es entrar de cero, sin el mensaje de «otra persona».
  n.entra({ id: '7', token: 'token-nuevo' });
  assert.deepStrictEqual(n.entradas, ['7']);
});

test('«Recepción» no pide las sucursales antes de que alguien entre; las pide initData, ya con la persona dentro', async () => {
  const recepcion = fs.readFileSync(path.join(WMS, 'JS_Recepcion.html'), 'utf8');
  const funcion = /function initRecepcion\(\) \{[\s\S]*?\r?\n    \}\r?\n/.exec(recepcion);
  assert.ok(funcion, 'JS_Recepcion.html trae initRecepcion');
  const pedidas = [];
  const caja = { runGoogleScript: (nombre) => { pedidas.push(nombre); return Promise.resolve([{ id: '101', nombre: 'Sucursal de prueba' }]); },
    console: { log: () => {}, error: () => {} }, setTimeout, Promise };
  vm.createContext(caja);
  vm.runInContext('let currentUser = null; let cacheSucursales = [];\n' + funcion[0], caja);
  vm.runInContext('initRecepcion()', caja);
  assert.deepStrictEqual(pedidas, [], 'sin nadie dentro no pide nada');
  vm.runInContext('currentUser = { id: "7", token: "t" }; initRecepcion()', caja);
  await turno();
  assert.deepStrictEqual(pedidas, ['getSucursalesVirtuales'], 'con la persona dentro, sí');
  assert.strictEqual(vm.runInContext('cacheSucursales.length', caja), 1, 'y la lista queda cargada');
  assert.match(PAGINA, /function initData\(\) \{[\s\S]{0,400}initRecepcion\(\);/, 'initData (que corre al entrar) llama a initRecepcion');
});

test('las dos entradas del acceso pasan por accesoDespuesDeEntrar, y salir suelta lo pendiente', () => {
  const login = fs.readFileSync(path.join(WMS, 'Modal_Login.html'), 'utf8');
  assert.match(PAGINA, /if \(r && r\.success\) \{\s*accesoDespuesDeEntrar\(r\.user\);/, '«Entrar»');
  assert.match(login, /accesoDespuesDeEntrar\(r\.user\);/, '«Guardar y entrar», con la clave nueva');
  assert.ok(!/accesoEntrar\(r\.user\)/.test(login), 'ya no entra de cero directamente');
  assert.match(PAGINA, /accesoSoltarReingreso\(\);[^\n]*\n\s*accesoToken\(''\);/, 'salir suelta lo pendiente');
  assert.match(login, /id="loginTitulo"/);
  assert.match(login, /id="loginSub"/);
  assert.match(login, /<p id="loginOtro" class="hidden[^"]*">\s*<a id="loginOtroEnlace" onclick="return accesoOtraPersona\(\)"[^>]*\s+href="<\?= typeof _accesoUrl_ === 'function' \? _accesoUrl_\(\) : '' \?>"/,
    '«No soy esa persona»: escondido, con la dirección que da el servidor, y pasa por accesoOtraPersona');
  const indice = fs.readFileSync(path.join(WMS, 'Index.html'), 'utf8');
  assert.match(indice, /<base target="_top">/, 'los enlaces de la página navegan la ventana entera: así el enlace la recarga');
});
