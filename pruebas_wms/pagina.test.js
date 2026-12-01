// pagina.test.js — El peso de la página entera del WMS y la función que la aligera (30/11/2026).
//
// Lo que pasó: la versión 135 del clon llevó la página entera (Index.html con todo lo que incluye) a 1,048,542 bytes, a
// 34 del mebibyte (1,048,576), y la página dejó de arrancar en el navegador: «Failed to execute 'write' on 'Document':
// Invalid or unexpected token», y el último guion (Global_JS) no corría. Las pruebas de aquí no lo vieron, porque la
// página, armada en esta PC, es correcta: el daño aparece al servirla Apps Script. Con 4,028 bytes menos (la 133) cargaba.
//
// Desde entonces `include()` entrega lo incluido aligerado (`_aligerar_`, en Main.js) y esta prueba vigila tres cosas:
//   1. que la página, como sale del servidor, quede lejos del mebibyte (si falla: aligerar más ANTES de subir);
//   2. que aligerar no cambie nada más que espacio en blanco y comentarios del marcado: ni un byte de un guion o un estilo;
//   3. que el marcado no traiga nada que dependa de su sangría (un valor de atributo de varios renglones, texto con formato).
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { incluir, aligerador, listaDeModulos, WMS } = require('./manual/simulador');

const MEBIBYTE = 1048576;          // donde la página dejó de arrancar (a 34 bytes)
const MARGEN = 8 * 1024;           // la prueba falla antes: quedan 8 KB para arreglarlo con calma
const DE_LA_PLANTILLA = 300;       // lo que el servidor escribe y aquí no (la dirección del WMS en el enlace del reingreso)
const bytes = (s) => Buffer.byteLength(s, 'utf8');
const aligerar = aligerador(WMS);

