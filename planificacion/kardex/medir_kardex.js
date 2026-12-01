// medir_kardex.js — Paso 4 del arreglo del Kárdex (plan con visto bueno de la dirección el 01/12/2026): cuánto tarda el
// Kárdex y qué trae, ANTES y DESPUÉS de cambiar el cruce de la venta con su factura.
//
// Corre el Kárdex de verdad del WMS (WMS - CLON/Controller_Monitor.js) en Node, contra el SIC por el puente de solo lectura
// (directo a la base). Elige los tres productos con más ventas del último mes y pide su Kárdex de 30 y de 365 días.
// Por la salida van solo cuentas y tiempos: los productos salen como P1, P2 y P3.
//
// REGLA DE LA DIRECCIÓN (01/12/2026): «Las mediciones contra el SIC, fuera de horas de trabajo». Se niega a correr entre
// las 7:00 a. m. y las 7:00 p. m. Con una orden expresa de la dirección: --con-orden.
//
//   node planificacion/kardex/medir_kardex.js [--con-orden]
'use strict';
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const RAIZ = path.resolve(__dirname, '..', '..');
const { crearGas } = require(path.join(RAIZ, 'pruebas_wms', 'gas_falso'));
const PYTHON = path.join(RAIZ, 'cierre_semanal', '.venv', 'Scripts', 'python.exe');
const PUENTE = path.join(RAIZ, 'pruebas_wms', 'puente_sic.py');
const TOPE_MS = 300000;                                   // tope de cada consulta: 5 minutos
const limpio = (s) => String(s).replace(/\d+\.\d+\.\d+\.\d+/g, '<ip>').substring(0, 200);

const hora = new Date().getHours();
if (hora >= 7 && hora < 19 && process.argv.indexOf('--con-orden') < 0) {
  console.log('NO CORRE: son horas de trabajo (de 7:00 a. m. a 7:00 p. m.). Regla de la dirección del 01/12/2026: «Las mediciones contra el SIC, fuera de horas de trabajo».');
  process.exit(3);
}

function puente(argumentos, entrada) {
  const r = spawnSync(PYTHON, [PUENTE].concat(argumentos), { input: entrada || '', encoding: 'utf8', maxBuffer: 512 * 1024 * 1024, timeout: TOPE_MS });
  if (r.error) throw new Error(r.error.code === 'ETIMEDOUT' ? 'no terminó en ' + TOPE_MS / 1000 + ' s' : limpio(r.error.message));
  let o;
  try { o = JSON.parse(r.stdout); } catch (e) { throw new Error('el puente no respondió: ' + limpio(r.stderr || r.stdout)); }
  if (o.error) throw new Error(limpio(o.error));
  return o;
}

const bases = puente(['--bases']);
// WMS_DIR: para medir una copia de ensayo antes de tocar la carpeta de trabajo (el «después» de un cambio).
const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.join(RAIZ, 'WMS - CLON');
if (process.env.WMS_DIR) { process.env.WMS_DIR = WMS; console.log('(midiendo la copia de ensayo, no la carpeta de trabajo)'); }
const gas = crearGas({ archivos: fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort() });
gas.props.set('WS_URL_DPE', 'http://sic-por-el-puente'); gas.props.set('WS_URL_SIC', 'http://sic-por-el-puente');
gas.props.set('DB_NAME_DPE', bases.dpe); gas.props.set('DB_NAME_SIC', bases.opt);
let medida = { s: 0, n: 0 };
gas.sql = (q) => { const o = puente([], q); medida.s += Number(o.s) || 0; medida.n += 1; return o.filas; };

const dia = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const hoy = new Date(), fin = dia(hoy), hace = (n) => dia(new Date(hoy.getTime() - n * 86400000));

// Los tres productos (con su almacén) con más ventas en el kárdex del último mes.
let elegidos = [];
try {
  elegidos = puente([], "SELECT TOP 3 d.ArticuloID AS a, d.AlmacenID AS alm, COUNT(*) AS n FROM " + bases.dpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
    "WHERE d.ClaseMovimientoID = 6 AND d.MODIFICADO >= '" + hace(30).replace(/-/g, '') + "' AND d.AlmacenID IN (101, 202, 203) " +
    "GROUP BY d.ArticuloID, d.AlmacenID ORDER BY COUNT(*) DESC").filas.map((r) => ({ sku: String(r.a).trim(), suc: String(r.alm), ventas: Number(r.n) }));
} catch (e) { console.log('no se pudieron elegir los productos: ' + e.message); process.exit(1); }

console.log('medir_kardex · ' + fin + ' ' + String(hoy.getHours()).padStart(2, '0') + ':' + String(hoy.getMinutes()).padStart(2, '0') + ' · ' + elegidos.length + ' productos · tope de ' + TOPE_MS / 1000 + ' s por consulta · solo lectura');
const cuenta = (l, f) => { const o = {}; l.forEach((x) => { const c = f(x); o[c] = (o[c] || 0) + 1; }); return o; };
elegidos.forEach((p, i) => {
  [30, 365].forEach((dias) => {
    medida = { s: 0, n: 0 };
    const t0 = Date.now();
    let k = null, falla = '';
    try { k = gas.ctx.getReporteKardex_({ sku: p.sku, suc: p.suc, ini: hace(dias), fin: fin }); } catch (e) { falla = limpio(e.message); }
    const m = (k && k.movimientos) || [], ventas = m.filter((x) => Number(x.claseId) === 6);
    console.log('P' + (i + 1) + ' (almacén ' + p.suc + ') · ' + dias + ' días · ' + (falla ? 'FALLÓ: ' + falla : m.length + ' movimientos · ' + ventas.length + ' ventas · con margen ' +
      ventas.filter((x) => x.margenPct !== null && x.margenPct !== undefined).length + ' · «sin dato» ' + ventas.filter((x) => x.auditVentas === 'SIN_DATO').length +
      ' · tipo de las ventas ' + JSON.stringify(cuenta(ventas, (x) => x.tipo))) + ' · ' + medida.n + ' consultas · ' + medida.s.toFixed(1) + ' s de SQL · ' + ((Date.now() - t0) / 1000).toFixed(0) + ' s en total');
  });
});
