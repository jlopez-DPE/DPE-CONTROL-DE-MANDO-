// pantallas.js — La lista de fotos del manual. Cada foto dice quién entra, qué contesta el servidor de mentira, qué se hace
// en la pantalla y qué marcas lleva. Las marcas son [expresión, texto, esquina, margen]: la expresión se evalúa en la página con
// dos ayudas, q(selector) = los elementos visibles, y txt(texto, raíz) = el elemento más interno que contiene ese texto.
// La esquina dice dónde va el número ('tl' arriba-izquierda, que es lo normal; 'tr', 'tc', 'bl', 'br', 'bc'): se elige la que NO
// tape lo que se señala. El margen (píxeles) agranda el recuadro de las cosas pequeñas para que el número quede fuera.
//
// Todo es inventado: las personas, los proveedores y las cantidades. Los productos son del catálogo.
// La fecha de las fotos es fija: lunes 19/10/2026.
'use strict';

// El usuario de las fotos de almacén (con dos almacenes, como quien trabaja el edificio del 101 y el 102).
const ALMACEN = { id: '15', name: 'Persona De Prueba', almacenes: ['101', '102'], rol: 'ALMACEN', vistas: ['recepcion', 'ciclico', 'conteo', 'monitor', 'logistica'] };

const TAREAS = [
  { id: 'REC-20261019-0815-204', fecha: '2026-10-19 08:15', referencia: 'REC - PROVEEDOR DE PRUEBA SRL - 19/10', itemsCount: 6, estado: 'Abierto', tipo: 'Recepcion', horasAbierto: 0 },
  { id: 'CIC-20261019-0830-101', fecha: '2026-10-19 08:30', referencia: 'CONTEO TAPAS', itemsCount: 5, estado: 'Conteo Iniciado', tipo: 'Ciclico', horasAbierto: 0 },
  { id: 'CIC-20261016-0410-101', fecha: '2026-10-16 04:10', referencia: 'CONTEO VASOS', itemsCount: 12, estado: 'Abierto', tipo: 'Ciclico', horasAbierto: 76 },
  { id: 'RCT-20261017-0605-417', fecha: '2026-10-17 06:05', referencia: 'Recuento de CIC-20261015-0900', itemsCount: 2, estado: 'En Recuento', tipo: 'Recuento', horasAbierto: 50 },
  { id: 'CIC-20261014-0900-101', fecha: '2026-10-14 09:00', referencia: 'CONTEO BANDEJAS', itemsCount: 8, estado: 'Cerrado', tipo: 'Ciclico', horasAbierto: null },
  { id: 'RCT-20261013-1500-220', fecha: '2026-10-13 15:00', referencia: 'Recuento de CIC-20261012-1000', itemsCount: 3, estado: 'Cerrado con Ajuste', tipo: 'Recuento', horasAbierto: null },
  { id: 'CIC-20261008-0800-101', fecha: '2026-10-08 08:00', referencia: 'CONTEO CUCHARAS', itemsCount: 4, estado: 'Cancelado - No Cumplimiento', tipo: 'Ciclico', horasAbierto: null },
];

const CONTEO = [
  { detalleId: 'd1', descripcion: 'TAPAS PET C/R LION (PL12H16) 10X100 PF - CAJAS', articuloId: '001018020016', umb: 'CAJAS', conteoUnidades: '12', totalMaster: 12,
    dependientes: [{ descripcion: 'TAPAS PET C/R LION (PL12H16) 10X100 PF - PAQUETES', factor: 0.1, umb: 'PAQUETES', conteo: '' }] },
  { detalleId: 'd2', descripcion: 'TAPAS PET S/R LION (PL12H16) 10X100 PF - FARDOS', articuloId: '001018020014', umb: 'FARDOS', conteoUnidades: '3', totalMaster: 3.8,
    dependientes: [{ descripcion: 'TAPAS PET S/R LION (PL12H16) 10X100 PF - PAQUETES', factor: 0.1, umb: 'PAQUETES', conteo: '8' }] },
  { detalleId: 'd3', descripcion: 'TAPAS #12 10X100 PF - CAJAS', articuloId: '1629', umb: 'CAJAS', conteoUnidades: '150', totalMaster: 150, dependientes: [] },
  { detalleId: 'd4', descripcion: 'TAPAS #16 10X100 PF - CAJAS', articuloId: '1631', umb: 'CAJAS', conteoUnidades: '', totalMaster: 0, dependientes: [] },
  { detalleId: 'd5', descripcion: 'TAPAS DOMO C/H LION (PD640)(DLR640) 10/100 CAJAS', articuloId: '001018020028', umb: 'CAJAS', conteoUnidades: '', totalMaster: 0, dependientes: [] },
];

