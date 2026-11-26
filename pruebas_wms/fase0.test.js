/**
 * fase0.test.js — Fase 0, primera tanda (26/11/2026): cerrar la puerta del servidor.
 *
 * En Apps Script, toda función de nivel superior cuyo nombre no termina en «_» se puede llamar desde el navegador, con sesión
 * o sin ella. Esta tanda vuelve privadas las más peligrosas y les pone guardia a las que tienen que seguir públicas porque
 * un disparador o el menú del libro las buscan por su nombre.
 *
 *   node --test pruebas_wms/fase0.test.js
 */
const { test } = require('node:test');
const assert = require('node:assert');
const { crearGas } = require('./gas_falso');

/** Solo las guardias, sin el resto del WMS. */
function soloGuardias() {
  return crearGas({ archivos: ['Guardias.js'] });
}

/** Un disparador de mentira instalado en el proyecto, que apunta a `funcion`. */
function disparador(gas, funcion) {
  return gas.ctx.ScriptApp.newTrigger(funcion).timeBased().everyMinutes(5).create();
}

// ── Las guardias ─────────────────────────────────────────────────────────────

test('_esDisparoReal_: pasa el disparador de verdad de esa función, y nadie más', () => {
  const gas = soloGuardias(), es = gas.ctx._esDisparoReal_;
  const suyo = disparador(gas, 'exportarInstantaneaADrive'), ajeno = disparador(gas, 'otraFuncion');
  assert.strictEqual(es(undefined, 'exportarInstantaneaADrive'), false, 'sin sobre: así llama el navegador');
  assert.strictEqual(es({}, 'exportarInstantaneaADrive'), false, 'un sobre vacío');
  assert.strictEqual(es('trg-123', 'exportarInstantaneaADrive'), false, 'un texto no es un sobre');
  assert.strictEqual(es({ triggerUid: 'inventado' }, 'exportarInstantaneaADrive'), false, 'un número de disparador inventado');
  assert.strictEqual(es({ triggerUid: ajeno.getUniqueId() }, 'exportarInstantaneaADrive'), false, 'el disparador de otra función');
  assert.strictEqual(es({ triggerUid: suyo.getUniqueId() }, 'exportarInstantaneaADrive'), true, 'su disparador');
  assert.strictEqual(es({ triggerUid: suyo.getUniqueId() }), true, 'sin decir la función, basta que el disparador exista');
});

test('_esDisparoReal_ donde el proyecto no deja mirar sus disparadores (el original): por el sobre', () => {
  const gas = soloGuardias(), es = gas.ctx._esDisparoReal_;
  gas.sinPermisoDeDisparadores = true;
  const FULL = gas.ctx.ScriptApp.AuthMode.FULL;
  assert.strictEqual(es({ triggerUid: 'trg-1', authMode: FULL }, 'exportarInstantaneaADrive'), true, 'el sobre de un disparador de verdad');
  // Lo que un navegador puede mandar: textos, números, listas y objetos simples. Ninguno pasa.
  for (const falso of ['FULL', 1, true, ['FULL'], {}, { toString: 'FULL' }, { valueOf: 'FULL', name: 'FULL' }, null, undefined]) {
    assert.strictEqual(es({ triggerUid: 'trg-1', authMode: falso }, 'exportarInstantaneaADrive'), false, 'authMode = ' + JSON.stringify(falso));
  }
  assert.strictEqual(es({ authMode: FULL }, 'exportarInstantaneaADrive'), false, 'sin número de disparador tampoco');
});

test('_esMenuDelLibro_: solo donde hay interfaz del libro', () => {
  const gas = soloGuardias();
  assert.strictEqual(gas.ctx._esMenuDelLibro_(), false, 'desde el web app (y desde un disparador) no hay interfaz: getUi() lanza');
  gas.ctx.SpreadsheetApp.getUi = () => ({});
  assert.strictEqual(gas.ctx._esMenuDelLibro_(), true, 'desde el menú o el editor del libro');
});
