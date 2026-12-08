// ida_y_vuelta.js — «Quién responde» de punta a punta, en esta PC (M2, bloque 1, 02/12/2026).
//
//   node pruebas_wms/manual/ida_y_vuelta.js
//
// Las dos mitades se prueban cada una por su lado (mando.test.js y banco_mando.py). Aquí se prueban JUNTAS, con el código
// de verdad de las dos y los casos de verdad de hoy:
//
//   1. El WMS (en Node, con un Apps Script de mentira) recibe la tabla confirmada por la dirección —la misma función solo
//      del clon que se corre desde el menú del libro— y deja mando_wms.json, como lo hace su reloj.
//   2. El cierre (mando.py --salida <carpeta temporal>) lee ese archivo y publica centro_mando.json con el dueño de cada
//      caso. Lee la base del cierre y, si hay entradas que todavía no conoce, el SIC (solo lectura, con su freno).
//   3. El mismo WMS carga ese centro_mando.json, y «Repartir» y «Quién responde» enseñan lo que el cierre puso.
//
// No escribe en ninguna carpeta de Drive ni en el clon. La carpeta temporal trae casos de verdad: se borra al final.
// Aquí solo se dicen cuentas: ni documentos, ni productos, ni nombres. Los usuarios de la hoja son INVENTADOS (solo sus
// números son los de la tabla confirmada).
//
// No corre junto con una vuelta del cierre: si hay una en marcha (logs/ciclo.lock), espera a que termine.
'use strict';
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const { crearGas } = require('../gas_falso');

const RAIZ = path.resolve(__dirname, '..', '..');
const CLON = path.join(RAIZ, 'WMS - CLON');
const CIERRE = path.join(RAIZ, 'cierre_semanal');
const PYTHON = path.join(CIERRE, '.venv', 'Scripts', 'python.exe');
const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'CorreoAcceso', 'EmpleadoSIC', 'Nivel'];

let mal = 0, bien = 0;
function ver(ok, texto, detalle) {
  if (ok) bien++; else mal++;
  console.log((ok ? '  ok     ' : '  MAL    ') + texto + (ok || !detalle ? '' : ' · ' + detalle));
}
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const sinTildes = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase().trim();

/** El WMS en Node: los usuarios de la tabla confirmada (inventados, salvo el número) y una carpeta de Drive de mentira. */
function wms() {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Auditoria.js', 'Controller_Usuarios.js', 'Controller_Exportador.js', 'Controller_Mando.js'] });
  const u = (id, almacenes, rol) => [id, 'Persona de prueba ' + id, 'clave-de-prueba-' + id, almacenes, rol, true, 'conteo', '', '', '', ''];
  const hoja = gas.hoja('WMS_Usuarios', [CABECERA,
    u('1', '101,102,202,203', 'ADMIN'), u('2', '101,102,202,203', 'ADMIN'), u('5', '101,102', 'COMPRAS'), u('6', '101', 'ALMACEN'), u('7', '102', 'ALMACEN'),
    u('10', '101,102,202,203', 'GERENCIA'), u('32', '101,102,202,203', 'ALMACEN'), u('60', '203', 'COMPRAS'), u('2021', '202', 'ALMACEN'), u('2023', '202', 'COMPRAS'),
    u('2031', '203', 'ALMACEN'), u('2034', '203', 'GERENCIA'), u('A2', '102', 'GERENCIA'), u('A6', '101,102', 'COMPRAS'), u('A11', '202', 'GERENCIA')]);
  gas.props.set('WS_URL_DPE', 'ws-dpe');
  gas.props.set('WS_URL_SIC', 'ws-opt');
  const w = { gas, hoja, ahora: Date.now() };
  gas.reloj = () => w.ahora;
  gas.ctx.__ahora = () => w.ahora;
  gas.correr('_accesoAhora_ = function () { return __ahora(); };');
  gas.correr("WMS_SELLO = 'ida-y-vuelta'");
  const cache = gas.ctx.CacheService.getScriptCache();
  hoja.v.slice(1).forEach((f) => cache.put('wms_tok_t' + f[0], JSON.stringify({ id: String(f[0]), verMoneda: true, verIA: false, almacenes: [] }), 21600));
  const raiz = new gas.drive.Carpeta('WMS instantaneas', null);
  gas.props.set('EXPORT_FOLDER_ID', raiz.getId());
  w.carpeta = raiz.createFolder('centro_mando');
  w.c = (nombre, ...args) => { const r = gas.ctx[nombre](...args); return r === undefined || r === null ? null : JSON.parse(JSON.stringify(r)); };
  gas.correr(fs.readFileSync(path.join(CLON, 'Guardias.js'), 'utf8'));
  gas.correr(fs.readFileSync(path.join(CLON, 'Setup_Clon.js'), 'utf8'));
  gas.correr('_autopruebaEsElClon_ = function () { return true; };');
  return w;
}

