/**
 * ============================================================================
 * WMS UNIFIED V17 - CONTROLADOR DE MAESTROS (Controller_Maestros.gs)
 * ============================================================================
 * Responsabilidad: Catálogo de productos EN VIVO desde SQL + búsquedas.
 *
 * CAMBIO V17 (Catálogo en Vivo):
 * - El buscador de productos ya NO lee el snapshot de la hoja. Consulta SQL
 *   directo (mismo universo que el Reporte de Stock Físico) con caché corto.
 * - Se eliminó el tope duro de 200 resultados que impedía crear conteos
 *   cíclicos / recepciones con todos los productos.
 * - Se blindó el join de dependientes contra filas auto-referenciadas
 *   (ArticuloID = MasterID), que marcaban un Master como si fuera dependiente
 *   y lo ocultaban del listado.
 * - La hoja WMS_Maestro_Productos se mantiene como snapshot de respaldo
 *   (fallback offline si el Web Service no responde).
 *
 * BLINDAJE SQL: Inyección de base de datos explícita y cláusulas WITH (NOLOCK)
 * para prevenir bloqueos de tablas durante la descarga de catálogos masivos.
 */

const SHEET_PROVEEDORES = 'WMS_Maestro_Proveedores';
const SHEET_PRODUCTOS = 'WMS_Maestro_Productos';
const CACHE_KEY_SEARCH = 'WMS_CACHE_PROD_SEARCH_V11_1'; // legacy

// --- Caché del catálogo en vivo ---
const CACHE_KEY_CATALOGO = 'WMS_CAT_PROD_V17';
const CACHE_TTL_CATALOGO = 300;   // 5 minutos: "en vivo" sin martillar el Web Service
const CACHE_CHUNK_SIZE   = 60000; // CacheService limita 100KB por entrada

// Almacenes con existencia que exponemos por artículo
const ALMACENES_STOCK = [101, 102, 202, 203, 301];

/**
 * ----------------------------------------------------------------------------
 * SECCIÓN 1: CATÁLOGO EN VIVO (SQL -> CACHÉ -> FRONTEND)
 * ----------------------------------------------------------------------------
 */

/**
 * Consulta SQL del catálogo completo de artículos.
 * Mismo universo y misma consolidación Master/dependiente que getReporteStock_,
 * para que el buscador y el reporte nunca discrepen.
 *
 * Devuelve TODOS los artículos (activos e inactivos) con sus banderas; el
 * filtrado fino se hace en memoria para no repetir viajes al Web Service.
 */
