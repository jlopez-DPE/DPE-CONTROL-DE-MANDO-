/**
 * ============================================================================
 * WMS UNIFIED V15.4 - CONTROLADOR DE LOGÍSTICA (VERSIÓN COMPLETA)
 * ============================================================================
 * Responsabilidad: Gestión de Transporte, Validación de Entrada Física y Cierre Fiscal.
 */

const SHEET_HISTORIAL_LOG = 'WMS_Logistica_Historial';

/**
 * HELPER: Obtener Nombre Completo del Usuario por ID
 */
function getNombreUsuario_(uid) {
  if (!uid) return 'Desconocido';
  try {
    const ss = getWmsSheet_();
    const sh = ss.getSheetByName('WMS_Usuarios');
    const data = sh.getDataRange().getValues(); // Asume Col A=ID, Col B=Nombre
    const target = String(uid).toUpperCase().trim();
    
    // Buscar fila
    const row = data.find(r => String(r[0]).toUpperCase().trim() === target);
    return row ? row[1] : uid; // Retorna Nombre o el ID si no encuentra
  } catch (e) {
    Logger.log("Error buscando nombre usuario: " + e.message);
    return uid;
  }
}

/**
 * HELPER DE SEGURIDAD
 * @param {string} usuarioId
 * @param {string} contexto - 'ALMACEN' o 'COMPRAS'
 * @param {string|number} [almacenId] - Requerido en contexto 'COMPRAS' para validar acceso por sucursal
 */
function validarPermisoLogistica_(usuarioId, contexto, almacenId) {
  if (!usuarioId) throw new Error("Error de Seguridad: Usuario no identificado.");

  const ss = getWmsSheet_();
  const hoja = ss.getSheetByName('WMS_Usuarios');
  if (!hoja) throw new Error("Error Crítico: No existe hoja de Usuarios.");

  const data = hoja.getDataRange().getValues();
  const targetUser = String(usuarioId).toUpperCase().trim();

  const userRow = data.find(r => String(r[0]).toUpperCase().trim() === targetUser);

  if (!userRow) throw new Error("Acceso Denegado: Usuario no encontrado.");

  const rol = String(userRow[4]).toUpperCase().trim(); // Col E: Rol

  if (rol === 'ADMIN') return true;

  if (contexto === 'ALMACEN') {
    if (rol === 'COMPRAS') throw new Error("⛔ Acceso Denegado: El rol COMPRAS no puede modificar registros físicos de Almacén.");
  }
  else if (contexto === 'COMPRAS') {
    if (rol !== 'COMPRAS') throw new Error("⛔ Acceso Denegado: Se requiere rol COMPRAS para el cierre fiscal.");
    // Validar que la sucursal/almacén pertenezca a los permitidos del usuario
    if (almacenId) {
      // Mismo parseo que Auth.js: Sheets puede leer "101,102" como el número decimal 101.102
      // en locale español. String(101.102) = '101.102' (sin coma) → fallback por regex \d{3}.
      const almStr = String(userRow[3] || '');
      const almacenesPermitidos = almStr.includes(',')
        ? almStr.split(',').map(s => s.trim()).filter(Boolean)
        : (almStr.match(/\d{3}/g) || (almStr ? [almStr.trim()] : []));
      const almacenSafe = String(almacenId).trim();
      if (almacenesPermitidos.length > 0 && !almacenesPermitidos.includes(almacenSafe)) {
        throw new Error("⛔ Acceso Denegado: No tiene permisos de Compras para el almacén " + almacenSafe + ".");
      }
    }
  }

  return true;
}

/**
 * OBTIENE RECEPCIONES PENDIENTES
 * Filtra por almacenes permitidos del usuario y las ya procesadas por ERP (Columna P).
 * @param {string} usuarioId     - ID del usuario que solicita la lista
 * @param {string} almacenFiltro - Almacén activo seleccionado en el sidebar (opcional).
 *                                  Si se proporciona, restringe la lista a ese almacén.
 */
// ── Las puertas de «Logística» (Fase 0, tanda 2, C5; 26/11/2026) ─────────────────────────────────────────────────────
// Cada una pide la sesión (el token lo pone el envoltorio del navegador, de primero) y llama a su trabajo, que termina
// en «_». Donde la página mandaba el usuario, ese dato se queda en su puesto y SE IGNORA: el usuario sale de la sesión.

