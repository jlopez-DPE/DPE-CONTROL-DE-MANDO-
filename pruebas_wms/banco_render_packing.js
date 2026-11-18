/**
 * Banco del dibujo del reporte «Auditoría Packing List» en el Monitor (WMS - CLON/JS_Monitor.html).
 *
 * `node --check` solo ve la sintaxis: un nombre que no existe o un `const` usado antes de declararse solo aparecen al
 * ejecutar. Este banco saca el bloque de dibujo del Monitor y lo EJECUTA con un `document` de mentira, por todos sus caminos:
 * las cuatro tarjetas, las cuatro vistas (productos, packing list, choferes, facturación), cada filtro, marcar productos,
 * mandarlos a contar (con el servidor de mentira: creado, con omitidos, rechazado, sin sesión, cancelado), la ventana de un
 * producto y la de un packing (cerrarla con la equis, con Escape y tocando fuera), la ayuda, «ver todos», sin datos, y un
 * servidor sin la capa de carga (sale la tabla de antes).
 *
 * No lee el SIC: trae sus propios casos. Con --datos <archivo.json> usa además el resultado real que deja
 * banco_packing.js --json (ese archivo lleva nombres: no se comparte) y exige que las tarjetas de la pantalla digan lo mismo
 * que las del servidor.
 *
 *   node pruebas_wms/banco_render_packing.js [--datos salida.json]
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const MONITOR = path.join(__dirname, '..', 'WMS - CLON', 'JS_Monitor.html');
const fuente = fs.readFileSync(MONITOR, 'utf8');
const a = fuente.search(/^\/\/ --- RENDERIZADO PACKING LIST \(/m), b = fuente.indexOf('    // --- RENDERIZADO STOCK FÍSICO (AGRUPADO) ---');
if (a < 0 || b < a) { console.log('FALLA · no encuentro el bloque de dibujo del packing en JS_Monitor.html'); process.exit(1); }
const bloque = fuente.substring(a, b);

let fallas = 0, comprobaciones = 0;
function comprobar(nombre, ok, detalle) {
  comprobaciones += 1;
  if (!ok) { fallas += 1; console.log('  FALLA · ' + nombre + (detalle ? ' · ' + detalle : '')); }
}

/** Un Monitor de mentira: el contenedor del reporte, el cuerpo de la página (donde cuelga la ventana), el teclado y el servidor. */
function monitor(usuario) {
  const nodos = {}, cuerpo = [], oyentes = [], avisos = [], llamadas = [];
  const guion = { prompt: undefined, confirm: true, respuesta: null, error: null };
  const documento = {
    getElementById: (id) => id === 'pk-ventana' ? (cuerpo.find((e) => e.id === id) || null) : (nodos[id] = nodos[id] || { innerHTML: '', innerText: '', className: '' }),
    createElement: () => { const e = { id: '', className: '', innerHTML: '', onclick: null, remove() { const i = cuerpo.indexOf(e); if (i >= 0) cuerpo.splice(i, 1); } }; return e; },
    body: { appendChild: (e) => { cuerpo.push(e); } },
    addEventListener: (tipo, f) => { oyentes.push([tipo, f]); }
  };
  const ctx = vm.createContext({
    console, currentUser: usuario, document: documento,
    formatNumber: (n) => new Intl.NumberFormat('en-US').format(n),
    showLoader: () => {},
    alert: (t) => { avisos.push(String(t)); },
    confirm: () => guion.confirm,
    prompt: (t, d) => (guion.prompt === undefined ? d : guion.prompt),
    runGoogleScript: (f, ...args) => { llamadas.push([f].concat(args)); return guion.error ? Promise.reject(new Error(guion.error)) : Promise.resolve(guion.respuesta); }
  });
  vm.runInContext(bloque + '\nthis.__pk = { render: renderTablaPacking, ir: pkIr, filtro: pkFiltro, filtroPk: pkFiltroPk, filtroFac: pkFiltroFac, chofer: pkChofer, ' +
    'sinChofer: pkSinChofer, ayuda: pkAyuda, verTodo: pkVerTodo, abrir: pkAbrir, abrirPacking: pkAbrirPacking, cerrar: pkCerrar, marcar: pkMarcar, sugeridos: pkMarcarSugeridos, ' +
    'limpiar: pkLimpiar, alternar: pkAlternar, contar: pkMandarAContar, agregar: pkAgregar, lunes: pkLunes, vista: () => pkVista, sel: () => pkSel };', ctx, { filename: 'bloque-packing' });
  return {
    api: ctx.__pk, guion, avisos, llamadas, nodos,
    html: () => nodos['reporte-result-container'].innerHTML,
    ventana: () => { const v = cuerpo.find((e) => e.id === 'pk-ventana'); return v ? v.innerHTML : null; },
    caja: () => cuerpo.find((e) => e.id === 'pk-ventana') || null,
    ventanas: () => cuerpo.length,
    tecla: (k) => oyentes.filter((o) => o[0] === 'keydown').forEach((o) => o[1]({ key: k })),
    oyentes: () => oyentes.length
  };
}

