// fotos_maqueta.js — Saca fotos de la maqueta del Manual (salida/manual.html) con Edge sin ventana, para enseñarla.
// No es parte del manual: son las capturas de la propuesta. Sin librerías (DevTools por WebSocket).
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');

const PAGINA = pathToFileURL(path.join(__dirname, 'salida', 'manual.html')).href;
const SALIDA = path.join(__dirname, 'capturas');
const EDGE = ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe'].find((p) => fs.existsSync(p));
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

// Cada foto: rol, tamaño de la ventana y lo que se hace en la página antes de dispararla.
const IR = (id) => `document.querySelector('.mn-sec[data-sec="${id}"]').scrollIntoView({ block: 'start' }); true`;
const FOTOS = [
  { nombre: '1-portada', rol: 'ALMACEN', ancho: 1280, alto: 800, antes: [] },
  { nombre: '2-leccion-foto', rol: 'ALMACEN', ancho: 1280, alto: 900, antes: [IR('contar'), 1500,
    `(function () { const f = document.querySelector('figure[data-cap="conteo"]'); f.querySelectorAll('[data-n="6"]').forEach((x) => x.classList.add('on')); return true; })()`] },
  { nombre: '3-leccion-pasos', rol: 'ALMACEN', ancho: 1280, alto: 900, antes: [IR('contar'), 1500,
    `document.querySelector('.mn-sec[data-sec="contar"] .mn-pasos').scrollIntoView({ block: 'start' }); true`, 300] },
  { nombre: '4-caso', rol: 'ALMACEN', ancho: 1280, alto: 800, antes: [IR('casos'), 300,
    `document.querySelector('[data-caso="0"]').click(); true`, 200, `document.querySelector('[data-op="1"]').click(); true`, 400] },
  { nombre: '5-equipo', rol: 'ADMIN', ancho: 1280, alto: 800, antes: [
    `document.querySelector('[data-accion="aprendi"][data-id="como-usar"]').click(); true`, 500, IR('avance-mio'), 300,
    `document.querySelector('[data-accion="equipo"]').click(); true`, 600, IR('avance-mio'), 200] },
  { nombre: '6-celular', rol: 'ALMACEN', ancho: 390, alto: 800, movil: true, antes: [IR('contar'), 1500] },
];

async function abrirEdge() {
  const perfil = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_manual_'));
  const proc = spawn(EDGE, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
                            '--remote-debugging-port=0', '--user-data-dir=' + perfil, 'about:blank'], { stdio: 'ignore' });
  let puerto = 0;
  for (let i = 0; i < 100 && !puerto; i++) { await espera(100); try { puerto = parseInt(fs.readFileSync(path.join(perfil, 'DevToolsActivePort'), 'utf8').split('\n')[0], 10) || 0; } catch (e) {} }
  if (!puerto) { proc.kill(); throw new Error('Edge no abrió su puerto de depuración'); }
  let destino = null;
  for (let i = 0; i < 50 && !destino; i++) { destino = (await (await fetch('http://127.0.0.1:' + puerto + '/json/list')).json()).find((t) => t.type === 'page'); if (!destino) await espera(100); }
  const ws = new WebSocket(destino.webSocketDebuggerUrl);
  await new Promise((ok, mal) => { ws.onopen = ok; ws.onerror = () => mal(new Error('no pude conectar con Edge')); });
  let n = 0;
  const pendientes = new Map(), consola = [];
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pendientes.has(m.id)) { const p = pendientes.get(m.id); pendientes.delete(m.id); m.error ? p.mal(new Error(m.error.message)) : p.ok(m.result); }
    else if (m.method === 'Runtime.exceptionThrown') consola.push('excepción: ' + (m.params.exceptionDetails.exception && m.params.exceptionDetails.exception.description || m.params.exceptionDetails.text));
    else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') consola.push('error: ' + m.params.args.map((a) => a.value || a.description || '').join(' '));
  };
  const llamar = (metodo, params) => new Promise((ok, mal) => { const id = ++n; pendientes.set(id, { ok, mal }); ws.send(JSON.stringify({ id, method: metodo, params: params || {} })); });
  const evaluar = async (expr) => {
    const r = await llamar('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error('en la página: ' + (r.exceptionDetails.exception && r.exceptionDetails.exception.description || r.exceptionDetails.text));
    return r.result.value;
  };
  const cerrar = async () => { try { ws.close(); } catch (e) {} proc.kill(); await espera(400); try { fs.rmSync(perfil, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (e) {} };
  await llamar('Page.enable');
  await llamar('Runtime.enable');
  return { llamar, evaluar, cerrar, consola };
}

(async function () {
  fs.mkdirSync(SALIDA, { recursive: true });
  const pedidas = process.argv.slice(2);
  const edge = await abrirEdge();
  try {
    for (const f of FOTOS.filter((x) => !pedidas.length || pedidas.some((p) => x.nombre.indexOf(p) >= 0))) {
      await edge.llamar('Emulation.setDeviceMetricsOverride', { width: f.ancho, height: f.alto, deviceScaleFactor: f.movil ? 2 : 1, mobile: !!f.movil });
      await edge.llamar('Page.navigate', { url: 'about:blank' });
      await edge.llamar('Page.navigate', { url: PAGINA + '?rol=' + f.rol });
      let lista = false;
      for (let i = 0; i < 150 && !lista; i++) { await espera(200); try { lista = await edge.evaluar('document.readyState === "complete" && window.__lista === true'); } catch (e) {} }
      if (!lista) throw new Error(f.nombre + ': la maqueta no terminó de cargar');
      await edge.evaluar('sessionStorage.clear(); true');
      for (const paso of f.antes) { if (typeof paso === 'number') await espera(paso); else await edge.evaluar(paso); }
      await espera(400);
      const foto = await edge.llamar('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(path.join(SALIDA, f.nombre + '.png'), Buffer.from(foto.data, 'base64'));
      console.log(f.nombre + '.png · ' + f.ancho + '×' + f.alto + ' · ' + Math.round(foto.data.length * 0.75 / 1024) + ' KB');
    }
  } finally {
    if (edge.consola.length) console.log('consola de la página:\n   ' + edge.consola.slice(0, 10).join('\n   '));
    await edge.cerrar();
  }
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
