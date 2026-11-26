// manual.test.js — El Manual de uso del WMS: el servidor (Controller_Manual.js), el contenido (View_Manual.html) y las fotos.
//
// Corre el servidor de verdad con un Apps Script de mentira (gas_falso.js) y una hoja de usuarios INVENTADA aquí: estas
// pruebas no cargan nunca la hoja real. Qué cuidan:
//   - cada quien ve las lecciones de las pantallas que su usuario puede abrir, y solo esas cuentan para su avance;
//   - el avance: ver otra vez no deshace lo aprendido, se guarda el mejor puntaje y cada puntaje es un intento;
//   - toda llamada pasa por la sesión: sin token, con token vencido o con el usuario apagado no entrega nada;
//   - las fotos solo salen si están en la lista de capturas; nunca otro archivo del proyecto;
//   - el manual nunca lee la columna de la clave;
//   - el avance del equipo, solo para quien administra;
//   - el contenido y el servidor dicen lo mismo: cada lección de la vista existe en el servidor y al revés, cada foto
//     usada tiene su archivo y sus marcas, y las marcas caben en la foto;
//   - la respuesta buena de los casos y de la prueba no cae siempre en el mismo lugar.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { crearGas } = require('./gas_falso');

const WMS = path.resolve(__dirname, '..', 'WMS - CLON');
// Lo que devuelve el WMS nace en otro contexto (vm): los dos lados se comparan por su contenido.
const plano = (v) => JSON.parse(JSON.stringify(v === undefined ? null : v));
const igual = (real, esperado, mensaje) => assert.deepStrictEqual(plano(real), plano(esperado), mensaje);
const CABECERA = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];
// Las lecciones que le tocan a cada quien, según sus pantallas y su rol.
const BASE = ['como-usar', 'idea', 'pantalla', 'entrar'], FIN = ['casos', 'prueba'];
const CONTEO = ['tareas', 'contar', 'nocuadra'];
const TODAS = BASE.concat(CONTEO, ['recibir', 'ciclico', 'logistica', 'cierre-compras', 'monitor'], FIN);           // todas las pantallas, rol ADMIN
const ALMACEN_TODO = BASE.concat(CONTEO, ['recibir', 'ciclico', 'logistica', 'monitor'], FIN);                     // todas las pantallas, rol ALMACEN
const DEL_7 = BASE.concat(CONTEO, ['recibir'], FIN);                                                               // recepción y conteo
const DEL_30 = BASE.concat(CONTEO, ['recibir', 'ciclico', 'logistica'], FIN);                                      // el respaldo del acceso
const DEL_21 = BASE.concat(['monitor'], FIN);                                                                      // dashboard y monitor
const SOLO_CONTEO = BASE.concat(CONTEO, FIN);
const SIN_PANTALLAS = BASE.concat(FIN);

/** Un WMS de mentira con usuarios inventados; `sesion(id)` deja un token como el que da el acceso. */
function wms() {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Controller_Manual.js'] });
  const hoja = gas.hoja('WMS_Usuarios', [
    CABECERA,
    ['7', 'Persona Siete', 'secreto-7', '101,102', 'ALMACEN', true, 'recepcion,conteo', 'siete@prueba.test'],
    ['ADM', 'Persona Admin', 'secreto-adm', '101,102,202,203', 'ADMIN', true, 'dashboard,recepcion,ciclico,conteo,monitor,logistica', 'adm@prueba.test'],
    ['21', 'Persona Compras', 'secreto-21', '101', 'COMPRAS', true, 'dashboard,monitor', 'compras@prueba.test'],
    ['9', 'Persona Apagada', 'secreto-9', '101', 'ALMACEN', false, 'recepcion,conteo', 'nueve@prueba.test'],
    ['30', 'Persona Sin Vistas', 'secreto-30', '202', 'ALMACEN', true, '', 'treinta@prueba.test'],
  ]);
  // Qué columnas de la hoja de usuarios lee el manual (para comprobar que nunca toca la de la clave, la 3).
  const leidas = [];
  const rango = hoja.getRange.bind(hoja), todo = hoja.getDataRange.bind(hoja);
  hoja.getRange = (f, c, nf, nc) => { leidas.push([c, c + (nc || 1) - 1]); return rango(f, c, nf, nc); };
  hoja.getDataRange = () => { leidas.push([1, hoja.getLastColumn()]); return todo(); };
  const sesion = (id) => { const t = 'wms_tok_prueba_' + id; gas.cache.set('wms_tok_' + t, JSON.stringify({ id: String(id) })); return t; };
  return { gas, hoja, leidas, sesion, c: gas.ctx };
}

