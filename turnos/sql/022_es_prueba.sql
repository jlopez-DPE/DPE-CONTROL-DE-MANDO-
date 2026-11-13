-- 022_es_prueba.sql - Lo de prueba no es operacion (10/11/2026, etapa 6, antes de F3).
--   Todo lo que hay en la base real antes del piloto es prueba. Turnos, viajes y RECs llevan la marca es_prueba, con su
--   motivo, quien y cuando (prueba_motivo, prueba_por, prueba_en); lo que cuelga de ellos (lineas, conteos, diferencias,
--   ajustes, investigaciones, entregas, fotos, documentos, correcciones, avisos, movimientos, copias) la hereda en las vistas aud.
--   piloto.inicio (turnos/parametros/piloto.json, copiado por el servicio a turnos.meta): lo creado antes es prueba. Vacio:
--   todo es prueba. La marca nace puesta: el valor por defecto de la columna lo decide con turnos.prueba_al_crear(), que lee
--   turnos.meta, asi que ningun INSERT del servicio tuvo que cambiar. Al fijar piloto.inicio el servicio marca lo anterior
--   (jornada.anotar_parametros); nunca desmarca solo.
--   Durante el piloto (hasta piloto.fin, vacio = sigue) el Admin marca una REC como prueba desde su ficha, con motivo; queda en
--   la bitacora y marca tambien su turno.
--   La herencia vive en dos vistas internas (rec.prueba_rec y turnos.prueba_turno) que usan las vistas aud:
--     REC: la suya, la de su turno o la de su viaje.   turno: la suya, la de su viaje o la de su REC.   viaje: la suya.
--     conteo: la de su REC; sin REC, la de su viaje.   lo demas: la de su REC (o su turno, su conteo, su viaje).
--   El cierre lee es_prueba de las vistas aud y no juzga, ni cuenta, ni reporta lo marcado.

IF OBJECT_ID('[{p}turnos].prueba_al_crear', 'FN') IS NOT NULL DROP FUNCTION [{p}turnos].prueba_al_crear;
GO
CREATE FUNCTION [{p}turnos].prueba_al_crear() RETURNS bit AS
BEGIN
    -- 1 si lo que se crea ahora es prueba: sin piloto.inicio (o ilegible), o antes de esa hora.
    DECLARE @v nvarchar(400) = (SELECT valor FROM [{p}turnos].meta WHERE clave = 'piloto.inicio');
    DECLARE @i datetimeoffset(0) = TRY_CAST(NULLIF(LTRIM(RTRIM(ISNULL(@v, N''))), N'') AS datetimeoffset(0));
    RETURN CASE WHEN @i IS NULL OR SYSDATETIMEOFFSET() < @i THEN 1 ELSE 0 END;
END;
GO

IF COL_LENGTH('[{p}turnos].turnos', 'es_prueba') IS NULL
    ALTER TABLE [{p}turnos].turnos ADD
        es_prueba     bit NOT NULL CONSTRAINT df_{p}turnos_es_prueba DEFAULT ([{p}turnos].prueba_al_crear()),
        prueba_motivo nvarchar(300) NULL CONSTRAINT df_{p}turnos_prueba_motivo DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN N'antes del piloto' END),
        prueba_por    nvarchar(20) NULL CONSTRAINT df_{p}turnos_prueba_por DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN N'sistema' END),
        prueba_en     datetimeoffset(0) NULL CONSTRAINT df_{p}turnos_prueba_en DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN SYSDATETIMEOFFSET() END);
GO
IF COL_LENGTH('[{p}turnos].viaje', 'es_prueba') IS NULL
    ALTER TABLE [{p}turnos].viaje ADD
        es_prueba     bit NOT NULL CONSTRAINT df_{p}viaje_es_prueba DEFAULT ([{p}turnos].prueba_al_crear()),
        prueba_motivo nvarchar(300) NULL CONSTRAINT df_{p}viaje_prueba_motivo DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN N'antes del piloto' END),
        prueba_por    nvarchar(20) NULL CONSTRAINT df_{p}viaje_prueba_por DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN N'sistema' END),
        prueba_en     datetimeoffset(0) NULL CONSTRAINT df_{p}viaje_prueba_en DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN SYSDATETIMEOFFSET() END);
