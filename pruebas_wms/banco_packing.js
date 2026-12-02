/**
 * Banco del reporte «Auditoría Packing List» (getReportePackingList en WMS - CLON/Controller_Reportes.js, con las capas de
 * sobreventa y de carga de Controller_Sobreventa.js), EN VIVO.
 *
 * Corre el código de verdad en Node (con gas_falso.js) contra:
 *   - el SIC de verdad, por el puente de solo lectura (puente_sic.py): el mismo SQL que manda el WMS;
 *   - las hojas de conteos del WMS de la instantánea más reciente (la carpeta WMS_INSTANTANEAS del .env), cargadas en hojas
 *     de mentira. Solo las de conteos: la de usuarios no se carga.
 *
 * Comprueba lo que no depende de los datos del día: que cada fila traiga las columnas nuevas con valores del vocabulario, que
 * las tarjetas cuadren con las filas, que «no cargó» sea exactamente lo que el reporte ya llamaba DESCARTADO, que los días
 * hábiles se cuenten bien, que _stripMoney no se lleve ninguna columna nueva y que el conteo salga igual cuando las celdas de
 * fecha llegan como Date (la hoja viva) que cuando llegan como texto (la instantánea).
 *
 *   node pruebas_wms/banco_packing.js [desde] [hasta] [--sucursal 203] [--cache] [--json salida.json] [--antes anterior.json]
 *
 * --antes compara las columnas de siempre con un resultado guardado antes del cambio: tienen que ser las mismas.
 * Por la salida van cuentas y códigos; no van nombres de choferes ni de clientes. No va en la regresión (lee el SIC).
 */
'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const zlib = require('zlib');
const crypto = require('crypto');
const { spawnSync } = require('child_process');
const { crearGas } = require('./gas_falso');

const RAIZ = path.resolve(__dirname, '..');
const PYTHON = path.join(RAIZ, 'cierre_semanal', '.venv', 'Scripts', 'python.exe');
const PUENTE = path.join(__dirname, 'puente_sic.py');
const args = process.argv.slice(2);
const opcion = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
const fechas = args.filter((a) => /^\d{4}-\d{2}-\d{2}$/.test(a));
const DESDE = fechas[0] || '2026-10-19';
const HASTA = fechas[1] || '2026-11-15';
const CACHE = args.includes('--cache') ? path.join(os.tmpdir(), 'banco_packing_cache') : null;
if (CACHE) fs.mkdirSync(CACHE, { recursive: true });

// ── El SIC ──
// El freno (dirección, 02/12/2026): «si una consulta tarda más de lo normal, se corta, y la subida lleva esa salvedad».
// Una consulta que pasa de FRENO_MS se corta (se mata el puente, y con él la consulta) y el banco termina con el código 4.
const FRENO_MS = Number(process.env.SIC_FRENO_MS) || 20000;      // medido el 02/12/2026: la consulta más lenta de este banco tarda 2 s
function cortadoPorElFreno(r) {
  if (!r.error || r.error.code !== 'ETIMEDOUT') return;
  console.log('CORTADO POR EL FRENO: una consulta al SIC pasó de ' + Math.round(FRENO_MS / 1000) + ' s (lo normal: menos de 3 s). El banco no siguió.');
  process.exit(4);
}
function puente(argumentos, entrada) {
  const r = spawnSync(PYTHON, [PUENTE].concat(argumentos), { input: entrada || '', encoding: 'utf8', maxBuffer: 1024 * 1024 * 1024, timeout: FRENO_MS });
  cortadoPorElFreno(r);
  if (r.error) throw r.error;
  let o;
  try { o = JSON.parse(r.stdout); } catch (e) { throw new Error('el puente no respondió JSON: ' + String(r.stderr || r.stdout).substring(0, 600)); }
  if (o.error) throw new Error(o.error);
  return o;
}
const bases = puente(['--bases']);
const consultas = [];
const memoria = {};
function sql(q) {
  const h = crypto.createHash('sha1').update(q).digest('hex');
  if (memoria[h]) return memoria[h];                       // la segunda pasada (celdas Date) no vuelve a consultar
  const llave = CACHE ? path.join(CACHE, h + '.json') : null;
  let o;
  if (llave && fs.existsSync(llave)) o = JSON.parse(fs.readFileSync(llave, 'utf8'));
  else { o = puente([], q); if (llave) fs.writeFileSync(llave, JSON.stringify(o)); }
  consultas.push({ s: o.s, filas: o.filas.length, sql: q });
  memoria[h] = o.filas;
  return o.filas;
}

