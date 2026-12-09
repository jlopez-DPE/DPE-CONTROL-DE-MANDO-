/**
 * ============================================================================
 * WMS UNIFIED V15.3 - SETUP Y ESTRUCTURA DE BD (WMS_Setup.gs)
 * ============================================================================
 * Responsabilidad: Crear hojas, definir columnas y generar el menú Admin.
 * ACTUALIZACIÓN V15.3: 
 * - Soporte oficial para Logística "Doble Verdad" (Col Q vs Col J).
 * - Estructuras JSON ampliadas para múltiples archivos en Transporte y Cierre.
 */

const WMS_VERSION_SETUP = '15.3 (Unified Logística Final)';

/**
 * Se ejecuta automáticamente al abrir el Spreadsheet.
 * Crea el menú personalizado en la barra superior.
 */
function onOpen() {
  const ui = SpreadsheetApp.getUi();
  const menu = ui.createMenu('WMS Admin V15');
  
  menu.addItem('⚡ Actualizar Estructura BD (V15.3)', 'ejecutarSetupDesdeMenu');
  menu.addSeparator();
  
  // Conectamos con la función de Controller_Maestros.gs
  menu.addItem('🔄 Sincronizar Maestros SQL', 'wrapperSincronizacionSQL');
  // Fase 0 (26/11/2026): la conexión al SIC solo se configura desde aquí; desde el web app no corre.
  menu.addItem('🔌 Configurar conexión SIC', 'menuConfigurarConexionSIC');


  menu.addSeparator();
  // Solo para el entorno de pruebas. Ver Setup_Clon.js: lee de producción,
  // nunca escribe en ella.
  var clon = ui.createMenu('🧪 Entorno de pruebas');
  clon.addItem('Traer datos desde producción', 'prepararClon');
  clon.addItem('Anonimizar usuarios del clon', 'anonimizarUsuarios');
  clon.addItem('Olvidar el origen guardado', 'olvidarOrigenDelClon');
  // La autoprueba (Autoprueba_Clon.js) es un archivo solo del clon: donde no viaja, su renglón del menú no aparece.
  if (typeof autopruebaMenu === 'function') clon.addItem('Autoprueba: instalar o quitar su reloj', 'autopruebaMenu');
  if (typeof autopruebaVencerPRB3 === 'function') clon.addItem('Reingreso: vencer la sesión de PRB3 un minuto', 'autopruebaVencerPRB3');
  if (typeof autopruebaPoliticaB === 'function') clon.addItem('Política: registrar «b» como PRB2', 'autopruebaPoliticaB');
  if (typeof autopruebaDuenoPRB1 === 'function') clon.addItem('Recuento: PRB1 dueño de Inventario del 101 (poner o quitar)', 'autopruebaDuenoPRB1');
  // M2, bloque 1 (02/12/2026): los niveles, los usuarios de prueba de Facturación y «Quién responde» lleno. Solo del clon.
  if (typeof clonResponsablesDePrueba === 'function') clon.addItem('Centro de mando: poner los responsables de prueba', 'clonResponsablesDePrueba');
  menu.addSubMenu(clon);

  menu.addSeparator();
  // Regla de la dirección (01/12/2026): los relojes se instalan desde el libro. Así corren el código del editor
  // («Encabezado»); uno instalado desde el web app se queda con la versión publicada de ese día.
  menu.addItem('⏱️ Reinstalar el reloj del Centro de mando', 'menuRelojMando');

  menu.addSeparator();
  menu.addItem('ℹ️ Ver versión WMS', 'mostrarVersionWms');
  menu.addToUi();
}

/**
 * Wrapper seguro para llamar a la sincronización.
 * Verifica que el módulo Controller_Maestros esté cargado.
 */
function wrapperSincronizacionSQL() {
  // Fase 0 (26/11/2026): sigue pública porque el menú la busca por su nombre, pero solo corre desde el libro.
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  const ui = SpreadsheetApp.getUi();
  const resp = ui.alert(
    'Confirmar Sincronización',
    '¿Desea descargar los catálogos actualizados desde SQL?\nEsto borrará la caché local de productos.',
    ui.ButtonSet.YES_NO
  );
  
  if (resp !== ui.Button.YES) return;

  try {
    // Aseguramos que la estructura de hojas exista antes de escribir
    crearEstructuraBaseDatos_();
    
    if (typeof sincronizarMaestrosDesdeSQL_ === 'function') {
      const resultado = sincronizarMaestrosDesdeSQL_(); // Función de Controller_Maestros.gs
      ui.alert('✅ Sincronización Completada', resultado, ui.ButtonSet.OK);
    } else {
      ui.alert('⚠️ Error Crítico', 'No se encontró el módulo "Controller_Maestros".\nVerifique que el archivo .gs esté guardado.', ui.ButtonSet.OK);
    }
  } catch (e) {
    ui.alert('❌ Error', e.message, ui.ButtonSet.OK);
  }
}