// ── El contenido del manual (View_Manual.html) y las fotos, leídos una vez ──────────────────────────────────────
const vista = fs.readFileSync(path.join(WMS, 'View_Manual.html'), 'utf8');
const guion = (html) => (html.match(/<script>([\s\S]*?)<\/script>/g) || []).map((s) => s.replace(/^<script>|<\/script>$/g, '')).join('\n');
const motor = vm.runInNewContext(guion(vista) + '\n;VistaManual', { window: {}, console });
const datos = (archivo) => /<script[^>]*>([\s\S]*?)<\/script>/.exec(fs.readFileSync(path.join(WMS, archivo), 'utf8'))[1].trim();
const capturas = JSON.parse(datos('Manual_Capturas.html'));
const secciones = (vista.match(/<section class="mn-sec[^>]*>/g) || []).map((s) => ({
  id: /data-sec="([^"]+)"/.exec(s)[1], leccion: /data-leccion/.test(s), pagina: (/data-pagina="([^"]+)"/.exec(s) || [])[1] || '', roles: (/data-roles="([^"]+)"/.exec(s) || [])[1] || '' }));
const fotosUsadas = (vista.match(/FIG\('([a-z0-9_]+)'/g) || []).map((s) => /'([^']+)'/.exec(s)[1]);

// ── Puras del servidor ───────────────────────────────────────────────────────────────────────────────────────────
test('lecciones: cada quien ve las de las pantallas que puede abrir', () => {
  const { c } = wms();
  igual(c.manualLeccionesDe_(['recepcion', 'conteo'], 'ALMACEN').map((l) => l.id), DEL_7);
  igual(c.manualLeccionesDe_(['conteo'], 'ALMACEN').map((l) => l.id), SOLO_CONTEO);
  igual(c.manualLeccionesDe_(['recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'], 'ALMACEN').map((l) => l.id), ALMACEN_TODO);
  igual(c.manualLeccionesDe_(['dashboard', 'recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'], 'admin').map((l) => l.id), TODAS);
  igual(c.manualLeccionesDe_(['ciclico'], 'ALMACEN').map((l) => l.id), BASE.concat(['ciclico'], FIN));
  // El cierre de Compras pide la pantalla Y el rol
  igual(c.manualLeccionesDe_(['logistica'], 'COMPRAS').map((l) => l.id), BASE.concat(['logistica', 'cierre-compras'], FIN));
  igual(c.manualLeccionesDe_(['logistica'], 'ALMACEN').map((l) => l.id), BASE.concat(['logistica'], FIN));
  igual(c.manualLeccionesDe_(['conteo'], 'COMPRAS').map((l) => l.id), SOLO_CONTEO, 'el rol sin la pantalla no alcanza');
  igual(c.manualLeccionesDe_(['dashboard', 'monitor'], 'COMPRAS').map((l) => l.id), DEL_21);
  igual(c.manualLeccionesDe_([], '').map((l) => l.id), SIN_PANTALLAS);
  igual(c.manualLeccionesDe_(null, null).map((l) => l.id), SIN_PANTALLAS);
  igual(c.manualLeccionesDe_(['conteo'], 'ALMACEN')[4], { id: 'tareas', titulo: 'Mis tareas' }, 'solo sale el id y el título (ni la pantalla ni los roles)');
});

test('el avance del equipo lo ve solo quien administra', () => {
  const { c } = wms();
  assert.strictEqual(c.manualVeEquipo_('ADMIN'), true);
  assert.strictEqual(c.manualVeEquipo_('admin'), true);
  ['ALMACEN', 'COMPRAS', 'SUPERVISOR', '', null, undefined].forEach((r) => assert.strictEqual(c.manualVeEquipo_(r), false, String(r)));
});

