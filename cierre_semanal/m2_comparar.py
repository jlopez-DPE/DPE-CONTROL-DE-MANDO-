# -*- coding: utf-8 -*-
"""
m2_comparar.py — M2, bloque 4 (08/12/2026): la comparación con el conteo anterior de cada caso de conteo (R12).

Decidido por quien opera el 08/12/2026 («a, empieza»): el cierre la arma en cada revisión con lo que ya tiene (la copia del
WMS y el kárdex del SIC que guarda la base) y la publica con el caso; la ventana del caso la dibuja. Sale en todo caso de
conteo, para quien lo tenga. Medido ese día: igual que leyendo el SIC directo en 112 de 112 casos (5 difieren solo en el
saldo de referencia), 0.24 s por caso contra 4 s (planificacion/centro-de-mando/m2-bloque4-plan.md).

El tramo va del último conteo validado del mismo producto en el mismo edificio (antes de la cadena de este conteo) hasta
este conteo:
    conteo anterior + entradas − salidas = debería haber;   conteo actual − debería haber = diferencia del tramo.
Es la cuenta de la maqueta del 03/12 (planificacion/centro-de-mando/rediseno/armar_recepcion.py: comparar), con el kárdex
de mod.fct_movimiento en vez del SIC:
    - los dependientes del producto entran en unidades del master (mod.dim_articulo);
    - las facturas anuladas se cuentan como las tiene el SIC y se marcan «anulada» (regla del Kárdex, dirección 02/12:
      no esconder nada); se reconocen con la llave entera (sucursal + número, mod.der_factura_anulada);
    - lo borrado en el SIC no cuenta.

    de_los_casos(cur, casos, renglones, ahora)   {caso: comparación} de los casos R12 publicados, con su caché
    comparar(cur, T, conteo, art, almacenes)       la comparación de un producto de un conteo (None: sin conteo anterior)

Solo lee la base del cierre. Sin montos ni nombres: cantidades, fechas, clases y números de documento. La comparación de
un caso se guarda (logs/m2_comparacion.json) y se rehace al día siguiente o si cambia su conteo o su producto. Con freno:
si en una vuelta pasa de FRENO_S, las que faltan se arman en la siguiente.
"""
import collections
import datetime as dt
import json
import math
import os
import re
import time
from pathlib import Path

VERSION = 1
CACHE = Path(__file__).resolve().parent / "logs" / "m2_comparacion.json"
FRENO_S = 60.0
VALIDADOS = {"Cerrado", "Cerrado con Ajuste"}
TOL_PCT, TOL_UN, TOL_RD = 0.02, 0.5, 500.0          # dentro: hasta 2 % del stock (o media unidad) y RD$500 (como la maqueta)
DOCS = 5                                            # cuántos documentos del tramo se publican (la ventana los enseña todos; el marcado siempre va)

# Cómo se llama cada clase del SIC en el tramo (las de cantidad cero, como el tránsito de ruta, no salen)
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


def _txt(v):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _momento(v):
    s = _txt(v)
    if not s:
        return None
    s = s.replace("T", " ").replace("Z", "")[:19]
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s[:len(dt.datetime(2000, 1, 1).strftime(f))], f)
        except ValueError:
            continue
    return None


# ── La copia del WMS (la última que cargó el cierre) ─────────────────────────

def edificios(cur):
    """({almacen: edificio}, {edificio: [almacenes]}) de los almacenes en alcance (el 101 y el 102 son un solo edificio)."""
    de, alm = {}, collections.defaultdict(list)
    for a, e in cur.execute("SELECT almacen_id, edificio FROM mod.dim_almacen WHERE en_alcance = 1").fetchall():
        de[str(int(a))] = _txt(e)
        alm[_txt(e)].append(int(a))
    return de, {e: sorted(v) for e, v in alm.items()}


