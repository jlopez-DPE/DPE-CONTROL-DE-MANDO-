// Pruebas de WMS - CLON/Turnos_Logica.js (node --test pruebas_wms/)
// Funciones puras: se cargan con require, sin Apps Script.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');

const RAIZ = path.resolve(__dirname, '..');
const L = require(path.join(RAIZ, 'WMS - CLON', 'Turnos_Logica.js'));
const casos = JSON.parse(fs.readFileSync(path.join(RAIZ, 'turnos', 'casos_validacion.json'), 'utf8'));
const E = L.TURNOS_ESTADOS;

test('documento de factura: los mismos casos que el servicio Python', () => {
  for (const c of casos.factura) {
    const r = L.turnosValidarFactura(c.entrada);
    assert.equal(r.error === null, c.ok, 'factura «' + c.entrada + '»: ' + r.error);
    if (c.ok) assert.equal(r.valor, c.valor);
  }
  for (const c of casos.clave_factura) assert.equal(L.turnosClaveFactura(c.entrada), c.clave, 'clave de «' + c.entrada + '»');
  assert.equal(L.turnosValidarNCF, undefined, 'el NCF ya no se valida');
});

test('placa y motivo: los mismos casos que el servicio Python', () => {
  for (const c of casos.placa) {
    const r = L.turnosValidarPlaca(c.placa, c.motivo, c.texto);
    const ok = Object.keys(r.errores).length === 0;
    assert.equal(ok, c.ok, JSON.stringify(c) + ' → ' + JSON.stringify(r.errores));
    if (c.ok) {
      assert.equal(r.placa, c.placa_n);
      assert.equal(r.motivo, c.motivo_n);
      if ('texto_n' in c) assert.equal(r.motivoTexto, c.texto_n);
    } else {
      assert.ok(c.error_en in r.errores, 'error en ' + c.error_en + ': ' + JSON.stringify(r.errores));
    }
  }
});

test('registro del encargado: junta todos los errores', () => {
  const r = L.turnosValidarRegistro({ chofer: '', factura: '', placa: '', placaMotivo: '' });
  assert.deepEqual(Object.keys(r.errores).sort(), ['chofer', 'factura', 'placa']);
  const ok = L.turnosValidarRegistro({ chofer: 'Juan Pérez', factura: ' 6231-2333 ', placa: '', placaMotivo: 'NO_SE_VE' });
  assert.deepEqual(ok.errores, {});
  assert.equal(ok.datos.factura, '6231-2333');
  assert.equal(ok.datos.placaMotivo, 'No se ve la placa');
});

test('horario L-V 07:00-19:00: sábado y domingo fuera, bordes', () => {
  const h = 'L-V 07:00-19:00';
  assert.equal(L.turnosEnHorario(h, 1, '07:00'), true);    // lunes 7:00 entra
  assert.equal(L.turnosEnHorario(h, 5, '18:59'), true);    // viernes 18:59
  assert.equal(L.turnosEnHorario(h, 5, '19:00'), false);   // 19:00 ya no
  assert.equal(L.turnosEnHorario(h, 3, '06:59'), false);
  assert.equal(L.turnosEnHorario(h, 6, '10:00'), false);   // sábado: no se recibe
  assert.equal(L.turnosEnHorario(h, 0, '10:00'), false);   // domingo
  assert.equal(L.turnosEnHorario('L,X,V 08:00-12:00; S 08:00-10:00', 6, '09:00'), true);
  assert.equal(L.turnosEnHorario('L,X,V 08:00-12:00; S 08:00-10:00', 2, '09:00'), false);
  assert.throws(() => L.turnosParsearHorario('lunes a viernes'), /no válido/);
  assert.throws(() => L.turnosParsearHorario('L-V 19:00-07:00'), /no válido/);
});

test('estados: la tabla del plan', () => {
  const yo = { usuarioId: '7', atendidoPor: '7' }, otro = { usuarioId: '8', atendidoPor: '7' };
  assert.equal(L.turnosTransicion(E.ESPERA, 'atender', otro).nuevo, E.ATENCION);
  assert.equal(L.turnosTransicion(E.ATENCION, 'atender', yo).ok, true, 'reabrir el propio');
  assert.equal(L.turnosTransicion(E.ATENCION, 'atender', otro).ok, false, 'el de otro no');
  assert.equal(L.turnosTransicion(E.ATENCION, 'soltar', yo).nuevo, E.ESPERA);
  assert.equal(L.turnosTransicion(E.ATENCION, 'soltar', otro).ok, false);
  assert.equal(L.turnosTransicion(E.ATENCION, 'soltar', { ...otro, esAdmin: true }).ok, true);
  assert.equal(L.turnosTransicion(E.ATENCION, 'crearREC', yo).nuevo, E.ATENDIDO);
  assert.equal(L.turnosTransicion(E.ATENCION, 'crearREC', otro).ok, false);
  assert.equal(L.turnosTransicion(E.ESPERA, 'crearREC', yo).ok, false, 'sin atender no hay REC');
  assert.equal(L.turnosTransicion(E.ATENCION, 'rechazar', yo).nuevo, E.RECHAZADO);
  assert.equal(L.turnosTransicion(E.ESPERA, 'cancelar', otro).nuevo, E.CANCELADO);
  assert.equal(L.turnosTransicion(E.ATENCION, 'cancelar', otro).ok, false);
  assert.equal(L.turnosTransicion(E.ATENDIDO, 'cancelar', { ...yo, esAdmin: false, recCancelada: true }).ok, false);
  assert.equal(L.turnosTransicion(E.ATENDIDO, 'cancelar', { ...yo, esAdmin: true, recCancelada: false }).ok, false);
  assert.equal(L.turnosTransicion(E.ATENDIDO, 'cancelar', { ...yo, esAdmin: true, recCancelada: true }).nuevo, E.CANCELADO);
  for (const fin of [E.RECHAZADO, E.CANCELADO]) {
    for (const a of ['atender', 'soltar', 'crearREC', 'rechazar', 'cancelar']) {
      assert.equal(L.turnosTransicion(fin, a, { ...yo, esAdmin: true, recCancelada: true }).ok, false, fin + ' es final: ' + a);
    }
  }
});