// Recepción: un proveedor inventado con dos órdenes de compra inventadas (los productos son del catálogo).
const PROVEEDORES = [{ id: '100412', nombre: 'PROVEEDOR DE PRUEBA SRL' }, { id: '100518', nombre: 'OTRO PROVEEDOR DE PRUEBA SRL' }];
const ORDENES = [
  { ordenId: '20418', referencia: 'REPOSICION TAPAS', fecha: '2026-10-16', tipo: 'PO', articuloId: '001018020016', descripcion: 'TAPAS PET C/R LION (PL12H16) 10X100 PF - CAJAS', pendiente: 40 },
  { ordenId: '20418', referencia: 'REPOSICION TAPAS', fecha: '2026-10-16', tipo: 'PO', articuloId: '001018020014', descripcion: 'TAPAS PET S/R LION (PL12H16) 10X100 PF - FARDOS', pendiente: 25 },
  { ordenId: '20418', referencia: 'REPOSICION TAPAS', fecha: '2026-10-16', tipo: 'PO', articuloId: '1629', descripcion: 'TAPAS #12 10X100 PF - CAJAS', pendiente: 150 },
  { ordenId: '20431', referencia: 'PEDIDO DOMOS', fecha: '2026-10-18', tipo: 'PO', articuloId: '001018020028', descripcion: 'TAPAS DOMO C/H LION (PD640)(DLR640) 10/100 CAJAS', pendiente: 30 },
];
// La pantalla de recepción de siempre. En el clon vive dentro de la pestaña «Recepción sin turno» (los turnos de llegada no
// están en el original): para la foto se quitan las pestañas y queda la pantalla tal como se ve en el original.
const ABRIR_RECEPCION = "nav('recepcion'); document.getElementById('nav-recepcion').classList.add('nav-active');" +
  " const pestanas = document.getElementById('rec-tab-btn-cola');" +
  " if (pestanas) { pestanas.parentElement.remove(); document.getElementById('rec-tab-cola').remove(); document.getElementById('rec-tab-diferencias').remove(); document.getElementById('rec-tab-manual').classList.remove('hidden'); }" +
  " const prov = document.getElementById('inputProvRec'); prov.value = 'PROVEEDOR DE PRUEBA SRL'; prov.dataset.id = '100412'; document.getElementById('btnCargarOrdenes').disabled = false;" +
  " await cargarOrdenes(); document.querySelector('.chk-rec').checked = true; calcSelRec();";
const RESPUESTAS_RECEPCION = { getProveedoresCache: PROVEEDORES, getOrdenesPendientes: ORDENES, getProductosProveedor: [] };

// Conteo cíclico: lo que devuelve buscar «TAPAS» (línea y clase como están en el catálogo).
const TAPA = (articuloId, descripcion, umb) => ({ articuloId, descripcion, umb, linea: 'PLASTIFAR', clase: 'TAPAS DESECHABLES', activo: true, esMaster: true });
const CATALOGO = { fuente: 'VIVO', total: 1643, actualizado: '19/10/2026 08:30', items: [
  TAPA('001018020016', 'TAPAS PET C/R LION (PL12H16) 10X100 PF - CAJAS', 'CAJAS'),
  TAPA('001018020014', 'TAPAS PET S/R LION (PL12H16) 10X100 PF - FARDOS', 'FARDOS'),
  TAPA('1629', 'TAPAS #12 10X100 PF - CAJAS', 'CAJAS'),
  TAPA('1631', 'TAPAS #16 10X100 PF - CAJAS', 'CAJAS'),
  TAPA('001018020028', 'TAPAS DOMO C/H LION (PD640)(DLR640) 10/100 CAJAS', 'CAJAS'),
] };

// Quien cierra las recepciones por Compras (inventado).
const COMPRAS = { id: '21', name: 'Persona De Compras', almacenes: ['101', '102'], rol: 'COMPRAS', vistas: ['dashboard', 'monitor', 'logistica'] };