async function sinVuelta() {
  const candado = path.join(CIERRE, 'logs', 'ciclo.lock');
  for (let i = 0; i < 240 && fs.existsSync(candado); i++) {
    if (i % 6 === 0) console.log('     (hay una vuelta del cierre corriendo: espero a que termine)');
    await espera(5000);
  }
  if (fs.existsSync(candado)) throw new Error('la vuelta del cierre no termina: no corro junto con ella');
}

(async function () {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ida-y-vuelta-'));
  try {
    // ── 1. El WMS deja su tabla ──
    console.log('== 1. El WMS deja la tabla de «Quién responde» ==');
    const w = wms();
    const texto = w.gas.ctx._clonResponsables_();
    ver(!/NO se pudieron|NO existen/.test(texto), 'la función solo del clon puso la tabla confirmada entera');
    const T = w.c('mandoTablas', 't1');
    ver(T.areas.length === 28 && T.config.length === 4 && T.sic.length === 9, 'siete áreas por cuatro almacenes, cuatro escaleras y nueve cruces con el SIC',
      [T.areas.length, T.config.length, T.sic.length].join(' · '));
    ver(T.cierre.pendiente === true && T.cierre.origen === 'prueba', 'queda por salir hacia el cierre, marcada como de prueba');
    const sale = w.gas.ctx._mandoWmsSacar_(false);
    ver(sale.ok === true && sale.nuevo === true, 'el reloj la deja en la carpeta (mando_wms.json)', String(sale.texto || ''));
    const archivo = w.carpeta.archivos().find((f) => f.getName() === 'mando_wms.json');
    const cuerpo = archivo ? archivo.getBlob().getDataAsString() : '';
    const mandado = cuerpo ? JSON.parse(cuerpo) : {};
    ver(!/Persona de prueba|clave-de-prueba/.test(cuerpo), 'el archivo no lleva nombres ni claves: las personas van por su número');
    // Desde la 4.5 (08/12/2026) el archivo lleva la fecha de la tanda de su capa («capa»), y el cierre la guarda en su base
    // (m2.parametro, capa «prueba»). La copia que lee aquí va sin ella, como la de un WMS de antes: así esta prueba no le
    // borra al clon la fecha que puso el Admin.
    ver(!!mandado.capa && mandado.capa.fecha_arranque === '', 'lleva la fecha de la tanda de su capa (este WMS de mentira no tiene ninguna)', JSON.stringify(mandado.capa));
    const sinCapa = Object.assign({}, mandado);
    delete sinCapa.capa;
    fs.writeFileSync(path.join(tmp, 'mando_wms.json'), JSON.stringify(sinCapa), 'utf8');

    // ── 2. El cierre la lee y publica ──
    console.log('== 2. El cierre la lee y le pone dueño a cada caso ==');
    await sinVuelta();
    const t0 = Date.now();
    const r = spawnSync(PYTHON, [path.join(CIERRE, 'mando.py'), '--salida', tmp], { cwd: CIERRE, encoding: 'utf8', timeout: 4 * 60 * 1000,
      env: Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8' }) });
    const dice = String(r.stdout || '').split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    ver(r.status === 0, 'mando.py --salida terminó bien (' + Math.round((Date.now() - t0) / 1000) + ' s)', 'código ' + r.status + ' · ' + (dice[dice.length - 1] || String(r.stderr || '').slice(-200)));
    const nota = /tabla del WMS de las \d\d:\d\d \(de prueba\): (\d+) casos con dueño y (\d+) sin dueño(.*)$/.exec(dice[dice.length - 1] || '');
    ver(!!nota, 'y dice con qué tabla trabajó y cuántos casos quedaron con dueño');
    if (nota) console.log('           ' + nota[1] + ' con dueño · ' + nota[2] + ' sin dueño' + nota[3]);
    const ruta = path.join(tmp, 'centro_mando.json');
    if (!fs.existsSync(ruta)) throw new Error('el cierre no dejó centro_mando.json');
    const publicado = fs.readFileSync(ruta, 'utf8'), d = JSON.parse(publicado);
    const R = d.responsables || {};
    ver(R.estado === 'ok' && R.origen === 'prueba' && R.generado_ms === mandado.generado_ms && R.generado === mandado.generado,
      'el archivo publicado dice que usó ESA tabla (la misma hora) y que es de prueba', JSON.stringify([R.estado, R.origen]));
    const vivos = d.casos.filter((c) => !c.en_espera_de), enEspera = d.casos.filter((c) => c.en_espera_de);
    // A quién le puede tocar un caso: a uno de los dueños de su área y almacén, o al nivel 4 de su almacén.
    const fila = {}, nivel4 = {};
    T.areas.forEach((a) => { fila[sinTildes(a.Area) + '|' + a.AlmacenID] = a; });
    T.config.forEach((c) => { nivel4[c.AlmacenID] = c.Nivel4; });
    let fuera = 0, sinFila = 0, sinSeguimiento = 0, nivelMal = 0, conDueno = 0;
    vivos.forEach((c) => {
      const alm = c.almacen === null || c.almacen === undefined ? '' : String(c.almacen), a = fila[sinTildes(c.area) + '|' + alm];
      if (!c.dueno) { if (a && (a.Dueno || a.DuenoSinRecepcion)) fuera++; else sinFila++; return; }
      conDueno++;
      if (!a || [a.Dueno, a.DuenoSinRecepcion, nivel4[alm]].filter(Boolean).indexOf(c.dueno) < 0) fuera++;
      if (a && a.Seguimiento && c.seguimiento !== a.Seguimiento) sinSeguimiento++;
      if (c.nivel_actual !== (c.dueno === nivel4[alm] ? 4 : 3)) nivelMal++;
      if (c.con_responsable !== true) fuera++;
    });
    ver(vivos.length > 0 && conDueno > 0, 'hay casos de hoy, y con dueño', vivos.length + ' vivos · ' + conDueno + ' con dueño');
    ver(fuera === 0, 'cada caso es de alguien de su área y su almacén (o del nivel 4 de ese almacén)', fuera + ' fuera de la tabla');
    ver(sinSeguimiento === 0, 'y lleva el seguimiento de su fila', sinSeguimiento + ' sin él');
    ver(nivelMal === 0, 'el nivel es 4 solo cuando el dueño es el nivel 4 del almacén', nivelMal + ' con otro nivel');
    ver(enEspera.every((c) => !c.dueno && !c.con_responsable), 'lo que espera una política no tiene dueño', String(enEspera.filter((c) => c.dueno).length));
    ver(nota && Number(nota[1]) === conDueno && Number(nota[2]) === vivos.length - conDueno && R.con_dueno === conDueno, 'las cuentas de la nota son las del archivo');
    ver(d.kpi_edificio.todos.con_responsable === conDueno, 'y el indicador «con responsable» se recontó con los dueños', d.kpi_edificio.todos.con_responsable + ' contra ' + conDueno);
    console.log('           ' + vivos.length + ' casos vivos · ' + conDueno + ' con dueño · ' + sinFila + ' sin fila en la tabla · ' + enEspera.length + ' en espera de política');

    // ── 3. El WMS carga lo publicado ──
    console.log('== 3. El WMS carga lo publicado y lo enseña ==');
    w.ahora = Date.now();
    w.carpeta.createFile('centro_mando.json', publicado, 'application/json');
    const carga = w.gas.ctx._mandoCargar_();
    ver(carga.ok === true && carga.nuevo === true, 'el cargador del WMS acepta el archivo del cierre', String(carga.texto || '').slice(0, 120));
    const p = w.c('mandoPortada', 't1', 'repartir');
    ver(p && p.ok === true && p.cuenta.abiertos === vivos.length, '«Repartir» trae los mismos casos', p && p.cuenta ? p.cuenta.abiertos + ' contra ' + vivos.length : 'sin portada');
    ver(p.cuenta.sin_dueno === vivos.length - conDueno, 'y la misma cuenta de casos sin dueño', p.cuenta.sin_dueno + ' contra ' + (vivos.length - conDueno));
    // Celda por celda: los dueños que enseña el WMS son los que puso el cierre. Un caso sin almacén no tiene celda: se cuenta aparte.
    const esperado = {}, conAlmacen = vivos.filter((c) => c.edificio !== 'sin');
    conAlmacen.forEach((c) => { const k = c.area + '|' + c.edificio; (esperado[k] = esperado[k] || new Set()); if (c.dueno) esperado[k].add(c.dueno); });
    ver(p.sinAlmacen === vivos.length - conAlmacen.length, 'los casos sin almacén se cuentan aparte', p.sinAlmacen + ' contra ' + (vivos.length - conAlmacen.length));
    const distintas = Object.keys(esperado).filter((k) => JSON.stringify((p.celdas[k] || {}).duenos || null) !== JSON.stringify(Array.from(esperado[k]).sort()));
    ver(distintas.length === 0 && Object.keys(p.celdas).length === Object.keys(esperado).length, 'cada celda dice quiénes son sus dueños, por su número (' + Object.keys(esperado).length + ' celdas)',
      distintas.length + ' celdas distintas');
    const C = w.c('mandoTablas', 't1').cierre;
    ver(C.pendiente === false && C.estado === 'ok' && C.usada === mandado.generado && C.usada_ms === mandado.generado_ms,
      '«Quién responde» dice que el cierre ya trabajó con la tabla que salió', JSON.stringify([C.pendiente, C.estado]));
    // Un encargado sigue sin ver ni dueños ni montos de más: su portada no cambia con el bloque 1.
    const enc = w.c('mandoPortada', 't2031');
    ver(enc && enc.ok === true && !/"dueno"|"seguimiento"/.test(JSON.stringify(enc)), 'a un encargado la portada no le trae dueños (actuar es del bloque 2)');
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  console.log('');
  if (mal) { console.log('IDA Y VUELTA: ' + mal + ' MAL de ' + (bien + mal) + ' comprobaciones'); process.exit(1); }
  console.log('IDA Y VUELTA BIEN: ' + bien + ' comprobaciones');
})().catch((e) => { console.error('ERROR: ' + e.message); process.exit(1); });
