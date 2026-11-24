# -*- coding: utf-8 -*-
"""
banco_cargar_recepcion.py - La recepcion del servicio en el cierre (etapa 6, F1).

  1. Solo lectura de verdad. La cadena abre con ApplicationIntent=ReadOnly; el
     seguro niega un INSERT y un UPDATE y los anota (ctl.escritura_negada); si
     algo salta el seguro con el cursor crudo, el servidor tambien niega (la
     sesion es aud_lector). Se niega a conectar al servidor del ERP. Y el codigo
     del cierre no nombra ningun esquema del servicio que no sea aud.
  2. La carga: la ventana de 45 dias mas lo abierto de cualquier fecha (y lo
     que el cierre tenia por abierto); idempotente (dos cargas no cambian ni una
     fila); cada fila con el extraccion_id de su lote; la REC que cambia de
     estado se actualiza en su lugar; lo borrado en el origen se marca.
  3. Las fechas: de datetimeoffset (-04:00) y de texto ISO a hora local sin
     correrse de dia: 23:30 y 00:10 en -04:00, y una hora en UTC.
  4. La R00 de recepcion: /api/v1/salud que no responde o trae alertas, una
     vista que no se pudo leer, la sentencia negada, los feriados de los dos
     calendarios; y cada lote con la hora de la ultima lectura del SIC.

Los datos de prueba viven en Recepcion_pruebas, esquema p_crec_aud: tablas con
la misma forma que las vistas aud de Recepcion (copiadas de su estructura), con
su propio usuario de lectura. Del lado del cierre, todo corre en una
transaccion sobre AuditoriaCierre que se deshace al final.

    python banco_cargar_recepcion.py
"""
import datetime as dt
import json
import os
import re
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B                    # noqa: E402
import cargar_recepcion as CR       # noqa: E402
import lector_recepcion as L        # noqa: E402
import salud as S                   # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


PRUEBAS, ESQ, LECTOR = "Recepcion_pruebas", "p_crec_aud", "p_crec_lector"
AHORA = dt.datetime(2026, 12, 15, 10, 0)
TZ = "-04:00"


def hace(dias, hora="09:00:00", zona=TZ):
    return "%s %s %s" % ((AHORA.date() - dt.timedelta(days=dias)).isoformat(), hora, zona)


def fecha_txt(dias):
    return (AHORA.date() - dt.timedelta(days=dias)).isoformat()


# ── 1. Solo lectura ─────────────────────────────────────────────────────────
print("\n-- 1. Solo lectura --")
lec_real = L.LectorRecepcion()
debe("ApplicationIntent=ReadOnly" in lec_real.cadena(con_clave=False), "la cadena abre con ApplicationIntent=ReadOnly")
if os.getenv("SQL_SERVER"):
    try:
        L.LectorRecepcion(servidor=os.getenv("SQL_SERVER"))
        debe(False, "con el servidor del ERP deberia negarse a conectar")
    except RuntimeError as e:
        debe("ERP" in str(e), "con el servidor del ERP se niega a conectar")
debe(L.objecion("SELECT a FROM aud.recepciones WHERE b = 'x'") is None and L.objecion("SELECT a FROM aud.lineas WHERE r IN (SELECT r FROM aud.recepciones)") is None,
     "un SELECT sobre vistas aud (con subconsulta) pasa")
casos = {"INSERT INTO aud.salud (clave, valor) VALUES ('x', 'y')": "no es un SELECT", "UPDATE aud.salud SET valor = 'y'": "no es un SELECT",
         "SELECT * INTO #x FROM aud.salud": "INTO", "SELECT * FROM aud.salud; DELETE FROM aud.salud": ";", "SELECT * FROM dbo.algo": "fuera de",
         "SELECT * FROM Recepcion.aud.salud": "tres partes", "SELECT * FROM aud.salud a JOIN sys.tables t ON 1 = 1": "fuera de",
         "SELECT * FROM aud.salud -- nada": "comentarios", "SELECT * FROM salud": "fuera de"}
malos = [s for s, m in casos.items() if not (L.objecion(s) or "").count(m) and m not in (L.objecion(s) or "")]
debe(not malos, "el seguro objeta INSERT, UPDATE, SELECT INTO, dos sentencias, otro esquema, otra base, comentarios y un nombre sin esquema%s"
     % ((" (no objeto: %s)" % malos) if malos else ""))

