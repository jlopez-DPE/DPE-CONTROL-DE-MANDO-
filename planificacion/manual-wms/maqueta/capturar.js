// capturar.js — Saca la foto de una pantalla con Edge sin ventana (protocolo DevTools, sin librerías) y calcula desde
// el DOM dónde va cada marca numerada. Escribe ManImg_<id>.html (WebP en data URI) y agrega la entrada a Manual_Capturas.html.
// Mismo formato que el manual de la Plataforma Comercial: posiciones y tamaños en PORCENTAJE de la foto.
//   node capturar.js            → todas las pantallas de PANTALLAS
//   node capturar.js conteo     → solo esa
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { pathToFileURL } = require('node:url');

const AQUI = __dirname;
const EDGE = ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
              'C:/Program Files/Google/Chrome/Application/chrome.exe'].find((p) => fs.existsSync(p));
const ESCALA = 1.5, CALIDAD = 74;

// Cada foto: la página, el tamaño de la ventana, a qué esperar y sus marcas [expresión, texto].
// En las expresiones hay dos ayudas: q(selector) = los elementos visibles; txt(texto, raíz) = el elemento más interno con ese texto.
const PANTALLAS = [
  // recorte: la zona de trabajo, sin el menú del WMS (así la foto se lee también en un celular)
  { id: 'conteo', titulo: 'Contar una tarea', archivo: 'pantalla_conteo.html', ancho: 1080, alto: 640, esperar: 'window.__lista === true', recorte: 'q("main")[0]',
    marcas: [
      ['q("#exec-ref")[0].parentElement', 'El conteo que estás haciendo. «Conteo Iniciado»: la hoja ya se imprimió y puedes contar.'],
      ['q("#btn-print-res")[0].parentElement', 'La hoja para contar. Se imprime una sola vez; por eso aquí ya está apagada.'],
      ['q("#exec-list > div")[1].querySelector(".col-span-2 span")', 'La unidad del producto: aquí, FARDOS.'],
      ['q("#exec-list .master-input")[1]', 'Arriba: los fardos o cajas COMPLETOS.'],
      ['q("#exec-list .child-input")[1]', 'Abajo: los paquetes sueltos, en su propio renglón.'],
      ['q("#exec-list .total-cell")[1]', 'El total ya convertido: 3 fardos y 8 paquetes son 3.8.'],
      ['q("#btn-finalizar")[0]', 'Cuando terminaste de contar todo.'],
    ] },
];

const espera = (ms) => new Promise((r) => setTimeout(r, ms));

