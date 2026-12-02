// comparar_kardex.js — El Kárdex de dos versiones del WMS, renglón por renglón, contra el SIC de verdad.
//
// Para qué: probar que un cambio en la consulta del Kárdex no cambia lo que el Kárdex enseña. Se usó el 02/12/2026 al
// quitar el filtro de anuladas (dirección: «El Kárdex enseña lo que tiene el kárdex del SIC. Quita ese filtro»).
//
// Corre el Kárdex de verdad del WMS (Controller_Monitor.js) en Node, contra el SIC por el puente de SOLO LECTURA, directo
// a la base. Por la salida van solo cuentas y tiempos: ni productos, ni documentos, ni montos.
//
//   1. node planificacion/kardex/comparar_kardex.js --tomar antes.json                      (con WMS_DIR = la copia de antes)
//   2. node planificacion/kardex/comparar_kardex.js --tomar despues.json --productos antes.json
//   3. node planificacion/kardex/comparar_kardex.js --comparar antes.json despues.json
//
// REGLA DE LA DIRECCIÓN (02/12/2026): lo que va directo a la base corre de día, con freno: «si una consulta tarda más de
// lo normal, se corta». Una consulta que pasa de 20 s se corta, no se pide nada más y el guion termina con el código 4.
//
// DOS COSAS QUE NO SON UNA DIFERENCIA EN LOS DATOS DEL KÁRDEX (medidas el 02/12/2026). Salen cuando la consulta cambia de
// forma y el SIC la resuelve por otro camino; no se probó si salen también entre dos tomas del mismo código:
//   - Los decimales. El saldo es una suma de cantidades con decimales (float): según el orden en que el SIC las sume, cambia
//     en la cifra 11. Aquí los números se comparan a 4 decimales.
//   - El orden dentro de un mismo movimiento. El Kárdex ordena por el número del movimiento; cuando un movimiento tiene dos
//     renglones del mismo producto (un traslado: sale y entra), el SIC los devuelve en cualquier orden. Son los mismos
//     renglones y el saldo después de los dos es el mismo; cambia cuál de los dos va primero. Se cuenta aparte.
'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { spawnSync } = require('child_process');

const RAIZ = path.resolve(__dirname, '..', '..');
const arg = (n) => { const i = process.argv.indexOf(n); return i < 0 ? null : process.argv[i + 1]; };
const norma = (o) => (typeof o === 'number' ? Math.round(o * 10000) / 10000 : Array.isArray(o) ? o.map(norma) :
  o && typeof o === 'object' ? Object.keys(o).sort().reduce((r, k) => { r[k] = norma(o[k]); return r; }, {}) : o);
const huella = (o) => crypto.createHash('sha256').update(JSON.stringify(norma(o))).digest('hex').substring(0, 16);

