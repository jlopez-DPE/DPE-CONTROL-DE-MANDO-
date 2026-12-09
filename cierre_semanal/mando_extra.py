# -*- coding: utf-8 -*-
"""
mando_extra.py - Lo que el formato 3 de centro_mando.json trae de más (rediseño del Centro de mando, R1, 03/12/2026).

Plan: planificacion/centro-de-mando/rediseno/propuesta.md, sección 8. La maqueta que esto alimenta es maqueta.html y
recepcion.html de esa misma carpeta; armar_datos.py y armar_agenda_tv.py eran su ensayo y ahora lo hace el cierre.

    codigos     el código corto de cada caso, CAS-0142 (dirección, 03/12/2026: «lo asigna el cierre en R1»). Es el orden en
                que nació la llave del caso en aud.hallazgo (el primer hallazgo_id de esa llave): no cambia cuando el caso
                se cierra, se reabre o se aísla, y un caso nuevo siempre recibe un número más alto. No guarda nada.
    series      los 12 meses de cada indicador y los 20 artículos sensibles. Salen de mando_series.json, fijo como
                mando_linea_base.json y con las mismas cuentas (la copia de las hojas del WMS del 23/11/2026): «12 meses al
                23/11/2026». Se renueva con M4.
    agenda_hoy  los conteos abiertos en el WMS (recuentos, cíclicos y recepciones), de la última copia buena que guardó la
                carga (los archivos de la extracción, como los lee la R12).
    ciclicos    el plan de cíclicos del día (M2, pieza 4.8, 09/12/2026): m2_ciclicos.py. Fijo desde la primera vuelta de
                las 6:00 a. m.; la guarda solo la publicación de verdad (guardar_ciclicos=True).
    agenda_tv   la agenda de recepción de la semana con el mismo cálculo que la TV de turnos (turnos/citas.py): una lista,
                dos pantallas. «Por OC», con la opción C (una ficha con su rango). Las llegadas, de Logística del WMS
                mientras el servicio de turnos siga en pausa. Solo lee turnos/parametros.

Solo lee. Cada parte que falle se queda fuera (None) y dice por qué en «extra_notas»: la publicación sale igual y la
portada dice que esa parte no llegó. Nada de esto escribe en el SIC, en el WMS ni en turnos/parametros.
"""
import collections
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
TURNOS = RAIZ / "turnos"
SERIES = AQUI / "mando_series.json"
EDIF = {"101": "101", "102": "101", "202": "202", "203": "203"}
ALMACENES = ("101", "202", "203")
CERRADOS = {"Cerrado", "Cerrado con Ajuste", "Finalizado", "Cancelado", "Cancelado - No Cumplimiento"}
CAMPOS_TV = ("proveedor", "origen", "estado", "hora", "hora_p25", "hora_p75", "hora_llegada", "orden", "dias", "plazo", "frecuencia",
             "fuera_de_franja", "probable", "rango_desde", "rango_hasta")
YA = {"llego", "en_atencion", "atendido", "salio"}


def txt(v):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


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


# ── El código corto ─────────────────────────────────────────────────────────

def codigos(cur, llave_sql):
    """{llave sin la X de lo aislado: 'CAS-0142'}. `llave_sql`: la llave de aud.vw_caso (mando.LLAVE)."""
    filas = cur.execute("SELECT x.llave, MIN(x.hallazgo_id) FROM (SELECT " + llave_sql + " AS llave, h.hallazgo_id FROM aud.hallazgo h "
                        "WHERE h.es_heredado = 0) x GROUP BY x.llave").fetchall()
    return {txt(r[0]): "CAS-%04d" % (i + 1) for i, r in enumerate(sorted(filas, key=lambda r: r[1]))}


def codigo_de(caso_id, mapa):
    k = txt(caso_id)
    return mapa.get(k[1:] if k.startswith("X") else k, "")


# ── Los 12 meses ────────────────────────────────────────────────────────────

