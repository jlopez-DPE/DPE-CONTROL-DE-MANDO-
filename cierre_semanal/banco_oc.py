# -*- coding: utf-8 -*-
"""
banco_oc.py - Las OC del SIC y el plazo de cada proveedor (etapa 6, F1).

  1. Las consultas al SIC cumplen sus restricciones (un SELECT, sin CTE ni
     comentarios, fechas 'YYYYMMDD', subconsultas en el FROM, NOLOCK), y
     revisar_sql caza las que no.
  2. Paridad con citas.parametros_desde del servicio: para los mismos datos, el
     mismo plazo por proveedor (n, P25, mediana, P75, P90 y con_plazo). Tres
     proveedores a mano: uno con historial, uno sin la muestra minima y uno con
     OC de mas de 180 dias; 300 OC al azar; y el SIC real de hoy (DPE).
  3. El plazo de vigilancia: el P90 con la muestra minima; 15 dias sin ella.
  4. Contra la base, en una transaccion que se deshace al final: cargar() con un
     SIC de mentira. mod.fct_oc con lo pendiente y la primera entrada,
     mod.der_oc_plazo, pendientes_vigiladas (la de mas de 180 dias queda
     fuera), dos cargas que no cambian nada y la OC que deja de estar pendiente.
  5. La regla del 10/11: atrasada la OC sin ninguna entrada en el SIC que paso
     su plazo; la de entrega parcial va a «N OC con saldo pendiente», sin lista;
     fuera las de mas de 180 dias, las de importacion (Optimar o el 102, tambien
     fuera del P90) y las de un almacen fuera del alcance (el 204).

    python banco_oc.py
"""
import datetime as dt
import importlib.util
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import cargar_oc as O     # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


# citas.py del servicio, cargado por su ruta (la carpeta del servicio tiene modulos con los mismos nombres que el cierre).
_spec = importlib.util.spec_from_file_location("citas_servicio", str(RAIZ / "turnos" / "citas.py"))
CITAS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CITAS)

HOY = dt.date(2026, 11, 10)
AHORA = dt.datetime(2026, 11, 10, 9, 30)
CAMPOS = ("n", "mediana", "P25", "P75", "P90", "con_plazo")


def dia(n):
    return HOY - dt.timedelta(days=n)


def comparar(oc, ent, hoy):
    """[(proveedor, lo del cierre, lo de citas)] de los que no coinciden; y cuantos se compararon."""
    del_cierre = O.plazos(oc, ent, hoy)
    de_citas = {n: p["plazo"] for n, p in CITAS.parametros_desde(oc, ent, hoy)["por_proveedor"].items() if p.get("plazo")}
    malos = []
    for nombre in sorted(set(del_cierre) | set(de_citas)):
        a, b = del_cierre.get(nombre), de_citas.get(nombre)
        if not a or not b or any(a[k] != b[k] for k in CAMPOS):
            malos.append((nombre, a, b))
    return malos, len(set(del_cierre) | set(de_citas)), del_cierre


print("\n-- 1. Las consultas al SIC --")
for nombre, sql in (("pendientes", O.sql_pendientes("dbSICdPlasticosEdison2020")), ("historial", O.sql_historial("dbSICdPlasticosEdison2020", "20251104")),
                    ("entradas", O.sql_entradas("dbSICOptimar", "20251104"))):
    debe(O.revisar_sql(sql) == [] and "WITH (NOLOCK)" in sql and "--" not in sql, "la de %s cumple: SELECT, sin CTE ni comentarios, fechas YYYYMMDD, NOLOCK" % nombre)
debe("FROM (SELECT" in O.sql_pendientes("x"), "lo pendiente se calcula con subconsultas en el FROM")
debe(O.revisar_sql("WITH x AS (SELECT 1 AS a) SELECT a FROM x") != [], "una CTE se rechaza antes de mandarla")
debe(O.revisar_sql("SELECT 1 -- nada") != [] and O.revisar_sql("SELECT * FROM t WHERE f >= '2026-01-01'") != [],
     "un comentario y una fecha con guiones tambien")
try:
    O.consultar_medido("SELECT 1 FROM t WHERE f >= '2026-01-01'", "dbSICdPlasticosEdison2020")
    debe(False, "consultar_medido deberia negarse")
