/* =====================================================================
   15_m2.sql - M2 «Actuar», bloque 2 (02/12/2026): la capa de las acciones.

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/15_m2.sql', B.BASE))"

   POR QUE UNA CAPA APARTE

   Decision de la direccion del 01/12/2026: «Lo hecho en el clon se guarda como
   prueba, en su propia capa. Los reportes de gerencia no la leen hasta el dia
   del original. El origen (clon u original) lo pone el servidor, no la pagina.»
   Por eso nada de esto toca aud.hallazgo ni aud.hallazgo_evento: el estado de un
   caso en M2 (quien lo recuenta, sus firmas) vive aqui, con su origen.

   QUE AGREGA (solo tablas nuevas, en el esquema m2)

   m2.accion   cada fila del buzon del WMS (WMS_Mando_Buzon), tal como llego, una
               sola vez por origen y numero; y lo que decidio el cierre:
               pendiente · aceptada · rechazada, con el motivo
   m2.caso     donde esta cada caso en M2 (m2.py, ESTADOS), por origen
   m2.evento   la historia: una fila por accion aceptada, con el antes y el despues
   ===================================================================== */

IF SCHEMA_ID('m2') IS NULL
    EXEC('CREATE SCHEMA m2');
GO

IF OBJECT_ID('m2.accion') IS NULL
CREATE TABLE m2.accion (
    accion_id      int IDENTITY(1, 1) NOT NULL,
    origen         varchar(10)    NOT NULL,            -- prueba · original (lo pone el servidor del WMS)
    buzon_id       varchar(40)    NOT NULL,            -- el numero de la fila en WMS_Mando_Buzon
    ts_wms         datetime2(0)   NULL,                -- cuando la hizo la persona
    usuario        varchar(20)    NOT NULL,            -- quien, por su numero del WMS
    caso           nvarchar(200)  NOT NULL,            -- la llave del caso (mando.LLAVE)
    accion         varchar(30)    NOT NULL,            -- m2.ACCIONES
    datos          nvarchar(2000) NULL,                -- JSON: persona, causa, motivo, documento
    recibida_ts    datetime2(0)   NOT NULL CONSTRAINT df_m2_accion_recibida DEFAULT SYSDATETIME(),
    estado         varchar(12)    NOT NULL CONSTRAINT df_m2_accion_estado DEFAULT 'pendiente',
    motivo         nvarchar(400)  NULL,                -- por que no entro, o por que espera
    decidida_ts    datetime2(0)   NULL,
    CONSTRAINT pk_m2_accion PRIMARY KEY (accion_id),
    CONSTRAINT uq_m2_accion UNIQUE (origen, buzon_id),
    CONSTRAINT ck_m2_accion_estado CHECK (estado IN ('pendiente', 'aceptada', 'rechazada')),
    CONSTRAINT ck_m2_accion_origen CHECK (origen IN ('prueba', 'original'))
);
GO

IF OBJECT_ID('m2.caso') IS NULL
CREATE TABLE m2.caso (
    origen           varchar(10)    NOT NULL,
    caso             nvarchar(200)  NOT NULL,
    estado           varchar(30)    NOT NULL,
    justifico        varchar(20)    NULL,
    recuento_a       varchar(20)    NULL,
    valor_congelado  decimal(18, 2) NULL,              -- con la ultima firma que necesita (decision del 01/12)
    actualizado_ts   datetime2(0)   NOT NULL,
    accion_id        int            NULL,              -- la ultima accion que lo movio
    CONSTRAINT pk_m2_caso PRIMARY KEY (origen, caso)
);
GO

IF OBJECT_ID('m2.evento') IS NULL
CREATE TABLE m2.evento (
    evento_id   int IDENTITY(1, 1) NOT NULL,
    origen      varchar(10)    NOT NULL,
    caso        nvarchar(200)  NOT NULL,
    ts          datetime2(0)   NOT NULL CONSTRAINT df_m2_evento_ts DEFAULT SYSDATETIME(),
    accion      varchar(30)    NOT NULL,
    usuario     varchar(20)    NOT NULL,
    antes       varchar(30)    NOT NULL,
    despues     varchar(30)    NOT NULL,
    detalle     nvarchar(400)  NULL,
    accion_id   int            NOT NULL,
    CONSTRAINT pk_m2_evento PRIMARY KEY (evento_id)
);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_m2_evento_caso')
    CREATE INDEX ix_m2_evento_caso ON m2.evento (origen, caso, ts);
GO