test('clave de duplicado: RNC + factura (solo letras y números, sin ceros al frente), o DPE:proveedor + factura', () => {
  assert.equal(L.turnosClaveDuplicado('1-01-23456-7', 8, ' 6231-2333'), '101234567|62312333');
  assert.equal(L.turnosClaveDuplicado('1-01-23456-7', 8, '6231 2333'), '101234567|62312333', 'escrita distinto, misma factura');
  assert.equal(L.turnosClaveDuplicado('1-01-23456-7', 8, '0006231-2333'), '101234567|62312333', 'con ceros al frente, misma factura (D11)');
  assert.equal(L.turnosClaveDuplicado('1-01-23456-7', 8, 'FA-0458429'), '101234567|FA0458429', 'los ceros internos se quedan');
  assert.notEqual(L.turnosClaveDuplicado('1-01-23456-7', 8, '0009744'), L.turnosClaveDuplicado('1-30-00001-1', 9, '0009744'), 'misma factura, otro RNC: otra llave');
  assert.equal(L.turnosClaveDuplicado('', 8, 'a31-006168'), 'DPE:8|A31006168');
  assert.equal(L.turnosClaveDuplicado(null, '39', 'F-1'), 'DPE:39|F1');
});

test('referencia de la REC: el formato que lee el cierre', () => {
  assert.equal(L.turnosReferenciaREC('PLASTIFAR SA', '14/10'), 'REC - PLASTIFAR SA - 14/10');
  const ref = L.turnosReferenciaREC('ACME - DIVISIÓN NORTE', '14/10');
  assert.equal(ref.split(' - ')[1], 'ACME – DIVISIÓN NORTE', 'el nombre no se parte');
});

// ── lo pendiente ──
const oc = (o) => Object.assign({ orden: '10102337', fecha: '2026-08-20', referencia: '', articuloId: '1652', masterId: '1652',
  factor: 1, descripcion: 'VASO #7', cantidad: 0, oferta: 0, recCantidad: 0, recOferta: 0 }, o);

test('pendiente del SIC: cantidad − entradas, por OC y master', () => {
  const f = L.turnosCalcularPendiente([oc({ cantidad: 100, recCantidad: 30 })], []);
  assert.equal(f.length, 1);
  assert.equal(f[0].pendienteSIC, 70);
  assert.equal(f[0].pendiente, 70);
});

test('oferta (D9): (cantidad + oferta) − (entradas + oferta recibida)', () => {
  // OC de 100 + 10 de oferta; entraron 100 + 0: falta la oferta
  let f = L.turnosCalcularPendiente([oc({ cantidad: 100, oferta: 10, recCantidad: 100, recOferta: 0 })], []);
  assert.equal(f[0].pendiente, 10, 'la oferta que no llegó sigue pendiente');
  // entraron 100 + 10: nada pendiente
  f = L.turnosCalcularPendiente([oc({ cantidad: 100, oferta: 10, recCantidad: 100, recOferta: 10 })], []);
  assert.equal(f[0].pendiente, 0);
  // oferta recibida de más no vuelve negativo el pendiente
  f = L.turnosCalcularPendiente([oc({ cantidad: 50, oferta: 0, recCantidad: 50, recOferta: 5 })], []);
  assert.equal(f[0].pendiente, 0);
  // parcial: 60 + 6 de 100 + 10
  f = L.turnosCalcularPendiente([oc({ cantidad: 100, oferta: 10, recCantidad: 60, recOferta: 6 })], []);
  assert.equal(f[0].pendiente, 44);
});

test('factor: presentaciones al master', () => {
  const f = L.turnosCalcularPendiente([
    oc({ articuloId: '1653', masterId: '1652', factor: 12, cantidad: 5 }),        // 5 cajas de 12
    oc({ articuloId: '1652', masterId: '1652', factor: 1, cantidad: 7 })])        // 7 unidades
  ;
  assert.equal(f.length, 1);
  assert.equal(f[0].pendiente, 67);
  assert.deepEqual(f[0].articulos.sort(), ['1652', '1653']);
});

test('REC abierta sin entrada en el SIC: descuenta lo esperado; con lo recibido de Logística, eso', () => {
  const lineas = [oc({ cantidad: 100 })];
  const rec = (o) => Object.assign({ conteoId: 'REC-1', estado: 'Abierto', entradaERP: false, estadoLogistica: '',
    lineas: [{ masterId: "'1652", esperado: 100, recibido: null, ordenes: [{ orden: '10102337' }] }] }, o);
  assert.equal(L.turnosCalcularPendiente(lineas, [rec()])[0].pendiente, 0, 'la misma OC no se ofrece dos veces');
  const parcial = rec({ lineas: [{ masterId: '1652', esperado: 100, recibido: 40, ordenes: [{ orden: '10102337' }] }] });
  assert.equal(L.turnosCalcularPendiente(lineas, [parcial])[0].pendiente, 60, 'entrega parcial: se ofrece el resto');
  assert.equal(L.turnosCalcularPendiente(lineas, [rec({ estado: 'Cancelado' })])[0].pendiente, 100, 'REC cancelada: no descuenta');
  assert.equal(L.turnosCalcularPendiente(lineas, [rec({ estado: 'Cancelado - No Cumplimiento' })])[0].pendiente, 100);
  assert.equal(L.turnosCalcularPendiente(lineas, [rec({ entradaERP: true })])[0].pendiente, 100, 'con entrada: ya la descuenta el SIC');
  assert.equal(L.turnosCalcularPendiente(lineas, [rec({ estadoLogistica: 'Exportado ERP' })])[0].pendiente, 100);
  const f = L.turnosCalcularPendiente(lineas, [rec()])[0];
  assert.deepEqual(f.recs, ['REC-1']);
  assert.equal(f.reservado, 100);
});