def series(ruta=None):
    """(series, sensibles) de mando_series.json."""
    d = json.loads(Path(ruta or SERIES).read_text(encoding="utf-8"))
    if not d.get("al") or not isinstance(d.get("edificios"), dict) or "todos" not in d["edificios"]:
        raise ValueError("mando_series.json no trae su fecha o sus sucursales")
    return {"al": d["al"], "fuente": d.get("fuente", ""), "meses": d.get("meses") or [], "edificios": d["edificios"]}, d.get("sensibles") or []


# ── La copia del WMS ────────────────────────────────────────────────────────

def copia_wms(hojas):
    """({hoja: [filas]}, 'AAAA-MM-DD HH:MM' de la copia). Solo las hojas pedidas, de la última copia buena."""
    import extraer_wms as E
    buenas = [e for e in E._registro()["extracciones"] if e["estado"] == "ok" and e["fuente"] == "instantanea"]
    if not buenas:
        raise RuntimeError("no hay ninguna copia buena del WMS")
    ult = buenas[-1]
    out = {n: [r["valores"] for r in E.cargar(ult["extraccion_id"], n).values()] for n in hojas}
    copia = str(ult.get("generado_en_origen") or ult.get("fin_ts") or "")
    return out, (copia[:16].replace("T", " ") if copia[:2] == "20" else "")


def agenda_hoy(w, copia):
    """Los conteos abiertos en el WMS, por edificio y tipo: {copia, abiertas: [{edificio, tipo, tareas, desde}]}."""
    grupos = {}
    for v in w["WMS_Conteos_Header"]:
        if not txt(v.get("ConteoID")) or txt(v.get("Estado")) in CERRADOS:
            continue
        ed = EDIF.get(txt(v.get("AlmacenID")), "sin")
        g = grupos.setdefault((ed, txt(v.get("TipoOrigen")) or "Sin tipo"), {"tareas": 0, "desde": "9999"})
        g["tareas"] += 1
        g["desde"] = min(g["desde"], txt(v.get("FechaCreacion"))[:10] or "9999")
    return {"copia": copia or None,
            "abiertas": [{"edificio": k[0], "tipo": k[1], "tareas": g["tareas"], "desde": g["desde"]} for k, g in sorted(grupos.items())]}


# ── La agenda de recepción con la lista de la TV ────────────────────────────

def _turnos():
    if str(TURNOS) not in sys.path:
        sys.path.insert(0, str(TURNOS))
    import citas as CITAS
    from estimador import duracion_turno
    from parametros import Parametros
    return CITAS, duracion_turno, Parametros


def hora_txt(v):
    """La hora de Logística: texto HH:MM[:SS] o una fecha con hora."""
    s = txt(v)
    if len(s) >= 16 and s[4] == "-":
        s = s[11:16]
    try:
        h, m = s[:5].split(":")
        return dt.time(int(h), int(m))
    except ValueError:
        return None


def ocs_abiertas(cur, lunes):
    """Las OC abiertas (y las que entraron desde el lunes, para los días pasados), por edificio. De mod.fct_oc."""
    out = []
    for r in cur.execute("""SELECT empresa, orden_id, fecha, proveedor_id, proveedor_nombre, sucursal_id, pendiente, primera_entrada FROM mod.fct_oc
                            WHERE fecha >= ? AND (pendiente = 1 OR primera_entrada >= ?)""", lunes - dt.timedelta(days=45), lunes).fetchall():
        ed = EDIF.get(str(r[5]))
        if not ed or not r[2]:
            continue
        fecha = r[2].date() if isinstance(r[2], dt.datetime) else r[2]
        entrada = r[7].date() if isinstance(r[7], dt.datetime) else r[7]
        out.append({"ed": ed, "orden": txt(r[1]), "fecha": fecha, "pid": str(r[3] if r[3] is not None else txt(r[4])),
                    "nombre": txt(r[4]), "pendiente": bool(r[6]), "entrada": entrada})
    return out


