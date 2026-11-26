// Atención del turno (Controller_Turnos.js) y Logística, con el crearTareaConteo_ REAL del WMS.
// El SIC responde con filas como las que devuelve el servicio SOAP (todo texto).
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { crearGas, formatDate } = require('./gas_falso');
const { armarLibro } = require('./libro_base');

const j = (x) => JSON.parse(JSON.stringify(x));     // los objetos nacen en el contexto vm
const DDMM = formatDate(new Date(), '', 'dd/MM');
// 02/11/2026: las OC «recientes» de mentira llevan fecha relativa a hoy (10 y 6 días atrás) para que no salgan de la ventana de un mes con el calendario.
const RECIENTE = new Date(Date.now() - 10 * 864e5).toISOString().slice(0, 10);
const RECIENTE_B = new Date(Date.now() - 6 * 864e5).toISOString().slice(0, 10);

// OC del SIC: PLASTIFAR (8) tiene una OC reciente (A) con oferta y una antigua (B); FORMOSA (39), una.
const OCS = {
  8: [
    { OrdenID: '10102374', Fecha: RECIENTE, ReferenciaID: 'R-1', ArticuloID: '001', MasterID: '001', Factor: '1', Descripcion: 'VASO 7',
      MasterNombre: 'VASO 7', UMB: 'CAJA', Cantidad: '10', Oferta: '2', RecCantidad: '0', RecOferta: '0' },
    { OrdenID: '10102374', Fecha: RECIENTE, ReferenciaID: 'R-1', ArticuloID: '002', MasterID: '002', Factor: '1', Descripcion: 'PLATO',
      MasterNombre: 'PLATO', UMB: 'CAJA', Cantidad: '5', Oferta: '0', RecCantidad: '0', RecOferta: '0' },
    { OrdenID: '10100024', Fecha: '2020-01-25', ReferenciaID: '', ArticuloID: '003', MasterID: '003', Factor: '1', Descripcion: 'BANDEJA',
      MasterNombre: 'BANDEJA', UMB: 'FARDO', Cantidad: '7', Oferta: '0', RecCantidad: '0', RecOferta: '0' }],
  39: [
    { OrdenID: '10102380', Fecha: RECIENTE_B, ReferenciaID: '', ArticuloID: '050', MasterID: '050', Factor: '1', Descripcion: 'PAPEL',
      MasterNombre: 'PAPEL', UMB: 'FARDO', Cantidad: '20', Oferta: '0', RecCantidad: '0', RecOferta: '0' }],
};
const PROV = { 8: { ProveedorID: '8', Nombre: 'PLASTIFAR SA', RNC: '1-01-01234-5' }, 39: { ProveedorID: '39', Nombre: 'GRUPO FORMOSA', RNC: '' } };

function sqlFalso(sql) {
  if (/TsupProveedores/.test(sql) && /SELECT TOP 1/.test(sql)) return PROV[/ProveedorID = (\d+)/.exec(sql)[1]] ? [PROV[/ProveedorID = (\d+)/.exec(sql)[1]]] : [];
  if (/TsupOrdenesComprasDetalle d/.test(sql)) {
    assert.equal(/\bWITH\s+\w+\s+AS\s*\(/i.test(sql) || sql.includes('--'), false, 'la consulta de OC cumple las reglas del SIC');
    return (OCS[/o\.ProveedorID = (\d+)/.exec(sql)[1]] || []).map((r) => Object.assign({}, r));
  }
  if (/FactorReal/.test(sql)) {             // getDatosArticulosBatch_ de crearTareaConteo_
    return (sql.match(/'([^']+)'/g) || []).map((x) => x.replace(/'/g, '')).filter((x) => /^\d+$/.test(x))
      .map((id) => ({ ArticuloID: id, UMB_Real: 'CAJA', FactorReal: '1', MasterID: id, MasterNombre: 'ART ' + id, MasterUMB: 'CAJA' }));
  }
  throw new Error('consulta no prevista: ' + sql.slice(0, 120));
}

