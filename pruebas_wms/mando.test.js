// mando.test.js — El Centro de mando en el servidor (Controller_Mando.js), M1 «Ver», 25/11/2026.
//
// Corre Auth.js, Controller_Usuarios.js, Controller_Exportador.js y Controller_Mando.js de verdad con un Apps Script de
// mentira. Los usuarios y los casos son INVENTADOS aquí: nunca se carga la hoja real ni el archivo real del cierre.
//
// Qué cuidan (la lista de cierre de M1):
//   - sin token, toda función mando* no devuelve nada; con el token de otro almacén no llegan casos ajenos;
//   - a un nivel 3 no le llega ningún monto ni los topes de firma (se revisa el objeto devuelto, entero);
//   - un usuario sin nivel no abre la portada; los niveles 1 y 2 tampoco; el Admin abre las cinco, en lectura;
//   - el cargador: archivo bueno, roto, de otra versión y más viejo (se queda con lo último bueno y lo anota);
//   - con un dato de más de una hora, la portada lo avisa;
//   - las hojas nuevas no salen en la copia que va al cierre, y la columna «Nivel» queda al final de WMS_Usuarios.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');

const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'CorreoAcceso', 'EmpleadoSIC', 'Nivel'];
const T0 = Date.parse('2026-11-25T15:00:00Z');       // las 11:00 a. m. en Santo Domingo
const MIN = 60000;
const LINEA_BASE = JSON.parse(fs.readFileSync(path.resolve(__dirname, '..', 'cierre_semanal', 'mando_linea_base.json'), 'utf8'));
const MONTOS = [7913.25, 41207.5, 18944.75, 12861.4, 3305785.59, 911.11, 60333.3, 2222.2, 5555.5, 1234.56];
const TOPES = [5000, 25000];

/** Un caso de mentira, con la forma que publica el cierre (cierre_semanal/mando.py). */
function caso(id, edificio, area, mas) {
  return Object.assign({ id, regla: 'R12', tipo: 'CONTEO SIN REFLEJO EN ERP', que: 'Conteo con diferencia que no llegó al SIC', edificio, almacen: edificio === 'sin' ? null : Number(edificio),
    area, ref: 'Cíclico CIC-' + id, producto: 'PRODUCTO DE PRUEBA ' + id, productos: 1, dif: -3, detectado: '2026-11-20 09:00', horas: 72, plazo: '2026-12-01 09:00', vence_en: 4,
    vencido: false, rezago: false, critico: false, naturaleza: 'perdida', monto: 1000, en_espera_de: '', nivel_actual: 3, con_responsable: false }, mas || {});
}
const CASOS = [
  caso('a203-hoy', '203', 'Inventario', { vence_en: 0, critico: true, monto: MONTOS[0] }),
  caso('a203-venc', '203', 'Inventario', { vencido: true, vence_en: -2, horas: 220, monto: MONTOS[5] }),
  caso('a203-man', '203', 'Logística', { vence_en: 1, naturaleza: 'por_cerrar', monto: MONTOS[7], que: 'Compra sin recepción en el WMS', regla: 'R04', productos: 3 }),
  caso('a203-rez', '203', 'Inventario', { vencido: true, rezago: true, vence_en: -9, horas: 400, critico: true, monto: MONTOS[8] }),
  caso('a203-rez2', '203', 'Sistemas', { vencido: true, rezago: true, vence_en: -12, horas: 470, monto: 0, naturaleza: 'otro', dif: null }),
  caso('b101-venc', '101', 'Logística', { vencido: true, vence_en: -1, horas: 190, critico: true, naturaleza: 'por_cerrar', monto: MONTOS[1], almacen: 102 }),
  caso('b101-dia', '101', 'Facturación', { vence_en: 5, monto: MONTOS[9] }),
  caso('c202-venc', '202', 'Inventario', { vencido: true, vence_en: -3, horas: 230, critico: true, monto: MONTOS[2] }),
  caso('c202-dia', '202', 'Despacho', { vence_en: 2, naturaleza: 'por_cerrar', monto: MONTOS[3] }),
  caso('Xc202-esp', '202', 'Logística', { horas: 900, vence_en: -30, naturaleza: 'por_cerrar', monto: MONTOS[4], en_espera_de: 'Compras del 202 sin recepción en el WMS', detectado: '2026-10-02 10:00', regla: 'R04' }),
  caso('Xc202-esp2', '202', 'Logística', { horas: 800, vence_en: -28, naturaleza: 'por_cerrar', monto: 100, en_espera_de: 'Compras del 202 sin recepción en el WMS', detectado: '2026-10-20 10:00', regla: 'R04' }),
  caso('z-sin', 'sin', 'Inventario', { vencido: true, rezago: true, vence_en: -20, horas: 650, naturaleza: 'por_cerrar', monto: MONTOS[6] }),
];
function kpiDe(casos, cerrados) {
  const vivos = casos.filter((c) => !c.en_espera_de), espera = casos.filter((c) => c.en_espera_de), suma = (l) => Math.round(l.reduce((s, c) => s + c.monto, 0) * 100) / 100;
  const per = vivos.filter((c) => c.naturaleza === 'perdida'), cer = vivos.filter((c) => c.naturaleza === 'por_cerrar');
  // «Críticos vencidos» no cuenta el rezago (25/11/2026). `cerrados`: los casos de la tanda del rezago que ya se cerraron; sin fecha de arranque no hay tanda.
  const rezago = vivos.filter((c) => c.rezago).length, hayTanda = cerrados !== undefined && cerrados !== null;
  return { abiertos: vivos.length, criticos: vivos.filter((c) => c.critico).length, vencidos: vivos.filter((c) => c.vencido).length,
    criticos_vencidos: vivos.filter((c) => c.vencido && c.critico && !c.rezago).length, rezago, rezago_criticos: vivos.filter((c) => c.rezago && c.critico).length,
    tanda_total: hayTanda ? rezago + cerrados : 0, tanda_cerrados: hayTanda ? cerrados : 0,
    del_dia: vivos.filter((c) => !c.rezago).length, perdida_casos: per.length, perdida_rd: suma(per), por_cerrar_casos: cer.length, por_cerrar_rd: suma(cer),
    con_responsable: vivos.filter((c) => c.con_responsable).length, en_espera_casos: espera.length, en_espera_rd: suma(espera) };
}
/** El archivo del cierre, de mentira: `horaMs` es la hora de la revisión. */
function archivo(horaMs, mas) {
  const local = new Date(horaMs - 4 * 3600000).toISOString().replace('T', ' ').substring(0, 19), casos = (mas && mas.casos) || CASOS;
  const tanda = mas && mas.tanda;              // {edificio: casos de la tanda ya cerrados}: como si el cierre tuviera fecha de arranque
  const kpi = { todos: kpiDe(casos, tanda ? Object.keys(tanda).reduce((s, e) => s + tanda[e], 0) : undefined) };
  ['101', '202', '203', 'sin'].forEach((e) => { kpi[e] = kpiDe(casos.filter((c) => c.edificio === e), tanda ? (tanda[e] || 0) : undefined); });
  return Object.assign({
    formato: 2, generado: local, generado_ms: horaMs, revision: { ejecucion: 3901, hora: local, hora_ms: horaMs, cada_min: 30 }, fecha_arranque: '', plazo_dias: 7, rezago_dias: 10,
    edificios: [{ id: '101', nombre: '101 y 102', almacenes: [101, 102] }, { id: '202', nombre: '202', almacenes: [202] }, { id: '203', nombre: '203', almacenes: [203] }, { id: 'sin', nombre: 'Sin almacén', almacenes: [] }],
    areas: ['Despacho', 'Facturación', 'Inventario', 'Logística', 'Sistemas'], casos, kpi_edificio: kpi,
    movimiento: { desde: '2026-11-23', hasta: '2026-11-24', siguen: { '203': 2, '101': 1 }, siguen_criticos: { '203': 1 },
      dias: [{ dia: '2026-11-23', nacen: { '203': 4, '101': 3, '202': 1 }, nacen_criticos: { '203': 2 }, cierran: { '203': 5, '101': 1 } },
             { dia: '2026-11-24', nacen: { '203': 2 }, nacen_criticos: {}, cierran: {} }] },
    repartir: [], montos: { topes: TOPES, edificio: {}, perdida: {} }, linea_base: LINEA_BASE,
  }, (mas && mas.cabecera) || {});
}

const SELLO = '2026-11-25 09:40:00 abc1234';      // el sello de la subida de mentira: de cuándo es el código que corre

