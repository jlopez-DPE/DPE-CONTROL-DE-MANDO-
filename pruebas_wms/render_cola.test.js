// Armado de pantallas: ejecuta los <script> REALES de JS_Turnos.html y JS_Logistica.html con un DOM de
// mentira. node --check no ve errores de ejecución (un nombre mal escrito, un .map sobre undefined);
// esto sí, porque corre el código con datos parecidos a los del servidor.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const WMS = path.resolve(__dirname, '..', 'WMS - CLON');
const L = require(path.join(WMS, 'Turnos_Logica.js'));
const script = (archivo) => /<script>([\s\S]*)<\/script>/.exec(fs.readFileSync(path.join(WMS, archivo), 'utf8'))[1];

function domFalso() {
  const elementos = new Map();
  const crear = (id) => {
    const clases = new Set();
    const el = {
      id, innerHTML: '', textContent: '', value: '', disabled: false, src: '', dataset: {}, style: {},
      get className() { return [...clases].join(' '); },
      set className(v) { clases.clear(); String(v).split(/\s+/).filter(Boolean).forEach((c) => clases.add(c)); },
      classList: { add: (c) => clases.add(c), remove: (c) => clases.delete(c), contains: (c) => clases.has(c),
                   toggle: (c, si) => { const on = si === undefined ? !clases.has(c) : !!si; on ? clases.add(c) : clases.delete(c); return on; } },
      addEventListener: () => {}, appendChild: () => {}, insertAdjacentElement: () => {},
      closest: () => crear('padre-de-' + id), options: [], selectedIndex: 0,
    };
    return el;
  };
  return {
    elementos,
    document: {
      getElementById: (id) => { if (!elementos.has(id)) elementos.set(id, crear(id)); return elementos.get(id); },
      createElement: (t) => crear('nuevo-' + t),
      querySelectorAll: () => [],
    },
  };
}

function cargar(archivos, respuestas) {
  const dom = domFalso();
  const llamadas = [], avisos = [];
  const ctx = {
    console, document: dom.document, window: {}, setInterval: () => 0, setTimeout: (f) => f(), clearTimeout: () => {},
    MutationObserver: class { observe() {} },
    alert: (m) => avisos.push(String(m)), confirm: () => true, prompt: () => 'motivo de prueba',
    showLoader: () => {}, formatNumber: (n) => String(n), nav: () => {},
    currentUser: { id: '7', token: 'tok7', rol: 'ALMACEN' },
    cacheProveedores: [{ id: '8', nombre: 'PLASTIFAR SA' }, { id: '39', nombre: 'GRUPO FORMOSA' }],
    runGoogleScript: async (fn, ...args) => {
      llamadas.push({ fn, args });
      const r = respuestas[fn];
      if (r instanceof Error) throw r;
      return typeof r === 'function' ? r(...args) : r;
    },
  };
  vm.createContext(ctx);
  for (const a of archivos) vm.runInContext(script(a) + '\n;globalThis.__ok = true;', ctx, { filename: a });
  return { ctx, dom, llamadas, avisos, el: (id) => dom.document.getElementById(id) };
}

// Datos con la forma que devuelve el servidor (Controller_Turnos.js), armados con la lógica real.
const lineas = [
  { orden: '10102374', fecha: '2026-10-01', referencia: 'R-1', articuloId: '001', masterId: '001', factor: 1, descripcion: 'VASO 7', umb: 'CAJA', cantidad: 10, oferta: 2, recCantidad: 0, recOferta: 0 },
  { orden: '10102374', fecha: '2026-10-01', referencia: 'R-1', articuloId: '002', masterId: '002', factor: 1, descripcion: 'PLATO <b>', umb: 'CAJA', cantidad: 5, oferta: 0, recCantidad: 0, recOferta: 0 },
  { orden: '10100024', fecha: '2020-01-25', referencia: '', articuloId: '003', masterId: '003', factor: 1, descripcion: 'BANDEJA', umb: 'FARDO', cantidad: 7, oferta: 0, recCantidad: 0, recOferta: 0 },
];
const filasOC = L.turnosCalcularPendiente(lineas, []);
const ocsDe = (meses) => { const g = L.turnosOCsDesde(filasOC, L.turnosRestarMeses('2026-10-14', meses), '2026-10-14');
  return { proveedor: { id: '8', nombre: 'PLASTIFAR SA', rnc: '101012345' }, ocs: g.ocs, masAntiguas: g.masAntiguas, desde: g.desde, meses }; };