function preparar() {
  const gas = crearGas();
  armarLibro(gas);
  gas.sql = sqlFalso;
  const c = gas.ctx;
  const hoja = (n) => gas.hojas.get(n);
  return {
    gas, c, hoja,
    turnos: () => hoja('WMS_Recepcion_Llegada').objetos(),
    turno: (id) => hoja('WMS_Recepcion_Llegada').objetos().find((t) => t.TurnoID === id),
    cabeceras: () => hoja('WMS_Conteos_Header').objetos(),
    lineas: (conteo) => hoja('WMS_Conteos_Detalle').objetos().filter((d) => d.ConteoID === conteo),
    nuevo: (tok, datos) => j(c.turnoRegistrarManual(tok || 'tok7', '101', Object.assign({ chofer: 'Juan Paulino', placa: 'L421883', factura: '90541310' }, datos || {}))),
  };
}

test('registro sin QR: mismas validaciones; serie M por almacén y día; permisos por almacén', () => {
  const p = preparar();
  const mal = p.nuevo('tok7', { factura: ' ', placa: 'NO TIENE' });
  assert.equal(mal.ok, false);
  assert.deepEqual(Object.keys(mal.errores).sort(), ['factura', 'placa']);
  assert.equal(p.nuevo().turno.numero, 'M1');
  assert.equal(p.nuevo('tok7', { placa: '', placaMotivo: 'NO_TIENE' }).turno.numero, 'M2');
  assert.equal(p.turnos()[1].PlacaMotivo, 'No tiene placa');
  assert.equal(p.turnos()[0].Origen, 'Encargado');
  assert.throws(() => p.c.turnoRegistrarManual('tok7', '202', { chofer: 'X Y', placa: 'A1234', factura: 'F-9' }), /No tiene permiso en el almacén 202/);
  assert.throws(() => p.c.turnoRegistrarManual('tok7', '102', {}), /no recibe turnos/);
  assert.throws(() => p.c.turnoRegistrarManual('vencido', '101', {}), /Tu sesión venció/);
});

test('cola: en orden de llegada, con espera y quién atiende; solo el almacén pedido', () => {
  const p = preparar();
  const a = p.nuevo().turno;
  const datos = p.c._turnosLeer_();
  const hace40 = new Date(Date.now() - 40 * 60000);
  p.c._turnosAgregar_(datos, Object.assign(p.c.turnosFilaDesdeServicio_({ id: 's-1', puerta: '101', almacen: '101', numero: 1, fecha: '2026-10-14',
    llegada: hace40.toISOString(), chofer: 'Primero', placa: 'A12345', factura: 'F-QR-1', fotos: [] }, 'uuid-qr', [], new Date())));
  p.c._turnosAgregar_(p.c._turnosLeer_(), p.c.turnosFilaDesdeServicio_({ id: 's-2', puerta: '202', almacen: '202', numero: 1, fecha: '2026-10-14',
    llegada: hace40.toISOString(), chofer: 'Otro almacén', placa: 'A12345', factura: 'F-QR-2', fotos: [] }, 'uuid-202', [], new Date()));
  p.c.turnoAtender('tok8', a.turnoId);
  const cola = j(p.c.turnosCola('tok7', '101'));
  assert.deepEqual(cola.turnos.map((t) => t.chofer), ['Primero', 'Juan Paulino'], 'el más viejo primero; el 202 no sale');
  assert.ok(cola.turnos[0].esperaMin >= 40);
  assert.equal(cola.turnos[1].estado, 'En atención');
  assert.equal(cola.turnos[1].atendidoPorNombre, 'Encargado Dos');
  assert.equal(cola.turnos[1].esMio, false);
  assert.equal(cola.servicio.activo, true);
  assert.throws(() => p.c.turnosCola('tok9', '101'), /No tiene permiso/);
  assert.equal(j(p.c.turnosCola('tok9', '202')).turnos.length, 1);
});

