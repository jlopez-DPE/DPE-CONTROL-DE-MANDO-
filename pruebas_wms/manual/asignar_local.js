// asignar_local.js — M2, pieza 4.7 (09/12/2026): «Mis tareas» con la asignación, en esta PC.
//
// El servidor es el de verdad (Controller_Inventario.js y Controller_Dashboard.js en Node con gas_falso.js) sobre un WMS
// inventado; la página es el Index.html de verdad en un Edge sin ventana, con lo que contestó ese servidor. Las personas,
// los conteos y los productos son INVENTADOS. Nada se lee de producción.
//
//   node pruebas_wms/manual/asignar_local.js                   las comprobaciones
//   node pruebas_wms/manual/asignar_local.js --fotos <carpeta> además guarda las fotos (fuera de git)
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { crearGas } = require('../gas_falso');
const { pagina, WMS } = require('./simulador');
const { abrirEdge, espera } = require('./edge');
const L = require(path.join(WMS, 'Turnos_Logica.js'));

const SALIDA = path.join(__dirname, 'salida');
const arg = (n) => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : ''; };
const plano = (x) => JSON.parse(JSON.stringify(x));

const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'Nivel'];
const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID', 'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot', 'Costo_Snapshot',
  'Conteo_Cajas', 'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja', 'Diferencia', 'Metadata_Ordenes',
  'Cantidad_Recibida_Logistica'];

/** El servidor de verdad sobre un WMS inventado: lo que contesta a quien opera la página. */
function servidor() {
  const archivos = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
  const gas = crearGas({ archivos });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo', '', ''],
    ['7', 'Contó el original', 'clave-7', '101', 'ALMACEN', true, 'conteo', '', ''],
    ['8', 'Operario 101', 'clave-8', '101', 'ALMACEN', true, 'conteo', '', 1],
    ['10', 'Encargado 101', 'clave-10', '101', 'ALMACEN', true, 'conteo', '', 3],
    ['21', 'Asistente 101', 'clave-21', '101', 'ALMACEN', true, 'conteo', '', 2]]);
  const hoy = new Date().toISOString().slice(0, 10) + ' 08:00:00';
  const fila = (id, tipo, ref, estado, asignado, padre) => [id, hoy, tipo, ref, '101', estado, asignado, 'Media', '', '', '', '', '', '', padre, '', ''];
  gas.hoja('WMS_Conteos_Header', [HEADER,
    fila('CIC-ORIGEN', 'Ciclico', 'Cíclico de prueba', 'Cerrado', '7', ''),
    fila('RCT-UNO', 'Recuento', 'Recuento de CIC-ORIGEN', 'Abierto', '', 'CIC-ORIGEN'),
    fila('RCT-MANDO', 'Recuento', 'Centro de mando · CAS-0001', 'Abierto', '8', 'CIC-ORIGEN'),
    fila('CIC-ABIERTO', 'Ciclico', 'Otro cíclico de prueba', 'Conteo Iniciado', '7', ''),
    fila('CIC-DEL-21', 'Ciclico', 'Cíclico del Asistente', 'Abierto', '21', '')]);
  const renglon = (id, conteo) => [id, conteo, "'A1", 'Producto de prueba', 'CAJAS', 0, 10, 25, '', '', 0, '', '', 1, 0, '[]', ''];
  gas.hoja('WMS_Conteos_Detalle', [DETALLE, renglon('o1', 'CIC-ORIGEN'), renglon('u1', 'RCT-UNO'), renglon('m1', 'RCT-MANDO'), renglon('a1', 'CIC-ABIERTO'),
    renglon('b1', 'CIC-DEL-21')]);
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  gas.sql = () => [];
  const cache = gas.ctx.CacheService.getScriptCache();
  const entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  const t21 = entrar('21'), t7 = entrar('7');
  const out = {
    antes21: plano(gas.ctx.obtenerMisConteos(t21, 'x', '', '45dias')),
    lista7: plano(gas.ctx.obtenerMisConteos(t7, 'x', '', '45dias')),
    personas: plano(gas.ctx.conteoPersonas(t21, 'RCT-UNO')),
    asignar: plano(gas.ctx.conteoAsignar(t21, 'RCT-UNO', '8')),
  };
  out.despues21 = plano(gas.ctx.obtenerMisConteos(t21, 'x', '', '45dias'));
  return out;
}

