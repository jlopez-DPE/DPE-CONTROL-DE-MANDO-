// revisar.js — Abre el manual de esta PC (salida/manual.html) en un Edge sin ventana, con cada rol, y comprueba que se
// arma de verdad: las lecciones que tocan, cada foto cargada con sus marcas, los casos, la prueba y el avance. De paso
// deja capturas en salida/capturas para mirarlo. Es lo que node --check no ve: ejecuta el manual entero.
//   node pruebas_wms/manual/vista_local.js && node pruebas_wms/manual/revisar.js
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { abrirEdge, espera } = require('./edge');

const PAGINA = pathToFileURL(path.join(__dirname, 'salida', 'manual.html')).href;
const FOTOS = path.join(__dirname, 'salida', 'capturas');
let fallas = 0, hechas = 0;
const comprobar = (nombre, ok, detalle) => { hechas++; if (!ok) { fallas++; console.log('   ✗ ' + nombre + (detalle ? ' → ' + detalle : '')); } };

const ESTADO = `(async function () {
  const secs = Array.prototype.slice.call(document.querySelectorAll('.mn-sec')).filter((s) => !s.classList.contains('mn-fuera'));
  // Cargar todas las fotos (pasando por cada una) y esperar a que lleguen
  for (const f of document.querySelectorAll('figure.mn-cap[data-cap]:not([hidden])')) { f.scrollIntoView({ block: 'center' }); await new Promise((r) => setTimeout(r, 450)); }
  await new Promise((r) => setTimeout(r, 600));
  return {
    lecciones: secs.filter((s) => s.hasAttribute('data-leccion')).map((s) => s.getAttribute('data-sec')),
    secciones: secs.map((s) => s.getAttribute('data-sec')),
    indice: document.querySelectorAll('.mn-indice a').length,
    avance: (document.getElementById('mnAvance') || {}).innerText || '',
    figuras: Array.prototype.slice.call(document.querySelectorAll('figure.mn-cap[data-cap]')).map((f) => ({ id: f.getAttribute('data-cap'), oculta: f.hidden || !!f.closest('.mn-fuera'),
      cargada: !!(f.querySelector('img') && !f.querySelector('img').hidden && f.querySelector('img').naturalWidth > 0), marcas: f.querySelectorAll('.mn-num').length, leyenda: f.querySelectorAll('.mn-leyenda li').length })),
    casos: document.querySelectorAll('[data-caso]').length, preguntas: document.querySelectorAll('.mn-quiz .q').length,
    misCasos: VistaManual.misCasos().map((c) => c.ok), miPrueba: VistaManual.miPrueba().map((c) => c.ok),
    aprendi: Array.prototype.slice.call(document.querySelectorAll('[data-accion="aprendi"]')).filter((b) => !b.closest('.mn-fuera')).length, equipoVisible: !document.querySelector('[data-equipo]').hidden,
    raro: /undefined|NaN|\\[object/.test(document.querySelector('.mn').innerText),
    desborda: document.documentElement.scrollWidth > window.innerWidth + 1,
  };
})()`;