test('atender, soltar: solo quien atiende o un ADMIN', () => {
  const p = preparar();
  const t = p.nuevo().turno;
  assert.equal(j(p.c.turnoAtender('tok7', t.turnoId)).estado, 'En atención');
  assert.equal(p.turno(t.turnoId).AtendidoPor, 7);
  assert.equal(j(p.c.turnoAtender('tok7', t.turnoId)).estado, 'En atención', 'volver a abrir el propio');
  assert.throws(() => p.c.turnoAtender('tok8', t.turnoId), /Otro usuario está atendiendo/);
  assert.throws(() => p.c.turnoSoltar('tok8', t.turnoId), /Solo quien lo atiende/);
  assert.throws(() => p.c.turnoOCs('tok8', t.turnoId, 8), /Tome el turno/);
  assert.equal(j(p.c.turnoSoltar('tok1', t.turnoId)).ok, true, 'un ADMIN puede soltarlo');
  assert.equal(p.turno(t.turnoId).Estado, 'En espera');
});

test('OC del proveedor: el último mes, y un mes más atrás cada vez; con oferta', () => {
  const p = preparar();
  const t = p.nuevo().turno;
  p.c.turnoAtender('tok7', t.turnoId);
  const r = j(p.c.turnoOCs('tok7', t.turnoId, 8));
  assert.equal(r.proveedor.nombre, 'PLASTIFAR SA');
  assert.equal(r.meses, 1, 'sin meses, busca el último mes');
  assert.equal(r.desde, p.c.turnosRestarMeses_(p.c._turnosHoy_(), 1));
  const hoy = p.c._turnosHoy_();
  const esperadas = ['10102374'].filter(() => RECIENTE >= p.c.turnosRestarMeses_(hoy, 1));
  assert.deepEqual(r.ocs.map((o) => o.orden), esperadas);
  const todas = j(p.c.turnoOCs('tok7', t.turnoId, 8, 240));
  assert.deepEqual(todas.ocs.map((o) => o.orden), ['10102374', '10100024'], 'con meses de sobra salen todas, la de 2020 también');
  assert.equal(todas.masAntiguas, 0);
  assert.equal(r.masAntiguas, 2 - r.ocs.length, 'cuenta las que quedan antes del corte');
  assert.deepEqual(todas.ocs[0].lineas.map((l) => [l.masterId, l.pendiente]), [['001', 12], ['002', 5]], '10 + 2 de oferta');
  assert.equal(j(p.c.turnoOCs('tok7', t.turnoId, 8, 'x')).meses, 1, 'un valor raro cuenta como un mes');
});

test('crear la REC: referencia de siempre, solo lo marcado, transporte lleno, col L vacía, no esperado comentado', () => {
  const p = preparar();
  const t = p.nuevo('tok7', { factura: 'F-778' }).turno;
  p.c.turnoAtender('tok7', t.turnoId);
  const r = j(p.c.turnoCrearREC('tok7', t.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }],
    noEsperados: [{ articuloId: '999', descripcion: 'TAPA' }] }));
  assert.equal(r.ok, true, JSON.stringify(r));
  assert.equal(r.referencia, 'REC - PLASTIFAR SA - ' + DDMM);
  const h = p.cabeceras().find((x) => x.ConteoID === r.conteoId);
  assert.equal(h.ReferenciaOrigen, 'REC - PLASTIFAR SA - ' + DDMM);
  assert.equal(h.TipoOrigen, 'Recepcion');
  assert.equal(h.AlmacenID, 101);
  assert.equal(h.HoraLlegada, '', 'la col L no se escribe: es el contador de recuentos');
  const tr = JSON.parse(h.Transporte_Datos);
  assert.deepEqual([tr.placa, tr.chofer, tr.docs, tr.turno], ['L421883', 'Juan Paulino', ['F-778'], t.turnoId]);
  assert.match(tr.llegada, /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/);
  // crearTareaConteo_ ordena las líneas por las claves de un objeto (las numéricas primero): se compara sin orden.
  const ls = p.lineas(r.conteoId).sort((x, y) => String(x.ArticuloID).localeCompare(String(y.ArticuloID)));
  assert.deepEqual(ls.map((l) => [String(l.ArticuloID), l.Cantidad_Esperada]), [['001', 12], ['999', 0]], 'solo lo marcado y el no esperado');
  assert.deepEqual(JSON.parse(ls[0].Metadata_Ordenes), [{ orden: '10102374', cantidad: 12 }]);
  assert.equal(ls[1].Comentario_Linea, 'No esperado – pendiente de autorización de Compras');
  assert.equal(ls[0].Comentario_Linea, '', 'la línea de la OC no lleva comentario');
  const tu = p.turno(t.turnoId);
  assert.equal(tu.Estado, 'Atendido');
  assert.equal(tu.ConteoID, r.conteoId);
  assert.equal(tu.ClaveDuplicado, '101012345|F778');
  const prods = JSON.parse(tu.Productos_JSON);
  assert.equal(prods.find((x) => x.masterId === '002').vino, false, 'el plato no se marcó: queda «no vino», sin borrarse');
  assert.equal(prods.find((x) => x.masterId === '999').noEsperado, true);
  assert.deepEqual(JSON.parse(tu.OC_JSON).map((o) => o.orden), ['10102374']);
});