const INCLUSION = /<\?!=\s*include\('([^']+)'\);?\s*\?>/g;
const PROTEGIDO = /<(script|style|pre|textarea)\b[^>]*>[\s\S]*?<\/\1\s*>/gi;
const protegidos = (html) => html.match(PROTEGIDO) || [];
const marcadoDe = (html) => html.replace(PROTEGIDO, '\u0000');
const sinComentarios = (html) => html.replace(/<!--(?!\[)[\s\S]*?-->/g, '');

/**
 * Los archivos que el navegador recibe: los que Index va incluyendo y, desde el 01/12/2026, los de los módulos que se
 * cargan al abrirlos (la lista fija de Main.js). Los de un módulo no pesan en la página principal, pero se sirven igual.
 */
function archivosDeLaPagina() {
  const vistos = [];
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
/** Lo propio de un archivo: sin lo que incluye y con sus guiones de plantilla contestados (como en el simulador). */
function propio(nombre) {
  return fs.readFileSync(path.join(WMS, nombre + '.html'), 'utf8').replace(INCLUSION, '')
    .replace(/<\?=([\s\S]*?)\?>/g, (_, cuerpo) => (/_accesoUrl_/.test(cuerpo) ? '' : /_aligerarMs_/.test(cuerpo) ? '0' : 'no'));
}
/** La página sin aligerar: como se sirvió hasta la versión 135. */
function paginaCruda(nombre) {
  return fs.readFileSync(path.join(WMS, (nombre || 'Index') + '.html'), 'utf8').replace(INCLUSION, (_, n) => paginaCruda(n))
    .replace(/<\?=([\s\S]*?)\?>/g, (_, cuerpo) => (/_accesoUrl_/.test(cuerpo) ? '' : /_aligerarMs_/.test(cuerpo) ? '0' : 'no'));
}
/** Los valores de atributo entre comillas de las etiquetas de un trozo de marcado. */
function valoresDeAtributos(marcado) {
  const valores = [];
  let i = 0;
  while ((i = marcado.indexOf('<', i)) >= 0) {
    if (!/[A-Za-z]/.test(marcado[i + 1] || '')) { i++; continue; }
    let j = i + 1;
    for (; j < marcado.length && marcado[j] !== '>'; j++) {
      const c = marcado[j];
      if (c !== '"' && c !== "'") continue;
      const fin = marcado.indexOf(c, j + 1);
      if (fin < 0) { j = marcado.length; break; }
      valores.push(marcado.slice(j + 1, fin));
      j = fin;
    }
    i = j + 1;
  }
  return valores;
}

// ── 1. El peso ────────────────────────────────────────────────────────────────────────────────────────────────────────
test('la página entera, como sale del servidor, queda lejos del mebibyte', (t) => {
  const pagina = incluir('Index', WMS);
  const peso = bytes(pagina) + DE_LA_PLANTILLA;
  t.diagnostic('la página pesa ' + peso + ' bytes (sin aligerar serían ' + (bytes(paginaCruda()) + DE_LA_PLANTILLA) + '); quedan ' +
    (MEBIBYTE - MARGEN - peso) + ' hasta donde esta prueba falla y ' + (MEBIBYTE - peso) + ' hasta el mebibyte');
  assert.ok(peso <= MEBIBYTE - MARGEN, 'la página pesa ' + peso + ' bytes y el tope de esta prueba es ' + (MEBIBYTE - MARGEN) +
    ' (el mebibyte menos ' + MARGEN + '). A 1,048,542 bytes dejó de arrancar en el clon (versión 135, 30/11/2026). ' +
    'NO subir así: hay que aligerar la página (quitar código de la carga inicial o cargar una pantalla pesada solo al abrirla).');
});

test('el servidor aligera todo lo que incluye, y la página de las pruebas es esa misma', () => {
  const fuente = fs.readFileSync(path.join(WMS, 'Main.js'), 'utf8');
  const contenido = { X: '<div>\n    <!-- nota -->\n    <b>uno</b>   \n\n</div>\n<script>\n    var a = 1;   \n\n    // <!-- queda -->\n</script>\n' };
  const caja = { HtmlService: { createTemplateFromFile: (n) => ({ evaluate: () => ({ getContent: () => contenido[n] }) }) } };
  vm.runInNewContext(fuente + '\n;this.__include = include;', caja, { filename: 'Main.js' });
  assert.strictEqual(caja.__include('X'), '<div>\n<b>uno</b>\n</div>\n<script>\n    var a = 1;   \n\n    // <!-- queda -->\n</script>\n');
  // El simulador (el recorrido, el Centro de mando en local, las fotos del manual) arma la página con esa misma función.
  assert.strictEqual(aligerar(contenido.X), caja.__include('X'));
  // Mientras dure el parche se mide (dirección, 30/11/2026): el servidor lleva la cuenta de lo que tarda en aligerar y la
  // página lo trae al final, dentro de una cadena (así no depende de cómo escriba Apps Script un número).
  const medida = vm.runInNewContext(fuente + '\n;include("X"); include("X"); _aligerarMs_();', { HtmlService: caja.HtmlService });
  assert.ok(Number.isInteger(medida) && medida >= 0, 'la cuenta de milisegundos: ' + medida);
  const indice = fs.readFileSync(path.join(WMS, 'Index.html'), 'utf8');
  assert.match(indice, /<script>window\.WMS_ALIGERAR_MS = Number\('<\?= _aligerarMs_\(\) \?>'\);<\/script>\s*<\/body>/, 'va al final de la página, después de todo lo incluido');
  assert.match(incluir('Index', WMS), /window\.WMS_ALIGERAR_MS = Number\('0'\);/, 'y en la página de las pruebas, en cero');
  assert.ok(bytes(incluir('Index', WMS)) < bytes(paginaCruda()), 'la página que usan las pruebas es la aligerada');
});

// ── 2. Aligerar no cambia nada más que espacio en blanco y comentarios del marcado ────────────────────────────────────
test('aligerar: quita del marcado los comentarios, la sangría, los espacios del final y los renglones en blanco', () => {
  const antes = '<div class="a">\n    <!-- un comentario\n         de dos renglones -->\n    <span>uno</span>  \n\t<span>dos</span>\n\n\n    texto suelto\n</div>\n';
  assert.strictEqual(aligerar(antes), '<div class="a">\n<span>uno</span>\n<span>dos</span>\ntexto suelto\n</div>\n');
  // Donde había espacio en blanco sigue habiendo: dos palabras o dos etiquetas en renglones distintos no se pegan.
  assert.strictEqual(aligerar('<p>\n  hola\n  <b>mundo</b>\n</p>'), '<p>\nhola\n<b>mundo</b>\n</p>');
  // Un comentario en medio de un renglón se va sin tocar los espacios de los lados.
  assert.strictEqual(aligerar('<p>uno <!-- x --> dos</p>'), '<p>uno  dos</p>');
  // Los saltos de Windows también.
  assert.strictEqual(aligerar('<div>  \r\n    <b>x</b>\r\n\r\n</div>\r\n'), '<div>\r\n<b>x</b>\n</div>\r\n');
  // La sangría del principio del texto se queda: lo que va delante lo pone quien incluye.
  assert.strictEqual(aligerar('    <div>\n    </div>'), '    <div>\n</div>');
  // Los comentarios condicionales no se tocan.
  assert.strictEqual(aligerar('<div>\n  <!--[if IE]><b>x</b><![endif]-->\n</div>'), '<div>\n<!--[if IE]><b>x</b><![endif]-->\n</div>');
});

test('aligerar: los guiones, los estilos, <pre> y <textarea> salen byte por byte', () => {
  const guion = '<script>\n    const t = `\n        <div>\n            <!-- dentro de una plantilla -->\n        </div>   \n\n    `;\n    // comentario   \n</script>';
  const estilo = '<style>\n    .a {\n        color: red;   \n    }\n\n</style>';
  const pre = '<pre>\n    uno\n\n      dos   \n</pre>';
  const area = '<textarea id="t">\n   tres\n\n</textarea>';
  for (const trozo of [guion, estilo, pre, area]) {
    assert.strictEqual(aligerar(trozo), trozo);
    assert.strictEqual(aligerar('<div>\n    ' + trozo + '\n    <i>x</i>\n</div>'), '<div>\n' + trozo + '\n<i>x</i>\n</div>');
  }
  // En mayúsculas y con atributos, igual.
  const raro = '<SCRIPT type="text/template" data-a="1">\n    <b>   x   </b>\n\n</SCRIPT >';
  assert.strictEqual(aligerar('<p>\n    a\n</p>\n' + raro), '<p>\na\n</p>\n' + raro);
  // Lo que sigue a un guion en el mismo renglón conserva sus espacios (no son sangría).
  assert.strictEqual(aligerar('<b>a</b><script>var x;</script>   <i>b</i>'), '<b>a</b><script>var x;</script>   <i>b</i>');
  // Un «</script>» escrito dentro de un guion como «<\/script>» no lo cierra, igual que en el navegador.
  const conCierre = '<script>\n    var h = \'<script>x()<\\/script>\';\n    var y = 2;\n</script>';
  assert.strictEqual(aligerar('<div>\n    ' + conCierre + '\n</div>'), '<div>\n' + conCierre + '\n</div>');
});

test('aligerar: ante la duda no toca nada, y nunca falla', () => {
  const iguales = [
    '',                                                        // nada
    'function f() {\n    return 1;\n}\n',                       // un guion suelto, sin etiquetas
    '.a {\n    color: red;\n}\n',                               // un estilo suelto
    '<div>\n    <script>\n    var a = 1;\n</div>\n',            // un guion que no cierra
    '<div>\n    var a = 1;\n    </script>\n</div>\n',           // un cierre sin su apertura
    '<div>\n    <style>\n    .a { }\n',                         // un estilo que no cierra
    '<div>\n    <!-- cierra el </script> de arriba -->\n</div>' // una etiqueta protegida nombrada en un comentario
  ];
  for (const t of iguales) assert.strictEqual(aligerar(t), t);
  for (const raro of [null, undefined, 0, 12, {}, []]) assert.strictEqual(aligerar(raro), raro);
  // Un comentario que nombra «<script>»: lo que queda dentro de ese trozo no se toca, y nada se pierde.
  const nota = '<!-- el <script> va abajo -->\n    <div>\n        a\n    </div>\n<script>\n    var a;\n</script>\n    <p>\n        b\n    </p>';
  const salida = aligerar(nota);
  assert.ok(salida.includes('<script>\n    var a;\n</script>'));
  assert.strictEqual(salida.replace(/\s+/g, ' '), nota.replace(/\s+/g, ' '));
});

test('aligerar: aplicarlo dos veces da lo mismo', () => {
  const cruda = paginaCruda();
  const una = aligerar(cruda);
  assert.strictEqual(aligerar(una), una);
  assert.ok(bytes(una) < bytes(cruda));
});

test('la página aligerada: los mismos guiones y estilos, byte por byte, y el mismo marcado', () => {
  const cruda = paginaCruda(), servida = incluir('Index', WMS);
  const a = protegidos(cruda), b = protegidos(servida);
  assert.ok(a.length >= 30, 'la página trae sus guiones y estilos (' + a.length + ')');
  assert.strictEqual(b.length, a.length, 'los mismos trozos protegidos');
  a.forEach((trozo, i) => assert.ok(trozo === b[i], 'el trozo protegido ' + (i + 1) + ' (' + trozo.slice(0, 60).replace(/\s+/g, ' ') + '…) salió distinto'));
  // El marcado: con todo espacio en blanco reducido a uno y sin comentarios, el mismo. Ningún espacio desaparece del todo.
  const plano = (html) => sinComentarios(marcadoDe(html)).replace(/\s+/g, ' ');
  assert.ok(plano(cruda) === plano(servida), 'el marcado cambió en algo más que espacio en blanco y comentarios');
});

test('cada archivo de la página sale aligerado: ninguno se queda como estaba por una etiqueta sin pareja', () => {
  const archivos = archivosDeLaPagina();
  assert.ok(archivos.length >= 29, 'los archivos de la página (' + archivos.length + ')');
  for (const nombre of archivos) {
    const antes = propio(nombre), despues = aligerar(antes);
    const marcado = marcadoDe(despues);
    assert.doesNotMatch(marcado, /\n[ \t]/, nombre + ': queda sangría en el marcado');
    assert.doesNotMatch(marcado, /[ \t]\r?\n/, nombre + ': quedan espacios al final de un renglón');
    assert.doesNotMatch(marcado, /<!--(?!\[)/, nombre + ': queda un comentario');
    assert.doesNotMatch(marcado, /\n\r?\n/, nombre + ': queda un renglón en blanco');
    assert.deepStrictEqual(protegidos(despues), protegidos(antes), nombre + ': sus guiones y estilos, byte por byte');
  }
});

// ── 3. El marcado no depende de su sangría ───────────────────────────────────────────────────────────────────────────
test('el marcado de la página no trae nada que dependa de la sangría', () => {
  for (const nombre of archivosDeLaPagina()) {
    const texto = propio(nombre);
    const marcado = sinComentarios(marcadoDe(texto));
    const deVarios = valoresDeAtributos(marcado).filter((v) => /\n/.test(v));
    assert.deepStrictEqual(deVarios, [], nombre + ': un valor de atributo ocupa más de un renglón; al aligerar perdería su sangría. ' +
      'Escríbelo en un renglón (o protégelo en _aligerar_).');
    assert.doesNotMatch(marcado, /whitespace-pre|white-space\s*:\s*pre/, nombre + ': texto con formato (white-space: pre) en el marcado; ' +
      'al aligerar perdería su sangría. Va en un <pre>, o lo pone el guion.');
    // Las reglas de estilo de la página tampoco: una clase así, puesta en el marcado, dependería de la sangría.
    for (const estilo of protegidos(texto).filter((p) => /^<style/i.test(p))) {
      assert.doesNotMatch(estilo, /white-space\s*:\s*pre/, nombre + ': un estilo con white-space: pre; revisar que no se use en el marcado');
    }
  }
});
