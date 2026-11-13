/* =====================================================================
   03_recepcion.sql - La recepcion del servicio y las OC del SIC en el cierre
   (etapa 6, F1; plan con visto bueno del 07/11/2026).

   Se puede correr las veces que haga falta: cada paso mira antes si ya esta.
   Se corre DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/03_recepcion.sql', B.BASE))"

   QUE AGREGA

   ctl.extraccion
     segundos         cuanto tardo la lectura (las consultas al SIC se miden).
     sic_cierre_ts    en cada lote de RECEPCION: la ultima lectura buena del SIC
                      del propio cierre (compras y kardex, la mas vieja de las
                      dos empresas) cuando se leyo el lote.
     sic_servicio_ts  en cada lote de RECEPCION: la ultima vez que el servicio
                      reviso las entradas en el SIC (entrada_erp_revisado).
                      Las reglas que cruzan recepcion con el SIC (F2) no juzgan
                      lo posterior a la mas vieja de las dos.

   ctl.escritura_negada   cada sentencia que el seguro de lector_recepcion.py
                          nego (no era un SELECT sobre las vistas aud).

   mod.fct_rec_*          las vistas aud de la base Recepcion, una tabla cada
                          una, con su extraccion_id (el lote que la inserto o la
                          cambio por ultima vez), su huella (si no cambio nada,
                          no se toca) y borrado_en_origen_ts (lo que desaparece
                          del origen se marca, nada se borra). Fechas en hora
                          local, dinero en rd_*.

   mod.fct_oc, mod.der_oc_plazo, mod.v_oc_pendiente
                          las OC del SIC (pendientes e historial) y el plazo de
                          cada proveedor (P90, el calculo de citas.py).

   ctl.parametro          recepcion.dias_ventana, r00.recepcion_minutos,
                          r00.feriados_dias y los de la OC (decision 7).
   ===================================================================== */

IF COL_LENGTH('ctl.extraccion', 'segundos') IS NULL
    ALTER TABLE ctl.extraccion ADD segundos decimal(9,3) NULL;
GO
IF COL_LENGTH('ctl.extraccion', 'sic_cierre_ts') IS NULL
    ALTER TABLE ctl.extraccion ADD sic_cierre_ts datetime2(0) NULL;
GO
IF COL_LENGTH('ctl.extraccion', 'sic_servicio_ts') IS NULL
    ALTER TABLE ctl.extraccion ADD sic_servicio_ts datetime2(0) NULL;
GO

IF OBJECT_ID('ctl.escritura_negada') IS NULL
CREATE TABLE ctl.escritura_negada (
    negada_id   bigint IDENTITY(1,1) PRIMARY KEY,
    ts          datetime2(0)  NOT NULL,
    fuente      varchar(10)   NOT NULL,          -- RECEPCION
    motivo      varchar(200)  NOT NULL,
    sentencia   nvarchar(400) NOT NULL
);
GO

/* ── la recepcion del servicio ──────────────────────────────────────── */

