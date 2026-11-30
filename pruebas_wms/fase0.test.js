/**
 * fase0.test.js — Fase 0, primera tanda (26/11/2026): cerrar la puerta del servidor.
 *
 * En Apps Script, toda función de nivel superior cuyo nombre no termina en «_» se puede llamar desde el navegador, con sesión
 * o sin ella. Esta tanda vuelve privadas las más peligrosas y les pone guardia a las que tienen que seguir públicas porque
 * un disparador o el menú del libro las buscan por su nombre.
 *
 *   node --test pruebas_wms/fase0.test.js
 */
const { test } = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { crearGas } = require('./gas_falso');

// WMS_DIR: las mismas pruebas sobre otra carpeta (el paquete del original, antes de subirlo).
const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.join(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const PAGINAS = fs.readdirSync(WMS).filter((f) => f.endsWith('.html')).sort();

/** Solo las guardias, sin el resto del WMS. */
function soloGuardias() {
  return crearGas({ archivos: ['Guardias.js'] });
}

/** El servidor entero, como lo carga Apps Script: todos sus archivos. */
function servidor() {
  const gas = crearGas({ archivos: SERVIDOR });
  // Los usuarios, inventados: desde la tanda 2 la sesión se comprueba contra esta hoja en cada llamada.
  gas.hoja('WMS_Usuarios', [['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'],
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101,202,203', 'ADMIN', true, '', ''],
    ['7', 'Almacén de Prueba', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'recepcion,conteo', '']]);
  return gas;
}

/** Una sesión viva en la caché del script, como la deja el acceso al entrar. */
function sesion(gas, datos) {
  const token = gas.ctx.Utilities.getUuid();
  // Qué puede ver lo decide la hoja de usuarios, no lo guardado al entrar (tanda 2): sin montos es el usuario 7 (ALMACEN);
  // con montos, el 1 (ADMIN).
  const id = (datos && datos.id) || (datos && datos.verMoneda ? '1' : '7');
  gas.ctx.CacheService.getScriptCache().put('wms_tok_' + token, JSON.stringify({ id: id, verMoneda: false, verIA: false, almacenes: [] }), 21600);
  return token;
}

/** La interfaz del libro, de mentira: lo que hay cuando se corre desde el menú. `respuesta` es lo que contesta la persona. */
function conMenu(gas, respuesta) {
  const visto = { avisos: [], menu: [] };
  const ui = {
    ButtonSet: { YES_NO: 'YES_NO', OK: 'OK' }, Button: { YES: 'YES', NO: 'NO', OK: 'OK' },
    alert: (...a) => { visto.avisos.push(a.filter((x) => typeof x === 'string').join(' · ')); return respuesta || 'NO'; },
    createMenu: () => { const m = { addItem: (texto, fn) => { visto.menu.push([texto, fn]); return m; }, addSeparator: () => m, addSubMenu: () => m, addToUi: () => {} }; return m; },
  };
  gas.ctx.SpreadsheetApp.getUi = () => ui;
  return visto;
}

/** Un disparador de mentira instalado en el proyecto, que apunta a `funcion`. */
function disparador(gas, funcion) {
  return gas.ctx.ScriptApp.newTrigger(funcion).timeBased().everyMinutes(5).create();
}

// ── Las guardias ─────────────────────────────────────────────────────────────

test('_esDisparoReal_: pasa el disparador de verdad de esa función, y nadie más', () => {
  const gas = soloGuardias(), es = gas.ctx._esDisparoReal_;
  const suyo = disparador(gas, 'exportarInstantaneaADrive'), ajeno = disparador(gas, 'otraFuncion');
  assert.strictEqual(es(undefined, 'exportarInstantaneaADrive'), false, 'sin sobre: así llama el navegador');
  assert.strictEqual(es({}, 'exportarInstantaneaADrive'), false, 'un sobre vacío');
  assert.strictEqual(es('trg-123', 'exportarInstantaneaADrive'), false, 'un texto no es un sobre');
  assert.strictEqual(es({ triggerUid: 'inventado' }, 'exportarInstantaneaADrive'), false, 'un número de disparador inventado');
  assert.strictEqual(es({ triggerUid: ajeno.getUniqueId() }, 'exportarInstantaneaADrive'), false, 'el disparador de otra función');
  assert.strictEqual(es({ triggerUid: suyo.getUniqueId() }, 'exportarInstantaneaADrive'), true, 'su disparador');
  assert.strictEqual(es({ triggerUid: suyo.getUniqueId() }), true, 'sin decir la función, basta que el disparador exista');
});

test('_esDisparoReal_ donde el proyecto no deja mirar sus disparadores (el original): por el sobre', () => {
  const gas = soloGuardias(), es = gas.ctx._esDisparoReal_;
  gas.sinPermisoDeDisparadores = true;
  const FULL = gas.ctx.ScriptApp.AuthMode.FULL;
  assert.strictEqual(es({ triggerUid: 'trg-1', authMode: FULL }, 'exportarInstantaneaADrive'), true, 'el sobre de un disparador de verdad');
  // Lo que un navegador puede mandar: textos, números, listas y objetos simples. Ninguno pasa.
  for (const falso of ['FULL', 1, true, ['FULL'], {}, { toString: 'FULL' }, { valueOf: 'FULL', name: 'FULL' }, null, undefined]) {
    assert.strictEqual(es({ triggerUid: 'trg-1', authMode: falso }, 'exportarInstantaneaADrive'), false, 'authMode = ' + JSON.stringify(falso));
  }
  assert.strictEqual(es({ authMode: FULL }, 'exportarInstantaneaADrive'), false, 'sin número de disparador tampoco');
});

test('_esMenuDelLibro_: solo donde hay interfaz del libro', () => {
  const gas = soloGuardias();
  assert.strictEqual(gas.ctx._esMenuDelLibro_(), false, 'desde el web app (y desde un disparador) no hay interfaz: getUi() lanza');
  gas.ctx.SpreadsheetApp.getUi = () => ({});
  assert.strictEqual(gas.ctx._esMenuDelLibro_(), true, 'desde el menú o el editor del libro');
});

// ── Lo que el navegador ya no puede llamar ───────────────────────────────────

test('las funciones de la tabla ya no existen con su nombre de antes: solo la privada', () => {
  const gas = servidor();
  const tabla = ['ejecutarConsultaSQL', 'getDbConfig', 'exportarInstantanea', 'exportarHoja', 'getEmailsPorAlmacen', 'sincronizarMaestrosDesdeSQL']
    .concat(SERVIDOR.includes('Setup_Conexion.js') ? ['configurarConexionSIC'] : []);    // Setup_Conexion.js no se versiona
  for (const nombre of tabla) {
    assert.strictEqual(typeof gas.ctx[nombre], 'undefined', nombre + ': el navegador ya no la encuentra');
    assert.strictEqual(typeof gas.ctx[nombre + '_'], 'function', nombre + '_: sigue existiendo para el servidor');
  }
});

test('de las getReporte*, la única pública es la puerta', () => {
  const gas = servidor();
  const funciones = Object.keys(gas.ctx).filter((k) => typeof gas.ctx[k] === 'function');
  assert.deepStrictEqual(funciones.filter((n) => n.startsWith('getReporte') && !n.endsWith('_')), ['getReporteSeguro']);
  const privadas = funciones.filter((n) => /^getReporte.*_$/.test(n));
  assert.strictEqual(privadas.length, 34, 'los 34 reportes son privados');
  // Cada nombre de la lista de permitidos tiene su función privada: ningún reporte se quedó sin puerta.
  const lista = Object.keys(gas.correr('_REPORTES_PERMITIDOS'));
  assert.strictEqual(lista.length, 32, 'los 31 del Centro de Reportes y el Kárdex');
  for (const nombre of lista) assert.strictEqual(typeof gas.ctx[nombre + '_'], 'function', nombre);
});

test('ninguna página nombra las funciones de la tabla ni llama directo a un reporte', () => {
  const tabla = ['ejecutarConsultaSQL', 'getDbConfig', 'exportarInstantanea', 'exportarHoja', 'getEmailsPorAlmacen', 'sincronizarMaestrosDesdeSQL', 'configurarConexionSIC'];
  const directas = new Set();
  for (const pagina of PAGINAS) {
    const texto = fs.readFileSync(path.join(WMS, pagina), 'utf8');
    for (const nombre of tabla) assert.ok(!new RegExp('(?<![A-Za-z0-9_$])' + nombre + '(?![A-Za-z0-9_$])').test(texto), pagina + ' nombra ' + nombre);
    for (const m of texto.matchAll(/runGoogleScript\(\s*'(getReporte[A-Za-z0-9_]*)'/g)) directas.add(m[1]);
    assert.ok(!/google\.script\.run[^;]*\.getReporte/.test(texto), pagina + ' llama a un reporte con google.script.run');
  }
  assert.deepStrictEqual([...directas], ['getReporteSeguro'], 'el navegador solo llama a la puerta');
});

// ── La puerta de los reportes ────────────────────────────────────────────────

test('getReporteSeguro no contesta sin una sesión viva', () => {
  const gas = servidor();
  let llamadas = 0;
  gas.ctx.getReporteStock_ = () => { llamadas++; return { data: [{ SKU: 'A' }] }; };
  const VENCIDA = /Tu sesión venció\. Vuelve a entrar\./;
  assert.throws(() => gas.ctx.getReporteSeguro('getReporteStock', {}), VENCIDA, 'sin token');
  assert.throws(() => gas.ctx.getReporteSeguro('getReporteStock', {}, ''), VENCIDA, 'con el token vacío');
  assert.throws(() => gas.ctx.getReporteSeguro('getReporteStock', {}, 'cualquier-cosa'), VENCIDA, 'con un texto que no es un token');
  assert.throws(() => gas.ctx.getReporteSeguro('getReporteStock', {}, gas.ctx.Utilities.getUuid()), VENCIDA, 'con un token bien formado que nadie abrió');
  const token = sesion(gas);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(gas.ctx.getReporteSeguro('getReporteStock', {}, token))), { data: [{ SKU: 'A' }] }, 'con sesión, contesta');
  gas.reloj = () => Date.now() + 6 * 3600 * 1000 + 1000;                 // seis horas después, la sesión ya no está
  assert.throws(() => gas.ctx.getReporteSeguro('getReporteStock', {}, token), VENCIDA, 'pasadas las seis horas');
  assert.strictEqual(llamadas, 1, 'sin sesión el reporte ni siquiera se calcula');
});

