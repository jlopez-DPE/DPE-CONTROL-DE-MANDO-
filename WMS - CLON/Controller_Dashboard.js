/**
 * ============================================================================
 * WMS UNIFIED V16.14 - CONTROLADOR DE DASHBOARD Y MONITOR (Controller_Dashboard.gs)
 * ============================================================================
 * Responsabilidad: KPIs, Gráficas, Monitor Gantt y Lista "Mis Tareas".
 *
 * CACHE 3×/DÍA (Prioridad 6):
 *   El Dashboard usa CacheService para devolver datos precalculados.
 *   Triggers programados en Apps Script Editor a las 11:00, 15:00 y 19:00
 *   ejecutan triggerRefreshDashboardCache() que fuerza el recálculo.
 *   TTL del caché: 4 horas (14 400 s).
 */

const DASHBOARD_CACHE_KEY = 'WMS_DASHBOARD_KPI_V16_14';
const DASHBOARD_CACHE_TTL = 14400; // 4 horas en segundos

/**
 * Punto de entrada principal del Dashboard.
 * Devuelve datos cacheados si están vigentes; si no, los calcula y cachea.
 */
function getDashboardKPIs_() {
  const cache  = CacheService.getScriptCache();
  const cached = cache.get(DASHBOARD_CACHE_KEY);
  if (cached) {
    try { return JSON.parse(cached); } catch(e) { /* cache corrupto → recalcular */ }
  }
  return _computeAndCacheDashboard_();
}

/**
 * Fuerza el recálculo y actualiza el caché.
 * Llamado por el trigger de 11:00 / 15:00 / 19:00.
 */
function triggerRefreshDashboardCache() {
  try {
    _computeAndCacheDashboard_();
    Logger.log('[Dashboard] Caché actualizado: ' + new Date());
  } catch(e) {
    Logger.log('[Dashboard] Error actualizando caché: ' + e.message);
  }
}

/**
 * Cálculo completo de KPIs + caché.
 * KPIs expandidos (Prioridad 6):
 *   - Conteos Hoy · Recepciones Hoy · ERI Global · Tareas Activas
 *   - Items contados esta semana · Tasa de cumplimiento (30d) · Sucursal más activa
 *   - Tendencia 4 semanas ISO
 */
function _computeAndCacheDashboard_() {
  const shH = getWmsSheet_().getSheetByName('WMS_Conteos_Header');
  const shD = getWmsSheet_().getSheetByName('WMS_Conteos_Detalle');
  if (!shH || shH.getLastRow() <= 1) return { kpis: {}, tareasPorEstado: [], tendencia: [], _cachedAt: null };

  const dataH = shH.getDataRange().getDisplayValues().slice(1);
  const dataD = shD && shD.getLastRow() > 1 ? shD.getDataRange().getValues().slice(1) : [];

  const tz  = Session.getScriptTimeZone();
  const now = new Date();
  const hoy = Utilities.formatDate(now, tz, 'yyyy-MM-dd');

  // ── Métricas de detalle por conteo ──────────────────────────────────────
  const metrics = {};
  dataD.forEach(function(r) {
    const cid = String(r[1]).trim();
    if (!metrics[cid]) metrics[cid] = { total: 0, contados: 0, diff: 0 };
    metrics[cid].total++;
    const fisico = parseFloat(r[12] || 0);
    if ((r[9] !== '' && r[9] != null) || fisico > 0) metrics[cid].contados++;
    if (Math.abs((parseFloat(r[6]) || 0) - fisico) > 0.01) metrics[cid].diff++;
  });

  const ESTADOS_CERRADOS_DASH = new Set([
    'Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Cancelado',
    'Cancelado - No Cumplimiento', 'Exportado ERP', 'Completado', 'Ajustado'
  ]);
  const ESTADOS_ACTIVOS = new Set(['Abierto', 'En Recuento', 'Alta', 'Recuento', 'Conteo Iniciado']);

  // ── ISO week helper ──────────────────────────────────────────────────────
  function isoWeek(d) {
    const dt = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    const day = dt.getUTCDay() || 7;
    dt.setUTCDate(dt.getUTCDate() + 4 - day);
    const jan1 = new Date(Date.UTC(dt.getUTCFullYear(), 0, 1));
    return { w: Math.ceil(((dt - jan1) / 86400000 + 1) / 7), y: dt.getUTCFullYear() };
  }
  const semanaActual = isoWeek(now);

  // ── Acumuladores ────────────────────────────────────────────────────────
  let conteosHoy = 0, recepcionesHoy = 0, tareasActivas = 0;
  let itemsSemana = 0;
  let sumaERI = 0, cntERI = 0;
  let finalizados30 = 0, cancelados30 = 0;
  const almacenCount = {};
  const estadosMap = {};
  const semanas = {};   // key: "YYYY-W##" → { total, finalizados }

  const limite30 = new Date(now.getTime() - 30 * 24 * 3600000);

  dataH.forEach(function(r) {
    const id  = String(r[0]).trim();
    const est = String(r[5]).trim();
    const alm = String(r[4]).trim();
    const tipo = String(r[2]).trim();

    // Fecha de creación
    const fechaStr = String(r[1] || '').split(' ')[0];
    const fecha = r[1] ? new Date(r[1]) : null;

    // ── Conteos / Recepciones del día ──
    if (fechaStr === hoy) {
      if (tipo === 'Recepcion') recepcionesHoy++;
      else conteosHoy++;
    }

    // ── Activas ──
    if (ESTADOS_ACTIVOS.has(est)) {
      tareasActivas++;
      if (alm) almacenCount[alm] = (almacenCount[alm] || 0) + 1;
    }

    // ── Distribución por estado ──
    estadosMap[est] = (estadosMap[est] || 0) + 1;

    // ── ERI (solo tareas cerradas con métricas) ──
    const m = metrics[id];
    if (m && m.total > 0 && ESTADOS_CERRADOS_DASH.has(est)) {
      const eri = (m.total - m.diff) / m.total * 100;
      sumaERI += eri; cntERI++;
    }

    // ── Items contados esta semana ISO ──
    if (fecha) {
      const ws = isoWeek(fecha);
      if (ws.w === semanaActual.w && ws.y === semanaActual.y && m) {
        itemsSemana += m.contados;
      }

      // ── Tasa cumplimiento últimos 30d ──
      if (ESTADOS_CERRADOS_DASH.has(est) && fecha >= limite30) {
        if (est.includes('Cancelado')) cancelados30++;
        else finalizados30++;
      }

      // ── Tendencia 4 semanas ──
      const ws2 = isoWeek(fecha);
      const key = ws2.y + '-W' + String(ws2.w).padStart(2, '0');
      if (!semanas[key]) semanas[key] = { total: 0, finalizados: 0, label: 'W' + ws2.w };
      semanas[key].total++;
      if (ESTADOS_CERRADOS_DASH.has(est)) semanas[key].finalizados++;
    }
  });

  // ── Sucursal más activa ──
  let sucursalMasActiva = '-';
  let maxCount = 0;
  Object.entries(almacenCount).forEach(function([alm, cnt]) {
    if (cnt > maxCount) { maxCount = cnt; sucursalMasActiva = alm; }
  });

  // ── Tasa cumplimiento ──
  const totalCerrado30 = finalizados30 + cancelados30;
  const tasaCumplimiento = totalCerrado30 > 0 ? Math.round((finalizados30 / totalCerrado30) * 100) : null;

  // ── ERI Global ──
  const eriGlobal = cntERI > 0 ? parseFloat((sumaERI / cntERI).toFixed(1)) : null;

  // ── Tendencia 4 semanas ISO (últimas 4) ──
  const tendencia = Object.entries(semanas)
    .sort((a, b) => a[0].localeCompare(b[0]))
    .slice(-4)
    .map(([key, v]) => ({ semana: v.label, total: v.total, finalizados: v.finalizados }));

  const result = {
    kpis: {
      totalConteosHoy:     conteosHoy,
      totalRecepcionesHoy: recepcionesHoy,
      eriGlobal:           eriGlobal !== null ? eriGlobal + '%' : '--%',
      tareasActivas:       tareasActivas,
      itemsSemana:         itemsSemana,
      tasaCumplimiento:    tasaCumplimiento !== null ? tasaCumplimiento + '%' : '--',
      sucursalMasActiva:   sucursalMasActiva,
      sucursalConteo:      maxCount   // tareas activas en esa sucursal
    },
    tareasPorEstado: Object.entries(estadosMap).map(function([k, v]) { return { estado: k, total: v }; }),
    tendencia:       tendencia,  // [{ semana, total, finalizados }, ...]
    _cachedAt:       Utilities.formatDate(now, tz, 'dd/MM HH:mm')
  };

  CacheService.getScriptCache().put(DASHBOARD_CACHE_KEY, JSON.stringify(result), DASHBOARD_CACHE_TTL);
  return result;
}