/**
 * La conexión al SIC (Setup_Conexion.js) se guarda solo desde el menú del libro. configurarConexionSIC_ es privada: el
 * navegador no la puede llamar. Esta sigue pública porque el menú la busca por su nombre, con su guardia.
 */
function menuConfigurarConexionSIC() {
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  const ui = SpreadsheetApp.getUi();
  const resp = ui.alert('Configurar conexión SIC',
    '¿Guardar otra vez la conexión al SIC con los valores de Setup_Conexion y probarla?', ui.ButtonSet.YES_NO);
  if (resp !== ui.Button.YES) return;
  try {
    const bien = configurarConexionSIC_();
    ui.alert(bien ? '✅ Conexión guardada' : '⚠️ Conexión guardada, pero no responde',
             'El detalle está en el registro de ejecuciones del proyecto.', ui.ButtonSet.OK);
  } catch (e) {
    ui.alert('❌ Error', e.message, ui.ButtonSet.OK);
  }
}

/**
 * Quita el reloj del Centro de mando que haya y lo instala desde el libro (regla de la dirección del 01/12/2026). Un reloj
 * instalado desde el web app corre la versión publicada el día que se instaló, no el código de hoy; desde el libro corre
 * siempre el código del editor. Pública porque el menú la busca por su nombre; solo corre desde el libro.
 */
function menuRelojMando() {
  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');
  const ui = SpreadsheetApp.getUi();
  const resp = ui.alert('Reloj del Centro de mando',
    'Se quita el reloj que haya y se instala otro desde el libro: así corre siempre el código del editor, no la versión de un día.\n\n¿Reinstalarlo?',
    ui.ButtonSet.YES_NO);
  if (resp !== ui.Button.YES) return;
  try {
    ui.alert('✅ Reloj reinstalado', _mandoInstalarDisparador_(), ui.ButtonSet.OK);
  } catch (e) {
    ui.alert('❌ No se pudo', e.message + '\n\nSi este proyecto no deja crear relojes por código, se crea a mano en el editor: ' +
             'Activadores → Añadir activador → ' + MANDO_DISPARADOR + ', cada ' + MANDO_CADA_MIN + ' minutos.', ui.ButtonSet.OK);
  }
}

function ejecutarSetupDesdeMenu() {
  const res = crearEstructuraBaseDatos_();
  SpreadsheetApp.getUi().alert(res);
}

function mostrarVersionWms() {
  SpreadsheetApp.getUi().alert('WMS DPE Unified', 'Versión Setup: ' + WMS_VERSION_SETUP + '\nVerifique Config.gs para versión de API.', SpreadsheetApp.getUi().ButtonSet.OK);
}

/**
 * CORE: Define y crea las tablas (Hojas) del sistema.
 * Es NO destructivo: Agrega columnas faltantes, no borra datos.
 */
