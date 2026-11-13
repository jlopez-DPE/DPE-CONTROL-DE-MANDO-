-- 016_aud.sql - Las vistas aud (etapa 5, E6; plan 10.1): el contrato de solo lectura con la auditoría y el análisis
-- (Excel por ODBC con el login aud_lector, el bot de auditoría). Sin fotos ni documentos (bytes), sin direcciones de
-- Telegram, sin correos, sin hashes ni tokens. Cada vista y columna está documentada en planificacion/etapa-05/diccionario-aud.md.
-- Se crean también en la base de pruebas con el prefijo, como todo lo demás; el login solo existe en la base real (preparar_base.py).
IF SCHEMA_ID('{p}aud') IS NULL EXEC('CREATE SCHEMA [{p}aud]');
GO

IF OBJECT_ID('[{p}aud].recepciones', 'V') IS NOT NULL DROP VIEW [{p}aud].recepciones;
GO
CREATE VIEW [{p}aud].recepciones AS
SELECT r.rec_id, r.turno_id, r.viaje_id, r.almacen, r.proveedor_id, r.proveedor_nombre, r.proveedor_rnc, r.factura, r.estado, r.referencia,
       r.creada_en, r.creada_por, r.encargado_id, r.placa, r.placa_motivo, r.chofer, r.hora_llegada, r.hora_salida, r.salida_origen,
       r.llegada_iniciada_en, r.llegada_contada_en, r.llegada_contada_por, r.recibida_en, r.recibida_por, r.cerrada_en, r.cancelada_motivo, r.cancelada_por,
       r.entrada_erp, r.entrada_erp_id, r.entrada_erp_base, r.entrada_erp_fecha, r.entrada_erp_factura, r.entrada_erp_fuente, r.entrada_erp_en, r.entrada_avisada_en,
       (SELECT COUNT(*) FROM [{p}rec].linea l WHERE l.rec_id = r.rec_id AND l.vino = 1) AS productos,
       (SELECT COUNT(*) FROM [{p}rec].linea l WHERE l.rec_id = r.rec_id AND l.no_esperado = 1) AS no_esperados,
       e.tipo AS entrega_tipo, e.faltantes AS entrega_faltantes, e.sobrantes AS entrega_sobrantes, e.confirmada_por AS entrega_confirmada_por
FROM [{p}rec].recepcion r LEFT JOIN [{p}rec].entrega e ON e.rec_id = r.rec_id;
GO

IF OBJECT_ID('[{p}aud].lineas', 'V') IS NOT NULL DROP VIEW [{p}aud].lineas;
GO
CREATE VIEW [{p}aud].lineas AS
SELECT l.linea_id, l.rec_id, r.almacen, r.proveedor_nombre, r.estado AS rec_estado, l.orden, l.master_id, l.descripcion, l.umb, l.esperado, l.vino, l.no_esperado,
       l.autorizacion, l.autorizado_por, l.autorizado_en, l.recibido, l.averiado, l.sobrante, l.sobrante_tipo, l.recibido_por, l.recibido_en, l.costo_oc, l.comentario,
       CASE WHEN l.recibido IS NULL OR l.no_esperado = 1 THEN NULL WHEN l.esperado - l.recibido > 0 THEN l.esperado - l.recibido ELSE 0 END AS falta,
       CASE WHEN l.costo_oc IS NULL OR l.recibido IS NULL OR l.no_esperado = 1 THEN NULL WHEN l.esperado - l.recibido > 0 THEN (l.esperado - l.recibido) * l.costo_oc ELSE 0 END AS falta_rd,
       CASE WHEN l.costo_oc IS NULL THEN NULL ELSE ISNULL(l.averiado, 0) * l.costo_oc END AS averiado_rd,
       STUFF((SELECT ', ' + o.orden_oc FROM [{p}rec].linea_oc o WHERE o.linea_id = l.linea_id ORDER BY o.fecha_oc, o.orden_oc FOR XML PATH('')), 1, 2, '') AS ocs
FROM [{p}rec].linea l JOIN [{p}rec].recepcion r ON r.rec_id = l.rec_id;
GO

