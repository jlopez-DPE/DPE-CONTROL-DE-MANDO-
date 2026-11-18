// armar_maqueta.js — La maqueta del Manual dentro del WMS: la página DE VERDAD del WMS (Index.html y lo que incluye),
// con la pestaña «Manual» puesta como iría, la vista del manual (fuente/View_Manual.html) y un servidor de mentira que
// usa las funciones puras del servidor de verdad (fuente/Controller_Manual.js). Nada sale de esta PC.
//   node armar_maqueta.js  → salida/manual.html   (se abre con ?rol=ALMACEN o ?rol=ADMIN)
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const WMS = path.resolve(__dirname, '..', '..', '..', 'WMS - CLON');
const F = path.join(__dirname, 'fuente');
const SALIDA = path.join(__dirname, 'salida', 'manual.html');
fs.mkdirSync(path.dirname(SALIDA), { recursive: true });

function incluir(nombre, pila) {
  pila = pila || [];
  let t = fs.readFileSync(path.join(WMS, nombre + '.html'), 'utf8');
  t = t.replace(/<\?!=\s*include\('([^']+)'\);?\s*\?>/g, (_, n) => incluir(n, pila.concat(nombre)));
  return t.replace(/<\?=[\s\S]*?\?>/g, 'no');
}
function cambiar(texto, a, b) {
  if (texto.split(a).length !== 2) throw new Error('esperaba una vez: ' + a.slice(0, 70));
  return texto.replace(a, () => b);
}
const datos = (archivo) => /<script[^>]*>([\s\S]*?)<\/script>/.exec(fs.readFileSync(path.join(__dirname, archivo), 'utf8'))[1].trim();

const capturas = JSON.parse(datos('Manual_Capturas.html'));
const imagenes = {};
Object.keys(capturas).forEach((id) => { imagenes[id] = datos('ManImg_' + id + '.html'); });

// ── Los dos cambios que el manual le hace a Index.html ──────────────────────
let pagina = incluir('Index');
// 1. El botón del menú, para todos los roles (fuera de los grupos que se esconden por permiso)
pagina = cambiar(pagina, '            </div>\n        </nav>',
  '            </div>\n' +
  '            <p class="px-4 pt-4 pb-2 text-[10px] font-bold text-slate-600 uppercase tracking-wider">Ayuda</p>\n' +
  '            <button onclick="nav(\'manual\'); VistaManual.render();" id="nav-manual" class="nav-item w-full flex items-center gap-3 px-4 py-3 rounded-lg text-sm group text-slate-400 hover:bg-slate-800 hover:text-white transition"><i class="fa-solid fa-book-open w-5 text-center group-hover:text-blue-400 transition"></i><span>Manual</span></button>\n' +
  '        </nav>');
// 2. La vista, al lado de las demás
pagina = cambiar(pagina, "            <script>console.log('Carga Vistas Completa.');</script>",
  '            <section id="view-manual" class="view-section hidden-view"><div id="manualContenido"></div></section>\n' +
  fs.readFileSync(path.join(F, 'View_Manual.html'), 'utf8') + "\n            <script>console.log('Carga Vistas Completa.');</script>");

