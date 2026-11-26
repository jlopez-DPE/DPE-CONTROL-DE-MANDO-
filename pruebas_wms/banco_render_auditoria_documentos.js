/**
 * Banco del dibujo del reporte «Auditoría de documentos del SIC» en el Monitor (WMS - CLON/JS_Monitor.html).
 *
 * `node --check` solo ve la sintaxis: un nombre que no existe o un `const` usado antes de declararse solo aparecen al
 * ejecutar. Este banco saca el bloque de render del Monitor y lo EJECUTA con un `document` de mentira, por todos sus
 * caminos: la lista corta (cinco datos por caso), los botones de grupo, el filtro de situación (por atender y
 * corregidos: un caso corregido no sale en la lista y tiene su filtro; «Explicados» se quitó), la ayuda, y la ventana de
 * trazabilidad: abrirla, filtrar por documento, cerrarla con la equis, con Escape y tocando fuera; con y sin permiso de
 * moneda, con y sin nombres, sin datos.
 *
 * No lee el SIC: trae sus propios casos. Con --datos <archivo.json> usa además el resultado real que deja
 * banco_auditoria_documentos.js --json (ese archivo lleva nombres: no se comparte).
 *
 *   node pruebas_wms/banco_render_auditoria_documentos.js [--datos salida.json]
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const MONITOR = path.join(__dirname, '..', 'WMS - CLON', 'JS_Monitor.html');
const fuente = fs.readFileSync(MONITOR, 'utf8');
const INICIO = '// --- RENDERIZADO AUDITORÍA DE DOCUMENTOS DEL SIC ---';
const FIN = '// --- RENDERIZADO CONTEOS Y CÓMO SE CERRÓ CADA DIFERENCIA ---';
const a = fuente.indexOf(INICIO), b = fuente.indexOf(FIN);
if (a < 0 || b < a) { console.log('FALLA · no encuentro el bloque de render en JS_Monitor.html'); process.exit(1); }
const bloque = fuente.substring(a, b);

let fallas = 0, comprobaciones = 0;
function comprobar(nombre, ok, detalle) {
  comprobaciones += 1;
  if (!ok) { fallas += 1; console.log('  FALLA · ' + nombre + (detalle ? ' · ' + detalle : '')); }
}

/** Un Monitor de mentira: el contenedor del reporte, el cuerpo de la página (donde cuelga la ventana) y el teclado. */
function monitor(usuario) {
  const nodos = {}, cuerpo = [], oyentes = [];
  const documento = {
    getElementById: (id) => id === 'adoc-ventana' ? (cuerpo.find((e) => e.id === id) || null) : (nodos[id] = nodos[id] || { innerHTML: '', innerText: '' }),
    createElement: () => { const e = { id: '', className: '', innerHTML: '', onclick: null, remove() { const i = cuerpo.indexOf(e); if (i >= 0) cuerpo.splice(i, 1); } }; return e; },
    body: { appendChild: (e) => { cuerpo.push(e); } },
    addEventListener: (tipo, f) => { oyentes.push([tipo, f]); }
  };
  const ctx = vm.createContext({ console, currentUser: usuario, document: documento });
  vm.runInContext(bloque + '\nthis.__adoc = { render: renderTablaAuditoriaDocumentos, grupo: adocGrupo, situacion: adocSituacion, ayuda: adocAyuda, abrir: adocAbrir, ' +
    'doc: adocDoc, cerrar: adocCerrar, cuando: adocCuando, mas: adocMas, cantidad: adocCantidad, vista: () => adocVista };', ctx, { filename: 'bloque-adoc' });
  return {
    api: ctx.__adoc,
    html: () => nodos['reporte-result-container'].innerHTML,
    ventana: () => { const v = cuerpo.find((e) => e.id === 'adoc-ventana'); return v ? v.innerHTML : null; },
    caja: () => cuerpo.find((e) => e.id === 'adoc-ventana') || null,
    ventanas: () => cuerpo.length,
    tecla: (k) => oyentes.filter((o) => o[0] === 'keydown').forEach((o) => o[1]({ key: k })),
    oyentes: () => oyentes.length
  };
}