with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    try:
        antes = cur.execute("SELECT COUNT(*) FROM ctl.escritura_negada").fetchone()[0]
        with L.LectorRecepcion(anotar=CR._anotador(cur)) as lec:
            debe(lec.identidad == "aud_lector", "la sesion de lectura en Recepcion es aud_lector (%s)" % lec.identidad)
            debe(len(lec.leer("SELECT clave FROM aud.salud")) > 0, "lee aud.salud")
            negadas = 0
            for sql in ("INSERT INTO aud.salud (clave, valor) VALUES ('prueba', 'x')", "UPDATE aud.salud SET valor = valor WHERE clave = 'no-existe'"):
                try:
                    lec.leer(sql)
                except L.EscrituraNegada:
                    negadas += 1
            filas = cur.execute("SELECT motivo, sentencia FROM ctl.escritura_negada WHERE negada_id > (SELECT ISNULL(MAX(negada_id), 0) - 2 FROM ctl.escritura_negada)").fetchall()
            debe(negadas == 2 and cur.execute("SELECT COUNT(*) FROM ctl.escritura_negada").fetchone()[0] == antes + 2
                 and any("INSERT" in f[1] for f in filas) and any("UPDATE" in f[1] for f in filas),
                 "un INSERT y un UPDATE por esa conexion: el seguro los niega y quedan anotados en ctl.escritura_negada")
            try:
                lec.cursor_crudo().execute("UPDATE aud.salud SET valor = valor WHERE clave = 'no-existe'")
                debe(False, "saltando el seguro, el servidor deberia negar el UPDATE")
            except Exception as e:      # noqa: BLE001
                debe("permission" in str(e).lower() or "permiso" in str(e).lower(), "saltando el seguro con el cursor crudo, el servidor niega el UPDATE (%s)"
                     % re.sub(r"\s+", " ", str(e))[60:140])
            try:
                lec.cursor_crudo().execute("INSERT INTO aud.salud (clave, valor) VALUES ('prueba', 'x')")
                debe(False, "saltando el seguro, el servidor deberia negar el INSERT")
            except Exception as e:      # noqa: BLE001
                debe("permission" in str(e).lower() or "permiso" in str(e).lower(), "y el INSERT")
    finally:
        con.rollback()

PATRON = re.compile(r"\b(rec|turnos|av)\.[A-Za-z_\[]", re.IGNORECASE)
aqui = Path(__file__).resolve().parent
revisados, hallados = 0, []
for p in sorted(aqui.rglob("*")):
    if (p.is_dir() or p.suffix not in (".py", ".sql", ".ps1", ".json", ".sh") or p.name.startswith("banco_") or "logs" in p.parts or "__pycache__" in p.parts
            or ".venv" in p.parts):        # 10/11/2026: el entorno propio del cierre (sus librerias no son codigo del cierre)
        continue
    revisados += 1
    for i, linea in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if PATRON.search(linea):
            hallados.append("%s:%d" % (p.name, i))
debe(revisados >= 25 and not hallados, "el codigo del cierre (%d archivos, sin los bancos) no nombra rec., turnos. ni av.: solo las vistas aud%s"
     % (revisados, (" (" + ", ".join(hallados[:5]) + ")") if hallados else ""))

# ── la Recepcion de prueba ──────────────────────────────────────────────────
import pyodbc                       # noqa: E402

VISTAS_PRUEBA = list(dict.fromkeys([v.nombre for v in CR.VISTAS] + ["salud"]))     # salud ya es una vista cargada desde F2


def admin():
    return pyodbc.connect("DRIVER={%s};SERVER=%s;DATABASE=%s;Trusted_Connection=yes;TrustServerCertificate=yes" % (B.DRIVER, B.SERVIDOR, PRUEBAS), autocommit=True)


def preparar():
    with admin() as a:
        c = a.cursor()
        for (t,) in c.execute("SELECT t.name FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id WHERE s.name = ?", ESQ).fetchall():
            c.execute("DROP TABLE [%s].[%s]" % (ESQ, t))
        if c.execute("SELECT 1 FROM sys.database_principals WHERE name = ?", LECTOR).fetchone():
            c.execute("DROP USER [%s]" % LECTOR)
        if c.execute("SELECT 1 FROM sys.schemas WHERE name = ?", ESQ).fetchone():
            c.execute("DROP SCHEMA [%s]" % ESQ)
        c.execute("CREATE SCHEMA [%s]" % ESQ)
        for v in VISTAS_PRUEBA:
            # La misma forma que la vista real: con UNION ALL no se hereda ningun IDENTITY y con el LEFT JOIN vacio todas aceptan nulos.
            c.execute("SELECT TOP 0 q.* INTO [{e}].[{v}] FROM (SELECT 1 AS d) x LEFT JOIN (SELECT * FROM [Recepcion].[aud].[{v}] UNION ALL "
                      "SELECT * FROM [Recepcion].[aud].[{v}]) q ON 1 = 0".format(e=ESQ, v=v))
        c.execute("CREATE USER [%s] WITHOUT LOGIN" % LECTOR)
        c.execute("GRANT SELECT ON SCHEMA::[%s] TO [%s]" % (ESQ, LECTOR))


def meter(vista, filas):
    with admin() as a:
        c = a.cursor()
        for f in filas:
            cols = list(f)
            c.execute("INSERT INTO [%s].[%s] (%s) VALUES (%s)" % (ESQ, vista, ", ".join(cols), ", ".join("?" * len(cols))), [f[k] for k in cols])