function wms(o) {
  o = o || {};
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Auditoria.js', 'Controller_Usuarios.js', 'Controller_Exportador.js', 'Controller_Mando.js'] });
  const u = (id, nombre, almacenes, rol, nivel, activo) => [id, nombre, 'clave-de-prueba-' + id, almacenes, rol, activo !== false, 'conteo', '', '', '', nivel];
  const hoja = gas.hoja('WMS_Usuarios', [CABECERA,
    u('1', 'Admin Uno', '101,102,202,203', 'ADMIN', ''), u('2', 'Admin Dos', '101,102,202,203', 'ADMIN', 6), u('5', 'Otro Admin', '101', 'ADMIN', ''),
    u('10', 'Operario', '203', 'ALMACEN', 1), u('20', 'Asistente', '203', 'ALMACEN', 2), u('30', 'Encargado del 203', '203', 'ALMACEN', 3), u('31', 'Encargado del 101', 101102, 'ALMACEN', 3),
    u('32', 'Encargado sin almacén', '', 'ALMACEN', 3), u('42', 'Coordinador sin almacén', '', 'GERENCIA', 4),
    u('40', 'Coordinador', '101,102,202,203', 'GERENCIA', 4), u('41', 'Coordinador de dos', '202,203', 'GERENCIA', 4), u('50', 'Sucursal 202', '202', 'GERENCIA', 5),
    u('60', 'Directiva', '101', 'GERENCIA', 6), u('70', 'Sin nivel', '203', 'ALMACEN', ''), u('71', 'Inactivo', '203', 'ALMACEN', 3, false), u('72', 'Nivel raro', '203', 'ALMACEN', 9),
  ].map((f) => (o.sinColumnaNivel ? f.slice(0, -1) : f)));
  gas.props.set('WS_URL_DPE', 'ws-dpe');
  gas.props.set('WS_URL_SIC', 'ws-opt');
  const w = { gas, hoja, ahora: T0 };
  gas.reloj = () => w.ahora;
  gas.ctx.__ahora = () => w.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  gas.correr("WMS_SELLO = '" + SELLO + "'");            // lo que en el WMS de verdad trae WMS_Sello.js
  const cache = gas.ctx.CacheService.getScriptCache();
  hoja.v.slice(1).forEach((f) => cache.put('wms_tok_t' + f[0], JSON.stringify({ id: String(f[0]), verMoneda: true, verIA: false, almacenes: [] }), 21600));
  const raiz = new gas.drive.Carpeta('WMS instantaneas', null);
  gas.props.set('EXPORT_FOLDER_ID', raiz.getId());
  w.carpeta = o.sinSubcarpeta ? null : raiz.createFolder('centro_mando');
  w.dejar = (contenido) => {                       // el cierre deja un archivo nuevo (como Drive: otro archivo con el mismo nombre)
    w.carpeta.archivos().forEach((f) => f.setTrashed(true));
    return w.carpeta.createFile('centro_mando.json', typeof contenido === 'string' ? contenido : JSON.stringify(contenido), 'application/json');
  };
  w.c = (nombre, ...args) => { const r = gas.ctx[nombre](...args); return r === undefined || r === null ? null : JSON.parse(JSON.stringify(r)); };
  w.cargar = () => gas.ctx._mandoCargar_();
  w.portada = (tok, vista, edificio) => w.c('mandoPortada', tok, vista, edificio);
  w.estado = () => JSON.parse(gas.props.get('MANDO_ESTADO') || '{}');
  w.filas = (nombre) => { const h = gas.hojas.get(nombre); return h ? h.v.filter((r, i) => i > 0 && r.some((x) => x !== '' && x !== undefined)) : []; };
  if (o.cargado !== false && w.carpeta) { w.dejar(archivo(T0 - 10 * MIN)); w.cargar(); }
  return w;
}
/** Todo lo que hay dentro de un objeto: [ruta, valor] de cada hoja del árbol. */
function hojasDe(o, ruta, out) {
  out = out || [];
  if (o && typeof o === 'object') Object.keys(o).forEach((k) => hojasDe(o[k], (ruta ? ruta + '.' : '') + k, out)); else out.push([ruta, o]);
  return out;
}
const LLAVE_DINERO = /monto|(^|[._])rd($|[._])|tope|perdida|por_cerrar|naturaleza|dinero|faltantes|sobrantes|meses/i;
function sinDinero(r, mensaje) {
  const texto = JSON.stringify(r);
  hojasDe(r).forEach(([ruta, v]) => {
    assert.ok(!LLAVE_DINERO.test(ruta), mensaje + ': trae la llave «' + ruta + '»');
    assert.ok(!(typeof v === 'string' && /RD\$/i.test(v)), mensaje + ': trae un texto con RD$ en «' + ruta + '»');
  });
  MONTOS.concat(TOPES).forEach((m) => assert.ok(texto.indexOf(String(m)) < 0 && texto.indexOf(String(Math.round(m))) < 0, mensaje + ': trae el monto ' + m));
}
const ids = (casos) => casos.map((c) => c.id).sort();

// ── El cargador ─────────────────────────────────────────────────────────────

test('el cargador guarda el archivo del cierre en WMS_Alertas y WMS_KPI_Diario, y anota la hora del dato', () => {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN));
  const r = w.cargar();
  assert.deepStrictEqual([r.ok, r.nuevo], [true, true]);
  assert.match(r.texto, /Cargada la revisión de las 10:50: 12 casos/);
  const casos = w.gas.hojas.get('WMS_Alertas');
  assert.deepStrictEqual(Array.from(casos.v[0]), Array.from(w.gas.ctx.MANDO_COL_CASOS), 'la primera fila es la cabecera');
  assert.strictEqual(w.filas('WMS_Alertas').length, 12, 'un renglón por caso');
  const f = casos.v.find((x) => x[0] === 'a203-hoy');
  assert.deepStrictEqual([f[4], f[5], f[11], f[13], f[15], f[17], f[19]], ['203', 203, '2026-11-20 09:00', '2026-12-01 09:00', false, true, MONTOS[0]],
    'el edificio y las fechas quedan como texto; el almacén y el monto, como número; lo demás, sí o no');
  assert.deepStrictEqual(Array.from(w.gas.hojas.get('WMS_KPI_Diario').v[0]), Array.from(w.gas.ctx.MANDO_COL_KPI));
  const e = w.estado();
  assert.deepStrictEqual([e.formato, e.hora, e.hora_ms, e.ejecucion, e.fecha, e.casos, e.falla, e.cargado_ms], [2, '2026-11-25 10:50:00', T0 - 10 * MIN, 3901, '2026-11-25', 12, '', T0]);
  assert.deepStrictEqual(e.topes, TOPES);
  assert.deepStrictEqual(e.edificios.map((x) => x.nombre), ['101 y 102', '202', '203', 'Sin almacén']);
});

test('sin archivo nuevo no vuelve a escribir; con uno nuevo, reemplaza los casos sin dejar renglones viejos', () => {
  const w = wms();
  assert.deepStrictEqual([w.cargar().nuevo, w.cargar().texto], [false, 'Sin archivo nuevo desde la última carga.']);
  w.ahora = T0 + 30 * MIN;
  w.dejar(archivo(T0 + 20 * MIN, { casos: CASOS.slice(0, 3) }));
  assert.strictEqual(w.cargar().nuevo, true);
  assert.strictEqual(w.filas('WMS_Alertas').length, 3, 'los 9 casos que ya no vienen se borran de la hoja');
  assert.strictEqual(w.estado().casos, 3);
  assert.strictEqual(w.portada('t1', 'repartir').cuenta.abiertos, 3);
});

test('un archivo roto, de otra versión o más viejo no se carga: se queda lo último bueno y queda anotado', () => {
  const w = wms();
  const bueno = JSON.stringify(w.gas.hojas.get('WMS_Alertas').v), horaBuena = w.estado().hora_ms;
  const intentar = (contenido, patron, mensaje) => {
    w.ahora += 5 * MIN;
    w.dejar(contenido);
    const r = w.cargar();
    assert.deepStrictEqual([r.ok, r.nuevo], [false, false], mensaje);
    assert.match(w.estado().falla, patron, mensaje);
    assert.strictEqual(JSON.stringify(w.gas.hojas.get('WMS_Alertas').v), bueno, mensaje + ': la hoja no se toca');
    assert.strictEqual(w.estado().hora_ms, horaBuena, mensaje + ': la hora del dato sigue siendo la de lo último bueno');
    assert.match(w.cargar().texto, /sigue siendo el que no se pudo cargar/, mensaje + ': no se vuelve a leer el mismo archivo malo');
  };
  intentar('{"formato": 2, "casos": [', /llegó roto/, 'cortado a la mitad');
  intentar('', /llegó roto/, 'vacío');
  intentar(archivo(T0 + 30 * MIN, { cabecera: { formato: 1 } }), /otra versión de formato \(trae la 1 y este WMS entiende la 2\)/, 'de la versión anterior (contaba el rezago en los críticos vencidos)');
  intentar(archivo(T0 + 30 * MIN, { cabecera: { formato: 3 } }), /otra versión de formato \(trae la 3 y este WMS entiende la 2\)/, 'de una versión que todavía no existe');
  intentar(Object.assign(archivo(T0 + 30 * MIN), { kpi_edificio: undefined }), /le faltan bloques/, 'sin un bloque');
  intentar(archivo(T0 + 30 * MIN, { casos: [caso('', '203', 'Inventario')] }), /un caso sin número o sin texto/, 'con un caso sin número');
  const enorme = archivo(T0 + 30 * MIN);
  enorme.movimiento.dias = Array.from({ length: 400 }, (_, i) => ({ dia: 'dia-' + i, nacen: { '203': 1, '101': 1 }, nacen_criticos: {}, cierran: {} }));
  intentar(enorme, /más indicadores \(\d+\) de los que este WMS lee \(900\)/, 'con más indicadores de los que la portada lee');
  intentar(archivo(T0 - 3 * 60 * MIN), /más vieja que la que ya está cargada/, 'de una revisión anterior');
  const p = w.portada('t1', 'repartir');
  assert.match(p.dato.falla, /más vieja/, 'el Admin ve por qué no se cargó');
  assert.strictEqual(w.portada('t30').dato.falla, undefined, 'los demás, no');
  w.ahora += 5 * MIN;
  w.dejar(archivo(T0 + 60 * MIN));
  assert.strictEqual(w.cargar().nuevo, true, 'el siguiente archivo bueno se carga');
  assert.strictEqual(w.estado().falla, '');
});