// ── El WMS: los conteos de la instantánea más reciente ──
function leerEnv(clave) {
  const env = fs.readFileSync(path.join(RAIZ, '.env'), 'utf8');
  const m = new RegExp('^' + clave + '=(.*)$', 'm').exec(env);
  return m ? m[1].trim().replace(/^"|"$/g, '') : '';
}
const carpeta = leerEnv('WMS_INSTANTANEAS');
let inst = null, archivoInst = '';
for (const a of fs.readdirSync(carpeta).filter((x) => /^wms_instantanea_.*\.json(\.gz)?$/.test(x)).sort().reverse()) {
  try {
    const crudo = fs.readFileSync(path.join(carpeta, a));
    inst = JSON.parse((a.endsWith('.gz') ? zlib.gunzipSync(crudo) : crudo).toString('utf8'));
    archivoInst = a;
    break;
  } catch (e) { /* la que se está bajando: la anterior */ }
}
if (!inst) throw new Error('no hay instantánea del WMS legible en la carpeta de WMS_INSTANTANEAS');

// Un texto de fecha de la instantánea, como lo devolvería la hoja viva: un Date en la hora de Santo Domingo.
function comoDate(v) {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?/.exec(String(v || ''));
  if (!m) return v;
  return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +(m[4] || 0) + 4, +(m[5] || 0), +(m[6] || 0)));
}

function entorno(conDate) {
  const gas = crearGas({ archivos: ['Config.js', 'Controller_Inventario.js', 'Controller_Reportes.js', 'Controller_Sobreventa.js', 'Controller_ConteosCierre.js'] });
  ['WMS_Conteos_Header', 'WMS_Conteos_Detalle'].forEach((n) => {
    const h = inst.hojas[n];
    if (!h) return;
    const esCab = n === 'WMS_Conteos_Header';
    // Un código con ceros adelante es texto en Sheets: la hoja de mentira lo volvería número y le quitaría los ceros.
    gas.hoja(n, [h.columnas].concat(h.filas.map((f) => f.map((v, i) => {
      if (v === null || v === undefined) return '';
      if (conDate && esCab && (i === 1 || i === 8)) return comoDate(v);
      return typeof v === 'string' && /^0\d+$/.test(v) ? "'" + v : v;
    }))));
  });
  gas.props.set('WS_URL_DPE', 'http://sic-por-el-puente');
  gas.props.set('WS_URL_SIC', 'http://sic-por-el-puente');
  gas.props.set('DB_NAME_DPE', bases.dpe);
  gas.props.set('DB_NAME_SIC', bases.opt);
  gas.sql = (q) => sql(q);
  return gas;
}

let fallas = 0, comprobaciones = 0;
function comprobar(nombre, ok, detalle) {
  comprobaciones += 1;
  if (!ok) { fallas += 1; console.log('  FALLA · ' + nombre + (detalle ? ' · ' + detalle : '')); }
}
const cuenta = (filas, clave) => filas.reduce((o, r) => { const v = r[clave] === '' ? '(vacío)' : r[clave]; o[v] = (o[v] || 0) + 1; return o; }, {});

const filtros = { fechaInicio: DESDE, fechaFin: HASTA, sucursal: opcion('--sucursal') || '' };
const gas = entorno(false);
const t0 = Date.now();
const res = gas.ctx.getReportePackingList_(filtros);
const seg = (Date.now() - t0) / 1000;
const data = res.data;

console.log('== Auditoría Packing List · ' + DESDE + ' a ' + HASTA + (filtros.sucursal ? ' · sucursal ' + filtros.sucursal : '') +
  ' · instantánea ' + archivoInst + ' (generada ' + inst.generado + ', libro «' + inst.libro + '»)');