// ── Los casos: seis packing, cinco productos que se quedaron ────────────────
function fila(extra) {
  return Object.assign({
    CHOFER: 'CHOFER UNO', VEHICULO: 'CAMION A', FECHA: '2026-11-10', PACKING: 1001, PEDIDO: 'P1', FACTURA: 'F1', DIAS: 1, ESTADO: 'PROCESADO', CODIGO: 'A1',
    DESC: 'PRODUCTO COMPLETO', PED: 10, CNF: 10, FAC: 10, AUDIT: 'OK', CALIDAD: '100% COMPLETO', ALM: '101', ESTADO_RUTA: 'Completado', F_PEDIDO: '2026-11-09',
    F_FACTURA: '2026-11-10', EXIST_GEN: 50, EXIST_PROPIO: 30, EXIST_PAR: 20, ALM_PAR: '102', ENTR_DIA: 0, DISP: 50, DIF: 40, SOBREVENTA: '',
    REPETIDA: 0, CARGA: 'COMPLETA', EXIST: '', DIAS_HAB: 1, PLAZO: 'A TIEMPO', MASTER: '', MASTER_NOMBRE: '', UMB: '', CONTADO: '', CONTEO: '', CONTEO_FECHA: '', CONTEO_DIF: ''
  }, extra || {});
}
const noCargo = (extra) => fila(Object.assign({ CNF: 0, FAC: 0, ESTADO: 'DESCARTADO', CALIDAD: 'NO ENTREGADO', AUDIT: 'OK', CARGA: 'NO CARGO', EXIST: 'HABIA', DIF: 50,
  CODIGO: 'M1', MASTER: 'M1', DESC: 'FUNDAS <b>#26</b>', MASTER_NOMBRE: 'FUNDAS <b>#26</b>', UMB: 'FARDO', CONTADO: 'SIN CONTAR' }, extra || {}));