test('getReporteSeguro solo abre los reportes de la lista, por el nombre que manda el navegador', () => {
  const gas = servidor(), token = sesion(gas);
  gas.ctx.getReporteStock_ = () => ({ data: [] });
  const NO = /Reporte no permitido/;
  for (const nombre of ['getReporteStock_', 'ejecutarConsultaSQL', 'ejecutarConsultaSQL_', 'getDbConfig', 'exportarInstantanea', 'getReporteTransitoGlobal',
    'getReporteAuditoriaRecepciones', 'constructor', 'toString', '__proto__', 'hasOwnProperty', '', null, undefined]) {
    assert.throws(() => gas.ctx.getReporteSeguro(nombre, {}, token), NO, 'no abre «' + nombre + '»');
  }
  assert.doesNotThrow(() => gas.ctx.getReporteSeguro('getReporteStock', {}, token));
});

test('getReporteSeguro le quita los montos a quien no los puede ver, y solo a él', () => {
  const gas = servidor();
  gas.ctx.getReporteStock_ = () => ({ kpis: { 'Unidades': 3, 'Valor RD$': 1500 }, data: [{ SKU: 'A', CANTIDAD: 3, COSTO: 500, VALOR_RD: 1500 }] });
  const sin = JSON.parse(JSON.stringify(gas.ctx.getReporteSeguro('getReporteStock', {}, sesion(gas, { verMoneda: false }))));
  assert.deepStrictEqual(sin, { kpis: { 'Unidades': 3, 'Valor RD$': '🔒' }, data: [{ SKU: 'A', CANTIDAD: 3 }] }, 'sin permiso de montos: ni costo ni valor');
  const con = JSON.parse(JSON.stringify(gas.ctx.getReporteSeguro('getReporteStock', {}, sesion(gas, { verMoneda: true }))));
  assert.deepStrictEqual(con.data[0], { SKU: 'A', CANTIDAD: 3, COSTO: 500, VALOR_RD: 1500 }, 'con permiso: completo');
});

