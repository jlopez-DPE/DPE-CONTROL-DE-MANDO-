/* 05_prueba_y_r16.sql - Antes de F3 (10/11/2026).

   es_prueba (022 del servicio): las vistas aud marcan lo de prueba (todo lo
   anterior a piloto.inicio y las RECs que el Admin marca durante el piloto).
   La carga lo trae a cada mod.fct_rec_* y las reglas de recepcion, sus
   cierres, los reportes y los indicadores no miran lo marcado.

   recepcion.factura_repetida_meses: R16 junta la misma factura del mismo
   proveedor solo si las entradas caen a 12 meses o menos (la «001» de Optimar
   de 2021 y la de 2026 no son la misma).

   Se puede correr las veces que haga falta, DENTRO de la base del cierre.
*/

DECLARE @t sysname, @sql nvarchar(400);
DECLARE c CURSOR LOCAL FAST_FORWARD FOR
    SELECT v.t FROM (VALUES ('fct_rec_recepcion'), ('fct_rec_linea'), ('fct_rec_linea_oc'), ('fct_rec_conteo'), ('fct_rec_conteo_linea'),
                            ('fct_rec_diferencia'), ('fct_rec_ajuste'), ('fct_rec_investigacion'), ('fct_rec_correccion'), ('fct_rec_turno'),
                            ('fct_rec_aviso'), ('fct_rec_movimiento')) AS v (t)
    WHERE OBJECT_ID('mod.' + v.t) IS NOT NULL AND COL_LENGTH('mod.' + v.t, 'es_prueba') IS NULL;
OPEN c;
FETCH NEXT FROM c INTO @t;
WHILE @@FETCH_STATUS = 0
BEGIN
    SET @sql = N'ALTER TABLE mod.' + QUOTENAME(@t) + N' ADD es_prueba bit NOT NULL CONSTRAINT ' + QUOTENAME('df_' + @t + '_es_prueba') + N' DEFAULT 0';
    EXEC (@sql);
    FETCH NEXT FROM c INTO @t;
END
CLOSE c;
DEALLOCATE c;
GO

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'decision del usuario (10/11/2026)'
FROM (VALUES ('recepcion.factura_repetida_meses', '12', 'numero')    -- R16: la misma factura del mismo proveedor, a 12 meses o menos
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
