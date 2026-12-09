// asignar.test.js — M2, pieza 4.7 (09/12/2026): a quién se le asignan los conteos.
//
// Lo que decidió quien opera el 09/12/2026 (las cuatro recomendadas) y aquí se cuida:
//   1. La asignación solo impide una cosa: quien contó el conteo de origen (o alguno de su cadena) no cuenta, no agrega
//      productos y no finaliza su recuento. Lo demás sigue como hoy.
//   2. Se asigna y se reasigna en «Mis tareas»: los niveles 2 a 5 y el Admin, en sus almacenes. La lista de personas no
//      trae a quien contó el original. Cada cambio deja su fila en WMS_Auditoria con el antes y el después.
//   3. «Cerrar con recuento» deja la tarea por asignar. Si nadie la asigna, la toma quien guarda el primer cambio.
//   4. El plan de cíclicos del día va aparte.
// Los usuarios, los conteos y los productos son INVENTADOS aquí.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { crearGas } = require('./gas_falso');
const L = require(path.resolve(__dirname, '..', 'WMS - CLON', 'Turnos_Logica.js'));

const WMS = process.env.WMS_DIR ? path.resolve(process.env.WMS_DIR) : path.resolve(__dirname, '..', 'WMS - CLON');
const SERVIDOR = fs.readdirSync(WMS).filter((f) => f.endsWith('.js')).sort();
const plano = (x) => (x === null || x === undefined ? null : JSON.parse(JSON.stringify(x)));

const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion', 'Nivel'];
const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID',
  'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot',
  'Costo_Snapshot', 'Conteo_Cajas', 'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja',
  'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];
const HISTORIAL = ['Fecha Registro', 'Conteo ID', 'Referencia', 'Proveedor', 'Almacén', 'Usuario', 'Placa Vehículo', 'Nombre Chofer',
  'Hora Llegada', 'Hora Salida', 'Documentos', 'Total Esperado', 'Total Recibido', 'Diferencia Global', 'Total Averías', 'URLs Fotos'];
const OTRA = 'Este recuento lo cuenta otra persona: tú contaste el conteo de origen.';

/**
 * Un WMS de prueba. El cíclico CIC-ORIGEN (101) lo contó el 7. De él salieron: RCT-UNO (por asignar), RCT-CERRADO (lo
 * contó el 8) y, de ese, RCT-DOS (por asignar: antes contaron el 8 y el 7). RCT-MANDO lo pidió el Centro de mando para el 8.
 */
