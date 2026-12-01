// modulos.test.js — Los módulos que se cargan al abrirlos (decisión de la dirección del 30/11/2026; hecho el 01/12/2026).
//
// El Monitor era media página (unos 529 KB de 1,016). Desde este cambio no viaja con la página principal: la página trae
// solo su sitio y, la primera vez que alguien lo abre, lo pide al servidor con cargarModulo. M2, M3 y M4 nacen igual.
// La regla de la dirección: «la función que entrega cada módulo pide sesión y solo sirve los archivos de una lista fija».
//
// Que cargarModulo no conteste sin sesión lo comprueba publicas.test.js con todas las puertas. Aquí va lo demás: la lista
// fija, que un nombre de fuera no toca ningún archivo, que el módulo llega entero y que la página ya no lo trae.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { incluir, listaDeModulos, modulos, WMS } = require('./manual/simulador');

const leer = (archivo) => fs.readFileSync(path.join(WMS, archivo), 'utf8');
const bytes = (s) => Buffer.byteLength(s, 'utf8');

/** Main.js de verdad, con un servicio de plantillas y una sesión de mentira. `leidos` anota qué archivos se pidieron. */
function servidor() {
  const leidos = [];
  const ctx = {
    HtmlService: { createTemplateFromFile: (n) => { leidos.push(n); return { evaluate: () => ({ getContent: () => '<contenido de ' + n + '>' }) }; } },
    _sesion_: (token) => { if (token !== 'sesion-buena') throw new Error('Tu sesión venció. Vuelve a entrar.'); return { id: '1' }; },
  };
  vm.runInNewContext(leer('Main.js') + '\n;this.cargarModulo = cargarModulo; this.cargarModulo_ = cargarModulo_; this.MODULOS = MODULOS;', ctx);
  return { ctx, leidos };
}

test('la lista de módulos es fija, es corta y cada archivo suyo existe', () => {
  const lista = listaDeModulos(WMS);
  assert.deepStrictEqual(Object.keys(lista), ['monitor'], 'hoy solo el Monitor (M2, M3 y M4 se agregan aquí, a la vista)');
  assert.deepStrictEqual(Array.from(lista.monitor), ['View_Monitor']);
  Object.keys(lista).forEach((m) => lista[m].forEach((archivo) => {
    assert.match(archivo, /^[A-Za-z_]+$/, 'un nombre de archivo, sin rutas: ' + archivo);
    assert.ok(fs.existsSync(path.join(WMS, archivo + '.html')), archivo + '.html existe');
  }));
  // La lista que usa el servidor es esa misma, escrita en Main.js: no se arma con nada que mande la página.
  assert.deepStrictEqual(JSON.parse(JSON.stringify(servidor().ctx.MODULOS)), JSON.parse(JSON.stringify(lista)));
});

test('cargarModulo pide sesión antes de tocar nada', () => {
  const { ctx, leidos } = servidor();
  assert.throws(() => ctx.cargarModulo(), /sesión venció/);
  assert.throws(() => ctx.cargarModulo('un-token-inventado', 'monitor'), /sesión venció/);
  assert.deepStrictEqual(leidos, [], 'sin sesión no se lee ningún archivo');
  const r = ctx.cargarModulo('sesion-buena', 'monitor');
  assert.strictEqual(r.nombre, 'monitor');
  assert.strictEqual(r.html, '<contenido de View_Monitor>');
  assert.deepStrictEqual(leidos, ['View_Monitor'], 'con sesión, solo los archivos de ese módulo');
});

test('un nombre que no está en la lista se rechaza sin tocar ningún archivo', () => {
  const { ctx, leidos } = servidor();
  const DE_FUERA = ['', null, undefined, 'Index', 'Main', 'View_Monitor', 'JS_Monitor', 'Modal_Login', '../Main', 'monitor/../Index', 'MONITOR', 'monitor ',
    'constructor', 'toString', '__proto__', 'hasOwnProperty', 'valueOf', 0, {}, ['monitor', 'Index']];
  DE_FUERA.forEach((nombre) => {
    assert.throws(() => ctx.cargarModulo('sesion-buena', nombre), /Ese módulo no existe/, 'entregó algo para ' + JSON.stringify(nombre));
  });
  assert.deepStrictEqual(leidos, [], 'ningún archivo se leyó por un nombre de fuera de la lista');
});

