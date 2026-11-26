// Auditoría de documentos (WMS - CLON/Controller_AuditoriaDocumentos.js): cuándo un caso está corregido.
//
// Corre el controlador de verdad con un SIC de mentira que responde cada consulta con un mundo chico y a la medida.
// Lo que prueba es la regla que pidió el usuario: un caso que existe y se corrige deja de estar entre lo que hay que
// atender y pasa a su propio nivel (CORREGIDO), que la pantalla enseña con su filtro. Y que «corregido» sea verdad:
// una devolución o una nota de crédito por menos de la factura no corrige un duplicado.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const FUENTE = fs.readFileSync(path.resolve(__dirname, '..', 'WMS - CLON', 'Controller_AuditoriaDocumentos.js'), 'utf8');

/** El SIC de mentira: reconoce cada consulta del reporte por lo que la distingue y devuelve lo que diga el mundo. */
function sicFalso(mundo) {
  const tipo = (sql) => /SELECT '([A-Z])' AS t/.exec(sql)[1];
  const enLista = (sql, columna) => new RegExp(columna.replace(/\./g, '\\.') + ' IN \\(([^)]*)\\)').exec(sql)[1].split(',').map((s) => s.trim().replace(/^'|'$/g, ''));
  // Los ajustes de inventario: el SIC de mentira filtra como lo haría el de verdad, con lo que pide la consulta.
  const ajustes = (filas, sql) => {
    if (filas === 'ERROR') throw new Error('el kardex no responde');
    const desde = /d\.MODIFICADO >= '(\d{8})'/.exec(sql)[1];
    const clases = enLista(sql, 'd.ClaseMovimientoID'), fuera = enLista(sql, 'd.AlmacenID NOT'), articulos = enLista(sql, 'd.ArticuloID');
    return filas.filter((r) => clases.includes(String(r.Clase)) && !fuera.includes(String(r.Alm)) && articulos.includes(r.a) && r.Fecha.substring(0, 10).replace(/-/g, '') >= desde);
  };
  // Lo que hizo cada documento: por defecto, todo lo que debe (kardex, cuenta; sin cobro). `mundo.efectos` lo cambia por
  // llave (DocumentoID de la factura o de la devolución, RowID de la transacción o de la recepción).
  const efectos = (sql) => {
    if (mundo.efectosError) throw new Error('el SIC no responde');
    const de = (re) => { const m = re.exec(sql); return m ? m[1].split(',').map((s) => s.trim().replace(/^'|'$/g, '')) : []; };
    const ef = mundo.efectos || {};
    // Como el SIC: una fila 'Doc' por documento y una más por cada cosa que hizo (e = Inv, Cli, Cob, Abierto).
    const out = [];
    const fila = (t, k, base, fac) => {
      const x = Object.assign({ Estado: '', Inv: '1', Cli: '1', Cob: '0', Abierto: '0' }, base, ef[k] || {});
      out.push({ t, e: 'Doc', k, Estado: x.Estado, Fac: fac || '' });
      if (t === 'N') return;
      ['Inv', 'Cli', 'Cob', 'Abierto'].forEach((e) => { if (x[e] === '1') out.push({ t, e, k, Estado: x.Estado, Fac: fac || '' }); });
    };
    const correcciones = mundo.correcciones || [];
    (/'F' AS t/.test(sql) ? de(/f\.DocumentoID IN \(([^)]*)\)/) : []).forEach((d) => {
      const cab = correcciones.find((c) => c.t === 'F' && c.Doc === d);
      out.push(fila('F', d, { Estado: cab ? cab.Estado : 'Completa' }));
      correcciones.filter((c) => c.t === 'D' && c.Doc === d).forEach((c) => out.push(fila('D', c.Ref, {}, d)));
      correcciones.filter((c) => c.t === 'N' && c.Doc === d).forEach((c, i) => out.push(fila('N', 'NC' + (i + 1), { Inv: '0' }, d)));
    });
    de(/v\.DocumentoID IN \(([^)]*)\)/).forEach((d) => out.push(fila('V', d, {})));
    de(/t\.RowID IN \(([^)]*)\)/).forEach((d) => out.push(fila('X', d, { Cli: '0', Estado: 'Completa' })));
    de(/r\.RowID IN \(([^)]*)\)/).forEach((d) => out.push(fila('R', d, {})));
    return out.filter(Boolean);
  };
  return (sql) => {
    (mundo.sql = mundo.sql || []).push(sql);
    if (/'Doc' AS e/.test(sql)) return sql.indexOf('OPT_DB') >= 0 ? [] : efectos(sql);
    if (/TinvMovimientosDetalle d /.test(sql)) return ajustes((sql.indexOf('OPT_DB') >= 0 ? mundo.ajustesOpt : mundo.ajustes) || [], sql);
    if (sql.indexOf('OPT_DB') >= 0) return [];                                   // Optimar, vacío
    if (/TinvArticulosDependientes/.test(sql)) return mundo.dependientes || [];  // códigos hijos con su padre y su factor
    if (/'O' AS t, RowID AS r/.test(sql)) return (mundo.ajustesQuien || []).filter((x) => enLista(sql, 'RowID').includes(String(x.r)));
    if (/RTRIM\(a\.ArticuloID\) AS k/.test(sql)) {
      return (mundo.articulos || [{ k: 'ART1', n: 'ARTICULO UNO', u: 'CAJA\n' }, { k: 'HIJO1', n: 'ARTICULO UNO (MEDIA CAJA)', u: 'PAQUETES' }]).filter((x) => enLista(sql, 'a.ArticuloID').includes(x.k));
    }
    if (/UsuarioID AS k, RTRIM\(UsuarioLogin\)/.test(sql)) return [{ k: '12', n: 'usuario_prueba' }, { k: '31', n: 'ajustador' }].filter((x) => enLista(sql, 'UsuarioID').includes(x.k));
    if (/HAVING COUNT\(\*\) > 300/.test(sql)) return mundo.genericos || [];      // clientes genéricos: por nombre ('G') o por cantidad ('P', 'F')
    if (/p\.PedidoID AS Num/.test(sql) && /z\.g > 1/.test(sql)) return mundo.pedidos || [];
    if (/p\.FacturaID AS Num/.test(sql)) return mundo.facturas || [];
    if (/t\.TransaccionID AS Num/.test(sql)) return mundo.transacciones || [];
    if (/r\.RecepcionID AS Num/.test(sql) && /z\.g > 1/.test(sql)) return [];      // comprobante repetido
    if (/m\.RowEstadoID = 2/.test(sql)) return [];                               // recepciones reescritas
    if (/v\.DevolucionID AS Num/.test(sql)) return [];                           // devoluciones gemelas
    if (/AS Modificado, s\.n/.test(sql)) return [];                              // pedidos cancelados
    if (/NOT EXISTS/.test(sql)) return [];                                       // borrados
    if (/TvenPedidosFacturas/.test(sql)) return mundo.pedidosFacturas || [];
    if (/'F' AS t, RTRIM\(f\.DocumentoID\) AS Doc/.test(sql)) return mundo.correcciones || [];
    if (/AS r, RTRIM\(d\.ArticuloID\) AS a/.test(sql)) return (mundo.renglones || []).filter((x) => x.t === tipo(sql));
    if (/RowEstadoID = 1 AND RowID IN/.test(sql)) return (mundo.rastro || []).filter((x) => x.t === tipo(sql));
    if (/TcliClientes|TsupProveedores|TsysUsuarios|TinvArticulos|TinvClaseMovimientos/.test(sql)) {
      return [{ t: 'C', k: '77', n: 'CLIENTE DE PRUEBA' }, { t: 'U', k: '12', n: 'usuario_prueba' }, { t: 'A', k: 'ART1', n: 'ARTICULO UNO' }, { t: 'K', k: '17', n: 'Ajuste de entrada' }, { t: 'K', k: '18', n: 'Ajuste de salida' }];
    }
    throw new Error('consulta que el SIC de mentira no conoce: ' + sql.substring(0, 140));
  };
}