def copia_conteos(cur, edificio_de):
    """
    {conteo: tarea} de la última copia del WMS que cargó el cierre (stg.wms_hoja), como la arma la maqueta: cada tarea con
    su estado, edificio, padre, hijos, creación y renglones {art, umb, stock, contado, dif, val, dentro}.
    """
    lote = cur.execute("""SELECT TOP 1 extraccion_id FROM ctl.extraccion WHERE fuente = 'WMS' AND estado = 'ok'
                          ORDER BY extraccion_id DESC""").fetchone()
    T = {}
    if not lote:
        return T
    for (valores,) in cur.execute("SELECT valores FROM stg.wms_hoja WHERE extraccion_id = ? AND hoja = 'WMS_Conteos_Header'", lote[0]).fetchall():
        r = json.loads(valores)
        cid = _txt(r.get("ConteoID"))
        if not cid:
            continue
        alm = _txt(r.get("AlmacenID"))
        T[cid] = {"id": cid, "estado": _txt(r.get("Estado")), "alm": alm, "edif": edificio_de.get(alm, "sin"),
                  "padre": _txt(r.get("ConteoPadreID")), "creado": _momento(r.get("FechaCreacion")), "lineas": [], "hijos": []}
    for t in T.values():
        if t["padre"] in T:
            T[t["padre"]]["hijos"].append(t["id"])
    for (valores,) in cur.execute("SELECT valores FROM stg.wms_hoja WHERE extraccion_id = ? AND hoja = 'WMS_Conteos_Detalle'", lote[0]).fetchall():
        r = json.loads(valores)
        t = T.get(_txt(r.get("ConteoID")))
        if not t:
            continue
        stock, dif, costo = _num(r.get("Stock_Snapshot")), _num(r.get("Diferencia")), _num(r.get("Costo_Snapshot")) or 0.0
        if stock is None or dif is None:
            continue
        val = dif * costo
        if abs(dif) > 1e6 or abs(val) > 1e7:            # las líneas imposibles (errores de digitación) no entran
            continue
        t["lineas"].append({"art": _txt(r.get("ArticuloID")), "umb": _txt(r.get("UMB_Principal")).lower(), "stock": stock,
                            "contado": stock + dif, "dif": dif, "dentro": abs(dif) <= max(TOL_PCT * abs(stock), TOL_UN) and abs(val) <= TOL_RD})
    return T


def raiz(T, t):
    vistos = set()
    while t["padre"] in T and t["id"] not in vistos:
        vistos.add(t["id"])
        t = T[t["padre"]]
    return t


def anterior_validado(T, art, edificio, raiz_id, hasta):
    """El último conteo validado del mismo artículo en el mismo edificio antes de la cadena de este conteo: (tarea, renglón)."""
    mejor = None
    for t in T.values():
        if t["edif"] != edificio or t["estado"] not in VALIDADOS or not t["creado"] or t["creado"] >= hasta:
            continue
        if raiz(T, t)["id"] == raiz_id:
            continue
        for l in t["lineas"]:
            if l["art"] != art:
                continue
            if t["estado"] == "Cerrado" and not l["dentro"]:      # cerró sin ajustar y sin cuadrar: no es una base
                continue
            if mejor is None or t["creado"] > mejor[0]["creado"]:
                mejor = (t, l)
    return mejor


# ── El kárdex que guarda la base ─────────────────────────────────────────────

def anuladas(cur):
    """{(empresa, sucursal, documento del kárdex)} de las facturas anuladas con algo en el kárdex (la llave entera de R28)."""
    if cur.execute("SELECT OBJECT_ID('mod.der_factura_anulada')").fetchone()[0] is None:
        return set()
    return {(_txt(e), int(s), int("%d%d" % (int(s), int(f)))) for e, s, f in cur.execute(
        "SELECT DISTINCT empresa, sucursal_id, factura_id FROM mod.der_factura_anulada").fetchall()}


