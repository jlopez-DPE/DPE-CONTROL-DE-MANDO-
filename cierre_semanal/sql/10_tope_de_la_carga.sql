/* =====================================================================
   10_tope_de_la_carga.sql - La carga del cierre tiene su tope de tiempo
   (11/11/2026).

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/10_tope_de_la_carga.sql', B.BASE))"

   POR QUE

   El 10/11 la carga de la vuelta del cierre se congelo con la PC dormida y
   «termino por tiempo» 37,945 segundos despues: el tope de antes no contaba
   las horas de sueno. Ahora ciclo.py mide con la hora de verdad y, si la
   carga pasa su tope, la detiene y la vuelta termina con error.

   QUE AGREGA (solo un parametro)

   ciclo.carga_tope_min   minutos que puede tardar la carga de la vuelta
                          completa (20; hoy tarda minuto y medio). La de la
                          vuelta corta tiene 5, fijos.
   ===================================================================== */

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial (11/11/2026)'
FROM (VALUES ('ciclo.carga_tope_min', '20', 'numero')     -- la carga de la vuelta completa no pasa de 20 minutos
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
