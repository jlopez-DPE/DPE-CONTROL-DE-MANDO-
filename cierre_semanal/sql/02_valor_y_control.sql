/* =====================================================================
   02_valor_y_control.sql - El valor en dinero, las excepciones de politica,
   la edad de cada hallazgo y las vistas ejecutivas (05/10/2026).

   Se puede correr las veces que haga falta: cada paso mira antes si ya esta.
   Se corre DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/02_valor_y_control.sql', B.BASE))"

   QUE AGREGA

   aud.hallazgo
     rd_impacto      (ya existia) el DINERO EN RIESGO: lo que vale, al ultimo
                     costo del kardex, la mercancia cuya situacion el ERP y el
                     almacen no cuentan igual. No es una perdida confirmada.
     costo_unitario  el costo con que se calculo.
     tipo            el estado que la regla le dio (SIN REGISTRO WMS, ENVIO
                     ABIERTO...): el vocabulario de los reportes del WMS.
     tercero         proveedor o contraparte, cuando la regla lo conoce.
     clase_abc       A, B o C del articulo (mod.der_abc).
     aislado_por     la excepcion de politica que lo saca del semaforo.
     horas_habiles   horas abierto, sin contar sabado, domingo ni feriado.
   ctl.excepcion     lo que espera una decision de politica: no impide el
                     cierre, pero la semana tampoco queda limpia.
   mod.der_abc       la clasificacion ABC, por venta de doce meses al costo.
   ctl.salud         R00: lo que se encontro al revisar las fuentes.
   ctl.parametro     los pesos de la prioridad, los umbrales de R00, el ABC y
                     las horas del cierre semanal, con su valor inicial.
   aud.vw_caso, aud.vw_cierre_ejecutivo, aud.vw_top_sku
   ===================================================================== */

IF COL_LENGTH('aud.hallazgo', 'costo_unitario') IS NULL ALTER TABLE aud.hallazgo ADD costo_unitario decimal(18,4) NULL;
IF COL_LENGTH('aud.hallazgo', 'tipo')           IS NULL ALTER TABLE aud.hallazgo ADD tipo           varchar(40)   NULL;
IF COL_LENGTH('aud.hallazgo', 'tercero')        IS NULL ALTER TABLE aud.hallazgo ADD tercero        varchar(120)  NULL;
IF COL_LENGTH('aud.hallazgo', 'clase_abc')      IS NULL ALTER TABLE aud.hallazgo ADD clase_abc      char(1)       NULL;
IF COL_LENGTH('aud.hallazgo', 'aislado_por')    IS NULL ALTER TABLE aud.hallazgo ADD aislado_por    int           NULL;
IF COL_LENGTH('aud.hallazgo', 'horas_habiles')  IS NULL ALTER TABLE aud.hallazgo ADD horas_habiles  decimal(9,1)  NULL;
GO

IF OBJECT_ID('ctl.excepcion') IS NULL
CREATE TABLE ctl.excepcion (
    excepcion_id   int IDENTITY(1,1) PRIMARY KEY,
    nombre         varchar(120) NOT NULL,      -- como se le dice en el mensaje
    regla_id       char(4)      NOT NULL,
    tipo           varchar(40)  NULL,          -- NULL = cualquier tipo de la regla
    almacen_id     int          NULL,          -- NULL = cualquier almacen
    tercero_like   varchar(120) NULL,          -- patron LIKE sobre el proveedor o contraparte; NULL = cualquiera
    motivo         varchar(400) NOT NULL,      -- que decision se espera, y de quien
    vigente_desde  datetime2(0) NOT NULL,
    vigente_hasta  datetime2(0) NULL,          -- al decidirse la politica se le pone fecha: no se borra
    aprobado_por   varchar(120) NOT NULL
);
GO

IF OBJECT_ID('mod.der_abc') IS NULL
CREATE TABLE mod.der_abc (
    articulo_id    varchar(20)   NOT NULL PRIMARY KEY,
    master_id      varchar(20)   NOT NULL,     -- la familia: el ABC se decide por master y lo heredan sus codigos
    rd_venta       decimal(18,2) NOT NULL,     -- venta de la familia en el periodo, al costo
    acumulado_pct  decimal(9,4)  NOT NULL,     -- hasta donde llega la familia en el acumulado, de mayor a menor
    clase          char(1)       NOT NULL,     -- A · B · C
    calculado_ts   datetime2(0)  NOT NULL
);
GO

IF OBJECT_ID('ctl.salud') IS NULL
CREATE TABLE ctl.salud (
    salud_id   bigint IDENTITY(1,1) PRIMARY KEY,
    ts         datetime2(0) NOT NULL,
    fuente     varchar(20)  NOT NULL,          -- ERP · WMS · FOTO · CARGA
    ok         bit          NOT NULL,
    nivel      varchar(10)  NOT NULL,          -- ok · avisa · bloquea
    detalle    varchar(300) NULL
);
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_salud_ts')
    CREATE INDEX ix_salud_ts ON ctl.salud (ts);
GO

/* Los parametros de todo lo anterior, a la vista en ctl.parametro. Son los
   mismos valores que el codigo usa si la fila no existe: sembrarlos no cambia
   nada, pero deja ver que se puede mover y con una fila. Para cambiar uno:
   ponerle vigente_hasta a la fila y agregar otra con el valor nuevo y quien lo
   aprobo. Nadie ha aprobado estos: son los valores con que arranco. */
INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial, por confirmar (05/10/2026)'
FROM (VALUES ('prioridad.peso_abc',               '1.5,1.2,1.0', 'lista'),   -- cuanto pesa un articulo A, B o C en el orden de los casos
             ('prioridad.peso_nivel',             '0.25',        'numero'),  -- cuanto suma cada nivel de edad (24, 48, 72 horas)
             ('escalamiento.avisar_desde_nivel',  '2',           'numero'),  -- 2 = alerta a las 48 y a las 72; 0 = sin alertas
             ('ejecutivo.horas',                  '12:00',       'lista'),   -- a que horas sale el cierre semanal ademas del de las 18:10
             ('abc.meses',                        '12',          'numero'),  -- meses de venta con que se clasifica
             ('abc.cortes',                       '80,95',       'lista'),   -- A hasta el 80 % de la venta; B hasta el 95 %
             ('r00.erp_minutos',                  '45',          'numero'),  -- el ERP leido hace mas que esto: no se juzga
             ('r00.wms_minutos',                  '90',          'numero'),  -- el WMS sin exportar mas que esto: se avisa
             ('r00.caida_pct',                    '10',          'numero')   -- una copia del WMS con este % menos de filas: se avisa
     ) v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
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
        WHEN h.regla_id = 'R28' AND ISNULL(h.tipo, '') = 'SALIDA SIN REVERSAR' THEN 'perdida'      -- 14_anuladas.sql
        ELSE 'otro' END AS naturaleza) n
CROSS APPLY (SELECT CASE WHEN h.aislado_por IS NOT NULL THEN 'X' ELSE '' END
                  + CASE WHEN NULLIF(h.documento_erp, '') IS NOT NULL THEN RTRIM(h.regla_id) + '|' + h.documento_erp
                         WHEN h.regla_id = 'R04' AND NULLIF(h.conteo_wms, '') IS NOT NULL THEN 'R04|' + h.conteo_wms
                         ELSE '|' + h.codigo_citable END AS caso) k
WHERE h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')
GROUP BY k.caso;
GO

/* El tablero de una fila: el semaforo, los casos y el dinero. Un critico
   abierto = No cerrada. Sin criticos pero con observaciones o con casos en
   espera de politica = Con excepciones (la aprueba gerencia). Nada = Limpio. */
CREATE OR ALTER VIEW aud.vw_cierre_ejecutivo AS
SELECT (SELECT semana_id FROM ctl.calendario_operativo WHERE fecha = CAST(GETDATE() AS date)) AS semana_id,
       CASE WHEN x.criticos > 0 THEN 'No cerrada'
            WHEN x.observaciones > 0 OR x.en_espera > 0 THEN 'Con excepciones'
            ELSE 'Limpio' END                             AS estado,
       x.criticos, x.observaciones, x.rd_en_riesgo, x.criticos_mas_48h, x.criticos_mas_72h, x.en_espera, x.rd_en_espera,
       x.rd_perdida, x.rd_vigilar
FROM (SELECT SUM(CASE WHEN severidad = 'B' AND aislado_por IS NULL THEN 1 ELSE 0 END)                         AS criticos,
             SUM(CASE WHEN severidad = 'A' AND aislado_por IS NULL THEN 1 ELSE 0 END)                         AS observaciones,
             SUM(CASE WHEN severidad = 'B' AND aislado_por IS NULL THEN rd_en_riesgo ELSE 0 END)              AS rd_en_riesgo,
             SUM(CASE WHEN severidad = 'B' AND aislado_por IS NULL AND nivel_escalamiento >= 2 THEN 1 ELSE 0 END) AS criticos_mas_48h,
             SUM(CASE WHEN severidad = 'B' AND aislado_por IS NULL AND nivel_escalamiento >= 3 THEN 1 ELSE 0 END) AS criticos_mas_72h,
             SUM(CASE WHEN aislado_por IS NOT NULL THEN 1 ELSE 0 END)                                         AS en_espera,
             SUM(CASE WHEN aislado_por IS NOT NULL THEN rd_en_riesgo ELSE 0 END)                              AS rd_en_espera,
             SUM(CASE WHEN aislado_por IS NULL AND naturaleza = 'perdida' THEN rd_en_riesgo ELSE 0 END)       AS rd_perdida,
             SUM(CASE WHEN aislado_por IS NULL AND naturaleza = 'vigilar' THEN rd_en_riesgo ELSE 0 END)       AS rd_vigilar
      FROM (SELECT severidad, aislado_por, rd_en_riesgo, nivel_escalamiento, naturaleza FROM aud.vw_caso
            UNION ALL SELECT NULL, NULL, 0, 0, NULL) c) x;
GO

/* Los cinco articulos con mas dinero en riesgo entre los criticos que cuentan. */
CREATE OR ALTER VIEW aud.vw_top_sku AS
SELECT TOP 5 h.articulo_id, MAX(a.nombre) AS producto, MIN(h.clase_abc) AS clase_abc, COUNT(*) AS renglones,
       COUNT(DISTINCT h.almacen_id) AS almacenes, SUM(ABS(h.rd_impacto)) AS rd_en_riesgo
FROM aud.hallazgo h
LEFT JOIN mod.dim_articulo a ON a.articulo_id = h.articulo_id AND a.es_vigente = 1
WHERE h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')
  AND h.severidad_actual = 'B' AND h.aislado_por IS NULL AND h.rd_impacto IS NOT NULL AND h.articulo_id IS NOT NULL
GROUP BY h.articulo_id
ORDER BY SUM(ABS(h.rd_impacto)) DESC;
GO
