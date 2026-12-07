# -*- coding: utf-8 -*-
"""
armar_recepcion.py - Los datos reales de la maqueta de la pestaña «Recepción y conteos» (datos_recepcion.js).

Sin tocar el WMS y sin escribir en ningún lado más que datos_recepcion.js:
  - la última copia buena del WMS que guardó el cierre (sus archivos, como los lee la R12): las tareas de conteo, sus
    renglones, las llegadas de Logística, el maestro y los usuarios (solo número, rol y almacenes);
  - la base del cierre (solo SELECT, fuera de los pulsos): las órdenes de compra pendientes con su plazo por proveedor y
    la clase ABC;
  - los parámetros de citas del servicio de recepción (turnos/parametros/citas.json): los días habituales de cada
    proveedor;
  - el SIC (solo SELECT, sin CTE ni comentarios, fechas 'YYYYMMDD'): el kárdex de la ventana de unos pocos ajustes y la
    existencia de los artículos A y sensibles. Con --sin-sic no se lee.

datos_recepcion.js trae productos, proveedores y montos reales: se queda en la PC (.gitignore).

    cierre_semanal\\.venv\\Scripts\\python.exe planificacion\\centro-de-mando\\rediseno\\armar_recepcion.py
"""
import argparse
import collections
import datetime as dt
import io
import json
import math
import re
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
RAIZ = Path(__file__).resolve().parents[3]
CIERRE = RAIZ / "cierre_semanal"
AQUI = Path(__file__).resolve().parent
EDIF = {"101": "101", "102": "101", "202": "202", "203": "203"}
ALMACENES = {"101": [101, 102], "202": [202], "203": [203]}
VALIDADOS = {"Cerrado", "Cerrado con Ajuste"}
TOL_PCT, TOL_UN, TOL_RD = 0.02, 0.5, 500.0          # se acepta hasta 2 % del stock (o media unidad) y RD$500
FIRMA_RD = 5000.0                                   # más de RD$5,000 firma además el Encargado de Sucursal (D4, 30/11)
VENTANAS = (("08:00", "11:30"), ("13:00", "15:30"))  # las dos ventanas de la guía y del plan
DIAS_HABILES_MES = 20


def txt(v):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def num(v):
    try:
        x = float(str(v).replace(",", "").strip())
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def momento(v):
    s = txt(v)
    if not s:
        return None
    s = s.replace("T", " ").replace("Z", "")[:19]
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s[:len(dt.datetime(2000, 1, 1).strftime(f))], f)
        except ValueError:
            continue
    return None


def nombre_prov(s):
    return txt(s).upper().replace(".", "").replace(",", "")