GO
IF COL_LENGTH('[{p}rec].recepcion', 'es_prueba') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD
        es_prueba     bit NOT NULL CONSTRAINT df_{p}recepcion_es_prueba DEFAULT ([{p}turnos].prueba_al_crear()),
        prueba_motivo nvarchar(300) NULL CONSTRAINT df_{p}recepcion_prueba_motivo DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN N'antes del piloto' END),
        prueba_por    nvarchar(20) NULL CONSTRAINT df_{p}recepcion_prueba_por DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN N'sistema' END),
        prueba_en     datetimeoffset(0) NULL CONSTRAINT df_{p}recepcion_prueba_en DEFAULT (CASE WHEN [{p}turnos].prueba_al_crear() = 1 THEN SYSDATETIMEOFFSET() END);
GO

-- Lo que ya existe: prueba si se creo antes de piloto.inicio (hoy vacio: todo).
DECLARE @v nvarchar(400) = (SELECT valor FROM [{p}turnos].meta WHERE clave = 'piloto.inicio');
DECLARE @i datetimeoffset(0) = TRY_CAST(NULLIF(LTRIM(RTRIM(ISNULL(@v, N''))), N'') AS datetimeoffset(0));
DECLARE @m nvarchar(300) = CASE WHEN @i IS NULL THEN N'antes del piloto (piloto.inicio vacio al aplicar la 022)' ELSE N'antes del piloto' END;
UPDATE [{p}turnos].turnos SET es_prueba = 1, prueba_motivo = @m, prueba_por = N'sistema', prueba_en = SYSDATETIMEOFFSET()
WHERE es_prueba = 0 AND (@i IS NULL OR TRY_CAST(creado AS datetimeoffset(0)) < @i);
UPDATE [{p}turnos].viaje SET es_prueba = 1, prueba_motivo = @m, prueba_por = N'sistema', prueba_en = SYSDATETIMEOFFSET()
WHERE es_prueba = 0 AND (@i IS NULL OR avisado_en < @i);
UPDATE [{p}rec].recepcion SET es_prueba = 1, prueba_motivo = @m, prueba_por = N'sistema', prueba_en = SYSDATETIMEOFFSET()
WHERE es_prueba = 0 AND (@i IS NULL OR creada_en < @i);
UPDATE [{p}turnos].turnos SET prueba_motivo = @m, prueba_por = N'sistema', prueba_en = SYSDATETIMEOFFSET() WHERE es_prueba = 1 AND prueba_motivo IS NULL;
UPDATE [{p}turnos].viaje SET prueba_motivo = @m, prueba_por = N'sistema', prueba_en = SYSDATETIMEOFFSET() WHERE es_prueba = 1 AND prueba_motivo IS NULL;
UPDATE [{p}rec].recepcion SET prueba_motivo = @m, prueba_por = N'sistema', prueba_en = SYSDATETIMEOFFSET() WHERE es_prueba = 1 AND prueba_motivo IS NULL;
GO

-- La herencia, en un solo lugar.
IF OBJECT_ID('[{p}rec].prueba_rec', 'V') IS NOT NULL DROP VIEW [{p}rec].prueba_rec;
GO
CREATE VIEW [{p}rec].prueba_rec AS
SELECT r.rec_id,
       CAST(CASE WHEN r.es_prueba = 1 OR ISNULL(t.es_prueba, 0) = 1 OR ISNULL(v.es_prueba, 0) = 1 THEN 1 ELSE 0 END AS bit) AS es_prueba