IF OBJECT_ID('[{p}aud].lineas_oc', 'V') IS NOT NULL DROP VIEW [{p}aud].lineas_oc;
GO
CREATE VIEW [{p}aud].lineas_oc AS
SELECT o.linea_id, l.rec_id, l.master_id, o.orden_oc, o.fecha_oc, o.pendiente_sic, o.esperado, o.recibido
FROM [{p}rec].linea_oc o JOIN [{p}rec].linea l ON l.linea_id = o.linea_id;
GO

IF OBJECT_ID('[{p}aud].turnos', 'V') IS NOT NULL DROP VIEW [{p}aud].turnos;
GO
CREATE VIEW [{p}aud].turnos AS
SELECT t.id AS turno_id, t.puerta, t.almacen, t.fecha, t.numero, t.llegada, t.chofer, t.placa, t.placa_motivo, t.placa_motivo_texto, t.factura, t.estado, t.entregado_en, t.wms_id,
       t.proveedor_id, t.proveedor_nombre, t.empresa_texto, t.estado_cola, t.hora_estimada, t.delante, t.fuera_de_horario, t.llamado_en, t.atencion_inicio, t.atencion_fin,
       t.salida, t.salida_origen, t.cancelado_por, t.atendido_por, t.viaje_id, t.ocs_declaradas, t.rec_lineas, t.rec_unidades, t.creado, t.actualizado,
       (SELECT COUNT(*) FROM [{p}turnos].fotos f WHERE f.turno_id = t.id) AS fotos,
       (SELECT TOP 1 rr.rec_id FROM [{p}rec].recepcion rr WHERE rr.turno_id = t.id AND rr.estado <> 'Cancelada' ORDER BY rr.creada_en DESC) AS rec_id
FROM [{p}turnos].turnos t;
GO

IF OBJECT_ID('[{p}aud].turno_eventos', 'V') IS NOT NULL DROP VIEW [{p}aud].turno_eventos;
GO
CREATE VIEW [{p}aud].turno_eventos AS
SELECT e.id AS evento_turno_id, e.turno_id, t.almacen, t.numero, e.tipo, e.hora, e.usuario, e.origen, e.wms_id, e.recibido
FROM [{p}turnos].eventos e JOIN [{p}turnos].turnos t ON t.id = e.turno_id;
GO

IF OBJECT_ID('[{p}aud].viajes', 'V') IS NOT NULL DROP VIEW [{p}aud].viajes;
GO
CREATE VIEW [{p}aud].viajes AS
SELECT v.viaje_id, v.almacen, v.proveedor_id, v.proveedor_nombre, v.fecha, v.avisado_en, v.distancia_km, v.llegada_estimada, v.estimacion_fuente, v.estado, v.turno_id,
       v.llego_en, v.vencido_en, v.cancelado_en, v.cancelado_por, v.codigo_origen, v.ligado_por,
       STUFF((SELECT ', ' + o.orden_id FROM [{p}turnos].viaje_oc o WHERE o.viaje_id = v.viaje_id ORDER BY o.orden_id FOR XML PATH('')), 1, 2, '') AS ordenes
FROM [{p}turnos].viaje v;
GO

IF OBJECT_ID('[{p}aud].conteos', 'V') IS NOT NULL DROP VIEW [{p}aud].conteos;
GO
CREATE VIEW [{p}aud].conteos AS
SELECT c.conteo_id, c.rec_id, c.tipo, c.numero, c.padre_id, c.almacen, c.estado, c.provisional, c.viaje_id, c.proveedor_nombre, c.asignado_a, c.tomado_en, c.iniciado_en,
       c.finalizado_en, c.cerrado_en, c.motivo_cierre, c.referencia_sic, c.cerrado_por, c.contado_por, c.creado_en, c.creado_por, c.confirmado_en, c.descartado_motivo,
       c.heredado_de, c.heredado_por,
       (SELECT COUNT(*) FROM [{p}rec].conteo_linea l WHERE l.conteo_id = c.conteo_id) AS productos,
       (SELECT SUM(ABS(ISNULL(l.impacto_rd, 0))) FROM [{p}rec].conteo_linea l WHERE l.conteo_id = c.conteo_id) AS impacto_rd