function reporte(mundo) {
  const ctx = vm.createContext({
    ejecutarConsultaSQL_: sicFalso(mundo),
    getDbConfig_: () => ({ dbDpe: 'DPE_DB', dbSic: 'OPT_DB' }),
    SCRIPT_TIMEZONE: 'America/Santo_Domingo',
    Utilities: { formatDate: () => '2026-11-11' }
  });
  vm.runInContext(FUENTE, ctx, { filename: 'Controller_AuditoriaDocumentos.js' });
  const res = ctx.getReporteAuditoriaDocumentos_({ fechaInicio: '2026-07-01', fechaFin: '2026-07-31' });
  return JSON.parse(JSON.stringify(res));
}
const porAtender = (res) => res.data.filter((f) => f['01_NIVEL'] === 'CRÍTICO' || f['01_NIVEL'] === 'OBSERVACIÓN');
const corregidos = (res) => res.data.filter((f) => f['01_NIVEL'] === 'CORREGIDO');
const pasosDe = (res, f) => res.trazas[f['18_CASO']];

// ── Dos facturas iguales del mismo cliente, el mismo día, con 2 minutos de diferencia ──
const factura = (row, num, hora, extra) => Object.assign({ RowID: String(row), Num: String(num), Suc: '203', Fecha: '2026-07-27 ' + hora, Cli: '77', Usu: '12', Estado: 'Completa',
  Neto: '12000.0000', Doc: '20300' + num, Ped: '' }, extra || {});
const cabecera = (doc, estado) => ({ t: 'F', Doc: doc, Neto: '12000.0000', Estado: estado || 'Completa', Fecha: '2026-07-27 10:00:00', Usu: '12', Ref: '' });
const devolucion = (doc, monto) => ({ t: 'D', Doc: doc, Neto: String(monto), Estado: '', Fecha: '2026-07-28 09:00:00', Usu: '12', Ref: '203000900' });
const nota = (doc, monto) => ({ t: 'N', Doc: doc, Neto: String(monto), Estado: '', Fecha: '2026-07-29 09:00:00', Usu: '0', Ref: '' });
function facturasDuplicadas(correcciones) {
  return {
    facturas: [factura(1, 5001, '10:00:00'), factura(2, 5002, '10:02:00')],
    renglones: [{ t: 'F', r: '1', a: 'ART1', q: '5.0000' }, { t: 'F', r: '2', a: 'ART1', q: '5.0000' }],
    correcciones: [cabecera('203005001'), cabecera('203005002')].concat(correcciones || [])
  };
}

test('una factura duplicada sin corregir está entre lo que hay que atender', () => {
  const res = reporte(facturasDuplicadas());
  assert.equal(res.data.length, 1);
  const f = res.data[0];
  assert.equal(f['02_ALERTA'], 'D3');
  assert.equal(f['12_ESTADO'], 'PROBABLE SIN CORREGIR');
  assert.equal(f['01_NIVEL'], 'CRÍTICO');
  assert.equal(porAtender(res).length, 1);
  assert.equal(corregidos(res).length, 0);
  assert.equal(res.kpis['Críticos'], 1);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 12000);
  assert.equal(pasosDe(res, f).at(-1).titulo, 'Sin corregir hasta hoy');
});

test('la misma factura duplicada, ya con su devolución completa: deja de estar por atender y queda como corregida', () => {
  const res = reporte(facturasDuplicadas([devolucion('203005002', 12000)]));
  assert.equal(res.data.length, 1, 'el caso sigue existiendo, para el filtro de corregidos');
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'CORREGIDO');
  assert.equal(f['12_ESTADO'], 'CORREGIDO');
  assert.equal(porAtender(res).length, 0, 'no queda nada por atender');
  assert.equal(res.kpis['Críticos'], 0);
  assert.equal(res.kpis['Por revisar'], 0);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 0, 'el dinero corregido no cuenta');
  assert.equal(res.resumen.cuentas.corregidos, 1);
  assert.match(f['17_QUE_REVISAR'], /^Nada: ya se corrigió/);
  const pasos = pasosDe(res, f);
  assert.equal(pasos.at(-1).titulo, 'Se corrigió con devolución');
  assert.ok(!pasos.some((p) => p.t === 'mal'), 'un corregido no lleva paso rojo');
});

test('una nota de crédito por toda la factura también la corrige', () => {
  const res = reporte(facturasDuplicadas([nota('203005001', 12000)]));
  assert.equal(res.data[0]['01_NIVEL'], 'CORREGIDO');
  assert.equal(pasosDe(res, res.data[0]).at(-1).titulo, 'Se corrigió con nota de crédito');
});

