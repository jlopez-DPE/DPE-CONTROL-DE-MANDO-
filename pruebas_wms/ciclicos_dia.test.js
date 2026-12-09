// ciclicos_dia.test.js — M2, pieza 4.8 (09/12/2026): los cíclicos del día.
//
// Lo que decidió quien opera el 09/12/2026 («a, a, a, a») y aquí se cuida:
//   1. La lista la arma el cierre (alertas, sensibles, A y B) y llega en centro_mando.json, parte «ciclicos».
//   2. Tope de 12 por edificio al día; el WMS salta lo que ya está en una tarea abierta suya (el 101 y el 102 son uno).
//   3. «Crear los cíclicos de hoy» crea las tareas por asignar, de hasta 6, una sola vez al día; cada una con su fila de
//      auditoría y un solo correo por todas.
//   4. Solo los niveles 2 a 5 y el Admin, en sus almacenes; la puerta lee la lista de su hoja, no la de la página.
// Los usuarios, las tareas y los productos son INVENTADOS aquí.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');
const L = require(path.resolve(__dirname, '..', 'WMS - CLON', 'Turnos_Logica.js'));

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const plano = (x) => (x === null || x === undefined ? null : JSON.parse(JSON.stringify(x)));
const leer = (f) => fs.readFileSync(path.join(WMS, f), 'utf8');

const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'Nivel'];
const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID',
  'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot',
  'Costo_Snapshot', 'Conteo_Cajas', 'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja',
  'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];
const NO_PUEDE = 'Los cíclicos del día son del Asistente y del Encargado de Almacén.';
const NO_LLEGA = 'La lista de hoy todavía no llega: la arma el cierre a primera hora.';
const DINERO = /monto|rd|costo|precio|valor|venta|riesgo/i;

const item = (codigo, motivo, detalle, ultimo) => ({ codigo, nombre: 'PRODUCTO ' + codigo, motivo, detalle, ultimo: ultimo || '' });

/** La lista de hoy como la publica el cierre. 101: 3 alertas, 2 sensibles y 15 A (más un repetido y uno de otro motivo). */
function planDe(fecha, cambios) {
  const a = [item('P01', 'alerta', 'Alerta: sobreventa', '2026-10-02'), item('P02', 'alerta', 'Alerta: saldo negativo'),
    item('P03', 'alerta', 'Alerta: existencia descuadrada'), item('P04', 'sensible', 'Sensible'), item('P05', 'sensible', 'Sensible')];
  for (let i = 6; i <= 20; i++) a.push(item('P' + String(i).padStart(2, '0'), 'clase_a', 'Clase A'));
  a.splice(7, 0, item('P06', 'clase_a', 'Clase A'), item('PX', 'otro', 'Otra cosa'));
  return Object.assign({
    version: 1, fecha, armado: fecha + ' 06:12:00', tope: 12, lote: 6, existencia_de: fecha, sensibles: 20,
    edificios: {
      101: { almacen: '101', lista: a, cuenta: {} },
      202: { almacen: '202', lista: [item('Q1', 'clase_b', 'Clase B', '2026-06-01'), item('Q2', 'sensible', 'Sensible')], cuenta: {} },
      203: { almacen: '203', lista: [], cuenta: {} },
    },
  }, cambios || {});
}

/**
 * Un WMS de prueba. En el 101: P03 está en un cíclico abierto, P07 en un recuento abierto del 102 (el mismo edificio), P04 en
 * un cíclico cerrado (no cuenta) y P05 en una recepción abierta (no cuenta: cuenta lo que llegó, no el estante).
 */