test('la misma OC no se ofrece dos veces por lo mismo', () => {
  const p = preparar();
  const a = p.nuevo().turno;
  p.c.turnoAtender('tok7', a.turnoId);
  p.c.turnoCrearREC('tok7', a.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] });
  const b = p.nuevo('tok8', { factura: '90541311' }).turno;
  p.c.turnoAtender('tok8', b.turnoId);
  const r = j(p.c.turnoOCs('tok8', b.turnoId, 8, 1));
  assert.deepEqual(r.ocs[0].lineas.map((l) => l.masterId), ['002'], 'el 001 ya está en una REC sin entrada en el SIC');
  assert.throws(() => p.c.turnoCrearREC('tok8', b.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] }),
    /ya no tiene pendiente/, 'el servidor no lo acepta aunque la pantalla lo mande');
});

test('proveedor + factura repetida: se bloquea y se muestra el existente', () => {
  const p = preparar();
  const a = p.nuevo().turno;
  p.c.turnoAtender('tok7', a.turnoId);
  p.c.turnoCrearREC('tok7', a.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '002' }] });
  const antes = p.cabeceras().length;
  const b = p.nuevo('tok7', { factura: ' 9054 1310 ' }).turno;           // la misma factura, escrita distinto
  p.c.turnoAtender('tok7', b.turnoId);
  const r = j(p.c.turnoCrearREC('tok7', b.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] }));
  assert.equal(r.ok, false);
  assert.match(r.error, /ya está registrada/);
  assert.equal(r.duplicado.numero, 'M1');
  assert.equal(p.cabeceras().length, antes, 'no se creó otra REC');
  const otro = j(p.c.turnoCrearREC('tok7', b.turnoId, { proveedorId: 39, ocs: ['10102380'], marcados: [{ orden: '10102380', masterId: '050' }] }));
  assert.equal(otro.ok, true, 'la misma factura de otro proveedor sí pasa');
});

test('reintento después de crear la REC: no crea una segunda', () => {
  const p = preparar();
  const t = p.nuevo().turno;
  p.c.turnoAtender('tok7', t.turnoId);
  const original = p.c._turnosCompletarREC_;
  let veces = 0;
  p.c._turnosCompletarREC_ = function () { veces++; throw new Error('falla simulada después de crear la REC'); };
  const sel = { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] };
  assert.throws(() => p.c.turnoCrearREC('tok7', t.turnoId, sel), /falla simulada/);
  const conteo = p.turno(t.turnoId).ConteoID;
  assert.match(String(conteo), /^REC-/, 'el ConteoID quedó en el turno antes de la falla');
  assert.equal(p.turno(t.turnoId).Estado, 'En atención');
  const recs = p.cabeceras().length;
  p.c._turnosCompletarREC_ = original;
  const r = j(p.c.turnoCrearREC('tok7', t.turnoId, sel));
  assert.equal(r.ok, true, JSON.stringify(r));
  assert.equal(r.conteoId, conteo, 'termina con la misma REC');
  assert.equal(p.cabeceras().length, recs, 'no se creó otra');
  assert.equal(p.turno(t.turnoId).Estado, 'Atendido');
  assert.ok(JSON.parse(p.cabeceras().find((x) => x.ConteoID === conteo).Transporte_Datos).turno, 'y el transporte quedó escrito');
  assert.equal(veces, 1);
  assert.throws(() => p.c.turnoSoltar('tok7', t.turnoId), /no está en atención/);
});