function wms() {
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo,ciclico,monitor', '', ''],
    ['7', 'Contó el original', 'clave-7', '101', 'ALMACEN', true, 'conteo', '', ''],
    ['8', 'Operario 101', 'clave-8', '101', 'ALMACEN', true, 'conteo', '', 1],
    ['10', 'Encargado 101', 'clave-10', '101', 'ALMACEN', true, 'conteo', '', 3],
    ['12', 'Inactivo 101', 'clave-12', '101', 'ALMACEN', false, 'conteo', '', 1],
    ['21', 'Asistente 101', 'clave-21', '101', 'ALMACEN', true, 'conteo', '', 2],
    ['9', 'Asistente 202', 'clave-9', '202', 'ALMACEN', true, 'conteo', '', 2],
    ['60', 'Directiva', 'clave-60', '101', 'ALMACEN', true, 'conteo', '', 6]]);
  const hoy = new Date().toISOString().slice(0, 10) + ' 08:00:00';
  const fila = (id, tipo, ref, alm, estado, asignado, padre) => [id, hoy, tipo, ref, alm, estado, asignado, 'Media', '', '', '', '', '', '', padre, '', ''];
  gas.hoja('WMS_Conteos_Header', [HEADER,
    fila('CIC-ORIGEN', 'Ciclico', 'Cíclico de prueba', '101', 'Cerrado', '7', ''),
    fila('RCT-UNO', 'Recuento', 'Recuento de CIC-ORIGEN', '101', 'Abierto', '', 'CIC-ORIGEN'),
    fila('RCT-CERRADO', 'Recuento', 'Recuento de CIC-ORIGEN', '101', 'Cerrado', '8', 'CIC-ORIGEN'),
    fila('RCT-DOS', 'Recuento', 'Recuento de RCT-CERRADO', '101', 'Abierto', '', 'RCT-CERRADO'),
    fila('RCT-MANDO', 'Recuento', 'Centro de mando · CAS-0001', '101', 'Abierto', '8', 'CIC-ORIGEN'),
    fila('CIC-ABIERTO', 'Ciclico', 'Otro cíclico', '101', 'Conteo Iniciado', '7', ''),
    fila('CIC-LISTO', 'Ciclico', 'Cíclico terminado', '101', 'Finalizado', '7', ''),
    fila('CIC-202', 'Ciclico', 'Cíclico del 202', '202', 'Abierto', '9', '')]);
  const renglon = (id, conteo) => [id, conteo, "'A1", 'Producto de prueba', 'CAJAS', 0, 10, 25, '', '', 0, '', '', 1, 0, '[]', ''];
  gas.hoja('WMS_Conteos_Detalle', [DETALLE, renglon('o1', 'CIC-ORIGEN'), renglon('u1', 'RCT-UNO'), renglon('c1', 'RCT-CERRADO'),
    renglon('x2', 'RCT-DOS'), renglon('m1', 'RCT-MANDO'), renglon('a1', 'CIC-ABIERTO'), renglon('k1', 'CIC-202')]);
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  gas.hoja('WMS_Logistica_Historial', [HISTORIAL]);
  gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); gas.props.set('WS_URL_SIC', 'http://sic-de-prueba'); gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
  gas.sql = () => [];
  const cache = gas.ctx.CacheService.getScriptCache();
  const w = { gas, c: gas.ctx };
  w.entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  w.encabezado = (id) => gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[0] === id);
  w.asignado = (id) => String(w.encabezado(id)[6]);
  // Las filas salen del contexto del servidor de prueba: la fecha es de allá (se compara como «fecha») y la hoja de mentira
  // vuelve número el texto numérico, como la de verdad (se compara como texto).
  w.auditoria = () => {
    const h = gas.hojas.get('WMS_Auditoria');
    return h ? h.v.slice(1).map((f) => Array.from(f).map((x) => (Object.prototype.toString.call(x) === '[object Date]' ? 'fecha' : String(x == null ? '' : x)))) : [];
  };
  w.renglon = (id) => gas.hojas.get('WMS_Conteos_Detalle').v.find((f) => f[0] === id);
  return w;
}

test('4.7 · quien contó el original no cuenta, no agrega productos y no finaliza su recuento; nada se escribe', () => {
  const w = wms();
  const t7 = w.entrar('7'), t8 = w.entrar('8');
  const antes = JSON.stringify([w.gas.hojas.get('WMS_Conteos_Header').v, w.gas.hojas.get('WMS_Conteos_Detalle').v, w.auditoria()]);
  for (const r of [w.c.guardarAvanceConteo(t7, 'RCT-UNO', [{ detalleId: 'u1', cantidad: 3, total: 3 }]),
    w.c.guardarYFinalizar(t7, 'RCT-UNO', [], 'Cierre Usuario', 'x'),
    w.c.agregarProductoExtraConteo(t7, 'RCT-UNO', { articuloId: 'A9', descripcion: 'Otro' }),
    // RCT-DOS: antes contaron el 8 (RCT-CERRADO) y el 7 (CIC-ORIGEN). Los dos quedan fuera.
    w.c.guardarAvanceConteo(t7, 'RCT-DOS', [{ detalleId: 'x2', cantidad: 3, total: 3 }]),
    w.c.guardarAvanceConteo(t8, 'RCT-DOS', [{ detalleId: 'x2', cantidad: 3, total: 3 }])]) {
    assert.deepStrictEqual([plano(r).success, plano(r).noEsTuyo, plano(r).msg], [false, true, OTRA], JSON.stringify(plano(r)));
  }
  assert.strictEqual(JSON.stringify([w.gas.hojas.get('WMS_Conteos_Header').v, w.gas.hojas.get('WMS_Conteos_Detalle').v, w.auditoria()]), antes, 'nada cambió');
  // Un conteo que no es recuento sigue como hoy: lo cuenta cualquiera del almacén.
  assert.strictEqual(plano(w.c.guardarAvanceConteo(t8, 'CIC-ABIERTO', [{ detalleId: 'a1', cantidad: 2, total: 2 }])).success, true);
  // Y el recuento del Centro de mando, asignado al 8, lo puede contar otra persona que no contó el original.
  assert.strictEqual(plano(w.c.guardarAvanceConteo(w.entrar('10'), 'RCT-MANDO', [{ detalleId: 'm1', cantidad: 2, total: 2 }])).success, true);
});