except ValueError:
    debe(True, "consultar_medido se niega sin llegar al SIC")

print("\n-- 2. Paridad con citas.parametros_desde --")
A, Bn, Cn = "PLASTICOS DEL NORTE SRL", "IMPORTADORA SUR", "EMPAQUES VIEJOS SA"
oc, ent = [], []


def una(oid, nombre, pid, edad, espera=None, estado="Abierta", entradas_extra=(), entrada_estado="Completa"):
    oc.append({"OrdenID": oid, "Fecha": dt.datetime.combine(dia(edad), dt.time(9)), "ProveedorID": pid, "Nombre": nombre, "SucursalID": 101, "Estado": estado})
    if espera is not None:
        ent.append({"RecepcionID": oid * 10, "Fecha": dt.datetime.combine(dia(edad - espera), dt.time(10)), "MODIFICADO": None, "OrdenID": oid,
                    "ProveedorID": pid, "Nombre": nombre, "SucursalID": 101, "Estado": entrada_estado})
    for k, e in enumerate(entradas_extra, 1):
        ent.append({"RecepcionID": oid * 10 + k, "Fecha": dt.datetime.combine(dia(edad - e), dt.time(11)), "MODIFICADO": None, "OrdenID": oid,
                    "ProveedorID": pid, "Nombre": nombre, "SucursalID": 101, "Estado": "Completa"})


# A: con historial (8 OC con entrada) y lo que no cuenta: cancelada, entrada antes de la OC, entrada en transito, dos entradas.
for i, espera in enumerate((1, 2, 3, 3, 4, 5, 7, 12)):
    una(1000 + i, A, 101, 40 + 9 * i, espera)
una(1100, A, 101, 30, 2, estado="Cancelada")
una(1101, A, 101, 25, -3)
una(1102, A, 101, 22, 4, entrada_estado="Transito")
una(1103, A, 101, 60, 9, entradas_extra=(20,))
# B: sin la muestra minima (3 OC con entrada).
for i, espera in enumerate((10, 20, 30)):
    una(2000 + i, Bn, 102, 100 + 20 * i, espera)
# C: con historial, una de hace 400 dias (fuera del anio) y una pendiente de hace 200 dias.
for i, espera in enumerate((2, 2, 3, 6, 6, 8)):
    una(3000 + i, Cn, 103, 50 + 15 * i, espera)
una(3100, Cn, 103, 400, 1)
una(3101, Cn, 103, 200)
# Optimar no cuenta.
una(4000, "OPTIMAR SRL", 104, 30, 2)

malos, n, del_cierre = comparar(oc, ent, HOY)
debe(not malos and n == 3, "tres proveedores a mano: el mismo n, P25, mediana, P75, P90 y con_plazo que citas (%s)"
     % "; ".join("%s P90 %s n %s" % (k[:12], v["P90"], v["n"]) for k, v in sorted(del_cierre.items())))
debe(del_cierre[A]["n"] == 9 and del_cierre[A]["P90"] == 9.6, "A: 9 OC con entrada (fuera la cancelada, la de entrada anterior y la de transito; la de dos entradas cuenta la primera), P90 = 9.6")
debe(del_cierre[Bn]["n"] == 3 and del_cierre[Cn]["n"] == 6, "B tiene 3 y C 6 (la de hace 400 dias queda fuera del anio, en los dos)")
debe("OPTIMAR SRL" not in del_cierre, "Optimar queda fuera, como en citas")
if malos:
    for m in malos:
        print("      ", m)

azar = random.Random(20261110)
oc2, ent2 = [], []
for i in range(300):
    nombre = "PROVEEDOR %02d" % azar.randrange(15) + ("  " if azar.random() < 0.1 else "")
    edad = azar.randrange(0, 420)
    oc2.append({"OrdenID": 50000 + i, "Fecha": dia(edad).isoformat(), "ProveedorID": 500 + azar.randrange(15), "Nombre": nombre, "SucursalID": 101,
                "Estado": "Cancelada" if azar.random() < 0.05 else "Abierta"})
    for k in range(azar.choice((0, 1, 1, 1, 2))):
        espera = azar.randrange(-3, 40)
        ent2.append({"RecepcionID": 900000 + i * 3 + k, "Fecha": dia(edad - espera).isoformat(), "MODIFICADO": None, "OrdenID": (50000 + i) if k == 0 else str(50000 + i),
                     "ProveedorID": 0, "Nombre": nombre, "SucursalID": 101, "Estado": "Completa" if azar.random() < 0.9 else "Transito"})
