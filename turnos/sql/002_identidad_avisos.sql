-- 002_identidad_avisos.sql - Identidad (copia de WMS_Usuarios, funciones, vinculos de Telegram,
-- codigos y sesiones), avisos (eventos y avisos con recordatorios programados por el servicio) y la
-- bitacora de solo agregar. Corte 2, F1 (19/10/2026). Nivel 120: sin JSON, sin CREATE OR ALTER.
-- Las fechas de estos esquemas van en datetimeoffset(0) (las de turnos.* siguen como texto ISO).

IF SCHEMA_ID('{p}id') IS NULL EXEC('CREATE SCHEMA [{p}id]');
GO
IF SCHEMA_ID('{p}av') IS NULL EXEC('CREATE SCHEMA [{p}av]');
GO

-- ── identidad ───────────────────────────────────────────────────────────────
IF OBJECT_ID('[{p}id].usuario_wms') IS NULL
CREATE TABLE [{p}id].usuario_wms (
    usuario_id  nvarchar(20) NOT NULL PRIMARY KEY,
    nombre      nvarchar(120) NOT NULL,
    almacenes   nvarchar(60) NOT NULL DEFAULT '',      -- '101,102' tal como lo normaliza el servicio
    rol         nvarchar(20) NOT NULL DEFAULT '',      -- ADMIN, ALMACEN, COMPRAS, GERENCIA, FINANZAS (el rol base del WMS)
    activo      bit NOT NULL DEFAULT 1,
    correo      nvarchar(120) NOT NULL DEFAULT '',
    vistas      nvarchar(200) NOT NULL DEFAULT '',
    copiado_en  datetimeoffset(0) NOT NULL,
    visto_en    datetimeoffset(0) NULL                 -- la ultima copia en la que venia; si falta en una copia, activo pasa a 0
);
GO

IF OBJECT_ID('[{p}id].funcion') IS NULL
CREATE TABLE [{p}id].funcion (
    usuario_id      nvarchar(20) NOT NULL,
    funcion         nvarchar(20) NOT NULL,             -- auditor, aprobador_ajustes, compras, contabilidad
    almacenes       nvarchar(60) NOT NULL DEFAULT '',  -- vacio = todos
    asignada_por    nvarchar(20) NOT NULL,
    asignada_en     datetimeoffset(0) NOT NULL,
    activa          bit NOT NULL DEFAULT 1,
    desactivada_en  datetimeoffset(0) NULL,
    desactivada_por nvarchar(20) NULL,
    CONSTRAINT pk_{p}funcion PRIMARY KEY (usuario_id, funcion)
);
GO