def cambiar(sql, *params):
    with admin() as a:
        a.cursor().execute(sql.replace("{e}", "[%s]" % ESQ), *params)


def lector_prueba(cur):
    return L.LectorRecepcion(base=PRUEBAS, esquema=ESQ, usuario="", usuario_lectura=LECTOR, anotar=CR._anotador(cur))


preparar()
meter("recepciones", [
    {"rec_id": "REC-T-001", "almacen": "101", "proveedor_nombre": "PLASTIFAR SA", "factura": "F-1", "estado": "Llegada contada", "creada_en": hace(2),
     "entrada_erp": "pendiente", "productos": 2, "entrada_erp_fecha": None},
    {"rec_id": "REC-T-002", "almacen": "101", "proveedor_nombre": "PLASTIFAR SA", "factura": "F-2", "estado": "Recibida", "creada_en": hace(5),
     "recibida_en": hace(5, "11:00:00"), "entrada_erp": "ligada", "entrada_erp_id": 4501, "entrada_erp_fecha": fecha_txt(4)},
    {"rec_id": "REC-T-003", "almacen": "101", "estado": "Recibida", "creada_en": hace(100), "entrada_erp": "ligada"},
    {"rec_id": "REC-T-004", "almacen": "101", "estado": "Llegada en curso", "creada_en": hace(100), "entrada_erp": "pendiente"},
    {"rec_id": "REC-T-005", "almacen": "101", "estado": "Recibida", "creada_en": hace(1, "23:30:00"), "entrada_erp": "pendiente",
     "confirmar_delegado_a": "8", "confirmar_delegado_en": hace(1, "23:40:00"), "confirmar_delegado_motivo": "ausentes", "entrega_sin_firma": 1,
     "entrega_testigo_id": "9"},
    {"rec_id": "REC-T-006", "almacen": "101", "estado": "Creada", "creada_en": hace(0, "00:10:00")},
    {"rec_id": "REC-T-007", "almacen": "101", "estado": "Creada", "creada_en": hace(0, "03:30:00", "+00:00")}])
meter("lineas", [{"linea_id": "L-1", "rec_id": "REC-T-001", "master_id": "1652", "esperado": 500.0, "recibido": 480.0, "costo_oc": 48.0, "falta": 20.0, "falta_rd": 960.0, "vino": 1},
                 {"linea_id": "L-2", "rec_id": "REC-T-001", "master_id": "1248", "esperado": 300.0, "vino": 1},
                 {"linea_id": "L-3", "rec_id": "REC-T-002", "master_id": "1652", "esperado": 10.0, "recibido": 10.0, "vino": 1},
                 {"linea_id": "L-4", "rec_id": "REC-T-003", "master_id": "1652", "esperado": 1.0, "vino": 1},
                 {"linea_id": "L-5", "rec_id": "REC-T-004", "master_id": "5000", "esperado": 7.0, "vino": 1}])
meter("lineas_oc", [{"linea_id": "L-1", "rec_id": "REC-T-001", "master_id": "1652", "orden_oc": "10102401", "fecha_oc": fecha_txt(9), "esperado": 500.0},
                    {"linea_id": "L-1", "rec_id": "REC-T-001", "master_id": "1652", "orden_oc": "10102405", "fecha_oc": fecha_txt(8), "esperado": 0.0}])
meter("conteos", [{"conteo_id": "REC-T-001", "rec_id": "REC-T-001", "tipo": "existencia", "estado": "Iniciado", "creado_en": hace(2)},
                  {"conteo_id": "REC-T-003", "rec_id": "REC-T-003", "tipo": "existencia", "estado": "Cerrado", "creado_en": hace(100)},
                  {"conteo_id": "PRV-T-001", "tipo": "existencia", "estado": "Por tomar", "provisional": 1, "creado_en": hace(60)}])
meter("conteo_lineas", [{"conteo_id": "REC-T-001", "rec_id": "REC-T-001", "master_id": "1652", "stock_foto": 50.0, "fisico_total": 45.0, "diferencia": -5.0,
                         "contado_por": "8", "contado_en": hace(2, "10:00:00")},
                        {"conteo_id": "REC-T-001", "rec_id": "REC-T-001", "master_id": "1248", "stock_foto": -3.0, "contado_por": "7"},
                        {"conteo_id": "REC-T-003", "rec_id": "REC-T-003", "master_id": "1652", "stock_foto": 1.0}])
meter("diferencias", [{"dif_id": "D-1", "rec_id": "REC-T-004", "master_id": "5000", "estado": "Persistente", "creada_en": hace(70), "cantidad": -2.0},
                      {"dif_id": "D-2", "rec_id": "REC-T-003", "master_id": "1652", "estado": "Ajustada", "creada_en": hace(70)},
                      {"dif_id": "D-3", "rec_id": "REC-T-001", "master_id": "1652", "estado": "Menor", "creada_en": hace(3), "impacto_rd": 150.0}])