test('avance: cuenta solo lo de la persona y solo sus lecciones', () => {
  const { c } = wms();
  const lec = c.manualLeccionesDe_(['conteo'], 'ALMACEN');
  const filas = [
    { UsuarioID: '7', Leccion: 'como-usar', Estado: 'hecha', Puntaje: '', Intentos: 0, Fecha: '2026-11-16 08:00:00' },
    { UsuarioID: 7, Leccion: 'idea', Estado: 'vista', Puntaje: '', Intentos: 0, Fecha: '2026-11-17 09:30:00' },
    { UsuarioID: '7', Leccion: 'prueba', Estado: 'hecha', Puntaje: 88, Intentos: 2, Fecha: '2026-11-18 10:00:00' },
    { UsuarioID: '7', Leccion: 'leccion-vieja', Estado: 'hecha', Puntaje: '', Intentos: 0, Fecha: '2026-11-10 10:00:00' },
    { UsuarioID: 'ADM', Leccion: 'idea', Estado: 'hecha', Puntaje: '', Intentos: 0, Fecha: '2026-11-18 11:00:00' },
  ];
  const a = c.manualAvance_(lec, filas, '7');
  assert.strictEqual(a.total, 9);
  assert.strictEqual(a.hechas, 2, 'una lección que ya no existe no cuenta, ni las de otra persona');
  assert.strictEqual(a.pct, 22);
  assert.strictEqual(a.siguiente, 'idea', 'la primera que no está hecha');
  assert.strictEqual(a.prueba, 88);
  assert.strictEqual(a.ultima, '2026-11-18');
  assert.strictEqual(a.porLeccion.idea.estado, 'vista');
  const vacio = c.manualAvance_(lec, [], '7');
  igual([vacio.total, vacio.hechas, vacio.pct, vacio.siguiente, vacio.prueba, vacio.ultima], [9, 0, 0, 'como-usar', null, '']);
  igual(c.manualAvance_([], filas, '7').pct, 0, 'sin lecciones no divide entre cero');
  assert.strictEqual(c.manualAvance_(lec, filas, ' adm ').hechas, 1, 'el usuario se compara sin espacios ni mayúsculas');
});

test('fila: ver otra vez no deshace lo aprendido, se guarda el mejor puntaje y cada puntaje es un intento', () => {
  const { c } = wms();
  const T = '2026-11-18 10:00:00';
  igual(c.manualFila_(null, '7', 'idea', { estado: 'hecha' }, T), ['7|idea', '7', 'idea', 'hecha', '', 0, T]);
  igual(c.manualFila_({ Estado: 'hecha', Puntaje: '', Intentos: 0 }, '7', 'idea', { estado: 'vista' }, T), null, 'verla otra vez no cambia nada');
  igual(c.manualFila_({ Estado: 'vista', Puntaje: '', Intentos: 0 }, '7', 'idea', { estado: 'hecha' }, T)[3], 'hecha');
  igual(c.manualFila_({ Estado: 'hecha', Puntaje: '', Intentos: 0 }, '7', 'idea', { estado: 'pendiente' }, T)[3], 'pendiente', 'desmarcar sí se puede');
  igual(c.manualFila_(null, '7', 'prueba', { estado: 'vista', puntaje: 50 }, T).slice(3, 6), ['vista', 50, 1]);
  igual(c.manualFila_({ Estado: 'vista', Puntaje: 50, Intentos: 1 }, '7', 'prueba', { estado: 'hecha', puntaje: 88 }, T).slice(3, 6), ['hecha', 88, 2]);
  igual(c.manualFila_({ Estado: 'hecha', Puntaje: 88, Intentos: 2 }, '7', 'prueba', { estado: 'vista', puntaje: 63 }, T).slice(3, 6), ['hecha', 88, 3], 'un intento peor no baja el puntaje ni lo aprendido');
  igual(c.manualFila_(null, '7', 'prueba', { estado: 'hecha', puntaje: 250 }, T)[4], 100, 'el puntaje no pasa de 100');
  igual(c.manualFila_(null, '7', 'prueba', { estado: 'vista', puntaje: -5 }, T)[4], 0);
  igual(c.manualFila_(null, '7', 'prueba', { estado: 'vista', puntaje: 0 }, T).slice(4, 6), [0, 1], 'cero es un puntaje, no «sin puntaje»');
  igual(c.manualFila_(null, ' adm ', 'idea', { estado: 'hecha' }, T).slice(0, 2), ['ADM|idea', 'ADM']);
});

test('el equipo sale del que menos lleva al que más, y a igual avance por nombre', () => {
  const { c } = wms();
  const orden = c.manualOrdenEquipo_([{ nombre: 'Zoe', pct: 50 }, { nombre: 'Ana', pct: 100 }, { nombre: 'Beto', pct: 0 }, { nombre: 'Ada', pct: 50 }]);
  igual(orden.map((u) => u.nombre), ['Beto', 'Ada', 'Zoe', 'Ana']);
  igual(c.manualOrdenEquipo_(null), []);
});

