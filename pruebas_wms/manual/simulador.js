// simulador.js — El WMS DE VERDAD en una página local, con un servidor de mentira y datos inventados.
//
// Arma Index.html con todo lo que incluye (igual que Apps Script al servir la página) y le pone delante un
// `google.script.run` falso que contesta con lo que diga cada pantalla. Sirve para sacar las fotos del manual, para ver
// el manual en esta PC y para el recorrido de las pantallas (recorrido.js). Nada sale de aquí y nada se lee de producción:
// las personas y los proveedores son inventados; los productos son del catálogo, con cantidades inventadas.
//
// El servidor de mentira exige la sesión como el de verdad en las funciones que ya tienen puerta (WMS_CON_TOKEN).
//
//   const { pagina } = require('./simulador');
//   pagina({ usuario, respuestas: {funcion: valor}, arranque: 'código que corre al entrar' }, { extra: 'código del servidor falso' })
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// WMS_DIR: otra carpeta del WMS (por ejemplo, una versión anterior bajada del clon), igual que en las pruebas de Node.
const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', '..', 'WMS - CLON');

/**
 * `_aligerar_` de Main.js, la de verdad: el servidor se la aplica a todo lo que entrega `include()` (30/11/2026). Así la
 * página de aquí es la que llega al navegador, no la de los archivos. Una versión anterior del WMS no la trae: ahí lo
 * incluido iba tal cual.
 */