test('sin carpeta o sin archivo no se cae: lo anota', () => {
  const w = wms({ sinSubcarpeta: true });
  assert.match(w.cargar().texto, /no existe la subcarpeta «centro_mando»/);
  assert.strictEqual(w.portada('t1').sinDatos, true);
  assert.strictEqual(w.portada('t1').cargador, undefined, 'la portada no trae el cargador, ni para el Admin: se pide desde «Mantenimiento»');
  assert.match(w.c('mandoAdmin', 't1', 'estado').cargador.falla, /subcarpeta/);
  const v = wms({ cargado: false });
  assert.match(v.cargar().texto, /no hay ningún centro_mando\.json/);
  assert.deepStrictEqual([v.portada('t30').ok, v.portada('t30').sinDatos, v.portada('t30').cargador], [true, true, undefined], 'sin datos, la portada lo dice');
});

test('la carpeta también se puede dar por su propiedad (MANDO_FOLDER_ID)', () => {
  const w = wms({ cargado: false, sinSubcarpeta: true });
  w.carpeta = new w.gas.drive.Carpeta('otra', null);
  w.gas.props.set('MANDO_FOLDER_ID', w.carpeta.getId());
  w.dejar(archivo(T0 - 5 * MIN));
  assert.strictEqual(w.cargar().nuevo, true);
});

test('la función del disparador solo carga si la llama su disparador', () => {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN));
  for (const e of [undefined, null, {}, { triggerUid: 'inventado' }, 't1', { triggerUid: '' }]) assert.strictEqual(w.gas.ctx.mandoCargarPublicacion(e), null);
  assert.strictEqual(w.gas.hojas.get('WMS_Alertas'), undefined, 'desde el navegador no carga nada');
  assert.match(w.gas.ctx._mandoInstalarDisparador_(), /cada 5 minutos/);
  w.gas.ctx._mandoInstalarDisparador_();
  assert.deepStrictEqual(w.gas.disparadores.map((t) => [t.fn, t.n]), [['mandoCargarPublicacion', 5]], 'instalar dos veces deja un solo disparador');
  assert.strictEqual(w.c('mandoAdmin', 't1', 'estado').cargador.disparo, '', 'todavía no ha corrido');
  w.ahora = T0 + 3 * MIN;
  assert.match(w.gas.ctx.mandoCargarPublicacion({ triggerUid: w.gas.disparadores[0].uid, authMode: w.gas.ctx.ScriptApp.AuthMode.FULL }), /Cargada la revisión/);
  assert.strictEqual(w.filas('WMS_Alertas').length, 12);
  w.ahora = T0 + 20 * MIN;
  const c = w.c('mandoAdmin', 't1', 'estado').cargador;
  assert.deepStrictEqual([c.disparadores, c.disparo, c.hace_min, c.sobre, c.senal, c.cada_min], [1, '2026-11-25 11:03:00', 17, 'object:FULL', true, 5],
    'queda anotado cuándo corrió, cómo venía su sobre y que la segunda manera de reconocerlo (la del original) también lo habría dejado pasar');
  assert.deepStrictEqual(JSON.parse(w.gas.props.get('MANDO_DISPARO')), { ms: T0 + 3 * MIN, sobre: 'object:FULL', vale: true, lista: true, sello: SELLO }, 'las dos maneras y el sello del código, anotados en cada disparo');
  assert.deepStrictEqual([c.reloj_sello, c.pagina_sello], [SELLO, SELLO], 'el reloj corre el mismo código que la página');
  // Un disparador de verdad cuyo sobre llegara distinto: aquí pasa por la lista, pero la señal avisa que en el original no pasaría.
  w.ahora = T0 + 25 * MIN;
  w.gas.ctx.mandoCargarPublicacion({ triggerUid: w.gas.disparadores[0].uid, authMode: 'FULL' });
  const raro = w.c('mandoAdmin', 't1', 'estado').cargador;
  assert.deepStrictEqual([raro.disparo, raro.sobre, raro.senal], ['2026-11-25 11:25:00', 'string:FULL', false], 'si el sobre llega distinto, la señal lo dice');
  assert.match(w.gas.ctx._mandoQuitarDisparador_(), /retirados: 1/);
});

test('en un proyecto sin permiso de disparadores (el original), el cargador corre con su disparador y no desde el navegador', () => {
  const w = wms({ cargado: false });
  w.gas.sinPermisoDeDisparadores = true;
  w.dejar(archivo(T0 - 10 * MIN));
  const FULL = w.gas.ctx.ScriptApp.AuthMode.FULL;
  // Lo que un navegador puede mandar: textos, números, listas y objetos simples (google.script.run no deja pasar funciones).
  const falsos = [{ triggerUid: 'x' }, { triggerUid: 'x', authMode: 'FULL' }, { triggerUid: 'x', authMode: ['FULL'] }, { triggerUid: 'x', authMode: {} }, { triggerUid: 'x', authMode: { toString: 'FULL' } },
    { triggerUid: 'x', authMode: { valueOf: 'FULL', toString: null } }, { triggerUid: 'x', authMode: null }, { triggerUid: 'x', authMode: true }, { triggerUid: 'x', authMode: 1 },
    { authMode: 'FULL' }, { triggerUid: 'x', authMode: { FULL: 'FULL' } }, 'FULL', ['FULL'], { triggerUid: 'x', authMode: [['FULL']] }];
  for (const e of falsos) assert.strictEqual(w.gas.ctx.mandoCargarPublicacion(JSON.parse(JSON.stringify(e))), null, 'no carga con ' + JSON.stringify(e));
  assert.strictEqual(w.gas.hojas.get('WMS_Alertas'), undefined, 'nada de eso cargó');
  assert.strictEqual(w.gas.props.get('MANDO_DISPARO'), undefined, 'ni dejó nada anotado');
  assert.match(w.gas.ctx.mandoCargarPublicacion({ triggerUid: 'el-que-sea', authMode: FULL, 'day-of-month': 25 }), /Cargada la revisión/, 'con el sobre de un disparador de verdad, sí');
  assert.strictEqual(w.filas('WMS_Alertas').length, 12);
  const r = w.c('mandoAdmin', 't1', 'quitar', 'QUITAR');
  assert.deepStrictEqual([r.ok, r.cargador.disparadores, r.cargador.disparo !== '', r.cargador.senal, r.cargador.reloj_sello], [false, -1, true, true, SELLO],
    'no puede quitarlo ni contarlo, pero sí decir que ya corrió, con qué código y que su señal llegó bien');
  assert.deepStrictEqual(JSON.parse(w.gas.props.get('MANDO_DISPARO')).lista, null, 'aquí la lista no se pudo mirar: pasó por el sobre');
  assert.match(r.texto, /no deja quitar relojes desde el WMS\. Se hace en el editor: Activadores, función mandoCargarPublicacion/);
  assert.strictEqual(w.c('mandoAdmin', 't1', 'cargar').ok, true, '«Cargar ahora» sigue sirviendo');
  assert.strictEqual(w.portada('t30').ok, true, 'y las portadas, también');
});