test('una devolución por menos de la factura NO corrige el duplicado: sigue por atender y lo dice', () => {
  const res = reporte(facturasDuplicadas([devolucion('203005002', 3000)]));
  const f = res.data[0];
  assert.equal(f['12_ESTADO'], 'CORREGIDO EN PARTE');
  assert.equal(f['01_NIVEL'], 'CRÍTICO');
  assert.equal(corregidos(res).length, 0);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 12000);
  const pasos = pasosDe(res, f);
  assert.equal(pasos.at(-1).titulo, 'La corrección no cubre el duplicado');
  assert.equal(pasos.at(-1).t, 'mal');
  assert.match(f['17_QUE_REVISAR'], /falta devolver el resto/);
});

test('el 95 % de la factura ya cuenta como corregida; el 94 %, no', () => {
  assert.equal(reporte(facturasDuplicadas([devolucion('203005002', 11400)])).data[0]['01_NIVEL'], 'CORREGIDO');
  assert.equal(reporte(facturasDuplicadas([devolucion('203005002', 11280)])).data[0]['12_ESTADO'], 'CORREGIDO EN PARTE');
});

test('devolución y nota de crédito de la misma factura no se suman: puede ser la misma corrección vista dos veces', () => {
  const res = reporte(facturasDuplicadas([devolucion('203005002', 6000), nota('203005002', 6000)]));
  assert.equal(res.data[0]['12_ESTADO'], 'CORREGIDO EN PARTE');
});

test('dos devoluciones parciales de la misma factura sí se suman', () => {
  const res = reporte(facturasDuplicadas([devolucion('203005002', 6000), devolucion('203005002', 6000)]));
  assert.equal(res.data[0]['01_NIVEL'], 'CORREGIDO');
});

test('con tres facturas iguales, corregir una no basta: siguen dos cobradas', () => {
  const m = facturasDuplicadas([devolucion('203005002', 12000)]);
  m.facturas.push(factura(3, 5003, '10:04:00'));
  m.renglones.push({ t: 'F', r: '3', a: 'ART1', q: '5.0000' });
  m.correcciones.push(cabecera('203005003'));
  const res = reporte(m);
  assert.equal(res.data[0]['12_ESTADO'], 'CORREGIDO EN PARTE');
  m.correcciones.push(devolucion('203005003', 12000));
  assert.equal(reporte(m).data[0]['01_NIVEL'], 'CORREGIDO');
});

// ── Dos pedidos iguales, cada uno con su factura ──
function pedidosDuplicados(estadoSegunda, correcciones) {
  const pedido = (row, num, hora) => ({ RowID: String(row), Num: String(num), Suc: '203', Fecha: '2026-07-27 ' + hora, Cli: '77', Usu: '12', Estado: 'Facturado', Neto: '12000.0000', Doc: '20300' + num });
  return {
    pedidos: [pedido(11, 9001, '09:00:00'), pedido(12, 9002, '09:03:00')],
    renglones: [{ t: 'P', r: '11', a: 'ART1', q: '5.0000' }, { t: 'P', r: '12', a: 'ART1', q: '5.0000' }],
    rastro: [{ t: 'P', r: '11', Usu: '12', Fecha: '2026-07-27 09:00:00' }, { t: 'P', r: '12', Usu: '12', Fecha: '2026-07-27 09:03:00' }],
    pedidosFacturas: [{ p: '203009001', f: '203005011' }, { p: '203009002', f: '203005012' }],
    correcciones: [cabecera('203005011'), cabecera('203005012', estadoSegunda)].concat(correcciones || [])
  };
}

test('pedido duplicado y facturado dos veces: por atender mientras nada lo corrija', () => {
  const res = reporte(pedidosDuplicados());
  assert.equal(res.data[0]['02_ALERTA'], 'D1');
  assert.equal(res.data[0]['12_ESTADO'], 'PROBABLE SIN CORREGIR');
  assert.equal(porAtender(res).length, 1);
});

test('si una de las dos facturas se anula, el pedido duplicado queda corregido', () => {
  const res = reporte(pedidosDuplicados('Anulada'));
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'CORREGIDO');
  assert.equal(porAtender(res).length, 0);
  assert.match(f['13_LECTURA'], /una de las facturas se anuló/);
  assert.ok(pasosDe(res, f).some((p) => p.t === 'anu' && /anulada/.test(p.titulo)));
});

test('pedido duplicado con devolución completa de una factura: corregido; con devolución parcial: sigue abierto', () => {
  assert.equal(reporte(pedidosDuplicados('Completa', [devolucion('203005011', 12000)])).data[0]['01_NIVEL'], 'CORREGIDO');
  const parcial = reporte(pedidosDuplicados('Completa', [devolucion('203005011', 2000)]));
  assert.equal(parcial.data[0]['12_ESTADO'], 'CORREGIDO EN PARTE');
  assert.equal(porAtender(parcial).length, 1);
});

// ── Dos transacciones de inventario iguales ──
function transaccionesDuplicadas(conReverso) {
  const tx = (row, num, clase, dia) => ({ RowID: String(row), Num: String(num), Clase: String(clase), Suc: '101', Fecha: '2026-07-' + dia + ' 00:00:00', Estado: 'Completa', Costo: '15000.0000', Obs: 'ajuste de prueba' });
  const m = {
    transacciones: [tx(21, 700, 17, '10'), tx(22, 701, 17, '12')],
    renglones: [{ t: 'X', r: '21', a: 'ART1', q: '8.0000' }, { t: 'X', r: '22', a: 'ART1', q: '8.0000' }],
    rastro: [{ t: 'X', r: '21', Usu: '12', Fecha: '2026-07-10 08:00:00' }, { t: 'X', r: '22', Usu: '12', Fecha: '2026-07-12 08:00:00' }]
  };
  if (conReverso) {
    m.transacciones.push(tx(23, 702, 18, '13'));
    m.renglones.push({ t: 'X', r: '23', a: 'ART1', q: '8.0000' });
    m.rastro.push({ t: 'X', r: '23', Usu: '12', Fecha: '2026-07-13 08:00:00' });
  }
  return m;
}

test('transacción de inventario duplicada: por atender; cuando aparece su reverso, corregida', () => {
  const antes = reporte(transaccionesDuplicadas(false));
  assert.equal(antes.data.length, 1);
  assert.equal(antes.data[0]['02_ALERTA'], 'D4');
  assert.equal(porAtender(antes).length, 1);
  const despues = reporte(transaccionesDuplicadas(true));
  const d4 = despues.data.filter((f) => f['02_ALERTA'] === 'D4');
  assert.equal(d4.length, 1);
  assert.equal(d4[0]['12_ESTADO'], 'YA REVERSADA');
  assert.equal(d4[0]['01_NIVEL'], 'CORREGIDO');
  assert.equal(porAtender(despues).filter((f) => f['02_ALERTA'] === 'D4').length, 0);
});

