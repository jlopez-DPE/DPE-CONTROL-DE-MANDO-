-- 005_diferencias.sql - Las diferencias que quedan después del recuento (corte 2, F4; 19/10/2026): el catálogo de
-- motivos (plan 9), el ajuste (≤ RD$ 5,000 lo decide el encargado; más, gerencia; se cierra con la referencia del SIC)
-- y la investigación del auditor (3 días hábiles). La tabla rec.diferencia viene del 004.

IF OBJECT_ID('[{p}rec].motivo_diferencia') IS NULL
CREATE TABLE [{p}rec].motivo_diferencia (
    motivo_id            nvarchar(30) NOT NULL PRIMARY KEY,
    nombre               nvarchar(120) NOT NULL,
    exige_investigacion  bit NOT NULL DEFAULT 0,
    investigacion_desde_rd float NULL,                      -- exige investigación solo si |impacto| pasa de este monto
    exige_texto          bit NOT NULL DEFAULT 0,            -- OTRO: texto obligatorio, 10 caracteres o más
    activo               bit NOT NULL DEFAULT 1,
    orden                int NOT NULL DEFAULT 0,
    nota                 nvarchar(200) NOT NULL DEFAULT ''
);
GO
IF NOT EXISTS (SELECT 1 FROM [{p}rec].motivo_diferencia)
INSERT INTO [{p}rec].motivo_diferencia (motivo_id, nombre, exige_investigacion, investigacion_desde_rd, exige_texto, activo, orden, nota) VALUES
 ('ERROR_CONTEO',             'Error del primer conteo (el recuento lo corrigió)',       0, NULL, 0, 1, 10, 'solo si el recuento cuadró con el sistema'),
 ('ENTRADA_NO_REGISTRADA',    'Compra recibida sin entrada en el SIC',                   0, NULL, 0, 1, 20, 'lo más común: el camión anterior'),
 ('ENTRADA_ANTICIPADA',       'Entrada registrada antes de llegar la mercancía',         0, NULL, 0, 1, 30, 'R04 lo marca «registrada antes de llegar»'),
 ('VENTA_SIN_DESPACHAR',      'Facturado y todavía en el piso (packing abierto)',        0, NULL, 0, 1, 40, 'el kardex ya la descontó'),
 ('TRASLADO_SIN_REGISTRAR',   'Mercancía en otro almacén o en tránsito sin documento',   1, NULL, 0, 1, 50, '101/102 incluido'),
 ('DEVOLUCION_SIN_REGISTRAR', 'Devolución recibida sin registrar',                       0, NULL, 0, 1, 60, ''),
 ('CODIGO_CRUZADO',           'Está en el código hermano (misma familia)',               0, NULL, 0, 1, 70, 'los «gemelos espejo»'),
 ('FACTOR_PRESENTACION',      'Factor o unidad de la presentación mal aplicados',        0, NULL, 0, 1, 80, ''),
 ('AVERIA_MERMA',             'Avería, merma o vencido sin dar de baja',                 0, 5000, 0, 1, 90, 'exige investigación si pasa de RD$ 5,000'),
 ('FALTANTE_SIN_EXPLICAR',    'Faltante sin causa conocida',                             1, NULL, 0, 1, 100, 'no admite «ajuste» directo'),
 ('SOBRANTE_SIN_EXPLICAR',    'Sobrante sin causa conocida',                             1, NULL, 0, 1, 110, 'ídem'),
 ('OTRO',                     'Otro (texto obligatorio, 10 caracteres o más)',           0, NULL, 1, 1, 120, '');
GO

IF OBJECT_ID('[{p}rec].ajuste') IS NULL
CREATE TABLE [{p}rec].ajuste (
    ajuste_id         nvarchar(36) NOT NULL PRIMARY KEY,
    dif_id            nvarchar(36) NOT NULL CONSTRAINT fk_{p}ajuste_dif REFERENCES [{p}rec].diferencia (dif_id),
    rec_id            nvarchar(30) NOT NULL,
    conteo_id         nvarchar(30) NOT NULL,
    almacen           nvarchar(10) NOT NULL,
    master_id         nvarchar(20) NOT NULL,
    cantidad          float NOT NULL,                       -- la diferencia (físico − sistema): lo que el SIC tiene que mover
    monto_rd          float NOT NULL,                       -- |cantidad × costo|
    requiere_gerencia bit NOT NULL DEFAULT 0,
    estado            nvarchar(12) NOT NULL,                -- propuesto, aprobado, rechazado, registrado
    propuesto_por     nvarchar(20) NOT NULL,
    propuesto_en      datetimeoffset(0) NOT NULL,
    aprobado_por      nvarchar(20) NULL,
    aprobado_en       datetimeoffset(0) NULL,
    rechazado_por     nvarchar(20) NULL,
    rechazado_en      datetimeoffset(0) NULL,
    rechazado_motivo  nvarchar(300) NULL,
    referencia_sic    nvarchar(60) NULL,
    referencia_por    nvarchar(20) NULL,
    referencia_en     datetimeoffset(0) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}ajuste_conteo')
    CREATE INDEX ix_{p}ajuste_conteo ON [{p}rec].ajuste (conteo_id, estado);
GO

IF OBJECT_ID('[{p}rec].investigacion') IS NULL
CREATE TABLE [{p}rec].investigacion (
    inv_id        nvarchar(36) NOT NULL PRIMARY KEY,
    dif_id        nvarchar(36) NOT NULL CONSTRAINT fk_{p}inv_dif REFERENCES [{p}rec].diferencia (dif_id),
    rec_id        nvarchar(30) NOT NULL,
    conteo_id     nvarchar(30) NOT NULL,
    almacen       nvarchar(10) NOT NULL,
    master_id     nvarchar(20) NOT NULL,
    estado        nvarchar(12) NOT NULL,                    -- abierta, tomada, cerrada
    abierta_por   nvarchar(20) NOT NULL,
    abierta_en    datetimeoffset(0) NOT NULL,
    vence_en      datetimeoffset(0) NOT NULL,               -- 3 días hábiles
    auditor_id    nvarchar(20) NULL,
    tomada_en     datetimeoffset(0) NULL,
    cerrada_por   nvarchar(20) NULL,
    cerrada_en    datetimeoffset(0) NULL,
    hallazgo      nvarchar(500) NULL,
    accion        nvarchar(12) NULL,                        -- ajuste, traslado, nada
    aviso_previo  bit NOT NULL DEFAULT 0,
    aviso_vencida bit NOT NULL DEFAULT 0
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}inv_estado')
    CREATE INDEX ix_{p}inv_estado ON [{p}rec].investigacion (estado, vence_en);
GO