const TRAZA = {
  D1: [
    { t: 'ok', titulo: 'Pedido 10015851 creado', ts: '2026-07-27 10:12:00', nota: '', detalle: 'Usuario: u12', doc: '10015851' },
    { t: 'det', titulo: 'Pedido 10015852, idéntico', ts: '2026-07-27 10:15:00', nota: '', detalle: 'Mismo cliente, mismos productos y cantidades. Usuario: u12', doc: '10015852' },
    { t: 'ok', titulo: 'Factura 202030014016 del pedido 10015851', ts: '2026-07-27 11:02:00', nota: '', detalle: 'Dueño: uO7', doc: '10015851' },
    { t: 'ok', titulo: 'Factura 202030014030 del pedido 10015852', ts: '2026-07-27 15:20:00', nota: '', detalle: 'Dueño: uO7', doc: '10015852' },
    { t: 'mal', titulo: 'Sin corregir hasta hoy', ts: '', nota: '', detalle: 'No hay devolución ni nota de crédito', doc: '' }],
  R2: [
    { t: 'ok', titulo: 'Pedido 10019940 creado', ts: '2026-11-03 08:51:00', nota: '', detalle: 'Usuario: u12', doc: '10019940' },
    { t: 'anu', titulo: 'Pedido 10019940 cancelado', ts: '2026-11-03 09:20:00', nota: 'último cambio', detalle: 'El SIC no guarda quién lo canceló', doc: '10019940' },
    { t: 'ok', titulo: 'Pedido 10019947 creado', ts: '2026-11-03 09:24:00', nota: '', detalle: 'Dueño: u12 · sin rastro de creación', doc: '10019947' },
    { t: 'det', titulo: 'No es igual al cancelado', ts: '', nota: '', detalle: '0 quitados, 0 nuevos, 2 con otra cantidad', doc: '', CAMBIO_RD: -1250.5 }],
  A3: [
    { t: 'ok', titulo: 'Factura creada', ts: '2026-08-02 00:00:00', nota: '', detalle: 'Usuario: u12 · tenía abierto «Facturación <b>punto</b> de venta»', doc: '' },
    { t: 'mal', titulo: 'Ya no existe', ts: '', nota: '', detalle: 'Su número iría entre la 14030 y la 14032', doc: '' },
    { t: 'nada', titulo: 'Quién la borró y qué traía', ts: '', nota: '', detalle: 'El SIC no lo guarda', doc: '' }]
};
function fila(nivel, alerta, n, extra) {
  return Object.assign({
    '01_NIVEL': nivel, '02_ALERTA': alerta, '03_QUE_PASO': 'Caso ' + alerta, '04_FECHA': '2026-07-27', '05_EMPRESA': 'DPE', '06_SUCURSAL': '203',
    '07_CON_QUIEN': 'CLIENTE DE PRUEBA <script>alert(1)</script>', '08_DOCUMENTOS': '10015851 · 10015852', '09_MONTO_RD': 551308.4, '10_SEPARACION': '3 min',
    '11_USUARIOS': 'u12 · uO7', '12_ESTADO': 'PROBABLE SIN CORREGIR', '13_LECTURA': 'Creados con 3 min de diferencia.', '14_CONTENIDO': '10 renglones: 5 × BANDEJA "A" & B',
    '15_DETALLE': 'Pedido 10015851 (suc. 203) · creado 27/07 10:15 por u12 · Facturado\nPedido 10015852 (suc. 203) · fecha 27/07 10:18 · dueño uO7 · Facturado', '16_CAMBIO_RD': '',
    '17_QUE_REVISAR': 'Confirmar con ventas si el cliente pidió dos veces.', '18_CASO': alerta + '-DPE-' + n, '19_AJUSTES': '', '20_EFECTO': ''
  }, extra || {});
}
function casos() {
  const data = [
    fila('CRÍTICO', 'D1', 1), fila('CRÍTICO', 'A3', 2, { '09_MONTO_RD': '', '10_SEPARACION': '', '14_CONTENIDO': '' }), fila('CRÍTICO', 'M1', 3),
    fila('OBSERVACIÓN', 'D3', 4), fila('OBSERVACIÓN', 'R2', 5, { '16_CAMBIO_RD': -1250.5, '05_EMPRESA': 'OPT' }), fila('OBSERVACIÓN', 'A1', 6), fila('OBSERVACIÓN', 'R4', 7),
    fila('CORREGIDO', 'D3', 13, { '03_QUE_PASO': 'Factura duplicada que ya se corrigió', '12_ESTADO': 'CORREGIDO', '17_QUE_REVISAR': 'Nada: ya se corrigió.' }),
    fila('CORREGIDO', 'D4', 14, { '03_QUE_PASO': 'Transacción duplicada que ya se reversó', '12_ESTADO': 'YA REVERSADA', '17_QUE_REVISAR': 'Nada: una ya se deshizo.' })
  ];
  const trazas = {};
  data.forEach((f) => { trazas[f['18_CASO']] = JSON.parse(JSON.stringify(TRAZA[f['02_ALERTA']] || TRAZA.D1)); });
  return { data, trazas };
}
const RESUMEN = {
  cancelados: { total: 359, nacieron: 123, despues: 167, sinRastro: 69, conDespacho: 50 }, fuera: { decimales: 4, pedidosGemelosSinDobleFactura: 151, coincidenciaDeSuma: 0, explicados: 125, menores: 5 },
  umbrales: { minimo: 200, critico: 10000 }
};
const PERSONAS = { u12: 'MPEREZ', uO7: 'CAJA02' };
const filasDe = (html) => (html.match(/onclick="adocAbrir\(/g) || []).length;
// La ventana tiene dos líneas de tiempo: la del caso y, debajo, la de los ajustes de inventario de sus productos.
const TITULO_AJUSTES = 'Ajustes de inventario de estos productos';
const circulos = (html) => (html.match(/rounded-full flex items-center justify-center/g) || []).length;
const parteCaso = (html) => { const k = html.indexOf(TITULO_AJUSTES); return k < 0 ? html : html.substring(0, k); };
const parteAjustes = (html) => { const k = html.indexOf(TITULO_AJUSTES); return k < 0 ? '' : html.substring(k); };
const pasosDe = (html) => circulos(parteCaso(html));
const ajustesDe = (html) => circulos(parteAjustes(html));
const limpio = (html) => !/undefined|NaN|\[object|<script>|<b>punto/.test(html);

// ── 1. La lista: cinco datos por caso ───────────────────────────────────────
let m = monitor({ id: '5', rol: 'GERENCIA', verMoneda: true });
let c = casos();
m.api.render(c.data, { resumen: RESUMEN, trazas: c.trazas, personas: PERSONAS, nota: 'Cada fila es un caso.', avisos: ['Aviso de prueba.'] });
let h = m.html();
comprobar('por defecto se ven críticos y por revisar', filasDe(h) === 7, filasDe(h) + ' filas');
comprobar('el HTML sale limpio y escapado', limpio(h) && h.indexOf('&lt;script&gt;') > 0);
comprobar('la fila lleva qué pasó, con quién, monto y fecha', /Caso D1/.test(h) && /CLIENTE DE PRUEBA/.test(h) && /RD\$ 551,308/.test(h) && /27\/07\/2026/.test(h));
comprobar('la lista no lleva usuarios, documentos, códigos ni lecturas', !/u12|MPEREZ|10015851|Creados con 3 min|BANDEJA|PROBABLE SIN CORREGIR|3 min/.test(h));
comprobar('la lista no tiene encabezado de columnas', !/<thead/.test(h));
comprobar('la ayuda y los cancelados no se ven hasta pedirlos', !/Pedidos cancelados/.test(h) && !/Cada fila es un caso/.test(h) && /¿Cómo se lee\?/.test(h));
comprobar('sale el aviso', /Aviso de prueba/.test(h));
comprobar('los de Optimar lo dicen', /· Optimar/.test(h));
comprobar('no hay ventana abierta al empezar', m.ventana() === null);
comprobar('el nombre se escribe en la fila para el Excel, con su clave', c.data[0]['11_USUARIOS'] === 'MPEREZ (u12) · CAJA02 (uO7)' && /por MPEREZ \(u12\)/.test(c.data[0]['15_DETALLE']));
comprobar('las columnas del Excel son las 20', Object.keys(c.data[0]).length === 20 && Object.keys(c.data[0]).every((k) => /^\d\d_[A-Z_]+$/.test(k)));
comprobar('sin ajustes, ninguna fila lleva las flechas', !/fa-arrows-up-down/.test(h));
comprobar('sin efectos, ninguna fila lleva etiqueta de efecto', !/veces|Sin efecto/.test(h));
m.api.render(c.data, { resumen: RESUMEN, trazas: c.trazas, personas: PERSONAS });
comprobar('volver a dibujar no repite el nombre', c.data[0]['11_USUARIOS'] === 'MPEREZ (u12) · CAJA02 (uO7)');
comprobar('el teclado se escucha una sola vez', m.oyentes() === 1, m.oyentes() + ' oyentes');

// Los grupos
[['D', 2], ['A', 2], ['R', 2], ['M', 1], ['', 7]].forEach(([g, n]) => {
  m.api.grupo(g); h = m.html();
  comprobar('grupo «' + (g || 'todos') + '»: ' + n + ' filas', filasDe(h) === n && limpio(h), filasDe(h) + ' filas');
});
m.api.grupo('M'); m.api.grupo('M');
comprobar('tocar el mismo grupo no lo apaga: se vuelve con «Todos»', filasDe(m.html()) === 1);
m.api.grupo('');
// El filtro de situación: un caso corregido no sale en la lista y tiene su filtro
h = m.html();
comprobar('un caso corregido no sale en la lista por defecto', !/ya se corrigió|ya se reversó/.test(h));
comprobar('si hay corregidos, hay un filtro para verlos, con su cuenta', /adocSituacion\('corregidos'\)/.test(h) && /Corregidos · 2/.test(h) && /Por atender · 7/.test(h));
m.api.situacion('corregidos'); h = m.html();
comprobar('el filtro «Corregidos» enseña los corregidos y solo esos', filasDe(h) === 2 && /Factura duplicada que ya se corrigió/.test(h) && /Transacción duplicada que ya se reversó/.test(h) &&
  !/Caso D1/.test(h) && /bg-emerald-400/.test(h) && limpio(h), filasDe(h) + ' filas');
comprobar('dentro del filtro, los grupos cuentan lo suyo', /Duplicados · 2/.test(h) && /Rehechos · 0/.test(h));
m.api.abrir(7);
const wCorregido = m.ventana();
comprobar('la ventana de un corregido lo dice y no pide revisar nada', /Corregido</.test(wCorregido) && /Nada: ya se corrigió/.test(wCorregido) && limpio(wCorregido));
m.api.cerrar();
m.api.grupo('D'); m.api.situacion('abiertos'); h = m.html();
comprobar('el filtro «Explicados» ya no existe: solo «Por atender» y «Corregidos»', !/Explicados|explicados/.test(h) && (h.match(/adocSituacion\(/g) || []).length === 2);
comprobar('cambiar de filtro vuelve el grupo a «Todos»', m.api.vista().grupo === '');
comprobar('volver a «Por atender» devuelve las 7', filasDe(m.html()) === 7 && !/ya se corrigió/.test(m.html()));
// Sin corregidos no hay filtro de corregidos; con todo por atender, no hay filtro ninguno
{
  const soloAbiertos = casos();
  soloAbiertos.data = soloAbiertos.data.filter((f) => /CRÍTICO|OBSERVACIÓN/.test(f['01_NIVEL']));
  m.api.render(soloAbiertos.data, { resumen: RESUMEN, trazas: soloAbiertos.trazas });
  comprobar('con todo por atender no aparece ningún filtro de situación', !/adocSituacion/.test(m.html()) && filasDe(m.html()) === 7);
  const sinCorregidos = casos();
  sinCorregidos.data = sinCorregidos.data.filter((f) => f['01_NIVEL'] !== 'CORREGIDO');
  m.api.render(sinCorregidos.data, { resumen: RESUMEN, trazas: sinCorregidos.trazas });
  comprobar('sin corregidos no hay filtro ninguno', !/adocSituacion/.test(m.html()) && filasDe(m.html()) === 7);
  const conUno = casos();
  conUno.data = conUno.data.filter((f) => /CRÍTICO|CORREGIDO/.test(f['01_NIVEL']));
  m.api.render(conUno.data, { resumen: RESUMEN, trazas: conUno.trazas });
  m.api.situacion('corregidos');
  comprobar('con corregidos: los dos filtros, y nada más', /Corregidos · 2/.test(m.html()) && !/Explicados · /.test(m.html()) && filasDe(m.html()) === 2);
  // El caso que estaba y se corrige: sale de «Por atender» y pasa a «Corregidos».
  const antes = casos();
  antes.data = antes.data.filter((f) => /CRÍTICO|OBSERVACIÓN/.test(f['01_NIVEL']));
  m.api.render(antes.data, { trazas: antes.trazas });
  const estaba = /Caso D3/.test(m.html());
  const despues = casos();
  despues.data = despues.data.filter((f) => /CRÍTICO|OBSERVACIÓN/.test(f['01_NIVEL']));
  const elD3 = despues.data.find((f) => f['02_ALERTA'] === 'D3');
  elD3['01_NIVEL'] = 'CORREGIDO'; elD3['12_ESTADO'] = 'CORREGIDO';
  m.api.render(despues.data, { trazas: despues.trazas });
  const yaNo = !/Caso D3/.test(m.html()) && /Corregidos · 1/.test(m.html()) && filasDe(m.html()) === 6;
  m.api.situacion('corregidos');
  comprobar('un caso que estaba y se corrige: deja la lista y pasa a su filtro', estaba && yaNo && /Caso D3/.test(m.html()) && filasDe(m.html()) === 1);
  // Si el filtro elegido se queda sin casos, la lista vuelve a lo que hay que atender.
  m.api.render(antes.data, { trazas: antes.trazas });
  m.api.vista().situacion = 'corregidos';
  m.api.grupo('');
  comprobar('un filtro que se queda vacío vuelve a «Por atender»', m.api.vista().situacion === 'abiertos' && filasDe(m.html()) === 7);
  m.api.render(c.data, { resumen: RESUMEN, trazas: c.trazas, personas: PERSONAS, nota: 'Cada fila es un caso.' });
}
// La ayuda
m.api.render(c.data, { resumen: RESUMEN, trazas: c.trazas, personas: PERSONAS, nota: 'Cada fila es un caso.' });
m.api.ayuda(); h = m.html();
comprobar('la ayuda, abierta', /Cada fila es un caso/.test(h) && /Pedidos cancelados en el período: 359/.test(h) && /50 ya tenían orden de despacho/.test(h) &&
  /151 pedidos repetidos/.test(h) && /4 pares de ajustes por decimales/.test(h) && /desde RD\$ 10,000/.test(h) && limpio(h));
comprobar('la ayuda dice cuántos quedaron fuera por no ser un problema o por poco monto', /125 que no eran un problema/.test(h) && /5 de menos de RD\$ 200/.test(h));
m.api.ayuda();
comprobar('la ayuda se cierra', !/Pedidos cancelados/.test(m.html()));

// ── 2. La ventana de trazabilidad ───────────────────────────────────────────
m.api.abrir(0); let w = m.ventana();
comprobar('tocar un caso abre su ventana', w !== null && m.ventanas() === 1 && limpio(w));
comprobar('la ventana dice qué pasó, con quién y cuánto', /Caso D1/.test(w) && /CLIENTE DE PRUEBA/.test(w) && /RD\$ 551,308/.test(w) && /Crítico/.test(w) && /suc\. 203/.test(w));
comprobar('trae sus cinco pasos, en orden', pasosDe(w) === 5 && w.indexOf('Pedido 10015851 creado') < w.indexOf('Pedido 10015852, idéntico') && w.indexOf('idéntico') < w.indexOf('Sin corregir hasta hoy'), pasosDe(w) + ' pasos');
comprobar('la hora se lee en 12 horas', /27\/07\/2026 · 10:12 a\. m\./.test(w) && /27\/07\/2026 · 3:20 p\. m\./.test(w));
comprobar('quien ve moneda ve el nombre del usuario', /Usuario: MPEREZ/.test(w) && /Dueño: CAJA02/.test(w) && !/u12/.test(w));
comprobar('dice lo que corresponde y trae la leyenda', /Lo que corresponde:/.test(w) && /Confirmar con ventas/.test(w) && /Lo anotó el SIC/.test(w) && /Lo dedujo el reporte/.test(w) && /El SIC no lo guarda/.test(w));
comprobar('ofrece ver un documento', /Ver un documento/.test(w) && /adocDoc\('10015851'\)/.test(w) && /adocDoc\('10015852'\)/.test(w));
comprobar('sin productos, la ventana no lleva línea de ajustes ni su leyenda', !/Ajustes de inventario/.test(w) && !/Ajuste de inventario/.test(w) && !/Productos del documento/.test(w));
m.api.doc('10015852'); w = m.ventana();
comprobar('un documento: solo sus pasos y su número arriba', /Documento Nº 10015852/.test(w) && pasosDe(w) === 2 && !/Pedido 10015851 creado/.test(w) && !/Lo que corresponde/.test(w) && m.ventanas() === 1, pasosDe(w) + ' pasos');
m.api.doc('10015852'); w = m.ventana();
comprobar('tocarlo otra vez vuelve al caso completo', /Caso D1/.test(w) && pasosDe(w) === 5 && /Lo que corresponde/.test(w));
m.api.abrir(4); w = m.ventana();
comprobar('abrir otro caso cambia la ventana, no la duplica', m.ventanas() === 1 && /Caso R2/.test(w) && /Optimar/.test(w) && /Por revisar/.test(w));
comprobar('el rehecho dice cuánto cambió', /Vale RD\$ 1,251 menos|Vale RD\$ 1,250 menos/.test(w));
comprobar('la cancelación dice de dónde sale su hora', /9:20 a\. m\. \(último cambio\)/.test(w) && /El SIC no guarda quién lo canceló/.test(w));
m.api.abrir(1); w = m.ventana();
comprobar('el borrado: paso punteado, sin monto y sin fichas de documento', /fa-eye-slash/.test(w) && /border-dashed/.test(w) && !/RD\$/.test(w) && !/Ver un documento/.test(w) && pasosDe(w) === 3);
comprobar('una fecha sin hora sale sin hora', /02\/08\/2026</.test(w) && !/12:00 a\. m\./.test(w));
comprobar('el texto de un paso va escapado', /&lt;b&gt;punto/.test(w) && limpio(w));
// Cerrar: la equis, Escape, tocar fuera
m.api.cerrar();
comprobar('la equis cierra', m.ventana() === null && m.api.vista().caso === null);
m.api.abrir(0); m.tecla('a');
comprobar('otra tecla no cierra', m.ventana() !== null);
m.tecla('Escape');
comprobar('Escape cierra', m.ventana() === null);
m.tecla('Escape');
comprobar('Escape sin ventana no rompe', m.ventana() === null);
m.api.abrir(0); m.caja().onclick({ target: {} });
comprobar('tocar dentro no cierra', m.ventana() !== null);
m.caja().onclick({ target: m.caja() });
comprobar('tocar fuera cierra', m.ventana() === null);
m.api.abrir(0);
m.api.render(c.data, { resumen: RESUMEN, trazas: c.trazas });
comprobar('generar otro reporte cierra la ventana que quedó abierta', m.ventana() === null);
let abiertas = 0;
c.data.forEach((_, i) => { m.api.abrir(i); const x = m.ventana(); if (x && limpio(x) && pasosDe(x) >= 3 && m.ventanas() === 1) abiertas += 1; });
comprobar('cada caso abre su ventana', abiertas === c.data.length, abiertas + ' de ' + c.data.length);
m.api.cerrar();
m.api.abrir(99);
comprobar('un caso que no existe no abre nada', m.ventana() === null);

// ── 2b. Los productos de cada documento y los ajustes de inventario de esos productos ──
{
  const ARTICULOS = {
    ART1: ['VASO 7 OZ <b>TRANSPARENTE</b>', 'cajas'], HIJO2: ['TAPA DOMO (PAQUETE)', 'paquetes', 'ART2'], ART2: ['TAPA DOMO', 'fardo'], ART3: ['SERVILLETA BLANCA', 'unidad'],
    ART4: ['PLATO HONDO', '']
  };
  const iguales = [['ART1', 40], ['HIJO2', 12], ['ART3', 1]];
  const muchos = Array.from({ length: 12 }, (_, k) => ['P' + String(k + 1).padStart(2, '0'), 12 - k]);
  const cx = casos();
  const id = (alerta) => cx.data.find((f) => f['02_ALERTA'] === alerta)['18_CASO'];
  const productos = {};
  productos[id('D1')] = { '10015851': iguales, '10015852': iguales };
  productos[id('R2')] = { '10019940': [['ART3', 5]], '10019947': [['ART4', 2.5], ['ART1', 0.0033]] };
  productos[id('M1')] = { '10015851': muchos };
  const ajustes = {};
  ajustes[id('D1')] = [
    { t: 'up', titulo: 'Ajuste positivo 20300412', ts: '2026-09-02 16:40:00', detalle: 'Usuario: u12 · «sobrante en conteo <i>cíclico</i>»', lineas: [['ART1', 40, 1]] },
    { t: 'down', titulo: 'Toma física 20300023', ts: '2026-09-15 00:00:00', detalle: 'El SIC no guarda quién la hizo', lineas: [['ART2', -3, 0]] }];
  ajustes[id('M1')] = Array.from({ length: 7 }, (_, k) => ({
    t: k % 2 ? 'down' : 'mix', titulo: 'Ajuste negativo 2030050' + k, ts: '2026-08-0' + (k + 1) + ' 09:00:00', detalle: 'Usuario: uO7 · sin observación',
    lineas: k === 0 ? muchos.slice(0, 5).map((p, j) => [p[0], j % 2 ? -1 : 1, 0]) : [['P01', -1, 0]]
  }));
  const res = { resumen: RESUMEN, trazas: cx.trazas, personas: PERSONAS, productos, ajustes, articulos: ARTICULOS };
  const mp = monitor({ id: '5', rol: 'GERENCIA', verMoneda: true });
  mp.api.render(cx.data, res);
  let hp = mp.html();
  comprobar('la lista marca con flechas solo los casos con ajustes', (hp.match(/fa-arrows-up-down/g) || []).length === 2 && /Caso D1 <i class="fa-solid fa-arrows-up-down/.test(hp) && limpio(hp));
  comprobar('la marca de la lista dice qué es', /Sus productos tuvieron ajustes de inventario después/.test(hp));

  // El caso entero
  mp.api.abrir(cx.data.findIndex((f) => f['02_ALERTA'] === 'D1'));
  let wp = mp.ventana();
  comprobar('la ventana trae la segunda línea, debajo de la del caso', wp.indexOf(TITULO_AJUSTES) > wp.indexOf('Sin corregir hasta hoy') && wp.indexOf(TITULO_AJUSTES) < wp.indexOf('Lo que corresponde:') && limpio(wp));
  comprobar('la línea del caso no cambia: sus cinco pasos', pasosDe(wp) === 5, pasosDe(wp) + ' pasos');
  comprobar('los ajustes del caso: dos, en orden, y cuántos son', ajustesDe(wp) === 2 && wp.indexOf('Ajuste positivo 20300412') < wp.indexOf('Toma física 20300023') && /2 ajustes · desde el 27\/07\/2026/.test(wp), ajustesDe(wp) + ' ajustes');
  comprobar('cada ajuste dice producto, cantidad con signo y unidad', /VASO 7 OZ &lt;b&gt;TRANSPARENTE&lt;\/b&gt;: <span class="font-semibold">\+40 cajas<\/span>/.test(wp) && /TAPA DOMO: <span class="font-semibold">−3 fardos<\/span>/.test(wp));
  comprobar('el que es por la misma cantidad lo dice, y solo ese', (wp.match(/Misma cantidad/g) || []).length === 1 && wp.indexOf('Misma cantidad') < wp.indexOf('Toma física 20300023'));
  comprobar('el ajuste dice quién, con su nombre, y la observación escapada', /Usuario: MPEREZ · «sobrante en conteo &lt;i&gt;cíclico&lt;\/i&gt;»/.test(wp) && !/Usuario: u12 · «/.test(wp));
  comprobar('de la toma física dice que el SIC no guarda quién la hizo, y sale sin hora', /El SIC no guarda quién la hizo/.test(wp) && />15\/09\/2026</.test(wp));
  comprobar('los ajustes van con su icono: entró y salió', /fa-arrow-up"/.test(parteAjustes(wp)) && /fa-arrow-down"/.test(parteAjustes(wp)) && /bg-violet-100/.test(parteAjustes(wp)));
  comprobar('la leyenda explica el icono del ajuste', /Ajuste de inventario</.test(wp));
  comprobar('el caso entero no lista productos: eso es del documento', !/Productos del documento/.test(wp));
  comprobar('las líneas nuevas no llevan montos', !/RD\$/.test(parteAjustes(wp).split('Lo que corresponde:')[0]));

  // Un documento: sus pasos, sus productos y los ajustes de esos productos
  mp.api.doc('10015852'); wp = mp.ventana();
  comprobar('un documento: sus pasos y sus productos con la cantidad', /Documento Nº 10015852/.test(wp) && pasosDe(wp) === 2 && /Productos del documento<\/span><span>3</.test(wp) &&
    />40 cajas</.test(wp) && />12 paquetes</.test(wp) && />1 unidad</.test(wp) && limpio(wp), pasosDe(wp) + ' pasos');
  comprobar('los productos van antes de los ajustes y después de los pasos', wp.indexOf('Factura 202030014030') < wp.indexOf('Productos del documento') && wp.indexOf('Productos del documento') < wp.indexOf(TITULO_AJUSTES));
  comprobar('el producto ajustado lleva su flecha: el que entró, hacia arriba', /TRANSPARENTE&lt;\/b&gt; <i class="fa-solid fa-arrow-up text-violet-500/.test(wp));
  comprobar('el código hijo se junta con el ajuste de su padre: flecha hacia abajo', /TAPA DOMO \(PAQUETE\) <i class="fa-solid fa-arrow-down text-violet-500/.test(wp));
  comprobar('el que no se ajustó no lleva flecha', /SERVILLETA BLANCA<\/span>/.test(wp));
  comprobar('el documento trae los ajustes de sus productos', ajustesDe(wp) === 2 && /\+40 cajas/.test(wp) && /−3 fardos/.test(wp));
  mp.api.doc('10015852'); wp = mp.ventana();
  comprobar('volver al caso quita la lista de productos', !/Productos del documento/.test(wp) && pasosDe(wp) === 5 && ajustesDe(wp) === 2);

  // Un documento cuyos productos no se ajustaron, en un caso que sí tiene ajustes de otros
  const cy = casos();
  const idD1 = cy.data[0]['18_CASO'];
  const pr2 = {}; pr2[idD1] = { '10015851': iguales, '10015852': [['ART3', 6]] };
  const aj2 = {}; aj2[idD1] = ajustes[id('D1')];
  mp.api.render(cy.data, { trazas: cy.trazas, productos: pr2, ajustes: aj2, articulos: ARTICULOS });
  mp.api.abrir(0); mp.api.doc('10015852'); wp = mp.ventana();
  comprobar('un documento sin ajustes de sus productos lo dice', /Sin ajustes de estos productos/.test(wp) && /Desde el 27\/07\/2026 hasta hoy/.test(wp) && ajustesDe(wp) === 1 && /border-dashed/.test(parteAjustes(wp)) &&
    !/Ajuste positivo/.test(wp) && />6 unidades</.test(wp));
  mp.api.doc('10015851'); wp = mp.ventana();
  comprobar('y el otro documento del mismo caso sí los trae', ajustesDe(wp) === 2 && /Ajuste positivo 20300412/.test(wp));

  // Con productos y sin ajustes; sin productos
  mp.api.render(cx.data, res);
  mp.api.abrir(cx.data.findIndex((f) => f['02_ALERTA'] === 'R2')); wp = mp.ventana();
  comprobar('un caso con productos y sin ajustes lo dice en un renglón', /Sin ajustes de estos productos/.test(wp) && /Desde el 03\/11\/2026 hasta hoy/.test(wp) && ajustesDe(wp) === 1 && /desde el 03\/11\/2026/.test(wp) && limpio(wp));
  mp.api.doc('10019947'); wp = mp.ventana();
  comprobar('cantidades con decimales y sin unidad en el catálogo', />2\.5 unidades</.test(wp) && />0\.0033 cajas</.test(wp));
  mp.api.abrir(cx.data.findIndex((f) => f['02_ALERTA'] === 'A3')); wp = mp.ventana();
  comprobar('un caso sin productos (un documento borrado) no lleva línea de ajustes', !/Ajustes de inventario/.test(wp) && !/Sin ajustes/.test(wp) && pasosDe(wp) === 3);
  mp.api.abrir(cx.data.findIndex((f) => f['02_ALERTA'] === 'D3')); wp = mp.ventana();
  comprobar('un caso que llegó sin sus productos tampoco la lleva, y no rompe', !/Ajustes de inventario/.test(wp) && limpio(wp));

  // Listas largas: se recortan y se abren enteras
  mp.api.abrir(cx.data.findIndex((f) => f['02_ALERTA'] === 'M1')); wp = mp.ventana();
  comprobar('más de cinco ajustes: salen cinco y se ofrece verlos todos', ajustesDe(wp) === 5 && /Ver los 7 ajustes completos/.test(wp) && /7 ajustes · desde el/.test(wp), ajustesDe(wp) + ' ajustes');
  comprobar('un ajuste con muchos productos enseña tres y dice cuántos más', /… y 2 productos más/.test(wp) && /fa-arrows-up-down"/.test(parteAjustes(wp)));
  mp.api.mas('aj'); wp = mp.ventana();
  comprobar('«Ver los ajustes completos» los enseña todos, con todos sus productos', ajustesDe(wp) === 7 && !/Ver los 7 ajustes/.test(wp) && !/productos más/.test(wp) && mp.ventanas() === 1, ajustesDe(wp) + ' ajustes');
  mp.api.doc('10015851'); wp = mp.ventana();
  comprobar('más de ocho productos: salen ocho y se ofrece verlos todos', (wp.match(/border-b border-slate-100/g) || []).length === 8 && /Ver los 12 productos/.test(wp) && /Productos del documento<\/span><span>12</.test(wp));
  comprobar('cambiar de documento vuelve a recortar los ajustes', ajustesDe(wp) === 5);
  mp.api.mas('prod'); wp = mp.ventana();
  comprobar('«Ver los productos» los enseña todos', (wp.match(/border-b border-slate-100/g) || []).length === 12 && !/Ver los 12 productos/.test(wp) && limpio(wp));
  mp.api.cerrar();
  comprobar('cerrar deja las listas recortadas para la próxima', mp.api.vista().mas.prod === false && mp.api.vista().mas.aj === false);

  // Un caso con un solo documento también ofrece verlo
  const cz = casos();
  cz.trazas[cz.data[0]['18_CASO']] = [{ t: 'ok', titulo: 'Recepción 5521 creada', ts: '2026-07-01 08:00:00', nota: '', detalle: 'Usuario: u12', doc: '5521' },
    { t: 'nada', titulo: 'Qué cambió', ts: '', nota: '', detalle: 'El SIC no guarda lo que traía antes', doc: '' }];
  const pz = {}; pz[cz.data[0]['18_CASO']] = { '5521': [['ART2', 1]] };
  mp.api.render(cz.data, { trazas: cz.trazas, productos: pz, articulos: ARTICULOS });
  mp.api.abrir(0); wp = mp.ventana();
  comprobar('un caso de un solo documento ofrece verlo', /Ver un documento/.test(wp) && /adocDoc\('5521'\)/.test(wp));
  mp.api.doc('5521'); wp = mp.ventana();
  comprobar('y enseña lo que trae, en singular si es uno', />1 fardo</.test(wp) && /Productos del documento<\/span><span>1</.test(wp) && /Sin ajustes de estos productos/.test(wp));
  mp.api.cerrar();

  // Quien no ve moneda: las claves de usuario, sin nombres; lo demás igual
  const ms = monitor({ id: '9', rol: 'ALMACEN', verMoneda: false });
  ms.api.render(cx.data, { trazas: cx.trazas, productos, ajustes, articulos: ARTICULOS });
  ms.api.abrir(cx.data.findIndex((f) => f['02_ALERTA'] === 'D1')); wp = ms.ventana();
  comprobar('sin nombres: el ajuste dice u12', /Usuario: u12 · «/.test(wp) && !/MPEREZ/.test(wp) && ajustesDe(wp) === 2);

  // Las cantidades
  const q = mp.api.cantidad;
  comprobar('las cantidades: plural, singular, con signo, decimales, sin unidad',
    q(5, 'fardo') === '5 fardos' && q(1, 'cajas') === '1 caja' && q(1, 'fardo') === '1 fardo' && q(2, 'cajas') === '2 cajas' && q(-3, 'unidad', true) === '−3 unidades' &&
    q(40, 'paquetes', true) === '+40 paquetes' && q(1234.5, 'unidad') === '1,234.5 unidades' && q(2, '') === '2 unidades' && q(1, '') === '1 unidad' && q(3, 'blister') === '3 blísters' &&
    q(2, 'rollo') === '2 rollos' && q(2, 'galon') === '2 galones' && q(0.0033, 'cajas') === '0.0033 cajas' && q('x', 'caja') === '0 cajas',
    [q(5, 'fardo'), q(1, 'cajas'), q(-3, 'unidad', true), q(1234.5, 'unidad'), q(2, ''), q(0.0033, 'cajas'), q('x', 'caja')].join(' | '));
}

// ── 2c. Lo que hizo cada documento: el nivel gris, la etiqueta y la tabla de la ventana ──
{
  const cx = casos();
  const iD1 = cx.data.findIndex((f) => f['02_ALERTA'] === 'D1');
  const iD3 = cx.data.findIndex((f) => f['02_ALERTA'] === 'D3' && f['01_NIVEL'] === 'OBSERVACIÓN');
  const iCorr = cx.data.findIndex((f) => f['02_ALERTA'] === 'D3' && f['01_NIVEL'] === 'CORREGIDO');
  const d1 = cx.data[iD1], d3 = cx.data[iD3], corr = cx.data[iCorr];
  d1['20_EFECTO'] = 'Cobrado 2 veces';
  d1['17_QUE_REVISAR'] = 'Devolución de la factura 202030014030 (vuelve el inventario y se quita el cargo) y devolverle al cliente lo que pagó de más.';
  d3['01_NIVEL'] = 'SIN EFECTO'; d3['20_EFECTO'] = 'Sin efecto: anular';
  d3['17_QUE_REVISAR'] = 'Anular la factura 101010039472. No usar devolución ni nota de crédito.';
  corr['01_NIVEL'] = 'CRÍTICO'; corr['20_EFECTO'] = 'La corrección no corresponde';
  const efectos = {};
  efectos[d1['18_CASO']] = { tipo: 'cobrado', etiqueta: 'Cobrado 2 veces', cols: ['Inventario', 'Cliente', 'Cobro'], doble: [0, 1, 2],
    filas: [['Factura 202030014016 (pedido 10015851)', 1, 1, 1, ''], ['Factura 202030014030 (pedido 10015852)', 1, 1, 1, '']],
    nota: 'Las 2 facturas salieron del inventario, se le cargaron al cliente y todas tienen un cobro aplicado.' };
  efectos[d3['18_CASO']] = { tipo: 'sin', etiqueta: 'Sin efecto: anular', cols: ['Inventario', 'Cliente', 'Cobro'], doble: [],
    filas: [['Factura 101010039472 · a medio guardar', 0, 0, 0, ''], ['Factura 101010039474 (pedido 101010189268)', 1, 1, 0, '']],
    nota: 'La factura 101010039472 se quedó a medio guardar: no movió el inventario ni se le cargó al cliente. Sí gastó su comprobante fiscal y sale en la lista de ventas.' };
  efectos[corr['18_CASO']] = { tipo: 'mala', etiqueta: 'La corrección no corresponde', cols: ['Inventario', 'Cliente', 'Cobro'], doble: [],
    filas: [['Factura 203020041214', 1, 1, 0, ''], ['Factura 203020041210 · a medio guardar', 0, 0, 0, ''], ['Devolución 203020000233 de la 203020041210', 1, 1, null, 'no correspondía']],
    nota: 'La factura 203020041210 no movió el inventario ni se le cargó al cliente, y aun así se le hizo la devolución 203020000233: metió al inventario mercancía <b>que nunca salió</b>.' };
  const me = monitor({ id: '5', rol: 'GERENCIA', verMoneda: true });
  me.api.render(cx.data, { resumen: RESUMEN, trazas: cx.trazas, personas: PERSONAS, efectos });
  let he = me.html();
  comprobar('lo sin efecto se queda en «Por atender»', filasDe(he) === 8 && /Por atender · 8/.test(he) && /Corregidos · 1/.test(he), filasDe(he) + ' filas');
  comprobar('lo sin efecto lleva el punto gris y su título en gris', /bg-slate-300" title="SIN EFECTO"/.test(he) && /text-slate-500">Caso D3 <span[^>]*bg-slate-100 text-slate-500[^>]*>Sin efecto: anular/.test(he));
  comprobar('el cobrado dos veces lleva su etiqueta en rojo', /Caso D1 <span[^>]*bg-red-50 text-red-700[^>]*>Cobrado 2 veces</.test(he) && limpio(he));
  comprobar('la corrección que no corresponde sale en «Por atender», en rojo', /La corrección no corresponde/.test(he));
  me.api.situacion('corregidos'); he = me.html();
  comprobar('y ya no sale entre los corregidos', filasDe(he) === 1 && !/La corrección no corresponde/.test(he));
  me.api.situacion('abiertos');
  me.api.abrir(iD1); let we = me.ventana();
  comprobar('la ventana trae «Lo que hizo cada documento», antes de la línea del caso', we.indexOf('Lo que hizo cada documento') > 0 && we.indexOf('Lo que hizo cada documento') < we.indexOf('Pedido 10015851 creado') && limpio(we));
  comprobar('la tabla: una fila por documento, con lo doble en rojo', (we.match(/<tr class="border-t border-slate-100">/g) || []).length === 2 && (we.match(/>2 veces</g) || []).length === 3 &&
    (we.match(/fa-solid fa-check text-slate-700/g) || []).length === 6);
  comprobar('la ventana lleva el nivel y la etiqueta del efecto', /Crítico</.test(we) && /bg-red-50 text-red-700">Cobrado 2 veces</.test(we));
  comprobar('lo que corresponde sale abajo, con la acción', /Lo que corresponde:<\/span> <span class="text-slate-800">Devolución de la factura 202030014030/.test(we));
  comprobar('la tabla no lleva montos', !/RD\$/.test(we.substring(we.indexOf('Lo que hizo cada documento'), we.indexOf('Pedido 10015851 creado'))));
  me.api.doc('10015852'); we = me.ventana();
  comprobar('con un documento elegido no sale la tabla del caso', !/Lo que hizo cada documento/.test(we) && !/Lo que corresponde/.test(we));
  me.api.abrir(iD3); we = me.ventana();
  comprobar('la ventana de lo sin efecto: gris, sin «veces» y con el aviso de anular', /bg-slate-100 text-slate-500">Sin efecto</.test(we) && !/ veces</.test(we) &&
    /a medio guardar/.test(we) && /Anular la factura 101010039472/.test(we) && (we.match(/text-slate-300">—</g) || []).length === 4);
  me.api.abrir(iCorr); we = me.ventana();
  comprobar('la corrección que no corresponde se marca en su fila', /text-red-700 font-semibold[^>]*>Devolución 203020000233 de la 203020041210 · no correspondía/.test(we));
  comprobar('una devolución no tiene celda de cobro', /<td class="py-1.5 px-2 text-center text-xs"><\/td>/.test(we));
  comprobar('el texto de la nota va escapado', /&lt;b&gt;que nunca salió&lt;\/b&gt;/.test(we) && limpio(we));
  me.api.cerrar();
  // Sin `efectos` (el servidor no los pudo leer): la ventana es la de antes.
  me.api.render(casos().data, { resumen: RESUMEN, trazas: casos().trazas });
  me.api.abrir(0);
  comprobar('sin efectos, la ventana no trae la tabla', !/Lo que hizo cada documento/.test(me.ventana()) && /Lo que corresponde:/.test(me.ventana()));
  me.api.cerrar();
}

// La hora
const cu = m.api.cuando;
comprobar('la hora: mañana, tarde, mediodía, medianoche y media, sin hora, vacía',
  cu('2026-07-27 10:12:00') === '27/07/2026 · 10:12 a. m.' && cu('2026-07-27 15:05:59') === '27/07/2026 · 3:05 p. m.' && cu('2026-07-27 12:30:00') === '27/07/2026 · 12:30 p. m.' &&
  cu('2026-07-27 00:30:00') === '27/07/2026 · 12:30 a. m.' && cu('2026-07-27 00:00:00') === '27/07/2026' && cu('2026-07-27') === '27/07/2026' && cu('') === '' && cu(null) === '',
  [cu('2026-07-27 10:12:00'), cu('2026-07-27 15:05:59'), cu('2026-07-27 12:30:00'), cu('2026-07-27 00:30:00'), cu('2026-07-27 00:00:00')].join(' | '));

// ── 3. Sin permiso de moneda: no llegan montos ni nombres ───────────────────
m = monitor({ id: '9', rol: 'ALMACEN', verMoneda: false });
c = casos();
c.data.forEach((f) => { delete f['09_MONTO_RD']; delete f['16_CAMBIO_RD']; });
Object.keys(c.trazas).forEach((k) => c.trazas[k].forEach((x) => { delete x.CAMBIO_RD; }));
m.api.render(c.data, { resumen: RESUMEN, trazas: c.trazas, nota: 'Nota.' });
h = m.html();
comprobar('sin moneda: candado en vez de monto en la lista', /🔒/.test(h) && !/RD\$ \d/.test(h.replace(/menos de RD\$ [\d,]+|desde RD\$ [\d,]+/gi, '')) && limpio(h));
comprobar('sin nombres: la fila se queda con la clave', c.data[0]['11_USUARIOS'] === 'u12 · uO7');
m.api.abrir(4); w = m.ventana();
comprobar('sin moneda: la ventana tampoco dice montos', /🔒/.test(w) && !/RD\$/.test(w) && !/Vale/.test(w) && limpio(w));
comprobar('sin nombres: la ventana dice u12', /Usuario: u12/.test(w) && !/MPEREZ/.test(w));
m.api.cerrar();

// ── 4. Sin datos, sin usuario, sin resumen, sin trazas ──────────────────────
m = monitor(null);
m.api.render([], { resumen: RESUMEN });
comprobar('sin casos: lo dice', /Sin casos en el período/.test(m.html()) && limpio(m.html()));
m.api.render([], {});
comprobar('sin casos y sin resumen: no rompe', /Sin casos en el período/.test(m.html()) && limpio(m.html()));
m.api.render(null, null);
comprobar('sin nada: no rompe', /Sin casos en el período/.test(m.html()));
c = casos();
m.api.render(c.data, {});
comprobar('con casos y sin resumen ni trazas: la lista sale', filasDe(m.html()) === 7 && limpio(m.html()));
m.api.abrir(0);
comprobar('un caso sin pasos lo dice y no rompe', /Este caso no trae pasos/.test(m.ventana() || '') && limpio(m.ventana()));
m.api.ayuda();
comprobar('la ayuda sin resumen no rompe', limpio(m.html()));
m.api.cerrar();

// ── 5. Este reporte no sale hacia la IA ─────────────────────────────────────
// El digesto genérico no reconoce «CON_QUIEN», «CONTENIDO» ni «DETALLE» como cliente, producto o texto del personal y los
// dejaría pasar. iaSugerenciasReporte lo corta antes de armar nada: aquí se corre el de verdad con todo lo demás trucado
// para que cualquier paso más allá del corte reviente.
{
  const ia = fs.readFileSync(path.join(__dirname, '..', 'WMS - CLON', 'Controller_IA.js'), 'utf8');
  const ini = ia.indexOf('function iaSugerenciasReporte(');
  let n = 0, fin = -1;
  for (let k = ia.indexOf('{', ini); k < ia.length; k++) { if (ia[k] === '{') n++; else if (ia[k] === '}') { n--; if (n === 0) { fin = k + 1; break; } } }
  const pasos = [];
  const pisar = (nombre) => () => { pasos.push(nombre); throw new Error('se pasó del corte: ' + nombre); };
  const cx = vm.createContext({
    _tokenPuedeVerIA_: (t) => t === 'con-permiso', _tokenPuedeVerMoneda_: () => true,
    _iaConfigurada_: pisar('_iaConfigurada_'), _iaActiva_: pisar('_iaActiva_'), _iaDigestoPropio_: pisar('_iaDigestoPropio_'), _iaDigestoReporte_: pisar('_iaDigestoReporte_'),
    _iaVerificarValores_: pisar('_iaVerificarValores_'), UrlFetchApp: { fetch: pisar('UrlFetchApp.fetch') }, console
  });
  vm.runInContext(ia.substring(ini, fin) + '\nthis.__ia = iaSugerenciasReporte;', cx, { filename: 'iaSugerenciasReporte' });
  const r = cx.__ia('con-permiso', 'audit_docs', 'Auditoría de documentos', { 'Críticos': 3 }, casos().data, null);
  comprobar('la IA no recibe este reporte: se corta con su mensaje', r && r.success === false && /no se analiza con IA/.test(r.error || ''), JSON.stringify(r).substring(0, 160));
  comprobar('la IA no recibe este reporte: no se arma ningún digesto ni se llama a nadie', pasos.length === 0, pasos.join(', '));
  const sin = cx.__ia('sin-permiso', 'audit_docs', 't', {}, casos().data, null);
  comprobar('sin permiso de IA sigue saliendo el mensaje de permiso', sin && sin.success === false && /permiso/.test(sin.error || ''));
  const otro = cx.__ia('con-permiso', 'traslados', 't', {}, casos().data, null);
  comprobar('los demás reportes siguen su camino', pasos.indexOf('_iaConfigurada_') >= 0 && otro && otro.success === false);
}

// ── 6. Con los datos de verdad, si se pasan ─────────────────────────────────
const i = process.argv.indexOf('--datos');
if (i > 0) {
  const real = JSON.parse(fs.readFileSync(process.argv[i + 1], 'utf8'));
  m = monitor({ id: '1', rol: 'ADMIN', verMoneda: true });
  m.api.render(real.data, real);
  const porRevisar = real.data.filter((f) => /CRÍTICO|OBSERVACIÓN|SIN EFECTO/.test(f['01_NIVEL'])).length;
  comprobar('datos reales: por defecto, críticos, por revisar y sin efecto', filasDe(m.html()) === porRevisar && limpio(m.html()), filasDe(m.html()) + ' de ' + porRevisar);
  comprobar('datos reales: ningún corregido en la lista por defecto', !/Corregido</.test(m.html()) && m.api.vista().situacion === 'abiertos');
  let entreTodos = 0, limpios = true;
  ['abiertos', 'corregidos'].forEach((sit) => {
    m.api.situacion(sit);
    if (m.api.vista().situacion === sit) { entreTodos += filasDe(m.html()); limpios = limpios && limpio(m.html()); }
  });
  comprobar('datos reales: no llega ningún explicado ni menor', real.data.every((f) => /^(CRÍTICO|OBSERVACIÓN|SIN EFECTO|CORREGIDO)$/.test(f['01_NIVEL'])));
  comprobar('datos reales: entre los dos filtros, una fila por caso', entreTodos === real.data.length && limpios, entreTodos + ' de ' + real.data.length);
  const corregidosReales = real.data.filter((f) => f['01_NIVEL'] === 'CORREGIDO').length;
  m.api.situacion('corregidos');
  comprobar('datos reales: el filtro «Corregidos» trae todos los corregidos', corregidosReales === 0 || filasDe(m.html()) === corregidosReales, filasDe(m.html()) + ' de ' + corregidosReales);
  m.api.situacion('abiertos');
  let ok = 0, conFichas = 0, unDoc = 0, sinClave = 0;
  let conProductos = 0, lineaBien = 0, conAjustes = 0, docsConProductos = 0, docsBien = 0, sinNombre = 0;
  const productos = real.productos || {}, ajustes = real.ajustes || {}, articulos = real.articulos || {};
  real.data.forEach((f, k) => {
    m.api.abrir(k);
    const x = m.ventana();
    const llave = f['18_CASO'];
    const n = (real.trazas[llave] || []).length;
    if (x && limpio(x) && pasosDe(x) === n && n >= 2 && /Lo que corresponde:/.test(x)) ok += 1;
    if (/(Usuario|Dueño): uO?\d+/.test(x || '')) sinClave += 1;
    // La línea de ajustes: la llevan los casos con productos; con ajustes, uno por paso (hasta cinco); sin ellos, lo dice.
    const mios = productos[llave] || {}, aj = ajustes[llave] || [];
    if (Object.keys(mios).length) {
      conProductos += 1;
      if (aj.length) conAjustes += 1;
      const esperados = aj.length ? Math.min(aj.length, 5) : 1;
      if (x && x.indexOf(TITULO_AJUSTES) > 0 && ajustesDe(x) === esperados && (aj.length > 0) === !/Sin ajustes de estos productos/.test(x) && !/RD\$/.test(parteAjustes(x).split('Lo que corresponde:')[0])) lineaBien += 1;
      if (aj.length > 5) { m.api.mas('aj'); if (ajustesDe(m.ventana()) !== aj.length || !limpio(m.ventana())) lineaBien -= 1; }
    } else if (x && x.indexOf(TITULO_AJUSTES) >= 0) lineaBien -= 1;
    const docs = [...new Set((real.trazas[llave] || []).map((p) => p.doc).filter(Boolean))];
    if (docs.length >= 2) {
      conFichas += 1;
      m.api.doc(docs[0]);
      const y = m.ventana();
      if (y && limpio(y) && pasosDe(y) >= 1 && pasosDe(y) < n && y.indexOf('Documento Nº ') > 0) unDoc += 1;
      m.api.doc(docs[0]);
    }
    // Cada documento con productos los enseña todos, con nombre y cantidad.
    docs.forEach((d) => {
      const lista = mios[d];
      if (!lista) return;
      docsConProductos += 1;
      m.api.doc(d);
      if (lista.length > 8) m.api.mas('prod');
      const y = m.ventana();
      const renglones = (y.match(/border-b border-slate-100/g) || []).length;
      if (limpio(y) && y.indexOf('Productos del documento</span><span>' + lista.length + '<') > 0 && renglones === lista.length && y.indexOf(TITULO_AJUSTES) > 0) docsBien += 1;
      lista.forEach((p) => { if (!articulos[p[0]] || !articulos[p[0]][0] || articulos[p[0]][0] === p[0]) sinNombre += 1; });
      m.api.doc(d);
    });
  });
  m.api.cerrar();
  comprobar('datos reales: cada caso abre su ventana con todos sus pasos', ok === real.data.length, ok + ' de ' + real.data.length);
  comprobar('datos reales: ver un solo documento funciona en todos los que lo ofrecen', unDoc === conFichas && conFichas > 0, unDoc + ' de ' + conFichas);
  comprobar('datos reales: ningún usuario quedó sin nombre para quien puede verlo', sinClave === 0, sinClave + ' ventanas');
  comprobar('datos reales: cada caso con productos lleva su línea de ajustes, y los demás no', lineaBien === conProductos && conProductos > 0, lineaBien + ' de ' + conProductos);
  comprobar('datos reales: cada documento enseña todos sus productos', docsBien === docsConProductos && docsConProductos > 0, docsBien + ' de ' + docsConProductos);
  comprobar('datos reales: ningún producto sale con el código en vez del nombre', sinNombre === 0, sinNombre + ' productos');
  m.api.render(real.data, real);
  const conEfecto = real.data.filter((f) => /CRÍTICO|OBSERVACIÓN|SIN EFECTO/.test(f['01_NIVEL']) && f['20_EFECTO']).length;
  comprobar('datos reales: cada caso por atender con efecto lleva su etiqueta en la lista', (m.html().match(/inline-block text-\[11px\] font-semibold px-1\.5/g) || []).length === conEfecto, conEfecto + ' casos');
  let tablas = 0, conTabla = 0;
  real.data.forEach((f, k) => { if (!(real.efectos || {})[f['18_CASO']]) return; conTabla += 1; m.api.abrir(k); const x = m.ventana(); if (/Lo que hizo cada documento/.test(x) && limpio(x)) tablas += 1; });
  m.api.cerrar();
  comprobar('datos reales: cada caso con efecto abre su tabla', tablas === conTabla && conTabla > 0, tablas + ' de ' + conTabla);
  comprobar('datos reales: lo sin efecto está entre lo que hay que atender', real.data.filter((f) => f['01_NIVEL'] === 'SIN EFECTO').length === 0 || (m.api.situacion('abiertos'), /bg-slate-300" title="SIN EFECTO"/.test(m.html())));
  comprobar('datos reales: la lista marca los casos con ajustes', (m.html().match(/fa-arrows-up-down/g) || []).length === real.data.filter((f) => /CRÍTICO|OBSERVACIÓN|SIN EFECTO/.test(f['01_NIVEL']) && ajustes[f['18_CASO']]).length);
  console.log('   con datos reales: ' + real.data.length + ' casos, ' + conFichas + ' con más de un documento, ' + conProductos + ' con productos, ' + conAjustes + ' con ajustes, ' +
    docsConProductos + ' documentos con productos');
}

console.log(fallas ? 'FALLARON ' + fallas + ' de ' + comprobaciones : 'banco_render_auditoria_documentos: ' + comprobaciones + ' comprobaciones, todas bien');
process.exit(fallas ? 1 : 0);
