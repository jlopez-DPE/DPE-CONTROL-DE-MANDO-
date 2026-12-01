/**
 * Banco del dibujo del «🔎 Expediente de producto» en el Monitor (WMS - CLON/JS_Monitor.html).
 *
 * `node --check` solo ve la sintaxis: un nombre que no existe o un `const` usado antes de declararse solo aparecen al
 * ejecutar. Este banco saca el bloque de render del Monitor y lo EJECUTA con un `document` de mentira, por todos sus
 * caminos desde el rediseño del 13/11/2026:
 *   - arriba la investigación: la respuesta (Causa confirmada / Causa probable / Sin explicar), las tarjetas, la línea de
 *     conteos con la ventana, lo que se movió (lo probable primero, lo descartado junto), lo revisado y descartado, los
 *     antecedentes y lo que corresponde;
 *   - tocar un conteo, tocar un movimiento, ver todos y ver menos;
 *   - «Ver el detalle técnico» plegado por defecto, y abierto: lo de antes (tarjetas técnicas, narrativa, cierre…);
 *   - sin investigación (un resultado viejo): se dibuja como antes;
 *   - con y sin permiso de moneda, sin datos.
 *
 * Sin --datos usa un caso de mentira que imita la bandeja 2D. Con --datos <archivo.json> usa además el resultado real que
 * deja banco_expediente.js --json (ese archivo lleva nombres: no se comparte).
 *
 *   node pruebas_wms/banco_render_expediente.js [--datos salida.json]
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const MONITOR = path.join(__dirname, '..', 'WMS - CLON', 'JS_Monitor.html');
const fuente = fs.readFileSync(MONITOR, 'utf8');
const INICIO = '// --- RENDERIZADO EXPEDIENTE DE PRODUCTO ---';
const FIN = '// --- RENDERIZADO CONTROL DE AJUSTE DE INVENTARIO';
const a = fuente.indexOf(INICIO), b = fuente.indexOf(FIN);
if (a < 0 || b < a) { console.log('FALLA · no encuentro el bloque de render en JS_Monitor.html'); process.exit(1); }
const bloque = fuente.substring(a, b);

let fallas = 0, comprobaciones = 0;
function comprobar(nombre, ok, detalle) {
  comprobaciones += 1;
  if (!ok) { fallas += 1; console.log('  FALLA · ' + nombre + (detalle ? ' · ' + detalle : '')); }
}

/** Un Monitor de mentira: el contenedor del reporte y las tarjetas de arriba. */
function monitor(usuario) {
  const nodos = {};
  const documento = { getElementById: (id) => (nodos[id] = nodos[id] || { innerHTML: '', innerText: '', value: '' }) };
  const ctx = vm.createContext({
    console, currentUser: usuario, document: documento,
    formatNumber: (n) => Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
    alert: () => {}, confirm: () => false, prompt: () => null
  });
  vm.runInContext(bloque + '\nthis.__exp = { render: renderTablaExpediente, toggle: expedienteToggle, conteo: expedienteVerConteo, mov: expedienteVerMov, ' +
    'todos: expedienteVerTodos, abiertas: () => expedienteAbiertas };', ctx, { filename: 'bloque-expediente' });
  return { api: ctx.__exp, html: () => nodos['reporte-result-container'].innerHTML, kpis: () => (nodos['report-kpis'] || {}).innerHTML };
}

const ADMIN = { id: 1, rol: 'ADMIN', verMoneda: true };
const PISO = { id: 7, rol: 'ALMACEN', verMoneda: false };
const texto = (h) => h.replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'").replace(/&amp;/g, '&').replace(/\s+/g, ' ');