FROM [{p}rec].conteo c;
GO

IF OBJECT_ID('[{p}aud].conteo_lineas', 'V') IS NOT NULL DROP VIEW [{p}aud].conteo_lineas;
GO
CREATE VIEW [{p}aud].conteo_lineas AS
SELECT l.conteo_id, c.rec_id, c.tipo AS conteo_tipo, c.numero AS conteo_numero, c.almacen, l.master_id, l.detalle_id, l.linea_id, l.orden, l.descripcion, l.umb,
       l.stock_foto, l.costo_foto, l.foto_en, l.recibido_sin_sic, l.sin_sic_detalle, l.contado_presentaciones, l.fisico_total, l.diferencia, l.impacto_rd,
       l.contado_por, l.contado_en, l.estado_linea
FROM [{p}rec].conteo_linea l JOIN [{p}rec].conteo c ON c.conteo_id = l.conteo_id;
GO

IF OBJECT_ID('[{p}aud].diferencias', 'V') IS NOT NULL DROP VIEW [{p}aud].diferencias;
GO
CREATE VIEW [{p}aud].diferencias AS
SELECT d.dif_id, d.rec_id, d.almacen, d.master_id, d.conteo_id, d.cantidad, d.impacto_rd, d.motivo_id, m.nombre AS motivo_nombre, d.motivo_texto, d.salida, d.estado,
       d.creada_en, d.decidida_por, d.decidida_en, r.proveedor_nombre
FROM [{p}rec].diferencia d LEFT JOIN [{p}rec].motivo_diferencia m ON m.motivo_id = d.motivo_id LEFT JOIN [{p}rec].recepcion r ON r.rec_id = d.rec_id;
GO

IF OBJECT_ID('[{p}aud].ajustes', 'V') IS NOT NULL DROP VIEW [{p}aud].ajustes;
GO
CREATE VIEW [{p}aud].ajustes AS
SELECT a.ajuste_id, a.dif_id, a.rec_id, a.conteo_id, a.almacen, a.master_id, a.cantidad, a.monto_rd, a.requiere_gerencia, a.estado, a.propuesto_por, a.propuesto_en,
       a.aprobado_por, a.aprobado_en, a.rechazado_por, a.rechazado_en, a.rechazado_motivo, a.referencia_sic, a.referencia_por, a.referencia_en
FROM [{p}rec].ajuste a;
GO

IF OBJECT_ID('[{p}aud].investigaciones', 'V') IS NOT NULL DROP VIEW [{p}aud].investigaciones;
GO
CREATE VIEW [{p}aud].investigaciones AS
SELECT i.inv_id, i.dif_id, i.rec_id, i.conteo_id, i.almacen, i.master_id, i.estado, i.abierta_por, i.abierta_en, i.vence_en, i.auditor_id, i.tomada_en, i.cerrada_por,
       i.cerrada_en, i.hallazgo, i.accion, i.aviso_previo, i.aviso_vencida
FROM [{p}rec].investigacion i;
GO

IF OBJECT_ID('[{p}aud].entregas', 'V') IS NOT NULL DROP VIEW [{p}aud].entregas;
GO
CREATE VIEW [{p}aud].entregas AS
SELECT e.rec_id, r.almacen, r.proveedor_nombre, e.tipo, e.declarada, e.nota, e.foto_conduce_id, e.faltantes, e.sobrantes, e.confirmada_por, e.confirmada_en,
       e.decision_compras, e.decision_nota, e.decidido_por, e.decidido_en
FROM [{p}rec].entrega e JOIN [{p}rec].recepcion r ON r.rec_id = e.rec_id;
GO