// ── El cliente genérico: sus documentos iguales solo son un duplicado si se hicieron casi a la vez ──
const GENERICO = [{ t: 'G', Cli: '77', n: '0' }];
function facturasDelGenerico(horas, genericos) {
  const m = { genericos: genericos === undefined ? GENERICO : genericos, facturas: [], renglones: [], correcciones: [] };
  horas.forEach((h, i) => {
    m.facturas.push(factura(i + 1, 5001 + i, h));
    m.renglones.push({ t: 'F', r: String(i + 1), a: 'ART1', q: '5.0000' });
    m.correcciones.push(cabecera('20300' + (5001 + i)));
  });
  return m;
}

test('cliente genérico: dos facturas iguales con 20 segundos de diferencia son un caso', () => {
  const res = reporte(facturasDelGenerico(['10:00:00', '10:00:20']));
  assert.equal(res.data.length, 1);
  const f = res.data[0];
  assert.equal(f['02_ALERTA'], 'D3');
  assert.equal(f['12_ESTADO'], 'PROBABLE SIN CORREGIR');
  assert.equal(f['10_SEPARACION'], '20 s');
  assert.match(f['13_LECTURA'], /Hechas con 20 s de diferencia/);
  assert.match(f['13_LECTURA'], /cliente genérico: cuenta porque se hicieron casi a la vez/);
});

test('cliente genérico: las mismas dos facturas con 5 minutos de diferencia NO son un caso', () => {
  const res = reporte(facturasDelGenerico(['10:00:00', '10:05:00']));
  assert.equal(res.data.length, 0);
  assert.equal(res.kpis['Críticos'] + res.kpis['Por revisar'], 0);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 0);
});

test('el mismo par con 5 minutos, de un cliente con nombre propio, sigue siendo un caso', () => {
  const res = reporte(facturasDelGenerico(['10:00:00', '10:05:00'], []));
  assert.equal(res.data.length, 1);
  assert.equal(res.data[0]['12_ESTADO'], 'PROBABLE SIN CORREGIR');
  assert.doesNotMatch(res.data[0]['13_LECTURA'], /genérico/);
});

test('cliente genérico: justo un minuto cuenta; un minuto y un segundo, no', () => {
  assert.equal(reporte(facturasDelGenerico(['10:00:00', '10:01:00'])).data.length, 1);
  assert.equal(reporte(facturasDelGenerico(['10:00:00', '10:01:01'])).data.length, 0);
});

test('cliente genérico: tres iguales, dos seguidas y otra horas después: el caso son solo las dos seguidas', () => {
  const res = reporte(facturasDelGenerico(['10:00:00', '10:00:40', '15:00:00']));
  assert.equal(res.data.length, 1);
  assert.equal(res.data[0]['08_DOCUMENTOS'], '203005001 · 203005002');
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 12000, 'solo la segunda factura, no la de la tarde');
});

test('cliente genérico: dos parejas el mismo día son dos casos, no uno de cuatro', () => {
  const res = reporte(facturasDelGenerico(['10:00:00', '10:00:30', '16:00:00', '16:00:10']));
  assert.deepEqual(res.data.map((f) => f['08_DOCUMENTOS']).sort(), ['203005001 · 203005002', '203005003 · 203005004']);
});

test('cliente genérico: una cadena de tres con medio minuto entre cada una es un solo caso de tres', () => {
  const res = reporte(facturasDelGenerico(['10:00:00', '10:00:30', '10:01:00']));
  assert.equal(res.data.length, 1);
  assert.equal(res.data[0]['08_DOCUMENTOS'].split(' · ').length, 3);
});

test('quien compra muchísimas veces al año se trata como genérico aunque su nombre no lo diga', () => {
  const porCantidad = [{ t: 'F', Cli: '77', n: '819' }];
  assert.equal(reporte(facturasDelGenerico(['10:00:00', '10:05:00'], porCantidad)).data.length, 0);
  assert.equal(reporte(facturasDelGenerico(['10:00:00', '10:00:20'], porCantidad)).data.length, 1);
});

test('cliente genérico, corregido: la pareja hecha a la vez y ya devuelta va a los corregidos', () => {
  const m = facturasDelGenerico(['10:00:00', '10:00:20']);
  m.correcciones.push(devolucion('203005002', 12000));
  assert.equal(reporte(m).data[0]['01_NIVEL'], 'CORREGIDO');
});

test('cliente genérico, pedidos: dos iguales facturados con 3 minutos no son un caso; con 30 segundos, sí', () => {
  const lejos = pedidosDuplicados();
  lejos.genericos = GENERICO;
  assert.equal(reporte(lejos).data.length, 0);
  const cerca = pedidosDuplicados();
  cerca.genericos = GENERICO;
  cerca.pedidos[1].Fecha = '2026-07-27 09:00:30';
  cerca.rastro[1].Fecha = '2026-07-27 09:00:30';
  const res = reporte(cerca);
  assert.equal(res.data.length, 1);
  assert.equal(res.data[0]['02_ALERTA'], 'D1');
  assert.match(res.data[0]['13_LECTURA'], /cliente genérico/);
});

test('lo que no era un problema no llega: ni a la lista, ni a un filtro, ni al Excel; solo se cuenta', () => {
  // Dos traslados entre empresas iguales (clase 27): un traslado que se repite, no un duplicado.
  const m = transaccionesDuplicadas(false);
  m.transacciones.forEach((t) => { t.Clase = '27'; });
  const res = reporte(m);
  assert.equal(res.data.length, 0);
  assert.equal(Object.keys(res.trazas).length, 0);
  assert.equal(res.resumen.fuera.explicados, 1);
  assert.equal(res.resumen.fuera.menores, 0);
  assert.equal(res.kpis['Críticos'] + res.kpis['Por revisar'], 0);
});

test('un duplicado de menos de RD$ 200 tampoco llega', () => {
  const m = facturasDuplicadas();
  m.facturas.forEach((f) => { f.Neto = '150.0000'; });
  m.correcciones.forEach((c) => { c.Neto = '150.0000'; });
  const res = reporte(m);
  assert.equal(res.data.length, 0);
  assert.equal(res.resumen.fuera.menores, 1);
  assert.equal(res.resumen.fuera.explicados, 0);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 0);
});

