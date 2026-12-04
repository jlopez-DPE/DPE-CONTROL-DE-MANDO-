# -*- coding: utf-8 -*-
"""
banco_r28.py - R28, la factura anulada con movimiento en el kardex (anuladas.py; direccion, 02/12/2026).

  1. Las piezas puras: cuando es caso (las dos mitades), la que la reemplazo (producto por producto, en su ventana) y
     que la que la reemplazo no excusa una salida sin reversar.
  2. Las consultas al SIC: la llave entera en cada cruce (clase + sucursal + numero; la devolucion por FacturaID +
     SucursalIDfactura), solo SELECT, sin CTE ni comentarios de linea, fechas 'YYYYMMDD'.
  3. La carga, con un SIC de mentira: lo que guarda, y que una empresa que no contesta se queda con lo de antes.
  4. La regla contra la base, en una transaccion que se deshace: tipos, severidad, area, documento, sin heredados, la
     naturaleza (dinero.naturaleza y aud.vw_caso dicen lo mismo), sus textos en el Centro de mando, lo fuera del
     alcance, «Desaparecida» dentro de la ventana y no fuera de ella.
  5. Contra el SIC de verdad (solo lectura, directo a la base, freno de 20 s): las 3 devoluciones del 203 contra una
     factura anulada salen como DEVOLUCION SIN SALIDA y ninguna anulada sale con su salida sin reversar.
     Por la salida no va ningun documento, cliente ni producto: solo cuentas.

Entre vuelta y vuelta: si logs/ciclo.lock existe, no corre. Codigo 4: todo bien salvo que el SIC no contesto (5).

    python banco_r28.py [--sin-sic]
"""
import datetime as dt
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import anuladas as AN     # noqa: E402
import base as B          # noqa: E402
import dinero as D        # noqa: E402
import mando as M         # noqa: E402
import reglas as R        # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


if (AQUI / "logs" / "ciclo.lock").exists():
    print("hay una vuelta corriendo (logs/ciclo.lock): este banco se corre entre vuelta y vuelta")
    sys.exit(3)

HOY = dt.date(2026, 12, 2)

# ── 1 ─────────────────────────────────────────────────────────────────────────
print("\n-- 1. Cuándo es caso --")
debe(AN.juzgar({"salio": 2, "metio": 0, "con_otra": 0}) == (AN.SALIDA, -2.0), "salió con la anulada y nada volvió: salida sin reversar (-2)")
debe(AN.juzgar({"salio": 1, "metio": 1, "con_otra": 0}) == (None, 0.0), "salió y una devolución contra ella la reversó entera: no es caso (la de Optimar)")
debe(AN.juzgar({"salio": 3, "metio": 1, "con_otra": 0}) == (AN.SALIDA, -2.0), "salieron 3 y volvió 1: quedan 2 sin reversar")
debe(AN.juzgar({"salio": 2, "metio": 0, "con_otra": 5}) == (AN.SALIDA, -2.0),
     "la que la reemplazó NO excusa una salida sin reversar (sería la misma mercancía saliendo dos veces)")
debe(AN.juzgar({"salio": 0, "metio": 1, "con_otra": 0}) == (AN.DEVOLUCION, 1.0), "la devolución metió 1 y la anulada no sacó nada: devolución sin salida")
debe(AN.juzgar({"salio": 0, "metio": 1, "con_otra": 1}) == (None, 1.0), "…salvo que una factura que la reemplazó sacó ese producto: no es caso")
debe(AN.juzgar({"salio": 0, "metio": 1, "con_otra": 0.5}) == (AN.DEVOLUCION, 1.0), "una que sacó menos de lo devuelto no es la que la reemplazó")
debe(AN.juzgar({"salio": 0.5, "metio": 1, "con_otra": 0.5}) == (None, 0.5), "lo que falta cubrir es lo devuelto menos lo que salió con la anulada")
debe(AN.juzgar({"salio": 1, "metio": 1.00005, "con_otra": 0}) == (None, 0.0001) or AN.juzgar({"salio": 1, "metio": 1.00005, "con_otra": 0})[0] is None,
     "un residuo de diez milésimas no es caso")

