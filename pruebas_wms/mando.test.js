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
/** El dinero del rezago de CASOS en las portadas que lo llevan: a203-rez es pérdida; a203-rez2 es «otro»; z-sin no tiene almacén. */
const REZAGO_RD = { perdida_rd: MONTOS[8], perdida_casos: 1, por_cerrar_rd: 0, por_cerrar_casos: 0 };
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
  // o.todo (pieza 4.6): el servidor entero, para lo que crea conteos (crearTareaConteo_) o les copia el número del SIC.
  const archivos = o.todo ? fs.readdirSync(path.resolve(__dirname, '..', 'WMS - CLON')).filter((f) => f.endsWith('.js')).sort()
    : ['Config.js', 'Auth.js', 'Auditoria.js', 'Controller_Usuarios.js', 'Controller_Exportador.js', 'Controller_Mando.js'];
  const gas = crearGas({ archivos });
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
  if (o.cargado !== false && w.carpeta) { w.dejar(archivo(T0 - 10 * MIN, o.casos ? { casos: o.casos } : undefined)); w.cargar(); }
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
  intentar(archivo(T0 + 30 * MIN, { cabecera: { formato: 1 } }), /otra versión de formato \(trae la 1 y este WMS entiende la 2 y la 3\)/, 'de la versión anterior (contaba el rezago en los críticos vencidos)');
  intentar(archivo(T0 + 30 * MIN, { cabecera: { formato: 4 } }), /otra versión de formato \(trae la 4 y este WMS entiende la 2 y la 3\)/, 'de una versión que todavía no existe');
  intentar(archivo(T0 + 30 * MIN, { cabecera: { formato: 3, agenda_tv: 'texto' } }), /trae «agenda_tv» de una forma que no se entiende/, 'el 3 con una parte que no es lo que dice');
  intentar(archivo(T0 + 30 * MIN, { cabecera: { formato: 3, series: { edificios: {} } } }), /12 meses sin su fecha/, 'el 3 con los 12 meses sin fecha');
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

/** Lo que el formato 3 trae de más (R1, 03/12/2026), de mentira. `largo`: la agenda de la TV pasa de una celda (en trozos). */
function extras(largo) {
  return {
    series: { al: '2026-11-23', meses: ['2026-10', '2026-11'], edificios: { todos: { meses: { '2026-10': { exactitud: 97.1, merma_rd: -1234 } }, total: { exactitud: 96.5, merma_rd: -98765 } } } },
    sensibles: [{ codigo: 'A1', nombre: 'PRODUCTO SENSIBLE', rd: -5000, lineas: 4 }],
    agenda_hoy: { copia: '2026-11-25 06:00', abiertas: [{ edificio: '203', tipo: 'Recuento', tareas: 2, desde: '2026-11-24' }] },
    agenda_tv: { hoy: '2026-11-25', edificios: { '101': { relleno: 'x'.repeat(largo ? 100000 : 10) } } },
  };
}

test('el formato 3 entra: lo de siempre queda igual que con el 2 y lo nuevo va aparte, sin que una portada de antes lo note', () => {
  const w = wms({ cargado: false });
  const casos = CASOS.map((c, i) => Object.assign({}, c, { codigo: 'CAS-' + String(i + 1).padStart(4, '0') }));
  w.dejar(archivo(T0 - 10 * MIN, { casos, cabecera: Object.assign({ formato: 3 }, extras(true)) }));
  const r = w.cargar();
  assert.deepStrictEqual([r.ok, r.nuevo], [true, true], r.texto);
  const e = w.estado();
  assert.deepStrictEqual([e.formato, e.formato_archivo, e.extra], [2, 3, ['series', 'sensibles', 'agenda_hoy', 'agenda_tv']],
    'el estado sigue diciendo «formato 2» (la forma de las hojas): una versión publicada de antes enseña sus portadas');
  const h = w.gas.hojas.get('WMS_Alertas');
  assert.deepStrictEqual([h.v[0].length, h.v[0][25], h.v.find((x) => x[0] === 'a203-hoy')[25]], [w.gas.ctx.MANDO_COL_CASOS.length, 'Codigo', 'CAS-0001'],
    'el código corto, en la columna 26 (después, lo de M2)');
  assert.deepStrictEqual(h.v[0].slice(0, 25), Array.from(w.gas.ctx.MANDO_COL_CASOS).slice(0, 25), 'las 25 de siempre, en su lugar');
  const ex = w.gas.hojas.get('WMS_Mando_Extra');
  assert.ok(ex.v.filter((f) => f[0] === 'agenda_tv').length >= 3, 'lo largo va en trozos');
  assert.ok(ex.v.slice(1).every((f) => String(f[2]).length <= 45001), 'ningún trozo pasa de lo que cabe en una celda');
  const leido = w.c('_mandoLeerExtra_');
  assert.deepStrictEqual(leido, JSON.parse(JSON.stringify(extras(true))), 'se lee entero, igual que llegó');
  const p = w.portada('t30');
  assert.ok(p.ok && !p.sinDatos && p.dato.viejo === false, 'la portada sale, sin aviso de dato viejo');
  assert.strictEqual(w.c('_mandoLeerCasos_').find((c) => c.id === 'a203-hoy').codigo, 'CAS-0001');
  // Volver al 2 (el cierre de antes): lo nuevo se vacía, para no enseñar un año o una agenda de otra revisión.
  w.ahora += 30 * MIN;
  w.dejar(archivo(T0 + 20 * MIN));
  assert.strictEqual(w.cargar().nuevo, true);
  assert.deepStrictEqual([w.estado().formato, w.estado().formato_archivo, w.c('_mandoLeerExtra_')], [2, 2, {}]);
  assert.ok(w.filas('WMS_Mando_Extra').length === 0 && w.filas('WMS_Alertas').every((f) => f[25] === ''), 'sin extras y sin códigos');
});

test('con el formato 2 y sin hoja de extras, la hoja no se crea', () => {
  const w = wms();
  assert.strictEqual(w.gas.hojas.get('WMS_Mando_Extra'), undefined);
  assert.deepStrictEqual(w.estado().extra, []);
});

// ── Las cuatro portadas con el molde de la guía (mandoGuia, rediseño R2 a R5, 03/12/2026) ──────────────────────────

/** Lo nuevo del formato 3 con los tres edificios, como lo arma mando_extra.py (en pequeño). */
function extrasGuia(largo) {
  const mes = (x, rd) => ({ lineas: 10, exactitud: x, tolerancia: 40, merma_pct: -0.5, merma_rd: rd, conteos: 3, con_recuento: 20 });
  const ed = (x, rd) => ({ meses: { '2026-10': mes(x, rd), '2026-11': mes(x + 1, rd) }, total: { exactitud: x, merma_rd: rd * 12, lineas: 120 } });
  const tv = (e) => ({ apertura: '07:30', cierre: '16:00', muelles: 1, duracion: 45, dias: [{ dia: '2026-11-25', esperados: 1, sin_cita: 0, no_vinieron: 0, fichas: [{ proveedor: 'PROVEEDOR ' + e, estado: 'esperado' }] }],
    relleno: largo ? 'x'.repeat(60000) : '' });
  return {
    series: { al: '23/11/2026', meses: ['2026-10', '2026-11'], edificios: { todos: ed(95, -9001.5), '101': ed(96, -1001.5), '202': ed(94, -2002.5), '203': ed(93, -3003.5) } },
    sensibles: [{ codigo: 'A1', nombre: 'PRODUCTO SENSIBLE', rd: -4004.5, lineas: 4 }],
    agenda_hoy: { copia: '2026-11-25 06:00', abiertas: [{ edificio: '203', tipo: 'Recuento', tareas: 2, desde: '2026-11-24' }, { edificio: '202', tipo: 'Cíclico', tareas: 1, desde: '2026-11-25' }] },
    agenda_tv: { hoy: '2026-11-25', lunes: '2026-11-23', ahora: '2026-11-25 10:50', copia_wms: '2026-11-25 10:40', citas_json: '2026-11-05', edificios: { '101': tv('101'), '202': tv('202'), '203': tv('203') } },
    ajustes: { copia: '2026-11-25 10:40', dias: 30, filas: AJUSTES_GUIA },
  };
}
/** Los ajustes cerrados sin firma (la 146, 04/12/2026), como los arma mando_extra.ajustes(). */
const aj = (id, edificio, monto, firma, mas) => Object.assign({ id: 'CNT-' + id + '|A' + id, conteo: 'CNT-' + id, art: 'A' + id, nombre: 'PRODUCTO AJUSTADO ' + id, umb: 'unidad',
  edificio, dif: -2, monto, conto: '30', reconto: '', recuentos: 0, mismo: false, firma, desde: '2026-11-20 09:00', espejo: '', repetido: '' }, mas || {});
const AJUSTES_GUIA = [aj(1, '202', -7707.5, 'sucursal'), aj(2, '202', -606.5, 'almacen'), aj(3, '203', -808.5, 'almacen', { reconto: '30', recuentos: 1, mismo: true }),
  aj(4, '101', 909.5, 'almacen')];
const DINERO_GUIA = [-9001.5, -1001.5, -2002.5, -3003.5, -4004.5, 9001.5, 4004.5, -7707.5, -606.5, -808.5, 909.5];
function wmsGuia(largo) {
  const w = wms({ cargado: false });
  const casos = CASOS.map((c, i) => Object.assign({}, c, { codigo: 'CAS-' + String(i + 1).padStart(4, '0') }));
  w.dejar(archivo(T0 - 10 * MIN, { casos, cabecera: Object.assign({ formato: 3 }, extrasGuia(largo)) }));
  assert.strictEqual(w.cargar().ok, true);
  w.guia = (tok, vista, edificio) => w.c('mandoGuia', tok, vista, edificio);
  return w;
}

test('mandoGuia: sin sesión no contesta; Repartir sigue en la portada de antes; cada quien la de su nivel', () => {
  const w = wmsGuia();
  for (const tok of [undefined, null, '', 'nada', 't999', 't71']) assert.throws(() => w.gas.ctx.mandoGuia(tok, 'directiva', '203'), SIN_SESION_GUIA, 'con el token ' + JSON.stringify(tok));
  const a = w.guia('t1');
  assert.deepStrictEqual([a.ok, a.portada, a.usar, a.guia], [true, 'repartir', 'portada', undefined], 'el Admin cae en Repartir, que se pinta como antes');
  assert.strictEqual(w.guia('t1', 'directiva').portada, 'directiva', 'y abre las otras en lectura');
  assert.deepStrictEqual(w.guia('t70'), { ok: false, motivo: 'sin_nivel' });
  assert.deepStrictEqual(w.guia('t10', 'directiva'), { ok: false, motivo: 'sin_portada' });
  const e = w.guia('t30', 'directiva', '101');
  assert.deepStrictEqual([e.portada, e.edificio, e.nivel], ['encargado', '203', 3], 'pedir otra portada u otro almacén no sirve');
  assert.ok(e.guia.casos.length > 0 && e.guia.casos.every((c) => c.edificio === '203'), 'solo los casos de su almacén');
  assert.ok(e.guia.casos.every((c) => /^CAS-\d{4}$/.test(c.codigo)), 'cada caso con su código corto');
  assert.ok(e.guia.casos.every((c) => 'dueno' in c && !('m2_puede' in c) && !('m2_contaron' in c)),
    'el dueño viaja (M2, pieza 4.2); quién puede qué de los demás, no');
  assert.deepStrictEqual([e.dato.viejo, e.dato.formato], [false, 3], 'sin aviso de dato viejo, y dice que el dato es del formato 3');
});
const SIN_SESION_GUIA = { message: 'Tu sesión venció. Vuelve a entrar.' };

test('mandoGuia al nivel 3: ni un monto en todo el objeto; los 12 meses llegan sin la merma en RD$', () => {
  const w = wmsGuia();
  for (const [tok, v, ed] of [['t30'], ['t31'], ['t1', 'encargado', '202'], ['t1', 'encargado', '101']]) {
    const r = w.guia(tok, v, ed);
    assert.strictEqual(r.portada, 'encargado');
    sinDinero(r, 'la guía del nivel 3 (' + tok + ' ' + (ed || '') + ')');
    const texto = JSON.stringify(r);
    DINERO_GUIA.forEach((m) => assert.ok(texto.indexOf(String(m)) < 0, 'trae el monto ' + m));
    const s = r.guia.series.ed[r.edificio];
    assert.deepStrictEqual([s.por_mes['2026-11'].exactitud, s.por_mes['2026-11'].merma_pct, s.por_mes['2026-11'].merma_rd], [r.edificio === '101' ? 97 : r.edificio === '202' ? 95 : 94, -0.5, undefined],
      'los 12 meses llegan (en «por_mes») con la exactitud y el porcentaje, sin la merma en RD$');
    assert.deepStrictEqual(Object.keys(r.guia.series.ed).sort(), [r.edificio, 'todos'].sort(), 'solo su almacén y el total');
    assert.deepStrictEqual(Object.keys(r.guia.agenda_tv.edificios), [r.edificio], 'la agenda de recepción, solo la de su almacén');
    assert.ok(r.guia.agenda_hoy.abiertas.every((x) => x.edificio === r.edificio), 'la agenda de hoy, solo la de su almacén');
    assert.ok(r.guia.sensibles.every((x) => !('rd' in x)), 'los sensibles, sin su monto');
  }
});

test('mandoGuia del nivel 4 en adelante: con montos, cada quien sus edificios, y la Directiva sin agenda de recepción', () => {
  const w = wmsGuia();
  const c = w.guia('t40');
  assert.strictEqual(c.portada, 'coordinador');
  assert.ok(c.guia.casos.some((x) => typeof x.monto === 'number') && c.guia.series.ed.todos.por_mes['2026-11'].merma_rd === -9001.5, 'con montos');
  assert.deepStrictEqual(Object.keys(c.guia.agenda_tv.edificios).sort(), ['101', '202', '203']);
  const c2 = w.guia('t41');
  assert.ok(c2.guia.casos.every((x) => x.edificio === '202' || x.edificio === '203'), 'el Coordinador de dos almacenes: solo los suyos');
  assert.deepStrictEqual([Object.keys(c2.guia.series.ed).sort(), Object.keys(c2.guia.agenda_tv.edificios).sort()], [['202', '203', 'todos'], ['202', '203']]);
  assert.ok(c2.guia.agenda_hoy.abiertas.every((x) => x.edificio !== '101'));
  const s = w.guia('t50', '', '203');
  assert.deepStrictEqual([s.portada, s.edificio], ['sucursal', '202'], 'la Sucursal no abre otra');
  assert.ok(s.guia.casos.every((x) => x.edificio === '202') && s.guia.sensibles[0].rd === -4004.5);
  const d = w.guia('t60');
  assert.strictEqual(d.portada, 'directiva');
  assert.ok(d.guia.casos.some((x) => x.edificio === 'sin') && d.guia.casos.some((x) => x.edificio === '101') && d.guia.casos.some((x) => x.edificio === '203'), 'la Directiva ve todo, también lo sin almacén');
  assert.strictEqual(d.guia.agenda_tv, null, 'la agenda de recepción no es de la Directiva');
  assert.deepStrictEqual(Object.keys(d.guia.series.ed).sort(), ['101', '202', '203', 'todos']);
});

test('mandoGuia con el formato 2: sin los 12 meses ni las agendas, y la portada sale igual con la línea base', () => {
  const w = wms();
  const r = w.c('mandoGuia', 't40');
  assert.deepStrictEqual([r.ok, r.guia.series, r.guia.agenda_tv, r.guia.agenda_hoy, r.guia.sensibles, r.dato.formato], [true, null, null, null, [], 2]);
  assert.ok(r.guia.linea_base.fecha && Object.keys(r.guia.linea_base.total).length > 0, 'la línea base, sí');
  assert.ok(r.guia.casos.every((c) => c.codigo === ''), 'sin código corto: el cierre de antes no lo manda');
});