malos, n, _ = comparar(oc2, ent2, HOY)
debe(not malos and n >= 12, "300 OC al azar (15 proveedores, nombres con espacios de mas, OrdenID como numero o texto): %d proveedores, todos iguales" % n)

# Con la empresa en la llave: una OC de OPT con el mismo numero que una de DPE no le cambia la primera entrada.
dpe_oc = [dict(f, empresa="DPE") for f in oc]
dpe_ent = [dict(f, empresa="DPE") for f in ent]
opt_ent = [{"RecepcionID": 1, "Fecha": dia(45).isoformat(), "OrdenID": 1000, "Estado": "Completa", "empresa": "OPT", "Nombre": "OTRO", "ProveedorID": 9}]
debe(O.plazos(dpe_oc, dpe_ent + opt_ent, HOY)[A] == O.plazos(oc, ent, HOY)[A],
     "la OC 1000 de OPT no se mezcla con la 1000 de DPE (la llave lleva la empresa)")

try:
    hoy_real = dt.date.today()
    desde = (hoy_real - dt.timedelta(weeks=54)).strftime("%Y%m%d")
    oc_r, s1 = O.consultar_medido(O.sql_historial("dbSICdPlasticosEdison2020", desde), "dbSICdPlasticosEdison2020")
    en_r, s2 = O.consultar_medido(O.sql_entradas("dbSICdPlasticosEdison2020", desde), "dbSICdPlasticosEdison2020")
    malos, n, _ = comparar(oc_r, en_r, hoy_real)
    debe(not malos and n > 0, "el SIC real de hoy (DPE: %d OC, %d entradas, leidas en %.1f s): %d proveedores, el mismo plazo que citas" % (len(oc_r), len(en_r), s1 + s2, n))
except Exception as e:      # noqa: BLE001
    print("  --  sin el SIC (%s): la paridad con datos reales no se mide (no cuenta como falla)" % str(e)[:100])

print("\n-- 3. El plazo de vigilancia --")
debe(O.plazo_de_vigilancia(del_cierre[A]) == (9.6, True), "A tiene la muestra minima: su P90 (9.6 dias)")
debe(O.plazo_de_vigilancia(del_cierre[Bn]) == (15.0, False), "B no la tiene (3 de 5): 15 dias")
debe(O.plazo_de_vigilancia(None) == (15.0, False), "sin historial: 15 dias")
debe(O.plazo_de_vigilancia(del_cierre[A], {"muestra_minima": 10}) == (15.0, False), "con la muestra minima en 10, A tampoco la tiene")

print("\n-- 4. Contra la base (en una transaccion que se deshace) --")
def pend(oid, edad, nombre, pid, suc, pedido, pendiente, recibido):
    return {"OrdenID": oid, "Fecha": dt.datetime.combine(dia(edad), dt.time(8)), "ProveedorID": pid, "Nombre": nombre, "SucursalID": suc, "Estado": "Abierta",
            "Lineas": 2, "LineasPendientes": 1, "Pedido": pedido, "Pendiente": pendiente, "Recibido": recibido}


IMP = "IMPORTADORA CHINA LTD"
PEND = {"DPE": [pend(1200, 20, A, 101, 101, 900, 900, 0),          # A sin ninguna entrada y con 20 dias: pasa su P90 (9.6) -> atrasada
                pend(1201, 30, A, 101, 101, 900, 400, 500),        # A con 500 recibidos de 900: entrega parcial -> saldo pendiente
                pend(2100, 10, Bn, 102, 101, 50, 50, 0),           # B sin entrada, 10 dias de 15 -> en plazo
                pend(2101, 16, Bn, 102, 202, 80, 80, 0),           # B sin entrada, 16 dias de 15 -> atrasada
                pend(2102, 40, Bn, 102, 102, 60, 60, 0),           # del almacen 102 -> importacion
                pend(2103, 40, Bn, 102, 204, 60, 60, 0),           # del 204, fuera del alcance del cierre
                pend(3101, 200, Cn, 103, 101, 10, 10, 0)],         # de hace 200 dias -> fuera
        "OPT": [pend(1200, 60, IMP, 7, 102, 5, 5, 0)]}            # de Optimar -> importacion (y su numero se repite con el de DPE)