function getRecepcionesPendientesLogistica(token, usuarioIgnorado, almacenFiltro) {
  const s = _sesion_(token);
  return getRecepcionesPendientesLogistica_(s.id, almacenFiltro);
}

function obtenerDetalleCierreLogistico(token, recepcionId) {
  _sesion_(token);
  return obtenerDetalleCierreLogistico_(recepcionId);
}

function guardarLogisticaAlmacen(token, recepcionId, datosTransp, listaDocumentos, itemsConfirmados, filesData, usuarioIgnorado) {
  const s = _sesion_(token);
  return guardarLogisticaAlmacen_(recepcionId, datosTransp, listaDocumentos, itemsConfirmados, filesData, s.id);
}

function cerrarConciliacionCompras(token, recepcionId, conciliacionDocs, usuarioIgnorado) {
  const s = _sesion_(token);
  return cerrarConciliacionCompras_(recepcionId, conciliacionDocs, s.id);
}

function getRecepcionesPendientesLogistica_(usuarioId, almacenFiltro) {
  try {
    const ss = getWmsSheet_();
    const shH = ss.getSheetByName('WMS_Conteos_Header');
    if (!shH || shH.getLastRow() <= 1) return [];

    // Almacén activo (sidebar): normalizado
    const almFiltro = String(almacenFiltro || '').trim();

    // Obtener almacenes permitidos del usuario
    const almacenesPermitidos = getPermisosUsuario_(usuarioId);
    const esAdmin = (function() {
      const hUsuarios = ss.getSheetByName('WMS_Usuarios');
      if (!hUsuarios) return false;
      const uRow = hUsuarios.getDataRange().getValues().find(r => String(r[0]).toUpperCase().trim() === String(usuarioId).toUpperCase().trim());
      return uRow ? String(uRow[4]).toUpperCase().trim() === 'ADMIN' : false;
    })();

    const data = shH.getDataRange().getValues();
    // REC que vienen de un turno de llegada (Controller_Turnos.js): su transporte va en solo lectura.
    const turnos = (typeof _turnosDeRECs_ === 'function') ? _turnosDeRECs_() : {};

    return data.slice(1).filter(r => {
      const tipo = String(r[2]).trim();
      const estadoRec = String(r[5] || '').trim();    // Columna F (6): Estado operativo (almacén)
      const entradaERP = String(r[15] || '').trim();  // Columna P (16): EntradaERP_Datos (JSON al exportar al ERP)
      const estadoLog  = String(r[16] || '').trim();  // Columna Q (17): Estado_Logistica (administrativo/Compras)
      const almacenRecepcion = String(r[4]).trim();   // Columna E (5): AlmacenID

      // Solo Recepciones
      if (tipo !== 'Recepcion') return false;
      // Ya tiene código/datos del SIC ERP (procesada por Compras / exportada) -> no es pendiente
      if (entradaERP.length > 5) return false;
      if (estadoLog === 'Exportado ERP') return false;
      // Canceladas no deben aparecer (Finalizado/Cerrado operativo SÍ aparecen si aún no se exportó al ERP)
      if (['Cancelado', 'Cancelado - No Cumplimiento'].indexOf(estadoRec) >= 0) return false;

      // Filtro por Almacén Activo del sidebar (aplica a todos, incluidos ADMIN)
      if (almFiltro && almacenRecepcion !== almFiltro) return false;

      // Filtro por AlmacenID del usuario (ADMIN lo omite si no hay almFiltro específico)
      if (!esAdmin && almacenesPermitidos.length > 0 && !almacenesPermitidos.includes(almacenRecepcion)) return false;

      return true;

    }).map(r => {
      // Analizar JSON de transporte
      let docsRegistrados = 0;
      let tieneTransporte = false;
      try {
          const t = JSON.parse(r[13] || '{}');
          if(t.placa) tieneTransporte = true;
          if(t.docs && Array.isArray(t.docs)) docsRegistrados = t.docs.length;
      } catch(e){}

      // Helper: extrae "HH:mm" de un valor que puede ser Date u objeto
      // o una cadena "08:30" guardada como texto en la hoja.
      function safeTime(val) {
        if (!val && val !== 0) return '';
        if (val instanceof Date) {
          // Valor guardado como tiempo por Google Sheets
          try { return Utilities.formatDate(val, SCRIPT_TIMEZONE, "HH:mm"); } catch(ex) { return ''; }
        }
        // Cadena "08:30" o similar guardada como texto
        return String(val).substring(0, 5);
      }

      return {
        id: r[0],
        text: String(r[3]) + ' | ' + String(r[5]),
        ref: r[3],
        estado: r[5],
        almacen: r[4],
        horaLlegada: safeTime(r[11]),
        horaSalida:  safeTime(r[12]),
        transporteRaw: r[13] || '{}',
        docsCount: docsRegistrados,
        tieneTransporte: tieneTransporte,
        turno: turnos[String(r[0])] || null,
        // Corte 2, F7: la parte de almacén de una REC del servicio es de solo lectura aquí (lo recibido llega como copia rec.llegada).
        servicio: !!(turnos[String(r[0])] && turnos[String(r[0])].atendidoEn === TURNOS_ATENDIDO_EN_SERVICIO)
      };
    });
  } catch (e) {
    Logger.log("Error Logistica Pendientes: " + e.message);
    return [];
  }
}

