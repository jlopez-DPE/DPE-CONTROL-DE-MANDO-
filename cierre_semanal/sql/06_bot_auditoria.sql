/* =====================================================================
   06_bot_auditoria.sql - El bot de auditoria (etapa 6, F3; plan con visto
   bueno del 07/11/2026, secciones 4 y 5).

   aud.mensaje      un renglon por mensaje que el bot manda a una persona: que
                    cosa (clave), a quien (chat y rol), el ID que devuelve n8n
                    para editarlo o borrarlo despues, y como termino (resuelto,
                    revisado, borrado). Con el ID, cuando el caso se resuelve el
                    mensaje se edita a «✓ resuelto · 11:02» sin botones.
   aud.revisado     lo que la PC recoge del buzon del boton [Revisado] (F3c):
                    quien toco, cuando, y si ya se aplico al hallazgo.

   Los parametros nacen con el bot APAGADO (auditoria.bot_activo = 0): el motor
   calcula y muestra lo que mandaria, pero no manda nada hasta el visto bueno.

   Se puede correr las veces que haga falta, DENTRO de la base del cierre.
   ===================================================================== */

IF OBJECT_ID('aud.mensaje') IS NULL
CREATE TABLE aud.mensaje (
    mensaje_pk     int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    clave          nvarchar(120) NOT NULL,           -- hallazgo:123 · difs:REC-… · inv:INV-… · inv_vence:INV-… · ajuste:AJ-… · entrada:REC-…
    tipo           varchar(30)   NOT NULL,           -- bandera, diferencias, investigacion, investigacion_vence, ajuste, ajuste_recuerda, entrada
    hallazgo_id    int NULL,                         -- si el mensaje es de un hallazgo
    rol            varchar(20)   NOT NULL,           -- admin_auditor, gerencial, compras
    destinatario   nvarchar(120) NOT NULL,           -- el nombre en destinatarios.json
    chat           varchar(40)   NOT NULL,
    para_rol       varchar(20)   NULL,               -- en marcha blanca: a quien le tocaba (el mensaje fue al Admin)
    mensaje_id     varchar(40)   NULL,               -- el ID de Telegram que devuelve n8n
    texto          nvarchar(1200) NOT NULL,
    suena          bit NOT NULL CONSTRAINT df_mensaje_suena DEFAULT 1,
    estado         varchar(20)   NOT NULL,           -- enviado, fallido, resuelto, revisado, borrado
    enviado_ts     datetime2(0)  NOT NULL,
    cerrado_ts     datetime2(0)  NULL,               -- cuando se edito a resuelto/revisado o se borro
    cierre_texto   nvarchar(200) NULL,
    error          nvarchar(400) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_mensaje_clave')
    CREATE INDEX ix_mensaje_clave ON aud.mensaje (clave, chat, estado);
GO

IF OBJECT_ID('aud.revisado') IS NULL
CREATE TABLE aud.revisado (
    revisado_pk    int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    hallazgo_id    int NOT NULL,
    usuario        nvarchar(120) NOT NULL,           -- el nombre en Telegram
    chat           varchar(40)   NOT NULL,
    tocado_ts      datetime2(0)  NOT NULL,           -- cuando toco el boton (lo dice n8n)
    recogido_ts    datetime2(0)  NOT NULL,           -- cuando la PC lo recogio del buzon
    aplicado       varchar(30)   NOT NULL            -- justificado, ya_cerrado, no_es_hecho, desconocido
);
GO

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial, F3 (10/11/2026)'
FROM (VALUES ('auditoria.bot_activo',          '0',     'numero'),   -- 0: el motor calcula y muestra, no manda (hasta el visto bueno)
             ('auditoria.marcha_blanca_hasta', '',      'texto'),    -- AAAA-MM-DD: hasta ese dia todo va solo al Admin; vacio = marcha blanca
             ('auditoria.recordar_hora',       '08:00', 'hora'),     -- el recordatorio del ajuste y de la entrada: la primera vuelta despues de esta hora
             ('wms.url_diferencias',           '',      'texto')     -- el boton [Abrir en el WMS]; vacio = sin boton
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