test('solo llegan tres niveles: crítico, por revisar y corregido', () => {
  const m = facturasDuplicadas([devolucion('203005002', 12000)]);
  Object.assign(m, { transacciones: transaccionesDuplicadas(false).transacciones.concat(transaccionesDuplicadas(false).transacciones.map((t, i) => Object.assign({}, t, { RowID: String(31 + i), Num: String(800 + i), Clase: '27' }))) });
  m.renglones = m.renglones.concat(transaccionesDuplicadas(false).renglones, [{ t: 'X', r: '31', a: 'ART1', q: '3.0000' }, { t: 'X', r: '32', a: 'ART1', q: '3.0000' }]);
  m.rastro = transaccionesDuplicadas(false).rastro;
  const res = reporte(m);
  assert.deepEqual(res.data.map((f) => f['01_NIVEL']), ['CRÍTICO', 'CORREGIDO']);
  assert.equal(res.resumen.fuera.explicados, 1);
});

test('los corregidos van después de lo que hay que atender, y cada caso conserva su trazabilidad', () => {
  const m = facturasDuplicadas([devolucion('203005002', 12000)]);
  Object.assign(m, { transacciones: transaccionesDuplicadas(false).transacciones });
  m.renglones = m.renglones.concat(transaccionesDuplicadas(false).renglones);
  m.rastro = transaccionesDuplicadas(false).rastro;
  const res = reporte(m);
  assert.deepEqual(res.data.map((f) => f['01_NIVEL']), ['CRÍTICO', 'CORREGIDO']);
  res.data.forEach((f) => assert.ok(pasosDe(res, f).length >= 3));
});

// ── Los productos de cada documento y los ajustes de inventario que se les hicieron después ──
// Pedido del usuario (12/11/2026): «otra línea de trazabilidad que apunte si se han hecho ajustes de algunos de los
// productos que se encuentran ahí» y «cuando yo le dé al doc, que aparezca información de los productos que contiene y
// las cantidades». Ajuste: positivo (17), negativo (18) y toma física (8 y 9); sin averías; hasta la fecha.
const ajuste = (extra) => Object.assign({ Alm: '203', a: 'ART1', Fecha: '2026-08-02 16:40:00', Clase: '17', q: '5.0000', Mov: '9001', Num: '20300412', Suc: '203', Tx: '501' }, extra || {});
const QUIEN = [{ t: 'O', r: '501', Usu: '0', Fecha: '', Obs: 'sobrante en conteo' }, { t: 'Q', r: '501', Usu: '31', Fecha: '2026-08-02 16:39:00', Obs: '' }];
const ajustesDe = (res, f) => res.ajustes[f['18_CASO']] || [];
const sqlDeAjustes = (m) => m.sql.filter((s) => /TinvMovimientosDetalle d /.test(s) && !/'Doc' AS e/.test(s) && s.indexOf('OPT_DB') < 0);

test('cada documento del caso trae sus productos con la cantidad, el nombre y la unidad', () => {
  const m = facturasDuplicadas();
  m.renglones.push({ t: 'F', r: '1', a: 'HIJO1', q: '2.0000' }, { t: 'F', r: '2', a: 'HIJO1', q: '2.0000' });
  const res = reporte(m);
  const f = res.data[0];
  assert.deepEqual(res.productos[f['18_CASO']], { '203005001': [['ART1', 5], ['HIJO1', 2]], '203005002': [['ART1', 5], ['HIJO1', 2]] });
  assert.deepEqual(res.articulos.ART1, ['ARTICULO UNO', 'caja'], 'la unidad llega limpia: sin el salto de línea y en minúscula');
  assert.deepEqual(res.articulos.HIJO1, ['ARTICULO UNO (MEDIA CAJA)', 'paquetes']);
  assert.deepEqual(res.ajustes, {}, 'sin ajustes no hay línea');
  assert.equal(f['19_AJUSTES'], '');
  assert.equal(res.resumen.cuentas.conAjustes, 0);
  assert.deepEqual(res.avisos, []);
});

test('un ajuste posterior del mismo producto en el mismo almacén sale en la línea de ajustes; si es por la misma cantidad, lo dice', () => {
  const m = facturasDuplicadas();
  m.ajustes = [ajuste()];
  m.ajustesQuien = QUIEN;
  const res = reporte(m);
  const f = res.data[0];
  assert.deepEqual(ajustesDe(res, f), [{ t: 'up', titulo: 'Ajuste positivo 20300412', ts: '2026-08-02 16:40:00', detalle: 'Usuario: u31 · «sobrante en conteo»', lineas: [['ART1', 5, 1]] }]);
  assert.equal(f['19_AJUSTES'], '1 ajuste, 1 por la misma cantidad');
  assert.equal(res.personas.u31, 'ajustador', 'el nombre de quien ajustó viaja en el diccionario, no en el paso');
  assert.equal(res.resumen.cuentas.conAjustes, 1);
  assert.equal(res.resumen.cuentas.conAjusteIgual, 1);
  assert.equal(f['01_NIVEL'], 'CRÍTICO', 'un ajuste no cambia el nivel del caso');
});

test('un ajuste por otra cantidad sale sin la marca, y uno negativo va con su signo', () => {
  const m = facturasDuplicadas();
  m.ajustes = [ajuste({ q: '3.0000' }), ajuste({ Clase: '18', q: '2.0000', Mov: '9002', Num: '20300413', Tx: '502', Fecha: '2026-09-10 09:00:00' })];
  const res = reporte(m);
  const aj = ajustesDe(res, res.data[0]);
  assert.deepEqual(aj.map((p) => [p.t, p.titulo, p.lineas]), [['up', 'Ajuste positivo 20300412', [['ART1', 3, 0]]], ['down', 'Ajuste negativo 20300413', [['ART1', -2, 0]]]]);
  assert.equal(res.data[0]['19_AJUSTES'], '2 ajustes');
  assert.equal(res.resumen.cuentas.conAjusteIgual, 0);
  assert.match(aj[1].detalle, /^Sin rastro de quién lo hizo · sin observación$/);
});

test('se mira hasta la fecha: un ajuste de meses después también sale', () => {
  const m = facturasDuplicadas();
  m.ajustes = [ajuste({ Fecha: '2026-11-10 10:00:00' })];
  assert.equal(ajustesDe(reporte(m), reporte(m).data[0]).length, 1);
});