FROM [{p}rec].recepcion r
LEFT JOIN [{p}turnos].turnos t ON t.id = r.turno_id
LEFT JOIN [{p}turnos].viaje v ON v.viaje_id = r.viaje_id;
GO

IF OBJECT_ID('[{p}turnos].prueba_turno', 'V') IS NOT NULL DROP VIEW [{p}turnos].prueba_turno;
GO
CREATE VIEW [{p}turnos].prueba_turno AS
SELECT t.id AS turno_id,
       CAST(CASE WHEN t.es_prueba = 1 OR ISNULL(v.es_prueba, 0) = 1
                   OR EXISTS (SELECT 1 FROM [{p}rec].recepcion r WHERE r.turno_id = t.id AND r.es_prueba = 1) THEN 1 ELSE 0 END AS bit) AS es_prueba
FROM [{p}turnos].turnos t
LEFT JOIN [{p}turnos].viaje v ON v.viaje_id = t.viaje_id;
GO

IF OBJECT_ID('[{p}rec].prueba_conteo', 'V') IS NOT NULL DROP VIEW [{p}rec].prueba_conteo;
GO
CREATE VIEW [{p}rec].prueba_conteo AS
SELECT c.conteo_id,
       CAST(CASE WHEN ISNULL(pr.es_prueba, 0) = 1 OR (c.rec_id IS NULL AND ISNULL(v.es_prueba, 0) = 1) THEN 1 ELSE 0 END AS bit) AS es_prueba
FROM [{p}rec].conteo c
LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = c.rec_id
LEFT JOIN [{p}turnos].viaje v ON v.viaje_id = c.viaje_id;
GO

-- Las vistas aud: las mismas columnas de antes (016, 017, 018, 020, 021) y al final es_prueba (en turnos, viajes y
-- recepciones, tambien el motivo, quien y cuando).
IF OBJECT_ID('[{p}aud].recepciones', 'V') IS NOT NULL DROP VIEW [{p}aud].recepciones;
GO
CREATE VIEW [{p}aud].recepciones AS
SELECT r.rec_id, r.turno_id, r.viaje_id, r.almacen, r.proveedor_id, r.proveedor_nombre, r.proveedor_rnc, r.factura, r.estado, r.referencia,
       r.creada_en, r.creada_por, r.encargado_id, r.placa, r.placa_motivo, r.chofer, r.hora_llegada, r.hora_salida, r.salida_origen,
       r.llegada_iniciada_en, r.llegada_contada_en, r.llegada_contada_por, r.recibida_en, r.recibida_por, r.cerrada_en, r.cancelada_motivo, r.cancelada_por,
       r.entrada_erp, r.entrada_erp_id, r.entrada_erp_base, r.entrada_erp_fecha, r.entrada_erp_factura, r.entrada_erp_fuente, r.entrada_erp_en, r.entrada_avisada_en,
       (SELECT COUNT(*) FROM [{p}rec].linea l WHERE l.rec_id = r.rec_id AND l.vino = 1) AS productos,
       (SELECT COUNT(*) FROM [{p}rec].linea l WHERE l.rec_id = r.rec_id AND l.no_esperado = 1) AS no_esperados,
       e.tipo AS entrega_tipo, e.faltantes AS entrega_faltantes, e.sobrantes AS entrega_sobrantes, e.confirmada_por AS entrega_confirmada_por,
       r.confirmar_delegado_a, r.confirmar_delegado_en, r.confirmar_delegado_motivo,
       e.sin_firma AS entrega_sin_firma, e.testigo_id AS entrega_testigo_id, e.testigo_confirmado_en AS entrega_testigo_confirmado_en,
       pr.es_prueba,
       CASE WHEN r.es_prueba = 1 THEN r.prueba_motivo WHEN pr.es_prueba = 1 THEN N'de un turno o un viaje de prueba' END AS prueba_motivo,
       CASE WHEN r.es_prueba = 1 THEN r.prueba_por END AS prueba_por, CASE WHEN r.es_prueba = 1 THEN r.prueba_en END AS prueba_en