IF OBJECT_ID('[{p}id].vinculo') IS NULL
CREATE TABLE [{p}id].vinculo (
    vinculo_id      int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    usuario_id      nvarchar(20) NOT NULL,
    telegram_id     bigint NOT NULL,
    telegram_nombre nvarchar(120) NOT NULL DEFAULT '',
    vinculado_en    datetimeoffset(0) NOT NULL,
    desactivado_en  datetimeoffset(0) NULL,
    desactivado_por nvarchar(20) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ux_{p}vinculo_telegram')
    CREATE UNIQUE INDEX ux_{p}vinculo_telegram ON [{p}id].vinculo (telegram_id) WHERE desactivado_en IS NULL;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ux_{p}vinculo_usuario')
    CREATE UNIQUE INDEX ux_{p}vinculo_usuario ON [{p}id].vinculo (usuario_id) WHERE desactivado_en IS NULL;
GO

IF OBJECT_ID('[{p}id].codigo_vinculacion') IS NULL
CREATE TABLE [{p}id].codigo_vinculacion (
    codigo        nvarchar(6) NOT NULL PRIMARY KEY,
    usuario_id    nvarchar(20) NOT NULL,
    creado_por    nvarchar(20) NOT NULL,
    creado_en     datetimeoffset(0) NOT NULL,
    vence_en      datetimeoffset(0) NOT NULL,
    usado_en      datetimeoffset(0) NULL,
    usado_por     bigint NULL                           -- telegram_id que lo canjeo
);
GO

IF OBJECT_ID('[{p}id].sesion_pc') IS NULL
CREATE TABLE [{p}id].sesion_pc (
    token_hash  nvarchar(64) NOT NULL PRIMARY KEY,      -- sha256 del enlace de un solo uso
    usuario_id  nvarchar(20) NOT NULL,
    creada_en   datetimeoffset(0) NOT NULL,
    vence_en    datetimeoffset(0) NOT NULL,
    usada_en    datetimeoffset(0) NULL,
    ip          nvarchar(45) NULL
);
GO

IF OBJECT_ID('[{p}id].sesion_app') IS NULL
CREATE TABLE [{p}id].sesion_app (
    sesion_id   nvarchar(36) NOT NULL PRIMARY KEY,
    usuario_id  nvarchar(20) NOT NULL,
    origen      nvarchar(10) NOT NULL,                  -- telegram, pc, dev
    creada_en   datetimeoffset(0) NOT NULL,
    vence_en    datetimeoffset(0) NOT NULL,
    ultima_en   datetimeoffset(0) NULL,
    cerrada_en  datetimeoffset(0) NULL,
    ip          nvarchar(45) NULL
);
GO

-- ── avisos ──────────────────────────────────────────────────────────────────
IF OBJECT_ID('[{p}av].evento') IS NULL
CREATE TABLE [{p}av].evento (
    evento_id    nvarchar(36) NOT NULL PRIMARY KEY,
    tipo         nvarchar(40) NOT NULL,
    entidad      nvarchar(20) NOT NULL,
    entidad_id   nvarchar(60) NOT NULL,
    almacen      nvarchar(10) NOT NULL DEFAULT '',
    datos        nvarchar(max) NULL,                    -- JSON
    creado_en    datetimeoffset(0) NOT NULL,
    atendido_en  datetimeoffset(0) NULL,
    atendido_por nvarchar(20) NULL,
    atendido_con nvarchar(40) NULL                      -- la accion que lo cerro
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}evento_entidad')
    CREATE INDEX ix_{p}evento_entidad ON [{p}av].evento (entidad, entidad_id);
GO

IF OBJECT_ID('[{p}av].aviso') IS NULL
CREATE TABLE [{p}av].aviso (
    aviso_id        int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    evento_id       nvarchar(36) NOT NULL CONSTRAINT fk_{p}aviso_evento REFERENCES [{p}av].evento (evento_id),
    destinatario_id nvarchar(20) NOT NULL,              -- usuario_id del WMS
    canal           nvarchar(10) NOT NULL,              -- telegram, correo
    direccion       nvarchar(120) NOT NULL,             -- telegram_id o correo al momento de programar
    clase           nvarchar(14) NOT NULL,              -- aviso, recordatorio, escalamiento, edicion
    texto           nvarchar(max) NOT NULL,
    botones         nvarchar(max) NULL,                 -- JSON [{texto, accion, datos}]
    programado_para datetimeoffset(0) NOT NULL,
    estado          nvarchar(10) NOT NULL DEFAULT 'pendiente',   -- pendiente, enviado, fallido, cancelado
    intentos        int NOT NULL DEFAULT 0,
    proximo_intento datetimeoffset(0) NULL,
    mensaje_id      nvarchar(60) NULL,                  -- el que devuelve Telegram o n8n
    enviado_en      datetimeoffset(0) NULL,
    error           nvarchar(400) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}aviso_pendiente')
    CREATE INDEX ix_{p}aviso_pendiente ON [{p}av].aviso (estado, programado_para);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}aviso_evento')
    CREATE INDEX ix_{p}aviso_evento ON [{p}av].aviso (evento_id);
GO

-- ── bitacora de solo agregar ────────────────────────────────────────────────
IF OBJECT_ID('[{p}bit].movimiento') IS NULL
CREATE TABLE [{p}bit].movimiento (
    mov_id       bigint IDENTITY(1,1) NOT NULL PRIMARY KEY,
    ts           datetimeoffset(0) NOT NULL,
    entidad      nvarchar(20) NOT NULL,
    entidad_id   nvarchar(60) NOT NULL,
    accion       nvarchar(40) NOT NULL,
    de_estado    nvarchar(30) NULL,
    a_estado     nvarchar(30) NULL,
    actor_id     nvarchar(20) NULL,
    actor_origen nvarchar(10) NOT NULL,                 -- miniapp, bot, wms, sistema, n8n
    datos        nvarchar(max) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}movimiento_entidad')
    CREATE INDEX ix_{p}movimiento_entidad ON [{p}bit].movimiento (entidad, entidad_id, ts);
GO
IF OBJECT_ID('[{p}bit].tr_movimiento_solo_agregar') IS NULL
    EXEC('CREATE TRIGGER [{p}bit].tr_movimiento_solo_agregar ON [{p}bit].movimiento INSTEAD OF UPDATE, DELETE AS
          BEGIN RAISERROR(''La bitacora es de solo agregar: no se corrige ni se borra.'', 16, 1); END');
GO

IF OBJECT_ID('[{p}bit].error') IS NULL
CREATE TABLE [{p}bit].error (
    error_id int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    ts       datetimeoffset(0) NOT NULL,
    donde    nvarchar(60) NOT NULL,
    detalle  nvarchar(max) NOT NULL
);
GO