test('4.7 · el recuento por asignar lo toma quien guarda el primer cambio, con su fila de auditoría (una sola vez)', () => {
  const w = wms();
  const t8 = w.entrar('8');
  const r = plano(w.c.guardarAvanceConteo(t8, 'RCT-UNO', [{ detalleId: 'u1', cantidad: 3, total: 3 }]));
  assert.deepStrictEqual([r.success, r.cambios], [true, 1], JSON.stringify(r));
  assert.strictEqual(w.asignado('RCT-UNO'), '8');
  const filas = w.auditoria().filter((f) => f[2] === 'asignacion');
  assert.deepStrictEqual(filas, [['fecha', '8', 'asignacion', 'RCT-UNO', '', 'UsuarioAsignado', '', '8', 'Lo tomó al empezar a contar', '']]);
  // El segundo guardado no la vuelve a tomar; un guardado sin cambios tampoco la toma.
  w.c.guardarAvanceConteo(w.entrar('10'), 'RCT-UNO', [{ detalleId: 'u1', cantidad: 4, total: 4 }]);
  assert.strictEqual(w.asignado('RCT-UNO'), '8', 'ya era del 8');
  assert.strictEqual(w.auditoria().filter((f) => f[2] === 'asignacion').length, 1);
  const w2 = wms();
  w2.c.guardarAvanceConteo(w2.entrar('8'), 'RCT-UNO', []);
  assert.strictEqual(w2.asignado('RCT-UNO'), '', 'sin cambios, sigue por asignar');
});

test('4.7 · «Cerrar con recuento» deja la tarea nueva por asignar, y quien contó no la puede contar', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const r = plano(w.c.cerrarConRecuento(t7, 'CIC-ABIERTO', 'Decisión Usuario', 'x', [{ articuloId: 'A1', descripcion: 'Producto de prueba' }]));
  assert.deepStrictEqual([r.success, r.porAsignar], [true, true], JSON.stringify(r));
  assert.match(r.msg, /^Recuento 1\/3 generado, por asignar\. /);
  const nuevo = w.gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[14] === 'CIC-ABIERTO');
  assert.ok(nuevo && /^RCT-/.test(nuevo[0]), 'se creó el recuento');
  assert.strictEqual(String(nuevo[6]), '', 'nace sin persona');
  const d = w.gas.hojas.get('WMS_Conteos_Detalle').v.find((f) => f[1] === nuevo[0]);
  const no = plano(w.c.guardarAvanceConteo(t7, nuevo[0], [{ detalleId: d[0], cantidad: 1, total: 1 }]));
  assert.deepStrictEqual([no.success, no.msg], [false, OTRA]);
});