# El historial de OPT: un proveedor de importacion con 6 OC y su entrada. Con la empresa en la llave no se mezcla con DPE, y no entra en el P90.
HIST = {"DPE": (oc, ent), "OPT": ([{"OrdenID": 900 + i, "Fecha": dia(60 + 10 * i).isoformat(), "ProveedorID": 7, "Nombre": IMP, "SucursalID": 102, "Estado": "Completa"}
                                   for i in range(6)],
                                  [{"RecepcionID": 9000 + i, "Fecha": dia(60 + 10 * i - 30).isoformat(), "OrdenID": 900 + i, "ProveedorID": 7, "Nombre": IMP,
                                    "SucursalID": 102, "Estado": "Completa"} for i in range(6)])}
llamadas = []


def sic_falso(sql, base_erp):
    emp = "OPT" if "Optimar" in base_erp else "DPE"
    llamadas.append((emp, sql[:40]))
    if "LineasPendientes" in sql:
        return list(PEND[emp]), 0.01
    if "TsupRecepcionMercancias rm" in sql:
        return list(HIST[emp][1]), 0.01
    return list(HIST[emp][0]), 0.01


def foto(cur):
    oc_ = [tuple(r) for r in cur.execute("SELECT * FROM mod.fct_oc ORDER BY empresa, orden_id").fetchall()]
    pl = [tuple(r) for r in cur.execute("SELECT * FROM mod.der_oc_plazo ORDER BY proveedor_clave").fetchall()]
    return oc_, pl