// ── Las llamadas, con su sesión ──────────────────────────────────────────────────────────────────────────────────
test('sin sesión no hay manual: sin token, con token inventado, vencido o de un usuario apagado', () => {
  const w = wms();
  const VENCIO = { ok: false, error: 'Tu sesión venció. Vuelve a entrar.' };
  const llamadas = [(t) => w.c.webApp_manualInicio(t), (t) => w.c.webApp_manualMarcar(t, 'idea', { estado: 'hecha' }), (t) => w.c.webApp_manualImagen(t, 'pantalla'), (t) => w.c.webApp_manualEquipo(t)];
  const apagado = w.sesion('9');
  const borrado = w.sesion('777');
  const vencido = w.sesion('7');
  w.gas.cache.delete('wms_tok_' + vencido);
  w.gas.cache.set('wms_tok_roto', '{esto no es json');
  [undefined, null, '', 'inventado', vencido, apagado, borrado, 'roto'].forEach((t) => llamadas.forEach((f, i) => igual(f(t), VENCIO, 'llamada ' + i + ' con token ' + String(t))));
  assert.strictEqual(w.gas.hojas.has('WMS_Capacitacion'), false, 'nada quedó escrito');
  assert.deepStrictEqual(w.gas.html, [], 'ni se abrió ninguna foto');
});

test('la sesión del manual es la del acceso de verdad: entrar la abre y salir la cierra', () => {
  const w = wms();
  const entrada = w.c.verificarCredenciales('7', 'secreto-7');
  assert.strictEqual(entrada.success, true, JSON.stringify(entrada).slice(0, 120));
  const token = entrada.user.token;
  assert.match(token, /^[0-9a-f-]{36}$/);
  const r = w.c.webApp_manualInicio(token);
  igual([r.ok, r.nombre, r.paginas], [true, 'Persona Siete', entrada.user.vistas], 'el manual ve las mismas pantallas que dio el acceso');
  igual(w.c.webApp_manualMarcar(token, 'idea', { estado: 'hecha' }).avance.hechas, 1);
  // Si lo apagan con la sesión abierta, el manual deja de contestar al momento
  const fila = w.hoja.v.findIndex((f) => String(f[0]) === '7');
  w.hoja.v[fila][5] = false;
  igual(w.c.webApp_manualInicio(token).ok, false);
  w.hoja.v[fila][5] = true;
  igual(w.c.webApp_manualInicio(token).ok, true);
  // Al salir, se acabó
  w.c.accesoCerrarSesion(token);
  igual(w.c.webApp_manualInicio(token), { ok: false, error: 'Tu sesión venció. Vuelve a entrar.' });
  // Una clave mala no abre nada
  assert.ok(!w.c.verificarCredenciales('7', 'otra-clave').user);
});

test('inicio: tus lecciones, tu avance y las marcas de las fotos, sin las imágenes', () => {
  const w = wms();
  const r = w.c.webApp_manualInicio(w.sesion('7'));
  assert.strictEqual(r.ok, true);
  igual([r.rol, r.nombre, r.verEquipo, r.aprobada], ['ALMACEN', 'Persona Siete', false, 80]);
  igual(r.lecciones.map((l) => l.id), DEL_7);
  igual(r.paginas, ['recepcion', 'conteo']);
  igual([r.avance.total, r.avance.hechas, r.avance.siguiente], [10, 0, 'como-usar']);
  igual(Object.keys(r.capturas), Object.keys(capturas));
  assert.ok(JSON.stringify(r).length < 30000, 'el inicio no trae las imágenes');
  assert.ok(!/data:image/.test(JSON.stringify(r)));
  const compras = w.c.webApp_manualInicio(w.sesion('21'));
  igual(compras.lecciones.map((l) => l.id), DEL_21);
  igual(w.c.webApp_manualInicio(w.sesion('ADM')).verEquipo, true);
  igual(w.c.webApp_manualInicio(w.sesion('ADM')).lecciones.map((l) => l.id), TODAS);
  // Sin pantallas anotadas vale el mismo respaldo del acceso (dashboard, recepción, conteo, cíclico y logística).
  igual(w.c.webApp_manualInicio(w.sesion('30')).lecciones.map((l) => l.id), DEL_30);
  // El token trae el usuario como lo escribió la persona: se compara igual que el acceso.
  w.gas.cache.set('wms_tok_minusculas', JSON.stringify({ id: ' adm ' }));
  igual(w.c.webApp_manualInicio('minusculas').nombre, 'Persona Admin');
});