FROM [{p}rec].recepcion r LEFT JOIN [{p}rec].entrega e ON e.rec_id = r.rec_id JOIN [{p}rec].prueba_rec pr ON pr.rec_id = r.rec_id;
GO

IF OBJECT_ID('[{p}aud].lineas', 'V') IS NOT NULL DROP VIEW [{p}aud].lineas;
GO
CREATE VIEW [{p}aud].lineas AS
SELECT l.linea_id, l.rec_id, r.almacen, r.proveedor_nombre, r.estado AS rec_estado, l.orden, l.master_id, l.descripcion, l.umb, l.esperado, l.vino, l.no_esperado,
       l.autorizacion, l.autorizado_por, l.autorizado_en, l.recibido, l.averiado, l.sobrante, l.sobrante_tipo, l.recibido_por, l.recibido_en, l.costo_oc, l.comentario,
       CASE WHEN l.recibido IS NULL OR l.no_esperado = 1 THEN NULL WHEN l.esperado - l.recibido > 0 THEN l.esperado - l.recibido ELSE 0 END AS falta,
       CASE WHEN l.costo_oc IS NULL OR l.recibido IS NULL OR l.no_esperado = 1 THEN NULL WHEN l.esperado - l.recibido > 0 THEN (l.esperado - l.recibido) * l.costo_oc ELSE 0 END AS falta_rd,
       CASE WHEN l.costo_oc IS NULL THEN NULL ELSE ISNULL(l.averiado, 0) * l.costo_oc END AS averiado_rd,
       STUFF((SELECT ', ' + o.orden_oc FROM [{p}rec].linea_oc o WHERE o.linea_id = l.linea_id ORDER BY o.fecha_oc, o.orden_oc FOR XML PATH('')), 1, 2, '') AS ocs,
       l.devuelto, l.devuelto_motivo, l.devuelto_nota,
       pr.es_prueba
FROM [{p}rec].linea l JOIN [{p}rec].recepcion r ON r.rec_id = l.rec_id JOIN [{p}rec].prueba_rec pr ON pr.rec_id = l.rec_id;
GO

IF OBJECT_ID('[{p}aud].lineas_oc', 'V') IS NOT NULL DROP VIEW [{p}aud].lineas_oc;
GO
CREATE VIEW [{p}aud].lineas_oc AS
SELECT o.linea_id, l.rec_id, l.master_id, o.orden_oc, o.fecha_oc, o.pendiente_sic, o.esperado, o.recibido,
       ISNULL(pr.es_prueba, CAST(0 AS bit)) AS es_prueba
FROM [{p}rec].linea_oc o JOIN [{p}rec].linea l ON l.linea_id = o.linea_id LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = l.rec_id;
GO

IF OBJECT_ID('[{p}aud].turnos', 'V') IS NOT NULL DROP VIEW [{p}aud].turnos;
GO
CREATE VIEW [{p}aud].turnos AS
SELECT t.id AS turno_id, t.puerta, t.almacen, t.fecha, t.numero, t.llegada, t.chofer, t.placa, t.placa_motivo, t.placa_motivo_texto, t.factura, t.estado, t.entregado_en, t.wms_id,
       t.proveedor_id, t.proveedor_nombre, t.empresa_texto, t.estado_cola, t.hora_estimada, t.delante, t.fuera_de_horario, t.llamado_en, t.atencion_inicio, t.atencion_fin,
       t.salida, t.salida_origen, t.cancelado_por, t.atendido_por, t.viaje_id, t.ocs_declaradas, t.rec_lineas, t.rec_unidades, t.creado, t.actualizado,
       (SELECT COUNT(*) FROM [{p}turnos].fotos f WHERE f.turno_id = t.id) AS fotos,
       (SELECT TOP 1 rr.rec_id FROM [{p}rec].recepcion rr WHERE rr.turno_id = t.id AND rr.estado <> 'Cancelada' ORDER BY rr.creada_en DESC) AS rec_id,
       pt.es_prueba,
       CASE WHEN t.es_prueba = 1 THEN t.prueba_motivo WHEN pt.es_prueba = 1 THEN N'de su viaje o su REC de prueba' END AS prueba_motivo,
       CASE WHEN t.es_prueba = 1 THEN t.prueba_por END AS prueba_por, CASE WHEN t.es_prueba = 1 THEN t.prueba_en END AS prueba_en