const OCS = ocsDe(1);
const AHORA = Date.parse('2026-10-14T13:00:00Z');
const COLA = [
  { turnoId: 'u1', numero: '3', origen: 'QR', almacen: '101', llegadaMs: AHORA - 75 * 60000, llegada: '07:45', esperaMin: 75, chofer: 'Juan <script>x</script>',
    placa: '', placaMotivo: 'No se ve la placa', placaMotivoTexto: '', factura: '90541310', estado: 'En espera', fotos: 1 },
  { turnoId: 'u2', numero: 'M1', origen: 'Encargado', almacen: '101', llegadaMs: AHORA - 5 * 60000, llegada: '08:55', esperaMin: 5, chofer: 'Pedro',
    placa: 'L421883', factura: 'F-1', estado: 'En atención', atendidoPorNombre: 'Encargado Dos', esMio: false, fotos: 0 },
];

test('cola: números, espera con color, placa o motivo, botones según el estado, texto escapado', () => {
  const { ctx } = cargar(['JS_Turnos.html'], {});
  const html = ctx.turnosHtmlCola(COLA, AHORA);
  assert.match(html, />3</);
  assert.match(html, /1 h 15 min/);
  assert.match(html, /text-red-600/, 'más de una hora: en rojo');
  assert.match(html, /Sin placa · No se ve la placa/);
  assert.match(html, /Atender/);
  assert.match(html, /Lo atiende Encargado Dos/);
  assert.match(html, /sin QR/);
  assert.equal(html.includes('<script>x'), false, 'el nombre del chofer va escapado');
  assert.match(ctx.turnosHtmlCola([], AHORA), /No hay choferes esperando/);
  assert.match(ctx.turnosHtmlServicio({ activo: true, ultimoError: 'HTTP 401', ultimaOk: '2026-10-14T12:00:00Z' }), /sin respuesta/);
  assert.match(ctx.turnosHtmlServicio({ activo: false }), /apagada/);
  assert.equal(ctx.turnosHtmlServicio(null), '');
  // Corte 1.1: lo que dijo el chofer, la hora que vio, la marca de fuera de horario, «En patio» y los avisos.
  const t11 = Object.assign({}, COLA[0], { empresaChofer: 'PLASTIFAR SA', horaEstimada: '10:40', fueraDeHorario: true, estado: 'En espera' });
  const h11 = ctx.turnosHtmlCola([t11], AHORA);
  assert.match(h11, /Dice venir de <b>PLASTIFAR SA<\/b>/);
  assert.match(h11, /est\. 10:40/);
  assert.match(h11, /Fuera de horario: atender o cancelar/);
  assert.match(h11, /turnosCancelar\('[^']+', 'Fuera de horario'\)/, 'el botón cancela con el motivo fijo');
  assert.equal(ctx.turnosHtmlCola([COLA[0]], AHORA).includes('Fuera de horario'), false);
  const patio = ctx.turnosHtmlPatio([Object.assign({}, COLA[0], { conteoId: 'REC-1', proveedorNombre: 'PLASTIFAR SA' })]);
  assert.match(patio, /En patio/);
  assert.match(patio, /Camión salió/);
  assert.match(patio, /REC-1/);
  assert.equal(ctx.turnosHtmlPatio([]), '');
  assert.match(ctx.turnosHtmlAvisos(['Faltan horarios <x>']), /Faltan horarios &lt;x&gt;/);
  assert.equal(ctx.turnosHtmlAvisos([]), '');
  const datos = ctx.turnosHtmlDatos(Object.assign({}, COLA[0], { empresaChofer: 'Fulano SRL', proveedorChofer: '', horaEstimada: '10:40', fueraDeHorario: false }));
  assert.match(datos, /El chofer dijo/);
  assert.match(datos, /escrito a mano/);
  assert.match(datos, /Hora que vio/);
});

test('OC y productos: el último mes, botón para un mes más atrás, pendiente con oferta', () => {
  const { ctx } = cargar(['JS_Turnos.html'], {});
  const ocs = ctx.turnosHtmlOCs(OCS, {});
  assert.match(ocs, /10102374/);
  assert.equal(ocs.includes('10100024'), false, 'la OC de 2020 no aparece en el último mes');
  assert.match(ocs, /Buscar un mes más atrás/);
  assert.match(ocs, /1 OC abierta más antigua/);
  const todas = ctx.turnosHtmlOCs(ocsDe(100), {});
  assert.match(todas, /10100024/);
  assert.equal(todas.includes('Buscar un mes más atrás'), false, 'sin más antiguas, no hay botón');
  assert.match(todas, /no hay OC abiertas más antiguas/);
  assert.match(ctx.turnosHtmlProductos(OCS, {}, {}), /Elija una o más OC/);
  const prods = ctx.turnosHtmlProductos(OCS, { 10102374: true }, { '10102374|001': true });
  assert.match(prods, /12 CAJA/, '10 + 2 de oferta');
  assert.match(prods, /PLATO &lt;b&gt;/);
  assert.equal((prods.match(/\schecked\s/g) || []).length, 1, 'solo el marcado sale tildado');
  assert.match(ctx.turnosHtmlOCs({ ocs: [], masAntiguas: 0, desde: '2026-09-14', meses: 1 }, {}), /Rechazar: sin OC/);
});

test('flujo completo en pantalla: cola → atender → proveedor → OC → productos → crear REC', async () => {
  const p = cargar(['JS_Turnos.html'], {
    turnosCola: { turnos: COLA, servicio: { activo: true, ultimaOk: '2026-10-14T12:59:00Z', transporte: 'DRIVE', horario: 'L-V 07:00-19:00' } },
    turnoAtender: Object.assign({}, COLA[0], { fechaTurno: '2026-10-14', fotosLista: [{ i: 0, nombre: 'f', bytes: 10 }] }),
    turnoFoto: { tipo: 'image/jpeg', base64: 'AAAA' },
    turnoOCs: (tok, id, prov, meses) => ocsDe(meses || 1),
    buscarProductosAvanzado: [{ articuloId: '001009990001', descripcion: 'TAPA <PLANA>' }],
    turnoCrearREC: { ok: true, conteoId: 'REC-20261014-0900-1', referencia: 'REC - PLASTIFAR SA - 14/10' },
  });
  p.el('globalSucursal').value = '101';
  await p.ctx.turnosCargarCola();
  assert.match(p.el('turnos-cola').innerHTML, /Juan &lt;script&gt;/);
  assert.match(p.el('turnos-servicio').innerHTML, /DRIVE/);
  await p.ctx.turnosAtender('u1');
  assert.equal(p.el('turnos-modal').classList.contains('hidden'), false, 'el modal se abre');
  assert.match(p.el('turnos-datos').innerHTML, /90541310/);
  assert.equal(p.el('turnos-datos').innerHTML.includes('NCF'), false, 'ya no se muestra NCF');
  await new Promise((r) => setImmediate(r));                // la foto se pide sin esperar
  assert.match(p.el('turnos-foto-0').innerHTML, /data:image\/jpeg;base64,AAAA/);
  p.el('turnos-prov-input').value = 'plast';
  p.ctx.turnosFiltrarProveedores();
  assert.match(p.el('turnos-prov-lista').innerHTML, /PLASTIFAR SA/);
  await p.ctx.turnosElegirProveedor('8');
  assert.equal(p.llamadas.find((x) => x.fn === 'turnoOCs').args[3], 1, 'al elegir el proveedor busca el último mes');
  assert.match(p.el('turnos-ocs').innerHTML, /10102374/);
  assert.equal(p.el('turnos-ocs').innerHTML.includes('10100024'), false, 'la de 2020 no sale todavía');
  p.ctx.turnosToggleOC('10102374', true);
  assert.match(p.el('turnos-productos').innerHTML, /VASO 7/);
  p.ctx.turnosToggleProd('10102374', '001', true);
  await p.ctx.turnosMasMeses();                               // «Buscar un mes más atrás»
  assert.equal(p.llamadas.filter((x) => x.fn === 'turnoOCs').pop().args[3], 2, 'el botón pide un mes más');
  assert.match(p.el('turnos-ocs').innerHTML, /los últimos 2 meses/);
  assert.match(p.el('turnos-productos').innerHTML, /\schecked\s/, 'lo marcado se conserva al buscar más atrás');
  p.el('turnos-ne-input').value = 'tapa';
  p.ctx.turnosBuscarNoEsperado(true);
  await new Promise((r) => setImmediate(r));
  assert.match(p.el('turnos-ne-lista').innerHTML, /TAPA &lt;PLANA&gt;/, 'el resultado se ve en la lista, escapado');
  assert.equal(p.el('turnos-ne-lista').classList.contains('hidden'), false);
  p.ctx.turnosAgregarNoEsperado(0);
  assert.match(p.el('turnos-ne-sel').innerHTML, /001009990001/, 'queda elegido');
  await p.ctx.turnosCrearREC();
  const crear = p.llamadas.find((x) => x.fn === 'turnoCrearREC');
  assert.ok(crear, 'llama al servidor');
  assert.equal(crear.args[0], 'tok7', 'con el token de sesión');
  assert.deepEqual(JSON.parse(JSON.stringify(crear.args[2])), { proveedorId: '8', ocs: ['10102374'], marcados: [{ orden: '10102374', masterId: '001' }],
    noEsperados: [{ articuloId: '001009990001', descripcion: 'TAPA <PLANA>' }] });
  assert.match(p.avisos.join(), /REC creada: REC-20261014-0900-1/);
  assert.equal(p.el('turnos-modal').classList.contains('hidden'), true, 'el modal se cierra');
});

test('crear REC sin proveedor, OC o producto: lo dice antes de llamar al servidor; un duplicado se muestra', async () => {
  const p = cargar(['JS_Turnos.html'], {
    turnoAtender: Object.assign({}, COLA[0], { fotosLista: [] }), turnoOCs: OCS,
    turnoCrearREC: { ok: false, error: 'Esa factura ya está registrada: PLASTIFAR SA, factura 90541310 (turno M1 del 2026-10-14, Atendido).' },
  });
  await p.ctx.turnosAtender('u1');
  await p.ctx.turnosCrearREC();
  assert.match(p.el('turnos-error').innerHTML, /Elija el proveedor/);
  await p.ctx.turnosElegirProveedor('8');
  await p.ctx.turnosCrearREC();
  assert.match(p.el('turnos-error').innerHTML, /al menos una OC/);
  p.ctx.turnosToggleOC('10102374', true);
  await p.ctx.turnosCrearREC();
  assert.match(p.el('turnos-error').innerHTML, /Marque al menos un producto/);
  assert.equal(p.llamadas.filter((x) => x.fn === 'turnoCrearREC').length, 0);
  p.ctx.turnosMarcarTodos('10102374', true);
  await p.ctx.turnosCrearREC();
  assert.match(p.el('turnos-error').innerHTML, /ya está registrada/);
  assert.equal(p.el('turnos-modal').classList.contains('hidden'), false, 'el modal sigue abierto');
});

test('almacén sin turnos (102) y registro sin QR con errores por campo', async () => {
  const p = cargar(['JS_Turnos.html'], { turnoRegistrarManual: { ok: false, errores: { factura: 'Falta el número (documento) de la factura.', placa: 'Falta la placa.' } } });
  p.el('globalSucursal').value = '102';
  await p.ctx.turnosCargarCola();
  assert.match(p.el('turnos-cola').innerHTML, /no recibe turnos/);
  p.el('globalSucursal').value = '101';
  p.ctx.turnosAbrirRegistro();
  await p.ctx.turnosGuardarRegistro();
  assert.equal(p.el('tr-e-factura').textContent, 'Falta el número (documento) de la factura.');
  assert.equal(p.el('tr-e-placa').textContent, 'Falta la placa.');
  assert.equal(p.el('tr-e-chofer').textContent, '');
});

test('no esperados: con el catálogo bajado la búsqueda es local; sin él, va al servidor y lo pide', async () => {
  const catalogo = { items: [{ articuloId: '001009990001', descripcion: 'TAPA PLANA 7 OZ', umb: 'CAJA' }, { articuloId: '001009990002', descripcion: 'VASO 7 OZ', umb: 'CAJA' },
                             { articuloId: '001009990003', descripcion: 'PLATO 9', umb: 'FARDO' }], actualizado: '2026-10-15', fuente: 'SQL' };
  const p = cargar(['JS_Turnos.html'], { turnosCola: { turnos: [], enPatio: [], avisos: [], servicio: null }, turnoCatalogoProductos: catalogo,
    buscarProductosAvanzado: [{ articuloId: '999', descripcion: 'DEL SERVIDOR' }] });
  p.ctx.turnosAlmacen = () => '101';
  const espera = () => new Promise((r) => setImmediate(r));
  await p.ctx.turnosCargarCola();
  await espera();
  assert.equal(p.llamadas.filter((l) => l.fn === 'turnoCatalogoProductos').length, 1, 'al cargar la cola se baja el catálogo una vez');
  const lista = () => p.el('turnos-ne-lista').innerHTML;
  const codigos = () => [...lista().matchAll(/turnosAgregarNoEsperado\((\d+)\)/g)].length;
  p.el('turnos-ne-input').value = 'vaso';
  p.ctx.turnosBuscarNoEsperado(true);
  assert.match(lista(), /VASO 7 OZ/, 'busca en el navegador');
  assert.equal(lista().includes('TAPA'), false);
  p.el('turnos-ne-input').value = '7 oz';
  p.ctx.turnosBuscarNoEsperado(true);
  assert.ok(lista().includes('TAPA PLANA 7 OZ') && lista().includes('VASO 7 OZ') && !lista().includes('PLATO'), 'por descripción, los dos de 7 oz');
  p.el('turnos-ne-input').value = '00100999';
  p.ctx.turnosBuscarNoEsperado(true);
  assert.equal(codigos(), 3, 'por código también');
  assert.equal(p.llamadas.filter((l) => l.fn === 'buscarProductosAvanzado').length, 0, 'ninguna búsqueda fue al servidor');
  await p.ctx.turnosCargarCola();
  await espera();
  assert.equal(p.llamadas.filter((l) => l.fn === 'turnoCatalogoProductos').length, 1, 'recargar la cola no vuelve a bajar el catálogo (15 min)');
  // Sin catálogo (el servidor falló): va al servidor como antes y vuelve a pedir el catálogo.
  const q = cargar(['JS_Turnos.html'], { buscarProductosAvanzado: [{ articuloId: '999', descripcion: 'DEL SERVIDOR' }], turnoCatalogoProductos: new Error('sin red') });
  q.el('turnos-ne-input').value = 'vaso';
  q.ctx.turnosBuscarNoEsperado(true);
  await espera();
  assert.match(q.el('turnos-ne-lista').innerHTML, /DEL SERVIDOR/);
  assert.equal(q.llamadas.filter((l) => l.fn === 'turnoCatalogoProductos').length, 1, 'y pidió el catálogo para las próximas');
  // Catálogo vacío: no cuenta como cargado.
  const v = cargar(['JS_Turnos.html'], { buscarProductosAvanzado: [{ articuloId: '999', descripcion: 'DEL SERVIDOR' }], turnoCatalogoProductos: { items: [] } });
  v.ctx.turnosCargarCatalogo();
  await espera();
  v.el('turnos-ne-input').value = 'vaso';
  v.ctx.turnosBuscarNoEsperado(true);
  await espera();
  assert.match(v.el('turnos-ne-lista').innerHTML, /DEL SERVIDOR/, 'con el catálogo vacío sigue buscando en el servidor');
});

test('Logística: una REC de turno muestra el transporte en solo lectura y guarda sin exigir placa', async () => {
  const p = cargar(['JS_Logistica.html'], { guardarLogisticaAlmacen: { success: true } });
  p.ctx.logAplicarTurno({ numero: '3', origen: 'QR', placa: '', placaMotivo: 'No se ve la placa', chofer: 'Juan', llegada: '07:45', factura: '90541310' });
  assert.equal(p.el('logPlaca').value, 'Sin placa · No se ve la placa');
  assert.equal(p.el('logPlaca').disabled, true);
  assert.equal(p.el('logChofer').disabled, true);
  assert.equal(p.el('logLlegada').value, '07:45');
  await p.ctx.guardarTodoAlmacen();
  assert.equal(p.avisos.includes('Falta Placa'), false, 'no exige placa: el turno trae el motivo');
  assert.ok(p.llamadas.some((x) => x.fn === 'guardarLogisticaAlmacen'));
  p.ctx.logAplicarTurno(null);
  assert.equal(p.el('logPlaca').disabled, false, 'una REC de la vía de siempre se edita como hoy');
  p.el('logPlaca').value = '';
  await p.ctx.guardarTodoAlmacen();
  assert.ok(p.avisos.includes('Falta Placa'), 'y sigue exigiendo placa');
});

test('corte 2 (F7): con el almacén en la mini app, la cola dice cuántos turnos del servicio hay y no los lista', () => {
  const { ctx } = cargar(['JS_Turnos.html'], {});
  vm.runInContext("turnosEstado.atencion = 'miniapp'; turnosEstado.delServicio = { espera: 2, atencion: 1, patio: 1 };", ctx);
  const html = ctx.turnosHtmlModo();
  assert.match(html, /mini app de recepción/);
  assert.match(html, /3 turnos del servicio: 2 en espera, 1 en atención, 1 en patio/);
  vm.runInContext("turnosEstado.delServicio = { espera: 0, atencion: 0, patio: 0 };", ctx);
  assert.doesNotMatch(ctx.turnosHtmlModo(), /turnos del servicio/, 'sin turnos del servicio no se cuenta nada');
  vm.runInContext("turnosEstado.atencion = 'wms';", ctx);
  assert.equal(ctx.turnosHtmlModo(), '', 'en modo wms no hay aviso');
  assert.match(ctx.turnosHtmlCola([], Date.now()), /No hay choferes esperando/);
});
