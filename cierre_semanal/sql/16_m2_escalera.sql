/* =====================================================================
   16_m2_escalera.sql - M2 «Actuar», bloque 3 (07/12/2026): la escalera.

   Se puede correr las veces que haga falta, DENTRO de la base del cierre y
   despues de 15_m2.sql:

       python -c "import base as B; print(B.ejecutar_script('sql/16_m2_escalera.sql', B.BASE))"

   Igual que 15_m2.sql, vive en la capa de M2 (decision del 01/12/2026: lo hecho
   en el clon se guarda como prueba, en su propia capa; los reportes de gerencia
   no la leen). No toca aud.hallazgo, ni el escalamiento por horas de antes, que
   sigue igual hasta el dia del original.

   QUE AGREGA O CAMBIA

   m2.escalera    donde quedo cada caso en la ultima vuelta (m2_escalera.py):
                  su paso, su nivel, quien lo tiene, hasta cuando, si esta
                  marcado (la Directiva se entera) y si su firma vencio
   m2.parametro   lo que es de cada capa: por ahora, la fecha de arranque de
                  la tanda del rezago. En la de prueba (el clon), la fecha de
                  prueba (decision del 01/12/2026, 7); en la del original, vacia
                  hasta ese dia. Sin fila, el rezago no sube.
   m2.evento      accion_id puede ir vacio: las subidas, los pasos al alterno
                  y los marcados los pone el cierre (usuario «cierre»), no una
                  accion del buzon
   ===================================================================== */

IF OBJECT_ID('m2.escalera') IS NULL
CREATE TABLE m2.escalera (
    origen          varchar(10)    NOT NULL,
    caso            nvarchar(200)  NOT NULL,
    paso            varchar(20)    NOT NULL,           -- m2_escalera.Posicion: dueno, nivel, tomado, aprobar, firma...
    nivel           tinyint        NOT NULL,           -- 3, 4 o 5 (0: sin dueño)
    tiene           varchar(20)    NULL,               -- quien tiene que moverlo, por su numero del WMS
    desde_ts        datetime2(0)   NULL,
    vence_ts        datetime2(0)   NULL,               -- vacio: no corre (rezago, politica)
    marcado         bit            NOT NULL,
    vencio          bit            NOT NULL,           -- «firma vencida»
    alterno         varchar(20)    NULL,
    actualizado_ts  datetime2(0)   NOT NULL,
    CONSTRAINT pk_m2_escalera PRIMARY KEY (origen, caso),
    CONSTRAINT ck_m2_escalera_origen CHECK (origen IN ('prueba', 'original'))
);
GO

IF OBJECT_ID('m2.parametro') IS NULL
CREATE TABLE m2.parametro (
    origen      varchar(10)    NOT NULL,
    clave       varchar(40)    NOT NULL,
    valor       nvarchar(200)  NULL,
    cambiado_ts datetime2(0)   NOT NULL CONSTRAINT df_m2_parametro_ts DEFAULT SYSDATETIME(),
    CONSTRAINT pk_m2_parametro PRIMARY KEY (origen, clave),
    CONSTRAINT ck_m2_parametro_origen CHECK (origen IN ('prueba', 'original'))
);
GO

IF COLUMNPROPERTY(OBJECT_ID('m2.evento'), 'accion_id', 'AllowsNull') = 0
    ALTER TABLE m2.evento ALTER COLUMN accion_id int NULL;
GO
