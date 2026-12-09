// antes_de_subir.js — TODO lo que tiene que pasar antes de cada subida al clon, en una sola orden.
//
// Decisión de la dirección del 30/11/2026: «los bancos: que corran antes de cada subida, no solo cuando se te ocurra
// correr uno». Cuatro bancos estuvieron rotos del 26 al 30/11 sin que nadie lo viera, porque no corren con las pruebas.
//
//   node pruebas_wms/antes_de_subir.js              todo
//   node pruebas_wms/antes_de_subir.js --grupo sic  solo un grupo, para probar esta orden: termina en «PARCIAL», no vale para subir
//   node pruebas_wms/antes_de_subir.js --sin-sic    sin los bancos que leen el SIC en vivo (si el SIC no contesta). Lo dice al final:
//                                                   una subida así va con esa salvedad escrita.
//
// Qué corre, en este orden:
//   1. Las pruebas de Node (entre ellas el peso de la página y que los bancos nombren funciones que existen).
//   2. El recorrido de la página entera y el Centro de mando, en un Edge sin ventana.
//   3. Los bancos del dibujo (los renderizadores de los reportes, con un DOM de mentira).
//   4. Los bancos del cierre que corren módulos del WMS contra la base del cierre, el banco de lo que el cierre le publica
//      al Centro de mando, y «Quién responde» de ida y vuelta (el WMS deja su tabla, el cierre la lee y el WMS la enseña).
//   5. Los bancos en vivo: el WMS de verdad en Node contra el SIC (solo lectura, directo a la base). Corren de día, con
//      freno (dirección, 02/12/2026): si una consulta tarda más de lo normal, el banco la corta y termina con el código 4.
//      Eso no tumba la subida: la deja «con salvedad», dicha al final.
//
// Los bancos de 4 y 5 no corren junto con una vuelta del cierre ni justo antes: si hay una corriendo (logs/ciclo.lock) o
// falta poco para la siguiente, esto espera a que termine. Nada de aquí escribe en el SIC ni en producción.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const RAIZ = path.resolve(__dirname, '..');
const CIERRE = path.join(RAIZ, 'cierre_semanal');
const PYTHON = path.join(CIERRE, '.venv', 'Scripts', 'python.exe');
const SIN_SIC = process.argv.includes('--sin-sic');
// --grupo <pruebas|pagina|dibujo|base|sic>: corre solo ese grupo, para probar esta misma orden. NO vale como la orden completa:
// termina diciendo «PARCIAL», nunca «LISTO PARA SUBIR».
const SOLO = process.argv.includes('--grupo') ? String(process.argv[process.argv.indexOf('--grupo') + 1] || '') : '';
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

