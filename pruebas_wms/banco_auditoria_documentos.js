/**
 * Banco del reporte «Auditoría de documentos del SIC» (WMS - CLON/Controller_AuditoriaDocumentos.js).
 *
 * Corre el controlador tal cual, en Node, con un «ejecutarConsultaSQL_» que manda el mismo SQL al SIC de verdad por el
 * puente de solo lectura (puente_sic.py). Mide cada consulta y comprueba lo que no depende de los datos del día:
 * que ningún texto lleve montos ni nombres de usuario, que _stripMoney (el de verdad, de Controller_Reportes.js) quite el
 * dinero y el diccionario de personas, que las tarjetas cuadren con las filas y que no quede un marcador sin resolver.
 *
 * Es un banco EN VIVO: lee el SIC y necesita el .env del proyecto. No va en la regresión. Por la salida solo van cuentas.
 *
 *   node pruebas_wms/banco_auditoria_documentos.js [desde] [hasta] [--sucursal 203] [--cache] [--json salida.json]
 *
 * --cache guarda cada respuesta del SIC en la carpeta temporal y la reutiliza: sirve para repetir la lógica sin volver a
 * consultar. Sin él, siempre consulta.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const vm = require('vm');
const crypto = require('crypto');
const { spawnSync } = require('child_process');

const RAIZ = path.resolve(__dirname, '..');
const CLON = path.join(RAIZ, 'WMS - CLON');
const PYTHON = path.join(RAIZ, 'cierre_semanal', '.venv', 'Scripts', 'python.exe');
const PUENTE = path.join(__dirname, 'puente_sic.py');

const args = process.argv.slice(2);
const opcion = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
const fechas = args.filter((a) => /^\d{4}-\d{2}-\d{2}$/.test(a));
const hoy = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().substring(0, 10);
const DESDE = fechas[0] || '';
const HASTA = fechas[1] || '';
const CACHE = args.includes('--cache') ? path.join(os.tmpdir(), 'banco_adoc_cache') : null;
if (CACHE) fs.mkdirSync(CACHE, { recursive: true });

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
function ejecutarConsultaSQL_(sql) {
  if (/--|;\s*\S|\bWITH\s+\w+\s+AS\s*\(/i.test(sql)) throw new Error('el SQL trae comentario de línea, dos sentencias o un CTE: el WMS no lo admite');
  const llave = CACHE ? path.join(CACHE, crypto.createHash('sha1').update(sql).digest('hex') + '.json') : null;
  let o;
  if (llave && fs.existsSync(llave)) o = JSON.parse(fs.readFileSync(llave, 'utf8'));
  else { o = puente([], sql); if (llave) fs.writeFileSync(llave, JSON.stringify(o)); }
  consultas.push({ s: o.s, filas: o.filas.length, kb: Math.round(JSON.stringify(o.filas).length / 1024), sql: sql });
  return o.filas;
}

const contexto = vm.createContext({
  console,
  ejecutarConsultaSQL_,
  getDbConfig_: () => ({ dbDpe: bases.dpe, dbSic: bases.opt }),
  SCRIPT_TIMEZONE: 'America/Santo_Domingo',
  Utilities: { formatDate: () => hoy }
});
vm.runInContext(fs.readFileSync(path.join(CLON, 'Controller_AuditoriaDocumentos.js'), 'utf8'), contexto, { filename: 'Controller_AuditoriaDocumentos.js' });

// El _stripMoney de verdad, sacado de Controller_Reportes.js: lo que el WMS le hace al resultado de quien no ve moneda.
const reportes = fs.readFileSync(path.join(CLON, 'Controller_Reportes.js'), 'utf8');
const ini = reportes.indexOf('function _stripMoney_(res)');      // desde el 30/11/2026 es privada: termina en «_»
const cierre = ini < 0 ? null : /\r?\n\}\r?\n/.exec(reportes.substring(ini));
if (!cierre) throw new Error('no encontré _stripMoney en Controller_Reportes.js');
vm.runInContext(reportes.substring(ini, ini + cierre.index) + '\n}', contexto, { filename: '_stripMoney' });

let fallas = 0, comprobaciones = 0;
function comprobar(nombre, ok, detalle) {
  comprobaciones += 1;
  if (!ok) { fallas += 1; console.log('  FALLA · ' + nombre + (detalle ? ' · ' + detalle : '')); }
}

const filtros = { fechaInicio: DESDE, fechaFin: HASTA, sucursal: opcion('--sucursal') || '' };
const t0 = Date.now();
const res = contexto.getReporteAuditoriaDocumentos_(filtros);
const total = (Date.now() - t0) / 1000;

console.log('== Auditoría de documentos · ' + res.resumen.desde + ' a ' + res.resumen.hasta + ' · empresas ' + res.resumen.empresas.join('+') +
  (filtros.sucursal ? ' · sucursal ' + filtros.sucursal : ''));
console.log('   ' + res.data.length + ' casos · ' + consultas.length + ' consultas · ' + consultas.reduce((s, c) => s + c.s, 0).toFixed(1) + ' s de SQL · ' +
  consultas.reduce((s, c) => s + c.kb, 0) + ' KB de filas · ' + total.toFixed(0) + ' s con el puente');

console.log('\n== Las consultas más lentas');
consultas.slice().sort((a, b) => b.s - a.s).slice(0, 8).forEach((c) => {
  const que = (c.sql.match(/FROM\s+\S+\.dbo\.(\w+)/) || [])[1] || '?';
  console.log('   ' + c.s.toFixed(2) + ' s · ' + String(c.filas).padStart(6) + ' filas · ' + String(c.kb).padStart(5) + ' KB · ' + que + ' · ' + c.sql.length + ' car.');
});
comprobar('ninguna consulta pasa de 30 s', consultas.every((c) => c.s < 30), 'la más lenta: ' + Math.max.apply(null, consultas.map((c) => c.s)).toFixed(1) + ' s');
comprobar('ninguna respuesta pasa de 2 MB', consultas.every((c) => c.kb < 2048));

console.log('\n== Tarjetas');
Object.keys(res.kpis).forEach((k) => console.log('   ' + k + ': ' + (/RD\$/.test(k) ? '(monto)' : res.kpis[k])));

console.log('\n== Por alerta y estado');
const porAlerta = {};
const porEmpresa = {};
res.data.forEach((f) => {
  const e = porEmpresa[f['05_EMPRESA']] = porEmpresa[f['05_EMPRESA']] || {};
  const ke = f['02_ALERTA'] + ' ' + f['12_ESTADO'];
  e[ke] = (e[ke] || 0) + 1;
  const a = porAlerta[f['02_ALERTA']] = porAlerta[f['02_ALERTA']] || { n: 0, estados: {}, niveles: {} };
  a.n += 1;
  a.estados[f['12_ESTADO']] = (a.estados[f['12_ESTADO']] || 0) + 1;
  a.niveles[f['01_NIVEL']] = (a.niveles[f['01_NIVEL']] || 0) + 1;
});
Object.keys(porAlerta).sort().forEach((k) => {
  const a = porAlerta[k];
  console.log('   ' + k.padEnd(4) + String(a.n).padStart(4) + ' · ' + Object.keys(a.estados).sort().map((e) => e + ': ' + a.estados[e]).join(' · '));
  console.log('        ' + Object.keys(a.niveles).sort().map((e) => e + ': ' + a.niveles[e]).join(' · '));
});
Object.keys(porEmpresa).sort().forEach((e) => console.log('   ' + e + ' · ' + Object.keys(porEmpresa[e]).sort().map((k) => k + ': ' + porEmpresa[e][k]).join(' · ')));
console.log('   cancelados: ' + JSON.stringify(res.resumen.cancelados));
console.log('   fuera: ' + JSON.stringify(res.resumen.fuera));

// ── Lo que no depende de los datos ──────────────────────────────────────────
const TEXTOS = ['03_QUE_PASO', '07_CON_QUIEN', '08_DOCUMENTOS', '10_SEPARACION', '11_USUARIOS', '12_ESTADO', '13_LECTURA', '14_CONTENIDO', '15_DETALLE', '17_QUE_REVISAR', '18_CASO', '19_AJUSTES', '20_EFECTO'];
// Solo llegan tres niveles: los explicados (INFORMATIVO) y los menores (BAJO) no se devuelven; se cuentan en `fuera`.
const NIVELES = { 'CRÍTICO': 1, 'OBSERVACIÓN': 1, 'SIN EFECTO': 1, 'CORREGIDO': 1 };
const ORDEN = ['CRÍTICO', 'OBSERVACIÓN', 'SIN EFECTO', 'CORREGIDO'];
// Lo que hizo cada documento (13/11/2026): cobrado dos veces y la corrección que creó un efecto son críticos siempre.
const efectos = res.efectos || {};
const efectoDe = (f) => (efectos[f['18_CASO']] || {}).tipo || '';
const SIEMPRE = /^(cobrado|mala)$/;
const nombres = Object.keys(res.personas).map((k) => String(res.personas[k]).toUpperCase()).filter((n) => n.length >= 4);
let conMonto = 0, conNombre = 0, sinResolver = 0, nivelRaro = 0, sinDetalle = 0, columnas = 0;
res.data.forEach((f) => {
  const junto = TEXTOS.map((k) => String(f[k] === undefined ? '' : f[k])).join(' | ');
  if (/RD\$|\$\s?\d|\d{1,3}(,\d{3})+\.\d{2}\b/.test(junto)) conMonto += 1;
  // Solo donde van usuarios: el nombre de un cliente puede contener el usuario de alguien, y la observación entre «» es texto del SIC.
  const dondeVanUsuarios = ' ' + (String(f['11_USUARIOS'] || '') + ' | ' + String(f['13_LECTURA'] || '') + ' | ' + String(f['15_DETALLE'] || '').replace(/«[^»]*»/g, '')).toUpperCase() + ' ';
  if (nombres.some((n) => dondeVanUsuarios.split(/[^A-ZÁÉÍÓÚÑ0-9_.]+/).indexOf(n) >= 0)) conNombre += 1;
  if (/\{\{|\}\}|undefined|NaN|\[object/.test(junto)) sinResolver += 1;
  if (!NIVELES[f['01_NIVEL']]) nivelRaro += 1;
  if (!f['15_DETALLE'] || !f['13_LECTURA']) sinDetalle += 1;
  if (Object.keys(f).some((k) => !/^\d\d_[A-Z_]+$/.test(k))) columnas += 1;
});
comprobar('ningún texto lleva montos', conMonto === 0, conMonto + ' filas');
comprobar('ningún texto lleva nombres de usuario (solo u12)', conNombre === 0, conNombre + ' filas');
comprobar('no queda un marcador sin resolver', sinResolver === 0, sinResolver + ' filas');
comprobar('no llega ningún explicado ni menor: solo críticos, por revisar, sin efecto y corregidos', nivelRaro === 0, nivelRaro + ' filas');
comprobar('cada caso trae lectura y detalle', sinDetalle === 0, sinDetalle + ' filas');
comprobar('las columnas siguen el molde NN_NOMBRE', columnas === 0, columnas + ' filas');
const cuentas = res.resumen.cuentas || {};
comprobar('las tarjetas son tres', Object.keys(res.kpis).join(' | ') === 'Críticos | Por revisar | Cobrado o cargado de más RD$', Object.keys(res.kpis).join(' | '));
comprobar('críticos = filas CRÍTICO', res.kpis['Críticos'] === res.data.filter((f) => f['01_NIVEL'] === 'CRÍTICO').length);
comprobar('por revisar = filas OBSERVACIÓN', res.kpis['Por revisar'] === res.data.filter((f) => f['01_NIVEL'] === 'OBSERVACIÓN').length);
comprobar('corregidos = filas CORREGIDO', cuentas.corregidos === res.data.filter((f) => f['01_NIVEL'] === 'CORREGIDO').length);
// El cliente genérico: sus pedidos y facturas iguales solo son un caso si se hicieron casi a la vez.
const delGenerico = res.data.filter((f) => /^(D1|D3)$/.test(f['02_ALERTA']) && /GEN[EÉ]RIC/i.test(f['07_CON_QUIEN']));
comprobar('de un cliente genérico solo llegan duplicados hechos con un minuto o menos', delGenerico.every((f) => /^(\d+ s|1 min)$/.test(f['10_SEPARACION'])),
  delGenerico.filter((f) => !/^(\d+ s|1 min)$/.test(f['10_SEPARACION'])).length + ' filas');
comprobar('y la lectura dice que es genérico', delGenerico.every((f) => /cliente genérico/.test(f['13_LECTURA'])));
console.log('   casos de clientes genéricos: ' + delGenerico.length + ' · ' + delGenerico.map((f) => f['10_SEPARACION']).join(', '));
const ESTADO_EXPLICADO = /^(MISMA FACTURA|NACIÓ EN LOS PEDIDOS|TRASLADO REPETIDO|FACTURA REPARTIDA|REHECHO IGUAL|BORRADOR REHECHO)$/;
comprobar('ningún caso explicado llega, ni por su estado', res.data.every((f) => !ESTADO_EXPLICADO.test(f['12_ESTADO'])),
  res.data.filter((f) => ESTADO_EXPLICADO.test(f['12_ESTADO'])).length + ' filas');
comprobar('los que quedan fuera se cuentan', typeof res.resumen.fuera.explicados === 'number' && typeof res.resumen.fuera.menores === 'number');
console.log('   fuera por no ser un problema: ' + res.resumen.fuera.explicados + ' · por poco monto: ' + res.resumen.fuera.menores);
// Corregido es un nivel, no una etiqueta suelta: lo que dice CORREGIDO o YA REVERSADA va ahí y nada más va ahí.
const ESTADO_CORREGIDO = /^(CORREGIDO|YA REVERSADA)$/;
// La excepción: una corrección que creó un efecto (devolución sobre una factura que no movió nada) es crítica.
comprobar('lo corregido tiene nivel CORREGIDO, y solo eso', res.data.every((f) => (ESTADO_CORREGIDO.test(f['12_ESTADO']) && efectoDe(f) !== 'mala') === (f['01_NIVEL'] === 'CORREGIDO')),
  res.data.filter((f) => (ESTADO_CORREGIDO.test(f['12_ESTADO']) && efectoDe(f) !== 'mala') !== (f['01_NIVEL'] === 'CORREGIDO')).length + ' filas');
comprobar('un corregido no pide revisar nada', res.data.filter((f) => f['01_NIVEL'] === 'CORREGIDO').every((f) => /^Nada: /.test(f['17_QUE_REVISAR'])));
comprobar('un corregido termina en su corrección, no en un paso rojo', res.data.filter((f) => f['01_NIVEL'] === 'CORREGIDO')
  .every((f) => { const ps = (res.trazas || {})[f['18_CASO']] || []; return ps.length && !ps.some((x) => x.t === 'mal'); }));
comprobar('lo corregido en parte sigue abierto y lo dice con un paso rojo', res.data.filter((f) => f['12_ESTADO'] === 'CORREGIDO EN PARTE')
  .every((f) => /CRÍTICO|OBSERVACIÓN|BAJO/.test(f['01_NIVEL']) && ((res.trazas || {})[f['18_CASO']] || []).some((x) => x.t === 'mal' && /no cubre/.test(x.titulo))));
// La tarjeta: lo abierto que le tocó el dinero a un cliente o a un proveedor; lo que solo movió inventario o no movió nada, no.
const abiertas = res.data.filter((f) => /CRÍTICO|OBSERVACIÓN/.test(f['01_NIVEL']) && /^D/.test(f['02_ALERTA']) && !/^(inventario|sin)$/.test(efectoDe(f)));
comprobar('la tarjeta de dinero solo suma lo cobrado o cargado de más que sigue abierto', Math.abs(res.kpis['Cobrado o cargado de más RD$'] - abiertas.reduce((t, f) => t + (f['09_MONTO_RD'] || 0), 0)) < 0.05);
comprobar('borrados = filas A3', cuentas.borrados === (porAlerta.A3 ? porAlerta.A3.n : 0));
comprobar('reescritas = filas M1', cuentas.reescritas === (porAlerta.M1 ? porAlerta.M1.n : 0));
comprobar('los casos van ordenados por nivel', res.data.every((f, i) => i === 0 ||
  ORDEN.indexOf(res.data[i - 1]['01_NIVEL']) <= ORDEN.indexOf(f['01_NIVEL'])));
comprobar('todas las filas traen las mismas 20 columnas', res.data.every((f) => Object.keys(f).length === 20));
comprobar('cada caso dice qué revisar', res.data.every((f) => String(f['17_QUE_REVISAR'] || '').length > 8));

// ── La trazabilidad de cada caso ────────────────────────────────────────────
const trazas = res.trazas || {};
const CLASES = { ok: 1, det: 1, anu: 1, mal: 1, nada: 1 };
const llaves = res.data.map((f) => f['18_CASO']);
let sinPasos = 0, pasoRaro = 0, desorden = 0, pasoConMonto = 0, pasoConNombre = 0, pasoSucio = 0, sinPrimero = 0, totalPasos = 0, conclusionEnMedio = 0;
const porClase = {};
res.data.forEach((f) => {
  const ps = trazas[f['18_CASO']];
  if (!Array.isArray(ps) || ps.length < 2) { sinPasos += 1; return; }
  totalPasos += ps.length;
  if (!ps[0].ts) sinPrimero += 1;
  let visto = '', yaSinHora = false;
  ps.forEach((x) => {
    porClase[x.t] = (porClase[x.t] || 0) + 1;
    if (!CLASES[x.t] || !x.titulo || typeof x.detalle !== 'string' || typeof x.doc !== 'string' || typeof x.ts !== 'string') pasoRaro += 1;
    if (x.ts) { if (yaSinHora) conclusionEnMedio += 1; if (x.ts < visto) desorden += 1; visto = x.ts; if (!/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(x.ts)) pasoRaro += 1; } else yaSinHora = true;
    const junto = x.titulo + ' | ' + x.detalle + ' | ' + (x.nota || '');
    if (/RD\$|\$\s?\d|\d{1,3}(,\d{3})+\.\d{2}\b/.test(junto)) pasoConMonto += 1;
    if (/\{\{|\}\}|undefined|NaN|\[object/.test(junto)) pasoSucio += 1;
    const sinCita = (' ' + junto.replace(/«[^»]*»/g, '') + ' ').toUpperCase();
    if (nombres.some((nm) => sinCita.split(/[^A-ZÁÉÍÓÚÑ0-9_.]+/).indexOf(nm) >= 0)) pasoConNombre += 1;
  });
});
console.log('\n== Trazabilidad: ' + totalPasos + ' pasos en ' + res.data.length + ' casos · ' + Object.keys(porClase).sort().map((k) => k + ': ' + porClase[k]).join(' · '));
comprobar('cada caso tiene su llave, y no se repite', new Set(llaves).size === llaves.length && llaves.every((k) => /^[A-Z0-9]+-(DPE|OPT)-\S/.test(String(k))));
comprobar('cada caso trae dos pasos o más', sinPasos === 0, sinPasos + ' casos');
const masLargo = Math.max.apply(null, [0].concat(res.data.map((f) => (trazas[f['18_CASO']] || []).length)));
comprobar('ninguna trazabilidad pasa de 12 pasos: cabe en la ventana', masLargo <= 12, 'la más larga: ' + masLargo);
comprobar('no sobran trazas sin caso', Object.keys(trazas).length === res.data.length || (filtros.sucursal !== ''), Object.keys(trazas).length + ' trazas');
comprobar('todo caso empieza por un paso con hora', sinPrimero === 0, sinPrimero + ' casos');
comprobar('los pasos tienen clase, título y hora bien formados', pasoRaro === 0, pasoRaro + ' pasos');
comprobar('los pasos con hora van en orden', desorden === 0, desorden + ' pasos');
comprobar('las conclusiones van al final', conclusionEnMedio === 0, conclusionEnMedio + ' pasos');
comprobar('ningún paso lleva montos en el texto', pasoConMonto === 0, pasoConMonto + ' pasos');
comprobar('ningún paso lleva nombres de usuario', pasoConNombre === 0, pasoConNombre + ' pasos');
comprobar('ningún paso quedó con un marcador sin resolver', pasoSucio === 0, pasoSucio + ' pasos');
comprobar('el rehecho con cambios dice cuánto cambió, aparte del texto', res.data.filter((f) => f['02_ALERTA'] === 'R2')
  .every((f) => (trazas[f['18_CASO']] || []).some((x) => typeof x.CAMBIO_RD === 'number')));
comprobar('lo que el SIC no guarda se dice: borrados y reescritas llevan su paso', res.data.filter((f) => /^(A3|M1)$/.test(f['02_ALERTA']))
  .every((f) => (trazas[f['18_CASO']] || []).some((x) => x.t === 'nada')));
comprobar('un caso sin corregir termina en un paso rojo o en una deducción', res.data.filter((f) => /SIN CORREGIR|A CONFIRMAR|CORREGIDO EN PARTE/.test(f['12_ESTADO']))
  .every((f) => { const ps = trazas[f['18_CASO']] || []; return ps.length && /^(mal|det)$/.test(ps[ps.length - 1].t); }));
comprobar('lo que llega por atender con monto vale RD$ 200 o más', res.data.filter((f) => /CRÍTICO|OBSERVACIÓN/.test(f['01_NIVEL']) && !/^(M1|A1|A3)$/.test(f['02_ALERTA']) && !SIEMPRE.test(efectoDe(f)))
  .every((f) => Math.abs(f['02_ALERTA'] === 'R2' ? f['16_CAMBIO_RD'] : f['09_MONTO_RD']) >= 200));
comprobar('un CRÍTICO por monto vale RD$ 10,000 o más', res.data.filter((f) => f['01_NIVEL'] === 'CRÍTICO' && !/^(M1|A3)$/.test(f['02_ALERTA']) && !SIEMPRE.test(efectoDe(f)))
  .every((f) => Math.abs(f['02_ALERTA'] === 'R2' ? f['16_CAMBIO_RD'] : f['09_MONTO_RD']) >= 10000));
comprobar('las personas van aparte, con su clave u12', Object.keys(res.personas).every((k) => /^uO?\d+$/.test(k)));

// ── Los productos de cada documento y los ajustes de inventario de esos productos ──
const productos = res.productos || {}, ajustes = res.ajustes || {}, articulos = res.articulos || {};
const TIPO_AJUSTE = { up: 1, down: 1, mix: 1 };
let sinProductos = 0, borradoConProductos = 0, fichaSinProductos = 0, productoRaro = 0, sinArticulo = 0, sinUnidad = 0;
let pasosAjuste = 0, ajusteRaro = 0, ajusteAntes = 0, ajusteDesorden = 0, ajusteConNombre = 0, ajusteConMonto = 0, lineaRara = 0, signoRaro = 0, tomaConQuien = 0, manualSinQuien = 0;
let resumenMal = 0, conAjustes = 0, conIgual = 0, lineasAjuste = 0;
const porTitulo = {}, porAlertaAj = {};
res.data.forEach((f) => {
  const llave = f['18_CASO'], mios = productos[llave] || {}, docs = Object.keys(mios);
  const ps = trazas[llave] || [];
  const inicio = String(ps.map((x) => x.ts).filter(Boolean).sort()[0] || f['04_FECHA']).substring(0, 10);
  if (f['02_ALERTA'] === 'A3') { if (docs.length) borradoConProductos += 1; } else if (!docs.length) sinProductos += 1;
  // Cada documento que la ventana ofrece ver trae lo que contiene.
  [...new Set(ps.map((x) => x.doc).filter(Boolean))].forEach((d) => { if (docs.length && !mios[d]) fichaSinProductos += 1; });
  docs.forEach((d) => {
    if (!Array.isArray(mios[d]) || !mios[d].length) productoRaro += 1;
    (mios[d] || []).forEach((p) => {
      if (!Array.isArray(p) || p.length !== 2 || typeof p[0] !== 'string' || typeof p[1] !== 'number' || !(Math.abs(p[1]) > 0)) productoRaro += 1;
      const a = articulos[p[0]];
      if (!a || !a[0] || a[0] === p[0]) sinArticulo += 1; else if (!a[1]) sinUnidad += 1;
    });
  });
  const aj = ajustes[llave];
  const esperado = !aj ? '' : aj.length + (aj.length === 1 ? ' ajuste' : ' ajustes');
  if (String(f['19_AJUSTES']).split(',')[0] !== esperado) resumenMal += 1;
  if (!aj) return;
  if (!docs.length || !Array.isArray(aj) || !aj.length) { ajusteRaro += 1; return; }
  conAjustes += 1;
  porAlertaAj[f['02_ALERTA']] = (porAlertaAj[f['02_ALERTA']] || 0) + 1;
  if (aj.some((p) => p.lineas.some((l) => l[2]))) conIgual += 1;
  let visto = '';
  aj.forEach((p) => {
    pasosAjuste += 1;
    const clase = String(p.titulo).replace(/ \d+$/, '');
    porTitulo[clase] = (porTitulo[clase] || 0) + 1;
    if (!TIPO_AJUSTE[p.t] || !/^(Ajuste positivo|Ajuste negativo|Toma física) \d+$/.test(p.titulo) || !/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(p.ts) || typeof p.detalle !== 'string' ||
      !Array.isArray(p.lineas) || !p.lineas.length || Object.keys(p).sort().join(',') !== 'detalle,lineas,t,titulo,ts') ajusteRaro += 1;
    if (String(p.ts).substring(0, 10) < inicio) ajusteAntes += 1;
    if (p.ts < visto) ajusteDesorden += 1;
    visto = p.ts;
    if (/RD\$|\$\s?\d|\d{1,3}(,\d{3})+\.\d{2}\b/.test(p.titulo + ' | ' + p.detalle.replace(/«[^»]*»/g, ''))) ajusteConMonto += 1;
    const sinCita = (' ' + p.detalle.replace(/«[^»]*»/g, '') + ' ').toUpperCase();
    if (nombres.some((nm) => sinCita.split(/[^A-ZÁÉÍÓÚÑ0-9_.]+/).indexOf(nm) >= 0)) ajusteConNombre += 1;
    if (clase === 'Toma física') { if (p.detalle !== 'El SIC no guarda quién la hizo') tomaConQuien += 1; } else if (!/^Usuario: uO?\d+ · /.test(p.detalle)) manualSinQuien += 1;
    let sube = false, baja = false;
    p.lineas.forEach((l) => {
      lineasAjuste += 1;
      if (!Array.isArray(l) || l.length !== 3 || typeof l[0] !== 'string' || typeof l[1] !== 'number' || !(Math.abs(l[1]) > 0) || (l[2] !== 0 && l[2] !== 1)) lineaRara += 1;
      if (l[1] > 0) sube = true; else baja = true;
      const a = articulos[l[0]];
      if (!a || !a[0] || a[0] === l[0]) sinArticulo += 1;
    });
    if ((sube && baja ? 'mix' : baja ? 'down' : 'up') !== p.t) signoRaro += 1;
    if ((clase === 'Ajuste positivo' && baja) || (clase === 'Ajuste negativo' && sube)) signoRaro += 1;
  });
});
console.log('\n== Productos y ajustes: ' + Object.keys(productos).length + ' casos con productos · ' + conAjustes + ' con ajustes de sus productos (' + pasosAjuste + ' ajustes, ' + lineasAjuste +
  ' renglones) · ' + conIgual + ' con un ajuste por la misma cantidad');
console.log('   ' + Object.keys(porTitulo).sort().map((k) => k + ': ' + porTitulo[k]).join(' · ') + ' · por alerta: ' + Object.keys(porAlertaAj).sort().map((k) => k + ' ' + porAlertaAj[k]).join(', '));
console.log('   ' + Object.keys(articulos).length + ' artículos (' + Object.keys(articulos).filter((k) => articulos[k][2]).length + ' son códigos hijos) · ' +
  Math.round(JSON.stringify(productos).length / 1024) + ' KB de productos, ' + Math.round(JSON.stringify(ajustes).length / 1024) + ' KB de ajustes, ' +
  Math.round(JSON.stringify(articulos).length / 1024) + ' KB de artículos · el resultado entero: ' + Math.round(JSON.stringify(res).length / 1024) + ' KB');
comprobar('todo caso trae los productos de sus documentos, menos el borrado', sinProductos === 0 && borradoConProductos === 0, sinProductos + ' sin productos, ' + borradoConProductos + ' borrados con productos');
comprobar('cada documento que la ventana ofrece ver trae lo que contiene', fichaSinProductos === 0, fichaSinProductos + ' documentos');
comprobar('los productos van como [artículo, cantidad]', productoRaro === 0, productoRaro + ' raros');
comprobar('cada artículo tiene su nombre', sinArticulo === 0, sinArticulo + ' sin nombre');
comprobar('cada artículo tiene su unidad de medida', sinUnidad === 0, sinUnidad + ' sin unidad');
comprobar('no sobran productos ni ajustes sin caso', Object.keys(productos).every((k) => llaves.indexOf(k) >= 0) && Object.keys(ajustes).every((k) => llaves.indexOf(k) >= 0 && productos[k]));
comprobar('los ajustes están bien formados: clase, número, hora y renglones', ajusteRaro === 0 && lineaRara === 0, ajusteRaro + ' ajustes, ' + lineaRara + ' renglones');
comprobar('ningún ajuste es anterior al primer documento de su caso', ajusteAntes === 0, ajusteAntes + ' ajustes');
comprobar('los ajustes de un caso van en orden', ajusteDesorden === 0, ajusteDesorden + ' ajustes');
comprobar('el icono del ajuste dice lo que pasó: entró, salió o las dos', signoRaro === 0, signoRaro + ' ajustes');
comprobar('ningún ajuste lleva montos ni nombres de usuario', ajusteConMonto === 0 && ajusteConNombre === 0, ajusteConMonto + ' con monto, ' + ajusteConNombre + ' con nombre');
comprobar('de la toma física se dice que el SIC no guarda quién la hizo', tomaConQuien === 0, tomaConQuien + ' tomas');
comprobar('el ajuste manual dice quién lo hizo', manualSinQuien === 0, manualSinQuien + ' ajustes');
comprobar('la columna del Excel cuenta los ajustes de cada caso', resumenMal === 0, resumenMal + ' filas');
comprobar('las cuentas de casos con ajustes cuadran', cuentas.conAjustes === conAjustes && cuentas.conAjusteIgual === conIgual, cuentas.conAjustes + ' y ' + cuentas.conAjusteIgual);
const sqlAjustes = consultas.filter((c) => /TinvMovimientosDetalle d /.test(c.sql) && !/'Doc' AS e/.test(c.sql));
comprobar('los ajustes se piden solo de las clases 8, 9, 17 y 18, sin costos ni precios', sqlAjustes.length > 0 === Object.keys(productos).length > 0 &&
  sqlAjustes.every((c) => /d\.ClaseMovimientoID IN \(8, 9, 17, 18\)/.test(c.sql) && !/Costo|Precio/i.test(c.sql)), sqlAjustes.length + ' consultas');
comprobar('ninguna consulta lee columnas de clave', consultas.every((c) => !/PasswordLogin|TsegClaves|\.Clave\b/i.test(c.sql)));

// ── Lo que hizo cada documento ──
const TIPOS = { cobrado: 1, mala: 1, cargado: 1, proveedor: 1, acreditado: 1, inventario: 1, parte: 1, sin: 1, corregido: 1, info: 1 };
const DUP = /^(D1|D3|D4|D5|D7)$/;
let efRaro = 0, efFilas = 0, efNivel = 0, efSinEtiqueta = 0, efHacer = 0, efDinero = 0;
const porTipo = {};
res.data.forEach((f) => {
  const e = efectos[f['18_CASO']];
  if (!e) return;
  porTipo[e.tipo] = (porTipo[e.tipo] || 0) + 1;
  if (!TIPOS[e.tipo] || !DUP.test(f['02_ALERTA']) || !Array.isArray(e.cols) || !e.cols.length || !Array.isArray(e.filas) || !e.filas.length || !Array.isArray(e.doble)) efRaro += 1;
  if (e.filas.some((x) => x.length !== e.cols.length + 2 || typeof x[0] !== 'string' || x.slice(1, -1).some((v) => v !== 0 && v !== 1 && v !== null)) || e.doble.some((j) => j < 0 || j >= e.cols.length)) efFilas += 1;
  if (SIEMPRE.test(e.tipo) !== (SIEMPRE.test(e.tipo) && f['01_NIVEL'] === 'CRÍTICO')) efNivel += 1;
  if ((f['01_NIVEL'] === 'SIN EFECTO') !== (e.tipo === 'sin' && f['01_NIVEL'] === 'SIN EFECTO')) efNivel += 1;
  if (e.tipo === 'sin' && /CRÍTICO|OBSERVACIÓN/.test(f['01_NIVEL'])) efNivel += 1;
  if (f['20_EFECTO'] !== (e.etiqueta || '')) efSinEtiqueta += 1;
  if (/^(cobrado|mala|sin|cargado)$/.test(e.tipo) && !/^(Anular|Devolución|Nota de crédito|Con Contabilidad)/.test(f['17_QUE_REVISAR'])) efHacer += 1;
  if (/RD\$|\$\s?\d|\d{1,3}(,\d{3})+\.\d{2}\b/.test(JSON.stringify(e).replace(/«[^»]*»/g, ''))) efDinero += 1;
});
console.log('\n== Lo que hizo cada documento: ' + Object.keys(efectos).length + ' casos · ' + Object.keys(porTipo).sort().map((k) => k + ': ' + porTipo[k]).join(' · '));
console.log('   niveles: ' + ORDEN.map((k) => k + ' ' + res.data.filter((f) => f['01_NIVEL'] === k).length).join(' · ') + ' · cobrado dos veces: ' + cuentas.cobradoDosVeces +
  ' · correcciones que no corresponden: ' + cuentas.correccionesQueNoCorresponden);
comprobar('cada duplicado abierto trae lo que hizo cada documento', res.data.filter((f) => DUP.test(f['02_ALERTA']) && /CRÍTICO|OBSERVACIÓN|SIN EFECTO/.test(f['01_NIVEL']) && !/NACIÓ EN LOS PEDIDOS|TRASLADO REPETIDO/.test(f['12_ESTADO']))
  .every((f) => efectos[f['18_CASO']]), 'faltan ' + res.data.filter((f) => DUP.test(f['02_ALERTA']) && /CRÍTICO|OBSERVACIÓN|SIN EFECTO/.test(f['01_NIVEL']) && !efectos[f['18_CASO']]).length);
comprobar('lo que hizo cada documento está bien formado', efRaro === 0 && efFilas === 0, efRaro + ' raros, ' + efFilas + ' con filas raras');
comprobar('cobrado dos veces y la corrección que no corresponde son críticos; lo sin efecto, gris', efNivel === 0, efNivel + ' casos');
comprobar('la etiqueta de la fila es la del efecto', efSinEtiqueta === 0, efSinEtiqueta + ' filas');
comprobar('lo que corresponde va con el efecto', efHacer === 0, efHacer + ' casos');
comprobar('lo que hizo cada documento no lleva montos', efDinero === 0, efDinero + ' casos');
comprobar('las cuentas de efectos cuadran con las filas', cuentas.sinEfecto === res.data.filter((f) => f['01_NIVEL'] === 'SIN EFECTO').length &&
  cuentas.cobradoDosVeces === (porTipo.cobrado || 0) && cuentas.correccionesQueNoCorresponden === (porTipo.mala || 0));
const sqlEfectos = consultas.filter((c) => /'Doc' AS e/.test(c.sql));
comprobar('la consulta de efectos no lee montos y es una por empresa', sqlEfectos.length >= 1 && sqlEfectos.length <= 2 &&
  sqlEfectos.every((c) => !/\.Neto\b|Monto|Costo|Precio|Debitos?\b|Creditos?\b/i.test(c.sql.replace(/'Nota de Credito'/g, ''))), sqlEfectos.length + ' consultas');
if (sqlEfectos.length) console.log('   la consulta de efectos: ' + sqlEfectos.map((c) => c.s.toFixed(2) + ' s · ' + c.filas + ' filas').join(' · '));

// Lo que recibe quien no ve moneda.
const copia = JSON.parse(JSON.stringify(res));
contexto._stripMoney_(copia);
comprobar('sin permiso: no viaja ningún monto', copia.data.every((f) => f['09_MONTO_RD'] === undefined && f['16_CAMBIO_RD'] === undefined));
comprobar('sin permiso: tampoco en los pasos', Object.keys(copia.trazas || {}).every((k) => copia.trazas[k].every((x) => x.CAMBIO_RD === undefined)) && Object.keys(copia.trazas || {}).length > 0 === res.data.length > 0);
comprobar('sin permiso: la tarjeta de dinero queda con candado', copia.kpis['Cobrado o cargado de más RD$'] === '🔒');
comprobar('sin permiso: no viajan los nombres de los usuarios', copia.personas === undefined);
comprobar('sin permiso: lo que hizo cada documento sigue igual', JSON.stringify(copia.efectos) === JSON.stringify(res.efectos));
comprobar('sin permiso: los productos y los ajustes siguen, y no llevan dinero', JSON.stringify(copia.productos) === JSON.stringify(res.productos) &&
  JSON.stringify(copia.ajustes) === JSON.stringify(res.ajustes) && JSON.stringify(copia.articulos) === JSON.stringify(res.articulos) &&
  !/RD\$|MONTO|COSTO|PRECIO/i.test(JSON.stringify([Object.keys(res.articulos).length ? 'x' : '', res.ajustes]).replace(/«[^»]*»/g, '')));
comprobar('sin permiso: el resto de las columnas y los pasos siguen', copia.data.every((f) => f['13_LECTURA'] && f['15_DETALLE'] && f['01_NIVEL'] && (copia.trazas[f['18_CASO']] || []).length >= 2));

const salida = opcion('--json');
if (salida) { fs.writeFileSync(salida, JSON.stringify(res)); console.log('\n   resultado completo en ' + salida + ' (lleva nombres: no se comparte)'); }

console.log('   la consulta más lenta al SIC: ' + Math.max(0, ...consultas.map((c) => Number(c.s) || 0)).toFixed(1) + ' s de ' + consultas.length +
  ' consultas (el freno corta a los ' + Math.round(FRENO_MS / 1000) + ' s)');
console.log('\n' + (fallas ? 'FALLARON ' + fallas + ' de ' + comprobaciones : 'banco_auditoria_documentos: ' + comprobaciones + ' comprobaciones, todas bien'));
process.exit(fallas ? 1 : 0);
