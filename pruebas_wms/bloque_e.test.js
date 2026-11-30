// bloque_e.test.js — Fase 0, tanda 2, bloque E (30/11/2026): guardar rápido, el candado y WMS_Auditoria.
//
// Lo que decidió la dirección el 30/11/2026 y aquí se cuida:
//   - guardar un renglón lee solo lo necesario (antes leía enteras las dos hojas de conteos);
//   - el conteo tiene que existir y estar abierto, y el renglón tiene que ser de ese conteo;
//   - el candado va solo alrededor de la escritura y de su fila de auditoría; ocupado más de 10 s, la pantalla lo dice;
//   - WMS_Auditoria: una fila solo cuando el valor cambia, con el antes y el después; protegida.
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

const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];
const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID',
  'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot',
  'Costo_Snapshot', 'Conteo_Cajas', 'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja',
  'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];
const AUDITORIA = ['Fecha', 'UsuarioID', 'Accion', 'ConteoID', 'DetalleID', 'Campo', 'Antes', 'Despues', 'Motivo', 'CasoID'];
const OCUPADO = 'Otra persona está guardando. Intenta de nuevo.';
const RELLENO = 400;      // renglones de otros conteos, delante de los de la prueba: la hoja de verdad tiene miles

/** Un WMS de prueba: tres conteos abiertos (uno es una recepción) y una hoja de renglones con muchos renglones ajenos. */
function wms() {
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo,recepcion,ciclico,logistica,monitor', ''],
    ['7', 'Almacén 101', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'conteo,recepcion,logistica', ''],
    ['9', 'Almacén 202', 'clave-de-prueba-9', '202', 'ALMACEN', true, 'conteo', '']]);
  const hoy = new Date().toISOString().slice(0, 10) + ' 08:00:00';
  const viejos = [];
  for (let i = 0; i < 60; i++) viejos.push(['CIC-VIEJO-' + i, hoy, 'Ciclico', 'Conteo viejo', '101', 'Cerrado', '7', 'Media', '', '', '', '', '', '{"placa":"X"}', '', '', '']);
  gas.hoja('WMS_Conteos_Header', [HEADER].concat(viejos, [
    ['CIC-PRUEBA-101', hoy, 'Ciclico', 'Cíclico de prueba', '101', 'Conteo Iniciado', '7', 'Media', '', '', '', '', '', '', '', '', ''],
    ['CIC-PRUEBA-202', hoy, 'Ciclico', 'Cíclico de prueba', '202', 'Abierto', '9', 'Media', '', '', '', '', '', '', '', '', ''],
    ['REC-PRUEBA-101', hoy, 'Recepcion', 'REC - PROVEEDOR DE PRUEBA SRL', '101', 'Abierto', '7', 'Alta', '', '', '', '', '', '', '', '', '']]));
  const ajenos = [];
  for (let i = 0; i < RELLENO; i++) ajenos.push(['v' + i, 'CIC-VIEJO-' + (i % 60), "'A" + i, 'Producto viejo', 'CAJAS', 0, 5, 10, '', 5, 0, '', 5, 1, 0, '[]', '']);
  gas.hoja('WMS_Conteos_Detalle', [DETALLE].concat(ajenos, [
    ['d1', 'CIC-PRUEBA-101', "'A1", 'Producto de prueba', 'CAJAS', 0, 10, 25, '', '', 0, '', '', 1, 0, '[]', ''],
    ['d2', 'CIC-PRUEBA-101', "'A2", 'Otro producto de prueba', 'CAJAS', 0, 4, 30, '', '', 0, '', '', 1, 0, '[]', ''],
    ['d3', 'CIC-PRUEBA-101', "'A3", 'Tercer producto de prueba', 'CAJAS', 0, 0, 12, '', '', 0, '', '', 1, 0, '[]', ''],
    ['e1', 'CIC-PRUEBA-202', "'A1", 'Producto de prueba', 'CAJAS', 0, 7, 25, '', '', 0, '', '', 1, 0, '[]', ''],
    ['r1', 'REC-PRUEBA-101', "'A1", 'Producto de prueba', 'CAJAS', 6, '', '', '', '', 0, '', '', 1, 0, '[]', '']]));
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  const cache = gas.ctx.CacheService.getScriptCache();
  const w = { gas, c: gas.ctx };
  w.entrar = (id) => { const t = gas.ctx.Utilities.getUuid(); cache.put('wms_tok_' + t, JSON.stringify({ id, verMoneda: false, verIA: false, almacenes: [] }), 21600); return t; };
  w.encabezado = (id) => gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[0] === id);
  w.renglon = (id) => gas.hojas.get('WMS_Conteos_Detalle').v.find((f) => f[0] === id);
  // Las filas salen del contexto del servidor de prueba: se devuelven como listas de aquí (la fecha, como fecha).
  w.auditoria = () => { const h = gas.hojas.get('WMS_Auditoria'); return h ? h.v.slice(1).map((f) => Array.from(f)) : []; };
  w.foto = () => JSON.stringify([gas.hojas.get('WMS_Conteos_Header').v, gas.hojas.get('WMS_Conteos_Detalle').v, w.auditoria()]);
  w.limpiar = () => { gas.escrituras.length = 0; gas.candado.historia.length = 0; for (const h of gas.hojas.values()) { h.lecturas = 0; h.celdasLeidas = 0; } };
  return w;
}
/** Un turno de la cola de llegadas, con su REC, atendido en la mini app o aquí. */
function turno(w, conteoId, atendidoEn) {
  const fila = L.TURNOS_COLUMNAS.map((col) => ({ TurnoID: 'T-1', ConteoID: conteoId, AtendidoEn: atendidoEn, Almacen: '101', Estado: 'Atendido' }[col] || ''));
  w.gas.hojas.get('WMS_Recepcion_Llegada').appendRow(fila);
}

