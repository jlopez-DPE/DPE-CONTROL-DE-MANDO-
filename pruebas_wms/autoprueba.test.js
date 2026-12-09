// autoprueba.test.js — La autoprueba del clon (Autoprueba_Clon.js, 01/12/2026), corrida aquí contra el Apps Script de mentira.
//
// Lo que decidió la dirección el 01/12/2026 y aquí se cuida:
//   - solo corre en el clon, y solo la dispara su reloj o el menú del libro;
//   - entra SIN clave únicamente como PRB1, PRB2 o PRB3; la sesión dura minutos y se borra; el token no sale a Drive;
//   - no sale ningún correo: si el correo no se puede apagar, no corre;
//   - el reloj en vacío no lee hojas ni escribe; los conteos «AUTOPRUEBA» no pasan de su tope;
//   - y las pruebas E y F dicen MAL cuando el código que prueban está roto.
// Los usuarios, los conteos y los productos son INVENTADOS aquí.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { crearGas } = require('./gas_falso');
const L = require(path.resolve(__dirname, '..', 'WMS - CLON', 'Turnos_Logica.js'));

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const HUELLA = (s) => crypto.createHash('sha256').update(s).digest('hex');
const LIBRO = 'libro-del-clon-de-prueba';
const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;

const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];
const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID',
  'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot',
  'Costo_Snapshot', 'Conteo_Cajas', 'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja',
  'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];
const HISTORIAL = ['Fecha Registro', 'Conteo ID', 'Referencia', 'Proveedor', 'Almacén', 'Usuario', 'Placa Vehículo', 'Nombre Chofer',
  'Hora Llegada', 'Hora Salida', 'Documentos', 'Total Esperado', 'Total Recibido', 'Diferencia Global', 'Total Averías', 'URLs Fotos'];
const PRODUCTOS = ['001002010001', '001002010002', '001002010003', '001002010004', '001002010005', '001002010006'];
const VISTAS = 'dashboard,recepcion,ciclico,conteo,monitor,logistica';

/** Un clon de prueba: sus usuarios (con los tres PRB), conteos viejos con seis productos, el SIC de mentira y su carpeta de Drive. */
function clon(opc) {
  opc = opc || {};
  const gas = crearGas({ archivos: SERVIDOR, libroId: opc.libro || LIBRO });
  gas.correr("AUTOPRUEBA_HUELLA_CLON = '" + HUELLA(LIBRO) + "'; WMS_SELLO = undefined;");
  // El reloj de la prueba: se puede adelantar (el número de un cíclico lleva el minuto, y la caché vence por tiempo).
  gas.correr('(function () { const D = Date; let corr = 0; globalThis.__adelantar = function (ms) { corr += ms; };' +
    'globalThis.Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + corr); } static now() { return D.now() + corr; } }; })()');
  let corr = 0;
  gas.reloj = () => Date.now() + corr;
  gas.adelantar = (ms) => { corr += ms; gas.ctx.__adelantar(ms); };
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101,102,202,203', 'ADMIN', true, VISTAS, 'admin@prueba.test'],
    ['7', 'Almacén 101', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'conteo,recepcion', 'almacen101@prueba.test'],
    ['PRB1', 'Prueba Almacén', 'clave-de-prueba-p1', '101', 'ALMACEN', opc.prb1Inactivo ? false : true, '', ''],
    ['PRB2', 'Prueba Finanzas', 'clave-de-prueba-p2', '101', 'FINANZAS', true, '', ''],
    ['PRB3', 'Prueba Gerencia', 'clave-de-prueba-p3', '101,102,202,203', 'GERENCIA', true, '', '']]);
  const hoy = new Date().toISOString().slice(0, 10) + ' 08:00:00', viejos = [], renglones = [];
  for (let i = 0; i < 6; i++) {
    viejos.push(['CIC-VIEJO-' + i, hoy, 'Ciclico', 'Conteo viejo ' + i, '101', 'Cerrado', '7', 'Media', '', '', '', '', '', '', '', '', '']);
    renglones.push(['v' + i, 'CIC-VIEJO-' + i, "'" + PRODUCTOS[i], 'Producto inventado ' + i, 'CAJAS', 0, 5, 10, '', 5, 0, '', 5, 1, 0, '[]', '']);
  }
  gas.hoja('WMS_Conteos_Header', [HEADER].concat(viejos));
  gas.hoja('WMS_Conteos_Detalle', [DETALLE].concat(renglones));
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  gas.hoja('WMS_Logistica_Historial', [HISTORIAL]);
  gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); gas.props.set('WS_URL_SIC', 'http://sic-de-prueba'); gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
  gas.props.set('EMAIL_NOTIFICATIONS', 'jefe@prueba.test');
  const raiz = new gas.drive.Carpeta('WMS instantaneas');
  gas.props.set('EXPORT_FOLDER_ID', raiz.getId());
  gas.sql = (sql) => (/Stock101_102/.test(sql) ? PRODUCTOS.map((p, i) => ({ MasterArticuloID: p, Stock101_102: 10 + i, Stock202: 0, Stock203: 0, CostoConsolidado: 25 + i }))
    : /@@LANGUAGE/.test(sql) ? [{ Idioma: 'Español', ConGuiones: '2026-01-02', Pegada: '2026-02-01' }] : []);
  // El menú del libro: una interfaz de mentira que contesta lo que la prueba le diga.
  const w = { gas, c: gas.ctx, raiz, avisos: [], contesta: 'YES', deDia: false };
  // La hora de trabajo la pone cada prueba (w.deDia): de día, lo pesado contra el SIC espera. Por omisión, de noche.
  gas.ctx._autopruebaHoraDeTrabajo_ = () => w.deDia === true;
  w.ui = { Button: { YES: 'YES', NO: 'NO', CANCEL: 'CANCEL', OK: 'OK' }, ButtonSet: { YES_NO: 1, YES_NO_CANCEL: 2, OK: 3, OK_CANCEL: 4 },
           alert: (...a) => { w.avisos.push(a.filter((x) => typeof x === 'string').join(' · ')); return w.contesta; } };
  w.conMenu = (hacer) => { gas.ctx.SpreadsheetApp.getUi = () => w.ui; try { return hacer(); } finally { delete gas.ctx.SpreadsheetApp.getUi; } };
  w.instalar = () => w.conMenu(() => { w.contesta = 'YES'; return gas.ctx.autopruebaMenu(); });
  w.reloj = () => gas.disparadores.find((t) => t.fn === 'autopruebaReloj_');
  w.vuelta = () => gas.ctx.autopruebaReloj_({ triggerUid: w.reloj().uid, authMode: gas.ctx.ScriptApp.AuthMode.FULL });
  w.carpeta = () => gas.drive.carpetas.get(gas.props.get('AUTOPRUEBA_CARPETA_ID'));
  w.pedir = (id, pruebas) => w.carpeta().createFile('pedido.json', JSON.stringify({ id, pruebas }), 'application/json');
  w.resultados = () => w.carpeta().archivos().filter((f) => f.getName().startsWith('resultado_'))
    .sort((a, b) => a.getName().localeCompare(b.getName())).map((f) => ({ nombre: f.getName(), texto: f.getBlob().getDataAsString(), r: JSON.parse(f.getBlob().getDataAsString()) }));
  w.encabezados = () => gas.hojas.get('WMS_Conteos_Header').v.slice(1);
  w.mios = () => w.encabezados().filter((f) => String(f[3]).startsWith('AUTOPRUEBA '));
  w.auditoria = () => { const h = gas.hojas.get('WMS_Auditoria'); return h ? h.v.slice(1).map((f) => Array.from(f)) : []; };
  w.sesiones = () => [...gas.cache.keys()].filter((k) => k.startsWith('wms_tok_') && gas.ctx.CacheService.getScriptCache().get(k) !== null);
  // Cada vez que se guarda una sesión, por cuántos segundos.
  w.guardadas = [];
  const real = gas.ctx.CacheService.getScriptCache;
  gas.ctx.CacheService.getScriptCache = () => { const c = real(); const put = c.put; c.put = (k, v, s) => { if (String(k).startsWith('wms_tok_')) w.guardadas.push(s); return put(k, v, s); }; return c; };
  return w;
}
const lineas = (r) => '\n' + r.renglones.join('\n');

/** Los reportes del bloque F, ya armados (el SIC no entra en esta prueba), con lo que cada uno declara como monto. */
function reportesDeMentira(w) {
  w.c.getReporteAuditoriaFacturacion_ = () => ({
    kpis: { 'Líneas': 2, 'Bajo Costo (crítico)': 1, 'Bajo Mínimo': 1, 'Documentos Afectados': 2, 'Sin Precio Lista': 0 },
    data: [{ '01_FECHA': '2026-11-28', '02_SUC': 202, '04_ARTICULO': PRODUCTOS[0], '07_CANTIDAD': 2, '08_VENTA_NETA': 100, '15_MARGEN_BRUTO%': 12, '16_MARGEN_VS_MIN%': 3, '17_ESTADO': 'BAJO MÍNIMO' },
           { '01_FECHA': '2026-11-29', '04_ARTICULO': PRODUCTOS[1], '07_CANTIDAD': 1, '08_VENTA_NETA': 40, '15_MARGEN_BRUTO%': -2, '16_MARGEN_VS_MIN%': -9, '17_ESTADO': 'BAJO COSTO' }],
    _monto: { columnas: ['08_VENTA_NETA', '15_MARGEN_BRUTO%', '16_MARGEN_VS_MIN%', '17_ESTADO'], tarjetas: ['Bajo Costo (crítico)', 'Bajo Mínimo', 'Documentos Afectados', 'Sin Precio Lista'], listas: [] } });
  w.c.getReporteExposicionClase_ = () => ({
    kpis: { 'Clases': 2, 'Top Clase': 'VASOS' }, data: [{ '01_CLASE': 'VASOS', '02_UNIDADES': 5, '06_PCT_FUGA': 1.5, '10_ENE': 3 }, { '01_CLASE': 'BANDEJAS', '02_UNIDADES': 2, '06_PCT_FUGA': 0.2, '10_ENE': 1 }],
    _monto: { columnas: ['06_PCT_FUGA', '10_ENE'], tarjetas: ['Top Clase'], listas: [] } });
  w.c.getReporteDevolucionesRetro_ = () => ({ kpis: { 'Devoluciones': 1 }, data: [{ '1_SUC': 101, '3_DOC': '55', '7_NETO_DOC': 900 }], _monto: { columnas: ['7_NETO_DOC'], tarjetas: [], listas: [] } });
  // w.kardexCon: si la prueba lo pone, solo ese producto en ese almacén tiene movimientos; los demás, ninguno.
  w.kardexPedidos = [];
  w.c.getReporteKardex_ = (f) => (w.kardexPedidos.push([f.sku, String(f.suc)]), (w.kardexCon && !w.kardexCon(f)) ? { saldoInicial: 0, sku: f.sku, movimientos: [] } : { saldoInicial: 10, sku: PRODUCTOS[0], movimientos: [
    { id: 1, tipo: 'VENTA', salida: 2, saldo: 8, auditVentas: 'ALERTA_ROJO', margenPct: 187.5 },
    { id: 2, tipo: 'VENTA', salida: 1, saldo: 7, auditVentas: 'NORMAL', margenPct: 31.4 },
    { id: 3, tipo: 'COMPRA', entrada: 5, saldo: 12, auditVentas: 'N/A', margenPct: null }] });
  // El Expediente (prueba G): un cerco con dos ventas con merma. w.sinVentasConMerma lo deja sin ninguna.
  w.expedientePedidos = [];
  w.c.getReporteExpediente_ = (f) => {
    w.expedientePedidos.push([f.articuloId, String(f.sucursal), f.fechaInicio < f.fechaFin]);
    w.expedienteFiltros = f;
    const ventas = w.sinVentasConMerma ? [] : [
      { fecha: '2026-11-28', doc: 'F1', sucursal: 202, codigo: f.articuloId, cantidad: 4, estado: 'BAJO COSTO', 'RD$ precio': 20, 'RD$ costo': 25, 'RD$ mínimo': 30, 'RD$ bajo costo': 20, 'RD$ bajo mínimo': 40 },
      { fecha: '2026-11-29', doc: 'F2', sucursal: 202, codigo: f.articuloId, cantidad: 3, estado: 'BAJO MÍNIMO', 'RD$ precio': 27, 'RD$ costo': 25, 'RD$ mínimo': 30, 'RD$ bajo costo': 0, 'RD$ bajo mínimo': 9 }];
    return { kpis: { 'Diferencia': '+1 caja', 'RD$ de la diferencia': 50 }, data: [], avisos: [], ficha: { codigo: f.articuloId, nombre: 'Producto inventado', 'RD$ costo': 25 },
      ventana: { desde: f.fechaInicio, hasta: f.fechaFin },
      transaccional: { traslados: [{ doc: 'T1', estado: 'CUADRA' }], devoluciones: [], packing: [], recepciones: [], rutas: [], ventas, existencia_al_conteo: 12,
        resumen: { traslados_abiertos: 0, ventas_con_merma: ventas.length, 'RD$ bajo costo': 20, 'RD$ bajo mínimo': 49 } } };
  };
  w.c.getDashboardCalidad_ =() => ({ resumen: { A: 1, B: 1, C: 0, D: 0 }, trend: { '2026-11': -500 }, items: [
    { articuloId: PRODUCTOS[1], descripcion: 'Producto inventado 1', clase_abc: 'A', impactoDinero: -500, impactoBultos: -5, impActual: 0, impM1: -5, impM2: 0, impM3: 0, estado: 'HISTORICO' },
    { articuloId: PRODUCTOS[0], descripcion: 'Producto inventado 0', clase_abc: 'B', impactoDinero: 120, impactoBultos: 2, impActual: 2, impM1: 0, impM2: 0, impM3: 0, estado: 'ACTIVO' }] });
}

