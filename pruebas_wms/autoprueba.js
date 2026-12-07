// autoprueba.js — El lado de esta PC de la autoprueba del clon (WMS - CLON/Autoprueba_Clon.js, 01/12/2026).
//
// La autoprueba corre DENTRO del clon, con su reloj. Desde aquí solo se le deja un sello o un pedido y se lee lo que
// contesta, todo por la carpeta de Drive que esta PC sincroniza (la misma de la copia de cada noche). Nada sale a internet.
//
//   node pruebas_wms/autoprueba.js sellar              escribe WMS_Sello.js: con ese sello, la subida se prueba sola
//   node pruebas_wms/autoprueba.js pedir S E M F G     deja un pedido (sin subir código): corre esas pruebas
//   node pruebas_wms/autoprueba.js pedir M             la vuelta del buzón: lo que contestó el cierre (tras una vuelta suya)
//   node pruebas_wms/autoprueba.js pedir F G --ahora   lo pesado, en horas de trabajo: SOLO con orden de la dirección
//   node pruebas_wms/autoprueba.js esperar             espera los resultados del sello de WMS_Sello.js
//   node pruebas_wms/autoprueba.js esperar --pedido X  espera los resultados de ese pedido
//   node pruebas_wms/autoprueba.js ver                 los resultados más nuevos que haya
//
// Dirección, 01/12/2026: las pruebas que le piden reportes pesados al SIC (F y G) corren antes de las 7 a. m. o después de
// las 7 p. m. De día, `esperar` espera solo las ligeras y lo dice; las pesadas quedan en la cola del clon y corren solas.
//
// `esperar` termina en 0 si llegaron todas las pruebas y ninguna trae un MAL; en 1 si alguna lo trae; en 2 si no llegaron
// a tiempo (--minutos N; por omisión 25: el reloj corre cada 5 minutos y Drive tarda en sincronizar).
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const RAIZ = path.resolve(__dirname, '..');
const CLON = path.join(RAIZ, 'WMS - CLON');
const SELLO = path.join(CLON, 'WMS_Sello.js');
const SELLO_VIEJO = path.join(CLON, 'Autoprueba_Sello.js');      // hasta el 01/12/2026 el sello era solo de la autoprueba
// La misma carpeta que lee el cierre (cierre_semanal/cargar.py): la variable WMS_INSTANTANEAS, o la de siempre.
const CARPETA = path.join(process.env.WMS_INSTANTANEAS || 'G:\\Mi unidad\\WMS instantaneas', 'autoprueba');
const PRUEBAS = ['S', 'E', 'M', 'F', 'G'];    // las que trae Autoprueba_Clon.js (_autopruebaPruebas_), en su orden
const PESADAS = ['F', 'G'];              // las que le piden reportes pesados al SIC (AUTOPRUEBA_PESADAS)
const deDia = () => { const h = new Date().getHours(); return h >= 7 && h < 19; };     // las horas de trabajo que dijo la dirección
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const p2 = (n) => String(n).padStart(2, '0');

function ahora() {
  const d = new Date();
  return d.getFullYear() + '-' + p2(d.getMonth() + 1) + '-' + p2(d.getDate()) + ' ' + p2(d.getHours()) + ':' + p2(d.getMinutes()) + ':' + p2(d.getSeconds());
}

function selloEscrito() {
  if (!fs.existsSync(SELLO)) return '';
  const m = /WMS_SELLO\s*=\s*'([^']*)'/.exec(fs.readFileSync(SELLO, 'utf8'));
  return m ? m[1] : '';
}

