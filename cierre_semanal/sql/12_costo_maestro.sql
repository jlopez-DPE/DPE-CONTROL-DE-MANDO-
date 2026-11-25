/* =====================================================================
   12_costo_maestro.sql - Con que costo se valora un faltante (25/11/2026).

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/12_costo_maestro.sql', B.BASE))"

   POR QUE

   Decision de la direccion (25/11/2026): el monto de un faltante es lo que
   costara su ajuste en el SIC. El SIC le pone a cada movimiento, tambien a un
   ajuste, el CostoUltimo del maestro de articulos (TinvArticulos): de los 258
   articulos con movimiento en diez dias, los 258 lo llevan. Hasta ese dia el
   cierre tomaba el costo del ultimo movimiento del kardex, de cualquier clase;
   si lo ultimo era una compra, el monto saltaba al precio de esa compra sin
   que cambiara ningun caso (la 202, el 25/11: +RD$ 212 mil con los mismos 71).

   QUE AGREGA

   mod.costo_articulo    el CostoUltimo de cada articulo, leido del maestro en
                         cada vuelta completa (cargar.py, «costo del maestro»).
                           rd_costo        el de la ultima lectura
                           leido_ts        cuando se leyo
                           desde_ts        desde cuando el cierre ve ese costo
                           rd_costo_antes  el anterior: con que explicar un salto
                         Un articulo sin costo en el maestro no tiene fila.
   valor.costo_fuente    kardex  = como hasta el 25/11: el ultimo movimiento
                         maestro = el costo del maestro; el del kardex solo si
                                   el articulo no tiene costo en el maestro
                         Nace en kardex: la tabla se llena desde ya, pero nada
                         cambia hasta que la direccion lo prende. La hora de la
                         fila «maestro» (vigente_desde) es la hora del cambio:
                         el primer gerencial del dia que sale despues lleva la
                         linea que lo avisa (dinero.aviso_valoracion).

   Se revalora lo abierto; lo cerrado queda como estaba (aud.hallazgo guarda el
   monto con que se cerro; dinero.faltantes sigue valorando lo cerrado al
   ultimo costo del kardex).

   Para cambiar el parametro: ponerle vigente_hasta a la fila y agregar otra
   con el valor nuevo y quien lo aprobo.
   ===================================================================== */

IF OBJECT_ID('mod.costo_articulo', 'U') IS NULL
    CREATE TABLE mod.costo_articulo (
        articulo_id     varchar(20)   NOT NULL,
        rd_costo        decimal(18,4) NOT NULL,
        leido_ts        datetime2(0)  NOT NULL,
        desde_ts        datetime2(0)  NOT NULL,
        rd_costo_antes  decimal(18,4) NULL,
        CONSTRAINT PK_costo_articulo PRIMARY KEY (articulo_id)
    );
GO

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial (25/11/2026)'
FROM (VALUES ('valor.costo_fuente', 'kardex', 'texto')
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
