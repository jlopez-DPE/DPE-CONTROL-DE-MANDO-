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
    'RESPUESTAS.mandoAdmin = function (tok, accion) { return accion === "estado" ? { cargador: null } : null; };\n' +
    'RESPUESTAS.mandoAccion = function (tok, d) { window.__acciones = (window.__acciones || []).concat([d]); ' +
    (o.accionFalla ? 'return { ok: false, error: ' + JSON.stringify(o.accionFalla) + ' };' : 'return { ok: true, id: "x-" + window.__acciones.length, texto: "Recibido." };') + ' };\n';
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

  let desde = 0, m = null;
  try {
    console.log('== Cada nivel entra y ve su portada con el molde de la guía (1440 px)');
    for (const p of PERSONAS.filter((x) => x.clave !== 'admin')) {
      desde = edge.consola.length;
      m = await abrir(p.clave, paginaDe(s, p, { tapar }), 1440, 900);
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
        prueba(p.clave + ': un caso abre su ventana con «Dónde va» y, sin acciones suyas, ningún botón que escriba (pieza 4.3)', m.ventana && /Dónde va/.test(m.ventanaTexto) &&
          /(Aquí no te toca ningún paso|La Directiva solo mira)\./.test(m.ventanaTexto) && !m.botones.some((b) => ESCRIBE.test(b)), m.ventanaTexto.substring(0, 80));
        if (p.portada === 'encargado') prueba('n3: en la ventana del caso, ni un RD$', !DINERO.test(m.ventanaTexto));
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
          /Ajustes cerrados sin firma · últimos 30 días/.test(m.texto) && /Historia de lo cerrado: así se aprobarían con las reglas nuevas\. Lo que espera tu visto bueno o tu firma se aprueba en un solo lugar, tu bandeja\./.test(m.texto) &&
          m.botones.indexOf('Ir a tu bandeja →') >= 0 && !/Ajustes por aprobar/.test(m.texto) &&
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

    console.log('== La ventana del caso con sus botones (M2, pieza 4.3)');
    // El archivo de verdad, con «quién puede qué» de mentira para las personas de prueba: el 30 es dueño de todo lo del 203
    // (recontar, justificar, ajustar), el 1 contó la línea y la Directiva (60) «puede» investigar: igual solo mira.
    const d43 = JSON.parse(texto);
    d43.casos.forEach((c) => { if (c.edificio === '203') { c.m2_puede = { 30: ['recontar', 'justificar', 'ajustar'], 60: ['investigar'] }; c.m2_contaron = ['1']; } });
    const s43 = servidor(JSON.stringify(d43), datos.revision.hora_ms + 12 * MIN);
    prueba('4.3: el cargador lo carga', s43.carga.ok === true, s43.carga.texto);
    const de203 = d43.casos.filter((c) => c.edificio === '203' && !c.en_espera_de && !c.rezago);
    if (!de203.length) prueba('4.3: hay casos del día a día del 203 para probar los botones', false, 'el archivo no trae ninguno');
    else {
      // Uno que «no entró»: lo manda el 30 por la puerta de verdad y el cierre (de mentira) lo rechaza en la hoja del buzón.
      // El más urgente (como ordena la bandeja: vencidos primero y lo que vence antes), para que salga entre las 10 primeras filas.
      const rech = de203.slice().sort((a, b) => ((b.vencido ? 1 : 0) - (a.vencido ? 1 : 0)) || (a.vence_en - b.vence_en))[0];
      const r0 = s43.pedir('mandoAccion', 't30', { caso: rech.id, accion: 'ajustar', datos: { causa: 'Avería, merma o vencido' } });
      prueba('4.3: la puerta de verdad deja pasar lo que el 30 puede', !!r0 && r0.ok === true, JSON.stringify(r0));
      const hb = s43.gas.hojas.get('WMS_Mando_Buzon');
      hb.v[1][6] = 'rechazada'; hb.v[1][7] = 'El caso ya no está en ese paso.'; hb.v[1][8] = '2026-12-08 10:43';
      const n3 = PERSONAS[1], quien = PERSONAS[4];
      desde = edge.consola.length;
      m = await abrir('n3_botones', paginaDe(s43, n3, { tapar }), 1440, 900);
      const valor = (sel, v, ev) => edge.evaluar('(function () { var x = document.querySelector(' + JSON.stringify(sel) + '); if (!x) return false; x.value = ' + JSON.stringify(v) +
        '; x.dispatchEvent(new Event(' + JSON.stringify(ev) + ', { bubbles: true })); return true; })()');
      const opciones = (sel) => edge.evaluar('Array.prototype.map.call(document.querySelectorAll(' + JSON.stringify(sel + ' option') + '), function (o) { return o.value; })');
      const ventana = async () => { await espera(250); return mirar(); };
      // Buscar, entre los casos de la bandeja, el que «no entró» y uno sin nada mandado.
      const filas = await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]").length');
      let libre = -1, noEntro = -1;
      for (let i = 0; i < filas && (libre < 0 || noEntro < 0); i++) {
        await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]")[' + i + '].click()');
        const v = await ventana();
        if (/No entró: El caso ya no está en ese paso\./.test(v.ventanaTexto)) noEntro = i; else if (libre < 0) libre = i;
        await clic('#gm-velo .cerrar');
        await espera(100);
      }
      prueba('4.3: hay un caso sin nada mandado para probar', libre >= 0, String(filas));
      if (noEntro >= 0) {
        await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]")[' + noEntro + '].click()');
        m = await ventana();
        prueba('4.3: lo que el cierre rechazó dice «No entró» y por qué, y los botones siguen', /No entró: El caso ya no está en ese paso\./.test(m.ventanaTexto) && /Mandaste «Pedir el ajuste»/.test(m.ventanaTexto) &&
          m.botones.indexOf('Justificar') >= 0, m.ventanaTexto.substring(0, 160));
        await clic('#gm-velo .cerrar');
        await espera(100);
      } else prueba('4.3: el caso rechazado está entre los primeros de la bandeja', filas < 10, 'no salió en las ' + filas + ' filas: está más abajo (no es una falla de la página)');
      if (libre >= 0) {
        const abrirLibre = async () => { await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]")[' + libre + '].click()'); return ventana(); };
        m = await abrirLibre();
        prueba('4.3: la ventana dice «Dónde va» y «Qué puedes hacer» con los tres botones del dueño', /Dónde va/.test(m.ventanaTexto) && /Qué puedes hacer/.test(m.ventanaTexto) &&
          ['Pedir recuento', 'Justificar', 'Pedir el ajuste'].every((b) => m.botones.indexOf(b) >= 0) && !m.botones.some((b) => /Firmar|Aprobar|Investigar|Tomarlo/.test(b)), m.botones.join(','));
        prueba('4.3: la ventana del nivel 3, sin un RD$', !DINERO.test(m.ventanaTexto));
        await foto('m2_43_ventana', 1440);
        // Justificar: sin causa no sigue; «Otra» pide texto; la confirmación es de una línea; al mandar, «Enviado».
        await clic('#gm-velo [data-gm="acc"][data-k="justificar"]');
        m = await ventana();
        const causas = await opciones('#gm-velo select[data-dato="causa"]');
        prueba('4.3: «Justificar» abre su cuadro con las 9 causas', causas.length === 10 && causas[0] === '', causas.join(','));
        await clic('#gm-velo [data-gm="paso"][data-k="seguir"]');
        m = await ventana();
        prueba('4.3: sin causa no sigue', /Falta la causa\./.test(m.ventanaTexto));
        await valor('#gm-velo select[data-dato="causa"]', '8', 'change');
        await espera(150);
        await valor('#gm-velo textarea[data-dato="texto"]', 'corto', 'input');
        await clic('#gm-velo [data-gm="paso"][data-k="seguir"]');
        m = await ventana();
        prueba('4.3: «Otra» pide un texto de 10 letras o más', /«Otra» lleva un texto de 10 letras o más\./.test(m.ventanaTexto));
        await valor('#gm-velo textarea[data-dato="texto"]', 'Se mojó en el techo del almacén', 'input');
        await clic('#gm-velo [data-gm="paso"][data-k="seguir"]');
        m = await ventana();
        await foto('m2_43_confirmar', 1440);
        prueba('4.3: la confirmación de una línea', /¿Mandar la justificación «Otra: Se mojó en el techo del almacén» al Coordinador\?/.test(m.ventanaTexto) && m.botones.indexOf('Sí, mandar') >= 0);
        await clic('#gm-velo [data-gm="paso"][data-k="mandar"]');
        await espera(400);
        m = await mirar();
        const mandadas = await edge.evaluar('window.__acciones || []');
        prueba('4.3: al mandar, el caso dice «Enviado · se confirma en la revisión de las …» y los botones se van', /Enviado · se confirma en la revisión de las \d{1,2}:\d{2} [ap]\. m\./.test(m.ventanaTexto) &&
          /Justificar: Otra: Se mojó en el techo del almacén/.test(m.ventanaTexto) && m.botones.indexOf('Justificar') < 0, m.ventanaTexto.substring(0, 160));
        const j = mandadas[0] || {};
        prueba('4.3: lo que sale hacia la puerta: el caso, la acción y la causa con su texto', mandadas.length === 1 && j.accion === 'justificar' && j.datos && j.datos.causa === 'Otra' &&
          j.datos.texto === 'Se mojó en el techo del almacén' && Object.keys(j.datos).length === 2, JSON.stringify(j));
        const rj = s43.pedir('mandoAccion', 't30', j);
        prueba('4.3: y la puerta de verdad lo acepta', !!rj && rj.ok === true, JSON.stringify(rj));
        await clic('#gm-velo .cerrar');
        await espera(100);
        m = await abrirLibre();
        prueba('4.3: al volver a abrir el caso, sigue «Enviado» (no se manda dos veces)', /Enviado · se confirma/.test(m.ventanaTexto) && m.botones.indexOf('Justificar') < 0);
        await clic('#gm-velo .cerrar');
        await espera(100);
        // Pedir recuento en otro caso: quien contó la línea no sale en la lista.
        const otro = [0, 1, 2].find((i) => i !== libre && i !== noEntro);
        if (otro < filas) {
          await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]")[' + otro + '].click()');
          await ventana();
          await clic('#gm-velo [data-gm="acc"][data-k="recontar"]');
          m = await ventana();
          const gente = await opciones('#gm-velo select[data-dato="persona"]');
          prueba('4.3: «Pedir recuento» ofrece la gente activa del 203 sin quien contó la línea (el 1)', gente.join(',') === ',30,40' && /No salen quienes contaron la línea \(usuario 1\)/.test(m.ventanaTexto), gente.join(','));
          await valor('#gm-velo select[data-dato="persona"]', '40', 'change');
          await espera(150);
          await clic('#gm-velo [data-gm="paso"][data-k="seguir"]');
          m = await ventana();
          prueba('4.3: la confirmación del recuento', /¿Pedir el recuento de CAS-\d{4} al usuario 40\?/.test(m.ventanaTexto), m.ventanaTexto.substring(0, 200));
          await clic('#gm-velo [data-gm="paso"][data-k="mandar"]');
          await espera(400);
          const r2 = (await edge.evaluar('window.__acciones || []'))[1] || {};
          prueba('4.3: el recuento sale con la persona y la puerta de verdad lo acepta', r2.accion === 'recontar' && r2.datos && r2.datos.persona === '40' &&
            (s43.pedir('mandoAccion', 't30', r2) || {}).ok === true, JSON.stringify(r2));
          await clic('#gm-velo .cerrar');
          await espera(100);
        } else prueba('4.3: hay un tercer caso para pedir el recuento', false, String(filas));
      }
      prueba('4.3: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
      // Si la puerta lo rechaza, el cuadro lo dice y no queda «Enviado».
      const s43b = servidor(JSON.stringify(d43), datos.revision.hora_ms + 12 * MIN);       // sin nada mandado todavía
      m = await abrir('n3_botones_no', paginaDe(s43b, n3, { tapar, accionFalla: 'Eso no te toca en este caso ahora.' }), 1440, 900);
      await clic('#mando-cuerpo [data-gm="caso"]');
      await ventana();
      if (await clic('#gm-velo [data-gm="acc"][data-k="ajustar"]')) {
        // Pieza 4.6 (09/12/2026, quien opera: 3a): «Pedir el ajuste» pide su causa, con la lista de «Justificar».
        await ventana();
        const causasAj = await opciones('#gm-velo select[data-dato="causa"]');
        await clic('#gm-velo [data-gm="paso"][data-k="seguir"]');
        m = await ventana();
        prueba('4.6: «Pedir el ajuste» abre su cuadro con las 9 causas y sin causa no sigue', causasAj.length === 10 && /Falta la causa\./.test(m.ventanaTexto), causasAj.join(','));
        await valor('#gm-velo select[data-dato="causa"]', '6', 'change');
        await espera(150);
        await clic('#gm-velo [data-gm="paso"][data-k="seguir"]');
        m = await ventana();
        prueba('4.6: la confirmación del ajuste dice su causa', /¿Pedir el ajuste por «Avería, merma o vencido»\? Primero lo firma el Encargado de Almacén\./.test(m.ventanaTexto),
          m.ventanaTexto.substring(0, 200));
        await clic('#gm-velo [data-gm="paso"][data-k="mandar"]');
        await espera(400);
        m = await mirar();
        prueba('4.3: si la puerta no lo deja, el cuadro dice por qué y el caso no queda «Enviado»', /Eso no te toca en este caso ahora\./.test(m.ventanaTexto) && !/Enviado · se confirma/.test(m.ventanaTexto), m.ventanaTexto.substring(0, 160));
      } else prueba('4.3: el primer caso trae «Pedir el ajuste»', false);
      // A 390 px el cuadro no se sale.
      m = await abrir('n3_botones_390', paginaDe(s43b, n3, { tapar }), 390, 844, true);
      await clic('#mando-cuerpo [data-gm="caso"]');
      await ventana();
      await clic('#gm-velo [data-gm="acc"][data-k="justificar"]');
      m = await ventana();
      prueba('4.3 a 390 px: la ventana con su cuadro no se desplaza de lado', m.ventana && m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
      await foto('m2_43_ventana_390', 390, true);
      // La Directiva solo mira, aunque el servidor diga que «puede» algo.
      m = await abrir('n6_botones', paginaDe(s43, quien, {}), 1440, 900);
      await clic('#mando-cuerpo [data-gm="suc"][data-k="203"]');
      await espera(250);
      await edge.evaluar('(function () { var b = document.querySelector("#mando-cuerpo [data-gm=filtro][data-k=rezago]"); if (b) b.click(); return !!b; })()');
      await espera(250);
      if (await clic('#mando-cuerpo [data-gm="caso"]')) {
        m = await ventana();
        prueba('4.3: la Directiva solo mira: ningún botón, aunque el servidor le dé uno', /La Directiva solo mira\./.test(m.ventanaTexto) && !/Qué puedes hacer/.test(m.ventanaTexto) && m.botones.indexOf('Investigar') < 0, m.ventanaTexto.substring(0, 120));
      }
    }

    console.log('== El recuento pedido, en la ventana del caso (M2, pieza 4.6)');
    // El archivo de verdad, con los casos del 203 en recuento: el cierre publica en qué va (m2_recuento) y la ventana lo dice.
    // Pasa por el cargador de verdad (la columna M2Recuento de WMS_Alertas) y por la guía (mandoGuia).
    const d46 = JSON.parse(texto);
    d46.casos.forEach((c) => {
      if (c.edificio === '203') Object.assign(c, { m2_puede: {}, m2_estado: 'en_recuento', m2_texto: 'En recuento',
        m2_recuento: { a: '20', estado: 'en_curso', texto: 'Recuento pedido al usuario 20 · abierto.', desde: '2026-12-09 10:15', tareas: ['RCT-1'] } });
    });
    const s46 = servidor(JSON.stringify(d46), datos.revision.hora_ms + 12 * MIN);
    desde = edge.consola.length;
    m = await abrir('n3_recuento', paginaDe(s46, PERSONAS[1], { tapar }), 1440, 900);
    if (await clic('#mando-cuerpo [data-gm="caso"]')) {
      await espera(250);
      m = await mirar();
      prueba('4.6: la ventana dice en qué va el recuento y desde cuándo, debajo del paso', /Paso\s+En recuento[\s\S]*Recuento\s+Recuento pedido al usuario 20 · abierto\. · pedido el /.test(m.ventanaTexto),
        m.ventanaTexto.substring(0, 300));
      prueba('4.6: la ventana del recuento, sin un RD$', !DINERO.test(m.ventanaTexto));
      await foto('m2_46_recuento', 1440);
    } else prueba('4.6: hay un caso del 203 en la bandeja del nivel 3', false);
    prueba('4.6: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

    console.log('== Las bandejas por próxima acción (M2, pieza 4.4)');
    // El archivo de verdad, con posiciones de mentira en la escalera para las personas de prueba (30 Encargado del 203,
    // 40 Coordinador, 50 Sucursal del 202, 60 Directiva). A los demás casos no les toca nada a ninguna de ellas.
    const d44 = JSON.parse(texto), rev44 = String(datos.revision.hora).substring(0, 10), R3 = ['recontar', 'justificar', 'ajustar'];
    const habiles = (dia, n) => { const d = new Date(dia + 'T12:00'); let k = 0; while (k < Math.abs(n)) { d.setDate(d.getDate() + Math.sign(n)); if (d.getDay() % 6) k++; } return d.toISOString().substring(0, 10); };
    const HOY = rev44 + ' 23:00', MANANA = habiles(rev44, 1) + ' 09:00', LUEGO = habiles(rev44, 5) + ' 09:00', AYER = habiles(rev44, -1) + ' 09:00';
    const nuestros = ['30', '40', '41', '50', '60'];
    d44.casos.forEach((c) => {
      c.m2_puede = {};
      ['dueno', 'seguimiento', 'm2_tiene'].forEach((k) => { if (nuestros.indexOf(String(c[k] || '')) >= 0) c[k] = '2'; });
    });
    const del = (ed) => d44.casos.filter((c) => c.edificio === ed && !c.en_espera_de && !c.rezago);
    const a = del('203'), b = del('202').filter((c) => c.monto).concat(del('202').filter((c) => !c.monto));
    const pon = (c, o) => Object.assign(c, { m2_estado: '', m2_texto: '', m2_nivel: 3, m2_marcado: false, m2_vencio: false, m2_contaron: [], m2_segunda: '' }, o);
    if (a.length < 6 || b.length < 6) prueba('4.4: hay 6 casos del día a día en el 203 y 6 en el 202 para probar', false, a.length + ' y ' + b.length);
    else {
      pon(a[0], { dueno: '30', m2_estado: 'ajuste_visto_bueno', m2_texto: 'Ajuste: espera el visto bueno', m2_paso: 'visto_bueno', m2_tiene: '30', m2_vence: MANANA, m2_puede: { 30: ['visto_bueno', 'devolver'] }, m2_segunda: 'tope' });
      pon(a[1], { dueno: '30', m2_estado: 'ajuste_visto_bueno', m2_texto: 'Ajuste: espera el visto bueno', m2_paso: 'visto_bueno', m2_tiene: '30', m2_vence: LUEGO, m2_puede: { 30: ['visto_bueno', 'devolver'] }, m2_segunda: 'no' });
      pon(a[2], { dueno: '30', m2_paso: 'dueno', m2_tiene: '30', m2_vence: HOY, m2_puede: { 30: R3 } });
      pon(a[3], { dueno: '30', m2_paso: 'dueno', m2_tiene: '30', m2_vence: MANANA, m2_puede: { 30: R3 } });
      pon(a[4], { dueno: '30', m2_paso: 'nivel', m2_nivel: 4, m2_tiene: '40', m2_vence: LUEGO, m2_puede: { 40: R3.concat(['investigar', 'devolver_plazo']) } });
      pon(a[5], { dueno: '30', m2_estado: 'justificacion', m2_texto: 'Justificación por aprobar', m2_paso: 'aprobar', m2_tiene: '40', m2_vence: MANANA, m2_puede: { 40: ['aprobar', 'devolver'] } });
      pon(b[0], { dueno: '2021', m2_estado: 'ajuste_segunda_firma', m2_texto: 'Ajuste: espera la segunda firma', m2_paso: 'firma', m2_tiene: '50', m2_vence: HOY, m2_puede: { 50: ['firmar', 'devolver'] }, m2_segunda: 'conto' });
      pon(b[1], { dueno: '2021', m2_paso: 'nivel', m2_nivel: 5, m2_tiene: '50', m2_vence: LUEGO, m2_puede: { 50: R3.concat(['tomar', 'devolver_plazo']) } });
      pon(b[2], { dueno: '2021', m2_estado: 'ajuste_segunda_firma', m2_texto: 'Ajuste: espera la segunda firma', m2_paso: 'firma', m2_tiene: '41', m2_vencio: true, m2_vence: MANANA, m2_puede: { 41: ['firmar', 'devolver'] }, m2_segunda: 'tope' });
      pon(b[3], { dueno: '2021', m2_estado: 'ajuste_firmado', m2_texto: 'Ajuste firmado: falta registrarlo en el SIC', m2_paso: 'registrar', m2_tiene: '40', m2_vence: LUEGO, m2_puede: { 40: ['ajustado_sic'] }, m2_segunda: 'no' });
      pon(b[4], { dueno: '2021', seguimiento: '40', m2_paso: 'dueno', m2_tiene: '2021', m2_vence: LUEGO, m2_puede: { 2021: R3 } });
      pon(b[5], { dueno: '2021', m2_paso: 'nivel', m2_nivel: 5, m2_tiene: '50', m2_marcado: true, m2_vence: AYER, m2_puede: { 50: ['devolver_plazo'] } });
      const s44 = servidor(JSON.stringify(d44), datos.revision.hora_ms + 12 * MIN);
      prueba('4.4: el cargador lo carga', s44.carga.ok === true, s44.carga.texto);
      // Una justificación que el cierre (de mentira) no dejó entrar hace un rato: ese caso va a «En comprobación».
      const rj4 = s44.pedir('mandoAccion', 't30', { caso: a[3].id, accion: 'justificar', datos: { causa: 'Avería, merma o vencido' } });
      prueba('4.4: la puerta de verdad deja pasar la justificación del 30', !!rj4 && rj4.ok === true, JSON.stringify(rj4));
      const hb4 = s44.gas.hojas.get('WMS_Mando_Buzon'), fi = hb4.v.findIndex((f) => rj4 && f.indexOf(rj4.id) >= 0);
      const p2 = (x) => String(x).padStart(2, '0'), ya = new Date();
      if (fi > 0) { hb4.v[fi][6] = 'rechazada'; hb4.v[fi][7] = 'El caso ya no está en ese paso.'; hb4.v[fi][8] = ya.getFullYear() + '-' + p2(ya.getMonth() + 1) + '-' + p2(ya.getDate()) + ' ' + p2(ya.getHours()) + ':' + p2(ya.getMinutes()); }
      const LEER = '(function () { return Array.prototype.map.call(document.querySelectorAll("#mando-cuerpo [data-grupo]"), function (s) { var h = s.querySelector("h3");' +
        ' return { id: s.getAttribute("data-grupo"), titulo: h ? h.innerText : "", filas: s.querySelectorAll("[data-gm=gcaso]").length, cuenta: (s.querySelector(".cuenta") || {}).className || "",' +
        ' texto: s.innerText, cols: Array.prototype.map.call(s.querySelectorAll("th"), function (t) { return t.innerText; }) }; }); })()';
      const grupos = async () => { const l = await edge.evaluar(LEER), o = {}; l.forEach((x) => { o[x.id] = x; }); o.ids = l.map((x) => x.id).join(','); return o; };
      const v4 = async () => { await espera(250); return mirar(); };
      const [p3, p4, p5, p6] = [PERSONAS[1], PERSONAS[2], PERSONAS[3], PERSONAS[4]];

      // Nivel 3: el Encargado del 203.
      desde = edge.consola.length;
      m = await abrir('n3_bandejas', paginaDe(s44, p3, { tapar }), 1440, 900);
      let G = await grupos();
      prueba('4.4: el nivel 3 ve sus grupos en orden: visto bueno, por resolver, salieron de sus manos, en comprobación', G.ids === 'vb,res,fuera,comp', G.ids);
      const iPor = m.texto.indexOf('Lo que espera por ti'), iBan = m.texto.indexOf('Tu bandeja');
      prueba('4.4: «Lo que espera por ti» va arriba de la bandeja de hoy, debajo del semáforo', iPor > m.texto.indexOf('Semáforo') && iPor < iBan, iPor + ' / ' + iBan);
      prueba('4.4: «Esperan tu visto bueno» dice si lleva segunda firma, sin el porqué ni el tope', !!G.vb && G.vb.filas === 2 && /Lleva segunda firma/.test(G.vb.texto) &&
        /Tu visto bueno basta/.test(G.vb.texto) && !/tope|contó/i.test(G.vb.texto), G.vb && G.vb.texto.substring(0, 300));
      prueba('4.4: «Por resolver» trae su caso que vence hoy, con el contador en rojo', !!G.res && G.res.filas === 1 && /rojo/.test(G.res.cuenta) && /Vence hoy/.test(G.res.texto), G.res && [G.res.filas, G.res.cuenta].join(' '));
      prueba('4.4: «Salieron de tus manos» dice quién lo tiene, solo para mirar', !!G.fuera && G.fuera.filas === 2 && /Solo mirar/.test(G.fuera.titulo) &&
        /Subió al usuario 40/.test(G.fuera.texto) && /La aprueba el usuario 40/.test(G.fuera.texto), G.fuera && G.fuera.texto.substring(0, 300));
      prueba('4.4: lo que no entró está en «En comprobación» y salió de «Por resolver»', !!G.comp && G.comp.filas === 1 && /No entró/.test(G.comp.texto) && /Justificar/.test(G.comp.texto), G.comp && G.comp.texto.substring(0, 200));
      prueba('4.4: la página del nivel 3 con sus grupos, sin un RD$ ni columna de monto', !DINERO.test(m.texto) && Object.keys(G).every((k) => k === 'ids' || G[k].cols.indexOf('Monto') < 0));
      // El visto bueno, desde su grupo: la confirmación dice que lleva segunda firma; al mandar, el caso pasa a «En comprobación».
      await clic('#mando-cuerpo [data-grupo="vb"] [data-gm="gcaso"]');
      m = await v4();
      prueba('4.4: tocar un caso del grupo abre su ventana con sus botones', m.ventana && m.botones.indexOf('Dar el visto bueno') >= 0 && m.botones.indexOf('Devolver') >= 0, m.botones.join(','));
      await clic('#gm-velo [data-gm="acc"][data-k="visto_bueno"]');
      m = await v4();
      prueba('4.4: la confirmación del visto bueno dice que lleva segunda firma', /¿Dar el visto bueno\? Lleva segunda firma: pasa al Encargado de Sucursal\./.test(m.ventanaTexto), m.ventanaTexto.substring(0, 300));
      await clic('#gm-velo [data-gm="paso"][data-k="mandar"]');
      await v4();
      await clic('#gm-velo .cerrar');
      await espera(300);
      G = await grupos();
      prueba('4.4: al cerrar la ventana, lo mandado pasa a «En comprobación» con «Enviado»', !!G.vb && G.vb.filas === 1 && !!G.comp && G.comp.filas === 2 && /Enviado/.test(G.comp.texto) && /Dar el visto bueno/.test(G.comp.texto),
        JSON.stringify([G.vb && G.vb.filas, G.comp && G.comp.filas]));
      await foto('m2_44_n3', 1440);
      await clic('#mando-cuerpo [data-gm="filtro"][data-k="tetoca"]');
      await espera(250);
      const filasBandeja = await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]").length');
      prueba('4.4: el filtro «Te toca» de la bandeja deja solo los casos con algo tuyo', filasBandeja === 4, String(filasBandeja));
      await clic('#mando-cuerpo [data-gm="tab"][data-k="recepcion"]');
      await espera(300);
      m = await mirar();
      prueba('4.4: «Recepción y conteos» queda como historia, con un enlace a la bandeja', /Historia de lo cerrado/.test(m.texto) && m.botones.indexOf('Ir a tu bandeja →') >= 0);
      await clic('#mando-cuerpo .linea [data-gm="tab"][data-k="portada"]');
      await espera(300);
      m = await mirar();
      prueba('4.4: y el enlace vuelve a la bandeja', /Lo que espera por ti/.test(m.texto));
      prueba('4.4: la consola de la página del nivel 3, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
      m = await abrir('n3_bandejas_390', paginaDe(s44, p3, { tapar }), 390, 844, true);
      prueba('4.4 a 390 px: los grupos no se desplazan de lado', m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
      await foto('m2_44_n3_390', 390, true);

      // Nivel 4: el Coordinador.
      desde = edge.consola.length;
      m = await abrir('n4_bandejas', paginaDe(s44, p4, { tapar }), 1440, 900);
      G = await grupos();
      prueba('4.4: el Coordinador ve, en orden, lo que le subió, el registro en el SIC, lo que aprueba y, para mirar, las firmas vencidas y su seguimiento', G.ids === 'sub,sic,apr,fv,seg', G.ids);
      prueba('4.4: cada grupo del Coordinador dice por qué le llegó', !!G.sub && /Venció con el usuario 30/.test(G.sub.texto) && !!G.apr && /La mandó el usuario 30/.test(G.apr.texto) &&
        !!G.fv && /Solo mirar/.test(G.fv.titulo) && /La tiene el usuario 41/.test(G.fv.texto) && !!G.seg && /Lo tiene el usuario 2021/.test(G.seg.texto));
      prueba('4.4: el Coordinador ve los montos en sus grupos', !!G.sic && G.sic.cols.indexOf('Monto') >= 0);
      await foto('m2_44_n4', 1440);
      prueba('4.4: la consola de la página del Coordinador, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

      // Nivel 5: la Sucursal del 202.
      desde = edge.consola.length;
      m = await abrir('n5_bandejas', paginaDe(s44, p5, { tapar }), 1440, 900);
      G = await grupos();
      prueba('4.4: la Sucursal ve primero lo que espera su firma y después lo que le subió', G.ids === 'fir,sub', G.ids);
      prueba('4.4: «Esperan tu firma» dice por qué le llegó, con su monto', !!G.fir && G.fir.filas === 1 && /El Enc\. de Almacén contó la línea/.test(G.fir.texto) && DINERO.test(G.fir.texto), G.fir && G.fir.texto.substring(0, 300));
      prueba('4.4: «Subieron por vencidos» trae también el marcado', !!G.sub && G.sub.filas === 2 && /Venció con el Coordinador/.test(G.sub.texto));
      await clic('#mando-cuerpo [data-gm="filtro"][data-k="firma"]');
      await espera(250);
      m = await mirar();
      const filasFirma = await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]").length');
      prueba('4.4: el filtro «Tu firma» deja solo la firma que de verdad le espera', filasFirma === 1 && /1 piden tu firma/.test(m.texto), String(filasFirma));
      await foto('m2_44_n5', 1440);
      prueba('4.4: la consola de la página de la Sucursal, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

      // La Directiva: la escalera y lo marcado, solo para mirar.
      desde = edge.consola.length;
      m = await abrir('n6_bandejas', paginaDe(s44, p6, { tapar }), 1440, 900);
      G = await grupos();
      prueba('4.4: la Directiva ve la escalera y lo que se venció arriba; nada «espera por ti»', G.ids === 'escalera,marc' && !/Lo que espera por ti/.test(m.texto), G.ids);
      prueba('4.4: lo marcado dice quién lo tiene', !!G.marc && G.marc.filas === 1 && /Lo tiene el usuario 50/.test(G.marc.texto) && /Solo mirar/.test(G.marc.titulo));
      prueba('4.4: la escalera cuenta los marcados', !!G.escalera && /1\s*marcados para la Directiva/.test(G.escalera.texto), G.escalera && G.escalera.texto.replace(/\s+/g, ' '));
      prueba('4.4: la decisión de política, solo para mirar: la registra el usuario 1', /Esperan una decisión de política\s*Solo mirar/.test(m.texto) && /la registra el usuario 1 en Repartir/.test(m.texto));
      await clic('#mando-cuerpo [data-grupo="marc"] [data-gm="gcaso"]');
      m = await v4();
      prueba('4.4: la Directiva abre el caso marcado y solo mira', m.ventana && /La Directiva solo mira\./.test(m.ventanaTexto) && !/Qué puedes hacer/.test(m.ventanaTexto));
      await clic('#gm-velo .cerrar');
      await foto('m2_44_n6', 1440);
      prueba('4.4: la consola de la página de la Directiva, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    }

    console.log('== La comparación con el conteo anterior (M2, bloque 4)');
    // El archivo de verdad sin la comparación que traiga, y siete casos del día a día del 203 con una de mentira: una por
    // cada conclusión (marca, cuadra, sin reflejo que cuadra, sin reflejo que no, nada), una sin conteo anterior y uno sin
    // comparación. El 30 y el 40 «pueden» en esos siete y en ningún otro: «Te toca» deja solo esos.
    const dc = JSON.parse(texto);
    dc.casos.forEach((c) => { delete c.m2_cmp; c.m2_puede = {}; });
    const c203 = dc.casos.filter((c) => c.edificio === '203' && !c.en_espera_de && !c.rezago);
    const elegidos = c203.filter((c) => c.regla === 'R12').concat(c203.filter((c) => c.regla !== 'R12')).slice(0, 7);
    const doc = (t, sub, q) => ({ texto: t, sub, q, anulada: false });
    const cmp = (o) => Object.assign({ v: 1, umb: 'fardos', anterior: { fecha: '2026-09-01', cantidad: 10, kardex: 10 }, actual: { fecha: '2026-12-01', cantidad: 8, kardex: 11 },
      entradas: 6, salidas: 5, que_entra: '1 compra', que_sale: '2 facturas', deberia: 11, dif_ventana: -3, sin_reflejo: 0, hoy_vs_sic: -3,
      docs: [doc('Compra 701', '05-oct · almacén 203', 6), doc('Ventas: 2 facturas', '01-oct al 20-nov', -5)], mas_docs: 0, marca: null }, o);
    const CMP = {
      marca: cmp({ actual: { fecha: '2026-12-01', cantidad: 5, kardex: 11 }, dif_ventana: -6, hoy_vs_sic: -6, marca: 0, mas_docs: 3 }),
      cuadra: cmp({ anterior: { fecha: '2026-09-01', cantidad: 10, kardex: 12 }, actual: { fecha: '2026-12-01', cantidad: 11, kardex: 13 }, dif_ventana: 0, sin_reflejo: -2, hoy_vs_sic: -2 }),
      reflejo: cmp({ anterior: { fecha: '2026-09-01', cantidad: 10, kardex: 14 }, actual: { fecha: '2026-12-01', cantidad: 15, kardex: 15 }, dif_ventana: 4, sin_reflejo: -4, hoy_vs_sic: 0 }),
      faltan: cmp({ anterior: { fecha: '2026-09-01', cantidad: 10, kardex: 14 }, actual: { fecha: '2026-12-01', cantidad: 12, kardex: 15 }, dif_ventana: 1, sin_reflejo: -4, hoy_vs_sic: -3 }),
      nada: cmp({}),
      sin: { v: 1, umb: 'cajas', actual: { fecha: '2026-12-02', cantidad: 4 }, sin_anterior: true },
      ninguna: null,
    };
    const CONCL = {
      marca: /«Compra 701» mueve casi lo mismo que la diferencia \(−6 fardos\): revisarlo antes de decidir\./,
      cuadra: /El tramo cuadra: lo que hoy falta o sobra ya venía del conteo anterior\./,
      reflejo: /El SIC nunca recogió el conteo del 1-sep: contaron 10 y el kárdex siguió en 14\. Esa parte \(−4\) no es de este tramo\. Contra el kárdex del 1-dic, cuadra\./,
      faltan: /El SIC nunca recogió el conteo del 1-sep: contaron 10 y el kárdex siguió en 14\. Esa parte \(−4\) no es de este tramo\. Contra el kárdex del 1-dic faltan 3 fardos y nada en el tramo lo explica\./,
      nada: /Nada en el tramo explica la diferencia\. Si no aparece, la causa la busca el Coordinador\./,
      sin: /Este producto no tiene un conteo anterior validado en esta sucursal: no hay con qué comparar\. Contaron 4 cajas el 2-dic\./,
    };
    const tipos = Object.keys(CMP);
    if (elegidos.length < 7) prueba('comparación: hay 7 casos del día a día en el 203 para probar', false, String(elegidos.length));
    else {
      elegidos.forEach((c, i) => { c.m2_puede = { 30: ['recontar', 'justificar', 'ajustar'], 40: ['recontar', 'justificar', 'ajustar'] }; if (CMP[tipos[i]]) c.m2_cmp = CMP[tipos[i]]; });
      const sc = servidor(JSON.stringify(dc), datos.revision.hora_ms + 12 * MIN);
      prueba('comparación: el cargador lo carga', sc.carga.ok === true, sc.carga.texto);
      const SECCION = '(function () { var s = document.querySelector("#gm-velo .cmp"); return s ? { texto: s.innerText, marca: Array.prototype.map.call(s.querySelectorAll(".doc.marca"), function (d) { return d.innerText; }),' +
        ' docs: s.querySelectorAll(".doc").length, cero: !!s.querySelector("tr.dif.cero"), filas: Array.prototype.map.call(s.querySelectorAll("tr"), function (t) { return t.cells[0].innerText; }) } : null; })()';
      // Abre, una por una, las filas que deja «Te toca» y dice qué comparación trae cada ventana (por su conclusión).
      const recorrer = async () => {
        await clic('#mando-cuerpo [data-gm="filtro"][data-k="tetoca"]');
        await espera(250);
        const n = await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]").length'), vistas = {};
        for (let i = 0; i < n; i++) {
          await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]")[' + i + '].click()');
          await espera(250);
          const v = await mirar(), sec = await edge.evaluar(SECCION);
          const k = sec ? (tipos.find((t) => CONCL[t] && CONCL[t].test(sec.texto)) || 'otra') : 'ninguna';
          vistas[k] = { fila: i, v, sec, veces: ((vistas[k] || {}).veces || 0) + 1 };
          await clic('#gm-velo .cerrar');
          await espera(100);
        }
        return { n, vistas };
      };
      const abrirFila = async (i) => { await edge.evaluar('document.querySelectorAll("#mando-cuerpo [data-gm=caso]")[' + i + '].click()'); await espera(250); return mirar(); };
      const [q3, q4] = [PERSONAS[1], PERSONAS[2]];

      // Nivel 3: el Encargado del 203.
      desde = edge.consola.length;
      m = await abrir('n3_cmp', paginaDe(sc, q3, { tapar }), 1440, 900);
      let R = await recorrer();
      prueba('comparación: «Te toca» deja los 7 casos de la prueba', R.n === 7, String(R.n));
      prueba('comparación: cada conclusión sale en su caso, una vez, y el caso sin comparación no trae la sección',
        tipos.every((t) => R.vistas[t] && R.vistas[t].veces === 1) && !R.vistas.otra, JSON.stringify(Object.keys(R.vistas).map((k) => k + ':' + R.vistas[k].veces)));
      const vm = R.vistas.marca;
      if (vm) {
        prueba('comparación: el título y «Leída del SIC en la revisión de las …»', /Comparación con el conteo anterior/.test(vm.sec.texto) &&
          /Leída del SIC en la revisión de las \d{1,2}:\d{2} [ap]\. m\./.test(vm.sec.texto), vm.sec.texto.substring(0, 120));
        prueba('comparación: la tabla, en su orden: anterior, entradas, salidas, debería, actual, diferencia', vm.sec.filas.length === 6 &&
          /^Conteo anterior validado · 1-sep$/.test(vm.sec.filas[0]) && vm.sec.filas[1] === '+ Entradas (1 compra)' && vm.sec.filas[2] === '− Salidas (2 facturas)' &&
          vm.sec.filas[3] === '= Debería haber' && /^Conteo actual · 1-dic$/.test(vm.sec.filas[4]) && vm.sec.filas[5] === 'Diferencia del tramo', JSON.stringify(vm.sec.filas));
        prueba('comparación: los números de la tabla (10, +6, −5, 11, 5, −6 fardos)', /Conteo anterior validado · 1-sep\s+10\s+\+ Entradas \(1 compra\)\s+\+6\s+− Salidas \(2 facturas\)\s+−5\s+= Debería haber\s+11\s+Conteo actual · 1-dic\s+5\s+Diferencia del tramo\s+−6 fardos/.test(vm.sec.texto),
          vm.sec.texto.replace(/\s+/g, ' ').substring(0, 300));
        prueba('comparación: el documento que mueve casi lo mismo, resaltado; los demás no', vm.sec.docs === 2 && vm.sec.marca.length === 1 && /Compra 701/.test(vm.sec.marca[0]), JSON.stringify(vm.sec.marca));
        prueba('comparación: «Y 3 documentos más en el kárdex de ese tramo.»', /Y 3 documentos más en el kárdex de ese tramo\./.test(vm.sec.texto));
        prueba('comparación: va debajo de los datos del caso y arriba de «Qué puedes hacer»', vm.v.ventanaTexto.indexOf('Se detectó') < vm.v.ventanaTexto.indexOf('Comparación con el conteo anterior') &&
          vm.v.ventanaTexto.indexOf('Comparación con el conteo anterior') < vm.v.ventanaTexto.indexOf('Qué puedes hacer'));
      }
      prueba('comparación: cuando cuadra, la diferencia del tramo sale en 0 y marcada como cero', !!R.vistas.cuadra && R.vistas.cuadra.sec.cero && /Diferencia del tramo\s+0 fardos/.test(R.vistas.cuadra.sec.texto));
      prueba('comparación: sin conteo anterior, solo la frase, sin tabla', !!R.vistas.sin && R.vistas.sin.sec.filas.length === 0 && R.vistas.sin.sec.docs === 0);
      prueba('comparación: ni un RD$ en ninguna ventana del nivel 3', Object.keys(R.vistas).every((k) => !DINERO.test(R.vistas[k].v.ventanaTexto)));
      if (vm) {
        await abrirFila(vm.fila);
        await foto('m2_cmp_ventana', 1440);
        await clic('#gm-velo .cerrar');
        await espera(100);
      }
      prueba('comparación: la consola de la página del nivel 3, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
      // A 390 px la ventana con la comparación no se sale.
      m = await abrir('n3_cmp_390', paginaDe(sc, q3, { tapar }), 390, 844, true);
      R = await recorrer();
      if (R.vistas.marca && R.vistas.faltan) {
        await clic('#mando-cuerpo [data-gm="filtro"][data-k="tetoca"]');
        await espera(250);
        m = await abrirFila(R.vistas.faltan.fila);
        prueba('comparación a 390 px: la ventana con la conclusión más larga no se desplaza de lado', m.ventana && m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
        await clic('#gm-velo .cerrar');
        await espera(100);
        m = await abrirFila(R.vistas.marca.fila);
        prueba('comparación a 390 px: la ventana con la tabla y los documentos tampoco', m.ventana && m.desborde <= 0 && !m.fuera.length, JSON.stringify([m.desborde, m.fuera]));
        await foto('m2_cmp_ventana_390', 390, true);
        await clic('#gm-velo .cerrar');
      } else prueba('comparación a 390 px: encuentra los casos', false, JSON.stringify(Object.keys(R.vistas)));

      // Nivel 4: el Coordinador la ve igual (no solo quien da el visto bueno o firma), y la sección no lleva montos.
      desde = edge.consola.length;
      m = await abrir('n4_cmp', paginaDe(sc, q4, { tapar }), 1440, 900);
      R = await recorrer();
      prueba('comparación: el Coordinador la ve en los mismos casos', R.n === 7 && tipos.every((t) => R.vistas[t] && R.vistas[t].veces === 1), JSON.stringify(Object.keys(R.vistas)));
      prueba('comparación: la del Coordinador tampoco lleva montos', !!R.vistas.marca && !DINERO.test(R.vistas.marca.sec.texto));
      prueba('comparación: la consola de la página del Coordinador, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
    }

    console.log('== El Admin: Repartir como antes; las otras cuatro, nuevas');
    const admin = PERSONAS[0];
    desde = edge.consola.length; m = await abrir('admin', paginaDe(s, admin, { tapar }), 1440, 900);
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