/** El sello de una subida: la hora y la versión de git de la que sale (con «+» si hay cambios sin guardar en git). */
function sellar() {
  let version = 'sin-git';
  try {
    version = execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: RAIZ, encoding: 'utf8' }).trim();
    if (execFileSync('git', ['status', '--porcelain', '--', 'WMS - CLON'], { cwd: RAIZ, encoding: 'utf8' }).trim()) version += '+';
  } catch (e) { /* sin git, el sello lleva solo la hora */ }
  const sello = ahora() + ' ' + version;
  fs.writeFileSync(SELLO, '// Lo escribe pruebas_wms/autoprueba.js antes de cada subida. No va en git: cambia en cada subida.\n' +
    '// Dice de cuándo es este código: «Mantenimiento» (Centro de mando) lo enseña como la versión que corre su reloj, y con un\n' +
    '// sello distinto del último que probó, la autoprueba del clon corre todas sus pruebas sobre este código.\n' +
    "var WMS_SELLO = '" + sello + "';\n");
  if (fs.existsSync(SELLO_VIEJO)) fs.unlinkSync(SELLO_VIEJO);     // el de antes: si se quedara, subiría al clon un archivo que ya nadie lee
  console.log('sello: ' + sello);
  return sello;
}

function resultados() {
  if (!fs.existsSync(CARPETA)) return [];
  return fs.readdirSync(CARPETA).filter((n) => /^resultado_.*\.json$/.test(n)).sort().map((nombre) => {
    try { return Object.assign({ archivo: nombre }, JSON.parse(fs.readFileSync(path.join(CARPETA, nombre), 'utf8'))); } catch (e) { return null; }   // Drive lo está bajando
  }).filter(Boolean);
}

function mostrar(r) {
  console.log('\n── Prueba ' + r.prueba + ' · ' + (r.mal ? r.mal + ' MAL' : 'todo OK') + ' · bien ' + r.bien + ' · sin dato ' + r.sin_dato + ' · ' + Math.round(r.ms / 1000) + ' s' +
    (r.intento > 1 ? ' · intento ' + r.intento : '') + ' ──');
  console.log('   corrida ' + r.corrida + ' · sello «' + r.sello + '»' + (r.pedido ? ' · pedido ' + r.pedido : '') +
    (r.reloj_en_vacio_ms ? ' · el reloj en vacío tarda ' + r.reloj_en_vacio_ms + ' ms' : ''));
  (r.renglones || []).forEach((l) => console.log('   ' + l));
}

function pedir(argumentos) {
  const ahora_ = argumentos.indexOf('--ahora') >= 0, pruebas = argumentos.filter((a) => a !== '--ahora');
  const lista = pruebas.length ? pruebas : PRUEBAS.slice();
  const malas = lista.filter((n) => PRUEBAS.indexOf(n) < 0);
  if (malas.length) { console.error('No existe la prueba ' + malas.join(', ') + '. Las que hay: ' + PRUEBAS.join(', ') + '.'); process.exit(1); }
  if (!fs.existsSync(CARPETA)) { console.error('No está la carpeta de la autoprueba en Drive (' + CARPETA + '). Se crea al instalar su reloj desde el menú del libro del clon.'); process.exit(1); }
  const id = 'p' + ahora().replace(/[- :]/g, '');
  fs.writeFileSync(path.join(CARPETA, 'pedido.json'), JSON.stringify(ahora_ ? { id, pruebas: lista, ahora: true } : { id, pruebas: lista }));
  console.log('pedido: ' + id + ' · pruebas: ' + lista.join(', '));
  const pesadas = lista.filter((n) => PESADAS.indexOf(n) >= 0);
  if (pesadas.length && ahora_) console.log('OJO: ' + pesadas.join(' y ') + ' le piden reportes pesados al SIC y van a correr AHORA. Eso solo se hace con orden de la dirección.');
  else if (pesadas.length && deDia()) console.log(pesadas.join(' y ') + ' le piden reportes pesados al SIC: esperan en el clon hasta las 7 p. m. y corren solas.');
  return id;
}