test('getReporteSeguro: quién ve montos lo dice la hoja, y un usuario desactivado en «Usuarios y roles» deja de recibir reportes al instante', () => {
  const gas = servidor();
  gas.ctx.getReporteStock_ = () => ({ kpis: { 'Valor RD$': 1500 }, data: [{ SKU: 'A', COSTO: 500 }] });
  const pedir = (t) => JSON.parse(JSON.stringify(gas.ctx.getReporteSeguro('getReporteStock', {}, t)));
  const t = sesion(gas);                       // el usuario 7, de almacén: sin montos
  assert.deepStrictEqual(pedir(t).data, [{ SKU: 'A' }]);
  const fila = gas.hojas.get('WMS_Usuarios').v.find((r) => String(r[0]) === '7');
  // Desde el 30/11/2026 la hoja se relee como mucho cada 30 segundos por persona; guardar en «Usuarios y roles» mueve un
  // sello y el cambio vale en la llamada siguiente, sin volver a entrar.
  fila[4] = 'GERENCIA';
  assert.deepStrictEqual(pedir(t).data, [{ SKU: 'A' }], 'un cambio hecho a mano en la hoja todavía no vale (30 segundos como mucho)');
  gas.ctx._sesionInvalidar_();
  assert.deepStrictEqual(pedir(t).data, [{ SKU: 'A', COSTO: 500 }], 'guardado desde «Usuarios y roles»: vale ya');
  fila[5] = false;                              // lo desactivan
  gas.ctx._sesionInvalidar_();
  assert.throws(() => pedir(t), /Tu sesión venció\. Vuelve a entrar\./, 'desactivado: ni un reporte más');
  fila[5] = true;
  gas.ctx._sesionInvalidar_();
  assert.throws(() => pedir(t), /Tu sesión venció\. Vuelve a entrar\./, 'aunque lo reactiven, tiene que volver a entrar: su sesión se borró');
});

