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

    // Bloque E (30/11/2026): el autoguardado avisa si falla. Reintenta solo; si no puede, el renglón queda marcado «Sin
    // guardar», no se deja finalizar así, y al tocar el aviso se intenta otra vez.
    console.log('== El autoguardado que falla: reintenta solo y, si no puede, marca el renglón');
    {
      const C = PANTALLAS.find((p) => p.id === 'conteo');
      const desde = edge.consola.length;
      const cambiar = (detalle, valor) => " (function () { var m = document.querySelector('.master-input[data-id=\"" + detalle + "\"]'); m.value = '" + valor + "'; m.dispatchEvent(new Event('change', { bubbles: true })); })();";
      const mirar = (detalle) => "(function () { var m = document.querySelector('.master-input[data-id=\"" + detalle + "\"]'), a = m.parentElement.querySelector('.guardado-aviso'), g = guardados['" + detalle + "'] || {};" +
        " return { llamadas: window.__guardados.length, valores: window.__guardados.map(function (x) { return x.ups[0].detalleId + '=' + x.ups[0].cantidad; }), aviso: a ? a.textContent : '', titulo: a ? a.title : ''," +
        " rojo: m.classList.contains('ring-red-500'), ambar: m.classList.contains('ring-amber-400'), estado: g.estado || '', finalizar: window.__finalizar || 0 }; })()";
      await abrir('conteo_falla', pagina({ usuario: C.usuario, respuestas: C.respuestas, reposo: 300,
        arranque: C.arranque + ' GUARDADO_ESPERAS.splice(0, 3, 60, 60, 60); window.__guardados = [];' +
          " window.__modo = 'dos';" + cambiar('d4', 7) + pausa(120) + ' window.__a1 = ' + mirar('d4') + ';' + pausa(500) + ' window.__a2 = ' + mirar('d4') + ';' +   // 1. falla dos veces y a la tercera pasa
          " window.__guardados = []; window.__modo = 'siempre';" + cambiar('d5', 4) + pausa(700) + ' window.__b1 = ' + mirar('d5') + ';' +                           // 2. no pasa nunca
          ' await finalizarTarea(); window.__b2 = ' + mirar('d5') + ';' +                                                                                          //    y así no se finaliza
          " window.__modo = 'bien'; document.querySelector('.master-input[data-id=\"d5\"]').parentElement.querySelector('.guardado-aviso').click();" + pausa(300) +
          ' window.__b3 = ' + mirar('d5') + ';' +                                                                                                                  //    al tocar el aviso, se guarda
          " window.__guardados = []; window.__modo = 'cerrado';" + cambiar('d4', 8) + pausa(400) + ' window.__c1 = ' + mirar('d4') + ';' +                          // 3. el conteo está cerrado: no se insiste
          " window.__guardados = []; window.__modo = 'cae';" + cambiar('d5', 5) + pausa(700) + ' window.__d1 = ' + mirar('d5') + ';' +                              // 4. se cae la red: se insiste
          " window.__guardados = []; window.__modo = 'bien';" + cambiar('d5', 1) + cambiar('d5', 2) + cambiar('d5', 3) + pausa(400) + ' window.__e1 = ' + mirar('d5') + ';' },   // 5. tres cambios seguidos
        { extra: 'const OCUPADO = { success: false, ocupado: true, msg: "Otra persona está guardando. Intenta de nuevo." };\n' +
                 'RESPUESTAS.guardarAvanceConteo = function (tok, id, ups) {\n' +
                 '  window.__guardados = (window.__guardados || []).concat([{ id: id, ups: ups }]);\n' +
                 '  const m = window.__modo, n = window.__guardados.length;\n' +
                 '  if (m === "siempre" || (m === "dos" && n <= 2)) return OCUPADO;\n' +
                 '  if (m === "cerrado") return { success: false, cerrado: true, msg: "Tarea cerrada. No se pueden guardar cambios." };\n' +
                 '  if (m === "cae") throw new Error("se cayó la red");\n' +
                 '  return { success: true, cambios: 1 };\n' +
                 '};\n' +
                 'RESPUESTAS.guardarYFinalizar = function () { window.__finalizar = (window.__finalizar || 0) + 1; return { success: true, status: "OK", msg: "Conteo Finalizado" }; };' }));
      const r = await edge.evaluar('({ a1: window.__a1, a2: window.__a2, b1: window.__b1, b2: window.__b2, b3: window.__b3, c1: window.__c1, d1: window.__d1, e1: window.__e1 })');
      const c = consola(desde), a1 = r.a1 || {}, a2 = r.a2 || {}, b1 = r.b1 || {}, b2 = r.b2 || {}, b3 = r.b3 || {}, c1 = r.c1 || {}, d1 = r.d1 || {}, e1 = r.e1 || {};
      const aviso = c.filter((x) => x.indexOf('alert: ') >= 0), otros = c.filter((x) => x.indexOf('alert: ') < 0);
      prueba('un guardado que falla se reintenta solo: mientras tanto el renglón va en ámbar («Guardando otra vez…»)', a1.ambar === true && /Guardando otra vez/.test(a1.aviso) && a1.estado === 'reintentando', JSON.stringify(a1));
      prueba('a la tercera pasa: tres llamadas con el mismo valor y el renglón queda sin marca', a2.llamadas === 3 && a2.valores.join(',') === 'd4=7,d4=7,d4=7' && a2.aviso === '' && !a2.rojo && !a2.ambar && a2.estado === 'guardado', JSON.stringify(a2));
      prueba('si no puede (cuatro intentos), el renglón queda en rojo con «Sin guardar · tocar para reintentar» y el porqué', b1.llamadas === 4 && b1.rojo === true && /^Sin guardar · tocar para reintentar$/.test(b1.aviso) &&
        /Otra persona está guardando/.test(b1.titulo) && b1.estado === 'sin-guardar', JSON.stringify(b1));
      prueba('con un renglón sin guardar no se finaliza: lo dice y no llama al servidor', b2.finalizar === 0 && aviso.length === 1 && /Hay 1 renglón sin guardar/.test(aviso[0]), JSON.stringify([b2.finalizar, aviso]));
      prueba('al tocar el aviso se intenta otra vez, y si pasa la marca se va', b3.llamadas === 5 && b3.aviso === '' && !b3.rojo && b3.estado === 'guardado', JSON.stringify(b3));
      prueba('si el conteo está cerrado no se insiste: una sola llamada y el renglón marcado con ese motivo', c1.llamadas === 1 && c1.rojo === true && /Tarea cerrada/.test(c1.titulo), JSON.stringify(c1));
      prueba('si se cae la red se insiste igual (cuatro intentos) y queda marcado', d1.llamadas === 4 && d1.rojo === true && /se cayó la red/.test(d1.titulo), JSON.stringify(d1));
      prueba('tres cambios seguidos en el mismo renglón: sale el primero y, al volver, el último (nunca dos a la vez)', e1.llamadas === 2 && e1.valores.join(',') === 'd5=1,d5=3' && e1.estado === 'guardado' && !e1.rojo, JSON.stringify(e1));
      prueba('y la consola quedó sin errores (salvo el aviso de finalizar)', otros.length === 0, corto(otros));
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

    // Las diferencias de un conteo (decisión de la dirección del 01/12/2026): a quien no ve montos el servidor no le manda
    // el costo ni el impacto, y la tabla va sin esas dos columnas y sin el total. A quien sí, como siempre.
    console.log('== Las diferencias de un conteo, con y sin montos');
    {
      const desde = edge.consola.length;
      const C = PANTALLAS.find((p) => p.id === 'conteo');
      const DIF = [{ articuloId: 'A2', descripcion: 'PRODUCTO DOS', umb: 'CAJAS', teorico: 4, fisico: 5, diferencia: 1, tieneDiferencia: true, costoUnitario: 300, impactoFinanciero: 300 },
        { articuloId: 'A1', descripcion: 'PRODUCTO UNO', umb: 'CAJAS', teorico: 10, fisico: 8, diferencia: -2, tieneDiferencia: true, costoUnitario: 25, impactoFinanciero: -50 }];
      const SIN = DIF.map((i) => { const x = Object.assign({}, i); delete x.costoUnitario; delete x.impactoFinanciero; return x; });
      const mirar = "(function () { var t = document.getElementById('table-diff-report'), total = document.getElementById('diff-total-container');" +
        " var ve = function (e) { return !e.classList.contains('hidden'); };" +
        " return { titulos: Array.prototype.filter.call(t.querySelectorAll('thead th'), ve).length, celdas: Array.prototype.map.call(t.querySelectorAll('tbody tr'), function (f) { return f.children.length; })," +
        "   texto: t.querySelector('tbody').innerText, total: ve(total), alImprimir: total.classList.contains('print-show'), valor: document.getElementById('diff-value').innerText }; })()";
      await abrir('diferencias_montos', pagina({ usuario: C.usuario, respuestas: C.respuestas, arranque: C.arranque, reposo: 400 }));
      await edge.evaluar('mostrarModalDiferenciasAvanzado(' + JSON.stringify({ items: SIN, esPrimerConteo: true, numReenvios: 0, sinMontos: true }) + '); true');
      const s = await edge.evaluar(mirar);
      prueba('sin montos: la tabla va sin «Costo U.» ni «Impacto $» (siete títulos y siete celdas por renglón)', s.titulos === 7 && s.celdas.join(',') === '7,7', JSON.stringify([s.titulos, s.celdas]));
      prueba('sin montos: sin el total, tampoco al imprimir, y sin un solo «NaN» ni «undefined»', !s.total && !s.alImprimir && s.valor === '' && !/NaN|undefined/.test(s.texto), JSON.stringify([s.total, s.alImprimir, s.valor, s.texto.slice(0, 80)]));
      await edge.evaluar('mostrarModalDiferenciasAvanzado(' + JSON.stringify({ items: DIF, esPrimerConteo: true, numReenvios: 0 }) + '); true');
      const c = await edge.evaluar(mirar);
      prueba('con montos: las nueve columnas, el costo y el impacto de cada renglón, y el total', c.titulos === 9 && c.celdas.join(',') === '9,9' && /300/.test(c.texto) && /-50/.test(c.texto) && c.total && c.alImprimir && /250/.test(c.valor),
        JSON.stringify([c.titulos, c.celdas, c.total, c.alImprimir, c.valor]));
      prueba('y la consola quedó sin errores', consola(desde).length === 0, corto(consola(desde)));
    }

    // El tablero «Calidad» del Monitor (decisión de la dirección del 01/12/2026): a quien no ve montos el servidor no le
    // manda el dinero. La pantalla va sin la gráfica de RD$ por mes y sin el resumen en RD$; las unidades, igual.
    console.log('== El tablero «Calidad», con y sin montos');
    {
      const desde = edge.consola.length;
      const PRODS = [{ articuloId: 'A2', descripcion: 'PRODUCTO DOS', linea: 'LINEA DE PRUEBA A', clase_prod: 'CLASE 1', clase_abc: 'A', impactoDinero: -500, impactoBultos: -5, impActual: 0, impM1: -5, impM2: 0, impM3: 0, estado: 'HISTORICO' },
        { articuloId: 'A1', descripcion: 'PRODUCTO UNO', linea: 'LINEA DE PRUEBA A', clase_prod: 'CLASE 1', clase_abc: 'B', impactoDinero: 120, impactoBultos: 2, impActual: 2, impM1: 0, impM2: 0, impM3: 0, estado: 'ACTIVO' }];
      const CON = { items: PRODS, resumen: { A: 1, B: 1, C: 0, D: 0 }, trend: { '2026-11': -500, '2026-12': 120 } };
      const SIN = { items: PRODS.map((i) => { const x = Object.assign({}, i); delete x.impactoDinero; return x; }), resumen: CON.resumen, trend: {}, sinMontos: true };
      const mirar = "(function () { var g = document.getElementById('chartTendenciaABC').parentElement, d = document.getElementById('tbody-abc-detalle');" +
        " return { grafica: !g.classList.contains('hidden'), dibujada: window.__grafica || 0, resumen: document.getElementById('tbody-abc-resumen').innerText, detalle: d.innerText, filas: d.querySelectorAll('tr').length," +
        "   letras: Array.prototype.map.call(d.querySelectorAll('span.rounded'), function (e) { return e.innerText.trim(); }).filter(function (t) { return t.length === 1; }).join('') }; })()";
      await abrir('calidad_montos', pagina({ usuario: Object.assign({}, T.usuario, { vistas: ['conteo', 'monitor'] }), respuestas: { obtenerMisConteos: TAREAS, getFiltrosDisponibles: [{ linea: 'LINEA DE PRUEBA A', clase: 'CLASE 1' }] }, reposo: 300,
        arranque: "await nav('monitor'); renderChartTendencia = function () { window.__grafica = (window.__grafica || 0) + 1; };" },
        { extra: 'RESPUESTAS.getDashboardCalidad = function () { return window.__calidad; };' }));
      await edge.evaluar('window.__calidad = ' + JSON.stringify(SIN) + '; cargarAnalisisABC(); true');
      await espera(500);
      const s = await edge.evaluar(mirar);
      prueba('sin montos: sin la gráfica de RD$ por mes, y el resumen dice que va en RD$', !s.grafica && s.dibujada === 0 && /no ve montos/.test(s.resumen) && !/\$\d|NaN/.test(s.resumen), JSON.stringify([s.grafica, s.dibujada, s.resumen.slice(0, 60)]));
      prueba('sin montos: el detalle sale con sus productos, sus unidades y su letra ABC, sin un «$», un «NaN» ni un «undefined»',
        s.filas === 4 && /PRODUCTO DOS/.test(s.detalle) && /PRODUCTO UNO/.test(s.detalle) && s.letras === 'AB' && !/\$|NaN|undefined/.test(s.detalle), JSON.stringify([s.filas, s.letras, s.detalle.slice(0, 120)]));
      await edge.evaluar('window.__calidad = ' + JSON.stringify(CON) + '; cargarAnalisisABC(); true');
      await espera(500);
      const c = await edge.evaluar(mirar);
      prueba('con montos: la gráfica, el resumen en RD$ y el dinero en los encabezados del detalle', c.grafica && c.dibujada === 1 && /\$380/.test(c.resumen.replace(/[-,]/g, '')) && /\$/.test(c.detalle) && c.filas === 4,
        JSON.stringify([c.grafica, c.dibujada, c.resumen.slice(0, 60), c.detalle.slice(0, 80)]));
      prueba('y la consola quedó sin errores', consola(desde).length === 0, corto(consola(desde)));
    }

    // El Monitor ya no viaja con la página (01/12/2026): se pide al servidor la primera vez que alguien lo abre.
    console.log('== El Monitor se carga al abrirlo');
    {
      const desde = edge.consola.length;
      const FILTROS = [{ linea: 'LINEA DE PRUEBA A', clase: 'CLASE 1' }, { linea: 'LINEA DE PRUEBA B', clase: 'CLASE 2' }];
      const monitor = "document.getElementById('view-monitor')";
      const aLaVista = "!" + monitor + ".classList.contains('hidden-view')";
      await abrir('monitor_al_abrirlo', pagina({ usuario: Object.assign({}, T.usuario, { vistas: ['conteo', 'monitor'] }), respuestas: { obtenerMisConteos: TAREAS, getFiltrosDisponibles: FILTROS }, reposo: 300,
        arranque: "window.__m0 = { pedidos: window.__modulosPedidos.slice(), vacio: " + monitor + ".children.length === 0, sitio: " + monitor + ".getAttribute('data-modulo'), codigo: typeof switchTab, escondido: !(" + aLaVista + ") };" +
          " document.getElementById('filtroLinea').value = 'LINEA DE PRUEBA B';" +      // alguien ya eligió una línea en «Cíclico»
          " const p1 = nav('monitor'), p2 = nav('monitor');" +
          " window.__m1 = { promesa: !!(p1 && typeof p1.then === 'function'), cargando: /Cargando/.test(" + monitor + ".textContent), aLaVista: " + aLaVista + " };" +
          " await p1; await p2;" +
          " window.__m2 = { pedidos: window.__modulosPedidos.slice(), codigo: typeof switchTab, arranque: typeof monitorAlCargar, aLaVista: " + aLaVista + ", sitio: " + monitor + ".hasAttribute('data-modulo')," +
          "   pestanas: document.querySelectorAll('#view-monitor .tab-btn').length, aviso: ((document.getElementById('monitor-list-container') || {}).textContent || '').trim().slice(0, 40)," +
          "   anios: document.querySelectorAll('#filtro-anio option').length, lineasDeCiclico: document.querySelectorAll('#filtroLinea option').length, lineaElegida: document.getElementById('filtroLinea').value," +
          "   secciones: document.querySelectorAll('#view-monitor').length };" +
          " nav('conteo'); window.__m3a = { escondido: !(" + aLaVista + ") }; await nav('monitor');" +
          " window.__m3 = { pedidos: window.__modulosPedidos.slice(), aLaVista: " + aLaVista + " };" +
          " try { switchTab('kardex'); window.__m4 = { ok: true }; } catch (e) { window.__m4 = { ok: false, error: String(e.message) }; }" }));
      const r = await edge.evaluar('({ m0: window.__m0, m1: window.__m1, m2: window.__m2, m3a: window.__m3a, m3: window.__m3, m4: window.__m4, sinSesion: window.__sinSesion.slice() })');
      const c = consola(desde);
      prueba('recién entrado, el Monitor no se ha pedido: solo está su sitio, vacío y escondido', !!r.m0 && r.m0.pedidos.length === 0 && r.m0.vacio && r.m0.sitio === 'monitor' && r.m0.codigo === 'undefined' && r.m0.escondido, JSON.stringify(r.m0));
      prueba('al abrirlo, la pantalla sale al momento con «Cargando…» y nav() devuelve una promesa', !!r.m1 && r.m1.promesa && r.m1.cargando && r.m1.aLaVista, JSON.stringify(r.m1));
      prueba('dos llamadas seguidas lo piden una sola vez', !!r.m2 && r.m2.pedidos.length === 1 && r.m2.pedidos[0] === 'monitor', JSON.stringify(r.m2 && r.m2.pedidos));
      prueba('llega entero: su pantalla (una sola), sus pestañas y su código', !!r.m2 && r.m2.secciones === 1 && r.m2.pestanas >= 3 && r.m2.codigo === 'function' && !r.m2.sitio && r.m2.aLaVista, JSON.stringify(r.m2));
      prueba('su arranque corrió aunque la página ya estaba cargada', !!r.m2 && r.m2.arranque === 'function' && /^Seleccione los filtros/.test(r.m2.aviso), JSON.stringify(r.m2 && [r.m2.arranque, r.m2.aviso]));
      prueba('su arranque llenó sus filtros (los años)', !!r.m2 && r.m2.anios >= 2, JSON.stringify(r.m2 && r.m2.anios));
      prueba('cargarlo no toca «Cíclico»: la línea que alguien había elegido ahí sigue elegida', !!r.m2 && r.m2.lineasDeCiclico === FILTROS.length + 1 && r.m2.lineaElegida === 'LINEA DE PRUEBA B', JSON.stringify(r.m2 && [r.m2.lineasDeCiclico, r.m2.lineaElegida]));
      prueba('ir a otra pantalla y volver no lo pide otra vez', !!r.m3 && !!r.m3a && r.m3a.escondido && r.m3.pedidos.length === 1 && r.m3.aLaVista, JSON.stringify([r.m3a, r.m3]));
      prueba('sus pestañas funcionan', !!r.m4 && r.m4.ok, JSON.stringify(r.m4));
      prueba('se pidió con sesión, y la consola quedó sin errores', r.sinSesion.length === 0 && c.length === 0, r.sinSesion.join(', ') + ' ' + corto(c));

      // Si el servidor falla, la pantalla lo dice y deja reintentar; al segundo intento carga.
      const desde2 = edge.consola.length;
      await abrir('monitor_falla', pagina({ usuario: Object.assign({}, T.usuario, { vistas: ['conteo', 'monitor'] }), respuestas: { obtenerMisConteos: TAREAS, getFiltrosDisponibles: FILTROS }, reposo: 300,
        arranque: "const fallo = await nav('monitor');" +
          " window.__f1 = { fallo: fallo, texto: " + monitor + ".textContent.trim().slice(0, 60), boton: !!" + monitor + ".querySelector('[data-reintentar]'), sitio: " + monitor + ".getAttribute('data-modulo'), codigo: typeof switchTab };" +
          " " + monitor + ".querySelector('[data-reintentar]').click();" + pausa(400) +
          " window.__f2 = { pedidos: window.__modulosPedidos.slice(), codigo: typeof switchTab, pestanas: document.querySelectorAll('#view-monitor .tab-btn').length };" },
        { extra: "var __veces = 0, __deVerdad = RESPUESTAS.cargarModulo; RESPUESTAS.cargarModulo = function (t, n) { if (!__veces++) { window.__modulosPedidos.push(String(n)); throw new Error('falla de prueba'); } return __deVerdad(t, n); };" }));
      const f = await edge.evaluar('({ f1: window.__f1, f2: window.__f2 })');
      prueba('si el servidor falla, la pantalla lo dice y ofrece intentar de nuevo', !!f.f1 && f.f1.fallo === false && /^No se pudo cargar esta pantalla/.test(f.f1.texto) && f.f1.boton && f.f1.sitio === 'monitor' && f.f1.codigo === 'undefined', JSON.stringify(f.f1));
      prueba('al intentar de nuevo, carga', !!f.f2 && f.f2.pedidos.length === 2 && f.f2.codigo === 'function' && f.f2.pestanas >= 3, JSON.stringify(f.f2));
      const c2 = consola(desde2);
      prueba('y la consola no trae errores de la página', c2.filter((x) => x.indexOf('falla de prueba') < 0).length === 0, corto(c2));

      // Si el módulo llega pero su código no arranca (un guion que el navegador no puede leer), también lo dice.
      await abrir('monitor_no_arranca', pagina({ usuario: Object.assign({}, T.usuario, { vistas: ['conteo', 'monitor'] }), respuestas: { obtenerMisConteos: TAREAS }, reposo: 300,
        arranque: "const fallo = await nav('monitor');" +
          " window.__g1 = { fallo: fallo, texto: " + monitor + ".textContent.trim().slice(0, 60), boton: !!" + monitor + ".querySelector('[data-reintentar]'), sitio: " + monitor + ".getAttribute('data-modulo'), secciones: document.querySelectorAll('#view-monitor').length };" },
        { extra: "RESPUESTAS.cargarModulo = function (t, n) { return { nombre: n, html: '\\u003csection id=\"view-monitor\" class=\"view-section hidden-view\">a medias\\u003c/section>\\u003cscript>function ( {\\u003c/script>' }; };" }));
      const g = await edge.evaluar('({ g1: window.__g1 })');
      prueba('si el código del módulo no arranca, la pantalla lo dice y su sitio queda para reintentar', !!g.g1 && g.g1.fallo === false && /^No se pudo cargar esta pantalla/.test(g.g1.texto) && g.g1.boton && g.g1.sitio === 'monitor' && g.g1.secciones === 1, JSON.stringify(g.g1));
    }

    // El Centro de mando también se carga al abrirlo (08/12/2026, M2 pieza 4.1). Quien tiene portada (niveles 3 a 6) entra
    // por él: la entrada espera el módulo y entonces pide la portada. El servidor de mentira cuenta cuántas veces se pidió.
    console.log('== El Centro de mando se carga al abrirlo');
    {
      const desde = edge.consola.length;
      const mando = "document.getElementById('view-mando')";
      const cuenta = "window.__portadas = 0; var __portadaDeVerdad = RESPUESTAS.mandoPortada; RESPUESTAS.mandoPortada = function () { window.__portadas++; return { ok: false }; };";
      const quien = Object.assign({}, T.usuario, { vistas: ['conteo'], nivel: 4 });
      const mirar = (n) => " window.__" + n + " = { pedidos: window.__modulosPedidos.slice(), aLaVista: !" + mando + ".classList.contains('hidden-view'), secciones: document.querySelectorAll('#view-mando').length," +
        " vista: typeof VistaMando, guia: typeof GuiaMando, portadas: window.__portadas, texto: ((document.getElementById('mando-cuerpo') || " + mando + ").textContent || '').trim().slice(0, 60) };";
      await abrir('mando_al_entrar', pagina({ usuario: quien, respuestas: { obtenerMisConteos: TAREAS, mandoGuia: { usar: 'portada' } }, reposo: 300,
        arranque: pausa(400) + mirar('e1') + " document.getElementById('nav-mando').click();" + pausa(400) + mirar('e2') },
        { extra: cuenta }));
      const r = await edge.evaluar('({ e1: window.__e1, e2: window.__e2, sinSesion: window.__sinSesion.slice() })');
      prueba('quien tiene portada entra por el Centro de mando: el módulo se pide una vez y llega entero', !!r.e1 && r.e1.pedidos.join(',') === 'mando' && r.e1.aLaVista && r.e1.secciones === 1 &&
        r.e1.vista === 'object' && r.e1.guia === 'object', JSON.stringify(r.e1));
      prueba('y, con el módulo ya puesto, se pide su portada una vez', !!r.e1 && r.e1.portadas === 1 && /no tiene portada/.test(r.e1.texto), JSON.stringify(r.e1 && [r.e1.portadas, r.e1.texto]));
      prueba('el botón del menú vuelve a pedir la portada sin volver a pedir el módulo', !!r.e2 && r.e2.portadas === 2 && r.e2.pedidos.length === 1 && r.e2.secciones === 1, JSON.stringify(r.e2));
      prueba('se pidió con sesión, y la consola quedó sin errores', r.sinSesion.length === 0 && consola(desde).length === 0, r.sinSesion.join(', ') + ' ' + corto(consola(desde)));

      // Si el módulo no llega, la pantalla lo dice; al intentar de nuevo llega y, entonces sí, pide la portada.
      const desde2 = edge.consola.length;
      await abrir('mando_falla', pagina({ usuario: quien, respuestas: { obtenerMisConteos: TAREAS, mandoGuia: { usar: 'portada' } }, reposo: 300,
        arranque: pausa(400) + mirar('f1') + " " + mando + ".querySelector('[data-reintentar]').click();" + pausa(400) + mirar('f2') },
        { extra: cuenta + " var __veces = 0, __deVerdad = RESPUESTAS.cargarModulo; RESPUESTAS.cargarModulo = function (t, n) { if (!__veces++) { window.__modulosPedidos.push(String(n)); throw new Error('falla de prueba'); } return __deVerdad(t, n); };" }));
      const f = await edge.evaluar('({ f1: window.__f1, f2: window.__f2 })');
      prueba('si el módulo no llega, la pantalla lo dice, ofrece intentar de nuevo y no pide la portada', !!f.f1 && /^No se pudo cargar esta pantalla/.test(f.f1.texto) && f.f1.vista === 'undefined' && f.f1.portadas === 0,
        JSON.stringify(f.f1));
      prueba('al intentar de nuevo, el módulo llega y se pide la portada', !!f.f2 && f.f2.pedidos.length === 2 && f.f2.vista === 'object' && f.f2.portadas === 1 && f.f2.secciones === 1, JSON.stringify(f.f2));
      prueba('y la consola no trae errores de la página', consola(desde2).filter((x) => x.indexOf('falla de prueba') < 0).length === 0, corto(consola(desde2)));
    }
  } finally {
    const desconocidas = [...new Set(edge.consola.filter((x) => x.indexOf('servidor de mentira: no conozco') >= 0).map((x) => x.split('no conozco ')[1]))];
    if (desconocidas.length) console.log('(el servidor de mentira contestó vacío a: ' + desconocidas.join(', ') + ')');
    await edge.cerrar();
  }
  console.log(hechas + ' comprobaciones · ' + (fallas ? fallas + ' FALLAN' : 'todas bien'));
  if (fallas) process.exit(1);
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