test('REC con cantidad por OC: tope exacto; REC vieja con varias OC: de la más vieja a la más nueva', () => {
  const lineas = [oc({ orden: 'A', fecha: '2026-07-01', cantidad: 50 }), oc({ orden: 'B', fecha: '2026-09-01', cantidad: 50 })];
  const nueva = { conteoId: 'REC-2', estado: 'Abierto', lineas: [{ masterId: '1652', esperado: 30, recibido: null,
    ordenes: [{ orden: 'B', cantidad: 30 }] }] };
  let f = L.turnosCalcularPendiente(lineas, [nueva]);
  assert.deepEqual(f.map((x) => [x.orden, x.pendiente]), [['A', 50], ['B', 20]]);
  const vieja = { conteoId: 'REC-3', estado: 'Finalizado', lineas: [{ masterId: '1652', esperado: 70, recibido: null,
    ordenes: [{ orden: 'B' }, { orden: 'A' }] }] };
  f = L.turnosCalcularPendiente(lineas, [vieja]);
  assert.deepEqual(f.map((x) => [x.orden, x.pendiente]), [['A', 0], ['B', 30]], 'primero la A (más vieja)');
  // una OC que no es de este proveedor no estorba
  const ajena = { conteoId: 'REC-4', estado: 'Abierto', lineas: [{ masterId: '1652', esperado: 10, ordenes: [{ orden: 'Z' }] }] };
  assert.deepEqual(L.turnosCalcularPendiente(lineas, [ajena]).map((x) => x.pendiente), [50, 50]);
});

test('OC por mes: el último mes, y cada búsqueda un mes más atrás', () => {
  assert.equal(L.turnosRestarMeses('2026-10-14', 1), '2026-09-14');
  assert.equal(L.turnosRestarMeses('2026-10-14', 10), '2025-12-14', 'cruza el año');
  assert.equal(L.turnosRestarMeses('2026-03-31', 1), '2026-02-28', 'fin de mes');
  assert.equal(L.turnosRestarMeses('2024-03-31', 1), '2024-02-29', 'año bisiesto');
  const filas = L.turnosCalcularPendiente([
    oc({ orden: 'VIEJA', fecha: '2020-01-09', cantidad: 5 }),
    oc({ orden: 'NUEVA', fecha: '2026-10-01', cantidad: 5 }),
    oc({ orden: 'MEDIA', fecha: '2026-08-20', cantidad: 5 }),
    oc({ orden: 'SIN', fecha: '2026-10-02', cantidad: 5, recCantidad: 5 })], []);
  let r = L.turnosOCsDesde(filas, L.turnosRestarMeses('2026-10-14', 1), '2026-10-14');
  assert.deepEqual(r.ocs.map((o) => o.orden), ['NUEVA'], 'un mes: solo la de octubre (SIN no tiene pendiente)');
  assert.equal(r.masAntiguas, 2);
  assert.equal(r.desde, '2026-09-14');
  r = L.turnosOCsDesde(filas, L.turnosRestarMeses('2026-10-14', 2), '2026-10-14');
  assert.deepEqual(r.ocs.map((o) => o.orden), ['NUEVA', 'MEDIA'], 'dos meses: entra la de agosto, más recientes primero');
  assert.equal(r.masAntiguas, 1);
  r = L.turnosOCsDesde(filas, L.turnosRestarMeses('2026-10-14', 82), '2026-10-14');
  assert.deepEqual(r.ocs.map((o) => o.orden), ['NUEVA', 'MEDIA', 'VIEJA']);
  assert.equal(r.masAntiguas, 0);
  assert.equal(r.ocs[2].dias > 2000, true);
});

test('armar la REC: solo lo marcado; lo no marcado queda «no vino»; no esperados con comentario', () => {
  const filas = L.turnosCalcularPendiente([
    oc({ orden: 'A', articuloId: '1652', masterId: '1652', cantidad: 10, descripcion: 'VASO 7' }),
    oc({ orden: 'A', articuloId: '2000', masterId: '2000', cantidad: 4, descripcion: 'PLATO' }),
    oc({ orden: 'B', articuloId: '1652', masterId: '1652', cantidad: 6, fecha: '2026-09-01' })], []);
  const r = L.turnosArmarItemsREC(filas, { ocs: ['A', 'B'], marcados: [{ orden: 'A', masterId: '1652' }, { orden: 'B', masterId: '1652' }],
    noEsperados: [{ articuloId: '3000', descripcion: 'TAPA' }, { articuloId: '1652', descripcion: 'VASO 7' }] });
  assert.deepEqual(r.errores, []);
  assert.deepEqual(r.items.map((i) => [i.articuloId, i.cantidadEsperada, JSON.stringify(i.ordenes)]), [
    ['1652', 10, '[{"orden":"A","cantidad":10}]'], ['1652', 6, '[{"orden":"B","cantidad":6}]'],
    ['3000', 0, '[]'], ['1652', 0, '[]']]);
  const plato = r.productos.find((p) => p.masterId === '2000');
  assert.equal(plato.vino, false, 'el plato no se marcó: queda como no vino, sin borrarse');
  assert.equal(r.productos.filter((p) => p.noEsperado).length, 2);
  assert.equal(r.comentarios['3000'], L.TURNOS_COMENTARIO_NO_ESPERADO);
  assert.equal(r.comentarios['1652'], 'Incluye no esperado: 1652', 'comparte master con un producto de la OC');
});

test('armar la REC: lo que manda el navegador no es la verdad', () => {
  const filas = L.turnosCalcularPendiente([oc({ orden: 'A', cantidad: 10 }), oc({ orden: 'B', cantidad: 0 })], []);
  assert.match(L.turnosArmarItemsREC(filas, { ocs: [], marcados: [] }).errores.join(), /al menos una OC/);
  assert.match(L.turnosArmarItemsREC(filas, { ocs: ['A'], marcados: [] }).errores.join(), /Marque al menos un producto/);
  assert.match(L.turnosArmarItemsREC(filas, { ocs: ['A'], marcados: [{ orden: 'C', masterId: '1652' }] }).errores.join(), /no está elegida/);
  assert.match(L.turnosArmarItemsREC(filas, { ocs: ['B'], marcados: [{ orden: 'B', masterId: '1652' }] }).errores.join(), /ya no tiene pendiente/);
  assert.match(L.turnosArmarItemsREC(filas, { ocs: ['A'], marcados: [{ orden: 'A', masterId: '1652' }], noEsperados: [{ articuloId: '1;DROP' }] }).errores.join(), /no válido/);
});