an = [{"Suc": 203, "Fac": 11, "Fecha": dt.datetime(2025, 10, 29), "Cli": " 77 "},
      {"Suc": 203, "Fac": 12, "Fecha": dt.datetime(2025, 11, 17), "Cli": "78"},
      {"Suc": 102, "Fac": 5, "Fecha": dt.datetime(2026, 1, 5), "Cli": "9"},
      {"Suc": 203, "Fac": 13, "Fecha": dt.datetime(2025, 11, 3), "Cli": "79"}]
sal = [{"Suc": 102, "Fac": 5, "Art": "A1", "Alm": 102, "Cant": 1, "Costo": 10.0},
       {"Suc": 999, "Fac": 1, "Art": "A9", "Alm": 101, "Cant": 7, "Costo": 1.0}]          # no es de una anulada de la lista
dev = [{"SucFac": 203, "Fac": 11, "SucDev": 203, "Dev": 501, "FDev": dt.datetime(2025, 11, 1), "Art": "B1", "Alm": 203, "Cant": 1, "Costo": 50.0},
       {"SucFac": 203, "Fac": 11, "SucDev": 203, "Dev": 502, "FDev": dt.datetime(2025, 11, 3), "Art": "B1", "Alm": 203, "Cant": 0.5, "Costo": 50.0},
       {"SucFac": 102, "Fac": 5, "SucDev": 102, "Dev": 8, "FDev": dt.datetime(2026, 1, 5), "Art": "A1", "Alm": 102, "Cant": 1, "Costo": 10.0},
       {"SucFac": 203, "Fac": 13, "SucDev": 203, "Dev": 600, "FDev": dt.datetime(2025, 11, 4), "Art": None, "Alm": None, "Cant": None, "Costo": None}]
j = AN.juntar(an, sal, dev)
debe(set(j) == {(203, 11), (102, 5)}, "solo las anuladas con algo en el kárdex: la que tiene una devolución sin entrada no cuenta")
debe(j[(203, 11)]["productos"]["B1"]["metio"] == 1.5 and len(j[(203, 11)]["devoluciones"]) == 2,
     "dos devoluciones contra la misma anulada suman lo que metieron, producto por producto")
debe(j[(203, 11)]["cliente"] == "77", "el cliente, solo su número y sin espacios")
debe(AN.falta_cubrir(j[(203, 11)]["productos"]) == {"B1": 1.5} and AN.falta_cubrir(j[(102, 5)]["productos"]) == {},
     "lo que falta cubrir: lo devuelto que la salida de la anulada no cubre")
d1, d2 = AN.ventana_reemplazo(dt.date(2025, 10, 29), j[(203, 11)]["devoluciones"])
debe((d1, d2) == (dt.date(2025, 10, 28), dt.date(2025, 11, 5)),
     "la que la reemplazó se busca de un día antes de la anulada a un día después de la última devolución (hasta, sin incluir, el día siguiente)")
print("\n-- 1b. La que la reemplazó, devolución por devolución --")
FA = dt.date(2025, 10, 31)
D1, D2 = (203, 1, dt.date(2025, 11, 1)), (203, 2, dt.date(2025, 11, 2))
dos = {D1: {"B": 0.1}, D2: {"B": 0.1}}


def rep(fac, fecha, cant, art="B"):
    return {"Art": art, "Fac": fac, "Fecha": dt.datetime.combine(fecha, dt.time(10)), "Cant": cant}


c_ = AN.cubrir(FA, dos, {"B": 0.2}, [rep(70, dt.date(2025, 10, 31), 0.1), rep(71, dt.date(2025, 11, 2), 0.1)])
debe(c_["B"][0] == 0.2 and sorted(c_["B"][1]) == [70, 71],
     "dos devoluciones, cada una cubierta por su factura: lo devuelto queda cubierto (el cuarto «caso» del 02/12 era esto)")