function wms(opciones) {
  const op = opciones || {};
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo,ciclico,monitor', '', ''],
    ['8', 'Operario 101', 'clave-8', '101', 'ALMACEN', true, 'conteo', '', 1],
    ['10', 'Encargado 101', 'clave-10', '101', 'ALMACEN', true, 'conteo', '', 3],
    ['21', 'Asistente 101', 'clave-21', '101', 'ALMACEN', true, 'conteo', 'a21@ejemplo.test', 2],
    ['9', 'Asistente 202', 'clave-9', '202', 'ALMACEN', true, 'conteo', '', 2],
    ['60', 'Directiva', 'clave-60', '101', 'ALMACEN', true, 'conteo', '', 6]]);
  const ayer = '2026-12-01 08:00:00';
  const fila = (id, tipo, ref, alm, estado, asignado) => [id, ayer, tipo, ref, alm, estado, asignado, 'Media', '', '', '', '', '', '', '', '', ''];
  gas.hoja('WMS_Conteos_Header', [HEADER,
    fila('CIC-ABIERTO', 'Ciclico', 'Otro cíclico', '101', 'Conteo Iniciado', '8'),
    fila('RCT-102', 'Recuento', 'Recuento del 102', '102', 'Abierto', ''),
    fila('CIC-CERRADO', 'Ciclico', 'Cíclico terminado', '101', 'Cerrado', '8'),
    fila('REC-ABIERTA', 'Recepcion', 'Compra', '101', 'Abierto', '8')]);
  const renglon = (id, conteo, art) => [id, conteo, "'" + art, 'Producto ' + art, 'CAJAS', 0, 10, 25, '', '', 0, '', '', 1, 0, '[]', ''];
  gas.hoja('WMS_Conteos_Detalle', [DETALLE, renglon('d1', 'CIC-ABIERTO', 'P03'), renglon('d2', 'RCT-102', 'P07'),
    renglon('d3', 'CIC-CERRADO', 'P04'), renglon('d4', 'REC-ABIERTA', 'P05')]);
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); gas.props.set('WS_URL_SIC', 'http://sic-de-prueba'); gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
  gas.consultas = [];
  // El SIC de mentira: solo sabe la unidad y el nombre de P01.
  gas.sql = (q) => { gas.consultas.push(q); return /TinvArticulos/.test(q) ? [{ ArticuloID: 'P01', UMB_Real: 'FARDOS', FactorReal: 1, MasterID: 'P01', MasterNombre: 'NOMBRE DEL SIC', MasterUMB: 'FARDOS' }] : []; };
  const cache = gas.ctx.CacheService.getScriptCache();
  const w = { gas, c: gas.ctx };
  w.hoy = gas.ctx._ciclicosHoy_();
  if (op.plan !== null) gas.ctx._mandoEscribirExtra_({ formato: 3, ciclicos: op.plan || planDe(w.hoy) });
  w.entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  w.encabezados = () => gas.hojas.get('WMS_Conteos_Header').v.slice(1).map((f) => Array.from(f).map((x) => String(x == null ? '' : x)));
  w.renglones = (id) => gas.hojas.get('WMS_Conteos_Detalle').v.filter((f) => f[1] === id).map((f) => Array.from(f));
  w.auditoria = () => {
    const h = gas.hojas.get('WMS_Auditoria');
    return h ? h.v.slice(1).map((f) => Array.from(f).map((x) => (Object.prototype.toString.call(x) === '[object Date]' ? 'fecha' : String(x == null ? '' : x)))) : [];
  };
  w.foto = () => JSON.stringify([gas.hojas.get('WMS_Conteos_Header').v, gas.hojas.get('WMS_Conteos_Detalle').v, w.auditoria(), gas.correos.length]);
  return w;
}

const ddmmaaaa = (iso) => iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4);

test('4.8 · solo los niveles 2 a 5 y el Admin, en sus almacenes; nada se escribe', () => {
  const w = wms();
  const antes = w.foto();
  for (const u of ['8', '60']) {
    const t = w.entrar(u);
    assert.deepStrictEqual(plano(w.c.ciclicosDelDia(t, '101')), { ok: false, error: NO_PUEDE }, 'nivel de ' + u);
    assert.deepStrictEqual(plano(w.c.crearCiclicosDelDia(t, '101')), { ok: false, error: NO_PUEDE }, 'nivel de ' + u);
  }
  const t9 = w.entrar('9');
  assert.throws(() => w.c.ciclicosDelDia(t9, '101'), /permiso/i, 'el Asistente del 202 no ve el 101');
  assert.throws(() => w.c.crearCiclicosDelDia(t9, '101'), /permiso/i, 'ni lo crea');
  assert.deepStrictEqual(plano(w.c.crearCiclicosDelDia(w.entrar('21'), '')), { ok: false, error: 'Elige el almacén en el menú: 101, 202 o 203.' });
  assert.throws(() => w.c.ciclicosDelDia('token-falso', '101'), /sesi/i);
  assert.strictEqual(w.foto(), antes, 'nada cambió');
});