// ── Solo en el clon, solo su reloj, solo el menú ────────────────────────────────────────────────────────────────────

test('en un libro que no es el del clon no corre nada: ni el menú, ni el reloj, ni una sesión', () => {
  const w = clon({ libro: 'el-libro-del-wms-original' });
  assert.strictEqual(w.c._autopruebaEsElClon_(), false);
  w.instalar();
  assert.deepStrictEqual(w.avisos, ['La autoprueba solo corre en el clon.']);
  assert.strictEqual(w.reloj(), undefined, 'no instaló ningún reloj');
  assert.strictEqual(w.gas.props.has('AUTOPRUEBA_CARPETA_ID'), false);
  assert.throws(() => w.c._autopruebaEntrar_('PRB1'), /solo corre en el clon/);
  assert.throws(() => w.c._autopruebaInstalar_(), /solo corre en el clon/);
  // Aunque alguien le instale el reloj a mano, su trabajo no hace nada.
  const t = w.c.ScriptApp.newTrigger('autopruebaReloj_').timeBased().everyMinutes(5).create();
  w.gas.correr("WMS_SELLO = 'sello-nuevo'");
  w.gas.escrituras.length = 0;
  assert.strictEqual(w.c.autopruebaReloj_({ triggerUid: t.uid, authMode: w.c.ScriptApp.AuthMode.FULL }), 'La autoprueba solo corre en el clon.');
  assert.deepStrictEqual(w.gas.escrituras, []);
  assert.deepStrictEqual(w.sesiones(), []);
});

test('el menú: solo desde el libro; instala un solo reloj, les pone sus pantallas a PRB1, PRB2 y PRB3 y a nadie más', () => {
  const w = clon();
  assert.throws(() => w.c.autopruebaMenu(), { message: 'Solo desde el menú del libro.' }, 'desde el web app no corre');
  const antes = JSON.stringify(w.gas.hojas.get('WMS_Usuarios').v.slice(1, 3));
  w.instalar();
  assert.match(w.avisos[1], /Reloj instalado: cada 5 minutos/);
  assert.match(w.avisos[1], /pantallas puestas a PRB1, PRB2, PRB3/);
  assert.strictEqual(w.gas.disparadores.filter((t) => t.fn === 'autopruebaReloj_').length, 1);
  const u = w.gas.hojas.get('WMS_Usuarios').v;
  assert.deepStrictEqual(u.slice(3).map((f) => [f[0], f[6]]), [['PRB1', VISTAS], ['PRB2', VISTAS], ['PRB3', VISTAS]]);
  assert.strictEqual(JSON.stringify(u.slice(1, 3)), antes, 'los demás usuarios quedaron como estaban');
  assert.deepStrictEqual(u.slice(1).map((f) => f[2]), ['clave-de-prueba-1', 'clave-de-prueba-7', 'clave-de-prueba-p1', 'clave-de-prueba-p2', 'clave-de-prueba-p3'], 'la columna de la clave no se tocó');
  assert.strictEqual(w.carpeta().getName(), 'autoprueba');
  assert.strictEqual(w.carpeta().padre, w.raiz, 'dentro de la carpeta de la copia de cada noche');
  const aud = w.auditoria();
  assert.deepStrictEqual(aud.map((f) => [f[1], f[2], f[4], f[5]]), [['AUTOPRUEBA', 'autoprueba_instalar', 'PRB1', 'PermisosVista'], ['AUTOPRUEBA', 'autoprueba_instalar', 'PRB2', 'PermisosVista'],
    ['AUTOPRUEBA', 'autoprueba_instalar', 'PRB3', 'PermisosVista'], ['AUTOPRUEBA', 'autoprueba_instalar', '', 'Reloj']]);
  // Otra vez: sigue habiendo un solo reloj y no vuelve a tocar a los usuarios.
  w.instalar();
  assert.strictEqual(w.gas.disparadores.filter((t) => t.fn === 'autopruebaReloj_').length, 1);
  assert.match(w.avisos[3], /ya tenían sus pantallas/);
  // «No»: lo quita. «Cancelar»: no hace nada.
  w.conMenu(() => { w.contesta = 'CANCEL'; w.c.autopruebaMenu(); });
  assert.ok(w.reloj(), 'con Cancelar el reloj sigue');
  w.conMenu(() => { w.contesta = 'NO'; w.c.autopruebaMenu(); });
  assert.strictEqual(w.reloj(), undefined);
});

test('si falta un usuario de prueba, la instalación lo dice', () => {
  const w = clon();
  w.gas.hojas.get('WMS_Usuarios').v.splice(4, 1);          // sin PRB2
  w.instalar();
  assert.match(w.avisos[1], /FALTAN usuarios de prueba en WMS_Usuarios: PRB2/);
});