if (process.argv.indexOf('--comparar') >= 0) {
  const i = process.argv.indexOf('--comparar');
  const a = JSON.parse(fs.readFileSync(process.argv[i + 1], 'utf8')), b = JSON.parse(fs.readFileSync(process.argv[i + 2], 'utf8'));
  let distintos = 0, renglones = 0, mayor = 0, otroOrden = 0;
  const si = (v) => (v ? 'igual' : 'DISTINTO');
  Object.keys(a.kardex).forEach((k) => {
    const x = a.kardex[k], y = b.kardex[k] || {};
    // Lo que el Kárdex enseña: cuántos movimientos, el saldo con que empieza, los mismos renglones (uno por uno, como
    // conjunto), en el mismo orden de movimientos, el saldo con que termina y todo lo demás del reporte.
    const igual = x.n === y.n && x.saldo === y.saldo && x.conjunto === y.conjunto && x.ids === y.ids && x.final === y.final && x.resto === y.resto;
    mayor = Math.max(mayor, Math.abs(Number(x.saldoN) - Number(y.saldoN)) || 0);
    if (!igual) distintos += 1;
    if (igual && x.orden !== y.orden) otroOrden += 1;
    renglones += x.n;
    console.log(k.padEnd(22) + String(x.n).padStart(5) + ' → ' + String(y.n).padStart(5) + ' movimientos · saldo inicial ' + si(x.saldo === y.saldo) + ' · renglones ' + si(x.conjunto === y.conjunto && x.ids === y.ids) +
      ' · saldo final ' + si(x.final === y.final) + ' · lo demás ' + si(x.resto === y.resto) +
      ' · orden dentro de un mismo movimiento ' + (x.orden === y.orden ? 'igual' : 'otro (' + x.empates + ' movimientos con dos renglones)') + ' · ' + x.s + ' s → ' + y.s + ' s');
  });
  const n = Object.keys(a.kardex).length;
  console.log('\n   la mayor diferencia de saldo inicial entre las dos tomas, sin redondear: ' + mayor.toExponential(1) + ' unidades (decimales de la suma)');
  console.log('   Kárdex en que dos renglones del mismo movimiento salieron en otro orden: ' + otroOrden + ' de ' + n + ' (el SIC no fija ese orden; ver la cabecera)');
  const bien = distintos === 0 && n > 0 && Object.keys(b.kardex).length === n;
  console.log('\n' + (bien ? 'IGUALES: los ' + n + ' Kárdex (' + renglones + ' movimientos) enseñan lo mismo antes y después.' : 'DISTINTOS: ' + distintos + ' de ' + n + ' Kárdex cambiaron.'));
  process.exit(bien ? 0 : 1);
}

const SALIDA = arg('--tomar');
if (!SALIDA) { console.log('uso: --tomar <archivo.json> [--productos <archivo.json>]  |  --comparar <antes.json> <despues.json>'); process.exit(2); }

const { crearGas } = require(path.join(RAIZ, 'pruebas_wms', 'gas_falso'));
const PYTHON = path.join(RAIZ, 'cierre_semanal', '.venv', 'Scripts', 'python.exe');
const PUENTE = path.join(RAIZ, 'pruebas_wms', 'puente_sic.py');
const FRENO_MS = Number(process.env.SIC_FRENO_MS) || 20000;
const limpio = (s) => String(s).replace(/\d+\.\d+\.\d+\.\d+/g, '<ip>').substring(0, 200);
let lenta = 0;

function puente(argumentos, entrada) {
  const r = spawnSync(PYTHON, [PUENTE].concat(argumentos), { input: entrada || '', encoding: 'utf8', maxBuffer: 512 * 1024 * 1024, timeout: FRENO_MS });
  if (r.error && r.error.code === 'ETIMEDOUT') {
    console.log('CORTADO POR EL FRENO: una consulta al SIC pasó de ' + Math.round(FRENO_MS / 1000) + ' s. No se pide nada más.');
    process.exit(4);
  }
  if (r.error) throw new Error(limpio(r.error.message));
  let o;
  try { o = JSON.parse(r.stdout); } catch (e) { throw new Error('el puente no respondió: ' + limpio(r.stderr || r.stdout)); }
  if (o.error) throw new Error(limpio(o.error));
  lenta = Math.max(lenta, Number(o.s) || 0);
  return o;
}

const bases = puente(['--bases']);
const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.join(RAIZ, 'WMS - CLON');
console.log('carpeta del WMS: ' + (process.env.WMS_DIR ? 'una copia (WMS_DIR)' : 'la de trabajo'));
const gas = crearGas({ archivos: fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort() });
gas.props.set('WS_URL_DPE', 'http://sic-por-el-puente'); gas.props.set('WS_URL_SIC', 'http://sic-por-el-puente');
gas.props.set('DB_NAME_DPE', bases.dpe); gas.props.set('DB_NAME_SIC', bases.opt);
let medida = 0;
gas.sql = (q) => { const o = puente([], q); medida += Number(o.s) || 0; return o.filas; };