test('4.8 · sin la lista de hoy no se enseña ni se crea nada (ni la de otro día)', () => {
  for (const plan of [null, planDe('2026-01-02')]) {
    const w = wms({ plan });
    const t = w.entrar('21');
    assert.deepStrictEqual(plano(w.c.ciclicosDelDia(t, '101')), { ok: true, hay: false, texto: NO_LLEGA, edificios: [] });
    const antes = w.foto();
    assert.deepStrictEqual(plano(w.c.crearCiclicosDelDia(t, '101')), { ok: false, error: NO_LLEGA });
    assert.strictEqual(w.foto(), antes);
  }
});

test('4.8 · la lista: las primeras 12 que no están en una tarea abierta (el 102 es el 101), sin repetir y sin montos', () => {
  const w = wms();
  const r = plano(w.c.ciclicosDelDia(w.entrar('21'), '101'));
  assert.deepStrictEqual([r.ok, r.hay, r.fecha, r.armado, r.tope, r.lote, r.edificios.length], [true, true, w.hoy, '06:12', 12, 6, 1]);
  const e = r.edificios[0];
  assert.deepStrictEqual(e.lista.map((i) => i.codigo), ['P01', 'P02', 'P04', 'P05', 'P06', 'P08', 'P09', 'P10', 'P11', 'P12', 'P13', 'P14'],
    'P03 (cíclico abierto) y P07 (recuento abierto del 102) no entran; P04 (cerrado) y P05 (recepción) sí; P06 una vez; PX no');
  assert.deepStrictEqual([e.edificio, e.almacen, e.yaEnTarea, e.tareas, e.creadas], ['101', '101', 2, 2, []]);
  assert.deepStrictEqual(e.cuenta, { alerta: 2, sensible: 2, clase_a: 8, clase_b: 0 });
  assert.deepStrictEqual(e.lista[0], { codigo: 'P01', nombre: 'PRODUCTO P01', motivo: 'alerta', detalle: 'Alerta: sobreventa', ultimo: '2026-10-02' });
  const llaves = JSON.stringify(r).match(/"([a-zA-Z_]+)":/g).map((x) => x.slice(1, -2));
  assert.ok(!llaves.some((k) => DINERO.test(k)), 'ninguna llave de dinero: ' + llaves.join(','));
  // El Admin sin almacén ve los tres, en orden; el 102 es el 101; el Asistente del 202 sin almacén, solo el suyo.
  const admin = plano(w.c.ciclicosDelDia(w.entrar('1'), ''));
  assert.deepStrictEqual(admin.edificios.map((x) => [x.edificio, x.lista.length, x.tareas]), [['101', 12, 2], ['202', 2, 1], ['203', 0, 0]]);
  assert.deepStrictEqual(plano(w.c.ciclicosDelDia(w.entrar('1'), '102')).edificios.map((x) => x.edificio), ['101']);
  assert.deepStrictEqual(plano(w.c.ciclicosDelDia(w.entrar('9'), '')).edificios.map((x) => x.edificio), ['202']);
});