// ── Guardar un renglón: rápido ───────────────────────────────────────────────────────────────────────────────────────
test('E · guardar un renglón lee solo lo necesario: no las hojas enteras', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const enc = w.gas.hojas.get('WMS_Conteos_Header'), det = w.gas.hojas.get('WMS_Conteos_Detalle'), cola = w.gas.hojas.get('WMS_Recepcion_Llegada');
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 1, total: 1 }]);      // la primera crea la hoja de auditoría
  w.limpiar();
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  assert.deepStrictEqual([w.renglon('d2')[9], w.renglon('d2')[12]], [3, 3.5], 'lo digitado y el total, en sus columnas');
  const filasEnc = enc.v.length, filasDet = det.v.length;
  // Encabezados: la columna de los números de conteo y la fila del conteo (dos veces: antes y dentro del candado).
  assert.ok(enc.celdasLeidas <= filasEnc + 2 * 15, 'del encabezado leyó ' + enc.celdasLeidas + ' celdas de ' + filasEnc * HEADER.length);
  // Renglones: las dos columnas que ubican y el renglón que se escribe. Antes: la hoja entera (17 columnas).
  assert.ok(det.celdasLeidas <= 2 * filasDet + 13, 'de los renglones leyó ' + det.celdasLeidas + ' celdas de ' + filasDet * DETALLE.length);
  assert.ok(det.celdasLeidas < filasDet * DETALLE.length / 5, 'menos de la quinta parte de la hoja');
  assert.ok(enc.lecturas <= 3 && det.lecturas <= 2, 'pocas lecturas: ' + enc.lecturas + ' del encabezado y ' + det.lecturas + ' de los renglones');
  // Un conteo cíclico nunca está en la cola de llegadas: para ese no se lee.
  assert.strictEqual(cola.lecturas || 0, 0, 'no leyó la cola de llegadas');
  // Lo que tardó cada parte, en su orden.
  assert.deepStrictEqual(Object.keys(r.ms.pasos).slice(-6), ['encabezado', 'bloqueo', 'ubicar', 'candado', 'renglon', 'escribir']);
});