def _deps(cur, art):
    d = {art: 1.0}
    for a, f in cur.execute("SELECT articulo_id, factor_a_master FROM mod.dim_articulo WHERE es_vigente = 1 AND master_id = ?", art).fetchall():
        if _txt(a):
            d[_txt(a)] = float(f or 1)
    return d


def kardex_tramo(cur, art, almacenes, desde, hasta, anul=frozenset()):
    """Los movimientos de un artículo (y sus dependientes, en unidades del master) entre dos momentos, las dos empresas."""
    deps = _deps(cur, art)
    filas = []
    for emp, a, al, cl, cant, mod, doc, docid, suc in cur.execute("""
            SELECT empresa, articulo_id, almacen_id, clase_id, CAST(cantidad_firmada AS float), modificado, documento, documento_id, sucursal_id
            FROM mod.fct_movimiento
            WHERE articulo_id IN (%s) AND almacen_id IN (%s) AND modificado > ? AND modificado <= ? AND borrado_en_origen_ts IS NULL""" % (
            ",".join("?" * len(deps)), ",".join(str(int(x)) for x in almacenes)), *list(deps), desde, hasta).fetchall():
        q = float(cant or 0) * deps.get(_txt(a), 1.0)
        filas.append({"emp": _txt(emp), "momento": mod, "alm": int(al), "clase": int(cl), "q": q,
                      "doc": _txt(doc) if doc is not None else _txt(docid),
                      "anulada": int(cl) == 6 and doc is not None and suc is not None and (_txt(emp), int(suc), int(doc)) in anul})
    return filas


def saldo_kardex(cur, art, almacenes, hasta):
    x = cur.execute("SELECT CAST(SUM(cantidad_firmada) AS float) FROM mod.fct_movimiento WHERE articulo_id = ? AND almacen_id IN (%s) "
                    "AND modificado <= ? AND borrado_en_origen_ts IS NULL" % ",".join(str(int(a)) for a in almacenes), art, hasta).fetchone()[0]
    return round(float(x or 0), 2)


def _describir(movs, signo):
    c = collections.Counter()
    for x in movs:
        if (x["q"] > 0) == (signo > 0) and x["grupo"] != "venta":
            c[x["grupo"]] += 1
    facturas = len({x["doc"] for x in movs if x["grupo"] == "venta" and (x["q"] > 0) == (signo > 0)})
    if facturas:
        c["venta"] = facturas
    return ", ".join("%d %s" % (n, PALABRA[g][0 if n == 1 else 1]) for g, n in c.most_common() if n)