IF OBJECT_ID('[{p}aud].avisos', 'V') IS NOT NULL DROP VIEW [{p}aud].avisos;
GO
CREATE VIEW [{p}aud].avisos AS
SELECT e.evento_id, e.tipo, e.entidad, e.entidad_id, e.almacen, e.creado_en, e.atendido_en, e.atendido_por, e.atendido_con,
       a.aviso_id, a.destinatario_id, a.canal, a.clase, a.estado, a.programado_para, a.enviado_en, a.intentos, a.error, a.suena, a.texto,
       CASE WHEN a.clase = 'aviso' AND a.enviado_en IS NOT NULL AND e.atendido_en IS NOT NULL AND e.atendido_por NOT IN ('', 'sistema')
            THEN CAST(DATEDIFF(second, a.enviado_en, e.atendido_en) AS float) / 60.0 END AS tiempo_respuesta_min
FROM [{p}av].evento e LEFT JOIN [{p}av].aviso a ON a.evento_id = e.evento_id;
GO

IF OBJECT_ID('[{p}aud].movimientos', 'V') IS NOT NULL DROP VIEW [{p}aud].movimientos;
GO
CREATE VIEW [{p}aud].movimientos AS
SELECT m.mov_id, m.ts, m.entidad, m.entidad_id, m.accion, m.de_estado, m.a_estado, m.actor_id, m.actor_origen, m.datos
FROM [{p}bit].movimiento m;
GO

IF OBJECT_ID('[{p}aud].copias', 'V') IS NOT NULL DROP VIEW [{p}aud].copias;
GO
CREATE VIEW [{p}aud].copias AS
SELECT c.seq, c.tipo, c.rec_id, c.turno_id, c.almacen, c.creado_en, c.aplicado_en, c.aplicado_por, LEN(c.datos) AS datos_largo, c.datos
FROM [{p}copia].cambio c;
GO

IF OBJECT_ID('[{p}aud].documentos', 'V') IS NOT NULL DROP VIEW [{p}aud].documentos;
GO
CREATE VIEW [{p}aud].documentos AS
SELECT d.documento_id, d.rec_id, d.tipo, d.numero, d.lineas, d.nombre, d.mime, d.bytes, d.sha256, d.creado_por, d.creado_en, d.origen
FROM [{p}rec].documento d;
GO

IF OBJECT_ID('[{p}aud].fotos', 'V') IS NOT NULL DROP VIEW [{p}aud].fotos;
GO
CREATE VIEW [{p}aud].fotos AS
SELECT f.foto_id, f.rec_id, f.uso, f.linea_id, f.tipo, f.bytes, f.sha256, f.subida_por, f.subida_en, f.url_wms, CASE WHEN f.datos IS NULL THEN 0 ELSE 1 END AS con_datos
FROM [{p}rec].foto f;
GO

IF OBJECT_ID('[{p}aud].usuarios', 'V') IS NOT NULL DROP VIEW [{p}aud].usuarios;
GO
CREATE VIEW [{p}aud].usuarios AS
SELECT u.usuario_id, u.nombre, u.rol, u.almacenes, u.activo, u.copiado_en,
       STUFF((SELECT ', ' + f.funcion + CASE WHEN ISNULL(f.almacenes, '') <> '' THEN ' ' + f.almacenes ELSE '' END FROM [{p}id].funcion f WHERE f.usuario_id = u.usuario_id AND f.activa = 1 ORDER BY f.funcion FOR XML PATH('')), 1, 2, '') AS funciones,
       CASE WHEN EXISTS (SELECT 1 FROM [{p}id].vinculo v WHERE v.usuario_id = u.usuario_id AND v.desactivado_en IS NULL) THEN 1 ELSE 0 END AS con_telegram
FROM [{p}id].usuario_wms u;
GO

IF OBJECT_ID('[{p}aud].errores', 'V') IS NOT NULL DROP VIEW [{p}aud].errores;
GO
CREATE VIEW [{p}aud].errores AS
SELECT e.error_id, e.ts, e.donde, e.detalle FROM [{p}bit].error e;
GO

IF OBJECT_ID('[{p}aud].salud', 'V') IS NOT NULL DROP VIEW [{p}aud].salud;
GO
CREATE VIEW [{p}aud].salud AS
SELECT m.clave, m.valor FROM [{p}turnos].meta m;
GO