test('el Kárdex entra por la puerta con sus cuatro datos en un objeto, y el servidor lo sigue llamando con los cuatro sueltos', () => {
  const gas = servidor(), token = sesion(gas), consultas = [];
  gas.sql = (sql) => { consultas.push(sql); return []; };
  gas.props.set('WS_URL_DPE', 'http://sic.invalid/servicio.asmx');
  gas.props.set('WS_URL_SIC', 'http://sic.invalid/servicio.asmx');
  assert.throws(() => gas.ctx.getReporteSeguro('getReporteKardex', { sku: 'ZZ-PRUEBA-1', suc: '202', ini: '2026-01-01', fin: '2026-01-31' }), /Tu sesión venció/, 'sin sesión, tampoco el Kárdex');
  const r = gas.ctx.getReporteSeguro('getReporteKardex', { sku: 'ZZ-PRUEBA-1', suc: '202', ini: '2026-01-01', fin: '2026-01-31' }, token);
  assert.ok(r && Array.isArray(r.movimientos), 'devuelve el Kárdex');
  const porPuerta = consultas.join('\n');
  assert.ok(porPuerta.includes('ZZ-PRUEBA-1') && porPuerta.includes('202') && porPuerta.includes('2026-01-01') && porPuerta.includes('2026-01-31'), 'con el producto, el almacén y las fechas que se pidieron');
  consultas.length = 0;
  const directo = gas.ctx.getReporteKardex_('ZZ-PRUEBA-1', '202', '2026-01-01', '2026-01-31');
  assert.ok(Array.isArray(directo.movimientos) && consultas.join('\n') === porPuerta, 'llamado por el servidor con los cuatro datos, hace las mismas consultas');
});

// ── Las que siguen públicas, con su guardia ──────────────────────────────────

test('exportarInstantaneaADrive: solo la corre su disparador, o alguien a mano desde el libro', () => {
  const gas = servidor();
  const SOLO = /Solo la corre su disparador\./, PASO = /Falta la propiedad EXPORT_FOLDER_ID/;     // sin carpeta: si llega ahí, pasó la guardia
  assert.throws(() => gas.ctx.exportarInstantaneaADrive(), SOLO, 'desde el navegador, sin nada');
  assert.throws(() => gas.ctx.exportarInstantaneaADrive({ triggerUid: 'inventado', authMode: 'FULL' }), SOLO, 'desde el navegador, con un sobre inventado');
  const ajeno = disparador(gas, 'mandoCargarPublicacion');
  assert.throws(() => gas.ctx.exportarInstantaneaADrive({ triggerUid: ajeno.getUniqueId() }), SOLO, 'con el disparador de otra función');
  const suyo = disparador(gas, 'exportarInstantaneaADrive');
  assert.throws(() => gas.ctx.exportarInstantaneaADrive({ triggerUid: suyo.getUniqueId() }), PASO, 'su disparador pasa la guardia');
  conMenu(gas);
  assert.throws(() => gas.ctx.exportarInstantaneaADrive(), PASO, 'a mano desde el libro, también');
});