def comparar(cur, T, conteo, art, almacenes, edificio, anul=frozenset(), nombres=None):
    """
    La comparación de un producto de un conteo, lista para publicar (sin montos): None si el conteo o el renglón no están
    en la copia; {"sin_anterior": True, ...} si el producto no tiene un conteo anterior validado.
    """
    actual = T.get(conteo)
    if not actual or not actual["creado"]:
        return None
    linea = next((l for l in actual["lineas"] if l["art"] == art), None)
    if not linea:
        return None
    base = {"v": VERSION, "umb": linea["umb"], "actual": {"fecha": actual["creado"].strftime("%Y-%m-%d"), "cantidad": round(linea["contado"], 2)}}
    r = raiz(T, actual)
    ant = anterior_validado(T, art, edificio, r["id"], r["creado"] or actual["creado"])
    if not ant:
        return dict(base, sin_anterior=True)
    t0, l0 = ant
    movs = [x for x in kardex_tramo(cur, art, almacenes, t0["creado"], actual["creado"], anul) if abs(x["q"]) > 1e-9]
    for x in movs:
        x["grupo"], x["nombre"] = GRUPO.get(x["clase"], ("otro", (nombres or {}).get(x["clase"]) or ("Clase %d" % x["clase"])))
    grupos = collections.OrderedDict()
    for x in sorted(movs, key=lambda x: x["momento"]):
        grupos.setdefault(x["grupo"], []).append(x)
    # lo que decía el kárdex en el momento de cada conteo, contra lo que contaron
    k0, k1 = saldo_kardex(cur, art, almacenes, t0["creado"]), saldo_kardex(cur, art, almacenes, actual["creado"])
    # si el ajuste que aplica el conteo anterior entró dentro del tramo, no se suma otra vez: el punto de partida ya es lo contado
    brecha0 = l0["contado"] - k0
    ajs = [x for x in movs if x["grupo"] == "ajuste"]
    aplica = ajs if ajs and abs(brecha0) >= 0.5 and abs(sum(x["q"] for x in ajs) - brecha0) <= max(0.1 * abs(brecha0), 0.5) else []
    for x in aplica:
        x["aplica"] = True
    cuenta = [x for x in movs if not x.get("aplica")]
    entradas = sum(x["q"] for x in cuenta if x["q"] > 0)
    salidas = -sum(x["q"] for x in cuenta if x["q"] < 0)
    deberia = l0["contado"] + entradas - salidas
    dif_v = linea["contado"] - deberia
    docs = []
    for g, xs in grupos.items():
        if g == "venta":
            anu = len({x["doc"] for x in xs if x["anulada"]})
            docs.append({"grupo": g, "texto": "Ventas: %d facturas" % len({x["doc"] for x in xs}), "q": round(sum(x["q"] for x in xs), 2),
                         "sub": "%s al %s" % (xs[0]["momento"].strftime("%d-%m"), xs[-1]["momento"].strftime("%d-%m"))
                         + (" · %d anulada%s" % (anu, "" if anu == 1 else "s") if anu else ""), "aplica": False, "anulada": bool(anu)})
            continue
        for x in xs:
            docs.append({"grupo": g, "texto": "%s %s" % (x["nombre"], x["doc"]), "q": round(x["q"], 2), "aplica": bool(x.get("aplica")),
                         "sub": "%s · almacén %d" % (x["momento"].strftime("%d-%m"), x["alm"]) + (" · aplica el conteo anterior, no suma" if x.get("aplica") else ""),
                         "anulada": False})
    # la marca: el documento suelto cuya cantidad se parece a la diferencia (±10 %), si lo hay
    marca = None
    if abs(dif_v) >= 0.5:
        cand = [i for i, d in enumerate(docs) if d["grupo"] != "venta" and not d["aplica"] and abs(abs(d["q"]) - abs(dif_v)) <= max(0.1 * abs(dif_v), 0.5)]
        if cand:
            marca = cand[0]
    publicar = docs[:DOCS]
    if marca is not None and marca >= DOCS:          # el documento marcado siempre viaja
        publicar = docs[:DOCS - 1] + [docs[marca]]
        marca = DOCS - 1
    return dict(base, anterior={"fecha": t0["creado"].strftime("%Y-%m-%d"), "cantidad": round(l0["contado"], 2), "kardex": k0},
                actual=dict(base["actual"], kardex=k1),
                entradas=round(entradas, 2), salidas=round(salidas, 2), que_entra=_describir(movs, 1), que_sale=_describir(movs, -1),
                deberia=round(deberia, 2), dif_ventana=round(dif_v, 2),
                # dif_ventana = hoy_vs_sic - sin_reflejo: lo que el SIC nunca recogió del conteo anterior y lo que hoy falta o sobra contra el kárdex
                sin_reflejo=round(brecha0 - sum(x["q"] for x in aplica), 2), hoy_vs_sic=round(linea["contado"] - k1, 2),
                docs=[{k: d[k] for k in ("texto", "sub", "q", "anulada")} for d in publicar], mas_docs=max(0, len(docs) - len(publicar)),
                marca=marca)