debe(AN.cubrir(FA, dos, {"B": 0.2}, [rep(70, dt.date(2025, 10, 31), 0.1)])["B"][0] == 0.1,
     "la misma mercancía no cubre dos devoluciones: lo que una factura cubre se le descuenta")
debe(AN.cubrir(FA, dos, {"B": 0.2}, [rep(70, dt.date(2025, 10, 31), 0.2)])["B"][0] == 0.2,
     "una factura que sacó bastante para las dos, las cubre a las dos")
debe(AN.cubrir(FA, {D1: {"B": 0.1}}, {"B": 0.1}, [rep(72, dt.date(2025, 11, 3), 0.1)])["B"][0] == 0.0,
     "una factura de dos días después de la devolución ya no es la que la reemplazó")
debe(AN.cubrir(FA, {D1: {"B": 0.1}}, {"B": 0.1}, [rep(73, dt.date(2025, 11, 2), 0.1)])["B"][0] == 0.1,
     "…la de un día después, sí")
debe(AN.cubrir(FA, {D1: {"B": 0.1}}, {"B": 0.1}, [rep(74, dt.date(2025, 10, 29), 0.1)])["B"][0] == 0.0,
     "ni una de dos días antes de la anulada")
debe(AN.cubrir(FA, {D1: {"B": 0.1}}, {"B": 0.1}, [rep(75, dt.date(2025, 10, 31), 0.05), rep(76, dt.date(2025, 10, 31), 0.05)])["B"][0] == 0.0,
     "producto por producto, UNA factura cubre lo que devolvió una devolución: dos mitades no son la que la reemplazó")
debe(AN.cubrir(FA, {D1: {"B": 0.1, "C": 1}}, {"B": 0.1}, [rep(77, dt.date(2025, 10, 31), 0.1), rep(77, dt.date(2025, 10, 31), 5, "C")])
     == {"B": (0.1, [77])}, "solo se cubre lo que falta cubrir")

# ── 2 ─────────────────────────────────────────────────────────────────────────
print("\n-- 2. Las consultas al SIC: la llave entera --")
DESDE = dt.date(2025, 10, 28)
q_an, q_sal, q_dev = AN.sql_anuladas("dbX", DESDE), AN.sql_salidas("dbX", DESDE), AN.sql_devoluciones("dbX", DESDE)
q_rep = AN.sql_reemplazo("dbX", 203, 11, "77", dt.date(2025, 10, 28), dt.date(2025, 11, 5), {"B1": 1.5, "O'X": 1})
todas = (q_an, q_sal, q_dev, q_rep)
debe(all(q.lstrip().upper().startswith("SELECT") and "--" not in q and "/*" not in q for q in todas), "las cuatro son un SELECT, sin comentarios")
debe(all(" WITH (NOLOCK)" in q and "WITH " not in q.replace("WITH (NOLOCK)", "") for q in todas), "sin CTE (solo WITH (NOLOCK))")
debe("'20251028'" in q_an and "'20251105'" in q_rep and "2025-" not in "".join(todas), "las fechas van 'YYYYMMDD'")
debe("f.Estado = 'Anulada'" in q_an and "f.Estado = 'Anulada'" in q_sal and "f.Estado = 'Anulada'" in q_dev, "las anuladas, por su estado")
debe("m.Documento = a.Doc AND m.SucursalID = a.Suc" in q_sal and "d.ClaseMovimientoID = 6" in q_sal,
     "la salida de una factura: su número, de su sucursal y con la clase 6 (nunca por el número solo)")
debe("v.FacturaID AND f.SucursalID = v.SucursalIDfactura" in q_dev, "la devolución de una factura: por FacturaID + SucursalIDfactura")
debe("m.Documento = x.Doc AND m.SucursalID = x.SucDev" in q_dev and "d.ClaseMovimientoID = 7" in q_dev and "v.DevolucionID AS varchar" in q_dev,
     "la entrada de una devolución: el número de la devolución, de su sucursal y con la clase 7")