FROM [{p}turnos].turnos t JOIN [{p}turnos].prueba_turno pt ON pt.turno_id = t.id;
GO

IF OBJECT_ID('[{p}aud].turno_eventos', 'V') IS NOT NULL DROP VIEW [{p}aud].turno_eventos;
GO
CREATE VIEW [{p}aud].turno_eventos AS
SELECT e.id AS evento_turno_id, e.turno_id, t.almacen, t.numero, e.tipo, e.hora, e.usuario, e.origen, e.wms_id, e.recibido,
       pt.es_prueba
FROM [{p}turnos].eventos e JOIN [{p}turnos].turnos t ON t.id = e.turno_id JOIN [{p}turnos].prueba_turno pt ON pt.turno_id = e.turno_id;
GO

IF OBJECT_ID('[{p}aud].viajes', 'V') IS NOT NULL DROP VIEW [{p}aud].viajes;
GO
CREATE VIEW [{p}aud].viajes AS
SELECT v.viaje_id, v.almacen, v.proveedor_id, v.proveedor_nombre, v.fecha, v.avisado_en, v.distancia_km, v.llegada_estimada, v.estimacion_fuente, v.estado, v.turno_id,
       v.llego_en, v.vencido_en, v.cancelado_en, v.cancelado_por, v.codigo_origen, v.ligado_por,
       STUFF((SELECT ', ' + o.orden_id FROM [{p}turnos].viaje_oc o WHERE o.viaje_id = v.viaje_id ORDER BY o.orden_id FOR XML PATH('')), 1, 2, '') AS ordenes,
       v.es_prueba, v.prueba_motivo, v.prueba_por, v.prueba_en
FROM [{p}turnos].viaje v;
GO

IF OBJECT_ID('[{p}aud].conteos', 'V') IS NOT NULL DROP VIEW [{p}aud].conteos;
GO
CREATE VIEW [{p}aud].conteos AS
SELECT c.conteo_id, c.rec_id, c.tipo, c.numero, c.padre_id, c.almacen, c.estado, c.provisional, c.viaje_id, c.proveedor_nombre, c.asignado_a, c.tomado_en, c.iniciado_en,
       c.finalizado_en, c.cerrado_en, c.motivo_cierre, c.referencia_sic, c.cerrado_por, c.contado_por, c.creado_en, c.creado_por, c.confirmado_en, c.descartado_motivo,
       c.heredado_de, c.heredado_por,
       (SELECT COUNT(*) FROM [{p}rec].conteo_linea l WHERE l.conteo_id = c.conteo_id) AS productos,
       (SELECT SUM(ABS(ISNULL(l.impacto_rd, 0))) FROM [{p}rec].conteo_linea l WHERE l.conteo_id = c.conteo_id) AS impacto_rd,
       pc.es_prueba
FROM [{p}rec].conteo c JOIN [{p}rec].prueba_conteo pc ON pc.conteo_id = c.conteo_id;
GO

IF OBJECT_ID('[{p}aud].conteo_lineas', 'V') IS NOT NULL DROP VIEW [{p}aud].conteo_lineas;
GO
CREATE VIEW [{p}aud].conteo_lineas AS
SELECT l.conteo_id, c.rec_id, c.tipo AS conteo_tipo, c.numero AS conteo_numero, c.almacen, l.master_id, l.detalle_id, l.linea_id, l.orden, l.descripcion, l.umb,
       l.stock_foto, l.costo_foto, l.foto_en, l.recibido_sin_sic, l.sin_sic_detalle, l.contado_presentaciones, l.fisico_total, l.diferencia, l.impacto_rd,
       l.contado_por, l.contado_en, l.estado_linea,
       pc.es_prueba