function crearEstructuraBaseDatos_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const log = [];
  let cambios = 0;

  // DEFINICIÓN DE ESQUEMA V15.3
  const estructura = {
    // 1. Configuración General
    'WMS_Config': ['Clave', 'Valor', 'Descripción'],

    // 2. Control de Acceso (Auth.gs)
    'WMS_Usuarios': [
      'UsuarioID',          // A: Login (admin, jperez)
      'NombreCompleto',     // B: Visual
      'Password',           // C: Credenciales
      'Almacenes',          // D: CSV permisos "101,102"
      'Rol',                // E: "ADMIN", "COMPRAS", "ALMACEN" (Crítico V15.3)
      'Activo',             // F: TRUE/FALSE
      'PermisosVista',      // G: "dashboard,recepcion,logistica..."
      'EmailNotificacion',  // H: Correo para alertas
      'VerMoneda',          // I: TRUE/FALSE — ver valores en moneda (RD$/costos). Vacío = por rol
      'VerIA'               // J: TRUE/FALSE — usar Sugerencias IA. Vacío = por rol (ADMIN/GERENCIA/FINANZAS/COMPRAS)
    ],

    // 3. Maestros (Controller_Maestros.gs)
    'WMS_Maestro_Proveedores': ['ProveedorID', 'Nombre'],
    'WMS_Maestro_Productos': [
      'ArticuloID', 
      'Nombre', 
      'Linea', 
      'Clase', 
      'SubClase', 
      'ProveedorID', 
      'Activo', 
      'EsDependiente', 
      'MasterID',   
      'UMB'         
    ],

    // 4. Cabecera de Tareas (Controller_Inventario/Recepcion/Logistica)
    'WMS_Conteos_Header': [
      'ConteoID',             // A (1)
      'FechaCreacion',        // B (2)
      'TipoOrigen',           // C (3)
      'ReferenciaOrigen',     // D (4)
      'AlmacenID',            // E (5)
      'Estado',               // F (6) -> ESTADO OPERATIVO (ALMACÉN)
      'UsuarioAsignado',      // G (7)
      'Prioridad',            // H (8)
      'FechaCierre',          // I (9)
      'MotivoCierre',         // J (10)
      'ReferenciaERP_Cierre', // K (11)
      'HoraLlegada',          // L (12)
      'HoraSalida',           // M (13)
      'Transporte_Datos',     // N (14)
      'ConteoPadreID',        // O (15)
      'EntradaERP_Datos',     // P (16)
      'Estado_Logistica'      // Q (17) -> NUEVO: ESTADO ADMINISTRATIVO (COMPRAS)
    ],

    // 5. Detalle de Items
    'WMS_Conteos_Detalle': [
      'DetalleID',                   // A (1) PK UUID
      'ConteoID',                    // B (2) FK
      'ArticuloID',                  // C (3)
      'Descripcion',                 // D (4)
      'UMB_Principal',               // E (5)
      'Cantidad_Esperada',           // F (6) (OC)
      'Stock_Snapshot',              // G (7) 
      'Costo_Snapshot',              // H (8)
      'Conteo_Cajas',                // I (9) (Legacy)
      'Conteo_Unidades',             // J (10) AUDITORÍA FÍSICA (Verdad 1)
      'Cantidad_Averiada',           // K (11) LOGÍSTICA AVERÍA
      'Comentario_Linea',            // L (12)
      'Total_Convertido',            // M (13) Total Auditoría
      'Factor_Caja',                 // N (14)
      'Diferencia',                  // O (15) Calculado
      'Metadata_Ordenes',            // P (16) JSON
      'Cantidad_Recibida_Logistica'  // Q (17) LOGÍSTICA ENTRADA REAL (Verdad 2)
    ],

    // 6. Historial Logístico Consolidado (Opcional, para reportes planos)
    'WMS_Logistica_Historial': [
      'Fecha Registro', 'Conteo ID', 'Referencia', 'Proveedor', 'Almacén', 'Usuario', 
      'Placa Vehículo', 'Nombre Chofer', 'Hora Llegada', 'Hora Salida', 'Documentos', 
      'Total Esperado', 'Total Recibido', 'Diferencia Global', 'Total Averías', 'URLs Fotos'
    ],

    // 7. Turnos de llegada (etapa 2, Controller_Turnos.js). SOLO EN EL CLON: en producción no
    // debe aparecer hasta que el cierre la declare opcional (extraer_wms.py), o detiene la carga.
    // Las columnas son las de Turnos_Logica.js (TURNOS_COLUMNAS), en el mismo orden.
    'WMS_Recepcion_Llegada': TURNOS_COLUMNAS.slice(),

    // 8. Diferencias del servicio de recepción (corte 3, C5, Controller_Diferencias.js): una fila por diferencia,
    // la escribe el servicio (copia diferencia.fila); aquí se decide. Columnas de Turnos_Logica.js.
    'WMS_OC_Enlaces': TURNOS_OC_ENLACES_COLUMNAS.slice(),
    'WMS_Diferencias': TURNOS_DIFERENCIAS_COLUMNAS.slice()
  };

  // PROCESO DE CREACIÓN / ACTUALIZACIÓN
  for (const nombre in estructura) {
    const colsEsperadas = estructura[nombre];
    let hoja = ss.getSheetByName(nombre);

    if (!hoja) {
      hoja = ss.insertSheet(nombre);
      log.push('✨ Hoja creada: ' + nombre);
      cambios++;
    }

    // Verificar cabeceras existentes
    let lastCol = hoja.getLastColumn();
    let headersActuales = [];
    if (lastCol > 0) {
      headersActuales = hoja.getRange(1, 1, 1, lastCol).getValues()[0].map(String);
    }

    const nuevasColumnas = [];
    
    // Buscar faltantes
    for (let i = 0; i < colsEsperadas.length; i++) {
      const esperado = colsEsperadas[i];
      const existe = headersActuales.some(h => h.toLowerCase() === String(esperado).toLowerCase());
      if (!existe) {
        nuevasColumnas.push(esperado);
      }
    }

    // Insertar faltantes al final
    if (nuevasColumnas.length > 0) {
      hoja.getRange(1, headersActuales.length + 1, 1, nuevasColumnas.length).setValues([nuevasColumnas]);
      
      // Aplicar estilos al Header (Slate-100 bold)
      try {
        const rangoHeader = hoja.getRange(1, 1, 1, hoja.getLastColumn());
        rangoHeader
          .setFontWeight('bold')
          .setBackground('#f1f5f9')
          .setBorder(true, true, true, true, true, true)
          .setHorizontalAlignment('center');
        hoja.setFrozenRows(1);
      } catch (e) {}

      log.push('➕ Columna(s) en ' + nombre + ': ' + nuevasColumnas.join(', '));
      cambios++;
    }
  }

  if (cambios) {
    return '✅ Estructura actualizada a V15.3:\n' + log.join('\n');
  } else {
    return '✅ Estructura correcta (V15.3 Ready). No se requirieron cambios.';
  }
}