/** Un caso de mentira con la forma que devuelve getReporteExpediente: imita la bandeja 2D del 101. */
function casoBandeja() {
  const linea = [
    ['REC-20261022-0900-001', '2026-10-22 09:00:00', 'REC', 16, 16],
    ['REC-20261029-1000-002', '2026-10-29 10:00:00', 'REC', 93, 94],
    ['RCT-20261029-1100-003', '2026-10-29 11:00:00', 'RCT', 113, 114],
    ['CIC-20261110-0800-004', '2026-11-10 08:00:00', 'CIC', 101, 102],
    ['RCT-20261112-1508-417', '2026-11-12 15:08:00', 'RCT', 96, 97]
  ].map(([conteo, momento, tipo, teorico, fisico]) => ({ conteo, momento, dia: momento.substring(0, 10), tipo, origen: '', raiz: conteo, estado: 'Cerrado', en_curso: false, teorico, fisico, diferencia: fisico - teorico }));
  const mov = (dia, tipo, doc, cantidad, veredicto, porque, extra) => Object.assign({ dia, fecha: dia + ' 10:00:00', tipo, doc, almacen: '101', empresa: 'DPE', cantidad, veredicto, porque, causa: '', quien: '', accion: '', exacta: false }, extra || {});
  const movimientos = [mov('2026-10-22', 'Compra', '10104843', 80, 'Descartado', 'Se registraron 80 y el WMS recibió 80: cuadra.')];
  for (let i = 0; i < 9; i += 1) movimientos.push(mov('2026-10-2' + (3 + (i % 6)), 'Venta', '1010100393' + (10 + i), -2, 'Descartado', 'Lo facturado y lo que salió del inventario coinciden.'));
  movimientos.push(mov('2026-10-28', 'Compra', '10104853', 20, 'Probable', 'Se registraron 20 y el WMS recibió 20, pero el conteo de la recepción dio +1. Se confirma con el conduce del proveedor.',
    { causa: 'llegó mercancía de más con la recepción 10104853 del 28/10 (al contarla dio +1)', quien: 'Compras', accion: 'Pedir el conduce de la OC 10102388 <b>al proveedor</b>.' }));
  movimientos.push(mov('2026-10-27', 'Ajuste', '10102999', 1, 'Revisar', 'Un ajuste de +1 en la ventana, sin motivo.'));
  return {
    kpis: { 'Diferencia': '+1 fardo', 'Apareció': 'entre el 22/10 y el 29/10', 'En el SIC': 'sin ajustar', 'RD$ de la diferencia': 1234.5 },
    resumen: { 'Diferencia': 'recuento del 12/11', 'Apareció': 'entre dos conteos', 'En el SIC': 'el WMS lo cerró con ajuste' },
    kpis_tecnicos: { 'Diferencia del conteo': '+1 fardo', 'Causa principal': 'Entrada sin recepción en el WMS', 'Veredicto': 'Probable' },
    resumen_tecnico: { 'Diferencia del conteo': 'del recuento', 'Causa principal': 'la vieja', 'Veredicto': 'motor anterior' },
    data: [], avisos: [],
    ficha: { codigo: '1235', nombre: 'BANDEJA 2D <prueba> & "comillas"', unidad: 'fardos', clase: 'BANDEJAS' },
    ventana: { desde: '2026-01-01', hasta: '2026-11-13', almacenes: ['101', '102'] },
    familia: { prefijo: '12', articulos: 3, renglones: 40 },
    diferencia: 1,
    veredicto: { veredicto: 'Probable', confianza_declarada: 'Media', confianza_verificada: 'Media', razonamiento: 'la vieja', pruebas: [['de_signo', 'pasa', 'cuadra']] },
    narrativa: { estatus: 'En investigación', clase: 'inv', frase: 'apunta a una entrada sin recepción', cuerpo: 'Cuerpo viejo.' },
    acciones: [],
    investigacion: {
      linea,
      ventana: { desde: { conteo: linea[0].conteo, momento: linea[0].momento, dia: linea[0].dia, diferencia: 0, cuadro: true }, hasta: { conteo: linea[1].conteo, momento: linea[1].momento, dia: linea[1].dia, diferencia: 1, raiz: linea[1].conteo }, racha: 4 },
      movimientos,
      descartado: [{ titulo: 'Doble facturación', texto: 'El 04/11, 10 fardos se facturaron dos veces (101010039432 y 101010039433); se corrigió con la devolución 101070000038. Es posterior a la diferencia.' },
                   { titulo: 'Traslados', texto: 'No hubo traslados en la ventana.' }],
      resumen_descartados: { 'Compra': 1, 'Venta': 9 },
      doble_facturacion: [{ dia: '2026-11-04', docs: ['101010039432', '101010039433'], cantidad: 10, salio: 20, devuelto: 10, de_mas: 0, corregida: true, a_medio: ['101010039432'], fuera_de_ventana: 'después', texto: '' }],
      antecedentes: ['El 12/05 un ajuste de +1 (10102801) citó una compra del mismo proveedor.', 'Las recepciones de este proveedor dieron +1 al contarse 3 veces este año.'],
      acciones: [{ quien: 'Compras', texto: 'Pedir el conduce de la recepción 10104853 al proveedor.' }, { quien: 'Inventario', texto: 'Pasar al SIC el ajuste del recuento RCT-20261112-1508-417.' }],
      en_sic: { estado: 'sin ajustar' },
      respuesta: { frase: 'Sobra 1 fardo', estado: 'probable', etiqueta: 'Causa probable', detalle: 'Apareció entre el 22/10 y el 29/10. Lo más probable: llegó mercancía de más con la recepción 10104853 del 28/10.' }
    }
  };
}