const ALIGERADORES = new Map();
function aligerador(origen) {
  if (!ALIGERADORES.has(origen)) {
    const fuente = fs.readFileSync(path.join(origen, 'Main.js'), 'utf8');
    let f = (t) => t;
    if (/function _aligerar_\s*\(/.test(fuente)) {
      const caja = {};
      vm.runInNewContext(fuente + '\n;this.__aligerar = _aligerar_;', caja, { filename: 'Main.js' });
      f = caja.__aligerar;
    }
    ALIGERADORES.set(origen, f);
  }
  return ALIGERADORES.get(origen);
}

/**
 * Un archivo .html del WMS evaluado como plantilla, igual que en Apps Script: cada inclusión entra como la entrega
 * `include()` (evaluada y aligerada) y los guiones de plantilla quedan contestados. El archivo que se pide aquí no se
 * aligera: eso lo hace quien lo incluye (a Index, que sirve doGet, no lo incluye nadie).
 */
function incluir(nombre, origen, pila) {
  pila = pila || [];
  if (pila.includes(nombre)) throw new Error('inclusión circular: ' + pila.concat(nombre).join(' → '));
  let t = fs.readFileSync(path.join(origen, nombre + '.html'), 'utf8');
  t = t.replace(/<\?!=\s*include\('([^']+)'\);?\s*\?>/g, (_, n) => aligerador(origen)(incluir(n, origen, pila.concat(nombre))));
  // Lo que la plantilla le pregunta al servidor: si el código por correo está encendido («no») y, desde el 30/11/2026, la
  // dirección del WMS para recargarlo entero (aquí no hay: '' y la pantalla se limpia en su sitio).
  // …y, mientras dure el parche que aligera la página, cuánto tardó en aligerarla (aquí, 0).
  return t.replace(/<\?=([\s\S]*?)\?>/g, (_, cuerpo) => (/_accesoUrl_/.test(cuerpo) ? '' : /_aligerarMs_/.test(cuerpo) ? '0' : 'no'));
}

/**
 * Las funciones que piden sesión por el envoltorio: la lista WMS_CON_TOKEN de Global_JS.html, que crece pantalla por
 * pantalla. (Cuando la lista se borre y el token viaje en toda llamada, esta regla pasa a ser «todas menos las de antes
 * de entrar».)
 */
function conPuerta(origen) {
  const m = /const WMS_CON_TOKEN = \{([\s\S]*?)\};/.exec(fs.readFileSync(path.join(origen, 'Global_JS.html'), 'utf8'));
  return m ? Array.from(m[1].replace(/\/\/[^\n]*/g, '').matchAll(/([A-Za-z_$][\w$]*)\s*:/g), (x) => x[1]) : [];
}

/** La lista fija de módulos que se cargan al abrirlos, leída de Main.js: {módulo: [archivos]}. Sin lista, {}. */
function listaDeModulos(origen) {
  const ruta = path.join(origen, 'Main.js');
  const m = fs.existsSync(ruta) ? /var MODULOS = (\{[^;]*\});/.exec(fs.readFileSync(ruta, 'utf8')) : null;
  return m ? vm.runInNewContext('(' + m[1] + ')') : {};
}

/** El contenido de cada módulo, como lo entrega cargarModulo_: {módulo: html}. */
function modulos(origen) {
  const lista = listaDeModulos(origen), out = {};
  Object.keys(lista).forEach((nombre) => { out[nombre] = lista[nombre].map((archivo) => incluir(archivo, origen)).join('\n'); });
  return out;
}

// Lo que el WMS pide al entrar, sea cual sea la pantalla.
const DE_SIEMPRE = { getProveedoresCache: [], getFiltrosDisponibles: [], getSucursalesVirtuales: [], guardarAvanceConteo: true, accesoCerrarSesion: { success: true },
                     accesoVerificarSesion: { success: false } };

/**
 * La página de una pantalla.
 *   p.usuario      quien entra (id, name, almacenes, rol, vistas…)
 *   p.respuestas   {función del servidor: lo que contesta}
 *   p.arranque     código que corre ya dentro del WMS; al terminar la página pone window.__lista = true
 *   p.sinEntrar    true = se queda en la pantalla de entrada (para la foto de «Entrar y salir»)
 *   opciones.extra código que corre dentro del servidor falso y puede agregar funciones a RESPUESTAS (lo usa la vista local del manual)
 *   opciones.origen la carpeta del WMS (por defecto, WMS - CLON)
 */
function pagina(p, opciones) {
  opciones = opciones || {};
  const origen = opciones.origen || WMS;
  const usuario = Object.assign({ email: '', verMoneda: false, verIA: false, token: 'sesion-de-mentira' }, p.usuario);
  const servidor = `
<script>
// Servidor de mentira: contesta con datos inventados. Lo que no conoce contesta vacío y lo anota en la consola.
(function () {
  const RESPUESTAS = ${JSON.stringify(Object.assign({}, DE_SIEMPRE, p.respuestas || {}))};
  // Como el servidor de verdad (30/11/2026): una función con puerta solo contesta si su primer dato es la sesión viva.
  // Lo que llega sin ella se rechaza con el texto de siempre y queda anotado en window.__sinSesion. Una prueba puede
  // cambiar window.__sesionViva para «vencer» la sesión con la pantalla abierta.
  const PUERTAS = ${JSON.stringify(conPuerta(origen))};
  window.__sesionViva = ${JSON.stringify(usuario.token)};
  window.__sinSesion = [];
  // Los módulos que se cargan al abrirlos (30/11/2026): el servidor de mentira los entrega como el de verdad, de la lista
  // fija de Main.js. window.__modulosPedidos anota cuáles se pidieron, para que una prueba lo pueda mirar.
  // (Cada «menor que» del módulo va escapado: trae etiquetas de cierre de guion, que cortarían este.)
  const MODULOS = ${JSON.stringify(modulos(origen)).replace(/</g, '\\u003c')};
  window.__modulosPedidos = [];
  RESPUESTAS.cargarModulo = (token, nombre) => {
    window.__modulosPedidos.push(String(nombre));
    if (!Object.prototype.hasOwnProperty.call(MODULOS, nombre)) throw new Error('Ese módulo no existe.');
    return { nombre: nombre, html: MODULOS[nombre] };
  };
  ${opciones.extra || ''}
  const cadena = () => {
    const c = { ok: null, mal: null };
    const pr = new Proxy(c, { get(t, n) {
      if (n === 'withSuccessHandler') return (f) => { t.ok = f; return pr; };
      if (n === 'withFailureHandler') return (f) => { t.mal = f; return pr; };
      return (...a) => setTimeout(() => {
        try {
          if (PUERTAS.indexOf(String(n)) >= 0 && a[0] !== window.__sesionViva) {
            window.__sinSesion.push(String(n));
            throw new Error('Tu sesión venció. Vuelve a entrar.');
          }
          if (!(n in RESPUESTAS)) console.warn('servidor de mentira: no conozco ' + String(n));
          const v = RESPUESTAS[n];
          const r = typeof v === 'function' ? v(...a) : v;
          if (t.ok) t.ok(r === undefined ? null : JSON.parse(JSON.stringify(r)));
        } catch (e) { if (t.mal) t.mal(e); }
      }, 30);
    } });
    return pr;
  };
  window.google = { script: { get run() { return cadena(); } } };
  window.alert = (m) => console.warn('alert: ' + m);
})();
</script>`;
  const arranque = `
<script>
// Entra con el usuario de mentira y hace lo que pida la pantalla. Al terminar, window.__lista = true (lo espera el capturador).
window.addEventListener('load', function () {
  window.cargarDashboard = function () {};
  ${p.sinEntrar ? '// (esta pantalla es la de entrada: no se entra)' : 'accesoEntrar(' + JSON.stringify(usuario) + ');'}
  setTimeout(async function () {
    try { ${p.arranque || ''} } catch (e) { console.error('arranque: ' + e.message); }
    setTimeout(function () { window.__lista = true; }, ${p.reposo || 500});
  }, 200);
});
</script>`;
  let html = incluir('Index', origen);
  html = html.replace(/<body([^>]*)>/, (m) => m + servidor);
  return html.replace('</body>', () => arranque + '</body>');
}

module.exports = { pagina, incluir, aligerador, conPuerta, listaDeModulos, modulos, WMS };