test('rechazo sin OC: queda registrado y el correo va a COMPRAS del almacén', () => {
  const p = preparar();
  const t = p.nuevo('tok7', { placa: '', placaMotivo: 'OTRO', placaMotivoTexto: 'Camión prestado' }).turno;
  assert.throws(() => p.c.turnoRechazarSinOC('tok7', t.turnoId, ''), /Atender/, 'primero se atiende');
  p.c.turnoAtender('tok7', t.turnoId);
  const antes = p.gas.correos.length;
  const r = j(p.c.turnoRechazarSinOC('tok7', t.turnoId, 'No hay OC de este pedido'));
  assert.deepEqual([r.ok, r.correos], [true, 1]);
  const c = p.gas.correos[antes];
  assert.equal(c.to, 'compras101@prueba.test', 'solo COMPRAS activo con el 101');
  assert.match(c.subject, /rechazada sin OC · Almacén 101 · Turno M1/);
  assert.match(c.htmlBody, /Sin placa: Otro \(Camión prestado\)/);
  assert.match(c.htmlBody, /No hay OC de este pedido/);
  const tu = p.turno(t.turnoId);
  assert.equal(tu.Estado, 'Rechazado sin OC');
  assert.equal(tu.MotivoCierre, 'No hay OC de este pedido');
  assert.throws(() => p.c.turnoAtender('tok7', t.turnoId), /ya no está en espera/);
});

test('cancelar: con motivo; un atendido solo lo cancela un ADMIN y si su REC está cancelada', () => {
  const p = preparar();
  const a = p.nuevo().turno;
  assert.throws(() => p.c.turnoCancelar('tok7', a.turnoId, ' '), /motivo/);
  assert.equal(j(p.c.turnoCancelar('tok8', a.turnoId, 'El chofer se fue')).ok, true);
  assert.equal(p.turno(a.turnoId).Estado, 'Cancelado');
  const b = p.nuevo().turno;
  p.c.turnoAtender('tok7', b.turnoId);
  const r = j(p.c.turnoCrearREC('tok7', b.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] }));
  assert.throws(() => p.c.turnoCancelar('tok7', b.turnoId, 'error de captura'), /solo lo cancela un ADMIN/);
  assert.throws(() => p.c.turnoCancelar('tok1', b.turnoId, 'error de captura'), /Primero hay que cancelar su REC/);
  const shH = p.hoja('WMS_Conteos_Header');
  const fila = shH.v.findIndex((x) => x[0] === r.conteoId);
  shH.v[fila][5] = 'Cancelado';
  assert.equal(j(p.c.turnoCancelar('tok1', b.turnoId, 'REC cancelada por error de captura')).ok, true);
  const c = p.nuevo().turno;                          // con el turno cancelado, la misma factura ya no está bloqueada
  p.c.turnoAtender('tok7', c.turnoId);
  assert.equal(j(p.c.turnoCrearREC('tok7', c.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] })).ok, true);
});

