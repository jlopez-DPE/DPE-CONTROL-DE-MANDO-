/**
 * Banco del «🔎 Expediente de producto» (WMS - CLON/Controller_Expediente.js), EN VIVO.
 *
 * Corre el controlador de verdad en Node (con gas_falso.js) contra:
 *   - el SIC de verdad, por el puente de solo lectura (puente_sic.py): el mismo SQL que manda el WMS;
 *   - las hojas de conteos del WMS de la instantánea más reciente (la carpeta WMS_INSTANTANEAS del .env), cargadas en
 *     hojas de mentira. Solo las de conteos y recepciones: las de usuarios no se cargan.
 *
 * Los bancos que se hicieron en septiembre (banco_expediente.js, grabar_expediente.js, ref_expediente.py) ya no están en
 * el proyecto; este los reemplaza para lo que se cambió el 13/11/2026: cuándo apareció la diferencia, lo que se movió en
 * esa ventana, la doble facturación del producto, los antecedentes y el ajuste que no llegó al SIC.
 *
 *   node pruebas_wms/banco_expediente.js [artículo] [almacén] [--cache] [--json salida.json] [--caso bandeja2d]
 *
 * Por la salida van cuentas, códigos y documentos; no van nombres de clientes ni de usuarios.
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
const libres = args.filter((a, i) => !a.startsWith('--') && !(i > 0 && args[i - 1].startsWith('--') && args[i - 1] !== '--cache'));
const ARTICULO = libres[0] || '1235';
const ALMACEN = libres[1] || '101';
const CACHE = args.includes('--cache') ? path.join(os.tmpdir(), 'banco_expediente_cache') : null;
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
  const r = spawnSync(PYTHON, [PUENTE].concat(argumentos), { input: entrada || '', encoding: 'utf8', maxBuffer: 512 * 1024 * 1024, timeout: FRENO_MS });
  cortadoPorElFreno(r);
  if (r.error) throw r.error;
  let o;
  try { o = JSON.parse(r.stdout); } catch (e) { throw new Error('el puente no respondió JSON: ' + String(r.stderr || r.stdout).substring(0, 600)); }
  if (o.error) throw new Error(o.error);
  return o;
}
const bases = puente(['--bases']);
const consultas = [];
function sql(q) {
  if (/--|;\s*\S/.test(q)) throw new Error('el SQL trae comentario de línea o dos sentencias: el WMS no lo admite');
  const llave = CACHE ? path.join(CACHE, crypto.createHash('sha1').update(q).digest('hex') + '.json') : null;
  let o;
  if (llave && fs.existsSync(llave)) o = JSON.parse(fs.readFileSync(llave, 'utf8'));
  else { o = puente([], q); if (llave) fs.writeFileSync(llave, JSON.stringify(o)); }
  consultas.push({ s: o.s, filas: o.filas.length, sql: q });
  return o.filas;
}

// ── El WMS: la instantánea más reciente ──
function leerEnv(clave) {
  const env = fs.readFileSync(path.join(RAIZ, '.env'), 'utf8');
  const m = new RegExp('^' + clave + '=(.*)$', 'm').exec(env);
  return m ? m[1].trim().replace(/^"|"$/g, '') : '';
}
const carpeta = leerEnv('WMS_INSTANTANEAS');
const archivos = fs.readdirSync(carpeta).filter((a) => /^wms_instantanea_.*\.json(\.gz)?$/.test(a)).sort().reverse();
let inst = null, archivoInst = '';
for (const a of archivos) {
  try {
    const crudo = fs.readFileSync(path.join(carpeta, a));
    inst = JSON.parse((a.endsWith('.gz') ? zlib.gunzipSync(crudo) : crudo).toString('utf8'));
    archivoInst = a;
    break;
  } catch (e) { /* la que se está bajando: la anterior */ }
}
if (!inst) throw new Error('no hay instantánea del WMS legible en la carpeta de WMS_INSTANTANEAS');
const HOJAS = ['WMS_Conteos_Header', 'WMS_Conteos_Detalle', 'WMS_Logistica_Historial', 'WMS_Maestro_Productos'];

