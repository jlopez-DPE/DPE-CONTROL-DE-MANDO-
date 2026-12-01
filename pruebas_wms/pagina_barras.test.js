// pagina_barras.test.js — En los guiones de la página, dos barras seguidas («//») nunca dentro de un texto.
//
// Lo que pasó (30/11/2026): las versiones 135 y 136 del clon no arrancaron. En la consola: «Failed to execute 'write' on
// 'Document': Invalid or unexpected token», y el último guion (Global_JS) no corría. La 135 había traído el primer «//»
// dentro de un texto de toda la página: `destino.indexOf('https://')`. Al servir la página, Apps Script corta desde las dos
// barras hasta el fin del renglón, como si fuera un comentario: queda un texto sin cerrar y el guion entero no corre.
// En esta PC la página es correcta (nadie le quita nada), así que ni las pruebas ni el recorrido lo veían.
//
// Primero se creyó que era el peso de la página (pagina.test.js): la 136, 39 KB más liviana, tampoco arrancó.
//
// Lo que sí ha cargado siempre: una expresión regular con las barras escapadas (/^https:\/\//). Eso se deja pasar.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { listaDeModulos, WMS } = require('./manual/simulador');

const INCLUSION = /<\?!=\s*include\('([^']+)'\);?\s*\?>/g;

/**
 * Los archivos que el navegador recibe: Index, todo lo que incluye y los módulos que se cargan al abrirlos (la lista fija
 * de Main.js). Un módulo también pasa por el servidor al entregarse: la regla de las dos barras vale igual para él.
 */
function archivosDeLaPagina() {
  const vistos = ['Index'];
  const recorrer = (nombre) => {
    for (const m of fs.readFileSync(path.join(WMS, nombre + '.html'), 'utf8').matchAll(INCLUSION)) {
      if (vistos.indexOf(m[1]) < 0) { vistos.push(m[1]); recorrer(m[1]); }
    }
  };
  recorrer('Index');
  const lista = listaDeModulos(WMS);
  Object.keys(lista).forEach((modulo) => lista[modulo].forEach((archivo) => {
    if (vistos.indexOf(archivo) < 0) { vistos.push(archivo); recorrer(archivo); }
  }));
  return vistos;
}

/** Los guiones en línea de un archivo: [{renglon, texto}]. Los que traen src no cuentan. */
function guiones(html) {
  const out = [], re = /<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi;
  let m;
  while ((m = re.exec(html))) {
    if (/\bsrc\s*=/i.test(m[1])) continue;
    out.push({ renglon: html.slice(0, m.index).split('\n').length, texto: m[2] });
  }
  return out;
}

/**
 * Recorre JavaScript sabiendo dónde está (código, texto, plantilla, expresión regular o comentario) y devuelve cada «//»
 * que NO es un comentario: [{pos, donde: 'texto' | 'plantilla' | 'regex', escapada}]. `escapada`: es «\/» seguido de la «/»
 * que cierra una expresión regular, la única forma que la página traía antes y que siempre ha cargado.
 */
function barras(js) {
  const hallados = [], n = js.length;
  let i = 0, ultimo = '';                 // el último carácter con significado en código: dice si una / abre una regex
  const esRegex = () => ultimo === '' || /[(,=:\[!&|?{};+\-*%<>~^]/.test(ultimo) ||
    /\b(return|typeof|case|in|of|delete|void|throw|new|do|else)$/.test(js.slice(Math.max(0, i - 12), i).trimEnd());
  function texto(q) {                     // i va después de la comilla que abre
    while (i < n) {
      const c = js[i];
      if (c === '\\') { i += 2; continue; }
      if (c === q) { i++; return; }
      if (q !== '`' && c === '\n') return;
      if (q === '`' && c === '$' && js[i + 1] === '{') { i += 2; codigo(true); continue; }
      if (c === '/' && js[i + 1] === '/') hallados.push({ pos: i, donde: q === '`' ? 'plantilla' : 'texto' });
      i++;
    }
  }
  function regex() {                      // i va después de la / que abre
    let clase = false;
    while (i < n) {
      const c = js[i];
      if (c === '\\') { if (js[i + 1] === '/' && js[i + 2] === '/') hallados.push({ pos: i + 1, donde: 'regex', escapada: true }); i += 2; continue; }
      if (c === '\n') return;
      if (c === '[') clase = true;
      else if (c === ']') clase = false;
      else if (c === '/' && !clase) { i++; while (/[a-z]/i.test(js[i] || '')) i++; return; }
      else if (c === '/' && js[i + 1] === '/') hallados.push({ pos: i, donde: 'regex' });
      i++;
    }
  }
  function codigo(enPlantilla) {
    let llaves = 0;
    while (i < n) {
      const c = js[i], d = js[i + 1];
      if (c === '/' && d === '/') { while (i < n && js[i] !== '\n') i++; continue; }
      if (c === '/' && d === '*') { const f = js.indexOf('*/', i + 2); i = f < 0 ? n : f + 2; continue; }
      if (c === '"' || c === "'" || c === '`') { i++; texto(c); ultimo = 'x'; continue; }
      if (c === '/') { if (esRegex()) { i++; regex(); ultimo = 'x'; } else { ultimo = c; i++; } continue; }
      if (enPlantilla) {
        if (c === '{') llaves++;
        else if (c === '}') { if (llaves === 0) { i++; return; } llaves--; }
      }
      if (!/\s/.test(c)) ultimo = /[\w$)\]]/.test(c) ? 'x' : c;
      i++;
    }
  }
  codigo(false);
  return hallados;
}