test('el Monitor llega entero: su pantalla, su guion y su arranque', () => {
  const html = modulos(WMS).monitor;
  assert.strictEqual((html.match(/<section id="view-monitor"/g) || []).length, 1, 'una sola pantalla del Monitor');
  assert.strictEqual((html.match(/<script\b/g) || []).length, 1, 'un solo guion');
  assert.doesNotMatch(html, /<\?/, 'sin guiones de plantilla sin resolver');
  assert.match(html, /function switchTab\(/, 'trae su código');
  assert.ok(bytes(html) > 400000, 'pesa lo suyo: ' + bytes(html) + ' bytes');
  // El guion llega cuando la página ya terminó de cargar: su arranque no puede depender solo de DOMContentLoaded.
  const guion = leer('JS_Monitor.html');
  assert.match(guion, /function monitorAlCargar\(\)/, 'el arranque es una función con nombre');
  assert.strictEqual((guion.match(/addEventListener\('DOMContentLoaded'/g) || []).length, 1, 'un solo registro, y condicionado');
  assert.match(guion, /if \(document\.readyState === 'loading'\) document\.addEventListener\('DOMContentLoaded', monitorAlCargar\);\s*else setTimeout\(monitorAlCargar, 0\);/,
    'con la página ya cargada corre al terminar de leerse el guion (nunca en el momento: usa cosas declaradas más abajo)');
});

test('la página principal ya no trae el Monitor: solo su sitio', (t) => {
  const pagina = incluir('Index', WMS);
  t.diagnostic('la página principal pesa ' + bytes(pagina) + ' bytes; el Monitor, aparte, ' + bytes(modulos(WMS).monitor));
  assert.doesNotMatch(leer('Index.html'), /include\('(View_Monitor|JS_Monitor)'\)/, 'Index.html no incluye el Monitor');
  assert.doesNotMatch(pagina, /function switchTab\(|Monitor Global V16|function monitorAlCargar/, 'ni su pantalla ni su código viajan con la página');
  assert.ok(bytes(pagina) < 600000, 'la página principal baja a menos de 600 KB: pesa ' + bytes(pagina));
  // Cada módulo de la lista tiene un sitio en la página, y solo uno: una sección vacía con su nombre.
  Object.keys(listaDeModulos(WMS)).forEach((m) => {
    const sitios = pagina.match(new RegExp('<section id="view-' + m + '"[^>]*data-modulo="' + m + '"[^>]*></section>', 'g')) || [];
    assert.strictEqual(sitios.length, 1, 'el sitio del módulo ' + m);
    assert.match(sitios[0], /class="[^"]*\bview-section\b[^"]*\bhidden-view\b/, 'nace escondido, como las demás pantallas');
  });
});

test('la consola de la hoja de prueba nombra cosas que existen y no imprime lo que el servidor devuelve', () => {
  const hoja = fs.readFileSync(path.join(WMS, '..', 'planificacion', 'fase-0', 'monitor-al-abrirlo-prueba-en-el-clon.md'), 'utf8');
  const m = /```js\n([\s\S]*?)\n```/.exec(hoja);
  assert.ok(m, 'la hoja trae su consola');
  const consola = m[1];
  assert.doesNotThrow(() => new vm.Script(consola), 'la consola es JavaScript válido');
  assert.match(consola, /\.cargarModulo\(\.\.\.args\)/, 'llama a la función del servidor por su nombre');
  assert.match(leer('Main.js'), /^function cargarModulo\(token, nombre\)/m, 'que existe, con el token de primero');
  ['view-monitor', 'tab-btn', 'filtro-anio'].forEach((id) => assert.ok(consola.indexOf(id) >= 0 && leer('View_Monitor.html').indexOf(id) >= 0, id + ' existe en la pantalla del Monitor'));
  assert.match(consola, /await nav\('monitor'\)/, 'abre el Monitor con nav(), que espera a que cargue');
  // Los textos con que el servidor rechaza son los que la consola reconoce.
  assert.match(leer('Main.js'), /throw new Error\('Ese módulo no existe\.'\)/);
  assert.match(consola, /\/no existe\/i/);
  // De lo que el servidor contesta, la consola solo dice si llegó: nunca lo imprime.
  assert.doesNotMatch(consola, /lineas\.push\([^)]*\.r\b/, 'no imprime la respuesta del servidor');
  assert.doesNotMatch(consola, /console\.log\([^)]*\.html/, 'ni el contenido del módulo');
});

test('la página pide el módulo al abrirlo, una sola vez, y avisa cuando ya está', () => {
  const global = leer('Global_JS.html');
  assert.match(global, /cargarModulo: 1/, 'cargarModulo va en la lista del envoltorio: lleva el token');
  assert.match(global, /return cargarModuloDeVista\(viewId\)\.catch\(\(\) => false\);/, 'nav() devuelve la promesa de la carga');
  assert.match(global, /if \(modulosCargados\[nombre\]\) return modulosCargados\[nombre\];/, 'dos llamadas esperan la misma carga');
  assert.match(global, /delete modulosCargados\[nombre\];/, 'si la carga falla, se puede volver a pedir');
  assert.match(global, /runGoogleScript\('cargarModulo', nombre\)/, 'se pide por el envoltorio, con el nombre que trae el sitio');
  assert.match(global, /if \(\(window\.__guionesDeModulo \|\| 0\) - antes < guiones\.length\) \{\s*pantalla\.setAttribute\('data-modulo', nombre\);/,
    'si un guion del módulo no corre, su sitio vuelve a quedar por llenar (se puede reintentar)');
  // Quien navega al Monitor desde otra pantalla y después lo toca, espera a que termine de cargar.
  assert.match(leer('JS_Dashboard.html'), /Promise\.resolve\(listo\)\.then\(function \(\) \{/, 'el salto del Dashboard a un reporte espera al módulo');
});