meter("ajustes", [{"ajuste_id": "A-1", "dif_id": "D-1", "estado": "aprobado", "propuesto_en": hace(60), "monto_rd": 6000.0, "requiere_gerencia": 1},
                  {"ajuste_id": "A-2", "dif_id": "D-2", "estado": "registrado", "propuesto_en": hace(60), "referencia_sic": "AJ-77"}])
meter("investigaciones", [{"inv_id": "I-1", "dif_id": "D-1", "estado": "abierta", "abierta_en": hace(50), "vence_en": hace(47)}])
meter("correcciones", [{"version_id": 1, "rec_id": "REC-T-001", "linea_id": "L-1", "master_id": "1652", "version": 1, "origen": "original", "recibido": 480.0,
                        "en": hace(3), "motivo": "teclear"}])
meter("turnos", [{"turno_id": "T-1", "almacen": "101", "fecha": fecha_txt(1), "llegada": "%sT23:30:00-04:00" % fecha_txt(1), "estado_cola": "atendido",
                  "atencion_inicio": "%sT23:35:00-04:00" % fecha_txt(1), "rec_id": "REC-T-005"},
                 {"turno_id": "T-2", "almacen": "101", "fecha": fecha_txt(80), "estado_cola": "atendido", "salida": "%sT12:00:00-04:00" % fecha_txt(80)},
                 {"turno_id": "T-3", "almacen": "101", "fecha": fecha_txt(80), "estado_cola": "espera"}])
meter("avisos", [{"evento_id": "E-1", "tipo": "factura.repetida", "creado_en": hace(1)},
                 {"evento_id": "E-2", "aviso_id": 1, "tipo": "turno.nuevo", "creado_en": hace(10), "atendido_en": hace(10, "09:03:00"), "estado": "enviado",
                  "tiempo_respuesta_min": 3.0, "texto": "no viaja"},
                 {"evento_id": "E-2", "aviso_id": 2, "tipo": "turno.nuevo", "creado_en": hace(10), "atendido_en": hace(10, "09:03:00"), "estado": "retirado"},
                 {"evento_id": "E-3", "aviso_id": 3, "tipo": "salida.pendiente", "creado_en": hace(90), "estado": "enviado"}])
meter("movimientos", [{"mov_id": 1, "ts": hace(1), "entidad": "turno", "entidad_id": "T-9", "accion": "factura_repetida", "a_estado": "REC-T-002",
                       "datos": json.dumps({"factura": "F-2"})},
                      {"mov_id": 2, "ts": hace(1), "entidad": "recepcion", "entidad_id": "REC-T-001", "accion": "creada"},
                      {"mov_id": 3, "ts": hace(100), "entidad": "recepcion", "entidad_id": "REC-T-003", "accion": "llegada_reabierta"}])
meter("usuarios", [{"usuario_id": "7", "nombre": "Pedro", "rol": "ALMACEN", "activo": 1, "con_telegram": 1},
                   {"usuario_id": "8", "nombre": "Ana", "rol": "ALMACEN", "activo": 1, "con_telegram": 0}])
meter("agenda", [{"fecha": fecha_txt(-1), "almacen": "101", "proveedor": "PLASTIFAR SA", "origen": "habitual", "hora": "09:30", "calculado_en": hace(1, "17:00:00")}])
meter("salud", [{"clave": "entrada_erp_revisado", "valor": "%sT09:45:00-04:00" % AHORA.date().isoformat()}])

TABLAS = [v.tabla for v in CR.VISTAS]


def foto(cur):
    out = {}
    for t in TABLAS:
        out[t] = [tuple(r) for r in cur.execute("SELECT * FROM %s ORDER BY 1, 2" % t).fetchall()]
    return out


def llaves(cur, tabla, col, solo_vivas=True):
    return {r[0] for r in cur.execute("SELECT %s FROM %s%s" % (col, tabla, " WHERE borrado_en_origen_ts IS NULL" if solo_vivas else "")).fetchall()}