test('solo cuentan ajuste positivo, ajuste negativo y toma física: ni averías ni decimales', () => {
  const m = facturasDuplicadas();
  m.ajustes = [ajuste({ Clase: '19', Mov: '1' }), ajuste({ Clase: '23', Mov: '2' }), ajuste({ Clase: '6', Mov: '3' }), ajuste({ Clase: '8', Mov: '4', Tx: undefined }), ajuste({ Clase: '9', Mov: '5', Tx: undefined, a: 'ART1' })];
  const res = reporte(m);
  assert.match(sqlDeAjustes(m)[0], /d\.ClaseMovimientoID IN \(8, 9, 17, 18\)/);
  assert.deepEqual(ajustesDe(res, res.data[0]).map((p) => p.titulo), ['Toma física 20300412', 'Toma física 20300412']);
});

test('de una toma física no se dice quién: el SIC no lo guarda; con entradas y salidas es un solo paso', () => {
  const m = facturasDuplicadas();
  m.renglones.push({ t: 'F', r: '1', a: 'ART2', q: '1.0000' }, { t: 'F', r: '2', a: 'ART2', q: '1.0000' });
  m.ajustes = [ajuste({ Clase: '9', q: '2.0000', Mov: '777', Num: '20300023', Tx: undefined, Fecha: '2026-09-15 00:00:00' }),
    ajuste({ Clase: '8', q: '4.0000', Mov: '777', Num: '20300023', Tx: undefined, Fecha: '2026-09-15 00:00:00', a: 'ART2' })];
  const res = reporte(m);
  assert.deepEqual(ajustesDe(res, res.data[0]), [{ t: 'mix', titulo: 'Toma física 20300023', ts: '2026-09-15 00:00:00', detalle: 'El SIC no guarda quién la hizo', lineas: [['ART2', 4, 0], ['ART1', -2, 0]] }]);
});

test('un ajuste anterior al primer documento del caso no sale; el del mismo día, sí', () => {
  const m = facturasDuplicadas();
  // El caso de inventario empieza el 10/07 y obliga a la consulta a mirar desde antes del 27/07.
  Object.assign(m, { transacciones: transaccionesDuplicadas(false).transacciones });
  m.renglones = m.renglones.concat([{ t: 'X', r: '21', a: 'ART9', q: '8.0000' }, { t: 'X', r: '22', a: 'ART9', q: '8.0000' }]);
  m.rastro = transaccionesDuplicadas(false).rastro;
  m.ajustes = [ajuste({ Fecha: '2026-07-20 10:00:00', Mov: '1', Num: '1' }), ajuste({ Fecha: '2026-07-27 08:00:00', Mov: '2', Num: '2' })];
  const res = reporte(m);
  assert.match(sqlDeAjustes(m)[0], /d\.MODIFICADO >= '20260710'/, 'la consulta empieza en el caso más viejo');
  const d3 = res.data.find((f) => f['02_ALERTA'] === 'D3');
  assert.deepEqual(ajustesDe(res, d3).map((p) => p.titulo), ['Ajuste positivo 2']);
});

test('otro almacén no cuenta; el 101 y el 102 se miran juntos, cada uno en su libro', () => {
  const m = transaccionesDuplicadas(false);          // un caso del 101
  m.ajustes = [ajuste({ Alm: '203', Mov: '1', Num: '1' }), ajuste({ Alm: '101', Mov: '2', Num: '2', Suc: '101', Clase: '18', q: '8.0000' })];
  m.ajustesOpt = [ajuste({ Alm: '102', Mov: '3', Num: '3', Suc: '102', Fecha: '2026-08-05 10:00:00' })];
  const res = reporte(m);
  assert.deepEqual(ajustesDe(res, res.data[0]).map((p) => [p.titulo, p.lineas[0][2]]), [['Ajuste negativo 2', 1], ['Ajuste positivo 3', 0]]);
  // Un caso del 203 no abre el libro de Optimar.
  const m2 = facturasDuplicadas();
  m2.ajustesOpt = [ajuste({ Alm: '102', Mov: '3', Num: '3', Suc: '102' })];
  const res2 = reporte(m2);
  assert.deepEqual(res2.ajustes, {});
  assert.equal(m2.sql.filter((s) => /TinvMovimientosDetalle d /.test(s) && s.indexOf('OPT_DB') >= 0).length, 0);
});

test('en un caso de inventario, sus propias transacciones no salen como ajuste; las demás, sí', () => {
  const m = transaccionesDuplicadas(true);            // 700 y 701 (clase 17) y su reverso 702 (clase 18), sucursal 101
  m.ajustes = [ajuste({ Alm: '101', Suc: '101', Num: '700', Mov: '1', q: '8.0000', Fecha: '2026-07-10 08:00:00' }),
    ajuste({ Alm: '101', Suc: '101', Num: '701', Mov: '2', q: '8.0000', Fecha: '2026-07-12 08:00:00' }),
    ajuste({ Alm: '101', Suc: '101', Num: '702', Mov: '3', q: '8.0000', Clase: '18', Fecha: '2026-07-13 08:00:00' }),
    ajuste({ Alm: '101', Suc: '101', Num: '900', Mov: '4', q: '1.0000', Clase: '18', Fecha: '2026-07-20 08:00:00' }),
    ajuste({ Alm: '101', Suc: '101', Num: '700', Mov: '5', q: '8.0000', Clase: '18', Fecha: '2026-07-21 08:00:00' })];
  const res = reporte(m);
  const d4 = res.data.find((f) => f['02_ALERTA'] === 'D4');
  assert.deepEqual(ajustesDe(res, d4).map((p) => p.titulo), ['Ajuste negativo 900', 'Ajuste negativo 700'], 'la 700 de clase 18 es otra transacción: el número se repite entre clases');
  assert.deepEqual(Object.keys(res.productos[d4['18_CASO']]).sort(), ['700', '701', '702'], 'el reverso también enseña lo que trae');
});

