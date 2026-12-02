/* =====================================================================
   14_anuladas.sql - R28, la factura anulada con movimiento en el kardex
   (direccion, 02/12/2026; plan: planificacion/kardex/regla-anuladas-plan.md,
   con visto bueno ese mismo dia). El codigo esta en anuladas.py.

   Se puede correr las veces que haga falta, DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/14_anuladas.sql', B.BASE))"

   QUE CREA O CAMBIA

   mod.der_factura_anulada   un renglon por factura anulada y producto con
                             algo en el kardex: lo que salio con su numero
                             (clase 6), lo que metieron las devoluciones hechas
                             contra ella (clase 7) y cuanto de eso cubre una
                             factura «Completa» del mismo cliente y sucursal
                             que la reemplazo, devolucion por devolucion
                             (anuladas.cubrir). La rehace
                             cargar.py --diario (anuladas.cargar), empresa por
                             empresa; el cliente va solo por su numero.
   aud.regla                 R28, version 1, area Sistemas, 70 horas habiles
                             (7 dias). Severidad base B: la salida sin reversar
                             es critica; la devolucion sin salida nace A.
   aud.vw_caso               la naturaleza de R28: «SALIDA SIN REVERSAR» es
                             perdida; lo demas de R28, «otro» (no es perdida).
                             Es la misma regla que dinero.naturaleza.
   ctl.parametro             r28.dias = 400 (la ventana).

   La vista se repite entera (CREATE OR ALTER): es la de
   02_valor_y_control.sql con una linea mas, y 02 lleva la misma linea.
   ===================================================================== */

IF OBJECT_ID('mod.der_factura_anulada') IS NULL
CREATE TABLE mod.der_factura_anulada (
    empresa            char(3)       NOT NULL,
    sucursal_id        int           NOT NULL,
    factura_id         int           NOT NULL,
    articulo_id        varchar(20)   NOT NULL,     -- el del kardex (el producto principal)
    fecha              date          NULL,         -- de la factura anulada
    cliente_id         varchar(20)   NULL,         -- su numero; nunca el nombre
    almacen_id         int           NULL,         -- el del renglon del kardex
    salio              decimal(18,4) NOT NULL,     -- clase 6 con el numero de la anulada, en su sucursal
    metio              decimal(18,4) NOT NULL,     -- clase 7 de las devoluciones hechas contra ella
    con_otra           decimal(18,4) NOT NULL,     -- lo devuelto que cubre una factura que la reemplazo (devolucion por devolucion)
    otra_factura       varchar(200)  NULL,         -- las que la reemplazaron (sucursal-numero)
    devoluciones       varchar(200)  NULL,         -- las devoluciones contra ella (sucursal-numero)
    ultima_devolucion  date          NULL,
    costo              decimal(18,4) NULL,         -- el del movimiento del kardex
    cargado_ts         datetime2(0)  NOT NULL,
    CONSTRAINT pk_der_factura_anulada PRIMARY KEY (empresa, sucursal_id, factura_id, articulo_id)
);
GO
/* La primera version (02/12/2026, 1:31 p. m., vacia) la creo con varchar(30): caben varias que la reemplazaron. */
IF COL_LENGTH('mod.der_factura_anulada', 'otra_factura') < 200
    ALTER TABLE mod.der_factura_anulada ALTER COLUMN otra_factura varchar(200) NULL;
GO

INSERT INTO aud.regla (regla_id, version, nombre, severidad_base, sla_horas_habiles, area_responsable, parametros)
SELECT 'R28', 1, 'Factura anulada con movimiento en el kardex', 'B', 70, 'Sistemas', 'r28.dias=400'
WHERE NOT EXISTS (SELECT 1 FROM aud.regla r WHERE r.regla_id = 'R28' AND r.version = 1);
GO

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT 'r28.dias', SYSDATETIME(), '400', 'numero', 'direccion 02/12/2026'
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = 'r28.dias');
GO

/* Un CASO es lo que una accion resuelve: el documento (un envio, una entrada,
   un ajuste); en R04, sin entrada del ERP, la recepcion del WMS; si no, el
   hallazgo. Lo aislado por una excepcion es su propio caso. Es la misma cuenta
   que hace el bot (pulso.casos); banco_valor.py comprueba que coinciden. */
CREATE OR ALTER VIEW aud.vw_caso AS
SELECT k.caso,
       MIN(h.regla_id)                                   AS regla_id,
       MAX(h.severidad_actual)                           AS severidad,        -- B si algun renglon es B
       MAX(h.aislado_por)                                AS aislado_por,
       MIN(h.almacen_id)                                 AS almacen_id,
       MIN(h.documento_erp)                              AS documento_erp,
       MIN(h.conteo_wms)                                 AS conteo_wms,
       MIN(h.tipo)                                       AS tipo,
       MIN(h.tercero)                                    AS tercero,
       COUNT(*)                                          AS renglones,
       SUM(ABS(ISNULL(h.rd_impacto, 0)))                 AS rd_en_riesgo,
       MIN(h.detectado_ts)                               AS detectado_ts,
       MAX(ISNULL(h.horas_habiles, 0))                   AS horas_habiles,
       MAX(h.nivel_escalamiento)                         AS nivel_escalamiento,
       MIN(h.clase_abc)                                  AS clase_abc,        -- A si algun articulo es A
       MIN(n.naturaleza)                                 AS naturaleza        -- perdida, vigilar u otro (dinero.py)
FROM aud.hallazgo h
/* Lo mismo que dinero.naturaleza: perdida es el monto de una discrepancia; a vigilar, una operacion abierta. */
CROSS APPLY (SELECT CASE
        WHEN h.regla_id = 'R12' AND ISNULL(h.tipo, '') = 'CONTEO ABIERTO' THEN 'vigilar'
        WHEN h.regla_id = 'R12' AND ISNULL(h.tipo, '') = N'AJUSTE TARDÍO' THEN 'otro'
        WHEN h.regla_id = 'R12' THEN CASE WHEN h.diferencia < 0 THEN 'perdida' ELSE 'otro' END
        WHEN h.regla_id = 'R10' AND ISNULL(h.tipo, '') = 'PAR DE CRUCE DESCUADRADO' THEN CASE WHEN h.diferencia < 0 THEN 'perdida' ELSE 'otro' END
        WHEN h.regla_id = 'R10' THEN CASE WHEN EXISTS (SELECT 1 FROM mod.fct_movimiento m WHERE m.clase_id IN (18, 19)
                                                       AND CAST(m.documento AS varchar(30)) = h.documento_erp) THEN 'perdida' ELSE 'vigilar' END
        WHEN h.regla_id IN ('R01', 'R02', 'R03', 'R04', 'R05', 'R06', 'R07', 'R11') THEN 'vigilar'
        WHEN h.regla_id = 'R28' AND ISNULL(h.tipo, '') = 'SALIDA SIN REVERSAR' THEN 'perdida'
        ELSE 'otro' END AS naturaleza) n
CROSS APPLY (SELECT CASE WHEN h.aislado_por IS NOT NULL THEN 'X' ELSE '' END
                  + CASE WHEN NULLIF(h.documento_erp, '') IS NOT NULL THEN RTRIM(h.regla_id) + '|' + h.documento_erp
                         WHEN h.regla_id = 'R04' AND NULLIF(h.conteo_wms, '') IS NOT NULL THEN 'R04|' + h.conteo_wms
                         ELSE '|' + h.codigo_citable END AS caso) k
WHERE h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')
GROUP BY k.caso;
GO