test('E · una recepción que lleva la mini app sigue siendo de solo lectura aquí; la que se atiende aquí, se guarda', () => {
  const w = wms();
  const t7 = w.entrar('7');
  turno(w, 'REC-PRUEBA-101', 'Servicio');
  const antes = w.foto();
  const r = plano(w.c.guardarAvanceConteo(t7, 'REC-PRUEBA-101', [{ detalleId: 'r1', cantidad: 6, total: 6 }]));
  assert.deepStrictEqual([r.success, r.isBlocked], [false, true], JSON.stringify(r));
  assert.match(r.msg, /la lleva el servicio de recepción/);
  assert.strictEqual(w.foto(), antes, 'no escribió nada');
  // La misma REC, atendida en el WMS: se guarda.
  const w2 = wms();
  turno(w2, 'REC-PRUEBA-101', 'WMS');
  const r2 = plano(w2.c.guardarAvanceConteo(w2.entrar('7'), 'REC-PRUEBA-101', [{ detalleId: 'r1', cantidad: 6, total: 6 }]));
  assert.strictEqual(r2.success, true, JSON.stringify(r2));
  assert.deepStrictEqual([w2.renglon('r1')[9], w2.renglon('r1')[12]], [6, 6]);
});

// ── El conteo existe y está abierto; el renglón es de ese conteo ─────────────────────────────────────────────────────
test('E · el conteo tiene que existir y estar abierto', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const antes = w.foto();
  const no = plano(w.c.guardarAvanceConteo(t7, 'CIC-NO-EXISTE', [{ detalleId: 'd1', cantidad: 2, total: 2 }]));
  assert.strictEqual(no.success, false); assert.match(no.msg, /no existe/);
  for (const estado of ['Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Cancelado', 'Cancelado - No Cumplimiento', 'Exportado ERP', 'Completado', 'Ajustado']) {
    w.encabezado('CIC-PRUEBA-101')[5] = estado;
    const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 2, total: 2 }]));
    assert.deepStrictEqual([r.success, r.cerrado], [false, true], estado + ': ' + JSON.stringify(r));
    assert.match(r.msg, /Tarea cerrada/);
  }
  w.encabezado('CIC-PRUEBA-101')[5] = 'Conteo Iniciado';
  assert.strictEqual(w.foto(), antes, 'nada de eso escribió');
  assert.deepStrictEqual(w.gas.candado.historia, [], 'ni tomó el candado');
  for (const estado of ['Abierto', 'Alta', 'Conteo Iniciado', 'En Recuento', 'Pendiente']) {
    w.encabezado('CIC-PRUEBA-101')[5] = estado;
    assert.strictEqual(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 2, total: 2 }]).success, true, estado);
  }
});

test('E · el renglón tiene que ser de ese conteo: si uno no lo es, no se escribe ninguno', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const antes = w.foto();
  const ajeno = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'e1', cantidad: 9, total: 9 }]));
  assert.strictEqual(ajeno.success, false); assert.match(ajeno.msg, /no es de este conteo/);
  const mezcla = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 1, total: 1 }, { detalleId: 'e1', cantidad: 9, total: 9 }]));
  assert.strictEqual(mezcla.success, false); assert.match(mezcla.msg, /no es de este conteo/);
  const inventado = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'no-existe', cantidad: 1, total: 1 }]));
  assert.strictEqual(inventado.success, false); assert.match(inventado.msg, /ya no está en este conteo/);
  for (const sin of [[{ cantidad: 1, total: 1 }], [null], ['d1'], [{ detalleId: '  ', cantidad: 1, total: 1 }]]) {
    const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', sin));
    assert.strictEqual(r.success, false, JSON.stringify(sin)); assert.match(r.msg, /Falta el renglón/);
  }
  assert.strictEqual(w.foto(), antes, 'nada de eso escribió');
  assert.deepStrictEqual(w.gas.candado.historia, [], 'ni tomó el candado');
});

