// mando_local.js — Las portadas del Centro de mando en esta PC, para revisarlas sin tocar el clon (M1 «Ver», 25/11/2026).
//
// El servidor es el de verdad: Controller_Mando.js corriendo en Node con un Apps Script de mentira (gas_falso.js). Los
// usuarios son inventados. Los casos son los del archivo que dejó el cierre (centro_mando.json en MANDO_SALIDA), o los de
// --archivo. La página es el Index.html de verdad (simulador.js), en un Edge sin ventana.
//
// Desde el 03/12/2026 (rediseño R2 a R5) las cuatro portadas se pintan con el molde de la guía (mandoGuia; las revisa
// mando_guia_local.js). Aquí mandoGuia no contesta, como si fallara: se revisa la portada de antes, que es la que se
// enseña entonces (y la de Repartir, que no cambió).
//
// OJO: las páginas y las fotos llevan datos reales (pérdidas caso por caso). Las páginas se escriben en manual/salida/ y
// las fotos donde diga --fotos; las dos carpetas están fuera de git. Aquí no se imprime ningún caso: solo cuentas.
//
//   node pruebas_wms/manual/mando_local.js                      revisa las cinco portadas, a 1440 y a 390 px
//   node pruebas_wms/manual/mando_local.js --fotos <carpeta>    además guarda dos fotos por portada (ancha y de teléfono)
//   node pruebas_wms/manual/mando_local.js --archivo <ruta>     con otro centro_mando.json
//   node pruebas_wms/manual/mando_local.js --cifras <ruta.json> además deja las cifras de cada portada, para el cotejo con el cierre
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { crearGas } = require('../gas_falso');
const { pagina } = require('./simulador');
const { abrirEdge, espera } = require('./edge');

const RAIZ = path.resolve(__dirname, '..', '..');
const SALIDA = path.join(__dirname, 'salida');
const arg = (n) => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : ''; };
const MIN = 60000;