const dia = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const hoy = new Date(), hace = (n) => dia(new Date(hoy.getTime() - n * 86400000));
// La ventana termina AYER: así las dos tomas leen lo mismo aunque entre una y otra entre un movimiento de hoy.
const fin = hace(1);

// Los productos: los dos con más renglones de cada grupo de clases que el filtro cruzaba, en el último año.
const GRUPOS = [['ventas', '6'], ['recepciones', '2'], ['devoluciones', '3'], ['despachos', '5, 10, 13, 27, 28, 29, 30'], ['transacciones', '1']];
let productos = [];
if (arg('--productos')) productos = JSON.parse(fs.readFileSync(arg('--productos'), 'utf8')).productos;
else {
  GRUPOS.forEach((g) => {
    const filas = puente([], 'SELECT TOP 2 d.ArticuloID AS a, d.AlmacenID AS alm, COUNT(*) AS n FROM ' + bases.dpe + '.dbo.TinvMovimientos m WITH (NOLOCK) ' +
      'JOIN ' + bases.dpe + '.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID ' +
      "WHERE m.Fecha >= '" + hace(365).replace(/-/g, '') + "' AND d.ClaseMovimientoID IN (" + g[1] + ') AND d.AlmacenID IN (101, 102, 202, 203) ' +
      'GROUP BY d.ArticuloID, d.AlmacenID ORDER BY COUNT(*) DESC').filas;
    filas.forEach((r, i) => {
      const p = { sku: String(r.a).trim(), suc: String(r.alm), grupo: g[0] + ' ' + (i + 1) };
      if (!productos.some((x) => x.sku === p.sku && x.suc === p.suc)) productos.push(p);
    });
  });
}
console.log('comparar_kardex · ' + dia(hoy) + ' ' + String(hoy.getHours()).padStart(2, '0') + ':' + String(hoy.getMinutes()).padStart(2, '0') + ' · ' + productos.length +
  ' productos · hasta el ' + fin + ' · freno de ' + Math.round(FRENO_MS / 1000) + ' s por consulta · solo lectura');

const kardex = {};
productos.forEach((p) => {
  [30, 365].forEach((dias) => {
    medida = 0;
    const k = JSON.parse(JSON.stringify(gas.ctx.getReporteKardex_({ sku: p.sku, suc: p.suc, ini: hace(dias + 1), fin: fin })));
    if (k.error) { console.log(p.grupo + ' · ' + dias + ' días · FALLÓ: ' + limpio(k.error)); process.exit(1); }
    const m = k.movimientos || [], porId = {};
    m.forEach((x) => { porId[x.id] = (porId[x.id] || 0) + 1; });
    // El saldo corrido de cada renglón depende de cuál de dos renglones del mismo movimiento va primero: fuera del conjunto.
    const sinSaldo = m.map((x) => { const o = norma(x); delete o.saldo; return JSON.stringify(o); }).sort();
    const resto = Object.assign({}, k); delete resto.movimientos;
    kardex[p.grupo + ' · ' + dias + ' d'] = {
      n: m.length, saldo: huella(k.saldoInicial), saldoN: Number(k.saldoInicial), conjunto: huella(sinSaldo), ids: huella(m.map((x) => x.id)), orden: huella(m),
      final: huella(m.length ? m[m.length - 1].saldo : k.saldoInicial), resto: huella(resto), empates: Object.keys(porId).filter((c) => porId[c] > 1).length, s: medida.toFixed(1) };
    console.log((p.grupo + ' · ' + dias + ' d').padEnd(22) + String(m.length).padStart(5) + ' movimientos · ' + medida.toFixed(1) + ' s de SQL');
  });
});
fs.writeFileSync(SALIDA, JSON.stringify({ productos: productos, kardex: kardex }));
console.log('   la consulta más lenta al SIC: ' + lenta.toFixed(1) + ' s (el freno corta a los ' + Math.round(FRENO_MS / 1000) + ' s)');