debe("f0.SucursalID = 203 AND f0.ClienteID = '77' AND f0.Estado = 'Completa'" in q_rep and "f0.FacturaID <> 11" in q_rep
     and "m.Documento = f.Doc AND m.SucursalID = f.SucursalID" in q_rep and "d.ClaseMovimientoID = 6" in q_rep,
     "la que la reemplazó: «Completa», del mismo cliente y sucursal, no la anulada, con su salida (clase 6) por su llave")
debe("'OX'" in q_rep and "O'X" not in q_rep, "una comilla en un código no rompe la consulta")
try:
    AN.consultar_sic("DELETE FROM dbX.dbo.TvenFacturas", "dbX")
    debe(False, "consultar_sic se niega a escribir")
except PermissionError:
    debe(True, "consultar_sic se niega a escribir")

# ── 3 y 4: contra la base, en una transaccion que se deshace ─────────────────
print("\n-- 3. La carga, con un SIC de mentira --")


class SicDeMentira:
    def __init__(self, falla=None):
        self.falla, self.vistas = falla, []

    def __call__(self, sql, base):
        self.vistas.append(sql)
        if self.falla and self.falla in base:
            raise AN.Corte("una consulta no termino en 20 s")
        if base == "dbSICOptimar":
            return [], 0.01
        if "f.Estado = 'Anulada'" in sql and sql.startswith("SELECT f.SucursalID AS Suc"):
            return an[:2] + an[3:], 0.01
        if "ClaseMovimientoID = 6" in sql and "AS Fac2" not in sql and "f0." not in sql:
            return [], 0.01
        if "TvenDevoluciones" in sql:
            return [x for x in dev if x["SucFac"] == 203], 0.01
        if "f0.ClienteID = '77'" in sql:
            # sacó 1: cubre la primera devolución (1) y no le queda para la segunda (0.5)
            return [{"Art": "B1", "Fac": 90, "Fecha": dt.datetime(2025, 10, 30, 9), "Cant": 1.0}], 0.01
        return [], 0.01


