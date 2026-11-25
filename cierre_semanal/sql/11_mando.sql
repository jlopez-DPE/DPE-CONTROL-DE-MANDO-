/* =====================================================================
   11_mando.sql - Los parametros del Centro de mando (M1, 25/11/2026).

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/11_mando.sql', B.BASE))"

   POR QUE

   En cada revision, mando.py deja centro_mando.json en la carpeta de Drive
   que lee el WMS. Lo que decide como se arma no va escrito en el codigo:
   va aqui, a la vista, y se cambia con una fila.

   QUE AGREGA (solo parametros; ninguna tabla)

   mando.publicar         1 = la vuelta completa publica el archivo; 0 = apagado
                          (nace apagado: se prende cuando MANDO_SALIDA esta en el .env)
   mando.fecha_arranque   vacia: el rezago es lo que tiene mas de mando.rezago_dias
                          dias habiles. Con una fecha (2026-12-01): el rezago es lo
                          detectado antes de ese dia. La pone la direccion.
   mando.plazo_dias       dias habiles para resolver un caso (7). Vencido: mas.
   mando.rezago_dias      dias habiles desde los que un caso es rezago mientras no
                          haya fecha de arranque (10)
   mando.firma_topes      los topes de firma, en RD$ (5000,25000). El WMS no se los
                          manda a los niveles 1 a 3.
   mando.movimiento_dias  cuantos dias habiles lleva «como se mueven los casos» (10)

   Para cambiar uno: ponerle vigente_hasta a la fila y agregar otra con el
   valor nuevo y quien lo aprobo.
   ===================================================================== */

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial (25/11/2026)'
FROM (VALUES ('mando.publicar',        '0',          'numero'),
             ('mando.fecha_arranque',  '',           'texto'),
             ('mando.plazo_dias',      '7',          'numero'),
             ('mando.rezago_dias',     '10',         'numero'),
             ('mando.firma_topes',     '5000,25000', 'lista'),
             ('mando.movimiento_dias', '10',         'numero')
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