/**
 * PREPARA LOS DATOS PARA LA PANTALLA DE LOGÍSTICA.
 */
function obtenerDetalleCierreLogistico_(recepcionId) {
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName('WMS_Conteos_Header');
  const dataH = shH.getDataRange().getValues();
  
  // 1. Rastrear auditoría más reciente (Hijo)
  let idUltimoConteo = recepcionId;
  let conteoActual = recepcionId;
  let seguridad = 0;
  
  while(seguridad < 10) {
    const hijo = dataH.find(r => String(r[14]).trim() === String(conteoActual).trim());
    if(hijo) {
      conteoActual = hijo[0];
      idUltimoConteo = conteoActual; 
    } else {
      break; 
    }
    seguridad++;
  }

  // 2. Obtener data
  const itemsPadre = obtenerDetalleConteoRaw_(recepcionId); 
  const itemsAuditoria = (idUltimoConteo === recepcionId) ? itemsPadre : obtenerDetalleConteoRaw_(idUltimoConteo);

  // 3. Consolidar
  const mapa = {};

  itemsPadre.forEach(i => {
    mapa[i.articuloId] = {
      articuloId: i.articuloId,
      descripcion: i.descripcion,
      umb: i.umb,
      esperado: i.esperado,          
      auditado: 0,                   
      recibido: i.recibidoLogistica, 
      averiado: i.averiado,          
      detalleIdOriginal: i.detalleId
    };
  });

  itemsAuditoria.forEach(i => {
    if(!mapa[i.articuloId]) {
      mapa[i.articuloId] = {
        articuloId: i.articuloId,
        descripcion: i.descripcion,
        umb: i.umb,
        esperado: 0,
        auditado: 0,
        recibido: 0,
        averiado: 0,
        detalleIdOriginal: null 
      };
    }
    mapa[i.articuloId].auditado = i.conteoFisico; 
  });

  // 4. Recuperar Docs
  const rowPadre = dataH.find(r => String(r[0]) === String(recepcionId));
  let docsGuardados = [];
  try {
      const t = JSON.parse(rowPadre[13] || '{}'); 
      if(t.docs) docsGuardados = t.docs;
  } catch(e) {}

  return {
    recepcionId: recepcionId,
    targetId: recepcionId, 
    docs: docsGuardados, 
    items: Object.values(mapa)
  };
}

/**
 * Helper interno para lectura cruda.
 */
