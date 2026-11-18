// capturas.js — Las fotos del manual. Para cada pantalla de pantallas.js: arma el WMS de verdad con datos inventados
// (simulador.js), lo abre en un Edge sin ventana, calcula desde la pantalla dónde va cada marca numerada y escribe
//   WMS - CLON/ManImg_<id>.html      la foto (WebP en data URI dentro de <script type="text/plain">)
//   WMS - CLON/Manual_Capturas.html  las marcas de todas las fotos, con posiciones y tamaños en PORCENTAJE de la foto
// Mismo formato que el manual de la Plataforma Comercial. Las fotos nunca se hacen a mano: si una pantalla cambia, se
// vuelve a correr esto y los números quedan otra vez en su sitio.
//   node pruebas_wms/manual/capturas.js            todas
//   node pruebas_wms/manual/capturas.js conteo     solo esa
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { pagina, WMS } = require('./simulador');
const { abrirEdge, espera } = require('./edge');
const PANTALLAS = require('./pantallas');

const SALIDA = path.join(__dirname, 'salida');
const ESCALA = 1.5, CALIDAD = 74;

// Las ayudas que corren dentro de la página, y la medida de cada marca en píxeles de la ventana.
const MEDIR = (marcas) => `(function () {
  const visible = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const q = (s, raiz) => Array.prototype.slice.call((raiz || document).querySelectorAll(s)).filter(visible);
  const txt = (t, raiz) => { let mejor = null; q('*', raiz).forEach((e) => { if (e.textContent.indexOf(t) >= 0 && (!mejor || mejor.contains(e))) mejor = e; }); return mejor; };
  return ${JSON.stringify(marcas)}.map(function (m, i) {
    let e = null;
    try { e = eval(m[0]); } catch (err) { return { n: i + 1, error: String(err) }; }
    if (!e) return { n: i + 1, error: 'no encontré ' + m[0] };
    const r = e.getBoundingClientRect(), g = Number(m[3]) || 0;   // g: margen en píxeles alrededor de lo señalado, para no taparlo
    return { n: i + 1, x: r.left - g, y: r.top - g, w: r.width + 2 * g, h: r.height + 2 * g, t: m[1], e: m[2] || '' };
  });
})()`;

async function capturar(edge, p) {
  const archivo = path.join(SALIDA, 'pantalla_' + p.id + '.html');
  fs.writeFileSync(archivo, pagina(p));
  await edge.llamar('Emulation.setDeviceMetricsOverride', { width: p.ancho, height: p.alto, deviceScaleFactor: p.escala || ESCALA, mobile: false });
  await edge.abrir(pathToFileURL(archivo).href);
  await espera(400);
  // La foto es la ventana entera o, si la pantalla lo pide, el recorte de un elemento; las marcas se miden contra la foto.
  let zona = { x: 0, y: 0, width: p.ancho, height: p.alto };
  if (p.recorte) {
    const r = (await edge.evaluar(MEDIR([[p.recorte, '']])))[0];
    if (r.error) throw new Error(p.id + ': el recorte → ' + r.error);
    zona = { x: Math.max(0, Math.round(r.x)), y: Math.max(0, Math.round(r.y)), width: Math.round(Math.min(r.w, p.ancho - r.x)), height: Math.round(Math.min(r.h, p.alto - r.y)) };
  }
  const medidas = await edge.evaluar(MEDIR(p.marcas));
  const malas = medidas.filter((m) => m.error);
  if (malas.length) throw new Error(p.id + ': ' + malas.map((m) => 'marca ' + m.n + ' → ' + m.error).join('; '));
  const pct = (v, total) => Math.round(v / total * 10000) / 100;
  const marcas = medidas.map((m) => Object.assign({ n: m.n, x: pct(m.x - zona.x, zona.width), y: pct(m.y - zona.y, zona.height), w: pct(m.w, zona.width), h: pct(m.h, zona.height), t: m.t },
    /^[tb][lcr]$/.test(m.e) && m.e !== 'tl' ? { e: m.e } : {}));   // la esquina del número, si no es la de siempre
  const fuera = marcas.filter((m) => m.x < -0.5 || m.y < -0.5 || m.x + m.w > 100.5 || m.y + m.h > 100.5);
  if (fuera.length) throw new Error(p.id + ': la marca ' + fuera.map((m) => m.n).join(', ') + ' queda fuera de la foto');
  const foto = await edge.llamar('Page.captureScreenshot', { format: 'webp', quality: CALIDAD, clip: { x: zona.x, y: zona.y, width: zona.width, height: zona.height, scale: 1 } });
  fs.writeFileSync(path.join(WMS, 'ManImg_' + p.id + '.html'), '<script type="text/plain">\ndata:image/webp;base64,' + foto.data + '\n</script>\n');
  return { titulo: p.titulo, w: zona.width, h: zona.height, marcas, kb: Math.round(foto.data.length / 1024) };
}

(async function () {
  fs.mkdirSync(SALIDA, { recursive: true });
  const pedidas = process.argv.slice(2);
  const lista = PANTALLAS.filter((p) => !pedidas.length || pedidas.includes(p.id));
  if (!lista.length) throw new Error('no hay ninguna pantalla con ese nombre: ' + pedidas.join(', '));
  const archivo = path.join(WMS, 'Manual_Capturas.html');
  let capturas = {};
  try { capturas = JSON.parse(/<script[^>]*>([\s\S]*?)<\/script>/.exec(fs.readFileSync(archivo, 'utf8'))[1]); } catch (e) { capturas = {}; }
  const edge = await abrirEdge();
  let total = 0;
  const fallas = [];   // una pantalla que falla no bota las que sí salieron: se anota y se sigue
  try {
    for (const p of lista) {
      let c = null;
      try { c = await capturar(edge, p); } catch (e) { fallas.push(e.message); console.log('ERROR: ' + e.message); continue; }
      console.log(p.id + ': ' + c.w + '×' + c.h + ' · ' + c.marcas.length + ' marcas · ' + c.kb + ' KB');
      total += c.kb;
      delete c.kb;
      capturas[p.id] = c;
    }
  } finally {
    const avisos = edge.consola.filter((x) => x.indexOf('servidor de mentira: no conozco') < 0);
    const desconocidas = [...new Set(edge.consola.filter((x) => x.indexOf('servidor de mentira: no conozco') >= 0).map((x) => x.split('no conozco ')[1]))];
    if (desconocidas.length) console.log('el servidor de mentira no conocía: ' + desconocidas.join(', '));
    if (avisos.length) console.log('consola de la página:\n   ' + avisos.slice(0, 12).join('\n   '));
    await edge.cerrar();
  }
  // Solo quedan las fotos que siguen en pantallas.js, en ese orden.
  const ordenadas = {};
  PANTALLAS.forEach((p) => { if (capturas[p.id]) ordenadas[p.id] = capturas[p.id]; });
  Object.keys(capturas).filter((id) => !ordenadas[id]).forEach((id) => { try { fs.unlinkSync(path.join(WMS, 'ManImg_' + id + '.html')); } catch (e) {} console.log('quitada (ya no está en pantallas.js): ' + id); });
  fs.writeFileSync(archivo, '<script type="application/json" id="manual-capturas">\n' + JSON.stringify(ordenadas, null, 1) + '\n</script>\n');
  console.log(Object.keys(ordenadas).length + ' fotos en el manual · estas ' + (lista.length - fallas.length) + ' pesan ' + total + ' KB');
  if (fallas.length) { console.log(fallas.length + ' pantalla(s) no salieron: su foto anterior, si la había, sigue igual.'); process.exit(1); }
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
