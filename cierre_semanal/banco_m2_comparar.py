# -*- coding: utf-8 -*-
"""
banco_m2_comparar.py — El banco de m2_comparar.py (M2 bloque 4, 08/12/2026): la comparación con el conteo anterior.

    .venv\\Scripts\\python.exe banco_m2_comparar.py            las dos partes
    .venv\\Scripts\\python.exe banco_m2_comparar.py --sin-base  solo la parte 1
    .venv\\Scripts\\python.exe banco_m2_comparar.py --sin-sic   la parte 2 sin cotejar con el SIC

Dos partes:
  1. Sin base: la cuenta con conteos y kárdex inventados (las cinco conclusiones, el ajuste que aplica el conteo anterior,
     la factura anulada, el documento marcado más allá de los que se publican) y la caché (se reusa en el día, se rehace al
     día siguiente o si cambia el producto, el freno deja las que faltan para la vuelta siguiente).
  2. Contra la base del cierre, solo lectura: la copia de los conteos (stg.wms_hoja) es la misma que la de los archivos de
     la extracción; la comparación de los casos de conteo publicados hoy; y unos casos cotejados con el SIC directo (solo
     SELECT, freno de 15 s por caso), como la medición del 08/12. La caché va a una carpeta temporal.

No corre la parte 2 si el cierre está corriendo (logs/ciclo.lock) ni a menos de 3 minutos de su próxima vuelta.
Lo que imprime: OK/MAL y cuentas; ni nombres de productos ni de personas.
"""
import datetime as dt
import json
import re
import sys
import tempfile
import time
import warnings
from pathlib import Path

import m2_comparar as MC

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
warnings.filterwarnings("ignore")

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
fallas = 0


def bien(cond, msg):
    global fallas
    print(("OK    " if cond else "MAL   ") + msg)
    if not cond:
        fallas += 1