test('el trabajo del reloj no corre si no lo llama su reloj', () => {
  const w = clon();
  w.instalar();
  w.gas.correr("WMS_SELLO = 'sello-nuevo'");
  w.gas.escrituras.length = 0;
  for (const e of [undefined, {}, { triggerUid: 'inventado', authMode: 'FULL' }, { triggerUid: 'inventado', authMode: { toString: () => 'FULL' } }]) {
    assert.strictEqual(w.c.autopruebaReloj_(e), 'Solo la corre su reloj.');
  }
  assert.deepStrictEqual(w.gas.escrituras, []);
  assert.deepStrictEqual(w.resultados(), []);
  // Es privada, y de todo el archivo solo lo del menú es público. autopruebaPoliticaB: M2, pieza 4.5 (quien opera, 08/12/2026).
  // autopruebaDuenoPRB1: M2, pieza 4.6 (quien opera, 09/12/2026).
  const texto = fs.readFileSync(path.join(WMS, 'Autoprueba_Clon.js'), 'utf8');
  const publicas = Array.from(texto.matchAll(/^function\s+([A-Za-z0-9_$]+)\s*\(/gm), (m) => m[1]).filter((n) => !/_$/.test(n));
  assert.deepStrictEqual(publicas, ['autopruebaMenu', 'autopruebaVencerPRB3', 'autopruebaPoliticaB', 'autopruebaDuenoPRB1'], 'las cuatro, con su guardia de menú');
  publicas.forEach((n) => assert.ok(new RegExp('function ' + n + '\\(\\) \\{\\r?\\n  if \\(!_esMenuDelLibro_\\(\\)\\) throw').test(texto), n + ': lo primero es la guardia del menú'));
});

test('el reloj en vacío (sin sello nuevo ni pedido) no lee ninguna hoja, no escribe nada y no deja sesiones', () => {
  const w = clon();
  w.instalar();
  w.gas.escrituras.length = 0;
  for (const h of w.gas.hojas.values()) { h.lecturas = 0; h.celdasLeidas = 0; }
  const props = JSON.stringify([...w.gas.props]);
  assert.strictEqual(w.vuelta(), 'Nada que probar.');
  assert.strictEqual(w.vuelta(), 'Nada que probar.');
  assert.deepStrictEqual(w.gas.escrituras, [], 'ninguna escritura en las hojas');
  assert.deepStrictEqual([...w.gas.hojas.values()].filter((h) => h.lecturas).map((h) => h.nombre), [], 'ninguna lectura de las hojas');
  assert.strictEqual(JSON.stringify([...w.gas.props]), props, 'ninguna propiedad cambió');
  assert.deepStrictEqual(w.resultados(), []);
  assert.deepStrictEqual(w.sesiones(), []);
  assert.deepStrictEqual(w.gas.correos, []);
  assert.ok(Number(w.gas.cache.get('autoprueba_vacio_ms')) >= 0, 'deja anotado lo que tardó en vacío');
});

// ── Las sesiones de prueba ──────────────────────────────────────────────────────────────────────────────────────────

test('la sesión de prueba: solo PRB1 a PRB3, dura minutos aunque se use, y se borra', () => {
  const w = clon();
  w.instalar();
  for (const id of ['1', '7', 'prb9', '', null]) assert.throws(() => w.c._autopruebaEntrar_(id), /solo entra como un usuario de prueba/, 'entró como ' + id);
  const S = w.c._autopruebaEntrar_('PRB1');
  assert.match(S.token, UUID);
  assert.deepStrictEqual([S.id, S.u.id, S.u.rol, S.u.verMoneda], ['PRB1', 'PRB1', 'ALMACEN', false]);
  // La puerta la acepta, y usarla no la alarga a 6 horas.
  const r = w.c._autopruebaLlamar_(S, 'obtenerMisConteos', ['1', '101', '']);
  assert.ok(r !== undefined);
  w.gas.adelantar(45 * 1000);                              // pasados los 30 s en que la sesión no se relee
  w.c._autopruebaLlamar_(S, 'obtenerMisConteos', ['1', '101', '']);
  assert.ok(w.guardadas.length >= 3 && w.guardadas.every((s) => s === 120), 'se guardó por ' + w.guardadas.join(', ') + ' segundos');
  assert.strictEqual(w.sesiones().length, 1);
  // A los dos minutos sin usarla, ya no existe.
  w.gas.adelantar(121 * 1000);
  assert.deepStrictEqual(w.sesiones(), []);
  assert.throws(() => w.c.obtenerMisConteos(S.token, '1', '101', ''), { message: 'Tu sesión venció. Vuelve a entrar.' });
  // Y la que dejó viva una vuelta que murió la borra la vuelta siguiente del reloj.
  const S2 = w.c._autopruebaEntrar_('PRB2');
  w.gas.correr('_AUTOPRUEBA_TOKENS_ = []');                 // otra ejecución: no recuerda lo que creó la anterior
  assert.strictEqual(w.sesiones().length, 1);
  w.vuelta();
  assert.deepStrictEqual(w.sesiones(), []);
  assert.throws(() => w.c.obtenerMisConteos(S2.token, '1', '101', ''), { message: 'Tu sesión venció. Vuelve a entrar.' });
});

test('un usuario de prueba inactivo no entra', () => {
  const w = clon({ prb1Inactivo: true });
  assert.throws(() => w.c._autopruebaEntrar_('PRB1'), /Falta el usuario de prueba PRB1 \(o está inactivo\)/);
});

// ── La prueba E ─────────────────────────────────────────────────────────────────────────────────────────────────────

test('E · un pedido la corre entera: todo OK, sin un solo correo, con la sesión borrada y sin que el token salga a Drive', () => {
  const w = clon();
  w.instalar();
  const pedido = w.pedir('pedido-1', ['E']);
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.strictEqual(pedido.isTrashed(), true, 'el pedido se retira al leerlo');
  const res = w.resultados();
  assert.strictEqual(res.length, 1);
  const r = res[0].r;
  assert.deepStrictEqual([r.prueba, r.pedido, r.mal, r.sin_dato, r.intento], ['E', 'pedido-1', 0, 0, 1], lineas(r));
  assert.strictEqual(r.bien, 35, lineas(r));
  assert.ok(r.renglones.some((l) => /correos que habrían salido y no salieron: [3-9]/.test(l)), lineas(r));
  assert.deepStrictEqual(w.gas.correos, [], 'no salió ningún correo');
  // Dirección, 01/12/2026: no se mandan a nadie y se anotan (para quién y asunto) donde la autoprueba los pueda comprobar.
  const cuantos = Number(/no salieron: (\d+)/.exec(r.renglones.join('\n'))[1]);
  assert.ok(r.renglones.some((l) => new RegExp('^OK {3}los ' + cuantos + ' correos de esta prueba no salieron y quedaron anotados en WMS_Auditoria').test(l)), lineas(r));
  const anotados = w.auditoria().filter((f) => f[2] === 'correo_no_enviado');
  assert.strictEqual(anotados.length, cuantos);
  anotados.forEach((f) => {
    assert.deepStrictEqual([f[1], f[3], f[4]], ['CLON', '', ''], 'la fila no va a nombre de una persona ni cuelga de un conteo');
    assert.ok(String(f[7]).length > 5, 'trae el asunto');
    assert.ok(/^(u\w+|\w{0,2}…@[\w.-]+)(, (u\w+|\w{0,2}…@[\w.-]+))*$/.test(String(f[8])), 'para quién: por número de usuario, o la dirección tapada → ' + f[8]);
    assert.ok(!/@prueba\.test/.test(String(f[8]).replace(/…@prueba\.test/g, '')), 'ninguna dirección entera');
  });
  assert.ok(anotados.some((f) => /\bu1\b/.test(String(f[8]))) && anotados.some((f) => /je…@prueba\.test/.test(String(f[8]))), 'el Admin por su número y el correo general, tapado → ' + anotados.map((f) => f[8]).join(' | '));
  // El conteo de prueba quedó cerrado, a nombre de PRB1, con cuatro renglones.
  const mios = w.mios();
  assert.strictEqual(mios.length, 1);
  assert.deepStrictEqual([mios[0][2], mios[0][4], mios[0][5], mios[0][6]], ['Ciclico', 101, 'Cerrado con Ajuste', 'PRB1']);
  assert.strictEqual(w.gas.hojas.get('WMS_Conteos_Detalle').v.filter((f) => f[1] === mios[0][0]).length, 4);
  // La fila de la corrida en WMS_Auditoria.
  const corrida = w.auditoria().filter((f) => f[2] === 'autoprueba');
  assert.deepStrictEqual(corrida.map((f) => [f[1], f[5], f[7]]), [['AUTOPRUEBA', 'E', 'bien ' + r.bien + ' · mal 0 · sin dato 0']]);
  // Sesiones: ninguna viva, ninguna guardada por más de dos minutos, y en Drive no hay nada que parezca un token.
  assert.deepStrictEqual(w.sesiones(), []);
  assert.ok(w.guardadas.length > 10 && w.guardadas.every((s) => s === 120), 'alguna sesión se guardó por más de 120 s: ' + [...new Set(w.guardadas)].join(', '));
  assert.ok(!UUID.test(res[0].texto), 'el resultado trae algo con forma de token o de identificador');
  // Ni el nombre de un producto ni su código: solo cuentas y tiempos.
  assert.ok(!/Producto inventado|0010020100/.test(res[0].texto), 'el resultado trae datos');
  // Después de eso, el reloj vuelve a estar en vacío.
  assert.strictEqual(w.vuelta(), 'Nada que probar.');
});

test('E · dice MAL cuando el código que prueba está roto: sin auditoría, guardando lo que debía rechazar, sin la foto', () => {
  // Sin filas de auditoría.
  let w = clon(); w.instalar();
  w.c._auditar_ = () => 0;
  w.pedir('p', ['E']); w.vuelta();
  let r = w.resultados()[0].r;
  assert.ok(r.mal >= 3 && r.renglones.some((l) => /^MAL {2}WMS_Auditoria: 1 fila de agregar, 1 de imprimir y 9 de cantidad \(hay 0, 0 y 0\)/.test(l)), lineas(r));
  // Un guardado que acepta un renglón de otro conteo.
  w = clon(); w.instalar();
  const real = w.c.guardarAvanceConteo_;
  w.c.guardarAvanceConteo_ = (conteoId, updates, pasos, uid) => ((updates || []).some((u) => /^v\d$/.test(u.detalleId)) ? { success: true, cambios: 1 } : real(conteoId, updates, pasos, uid));
  w.pedir('p', ['E']); w.vuelta();
  r = w.resultados()[0].r;
  assert.ok(r.renglones.some((l) => /^MAL {2}un renglón de otro conteo → LO GUARDÓ/.test(l)), lineas(r));
  // Las diferencias le llegan con su costo a quien no ve montos (decisión del 01/12/2026: no deben).
  w = clon(); w.instalar();
  w.c._diferenciasSinMontos_ = (res) => res;
  w.pedir('p', ['E']); w.vuelta();
  r = w.resultados()[0].r;
  assert.ok(r.mal === 1 && r.renglones.some((l) => /^MAL {2}a quien no ve montos \(PRB1\) la diferencia le llega sin el costo ni el impacto \(le llegan 4 de 4/.test(l)), lineas(r));
  // El SIC no contesta: no se imprime, y la prueba lo dice sin copiar la dirección del SIC.
  w = clon(); w.instalar();
  w.gas.sql = (sql) => { if (/Stock101_102/.test(sql)) throw new Error('Address unavailable: http://10.1.2.3:8080/servicio'); return []; };
  w.pedir('p', ['E']); w.vuelta();
  r = w.resultados()[0];
  assert.ok(r.r.mal >= 1 && r.r.renglones.some((l) => /^MAL {2}imprimir: la foto de existencias sale del SIC → /.test(l)), lineas(r.r));
  assert.ok(!/10\.1\.2\.3|8080|http:/.test(r.texto), 'la dirección del SIC salió al resultado');
  assert.deepStrictEqual(w.sesiones(), [], 'aunque la prueba se corte, la sesión se borra');
});

test('E · si el correo no se puede apagar, no corre: no crea nada y lo dice', () => {
  const w = clon();
  w.instalar();
  let intentos = 0;
  Object.defineProperty(w.c, 'MailApp', { value: Object.freeze({ sendEmail: () => { intentos++; }, getRemainingDailyQuota: () => 100 }), writable: false, configurable: false });
  const antes = JSON.stringify(w.encabezados());
  w.pedir('p', ['E']);
  w.vuelta();
  const r = w.resultados()[0].r;
  assert.deepStrictEqual([r.bien, r.mal], [0, 1], lineas(r));
  assert.match(r.renglones[0], /^MAL {2}no se pudo apagar el correo de esta ejecución: la prueba no corrió y no se creó nada/);
  assert.strictEqual(JSON.stringify(w.encabezados()), antes, 'no creó ningún conteo');
  assert.strictEqual(intentos, 0, 'no intentó mandar ningún correo');
});

test('E · los conteos AUTOPRUEBA no pasan del tope: el más viejo se borra con sus renglones y lo demás no se toca', () => {
  const w = clon();
  w.instalar();
  const ajenos = () => JSON.stringify([w.encabezados().filter((f) => !String(f[3]).startsWith('AUTOPRUEBA ')), w.gas.hojas.get('WMS_Conteos_Detalle').v.filter((f) => String(f[1]).startsWith('CIC-VIEJO-'))]);
  const antes = ajenos(), creados = [];
  for (let i = 1; i <= 5; i++) {
    w.pedir('p' + i, ['E']);
    w.vuelta();
    const r = w.resultados().pop().r;
    assert.strictEqual(r.mal, 0, 'corrida ' + i + lineas(r));
    creados.push(w.mios().pop()[0]);
    assert.ok(w.mios().length <= 3, 'tras la corrida ' + i + ' hay ' + w.mios().length);
    w.gas.adelantar(2 * 60 * 1000);                        // el número de un cíclico lleva el minuto
  }
  assert.strictEqual(new Set(creados).size, 5, 'cinco conteos distintos');
  assert.deepStrictEqual(w.mios().map((f) => f[0]), creados.slice(2), 'quedan los tres más nuevos');
  const detalle = w.gas.hojas.get('WMS_Conteos_Detalle').v;
  creados.slice(0, 2).forEach((id) => assert.strictEqual(detalle.filter((f) => f[1] === id).length, 0, 'quedaron renglones de ' + id));
  creados.slice(2).forEach((id) => assert.strictEqual(detalle.filter((f) => f[1] === id).length, 4));
  assert.strictEqual(ajenos(), antes, 'los conteos que no son de la autoprueba quedaron como estaban');
  assert.deepStrictEqual(w.auditoria().filter((f) => f[2] === 'autoprueba_limpiar').map((f) => [f[1], f[3], f[7]]), creados.slice(0, 2).map((id) => ['AUTOPRUEBA', id, '(borrado)']));
});

test('E · la limpieza no toca un conteo que alguien llamó «AUTOPRUEBA» pero no creó un usuario de prueba', () => {
  const w = clon();
  w.instalar();
  const h = w.gas.hojas.get('WMS_Conteos_Header');
  for (let i = 0; i < 4; i++) h.appendRow(['CIC-DE-PERSONA-' + i, '2026-12-01 08:00:00', 'Ciclico', 'AUTOPRUEBA de una persona', '101', 'Abierto', '7', 'Media', '', '', '', '', '', '', '', '', '']);
  const r = w.c._autopruebaLimpiarConteos_(0);
  assert.deepStrictEqual([r.habia, r.borrados], [0, 0]);
  assert.strictEqual(w.encabezados().filter((f) => String(f[0]).startsWith('CIC-DE-PERSONA-')).length, 4);
});

// ── La prueba F ─────────────────────────────────────────────────────────────────────────────────────────────────────

test('F · los tres reportes y el Kárdex, con quien ve montos y con quien no: todo OK', () => {
  const w = clon();
  w.instalar();
  reportesDeMentira(w);
  w.pedir('pedido-f', ['F']);
  w.vuelta();
  const res = w.resultados()[0], r = res.r;
  assert.deepStrictEqual([r.prueba, r.mal, r.sin_dato], ['F', 0, 0], lineas(r));
  assert.strictEqual(r.bien, 22, lineas(r));
  // El primer producto que se prueba es el de una venta que el reporte trae con margen, en la sucursal de ESA venta: ya
  // tiene su Kárdex con margen. Una vez con cada usuario.
  assert.deepStrictEqual(w.kardexPedidos, [[PRODUCTOS[0], '202'], [PRODUCTOS[0], '202']]);
  assert.ok(!/VASOS|BANDEJAS|BAJO COSTO|187\.5|0010020100/.test(res.texto), 'el resultado trae datos de un reporte');
  // Deja dicho cómo lee el SIC una fecha con guiones (aquí, el SIC de mentira la lee al revés).
  assert.ok(r.renglones.some((l) => /^ {5}fechas: por este servicio el SIC lee «2026-02-01» como 2026-01-02 y «20260201» como 2026-02-01 \(idioma de la conexión: Español\)/.test(l)), lineas(r));
  assert.ok(r.renglones.some((l) => /^OK {3}Kárdex: a quien ve montos le llega el % de margen \(2 movimientos\)/.test(l)), lineas(r));
  assert.deepStrictEqual(w.sesiones(), []);
  assert.deepStrictEqual(w.mios(), [], 'la prueba F no crea conteos');
});

test('F · dice MAL si a quien no ve montos le llega algo, y «sin dato» si un reporte viene sin filas', () => {
  // El filtro de montos no filtra nada.
  let w = clon(); w.instalar(); reportesDeMentira(w);
  w.c._stripMoney_ = (res) => res;
  w.pedir('p', ['F']); w.vuelta();
  let r = w.resultados()[0].r;
  assert.ok(r.mal >= 4, lineas(r));
  assert.ok(r.renglones.some((l) => /^MAL {2}Auditoría de Facturación: a quien no ve montos no le llega ninguna \(llegan 4\)/.test(l)), lineas(r));
  assert.ok(r.renglones.some((l) => /^MAL {2}Kárdex: a quien no ve montos no le llega ni el margen ni la alerta de ventas/.test(l)), lineas(r));
  // El tablero «Calidad» manda el dinero a todos.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.c._calidadSinMontos_ = (res) => res;
  w.pedir('p', ['F']); w.vuelta();
  r = w.resultados()[0].r;
  assert.ok(r.mal === 1 && r.renglones.some((l) => /^MAL {2}Calidad: a quien no ve montos no le llega el dinero de cada producto ni los RD\$ por mes \(le llegan 2 con dinero\)/.test(l)), lineas(r));
  // Un reporte sin filas no dice nada; uno que falla, sí, y sin copiar la dirección.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.c.getReporteExposicionClase_ = () => ({ kpis: {}, data: [] });
  w.c.getReporteDevolucionesRetro_ = () => { throw new Error('Error Devoluciones: [WS-HTTP-500] Invalid column name NETO en http://10.1.2.3:8080/x'); };
  w.pedir('p', ['F']); w.vuelta();
  r = w.resultados()[0];
  assert.ok(r.r.renglones.some((l) => /^s\/d {2}Exposición por clase: sin filas/.test(l)), lineas(r.r));
  assert.ok(r.r.renglones.some((l) => /^MAL {2}Devoluciones retrofechadas: no contestó → /.test(l)), lineas(r.r));
  assert.ok(!/10\.1\.2\.3|http:/.test(r.texto));
  assert.strictEqual(r.r.sin_dato, 1);
  assert.strictEqual(w.c._autopruebaFrenoPuesto_(), '', 'un error del WMS no pone el freno');
});

test('F · los reportes se piden dos veces sobre datos vivos: una venta que entra en medio no es un MAL; perder filas, sí', () => {
  // Entre la llamada con montos y la llamada sin ellos entra una venta: quien no ve montos recibe una fila más.
  let w = clon(); w.instalar(); reportesDeMentira(w);
  const real = w.c.getReporteAuditoriaFacturacion_;
  let veces = 0;
  w.c.getReporteAuditoriaFacturacion_ = () => { const x = real(); veces++; if (veces % 2 === 0) x.data.push(Object.assign({}, x.data[0], { '01_FECHA': '2026-11-30', '07_CANTIDAD': 9 })); return x; };
  w.pedir('p', ['F']); w.vuelta();
  let r = w.resultados()[0].r;
  assert.deepStrictEqual([r.mal, r.sin_dato, r.bien], [0, 0, 22], lineas(r));
  assert.ok(r.renglones.some((l) => /^OK {3}Auditoría de Facturación: las filas de quien ve montos le llegan también a quien no los ve \(entre una llamada y la otra cambiaron 1: 0 ya no están y 1 son nuevas\)/.test(l)), lineas(r));
  // A quien no ve montos le llega la mitad de las filas (o ninguna): eso sí es un MAL.
  for (const quedan of [1, 0]) {
    w = clon(); w.instalar(); reportesDeMentira(w);
    const filtro = w.c._stripMoney_;
    w.c.getReporteExposicionClase_ = () => ({ kpis: { 'Clases': 6 }, data: [1, 2, 3, 4, 5, 6].map((n) => ({ '01_CLASE': 'CLASE ' + n, '02_UNIDADES': n, '06_PCT_FUGA': n / 10, '10_ENE': n })),
      _monto: { columnas: ['06_PCT_FUGA', '10_ENE'], tarjetas: [], listas: [] } });
    w.c._stripMoney_ = (res) => { const x = filtro(res); if (x.data && x.data.length === 6) x.data = x.data.slice(0, quedan * 3); return x; };
    w.pedir('p', ['F']); w.vuelta();
    r = w.resultados()[0].r;
    assert.ok(r.mal === 1 && r.renglones.some((l) => /^MAL {2}Exposición por clase: las filas de quien ve montos le llegan también a quien no los ve/.test(l)), 'con ' + quedan * 3 + ' filas' + lineas(r));
  }
  // Con el SIC lento, la primera llamada se come la vuelta: la segunda ni empieza, y se dice («sin dato», no MAL).
  w = clon(); w.instalar(); reportesDeMentira(w);
  const rapido = w.c.getReporteAuditoriaFacturacion_;
  let pedidas = 0;
  w.c.getReporteAuditoriaFacturacion_ = () => { pedidas++; w.gas.adelantar(256000); return rapido(); };
  w.pedir('p', ['F']); w.vuelta();
  r = w.resultados()[0].r;
  assert.strictEqual(pedidas, 1, 'la Auditoría de Facturación se pidió una sola vez');
  assert.ok(r.mal === 0 && r.renglones.some((l) => /^s\/d {2}Auditoría de Facturación: una llamada al SIC tardó 256 s: no se le pide nada más al SIC en esta corrida/.test(l)), lineas(r));
  // Y deja el freno puesto: la prueba que siga no le pide nada al SIC.
  assert.strictEqual(w.c._autopruebaFrenoPuesto_(), 'una llamada al SIC tardó 256 s');
});

test('F · si a la vuelta del reloj ya no le queda tiempo, no empieza un reporte lento: lo deja «sin dato», no MAL', () => {
  const w = clon(); w.instalar(); reportesDeMentira(w);
  let pedidos = 0;
  const real = w.c.getReporteSeguro;
  w.c.getReporteSeguro = (...a) => { pedidos++; return real(...a); };
  w.gas.correr('AUTOPRUEBA_TOPE_MS = 0');                    // la vuelta empieza ya sin tiempo
  w.pedir('p', ['F']); w.vuelta();
  const r = w.resultados()[0].r;
  assert.deepStrictEqual([r.mal, r.sin_dato, pedidos], [0, 5, 0], lineas(r));
  assert.ok(r.renglones.filter((l) => /^s\/d {2}.*no dio tiempo en esta vuelta del reloj/.test(l)).length === 5, lineas(r));
});

test('F · el Kárdex busca un producto con ventas: prueba los de los conteos y los de las ventas, en los cuatro almacenes', () => {
  // En el clon de verdad, tres corridas seguidas dieron con un producto sin movimientos en ese almacén («sin dato»).
  let w = clon(); w.instalar(); reportesDeMentira(w);
  w.kardexCon = (f) => f.sku === PRODUCTOS[0] && String(f.suc) === '102';      // la venta fue en el 202, pero se movió en el libro del 102
  w.pedir('p', ['F']); w.vuelta();
  let r = w.resultados()[0].r;
  assert.deepStrictEqual([r.mal, r.sin_dato, r.bien], [0, 0, 22], lineas(r));
  // Cada producto en su sitio (el de la venta, en su sucursal; los de los conteos, en el almacén de PRB1), después los
  // almacenes hermanos y después los demás. La segunda venta de mentira no trae sucursal: entra solo en la última pasada.
  assert.deepStrictEqual(w.kardexPedidos, [[PRODUCTOS[0], '202'], [PRODUCTOS[5], '101'], [PRODUCTOS[4], '101'], [PRODUCTOS[5], '102'], [PRODUCTOS[4], '102'],
    [PRODUCTOS[0], '101'], [PRODUCTOS[0], '102'], [PRODUCTOS[0], '102']], 'y al final, el otro usuario con el que sirvió');
  assert.ok(r.renglones.some((l) => /Kárdex: 3 movimientos en 30 días, 2 con margen · encontrado al intento 7/.test(l)), lineas(r));
  // Una venta que el reporte trae SIN margen (sin costo, por ejemplo) no se elige: su Kárdex tampoco lo tendría.
  w = clon(); w.instalar(); reportesDeMentira(w);
  const conMargen = w.c.getReporteAuditoriaFacturacion_;
  w.c.getReporteAuditoriaFacturacion_ = () => { const x = conMargen(); x.data[0]['15_MARGEN_BRUTO%'] = null; return x; };
  w.pedir('p', ['F']); w.vuelta();
  assert.deepStrictEqual(w.kardexPedidos[0], [PRODUCTOS[5], '101'], 'la primera venta va sin margen y la segunda no trae sucursal: empieza por un producto de los conteos');
  assert.strictEqual(w.kardexPedidos.some((k) => k[0] === PRODUCTOS[0]), false, 'el producto de la venta sin margen ni se prueba');
  // Si el Kárdex trae las ventas pero no les encuentra su factura (así está hoy contra el SIC de verdad), lo dice como es
  // y no sigue buscando: con otro producto pasaría lo mismo.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.c.getReporteKardex_ = (f) => (w.kardexPedidos.push([f.sku, String(f.suc)]), { saldoInicial: 10, sku: f.sku, movimientos: [
    { id: 1, tipo: 'OTRO', claseId: 6, salida: 2, saldo: 8, auditVentas: 'SIN_DATO', margenPct: null },
    { id: 2, tipo: 'OTRO', claseId: 6, salida: 1, saldo: 7, auditVentas: 'SIN_DATO', margenPct: null },
    { id: 3, tipo: 'COMPRA', claseId: 2, entrada: 5, saldo: 12, auditVentas: 'N/A', margenPct: null }] });
  w.pedir('p', ['F']); w.vuelta();
  r = w.resultados()[0].r;
  assert.deepStrictEqual([r.mal, r.sin_dato, w.kardexPedidos.length], [0, 1, 2], lineas(r));
  assert.ok(r.renglones.some((l) => /Kárdex: 3 movimientos en 30 días, 0 con margen y 2 ventas sin su factura · encontrado al intento 1/.test(l)), lineas(r));
  assert.ok(r.renglones.some((l) => /^s\/d {2}Kárdex: trae 2 ventas y a ninguna le sale el margen \(no da con su factura\)/.test(l)), lineas(r));
  // A quien no ve montos, ese «SIN_DATO» tampoco le llega: es una alerta de ventas como las otras.
  assert.ok(r.renglones.some((l) => /^OK {3}Kárdex: a quien no ve montos no le llega ni el margen ni la alerta de ventas/.test(l)), lineas(r));
  // Si ninguno tiene movimientos, lo dice («sin dato») y no pasa de doce intentos.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.kardexCon = () => false;
  w.pedir('p', ['F']); w.vuelta();
  r = w.resultados()[0].r;
  assert.deepStrictEqual([r.mal, r.sin_dato, w.kardexPedidos.length], [0, 1, 12], lineas(r));
  assert.ok(r.renglones.some((l) => /^s\/d {2}Kárdex: en 12 intentos \(producto y almacén\) ninguno tuvo movimientos/.test(l)), lineas(r));
});