test('Logística: transporte del turno en solo lectura; no pisa la col L ni rehace el JSON; la vía de siempre no cambia', () => {
  const p = preparar();
  const t = p.nuevo('tok7', { factura: 'F-1' }).turno;
  p.c.turnoAtender('tok7', t.turnoId);
  const rec = j(p.c.turnoCrearREC('tok7', t.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] })).conteoId;
  const viejo = j(p.c.crearTareaRecepcion('tok7', [{ articuloId: '050', cantidadEsperada: 3, descripcion: 'PAPEL', ordenes: [{ orden: '10102380' }] }], 'GRUPO FORMOSA', '101', '7')).conteoId;

  const lista = j(p.c.getRecepcionesPendientesLogistica_('7', '101'));
  const deTurno = lista.find((x) => x.id === rec), deSiempre = lista.find((x) => x.id === viejo);
  assert.equal(deTurno.turno.numero, 'M1');
  assert.equal(deTurno.turno.factura, 'F-1');
  assert.match(deTurno.turno.llegada, /^\d{2}:\d{2}$/);
  assert.equal(deSiempre.turno, null);

  const items = [{ articuloId: '001', recibido: 12, averiado: 1, descripcion: 'VASO 7', esperado: 12 }];
  const pantalla = { placa: 'ZZZ999', chofer: 'Otro Nombre', horaLlegada: '09:45', horaSalida: '10:30' };
  assert.equal(j(p.c.guardarLogisticaAlmacen_(rec, pantalla, ['DOC-PANTALLA'], items, [], '7')).success, true);
  let h = p.cabeceras().find((x) => x.ConteoID === rec);
  assert.equal(h.HoraLlegada, '', 'la col L sigue vacía');
  assert.equal(h.HoraSalida, '', 'la hora de salida de una REC de turno no la pone Logística (corte 1.1): la registra el chofer o el encargado');
  assert.equal(j(p.c.turnoSalida('tok7', t.turnoId)).ok, true, '«Camión salió»');
  h = p.cabeceras().find((x) => x.ConteoID === rec);
  assert.match(String(h.HoraSalida), /^\d{2}:\d{2}$/, 'y entonces sí llega a la col M');
  assert.match(String(p.hoja('WMS_Logistica_Historial').objetos().filter((x) => x['Conteo ID'] === rec).pop()['Hora Salida']), /^\d{2}:\d{2}$/, 'y a la última fila del historial');
  assert.equal(j(p.c.getRecepcionesPendientesLogistica_('7', '101')).find((x) => x.id === rec).turno.horaSalida, h.HoraSalida, 'Logística la ve en solo lectura');
  assert.throws(() => p.c.turnoSalida('tok7', t.turnoId), /ya tiene hora de salida/);
  const tr = JSON.parse(h.Transporte_Datos);
  assert.deepEqual([tr.placa, tr.chofer, tr.docs, tr.turno], ['L421883', 'Juan Paulino', ['F-1'], t.turnoId], 'lo de la pantalla no pisa el turno');
  assert.equal(p.lineas(rec)[0].Cantidad_Recibida_Logistica, 12, 'lo recibido sí se guarda');
  assert.equal(p.lineas(rec)[0].Cantidad_Averiada, 1);
  const hist = p.hoja('WMS_Logistica_Historial').objetos().find((x) => x['Conteo ID'] === rec);
  assert.deepEqual([hist['Placa Vehículo'], hist['Nombre Chofer'], hist.Documentos], ['L421883', 'Juan Paulino', 'F-1']);
  assert.match(String(hist['Hora Llegada']), /^\d{2}:\d{2}$/);

  assert.equal(j(p.c.guardarLogisticaAlmacen_(viejo, { placa: 'A12345', chofer: 'Pedro', horaLlegada: '08:00', horaSalida: '08:30' }, ['90541310'], [], [], '7')).success, true);
  const hv = p.cabeceras().find((x) => x.ConteoID === viejo);
  assert.equal(hv.HoraLlegada, '08:00', 'la vía de siempre sigue escribiendo la col L');
  assert.deepEqual(JSON.parse(hv.Transporte_Datos), { placa: 'A12345', chofer: 'Pedro', docs: ['90541310'], fotos: [] });
});

// ── Corte 1.1 ───────────────────────────────────────────────────────────────
function conServicio(p, n) {
  // Un turno que vino del servicio (con ServicioID) y un grabador de lo que el WMS le manda.
  n = n || 1;
  const eventos = [];
  p.gas.http = (metodo, url, cab, cuerpo) => {
    eventos.push({ metodo, url, cuerpo: cuerpo ? JSON.parse(cuerpo) : null });
    return { status: 200, tipo: 'application/json', cuerpo: Buffer.from('{"ok":true}') };
  };
  const datos = p.c._turnosLeer_();
  const fila = p.c.turnosFilaDesdeServicio_({ id: 'srv-' + n, puerta: '101', almacen: '101', numero: 3 + n, fecha: formatDate(new Date(), '', 'yyyy-MM-dd'),
    llegada: new Date().toISOString(), chofer: 'Del Servicio ' + n, placa: 'L77777' + n, factura: 'F-77' + n, proveedor_id: '8', proveedor_nombre: 'PLASTIFAR SA',
    estimacion: { hora: new Date(Date.now() + 3600000).toISOString(), delante: 1, fuera_de_horario: true } }, 'turno-srv-' + n, [], new Date());
  p.c._turnosAgregar_(datos, fila);
  return { eventos, turnoId: 'turno-srv-' + n, tipos: () => eventos.filter((e) => /eventos$/.test(e.url)).map((e) => e.cuerpo.tipo) };
}