test('«Mantenimiento» no instala el reloj, y dice qué versión corre: la de la página, una más vieja o una sin sello', () => {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN));
  // Dirección, 01/12/2026: «El botón "instalar" de "Mantenimiento": se quita. Los relojes se instalan desde el menú del libro.»
  const no = w.c('mandoAdmin', 't1', 'instalar');
  assert.deepStrictEqual([no.ok, no.texto, w.gas.disparadores.length], [false, 'No conozco esa acción.', 0], 'desde el navegador ya no se crea ningún reloj');
  let c = w.c('mandoAdmin', 't1', 'estado').cargador;
  assert.deepStrictEqual([c.disparo, c.reloj_sello, c.pagina_sello], ['', '', SELLO], 'sin haber corrido todavía, solo se sabe el sello de la página');
  // El reloj instalado desde el libro corre el código del editor: recién publicado, el mismo de la página.
  w.gas.ctx._mandoInstalarDisparador_();
  const sobre = () => ({ triggerUid: w.gas.disparadores[0].uid, authMode: w.gas.ctx.ScriptApp.AuthMode.FULL });
  w.gas.ctx.mandoCargarPublicacion(sobre());
  c = w.c('mandoAdmin', 't1', 'estado').cargador;
  assert.deepStrictEqual([c.reloj_sello, c.pagina_sello], [SELLO, SELLO]);
  // Se publica una versión nueva y el reloj sigue amarrado a la de antes: los sellos ya no coinciden.
  w.gas.correr("WMS_SELLO = '2026-11-26 08:00:00 def5678'");
  c = w.c('mandoAdmin', 't1', 'estado').cargador;
  assert.deepStrictEqual([c.reloj_sello, c.pagina_sello], [SELLO, '2026-11-26 08:00:00 def5678']);
  // Un reloj de una versión de antes de los sellos no anota ninguno.
  w.gas.props.set('MANDO_DISPARO', JSON.stringify({ ms: T0, sobre: 'object:FULL', vale: true, lista: true }));
  assert.strictEqual(w.c('mandoAdmin', 't1', 'estado').cargador.reloj_sello, '');
  // Y una subida que no trajo sello no inventa uno.
  w.gas.correr('WMS_SELLO = undefined');
  w.gas.ctx.mandoCargarPublicacion(sobre());
  c = w.c('mandoAdmin', 't1', 'estado').cargador;
  assert.deepStrictEqual([c.reloj_sello, c.pagina_sello, JSON.parse(w.gas.props.get('MANDO_DISPARO')).sello], ['', '', '']);
  // Quitarlo sigue pudiéndose (para pararlo); volver a ponerlo es cosa del menú del libro.
  assert.match(w.c('mandoAdmin', 't1', 'quitar', 'QUITAR').texto, /retirados: 1\. Para volver a ponerlo: el menú del libro\.$/);
  assert.strictEqual(w.gas.disparadores.length, 0);
});

test('«Quitar el reloj»: solo el Admin, con confirmación, y deja su fila en WMS_Auditoria', () => {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN));
  w.gas.ctx._mandoInstalarDisparador_();
  const auditoria = () => { const h = w.gas.hojas.get('WMS_Auditoria'); return h ? h.v.slice(1).map((f) => Array.from(f)) : []; };
  // Sin la confirmación no lo quita, llegue lo que llegue en su lugar.
  for (const c of [undefined, null, '', 'quitar', 'SI', true, 1]) {
    const r = w.c('mandoAdmin', 't1', 'quitar', c);
    assert.deepStrictEqual([r.ok, r.cargador.disparadores], [false, 1], 'con ' + JSON.stringify(c));
    assert.match(r.texto, /Falta confirmar/);
  }
  assert.deepStrictEqual(auditoria(), [], 'y no anota nada');
  // Quien no es Admin no recibe nada, ni con la confirmación: los usuarios 1 y 2 con rol ADMIN, nadie más.
  for (const t of ['t5', 't30', 't40', 't60', 'inventado']) assert.strictEqual(w.c('mandoAdmin', t, 'quitar', 'QUITAR'), null, t);
  assert.strictEqual(w.gas.disparadores.length, 1);
  // Con la confirmación: lo quita y deja la fila a nombre de quien lo quitó.
  const r = w.c('mandoAdmin', 't2', 'quitar', 'QUITAR');
  assert.deepStrictEqual([r.ok, r.cargador.disparadores, w.gas.disparadores.length], [true, 0, 0]);
  assert.deepStrictEqual(auditoria().map((f) => [String(f[1]), f[2], f[5], f[6], f[7]]), [['2', 'mando_quitar_reloj', 'Reloj del Centro de mando', '1 instalado(s)', 'ninguno']]);
  assert.match(String(auditoria()[0][8]), /Se reinstala desde el menú del libro/);
  // Si la fila no se puede anotar, lo dice.
  w.gas.ctx._mandoInstalarDisparador_();
  w.gas.ctx._auditar_ = () => { throw new Error('la hoja no se deja'); };
  assert.match(w.c('mandoAdmin', 't1', 'quitar', 'QUITAR').texto, /retirados: 1\..*OJO: no se pudo anotar en WMS_Auditoria\./);
});

test('WMS_KPI_Diario: la foto de hoy se reescribe; los indicadores por edificio de los días anteriores quedan de historia', () => {
  const w = wms({ cargado: false });
  const DIA = 24 * 60 * MIN, cuenta = (dim, fecha) => w.filas('WMS_KPI_Diario').filter((r) => r[2] === dim && (!fecha || r[0] === fecha)).length;
  w.ahora = T0 - DIA;
  w.dejar(archivo(T0 - DIA - 10 * MIN));
  w.cargar();
  const porDia = cuenta('edificio'), otros = cuenta('movimiento') + cuenta('linea_base');
  assert.strictEqual(porDia, 16 * 5, '16 indicadores por 4 edificios y el total');
  w.ahora = T0;
  w.dejar(archivo(T0 - 10 * MIN, { casos: CASOS.slice(0, 5) }));
  w.cargar();
  assert.deepStrictEqual([cuenta('edificio', '2026-11-24'), cuenta('edificio', '2026-11-25')], [porDia, porDia], 'ayer queda; hoy se agrega');
  assert.strictEqual(cuenta('movimiento') + cuenta('linea_base'), otros, 'el movimiento y la línea base solo existen en la foto de hoy');
  w.ahora = T0 + 30 * MIN;
  w.dejar(archivo(T0 + 20 * MIN, { casos: CASOS.slice(0, 2) }));
  w.cargar();
  assert.deepStrictEqual([cuenta('edificio', '2026-11-24'), cuenta('edificio', '2026-11-25'), w.filas('WMS_KPI_Diario').length], [porDia, porDia, porDia * 2 + otros], 'otra carga del mismo día no duplica nada');
  assert.strictEqual(w.portada('t60').dinero.perdida_casos, 2, 'y la portada lee la foto de hoy');
});

// ── Quién entra ─────────────────────────────────────────────────────────────

test('sin token válido, ninguna función mando* devuelve nada', () => {
  const w = wms();
  const publicas = Object.keys(w.gas.ctx).filter((k) => /^mando/.test(k) && typeof w.gas.ctx[k] === 'function');
  assert.deepStrictEqual(publicas.sort(), ['mandoAdmin', 'mandoCargarPublicacion', 'mandoPortada'], 'las tres funciones públicas del Centro de mando');
  const privadas = Object.keys(w.gas.ctx).filter((k) => /^_mando/.test(k) && typeof w.gas.ctx[k] === 'function');
  assert.ok(privadas.length > 20 && privadas.every((k) => /_$/.test(k)), 'todo lo demás termina en «_»: no se puede llamar desde el navegador');
  for (const tok of [undefined, null, '', 'nada', 't999', 't71', {}, 0]) {
    for (const f of publicas) assert.strictEqual(w.c(f, tok, 'directiva', '203'), null, f + ' con el token ' + JSON.stringify(tok));
  }
  w.gas.ctx.CacheService.getScriptCache().remove('wms_tok_t30');
  assert.strictEqual(w.portada('t30'), null, 'con la sesión vencida, tampoco');
});

test('un usuario sin nivel no abre la portada; los niveles 1 y 2, tampoco (su día vive en la mini app)', () => {
  const w = wms();
  assert.deepStrictEqual(w.portada('t70'), { ok: false, motivo: 'sin_nivel' });
  assert.deepStrictEqual(w.portada('t72'), { ok: false, motivo: 'sin_nivel' }, 'un nivel que no existe es no tener nivel');
  assert.deepStrictEqual(w.portada('t5'), { ok: false, motivo: 'sin_nivel' }, 'otro ADMIN que no es el 1 ni el 2, sin nivel, tampoco');
  assert.deepStrictEqual(w.portada('t10', 'directiva'), { ok: false, motivo: 'sin_portada' });
  assert.deepStrictEqual(w.portada('t20', 'repartir'), { ok: false, motivo: 'sin_portada' });
  assert.strictEqual(w.c('mandoAdmin', 't30', 'cargar'), null, 'y el cuidado del cargador es solo del Admin');
  assert.strictEqual(w.c('mandoAdmin', 't2', 'estado').ok, true);
  const viejo = wms({ sinColumnaNivel: true });
  assert.deepStrictEqual(viejo.portada('t30'), { ok: false, motivo: 'sin_nivel' }, 'con una hoja sin la columna «Nivel», nadie tiene nivel');
  assert.strictEqual(viejo.portada('t1').portada, 'repartir', 'salvo el Admin');
});