async function abrirEdge() {
  if (!EDGE) throw new Error('no encuentro Edge ni Chrome en esta PC');
  const perfil = fs.mkdtempSync(path.join(os.tmpdir(), 'wms_manual_'));
  const proc = spawn(EDGE, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
                            '--remote-debugging-port=0', '--user-data-dir=' + perfil, 'about:blank'], { stdio: 'ignore' });
  let puerto = 0;
  for (let i = 0; i < 100 && !puerto; i++) {
    await espera(100);
    try { puerto = parseInt(fs.readFileSync(path.join(perfil, 'DevToolsActivePort'), 'utf8').split('\n')[0], 10) || 0; } catch (e) {}
  }
  if (!puerto) { proc.kill(); throw new Error('Edge no abrió su puerto de depuración'); }
  let destino = null;
  for (let i = 0; i < 50 && !destino; i++) {
    const lista = await (await fetch('http://127.0.0.1:' + puerto + '/json/list')).json();
    destino = lista.find((t) => t.type === 'page');
    if (!destino) await espera(100);
  }
  const ws = new WebSocket(destino.webSocketDebuggerUrl);
  await new Promise((ok, mal) => { ws.onopen = ok; ws.onerror = () => mal(new Error('no pude conectar con Edge')); });
  let n = 0;
  const pendientes = new Map(), consola = [];
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pendientes.has(m.id)) { const p = pendientes.get(m.id); pendientes.delete(m.id); m.error ? p.mal(new Error(m.error.message)) : p.ok(m.result); }
    else if (m.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(m.params.type)) consola.push(m.params.type + ': ' + m.params.args.map((a) => a.value || a.description || '').join(' '));
    else if (m.method === 'Runtime.exceptionThrown') consola.push('excepción: ' + (m.params.exceptionDetails.exception && m.params.exceptionDetails.exception.description || m.params.exceptionDetails.text));
  };
  const llamar = (metodo, params) => new Promise((ok, mal) => { const id = ++n; pendientes.set(id, { ok, mal }); ws.send(JSON.stringify({ id, method: metodo, params: params || {} })); });
  const evaluar = async (expr) => {
    const r = await llamar('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error('en la página: ' + (r.exceptionDetails.exception && r.exceptionDetails.exception.description || r.exceptionDetails.text));
    return r.result.value;
  };
  const cerrar = async () => {
    try { ws.close(); } catch (e) {}
    proc.kill();
    await espera(400);
    try { fs.rmSync(perfil, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (e) {}
  };
  await llamar('Page.enable');
  await llamar('Runtime.enable');
  return { llamar, evaluar, cerrar, consola };
}

// Las ayudas que corren dentro de la página, y la medida de cada marca en píxeles de la ventana.
const MEDIR = (marcas) => `(function () {
  const visible = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const q = (s, raiz) => Array.prototype.slice.call((raiz || document).querySelectorAll(s)).filter(visible);
  const txt = (t, raiz) => { let mejor = null; q('*', raiz).forEach((e) => { if (e.textContent.indexOf(t) >= 0 && (!mejor || mejor.contains(e))) mejor = e; }); return mejor; };
  return ${JSON.stringify(marcas)}.map(function (m, i) {
    let e = null;
    try { e = eval(m[0]); } catch (err) { return { n: i + 1, error: String(err) }; }
    if (!e) return { n: i + 1, error: 'no encontré ' + m[0] };
    const r = e.getBoundingClientRect();
    return { n: i + 1, x: r.left, y: r.top, w: r.width, h: r.height, t: m[1] };
  });
})()`;

async function capturar(edge, p) {
  await edge.llamar('Emulation.setDeviceMetricsOverride', { width: p.ancho, height: p.alto, deviceScaleFactor: ESCALA, mobile: false });
  await edge.llamar('Page.navigate', { url: pathToFileURL(path.join(AQUI, p.archivo)).href });
  let lista = false;
  for (let i = 0; i < 150 && !lista; i++) { await espera(200); try { lista = await edge.evaluar('document.readyState === "complete" && (' + p.esperar + ')'); } catch (e) {} }
  if (!lista) throw new Error(p.id + ': la pantalla no terminó de cargar');
  await edge.evaluar('document.fonts ? document.fonts.ready.then(function () { return true; }) : true');
  await espera(500);
  const medidas = await edge.evaluar(MEDIR(p.marcas));
  const malas = medidas.filter((m) => m.error);
  if (malas.length) throw new Error(p.id + ': ' + malas.map((m) => 'marca ' + m.n + ' → ' + m.error).join('; '));
  // La foto es la ventana entera o, si la pantalla lo pide, el recorte de un elemento; las marcas se miden contra la foto.
  let zona = { x: 0, y: 0, width: p.ancho, height: p.alto };
  if (p.recorte) {
    const r = (await edge.evaluar(MEDIR([[p.recorte, '']])))[0];
    if (r.error) throw new Error(p.id + ': el recorte → ' + r.error);
    zona = { x: Math.max(0, Math.round(r.x)), y: Math.max(0, Math.round(r.y)), width: Math.round(Math.min(r.w, p.ancho - r.x)), height: Math.round(Math.min(r.h, p.alto - r.y)) };
  }
  const pct = (v, total) => Math.round(v / total * 10000) / 100;
  const marcas = medidas.map((m) => ({ n: m.n, x: pct(m.x - zona.x, zona.width), y: pct(m.y - zona.y, zona.height), w: pct(m.w, zona.width), h: pct(m.h, zona.height), t: m.t }));
  const fuera = marcas.filter((m) => m.x < 0 || m.y < 0 || m.x + m.w > 100.5 || m.y + m.h > 100.5);
  if (fuera.length) throw new Error(p.id + ': la marca ' + fuera.map((m) => m.n).join(', ') + ' queda fuera de la foto');
  const foto = await edge.llamar('Page.captureScreenshot', { format: 'webp', quality: CALIDAD, clip: { x: zona.x, y: zona.y, width: zona.width, height: zona.height, scale: 1 } });
  fs.writeFileSync(path.join(AQUI, 'ManImg_' + p.id + '.html'), '<script type="text/plain">\ndata:image/webp;base64,' + foto.data + '\n</script>\n');
  return { titulo: p.titulo, w: zona.width, h: zona.height, marcas, kb: Math.round(foto.data.length / 1024) };
}

(async function () {
  const pedidas = process.argv.slice(2);
  const lista = PANTALLAS.filter((p) => !pedidas.length || pedidas.includes(p.id));
  const archivo = path.join(AQUI, 'Manual_Capturas.html');
  let capturas = {};
  try { capturas = JSON.parse(/<script[^>]*>([\s\S]*?)<\/script>/.exec(fs.readFileSync(archivo, 'utf8'))[1]); } catch (e) { capturas = {}; }
  const edge = await abrirEdge();
  try {
    for (const p of lista) {
      const c = await capturar(edge, p);
      console.log(p.id + ': ' + c.w + '×' + c.h + ' · ' + c.marcas.length + ' marcas · ' + c.kb + ' KB');
      delete c.kb;
      capturas[p.id] = c;
    }
  } finally {
    if (edge.consola.length) console.log('consola de la página:\n   ' + edge.consola.slice(0, 12).join('\n   '));
    await edge.cerrar();
  }
  fs.writeFileSync(archivo, '<script type="application/json" id="manual-capturas">\n' + JSON.stringify(capturas, null, 1) + '\n</script>\n');
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
