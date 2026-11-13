-- 019_piloto.sql - Tres mejoras antes del piloto (07/11/2026).
--   rec.entrega: el chofer se negó a firmar el conduce. sin_firma = 1 con la foto del conduce sin firma y un testigo del equipo
--             (testigo_id); hasta que el testigo confirme (testigo_confirmado_en), la entrega queda «sin firma, testigo pendiente».
--   rec.recepcion: la confirmación pasó a quien contó la llegada, por ausencia de los encargados. confirmar_delegado_a (quién),
--             confirmar_delegado_en (cuándo) y confirmar_delegado_motivo: 'ausentes' (todos los encargados del almacén marcados
--             ausentes) o 'sin_respuesta' (ningún encargado confirmó en avisos.json: llegada.confirmar.ausencia_min).
--   id.ausencia: un encargado ausente hasta una fecha (incluida). La marca el Admin en «Vínculos y funciones» o el propio
--             encargado desde su inicio; se quita a mano (quitada_en) o vence sola al pasar la fecha.

IF COL_LENGTH('[{p}rec].entrega', 'sin_firma') IS NULL
    ALTER TABLE [{p}rec].entrega ADD sin_firma bit NOT NULL CONSTRAINT df_{p}entrega_sin_firma DEFAULT 0;
GO
IF COL_LENGTH('[{p}rec].entrega', 'testigo_id') IS NULL
    ALTER TABLE [{p}rec].entrega ADD testigo_id nvarchar(20) NULL;
GO
IF COL_LENGTH('[{p}rec].entrega', 'testigo_confirmado_en') IS NULL
    ALTER TABLE [{p}rec].entrega ADD testigo_confirmado_en datetimeoffset(0) NULL;
GO

IF COL_LENGTH('[{p}rec].recepcion', 'confirmar_delegado_a') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD confirmar_delegado_a nvarchar(20) NULL;
GO
IF COL_LENGTH('[{p}rec].recepcion', 'confirmar_delegado_en') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD confirmar_delegado_en datetimeoffset(0) NULL;
GO
IF COL_LENGTH('[{p}rec].recepcion', 'confirmar_delegado_motivo') IS NULL
    ALTER TABLE [{p}rec].recepcion ADD confirmar_delegado_motivo nvarchar(20) NULL;
GO

IF OBJECT_ID('[{p}id].ausencia') IS NULL
CREATE TABLE [{p}id].ausencia (
    ausencia_id   int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    usuario_id    nvarchar(20) NOT NULL,
    hasta         date NOT NULL,                         -- ausente hasta este día, incluido
    por           nvarchar(20) NOT NULL,
    en            datetimeoffset(0) NOT NULL,
    quitada_por   nvarchar(20) NULL,
    quitada_en    datetimeoffset(0) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_{p}ausencia_usuario')
    CREATE INDEX ix_{p}ausencia_usuario ON [{p}id].ausencia (usuario_id, hasta);
GO