/**
 * MEJORA 2: Obtiene tareas organizadas jerárquicamente.
 * Retorna solo tareas RAIZ, con una propiedad 'children' que contiene los recuentos.
 */
function getSeguimientoConteos_() {
  try {
    const ss = getWmsSheet_();
    const shH = ss.getSheetByName('WMS_Conteos_Header');
    const shD = ss.getSheetByName('WMS_Conteos_Detalle'); // Para métricas
    
    if (!shH || shH.getLastRow() <= 1) return [];

    const dataH = shH.getDataRange().getValues().slice(1);
    const dataD = shD && shD.getLastRow() > 1 ? shD.getDataRange().getValues().slice(1) : [];
    
    // 1. Calcular Métricas (Igual que antes)
    const metrics = {};
    dataD.forEach(r => {
        const cid = String(r[1]).trim();
        if(!metrics[cid]) metrics[cid] = { total: 0, contados: 0, diff: 0 };
        metrics[cid].total++;
        const fisico = parseFloat(r[12] || 0);
        if((r[9] !== "" && r[9] != null) || fisico > 0) metrics[cid].contados++;
        if(Math.abs((parseFloat(r[6])||0) - fisico) > 0.01) metrics[cid].diff++;
    });

    // 2. Mapear todo a objetos
    const taskMap = {};
    const rawTasks = dataH.map(r => {
      const id = String(r[0]);
      const m = metrics[id] || { total: 0, contados: 0, diff: 0 };
      const fInicio = r[1] ? new Date(r[1]) : new Date();
      const fFin = r[8] ? new Date(r[8]) : null;
      const dur = fFin ? (fFin - fInicio) : (new Date() - fInicio);
      
      const hours = Math.floor(dur / 3600000);
      const mins = Math.round((dur % 3600000) / 60000);

      const task = { 
        id: id,
        padreId: String(r[14] || '').trim(), // Columna O: Padre
        fechaInicio: fInicio.getTime(),
        tipo: r[2], 
        ref: r[3], 
        almacen: r[4],
        estado: r[5], 
        usuario: r[6], 
        duracion: `${hours}h ${mins}m`,
        metricas: { 
            total: m.total, 
            diff: m.diff,
            avance: m.total > 0 ? Math.round((m.contados / m.total) * 100) : 0
        },
        children: [] // Contenedor para hijos
      };
      
      taskMap[id] = task;
      return task;
    });

    // 3. Construir Árbol (Hierarchy Builder)
    const rootTasks = [];
    
    // Filtro de antigüedad para no saturar (30 días para padres)
    const limite = new Date().getTime() - (30 * 24 * 3600 * 1000);

    rawTasks.forEach(task => {
        if (task.padreId && taskMap[task.padreId]) {
            // Es hijo: Agregarlo al padre
            taskMap[task.padreId].children.push(task);
        } else {
            // Es Raíz: Agregar a la lista principal (si es reciente o está abierto)
            const esActivo = !['Cerrado', 'Exportado ERP', 'Finalizado'].includes(task.estado);
            if (esActivo || task.fechaInicio > limite) {
                rootTasks.push(task);
            }
        }
    });

    // Ordenar: Más recientes arriba
    return rootTasks.sort((a,b) => b.fechaInicio - a.fechaInicio);

  } catch (e) { 
    Logger.log("Error getSeguimientoConteos_: " + e.message); 
    return []; 
  }
}

/**
 * Obtiene la lista de tareas.
 * V16.17: Acepta almacenFiltro para filtrar solo tareas ACTIVAS del almacén seleccionado.
 *         Las tareas FINALIZADAS/CANCELADAS siempre se devuelven para todos los almacenes
 *         permitidos del usuario, independientemente del filtro.
 */
/**
 * @param {string} usuarioId    - ID del usuario logueado
 * @param {string} almacenFiltro - Almacén activo del sidebar (filtra solo tareas ACTIVAS)
 * @param {string} filtroTiempo  - Ventana de tiempo para FINALIZADOS:
 *   'semana'       → lunes de esta semana hasta hoy
 *   'mes'          → 1ro del mes actual hasta hoy
 *   'mes_anterior' → mes pasado completo (solo ese mes)
 *   '3meses'       → últimos 90 días
 *   'todo'         → sin límite (todos los finalizados)
 *   '45dias'       → default (últimos 45 días)
 * Las tareas ACTIVAS (no finalizadas) siempre se muestran sin importar el filtroTiempo.
 */
/**
 * Mis tareas, LA PUERTA (Fase 0, tanda 2, C2; 26/11/2026): pide la sesión, y el usuario sale de ahí. El segundo dato es
 * el usuario que mandaba la página: se queda en su puesto para no tocar la pantalla, y SE IGNORA. Antes cualquiera podía
 * pedir las tareas de otro, o las de todos los almacenes mandando «admin».
 */
function obtenerMisConteos(token, usuarioIgnorado, almacenFiltro, filtroTiempo) {
  const s = _sesion_(token);
  return obtenerMisConteos_(s.id, almacenFiltro, filtroTiempo);
}

