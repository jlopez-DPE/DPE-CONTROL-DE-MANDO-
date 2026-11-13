/* =====================================================================
   04_reglas_recepcion.sql - Las reglas de la recepcion del servicio (etapa 6,
   F2; plan con visto bueno del 07/11/2026, R18 corregida el 10/11).

   Se puede correr las veces que haga falta. Se corre DENTRO de la base del cierre:

       python -c "import base as B; print(B.ejecutar_script('sql/04_reglas_recepcion.sql', B.BASE))"

   QUE AGREGA

   aud.hallazgo.modo_prueba   1 = la R18 mientras recuento_misma_persona este
                              en true en el servicio. Esos hallazgos viven en
                              el estado «Modo prueba» (no abierto): no cuentan
                              para la semana, la perdida, lo que hay que
                              vigilar ni las listas del bot, y no entran en la
                              linea base. Al pasar el parametro a false quedan
                              en «Modo prueba cerrado» y la R18 arranca limpia.

   mod.fct_rec_salud          lo que las reglas leen de aud.salud del servicio
                              (recuento_misma_persona, entrada_erp_revisado):
                              lo carga cargar_recepcion.py en cada vuelta.

   aud.regla                  R16 a R26.

   ctl.parametro              los umbrales de las reglas nuevas, a la vista.
   ===================================================================== */

IF COL_LENGTH('aud.hallazgo', 'modo_prueba') IS NULL
    ALTER TABLE aud.hallazgo ADD modo_prueba bit NOT NULL CONSTRAINT df_hallazgo_modo_prueba DEFAULT 0;
GO

IF OBJECT_ID('mod.fct_rec_salud') IS NOT NULL AND COL_LENGTH('mod.fct_rec_salud', 'huella') IS NULL
    DROP TABLE mod.fct_rec_salud;     -- la primera forma (10/11, sin filas): pasa a la de las demas vistas
GO
IF OBJECT_ID('mod.fct_rec_salud') IS NULL
CREATE TABLE mod.fct_rec_salud (
    clave                 nvarchar(50)  NOT NULL PRIMARY KEY,
    valor                 nvarchar(400) NULL,
    extraccion_id         bigint        NOT NULL,
    huella                char(64)      NOT NULL,
    cargado_ts            datetime2(0)  NOT NULL,
    actualizado_ts        datetime2(0)  NULL,
    borrado_en_origen_ts  datetime2(0)  NULL
);
GO

/* Lo que el cierre ve de la entrada de cada REC del servicio (R04 ampliada): ligada y cuadra, por referencia (el SIC la tiene
   y el servicio no la ligo: se da por buena y se dice), distinta, pendiente en plazo, pendiente, vencida, sin juzgar. Es una
   derivada: cada corrida la reescribe. La leera el cierre diario (F4). */
IF OBJECT_ID('mod.der_rec_entrada') IS NULL
CREATE TABLE mod.der_rec_entrada (
    rec_id            nvarchar(30)  NOT NULL PRIMARY KEY,
    almacen           nvarchar(10)  NULL,
    proveedor_nombre  nvarchar(160) NULL,
    recibida_en       datetime2(0)  NULL,
    situacion         nvarchar(40)  NOT NULL,
    entrada           varchar(30)   NULL,
    lectura           nvarchar(400) NULL,
    horas_habiles     decimal(9,2)  NULL,
    ejecucion_id      bigint        NULL,
    calculado_ts      datetime2(0)  NOT NULL
);
GO

INSERT INTO aud.regla (regla_id, version, nombre, severidad_base, sla_horas_habiles, area_responsable)
SELECT v.regla_id, 1, v.nombre, v.sev, v.sla, v.area
FROM (VALUES ('R16', 'Factura repetida',                                'B', 24, 'Compras'),
             ('R17', 'Conteo corregido despues de ver lo esperado',     'B', 24, 'Auditoria'),
             ('R18', 'Misma persona conto y reconto',                   'B', 24, 'Auditoria'),
             ('R19', 'Investigacion vencida',                           'B', 24, 'Auditoria'),
             ('R20', 'Ajuste sin referencia del SIC',                   'B', 24, 'Inventario'),
             ('R21', 'Diferencia sin decidir',                          'A', 48, 'Recepcion'),
             ('R22', 'Ajuste sin aprobar',                              'A', 48, 'Gerencia'),
             ('R23', 'Confirmo quien conto',                            'A', 48, 'Auditoria'),
             ('R24', 'Chofer se nego a firmar',                         'A', 48, 'Recepcion'),
             ('R25', 'Camion en patio',                                 'A', 48, 'Recepcion'),
             ('R26', 'Menores acumuladas',                              'A', 48, 'Inventario')
     ) AS v (regla_id, nombre, sev, sla, area)
WHERE NOT EXISTS (SELECT 1 FROM aud.regla r WHERE r.regla_id = v.regla_id AND r.version = 1);
GO

INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
SELECT v.clave, SYSDATETIME(), v.valor, v.tipo, 'valor inicial, por confirmar (10/11/2026)'
FROM (VALUES ('recepcion.entrada_aviso_horas',   '48',   'numero'),   -- R04: sin entrada a las 48 horas habiles (2 dias): ENTRADA PENDIENTE (A)
             ('recepcion.entrada_vencida_horas', '120',  'numero'),   -- R04: a las 120 (5 dias): ENTRADA PENDIENTE, VENCIDA (B)
             ('recepcion.tolerancia_unidades',   '0.5',  'numero'),   -- R04: media unidad, al master, entre lo recibido y la entrada
             ('r12.referencia_margen_pct',       '2',    'numero'),   -- R12: la cantidad del ajuste del SIC, con el 2 % o media unidad
             ('r20.horas',                       '24',   'numero'),   -- R20: aprobado sin referencia un dia habil despues
             ('r21.horas',                       '48',   'numero'),   -- R21: persistente sin decidir dos dias habiles despues
             ('r22.horas',                       '48',   'numero'),   -- R22: con gerencia y sin aprobar dos dias habiles despues
             ('patio.horas',                     '2',    'numero'),   -- R25: mas de 2 horas entre la atencion y la salida
             ('menor_acumulada_rd',              '200',  'numero'),   -- R26: lo mismo que el servicio (conteos.json)
             ('menor_acumulada_dias',            '30',   'numero'),   -- R26
             ('recepcion.reglas_activas',        '0',    'numero')    -- las reglas de recepcion corren con 1 (despues de la corrida en seco)
     ) AS v (clave, valor, tipo)
WHERE NOT EXISTS (SELECT 1 FROM ctl.parametro p WHERE p.clave = v.clave);
GO