def conclusion(c):
    """La conclusión de una línea, en clave (la ventana pone el texto): marca · cuadra · sin_reflejo · nada · sin_anterior."""
    if not c:
        return ""
    if c.get("sin_anterior"):
        return "sin_anterior"
    tol = lambda v: max(0.5, 0.02 * abs(v))     # noqa: E731
    if c["marca"] is not None:
        return "marca"
    if abs(c["dif_ventana"]) < 0.005:
        return "cuadra"
    if abs(c["sin_reflejo"]) > tol(c["anterior"]["kardex"]):
        return "sin_reflejo"
    return "nada"


# ── Para los casos publicados, con su caché ──────────────────────────────────

def _leer_cache(ruta):
    try:
        d = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("version") == VERSION else {"version": VERSION, "casos": {}}
    except (OSError, ValueError):
        return {"version": VERSION, "casos": {}}


def _guardar_cache(ruta, d):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".nuevo")
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, ruta)


def de_los_casos(cur, casos, renglones, ahora=None, cache=CACHE, freno_s=FRENO_S, reloj=time.monotonic):
    """
    ({caso: comparación}, resumen) de los casos de conteo (R12) que se publican. renglones: m2_buzon.renglones_de_los_casos
    (el conteo y el producto de cada caso). La comparación de un caso se reusa mientras sea del mismo día, conteo y producto.
    resumen: {estado, casos, nuevas, sin_anterior, faltan, segundos}.
    """
    ahora = ahora or dt.datetime.now()
    hoy = ahora.strftime("%Y-%m-%d")
    r12 = [c for c in casos or [] if _txt(c.get("regla")) == "R12"]
    res = {"estado": "ok", "casos": 0, "nuevas": 0, "sin_anterior": 0, "faltan": 0, "segundos": 0.0}
    if not r12:
        return {}, res
    guardado = _leer_cache(cache) if cache else {"version": VERSION, "casos": {}}
    viejo = guardado.get("casos") or {}
    nuevo, out = {}, {}
    T, de, alm, anul, nombres = None, None, None, None, None
    t_ini = reloj()
    for c in r12:
        k = _txt(c.get("id"))
        x = (renglones or {}).get(k) or {}
        lineas = [l for l in x.get("lineas") or [] if _txt(l[0])]
        # el conteo del caso: el que dice su referencia («Conteo CNT-…»); si no, los de sus renglones
        conteos = [tok for tok in re.split(r"[\s,;]+", _txt(c.get("ref"))) if tok] + sorted(x.get("conteos") or [], reverse=True)
        if not lineas or not conteos:
            continue
        art = _txt(max(lineas, key=lambda l: abs(l[2] or 0))[0])
        llave = "|".join((hoy, _txt(c.get("ref")), ",".join(sorted(x.get("conteos") or [])), art))
        if (viejo.get(k) or {}).get("llave") == llave:
            nuevo[k] = viejo[k]
        else:
            if reloj() - t_ini > freno_s:
                res["faltan"] += 1
                continue
            if T is None:
                de, alm = edificios(cur)
                T, anul = copia_conteos(cur, de), anuladas(cur)
                nombres = {int(a): _txt(b).capitalize() for a, b in cur.execute("SELECT clase_id, nombre FROM mod.dim_clase_movimiento").fetchall()}
            conteo = next((cid for cid in conteos if cid in T), "")
            t = T.get(conteo)
            cmp = comparar(cur, T, conteo, art, alm.get(t["edif"], []), t["edif"], anul, nombres) if t and t["edif"] in alm else None
            nuevo[k] = {"llave": llave, "cmp": cmp}
            res["nuevas"] += 1
        if nuevo[k]["cmp"] is not None:
            out[k] = nuevo[k]["cmp"]
            res["sin_anterior"] += 1 if out[k].get("sin_anterior") else 0
    res["casos"] = len(out)
    res["segundos"] = round(reloj() - t_ini, 1)
    if cache and (res["nuevas"] or set(nuevo) != set(viejo)):
        _guardar_cache(cache, {"version": VERSION, "hoy": hoy, "casos": nuevo})
    return out, res