function entorno() {
  const gas = crearGas({ archivos: ['Config.js', 'Controller_Inventario.js', 'Controller_AuditoriaRecepciones.js', 'Controller_Saldos.js', 'Controller_Expediente.js'] });
  HOJAS.forEach((n) => {
    const h = inst.hojas[n];
    // Un código con ceros adelante es texto en Sheets: la hoja de mentira lo volvería número y le quitaría los ceros.
    if (h) gas.hoja(n, [h.columnas].concat(h.filas.map((f) => f.map((v) => (v === null || v === undefined ? '' : typeof v === 'string' && /^0\d+$/.test(v) ? "'" + v : v)))));
  });
  gas.hoja('WMS_Cruces_Frecuentes', [['ID', 'Codigo_A', 'Codigo_B', 'Motivo', 'Nota', 'Activo', 'Registrado_Por', 'Fecha_Registro']]);
  gas.hoja('WMS_Expediente_Acciones', [['ID', 'Fecha', 'Articulo']]);
  // El servicio del SIC no se usa (ejecutarConsultaSQL_ va al puente), pero Config.js pide que esté configurado.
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

const gas = entorno();
const t0 = Date.now();
const res = gas.ctx.getReporteExpediente_({ articuloId: ARTICULO, sucursal: ALMACEN, fechaInicio: '', fechaFin: '' });
const seg = (Date.now() - t0) / 1000;
console.log('== Expediente · ' + ARTICULO + ' · almacén ' + ALMACEN + ' · instantánea ' + archivoInst + ' (generada ' + inst.generado + ')');
console.log('   ' + consultas.length + ' consultas · ' + consultas.reduce((s, c) => s + c.s, 0).toFixed(1) + ' s de SQL · ' + seg.toFixed(0) + ' s con el puente');
console.log('   avisos: ' + (res.avisos || []).length);
(res.avisos || []).forEach((a) => console.log('     · ' + String(a).substring(0, 220)));
console.log('   tarjetas: ' + JSON.stringify(Object.keys(res.kpis || {}).filter((k) => !/RD\$/.test(k)).reduce((o, k) => (o[k] = res.kpis[k], o), {})));
console.log('   diferencia: ' + res.diferencia + ' · de: ' + res.origen_diferencia);
if (res.narrativa) console.log('   narrativa: ' + String(res.narrativa.texto || res.narrativa.frase || '').substring(0, 300));
const inv = res.investigacion;
if (inv) {
  console.log('\n== La investigación');
  console.log('   respuesta: ' + JSON.stringify(inv.respuesta));
  console.log('   conteos en la línea: ' + (inv.linea || []).length + ' · ventana: ' + JSON.stringify(inv.ventana));
  (inv.movimientos || []).forEach((m) => console.log('   movimiento: ' + [m.dia, m.tipo, m.doc, m.cantidad, m.veredicto, m.porque].join(' · ')));
  (inv.descartado || []).forEach((d) => console.log('   descartado: ' + d.titulo + ' · ' + d.texto));
  (inv.doble_facturacion || []).forEach((d) => console.log('   doble facturación: ' + JSON.stringify(d)));
  (inv.antecedentes || []).forEach((d) => console.log('   antecedente: ' + d));
  (inv.acciones || []).forEach((d) => console.log('   corresponde: ' + JSON.stringify(d)));
}

// ── Lo que no depende del caso ──
comprobar('el expediente sale sin errores', !!res && !!res.kpis);
comprobar('ninguna consulta pasa de 30 s', consultas.every((c) => c.s < 30), 'la más lenta: ' + Math.max.apply(null, consultas.map((c) => c.s)).toFixed(1) + ' s');
comprobar('trae la investigación nueva', !!inv);
if (inv) {
  const texto = JSON.stringify(inv);
  comprobar('la investigación no lleva montos', !/RD\$|\d{1,3}(,\d{3})+\.\d{2}\b/.test(texto.replace(/«[^»]*»/g, '')));
  comprobar('la respuesta tiene frase, estado y diferencia', !!inv.respuesta && typeof inv.respuesta.frase === 'string' && /^(confirmada|probable|sin explicar|sin diferencia)$/.test(inv.respuesta.estado));
  comprobar('la línea va en orden de hora', (inv.linea || []).every((c, i, a) => i === 0 || a[i - 1].momento <= c.momento));
  comprobar('cada movimiento de la ventana tiene veredicto', (inv.movimientos || []).every((m) => /^(Probable|Descartado|Revisar)$/.test(m.veredicto) && m.porque));
}

// ── El caso de la bandeja 2D del 101 (13/11/2026): lo que tiene que decir ──
if (ARTICULO === '1235' && ALMACEN === '101' && inv) {
  comprobar('bandeja 2D: sobra 1 fardo', Math.abs(res.diferencia - 1) < 1e-9, String(res.diferencia));
  comprobar('bandeja 2D: la ventana va del 22/10 al 29/10', inv.ventana && inv.ventana.desde && inv.ventana.desde.dia === '2026-10-22' && inv.ventana.hasta && inv.ventana.hasta.dia === '2026-10-29',
    JSON.stringify(inv.ventana));
  const rec = (inv.movimientos || []).find((m) => /10104853/.test(m.doc));
  comprobar('bandeja 2D: la recepción 10104853 es la probable', !!rec && rec.veredicto === 'Probable', JSON.stringify(rec));
  comprobar('bandeja 2D: la compra del 22/10 queda descartada', (inv.movimientos || []).some((m) => /10104843/.test(m.doc) && m.veredicto === 'Descartado'));
  comprobar('bandeja 2D: la doble facturación del 04/11 se ve, corregida y fuera de la ventana',
    (inv.doble_facturacion || []).some((d) => /101010039432/.test(JSON.stringify(d)) && d.corregida && d.fuera_de_ventana));
  // 30/11/2026: este caso es real y cambia con los días. El 13/11 el ajuste del recuento del 12/11 no había llegado al SIC
  // y el Expediente lo decía entre sus acciones; después alguien lo hizo en el SIC. Lo que se comprueba es que el
  // Expediente diga lo que dice el SIC: o la tarjeta «En el SIC» dice «ajustado», o la acción de que no llegó está.
  const enElSic = String((res.kpis || {})['En el SIC'] || ''), avisaQueNoLlego = (inv.acciones || []).some((a) => /RCT-20261112-1508-417/.test(a.texto));
  comprobar('bandeja 2D: el ajuste del 12/11, como está hoy en el SIC (' + (enElSic || 'sin dato') + ')',
    enElSic === 'ajustado' ? !avisaQueNoLlego : avisaQueNoLlego, JSON.stringify({ enElSic: enElSic, avisaQueNoLlego: avisaQueNoLlego }));
  comprobar('bandeja 2D: los antecedentes nombran las recepciones con de más', (inv.antecedentes || []).some((a) => /recepci/i.test(a)));
}

const salida = opcion('--json');
if (salida) { fs.writeFileSync(salida, JSON.stringify(res)); console.log('\n   resultado completo en ' + salida + ' (lleva nombres: no se comparte)'); }
console.log('   la consulta más lenta al SIC: ' + Math.max(0, ...consultas.map((c) => Number(c.s) || 0)).toFixed(1) + ' s de ' + consultas.length +
  ' consultas (el freno corta a los ' + Math.round(FRENO_MS / 1000) + ' s)');
console.log('\n' + (fallas ? 'FALLARON ' + fallas + ' de ' + comprobaciones : 'banco_expediente: ' + comprobaciones + ' comprobaciones, todas bien'));
process.exit(fallas ? 1 : 0);