def percentil(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    a, b = int(math.floor(k)), int(math.ceil(k))
    return xs[a] + (xs[b] - xs[a]) * (k - a)


# ───────── la copia del WMS ─────────
def copia_wms():
    sys.path.insert(0, str(CIERRE))
    import configuracion as CFG
    CFG.cargar_env(programa="la maqueta de Recepción y conteos")
    import extraer_wms as E
    ult = [e for e in E._registro()["extracciones"] if e["estado"] == "ok" and e["fuente"] == "instantanea"][-1]

    def hoja(n):
        return [r["valores"] for r in E.cargar(ult["extraccion_id"], n).values()]
    h = {n: hoja(n) for n in ("WMS_Conteos_Header", "WMS_Conteos_Detalle", "WMS_Logistica_Historial", "WMS_Maestro_Productos")}
    # de los usuarios solo número, rol, almacenes y si está activo: nada más sale de aquí
    h["usuarios"] = [{"id": txt(u.get("UsuarioID")), "rol": txt(u.get("Rol")), "almacenes": txt(u.get("Almacenes")),
                      "activo": txt(u.get("Activo")).upper() in ("TRUE", "1", "SI", "SÍ")} for u in hoja("WMS_Usuarios")]
    copia = str(ult.get("generado_en_origen") or ult.get("fin_ts") or "")
    return h, copia[:16].replace("T", " ")


def tareas_y_lineas(w):
    T = {}
    for r in w["WMS_Conteos_Header"]:
        cid = txt(r.get("ConteoID"))
        if not cid:
            continue
        T[cid] = {"id": cid, "tipo": txt(r.get("TipoOrigen")), "estado": txt(r.get("Estado")), "alm": txt(r.get("AlmacenID")),
                  "edif": EDIF.get(txt(r.get("AlmacenID")), "sin"), "padre": txt(r.get("ConteoPadreID")), "usuario": txt(r.get("UsuarioAsignado")),
                  "creado": momento(r.get("FechaCreacion")), "cerrado": momento(r.get("FechaCierre")), "ref": txt(r.get("ReferenciaOrigen")),
                  "lineas": [], "hijos": []}
    for t in T.values():
        if t["padre"] in T:
            T[t["padre"]]["hijos"].append(t["id"])
    for r in w["WMS_Conteos_Detalle"]:
        t = T.get(txt(r.get("ConteoID")))
        if not t:
            continue
        stock, dif, costo = num(r.get("Stock_Snapshot")), num(r.get("Diferencia")), num(r.get("Costo_Snapshot")) or 0.0
        if stock is None or dif is None:
            continue
        val = dif * costo
        if abs(dif) > 1e6 or abs(val) > 1e7:            # las líneas imposibles (errores de digitación) no entran
            continue
        dentro = abs(dif) <= max(TOL_PCT * abs(stock), TOL_UN) and abs(val) <= TOL_RD
        t["lineas"].append({"art": txt(r.get("ArticuloID")), "nombre": txt(r.get("Descripcion")), "umb": txt(r.get("UMB_Principal")).lower(),
                            "stock": stock, "contado": stock + dif, "dif": dif, "costo": costo, "val": val, "dentro": dentro})
    return T


def raiz(T, t):
    vistos = set()
    while t["padre"] in T and t["id"] not in vistos:
        vistos.add(t["id"])
        t = T[t["padre"]]
    return t


def cadena(T, t):
    """Los usuarios de la cadena, de la raíz a esta tarea."""
    out, x, vistos = [], t, set()
    while x and x["id"] not in vistos:
        vistos.add(x["id"])
        out.append(x)
        x = T.get(x["padre"])
    return list(reversed(out))


# ───────── ajustes por aprobar ─────────
VENTANA_AJUSTES = 30


def ajustes(T, hoy):
    """Hoy el WMS no tiene un paso de aprobación: «Finalizado» es un conteo que cuadró y la diferencia se cierra «Cerrado con
    Ajuste» sin firma. Para ver la bandeja con datos reales se toman los ajustes cerrados en los últimos 30 días, tal como
    habrían esperado firma con las reglas nuevas."""
    filas, por_recontar = [], []
    for t in T.values():
        if t["estado"] != "Cerrado con Ajuste" or t["hijos"] or not t["creado"] or t["creado"].date() < hoy - dt.timedelta(days=VENTANA_AJUSTES):
            continue
        fuera = [l for l in t["lineas"] if not l["dentro"]]
        if not fuera:
            continue
        r = raiz(T, t)
        cad = cadena(T, t)
        conto = r["usuario"]
        recontaron = [x["usuario"] for x in cad[1:]]
        edad = (hoy - t["creado"].date()).days
        for l in fuera:
            filas.append({"id": t["id"] + "|" + l["art"], "conteo": t["id"], "raiz": r["id"], "tipo_raiz": r["tipo"], "art": l["art"],
                          "nombre": l["nombre"], "umb": l["umb"], "edificio": t["edif"], "dif": round(l["dif"], 3), "val": round(l["val"]),
                          "conto": conto, "reconto": recontaron[-1] if recontaron else "", "recuentos": len(recontaron),
                          "mismo": bool(recontaron) and recontaron[-1] == conto,
                          "firma": "sucursal" if abs(l["val"]) > FIRMA_RD else "almacen",
                          "desde": t["creado"].strftime("%Y-%m-%d %H:%M") if t["creado"] else None, "edad": edad})
    # dos señales para quien aprueba (ya vistas en el conteo): el espejo (mismo conteo, otro artículo, el mismo dinero al revés:
    # la mercancía está en el código de al lado) y el repetido (mismo artículo y misma diferencia en otro conteo del mismo día)
    for f in filas:
        f["espejo"] = next((g["id"] for g in filas if g is not f and g["conteo"] == f["conteo"] and g["art"] != f["art"] and f["val"] * g["val"] < 0
                            and abs(f["val"] + g["val"]) <= 0.1 * abs(f["val"])), "")
        f["repetido"] = next((g["conteo"] for g in filas if g is not f and g["conteo"] != f["conteo"] and g["art"] == f["art"]
                              and g["edificio"] == f["edificio"] and abs(g["dif"] - f["dif"]) < 1e-6 and (g["desde"] or "")[:10] == (f["desde"] or "")[:10]), "")
    filas.sort(key=lambda f: -abs(f["val"]))
    por_recontar.sort(key=lambda f: f["desde"] or "", reverse=True)
    return filas, por_recontar


def anterior_validado(T, fila, hasta):
    """El último conteo validado del mismo artículo en el mismo edificio antes de la cadena de este ajuste."""
    mejor = None
    for t in T.values():
        if t["edif"] != fila["edificio"] or t["estado"] not in VALIDADOS or not t["creado"] or t["creado"] >= hasta:
            continue
        if raiz(T, t)["id"] == fila["raiz"]:
            continue
        for l in t["lineas"]:
            if l["art"] != fila["art"]:
                continue
            if t["estado"] == "Cerrado" and not l["dentro"]:      # cerró sin ajustar y sin cuadrar: no es una base
                continue
            if mejor is None or t["creado"] > mejor[0]["creado"]:
                mejor = (t, l)
    return mejor


# ───────── el SIC ─────────
def sic():
    sys.path.insert(0, str(RAIZ))
    from src import sic as S
    return S


def kardex_ventana(S, art, almacenes, desde, hasta):
    """Los movimientos de un artículo (y sus dependientes, a unidades del maestro) entre dos momentos, las dos bases."""
    deps = {art: 1.0}
    for base in (S.DPE, S.OPT):
        f = S.consultar("SELECT ArticuloID, Factor FROM %s.dbo.TinvArticulosDependientes WITH (NOLOCK) WHERE MasterID = '%s'" % (base, art), base)
        for r in f.itertuples():
            deps[txt(r.ArticuloID)] = float(r.Factor or 1)
    lista = ",".join("'%s'" % a for a in deps)
    alm = ",".join(str(a) for a in almacenes)
    filas = []
    for base, emp in ((S.DPE, "DPE"), (S.OPT, "OPT")):
        f = S.consultar("""
            SELECT d.ArticuloID, d.MODIFICADO, d.AlmacenID, d.ClaseMovimientoID, cm.Nombre AS Tipo, cm.Accion, m.Documento, m.DocumentoID, d.Cantidad
            FROM %s.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
            JOIN %s.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
            JOIN %s.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
            WHERE d.ArticuloID IN (%s) AND d.AlmacenID IN (%s)
              AND d.MODIFICADO > '%s' AND d.MODIFICADO <= '%s'""" % (
            base, base, base, lista, alm, desde.strftime("%Y%m%d %H:%M:%S"), hasta.strftime("%Y%m%d %H:%M:%S")), base)
        for r in f.itertuples():
            q = float(r.Cantidad or 0) * deps.get(txt(r.ArticuloID), 1.0)
            filas.append({"emp": emp, "momento": r.MODIFICADO.to_pydatetime() if hasattr(r.MODIFICADO, "to_pydatetime") else r.MODIFICADO,
                          "alm": int(r.AlmacenID), "clase": int(r.ClaseMovimientoID), "tipo": txt(r.Tipo), "accion": txt(r.Accion),
                          "doc": txt(r.Documento) or txt(r.DocumentoID), "docid": txt(r.DocumentoID), "q": q if txt(r.Accion) == "Entrada" else -q})
    # las facturas anuladas no cuentan (como el kárdex del WMS)
    fac = sorted({int(x["docid"]) for x in filas if x["clase"] == 6 and x["docid"].isdigit()})
    anuladas = set()
    for base, emp in ((S.DPE, "DPE"), (S.OPT, "OPT")):
        for i in range(0, len(fac), 400):
            if not fac[i:i + 400]:
                continue
            f = S.consultar("SELECT FacturaID FROM %s.dbo.TvenFacturas WITH (NOLOCK) WHERE FacturaID IN (%s) AND Estado IN ('Anulada', 'Cancelada')" % (
                base, ",".join(str(x) for x in fac[i:i + 400])), base)
            anuladas |= {(emp, str(int(x))) for x in f.FacturaID}
    return [x for x in filas if not (x["clase"] == 6 and (x["emp"], x["docid"]) in anuladas)]


# Cómo se llama cada clase de movimiento del SIC en la ventana (las de cantidad cero, como el tránsito de ruta, no salen)
GRUPO = {2: ("compra", "Compra"), 4: ("compra", "Promoción del proveedor"), 11: ("compra", "Bonificación"), 31: ("compra", "Bonificación"),
         14: ("compra", "Devolución de bonificación"), 3: ("devolucion_compra", "Devolución a proveedor"), 6: ("venta", "Venta"),
         7: ("devolucion", "Devolución de cliente"), 5: ("traslado", "Traslado que entra"), 13: ("traslado", "Traslado que entra"),
         28: ("traslado", "Traslado desde OPT"), 30: ("traslado", "Traslado desde DPE"), 10: ("traslado", "Traslado que sale"),
         27: ("traslado", "Traslado a OPT"), 29: ("traslado", "Traslado a DPE"), 8: ("ajuste", "Toma física (+)"), 9: ("ajuste", "Toma física (−)"),
         17: ("ajuste", "Ajuste (+)"), 18: ("ajuste", "Ajuste (−)"), 19: ("ajuste", "Avería"), 23: ("ajuste", "Ajuste por decimales"),
         15: ("prestamo", "Préstamo que sale"), 16: ("prestamo", "Préstamo que entra"), 26: ("transito", "Tránsito de ruta")}
PALABRA = {"compra": ("compra", "compras"), "venta": ("factura", "facturas"), "traslado": ("traslado", "traslados"), "ajuste": ("ajuste", "ajustes"),
           "devolucion": ("devolución", "devoluciones"), "devolucion_compra": ("devolución a proveedor", "devoluciones a proveedor"),
           "prestamo": ("préstamo", "préstamos"), "transito": ("tránsito", "tránsitos"), "otro": ("otro", "otros")}


def saldo_kardex(S, art, almacenes, hasta):
    tot = 0.0
    for base in (S.DPE, S.OPT):
        x = S.consultar("""SELECT SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE -d.Cantidad END) AS s
            FROM %s.dbo.TinvMovimientosDetalle d WITH (NOLOCK) JOIN %s.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
            WHERE d.ArticuloID = '%s' AND d.AlmacenID IN (%s) AND d.MODIFICADO <= '%s'""" % (
            base, base, art, ",".join(str(a) for a in almacenes), hasta.strftime("%Y%m%d %H:%M:%S")), base)
        tot += float(x.s.iloc[0] or 0)
    return round(tot, 2)


def describir(movs, signo):
    c = collections.Counter()
    for x in movs:
        if (x["q"] > 0) == (signo > 0):
            c[x["grupo"]] += 1 if x["grupo"] != "venta" else 0
    facturas = len({x["doc"] for x in movs if x["grupo"] == "venta" and (x["q"] > 0) == (signo > 0)})
    if facturas:
        c["venta"] = facturas
    return ", ".join("%d %s" % (n, PALABRA[g][0 if n == 1 else 1]) for g, n in c.most_common() if n)


def comparar(S, T, fila):
    actual = T[fila["conteo"]]
    ant = anterior_validado(T, fila, raiz(T, actual)["creado"] or actual["creado"])
    if not ant:
        return None
    t0, l0 = ant
    linea_act = next(l for l in actual["lineas"] if l["art"] == fila["art"])
    alm = ALMACENES[fila["edificio"]]
    movs = [x for x in kardex_ventana(S, fila["art"], alm, t0["creado"], actual["creado"]) if abs(x["q"]) > 1e-9]
    for x in movs:
        x["grupo"], x["nombre"] = GRUPO.get(x["clase"], ("otro", x["tipo"].capitalize()))
    grupos = collections.OrderedDict()
    for x in sorted(movs, key=lambda x: x["momento"]):
        grupos.setdefault(x["grupo"], []).append(x)
    # lo que decía el kárdex del SIC en el momento de cada conteo, contra lo que fotografió el WMS
    k0, k1 = saldo_kardex(S, fila["art"], alm, t0["creado"]), saldo_kardex(S, fila["art"], alm, actual["creado"])
    # si el ajuste que aplica el conteo anterior entró al SIC dentro de la ventana, no se suma otra vez: el punto de partida ya es lo contado
    brecha0 = l0["contado"] - k0
    ajs = [x for x in movs if x["grupo"] == "ajuste"]
    aplica = ajs if ajs and abs(brecha0) >= 0.5 and abs(sum(x["q"] for x in ajs) - brecha0) <= max(0.1 * abs(brecha0), 0.5) else []
    for x in aplica:
        x["aplica"] = True
    cuenta = [x for x in movs if not x.get("aplica")]
    entradas = sum(x["q"] for x in cuenta if x["q"] > 0)
    salidas = -sum(x["q"] for x in cuenta if x["q"] < 0)
    deberia = l0["contado"] + entradas - salidas
    dif_v = linea_act["contado"] - deberia
    docs = []
    for g, xs in grupos.items():
        if g == "venta":
            docs.append({"grupo": g, "texto": "Ventas: %d facturas" % len({x["doc"] for x in xs}), "q": round(sum(x["q"] for x in xs), 2),
                         "sub": "%s al %s" % (xs[0]["momento"].strftime("%d-%m"), xs[-1]["momento"].strftime("%d-%m")), "n": len(xs)})
            continue
        for x in xs:
            docs.append({"grupo": g, "texto": "%s %s" % (x["nombre"], x["doc"]), "q": round(x["q"], 2), "aplica": bool(x.get("aplica")),
                         "sub": "%s · almacén %d" % (x["momento"].strftime("%d-%m"), x["alm"]) + (" · aplica el conteo anterior, no suma" if x.get("aplica") else ""), "n": 1})
    # la marca: el documento suelto cuya cantidad se parece a la diferencia (±10 %), si lo hay
    marca = None
    if abs(dif_v) >= 0.5:
        cand = [d for d in docs if d["grupo"] != "venta" and not d["aplica"] and abs(abs(d["q"]) - abs(dif_v)) <= max(0.1 * abs(dif_v), 0.5)]
        if cand:
            marca = docs.index(cand[0])
    return {"anterior": {"fecha": t0["creado"].strftime("%Y-%m-%d"), "conteo": t0["id"], "cantidad": round(l0["contado"], 2), "estado": t0["estado"],
                         "foto_wms": round(l0["stock"], 2), "kardex": k0},
            "actual": {"fecha": actual["creado"].strftime("%Y-%m-%d"), "conteo": actual["id"], "cantidad": round(linea_act["contado"], 2),
                       "sistema": round(linea_act["stock"], 2), "kardex": k1},
            "entradas": round(entradas, 2), "salidas": round(salidas, 2), "que_entra": describir(movs, 1), "que_sale": describir(movs, -1),
            "deberia": round(deberia, 2), "dif_ventana": round(dif_v, 2),
            # dif_ventana = hoy_vs_sic - sin_reflejo: lo que el SIC nunca recogió del conteo anterior y lo que hoy falta o sobra contra el kárdex
            "sin_reflejo": round(brecha0 - sum(x["q"] for x in aplica), 2), "hoy_vs_sic": round(linea_act["contado"] - k1, 2),
            "docs": docs[:14], "mas_docs": max(0, len(docs) - 14), "marca": marca, "costo": linea_act["costo"]}


# ───────── la agenda de recepción ─────────
def agenda(w, cur, hoy, param):
    lunes = hoy - dt.timedelta(days=hoy.weekday())
    dias = [lunes + dt.timedelta(days=i) for i in range(5)]
    # 1. las llegadas que registró Logística: esta semana y la historia (para el tope)
    llegadas, por_dia = [], collections.Counter()
    for r in w["WMS_Logistica_Historial"]:
        f = momento(r.get("Fecha Registro"))
        ed = EDIF.get(txt(r.get("Almacén")))
        if not f or not ed:
            continue
        if f.weekday() < 5:
            por_dia[(ed, f.date())] += 1
        if lunes <= f.date() <= dias[-1]:
            llegadas.append({"edificio": ed, "dia": f.date(), "prov": txt(r.get("Proveedor")), "clave": nombre_prov(r.get("Proveedor")),
                             "hora": txt(r.get("Hora Llegada"))[:5], "unidades": num(r.get("Total Recibido")) or num(r.get("Total Esperado")) or 0,
                             "conteo": txt(r.get("Conteo ID"))})
    topes = {}
    for ed in ALMACENES:
        xs = [n for (e, d), n in por_dia.items() if e == ed and d >= hoy - dt.timedelta(days=365)]
        topes[ed] = {"camiones": max(1, int(round(percentil(xs, 0.9) or 1))), "dias_con_llegada": len(xs),
                     "media": round(sum(xs) / len(xs), 1) if xs else 0}
    # 2. las citas que salen solas: la OC pendiente con su plazo (fecha + mediana) y los días habituales del proveedor
    plazo = {}
    for r in cur.execute("SELECT proveedor_nombre, con_plazo, p25, mediana, p75 FROM mod.der_oc_plazo").fetchall():
        plazo[nombre_prov(r[0])] = {"con": bool(r[1]), "p25": float(r[2] or 0), "med": float(r[3] or 0), "p75": float(r[4] or 0)}
    citas = collections.defaultdict(dict)        # (edificio, día) -> clave -> cita
    atrasadas = collections.Counter()
    for r in cur.execute("""SELECT orden_id, fecha, proveedor_nombre, sucursal_id, unidades_pendientes, lineas_pendientes FROM mod.fct_oc
                            WHERE pendiente = 1 AND fecha >= ?""", hoy - dt.timedelta(days=120)).fetchall():
        ed = EDIF.get(str(r[3]))
        p = plazo.get(nombre_prov(r[2]))
        if not ed or not p or not p["con"] or not r[1]:
            continue
        esperada = r[1] + dt.timedelta(days=int(round(p["med"])))
        while esperada.weekday() >= 5:
            esperada += dt.timedelta(days=1)
        if esperada < lunes:
            atrasadas[ed] += 1
            continue
        if esperada > dias[-1]:
            continue
        k = nombre_prov(r[2])
        c = citas[(ed, esperada)].setdefault(k, {"prov": txt(r[2]), "origen": "por_oc", "ordenes": [], "unidades": 0.0, "lineas": 0, "hora": None})
        c["ordenes"].append(txt(r[0]))
        c["unidades"] += float(r[4] or 0)
        c["lineas"] += int(r[5] or 0)
    nombre_dia = ["lun", "mar", "mie", "jue", "vie"]
    for prov, p in (param.get("por_proveedor") or {}).items():
        for alm, pa in (p.get("almacenes") or {}).items():
            ed = EDIF.get(str(alm))
            if not ed:
                continue
            for d in dias:
                if nombre_dia[d.weekday()] in (pa.get("habituales") or []):
                    k = nombre_prov(prov)
                    c = citas[(ed, d)].setdefault(k, {"prov": prov, "origen": "habitual", "ordenes": [], "unidades": 0.0, "lineas": 0, "hora": None})
                    c["hora"] = c["hora"] or pa.get("hora_mediana")
    # 3. el estado de cada cita y las llegadas sin cita
    salida = {}
    for ed in ALMACENES:
        fila = []
        for d in dias:
            cs = citas.get((ed, d), {})
            ll = [x for x in llegadas if x["edificio"] == ed and x["dia"] == d]
            usadas, items = set(), []
            for k, c in cs.items():
                lleg = next((x for i, x in enumerate(ll) if i not in usadas and (x["clave"] == k or x["clave"][:12] == k[:12])), None)
                if lleg:
                    usadas.add(ll.index(lleg))
                    estado = "llego"
                elif d < hoy:
                    estado = "no_llego"
                else:
                    estado = "programada"
                h = c["hora"]
                ventana = (VENTANAS[0] if (h is None or h < 12.25) else VENTANAS[1])
                items.append({"prov": c["prov"], "origen": c["origen"], "ordenes": c["ordenes"], "unidades": round(lleg["unidades"] if lleg else c["unidades"]),
                              "ventana": "%s–%s" % ventana, "llego": lleg["hora"] if lleg else None, "estado": estado})
            for i, x in enumerate(ll):
                if i in usadas:
                    continue
                items.append({"prov": x["prov"], "origen": "sin_cita", "ordenes": [], "unidades": round(x["unidades"]), "ventana": None,
                              "llego": x["hora"], "estado": "sin_cita"})
            orden = {"llego": 0, "sin_cita": 1, "programada": 2, "no_llego": 3}
            items.sort(key=lambda x: (orden[x["estado"]], x["ventana"] or "99", x["prov"]))
            camiones = sum(1 for x in items if x["estado"] != "no_llego")
            fila.append({"dia": d.isoformat(), "items": items, "camiones": camiones})
        salida[ed] = {"tope": topes[ed], "dias": fila, "atrasadas": atrasadas.get(ed, 0)}
    return {"lunes": lunes.isoformat(), "hoy": hoy.isoformat(), "edificios": salida}


# ───────── el plan de cíclicos ─────────
def plan_ciclicos(S, T, cur, maestro, casos, sensibles, hoy):
    abc = {txt(r[0]): (txt(r[1]), float(r[2] or 0)) for r in cur.execute("SELECT articulo_id, clase, rd_venta FROM mod.der_abc").fetchall()}
    a_arts = [k for k, v in abc.items() if v[0] == "A"]
    sens = [s["codigo"] for s in sensibles]
    pedir = sorted(set(a_arts) | set(sens))
    exist = collections.defaultdict(float)
    if S is not None and pedir:
        for base in (S.DPE, S.OPT):
            for i in range(0, len(pedir), 300):
                f = S.consultar("SELECT ArticuloID, AlmacenID, Exist FROM %s.dbo.TinvArticulosAlmacenes WITH (NOLOCK) WHERE ArticuloID IN (%s) AND AlmacenID IN (101,102,202,203)" % (
                    base, ",".join("'%s'" % a for a in pedir[i:i + 300])), base)
                for r in f.itertuples():
                    exist[(txt(r.ArticuloID), EDIF[str(int(r.AlmacenID))])] += float(r.Exist or 0)
    # lo contado: cuándo se contó por última vez cada artículo en cada edificio, y cuántas líneas se cuentan por día hoy
    ultimo, lineas_dia = {}, collections.Counter()
    for t in T.values():
        if not t["creado"] or t["estado"].startswith("Cancelado"):
            continue
        for l in t["lineas"]:
            k = (l["art"], t["edif"])
            if k not in ultimo or t["creado"] > ultimo[k]:
                ultimo[k] = t["creado"]
            if t["creado"].date() >= hoy - dt.timedelta(days=90):
                lineas_dia[(t["edif"], t["creado"].date())] += 1
    por_nombre = {txt(m.get("Nombre")).lower(): txt(m.get("ArticuloID")) for m in maestro}
    nombres = {txt(m.get("ArticuloID")): txt(m.get("Nombre")) for m in maestro}
    alerta_reglas = {"R06": "Sobreventa", "R08": "Saldo negativo", "R09": "Saldo con decimales", "R13": "Existencia descuadrada"}
    out = {}
    for ed in ALMACENES:
        a_ed = [a for a in a_arts if exist.get((a, ed), 0) > 0]
        s_ed = [a for a in sens if exist.get((a, ed), 0) > 0]
        hace = lambda a, n: (ultimo.get((a, ed)) is None) or (ultimo[(a, ed)].date() < hoy - dt.timedelta(days=n))
        cuota_a = math.ceil(len(a_ed) / DIAS_HABILES_MES) if a_ed else 0
        cuota_s = math.ceil(len(s_ed) / 5) if s_ed else 0
        lista, vistos = [], set()
        for c in casos:
            if c.get("edificio") != ed or c.get("regla") not in alerta_reglas or c.get("en_espera_de"):
                continue
            if c["regla"] == "R06" and "obreventa" not in txt(c.get("que")):
                continue
            a = por_nombre.get(txt(c.get("producto")).lower())
            if a and a not in vistos:
                vistos.add(a)
                lista.append({"art": a, "nombre": nombres.get(a, txt(c.get("producto"))), "motivo": "alerta", "detalle": alerta_reglas[c["regla"]]})
        for a in sorted([a for a in s_ed if hace(a, 7)], key=lambda a: ultimo.get((a, ed)) or dt.datetime(2000, 1, 1))[:cuota_s]:
            if a not in vistos:
                vistos.add(a)
                lista.append({"art": a, "nombre": nombres.get(a, a), "motivo": "sensible", "detalle": "Sensible: cada semana"})
        for a in sorted([a for a in a_ed if hace(a, 30)], key=lambda a: -abc[a][1])[:cuota_a]:
            if a not in vistos:
                vistos.add(a)
                lista.append({"art": a, "nombre": nombres.get(a, a), "motivo": "clase_a", "detalle": "Clase A: cada mes"})
        xs = [n for (e, d), n in lineas_dia.items() if e == ed]
        out[ed] = {"a_total": len(a_ed), "a_sin_contar_30": sum(1 for a in a_ed if hace(a, 30)), "cuota_a": cuota_a,
                   "sensibles": len(s_ed), "cuota_s": cuota_s, "alertas": sum(1 for x in lista if x["motivo"] == "alerta"),
                   "lista": lista, "hoy_lineas_dia": round(sum(xs) / len(xs), 1) if xs else 0, "dias_con_conteo_90": len(xs)}
    return out


# ───────── recuentos y conteo ciego ─────────
def recuentos_abiertos(T):
    out = []
    for t in T.values():
        if t["tipo"] != "Recuento" or t["estado"] in VALIDADOS or t["estado"].startswith("Cancelado") or t["estado"] == "Finalizado":
            continue
        r = raiz(T, t)
        out.append({"conteo": t["id"], "edificio": t["edif"], "asignado": t["usuario"], "conto": r["usuario"], "mismo": t["usuario"] == r["usuario"],
                    "desde": t["creado"].strftime("%Y-%m-%d") if t["creado"] else None, "lineas": len(t["lineas"]),
                    "producto": t["lineas"][0]["nombre"] if t["lineas"] else ""})
    return out


def ejemplo_ciego(T, hoy):
    """Un conteo reciente con renglones que cuadran, que quedan en tolerancia y que piden recuento."""
    mejor = None
    for t in T.values():
        if t["tipo"] not in ("Recepcion", "Ciclico") or not t["creado"] or t["creado"].date() < hoy - dt.timedelta(days=30):
            continue
        ls = t["lineas"]
        if not 3 <= len(ls) <= 8:
            continue
        tipos = {("cuadra" if abs(l["dif"]) < 1e-9 else ("tolerancia" if l["dentro"] else "recuento")) for l in ls}
        nota = (len(tipos), t["creado"])
        if mejor is None or nota > mejor[0]:
            mejor = (nota, t)
    if not mejor:
        return None
    t = mejor[1]
    return {"conteo": t["id"], "tipo": t["tipo"], "edificio": t["edif"], "fecha": t["creado"].strftime("%Y-%m-%d"),
            "lineas": [{"nombre": l["nombre"], "umb": l["umb"], "teorico": round(l["stock"], 2), "contado": round(l["contado"], 2),
                        "dif": round(l["dif"], 2), "resultado": "cuadra" if abs(l["dif"]) < 1e-9 else ("tolerancia" if l["dentro"] else "recuento")}
                       for l in t["lineas"]]}


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    a.add_argument("--sin-sic", action="store_true", help="no leer el SIC (sin comparación ni existencias)")
    a.add_argument("--comparar", type=int, default=4, help="cuántos ajustes se comparan con el conteo anterior (kárdex del SIC)")
    x = a.parse_args()
    hoy = dt.date.today()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    w, copia = copia_wms()
    T = tareas_y_lineas(w)
    filas, por_recontar = ajustes(T, hoy)
    datos_mando = json.loads((AQUI / "datos_mando.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";"))
    import armar_datos as AD
    mando = AD.leer_mando(None)
    param = json.loads((RAIZ / "turnos" / "parametros" / "citas.json").read_text(encoding="utf-8"))

    import base as B
    for intento in range(40):                       # la base del cierre, fuera de los pulsos
        if not (CIERRE / "logs" / "ciclo.lock").exists():
            break
        time.sleep(15)
    else:
        sys.exit("el cierre tiene el candado: probar en unos minutos")
    with B.conexion() as cn:
        cur = cn.cursor()
        ag = agenda(w, cur, hoy, param)
        S = None if x.sin_sic else sic()
        plan = plan_ciclicos(S, T, cur, w["WMS_Maestro_Productos"], mando["casos"], datos_mando.get("sensibles", []), hoy)
    comp = {}
    if S is not None:
        for f in filas:
            if len(comp) >= x.comparar:
                break
            try:
                c = comparar(S, T, f)
            except Exception as e:                   # la maqueta sale igual: la ventana dice que no se pudo leer
                print("comparación de", f["art"], "no salió:", str(e)[:140])
                continue
            if c:
                comp[f["id"]] = c
    usuarios = [u for u in w["usuarios"] if u["activo"] and u["rol"] == "ALMACEN"]
    datos = {"armado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "copia_wms": copia, "hoy": hoy.isoformat(),
             "tolerancia": {"pct": TOL_PCT, "un": TOL_UN, "rd": TOL_RD}, "firma_rd": FIRMA_RD, "ventana_ajustes": VENTANA_AJUSTES,
             "agenda": ag, "ajustes": filas, "comparacion": comp, "por_recontar": por_recontar, "recuentos": recuentos_abiertos(T),
             "plan": plan, "ciego": ejemplo_ciego(T, hoy), "usuarios_almacen": [{"id": u["id"], "almacenes": u["almacenes"]} for u in usuarios],
             "recuentos_mismo": {"total": sum(1 for t in T.values() if t["tipo"] == "Recuento"),
                                 "mismo": sum(1 for t in T.values() if t["tipo"] == "Recuento" and t["padre"] in T and t["usuario"] == T[t["padre"]]["usuario"])}}
    salida = AQUI / "datos_recepcion.js"
    io.open(salida, "w", encoding="utf-8").write("window.RECEPCION = " + json.dumps(datos, ensure_ascii=False, default=str) + ";\n")
    n = lambda ed: sum(len(d["items"]) for d in ag["edificios"][ed]["dias"])
    print("datos_recepcion.js: copia %s · citas y llegadas %s · %d ajustes por aprobar · %d por recontar · %d comparados · plan %s" % (
        copia, {ed: n(ed) for ed in ALMACENES}, len(filas), len(por_recontar), len(comp), {ed: len(p["lista"]) for ed, p in plan.items()}))


if __name__ == "__main__":
    main()
