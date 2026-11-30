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
      const mirar = "{ acceso: " + ACCESO + ", campo: document.getElementById('user').value, vista: !document.getElementById('view-conteo').classList.contains('hidden-view')," +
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
      prueba('sale el acceso con el título «Tu sesión venció» y el usuario ya puesto', !!v.acceso && v.acceso.abierto && v.acceso.titulo === 'Tu sesión venció' && v.campo === USUARIO.id, JSON.stringify([v.acceso, v.campo]));
      prueba('la pantalla de atrás sigue en «Mis tareas»: no se fue al inicio', v.vista === true, v.vista);
      prueba('al escribir la clave entra la misma persona y el acceso se cierra, con su título de siempre', r.entro === USUARIO.id && !!d.acceso && !d.acceso.abierto && d.acceso.titulo === 'Iniciar sesión', JSON.stringify([r.entro, d.acceso]));
      prueba('la llamada se repite sola con la sesión nueva, y la lista vuelve a salir', d.pedidas === a.pedidas + 1 && d.tareas > 0 && d.vista === true && d.sinSesion.length === 1, JSON.stringify([a.pedidas, d.pedidas, d.tareas, d.sinSesion]));
      prueba('la sesión nueva queda en la pantalla y guardada en la pestaña', d.token === 'sesion-nueva' && r.guardado === 'sesion-nueva', JSON.stringify([d.token === 'sesion-nueva', r.guardado === 'sesion-nueva']));
      prueba('y la consola quedó sin errores', c.length === 0, c.length + ' → ' + corto(c));
    }
  } finally {
    const desconocidas = [...new Set(edge.consola.filter((x) => x.indexOf('servidor de mentira: no conozco') >= 0).map((x) => x.split('no conozco ')[1]))];
    if (desconocidas.length) console.log('(el servidor de mentira contestó vacío a: ' + desconocidas.join(', ') + ')');
    await edge.cerrar();
  }
  console.log(hechas + ' comprobaciones · ' + (fallas ? fallas + ' FALLAN' : 'todas bien'));
  if (fallas) process.exit(1);
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