/** Cada «//» que no es comentario en los guiones de la página: [{archivo, renglon, donde, escapada, linea}]. */
function barrasDeLaPagina() {
  const out = [];
  for (const nombre of archivosDeLaPagina()) {
    for (const g of guiones(fs.readFileSync(path.join(WMS, nombre + '.html'), 'utf8'))) {
      for (const h of barras(g.texto)) {
        const antes = g.texto.slice(0, h.pos), ini = antes.lastIndexOf('\n') + 1, fin = g.texto.indexOf('\n', h.pos);
        out.push({ archivo: nombre + '.html', renglon: g.renglon + antes.split('\n').length - 1, donde: h.donde, escapada: !!h.escapada,
                   linea: g.texto.slice(ini, fin < 0 ? undefined : fin).trim().slice(0, 120) });
      }
    }
  }
  return out;
}

test('el buscador distingue un comentario de un «//» dentro de un texto, de una plantilla o de una expresión regular', () => {
  const donde = (js) => barras(js).map((h) => h.donde + (h.escapada ? '*' : ''));
  assert.deepStrictEqual(donde('var a = 1; // un comentario con «https://x» y \'comillas\'\nvar b = 2;'), [], 'un comentario no cuenta');
  assert.deepStrictEqual(donde('/* bloque con // dentro */ var a = 1;'), [], 'ni uno de bloque');
  assert.deepStrictEqual(donde("return destino.indexOf('https://') === 0;"), ['texto'], 'el renglón que rompió la 135');
  assert.deepStrictEqual(donde('var u = "http://a" + \'//b\';'), ['texto', 'texto']);
  assert.deepStrictEqual(donde('var u = `https://${host}/x`;'), ['plantilla']);
  assert.deepStrictEqual(donde('var u = `a ${ f("x//y") } b`;'), ['texto'], 'un texto dentro de ${ } de una plantilla');
  assert.deepStrictEqual(donde('const ok = u => /^https:\\/\\//.test(u);'), ['regex*'], 'la forma que siempre ha cargado');
  assert.deepStrictEqual(donde('var mitad = a / b; // y un comentario\nvar c = d / e / f;'), [], 'una división no abre una expresión regular');
  assert.deepStrictEqual(donde("var s = 'it\\'s // dentro';"), ['texto'], 'una comilla escapada no cierra el texto');
});

test('ningún guion de la página lleva «//» dentro de un texto ni de una plantilla (Apps Script lo corta al servirla)', () => {
  const archivos = archivosDeLaPagina();
  assert.ok(archivos.length >= 25, 'se miran los archivos de la página (' + archivos.length + ')');
  const todos = barrasDeLaPagina();
  const malos = todos.filter((h) => h.donde === 'texto' || h.donde === 'plantilla');
  assert.deepStrictEqual(malos.map((h) => h.archivo + ':' + h.renglon + ' · ' + h.linea), [],
    'hay «//» dentro de un texto: al servir la página se corta ahí y el guion no corre. Escríbelo sin las dos barras juntas ' +
    "(por ejemplo 'https:' + '/' + '/', o compara solo 'https:')");
});

test('en las expresiones regulares, «//» solo en la forma que siempre ha cargado: «\\/» y enseguida la «/» que cierra', () => {
  const enRegex = barrasDeLaPagina().filter((h) => h.donde === 'regex');
  assert.deepStrictEqual(enRegex.filter((h) => !h.escapada).map((h) => h.archivo + ':' + h.renglon + ' · ' + h.linea), [],
    'una expresión regular con «//» sin escapar: no se sabe si carga. Escapa las dos barras o parte la expresión');
  // Las que hay hoy (las del Monitor, que cargan desde siempre). Si aparece otra, que alguien la mire antes de subir.
  assert.ok(enRegex.length <= 2, 'hay ' + enRegex.length + ' expresiones regulares con «\\/» seguido de «/»: eran 2 (JS_Monitor). ' +
    'La nueva: ' + enRegex.map((h) => h.archivo + ':' + h.renglon).join(', '));
});