/** Mis tareas, EL TRABAJO: lo de siempre, para el usuario que le dé quien ya sabe quién es. */
function obtenerMisConteos_(usuarioId, almacenFiltro, filtroTiempo) {
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName('WMS_Conteos_Header');
  const shD = ss.getSheetByName('WMS_Conteos_Detalle');

  if (!shH) return [];

  const dataHeader = shH.getDataRange().getDisplayValues();
  const dataDetalle = (shD && shD.getLastRow() > 1) ? shD.getDataRange().getDisplayValues() : [];
  // Corte 2, F7: las REC (y sus recuentos) que lleva el servicio de recepción se marcan y se abren en solo lectura.
  const mapaServicio = (typeof _turnosDeRECs_ === 'function') ? _turnosDeRECs_() : {};
  const esDelServicio = (id) => (typeof turnosRaizServicio_ === 'function') ? turnosRaizServicio_(id, mapaServicio, dataHeader) : false;

  const esAdmin = (String(usuarioId).toLowerCase() === 'admin');
  const permisosAlmacen = esAdmin ? [] : getPermisosUsuario_(usuarioId);
  const filtroActivo = almacenFiltro && String(almacenFiltro).trim() !== '';

  // Estados que se consideran "finalizados"
  const ESTADOS_FINALIZADOS = new Set([
    'Finalizado', 'Cerrado', 'Cerrado con Ajuste', 'Cancelado',
    'Cancelado - No Cumplimiento', 'Exportado ERP', 'Completado', 'Ajustado'
  ]);

  // ── Calcular rango de fechas para finalizados ──────────────────────────────
  const ahora = new Date();
  let desdeFinalizados = new Date(ahora.getTime() - 45 * 24 * 3600000); // default: 45 días
  let hastaFinalizados = null; // null = sin límite superior

  const ft = String(filtroTiempo || '45dias').toLowerCase();
  if (ft === 'semana') {
    const lunes = new Date(ahora);
    lunes.setDate(ahora.getDate() - ((ahora.getDay() || 7) - 1));
    lunes.setHours(0, 0, 0, 0);
    desdeFinalizados = lunes;
  } else if (ft === 'mes') {
    desdeFinalizados = new Date(ahora.getFullYear(), ahora.getMonth(), 1, 0, 0, 0, 0);
  } else if (ft === 'mes_anterior') {
    desdeFinalizados  = new Date(ahora.getFullYear(), ahora.getMonth() - 1, 1, 0, 0, 0, 0);
    hastaFinalizados  = new Date(ahora.getFullYear(), ahora.getMonth(), 0, 23, 59, 59, 999);
  } else if (ft === '3meses') {
    desdeFinalizados = new Date(ahora.getTime() - 90 * 24 * 3600000);
  } else if (ft === 'todo') {
    desdeFinalizados = null; // Sin límite inferior — muestra todos los finalizados
  }
  // '45dias' ya está configurado como default

  // Calcular progreso
  const progress = {};
  for(let i = 1; i < dataDetalle.length; i++) {
    const cid = String(dataDetalle[i][1]).trim();
    if(!progress[cid]) progress[cid] = {t:0, c:0};
    progress[cid].t++;
    if(dataDetalle[i][12] && dataDetalle[i][12] != "0") progress[cid].c++;
  }

  // M2, pieza 4.7 (09/12/2026): de quién es cada tarea. Se compara como en Inventario (sin espacios ni apóstrofo, en
  // mayúsculas). «otraPersona»: un recuento cuyo conteo de origen (o alguno de su cadena) lo contó quien mira; ese se
  // abre solo para leer, porque el servidor no le deja contarlo.
  const quien = (x) => String(x == null ? '' : x).trim().replace(/^'/, '').toUpperCase();
  const yo = quien(usuarioId);
  const porId = {};
  dataHeader.slice(1).forEach(r => { const k = String(r[0]).trim(); if (k) porId[k] = { asignado: quien(r[6]), padre: String(r[14] == null ? '' : r[14]).trim() }; });
  const contoAntes = (padre) => {
    for (let i = 0, visto = {}; i < 12 && padre && porId[padre] && !visto[padre]; i++) {
      visto[padre] = 1;
      if (porId[padre].asignado === yo) return true;
      padre = porId[padre].padre;
    }
    return false;
  };

  const resultado = dataHeader.slice(1).map(r => {
    const id  = r[0];
    const alm = String(r[4]).trim();
    const est = String(r[5]).trim();

    // Verificar permiso de almacén del usuario
    if(!esAdmin && !permisosAlmacen.includes(alm)) return null;

    const esFinalizado = ESTADOS_FINALIZADOS.has(est);

    // ── Filtro de almacén (solo tareas ACTIVAS) ────────────────────────────
    if (!esFinalizado && filtroActivo && alm !== String(almacenFiltro).trim()) return null;

    // ── Filtro de período (solo tareas FINALIZADAS) ────────────────────────
    if (esFinalizado && desdeFinalizados !== null) {
      const fechaCr = r[1] ? new Date(r[1]) : null;
      if (!fechaCr || isNaN(fechaCr.getTime())) return null; // sin fecha válida → excluir
      if (fechaCr < desdeFinalizados) return null;
      if (hastaFinalizados && fechaCr > hastaFinalizados) return null;
    }

    const p = progress[id] || {t:0, c:0};
    const porcentaje = p.t > 0 ? Math.round((p.c/p.t)*100) : 0;

    // Horas abiertas solo para tareas activas (badge de tiempo en el frontend)
    let horasAbierto = null;
    if (!esFinalizado) {
      const fechaCreacion = r[1] ? new Date(r[1]) : null;
      if (fechaCreacion && !isNaN(fechaCreacion.getTime())) {
        horasAbierto = Math.floor((ahora - fechaCreacion) / 3600000);
      }
    }

    return {
      id: id, fecha: r[1], tipo: r[2], referencia: r[3], estado: est, prioridad: r[7],
      progreso: `${p.c}/${p.t}`, itemsCount: p.t, porcentaje: porcentaje, almacen: alm,
      horasAbierto: horasAbierto,
      servicio: esDelServicio(id),
      asignado: quien(r[6]),
      tuya: !!yo && quien(r[6]) === yo,
      otraPersona: !esFinalizado && !!yo && contoAntes(String(r[14] == null ? '' : r[14]).trim())
    };
  })
  .filter(t => t !== null);

  // Ordenar: activos primero (fecha desc), finalizados al final (fecha desc). 4.7: entre los activos, primero las tuyas,
  // después las que están por asignar y al final las de otras personas.
  const turno = (t) => (t.tuya ? 0 : (t.asignado ? 2 : 1));
  resultado.sort((a, b) => {
    const aFin = ESTADOS_FINALIZADOS.has(a.estado) ? 1 : 0;
    const bFin = ESTADOS_FINALIZADOS.has(b.estado) ? 1 : 0;
    if (aFin !== bFin) return aFin - bFin;
    if (!aFin && turno(a) !== turno(b)) return turno(a) - turno(b);
    return String(b.fecha).localeCompare(String(a.fecha));
  });

  // Límite dinámico: 'todo' permite hasta 300, resto 100
  const limite = ft === 'todo' ? 300 : 100;
  return resultado.slice(0, limite);
}

// ============================================================================
// DASHBOARD BI — CACHÉ EN GOOGLE SHEETS (WMS_Dashboard_Cache)
// ============================================================================
// Arquitectura: hoja "WMS_Dashboard_Cache" — columnas A=clave, B=JSON, C=timestamp ISO
// TTL: 12 horas. Programar trigger diario con triggerRefreshDashboardBI().
// ============================================================================

const BI_CACHE_SHEET      = 'WMS_Dashboard_Cache';
const BI_CACHE_TTL_H      = 12;
const EXCLUIR_CLIENTES_BI = "1045, 2343, 1239, 1268, 1053, 2167, 1434, 1733, 371, 5542"; // lista canónica 10 (clientes internos)

// 23/11/2026: el 23/11 a las 08:08 el SIC no contestó durante el recálculo (16 s; los buenos tardan 45-72 s) y la copia
// se guardó en cero por 12 horas: el tablero salía en $0 para todos y el 🔄 no lo arreglaba. Desde entonces:
//  - una sección que falla conserva su copia anterior (con su hora) y la falla queda anotada en _meta;
//  - con fallas anotadas, la copia se vuelve a intentar a los 15 minutos, no a las 12 horas;
//  - el 🔄 recalcula de verdad si el último intento tiene más de 10 minutos o si quedó algo sin actualizar;
//  - un solo recálculo a la vez (el 17/11 a las 08:11 fueron cuatro juntos): el que llega mientras otro calcula recibe la copia.
const BI_REINTENTO_MIN = 15;
const BI_FORZAR_MIN    = 10;
const BI_SECCIONES_SIC = ['inventario', 'ventas', 'merma', 'transito', 'auditoria'];   // ops sale de las hojas del WMS

var _BI_FALLAS = null;   // las secciones que fallaron en el recálculo en curso; solo vive dentro de actualizarCacheDashboard_

/** Anota que una sección no se pudo calcular. El motivo que viaja al navegador es corto: nunca el texto del servidor. */
function _biFalla_(seccion, e) {
  var msg = e && e.message ? String(e.message) : String(e || '');
  Logger.log('[BI] ' + seccion + ': ' + msg);
  if (!_BI_FALLAS || _BI_FALLAS.some(function (f) { return f.seccion === seccion; })) return;
  var http = msg.match(/WS-HTTP-(\d+)/);
  var motivo = msg === 'vacío' ? 'el SIC no devolvió datos'
             : http ? 'el SIC respondió con error ' + http[1]
             : /tiempo|timeout|timed out/i.test(msg) ? 'el SIC tardó demasiado'
             : 'no se pudo consultar';
  _BI_FALLAS.push({ seccion: seccion, motivo: motivo });
}

/** Una fecha de la hoja (Sheets puede devolverla como Date) en texto ISO; lo demás, en texto. */
function _biTexto_(v) {
  if (v instanceof Date || Object.prototype.toString.call(v) === '[object Date]') return isNaN(v.getTime()) ? '' : v.toISOString();
  return v == null ? '' : String(v);
}

/** La copia de la hoja: {hora (del último intento), meta {fallas}, secciones {k: valor}, horas {k: ISO}}; null si no hay. */
function _biLeerCopia_() {
  const sh = getWmsSheet_().getSheetByName(BI_CACHE_SHEET);
  if (!sh || sh.getLastRow() < 1) return null;
  const copia = { hora: '', meta: {}, secciones: {}, horas: {} };
  sh.getDataRange().getValues().forEach(function (r) {
    const k = String(r[0] || '');
    if (!k) return;
    if (k === '_meta') {
      copia.hora = _biTexto_(r[2]);
      try { copia.meta = JSON.parse(r[1] || '{}') || {}; } catch (e) { copia.meta = {}; }
      return;
    }
    try { copia.secciones[k] = JSON.parse(r[1]); } catch (e) { copia.secciones[k] = null; }
    copia.horas[k] = _biTexto_(r[2]);
  });
  return copia.hora ? copia : null;
}

function _biFallasDe_(copia) { return (copia && copia.meta && Array.isArray(copia.meta.fallas)) ? copia.meta.fallas : []; }

function _biMinutosDesde_(copia, ahora) {
  const t = copia ? new Date(copia.hora).getTime() : NaN;
  return isNaN(t) ? Infinity : (ahora.getTime() - t) / 60000;
}

/** La copia vence a las 12 horas; si el último intento dejó secciones sin actualizar, a los 15 minutos. */
function _biVencida_(copia, ahora) {
  if (!copia) return true;
  return _biMinutosDesde_(copia, ahora) > (_biFallasDe_(copia).length ? BI_REINTENTO_MIN : BI_CACHE_TTL_H * 60);
}

/** Un solo recálculo a la vez. El candado del script se toma un instante (el acceso también lo usa); la marca dura 6 min. */
function _biTomarTurno_() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(3000)) return false;
  try {
    const cache = CacheService.getScriptCache();
    if (cache.get('bi_recalculando')) return false;
    cache.put('bi_recalculando', '1', 360);
    return true;
  } finally { lock.releaseLock(); }
}
function _biSoltarTurno_() { try { CacheService.getScriptCache().remove('bi_recalculando'); } catch (e) {} }