// El reporte de discrepancias que sale al finalizar un conteo que no cuadra. Cantidades y costos de mentira (costo 100 en todo).
const DIFERENCIAS = { esPrimerConteo: true, numReenvios: 0, items: [
  { articuloId: '001018020016', descripcion: 'TAPAS PET C/R LION (PL12H16) 10X100 PF - CAJAS', tieneDiferencia: true, teorico: 13, fisico: 12, diferencia: -1, diferenciaAnterior: null, costoUnitario: 100, impactoFinanciero: -100 },
  { articuloId: '001018020014', descripcion: 'TAPAS PET S/R LION (PL12H16) 10X100 PF - FARDOS', tieneDiferencia: true, teorico: 4, fisico: 3.8, diferencia: -0.2, diferenciaAnterior: null, costoUnitario: 100, impactoFinanciero: -20 },
  { articuloId: '1629', descripcion: 'TAPAS #12 10X100 PF - CAJAS', tieneDiferencia: false, teorico: 150, fisico: 150, diferencia: 0, diferenciaAnterior: null, costoUnitario: 100, impactoFinanciero: 0 },
  { articuloId: '1631', descripcion: 'TAPAS #16 10X100 PF - CAJAS', tieneDiferencia: true, teorico: 80, fisico: 82, diferencia: 2, diferenciaAnterior: null, costoUnitario: 100, impactoFinanciero: 200 },
] };
const ABRIR_CONTEO = "nav('ejecucion'); document.getElementById('nav-conteo').classList.add('nav-active'); await cargarDatosEjecucion('CIC-20261019-0830-101', 'CONTEO TAPAS', 'Conteo Iniciado', false);";

// Logística & Cierre: una recepción con lo del camión ya anotado (placa, chofer y factura inventados).
const REC_LOGISTICA = [{ id: 'REC-20261019-0815-204', ref: 'REC - PROVEEDOR DE PRUEBA SRL - 19/10', estado: 'Cerrado', almacen: '101', tieneTransporte: true, docsCount: 1,
  transporteRaw: JSON.stringify({ placa: 'L000000', chofer: 'Chofer De Prueba', docs: ['FACTURA B0100000155'] }), horaLlegada: '08:15', horaSalida: '09:40' }];
const DETALLE_LOGISTICA = { items: [
  { articuloId: '001018020016', descripcion: 'TAPAS PET C/R LION (PL12H16) 10X100 PF - CAJAS', esperado: 40, recibido: 40, averiado: 0, auditado: 40 },
  { articuloId: '001018020014', descripcion: 'TAPAS PET S/R LION (PL12H16) 10X100 PF - FARDOS', esperado: 25, recibido: 25, averiado: 2, auditado: 25 },
  { articuloId: '1629', descripcion: 'TAPAS #12 10X100 PF - CAJAS', esperado: 150, recibido: 148, averiado: 0, auditado: 148 },
] };
const RESPUESTAS_LOGISTICA = { getRecepcionesPendientesLogistica: REC_LOGISTICA, obtenerDetalleCierreLogistico: DETALLE_LOGISTICA };
const ABRIR_LOGISTICA = "nav('logistica'); document.getElementById('nav-logistica').classList.add('nav-active'); await cargarTareasLogistica();" +
  " document.getElementById('selectTareaLog').selectedIndex = 1; await cargarDetalleLogistica();";

const ABRIR_TAREAS = "nav('conteo'); await cargarMisTareas(); document.getElementById('nav-conteo').classList.add('nav-active');";

