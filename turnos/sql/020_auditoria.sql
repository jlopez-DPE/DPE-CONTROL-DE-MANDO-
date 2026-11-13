-- 020_auditoria.sql - Lo que el cierre necesita leer de recepción para el bot de auditoría (etapa 6, F0; plan con visto bueno del 07/11/2026).
--   aud.recepciones: la confirmación por ausencia de los encargados (confirmar_delegado_a, _en, _motivo) y el conduce sin firma
--             (entrega_sin_firma, entrega_testigo_id, entrega_testigo_confirmado_en), del 019. Las vistas eligen sus columnas una a una:
--             sin esto el cierre no las ve (R23 «Confirmó quien contó», R24 «Chofer se negó a firmar»).
--   aud.entregas: sin_firma, testigo_id y testigo_confirmado_en.
--   turnos.agenda + aud.agenda: los camiones esperados el próximo día hábil por almacén (citas.manana), que la jornada escribe una vez
--             por día a la hora de avisos.json (agenda_hora). Las citas viven en parametros/citas.json, no en la base: esta es su copia
--             para «Lo que viene» del cierre de gerencia.
--   El intento de factura repetida no necesita tabla: queda en bit.movimiento (entidad turno, accion factura_repetida) y se ve en
--   aud.movimientos. recuento_misma_persona queda en turnos.meta (conteos.recuento_misma_persona) y se ve en aud.salud.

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
       e.sin_firma AS entrega_sin_firma, e.testigo_id AS entrega_testigo_id, e.testigo_confirmado_en AS entrega_testigo_confirmado_en
FROM [{p}rec].recepcion r LEFT JOIN [{p}rec].entrega e ON e.rec_id = r.rec_id;
GO

IF OBJECT_ID('[{p}aud].entregas', 'V') IS NOT NULL DROP VIEW [{p}aud].entregas;
GO
CREATE VIEW [{p}aud].entregas AS
SELECT e.rec_id, r.almacen, r.proveedor_nombre, e.tipo, e.declarada, e.nota, e.foto_conduce_id, e.faltantes, e.sobrantes, e.confirmada_por, e.confirmada_en,
       e.decision_compras, e.decision_nota, e.decidido_por, e.decidido_en,
       e.sin_firma, e.testigo_id, e.testigo_confirmado_en
FROM [{p}rec].entrega e JOIN [{p}rec].recepcion r ON r.rec_id = e.rec_id;
GO

IF OBJECT_ID('[{p}turnos].agenda') IS NULL
CREATE TABLE [{p}turnos].agenda (
    agenda_id     int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    fecha         date NOT NULL,                          -- el día esperado (el próximo día hábil cuando se calculó)
    almacen       nvarchar(10) NOT NULL,
    proveedor     nvarchar(160) NOT NULL,
    origen        nvarchar(20) NOT NULL,                  -- en_camino, acordada, por_oc, habitual (citas.ORIGEN_ORDEN)
    hora          nvarchar(5) NULL,                       -- la hora habitual (HH:MM), si se sabe
    franja        nvarchar(20) NULL,                      -- P25–P75 de la hora, si se sabe
    orden         nvarchar(30) NULL,                      -- la OC que se espera (por_oc), si la hay
    calculado_en  datetimeoffset(0) NOT NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}agenda_fecha')
    CREATE INDEX ix_{p}agenda_fecha ON [{p}turnos].agenda (fecha, almacen);
GO

IF OBJECT_ID('[{p}aud].agenda', 'V') IS NOT NULL DROP VIEW [{p}aud].agenda;
GO
CREATE VIEW [{p}aud].agenda AS
SELECT a.fecha, a.almacen, a.proveedor, a.origen, a.hora, a.franja, a.orden, a.calculado_en FROM [{p}turnos].agenda a;
GO
