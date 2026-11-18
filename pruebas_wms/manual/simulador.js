// simulador.js — El WMS DE VERDAD en una página local, con un servidor de mentira y datos inventados.
//
// Arma Index.html con todo lo que incluye (igual que Apps Script al servir la página) y le pone delante un
// `google.script.run` falso que contesta con lo que diga cada pantalla. Sirve para sacar las fotos del manual y para ver
// el manual en esta PC. Nada sale de aquí y nada se lee de producción: las personas y los proveedores son inventados; los
// productos son del catálogo, con cantidades inventadas.
//
//   const { pagina } = require('./simulador');
//   pagina({ usuario, respuestas: {funcion: valor}, arranque: 'código que corre al entrar' }, { extra: 'código del servidor falso' })
'use strict';
const fs = require('node:fs');
const path = require('node:path');

const WMS = path.resolve(__dirname, '..', '..', 'WMS - CLON');

/** Un archivo .html del WMS con sus inclusiones resueltas, como lo entrega `include()` en Apps Script. */
function incluir(nombre, origen, pila) {
  pila = pila || [];
  if (pila.includes(nombre)) throw new Error('inclusión circular: ' + pila.concat(nombre).join(' → '));
  let t = fs.readFileSync(path.join(origen, nombre + '.html'), 'utf8');
  t = t.replace(/<\?!=\s*include\('([^']+)'\);?\s*\?>/g, (_, n) => incluir(n, origen, pila.concat(nombre)));
  return t.replace(/<\?=[\s\S]*?\?>/g, 'no');   // lo único que la plantilla le pregunta al servidor: si el código por correo está encendido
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
  ${opciones.extra || ''}
  const cadena = () => {
    const c = { ok: null, mal: null };
    const pr = new Proxy(c, { get(t, n) {
      if (n === 'withSuccessHandler') return (f) => { t.ok = f; return pr; };
      if (n === 'withFailureHandler') return (f) => { t.mal = f; return pr; };
      return (...a) => setTimeout(() => {
        try {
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

module.exports = { pagina, incluir, WMS };