/**
 * ENTRADA PÚBLICA — Devuelve datos BI desde la copia de la hoja; recalcula si venció.
 * forzar (el 🔄): recalcula si el último intento tiene más de 10 minutos o si quedó algo sin actualizar.
 * Además de las secciones manda _cachedAt (el último intento), _fallas [{seccion, motivo}], _horas {seccion: ISO}
 * y, si otro está recalculando, _recalculando. Solo texto, números y listas: google.script.run entrega null si hay un Date.
 */
function getDashboardBI(token, forzar) {
  const ahora = new Date();
  let copia = _biLeerCopia_();
  // Auto-migración: caché en formato viejo (porAlmacen como arreglo, sin grano por almacén) → recalcular.
  const formatoViejo = !!(copia && copia.secciones.inventario && Array.isArray(copia.secciones.inventario.porAlmacen));
  const forzarAhora = forzar === true && !!copia && (_biFallasDe_(copia).length > 0 || _biMinutosDesde_(copia, ahora) > BI_FORZAR_MIN);
  let recalculando = false;

  if (!copia || formatoViejo || forzarAhora || _biVencida_(copia, ahora)) {
    if (_biTomarTurno_()) {
      try { copia = actualizarCacheDashboard_(); } finally { _biSoltarTurno_(); }
    } else if (!copia) {
      copia = actualizarCacheDashboard_();            // no hay nada que mostrar: se calcula aunque otro esté calculando
    } else {
      recalculando = true;                           // otro está recalculando: se entrega la copia que hay
    }
  }
  if (!copia) return null;

  const result = {};
  Object.keys(copia.secciones).forEach(function (k) { result[k] = copia.secciones[k]; });
  result._cachedAt = copia.hora;
  result._fallas = _biFallasDe_(copia);
  result._horas = copia.horas;
  if (recalculando) result._recalculando = true;
  if (forzar === true) result._forzado = forzarAhora && !recalculando;

  // C3: enmascarar valores en moneda del Dashboard si el token no tiene permiso.
  if (!_tokenPuedeVerMoneda_(token)) _stripDashMoney_(result);
  return JSON.parse(JSON.stringify(result));
}

/**
 * Anula (null) los campos de DINERO del blob del Dashboard para usuarios sin permiso.
 * Deja intactas unidades/SKUs/coberturas.
 */
function _stripDashMoney_(res) {
  if (!res) return res;
  try {
    if (res.inventario) {
      const inv = res.inventario;
      if (inv.kpis) { inv.kpis.valorInventario = null; inv.kpis.compraSugerida = null; }
      (inv.topCriticos || []).forEach(function(c){ c.valor = null; c.compraSug = null; });
      Object.keys(inv.porAlmacen || {}).forEach(function(a){
        const p = inv.porAlmacen[a];
        if (p.kpis) { p.kpis.valorInventario = null; p.kpis.compraSugerida = null; }
        (p.topCriticos || []).forEach(function(c){ c.valor = null; c.compraSug = null; });
      });
    }
    (res.ventas || []).forEach(function(m){ m.dpe = null; m.optimar = null; m.total = null; m.costo = null; });
    if (res.merma) { res.merma.totalMerma6M = null; (res.merma.series || []).forEach(function(s){ s.entrada = null; s.salida = null; s.neto = null; }); }
    (res.transito || []).forEach(function(t){ t.monto = null; });
    if (res.auditoria && res.auditoria.facturacion) res.auditoria.facturacion.montoRiesgo = null;
  } catch (e) {}
  return res;
}

/**
 * RECÁLCULO COMPLETO — ejecuta todos los helpers y guarda en la hoja.
 */
function actualizarCacheDashboard_() {
  const config = getDbConfig_();
  const ts     = new Date().toISOString();
  const previa = _biLeerCopia_();

  Logger.log('[Cache] Iniciando actualización BI — ' + ts);
  _BI_FALLAS = [];
  // Una sección que revienta fuera de su consulta tampoco tumba a las demás: queda como falla y conserva su copia.
  const corre = function (k, fn) {
    Logger.log('[Cache] ' + k + '...');
    try { return fn(); } catch (e) { _biFalla_(k, e); return null; }
  };
  let nuevas, fallas;
  try {
    nuevas = {
      inventario : corre('inventario', function () { return _biInventario_(config); }),
      ventas     : corre('ventas',     function () { return _biVentas_(config); }),
      merma      : corre('merma',      function () { return _biMerma_(config); }),
      transito   : corre('transito',   function () { return _biTransito_(config); }),
      ops        : corre('ops',        function () { return _biOps_(); }),
      auditoria  : corre('auditoria',  function () { return _biAuditoria_(config); })
    };
    fallas = _BI_FALLAS;
  } finally { _BI_FALLAS = null; }

  // Si el inventario no llegó, el SIC no estaba: nada de lo que vino del SIC en esta vuelta se guarda como bueno
  // (tránsito y auditoría pueden volver vacíos sin error y pisarían una copia buena con ceros).
  const falloInv = fallas.filter(function (f) { return f.seccion === 'inventario'; })[0];
  if (falloInv) {
    BI_SECCIONES_SIC.forEach(function (k) {
      if (!fallas.some(function (f) { return f.seccion === k; })) fallas.push({ seccion: k, motivo: falloInv.motivo });
    });
  }
  Logger.log('[Cache] ' + (fallas.length ? 'Sin actualizar: ' + fallas.map(function (f) { return f.seccion; }).join(', ') : 'Todas las secciones completadas.'));

  // Lo que falló conserva la copia anterior con su hora; si no había, queda vacío (null) y el tablero lo dice.
  const copia = { hora: ts, meta: { fallas: fallas }, secciones: {}, horas: {} };
  Object.keys(nuevas).forEach(function (k) {
    const fallo = fallas.some(function (f) { return f.seccion === k; });
    if (!fallo) { copia.secciones[k] = nuevas[k]; copia.horas[k] = ts; return; }
    const hay = previa && previa.secciones[k] != null;
    copia.secciones[k] = hay ? previa.secciones[k] : null;
    copia.horas[k] = hay ? (previa.horas[k] || '') : '';
  });

  const ss = getWmsSheet_();
  let sh = ss.getSheetByName(BI_CACHE_SHEET);
  if (!sh) sh = ss.insertSheet(BI_CACHE_SHEET);
  sh.clearContents();

  const rows = [['_meta', JSON.stringify(copia.meta), ts]];
  Object.keys(copia.secciones).forEach(function (k) {
    rows.push([k, JSON.stringify(copia.secciones[k]), copia.horas[k]]);
  });
  sh.getRange(1, 1, rows.length, 3).setValues(rows);
  return copia;
}

