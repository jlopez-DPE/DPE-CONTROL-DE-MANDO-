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
const HISTORIAL = ['Fecha Registro', 'Conteo ID', 'Referencia', 'Proveedor', 'Almacén', 'Usuario', 'Placa Vehículo', 'Nombre Chofer',
  'Hora Llegada', 'Hora Salida', 'Documentos', 'Total Esperado', 'Total Recibido', 'Diferencia Global', 'Total Averías', 'URLs Fotos'];
const AUDITORIA = ['Fecha', 'UsuarioID', 'Accion', 'ConteoID', 'DetalleID', 'Campo', 'Antes', 'Despues', 'Motivo', 'CasoID'];
const OCUPADO = 'Otra persona está guardando. Intenta de nuevo.';
const MARCA_202 = 'FOTO_A_MEDIAS_CIC-PRUEBA-202';      // la marca «foto a medias» del conteo de prueba del 202 (propiedad del proyecto)
const RELLENO = 400;      // renglones de otros conteos, delante de los de la prueba: la hoja de verdad tiene miles

/** Un WMS de prueba: tres conteos abiertos (uno es una recepción) y una hoja de renglones con muchos renglones ajenos. */
function wms() {
  const gas = crearGas({ archivos: SERVIDOR });
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin de Prueba', 'clave-de-prueba-1', '101,202,203', 'ADMIN', true, 'dashboard,conteo,recepcion,ciclico,logistica,monitor', ''],
    ['7', 'Almacén 101', 'clave-de-prueba-7', '101', 'ALMACEN', true, 'conteo,recepcion,logistica', ''],
    ['9', 'Almacén 202', 'clave-de-prueba-9', '202', 'ALMACEN', true, 'conteo', ''],
    ['20', 'Compras de Prueba', 'clave-de-prueba-20', '101', 'COMPRAS', true, 'logistica', '']]);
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
    // El conteo del 202 todavía no se imprimió: sus renglones no tienen la foto de las existencias. Van en dos tramos.
    ['e1', 'CIC-PRUEBA-202', "'A1", 'Producto de prueba', 'CAJAS', 0, '', '', '', '', 0, '', '', 1, 0, '[]', ''],
    ['r1', 'REC-PRUEBA-101', "'A1", 'Producto de prueba', 'CAJAS', 6, '', '', '', '', 0, '', '', 1, 0, '[]', ''],
    ['e2', 'CIC-PRUEBA-202', "'A2", 'Otro producto de prueba', 'CAJAS', 0, '', '', '', '', 0, '', '', 1, 0, '[]', ''],
    ['e3', 'CIC-PRUEBA-202', "'A3", 'Tercer producto de prueba', 'CAJAS', 0, '', '', '', '', 0, '', '', 1, 0, '[]', '']]));
  gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  gas.hoja('WMS_Logistica_Historial', [HISTORIAL]);
  gas.props.set('WS_URL_DPE', 'http://sic-de-prueba'); gas.props.set('WS_URL_SIC', 'http://sic-de-prueba'); gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
  gas.props.set('DRIVE_FOLDER_ID', new gas.drive.Carpeta('Logistica').getId());        // la carpeta de las fotos de logística
  // El SIC de mentira: las existencias y el costo de los tres productos (para la foto al imprimir); lo demás, vacío.
  gas.sql = (sql) => (/Stock101_102/.test(sql) ? [
    { MasterArticuloID: 'A1', Stock101_102: 10, Stock202: 7, Stock203: 0, CostoConsolidado: 25 },
    { MasterArticuloID: 'A2', Stock101_102: 4, Stock202: 3, Stock203: 0, CostoConsolidado: 30 }] : []);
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
  assert.deepStrictEqual(Object.keys(r.ms.pasos).slice(-7), ['encabezado', 'bloqueo', 'ubicar', 'candado', 'renglon', 'escribir', 'asentar']);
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

// ── La hoja de prueba del clon ───────────────────────────────────────────────────────────────────────────────────────
/** Corre el texto de consola de la hoja de prueba del bloque E contra este servidor, como lo haría el navegador. */
function correrConsola(w, deLaPagina) {
  const vm = require('node:vm');
  const doc = fs.readFileSync(path.join(__dirname, '..', 'planificacion', 'fase-0', 'tanda-2-e-prueba-en-el-clon.md'), 'utf8');
  const bloque = /```js\r?\n([\s\S]*?)```/.exec(doc);
  assert.ok(bloque, 'la hoja de prueba trae el texto de la consola');
  const publicas = w.gas.correr('Object.getOwnPropertyNames(globalThis).filter(function (n) { return typeof globalThis[n] === "function" && !/_$/.test(n); })');
  const corredor = (ok, mal) => {
    const o = { withSuccessHandler: (f) => corredor(f, mal), withFailureHandler: (f) => corredor(ok, f) };
    publicas.forEach((n) => {
      o[n] = (...args) => setTimeout(() => {
        try { const r = w.gas.ctx[n](...JSON.parse(JSON.stringify(args))); if (ok) ok(r === undefined ? null : JSON.parse(JSON.stringify(r))); }
        catch (e) { if (mal) mal(e); }
      }, 0);
    });
    return o;
  };
  return new Promise((listo) => {
    const caja = Object.assign({ console: { log: (t) => listo(String(t)) }, setTimeout, clearTimeout, Date, Promise, google: { script: { run: corredor(null, null) } } }, deLaPagina || {});
    vm.runInContext(bloque[1], vm.createContext(caja));
  });
}
/** La pantalla del conteo, lo justo para el texto: la primera casilla (con su valor) y la celda del total. */
function pantallaDelConteo(w, token, conteoId, detalleId, valor, total) {
  return { currentUser: { token: token }, currentTaskId: conteoId, parseFloat, String, Object, Math,
    document: { querySelector: () => ({ dataset: { id: detalleId }, value: String(valor) }), getElementById: () => ({ innerText: String(total) }) } };
}