test('4.8 · «Crear los cíclicos de hoy»: tareas por asignar de 6, con su auditoría y un solo correo; una sola vez al día', () => {
  const w = wms();
  const t21 = w.entrar('21');
  const correos = w.gas.correos.length;
  const r = plano(w.c.crearCiclicosDelDia(t21, '101'));
  assert.deepStrictEqual([r.ok, r.ids.length, r.productos, r.texto], [true, 2, 12, 'Listo: 2 tareas con 12 productos, por asignar.'], JSON.stringify(r));
  assert.ok(r.ids.every((id) => /^CIC-\d{8}-\d{6}-D[12]$/.test(id)), r.ids.join(','));
  const nuevas = w.encabezados().filter((f) => r.ids.includes(f[0]));
  const ref = 'Cíclicos del día ' + ddmmaaaa(w.hoy);
  assert.deepStrictEqual(nuevas.map((f) => [f[2], f[3], f[4], f[5], f[6]]),
    [['Ciclico', ref + ' · 1 de 2', '101', 'Abierto', ''], ['Ciclico', ref + ' · 2 de 2', '101', 'Abierto', '']], 'por asignar, en el 101');
  const d1 = w.renglones(r.ids[0]), d2 = w.renglones(r.ids[1]);
  assert.deepStrictEqual([d1.map((f) => f[2]), d2.map((f) => f[2])],
    [['P01', 'P02', 'P04', 'P05', 'P06', 'P08'], ['P09', 'P10', 'P11', 'P12', 'P13', 'P14']], 'la hoja guarda el código como texto');
  assert.deepStrictEqual(d1[0].slice(3, 6), ['NOMBRE DEL SIC', 'FARDOS', 0], 'el nombre y la unidad del SIC');
  assert.deepStrictEqual(d1[1].slice(3, 6), ['PRODUCTO P02', 'UNIDAD', 0], 'sin dato del SIC: el nombre de la lista y UNIDAD');
  assert.strictEqual(w.gas.consultas.filter((q) => /TinvArticulos/.test(q)).length, 1, 'una sola consulta al SIC');
  assert.deepStrictEqual(w.auditoria().filter((f) => f[2] === 'creacion'),
    r.ids.map((id) => ['fecha', '21', 'creacion', id, '', 'Tarea', '', '6 productos', 'Cíclicos del día', '']));
  assert.strictEqual(w.gas.correos.length, correos + 1, 'un solo correo por las dos tareas');
  const escrito = w.gas.escrituras.filter((x) => x.hoja === 'WMS_Conteos_Header' || x.hoja === 'WMS_Conteos_Detalle');
  assert.ok(escrito.length && escrito.every((x) => x.conCandado), 'todo dentro del candado');
  // Otra vez el mismo día: no crea otras, y la caja dice que ya están.
  const antes = w.foto();
  assert.deepStrictEqual(plano(w.c.crearCiclicosDelDia(w.entrar('10'), '101')), { ok: false, ya: true, error: 'Los cíclicos de hoy del 101 ya se crearon: 2 tareas.' });
  assert.strictEqual(w.foto(), antes, 'nada nuevo');
  const e = plano(w.c.ciclicosDelDia(t21, '101')).edificios[0];
  assert.deepStrictEqual([e.lista, e.creadas.map((t) => [t.id, t.estado, t.asignado, t.productos])],
    [[], r.ids.map((id) => [id, 'Abierto', '', 6])]);
  // Y en «Mis tareas» salen por asignar.
  const mis = plano(w.c.obtenerMisConteos(t21, '21', '101', '45dias'));
  assert.deepStrictEqual(mis.filter((t) => r.ids.includes(t.id)).map((t) => t.asignado || ''), ['', '']);
});

test('4.8 · dentro del candado se vuelve a mirar: si otra persona las creó mientras esperaba, no se duplican; candado ocupado no escribe', () => {
  const w = wms();
  const t21 = w.entrar('21'), t10 = w.entrar('10');
  let otra = null;
  w.gas.candado.alTomar = () => { otra = plano(w.c.crearCiclicosDelDia(t10, '101')); };
  const r = plano(w.c.crearCiclicosDelDia(t21, '101'));
  assert.strictEqual(otra.ok, true);
  assert.deepStrictEqual([r.ok, r.ya], [false, true], JSON.stringify(r));
  assert.strictEqual(w.encabezados().filter((f) => f[3].startsWith('Cíclicos del día')).length, 2, 'solo las dos de la otra persona');
  const w2 = wms();
  w2.gas.candado.ocupado = true;
  const antes = w2.foto();
  const o = plano(w2.c.crearCiclicosDelDia(w2.entrar('21'), '101'));
  assert.strictEqual(o.ok, false);
  assert.ok(o.error && !o.ya, JSON.stringify(o));
  assert.strictEqual(w2.foto(), antes);
});