// ── La prueba S ─────────────────────────────────────────────────────────────────────────────────────────────────────

test('S · la sesión: relee como mucho cada 30 segundos, el sello la hace releer y una cerrada no pasa; todo con PRB1 y por minutos', () => {
  const w = clon(); w.instalar();
  const usuariosAntes = JSON.stringify(w.gas.hojas.get('WMS_Usuarios').v);
  w.gas.escrituras.length = 0;
  w.pedir('pedido-s', ['S']); w.vuelta();
  const res = w.resultados()[0], r = res.r;
  assert.deepStrictEqual([r.prueba, r.mal, r.sin_dato], ['S', 0, 0], lineas(r));
  assert.ok(r.bien >= 11, lineas(r));
  assert.ok(r.renglones.some((l) => /^OK {3}de 6 lecturas seguidas de la sesión, 6 no volvieron a la hoja de usuarios/.test(l)), lineas(r));
  assert.ok(r.renglones.some((l) => /^OK {3}con lo leído hace más de 30 segundos vuelve a la hoja de usuarios, y vale lo que dice la hoja/.test(l)), lineas(r));
  // No tocó la hoja de usuarios, no dejó sesiones y el token no salió a Drive.
  assert.strictEqual(JSON.stringify(w.gas.hojas.get('WMS_Usuarios').v), usuariosAntes);
  assert.deepStrictEqual(w.gas.escrituras.filter((e) => e.hoja === 'WMS_Usuarios'), []);
  assert.deepStrictEqual(w.sesiones(), []);
  assert.ok(!/[0-9a-f]{8}-[0-9a-f]{4}-/.test(res.texto) && !/autoprueba-marca/.test(res.texto), 'ni un token ni la marca en el resultado');
  // La lectura de verdad renueva la sesión por 6 horas: la prueba la vuelve a dejar por minutos enseguida, cada vez.
  const largas = w.guardadas.map((s, i) => [s, w.guardadas[i + 1]]).filter((p) => p[0] > 120);
  assert.ok(largas.length >= 2 && largas.every((p) => p[1] === 120), 'cada guardado de 6 horas va seguido de uno de 120 segundos: ' + JSON.stringify(largas));
  assert.strictEqual(w.guardadas[w.guardadas.length - 1], 120);
});

test('S · dice MAL si la sesión vuelve a la hoja en cada llamada, si no vuelve nunca o si guardar en «Usuarios y roles» no mueve el sello', () => {
  // Como antes del 30/11: relee en cada llamada.
  let w = clon(); w.instalar();
  const real = w.c._sesionLeer_;
  w.gas.correr('SESION_RELEER_S_REAL = SESION_RELEER_S;');
  w.c._sesionLeer_ = (t, pasos) => { w.gas.correr('SESION_RELEER_S = 0'); try { return real(t, pasos); } finally { w.gas.correr('SESION_RELEER_S = SESION_RELEER_S_REAL'); } };
  w.pedir('p', ['S']); w.vuelta();
  let r = w.resultados()[0].r;
  assert.ok(r.mal >= 2 && r.renglones.some((l) => /^MAL {2}de 6 lecturas seguidas de la sesión, 0 no volvieron a la hoja de usuarios/.test(l)), lineas(r));
  // Una sesión que nunca vuelve a la hoja: ni pasado el plazo ni con el sello movido.
  w = clon(); w.instalar();
  const real2 = w.c._sesionLeer_;
  w.c._sesionLeer_ = (t, pasos) => { const c = w.c.CacheService.getScriptCache(), k = 'wms_tok_' + t, cruda = c.get(k);
    if (cruda) { const o = JSON.parse(cruda); o.t = Date.now(); o.v = String(c.get('wms_usr_cambio') || ''); c.put(k, JSON.stringify(o), 120); }
    return real2(t, pasos); };
  w.pedir('p', ['S']); w.vuelta();
  r = w.resultados()[0].r;
  assert.ok(r.renglones.some((l) => /^MAL {2}con lo leído hace más de 30 segundos vuelve a la hoja/.test(l)) && r.renglones.some((l) => /^MAL {2}con el sello movido/.test(l)), lineas(r));
  // Guardar en «Usuarios y roles» no mueve nada.
  w = clon(); w.instalar();
  w.c._sesionInvalidar_ = () => {};
  w.pedir('p', ['S']); w.vuelta();
  r = w.resultados()[0].r;
  assert.ok(r.renglones.some((l) => /^MAL {2}guardar en «Usuarios y roles» mueve el sello de las sesiones/.test(l)) && r.renglones.some((l) => /^MAL {2}con el sello movido/.test(l)), lineas(r));
  // Una sesión cerrada que siguiera pasando.
  w = clon(); w.instalar();
  w.c.accesoCerrarSesion = () => ({ success: true });
  w.pedir('p', ['S']); w.vuelta();
  r = w.resultados()[0].r;
  assert.ok(r.mal === 3 && r.renglones.some((l) => /^MAL {2}con la sesión cerrada ya no hay sesión/.test(l)) && r.renglones.some((l) => /^MAL {2}y la puerta dice que la sesión venció/.test(l)), lineas(r));
  assert.deepStrictEqual(w.sesiones(), [], 'aun así, la prueba no deja la sesión viva');
});

// ── La prueba G ─────────────────────────────────────────────────────────────────────────────────────────────────────

