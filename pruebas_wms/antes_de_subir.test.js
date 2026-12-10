// antes_de_subir.test.js — La orden de antes de subir mira el archivo de cada paso, no su último argumento (10/12/2026).
//
// El 10/12/2026, al subir la 151, «Banco del cierre · M2, la comparación» salió como «no pasa» sin correr y sin una
// línea que lo dijera: la orden buscaba como archivo su último argumento, que es la opción `--sin-sic`. Esta prueba
// carga la orden sin correrla y mira que cada paso apunte a un archivo que existe.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const ORDEN = path.join(__dirname, 'antes_de_subir.js');

test('la orden se puede cargar sin correr nada (si no, cargarla aquí correría los bancos)', () => {
  assert.ok(/if \(require\.main === module\)/.test(fs.readFileSync(ORDEN, 'utf8')), 'antes_de_subir.js corre al cargarlo');
});

test('cada paso apunta a un archivo que existe, aunque lleve opciones detrás', () => {
  const fuente = fs.readFileSync(ORDEN, 'utf8');
  if (!/if \(require\.main === module\)/.test(fuente)) assert.fail('no se puede cargar sin correr');
  const { PASOS, archivoDelPaso } = require(ORDEN);
  assert.ok(PASOS.length >= 19, 'son ' + PASOS.length + ' pasos');
  for (const p of PASOS) {
    const archivo = archivoDelPaso(p);
    if (p.args[0] === '--test') { assert.strictEqual(archivo, null, p.nombre); continue; }
    assert.ok(archivo && /\.(py|js)$/i.test(archivo), p.nombre + ': sin guion');
    assert.ok(fs.existsSync(archivo), p.nombre + ': no existe ' + archivo);
  }
  const conOpcion = PASOS.filter((p) => p.args.length > 1 && /^--/.test(String(p.args[p.args.length - 1])));
  assert.ok(conOpcion.length >= 1, 'hay al menos un paso con una opción detrás (la comparación, con --sin-sic)');
  assert.ok(conOpcion.every((p) => /\.(py|js)$/i.test(archivoDelPaso(p))), 'y su archivo es el guion, no la opción');
});
