// recorrido.js — El recorrido de las pantallas en esta PC, antes de subir nada al clon (30/11/2026).
//
// Abre el WMS de verdad (Index.html con todo lo suyo) en un Edge sin ventana, con el servidor de mentira de simulador.js,
// que exige la sesión igual que el de verdad: una función con puerta que llega sin el token de primero se rechaza y queda
// anotada. Recorre las pantallas de pantallas.js (las de las fotos del manual) y comprueba, en cada una:
//   · que ninguna función con puerta se llamó sin sesión,
//   · que a nadie se le pidió la clave otra vez,
//   · que la consola quedó sin errores,
//   · que en la pantalla está lo que debe estar (las marcas de la foto: si una lista no cargó, su marca no aparece).
// Y dos recorridos más, que son los que la persona hace a mano dentro del clon:
//   · la página recién cargada, sin nadie dentro, y la entrada por el formulario;
//   · la sesión que vence con la pantalla abierta: el acceso sale encima y, al entrar, la pantalla sigue donde estaba.
//
// Por qué existe: a la versión 130 del clon llegó un error que las pruebas de Node no vieron. «Recepción» pedía las
// sucursales al cargar la página, antes de que nadie entrara, y esa lista ya pedía sesión. Las pruebas de Node prueban
// cada función por separado; esto prueba la página entera, con lo que pide ella sola.
//
// Todo es inventado (personas, proveedores, cantidades). Aquí no se lee nada de producción.
//
//   node pruebas_wms/manual/recorrido.js            todo
//   node pruebas_wms/manual/recorrido.js tareas     solo esa pantalla (y los dos recorridos)
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { pagina, conPuerta, WMS } = require('./simulador');
const { abrirEdge, espera } = require('./edge');
const PANTALLAS = require('./pantallas');

const SALIDA = path.join(__dirname, 'salida');

let fallas = 0, hechas = 0;
function prueba(nombre, ok, detalle) {
  hechas++;
  if (!ok) { fallas++; console.log('  FALLA  ' + nombre + (detalle !== undefined && detalle !== '' ? '  →  ' + detalle : '')); } else console.log('  ok     ' + nombre);
}

// Las marcas de una foto que NO están en la pantalla (las mismas ayudas que capturas.js: q = los visibles, txt = el más interno con ese texto).
const FALTAN = (marcas) => `(function () {
  const visible = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const q = (s, raiz) => Array.prototype.slice.call((raiz || document).querySelectorAll(s)).filter(visible);
  const txt = (t, raiz) => { let mejor = null; q('*', raiz).forEach((e) => { if (e.textContent.indexOf(t) >= 0 && (!mejor || mejor.contains(e))) mejor = e; }); return mejor; };
  return ${JSON.stringify(marcas.map((m) => m[0]))}.map(function (expr, i) {
    let e = null;
    try { e = eval(expr); } catch (err) { return (i + 1) + ' (' + String(err).slice(0, 70) + ')'; }
    return e ? '' : String(i + 1);
  }).filter(Boolean);
})()`;

const ACCESO = "({ abierto: !document.getElementById('modalLogin').classList.contains('hidden'), titulo: (document.getElementById('loginTitulo') || {}).innerText || '' })";
const ESTADO = '({ sinSesion: (window.__sinSesion || []).slice(), acceso: ' + ACCESO + ' })';
const pausa = (ms) => ' await new Promise(function (r) { setTimeout(r, ' + ms + '); });';

