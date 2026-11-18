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
];
