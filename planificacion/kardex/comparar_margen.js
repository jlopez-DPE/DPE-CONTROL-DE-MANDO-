// comparar_margen.js — El margen del Kárdex antes y después del 02/12/2026 (tarde), contra el SIC de verdad.
//
// La dirección, ese día: «Margen en el Kárdex: sin ITBIS. Margen = (precio sin ITBIS − costo) / precio sin ITBIS.» y
// «Orden dentro de un mismo movimiento del Kárdex: el mismo que usa el kárdex del SIC, para que el saldo corrido cuadre.»
//
// Corre el Kárdex de dos copias del WMS (la de antes, en WMS_VIEJO, y la de trabajo) en Node, contra el SIC por el puente
// de SOLO LECTURA, directo a la base, con los mismos productos y ventanas, y comprueba:
//   1. los mismos movimientos, el mismo saldo inicial y el mismo saldo final;
//   2. las mismas alertas de cada venta (rojo, naranja, normal, sin dato): la fórmula de antes era sobre el costo y con
//      ITBIS en los dos lados, que se cancela; el rojo de antes (≥ 100 % sobre el costo) es el de ahora (≥ 50 % del precio);
//   3. cada margen nuevo es el de antes llevado del costo al precio: nuevo = viejo / (100 + viejo) × 100 (a 0.15 puntos,
//      por el redondeo de los dos a un decimal);
//   4. dentro de un mismo movimiento, los renglones salen en el orden en que el SIC los guardó.
// Por la salida van solo cuentas y tiempos: ni productos, ni documentos, ni montos.
//
//   WMS_VIEJO=<carpeta de la copia de antes> node planificacion/kardex/comparar_margen.js
//
// REGLA DE LA DIRECCIÓN (02/12/2026): lo que va directo a la base corre de día, con freno de 20 s por consulta. Si una
// consulta pasa de 20 s, se corta, no se pide nada más y el guion termina con el código 4.
'use strict';
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const RAIZ = path.resolve(__dirname, '..', '..');
const { crearGas } = require(path.join(RAIZ, 'pruebas_wms', 'gas_falso'));
const PYTHON = path.join(RAIZ, 'cierre_semanal', '.venv', 'Scripts', 'python.exe');
const PUENTE = path.join(RAIZ, 'pruebas_wms', 'puente_sic.py');
const FRENO_MS = 20000;
const limpio = (s) => String(s).replace(/\d+\.\d+\.\d+\.\d+/g, '<ip>').substring(0, 200);
let lenta = 0;

function puente(argumentos, entrada) {
  const r = spawnSync(PYTHON, [PUENTE].concat(argumentos), { input: entrada || '', encoding: 'utf8', maxBuffer: 512 * 1024 * 1024, timeout: FRENO_MS });
  if (r.error && r.error.code === 'ETIMEDOUT') { console.log('CORTADO POR EL FRENO: una consulta al SIC pasó de 20 s. No se pide nada más.'); process.exit(4); }
  if (r.error) throw new Error(limpio(r.error.message));
  let o;
  try { o = JSON.parse(r.stdout); } catch (e) { throw new Error('el puente no respondió: ' + limpio(r.stderr || r.stdout)); }
  if (o.error) throw new Error(limpio(o.error));
  lenta = Math.max(lenta, Number(o.s) || 0);
  return o;
}

if (!process.env.WMS_VIEJO) { console.log('falta WMS_VIEJO: la carpeta con la copia del WMS de antes'); process.exit(2); }
const bases = puente(['--bases']);
const wms = (carpeta) => {
  const gas = crearGas({ archivos: fs.readdirSync(carpeta).filter((f) => f.endsWith('.js')).sort().map((f) => path.join(carpeta, f)) });
  gas.props.set('WS_URL_DPE', 'http://sic-por-el-puente'); gas.props.set('WS_URL_SIC', 'http://sic-por-el-puente');
  gas.props.set('DB_NAME_DPE', bases.dpe); gas.props.set('DB_NAME_SIC', bases.opt);
  gas.sql = (q) => puente([], q).filas;
  return gas.ctx;
};
const viejo = wms(path.resolve(process.env.WMS_VIEJO)), nuevo = wms(path.join(RAIZ, 'WMS - CLON'));

const dia = (d) => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const hoy = new Date(), hace = (n) => dia(new Date(hoy.getTime() - n * 86400000)), fin = hace(1);
// Los productos: los cuatro más vendidos (clase 6) de los últimos 90 días en los cuatro almacenes, y los dos con más
// movimientos de más de un renglón del mismo producto (para el orden dentro de un movimiento).
const productos = [];
const agregar = (filas) => filas.forEach((r) => { const p = { sku: String(r.a).trim(), suc: String(r.alm) }; if (!productos.some((x) => x.sku === p.sku && x.suc === p.suc)) productos.push(p); });
agregar(puente([], 'SELECT TOP 4 d.ArticuloID AS a, d.AlmacenID AS alm FROM ' + bases.dpe + '.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ' +
  "WHERE d.MODIFICADO >= '" + hace(90).replace(/-/g, '') + "' AND d.ClaseMovimientoID = 6 AND d.AlmacenID IN (101, 102, 202, 203) GROUP BY d.ArticuloID, d.AlmacenID ORDER BY COUNT(*) DESC").filas);