test('exportarInstantaneaADrive en un proyecto que no deja mirar sus disparadores (el original)', () => {
  const gas = servidor();
  gas.sinPermisoDeDisparadores = true;
  assert.throws(() => gas.ctx.exportarInstantaneaADrive({ triggerUid: 'trg-1', authMode: 'FULL' }), /Solo la corre su disparador\./, 'un sobre de navegador no pasa');
  assert.throws(() => gas.ctx.exportarInstantaneaADrive({ triggerUid: 'trg-1', authMode: gas.ctx.ScriptApp.AuthMode.FULL }), /Falta la propiedad EXPORT_FOLDER_ID/, 'el sobre de un disparador de verdad pasa');
});

test('el menú del libro: sincronizar maestros y configurar la conexión no corren fuera del libro', () => {
  const gas = servidor();
  let sincronizo = 0, configuro = 0;
  gas.ctx.sincronizarMaestrosDesdeSQL_ = () => { sincronizo++; return 'ok'; };
  gas.ctx.configurarConexionSIC_ = () => { configuro++; return true; };
  gas.ctx.crearEstructuraBaseDatos_ = () => 'ok';
  const FUERA = /Solo desde el menú del libro\./;
  assert.throws(() => gas.ctx.wrapperSincronizacionSQL(), FUERA, 'la sincronización, desde el navegador');
  assert.throws(() => gas.ctx.menuConfigurarConexionSIC(), FUERA, 'la conexión, desde el navegador');
  assert.deepStrictEqual([sincronizo, configuro], [0, 0], 'ninguna de las dos hizo nada');
  // Desde el libro, y contestando que no: tampoco corren.
  let visto = conMenu(gas, 'NO');
  gas.ctx.wrapperSincronizacionSQL();
  gas.ctx.menuConfigurarConexionSIC();
  assert.deepStrictEqual([sincronizo, configuro, visto.avisos.length], [0, 0, 2], 'preguntan antes, y con un «no» no hacen nada');
  // Contestando que sí.
  visto = conMenu(gas, 'YES');
  gas.ctx.wrapperSincronizacionSQL();
  gas.ctx.menuConfigurarConexionSIC();
  assert.deepStrictEqual([sincronizo, configuro], [1, 1], 'con un «sí», corren una vez cada una');
  // El menú trae la entrada nueva.
  gas.ctx.onOpen();
  assert.ok(visto.menu.some(([texto, fn]) => fn === 'menuConfigurarConexionSIC' && /Configurar conexión SIC/.test(texto)), 'el menú tiene «Configurar conexión SIC»');
  assert.ok(visto.menu.some(([, fn]) => fn === 'wrapperSincronizacionSQL'), 'y sigue teniendo la sincronización');
});

/**
 * Corre el texto de la consola (el que se pega dentro del clon: planificacion/fase-0/tanda-1-prueba-en-el-clon.md) como lo
 * haría el navegador: con un google.script.run que solo ofrece las funciones públicas del servidor. Devuelve lo que imprime.
 */
function correrConsola(gas, documento, deLaPagina) {
  const doc = fs.readFileSync(path.join(__dirname, '..', 'planificacion', 'fase-0', documento || 'tanda-1-prueba-en-el-clon.md'), 'utf8');
  const bloque = /```js\r?\n([\s\S]*?)```/.exec(doc);
  assert.ok(bloque, 'el documento de la prueba trae el texto de la consola');
  const publicas = gas ? gas.correr('Object.getOwnPropertyNames(globalThis).filter(function (n) { return typeof globalThis[n] === "function" && !/_$/.test(n); })') : [];
  const corredor = (ok, mal) => {
    const o = { withSuccessHandler: (f) => corredor(f, mal), withFailureHandler: (f) => corredor(ok, f) };
    publicas.forEach((n) => {
      o[n] = (...args) => setTimeout(() => {
        try { const r = gas.ctx[n](...JSON.parse(JSON.stringify(args))); if (ok) ok(r === undefined ? null : JSON.parse(JSON.stringify(r))); }
        catch (e) { if (mal) mal(e); }
      }, 0);
    });
    return o;
  };
  return new Promise((listo) => {
    const caja = Object.assign({ console: { log: (t) => listo(String(t)) }, setTimeout, clearTimeout, Date, Promise }, deLaPagina || {});
    if (gas) caja.google = { script: { run: corredor(null, null) } };
    vm.runInContext(bloque[1], vm.createContext(caja));
  });
}