test('4.7 · a quién se puede asignar: activos del almacén, sin quien contó el original; solo niveles 2 a 5 y el Admin', () => {
  const w = wms();
  const asis = plano(w.c.conteoPersonas(w.entrar('21'), 'RCT-UNO'));
  assert.deepStrictEqual(asis, { ok: true, conteo: 'RCT-UNO', almacen: '101', asignado: '', contaron: ['7'], personas: ['1', '8', '10', '21', '60'] });
  assert.deepStrictEqual(plano(w.c.conteoPersonas(w.entrar('10'), 'RCT-DOS')).personas, ['1', '10', '21', '60'], 'RCT-DOS: sin el 8 ni el 7');
  assert.deepStrictEqual(plano(w.c.conteoPersonas(w.entrar('1'), 'CIC-ABIERTO')).personas, ['1', '7', '8', '10', '21', '60'], 'un cíclico: todos los activos');
  const no = (t, id) => plano(w.c.conteoPersonas(w.entrar(t), id)).error;
  assert.strictEqual(no('8', 'RCT-UNO'), 'Asignar conteos es del Asistente y del Encargado de Almacén.', 'nivel 1');
  assert.strictEqual(no('7', 'RCT-UNO'), 'Asignar conteos es del Asistente y del Encargado de Almacén.', 'sin nivel');
  assert.strictEqual(no('60', 'RCT-UNO'), 'Asignar conteos es del Asistente y del Encargado de Almacén.', 'la Directiva solo mira');
  assert.strictEqual(no('9', 'RCT-UNO'), 'Este conteo es del almacén 101, que no está entre los tuyos.');
  assert.strictEqual(no('21', 'CIC-LISTO'), 'Este conteo ya está cerrado.');
  assert.strictEqual(no('21', 'RCT-MANDO'), 'Este recuento lo pidió el Centro de mando para una persona: no se reasigna aquí.');
  assert.strictEqual(no('21', 'NO-EXISTE'), 'Ese conteo no existe. Vuelve a Mis tareas.');
  assert.throws(() => w.c.conteoPersonas('token-falso', 'RCT-UNO'), /Tu sesión venció/);
});

test('4.7 · asignar y reasignar: con el candado, su fila de auditoría y las mismas reglas que la lista', () => {
  const w = wms();
  const t21 = w.entrar('21');
  w.c._auditoriaHoja_();
  const no = (p, id) => plano(w.c.conteoAsignar(t21, id || 'RCT-UNO', p)).error;
  assert.strictEqual(no('7'), 'El usuario 7 contó el conteo de origen: el recuento lo cuenta otra persona.');
  assert.strictEqual(no('12'), 'El usuario 12 no está activo en el almacén 101.');
  assert.strictEqual(no('9'), 'El usuario 9 no está activo en el almacén 101.');
  assert.strictEqual(no(''), 'Falta a quién se le asigna.');
  assert.strictEqual(no('8', 'RCT-MANDO'), 'Este recuento lo pidió el Centro de mando para una persona: no se reasigna aquí.');
  assert.strictEqual(plano(w.c.conteoAsignar(w.entrar('8'), 'RCT-UNO', '10')).error, 'Asignar conteos es del Asistente y del Encargado de Almacén.');
  assert.deepStrictEqual(w.auditoria(), [], 'lo rechazado no deja nada');
  assert.strictEqual(w.asignado('RCT-UNO'), '');

  w.gas.escrituras.length = 0;
  assert.deepStrictEqual(plano(w.c.conteoAsignar(t21, 'RCT-UNO', ' 8 ')), { ok: true, texto: 'Asignado al usuario 8.' });
  assert.strictEqual(w.asignado('RCT-UNO'), '8');
  assert.ok(w.gas.escrituras.length > 0 && w.gas.escrituras.every((e) => e.conCandado), 'la celda y la auditoría, con el candado');
  assert.deepStrictEqual(plano(w.c.conteoAsignar(t21, 'RCT-UNO', '8')), { ok: true, texto: 'Ya estaba asignado al usuario 8.' });
  assert.deepStrictEqual(plano(w.c.conteoAsignar(w.entrar('1'), 'RCT-UNO', '10')), { ok: true, texto: 'Reasignado al usuario 10.' });
  assert.deepStrictEqual(w.auditoria(), [
    ['fecha', '21', 'asignacion', 'RCT-UNO', '', 'UsuarioAsignado', '', '8', 'Asignado en Mis tareas', ''],
    ['fecha', '1', 'asignacion', 'RCT-UNO', '', 'UsuarioAsignado', '8', '10', 'Reasignado en Mis tareas', '']]);
  // Si lo cierran mientras se espera el candado, no se asigna.
  w.gas.candado.alTomar = () => { w.encabezado('CIC-ABIERTO')[5] = 'Finalizado'; };
  assert.deepStrictEqual(plano(w.c.conteoAsignar(t21, 'CIC-ABIERTO', '8')), { ok: false, error: 'Este conteo ya está cerrado.' });
  assert.strictEqual(w.asignado('CIC-ABIERTO'), '7');
  w.gas.candado.alTomar = null;
  // Con el candado ocupado, lo dice y no escribe.
  w.gas.candado.ocupado = true;
  const ocupado = plano(w.c.conteoAsignar(t21, 'RCT-DOS', '10'));
  w.gas.candado.ocupado = false;
  assert.deepStrictEqual([ocupado.ok, ocupado.error], [false, 'Otra persona está guardando. Intenta de nuevo.']);
  assert.strictEqual(w.asignado('RCT-DOS'), '');
});