async function esperar(args) {
  const i = args.indexOf('--pedido'), j = args.indexOf('--minutos');
  const pedido = i >= 0 ? String(args[i + 1] || '') : '', minutos = j >= 0 ? Number(args[j + 1]) || 25 : 25;
  const sello = pedido ? '' : selloEscrito();
  if (!pedido && !sello) { console.error('No hay sello (WMS_Sello.js) ni --pedido: no sé qué esperar.'); process.exit(1); }
  const k = args.indexOf('--pruebas');
  // De día, sin que se diga otra cosa, solo se esperan las ligeras: las pesadas no van a correr hasta las 7 p. m.
  const quiero = k >= 0 ? String(args[k + 1] || '').split(',').filter(Boolean) : PRUEBAS.filter((n) => !(deDia() && PESADAS.indexOf(n) >= 0));
  const despues = k >= 0 ? [] : PRUEBAS.filter((n) => quiero.indexOf(n) < 0);
  if (despues.length) console.log(despues.join(' y ') + ' corren después de las 7 p. m. (regla de la dirección). Para leerlas: node pruebas_wms/autoprueba.js esperar --pruebas ' + despues.join(','));
  console.log('espero ' + (pedido ? 'el pedido ' + pedido : 'el sello «' + sello + '»') + ' · pruebas: ' + quiero.join(', ') + ' · hasta ' + minutos + ' minutos · ' + ahora());
  const fin = Date.now() + minutos * 60000, vistos = {};
  while (Date.now() < fin) {
    resultados().filter((r) => (pedido ? r.pedido === pedido : (r.sello === sello && !r.pedido))).forEach((r) => {
      if (!vistos[r.prueba] || vistos[r.prueba].archivo < r.archivo) { if (!vistos[r.prueba] || vistos[r.prueba].archivo !== r.archivo) mostrar(r); vistos[r.prueba] = r; }
    });
    if (quiero.every((n) => vistos[n])) {
      const mal = quiero.reduce((s, n) => s + vistos[n].mal, 0);
      const sinDato = quiero.reduce((s, n) => s + (vistos[n].sin_dato || 0), 0);
      console.log('\n' + (mal ? 'AUTOPRUEBA: ' + mal + ' MAL. NO PUBLICAR.' : 'AUTOPRUEBA: todo OK (' + quiero.map((n) => n + ' ' + vistos[n].bien).join(', ') + '). ' + ahora()));
      // La regla de la dirección (01/12/2026): si falta un dato en algo cuyo código cambió en esa subida, no se publica.
      if (!mal && sinDato) console.log('OJO: ' + sinDato + ' «sin dato». Si alguno es de algo cuyo código cambió en esta subida, NO PUBLICAR.');
      if (!mal && despues.length) console.log('OJO: faltan ' + despues.join(' y ') + '. Si esta subida cambió algo que ellas prueban, NO PUBLICAR hasta leerlas.');
      process.exit(mal ? 1 : 0);
    }
    await espera(15000);
  }
  console.log('\nAUTOPRUEBA: no llegaron a tiempo ' + quiero.filter((n) => !vistos[n]).join(', ') + '. ' + ahora());
  process.exit(2);
}

const [orden, ...resto] = process.argv.slice(2);
if (orden === 'sellar') sellar();
else if (orden === 'pedir') pedir(resto);
else if (orden === 'esperar') esperar(resto);
else if (orden === 'ver') {
  const r = resultados();
  if (!r.length) console.log(fs.existsSync(CARPETA) ? 'Todavía no hay resultados en ' + CARPETA : 'No está la carpeta ' + CARPETA + ' (se crea al instalar el reloj de la autoprueba).');
  const ultima = r.length ? r[r.length - 1].corrida : '';
  r.filter((x) => x.corrida === ultima).forEach(mostrar);
} else {
  console.log('Uso: node pruebas_wms/autoprueba.js sellar | pedir [S E M F G] [--ahora] | esperar [--pedido X] [--pruebas E,F] [--minutos N] | ver');
  process.exit(orden ? 1 : 0);
}