module.exports = [
  // ── Conoce la pantalla: el WMS entero, con el menú ──────────────────────────────────────────────────────────────
  { id: 'pantalla', titulo: 'La pantalla del WMS', usuario: ALMACEN, respuestas: { obtenerMisConteos: TAREAS }, arranque: ABRIR_TAREAS,
    ancho: 1240, alto: 800,
    marcas: [
      ['q("#globalSucursal")[0].parentElement', 'El Almacén Activo: en cuál estás trabajando. Si tienes más de uno, se cambia aquí.', 'tr'],
      ['q("#menu-operaciones")[0]', 'El trabajo de piso: Recepción, Conteo Cíclico y Mis Tareas.', 'tr'],
      ['q("#menu-admin")[0]', 'Los reportes (Monitor) y el cierre de las recepciones (Logística).', 'tr'],
      ['q("#nav-manual")[0]', 'Este manual.', 'tr'],
      ['q("#userName")[0].parentElement.parentElement', 'Tu usuario. Lo que haces queda a tu nombre.'],
      ['q("#sidebar button[title=\'Cerrar Sesión\']")[0]','Cerrar sesión, al terminar tu turno.', 'tr'],
      ['q("#view-conteo")[0]', 'La zona de trabajo: aquí aparece la pantalla que elijas en el menú.', 'tc'],
    ] },

  // ── Mis tareas: las cuatro columnas ─────────────────────────────────────────────────────────────────────────────
  { id: 'tareas', titulo: 'Mis Tareas', usuario: ALMACEN, respuestas: { obtenerMisConteos: TAREAS }, arranque: ABRIR_TAREAS,
    ancho: 1300, alto: 660, recorte: 'q("main")[0]',
    marcas: [
      ['q("#tareas-almacen-label")[0]', 'De qué almacén son las tareas pendientes que estás viendo.'],
      ['q("#col-recepciones")[0].parentElement', 'Recepciones: mercancía que llegó y hay que contar.', 'bc'],
      ['q("#col-ciclicos")[0].parentElement', 'Cíclicos: conteos de inventario que te asignaron.', 'bc'],
      ['q("#col-recuentos")[0].parentElement', 'Recuentos: algo no cuadró y hay que contarlo otra vez.', 'bc'],
      ['q("#col-finalizados")[0].parentElement', 'Finalizados: lo que ya se cerró. Se abre para mirarlo, no para cambiarlo. Con los botones de arriba eliges de qué fechas verlos.', 'bc'],
      ['q("#view-conteo button[title=\'Actualizar Lista\']")[0]','Actualizar la lista.', 'tl', 2],
    ] },

  // ── Una tarea de cerca: recorte a una columna, para que se lea ───────────────────────────────────────────────────
  { id: 'tarea', titulo: 'Una tarea', usuario: ALMACEN, respuestas: { obtenerMisConteos: TAREAS }, arranque: ABRIR_TAREAS,
    ancho: 1300, alto: 540, escala: 2.2, recorte: 'q("#col-ciclicos")[0].parentElement',
    marcas: [
      ['q("#col-ciclicos > div")[0]', 'Una tarea, con su número y su nombre. Tócala para abrirla.', 'tl', 3],
      ['txt("5 items", q("#col-ciclicos > div")[0])', 'Cuántos productos trae.', 'bl', 5],
      ['txt("Conteo Iniciado", q("#col-ciclicos > div")[0])', 'En qué va. «Abierto»: falta imprimir la hoja. «Conteo Iniciado»: ya puedes contar.', 'br', 5],
      ['txt("76h", q("#col-ciclicos")[0])', 'Lleva más de 3 días abierta. A los 5 días el WMS la cancela sola.', 'tr', 5],
    ] },

  // ── Contar una tarea: recorte a la zona de trabajo, para que se lea también en un celular ───────────────────────
  { id: 'conteo', titulo: 'Contar una tarea', usuario: ALMACEN,
    respuestas: { obtenerMisConteos: TAREAS, getEstadoLogistico: '', getHeaderInfoRapido: { tipo: 'Ciclico' }, obtenerDetalleConteo: CONTEO },
    arranque: "nav('ejecucion'); document.getElementById('nav-conteo').classList.add('nav-active'); await cargarDatosEjecucion('CIC-20261019-0830-101', 'CONTEO TAPAS', 'Conteo Iniciado', false);",
    ancho: 1080, alto: 640, recorte: 'q("main")[0]',
    marcas: [
      ['q("#exec-ref")[0].parentElement', 'El conteo que estás haciendo. «Conteo Iniciado»: la hoja ya se imprimió y puedes contar.', 'tr'],
      ['q("#btn-print-res")[0].parentElement', 'La hoja para contar. Se imprime una sola vez; por eso aquí ya está apagada.', 'bl'],
      ['q("#exec-list > div")[1].querySelector(".col-span-2 span")', 'La unidad del producto: aquí, FARDOS.'],
      ['q("#exec-list .master-input")[1]', 'Arriba: los fardos o cajas COMPLETOS.'],
      ['q("#exec-list .child-input")[1]', 'Abajo: los paquetes sueltos, en su propio renglón.'],
      ['q("#exec-list .total-cell")[1]', 'El total ya convertido: 3 fardos y 8 paquetes son 3.8.'],
      ['q("#btn-finalizar")[0]', 'Cuando terminaste de contar todo.', 'bl'],
    ] },

  // ── Recibir mercancía: el proveedor, sus órdenes y la que llegó ──────────────────────────────────────────────────
  { id: 'recepcion', titulo: 'Recepción de Mercancía', usuario: ALMACEN, respuestas: RESPUESTAS_RECEPCION, arranque: ABRIR_RECEPCION,
    ancho: 1180, alto: 600, recorte: 'q("main")[0]',
    marcas: [
      ['q("#inputProvRec")[0]', 'El proveedor. Escribe parte de su nombre y elígelo de la lista.', 'bc'],
      ['q("#btnCargarOrdenes")[0]', 'Trae las órdenes de compra pendientes de ese proveedor.', 'tr'],
      ['q(".chk-rec")[0]', 'Marca la orden que llegó. Si el camión trae varias, márcalas todas.', 'tl', 12],
      ['q("#tablaRecepcionBody tr")[0].children[4].querySelector("span")', 'Cuántos productos de esa orden faltan por llegar.', 'tr', 5],
      ['q("#btnProcesarRec")[0]', 'Procesar: pasa a confirmar lo que vas a recibir. El número dice cuántas órdenes marcaste.', 'tl'],
    ] },

  // ── La ventana que confirma lo que se va a recibir ───────────────────────────────────────────────────────────────
  { id: 'recepcion_confirmar', titulo: 'Confirmar lo que se recibe', usuario: ALMACEN, respuestas: RESPUESTAS_RECEPCION,
    arranque: ABRIR_RECEPCION + " abrirModalPreRecepcion(); agregarExtra({ articuloId: '1631', descripcion: 'TAPAS #16 10X100 PF - CAJAS' });",
    ancho: 1180, alto: 600, recorte: 'q("#modalPreRecepcion > div")[0]',
    marcas: [
      ['q("#inputExtra")[0]', 'Si llegó un producto que no está en la orden, búscalo aquí y agrégalo.', 'tr'],
      ['q("#listaPreRecepcion tr")[0].children[0].querySelector("span")', 'La etiqueta. EXTRA: lo agregaste tú. PO: viene de la orden de compra.', 'tr', 10],
      ['q("#listaPreRecepcion tr")[1].children[3]', 'Lo que se espera de ese producto según la orden.'],
      ['q("#listaPreRecepcion tr")[3].querySelector("button")', 'La papelera quita el producto de la lista.', 'bl', 9],
      ['txt("Crear Tarea (REC)", q("#modalPreRecepcion")[0])', 'Crea la tarea. Aparece en Mis Tareas, en la columna Recepciones.', 'tl'],
    ] },

  // ── Crear un conteo cíclico ──────────────────────────────────────────────────────────────────────────────────────
  { id: 'ciclico', titulo: 'Conteo Cíclico', usuario: ALMACEN,
    respuestas: { getFiltrosDisponibles: [{ linea: 'PLASTIFAR', clase: 'TAPAS DESECHABLES' }], buscarProductosAvanzadoEx: CATALOGO },
    arranque: "nav('ciclico'); document.getElementById('nav-ciclico').classList.add('nav-active'); document.getElementById('filtroTexto').value = 'TAPAS';" +
      " await buscarProductosCiclico(); [0, 1, 3].forEach(function (i) { const c = document.querySelectorAll('.chk-cic')[i]; c.checked = true; toggleSelCic(c); });",
    ancho: 1180, alto: 780, recorte: 'q("main")[0]',
    marcas: [
      ['q("#tab-cic-manual")[0].parentElement', 'Tres formas de crear un conteo. La de todos los días es «Manual».', 'tr'],
      ['q("#filtroLinea")[0].parentElement.parentElement', 'Busca por línea, por clase, o escribiendo parte del nombre o del código.', 'tr'],
      ['txt("Buscar Productos", q("#panel-cic-manual")[0])', 'Trae los productos que cumplen lo que pediste.'],
      ['q(".chk-cic")[0]', 'Marca cada producto que se va a contar.', 'tl', 12],
      ['q("#icon-sort")[0].parentElement.parentElement', 'Ordenar la lista, marcar todos los resultados o quitar las marcas.', 'tr', 10],
      ['q("#count-sel-cic")[0].parentElement', 'Cuántos productos llevas marcados.', 'tr', 13],
      ['txt("Crear Tarea", q("#bar-ciclico")[0])', 'Crea la tarea. Te pide un nombre para el conteo.', 'tl'],
    ] },

  // ── Entrar y salir: la pantalla de entrada (no se entra) ─────────────────────────────────────────────────────────
  { id: 'entrar', titulo: 'La entrada del WMS', usuario: ALMACEN, sinEntrar: true, respuestas: {}, arranque: '',
    ancho: 1180, alto: 640,
    marcas: [
      ['q("#user")[0]', 'Tu usuario o tu correo.', 'tr'],
      ['q("#pass")[0]', 'Tu clave.', 'bl'],
      ['q("#loginVer")[0]', 'Mostrar: enseña la clave, para revisar lo que escribiste.', 'tr', 6],
      ['q("#loginBtn")[0]', 'Entrar.', 'tr'],
    ] },

  // ── Cuando no cuadra: el reporte de discrepancias que sale al finalizar ──────────────────────────────────────────
  { id: 'discrepancias', titulo: 'Reporte de Discrepancias', usuario: ALMACEN,
    respuestas: { obtenerMisConteos: TAREAS, getEstadoLogistico: '', getHeaderInfoRapido: { tipo: 'Ciclico' }, obtenerDetalleConteo: CONTEO },
    arranque: ABRIR_CONTEO + " currentTaskStatus = 'Conteo Iniciado'; mostrarModalDiferenciasAvanzado(" + JSON.stringify(DIFERENCIAS) + "); document.querySelector('.chk-diff').checked = true;",
    ancho: 1240, alto: 560, recorte: 'q("#modalDiff > div")[0]',
    marcas: [
      ['q("#diff-subtitle")[0]', 'Dice si es el primer conteo o un recuento.', 'tr', 6],
      ['txt("Teórico", q("#table-diff-report thead")[0])', 'Teórico: lo que dice el SIC que hay.', 'tl'],
      ['txt("Físico", q("#table-diff-report thead")[0])', 'Físico: lo que tú contaste.', 'tl'],
      ['q("#bodyDiff tr")[0].children[6]', 'La diferencia. En rojo, lo que no cuadra.', 'bl'],
      ['q(".chk-diff")[0]', 'Marca lo que quieres volver a contar.', 'tl', 12],
      ['q("#btn-recuento")[0]', 'Manda a recontar solo lo que marcaste.', 'tl'],
      ['q("#btn-ajustar")[0]', 'Cierra el conteo y deja las diferencias como ajuste.', 'tr'],
    ] },

  // ── Logística & Cierre: la parte de Almacén, arriba (la recepción, el camión y los documentos) ───────────────────
  { id: 'logistica', titulo: 'Centro de Recepción & Cierre', usuario: ALMACEN, respuestas: RESPUESTAS_LOGISTICA, arranque: ABRIR_LOGISTICA,
    ancho: 1280, alto: 845, recorte: 'q("main")[0]',
    marcas: [
      ['q("#selectTareaLog")[0]', 'La recepción que vas a cerrar. Con ⏳ falta lo del camión; con 🚚 ya lo tiene.', 'tr'],
      ['q("#logLlegada")[0].closest(".grid")', 'Lo del camión: hora de llegada y de salida, placa y chofer.', 'tr'],
      ['txt("Adjuntar", q("#container-zona-almacen")[0])', 'Fotos o PDF de la factura y de la mercancía.', 'tr', 6],
      ['q("#newDocRef")[0]', 'El número de cada factura o conduce que trajo el camión.', 'tr'],
    ] },

  // ── Logística & Cierre: la parte de Almacén, abajo (lo que se recibió de verdad) ─────────────────────────────────
  // La tarjeta se estira hasta el final de la página y deja el botón Guardar muy abajo: la ventana se corta justo después
  // de la tabla (la foto es la parte de arriba de la tarjeta) y el botón se explica en los pasos.
  { id: 'logistica_recibido', titulo: 'Recepción Física', usuario: ALMACEN, respuestas: RESPUESTAS_LOGISTICA, arranque: ABRIR_LOGISTICA,
    ancho: 1280, alto: 1270, recorte: 'q("#tbody-resumen-log")[0].closest("table").parentElement.parentElement',
    marcas: [
      ['txt("OC (Esp)", q("#tbody-resumen-log")[0].closest("table"))', 'Lo que decía la orden de compra.', 'tl'],
      ['q("#tbody-resumen-log .inp-qty")[4]', 'Lo que de verdad se bajó del camión. El número pequeño dice cuánto falta o sobra contra la orden.', 'bl'],
      ['q("#tbody-resumen-log input[type=checkbox]")[1]', 'Si algo llegó dañado, marca la casilla y escribe cuántos al lado.', 'tl', 12],
      ['q("#top-total-recibido")[0].parentElement', 'El total recibido de toda la recepción.', 'tl', 4],
      ['q("#top-total-averia")[0].parentElement', 'El total que llegó dañado.', 'tr', 4],
    ] },

  // ── Logística & Cierre: la parte de Compras. La zona se estira y deja un hueco grande entre el documento y el botón:
  //    van dos fotos pequeñas, la de arriba (el documento con su entrada) y la de abajo (el total y el cierre). ────────
  { id: 'cierre_compras', titulo: 'Cierre Administrativo (SIC)', usuario: COMPRAS, respuestas: RESPUESTAS_LOGISTICA, arranque: ABRIR_LOGISTICA + " document.querySelector('.erp-entry-input').value = '10199001'; validarCierre();",
    ancho: 1280, alto: 456, escala: 2, recorte: 'q("#container-zona-compras")[0]',
    marcas: [
      ['q("#tbody-conciliacion td div")[0]', 'El documento que anotó Almacén.', 'tr', 6],
      ['q(".erp-entry-input")[0]', 'El número de la entrada que hiciste en el SIC para ese documento.', 'bl'],
      ['q("#tbody-conciliacion label")[0]', 'Para adjuntar la entrada del SIC, en PDF o en foto.', 'tr', 4],
    ] },
  { id: 'cierre_compras_boton', titulo: 'Cerrar la recepción', usuario: COMPRAS, respuestas: RESPUESTAS_LOGISTICA, arranque: ABRIR_LOGISTICA + " document.querySelector('.erp-entry-input').value = '10199001'; validarCierre();",
    ancho: 1280, alto: 1360, escala: 2, recorte: 'q("#btn-cierre-final")[0].parentElement',
    marcas: [
      ['q("#lbl-total-recibido-final")[0].parentElement', 'El total que recibió Almacén.', 'tr', 3],
      ['q("#btn-cierre-final")[0]', 'Se enciende cuando cada documento tiene su entrada.', 'bl'],
    ] },

  // ── Monitor: el centro de reportes ───────────────────────────────────────────────────────────────────────────────
  { id: 'monitor', titulo: 'Monitor Global', usuario: COMPRAS, respuestas: {},
    arranque: "nav('monitor'); document.getElementById('nav-monitor').classList.add('nav-active'); await new Promise(function (r) { setTimeout(r, 300); }); switchTab('reportes');",
    ancho: 1280, alto: 660, recorte: 'q("main")[0]',
    marcas: [
      ['q("#tab-operaciones")[0].parentElement', 'Las cuatro partes del Monitor. Los reportes están en la última.', 'tr'],
      ['q("#repo-type")[0]', 'El reporte que quieres ver.', 'bc'],
      ['q("#repo-start")[0]', 'Desde qué fecha.', 'tl'],
      ['q("#repo-end")[0]', 'Hasta qué fecha.', 'tr'],
      ['q("#repo-sucursal")[0]', 'De cuál almacén.', 'bl'],
      ['txt("Generar", q("#content-reportes")[0])', 'Trae el reporte.', 'tl'],
      ['q("#btn-export-menu")[0]', 'Para sacarlo a Excel o mandarlo en PDF.', 'tr', 4],
      ['q("#reporte-result-container")[0]', 'Aquí sale el resultado.', 'tc'],
    ] },
];