async function main() {
  const S = servidor();
  if (!S.personas.ok || !S.asignar.ok) throw new Error('el servidor de prueba no contestó lo esperado: ' + JSON.stringify([S.personas, S.asignar]));
  const carpetaFotos = arg('--fotos');
  fs.mkdirSync(SALIDA, { recursive: true });
  if (carpetaFotos) fs.mkdirSync(carpetaFotos, { recursive: true });
  const ARRANQUE = "nav('conteo'); await cargarMisTareas(); document.getElementById('nav-conteo').classList.add('nav-active');";
  const extra = `
    const ANTES = ${JSON.stringify(S.antes21)}, DESPUES = ${JSON.stringify(S.despues21)}, LISTA7 = ${JSON.stringify(S.lista7)};
    const PERSONAS = ${JSON.stringify(S.personas)}, ASIGNAR = ${JSON.stringify(S.asignar)};
    window.__asignadas = [];
    window.__abiertas = [];
    RESPUESTAS.obtenerMisConteos = (tok, uid) => (String(uid) === '7' ? LISTA7 : (window.__asignadas.length ? DESPUES : ANTES));
    RESPUESTAS.usuariosAdmPuedo = false;          // ninguno de los dos administra usuarios
    RESPUESTAS.conteoPersonas = () => PERSONAS;
    RESPUESTAS.conteoAsignar = (tok, id, p) => { window.__asignadas.push([id, p]); return ASIGNAR; };
    // Desde la 155 (M2, pieza 4.8) Mis tareas pide los cíclicos de hoy al abrir: aquí no hay lista, como antes de que
    // el cierre la arme. Lo de la caja lo prueba ciclicos_local.js.
    RESPUESTAS.ciclicosDelDia = () => ({ ok: true, hay: false, texto: 'La lista de hoy todavía no llega.', edificios: [] });`;
  const usuario21 = { id: '21', name: 'Persona Asistente', almacenes: ['101'], rol: 'ALMACEN', vistas: ['conteo', 'ciclico'], nivel: 2 };
  const usuario7 = { id: '7', name: 'Persona Que Contó', almacenes: ['101'], rol: 'ALMACEN', vistas: ['conteo', 'ciclico'], nivel: 0 };

  let bien = 0, mal = 0;
  const prueba = (nombre, cond, detalle) => {
    if (cond) { bien++; console.log('  ok     ' + nombre); } else { mal++; console.log('  MAL    ' + nombre + (detalle ? '  → ' + detalle : '')); }
  };
  const edge = await abrirEdge();
  const consolaLimpia = (desde) => edge.consola.slice(desde).filter((x) => x.indexOf('[WMS] Usuario') < 0);
  const foto = async (nombre) => {
    if (!carpetaFotos) return;
    const f = await edge.llamar('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync(path.join(carpetaFotos, nombre + '.png'), Buffer.from(f.data, 'base64'));
  };
  const tarjeta = (id) => `document.querySelector('[data-asignacion="${id}"]')`;
  try {
    await edge.llamar('Emulation.setDeviceMetricsOverride', { width: 1300, height: 800, deviceScaleFactor: 1, mobile: false });
    console.log('== Mis tareas del Asistente (nivel 2)');
    const f21 = path.join(SALIDA, 'asignar_21.html');
    fs.writeFileSync(f21, pagina({ usuario: usuario21, arranque: ARRANQUE }, { extra }));
    let desde = edge.consola.length;
    await edge.abrir(pathToFileURL(f21).href);
    const linea = (id) => edge.evaluar(`(function () { const e = ${tarjeta(id)}; return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null; })()`);
    prueba('4.7: la tarea por asignar lo dice y trae «Asignar»', (await linea('RCT-UNO')) === 'Por asignar Asignar', await linea('RCT-UNO'));
    prueba('4.7: la tuya dice «Tuya» y trae «Reasignar»', (await linea('CIC-DEL-21')) === 'Tuya Reasignar', await linea('CIC-DEL-21'));
    prueba('4.7: la de otra persona dice su número', (await linea('CIC-ABIERTO')) === 'Usuario 7 Reasignar', await linea('CIC-ABIERTO'));
    prueba('4.7: la del Centro de mando no se reasigna aquí', (await linea('RCT-MANDO')) === 'Usuario 8', await linea('RCT-MANDO'));
    const orden = await edge.evaluar("Array.from(document.querySelectorAll('#col-ciclicos [data-asignacion], #col-recuentos [data-asignacion]')).map(function (e) { return e.getAttribute('data-asignacion'); }).join(',')");
    prueba('4.7: primero las tuyas, después las por asignar', orden === 'CIC-DEL-21,CIC-ABIERTO,RCT-UNO,RCT-MANDO', orden);
    await foto('m2_47_mis_tareas');
    await edge.evaluar(`${tarjeta('RCT-UNO')}.querySelector('[data-asignar]').click()`);
    await espera(400);
    const cuadro = await edge.evaluar("(function () { const m = document.getElementById('modal-asignar-tarea'); return m ? { texto: m.innerText.replace(/\\s+/g, ' ').trim(), gente: Array.from(m.querySelectorAll('[data-persona]')).map(function (b) { return b.getAttribute('data-persona'); }) } : null; })()");
    prueba('4.7: «Asignar» abre el cuadro con la gente del almacén, sin quien contó el original', !!cuadro && cuadro.gente.join(',') === '1,8,10,21', JSON.stringify(cuadro));
    prueba('4.7: el cuadro dice por qué falta quien contó', !!cuadro && /No salen quienes contaron el original/.test(cuadro.texto), cuadro && cuadro.texto);
    prueba('4.7: tocar la tarjeta no la abre al tocar «Asignar»', (await edge.evaluar("document.getElementById('view-conteo') && !document.getElementById('view-conteo').classList.contains('hidden')")) === true);
    await foto('m2_47_cuadro');
    await edge.evaluar("document.querySelector('#modal-asignar-tarea [data-persona=\"8\"]').click()");
    await espera(700);
    prueba('4.7: asignar llama al servidor con la tarea y la persona', JSON.stringify(await edge.evaluar('window.__asignadas')) === '[["RCT-UNO","8"]]', JSON.stringify(await edge.evaluar('window.__asignadas')));
    prueba('4.7: el cuadro se cierra y la lista se vuelve a pintar con la persona', (await edge.evaluar("!document.getElementById('modal-asignar-tarea')")) && (await linea('RCT-UNO')) === 'Usuario 8 Reasignar', await linea('RCT-UNO'));
    prueba('4.7: la página del Asistente, sin un RD$', (await edge.evaluar("document.getElementById('view-conteo').innerText.indexOf('RD$') < 0")) === true);
    prueba('4.7: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

    console.log('== Mis tareas de quien contó el original (sin nivel)');
    const f7 = path.join(SALIDA, 'asignar_7.html');
    fs.writeFileSync(f7, pagina({ usuario: usuario7, arranque: ARRANQUE + " window.cargarDatosEjecucion = function () { window.__abiertas.push(Array.from(arguments)); };" }, { extra }));
    desde = edge.consola.length;
    await edge.abrir(pathToFileURL(f7).href);
    prueba('4.7: sin nivel no hay «Asignar»', (await edge.evaluar("document.querySelectorAll('[data-asignar]').length")) === 0);
    const aviso = await edge.evaluar("(function () { const c = document.querySelector('[data-asignacion=\"RCT-UNO\"]'); const a = c && c.parentElement.querySelector('[data-otra-persona]'); return a ? a.innerText.trim() : null; })()");
    prueba('4.7: el recuento de lo que contó dice que lo cuenta otra persona', aviso === 'Lo cuenta otra persona: tú contaste el original.', aviso);
    await foto('m2_47_quien_conto');
    await edge.evaluar("document.querySelector('[data-asignacion=\"RCT-UNO\"]').parentElement.click()");
    await espera(300);
    const abierta = await edge.evaluar('window.__abiertas');
    prueba('4.7: y se abre solo para leer', JSON.stringify(abierta) === JSON.stringify([['RCT-UNO', 'Recuento de CIC-ORIGEN', 'Abierto', true]]), JSON.stringify(abierta));
    prueba('4.7: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
  } finally {
    await edge.cerrar();
  }
  console.log(mal ? 'FALLARON ' + mal + ' de ' + (bien + mal) : 'TODO BIEN: ' + bien + ' comprobaciones');
  process.exitCode = mal ? 1 : 0;
}

main().catch((e) => { console.error(e); process.exitCode = 2; });