test('4.8 · si el SIC no contesta (la unidad de cada producto), no se crea nada', () => {
  for (const sql of [() => [], () => { throw new Error('sin red'); }]) {
    const w = wms();
    w.gas.sql = sql;
    const antes = w.foto();
    assert.deepStrictEqual(plano(w.c.crearCiclicosDelDia(w.entrar('21'), '101')),
      { ok: false, error: 'No se pudo leer el SIC (la unidad de cada producto). Intenta de nuevo en un momento.' });
    assert.strictEqual(w.foto(), antes);
  }
  const v = wms();
  v.gas.props.delete('WS_URL_DPE'); v.gas.props.delete('WS_URL_SIC');
  assert.strictEqual(plano(v.c.crearCiclicosDelDia(v.entrar('21'), '101')).ok, false, 'sin la configuración del SIC tampoco (y no revienta)');
});

test('4.8 · el tope y el tamaño de la tarea son los del archivo; si todo está en tareas abiertas, lo dice', () => {
  const w = wms({ plan: null });
  w.c._mandoEscribirExtra_({ formato: 3, ciclicos: planDe(w.hoy, { tope: 3, lote: 2 }) });
  const r = plano(w.c.crearCiclicosDelDia(w.entrar('21'), '101'));
  assert.deepStrictEqual([r.ok, r.ids.length, r.productos], [true, 2, 3]);
  assert.deepStrictEqual(r.ids.map((id) => w.renglones(id).length), [2, 1]);
  assert.deepStrictEqual(w.encabezados().filter((f) => r.ids.includes(f[0])).map((f) => f[3].slice(-6)), ['1 de 2', '2 de 2']);
  const t9 = w.entrar('9');
  assert.strictEqual(plano(w.c.crearCiclicosDelDia(t9, '202')).ids.length, 1, 'el 202: dos productos, una tarea');
  // Todo lo de la lista ya en tareas abiertas.
  const v = wms({ plan: null });
  v.c._mandoEscribirExtra_({ formato: 3, ciclicos: planDe(v.hoy, { edificios: { 101: { lista: [item('P03', 'alerta', 'Alerta: sobreventa')] } } }) });
  assert.deepStrictEqual(plano(v.c.crearCiclicosDelDia(v.entrar('21'), '101')), { ok: false, error: 'Hoy no hay nada que contar en el 101: lo de la lista ya está en tareas abiertas.' });
});

test('4.8 · el cargador del Centro de mando guarda la parte «ciclicos» y la página tiene su caja', () => {
  const w = wms({ plan: null });
  const plan = planDe(w.hoy);
  const claves = plano(w.c._mandoEscribirExtra_({ formato: 3, ciclicos: plan, sensibles: [] }));
  assert.deepStrictEqual(claves, ['sensibles', 'ciclicos']);
  assert.deepStrictEqual(plano(w.c._mandoLeerExtra_().ciclicos), plan);
  const vista = leer('View_Tareas.html'), js = leer('JS_Tareas.html'), glob = leer('Global_JS.html');
  assert.ok(/<div id="ciclicos-hoy" class="hidden/.test(vista), 'la caja, escondida hasta que llegue');
  const carga = js.slice(js.indexOf('async function cargarMisTareas('), js.indexOf('function renderTareas('));
  assert.ok(carga.includes('cargarCiclicosHoy(almacenActivo);'), 'se carga con «Mis tareas», con el almacén del menú');
  assert.ok(js.includes("runGoogleScript('ciclicosDelDia', almacen)") && js.includes("runGoogleScript('crearCiclicosDelDia', almacen)"));
  assert.ok(js.includes('Crear los cíclicos de hoy') && js.includes('if (!puedoAsignarTareas())'), 'el botón, solo para quien puede');
  assert.ok(/ciclicosDelDia: 1, crearCiclicosDelDia: 1/.test(glob), 'las dos puertas en el envoltorio (con el token)');
  const caja = js.slice(js.indexOf('const CICLICOS_MOTIVO'), js.indexOf('function setFiltroTiempo('));
  assert.ok(!/monto|RD\$|costo|precio/i.test(caja), 'la caja no habla de dinero');
});