test('marcar: guarda una fila por persona y lección, y devuelve el avance', () => {
  const w = wms();
  const t = w.sesion('7');
  const r1 = w.c.webApp_manualMarcar(t, 'como-usar', { estado: 'hecha' });
  igual([r1.ok, r1.avance.hechas, r1.avance.siguiente], [true, 1, 'idea']);
  const sh = w.gas.hojas.get('WMS_Capacitacion');
  igual(sh.v[0], ['Llave', 'UsuarioID', 'Leccion', 'Estado', 'Puntaje', 'Intentos', 'Fecha']);
  igual(sh.v[1].slice(0, 6), ['7|como-usar', '7', 'como-usar', 'hecha', '', 0]);
  assert.strictEqual(typeof sh.v[1][1], 'string', 'el usuario «7» se guarda como texto, no como el número 7');
  assert.match(String(sh.v[1][6]), /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/);
  // Verla otra vez no escribe ni deshace
  w.c.webApp_manualMarcar(t, 'como-usar', { estado: 'vista' });
  igual([sh.getLastRow(), sh.v[1][3]], [2, 'hecha']);
  // La prueba: dos intentos, queda el mejor
  w.c.webApp_manualMarcar(t, 'prueba', { estado: 'vista', puntaje: 63 });
  const r2 = w.c.webApp_manualMarcar(t, 'prueba', { estado: 'hecha', puntaje: 88 });
  const r3 = w.c.webApp_manualMarcar(t, 'prueba', { estado: 'vista', puntaje: 50 });
  igual([sh.getLastRow(), r2.avance.prueba, r3.avance.prueba, r3.avance.hechas], [3, 88, 88, 2]);
  igual(sh.v[2].slice(0, 6), ['7|prueba', '7', 'prueba', 'hecha', 88, 3]);
  // Otra persona tiene su propia fila
  w.c.webApp_manualMarcar(w.sesion('ADM'), 'como-usar', { estado: 'hecha' });
  igual([sh.getLastRow(), sh.v[3][0]], [4, 'ADM|como-usar']);
  igual(w.c.webApp_manualInicio(t).avance.hechas, 2, 'lo de otra persona no suma al mío');
});

test('marcar: no acepta lecciones que no son tuyas ni estados inventados', () => {
  const w = wms();
  igual(w.c.webApp_manualMarcar(w.sesion('21'), 'contar', { estado: 'hecha' }), { ok: false, error: 'Lección inexistente' }, 'Compras no tiene la pantalla de conteo');
  igual(w.c.webApp_manualMarcar(w.sesion('7'), 'ciclico', { estado: 'hecha' }), { ok: false, error: 'Lección inexistente' }, 'el usuario 7 no tiene Conteo Cíclico');
  igual(w.c.webApp_manualMarcar(w.sesion('7'), 'no-existe', { estado: 'hecha' }), { ok: false, error: 'Lección inexistente' });
  igual(w.c.webApp_manualMarcar(w.sesion('7'), '=HYPERLINK("x")', { estado: 'hecha' }), { ok: false, error: 'Lección inexistente' });
  igual(w.c.webApp_manualMarcar(w.sesion('7'), 'idea', { estado: 'aprobada' }), { ok: false, error: 'Estado inválido' });
  igual(w.c.webApp_manualMarcar(w.sesion('7'), 'idea'), { ok: false, error: 'Estado inválido' });
  assert.strictEqual(w.gas.hojas.has('WMS_Capacitacion'), false, 'nada quedó escrito');
});

test('imagen: solo las fotos de la lista de capturas; nunca otro archivo del proyecto', () => {
  const w = wms();
  const t = w.sesion('7');
  const r = w.c.webApp_manualImagen(t, 'pantalla');
  igual([r.ok, r.id], [true, 'pantalla']);
  assert.match(r.src, /^data:image\/webp;base64,[A-Za-z0-9+/=]+$/);
  w.gas.html.length = 0;
  ['Index', 'View_Manual', 'Modal_Login', 'Manual_Capturas', '../Auth', 'pantalla.html', 'PANTALLA', 'no_existe', '', null, undefined, 'a'.repeat(41)].forEach((id) => {
    const x = w.c.webApp_manualImagen(t, id);
    assert.strictEqual(x.ok, false, String(id));
    assert.ok(!x.src, String(id));
  });
  assert.ok(w.gas.html.every((n) => n === 'Manual_Capturas'), 'solo se consultó la lista de capturas: ' + w.gas.html.join(','));
});