const PASOS = [
  { grupo: 'pruebas', nombre: 'Pruebas de Node', cmd: process.execPath, args: ['--test'], cwd: __dirname, minutos: 5 },
  { grupo: 'pagina', nombre: 'Recorrido de la página', cmd: process.execPath, args: [path.join(__dirname, 'manual', 'recorrido.js')], cwd: RAIZ, minutos: 8 },
  { grupo: 'pagina', nombre: 'Centro de mando en local', cmd: process.execPath, args: [path.join(__dirname, 'manual', 'mando_local.js')], cwd: RAIZ, minutos: 8 },
  { grupo: 'pagina', nombre: 'Centro de mando en local, las portadas nuevas', cmd: process.execPath, args: [path.join(__dirname, 'manual', 'mando_guia_local.js')], cwd: RAIZ, minutos: 8 },
  { grupo: 'pagina', nombre: 'Mis tareas en local, la asignación (M2, pieza 4.7)', cmd: process.execPath, args: [path.join(__dirname, 'manual', 'asignar_local.js')], cwd: RAIZ, minutos: 3 },
  { grupo: 'pagina', nombre: 'Mis tareas en local, los cíclicos de hoy (M2, pieza 4.8)', cmd: process.execPath, args: [path.join(__dirname, 'manual', 'ciclicos_local.js')], cwd: RAIZ, minutos: 3 },
  { grupo: 'dibujo', nombre: 'Banco del dibujo · Expediente', cmd: process.execPath, args: [path.join(__dirname, 'banco_render_expediente.js')], cwd: RAIZ, minutos: 3 },
  { grupo: 'dibujo', nombre: 'Banco del dibujo · Packing', cmd: process.execPath, args: [path.join(__dirname, 'banco_render_packing.js')], cwd: RAIZ, minutos: 3 },
  { grupo: 'dibujo', nombre: 'Banco del dibujo · Auditoría de documentos', cmd: process.execPath, args: [path.join(__dirname, 'banco_render_auditoria_documentos.js')], cwd: RAIZ, minutos: 3 },
  { grupo: 'base', nombre: 'Banco del cierre · extracción', cmd: PYTHON, args: [path.join(CIERRE, 'banco_extraccion.py')], cwd: RAIZ, minutos: 5 },
  { grupo: 'base', nombre: 'Banco del cierre · conteos en la base', cmd: PYTHON, args: [path.join(CIERRE, 'banco_conteos_base.py')], cwd: RAIZ, minutos: 5 },
  { grupo: 'base', nombre: 'Banco del cierre · devoluciones', cmd: PYTHON, args: [path.join(CIERRE, 'banco_devoluciones.py')], cwd: RAIZ, minutos: 5 },
  // Desde el 02/12/2026 (M2, bloque 1). El banco del Centro de mando estuvo fallando del 30/11 al 02/12 sin que nadie lo
  // viera, porque no corría aquí. Los dos le preguntan al SIC quién registró las entradas (directo a la base, con tope de
  // 20 s): si esa pregunta se corta, el banco termina con el código 4 y la subida va con esa salvedad.
  { grupo: 'base', nombre: 'Banco del cierre · Centro de mando', cmd: PYTHON, args: [path.join(CIERRE, 'banco_mando.py')], cwd: RAIZ, minutos: 5, corte: true },
  // Desde el 02/12/2026: la R28 (facturas anuladas con movimiento en el kárdex). También le pregunta al SIC, directo a la
  // base y con freno de 20 s: si se corta, termina con el código 4 y la subida va con esa salvedad.
  { grupo: 'base', nombre: 'Banco del cierre · R28 (facturas anuladas)', cmd: PYTHON, args: [path.join(CIERRE, 'banco_r28.py')], cwd: RAIZ, minutos: 5, corte: true },
  // Desde el 07/12/2026 (M2, bloque 3): el motor de M2, su buzón y la escalera. Los dos últimos crean la capa de M2 dentro de
  // una transacción que se deshace; no le preguntan al SIC.
  { grupo: 'base', nombre: 'Banco del cierre · M2, el motor', cmd: PYTHON, args: [path.join(CIERRE, 'banco_m2.py')], cwd: RAIZ, minutos: 3 },
  { grupo: 'base', nombre: 'Banco del cierre · M2, el buzón', cmd: PYTHON, args: [path.join(CIERRE, 'banco_m2_buzon.py')], cwd: RAIZ, minutos: 3 },
  { grupo: 'base', nombre: 'Banco del cierre · M2, la escalera', cmd: PYTHON, args: [path.join(CIERRE, 'banco_m2_escalera.py')], cwd: RAIZ, minutos: 3 },
  // Desde el 08/12/2026 (M2, bloque 4): la comparación con el conteo anterior. Lee la base del cierre sin tocar la caché de
  // producción; aquí no la coteja con el SIC (--sin-sic).
  { grupo: 'base', nombre: 'Banco del cierre · M2, la comparación', cmd: PYTHON, args: [path.join(CIERRE, 'banco_m2_comparar.py'), '--sin-sic'], cwd: RAIZ, minutos: 3 },
  // Desde el 08/12/2026 (M2, pieza 4.5): la fecha de la tanda de cada capa y la decisión de política. La parte con base
  // corre dentro de una transacción que se deshace; no corre con el cierre en marcha ni cerca de su próxima vuelta.
  { grupo: 'base', nombre: 'Banco del cierre · M2, la tanda y la política', cmd: PYTHON, args: [path.join(CIERRE, 'banco_m2_repartir.py')], cwd: RAIZ, minutos: 3 },
  { grupo: 'base', nombre: 'Banco del cierre · M2, el recuento y el número del SIC', cmd: PYTHON, args: [path.join(CIERRE, 'banco_m2_recontar.py')], cwd: RAIZ, minutos: 3 },
  { grupo: 'base', nombre: 'Banco del cierre · M2, los cíclicos del día', cmd: PYTHON, args: [path.join(CIERRE, 'banco_m2_ciclicos.py')], cwd: RAIZ, minutos: 3 },
  { grupo: 'base', nombre: 'Quién responde · ida y vuelta (WMS → cierre → WMS)', cmd: process.execPath, args: [path.join(__dirname, 'manual', 'ida_y_vuelta.js')], cwd: RAIZ, minutos: 6 },
  { grupo: 'sic', nombre: 'Banco en vivo · Packing', cmd: process.execPath, args: [path.join(__dirname, 'banco_packing.js')], cwd: RAIZ, minutos: 8 },
  { grupo: 'sic', nombre: 'Banco en vivo · Expediente', cmd: process.execPath, args: [path.join(__dirname, 'banco_expediente.js')], cwd: RAIZ, minutos: 10 },
  { grupo: 'sic', nombre: 'Banco en vivo · Auditoría de documentos', cmd: process.execPath, args: [path.join(__dirname, 'banco_auditoria_documentos.js')], cwd: RAIZ, minutos: 10 },
];