FROM [{p}rec].conteo_linea l JOIN [{p}rec].conteo c ON c.conteo_id = l.conteo_id JOIN [{p}rec].prueba_conteo pc ON pc.conteo_id = l.conteo_id;
GO

IF OBJECT_ID('[{p}aud].diferencias', 'V') IS NOT NULL DROP VIEW [{p}aud].diferencias;
GO
CREATE VIEW [{p}aud].diferencias AS
SELECT d.dif_id, d.rec_id, d.almacen, d.master_id, d.conteo_id, d.cantidad, d.impacto_rd, d.motivo_id, m.nombre AS motivo_nombre, d.motivo_texto, d.salida, d.estado,
       d.creada_en, d.decidida_por, d.decidida_en, r.proveedor_nombre,
       CAST(CASE WHEN ISNULL(pr.es_prueba, 0) = 1 OR ISNULL(pc.es_prueba, 0) = 1 THEN 1 ELSE 0 END AS bit) AS es_prueba
FROM [{p}rec].diferencia d LEFT JOIN [{p}rec].motivo_diferencia m ON m.motivo_id = d.motivo_id LEFT JOIN [{p}rec].recepcion r ON r.rec_id = d.rec_id
LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = d.rec_id LEFT JOIN [{p}rec].prueba_conteo pc ON pc.conteo_id = d.conteo_id;
GO

IF OBJECT_ID('[{p}aud].ajustes', 'V') IS NOT NULL DROP VIEW [{p}aud].ajustes;
GO
CREATE VIEW [{p}aud].ajustes AS
SELECT a.ajuste_id, a.dif_id, a.rec_id, a.conteo_id, a.almacen, a.master_id, a.cantidad, a.monto_rd, a.requiere_gerencia, a.estado, a.propuesto_por, a.propuesto_en,
       a.aprobado_por, a.aprobado_en, a.rechazado_por, a.rechazado_en, a.rechazado_motivo, a.referencia_sic, a.referencia_por, a.referencia_en,
       CAST(CASE WHEN ISNULL(pr.es_prueba, 0) = 1 OR ISNULL(pc.es_prueba, 0) = 1 THEN 1 ELSE 0 END AS bit) AS es_prueba
FROM [{p}rec].ajuste a LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = a.rec_id LEFT JOIN [{p}rec].prueba_conteo pc ON pc.conteo_id = a.conteo_id;
GO

IF OBJECT_ID('[{p}aud].investigaciones', 'V') IS NOT NULL DROP VIEW [{p}aud].investigaciones;
GO
CREATE VIEW [{p}aud].investigaciones AS
SELECT i.inv_id, i.dif_id, i.rec_id, i.conteo_id, i.almacen, i.master_id, i.estado, i.abierta_por, i.abierta_en, i.vence_en, i.auditor_id, i.tomada_en, i.cerrada_por,
       i.cerrada_en, i.hallazgo, i.accion, i.aviso_previo, i.aviso_vencida,
       CAST(CASE WHEN ISNULL(pr.es_prueba, 0) = 1 OR ISNULL(pc.es_prueba, 0) = 1 THEN 1 ELSE 0 END AS bit) AS es_prueba
FROM [{p}rec].investigacion i LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = i.rec_id LEFT JOIN [{p}rec].prueba_conteo pc ON pc.conteo_id = i.conteo_id;
GO