with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    try:
        cur.execute("DELETE FROM mod.der_factura_anulada")
        sic = SicDeMentira()
        r = AN.cargar(cur, consultar=sic, hoy=HOY)
        filas = cur.execute("""SELECT empresa, sucursal_id, factura_id, articulo_id, salio, metio, con_otra, otra_factura, devoluciones,
                                      ultima_devolucion, cliente_id, costo FROM mod.der_factura_anulada ORDER BY 1, 2, 3, 4""").fetchall()
        debe(len(filas) == 1 and filas[0][0].strip() == "DPE" and (filas[0][1], filas[0][2], filas[0][3]) == (203, 11, "B1"),
             "guarda un renglón por anulada y producto con algo en el kárdex")
        f = filas[0] if filas else [None] * 12
        debe(filas and float(f[5]) == 1.5 and float(f[6]) == 1.0 and f[7] == "203-90" and f[8] == "203-501, 203-502"
             and f[9] == dt.date(2025, 11, 3) and f[10] == "77" and float(f[11]) == 50.0,
             "con lo que metieron sus devoluciones, la mayor salida de la que la reemplazó, sus devoluciones, el cliente (número) y el costo")
        debe(sum(1 for q in sic.vistas if "f0.ClienteID" in q) == 1, "la que la reemplazó se busca solo donde hace falta (1 de 2 anuladas)")
        debe(r["DPE"]["anuladas"] == 3 and r["DPE"]["con_algo"] == 1 and "error" not in r["OPT"], "el resumen cuenta anuladas y las que tienen algo")
        n_ext = cur.execute("SELECT COUNT(*) FROM ctl.extraccion WHERE tabla_origen = ? AND estado = 'ok' AND inicio_ts >= ?",
                            AN.TABLA_ORIGEN, dt.datetime.now() - dt.timedelta(minutes=5)).fetchone()[0]
        debe(n_ext >= 2, "cada empresa deja su renglón en ctl.extraccion")
        r2 = AN.cargar(cur, consultar=SicDeMentira(falla="Edison"), hoy=HOY)
        quedan = cur.execute("SELECT COUNT(*) FROM mod.der_factura_anulada WHERE empresa = 'DPE'").fetchone()[0]
        debe("error" in r2["DPE"] and quedan == 1, "si el SIC de una empresa no contesta, se queda con lo de su última lectura buena")

        print("\n-- 4. La regla contra la base --")
        cur.execute("DELETE FROM mod.der_factura_anulada")
        cur.execute("DELETE FROM aud.linea_base WHERE regla_id = 'R28'")
        cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE regla_id = 'R28' AND estado IN ('Abierta', 'Reabierta', 'En investigacion')")
        alcance = sorted(int(x[0]) for x in cur.execute("SELECT almacen_id FROM mod.dim_almacen WHERE en_alcance = 1").fetchall())
        fuera = max(alcance) + 1000
        ahora = dt.datetime.now().replace(microsecond=0)
        base_fila = {"empresa": "DPE", "fecha": dt.date(2025, 11, 17), "cliente_id": "78", "con_otra": 0, "otra_factura": None,
                     "devoluciones": None, "ultima_devolucion": None, "costo": 40.0, "cargado_ts": ahora}
        mias = [dict(base_fila, sucursal_id=203, factura_id=9000001, articulo_id="PRB-R28-A", almacen_id=203, salio=0, metio=1,
                     devoluciones="203-1", ultima_devolucion=dt.date(2025, 11, 19)),
                dict(base_fila, sucursal_id=203, factura_id=9000001, articulo_id="PRB-R28-B", almacen_id=203, salio=0, metio=2,
                     con_otra=2, otra_factura="203-5"),
                dict(base_fila, empresa="OPT", sucursal_id=102, factura_id=9000002, articulo_id="PRB-R28-C", almacen_id=102, salio=3, metio=1,
                     fecha=dt.date(2026, 1, 5)),
                dict(base_fila, sucursal_id=203, factura_id=9000003, articulo_id="PRB-R28-D", almacen_id=fuera, salio=0, metio=1),
                dict(base_fila, sucursal_id=203, factura_id=9000004, articulo_id="PRB-R28-E", almacen_id=203, salio=1, metio=1)]
        for x in mias:
            cur.execute("INSERT INTO mod.der_factura_anulada (%s) VALUES (%s)" % (", ".join(AN.COLUMNAS), ", ".join("?" * len(AN.COLUMNAS))),
                        *[x[c] for c in AN.COLUMNAS])
        R.EN_LINEA_BASE.clear()
        R._CACHE.clear()
        time.sleep(1.05)
        inicio = dt.datetime.now().replace(microsecond=0)
        eid = R.abrir_ejecucion(cur, tipo="verificacion", modo="marcha_blanca")
        c = AN.r28(cur, eid, inicio, hoy=HOY)
        print("  " + AN.renglon(c))
        hs = {R._txt(h[0]): h for h in cur.execute("""
            SELECT articulo_id, tipo, severidad_actual, area, documento_erp, es_heredado, diferencia, rd_impacto, estado, hallazgo_id, empresa, almacen_id
            FROM aud.hallazgo WHERE regla_id = 'R28' AND articulo_id LIKE 'PRB-R28-%'""").fetchall()}
        debe(set(hs) == {"PRB-R28-A", "PRB-R28-C"}, "dos casos: la devolución sin salida (A) y la salida sin reversar (C); B la cubrió la que la reemplazó, "
                                                    "D es de un almacén fuera del alcance, E salió y volvió")
        a_, c_ = hs.get("PRB-R28-A"), hs.get("PRB-R28-C")
        debe(a_ and R._txt(a_[1]) == AN.DEVOLUCION and R._txt(a_[2]) == "A" and float(a_[6]) == 1.0 and float(a_[7]) == 40.0,
             "la devolución sin salida: observación, +1, a RD$ 40 (el costo del movimiento)")
        debe(c_ and R._txt(c_[1]) == AN.SALIDA and R._txt(c_[2]) == "B" and float(c_[6]) == -2.0 and float(c_[7]) == 80.0 and R._txt(c_[10]) == "OPT",
             "la salida sin reversar: crítica, -2, RD$ 80, de su empresa")
        debe(all(h and R._txt(h[3]) == "Sistemas" and int(h[5]) == 0 for h in (a_, c_)), "área Sistemas y ninguno heredado aunque la regla no tenga línea base")
        debe(a_ and R._txt(a_[4]) == "203-9000001" and c_ and R._txt(c_[4]) == "102-9000002", "el documento del caso es la factura anulada: sucursal-número")
        debe(c["fuera_alcance"] == 1 and c[AN.SALIDA] == 1 and c[AN.DEVOLUCION] == 1 and c["nuevo"] == 2, "la cuenta de la corrida")
        debe(cur.execute("SELECT 1 FROM aud.linea_base WHERE regla_id = 'R28'").fetchone() is None, "la R28 no deja línea base")
        nat = {R._txt(x[0]): R._txt(x[1]) for x in cur.execute(
            "SELECT documento_erp, naturaleza FROM aud.vw_caso WHERE regla_id = 'R28' AND documento_erp IN ('203-9000001', '102-9000002')").fetchall()}
        debe(nat == {"203-9000001": "otro", "102-9000002": "perdida"}, "en aud.vw_caso: la salida sin reversar es pérdida; la devolución sin salida, no")
        debe(D.naturaleza({"regla": "R28", "tipo": AN.SALIDA, "diferencia": -2}) == D.PERDIDA
             and D.naturaleza({"regla": "R28", "tipo": AN.DEVOLUCION, "diferencia": 1}) == D.OTRO, "dinero.naturaleza dice lo mismo")
        debe(M.que_paso("R28", AN.SALIDA) == "Factura anulada con su salida en el kárdex"
             and M.que_paso("R28", AN.DEVOLUCION) == "Devolución contra una factura anulada que no salió",
             "sus dos textos en el Centro de mando")
        debe(M.referencia("R28", "203-9000001", None) == "Factura anulada 203-9000001", "y su documento: «Factura anulada 203-…»")
        debe(R._txt(cur.execute("SELECT area_responsable FROM aud.regla WHERE regla_id = 'R28'").fetchone()[0]) == "Sistemas",
             "aud.regla: la R28 es de Sistemas")

        # Segunda corrida: A se arregló (ya no está); C sigue; una anulada vieja (fuera de la ventana) tampoco está, y no desaparece.
        cur.execute("DELETE FROM mod.der_factura_anulada WHERE articulo_id = 'PRB-R28-A'")
        viejo = dt.date(2024, 6, 3)
        cur.execute("""INSERT INTO aud.hallazgo (huella, codigo_citable, regla_id, regla_version, semana_hecho, semana_detectada, severidad_actual, estado,
                       empresa, almacen_id, articulo_id, documento_erp, diferencia, detectado_ts, visto_ultima_vez_ts, area, es_heredado, tipo)
                       VALUES (?, 'HPRB-R28', 'R28', 1, ?, ?, 'B', 'Abierta', 'DPE', 203, 'PRB-R28-V', '203-9000009', -1, ?, ?, 'Sistemas', 0, ?)""",
                    "f" * 64, R._semana(viejo), R._semana(viejo), ahora - dt.timedelta(days=500), ahora - dt.timedelta(days=500), AN.SALIDA)
        time.sleep(1.05)
        inicio2 = dt.datetime.now().replace(microsecond=0)
        c2 = AN.r28(cur, R.abrir_ejecucion(cur, tipo="verificacion", modo="marcha_blanca"), inicio2, hoy=HOY)
        est = {R._txt(x[0]): R._txt(x[1]) for x in cur.execute(
            "SELECT articulo_id, estado FROM aud.hallazgo WHERE regla_id = 'R28' AND articulo_id LIKE 'PRB-R28-%'").fetchall()}
        debe(est.get("PRB-R28-A") == "Desaparecida" and est.get("PRB-R28-C") == "Abierta" and c2["sigue"] == 1,
             "lo que deja de cumplirse se cierra solo («Desaparecida»); lo que sigue, sigue")
        debe(est.get("PRB-R28-V") == "Abierta", "un caso de una factura que salió de la ventana de 400 días no desaparece por eso")
    finally:
        con.rollback()

