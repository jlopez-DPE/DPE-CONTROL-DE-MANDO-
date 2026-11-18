// armar_pantalla.js — Una página local con el WMS DE VERDAD (Index.html y todo lo que incluye) y un servidor de mentira
// con datos inventados, para sacarle fotos al manual. Es el simulador en pequeño: por ahora solo sabe abrir la pantalla
// de contar una tarea. Nada sale de esta PC y nada se lee de producción: los nombres de persona son inventados; los
// productos son del catálogo, con cantidades inventadas.
//   node armar_pantalla.js   → pantalla_conteo.html (al lado)
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const WMS = path.resolve(__dirname, '..', '..', '..', 'WMS - CLON');

function incluir(nombre, pila) {
  pila = pila || [];
  if (pila.includes(nombre)) throw new Error('inclusión circular: ' + nombre);
  let t = fs.readFileSync(path.join(WMS, nombre + '.html'), 'utf8');
  t = t.replace(/<\?!=\s*include\('([^']+)'\);?\s*\?>/g, (_, n) => incluir(n, pila.concat(nombre)));
  return t.replace(/<\?=[\s\S]*?\?>/g, 'no');      // lo único que la plantilla le pregunta al servidor: si el código está encendido
}

const USUARIO = { id: '15', name: 'Persona De Prueba', almacenes: ['101', '102'], rol: 'ALMACEN',
                  vistas: ['recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'], email: '', verMoneda: false, verIA: false, token: 'sesion-de-mentira' };
const TAREA = { id: 'CIC-20261019-0830-101', ref: 'Conteo cíclico · Tapas', estado: 'Conteo Iniciado' };
const ITEMS = [
  { detalleId: 'd1', descripcion: 'TAPAS PET C/R LION (PL12H16) 10X100 PF - CAJAS', articuloId: '001018020016', umb: 'CAJAS', conteoUnidades: '12', totalMaster: 12,
    dependientes: [{ descripcion: 'TAPAS PET C/R LION (PL12H16) 10X100 PF - PAQUETES', factor: 0.1, umb: 'PAQUETES', conteo: '' }] },
  { detalleId: 'd2', descripcion: 'TAPAS PET S/R LION (PL12H16) 10X100 PF - FARDOS', articuloId: '001018020014', umb: 'FARDOS', conteoUnidades: '3', totalMaster: 3.8,
    dependientes: [{ descripcion: 'TAPAS PET S/R LION (PL12H16) 10X100 PF - PAQUETES', factor: 0.1, umb: 'PAQUETES', conteo: '8' }] },
  { detalleId: 'd3', descripcion: 'TAPAS #12 10X100 PF - CAJAS', articuloId: '1629', umb: 'CAJAS', conteoUnidades: '150', totalMaster: 150, dependientes: [] },
  { detalleId: 'd4', descripcion: 'TAPAS #16 10X100 PF - CAJAS', articuloId: '1631', umb: 'CAJAS', conteoUnidades: '', totalMaster: 0, dependientes: [] },
  { detalleId: 'd5', descripcion: 'TAPAS DOMO C/H LION (PD640)(DLR640) 10/100 CAJAS', articuloId: '001018020028', umb: 'CAJAS', conteoUnidades: '', totalMaster: 0, dependientes: [] },
];

const SERVIDOR = `
<script>
// Servidor de mentira: contesta con datos inventados. Lo que no conoce contesta vacío y lo anota en la consola.
(function () {
  const RESPUESTAS = {
    getProveedoresCache: () => [], getFiltrosDisponibles: () => [],
    getEstadoLogistico: () => '', getHeaderInfoRapido: () => ({ tipo: 'Ciclico' }),
    obtenerDetalleConteo: () => ${JSON.stringify(ITEMS)},
    guardarAvanceConteo: () => true, accesoCerrarSesion: () => ({ success: true }),
  };
  const cadena = () => {
    const c = { ok: null, mal: null };
    const p = new Proxy(c, { get(t, n) {
      if (n === 'withSuccessHandler') return (f) => { t.ok = f; return p; };
      if (n === 'withFailureHandler') return (f) => { t.mal = f; return p; };
      return (...a) => setTimeout(() => {
        try {
          if (!RESPUESTAS[n]) console.warn('servidor de mentira: no conozco ' + String(n));
          const r = RESPUESTAS[n] ? RESPUESTAS[n](...a) : null;
          if (t.ok) t.ok(r);
        } catch (e) { if (t.mal) t.mal(e); }
      }, 20);
    } });
    return p;
  };
  window.google = { script: { get run() { return cadena(); } } };
  window.alert = (m) => console.warn('alert: ' + m);
})();
</script>`;

const ARRANQUE = `
<script>
// Entra con el usuario de mentira y abre la pantalla de contar. Al terminar pone window.__lista = true (lo espera el capturador).
window.addEventListener('load', function () {
  window.cargarDashboard = function () {};
  accesoEntrar(${JSON.stringify(USUARIO)});
  setTimeout(async function () {
    nav('ejecucion');
    document.getElementById('nav-conteo').classList.add('nav-active');
    await cargarDatosEjecucion(${JSON.stringify(TAREA.id)}, ${JSON.stringify(TAREA.ref)}, ${JSON.stringify(TAREA.estado)}, false);
    setTimeout(function () { window.__lista = true; }, 400);
  }, 200);
});
</script>`;

let pagina = incluir('Index');
pagina = pagina.replace(/<body([^>]*)>/, (m) => m + SERVIDOR);
pagina = pagina.replace('</body>', ARRANQUE + '</body>');
fs.writeFileSync(path.join(__dirname, 'pantalla_conteo.html'), pagina);
console.log('pantalla_conteo.html armada: ' + Math.round(pagina.length / 1024) + ' KB');