/** La carpeta donde el cierre deja el archivo. Del .env se lee SOLO la línea de MANDO_SALIDA; lo demás no se toca ni se enseña. */
function carpetaDelCierre() {
  let v = process.env.MANDO_SALIDA || '';
  if (!v) {
    try {
      const linea = fs.readFileSync(path.join(RAIZ, '.env'), 'utf8').split(/\r?\n/).find((l) => /^\s*MANDO_SALIDA\s*=/.test(l));
      v = linea ? linea.split('=').slice(1).join('=') : '';
    } catch (e) { v = ''; }
  }
  return v.split(';')[0].trim().replace(/^["']|["']$/g, '');
}

const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'CorreoAcceso', 'EmpleadoSIC', 'Nivel'];
// Usuarios de mentira: uno por portada, el Admin y dos que no deben ver nada.
const PERSONAS = [
  { clave: 'admin', id: '1', nombre: 'Admin de prueba', almacenes: '101,102,202,203', rol: 'ADMIN', vistas: 'dashboard,conteo,monitor', nivel: '', portada: 'repartir' },
  { clave: 'n3', id: '30', nombre: 'Encargado de prueba', almacenes: '203', rol: 'ALMACEN', vistas: 'conteo', nivel: 3, portada: 'encargado' },
  { clave: 'n4', id: '40', nombre: 'Coordinador de prueba', almacenes: '101,102,202,203', rol: 'GERENCIA', vistas: 'dashboard', nivel: 4, portada: 'coordinador' },
  { clave: 'n5', id: '50', nombre: 'Sucursal de prueba', almacenes: '202', rol: 'GERENCIA', vistas: 'dashboard', nivel: 5, portada: 'sucursal' },
  { clave: 'n6', id: '60', nombre: 'Directiva de prueba', almacenes: '101', rol: 'GERENCIA', vistas: 'dashboard', nivel: 6, portada: 'directiva' },
  { clave: 'n1', id: '10', nombre: 'Operario de prueba', almacenes: '203', rol: 'ALMACEN', vistas: 'conteo', nivel: 1, portada: '' },
  { clave: 'sin', id: '70', nombre: 'Sin nivel de prueba', almacenes: '203', rol: 'ALMACEN', vistas: 'conteo', nivel: '', portada: '' },
];
const PORTADAS = ['repartir', 'encargado', 'coordinador', 'sucursal', 'directiva'];
const FOTO = { encargado: 'm1_3_encargado_almacen', coordinador: 'm1_4_coordinador', sucursal: 'm1_5_encargado_sucursal', directiva: 'm1_6_directiva', repartir: 'm1_7_repartir' };

/** El WMS de verdad en Node, con el archivo del cierre ya cargado. `ahora` es la hora que cree el servidor. */
function servidor(texto, ahora, o) {
  o = o || {};      // sinCargar: el WMS recién subido, antes de la primera carga (sin datos y sin disparador)
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Auditoria.js', 'Controller_Usuarios.js', 'Controller_Exportador.js', 'Controller_Mando.js'] });
  const hoja = gas.hoja('WMS_Usuarios', [CABECERA].concat(PERSONAS.map((p) => [p.id, p.nombre, 'clave-de-prueba', p.almacenes, p.rol, true, p.vistas, '', '', '', p.nivel])));
  gas.props.set('WS_URL_DPE', 'ws-dpe');
  gas.props.set('WS_URL_SIC', 'ws-opt');
  const s = { gas, ahora };
  gas.reloj = () => s.ahora;
  gas.ctx.__ahora = () => s.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  gas.correr("WMS_SELLO = '2026-11-25 09:40:00 abc1234'");      // el sello de la subida (en el WMS de verdad lo trae WMS_Sello.js)
  const cache = gas.ctx.CacheService.getScriptCache();
  PERSONAS.forEach((p) => cache.put('wms_tok_t' + p.id, JSON.stringify({ id: p.id, verMoneda: true, verIA: false, almacenes: [] }), 21600));
  const raiz = new gas.drive.Carpeta('WMS instantaneas', null);
  gas.props.set('EXPORT_FOLDER_ID', raiz.getId());
  raiz.createFolder('centro_mando').createFile('centro_mando.json', texto, 'application/json');
  if (!o.sinCargar) {
    s.carga = gas.ctx._mandoCargar_();
    // Como queda en el WMS: el disparador instalado y corrido una vez, con el sobre de un disparador de verdad.
    gas.ctx._mandoInstalarDisparador_();
    gas.ctx.mandoCargarPublicacion({ triggerUid: gas.disparadores[0].uid, authMode: gas.ctx.ScriptApp.AuthMode.FULL });
  }
  s.pedir = (nombre, ...a) => { const r = gas.ctx[nombre](...a); return r === undefined || r === null ? null : JSON.parse(JSON.stringify(r)); };
  s.usuario = (p) => {
    const L = gas.ctx._accesoLibro_(), fila = hoja.v.findIndex((f, i) => i > 0 && String(f[0]) === p.id);
    return JSON.parse(JSON.stringify(gas.ctx._accesoUsuario_(L, fila, 't' + p.id)));
  };
  return s;
}

/** Todo lo que el servidor le contestaría a esta persona: una tabla «vista|edificio» → respuesta, calculada con el servidor de verdad. */
function tabla(s, p, admin) {
  const t = {};
  (admin ? [''].concat(PORTADAS) : ['']).forEach((v) => ['', '101', '202', '203'].forEach((e) => { t[v + '|' + e] = s.pedir('mandoPortada', 't' + p.id, v, e); }));
  return t;
}

function paginaDe(s, p, o) {
  o = o || {};
  const admin = s.pedir('usuariosAdmPuedo', 't' + p.id) === true;
  const extra = 'const TABLA = ' + JSON.stringify(tabla(s, p, admin)) + ';\n' +
    'RESPUESTAS.mandoGuia = null;\n' +           // la portada nueva no contesta: la página enseña la de antes
    'RESPUESTAS.mandoPortada = function (tok, v, e) { window.__pedidos = (window.__pedidos || 0) + 1; const k = (v || "") + "|" + (e || ""); return k in TABLA ? TABLA[k] : TABLA[(v || "") + "|"]; };\n' +
    // «Mantenimiento» pide el estado del cargador al abrirse: se contesta con lo que dice el servidor de verdad (null si no es Admin).
    'const ESTADO = ' + JSON.stringify(admin ? s.pedir('mandoAdmin', 't' + p.id, 'estado') : null) + ';\n' +
    'const CIFRAS = ' + JSON.stringify(admin ? s.pedir('mandoAdmin', 't' + p.id, 'cifras') : null) + ';\n' +
    'RESPUESTAS.mandoAdmin = function (tok, accion, confirma) { window.__admin = (window.__admin || []).concat([String(accion) + (confirma ? ":" + confirma : "")]); if (accion === "estado") return ESTADO; if (accion === "cifras") return CIFRAS; if (accion === "eco") return ESTADO ? { ok: true, texto: "", ms: 4, pasos: { cache: 1, leer: 2 } } : null; ' +
    'return { ok: true, texto: "En la página local no hay cargador.", cargador: ESTADO && ESTADO.cargador }; };\n' + (o.extra || '');
  // El Admin no cae en el Centro de mando al entrar: lo abre con su botón (que aparece cuando el servidor contesta que es Admin).
  const arranque = o.arranque || (admin ? 'await new Promise(function (r) { setTimeout(r, 350); }); document.getElementById("nav-mando").click();' : '');
  return pagina({ usuario: s.usuario(p), respuestas: { usuariosAdmPuedo: admin }, arranque, reposo: 900 }, { extra });
}

let fallas = 0, hechas = 0;
function prueba(nombre, ok, detalle) {
  hechas++;
  if (!ok) { fallas++; console.log('  FALLA  ' + nombre + (detalle !== undefined && detalle !== '' ? '  →  ' + detalle : '')); } else console.log('  ok     ' + nombre);
}

// Lo que se le pregunta a la página, ya pintada.
const MIRAR = `(function () {
  const v = document.getElementById('view-mando'), c = document.getElementById('mando-cuerpo'), b = document.getElementById('nav-mando'), t = document.getElementById('menu-analisis-titulo');
  // Desde el 08/12/2026 el Centro de mando se carga al abrirlo: sin abrirlo, la página no trae su cuerpo.
  const modulos = (window.__modulosPedidos || []).join(',');
  if (!c) return { visible: !!v && !v.classList.contains('hidden-view'), texto: '', boton: !!b && !b.classList.contains('hidden'), titulo: !!t && !t.classList.contains('hidden'),
    sinCuerpo: true, modulos: modulos, botones: [], seleccion: [], vercomo: [], fuera: [], ruedan: [], desborde: document.documentElement.scrollWidth - window.innerWidth };
  const visibles = (sel) => Array.prototype.filter.call(c.querySelectorAll(sel), (e) => e.getBoundingClientRect().width > 0);
  const ancho = window.innerWidth, fuera = [], ruedan = [];
  // Lo que está escondido a la vista pero sigue para el lector de pantalla (la cabecera de la tabla apilada) no cuenta.
  const escondido = (e) => { for (let x = e; x && x !== c; x = x.parentElement) { const s = getComputedStyle(x); if (s.position === 'absolute' && s.clip !== 'auto') return true; } return false; };
  Array.prototype.forEach.call(c.querySelectorAll('*'), (e) => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!r.width || escondido(e)) return;
    if (r.right > ancho + 0.5 || r.left < -0.5) fuera.push(e.tagName + '.' + e.className);
    if (e.scrollWidth > e.clientWidth + 1 && /auto|scroll/.test(s.overflowX)) ruedan.push(e.tagName + '.' + e.className);
  });
  let sube = 0;   // lo que falta por ver hacia abajo: el WMS desplaza una caja interior, no la ventana
  for (let e = c; e; e = e.parentElement) sube = Math.max(sube, e.scrollHeight - e.clientHeight);
  return { visible: !!v && !v.classList.contains('hidden-view'), texto: c.innerText, modulos: modulos, boton: !!b && !b.classList.contains('hidden'), titulo: !!t && !t.classList.contains('hidden'),
    desborde: document.documentElement.scrollWidth - ancho, fuera: fuera.slice(0, 5), ruedan: ruedan.slice(0, 5), sube: sube, pedidos: window.__pedidos || 0,
    botones: visibles('button').map((x) => x.getAttribute('data-md') || '(sin marca)'), enlaces: visibles('a, input, textarea, [onclick]').length,
    seleccion: visibles('select').map((x) => x.getAttribute('data-md') || '(sin marca)'), vercomo: visibles('[data-md="ver"]').map((x) => x.getAttribute('data-k')),
    marcada: (c.querySelector('[data-md="ver"].on') || { getAttribute: () => '' }).getAttribute('data-k'), h1: (c.querySelector('h1') || {}).textContent || '', h2: (c.querySelector('h2') || {}).textContent || '' };
})()`;

(async function () {
  const ruta = arg('--archivo') || path.join(carpetaDelCierre(), 'centro_mando.json');
  if (!fs.existsSync(ruta)) throw new Error('no encuentro el archivo del cierre (' + path.basename(ruta) + '): dame la ruta con --archivo o revisa MANDO_SALIDA');
  const texto = fs.readFileSync(ruta, 'utf8'), datos = JSON.parse(texto);
  const carpetaFotos = arg('--fotos'), rutaCifras = arg('--cifras');
  fs.mkdirSync(SALIDA, { recursive: true });
  if (carpetaFotos) fs.mkdirSync(carpetaFotos, { recursive: true });
  console.log('Archivo del cierre: revisión de las ' + String(datos.revision.hora).substring(11, 16) + ' (ejecución ' + datos.revision.ejecucion + '), ' + datos.casos.length + ' casos.');

  const s = servidor(texto, datos.revision.hora_ms + 12 * MIN);
  console.log('== El cargador, con el archivo de verdad');
  prueba('carga el archivo del cierre entero', s.carga.ok === true && s.carga.nuevo === true, s.carga.texto);
  const t0 = Date.now(), R = {};
  PERSONAS.forEach((p) => { if (p.portada) R[p.portada] = s.pedir('mandoPortada', 't' + p.id, '', ''); });
  const tardo = Date.now() - t0;
  prueba('las cinco portadas se arman en Node en ' + tardo + ' ms con ' + datos.casos.length + ' casos', tardo < 1500);
  // Las cifras para el cotejo las arma el propio WMS (el botón «Cifras para el cotejo» de «Mantenimiento»): cuentas y sumas,
  // sin casos ni productos. Aquí se comprueba que dicen lo mismo que cada portada, y con --cifras se guardan.
  const CIFRAS = s.pedir('mandoAdmin', 't1', 'cifras').cifras;
  {
    const igual = (a, b) => JSON.stringify(a) === JSON.stringify(b), e3 = s.pedir('mandoPortada', 't1', 'encargado', '203'), s5 = s.pedir('mandoPortada', 't1', 'sucursal', '202');
    prueba('las cifras para el cotejo dicen lo mismo que cada portada, y no llevan ni un caso', CIFRAS.revision.ejecucion === datos.revision.ejecucion && igual(CIFRAS.repartir.cuenta, R.repartir.cuenta) &&
      igual(CIFRAS.coordinador.cuenta, R.coordinador.cuenta) && igual(CIFRAS.directiva.dinero, R.directiva.dinero) && igual(CIFRAS.directiva.rezago, R.directiva.rezago) &&
      igual(CIFRAS.porEdificio['203'].encargado.cuenta, e3.cuenta) && CIFRAS.porEdificio['203'].encargado.casos === e3.casos.length && igual(CIFRAS.porEdificio['202'].sucursal.dinero, s5.dinero) &&
      JSON.stringify(CIFRAS).indexOf('"producto"') < 0 && JSON.stringify(CIFRAS).indexOf('"que"') < 0 && JSON.stringify(CIFRAS).length < 30000, JSON.stringify(CIFRAS).length + ' letras');
  }
  if (rutaCifras) {
    fs.writeFileSync(rutaCifras, JSON.stringify(CIFRAS, null, 1));
    console.log('         cifras para el cotejo: ' + rutaCifras);
  }

  const edge = await abrirEdge();
  const medir = (ancho, alto, tel) => edge.llamar('Emulation.setDeviceMetricsOverride', { width: ancho, height: alto, deviceScaleFactor: 1, mobile: !!tel });
  // El servidor de mentira exige la sesión como el de verdad (simulador.js): lo que una página pida sin ella queda aquí.
  const sinSesion = [];
  let abiertas = 0;
  const abrir = async (nombre, html, ancho, alto, tel) => {
    const f = path.join(SALIDA, 'mando_' + nombre + '.html');
    fs.writeFileSync(f, html);
    await medir(ancho, alto, tel);
    await edge.abrir(pathToFileURL(f).href);
    await espera(300);
    abiertas++;
    (await edge.evaluar('(window.__sinSesion || []).slice()')).forEach((n) => sinSesion.push(nombre + ': ' + n));
    return edge.evaluar(MIRAR);
  };
  const foto = async (nombre, ancho, tel) => {
    if (!carpetaFotos) return;
    const m = await edge.evaluar(MIRAR), alto = (tel ? 844 : 900) + m.sube + 24;
    await medir(ancho, alto, tel);
    await espera(350);
    const f = await edge.llamar('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(carpetaFotos, nombre + '.png'), Buffer.from(f.data, 'base64'));
    console.log('         foto: ' + nombre + '.png  (' + ancho + ' × ' + alto + ')');
    await medir(ancho, tel ? 844 : 900, tel);
    await espera(150);
  };
  const clic = (sel) => edge.evaluar('(function () { var x = document.querySelector(' + JSON.stringify(sel) + '); if (!x) return false; x.click(); return true; })()');
  // «Mantenimiento»: si está, si está abierta, si es lo último de la pantalla y qué se le pidió al servidor por ella.
  const MANT = '(function () { var d = document.querySelector("#mando-cuerpo details.md-mant"), c = document.getElementById("mando-cuerpo"); if (!d) return null; ' +
    'return { abierta: d.open, ultima: c.lastElementChild === d, llamadas: (window.__admin || []).join(",") }; })()';
  const abrirMant = async () => { await clic('#mando-cuerpo details.md-mant > summary'); await espera(450); return edge.evaluar(MIRAR); };
  const consolaLimpia = (desde) => edge.consola.slice(desde).filter((x) => x.indexOf('servidor de mentira: no conozco') < 0 && x.indexOf('[WMS] Usuario') < 0);
  const DINERO = /RD\s?\$|\$\s?\d/;
  const SOLO_MIRAR = (m, admin) => m.botones.every((b) => b === 'abrir' || (admin && (b === 'ver' || b === 'admin'))) && m.enlaces === 0 && m.seleccion.every((x) => x === 'edificio');

  try {
    console.log('== Cada nivel entra y cae en su portada (1440 px)');
    for (const p of PERSONAS.filter((x) => x.portada && x.clave !== 'admin')) {
      const desde = edge.consola.length, m = await abrir(p.clave, paginaDe(s, p), 1440, 900);
      prueba(p.clave + ': entra directo al Centro de mando, con su botón en «Análisis»', m.visible && m.boton && m.titulo && m.h1 === 'Centro de mando', JSON.stringify([m.visible, m.boton, m.titulo, m.h1]));
      prueba(p.clave + ': una sola llamada al servidor para abrir', m.pedidos === 1, m.pedidos);
      prueba(p.clave + ': sin selector «Ver como», sin «Mantenimiento» y sin nada del cargador', m.vercomo.length === 0 && !/Mantenimiento|Cargar ahora|disparador|Quitar el reloj|Señal del reloj|Versión que corre|Admin · solo lectura/i.test(m.texto));
      prueba(p.clave + ': en ningún sitio dice que los críticos vencidos cuentan el rezago', !/contando el rezago|con el rezago/.test(m.texto), (m.texto.match(/.{0,40}(contando el rezago|con el rezago).{0,20}/) || [''])[0]);
      prueba(p.clave + ': solo para mirar (ningún botón de acción, enlace ni campo)', SOLO_MIRAR(m, false), JSON.stringify([m.botones, m.enlaces, m.seleccion]));
      prueba(p.clave + ': dice en qué etapa llega lo que falta', /Todavía no: .*etapas? M2/.test(m.texto));
      prueba(p.clave + ': la hora del dato está a la vista y no avisa de dato viejo', /Revisado a las \d{1,2}:\d{2} [ap]\. m\. · se revisa cada 30 min/.test(m.texto) && !/no ha publicado desde entonces/.test(m.texto));
      prueba(p.clave + ': la página no se desplaza de lado a 1440 px', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
      prueba(p.clave + ': la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
      if (p.portada === 'encargado') {
        prueba('n3: ni un RD$ ni una cifra con $ en toda la portada', !DINERO.test(m.texto) && !/con montos/.test(m.texto), (m.texto.match(/.{0,30}(RD\s?\$|\$\s?\d).{0,20}/) || [''])[0]);
        prueba('n3: por resolver, el rezago aparte, cómo avanza, frente a la meta y quién firma qué', /Por resolver/.test(m.texto) && /Rezago de antes del arranque/.test(m.texto) && /Cómo avanza el 203/.test(m.texto) &&
          /El 203 frente a la meta/.test(m.texto) && /Quién firma qué/.test(m.texto) && /firma el primer tramo/.test(m.texto));
        prueba('n3: la línea base va fija, con su fecha', /línea base fija al 23\/11\/2026/.test(m.texto));
        const z3 = R.encargado.rezago, cv3 = R.encargado.meta.criticos_vencidos[0];
        prueba('n3: los críticos vencidos van sin el rezago (' + cv3 + ', meta 0)', new RegExp('Casos críticos vencidos\\s*sin el rezago · cierre de hoy\\s*' + cv3 + '\\s*meta 0').test(m.texto),
          (m.texto.match(/Casos críticos vencidos[\s\S]{0,60}/) || [''])[0].replace(/\s+/g, ' '));
        prueba('n3: el rezago va aparte (' + z3.total + '), con sus críticos (' + z3.criticos + ') y su tanda, que todavía no arranca',
          new RegExp('Rezago de antes del arranque\\s*' + z3.total + '\\b').test(m.texto) && m.texto.indexOf(z3.criticos + (z3.criticos === 1 ? ' es crítico. ' : ' son críticos. ') + 'La tanda todavía no arranca: se arma el día del arranque.') >= 0,
          (m.texto.match(/Rezago de antes del arranque[\s\S]{0,260}/) || [''])[0].replace(/\s+/g, ' '));
        prueba('n3: solo su almacén, sin selector', /Almacén 203/.test(m.texto) && m.seleccion.length === 0);
      } else {
        prueba(p.clave + ': lleva montos', DINERO.test(m.texto) && /con montos/.test(m.texto));
      }
      if (p.portada === 'coordinador') prueba('n4: vencidos por almacén, los que más se repiten, señales y lo que todavía no se puede ver', /101 y 102 · vencidos/.test(m.texto) && /202 · vencidos/.test(m.texto) && /203 · vencidos/.test(m.texto) &&
        /Los que más se repiten/.test(m.texto) && /Señales en los datos/.test(m.texto) && /Todavía no se puede ver/.test(m.texto) && /patrón por persona/.test(m.texto) && /audita, no firma/.test(m.texto));
      if (p.portada === 'coordinador') {
        const k4 = R.coordinador.cuenta, z4 = R.coordinador.rezago;
        prueba('n4: críticos vencidos sin el rezago (' + k4.criticos_vencidos + ', meta 0) y el rezago aparte (' + z4.total + ', ' + z4.criticos + ' críticos)',
          new RegExp('Críticos vencidos\\s*' + k4.criticos_vencidos + '\\s*sin el rezago · meta 0').test(m.texto) && new RegExp('Rezago\\s*' + z4.total + '\\s*aparte · la tanda no ha arrancado').test(m.texto) &&
          new RegExp('El rezago, aparte\\s*' + z4.total + '\\b').test(m.texto) && /No cuenta en los vencidos ni en los críticos vencidos/.test(m.texto) && m.texto.indexOf(z4.criticos + ' son críticos. La tanda todavía no arranca') >= 0,
          (m.texto.match(/Críticos vencidos[\s\S]{0,80}/) || [''])[0].replace(/\s+/g, ' '));
      }
      if (p.portada === 'sucursal') prueba('n5: pérdida abierta y por cerrar por separado, críticos vencidos, por resolver y frente a la meta', /Pérdida abierta/.test(m.texto) && /Por cerrar · no es pérdida/.test(m.texto) &&
        /Críticos vencidos/.test(m.texto) && /Por resolver/.test(m.texto) && /La 202 frente a la meta/.test(m.texto) && /Casos con responsable/.test(m.texto) && /Sucursal 202/.test(m.texto));
      if (p.portada === 'sucursal') {
        const k5 = R.sucursal.cuenta, z5 = R.sucursal.rezago;
        prueba('n5: críticos vencidos sin el rezago (' + k5.criticos_vencidos + ', meta 0) y el rezago de la sucursal aparte (' + z5.total + ')',
          new RegExp('Críticos vencidos\\s*' + k5.criticos_vencidos + '\\s*sin el rezago · meta 0').test(m.texto) && new RegExp('Rezago de antes del arranque\\s*' + z5.total + '\\b').test(m.texto) &&
          /el rezago va aparte/.test(m.texto) && /La tanda todavía no arranca: se arma el día del arranque\./.test(m.texto), (m.texto.match(/Críticos vencidos[\s\S]{0,60}/) || [''])[0].replace(/\s+/g, ' '));
        // Dirección, 03/12/2026: arriba, solo el día a día; el rezago, con su dinero, en su propia línea (si tiene dinero).
        const hay5 = !!(Number(z5.perdida_casos) || Number(z5.por_cerrar_casos));
        prueba('n5: arriba solo el día a día; ' + (hay5 ? 'el rezago, con su dinero, en su propia línea' : 'su rezago no tiene dinero: no hay línea'),
          /de pérdida abierta del día a día/.test(m.texto) && /· del día a día/.test(m.texto) && (m.texto.indexOf('El rezago, aparte: pérdida ') >= 0) === hay5,
          (m.texto.match(/El rezago, aparte:[\s\S]{0,120}/) || ['(sin línea)'])[0].replace(/\s+/g, ' '));
      }
      if (p.portada === 'directiva') {
        const z6 = R.directiva.rezago, cv6 = R.directiva.cuenta.criticos_vencidos;
        prueba('n6: por sucursal, los críticos vencidos sin el rezago (' + cv6 + ') y el rezago en su columna (' + z6.total + ')', /Rezago,\s*aparte/.test(m.texto) &&
          m.texto.indexOf('Críticos vencidos: ' + cv6 + ', sin contar el rezago. El rezago va aparte: ' + z6.total.toLocaleString('en-US') + (z6.total === 1 ? ' caso' : ' casos') + '. ') >= 0 &&
          /La tanda todavía no arranca: se arma el día del arranque\./.test(m.texto), (m.texto.match(/Críticos vencidos: [\s\S]{0,160}/) || [''])[0].replace(/\s+/g, ' '));
        prueba('n6: la frase, los tres montos por separado, por sucursal, dónde se va el dinero y el ajuste por mes', m.h2.length > 20 && /Pérdida abierta/.test(m.texto) && /Por cerrar · no es pérdida/.test(m.texto) &&
          /Merma neta · últimos 12 meses/.test(m.texto) && /Por sucursal/.test(m.texto) && /Dónde se va el dinero/.test(m.texto) && /Ajuste neto por mes/.test(m.texto), m.h2);
        // Dirección, 03/12/2026: arriba, solo el día a día; el rezago, con su dinero, en su propia línea. Las dos juntas son
        // lo que se veía arriba antes (todo lo que no espera política, también lo sin almacén), contado aquí caso por caso.
        const vivos = datos.casos.filter((c) => !c.en_espera_de), d6 = R.directiva.dinero;
        const suma = (nat) => vivos.filter((c) => c.naturaleza === nat).reduce((a, c) => a + c.monto, 0), cuantos = (nat) => vivos.filter((c) => c.naturaleza === nat).length;
        prueba('n6: arriba solo el día a día (' + d6.perdida_casos + ' de pérdida, ' + d6.por_cerrar_casos + ' por cerrar); el rezago, con su dinero, en su propia línea; las dos suman lo de antes',
          /casos? abiertos? del día a día/.test(m.texto) && m.texto.indexOf('El rezago, aparte: pérdida ') >= 0 && /No está en los montos de arriba/.test(m.texto) &&
          Math.abs(d6.perdida_rd + z6.perdida_rd - suma('perdida')) < 0.05 && Math.abs(d6.por_cerrar_rd + z6.por_cerrar_rd - suma('por_cerrar')) < 0.05 &&
          d6.perdida_casos + z6.perdida_casos === cuantos('perdida') && d6.por_cerrar_casos + z6.por_cerrar_casos === cuantos('por_cerrar'),
          (m.texto.match(/El rezago, aparte:[\s\S]{0,140}/) || ['(sin línea)'])[0].replace(/\s+/g, ' '));
        const dec = R.directiva.decisiones || [];
        prueba('n6: lo que espera política sale como decisiones, no caso por caso (' + dec.length + ' decisión/es, ' + dec.reduce((a, d) => a + d.casos, 0) + ' casos)', dec.length >= 1 && /Esperan tu decisión/.test(m.texto) && /una sola decisión de política/.test(m.texto));
      }
      await foto(FOTO[p.portada], 1440);
    }

    console.log('== El Admin: «Repartir» y las cinco portadas en lectura');
    const admin = PERSONAS[0];
    let desde = edge.consola.length, m = await abrir('admin', paginaDe(s, admin), 1440, 900);
    prueba('admin: no cae en el Centro de mando al entrar; lo abre con su botón y ve «Repartir»', m.visible && m.boton && m.marcada === 'repartir' && /Casos por área y almacén/.test(m.texto), m.marcada);
    prueba('admin: el selector «Ver como» tiene las cinco portadas', m.vercomo.join(',') === PORTADAS.join(','), m.vercomo.join(','));
    const tr = R.repartir.tanda;
    prueba('admin: Repartir enseña el cuadro, la tanda del rezago (todavía sin arrancar) y cómo se mueven los casos', /La tanda del rezago/.test(m.texto) && /Cómo se mueven los casos/.test(m.texto) && /Sin dueño/.test(m.texto) &&
      m.texto.indexOf(tr.criticos + ' son críticos. La tanda todavía no arranca: se arma el día del arranque.') >= 0 && !/contando el rezago|con el rezago/.test(m.texto));
    prueba('admin: Repartir no lleva montos', !DINERO.test(m.texto));
    let mant = await edge.evaluar(MANT);
    prueba('admin: «Mantenimiento» está al final y cerrada; en la portada no hay nada del cargador', !!mant && !mant.abierta && mant.ultima && mant.llamadas === '' && /Mantenimiento\s*Solo para el Admin/.test(m.texto) &&
      !/Cargar ahora|Quitar el reloj|Última revisión cargada|Última vuelta del reloj|Versión que corre|Señal del reloj|Esta portada abrió/.test(m.texto), JSON.stringify(mant));
    prueba('admin: en Repartir, los únicos botones son los de «Ver como» (ninguno del cargador)', m.botones.length === 5 && m.botones.every((b) => b === 'ver') && m.enlaces === 0, JSON.stringify(m.botones));
    const dias = await edge.evaluar('(function () { var l = Array.prototype.map.call(document.querySelectorAll("#mando-cuerpo .md-dias small"), function (e) { var r = e.getBoundingClientRect(); return [r.left, r.right, e.textContent]; }); var enc = 0; for (var i = 1; i < l.length; i++) if (l[i][0] < l[i - 1][1] - 0.5) enc++; return { n: l.length, encima: enc, textos: l.map(function (x) { return x[2]; }).join(" ") }; })()');
    prueba('admin: las fechas del gráfico de Repartir no se enciman (' + dias.n + ' días: ' + dias.textos + ')', dias.n >= 5 && dias.encima === 0, dias.encima + ' encimadas');
    await foto(FOTO.repartir, 1440);
    // Al abrir «Mantenimiento» se le pide el estado al servidor (una vez) y salen el cargador y sus tres botones.
    m = await abrirMant();
    mant = await edge.evaluar(MANT);
    prueba('admin: al abrir «Mantenimiento» pide el estado del cargador, una sola vez', mant.abierta && mant.llamadas === 'estado', JSON.stringify(mant));
    prueba('admin: «Mantenimiento» dice cuánto tardó en abrir la portada, la última revisión cargada y que la carpeta se puede leer', /Esta portada abrió en \d+\.\d s · el servidor tardó [\d,]+ ms · ya estaba armada\./.test(m.texto) &&
      /Última revisión cargada\s*\d{1,2}:\d{2} [ap]\. m\. · [\d,]+ casos/.test(m.texto) && /Carpeta del cierre\s*se puede leer/.test(m.texto), (m.texto.match(/Esta portada abrió[\s\S]{0,160}/) || [''])[0].replace(/\s+/g, ' '));
    prueba('admin: y que el reloj está instalado, a qué hora dio su última vuelta y que su señal llegó bien', /Reloj\s*instalado/.test(m.texto) &&
      /Última vuelta del reloj\s*a las \d{1,2}:\d{2} [ap]\. m\./.test(m.texto) && /Señal del reloj\s*correcta/.test(m.texto), (m.texto.match(/Reloj[\s\S]{0,220}/) || [''])[0].replace(/\s+/g, ' '));
    prueba('admin: y qué versión corre el reloj: la misma de la página', /Versión que corre el reloj\s*la del 25\/11, 9:40 a\. m\. · la misma de esta página/.test(m.texto),
      (m.texto.match(/Versión que corre[\s\S]{0,120}/) || [''])[0].replace(/\s+/g, ' '));
    prueba('admin: los tres botones de «Mantenimiento» están ahí dentro, son los únicos además de «Ver como», y ninguno instala el reloj', m.botones.filter((b) => b === 'admin').length === 3 && /Cargar ahora/.test(m.texto) &&
      /Quitar el reloj/.test(m.texto) && /Cifras para el cotejo/.test(m.texto) && !/Instalar/.test(m.texto) && SOLO_MIRAR(m, true), JSON.stringify(m.botones));
    await foto(FOTO.repartir + '_mantenimiento', 1440);
    {
      // «Quitar el reloj» pregunta antes (dirección, 01/12/2026). Si se dice que no, no le pide nada al servidor.
      await edge.evaluar('(function () { window.__preguntas = []; window.confirm = function (t) { window.__preguntas.push(String(t)); return false; }; return true; })()');
      await clic('#mando-cuerpo [data-md="admin"][data-k="quitar"]');
      await espera(300);
      let q = await edge.evaluar('({ preguntas: window.__preguntas, llamadas: (window.__admin || []).join(","), apagado: document.querySelector("#mando-cuerpo [data-md=admin][data-k=quitar]").disabled })');
      prueba('admin: «Quitar el reloj» pregunta antes; con «no», no le pide nada al servidor y el botón sigue ahí', q.preguntas.length === 1 && /¿Quitar el reloj del Centro de mando\?/.test(q.preguntas[0]) &&
        /menú del libro/.test(q.preguntas[0]) && q.llamadas === 'estado' && q.apagado === false, JSON.stringify(q));
      // Si se dice que sí, lo pide con su confirmación.
      await edge.evaluar('(function () { window.confirm = function () { return true; }; window.alert = function () {}; return true; })()');
      await clic('#mando-cuerpo [data-md="admin"][data-k="quitar"]');
      await espera(600);
      q = await edge.evaluar('({ llamadas: (window.__admin || []).join(",") })');
      prueba('admin: con «sí», pide quitarlo con su confirmación', q.llamadas === 'estado,quitar:QUITAR', q.llamadas);
      // Se vuelve a abrir la página: lo que sigue se prueba como antes de tocar ese botón.
      m = await abrir('admin', paginaDe(s, admin), 1440, 900);
      m = await abrirMant();
    }
    for (const v of ['encargado', 'coordinador', 'sucursal', 'directiva']) {
      await clic('#mando-cuerpo [data-md="ver"][data-k="' + v + '"]');
      await espera(400);
      m = await edge.evaluar(MIRAR);
      prueba('admin: abre la portada «' + v + '» en lectura', m.marcada === v && m.visible && SOLO_MIRAR(m, true), JSON.stringify([m.marcada, m.botones]));
      if (v === 'encargado') {
        prueba('admin: la del nivel 3 tampoco le enseña montos a él', !DINERO.test(m.texto));
        prueba('admin: puede elegir el almacén', m.seleccion.join(',') === 'edificio');
        await edge.evaluar('(function () { var x = document.querySelector("#mando-cuerpo select[data-md=edificio]"); x.value = "202"; x.dispatchEvent(new Event("change", { bubbles: true })); return true; })()');
        await espera(400);
        const otro = await edge.evaluar(MIRAR);
        prueba('admin: al cambiar de almacén se pinta el otro', /Almacén 202/.test(otro.h2 + otro.texto) && /Cómo avanza el 202/.test(otro.texto));
      }
    }
    mant = await edge.evaluar(MANT);
    prueba('admin: «Mantenimiento» sigue abierta al cambiar de portada, sin volver a preguntarle al servidor', !!mant && mant.abierta && mant.ultima && mant.llamadas === 'estado' && /Señal del reloj\s*correcta/.test(m.texto), JSON.stringify(mant));
    await clic('#mando-cuerpo details.md-mant > summary');
    await espera(250);
    m = await edge.evaluar(MIRAR);
    prueba('admin: y se cierra con un toque', !(await edge.evaluar(MANT)).abierta && !/Cargar ahora|Señal del reloj/.test(m.texto));
    prueba('admin: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    {
      // La señal del reloj, cuando llega distinta de la esperada: «Mantenimiento» enseña lo que llegó (en el original no cargaría).
      const antes = s.gas.props.get('MANDO_DISPARO');
      s.gas.props.set('MANDO_DISPARO', JSON.stringify({ ms: s.ahora - MIN, sobre: 'string:FULL', vale: false, lista: true }));
      await abrir('admin_senal', paginaDe(s, admin), 1440, 900);
      m = await abrirMant();
      prueba('admin: si la señal del reloj llega distinta, «Mantenimiento» dice qué llegó', /Señal del reloj\s*distinta de la esperada \(string:FULL\)/.test(m.texto), (m.texto.match(/Señal del reloj[\s\S]{0,60}/) || [''])[0].replace(/\s+/g, ' '));
      // Ese reloj, además, no anotó sello: es de una versión de antes de los sellos.
      prueba('admin: si el reloj no dice qué versión corre, es una anterior: se reinstala desde el menú del libro', /Versión que corre el reloj\s*una anterior a la de esta página \(25\/11, 9:40 a\. m\.\) · se reinstala desde el menú del libro/.test(m.texto),
        (m.texto.match(/Versión que corre[\s\S]{0,140}/) || [''])[0].replace(/\s+/g, ' '));
      // Qué versión corre el reloj: una más vieja que la página (quedó amarrado: hay que reinstalarlo) o una más nueva (código subido sin publicar).
      const con = (sello, hace) => s.gas.props.set('MANDO_DISPARO', JSON.stringify({ ms: s.ahora - (hace || 1) * MIN, sobre: 'object:FULL', vale: true, lista: true, sello }));
      const ver = async (clave) => { await abrir(clave, paginaDe(s, admin), 1440, 900); return (await abrirMant()).texto; };
      con('2026-11-20 08:15:00 aaa1111');
      let t = await ver('admin_reloj_viejo');
      prueba('admin: si el reloj corre una versión más vieja que la página, «Mantenimiento» lo dice y manda al menú del libro',
        /Versión que corre el reloj\s*la del 20\/11, 8:15 a\. m\. · más vieja que esta página \(25\/11, 9:40 a\. m\.\): se reinstala desde el menú del libro/.test(t), (t.match(/Versión que corre[\s\S]{0,150}/) || [''])[0].replace(/\s+/g, ' '));
      await foto(FOTO.repartir + '_reloj_viejo', 1440);
      con('2026-11-25 10:05:00 bbb2222');
      t = await ver('admin_reloj_nuevo');
      prueba('admin: si corre una más nueva (código subido sin publicar), también lo dice',
        /Versión que corre el reloj\s*la del 25\/11, 10:05 a\. m\. · más nueva que esta página \(25\/11, 9:40 a\. m\.\): hay código subido sin publicar/.test(t), (t.match(/Versión que corre[\s\S]{0,150}/) || [''])[0].replace(/\s+/g, ' '));
      // Un reloj que lleva un día sin correr: dice de qué día fue su última vuelta y hace cuánto.
      con('2026-11-25 09:40:00 abc1234', 26 * 60);
      t = await ver('admin_reloj_parado');
      prueba('admin: si el reloj lleva un día sin correr, dice el día, la hora y hace cuánto', /Última vuelta del reloj\s*el \d{1,2}\/\d{2}, a las \d{1,2}:\d{2} [ap]\. m\. \(hace 26 horas\)/.test(t), (t.match(/Última vuelta[\s\S]{0,90}/) || [''])[0].replace(/\s+/g, ' '));
      s.gas.props.set('MANDO_DISPARO', antes);
    }
    {
      // «Cifras para el cotejo»: el botón deja las cuentas de las portadas en un cuadro, para copiarlas; llevan cuánto tardó en abrir.
      await abrir('admin_cifras', paginaDe(s, admin), 1440, 900);
      await abrirMant();
      await clic('#mando-cuerpo [data-md="admin"][data-k="cifras"]');
      await espera(450);
      const cuadro = await edge.evaluar('(function () { var t = document.querySelector("#mando-cuerpo textarea[data-md-cifras]"); if (!t) return null; var r = t.getBoundingClientRect(); ' +
        'return { valor: t.value, ancho: r.width, soloLectura: t.readOnly, llamadas: (window.__admin || []).join(",") }; })()');
      let c = null;
      try { c = JSON.parse(cuadro.valor); } catch (e) { c = null; }
      prueba('admin: «Cifras para el cotejo» deja en un cuadro las cuentas de las cinco portadas y cuánto tardó en abrir', !!cuadro && cuadro.soloLectura && cuadro.ancho > 300 && cuadro.llamadas === 'estado,eco,cifras' && !!c &&
        c.portada === 'repartir' && typeof c.abrio_ms === 'number' && c.revision.ejecucion === datos.revision.ejecucion && JSON.stringify(c.repartir.cuenta) === JSON.stringify(R.repartir.cuenta) &&
        Object.keys(c.porEdificio).join(',') === '101,202,203', cuadro ? String(cuadro.valor).substring(0, 80) : 'sin cuadro');
      prueba('admin: con las cifras van los tiempos de cada apertura y cómo está el cargador (sin números de carpeta)', !!c && Array.isArray(c.aperturas) && c.aperturas.length === 1 &&
        c.aperturas[0].portada === 'repartir' && typeof c.aperturas[0].abrio_ms === 'number' && c.aperturas[0].ya_armada === true && !!c.cargador && c.cargador.senal === true &&
        c.cargador.carpeta_ok === true && c.cargador.disparadores === 1 && /^\d{4}-\d{2}-\d{2} /.test(c.cargador.disparo) && !/[A-Za-z0-9_-]{25,}/.test(JSON.stringify(c.cargador)),
        c ? JSON.stringify([c.aperturas, c.cargador]).substring(0, 260) : '');
      prueba('admin: y la medida de una llamada vacía (ida y vuelta, lo que puso el servidor y los pasos de la sesión)', !!c && !!c.eco && typeof c.eco.ida_y_vuelta_ms === 'number' && c.eco.servidor_ms === 4 &&
        !!c.eco.pasos && c.eco.pasos.cache === 1 && c.eco.pasos.leer === 2, c ? JSON.stringify(c.eco) : '');
      await clic('#mando-cuerpo [data-md="copiar"]');
      await espera(150);
      const aviso = await edge.evaluar('(document.querySelector("#mando-cuerpo [data-md-copiado]") || {}).textContent || ""');
      prueba('admin: «Copiar» lo deja seleccionado y lo dice', /Copiado\.|Ya está seleccionado/.test(aviso), aviso);
      const mm = await edge.evaluar(MIRAR);
      prueba('admin: con las cifras a la vista, la página no se desplaza de lado', mm.desborde <= 0 && !mm.fuera.length, JSON.stringify([mm.desborde, mm.fuera]));
      await foto(FOTO.repartir + '_cifras', 1440);
    }

    console.log('== El Admin: «Quién responde» (M2, bloque 1)');
    {
      // Otro servidor, para no tocar el de las demás comprobaciones. La tabla es de mentira, hecha para que salgan los cuatro avisos.
      const sq = servidor(texto, datos.revision.hora_ms + 12 * MIN);
      const poner = (tabla, llave, campo, valor, antes) => sq.pedir('mandoTablaGuardar', 't1', { tabla, llave, campo, valor, antes });
      const A203 = (a) => ({ Area: a, AlmacenID: '203' }), C203 = { AlmacenID: '203' };
      const base = [poner('areas', A203('Inventario'), 'Dueno', '30'), poner('areas', A203('Despacho'), 'Dueno', '10'), poner('areas', A203('Saldos'), 'Dueno', '40'),
        poner('config', C203, 'Nivel4', '40'), poner('config', C203, 'Nivel5', '50'), poner('config', C203, 'FirmaTitular', '50'), poner('config', C203, 'FirmaAlterno', '30'),
        poner('config', C203, 'FirmaDesde', 5000), poner('sic', { UsuarioID: '30', Empresa: 'OPT', UsuarioSIC: '27' }, 'Hasta', ''), poner('sic', { UsuarioID: '50', Empresa: 'OPT', UsuarioSIC: '27' }, 'Hasta', '')];
      const T0 = sq.pedir('mandoTablas', 't1');
      prueba('el servidor de verdad guarda la tabla de mentira, y con ella salen los cuatro avisos', base.every((r) => r && r.ok === true) && T0.avisos.map((a) => a.tipo).sort().join(',') === 'dueno,escalera,firma,sic',
        JSON.stringify([base.filter((r) => !r || !r.ok).map((r) => r && r.error), T0.avisos.map((a) => a.tipo)]));
      // Lo que la página va a pedir, contestado de antemano por el servidor de verdad y en el mismo orden.
      const PEDIDOS = [{ tabla: 'areas', llave: A203('Almacén'), campo: 'Dueno', valor: '30', antes: '' },
        { tabla: 'config', llave: C203, campo: 'FirmaTitular', valor: '40', antes: '50' },
        { tabla: 'sic', llave: { UsuarioID: '60', Empresa: 'DPE', UsuarioSIC: '33' }, campo: 'Hasta', valor: '' }];
      const llaveDe = (d) => JSON.stringify([d.tabla, d.llave, d.campo, String(d.valor)]), GUARDAR = {};
      PEDIDOS.forEach((d) => { GUARDAR[llaveDe(d)] = sq.pedir('mandoTablaGuardar', 't1', d); });
      prueba('el servidor de verdad: guarda un dueño, rechaza al nivel 4 como segunda firma y cruza a alguien con el SIC', GUARDAR[llaveDe(PEDIDOS[0])].guardado === true &&
        GUARDAR[llaveDe(PEDIDOS[1])].ok === false && /nivel 4/i.test(GUARDAR[llaveDe(PEDIDOS[1])].error) && GUARDAR[llaveDe(PEDIDOS[2])].guardado === true, JSON.stringify(PEDIDOS.map((d) => GUARDAR[llaveDe(d)].error || 'ok')));
      const rechazo = (tok, nombre, d) => { try { sq.gas.ctx[nombre](tok, d); return ''; } catch (e) { return e.message; } };
      prueba('el servidor de verdad rechaza a quien no es Admin (y a quien no trae sesión), para leer y para guardar', ['t30', 't40', 't60'].every((t) => rechazo(t, 'mandoTablas') === 'No tienes permiso para esto.' &&
        rechazo(t, 'mandoTablaGuardar', PEDIDOS[0]) === 'No tienes permiso para esto.') && /sesión venció/.test(rechazo('zzz', 'mandoTablas')) && /sesión venció/.test(rechazo('', 'mandoTablaGuardar', PEDIDOS[0])));
      const filasAud = sq.gas.hojas.get('WMS_Auditoria').v.slice(1);
      prueba('cada cambio dejó su fila en WMS_Auditoria (' + filasAud.length + '), con quién, qué, antes y después', filasAud.length === base.length + 2 && filasAud.every((f) => String(f[1]) === '1' && /^mando_(areas|config|sic)$/.test(f[2]) && String(f[5]).length > 5) &&
        filasAud.some((f) => f[5] === 'Dueño · Almacén del 203' && String(f[6]) === '' && String(f[7]) === '30'), JSON.stringify(filasAud.slice(-2).map((f) => [f[2], f[5], f[6], f[7]])));
      const extra = 'const TABLAS = ' + JSON.stringify(T0) + ';\nconst GUARDAR = ' + JSON.stringify(GUARDAR) + ';\n' +
        'RESPUESTAS.mandoTablas = function (tok) { window.__tablas = (window.__tablas || 0) + 1; return window.__tablasAhora || TABLAS; };\n' +
        'RESPUESTAS.mandoTablaGuardar = function (tok, d) { window.__guardados = (window.__guardados || []).concat([d]); const k = JSON.stringify([d.tabla, d.llave, d.campo, String(d.valor)]); ' +
        'const r = k in GUARDAR ? GUARDAR[k] : { ok: false, error: "Página local: ese cambio no está preparado." }; if (r.areas) window.__tablasAhora = r; return r; };';
      const QR = '(function () { var c = document.getElementById("mando-cuerpo"), d = c.querySelector("details.md-quienes[data-md-resp]"), m = c.querySelector("details.md-mant"); if (!d) return null; ' +
        'var val = function (sel) { var x = d.querySelector(sel); return x ? x.value : null; }; var av = d.querySelector("[data-md-avisos]"); ' +
        'return { abierta: d.open, antesDeMant: !!m && d.nextElementSibling === m, tablas: window.__tablas || 0, guardados: window.__guardados || [], avisos: av ? Number(av.getAttribute("data-md-avisos")) : 0, ' +
        'almacenes: Array.prototype.map.call(d.querySelectorAll("[data-md=resp-alm]"), function (b) { return b.getAttribute("data-k") + (b.classList.contains("on") ? "*" : ""); }).join(","), ' +
        'inventario: val("select[data-t=areas][data-c=Dueno][data-area=Inventario]"), almacen: val("select[data-t=areas][data-c=Dueno][data-area=Almacén]"), titular: val("select[data-t=config][data-c=FirmaTitular]"), ' +
        'desde: val("input[data-t=config][data-c=FirmaDesde]"), apagado: !!(d.querySelector("fieldset[data-md-campos]") || {}).disabled, voz: (d.querySelector("[role=alert], [role=status]") || { textContent: "" }).textContent, texto: d.innerText }; })()';
      const cambiar = async (sel, valor) => {
        await edge.evaluar('(function () { var x = document.querySelector("#mando-cuerpo details.md-quienes[data-md-resp] " + ' + JSON.stringify(sel) + '); x.value = ' + JSON.stringify(valor) + '; x.dispatchEvent(new Event("change", { bubbles: true })); return true; })()');
        await espera(350);
        return edge.evaluar(QR);
      };
      desde = edge.consola.length;
      m = await abrir('admin_resp', paginaDe(sq, admin, { extra }), 1440, 900);
      let q = await edge.evaluar(QR);
      prueba('admin: «Quién responde» está en «Repartir», cerrada, antes de «Mantenimiento», y al entrar no se le pide nada al servidor', !!q && !q.abierta && q.antesDeMant && q.tablas === 0 &&
        /Quién responde\s*Solo para el Admin/.test(m.texto) && !/Dueños del|Escalera y firmas|Usuarios del SIC/.test(m.texto) && m.botones.every((b) => b === 'ver') && m.enlaces === 0 && m.seleccion.length === 0, JSON.stringify(q && [q.abierta, q.antesDeMant, q.tablas]));
      await clic('#mando-cuerpo details.md-quienes[data-md-resp] > summary');
      await espera(450);
      q = await edge.evaluar(QR);
      prueba('admin: al abrirla pide las tablas una sola vez y enseña los cuatro avisos, que no impiden guardar', q.abierta && q.tablas === 1 && q.avisos === 4 && /4 avisos · no impiden guardar/.test(q.texto) &&
        /no tiene portada en el Centro de mando/.test(q.texto) && /dos veces en la escalera/.test(q.texto) && /firmaría dos veces el mismo ajuste/.test(q.texto) && /cruzado con más de una persona/.test(q.texto), JSON.stringify([q.tablas, q.avisos]));
      prueba('admin: un almacén a la vez (empieza en el 101) y las cuatro partes: dueños, escalera y firmas, usuarios del SIC y cambios de la semana', q.almacenes === '101*,102,202,203' && /Dueños del 101/.test(q.texto) &&
        /Escalera y firmas del 101/.test(q.texto) && /Usuarios del SIC/.test(q.texto) && /Cambios de los últimos 7 días/.test(q.texto) && /Este WMS es de prueba/.test(q.texto), q.almacenes);
      await clic('#mando-cuerpo [data-md="resp-alm"][data-k="203"]');
      await espera(250);
      q = await edge.evaluar(QR);
      prueba('admin: al tocar el 203 salen sus dueños y su escalera, sin volver a preguntarle al servidor', q.almacenes === '101,102,202,203*' && /Dueños del 203/.test(q.texto) && q.inventario === '30' && q.almacen === '' &&
        q.titular === '50' && q.desde === '5000' && q.tablas === 1 && /Usuario 30\s*OPT · usuario 27 del SIC/.test(q.texto), JSON.stringify([q.almacenes, q.inventario, q.almacen, q.titular, q.desde, q.tablas]));
      await foto('m2_b1_quien_responde', 1440);
      q = await cambiar('select[data-t=areas][data-c=Dueno][data-area=Almacén]', '30');
      prueba('admin: poner un dueño se guarda solo; viaja con lo que la pantalla tenía antes y vuelve «Guardado.»', q.guardados.length === 1 && JSON.stringify(q.guardados[0]) === JSON.stringify(PEDIDOS[0]) && q.voz === 'Guardado.' &&
        q.almacen === '30' && !q.apagado && /Dueño · Almacén del 203/.test(q.texto), JSON.stringify([q.guardados, q.voz, q.almacen]));
      q = await cambiar('select[data-t=config][data-c=FirmaTitular]', '40');
      prueba('admin: si el servidor no lo acepta (el nivel 4 no firma), lo dice y el campo vuelve a como estaba', q.guardados.length === 2 && JSON.stringify(q.guardados[1]) === JSON.stringify(PEDIDOS[1]) && /nivel 4/i.test(q.voz) &&
        q.titular === '50' && !/Guardado\./.test(q.voz), JSON.stringify([q.voz, q.titular]));
      await clic('#mando-cuerpo [data-md="resp-cruzar"]');
      await espera(250);
      q = await edge.evaluar(QR);
      prueba('admin: «Cruzar» sin datos no le pide nada al servidor y dice qué falta', q.guardados.length === 2 && /hacen falta su usuario del WMS y su número de usuario en el SIC/.test(q.voz), q.voz);
      await edge.evaluar('(function () { var d = document.querySelector("#mando-cuerpo details.md-quienes[data-md-resp]"); d.querySelector("[data-md-sic=u]").value = "60"; d.querySelector("[data-md-sic=emp]").value = "DPE"; d.querySelector("[data-md-sic=n]").value = "33"; return true; })()');
      await clic('#mando-cuerpo [data-md="resp-cruzar"]');
      await espera(350);
      q = await edge.evaluar(QR);
      prueba('admin: cruzar a alguien con su usuario del SIC lo guarda y sale en la lista', q.guardados.length === 3 && JSON.stringify(q.guardados[2]) === JSON.stringify(PEDIDOS[2]) && q.voz === 'Guardado.' &&
        /Usuario 60\s*DPE · usuario 33 del SIC/.test(q.texto), JSON.stringify([q.guardados[2], q.voz]));
      m = await edge.evaluar(MIRAR);
      prueba('admin: con «Quién responde» abierta, la página no se desplaza de lado a 1440 px', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
      await clic('#mando-cuerpo details.md-quienes[data-md-resp] > summary');
      await espera(250);
      q = await edge.evaluar(QR);
      const cerrada = !q.abierta && q.tablas === 1;
      await clic('#mando-cuerpo details.md-quienes[data-md-resp] > summary');
      await espera(450);
      q = await edge.evaluar(QR);
      prueba('admin: se cierra con un toque, y al volver a abrirla pide las tablas otra vez (pueden haber cambiado)', cerrada && q.abierta && q.tablas === 2 && q.almacen === '30', JSON.stringify([cerrada, q.abierta, q.tablas]));
      await clic('#mando-cuerpo [data-md="ver"][data-k="coordinador"]');
      await espera(400);
      m = await edge.evaluar(MIRAR);
      prueba('admin: «Quién responde» solo está en «Repartir»: en las otras portadas no sale', m.marcada === 'coordinador' && !/Quién responde/.test(m.texto) && (await edge.evaluar(QR)) === null);
      prueba('admin, «Quién responde»: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

      // En un teléfono: abierta y en el 203.
      const abre = 'await new Promise(function (r) { setTimeout(r, 350); }); await nav("mando"); await new Promise(function (r) { setTimeout(r, 500); }); ' +
        'document.querySelector("#mando-cuerpo details.md-quienes[data-md-resp] > summary").click(); await new Promise(function (r) { setTimeout(r, 400); }); ' +
        'document.querySelector("#mando-cuerpo [data-md=resp-alm][data-k=\\"203\\"]").click(); await new Promise(function (r) { setTimeout(r, 250); });';
      desde = edge.consola.length;
      m = await abrir('admin_resp_390', paginaDe(sq, admin, { extra, arranque: abre }), 390, 844, true);
      q = await edge.evaluar(QR);
      prueba('admin a 390 px: «Quién responde» abierta en el 203, y nada se sale de la pantalla ni rueda de lado', !!q && q.abierta && /Dueños del 203/.test(q.texto) && m.desborde <= 0 && !m.fuera.length && !m.ruedan.length,
        JSON.stringify([q && q.abierta, m.desborde, m.fuera, m.ruedan]));
      prueba('admin a 390 px, «Quién responde»: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
      await foto('m2_b1_quien_responde_390', 390, true);

      // Quien no es Admin: no ve la sección, y si lo pide por la consola, el servidor lo rechaza y la consola lo dice.
      const n3 = PERSONAS.find((x) => x.clave === 'n3'), no = JSON.stringify(rechazo('t30', 'mandoTablas'));
      const cerrado = 'RESPUESTAS.mandoTablas = function () { throw new Error(' + no + '); };\nRESPUESTAS.mandoTablaGuardar = function () { throw new Error(' + no + '); };';
      m = await abrir('n3_resp', paginaDe(sq, n3, { extra: cerrado }), 1440, 900);
      await edge.evaluar('(function () { window.__dijo = []; var linea = function (t) { window.__dijo.push(t); console.log(t); }; ' +
        'runGoogleScript("mandoTablas").then(function () { linea("CONTESTÓ"); }, function (e) { linea("RECHAZADO: " + e.message); }); ' +
        'runGoogleScript("mandoTablaGuardar", ' + JSON.stringify(PEDIDOS[0]) + ').then(function () { linea("CONTESTÓ"); }, function (e) { linea("RECHAZADO: " + e.message); }); return true; })()');
      await espera(300);
      const dijo = await edge.evaluar('(window.__dijo || []).join(" | ")');
      prueba('n3: no ve «Quién responde», y si lo pide por la consola, la consola dice que el servidor lo rechazó', !/Quién responde|Dueños del/.test(m.texto) && (await edge.evaluar(QR)) === null &&
        dijo === 'RECHAZADO: No tienes permiso para esto. | RECHAZADO: No tienes permiso para esto.', dijo);
    }

    console.log('== El Admin: «Tanda y política» (M2, pieza 4.5)');
    {
      // Otro servidor, con la publicación de verdad y, de mentira, lo que el cierre manda desde la 4.5: la fecha que usó
      // (ninguna todavía) y un grupo que espera una decisión de política.
      const ESPERA = { grupo: '7', nombre: 'Compras sin recepción en el WMS', casos: 2, monto: 12500, desde: '2026-10-02', edificios: ['202'] };
      const con45 = (fecha) => { const d = JSON.parse(texto); d.m2 = Object.assign({}, d.m2 || {}, { origen: 'prueba', fecha,
        politica: { estado: 'ok', esperan: [ESPERA], decididas: [], nuevas: { aceptadas: 0, rechazadas: 0, casos: 0 } } }); return JSON.stringify(d); };
      const sp = servidor(con45({ fecha: '', fuente: 'sin_fecha', cambio: false, tanda_casos: 0, tanda_vence: '' }), datos.revision.hora_ms + 12 * MIN);
      const POL0 = sp.pedir('mandoPoliticas', 't1');
      prueba('el servidor de verdad: sin fecha guardada, con el grupo que espera, y el usuario 1 puede registrar', POL0.ok === true && POL0.arranque.valor === '' && POL0.arranque.puede === true &&
        POL0.politica && POL0.politica.esperan.length === 1 && POL0.puede === true && POL0.origen === 'prueba', JSON.stringify([POL0.arranque, POL0.puede, POL0.politica && POL0.politica.esperan.length]));
      const ARR = sp.pedir('mandoArranqueGuardar', 't1', '2026-12-10', '');
      const LEJOS = sp.pedir('mandoArranqueGuardar', 't1', '2027-03-01', '2026-12-10');
      const DECIDE = { grupo: '7', opcion: 'b', texto: 'Que las vea Logística del 202, con su plazo.' };
      // La decisión se guarda con la fecha de hoy, y la página la escribe corta y sin cero (10/12/2026: decía «8/12» fijo y
      // el banco falló el día después de escrito).
      const HOY_CORTA = (() => { const h = new Date(); return h.getDate() + '\\/' + (h.getMonth() + 1); })();
      const DEC = sp.pedir('mandoPolitica', 't1', DECIDE);
      prueba('el servidor de verdad: guarda la fecha, no acepta una a más de 30 días y recibe la decisión «b»', ARR.ok === true && ARR.guardado === true && ARR.arranque.valor === '2026-12-10' &&
        LEJOS.ok === false && /30 días/.test(LEJOS.error) && DEC.ok === true && (DEC.mandadas || []).length === 1, JSON.stringify([ARR.error || 'ok', LEJOS.error, DEC.error || 'ok']));
      const rechazo = (tok, nombre, ...a) => { try { sp.gas.ctx[nombre](tok, ...a); return ''; } catch (e) { return e.message; } };
      prueba('el servidor de verdad rechaza a quien no es Admin ni registra (y a quien no trae sesión), para leer, para la fecha y para la decisión',
        ['t30', 't40', 't60'].every((t) => rechazo(t, 'mandoPoliticas') === 'No tienes permiso para esto.' && rechazo(t, 'mandoArranqueGuardar', '2026-12-10', '') === 'No tienes permiso para esto.' &&
          rechazo(t, 'mandoPolitica', DECIDE) === 'No tienes permiso para esto.') && /sesión venció/.test(rechazo('zzz', 'mandoPoliticas')));
      const filasAud = sp.gas.hojas.get('WMS_Auditoria').v.slice(1);
      prueba('la fecha y la decisión dejaron su fila en WMS_Auditoria, con quién y qué', filasAud.some((f) => f[2] === 'mando_arranque' && String(f[1]) === '1' && String(f[7]) === '2026-12-10') &&
        filasAud.some((f) => f[2] === 'mando_politica' && String(f[1]) === '1'), JSON.stringify(filasAud.map((f) => [f[2], f[7]])));
      const extra = 'const POL0 = ' + JSON.stringify(POL0) + ';\nconst ARR = ' + JSON.stringify(ARR) + ';\nconst DEC = ' + JSON.stringify(DEC) + ';\n' +
        'RESPUESTAS.mandoPoliticas = function (tok) { window.__pol = (window.__pol || 0) + 1; return window.__polAhora || POL0; };\n' +
        'RESPUESTAS.mandoArranqueGuardar = function (tok, f, antes) { window.__fechas = (window.__fechas || []).concat([[f, antes]]); if (f !== "2026-12-10") return { ok: false, error: "Página local: esa fecha no está preparada." }; window.__polAhora = ARR; return ARR; };\n' +
        'RESPUESTAS.mandoPolitica = function (tok, d) { window.__decisiones = (window.__decisiones || []).concat([d]); window.__polAhora = DEC; return DEC; };\n' +
        'RESPUESTAS.mandoTablas = function () { window.__tablas = (window.__tablas || 0) + 1; return { ok: false }; };';
      const QP = '(function () { var c = document.getElementById("mando-cuerpo"), d = c.querySelector("details[data-md-pol]"), r = c.querySelector("details[data-md-resp]"); if (!d) return null; ' +
        'var voz = d.querySelector("[role=alert], [role=status]"), f = d.querySelector("input[data-md-arr]"), t = d.querySelector("textarea[data-md-poltexto]"); ' +
        'return { abierta: d.open, antesDeResp: !!r && d.nextElementSibling === r, pol: window.__pol || 0, tablas: window.__tablas || 0, fechas: window.__fechas || [], decisiones: window.__decisiones || [], ' +
        'fecha: f ? f.value : null, apagada: f ? f.disabled : null, form: !!d.querySelector("[data-md-polform]"), texto_escrito: t ? t.value : null, ' +
        'botones: Array.prototype.map.call(d.querySelectorAll("button[data-md]"), function (b) { return b.getAttribute("data-md"); }).join(","), voz: voz ? voz.textContent : "", texto: d.innerText }; })()';
      const escribir = (sel, valor, evento) => edge.evaluar('(function () { var x = document.querySelector("#mando-cuerpo details[data-md-pol] " + ' + JSON.stringify(sel) + '); if (!x) return false; ' +
        (sel.indexOf('radio') >= 0 || sel.indexOf('polop') >= 0 ? 'x.checked = true; ' : 'x.value = ' + JSON.stringify(valor) + '; ') + 'x.dispatchEvent(new Event(' + JSON.stringify(evento) + ', { bubbles: true })); return true; })()');
      desde = edge.consola.length;
      m = await abrir('admin_pol', paginaDe(sp, admin, { extra }), 1440, 900);
      let q = await edge.evaluar(QP);
      prueba('admin: «Tanda y política» está en «Repartir», cerrada, justo antes de «Quién responde», y al entrar no se le pide nada al servidor', !!q && !q.abierta && q.antesDeResp && q.pol === 0 && q.tablas === 0 &&
        /Tanda y política\s*Solo para el Admin/.test(m.texto) && !/Fecha de la tanda|Esperan una decisión/.test(m.texto), JSON.stringify(q && [q.abierta, q.antesDeResp, q.pol]));
      await clic('#mando-cuerpo details[data-md-pol] > summary');
      await espera(450);
      q = await edge.evaluar(QP);
      prueba('admin: al abrirla pide lo suyo una sola vez (no las tablas de «Quién responde») y enseña la fecha vacía, el grupo que espera y que no hay decisiones', q.abierta && q.pol === 1 && q.tablas === 0 &&
        q.fecha === '' && q.apagada === false && /Fecha de la tanda/.test(q.texto) && /no tenía fecha: sin tanda/.test(q.texto) && /Compras sin recepción en el WMS/.test(q.texto) && /2 casos/.test(q.texto) &&
        /del 2\/10/.test(q.texto) && /Ninguna todavía\./.test(q.texto) && /Este WMS es de prueba/.test(q.texto) && q.botones === 'arr-guardar,pol-abrir', JSON.stringify([q.pol, q.tablas, q.fecha, q.botones, q.texto.replace(/\s+/g, ' ').substring(0, 500)]));
      await clic('#mando-cuerpo [data-md="arr-guardar"]');
      await espera(200);
      q = await edge.evaluar(QP);
      prueba('admin: «Guardar» sin fecha no le pide nada al servidor y dice qué hacer', q.fechas.length === 0 && /Elige la fecha/.test(q.voz), q.voz);
      await edge.evaluar('(function () { window.__preguntas = []; window.confirm = function (t) { window.__preguntas.push(String(t)); return false; }; return true; })()');
      await escribir('input[data-md-arr]', '2026-12-10', 'change');
      await clic('#mando-cuerpo [data-md="arr-guardar"]');
      await espera(200);
      q = await edge.evaluar(QP);
      const pregunta = await edge.evaluar('(window.__preguntas || []).join(" | ")');
      prueba('admin: antes de guardar pregunta (qué entra a la tanda y con cuántos días); si dice que no, no se manda nada', q.fechas.length === 0 && /¿Poner el 10\/12 como fecha de la tanda\?/.test(pregunta) && /20 días hábiles/.test(pregunta), pregunta);
      await edge.evaluar('(function () { window.confirm = function () { return true; }; return true; })()');
      await clic('#mando-cuerpo [data-md="arr-guardar"]');
      await espera(400);
      q = await edge.evaluar(QP);
      prueba('admin: con «sí» la guarda: viaja con la que la pantalla tenía antes, vuelve «Guardada la fecha: 10/12.» y avisa que sale en la próxima vuelta del reloj', q.fechas.length === 1 &&
        JSON.stringify(q.fechas[0]) === JSON.stringify(['2026-12-10', '']) && /Guardada la fecha: 10\/12\./.test(q.voz) && q.fecha === '2026-12-10' && /próxima vuelta del reloj/.test(q.texto) &&
        /arr-quitar/.test(q.botones), JSON.stringify([q.fechas, q.voz, q.fecha, q.botones]));
      await clic('#mando-cuerpo [data-md="pol-abrir"][data-k="7"]');
      await espera(200);
      q = await edge.evaluar(QP);
      prueba('admin: «Registrar la decisión» abre el formulario del grupo (b o c y el porqué), sin pedirle nada al servidor', q.form && /Que los vea su dueño, con 7 días hábiles/.test(q.texto) && /Aceptarlos por política/.test(q.texto) &&
        q.decisiones.length === 0 && /pol-seguir/.test(q.botones), q.botones);
      await clic('#mando-cuerpo [data-md="pol-seguir"]');
      await espera(150);
      const sinOpcion = (await edge.evaluar(QP)).voz;
      await escribir('input[data-md-polop][value="b"]', '', 'change');
      await escribir('textarea[data-md-poltexto]', 'corto', 'input');
      await clic('#mando-cuerpo [data-md="pol-seguir"]');
      await espera(150);
      q = await edge.evaluar(QP);
      prueba('admin: «Seguir» sin opción pide b o c; con un porqué corto pide 10 letras o más; y no se pierde lo escrito', sinOpcion === 'Elige b o c.' && /10 letras o más/.test(q.voz) && q.texto_escrito === 'corto' &&
        q.decisiones.length === 0, JSON.stringify([sinOpcion, q.voz, q.texto_escrito]));
      await escribir('textarea[data-md-poltexto]', DECIDE.texto, 'input');
      await clic('#mando-cuerpo [data-md="pol-seguir"]');
      await espera(150);
      q = await edge.evaluar(QP);
      const confirma = /¿Registrar «b» para los 2 casos de Compras sin recepción en el WMS\?/.test(q.texto) && /pol-si/.test(q.botones);
      await clic('#mando-cuerpo [data-md="pol-no"]');
      await espera(150);
      q = await edge.evaluar(QP);
      prueba('admin: «Seguir» pide confirmar con los casos del grupo; «No» vuelve al formulario con lo escrito', confirma && q.form && q.texto_escrito === DECIDE.texto && q.decisiones.length === 0, JSON.stringify([confirma, q.form, q.texto_escrito]));
      await clic('#mando-cuerpo [data-md="pol-seguir"]');
      await espera(150);
      await clic('#mando-cuerpo [data-md="pol-si"]');
      await espera(400);
      q = await edge.evaluar(QP);
      prueba('admin: «Sí, mandar» la manda una vez, dice que el cierre la revisa en su próxima vuelta y la enseña como mandada', q.decisiones.length === 1 && JSON.stringify(q.decisiones[0]) === JSON.stringify(DECIDE) &&
        /el cierre la revisa en su próxima vuelta/i.test(q.voz) && new RegExp('Decisión «b» mandada el ' + HOY_CORTA + ' ').test(q.texto) && /Mandada · espera al cierre/.test(q.texto) && !/pol-abrir/.test(q.botones),
        JSON.stringify([q.decisiones.length, q.voz, q.botones, q.texto.replace(/\s+/g, ' ').substring(0, 600)]));
      m = await edge.evaluar(MIRAR);
      prueba('admin: con «Tanda y política» abierta, la página no se desplaza de lado a 1440 px', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
      await foto('m2_45_tanda_politica', 1440);
      await clic('#mando-cuerpo [data-md="ver"][data-k="coordinador"]');
      await espera(400);
      m = await edge.evaluar(MIRAR);
      prueba('admin: «Tanda y política» solo está en «Repartir»: en las otras portadas no sale', m.marcada === 'coordinador' && !/Tanda y política/.test(m.texto) && (await edge.evaluar(QP)) === null);
      prueba('admin, «Tanda y política»: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

      // En un teléfono, con la fecha ya usada por una revisión: la línea de la tanda (cuántos casos y cuándo vencen).
      const sp2 = servidor(con45({ fecha: '2026-12-10', fuente: 'tabla', cambio: true, tanda_casos: 336, tanda_vence: '2027-01-12' }), datos.revision.hora_ms + 12 * MIN);
      sp2.gas.props.set('MANDO_FECHA_ARRANQUE', '2026-12-10');
      const POL2 = sp2.pedir('mandoPoliticas', 't1');
      const abre = 'await new Promise(function (r) { setTimeout(r, 350); }); await nav("mando"); await new Promise(function (r) { setTimeout(r, 500); }); ' +
        'document.querySelector("#mando-cuerpo details[data-md-pol] > summary").click(); await new Promise(function (r) { setTimeout(r, 400); });';
      desde = edge.consola.length;
      m = await abrir('admin_pol_390', paginaDe(sp2, admin, { extra: 'RESPUESTAS.mandoPoliticas = function () { return ' + JSON.stringify(POL2) + '; };', arranque: abre }), 390, 844, true);
      q = await edge.evaluar(QP);
      prueba('admin a 390 px: abierta, dice cuántos casos entraron a la tanda y cuándo vencen, y nada se sale de la pantalla ni rueda de lado', !!q && q.abierta && q.fecha === '2026-12-10' &&
        /usó el 10\/12: 336 casos en la tanda, que vencen el martes 12 de enero\./.test(q.texto) && !/próxima vuelta del reloj/.test(q.texto) && m.desborde <= 0 && !m.fuera.length && !m.ruedan.length,
        JSON.stringify([q && q.abierta, q && (q.texto.match(/La revisión[^\n]*/) || [''])[0], m.desborde, m.fuera, m.ruedan]));
      prueba('admin a 390 px, «Tanda y política»: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
      await foto('m2_45_tanda_politica_390', 390, true);

      // Quien no es Admin: no ve la sección.
      const n4 = PERSONAS.find((x) => x.clave === 'n4');
      m = await abrir('n4_pol', paginaDe(sp, n4), 1440, 900);
      prueba('n4: no ve «Tanda y política»', !/Tanda y política|Fecha de la tanda/.test(m.texto) && (await edge.evaluar(QP)) === null);
    }

    console.log('== El WMS recién subido: sin ninguna revisión cargada');
    {
      const vacio = servidor(texto, datos.revision.hora_ms + 12 * MIN, { sinCargar: true });
      desde = edge.consola.length;
      m = await abrir('admin_vacio', paginaDe(vacio, admin), 1440, 900);
      prueba('admin sin datos: la portada dice que no ha llegado nada y manda a «Mantenimiento»', /Todavía no ha llegado ninguna revisión del cierre\. Abre «Mantenimiento», aquí abajo, y pulsa «Cargar ahora»\./.test(m.texto) &&
        !/Casos por área y almacén/.test(m.texto) && m.botones.indexOf('admin') < 0, m.texto.substring(0, 160).replace(/\s+/g, ' '));
      m = await abrirMant();
      prueba('admin sin datos: en «Mantenimiento» está «Cargar ahora», el reloj no se instala desde aquí (se instala desde el libro) y todavía no hay señal ni versión que enseñar', /Última revisión cargada\s*ninguna todavía/.test(m.texto) &&
        /Reloj\s*sin instalar: los datos no se cargan solos\. Se instala desde el menú del libro/.test(m.texto) && /Última vuelta del reloj\s*todavía no ha corrido/.test(m.texto) && /Cargar ahora/.test(m.texto) &&
        !/Instalar|Quitar el reloj|Señal del reloj|Versión que corre/.test(m.texto) && m.botones.filter((b) => b === 'admin').length === 2,
        (m.texto.match(/Última revisión cargada[\s\S]{0,200}/) || [''])[0].replace(/\s+/g, ' '));
      const n3 = PERSONAS.find((x) => x.clave === 'n3');
      m = await abrir('n3_vacio', paginaDe(vacio, n3), 1440, 900);
      prueba('n3 sin datos: solo se le dice que no ha llegado nada (sin «Mantenimiento»)', /Todavía no ha llegado ninguna revisión del cierre\./.test(m.texto) && !/Mantenimiento|Cargar ahora/.test(m.texto) && m.botones.length === 0, m.texto.substring(0, 120).replace(/\s+/g, ' '));
      prueba('sin datos: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    }

    console.log('== Con fecha de arranque en el cierre: el avance de la tanda del rezago');
    {
      // Como si el cierre ya tuviera fecha de arranque: a cada edificio se le pone cuántos casos de su tanda ya se cerraron.
      const conTanda = JSON.parse(texto), CERRADOS = { '101': 14, '202': 9, '203': 0 };
      let suma = 0;
      Object.keys(conTanda.kpi_edificio).forEach((e) => {
        if (e === 'todos') return;
        const k = conTanda.kpi_edificio[e];
        k.tanda_cerrados = CERRADOS[e] || 0; k.tanda_total = k.rezago + k.tanda_cerrados; suma += k.tanda_cerrados;
      });
      const T = conTanda.kpi_edificio.todos;
      T.tanda_cerrados = suma; T.tanda_total = T.rezago + suma;
      const st = servidor(JSON.stringify(conTanda), datos.revision.hora_ms + 12 * MIN);
      const K = conTanda.kpi_edificio, por = (e) => Math.round(K[e].tanda_cerrados * 100 / K[e].tanda_total) + ' %', num = (x) => Number(x).toLocaleString('en-US');
      const de = (clave) => PERSONAS.find((x) => x.clave === clave);
      desde = edge.consola.length;
      m = await abrir('n3_tanda', paginaDe(st, de('n3')), 1440, 900);
      prueba('n3 con tanda: «Avance de la tanda: 0 resueltos de ' + K['203'].tanda_total + ' (0 %)»', m.texto.indexOf('Avance de la tanda: 0 resueltos de ' + num(K['203'].tanda_total) + ' (0 %).') >= 0 && !/La tanda todavía no arranca/.test(m.texto),
        (m.texto.match(/Rezago de antes del arranque[\s\S]{0,260}/) || [''])[0].replace(/\s+/g, ' '));
      m = await abrir('n5_tanda', paginaDe(st, de('n5')), 1440, 900);
      prueba('n5 con tanda: «Avance de la tanda: 9 resueltos de ' + K['202'].tanda_total + ' (' + por('202') + ')»', m.texto.indexOf('Avance de la tanda: 9 resueltos de ' + num(K['202'].tanda_total) + ' (' + por('202') + ').') >= 0,
        (m.texto.match(/Rezago de antes del arranque[\s\S]{0,260}/) || [''])[0].replace(/\s+/g, ' '));
      const tres = ['101', '202', '203'].reduce((a, e) => ({ total: a.total + K[e].tanda_total, cerrados: a.cerrados + K[e].tanda_cerrados }), { total: 0, cerrados: 0 });
      m = await abrir('n4_tanda', paginaDe(st, de('n4')), 1440, 900);
      prueba('n4 con tanda: debajo del rezago, «tanda: ' + tres.cerrados + ' de ' + tres.total + ' resueltos»', m.texto.indexOf('tanda: ' + num(tres.cerrados) + ' de ' + num(tres.total) + ' resueltos') >= 0 &&
        m.texto.indexOf('Avance de la tanda: ' + num(tres.cerrados) + ' resueltos de ' + num(tres.total)) >= 0, (m.texto.match(/Rezago[\s\S]{0,80}/) || [''])[0].replace(/\s+/g, ' '));
      m = await abrir('n6_tanda', paginaDe(st, de('n6')), 1440, 900);
      prueba('n6 con tanda: la línea de «Por sucursal» lleva el avance', m.texto.indexOf('Avance de la tanda: ' + num(tres.cerrados) + ' resueltos de ' + num(tres.total)) >= 0, (m.texto.match(/Críticos vencidos: [\s\S]{0,200}/) || [''])[0].replace(/\s+/g, ' '));
      m = await abrir('admin_tanda', paginaDe(st, admin), 1440, 900);
      prueba('admin con tanda: en Repartir, «tanda: ' + T.tanda_cerrados + ' de ' + T.tanda_total + ' resueltos»', m.texto.indexOf('tanda: ' + num(T.tanda_cerrados) + ' de ' + num(T.tanda_total) + ' resueltos') >= 0 &&
        m.texto.indexOf('Avance de la tanda: ' + num(T.tanda_cerrados) + ' resueltos de ' + num(T.tanda_total)) >= 0, (m.texto.match(/La tanda del rezago[\s\S]{0,300}/) || [''])[0].replace(/\s+/g, ' '));
      prueba('con tanda: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    }

    console.log('== Quien no tiene portada');
    for (const p of PERSONAS.filter((x) => !x.portada)) {
      desde = edge.consola.length;
      m = await abrir(p.clave, paginaDe(s, p), 1440, 900);
      prueba(p.clave + ': no ve el botón ni el título «Análisis», y no cae en el Centro de mando', !m.boton && !m.titulo && !m.visible, JSON.stringify([m.boton, m.titulo, m.visible]));
      prueba(p.clave + ': su página ni siquiera pide el módulo del Centro de mando', m.sinCuerpo === true && m.modulos.split(',').indexOf('mando') < 0, JSON.stringify([m.sinCuerpo, m.modulos]));
      m = await abrir(p.clave + '_forzado', paginaDe(s, p, { arranque: 'await nav("mando"); await new Promise(function (r) { setTimeout(r, 300); });' }), 1440, 900);
      prueba(p.clave + ': si fuerza la pantalla, el servidor no le da nada', /Tu usuario no tiene portada en el Centro de mando/.test(m.texto) && m.texto.length < 80, m.texto.substring(0, 60));
    }

    console.log('== Con el cierre sin publicar hace más de una hora');
    const viejo = servidor(texto, datos.revision.hora_ms + 95 * MIN);
    for (const p of PERSONAS.filter((x) => x.portada)) {
      m = await abrir(p.clave + '_viejo', paginaDe(viejo, p), 1440, 900);
      prueba(p.clave + ': la portada avisa «Datos de las …; el cierre no ha publicado desde entonces»', /Datos de(l \d{1,2}\/\d{2} a)? las \d{1,2}:\d{2} [ap]\. m\.; el cierre no ha publicado desde entonces\./.test(m.texto), (m.texto.match(/Datos de.{0,80}/) || [''])[0]);
    }

    console.log('== «Usuarios y roles»: el campo Nivel');
    {
      const inicio = s.pedir('usuariosAdmInicio', 't1');
      prueba('el servidor manda los seis niveles y el nivel de cada usuario', inicio.ok === true && inicio.niveles.length === 6 && inicio.usuarios.find((u) => u.id === '30').nivel === 3 &&
        inicio.usuarios.find((u) => u.id === '70').nivel === 0);
      const f = path.join(SALIDA, 'mando_usuarios.html');
      fs.writeFileSync(f, pagina({ usuario: s.usuario(admin), respuestas: { usuariosAdmPuedo: true, usuariosAdmInicio: inicio, usuariosAdmHistorial: { ok: true, cambios: [] }, mandoPortada: null },
        arranque: 'await new Promise(function (r) { setTimeout(r, 350); }); document.getElementById("nav-usuarios").click(); await new Promise(function (r) { setTimeout(r, 400); });', reposo: 500 },
        { extra: 'RESPUESTAS.usuariosAdmGuardar = function (tok, d) { window.__guardado = d; return { ok: false, error: "Página local: aquí no se guarda." }; };' }));
      desde = edge.consola.length;
      await medir(1440, 900);
      await edge.abrir(pathToFileURL(f).href);
      await espera(300);
      const filas = await edge.evaluar('Array.prototype.map.call(document.querySelectorAll("#usu-tabla tr"), function (t) { return t.getAttribute("data-id") + ":" + (/\\bN(\\d)\\b/.exec(t.children[1].textContent) || ["", ""])[1]; }).join(" ")');
      prueba('la tabla enseña el nivel de cada quien (N3, N4…) y nada para quien no tiene', filas.split(' ').sort().join(' ') === '10:1 1: 30:3 40:4 50:5 60:6 70:', filas);
      await clic('#usu-tabla tr[data-id="70"]');
      await espera(300);
      const campo = await edge.evaluar('(function () { var x = document.getElementById("usu-v-nivel"); return { abierta: !document.getElementById("usu-ventana").classList.contains("hidden"), valor: x.value, ' +
        'opciones: Array.prototype.map.call(x.options, function (o) { return o.textContent; }).join(" | ") }; })()');
      prueba('la ficha tiene el campo «Nivel», con «sin nivel» y los seis', campo.abierta && campo.valor === '0' &&
        campo.opciones === 'Sin nivel: no ve el Centro de mando | 1 · Operario | 2 · Asistente de Encargado de Almacén | 3 · Encargado de Almacén | 4 · Coordinador | 5 · Encargado de Sucursal | 6 · Directiva', campo.opciones);
      await edge.evaluar('(function () { var x = document.getElementById("usu-v-nivel"); x.value = "4"; x.dispatchEvent(new Event("change", { bubbles: true })); return true; })()');
      await clic('#view-usuarios [data-usu="revisar"]');
      await espera(200);
      const cambios = await edge.evaluar('document.getElementById("usu-cambios").innerText');
      prueba('antes de guardar dice lo que va a cambiar: «Nivel: sin nivel → 4 · Coordinador»', cambios.trim() === 'Nivel: sin nivel → 4 · Coordinador', cambios);
      await clic('#usu-confirmar [data-usu="confirmar"]');
      await espera(300);
      const guardado = await edge.evaluar('window.__guardado || null');
      prueba('al guardar, el nivel viaja al servidor', !!guardado && guardado.nivel === 4 && guardado.id === '70', JSON.stringify(guardado && [guardado.id, guardado.nivel]));
      const r = s.pedir('usuariosAdmGuardar', 't1', guardado);
      prueba('y el servidor de verdad lo guarda con su bitácora', r && r.ok === true && r.usuario.nivel === 4 && JSON.stringify(r.cambios) === JSON.stringify([{ que: 'Nivel', antes: 'sin nivel', despues: '4 · Coordinador' }]),
        JSON.stringify(r && (r.error || r.cambios)));
      prueba('con eso la persona ya abre su portada (la del Coordinador)', (s.pedir('mandoPortada', 't70') || {}).portada === 'coordinador');
      s.pedir('usuariosAdmGuardar', 't1', Object.assign({}, guardado, { nivel: '', version: r.usuario.version }));   // se deja como estaba para lo que sigue
      prueba('y al quitárselo deja de verla', (s.pedir('mandoPortada', 't70') || {}).motivo === 'sin_nivel');
      prueba('usuarios: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    }

    console.log('== En un teléfono (390 px)');
    for (const p of PERSONAS.filter((x) => x.portada)) {
      const arranque = p.clave === 'admin' ? 'await new Promise(function (r) { setTimeout(r, 350); }); await nav("mando");' : '';
      desde = edge.consola.length;
      m = await abrir(p.clave + '_390', paginaDe(s, p, { arranque }), 390, 844, true);
      prueba(p.clave + ' a 390 px: se ve la portada', m.visible && m.h1 === 'Centro de mando');
      prueba(p.clave + ' a 390 px: la página no se desplaza de lado', m.desborde <= 0, 'sobran ' + m.desborde + ' px');
      prueba(p.clave + ' a 390 px: nada se sale de la pantalla ni rueda de lado por dentro', !m.fuera.length && !m.ruedan.length, JSON.stringify([m.fuera, m.ruedan]));
      prueba(p.clave + ' a 390 px: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
      await foto(FOTO[p.portada] + '_390', 390, true);
    }

    console.log('== La sesión, en todas las páginas abiertas');
    prueba('en ninguna de las ' + abiertas + ' páginas llegó sin sesión una función que la pide', abiertas > 0 && sinSesion.length === 0, sinSesion.slice(0, 5).join(' | '));
  } finally {
    await edge.cerrar();
  }
  console.log('\n' + (fallas ? fallas + ' de ' + hechas + ' comprobaciones FALLARON' : 'TODO BIEN: ' + hechas + ' comprobaciones'));
  process.exit(fallas ? 1 : 0);
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
