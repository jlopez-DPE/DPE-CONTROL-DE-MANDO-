-- 021_aud_salud_sin_sal.sql - aud.salud sin la sal y aud.copias sin la direccion del QR de las OC (10/11/2026).
--   turnos.meta guarda la sal con que el servicio saca la huella de cada IP (clave 'sal', almacen.huella). aud.salud mostraba
--   turnos.meta entera, asi que quien lee aud (aud_lector, el cierre) veia la sal: con ella y una huella se puede probar IP por IP.
--   La vista deja fuera esa clave y cualquier otra que sea un secreto por su nombre (token, clave, secreto, password, hash,
--   huella), para que una clave nueva de ese tipo no se cuele.
--   aud.copias mostraba los datos de cada copia al WMS; la de tipo oc.enlace lleva la direccion entera del QR de la OC
--   (/oc/<OC>-<codigo>): con ella cualquiera puede avisar «voy de camino» por esa OC. El servicio solo guarda su huella; la
--   direccion viaja a WMS_OC_Enlaces y no tiene por que verse en aud. La vista deja datos en NULL para ese tipo (datos_largo queda).
--   banco_aud prueba que ninguna vista aud expone la sal, las huellas, los codigos ni las claves.

IF OBJECT_ID('[{p}aud].salud', 'V') IS NOT NULL DROP VIEW [{p}aud].salud;
GO
CREATE VIEW [{p}aud].salud AS
SELECT m.clave, m.valor FROM [{p}turnos].meta m
WHERE m.clave <> 'sal'
  AND m.clave NOT LIKE '%token%' AND m.clave NOT LIKE '%clave%' AND m.clave NOT LIKE '%secreto%' AND m.clave NOT LIKE '%password%'
  AND m.clave NOT LIKE '%hash%' AND m.clave NOT LIKE '%huella%';
GO

IF OBJECT_ID('[{p}aud].copias', 'V') IS NOT NULL DROP VIEW [{p}aud].copias;
GO
CREATE VIEW [{p}aud].copias AS
SELECT c.seq, c.tipo, c.rec_id, c.turno_id, c.almacen, c.creado_en, c.aplicado_en, c.aplicado_por, LEN(c.datos) AS datos_largo,
       CASE WHEN c.tipo = 'oc.enlace' THEN NULL ELSE c.datos END AS datos
FROM [{p}copia].cambio c;
GO