test('el texto de la consola da todo OK contra este servidor, delata una puerta abierta y avisa si se pega en el marco equivocado', async () => {
  const bien = await correrConsola(servidor());
  assert.match(bien, /FIN · 31 pruebas · todas OK/);
  assert.ok(!/^MAL/m.test(bien), 'ningún renglón MAL');
  assert.ok(!/ws-|http/i.test(bien), 'no imprime ningún dato del servidor: solo si existe, si contestó o cómo la rechazó');
  // Con dos puertas abiertas a propósito, lo dice.
  const abierto = servidor();
  abierto.correr('function getDbConfig() { return { url: "ws-de-mentira" }; } function getReporteKardexSemanal() { return {}; }');
  const mal = await correrConsola(abierto);
  assert.match(mal, /^MAL  getDbConfig → CONTESTÓ \(object\)$/m);
  assert.match(mal, /^MAL  getReporteKardexSemanal → CONTESTÓ \(object\)$/m);
  assert.match(mal, /FIN · 31 pruebas · 2 MAL/);
  assert.ok(!/ws-de-mentira/.test(mal), 'ni siquiera entonces imprime lo que la función devolvió');
  // Pegado fuera del marco de la página (donde no existe google.script.run), no prueba nada y dice qué hacer.
  assert.match(await correrConsola(null), /^AQUÍ NO\. .*userHtmlFrame/);
});

test('tanda 2: el texto de la consola de los bloques B y C da todo OK contra este servidor, y delata lo que se abra', async () => {
  const DOC = 'tanda-2-prueba-en-el-clon.md';
  const bien = await correrConsola(servidor(), DOC);
  assert.match(bien, /FIN · 54 pruebas · todas OK/, bien.split('\n').filter((l) => /^MAL/.test(l)).join(' | '));
  assert.ok(!/^MAL/m.test(bien), 'ningún renglón MAL');
  // Una interna que vuelve a ser pública y una puerta que deja de pedir sesión: las dos se notan.
  const abierto = servidor();
  abierto.correr('function getWmsSheet() { return {}; } function obtenerMisConteos(token, u, a, f) { return []; }');
  const mal = await correrConsola(abierto, DOC);
  assert.match(mal, /^MAL  getWmsSheet → CONTESTÓ \(object\)$/m);
  assert.match(mal, /^MAL  Mis tareas, sin sesión → CONTESTÓ \(object\)$/m);
  assert.match(mal, /^MAL  Mis tareas, con una sesión inventada → CONTESTÓ \(object\)$/m);
  assert.match(mal, /FIN · 54 pruebas · 3 MAL/);
  // Sin sesión, ninguna puerta escribió nada: ni un conteo ni un correo.
  const limpio = servidor();
  await correrConsola(limpio, DOC);
  assert.deepStrictEqual(limpio.correos, [], 'ningún correo');
  assert.ok(!limpio.hojas.has('WMS_Conteos_Header') || limpio.hojas.get('WMS_Conteos_Header').v.length <= 1, 'ningún conteo creado');
});