function casos() {
  return [
    // 1001 · chofer uno · 101 · 10/11: una completa, una sin cargar (había) y una a medias (no alcanzaba, contada con diferencia)
    fila(),
    noCargo(),
    fila({ CODIGO: 'D2', DESC: 'BANDEJA UNIDAD', PED: 100, CNF: 91, FAC: 91, CALIDAD: 'CORTE', CARGA: 'A MEDIAS', EXIST: 'NO ALCANZABA', DISP: 95, MASTER: 'M2',
      MASTER_NOMBRE: 'BANDEJA FARDO', UMB: 'FARDO', CONTADO: 'DIFERENCIA', CONTEO: 'CIC-1', CONTEO_FECHA: '2026-11-12', CONTEO_DIF: 2 }),
    // 1002 · chofer uno · 101 · 11/11: el mismo producto vuelve a quedarse (dos pedidos), y una sobreventa
    noCargo({ PACKING: 1002, FECHA: '2026-11-11', PEDIDO: 'P2', FACTURA: 'F2', F_PEDIDO: '2026-11-10', F_FACTURA: '2026-11-11' }),
    noCargo({ PACKING: 1002, FECHA: '2026-11-11', PEDIDO: 'P2B', FACTURA: 'F2B', F_PEDIDO: '2026-11-10', F_FACTURA: '2026-11-11', EXIST: 'SIN EXISTENCIA', DISP: 0 }),
    fila({ PACKING: 1002, FECHA: '2026-11-11', PEDIDO: 'P2', FACTURA: 'F2', CODIGO: 'A9', DESC: 'SOBREVENDIDO', SOBREVENTA: 'SÍ', DIF: -3, F_PEDIDO: '2026-11-10', F_FACTURA: '2026-11-11' }),
    // 1003 · chofer dos · 203 · 03/11 (otra semana): completo, facturado tarde (5 días hábiles)
    fila({ CHOFER: 'CHOFER DOS', VEHICULO: 'CAMION B', PACKING: 1003, FECHA: '2026-11-03', PEDIDO: 'P3', FACTURA: 'F3', ALM: '203', ALM_PAR: '', F_PEDIDO: '2026-10-27',
      F_FACTURA: '2026-11-03', DIAS: 7, DIAS_HAB: 5, PLAZO: 'TARDE' }),
    // 1004 · chofer dos · 203 · abierto: no se juzga
    fila({ CHOFER: 'CHOFER DOS', VEHICULO: 'CAMION B', PACKING: 1004, FECHA: '2026-11-12', PEDIDO: 'P4', FACTURA: '-', ALM: '203', ESTADO: 'EN RUTA', ESTADO_RUTA: 'Abierto',
      CNF: 0, FAC: 0, CARGA: 'ABIERTO', DIAS_HAB: '', PLAZO: '', F_FACTURA: '' }),
    // 1005 · anulado
    fila({ CHOFER: 'CHOFER DOS', PACKING: 1005, FECHA: '2026-11-12', PEDIDO: 'P5', FACTURA: '-', ALM: '203', ESTADO: 'ANULADA', ESTADO_RUTA: 'Anulada', CARGA: 'ANULADA', DIAS_HAB: '',
      PLAZO: '', F_FACTURA: '' }),
    // 1006 · chofer tres · 203 · 12/11: un pedido cargado y sin factura, otro que no cargó nada (contado: cuadró) y uno en conteo abierto
    fila({ CHOFER: 'CHOFER TRES', VEHICULO: 'CAMION C', PACKING: 1006, FECHA: '2026-11-12', PEDIDO: 'P6', FACTURA: '-', ALM: '203', FAC: 0, AUDIT: 'ALERTA: Cargado NO Cobrado',
      CALIDAD: 'PENDIENTE FACT', F_PEDIDO: '2026-11-05', F_FACTURA: '', DIAS_HAB: 7, PLAZO: 'SIN FACTURA' }),
    noCargo({ CHOFER: 'CHOFER TRES', VEHICULO: 'CAMION C', PACKING: 1006, FECHA: '2026-11-12', PEDIDO: 'P7', FACTURA: '-', ALM: '203', CODIGO: 'M4', MASTER: 'M4', DESC: 'PLATOS',
      MASTER_NOMBRE: 'PLATOS', EXIST: 'SIN EXISTENCIA', DISP: 0, CONTADO: 'CUADRO', CONTEO: 'CIC-2', CONTEO_FECHA: '2026-11-13', CONTEO_DIF: 0, F_PEDIDO: '2026-11-11',
      F_FACTURA: '', DIAS_HAB: 4, PLAZO: 'SIN FACTURA' }),
    noCargo({ CHOFER: 'CHOFER TRES', VEHICULO: 'CAMION C', PACKING: 1006, FECHA: '2026-11-12', PEDIDO: 'P7', FACTURA: '-', ALM: '203', CODIGO: 'M5', MASTER: 'M5', DESC: 'VASOS',
      MASTER_NOMBRE: 'VASOS', CONTADO: 'EN CONTEO', CONTEO: 'CIC-3', CONTEO_FECHA: '2026-11-14', F_PEDIDO: '2026-11-11', F_FACTURA: '', DIAS_HAB: 4, PLAZO: 'SIN FACTURA' }),
    // la misma línea repetida (un pedido con dos facturas): no cuenta
    fila({ REPETIDA: 1 })
  ];
}
const limpio = (html) => !/undefined|NaN|\[object|<b>#26|<b>UNO/.test(html);
const filasDe = (html, f) => (html.match(new RegExp('onclick="' + f + '\\(', 'g')) || []).length;
const texto = (html) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

// ── 1. Las tarjetas y la vista de productos ─────────────────────────────────
let m = monitor({ id: '5', rol: 'ALMACEN' });
let datos = casos();
m.api.render(datos);
let h = m.html(), t = texto(h);
let A = m.api.vista().agg;
comprobar('líneas juzgadas: 10 (sin el abierto, el anulado ni la repetida)', A.lineas === 10, String(A.lineas));
comprobar('no cargó 5, a medias 1', A.nada === 5 && A.medias === 1, A.nada + ' y ' + A.medias);
comprobar('packing cerrados 4, completos 1', A.cerrados === 4 && A.completos === 1, A.cerrados + ' y ' + A.completos);
comprobar('pedidos facturados 4, a tiempo 3', A.facturados === 4 && A.aTiempo === 3, A.facturados + ' y ' + A.aTiempo);
comprobar('productos que se quedaron: 4', A.listaProd.length === 4, String(A.listaProd.length));
comprobar('contados 2, con diferencia 1, en conteo 1', A.contados === 2 && A.conDif === 1 && A.enConteo === 1);
comprobar('tarjeta «No cargado»: 50% · 5 de 10 líneas', /No cargado\s+50%\s+5 de 10 líneas/.test(t), t.substring(0, 200));
comprobar('tarjeta «Packing completos»: 25% · 1 de 4 packing', /Packing completos\s+25%\s+1 de 4 packing/.test(t));
comprobar('tarjeta «Facturado a tiempo»: 75% · 2 días hábiles o menos · mediana 1 día', /Facturado a tiempo\s+75%\s+2 días hábiles o menos · mediana 1 día/.test(t));
comprobar('tarjeta «Verificados con conteo»: 2 de 4 · 1 con diferencia · 1 en conteo abierto', /Verificados con conteo\s+2 de 4\s+1 con diferencia · 1 en conteo abierto/.test(t));
comprobar('las tarjetas llevan la tendencia por semana (dos semanas)', /Por semana: 0 · 55.6/.test(t) && /Por semana: 100 · 0/.test(t), (t.match(/Por semana: [^P]{3,30}/g) || []).join('|'));
comprobar('las tarjetas viejas del servidor no se dibujan aparte', m.nodos['report-kpis'].innerHTML === '');
comprobar('abre en la vista de productos, con sus cuatro filas', filasDe(h, 'pkAbrir') === 4 && /Existencia ese día/.test(h));
comprobar('el HTML sale limpio y escapado', limpio(h) && h.indexOf('FUNDAS &lt;b&gt;#26&lt;/b&gt;') > 0);
comprobar('el producto que más se repite va primero', /FUNDAS/.test(t.substring(t.indexOf('Conteo'), t.indexOf('Conteo') + 120)), t.substring(t.indexOf('Conteo'), t.indexOf('Conteo') + 120));
comprobar('el producto se muestra con el nombre y el código del master', /BANDEJA FARDO/.test(h) && />M2</.test(h) && !/BANDEJA UNIDAD/.test(h));
comprobar('la diferencia del conteo sale con su signo', /\+2</.test(h));
comprobar('el que está en un conteo abierto no se puede marcar', /disabled title="Ya está en un conteo abierto"/.test(h));
comprobar('la lista de productos no lleva choferes ni pedidos', !/CHOFER UNO|P2B/.test(h));
comprobar('la ayuda no se ve hasta pedirla', !/Una línea es un producto dentro de un pedido/.test(h) && /¿Cómo se lee\?/.test(h));
comprobar('no hay ventana abierta al empezar', m.ventana() === null);

// Los filtros de productos
[['todos', 4], ['nada', 3], ['medias', 1], ['habia', 2], ['repiten', 1], ['sincontar', 1], ['enconteo', 1], ['contados', 2], ['dif', 1]].forEach(([f, n]) => {
  m.api.filtro(f); h = m.html();
  comprobar('productos, filtro «' + f + '»: ' + n, filasDe(h, 'pkAbrir') === n && limpio(h), filasDe(h, 'pkAbrir') + ' filas');
});
m.api.filtro('todos');
m.api.ayuda(); h = m.html();
comprobar('la ayuda explica la línea, el conteo y los días hábiles', /Una línea es un producto dentro de un pedido/.test(h) && /Los conteos de recepción no cuentan/.test(h) && /sin sábados, domingos ni feriados/.test(h));
comprobar('la ayuda dice cuántos pedidos sin factura no cargaron nada', /No se listan 1 pedidos sin factura que no cargaron nada/.test(h));
m.api.ayuda();

// ── 2. Marcar y mandar a contar ─────────────────────────────────────────────
const idx = (codigo) => m.api.vista().agg.listaProd.findIndex((x) => x.codigo === codigo);
(async () => {
  await m.api.contar();
  comprobar('sin nada marcado no llama al servidor y lo dice', m.llamadas.length === 0 && /Marca al menos un producto/.test(m.nodos['pk-msg'].innerText));
  m.api.marcar(idx('M1'), true);
  comprobar('marcar una casilla actualiza el contador sin volver a pintar', m.nodos['pk-n'].innerText === 1 && /bg-blue-600/.test(m.nodos['pk-crear'].className) &&
    Object.keys(m.api.sel()).length === 1);
  comprobar('lo marcado lleva código, producto, unidad y almacén', JSON.stringify(m.api.sel()['M1|101']) === JSON.stringify({ codigo: 'M1', producto: 'FUNDAS <b>#26</b>', umb: 'FARDO', alm: '101' }));
  m.api.marcar(idx('M5'), true);
  comprobar('el que está en conteo no se marca', Object.keys(m.api.sel()).length === 1);
  m.api.marcar(idx('M1'), false);
  comprobar('desmarcar lo quita', Object.keys(m.api.sel()).length === 0 && m.nodos['pk-n'].innerText === 0);
  m.api.sugeridos(); h = m.html();
  comprobar('«marcar los que tenían existencia y no se han contado» marca solo esos', Object.keys(m.api.sel()).join() === 'M1|101' && (h.match(/ checked /g) || []).length === 1);
  m.api.limpiar();
  comprobar('limpiar deja todo sin marcar', Object.keys(m.api.sel()).length === 0);

  m.api.marcar(idx('M1'), true); m.api.marcar(idx('M4'), true);
  // sin sesión
  const sinSesion = monitor(null);
  sinSesion.api.render(casos()); sinSesion.api.marcar(0, true);
  await sinSesion.api.contar();
  comprobar('sin sesión no llama al servidor', sinSesion.llamadas.length === 0 && /iniciar sesión/.test(sinSesion.avisos.join()));
  // cancelado en el nombre y en la confirmación
  m.guion.prompt = null; await m.api.contar();
  comprobar('cancelar el nombre no llama al servidor', m.llamadas.length === 0);
  m.guion.prompt = undefined; m.guion.confirm = false; await m.api.contar();
  comprobar('cancelar la confirmación no llama al servidor', m.llamadas.length === 0 && Object.keys(m.api.sel()).length === 2);
  // el servidor rechaza
  m.guion.confirm = true; m.guion.respuesta = { success: false, msg: 'No hay productos marcados.' };
  await m.api.contar();
  comprobar('si el servidor rechaza, lo dice y conserva lo marcado', /No se creó el conteo: No hay productos marcados/.test(m.avisos.join()) && Object.keys(m.api.sel()).length === 2);
  comprobar('llama a crearCiclicoDesdeConteosCierre con los productos, el usuario y el nombre', m.llamadas[0][0] === 'crearCiclicoDesdeConteosCierre' &&
    m.llamadas[0][1].length === 2 && m.llamadas[0][2] === '5' && /^Packing · no cargado · \d{2}\/\d{2}\/\d{4}$/.test(m.llamadas[0][3]), JSON.stringify(m.llamadas[0]).substring(0, 200));
  // el servidor falla
  m.guion.error = 'se cayó'; await m.api.contar();
  comprobar('si la llamada falla, lo dice', /Error creando el conteo: se cayó/.test(m.avisos.join()));
  m.guion.error = null;
  // creado: uno por almacén, y uno omitido porque ya estaba en un conteo abierto
  m.guion.respuesta = { success: true, tareas: [{ id: 'CIC-20261117-101', alm: '101', productos: 1 }], omitidos: [{ codigo: 'M4', producto: 'PLATOS', alm: '203', conteo: 'CIC-9' }] };
  await m.api.contar();
  h = m.html(); A = m.api.vista().agg;
  const ult = m.avisos[m.avisos.length - 1];
  comprobar('creado: dice el conteo y lo que quedó fuera', /Conteo creado/.test(ult) && /CIC-20261117-101 · almacén 101 · 1 producto/.test(ult) && /M4 · alm 203 · en CIC-9/.test(ult));
  comprobar('creado: los productos quedan «En conteo» sin volver a consultar', A.listaProd.filter((x) => x.contado === 'EN CONTEO').map((x) => x.codigo).sort().join() === 'M1,M4,M5',
    A.listaProd.map((x) => x.codigo + ':' + x.contado).join());
  comprobar('creado: cada uno con su conteo', A.listaProd.find((x) => x.codigo === 'M1').conteo === 'CIC-20261117-101' && A.listaProd.find((x) => x.codigo === 'M4').conteo === 'CIC-9');
  comprobar('creado: lo marcado se limpia y la tarjeta cambia', Object.keys(m.api.sel()).length === 0 && /3 en conteo abierto/.test(texto(h)) && limpio(h));
  comprobar('creado: las filas llevan el conteo para el Excel', datos.filter((r) => r.MASTER === 'M1').every((r) => r.CONTADO === 'EN CONTEO' && r.CONTEO === 'CIC-20261117-101'));

  // ── 3. La ventana de un producto ──────────────────────────────────────────
  m.api.abrir('producto', idx('M1'));
  let w = m.ventana();
  comprobar('la ventana del producto trae sus tres líneas', !!w && filasDe(w, 'pkAbrirPacking') === 3 && limpio(w));
  comprobar('la ventana dice packing, pedido, lo pedido, lo cargado y lo que había', /#1001/.test(w) && /P2B/.test(w) && /Pidió/.test(w) && /Había/.test(w));
  comprobar('cada línea lleva su pregunta', /¿No cupo en el camión o no estaba en físico\?/.test(w) && /Sin existencia en el sistema: revisar en físico/.test(w));
  comprobar('la ventana dice que está en conteo y no ofrece marcarlo', /Está en el conteo abierto/.test(w) && /CIC-20261117-101/.test(w) && !/Marcar para conteo/.test(w));
  m.api.abrir('producto', idx('M2')); w = m.ventana();
  comprobar('contado con diferencia: lo dice con fecha, conteo y signo', /Contado el 12\/11 en/.test(w) && /CIC-1/.test(w) && /diferencia de \+2/.test(w));
  comprobar('el contado se puede volver a marcar', /Marcar para conteo/.test(w));
  m.api.alternar(idx('M2')); w = m.ventana();
  comprobar('marcar desde la ventana lo agrega y cambia el botón', Object.keys(m.api.sel()).join() === 'M2|101' && /Quitar de lo marcado/.test(w));
  m.api.alternar(idx('M2'));
  comprobar('quitar desde la ventana lo saca', Object.keys(m.api.sel()).length === 0 && /Marcar para conteo/.test(m.ventana()));
  comprobar('hay una sola ventana', m.ventanas() === 1);
  m.api.cerrar();
  comprobar('la equis cierra la ventana', m.ventana() === null && m.api.vista().abierto === null);
  m.api.abrir('producto', 0); m.tecla('Escape');
  comprobar('Escape cierra la ventana', m.ventana() === null);
  m.api.abrir('producto', 0); const caja = m.caja(); caja.onclick({ target: {} });
  comprobar('tocar dentro no la cierra', m.ventana() !== null);
  caja.onclick({ target: caja });
  comprobar('tocar fuera la cierra', m.ventana() === null);
  comprobar('el teclado se escucha una sola vez', m.oyentes() === 1, m.oyentes() + ' oyentes');

  // ── 4. Packing list ───────────────────────────────────────────────────────
  m.api.ir('packings'); h = m.html();
  comprobar('packing list: seis packing, el más nuevo primero', filasDe(h, 'pkAbrir') === 6 && h.indexOf('#1006') < h.indexOf('#1003') && limpio(h));
  comprobar('packing list: lleva chofer y camión, escapados', /CHOFER UNO/.test(h) && /CAMION A/.test(h));
  // La barra se llena hasta donde se cargó y el porcentaje dice lo mismo: líneas con algo cargado (lo contrario de cargar cero).
  comprobar('packing list: el porcentaje dice cuánto se cargó, y al lado lo que no se cargó y lo que fue a medias',
    /66\.7% · 1 sin cargar · 1 a medias/.test(texto(h)) && /33\.3% · 2 sin cargar /.test(texto(h)), texto(h).match(/\d[\d.]*% · [^#]{5,40}/g) + '');
  comprobar('packing list: la barra va en verde lo cargado completo y en azul lo que fue a medias, y termina donde dice el porcentaje',
    /title="2 de 3 líneas cargadas: 1 completa y 1 a medias · 1 sin cargar"><div class="h-2 bg-emerald-500" style="width:33\.3%"><\/div><div class="h-2 bg-blue-400" style="width:33\.3%"><\/div><\/div>/.test(h), (h.match(/title="2 de 3[^>]*>.{0,160}/) || [''])[0]);
  comprobar('packing list: sin líneas a medias no hay tramo azul',
    /title="1 de 3 líneas cargadas: 1 completa · 2 sin cargar"><div class="h-2 bg-emerald-500" style="width:33\.3%"><\/div><\/div>/.test(h));
  comprobar('packing list: el que se cargó completo lleva la barra llena y dice 100%',
    /líneas cargadas: \d+ completas?"><div class="h-2 bg-emerald-500" style="width:100%"><\/div><\/div><span[^>]*><span[^>]*>100%<\/span><\/span>/.test(h), (h.match(/style="width:100%">.{0,120}/) || ['ninguna barra llena'])[0]);
  comprobar('packing list: la columna se llama «Cargado»', />Cargado<\/th>/.test(h) && !/>Carga<\/th>/.test(h));
  comprobar('packing list: marca el abierto, el anulado, la sobreventa y la alerta', />Abierto</.test(h) && />Anulada</.test(h) && /1 sobreventa</.test(h) && /1 alerta</.test(h));
  [['todos', 6], ['incompletos', 3], ['alertas', 1], ['sobre', 1], ['abiertos', 1]].forEach(([f, n]) => {
    m.api.filtroPk(f);
    comprobar('packing list, filtro «' + f + '»: ' + n, filasDe(m.html(), 'pkAbrir') === n, filasDe(m.html(), 'pkAbrir') + ' filas');
  });
  m.api.filtroPk('todos');
  m.api.abrir('packing', m.api.vista().agg.listaPk.findIndex((p) => p.id === '1001')); w = m.ventana();
  comprobar('la ventana del packing trae la tabla de siempre con sus tres líneas', !!w && /Packing #1001/.test(w) && (w.match(/<tr class="[^"]*border-b border-slate-100 transition group">/g) || []).length === 4 && limpio(w),
    String((w.match(/transition group">/g) || []).length));
  comprobar('la línea repetida también se ve en el detalle (son las filas del reporte)', (w.match(/transition group">/g) || []).length === 4);
  comprobar('la ventana del packing conserva existía, quedó, sobreventa y auditoría', /EXISTÍA/.test(w) && /QUEDÓ/.test(w) && /SOBREVENTA/.test(w) && /AUDITORÍA/.test(w));
  comprobar('la ventana del packing dice la carga de cada línea y los días hábiles', /No cargó/.test(w) && /A medias/.test(w) && /DÍAS HÁB\./.test(w));
  comprobar('lo que no se cargó va primero en el detalle', w.indexOf('FUNDAS') < w.indexOf('PRODUCTO COMPLETO'));
  comprobar('la ventana del packing dice chofer, camión, pedidos y líneas', /CHOFER UNO · CAMION A · 1 pedido · 3 líneas/.test(texto(w)), texto(w).substring(0, 160));
  m.api.cerrar();
  m.api.abrirPacking(1002);
  comprobar('abrir un packing por su número', /Packing #1002/.test(m.ventana() || '') && /1 sobreventa/.test(m.ventana()));
  m.api.abrirPacking(9999);
  comprobar('un packing que no existe no rompe', /Packing #1002/.test(m.ventana() || ''));
  m.api.cerrar();

  // ── 5. Choferes ───────────────────────────────────────────────────────────
  m.api.ir('choferes'); h = m.html(); t = texto(h);
  comprobar('choferes: tres, el que más packing llevó primero', filasDe(h, 'pkChofer') === 3 && h.indexOf('CHOFER UNO') < h.indexOf('CHOFER DOS') && limpio(h));
  comprobar('choferes: con pocos packing dice «muestra chica» con su N', /muestra chica \(0 de 2\)/.test(t) && /muestra chica \(1 de 1\)/.test(t), t.match(/muestra chica[^)]*\)/g) + '');
  comprobar('choferes: el % no cargado de cada uno', /66\.7%/.test(t) && /0%/.test(t));
  comprobar('choferes: el abierto y el anulado no cuentan como packing del chofer', A.listaChof.find((c) => c.nombre === 'CHOFER DOS').packings === 1);
  comprobar('choferes: dice de qué habla el dato', /qué pasó con los packing que llevó cada chofer/.test(t));
  m.api.chofer(0); h = m.html();
  comprobar('tocar un chofer abre sus packing', m.api.vista().vista === 'packings' && filasDe(h, 'pkAbrir') === 2 && /pkSinChofer/.test(h));
  m.api.sinChofer();
  comprobar('quitar el chofer vuelve a todos', filasDe(m.html(), 'pkAbrir') === 6);
  m.api.chofer(0); m.api.ir('choferes'); m.api.ir('packings');
  comprobar('cambiar de vista suelta el chofer', m.api.vista().chofer === '' && filasDe(m.html(), 'pkAbrir') === 6);

  // ── 6. Facturación ────────────────────────────────────────────────────────
  m.api.ir('facturacion'); h = m.html(); t = texto(h);
  comprobar('facturación: el reparto en días hábiles', /El mismo día 0% · 1 día 75% · 2 días 0% · 3 días 0% · Más de 3 días 25% · 4 pedidos facturados/.test(t), t.substring(0, 200));
  comprobar('facturación: fuera de plazo, uno', filasDe(h, 'pkAbrirPacking') === 1 && /P3/.test(h) && /27\/10/.test(h) && /03\/11/.test(h) && limpio(h));
  m.api.filtroFac('sinfactura'); h = m.html();
  comprobar('facturación: cargado sin factura es solo el que cargó algo', filasDe(h, 'pkAbrirPacking') === 1 && /P6/.test(h) && !/>P7</.test(h) && /Sin factura/.test(h));
  comprobar('facturación: los días sin factura son hasta hoy', /Días hábiles hasta hoy/.test(h));
  m.api.ir('facturacion', 'tarde');
  comprobar('la tarjeta lleva a su vista y su filtro', m.api.vista().vista === 'facturacion' && m.api.vista().filtroFac === 'tarde');
  m.api.ir('productos', 'nada');
  comprobar('la tarjeta «No cargado» lleva a los productos que no cargaron', m.api.vista().vista === 'productos' && m.api.vista().filtro === 'nada');

  // ── 7. Volver a dibujar, sin datos, y un servidor sin la capa ─────────────
  m.api.ir('choferes'); m.api.render(datos);
  comprobar('volver a dibujar las mismas filas conserva la vista', m.api.vista().vista === 'choferes');
  m.api.render(casos());
  comprobar('un reporte nuevo vuelve a productos y sin marcas', m.api.vista().vista === 'productos' && Object.keys(m.api.sel()).length === 0);
  m.api.abrir('producto', 0); m.api.render(casos());
  comprobar('un reporte nuevo cierra la ventana', m.ventana() === null);
  m.api.render([]);
  comprobar('sin datos: lo dice y no rompe', /Sin rutas encontradas/.test(m.html()) && m.api.vista() === null);
  m.api.ir('packings'); m.api.abrir('packing', 0); m.api.abrirPacking(1);
  comprobar('sin datos: los botones no rompen', m.ventana() === null);
  const viejas = casos().map((r) => { const o = {}; ['CHOFER', 'VEHICULO', 'FECHA', 'PACKING', 'PEDIDO', 'FACTURA', 'DIAS', 'ESTADO', 'CODIGO', 'DESC', 'PED', 'CNF', 'FAC', 'AUDIT', 'CALIDAD',
    'EXIST_GEN', 'EXIST_PROPIO', 'EXIST_PAR', 'ALM_PAR', 'ENTR_DIA', 'DISP', 'DIF', 'SOBREVENTA'].forEach((k) => { o[k] = r[k]; }); return o; });
  m.api.render(viejas); h = m.html();
  comprobar('un servidor sin la capa de carga: sale la tabla de antes, por chofer y packing', /PACKING #1001/.test(h) && /fa-user-tie/.test(h) && /CALIDAD/.test(h) && !/Verificados con conteo/.test(h) && limpio(h));
  comprobar('la tabla de antes trae todas las filas', (h.match(/transition group">/g) || []).length === viejas.length);

  // ── 8. Una lista larga: «Ver los N» ───────────────────────────────────────
  const muchos = [];
  for (let i = 0; i < 160; i++) muchos.push(noCargo({ CODIGO: 'X' + i, MASTER: 'X' + i, MASTER_NOMBRE: 'PRODUCTO ' + i, DESC: 'PRODUCTO ' + i, PEDIDO: 'Q' + i }));
  m.api.render(muchos); h = m.html();
  comprobar('una lista larga se corta en 150 y ofrece verla entera', filasDe(h, 'pkAbrir') === 150 && /Ver los 160/.test(h));
  m.api.verTodo();
  comprobar('«ver los 160» los trae todos', filasDe(m.html(), 'pkAbrir') === 160 && !/Ver los 160/.test(m.html()));
  m.api.filtro('nada');
  comprobar('cambiar de filtro vuelve a cortar', filasDe(m.html(), 'pkAbrir') === 150);
  comprobar('un solo período no lleva tendencia', !/Por semana:/.test(m.html()));

  // ── 9. El lunes de cada fecha ─────────────────────────────────────────────
  comprobar('el lunes del martes 10/11 es el 09/11', m.api.lunes('2026-11-10') === '2026-11-09');
  comprobar('el lunes del domingo 15/11 es el 09/11', m.api.lunes('2026-11-15') === '2026-11-09');
  comprobar('el lunes de un lunes es él mismo', m.api.lunes('2026-11-16') === '2026-11-16');
  comprobar('sin fecha no hay lunes', m.api.lunes('') === '' && m.api.lunes('-') === '');

  // ── 10. Con el resultado real del servidor ────────────────────────────────
  const i = process.argv.indexOf('--datos');
  if (i >= 0) {
    const real = JSON.parse(fs.readFileSync(process.argv[i + 1], 'utf8'));
    const r = monitor({ id: '1', rol: 'ADMIN' });
    r.api.render(real.data);
    const R = r.api.vista().agg, k = real.kpis;
    comprobar('real: las líneas no cargadas de la pantalla son las del servidor', R.nada === k['Líneas no cargadas'], R.nada + ' y ' + k['Líneas no cargadas']);
    comprobar('real: las cargadas a medias', R.medias === k['Cargadas a medias']);
    comprobar('real: el % no cargado', Math.abs(Math.round(1000 * R.nada / R.lineas) / 10 - k['% No cargado']) < 1e-9);
    comprobar('real: los packing completos', R.completos + ' de ' + R.cerrados === k['Packing completos'], R.completos + ' de ' + R.cerrados + ' y ' + k['Packing completos']);
    comprobar('real: los facturados a tiempo', R.aTiempo + ' de ' + R.facturados === k['Facturado a tiempo'], R.aTiempo + ' de ' + R.facturados + ' y ' + k['Facturado a tiempo']);
    comprobar('real: el reparto suma los facturados', R.reparto.reduce((s, n) => s + n, 0) === R.facturados);
    comprobar('real: los productos por estado suman el total', ['SIN CONTAR', 'EN CONTEO', 'CUADRO', 'DIFERENCIA', 'SIN DATO'].reduce((s, e) => s + R.listaProd.filter((x) => x.contado === e).length, 0) === R.listaProd.length);
    ['productos', 'packings', 'choferes', 'facturacion'].forEach((vista) => {
      r.api.ir(vista);
      comprobar('real: la vista «' + vista + '» sale limpia', !/undefined|NaN|\[object/.test(r.html()) && r.html().length > 500);
    });
    r.api.filtroFac('sinfactura');
    comprobar('real: la lista de cargado sin factura sale limpia', !/undefined|NaN|\[object/.test(r.html()));
    r.api.ir('productos'); r.api.abrir('producto', 0);
    comprobar('real: la ventana del primer producto sale limpia', !!r.ventana() && !/undefined|NaN|\[object/.test(r.ventana()));
    r.api.abrir('packing', 0);
    comprobar('real: la ventana del primer packing sale limpia', !!r.ventana() && !/undefined|NaN|\[object/.test(r.ventana()));
    r.api.sugeridos();
    console.log('   real: ' + R.lineas + ' líneas · ' + R.nada + ' sin cargar · ' + R.medias + ' a medias · ' + R.cerrados + ' packing cerrados (' + R.completos + ' completos) · ' +
      R.listaProd.length + ' productos · ' + R.listaChof.length + ' choferes · ' + R.facturados + ' pedidos facturados (' + R.aTiempo + ' a tiempo, mediana ' + R.mediana + ') · ' +
      R.tarde.length + ' fuera de plazo · ' + R.sinFactura.length + ' cargados sin factura · ' + R.sinFacturaSinCarga + ' sin factura que no cargaron · sugeridos para conteo: ' +
      Object.keys(r.api.sel()).length);
    console.log('   real, por semana: ' + R.listaSem.map((s) => s.lunes.substring(5) + ' ' + s.noCargado + '% / ' + s.completos + '% / ' + s.aTiempo + '%').join(' · '));
  }

  console.log('\n' + (fallas ? 'FALLARON ' + fallas + ' de ' + comprobaciones : 'banco_render_packing: ' + comprobaciones + ' comprobaciones, todas bien'));
  process.exit(fallas ? 1 : 0);
})().catch((e) => { console.log('FALLA · el banco se cayó: ' + (e && e.stack || e)); process.exit(1); });