def cerca_de_la_vuelta(margen_s=180):
    """¿Hay una vuelta corriendo, o la próxima arranca en menos de `margen_s`? (como banco_m2_buzon.py)"""
    if (AQUI / "logs" / "ciclo.lock").exists():
        return True
    ahora = dt.datetime.now()
    try:
        v = json.loads((AQUI / "logs" / "vueltas.json").read_text(encoding="utf-8"))
        prox = dt.datetime.strptime(str(v["completa"]["inicio"])[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, KeyError, TypeError):
        return ahora.minute % 30 in range(9, 21)
    while prox <= ahora:
        prox += dt.timedelta(minutes=30)
    return (prox - ahora).total_seconds() < margen_s


# ── Parte 1: sin base ────────────────────────────────────────────────────────
print("1. La cuenta y la caché, sin base")

D = dt.datetime


def tarea(cid, estado, creado, lineas, padre="", edif="SEDE"):
    return {"id": cid, "estado": estado, "alm": "101", "edif": edif, "padre": padre, "creado": creado, "hijos": [],
            "lineas": [dict({"umb": "fardos", "dentro": True}, **l) for l in lineas]}


def linea(art, stock, dif, dentro=True):
    return {"art": art, "stock": stock, "contado": stock + dif, "dif": dif, "dentro": dentro}


def mov(clase, q, cuando, doc, anulada=False, alm=101):
    return {"emp": "DPE", "momento": cuando, "alm": alm, "clase": clase, "q": q, "doc": doc, "anulada": anulada}


ANT, ACT = D(2026, 9, 1, 10, 0), D(2026, 12, 1, 10, 0)
ESCENA = {}


def con_kardex(movs, k0, k1):
    """Pone el kárdex inventado: los movimientos del tramo y el saldo en cada conteo."""
    ESCENA.clear()
    ESCENA.update(movs=movs, saldo={ANT: k0, ACT: k1})


MC._deps = lambda cur, art: {art: 1.0}
MC.kardex_tramo = lambda cur, art, alm, desde, hasta, anul=frozenset(): [dict(m) for m in ESCENA["movs"] if desde < m["momento"] <= hasta]
MC.saldo_kardex = lambda cur, art, alm, hasta: ESCENA["saldo"].get(hasta, 0.0)


def armar(lineas_ant, lineas_act, extra=None):
    T = {"A": tarea("A", "Cerrado con Ajuste", ANT, lineas_ant), "B": tarea("B", "Cerrado con Ajuste", ACT, lineas_act)}
    for t in extra or []:
        T[t["id"]] = t
    for t in T.values():
        if t["padre"] in T:
            T[t["padre"]]["hijos"].append(t["id"])
    return T


def comp(T, art="X", conteo="B"):
    return MC.comparar(None, T, conteo, art, [101, 102], "SEDE")


# a) cuadra: 10 contados, se vendieron 5 en 2 facturas, hoy hay 5
T = armar([linea("X", 10, 0)], [linea("X", 8, -3)])
con_kardex([mov(6, -2, D(2026, 10, 1), "1001"), mov(6, -3, D(2026, 11, 1), "1002")], 10, 5)
c = comp(T)
bien(c["anterior"]["cantidad"] == 10 and c["entradas"] == 0 and c["salidas"] == 5 and c["deberia"] == 5 and c["dif_ventana"] == 0
     and MC.conclusion(c) == "cuadra", "a) el tramo cuadra: 10 − 5 = 5 y contaron 5")
bien(c["que_sale"] == "2 facturas" and c["docs"][0]["texto"] == "Ventas: 2 facturas" and c["docs"][0]["sub"] == "01-10 al 01-11"
     and c["actual"]["fecha"] == "2026-12-01" and c["anterior"]["fecha"] == "2026-09-01", "a) las ventas van en un renglón, con sus fechas")
bien(not re.search(r'"(costo|val|monto|rd|precio|nombre)"', json.dumps(c)), "a) sin montos ni nombres en lo que se publica")

# b) marca: una compra de 6 que no está y la diferencia es −6
con_kardex([mov(2, 6, D(2026, 10, 5), "777"), mov(6, -5, D(2026, 11, 1), "1002")], 10, 11)
c = comp(T)
bien(c["deberia"] == 11 and c["dif_ventana"] == -6 and MC.conclusion(c) == "marca" and c["docs"][c["marca"]]["texto"] == "Compra 777",
     "b) la compra de 6 mueve lo mismo que la diferencia: queda marcada")

# c) el SIC nunca recogió el conteo anterior: contaron 10 y el kárdex siguió en 14
con_kardex([mov(6, -1, D(2026, 11, 1), "1003")], 14, 13)
T = armar([linea("X", 14, -4)], [linea("X", 13, -8)])
c = comp(T)
bien(c["anterior"]["kardex"] == 14 and c["sin_reflejo"] == -4 and c["dif_ventana"] == -4 and c["hoy_vs_sic"] == -8
     and MC.conclusion(c) == "sin_reflejo", "c) el SIC no recogió el conteo anterior: esa parte (−4) no es del tramo")

# d) el ajuste que aplica el conteo anterior entró en el tramo: no se suma otra vez
con_kardex([mov(18, -4, D(2026, 9, 3), "555"), mov(6, -1, D(2026, 11, 1), "1003")], 14, 9)
T = armar([linea("X", 14, -4)], [linea("X", 9, 0)])
c = comp(T)
ajuste = next(d for d in c["docs"] if d["texto"].startswith("Ajuste"))
bien(c["salidas"] == 1 and c["deberia"] == 9 and c["sin_reflejo"] == 0 and MC.conclusion(c) == "cuadra"
     and "aplica el conteo anterior" in ajuste["sub"], "d) el ajuste del conteo anterior no suma: el punto de partida ya es lo contado")

# e) nada lo explica
con_kardex([], 10, 10)
T = armar([linea("X", 10, 0)], [linea("X", 10, -3)])
c = comp(T)
bien(c["dif_ventana"] == -3 and c["docs"] == [] and c["que_entra"] == "" and MC.conclusion(c) == "nada", "e) sin documentos que lo expliquen: «nada»")

# f) sin conteo anterior; g) un «Cerrado» que no cuadró no es base; h) lo de su misma cadena tampoco
T = armar([linea("Z", 5, 0)], [linea("X", 10, -3), linea("Y", 4, 1)])
bien(comp(T, "Y") == {"v": MC.VERSION, "umb": "fardos", "actual": {"fecha": "2026-12-01", "cantidad": 5}, "sin_anterior": True}
     and MC.conclusion(comp(T, "Y")) == "sin_anterior", "f) el producto sin conteo anterior validado lo dice así")
bien(comp(T, "X", "NO") is None and comp(T, "W") is None, "f) conteo o renglón que no está en la copia: nada")
otro = tarea("C", "Cerrado", D(2026, 10, 15), [linea("X", 9, -2, dentro=False)])
T = armar([linea("X", 10, 0)], [linea("X", 10, -3)], [otro])
con_kardex([], 10, 10)
bien(comp(T)["anterior"]["fecha"] == "2026-09-01", "g) un «Cerrado» que no cuadró ni se ajustó no es base: se toma el anterior")
padre = tarea("P", "Cerrado con Ajuste", D(2026, 11, 20), [linea("X", 10, -2)])
hijo = tarea("B", "Cerrado con Ajuste", ACT, [linea("X", 10, -3)], padre="P")
T = {"A": tarea("A", "Cerrado con Ajuste", ANT, [linea("X", 10, 0)]), "P": padre, "B": hijo}
ESCENA["saldo"][D(2026, 11, 20)] = 10
bien(MC.raiz(T, hijo)["id"] == "P" and comp(T)["anterior"]["fecha"] == "2026-09-01",
     "h) el conteo de su misma cadena (el original de un recuento) no es base: se toma el de antes")

# i) la factura anulada se cuenta como la tiene el SIC y se marca
T = armar([linea("X", 10, 0)], [linea("X", 8, -3)])
con_kardex([mov(6, -2, D(2026, 10, 1), "1001", anulada=True), mov(6, -3, D(2026, 11, 1), "1002")], 10, 5)
c = comp(T)
bien(c["salidas"] == 5 and c["docs"][0]["anulada"] is True and c["docs"][0]["sub"].endswith("· 1 anulada"),
     "i) la factura anulada cuenta como en el SIC y el renglón dice «1 anulada»")

# j) el documento marcado viaja aunque haya más de los que se publican
movs = [mov(10, -0.1, D(2026, 9, 2) + dt.timedelta(hours=i), "T%02d" % i) for i in range(15)] + [mov(2, 6, D(2026, 11, 1), "888")]
con_kardex(movs, 10, 14.5)
T = armar([linea("X", 10, 0)], [linea("X", 14.5, -6)])
c = comp(T)
bien(len(c["docs"]) == MC.DOCS and c["marca"] == MC.DOCS - 1 and c["docs"][c["marca"]]["texto"] == "Compra 888" and c["mas_docs"] == 16 - MC.DOCS,
     "j) con 16 documentos se publican %d y el marcado va entre ellos" % MC.DOCS)
bien(MC._describir([dict(m, grupo="traslado") for m in movs[:2]], -1) == "2 traslados" and MC.conclusion(None) == "",
     "j) «2 traslados» y sin comparación no hay conclusión")

# k) la caché
T = armar([linea("X", 10, 0)], [linea("X", 8, -3)])
con_kardex([mov(6, -5, D(2026, 11, 1), "1002")], 10, 5)
MC.edificios = lambda cur: ({"101": "SEDE"}, {"SEDE": [101, 102]})
MC.copia_conteos = lambda cur, de: T
MC.anuladas = lambda cur: set()


class Cur:
    def execute(self, *a):
        return self

    def fetchall(self):
        return []


casos = [{"id": "|H50-0001", "regla": "R12", "ref": "Conteo B"}, {"id": "|H50-0002", "regla": "R04", "ref": "Recepción 1"},
         {"id": "|H50-0003", "regla": "R12", "ref": "Conteo B"}, {"id": "|H50-0004", "regla": "R12", "ref": "Conteo NO"}]
ren = {"|H50-0001": {"conteos": {"B"}, "lineas": [("X", 101, -3.0)]}, "|H50-0002": {"conteos": set(), "lineas": [("X", 101, 1.0)]},
       "|H50-0003": {"conteos": {"B"}, "lineas": []}, "|H50-0004": {"conteos": {"NO"}, "lineas": [("X", 101, -3.0)]}}
with tempfile.TemporaryDirectory() as tmp:
    cache = Path(tmp) / "m2_comparacion.json"
    hoy = D(2026, 12, 8, 12, 0)
    out, res = MC.de_los_casos(Cur(), casos, ren, hoy, cache)
    bien(set(out) == {"|H50-0001"} and res["casos"] == 1 and res["nuevas"] == 2 and cache.exists(),
         "k) solo los casos de conteo con producto y conteo en la copia; se guarda la caché")
    MC.copia_conteos = lambda cur, de: (_ for _ in ()).throw(AssertionError("no debía volver a leer la copia"))
    out2, res2 = MC.de_los_casos(Cur(), casos, ren, hoy.replace(hour=12, minute=30), cache)
    bien(out2 == out and res2["nuevas"] == 0, "k) en el mismo día se reusa sin volver a leer nada")
    MC.copia_conteos = lambda cur, de: T
    _, res3 = MC.de_los_casos(Cur(), casos, ren, hoy + dt.timedelta(days=1), cache)
    bien(res3["nuevas"] == 2, "k) al día siguiente se rehace")
    ren2 = dict(ren, **{"|H50-0001": {"conteos": {"B"}, "lineas": [("Y", 101, -3.0)]}})
    T["B"]["lineas"].append(dict(linea("Y", 4, 1), umb="cajas"))
    out4, res4 = MC.de_los_casos(Cur(), casos, ren2, hoy + dt.timedelta(days=1), cache)
    bien(res4["nuevas"] == 1 and out4["|H50-0001"]["sin_anterior"] is True, "k) si cambia el producto del caso, se rehace")
    reloj = iter([0.0, 0.0, 100.0, 100.0, 100.0, 100.0])
    muchos = [dict(casos[0], id="|H50-01%02d" % i) for i in range(3)]
    ren3 = {x["id"]: ren["|H50-0001"] for x in muchos}
    out5, res5 = MC.de_los_casos(Cur(), muchos, ren3, hoy, Path(tmp) / "otra.json", freno_s=60, reloj=lambda: next(reloj))
    bien(len(out5) == 1 and res5["faltan"] == 2, "k) con el freno, las que faltan quedan para la vuelta siguiente")
    cache.write_text("no es json", encoding="utf-8")
    out6, res6 = MC.de_los_casos(Cur(), casos, ren, hoy, cache)
    bien(set(out6) == {"|H50-0001"} and res6["nuevas"] == 2, "k) una caché ilegible no tumba nada: se rehace")

if "--sin-base" in sys.argv:
    print("(sin la parte 2: --sin-base)")
    if fallas:
        print("FALLAS: %d" % fallas)
        sys.exit(1)
    print("TODO BIEN")
    sys.exit(0)

# ── Parte 2: contra la base, solo lectura ────────────────────────────────────
print("2. Contra la base del cierre (solo lectura)")
if cerca_de_la_vuelta():
    print("NO CORRE: el cierre está corriendo o su próxima vuelta arranca en menos de 3 minutos.")
    sys.exit(2)

import importlib                                   # noqa: E402
MC = importlib.reload(MC)                          # sin los arreglos de la parte 1
sys.path.insert(0, str(RAIZ / "planificacion" / "centro-de-mando" / "rediseno"))
import configuracion as CFG                        # noqa: E402
CFG.cargar_env(programa="el banco de la comparación")
import base as B                                   # noqa: E402
import mando as M                                  # noqa: E402
import m2_buzon as MB                              # noqa: E402

with B.conexion() as cn:
    cur = cn.cursor()
    de, alm = MC.edificios(cur)
    bien(alm.get(de.get("101")) == [101, 102] and de.get("101") == de.get("102"), "el 101 y el 102 son un solo edificio")
    T = MC.copia_conteos(cur, de)
    import armar_recepcion as A                   # noqa: E402
    w, copia = A.copia_wms()
    Ta = A.tareas_y_lineas(w)
    comunes = set(T) & set(Ta)
    mismos = sum(1 for k in comunes if T[k]["estado"] == Ta[k]["estado"] and T[k]["creado"] == Ta[k]["creado"] and T[k]["padre"] == Ta[k]["padre"]
                 and sorted((l["art"], round(l["contado"], 4), l["dentro"]) for l in T[k]["lineas"])
                 == sorted((l["art"], round(l["contado"], 4), l["dentro"]) for l in Ta[k]["lineas"]))
    bien(len(T) > 1000 and len(comunes) >= len(Ta) - 5 and mismos == len(comunes),
         "la copia de los conteos de la base es la de los archivos de la extracción: %d de %d conteos iguales" % (mismos, len(comunes)))

    datos = json.loads((M.carpetas()[0] / M.ARCHIVO).read_text(encoding="utf-8"))
    r12 = [c for c in datos.get("casos") or [] if c.get("regla") == "R12"]
    ren = MB.renglones_de_los_casos(cur)
    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp) / "m2_comparacion.json"
        t0 = time.time()
        out, res = MC.de_los_casos(cur, datos.get("casos") or [], ren, None, cache)
        t1 = time.time() - t0
        conc = {}
        for v in out.values():
            conc[MC.conclusion(v)] = conc.get(MC.conclusion(v), 0) + 1
        bien(len(r12) == 0 or (res["casos"] >= 0.85 * len(r12) and res["faltan"] == 0 and t1 < MC.FRENO_S),
             "los casos de conteo de hoy: %d de %d con su comparación en %.1f s (%s)" % (
                 res["casos"], len(r12), t1, ", ".join("%s %d" % kv for kv in sorted(conc.items()))))
        texto = json.dumps(out, ensure_ascii=False)
        bien(not re.search(r'"(costo|val|monto|rd|nombre)"', texto), "lo publicado no lleva montos ni nombres")
        t0 = time.time()
        out2, res2 = MC.de_los_casos(cur, datos.get("casos") or [], ren, None, cache)
        bien(out2 == out and res2["nuevas"] == 0 and time.time() - t0 < 2, "la segunda vuelta del día la reusa (%.2f s)" % (time.time() - t0))

    if "--sin-sic" in sys.argv or not out:
        print("(sin cotejar con el SIC)")
    else:
        S = A.sic()
        muestra = sorted(out)[:: max(1, len(out) // 6)][:6]
        iguales, cotejados, t_ini = 0, 0, time.time()
        for k in muestra:
            c = next(x for x in r12 if x["id"] == k)
            x = ren[k]
            art = max(x["lineas"], key=lambda l: abs(l[2] or 0))[0]
            cid = next((tok for tok in re.split(r"[\s,;]+", str(c.get("ref") or "")) if tok in Ta), "")
            if not cid:
                continue
            t = Ta[cid]
            t0 = time.time()
            s = A.comparar(S, Ta, {"conteo": cid, "art": art, "edificio": t["edif"], "raiz": A.raiz(Ta, t)["id"]})
            cotejados += 1
            b = out[k]
            if s is None:
                iguales += 1 if b.get("sin_anterior") else 0
            elif not b.get("sin_anterior") and all(abs(s[f] - b[f]) <= 0.011 for f in ("entradas", "salidas", "deberia", "dif_ventana")) \
                    and (s["marca"] is None) == (b["marca"] is None):
                iguales += 1
            if time.time() - t0 > 15 or time.time() - t_ini > 120:
                print("FRENO: el SIC tarda; se para el cotejo.")
                break
        bien(cotejados and iguales == cotejados, "cotejo con el SIC directo: %d de %d iguales" % (iguales, cotejados))

if fallas:
    print("FALLAS: %d" % fallas)
    sys.exit(1)
print("TODO BIEN")