test('consulta de OC: sin CTE ni comentarios de línea, sin límite de fecha, con oferta', () => {
  const q = L.turnosSqlOCs('dbSICdPlasticosEdison2020', '8', '101');
  assert.equal(/\bWITH\s+\w+\s+AS\s*\(/i.test(q), false, 'sin CTE');
  assert.equal(q.includes('--'), false, 'sin comentarios de línea');
  assert.equal(/DATEADD|GETDATE/i.test(q), false, 'sin ventana de fecha');
  assert.match(q, /o\.Estado = 'Abierta'/);
  assert.match(q, /CantidadOferta/);
  assert.match(q, /ProveedorID = 8 AND d\.SucursalID = 101/);
  assert.equal(L.turnosSqlOCs('db', "8; DROP TABLE x", '101').includes('DROP'), false, 'el proveedor va como número');
  assert.throws(() => L.turnosSqlOCs("db; x", 8, 101), /no válido/);
});

test('destinatarios: activos con rol COMPRAS y ese almacén', () => {
  const v = [['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'],
    ['1', 'A', 'x', '101,202', 'COMPRAS', true, '', 'a@x.com'],
    ['2', 'B', 'x', 101203, 'COMPRAS', 'TRUE', '', 'b@x.com'],
    ['3', 'C', 'x', '101', 'ADMIN', true, '', 'c@x.com'],
    ['4', 'D', 'x', '101', 'COMPRAS', false, '', 'd@x.com'],
    ['5', 'E', 'x', '203', 'COMPRAS', true, '', 'e@x.com'],
    ['6', 'F', 'x', '101', 'compras', true, '', 'sin-arroba']];
  assert.deepEqual(L.turnosDestinatariosCompras(v, '101'), ['a@x.com', 'b@x.com']);
  assert.deepEqual(L.turnosDestinatariosCompras(v, '203'), ['b@x.com', 'e@x.com']);
});

test('filas por encabezado: texto con apóstrofo donde Sheets lo convertiría', () => {
  const enc = ['TurnoID', 'Placa', 'FacturaProveedor', 'Otra', 'NumeroTurno'];
  const fila = L.turnosObjetoAFila(enc, { TurnoID: 'u1', Placa: '123456', FacturaProveedor: '90541310', NumeroTurno: '12' }, ['x', 'y', 'z', 'conservar', 'w']);
  assert.deepEqual(fila, ['u1', "'123456", "'90541310", 'conservar', "'12"]);
  assert.deepEqual(L.turnosFilaAObjeto(enc, ['a', 'b']), { TurnoID: 'a', Placa: 'b', FacturaProveedor: '', Otra: '', NumeroTurno: '' });
  assert.equal(L.TURNOS_COLUMNAS.includes('NCF'), false, 'la pestaña ya no tiene NCF');
});

test('transporte de la REC: docs con el documento de la factura, fotos, sin placa con su motivo', () => {
  const t = JSON.parse(L.turnosTransporteDatos({ turnoId: 'u1', placa: '', placaMotivo: 'No tiene placa', chofer: 'Juan',
    factura: '6231-2333', fotos: [{ url: 'https://drive/1' }] }, '2026-10-14 08:15'));
  assert.deepEqual(t, { placa: '', chofer: 'Juan', docs: ['6231-2333'], fotos: ['https://drive/1'], turno: 'u1',
    llegada: '2026-10-14 08:15', placa_motivo: 'No tiene placa' });
});

// ── Corte 1.1 (15/10/2026) ─────────────────────────────────────────────────
test('columnas nuevas al final; la fila del servicio trae la empresa y la estimación', () => {
  assert.deepEqual(L.TURNOS_COLUMNAS.slice(29), ['ProveedorChofer', 'EmpresaTexto', 'HoraEstimada', 'FueraDeHorario', 'HoraSalida', 'SalidaOrigen', 'CanceladoPor', 'AtendidoEn']);
  const t = { id: 's1', puerta: '101', almacen: '101', numero: 3, fecha: '2026-10-15', llegada: '2026-10-15T09:50:00-04:00', chofer: 'J', placa: 'L1',
    factura: 'F-1', proveedor_id: '8', proveedor_nombre: 'PLASTIFAR SA', empresa_texto: '', estimacion: { hora: '2026-10-15T10:00:00-04:00', delante: 0, fuera_de_horario: true } };
  const f = L.turnosFilaDesdeServicio(t, 'u1', [], new Date());
  assert.equal(f.ProveedorChofer, '8');
  assert.equal(f.EmpresaTexto, 'PLASTIFAR SA');
  assert.equal(f.HoraEstimada.toISOString(), '2026-10-15T14:00:00.000Z');
  assert.equal(f.FueraDeHorario, 'SI');
  const g = L.turnosFilaDesdeServicio(Object.assign({}, t, { proveedor_id: '', proveedor_nombre: '', empresa_texto: 'Fulano SRL', estimacion: { hora: null, delante: 2, fuera_de_horario: false } }), 'u2', [], new Date());
  assert.deepEqual([g.ProveedorChofer, g.EmpresaTexto, g.HoraEstimada, g.FueraDeHorario], ['', 'Fulano SRL', '', '']);
  assert.equal(g.Estado, 'En espera');
  // Se fue antes de que el WMS lo tomara (pasó en el recorrido del 15/10): nace cancelado.
  const c = L.turnosFilaDesdeServicio(Object.assign({}, t, { estado_cola: 'cancelado', cancelado_por: 'chofer', atencion_fin: '2026-10-15T12:09:00-04:00' }), 'u3', [], new Date());
  assert.deepEqual([c.Estado, c.MotivoCierre, c.CanceladoPor], ['Cancelado', 'Se fue sin ser atendido', 'Chofer']);
  assert.equal(c.AtencionFin.toISOString(), '2026-10-15T16:09:00.000Z');
  assert.equal(L.turnosFilaDesdeServicio(Object.assign({}, t, { estado_cola: 'cancelado', cancelado_por: 'wms' }), 'u4', [], new Date()).Estado, 'En espera', 'solo el «me voy» del chofer; lo demás lo decide el WMS');
});

test('salida: solo atendido y sin salida; el estado no cambia', () => {
  assert.equal(L.turnosTransicion(E.ATENDIDO, 'salida', {}).ok, true);
  assert.equal(L.turnosTransicion(E.ATENDIDO, 'salida', {}).nuevo, E.ATENDIDO);
  assert.match(L.turnosTransicion(E.ATENDIDO, 'salida', { horaSalida: new Date() }).error, /ya tiene hora de salida/);
  assert.match(L.turnosTransicion(E.ATENCION, 'salida', {}).error, /ya está atendido/);
  assert.equal(L.turnosTransicion(E.ESPERA, 'salida', {}).ok, false);
});

test('la carga de sincronizar: solo turnos del servicio, de las fechas pedidas, con el estado en código', () => {
  const ay = new Date('2026-10-15T13:05:00Z'), sal = new Date('2026-10-15T15:00:00Z');
  const filas = [
    { TurnoID: 'u1', ServicioID: 's1', Almacen: '101', FechaTurno: '2026-10-15', Estado: 'En atención', AtencionInicio: ay, ProveedorID: "'8", ProveedorNombre: 'PLASTIFAR SA' },
    { TurnoID: 'u2', ServicioID: 's2', Almacen: '101', FechaTurno: '2026-10-15', Estado: 'Atendido', AtencionInicio: ay, AtencionFin: ay, HoraSalida: sal },
    { TurnoID: 'u3', ServicioID: '', Almacen: '101', FechaTurno: '2026-10-15', Estado: 'En espera' },
    { TurnoID: 'u4', ServicioID: 's4', Almacen: '202', FechaTurno: '2026-10-13', Estado: 'En espera' },
    { TurnoID: 'u5', ServicioID: 's5', Almacen: '202', FechaTurno: new Date('2026-10-14T04:00:00Z'), Estado: 'Rechazado sin OC' },
  ];
  const c = L.turnosCargaSincronizar(filas, ['2026-10-15', '2026-10-14']).cola;
  assert.deepEqual(Object.keys(c).sort(), ['101', '202']);
  assert.deepEqual(c['101'].map((x) => [x.servicio_id, x.wms_id, x.estado]), [['s1', 'u1', 'atencion'], ['s2', 'u2', 'atendido']]);
  assert.equal(c['101'][0].atencion_inicio, '2026-10-15T13:05:00.000Z');
  assert.equal(c['101'][0].proveedor_id, '8', 'sin el apóstrofo');
  assert.equal(c['101'][1].salida, '2026-10-15T15:00:00.000Z');
  assert.equal(c['101'][0].salida, null);
  assert.deepEqual(c['202'].map((x) => x.estado), ['rechazado']);
  assert.deepEqual(L.turnosCargaSincronizar([], ['2026-10-15']), { cola: {} });
});

test('eventos: con el id del servicio; los registrados sin QR no avisan; el proveedor va cuando se conoce', () => {
  const o = { TurnoID: 'u1', ServicioID: 's1' };
  const e = L.turnosEvento(o, 'llamado', new Date('2026-10-15T13:05:00Z'), '7');
  assert.deepEqual(e, { turno_id: 's1', tipo: 'llamado', hora: '2026-10-15T13:05:00.000Z', usuario: '7', wms_id: 'u1', origen: 'wms' });
  const a = L.turnosEvento(o, 'atendido', new Date('2026-10-15T13:30:00Z'), '7', { proveedorId: '8', proveedorNombre: 'PLASTIFAR SA' });
  assert.equal(a.proveedor_id, '8');
  assert.equal(a.proveedor_nombre, 'PLASTIFAR SA');
  assert.equal(L.turnosEvento({ TurnoID: 'u3', ServicioID: '' }, 'llamado', new Date(), '7'), null);
  const items = [{ articuloId: '1', cantidadEsperada: 10.5 }, { articuloId: '2', cantidadEsperada: '2' }, { articuloId: 'NE', cantidadEsperada: 0 }];
  assert.deepEqual(L.turnosTamanoREC(items), { lineas: 3, unidades: 12.5 });
  const con = L.turnosEvento(o, 'atendido', new Date(), '7', { proveedorId: '8', proveedorNombre: 'P', lineas: 3, unidades: 12.5 });
  assert.deepEqual([con.lineas, con.unidades], [3, 12.5]);
});

test('cambios del servicio: la salida por QR y «me voy», solo si el turno sigue como estaba', () => {
  const salida = { tipo: 'salida', hora: '2026-10-15T15:00:00-04:00' };
  const c1 = L.turnosAplicarCambio({ Estado: E.ATENDIDO, HoraSalida: '' }, salida);
  assert.equal(c1.HoraSalida.toISOString(), '2026-10-15T19:00:00.000Z');
  assert.equal(c1.SalidaOrigen, 'QR');
  assert.equal(L.turnosAplicarCambio({ Estado: E.ATENDIDO, HoraSalida: new Date() }, salida), null, 'ya tenía salida: no se pisa');
  assert.equal(L.turnosAplicarCambio({ Estado: E.ATENCION, HoraSalida: '' }, salida), null, 'sin atender no hay salida');
  const v = L.turnosAplicarCambio({ Estado: E.ESPERA }, { tipo: 'me_voy', hora: '2026-10-15T15:00:00-04:00' });
  assert.deepEqual([v.Estado, v.MotivoCierre, v.CanceladoPor], [E.CANCELADO, 'Se fue sin ser atendido', 'Chofer']);
  assert.equal(L.turnosAplicarCambio({ Estado: E.ATENCION }, { tipo: 'me_voy', hora: '2026-10-15T15:00:00-04:00' }), null, 'ya lo están atendiendo');
  assert.equal(L.turnosAplicarCambio({ Estado: E.ESPERA }, { tipo: 'raro', hora: '2026-10-15T15:00:00-04:00' }), null);
  assert.equal(L.turnosAplicarCambio({ Estado: E.ESPERA }, { tipo: 'me_voy', hora: 'ayer' }), null);
});

test('la lista de proveedores para el servicio: totales del resumen y la mercancía de las OC dentro de la ventana P90', () => {
  const fila = (orden, fecha, prov, art, cant, rec, factor) => ({ OrdenID: orden, Fecha: fecha, ReferenciaID: '', ProveedorID: prov, ProveedorNombre: prov === 8 ? ' PLASTIFAR  SA ' : 'COMERCIAL MIDA',
    RNC: prov === 8 ? '101' : '', ArticuloID: art, Descripcion: 'ART ' + art, MasterID: art, Factor: factor || 1, MasterNombre: 'ART ' + art, UMB: 'CAJA',
    Cantidad: cant, Oferta: 0, RecCantidad: rec || 0, RecOferta: 0 });
  const resumen = [{ ProveedorID: 8, ProveedorNombre: ' PLASTIFAR  SA ', RNC: '101', OCs: 2, Lineas: 5, Unidades: 525 },
                   { ProveedorID: 41, ProveedorNombre: 'COMERCIAL MIDA', RNC: '', OCs: 1, Lineas: 1, Unidades: 8 },
                   { ProveedorID: null, ProveedorNombre: 'SIN ID', RNC: '', OCs: 1, Lineas: 1, Unidades: 1 }];
  const recientes = [
    fila('10102400', '2026-10-10', 8, '1', 100, 0), fila('10102400', '2026-10-10', 8, '2', 50, 10), fila('10102400', '2026-10-10', 8, '3', 30, 0, 12), fila('10102400', '2026-10-10', 8, '4', 5, 0),
    fila('10102380', '2026-09-25', 8, '1', 20, 0),            // 20 días
    fila('10102401', '2026-10-14', 41, '9', 8, 8),            // sin pendiente: no cuenta
    fila('10102402', '2026-10-14', 41, '9', 8, 0),
    fila('10102403', '2026-10-14', 77, '9', 8, 0),            // proveedor que no está en el resumen: se ignora
  ];
  const r = L.turnosArmarProveedores(resumen, L.turnosLineasDesdeSQL(recientes), '2026-10-15', null);
  assert.deepEqual(r.map((p) => p.nombre), ['COMERCIAL MIDA', 'PLASTIFAR SA'], 'el proveedor sin id no va');
  const pl = r[1];
  assert.deepEqual([pl.id, pl.rnc, pl.ocs, pl.lineas, pl.unidades], ['8', '101', 2, 5, 525], 'los totales son los del resumen');
  assert.deepEqual(pl.esperadas.map((e) => e.orden), ['10102400', '10102380'], 'sin ventanas, hasta 30 días');
  assert.deepEqual(pl.esperadas[0].productos.map((x) => [x.articulo, x.cantidad]), [['3', 360], ['1', 100], ['2', 40]], 'los 3 mayores, en unidades del master');
  assert.equal(pl.esperadas[0].mas, 1);
  assert.equal(pl.esperadas[0].dias, 5);
  assert.deepEqual([r[0].ocs, r[0].lineas, r[0].unidades, r[0].esperadas.length], [1, 1, 8, 1]);
  const v = L.turnosArmarProveedores(resumen, L.turnosLineasDesdeSQL(recientes), '2026-10-15', { general: 11, por_proveedor: { 8: 10 } });
  assert.deepEqual(v[1].esperadas.map((e) => e.orden), ['10102400'], 'con el P90 de PLASTIFAR (10 días) la de 20 días ya no lleva mercancía');
  assert.deepEqual([L.turnosVentanaDias({ general: 11, por_proveedor: { 8: 10 } }, '8'), L.turnosVentanaDias({ general: 11 }, '8'), L.turnosVentanaDias(null, '8'), L.turnosVentanaDias({ general: 0.4 }, '8')], [10, 11, 30, 1]);
  assert.equal(L.turnosRestarDias('2026-10-15', 30), '2026-09-15');
  const sql = L.turnosSqlOCsAbiertas('dbSIC', 101);
  assert.equal(/\bWITH\s+\w+\s+AS\s*\(/i.test(sql) || sql.includes('--'), false, 'sin CTE ni comentarios');
  assert.ok(sql.includes('d.SucursalID = 101') && sql.includes('TsupProveedores') && !/ProveedorID = \d/.test(sql), 'por sucursal, de todos los proveedores');
  assert.ok(L.turnosSqlOCsAbiertas('dbSIC', 101, '2026-09-15').includes("o.Fecha >= '20260915'"), 'el límite de fecha va como YYYYMMDD');
  assert.throws(() => L.turnosSqlOCsAbiertas('dbSIC', 101, '15/09/2026'), /Fecha no válida/);
  const res = L.turnosSqlProveedoresResumen('dbSIC', 101);
  assert.ok(res.startsWith('SELECT q.ProveedorID') && res.includes('GROUP BY q.ProveedorID') && !res.includes('ORDER BY oc.') && !/\bWITH\s+\w+\s+AS/i.test(res), 'el resumen envuelve la consulta sin CTE');
  assert.throws(() => L.turnosSqlOCsAbiertas('db; x', 101), /no válido/);
  assert.equal(L.turnosEstadoCodigo('En atención'), 'atencion');
  assert.equal(L.turnosEstadoCodigo('lo que sea'), '');
});

test('corte 2 (F7): la raíz del servicio se sigue por ConteoPadreID', () => {
  const mapa = { 'REC-1': { atendidoEn: 'Servicio' }, 'REC-2': { atendidoEn: '' } };
  const header = [['ConteoID', '', '', '', '', '', '', '', '', '', '', '', '', '', 'ConteoPadreID'],
                  ['RCT-1', '', '', '', '', '', '', '', '', '', '', '', '', '', 'REC-1'],
                  ['RCT-1b', '', '', '', '', '', '', '', '', '', '', '', '', '', 'RCT-1'],
                  ['RCT-2', '', '', '', '', '', '', '', '', '', '', '', '', '', 'REC-2'],
                  ['REC-9', '', '', '', '', '', '', '', '', '', '', '', '', '', '']];
  assert.equal(L.turnosRaizServicio('REC-1', mapa, header), true, 'la REC del servicio');
  assert.equal(L.turnosRaizServicio('RCT-1', mapa, header), true, 'su recuento');
  assert.equal(L.turnosRaizServicio('RCT-1b', mapa, header), true, 'y el recuento del recuento');
  assert.equal(L.turnosRaizServicio('REC-2', mapa, header), false, 'una REC de turno atendida en el WMS no');
  assert.equal(L.turnosRaizServicio('RCT-2', mapa, header), false);
  assert.equal(L.turnosRaizServicio('REC-9', mapa, header), false, 'una REC manual sin turno no');
  assert.equal(L.turnosRaizServicio('', mapa, header), false);
  assert.equal(L.turnosRaizServicio('RCT-1', mapa, null), false, 'sin el Header no se puede subir: solo el mapa');
  assert.equal(L.turnosRaizServicio('REC-1', mapa, null), true);
});

test('corte 3, C2: turnosOcsParaImprimir_ agrupa las líneas por OC, casa el proveedor y pone el enlace del servicio', () => {
  const lineas = [
    { orden: '10102400', fecha: '2026-10-28', proveedorId: '8', proveedorNombre: 'PLASTIFAR SA', rnc: '101', cantidad: 500, oferta: 0, recCantidad: 0, recOferta: 0 },
    { orden: '10102400', fecha: '2026-10-28', proveedorId: '8', proveedorNombre: 'PLASTIFAR SA', rnc: '101', cantidad: 300, oferta: 0, recCantidad: 300, recOferta: 0 },
    { orden: '10102380', fecha: '2026-10-13', proveedorId: '8', proveedorNombre: 'PLASTIFAR SA', rnc: '101', cantidad: 10, oferta: 2, recCantidad: 0, recOferta: 0 },
    { orden: '10102390', fecha: '2026-10-17', proveedorId: '30', proveedorNombre: 'FUNDAS RODRIGUEZ', rnc: '', cantidad: 50, oferta: 0, recCantidad: 0, recOferta: 0 },
  ];
  const enlaces = { '10102400': 'http://servicio/oc/abc', '10102390': 'http://servicio/oc/def' };
  const r = L.turnosOcsParaImprimir(lineas, enlaces, 'plasti');
  assert.deepEqual(r.map((o) => o.orden), ['10102400', '10102380'], 'las OC de PLASTIFAR, la más nueva primero');
  assert.equal(r[0].lineas, 2); assert.equal(r[0].pendientes, 1, 'una línea ya recibida no cuenta como pendiente');
  assert.equal(r[0].enlace, 'http://servicio/oc/abc'); assert.equal(r[1].enlace, '', 'una OC sin enlace del servicio va sin QR');
  assert.equal(L.turnosOcsParaImprimir(lineas, enlaces, '30')[0].orden, '10102390', 'por el id exacto del proveedor');
  assert.deepEqual(L.turnosOcsParaImprimir(lineas, enlaces, 'pl'), [], 'con menos de 3 letras no busca');
  assert.equal(L.turnosOcsParaImprimir(lineas, enlaces, 'plasti', 1).length, 1, 'el tope');
});

// ── Corte 3, C4: la copia rec.entrada_erp en el Header ───────────────────────
test('turnosEntradaErpParaHeader_: P con la lista del servicio y Q Exportado ERP; lo que Compras tecleó no se pisa', () => {
  const c = { datos: { entrada_erp_datos: [{ doc: 'Entrada SIC', entryID: '10104600', fileUrl: null }], estado_logistica: 'Exportado ERP' } };
  const nuevo = L.turnosEntradaErpParaHeader(c, '', '');
  assert.deepEqual([JSON.parse(nuevo.p)[0].entryID, nuevo.q, nuevo.nota], ['10104600', 'Exportado ERP', ''], 'REC sin entrada: P y Q se escriben');
  const tecleada = L.turnosEntradaErpParaHeader(c, JSON.stringify([{ doc: 'Factura', entryID: '10104599' }]), '');
  assert.deepEqual([tecleada.p, tecleada.q], [null, 'Exportado ERP'], 'Compras ya tecleó P: se deja; Q se cierra');
  assert.match(tecleada.nota, /ya había registrado/);
  const cerrada = L.turnosEntradaErpParaHeader(c, '', 'Exportado ERP');
  assert.deepEqual([JSON.parse(cerrada.p).length, cerrada.q], [1, null], 'Q ya decía Exportado ERP: no se toca');
  assert.deepEqual(L.turnosEntradaErpParaHeader({ datos: {} }, '', '').p, '[]', 'sin lista, una lista vacía (nunca undefined)');
});

// ── Corte 3, C5: las diferencias se deciden en el WMS ────────────────────────
test('turnosFilaDiferencia_ / turnosDiferenciasOrdenar_ / turnosDecisionCuerpo_', () => {
  const fila = { DifID: 'd1', ConteoID: 'REC-1', Estado: 'Persistente', Cantidad: -1, ImpactoRD: -1022.35, FechaMedida: '2026-10-19T10:00:00-04:00' };
  const arr = L.turnosFilaDiferencia({ datos: { dif_id: 'd1', fila: fila } });
  assert.equal(arr.length, L.TURNOS_DIFERENCIAS_COLUMNAS.length, 'una celda por columna');
  assert.deepEqual(L.TURNOS_DIFERENCIAS_COLUMNAS.slice(-2), ['RecibidoSinSIC', 'SinEntradaSIC'], '29/10: las dos columnas nuevas van al final (la pestaña ya existe en el clon)');
  assert.deepEqual([arr[0], arr[1], arr[14], arr[8]], ['d1', 'REC-1', 'Persistente', -1], 'en el orden de las columnas');
  assert.equal(arr[arr.length - 1], '', 'lo que no viene queda vacío, nunca undefined');
  const orden = L.turnosDiferenciasOrdenar([
    { DifID: 'a', Estado: 'Investigada', FechaMedida: '2026-10-01' }, { DifID: 'b', Estado: 'En investigación', FechaMedida: '2026-10-03' },
    { DifID: 'c', Estado: 'Persistente', FechaMedida: '2026-10-05' }, { DifID: 'd', Estado: 'Persistente', FechaMedida: '2026-10-02' }, { DifID: 'e', Estado: 'Ajuste propuesto', FechaMedida: '2026-10-04' }]).map((f) => f.DifID);
  assert.deepEqual(orden, ['d', 'c', 'e', 'b', 'a'], 'por decidir primero (la más vieja antes), luego por aprobar, en investigación, y las cerradas al final');
  const c = L.turnosDecisionCuerpo('decidir', 'd1', '7', { motivo_id: 'OTRO', salida: 'ajuste', texto: 'se cayó una tarima', referencia: '', extra: 'no' }, 'k1');
  assert.deepEqual(c, { accion: 'decidir', id: 'd1', usuario: '7', clave: 'k1', origen: 'wms', motivo_id: 'OTRO', salida: 'ajuste', texto: 'se cayó una tarima' }, 'solo los campos conocidos, sin vacíos');
  assert.throws(() => L.turnosDecisionCuerpo('borrar', 'd1', '7', {}, 'k'), /desconocida/);
  assert.throws(() => L.turnosDecisionCuerpo('aprobar', '', '7', {}, 'k'), /Falta el id/);
});

// ── 29/10: la dirección del QR de la OC vive en WMS_OC_Enlaces ───────────────
test('30/10: turnosEnlaceConBase_ pone el origen del TURNOS_URL actual a la dirección guardada y conserva la ruta de la OC', () => {
  assert.equal(L.turnosEnlaceConBase('http://192.168.7.160:8080/oc/10102374-abc-DEF_9', 'http://192.168.7.154:8080/'), 'http://192.168.7.154:8080/oc/10102374-abc-DEF_9', 'la IP cambió: la ruta y el código se conservan');
  assert.equal(L.turnosEnlaceConBase('http://192.168.7.160:8080/oc/1-a', ''), 'http://192.168.7.160:8080/oc/1-a', 'sin TURNOS_URL, tal cual');
  assert.equal(L.turnosEnlaceConBase('', 'http://x'), '', 'sin dirección, vacío');
  assert.equal(L.turnosEnlaceConBase('http://192.168.7.160:8080/otra/cosa', 'http://x'), 'http://192.168.7.160:8080/otra/cosa', 'una dirección que no es de una OC no se toca');
});

test('30/10: turnosBaseServicio_ acepta http(s)://host[:puerto] sin barra final y rechaza lo demás', () => {
  assert.equal(L.turnosBaseServicio('http://192.168.7.154:8080/'), 'http://192.168.7.154:8080');
  assert.equal(L.turnosBaseServicio('https://recepcion.dpe.local'), 'https://recepcion.dpe.local');
  assert.equal(L.turnosBaseServicio(''), ''); assert.equal(L.turnosBaseServicio(null), '');
  assert.equal(L.turnosBaseServicio('192.168.7.154:8080'), '', 'sin esquema no vale');
  assert.equal(L.turnosBaseServicio('http://x/oc/1-a'), '', 'con ruta no vale: es solo el origen');
});

test('turnosFilaOcEnlace_: la fila de WMS_OC_Enlaces desde la copia oc.enlace', () => {
  const arr = L.turnosFilaOcEnlace({ datos: { orden: '10102374', almacen: '101', url: 'http://x/oc/10102374-abc', creado_en: '2026-10-29T16:00:00-04:00', revocaciones: 2 } });
  assert.equal(arr.length, L.TURNOS_OC_ENLACES_COLUMNAS.length, 'una celda por columna');
  assert.deepEqual(arr.slice(0, 5), ['10102374', '101', 'http://x/oc/10102374-abc', '2026-10-29T16:00:00-04:00', 2], 'en el orden de las columnas');
  assert.deepEqual(L.turnosFilaOcEnlace({}).slice(0, 3), ['', '', ''], 'sin datos, celdas vacías (nunca undefined)');
});

// ── Etapa 5 (E7, D1 del 02/11): quién decide, aprueba o investiga en Diferencias ──
test('etapa 5 (E7): turnosPermisosDiferencias_: decide el auditor y cualquier ADMIN; aprueba gerencia o aprobador_ajustes; investiga el auditor', () => {
  const F = { '7': [{ funcion: 'encargado', almacenes: '101' }], '8': [{ funcion: 'auditor', almacenes: '' }], '9': [{ funcion: 'auditor', almacenes: '202' }], '30': [{ funcion: 'aprobador_ajustes', almacenes: '' }] };
  assert.deepEqual(L.turnosPermisosDiferencias({ id: '7', rol: 'ALMACEN' }, F, '101'), { puedeDecidir: false, puedeAprobar: false, puedeInvestigar: false }, 'Pedro (encargado) no decide, no aprueba, no investiga');
  assert.deepEqual(L.turnosPermisosDiferencias({ id: '8', rol: 'ALMACEN' }, F, '101'), { puedeDecidir: true, puedeAprobar: false, puedeInvestigar: true }, 'Ana, auditora en todos los almacenes, decide e investiga');
  assert.equal(L.turnosPermisosDiferencias({ id: '9', rol: '' }, F, '101').puedeDecidir, false, 'auditor solo del 202: en el 101 no');
  assert.equal(L.turnosPermisosDiferencias({ id: '9', rol: '' }, F, '202').puedeDecidir, true, 'en el 202 sí');
  assert.deepEqual(L.turnosPermisosDiferencias({ id: '1', rol: 'ADMIN', esAdmin: true }, F, '101'), { puedeDecidir: true, puedeAprobar: true, puedeInvestigar: true }, 'el ADMIN todo (la llave universal, D1)');
  assert.equal(L.turnosPermisosDiferencias({ id: '30', rol: 'COMPRAS' }, F, '101').puedeAprobar, true, 'aprobador_ajustes aprueba');
  assert.equal(L.turnosPermisosDiferencias({ id: '31', rol: 'GERENCIA' }, {}, '101').puedeAprobar, true, 'GERENCIA aprueba aunque no tenga función');
  assert.equal(L.turnosPermisosDiferencias({ id: '7', rol: 'ALMACEN' }, null, '101').puedeDecidir, false, 'sin la caché de funciones nadie decide salvo el ADMIN');
  assert.equal(L.turnosPermisoAccionDif('decidir', { puedeDecidir: false }), 'La diferencia la decide el auditor (o un ADMIN).');
  assert.equal(L.turnosPermisoAccionDif('aprobar', { puedeAprobar: true }), '');
  assert.match(L.turnosPermisoAccionDif('tomar_investigacion', {}), /auditor/);
  assert.equal(L.turnosPermisoAccionDif('referencia', {}), '', 'la referencia del SIC no se restringe aquí (el servicio decide)');
});