test('E · el texto de la consola de la hoja de prueba: todo OK contra este servidor, y delata lo que falle', async () => {
  const w = wms();
  const t7 = w.entrar('7');
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 2, total: 2.5 }]);
  const antes = w.auditoria().length;
  const salida = await correrConsola(w, pantallaDelConteo(w, t7, 'CIC-PRUEBA-101', 'd1', 2, 2.5));
  const lineas = salida.split('\n');
  assert.match(lineas[lineas.length - 1], /^FIN · todo OK · /, salida);
  assert.strictEqual(lineas.filter((l) => /^OK   .* → no existe para el navegador$/.test(l)).length, 5);
  const guardar = lineas.filter((l) => /^ {5}guardar \d: /.test(l));
  assert.strictEqual(guardar.length, 5);
  guardar.forEach((l, i) => assert.match(l, new RegExp('^     guardar ' + (i + 1) + ': guardó · ida y vuelta \\d+ ms · en el servidor: sesión \\d+ ms \\+ guardar \\d+ ms · pasos: .*encabezado \\d+, bloqueo \\d+, ubicar \\d+, candado \\d+, renglon \\d+, escribir \\d+, asentar \\d+ · filas de auditoría: 1$'), l));
  assert.ok(lineas.some((l) => /^OK   los cinco guardados pasaron y el renglón quedó como está en pantalla$/.test(l)));
  assert.ok(lineas.some((l) => /guardar, en el servidor: mediana \d+ ms \(antes de este cambio: unos 3300 ms\)$/.test(l)));
  assert.strictEqual(lineas.filter((l) => /^OK   .* → lo rechazó$/.test(l)).length, 3);
  // El renglón quedó como estaba, y en la auditoría quedaron las seis filas del ir y venir, a nombre de quien corrió la consola.
  assert.deepStrictEqual([w.renglon('d1')[9], w.renglon('d1')[12]], [2, 2.5]);
  const nuevas = w.auditoria().slice(antes).map((f) => f.slice(1));
  assert.deepStrictEqual(nuevas.map((f) => [f[0], f[1], f[2], f[3], f[4], f[5], f[6]]), [
    [7, 'cantidad', 'CIC-PRUEBA-101', 'd1', 'Total_Convertido', 2.5, 3.5], [7, 'cantidad', 'CIC-PRUEBA-101', 'd1', 'Total_Convertido', 3.5, 2.5],
    [7, 'cantidad', 'CIC-PRUEBA-101', 'd1', 'Total_Convertido', 2.5, 3.5], [7, 'cantidad', 'CIC-PRUEBA-101', 'd1', 'Total_Convertido', 3.5, 2.5],
    [7, 'cantidad', 'CIC-PRUEBA-101', 'd1', 'Total_Convertido', 2.5, 3.5], [7, 'cantidad', 'CIC-PRUEBA-101', 'd1', 'Total_Convertido', 3.5, 2.5]]);
  // No imprime nada de lo que el servidor devuelve: ni un mensaje, ni un dato.
  assert.ok(!/Vuelve a abrir|tiene que ser|Mis Tareas y ábrelo/.test(salida), 'los mensajes del servidor no salen en la consola');
  // Si el servidor dejara guardar una fórmula o un renglón ajeno, lo dice.
  const flojo = wms();
  const tf = flojo.entrar('7');
  flojo.gas.correr('guardarAvanceConteo = function (token, id, ups) { _sesion_(token); return { success: true, cambios: 1, ms: { sesion: 1, trabajo: 2, pasos: {} } }; };');
  const mal = await correrConsola(flojo, pantallaDelConteo(flojo, tf, 'CIC-PRUEBA-101', 'd1', 2, 2.5));
  assert.match(mal, /^MAL  un renglón que no es de este conteo → LO GUARDÓ$/m);
  assert.match(mal, /^MAL  una cantidad que no es un número → LO GUARDÓ$/m);
  assert.match(mal, /^MAL  un conteo que no existe → LO GUARDÓ$/m);
  assert.match(mal, /FIN · 3 MAL · /);
  // Sin un conteo abierto no guarda nada y dice qué hacer.
  const sin = await correrConsola(w, { currentUser: { token: t7 }, currentTaskId: null, document: { querySelector: () => null, getElementById: () => null } });
  assert.match(sin, /^Abre primero el conteo de prueba/);
});

test('E · un candado dentro de otro: el de dentro no lo suelta, y si algo falla se suelta igual', () => {
  const w = wms();
  const h = w.gas.candado.historia;
  const r = w.c._conCandado_(() => {
    const dentro = w.c._conCandado_(() => w.gas.candado.tomado);
    return { dentro: dentro, sigue: w.gas.candado.tomado };
  });
  assert.deepStrictEqual(plano(r), { dentro: true, sigue: true }, 'después del de dentro, el de fuera sigue con el candado');
  assert.deepStrictEqual(h, ['tomar', 'asentar', 'soltar'], 'se tomó y se soltó una sola vez');
  // Si lo de dentro falla, el candado se suelta y la falla sale.
  assert.throws(() => w.c._conCandado_(() => { throw new Error('falló al escribir'); }), /falló al escribir/);
  assert.strictEqual(w.gas.candado.tomado, false);
  assert.strictEqual(w.c._CANDADO_TOMADO_, 0);
  assert.strictEqual(w.c._conCandado_(() => 'bien'), 'bien', 'y el siguiente lo toma sin problema');
  // Ocupado: no corre nada.
  w.gas.candado.ocupado = true;
  let corrio = false;
  assert.deepStrictEqual(plano(w.c._conCandado_(() => { corrio = true; })), { success: false, ocupado: true, msg: OCUPADO });
  assert.strictEqual(corrio, false);
});

test('E · el candado y la auditoría no existen para el navegador', () => {
  const w = wms();
  for (const n of ['_conCandado_', '_auditar_', '_auditoriaHoja_', '_auditoriaProteger_', '_auditoriaValor_', '_mismoValor_', '_conteoEncabezado_', '_conteoFila_',
    '_conteoBloqueoREC_', '_conteoCerrado_', '_conteoNumero_', '_conteoFotoLlave_', '_conteoFotoAMedias_', '_renglonesAhora_']) {
    assert.strictEqual(typeof w.c[n], 'function', n + ' existe');
    assert.match(n, /_$/, n + ' termina en «_»: Apps Script no se la ofrece al navegador');
  }
});

// ── Las otras ocho acciones: el mismo candado y su fila de auditoría ─────────────────────────────────────────────────
/** Lo escrito en las hojas del WMS desde la última limpieza, y si todo fue con el candado tomado. */
function escrito(w, hojas) {
  const lista = w.gas.escrituras.filter((e) => hojas.indexOf(e.hoja) >= 0);
  return { cuantas: lista.length, conCandado: lista.every((e) => e.conCandado), hojas: Array.from(new Set(lista.map((e) => e.hoja))).sort() };
}
const HOJAS = ['WMS_Conteos_Header', 'WMS_Conteos_Detalle', 'WMS_Auditoria', 'WMS_Logistica_Historial'];
const ultima = (w) => { const f = w.auditoria(); return f.length ? f[f.length - 1].slice(1) : null; };
/** Con el candado ocupado la acción no escribe nada y lo dice. */
function ocupadoNoEscribe(w, llamar) {
  const antes = w.foto();
  w.gas.candado.ocupado = true;
  const r = plano(llamar());
  w.gas.candado.ocupado = false;
  assert.strictEqual(r.success, false, JSON.stringify(r));
  assert.strictEqual(r.msg, OCUPADO);
  assert.strictEqual(w.foto(), antes, 'no escribió nada');
}

