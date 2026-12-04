// mando_guia_local.js — Las cuatro portadas con el molde de la guía (rediseño R2 a R5, 03/12/2026), en esta PC.
//
// Como mando_local.js: el servidor es el de verdad (Controller_Mando.js en Node con gas_falso.js), los usuarios son
// inventados y la página es el Index.html de verdad en un Edge sin ventana. Aquí la página pide mandoGuia (la de siempre
// la pide mandoPortada; mando_local.js revisa esa, que es también lo que se enseña si la nueva falla).
//
// OJO: las páginas y las fotos llevan datos reales. Las páginas van a manual/salida/ y las fotos donde diga --fotos; las
// dos carpetas están fuera de git. En las fotos los productos y proveedores van tapados. Aquí no se imprime ningún caso.
//
//   node pruebas_wms/manual/mando_guia_local.js                        con el archivo que dejó el cierre
//   node pruebas_wms/manual/mando_guia_local.js --archivo <ruta>       con otro centro_mando.json (formato 2 o 3)
//   node pruebas_wms/manual/mando_guia_local.js --fotos <carpeta>      además guarda las fotos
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

/** La carpeta donde el cierre deja el archivo. Del .env se lee SOLO la línea de MANDO_SALIDA. */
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
const PERSONAS = [
  { clave: 'admin', id: '1', nombre: 'Admin de prueba', almacenes: '101,102,202,203', rol: 'ADMIN', vistas: 'dashboard,conteo,monitor', nivel: '', portada: 'repartir' },
  { clave: 'n3', id: '30', nombre: 'Encargado de prueba', almacenes: '203', rol: 'ALMACEN', vistas: 'conteo', nivel: 3, portada: 'encargado' },
  { clave: 'n4', id: '40', nombre: 'Coordinador de prueba', almacenes: '101,102,202,203', rol: 'GERENCIA', vistas: 'dashboard', nivel: 4, portada: 'coordinador' },
  { clave: 'n5', id: '50', nombre: 'Sucursal de prueba', almacenes: '202', rol: 'GERENCIA', vistas: 'dashboard', nivel: 5, portada: 'sucursal' },
  { clave: 'n6', id: '60', nombre: 'Directiva de prueba', almacenes: '101', rol: 'GERENCIA', vistas: 'dashboard', nivel: 6, portada: 'directiva' },
];
const FOTO = { encargado: 'r_3_encargado', coordinador: 'r_4_coordinador', sucursal: 'r_5_sucursal', directiva: 'r_6_directiva' };

function servidor(texto, ahora) {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Auditoria.js', 'Controller_Usuarios.js', 'Controller_Exportador.js', 'Controller_Mando.js'] });
  const hoja = gas.hoja('WMS_Usuarios', [CABECERA].concat(PERSONAS.map((p) => [p.id, p.nombre, 'clave-de-prueba', p.almacenes, p.rol, true, p.vistas, '', '', '', p.nivel])));
  gas.props.set('WS_URL_DPE', 'ws-dpe');
  gas.props.set('WS_URL_SIC', 'ws-opt');
  const s = { gas, ahora };
  gas.reloj = () => s.ahora;
  gas.ctx.__ahora = () => s.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  gas.correr("WMS_SELLO = '2026-12-03 15:35:30 abc1234'");
  const cache = gas.ctx.CacheService.getScriptCache();
  PERSONAS.forEach((p) => cache.put('wms_tok_t' + p.id, JSON.stringify({ id: p.id, verMoneda: true, verIA: false, almacenes: [] }), 21600));
  const raiz = new gas.drive.Carpeta('WMS instantaneas', null);
  gas.props.set('EXPORT_FOLDER_ID', raiz.getId());
  raiz.createFolder('centro_mando').createFile('centro_mando.json', texto, 'application/json');
  s.carga = gas.ctx._mandoCargar_();
  s.pedir = (nombre, ...a) => { const r = gas.ctx[nombre](...a); return r === undefined || r === null ? null : JSON.parse(JSON.stringify(r)); };
  s.usuario = (p) => {
    const L = gas.ctx._accesoLibro_(), fila = hoja.v.findIndex((f, i) => i > 0 && String(f[0]) === p.id);
    return JSON.parse(JSON.stringify(gas.ctx._accesoUsuario_(L, fila, 't' + p.id)));
  };
  return s;
}