test('E · lo que se guarda son números: un texto no entra en la hoja (ni una fórmula)', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const antes = w.foto();
  for (const malo of ['=1+1', 'doce', '', null, {}, [1], true, Infinity, NaN]) {
    for (const u of [{ detalleId: 'd1', cantidad: malo, total: 1 }, { detalleId: 'd1', cantidad: 1, total: malo }]) {
      const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [u]));
      assert.strictEqual(r.success, false, JSON.stringify(u)); assert.match(r.msg, /tiene que ser un número/);
    }
  }
  assert.strictEqual(w.foto(), antes, 'nada de eso escribió');
  // Un número escrito como texto vale como número; y si el mismo renglón viene dos veces, vale lo último.
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: '4', total: '4.5' }, { detalleId: 'd1', cantidad: 5, total: 5.5 }]));
  assert.deepStrictEqual([r.success, r.cambios], [true, 1], JSON.stringify(r));
  assert.deepStrictEqual([w.renglon('d1')[9], w.renglon('d1')[12]], [5, 5.5]);
  // Sin renglones (así llama «Finalizar»): contesta bien y no toca nada.
  w.limpiar();
  assert.deepStrictEqual(plano(w.c.guardarAvanceConteo_('CIC-PRUEBA-101', [], null, '7')), { success: true, cambios: 0 });
  assert.deepStrictEqual([w.gas.escrituras.length, w.gas.candado.historia.length], [0, 0]);
});

// ── El candado ───────────────────────────────────────────────────────────────────────────────────────────────────────
test('E · el candado va solo alrededor de la escritura y de su fila de auditoría, y se suelta con lo escrito ya asentado', () => {
  const w = wms();
  const t7 = w.entrar('7');
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 1, total: 1 }]);
  w.limpiar();
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.strictEqual(r.success, true);
  const h = w.gas.candado.historia;
  assert.deepStrictEqual([h[0], h[h.length - 1], h[h.length - 2]], ['tomar', 'soltar', 'asentar'], 'se toma, se asienta lo escrito y se suelta: ' + h.join(', '));
  assert.strictEqual(h.filter((x) => x === 'tomar').length, 1, 'una sola vez');
  const escritas = w.gas.escrituras.filter((e) => e.hoja === 'WMS_Conteos_Detalle' || e.hoja === 'WMS_Auditoria');
  assert.deepStrictEqual(escritas.map((e) => e.hoja).sort(), ['WMS_Auditoria', 'WMS_Conteos_Detalle', 'WMS_Conteos_Detalle'], 'las dos celdas y la fila de auditoría');
  assert.ok(escritas.every((e) => e.conCandado), 'todo lo escrito, con el candado tomado');
  // Las lecturas grandes (ubicar el conteo y los renglones) van fuera: dentro solo se leen dos filas.
  assert.strictEqual(w.gas.candado.tomado, false, 'y queda suelto');
});

test('E · con el candado ocupado más de 10 segundos no se guarda y la respuesta lo dice', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const antes = w.foto();
  w.gas.candado.ocupado = true;
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.deepStrictEqual([r.success, r.ocupado, r.msg], [false, true, OCUPADO], JSON.stringify(r));
  assert.strictEqual(w.foto(), antes, 'no escribió');
  assert.ok(r.ms, 'y también dice cuánto tardó');
  assert.strictEqual(w.c.CANDADO_ESPERA_MS, 10000);
  w.gas.candado.ocupado = false;
  assert.strictEqual(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]).success, true, 'al soltarse, guarda');
});