test('un código hijo y su padre son el mismo producto: se comparan en unidades del padre', () => {
  const m = facturasDuplicadas();
  m.renglones = [{ t: 'F', r: '1', a: 'HIJO1', q: '10.0000' }, { t: 'F', r: '2', a: 'HIJO1', q: '10.0000' }];
  m.dependientes = [{ a: 'HIJO1', m: 'ART1', f: '0.5' }, { a: 'OTRO', m: 'ART7', f: '0.25' }, { a: 'HIJO1', m: 'ART7', f: '1' }];
  m.ajustes = [ajuste({ a: 'ART1', q: '5.0000' }), ajuste({ a: 'HIJO1', q: '4.0000', Mov: '9002', Num: '20300413', Tx: '502', Clase: '18', Fecha: '2026-08-03 10:00:00' }), ajuste({ a: 'ART7', Mov: '9003' })];
  const res = reporte(m);
  const f = res.data[0];
  assert.deepEqual(enListaDe(sqlDeAjustes(m)[0]), ['ART1', 'HIJO1'], 'se piden el padre y sus hijos, y nada más');
  assert.deepEqual(ajustesDe(res, f).map((p) => p.lineas), [[['ART1', 5, 1]], [['HIJO1', -4, 0]]], '10 medias cajas son 5 cajas: el ajuste al padre es por la misma cantidad');
  assert.deepEqual(res.articulos.HIJO1, ['ARTICULO UNO (MEDIA CAJA)', 'paquetes', 'ART1'], 'el padre viaja con el artículo: con él la pantalla junta el producto con su ajuste');
  assert.deepEqual(res.articulos.ART1, ['ARTICULO UNO', 'caja']);
});
const enListaDe = (sql) => /d\.ArticuloID IN \(([^)]*)\)/.exec(sql)[1].split(',').map((s) => s.trim().replace(/^'|'$/g, '')).sort();

test('dos renglones del mismo artículo en un ajuste se suman, y un caso corregido también enseña sus ajustes', () => {
  const m = facturasDuplicadas([devolucion('203005002', 12000)]);
  m.ajustes = [ajuste({ q: '2.0000' }), ajuste({ q: '3.0000' })];
  m.ajustesQuien = QUIEN;
  const res = reporte(m);
  assert.equal(res.data[0]['01_NIVEL'], 'CORREGIDO');
  assert.deepEqual(ajustesDe(res, res.data[0]).map((p) => p.lineas), [[['ART1', 5, 1]]]);
});

test('si el kardex no responde, el reporte sale igual, con los productos, y lo avisa', () => {
  const m = facturasDuplicadas();
  m.ajustes = 'ERROR';
  const res = reporte(m);
  assert.equal(res.data.length, 1);
  assert.deepEqual(res.ajustes, {});
  assert.deepEqual(Object.keys(res.productos[res.data[0]['18_CASO']]), ['203005001', '203005002']);
  assert.equal(res.avisos.length, 1);
  assert.match(res.avisos[0], /No se pudieron leer los ajustes de inventario de D' Plásticos Edison \(el kardex no responde\)/);
});

test('ni los productos ni los ajustes llevan dinero, y los pasos de los ajustes no llevan nombres', () => {
  const m = facturasDuplicadas();
  m.ajustes = [ajuste()];
  m.ajustesQuien = QUIEN;
  const res = reporte(m);
  const texto = JSON.stringify([res.productos, res.ajustes, res.articulos]);
  assert.doesNotMatch(texto, /RD\$|MONTO|COSTO|PRECIO|12000/);
  assert.doesNotMatch(JSON.stringify(res.ajustes), /ajustador|usuario_prueba/);
  sqlDeAjustes(m).concat(m.sql.filter((s) => /TsysUsuarios/.test(s))).forEach((s) => assert.doesNotMatch(s, /Password|Clave|Costo|Precio|--|;/i));
});

// ── Lo que hizo cada documento (13/11/2026) ──
// El usuario: «lo que realmente debemos medir es qué documento duplicado movió el inventario o afectó al cliente; los que
// no, se pueden mostrar, pero no en un estado tan crítico», y «cobrado dos veces, siempre crítico».
const efectoDe = (res, f) => res.efectos[f['18_CASO']];
const conMonto = (m, neto) => {
  m.facturas.forEach((f) => { f.Neto = String(neto); });
  m.correcciones.forEach((c) => { if (c.t === 'F') c.Neto = String(neto); });
  return m;
};

test('cobrado dos veces es crítico aunque valga menos de RD$ 10,000', () => {
  const m = conMonto(facturasDuplicadas(), 4850);
  m.efectos = { '203005001': { Cob: '1' }, '203005002': { Cob: '1' } };
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'CRÍTICO');
  assert.equal(f['20_EFECTO'], 'Cobrado 2 veces');
  assert.equal(efectoDe(res, f).tipo, 'cobrado');
  assert.deepEqual(efectoDe(res, f).doble, [0, 1, 2]);
  assert.deepEqual(efectoDe(res, f).cols, ['Inventario', 'Cliente', 'Cobro']);
  assert.match(f['17_QUE_REVISAR'], /^Devolución de la factura 203005002 .* devolverle al cliente lo que pagó de más/);
  assert.match(f['13_LECTURA'], /tienen un cobro aplicado/);
  assert.equal(res.kpis['Críticos'], 1);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 4850);
  assert.equal(res.resumen.cuentas.cobradoDosVeces, 1);
});

test('cobrado dos veces sale aunque valga menos de RD$ 200, que antes no contaba', () => {
  const m = conMonto(facturasDuplicadas(), 150);
  m.efectos = { '203005001': { Cob: '1' }, '203005002': { Cob: '1' } };
  const res = reporte(m);
  assert.equal(res.data.length, 1);
  assert.equal(res.data[0]['01_NIVEL'], 'CRÍTICO');
  assert.equal(res.resumen.fuera.menores, 0);
});

test('cargado dos veces y cobrado una sola: se queda con el nivel de su monto', () => {
  const m = conMonto(facturasDuplicadas(), 4850);
  m.efectos = { '203005001': { Cob: '1' } };
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'OBSERVACIÓN');
  assert.equal(f['20_EFECTO'], 'Cargado 2 veces, sin cobrar');
  assert.match(f['17_QUE_REVISAR'], /^Devolución de la factura 203005002 antes de que el cliente la pague/);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 4850);
});

test('sin efecto: la factura que se guardó a medias no es crítica, se anula y no suma dinero', () => {
  const m = facturasDuplicadas();
  m.efectos = { '203005002': { Inv: '0', Cli: '0', Abierto: '1' } };
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'SIN EFECTO');
  assert.equal(f['20_EFECTO'], 'Sin efecto: anular');
  assert.match(f['17_QUE_REVISAR'], /^Anular la factura 203005002\. No usar devolución ni nota de crédito/);
  assert.match(efectoDe(res, f).nota, /se quedó a medio guardar: no movió el inventario ni se le cargó al cliente/);
  assert.equal(efectoDe(res, f).filas[1][0], 'Factura 203005002 · a medio guardar');
  assert.deepEqual(efectoDe(res, f).filas[1].slice(1, 4), [0, 0, 0]);
  assert.deepEqual(efectoDe(res, f).doble, []);
  assert.equal(res.kpis['Críticos'] + res.kpis['Por revisar'], 0);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 0);
  assert.equal(res.resumen.cuentas.sinEfecto, 1);
  assert.equal(res.resumen.porAlerta.D3.sinEfecto, 1);
});