test('equipo: solo quien administra; salen los usuarios activos, del que menos lleva al que más', () => {
  const w = wms();
  igual(w.c.webApp_manualEquipo(w.sesion('7')), { ok: false, error: 'Solo quien administra el WMS' });
  igual(w.c.webApp_manualEquipo(w.sesion('21')), { ok: false, error: 'Solo quien administra el WMS' });
  const t7 = w.sesion('7');
  DEL_7.slice(0, 5).forEach((l) => w.c.webApp_manualMarcar(t7, l, { estado: 'hecha' }));
  w.c.webApp_manualMarcar(t7, 'prueba', { estado: 'hecha', puntaje: 100 });
  w.c.webApp_manualMarcar(w.sesion('21'), 'idea', { estado: 'hecha' });
  const r = w.c.webApp_manualEquipo(w.sesion('ADM'));
  assert.strictEqual(r.ok, true);
  igual(r.usuarios.map((u) => [u.id, u.hechas, u.total, u.pct, u.prueba]), [['ADM', 0, 14, 0, null], ['30', 0, 12, 0, null], ['21', 1, 7, 14, null], ['7', 6, 10, 60, 100]]);
  assert.ok(!r.usuarios.some((u) => u.id === '9'), 'el usuario apagado no sale');
  igual(Object.keys(r.usuarios[0]).sort(), ['hechas', 'id', 'nombre', 'pct', 'prueba', 'rol', 'total', 'ultima'], 'del usuario sale lo justo');
});

test('el manual nunca lee la columna de la clave ni la entrega', () => {
  const w = wms();
  const t = w.sesion('ADM');
  const todo = [w.c.webApp_manualInicio(t), w.c.webApp_manualMarcar(t, 'idea', { estado: 'hecha' }), w.c.webApp_manualImagen(t, 'pantalla'), w.c.webApp_manualEquipo(t)];
  assert.ok(w.leidas.length > 0);
  assert.ok(w.leidas.every(([desde, hasta]) => hasta < 3 || desde > 3), 'columnas leídas: ' + JSON.stringify(w.leidas));
  const texto = JSON.stringify(todo) + JSON.stringify(w.gas.hojas.get('WMS_Capacitacion').v);
  assert.ok(!/secreto-/.test(texto) && !/@prueba\.test/.test(texto), 'ni la clave ni el correo salen del manual');
});

test('el avance del manual no viaja en la instantánea de Drive', () => {
  const gas = crearGas({ archivos: ['Config.js', 'Auth.js', 'Controller_Manual.js', 'Controller_Exportador.js'] });
  assert.strictEqual(gas.ctx._expoEntra_('WMS_Capacitacion'), false);
  assert.strictEqual(gas.ctx._expoEntra_(gas.correr('MANUAL_HOJA')), false, 'la hoja que usa el manual es la que se deja fuera');
  assert.strictEqual(gas.ctx._expoEntra_('WMS_Usuarios'), true, 'lo demás sigue entrando');
});

test('un fallo de la hoja se dice, no revienta', () => {
  const w = wms();
  const t = w.sesion('7');
  w.c.webApp_manualMarcar(t, 'idea', { estado: 'hecha' });
  w.gas.hojas.get('WMS_Capacitacion').getRange = () => { throw new Error('Servicio no disponible: Hojas de cálculo'); };
  igual(w.c.webApp_manualMarcar(t, 'pantalla', { estado: 'hecha' }), { ok: false, error: 'Servicio no disponible: Hojas de cálculo' });
  igual(w.c.webApp_manualInicio(t).ok, false);
});

// ── Puras de la vista ────────────────────────────────────────────────────────────────────────────────────────────
test('vista: quién ve cada sección', () => {
  assert.strictEqual(motor.mnVisible('', '', ['recepcion'], 'ALMACEN'), true);
  assert.strictEqual(motor.mnVisible(null, null, [], ''), true);
  assert.strictEqual(motor.mnVisible('conteo', '', ['recepcion', 'conteo'], 'ALMACEN'), true);
  assert.strictEqual(motor.mnVisible('conteo', '', ['dashboard'], 'COMPRAS'), false);
  assert.strictEqual(motor.mnVisible('conteo', '', null, 'ADMIN'), false);
  assert.strictEqual(motor.mnVisible('', 'ADMIN, SUPERVISOR', [], 'supervisor'), true);
  assert.strictEqual(motor.mnVisible('', 'ADMIN', [], 'ALMACEN'), false);
  assert.strictEqual(motor.mnVisible('conteo', 'ADMIN', ['conteo'], 'ALMACEN'), false, 'tiene la pantalla pero no el rol');
});

