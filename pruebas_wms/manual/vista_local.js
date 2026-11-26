// vista_local.js — El manual, visto en esta PC: el WMS de verdad (con su pestaña «Manual») y un servidor de mentira que
// contesta las cuatro llamadas del manual con las funciones puras del servidor de verdad (Controller_Manual.js) y las
// fotos de verdad (ManImg_*.html). El avance se guarda en la pestaña del navegador; el equipo es inventado.
//   node pruebas_wms/manual/vista_local.js   → pruebas_wms/manual/salida/manual.html   (?rol=ALMACEN, ?rol=ADMIN o ?rol=COMPRAS)
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { pagina, WMS } = require('./simulador');

const SALIDA = path.join(__dirname, 'salida');
const datos = (archivo) => /<script[^>]*>([\s\S]*?)<\/script>/.exec(fs.readFileSync(path.join(WMS, archivo), 'utf8'))[1].trim();
const capturas = JSON.parse(datos('Manual_Capturas.html'));
const imagenes = {};
Object.keys(capturas).forEach((id) => { imagenes[id] = datos('ManImg_' + id + '.html'); });

// Lo que corre dentro del servidor de mentira: el servidor de verdad (para sus funciones puras) y las cuatro llamadas.
const extra = `
  ${fs.readFileSync(path.join(WMS, 'Controller_Manual.js'), 'utf8')}
  const ROL = (new URLSearchParams(location.search).get('rol') || 'ALMACEN').toUpperCase();
  const YO = ROL === 'ADMIN' ? { id: '1', name: 'Persona Que Administra', almacenes: ['101', '102', '202', '203'], rol: 'ADMIN', vistas: ['dashboard', 'recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'] }
    : ROL === 'COMPRAS' ? { id: '21', name: 'Persona De Compras', almacenes: ['101', '102'], rol: 'COMPRAS', vistas: ['dashboard', 'monitor', 'logistica', 'compras'] }
    : { id: '15', name: 'Persona De Prueba', almacenes: ['101', '102'], rol: 'ALMACEN', vistas: ['recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'] };
  window.__usuarioLocal = Object.assign({ email: '', verMoneda: ROL !== 'ALMACEN', verIA: false, token: 'sesion-de-mentira' }, YO);
  const CAPTURAS = ${JSON.stringify(capturas)};
  const IMAGENES = ${JSON.stringify(imagenes)};
  const llave = 'manual_local_' + YO.id;
  let filas = [];
  try { filas = JSON.parse(sessionStorage.getItem(llave) || '[]'); } catch (e) { filas = []; }
  const guardar = () => { try { sessionStorage.setItem(llave, JSON.stringify(filas)); } catch (e) {} };
  const objeto = (f) => ({ Llave: f[0], UsuarioID: f[1], Leccion: f[2], Estado: f[3], Puntaje: f[4], Intentos: f[5], Fecha: f[6] });
  const EQUIPO = [   // inventado: [usuario, nombre, rol, pantallas, lecciones hechas, prueba, última fecha]
    ['11', 'Persona Uno', 'ALMACEN', ['recepcion', 'conteo'], 0, null, ''],
    ['12', 'Persona Dos', 'ALMACEN', ['recepcion', 'conteo', 'logistica'], 2, null, '2026-10-16'],
    ['13', 'Persona Tres', 'ALMACEN', ['recepcion', 'conteo'], 4, 50, '2026-10-17'],
    ['21', 'Persona Cuatro', 'COMPRAS', ['dashboard', 'monitor'], 4, 100, '2026-10-19'],
    ['14', 'Persona Cinco', 'ALMACEN', ['recepcion', 'conteo', 'ciclico'], 7, 88, '2026-10-19'],
  ];
  RESPUESTAS.webApp_manualInicio = () => {
    const lec = manualLeccionesDe_(YO.vistas, YO.rol);
    return { ok: true, rol: YO.rol, nombre: YO.name, lecciones: lec, avance: manualAvance_(lec, filas.map(objeto), YO.id), capturas: CAPTURAS,
             verEquipo: manualVeEquipo_(YO.rol), aprobada: MANUAL_APROBADA, paginas: YO.vistas };
  };
  RESPUESTAS.webApp_manualMarcar = (token, leccion, d) => {
    const lec = manualLeccionesDe_(YO.vistas, YO.rol);
    if (!lec.some((l) => l.id === leccion)) return { ok: false, error: 'Lección inexistente' };
    const i = filas.findIndex((f) => f[0] === YO.id + '|' + leccion);
    const prev = i >= 0 ? { Estado: filas[i][3], Puntaje: filas[i][4], Intentos: filas[i][5] } : null;
    const fila = manualFila_(prev, YO.id, leccion, d || {}, '2026-10-19 08:30:00');
    if (fila) { if (i >= 0) filas[i] = fila; else filas.push(fila); guardar(); }
    return { ok: true, avance: manualAvance_(lec, filas.map(objeto), YO.id) };
  };
  RESPUESTAS.webApp_manualImagen = (token, id) => (IMAGENES[id] ? { ok: true, id: id, src: IMAGENES[id] } : { ok: false, error: 'Imagen no disponible' });
  RESPUESTAS.webApp_manualEquipo = () => {
    if (!manualVeEquipo_(YO.rol)) return { ok: false, error: 'Solo quien administra el WMS' };
    const yo = manualAvance_(manualLeccionesDe_(YO.vistas, YO.rol), filas.map(objeto), YO.id);
    const usuarios = EQUIPO.map((u) => { const total = manualLeccionesDe_(u[3], u[2]).length, hechas = Math.min(u[4], total);
      return { id: u[0], nombre: u[1], rol: u[2], hechas: hechas, total: total, pct: Math.round(100 * hechas / total), prueba: u[5], ultima: u[6] }; })
      .concat([{ id: YO.id, nombre: YO.name, rol: YO.rol, hechas: yo.hechas, total: yo.total, pct: yo.pct, prueba: yo.prueba, ultima: yo.ultima }]);
    return { ok: true, usuarios: manualOrdenEquipo_(usuarios), aprobada: MANUAL_APROBADA };
  };`;

// El usuario lo decide la página según ?rol=; por eso aquí se entra con el que dejó el servidor de mentira.
let html = pagina({ usuario: { id: 'x', name: 'x', almacenes: [], rol: 'ALMACEN', vistas: [] }, respuestas: {}, arranque: "nav('manual'); VistaManual.render();", reposo: 900 }, { extra });
html = html.replace(/accesoEntrar\(\{[^\n]*\}\);/, 'accesoEntrar(window.__usuarioLocal);');
if (html.indexOf('accesoEntrar(window.__usuarioLocal);') < 0) throw new Error('no pude poner el usuario de la vista local');
html = html.replace('<title>', '<title>Vista local · Manual del WMS · ');
fs.mkdirSync(SALIDA, { recursive: true });
fs.writeFileSync(path.join(SALIDA, 'manual.html'), html);
console.log('salida/manual.html: ' + Math.round(html.length / 1024) + ' KB · fotos: ' + Object.keys(imagenes).join(', '));