with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    try:
        cur.execute("DELETE FROM mod.fct_oc")
        cur.execute("DELETE FROM mod.der_oc_plazo")
        r = O.reglas_de(cur)
        debe(r["dias_sin_historial"] == 15 and r["dias_fuera"] == 180 and r["muestra_minima"] == 5 and r["semanas"] == 52,
             "los parametros en ctl.parametro: oc.dias_sin_historial 15, oc.dias_fuera 180, oc.muestra_minima 5, oc.semanas 52")
        O.cargar(historial=True, consultar=sic_falso, ahora=AHORA, cur=cur)
        n_dpe = cur.execute("SELECT COUNT(*) FROM mod.fct_oc WHERE empresa = 'DPE'").fetchone()[0]
        pend_ = {(x[0].strip(), x[1]) for x in cur.execute("SELECT empresa, orden_id FROM mod.fct_oc WHERE pendiente = 1").fetchall()}
        debe(pend_ == {("DPE", str(f["OrdenID"])) for f in PEND["DPE"]} | {("OPT", "1200")},
             "fct_oc: las ocho pendientes, la 1200 de DPE y la de OPT separadas por empresa")
        debe(n_dpe == len({f["OrdenID"] for f in oc} | {f["OrdenID"] for f in PEND["DPE"]}), "fct_oc: el historial de DPE mas las pendientes que no estaban (%d)" % n_dpe)
        rec = cur.execute("SELECT unidades_recibidas FROM mod.fct_oc WHERE empresa = 'DPE' AND orden_id = '1201'").fetchone()[0]
        debe(float(rec) == 500, "fct_oc guarda lo recibido (unidades_recibidas): 500 de la 1201")
        pe = cur.execute("SELECT primera_entrada, lineas_pendientes, unidades_pendientes FROM mod.fct_oc WHERE empresa = 'DPE' AND orden_id = '1103'").fetchone()
        debe(pe[0] == dia(51), "la primera entrada de la OC con dos entradas es la primera (%s)" % pe[0])
        pl = {x[0]: x for x in cur.execute("SELECT proveedor_clave, p90, plazo_dias, con_historial, n FROM mod.der_oc_plazo").fetchall()}
        debe(float(pl[A][1]) == 9.6 and float(pl[A][2]) == 9.6 and pl[A][3] and pl[Bn][4] == 3 and float(pl[Bn][2]) == 15 and not pl[Bn][3],
             "der_oc_plazo: A con su P90 (9.6), B con 15 dias por no tener la muestra minima")
        debe(IMP not in pl, "el proveedor de importacion (6 OC de Optimar con entrada) no entra en el P90")

        print("\n-- 5. La regla del 10/11: atrasada, saldo pendiente y lo que queda fuera --")
        v = O.pendientes_vigiladas(cur, HOY)
        donde = {(x["empresa"], x["orden_id"]): k for k, lista in v.items() for x in lista}
        debe(donde[("DPE", "1200")] == "atrasada" and donde[("DPE", "2101")] == "atrasada" and len(v["atrasada"]) == 2,
             "atrasadas: la de A sin entrada con 20 dias (P90 9.6) y la de B sin entrada con 16 (15 sin historial)")
        debe(donde[("DPE", "1201")] == "saldo_pendiente" and O.renglon_saldo(len(v["saldo_pendiente"])) == "1 OC con saldo pendiente",
             "la de A con entrega parcial (500 de 900, 30 dias) no es atrasada: va en «1 OC con saldo pendiente», sin lista")
        debe(donde[("DPE", "2100")] == "en_plazo", "la de B sin entrada con 10 dias de 15: en plazo")
        debe(donde[("DPE", "3101")] == "fuera_edad", "la de hace 200 dias queda fuera (mas de 180)")
        debe(donde[("DPE", "2102")] == "importacion" and donde[("OPT", "1200")] == "importacion",
             "las de importacion quedan fuera en general: la del almacen 102 (en DPE) y la de Optimar")
        debe(donde[("DPE", "2103")] == "fuera_alcance", "la del 204 queda fuera: no es del alcance del cierre")
        debe(O.renglon_saldo(42) == "42 OC con saldo pendiente", "el renglon dice cuantas, sin lista")
        r_ = dict(O.POR_OMISION)
        base_oc = {"empresa": "DPE", "sucursal_id": 101, "edad_dias": 16, "plazo_dias": 15.0, "unidades_recibidas": 0.0}
        debe(O.situacion(base_oc, r_, {101}) == "atrasada" and O.situacion(dict(base_oc, edad_dias=15), r_, {101}) == "en_plazo"
             and O.situacion(dict(base_oc, unidades_recibidas=0.005), r_, {101}) == "atrasada"
             and O.situacion(dict(base_oc, edad_dias=181), r_, {101}) == "fuera_edad" and O.situacion(dict(base_oc, edad_dias=180), r_, {101}) == "atrasada",
             "los bordes: 15 dias de 15 no es atrasada (pasar es mas que); lo recibido de menos de 0.01 no cuenta; 180 dias todavia se vigila")
        lotes = cur.execute("""SELECT fuente, modo, estado, segundos FROM ctl.extraccion WHERE tabla_origen = 'TsupOrdenesCompras' AND inicio_ts = ?""",
                            AHORA).fetchall()
        debe(len(lotes) == 4 and all(x[2] == "ok" and x[3] is not None for x in lotes), "cuatro lotes (pendientes e historial, DPE y OPT), con su duracion")
        antes = foto(cur)
        llamadas.clear()
        O.cargar(historial=None, consultar=sic_falso, ahora=AHORA + dt.timedelta(minutes=30), cur=cur)
        debe(len(llamadas) == 2, "la segunda vuelta del dia solo lee las pendientes: el historial ya se hizo hoy")
        O.cargar(historial=True, consultar=sic_falso, ahora=AHORA + dt.timedelta(minutes=60), cur=cur)
        debe(foto(cur) == antes, "dos cargas mas con los mismos datos: ni una fila cambia en fct_oc ni en der_oc_plazo")
        PEND["DPE"] = [x for x in PEND["DPE"] if x["OrdenID"] != 1200]
        O.cargar(historial=False, consultar=sic_falso, ahora=AHORA + dt.timedelta(minutes=90), cur=cur)
        x = cur.execute("SELECT pendiente, unidades_pendientes FROM mod.fct_oc WHERE empresa = 'DPE' AND orden_id = '1200'").fetchone()
        debe(x[0] == 0 and float(x[1]) == 0, "la 1200 ya no vino como pendiente: deja de estarlo (y su pendiente queda en 0)")
    finally:
        con.rollback()

print("\n=== OC: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