agregar(puente([], 'SELECT TOP 2 x.a, x.alm FROM (SELECT d.MovimientoID, d.ArticuloID AS a, d.AlmacenID AS alm FROM ' + bases.dpe + '.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ' +
  "WHERE d.MODIFICADO >= '" + hace(90).replace(/-/g, '') + "' AND d.AlmacenID IN (101, 102, 202, 203) GROUP BY d.MovimientoID, d.ArticuloID, d.AlmacenID HAVING COUNT(*) > 1) x " +
  'GROUP BY x.a, x.alm ORDER BY COUNT(*) DESC').filas);
console.log('comparar_margen · ' + dia(hoy) + ' ' + String(hoy.getHours()).padStart(2, '0') + ':' + String(hoy.getMinutes()).padStart(2, '0') + ' · ' +
  productos.length + ' productos · 30 y 90 días hasta el ' + fin + ' · freno de 20 s por consulta · solo lectura');

let mal = 0, ventas = 0, conMargen = 0, alertasIguales = 0, margenCuadra = 0, rojos = 0, naranjas = 0, empates = 0, empatesEnOrden = 0;
const ok = (v, texto) => { if (!v) { mal += 1; console.log('   MAL ' + texto); } };
productos.forEach((p, i) => {
  [30, 90].forEach((dias) => {
    const filtro = { sku: p.sku, suc: p.suc, ini: hace(dias + 1), fin: fin };
    const a = JSON.parse(JSON.stringify(viejo.getReporteKardex_(filtro))), b = JSON.parse(JSON.stringify(nuevo.getReporteKardex_(filtro)));
    const nombre = 'producto ' + (i + 1) + ' · ' + dias + ' d';
    if (a.error || b.error) { ok(false, nombre + ': el Kárdex falló'); return; }
    const ma = a.movimientos || [], mb = b.movimientos || [];
    const clave = (m) => [m.id, m.claseId, m.entrada, m.salida, m.referencia].join('|');
    ok(ma.length === mb.length && JSON.stringify(ma.map(clave).sort()) === JSON.stringify(mb.map(clave).sort()), nombre + ': otros movimientos');
    ok(Math.abs(Number(a.saldoInicial) - Number(b.saldoInicial)) < 1e-4, nombre + ': otro saldo inicial');
    const finA = ma.length ? ma[ma.length - 1].saldo : a.saldoInicial, finB = mb.length ? mb[mb.length - 1].saldo : b.saldoInicial;
    ok(Math.abs(Number(finA) - Number(finB)) < 1e-4, nombre + ': otro saldo final');
    // Las ventas, emparejadas por su movimiento y sus cantidades.
    const porClave = {};
    ma.forEach((m) => { (porClave[clave(m)] = porClave[clave(m)] || []).push(m); });
    mb.forEach((m) => {
      if (m.claseId !== 6) return;
      const x = (porClave[clave(m)] || []).shift();
      if (!x) return;
      ventas += 1;
      if (x.auditVentas === m.auditVentas) alertasIguales += 1;
      else ok(false, nombre + ': una venta cambió de alerta (' + x.auditVentas + ' → ' + m.auditVentas + ')');
      if (m.auditVentas === 'ALERTA_ROJO') rojos += 1;
      if (m.auditVentas === 'ALERTA_NARANJA') naranjas += 1;
      if (x.margenPct === null || m.margenPct === null) { ok(x.margenPct === m.margenPct, nombre + ': una venta ganó o perdió su margen'); return; }
      conMargen += 1;
      const esperado = x.margenPct / (100 + x.margenPct) * 100;
      if (Math.abs(esperado - m.margenPct) <= 0.15) margenCuadra += 1;
      else ok(false, nombre + ': un margen no es el de antes llevado al precio');
    });
    // Dentro de un mismo movimiento: el orden del nuevo es el de los renglones guardados (RowID). Se comprueba contra
    // el SIC: los RowID de ese movimiento, producto y almacén, en orden, dan las mismas cantidades en el mismo orden.
    const porMov = {};
    mb.forEach((m) => { (porMov[m.id] = porMov[m.id] || []).push(m.entrada || m.salida); });
    Object.keys(porMov).filter((id) => porMov[id].length > 1).slice(0, 5).forEach((id) => {
      empates += 1;
      const base = p.suc === '102' ? null : bases.dpe;
      const filas = puente([], 'SELECT d.Cantidad AS c FROM ' + (base || bases.opt) + '.dbo.TinvMovimientosDetalle d WITH (NOLOCK) WHERE d.MovimientoID = ' + Number(id) +
        " AND d.ArticuloID = '" + p.sku.replace(/'/g, '') + "' AND d.AlmacenID = " + Number(p.suc) + ' ORDER BY d.RowID').filas;
      if (JSON.stringify(filas.map((f) => Number(f.c))) === JSON.stringify(porMov[id].map(Number))) empatesEnOrden += 1;
    });
  });
});
console.log('   ventas emparejadas: ' + ventas + ' · con margen: ' + conMargen + ' · misma alerta: ' + alertasIguales + ' · margen = el de antes llevado al precio: ' + margenCuadra +
  ' · rojas: ' + rojos + ' · naranjas: ' + naranjas);
console.log('   movimientos con más de un renglón del mismo producto, mirados: ' + empates + ' · en el orden en que el SIC los guardó: ' + empatesEnOrden);
console.log('   la consulta más lenta al SIC: ' + lenta.toFixed(1) + ' s (el freno corta a los 20 s)');
const bien = mal === 0 && ventas > 0 && conMargen > 0 && margenCuadra === conMargen && empatesEnOrden === empates;
console.log('\n' + (bien ? 'BIEN' : 'MAL (' + mal + ')'));
process.exit(bien ? 0 : 1);
