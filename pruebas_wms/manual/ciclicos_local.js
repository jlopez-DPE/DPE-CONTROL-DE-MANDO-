// ciclicos_local.js — M2, pieza 4.8 (09/12/2026): «Los cíclicos de hoy» en «Mis tareas», en esta PC.
//
// El servidor es el de verdad (Controller_Ciclicos.js, Controller_Mando.js y Controller_Dashboard.js en Node con
// gas_falso.js) sobre un WMS inventado con la lista de hoy que publicaría el cierre; la página es el Index.html de verdad en
// un Edge sin ventana, con lo que contestó ese servidor. Las personas, las tareas y los productos son INVENTADOS. Nada se
// lee de producción.
//
//   node pruebas_wms/manual/ciclicos_local.js                   las comprobaciones
//   node pruebas_wms/manual/ciclicos_local.js --fotos <carpeta> además guarda las fotos (fuera de git)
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

const item = (codigo, motivo, detalle, ultimo) => ({ codigo, nombre: 'PRODUCTO DE PRUEBA ' + codigo, motivo, detalle, ultimo: ultimo || '' });

/** El servidor de verdad sobre un WMS inventado: lo que contesta antes y después de «Crear los cíclicos de hoy». */
function servidor(conLista) {
  const archivos = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
  const gas = crearGas({ archivos });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo', '', ''],
    ['8', 'Operario 101', 'clave-8', '101', 'ALMACEN', true, 'conteo', '', 1],
    ['21', 'Asistente 101', 'clave-21', '101', 'ALMACEN', true, 'conteo', '', 2]]);
  const ayer = '2026-12-01 08:00:00';
  gas.hoja('WMS_Conteos_Header', [HEADER, ['CIC-ABIERTO', ayer, 'Ciclico', 'Otro cíclico de prueba', '101', 'Conteo Iniciado', '8', 'Media', '', '', '', '', '', '', '', '', '']]);
  gas.hoja('WMS_Conteos_Detalle', [DETALLE, ['a1', 'CIC-ABIERTO', "'P03", 'Producto de prueba', 'CAJAS', 0, 10, 25, '', '', 0, '', '', 1, 0, '[]', '']]);
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); gas.props.set('WS_URL_SIC', 'http://sic-de-prueba'); gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
  // El SIC de mentira: la unidad de cada producto (sin ella no se crea nada).
  gas.sql = (q) => (/TinvArticulos/.test(q) ? (q.match(/'P\d\d'/g) || []).map((c) => ({ ArticuloID: c.slice(1, -1), UMB_Real: 'CAJAS', FactorReal: 1, MasterID: c.slice(1, -1), MasterNombre: '', MasterUMB: 'CAJAS' })) : []);
  const hoy = gas.ctx._ciclicosHoy_();
  if (conLista) {
    const lista = [item('P01', 'alerta', 'Alerta: sobreventa', '2026-10-02'), item('P02', 'alerta', 'Alerta: saldo negativo'),
      item('P03', 'alerta', 'Alerta: existencia descuadrada'), item('P04', 'sensible', 'Sensible', '2026-11-20'), item('P05', 'sensible', 'Sensible')];
    for (let i = 6; i <= 16; i++) lista.push(item('P' + String(i).padStart(2, '0'), i < 14 ? 'clase_a' : 'clase_b', i < 14 ? 'Clase A' : 'Clase B'));
    gas.ctx._mandoEscribirExtra_({ formato: 3, ciclicos: { version: 1, fecha: hoy, armado: hoy + ' 06:12:00', tope: 12, lote: 6, edificios: { 101: { almacen: '101', lista } } } });
  }
  const cache = gas.ctx.CacheService.getScriptCache();
  const entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  const t21 = entrar('21');
  const out = { antes: plano(gas.ctx.ciclicosDelDia(t21, '101')), misAntes: plano(gas.ctx.obtenerMisConteos(t21, 'x', '101', '45dias')),
                nivel1: plano(gas.ctx.ciclicosDelDia(entrar('8'), '101')) };
  if (conLista) {
    out.crear = plano(gas.ctx.crearCiclicosDelDia(t21, '101'));
    out.despues = plano(gas.ctx.ciclicosDelDia(t21, '101'));
    out.misDespues = plano(gas.ctx.obtenerMisConteos(t21, 'x', '101', '45dias'));
  }
  return out;
}