test('4.7 · Mis tareas: de quién es cada una, primero las tuyas, después las por asignar; el recuento que no te toca, marcado', () => {
  const w = wms();
  const lista = plano(w.c.obtenerMisConteos(w.entrar('7'), 'x', '', '45dias'));
  const abiertas = lista.filter((t) => ['Abierto', 'Conteo Iniciado'].indexOf(t.estado) >= 0);
  assert.deepStrictEqual(abiertas.map((t) => [t.id, t.asignado, t.tuya, t.otraPersona]), [
    ['CIC-ABIERTO', '7', true, false],
    ['RCT-UNO', '', false, true],
    ['RCT-DOS', '', false, true],
    ['RCT-MANDO', '8', false, true]]);
  const del8 = plano(w.c.obtenerMisConteos(w.entrar('8'), 'x', '', '45dias')).filter((t) => t.estado === 'Abierto' || t.estado === 'Conteo Iniciado');
  assert.deepStrictEqual(del8.map((t) => [t.id, t.tuya, t.otraPersona]), [
    ['RCT-MANDO', true, false], ['RCT-UNO', false, false], ['RCT-DOS', false, true], ['CIC-ABIERTO', false, false]]);
  const cerrada = lista.find((t) => t.id === 'CIC-LISTO');
  assert.deepStrictEqual([cerrada.asignado, cerrada.otraPersona], ['7', false], 'lo cerrado no lleva la marca');
});

test('4.7 · la página: «Asignar» solo a los niveles 2 a 5 y al Admin, nunca en lo del Centro de mando, y las dos puertas con token', () => {
  const tareas = fs.readFileSync(path.join(WMS, 'JS_Tareas.html'), 'utf8');
  assert.match(tareas, /const TAREA_ASIGNAN_NIVELES = \[2, 3, 4, 5\];/);
  assert.match(tareas, /const conBoton = !esFinalizado && !t\.servicio && !delMando && puedoAsignarTareas\(\);/);
  assert.match(tareas, /runGoogleScript\('conteoPersonas', t\.id\)/);
  assert.match(tareas, /runGoogleScript\('conteoAsignar', t\.id, b\.getAttribute\('data-persona'\)\)/);
  assert.match(tareas, /if\(esFinalizado \|\| t\.servicio \|\| t\.otraPersona\) \{/, 'el recuento que no te toca se abre solo para leer');
  const inv = fs.readFileSync(path.join(WMS, 'Controller_Inventario.js'), 'utf8');
  assert.match(inv, /var CONTEO_ASIGNAN_NIVELES = \[2, 3, 4, 5\];/, 'la página y el servidor dicen lo mismo');
  const global = fs.readFileSync(path.join(WMS, 'Global_JS.html'), 'utf8');
  assert.match(global, /conteoPersonas: 1, conteoAsignar: 1,/);
});