// ── El servidor de mentira ──────────────────────────────────────────────────
const SERVIDOR = `
<script>
${fs.readFileSync(path.join(F, 'Controller_Manual.js'), 'utf8')}
</script>
<script>
// Servidor de mentira de la maqueta. El avance se calcula con las funciones puras del servidor de verdad (arriba) y se
// guarda en esta pestaña. Las personas del equipo son inventadas.
(function () {
  const ROL = (new URLSearchParams(location.search).get('rol') || 'ALMACEN').toUpperCase();
  const YO = ROL === 'ADMIN'
    ? { id: '1', name: 'Persona Que Administra', almacenes: ['101', '102', '202', '203'], rol: 'ADMIN', vistas: ['dashboard', 'recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'] }
    : { id: '15', name: 'Persona De Prueba', almacenes: ['101', '102'], rol: 'ALMACEN', vistas: ['recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'] };
  Object.assign(YO, { email: '', verMoneda: ROL === 'ADMIN', verIA: false, token: 'sesion-de-mentira' });
  window.__usuarioMaqueta = YO;
  const CAPTURAS = ${JSON.stringify(capturas)};
  const IMAGENES = ${JSON.stringify(imagenes)};
  const llave = 'maqueta_manual_' + YO.id;
  let filas = [];
  try { filas = JSON.parse(sessionStorage.getItem(llave) || '[]'); } catch (e) { filas = []; }
  const guardar = () => { try { sessionStorage.setItem(llave, JSON.stringify(filas)); } catch (e) {} };
  const objeto = (f) => ({ Llave: f[0], UsuarioID: f[1], Leccion: f[2], Estado: f[3], Puntaje: f[4], Intentos: f[5], Fecha: f[6] });
  const EQUIPO = [   // inventado: [usuario, nombre, rol, pantallas, lecciones hechas, prueba, última fecha]
    ['11', 'Persona Uno', 'ALMACEN', ['recepcion', 'conteo'], 0, null, ''],
    ['12', 'Persona Dos', 'ALMACEN', ['recepcion', 'conteo', 'logistica'], 1, null, '2026-10-16'],
    ['13', 'Persona Tres', 'ALMACEN', ['recepcion', 'conteo'], 2, 50, '2026-10-17'],
    ['21', 'Persona Cuatro', 'COMPRAS', ['dashboard', 'monitor'], 3, 100, '2026-10-19'],
    ['14', 'Persona Cinco', 'ALMACEN', ['recepcion', 'conteo', 'ciclico'], 4, 75, '2026-10-19'],
  ];
  const RESPUESTAS = {
    getProveedoresCache: () => [], getFiltrosDisponibles: () => [], getSucursalesVirtuales: () => [], accesoCerrarSesion: () => ({ success: true }),
    webApp_manualInicio: () => {
      const lec = manualLeccionesDe(YO.vistas, YO.rol);
      return { ok: true, rol: YO.rol, nombre: YO.name, lecciones: lec, avance: manualAvance(lec, filas.map(objeto), YO.id), capturas: CAPTURAS,
               verEquipo: manualVeEquipo(YO.rol), aprobada: MANUAL_APROBADA, paginas: YO.vistas };
    },
    webApp_manualMarcar: (token, leccion, d) => {
      const lec = manualLeccionesDe(YO.vistas, YO.rol);
      if (!lec.some((l) => l.id === leccion)) return { ok: false, error: 'Lección inexistente' };
      const i = filas.findIndex((f) => f[0] === YO.id + '|' + leccion);
      const prev = i >= 0 ? { Estado: filas[i][3], Puntaje: filas[i][4], Intentos: filas[i][5] } : null;
      const fila = manualFila(prev, YO.id, leccion, d || {}, '2026-10-19 08:30:00');
      if (fila) { if (i >= 0) filas[i] = fila; else filas.push(fila); guardar(); }
      return { ok: true, avance: manualAvance(lec, filas.map(objeto), YO.id) };
    },
    webApp_manualImagen: (token, id) => (IMAGENES[id] ? { ok: true, id: id, src: IMAGENES[id] } : { ok: false, error: 'Imagen no disponible' }),
    webApp_manualEquipo: () => {
      if (!manualVeEquipo(YO.rol)) return { ok: false, error: 'Solo quien administra el WMS' };
      const yo = manualAvance(manualLeccionesDe(YO.vistas, YO.rol), filas.map(objeto), YO.id);
      const usuarios = EQUIPO.map((u) => { const total = manualLeccionesDe(u[3], u[2]).length, hechas = Math.min(u[4], total);
        return { id: u[0], nombre: u[1], rol: u[2], hechas: hechas, total: total, pct: Math.round(100 * hechas / total), prueba: u[5], ultima: u[6] }; })
        .concat([{ id: YO.id, nombre: YO.name, rol: YO.rol, hechas: yo.hechas, total: yo.total, pct: yo.pct, prueba: yo.prueba, ultima: yo.ultima }]);
      return { ok: true, usuarios: manualOrdenEquipo(usuarios), aprobada: MANUAL_APROBADA };
    },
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
          if (t.ok) t.ok(JSON.parse(JSON.stringify(r === undefined ? null : r)));
        } catch (e) { if (t.mal) t.mal(e); }
      }, n === 'webApp_manualImagen' ? 350 : 120);
    } });
    return p;
  };
  window.google = { script: { get run() { return cadena(); } } };
  window.alert = (m) => console.warn('alert: ' + m);
})();
</script>`;

const ARRANQUE = `
<script>
// Entra con el usuario de mentira y abre el Manual.
window.addEventListener('load', function () {
  window.cargarDashboard = function () {};
  accesoEntrar(window.__usuarioMaqueta);
  setTimeout(function () { nav('manual'); VistaManual.render(); setTimeout(function () { window.__lista = true; }, 900); }, 200);
});
</script>`;

pagina = pagina.replace(/<body([^>]*)>/, (m) => m + SERVIDOR);
pagina = pagina.replace('</body>', () => ARRANQUE + '</body>');
pagina = pagina.replace('<title>', '<title>Vista local · Manual del WMS · ');
fs.writeFileSync(SALIDA, pagina);
console.log('manual.html armada: ' + Math.round(pagina.length / 1024) + ' KB · fotos: ' + Object.keys(imagenes).join(', '));