function obtenerDetalleConteoRaw_(conteoId) {
  const ss = getWmsSheet_();
  const shD = ss.getSheetByName('WMS_Conteos_Detalle');
  const dataD = shD.getDataRange().getValues();
  const res = [];
  
  for(let i=1; i<dataD.length; i++) {
    if(String(dataD[i][1]).trim() === String(conteoId).trim()) {
       const artId = String(dataD[i][2]).replace(/'/g,'').trim();
       res.push({
         detalleId: dataD[i][0],
         articuloId: artId,
         descripcion: dataD[i][3],
         umb: dataD[i][4],
         esperado: parseFloat(dataD[i][5]) || 0,        
         conteoFisico: parseFloat(dataD[i][9]) || 0,    
         averiado: parseFloat(dataD[i][10]) || 0,       
         recibidoLogistica: parseFloat(dataD[i][16]) || 0 
       });
    }
  }
  return res;
}

/**
 * PASO 1 (ALMACÉN): GUARDA TRANSPORTE Y CANTIDADES REALES (Q/K).
 */
function guardarLogisticaAlmacen_(recepcionId, datosTransp, listaDocumentos, itemsConfirmados, filesData, usuarioId) {

  // 1. Validación de Seguridad
  validarPermisoLogistica_(usuarioId, 'ALMACEN');
  const bloqueoSrv = turnosBloqueoREC_(recepcionId); if (bloqueoSrv) throw new Error(bloqueoSrv);   // corte 2: REC de la mini app
  const nombreUsuario = getNombreUsuario_(usuarioId);

  const ss = getWmsSheet_();
  const shH = ss.getSheetByName('WMS_Conteos_Header');
  const shD = ss.getSheetByName('WMS_Conteos_Detalle');
  const shHist = ss.getSheetByName(SHEET_HISTORIAL_LOG);

  const row = shH.getDataRange().getValues().findIndex(r => String(r[0]) === String(recepcionId)) + 1;

  if (row > 0) {
    // Bloque E (30/11/2026): lo lento va FUERA del candado (subir las fotos a Drive, leer la cola de llegadas, ubicar los
    // renglones y el correo); dentro, solo lo que se escribe en las hojas y su auditoría.

    // 2. Procesar Archivos (Múltiples)
    const fotosUrls = procesarArchivosLogistica_(filesData);

    // REC que viene de un turno de llegada (Controller_Turnos.js): placa, chofer, documentos y hora
    // de llegada los registró el turno y no se pisan. Lo decide el servidor, no la pantalla.
    const turno = (typeof _turnosDeRECs_ === 'function') ? (_turnosDeRECs_()[String(recepcionId)] || null) : null;
    // Corte 1.1: la hora de salida de un turno la registra el chofer (QR) o el encargado («Camión salió»); aquí es solo lectura.
    const transp = turno
      ? { placa: _turnosPlacaTexto_(turno), chofer: turno.chofer, horaLlegada: turno.llegada, horaSalida: turno.horaSalida || '' }
      : datosTransp;
    const docs = turno ? [turno.factura].filter(d => !!d) : listaDocumentos;

    // Los renglones de esta recepción, por artículo (la lectura grande).
    const mapRows = {};
    if(itemsConfirmados && itemsConfirmados.length > 0) {
        const dataD = shD.getDataRange().getValues();
        for(let i=1; i<dataD.length; i++) {
            if(String(dataD[i][1]) === String(recepcionId)) {
                const art = String(dataD[i][2]).replace(/'/g,'').trim();
                mapRows[art] = i + 1;
            }
        }
    }

    let allFotos = [];
    let almacenId = '';
    const r = _conCandado_(function () {
      // La fila de la recepción como está ahora: las fotos que ya tenía se leen aquí dentro, para que dos guardados a la
      // vez no se pisen las fotos.
      const fila = shH.getRange(row, 1, 1, 17).getValues()[0];
      if (String(fila[0]) !== String(recepcionId)) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
      almacenId = fila[4];

      // Recuperar fotos anteriores
      const currentJson = fila[13];
      let oldFotos = [];
      try {
          const parsed = JSON.parse(currentJson);
          if(parsed.fotos && Array.isArray(parsed.fotos)) oldFotos = parsed.fotos;
      } catch(e){}

      allFotos = [...oldFotos, ...fotosUrls];
      const cambios = [];
      let nuevoJson, nuevaLlegada = fila[11], nuevaSalida = fila[12];

      // 3. Guardar Cabecera
      if (turno) {
        // Sin la col L (también es el contador de recuentos) y sin rehacer Transporte_Datos: solo se suman las fotos.
        if (turno.horaSalida) { shH.getRange(row, 13).setValue(turno.horaSalida); nuevaSalida = turno.horaSalida; }
        let previo = {};
        try { previo = JSON.parse(currentJson) || {}; } catch (e) {}
        previo.fotos = allFotos;
        nuevoJson = JSON.stringify(previo);
        shH.getRange(row, 14).setValue(nuevoJson);
      } else {
        nuevaLlegada = datosTransp.horaLlegada || ''; nuevaSalida = datosTransp.horaSalida || '';
        shH.getRange(row, 12).setValue(_auditoriaValor_(nuevaLlegada));
        shH.getRange(row, 13).setValue(_auditoriaValor_(nuevaSalida));

        nuevoJson = JSON.stringify({
          placa: datosTransp.placa,
          chofer: datosTransp.chofer,
          docs: listaDocumentos,
          fotos: allFotos
        });
        shH.getRange(row, 14).setValue(nuevoJson);
      }
      const antesTransp = _logisticaResumen_(currentJson, fila[11], fila[12]), despuesTransp = _logisticaResumen_(nuevoJson, nuevaLlegada, nuevaSalida);
      if (antesTransp !== despuesTransp) cambios.push({ conteoId: fila[0], campo: 'Transporte_Datos', antes: antesTransp, despues: despuesTransp });

      // 4. Guardar Detalle (Doble Verdad: Col Q y Col K)
      let totalEsperado = 0;
      let totalRecibido = 0;
      let totalAveria = 0;

      if(itemsConfirmados && itemsConfirmados.length > 0) {
          const filas = itemsConfirmados.map(itm => mapRows[itm.articuloId]).filter(f => !!f);
          const ahora = _renglonesAhora_(shD, filas, 17);
          for (let k = 0; k < filas.length; k++) {
            if (String(ahora[filas[k]][1]) !== String(recepcionId)) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
          }
          itemsConfirmados.forEach(itm => {
              const f = mapRows[itm.articuloId];
              if(f) {
                  // Actualizamos Col Q y Col K
                  shD.getRange(f, 17).setValue(_auditoriaValor_(itm.recibido));
                  shD.getRange(f, 11).setValue(_auditoriaValor_(itm.averiado));
                  // La auditoría, solo de lo que cambió.
                  const v = ahora[f];
                  if (!_mismoValor_(v[16], itm.recibido)) cambios.push({ conteoId: fila[0], detalleId: v[0], campo: 'Cantidad_Recibida_Logistica', antes: v[16], despues: itm.recibido });
                  if (!_mismoValor_(v[10], itm.averiado)) cambios.push({ conteoId: fila[0], detalleId: v[0], campo: 'Cantidad_Averiada', antes: v[10], despues: itm.averiado });
              }
              // Acumulamos para el historial
              totalEsperado += (itm.esperado || 0);
              totalRecibido += (itm.recibido || 0);
              totalAveria += (itm.averiado || 0);
          });
      }

      // 5. ESCRIBIR EN HISTORIAL (WMS_Logistica_Historial)
      if (shHist) {
          const referencia = fila[3];

          let proveedor = "General";
          const partsRef = referencia.split(' - ');
          if(partsRef.length >= 2) proveedor = partsRef[1];

          const diffGlobal = totalRecibido - totalEsperado;
          const urlsString = allFotos.join('\n');

          shHist.appendRow([
              new Date(),
              recepcionId,
              referencia,
              proveedor,
              almacenId,
              nombreUsuario,
              transp.placa,
              transp.chofer,
              transp.horaLlegada,
              transp.horaSalida,
              docs.join(', '),
              totalEsperado,
              totalRecibido,
              diffGlobal,
              totalAveria,
              urlsString
          ]);
      }

      if (cambios.length) _auditar_(usuarioId, 'recepcion_fisica', cambios);
      return { success: true };
    });
    if (!r.success) return r;

    // 6. Notificación
    notificarRecepcionFisica_(
        recepcionId,
        almacenId,
        transp,
        docs,
        nombreUsuario,
        itemsConfirmados, // Items para tabla
        allFotos          // Fotos para links
    );

    return { success: true, msg: "Recepción Física Guardada Correctamente." };
  }
  return { success: false, msg: "Tarea no encontrada." };
}

/**
 * Los datos del transporte de una recepción, en corto, para la auditoría: placa, chofer, documentos, cuántas fotos y las
 * dos horas. Las direcciones de las fotos no van a la auditoría: solo cuántas son.
 */
function _logisticaResumen_(json, llegada, salida) {
  let o = {};
  try { o = JSON.parse(json) || {}; } catch (e) {}
  const hora = (h) => (Object.prototype.toString.call(h) === '[object Date]') ? Utilities.formatDate(h, SCRIPT_TIMEZONE, 'HH:mm') : String(h == null ? '' : h);
  return JSON.stringify({ placa: o.placa || '', chofer: o.chofer || '', docs: Array.isArray(o.docs) ? o.docs : [],
                          fotos: Array.isArray(o.fotos) ? o.fotos.length : 0, llegada: hora(llegada), salida: hora(salida) });
}

/**
 * PASO 2 (COMPRAS): CIERRE FISCAL
 * CORRECCIÓN V15.5: Escribe en Columna Q (17) para no bloquear conteo físico (Col F).
 */
function cerrarConciliacionCompras_(recepcionId, conciliacionDocs, usuarioId) {
  const ss = getWmsSheet_();
  const shH = ss.getSheetByName('WMS_Conteos_Header');

  // Obtener AlmacenID de la recepción para validar permiso por sucursal
  const dataH = shH.getDataRange().getValues();
  const recepcionRow = dataH.find(r => String(r[0]) === String(recepcionId));
  const almacenIdRecepcion = recepcionRow ? String(recepcionRow[4]).trim() : null;

  validarPermisoLogistica_(usuarioId, 'COMPRAS', almacenIdRecepcion);
  const nombreUsuario = getNombreUsuario_(usuarioId);

  const row = dataH.findIndex(r => String(r[0]) === String(recepcionId)) + 1;

  if (row > 0) {
    // Procesar archivos (fuera del candado: subir a Drive es lo lento)
    const conciliacionFinal = conciliacionDocs.map(c => {
        let fileUrl = null;
        if (c.file) {
            const urls = procesarArchivosLogistica_([c.file]);
            if(urls.length > 0) fileUrl = urls[0];
        }
        return { doc: c.doc, entryID: c.entryID, fileUrl: fileUrl };
    });

    // Bloque E (30/11/2026): las dos celdas y su fila de auditoría, dentro del candado; el correo, fuera.
    let almacenId = '';
    const r = _conCandado_(function () {
      const fila = shH.getRange(row, 1, 1, 17).getValues()[0];
      if (String(fila[0]) !== String(recepcionId)) return { success: false, reintentar: true, msg: 'La hoja cambió mientras se guardaba. Intenta de nuevo.' };
      almacenId = fila[4];

      // 1. Guardar JSON en Columna P (16)
      shH.getRange(row, 16).setValue(JSON.stringify(conciliacionFinal));

      // 2. CORRECCIÓN: Actualizar solo el Estado LOGÍSTICO en Columna Q (17)
      // Dejamos la Columna F (6 - Estado Operativo) intacta para que el almacén siga contando.
      shH.getRange(row, 17).setValue('Exportado ERP');

      // Opcional: Fecha de cierre administrativo en Columna I (9) se puede actualizar o dejar separada.
      // Recomendación: No tocar FechaCierre (Col 9) hasta que el almacén finalice.
      // shH.getRange(row, 9).setValue(new Date());

      // La auditoría dice con qué entrada del SIC se cerró cada documento (el número lo teclea Compras).
      _auditar_(usuarioId, 'cierre_compras', { conteoId: fila[0], campo: 'Estado_Logistica', antes: fila[16], despues: 'Exportado ERP',
                                               motivo: conciliacionFinal.map(c => String(c.doc == null ? '' : c.doc) + ' → ' + String(c.entryID == null ? '' : c.entryID)).join('; ') });
      return { success: true };
    });
    if (!r.success) return r;

    const dataItems = obtenerDetalleCierreLogistico_(recepcionId);

    notificarCierreFinalRecepcion_(recepcionId, almacenId, conciliacionFinal, dataItems.items, nombreUsuario);

    return { success: true, msg: "Entrada SIC Confirmada. Estado Logístico actualizado." };
  }
  return { success: false, msg: "Error al cerrar." };
}

/**
 * PROCESADOR DE ARCHIVOS MÚLTIPLES
 */
function procesarArchivosLogistica_(filesData) {
   if (!filesData || !Array.isArray(filesData) || filesData.length === 0) return [];
   
   const config = getDbConfig_();
   const folderId = config.folderId;
   const urls = [];

   if (!folderId) {
       Logger.log("⚠️ Advertencia: No hay DRIVE_FOLDER_ID configurado.");
       return [];
   }

   try {
     const folder = DriveApp.getFolderById(folderId);
     const timestamp = Utilities.formatDate(new Date(), Session.getScriptTimeZone(), "yyyyMMdd_HHmmss");
     
     filesData.forEach((f, index) => {
       if (f.data && f.mimeType && f.fileName) {
          try {
              const blob = Utilities.newBlob(Utilities.base64Decode(f.data), f.mimeType, f.fileName);
              const file = folder.createFile(blob).setName(`LOG_${timestamp}_${index}_${f.fileName}`);
              
              file.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
              urls.push(file.getUrl());
          } catch(errFile) {
              Logger.log("Error guardando archivo individual: " + errFile.message);
          }
       }
     });
   } catch(e) { 
       Logger.log("Error Drive General: " + e.message); 
   }
   return urls;
}