print("\n-- 2. La carga --")
with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    try:
        for t in TABLAS:
            cur.execute("DELETE FROM %s" % t)
        # La ultima lectura del SIC del cierre, a mano: compras y kardex de las dos empresas (la mas vieja, a las 09:40).
        for fuente, tabla, minutos in (("ERP_DPE", "TsupRecepcionMercancias", 20), ("ERP_DPE", "TinvMovimientosDetalle", 10),
                                       ("ERP_OPT", "TsupRecepcionMercancias", 12), ("ERP_OPT", "TinvMovimientosDetalle", 11)):
            cur.execute("INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, inicio_ts, fin_ts, estado) VALUES (?, ?, 'incremental', ?, ?, 'ok')",
                        fuente, tabla, AHORA - dt.timedelta(minutes=minutos), AHORA - dt.timedelta(minutes=minutos - 1))
        with lector_prueba(cur) as lec:
            debe(lec.identidad == LECTOR, "la Recepcion de prueba se lee con su propio usuario de lectura (%s)" % lec.identidad)
            r1 = CR.cargar(cur, lec, ESQ, AHORA)
        debe(llaves(cur, "mod.fct_rec_recepcion", "rec_id") == {"REC-T-001", "REC-T-002", "REC-T-004", "REC-T-005", "REC-T-006", "REC-T-007"},
             "la ventana de 45 dias mas lo abierto: entra la REC de hace 100 dias sin recibir (004); no la de hace 100 dias ya ligada (003)")
        debe(llaves(cur, "mod.fct_rec_linea", "linea_id") == {"L-1", "L-2", "L-3", "L-5"} and len(llaves(cur, "mod.fct_rec_linea_oc", "orden_oc")) == 2,
             "las lineas y sus OC van con su REC (no la de la 003)")
        debe(llaves(cur, "mod.fct_rec_conteo", "conteo_id") == {"REC-T-001", "PRV-T-001"} and len(llaves(cur, "mod.fct_rec_conteo_linea", "master_id")) == 2,
             "los conteos: el de la ventana y el provisional abierto de hace 60 dias; el cerrado de hace 100 no, ni sus lineas")
        debe(llaves(cur, "mod.fct_rec_diferencia", "dif_id") == {"D-1", "D-3"} and llaves(cur, "mod.fct_rec_ajuste", "ajuste_id") == {"A-1"}
             and llaves(cur, "mod.fct_rec_investigacion", "inv_id") == {"I-1"},
             "diferencias, ajustes e investigaciones: lo abierto de hace 50 a 70 dias entra; lo ajustado y lo registrado de entonces, no")
        debe(llaves(cur, "mod.fct_rec_turno", "turno_id") == {"T-1", "T-3"}, "turnos: el de ayer sin salida y el de hace 80 dias en espera; no el que ya salio")
        av = {(r[0], r[1]) for r in cur.execute("SELECT evento_id, aviso_id FROM mod.fct_rec_aviso").fetchall()}
        debe(av == {("E-1", 0), ("E-2", 1), ("E-2", 2), ("E-3", 3)}, "avisos: el evento sin aviso (aviso_id 0), los dos de un evento y el abierto de hace 90 dias")
        debe(llaves(cur, "mod.fct_rec_movimiento", "accion") == {"factura_repetida"}, "movimientos: solo factura_repetida y llegada_reabierta, y en la ventana")
        debe(len(llaves(cur, "mod.dim_rec_usuario", "usuario_id")) == 2 and len(llaves(cur, "mod.fct_rec_agenda", "proveedor")) == 1, "usuarios y agenda")
        cols = {r[0] for r in cur.execute("SELECT c.name FROM sys.columns c WHERE c.object_id = OBJECT_ID('mod.fct_rec_aviso')").fetchall()}
        debe("texto" not in cols, "el texto de los avisos no viaja al cierre")

        lotes = {r[0]: r for r in cur.execute("""SELECT tabla_origen, extraccion_id, estado, filas_leidas, sic_cierre_ts, sic_servicio_ts, modo, marca_desde
                                                 FROM ctl.extraccion WHERE fuente = 'RECEPCION' AND inicio_ts = ?""", AHORA).fetchall()}
        debe(len(lotes) == len(CR.VISTAS) and all(x[2] == "ok" for x in lotes.values()) and lotes["aud.recepciones"][3] == 6
             and lotes["aud.recepciones"][7] == dt.datetime(2026, 10, 31) and lotes["aud.usuarios"][6] == "completa",
             "un lote por vista en ctl.extraccion (fuente RECEPCION), ok, con lo leido y la ventana (desde el 31/10)")
        debe(all(x[4] == AHORA - dt.timedelta(minutes=20) for x in lotes.values()),
             "cada lote guarda la ultima lectura del SIC del cierre: la mas vieja de compras y kardex (09:40)")
        debe(all(x[5] == dt.datetime(2026, 12, 15, 9, 45) for x in lotes.values()), "y la del servicio (entrada_erp_revisado, 09:45)")
        sin_lote = []
        for v in CR.VISTAS:
            ids = {r[0] for r in cur.execute("SELECT DISTINCT extraccion_id FROM %s" % v.tabla).fetchall()}
            if ids and ids != {lotes["aud." + v.nombre][1]}:
                sin_lote.append(v.nombre)
        debe(not sin_lote, "cada fila lleva el extraccion_id del lote de su vista")
        marcas = cur.execute("SELECT COUNT(*) FROM ctl.marca_agua WHERE fuente = 'RECEPCION' AND actualizado_ts = ?", AHORA).fetchone()[0]
        debe(marcas == len(CR.VISTAS), "ctl.marca_agua: hasta donde se leyo cada vista")

        print("\n-- 3. Las fechas --")
        f = {r[0]: r[1] for r in cur.execute("SELECT rec_id, creada_en FROM mod.fct_rec_recepcion").fetchall()}
        debe(f["REC-T-005"] == dt.datetime(2026, 12, 14, 23, 30), "23:30 en -04:00 queda 14/12 23:30: no pasa al dia siguiente")
        debe(f["REC-T-006"] == dt.datetime(2026, 12, 15, 0, 10), "00:10 en -04:00 queda 15/12 00:10: no vuelve al dia anterior")
        debe(f["REC-T-007"] == dt.datetime(2026, 12, 14, 23, 30), "03:30 en UTC es 14/12 23:30 en Santo Domingo: se convierte el instante, no se recorta la zona")
        t1 = cur.execute("SELECT fecha, llegada, atencion_inicio FROM mod.fct_rec_turno WHERE turno_id = 'T-1'").fetchone()
        debe(t1[0] == dt.date(2026, 12, 14) and t1[1] == dt.datetime(2026, 12, 14, 23, 30), "el turno (texto ISO con zona): 14/12 a las 23:30, en su dia")
        r5 = cur.execute("""SELECT confirmar_delegado_en, entrega_sin_firma, entrada_erp_fecha FROM mod.fct_rec_recepcion WHERE rec_id = 'REC-T-005'""").fetchone()
        debe(r5[0] == dt.datetime(2026, 12, 14, 23, 40) and r5[1] == 1, "la confirmacion por ausencia y el conduce sin firma (020) llegan con su hora local")
        debe(cur.execute("SELECT entrada_erp_fecha FROM mod.fct_rec_recepcion WHERE rec_id = 'REC-T-002'").fetchone()[0] == dt.date(2026, 12, 11),
             "una fecha sin hora (entrada_erp_fecha) no se toca")
        debe(L.a_local(dt.datetime(2026, 12, 15, 3, 30, tzinfo=dt.timezone.utc)) == dt.datetime(2026, 12, 14, 23, 30)
             and L.a_local("2026-12-14T23:30:00-0400") == dt.datetime(2026, 12, 14, 23, 30) and L.a_local("2026-12-15T03:30:00Z") == dt.datetime(2026, 12, 14, 23, 30)
             and L.a_local("2026-12-15 00:10:00.123") == dt.datetime(2026, 12, 15, 0, 10) and L.a_local("2026-12-15") == dt.date(2026, 12, 15),
             "a_local: con zona, con Z, con -0400, sin zona (se deja) y solo fecha")

        print("\n-- 2b. Idempotente, en su lugar, lo viejo que se cierra y lo borrado --")
        antes = foto(cur)
        with lector_prueba(cur) as lec:
            r2 = CR.cargar(cur, lec, ESQ, AHORA + dt.timedelta(minutes=30))
        debe(foto(cur) == antes and all(x["nuevas"] == 0 and x["cambiadas"] == 0 and x["borradas"] == 0 for x in r2.values()),
             "dos cargas seguidas: ni una fila nueva, cambiada ni borrada; las tablas quedan identicas (extraccion_id incluido)")
        n_rec = len(llaves(cur, "mod.fct_rec_recepcion", "rec_id", False))
        cambiar("UPDATE {e}.recepciones SET estado = 'Recibida', recibida_en = ?, entrada_erp = 'avisada' WHERE rec_id = 'REC-T-001'", hace(0, "09:30:00"))
        cambiar("UPDATE {e}.recepciones SET estado = 'Recibida', entrada_erp = 'ligada' WHERE rec_id = 'REC-T-004'")
        cambiar("UPDATE {e}.diferencias SET estado = 'Ajustada' WHERE dif_id = 'D-1'")
        cambiar("DELETE FROM {e}.lineas WHERE rec_id = 'REC-T-002'")
        cambiar("DELETE FROM {e}.recepciones WHERE rec_id = 'REC-T-002'")
        with lector_prueba(cur) as lec:
            r3 = CR.cargar(cur, lec, ESQ, AHORA + dt.timedelta(minutes=60))
        lote3 = cur.execute("SELECT extraccion_id FROM ctl.extraccion WHERE fuente = 'RECEPCION' AND tabla_origen = 'aud.recepciones' AND inicio_ts = ?",
                            AHORA + dt.timedelta(minutes=60)).fetchone()[0]
        x = cur.execute("SELECT estado, recibida_en, extraccion_id, actualizado_ts, cargado_ts FROM mod.fct_rec_recepcion WHERE rec_id = 'REC-T-001'").fetchone()
        debe(x[0] == "Recibida" and x[1] == dt.datetime(2026, 12, 15, 9, 30) and x[2] == lote3 and x[3] == AHORA + dt.timedelta(minutes=60) and x[4] == AHORA
             and len(llaves(cur, "mod.fct_rec_recepcion", "rec_id", False)) == n_rec,
             "la REC que paso a Recibida se actualizo en su lugar: misma fila, el lote nuevo, cargada a las 10:00 y cambiada a las 11:00")
        debe(cur.execute("SELECT estado FROM mod.fct_rec_recepcion WHERE rec_id = 'REC-T-004'").fetchone()[0] == "Recibida"
             and cur.execute("SELECT estado FROM mod.fct_rec_diferencia WHERE dif_id = 'D-1'").fetchone()[0] == "Ajustada",
             "lo de hace 70 y 100 dias que el cierre tenia abierto y se cerro en el servicio se ve cerrado (se relee aunque este fuera de la ventana)")
        b = cur.execute("SELECT borrado_en_origen_ts FROM mod.fct_rec_recepcion WHERE rec_id = 'REC-T-002'").fetchone()[0]
        bl = cur.execute("SELECT borrado_en_origen_ts FROM mod.fct_rec_linea WHERE linea_id = 'L-3'").fetchone()[0]
        debe(b == AHORA + dt.timedelta(minutes=60) and bl == b and r3["recepciones"]["borradas"] == 1,
             "la REC que desaparecio del origen y su linea quedan marcadas como borradas (no se borran)")
        otras = cur.execute("SELECT COUNT(*) FROM mod.fct_rec_recepcion WHERE extraccion_id = ? AND rec_id NOT IN ('REC-T-001', 'REC-T-002', 'REC-T-004')", lote3).fetchone()[0]
        debe(otras == 0, "las demas REC no se tocaron")
        meter("recepciones", [{"rec_id": "REC-T-002", "almacen": "101", "estado": "Recibida", "creada_en": hace(5), "entrada_erp": "ligada", "entrada_erp_fecha": fecha_txt(4)}])
        with lector_prueba(cur) as lec:
            CR.cargar(cur, lec, ESQ, AHORA + dt.timedelta(minutes=90))
        debe(cur.execute("SELECT borrado_en_origen_ts FROM mod.fct_rec_recepcion WHERE rec_id = 'REC-T-002'").fetchone()[0] is None, "si vuelve, se desmarca")

        print("\n-- 4. La R00 de recepcion --")
        # 13/11/2026: la recepcion del servicio en pausa (recepcion.reglas_activas = 0): la R00 no pide /salud ni juzga la
        # carga, y lo dice; los feriados se siguen mirando. El resto de esta parte prueba la R00 con la recepcion prendida.
        def poner_activas(valor, segundos):
            cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'recepcion.reglas_activas' AND vigente_hasta IS NULL")
            cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                           VALUES ('recepcion.reglas_activas', DATEADD(second, ?, SYSDATETIME()), ?, 'numero', 'banco')""", segundos, valor)
        poner_activas("0", 1)
        pedidas = []
        r0 = S.revisar_recepcion(cur, AHORA + dt.timedelta(minutes=125), lambda: pedidas.append(1) or {"ok": False, "alertas": ["no se mira"]})
        rec0 = [x for x in r0 if x["fuente"] == "RECEPCION"]
        debe(not pedidas and len(rec0) == 1 and rec0[0]["nivel"] == "ok" and "en pausa" in rec0[0]["detalle"],
             "en pausa: la R00 no le pide /salud al servicio ni juzga su carga, y lo dice (%s)" % (rec0[0]["detalle"][:60] if rec0 else "nada"))
        debe(len([x for x in r0 if x["fuente"] == "FERIADOS"]) == 2, "en pausa, los feriados se siguen mirando")
        import cargar as CG
        import contextlib
        import io
        salida_pausa = io.StringIO()
        with contextlib.redirect_stdout(salida_pausa):
            CG.cargar_recepcion_servicio(cur)
        debe("en pausa" in salida_pausa.getvalue(), "en pausa, la carga del día no lee la base Recepción y lo dice")
        poner_activas("1", 2)
        debe(not S.pausada(cur), "y con recepcion.reglas_activas = 1 vuelve a mirar todo")
        debe(S.juzgar_servicio(ConnectionRefusedError("[WinError 10061] conexion rehusada"))[0] == "avisa"
             and "no responde" in S.juzgar_servicio(OSError("timed out"))[1], "/api/v1/salud no responde: avisa")
        n, d = S.juzgar_servicio({"ok": False, "alertas": ["Telegram sin señal desde hace 12 min", "2 avisos fallidos en 24 h"]})
        debe(n == "avisa" and "Telegram sin señal" in d and "fallidos" in d, "trae alertas: avisa y las dice")
        debe(S.juzgar_servicio({"ok": True, "alertas": []})[0] == "ok", "sin alertas: bien")
        nombres = ["aud." + v.nombre for v in CR.VISTAS]
        debe(S.juzgar_vistas({}, nombres, AHORA, 45)[0][0] == "avisa", "si nunca se cargo, avisa")
        viejo = {n_: ("ok", AHORA - dt.timedelta(minutes=50), "") for n_ in nombres}
        debe("no se carga desde las 09:10" in S.juzgar_vistas(viejo, nombres, AHORA, 45)[0][1], "si la ultima carga tiene mas de 45 minutos, avisa")
        debe(S.juzgar_feriados("x", [dt.date(2026, 1, 1), dt.date(2026, 12, 25)], dt.date(2026, 11, 10), 60)[1].endswith("falta cargar los de 2027"),
             "feriados que terminan el 31/12/2026, mirados el 10/11: avisa que faltan los de 2027")
        debe(S.juzgar_feriados("x", [dt.date(2027, 1, 1)], dt.date(2026, 11, 10), 60)[0] == "ok"
             and S.juzgar_feriados("x", [dt.date(2026, 1, 1)], dt.date(2026, 10, 31), 60)[0] == "ok",
             "con los de 2027 cargados, bien; y el 31/10 los de 2026 todavia alcanzan (60 dias)")
        debe(S.juzgar_feriados("x", [], dt.date(2026, 11, 10), 60)[0] == "avisa"
             and "llega hasta el 31/12/2026" in S.juzgar_feriados("x", [dt.date(2027, 1, 1)], dt.date(2026, 11, 10), 60, dt.date(2026, 12, 31))[1],
             "sin feriados, o con un calendario que no llega a los 60 dias: avisa")

        # Una vista que no se pudo leer: la carga lo anota en su lote, levanta el error y la R00 lo dice.
        class Cae:
            def __init__(self, lec):
                self.lec = lec

            def leer(self, sql, params=None):
                if "FROM %s.turnos" % ESQ in sql:
                    raise RuntimeError("se cayo la conexion (simulado)")
                return self.lec.leer(sql, params)
        try:
            with lector_prueba(cur) as lec:
                CR.cargar(cur, Cae(lec), ESQ, AHORA + dt.timedelta(minutes=120))
            debe(False, "la carga deberia decir que una vista fallo")
        except RuntimeError as e:
            debe("aud.turnos" in str(e), "si una vista no se puede leer, la carga sigue con las demas y al final lo dice (%s)" % e)
        carpeta = Path(tempfile.mkdtemp(prefix="crec_"))
        (carpeta / "almacenes.json").write_text(json.dumps({"feriados": ["2026-12-25", "2027-01-01"]}), encoding="utf-8")
        cur.execute("UPDATE ctl.calendario_operativo SET es_feriado = 1 WHERE fecha IN ('2026-12-25', '2027-01-01')")
        with L.LectorRecepcion(anotar=CR._anotador(cur)) as lec:
            try:
                lec.leer("DELETE FROM aud.salud")
            except L.EscrituraNegada:
                pass
        r = S.revisar_recepcion(cur, AHORA + dt.timedelta(minutes=125), lambda: {"ok": False, "alertas": ["el SIC falló en la última lectura"]}, carpeta)
        txt = {x["detalle"]: x["nivel"] for x in r}
        debe(any("no se pudo leer aud.turnos" in k and v == "avisa" for k, v in txt.items()), "la R00 dice que aud.turnos no se pudo leer")
        debe(any("el SIC falló" in k and v == "avisa" for k, v in txt.items()), "y la alerta del servicio")
        # la sentencia negada se anota con la hora real (no con el reloj del banco): se mira con la hora real
        ahora_real = {x["detalle"]: x["nivel"] for x in S.revisar_recepcion(cur, dt.datetime.now().replace(microsecond=0), lambda: {"ok": True, "alertas": []}, carpeta)}
        debe(any("negó 1 sentencia" in k and v == "avisa" for k, v in ahora_real.items()), "y la sentencia que el seguro nego en las ultimas 24 h")
        fer = [x for x in r if x["fuente"] == "FERIADOS"]
        debe(len(fer) == 2 and all(x["nivel"] == "ok" for x in fer), "con los feriados de 2027 en los dos calendarios: bien (%s)" % " · ".join(x["detalle"] for x in fer))
        (carpeta / "almacenes.json").write_text(json.dumps({"feriados": ["2026-12-25"]}), encoding="utf-8")
        # «Sin los de 2027» son TODOS los de 2027: desde el 19/11 el calendario real trae los doce, y quitar solo el 1 de enero
        # lo dejaba llegando a 2027 (el banco falló el 24/11 sin que nada del cierre cambiara). Se deshace con el rollback.
        cur.execute("UPDATE ctl.calendario_operativo SET es_feriado = 0 WHERE fecha >= '2027-01-01'")
        fer = [x for x in S.revisar_recepcion(cur, dt.datetime(2026, 11, 10, 10, 0), lambda: {"ok": True, "alertas": []}, carpeta) if x["fuente"] == "FERIADOS"]
        debe(all(x["nivel"] == "avisa" and "2027" in x["detalle"] for x in fer), "sin los de 2027, avisan los dos: recepción y el calendario del cierre")
        todo = S.revisar(cur, AHORA + dt.timedelta(minutes=125), lambda: {"ok": True, "alertas": []})
        debe({"RECEPCION", "FERIADOS"} <= {x["fuente"] for x in todo} and S.peor([x for x in todo if x["fuente"] in ("RECEPCION", "FERIADOS")]) == "avisa",
             "salud.revisar ya incluye la recepcion y los feriados, y nunca bloquea por ellos")
    finally:
        con.rollback()

print("\n=== CARGA DE RECEPCION: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
