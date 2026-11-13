-- 024_desmarcar_prueba.sql - El Admin también desmarca una prueba (decisión del usuario, 10/11/2026).
--   prueba_manual = 1: la marca (puesta o quitada) la decidió el Admin desde la ficha, y el barrido de piloto.inicio
--   (Almacen.marcar_antes_del_piloto) ya no la toca. Sin esto, una REC anterior al piloto que el Admin desmarcó volvía a
--   quedar de prueba en el próximo arranque del servicio.
--   Desmarcar la REC desmarca también su turno y su viaje (si no, la REC heredaría la marca de ellos); lo demás cuelga de la
--   REC y la sigue en las vistas aud. El cierre la vuelve a juzgar: lo que quedó «Justificada» por la marca se reabre si la
--   regla lo vuelve a ver (reglas.registrar).
IF COL_LENGTH('[{p}turnos].turnos', 'prueba_manual') IS NULL
    ALTER TABLE [{p}turnos].turnos ADD prueba_manual bit NOT NULL CONSTRAINT df_{p}turnos_prueba_manual DEFAULT 0;
GO
IF COL_LENGTH('[{p}turnos].viaje', 'prueba_manual') IS NULL
    ALTER TABLE [{p}turnos].viaje ADD prueba_manual bit NOT NULL CONSTRAINT df_{p}viaje_prueba_manual DEFAULT 0;
GO
IF COL_LENGTH('[{p}rec].recepcion', 'prueba_manual') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD prueba_manual bit NOT NULL CONSTRAINT df_{p}recepcion_prueba_manual DEFAULT 0;
GO
-- Lo que el Admin ya marcó desde la ficha (prueba_por no es «sistema») queda como decisión suya.
UPDATE [{p}rec].recepcion SET prueba_manual = 1 WHERE es_prueba = 1 AND ISNULL(prueba_por, N'sistema') <> N'sistema';
UPDATE [{p}turnos].turnos SET prueba_manual = 1 WHERE es_prueba = 1 AND ISNULL(prueba_por, N'sistema') <> N'sistema';
GO