/**
 * TRIGGER PROGRAMADO — Llamar desde Apps Script Editor (ej. 7:00 y 14:00).
 */
function triggerRefreshDashboardBI() {
  try {
    actualizarCacheDashboard_();
    Logger.log('[BI] Caché BI actualizado: ' + new Date());
  } catch(e) {
    Logger.log('[BI] Error: ' + e.message);
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// _biInventario_ — KPIs de inventario, semáforo y top críticos
// ─────────────────────────────────────────────────────────────────────────────
function _biInventario_(config) {
  const db    = config.dbDpe;
  const dbSic = config.dbSic;

  const cteBase =
    "WITH CatArt AS ( " +
      "SELECT ISNULL(dep.MasterID, art.ArticuloID) AS MasterID, " +
             "MAX(ISNULL(art_m.Nombre, art.Nombre)) AS Nombre, " +
             "MAX(ISNULL(art_m.CostoUltimo, art.CostoUltimo)) AS Costo " +
      "FROM " + db + ".dbo.TinvArticulos art WITH (NOLOCK) " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON art.ArticuloID = dep.ArticuloID " +
      "LEFT JOIN " + db + ".dbo.TinvArticulos art_m WITH (NOLOCK) ON dep.MasterID = art_m.ArticuloID " +
      "WHERE art.Activo = 1 " +
      "GROUP BY ISNULL(dep.MasterID, art.ArticuloID) " +
    "), " +
    "InvBruto AS ( " +
      "SELECT ISNULL(dep.MasterID, ia.ArticuloID) AS MasterID, ia.AlmacenID, SUM(ia.Exist) AS Exist " +
      "FROM " + db + ".dbo.TinvArticulosAlmacenes ia WITH (NOLOCK) " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON ia.ArticuloID = dep.ArticuloID " +
      "WHERE ia.AlmacenID NOT IN (204, 102) " +
      "GROUP BY ISNULL(dep.MasterID, ia.ArticuloID), ia.AlmacenID " +
      "UNION ALL " +
      "SELECT ISNULL(dep2.MasterID, ia2.ArticuloID) AS MasterID, ia2.AlmacenID, SUM(ia2.Exist) AS Exist " +
      "FROM " + dbSic + ".dbo.TinvArticulosAlmacenes ia2 WITH (NOLOCK) " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep2 ON ia2.ArticuloID = dep2.ArticuloID " +
      "WHERE ia2.AlmacenID = 102 " +
      "GROUP BY ISNULL(dep2.MasterID, ia2.ArticuloID), ia2.AlmacenID " +
    "), " +
    "VentaDiaria AS ( " +
      "SELECT ISNULL(dep.MasterID, vfd.ArticuloID) AS MasterID, " +
             "SUM(vfd.Cantidad) / 182.0 AS VD " +
      "FROM " + db + ".dbo.TvenFacturasDetalle vfd WITH (NOLOCK) " +
      "JOIN " + db + ".dbo.TvenFacturas vf WITH (NOLOCK) " +
        "ON vf.DocumentoID = vfd.DocumentoID AND vf.FacturaID = vfd.FacturaID " +
      "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON vfd.ArticuloID = dep.ArticuloID " +
      "WHERE vf.Fecha >= DATEADD(month,-6,GETDATE()) AND vf.Estado = 'Completa' " +
        "AND vfd.Cantidad > 0 AND vf.ClienteID NOT IN (" + EXCLUIR_CLIENTES_BI + ") " +
      "GROUP BY ISNULL(dep.MasterID, vfd.ArticuloID) " +
    "), " +
    "InvTot AS ( " +
      "SELECT i.MasterID, cat.Nombre, i.AlmacenID, " +
             "SUM(i.Exist) AS Stock, MAX(cat.Costo) AS Costo, ISNULL(MAX(vd.VD),0) AS VD, " +
             "CASE WHEN SUM(i.Exist) <= 0           THEN 'Agotado' " +
                  "WHEN ISNULL(MAX(vd.VD),0) <= 0  THEN 'Sin Movimiento' " +
                  "WHEN SUM(i.Exist)/MAX(vd.VD) <  7 THEN 'Critico' " +
                  "WHEN SUM(i.Exist)/MAX(vd.VD) < 15 THEN 'Bajo' " +
                  "WHEN SUM(i.Exist)/MAX(vd.VD) < 30 THEN 'Normal' " +
                  "ELSE 'Exceso' END AS Semaforo " +
      "FROM InvBruto i " +
      "JOIN CatArt cat ON i.MasterID = cat.MasterID " +
      "LEFT JOIN VentaDiaria vd ON i.MasterID = vd.MasterID " +
      "GROUP BY i.MasterID, cat.Nombre, i.AlmacenID " +
    ") ";

  // 23/11/2026: UNA sola consulta. Antes eran tres (totales, top 15 y críticos por almacén) y cada una volvía a calcular el
  // inventario con seis meses de facturas: con el SIC lento, el recálculo del 23/11 a las 14:45 tardó 198 s. Con GROUPING
  // SETS el inventario se recorre una vez y salen las dos cosas: los totales por semáforo y almacén (Tipo 'K', las mismas
  // cuentas que la consulta de antes) y un renglón por almacén y producto en Agotado, Crítico o Bajo (Tipo 'C'). El top 12
  // de cada almacén y el top 15 de todos se arman aquí con esos renglones, con las mismas cuentas que hacían sus consultas.
  // El servicio del WMS no manda las columnas nulas: MasterID no llega en las 'K' y Semaforo no llega en las 'C'.
  const sqlInv = cteBase +
    "SELECT CASE WHEN GROUPING(MasterID) = 1 THEN 'K' ELSE 'C' END AS Tipo, AlmacenID, Semaforo, MasterID, " +
           "MAX(Semaforo) AS SemMax, MAX(Nombre) AS Nombre, " +
           "COUNT(DISTINCT MasterID) AS SkuCnt, " +
           "SUM(Stock * Costo) AS Valor, " +
           "AVG(CASE WHEN VD > 0 THEN Stock / VD ELSE NULL END) AS CobProm, " +
           "SUM(CASE WHEN Semaforo IN ('Critico','Agotado') AND VD > 0 " +
               "THEN (15 - Stock/VD) * VD * Costo ELSE 0 END) AS CompraSug, " +
           "SUM(Stock) AS Stock, MAX(VD) AS VD, MAX(Costo) AS Costo " +
    "FROM InvTot " +
    "GROUP BY GROUPING SETS ((Semaforo, AlmacenID), (AlmacenID, MasterID)) " +
    "HAVING GROUPING(MasterID) = 1 OR MAX(CASE WHEN Semaforo IN ('Agotado','Critico','Bajo') THEN 1 ELSE 0 END) = 1";

  var invRows = [];
  try { invRows = ejecutarConsultaSQL_(sqlInv, config.wsUrlDpe); } catch(e) { _biFalla_('inventario', e); }
  var kpisRows = invRows.filter(function (r) { return String(r.Tipo) === 'K'; });
  var critRows = invRows.filter(function (r) { return String(r.Tipo) === 'C'; });
  if (!kpisRows.length) _biFalla_('inventario', new Error('vacío'));     // un inventario sin artículos es el SIC que no contestó

  // Agregados CONSOLIDADOS + por-almacén (el cliente suma el/los almacenes seleccionados)
  var totalValor = 0, totalSkus = 0, skusAgotados = 0, skusCriticos = 0;
  var sumCob = 0, cntCob = 0, compraSug = 0;
  var semaforoMap = {}, almacenMap = {};
  var almAgg = {};  // alm -> {valor, skus, agotados, criticos, cobSum, cobCnt, compra, sem:{}}

  kpisRows.forEach(function(r) {
    var sem  = String(r.Semaforo  || '');
    var alm  = String(r.AlmacenID || '');
    var cnt  = parseFloat(r.SkuCnt  || 0);
    var val  = parseFloat(r.Valor   || 0);
    var cob  = parseFloat(r.CobProm || 0);
    var comp = parseFloat(r.CompraSug || 0);
    totalValor += val;  totalSkus  += cnt;
    if (sem === 'Agotado')  skusAgotados += cnt;
    if (sem === 'Critico')  skusCriticos += cnt;
    if (cob > 0) { sumCob += cob; cntCob++; }
    compraSug += comp;
    semaforoMap[sem] = (semaforoMap[sem] || 0) + cnt;
    almacenMap[alm]  = (almacenMap[alm]  || 0) + val;
    if (!almAgg[alm]) almAgg[alm] = { valor:0, skus:0, agotados:0, criticos:0, cobSum:0, cobCnt:0, compra:0, sem:{} };
    var A = almAgg[alm];
    A.valor += val; A.skus += cnt; A.compra += comp;
    if (sem === 'Agotado') A.agotados += cnt;
    if (sem === 'Critico') A.criticos += cnt;
    if (cob > 0) { A.cobSum += cob; A.cobCnt++; }
    A.sem[sem] = (A.sem[sem] || 0) + cnt;
  });

  // Un producto crítico con las cuentas de las consultas de antes: cobertura = stock / venta diaria (9999 sin venta),
  // compra sugerida = lo que falta para 15 días si está Crítico o Agotado. ROUND de SQL Server: la mitad se aleja del cero.
  var redondear = function (x, d) { var f = Math.pow(10, d || 0); return (x < 0 ? -1 : 1) * Math.round(Math.abs(x) * f) / f; };
  var critico = function (g) {
    var cob = g.vd > 0 ? g.stock / g.vd : 9999;
    var comp = (g.sem === 'Critico' || g.sem === 'Agotado') && g.vd > 0 ? (15 - g.stock / g.vd) * g.vd * g.costo : 0;
    return { id: g.id, nombre: g.nombre, stock: g.stock, vd: g.vd, cobertura: redondear(cob, 1), semaforo: g.sem,
             valor: redondear(g.valor, 0), compraSug: redondear(comp, 0) };
  };
  // Cobertura ASC, Valor DESC; en empate (los agotados en cero son muchos), por código, como salían de las consultas de antes.
  var orden = function (a, b) { return (a.cobertura - b.cobertura) || (b.valor - a.valor) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0); };

  var criticosAlmMap = {};  // alm -> [criticos] (top 12)
  var porProducto = {};     // MasterID -> sus renglones críticos sumados (el top 15 de todos los almacenes)
  critRows.forEach(function (r) {
    var alm = String(r.AlmacenID || ''), id = String(r.MasterID || ''), sem = String(r.SemMax || '');
    var g = { id: id, nombre: String(r.Nombre || ''), stock: parseFloat(r.Stock || 0), vd: parseFloat(r.VD || 0),
              costo: parseFloat(r.Costo || 0), sem: sem, valor: parseFloat(r.Valor || 0) };
    (criticosAlmMap[alm] = criticosAlmMap[alm] || []).push(critico(g));
    var p = porProducto[id];
    if (!p) { porProducto[id] = { id: id, nombre: g.nombre, stock: g.stock, vd: g.vd, costo: g.costo, sem: sem, valor: g.valor }; return; }
    p.stock += g.stock; p.valor += g.valor;
    if (g.vd > p.vd) p.vd = g.vd;
    if (g.costo > p.costo) p.costo = g.costo;
    if (sem > p.sem) p.sem = sem;                        // MAX(Semaforo): Critico > Bajo > Agotado
    if (g.nombre > p.nombre) p.nombre = g.nombre;
  });
  Object.keys(criticosAlmMap).forEach(function (alm) { criticosAlmMap[alm] = criticosAlmMap[alm].sort(orden).slice(0, 12); });
  var criticosTop = Object.keys(porProducto).map(function (id) { return critico(porProducto[id]); }).sort(orden).slice(0, 15);

  var porAlmacen = {};
  Object.keys(almAgg).forEach(function(alm) {
    var A = almAgg[alm];
    porAlmacen[alm] = {
      kpis: {
        valorInventario: Math.round(A.valor), totalSkus: Math.round(A.skus),
        skusAgotados: Math.round(A.agotados), skusCriticos: Math.round(A.criticos),
        coberturaProm: A.cobCnt > 0 ? Math.round(A.cobSum / A.cobCnt) : 0,
        compraSugerida: Math.round(A.compra)
      },
      semaforo: Object.keys(A.sem).map(function(s) { return { label: s, count: Math.round(A.sem[s]) }; }),
      topCriticos: criticosAlmMap[alm] || []
    };
  });

  return {
    kpis: {
      valorInventario : Math.round(totalValor),
      totalSkus       : Math.round(totalSkus),
      skusAgotados    : Math.round(skusAgotados),
      skusCriticos    : Math.round(skusCriticos),
      coberturaProm   : cntCob > 0 ? Math.round(sumCob / cntCob) : 0,
      compraSugerida  : Math.round(compraSug)
    },
    semaforo   : Object.keys(semaforoMap).map(function(s) { return { label: s, count: Math.round(semaforoMap[s]) }; }),
    porAlmacen : porAlmacen,   // { alm: { kpis, semaforo, topCriticos } } — para filtrar por almacén activo
    topCriticos: criticosTop
  };
}

// ─────────────────────────────────────────────────────────────────────────────
// _biVentas_ — Ventas netas mensuales 12 meses (DPE + Optimar)
// ─────────────────────────────────────────────────────────────────────────────
function _biVentas_(config) {
  var sqlVentas =
    "SELECT FORMAT(vf.Fecha,'yyyy-MM') AS Mes, " +
           "SUM(vfd.Neto) AS VentaTotal, " +
           "SUM(vfd.Cantidad * ISNULL(art.CostoUltimo,0)) AS CostoTotal, " +
           "'DPE' AS Empresa " +
    "FROM " + config.dbDpe + ".dbo.TvenFacturasDetalle vfd WITH (NOLOCK) " +
    "JOIN " + config.dbDpe + ".dbo.TvenFacturas vf WITH (NOLOCK) " +
      "ON vf.DocumentoID = vfd.DocumentoID AND vf.FacturaID = vfd.FacturaID " +
    "JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON vfd.ArticuloID = art.ArticuloID " +
    "WHERE vf.Fecha >= DATEADD(month,-12,GETDATE()) AND vf.Estado = 'Completa' " +
      "AND vfd.Cantidad > 0 AND vf.ClienteID NOT IN (" + EXCLUIR_CLIENTES_BI + ") " +
    "GROUP BY FORMAT(vf.Fecha,'yyyy-MM') " +
    "UNION ALL " +
    "SELECT FORMAT(vf2.Fecha,'yyyy-MM') AS Mes, " +
           "SUM(vfd2.Neto) AS VentaTotal, " +
           "SUM(vfd2.Cantidad * ISNULL(art2.CostoUltimo,0)) AS CostoTotal, " +
           "'Optimar' AS Empresa " +
    "FROM " + config.dbSic + ".dbo.TvenFacturasDetalle vfd2 WITH (NOLOCK) " +
    "JOIN " + config.dbSic + ".dbo.TvenFacturas vf2 WITH (NOLOCK) " +
      "ON vf2.DocumentoID = vfd2.DocumentoID AND vf2.FacturaID = vfd2.FacturaID " +
    "JOIN " + config.dbSic + ".dbo.TinvArticulos art2 WITH (NOLOCK) ON vfd2.ArticuloID = art2.ArticuloID " +
    "WHERE vf2.Fecha >= DATEADD(month,-12,GETDATE()) AND vf2.Estado = 'Completa' " +
      "AND vfd2.Cantidad > 0 AND vf2.ClienteID NOT IN (" + EXCLUIR_CLIENTES_BI + ") " +
    "GROUP BY FORMAT(vf2.Fecha,'yyyy-MM') " +
    "ORDER BY Mes, Empresa";

  var rows = [];
  try { rows = ejecutarConsultaSQL_(sqlVentas, config.wsUrlDpe); } catch(e) { _biFalla_('ventas', e); }
  if (!rows.length) _biFalla_('ventas', new Error('vacío'));             // doce meses sin ventas es el SIC que no contestó

  var mesesMap = {};
  rows.forEach(function(r) {
    var mes = String(r.Mes || '');
    if (!mesesMap[mes]) mesesMap[mes] = { mes: mes, dpe: 0, optimar: 0, costo: 0 };
    var vt = parseFloat(r.VentaTotal || 0);
    var ct = parseFloat(r.CostoTotal || 0);
    if (String(r.Empresa) === 'DPE')     { mesesMap[mes].dpe     += vt; mesesMap[mes].costo += ct; }
    if (String(r.Empresa) === 'Optimar') { mesesMap[mes].optimar += vt; }
  });

  return Object.values(mesesMap).sort(function(a, b) { return a.mes.localeCompare(b.mes); })
    .map(function(m) {
      return { mes: m.mes, dpe: Math.round(m.dpe), optimar: Math.round(m.optimar),
               total: Math.round(m.dpe + m.optimar), costo: Math.round(m.costo) };
    });
}

// ─────────────────────────────────────────────────────────────────────────────
// _biMerma_ — Impacto económico de ajustes manuales últimos 6 meses
// ─────────────────────────────────────────────────────────────────────────────
function _biMerma_(config) {
  var sqlMerma =
    "SELECT FORMAT(d.MODIFICADO,'yyyy-MM') AS Mes, cm.Accion, " +
           "SUM(ABS(d.Cantidad) * ISNULL(art.CostoUltimo,0)) AS MontoAbs " +
    "FROM " + config.dbDpe + ".dbo.TinvMovimientosDetalle d WITH (NOLOCK) " +
    "JOIN " + config.dbDpe + ".dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON d.ClaseMovimientoID = cm.ClaseMovimientoID " +
    "JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON d.ArticuloID = art.ArticuloID " +
    "WHERE d.MODIFICADO >= DATEADD(month,-6,GETDATE()) " +
      "AND d.ClaseMovimientoID IN (" + SQL_AJUSTES_MANUALES + ") " +
    "GROUP BY FORMAT(d.MODIFICADO,'yyyy-MM'), cm.Accion " +
    "ORDER BY Mes, cm.Accion";

  var rows = [];
  try { rows = ejecutarConsultaSQL_(sqlMerma, config.wsUrlDpe); } catch(e) { _biFalla_('merma', e); }
  if (!rows.length) _biFalla_('merma', new Error('vacío'));              // seis meses sin un ajuste manual es el SIC que no contestó

  var mesesMap = {};
  rows.forEach(function(r) {
    var mes    = String(r.Mes    || '');
    var accion = String(r.Accion || '').toLowerCase();
    var monto  = parseFloat(r.MontoAbs || 0);
    if (!mesesMap[mes]) mesesMap[mes] = { mes: mes, entrada: 0, salida: 0 };
    if (accion === 'entrada') mesesMap[mes].entrada += monto;
    else                      mesesMap[mes].salida  += monto;
  });

  var totalMerma = 0;
  var series = Object.values(mesesMap).sort(function(a, b) { return a.mes.localeCompare(b.mes); })
    .map(function(m) {
      var neto = Math.round(m.entrada - m.salida);
      if (neto < 0) totalMerma += Math.abs(neto);
      return { mes: m.mes, entrada: Math.round(m.entrada), salida: Math.round(m.salida), neto: neto };
    });

  return { totalMerma6M: Math.round(totalMerma), series: series };
}

// ─────────────────────────────────────────────────────────────────────────────
// _biTransito_ — Top 12 proveedores por monto pendiente en órdenes abiertas
// ─────────────────────────────────────────────────────────────────────────────
function _biTransito_(config) {
  var sqlTransito =
    "SELECT TOP 12 ISNULL(sup.Nombre,'Sin Proveedor') AS Proveedor, " +
           "COUNT(DISTINCT oc.OrdenID) AS Ordenes, " +
           "SUM((od.Cantidad - ISNULL(rec.TotalRec,0)) * ISNULL(art.CostoUltimo,0)) AS Monto, " +
           "MIN(DATEDIFF(day,CAST(oc.Fecha AS DATE),GETDATE())) AS DiasMin " +
    "FROM " + config.dbDpe + ".dbo.TsupOrdenesComprasDetalle od WITH (NOLOCK) " +
    "JOIN " + config.dbDpe + ".dbo.TsupOrdenesCompras oc WITH (NOLOCK) ON od.OrdenID = oc.OrdenID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TsupProveedores sup WITH (NOLOCK) ON oc.ProveedorID = sup.ProveedorID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) ON od.ArticuloID = art.ArticuloID " +
    "LEFT JOIN ( " +
      "SELECT rm.OrdenID, rd.ArticuloID, SUM(rd.Cantidad) AS TotalRec " +
      "FROM " + config.dbDpe + ".dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK) " +
      "JOIN " + config.dbDpe + ".dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rd.RecepcionID = rm.RecepcionID " +
      "GROUP BY rm.OrdenID, rd.ArticuloID " +
    ") rec ON od.ArticuloID = rec.ArticuloID AND od.OrdenID = rec.OrdenID " +
    "WHERE oc.Estado = 'Abierta' AND (od.Cantidad - ISNULL(rec.TotalRec,0)) > 0 " +
    "GROUP BY sup.Nombre " +
    "HAVING SUM((od.Cantidad - ISNULL(rec.TotalRec,0)) * ISNULL(art.CostoUltimo,0)) > 0 " +
    "ORDER BY Monto DESC";

  var rows = [];
  try { rows = ejecutarConsultaSQL_(sqlTransito, config.wsUrlDpe); } catch(e) { _biFalla_('transito', e); }

  return rows.map(function(r) {
    return {
      proveedor: String(r.Proveedor || ''),
      ordenes  : parseInt(r.Ordenes  || 0),
      monto    : Math.round(parseFloat(r.Monto   || 0)),
      dias     : parseInt(r.DiasMin  || 0)
    };
  });
}

// ─────────────────────────────────────────────────────────────────────────────
// _biOps_ — Métricas operativas WMS (reutiliza la hoja de Sheets)
// ─────────────────────────────────────────────────────────────────────────────
function _biOps_() {
  try {
    return _computeAndCacheDashboard_();
  } catch(e) {
    _biFalla_('ops', e);
    return { kpis: {}, tareasPorEstado: [], tendencia: [] };
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// _biAuditoria_ — Resumen de calidad operacional para el dashboard
//   ERP     : últimos 7 días  → tasa de conciliación, brechas, sin WMS
//   Billing : mes en curso    → tasa de cumplimiento, bajo mínimo, monto riesgo
// ─────────────────────────────────────────────────────────────────────────────
function _biAuditoria_(config) {
  const tz   = Session.getScriptTimeZone();
  const hoy  = new Date();
  const fFin = Utilities.formatDate(hoy, tz, 'yyyy-MM-dd');
  const f7   = Utilities.formatDate(new Date(hoy.getTime() - 7 * 24 * 3600000), tz, 'yyyy-MM-dd');
  const fMes = Utilities.formatDate(new Date(hoy.getFullYear(), hoy.getMonth(), 1), tz, 'yyyy-MM-dd');

  // ── ERP: últimos 7 días — versión compacta (1 SQL + 1 lectura de hoja) ──────
  // No llama getReporteAuditoriaERP_ completo (demasiado pesado para caché).
  // Calcula: recepciones ERP en rango → exportados WMS → sinWMS → tasa.
  var erp = { recepciones: 0, exportados: 0, sinWMS: 0, tasaConciliacion: 0,
              periodo: f7 + ' / ' + fFin };
  try {
    Logger.log('[BI] audit_erp iniciando...');

    // 1 SQL ligero: sólo IDs de recepciones en el rango de fechas
    var qERP =
      "SELECT CAST(RecepcionID AS VARCHAR(50)) AS EntryID " +
      "FROM " + config.dbDpe + ".dbo.TsupRecepcionMercancias WITH (NOLOCK) " +
      "WHERE Fecha >= CONVERT(DATETIME,'" + f7 + " 00:00:00',120) " +
        "AND Fecha <= CONVERT(DATETIME,'" + fFin + " 23:59:59',120)";
    var erpRows = ejecutarConsultaSQL_(qERP);
    Logger.log('[BI] audit_erp SQL → ' + erpRows.length + ' recepciones');

    var erpSet = {};
    erpRows.forEach(function(r) {
      var id = String(r['EntryID'] || '').trim();
      if (id) erpSet[id] = true;
    });
    erp.recepciones = erpRows.length;

    // 1 Hoja: conteos tipo Recepcion con EstadoLogistico = 'Exportado ERP'
    var ss  = getWmsSheet_();
    var shH = ss.getSheetByName('WMS_Conteos_Header');
    var matchedSet = {};
    if (shH && shH.getLastRow() > 1) {
      var dataH = shH.getRange(2, 1, shH.getLastRow() - 1, 17).getValues();
      dataH.forEach(function(r) {
        if (String(r[2]  || '').trim() !== 'Recepcion')     return;
        if (String(r[16] || '').trim() !== 'Exportado ERP') return;
        var eids = String(r[15] || '').match(/\d+/g) || [];
        eids.forEach(function(eid) { if (erpSet[eid]) matchedSet[eid] = true; });
      });
    }

    erp.exportados       = Object.keys(matchedSet).length;
    erp.sinWMS           = Math.max(0, erp.recepciones - erp.exportados);
    erp.tasaConciliacion = erp.recepciones > 0
      ? Math.round(erp.exportados / erp.recepciones * 100) : 0;
    Logger.log('[BI] audit_erp → exportados=' + erp.exportados + ' sinWMS=' + erp.sinWMS);
  } catch(e) { _biFalla_('auditoria', e); }

  // ── Facturación: mes en curso (SQL compacto — solo conteos y monto) ─────────
  var fact = { totalLineas: 0, bajoMinimo: 0, sinPrecio: 0,
               montoRiesgo: 0, tasaCompliance: 0, periodo: fMes + ' / ' + fFin };
  try {
    var cteMaestros =
      "MaestrosDatos AS (" +
        "SELECT art.ArticuloID AS MasterID, lin.Nombre AS Linea, art.MargenID, " +
               "art.CostoUltimo AS CostoMaster, art.PrecioP AS PrecioPMaster, " +
               "CASE WHEN art.Itbis=1 THEN 1.18 ELSE 1.0 END AS FImp " +
        "FROM " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas lin WITH (NOLOCK) ON art.LineaID=lin.LineaID " +
        "WHERE art.Activo=1), " +
      "PreciosMin AS (" +
        "SELECT ISNULL(dep.MasterID,art.ArticuloID) AS MasterID, " +
               "MAX(mst.Linea) AS Linea, MAX(mst.FImp) AS FImp, " +
               "MAX(mst.CostoMaster) AS CostoMaster, MAX(mst.PrecioPMaster) AS PrecioPMaster, " +
               "MAX(ISNULL(mrg.PrecioM,0)) AS Mrg_Min_DPE, " +
               "MAX(ISNULL(mrg.PrecioPM,0)) AS Mrg_Min_Opt " +
        "FROM " + config.dbDpe + ".dbo.TinvArticulos art WITH (NOLOCK) " +
        "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON art.ArticuloID = dep.ArticuloID " +
        "INNER JOIN MaestrosDatos mst ON ISNULL(dep.MasterID,art.ArticuloID)=mst.MasterID " +
        "LEFT JOIN " + config.dbDpe + ".dbo.TinvArticulosMargenes mrg WITH (NOLOCK) ON mst.MargenID=mrg.MargenID " +
        "WHERE art.Activo=1 GROUP BY ISNULL(dep.MasterID,art.ArticuloID)), ";

    function _bldVB(db) {
      return "SELECT vd.DocumentoID, vd.ArticuloID, ISNULL(dep.MasterID,vd.ArticuloID) AS MasterID, " +
             "ISNULL(dep.Factor,1.0) AS Factor, vd.Cantidad, vd.Neto AS VN " +
             "FROM " + db + ".dbo.TvenFacturasDetalle vd WITH (NOLOCK) " +
             "JOIN " + db + ".dbo.TvenFacturas vf WITH (NOLOCK) ON vf.DocumentoID=vd.DocumentoID AND vf.FacturaID=vd.FacturaID " +
             "LEFT JOIN (SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor FROM " + db + ".dbo.TinvArticulosDependientes WITH (NOLOCK) GROUP BY ArticuloID) dep ON vd.ArticuloID = dep.ArticuloID " +
             "WHERE vf.Estado='Completa' " +
             "AND vf.Fecha >= CONVERT(DATETIME,'" + fMes + " 00:00:00',120) " +
             "AND vf.Fecha <= CONVERT(DATETIME,'" + fFin + " 23:59:59',120) " +
             "AND vf.ClienteID NOT IN (" + EXCLUIR_CLIENTES_BI + ") ";
    }

    var qFact =
      "WITH " + cteMaestros +
      "VC AS (" + _bldVB(config.dbDpe) + "UNION ALL " + _bldVB(config.dbSic) + "), " +
      "VA AS (SELECT DocumentoID, ArticuloID, MasterID, " +
             "MAX(Factor) AS Factor, SUM(Cantidad) AS Cant, SUM(VN) AS VN " +
             "FROM VC GROUP BY DocumentoID, ArticuloID, MasterID), " +
      "F AS (" +
        "SELECT va.VN, va.Cant, " +
               "ROUND(va.VN/NULLIF(va.Cant,0),4) AS PU, " +
               "ROUND(CASE WHEN pm.Linea='OPTIMAR' " +
                     "THEN pm.PrecioPMaster*va.Factor*pm.FImp*(1-pm.Mrg_Min_Opt) " +
                     "ELSE pm.CostoMaster*va.Factor*pm.FImp*(1+pm.Mrg_Min_DPE) END,4) AS PM " +
        "FROM VA va LEFT JOIN PreciosMin pm ON va.MasterID=pm.MasterID " +
        "WHERE va.Cant > 0) " +
      "SELECT COUNT(*) AS TL, " +
             "SUM(CASE WHEN PM>0 AND PU<PM THEN 1 ELSE 0 END) AS BM, " +
             "SUM(CASE WHEN ISNULL(PM,0)<=0 THEN 1 ELSE 0 END) AS SP, " +
             "ROUND(SUM(CASE WHEN PM>0 AND PU<PM THEN VN ELSE 0 END),0) AS MR " +
      "FROM F";

    var rf = ejecutarConsultaSQL_(qFact);
    if (rf.length > 0) {
      fact.totalLineas = parseInt(rf[0]['TL'] || 0);
      fact.bajoMinimo  = parseInt(rf[0]['BM'] || 0);
      fact.sinPrecio   = parseInt(rf[0]['SP'] || 0);
      fact.montoRiesgo = Math.round(parseFloat(rf[0]['MR'] || 0));
      var okF = Math.max(0, fact.totalLineas - fact.bajoMinimo - fact.sinPrecio);
      fact.tasaCompliance = fact.totalLineas > 0 ? Math.round(okF / fact.totalLineas * 100) : 0;
    }
  } catch(e) { _biFalla_('auditoria', e); }

  return { erp: erp, facturacion: fact };
}