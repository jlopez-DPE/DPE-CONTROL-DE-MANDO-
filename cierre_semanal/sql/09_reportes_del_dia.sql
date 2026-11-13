/* =====================================================================
   09_reportes_del_dia.sql - Los reportes del dia salen una vez por dia y
   nunca antes de la hora del cierre (11/11/2026).

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/09_reportes_del_dia.sql', B.BASE))"

   POR QUE

   El 10/11 la PC se durmio a media vuelta del cierre y la vuelta revivio a
   las 08:50 del dia siguiente, a punto de mandarle a gerencia un «reporte
   del dia» hecho a las 9 de la manana. Dos casos parecidos seguian
   abiertos: la vuelta de las 18:10 que se pierde entera y el Programador
   lanza a la manana siguiente, y la que termina con error despues de
   mandar los PDF y el Programador repite.

   QUE AGREGA (solo un parametro)

   entrega.dia_desde   HH:MM. Antes de esa hora:
                       - entrega.py no manda el operativo ni el gerencial
                         del dia (salvo --forzar-dia o --mostrar);
                       - ciclo.py --dia corre como una vuelta normal (sin
                         el mensaje del cierre, sin los informes del bot y
                         sin PDF), salvo --forzar.
                       Y cada reporte del dia sale una sola vez por dia: lo
                       dice aud.pulso (pdf_op y pdf_dia con enviado = 1).
   ===================================================================== */

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial (11/11/2026)'
FROM (VALUES ('entrega.dia_desde', '18:00', 'hora')     -- los reportes del dia no salen antes de esta hora
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