test('G · el Expediente, con quien no ve montos y con quien sí: sin la lista de ventas con merma ni su cuenta', () => {
  // Sola, sin que la F haya anotado nada: toma un producto de los conteos, en el almacén de PRB1.
  let w = clon(); w.instalar(); reportesDeMentira(w);
  w.pedir('pedido-g', ['G']); w.vuelta();
  let res = w.resultados()[0], r = res.r;
  assert.deepStrictEqual([r.prueba, r.mal, r.sin_dato, r.bien], ['G', 0, 0, 7], lineas(r));
  assert.deepStrictEqual(w.expedientePedidos, [[PRODUCTOS[5], '101', true], [PRODUCTOS[5], '101', true]], 'un Expediente de 30 días, primero con quien no ve montos');
  assert.ok(r.renglones.some((l) => /Expediente de 30 días \(un producto de los conteos\)/.test(l)) && r.renglones.some((l) => /Expediente: 2 ventas con merma · ventana del \d{4}-\d{2}-\d{2} al \d{4}-\d{2}-\d{2}/.test(l)), lineas(r));
  // La diferencia va tecleada: sin ella el Expediente termina la ventana en la fecha del último conteo del WMS.
  assert.strictEqual(w.expedienteFiltros.diferencia, '1');
  assert.ok(!/BAJO COSTO|BAJO MÍNIMO|0010020100|"F1"/.test(res.texto), 'el resultado trae datos del reporte');
  assert.deepStrictEqual([w.sesiones(), w.mios()], [[], []], 'ni sesiones vivas ni conteos creados');
  // Después de la F: el producto que la F vio vendido bajo el mínimo, en la sucursal de esa venta.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.pedir('p', ['F', 'G']); w.vuelta();
  res = w.resultados();
  assert.deepStrictEqual(res.map((x) => [x.r.prueba, x.r.mal, x.r.sin_dato]), [['F', 0, 0], ['G', 0, 0]], res.map((x) => lineas(x.r)).join('\n'));
  assert.deepStrictEqual(w.expedientePedidos.map((p) => [p[0], p[1]]), [[PRODUCTOS[0], '202'], [PRODUCTOS[0], '202']], 'la segunda venta de mentira no trae sucursal: no se anota');
  assert.ok(res[1].r.renglones.some((l) => /un producto vendido con merma esta semana/.test(l)), lineas(res[1].r));
  assert.ok(!res.some((x) => /autoprueba_merma|0010020100/.test(x.texto)), 'lo anotado no sale a Drive');
});

test('G · dice MAL si a quien no ve montos le llega la lista o la cuenta, y «sin dato» si el producto no tuvo ventas con merma', () => {
  // El filtro de montos no filtra nada.
  let w = clon(); w.instalar(); reportesDeMentira(w);
  w.c._stripMoney_ = (res) => res;
  w.pedir('p', ['G']); w.vuelta();
  let r = w.resultados()[0].r;
  assert.strictEqual(r.mal, 3, lineas(r));
  assert.ok(r.renglones.some((l) => /^MAL {2}Expediente: a quien no ve montos no le llega la lista de ventas con merma \(le llegan 2\)/.test(l)), lineas(r));
  assert.ok(r.renglones.some((l) => /^MAL {2}Expediente: a quien no ve montos tampoco le llega su cuenta/.test(l)), lineas(r));
  assert.ok(r.renglones.some((l) => /^MAL {2}Expediente: ni los RD\$ del resumen del cerco \(le llegan 2\)/.test(l)), lineas(r));
  // Un producto sin ventas con merma: lo que se puede comprobar se comprueba, y lo demás se dice.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.sinVentasConMerma = true;
  w.pedir('p', ['G']); w.vuelta();
  r = w.resultados()[0].r;
  assert.deepStrictEqual([r.mal, r.sin_dato, r.bien], [0, 1, 7], lineas(r));
  assert.ok(r.renglones.some((l) => /^s\/d {2}Expediente: ese producto no tuvo ventas con merma en la ventana que investigó el Expediente/.test(l)), lineas(r));
  // El SIC no dejó leer las ventas (así fue la primera corrida de verdad, con el SIC lento): se dice eso, no «no tuvo ventas».
  w = clon(); w.instalar(); reportesDeMentira(w);
  const entero = w.c.getReporteExpediente_;
  w.c.getReporteExpediente_ = (f) => { const x = entero(f); x.transaccional.ventas = []; x.transaccional.resumen.ventas_con_merma = 0;
    x.avisos = ['No se pudo leer las ventas (Error de conexión con http://10.1.2.3:8080/x). El resto del expediente es válido.', 'No se pudo leer los packing (lo mismo). El resto del expediente es válido.']; return x; };
  w.pedir('p', ['G']); w.vuelta();
  let lento = w.resultados()[0];
  assert.deepStrictEqual([lento.r.mal, lento.r.sin_dato], [0, 1], lineas(lento.r));
  assert.ok(lento.r.renglones.some((l) => /^s\/d {2}Expediente: el SIC no dejó leer las ventas de ese producto en esta corrida/.test(l)), lineas(lento.r));
  assert.ok(lento.r.renglones.some((l) => /partes que el SIC no dejó leer: 2 con montos y 2 sin ellos/.test(l)) && !/10\.1\.2\.3|http:/.test(lento.texto), lineas(lento.r));
  // Un Expediente que falla lo dice sin copiar la dirección; uno sin cerco (el código no existe) no dice nada.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.c.getReporteExpediente_ = () => { throw new Error('Error Expediente: [WS-HTTP-500] Invalid column name en http://10.1.2.3:8080/x'); };
  w.pedir('p', ['G']); w.vuelta();
  let x = w.resultados()[0];
  assert.ok(x.r.mal === 1 && x.r.renglones.some((l) => /^MAL {2}Expediente: no contestó → /.test(l)) && !/10\.1\.2\.3|http:/.test(x.texto), lineas(x.r));
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.c.getReporteExpediente_ = () => ({ kpis: {}, data: [], avisos: ['El artículo no existe en el catálogo del ERP.'] });
  w.pedir('p', ['G']); w.vuelta();
  x = w.resultados()[0];
  assert.deepStrictEqual([x.r.mal, x.r.sin_dato], [0, 1], lineas(x.r));
  // Sin tiempo para pedirlo dos veces: lo dice («sin dato»), no MAL.
  w = clon(); w.instalar(); reportesDeMentira(w);
  w.gas.correr('AUTOPRUEBA_TOPE_MS = 0');
  w.pedir('p', ['G']); w.vuelta();
  r = w.resultados()[0].r;
  assert.deepStrictEqual([r.mal, r.sin_dato, w.expedientePedidos.length], [0, 1, 1], lineas(r));
});

// ── El reloj: código nuevo, pedidos y pruebas que no terminan ───────────────────────────────────────────────────────

