/* =====================================================================
   07_respaldo.sql - El respaldo diario de AuditoriaCierre (10/11/2026, del plan de migracion).

   ctl.respaldo   un renglon por respaldo: el archivo, su tamano, cuanto tardo, si quedo verificado
                  (BACKUP ... COPY_ONLY, CHECKSUM + RESTORE VERIFYONLY), y la copia fuera de esta PC.
                  respaldo_cierre.py lo lee para saber si ya toca (23 horas) y la R00 puede mirarlo.

   Se puede correr las veces que haga falta, DENTRO de la base del cierre.
   ===================================================================== */

IF OBJECT_ID('ctl.respaldo') IS NULL
CREATE TABLE ctl.respaldo (
    respaldo_id    int IDENTITY(1,1) NOT NULL PRIMARY KEY,
    ts             datetime2(0)  NOT NULL,
    archivo        nvarchar(400) NULL,
    bytes          bigint        NULL,
    segundos       decimal(9,1)  NULL,
    ok             bit           NOT NULL,
    error          nvarchar(400) NULL,
    borrados       int           NOT NULL CONSTRAINT df_respaldo_borrados DEFAULT 0,
    copia_destino  nvarchar(400) NULL,
    copia_ok       bit           NULL,             -- NULL: no se intento (sin carpeta, o la copia la hace la sesion)
    copia_error    nvarchar(400) NULL
);
GO