/** Cuántos segundos faltan para la próxima vuelta completa del cierre (cada 30 minutos), o null si no se sabe. */
function segundosParaLaVuelta() {
  try {
    const v = JSON.parse(fs.readFileSync(path.join(CIERRE, 'logs', 'vueltas.json'), 'utf8'));
    const inicio = new Date(String(v.completa.inicio).replace(' ', 'T')).getTime();
    if (!inicio) return null;
    let proxima = inicio;
    while (proxima <= Date.now()) proxima += 30 * 60 * 1000;
    return Math.round((proxima - Date.now()) / 1000);
  } catch (e) { return null; }
}
/**
 * El archivo que corre el paso: su guion (.py o .js), no su último argumento. Un paso puede llevar opciones detrás
 * (`--sin-sic`); el 10/12/2026 eso hizo que el banco de la comparación contara como «no pasa» sin correr y sin decirlo.
 * Las pruebas de Node (`--test`) no tienen archivo.
 */
function archivoDelPaso(p) {
  if (p.args[0] === '--test') return null;
  return p.args.find((a) => /\.(py|js)$/i.test(String(a))) || null;
}

const hayVuelta = () => fs.existsSync(path.join(CIERRE, 'logs', 'ciclo.lock'));

/** Antes de un banco que toca la base del cierre o el SIC: que no haya una vuelta corriendo ni a punto de arrancar. */
async function esperarAlCierre(minutosDelBanco) {
  const margen = Math.max(3, minutosDelBanco > 5 ? 5 : 3) * 60;
  for (let i = 0; i < 200; i++) {
    const faltan = segundosParaLaVuelta();
    if (hayVuelta()) { if (i % 6 === 0) console.log('     (hay una vuelta del cierre corriendo: espero a que termine)'); await espera(5000); continue; }
    if (faltan !== null && faltan < margen) {
      if (i % 6 === 0) console.log('     (faltan ' + faltan + ' s para la vuelta del cierre: espero a que pase)');
      await espera(5000);
      continue;
    }
    return;
  }
  throw new Error('la vuelta del cierre no termina: no corro bancos junto con ella');
}

// Se puede cargar sin correr nada (antes_de_subir.test.js): solo corre cuando se llama como orden.
module.exports = { PASOS, archivoDelPaso };