test('E · imprimir: las existencias se leen una vez, se escriben por partes y se marcan completas al final', () => {
  const w = wms();
  const t9 = w.entrar('9');
  w.c._auditoriaHoja_();
  let lecturasSic = 0;
  const sic = w.gas.sql;
  w.gas.sql = (sql) => { if (/Stock101_102/.test(sql)) lecturasSic++; return sic(sql); };
  ocupadoNoEscribe(w, () => w.c.registrarImpresionConteo(t9, 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(w.gas.props.has(MARCA_202), false, 'con el candado ocupado ni la marca queda');
  lecturasSic = 0;
  w.limpiar();
  const r = plano(w.c.registrarImpresionConteo(t9, 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  assert.strictEqual(lecturasSic, 1, 'las existencias se leyeron del SIC una sola vez');
  // Las existencias y el costo del almacén 202, en cada renglón del conteo, y nada en el renglón ajeno del medio.
  assert.deepStrictEqual([w.renglon('e1').slice(6, 8), w.renglon('e2').slice(6, 8), w.renglon('e3').slice(6, 8)].map((x) => Array.from(x)), [[7, 25], [3, 30], [0, 0]]);
  assert.deepStrictEqual(Array.from(w.renglon('r1').slice(6, 8)), ['', ''], 'el renglón de otra tarea, entre los dos tramos, no se tocó');
  assert.strictEqual(w.encabezado('CIC-PRUEBA-202')[5], 'Conteo Iniciado');
  assert.deepStrictEqual(ultima(w), [9, 'imprimir', 'CIC-PRUEBA-202', '', 'Estado', 'Abierto', 'Conteo Iniciado', '', '']);
  // Por partes: cada tramo de renglones seguidos es una escritura, fuera del candado y asentada antes de la siguiente.
  const partes = w.gas.escrituras.filter((e) => e.hoja === 'WMS_Conteos_Detalle');
  assert.deepStrictEqual(partes.map((e) => [e.columna, e.filas, e.conCandado]), [[7, 1, false], [7, 2, false]]);
  // El estado y la fila de auditoría, al final y con el candado. Y la marca «a medias», puesta al empezar y quitada al completar.
  const final = w.gas.escrituras.filter((e) => e.hoja !== 'WMS_Conteos_Detalle');
  assert.ok(final.length === 2 && final.every((e) => e.conCandado), JSON.stringify(final));
  assert.deepStrictEqual(w.gas.candado.historia, ['tomar', 'asentar', 'soltar', 'asentar', 'asentar', 'tomar', 'asentar', 'soltar'],
    'candado para la marca; las dos partes, cada una asentada; candado para completar');
  assert.strictEqual(w.gas.props.has(MARCA_202), false, 'completa: sin marca');
  assert.strictEqual(w.gas.candado.tomado, false);
  // Otra vez: ya fue impresa (como antes).
  const otra = plano(w.c.registrarImpresionConteo(t9, 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(otra.success, false); assert.match(otra.msg, /ya fue impresa/);
  // Dos personas la imprimen a la vez: la segunda no pisa la foto de la primera.
  const w2 = wms();
  w2.gas.candado.alTomar = () => { w2.encabezado('CIC-PRUEBA-202')[5] = 'Conteo Iniciado'; w2.renglon('e1')[6] = 99; };
  const dos = plano(w2.c.registrarImpresionConteo(w2.entrar('9'), 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(dos.success, false); assert.match(dos.msg, /ya fue impresa/);
  assert.strictEqual(w2.renglon('e1')[6], 99, 'la foto de la primera sigue ahí');
  assert.deepStrictEqual(w2.auditoria(), []);
  assert.strictEqual(w2.gas.props.has(MARCA_202), false);
});

test('E · un conteo grande se escribe de 500 en 500 renglones', () => {
  const w = wms();
  const det = w.gas.hojas.get('WMS_Conteos_Detalle');
  w.gas.hojas.get('WMS_Conteos_Header').appendRow(['CIC-GRANDE-101', '2026-11-30 08:00:00', 'Inventario General', 'Conteo general de prueba', '101', 'Abierto', '7', 'Alta', '', '', '', '', '', '', '', '', '']);
  for (let i = 0; i < 1200; i++) det.appendRow(['g' + i, 'CIC-GRANDE-101', "'G" + i, 'Producto de prueba', 'CAJAS', 0, '', '', '', '', 0, '', '', 1, 0, '[]', '']);
  w.limpiar();
  const r = plano(w.c.registrarImpresionConteo(w.entrar('7'), 'CIC-GRANDE-101', 'Pedro', 'x'));
  assert.strictEqual(r.success, true, JSON.stringify(r));
  assert.deepStrictEqual(w.gas.escrituras.filter((e) => e.hoja === 'WMS_Conteos_Detalle').map((e) => e.filas), [500, 500, 200]);
  assert.ok(det.v.filter((f) => f[1] === 'CIC-GRANDE-101').every((f) => f[6] === 0 && f[7] === 0), 'los 1,200 con su foto');
  assert.strictEqual(w.gas.correr('CONTEO_FOTO_PARTE'), 500);
});

test('E · si la foto queda a medias, el conteo no se puede contar ni finalizar hasta reimprimirlo', () => {
  const w = wms();
  const t9 = w.entrar('9');
  w.gas.hojas.get('WMS_Conteos_Detalle').fallarEnLaEscritura = 2;          // la segunda parte no se escribe: la hoja se cae a mitad
  const mal = plano(w.c.registrarImpresionConteo(t9, 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(mal.success, false); assert.match(mal.msg, /quedó a medias/);
  assert.deepStrictEqual([w.renglon('e1')[6], w.renglon('e2')[6], w.renglon('e3')[6], w.encabezado('CIC-PRUEBA-202')[5]], [7, '', '', 'Abierto'],
    'un renglón con foto, dos sin ella, y el conteo sigue «Abierto»');
  assert.strictEqual(w.gas.props.get(MARCA_202), '0', 'queda la marca «a medias»');
  assert.deepStrictEqual(w.auditoria(), [], 'sin fila de auditoría: no se imprimió');
  assert.strictEqual(w.gas.candado.tomado, false);
  // No se puede contar...
  const antes = w.foto();
  const guardar = plano(w.c.guardarAvanceConteo(t9, 'CIC-PRUEBA-202', [{ detalleId: 'e1', cantidad: 5, total: 5 }]));
  assert.deepStrictEqual([guardar.success, guardar.fotoAMedias], [false, true], JSON.stringify(guardar));
  assert.match(guardar.msg, /quedó a medias al imprimir\. Vuelve a imprimirla/);
  // ...ni finalizar.
  const fin = plano(w.c.guardarYFinalizar(t9, 'CIC-PRUEBA-202', [], 'Cierre Usuario', 'x'));
  assert.strictEqual(fin.success, false); assert.match(fin.msg, /quedó a medias al imprimir/);
  assert.strictEqual(w.foto(), antes, 'ni el guardado ni el finalizar escribieron nada');
  // Los demás conteos se siguen contando.
  assert.strictEqual(w.c.guardarAvanceConteo(w.entrar('7'), 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 1, total: 1 }]).success, true);
  // Reimprimir: la foto se toma ENTERA otra vez, de una sola lectura (el SIC cambió entretanto: del producto A1 ya no hay 7 sino 9).
  w.gas.sql = (sql) => (/Stock101_102/.test(sql) ? [
    { MasterArticuloID: 'A1', Stock101_102: 10, Stock202: 9, Stock203: 0, CostoConsolidado: 26 },
    { MasterArticuloID: 'A2', Stock101_102: 4, Stock202: 3, Stock203: 0, CostoConsolidado: 30 }] : []);
  const bien = plano(w.c.registrarImpresionConteo(t9, 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(bien.success, true, JSON.stringify(bien));
  assert.deepStrictEqual([w.renglon('e1').slice(6, 8), w.renglon('e2').slice(6, 8), w.renglon('e3').slice(6, 8)].map((x) => Array.from(x)), [[9, 26], [3, 30], [0, 0]],
    'el renglón que ya tenía la foto vieja toma la nueva: todo el conteo es de la misma lectura');
  assert.strictEqual(w.encabezado('CIC-PRUEBA-202')[5], 'Conteo Iniciado');
  assert.strictEqual(w.gas.props.has(MARCA_202), false);
  assert.deepStrictEqual(ultima(w), [9, 'imprimir', 'CIC-PRUEBA-202', '', 'Estado', 'Abierto', 'Conteo Iniciado', 'La foto de existencias anterior quedó a medias: se tomó entera otra vez', '']);
  // Y ya se puede contar.
  assert.strictEqual(w.c.guardarAvanceConteo(t9, 'CIC-PRUEBA-202', [{ detalleId: 'e1', cantidad: 5, total: 5 }]).success, true);
});

test('E · la foto: si otra pantalla la está tomando se espera; si el SIC no contesta no se imprime nada; cancelar quita la marca', () => {
  const w = wms();
  const t9 = w.entrar('9');
  // Otra pantalla empezó hace un momento.
  w.gas.props.set(MARCA_202, String(Date.now()));
  const antes = w.foto();
  const enCurso = plano(w.c.registrarImpresionConteo(t9, 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(enCurso.success, false); assert.match(enCurso.msg, /se está imprimiendo en otra pantalla/);
  assert.strictEqual(w.foto(), antes);
  // Una marca de hace más de seis minutos es de una foto que murió: se reimprime.
  w.gas.props.set(MARCA_202, String(Date.now() - 7 * 60 * 1000));
  assert.strictEqual(w.c.registrarImpresionConteo(t9, 'CIC-PRUEBA-202', 'Pedro', 'x').success, true);
  assert.strictEqual(w.gas.props.has(MARCA_202), false);
  // El SIC no contesta: antes la foto se guardaba en ceros. Ahora no se imprime nada.
  const w2 = wms();
  w2.gas.sql = (sql) => { if (/Stock101_102/.test(sql)) throw new Error('el SIC no contesta'); return []; };
  const antes2 = w2.foto();
  const sinSic = plano(w2.c.registrarImpresionConteo(w2.entrar('9'), 'CIC-PRUEBA-202', 'Pedro', 'x'));
  assert.strictEqual(sinSic.success, false); assert.match(sinSic.msg, /No se pudieron leer las existencias del SIC/);
  assert.strictEqual(w2.foto(), antes2, 'nada escrito');
  assert.deepStrictEqual([w2.gas.props.has(MARCA_202), w2.encabezado('CIC-PRUEBA-202')[5], w2.gas.candado.historia.length], [false, 'Abierto', 0], 'ni marca, ni estado, ni candado');
  // Cancelar un conteo con la foto a medias quita la marca.
  const w3 = wms();
  w3.gas.props.set(MARCA_202, '0');
  assert.strictEqual(w3.c.cancelarConteo(w3.entrar('1'), 'CIC-PRUEBA-202', 'prueba', 'x').success, true);
  assert.strictEqual(w3.gas.props.has(MARCA_202), false);
});

test('E · agregar un producto a un conteo: la décima acción auditada, con candado y sin duplicar', () => {
  const w = wms();
  const t9 = w.entrar('9');
  w.c._auditoriaHoja_();
  const det = w.gas.hojas.get('WMS_Conteos_Detalle');
  const prod = { articuloId: 'A9', descripcion: '=PELIGRO()', umb: 'CAJAS' };
  ocupadoNoEscribe(w, () => w.c.agregarProductoExtraConteo(t9, 'CIC-PRUEBA-202', prod));
  w.limpiar();
  const r = plano(w.c.agregarProductoExtraConteo(t9, 'CIC-PRUEBA-202', prod));
  assert.deepStrictEqual(r, { success: true, msg: 'Producto agregado.' });
  const nuevo = det.v.find((f) => f[1] === 'CIC-PRUEBA-202' && f[2] === 'A9');
  assert.ok(nuevo, 'el renglón nuevo');
  assert.deepStrictEqual(Array.from(nuevo).slice(1, 16), ['CIC-PRUEBA-202', 'A9', '=PELIGRO()', 'CAJAS', 0, '', '', '', '', 0, 'Extra Manual', '', 1, 0, '[]'],
    'como antes; la descripción, como texto (en la hoja de verdad, con apóstrofo delante)');
  assert.deepStrictEqual(ultima(w), [9, 'agregar_producto', 'CIC-PRUEBA-202', nuevo[0], 'ArticuloID', '', 'A9', 'Extra Manual', '']);
  assert.deepStrictEqual(escrito(w, HOJAS), { cuantas: 2, conCandado: true, hojas: ['WMS_Auditoria', 'WMS_Conteos_Detalle'] });
  // El mismo otra vez: ya está, y no se anota nada.
  const n = w.auditoria().length;
  const otra = plano(w.c.agregarProductoExtraConteo(t9, 'CIC-PRUEBA-202', prod));
  assert.strictEqual(otra.success, false); assert.match(otra.msg, /ya está en la lista/);
  assert.strictEqual(w.auditoria().length, n);
  // Dos personas agregan el mismo a la vez: la segunda lo ve dentro del candado y no lo duplica.
  const w2 = wms();
  const det2 = w2.gas.hojas.get('WMS_Conteos_Detalle');
  w2.gas.candado.alTomar = () => { det2.appendRow(['otro', 'CIC-PRUEBA-202', "'A9", 'Extra de otra persona', 'CAJAS', 0, '', '', '', '', 0, 'Extra Manual', '', 1, 0, '[]']); };
  const dos = plano(w2.c.agregarProductoExtraConteo(w2.entrar('9'), 'CIC-PRUEBA-202', prod));
  assert.strictEqual(dos.success, false); assert.match(dos.msg, /ya está en la lista/);
  assert.strictEqual(det2.v.filter((f) => f[1] === 'CIC-PRUEBA-202' && f[2] === 'A9').length, 1);
  // Después de imprimir no se agrega; a un conteo que no existe, tampoco; y sin producto, menos.
  const impreso = plano(w.c.agregarProductoExtraConteo(w.entrar('7'), 'CIC-PRUEBA-101', { articuloId: 'A8', descripcion: 'x' }));
  assert.strictEqual(impreso.success, false); assert.match(impreso.msg, /después de imprimir o cerrar/);
  const noExiste = plano(w.c.agregarProductoExtraConteo(t9, 'CIC-NO-EXISTE', prod));
  assert.strictEqual(noExiste.success, false); assert.match(noExiste.msg, /no existe/);
  for (const sin of [null, {}, { articuloId: '  ' }, 'A9']) assert.strictEqual(w.c.agregarProductoExtraConteo(t9, 'CIC-PRUEBA-202', sin).success, false, JSON.stringify(sin));
  // Lo cierran mientras esta llamada esperaba el candado: no se agrega.
  const w3 = wms();
  w3.gas.candado.alTomar = () => { w3.encabezado('CIC-PRUEBA-202')[5] = 'Conteo Iniciado'; };
  const tarde = plano(w3.c.agregarProductoExtraConteo(w3.entrar('9'), 'CIC-PRUEBA-202', prod));
  assert.strictEqual(tarde.success, false); assert.match(tarde.msg, /después de imprimir o cerrar/);
});

test('E · finalizar: el estado y su fila de auditoría, con el candado; con diferencias no cambia nada', () => {
  const w = wms();
  const t7 = w.entrar('7');
  // Con diferencias (nada contado contra 10 y 4 de existencia): no finaliza ni anota.
  const dif = plano(w.c.guardarYFinalizar(t7, 'CIC-PRUEBA-101', [], 'Cierre Usuario', 'x'));
  assert.deepStrictEqual([dif.success, dif.status], [true, 'DIFERENCIA']);
  assert.strictEqual(w.encabezado('CIC-PRUEBA-101')[5], 'Conteo Iniciado');
  assert.deepStrictEqual(w.auditoria(), []);
  // Contado igual que la existencia: finaliza.
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 10, total: 10 }, { detalleId: 'd2', cantidad: 4, total: 4 }, { detalleId: 'd3', cantidad: 0, total: 0 }]);
  ocupadoNoEscribeEstado(w, 'CIC-PRUEBA-101', () => w.c.guardarYFinalizar(t7, 'CIC-PRUEBA-101', [], 'Cierre Usuario', 'x'));
  w.limpiar();
  const r = plano(w.c.guardarYFinalizar(t7, 'CIC-PRUEBA-101', [], 'Cierre Usuario', 'x'));
  assert.deepStrictEqual([r.success, r.status, r.msg], [true, 'OK', 'Conteo Finalizado'], JSON.stringify(r));
  const enc = w.encabezado('CIC-PRUEBA-101');
  assert.strictEqual(enc[5], 'Finalizado');
  assert.strictEqual(Object.prototype.toString.call(enc[8]), '[object Date]', 'con su fecha de cierre');
  assert.deepStrictEqual(ultima(w), [7, 'finalizar', 'CIC-PRUEBA-101', '', 'Estado', 'Conteo Iniciado', 'Finalizado', '', '']);
  const cabecera = w.gas.escrituras.filter((e) => e.hoja === 'WMS_Conteos_Header' || e.hoja === 'WMS_Auditoria');
  assert.ok(cabecera.length === 3 && cabecera.every((e) => e.conCandado), 'el estado, la fecha y la auditoría, con el candado');
  // Ya finalizado: no se vuelve a finalizar.
  const otra = plano(w.c.guardarYFinalizar(t7, 'CIC-PRUEBA-101', [], 'Cierre Usuario', 'x'));
  assert.strictEqual(otra.success, false); assert.match(otra.msg, /Tarea cerrada/);
});
/** Como ocupadoNoEscribe, pero mirando solo el estado y la auditoría (finalizar recalcula antes las diferencias, que sí se escriben). */
function ocupadoNoEscribeEstado(w, conteoId, llamar) {
  const antes = JSON.stringify([w.encabezado(conteoId), w.auditoria().length]);
  w.gas.candado.ocupado = true;
  const r = plano(llamar());
  w.gas.candado.ocupado = false;
  assert.strictEqual(r.success, false, JSON.stringify(r));
  assert.strictEqual(r.msg, OCUPADO);
  assert.strictEqual(JSON.stringify([w.encabezado(conteoId), w.auditoria().length]), antes, 'ni el estado ni la auditoría cambiaron');
}

test('E · mandar a recuento: el contador se lee dentro del candado; el recuento se crea fuera', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const items = [{ articuloId: 'A1', descripcion: 'Producto de prueba' }];
  w.c._auditoriaHoja_();        // ya existe: crearla es una escritura más, una sola vez en la vida
  ocupadoNoEscribe(w, () => w.c.cerrarConRecuento(t7, 'CIC-PRUEBA-101', 'Decisión Usuario', 'x', items));
  w.limpiar();
  const r = plano(w.c.cerrarConRecuento(t7, 'CIC-PRUEBA-101', 'Decisión Usuario', 'x', items));
  assert.deepStrictEqual([r.success, r.reenvios, r.restantes], [true, 1, 2], JSON.stringify(r));
  const enc = w.encabezado('CIC-PRUEBA-101');
  assert.deepStrictEqual([enc[5], enc[9], enc[11]], ['Cerrado', 'Reenvío 1/3: Decisión Usuario', 1]);
  assert.deepStrictEqual(ultima(w), [7, 'recuento', 'CIC-PRUEBA-101', '', 'Estado', 'Conteo Iniciado', 'Cerrado', 'Reenvío 1/3: Decisión Usuario', '']);
  // El estado, la nota, el contador y la auditoría, con el candado; el recuento nuevo (su encabezado y su renglón), fuera.
  const filaEnc = w.gas.hojas.get('WMS_Conteos_Header').v.indexOf(enc) + 1;
  const delConteo = w.gas.escrituras.filter((e) => (e.hoja === 'WMS_Conteos_Header' && e.fila === filaEnc) || e.hoja === 'WMS_Auditoria');
  assert.ok(delConteo.length === 4 && delConteo.every((e) => e.conCandado), JSON.stringify(delConteo));
  const recuento = w.gas.hojas.get('WMS_Conteos_Header').v.find((f) => f[14] === 'CIC-PRUEBA-101');
  assert.ok(recuento && /^RCT-/.test(recuento[0]) && recuento[2] === 'Recuento', 'se creó el recuento');
  assert.ok(w.gas.escrituras.filter((e) => e.hoja === 'WMS_Conteos_Header' && e.fila !== filaEnc).every((e) => !e.conCandado), 'el recuento se crea fuera del candado');
  // El límite se mira dentro: si otro reenvío llegó al tope mientras este esperaba, este no pasa.
  const w2 = wms();
  w2.gas.candado.alTomar = () => { w2.encabezado('CIC-PRUEBA-101')[11] = 3; };
  const tope = plano(w2.c.cerrarConRecuento(w2.entrar('7'), 'CIC-PRUEBA-101', 'Decisión Usuario', 'x', items));
  assert.deepStrictEqual([tope.success, tope.limitAlcanzado, tope.reenvios], [false, true, 3]);
  assert.strictEqual(w2.encabezado('CIC-PRUEBA-101')[5], 'Conteo Iniciado');
  assert.deepStrictEqual(w2.auditoria(), []);
  assert.ok(!w2.gas.hojas.get('WMS_Conteos_Header').v.some((f) => f[14] === 'CIC-PRUEBA-101'), 'y no se creó ningún recuento');
});

test('E · cerrar con ajuste, guardar la referencia del SIC y cancelar: candado, auditoría y el texto como texto', () => {
  const w = wms();
  const t7 = w.entrar('7'), t1 = w.entrar('1');
  w.c._auditoriaHoja_();        // ya existe: crearla es una escritura más, una sola vez en la vida
  // Ajuste: un motivo que empieza como fórmula entra como texto.
  ocupadoNoEscribe(w, () => w.c.cerrarConAjuste(t7, 'CIC-PRUEBA-101', 'faltaron 2 cajas', 'x'));
  w.limpiar();
  const aj = plano(w.c.cerrarConAjuste(t7, 'CIC-PRUEBA-101', '=1+1', 'x'));
  assert.strictEqual(aj.success, true, JSON.stringify(aj));
  assert.deepStrictEqual([w.encabezado('CIC-PRUEBA-101')[5], w.encabezado('CIC-PRUEBA-101')[9]], ['Cerrado con Ajuste', '=1+1'], 'el motivo quedó como texto (en la hoja de verdad, con apóstrofo delante)');
  assert.deepStrictEqual(ultima(w), [7, 'ajuste', 'CIC-PRUEBA-101', '', 'Estado', 'Conteo Iniciado', 'Cerrado con Ajuste', '=1+1', '']);
  assert.deepStrictEqual(escrito(w, HOJAS), { cuantas: 3, conCandado: true, hojas: ['WMS_Auditoria', 'WMS_Conteos_Header'] });

  // M2, pieza 4.6 (09/12/2026, quien opera: 2a): el número del SIC de un conteo «Cerrado con Ajuste» entra solo desde su
  // caso del Centro de mando. La pantalla del conteo ya no lo guarda, ni para el Admin: ni fila ni escritura.
  w.limpiar();
  const sinRef = plano(w.c.guardarReferenciaSIC(t1, 'CIC-PRUEBA-101', 'AJ-1'));
  assert.deepStrictEqual([sinRef.success, sinRef.msg], [false, 'Este conteo se ajusta desde el Centro de mando, con sus firmas.']);
  assert.deepStrictEqual([w.encabezado('CIC-PRUEBA-101')[10], w.gas.escrituras.length], ['', 0]);

  // Pieza 4.6 (dirección, 07/12/2026): cerrar con ajuste, con recuento o guardar la referencia piden además que el almacén
  // del conteo sea de quien entró. El 7 es del 101: el conteo del 202 no lo toca.
  const t9 = w.entrar('9');
  w.limpiar();
  for (const r of [w.c.cerrarConAjuste(t7, 'CIC-PRUEBA-202', 'no es mío', 'x'), w.c.cerrarConRecuento(t7, 'CIC-PRUEBA-202', 'no es mío', 'x', []),
    w.c.guardarReferenciaSIC(t7, 'CIC-PRUEBA-202', 'AJ-1')]) {
    assert.deepStrictEqual([plano(r).success, plano(r).msg], [false, 'Este conteo es del almacén 202, que no está entre los tuyos.']);
  }
  assert.deepStrictEqual([w.encabezado('CIC-PRUEBA-202')[5], w.gas.escrituras.length], ['Abierto', 0], 'ni estado ni escritura');

  // Referencia del SIC (de un conteo que no se cerró con ajuste): una fila solo si cambia.
  ocupadoNoEscribe(w, () => w.c.guardarReferenciaSIC(t9, 'CIC-PRUEBA-202', 'AJ-1'));
  w.limpiar();
  assert.strictEqual(w.c.guardarReferenciaSIC(t9, 'CIC-PRUEBA-202', 'AJ-1').success, true);
  assert.strictEqual(w.encabezado('CIC-PRUEBA-202')[10], 'AJ-1');
  assert.deepStrictEqual(ultima(w), [9, 'referencia_sic', 'CIC-PRUEBA-202', '', 'ReferenciaERP_Cierre', '', 'AJ-1', '', '']);
  assert.deepStrictEqual(escrito(w, HOJAS), { cuantas: 2, conCandado: true, hojas: ['WMS_Auditoria', 'WMS_Conteos_Header'] });
  const n = w.auditoria().length;
  w.limpiar();
  assert.strictEqual(w.c.guardarReferenciaSIC(t1, 'CIC-PRUEBA-202', 'AJ-1').success, true);
  assert.deepStrictEqual([w.auditoria().length, w.gas.escrituras.length], [n, 0], 'la misma referencia: ni fila ni escritura');
  w.c.guardarReferenciaSIC(t1, 'CIC-PRUEBA-202', 'AJ-2');
  assert.deepStrictEqual(ultima(w), [1, 'referencia_sic', 'CIC-PRUEBA-202', '', 'ReferenciaERP_Cierre', 'AJ-1', 'AJ-2', '', '']);
  assert.strictEqual(w.c.guardarReferenciaSIC(t1, 'CIC-NO-EXISTE', 'AJ-2').success, false);

  // Cancelar: solo el usuario 1, y el estado previo es el de ese instante.
  const no = plano(w.c.cancelarConteo(t7, 'CIC-PRUEBA-202', 'prueba', '1'));
  assert.strictEqual(no.success, false); assert.match(no.msg, /No autorizado/);
  ocupadoNoEscribe(w, () => w.c.cancelarConteo(t1, 'CIC-PRUEBA-202', 'prueba', 'x'));
  w.limpiar();
  const c = plano(w.c.cancelarConteo(t1, 'CIC-PRUEBA-202', 'prueba', 'x'));
  assert.strictEqual(c.success, true, JSON.stringify(c));
  const enc = w.encabezado('CIC-PRUEBA-202');
  assert.strictEqual(enc[5], 'Cancelado');
  assert.strictEqual(Object.prototype.toString.call(enc[8]), '[object Date]');
  assert.match(enc[9], /^CANCELADO \[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\]: prueba \(Estado previo: Abierto\)$/);
  assert.deepStrictEqual(ultima(w), [1, 'cancelar', 'CIC-PRUEBA-202', '', 'Estado', 'Abierto', 'Cancelado', 'prueba', '']);
  assert.deepStrictEqual(escrito(w, HOJAS), { cuantas: 4, conCandado: true, hojas: ['WMS_Auditoria', 'WMS_Conteos_Header'] });
});

test('E · la recepción física: lo que cambia en cada renglón y en el transporte, con el candado; las fotos no se pisan', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const transp = { placa: 'A123456', chofer: 'Chofer de Prueba', horaLlegada: '08:00', horaSalida: '09:10' };
  const items = [{ articuloId: 'A1', esperado: 6, recibido: 5, averiado: 1 }];
  ocupadoNoEscribe(w, () => w.c.guardarLogisticaAlmacen(t7, 'REC-PRUEBA-101', transp, ['F-001'], items, [], 'x'));
  w.limpiar();
  const r = plano(w.c.guardarLogisticaAlmacen(t7, 'REC-PRUEBA-101', transp, ['F-001'], items, [], 'x'));
  assert.deepStrictEqual(r, { success: true, msg: 'Recepción Física Guardada Correctamente.' });
  assert.deepStrictEqual([w.renglon('r1')[16], w.renglon('r1')[10]], [5, 1], 'lo recibido y lo averiado, en sus columnas');
  const enc = w.encabezado('REC-PRUEBA-101');
  assert.deepStrictEqual([enc[11], enc[12], JSON.parse(enc[13])], ['08:00', '09:10', { placa: 'A123456', chofer: 'Chofer de Prueba', docs: ['F-001'], fotos: [] }]);
  const hist = w.gas.hojas.get('WMS_Logistica_Historial').v;
  assert.strictEqual(hist.length, 2, 'una fila en el historial');
  assert.deepStrictEqual(Array.from(hist[1]).slice(1, 15), ['REC-PRUEBA-101', 'REC - PROVEEDOR DE PRUEBA SRL', 'PROVEEDOR DE PRUEBA SRL', 101, 'Almacén 101', 'A123456', 'Chofer de Prueba', '08:00', '09:10', 'F-001', 6, 5, -1, 1]);
  // La auditoría: el transporte (sin las direcciones de las fotos) y cada cantidad que cambió.
  const filas = w.auditoria().map((f) => f.slice(1));
  assert.deepStrictEqual(filas, [
    [7, 'recepcion_fisica', 'REC-PRUEBA-101', '', 'Transporte_Datos', '{"placa":"","chofer":"","docs":[],"fotos":0,"llegada":"","salida":""}',
      '{"placa":"A123456","chofer":"Chofer de Prueba","docs":["F-001"],"fotos":0,"llegada":"08:00","salida":"09:10"}', '', ''],
    [7, 'recepcion_fisica', 'REC-PRUEBA-101', 'r1', 'Cantidad_Recibida_Logistica', '', 5, '', ''],
    [7, 'recepcion_fisica', 'REC-PRUEBA-101', 'r1', 'Cantidad_Averiada', 0, 1, '', '']]);
  const e = escrito(w, HOJAS);
  assert.deepStrictEqual([e.conCandado, e.hojas], [true, HOJAS.slice().sort()], 'todo lo escrito, con el candado');
  // Lo mismo otra vez: el historial suma su fila (como antes) y la auditoría no, porque nada cambió.
  w.c.guardarLogisticaAlmacen(t7, 'REC-PRUEBA-101', transp, ['F-001'], items, [], 'x');
  assert.deepStrictEqual([w.gas.hojas.get('WMS_Logistica_Historial').v.length, w.auditoria().length], [3, 3]);
  // Las fotos que ya tenía se leen dentro del candado: si otra persona subió una mientras esta esperaba, no se pierde.
  w.gas.candado.alTomar = () => { const o = JSON.parse(enc[13]); o.fotos = ['https://drive.google.com/file/d/de-otra-persona/view']; enc[13] = JSON.stringify(o); };
  w.c.guardarLogisticaAlmacen(t7, 'REC-PRUEBA-101', transp, ['F-001'], items, [], 'x');
  assert.deepStrictEqual(JSON.parse(w.encabezado('REC-PRUEBA-101')[13]).fotos, ['https://drive.google.com/file/d/de-otra-persona/view']);
  assert.strictEqual(w.auditoria().length, 3, 'la foto de la otra persona no es un cambio de este guardado');
  // Una foto nueva: sube a Drive fuera del candado, se suma a las que había y la auditoría dice cuántas, no dónde están.
  const foto = { data: Buffer.from('foto de prueba').toString('base64'), mimeType: 'image/jpeg', fileName: 'foto.jpg' };
  w.c.guardarLogisticaAlmacen(t7, 'REC-PRUEBA-101', transp, ['F-001'], items, [foto], 'x');
  assert.strictEqual(JSON.parse(w.encabezado('REC-PRUEBA-101')[13]).fotos.length, 2);
  assert.match(ultima(w)[5], /"fotos":1/); assert.match(ultima(w)[6], /"fotos":2/);
  assert.ok(!/drive\.google/.test(JSON.stringify(w.auditoria())), 'las direcciones de las fotos no van a la auditoría');
});

test('E · el cierre de Compras: las dos celdas y su fila de auditoría, con el candado', () => {
  const w = wms();
  const t20 = w.entrar('20');
  w.c._auditoriaHoja_();
  const docs = [{ doc: 'F-001', entryID: '12345' }, { doc: 'F-002', entryID: '12346' }];
  ocupadoNoEscribe(w, () => w.c.cerrarConciliacionCompras(t20, 'REC-PRUEBA-101', docs, 'x'));
  w.limpiar();
  const r = plano(w.c.cerrarConciliacionCompras(t20, 'REC-PRUEBA-101', docs, 'x'));
  assert.deepStrictEqual(r, { success: true, msg: 'Entrada SIC Confirmada. Estado Logístico actualizado.' });
  const enc = w.encabezado('REC-PRUEBA-101');
  assert.deepStrictEqual([JSON.parse(enc[15]), enc[16], enc[5]], [[{ doc: 'F-001', entryID: '12345', fileUrl: null }, { doc: 'F-002', entryID: '12346', fileUrl: null }], 'Exportado ERP', 'Abierto'],
    'el estado de logística cambia; el del conteo no');
  assert.deepStrictEqual(ultima(w), [20, 'cierre_compras', 'REC-PRUEBA-101', '', 'Estado_Logistica', '', 'Exportado ERP', 'F-001 → 12345; F-002 → 12346', '']);
  assert.deepStrictEqual(escrito(w, HOJAS), { cuantas: 3, conCandado: true, hojas: ['WMS_Auditoria', 'WMS_Conteos_Header'] });
});

// ── La fila recordada (01/12/2026) ───────────────────────────────────────────────────────────────────────────────────
// Medido dentro del clon por la autoprueba: de 1,941 ms que tardaba guardar un renglón, 454 se iban en ubicar el conteo
// y 679 en ubicar el renglón, leyendo columnas enteras. Ahora se recuerda en qué fila está cada uno, y esa fila se
// comprueba siempre antes de usarla.

test('E · la segunda vez que se guarda un renglón no se lee ninguna columna entera: se va a la fila recordada y se comprueba', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const enc = w.gas.hojas.get('WMS_Conteos_Header'), det = w.gas.hojas.get('WMS_Conteos_Detalle');
  assert.strictEqual(plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 3, total: 3 }])).success, true);
  w.limpiar();
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 4, total: 4 }]));
  assert.deepStrictEqual([r.success, r.cambios, w.renglon('d2')[9], w.renglon('d2')[12]], [true, 1, 4, 4]);
  // Del encabezado: la fila del conteo, dos veces (al ubicarlo y dentro del candado). De los renglones: las dos celdas
  // que dicen cuál es y de qué conteo, y el renglón que se escribe. Antes: una columna de 60 filas y dos de 400.
  assert.deepStrictEqual([enc.lecturas, enc.celdasLeidas, det.lecturas, det.celdasLeidas], [2, 30, 2, 15]);
  // Otro renglón del mismo conteo, que nadie había guardado: el primer guardado del conteo ya recordó TODOS sus renglones
  // (quien cuenta guarda cada renglón una vez: sin esto, cada uno volvería a leer las dos columnas enteras).
  assert.deepStrictEqual([...w.gas.cache.keys()].filter((k) => k.startsWith('wms_fd_')).sort(), ['wms_fd_d1', 'wms_fd_d2', 'wms_fd_d3'], 'los de este conteo, y solo esos');
  w.limpiar();
  assert.strictEqual(plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd3', cantidad: 1, total: 1 }])).success, true);
  assert.deepStrictEqual([enc.lecturas, enc.celdasLeidas, det.lecturas, det.celdasLeidas], [2, 30, 2, 15]);
  // El primer guardado de OTRO conteo sí lee las dos columnas, una vez.
  w.limpiar();
  assert.strictEqual(plano(w.c.guardarAvanceConteo(w.entrar('1'), 'CIC-PRUEBA-202', [{ detalleId: 'e2', cantidad: 1, total: 1 }])).success, true);
  assert.ok(det.celdasLeidas > 2 * RELLENO, 'el primer guardado de un conteo lo ubica leyendo las dos columnas');
  w.limpiar();
  assert.strictEqual(plano(w.c.guardarAvanceConteo(w.entrar('1'), 'CIC-PRUEBA-202', [{ detalleId: 'e3', cantidad: 1, total: 1 }])).success, true);
  assert.strictEqual(det.celdasLeidas, 15, 'y el segundo, de otro renglón, ya no');
});