IF OBJECT_ID('mod.fct_rec_recepcion') IS NULL
CREATE TABLE mod.fct_rec_recepcion (
    rec_id                         nvarchar(30)  NOT NULL PRIMARY KEY,
    turno_id                       nvarchar(36)  NULL,
    viaje_id                       nvarchar(36)  NULL,
    almacen                        nvarchar(10)  NULL,
    proveedor_id                   nvarchar(20)  NULL,
    proveedor_nombre               nvarchar(160) NULL,
    proveedor_rnc                  nvarchar(30)  NULL,
    factura                        nvarchar(60)  NULL,
    estado                         nvarchar(30)  NULL,
    referencia                     nvarchar(160) NULL,
    creada_en                      datetime2(0)  NULL,
    creada_por                     nvarchar(20)  NULL,
    encargado_id                   nvarchar(20)  NULL,
    placa                          nvarchar(30)  NULL,
    hora_llegada                   datetime2(0)  NULL,
    hora_salida                    datetime2(0)  NULL,
    salida_origen                  nvarchar(10)  NULL,
    llegada_iniciada_en            datetime2(0)  NULL,
    llegada_contada_en             datetime2(0)  NULL,
    llegada_contada_por            nvarchar(20)  NULL,
    recibida_en                    datetime2(0)  NULL,
    recibida_por                   nvarchar(20)  NULL,
    cerrada_en                     datetime2(0)  NULL,
    cancelada_motivo               nvarchar(200) NULL,
    cancelada_por                  nvarchar(20)  NULL,
    entrada_erp                    nvarchar(12)  NULL,     -- pendiente · avisada · ligada
    entrada_erp_id                 int           NULL,
    entrada_erp_base               nvarchar(8)   NULL,
    entrada_erp_fecha              date          NULL,
    entrada_erp_factura            nvarchar(25)  NULL,
    entrada_erp_fuente             nvarchar(12)  NULL,
    entrada_erp_en                 datetime2(0)  NULL,
    entrada_avisada_en             datetime2(0)  NULL,
    productos                      int           NULL,
    no_esperados                   int           NULL,
    entrega_tipo                   nvarchar(12)  NULL,
    entrega_faltantes              int           NULL,
    entrega_sobrantes              int           NULL,
    entrega_confirmada_por         nvarchar(20)  NULL,
    confirmar_delegado_a           nvarchar(20)  NULL,
    confirmar_delegado_en          datetime2(0)  NULL,
    confirmar_delegado_motivo      nvarchar(20)  NULL,
    entrega_sin_firma              bit           NULL,
    entrega_testigo_id             nvarchar(20)  NULL,
    entrega_testigo_confirmado_en  datetime2(0)  NULL,
    extraccion_id                  bigint        NOT NULL,
    huella                         char(64)      NOT NULL,
    cargado_ts                     datetime2(0)  NOT NULL,
    actualizado_ts                 datetime2(0)  NULL,
    borrado_en_origen_ts           datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_linea') IS NULL
CREATE TABLE mod.fct_rec_linea (
    linea_id              nvarchar(36)  NOT NULL PRIMARY KEY,
    rec_id                nvarchar(30)  NOT NULL,
    almacen               nvarchar(10)  NULL,
    orden                 int           NULL,
    master_id             nvarchar(20)  NULL,
    descripcion           nvarchar(200) NULL,
    umb                   nvarchar(40)  NULL,
    esperado              decimal(18,4) NULL,
    vino                  bit           NULL,
    no_esperado           bit           NULL,
    autorizacion          nvarchar(12)  NULL,
    autorizado_por        nvarchar(20)  NULL,
    autorizado_en         datetime2(0)  NULL,
    recibido              decimal(18,4) NULL,
    averiado              decimal(18,4) NULL,
    sobrante              decimal(18,4) NULL,
    sobrante_tipo         nvarchar(12)  NULL,
    recibido_por          nvarchar(20)  NULL,
    recibido_en           datetime2(0)  NULL,
    rd_costo_oc           decimal(18,4) NULL,
    comentario            nvarchar(200) NULL,
    falta                 decimal(18,4) NULL,
    rd_falta              decimal(18,4) NULL,
    rd_averiado           decimal(18,4) NULL,
    ocs                   nvarchar(max) NULL,
    devuelto              decimal(18,4) NULL,
    devuelto_motivo       nvarchar(60)  NULL,
    devuelto_nota         nvarchar(200) NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_fct_rec_linea_rec')
    CREATE INDEX ix_fct_rec_linea_rec ON mod.fct_rec_linea (rec_id);
GO

IF OBJECT_ID('mod.fct_rec_linea_oc') IS NULL
CREATE TABLE mod.fct_rec_linea_oc (
    linea_id              nvarchar(36)  NOT NULL,
    orden_oc              nvarchar(30)  NOT NULL,
    rec_id                nvarchar(30)  NOT NULL,
    master_id             nvarchar(20)  NULL,
    fecha_oc              date          NULL,
    pendiente_sic         decimal(18,4) NULL,
    esperado              decimal(18,4) NULL,
    recibido              decimal(18,4) NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL,
    CONSTRAINT pk_fct_rec_linea_oc PRIMARY KEY (linea_id, orden_oc)
);
GO

IF OBJECT_ID('mod.fct_rec_conteo') IS NULL
CREATE TABLE mod.fct_rec_conteo (
    conteo_id             nvarchar(30)  NOT NULL PRIMARY KEY,
    rec_id                nvarchar(30)  NULL,
    tipo                  nvarchar(12)  NULL,
    numero                int           NULL,
    padre_id              nvarchar(30)  NULL,
    almacen               nvarchar(10)  NULL,
    estado                nvarchar(30)  NULL,
    provisional           bit           NULL,
    viaje_id              nvarchar(36)  NULL,
    asignado_a            nvarchar(20)  NULL,
    tomado_en             datetime2(0)  NULL,
    iniciado_en           datetime2(0)  NULL,
    finalizado_en         datetime2(0)  NULL,
    cerrado_en            datetime2(0)  NULL,
    motivo_cierre         nvarchar(300) NULL,
    referencia_sic        nvarchar(60)  NULL,
    cerrado_por           nvarchar(20)  NULL,
    contado_por           nvarchar(20)  NULL,
    creado_en             datetime2(0)  NULL,
    creado_por            nvarchar(20)  NULL,
    confirmado_en         datetime2(0)  NULL,
    descartado_motivo     nvarchar(200) NULL,
    heredado_de           nvarchar(30)  NULL,
    heredado_por          nvarchar(30)  NULL,
    productos             int           NULL,
    rd_impacto            decimal(18,4) NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_conteo_linea') IS NULL
CREATE TABLE mod.fct_rec_conteo_linea (
    conteo_id             nvarchar(30)  NOT NULL,
    master_id             nvarchar(20)  NOT NULL,
    rec_id                nvarchar(30)  NULL,
    conteo_tipo           nvarchar(12)  NULL,
    conteo_numero         int           NULL,
    almacen               nvarchar(10)  NULL,
    detalle_id            nvarchar(36)  NULL,
    linea_id              nvarchar(36)  NULL,
    orden                 int           NULL,
    descripcion           nvarchar(200) NULL,
    umb                   nvarchar(40)  NULL,
    stock_foto            decimal(18,4) NULL,       -- la existencia del SIC al iniciar el conteo
    rd_costo_foto         decimal(18,4) NULL,
    foto_en               datetime2(0)  NULL,
    recibido_sin_sic      decimal(18,4) NULL,
    fisico_total          decimal(18,4) NULL,
    diferencia            decimal(18,4) NULL,
    rd_impacto            decimal(18,4) NULL,
    contado_por           nvarchar(20)  NULL,
    contado_en            datetime2(0)  NULL,
    estado_linea          nvarchar(16)  NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL,
    CONSTRAINT pk_fct_rec_conteo_linea PRIMARY KEY (conteo_id, master_id)
);
GO

IF OBJECT_ID('mod.fct_rec_diferencia') IS NULL
CREATE TABLE mod.fct_rec_diferencia (
    dif_id                nvarchar(36)  NOT NULL PRIMARY KEY,
    rec_id                nvarchar(30)  NULL,
    almacen               nvarchar(10)  NULL,
    master_id             nvarchar(20)  NULL,
    conteo_id             nvarchar(30)  NULL,
    cantidad              decimal(18,4) NULL,
    rd_impacto            decimal(18,4) NULL,
    motivo_id             nvarchar(30)  NULL,
    motivo_nombre         nvarchar(120) NULL,
    motivo_texto          nvarchar(300) NULL,
    salida                nvarchar(16)  NULL,
    estado                nvarchar(24)  NULL,
    creada_en             datetime2(0)  NULL,
    decidida_por          nvarchar(20)  NULL,
    decidida_en           datetime2(0)  NULL,
    proveedor_nombre      nvarchar(160) NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_ajuste') IS NULL
CREATE TABLE mod.fct_rec_ajuste (
    ajuste_id             nvarchar(36)  NOT NULL PRIMARY KEY,
    dif_id                nvarchar(36)  NULL,
    rec_id                nvarchar(30)  NULL,
    conteo_id             nvarchar(30)  NULL,
    almacen               nvarchar(10)  NULL,
    master_id             nvarchar(20)  NULL,
    cantidad              decimal(18,4) NULL,
    rd_monto              decimal(18,4) NULL,
    requiere_gerencia     bit           NULL,
    estado                nvarchar(12)  NULL,       -- propuesto · aprobado · rechazado · registrado
    propuesto_por         nvarchar(20)  NULL,
    propuesto_en          datetime2(0)  NULL,
    aprobado_por          nvarchar(20)  NULL,
    aprobado_en           datetime2(0)  NULL,
    rechazado_por         nvarchar(20)  NULL,
    rechazado_en          datetime2(0)  NULL,
    rechazado_motivo      nvarchar(300) NULL,
    referencia_sic        nvarchar(60)  NULL,
    referencia_por        nvarchar(20)  NULL,
    referencia_en         datetime2(0)  NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_investigacion') IS NULL
CREATE TABLE mod.fct_rec_investigacion (
    inv_id                nvarchar(36)  NOT NULL PRIMARY KEY,
    dif_id                nvarchar(36)  NULL,
    rec_id                nvarchar(30)  NULL,
    conteo_id             nvarchar(30)  NULL,
    almacen               nvarchar(10)  NULL,
    master_id             nvarchar(20)  NULL,
    estado                nvarchar(12)  NULL,
    abierta_por           nvarchar(20)  NULL,
    abierta_en            datetime2(0)  NULL,
    vence_en              datetime2(0)  NULL,
    auditor_id            nvarchar(20)  NULL,
    tomada_en             datetime2(0)  NULL,
    cerrada_por           nvarchar(20)  NULL,
    cerrada_en            datetime2(0)  NULL,
    hallazgo              nvarchar(500) NULL,
    accion                nvarchar(12)  NULL,
    aviso_previo          bit           NULL,
    aviso_vencida         bit           NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_correccion') IS NULL
CREATE TABLE mod.fct_rec_correccion (
    version_id            int           NOT NULL PRIMARY KEY,
    rec_id                nvarchar(30)  NULL,
    almacen               nvarchar(10)  NULL,
    linea_id              nvarchar(36)  NULL,
    master_id             nvarchar(20)  NULL,
    descripcion           nvarchar(200) NULL,
    umb                   nvarchar(40)  NULL,
    version               int           NULL,
    origen                nvarchar(12)  NULL,
    recibido              decimal(18,4) NULL,
    averiado              decimal(18,4) NULL,
    por                   nvarchar(20)  NULL,
    en                    datetime2(0)  NULL,
    reapertura_id         int           NULL,
    motivo                nvarchar(20)  NULL,
    nota                  nvarchar(200) NULL,
    reabierta_por         nvarchar(20)  NULL,
    reabierta_en          datetime2(0)  NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_turno') IS NULL
CREATE TABLE mod.fct_rec_turno (
    turno_id              nvarchar(36)  NOT NULL PRIMARY KEY,
    puerta                nvarchar(20)  NULL,
    almacen               nvarchar(10)  NULL,
    fecha                 date          NULL,
    numero                int           NULL,
    llegada               datetime2(0)  NULL,
    factura               nvarchar(60)  NULL,
    estado                nvarchar(12)  NULL,
    proveedor_id          nvarchar(20)  NULL,
    proveedor_nombre      nvarchar(160) NULL,
    estado_cola           nvarchar(12)  NULL,     -- espera · atencion · atendido · rechazado · cancelado
    hora_estimada         datetime2(0)  NULL,
    fuera_de_horario      bit           NULL,
    llamado_en            datetime2(0)  NULL,
    atencion_inicio       datetime2(0)  NULL,
    atencion_fin          datetime2(0)  NULL,
    salida                datetime2(0)  NULL,
    salida_origen         nvarchar(10)  NULL,
    cancelado_por         nvarchar(10)  NULL,
    atendido_por          nvarchar(20)  NULL,
    viaje_id              nvarchar(36)  NULL,
    rec_id                nvarchar(30)  NULL,
    creado                datetime2(0)  NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_aviso') IS NULL
CREATE TABLE mod.fct_rec_aviso (
    evento_id             nvarchar(36)  NOT NULL,
    aviso_id              int           NOT NULL,   -- 0: el evento no tuvo ningun aviso
    tipo                  nvarchar(40)  NULL,
    entidad               nvarchar(20)  NULL,
    entidad_id            nvarchar(60)  NULL,
    almacen               nvarchar(10)  NULL,
    creado_en             datetime2(0)  NULL,
    atendido_en           datetime2(0)  NULL,
    atendido_por          nvarchar(20)  NULL,
    atendido_con          nvarchar(40)  NULL,
    destinatario_id       nvarchar(20)  NULL,
    canal                 nvarchar(10)  NULL,
    clase                 nvarchar(14)  NULL,
    estado                nvarchar(10)  NULL,
    programado_para       datetime2(0)  NULL,
    enviado_en            datetime2(0)  NULL,
    intentos              int           NULL,
    suena                 bit           NULL,
    tiempo_respuesta_min  decimal(18,4) NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL,
    CONSTRAINT pk_fct_rec_aviso PRIMARY KEY (evento_id, aviso_id)
);
GO

IF OBJECT_ID('mod.fct_rec_movimiento') IS NULL
CREATE TABLE mod.fct_rec_movimiento (
    mov_id                bigint        NOT NULL PRIMARY KEY,
    ts                    datetime2(0)  NULL,
    entidad               nvarchar(20)  NULL,
    entidad_id            nvarchar(60)  NULL,
    accion                nvarchar(40)  NULL,     -- solo factura_repetida y llegada_reabierta
    de_estado             nvarchar(30)  NULL,
    a_estado              nvarchar(30)  NULL,
    actor_id              nvarchar(20)  NULL,
    actor_origen          nvarchar(10)  NULL,
    datos                 nvarchar(max) NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.dim_rec_usuario') IS NULL
CREATE TABLE mod.dim_rec_usuario (
    usuario_id            nvarchar(20)  NOT NULL PRIMARY KEY,
    nombre                nvarchar(120) NULL,
    rol                   nvarchar(20)  NULL,
    almacenes             nvarchar(60)  NULL,
    activo                bit           NULL,
    funciones             nvarchar(max) NULL,
    con_telegram          bit           NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

IF OBJECT_ID('mod.fct_rec_agenda') IS NULL
CREATE TABLE mod.fct_rec_agenda (
    fecha                 date          NOT NULL,
    almacen               nvarchar(10)  NOT NULL,
    proveedor             nvarchar(160) NOT NULL,
    origen                nvarchar(20)  NULL,
    hora                  nvarchar(5)   NULL,
    franja                nvarchar(20)  NULL,
    orden                 nvarchar(30)  NULL,
    calculado_en          datetime2(0)  NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL,
    CONSTRAINT pk_fct_rec_agenda PRIMARY KEY (fecha, almacen, proveedor)
);
GO

/* ── las OC del SIC ─────────────────────────────────────────────────── */

IF OBJECT_ID('mod.fct_oc') IS NULL
CREATE TABLE mod.fct_oc (
    empresa               char(3)       NOT NULL,
    orden_id              varchar(20)   NOT NULL,
    fecha                 date          NULL,
    proveedor_id          int           NULL,
    proveedor_nombre      nvarchar(160) NULL,
    sucursal_id           int           NULL,
    estado                varchar(20)   NULL,
    pendiente             bit           NOT NULL DEFAULT 0,   -- Abierta y con algo por recibir en la ultima lectura
    lineas                int           NULL,
    lineas_pendientes     int           NULL,
    unidades_pedidas      decimal(18,4) NULL,
    unidades_pendientes   decimal(18,4) NULL,
    primera_entrada       date          NULL,                 -- la primera entrada completa en el SIC
    huella                char(64)      NULL,                 -- de la cabecera (historial)
    huella_pendiente      char(64)      NULL,                 -- de lo pendiente
    extraccion_id         bigint        NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    CONSTRAINT pk_fct_oc PRIMARY KEY (empresa, orden_id)
);
GO

IF COL_LENGTH('mod.fct_oc', 'unidades_recibidas') IS NULL
    ALTER TABLE mod.fct_oc ADD unidades_recibidas decimal(18,4) NULL;   -- lo recibido en recepciones no anuladas (10/11: si hay, no es atrasada)
GO

IF OBJECT_ID('mod.der_oc_plazo') IS NULL
CREATE TABLE mod.der_oc_plazo (
    proveedor_clave       nvarchar(160) NOT NULL PRIMARY KEY,   -- el nombre en mayusculas y sin espacios de mas
    proveedor_nombre      nvarchar(160) NOT NULL,
    proveedor_id          int           NULL,
    n                     int           NOT NULL,               -- OC con entrada en el ultimo anio
    p25                   decimal(9,2)  NULL,
    mediana               decimal(9,2)  NULL,
    p75                   decimal(9,2)  NULL,
    p90                   decimal(9,2)  NULL,
    con_plazo             bit           NOT NULL,               -- el de citas: muestra minima y mediana de 2 dias o mas
    plazo_dias            decimal(9,2)  NOT NULL,               -- el P90 con la muestra minima; si no, oc.dias_sin_historial
    con_historial         bit           NOT NULL,
    extraccion_id         bigint        NOT NULL,
    calculado_ts          datetime2(0)  NOT NULL
);
GO

IF OBJECT_ID('mod.v_oc_pendiente', 'V') IS NOT NULL DROP VIEW mod.v_oc_pendiente;
GO
CREATE VIEW mod.v_oc_pendiente AS
SELECT o.empresa, o.orden_id, o.fecha, o.proveedor_id, o.proveedor_nombre, o.sucursal_id, o.lineas_pendientes, o.unidades_pendientes,
       o.unidades_recibidas, CASE WHEN ISNULL(o.unidades_recibidas, 0) > 0.01 THEN 1 ELSE 0 END AS con_entrada,
       CASE WHEN o.empresa = 'OPT' OR o.sucursal_id = 102 THEN 1 ELSE 0 END AS importacion,
       DATEDIFF(day, o.fecha, CAST(SYSDATETIME() AS date)) AS edad_dias, p.plazo_dias, ISNULL(p.con_historial, 0) AS con_historial
FROM mod.fct_oc o
LEFT JOIN mod.der_oc_plazo p ON p.proveedor_clave = UPPER(LTRIM(RTRIM(o.proveedor_nombre)))
WHERE o.pendiente = 1;
GO

/* ── los parametros, a la vista ─────────────────────────────────────── */
INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial, por confirmar (10/11/2026)'
FROM (VALUES ('recepcion.dias_ventana',  '45',  'numero'),   -- la carga de recepcion relee los ultimos 45 dias, mas lo abierto de cualquier fecha
             ('r00.recepcion_minutos',   '45',  'numero'),   -- la R00 avisa si recepcion no se lee desde hace mas
             ('r00.feriados_dias',       '60',  'numero'),   -- la R00 avisa si los feriados no cubren los proximos 60 dias
             ('oc.semanas',              '52',  'numero'),   -- el historial para el plazo de cada proveedor, como citas.py
             ('oc.muestra_minima',       '5',   'numero'),   -- OC con entrada para que el P90 valga (la de citas.py)
             ('oc.plazo_real_dias',      '2',   'numero'),   -- citas.py: con_plazo pide una mediana de 2 dias o mas
             ('oc.dias_sin_historial',   '15',  'numero'),   -- el plazo de quien no tiene la muestra minima (decision 7)
             ('oc.dias_fuera',           '180', 'numero'),   -- las pendientes de mas de 180 dias quedan fuera (decision 7)
             ('oc.empresas_importacion', 'OPT', 'lista'),    -- 10/11: las OC de Optimar son de importacion: fuera de la vigilancia y del P90
             ('oc.sucursales_importacion', '102', 'lista')   -- 10/11: y las del almacen 102
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