def proveedores_del_dia(ocs, ed, d, ventanas):
    """Lo que el WMS le habría mandado al servicio ese día (Turnos_Logica.js): por proveedor, sus OC dentro de la ventana."""
    prov = {}
    for o in ocs:
        if o["ed"] != ed or o["fecha"] > d or not (o["pendiente"] or (o["entrada"] and o["entrada"] >= d)):
            continue
        p = prov.setdefault(o["pid"], {"id": o["pid"], "nombre": o["nombre"], "esperadas": []})
        dias = (d - o["fecha"]).days
        ven = min(30.0, (ventanas.get("por_proveedor") or {}).get(o["pid"]) or ventanas.get("general") or 30.0)
        if dias <= ven:
            p["esperadas"].append({"orden": o["orden"], "fecha": o["fecha"].isoformat(), "dias": dias, "productos": [], "mas": 0})
    for p in prov.values():
        p["esperadas"].sort(key=lambda e: e["fecha"], reverse=True)
    return sorted(prov.values(), key=lambda p: p["nombre"])


def llegadas(filas, lunes, viernes, nombres):
    """Las llegadas de Logística como turnos: una por recepción, con el nombre del proveedor del SIC cuando se reconoce."""
    por_clave = {nombre_prov(n): n for n in nombres}
    por_prefijo = {}
    for k, n in por_clave.items():
        por_prefijo.setdefault(k[:12], n)
    out, vistos = collections.defaultdict(list), set()
    for r in filas:
        f = momento(r.get("Fecha Registro"))
        ed = EDIF.get(txt(r.get("Almacén")))
        if not f or not ed or not (lunes <= f.date() <= viernes):
            continue
        rec = txt(r.get("Conteo ID")) or txt(r.get("Referencia"))
        if rec and rec in vistos:                  # la misma recepción guardada dos veces es una sola llegada
            continue
        vistos.add(rec)
        h = hora_txt(r.get("Hora Llegada")) or f.time()
        if h.hour < 7 and f.hour >= 12:            # «1:00» escrito a las 13:29 es la 1 de la tarde
            h = h.replace(hour=h.hour + 12)
        k = nombre_prov(r.get("Proveedor"))
        nombre = por_clave.get(k) or por_prefijo.get(k[:12]) or txt(r.get("Proveedor"))
        out[(ed, f.date())].append({"proveedor_nombre": nombre, "llegada": dt.datetime.combine(f.date(), h).isoformat(), "estado_cola": "espera"})
    return out


def habil(d):
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def una_ficha_por_oc(dias, param, hoy, CITAS):
    """
    Opción C (03/12/2026, quien opera): en la semana, cada OC «por OC» sale una sola vez, en su día más probable (fecha de la
    OC + mediana del plazo, en día hábil), con su rango (la ventana de la TV). Si llegó un día del rango, sale ese día como
    «llegó»; «no vino» sale una sola vez, cuando el rango se acabó. La TV no cambia: sigue mostrándola cada día del rango.
    """
    fechas = [dt.date.fromisoformat(d["dia"]) for d in dias]
    grupos = collections.defaultdict(list)
    for i, d in enumerate(dias):
        for f in d["franjas"]:
            for e in f["esperados"]:
                if e["origen"] == "por_oc":
                    grupos[(e["proveedor"], e.get("orden"))].append((i, f, e))
    for (prov, _orden), xs in grupos.items():
        pl = ((CITAS._parametros_proveedor(param, prov) or {}).get("plazo") or {})
        i0, _f0, e0 = xs[0]
        emitida = fechas[i0] - dt.timedelta(days=int(e0.get("dias") or 0))
        lo = emitida + dt.timedelta(days=int(round(pl.get("P25") or 0)))
        hi = emitida + dt.timedelta(days=int(max(pl.get("P75") or 0, (pl.get("P25") or 0) + 1)))
        probable = habil(emitida + dt.timedelta(days=int(round(pl.get("mediana") or 0))))
        llego = [x for x in xs if x[2]["estado"] in YA]
        queda = llego[0] if llego else min(xs, key=lambda x: (abs((fechas[x[0]] - probable).days), x[0]))
        e = queda[2]
        if not llego:
            e["estado"] = "no_vino" if hi < hoy else "esperado"
        e.update(probable=probable.isoformat(), rango_desde=lo.isoformat(), rango_hasta=hi.isoformat())
        for x in xs:
            if x is not queda:
                x[1]["esperados"].remove(x[2])
    for d in dias:                                                     # la carga de cada franja, otra vez
        d["no_vinieron"] = 0
        for f in d["franjas"]:
            f["camiones"] = len(f["esperados"])
            f["llena"] = bool(f.get("capacidad") and f["camiones"] > f["capacidad"])
            d["no_vinieron"] += sum(1 for e in f["esperados"] if e["estado"] == "no_vino")
        d["esperados"] = sum(1 for f in d["franjas"] for e in f["esperados"] if e["origen"] != "sin_cita")