test('E · si alguien borra filas más arriba, la fila recordada ya no cuadra: se busca como siempre y se escribe en el renglón que es', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const enc = w.gas.hojas.get('WMS_Conteos_Header'), det = w.gas.hojas.get('WMS_Conteos_Detalle');
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 1, total: 1 }]);
  w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 2, total: 2 }]);
  // Se borra un renglón viejo y un conteo viejo, los dos más arriba: todo lo de abajo sube una fila. Donde estaba d2
  // ahora está d3, y donde estaba el conteo del 101 ahora está el del 202.
  det.deleteRow(10);
  enc.deleteRow(5);
  const filaVieja = Number(w.gas.cache.get('wms_fd_d2'));
  assert.strictEqual(det.v[filaVieja - 1][0], 'd3', 'la fila recordada de d2 ahora es la de d3');
  const antes = JSON.stringify([w.renglon('d1'), w.renglon('d3'), w.encabezado('CIC-PRUEBA-202')]);
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 7, total: 7.5 }]));
  assert.deepStrictEqual([r.success, r.cambios], [true, 1], JSON.stringify(r));
  assert.deepStrictEqual([w.renglon('d2')[9], w.renglon('d2')[12]], [7, 7.5], 'se escribió en d2');
  assert.strictEqual(JSON.stringify([w.renglon('d1'), w.renglon('d3'), w.encabezado('CIC-PRUEBA-202')]), antes, 'los vecinos quedaron como estaban');
  const fila = w.auditoria().pop();
  assert.deepStrictEqual([fila[3], fila[4], fila[6], fila[7]], ['CIC-PRUEBA-101', 'd2', 2, 7.5], 'la fila de auditoría es la de d2, con su antes');
  // Y ya quedó recordada la fila nueva: el guardado siguiente vuelve a ser corto.
  assert.strictEqual(Number(w.gas.cache.get('wms_fd_d2')), filaVieja - 1);
  w.limpiar();
  assert.strictEqual(plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', [{ detalleId: 'd2', cantidad: 8, total: 8 }])).success, true);
  assert.deepStrictEqual([enc.celdasLeidas, det.celdasLeidas], [30, 15]);
});