function getCatalogoProductosLive_() {
  const config = getDbConfig_();

  const sumaAlmacen = ALMACENES_STOCK.map(function(alm) {
    return "SUM(CASE WHEN AlmacenID = " + alm + " THEN Exist ELSE 0 END) AS E" + alm;
  }).join(", ");

  const q =
    "WITH Dep AS ( " +
      "SELECT ArticuloID, MIN(MasterID) AS MasterID, MIN(Factor) AS Factor " +
      "FROM " + config.dbDpe + ".dbo.TinvArticulosDependientes WITH (NOLOCK) " +
      // Blindaje: filas auto-referenciadas ocultarían al Master de su propio listado
      "WHERE MasterID IS NOT NULL AND MasterID <> ArticuloID " +
      "GROUP BY ArticuloID " +
    "), " +
    // Mismo ruteo de almacenes que getReporteStock_: 102 vive en Optimar, el resto
    // en DPE. Se excluye 204 para que ETotal cuadre con el Reporte de Stock Físico.
    "StockBruto AS ( " +
      "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbDpe + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) " +
        "WHERE AlmacenID IN (" + ALMACENES_STOCK.filter(function(a) { return a !== 102; }).join(", ") + ") " +
      "UNION ALL " +
      "SELECT ArticuloID, AlmacenID, Exist FROM " + config.dbSic + ".dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE AlmacenID = 102 " +
    "), " +
    "Stock AS ( " +
      "SELECT ArticuloID, " + sumaAlmacen + ", SUM(Exist) AS ETotal " +
      "FROM StockBruto GROUP BY ArticuloID " +
    ") " +
    "SELECT " +
      "a.ArticuloID, " +
      "a.Nombre, " +
      "ISNULL(l.Nombre, 'SIN LINEA') AS Linea, " +
      "ISNULL(c.Nombre, 'SIN CLASE') AS Clase, " +
      "ISNULL(s.Nombre, '') AS SubClase, " +
      "ISNULL(CAST(a.ProveedorID AS VARCHAR(50)), '') AS ProveedorID, " +
      "CASE WHEN a.Activo = 1 THEN 1 ELSE 0 END AS Activo, " +
      "CASE WHEN d.MasterID IS NULL THEN 1 ELSE 0 END AS EsMaster, " +
      "ISNULL(d.MasterID, '') AS MasterID, " +
      "ISNULL(m.Nombre, 'UNIDAD') AS UMB, " +
      ALMACENES_STOCK.map(function(alm) { return "ISNULL(st.E" + alm + ", 0) AS E" + alm; }).join(", ") + ", " +
      "ISNULL(st.ETotal, 0) AS ETotal " +
    "FROM " + config.dbDpe + ".dbo.TinvArticulos a WITH (NOLOCK) " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvLineas l WITH (NOLOCK) ON a.LineaID = l.LineaID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvClases c WITH (NOLOCK) ON a.ClaseID = c.ClaseID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvClasesSub s WITH (NOLOCK) ON a.ClaseID = s.ClaseID AND a.ClaseSubID = s.ClaseSubID " +
    "LEFT JOIN Dep d ON a.ArticuloID = d.ArticuloID " +
    "LEFT JOIN " + config.dbDpe + ".dbo.TinvMedidas m WITH (NOLOCK) ON a.MedidaID = m.MedidaID " +
    "LEFT JOIN Stock st ON a.ArticuloID = st.ArticuloID " +
    // Se traen los activos + los inactivos QUE AÚN TIENEN EXISTENCIA (hay que poder
    // contarlos). Se descartan los inactivos en cero: son ~545 filas sin utilidad
    // operativa que solo engordan la respuesta del Web Service.
    "WHERE a.Activo = 1 OR ISNULL(st.ETotal, 0) <> 0 " +
    "ORDER BY a.Nombre";

  const rows = ejecutarConsultaSQL_(q);

  return rows.map(function(row) {
    const item = {
      articuloId:  String(row['ArticuloID'] || '').trim(),
      descripcion: row['Nombre'] || '',
      linea:       row['Linea'] || 'SIN LINEA',
      clase:       row['Clase'] || 'SIN CLASE',
      subclase:    row['SubClase'] || '',
      proveedorId: String(row['ProveedorID'] || '').trim(),
      umb:         row['UMB'] || 'UNIDAD',
      activo:      parseInt(row['Activo'], 10) === 1,
      esMaster:    parseInt(row['EsMaster'], 10) === 1,
      masterId:    String(row['MasterID'] || '').trim(),
      existencia:  safeFloat_(row['ETotal'])
    };
    ALMACENES_STOCK.forEach(function(alm) {
      item['e' + alm] = safeFloat_(row['E' + alm]);
    });
    return item;
  });
}

/**
 * Catálogo con caché corto. Si el Web Service falla, cae al snapshot de la hoja
 * para que la app siga operando (degradada pero funcional).
 *
 * @param {boolean} forceRefresh - Ignora la caché y vuelve a consultar SQL.
 * @return {{items: Array, fuente: string, actualizado: string, error: string}}
 */
function getCatalogoProductos_(forceRefresh) {
  if (!forceRefresh) {
    const cached = cacheGetChunked_(CACHE_KEY_CATALOGO);
    if (cached) {
      try {
        const parsed = JSON.parse(cached);
        if (parsed && parsed.items && parsed.items.length > 0) return parsed;
      } catch (e) {
        // Caché corrupta: se descarta y se recarga
      }
    }
  }

  try {
    const items = getCatalogoProductosLive_();
    const payload = {
      items: items,
      fuente: 'SQL',
      actualizado: formatDateISO_(new Date()),
      error: ''
    };
    cachePutChunked_(CACHE_KEY_CATALOGO, JSON.stringify(payload), CACHE_TTL_CATALOGO);
    return payload;

  } catch (e) {
    Logger.log('⚠️ Catálogo en vivo no disponible, usando snapshot: ' + e.message);
    return {
      items: getCatalogoDesdeHoja_(),
      fuente: 'SNAPSHOT',
      actualizado: '',
      error: e.message
    };
  }
}