test('cada quien recibe la portada de su nivel; pedir otra no sirve', () => {
  const w = wms();
  for (const [tok, portada, nivel] of [['t30', 'encargado', 3], ['t40', 'coordinador', 4], ['t50', 'sucursal', 5], ['t60', 'directiva', 6]]) {
    for (const pedida of [undefined, 'directiva', 'repartir', 'encargado', 'lo-que-sea']) {
      const r = w.portada(tok, pedida);
      assert.deepStrictEqual([r.ok, r.portada, r.nivel, r.admin, r.vistas], [true, portada, nivel, false, [portada]], tok + ' pidiendo ' + pedida);
    }
  }
});

test('el Admin ve «Repartir» y abre las cinco portadas, en lectura', () => {
  const w = wms();
  assert.strictEqual(w.portada('t1').portada, 'repartir', 'el Admin sin nivel entra a Repartir');
  assert.strictEqual(w.portada('t2').portada, 'directiva', 'el Admin con nivel 6 entra a la de su nivel');
  for (const tok of ['t1', 't2']) {
    for (const p of ['encargado', 'coordinador', 'sucursal', 'directiva', 'repartir']) {
      const r = w.portada(tok, p);
      assert.deepStrictEqual([r.ok, r.portada, r.admin, r.vistas], [true, p, true, ['encargado', 'coordinador', 'sucursal', 'directiva', 'repartir']], tok + ' abre ' + p);
      assert.deepStrictEqual(r.edificios.map((e) => e.id), ['101', '202', '203'], 'y ve los tres edificios');
    }
  }
  assert.strictEqual(w.portada('t1', 'encargado', '202').edificio, '202', 'el Admin elige el almacén');
  assert.strictEqual(w.portada('t1', 'sucursal', 'no-existe').edificio, '101', 'uno que no existe no cuela');
  sinDinero(w.portada('t1', 'encargado', '203'), 'la portada del nivel 3, también cuando la abre el Admin');
  sinDinero(w.portada('t1', 'repartir'), 'Repartir no lleva montos');
});

// ── Los almacenes ───────────────────────────────────────────────────────────

test('con el token de otro almacén no llegan casos ajenos', () => {
  const w = wms();
  const e203 = w.portada('t30');
  assert.deepStrictEqual([e203.edificio, e203.edificios], ['203', [{ id: '203', nombre: '203' }]]);
  assert.deepStrictEqual(ids(e203.casos), ['a203-hoy', 'a203-man', 'a203-venc'], 'lo del día a día del 203: sin el rezago, sin lo que espera política y sin otros almacenes');
  for (const pedido of ['202', '101', 'sin', '']) assert.deepStrictEqual(ids(w.portada('t30', 'encargado', pedido).casos), ids(e203.casos), 'pedir el almacén ' + pedido + ' no cambia nada');
  const e101 = w.portada('t31');
  assert.deepStrictEqual([e101.edificio, ids(e101.casos)], ['101', ['b101-dia', 'b101-venc']], 'el 101 y el 102 son un edificio (también si la hoja guardó 101102 pegado)');
  const coord = w.portada('t41');
  assert.deepStrictEqual(coord.grupos.map((g) => g.edificio), ['202', '203'], 'el Coordinador de dos almacenes ve dos');
  assert.deepStrictEqual(ids(coord.grupos[0].casos.concat(coord.grupos[1].casos)), ['a203-venc', 'c202-venc']);
  assert.ok(JSON.stringify(coord).indexOf('b101') < 0 && JSON.stringify(e203).indexOf('c202') < 0 && JSON.stringify(e203).indexOf('b101') < 0, 'ni un rastro de los otros almacenes');
  assert.deepStrictEqual(w.portada('t40').grupos.map((g) => g.edificio), ['101', '202', '203']);
  const suc = w.portada('t50', 'sucursal', '203');
  assert.deepStrictEqual([suc.edificio, ids(suc.casos)], ['202', ['c202-dia', 'c202-venc']], 'el Encargado de la 202 no abre la 203');
  assert.deepStrictEqual(w.portada('t60').sucursales.map((s) => s.edificio), ['101', '202', '203'], 'el nivel 6 ve todo, tenga los almacenes que tenga');
  assert.strictEqual(w.portada('t1', 'repartir').sinAlmacen, 1, 'el caso sin almacén solo lo ven el nivel 6 y el Admin');
  const nada = w.portada('t32', 'encargado', '203');
  assert.deepStrictEqual([nada.ok, nada.portada, nada.sinEdificio, nada.edificios, nada.casos], [true, 'encargado', true, [], undefined], 'un nivel 3 sin almacenes no ve casos: la portada le dice que pida su almacén');
  const coordSin = w.portada('t42');
  assert.deepStrictEqual([coordSin.grupos, coordSin.cuenta, coordSin.rezago], [[], { vencidos: 0, criticos_vencidos: 0, rezago: 0 }, { total: 0, criticos: 0, tanda: 0, cerrados: 0 }],
    'y un Coordinador sin almacenes, tampoco');
  assert.ok(!/[abcz]\d{3}-|c202|z-sin/.test(JSON.stringify([nada, coordSin])), 'ni un caso');
});

// ── El dinero ───────────────────────────────────────────────────────────────

test('a un nivel 3 no le llega ningún monto ni los topes de firma (se revisa el objeto devuelto)', () => {
  const w = wms();
  for (const [tok, vista, ed] of [['t30', undefined, undefined], ['t30', 'directiva', '203'], ['t31', 'sucursal', undefined]]) {
    const r = w.portada(tok, vista, ed);
    assert.deepStrictEqual([r.portada, r.nivel], ['encargado', 3]);
    sinDinero(r, 'la portada de ' + tok);
    assert.deepStrictEqual(Object.keys(r.casos[0]).sort(), ['area', 'critico', 'dif', 'edificio', 'id', 'producto', 'productos', 'que', 'ref', 'vence_en', 'vencido'], 'de un caso llega solo esto');
    assert.deepStrictEqual(Object.keys(r.meta).sort(), ['con_responsable', 'criticos_vencidos', 'exactitud', 'fecha', 'merma_pct', 'tolerancia'], 'y de la línea base, solo porcentajes');
  }
  const r = w.portada('t30');
  assert.deepStrictEqual(r.cuenta, { por_resolver: 3, vencen_hoy: 1, vencidos: 1, en_espera: 0 });
  assert.deepStrictEqual(r.rezago, { total: 2, criticos: 1, tanda: 0, cerrados: 0, areas: [['Inventario', 1], ['Sistemas', 1]] },
    'el rezago va aparte: cuántos, cuántos críticos, por área, y sin tanda mientras no haya fecha de arranque');
  assert.deepStrictEqual(r.avance, { desde: '2026-11-23', hasta: '2026-11-24', dias: [{ dia: '2026-11-23', nacen: 4, cierran: 5 }, { dia: '2026-11-24', nacen: 2, cierran: 0 }], nacen: 6, cierran: 5, siguen: 2 });
  assert.deepStrictEqual(r.meta.exactitud, [81.1, 98]);
  assert.deepStrictEqual(r.meta.criticos_vencidos, [0, 0], 'el único crítico vencido del 203 es de rezago: no cuenta contra la meta');
  assert.deepStrictEqual(w.portada('t31').meta.criticos_vencidos, [1, 0], 'en el 101 sí hay uno del día a día');
});

test('la red de seguridad borra del objeto todo lo que huela a dinero', () => {
  const w = wms();
  const sucio = { a: 1, monto: 5, Monto: 6, casos: [{ id: 'x', monto: 9, naturaleza: 'perdida', nota: 'vale RD$ 5,000' }], dinero: { perdida_rd: 1 }, topes: [1, 2], firma_tope: 1, por_cerrar_casos: 3, perdida_casos: 2,
    meta: { merma_pct: [1, 2], merma_rd: 7 }, lista: ['rd$ 3', 'bien', { rd: 1, queda: 'sí' }], meses: [{ mes: '2026-02', rd: -1 }], faltantes: [1], texto: 'Pérdida de RD$ 9' };
  const limpio = JSON.parse(JSON.stringify(w.gas.ctx._mandoSinDinero_(sucio)));
  assert.deepStrictEqual(limpio, { a: 1, casos: [{ id: 'x' }], meta: { merma_pct: [1, 2] }, lista: ['bien', { queda: 'sí' }] }, 'quedan los datos que no son dinero; lo demás se borra del objeto, a cualquier profundidad');
  sinDinero(limpio, 'lo que queda');
});