test('tanda 2, C6: el texto de la consola del conteo da todo OK, delata una puerta abierta y, aun con todas abiertas, no toca nada', async () => {
  const DOC = 'tanda-2-c6-prueba-en-el-clon.md';
  const CONTEO = ['obtenerDetalleConteo', 'getEstadoLogistico', 'getHeaderInfoRapido', 'guardarAvanceConteo', 'registrarImpresionConteo',
    'agregarProductoExtraConteo', 'calcularDiferencias', 'guardarYFinalizar', 'cerrarConRecuento', 'cerrarConAjuste', 'guardarReferenciaSIC',
    'cancelarConteo', 'enviarHojaConteoManual'];
  const bien = await correrConsola(servidor(), DOC);
  assert.match(bien, /FIN · 39 pruebas · todas OK/, bien.split('\n').filter((l) => /^MAL/.test(l)).join(' | '));
  assert.ok(!/^MAL/m.test(bien), 'ningún renglón MAL');
  CONTEO.forEach((n) => assert.match(bien, new RegExp('^OK   ' + n + '_ → no existe para el navegador$', 'm'), 'el trabajo de ' + n + ' es privado'));
  // Una puerta que deja de pedir sesión se nota en sus dos renglones.
  const abierto = servidor();
  abierto.correr('function cancelarConteo(token, conteoId, motivo, u) { return { success: false }; }');
  const mal = await correrConsola(abierto, DOC);
  assert.match(mal, /^MAL  cancelar un conteo, sin sesión → CONTESTÓ \(object\)$/m);
  assert.match(mal, /^MAL  cancelar un conteo, con una sesión inventada → CONTESTÓ \(object\)$/m);
  assert.match(mal, /FIN · 39 pruebas · 2 MAL/);
  // Lo peor que puede pasar: el clon con las trece puertas ABIERTAS (sin sesión, directo al trabajo). El texto las delata
  // todas y aun así no deja nada escrito ni manda un correo, porque todo va contra un conteo que no existe y sin datos.
  const sinPuertas = servidor();
  sinPuertas.hoja('WMS_Conteos_Header', [['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad', 'FechaCierre', 'MotivoCierre',
    'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID', 'EntradaERP_Datos', 'Estado_Logistica'],
    ['CIC-DE-VERDAD', '2026-11-30 08:00:00', 'CICLICO', 'Un conteo de verdad', '101', 'Conteo Iniciado', '7', 'Media', '', '', '', '', '', '', '', '', '']]);
  sinPuertas.hoja('WMS_Conteos_Detalle', [['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot', 'Costo_Snapshot', 'Conteo_Cajas',
    'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja', 'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'],
    ['d1', 'CIC-DE-VERDAD', "'A1", 'Producto de prueba', 'CAJAS', 0, 5, 10, '', 4, 0, '', 4, 1, -1, '[]', '']]);
  sinPuertas.correr(CONTEO.map((n) => 'function ' + n + '(token) { return ' + n + '_.apply(null, Array.prototype.slice.call(arguments, 1)); }').join('\n'));
  const foto = () => JSON.stringify([sinPuertas.hojas.get('WMS_Conteos_Header').v, sinPuertas.hojas.get('WMS_Conteos_Detalle').v]);
  const antes = foto();
  const peor = await correrConsola(sinPuertas, DOC);
  assert.match(peor, /FIN · 39 pruebas · 26 MAL/, 'las 26 llamadas quedan en MAL: ' + peor.split('\n').filter((l) => /^OK/.test(l) && !/no existe/.test(l)).join(' | '));
  assert.strictEqual(foto(), antes, 'ni una celda de los conteos cambió');
  assert.deepStrictEqual(sinPuertas.correos, [], 'ni salió ningún correo');
});

test('tanda 2, C7, C8 y C10: el texto de la consola del Monitor da todo OK, delata una puerta abierta y, aun con todas abiertas, no toca nada', async () => {
  const DOC = 'tanda-2-c7-prueba-en-el-clon.md';
  const PUERTAS = ['getTrazabilidadJerarquica', 'getDashboardCalidad', 'buscarProductosSQL', 'enviarKardexPDF', 'enviarReportePDF', 'enviarSeguimientoPDF',
    'exportarTablaExcel', 'exportarExcelSeguimientoInventario', 'exportarExcelSeguimientoDetalle', 'exportarExcelDevolucionesRetro', 'exportarExcelMovRetro',
    'exportarExcelNotasRetro', 'crearCiclicoDesdeConteosCierre', 'getFiltrosDisponibles', 'getProveedoresCache'];
  const bien = await correrConsola(servidor(), DOC);
  assert.match(bien, /FIN · 49 pruebas · todas OK/, bien.split('\n').filter((l) => /^MAL/.test(l)).join(' | '));
  assert.ok(!/^MAL/m.test(bien), 'ningún renglón MAL');
  PUERTAS.forEach((n) => assert.match(bien, new RegExp('^OK   ' + n + '_ → no existe para el navegador$', 'm'), 'el trabajo de ' + n + ' es privado'));
  ['formatMoney', 'formatMoney_', '_stripMoney', '_stripMoney_'].forEach((n) => assert.match(bien, new RegExp('^OK   ' + n + ' → no existe para el navegador$', 'm')));
  // Una puerta que deja de pedir sesión, y una interna que vuelve a ser pública: las dos se notan.
  const abierto = servidor();
  abierto.correr('function getProveedoresCache(token) { return []; } function formatMoney(n) { return String(n); }');
  const mal = await correrConsola(abierto, DOC);
  assert.match(mal, /^MAL  la lista de proveedores, sin sesión → CONTESTÓ \(object\)$/m);
  assert.match(mal, /^MAL  la lista de proveedores, con una sesión inventada → CONTESTÓ \(object\)$/m);
  assert.match(mal, /^MAL  formatMoney → CONTESTÓ \(string\)$/m);
  assert.match(mal, /FIN · 49 pruebas · 3 MAL/);
  // Lo peor que puede pasar: las quince puertas ABIERTAS (sin sesión, directo al trabajo). El texto las delata todas y aun
  // así no deja nada escrito ni manda un correo: va sin datos y sin correo de destino.
  const sinPuertas = servidor();
  sinPuertas.hoja('WMS_Conteos_Header', [['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado'],
    ['CIC-DE-VERDAD', '2026-11-30 08:00:00', 'Ciclico', 'Un conteo de verdad', '101', 'Abierto', '7']]);
  sinPuertas.hoja('WMS_Conteos_Detalle', [['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion']]);
  sinPuertas.correr(PUERTAS.map((n) => 'function ' + n + '(token) { try { return ' + n + '_.apply(null, Array.prototype.slice.call(arguments, 1)); } catch (e) { return { success: false, msg: String(e.message) }; } }').join('\n'));
  const hojasAntes = Array.from(sinPuertas.hojas.keys()).sort().join(','), antes = JSON.stringify(sinPuertas.hojas.get('WMS_Conteos_Header').v);
  const peor = await correrConsola(sinPuertas, DOC);
  assert.match(peor, /FIN · 49 pruebas · 30 MAL/, 'las 30 llamadas quedan en MAL: ' + peor.split('\n').filter((l) => /^OK/.test(l) && !/no existe/.test(l)).join(' | '));
  assert.strictEqual(JSON.stringify(sinPuertas.hojas.get('WMS_Conteos_Header').v), antes, 'ni un conteo nuevo');
  assert.strictEqual(Array.from(sinPuertas.hojas.keys()).sort().join(','), hojasAntes, 'ni una hoja nueva');
  assert.deepStrictEqual(sinPuertas.correos, [], 'ni salió ningún correo');
});