/** Lo que el servidor le contestaría a esta persona, por «vista|edificio», con las dos puertas. */
function tablas(s, p, admin) {
  const g = {}, t = {};
  (admin ? ['', 'repartir', 'encargado', 'coordinador', 'sucursal', 'directiva'] : ['']).forEach((v) => ['', '101', '202', '203'].forEach((e) => {
    g[v + '|' + e] = s.pedir('mandoGuia', 't' + p.id, v, e);
    t[v + '|' + e] = s.pedir('mandoPortada', 't' + p.id, v, e);
  }));
  return { g, t };
}

function paginaDe(s, p, o) {
  o = o || {};
  const admin = p.clave === 'admin', T = tablas(s, p, admin);
  const extra = 'const TG = ' + JSON.stringify(T.g) + ', TP = ' + JSON.stringify(T.t) + ';\n' +
    (o.tapar ? 'window.__mandoTapar = true;\n' : '') +
    'const de = function (T, v, e) { const k = (v || "") + "|" + (e || ""); return k in T ? T[k] : T[(v || "") + "|"]; };\n' +
    'RESPUESTAS.mandoGuia = function (tok, v, e) { window.__guia = (window.__guia || 0) + 1; ' + (o.guiaFalla ? 'throw new Error("falla de prueba");' : 'return de(TG, v, e);') + ' };\n' +
    'RESPUESTAS.mandoPortada = function (tok, v, e) { window.__portada = (window.__portada || 0) + 1; return de(TP, v, e); };\n' +
    'RESPUESTAS.mandoAdmin = function (tok, accion) { return accion === "estado" ? { cargador: null } : null; };\n';
  const arranque = admin ? 'await new Promise(function (r) { setTimeout(r, 350); }); document.getElementById("nav-mando").click();' : '';
  return pagina({ usuario: s.usuario(p), respuestas: { usuariosAdmPuedo: admin }, arranque, reposo: 900 }, { extra });
}

let fallas = 0, hechas = 0;
function prueba(nombre, ok, detalle) {
  hechas++;
  if (!ok) { fallas++; console.log('  FALLA  ' + nombre + (detalle !== undefined && detalle !== '' ? '  →  ' + detalle : '')); } else console.log('  ok     ' + nombre);
}

const MIRAR = `(function () {
  const v = document.getElementById('view-mando'), c = document.getElementById('mando-cuerpo');
  const ancho = window.innerWidth, fuera = [], ruedan = [];
  const escondido = (e) => { for (let x = e; x && x !== c; x = x.parentElement) { const s = getComputedStyle(x); if (s.position === 'absolute' && s.clip !== 'auto') return true; } return false; };
  Array.prototype.forEach.call(c.querySelectorAll('*'), (e) => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!r.width || escondido(e)) return;
    if (r.right > ancho + 0.5 || r.left < -0.5) fuera.push(e.tagName + '.' + e.className);
    if (e.scrollWidth > e.clientWidth + 1 && /auto|scroll/.test(s.overflowX) && !e.closest('.tabla, .tvtabla, .tvsem')) ruedan.push(e.tagName + '.' + e.className);
  });
  let sube = 0;
  for (let e = c; e; e = e.parentElement) sube = Math.max(sube, e.scrollHeight - e.clientHeight);
  const vis = (sel) => Array.prototype.filter.call(c.querySelectorAll(sel), (e) => e.getBoundingClientRect().width > 0);
  return { visible: !!v && !v.classList.contains('hidden-view'), texto: c.innerText, guia: !!c.querySelector('.gm'), vieja: !!c.querySelector('.md-cabeza'),
    desborde: document.documentElement.scrollWidth - ancho, fuera: fuera.slice(0, 5), ruedan: ruedan.slice(0, 5), sube: sube, nGuia: window.__guia || 0, nPortada: window.__portada || 0,
    botones: vis('button').map((x) => x.textContent.trim()).filter(Boolean), vercomo: vis('[data-md="ver"]').map((x) => x.getAttribute('data-k')),
    marcada: (c.querySelector('[data-md="ver"].on') || { getAttribute: () => '' }).getAttribute('data-k'), h1: (c.querySelector('h1') || {}).textContent || '',
    tabs: vis('[data-gm="tab"]').map((x) => x.getAttribute('data-k')), ventana: !!c.querySelector('#gm-velo .ventana'), ventanaTexto: (c.querySelector('#gm-velo .ventana') || {}).innerText || '',
    ultima: (c.lastElementChild || {}).className || '', datosViejo: !!c.querySelector('.datos.viejo') };
})()`;