test('del nivel 4 en adelante sí llegan los montos, con la pérdida y lo que está por cerrar por separado', () => {
  const w = wms();
  const coord = w.portada('t40');
  assert.deepStrictEqual(coord.cuenta, { vencidos: 3, criticos_vencidos: 2, rezago: 2 }, 'vencidos del día a día; los críticos vencidos NO cuentan el rezago; el caso sin almacén no es de nadie');
  assert.deepStrictEqual(coord.rezago, { total: 2, criticos: 1, tanda: 0, cerrados: 0 }, 'el rezago va aparte, con sus críticos');
  assert.deepStrictEqual(coord.grupos.map((g) => [g.edificio, g.vencidos, g.criticos_vencidos, g.rezago, g.rezago_criticos]), [['101', 1, 1, 0, 0], ['202', 1, 1, 0, 0], ['203', 1, 0, 2, 1]]);
  assert.deepStrictEqual(coord.grupos.find((g) => g.edificio === '101').casos.map((c) => [c.id, c.monto, c.naturaleza]), [['b101-venc', MONTOS[1], 'por_cerrar']]);
  assert.deepStrictEqual([coord.lineaBase.fecha, coord.lineaBase.repetidos, coord.lineaBase.repiten.length, coord.lineaBase.senales.length], ['23/11/2026', 89, 5, 4]);
  assert.strictEqual(coord.topes, undefined, 'el Coordinador no firma: no recibe topes');
  const suc = w.portada('t50');
  assert.deepStrictEqual(suc.dinero, { perdida_rd: MONTOS[2], perdida_casos: 1, por_cerrar_rd: MONTOS[3], por_cerrar_casos: 1 });
  assert.deepStrictEqual(suc.topes, TOPES);
  assert.deepStrictEqual(suc.espera, [{ de: 'Compras del 202 sin recepción en el WMS', casos: 2, dias: 54, desde: '2026-10-02', edificios: ['202'], rd: Math.round((MONTOS[4] + 100) * 100) / 100 }],
    'lo que espera política va junto: una sola decisión, con su total y los días de la más vieja');
  assert.deepStrictEqual(suc.meta.con_responsable, [0, 100]);
  assert.deepStrictEqual([suc.cuenta, suc.rezago], [{ criticos_vencidos: 1, por_resolver: 2, vencidos: 1, rezago: 0 }, { total: 0, criticos: 0, tanda: 0, cerrados: 0 }]);
  const dir = w.portada('t60');
  const T = kpiDe(CASOS);
  assert.deepStrictEqual([dir.dinero.perdida_rd, dir.dinero.perdida_casos, dir.dinero.por_cerrar_rd, dir.dinero.por_cerrar_casos], [T.perdida_rd, T.perdida_casos, T.por_cerrar_rd, T.por_cerrar_casos]);
  assert.deepStrictEqual([dir.dinero.merma_rd, dir.dinero.faltantes_rd, dir.dinero.sobrantes_rd, dir.dinero.fecha], [-2618402, -4703267, 2084865, '23/11/2026']);
  assert.deepStrictEqual(dir.decisiones.map((d) => [d.casos, d.rd]), [[2, Math.round((MONTOS[4] + 100) * 100) / 100]], 'las compras del 202 son una sola decisión');
  assert.deepStrictEqual(dir.sucursales.map((s) => [s.edificio, s.merma_pct, s.exactitud, s.tolerancia, s.criticos_vencidos, s.rezago]),
    [['101', 0.22, 91.8, 58.1, 1, 0], ['202', -6.31, 92.9, 45.1, 1, 0], ['203', -7.91, 81.1, 46.9, 0, 2]], 'por sucursal: los críticos vencidos sin el rezago, y el rezago en su columna');
  assert.deepStrictEqual([dir.cuenta, dir.rezago], [{ criticos_vencidos: 2 }, { total: 2, criticos: 1, tanda: 0, cerrados: 0 }]);
  assert.deepStrictEqual([dir.faltantes.length, dir.faltantes[0].rd, dir.faltantes[0].lineas, dir.meses.length, dir.meses[2], dir.top20_pct], [5, -566390, 8, 12, { mes: '2026-02', rd: -1195326 }, 65]);
  assert.deepStrictEqual(dir.metas, LINEA_BASE.metas);
});

test('Repartir: el cuadro área × edificio, el rezago por celda y cómo se mueven los casos', () => {
  const w = wms();
  const r = w.portada('t1');
  assert.deepStrictEqual(r.cuenta, { abiertos: 10, sin_dueno: 10, del_dia: 7, rezago: 3, celdas: 7, celdas_sin_dueno: 7 });
  assert.deepStrictEqual(r.celdas['Inventario|203'], { casos: 3, rezago: 1, dias: 16, con_dueno: 0 }, 'casos, rezago y los días hábiles del más viejo');
  assert.deepStrictEqual(r.areas, ['Inventario', 'Logística', 'Despacho', 'Facturación', 'Sistemas'], 'las áreas, de la que más casos tiene a la que menos');
  assert.strictEqual(Object.keys(r.celdas).reduce((s, k) => s + r.celdas[k].casos, 0) + r.sinAlmacen, r.cuenta.abiertos, 'las celdas y el caso sin almacén suman los abiertos');
  assert.deepStrictEqual(r.porEdificio, { '203': { casos: 5, rezago: 2 }, '101': { casos: 2, rezago: 0 }, '202': { casos: 2, rezago: 0 } });
  assert.deepStrictEqual([r.movimiento.nacen, r.movimiento.cierran, r.movimiento.siguen, r.movimiento.por_dia], [10, 6, 3, { nacen: 5, quedan: 2 }]);
  assert.deepStrictEqual(r.espera, [{ de: 'Compras del 202 sin recepción en el WMS', casos: 2, dias: 54, desde: '2026-10-02', edificios: ['202'] }], 'lo que espera a la Directiva, sin monto');
  assert.deepStrictEqual(r.tanda, { total: 0, cerrados: 0, criticos: 1 }, 'sin fecha de arranque todavía no hay tanda');
  assert.strictEqual(r.cargador, undefined, 'el cargador no va en la portada');
});

test('con fecha de arranque en el cierre, cada portada trae el avance de la tanda del rezago', () => {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN, { tanda: { '203': 3, '202': 4, sin: 1 } }));      // ya se cerraron 3 del 203, 4 de la 202 y 1 sin almacén
  w.cargar();
  assert.deepStrictEqual(w.portada('t30').rezago, { total: 2, criticos: 1, tanda: 5, cerrados: 3, areas: [['Inventario', 1], ['Sistemas', 1]] }, 'Encargado del 203: quedan 2 de 5');
  assert.deepStrictEqual(w.portada('t50').rezago, { total: 0, criticos: 0, tanda: 4, cerrados: 4 }, 'Sucursal 202: la tanda entera resuelta');
  assert.deepStrictEqual(w.portada('t41').rezago, { total: 2, criticos: 1, tanda: 9, cerrados: 7 }, 'Coordinador de la 202 y el 203: la suma de sus dos almacenes');
  assert.deepStrictEqual(w.portada('t60').rezago, { total: 2, criticos: 1, tanda: 9, cerrados: 7 }, 'Directiva: las tres sucursales');
  assert.deepStrictEqual(w.portada('t1', 'repartir').tanda, { total: 11, cerrados: 8, criticos: 1 }, 'Repartir: todo, con lo que no tiene almacén');
  assert.deepStrictEqual([w.portada('t40').cuenta.criticos_vencidos, w.portada('t30').meta.criticos_vencidos], [2, [0, 0]], 'y la tanda no cambia los críticos vencidos');
  sinDinero(w.portada('t30'), 'el rezago y su tanda no traen dinero');
});

test('lo que se cargó con otra versión del formato no se enseña: la portada espera a la carga siguiente', () => {
  const w = wms();
  assert.strictEqual(w.portada('t60').sinDatos, undefined);
  w.gas.props.set('MANDO_ESTADO', JSON.stringify(Object.assign(w.estado(), { formato: 1 })));      // como quedó un WMS que cargó con la versión anterior
  for (const [tok, vista] of [['t30'], ['t40'], ['t50'], ['t60'], ['t1', 'repartir']]) {
    const r = w.portada(tok, vista);
    assert.deepStrictEqual([r.ok, r.sinDatos, r.casos, r.cuenta, r.dinero], [true, true, undefined, undefined, undefined], tok + ': ni un número de la carga vieja');
  }
  w.ahora = T0 + 30 * MIN;
  w.dejar(archivo(T0 + 20 * MIN));
  assert.strictEqual(w.cargar().nuevo, true, 'la carga siguiente, ya en el formato de ahora, entra');
  assert.deepStrictEqual([w.portada('t60').sinDatos, w.portada('t40').cuenta.criticos_vencidos], [undefined, 2]);
});