console.log('   ' + data.length + ' filas · ' + consultas.length + ' consultas · ' + consultas.reduce((s, c) => s + c.s, 0).toFixed(1) + ' s de SQL · ' + seg.toFixed(0) + ' s con el puente');
consultas.forEach((c) => console.log('     ' + c.s.toFixed(2) + ' s · ' + String(c.filas).padStart(6) + ' filas · ' + ((c.sql.match(/FROM\s+\S+\.dbo\.(\w+)/) || [])[1] || '?') + ' · ' + c.sql.length + ' car.'));
console.log('   avisos: ' + (res.avisos || []).length);
(res.avisos || []).forEach((a) => console.log('     · ' + String(a).substring(0, 220)));
console.log('   tarjetas: ' + JSON.stringify(res.kpis));

const unicas = data.filter((r) => !r.REPETIDA);
const juzgadas = unicas.filter((r) => /^(COMPLETA|NO CARGO|A MEDIAS)$/.test(r.CARGA));
const quedaron = unicas.filter((r) => r.CARGA === 'NO CARGO' || r.CARGA === 'A MEDIAS');
console.log('\n== Líneas');
console.log('   por carga: ' + JSON.stringify(cuenta(unicas, 'CARGA')) + ' · repetidas: ' + (data.length - unicas.length));
console.log('   no cargó, por existencia: ' + JSON.stringify(cuenta(unicas.filter((r) => r.CARGA === 'NO CARGO'), 'EXIST')));
console.log('   a medias, por existencia: ' + JSON.stringify(cuenta(unicas.filter((r) => r.CARGA === 'A MEDIAS'), 'EXIST')));
console.log('   por almacén: ' + JSON.stringify(cuenta(juzgadas, 'ALM')) + ' · no cargó por almacén: ' + JSON.stringify(cuenta(unicas.filter((r) => r.CARGA === 'NO CARGO'), 'ALM')));
const productos = {};
quedaron.forEach((r) => { const k = r.MASTER + '|' + r.ALM; (productos[k] = productos[k] || { estado: r.CONTADO, packings: {}, distinto: r.MASTER !== r.CODIGO }).packings[r.PACKING] = 1; });
const lp = Object.values(productos);
console.log('\n== Productos que se quedaron (master × almacén): ' + lp.length + ' · en 2 o más packing: ' + lp.filter((p) => Object.keys(p.packings).length >= 2).length +
  ' · con master distinto del código del pedido: ' + lp.filter((p) => p.distinto).length);
console.log('   conteo: ' + JSON.stringify(lp.reduce((o, p) => { o[p.estado] = (o[p.estado] || 0) + 1; return o; }, {})));
const pedidos = {};
juzgadas.forEach((r) => { if (r.PLAZO) pedidos[r.PEDIDO] = r; });
const lped = Object.values(pedidos);
console.log('\n== Pedidos: ' + lped.length + ' · plazo: ' + JSON.stringify(cuenta(lped, 'PLAZO')) + ' · con más de 3 días hábiles: ' +
  lped.filter((r) => r.PLAZO === 'TARDE' && r.DIAS_HAB > 3).length);
const choferes = {};
juzgadas.forEach((r) => { (choferes[r.CHOFER] = choferes[r.CHOFER] || {})[r.PACKING] = 1; });
console.log('== Choferes: ' + Object.keys(choferes).length + ' · packing cerrados: ' + Object.keys(cuenta(juzgadas, 'PACKING')).length);

// ── Lo que no depende de los datos del día ──
const VIEJAS = ['CHOFER', 'VEHICULO', 'FECHA', 'PACKING', 'PEDIDO', 'FACTURA', 'DIAS', 'ESTADO', 'CODIGO', 'DESC', 'PED', 'CNF', 'FAC', 'AUDIT', 'CALIDAD'];
const NUEVAS = ['ALM', 'ESTADO_RUTA', 'F_PEDIDO', 'F_FACTURA', 'REPETIDA', 'CARGA', 'EXIST', 'DIAS_HAB', 'PLAZO', 'MASTER', 'MASTER_NOMBRE', 'UMB', 'CONTADO', 'CONTEO',
  'CONTEO_FECHA', 'CONTEO_DIF'];
