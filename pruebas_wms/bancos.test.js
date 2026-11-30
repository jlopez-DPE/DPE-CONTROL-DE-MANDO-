// bancos.test.js — Los bancos llaman al código del WMS por su nombre: si una función cambia de nombre, que se sepa aquí.
//
// Lo que pasó: el bloque B de la Fase 0 (26/11/2026) volvió privadas 464 funciones internas (les puso «_» al final) y el
// paso C10 (30/11) otras dos. Cuatro bancos las seguían llamando por el nombre viejo: tres del cierre (extracción,
// conteos y devoluciones) y el del packing. Nadie lo vio hasta el 30/11, porque los bancos no corren con las pruebas
// (leen la base del cierre o el SIC). Esta prueba no corre los bancos: mira que lo que nombran exista.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const RAIZ = path.resolve(__dirname, '..');
const WMS = path.join(RAIZ, 'WMS - CLON');
const leer = (...p) => fs.readFileSync(path.join(...p), 'utf8');
const define = (archivo, nombre) => new RegExp('^(?:async\\s+)?function\\s+' + nombre.replace(/[$]/g, '\\$') + '\\s*\\(', 'm').test(leer(WMS, archivo));
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js'));
const defineAlguno = (nombre) => SERVIDOR.some((a) => define(a, nombre));

test('los bancos de pruebas_wms llaman a funciones del WMS que existen', () => {
  const bancos = fs.readdirSync(__dirname).filter((f) => /^banco_.*\.js$/.test(f));
  assert.ok(bancos.length >= 3, 'hay bancos que mirar (' + bancos.length + ')');
  for (const banco of bancos) {
    const texto = leer(__dirname, banco);
    const llamadas = Array.from(new Set(Array.from(texto.matchAll(/\b(?:gas\.ctx|ctx|w\.c)\.([A-Za-z_$][\w$]*)\s*\(/g), (m) => m[1])));
    for (const nombre of llamadas) {
      assert.ok(defineAlguno(nombre), banco + ' llama a ' + nombre + '(), que ya no existe en el WMS con ese nombre (¿se renombró?)');
    }
    // Un banco también puede sacar una función del WMS buscando su texto («function nombre(»), o pedirla por su nombre al
    // contexto (contexto.nombre(…)). Así se rompió banco_auditoria_documentos.js el 30/11 sin que esta prueba lo viera.
    const buscadas = Array.from(new Set(Array.from(texto.matchAll(/['"`]function\s+([A-Za-z_$][\w$]*)\s*\(/g), (m) => m[1])
      .concat(Array.from(texto.matchAll(/\bcontexto\.(_[A-Za-z_$][\w$]*)\s*\(/g), (m) => m[1]))));
    for (const nombre of buscadas) {
      assert.ok(defineAlguno(nombre), banco + ' busca la función ' + nombre + '(), que ya no existe en el WMS con ese nombre (¿se renombró?)');
    }
  }
});

test('los bancos del cierre que corren un módulo del WMS en node lo llaman por los nombres de hoy', () => {
  // banco → el módulo del WMS que evalúa, la función que le llama, y lo que le presta (lo que el módulo espera encontrar).
  const CASOS = [
    { banco: 'banco_extraccion.py', modulo: 'Controller_Exportador.js', llama: ['exportarInstantanea_'] },
    { banco: 'banco_conteos_base.py', modulo: 'Controller_ConteosCierre.js', llama: ['getReporteConteosCierre_'] },
    { banco: 'banco_devoluciones.py', modulo: 'Controller_Expediente.js', llama: ['_expDevoluciones_'] },
  ];
  for (const c of CASOS) {
    const texto = leer(RAIZ, 'cierre_semanal', c.banco);
    assert.ok(texto.indexOf(c.modulo) >= 0, c.banco + ' corre ' + c.modulo);
    for (const nombre of c.llama) {
      assert.ok(define(c.modulo, nombre), c.modulo + ' ya no define ' + nombre + '(): ' + c.banco + ' la llama');
      assert.ok(new RegExp('[^\\w$]' + nombre.replace(/[$]/g, '\\$') + '\\(').test(texto), c.banco + ' llama a ' + nombre + '()');
    }
    // Lo que el banco le presta al módulo (global.nombre=...): el módulo tiene que usarlo con ese mismo nombre.
    const prestado = Array.from(new Set(Array.from(texto.matchAll(/global\.([A-Za-z_$][\w$]*)\s*=/g), (m) => m[1])));
    const modulo = leer(WMS, c.modulo);
    for (const nombre of prestado) {
      assert.ok(new RegExp('(^|[^\\w$.])' + nombre.replace(/[$]/g, '\\$') + '\\b').test(modulo),
        c.banco + ' le presta «' + nombre + '» a ' + c.modulo + ', que ya no lo usa con ese nombre (¿se renombró?)');
    }
  }
});