IF OBJECT_ID('[{p}aud].entregas', 'V') IS NOT NULL DROP VIEW [{p}aud].entregas;
GO
CREATE VIEW [{p}aud].entregas AS
SELECT e.rec_id, r.almacen, r.proveedor_nombre, e.tipo, e.declarada, e.nota, e.foto_conduce_id, e.faltantes, e.sobrantes, e.confirmada_por, e.confirmada_en,
       e.decision_compras, e.decision_nota, e.decidido_por, e.decidido_en,
       e.sin_firma, e.testigo_id, e.testigo_confirmado_en,
       pr.es_prueba
FROM [{p}rec].entrega e JOIN [{p}rec].recepcion r ON r.rec_id = e.rec_id JOIN [{p}rec].prueba_rec pr ON pr.rec_id = e.rec_id;
GO

IF OBJECT_ID('[{p}aud].avisos', 'V') IS NOT NULL DROP VIEW [{p}aud].avisos;
GO
CREATE VIEW [{p}aud].avisos AS
SELECT e.evento_id, e.tipo, e.entidad, e.entidad_id, e.almacen, e.creado_en, e.atendido_en, e.atendido_por, e.atendido_con,
       a.aviso_id, a.destinatario_id, a.canal, a.clase, a.estado, a.programado_para, a.enviado_en, a.intentos, a.error, a.suena, a.texto,
       CASE WHEN a.clase = 'aviso' AND a.enviado_en IS NOT NULL AND e.atendido_en IS NOT NULL AND e.atendido_por NOT IN ('', 'sistema')
            THEN CAST(DATEDIFF(second, a.enviado_en, e.atendido_en) AS float) / 60.0 END AS tiempo_respuesta_min,
       CAST(CASE e.entidad
            WHEN 'recepcion' THEN ISNULL((SELECT pr.es_prueba FROM [{p}rec].prueba_rec pr WHERE pr.rec_id = e.entidad_id), 0)
            WHEN 'turno' THEN ISNULL((SELECT pt.es_prueba FROM [{p}turnos].prueba_turno pt WHERE pt.turno_id = e.entidad_id), 0)
            WHEN 'viaje' THEN ISNULL((SELECT v.es_prueba FROM [{p}turnos].viaje v WHERE v.viaje_id = e.entidad_id), 0)
            WHEN 'conteo' THEN ISNULL((SELECT pc.es_prueba FROM [{p}rec].prueba_conteo pc WHERE pc.conteo_id = e.entidad_id), 0)
            WHEN 'diferencia' THEN ISNULL((SELECT pr.es_prueba FROM [{p}rec].diferencia d JOIN [{p}rec].prueba_rec pr ON pr.rec_id = d.rec_id WHERE d.dif_id = e.entidad_id), 0)
            WHEN 'linea' THEN ISNULL((SELECT pr.es_prueba FROM [{p}rec].linea l JOIN [{p}rec].prueba_rec pr ON pr.rec_id = l.rec_id WHERE l.linea_id = e.entidad_id), 0)
            ELSE 0 END AS bit) AS es_prueba
FROM [{p}av].evento e LEFT JOIN [{p}av].aviso a ON a.evento_id = e.evento_id;
GO

IF OBJECT_ID('[{p}aud].movimientos', 'V') IS NOT NULL DROP VIEW [{p}aud].movimientos;
GO
CREATE VIEW [{p}aud].movimientos AS
SELECT m.mov_id, m.ts, m.entidad, m.entidad_id, m.accion, m.de_estado, m.a_estado, m.actor_id, m.actor_origen, m.datos,
       CAST(CASE m.entidad
            WHEN 'recepcion' THEN ISNULL((SELECT pr.es_prueba FROM [{p}rec].prueba_rec pr WHERE pr.rec_id = m.entidad_id), 0)
            WHEN 'turno' THEN ISNULL((SELECT pt.es_prueba FROM [{p}turnos].prueba_turno pt WHERE pt.turno_id = m.entidad_id), 0)
            WHEN 'viaje' THEN ISNULL((SELECT v.es_prueba FROM [{p}turnos].viaje v WHERE v.viaje_id = m.entidad_id), 0)
            WHEN 'conteo' THEN ISNULL((SELECT pc.es_prueba FROM [{p}rec].prueba_conteo pc WHERE pc.conteo_id = m.entidad_id), 0)
            WHEN 'diferencia' THEN ISNULL((SELECT pr.es_prueba FROM [{p}rec].diferencia d JOIN [{p}rec].prueba_rec pr ON pr.rec_id = d.rec_id WHERE d.dif_id = m.entidad_id), 0)
            WHEN 'linea' THEN ISNULL((SELECT pr.es_prueba FROM [{p}rec].linea l JOIN [{p}rec].prueba_rec pr ON pr.rec_id = l.rec_id WHERE l.linea_id = m.entidad_id), 0)
            ELSE 0 END AS bit) AS es_prueba