test('cada acción avisa al servicio: llamado, espera, atendido, rechazado, cancelado, salida; los sin QR no', () => {
  const p = preparar();
  const s = conServicio(p);
  const d = j(p.c.turnoAtender('tok7', s.turnoId));
  assert.deepEqual([d.empresaChofer, d.proveedorChofer, d.fueraDeHorario], ['PLASTIFAR SA', '8', true], 'el detalle trae lo que dijo el chofer y la marca');
  assert.match(d.horaEstimada, /^\d{2}:\d{2}$/);
  p.c.turnoSoltar('tok7', s.turnoId);
  p.c.turnoAtender('tok7', s.turnoId);
  p.c.turnoAtender('tok7', s.turnoId);                     // reabrir el propio: sin evento
  const rec = j(p.c.turnoCrearREC('tok7', s.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] })).conteoId;
  assert.ok(rec);
  p.c.turnoSalida('tok7', s.turnoId);
  assert.deepEqual(s.tipos(), ['llamado', 'espera', 'llamado', 'atendido', 'salida']);
  const e = s.eventos.filter((x) => /eventos$/.test(x.url));
  assert.equal(e[0].url, 'http://servicio-de-prueba/api/v1/turnos/srv-1/eventos');
  assert.deepEqual([e[0].cuerpo.wms_id, e[0].cuerpo.usuario, e[0].cuerpo.origen], ['turno-srv-1', '7', 'wms']);
  assert.deepEqual([e[3].cuerpo.proveedor_id, e[3].cuerpo.proveedor_nombre], ['8', 'PLASTIFAR SA'], 'el atendido lleva el proveedor confirmado');
  assert.deepEqual([e[3].cuerpo.lineas, e[3].cuerpo.unidades], [1, 12], 'y el tamaño de la REC: 1 línea, 12 unidades esperadas');
  assert.equal('lineas' in e[0].cuerpo, false, 'el llamado no lleva tamaño');
  assert.match(e[4].cuerpo.hora, /^\d{4}-\d{2}-\d{2}T/);
  const t = p.turno(s.turnoId);
  assert.deepEqual([t.SalidaOrigen, !!t.HoraSalida], ['WMS', true]);
  // Sin QR: nada viaja al servicio.
  const m = p.nuevo().turno;
  p.c.turnoAtender('tok7', m.turnoId);
  p.c.turnoRechazarSinOC('tok7', m.turnoId, 'sin OC');
  assert.equal(s.tipos().length, 5, 'el turno registrado sin QR no manda eventos');
  // Rechazo y cancelación de turnos del servicio.
  const s2 = conServicio(p, 2);
  p.c.turnoAtender('tok7', s2.turnoId);
  p.c.turnoRechazarSinOC('tok7', s2.turnoId, 'sin OC');
  assert.deepEqual(s2.tipos(), ['llamado', 'rechazado']);
});

test('si el servicio no responde, la acción del WMS igual se hace', () => {
  const p = preparar();
  const s = conServicio(p);
  p.gas.http = () => { throw new Error('sin red'); };
  const d = j(p.c.turnoAtender('tok7', s.turnoId));
  assert.equal(d.estado, 'En atención');
  assert.equal(p.turno(s.turnoId).Estado, 'En atención');
  assert.match(JSON.parse(p.gas.cache.get('turnos_estado')).ultimoError, /evento llamado: sin red/);
});