test('las portadas quedan armadas con cada carga: abrir una no vuelve a leer las hojas, y a cada quien le sigue llegando solo lo suyo', () => {
  const w = wms();
  const llaves = () => Array.from(w.gas.cache.keys()).filter((k) => k.indexOf('mando_') === 0);
  assert.strictEqual(llaves().length, 9, 'al cargar quedan armadas la 3 y la 5 de cada edificio, y la 4, la 6 y Repartir con todos');
  assert.deepStrictEqual([w.portada('t1', 'repartir').ya_armada, w.portada('t1', 'directiva').ya_armada, w.portada('t1', 'encargado', '202').ya_armada], [true, true, true]);
  assert.strictEqual(w.portada('t40').ya_armada, undefined, 'eso solo se le dice al Admin');
  // Una combinación que no se dejó armada (el Coordinador de dos almacenes) se arma al pedirla y queda guardada.
  assert.deepStrictEqual(w.portada('t41').grupos.map((g) => g.edificio), ['202', '203']);
  assert.ok(llaves().length === 10 && llaves().some((k) => /_coordinador_202\.203$/.test(k)));
  // Con las hojas vaciadas a propósito, lo ya armado contesta igual: no las lee.
  const quienes = () => JSON.stringify([w.portada('t30'), w.portada('t31'), w.portada('t40'), w.portada('t41'), w.portada('t50'), w.portada('t60')].map((r) => Object.assign(r, { ms: 0 })));
  const antes = quienes();
  w.gas.hojas.get('WMS_Alertas').v.length = 1;
  w.gas.hojas.get('WMS_KPI_Diario').v.length = 1;
  assert.strictEqual(quienes(), antes, 'las portadas, idénticas, sin leer las hojas');
  // Lo que se guarda de la portada 3 ya va sin dinero, y cada edificio en su propia llave.
  const de203 = llaves().find((k) => /_encargado_203$/.test(k)), de101 = llaves().find((k) => /_encargado_101$/.test(k));
  sinDinero(JSON.parse(w.gas.cache.get(de203)), 'lo guardado de la portada 3');
  assert.ok(w.gas.cache.get(de203).indexOf('b101') < 0 && w.gas.cache.get(de101).indexOf('a203') < 0, 'en lo guardado de un almacén no hay nada de otro');
  // Quién recibe qué se sigue decidiendo en cada llamada, con la hoja de usuarios: lo guardado no abre ninguna puerta.
  assert.deepStrictEqual(ids(w.portada('t30', 'encargado', '101').casos), ['a203-hoy', 'a203-man', 'a203-venc'], 'el Encargado del 203 pide el 101 y recibe el suyo');
  assert.deepStrictEqual(w.portada('t30', 'directiva').portada, 'encargado', 'y pide la de la Directiva y recibe la suya');
  assert.deepStrictEqual(w.portada('t70'), { ok: false, motivo: 'sin_nivel' });
  assert.strictEqual(w.portada(undefined, 'directiva'), null);
  w.hoja.v.find((f) => String(f[0]) === '30')[5] = false;         // al Encargado del 203 lo desactivan: deja de ver, aunque su portada siga guardada
  w.gas.ctx._sesionInvalidar_();                                  // (desde «Usuarios y roles», que mueve el sello: vale en la llamada siguiente)
  assert.strictEqual(w.portada('t30'), null);
  // Con la carga siguiente las llaves cambian: nadie ve lo de la carga anterior.
  w.ahora = T0 + 30 * MIN;
  w.dejar(archivo(T0 + 20 * MIN, { casos: CASOS.slice(0, 3) }));
  w.cargar();
  assert.deepStrictEqual([w.portada('t31').cuenta.por_resolver, w.portada('t1', 'repartir').cuenta.abiertos, w.portada('t60').dinero.perdida_casos], [0, 3, 2]);
});

test('una portada demasiado grande para guardarse se arma cada vez: tarda más, pero sale entera', () => {
  const muchos = Array.from({ length: 400 }, (_, i) => caso('g' + i, '203', 'Inventario', { producto: 'PRODUCTO DE NOMBRE LARGO PARA LLENAR LA PORTADA ' + i }));
  const g = wms({ cargado: false });
  g.dejar(archivo(T0 - 10 * MIN, { casos: muchos }));
  assert.strictEqual(g.cargar().nuevo, true, 'la carga no se cae por no poder guardarla');
  const llaves = Array.from(g.gas.cache.keys()).filter((k) => k.indexOf('mando_') === 0);
  assert.ok(!llaves.some((k) => /_encargado_203$/.test(k)) && llaves.some((k) => /_encargado_101$/.test(k)) && llaves.some((k) => /_repartir_/.test(k)), 'la del 203, que pasa del tope, no se guarda; las demás, sí');
  assert.deepStrictEqual([g.portada('t30').casos.length, g.portada('t1', 'encargado', '203').ya_armada, g.portada('t1', 'encargado', '101').ya_armada], [400, false, true]);
});

test('el estado del cargador se pide aparte y solo lo recibe el Admin', () => {
  const w = wms();
  const c = w.c('mandoAdmin', 't1', 'estado').cargador;
  assert.deepStrictEqual([c.carpeta, c.disparadores, c.casos, c.falla, c.senal], ['sí', 0, 12, '', null], 'sin disparador todavía no hay señal que enseñar');
  assert.ok(!/[A-Za-z0-9_-]{25,}/.test(JSON.stringify(c)), 'el cargador no enseña números de carpeta');
  for (const tok of ['t30', 't40', 't50', 't60', 't5']) assert.strictEqual(w.c('mandoAdmin', tok, 'estado'), null, tok + ' no es Admin: no recibe nada');
  for (const [tok, vista] of [['t1', 'repartir'], ['t1', 'directiva'], ['t2', undefined], ['t60', undefined]]) assert.strictEqual(w.portada(tok, vista).cargador, undefined);
});

test('las cifras para el cotejo: las cuentas de las cinco portadas, sin casos ni productos, y solo para el Admin', () => {
  const w = wms();
  const r = w.c('mandoAdmin', 't1', 'cifras'), c = r.cifras;
  assert.deepStrictEqual([r.ok, c.origen, c.revision, c.dato], [true, 'wms', { ejecucion: 3901, hora: '2026-11-25 10:50:00', formato: 2 }, { minutos: 10, viejo: false, falla: '' }]);
  assert.deepStrictEqual(Object.keys(c.porEdificio), ['101', '202', '203'], 'las portadas 3 y 5, para cada edificio');
  assert.deepStrictEqual(c.coordinador.cuenta, w.portada('t40').cuenta, 'lo mismo que ve el Coordinador');
  assert.deepStrictEqual(c.directiva.dinero, w.portada('t60').dinero, 'lo mismo que ve la Directiva');
  assert.deepStrictEqual([c.repartir.cuenta, c.repartir.tanda], [w.portada('t1', 'repartir').cuenta, w.portada('t1', 'repartir').tanda]);
  assert.deepStrictEqual([c.porEdificio['203'].encargado.casos, c.porEdificio['203'].encargado.cuenta, c.porEdificio['203'].encargado.rezago, c.porEdificio['202'].sucursal.dinero],
    [3, w.portada('t30').cuenta, w.portada('t30').rezago, w.portada('t50').dinero], 'de una lista de casos, solo cuántos son');
  assert.deepStrictEqual(c.coordinador.grupos.map((g) => [g.edificio, g.casos]), [['101', 1], ['202', 1], ['203', 1]]);
  assert.ok(!/PRODUCTO DE PRUEBA|a203-|b101-|c202-|z-sin|Cíclico CIC/.test(JSON.stringify(c)) && !('faltantes' in c.directiva) && !('repiten' in c.coordinador.lineaBase) &&
    !('senales' in c.coordinador.lineaBase), 'ni un caso ni un producto');
  for (const tok of ['t30', 't40', 't60', 't5']) assert.strictEqual(w.c('mandoAdmin', tok, 'cifras'), null, tok + ' no es Admin: no recibe nada');
  w.ahora = T0 + 55 * MIN;
  assert.deepStrictEqual(w.c('mandoAdmin', 't1', 'cifras').cifras.dato, { minutos: 65, viejo: true, falla: '' }, 'y dicen si el dato ya tiene más de una hora');
  const v = wms({ cargado: false });
  assert.deepStrictEqual([v.c('mandoAdmin', 't1', 'cifras').ok, v.c('mandoAdmin', 't1', 'cifras').cifras], [false, null], 'sin ninguna revisión cargada no hay cifras');
  // La llamada vacía, para medir cuánto tarda cualquier llamada al WMS: comprueba la sesión, no toca nada y solo contesta al Admin.
  v.dejar(archivo(T0 - 10 * MIN));
  const eco = v.c('mandoAdmin', 't1', 'eco');
  assert.deepStrictEqual([Object.keys(eco).sort(), eco.ok, typeof eco.ms], [['ms', 'ok', 'pasos', 'texto'], true, 'number']);
  // Desde el 30/11/2026 dice en qué se fue el tiempo de comprobar la sesión. Con lo leído hace menos de 30 segundos, solo
  // se lee la sesión guardada; cuando toca volver a la hoja de usuarios, los seis pasos en su orden.
  assert.deepStrictEqual(Object.keys(eco.pasos), ['cache'], 'la sesión se acababa de leer: no vuelve a la hoja');
  v.gas.ctx._sesionInvalidar_();
  const releyo = v.c('mandoAdmin', 't1', 'eco');
  assert.deepStrictEqual(Object.keys(releyo.pasos), ['cache', 'abrir', 'medidas', 'leer', 'usuario', 'renovar']);
  assert.ok(Object.values(releyo.pasos).every((n) => Number.isInteger(n) && n >= 0), JSON.stringify(releyo.pasos));
  assert.deepStrictEqual([v.gas.hojas.get('WMS_Alertas'), v.gas.props.get('MANDO_ESTADO')], [undefined, undefined], 'el eco no carga nada ni anota nada');
  for (const tok of ['t30', 't60', 't5', undefined]) assert.strictEqual(v.c('mandoAdmin', tok, 'eco'), null, 'y sin sesión de Admin no contesta');
});