test('la devolución sobre una factura que no movió nada: crítica, aunque el reporte la daba por corregida', () => {
  const m = facturasDuplicadas([devolucion('203005002', 12000)]);
  m.efectos = { '203005002': { Inv: '0', Cli: '0', Abierto: '1' } };
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['12_ESTADO'], 'CORREGIDO', 'por la regla del 95 %, corregida');
  assert.equal(f['01_NIVEL'], 'CRÍTICO', 'por su efecto, crítica');
  assert.equal(f['20_EFECTO'], 'La corrección no corresponde');
  assert.match(f['17_QUE_REVISAR'], /^Con Contabilidad: reversar la devolución 203000900 y anular la factura 203005002\./);
  assert.match(efectoDe(res, f).nota, /metió al inventario mercancía que nunca salió y le acreditó al cliente un cargo que no existía/);
  const fila = efectoDe(res, f).filas.find((x) => /^Devolución 203000900/.test(x[0]));
  assert.equal(fila[4], 'no correspondía');
  assert.equal(fila[3], null, 'una devolución no tiene cobro');
  assert.equal(res.resumen.cuentas.correccionesQueNoCorresponden, 1);
  assert.equal(res.resumen.cuentas.corregidos, 0);
});

test('la devolución sobre una factura que sí movió todo es una corrección buena', () => {
  const res = reporte(facturasDuplicadas([devolucion('203005002', 12000)]));
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'CORREGIDO');
  assert.equal(f['20_EFECTO'], '');
  assert.equal(efectoDe(res, f).tipo, 'corregido');
  assert.match(f['17_QUE_REVISAR'], /^Nada: ya se corrigió/);
  assert.ok(!efectoDe(res, f).filas.some((x) => x[4]), 'ninguna fila marcada');
});

test('de contado: dos salidas de inventario y nada en la cuenta del cliente; se queda con su monto y no suma dinero', () => {
  const m = facturasDuplicadas();
  m.efectos = { '203005001': { Cli: '0' }, '203005002': { Cli: '0' } };
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'CRÍTICO', 'RD$ 12,000: por monto');
  assert.equal(f['20_EFECTO'], 'Inventario 2 veces');
  assert.match(f['17_QUE_REVISAR'], /cierre de caja/);
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 0);
});

test('pedidos duplicados cobrados dos veces: críticos, con el pedido de cada factura', () => {
  const m = pedidosDuplicados();
  m.efectos = { '203005011': { Cob: '1' }, '203005012': { Cob: '1' } };
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['02_ALERTA'], 'D1');
  assert.equal(f['01_NIVEL'], 'CRÍTICO');
  assert.equal(f['20_EFECTO'], 'Cobrado 2 veces');
  assert.deepEqual(efectoDe(res, f).filas.map((x) => x[0]), ['Factura 203005011 (pedido 9001)', 'Factura 203005012 (pedido 9002)']);
});

test('pedido duplicado con una factura anulada: corregido, sin etiqueta', () => {
  const res = reporte(pedidosDuplicados('Anulada'));
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'CORREGIDO');
  assert.equal(f['20_EFECTO'], '');
  assert.equal(efectoDe(res, f).filas[1][0], 'Factura 203005012 (pedido 9002) · anulada');
});

test('transacción duplicada que no llegó al kardex: sin efecto, se anula', () => {
  const m = transaccionesDuplicadas(false);
  m.efectos = { '22': { Inv: '0', Estado: 'Abierta' } };
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['02_ALERTA'], 'D4');
  assert.equal(f['01_NIVEL'], 'SIN EFECTO');
  assert.match(f['17_QUE_REVISAR'], /^Anular la transacción 701/);
  assert.match(efectoDe(res, f).nota, /no llegó al kardex \(está «Abierta»\)/);
  assert.deepEqual(efectoDe(res, f).cols, ['Inventario']);
});

test('transacción duplicada que llegó dos veces al kardex: se queda con su monto y no suma dinero', () => {
  const res = reporte(transaccionesDuplicadas(false));
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'CRÍTICO');
  assert.equal(f['20_EFECTO'], 'Inventario 2 veces');
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 0);
});

test('si no se puede leer lo que hizo cada documento, los niveles son los de siempre y se avisa', () => {
  const m = conMonto(facturasDuplicadas(), 4850);
  m.efectos = { '203005001': { Cob: '1' }, '203005002': { Cob: '1' } };
  m.efectosError = true;
  const res = reporte(m);
  const f = res.data[0];
  assert.equal(f['01_NIVEL'], 'OBSERVACIÓN', 'sin el efecto no se sabe que se cobró dos veces');
  assert.equal(f['20_EFECTO'], '');
  assert.deepEqual(res.efectos, {});
  assert.equal(res.kpis['Cobrado o cargado de más RD$'], 4850, 'como antes: todo duplicado abierto suma');
  assert.equal(res.avisos.length, 1);
  assert.match(res.avisos[0], /No se pudo leer lo que hizo cada documento en D' Plásticos Edison \(el SIC no responde\)/);
});

test('lo que hizo cada documento no lleva dinero y su consulta no lee montos', () => {
  const m = facturasDuplicadas([devolucion('203005002', 12000)]);
  m.efectos = { '203005002': { Inv: '0', Cli: '0', Abierto: '1' } };
  const res = reporte(m);
  const texto = JSON.stringify(res.efectos);
  assert.doesNotMatch(texto, /RD\$|12000|12,000/);
  Object.keys(res.efectos).forEach((k) => Object.keys(res.efectos[k]).forEach((c) => assert.doesNotMatch(c, /MONTO|COSTO|PRECIO|VALOR|NETO|_RD/i)));
  const sql = m.sql.filter((s) => /'Doc' AS e/.test(s));
  assert.equal(sql.length, 1);
  // Ninguna columna de dinero («Nota de Credito» es el tipo de transacción, no una columna).
  assert.doesNotMatch(sql[0].replace(/'Nota de Credito'/g, ''), /\.Neto\b|Monto|Costo|Precio|Debitos?\b|Creditos?\b|--|;/i);
});