(async function () {
  const ruta = arg('--archivo') || path.join(carpetaDelCierre(), 'centro_mando.json');
  if (!fs.existsSync(ruta)) throw new Error('no encuentro el archivo del cierre (' + path.basename(ruta) + '): dame la ruta con --archivo');
  const texto = fs.readFileSync(ruta, 'utf8'), datos = JSON.parse(texto), f3 = datos.formato >= 3 && !!datos.agenda_tv;
  const carpetaFotos = arg('--fotos');
  fs.mkdirSync(SALIDA, { recursive: true });
  if (carpetaFotos) fs.mkdirSync(carpetaFotos, { recursive: true });
  console.log('Archivo del cierre: formato ' + datos.formato + ', revisión de las ' + String(datos.revision.hora).substring(11, 16) + ', ' + datos.casos.length + ' casos' +
    (f3 ? ' (con los 12 meses y las agendas).' : ' (sin los 12 meses ni las agendas: se revisa que la portada salga igual).'));
  const s = servidor(texto, datos.revision.hora_ms + 12 * MIN);
  prueba('el cargador lo carga', s.carga.ok === true, s.carga.texto);

  const edge = await abrirEdge();
  const medir = (ancho, alto, tel) => edge.llamar('Emulation.setDeviceMetricsOverride', { width: ancho, height: alto, deviceScaleFactor: 1, mobile: !!tel });
  const sinSesion = [];
  const abrir = async (nombre, html, ancho, alto, tel) => {
    const f = path.join(SALIDA, 'guia_' + nombre + '.html');
    fs.writeFileSync(f, html);
    await medir(ancho, alto, tel);
    await edge.abrir(pathToFileURL(f).href);
    await espera(300);
    (await edge.evaluar('(window.__sinSesion || []).slice()')).forEach((n) => sinSesion.push(nombre + ': ' + n));
    return edge.evaluar(MIRAR);
  };
  const mirar = () => edge.evaluar(MIRAR);
  const clic = (sel) => edge.evaluar('(function () { var x = document.querySelector(' + JSON.stringify(sel) + '); if (!x) return false; x.click(); return true; })()');
  const foto = async (nombre, ancho, tel) => {
    if (!carpetaFotos) return;
    const m = await mirar(), alto = (tel ? 844 : 900) + m.sube + 24;
    await medir(ancho, alto, tel);
    await espera(350);
    const f = await edge.llamar('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(carpetaFotos, nombre + '.png'), Buffer.from(f.data, 'base64'));
    console.log('         foto: ' + nombre + '.png  (' + ancho + ' × ' + alto + ')');
    await medir(ancho, tel ? 844 : 900, tel);
    await espera(150);
  };
  const consolaLimpia = (desde) => edge.consola.slice(desde).filter((x) => x.indexOf('[WMS] Usuario') < 0);
  const DINERO = /RD\s?\$|\$\s?\d/;
  const ESCRIBE = /Responder|Firmar|Aprobar|Asignar|Guardar|Cerrar el caso|Pedir la firma/;
  const tapar = !!carpetaFotos;

  try {
    console.log('== Cada nivel entra y ve su portada con el molde de la guía (1440 px)');
    for (const p of PERSONAS.filter((x) => x.clave !== 'admin')) {
      const desde = edge.consola.length;
      let m = await abrir(p.clave, paginaDe(s, p, { tapar }), 1440, 900);
      prueba(p.clave + ': entra directo y ve la portada nueva', m.visible && m.guia && !m.vieja && m.h1 === 'Centro de mando', JSON.stringify([m.visible, m.guia, m.vieja, m.h1]));
      prueba(p.clave + ': una sola llamada (mandoGuia), sin pedir la de antes', m.nGuia === 1 && m.nPortada === 0, JSON.stringify([m.nGuia, m.nPortada]));
      prueba(p.clave + ': sin «Ver como» ni «Mantenimiento»', m.vercomo.length === 0 && !/Mantenimiento|Admin · solo lectura/.test(m.texto));
      prueba(p.clave + ': dice de qué hora es el dato y no avisa de dato viejo', /Actualizado (?:(?:dom|lun|mar|mié|jue|vie|sáb) )?(?:\d{1,2}-[a-z]{3} )?\d{1,2}:\d{2} [ap]\. m\./.test(m.texto) && !/no ha publicado desde entonces/.test(m.texto) && !m.datosViejo);
      prueba(p.clave + ': ningún botón que escriba (eso llega con M2)', !m.botones.some((b) => ESCRIBE.test(b)), JSON.stringify(m.botones.filter((b) => ESCRIBE.test(b))));
      prueba(p.clave + ': el semáforo de indicadores' + (f3 ? ', con la tendencia de 12 meses' : ', con la línea base'), /Semáforo de indicadores/.test(m.texto) &&
        (f3 ? /Tendencia de 12 meses al \d{2}\/\d{2}\/\d{4}/.test(m.texto) : /Línea base del/.test(m.texto)));
      if (p.portada === 'encargado') prueba('n3: ni un RD$ en toda la portada, ni «con montos»', !DINERO.test(m.texto) && !/con montos/.test(m.texto), (m.texto.match(/.{0,30}(RD\s?\$|\$\s?\d).{0,20}/) || [''])[0]);
      else prueba(p.clave + ': con montos', DINERO.test(m.texto) && /con montos/.test(m.texto));
      if (p.portada !== 'directiva' && f3) prueba(p.clave + ': los casos llevan su código corto', /CAS-\d{4}/.test(m.texto));
      prueba(p.clave + ': ' + (p.portada === 'directiva' ? 'sin pestañas (la agenda de recepción no es suya)' : 'dos pestañas: Portada y Recepción y conteos'),
        p.portada === 'directiva' ? m.tabs.length === 0 : m.tabs.join(',') === 'portada,recepcion', m.tabs.join(','));
      prueba(p.clave + ': la página no se desplaza de lado a 1440 px', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
      // Un indicador abre su ventana; tocar dentro no la cierra; la × sí.
      await clic('#mando-cuerpo [data-gm="ind"]');
      await espera(200);
      m = await mirar();
      prueba(p.clave + ': un indicador abre su ventana', m.ventana, '');
      await clic('#gm-velo .ventana h2');
      await espera(150);
      const sigue = (await mirar()).ventana;
      await clic('#gm-velo .cerrar');
      await espera(150);
      prueba(p.clave + ': tocar dentro de la ventana no la cierra; la × sí', sigue && !(await mirar()).ventana);
      if (await clic('#mando-cuerpo [data-gm="caso"]')) {
        await espera(200);
        m = await mirar();
        prueba(p.clave + ': un caso abre su ventana, y dice que responder llega con M2', m.ventana && /llegan con M2/.test(m.ventanaTexto) && !m.botones.some((b) => ESCRIBE.test(b)), m.ventanaTexto.substring(0, 80));
        await clic('#gm-velo .cerrar');
        await espera(100);
      }
      await foto(FOTO[p.portada], 1440);
      if (p.portada !== 'directiva') {
        await clic('#mando-cuerpo [data-gm="tab"][data-k="recepcion"]');
        await espera(250);
        m = await mirar();
        prueba(p.clave + ': «Recepción y conteos» ' + (f3 ? 'enseña la agenda de la semana con la lista de la TV' : 'dice que la agenda no llegó en esta revisión'),
          (f3 ? /Agenda de recepción/.test(m.texto) && !/no llegó en esta revisión/.test(m.texto) : /no llegó en esta revisión/.test(m.texto)) && /La asignación de conteos llega la semana que viene, con M2/.test(m.texto),
          m.texto.substring(0, 120).replace(/\s+/g, ' '));
        // La 146 (04/12/2026): los ajustes cerrados sin firma, solo para mirar, con el título y las palabras de la dirección.
        const conAjustes = !!(datos.ajustes && Array.isArray(datos.ajustes.filas));
        prueba(p.clave + ': ' + (conAjustes ? '«Ajustes cerrados sin firma · últimos 30 días», con «Señales para revisar», sin botones que escriban' : 'dice que los ajustes no llegaron en esta revisión'),
          /Ajustes cerrados sin firma · últimos 30 días/.test(m.texto) && /Así se aprobarían con las reglas nuevas\. Aprobar y recontar llegan con M2\./.test(m.texto) && !/Ajustes por aprobar/.test(m.texto) &&
          (conAjustes ? /Señales para revisar/.test(m.texto) : /No llegaron en esta revisión/.test(m.texto)) && !m.botones.some((b) => ESCRIBE.test(b)), m.botones.filter((b) => ESCRIBE.test(b)).join(','));
        if (conAjustes && p.portada === 'sucursal') {
          const ed = p.almacenes.split(',')[0];
          const suyos = datos.ajustes.filas.filter((f) => f.edificio === ed && f.firma === 'sucursal').length;
          prueba(p.clave + ': solo los ajustes de la ' + ed + ' que llevarían su firma (' + suyos + ')', new RegExp('\\b' + suyos + ' ajustes?\\b').test(m.texto) && !/Ningún ajuste/.test(m.texto) === suyos > 0);
        }
        prueba(p.clave + ': en la agenda tampoco se desplaza de lado', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
        if (p.portada === 'encargado') prueba('n3: en la agenda, ni un RD$', !DINERO.test(m.texto));
        if (f3 && await clic('#mando-cuerpo [data-gm="chip"]')) {
          await espera(200);
          m = await mirar();
          prueba(p.clave + ': un nombre de la agenda abre la misma ventana que en la TV', m.ventana && /la misma ventana que abre la TV/.test(m.ventanaTexto), m.ventanaTexto.substring(0, 60));
          await clic('#gm-velo .cerrar');
          await espera(100);
        }
        await foto(FOTO[p.portada] + '_recepcion', 1440);
      }
      prueba(p.clave + ': la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    }

    console.log('== El Admin: Repartir como antes; las otras cuatro, nuevas');
    const admin = PERSONAS[0];
    let desde = edge.consola.length, m = await abrir('admin', paginaDe(s, admin, { tapar }), 1440, 900);
    prueba('admin: abre en «Repartir», con la portada de antes', m.vieja && !m.guia && m.marcada === 'repartir' && /Casos por área y almacén/.test(m.texto), JSON.stringify([m.vieja, m.guia, m.marcada]));
    prueba('admin: «Ver como» con las cinco, y «Mantenimiento» al final', m.vercomo.join(',') === 'repartir,encargado,coordinador,sucursal,directiva' && /md-mant/.test(m.ultima), m.vercomo.join(',') + ' · ' + m.ultima);
    for (const v of ['encargado', 'coordinador', 'sucursal', 'directiva']) {
      await clic('#mando-cuerpo [data-md="ver"][data-k="' + v + '"]');
      await espera(400);
      m = await mirar();
      prueba('admin: «' + v + '» con el molde nuevo, su «Ver como» arriba y «Mantenimiento» al final', m.guia && m.marcada === v && m.vercomo.length === 5 && /md-mant/.test(m.ultima), JSON.stringify([m.guia, m.marcada, m.ultima]));
      if (v === 'encargado') {
        prueba('admin: en la del nivel 3 tampoco ve montos', !DINERO.test(m.texto));
        await edge.evaluar('(function () { var x = document.querySelector("#mando-cuerpo select[data-md=edificio]"); x.value = "202"; x.dispatchEvent(new Event("change", { bubbles: true })); return true; })()');
        await espera(400);
        const sel = await edge.evaluar('(document.querySelector("#mando-cuerpo select[data-md=edificio]") || {}).value');
        prueba('admin: puede cambiar de almacén en la del nivel 3', sel === '202', sel);
      }
    }
    await clic('#mando-cuerpo [data-md="ver"][data-k="repartir"]');
    await espera(400);
    m = await mirar();
    prueba('admin: y vuelve a «Repartir», como antes', m.vieja && !m.guia && m.marcada === 'repartir');
    prueba('admin: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

    console.log('== Si la portada nueva falla, se enseña la de antes');
    desde = edge.consola.length;
    m = await abrir('n4_falla', paginaDe(s, PERSONAS[2], { guiaFalla: true }), 1440, 900);
    prueba('n4: con mandoGuia fallando, sale la portada de antes (nunca en blanco)', m.vieja && !m.guia && /Revisado a las/.test(m.texto) && m.nPortada === 1, JSON.stringify([m.vieja, m.guia, m.nPortada]));

    console.log('== Con el cierre sin publicar hace más de una hora');
    const viejo = servidor(texto, datos.revision.hora_ms + 95 * MIN);
    for (const p of PERSONAS.filter((x) => x.clave !== 'admin')) {
      m = await abrir(p.clave + '_viejo', paginaDe(viejo, p), 1440, 900);
      prueba(p.clave + ': avisa «Datos de las …; el cierre no ha publicado desde entonces»', m.guia && m.datosViejo && /el cierre no ha publicado desde entonces\./.test(m.texto));
    }

    console.log('== En un teléfono (390 px)');
    for (const p of PERSONAS) {
      desde = edge.consola.length;
      m = await abrir(p.clave + '_390', paginaDe(s, p, { tapar }), 390, 844, true);
      if (p.clave === 'admin') {
        await clic('#mando-cuerpo [data-md="ver"][data-k="coordinador"]');
        await espera(400);
        m = await mirar();
      }
      prueba(p.clave + ' a 390 px: se ve la portada nueva', m.visible && m.guia);
      prueba(p.clave + ' a 390 px: la página no se desplaza de lado ni se sale nada', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
      if (p.portada === 'encargado' || p.portada === 'sucursal') {
        await foto(FOTO[p.portada] + '_390', 390, true);
        await clic('#mando-cuerpo [data-gm="tab"][data-k="recepcion"]');
        await espera(250);
        m = await mirar();
        prueba(p.clave + ' a 390 px: la agenda tampoco se sale', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
        await foto(FOTO[p.portada] + '_recepcion_390', 390, true);
      }
      prueba(p.clave + ' a 390 px: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    }

    console.log('== La sesión');
    prueba('ninguna página pidió sin sesión algo que la pide', sinSesion.length === 0, sinSesion.slice(0, 5).join(' | '));
  } finally {
    await edge.cerrar();
  }
  console.log('\n' + (fallas ? fallas + ' de ' + hechas + ' comprobaciones FALLARON' : 'TODO BIEN: ' + hechas + ' comprobaciones'));
  process.exit(fallas ? 1 : 0);
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