FROM [{p}bit].movimiento m;
GO

IF OBJECT_ID('[{p}aud].copias', 'V') IS NOT NULL DROP VIEW [{p}aud].copias;
GO
CREATE VIEW [{p}aud].copias AS
SELECT c.seq, c.tipo, c.rec_id, c.turno_id, c.almacen, c.creado_en, c.aplicado_en, c.aplicado_por, LEN(c.datos) AS datos_largo,
       CASE WHEN c.tipo = 'oc.enlace' THEN NULL ELSE c.datos END AS datos,
       CAST(CASE WHEN ISNULL(pr.es_prueba, 0) = 1 OR ISNULL(pt.es_prueba, 0) = 1 THEN 1 ELSE 0 END AS bit) AS es_prueba
FROM [{p}copia].cambio c LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = c.rec_id LEFT JOIN [{p}turnos].prueba_turno pt ON pt.turno_id = c.turno_id;
GO

IF OBJECT_ID('[{p}aud].documentos', 'V') IS NOT NULL DROP VIEW [{p}aud].documentos;
GO
CREATE VIEW [{p}aud].documentos AS
SELECT d.documento_id, d.rec_id, d.tipo, d.numero, d.lineas, d.nombre, d.mime, d.bytes, d.sha256, d.creado_por, d.creado_en, d.origen, d.folio,
       ISNULL(pr.es_prueba, CAST(0 AS bit)) AS es_prueba
FROM [{p}rec].documento d LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = d.rec_id;
GO

IF OBJECT_ID('[{p}aud].fotos', 'V') IS NOT NULL DROP VIEW [{p}aud].fotos;
GO
CREATE VIEW [{p}aud].fotos AS
SELECT f.foto_id, f.rec_id, f.uso, f.linea_id, f.tipo, f.bytes, f.sha256, f.subida_por, f.subida_en, f.url_wms, CASE WHEN f.datos IS NULL THEN 0 ELSE 1 END AS con_datos,
       ISNULL(pr.es_prueba, CAST(0 AS bit)) AS es_prueba
FROM [{p}rec].foto f LEFT JOIN [{p}rec].prueba_rec pr ON pr.rec_id = f.rec_id;
GO

IF OBJECT_ID('[{p}aud].correcciones', 'V') IS NOT NULL DROP VIEW [{p}aud].correcciones;
GO
CREATE VIEW [{p}aud].correcciones AS
SELECT v.version_id, v.rec_id, r.almacen, r.proveedor_nombre, l.linea_id, l.master_id, l.descripcion, l.umb, v.version, v.origen, v.recibido, v.averiado,
       v.por, v.en, a.reapertura_id, a.motivo, a.nota, a.por AS reabierta_por, a.en AS reabierta_en,
       pr.es_prueba
FROM [{p}rec].linea_version v
JOIN [{p}rec].linea l ON l.linea_id = v.linea_id
JOIN [{p}rec].recepcion r ON r.rec_id = v.rec_id
JOIN [{p}rec].prueba_rec pr ON pr.rec_id = v.rec_id
LEFT JOIN [{p}rec].reapertura a ON a.reapertura_id = v.reapertura_id;
GO