comprobar('el reporte trae filas', data.length > 0);
comprobar('ninguna consulta pasa de 30 s', consultas.every((c) => c.s < 30), 'la más lenta: ' + Math.max.apply(null, consultas.map((c) => c.s)).toFixed(1) + ' s');
comprobar('ninguna consulta trae comentario de línea ni dos sentencias', consultas.every((c) => !/--|;\s*\S/.test(c.sql.replace(/^;WITH/, 'WITH'))));
comprobar('la consulta principal va sin CTE', !/\bWITH\s+\w+\s+AS\s*\(/i.test(consultas[0].sql));
comprobar('la consulta de dependientes va sin CTE', consultas.filter((c) => /TinvArticulosDependientes WITH \(NOLOCK\) WHERE MasterID IN/.test(c.sql)).every((c) => !/\bWITH\s+\w+\s+AS\s*\(/i.test(c.sql)));
comprobar('cada fila conserva las columnas de siempre', data.every((r) => VIEJAS.every((k) => k in r)));
comprobar('cada fila trae las columnas nuevas', data.every((r) => NUEVAS.every((k) => k in r)), NUEVAS.filter((k) => !(k in data[0])).join(','));
comprobar('la capa de sobreventa sigue puesta', data.every((r) => 'SOBREVENTA' in r && 'DISP' in r));
comprobar('CARGA usa su vocabulario', data.every((r) => /^(COMPLETA|NO CARGO|A MEDIAS|ABIERTO|ANULADA)$/.test(r.CARGA)), JSON.stringify(cuenta(data, 'CARGA')));
comprobar('solo se juzga el packing cerrado', data.every((r) => (r.ESTADO_RUTA === 'Completado') === /^(COMPLETA|NO CARGO|A MEDIAS)$/.test(r.CARGA)));
const cargado = (r) => Math.max(r.CNF, r.FAC);
comprobar('«no cargó» es cargar cero de algo pedido', unicas.filter((r) => r.CARGA === 'NO CARGO').every((r) => r.PED > 0 && cargado(r) <= 0.0005));
comprobar('«a medias» es cargar algo y menos de lo pedido', unicas.filter((r) => r.CARGA === 'A MEDIAS').every((r) => cargado(r) > 0.0005 && cargado(r) < r.PED - 0.0005));
comprobar('«completa» es cargar todo', unicas.filter((r) => r.CARGA === 'COMPLETA').every((r) => r.PED <= 0.0005 || cargado(r) >= r.PED - 0.0005));
comprobar('«no cargó» es lo que el reporte ya llamaba DESCARTADO', unicas.every((r) => (r.CARGA === 'NO CARGO') === (r.ESTADO === 'DESCARTADO' && r.PED > 0)),
  String(unicas.filter((r) => (r.CARGA === 'NO CARGO') !== (r.ESTADO === 'DESCARTADO' && r.PED > 0)).length));
comprobar('la existencia solo se dice de lo que se quedó', data.every((r) => (r.EXIST !== '') === (r.CARGA === 'NO CARGO' || r.CARGA === 'A MEDIAS')));
comprobar('EXIST usa su vocabulario', quedaron.every((r) => /^(HABIA|NO ALCANZABA|SIN EXISTENCIA|SIN DATO)$/.test(r.EXIST)));
comprobar('«había» es que alcanzaba para lo pedido', quedaron.filter((r) => r.EXIST === 'HABIA').every((r) => r.DISP >= r.PED - 0.0005));
comprobar('«no alcanzaba» es que había menos de lo pedido', quedaron.filter((r) => r.EXIST === 'NO ALCANZABA').every((r) => r.DISP > 0.0005 && r.DISP < r.PED - 0.0005));
comprobar('lo que se quedó trae su master y su nombre', quedaron.every((r) => r.MASTER && r.MASTER_NOMBRE));
comprobar('CONTADO usa su vocabulario', quedaron.every((r) => /^(SIN CONTAR|EN CONTEO|CUADRO|DIFERENCIA)$/.test(r.CONTADO)), JSON.stringify(cuenta(quedaron, 'CONTADO')));
comprobar('lo contado trae su conteo y su fecha', quedaron.filter((r) => r.CONTADO !== 'SIN CONTAR').every((r) => r.CONTEO && /^\d{4}-\d{2}-\d{2}$/.test(r.CONTEO_FECHA)));
comprobar('una diferencia es de una unidad o más', quedaron.filter((r) => r.CONTADO === 'DIFERENCIA').every((r) => typeof r.CONTEO_DIF === 'number'));
comprobar('el conteo que cuenta es posterior al primer packing en que se quedó', Object.keys(productos).every((k) => {
  const filas = quedaron.filter((r) => r.MASTER + '|' + r.ALM === k);
  const primera = filas.map((r) => r.FECHA).sort()[0];
  return filas.every((r) => !/^(CUADRO|DIFERENCIA)$/.test(r.CONTADO) || r.CONTEO_FECHA >= primera);
}));
comprobar('las filas de un mismo producto dicen lo mismo del conteo', Object.keys(productos).every((k) =>
  Object.keys(cuenta(quedaron.filter((r) => r.MASTER + '|' + r.ALM === k), 'CONTADO')).length === 1));
comprobar('el plazo usa su vocabulario', data.every((r) => /^(|A TIEMPO|TARDE|SIN FACTURA)$/.test(r.PLAZO)));
comprobar('a tiempo es 2 días hábiles o menos', data.every((r) => r.PLAZO !== 'A TIEMPO' || (typeof r.DIAS_HAB === 'number' && r.DIAS_HAB <= 2)));
comprobar('tarde es más de 2 días hábiles', data.every((r) => r.PLAZO !== 'TARDE' || r.DIAS_HAB > 2));
comprobar('sin factura es un pedido sin factura', data.every((r) => r.PLAZO !== 'SIN FACTURA' || r.FACTURA === '-'));
comprobar('los días hábiles nunca pasan de los de calendario', data.every((r) => r.PLAZO === 'SIN FACTURA' || r.DIAS_HAB === '' || r.DIAS_HAB <= Math.max(0, Number(r.DIAS))));

// Las tarjetas contra las filas.
const k = res.kpis;
const nada = unicas.filter((r) => r.CARGA === 'NO CARGO').length, medias = unicas.filter((r) => r.CARGA === 'A MEDIAS').length;
comprobar('tarjeta: líneas no cargadas', k['Líneas no cargadas'] === nada, k['Líneas no cargadas'] + ' y ' + nada);
comprobar('tarjeta: cargadas a medias', k['Cargadas a medias'] === medias);
comprobar('tarjeta: % no cargado', Math.abs(k['% No cargado'] - Math.round(1000 * nada / juzgadas.length) / 10) < 1e-9, String(k['% No cargado']));
const pks = {};
juzgadas.forEach((r) => { pks[r.PACKING] = pks[r.PACKING] || (r.CARGA !== 'COMPLETA'); if (r.CARGA !== 'COMPLETA') pks[r.PACKING] = true; });
comprobar('tarjeta: packing completos', k['Packing completos'] === Object.values(pks).filter((x) => !x).length + ' de ' + Object.keys(pks).length, k['Packing completos']);
const conFactura = lped.filter((r) => r.PLAZO === 'A TIEMPO' || r.PLAZO === 'TARDE');
comprobar('tarjeta: facturado a tiempo', k['Facturado a tiempo'] === conFactura.filter((r) => r.PLAZO === 'A TIEMPO').length + ' de ' + conFactura.length, k['Facturado a tiempo']);
comprobar('las tarjetas de siempre siguen', ['En Ruta', 'Alertas Audit', 'Descartados'].every((x) => x in k));

// Los días hábiles: fin de semana y el feriado del 09/11/2026.
const H = gas.ctx._cargaHabiles_;
comprobar('días hábiles: el mismo día es 0', H('2026-11-12', '2026-11-12') === 0);
comprobar('días hábiles: de un día al siguiente es 1', H('2026-11-11', '2026-11-12') === 1);
comprobar('días hábiles: de viernes a lunes es 1', H('2026-11-13', '2026-11-16') === 1);
comprobar('días hábiles: el lunes 09/11 feriado no cuenta', H('2026-11-06', '2026-11-10') === 1, String(H('2026-11-06', '2026-11-10')));
comprobar('días hábiles: de sábado a lunes es 1', H('2026-11-14', '2026-11-16') === 1);
comprobar('días hábiles: una semana entera son 5', H('2026-11-16', '2026-11-23') === 5);
comprobar('días hábiles: sin fecha es 0', H('', '2026-11-23') === 0 && H('2026-11-23', '2026-11-16') === 0);

// _stripMoney (el de verdad) no se lleva ninguna columna nueva ni ninguna tarjeta nueva.
const copia = JSON.parse(JSON.stringify(res));
gas.ctx._stripMoney_(copia);
comprobar('_stripMoney deja todas las columnas', copia.data.every((r, i) => Object.keys(r).length === Object.keys(data[i]).length));
comprobar('_stripMoney deja las tarjetas nuevas', ['% No cargado', 'Líneas no cargadas', 'Cargadas a medias', 'Packing completos', 'Facturado a tiempo'].every((x) => copia.kpis[x] === k[x]));

// La hoja viva devuelve Date; la instantánea, texto: el conteo tiene que salir igual.
const gas2 = entorno(true);
const res2 = gas2.ctx.getReportePackingList_(filtros);
const firma = (r) => [r.PACKING, r.PEDIDO, r.CODIGO, r.CARGA, r.CONTADO, r.CONTEO, r.CONTEO_FECHA, r.CONTEO_DIF].join('|');
comprobar('con celdas Date sale el mismo conteo que con texto', res2.data.length === data.length && res2.data.every((r, i) => firma(r) === firma(data[i])),
  String(res2.data.filter((r, i) => firma(r) !== firma(data[i])).length) + ' filas distintas');

// Sin los módulos de apoyo el reporte sale igual, con «SIN DATO» y su aviso.
const gas3 = crearGas({ archivos: ['Config.js', 'Controller_Inventario.js', 'Controller_Reportes.js', 'Controller_Sobreventa.js'] });
gas3.props.set('WS_URL_DPE', 'x'); gas3.props.set('WS_URL_SIC', 'x'); gas3.props.set('DB_NAME_DPE', bases.dpe); gas3.props.set('DB_NAME_SIC', bases.opt);
gas3.sql = (q) => sql(q);
const res3 = gas3.ctx.getReportePackingList_(filtros);
comprobar('sin el lector de conteos el reporte sale igual', res3.data.length === data.length && res3.data.every((r, i) => r.CARGA === data[i].CARGA && r.EXIST === data[i].EXIST));
comprobar('sin el lector de conteos la columna dice SIN DATO y avisa', res3.data.filter((r) => r.CARGA === 'NO CARGO').every((r) => r.CONTADO === 'SIN DATO') &&
  (res3.avisos || []).some((a) => /lector de conteos/.test(a)));

// Contra el resultado de antes del cambio: las columnas de siempre, idénticas.
const antes = opcion('--antes');
if (antes) {
  const viejo = JSON.parse(fs.readFileSync(antes, 'utf8')).data;
  const llave = (r) => VIEJAS.concat(['SOBREVENTA', 'DISP', 'DIF', 'EXIST_GEN']).map((c) => String(r[c])).join('|');
  const a = viejo.map(llave).sort(), b = data.map(llave).sort();
  comprobar('las columnas de siempre son idénticas a las de antes del cambio', a.length === b.length && a.every((x, i) => x === b[i]),
    a.length + ' filas antes y ' + b.length + ' ahora');
}

const salida = opcion('--json');
if (salida) { fs.writeFileSync(salida, JSON.stringify(res)); console.log('\n   resultado completo en ' + salida + ' (lleva nombres: no se comparte)'); }
console.log('   la consulta más lenta al SIC: ' + Math.max(0, ...consultas.map((c) => Number(c.s) || 0)).toFixed(1) + ' s de ' + consultas.length +
  ' consultas (el freno corta a los ' + Math.round(FRENO_MS / 1000) + ' s)');
console.log('\n' + (fallas ? 'FALLARON ' + fallas + ' de ' + comprobaciones : 'banco_packing: ' + comprobaciones + ' comprobaciones, todas bien'));
process.exit(fallas ? 1 : 0);