# ── 5 ─────────────────────────────────────────────────────────────────────────
codigo_sic = 0
DESDE_CATALOGO = dt.date(2025, 10, 28)
if "--sin-sic" in sys.argv:
    print("\n-- 5. Contra el SIC de verdad: no se corre (--sin-sic) --")
else:
    print("\n-- 5. Contra el SIC de verdad (solo lectura, directo a la base, freno de %d s) --" % AN.FRENO_S)
    try:
        casos, anuladas_n = {}, {}
        lenta = 0.0
        for emp, base_erp in AN.EMPRESAS:
            # Los casos de abajo se catalogaron el 02/12/2026, con la ventana de 400 días desde el 28/10/2025. El 04/12 uno
            # (factura del 29/10/2025) salió de la ventana de la consulta y la prueba falló: el cierre lo sigue teniendo
            # abierto (eso lo prueba la parte 4), pero esta consulta ya no lo ve. Aquí se lee desde esa fecha fija.
            filas, medido = AN.leer_empresa(base_erp, min(dt.date.today() - dt.timedelta(days=AN.DIAS), DESDE_CATALOGO))
            lenta = max([lenta] + [s for _, s in medido.values()])
            anuladas_n[emp] = medido["anuladas"][0]
            for f in filas:
                tipo, dif = AN.juzgar(f)
                if tipo:
                    c = casos.setdefault((emp, f["sucursal_id"], f["factura_id"]), {"tipos": set(), "dif": 0.0, "devs": 0})
                    c["tipos"].add(tipo)
                    c["dif"] += dif
                    c["devs"] = len((f["devoluciones"] or "").split(",")) if f["devoluciones"] else 0
        print("  anuladas en %d días: DPE %d, OPT %d · casos: %d · la consulta más lenta, %.1f s"
              % (AN.DIAS, anuladas_n.get("DPE", 0), anuladas_n.get("OPT", 0), len(casos), lenta))
        del203 = [c for k, c in casos.items() if k[0] == "DPE" and k[1] == 203 and c["tipos"] == {AN.DEVOLUCION}]
        de_una = sorted(round(c["dif"], 4) for c in del203 if c["devs"] == 1)
        debe(de_una == [0.5, 1.0, 1.0], "las 3 devoluciones del 203 contra una factura anulada (1, 0.5 y 1 unidades) salen como devolución sin salida")
        debe(not any(AN.SALIDA in c["tipos"] for c in casos.values()),
             "ninguna anulada sale con su salida sin reversar: la de Optimar la reversó su devolución")
        otros = [c for c in casos.values() if c not in del203 or c["devs"] != 1]
        debe(all(c["tipos"] == {AN.DEVOLUCION} and c["devs"] > 1 for c in otros),
             "fuera de esas 3, solo anuladas con varias devoluciones que una sola factura no alcanza a cubrir (%d)" % len(otros))
    except AN.Corte as e:
        print("  CORTE: %s. Por el freno no se pide nada más." % e)
        codigo_sic = 4

print("\n=== R28: %s ===" % ("%d FALLAS" % fallas if fallas else ("todo pasa" + (" (salvo el SIC, que no contestó)" if codigo_sic else ""))))
sys.exit(1 if fallas else codigo_sic)