function caso(nombre, res, usuario, comprobaciones) {
  const m = monitor(usuario);
  try {
    m.api.render(res);
    comprobaciones(m, res);
  } catch (e) {
    comprobar(nombre + ': se dibuja sin errores', false, e.stack.split('\n').slice(0, 3).join(' | '));
  }
}

// ── 1. Sin datos ──
caso('sin datos', null, ADMIN, (m) => {
  comprobar('sin datos: pide el código', /Escriba el código del artículo/.test(m.html()));
});

// ── 2. La investigación arriba, el detalle técnico plegado ──
caso('bandeja (admin)', casoBandeja(), ADMIN, (m) => {
  const h = m.html(), t = texto(h);
  comprobar('las tarjetas de arriba del reporte quedan vacías', m.kpis() === '');
  comprobar('la ficha va arriba, con el nombre escapado', /BANDEJA 2D &lt;prueba&gt; &amp; "comillas"/.test(h) && h.indexOf('Expediente de producto') < h.indexOf('Sobra 1 fardo'));
  comprobar('la respuesta en una frase', /Sobra 1 fardo/.test(t));
  comprobar('la etiqueta dice «Causa probable» en ámbar', /bg-amber-100 text-amber-700">Causa probable/.test(h));
  comprobar('el detalle de la respuesta', /Lo más probable: llegó mercancía de más con la recepción 10104853/.test(t));
  const tarjetas = texto(h.substring(h.indexOf('grid grid-cols-2'), h.indexOf('Cuándo apareció')));
  comprobar('las tarjetas nuevas, en su orden', ['Diferencia', 'Apareció', 'En el SIC', 'RD$ de la diferencia'].every((k, i, l) => i === 0 || tarjetas.indexOf(l[i - 1]) < tarjetas.indexOf(k)) &&
    /Diferencia \+1 fardo recuento del 12\/11/.test(tarjetas) && /Apareció entre el 22\/10 y el 29\/10 entre dos conteos/.test(tarjetas), tarjetas);
  comprobar('el admin ve el dinero', /RD\$ 1,234\.50/.test(t));
  comprobar('las tarjetas técnicas no se ven plegado', !/Causa principal/.test(t) && !/Entrada sin recepción en el WMS/.test(t));
  comprobar('la línea: cinco conteos con su día', (h.match(/expedienteVerConteo\(/g) || []).length === 5 && /22\/10/.test(t) && /12\/11/.test(t));
  comprobar('la línea: el que cuadró lleva el visto; los demás, la diferencia', /fa-check/.test(h) && (h.match(/bg-amber-100 text-amber-700">\+1</g) || []).length === 4);
  comprobar('la línea: la ventana va en gris (los dos conteos)', (h.match(/w-16 py-1\.5 rounded-lg bg-slate-100/g) || []).length === 2);
  comprobar('la línea explica la ventana sin tocar nada', /El fondo gris marca la ventana/.test(t));
  comprobar('lo movido: lo probable primero', t.indexOf('Compra 10104853') < t.indexOf('Ajuste 10102999') && t.indexOf('Ajuste 10102999') < t.indexOf('Compra 10104843'));
  comprobar('lo movido: lo descartado se corta y se resume', /Y 6 más que cuadran \(6 venta\): verlos/.test(t), (t.match(/Y \d+ más[^:]*/) || [''])[0]);
  comprobar('lo movido: la cantidad con signo', /Compra 10104853 \+20/.test(t) && /−2/.test(t));
  comprobar('revisado y descartado', /Revisado y descartado/.test(t) && /Doble facturación\. El 04\/11, 10 fardos se facturaron dos veces/.test(t));
  comprobar('antecedentes', /Antecedentes/.test(t) && /citó una compra del mismo proveedor/.test(t));
  comprobar('lo que corresponde, numerado y con quién', /Lo que corresponde/.test(t) && /1 Compras Pedir el conduce/.test(t) && /2 Inventario Pasar al SIC/.test(t));
  comprobar('el botón del detalle técnico, plegado', /Ver el detalle técnico/.test(t) && !/Ocultar el detalle técnico/.test(t));
  comprobar('la investigación no deja HTML de los datos sin escapar', !/<b>al proveedor<\/b>/.test(h));

  // Tocar un conteo.
  m.api.conteo(1);
  let t2 = texto(m.html());
  comprobar('tocar un conteo: dice qué decía el sistema y qué se contó', /29\/10 · conteo de recepción REC-20261029-1000-002 · el sistema decía 93, se contaron 94 · primero con la diferencia/.test(t2), (t2.match(/29\/10 · conteo[^·]*·[^·]*·[^·]*/) || [''])[0]);
  comprobar('tocar un conteo: queda marcado', /ring-2 ring-blue-300/.test(m.html()));
  m.api.conteo(0);
  comprobar('tocar el de inicio: «último que cuadró»', /último que cuadró/.test(texto(m.html())));
  m.api.conteo(0);
  comprobar('tocar otra vez lo suelta', !/ring-2 ring-blue-300/.test(m.html()) && /El fondo gris marca la ventana/.test(texto(m.html())));

  // Tocar un movimiento.
  const iRec = casoBandeja().investigacion.movimientos.findIndex((x) => x.doc === '10104853');
  m.api.mov(iRec);
  t2 = texto(m.html());
  comprobar('tocar un movimiento: el porqué y a quién le toca', /el conteo de la recepción dio \+1/.test(t2) && /Compras: Pedir el conduce de la OC 10102388/.test(t2));
  comprobar('tocar un movimiento: la acción va escapada', /&lt;b&gt;al proveedor&lt;\/b&gt;/.test(m.html()));
  m.api.mov(iRec);
  comprobar('tocar otra vez lo cierra', !/el conteo de la recepción dio \+1/.test(texto(m.html())));

  // Ver todos y ver menos.
  m.api.todos();
  t2 = texto(m.html());
  comprobar('ver todos: salen las doce', (m.html().match(/expedienteVerMov\(/g) || []).length === 12 && /Ver menos/.test(t2) && !/más que cuadran/.test(t2));
  m.api.todos();
  comprobar('ver menos: vuelve el resumen', /Y 6 más que cuadran/.test(texto(m.html())));

  // El detalle técnico.
  m.api.toggle('tecnico');
  t2 = texto(m.html());
  comprobar('detalle técnico abierto: las tarjetas técnicas', /Causa principal/.test(t2) && /Entrada sin recepción en el WMS/.test(t2) && /Ocultar el detalle técnico/.test(t2));
  comprobar('detalle técnico abierto: la narrativa con el dinero de arriba', /Qué se encontró/.test(t2) && /RD\$ 1,234\.50/.test(t2.substring(t2.indexOf('Qué se encontró'))));
  comprobar('detalle técnico abierto: la investigación sigue arriba', t2.indexOf('Sobra 1 fardo') < t2.indexOf('Qué se encontró'));
  m.api.toggle('tecnico');
  comprobar('detalle técnico: se vuelve a plegar', !/Qué se encontró/.test(texto(m.html())));

  // Un render nuevo suelta lo tocado, pero no el pliegue.
  m.api.conteo(2); m.api.todos();
  m.api.render(casoBandeja());
  comprobar('generar otra vez suelta el conteo y «ver todos»', !/ring-2 ring-blue-300/.test(m.html()) && /más que cuadran/.test(texto(m.html())));
});

// ── 3. Sin permiso de moneda ──
const sinDinero = casoBandeja();
sinDinero.kpis['RD$ de la diferencia'] = '🔒';
caso('piso', sinDinero, PISO, (m) => {
  const t = texto(m.html());
  comprobar('sin moneda: el candado, ningún RD$ con cifra', /🔒/.test(t) && !/RD\$ \d/.test(t));
  m.api.toggle('tecnico');
  comprobar('sin moneda y con el detalle abierto: tampoco', !/RD\$ \d/.test(texto(m.html())));
});

// ── 3b. Las ventas con merma del cerco (dirección, 01/12/2026, punto 6c): a quien no ve montos, ni la tabla ni la cuenta ──
const cercoConVentas = (sinVentas) => {
  const r = casoBandeja();
  r.transaccional = { traslados: [], devoluciones: [], packing: [], recepciones: [], rutas: [], existencia_al_conteo: 12,
    ventas: sinVentas ? [] : [{ fecha: '2026-11-03', doc: 'F-VENTA-1', sucursal: '101', codigo: '1235', cantidad: 4, 'RD$ precio': 20, 'RD$ costo': 25, 'RD$ mínimo': 30, estado: 'BAJO COSTO', 'RD$ bajo costo': 20, 'RD$ bajo mínimo': 40 }],
    resumen: Object.assign({ traslados_abiertos: 0, devoluciones_con_bandera: 0, packing_sin_factura: 0, packing_con_sobreventa: 0 }, sinVentas ? {} : { ventas_con_merma: 1, 'RD$ bajo costo': 20, 'RD$ bajo mínimo': 40 }) };
  if (sinVentas) { r.transaccional.sin_ventas = true; r.kpis['RD$ de la diferencia'] = '🔒'; }
  return r;
};
caso('cerco con ventas', cercoConVentas(false), ADMIN, (m) => {
  m.api.toggle('tecnico');          // el cerco ya viene abierto dentro del detalle técnico
  const t = texto(m.html());
  comprobar('con moneda: la ficha «1 ventas con merma» y la tabla con su venta', /1 ventas con merma/.test(t) && /Ventas con merma — bajo costo/.test(t) && /F-VENTA-1/.test(t) && /BAJO COSTO/.test(t));
});
caso('cerco sin ventas', cercoConVentas(true), PISO, (m) => {
  m.api.toggle('tecnico');          // el cerco ya viene abierto dentro del detalle técnico
  const t = texto(m.html());
  comprobar('sin moneda: el cerco se dibuja (traslados y existencia al conteo)', /0 traslados abiertos/.test(t) && /Existencia del sistema al cierre del conteo/.test(t));
  comprobar('sin moneda: ni la ficha ni la tabla de ventas con merma', !/ventas con merma/i.test(t) && !/BAJO COSTO|bajo el precio mínimo/.test(t), (t.match(/.{30}ventas con merma.{30}/i) || [''])[0]);
  comprobar('sin moneda: tampoco «undefined» ni «0 ventas»', !/undefined ventas|0 ventas/.test(t));
});

// ── 4. Las tres etiquetas ──
[['confirmada', 'Causa confirmada', 'bg-emerald-100 text-emerald-700'], ['sin explicar', 'Sin explicar', 'bg-slate-200 text-slate-600'], ['sin diferencia', 'Sin diferencia', 'bg-emerald-50 text-emerald-700']].forEach(([estado, etiqueta, cls]) => {
  const r = casoBandeja();
  r.investigacion.respuesta = { frase: estado === 'sin diferencia' ? 'El último conteo cuadró' : 'Sobra 1 fardo', estado, etiqueta, detalle: 'x' };
  caso(etiqueta, r, ADMIN, (m) => comprobar('la etiqueta «' + etiqueta + '» con su color', new RegExp(cls + '">' + etiqueta).test(m.html())));
});

// ── 5. Sin ventana, sin conteos, sin movimientos ──
const sinVentana = casoBandeja();
Object.assign(sinVentana.investigacion, { ventana: null, movimientos: [], descartado: [], antecedentes: [], acciones: [], resumen_descartados: {} });
sinVentana.investigacion.respuesta = { frase: 'Sobra 1 fardo', estado: 'sin explicar', etiqueta: 'Sin explicar', detalle: 'Ningún conteo marca dónde empezó.' };
caso('sin ventana', sinVentana, ADMIN, (m) => {
  const t = texto(m.html());
  comprobar('sin ventana: lo dice debajo de la línea', /Ningún conteo marca dónde empezó la diferencia/.test(t));
  comprobar('sin ventana: no dibuja la sección de movimientos', !/Lo que se movió/.test(t) && !/Revisado y descartado/.test(t) && !/Lo que corresponde/.test(t));
});
const sinConteos = casoBandeja();
Object.assign(sinConteos.investigacion, { linea: [], ventana: null, movimientos: [] });
caso('sin conteos', sinConteos, ADMIN, (m) => comprobar('sin conteos: lo dice', /El WMS no tiene conteos de este producto en el almacén/.test(texto(m.html()))));
const ventanaVacia = casoBandeja();
ventanaVacia.investigacion.movimientos = [];
caso('ventana vacía', ventanaVacia, ADMIN, (m) => comprobar('ventana sin movimientos: lo dice', /No hubo movimientos del producto en esa ventana/.test(texto(m.html()))));
const sinDesde = casoBandeja();
sinDesde.investigacion.ventana.desde = null;
caso('sin desde', sinDesde, ADMIN, (m) => comprobar('la diferencia desde el primer conteo: solo ese en gris', (m.html().match(/w-16 py-1\.5 rounded-lg bg-slate-100/g) || []).length === 1));

// ── 6. Un resultado sin investigación (como antes del 13/11) ──
const viejo = casoBandeja();
delete viejo.investigacion; delete viejo.kpis_tecnicos; delete viejo.resumen_tecnico;
viejo.kpis = { 'Diferencia del conteo': '+1 fardo', 'Causa principal': 'Entrada sin recepción en el WMS', 'RD$ de la diferencia': 1234.5 };
caso('sin investigación', viejo, ADMIN, (m) => {
  const t = texto(m.html());
  comprobar('sin investigación: se dibuja como antes, todo abierto', /Causa principal/.test(t) && /Qué se encontró/.test(t) && !/detalle técnico/.test(t) && !/Lo que se movió/.test(t));
});

// ── 7. Muchos conteos: la línea muestra los últimos doce, con la ventana dentro ──
const largo = casoBandeja();
const extra = [];
for (let i = 0; i < 20; i += 1) {
  const dia = '2026-0' + (1 + Math.floor(i / 4)) + '-1' + (i % 4);
  extra.push({ conteo: 'CIC-X' + i, momento: dia + ' 08:00:00', dia, tipo: 'CIC', origen: '', raiz: 'CIC-X' + i, estado: 'Cerrado', en_curso: false, teorico: 10, fisico: 10, diferencia: 0 });
}
largo.investigacion.linea = extra.concat(largo.investigacion.linea);
caso('línea larga', largo, ADMIN, (m) => {
  const h = m.html();
  comprobar('línea larga: doce conteos a la vista', (h.match(/expedienteVerConteo\(/g) || []).length === 12);
  comprobar('línea larga: la ventana sigue a la vista', (h.match(/w-16 py-1\.5 rounded-lg bg-slate-100/g) || []).length === 2);
  comprobar('línea larga: el índice del conteo es el de la línea entera', /expedienteVerConteo\(24\)/.test(h) && !/expedienteVerConteo\(0\)/.test(h));
});

// ── 8. Con el resultado real (opcional) ──
const iDatos = process.argv.indexOf('--datos');
if (iDatos > 0) {
  const real = JSON.parse(fs.readFileSync(process.argv[iDatos + 1], 'utf8'));
  [ADMIN, PISO].forEach((u) => caso('real ' + u.rol, real, u, (m) => {
    const t = texto(m.html());
    comprobar('real (' + u.rol + '): la respuesta arriba', t.indexOf(real.investigacion.respuesta.frase) >= 0 && t.indexOf(real.investigacion.respuesta.etiqueta) >= 0);
    comprobar('real (' + u.rol + '): cada movimiento visible tiene su botón', (m.html().match(/expedienteVerMov\(/g) || []).length >= Math.min(real.investigacion.movimientos.length, 1));
    real.investigacion.movimientos.forEach((x, i) => m.api.mov(i));
    m.api.todos();
    (real.investigacion.linea || []).forEach((x, i) => m.api.conteo(i));
    m.api.toggle('tecnico');
    ['cruce', 'hipotesis', 'verificacion', 'cerco', 'saldo', 'familia', 'cruces', 'movimientos', 'conteos'].forEach((k) => m.api.toggle(k));
    comprobar('real (' + u.rol + '): todo abierto se dibuja', /Ocultar el detalle técnico/.test(texto(m.html())));
    if (u === PISO) comprobar('real (piso): ningún RD$ con cifra', !/RD\$ \d/.test(texto(m.html())));
  }));
}

console.log(fallas ? 'FALLARON ' + fallas + ' de ' + comprobaciones : 'banco_render_expediente: ' + comprobaciones + ' comprobaciones, todas bien');
process.exit(fallas ? 1 : 0);