if (require.main === module) (async function () {
  const resultados = [];
  let peso = '';
  for (const p of PASOS.filter((x) => !SOLO || x.grupo === SOLO)) {
    if (p.grupo === 'sic' && SIN_SIC) { resultados.push({ p, salto: true }); console.log('  --     ' + p.nombre + ': no corre (--sin-sic)'); continue; }
    const archivo = archivoDelPaso(p);
    if (archivo && !fs.existsSync(archivo)) {
      resultados.push({ p, ok: false, resumen: 'no existe ' + path.basename(archivo) });
      console.log('  FALLA  ' + p.nombre + ' · no existe ' + path.basename(archivo));
      continue;
    }
    if (p.grupo === 'base' || p.grupo === 'sic') await esperarAlCierre(p.minutos);
    const t0 = Date.now();
    const r = spawnSync(p.cmd, p.args, { cwd: p.cwd, encoding: 'utf8', timeout: p.minutos * 60 * 1000, maxBuffer: 64 * 1024 * 1024, env: Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8' }) });
    // Primero lo que el paso dice (la salida) y después sus avisos: el resumen es el último renglón de lo que dice.
    const dice = String(r.stdout || '').split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const lineas = dice.concat(String(r.stderr || '').split(/\r?\n/).map((l) => l.trim()).filter(Boolean));
    // Un banco en vivo que cortó su consulta por el freno (código 4): no es una falla del WMS, es el SIC lento.
    const cortado = (p.grupo === 'sic' || p.corte === true) && r.status === 4;
    const ok = (r.status === 0 && !r.error) || cortado;
    const pesa = lineas.find((l) => l.indexOf('la página pesa') >= 0);
    if (pesa) peso = pesa.replace(/^[^l]*/, '');
    // El resumen: en las pruebas de Node, las cuentas; en lo demás, el último renglón que dice algo.
    const cuenta = ['tests', 'pass', 'fail'].map((k) => (lineas.find((l) => new RegExp('^\\S* ?' + k + ' \\d+').test(l)) || '').replace(/^\S* ?/, '')).filter(Boolean).join(' · ');
    const resumen = r.error ? String(r.error.message) : (p.args[0] === '--test' && cuenta ? cuenta : (dice[dice.length - 1] || lineas[lineas.length - 1] || '').slice(0, 110));
    resultados.push({ p, ok, cortado, resumen, segundos: Math.round((Date.now() - t0) / 1000) });
    console.log((cortado ? '  CORTE  ' : ok ? '  ok     ' : '  FALLA  ') + p.nombre + ' · ' + Math.round((Date.now() - t0) / 1000) + ' s · ' + resumen);
    if (!ok) lineas.filter((l) => /FALL|✖|Error|not ok/i.test(l)).slice(0, 8).forEach((l) => console.log('           ' + l.slice(0, 160)));
  }
  const fallan = resultados.filter((x) => !x.salto && !x.ok), saltados = resultados.filter((x) => x.salto), cortados = resultados.filter((x) => x.cortado);
  console.log('');
  if (peso) console.log(peso);
  if (fallan.length) {
    console.log('NO SUBIR: ' + fallan.length + ' de ' + (resultados.length - saltados.length) + ' no pasan (' + fallan.map((x) => x.p.nombre).join('; ') + ').');
    process.exit(1);
  }
  console.log((SOLO ? 'PARCIAL (solo el grupo «' + SOLO + '», no es la orden completa): pasan ' : 'LISTO PARA SUBIR: pasan los ') + (resultados.length - saltados.length - cortados.length) + ' pasos.' +
    (saltados.length ? ' OJO: no corrieron los ' + saltados.length + ' bancos que leen el SIC (--sin-sic): la subida va con esa salvedad.' : '') +
    (cortados.length ? ' OJO: el freno cortó ' + cortados.length + ' (' + cortados.map((x) => x.p.nombre).join('; ') + '): el SIC iba lento. La subida va con esa salvedad.' : ''));
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
