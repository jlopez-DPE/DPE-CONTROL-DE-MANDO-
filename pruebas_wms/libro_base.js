// libro_base.js — Un WMS de prueba: las pestañas con sus encabezados reales, usuarios y sesiones.
'use strict';
const path = require('node:path');
const L = require(path.resolve(__dirname, '..', 'WMS - CLON', 'Turnos_Logica.js'));

const HEADER = ['ConteoID', 'FechaCreacion', 'TipoOrigen', 'ReferenciaOrigen', 'AlmacenID', 'Estado', 'UsuarioAsignado', 'Prioridad',
  'FechaCierre', 'MotivoCierre', 'ReferenciaERP_Cierre', 'HoraLlegada', 'HoraSalida', 'Transporte_Datos', 'ConteoPadreID',
  'EntradaERP_Datos', 'Estado_Logistica'];
const DETALLE = ['DetalleID', 'ConteoID', 'ArticuloID', 'Descripcion', 'UMB_Principal', 'Cantidad_Esperada', 'Stock_Snapshot',
  'Costo_Snapshot', 'Conteo_Cajas', 'Conteo_Unidades', 'Cantidad_Averiada', 'Comentario_Linea', 'Total_Convertido', 'Factor_Caja',
  'Diferencia', 'Metadata_Ordenes', 'Cantidad_Recibida_Logistica'];
const HISTORIAL = ['Fecha Registro', 'Conteo ID', 'Referencia', 'Proveedor', 'Almacén', 'Usuario', 'Placa Vehículo', 'Nombre Chofer',
  'Hora Llegada', 'Hora Salida', 'Documentos', 'Total Esperado', 'Total Recibido', 'Diferencia Global', 'Total Averías', 'URLs Fotos'];
const USUARIOS = ['UsuarioID', 'NombreCompleto', 'Password', 'Almacenes', 'Rol', 'Activo', 'PermisosVista', 'EmailNotificacion'];

/** Arma las pestañas y deja tres sesiones: encargado 7 (101), encargado 8 (101) y ADMIN 1. */
function armarLibro(gas, opciones) {
  opciones = opciones || {};
  gas.hoja('WMS_Usuarios', [USUARIOS,
    ['1', 'Admin General', 'x', '101,202,203', 'ADMIN', true, 'monitor,recepcion,logistica', 'admin@prueba.test'],
    ['7', 'Encargado Uno', 'x', '101', 'ALMACEN', true, 'recepcion,logistica,conteo', 'enc1@prueba.test'],
    ['8', 'Encargado Dos', 'x', '101', 'ALMACEN', true, 'recepcion,logistica', 'enc2@prueba.test'],
    ['9', 'Encargado 202', 'x', '202', 'ALMACEN', true, 'recepcion', 'enc202@prueba.test'],
    ['20', 'Compras Uno', 'x', '101,202', 'COMPRAS', true, 'logistica', 'compras101@prueba.test'],
    ['21', 'Compras Dos', 'x', '203', 'COMPRAS', true, 'logistica', 'compras203@prueba.test'],
    ['22', 'Compras Baja', 'x', '101', 'COMPRAS', false, 'logistica', 'baja@prueba.test']]);
  gas.hoja('WMS_Conteos_Header', [HEADER]);
  gas.hoja('WMS_Conteos_Detalle', [DETALLE]);
  gas.hoja('WMS_Logistica_Historial', [HISTORIAL]);
  gas.hoja('WMS_Diferencias', [L.TURNOS_DIFERENCIAS_COLUMNAS.slice()]);
  gas.hoja('WMS_OC_Enlaces', [L.TURNOS_OC_ENLACES_COLUMNAS.slice()]);
  if (opciones.conPestana !== false) gas.hoja('WMS_Recepcion_Llegada', [L.TURNOS_COLUMNAS.slice()]);
  gas.props.set('WS_URL_DPE', 'http://sic-de-prueba');
  gas.props.set('WS_URL_SIC', 'http://sic-de-prueba');
  gas.props.set('DB_NAME_DPE', 'dbSICdPlasticosEdison2020');
  gas.props.set('TURNOS_ACTIVO', 'SI');
  gas.props.set('TURNOS_HORARIO', 'D-S 00:00-24:00');
  gas.props.set('TURNOS_TRANSPORTE', 'HTTP');
  gas.props.set('TURNOS_URL', 'http://servicio-de-prueba');
  gas.props.set('TURNOS_API_CLAVE', 'clave-de-prueba');
  const fotos = gas.drive.servicio.getFolderById(new gas.drive.Carpeta('Logistica').getId());
  gas.props.set('DRIVE_FOLDER_ID', fotos.getId());
  const sesion = (token, id, almacenes) => gas.cache.set('wms_tok_' + token, JSON.stringify({ id, almacenes, verMoneda: false, verIA: false }));
  sesion('tok7', '7', ['101']);
  sesion('tok8', '8', ['101']);
  sesion('tok1', '1', ['101', '202', '203']);
  sesion('tok9', '9', ['202']);
  return { carpetaFotos: fotos };
}

module.exports = { armarLibro, HEADER, DETALLE, HISTORIAL, USUARIOS };
