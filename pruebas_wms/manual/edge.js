// edge.js — Un Edge (o Chrome) sin ventana, manejado por su protocolo de depuración (DevTools). Sin librerías: Node trae
// WebSocket y fetch. Lo usan capturas.js (las fotos del manual) y fotos.js (las capturas para revisar el manual).
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

const NAVEGADOR = ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
                   'C:/Program Files/Google/Chrome/Application/chrome.exe'].find((p) => fs.existsSync(p));
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

async function abrirEdge() {
  if (!NAVEGADOR) throw new Error('no encuentro Edge ni Chrome en esta PC');
  const perfil = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_manual_'));
  const proc = spawn(NAVEGADOR, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
                                 '--remote-debugging-port=0', '--user-data-dir=' + perfil, 'about:blank'], { stdio: 'ignore' });
  let puerto = 0;
  for (let i = 0; i < 100 && !puerto; i++) {
    await espera(100);
    try { puerto = parseInt(fs.readFileSync(path.join(perfil, 'DevToolsActivePort'), 'utf8').split('\n')[0], 10) || 0; } catch (e) {}
  }
  if (!puerto) { proc.kill(); throw new Error('el navegador no abrió su puerto de depuración'); }
  let destino = null;
  for (let i = 0; i < 50 && !destino; i++) {
    destino = (await (await fetch('http://127.0.0.1:' + puerto + '/json/list')).json()).find((t) => t.type === 'page');
    if (!destino) await espera(100);
  }
  const ws = new WebSocket(destino.webSocketDebuggerUrl);
  await new Promise((ok, mal) => { ws.onopen = ok; ws.onerror = () => mal(new Error('no pude conectar con el navegador')); });
  let n = 0;
  const pendientes = new Map(), consola = [];
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pendientes.has(m.id)) { const p = pendientes.get(m.id); pendientes.delete(m.id); m.error ? p.mal(new Error(m.error.message)) : p.ok(m.result); }
    else if (m.method === 'Runtime.exceptionThrown') consola.push('excepción: ' + ((m.params.exceptionDetails.exception && m.params.exceptionDetails.exception.description) || m.params.exceptionDetails.text));
    else if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(m.params.type)) {
      const texto = m.params.args.map((a) => a.value || a.description || '').join(' ');
      if (texto.indexOf('cdn.tailwindcss.com should not be used in production') < 0) consola.push(m.params.type + ': ' + texto);
    }
  };
  const llamar = (metodo, params) => new Promise((ok, mal) => { const id = ++n; pendientes.set(id, { ok, mal }); ws.send(JSON.stringify({ id, method: metodo, params: params || {} })); });
  const evaluar = async (expr) => {
    const r = await llamar('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error('en la página: ' + ((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text));
    return r.result.value;
  };
  /** Abre una página y espera a que diga que está lista (window.__lista o lo que diga `condicion`). */
  const abrir = async (url, condicion) => {
    await llamar('Page.navigate', { url: 'about:blank' });
    await llamar('Page.navigate', { url });
    let lista = false;
    for (let i = 0; i < 150 && !lista; i++) { await espera(200); try { lista = await evaluar('document.readyState === "complete" && (' + (condicion || 'window.__lista === true') + ')'); } catch (e) {} }
    if (!lista) throw new Error('la página no terminó de cargar: ' + url.slice(-60));
    await evaluar('document.fonts ? document.fonts.ready.then(function () { return true; }) : true');
  };
  const cerrar = async () => {
    try { ws.close(); } catch (e) {}
    proc.kill();
    await espera(400);
    try { fs.rmSync(perfil, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (e) {}
  };
  await llamar('Page.enable');
  await llamar('Runtime.enable');
  return { llamar, evaluar, abrir, cerrar, consola };
}

module.exports = { abrirEdge, espera };