(async function () {
  fs.mkdirSync(FOTOS, { recursive: true });
  const edge = await abrirEdge();
  const foto = async (nombre) => { const f = await edge.llamar('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(path.join(FOTOS, nombre + '.png'), Buffer.from(f.data, 'base64')); };
  const fig = (id) => edge.evaluar(`document.querySelector('figure[data-cap="${id}"]').scrollIntoView({ block: 'center' }); true`);
  const ir = (id) => edge.evaluar(`document.querySelector('.mn-sec[data-sec="${id}"]').scrollIntoView({ block: 'start' }); true`);
  try {
    const esperado = {
      ALMACEN: { lecciones: ['como-usar', 'idea', 'pantalla', 'entrar', 'tareas', 'contar', 'nocuadra', 'recibir', 'ciclico', 'logistica', 'monitor', 'casos', 'prueba'], equipo: false, casos: 12, preguntas: 17 },
      ADMIN: { lecciones: ['como-usar', 'idea', 'pantalla', 'entrar', 'tareas', 'contar', 'nocuadra', 'recibir', 'ciclico', 'logistica', 'cierre-compras', 'monitor', 'casos', 'prueba'], equipo: true, casos: 13, preguntas: 18 },
      COMPRAS: { lecciones: ['como-usar', 'idea', 'pantalla', 'entrar', 'logistica', 'cierre-compras', 'monitor', 'casos', 'prueba'], equipo: false, casos: 5, preguntas: 8 },
    };
    for (const rol of Object.keys(esperado)) {
      await edge.llamar('Emulation.setDeviceMetricsOverride', { width: 1280, height: 860, deviceScaleFactor: 1, mobile: false });
      await edge.abrir(PAGINA + '?rol=' + rol);
      await edge.evaluar('sessionStorage.clear(); true');
      await edge.abrir(PAGINA + '?rol=' + rol);
      const e = await edge.evaluar(ESTADO);
      comprobar(rol + ': sus lecciones', JSON.stringify(e.lecciones) === JSON.stringify(esperado[rol].lecciones), e.lecciones.join(','));
      comprobar(rol + ': el índice tiene todas las secciones', e.indice === e.secciones.length, e.indice + ' de ' + e.secciones.length);
      comprobar(rol + ': el avance empieza en cero', new RegExp('0 de ' + esperado[rol].lecciones.length).test(e.avance), e.avance);
      const visibles = e.figuras.filter((f) => !f.oculta);
      comprobar(rol + ': todas las fotos cargan, con sus marcas y su leyenda', visibles.length > 0 && visibles.every((f) => f.cargada && f.marcas > 0 && f.marcas === f.leyenda), JSON.stringify(e.figuras));
      comprobar(rol + ': sus casos y sus preguntas', e.casos === esperado[rol].casos && e.preguntas === esperado[rol].preguntas && e.misCasos.length === e.casos && e.miPrueba.length === e.preguntas, e.casos + ' casos, ' + e.preguntas + ' preguntas');
      comprobar(rol + ': un «Ya lo aprendí» por lección de leer', e.aprendi === esperado[rol].lecciones.length - 2, e.aprendi + '');
      comprobar(rol + ': el avance del equipo ' + (esperado[rol].equipo ? 'se ve' : 'no se ve'), e.equipoVisible === esperado[rol].equipo);
      comprobar(rol + ': nada raro escrito ni desbordado', !e.raro && !e.desborda);
      if (rol === 'ALMACEN') {
        for (const id of ['inicio', 'idea', 'pantalla', 'tareas', 'contar']) { await ir(id); await espera(500); await foto('almacen-' + id); }
        for (const id of ['tarea', 'recepcion', 'recepcion_confirmar', 'ciclico', 'entrar', 'discrepancias', 'logistica', 'logistica_recibido', 'monitor']) { await fig(id); await espera(450); await foto('almacen-' + id); }
        // Aprender una lección, responder los cinco casos y la prueba
        await edge.evaluar(`document.querySelector('[data-accion="aprendi"][data-id="como-usar"]').click(); true`);
        await espera(400);
        for (let i = 0; i < e.misCasos.length; i++) { await edge.evaluar(`document.querySelector('[data-caso="${i}"]').click(); true`); await espera(120); await edge.evaluar(`document.querySelector('[data-op="${e.misCasos[i]}"]').click(); true`); await espera(220); }
        await edge.evaluar(`${JSON.stringify(e.miPrueba)}.forEach((v, i) => document.querySelector('input[name="mnP' + i + '"][value="' + v + '"]').click()); document.querySelector('[data-accion="calificar"]').click(); true`);
        await espera(500);
        const f = await edge.evaluar(`({ avance: document.getElementById('mnAvance').innerText, resultado: document.querySelector('[data-resultado]').innerText, mio: document.getElementById('mnMiAvance').innerText, palomitas: document.querySelectorAll('[data-ok]').length })`);
        comprobar('aprender, casos y prueba: el avance sube a 3 de 13', /3 de 13/.test(f.avance), f.avance);
        comprobar('la prueba con todo bien queda aprobada', /Aprobada/.test(f.resultado) && /100 %/.test(f.resultado), f.resultado);
        comprobar('Mi avance dice el puntaje de la prueba', /prueba final: 100 %/.test(f.mio), f.mio.slice(0, 80));
        await ir('casos'); await espera(300); await foto('almacen-casos');
        await ir('avance-mio'); await espera(300); await foto('almacen-avance');
        // Al volver a abrir, el avance sigue (lo guardó el servidor de mentira)
        await edge.abrir(PAGINA + '?rol=' + rol);
        const g = await edge.evaluar(`document.getElementById('mnAvance').innerText`);
        comprobar('al volver a abrir, el avance sigue', /3 de 13/.test(g), g);
        // Buscar
        const b = await edge.evaluar(`(function () { const q = document.querySelector('.mn-q'); q.value = 'paquetes'; q.dispatchEvent(new Event('input', { bubbles: true })); return Array.prototype.slice.call(document.querySelectorAll('.mn-sec')).filter((s) => !s.hidden && !s.classList.contains('mn-fuera')).map((s) => s.getAttribute('data-sec')); })()`);
        comprobar('buscar «paquetes» encuentra la lección de contar', b.indexOf('contar') >= 0 && b.indexOf('pantalla') < 0, b.join(','));
        // Celular
        await edge.llamar('Emulation.setDeviceMetricsOverride', { width: 390, height: 800, deviceScaleFactor: 2, mobile: true });
        await edge.abrir(PAGINA + '?rol=' + rol);
        const m = await edge.evaluar(ESTADO);
        comprobar('celular: no desborda a lo ancho y las fotos cargan', !m.desborda && m.figuras.filter((x) => !x.oculta).every((x) => x.cargada), JSON.stringify(m.figuras));
        for (const id of ['pantalla', 'tareas', 'tarea', 'conteo', 'recepcion', 'recepcion_confirmar', 'ciclico', 'discrepancias', 'logistica', 'logistica_recibido', 'monitor']) { await fig(id); await espera(500); await foto('celular-' + id); }
      }
      if (rol === 'ADMIN') {
        await ir('avance-mio');
        await edge.evaluar(`document.querySelector('[data-accion="equipo"]').click(); true`);
        await espera(600);
        const t = await edge.evaluar(`Array.prototype.slice.call(document.querySelectorAll('#mnEquipo tbody tr')).map((r) => r.innerText.replace(/\\s+/g, ' ').trim())`);
        const pcts = t.map((x) => Number((/\((\d+) %\)/.exec(x) || [])[1]));
        comprobar('ADMIN: el equipo sale del que menos lleva al que más', t.length === 6 && pcts.every((p, i) => !isNaN(p) && (i === 0 || p >= pcts[i - 1])) && pcts[0] < pcts[5], t.join(' | '));
        await ir('avance-mio'); await espera(200); await foto('admin-equipo');
      }
    }
    // 23/11/2026: «Imprimir o guardar PDF» salía en blanco: la hoja de impresión del WMS esconde todas las pantallas
    // menos la de contar. Se imprime como lo haría el navegador: window.print se cambia por una marca (aquí no hay cuadro
    // de imprimir) y el PDF se saca en el momento en que el manual lo pide.
    await edge.llamar('Emulation.setDeviceMetricsOverride', { width: 1280, height: 860, deviceScaleFactor: 1, mobile: false });
    await edge.abrir(PAGINA + '?rol=ALMACEN');
    const enBlanco = Buffer.from((await edge.llamar('Page.printToPDF', { printBackground: true, preferCSSPageSize: true })).data, 'base64').toString('latin1');
    const paginas = (pdf) => (pdf.match(/\/Type\s*\/Page[^s]/g) || []).length;
    const fotosPdf = (pdf) => (pdf.match(/\/Subtype\s*\/Image/g) || []).length;
    comprobar('PDF: sin la marca, la hoja de impresión del WMS deja el manual en una hoja vacía (así fallaba)', paginas(enBlanco) === 1 && fotosPdf(enBlanco) === 0,
      paginas(enBlanco) + ' hojas, ' + fotosPdf(enBlanco) + ' fotos');
    await edge.evaluar('window.__imp = null; window.print = function () { window.__imp = { marca: document.body.classList.contains("mn-imprimiendo"), ' +
      'fotos: [...document.querySelectorAll(".mn-sec:not(.mn-fuera) figure.mn-cap[data-cap]:not([hidden]) img")].filter((i) => !i.hidden && i.getAttribute("src")).length, ' +
      'figuras: document.querySelectorAll(".mn-sec:not(.mn-fuera) figure.mn-cap[data-cap]:not([hidden])").length }; }; true');
    await edge.evaluar('document.querySelector(".mn [data-accion=imprimir]").click(); true');
    let imp = null;
    for (let i = 0; i < 150 && !imp; i++) { await espera(200); imp = await edge.evaluar('window.__imp'); }
    comprobar('PDF: el botón carga todas las fotos y marca la página antes de imprimir', !!imp && imp.marca && imp.fotos === imp.figuras && imp.figuras > 0, JSON.stringify(imp));
    await edge.evaluar('document.body.classList.add("mn-imprimiendo"); true');
    const bueno = Buffer.from((await edge.llamar('Page.printToPDF', { printBackground: true, preferCSSPageSize: true })).data, 'base64').toString('latin1');
    comprobar('PDF: con la marca sale el manual entero, con sus fotos', paginas(bueno) >= 15 && fotosPdf(bueno) >= (imp ? imp.figuras : 1), paginas(bueno) + ' hojas, ' + fotosPdf(bueno) + ' fotos');
    await espera(700);
    comprobar('PDF: después de imprimir, la marca se quita (otra impresión del WMS no saca el manual)', !(await edge.evaluar('document.body.classList.contains("mn-imprimiendo")')));
    const errores = edge.consola.filter((x) => /^(excepción|error)/.test(x));
    comprobar('sin errores en la consola', errores.length === 0, errores.slice(0, 3).join(' | '));
  } finally {
    await edge.cerrar();
  }
  console.log('revisar el manual: ' + hechas + ' comprobaciones, ' + (fallas ? fallas + ' con falla' : 'todas bien'));
  process.exit(fallas ? 1 : 0);
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