test('vista: el puntaje y la búsqueda sin acentos', () => {
  const P = [{ ok: 1 }, { ok: 0 }, { ok: 2 }, { ok: 1 }];
  assert.strictEqual(motor.mnPuntaje({ 0: 1, 1: 0, 2: 2, 3: 1 }, P), 100);
  assert.strictEqual(motor.mnPuntaje({ 0: '1', 1: 0, 2: 0 }, P), 50, 'lo que no se contestó cuenta como fallo');
  assert.strictEqual(motor.mnPuntaje({}, P), 0);
  assert.strictEqual(motor.mnPuntaje(null, P), 0);
  assert.strictEqual(motor.mnPuntaje({ 0: 1 }, []), 0);
  assert.strictEqual(motor.mnPuntaje({ 0: 1, 1: 0, 2: 2 }, [{ ok: 1 }, { ok: 0 }, { ok: 1 }]), 67);
  assert.strictEqual(motor.mnSinAcentos('Recepción CÍCLICO Almacén'), 'recepcion ciclico almacen');
  assert.strictEqual(motor.mnSinAcentos(null), '');
});

// ── El contenido y el servidor dicen lo mismo ────────────────────────────────────────────────────────────────────
test('cada lección de la vista existe en el servidor, con la misma pantalla, y al revés', () => {
  const { c } = wms();
  const servidor = vm.runInContext('MANUAL_LECCIONES', c);
  const deLaVista = secciones.filter((s) => s.leccion);
  igual(deLaVista.map((s) => s.id), servidor.map((l) => l.id), 'las mismas y en el mismo orden');
  deLaVista.forEach((s) => assert.strictEqual(s.pagina, servidor.filter((l) => l.id === s.id)[0].pagina, s.id + ': la pantalla que exige'));
  deLaVista.forEach((s) => assert.strictEqual(s.roles, (servidor.filter((l) => l.id === s.id)[0].roles || []).join(','), s.id + ': los roles que exige'));
  assert.ok(deLaVista.some((s) => s.roles), 'hay al menos una lección por rol (el cierre de Compras)');
  assert.strictEqual(new Set(secciones.map((s) => s.id)).size, secciones.length, 'ninguna sección repetida');
  secciones.filter((s) => !s.leccion).forEach((s) => assert.strictEqual(s.pagina + s.roles, '', s.id + ': lo que no es lección lo ve todo el mundo'));
  // Las pantallas que exige el manual son pantallas que el WMS conoce
  const conocidas = ['dashboard', 'recepcion', 'ciclico', 'conteo', 'monitor', 'logistica', 'compras'];
  servidor.forEach((l) => assert.ok(!l.pagina || conocidas.includes(l.pagina), l.id + ' pide la pantalla ' + l.pagina));
  // Los enlaces del manual llevan a secciones que existen
  const enlaces = vista.match(/data-ir="[a-z0-9-]+"/g) || [];
  assert.ok(enlaces.length >= 4);
  enlaces.forEach((x) => assert.ok(secciones.some((s) => s.id === /"([^"]+)"/.exec(x)[1]), x));
});

test('cada foto usada tiene su archivo y sus marcas, y no sobra ninguna', () => {
  assert.ok(fotosUsadas.length >= 14);
  igual([...new Set(fotosUsadas)].sort(), Object.keys(capturas).sort(), 'las fotos del manual y la lista de capturas');
  const enCarpeta = fs.readdirSync(WMS).filter((n) => /^ManImg_.*\.html$/.test(n)).map((n) => n.slice(7, -5)).sort();
  igual(enCarpeta, Object.keys(capturas).sort(), 'los archivos ManImg_ de la carpeta');
  let peso = fs.statSync(path.join(WMS, 'Manual_Capturas.html')).size;
  Object.keys(capturas).forEach((id) => {
    assert.match(id, /^[a-z0-9_]{1,40}$/, id);
    const c = capturas[id];
    assert.match(datos('ManImg_' + id + '.html'), /^data:image\/webp;base64,[A-Za-z0-9+/=]+$/, id + ': la foto es un WebP en data URI');
    peso += fs.statSync(path.join(WMS, 'ManImg_' + id + '.html')).size;
    assert.ok(c.titulo && c.w > 0 && c.h > 0, id + ': título y tamaño');
    assert.ok(c.marcas.length >= 1 && c.marcas.length <= 9, id + ': entre 1 y 9 marcas (tiene ' + c.marcas.length + ')');
    c.marcas.forEach((m, i) => {
      assert.strictEqual(m.n, i + 1, id + ': las marcas van numeradas en orden');
      assert.ok(m.t && m.t.length <= 140, id + ' marca ' + m.n + ': texto corto');
      assert.ok(m.x >= -0.5 && m.y >= -0.5 && m.x + m.w <= 100.5 && m.y + m.h <= 100.5 && m.w > 0 && m.h > 0, id + ' marca ' + m.n + ': cabe en la foto');
      assert.ok(m.e === undefined || /^[tb][lcr]$/.test(m.e), id + ' marca ' + m.n + ': esquina ' + m.e);
    });
  });
  assert.ok(peso < 4 * 1024 * 1024, 'las fotos pesan ' + Math.round(peso / 1024) + ' KB (tope: 4 MB)');
});

test('casos y prueba: bien formados, y la respuesta buena no cae siempre en el mismo lugar', () => {
  const revisar = (lista, nombre) => {
    assert.ok(lista.length >= 5, nombre);
    lista.forEach((q, i) => {
      assert.ok(q.p && q.o.length === 3, nombre + ' ' + i);
      assert.ok(Number.isInteger(q.ok) && q.ok >= 0 && q.ok < q.o.length, nombre + ' ' + i + ': la buena existe');
      assert.strictEqual(new Set(q.o).size, q.o.length, nombre + ' ' + i + ': opciones distintas');
    });
    const por = [0, 1, 2].map((k) => lista.filter((q) => q.ok === k).length);
    assert.ok(Math.max(...por) <= Math.ceil(lista.length / 2) && por.every((n) => n > 0), nombre + ': buenas por lugar ' + por.join('/'));
  };
  revisar(motor.CASOS, 'casos');
  revisar(motor.PRUEBA, 'prueba');
  motor.CASOS.forEach((q, i) => assert.ok(q.t && q.r && q.e, 'caso ' + i + ': título, emoji y explicación'));
  // Cada caso y cada pregunta es de una pantalla que el WMS conoce (o de todos) y, si pide rol, de roles de verdad
  const paginas = ['dashboard', 'recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'];
  motor.CASOS.concat(motor.PRUEBA).forEach((q) => {
    assert.ok(!q.si || paginas.includes(q.si), 'pantalla ' + q.si);
    assert.ok(!q.roles || q.roles.split(',').every((r) => ['ADMIN', 'COMPRAS', 'ALMACEN'].includes(r)), 'roles ' + q.roles);
  });
  // A cada quien le tocan los suyos, y a nadie le toca una prueba vacía
  const n = (lista, pags, rol) => motor.mnParaMi(lista, pags, rol).length;
  igual([n(motor.CASOS, [], ''), n(motor.PRUEBA, [], '')], [2, 5], 'sin pantallas: solo lo general');
  igual([n(motor.CASOS, null, null), n(motor.PRUEBA, undefined, undefined)], [2, 5]);
  igual([n(motor.CASOS, ['conteo'], 'ALMACEN'), n(motor.PRUEBA, ['conteo'], 'ALMACEN')], [8, 13]);
  igual([n(motor.CASOS, ['dashboard', 'monitor'], 'COMPRAS'), n(motor.PRUEBA, ['dashboard', 'monitor'], 'COMPRAS')], [3, 6]);
  igual([n(motor.CASOS, ['logistica'], 'ALMACEN'), n(motor.CASOS, ['logistica'], 'COMPRAS')], [3, 4], 'el caso del cierre es solo de Compras y de quien administra');
  igual([n(motor.CASOS, paginas, 'ADMIN'), n(motor.PRUEBA, paginas, 'ADMIN')], [motor.CASOS.length, motor.PRUEBA.length], 'quien administra, con todas las pantallas, ve todo');
  assert.ok(!motor.mnParaMi(motor.CASOS, ['dashboard', 'monitor'], 'COMPRAS').some((q) => q.si === 'conteo'), 'a Compras no le salen casos de contar');
  assert.match(vista, /data-preguntas/, 'la vista dice cuántas preguntas le tocan a cada quien');
});

test('el manual está puesto en el WMS: su botón en el menú y su vista incluida una sola vez', () => {
  const index = fs.readFileSync(path.join(WMS, 'Index.html'), 'utf8');
  assert.strictEqual(index.split("include('View_Manual')").length - 1, 1);
  assert.match(index, /id="nav-manual"/);
  assert.match(index, /onclick="nav\('manual'\); VistaManual\.render\(\);"/);
  assert.match(vista, /<section id="view-manual" class="view-section hidden-view">/);
  // Nada del manual pide cosas a internet
  assert.ok(!/<script[^>]+src=|<link[^>]+href=|@import|url\(\s*['"]?https?:/i.test(vista), 'el manual no trae dependencias de fuera');
});