test('mandoGuia queda armada con cada carga (en trozos si es grande) y a cada quien le sigue llegando solo lo suyo', () => {
  const w = wmsGuia(true);
  const llaves = () => Array.from(w.gas.cache.keys()).filter((k) => k.indexOf('mandog_') === 0 && /#n$/.test(k));
  assert.strictEqual(llaves().length, 8, 'al cargar quedan armadas la 3 y la 5 de cada edificio, la 4 y la 6');
  const grande = llaves().find((k) => /_coordinador_/.test(k));
  assert.ok(Number(w.gas.cache.get(grande)) >= 2, 'la del Coordinador, con las tres agendas largas, va en trozos');
  assert.deepStrictEqual([w.guia('t1', 'coordinador').ya_armada, w.guia('t1', 'encargado', '203').ya_armada], [true, true]);
  assert.strictEqual(w.guia('t40').ya_armada, undefined, 'eso solo se le dice al Admin');
  const quienes = () => JSON.stringify(['t30', 't31', 't40', 't50', 't60'].map((t) => Object.assign(w.guia(t), { ms: 0 })));
  const antes = quienes();
  w.gas.hojas.get('WMS_Alertas').v.length = 1;
  w.gas.hojas.get('WMS_Mando_Extra').v.length = 1;
  assert.strictEqual(quienes(), antes, 'idénticas, sin leer las hojas');
  // Lo guardado del nivel 3 ya va sin dinero.
  const de203 = llaves().find((k) => /_encargado_203#n$/.test(k)).replace(/#n$/, '');
  sinDinero(JSON.parse(w.c('_mandoCacheLeer_', w.gas.ctx.CacheService.getScriptCache(), de203)), 'lo guardado de la guía del nivel 3');
  // Si falta un trozo, se arma otra vez (no sale cortada).
  w.gas.cache.delete(grande.replace(/#n$/, '#1'));
  assert.strictEqual(w.guia('t1', 'coordinador').ya_armada, false);
  // Quién recibe qué se decide en cada llamada: al desactivarlo deja de ver, aunque su guía siga guardada.
  w.hoja.v.find((f) => String(f[0]) === '30')[5] = false;
  w.gas.ctx._sesionInvalidar_();
  assert.throws(() => w.gas.ctx.mandoGuia('t30'), SIN_SESION_GUIA);
});

// ── La 146 (04/12/2026): los ajustes cerrados sin firma y el aviso con la próxima vuelta del cierre ────────────────────

test('ajustes cerrados sin firma: cada quien los de su sucursal; el nivel 3 sin el valor; la Sucursal, los que llevarían su firma', () => {
  const w = wmsGuia();
  const ids = (r) => r.guia.ajustes.filas.map((f) => f.id).sort();
  const e = w.guia('t30');
  assert.deepStrictEqual([e.guia.ajustes.dias, e.guia.ajustes.copia, ids(e)], [30, '2026-11-25 10:40', ['CNT-3|A3']], 'el Encargado del 203: solo los del 203');
  assert.ok(e.guia.ajustes.filas.every((f) => !('monto' in f)) && e.guia.ajustes.filas[0].mismo === true, 'sin el valor, con sus señales');
  sinDinero(e, 'la guía del nivel 3 con los ajustes');
  const s = w.guia('t50');
  assert.deepStrictEqual(ids(s), ['CNT-1|A1'], 'el Encargado de Sucursal del 202: solo los que llevarían su firma');
  assert.strictEqual(s.guia.ajustes.filas[0].monto, -7707.5, 'con su valor');
  const c = w.guia('t40');
  assert.deepStrictEqual(ids(c), ['CNT-1|A1', 'CNT-2|A2', 'CNT-3|A3', 'CNT-4|A4'], 'el Coordinador: todos');
  assert.deepStrictEqual(ids(w.guia('t41')), ['CNT-1|A1', 'CNT-2|A2', 'CNT-3|A3'], 'el Coordinador de dos almacenes: los suyos');
  assert.strictEqual(w.guia('t60').guia.ajustes, null, 'la Directiva no tiene «Recepción y conteos»');
  assert.strictEqual(wms().c('mandoGuia', 't40').guia.ajustes, null, 'con el formato 2, no hay ajustes');
});

test('el aviso de dato viejo sale solo si ya pasó la próxima vuelta que publicó el cierre, con su margen', () => {
  const margen = 40 * MIN;
  const conProxima = (proxMs) => {
    const w = wms({ cargado: false });
    const a = archivo(T0 - 10 * MIN);
    a.revision.proxima = 'la que toque';
    a.revision.proxima_ms = proxMs;
    w.dejar(a);
    assert.strictEqual(w.cargar().ok, true);
    return w;
  };
  // Un pulso a las 10:50 que dice «la próxima, a las 11:20»: a las 11:59 (69 minutos) todavía no es viejo; a las 12:01, sí.
  const w = conProxima(T0 + 20 * MIN);
  assert.strictEqual(w.estado().proxima_ms, T0 + 20 * MIN, 'el WMS guarda la próxima vuelta');
  w.ahora = T0 + 20 * MIN + margen - MIN;
  assert.deepStrictEqual([w.portada('t30').dato.viejo, w.c('mandoGuia', 't40').dato.viejo], [false, false], 'antes de la próxima vuelta más el margen: sin aviso, aunque pase de una hora');
  w.ahora = T0 + 20 * MIN + margen + MIN;
  assert.deepStrictEqual([w.portada('t30').dato.viejo, w.c('mandoGuia', 't40').dato.viejo], [true, true], 'pasada la próxima vuelta y el margen: avisa (faltó una vuelta)');
  // El reporte del viernes a las 6:10 p. m. dice «la próxima, el lunes a las 7:30»: el sábado entero no avisa.
  const vie = Date.parse('2026-12-04T22:10:00Z'), lun = Date.parse('2026-12-07T11:30:00Z');
  const w2 = wms({ cargado: false });
  const a2 = archivo(vie);
  a2.revision.proxima_ms = lun;
  w2.ahora = vie + 5 * MIN;
  w2.dejar(a2);
  assert.strictEqual(w2.cargar().ok, true);
  // la sesión dura 6 horas: entre un día y otro se vuelve a entrar
  const entrar = () => w2.gas.ctx.CacheService.getScriptCache().put('wms_tok_t40', JSON.stringify({ id: '40', verMoneda: true, verIA: false, almacenes: [] }), 21600);
  for (const h of [Date.parse('2026-12-05T14:00:00Z'), Date.parse('2026-12-06T23:00:00Z'), lun + 30 * MIN]) {
    w2.ahora = h;
    entrar();
    assert.strictEqual(w2.portada('t40').dato.viejo, false, 'fuera de horario no avisa: ' + new Date(h).toISOString());
  }
  w2.ahora = lun + margen + MIN;
  entrar();
  assert.strictEqual(w2.portada('t40').dato.viejo, true, 'el lunes, si la vuelta de las 7:30 no llegó, avisa');
  // Un cierre que no dice su próxima vuelta: la regla de antes (más de una hora).
  const w3 = wms();
  w3.ahora = T0 + 49 * MIN;
  assert.strictEqual(w3.portada('t30').dato.viejo, false);
  w3.ahora = T0 + 51 * MIN;
  assert.strictEqual(w3.portada('t30').dato.viejo, true, 'sin la próxima vuelta, avisa con más de una hora');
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
  // M2, bloque 1 (02/12/2026): dos puertas más, las de «Quién responde». Esas piden la sesión con _sesion_ y, sin ella, lanzan.
  // M2, bloque 2 (02/12/2026): una más, la del buzón (mandoAccion), igual.
  // Rediseño R2 a R5 (03/12/2026): una más, mandoGuia (las cuatro portadas con el molde de la guía), también puerta.
  // M2, pieza 4.5 (08/12/2026): tres más, las de «Tanda y política» (mandoPoliticas, mandoArranqueGuardar y mandoPolitica).
  const PUERTAS = ['mandoAccion', 'mandoArranqueGuardar', 'mandoGuia', 'mandoPolitica', 'mandoPoliticas', 'mandoTablaGuardar', 'mandoTablas'];
  assert.deepStrictEqual(publicas.sort(), ['mandoAdmin', 'mandoCargarPublicacion', 'mandoPortada'].concat(PUERTAS).sort(), 'las diez funciones públicas del Centro de mando');
  const privadas = Object.keys(w.gas.ctx).filter((k) => /^_mando/.test(k) && typeof w.gas.ctx[k] === 'function');
  assert.ok(privadas.length > 20 && privadas.every((k) => /_$/.test(k)), 'todo lo demás termina en «_»: no se puede llamar desde el navegador');
  for (const tok of [undefined, null, '', 'nada', 't999', 't71', {}, 0]) {
    for (const f of publicas) {
      if (PUERTAS.indexOf(f) < 0) assert.strictEqual(w.c(f, tok, 'directiva', '203'), null, f + ' con el token ' + JSON.stringify(tok));
      else assert.throws(() => w.gas.ctx[f](tok, 'directiva', '203'), { message: 'Tu sesión venció. Vuelve a entrar.' }, f + ' con el token ' + JSON.stringify(tok));
    }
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
  assert.deepStrictEqual([coordSin.grupos, coordSin.cuenta, coordSin.rezago], [[], { vencidos: 0, criticos_vencidos: 0, rezago: 0 },
    { total: 0, criticos: 0, tanda: 0, cerrados: 0, perdida_rd: 0, perdida_casos: 0, por_cerrar_rd: 0, por_cerrar_casos: 0 }],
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
  assert.deepStrictEqual(coord.rezago, Object.assign({ total: 2, criticos: 1, tanda: 0, cerrados: 0 }, REZAGO_RD), 'el rezago va aparte, con sus críticos y su dinero');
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
  assert.deepStrictEqual([suc.cuenta, suc.rezago], [{ criticos_vencidos: 1, por_resolver: 2, vencidos: 1, rezago: 0 },
    { total: 0, criticos: 0, tanda: 0, cerrados: 0, perdida_rd: 0, perdida_casos: 0, por_cerrar_rd: 0, por_cerrar_casos: 0 }]);
  const dir = w.portada('t60');
  const T = kpiDe(CASOS);
  // Desde el 03/12/2026, arriba solo el día a día: sin a203-rez (pérdida) ni z-sin (por cerrar), que van en la línea del rezago.
  assert.deepStrictEqual([dir.dinero.perdida_rd, dir.dinero.perdida_casos, dir.dinero.por_cerrar_rd, dir.dinero.por_cerrar_casos],
    [Math.round((T.perdida_rd - MONTOS[8]) * 100) / 100, T.perdida_casos - 1, Math.round((T.por_cerrar_rd - MONTOS[6]) * 100) / 100, T.por_cerrar_casos - 1]);
  assert.deepStrictEqual([dir.dinero.merma_rd, dir.dinero.faltantes_rd, dir.dinero.sobrantes_rd, dir.dinero.fecha], [-2618402, -4703267, 2084865, '23/11/2026']);
  assert.deepStrictEqual(dir.decisiones.map((d) => [d.casos, d.rd]), [[2, Math.round((MONTOS[4] + 100) * 100) / 100]], 'las compras del 202 son una sola decisión');
  assert.deepStrictEqual(dir.sucursales.map((s) => [s.edificio, s.merma_pct, s.exactitud, s.tolerancia, s.criticos_vencidos, s.rezago]),
    [['101', 0.22, 91.8, 58.1, 1, 0], ['202', -6.31, 92.9, 45.1, 1, 0], ['203', -7.91, 81.1, 46.9, 0, 2]], 'por sucursal: los críticos vencidos sin el rezago, y el rezago en su columna');
  assert.deepStrictEqual([dir.cuenta, dir.rezago], [{ criticos_vencidos: 2 },
    Object.assign({ total: 2, criticos: 1, tanda: 0, cerrados: 0 }, REZAGO_RD, { por_cerrar_rd: MONTOS[6], por_cerrar_casos: 1 })],
    'la cuenta del rezago es de las tres sucursales; su dinero lleva también el caso sin almacén (03/12/2026)');
  assert.deepStrictEqual([dir.faltantes.length, dir.faltantes[0].rd, dir.faltantes[0].lineas, dir.meses.length, dir.meses[2], dir.top20_pct], [5, -566390, 8, 12, { mes: '2026-02', rd: -1195326 }, 65]);
  assert.deepStrictEqual(dir.metas, LINEA_BASE.metas);
});

test('el rezago llega con su dinero al Coordinador y a la Directiva (pérdida y por cerrar por separado); al Encargado de Almacén, no', () => {
  // Dirección, 02/12/2026: «En las portadas de la Directiva y del Coordinador, el rezago sale con su monto, aparte de lo del día».
  const mas = [
    caso('b101-rez', '101', 'Logística', { vencido: true, rezago: true, vence_en: -15, horas: 500, naturaleza: 'por_cerrar', monto: 4321.09 }),
    caso('Xb101-rez', '101', 'Logística', { vencido: true, rezago: true, vence_en: -40, horas: 900, naturaleza: 'perdida', monto: 777.77, en_espera_de: 'Una política de prueba' }),
  ];
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN, { casos: CASOS.concat(mas) }));
  w.cargar();
  const dinero = (z) => [z.total, z.perdida_rd, z.perdida_casos, z.por_cerrar_rd, z.por_cerrar_casos];
  assert.deepStrictEqual(dinero(w.portada('t40').rezago), [3, MONTOS[8], 1, 4321.09, 1],
    'Coordinador de todo: la pérdida del 203 y lo por cerrar del 101; lo que espera política no cuenta, y el caso «otro» no es dinero');
  assert.deepStrictEqual(dinero(w.portada('t41').rezago), [2, MONTOS[8], 1, 0, 0], 'Coordinador de la 202 y el 203: solo lo de sus almacenes');
  assert.deepStrictEqual(dinero(w.portada('t60').rezago), [3, MONTOS[8], 1, Math.round((4321.09 + MONTOS[6]) * 100) / 100, 2],
    'Directiva: la cuenta es de las tres sucursales; el dinero lleva también el caso sin almacén, que desde el 03/12/2026 ya no está arriba');
  const enc = w.portada('t31');
  assert.strictEqual(enc.rezago.total, 1, 'el Encargado del 101 sí ve que tiene rezago');
  sinDinero(enc, 'el rezago del Encargado de Almacén');
  assert.ok(JSON.stringify(enc).indexOf('4321') < 0 && JSON.stringify(enc).indexOf('777') < 0, 'ni el dinero de su rezago');
  // La Sucursal también, desde el 03/12/2026 («Portadas: sí, en las cinco»).
  assert.deepStrictEqual(dinero(w.portada('t1', 'sucursal', '101').rezago), [1, 0, 0, 4321.09, 1], 'Sucursal del 101: su rezago, sin lo que espera política');
});

test('arriba, la pérdida y lo por cerrar son solo del día a día; el rezago va en su propia línea, con su dinero (las cinco portadas)', () => {
  // Dirección, 03/12/2026: «Portadas: sí, en las cinco. «Pérdida abierta» y «Por cerrar» son solo del día a día. El rezago
  // va en su propia línea, con su dinero, debajo y aparte.»
  const w = wms();
  const r2 = (x) => Math.round(x * 100) / 100;
  const dia = (l) => {
    const v = l.filter((c) => !c.en_espera_de && !c.rezago), s = (x) => r2(x.reduce((a, c) => a + c.monto, 0));
    const p = v.filter((c) => c.naturaleza === 'perdida'), q = v.filter((c) => c.naturaleza === 'por_cerrar');
    return { perdida_rd: s(p), perdida_casos: p.length, por_cerrar_rd: s(q), por_cerrar_casos: q.length };
  };
  const cuatro = (z) => ({ perdida_rd: z.perdida_rd, perdida_casos: z.perdida_casos, por_cerrar_rd: z.por_cerrar_rd, por_cerrar_casos: z.por_cerrar_casos });
  const dir = w.portada('t60'), T = kpiDe(CASOS);
  assert.deepStrictEqual(cuatro(dir.dinero), dia(CASOS), 'Directiva: arriba, solo el día a día');
  assert.deepStrictEqual(cuatro(dir.rezago), { perdida_rd: MONTOS[8], perdida_casos: 1, por_cerrar_rd: MONTOS[6], por_cerrar_casos: 1 },
    'Directiva: la línea del rezago lleva también el caso sin almacén (z-sin), para que no se pierda de ningún lado');
  assert.deepStrictEqual([r2(dir.dinero.perdida_rd + dir.rezago.perdida_rd), dir.dinero.perdida_casos + dir.rezago.perdida_casos,
    r2(dir.dinero.por_cerrar_rd + dir.rezago.por_cerrar_rd), dir.dinero.por_cerrar_casos + dir.rezago.por_cerrar_casos],
    [T.perdida_rd, T.perdida_casos, T.por_cerrar_rd, T.por_cerrar_casos], 'el día a día más el rezago es lo que se veía arriba antes');
  assert.deepStrictEqual(dir.sucursales.map((s) => [s.edificio, s.perdida_rd, s.por_cerrar_rd]),
    ['101', '202', '203'].map((e) => { const d = dia(CASOS.filter((c) => c.edificio === e)); return [e, d.perdida_rd, d.por_cerrar_rd]; }),
    'por sucursal: también solo el día a día (el 203 deja fuera su rezago)');
  const suc = w.portada('t1', 'sucursal', '203');
  assert.deepStrictEqual(cuatro(suc.dinero), dia(CASOS.filter((c) => c.edificio === '203')), 'Sucursal del 203: arriba, solo el día a día');
  assert.deepStrictEqual(cuatro(suc.rezago), { perdida_rd: MONTOS[8], perdida_casos: 1, por_cerrar_rd: 0, por_cerrar_casos: 0 }, 'y su rezago, con su dinero');
  assert.deepStrictEqual(cuatro(w.portada('t50').rezago), { perdida_rd: 0, perdida_casos: 0, por_cerrar_rd: 0, por_cerrar_casos: 0 }, 'la 202 no tiene rezago: su línea va en cero');
  assert.deepStrictEqual(cuatro(w.portada('t40').rezago), REZAGO_RD, 'el Coordinador sigue igual: el rezago de sus almacenes');
  sinDinero(w.portada('t30'), 'el Encargado de Almacén sigue sin montos');
  sinDinero(w.portada('t1', 'encargado', '203'), 'tampoco cuando el Admin la mira');
  // Las cifras del cotejo dicen lo mismo que las portadas.
  const c = w.c('mandoAdmin', 't1', 'cifras').cifras;
  assert.deepStrictEqual([cuatro(c.directiva.dinero), cuatro(c.directiva.rezago), cuatro(c.porEdificio['203'].sucursal.dinero), cuatro(c.porEdificio['203'].sucursal.rezago)],
    [cuatro(dir.dinero), cuatro(dir.rezago), cuatro(suc.dinero), cuatro(suc.rezago)]);
});

test('Repartir: el cuadro área × edificio, el rezago por celda y cómo se mueven los casos', () => {
  const w = wms();
  const r = w.portada('t1');
  assert.deepStrictEqual(r.cuenta, { abiertos: 10, sin_dueno: 10, del_dia: 7, rezago: 3, celdas: 7, celdas_sin_dueno: 7 });
  assert.deepStrictEqual(r.celdas['Inventario|203'], { casos: 3, rezago: 1, dias: 16, con_dueno: 0, duenos: [] }, 'casos, rezago y los días hábiles del más viejo; todavía sin dueño');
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
  assert.deepStrictEqual(w.portada('t50').rezago, { total: 0, criticos: 0, tanda: 4, cerrados: 4, perdida_rd: 0, perdida_casos: 0, por_cerrar_rd: 0, por_cerrar_casos: 0 },
    'Sucursal 202: la tanda entera resuelta (y su rezago, sin dinero)');
  assert.deepStrictEqual(w.portada('t41').rezago, Object.assign({ total: 2, criticos: 1, tanda: 9, cerrados: 7 }, REZAGO_RD), 'Coordinador de la 202 y el 203: la suma de sus dos almacenes');
  assert.deepStrictEqual(w.portada('t60').rezago, Object.assign({ total: 2, criticos: 1, tanda: 9, cerrados: 7 }, REZAGO_RD, { por_cerrar_rd: MONTOS[6], por_cerrar_casos: 1 }),
    'Directiva: las tres sucursales (el dinero, también con el caso sin almacén)');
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
  assert.deepStrictEqual([w.gas.ctx._expoEntra_('WMS_Alertas'), w.gas.ctx._expoEntra_('WMS_KPI_Diario'), w.gas.ctx._expoEntra_('WMS_Mando_Extra'), w.gas.ctx._expoEntra_('WMS_Usuarios')],
    [false, false, false, true]);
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

// ── M2 «Actuar», bloque 1 · Quién responde (02/12/2026) ─────────────────────
//
// Qué cuidan (la prueba de 5 minutos del bloque, más lo que no se ve en ella):
//   - las dos puertas: sin sesión no contestan; a quien no es el Admin le dicen que no tiene permiso; y no escriben nada;
//   - poner un dueño y una segunda firma: quedan en sus hojas y cada cambio deja su fila en WMS_Auditoria;
//   - los cuatro avisos, con datos hechos para eso, no bloquean; lo que no puede ser, sí se rechaza;
//   - el archivo que el reloj le deja al cierre (mando_wms.json), solo cuando algo cambió;
//   - «Repartir» enseña los dueños que el cierre le puso a cada caso, y una hoja de antes del bloque se sigue leyendo.

const SIN_SESION = { message: 'Tu sesión venció. Vuelve a entrar.' }, SIN_PERMISO = { message: 'No tienes permiso para esto.' };
const guardarTabla = (w, tok, tabla, llave, campo, valor, antes) => w.c('mandoTablaGuardar', tok, Object.assign({ tabla, llave, campo, valor }, antes === undefined ? {} : { antes }));
const auditoriaDe = (w) => { const h = w.gas.hojas.get('WMS_Auditoria'); return h ? h.v.slice(1).map((f) => [String(f[1]), f[2], f[5], String(f[6]), String(f[7])]) : []; };
const INV203 = { Area: 'Inventario', AlmacenID: '203' };

test('«Quién responde»: sin sesión las puertas no contestan; a quien no es el Admin le dicen que no tiene permiso; y nada se escribe', () => {
  const w = wms();
  const cambio = { tabla: 'areas', llave: INV203, campo: 'Dueno', valor: '30' };
  for (const tok of [undefined, null, '', 'nada', 't999', 't71']) {
    assert.throws(() => w.gas.ctx.mandoTablas(tok), SIN_SESION, 'mirar, con el token ' + JSON.stringify(tok));
    assert.throws(() => w.gas.ctx.mandoTablaGuardar(tok, cambio), SIN_SESION, 'guardar, con el token ' + JSON.stringify(tok));
  }
  // El usuario 5 tiene el rol ADMIN pero no es el 1 ni el 2; los demás son de los niveles 3 a 6 y uno sin nivel.
  for (const tok of ['t5', 't30', 't40', 't50', 't60', 't70']) {
    assert.throws(() => w.gas.ctx.mandoTablas(tok), SIN_PERMISO, 'mirar, como ' + tok);
    assert.throws(() => w.gas.ctx.mandoTablaGuardar(tok, cambio), SIN_PERMISO, 'guardar, como ' + tok);
  }
  assert.deepStrictEqual([w.gas.hojas.get('WMS_Mando_Areas'), w.gas.hojas.get('WMS_Auditoria'), w.gas.props.get('MANDO_WMS')], [undefined, undefined, undefined],
    'ni una hoja nueva, ni una fila de auditoría, ni nada pendiente de salir');
});

test('«Quién responde»: el Admin pone un dueño y una segunda firma; quedan en sus hojas y cada cambio deja su fila en WMS_Auditoria', () => {
  const w = wms();
  const vacio = w.c('mandoTablas', 't1');
  assert.deepStrictEqual([vacio.ok, vacio.areas, vacio.config, vacio.sic, vacio.avisos, vacio.cambios], [true, [], [], [], [], []], 'al principio no hay nada');
  assert.deepStrictEqual([vacio.almacenes, vacio.empresas], [['101', '102', '202', '203'], ['DPE', 'OPT']]);
  assert.deepStrictEqual(vacio.areasConocidas, ['Inventario', 'Almacén', 'Despacho', 'Saldos', 'Logística', 'Sistemas', 'Facturación'], 'las siete áreas, tengan casos hoy o no');
  assert.deepStrictEqual(vacio.cierre, { pendiente: false, enviado_ms: 0, enviado: '', falla: '', usada: '', usada_ms: 0, estado: '', registro: '', origen: 'prueba' });
  assert.strictEqual(w.gas.hojas.get('WMS_Mando_Areas'), undefined, 'mirar no crea las hojas');
  // Las personas van por su número: ni un nombre, ni una clave.
  assert.deepStrictEqual([vacio.usuarios.find((u) => u.id === '30'), vacio.usuarios.find((u) => u.id === '71'), vacio.usuarios.find((u) => u.id === '70')],
    [{ id: '30', nivel: 3, activo: true }, { id: '71', nivel: 3, activo: false }, { id: '70', nivel: 0, activo: true }]);
  assert.ok(!/Encargado|Admin Uno|Coordinador|clave-de-prueba/.test(JSON.stringify(vacio)), 'no viaja ningún nombre ni ninguna clave');

  let r = guardarTabla(w, 't1', 'areas', INV203, 'Dueno', '30', '');
  assert.deepStrictEqual([r.ok, r.guardado, r.cierre.pendiente], [true, true, true]);
  assert.deepStrictEqual(r.areas, [{ Area: 'Inventario', AlmacenID: '203', Dueno: '30', DuenoSinRecepcion: '', Seguimiento: '' }]);
  const hoja = w.gas.hojas.get('WMS_Mando_Areas');
  assert.deepStrictEqual([Array.from(hoja.v[0]), Array.from(hoja.v[1])], [['Area', 'AlmacenID', 'Dueno', 'DuenoSinRecepcion', 'Seguimiento'], ['Inventario', '203', '30', '', '']],
    'la hoja nace con sus columnas; el almacén y la persona quedan como texto');
  r = guardarTabla(w, 't2', 'config', { AlmacenID: '203' }, 'FirmaTitular', '50', '');
  assert.strictEqual(r.guardado, true);
  r = guardarTabla(w, 't2', 'config', { AlmacenID: '203' }, 'FirmaDesde', '5000', '');
  assert.deepStrictEqual(r.config, [{ AlmacenID: '203', Nivel4: '', Nivel5: '', FirmaTitular: '50', FirmaAlterno: '', FirmaDesde: 5000, RegistraSIC: '', RegistraSICAlterno: '' }]);
  assert.deepStrictEqual(auditoriaDe(w), [['1', 'mando_areas', 'Dueño · Inventario del 203', '', '30'], ['2', 'mando_config', 'Segunda firma, titular · almacén 203', '', '50'],
    ['2', 'mando_config', 'Segunda firma, desde RD$ · almacén 203', '', '5000']], 'una fila por cambio: quién, qué, cómo estaba y cómo quedó');
  assert.ok(w.gas.escrituras.filter((e) => /^WMS_Mando_|^WMS_Auditoria$/.test(e.hoja)).every((e) => e.conCandado), 'todo se escribe con el candado tomado');

  // Guardar lo mismo no deja fila. Cambiarlo, sí, y sobre el mismo renglón.
  r = guardarTabla(w, 't1', 'areas', INV203, 'Dueno', '30', '30');
  assert.deepStrictEqual([r.ok, r.guardado, auditoriaDe(w).length], [true, false, 3], 'lo que no cambia no deja fila');
  r = guardarTabla(w, 't1', 'areas', { Area: 'inventario', AlmacenID: 203 }, 'Seguimiento', '2', '');
  assert.deepStrictEqual([r.areas, w.filas('WMS_Mando_Areas').length], [[{ Area: 'Inventario', AlmacenID: '203', Dueno: '30', DuenoSinRecepcion: '', Seguimiento: '2' }], 1], 'el área se reconoce sin mirar mayúsculas');
  r = guardarTabla(w, 't1', 'areas', INV203, 'Dueno', '', '30');
  assert.deepStrictEqual([r.areas[0].Dueno, auditoriaDe(w).pop()], ['', ['1', 'mando_areas', 'Dueño · Inventario del 203', '30', '']], 'quitar al dueño también queda anotado');
  // Lo guardado para el resumen de la Directiva: lo de los últimos siete días, de lo más nuevo a lo más viejo.
  assert.deepStrictEqual(r.cambios.map((c) => [c.quien, c.campo, c.antes, c.despues]).slice(0, 2),
    [['1', 'Dueño · Inventario del 203', '30', ''], ['1', 'Seguimiento · Inventario del 203', '', '2']]);
  assert.deepStrictEqual([r.cambios.length, r.dias], [5, 7]);
  w.gas.hojas.get('WMS_Auditoria').v[1][0] = new Date(T0 - 8 * 24 * 60 * MIN);
  assert.strictEqual(w.c('mandoTablas', 't1').cambios.length, 4, 'uno de hace ocho días ya no sale');
  w.gas.candado.ocupado = true;
  r = guardarTabla(w, 't1', 'areas', INV203, 'Dueno', '31', '');
  assert.deepStrictEqual([r.ok, r.error, r.areas[0].Dueno], [false, 'Otra persona está guardando. Intenta de nuevo.', ''], 'con el WMS ocupado no guarda, y lo dice');
});

test('«Quién responde»: si otra persona cambió el dato mientras tanto, no se pisa', () => {
  const w = wms();
  guardarTabla(w, 't1', 'areas', INV203, 'Dueno', '30', '');
  // La pantalla del usuario 2 todavía enseña la celda vacía.
  let r = guardarTabla(w, 't2', 'areas', INV203, 'Dueno', '31', '');
  assert.deepStrictEqual([r.ok, r.areas[0].Dueno], [false, '30'], 'no se guarda, y vuelve como quedó');
  assert.match(r.error, /Otra persona cambió ese dato/);
  assert.strictEqual(auditoriaDe(w).length, 1);
  // Y si el cambio del otro entra justo mientras esta llamada espera el candado, tampoco.
  w.gas.candado.alTomar = () => { w.gas.hojas.get('WMS_Mando_Areas').v[1][2] = '32'; };
  r = guardarTabla(w, 't2', 'areas', INV203, 'Dueno', '31', '30');
  assert.deepStrictEqual([r.ok, r.areas[0].Dueno, auditoriaDe(w).length], [false, '32', 1], 'la celda se relee dentro del candado');
  r = guardarTabla(w, 't2', 'areas', INV203, 'Dueno', '31', '32');
  assert.deepStrictEqual([r.ok, r.areas[0].Dueno], [true, '31'], 'con lo que de verdad hay, sí');
});

test('«Quién responde»: lo que no puede ser se rechaza, sin escribir', () => {
  const w = wms();
  const no = (tabla, llave, campo, valor, patron) => {
    const r = guardarTabla(w, 't1', tabla, llave, campo, valor);
    assert.strictEqual(r.ok, false, JSON.stringify([tabla, llave, campo, valor]));
    assert.match(r.error, patron);
  };
  const C203 = { AlmacenID: '203' };
  no('otra', INV203, 'Dueno', '30', /No conozco esa tabla/);
  no('areas', INV203, 'Password', '30', /no se puede cambiar/);
  no('areas', INV203, 'AlmacenID', '202', /no se puede cambiar/);
  no('areas', { Area: 'Finanzas', AlmacenID: '203' }, 'Dueno', '30', /Esa área no está/);
  no('areas', { Area: 'Inventario', AlmacenID: '999' }, 'Dueno', '30', /Ese almacén no es/);
  no('areas', INV203, 'Dueno', '999', /No existe el usuario 999/);
  no('areas', INV203, 'Dueno', '71', /está inactivo/);
  no('config', C203, 'FirmaDesde', 'cinco mil', /El monto va en RD\$/);
  no('config', C203, 'FirmaDesde', -1, /El monto va en RD\$/);
  no('sic', { UsuarioID: '999', Empresa: 'DPE', UsuarioSIC: '20' }, 'Hasta', '', /No existe ese usuario/);
  no('sic', { UsuarioID: '30', Empresa: 'OTRA', UsuarioSIC: '20' }, 'Hasta', '', /DPE u OPT/);
  no('sic', { UsuarioID: '30', Empresa: 'DPE', UsuarioSIC: 'veinte' }, 'Hasta', '', /es un número/);
  no('sic', { UsuarioID: '30', Empresa: 'DPE', UsuarioSIC: '20' }, 'Hasta', '31/12/2026', /2026-12-31/);
  no('sic', { UsuarioID: '30', Empresa: 'DPE', UsuarioSIC: '20' }, 'Hasta', '2026-02-30', /2026-12-31/);
  for (const d of [undefined, null, 'texto', 7, []]) assert.strictEqual(w.c('mandoTablaGuardar', 't1', d).ok, false, 'con ' + JSON.stringify(d));
  // El Coordinador de Operaciones (el nivel 4 del almacén) nunca firma ajustes; y nadie es alterno de sí mismo.
  assert.strictEqual(guardarTabla(w, 't1', 'config', C203, 'Nivel4', '40').ok, true);
  no('config', C203, 'FirmaTitular', '40', /El nivel 4 \(Coordinador de Operaciones\) no firma ajustes/);
  no('config', C203, 'FirmaAlterno', '40', /no firma ajustes/);
  assert.strictEqual(guardarTabla(w, 't1', 'config', C203, 'FirmaTitular', '50').ok, true);
  no('config', C203, 'FirmaAlterno', '50', /tiene que ser otra persona que el titular/);
  no('config', C203, 'Nivel4', '50', /no firma ajustes/);
  assert.strictEqual(guardarTabla(w, 't1', 'config', C203, 'RegistraSIC', '2').ok, true);
  no('config', C203, 'RegistraSICAlterno', '2', /tiene que ser otra persona/);
  assert.strictEqual(guardarTabla(w, 't1', 'areas', { Area: 'Logística', AlmacenID: '101' }, 'Dueno', '30').ok, true);
  no('areas', { Area: 'Logística', AlmacenID: '101' }, 'DuenoSinRecepcion', '30', /El segundo dueño tiene que ser otra persona/);
  assert.deepStrictEqual([w.filas('WMS_Mando_Config').length, w.filas('WMS_Mando_Areas').length, w.gas.hojas.get('WMS_Mando_SIC'), auditoriaDe(w).length], [1, 1, undefined, 4],
    'solo quedó lo que sí se podía: cuatro cambios');
  assert.deepStrictEqual(w.c('mandoTablas', 't1').config[0], { AlmacenID: '203', Nivel4: '40', Nivel5: '', FirmaTitular: '50', FirmaAlterno: '', FirmaDesde: '', RegistraSIC: '2', RegistraSICAlterno: '' });
});

test('«Quién responde»: los cuatro avisos salen y no bloquean', () => {
  const w = wms();
  const avisos = () => w.c('mandoTablas', 't1').avisos;
  const pon = (tabla, llave, campo, valor) => { const r = guardarTabla(w, 't1', tabla, llave, campo, valor); assert.strictEqual(r.ok, true, JSON.stringify([llave, campo, valor]) + ': ' + r.error); return r; };
  const C203 = { AlmacenID: '203' };
  // 1. Un dueño de nivel 1 o 2 (no tiene portada), o sin nivel.
  pon('areas', { Area: 'Despacho', AlmacenID: '203' }, 'Dueno', '10');
  pon('areas', { Area: 'Almacén', AlmacenID: '203' }, 'Dueno', '10');
  pon('areas', { Area: 'Sistemas', AlmacenID: '203' }, 'Dueno', '20');
  pon('areas', { Area: 'Saldos', AlmacenID: '203' }, 'Dueno', '70');
  assert.deepStrictEqual(avisos(), [
    { tipo: 'dueno', texto: 'El usuario 10 es dueño de Despacho del 203, Almacén del 203 y es de nivel 1: ese nivel no tiene portada en el Centro de mando.' },
    { tipo: 'dueno', texto: 'El usuario 20 es dueño de Sistemas del 203 y es de nivel 2: ese nivel no tiene portada en el Centro de mando.' },
    { tipo: 'dueno', texto: 'El usuario 70 es dueño de Saldos del 203 y no tiene nivel: no ve el Centro de mando.' }], 'un aviso por persona, no uno por celda');
  ['Despacho', 'Almacén', 'Sistemas', 'Saldos'].forEach((a) => pon('areas', { Area: a, AlmacenID: '203' }, 'Dueno', ''));
  assert.deepStrictEqual(avisos(), [], 'al quitarlos, los avisos se van');
  // 2. Alguien dos veces en una escalera: dueño y nivel 4 del mismo almacén.
  pon('config', C203, 'Nivel4', '40');
  pon('areas', { Area: 'Saldos', AlmacenID: '203' }, 'Dueno', '40');
  pon('areas', { Area: 'Saldos', AlmacenID: '202' }, 'Dueno', '40');
  assert.deepStrictEqual(avisos(), [{ tipo: 'escalera', texto: 'El usuario 40 está dos veces en la escalera: es dueño y nivel 4 de Saldos del 203. Sus casos vencidos suben directo al nivel 5.' }],
    'en la 202, donde no es el nivel 4, no avisa');
  pon('areas', { Area: 'Saldos', AlmacenID: '203' }, 'Dueno', '');
  pon('areas', { Area: 'Saldos', AlmacenID: '202' }, 'Dueno', '');
  // 3. La segunda firma, en manos del Encargado de Almacén (el dueño de Inventario, Almacén o Despacho).
  pon('areas', INV203, 'Dueno', '30');
  pon('config', C203, 'FirmaTitular', '30');
  pon('config', C203, 'FirmaAlterno', '50');
  assert.deepStrictEqual(avisos(), [{ tipo: 'firma', texto: 'El usuario 30 tiene la segunda firma del 203 y es también su Encargado de Almacén: firmaría dos veces el mismo ajuste.' }]);
  pon('config', C203, 'FirmaTitular', '60');
  assert.deepStrictEqual(avisos(), []);
  // 4. Un usuario del SIC cruzado con más de una persona. Solo lo vigente.
  let r = pon('sic', { UsuarioID: '30', Empresa: 'opt', UsuarioSIC: '27' }, 'Hasta', '');
  assert.deepStrictEqual([r.guardado, r.sic], [true, [{ UsuarioID: '30', Empresa: 'OPT', UsuarioSIC: '27', Hasta: '' }]], 'cruzar a alguien es un cambio aunque no lleve fecha de fin');
  assert.deepStrictEqual(auditoriaDe(w).pop(), ['1', 'mando_sic', 'Usuario del SIC · OPT 27 · usuario 30', 'sin cruzar', 'cruzado']);
  pon('sic', { UsuarioID: '31', Empresa: 'OPT', UsuarioSIC: 27 }, 'Hasta', '');
  pon('sic', { UsuarioID: '31', Empresa: 'DPE', UsuarioSIC: '27' }, 'Hasta', '');
  assert.deepStrictEqual(avisos(), [{ tipo: 'sic', texto: 'El usuario 27 del SIC de OPT está cruzado con más de una persona: los usuarios 30 y 31. Lo que ese usuario registre en el SIC se toma como hecho por todos ellos.' }],
    'el mismo número en la otra empresa es otro usuario');
  r = pon('sic', { UsuarioID: '31', Empresa: 'OPT', UsuarioSIC: '27' }, 'Hasta', '2026-11-20');
  assert.deepStrictEqual([r.avisos, w.filas('WMS_Mando_SIC').length], [[], 3], 'el que dejó de serlo el 20/11 se queda en la hoja, con su fecha de fin, y ya no avisa');
  assert.deepStrictEqual(auditoriaDe(w).pop(), ['1', 'mando_sic', 'Usuario del SIC · OPT 27 · usuario 31', 'sin fecha de fin', 'hasta el 2026-11-20']);
  assert.deepStrictEqual(pon('sic', { UsuarioID: '31', Empresa: 'OPT', UsuarioSIC: '27' }, 'Hasta', '2026-11-25').avisos.length, 1, 'hasta hoy, todavía cuenta');
  // Una persona con letras en su número («A6»): se reconoce igual en mayúsculas que en minúsculas.
  w.hoja.v.push(['A6', 'Persona de Prueba', 'clave-de-prueba-A6', '101,102', 'ALMACEN', true, 'conteo', '', '', '', 3]);
  assert.strictEqual(pon('areas', { Area: 'Logística', AlmacenID: '101' }, 'Dueno', 'a6').areas.find((a) => a.Area === 'Logística').Dueno, 'A6');
});

test('«Quién responde»: el reloj le deja al cierre mando_wms.json, solo cuando la tabla cambió', () => {
  const w = wms();
  const archivos = () => w.carpeta.archivos().filter((f) => f.getName() === 'mando_wms.json');
  const leer = () => JSON.parse(archivos()[0].getBlob().getDataAsString());
  w.gas.ctx._mandoInstalarDisparador_();
  const reloj = () => w.gas.ctx.mandoCargarPublicacion({ triggerUid: w.gas.disparadores[0].uid, authMode: w.gas.ctx.ScriptApp.AuthMode.FULL });
  reloj();
  assert.strictEqual(archivos().length, 0, 'sin cambios no sale nada');
  guardarTabla(w, 't1', 'areas', INV203, 'Dueno', '30');
  guardarTabla(w, 't1', 'config', { AlmacenID: '203' }, 'FirmaDesde', 5000);
  guardarTabla(w, 't1', 'sic', { UsuarioID: '30', Empresa: 'DPE', UsuarioSIC: '20' }, 'Hasta', '');
  assert.strictEqual(archivos().length, 0, 'guardar no saca el archivo: lo saca el reloj');
  assert.strictEqual(w.c('mandoTablas', 't1').cierre.pendiente, true);
  w.ahora = T0 + 3 * MIN;
  reloj();
  assert.strictEqual(archivos().length, 1);
  const d = leer();
  assert.deepStrictEqual([d.formato, d.origen, d.generado, d.generado_ms], [1, 'prueba', '2026-11-25 11:03:00', T0 + 3 * MIN], 'el origen lo pone el servidor: en cualquier libro que no diga otra cosa, «prueba»');
  assert.deepStrictEqual(d.hojas.WMS_Mando_Areas, { columnas: ['Area', 'AlmacenID', 'Dueno', 'DuenoSinRecepcion', 'Seguimiento'], filas: [['Inventario', '203', '30', '', '']], total: 1 });
  assert.deepStrictEqual(d.hojas.WMS_Mando_Config.filas, [['203', '', '', '', '', 5000, '', '']]);
  assert.deepStrictEqual(d.hojas.WMS_Mando_SIC, { columnas: ['UsuarioID', 'Empresa', 'UsuarioSIC', 'Hasta'], filas: [['30', 'DPE', '20', '']], total: 1 });
  assert.ok(!/Encargado|clave-de-prueba/.test(JSON.stringify(d)), 'al cierre tampoco le va ningún nombre');
  const c = w.c('mandoTablas', 't1').cierre;
  assert.deepStrictEqual([c.pendiente, c.enviado, c.falla], [false, '2026-11-25 11:03:00', '']);
  const id = archivos()[0].getId();
  w.ahora = T0 + 8 * MIN;
  reloj();
  assert.deepStrictEqual([archivos().length, leer().generado_ms], [1, T0 + 3 * MIN], 'la vuelta siguiente, sin cambios, no lo toca');
  guardarTabla(w, 't1', 'areas', INV203, 'Seguimiento', '2');
  w.gas.props.set('MANDO_ORIGEN', 'original');
  w.ahora = T0 + 13 * MIN;
  reloj();
  assert.deepStrictEqual([archivos().length, archivos()[0].getId(), leer().generado_ms, leer().origen, leer().hojas.WMS_Mando_Areas.filas[0][4]], [1, id, T0 + 13 * MIN, 'original', '2'],
    'el cambio siguiente escribe sobre el mismo archivo: nunca hay dos');
  // «Cargar ahora», del Admin, también lo saca, y lo dice.
  guardarTabla(w, 't1', 'areas', INV203, 'Seguimiento', '');
  assert.match(w.c('mandoAdmin', 't1', 'cargar').texto, /La tabla de responsables salió para el cierre\./);
  // Si la carpeta no se deja escribir, queda pendiente y anotado; no tumba la carga.
  guardarTabla(w, 't1', 'areas', INV203, 'Seguimiento', '2');
  archivos()[0].setContent = () => { throw new Error('Drive no deja escribir'); };
  w.ahora = T0 + 18 * MIN;
  assert.strictEqual(typeof reloj(), 'string', 'el reloj termina su vuelta');
  const mal = w.c('mandoTablas', 't1').cierre;
  assert.deepStrictEqual([mal.pendiente, mal.falla], [true, 'Drive no deja escribir']);
});

test('«Repartir» enseña a quién le puso el cierre cada caso, y guarda con qué tabla trabajó', () => {
  const w = wms({ cargado: false });
  const casos = CASOS.map((c) => Object.assign({}, c));
  casos.filter((c) => c.edificio === '203' && c.area === 'Inventario').forEach((c, i) => Object.assign(c, { con_responsable: true, dueno: i === 0 ? '7' : '30', seguimiento: '2' }));
  w.dejar(archivo(T0 - 10 * MIN, { casos, cabecera: { responsables: { estado: 'ok', generado: '2026-11-25 10:40:00', generado_ms: T0 - 20 * MIN, registro: 'ok' } } }));
  assert.strictEqual(w.cargar().nuevo, true);
  const f = w.gas.hojas.get('WMS_Alertas').v.find((x) => x[0] === 'a203-hoy');
  assert.deepStrictEqual([w.gas.hojas.get('WMS_Alertas').v[0].slice(23, 28), f.slice(22, 28), f.slice(28)],
    [['Dueno', 'Seguimiento', 'Codigo', 'M2Estado', 'M2Texto'], [true, '7', '2', '', '', ''], ['', '', '', '', false, false, '', '', '', '', '']],
    'el dueño y el seguimiento van después de las 23 de siempre, como texto (y después el código corto y lo de M2, vacíos con un archivo del formato 2)');
  const r = w.portada('t1');
  assert.deepStrictEqual(r.celdas['Inventario|203'], { casos: 3, rezago: 1, dias: 16, con_dueno: 3, duenos: ['30', '7'] }, 'la celda dice quiénes son, por su número');
  assert.deepStrictEqual([r.celdas['Logística|203'].duenos, r.cuenta.sin_dueno, r.cuenta.celdas_sin_dueno], [[], 7, 6]);
  assert.deepStrictEqual(w.estado().responsables, { estado: 'ok', generado: '2026-11-25 10:40:00', generado_ms: T0 - 20 * MIN, registro: 'ok' });
  assert.deepStrictEqual(w.estado().areas, ['Despacho', 'Facturación', 'Inventario', 'Logística', 'Sistemas']);
  assert.deepStrictEqual([w.c('mandoTablas', 't1').cierre.usada, w.c('mandoTablas', 't1').cierre.estado], ['2026-11-25 10:40:00', 'ok']);
  // A los demás niveles el dueño no les cambia la portada (los botones para actuar son del bloque 2).
  assert.ok(!/dueno|seguimiento/.test(JSON.stringify(w.portada('t30'))));
  // Un área que el cierre publique y no esté entre las siete también se puede repartir.
  w.ahora = T0 + 30 * MIN;
  w.dejar(archivo(T0 + 20 * MIN, { cabecera: { areas: ['Inventario', 'Compras'] } }));
  w.cargar();
  assert.strictEqual(w.estado().responsables, null, 'un archivo que no trae el bloque (el cierre de antes) no es un error');
  assert.deepStrictEqual(w.c('mandoTablas', 't1').areasConocidas.slice(-1), ['Compras']);
  assert.strictEqual(guardarTabla(w, 't1', 'areas', { Area: 'Compras', AlmacenID: '101' }, 'Dueno', '31').ok, true);
});

test('una hoja WMS_Alertas de antes del bloque 1 (23 columnas justas) se sigue leyendo, y la carga siguiente le hace sitio', () => {
  const w = wms({ cargado: false });
  const vieja = w.gas.hoja('WMS_Alertas', [w.gas.ctx.MANDO_COL_CASOS.slice(0, 23), ['viejo-1', 'R12', 'CONTEO SIN REFLEJO EN ERP', 'Conteo con diferencia', '203', 203, 'Inventario', 'Cíclico', 'PRODUCTO', 1, -3,
    '2026-11-20 09:00', 72, '2026-12-01 09:00', 4, false, false, false, 'perdida', 1000, '', 3, false]]);
  vieja.maxCols = 23;
  assert.deepStrictEqual(Array.from(w.gas.ctx._mandoLeerCasos_(), (c) => [c.id, c.dueno, c.seguimiento]), [['viejo-1', '', '']], 'sin las dos columnas nuevas, el caso sale sin dueño');
  w.dejar(archivo(T0 - 10 * MIN));
  assert.strictEqual(w.cargar().nuevo, true, 'y la carga no se cae por escribir más ancho que la hoja');
  assert.deepStrictEqual([vieja.maxCols, w.filas('WMS_Alertas').length], [w.gas.ctx.MANDO_COL_CASOS.length, 12], 'le hace sitio también al código corto (R1) y al paso de M2');
});

test('la función solo del clon: se niega fuera del clon y fuera del menú; en el clon pone niveles, usuarios de prueba y la tabla confirmada, una sola vez', () => {
  const w = wms();
  w.gas.correr(fs.readFileSync(path.resolve(__dirname, '..', 'WMS - CLON', 'Guardias.js'), 'utf8'));
  w.gas.correr(fs.readFileSync(path.resolve(__dirname, '..', 'WMS - CLON', 'Setup_Clon.js'), 'utf8'));
  // Los de la tabla confirmada que no están en la hoja de mentira: todos menos el A2 y el 2034 (para ver qué dice de los que faltan).
  const u = (id, almacenes, rol) => [id, 'Persona de prueba ' + id, 'clave-de-prueba-' + id, almacenes, rol, true, 'conteo', '', '', '', ''];
  [u('6', '101', 'ALMACEN'), u('7', '102', 'ALMACEN'), u('2021', '202', 'ALMACEN'), u('2031', '203', 'ALMACEN'), u('A6', '101,102', 'COMPRAS'), u('2023', '202', 'COMPRAS'), u('A11', '202', 'GERENCIA')]
    .forEach((f) => w.hoja.v.push(f));
  const antes = JSON.stringify(w.hoja.v);
  // Fuera del menú del libro no corre (aquí no hay libro abierto: es como llamarla desde el navegador).
  assert.throws(() => w.gas.ctx.clonResponsablesDePrueba(), { message: 'Solo desde el menú del libro.' });
  // Sin el archivo de la autoprueba (que es quien sabe si el libro es el clon), o en otro libro, se niega.
  assert.throws(() => w.gas.ctx._clonResponsables_(), { message: 'Esto solo corre en el clon.' });
  w.gas.correr('var __esClon = false; _autopruebaEsElClon_ = function () { return __esClon; };');
  assert.throws(() => w.gas.ctx._clonResponsables_(), { message: 'Esto solo corre en el clon.' });
  assert.deepStrictEqual([JSON.stringify(w.hoja.v), w.gas.hojas.get('WMS_Mando_Areas'), w.gas.hojas.get('WMS_Auditoria')], [antes, undefined, undefined], 'y no tocó nada');

  w.gas.correr('__esClon = true;');
  const texto = w.gas.ctx._clonResponsables_();
  assert.match(texto, /Usuarios de prueba de Facturación: creados FAC101, FAC202, FAC203 \(sin clave\)\./);
  assert.match(texto, /Niveles: puestos a 6, 7, 2021, 2031, 5, A6, 2023, 60, 2, 10, A11\./);
  assert.match(texto, /NO existen en este libro \(quedan sin nivel\): A2, 2034\./);
  const fila = (id) => w.hoja.v.find((f) => String(f[0]) === id);
  assert.deepStrictEqual(['6', 'A6', '60', '2', 'A11', '1', 'FAC101'].map((id) => fila(id)[10]), [3, 3, 3, 4, 5, '', 3], 'los niveles de la tabla; el usuario 1 no lleva nivel');
  assert.deepStrictEqual([Array.from(fila('FAC101')).slice(3, 7), fila('FAC202')[3], /^sin-texto-/.test(fila('FAC203')[2])], [['101,102', 'ALMACEN', true, 'conteo'], '202', true], 'los de Facturación nacen sin clave');
  const T = w.c('mandoTablas', 't1');
  const area = (a, alm) => T.areas.find((x) => x.Area === a && x.AlmacenID === alm);
  assert.deepStrictEqual([area('Inventario', '101').Dueno, area('Despacho', '102').Dueno, area('Almacén', '202').Dueno, area('Saldos', '203').Dueno, area('Sistemas', '101').Dueno], ['6', '7', '2021', '2', '2']);
  assert.deepStrictEqual(area('Logística', '101'), { Area: 'Logística', AlmacenID: '101', Dueno: 'A6', DuenoSinRecepcion: '5', Seguimiento: '2' }, 'Logística del 101: dos dueños, por tipo de caso');
  assert.deepStrictEqual([area('Logística', '203'), area('Facturación', '102')], [{ Area: 'Logística', AlmacenID: '203', Dueno: '60', DuenoSinRecepcion: '', Seguimiento: '2' },
    { Area: 'Facturación', AlmacenID: '102', Dueno: 'FAC101', DuenoSinRecepcion: '', Seguimiento: '2' }]);
  assert.deepStrictEqual(T.config.find((c) => c.AlmacenID === '202'), { AlmacenID: '202', Nivel4: '2', Nivel5: 'A11', FirmaTitular: 'A11', FirmaAlterno: '10', FirmaDesde: 5000, RegistraSIC: '2', RegistraSICAlterno: '32' });
  // Lo que no se pudo (el A2 y el 2034 no existen aquí) se dice, y lo demás queda puesto.
  assert.match(texto, /NO se pudieron poner 4:/);
  assert.deepStrictEqual([T.config.find((c) => c.AlmacenID === '102').Nivel5, T.config.find((c) => c.AlmacenID === '203').FirmaTitular, T.config.find((c) => c.AlmacenID === '203').FirmaAlterno], ['', '', '10']);
  assert.deepStrictEqual(T.sic.map((s) => [s.UsuarioID, s.Empresa, s.UsuarioSIC].join(' ')), ['5 DPE 20', 'A6 DPE 10', 'A6 OPT 10', '2 DPE 47', '2 OPT 22', '32 DPE 32', '32 OPT 23', '5 OPT 27', 'A6 OPT 27']);
  // Con la tabla confirmada salen dos de los cuatro avisos: el usuario 2 dos veces en la escalera y el 27 de Optimar compartido.
  assert.deepStrictEqual(T.avisos.map((a) => a.tipo), ['escalera', 'sic']);
  assert.match(T.avisos[0].texto, /^El usuario 2 está dos veces en la escalera: es dueño y nivel 4 de Saldos del 101, Sistemas del 101, .*Sus casos vencidos suben directo al nivel 5\.$/);
  assert.match(T.avisos[1].texto, /El usuario 27 del SIC de OPT está cruzado con más de una persona: los usuarios 5 y A6\./);
  const filas = w.gas.hojas.get('WMS_Auditoria').v.slice(1);
  assert.ok(filas.length > 60 && filas.every((f) => f[1] === 'CLON' && /^(clon_responsables|mando_areas|mando_config|mando_sic)$/.test(f[2]) && f[8] === 'Función solo del clon (M2, bloque 1)'), 'cada cambio, su fila, a nombre de CLON');
  assert.strictEqual(T.cierre.pendiente, true, 'y la tabla queda por salir hacia el cierre');
  assert.ok(!/Persona de prueba|clave-de-prueba/.test(texto), 'el resumen no lleva nombres');

  // Otra vez: no duplica nada ni deja filas nuevas (solo vuelve a intentar lo que no se pudo).
  const n = filas.length, usuarios = w.hoja.v.length, areas = w.filas('WMS_Mando_Areas').length;
  const otra = w.gas.ctx._clonResponsables_();
  assert.match(otra, /Usuarios de prueba de Facturación: ya existían\.\nNiveles: ya estaban\./);
  assert.match(otra, /«Quién responde»: 0 datos puestos; \d+ ya estaban\./);
  assert.deepStrictEqual([w.gas.hojas.get('WMS_Auditoria').v.length - 1, w.hoja.v.length, w.filas('WMS_Mando_Areas').length, w.filas('WMS_Mando_SIC').length], [n, usuarios, areas, 9]);
  // Y deja la tabla como la confirmó la dirección después de que alguien probó a cambiarla; el cruce con fecha de fin no se reabre.
  guardarTabla(w, 't1', 'areas', { Area: 'Despacho', AlmacenID: '203' }, 'Dueno', '10');
  guardarTabla(w, 't1', 'sic', { UsuarioID: '5', Empresa: 'OPT', UsuarioSIC: '27' }, 'Hasta', '2026-11-20');
  assert.match(w.gas.ctx._clonResponsables_(), /«Quién responde»: 1 datos puestos/);
  const fin = w.c('mandoTablas', 't1');
  assert.deepStrictEqual([fin.areas.find((x) => x.Area === 'Despacho' && x.AlmacenID === '203').Dueno, fin.sic.find((s) => s.UsuarioID === '5' && s.UsuarioSIC === '27').Hasta], ['2031', '2026-11-20']);
});

test('las tres hojas de «Quién responde» viajan en la copia de la noche y el cierre las tiene declaradas (no tumban la carga)', () => {
  const w = wms();
  const py = fs.readFileSync(path.resolve(__dirname, '..', 'cierre_semanal', 'extraer_wms.py'), 'utf8');
  const ignorar = (/^IGNORAR = \{([^}]*)\}/m.exec(py) || [])[1] || '';
  ['WMS_Mando_Areas', 'WMS_Mando_Config', 'WMS_Mando_SIC'].forEach((h) => {
    assert.strictEqual(w.gas.ctx._expoEntra_(h), true, h + ' es dato del WMS: viaja en la copia (es su respaldo)');
    assert.ok(ignorar.indexOf('"' + h + '"') >= 0, h + ' tiene que estar declarada en extraer_wms.py (IGNORAR): una hoja que el cierre no conoce tumba la carga entera');
  });
  // Y los nombres son los que el servidor usa de verdad.
  assert.deepStrictEqual(Object.keys(w.gas.ctx.MANDO_TABLAS).map((k) => w.gas.ctx.MANDO_TABLAS[k].hoja), ['WMS_Mando_Areas', 'WMS_Mando_Config', 'WMS_Mando_SIC']);
  // Lo que el cierre lee de mando_wms.json, por nombre de columna, está en lo que el WMS escribe.
  const mando = fs.readFileSync(path.resolve(__dirname, '..', 'cierre_semanal', 'mando.py'), 'utf8');
  guardarTabla(w, 't1', 'areas', INV203, 'Dueno', '30');
  w.gas.ctx._mandoWmsSacar_(true);
  const sale = JSON.parse(w.carpeta.archivos().find((f) => f.getName() === 'mando_wms.json').getBlob().getDataAsString());
  Object.keys(sale.hojas).forEach((h) => {
    const pide = new RegExp('"' + h + '", \\(([^)]*)\\)').exec(mando);
    assert.ok(pide, 'mando.py tiene que leer la hoja ' + h);
    pide[1].split(',').map((x) => x.trim().replace(/"/g, '')).filter(Boolean).forEach((c) => assert.ok(sale.hojas[h].columnas.indexOf(c) >= 0, 'el cierre pide la columna ' + c + ' de ' + h + ' y el WMS no la manda'));
  });
  assert.strictEqual(new RegExp('^FORMATO_WMS = ' + sale.formato + '$', 'm').test(mando), true, 'el formato del archivo es el que el cierre espera');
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

// ── M2 «Actuar», bloque 2 · El buzón (02/12/2026) ───────────────────────────
//
// Qué cuidan:
//   - la puerta mandoAccion: sin sesión no contesta; sin portada, no tiene permiso; nada se escribe;
//   - quién y cuándo los pone el servidor (nunca la página); cada acción deja su fila en WMS_Auditoria;
//   - lo que no se puede leer no se guarda (acción que no existe, falta un dato, documento con letras, caso ajeno o viejo);
//   - el archivo que el reloj le deja al cierre (mando_buzon.json): solo con acciones nuevas, con el origen del servidor;
//   - el contrato con el cierre: los nombres de las acciones, sus datos y el archivo son los que lee cierre_semanal.

const accion = (w, tok, caso, acc, datos) => w.c('mandoAccion', tok, { caso, accion: acc, datos });
// Desde la pieza 4.3 (08/12/2026) la puerta deja pasar solo lo que el cierre publicó para esa persona (m2_puede). Las pruebas
// del buzón miran el buzón, no la puerta: sus casos dicen que todos los que actúan aquí pueden todo.
const TODAS = ['recontar', 'justificar', 'aprobar', 'ajustar', 'visto_bueno', 'firmar', 'devolver', 'ajustado_sic', 'investigar', 'causa_encontrada',
  'perdida_confirmada', 'tomar', 'devolver_plazo'];
const CASOS_TODO = CASOS.map((c) => Object.assign({}, c, { m2_puede: Object.fromEntries(['1', '2', '30', '31', '40', '41', '50', '60'].map((u) => [u, TODAS])) }));
const wmsBuzon = () => wms({ casos: CASOS_TODO });
const buzonDe = (w) => { const h = w.gas.hojas.get('WMS_Mando_Buzon'); return h ? h.v.slice(1).map((f) => Array.from(f).map(String)) : []; };
const archivoBuzon = (w) => { const f = w.carpeta.archivos().find((x) => x.getName() === 'mando_buzon.json' && !x.isTrashed()); return f ? JSON.parse(f.getBlob().getDataAsString()) : null; };

test('el buzón: sin sesión la puerta no contesta; sin portada no hay permiso; y nada se escribe', () => {
  const w = wms();
  const d = { caso: 'a203-hoy', accion: 'ajustar', datos: {} };
  for (const tok of [undefined, null, '', 'nada', 't999', 't71']) assert.throws(() => w.gas.ctx.mandoAccion(tok, d), SIN_SESION, 'con el token ' + JSON.stringify(tok));
  // Los niveles 1 y 2, alguien sin nivel y el 5 (rol ADMIN sin ser el 1 ni el 2, y sin nivel): no tienen portada.
  for (const tok of ['t10', 't20', 't70', 't5']) assert.throws(() => w.gas.ctx.mandoAccion(tok, d), SIN_PERMISO, 'como ' + tok);
  assert.deepStrictEqual([w.gas.hojas.get('WMS_Mando_Buzon'), w.gas.hojas.get('WMS_Auditoria'), w.gas.props.get('MANDO_BUZON')], [undefined, undefined, undefined],
    'ni la hoja del buzón, ni una fila de auditoría, ni nada pendiente de salir');
});

test('el buzón: lo que no se puede leer no se guarda, y dice por qué', () => {
  const w = wms();
  const no = (tok, caso, acc, datos) => { const r = accion(w, tok, caso, acc, datos); assert.strictEqual(r.ok, false, JSON.stringify([tok, caso, acc, datos])); return r.error; };
  assert.strictEqual(no('t30', 'a203-hoy', 'borrar', {}), 'No conozco esa acción.');
  assert.strictEqual(no('t30', 'a203-hoy', 'constructor', {}), 'No conozco esa acción.', 'una palabra de JavaScript no es una acción');
  assert.strictEqual(no('t30', '', 'ajustar', {}), 'Falta el caso.');
  assert.strictEqual(no('t30', { id: 'a203-hoy' }, 'ajustar', {}), 'Falta el caso.', 'el caso es un texto, no un objeto');
  assert.strictEqual(no('t30', 'a203-hoy', 'recontar', {}), 'Falta a quién se le pide el recuento.');
  assert.strictEqual(no('t30', 'a203-hoy', 'recontar', { persona: { id: '20' } }), 'Falta a quién se le pide el recuento.');
  assert.strictEqual(no('t30', 'a203-hoy', 'justificar', { causa: '   ' }), 'Falta la causa.');
  // Pieza 4.6 (09/12/2026, quien opera: 3a): «Pedir el ajuste» lleva su causa, de la misma lista que «Justificar».
  assert.strictEqual(no('t30', 'a203-hoy', 'ajustar', {}), 'Falta la causa.');
  assert.strictEqual(no('t30', 'a203-hoy', 'ajustar', { causa: 'Se perdió' }), 'Esa causa no está en la lista.');
  assert.strictEqual(no('t30', 'a203-hoy', 'ajustar', { causa: 'Otra', texto: 'corto' }), '«Otra» lleva un texto de 10 letras o más.');
  assert.strictEqual(no('t30', 'a203-hoy', 'devolver', { motivo: 'x'.repeat(301) }), 'Demasiado largo: hasta 300 letras.');
  assert.strictEqual(no('t30', 'a203-hoy', 'ajustado_sic', { documento: '12A' }), 'El documento del SIC es un número, sin letras ni espacios.');
  assert.strictEqual(no('t30', 'a203-hoy', 'ajustado_sic', {}), 'Falta el número del documento del SIC.');
  assert.match(no('t30', 'no-existe', 'ajustar', { causa: 'Avería, merma o vencido' }), /ya no está en la última revisión/);
  assert.strictEqual(no('t30', 'c202-dia', 'ajustar', { causa: 'Avería, merma o vencido' }), 'Ese caso no es de tus almacenes.', 'el Encargado del 203 con un caso del 202');
  assert.strictEqual(no('t50', 'a203-hoy', 'ajustar', { causa: 'Avería, merma o vencido' }), 'Ese caso no es de tus almacenes.', 'la Sucursal del 202 con un caso del 203');
  for (const d of [undefined, null, 'texto', 7, []]) assert.strictEqual(w.c('mandoAccion', 't30', d).ok, false, 'con ' + JSON.stringify(d));
  assert.deepStrictEqual([w.gas.hojas.get('WMS_Mando_Buzon'), w.gas.props.get('MANDO_BUZON')], [undefined, undefined], 'nada se escribió');
});

test('el buzón: quién y cuándo los pone el servidor; cada acción deja su fila en el buzón y en WMS_Auditoria', () => {
  const w = wmsBuzon();
  // La página manda además un usuario y una hora: no cuentan. Y un dato que esa acción no lleva: no se guarda.
  const r = w.c('mandoAccion', 't30', { caso: 'a203-hoy', accion: 'recontar', usuario: '1', ts: '2020-01-01 00:00:00', datos: { persona: ' 20 ', causa: 'no va', documento: '9' } });
  assert.deepStrictEqual([r.ok, typeof r.id, /próxima vuelta/.test(r.texto)], [true, 'string', true]);
  w.ahora += MIN;
  assert.strictEqual(accion(w, 't30', 'a203-hoy', 'ajustado_sic', { documento: ' 20201234 ' }).ok, true);
  w.ahora += MIN;
  assert.strictEqual(accion(w, 't60', 'a203-venc', 'investigar', {}).ok, true, 'la Directiva (nivel 6) actúa sobre cualquier almacén');
  w.ahora += MIN;
  assert.strictEqual(accion(w, 't1', 'Xc202-esp', 'justificar', { causa: 'Otra', texto: 'Lo decide la Directiva\nesta semana' }).ok, true,
    'el Admin, sobre cualquier caso donde el cierre dice que puede');
  const filas = buzonDe(w);
  assert.deepStrictEqual(filas.map((f) => f.slice(1)), [
    ['2026-11-25 11:00:00', '30', 'a203-hoy', 'recontar', '{"persona":"20"}'],
    ['2026-11-25 11:01:00', '30', 'a203-hoy', 'ajustado_sic', '{"documento":"20201234"}'],
    ['2026-11-25 11:02:00', '60', 'a203-venc', 'investigar', '{}'],
    ['2026-11-25 11:03:00', '1', 'Xc202-esp', 'justificar', '{"causa":"Otra","texto":"Lo decide la Directiva esta semana"}'],
  ], 'la hora de aquí, como texto; el usuario de la sesión; los datos limpios');
  assert.strictEqual(filas[0][0], r.id);
  assert.strictEqual(new Set(filas.map((f) => f[0])).size, 4, 'cada acción con su número');
  assert.deepStrictEqual(w.gas.hojas.get('WMS_Mando_Buzon').v[0], ['AccionID', 'Fecha', 'UsuarioID', 'CasoID', 'Accion', 'Datos', 'Estado', 'Motivo', 'Decidida', 'Hecho'],
    'pieza 4.6: «Hecho», al final (lo que hizo el WMS con lo aceptado)');
  const aud = w.gas.hojas.get('WMS_Auditoria').v.slice(1).map((f) => [String(f[1]), f[2], f[5], String(f[7]), String(f[9])]);
  assert.deepStrictEqual(aud, filas.map((f) => [f[2], 'mando_accion', f[4], f[0], f[3]]), 'una fila de auditoría por acción: quién, qué, el número y el caso');
  assert.strictEqual(JSON.parse(w.gas.props.get('MANDO_BUZON')).pendiente, 4);
});

test('el buzón: el reloj le deja al cierre mando_buzon.json solo cuando hay acciones nuevas, con el origen del servidor', () => {
  const w = wmsBuzon();
  assert.deepStrictEqual(w.gas.ctx._mandoBuzonSacar_(false).nuevo, false, 'sin acciones no sale nada');
  assert.strictEqual(archivoBuzon(w), null);
  accion(w, 't30', 'a203-hoy', 'recontar', { persona: '20' });
  w.ahora += MIN;
  accion(w, 't40', 'c202-venc', 'aprobar', {});
  const sale = w.gas.ctx._mandoBuzonSacar_(false);
  assert.deepStrictEqual([sale.ok, sale.nuevo, sale.filas], [true, true, 2]);
  const a = archivoBuzon(w);
  assert.deepStrictEqual([a.formato, a.origen, a.generado, a.filas.length], [1, 'prueba', '2026-11-25 11:01:00', 2]);
  assert.deepStrictEqual(a.filas[0], { id: a.filas[0].id, ts: '2026-11-25 11:00:00', usuario: '30', caso: 'a203-hoy', accion: 'recontar', datos: { persona: '20' } });
  assert.deepStrictEqual(a.filas[1].datos, {}, 'una acción sin datos sale con un objeto vacío');
  assert.strictEqual(w.gas.ctx._mandoBuzonSacar_(false).nuevo, false, 'sin nada nuevo no vuelve a salir');
  // «Cargar ahora» hace lo mismo que el reloj.
  w.ahora += MIN;
  accion(w, 't30', 'a203-hoy', 'ajustar', { causa: 'Avería, merma o vencido' });
  assert.match(w.c('mandoAdmin', 't1', 'cargar').texto, /Las acciones del buzón salieron para el cierre\./);
  assert.strictEqual(archivoBuzon(w).filas.length, 3);
  assert.strictEqual(w.carpeta.archivos().filter((f) => f.getName() === 'mando_buzon.json' && !f.isTrashed()).length, 1, 'escribe sobre el mismo archivo');
  // El origen lo pone el servidor: «original» solo donde la propiedad lo dice.
  w.gas.props.set('MANDO_ORIGEN', 'original');
  w.gas.ctx._mandoBuzonSacar_(true);
  assert.strictEqual(archivoBuzon(w).origen, 'original');
  // Lo de más de 14 días ya no sale (el cierre ya lo tomó); una fecha que alguien volvió fecha en la hoja se sigue leyendo.
  w.gas.hojas.get('WMS_Mando_Buzon').v[3][1] = w.gas.correr('new Date(' + w.ahora + ')');     // una fecha del mismo Apps Script, como la de la hoja
  w.ahora += 14 * 24 * 60 * MIN - 30 * 1000;       // el corte cae a las 11:01:30 de hace 14 días: quedan fuera las de las 11:00 y las 11:01
  w.gas.ctx._mandoBuzonSacar_(true);
  assert.deepStrictEqual(archivoBuzon(w).filas.map((f) => f.accion), ['ajustar']);
  assert.strictEqual(archivoBuzon(w).filas[0].ts, '2026-11-25 11:02:00');
});

// 08/12/2026: el 07/12 dos vueltas del clon crearon mando_buzon.json a la vez y en Drive quedaron dos con el mismo nombre.
// El WMS escribía en uno y el cierre leía el otro: no vio ninguna acción nueva en un día (la autoprueba M de la 148 lo halló).
test('el buzón: con dos archivos del mismo nombre escribe en los dos, y no crea un segundo aunque Drive tarde en ver el primero', () => {
  const w = wmsBuzon();
  const vivos = () => w.carpeta.archivos().filter((f) => f.getName() === 'mando_buzon.json');
  accion(w, 't30', 'a203-hoy', 'recontar', { persona: '20' });
  w.gas.ctx._mandoBuzonSacar_(true);
  assert.strictEqual(vivos().length, 1, 'el primero se crea');
  // Drive todavía no lo encuentra por su nombre (lo creó otra vuelta hace un momento): igual no se crea otro.
  const deVerdad = w.carpeta.getFilesByName;
  w.carpeta.getFilesByName = () => ({ hasNext: () => false, next: () => null });
  w.ahora += MIN;
  accion(w, 't40', 'c202-venc', 'aprobar', {});
  w.gas.ctx._mandoBuzonSacar_(false);
  w.carpeta.getFilesByName = deVerdad;
  assert.strictEqual(vivos().length, 1, 'escribe sobre el que recuerda haber creado, no crea otro');
  assert.strictEqual(JSON.parse(vivos()[0].getBlob().getDataAsString()).filas.length, 2, 'y ese trae las dos acciones');
  // Si ya hay dos (como quedó el clon el 07/12), los dos quedan iguales: lea el cierre el que lea, ve todo.
  w.carpeta.createFile('mando_buzon.json', '{"viejo": true}', 'application/json');
  w.ahora += MIN;
  accion(w, 't30', 'a203-hoy', 'justificar', { causa: 'Avería, merma o vencido' });
  w.gas.ctx._mandoBuzonSacar_(false);
  const textos = vivos().map((f) => f.getBlob().getDataAsString());
  assert.strictEqual(textos.length, 2);
  assert.strictEqual(textos[0], textos[1], 'los dos archivos dicen lo mismo');
  assert.strictEqual(JSON.parse(textos[1]).filas.length, 3, 'con las tres acciones');
  // mando_wms.json (la tabla de «Quién responde» que lee el cierre) sale por el mismo camino.
  assert.match(fs.readFileSync(path.resolve(__dirname, '..', 'WMS - CLON', 'Controller_Mando.js'), 'utf8'), /_mandoDejarArchivo_\(MANDO_WMS_ARCHIVO, cuerpo\);/);
  // Si Drive no deja escribir el que recuerda, el error sale como siempre: no se crea otro en su lugar.
  vivos().forEach((f) => { f.setContent = () => { throw new Error('Drive no deja escribir'); }; });
  w.ahora += MIN;
  accion(w, 't40', 'c202-venc', 'justificar', { causa: 'Faltante del proveedor' });
  const mal = w.gas.ctx._mandoBuzonSacar_(false);
  assert.deepStrictEqual([mal.ok, mal.texto, vivos().length], [false, 'Drive no deja escribir', 2]);
});

test('el buzón: el contrato con el cierre (acciones, datos, archivo y la hoja declarada) es el mismo de los dos lados', () => {
  const w = wmsBuzon();
  const py = (f) => fs.readFileSync(path.resolve(__dirname, '..', 'cierre_semanal', f), 'utf8');
  const m2 = py('m2.py'), buzon = py('m2_buzon.py'), extraer = py('extraer_wms.py');
  const lista = (re, texto) => ((re.exec(texto) || [])[1] || '').split(',').map((x) => x.trim().replace(/["']/g, '')).filter(Boolean);
  const A = w.gas.ctx.MANDO_ACCIONES;
  assert.deepStrictEqual(Object.keys(A).sort(), lista(/^ACCIONES = \(([^)]*)\)/m, m2).sort(), 'las acciones del WMS son las del motor del cierre');
  // La decisión de política (pieza 4.5, m2.decidir_politica) no es una acción de caso: tiene su propio contrato, que llega
  // con la página que la registra (la 152). Aquí, solo lo que leen las acciones de caso.
  const motor = m2.replace(/^def decidir_politica[\s\S]*?(?=^\S)/m, '');
  assert.ok(motor.length < m2.length, 'la decisión de política está en el motor y se mira aparte');
  const lee = new Set(Array.from(motor.matchAll(/datos\.get\("(\w+)"\)/g), (m) => m[1]));
  const manda = new Set(Object.keys(A).flatMap((k) => (A[k].pide || []).concat(A[k].puede || [])));
  lee.forEach((k) => assert.ok(manda.has(k), 'el cierre lee el dato «' + k + '» y el WMS no lo manda'));
  Object.keys(A).forEach((k) => (A[k].pide || []).forEach((p) => assert.ok(lee.has(p), 'el WMS pide «' + p + '» para ' + k + ' y el cierre no lo lee')));
  assert.strictEqual((/^ARCHIVO_BUZON = "([^"]+)"$/m.exec(buzon) || [])[1], w.gas.ctx.MANDO_BUZON_ARCHIVO);
  assert.strictEqual(Number((/^FORMATO_BUZON = (\d+)$/m.exec(buzon) || [])[1]), w.gas.ctx.MANDO_BUZON_FORMATO);
  assert.deepStrictEqual(lista(/^ORIGENES = \(([^)]*)\)/m, buzon), ['prueba', 'original']);
  accion(w, 't30', 'a203-hoy', 'recontar', { persona: '20' });
  w.gas.ctx._mandoBuzonSacar_(true);
  const fila = archivoBuzon(w).filas[0];
  Array.from(buzon.matchAll(/f\.get\("(\w+)"\)/g), (m) => m[1]).forEach((k) => assert.ok(k in fila, 'el cierre lee «' + k + '» de cada fila y el WMS no lo manda'));
  assert.strictEqual(w.gas.ctx._expoEntra_('WMS_Mando_Buzon'), true, 'el buzón viaja en la copia de la noche: es su respaldo');
  assert.ok(lista(/^IGNORAR = \{([^}]*)\}/m, extraer).indexOf('WMS_Mando_Buzon') >= 0, 'y el cierre la tiene declarada: una hoja que no conoce tumba la carga');
  // De vuelta: lo que contesta el cierre (m2_buzon.respuestas y atender) es lo que lee la carga.
  const resp = (/^def respuestas[\s\S]*?(?:\r?\n){3}/m.exec(buzon) || [''])[0];      // hasta las dos líneas en blanco (con o sin \r)
  ['id', 'estado', 'motivo', 'decidida'].forEach((k) => assert.ok(resp.indexOf('"' + k + '":') >= 0, 'el cierre contesta «' + k + '» de cada acción'));
  assert.ok(/m2_estado=/.test(buzon) && /m2_texto=/.test(buzon) && /out\["m2"\] = m/.test(buzon), 'y cada caso lleva m2_estado y m2_texto, y el archivo su bloque «m2»');
  assert.deepStrictEqual(Object.keys(w.gas.ctx.MANDO_BUZON_ESTADOS).sort(), lista(/CHECK \(estado IN \(([^)]*)\)\)/, py('sql/15_m2.sql')).sort(),
    'los estados de una acción son los de m2.accion');
});

test('las respuestas del cierre: cada acción recibe su estado y su porqué, y cada caso en qué paso va; solo las de este origen', () => {
  const w = wmsBuzon();
  accion(w, 't30', 'a203-hoy', 'recontar', { persona: '20' });
  w.ahora += MIN;
  accion(w, 't30', 'a203-hoy', 'ajustar', { causa: 'Avería, merma o vencido' });
  w.ahora += MIN;
  accion(w, 't40', 'c202-venc', 'aprobar', {});
  w.ahora += MIN;
  accion(w, 't30', 'a203-venc', 'investigar', {});
  const antes = buzonDe(w).map((f) => f.slice(0, 6)), [id1, id2, id3, id4] = antes.map((f) => f[0]);
  assert.deepStrictEqual(buzonDe(w).map((f) => f.slice(6).join('|')), ['', '', '', ''], 'recién hechas: sin respuesta del cierre');
  // El cierre contesta en su vuelta: dos decididas, una que espera su documento, una de otro WMS y una con un estado que no existe.
  const casos = CASOS.map((c) => (c.id === 'a203-hoy' ? Object.assign({}, c, { m2_estado: 'en_recuento', m2_texto: 'En recuento' }) : c));
  const m2 = { estado: 'ok', origen: 'prueba', tomadas: 4, acciones: [
    { id: id1, estado: 'aceptada', motivo: '', decidida: '2026-11-25 11:15' },
    { id: id2, estado: 'rechazada', motivo: 'El caso está en recuento: primero se cuenta otra vez.', decidida: '2026-11-25 11:15' },
    { id: id3, estado: 'pendiente', motivo: 'El documento 77 todavía no aparece.', decidida: '' },
    { id: id4, estado: 'borrada', motivo: 'no', decidida: '2026-11-25 11:15' },
    { id: 'de-otro-wms', estado: 'aceptada', motivo: '', decidida: '2026-11-25 11:15' }], casos: { 'a203-hoy': { estado: 'en_recuento', texto: 'En recuento', monto_congelado: 1000 } } };
  const cargar = (minuto, mas) => { w.ahora = T0 + (minuto + 5) * MIN; w.dejar(archivo(T0 + minuto * MIN, mas)); return w.cargar(); };
  assert.strictEqual(cargar(15, { casos, cabecera: { m2 } }).nuevo, true);
  assert.deepStrictEqual(buzonDe(w).map((f) => f.slice(6)), [['aceptada', '', '2026-11-25 11:15'], ['rechazada', 'El caso está en recuento: primero se cuenta otra vez.', '2026-11-25 11:15'],
    ['pendiente', 'El documento 77 todavía no aparece.', ''], ['', '', '']], 'cada una en su fila; la del estado que no existe se queda sin respuesta');
  assert.deepStrictEqual(buzonDe(w).map((f) => f.slice(0, 6)), antes, 'lo que dejó mandoAccion no se toca');
  assert.deepStrictEqual(Array.from(w.gas.hojas.get('WMS_Alertas').v[0]).slice(26, 28), ['M2Estado', 'M2Texto'], 'después del código, donde las lee la 146');
  assert.deepStrictEqual(Array.from(w.gas.ctx._mandoLeerCasos_(), (c) => [c.id, c.m2_estado, c.m2_texto]).filter((x) => x[1] || x[2]), [['a203-hoy', 'en_recuento', 'En recuento']],
    'el paso de cada caso queda en WMS_Alertas y se lee');
  assert.ok(!/congelado/.test(JSON.stringify(w.gas.hojas.get('WMS_Alertas').v)) && !/congelado/.test(JSON.stringify(w.portada('t30'))), 'el valor congelado no se guarda en las hojas ni llega a una portada');
  // Lo que el cierre decidió para «original» no se escribe en este WMS, que es «prueba».
  cargar(45, { cabecera: { m2: Object.assign({}, m2, { origen: 'original', acciones: [{ id: id3, estado: 'aceptada', motivo: '', decidida: '2026-11-25 11:45' }] }) } });
  assert.strictEqual(buzonDe(w)[2][6], 'pendiente', 'la respuesta de otro origen no entra');
  // Un archivo sin el bloque (el cierre de antes, o M2 que no corrió): el buzón se queda como estaba y los casos, sin paso.
  cargar(75);
  assert.deepStrictEqual(buzonDe(w).map((f) => f[6]), ['aceptada', 'rechazada', 'pendiente', '']);
  assert.ok(Array.from(w.gas.ctx._mandoLeerCasos_()).every((c) => c.m2_estado === '' && c.m2_texto === ''));
  // La que esperaba entra después; lo que el archivo ya no trae se queda como estaba.
  cargar(105, { cabecera: { m2: Object.assign({}, m2, { acciones: [{ id: id3, estado: 'aceptada', motivo: '', decidida: '2026-11-25 12:45' }] }) } });
  assert.deepStrictEqual([buzonDe(w)[2].slice(6), buzonDe(w)[0].slice(6)], [['aceptada', '', '2026-11-25 12:45'], ['aceptada', '', '2026-11-25 11:15']]);
  // Si escribir las respuestas falla, la carga no se cae: vuelven a venir en el archivo siguiente.
  w.gas.ctx._mandoBuzonRespuestas_ = () => { throw new Error('la hoja no deja escribir'); };
  assert.strictEqual(cargar(135, { cabecera: { m2 } }).nuevo, true);
  assert.strictEqual(w.estado().casos, CASOS.length);
});

// ── M2, bloque 4, pieza 4.2 · Quién puede qué (08/12/2026) ──────────────────
//
// Dirección, 07/12/2026: «El cierre publica quién puede qué: sí.» El plan (m2-bloque4-plan.md): «A cada persona el servidor
// le manda solo sus acciones, y el dueño y el paso de cada caso. También le llega lo que mandó en los últimos 14 días, con
// su respuesta.» Qué cuidan:
//   - la carga guarda en WMS_Alertas el paso, quién lo tiene, hasta cuándo y quién puede qué, limpio, al final de la hoja;
//   - a cada quien, solo sus acciones; «contaron», solo a quien puede pedir el recuento; lo de los demás no sale nunca;
//   - lo que cada quien mandó vuelve con su respuesta, solo lo suyo y de 14 días;
//   - al nivel 3 sigue sin llegarle ni un monto.

const R3 = ['recontar', 'justificar', 'ajustar'];
const CASOS_42 = CASOS.map((c, i) => Object.assign({}, c, { codigo: 'CAS-' + String(i + 1).padStart(4, '0') },
  c.id === 'a203-hoy' ? { dueno: '30', m2_paso: 'dueno', m2_nivel: 3, m2_tiene: '30', m2_vence: '2026-11-27 09:00', m2_marcado: false, m2_vencio: false,
    m2_puede: { 30: R3, 40: ['investigar'], ' a11 ': ['firmar', 'borrar_todo'], 'x y': ['ajustar'], 41: 'no', 42: ['constructor'] }, m2_contaron: ['10', 10, '<b>', ' 20 '] } : {},
  c.id === 'a203-venc' ? { dueno: '30', m2_estado: 'justificacion', m2_texto: 'Justificación por aprobar', m2_paso: 'aprobar', m2_nivel: 3, m2_tiene: '40',
    m2_vence: '2026-11-26 09:00', m2_puede: { 40: ['devolver', 'aprobar'] }, m2_contaron: ['30'] } : {},
  c.id === 'c202-venc' ? { dueno: '2021', m2_paso: 'nivel', m2_nivel: 5, m2_tiene: '50', m2_vence: '2026-11-24 09:00', m2_marcado: true,
    m2_puede: { 2021: R3, 50: R3.concat(['tomar', 'devolver_plazo']), 40: ['investigar'] }, m2_contaron: ['2022'] } : {}));
function wms42(casos) {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN, { casos: casos || CASOS_42, cabecera: Object.assign({ formato: 3 }, extrasGuia(false)) }));
  assert.strictEqual(w.cargar().ok, true);
  w.guia = (tok, vista, edificio) => w.c('mandoGuia', tok, vista, edificio);
  return w;
}
const porId = (r) => Object.fromEntries(r.guia.casos.map((c) => [c.id, c]));

test('4.2: la carga guarda dónde está cada caso y quién puede qué, limpio y al final de WMS_Alertas; una hoja de antes se sigue leyendo', () => {
  const w = wms42();
  const cab = Array.from(w.gas.hojas.get('WMS_Alertas').v[0]);
  assert.deepStrictEqual(cab.slice(28, 36), ['M2Paso', 'M2Nivel', 'M2Tiene', 'M2Vence', 'M2Marcado', 'M2Vencio', 'M2Puede', 'M2Contaron'],
    'las columnas nuevas, después de M2Texto: la 149 lee solo las 28 primeras');
  const f = w.gas.hojas.get('WMS_Alertas').v.find((x) => x[0] === 'a203-hoy');
  assert.deepStrictEqual(JSON.parse(f[34]), { 30: R3, 40: ['investigar'], A11: ['firmar'] },
    'solo números de usuario y acciones que el WMS conoce: lo demás no entra');
  assert.strictEqual(f[35], '10,20', 'quién contó: números limpios y sin repetir');
  const c = JSON.parse(JSON.stringify(Array.from(w.gas.ctx._mandoLeerCasos_()).find((x) => x.id === 'c202-venc')));
  assert.deepStrictEqual([c.m2_paso, c.m2_nivel, c.m2_tiene, c.m2_vence, c.m2_marcado, c.m2_vencio, c.m2_contaron],
    ['nivel', 5, '50', '2026-11-24 09:00', true, false, ['2022']], 'y se leen como se guardaron');
  assert.deepStrictEqual(c.m2_puede, { 2021: R3, 50: R3.concat(['tomar', 'devolver_plazo']), 40: ['investigar'] });
  // Un caso sin nada de M2 (el cierre de antes): todo vacío, sin romperse.
  const b = Array.from(w.gas.ctx._mandoLeerCasos_()).find((x) => x.id === 'b101-dia');
  assert.deepStrictEqual([b.m2_paso, b.m2_nivel, JSON.stringify(b.m2_puede), JSON.stringify(b.m2_contaron)], ['', 0, '{}', '[]']);
  // La hoja que dejó la 149 (28 columnas): se lee igual, sin botones.
  const h = w.gas.hojas.get('WMS_Alertas');
  h.v.forEach((r) => { r.length = 28; });
  h.maxCols = 28;
  const viejo = Array.from(w.gas.ctx._mandoLeerCasos_()).find((x) => x.id === 'a203-hoy');
  assert.deepStrictEqual([viejo.dueno, viejo.m2_paso, JSON.stringify(viejo.m2_puede), JSON.stringify(viejo.m2_contaron)], ['30', '', '{}', '[]']);
});

test('4.2: a cada quien le llegan solo sus acciones; «contaron», solo a quien puede pedir el recuento; lo de los demás, nunca', () => {
  const w = wms42();
  const e = porId(w.guia('t30'));
  assert.deepStrictEqual([e['a203-hoy'].puede, e['a203-hoy'].contaron], [R3, ['10', '20']], 'el Encargado del 203, dueño: sus tres acciones y a quién no pedirle el recuento');
  assert.deepStrictEqual([e['a203-venc'].puede, 'contaron' in e['a203-venc']], [[], false], 'en un caso que espera al Coordinador: nada');
  assert.deepStrictEqual([e['a203-hoy'].dueno, e['a203-hoy'].m2_paso, e['a203-hoy'].m2_tiene, e['a203-hoy'].m2_vence, e['a203-venc'].m2_texto],
    ['30', 'dueno', '30', '2026-11-27 09:00', 'Justificación por aprobar'], 'el dueño y el paso de cada caso, para todos');
  const k = porId(w.guia('t40'));
  assert.deepStrictEqual([k['a203-hoy'].puede, 'contaron' in k['a203-hoy'], k['a203-venc'].puede, k['c202-venc'].puede],
    [['investigar'], false, ['aprobar', 'devolver'], ['investigar']], 'el Coordinador: lo suyo, en el orden de siempre');
  const s = porId(w.guia('t50'));
  assert.deepStrictEqual([s['c202-venc'].puede, s['c202-venc'].contaron, s['c202-venc'].m2_marcado], [R3.concat(['tomar', 'devolver_plazo']), ['2022'], true],
    'la Sucursal del 202, con el caso que le subió');
  assert.ok(w.guia('t1', 'encargado', '203').guia.casos.every((c) => Array.isArray(c.puede) && c.puede.length === 0), 'el Admin que mira otra portada: sus acciones (ninguna aquí), no las de esa persona');
  for (const [tok, v, ed] of [['t30'], ['t31'], ['t40'], ['t41'], ['t50'], ['t60'], ['t1', 'coordinador'], ['t1', 'encargado', '203']]) {
    for (let vez = 0; vez < 2; vez++) {      // recién armada y de la caché
      const r = w.guia(tok, v, ed), texto = JSON.stringify(r);
      assert.ok(texto.indexOf('m2_puede') < 0 && texto.indexOf('m2_contaron') < 0, tok + ': lo que pueden hacer los demás no sale (' + (vez ? 'de la caché' : 'recién armada') + ')');
      assert.ok(r.guia.casos.every((c) => Array.isArray(c.puede)), tok + ': cada caso trae «puede»');
    }
  }
  sinDinero(w.guia('t30'), 'la guía del nivel 3 con lo de M2');
});

test('4.2: lo que mandó cada quien vuelve con su respuesta; solo lo suyo, de 14 días, el más nuevo primero', () => {
  const w = wms42();
  assert.deepStrictEqual(w.guia('t30').mias, [], 'sin buzón: nada');
  const id1 = accion(w, 't30', 'a203-hoy', 'recontar', { persona: '70' }).id;
  w.ahora += MIN;
  const id2 = accion(w, 't40', 'a203-venc', 'aprobar', {}).id;
  w.ahora += MIN;
  const id3 = accion(w, 't30', 'a203-hoy', 'ajustar', { causa: 'Avería, merma o vencido' }).id;
  const h = w.gas.hojas.get('WMS_Mando_Buzon');
  h.appendRow(["'viejo-1", "'2026-11-10 10:00:00", "'30", "'a203-hoy", "'ajustar", "'{}", "'rechazada", "'Muy viejo.", "'2026-11-10 10:30"]);
  w.dejar(archivo(T0 + 15 * MIN, { casos: CASOS_42, cabecera: { formato: 3, m2: { estado: 'ok', origen: 'prueba', acciones: [
    { id: id1, estado: 'rechazada', motivo: 'Esa persona contó la línea: el recuento lo hace otra.', decidida: '2026-11-25 11:15' }] } } }));
  w.ahora = T0 + 20 * MIN;
  assert.strictEqual(w.cargar().nuevo, true);
  const m = w.guia('t30').mias;
  assert.deepStrictEqual(m.map((x) => [x.id, x.caso, x.accion, x.estado]), [[id3, 'a203-hoy', 'ajustar', ''], [id1, 'a203-hoy', 'recontar', 'rechazada']],
    'las suyas, la más nueva primero: una sin respuesta («Enviado») y una que no entró; la de hace 15 días ya no');
  assert.deepStrictEqual([m[1].motivo, m[1].decidida, m[0].fecha], ['Esa persona contó la línea: el recuento lo hace otra.', '2026-11-25 11:15', '2026-11-25 11:02']);
  assert.ok(!('datos' in m[0]), 'lo que mandó (a quién, la causa) no vuelve');
  assert.deepStrictEqual(w.guia('t40').mias.map((x) => x.id), [id2], 'el Coordinador, solo la suya');
  assert.deepStrictEqual(w.guia('t50').mias, [], 'quien no mandó nada: nada');
});

// ── M2, bloque 4, pieza 4.3 · La puerta y la ventana del caso (08/12/2026) ──
//
// Dirección, 07/12/2026: «La puerta del WMS rechaza lo que no puede ser, y el cierre vuelve a comprobar todo al recibir la
// acción.» Quien opera, 08/12/2026 (opción a): PRB1 a PRB3, y solo en el clon, pasan al cierre aunque no puedan, para que la
// autoprueba M siga probando el camino entero del buzón. Qué cuidan:
//   - lo que no está entre las acciones de esa persona en ese caso no entra, ni para el Admin; sin «quién puede qué», nada;
//   - el recuento va a alguien activo del almacén que no contó la línea;
//   - la causa es una de la lista y «Otra» dice cuál;
//   - la página recibe la lista de causas y, solo si puede pedir un recuento, a quién;
//   - nada de eso escribe una fila cuando no entra.

test('4.3: la puerta rechaza lo que no está entre tus acciones, ni para el Admin; el recuento, a alguien activo del almacén que no contó', () => {
  const w = wms42();
  const no = (tok, caso, acc, datos) => { const r = accion(w, tok, caso, acc, datos || {}); assert.strictEqual(r.ok, false, JSON.stringify([tok, caso, acc])); return r.error; };
  assert.strictEqual(no('t30', 'a203-hoy', 'investigar'), 'Eso no te toca en este caso ahora.', 'el dueño, con una acción que no es suya');
  assert.strictEqual(no('t30', 'a203-venc', 'aprobar'), 'En este caso no te toca ningún paso ahora.', 'el dueño, en un caso que espera al Coordinador');
  assert.strictEqual(no('t1', 'a203-hoy', 'ajustar', { causa: 'Avería, merma o vencido' }), 'En este caso no te toca ningún paso ahora.', 'el Admin ya no se salta la puerta: la regla es la misma para todos');
  assert.strictEqual(no('t60', 'c202-venc', 'investigar'), 'En este caso no te toca ningún paso ahora.', 'la Directiva solo mira');
  assert.match(no('t31', 'b101-dia', 'ajustar', { causa: 'Avería, merma o vencido' }), /^Todavía no se sabe quién puede actuar en este caso/, 'un caso sin «quién puede qué» (el cierre de antes, o falló): nada entra');
  assert.strictEqual(no('t30', 'a203-hoy', 'recontar', { persona: '20' }), 'Esa persona contó la línea: el recuento lo hace otra.');
  assert.strictEqual(no('t30', 'a203-hoy', 'recontar', { persona: ' 10 ' }), 'Esa persona contó la línea: el recuento lo hace otra.');
  assert.strictEqual(no('t30', 'a203-hoy', 'recontar', { persona: '50' }), 'El usuario 50 no está activo en el almacén 203.', 'alguien de otro almacén');
  assert.strictEqual(no('t30', 'a203-hoy', 'recontar', { persona: '71' }), 'El usuario 71 no está activo en el almacén 203.', 'alguien inactivo');
  assert.strictEqual(no('t30', 'a203-hoy', 'recontar', { persona: '999' }), 'El usuario 999 no está activo en el almacén 203.', 'alguien que no existe');
  assert.deepStrictEqual([w.gas.hojas.get('WMS_Mando_Buzon'), w.gas.props.get('MANDO_BUZON')], [undefined, undefined], 'nada se escribió');
  // Lo que sí puede, entra.
  assert.strictEqual(accion(w, 't30', 'a203-hoy', 'recontar', { persona: '70' }).ok, true, 'el recuento a alguien activo del 203 que no contó');
  assert.strictEqual(accion(w, 't40', 'a203-venc', 'aprobar', {}).ok, true, 'el Coordinador aprueba la justificación');
  assert.strictEqual(accion(w, 't50', 'c202-venc', 'tomar', {}).ok, true, 'la Sucursal toma el caso que le subió');
  assert.deepStrictEqual(buzonDe(w).map((f) => [f[2], f[3], f[4]]), [['30', 'a203-hoy', 'recontar'], ['40', 'a203-venc', 'aprobar'], ['50', 'c202-venc', 'tomar']]);
});

test('4.3: PRB1 a PRB3 pasan al cierre solo en el clon (opción a de quien opera); en el original nadie se salta la puerta', () => {
  const w = wms42();
  const u = (id) => [id, 'Usuario de prueba ' + id, 'clave-de-prueba-' + id, '203', 'ALMACEN', true, 'conteo', '', '', '', 3];
  w.hoja.v.push(u('PRB1'));
  w.gas.ctx.CacheService.getScriptCache().put('wms_tok_tPRB1', JSON.stringify({ id: 'PRB1', verMoneda: false, verIA: false, almacenes: [] }), 21600);
  const prb = () => accion(w, 'tPRB1', 'a203-hoy', 'recontar', { persona: '10' });
  // Como en el original: el archivo de la autoprueba no está, ni la lista de PRB ni la huella del clon.
  assert.deepStrictEqual([prb().ok, prb().error], [false, 'En este caso no te toca ningún paso ahora.'], 'sin el archivo de la autoprueba, PRB1 es uno más');
  w.gas.correr("var AUTOPRUEBA_USUARIOS = ['PRB1', 'PRB2', 'PRB3']; var __esClon = false; _autopruebaEsElClon_ = function () { return __esClon; };");
  assert.strictEqual(prb().ok, false, 'con el archivo, pero en otro libro: tampoco');
  w.gas.correr('__esClon = true;');
  assert.strictEqual(prb().ok, true, 'en el clon pasa, aunque contó la línea y no es el dueño: lo rechaza el cierre');
  assert.strictEqual(accion(w, 't30', 'a203-hoy', 'investigar', {}).ok, false, 'en el clon, los demás siguen con la puerta');
  w.gas.correr('_autopruebaEsElClon_ = function () { return "sí"; };');
  assert.strictEqual(prb().ok, false, 'solo un «sí» de verdad (true) abre');
  assert.deepStrictEqual(buzonDe(w).map((f) => [f[2], f[4], f[5]]), [['PRB1', 'recontar', '{"persona":"10"}']], 'una sola fila: la del clon');
});

test('4.3: la causa es una de la lista y «Otra» dice cuál; la página recibe la lista y, solo si puede pedir un recuento, a quién', () => {
  const w = wms42();
  const C = w.gas.ctx.MANDO_CAUSAS;
  assert.strictEqual(C.length, 9, 'unas 8 y «Otra» (dirección, 07/12)');
  assert.deepStrictEqual([C[C.length - 1][0], C[C.length - 1][1]], ['Otra', 'fis'], '«Otra» va al final y cuenta como física');
  assert.ok(C.every((x) => x[1] === 'reg' || x[1] === 'fis') && new Set(C.map((x) => x[0])).size === C.length, 'cada una de registro o física, sin repetirse');
  const no = (datos) => accion(w, 't30', 'a203-hoy', 'justificar', datos).error;
  assert.strictEqual(no({ causa: 'Me equivoqué' }), 'Esa causa no está en la lista.');
  assert.strictEqual(no({ causa: 'otra', texto: 'una explicación larga' }), 'Esa causa no está en la lista.', 'tal cual está escrita');
  assert.strictEqual(no({ causa: 'Otra' }), '«Otra» lleva un texto de 10 letras o más.');
  assert.strictEqual(no({ causa: 'Otra', texto: '  corto   ' }), '«Otra» lleva un texto de 10 letras o más.');
  assert.strictEqual(w.gas.hojas.get('WMS_Mando_Buzon'), undefined, 'nada se escribió');
  assert.strictEqual(accion(w, 't30', 'a203-hoy', 'justificar', { causa: 'Avería, merma o vencido' }).ok, true);
  assert.strictEqual(accion(w, 't30', 'a203-hoy', 'justificar', { causa: 'Otra', texto: 'Se mojó en el techo del almacén' }).ok, true);
  assert.deepStrictEqual(buzonDe(w).map((f) => f[5]), ['{"causa":"Avería, merma o vencido"}', '{"causa":"Otra","texto":"Se mojó en el techo del almacén"}']);
  // Lo que recibe la página.
  const e = w.guia('t30');
  assert.deepStrictEqual(e.causas, JSON.parse(JSON.stringify(C)), 'la lista, tal cual');
  assert.deepStrictEqual(e.gente, { 203: ['1', '2', '10', '20', '30', '40', '41', '70', '72'] }, 'el Encargado puede pedir recuentos en el 203: quién está activo ahí (el 71 está inactivo)');
  assert.strictEqual(porId(e)['a203-hoy'].almacen, 203, 'cada caso dice su almacén');
  assert.deepStrictEqual(w.guia('t40').gente, {}, 'el Coordinador no pide recuentos en ningún caso: la lista no sale');
  assert.deepStrictEqual(w.guia('t50').gente, { 202: ['1', '2', '40', '41', '50'] }, 'la Sucursal, con el caso que le subió del 202');
  assert.ok(!/clave-de-prueba|Encargado del 203|Operario/.test(JSON.stringify(e)), 'solo números: ni nombres ni claves');
  sinDinero(e, 'la guía del nivel 3 con las causas y la gente');
});

// ── M2, pieza 4.4 (08/12/2026): las bandejas por próxima acción ─────────────────────────────────────────────────────────
// La página arma los grupos con lo que publica el cierre; del servidor solo hacen falta dos datos más por caso: quién da
// seguimiento y si el ajuste lleva segunda firma (m2_segunda: no · tope · conto). Al nivel 3 le llega «si» o «no».
const CASOS_44 = CASOS_42.map((c) => Object.assign({}, c,
  c.id === 'a203-hoy' ? { m2_estado: 'ajuste_visto_bueno', m2_paso: 'visto_bueno', m2_tiene: '30', m2_puede: { 30: ['visto_bueno', 'devolver'] }, m2_segunda: 'tope' } : {},
  c.id === 'a203-venc' ? { m2_segunda: ' Conto ' } : {},
  c.id === 'c202-venc' ? { m2_segunda: 'no', seguimiento: '40' } : {},
  c.id === 'b101-dia' ? { m2_segunda: 'quizas' } : {}));

test('4.4: la carga guarda si el ajuste lleva segunda firma, limpio y al final de WMS_Alertas; una hoja de antes se sigue leyendo', () => {
  const w = wms42(CASOS_44);
  const h = w.gas.hojas.get('WMS_Alertas'), cab = Array.from(h.v[0]);
  assert.deepStrictEqual([cab.length, cab[36]], [39, 'M2Segunda'], 'una columna nueva después de las 36: la 150 lee 36 (las siguientes son de la 151 y la 153)');
  const fila = (id) => h.v.find((x) => x[0] === id);
  assert.deepStrictEqual(['a203-hoy', 'a203-venc', 'c202-venc', 'b101-dia'].map((id) => fila(id)[36]), ['tope', 'conto', 'no', ''],
    'solo no, tope o conto; lo demás queda vacío');
  const leidos = Object.fromEntries(Array.from(w.gas.ctx._mandoLeerCasos_()).map((c) => [c.id, c.m2_segunda]));
  assert.deepStrictEqual([leidos['a203-hoy'], leidos['a203-venc'], leidos['c202-venc'], leidos['b101-dia']], ['tope', 'conto', 'no', '']);
  h.v.forEach((r) => { r.length = 36; });
  h.maxCols = 36;
  assert.ok(Array.from(w.gas.ctx._mandoLeerCasos_()).every((c) => c.m2_segunda === ''), 'la hoja que dejó la 149: sin el dato, vacío');
});

test('4.4: al nivel 3 le llega solo si lleva segunda firma; a los niveles 4 y 5, por qué; el seguimiento, a todos; igual desde la caché', () => {
  const w = wms42(CASOS_44);
  for (let vez = 0; vez < 2; vez++) {
    const e = porId(w.guia('t30'));
    assert.deepStrictEqual([e['a203-hoy'].m2_segunda, e['a203-venc'].m2_segunda], ['si', 'si'], 'el Encargado: «lleva segunda firma», sin el porqué (el tope es dinero)');
    assert.ok(Object.values(e).every((c) => ['', 'si', 'no'].indexOf(c.m2_segunda) >= 0), 'al nivel 3 nunca le llega «tope» ni «conto»');
    assert.deepStrictEqual(e['a203-hoy'].puede, ['visto_bueno', 'devolver'], 'y su visto bueno, como lo publicó el cierre');
    sinDinero(w.guia('t30'), 'la guía del nivel 3 con la segunda firma');
    const k = porId(w.guia('t40'));
    assert.deepStrictEqual([k['a203-hoy'].m2_segunda, k['a203-venc'].m2_segunda, k['c202-venc'].m2_segunda, k['b101-dia'].m2_segunda], ['tope', 'conto', 'no', ''],
      'el Coordinador ve por qué (' + (vez ? 'de la caché' : 'recién armada') + ')');
    assert.strictEqual(k['c202-venc'].seguimiento, '40', 'y quién da seguimiento: el grupo «Seguimiento de Logística y Facturación»');
    assert.strictEqual(porId(w.guia('t50'))['c202-venc'].m2_segunda, 'no', 'la Sucursal también');
  }
});

// ── M2, bloque 4 (08/12/2026): la comparación con el conteo anterior ───────────────────────────────────────────────────
// La arma el cierre (cierre_semanal/m2_comparar.py) y la publica en cada caso de conteo (m2_cmp). El WMS la guarda en una
// columna más de WMS_Alertas, limpia campo por campo, y la manda en la guía a quien vea el caso. Solo cantidades.
const CMP_BIEN = {
  v: 1, umb: 'fardos', anterior: { fecha: '2026-09-01', cantidad: 10, kardex: 10 }, actual: { fecha: '2026-12-01', cantidad: 5, kardex: 5 },
  entradas: 6, salidas: 5, que_entra: '1 compra', que_sale: '2 facturas', deberia: 11, dif_ventana: -6, sin_reflejo: 0, hoy_vs_sic: 0,
  docs: [{ texto: 'Compra 777', sub: '05-10 · almacén 203', q: 6, anulada: false }, { texto: 'Ventas: 2 facturas', sub: '01-10 al 01-11 · 1 anulada', q: -5, anulada: true }],
  mas_docs: 0, marca: 0,
};
const CMP_SIN = { v: 1, umb: 'cajas', actual: { fecha: '2026-12-02', cantidad: 4 }, sin_anterior: true };
const muchos = Array.from({ length: 7 }, (_, i) => ({ texto: 'Traslado que sale ' + i, sub: '0' + (i + 1) + '-11 · almacén 101', q: -0.5 }));
const plano = (x) => (x === null || x === undefined ? x : JSON.parse(JSON.stringify(x)));
const CASOS_CMP = CASOS_42.map((c) => Object.assign({}, c,
  c.id === 'a203-hoy' ? { m2_cmp: Object.assign({ costo: 123.45, monto: 9000 }, CMP_BIEN) } : {},
  c.id === 'a203-venc' ? { m2_cmp: CMP_SIN } : {},
  c.id === 'c202-venc' ? { m2_cmp: Object.assign({}, CMP_BIEN, { v: 2 }) } : {},
  c.id === 'b101-dia' ? { m2_cmp: Object.assign({}, CMP_BIEN, { docs: muchos, marca: 6, mas_docs: 'muchos' }) } : {}));

test('comparación: la carga la guarda limpia, al final de WMS_Alertas; sin la forma esperada no se guarda; una hoja de antes se sigue leyendo', () => {
  const w = wms42(CASOS_CMP);
  const h = w.gas.hojas.get('WMS_Alertas'), cab = Array.from(h.v[0]);
  assert.deepStrictEqual([cab.length, cab[36], cab[37]], [39, 'M2Segunda', 'M2Cmp'], 'una columna nueva después de las 37: la 151 lee 37 (la siguiente es la de la 153)');
  const fila = (id) => h.v.find((x) => x[0] === id);
  assert.deepStrictEqual(JSON.parse(String(fila('a203-hoy')[37]).replace(/^'/, '')), CMP_BIEN, 'como la publicó el cierre, sin lo que huele a dinero');
  assert.strictEqual(fila('c202-venc')[37], '', 'otra versión del formato: no se guarda');
  const leidos = Object.fromEntries(Array.from(w.gas.ctx._mandoLeerCasos_()).map((c) => [c.id, plano(c.m2_cmp)]));
  assert.deepStrictEqual(leidos['a203-hoy'], CMP_BIEN);
  assert.deepStrictEqual(leidos['a203-venc'], CMP_SIN, 'el producto sin conteo anterior lo dice así');
  assert.strictEqual(leidos['c202-venc'], null);
  const b = leidos['b101-dia'];
  assert.deepStrictEqual([b.docs.length, b.marca, b.mas_docs, b.docs[4].texto], [5, null, 0, 'Traslado que sale 4'],
    'hasta 5 documentos; una marca que no está entre ellos no se pinta; «muchos» no es un número');
  const L = (x) => plano(w.gas.ctx._mandoCmpLimpia_(x));
  assert.strictEqual(L(Object.assign({}, CMP_BIEN, { entradas: 'seis' })), null, 'sin un número que hace falta, no hay comparación');
  assert.strictEqual(L(Object.assign({}, CMP_BIEN, { anterior: { fecha: '01/09/2026', cantidad: 10, kardex: 10 } })), null, 'la fecha va como la escribe el cierre');
  assert.strictEqual(L(Object.assign({}, CMP_SIN, { actual: { fecha: '2026-12-02' } })), null, 'sin lo contado, nada');
  assert.deepStrictEqual(L(Object.assign({}, CMP_BIEN, { docs: [{ texto: '<b>x</b>'.repeat(30), q: 'n' }] })).docs[0], { texto: '<b>x</b>'.repeat(30).substring(0, 80), sub: '', q: 0, anulada: false },
    'cada texto, cortado; la página lo escapa al pintarlo');
  h.v.forEach((r) => { r.length = 37; });
  h.maxCols = 37;
  assert.ok(Array.from(w.gas.ctx._mandoLeerCasos_()).every((c) => c.m2_cmp === null), 'la hoja que dejó la 150: sin el dato, null');
});

test('comparación: la guía la lleva a todos los niveles, también al 3 (solo cantidades), y desde la caché', () => {
  const w = wms42(CASOS_CMP);
  for (let vez = 0; vez < 2; vez++) {
    const e = w.guia('t30');
    assert.deepStrictEqual(plano(porId(e)['a203-hoy'].m2_cmp), CMP_BIEN, 'el Encargado la ve (' + (vez ? 'de la caché' : 'recién armada') + ')');
    assert.deepStrictEqual(plano(porId(e)['a203-venc'].m2_cmp), CMP_SIN);
    sinDinero(e, 'la guía del nivel 3 con la comparación');
    assert.deepStrictEqual(plano(porId(w.guia('t40'))['a203-hoy'].m2_cmp), CMP_BIEN, 'el Coordinador');
    assert.strictEqual(porId(w.guia('t40'))['c202-venc'].m2_cmp, null, 'sin comparación: null');
  }
});

// ── M2, pieza 4.5 · «Tanda y política» (08/12/2026) ─────────────────────────
//
// Quien opera, 08/12/2026: «a, a, b». Qué cuidan:
//   - las tres puertas: sin sesión no contestan; la fecha, solo el Admin; la decisión, el usuario 1 (en el clon, PRB1 a PRB3);
//   - la fecha: se revisa, se guarda en su propiedad, deja su fila en WMS_Auditoria y viaja al cierre con la tabla («capa»);
//   - lo que contestó el cierre (m2.fecha y m2.politica) se guarda con los extras, limpio y solo si es de este origen;
//   - la decisión entra por el buzón con la forma que lee el cierre, y no dos a la vez sobre el mismo grupo;
//   - el contrato con cierre_semanal (m2.py, mando.py y m2_buzon.py).

const ESPERAN_45 = [{ grupo: '7', nombre: 'Compras del 202 sin recepción en el WMS', casos: 2, monto: MONTOS[4], desde: '2026-10-02', edificios: ['202'] }];
const M2_45 = (mas) => Object.assign({ estado: 'ok', origen: 'prueba', tomadas: 0, acciones: [],
  fecha: { fecha: '2026-12-10', fuente: 'tabla', cambio: true, tanda_casos: 336, tanda_vence: '2027-01-12' },
  politica: { estado: 'ok', esperan: ESPERAN_45, decididas: [], nuevas: { aceptadas: 0, rechazadas: 0, casos: 0 } } }, mas || {});
const DECIDE_B = { grupo: '7', opcion: 'b', texto: 'Que las vea Logística del 202.' };
function wms45(m2) {
  const w = wms({ cargado: false });
  w.dejar(archivo(T0 - 10 * MIN, { cabecera: { formato: 3, m2: m2 === undefined ? M2_45() : m2 } }));
  assert.strictEqual(w.cargar().ok, true);
  w.pol = (tok) => w.c('mandoPoliticas', tok);
  w.fecha = (tok, f, antes) => w.c('mandoArranqueGuardar', tok, f, antes);
  w.decide = (tok, d) => w.c('mandoPolitica', tok, d);
  w.contesta = (minuto, m2b) => { w.ahora = T0 + (minuto + 5) * MIN; w.dejar(archivo(T0 + minuto * MIN, { cabecera: { formato: 3, m2: m2b } })); return w.cargar(); };
  return w;
}

test('4.5: las puertas de «Tanda y política»: sin sesión no contestan; la fecha, solo el Admin; la decisión, solo el usuario 1', () => {
  const w = wms45();
  for (const f of ['mandoPoliticas', 'mandoArranqueGuardar', 'mandoPolitica']) {
    assert.throws(() => w.gas.ctx[f]('nada', DECIDE_B), SIN_SESION, f + ' sin sesión');
    for (const tok of ['t30', 't40', 't50', 't60']) assert.throws(() => w.gas.ctx[f](tok, '2026-12-10'), SIN_PERMISO, f + ' con ' + tok);
  }
  const p = w.pol('t2');
  assert.deepStrictEqual([p.ok, p.puede, p.arranque.puede, p.arranque.valor, p.quien], [true, false, true, '', '1'], 'el usuario 2 (Admin) mira y pone la fecha; la decisión, no');
  assert.strictEqual(w.decide('t2', DECIDE_B).error, 'La decisión de política la registra el usuario 1.');
  assert.deepStrictEqual([w.pol('t1').puede, w.pol('t1').arranque.puede], [true, true], 'el usuario 1, las dos');
  assert.deepStrictEqual(buzonDe(w), [], 'nada se escribió');
  assert.ok(!w.gas.props.get('MANDO_FECHA_ARRANQUE'));
});

test('4.5: la fecha de la tanda se revisa, se guarda en su propiedad, deja su fila en WMS_Auditoria y viaja al cierre con la tabla', () => {
  const w = wms45();
  const mal = (f) => w.fecha('t1', f).error;
  assert.strictEqual(mal('10/12/2026'), 'La fecha va como 2026-12-10.');
  assert.strictEqual(mal('2026-02-30'), 'La fecha va como 2026-12-10.');
  assert.strictEqual(mal('2026-09-29'), 'La fecha no puede ser antes del 30/09/2026.');
  assert.strictEqual(mal('2026-12-26'), 'La fecha no puede ser más de 30 días hacia adelante.', 'hoy es el 25/11');
  assert.ok(!w.gas.props.get('MANDO_FECHA_ARRANQUE'), 'nada se guardó');
  const r = w.fecha('t1', '2026-12-25', '');
  assert.deepStrictEqual([r.ok, r.guardado, r.arranque.valor, r.arranque.pendiente, r.arranque.max], [true, true, '2026-12-25', true, '2026-12-25'], '30 días justos, sí');
  assert.strictEqual(w.gas.props.get('MANDO_FECHA_ARRANQUE'), '2026-12-25');
  assert.strictEqual(w.fecha('t2', '2026-12-10', '2026-11-30').error, 'Otra persona cambió la fecha mientras la tenías abierta. Aquí está como quedó.');
  assert.strictEqual(w.fecha('t2', '2026-12-25', '2026-12-25').guardado, false, 'la misma: no es un cambio');
  assert.strictEqual(w.fecha('t2', '2026-12-10', '2026-12-25').guardado, true);
  assert.deepStrictEqual(auditoriaDe(w).filter((f) => f[1] === 'mando_arranque'),
    [['1', 'mando_arranque', 'Fecha de la tanda', 'sin fecha', '2026-12-25'], ['2', 'mando_arranque', 'Fecha de la tanda', '2026-12-25', '2026-12-10']]);
  assert.deepStrictEqual(w.c('mandoTablas', 't1').cambios.slice(0, 2).map((x) => [x.campo, x.antes, x.despues]),
    [['Fecha de la tanda', '2026-12-25', '2026-12-10'], ['Fecha de la tanda', 'sin fecha', '2026-12-25']], 'y en los cambios de la semana de «Quién responde»');
  // El reloj la lleva al cierre con la tabla de «Quién responde».
  w.gas.ctx._mandoInstalarDisparador_();
  const reloj = () => w.gas.ctx.mandoCargarPublicacion({ triggerUid: w.gas.disparadores[0].uid, authMode: w.gas.ctx.ScriptApp.AuthMode.FULL });
  const leer = () => JSON.parse(w.carpeta.archivos().find((f) => f.getName() === 'mando_wms.json').getBlob().getDataAsString());
  w.ahora = T0 + 3 * MIN;
  reloj();
  assert.deepStrictEqual(leer().capa, { fecha_arranque: '2026-12-10' });
  assert.strictEqual(w.pol('t1').arranque.pendiente, false);
  // Quitarla es sin tanda: viaja vacía y el cierre la borra de su capa.
  assert.strictEqual(w.fecha('t1', '', '2026-12-10').guardado, true);
  assert.ok(!w.gas.props.get('MANDO_FECHA_ARRANQUE'));
  w.ahora = T0 + 8 * MIN;
  reloj();
  assert.deepStrictEqual(leer().capa, { fecha_arranque: '' });
  // Lo que no sea una fecha en la propiedad (escrito a mano): como si estuviera vacía.
  w.gas.props.set('MANDO_FECHA_ARRANQUE', '10/12/2026');
  assert.strictEqual(w.pol('t1').arranque.valor, '');
});

test('4.5: la carga guarda lo que contestó el cierre (la fecha y la política), limpio y solo si es de este origen', () => {
  const sucio = M2_45({ fecha: { fecha: '2026-12-10', fuente: 'tabla', cambio: 'sí', tanda_casos: '336', tanda_vence: '2027-01-12', otra: 1 },
    politica: { estado: 'ok', esperan: [Object.assign({}, ESPERAN_45[0], { nombre: 'n'.repeat(200), otra: 'x' }), 'no es un grupo'],
      decididas: [{ grupo: '6', nombre: 'Otra política', opcion: 'z', usuario: ' 1 ', cuando: '2026-11-24 10:00', texto: 'Se aceptan por política.', casos: 3, monto: MONTOS[1] }],
      nuevas: { aceptadas: 1, rechazadas: 0, casos: 3 } } });
  const w = wms45(sucio);
  assert.ok(w.estado().extra.indexOf('m2_repartir') >= 0, 'va con los extras');
  const g = w.c('_mandoLeerExtra_').m2_repartir;
  assert.deepStrictEqual(g.fecha, { fecha: '2026-12-10', fuente: 'tabla', cambio: false, tanda_casos: 336, tanda_vence: '2027-01-12' }, 'solo lo que se conoce; «cambio» es true o nada');
  assert.deepStrictEqual(g.politica.esperan.map((x) => [x.grupo, x.nombre.length, x.otra, x.monto]), [['7', 120, undefined, MONTOS[4]]], 'lo que no es un grupo no entra; el nombre, cortado');
  assert.deepStrictEqual([g.politica.decididas[0].opcion, g.politica.decididas[0].usuario, g.politica.nuevas], ['', '1', { aceptadas: 1, rechazadas: 0, casos: 3 }]);
  // Lo que ve el Admin: la revisión, la fecha que usó y los montos.
  const p = w.pol('t1');
  assert.deepStrictEqual([p.revision, p.arranque.usada.fecha, p.arranque.usada.tanda_casos, p.politica.esperan[0].monto, p.politica.decididas[0].monto],
    [archivo(T0 - 10 * MIN).revision.hora, '2026-12-10', 336, MONTOS[4], MONTOS[1]]);
  // De otro origen no se guarda: lo que el cierre decidió para el original no se enseña en el clon, ni al revés.
  const w2 = wms45(M2_45({ origen: 'original' }));
  assert.strictEqual(w2.c('_mandoLeerExtra_').m2_repartir, undefined);
  assert.deepStrictEqual([w2.pol('t1').politica, w2.pol('t1').arranque.usada], [null, null], 'y «Tanda y política» dice que la revisión todavía no la trae');
  // Un cierre de antes (sin fecha ni política), tampoco.
  assert.strictEqual(wms45({ estado: 'ok', origen: 'prueba', tomadas: 0, acciones: [] }).c('_mandoLeerExtra_').m2_repartir, undefined);
});

test('4.5: la decisión de política entra por el buzón con la forma que lee el cierre, y no dos a la vez sobre el mismo grupo', () => {
  const w = wms45();
  const no = (d) => w.decide('t1', d).error;
  assert.strictEqual(no(null), 'No llegó la decisión.');
  assert.strictEqual(no({ opcion: 'b', texto: DECIDE_B.texto }), 'Falta el grupo.');
  assert.strictEqual(no(Object.assign({}, DECIDE_B, { opcion: 'a' })), 'Elige b o c.');
  assert.strictEqual(no(Object.assign({}, DECIDE_B, { texto: '  corto   ' })), 'El texto lleva 10 letras o más: di por qué.');
  assert.strictEqual(no(Object.assign({}, DECIDE_B, { texto: 'x'.repeat(301) })), 'Demasiado largo: hasta 300 letras.');
  assert.strictEqual(no(Object.assign({}, DECIDE_B, { grupo: '8' })), 'Ese grupo ya no tiene casos que esperen una decisión.');
  assert.deepStrictEqual(buzonDe(w), [], 'nada se escribió');
  // La página manda además un usuario y un caso: no cuentan.
  const r = w.decide('t1', Object.assign({}, DECIDE_B, { opcion: ' B ', texto: 'Que las vea\nLogística del 202.', usuario: '2', caso: 'a203-hoy' }));
  assert.deepStrictEqual([r.ok, r.texto, r.mandadas.length], [true, 'Recibida. El cierre la revisa en su próxima vuelta: la respuesta llega en menos de 40 minutos.', 1]);
  const texto = 'Que las vea Logística del 202.';
  assert.deepStrictEqual(buzonDe(w).map((f) => f.slice(0, 6)), [[r.id, '2026-11-25 11:00:00', '1', 'politica|7', 'politica', JSON.stringify({ opcion: 'b', texto })]]);
  assert.deepStrictEqual(auditoriaDe(w).filter((f) => f[1] === 'mando_politica'), [['1', 'mando_politica', 'Decisión de política · Compras del 202 sin recepción en el WMS', '', 'b · 2 casos']]);
  assert.strictEqual(JSON.parse(w.gas.props.get('MANDO_BUZON')).pendiente, 1, 'sale al cierre con el reloj del buzón');
  w.gas.ctx._mandoBuzonSacar_(false);
  assert.deepStrictEqual(archivoBuzon(w).filas, [{ id: r.id, ts: '2026-11-25 11:00:00', usuario: '1', caso: 'politica|7', accion: 'politica', datos: { opcion: 'b', texto } }],
    'la fila que toma m2_buzon.antes');
  // Mientras el cierre no la vea, otra sobre el mismo grupo no entra.
  w.ahora += MIN;
  assert.strictEqual(no(Object.assign({}, DECIDE_B, { opcion: 'c' })), 'Ese grupo ya tiene una decisión mandada: el cierre la revisa en su próxima vuelta.');
  // El cierre la rechaza (por ejemplo, el grupo cambió): se puede volver a mandar.
  assert.strictEqual(w.contesta(15, M2_45({ acciones: [{ id: r.id, estado: 'rechazada', motivo: 'Ese grupo ya no tiene casos que esperen una decisión.', decidida: '2026-11-25 11:15' }] })).nuevo, true);
  const m = w.pol('t1').mandadas[0];
  assert.deepStrictEqual([m.grupo, m.opcion, m.estado, m.motivo], ['7', 'b', 'rechazada', 'Ese grupo ya no tiene casos que esperen una decisión.']);
  assert.strictEqual(w.decide('t1', Object.assign({}, DECIDE_B, { opcion: 'c' })).ok, true);
  // Y cuando entra, el grupo deja de esperar: ya no se puede mandar otra.
  const id2 = buzonDe(w)[1][0];
  const hecha = { grupo: '7', nombre: ESPERAN_45[0].nombre, opcion: 'c', usuario: '1', cuando: '2026-11-25 11:16', texto: 'Se aceptan por política.', casos: 2, monto: MONTOS[4] };
  w.contesta(45, M2_45({ acciones: [{ id: id2, estado: 'aceptada', motivo: '2 casos', decidida: '2026-11-25 11:45' }],
    politica: { estado: 'ok', esperan: [], decididas: [hecha], nuevas: { aceptadas: 1, rechazadas: 0, casos: 2 } } }));
  const p = w.pol('t1');
  assert.deepStrictEqual([p.politica.esperan.length, p.politica.decididas[0].opcion, p.mandadas[0].estado], [0, 'c', 'aceptada']);
  assert.strictEqual(no(DECIDE_B), 'Ese grupo ya no tiene casos que esperen una decisión.');
});

test('4.5: en el clon, PRB1 a PRB3 también registran la decisión (sin montos); en el original, no', () => {
  const w = wms45();
  const u = (id) => [id, 'Usuario de prueba ' + id, 'clave-de-prueba-' + id, '202', 'ALMACEN', true, 'conteo', '', '', '', 3];
  w.hoja.v.push(u('PRB2'));
  w.gas.ctx.CacheService.getScriptCache().put('wms_tok_tPRB2', JSON.stringify({ id: 'PRB2', verMoneda: false, verIA: false, almacenes: [] }), 21600);
  // Como en el original: el archivo de la autoprueba no está.
  assert.throws(() => w.gas.ctx.mandoPoliticas('tPRB2'), SIN_PERMISO, 'sin el archivo de la autoprueba, PRB2 es un nivel 3 más');
  w.gas.correr("var AUTOPRUEBA_USUARIOS = ['PRB1', 'PRB2', 'PRB3']; var __esClon = false; _autopruebaEsElClon_ = function () { return __esClon; };");
  assert.throws(() => w.gas.ctx.mandoPolitica('tPRB2', DECIDE_B), SIN_PERMISO, 'con el archivo, pero en otro libro: tampoco');
  w.gas.correr('__esClon = true;');
  const p = w.pol('tPRB2');
  assert.deepStrictEqual([p.puede, p.arranque.puede], [true, false], 'en el clon registra la decisión; la fecha, no (es del Admin)');
  sinDinero(p, '«Tanda y política» de PRB2');
  assert.throws(() => w.gas.ctx.mandoArranqueGuardar('tPRB2', '2026-12-10'), SIN_PERMISO);
  const r = w.decide('tPRB2', DECIDE_B);
  assert.strictEqual(r.ok, true);
  sinDinero(r, 'lo que vuelve a PRB2');
  assert.deepStrictEqual(buzonDe(w).map((f) => [f[2], f[3], f[4]]), [['PRB2', 'politica|7', 'politica']], 'una fila, de PRB2: el cierre la acepta solo en la capa de prueba');
  assert.throws(() => w.gas.ctx.mandoPoliticas('t30'), SIN_PERMISO, 'en el clon, los demás siguen sin permiso');
});

test('4.5: el contrato con el cierre: los nombres, quién decide, lo que lee la decisión, la fecha que viaja y lo que vuelve', () => {
  const w = wms45();
  const py = (f) => fs.readFileSync(path.resolve(__dirname, '..', 'cierre_semanal', f), 'utf8');
  const m2 = py('m2.py'), mando = py('mando.py'), buzon = py('m2_buzon.py'), C = w.gas.ctx;
  const cte = (n) => { const x = new RegExp('^' + n + ' = (.+?)\\s*(#.*)?$', 'm').exec(m2); return x ? x[1].trim() : null; };
  assert.strictEqual(cte('ACCION_POLITICA'), JSON.stringify(C.MANDO_ACCION_POLITICA));
  assert.strictEqual(cte('PREFIJO_GRUPO'), JSON.stringify(C.MANDO_PREFIJO_POLITICA));
  assert.strictEqual(cte('QUIEN_DECIDE_POLITICA'), JSON.stringify(C.MANDO_POLITICA_QUIEN));
  assert.strictEqual(Number(cte('TEXTO_POLITICA_MIN')), C.MANDO_POLITICA_MIN);
  assert.deepStrictEqual(Array.from(cte('OPCIONES_POLITICA').matchAll(/"(\w)":/g), (x) => x[1]), Array.from(C.MANDO_POLITICA_OPCIONES));
  const auto = fs.readFileSync(path.resolve(__dirname, '..', 'WMS - CLON', 'Autoprueba_Clon.js'), 'utf8');
  assert.deepStrictEqual(Array.from(cte('PRUEBAS').matchAll(/"(\w+)"/g), (x) => x[1]), JSON.parse((/^var AUTOPRUEBA_USUARIOS = (\[[^\]]*\]);/m.exec(auto) || [])[1].replace(/'/g, '"')),
    'las cuentas de prueba son las mismas de los dos lados');
  const decide = (/^def decidir_politica[\s\S]*?(?=^\S)/m.exec(m2) || [''])[0];
  assert.deepStrictEqual(Array.from(decide.matchAll(/datos\.get\("(\w+)"\)/g), (x) => x[1]).sort(), Array.from(C.MANDO_POLITICA_DATOS).sort(), 'lo que lee decidir_politica es lo que manda la puerta');
  assert.ok(Array.from(C.MANDO_ACCIONES ? Object.keys(C.MANDO_ACCIONES) : []).indexOf(C.MANDO_ACCION_POLITICA) < 0, 'la política no es una acción de caso');
  assert.ok(/capa = d\.get\("capa"\)/.test(mando) && /"fecha_arranque" in capa/.test(mando), 'el cierre lee la fecha de «capa» en mando_wms.json');
  const publica = (/^def publica_fecha[\s\S]*?(?=^\S)/m.exec(buzon) || [''])[0];
  ['fecha', 'fuente', 'cambio', 'tanda_casos', 'tanda_vence'].forEach((k) => assert.ok(publica.indexOf('"' + k + '":') >= 0, 'el cierre publica «' + k + '» de la fecha'));
  const resumen = (/^def resumen_politica[\s\S]*?(?=^\S)/m.exec(buzon) || [''])[0];
  ['grupo', 'nombre', 'casos', 'monto', 'desde', 'edificios', 'opcion', 'usuario', 'cuando', 'texto', 'esperan', 'decididas', 'nuevas'].forEach((k) =>
    assert.ok(resumen.indexOf('"' + k + '"') >= 0, 'el cierre publica «' + k + '» de la política'));
  assert.ok(/m\["fecha"\], m\["politica"\] = /.test(buzon), 'y los pone en el bloque «m2»');
});

// ── M2 «Actuar», pieza 4.6 · Lo que el WMS hace con lo aceptado (09/12/2026) ────────────────────────────────────────────
//
// Quien opera, 09/12/2026: «a, a, a, a». Qué cuidan:
//   - el recuento aceptado crea su tarea al cargar la revisión que lo trae: a esa persona, del almacén del caso, colgada del
//     conteo del caso y con su producto; una sola vez (la columna Hecho del buzón); solo lo de este WMS; lo incompleto no se
//     crea y lo dice; lo que quedó a medias se vuelve a intentar pasada media hora;
//   - «Ajustado en el SIC» aceptado copia el número a los conteos del caso «Cerrado con Ajuste» que no tienen uno, con su
//     fila de auditoría a nombre de quien lo registró;
//   - la carga guarda en qué va el recuento (M2Recuento, al final de WMS_Alertas), limpio, y la guía lo lleva a todos;
//   - el contrato con el cierre: lo que manda (tarea, referencia, m2_recuento) es lo que se lee aquí.

const ENC_CONTEO = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID', 'EntradaERP_Datos', 'Estado_Logistica'];
const DET_CONTEO = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot', 'Costo_Snapshot', 'Conteo_Cajas',
  'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja', 'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];
const REF_46 = 'Centro de mando · CAS-0001';
const TAREA_46 = { referencia: REF_46, persona: '20', almacen: '203', padre: 'CIC-46-A', articulos: [{ articulo: 'A1', nombre: 'PRODUCTO DE PRUEBA a203-hoy' }] };

function wms46() {
  const w = wms({ cargado: false, todo: true });
  w.gas.sql = () => [];          // el SIC de mentira no conoce los productos: la descripción es la que manda el cierre
  const cic = (id, estado, ref) => [id, '2026-11-20 08:00:00', 'Ciclico', 'Cíclico de prueba', '203', estado, '30', 'Media', '', '', ref || '', 0, '', '', '', '', ''];
  w.gas.hoja('WMS_Conteos_Header', [ENC_CONTEO, cic('CIC-46-A', 'Cerrado con Ajuste'), cic('CIC-46-B', 'Cerrado con Ajuste', '777'), cic('CIC-46-C', 'Cerrado')]);
  w.gas.hoja('WMS_Conteos_Detalle', [DET_CONTEO]);
  w.dejar(archivo(T0 - 10 * MIN, { casos: CASOS_TODO }));
  assert.strictEqual(w.cargar().ok, true);
  let n = 0;
  w.respuesta = (acciones, origen) => {          // el cierre contesta en su vuelta siguiente (un archivo nuevo cada vez)
    n++;
    w.ahora = T0 + (30 * n + 5) * MIN;
    w.dejar(archivo(T0 + 30 * n * MIN, { casos: CASOS_TODO, cabecera: { m2: { estado: 'ok', origen: origen || 'prueba', acciones } } }));
    return w.cargar();
  };
  w.conteos = () => w.gas.hojas.get('WMS_Conteos_Header').v.slice(1).map((f) => Array.from(f));
  w.rct = () => w.conteos().filter((f) => /^RCT-/.test(String(f[0])));
  w.hecho = (id) => (buzonDe(w).find((f) => f[0] === id) || [])[9] || '';          // una fila corta (appendRow de 6) es vacía, como en la hoja
  w.aud = (accion) => w.gas.hojas.get('WMS_Auditoria').v.slice(1).filter((f) => f[2] === accion).map((f) => Array.from(f).slice(1).map(String));
  return w;
}
const aceptada = (id, mas) => Object.assign({ id, estado: 'aceptada', motivo: '', decidida: '2026-11-25 11:15' }, mas);

test('4.6: el recuento aceptado crea su tarea al cargar: a esa persona, del caso, una sola vez y solo lo de este WMS', () => {
  const w = wms46();
  const id1 = accion(w, 't30', 'a203-hoy', 'recontar', { persona: '20' }).id;
  w.ahora += MIN;
  const id2 = accion(w, 't30', 'a203-venc', 'recontar', { persona: '20' }).id;
  assert.ok(id1 && id2);
  // Mientras el cierre no conteste, nada: la tarea nace cuando el cierre lo acepta.
  w.dejar(archivo(T0 + 5 * MIN, { casos: CASOS_TODO }));
  w.ahora = T0 + 6 * MIN;
  w.cargar();
  assert.deepStrictEqual(w.rct(), [], 'sin respuesta del cierre no hay tarea');
  const r = w.respuesta([aceptada(id1, { tarea: TAREA_46 }), aceptada(id2, { tarea: { referencia: 'x', persona: '20', almacen: '203', articulos: [] } }),
    aceptada('de-otro-wms', { tarea: TAREA_46 })]);
  assert.match(r.texto, /Tareas de recuento creadas: 1\. No se pudieron hacer: 1 \(la columna Hecho del buzón dice por qué\)\.$/);
  const t = w.rct();
  assert.strictEqual(t.length, 1, 'una tarea, la del caso; la de otro WMS no está en este buzón');
  assert.match(String(t[0][0]), /^RCT-\d{8}-\d{4}-\d+$/);
  assert.deepStrictEqual([t[0][2], t[0][3], String(t[0][4]), t[0][5], String(t[0][6]), t[0][7], t[0][14]], ['Recuento', REF_46, '203', 'Abierto', '20', 'Alta', 'CIC-46-A'],
    'un recuento como cualquiera: a la persona que eligió el dueño, del almacén del caso, colgado de su conteo');
  assert.strictEqual(t[0][11], '', 'no cuenta para el tope de 3 reenvíos del conteo');
  const det = w.gas.hojas.get('WMS_Conteos_Detalle').v.slice(1).filter((f) => f[1] === t[0][0]);
  assert.deepStrictEqual(det.map((f) => [String(f[2]).replace(/^'/, ''), f[3], f[5]]), [['A1', 'PRODUCTO DE PRUEBA a203-hoy', 0]], 'con el producto del caso, sin cantidad esperada');
  assert.deepStrictEqual([w.hecho(id1), w.hecho(id2)], [t[0][0], 'No se creó: la tarea llegó incompleta del cierre.'], 'la columna Hecho dice qué hizo el WMS');
  assert.deepStrictEqual(w.aud('recuento_m2'), [['30', 'recuento_m2', t[0][0], '', 'UsuarioAsignado', '', '20', 'Pedido en el Centro de mando (' + REF_46 + ')', 'a203-hoy']],
    'una fila de auditoría a nombre de quien lo pidió');
  assert.deepStrictEqual(buzonDe(w).map((f) => f[6]), ['aceptada', 'aceptada'], 'y la respuesta del cierre, como siempre');
  // La vuelta siguiente trae la misma respuesta (el cierre la repite 14 días): no se crea otra.
  const r2 = w.respuesta([aceptada(id1, { tarea: TAREA_46 }), aceptada(id2, { tarea: TAREA_46 })]);
  assert.strictEqual(w.rct().length, 1, 'una sola vez');
  assert.ok(!/Tareas de recuento/.test(r2.texto), r2.texto);
  // Lo que el cierre decidió para «original» no se hace en este WMS, que es «prueba».
  const id3 = (w.ahora += MIN, accion(w, 't30', 'a203-hoy', 'recontar', { persona: '20' }).id);
  w.respuesta([aceptada(id3, { tarea: TAREA_46 })], 'original');
  assert.deepStrictEqual([w.rct().length, w.hecho(id3)], [1, ''], 'la respuesta de otro origen no crea nada');
  // Lo que quedó a medias («creando» hace menos de media hora) espera; pasada la media hora se vuelve a intentar.
  const h = w.gas.hojas.get('WMS_Mando_Buzon'), fila3 = h.v.findIndex((f) => f[0] === id3);
  h.v[fila3][9] = 'creando|' + (T0 + 100 * MIN);
  w.respuesta([aceptada(id3, { tarea: TAREA_46 })]);
  assert.strictEqual(w.rct().length, 1, 'a medias hace minutos: no se repite');
  w.respuesta([aceptada(id3, { tarea: TAREA_46 })]);
  assert.deepStrictEqual([w.rct().length, w.hecho(id3)], [2, w.rct()[1][0]], 'a medias hace más de media hora: se hace');
  // Si crear la tarea falla, la columna se queda vacía y se intenta con el archivo siguiente.
  const id4 = (w.ahora += MIN, accion(w, 't30', 'a203-hoy', 'recontar', { persona: '20' }).id);
  const crear = w.gas.ctx.crearTareaConteo_;
  w.gas.ctx.crearTareaConteo_ = () => { throw new Error('el libro no contestó'); };
  const r4 = w.respuesta([aceptada(id4, { tarea: TAREA_46 })]);
  assert.match(r4.texto, /Sin hacer todavía \(se intenta con la próxima revisión\): 1\./);
  assert.deepStrictEqual([w.rct().length, w.hecho(id4)], [2, '']);
  w.gas.ctx.crearTareaConteo_ = crear;
  w.respuesta([aceptada(id4, { tarea: TAREA_46 })]);
  assert.strictEqual(w.rct().length, 3, 'y con el archivo siguiente, sí');
});

test('4.6: «Ajustado en el SIC» aceptado copia el número a los conteos del caso cerrados con ajuste que no tienen uno', () => {
  const w = wms46();
  const id1 = accion(w, 't30', 'a203-hoy', 'ajustado_sic', { documento: '20201234' }).id;
  w.ahora += MIN;
  const id2 = accion(w, 't30', 'a203-venc', 'ajustado_sic', { documento: '55' }).id;
  const r = w.respuesta([aceptada(id1, { referencia: { documento: '20201234', conteos: ['CIC-46-A', 'CIC-46-B', 'CIC-46-C', 'CIC-NO-ESTA'] } }),
    aceptada(id2, { referencia: { documento: '55A', conteos: ['CIC-46-A'] } })]);
  assert.match(r.texto, /Números del SIC copiados: 1\./);
  const c = Object.fromEntries(w.conteos().map((f) => [f[0], String(f[10])]));
  assert.deepStrictEqual([c['CIC-46-A'], c['CIC-46-B'], c['CIC-46-C']], ['20201234', '777', ''],
    'solo el cerrado con ajuste que no tenía número; el que ya tenía uno y el que se cerró sin ajuste no se tocan');
  assert.deepStrictEqual([w.hecho(id1), w.hecho(id2)], ['Número 20201234 copiado a CIC-46-A.', 'No se copió: el documento no es un número.']);
  assert.deepStrictEqual(w.aud('referencia_sic'), [['30', 'referencia_sic', 'CIC-46-A', '', 'ReferenciaERP_Cierre', '', '20201234', 'Desde el Centro de mando, con sus firmas', 'a203-hoy']],
    'una fila de auditoría a nombre de quien registró «Ajustado en el SIC», con el caso');
  // La vuelta siguiente no lo repite; otro caso con los mismos conteos dice que ya tenían número.
  w.ahora += MIN;
  const id3 = accion(w, 't30', 'a203-hoy', 'ajustado_sic', { documento: '999' }).id;
  w.respuesta([aceptada(id1, { referencia: { documento: '20201234', conteos: ['CIC-46-A'] } }), aceptada(id3, { referencia: { documento: '999', conteos: ['CIC-46-A', 'CIC-46-B'] } })]);
  assert.deepStrictEqual([w.aud('referencia_sic').length, w.hecho(id3), Object.fromEntries(w.conteos().map((f) => [f[0], f[10]]))['CIC-46-A']],
    [1, 'Ya tenían número del SIC: CIC-46-A, CIC-46-B.', 20201234]);
  // Una acción del buzón que no es «Ajustado en el SIC» no copia nada, aunque la respuesta lo traiga.
  w.ahora += MIN;
  const id4 = accion(w, 't30', 'a203-hoy', 'investigar', {}).id;
  w.respuesta([aceptada(id4, { referencia: { documento: '1', conteos: ['CIC-46-C'] } })]);
  assert.deepStrictEqual([w.hecho(id4), w.aud('referencia_sic').length], ['', 1]);
});

const RC_BIEN = { a: '20', estado: 'en_curso', texto: 'Recuento pedido al usuario 20 · abierto.', desde: '2026-11-25 11:15' };
const CASOS_46 = CASOS_42.map((c) => Object.assign({}, c,
  c.id === 'a203-hoy' ? { m2_recuento: Object.assign({ tareas: ['RCT-1'], monto: 5000 }, RC_BIEN) } : {},
  c.id === 'a203-venc' ? { m2_recuento: { a: '20', estado: 'raro', texto: 'x' } } : {},
  c.id === 'c202-venc' ? { m2_recuento: 'Recuento pedido' } : {}));

test('4.6: la carga guarda en qué va el recuento, limpio y al final de WMS_Alertas; la guía lo lleva a todos, también desde la caché', () => {
  const w = wms42(CASOS_46);
  const h = w.gas.hojas.get('WMS_Alertas'), cab = Array.from(h.v[0]);
  assert.deepStrictEqual([cab.length, cab[37], cab[38]], [39, 'M2Cmp', 'M2Recuento'], 'una columna nueva, al final: la 152 lee 38');
  const fila = (id) => h.v.find((x) => x[0] === id);
  assert.deepStrictEqual(JSON.parse(String(fila('a203-hoy')[38]).replace(/^'/, '')), RC_BIEN, 'a quién, en qué va, su texto y desde cuándo; ni las tareas ni lo que huele a dinero');
  assert.deepStrictEqual(['a203-venc', 'c202-venc', 'b101-dia'].map((id) => fila(id)[38]), ['', '', ''], 'sin la forma esperada no se guarda');
  for (const [tok, vista, ed] of [['t30'], ['t40'], ['t50', '', '203'], ['t60'], ['t1', 'coordinador'], ['t1', 'encargado', '203']]) {
    for (let vez = 0; vez < 2; vez++) {
      const r = w.guia(tok, vista, ed);
      const c = porId(r)['a203-hoy'];
      if (c) assert.deepStrictEqual(c.m2_recuento, RC_BIEN, tok + ', vez ' + vez);
      Object.values(porId(r)).filter((x) => x.id !== 'a203-hoy').forEach((x) => assert.strictEqual(x.m2_recuento, null, tok + ' ' + x.id));
      sinDinero(r.guia.casos.map((x) => x.m2_recuento), tok);
    }
  }
  assert.ok(porId(w.guia('t30'))['a203-hoy'], 'el nivel 3 del 203 ve el caso');
  // Una hoja de antes (sin la columna) se sigue leyendo: el recuento sale vacío.
  h.v.forEach((x) => x.splice(38, 1));
  assert.ok(Array.from(w.gas.ctx._mandoLeerCasos_()).every((c) => c.m2_recuento === null));
});

test('4.6: el contrato con el cierre: lo que manda el cierre (tarea, referencia, m2_recuento) es lo que se lee aquí', () => {
  const py = (f) => fs.readFileSync(path.resolve(__dirname, '..', 'cierre_semanal', f), 'utf8');
  const m2 = py('m2.py'), buzon = py('m2_buzon.py'), C = wms().gas.ctx;
  const trabajos = (/^def trabajos_wms[\s\S]*?(?=^\S)/m.exec(buzon) || [''])[0];
  assert.ok(trabajos, 'el cierre tiene trabajos_wms');
  ['tarea', 'referencia', 'persona', 'almacen', 'padre', 'articulos', 'articulo', 'nombre', 'documento', 'conteos'].forEach((k) =>
    assert.ok(trabajos.indexOf('"' + k + '"') >= 0, 'el cierre manda «' + k + '»'));
  assert.ok(/trabajos=trabajos_wms\(/.test(buzon) && /\*\*\(trabajos or \{\}\)\.get\(/.test(buzon), 'y lo pone en la respuesta de cada acción');
  const textos = (/^TEXTO_RECUENTO = \{[\s\S]*?\}$/m.exec(m2) || [''])[0];
  assert.deepStrictEqual(Array.from(textos.matchAll(/"(\w+)":/g), (x) => x[1]).sort(), Array.from(C.MANDO_RECUENTO_ESTADOS).sort(), 'los estados del recuento son los mismos');
  const rec = (/^def recuentos[\s\S]*?(?=^\S)/m.exec(buzon) || [''])[0];
  ['a', 'estado', 'texto', 'desde'].forEach((k) => assert.ok(rec.indexOf('"' + k + '":') >= 0, 'el cierre publica «' + k + '» del recuento'));
  assert.ok(/m2_recuento=/.test(buzon), 'y lo pone en cada caso');
  assert.ok(Array.from(C.MANDO_GUIA_CAMPOS).indexOf('m2_recuento') >= 0);
  // En m2.decidir el ajuste es lo último del bloque de los tres botones del dueño (después de «justificar»).
  const ajustar = (/detalle=causa\)\n([\s\S]*?estado="ajuste_visto_bueno"[^\n]*)/.exec(m2) || ['', ''])[1];
  assert.ok(/datos\.get\("causa"\)/.test(ajustar) && /no\("Falta la causa\."\)/.test(ajustar) && Array.from(C.MANDO_ACCIONES.ajustar.pide).join() === 'causa',
    'el ajuste lleva su causa de los dos lados');
  assert.ok(/^AJUSTAR_PIDE_CAUSA = (True|False)\b/m.test(m2), 'el cierre dice si ya la exige (AJUSTAR_PIDE_CAUSA: True el día que se publique la 153)');
});

test('4.6: la opción del menú del clon pone a PRB1 como dueño de Inventario del 101 y lo quita, con su fila de auditoría; fuera del clon no', () => {
  const w = wms({ todo: true });
  w.gas.correr('var __esClon = false; _autopruebaEsElClon_ = function () { return __esClon; };');
  w.gas.hoja('WMS_Mando_Areas', [['Area', 'AlmacenID', 'Dueno', 'DuenoSinRecepcion', 'Seguimiento'], ['Inventario', '101', '31', '', '40'], ['Inventario', '203', '30', '', '40']]);
  const C = w.gas.ctx, dueno = (al) => String(w.gas.hojas.get('WMS_Mando_Areas').v.find((f) => f[0] === 'Inventario' && String(f[1]) === al)[2]);
  const prop = () => w.gas.props.get('AUTOPRUEBA_DUENO_PREVIO');
  assert.throws(() => C._autopruebaDuenoCambiar_(null), /solo corre en el clon/, 'fuera del clon no toca nada');
  assert.deepStrictEqual([dueno('101'), prop()], ['31', undefined]);
  C.__esClon = true;
  w.gas.correr('__esClon = true;');
  assert.match(C._autopruebaDuenoCambiar_(null), /^PRB1 es dueño de Inventario del 101 \(antes: 31\)\./);
  assert.deepStrictEqual([dueno('101'), dueno('203'), JSON.parse(prop())], ['PRB1', '30', { dueno: '31' }], 'solo esa celda; el de antes queda guardado');
  assert.match(C._autopruebaDuenoCambiar_(prop()), /^Listo: el dueño de Inventario del 101 vuelve a ser 31\.$/);
  assert.deepStrictEqual([dueno('101'), prop()], ['31', undefined], 'vuelve el de antes y la propiedad se borra');
  const aud = w.gas.hojas.get('WMS_Auditoria').v.slice(1).map((f) => [String(f[1]), f[2], f[5], String(f[6]), String(f[7])]);
  assert.deepStrictEqual(aud, [['AUTOPRUEBA', 'mando_areas', 'Dueño · Inventario del 101', '31', 'PRB1'], ['AUTOPRUEBA', 'mando_areas', 'Dueño · Inventario del 101', 'PRB1', '31']],
    'cada cambio con su fila, como un cambio de «Quién responde»');
  assert.strictEqual(JSON.parse(w.gas.props.get('MANDO_WMS')).pendiente, 2, 'y sale hacia el cierre como cualquier cambio de la tabla');
});