async function main() {
  const S = servidor(true), N = servidor(false);
  if (!S.antes.ok || !S.antes.hay || !S.crear.ok || S.nivel1.ok || N.antes.hay) throw new Error('el servidor de prueba no contestó lo esperado: ' + JSON.stringify([S.antes.ok, S.antes.hay, S.crear, S.nivel1, N.antes]));
  const carpetaFotos = arg('--fotos');
  fs.mkdirSync(SALIDA, { recursive: true });
  if (carpetaFotos) fs.mkdirSync(carpetaFotos, { recursive: true });
  const ARRANQUE = "nav('conteo'); await cargarMisTareas(); document.getElementById('nav-conteo').classList.add('nav-active');";
  const extra = (srv) => `
    const C_ANTES = ${JSON.stringify(srv.antes)}, C_DESPUES = ${JSON.stringify(srv.despues || null)}, CREAR = ${JSON.stringify(srv.crear || null)};
    const MIS_ANTES = ${JSON.stringify(srv.misAntes)}, MIS_DESPUES = ${JSON.stringify(srv.misDespues || null)};
    window.__pedidos = [];
    window.__creados = [];
    RESPUESTAS.usuariosAdmPuedo = false;
    RESPUESTAS.ciclicosDelDia = (tok, alm) => { window.__pedidos.push(alm); return window.__creados.length ? C_DESPUES : C_ANTES; };
    RESPUESTAS.crearCiclicosDelDia = (tok, alm) => { window.__creados.push(alm); return CREAR; };
    RESPUESTAS.obtenerMisConteos = () => (window.__creados.length ? MIS_DESPUES : MIS_ANTES);`;
  const usuario21 = { id: '21', name: 'Persona Asistente', almacenes: ['101'], rol: 'ALMACEN', vistas: ['conteo', 'ciclico'], nivel: 2 };
  const usuario8 = { id: '8', name: 'Persona Operaria', almacenes: ['101'], rol: 'ALMACEN', vistas: ['conteo', 'ciclico'], nivel: 1 };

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
  const texto = (sel) => edge.evaluar(`(function () { const e = document.querySelector(${JSON.stringify(sel)}); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null; })()`);
  try {
    await edge.llamar('Emulation.setDeviceMetricsOverride', { width: 1300, height: 860, deviceScaleFactor: 1, mobile: false });
    console.log('== Mis tareas del Asistente (nivel 2), con la lista de hoy');
    const f21 = path.join(SALIDA, 'ciclicos_21.html');
    fs.writeFileSync(f21, pagina({ usuario: usuario21, arranque: ARRANQUE }, { extra: extra(S) }));
    let desde = edge.consola.length;
    await edge.abrir(pathToFileURL(f21).href);
    await espera(300);
    const caja = await texto('[data-ciclicos="101"]');
    prueba('4.8: la caja dice cuántos y por qué, con el almacén del menú',
      !!caja && caja.indexOf('Los cíclicos de hoy · Almacén 101: 12 productos (2 con alerta, 2 sensibles, 8 clase A)') === 0, caja);
    const pedidos = await edge.evaluar('window.__pedidos');      // el arranque del banco carga «Mis tareas» dos veces
    prueba('4.8: la página pidió la lista del 101 (el del menú)', pedidos.length >= 1 && pedidos.every((a) => a === '101'), JSON.stringify(pedidos));
    prueba('4.8: dice cuántas tareas salen y que se asignan después', !!caja && /Salen 2 tareas por asignar\. Después se asignan aquí abajo/.test(caja), caja);
    prueba('4.8: un botón, «Crear los cíclicos de hoy»', (await texto('[data-crear-ciclicos="101"]')) === 'Crear los cíclicos de hoy');
    prueba('4.8: la lista va cerrada', (await edge.evaluar("document.querySelector('[data-ciclicos=\"101\"] details').open")) === false);
    await foto('m2_48_caja');
    await edge.evaluar("document.querySelector('[data-ciclicos=\"101\"] details').open = true");
    await espera(200);
    const filas = await edge.evaluar("Array.from(document.querySelectorAll('[data-ciclico-producto]')).map(function (e) { return e.getAttribute('data-ciclico-producto') + ' | ' + e.innerText.replace(/\\s+/g, ' ').trim(); })");
    prueba('4.8: «Ver la lista» trae las 12, sin la que ya está en una tarea abierta', filas.length === 12 && filas.every((f) => !f.startsWith('P03 ')), JSON.stringify(filas.map((f) => f.slice(0, 3))));
    prueba('4.8: cada una dice su motivo y cuándo se contó', filas[0] === 'P01 | PRODUCTO DE PRUEBA P01 Alerta: sobreventa · contado el 02/10'
      && filas[1] === 'P02 | PRODUCTO DE PRUEBA P02 Alerta: saldo negativo · nunca contado', filas.slice(0, 2).join(' / '));
    await foto('m2_48_lista');
    await edge.evaluar("document.querySelector('[data-crear-ciclicos=\"101\"]').click()");
    await espera(800);
    prueba('4.8: el botón llama al servidor una vez, con el almacén', JSON.stringify(await edge.evaluar('window.__creados')) === '["101"]', JSON.stringify(await edge.evaluar('window.__creados')));
    const despues = await texto('[data-ciclicos="101"]');
    prueba('4.8: después, la caja dice que ya están creados y dónde', despues === 'Los cíclicos de hoy · Almacén 101: ya están creados, 2 tareas. Están en la columna Cíclicos.', despues);
    const nuevas = await edge.evaluar(`(function () { return ${JSON.stringify(S.crear.ids)}.map(function (id) { const e = document.querySelector('[data-asignacion="' + id + '"]'); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null; }); })()`);
    prueba('4.8: las dos tareas salen en «Mis tareas» por asignar, con «Asignar»', nuevas.every((x) => x === 'Por asignar Asignar'), JSON.stringify(nuevas));
    await foto('m2_48_creados');
    prueba('4.8: la página, sin un RD$', (await edge.evaluar("document.getElementById('view-conteo').innerText.indexOf('RD$') < 0")) === true);
    prueba('4.8: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

    console.log('== Sin la lista de hoy');
    const fN = path.join(SALIDA, 'ciclicos_sin_lista.html');
    fs.writeFileSync(fN, pagina({ usuario: usuario21, arranque: ARRANQUE }, { extra: extra(N) }));
    desde = edge.consola.length;
    await edge.abrir(pathToFileURL(fN).href);
    await espera(300);
    const no = await texto('[data-ciclicos-no-llega]');
    prueba('4.8: sin la lista de hoy lo dice en una línea y no hay botón', no === 'La lista de hoy todavía no llega: la arma el cierre a primera hora.'
      && (await edge.evaluar("document.querySelectorAll('[data-crear-ciclicos]').length")) === 0, no);
    prueba('4.8: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));

    console.log('== Mis tareas de un operario (nivel 1)');
    const f8 = path.join(SALIDA, 'ciclicos_8.html');
    fs.writeFileSync(f8, pagina({ usuario: usuario8, arranque: ARRANQUE }, { extra: extra(S) }));
    desde = edge.consola.length;
    await edge.abrir(pathToFileURL(f8).href);
    await espera(300);
    prueba('4.8: el nivel 1 no ve la caja ni pide la lista', (await edge.evaluar("document.getElementById('ciclicos-hoy').classList.contains('hidden') && document.getElementById('ciclicos-hoy').innerHTML === ''")) === true
      && JSON.stringify(await edge.evaluar('window.__pedidos')) === '[]', JSON.stringify(await edge.evaluar('window.__pedidos')));
    prueba('4.8: la consola de la página, limpia', consolaLimpia(desde).length === 0, consolaLimpia(desde).slice(0, 3).join(' | '));
  } finally {
    await edge.cerrar();
  }
  console.log(mal ? 'FALLARON ' + mal + ' de ' + (bien + mal) : 'TODO BIEN: ' + bien + ' comprobaciones');
  process.exitCode = mal ? 1 : 0;
}

main().catch((e) => { console.error(e); process.exitCode = 2; });
