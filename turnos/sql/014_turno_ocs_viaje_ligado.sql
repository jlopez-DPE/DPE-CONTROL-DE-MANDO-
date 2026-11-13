-- 014_turno_ocs_viaje_ligado.sql - Corte 3, C9 (29/10/2026): varios camiones del mismo proveedor el mismo día.
-- turnos.ocs_declaradas: las OC que el chofer dijo traer en la puerta (números separados por coma; 'ninguna' si dijo que
--   no trae ninguna de las avisadas; '' si no se le preguntó o no contestó). Con eso el turno cumple el viaje que
--   contiene esa OC, no el más viejo del proveedor.
-- viaje.ligado_por: cómo quedó ligado el viaje al turno: 'puerta:oc' (la OC declarada), 'puerta:proveedor' (sin OC
--   declarada: el más viejo del proveedor) o el id del encargado que lo corrigió en la pantalla del turno.
-- Idempotente. {p} es el prefijo de esquema (vacío en la base real, p_<banco>_ en Recepcion_pruebas).

IF COL_LENGTH('[{p}turnos].turnos', 'ocs_declaradas') IS NULL
    ALTER TABLE [{p}turnos].turnos ADD ocs_declaradas nvarchar(400) NOT NULL DEFAULT '';
GO
IF COL_LENGTH('[{p}turnos].viaje', 'ligado_por') IS NULL
    ALTER TABLE [{p}turnos].viaje ADD ligado_por nvarchar(40) NOT NULL DEFAULT '';
GO
