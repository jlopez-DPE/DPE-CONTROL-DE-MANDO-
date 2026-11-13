/* =====================================================================
   08_cierre_diario.sql - El cierre diario del bot de auditoria y la pagina
   de recepcion de los PDF gerenciales (etapa 6, F4; plan con visto bueno
   del 07/11/2026, seccion 4).

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/08_cierre_diario.sql', B.BASE))"

   QUE AGREGA (solo parametros; F4 no crea tablas)

   recepcion.pagina_pdf            0: los PDF gerenciales salen como siempre.
                                   1: llevan al final la pagina «Recepcion».
                                   Nace en 0: la pagina se revisa antes con
                                   entrega.py --mostrar --con-recepcion.
   gerencia.incompletas_repetidas  desde cuantas entregas incompletas de un
   gerencia.incompletas_dias       proveedor, en cuantos dias, es una decision
                                   para gerencia (3 en 30).
   auditoria.informe_semana_dias   hasta cuantos dias despues del lunes sale el
                                   mensaje de la semana si ese lunes no salio.
   auditoria.informe_mes_dias      lo mismo para el del mes, desde el dia 1.
   ===================================================================== */

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial, F4 (10/11/2026)'
FROM (VALUES ('recepcion.pagina_pdf',           '0',  'numero'),   -- 0: los gerenciales no llevan la pagina de recepcion (hasta el visto bueno)
             ('gerencia.incompletas_repetidas', '3',  'numero'),   -- entregas incompletas de un proveedor para que sea una decision
             ('gerencia.incompletas_dias',      '30', 'numero'),   -- en cuantos dias
             ('auditoria.informe_semana_dias',  '4',  'numero'),   -- el mensaje de la semana sale el lunes; si no salio, hasta el viernes
             ('auditoria.informe_mes_dias',     '7',  'numero')    -- el del mes sale el primer dia habil; si no salio, hasta el dia 7
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