test('E · la fila recordada no abre ninguna puerta: un renglón de otro conteo, uno que ya no existe y un nombre absurdo se rechazan igual', () => {
  const w = wms();
  const t1 = w.entrar('1');
  // Los dos renglones quedan recordados, cada uno guardado en SU conteo.
  assert.strictEqual(plano(w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-202', [{ detalleId: 'e1', cantidad: 5, total: 5 }])).success, true);
  assert.strictEqual(plano(w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 1, total: 1 }])).success, true);
  const antes = w.foto();
  let r = plano(w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'e1', cantidad: 9, total: 9 }]));
  assert.deepStrictEqual([r.success, r.msg], [false, 'Ese renglón no es de este conteo. Vuelve a abrir el conteo.']);
  // Uno recordado y bueno junto a uno ajeno: no se guarda ninguno de los dos.
  r = plano(w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 9, total: 9 }, { detalleId: 'e1', cantidad: 9, total: 9 }]));
  assert.deepStrictEqual([r.success, r.msg], [false, 'Ese renglón no es de este conteo. Vuelve a abrir el conteo.']);
  // El renglón recordado desaparece de la hoja.
  const det = w.gas.hojas.get('WMS_Conteos_Detalle');
  const guardado = det.v.splice(det.v.findIndex((f) => f[0] === 'd1'), 1)[0];
  r = plano(w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 9, total: 9 }]));
  assert.deepStrictEqual([r.success, r.msg], [false, 'Un renglón ya no está en este conteo. Vuelve a abrir el conteo.']);
  det.v.splice(RELLENO + 1, 0, guardado);
  // Un identificador larguísimo no llega a la caché ni rompe nada.
  r = plano(w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'x'.repeat(400), cantidad: 1, total: 1 }]));
  assert.deepStrictEqual([r.success, r.msg], [false, 'Un renglón ya no está en este conteo. Vuelve a abrir el conteo.']);
  assert.strictEqual([...w.gas.cache.keys()].filter((k) => k.length > 150).length, 0);
  assert.strictEqual(w.foto(), antes, 'en todo eso no se escribió nada');
  // Un conteo que no existe sigue sin existir, y uno cerrado sigue cerrado aunque su fila esté recordada.
  assert.deepStrictEqual(plano(w.c.guardarAvanceConteo(t1, 'CIC-NO-EXISTE', [{ detalleId: 'd1', cantidad: 1, total: 1 }])).success, false);
  w.encabezado('CIC-PRUEBA-101')[5] = 'Finalizado';
  r = plano(w.c.guardarAvanceConteo(t1, 'CIC-PRUEBA-101', [{ detalleId: 'd1', cantidad: 3, total: 3 }]));
  assert.deepStrictEqual([r.success, r.cerrado], [false, true]);
});

test('E · un guardado de muchos renglones (finalizar) los ubica de una sola leída, como siempre, y no llena la caché', () => {
  const w = wms();
  const t7 = w.entrar('7');
  const det = w.gas.hojas.get('WMS_Conteos_Detalle');
  for (let i = 0; i < 60; i++) det.appendRow(['m' + i, 'CIC-PRUEBA-101', "'M" + i, 'Producto de más', 'CAJAS', 0, 1, 1, '', '', 0, '', '', 1, 0, '[]', '']);
  w.limpiar();
  const muchos = [];
  for (let i = 0; i < 60; i++) muchos.push({ detalleId: 'm' + i, cantidad: 1, total: 1 });
  const r = plano(w.c.guardarAvanceConteo(t7, 'CIC-PRUEBA-101', muchos));
  assert.deepStrictEqual([r.success, r.cambios], [true, 60]);
  assert.strictEqual([...w.gas.cache.keys()].filter((k) => k.startsWith('wms_fd_')).length, 0, 'más de 50 renglones no se recuerdan');
  assert.ok(det.lecturas <= 2, 'los ubicó con ' + det.lecturas + ' lecturas');
});