(async function () {
  fs.mkdirSync(SALIDA, { recursive: true });
  const pedidas = process.argv.slice(2);
  const lista = PANTALLAS.filter((p) => !pedidas.length || pedidas.includes(p.id));
  if (!lista.length) throw new Error('no hay ninguna pantalla con ese nombre: ' + pedidas.join(', '));
  const puertas = conPuerta(WMS);
  console.log('Funciones con puerta (piden sesión por el envoltorio): ' + puertas.length + '.');
  prueba('el servidor de mentira conoce las funciones con puerta', puertas.length > 0 && puertas.indexOf('getSucursalesVirtuales') >= 0, puertas.length);

  const edge = await abrirEdge();
  const abrir = async (nombre, html, ancho, alto) => {
    const archivo = path.join(SALIDA, 'recorrido_' + nombre + '.html');
    fs.writeFileSync(archivo, html);
    await edge.llamar('Emulation.setDeviceMetricsOverride', { width: ancho || 1280, height: alto || 800, deviceScaleFactor: 1, mobile: false });
    await edge.abrir(pathToFileURL(archivo).href);
    await espera(400);
  };
  // Lo que la página dejó en la consola. El servidor de mentira anota lo que no conoce (contesta vacío): eso no es un error
  // de la página, y va aparte. El aviso del usuario sin almacenes es del WMS y es correcto.
  const consola = (desde) => edge.consola.slice(desde).filter((x) => x.indexOf('servidor de mentira: no conozco') < 0 && x.indexOf('[WMS] Usuario') < 0);
  const corto = (l) => l.slice(0, 3).map((x) => String(x).replace(/\s+/g, ' ').slice(0, 150)).join(' | ');

  try {
    console.log('== Cada pantalla, con su usuario dentro');
    for (const p of lista) {
      const desde = edge.consola.length;
      await abrir(p.id, pagina(p), p.ancho, p.alto);
      const e = await edge.evaluar(ESTADO), faltan = await edge.evaluar(FALTAN(p.marcas)), c = consola(desde);
      prueba(p.id + ': ninguna función con puerta llegó sin sesión', e.sinSesion.length === 0, e.sinSesion.join(', '));
      if (p.sinEntrar) prueba(p.id + ': nadie ha entrado y el acceso dice «Iniciar sesión»', e.acceso.abierto && e.acceso.titulo === 'Iniciar sesión', JSON.stringify(e.acceso));
      else prueba(p.id + ': a nadie se le pide la clave otra vez', !e.acceso.abierto && e.acceso.titulo === 'Iniciar sesión', JSON.stringify(e.acceso));
      prueba(p.id + ': la consola, sin errores', c.length === 0, c.length + ' → ' + corto(c));
      prueba(p.id + ': la pantalla trae lo suyo (' + p.marcas.length + ' marcas)', faltan.length === 0, 'faltan las marcas ' + faltan.join(', '));
    }

    const T = PANTALLAS.find((p) => p.id === 'tareas');
    const TAREAS = T.respuestas.obtenerMisConteos;
    const USUARIO = Object.assign({ email: '', verMoneda: false, verIA: false, token: 'sesion-de-mentira' }, T.usuario);
    const SUCURSALES = [{ id: '102', nombre: 'ALMACEN DE PRUEBA 102' }, { id: '202', nombre: 'SUCURSAL DE PRUEBA 202' }];
    const ESCRIBIR_CLAVE = " document.getElementById('pass').value = 'clave-de-prueba'; document.getElementById('loginBtn').click();";

    console.log('== La página recién cargada, y la entrada por el formulario');
    {
      const desde = edge.consola.length;
      await abrir('entrada', pagina({ usuario: T.usuario, sinEntrar: true, respuestas: { obtenerMisConteos: TAREAS, getSucursalesVirtuales: SUCURSALES }, reposo: 500,
        arranque: "window.__antes = { sinSesion: window.__sinSesion.slice(), acceso: " + ACCESO + ", sucursales: cacheSucursales.length, usuario: currentUser ? String(currentUser.id) : '' };" +
          " document.getElementById('user').value = " + JSON.stringify(USUARIO.id) + ";" + ESCRIBIR_CLAVE + pausa(700) },
        { extra: 'RESPUESTAS.verificarCredenciales = function (u, c) { window.__entro = String(u); return { success: true, user: ' + JSON.stringify(USUARIO) + ' }; };' }));
      const r = await edge.evaluar("({ antes: window.__antes, entro: window.__entro || '', sinSesion: window.__sinSesion.slice(), acceso: " + ACCESO + ", usuario: currentUser ? String(currentUser.id) : ''," +
        " sucursales: cacheSucursales.length, tareas: document.querySelectorAll('#col-ciclicos > div').length, vista: !document.getElementById('view-conteo').classList.contains('hidden-view') })");
      const c = consola(desde);
      prueba('recién cargada: no hay nadie dentro y ninguna función con puerta se llamó', !!r.antes && r.antes.usuario === '' && r.antes.sinSesion.length === 0, JSON.stringify(r.antes && [r.antes.usuario, r.antes.sinSesion]));
      prueba('recién cargada: el acceso dice «Iniciar sesión», no «Tu sesión venció»', !!r.antes && r.antes.acceso.abierto && r.antes.acceso.titulo === 'Iniciar sesión', JSON.stringify(r.antes && r.antes.acceso));
      prueba('al entrar por el formulario queda dentro (no la trata como «otra persona»)', r.entro === USUARIO.id && r.usuario === USUARIO.id && !r.acceso.abierto, JSON.stringify([r.entro, r.usuario, r.acceso]));
      prueba('al entrar se cargan las sucursales de «Recepción», que antes de entrar no estaban', !!r.antes && r.antes.sucursales === 0 && r.sucursales === SUCURSALES.length, JSON.stringify([r.antes && r.antes.sucursales, r.sucursales]));
      prueba('cae en «Mis tareas» con su lista', r.vista && r.tareas > 0, JSON.stringify([r.vista, r.tareas]));
      prueba('y en todo eso ninguna función con puerta llegó sin sesión, con la consola limpia', r.sinSesion.length === 0 && c.length === 0, r.sinSesion.join(', ') + ' ' + corto(c));
    }

    console.log('== La sesión vence con la pantalla abierta');
    {
      const desde = edge.consola.length;
      const mirar = "{ acceso: " + ACCESO + ", campo: document.getElementById('user').value, fijo: document.getElementById('user').readOnly, otro: !document.getElementById('loginOtro').classList.contains('hidden')," +
        " vista: !document.getElementById('view-conteo').classList.contains('hidden-view')," +
        " tareas: document.querySelectorAll('#col-ciclicos > div').length, pedidas: window.__tareasPedidas || 0, sinSesion: window.__sinSesion.slice(), token: currentUser ? currentUser.token : '' }";
      await abrir('vencida', pagina({ usuario: T.usuario, respuestas: {}, reposo: 500,
        arranque: T.arranque + ' window.__antes = ' + mirar + ';' +
          " window.__sesionViva = 'sesion-nueva';" +        // la sesión muere en el servidor, sin avisarle a la pantalla
          ' cargarMisTareas();' + pausa(400) +              // la persona vuelve a pedir su lista
          ' window.__vencida = ' + mirar + ';' + ESCRIBIR_CLAVE + pausa(700) },
        { extra: 'RESPUESTAS.obtenerMisConteos = function (tok) { window.__tareasPedidas = (window.__tareasPedidas || 0) + 1; return ' + JSON.stringify(TAREAS) + '; };\n' +
                 'RESPUESTAS.verificarCredenciales = function (u, c) { window.__entro = String(u); return { success: true, user: ' + JSON.stringify(Object.assign({}, USUARIO, { token: 'sesion-nueva' })) + ' }; };' }));
      const r = await edge.evaluar("({ antes: window.__antes, vencida: window.__vencida, entro: window.__entro || '', despues: " + mirar + ", guardado: (function () { try { return sessionStorage.getItem('wms_sesion'); } catch (e) { return 'sin almacenamiento'; } })() })");
      const c = consola(desde), a = r.antes || {}, v = r.vencida || {}, d = r.despues || {};
      prueba('antes de vencer: «Mis tareas» con su lista y nada rechazado', a.vista && a.tareas > 0 && a.sinSesion.length === 0 && !a.acceso.abierto, JSON.stringify([a.vista, a.tareas, a.sinSesion]));
      prueba('vence la sesión: el servidor rechaza la llamada, una sola vez', !!v.sinSesion && v.sinSesion.join(',') === 'obtenerMisConteos' && v.pedidas === a.pedidas, JSON.stringify([v.sinSesion, v.pedidas, a.pedidas]));
      prueba('sale el acceso con el título «Tu sesión venció», el usuario ya puesto y FIJO, y el enlace «No soy esa persona»', !!v.acceso && v.acceso.abierto && v.acceso.titulo === 'Tu sesión venció' && v.campo === USUARIO.id &&
        v.fijo === true && v.otro === true, JSON.stringify([v.acceso, v.campo, v.fijo, v.otro]));
      prueba('la pantalla de atrás sigue en «Mis tareas»: no se fue al inicio', v.vista === true, v.vista);
      prueba('al escribir la clave entra la misma persona y el acceso se cierra: título de siempre, usuario sin fijar, enlace escondido', r.entro === USUARIO.id && !!d.acceso && !d.acceso.abierto && d.acceso.titulo === 'Iniciar sesión' &&
        d.fijo === false && d.otro === false, JSON.stringify([r.entro, d.acceso, d.fijo, d.otro]));
      prueba('la llamada se repite sola con la sesión nueva, y la lista vuelve a salir', d.pedidas === a.pedidas + 1 && d.tareas > 0 && d.vista === true && d.sinSesion.length === 1, JSON.stringify([a.pedidas, d.pedidas, d.tareas, d.sinSesion]));
      prueba('la sesión nueva queda en la pantalla y guardada en la pestaña', d.token === 'sesion-nueva' && r.guardado === 'sesion-nueva', JSON.stringify([d.token === 'sesion-nueva', r.guardado === 'sesion-nueva']));
      prueba('y la consola quedó sin errores', c.length === 0, c.length + ' → ' + corto(c));
    }

    // «No soy esa persona: entrar con otro usuario». Aquí no hay adónde recargar (la dirección del WMS la da el servidor de
    // verdad): la pantalla se limpia en su sitio. La recarga de la página entera solo se puede ver dentro del clon.
    console.log('== La sesión vence y quien llega es otra persona');
    {
      const desde = edge.consola.length;
      const OTRA = { id: '21', name: 'Persona De Compras', almacenes: ['101'], rol: 'COMPRAS', vistas: ['logistica'], email: '', verMoneda: true, verIA: false, token: 'sesion-de-otra' };
      const mirar = "{ acceso: " + ACCESO + ", campo: document.getElementById('user').value, fijo: document.getElementById('user').readOnly, otro: !document.getElementById('loginOtro').classList.contains('hidden')," +
        " quien: currentUser ? String(currentUser.id) : '', menu: !document.getElementById('sidebar').classList.contains('hidden'), tareasVista: !document.getElementById('view-conteo').classList.contains('hidden-view')," +
        " columna: (document.getElementById('col-ciclicos') || {}).innerText || '', pedidas: window.__tareasPedidas || 0, logistica: window.__logistica || 0, guardado: (function () { try { return sessionStorage.getItem('wms_sesion'); } catch (e) { return 'sin almacenamiento'; } })() }";
      await abrir('otra_persona', pagina({ usuario: T.usuario, respuestas: {}, reposo: 500,
        arranque: T.arranque + " window.__sesionViva = 'sesion-de-otra'; cargarMisTareas();" + pausa(400) + ' window.__vencida = ' + mirar + ';' +
          " window.__navega = document.getElementById('loginOtroEnlace').onclick();" + pausa(200) + ' window.__limpia = ' + mirar + ';' +     // «No soy esa persona»
          " document.getElementById('user').value = '21';" + ESCRIBIR_CLAVE + pausa(700) },
        { extra: 'RESPUESTAS.obtenerMisConteos = function (tok) { window.__tareasPedidas = (window.__tareasPedidas || 0) + 1; return ' + JSON.stringify(TAREAS) + '; };\n' +
                 'RESPUESTAS.getRecepcionesPendientesLogistica = function (tok) { window.__logistica = (window.__logistica || 0) + 1; return []; };\n' +
                 'RESPUESTAS.verificarCredenciales = function (u, c) { window.__entro = String(u); return { success: true, user: ' + JSON.stringify(OTRA) + ' }; };' }));
      const r = await edge.evaluar("({ vencida: window.__vencida, navega: window.__navega, limpia: window.__limpia, entro: window.__entro || '', fin: " + mirar + " })");
      const c = consola(desde).filter((x) => x.indexOf('Error cargando tareas') < 0), v = r.vencida || {}, l = r.limpia || {}, f = r.fin || {};
      prueba('con la sesión vencida, el acceso sale con el usuario de antes, fijo', !!v.acceso && v.acceso.abierto && v.campo === USUARIO.id && v.fijo === true && v.otro === true, JSON.stringify([v.acceso, v.campo, v.fijo]));
      prueba('«No soy esa persona» limpia la pantalla: nadie dentro, sin menú, el acceso de siempre con el usuario en blanco y sin fijar', r.navega === false && l.quien === '' && l.menu === false && l.tareasVista === false &&
        !!l.acceso && l.acceso.abierto && l.acceso.titulo === 'Iniciar sesión' && l.campo === '' && l.fijo === false && l.otro === false && !l.guardado, JSON.stringify([r.navega, l.quien, l.menu, l.acceso, l.campo, l.fijo, l.guardado]));
      prueba('lo que estaba a medias no se repite: la lista de la persona anterior no se volvió a pedir', l.pedidas === v.pedidas && f.pedidas === v.pedidas, JSON.stringify([v.pedidas, l.pedidas, f.pedidas]));
      prueba('la otra persona entra de cero, con lo suyo (Logística), y no ve «Mis tareas» de la anterior', r.entro === '21' && f.quien === '21' && !f.acceso.abierto && f.tareasVista === false && f.logistica >= 1 && f.guardado === 'sesion-de-otra',
        JSON.stringify([r.entro, f.quien, f.acceso, f.tareasVista, f.logistica, f.guardado]));
      prueba('y la consola quedó sin errores (salvo el aviso de la lista que se soltó)', c.length === 0, c.length + ' → ' + corto(c));
    }

    // El conteo es la pantalla que más se usa y la que más escribe (paso C6): guardar un renglón, agregar un producto que
    // no estaba en la lista, y que la sesión venza a mitad de un conteo sin que se pierda lo digitado.
    console.log('== El conteo: guardar un renglón, agregar un producto y la sesión que vence a mitad');
    {
      const C = PANTALLAS.find((p) => p.id === 'conteo');
      const CONTEO_ID = 'CIC-20261019-0830-101';
      const desde = edge.consola.length;
      const cambiar = (detalle, valor) => " (function () { var m = document.querySelector('.master-input[data-id=\"" + detalle + "\"]'); m.value = '" + valor + "'; m.dispatchEvent(new Event('change', { bubbles: true })); })();";
      const mirar = "{ acceso: " + ACCESO + ", guardados: (window.__guardados || []).slice(), sinSesion: window.__sinSesion.slice(), detalles: window.__detalles || 0, extra: window.__extra || null," +
        " vista: !document.getElementById('view-ejecucion').classList.contains('hidden-view'), d5: (document.querySelector('.master-input[data-id=\"d5\"]') || {}).value || '', token: currentUser ? currentUser.token : '' }";
      await abrir('conteo_guardar', pagina({ usuario: C.usuario, respuestas: C.respuestas, reposo: 500,
        arranque: C.arranque +
          cambiar('d4', 7) + pausa(300) + ' window.__paso1 = ' + mirar + ';' +                              // 1. un renglón
          " abrirModalExtraEjecucion(); document.getElementById('inputSearchEjecucion').value = 'TAPAS'; filtrarExtraEjecucion();" + pausa(300) +
          " var b = document.getElementById('btn-add-1631'); if (b) b.click();" + pausa(400) +              // 2. un producto que no estaba
          " window.__paso2 = " + mirar + "; window.__boton = b ? b.textContent.trim() : '(no salió el botón)'; cerrarModalExtra();" +
          " window.__sesionViva = 'sesion-nueva';" + cambiar('d5', 4) + pausa(400) +                        // 3. la sesión vence y la persona sigue contando
          ' window.__paso3 = ' + mirar + ';' + ESCRIBIR_CLAVE + pausa(700) },
        { extra: 'const DETALLE = RESPUESTAS.obtenerDetalleConteo;\n' +
                 'RESPUESTAS.obtenerDetalleConteo = function (tok, id) { window.__detalles = (window.__detalles || 0) + 1; return DETALLE; };\n' +
                 'RESPUESTAS.guardarAvanceConteo = function (tok, id, ups) { window.__guardados = (window.__guardados || []).concat([{ id: id, ups: ups }]); return { success: true, ms: { sesion: 1, trabajo: 2 } }; };\n' +
                 'RESPUESTAS.buscarProductosAvanzado = function (tok, f) { return [{ articuloId: "1631", descripcion: "TAPAS #16 10X100 PF - CAJAS", umb: "CAJAS" }]; };\n' +
                 'RESPUESTAS.agregarProductoExtraConteo = function (tok, id, prod) { window.__extra = { id: id, articulo: prod && prod.articuloId }; return { success: true, msg: "Producto agregado." }; };\n' +
                 'RESPUESTAS.verificarCredenciales = function (u, c) { return { success: true, user: ' + JSON.stringify(Object.assign({}, USUARIO, { token: 'sesion-nueva' })) + ' }; };' }));
      const r = await edge.evaluar("({ p1: window.__paso1, p2: window.__paso2, boton: window.__boton, p3: window.__paso3, fin: " + mirar + " })");
      const c = consola(desde), p1 = r.p1 || {}, p2 = r.p2 || {}, p3 = r.p3 || {}, fin = r.fin || {};
      const renglon = (g, detalle, n) => !!g && g.id === CONTEO_ID && g.ups.length === 1 && g.ups[0].detalleId === detalle && g.ups[0].cantidad === n && g.ups[0].total === n;
      prueba('al cambiar una cantidad, el renglón se guarda con la sesión', (p1.guardados || []).length === 1 && renglon(p1.guardados[0], 'd4', 7) && p1.sinSesion.length === 0, JSON.stringify([p1.guardados, p1.sinSesion]));
      prueba('agregar un producto pasa por el envoltorio, el botón dice «Agregado» y la tabla se recarga', !!p2.extra && p2.extra.id === CONTEO_ID && p2.extra.articulo === '1631' && /Agregado/.test(r.boton) && p2.detalles === p1.detalles + 1 && p2.sinSesion.length === 0,
        JSON.stringify([p2.extra, r.boton, p1.detalles, p2.detalles, p2.sinSesion]));
      prueba('la sesión vence a mitad del conteo: sale el acceso encima, la pantalla sigue en el conteo y lo digitado sigue ahí', !!p3.acceso && p3.acceso.abierto && p3.acceso.titulo === 'Tu sesión venció' && p3.vista === true && p3.d5 === '4' &&
        (p3.guardados || []).length === 1 && p3.sinSesion.join(',') === 'guardarAvanceConteo', JSON.stringify([p3.acceso, p3.vista, p3.d5, (p3.guardados || []).length, p3.sinSesion]));
      prueba('al entrar, el renglón pendiente se guarda solo, con la sesión nueva', (fin.guardados || []).length === 2 && renglon(fin.guardados[1], 'd5', 4) && fin.token === 'sesion-nueva' && fin.sinSesion.length === 1, JSON.stringify([fin.guardados, fin.sinSesion]));
      prueba('y la persona sigue en su conteo, sin pasar por el inicio y con la consola limpia', !!fin.acceso && !fin.acceso.abierto && fin.vista === true && fin.d5 === '4' && c.length === 0, JSON.stringify([fin.acceso, fin.vista, fin.d5]) + ' ' + corto(c));
    }

    // El texto que mide cuánto tarda guardar un renglón (el que se pega en la consola dentro del clon) se prueba aquí antes
    // de dárselo a nadie: sale de la hoja de prueba del paso C6, tal cual.
    console.log('== El texto que mide el guardado (hoja de prueba del paso C6)');
    {
      const hoja = fs.readFileSync(path.join(__dirname, '..', '..', 'planificacion', 'fase-0', 'tanda-2-c6-prueba-en-el-clon.md'), 'utf8');
      const MEDIR = Array.from(hoja.matchAll(/```js\r?\n([\s\S]*?)```/g), (m) => m[1]).find((b) => b.indexOf('ida y vuelta') >= 0);
      prueba('la hoja de prueba trae el texto que mide', !!MEDIR && MEDIR.indexOf("runGoogleScript('guardarAvanceConteo'") >= 0);
      const C = PANTALLAS.find((p) => p.id === 'conteo');
      const atrapar = "window.__salida = []; console.log = function (t) { window.__salida.push(String(t)); }; true";
      const leer = "({ salida: window.__salida.join('\\n'), guardados: (window.__guardados || []).slice(), sinSesion: window.__sinSesion.slice() })";
      const desde = edge.consola.length;
      await abrir('conteo_medir', pagina({ usuario: C.usuario, respuestas: C.respuestas, arranque: C.arranque, reposo: 500 },
        { extra: 'RESPUESTAS.guardarAvanceConteo = function (tok, id, ups) { window.__guardados = (window.__guardados || []).concat([{ id: id, ups: ups }]); return { success: true, ms: { sesion: 11, trabajo: 222, pasos: { cache: 1, abrir: 2, renglones: 200 } } }; };' }));
      await edge.evaluar(atrapar);
      await edge.evaluar(MEDIR);
      await espera(400);              // el último guardado (dejar el renglón como estaba) no lo espera el texto
      const m = await edge.evaluar(leer), lineas = m.salida.split('\n');
      prueba('con un conteo abierto: cinco medidas con lo que tardó cada parte y sus pasos, y el FIN', lineas.length === 11 &&
        [0, 1, 2, 3, 4].every((i) => new RegExp('^guardar ' + (i + 1) + ': ida y vuelta \\d+ ms · en el servidor: sesión 11 ms \\+ guardar 222 ms$').test(lineas[2 * i]) && lineas[2 * i + 1] === '   pasos (ms): cache 1 · abrir 2 · renglones 200') &&
        /^FIN · el renglón quedó como estaba en pantalla · /.test(lineas[10]), m.salida.slice(0, 300));
      prueba('guarda cinco veces el primer renglón y al final lo deja como estaba en pantalla', m.guardados.length === 6 && m.guardados.slice(0, 5).every((g, i) => g.ups[0].detalleId === 'd1' && g.ups[0].cantidad === i + 1 && g.ups[0].total === i + 1) &&
        m.guardados[5].ups[0].detalleId === 'd1' && m.guardados[5].ups[0].cantidad === 12 && m.guardados[5].ups[0].total === 12 && m.sinSesion.length === 0, JSON.stringify(m.guardados.map((g) => g.ups[0])));
      // Pegado donde no hay un conteo abierto, no guarda nada y dice qué hacer.
      const T2 = PANTALLAS.find((p) => p.id === 'tareas');
      await abrir('medir_sin_conteo', pagina(T2));
      await edge.evaluar(atrapar);
      await edge.evaluar(MEDIR);
      const s = await edge.evaluar(leer);
      prueba('sin un conteo abierto no guarda nada y lo dice', /^AQUÍ NO\. Abre primero un conteo/.test(s.salida) && s.guardados.length === 0, s.salida.slice(0, 120));
      prueba('y la consola quedó sin errores', consola(desde).length === 0, corto(consola(desde)));
    }
  } finally {
    const desconocidas = [...new Set(edge.consola.filter((x) => x.indexOf('servidor de mentira: no conozco') >= 0).map((x) => x.split('no conozco ')[1]))];
    if (desconocidas.length) console.log('(el servidor de mentira contestó vacío a: ' + desconocidas.join(', ') + ')');
    await edge.cerrar();
  }
  console.log(hechas + ' comprobaciones · ' + (fallas ? fallas + ' FALLAN' : 'todas bien'));
  if (fallas) process.exit(1);
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