def corta(e):
    x = {k: e.get(k) for k in CAMPOS_TV if e.get(k) not in (None, "", [], False)}
    for k in ("hora", "hora_p25", "hora_p75"):
        if k in x:
            x[k] = round(float(x[k]), 2)
    return x


def agenda_tv(cur, filas_logistica, copia, ahora):
    """La semana (lunes a viernes) de cada almacén, como la arma la TV, con la opción C."""
    CITAS, duracion_turno, Parametros = _turnos()
    hoy = ahora.date()
    lunes = hoy - dt.timedelta(days=hoy.weekday())
    viernes = lunes + dt.timedelta(days=4)
    par = Parametros(TURNOS / "parametros")
    param, ventanas = par.citas(), par.ventanas()
    corte = momento(copia) or ahora
    vista = min(ahora, corte)                      # lo que llegó después de la copia no se ve: no marcar «no vino» antes de tiempo
    ocs = ocs_abiertas(cur, lunes)
    nombres = set(param.get("por_proveedor") or {}) | {o["nombre"] for o in ocs}
    lleg = llegadas(filas_logistica, lunes, viernes, nombres)
    feriados = set(par.almacenes().get("feriados") or [])
    salida = {}
    for ed in ALMACENES:
        dias = []
        duracion, _f = duracion_turno(par.duraciones(), None, None, ed)
        for i in range(5):
            d = lunes + dt.timedelta(days=i)
            if d.isoformat() in feriados:
                continue
            cfg = par.almacen(ed, d) or {}
            horario = {"almacen": ed, "apertura": cfg.get("apertura"), "cierre": cfg.get("cierre"), "capacidad": cfg.get("capacidad") or 1}
            pw = proveedores_del_dia(ocs, ed, d, ventanas)
            a = CITAS.agenda(d, vista, horario, param, pw, [], lleg.get((ed, d), []), duracion)
            for fr in a["franjas"]:
                fr["esperados"] = [corta(e) for e in fr["esperados"]]
            oc = CITAS.oc_emitidas(param, pw, tope=999) if d == hoy else []
            dias.append({"dia": d.isoformat(), "nombre": a["dia"], "franjas": a["franjas"], "esperados": a["esperados"], "sin_cita": a["sin_cita"],
                         "no_vinieron": a["no_vinieron"], "oc_abiertas": len(oc),
                         "oc_ya_deberian": sum(1 for o in oc if o.get("con_plazo") and o.get("hasta") == 0)})
        una_ficha_por_oc(dias, param, hoy, CITAS)
        ap = par.almacen(ed, hoy) or {}
        salida[ed] = {"apertura": str(ap.get("apertura") or "")[:5], "cierre": str(ap.get("cierre") or "")[:5], "muelles": ap.get("capacidad") or 1,
                      "duracion": round(duracion) if duracion else None, "dias": dias}
    return {"hoy": hoy.isoformat(), "lunes": lunes.isoformat(), "ahora": vista.strftime("%H:%M"), "copia_wms": copia or None,
            "citas_json": str(param.get("generado") or "")[:10], "edificios": salida}