test('E · dentro del candado se vuelve a mirar: si cerraron el conteo mientras esperaba, no se guarda', () => {
  const w = wms();
  const t7 = w.entrar('7');
  w.gas.candado.alTomar = () => { w.encabezado('CIC-PRUEBA-101')[5] = 'Finalizado'; };       // otra persona lo finalizó mientras esta esperaba
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.deepStrictEqual([r.success, r.cerrado], [false, true], JSON.stringify(r));
  assert.deepStrictEqual([w.renglon('d2')[9], w.renglon('d2')[12]], ['', ''], 'no escribió');
  assert.deepStrictEqual(w.auditoria(), [], 'ni anotó nada');
  assert.strictEqual(w.gas.candado.tomado, false, 'y soltó el candado');
  // Y si la hoja cambió de sitio (alguien borró un renglón de arriba), no escribe en el renglón de otro: pide repetir.
  const w2 = wms();
  w2.gas.candado.alTomar = () => { w2.gas.hojas.get('WMS_Conteos_Detalle').v.splice(5, 1); };
  const r2 = plano(w2.c.guardarAvanceConteo(w2.entrar('7'), 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.deepStrictEqual([r2.success, r2.reintentar], [false, true], JSON.stringify(r2));
  assert.ok(w2.gas.hojas.get('WMS_Conteos_Detalle').v.every((f) => f[9] !== 3 && f[12] !== 3.5), 'no escribió en ningún renglón');
});

// ── WMS_Auditoria ────────────────────────────────────────────────────────────────────────────────────────────────────
test('E · WMS_Auditoria: una fila solo cuando el valor cambia, con el antes, el después y quién', () => {
  const w = wms();
  const t7 = w.entrar('7'), t1 = w.entrar('1');
  assert.strictEqual(w.gas.hojas.get('WMS_Auditoria'), undefined, 'la hoja no existe hasta el primer cambio');
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]);
  let filas = w.auditoria();
  assert.strictEqual(filas.length, 1);
  assert.ok(Object.prototype.toString.call(filas[0][0]) === '[object Date]', 'la fecha es una fecha');
  assert.deepStrictEqual(filas[0].slice(1), [7, 'cantidad', 'CIC-PRUEBA-101', 'd2', 'Total_Convertido', '', 3.5, '', ''], 'quién, qué, dónde, antes y después');
  // El mismo valor otra vez (un autoguardado que no cambia nada): ni fila ni escritura.
  w.limpiar();
  const igual = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.deepStrictEqual([igual.success, igual.cambios], [true, 0]);
  assert.strictEqual(w.auditoria().length, 1, 'sin fila nueva');
  assert.deepStrictEqual(w.gas.escrituras, [], 'y sin escribir nada');
  // Otra persona lo cambia: su fila, con el antes de verdad.
  w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 4 }]);
  filas = w.auditoria();
  assert.deepStrictEqual(filas[1].slice(1), [1, 'cantidad', 'CIC-PRUEBA-101', 'd2', 'Total_Convertido', 3.5, 4, '', '']);
  // Cambia solo lo digitado (el total queda igual): la fila dice ese campo.
  w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 2, total: 4 }]);
  assert.deepStrictEqual(w.auditoria()[2].slice(1), [1, 'cantidad', 'CIC-PRUEBA-101', 'd2', 'Conteo_Unidades', 3, 2, '', '']);
  // «Sin contar» no es cero: poner cero en un renglón vacío es un cambio, y queda anotado.
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd3', cantidad: 0, total: 0 }]);
  assert.deepStrictEqual(w.auditoria()[3].slice(1), [7, 'cantidad', 'CIC-PRUEBA-101', 'd3', 'Total_Convertido', '', 0, '', '']);
  assert.deepStrictEqual([w.renglon('d3')[9], w.renglon('d3')[12]], [0, 0]);
  assert.strictEqual(w.auditoria().length, 4);
});