test('cola: «En patio» con «Camión salió», avisos del servicio, marca de fuera de horario; la salida solo de un atendido', () => {
  const p = preparar();
  const s = conServicio(p);
  p.gas.cache.set('turnos_avisos', JSON.stringify(['Faltan horarios en almacenes.json']));
  let cola = j(p.c.turnosCola('tok7', '101'));
  assert.deepEqual(cola.avisos, ['Faltan horarios en almacenes.json']);
  assert.equal(cola.turnos[0].fueraDeHorario, true);
  assert.equal(cola.turnos[0].empresaChofer, 'PLASTIFAR SA');
  assert.deepEqual(cola.enPatio, []);
  assert.throws(() => p.c.turnoSalida('tok7', s.turnoId), /ya está atendido/);
  p.c.turnoAtender('tok7', s.turnoId);
  p.c.turnoCrearREC('tok7', s.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }] });
  cola = j(p.c.turnosCola('tok7', '101'));
  assert.deepEqual([cola.turnos.length, cola.enPatio.length, cola.enPatio[0].turnoId], [0, 1, s.turnoId], 'atendido sin salida: en patio');
  p.c.turnoSalida('tok7', s.turnoId);
  assert.equal(j(p.c.turnosCola('tok7', '101')).enPatio.length, 0, 'con salida ya no está en patio');
  assert.throws(() => p.c.turnoSalida('tok9', s.turnoId), /No tiene permiso en el almacén 101/);
});

test('el catálogo compacto para los no esperados: solo masters activos, con código, descripción y unidad', () => {
  const p = preparar();
  p.gas.ctx.getCatalogoProductos_ = () => ({ fuente: 'SQL', actualizado: '2026-10-15', items: [
    { articuloId: ' 001 ', descripcion: 'VASO 7', umb: 'CAJA', activo: true, esMaster: true, linea: 'X', e101: 5 },
    { articuloId: '002', descripcion: 'VASO 7 x 50', umb: 'PAQ', activo: true, esMaster: false },
    { articuloId: '003', descripcion: 'VIEJO', umb: 'CAJA', activo: false, esMaster: true }] });
  const r = j(p.c.turnoCatalogoProductos('tok7'));
  assert.deepEqual(r.items, [{ articuloId: '001', descripcion: 'VASO 7', umb: 'CAJA' }]);
  assert.equal(r.fuente, 'SQL');
  assert.throws(() => p.c.turnoCatalogoProductos('vencido'), /Tu sesión venció/);
});

test('la pestaña vieja recibe los encabezados nuevos al final, sin tocar las filas', () => {
  const p = preparar();
  const hoja = p.hoja('WMS_Recepcion_Llegada');
  hoja.v[0] = hoja.v[0].slice(0, 29);                      // como quedó la del clon en @79
  p.nuevo();
  assert.deepEqual(hoja.v[0].slice(29), ['ProveedorChofer', 'EmpresaTexto', 'HoraEstimada', 'FueraDeHorario', 'HoraSalida', 'SalidaOrigen', 'CanceladoPor', 'AtendidoEn']);
  assert.equal(p.turnos()[0].NumeroTurno, 'M1');
});

test('sin placa: el historial y el correo dicen el motivo, no una placa inventada', () => {
  const p = preparar();
  const t = p.nuevo('tok7', { placa: '', placaMotivo: 'NO_SE_VE' }).turno;
  p.c.turnoAtender('tok7', t.turnoId);
  const rec = j(p.c.turnoCrearREC('tok7', t.turnoId, { proveedorId: 8, ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '002' }] })).conteoId;
  const h = p.cabeceras().find((x) => x.ConteoID === rec);
  assert.deepEqual([JSON.parse(h.Transporte_Datos).placa, JSON.parse(h.Transporte_Datos).placa_motivo], ['', 'No se ve la placa']);
  p.c.guardarLogisticaAlmacen_(rec, { placa: '', chofer: '', horaLlegada: '', horaSalida: '11:00' }, [], [], [], '7');
  const hist = p.hoja('WMS_Logistica_Historial').objetos().find((x) => x['Conteo ID'] === rec);
  assert.equal(hist['Placa Vehículo'], 'Sin placa: No se ve la placa');
});