# ── Ajustes cerrados sin firma (04/12/2026) ─────────────────────────────────
# Dirección, 04/12/2026: «La tabla de ajustes, solo para mirar … El título: «Ajustes cerrados sin firma · últimos 30 días».
# No «Ajustes por aprobar»: ya están cerrados y no esperan nada.» Hoy el WMS no tiene paso de aprobación: la diferencia se
# cierra «Cerrado con Ajuste» sin firma. Es la cuenta de la maqueta (rediseno/armar_recepcion.py, ajustes()), con la misma
# copia del WMS: los ajustes de los últimos 30 días que cerraron fuera de tolerancia, cómo se aprobarían con D4 y sus señales.
# El valor va en «monto»: el WMS se lo quita al nivel 3 por el nombre.

AJUSTES_DIAS = 30
TOL_PCT, TOL_UN, TOL_RD = 0.02, 0.5, 500.0          # se acepta hasta 2 % del stock (o media unidad) y RD$500
FIRMA_RD = 5000.0                                   # más de RD$5,000 firma además el Encargado de Sucursal (D4, 30/11)


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
        return x if x == x and abs(x) != float("inf") else None
    except (TypeError, ValueError):
        return None


def _tareas_conteo(w):
    T = {}
    for r in w["WMS_Conteos_Header"]:
        cid = txt(r.get("ConteoID"))
        if not cid:
            continue
        T[cid] = {"id": cid, "estado": txt(r.get("Estado")), "edif": EDIF.get(txt(r.get("AlmacenID")), "sin"), "padre": txt(r.get("ConteoPadreID")),
                  "usuario": txt(r.get("UsuarioAsignado")), "creado": momento(r.get("FechaCreacion")), "lineas": [], "hijos": []}
    for t in T.values():
        if t["padre"] in T:
            T[t["padre"]]["hijos"].append(t["id"])
    for r in w["WMS_Conteos_Detalle"]:
        t = T.get(txt(r.get("ConteoID")))
        if not t:
            continue
        stock, dif, costo = _num(r.get("Stock_Snapshot")), _num(r.get("Diferencia")), _num(r.get("Costo_Snapshot")) or 0.0
        if stock is None or dif is None:
            continue
        val = dif * costo
        if abs(dif) > 1e6 or abs(val) > 1e7:            # las líneas imposibles (errores de digitación) no entran
            continue
        t["lineas"].append({"art": txt(r.get("ArticuloID")), "nombre": txt(r.get("Descripcion")), "umb": txt(r.get("UMB_Principal")).lower(),
                            "dif": dif, "val": val, "dentro": abs(dif) <= max(TOL_PCT * abs(stock), TOL_UN) and abs(val) <= TOL_RD})
    return T


def _cadena(T, t):
    """Las tareas de la cadena, de la primera (la que contó) a esta."""
    out, x, vistos = [], t, set()
    while x and x["id"] not in vistos:
        vistos.add(x["id"])
        out.append(x)
        x = T.get(x["padre"])
    return list(reversed(out))