test('el Admin cuida el cargador desde «Mantenimiento»: cargar ahora y quitar el reloj; instalarlo, no (es del menú del libro)', () => {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN));
  assert.match(w.c('mandoAdmin', 't1', 'cargar').texto, /Cargada la revisión/);
  assert.deepStrictEqual([w.c('mandoAdmin', 't1', 'instalar').ok, w.gas.disparadores.length], [false, 0], 'desde «Mantenimiento» ya no se instala');
  w.gas.ctx._mandoInstalarDisparador_();                                   // lo que hace el menú del libro
  assert.strictEqual(w.c('mandoAdmin', 't1', 'estado').cargador.disparadores, 1);
  assert.strictEqual(w.c('mandoAdmin', 't1', 'quitar', 'QUITAR').cargador.disparadores, 0);
  assert.deepStrictEqual(w.c('mandoAdmin', 't1', 'borrar-todo').ok, false);
});

// ── El dato viejo ───────────────────────────────────────────────────────────

test('con un dato de más de una hora, la portada lo avisa', () => {
  const w = wms();
  assert.deepStrictEqual([w.portada('t30').dato.viejo, w.portada('t30').dato.minutos, w.portada('t30').dato.hora], [false, 10, '2026-11-25 10:50:00']);
  w.ahora = T0 + 50 * MIN;
  assert.strictEqual(w.portada('t30').dato.viejo, false, 'a la hora justa todavía no');
  w.ahora = T0 + 51 * MIN;
  for (const [tok, vista] of [['t30'], ['t40'], ['t50'], ['t60'], ['t1', 'repartir']]) {
    const d = w.portada(tok, vista).dato;
    assert.deepStrictEqual([d.viejo, d.minutos], [true, 61], tok + ': la laptop apagada se nota en cada portada');
  }
  w.ahora = T0 + 3 * 60 * MIN;
  w.cargar();
  assert.strictEqual(w.portada('t30').dato.viejo, true, 'volver a leer el mismo archivo no lo rejuvenece');
});

// ── Lo que toca de lo que ya existía ────────────────────────────────────────

test('las hojas del Centro de mando no salen en la copia que va al cierre, y «Nivel» sí (sin la clave)', () => {
  const w = wms();
  assert.deepStrictEqual([w.gas.ctx._expoEntra_('WMS_Alertas'), w.gas.ctx._expoEntra_('WMS_KPI_Diario'), w.gas.ctx._expoEntra_('WMS_Usuarios')], [false, false, true]);
  const copia = w.c('exportarInstantanea_');
  assert.deepStrictEqual(Object.keys(copia.hojas), ['WMS_Usuarios'], 'en la copia va WMS_Usuarios y nada del Centro de mando');
  const cols = copia.hojas.WMS_Usuarios.columnas;
  assert.deepStrictEqual([cols[cols.length - 1], cols.indexOf('Password')], ['Nivel', -1], '«Nivel» va al final y la clave no sale');
});

test('las hojas del módulo de turnos (las diferencias y los enlaces de entrada de las OC) tampoco salen en la copia', () => {
  // 26/11/2026: las llena el WMS con lo que le manda el servicio de recepción; el cierre ya las ignoraba y los enlaces no tienen por qué salir del libro.
  const w = wms();
  assert.deepStrictEqual([w.gas.ctx._expoEntra_('WMS_Diferencias'), w.gas.ctx._expoEntra_('WMS_OC_Enlaces')], [false, false]);
  w.gas.hoja('WMS_Diferencias', [['DifID', 'Estado'], ['dif-1', 'Abierta']]);
  w.gas.hoja('WMS_OC_Enlaces', [['OrdenID', 'Almacen', 'Url'], ['10102374', '101', 'https://ejemplo.invalid/oc/codigo-de-prueba']]);
  const copia = w.c('exportarInstantanea_');
  assert.deepStrictEqual(Object.keys(copia.hojas), ['WMS_Usuarios'], 'aunque existan en el libro, la copia no las lleva');
  assert.ok(!JSON.stringify(copia).includes('codigo-de-prueba'), 'y el enlace de entrada no viaja');
  assert.deepStrictEqual([w.gas.ctx._expoEntra_('WMS_Conteos_Header'), w.gas.ctx._expoEntra_('WMS_Logistica_Historial')], [true, true], 'lo demás sigue entrando');
});

test('el nivel viaja con el usuario que entra, y «Usuarios y roles» lo guarda al final de la hoja, con su bitácora', () => {
  const w = wms({ sinColumnaNivel: true });
  const L = () => w.gas.ctx._accesoLibro_();
  assert.strictEqual(w.gas.ctx._accesoUsuario_(L(), 6, 'x').nivel, 0, 'sin la columna, nadie tiene nivel');
  const u = () => w.c('usuariosAdmInicio', 't1').usuarios.find((x) => x.id === '30');
  assert.deepStrictEqual(w.c('usuariosAdmInicio', 't1').niveles.map((n) => n.n), [1, 2, 3, 4, 5, 6]);
  const ficha = u(), datos = (mas) => Object.assign({ id: ficha.id, nombre: ficha.nombre, correoAcceso: ficha.correoAcceso, rol: ficha.rol, almacenes: ficha.almacenes, pantallas: ficha.pantallas,
    montos: ficha.montos, ia: ficha.ia, version: u().version }, mas);
  assert.strictEqual(w.c('usuariosAdmGuardar', 't1', datos({ nivel: 7 })).error, 'El nivel va del 1 al 6, o vacío.');
  assert.strictEqual(w.c('usuariosAdmGuardar', 't1', datos({ nivel: 2.5 })).error, 'El nivel va del 1 al 6, o vacío.');
  assert.deepStrictEqual(w.hoja.v[0], CABECERA.slice(0, -1), 'un nivel que no vale no agrega la columna');
  const r = w.c('usuariosAdmGuardar', 't1', datos({ nivel: 3 }));
  assert.deepStrictEqual([r.ok, r.usuario.nivel, r.cambios], [true, 3, [{ que: 'Nivel', antes: 'sin nivel', despues: '3 · Encargado de Almacén' }]]);
  assert.deepStrictEqual(w.hoja.v[0], CABECERA, 'la columna «Nivel» se agrega al final: las demás no se mueven');
  assert.strictEqual(w.gas.ctx._accesoUsuario_(L(), 6, 'x').nivel, 3);
  assert.strictEqual(w.portada('t30').portada, 'encargado', 'y con eso ya abre su portada');
  const bitacora = Array.from(w.gas.hojas.get('WMS_Usuarios_Cambios').v.slice(1), (f) => Array.from(f).slice(1).map(String));
  assert.deepStrictEqual(bitacora, [['1', '30', 'Nivel', 'sin nivel', '3 · Encargado de Almacén']]);
  assert.deepStrictEqual(w.c('usuariosAdmGuardar', 't1', datos({})).cambios, [], 'una pantalla vieja, que no manda el nivel, no lo toca');
  assert.strictEqual(u().nivel, 3);
  assert.deepStrictEqual(w.c('usuariosAdmGuardar', 't1', datos({ nivel: '' })).cambios, [{ que: 'Nivel', antes: '3 · Encargado de Almacén', despues: 'sin nivel' }]);
  assert.deepStrictEqual(w.portada('t30'), { ok: false, motivo: 'sin_nivel' }, 'al quitarle el nivel deja de verla, sin esperar a que vuelva a entrar');
  assert.strictEqual(w.c('usuariosAdmGuardar', 't30', datos({ nivel: 6 })).ok, false, 'nadie se sube el nivel a sí mismo: solo los usuarios 1 y 2 guardan');
});

test('la portada con 300 casos se arma rápido', () => {
  const muchos = [];
  for (let i = 0; i < 300; i++) muchos.push(caso('caso-' + i, ['101', '202', '203'][i % 3], ['Inventario', 'Logística', 'Sistemas'][i % 3], { vence_en: (i % 9) - 2, vencido: i % 9 < 2, rezago: i % 4 === 0, monto: 1000 + i }));
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN, { casos: muchos }));
  w.cargar();
  const t = Date.now();
  for (const [tok, vista] of [['t30'], ['t40'], ['t50'], ['t60'], ['t1', 'repartir']]) assert.strictEqual(w.portada(tok, vista).ok, true);
  const ms = Date.now() - t;
  assert.ok(ms < 1500, 'las cinco portadas con 300 casos: ' + ms + ' ms en esta PC (dos llamadas cada una)');
});