/**
 * Fallback: reconstruye el catálogo desde la hoja WMS_Maestro_Productos.
 * Solo se usa si el Web Service SOAP no responde.
 */
function getCatalogoDesdeHoja_() {
  const sh = getWmsSheet_().getSheetByName(SHEET_PRODUCTOS);
  if (!sh || sh.getLastRow() < 2) return [];

  const data = sh.getRange(2, 1, sh.getLastRow() - 1, 10).getDisplayValues();

  return data.map(function(row) {
    const masterId = String(row[8] || '').replace(/'/g, '').trim();
    const item = {
      articuloId:  String(row[0] || '').replace(/'/g, '').trim(),
      descripcion: row[1] || '',
      linea:       row[2] || 'SIN LINEA',
      clase:       row[3] || 'SIN CLASE',
      subclase:    row[4] || '',
      proveedorId: String(row[5] || '').trim(),
      umb:         row[9] || 'UNIDAD',
      activo:      (row[6] === true || String(row[6]).toUpperCase() === 'TRUE' || String(row[6]).trim() === '1'),
      esMaster:    masterId === '',
      masterId:    masterId,
      existencia:  0
    };
    ALMACENES_STOCK.forEach(function(alm) { item['e' + alm] = 0; });
    return item;
  }).filter(function(i) { return i.articuloId !== ''; });
}

/**
 * Invalida la caché del catálogo. Llamar tras sincronizar o al pulsar
 * "Actualizar catálogo" en la interfaz.
 */
function invalidarCacheCatalogo_() {
  cacheRemoveChunked_(CACHE_KEY_CATALOGO);
  CacheService.getScriptCache().remove(CACHE_KEY_SEARCH);
  return true;
}

/**
 * ----------------------------------------------------------------------------
 * HELPERS DE CACHÉ FRAGMENTADA
 * CacheService limita 100KB por entrada; el catálogo completo la excede.
 * ----------------------------------------------------------------------------
 */

function cachePutChunked_(key, str, ttlSeconds) {
  try {
    const cache = CacheService.getScriptCache();
    const total = Math.ceil(str.length / CACHE_CHUNK_SIZE);
    if (total > 40) return false; // Demasiado grande: se opera sin caché

    const partes = {};
    for (let i = 0; i < total; i++) {
      partes[key + '_' + i] = str.substring(i * CACHE_CHUNK_SIZE, (i + 1) * CACHE_CHUNK_SIZE);
    }
    partes[key + '_meta'] = String(total);
    cache.putAll(partes, ttlSeconds);
    return true;
  } catch (e) {
    Logger.log('Caché no disponible: ' + e.message);
    return false;
  }
}

function cacheGetChunked_(key) {
  try {
    const cache = CacheService.getScriptCache();
    const meta = cache.get(key + '_meta');
    if (!meta) return null;

    const total = parseInt(meta, 10);
    if (!total || total < 1) return null;

    const keys = [];
    for (let i = 0; i < total; i++) keys.push(key + '_' + i);

    const partes = cache.getAll(keys);
    let out = '';
    for (let i = 0; i < total; i++) {
      const p = partes[key + '_' + i];
      if (p === null || p === undefined) return null; // Fragmento expirado: caché inválida
      out += p;
    }
    return out;
  } catch (e) {
    return null;
  }
}

function cacheRemoveChunked_(key) {
  try {
    const cache = CacheService.getScriptCache();
    const meta = cache.get(key + '_meta');
    const keys = [key + '_meta'];
    if (meta) {
      const total = parseInt(meta, 10) || 0;
      for (let i = 0; i < total; i++) keys.push(key + '_' + i);
    }
    cache.removeAll(keys);
  } catch (e) {
    // Silencioso: invalidar caché nunca debe romper el flujo
  }
}

/**
 * ----------------------------------------------------------------------------
 * SECCIÓN 2: BÚSQUEDA DE PRODUCTOS
 * ----------------------------------------------------------------------------
 */

/**
 * Aplica los filtros del frontend sobre el catálogo en vivo.
 *
 * @param {Object} filtros
 *   texto             - Busca en ArticuloID y Nombre
 *   linea, clase      - Filtros exactos (vacío = todas)
 *   proveedorId       - Filtro exacto (vacío = todos)
 *   soloMasters       - Default TRUE. En false incluye presentaciones dependientes.
 *   incluirInactivos  - Default FALSE.
 *   soloConExistencia - Default FALSE. Limita a artículos con stock.
 *   almacen           - '', 101, 102, 202, 203 o 301. Aplica a soloConExistencia.
 *   limite            - 0 o ausente = SIN LÍMITE (antes había un tope fijo de 200).
 *   forceRefresh      - Fuerza relectura de SQL ignorando la caché.
 * @return {{items: Array, total: number, truncado: boolean, fuente: string, actualizado: string, error: string}}
 */
function buscarProductosAvanzadoEx(token, filtros) {
  // La puerta (Fase 0, tanda 2, C3; 26/11/2026): el catálogo se busca con sesión. El trabajo es buscarProductosAvanzadoEx_.
  _sesion_(token);
  return buscarProductosAvanzadoEx_(filtros);
}

function buscarProductosAvanzadoEx_(filtros) {
  filtros = filtros || {};

  const cat   = getCatalogoProductos_(filtros.forceRefresh === true);
  const items = cat.items || [];

  const texto  = String(filtros.texto  || '').toUpperCase().trim();
  const linea  = String(filtros.linea  || '').toUpperCase().trim();
  const clase  = String(filtros.clase  || '').toUpperCase().trim();
  const prov   = String(filtros.proveedorId || '').trim();

  const soloMasters       = (filtros.soloMasters !== false);       // default true
  const incluirInactivos  = (filtros.incluirInactivos === true);   // default false
  const soloConExistencia = (filtros.soloConExistencia === true);  // default false

  const almacen  = String(filtros.almacen || '').trim();
  const campoExi = (almacen && ALMACENES_STOCK.indexOf(parseInt(almacen, 10)) !== -1)
                   ? 'e' + parseInt(almacen, 10)
                   : 'existencia';

  const resultados = items.filter(function(p) {
    if (!incluirInactivos && !p.activo) return false;
    if (soloMasters && !p.esMaster) return false;
    if (linea && String(p.linea).toUpperCase().trim() !== linea) return false;
    if (clase && String(p.clase).toUpperCase().trim() !== clase) return false;
    if (prov  && String(p.proveedorId).trim() !== prov) return false;
    if (soloConExistencia && Math.abs(safeFloat_(p[campoExi])) < 0.0001) return false;

    if (texto) {
      const id   = String(p.articuloId).toUpperCase();
      const desc = String(p.descripcion).toUpperCase();
      if (id.indexOf(texto) === -1 && desc.indexOf(texto) === -1) return false;
    }
    return true;
  });

  // Límite OPCIONAL. Sin él se devuelve todo (necesario para conteos completos).
  const limite = parseInt(filtros.limite, 10) || 0;
  const total  = resultados.length;
  const salida = (limite > 0 && total > limite) ? resultados.slice(0, limite) : resultados;

  return {
    items:       salida,
    total:       total,
    truncado:    salida.length < total,
    fuente:      cat.fuente,
    actualizado: cat.actualizado,
    error:       cat.error || ''
  };
}

/**
 * Firma legacy: devuelve un array plano.
 * Se mantiene para los consumidores existentes (Modal_ExtraEjecucion).
 */
function buscarProductosAvanzado(token, filtros) {
  _sesion_(token);                                   // la puerta: con sesión (Fase 0, tanda 2, C3)
  return buscarProductosAvanzadoEx_(filtros).items;
}

/**
 * Líneas y clases disponibles, derivadas del catálogo en vivo.
 * Solo considera Masters activos, que es lo que se puede contar.
 */
function getFiltrosDisponibles_() {
  const cat = getCatalogoProductos_(false);
  const vistos = {};
  const pares = [];

  (cat.items || []).forEach(function(p) {
    if (!p.activo || !p.esMaster) return;
    const l = String(p.linea || '').trim();
    const c = String(p.clase || '').trim();
    if (!l || !c) return;

    const key = l + '|' + c;
    if (!vistos[key]) {
      vistos[key] = true;
      pares.push({ linea: l, clase: c });
    }
  });

  return pares.sort(function(a, b) {
    return a.linea.localeCompare(b.linea) || a.clase.localeCompare(b.clase);
  });
}

/**
 * Metadatos del catálogo para mostrar frescura en la interfaz.
 */
function getEstadoCatalogo_(forceRefresh) {
  const cat = getCatalogoProductos_(forceRefresh === true);
  const items = cat.items || [];

  let activos = 0, masters = 0;
  items.forEach(function(p) {
    if (p.activo) {
      activos++;
      if (p.esMaster) masters++;
    }
  });

  return {
    fuente:        cat.fuente,
    actualizado:   cat.actualizado,
    error:         cat.error || '',
    totalArticulos: items.length,
    activos:       activos,
    mastersActivos: masters
  };
}

/**
 * ----------------------------------------------------------------------------
 * SECCIÓN 3: PROVEEDORES
 * ----------------------------------------------------------------------------
 */

function getProveedoresCache_() {
  const config = getDbConfig_();

  try {
    const sql = "SELECT ProveedorID, Nombre FROM " + config.dbDpe +
                ".dbo.TsupProveedores WITH (NOLOCK) ORDER BY Nombre";
    const rows = ejecutarConsultaSQL_(sql);
    if (rows && rows.length > 0) {
      return rows.map(function(r) {
        return { id: String(r['ProveedorID'] || '').trim(), nombre: r['Nombre'] || '' };
      });
    }
  } catch (e) {
    Logger.log('⚠️ Proveedores en vivo no disponibles, usando snapshot: ' + e.message);
  }

  // Fallback al snapshot
  const sh = getWmsSheet_().getSheetByName(SHEET_PROVEEDORES);
  if (!sh || sh.getLastRow() < 2) return [];

  return sh.getRange(2, 1, sh.getLastRow() - 1, 2)
           .getDisplayValues()
           .map(function(r) { return { id: r[0], nombre: r[1] }; });
}

/**
 * ----------------------------------------------------------------------------
 * SECCIÓN 4: SINCRONIZACIÓN (SQL -> SHEETS)
 * El snapshot ya no alimenta el buscador; queda como respaldo offline y
 * como copia auditable del maestro.
 * ----------------------------------------------------------------------------
 */

function sincronizarMaestrosDesdeSQL_() {
  const ss = getWmsSheet_();

  try {
    // --- 1. PROVEEDORES ---
    const proveedores = getProveedoresCache_();
    const dataProv = proveedores.map(function(p) {
      return [String(p.id || '').trim(), p.nombre || ''];
    });

    const shProv = ss.getSheetByName(SHEET_PROVEEDORES) || ss.insertSheet(SHEET_PROVEEDORES);
    if (shProv.getLastRow() > 1) {
      shProv.getRange(2, 1, shProv.getLastRow() - 1, shProv.getLastColumn()).clearContent();
    }
    if (dataProv.length > 0) {
      shProv.getRange(2, 1, dataProv.length, 2).setValues(dataProv);
    }

    // --- 2. PRODUCTOS (desde el mismo catálogo en vivo que usa el buscador) ---
    const cat = getCatalogoProductos_(true);
    if (cat.fuente !== 'SQL') {
      throw new Error('No se pudo leer el catálogo desde SQL: ' + (cat.error || 'sin detalle'));
    }

    const dataProd = cat.items.map(function(p) {
      return [
        "'" + p.articuloId,          // 0. ArticuloID (texto forzado: evita notación científica)
        p.descripcion,               // 1. Nombre
        p.linea,                     // 2. Linea
        p.clase,                     // 3. Clase
        p.subclase,                  // 4. SubClase
        p.proveedorId,               // 5. ProveedorID
        p.activo ? 1 : 0,            // 6. Activo
        p.esMaster ? 0 : 1,          // 7. EsDependiente
        p.masterId,                  // 8. MasterID
        p.umb                        // 9. UMB
      ];
    });

    const shProd = ss.getSheetByName(SHEET_PRODUCTOS) || ss.insertSheet(SHEET_PRODUCTOS);
    shProd.clearContents();

    if (dataProd.length > 0) {
      const headers = [['ArticuloID', 'Nombre', 'Linea', 'Clase', 'SubClase', 'ProveedorID', 'Activo', 'EsDependiente', 'MasterID', 'UMB']];
      shProd.getRange(1, 1, 1, 10).setValues(headers);
      shProd.getRange(2, 1, dataProd.length, 10).setValues(dataProd);
    }

    return '✅ Sincronización Exitosa V17:\n- ' + dataProv.length + ' Proveedores\n- ' + dataProd.length + ' Productos.';

  } catch (e) {
    Logger.log('Error WS Sync: ' + e.message);
    throw new Error('Error durante la sincronización: ' + e.message);
  }
}

/**
 * ============================================================================
 * PRUEBA UNITARIA: Controller_Maestros
 * ============================================================================
 */
function TEST_Controller_Maestros_() {
  Logger.log('=== INICIANDO PRUEBA DE CONTROLLER_MAESTROS V17 ===');
  try {
    Logger.log('1) Catálogo en vivo (forzando lectura SQL)...');
    const cat = getCatalogoProductos_(true);
    Logger.log('   Fuente: ' + cat.fuente + ' | Artículos: ' + cat.items.length);
    if (cat.error) Logger.log('   ⚠️ ' + cat.error);
    if (cat.items.length > 0) Logger.log('   📦 Muestra: ' + JSON.stringify(cat.items[0]));

    Logger.log('2) Estado del catálogo...');
    Logger.log('   ' + JSON.stringify(getEstadoCatalogo_(false)));

    Logger.log('3) Búsqueda SIN filtros (debe devolver TODOS los Masters activos)...');
    const todos = buscarProductosAvanzadoEx_({});
    Logger.log('   Total: ' + todos.total + ' | Truncado: ' + todos.truncado);
    if (todos.total <= 200) {
      Logger.log('   ⚠️ Revisar: se esperaban más de 200 Masters activos.');
    } else {
      Logger.log('   ✅ Tope de 200 eliminado correctamente.');
    }

    Logger.log('4) Búsqueda con límite explícito (20)...');
    const limitado = buscarProductosAvanzadoEx_({ limite: 20 });
    Logger.log('   Devueltos: ' + limitado.items.length + ' de ' + limitado.total + ' | Truncado: ' + limitado.truncado);

    Logger.log('5) Filtros Línea/Clase disponibles...');
    Logger.log('   Pares Linea|Clase: ' + getFiltrosDisponibles_().length);

    Logger.log('6) Proveedores...');
    Logger.log('   Proveedores: ' + getProveedoresCache_().length);

    Logger.log('=== PRUEBA FINALIZADA CON ÉXITO ===');
  } catch (error) {
    Logger.log('❌ ERROR DURANTE LA PRUEBA: ' + error.message);
  }
}

// ── Las puertas de lo común (Fase 0, tanda 2, C8; 30/11/2026) ────────────────────────────────────────────────────────
// Las pide la página al entrar (initData), ya con la persona dentro. Piden la sesión y llaman a su trabajo.

function getFiltrosDisponibles(token) {
  _sesion_(token);
  return getFiltrosDisponibles_();
}

function getProveedoresCache(token) {
  _sesion_(token);
  return getProveedoresCache_();
}