def ajustes(w, copia, hoy):
    """{copia, dias, filas: [...]}: una fila por artículo fuera de tolerancia de cada conteo «Cerrado con Ajuste» de los
    últimos AJUSTES_DIAS días (la última tarea de su cadena). Usuarios por número."""
    T = _tareas_conteo(w)
    filas = []
    for t in T.values():
        if t["estado"] != "Cerrado con Ajuste" or t["hijos"] or not t["creado"] or t["creado"].date() < hoy - dt.timedelta(days=AJUSTES_DIAS):
            continue
        cad = _cadena(T, t)
        conto, recontaron = cad[0]["usuario"], [x["usuario"] for x in cad[1:]]
        for l in t["lineas"]:
            if l["dentro"]:
                continue
            filas.append({"id": t["id"] + "|" + l["art"], "conteo": t["id"], "art": l["art"], "nombre": l["nombre"], "umb": l["umb"],
                          "edificio": t["edif"], "dif": round(l["dif"], 3), "monto": round(l["val"]),
                          "conto": conto, "reconto": recontaron[-1] if recontaron else "", "recuentos": len(recontaron),
                          "mismo": bool(recontaron) and recontaron[-1] == conto,
                          "firma": "sucursal" if abs(l["val"]) > FIRMA_RD else "almacen",
                          "desde": t["creado"].strftime("%Y-%m-%d %H:%M")})
    # Dos señales para quien revisa: el espejo (mismo conteo, otro artículo, el mismo dinero al revés: ¿códigos cruzados?) y
    # el repetido (mismo artículo y misma diferencia en otro conteo del mismo día: ¿contado dos veces?).
    for f in filas:
        e = next((g for g in filas if g is not f and g["conteo"] == f["conteo"] and g["art"] != f["art"] and f["monto"] * g["monto"] < 0
                  and abs(f["monto"] + g["monto"]) <= 0.1 * abs(f["monto"])), None)
        f["espejo"] = e["art"] if e else ""
        f["repetido"] = next((g["conteo"] for g in filas if g is not f and g["conteo"] != f["conteo"] and g["art"] == f["art"]
                              and g["edificio"] == f["edificio"] and abs(g["dif"] - f["dif"]) < 1e-6 and g["desde"][:10] == f["desde"][:10]), "")
    filas.sort(key=lambda f: (-abs(f["monto"]), f["id"]))
    return {"copia": copia or None, "dias": AJUSTES_DIAS, "filas": filas}


# ── Todo junto ──────────────────────────────────────────────────────────────

def armar(cur, casos, ahora, llave_sql, series_ruta=None, guardar_ciclicos=False):
    """
    Pone el código corto en cada caso (en el lugar) y devuelve lo de más: {series, sensibles, agenda_hoy, agenda_tv,
    ajustes, ciclicos, extra_notas}. Lo que falla queda en None, con su nota; nunca lanza.
    guardar_ciclicos: m2_ciclicos.del_dia; True solo en la publicación de verdad (mando.main), que fija la lista del día.
    """
    out = {"series": None, "sensibles": None, "agenda_hoy": None, "agenda_tv": None, "ajustes": None, "ciclicos": None, "extra_notas": {}}
    t0 = time.time()

    def nota(parte, e):
        out["extra_notas"][parte] = ("%s: %s" % (type(e).__name__, e))[:200]

    try:
        mapa = codigos(cur, llave_sql)
        for c in casos:
            c["codigo"] = codigo_de(c["id"], mapa)
    except Exception as e:      # noqa: BLE001
        nota("codigos", e)
    try:
        out["series"], out["sensibles"] = series(series_ruta)
    except Exception as e:      # noqa: BLE001
        nota("series", e)
    w, copia = None, ""
    try:
        w, copia = copia_wms(("WMS_Conteos_Header", "WMS_Conteos_Detalle", "WMS_Logistica_Historial"))
    except Exception as e:      # noqa: BLE001
        nota("copia_wms", e)
    if w is not None:
        try:
            out["agenda_hoy"] = agenda_hoy(w, copia)
        except Exception as e:  # noqa: BLE001
            nota("agenda_hoy", e)
        try:
            out["ajustes"] = ajustes(w, copia, ahora.date())
        except Exception as e:  # noqa: BLE001
            nota("ajustes", e)
        try:
            out["agenda_tv"] = agenda_tv(cur, w["WMS_Logistica_Historial"], copia, ahora)
        except Exception as e:  # noqa: BLE001
            nota("agenda_tv", e)
    try:
        import m2_ciclicos as CI       # M2, pieza 4.8: solo la base del cierre; sin los sensibles va sin ellos
        out["ciclicos"] = CI.del_dia(cur, ahora, out["sensibles"] or [], guardar=guardar_ciclicos)
    except Exception as e:      # noqa: BLE001
        nota("ciclicos", e)
    out["extra_notas"]["segundos"] = round(time.time() - t0, 1)
    return out