test('tanda 2, la sesión cada 30 segundos: el texto de la consola mide, dice qué llamadas releyeron la hoja y deja la sesión cerrada', async () => {
  const DOC = 'tanda-2-sesion-prueba-en-el-clon.md';
  const gas = servidor();
  const admin = sesion(gas, { id: '1' });
  const sale = await correrConsola(gas, DOC, { currentUser: { id: '1', token: admin } });
  assert.match(sale, /^FIN · todo OK · /m, sale);
  ['_sesionLeer_', '_sesionInvalidar_', '_sesionGuardada_', '_accesoUrl_'].forEach((n) => assert.match(sale, new RegExp('^OK   ' + n + ' → no existe para el navegador$', 'm')));
  const llamadas = sale.split('\n').filter((l) => /^     llamada \d: /.test(l));
  assert.strictEqual(llamadas.length, 6);
  assert.match(llamadas[0], /releyó la hoja de usuarios · pasos: cache \d+, abrir \d+, medidas \d+, leer \d+, usuario \d+, renovar \d+$/, 'la primera relee: la sesión recién guardada no traía a la persona');
  llamadas.slice(1).forEach((l) => assert.match(l, /con lo leído hace poco · pasos: cache \d+$/, 'las demás no vuelven a la hoja'));
  assert.match(sale, /^OK   de 6 llamadas seguidas, 5 no volvieron a la hoja de usuarios \(en el servidor, mediana \d+ ms\)$/m);
  assert.match(sale, /^OK   con la sesión cerrada en el servidor, esa misma llamada ya no contesta$/m);
  assert.strictEqual(gas.cache.has('wms_tok_' + admin), false, 'la sesión quedó cerrada de verdad');
  assert.ok(!/ws-|http|clave-de-prueba/i.test(sale), 'no imprime ningún dato del servidor');
  // Quien no es Admin no recibe la medida, y el texto lo dice en vez de dar todo por bueno.
  const gas2 = servidor();
  const almacen = sesion(gas2, { id: '7' });
  const otro = await correrConsola(gas2, DOC, { currentUser: { id: '7', token: almacen } });
  assert.match(otro, /no contestó: ¿entraste como Admin\?/);
  assert.match(otro, /^FIN · \d+ MAL · /m);
  // Sin nadie dentro, o fuera del marco de la página, no hace nada y dice qué hacer.
  assert.match(await correrConsola(servidor(), DOC, { currentUser: null }), /^Entra primero al WMS como Admin/);
  assert.match(await correrConsola(null, DOC), /^AQUÍ NO\. .*userHtmlFrame/);
});