test('con código nuevo (un sello distinto) corre todas las pruebas una vez; con el mismo sello no repite', () => {
  const w = clon();
  w.instalar();
  reportesDeMentira(w);
  w.gas.correr("WMS_SELLO = 'subida-1'");
  assert.strictEqual(w.vuelta(), 'Probado.');
  let res = w.resultados();
  const porPrueba = (l) => l.slice().sort((a, b) => a.r.prueba.localeCompare(b.r.prueba));      // en Drive quedan por nombre de archivo: la corrida es la misma
  assert.deepStrictEqual(porPrueba(res).map((x) => [x.r.prueba, x.r.sello, x.r.pedido, x.r.mal]), [['E', 'subida-1', '', 0], ['F', 'subida-1', '', 0], ['G', 'subida-1', '', 0], ['M', 'subida-1', '', 0], ['S', 'subida-1', '', 0]], res.map((x) => lineas(x.r)).join('\n'));
  assert.strictEqual(JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO')).ultimo, 'subida-1');
  assert.strictEqual(w.vuelta(), 'Nada que probar.');
  assert.strictEqual(w.resultados().length, 5);
  // Un pedido, con el mismo código: corre lo pedido y no cambia el sello probado.
  w.gas.adelantar(2 * 60 * 1000);
  w.pedir('otra-vez', ['F', 'F', 'NO-EXISTE']);
  w.vuelta();
  res = w.resultados();
  assert.deepStrictEqual(res.filter((x) => x.r.pedido).map((x) => [x.r.prueba, x.r.pedido]), [['F', 'otra-vez']]);
  // Otra subida: todas otra vez.
  w.gas.adelantar(2 * 60 * 1000);
  w.gas.correr("WMS_SELLO = 'subida-2'");
  w.vuelta();
  assert.deepStrictEqual(porPrueba(w.resultados().filter((x) => x.r.sello === 'subida-2')).map((x) => x.r.prueba), ['E', 'F', 'G', 'M', 'S']);
});

test('una prueba larga deja la que sigue para la otra vuelta; y si otra vuelta sigue corriendo, esta no entra', () => {
  const w = clon();
  w.instalar();
  reportesDeMentira(w);
  w.gas.correr("WMS_SELLO = 'subida-1'; AUTOPRUEBA_SEGUIR_MS = -1;");      // toda prueba «tardó demasiado»
  const hechas = () => w.resultados().map((x) => x.r.prueba).sort().join('');
  w.vuelta();
  assert.strictEqual(hechas(), 'S');
  assert.deepStrictEqual(JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO')).cola.map((c) => c.pendientes), [['E', 'M', 'F', 'G']]);
  w.gas.cache.set('autoprueba_corriendo', '1');
  assert.strictEqual(w.vuelta(), 'Otra vuelta sigue corriendo.');
  w.gas.cache.delete('autoprueba_corriendo');
  w.vuelta();
  assert.strictEqual(hechas(), 'ES');
  w.vuelta();
  assert.strictEqual(hechas(), 'EMS');
  w.vuelta();
  assert.strictEqual(hechas(), 'EFMS');
  assert.strictEqual(JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO')).ultimo, '', 'falta una: este código todavía no quedó probado');
  w.vuelta();
  assert.strictEqual(hechas(), 'EFGMS');
  assert.strictEqual(JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO')).ultimo, 'subida-1');
});

test('una prueba que no termina (el tope de tiempo de Google) se intenta dos veces y se deja, diciéndolo', () => {
  const w = clon();
  w.instalar();
  // Dos vueltas murieron a mitad de la prueba E: el estado quedó con dos intentos y la prueba pendiente.
  w.gas.props.set('AUTOPRUEBA_ESTADO', JSON.stringify({ ultimo: '', sello: 'subida-1', pedido: 'p', corrida: '20261201_150000', pendientes: ['E'], intentos: { E: 2 } }));
  w.vuelta();
  const r = w.resultados()[0].r;
  assert.deepStrictEqual([r.prueba, r.bien, r.mal, r.intento], ['E', 0, 1, 3]);
  assert.match(r.renglones[0], /^MAL {2}la prueba no terminó en 2 intentos/);
  assert.deepStrictEqual(JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO')).cola, [], 'el estado de antes (una corrida, sin cola) se entiende y se termina');
  assert.deepStrictEqual(w.mios(), [], 'y no volvió a crear nada');
});

test('en Drive se conservan los últimos 30 resultados', () => {
  const w = clon();
  w.instalar();
  for (let i = 0; i < 33; i++) w.carpeta().createFile('resultado_20261101_' + String(100000 + i) + '_E.json', '{}', 'application/json');
  reportesDeMentira(w);
  w.pedir('p', ['F']);
  w.vuelta();
  const nombres = w.resultados().map((x) => x.nombre);
  assert.strictEqual(nombres.length, 30);
  assert.ok(nombres[nombres.length - 1].endsWith('_F.json') && nombres[0] === 'resultado_20261101_100004_E.json', nombres[0] + ' … ' + nombres[nombres.length - 1]);
});

test('el guion de esta PC (autoprueba.js) conoce las mismas pruebas que trae el clon, y el sello no va en git', () => {
  const w = clon();
  const delClon = Object.keys(w.c._autopruebaPruebas_());
  const m = /const PRUEBAS = \[([^\]]*)\]/.exec(fs.readFileSync(path.join(__dirname, 'autoprueba.js'), 'utf8'));
  assert.deepStrictEqual(m[1].split(',').map((x) => x.trim().replace(/'/g, '')), delClon);
  assert.match(fs.readFileSync(path.resolve(__dirname, '..', '.gitignore'), 'utf8'), /^WMS - CLON\/WMS_Sello\.js$/m);
  const pesadas = /const PESADAS = \[([^\]]*)\]/.exec(fs.readFileSync(path.join(__dirname, 'autoprueba.js'), 'utf8'));
  assert.deepStrictEqual(pesadas[1].split(',').map((x) => x.trim().replace(/'/g, '')), Array.from(w.c.AUTOPRUEBA_PESADAS), 'y cuáles son las pesadas');
  assert.deepStrictEqual([w.c.AUTOPRUEBA_TRABAJO_DESDE, w.c.AUTOPRUEBA_TRABAJO_HASTA], [7, 19], 'las horas de trabajo que dijo la dirección');
  // Sin sello (una subida que no lo trajo) el reloj solo atiende pedidos.
  assert.strictEqual(w.c._autopruebaSello_(), '');
});

// ── Lo pesado contra el SIC, fuera de horas de trabajo; y el freno ──────────────────────────────────────────────────

test('en horas de trabajo, lo pesado contra el SIC espera: una subida prueba S y E, y F y G corren cuando pasan las 7 p. m.', () => {
  const w = clon(); w.instalar(); reportesDeMentira(w);
  let alSic = 0;
  const real = w.c.getReporteSeguro;
  w.c.getReporteSeguro = (...a) => { alSic++; return real(...a); };
  const hechas = () => w.resultados().map((x) => x.r.prueba).sort().join('');
  w.deDia = true;
  w.gas.correr("WMS_SELLO = 'subida-de-dia'");
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.strictEqual(hechas(), 'EMS', 'las tres que no piden reportes pesados');
  assert.strictEqual(alSic, 0, 'ni un reporte pedido al SIC');
  let e = JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO'));
  assert.deepStrictEqual([e.ultimo, e.visto, e.cola.map((c) => c.pendientes)], ['', 'subida-de-dia', [['F', 'G']]], 'ese código todavía no quedó probado entero');
  // Las vueltas siguientes, de día: nada que correr, y no vuelven a empezar la corrida.
  w.gas.escrituras.length = 0;
  for (let i = 0; i < 3; i++) assert.strictEqual(w.vuelta(), 'Lo pesado espera a que pasen las horas de trabajo.');
  assert.deepStrictEqual([hechas(), alSic, w.gas.escrituras.length], ['EMS', 0, 0]);
  // Pasan las 7 p. m.
  w.deDia = false;
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.strictEqual(hechas(), 'EFGMS');
  e = JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO'));
  assert.deepStrictEqual([e.ultimo, e.cola], ['subida-de-dia', []]);
  assert.ok(alSic > 0);
  assert.deepStrictEqual(w.resultados().map((x) => x.r.mal), [0, 0, 0, 0, 0]);
});

test('una subida nueva mientras lo pesado esperaba: se prueba el código nuevo y lo que esperaba del anterior se deja', () => {
  const w = clon(); w.instalar(); reportesDeMentira(w);
  w.deDia = true;
  w.gas.correr("WMS_SELLO = 'subida-1'");
  w.vuelta();
  w.gas.adelantar(2 * 60 * 1000);
  w.gas.correr("WMS_SELLO = 'subida-2'");
  w.vuelta();
  const e = JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO'));
  assert.deepStrictEqual([e.visto, e.cola.map((c) => [c.sello, c.pendientes])], ['subida-2', [['subida-2', ['F', 'G']]]]);
  assert.deepStrictEqual(w.resultados().map((x) => [x.r.prueba, x.r.sello]).sort(), [['E', 'subida-1'], ['E', 'subida-2'], ['M', 'subida-1'], ['M', 'subida-2'], ['S', 'subida-1'], ['S', 'subida-2']]);
  w.deDia = false;
  w.gas.adelantar(2 * 60 * 1000);
  w.vuelta();
  assert.deepStrictEqual(w.resultados().filter((x) => /F|G/.test(x.r.prueba)).map((x) => x.r.sello), ['subida-2', 'subida-2'], 'la F y la G corren una vez, sobre el código nuevo');
  assert.strictEqual(JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO')).ultimo, 'subida-2');
});

test('un pedido de día: lo ligero corre, lo pesado espera; con «ahora» (orden de la dirección) corre', () => {
  const w = clon(); w.instalar(); reportesDeMentira(w);
  w.deDia = true;
  w.pedir('de-dia', ['S', 'F']);
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.deepStrictEqual(w.resultados().map((x) => x.r.prueba), ['S']);
  assert.strictEqual(w.vuelta(), 'Lo pesado espera a que pasen las horas de trabajo.');
  // Otro pedido mientras la F espera: se atiende (la S), y la F sigue esperando.
  w.gas.adelantar(2 * 60 * 1000);
  w.pedir('otro', ['S']);
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.deepStrictEqual(w.resultados().map((x) => [x.r.prueba, x.r.pedido]), [['S', 'de-dia'], ['S', 'otro']]);
  assert.deepStrictEqual(JSON.parse(w.gas.props.get('AUTOPRUEBA_ESTADO')).cola.map((c) => [c.pedido, c.pendientes]), [['de-dia', ['F']]]);
  // La orden expresa: «ahora».
  w.gas.adelantar(2 * 60 * 1000);
  w.carpeta().createFile('pedido.json', JSON.stringify({ id: 'con-orden', pruebas: ['G'], ahora: true }), 'application/json');
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.deepStrictEqual(w.resultados().map((x) => [x.r.prueba, x.r.pedido]).sort(), [['G', 'con-orden'], ['S', 'de-dia'], ['S', 'otro']], 'la G del pedido con orden corrió de día; la F del otro sigue esperando');
  // «ahora» tiene que ser un sí de verdad, no un texto.
  w.gas.adelantar(2 * 60 * 1000);
  w.carpeta().createFile('pedido.json', JSON.stringify({ id: 'sin-orden', pruebas: ['G'], ahora: 'true' }), 'application/json');
  assert.strictEqual(w.vuelta(), 'Lo pesado espera a que pasen las horas de trabajo.');
  w.deDia = false;
  w.vuelta();
  assert.deepStrictEqual(w.resultados().map((x) => x.r.pedido).sort(), ['con-orden', 'de-dia', 'de-dia', 'otro', 'sin-orden']);
});

// 02/12/2026: el pedido lo escribe la PC con su cuenta y Drive solo deja tirarlo a su dueño. El clon no podía tirarlo, la
// vuelta se caía y ningún pedido llegó a correr (la F de día que pidió la dirección no corrió).
test('un pedido que el clon no puede tirar (es de la cuenta de la PC): la vuelta no se cae, se atiende una vez, y el siguiente también', () => {
  const w = clon(); w.instalar(); reportesDeMentira(w);
  w.deDia = true;
  const archivo = w.carpeta().createFile('pedido.json', JSON.stringify({ id: 'p1', pruebas: ['S'] }), 'application/json');
  archivo.ajeno = true;
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.deepStrictEqual(w.resultados().map((x) => [x.r.prueba, x.r.pedido]), [['S', 'p1']]);
  // El archivo sigue ahí: la vuelta siguiente no lo atiende otra vez.
  w.gas.adelantar(2 * 60 * 1000);
  assert.strictEqual(w.vuelta(), 'Nada que probar.');
  assert.strictEqual(w.resultados().length, 1);
  // La PC escribe otro pedido en el mismo archivo (así lo deja Drive en la PC): se atiende, y con «ahora» la F corre de día.
  archivo.setContent(JSON.stringify({ id: 'p2', pruebas: ['F'], ahora: true }));
  w.gas.adelantar(2 * 60 * 1000);
  assert.strictEqual(w.vuelta(), 'Probado.');
  assert.deepStrictEqual(w.resultados().map((x) => [x.r.prueba, x.r.pedido]), [['S', 'p1'], ['F', 'p2']]);
  assert.strictEqual(w.carpeta().getFilesByName('pedido.json').hasNext(), true, 'el archivo de la PC se queda en la carpeta');
});

test('el freno: si la primera llamada va lenta, la F no pide nada más, la G no pide nada, y a los 15 minutos se quita', () => {
  const w = clon(); w.instalar(); reportesDeMentira(w);
  let alSic = 0;
  const real = w.c.getReporteSeguro;
  w.c.getReporteSeguro = (...a) => { alSic++; return real(...a); };
  const rapido = w.c.getReporteAuditoriaFacturacion_;
  w.c.getReporteAuditoriaFacturacion_ = () => { w.gas.adelantar(130000); return rapido(); };       // 130 s: lo normal son 40
  w.gas.correr('AUTOPRUEBA_TOPE_MS = 3600000; AUTOPRUEBA_SEGUIR_MS = 3600000;');                       // el tiempo de la vuelta no es lo que se prueba aquí
  w.pedir('p', ['F', 'G']); w.vuelta();
  const [f, g] = w.resultados().map((x) => x.r);
  assert.deepStrictEqual([f.prueba, f.mal, g.prueba, g.mal, alSic], ['F', 0, 'G', 0, 1], lineas(f) + lineas(g));
  assert.ok(f.renglones.some((l) => /^s\/d {2}Auditoría de Facturación: una llamada al SIC tardó 130 s: no se le pide nada más al SIC en esta corrida/.test(l)), lineas(f));
  assert.strictEqual(f.renglones.filter((l) => /^s\/d {2}.*no se pidió \(el freno\)/.test(l)).length, 4, 'los otros dos reportes, Calidad y el Kárdex' + lineas(f));
  assert.ok(g.renglones.some((l) => /^s\/d {2}Expediente: no se le pide nada al SIC en esta corrida: hace menos de 15 minutos, una llamada al SIC tardó 130 s/.test(l)), lineas(g));
  assert.deepStrictEqual(w.expedientePedidos, []);
  // A los 15 minutos el freno ya no está.
  w.gas.adelantar(16 * 60 * 1000);
  assert.strictEqual(w.c._autopruebaFrenoPuesto_(), '');
  w.c.getReporteAuditoriaFacturacion_ = rapido;
  w.pedir('q', ['G']); w.vuelta();
  assert.deepStrictEqual(w.resultados().filter((x) => x.r.pedido === 'q').map((x) => [x.r.mal, x.r.sin_dato]), [[0, 0]]);
});

test('el freno: si el servicio del SIC no contesta es «sin dato» y freno, no MAL; y una llamada que no terminó deja el freno puesto', () => {
  let w = clon(); w.instalar(); reportesDeMentira(w);
  w.c.getReporteAuditoriaFacturacion_ = () => { throw new Error('Error Auditoría Facturación: [WS-HTTP-524] A timeout occurred en http://10.1.2.3:8080/x'); };
  w.pedir('p', ['F']); w.vuelta();
  let x = w.resultados()[0];
  assert.deepStrictEqual([x.r.mal, x.r.bien], [0, 2], lineas(x.r));
  assert.ok(x.r.renglones.some((l) => /^s\/d {2}Auditoría de Facturación: el servicio del SIC no contestó: no se le pide nada más al SIC en esta corrida/.test(l)), lineas(x.r));
  assert.ok(!/10\.1\.2\.3|http:/.test(x.texto));
  assert.strictEqual(w.c._autopruebaFrenoPuesto_(), 'el servicio del SIC no contestó');
  // Qué es del servicio y qué es del WMS.
  const del = (m) => w.c._autopruebaEsDelServicio_(m);
  assert.deepStrictEqual(['[WS-HTTP-502] Bad Gateway', '[WS-HTTP-524] x', 'Exception: Timeout: https://x', 'Address unavailable: x', 'DNS error: x'].map(del), [true, true, true, true, true]);
  assert.deepStrictEqual(['[WS-HTTP-500] Invalid column name', 'TypeError: x is not a function', 'Reporte no permitido: x', 'Tu sesión venció. Vuelve a entrar.', ''].map(del), [false, false, false, false, false]);
  // Una vuelta que muere en mitad de una llamada (el tope de Google): la siguiente encuentra el freno y no vuelve a pedir.
  w = clon(); w.instalar(); reportesDeMentira(w);
  let pedidas = 0;
  w.c.getReporteExpediente_ = () => { pedidas++; assert.strictEqual(w.c._autopruebaFrenoPuesto_(), 'una llamada al SIC no terminó', 'mientras llama, lo deja dicho'); return { kpis: {}, data: [], avisos: [] }; };
  w.pedir('p', ['G']); w.vuelta();
  assert.strictEqual(pedidas, 1);
  assert.strictEqual(w.c._autopruebaFrenoPuesto_(), '', 'si la llamada termina a tiempo, el freno se quita');
  w.c._autopruebaFrenar_('una llamada al SIC no terminó');                                            // como lo dejaría una vuelta muerta
  w.gas.adelantar(2 * 60 * 1000);
  w.pedir('q', ['G']); w.vuelta();
  assert.strictEqual(pedidas, 1, 'no volvió a pedir');
  assert.ok(w.resultados().some((y) => y.r.pedido === 'q' && y.r.mal === 0 && y.r.sin_dato === 1), 'y lo dice como «sin dato»');
});

// ── El correo del clon no sale ───────────────────────────────────────────────────────────────────────────────────────

test('el correo del clon: un aviso no sale y queda anotado; fuera del clon sale como siempre; el código de acceso sale', () => {
  const w = clon();
  assert.strictEqual(w.c._CORREO_CLON_.puesto, true, 'la puerta se pone al cargar el archivo');
  // Las dos formas de llamar a MailApp.sendEmail.
  w.gas.correr("MailApp.sendEmail({ to: 'admin@prueba.test, Almacen101@prueba.test', cc: 'jefe@prueba.test; otro@fuera.test', subject: '[WMS] Conteo CIC-1 finalizado', htmlBody: '<b>x</b>' })");
  w.gas.correr("MailApp.sendEmail('admin@prueba.test', '[WMS] Otro aviso', 'cuerpo', { bcc: 'almacen101@prueba.test' })");
  assert.deepStrictEqual(w.gas.correos, [], 'ninguno salió');
  const filas = w.auditoria().filter((f) => f[2] === 'correo_no_enviado');
  assert.deepStrictEqual(filas.map((f) => [f[1], f[5], f[7], f[8]]), [
    ['CLON', 'para 4', '[WMS] Conteo CIC-1 finalizado', 'u1, u7, je…@prueba.test, ot…@fuera.test'],
    ['CLON', 'para 2', '[WMS] Otro aviso', 'u1, u7']]);
  assert.ok(!/admin@|almacen101@|jefe@|otro@/i.test(JSON.stringify(filas)), 'ninguna dirección entera en la hoja');
  // Si no se puede anotar (la hoja ocupada), tampoco sale.
  w.c._conCandado_ = () => { throw new Error('Otra persona está guardando. Intenta de nuevo.'); };
  w.gas.correr("MailApp.sendEmail({ to: 'admin@prueba.test', subject: 'x' })");
  assert.deepStrictEqual(w.gas.correos, []);
  // El código para entrar se reconoce porque lo manda el acceso (el archivo Auth).
  assert.deepStrictEqual(['Error\n    at accesoPedirCodigo (Auth:776:13)\n    at x (Code:1:1)', 'Error\n    at Object.accesoPedirCodigo (Auth.js:776:13)'].map((p) => w.c._correoClonEsDelAcceso_(p)), [true, true]);
  assert.deepStrictEqual(['Error\n    at _notificar_ (Controller_Notificaciones:46:5)', 'Error\n    at x (Authorizer.js:3:1)', ''].map((p) => w.c._correoClonEsDelAcceso_(p)), [false, false, false]);
  // Dirección, 02/12/2026: «sale solo si va a la dirección de quien prueba. Si fuera a cualquier otra dirección, no sale
  // y se anota como los avisos.» La dirección de quien prueba es la propiedad ACCESO_CORREO_PRUEBA.
  const sale = (esClon, delAcceso, para, prueba) => w.c._correoClonSale_(esClon, delAcceso, para, prueba);
  assert.deepStrictEqual([sale(true, true, ['quien@prueba.test'], ' Quien@Prueba.test '), sale(true, true, ['otro@prueba.test'], 'quien@prueba.test'), sale(true, true, ['quien@prueba.test'], ''),
    sale(true, true, ['quien@prueba.test', 'otro@prueba.test'], 'quien@prueba.test'), sale(true, false, ['quien@prueba.test'], 'quien@prueba.test'), sale(true, true, [], 'quien@prueba.test')],
    [true, false, false, false, false, false], 'solo el código de acceso que va, entero, a la dirección de quien prueba');
  assert.deepStrictEqual([sale(false, false, ['a@b.test'], ''), sale(false, true, ['a@b.test'], '')], [true, true], 'fuera del clon, siempre');
  // Por la puerta de verdad, con un correo mandado desde el archivo del acceso.
  const v = clon();
  require('node:vm').runInContext('function __codigoDeAcceso(o) { MailApp.sendEmail(o); }', v.gas.ctx, { filename: 'Auth.js' });
  v.c.__codigoDeAcceso({ to: 'almacen101@prueba.test', subject: 'Tu código para entrar al WMS', body: 'x' });
  assert.deepStrictEqual(v.gas.correos, [], 'sin dirección de quien prueba, el código de una persona no sale');
  assert.deepStrictEqual(v.auditoria().filter((f) => f[2] === 'correo_no_enviado').map((f) => [f[7], f[8]]), [['Tu código para entrar al WMS', 'u7']], 'y se anota como los avisos');
  v.gas.props.set('ACCESO_CORREO_PRUEBA', 'quien@prueba.test');
  v.c.__codigoDeAcceso({ to: 'almacen101@prueba.test', subject: 'Tu código para entrar al WMS', body: 'x' });
  assert.deepStrictEqual(v.gas.correos, [], 'a otra dirección que no es la de quien prueba, tampoco');
  v.c.__codigoDeAcceso({ to: 'quien@prueba.test', subject: '[prueba · usuario 7] Tu código para entrar al WMS', body: 'x' });
  assert.deepStrictEqual(v.gas.correos.map((c) => c.to), ['quien@prueba.test'], 'a la dirección de quien prueba, sí sale');
  assert.strictEqual(v.auditoria().filter((f) => f[2] === 'correo_no_enviado').length, 2, 'el que salió no se anota');
  // Un aviso que no viene del acceso no sale ni a la dirección de quien prueba.
  v.gas.correr("MailApp.sendEmail({ to: 'quien@prueba.test', subject: '[WMS] Aviso' })");
  assert.strictEqual(v.gas.correos.length, 1);
  // En un libro que no es el del clon (si el archivo viajara por error al original), el correo sale como siempre.
  const o = clon({ libro: 'el-libro-del-wms-original' });
  o.gas.correr("MailApp.sendEmail({ to: 'admin@prueba.test', subject: '[WMS] Aviso de verdad' })");
  assert.deepStrictEqual(o.gas.correos.map((c) => c.subject), ['[WMS] Aviso de verdad']);
  assert.deepStrictEqual(o.auditoria().filter((f) => f[2] === 'correo_no_enviado'), []);
});

// ── El reingreso: PRB3 desactivado un minuto ─────────────────────────────────────────────────────────────────────────

test('el reingreso: el menú desactiva a PRB3 un minuto y lo reactiva; solo desde el libro del clon; y si no lo reactiva, lo hace el reloj', () => {
  const w = clon(); w.instalar();
  const usuarios = () => w.gas.hojas.get('WMS_Usuarios').v;
  const activo = (id) => usuarios().find((f) => String(f[0]) === id)[5];
  const sinPRB3 = () => JSON.stringify(usuarios().filter((f) => String(f[0]) !== 'PRB3'));
  const antes = sinPRB3();
  assert.throws(() => w.c.autopruebaVencerPRB3(), { message: 'Solo desde el menú del libro.' });
  // Con «No» no pasa nada.
  w.conMenu(() => { w.contesta = 'NO'; w.c.autopruebaVencerPRB3(); });
  assert.strictEqual(activo('PRB3'), true);
  // Con «Sí»: desactivado durante la espera, activo al volver; todas las sesiones releen las dos veces.
  let durante = null, sellos = [];
  w.c.Utilities.sleep = (ms) => { durante = [ms, activo('PRB3'), w.gas.props.has('AUTOPRUEBA_PRB3_INACTIVO')]; sellos.push(w.gas.cache.get('wms_usr_cambio')); };
  w.conMenu(() => { w.contesta = 'YES'; w.c.autopruebaVencerPRB3(); });
  assert.deepStrictEqual(durante, [60000, false, true]);
  assert.deepStrictEqual([activo('PRB3'), w.gas.props.has('AUTOPRUEBA_PRB3_INACTIVO')], [true, false]);
  assert.ok(sellos[0] && w.gas.cache.get('wms_usr_cambio') !== sellos[0], 'el sello de las sesiones se movió al desactivar y otra vez al reactivar');
  assert.match(w.avisos[w.avisos.length - 1], /PRB3 volvió a estar activo/);
  assert.strictEqual(sinPRB3(), antes, 'no tocó a ningún otro usuario');
  assert.deepStrictEqual(w.auditoria().filter((f) => f[2] === 'autoprueba_reingreso').map((f) => [f[1], f[4], f[5], f[6], f[7]]),
    [['AUTOPRUEBA', 'PRB3', 'Activo', 'true', 'false'], ['AUTOPRUEBA', 'PRB3', 'Activo', 'false', 'true']]);
  // Con PRB3 desactivado, su sesión se pierde en la llamada siguiente: eso es lo que deja ver el reingreso.
  const token = w.c.Utilities.getUuid();
  const L = w.c._sesionLibro_(), fila = L.data.findIndex((f, i) => i > 0 && String(f[0]) === 'PRB3');
  w.c.CacheService.getScriptCache().put('wms_tok_' + token, w.c._sesionGuardada_(w.c._accesoUsuario_(L, fila, token), Date.now(), String(w.gas.cache.get('wms_usr_cambio') || '')), 21600);
  assert.ok(w.c._sesionLeer_(token), 'con PRB3 activo, su sesión vale');
  w.c._autopruebaReingresoPoner_(false, 'prueba');
  assert.strictEqual(w.c._sesionLeer_(token), null, 'desactivado: la sesión se pierde');
  // El menú se cayó a mitad (no lo reactivó): el reloj lo reactiva en su vuelta siguiente, pasado el minuto y medio.
  w.gas.adelantar(60 * 1000);
  assert.strictEqual(w.vuelta(), 'Nada que probar.');
  assert.strictEqual(activo('PRB3'), false, 'todavía dentro de su minuto: no se toca');
  w.gas.adelantar(60 * 1000);
  w.vuelta();
  assert.deepStrictEqual([activo('PRB3'), w.gas.props.has('AUTOPRUEBA_PRB3_INACTIVO')], [true, false]);
  assert.match(String(w.auditoria().filter((f) => f[2] === 'autoprueba_reingreso').pop()[8]), /la vuelta de la autoprueba: el menú no lo reactivó/);
  // Si la espera falla, igual lo reactiva y lo dice.
  w.c.Utilities.sleep = () => { throw new Error('se cortó'); };
  w.conMenu(() => { w.contesta = 'YES'; w.c.autopruebaVencerPRB3(); });
  assert.strictEqual(activo('PRB3'), true);
  assert.match(w.avisos[w.avisos.length - 1], /No se pudo: se cortó/);
  // Fuera del clon no hace nada.
  const o = clon({ libro: 'el-libro-del-wms-original' });
  o.conMenu(() => { o.contesta = 'YES'; o.c.autopruebaVencerPRB3(); });
  assert.deepStrictEqual(o.avisos, ['La autoprueba solo corre en el clon.']);
  assert.throws(() => o.c._autopruebaReingresoPoner_(false, 'x'), /solo corre en el clon/);
  assert.strictEqual(o.gas.hojas.get('WMS_Usuarios').v.find((f) => String(f[0]) === 'PRB3')[5], true);
});

// ── El menú del libro ───────────────────────────────────────────────────────────────────────────────────────────────

test('el reloj del Centro de mando se reinstala desde el libro, y solo desde el libro', () => {
  const w = clon();
  assert.throws(() => w.c.menuRelojMando(), { message: 'Solo desde el menú del libro.' });
  w.c.ScriptApp.newTrigger('mandoCargarPublicacion').timeBased().everyMinutes(5).create();      // el viejo, instalado desde el web app
  const viejo = w.gas.disparadores[0].uid;
  w.conMenu(() => { w.contesta = 'NO'; w.c.menuRelojMando(); });
  assert.strictEqual(w.gas.disparadores[0].uid, viejo, 'con «No» no cambia nada');
  w.conMenu(() => { w.contesta = 'YES'; w.c.menuRelojMando(); });
  const relojes = w.gas.disparadores.filter((t) => t.fn === 'mandoCargarPublicacion');
  assert.strictEqual(relojes.length, 1);
  assert.notStrictEqual(relojes[0].uid, viejo, 'es uno nuevo');
  assert.match(w.avisos[w.avisos.length - 1], /Reloj reinstalado/);
  // En un proyecto que no deja crear relojes por código (el original), lo dice y explica cómo hacerlo a mano.
  w.gas.sinPermisoDeDisparadores = true;
  w.conMenu(() => { w.contesta = 'YES'; w.c.menuRelojMando(); });
  assert.match(w.avisos[w.avisos.length - 1], /No se pudo.*se crea a mano en el editor.*mandoCargarPublicacion, cada 5 minutos/s);
});

test('el menú del libro ofrece la autoprueba solo donde está su archivo', () => {
  const armar = (archivos) => {
    const gas = crearGas({ archivos, libroId: LIBRO });
    const puestos = [];
    const menu = () => { const m = { addItem: (t, f) => { puestos.push(f); return m; }, addSeparator: () => m, addSubMenu: () => m, addToUi: () => m }; return m; };
    gas.ctx.SpreadsheetApp.getUi = () => ({ createMenu: menu });
    gas.ctx.onOpen();
    return puestos;
  };
  assert.ok(armar(SERVIDOR).includes('autopruebaMenu'));
  const sin = armar(SERVIDOR.filter((a) => a !== 'Autoprueba_Clon.js'));          // el sello (WMS_Sello.js) sí viaja: lo lee «Mantenimiento»
  assert.ok(!sin.includes('autopruebaMenu') && sin.includes('menuRelojMando') && sin.includes('prepararClon'));
});

// ── M · el buzón del Centro de mando (M2, bloque 2; 07/12/2026) ──────────────────────────────────────────────────────

/** Lo que la M necesita del Centro de mando: la carpeta y la última revisión cargada (WMS_Alertas), con casos de dos edificios. */
function conMando(w, opc) {
  opc = opc || {};
  w.mando = w.raiz.createFolder('centro_mando');
  const cols = Array.from(w.c.MANDO_COL_CASOS);
  const caso = (id, edificio, almacen, m2, espera) => {
    const f = cols.map(() => '');
    f[0] = id; f[1] = 'R12'; f[4] = edificio; f[5] = almacen; f[20] = espera || ''; f[26] = m2 || '';
    return f;
  };
  const filas = opc.sinCasos101 ? [caso('c203-a', '203', 203)]
    : [caso('c101-recuento', '101', 101, 'en_recuento'), caso('c101-espera', '101', 101, '', 'Política de compras'), caso('c101-abierto', '101', 102), caso('c203-a', '203', 203)];
  // Pieza 4.2 (08/12/2026): el caso abierto del 101 tiene su dueño (el 7), su paso y quién puede qué; PRB1, nada.
  const abierto = filas.find((f) => f[0] === 'c101-abierto');
  if (abierto) {
    abierto[cols.indexOf('Dueno')] = '7';
    abierto[cols.indexOf('M2Paso')] = 'dueno';
    abierto[cols.indexOf('M2Puede')] = JSON.stringify(opc.puede || { 7: ['recontar', 'justificar', 'ajustar'], 2: ['investigar'] });
    abierto[cols.indexOf('M2Contaron')] = '6';
  }
  w.gas.hoja('WMS_Alertas', [cols].concat(filas));
  // La revisión cargada, con lo que necesita una portada (formato y edificios). Al empezar, una de hace una hora.
  w.revision = (ms) => w.gas.props.set('MANDO_ESTADO', JSON.stringify({ formato: w.c.MANDO_FORMATO, hora_ms: ms, hora: '2026-12-07 09:00:00', fecha: '2026-12-07',
    edificios: [{ id: '101', nombre: '101 y 102' }, { id: '203', nombre: '203' }] }));
  w.revision(w.gas.reloj() - 60 * 60 * 1000);
  w.buzon = () => { const h = w.gas.hojas.get('WMS_Mando_Buzon'); return h ? h.v.slice(1).map((f) => Array.from(f).map(String)) : []; };
  w.archivoBuzon = () => { const f = w.mando.archivos().find((x) => x.getName() === 'mando_buzon.json' && !x.isTrashed()); return f ? JSON.parse(f.getBlob().getDataAsString()) : null; };
  w.esperan = () => JSON.parse(w.gas.props.get('AUTOPRUEBA_M_ACCIONES') || '[]');
  w.responde = (id, estado, motivo) => w.c._mandoBuzonRespuestas_({ origen: 'prueba', acciones: [{ id, estado, motivo, decidida: '2026-12-07 10:00' }] });
  let n = 0;
  w.correrM = () => { w.gas.adelantar(60 * 1000); w.pedir('m' + (++n), ['M']); w.vuelta(); return w.resultados().filter((x) => x.r.prueba === 'M').pop().r; };
  return w;
}

test('M · la ida: lo rechazado no deja nada; el recuento de PRB1 deja su fila, su auditoría y sale hacia el cierre de la capa de prueba', () => {
  const w = conMando(clon());
  w.instalar();
  const usuarios = JSON.stringify(w.gas.hojas.get('WMS_Usuarios').v);
  const r = w.correrM();
  assert.deepStrictEqual([r.mal, r.sin_dato], [0, 1], lineas(r));
  assert.match(lineas(r), /OK {3}sin sesión, la puerta del buzón dice que la sesión venció/);
  assert.match(lineas(r), /OK {3}PRB1 tal como está en la hoja \(nivel 0\) no tiene portada/);
  assert.match(lineas(r), /OK {3}un caso de otro almacén \(el 203\) no entra/);
  assert.match(lineas(r), /OK {3}devolver con plazo nuevo sin motivo no entra/);
  assert.match(lineas(r), /OK {3}«tomarlo» un caso que no está en la última revisión no entra/);
  assert.match(lineas(r), /OK {3}nada de lo rechazado dejó fila en el buzón/);
  assert.match(lineas(r), /OK {3}PRB1 devuelve con plazo nuevo el mismo caso y la puerta dice «Recibido»/);
  assert.match(lineas(r), /OK {3}y la devolución con plazo nuevo, con su motivo/);
  assert.match(lineas(r), /s\/d {2}la respuesta del cierre a esta acción se ve en la próxima corrida de la M/);
  // Dos filas, las de PRB1, en el caso abierto del 101 (ni el que ya está en recuento ni el que espera política): el recuento
  // y la devolución con plazo nuevo (la escalera, bloque 3), cada una con solo su dato.
  const b = w.buzon();
  assert.deepStrictEqual(b.map((f) => f.slice(2, 6).concat(f.slice(6).filter(Boolean))),
    [['PRB1', 'c101-abierto', 'recontar', '{"persona":"PRB2"}'], ['PRB1', 'c101-abierto', 'devolver_plazo', '{"motivo":"autoprueba M"}']]);
  const aud = w.auditoria().filter((f) => f[2] === 'mando_accion');
  assert.deepStrictEqual(aud.map((f) => [String(f[1]), String(f[7]), String(f[9])]), [['PRB1', b[0][0], 'c101-abierto'], ['PRB1', b[1][0], 'c101-abierto']]);
  const a = w.archivoBuzon();
  assert.deepStrictEqual([a.origen, a.filas.map((f) => [f.id, f.usuario, f.caso, f.accion, f.datos])],
    ['prueba', [[b[0][0], 'PRB1', 'c101-abierto', 'recontar', { persona: 'PRB2' }], [b[1][0], 'PRB1', 'c101-abierto', 'devolver_plazo', { motivo: 'autoprueba M' }]]]);
  assert.deepStrictEqual(w.esperan().map((x) => [x.id, x.accion]), [[b[0][0], 'recontar'], [b[1][0], 'devolver_plazo']], 'las dos quedan esperando la respuesta del cierre');
  assert.strictEqual(JSON.stringify(w.gas.hojas.get('WMS_Usuarios').v), usuarios, 'la hoja de usuarios no se toca: el nivel 3 vive solo en la sesión');
  assert.deepStrictEqual(w.sesiones(), [], 'y la sesión de prueba se borró');
  assert.doesNotMatch(JSON.stringify(w.resultados()), UUID, 'ni un token en Drive');
});

test('M · 4.2: a PRB1 no le llega ninguna acción, ni lo de los demás, ni un monto, y le vuelve solo lo suyo; si no, MAL', () => {
  let w = conMando(clon());
  w.instalar();
  let r = w.correrM();
  assert.strictEqual(r.mal, 0, lineas(r));
  assert.match(lineas(r), /OK {3}y con ese nivel tampoco le llega una portada: ni casos, ni acciones, ni montos/);
  assert.match(lineas(r), /OK {3}PRB1 \(nivel 3\) abre su portada del 101/);
  assert.match(lineas(r), /OK {3}a PRB1 no le llega ninguna acción en los 3 casos de su portada \(no es dueño de nada; otras personas tienen acciones en 1 de ellos\)/);
  assert.match(lineas(r), /OK {3}cada caso dice su dueño y su paso \(1 de 3/);
  assert.match(lineas(r), /OK {3}ni lo que pueden hacer los demás, ni quién contó/);
  assert.match(lineas(r), /OK {3}al nivel 3 no le llega ningún monto/);
  assert.match(lineas(r), /OK {3}son sus 0 acciones del buzón/);
  r = w.correrM();
  assert.match(lineas(r), /OK {3}son sus 2 acciones del buzón con lo que contestó el cierre \(0 «No entró», 2 «Enviado»\), y ninguna de otra persona/, lineas(r));
  // Lo que tiene que dar MAL: PRB1 con una acción, la guía con lo de los demás, un monto, o las acciones de otra persona.
  const rota = (romper, opc) => { const x = conMando(clon(), opc); x.instalar(); if (romper) romper(x); return lineas(x.correrM()); };
  assert.match(rota(null, { puede: { PRB1: ['ajustar'], 7: ['ajustar'] } }), /MAL {2}a PRB1 no le llega ninguna acción .*: el c101-abierto trae \["ajustar"\]/);
  assert.match(rota((x) => { x.c._mandoGuiaDePersona_ = (g) => g; }), /MAL {2}ni lo que pueden hacer los demás, ni quién contó/);
  assert.match(rota((x) => { x.c._mandoSinDinero_ = (o) => o; }), /MAL {2}al nivel 3 no le llega ningún monto \(trae portada\.guia\.casos\.0\.monto\)/);
  w = conMando(clon());
  w.instalar();
  w.gas.hoja('WMS_Mando_Buzon', [Array.from(w.c.MANDO_BUZON_COLS), ['otro-1', '2026-12-07 08:00:00', 'PRB2', 'c101-abierto', 'ajustar', '{}', '', '', '']]);
  const real = w.c._mandoMisAcciones_;
  w.c._mandoMisAcciones_ = (u, a) => real('PRB2', a);
  assert.match(lineas(w.correrM()), /MAL {2}son sus 0 acciones del buzón .*: la otro-1 no cuadra/);
  // Sin quién puede qué en la revisión cargada (antes de que el clon cargue una con la 4.2): «sin dato», no OK ni MAL.
  assert.match(rota(null, { puede: {} }), /s\/d {2}la revisión que cargó el clon no trae quién puede qué en esos casos: «ninguna acción para PRB1» no se prueba esta vez/);
});

test('M · la vuelta: el rechazo del cierre es OK; sin una revisión nueva, «sin dato»; una revisión que ya la vio y sin respuesta, MAL; aceptarla, MAL', () => {
  const w = conMando(clon());
  w.instalar();
  w.correrM();
  const primeras = w.esperan().map((x) => x.id);
  // Todavía no pasa una vuelta del cierre: las dos esperan, y manda otras dos.
  let r = w.correrM();
  assert.deepStrictEqual([r.mal, r.sin_dato], [0, 3], lineas(r));
  assert.strictEqual((lineas(r).match(/s\/d {2}vuelta: la acción de .* espera la próxima vuelta del cierre/g) || []).length, 2);
  const cuatro = w.esperan().map((x) => x.id);
  assert.deepStrictEqual([cuatro.length, cuatro.slice(0, 2)], [4, primeras]);
  // El cierre pasa (20 minutos después) y contesta las cuatro: rechazadas. La vuelta queda probada: ningún «sin dato».
  w.gas.adelantar(20 * 60 * 1000);
  w.revision(w.gas.reloj());
  cuatro.forEach((id) => w.responde(id, 'rechazada', 'El caso no ha subido: sigue con su dueño.'));
  r = w.correrM();
  assert.deepStrictEqual([r.bien > 0, r.mal, r.sin_dato], [true, 0, 0], lineas(r));
  assert.strictEqual((lineas(r).match(/OK {3}vuelta: el cierre rechazó el recuento que pidió PRB1 el /g) || []).length, 2);
  assert.strictEqual((lineas(r).match(/OK {3}vuelta: el cierre rechazó la devolución con plazo nuevo que mandó PRB1 el /g) || []).length, 2);
  const [id3, id3b] = w.esperan().map((x) => x.id);
  assert.ok(id3 && id3b && !cuatro.includes(id3) && !cuatro.includes(id3b), 'las contestadas ya no esperan; las nuevas, sí');
  // Si el cierre ACEPTARA cualquiera de las dos (PRB1 no es dueño de nada ni tiene un caso que haya subido), es MAL.
  w.responde(id3, 'aceptada', '');
  w.responde(id3b, 'aceptada', '');
  r = w.correrM();
  assert.match(lineas(r), /MAL {2}vuelta: el cierre ACEPTÓ el recuento que pidió PRB1/);
  assert.match(lineas(r), /MAL {2}vuelta: el cierre ACEPTÓ la devolución con plazo nuevo que mandó PRB1/);
  // Una revisión que empezó más de 15 minutos después de la acción, y la acción sin respuesta: MAL (y sigue esperando).
  const [id4] = w.esperan().map((x) => x.id);
  w.gas.adelantar(16 * 60 * 1000);
  w.revision(w.gas.reloj());
  r = w.correrM();
  assert.match(lineas(r), /MAL {2}vuelta: el clon ya cargó la revisión de .* y la acción de .* sigue sin respuesta/);
  assert.ok(w.esperan().some((x) => x.id === id4));
});

test('M · con la PC apagada no se acumulan filas: con 4 esperando no manda más; y sin un caso del 101 no manda nada', () => {
  let w = conMando(clon());
  w.instalar();
  for (let i = 0; i < 2; i++) w.correrM();
  assert.strictEqual(w.buzon().length, 4);
  const r = w.correrM();
  assert.strictEqual(w.buzon().length, 4, 'la tercera corrida no manda nada');
  assert.match(lineas(r), /s\/d {2}ya hay 4 acciones de la M esperando al cierre/);
  assert.strictEqual(r.mal, 0, lineas(r));
  w = conMando(clon(), { sinCasos101: true });
  w.instalar();
  const r2 = w.correrM();
  assert.match(lineas(r2), /s\/d {2}no hay en la última revisión un caso abierto de los almacenes de PRB1/);
  assert.deepStrictEqual([w.buzon(), w.esperan(), r2.mal], [[], [], 0]);
});

test('M · dice MAL cuando la puerta está rota: sin auditoría, guardando lo que la página inventa, o saliendo como «original»', () => {
  const rota = (romper) => { const w = conMando(clon()); w.instalar(); romper(w); return w.correrM(); };
  let r = rota((w) => { const real = w.c._auditar_; w.c._auditar_ = (u, a, d) => (a === 'mando_accion' ? 0 : real(u, a, d)); });
  assert.match(lineas(r), /MAL {2}su fila en WMS_Auditoria/);
  r = rota((w) => { const real = w.c._mandoAccionValidar_; w.c._mandoAccionValidar_ = (d) => { const v = real(d); if (v.datos) v.datos = d.datos; return v; }; });
  assert.match(lineas(r), /MAL {2}y solo el dato que lleva un recuento/);
  r = rota((w) => { w.c._mandoOrigen_ = () => 'original'; });
  assert.match(lineas(r), /MAL {2}el archivo es de la capa de prueba/);
  r = rota((w) => { w.c._mandoAccionValidar_ = (d) => ({ caso: String(d.caso || ''), accion: String(d.accion || ''), datos: d.datos || {} }); });
  assert.match(lineas(r), /MAL {2}una acción que no existe no entra/);
  assert.match(lineas(r), /MAL {2}devolver con plazo nuevo sin motivo no entra/);
  assert.match(lineas(r), /MAL {2}nada de lo rechazado dejó fila en el buzón/);
  // La puerta de la 147, que no conoce las acciones de la escalera: la M de la 148 lo dice.
  r = rota((w) => { delete w.c.MANDO_ACCIONES.tomar; delete w.c.MANDO_ACCIONES.devolver_plazo; });
  assert.match(lineas(r), /MAL {2}devolver con plazo nuevo sin motivo no entra/);
  assert.match(lineas(r), /MAL {2}«tomarlo» un caso que no está en la última revisión no entra/);
  assert.match(lineas(r), /MAL {2}PRB1 devuelve con plazo nuevo el mismo caso y la puerta dice «Recibido» → No conozco esa acción\./);
  assert.match(lineas(r), /OK {3}PRB1 pide un recuento a PRB2/, 'el recuento sigue entrando');
});
