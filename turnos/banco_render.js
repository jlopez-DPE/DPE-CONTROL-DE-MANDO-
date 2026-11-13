// banco_render.js - La captura a ciegas de la mini app (corte 2, F7) con un DOM de mentira.
//   node turnos/banco_render.js
// Ejecuta el captura.js REAL (el que sirve /app/captura.js) sobre una página de conteo armada aquí, con fetch,
// Telegram y vibración simulados: el contador, abrir un producto, guardar por línea, el verde solo cuando el
// servidor confirma, el siguiente sin contar, el rojo y el reintento, los ceros, finalizar con lo que falta, el panel,
// el MainButton y el BackButton, el tema de Telegram, la decisión de la diferencia; y la navegación (21/10): atrás en todas las
// pantallas, y cada botón del bot abre la pantalla que dice rutas.json (comprobaciones estáticas sobre plantillas, miniapp.py y servicio.py).
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

let fallas = 0;
function debe(cond, msg) { console.log((cond ? '  ok  ' : '  FALLO: ') + msg); if (!cond) fallas++; }

// ── un DOM de mentira con lo que usa captura.js ───────────────────────────────
function Elemento(tag, attrs) {
  this.tagName = tag.toUpperCase(); this.attrs = Object.assign({}, attrs || {}); this.children = []; this.parentNode = null;
  this._escuchas = {}; this.style = { setProperty(k, v) { this[k] = v; } }; this.value = this.attrs.value || ''; this.disabled = false; this.checked = false;
  this.files = []; this.scrolls = 0; this.focos = 0; this.submits = 0; this.innerHTML = ''; this.textContent = this.attrs._texto || '';
  const el = this;
  this.classList = {
    add(...cs) { cs.forEach((c) => { if (!el._clases().includes(c)) el.attrs.class = (el.attrs.class ? el.attrs.class + ' ' : '') + c; }); },
    remove(...cs) { el.attrs.class = el._clases().filter((c) => !cs.includes(c)).join(' '); },
    contains(c) { return el._clases().includes(c); },
    toggle(c, si) { const on = si === undefined ? !el._clases().includes(c) : !!si; if (on) this.add(c); else this.remove(c); return on; },
  };
}
Elemento.prototype._clases = function () { return (this.attrs.class || '').split(/\s+/).filter(Boolean); };
Object.defineProperty(Elemento.prototype, 'className', { get() { return this.attrs.class || ''; }, set(v) { this.attrs.class = String(v); } });
Elemento.prototype.getAttribute = function (k) { return k in this.attrs ? String(this.attrs[k]) : null; };
Elemento.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
Elemento.prototype.appendChild = function (c) { c.parentNode = this; this.children.push(c); return c; };
Elemento.prototype.addEventListener = function (t, f) { (this._escuchas[t] = this._escuchas[t] || []).push(f); };
Elemento.prototype.disparar = function (t, ev) { (this._escuchas[t] || []).forEach((f) => f(Object.assign({ preventDefault() {} }, ev || {}))); };
Elemento.prototype.focus = function () { this.focos++; this.ownerDocument.activeElement = this; };
Elemento.prototype.scrollIntoView = function () { this.scrolls++; };
Elemento.prototype.submit = function () { this.submits++; };
Elemento.prototype.todos = function () { const out = []; (function rec(n) { n.children.forEach((c) => { out.push(c); rec(c); }); })(this); return out; };
function coincide(el, simple) {
  // tag#id.clase[attr][attr="v"]
  const re = /^([a-z]*)((?:[#.][\w-]+|\[[\w-]+(?:="[^"]*")?\])*)$/i;
  const m = re.exec(simple); if (!m) throw new Error('selector raro: ' + simple);
  if (m[1] && el.tagName !== m[1].toUpperCase()) return false;
  const partes = m[2].match(/[#.][\w-]+|\[[\w-]+(?:="[^"]*")?\]/g) || [];
  return partes.every((p) => {
    if (p[0] === '#') return el.attrs.id === p.slice(1);
    if (p[0] === '.') return el._clases().includes(p.slice(1));
    const a = /^\[([\w-]+)(?:="([^"]*)")?\]$/.exec(p);
    return a[2] === undefined ? (a[1] in el.attrs) : String(el.attrs[a[1]]) === a[2];
  });
}
function selecciona(raiz, selector) {
  return selector.split(',').map((s) => s.trim()).flatMap((sel) => {
    const pasos = sel.split(/\s+/);
    let candidatos = raiz.todos().filter((e) => coincide(e, pasos[0]));
    for (let i = 1; i < pasos.length; i++) candidatos = candidatos.flatMap((c) => c.todos().filter((e) => coincide(e, pasos[i])));
    return candidatos;
  }).filter((e, i, arr) => arr.indexOf(e) === i);
}
Elemento.prototype.querySelectorAll = function (s) { return selecciona(this, s); };
Elemento.prototype.querySelector = function (s) { return selecciona(this, s)[0] || null; };

function documento() {
  const html = new Elemento('html'), body = new Elemento('body');
  html.appendChild(body);
  const doc = { documentElement: html, body, activeElement: null,
    querySelectorAll: (s) => selecciona(html, s), querySelector: (s) => selecciona(html, s)[0] || null,
    getElementById: (id) => selecciona(html, '#' + id)[0] || null,
    createElement: (t) => { const e = new Elemento(t); e.ownerDocument = doc; return e; } };
  html.ownerDocument = body.ownerDocument = doc;
  return doc;
}
function el(doc, tag, attrs, hijos) { const e = doc.createElement(tag); Object.assign(e.attrs, attrs || {}); if (attrs && attrs.value !== undefined) e.value = attrs.value; if (attrs && attrs._texto) e.textContent = attrs._texto; (hijos || []).forEach((h) => e.appendChild(h)); return e; }

// La página de conteo: 3 productos; el VASO con la caja ×12; la BANDEJA ya guardada con 30.
function paginaConteo(doc) {
  const b = doc.body;
  const fijo = el(doc, 'div', { class: 'fijo' }, [el(doc, 'span', { id: 'contador' }), el(doc, 'span', { id: 'faltan' }), el(doc, 'div', { id: 'barra' }, [el(doc, 'div')]), el(doc, 'input', { id: 'buscar' })]);
  b.appendChild(fijo);
  const form = el(doc, 'form', { 'data-captura-form': '', action: '/app/conteo/REC-1/guardar' });
  b.appendChild(form);
  const prod = (m, nombre, umb, valor, pres) => el(doc, 'div', { class: 'producto', 'data-producto': '', 'data-m': m, 'data-estado': valor === '' ? 'sin_contar' : 'guardado', 'data-buscar': nombre + ' ' + m }, [
    el(doc, 'div', { class: 'p-cab' }, [el(doc, 'div', { class: 'p-nombre', _texto: nombre }), el(doc, 'span', { class: 'p-check' }), el(doc, 'span', { class: 'p-estado etiqueta' })]),
    el(doc, 'div', { class: 'p-cuerpo' }, [
      el(doc, 'button', { 'data-paso': '-1', 'data-para': 'c_' + m }), el(doc, 'input', { name: 'c_' + m, 'data-captura': '', 'data-cuenta': '1', 'data-factor': '1', value: valor }), el(doc, 'button', { 'data-paso': '1', 'data-para': 'c_' + m }),
      ...(pres ? [el(doc, 'button', { 'data-mas-pres': '' }), el(doc, 'div', { class: 'p-pres' }, [el(doc, 'input', { name: 'p_' + m + '_' + pres.id, 'data-captura': '', 'data-cuenta': '1', 'data-factor': String(pres.factor), value: '' })])] : []),
      el(doc, 'div', { class: 'p-total' }, [el(doc, 'b', { _texto: '—' })]), el(doc, 'div', { class: 'p-cero' }), el(doc, 'div', { class: 'p-msj' }), el(doc, 'button', { 'data-guardar': '' }),
    ]),
  ]);
  form.appendChild(prod('1652', 'VASO #7', 'UNIDAD', '', { id: '1653', factor: 12 }));
  form.appendChild(prod('1248', 'BANDEJA #1', 'PAQUETE', '30', null));
  form.appendChild(prod('5000', 'CUCHARA SOPERA', 'PAQUETE', '', null));
  form.appendChild(el(doc, 'button', { id: 'btn-finalizar', type: 'button' }));
  b.appendChild(el(doc, 'div', { id: 'panel-ceros', class: 'panel' }, [el(doc, 'h2', { id: 'panel-titulo' }), el(doc, 'ul', { id: 'lista-ceros' }), el(doc, 'button', { id: 'btn-revisar' }), el(doc, 'button', { id: 'btn-confirmar' })]));
  return form;
}

function telegramFalso(conInit) {
  const t = { initData: conInit ? 'query_id=1&user=%7B%7D' : '', colorScheme: 'dark', themeParams: { bg_color: '#111111', text_color: '#eeeeee', button_color: '#3390ec', button_text_color: '#ffffff', secondary_bg_color: '#1c1c1c', hint_color: '#999999' },
    hapticos: [], expandido: 0, listo: 0, MainButton: { texto: '', visible: false, clicks: [], setText(x) { this.texto = x; return this; }, show() { this.visible = true; return this; }, onClick(f) { this.clicks.push(f); return this; } },
    BackButton: { visible: false, clicks: [], show() { this.visible = true; }, hide() { this.visible = false; }, onClick(f) { this.clicks.push(f); } },
    HapticFeedback: { notificationOccurred(x) { t.hapticos.push(x); } }, expand() { this.expandido++; }, ready() { this.listo++; } };
  return t;
}

function cargar(opciones) {
  const doc = documento();
  const form = paginaConteo(doc);
  const respuestas = [], peticiones = [];
  const ventana = { document: doc, Telegram: opciones.telegram ? { WebApp: opciones.telegram } : undefined, navigator: { vibraciones: [], vibrate(p) { this.vibraciones.push(p); } },
    history: { atras: 0, back() { this.atras++; } }, location: { href: '', assign(u) { this.href = u; } }, console,
    setTimeout: (f, ms) => { ventana.temporizadores.push({ f, ms }); return ventana.temporizadores.length; }, clearTimeout: () => {}, temporizadores: [],
    // Como en el navegador: fetch exige que su this sea window (si no, «Illegal invocation»). El 21/10 esto falló en el celular y el banco no lo vio.
    fetch: async function (url, init) { if (!(this && this.__esVentana === true)) throw new TypeError('Illegal invocation: fetch sin window como this'); peticiones.push({ url, init }); const r = respuestas.length ? respuestas.shift() : { status: 200, json: { ok: true } }; if (r.red) throw new Error('sin red'); return { status: r.status, json: async () => r.json }; },
    FormData: undefined, encodeURIComponent, Promise, Number, String, Math, Array, Object, JSON, isNaN };
  ventana.window = ventana; ventana.__esVentana = true;        // dentro del vm, window es el proxy global: se reconoce por la marca, no por identidad
  vm.createContext(ventana);
  vm.runInContext(fs.readFileSync(path.join(__dirname, 'plantillas', 'app', 'captura.js'), 'utf8'), ventana, { filename: 'captura.js' });
  return { ventana, doc, form, respuestas, peticiones, Captura: ventana.Captura };
}
const tick = () => new Promise((r) => setImmediate(r));
const espera = async (n = 6) => { for (let i = 0; i < n; i++) await tick(); };

(async () => {
  console.log('1. El contador, el producto abierto y la lista');
  let { ventana, doc, respuestas, peticiones, Captura } = cargar({});
  let cap = Captura.iniciar({ urlGuardar: '/app/conteo/REC-1/guardar', urlFinalizar: '/app/conteo/REC-1/finalizar', csrf: 'tok', reintentoMs: 0 });
  const P = (m) => doc.querySelector('[data-m="' + m + '"]');
  debe(doc.getElementById('contador').textContent === '1 de 3 contados' && doc.getElementById('faltan').textContent === 'faltan 2 por contar', 'arranca con «1 de 3 contados» (la bandeja venía guardada) y «faltan 2 por contar»');
  debe(doc.getElementById('barra').querySelector('div').style.width === '33%', 'la barra de avance va al 33 %');
  debe(cap.estado().abierto === '1652' && P('1652').classList.contains('abierto') && !P('1248').classList.contains('abierto') && P('1652').scrolls === 1 && P('1652').querySelector('input').focos === 1,
       'se abre el primer producto sin contar (el VASO), se desplaza hasta él y el campo toma el foco');
  debe(P('1652').querySelector('input').value === '' && P('5000').querySelector('input').value === '', 'ningún campo sin contar viene con un número puesto');
  debe(P('1248').getAttribute('data-estado') === 'guardado' && P('1248').querySelector('.p-estado').textContent === '✓ guardado', 'la bandeja ya guardada se ve «✓ guardado»');
  debe(doc.getElementById('btn-finalizar').getAttribute('aria-disabled') === 'true', 'Finalizar queda desactivado mientras falten productos');
  P('5000').querySelector('.p-cab').disparar('click');
  debe(cap.estado().abierto === '5000' && !P('1652').classList.contains('abierto'), 'tocar otro producto lo abre y cierra el anterior (se cuenta en el orden que uno quiera)');
  doc.getElementById('buscar').value = 'vaso'; doc.getElementById('buscar').disparar('input');
  debe(!P('1652').classList.contains('oculto') && P('1248').classList.contains('oculto') && P('5000').classList.contains('oculto'), 'el buscador filtra por nombre');
  doc.getElementById('buscar').value = '1248'; doc.getElementById('buscar').disparar('input');
  debe(P('1248').classList.contains('oculto') === false && P('1652').classList.contains('oculto'), 'y por código');
  doc.getElementById('buscar').value = ''; doc.getElementById('buscar').disparar('input');

  console.log('\n2. −1 / +1, las presentaciones y el total convertido');
  cap.abrir(cap.productos[0], true);
  const vaso = P('1652'), campoVaso = vaso.querySelector('input[name="c_1652"]');
  vaso.querySelector('button[data-paso="1"]').disparar('click'); vaso.querySelector('button[data-paso="1"]').disparar('click');
  debe(campoVaso.value === '2' && vaso.querySelector('.p-total b').textContent === '2', '+1 dos veces: 2, y el total lo dice');
  vaso.querySelector('button[data-paso="-1"]').disparar('click'); vaso.querySelector('button[data-paso="-1"]').disparar('click'); vaso.querySelector('button[data-paso="-1"]').disparar('click');
  debe(campoVaso.value === '0' && vaso.classList.contains('cero'), '−1 no baja de cero, y en cero aparece el aviso suave');
  vaso.querySelector('button[data-mas-pres]').disparar('click');
  debe(vaso.querySelector('.p-pres').classList.contains('abierta'), '«Agregar suelto en otras presentaciones» abre la caja');
  campoVaso.value = '39'; campoVaso.disparar('input');
  const caja = vaso.querySelector('input[name="p_1652_1653"]'); caja.value = '1'; caja.disparar('input');
  debe(vaso.querySelector('.p-total b').textContent === '51' && !vaso.classList.contains('cero'), '39 + 1 caja de 12 = 51 en la unidad del master');
  debe(cap.estado().contados === 2, 'tecleado cuenta como contado en el contador (2 de 3), aunque no esté guardado');

  console.log('\n3. Guardar: el verde solo cuando el servidor confirma; el siguiente sin contar');
  respuestas.push({ status: 200, json: { ok: true, guardadas: ['1652'], contados: 2, total: 3, ceros: [] } });
  let r = await cap.guardar(cap.productos[0]); await espera();
  const pet = peticiones[peticiones.length - 1];
  debe(r.ok && pet.url === '/app/conteo/REC-1/guardar' && pet.init.method === 'POST' && pet.init.headers['X-Requested-With'] === 'fetch' && pet.init.body === 'csrf=tok&c_1652=39&p_1652_1653=1',
       'manda solo esa línea (sus campos y el csrf) al endpoint de guardar avance, con X-Requested-With: fetch');
  debe(vaso.classList.contains('guardado') && vaso.classList.contains('flash-ok') && vaso.querySelector('.p-check').textContent === '✓' && vaso.querySelector('.p-estado').textContent === '✓ guardado',
       'con el ok del servidor: verde (0.5 s), check y «✓ guardado»');
  debe(ventana.temporizadores.some((t) => t.ms === 500), 'el verde dura 0.5 s');
  debe(cap.estado().abierto === '5000' && P('5000').scrolls >= 1, 'se abre el siguiente sin contar (la cuchara) y la pantalla se desplaza hasta él');
  debe(ventana.navigator.vibraciones.length === 1 && String(ventana.navigator.vibraciones[0]) === '30', 'fuera de Telegram vibra con navigator.vibrate (corto = guardado)');
  debe(doc.getElementById('contador').textContent === '2 de 3 contados', 'el contador: 2 de 3');

  console.log('\n4. Si falla: rojo, «no se guardó», reintento; una validación del servidor no se reintenta');
  const cuchara = P('5000'), campoCuchara = cuchara.querySelector('input');
  campoCuchara.value = '4'; campoCuchara.disparar('input');
  respuestas.push({ red: true });
  r = await cap.guardar(cap.productos[2]); await espera();
  debe(!r.ok && cuchara.classList.contains('sin-guardar') && cuchara.querySelector('.p-msj').textContent.startsWith('no se guardó') && cap.estado().pendientes.includes('5000'),
       'sin red: la línea queda en rojo «sin guardar» y pendiente de reenviar');
  debe(String(ventana.navigator.vibraciones[ventana.navigator.vibraciones.length - 1]) === '60,40,60', 'y vibra distinto (error)');
  const reintento = ventana.temporizadores.filter((t) => t.ms === 0).pop();
  debe(!!reintento, 'queda programado el reintento');
  respuestas.push({ status: 200, json: { ok: true } });
  reintento.f(); await espera();
  debe(cuchara.classList.contains('guardado') && !cap.estado().pendientes.length, 'el reintento la guarda y la línea pasa a verde');
  campoCuchara.value = '-3'; campoCuchara.disparar('input');
  r = await cap.guardar(cap.productos[2]);
  debe(!r.ok && r.validacion && cuchara.classList.contains('sin-guardar') && peticiones.length === 3, 'una cantidad negativa se rechaza aquí sin mandarla');
  campoCuchara.value = '4'; campoCuchara.disparar('input');
  respuestas.push({ status: 400, json: { ok: false, error: 'CUCHARA: la cantidad no es válida.' } });
  r = await cap.guardar(cap.productos[2]); await espera();
  debe(!r.ok && cuchara.querySelector('.p-msj').textContent === 'CUCHARA: la cantidad no es válida.' && !cap.estado().pendientes.includes('5000'), 'un error de validación del servidor se muestra tal cual y no se reintenta solo');

  console.log('\n5. Ceros y olvidos: vacío no deja finalizar; el panel con los ceros; la pantalla no mira el esperado');
  campoCuchara.value = ''; campoCuchara.disparar('input');
  r = await cap.finalizar(); await espera();
  debe(!r.ok && r.faltan === 1 && cap.estado().abierto === '5000' && doc.getElementById('faltan').textContent.startsWith('faltan 1 por contar') && !doc.getElementById('panel-ceros').classList.contains('abierto'),
       'con un producto vacío, Finalizar no abre el panel: lleva al primero vacío y dice «faltan 1 por contar»');
  campoCuchara.value = '0'; campoCuchara.disparar('input');
  debe(cuchara.classList.contains('cero') && cuchara.querySelector('.p-cero') !== null, 'un cero muestra el aviso suave en la misma línea, sin ventana');
  respuestas.push({ status: 200, json: { ok: true, ceros: ['5000'] } });
  await cap.guardar(cap.productos[2]); await espera();
  debe(cuchara.classList.contains('guardado') && cuchara.querySelector('.p-estado').textContent === '✓ guardado · en cero', 'guardado en cero: verde igual (el verde es «guardado», no «correcto») y el estado lo dice');
  r = await cap.finalizar().catch((e) => ({ ok: false, excepcion: String(e && e.stack || e) })); await espera();
  debe(r.ok && r.ceros === 1 && doc.getElementById('panel-ceros').classList.contains('abierto') && doc.getElementById('lista-ceros').innerHTML.includes('CUCHARA SOPERA') && doc.getElementById('panel-titulo').textContent === '1 producto en cero',
       'con todo contado, una sola confirmación con la lista de los productos en cero');
  doc.getElementById('btn-revisar').disparar('click');
  debe(!doc.getElementById('panel-ceros').classList.contains('abierto') && cap.estado().abierto === '5000', '«Volver a revisarlos» cierra el panel y abre el primero en cero');
  await cap.finalizar(); await espera();
  doc.getElementById('btn-confirmar').disparar('click');
  const form = doc.querySelector('form[data-captura-form]');
  debe(form.submits === 1 && form.getAttribute('action') === '/app/conteo/REC-1/finalizar', '«Confirmar» manda el formulario entero a finalizar');
  // El cero se detecta solo por lo tecleado: dos páginas idénticas salvo un dato que la pantalla NO tiene (el stock) dan lo mismo.
  const a = cargar({}), b = cargar({});
  const ca = a.Captura.iniciar({ csrf: 't', reintentoMs: 0 }), cb = b.Captura.iniciar({ csrf: 't', reintentoMs: 0 });
  a.doc.querySelector('input[name="c_1652"]').value = '0'; a.doc.querySelector('input[name="c_1652"]').disparar('input');
  b.doc.querySelector('input[name="c_1652"]').value = '0'; b.doc.querySelector('input[name="c_1652"]').disparar('input');
  debe(JSON.stringify(ca.estado().ceros) === JSON.stringify(cb.estado().ceros) && ca.estado().ceros[0] === '1652' && !fs.readFileSync(path.join(__dirname, 'plantillas', 'app', 'captura.js'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '').match(/esperado|stock|snapshot/i),
       'la advertencia de cero sale ante cualquier cero y captura.js no conoce ni el esperado ni el stock');

  console.log('\n6. Dentro de Telegram: MainButton, BackButton, tema y vibración háptica');
  const tg = telegramFalso(true);
  ({ ventana, doc, respuestas, peticiones, Captura } = cargar({ telegram: tg }));
  const t = Captura.tema();
  debe(t && t.puestos === 6 && doc.documentElement.style['--fondo'] === '#111111' && doc.documentElement.getAttribute('data-tema') === 'oscuro' && doc.documentElement.classList.contains('en-telegram') && tg.expandido === 1,
       'el tema toma los themeParams de Telegram, marca el esquema oscuro, la clase en-telegram y expande la app');
  cap = Captura.iniciar({ urlGuardar: '/g', urlFinalizar: '/f', csrf: 't', textoFinalizar: 'Finalizar conteo', reintentoMs: 0 });
  debe(tg.MainButton.visible && tg.MainButton.texto === 'Guardar y siguiente' && tg.MainButton.clicks.length === 1 && tg.BackButton.clicks.length === 0,
       'con un producto abierto el MainButton dice «Guardar y siguiente»; la captura no toca el BackButton (es de la navegación)');
  const nav = Captura.navegacion({ atras: '/app/recepcion/REC-1' });
  debe(nav.nativo && tg.BackButton.visible && tg.BackButton.clicks.length === 1, 'Captura.navegacion con «atrás» muestra el BackButton nativo');
  tg.BackButton.clicks[0]();
  debe(ventana.location.href === '/app/recepcion/REC-1' && ventana.history.atras === 0, 'el BackButton va a la dirección «atrás» de la pantalla (la ficha), no al historial');
  doc.querySelector('input[name="c_1652"]').value = '5'; doc.querySelector('input[name="c_1652"]').disparar('input');
  respuestas.push({ status: 200, json: { ok: true } });
  tg.MainButton.clicks[0](); await espera();
  debe(tg.hapticos[0] === 'success' && ventana.navigator.vibraciones.length === 0, 'al guardar vibra con HapticFeedback «success» y no con navigator');
  doc.querySelector('input[name="c_5000"]').value = '2'; doc.querySelector('input[name="c_5000"]').disparar('input');
  respuestas.push({ status: 200, json: { ok: true } });
  tg.MainButton.clicks[0](); await espera();
  debe(cap.estado().faltan === 0 && cap.estado().abierto === null && tg.MainButton.texto === 'Finalizar conteo', 'sin productos por contar el MainButton pasa a «Finalizar conteo»');
  tg.MainButton.clicks[0](); await espera();
  debe(doc.getElementById('panel-ceros').classList.contains('abierto') && tg.MainButton.texto === 'Confirmar', 'con el panel abierto el MainButton es «Confirmar»');
  respuestas.push({ red: true });
  doc.querySelector('input[name="c_5000"]').value = '3'; doc.querySelector('input[name="c_5000"]').disparar('input');
  await cap.guardar(cap.productos[2]); await espera();
  debe(tg.hapticos[tg.hapticos.length - 1] === 'error', 'un fallo vibra con HapticFeedback «error»');

  console.log('\n7. La decisión de la diferencia: motivos como botones, salidas habilitadas después del motivo');
  const d = documento(); const bd = d.body;
  const formD = el(d, 'form', { 'data-decision': '' }, [
    el(d, 'input', { name: 'salida', type: 'hidden', value: '' }),
    el(d, 'div', { class: 'motivos' }, [
      el(d, 'label', {}, [el(d, 'input', { type: 'radio', name: 'motivo_id', value: 'ENTRADA_NO_REGISTRADA', 'data-exige': '0', 'data-texto': '0', 'data-nombre': 'Compra sin entrada' })]),
      el(d, 'label', {}, [el(d, 'input', { type: 'radio', name: 'motivo_id', value: 'FALTANTE_SIN_EXPLICAR', 'data-exige': '1', 'data-texto': '0', 'data-nombre': 'Faltante sin explicar' })]),
      el(d, 'label', {}, [el(d, 'input', { type: 'radio', name: 'motivo_id', value: 'OTRO', 'data-exige': '0', 'data-texto': '1', 'data-nombre': 'Otro' })]),
    ]),
    el(d, 'textarea', { 'data-texto-otro': '', name: 'texto' }), el(d, 'p', { id: 'porque-no-ajuste' }),
    el(d, 'button', { id: 'btn-ajustar' }), el(d, 'button', { id: 'btn-investigar' }),
  ]);
  bd.appendChild(formD);
  const vd = { document: d, console, Promise, Number, String, Math, Array, Object, JSON, isNaN, navigator: {}, setTimeout: () => 0, clearTimeout: () => {} }; vd.window = vd;
  vm.createContext(vd); vm.runInContext(fs.readFileSync(path.join(__dirname, 'plantillas', 'app', 'captura.js'), 'utf8'), vd, { filename: 'captura.js' });
  const dec = vd.Captura.decision();
  const radios = d.querySelectorAll('input[name="motivo_id"]'), ajustar = d.getElementById('btn-ajustar'), investigar = d.getElementById('btn-investigar');
  debe(ajustar.disabled && investigar.disabled && d.querySelector('[data-texto-otro]').style.display === 'none', 'sin motivo, las dos salidas están desactivadas y el texto de «Otro» escondido');
  radios[0].checked = true; radios[0].disparar('change');
  debe(!ajustar.disabled && !investigar.disabled && radios[0].parentNode.classList.contains('elegido'), 'con un motivo normal se habilitan «Ajustar en el SIC» y «Mandar a investigación»');
  radios[0].checked = false; radios[1].checked = true; radios[1].disparar('change');
  debe(ajustar.disabled && !investigar.disabled && d.getElementById('porque-no-ajuste').textContent.includes('exige investigación'), 'un motivo que exige investigación desactiva «Ajustar» y la pantalla dice por qué');
  debe(dec.enviar(null, 'ajuste').error === 'exige', 'y no se puede mandar como ajuste ni a la fuerza');
  radios[1].checked = false; radios[2].checked = true; radios[2].disparar('change');
  debe(d.querySelector('[data-texto-otro]').style.display === 'block' && dec.enviar(null, 'ajuste').error === 'texto', '«Otro» muestra el texto y lo exige (10 caracteres o más)');
  d.querySelector('[data-texto-otro]').value = 'Se encontró en el 102';
  const env = dec.enviar(null, 'investigacion');
  debe(env.ok && d.querySelector('input[name="salida"]').value === 'investigacion' && formD.submits === 1, 'con el texto, «Mandar a investigación» envía el formulario con la salida elegida');

  console.log('\n8. La llegada (21/10): el resumen del servidor, lo que llegó de más se decide en la puerta, el conduce junto a su campo');
  ({ ventana, doc, respuestas, peticiones, Captura } = cargar({}));
  // la página de llegada: dos productos con recibido, averiado y foto; el conduce; el panel con el resumen
  const formL = doc.querySelector('form[data-captura-form]');
  formL.children.length = 0;
  const prodL = (m, nombre) => el(doc, 'div', { class: 'producto', 'data-producto': '', 'data-m': m, 'data-estado': 'sin_contar', 'data-fotos': '0' }, [
    el(doc, 'div', { class: 'p-cab' }, [el(doc, 'div', { class: 'p-nombre', _texto: nombre }), el(doc, 'span', { class: 'p-check' }), el(doc, 'span', { class: 'p-estado etiqueta' })]),
    el(doc, 'div', { class: 'p-cuerpo' }, [el(doc, 'input', { name: 'r_' + m, 'data-captura': '', 'data-cuenta': '1', 'data-factor': '1', value: '' }), el(doc, 'input', { name: 'a_' + m, 'data-captura': '', 'data-averiado': '', value: '' }),
      el(doc, 'input', { type: 'file', name: 'foto_' + m, 'data-foto': '' }), el(doc, 'div', { class: 'p-cero' }), el(doc, 'div', { class: 'p-msj' }), el(doc, 'button', { 'data-guardar': '' })])]);
  formL.appendChild(prodL('1652', 'VASO #7')); formL.appendChild(prodL('1248', 'BANDEJA #1'));
  const conduce = el(doc, 'input', { type: 'file', name: 'conduce', 'data-conduce': '' }); formL.appendChild(conduce);
  const msjConduce = el(doc, 'div', { id: 'msj-conduce', class: 'p-msj' }); formL.appendChild(msjConduce);
  formL.appendChild(el(doc, 'button', { id: 'btn-finalizar', type: 'button' }));
  doc.getElementById('panel-ceros').appendChild(el(doc, 'div', { id: 'resumen-entrega' }));
  cap = Captura.iniciar({ tipo: 'llegada', urlGuardar: '/app/llegada/REC-2/guardar', urlResumen: '/app/llegada/REC-2/resumen', urlFinalizar: '/app/llegada/REC-2/confirmar', csrf: 'tok', reintentoMs: 0 });
  const PL = (m) => doc.querySelector('[data-m="' + m + '"]');
  PL('1652').querySelector('input[name="a_1652"]').value = '3'; PL('1652').querySelector('input[name="r_1652"]').value = '520'; PL('1652').querySelector('input[name="r_1652"]').disparar('input');
  r = await cap.guardar(cap.productos[0]);
  debe(!r.ok && r.validacion && PL('1652').querySelector('.p-msj').textContent.includes('foto'), 'con averiados y sin foto no se manda: «La avería lleva su foto»');
  PL('1652').querySelector('input[name="a_1652"]').value = '';
  respuestas.push({ status: 200, json: { ok: true } });
  await cap.guardar(cap.productos[0]); await espera();
  PL('1248').querySelector('input[name="r_1248"]').value = '280'; PL('1248').querySelector('input[name="r_1248"]').disparar('input');
  respuestas.push({ status: 200, json: { ok: true } });
  await cap.guardar(cap.productos[1]); await espera();
  debe(cap.estado().faltan === 0 && peticiones.length === 2 && peticiones[1].init.body === 'csrf=tok&r_1248=280&a_1248=', 'las dos líneas guardadas, cada una con sus campos');
  respuestas.push({ status: 200, json: { ok: true, tipo: 'sobrante', sin_contar: [], sin_foto: [], faltantes: [{ master_id: '1248', descripcion: 'BANDEJA #1' }], sobrantes: [{ master_id: '1652', descripcion: 'VASO #7', sobrante: 20 }], conduce_requerido: true, conduce_ya: false, ceros: [] } });
  r = await cap.finalizar(); await espera();
  const petR = peticiones[peticiones.length - 1];
  debe(petR.url === '/app/llegada/REC-2/resumen' && petR.init.headers['X-Requested-With'] === 'fetch' && r.ok && r.faltantes === 1 && r.sobrantes === 1, 'Confirmar pide el resumen al servidor (la página no tiene el esperado)');
  const panel = doc.getElementById('panel-ceros'), resumen = doc.getElementById('resumen-entrega');
  debe(panel.classList.contains('abierto') && doc.getElementById('panel-titulo').textContent === 'Antes de confirmar: falta en 1 · llegó de más en 1', 'una sola confirmación con lo que falta y lo que llegó de más');
  debe(resumen.querySelector('.aviso').innerHTML.includes('BANDEJA #1') && !/\b20\b.*BANDEJA|BANDEJA.*\b\d+ de menos/.test(resumen.querySelector('.aviso').innerHTML), 'dice en qué producto falta mercancía, sin la cantidad');
  const cajaSob = resumen.querySelector('[data-sobrante="1652"]');
  debe(cajaSob && cajaSob.querySelectorAll('button[data-valor]').length === 2 && cajaSob.children[0].innerHTML.includes('20'), 'el VASO llegó con 20 de más y ofrece dos salidas: bonificación o no se recibe');
  const formEl = doc.querySelector('form[data-captura-form]');
  debe(cap.confirmar() === false && formEl.submits === 0 && doc.querySelector('[data-msj-sobrante="1652"]').textContent.includes('bonificación'), 'sin decidir el sobrante, Confirmar no manda nada y lo pide junto al producto');
  cajaSob.querySelectorAll('button[data-valor]')[1].disparar('click');
  debe(cap.estado().decisiones['1652'] === 'devuelto' && cajaSob.querySelectorAll('button[data-valor]')[1].getAttribute('aria-pressed') === 'true', '«No es bonificación: no se recibe» queda elegido');
  debe(cap.confirmar() === false && formEl.submits === 0 && msjConduce.style.display === 'block' && msjConduce.textContent.includes('conduce firmado') && doc.getElementById('msj-conduce-panel').textContent.includes('Falta la foto del conduce'),
       'sin el conduce no se confirma: el aviso sale junto al campo del conduce y en el panel, como instrucción');
  conduce.files = [{ name: 'c.jpg' }];
  debe(cap.confirmar() === true && formEl.submits === 1 && formEl.getAttribute('action') === '/app/llegada/REC-2/confirmar', 'con la foto del conduce, Confirmar manda el formulario a confirmar');
  const oculto = formEl.querySelector('input[data-decision-sobrante="1652"]');
  debe(oculto && oculto.getAttribute('name') === 's_1652' && oculto.value === 'devuelto', 'y lleva la decisión del sobrante como s_<master> = devuelto');
  // bonificación sin faltante: no hace falta conduce
  ({ ventana, doc, respuestas, peticiones, Captura } = cargar({}));
  const formB = doc.querySelector('form[data-captura-form]'); formB.children.length = 0;
  formB.appendChild(prodL('1652', 'VASO #7')); formB.appendChild(el(doc, 'input', { type: 'file', name: 'conduce', 'data-conduce': '' })); formB.appendChild(el(doc, 'div', { id: 'msj-conduce', class: 'p-msj' }));
  doc.getElementById('panel-ceros').appendChild(el(doc, 'div', { id: 'resumen-entrega' }));
  cap = Captura.iniciar({ tipo: 'llegada', urlGuardar: '/g', urlResumen: '/r', urlFinalizar: '/c', csrf: 't', reintentoMs: 0 });
  doc.querySelector('input[name="r_1652"]').value = '530'; doc.querySelector('input[name="r_1652"]').disparar('input');
  respuestas.push({ status: 200, json: { ok: true } }); await cap.guardar(cap.productos[0]); await espera();
  respuestas.push({ status: 200, json: { ok: true, tipo: 'sobrante', sin_contar: [], sin_foto: [], faltantes: [], sobrantes: [{ master_id: '1652', descripcion: 'VASO #7', sobrante: 30 }], conduce_requerido: false, conduce_ya: false, ceros: [] } });
  await cap.finalizar(); await espera();
  doc.querySelector('[data-sobrante="1652"] button[data-valor="bonificacion"]').disparar('click');
  debe(cap.confirmar() === true && formB.submits === 1 && formB.querySelector('input[data-decision-sobrante="1652"]').value === 'bonificacion' && doc.getElementById('msj-conduce').style.display === 'none',
       'una bonificación sin faltante se confirma sin conduce y viaja como s_<master> = bonificacion');

  console.log('\n9. La navegación (21/10): atrás en todas las pantallas; cada aviso del bot abre la pantalla correcta');
  // Captura.navegacion: sin «atrás» (el inicio) esconde el BackButton; fuera de Telegram «ir» es un enlace normal
  const tg2 = telegramFalso(true);
  ({ ventana, doc, Captura } = cargar({ telegram: tg2 }));
  tg2.BackButton.visible = true;
  let nav2 = Captura.navegacion({ atras: null });
  debe(!nav2.nativo && tg2.BackButton.visible === false && tg2.BackButton.clicks.length === 0, 'sin «atrás» (el inicio) el BackButton se esconde');
  nav2.ir();
  debe(ventana.history.atras === 1 && ventana.location.href === '', 'y «ir» sin dirección recurre al historial');
  ({ ventana, doc, Captura } = cargar({}));
  nav2 = Captura.navegacion({ atras: '/app/' });
  debe(!nav2.nativo && nav2.ir() === '/app/' && ventana.location.href === '/app/', 'fuera de Telegram «ir» navega a la dirección «atrás»');
  // Las plantillas: todas heredan de base.html, que trae la flecha «atrás» (data-atras) y llama a Captura.navegacion con la dirección
  const carpeta = path.join(__dirname, 'plantillas', 'app');
  // 04/11: los pedazos que se importan (_devolucion.html, con su macro) no son pantallas: no heredan de base.html
  const plantillas = fs.readdirSync(carpeta).filter((f) => f.endsWith('.html') && f !== 'base.html' && !f.startsWith('_'));
  const base = fs.readFileSync(path.join(carpeta, 'base.html'), 'utf8');
  const sinBase = plantillas.filter((f) => !fs.readFileSync(path.join(carpeta, f), 'utf8').includes('{% extends "app/base.html" %}'));
  debe(plantillas.length >= 12 && sinBase.length === 0, 'las ' + plantillas.length + ' pantallas heredan de base.html' + (sinBase.length ? ' (menos ' + sinBase.join(', ') + ')' : ''));
  debe(base.includes('data-atras="{{ atras }}"') && base.includes('Captura.navegacion({ atras: {{ (atras or none)|tojson }} })') && base.includes('.en-telegram header .atras { visibility: hidden; }'),
       'base.html: la flecha «atrás» (escondida dentro de Telegram, donde manda el BackButton) y Captura.navegacion con la misma dirección');
  debe(!plantillas.some((f) => /class="boton[^"]*"[^>]*href="[^"]*\/app\/(cola|conteos|llegadas|diferencias)\?almacen=/.test(fs.readFileSync(path.join(carpeta, f), 'utf8'))),
       'ninguna pantalla repite el almacén en píldoras de navegación (?almacen= en botones)');
  // miniapp.py: toda pantalla sale por pagina() con su «atrás»; solo el inicio y los avisos sin sesión pueden ir sin él
  const mini = fs.readFileSync(path.join(__dirname, 'miniapp.py'), 'utf8');
  const crudos = (mini.match(/render_template\("app\/(?!entrar\.html|%s\.html)[^"]*"/g) || []);
  debe(crudos.length === 0, 'miniapp.py no renderiza ninguna pantalla fuera de pagina() (salvo «Entrar», que no tiene sesión)' + (crudos.length ? ': ' + crudos.join(' ') : ''));
  const llamadas = [...mini.matchAll(/pagina\("(\w+)"([^\n]*)/g)].map((m) => ({ nombre: m[1], resto: m[2] }));
  const sinAtras = llamadas.filter((l) => !/atras=/.test(l.resto));
  const nulos = llamadas.filter((l) => /atras=None/.test(l.resto) && !['inicio', 'oficina_inicio', 'aviso'].includes(l.nombre));   // etapa 5 (E3): el inicio de la oficina también es un inicio
  debe(llamadas.length >= 14 && sinAtras.length === 0 && nulos.length === 0, 'las ' + llamadas.length + ' llamadas a pagina() dicen su «atrás»; solo los inicios y los avisos lo dejan en None' + (sinAtras.length ? ' (sin atrás: ' + sinAtras.map((l) => l.nombre).join(', ') + ')' : '') + (nulos.length ? ' (None: ' + nulos.map((l) => l.nombre).join(', ') + ')' : ''));
  // rutas.json: cada botón del bot y cada aviso abren una pantalla que es una ruta GET de miniapp.py
  const rutas = JSON.parse(fs.readFileSync(path.join(carpeta, 'rutas.json'), 'utf8'));
  const rutasGet = [...mini.matchAll(/@bp\.get\("([^"]+)"\)/g)].map((m) => '/app' + m[1].replace(/<[^>]+>/g, '{id}'));
  const sinRuta = Object.entries(rutas.pantallas).filter(([, p]) => !rutasGet.includes(p));
  debe(sinRuta.length === 0, 'las ' + Object.keys(rutas.pantallas).length + ' pantallas de rutas.json son rutas GET de miniapp.py' + (sinRuta.length ? ' (no: ' + sinRuta.map((x) => x[1]).join(', ') + ')' : ''));
  const fuentes = fs.readdirSync(__dirname).filter((f) => f.endsWith('.py') && !f.startsWith('banco_')).map((f) => fs.readFileSync(path.join(__dirname, f), 'utf8')).join('\n');
  const acciones = [...new Set([...fuentes.matchAll(/"accion": "(\w+)"/g)].map((m) => m[1]))];
  const sinPantalla = acciones.filter((a) => !(a in rutas.acciones));
  debe(acciones.length >= 12 && sinPantalla.length === 0, 'los ' + acciones.length + ' botones que emite el servicio están en rutas.json' + (sinPantalla.length ? ' (faltan: ' + sinPantalla.join(', ') + ')' : ''));
  const malas = Object.entries(rutas.acciones).filter(([, p]) => p !== null && !(p in rutas.pantallas)).concat(Object.entries(rutas.eventos).filter(([, p]) => p !== null && !(p in rutas.pantallas)));
  debe(malas.length === 0, 'cada botón y cada aviso apuntan a una pantalla conocida (o a ninguna, si actúan desde el bot)');
  const avisos = JSON.parse(fs.readFileSync(path.join(__dirname, 'parametros', 'avisos.json'), 'utf8')).eventos;
  const sinEvento = Object.keys(avisos).filter((e) => !(e in rutas.eventos));
  debe(sinEvento.length === 0, 'los ' + Object.keys(avisos).length + ' eventos de avisos.json dicen qué pantalla abren desde el inicio' + (sinEvento.length ? ' (faltan: ' + sinEvento.join(', ') + ')' : ''));
  const servicio = fs.readFileSync(path.join(__dirname, 'servicio.py'), 'utf8');
  debe(!/"\/app\/(turno|conteo|diferencia|rec|recepcion|llegada)\/%s"/.test(servicio) && (servicio.match(/ruta_app\(/g) || []).length >= 11, 'servicio.py arma los enlaces del bot con rutas.json (ruta_app), no con direcciones escritas a mano');

  console.log();
  if (fallas) { console.log('BANCO DE RENDER (captura.js): ' + fallas + ' fallas'); process.exit(1); }
  console.log('BANCO DE RENDER (captura.js): todo en orden');
})().catch((e) => { console.error(e); process.exit(1); });