test('E · WMS_Auditoria nace con sus columnas y protegida: la editan la cuenta dueña y la del WMS, nadie más', () => {
  const w = wms();
  w.c.guardarAvanceConteo(w.entrar('7'), 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]);
  const hoja = w.gas.hojas.get('WMS_Auditoria');
  assert.deepStrictEqual(Array.from(hoja.v[0]), AUDITORIA);
  assert.deepStrictEqual(Array.from(w.c.AUDITORIA_COLUMNAS), AUDITORIA);
  assert.deepStrictEqual(hoja.proteccion.editores, ['dueno@prueba.test', 'quien-corre@prueba.test'], 'se quitó al otro editor');
  assert.strictEqual(hoja.proteccion.dominio, false, 'y al dominio');
  assert.match(hoja.proteccion.descripcion, /Solo la cuenta dueña la edita/);
  // Si no se puede proteger, la auditoría no se pierde: la fila queda y el aviso también.
  const w2 = wms();
  const real = w2.gas.ctx.SpreadsheetApp.getActiveSpreadsheet().insertSheet;
  w2.gas.ctx.SpreadsheetApp.getActiveSpreadsheet().insertSheet = (n) => { const h = real(n); h.noSePuedeProteger = true; return h; };
  const r = plano(w2.c.guardarAvanceConteo(w2.entrar('7'), 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3.5 }]));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  assert.strictEqual(w2.auditoria().length, 1);
  assert.ok(w2.gas.log.some((l) => /WMS_Auditoria quedó sin proteger/.test(l)), 'queda el aviso');
});

test('E · _auditar_: lo que escribe una persona no se ejecuta en la hoja, y acepta el número del caso', () => {
  const w = wms();
  assert.strictEqual(w.c._auditoriaValor_('=IMPORTRANGE("x")'), '\'=IMPORTRANGE("x")');
  assert.strictEqual(w.c._auditoriaValor_('+1'), "'+1"); assert.strictEqual(w.c._auditoriaValor_('-5 cajas'), "'-5 cajas"); assert.strictEqual(w.c._auditoriaValor_('@x'), "'@x");
  assert.strictEqual(w.c._auditoriaValor_(-5), -5); assert.strictEqual(w.c._auditoriaValor_('faltaron 2'), 'faltaron 2'); assert.strictEqual(w.c._auditoriaValor_(null), '');
  const n = w.c._auditar_({ id: '7' }, 'cancelar', [{ conteoId: 'CIC-PRUEBA-101', campo: 'Estado', antes: 'Abierto', despues: 'Cancelado', motivo: '=HYPERLINK("x")', casoId: 'C-12' }, null,
    { conteoId: 'CIC-PRUEBA-202', campo: 'Estado', antes: 'Abierto', despues: 'Cancelado' }]);
  assert.strictEqual(n, 2);
  const filas = w.auditoria();
  assert.deepStrictEqual(filas[0].slice(1), [7, 'cancelar', 'CIC-PRUEBA-101', '', 'Estado', 'Abierto', 'Cancelado', '=HYPERLINK("x")', 'C-12'], 'el motivo quedó como texto');
  assert.deepStrictEqual(filas[1].slice(1), [7, 'cancelar', 'CIC-PRUEBA-202', '', 'Estado', 'Abierto', 'Cancelado', '', '']);
  assert.strictEqual(w.c._auditar_('7', 'cancelar', []), 0);
  // _mismoValor_: sin contar no es cero; 12 y «12» sí son lo mismo.
  assert.deepStrictEqual([w.c._mismoValor_('', 0), w.c._mismoValor_(0, ''), w.c._mismoValor_('', ''), w.c._mismoValor_(12, '12'), w.c._mismoValor_(3.5, 3.5), w.c._mismoValor_(3, 4), w.c._mismoValor_(null, '')],
    [false, false, true, true, true, false, true]);
});

test('E · el candado y la auditoría no existen para el navegador', () => {
  const w = wms();
  for (const n of ['_conCandado_', '_auditar_', '_auditoriaHoja_', '_auditoriaProteger_', '_auditoriaValor_', '_mismoValor_', '_conteoEncabezado_', '_conteoFila_',
    '_conteoBloqueoREC_', '_conteoCerrado_', '_conteoNumero_']) {
    assert.strictEqual(typeof w.c[n], 'function', n + ' existe');
    assert.match(n, /_$/, n + ' termina en «_»: Apps Script no se la ofrece al navegador');
  }
});
