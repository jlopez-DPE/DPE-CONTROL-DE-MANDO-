"""
armar_agenda_tv.py - La agenda de «Recepción y conteos» con el mismo cálculo que la TV de turnos: una lista, dos pantallas.

La TV del almacén (turnos/plantillas/pantalla.html) arma su lista de camiones con turnos/citas.py. La primera maqueta de la
agenda (armar_recepcion.py) la armaba por su cuenta y con otras reglas. Aquí la agenda de la semana sale de citas.agenda(),
día por día y almacén por almacén, con lo mismo que la TV recibe:
  - turnos/parametros: citas.json (costumbre y plazo de cada proveedor), almacenes.json y aperturas.json (horario y muelles),
    duraciones.json (lo que dura una descarga) y llegadas.json (hasta cuántos días una OC abierta es llegada probable);
  - las OC abiertas, como las manda el WMS (Turnos_Logica.js turnosArmarProveedores_): de la base del cierre (mod.fct_oc),
    de los últimos 30 días y dentro de la ventana P90 del proveedor; para los días ya pasados, también las que entraron después;
  - las llegadas: mientras el servicio de turnos siga en pausa no hay QR, así que salen de Logística del WMS (la copia).
No escribe en ninguna base ni en turnos/parametros. Sale datos_agenda_tv.js (git-ignorado), que lee recepcion.html.

Uso: cierre_semanal/.venv/Scripts/python.exe planificacion/centro-de-mando/rediseno/armar_agenda_tv.py
"""
import collections
import copy
import datetime as dt
import io
import json
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import armar_recepcion as AR  # noqa: E402

TURNOS = AR.RAIZ / "turnos"
sys.path.insert(0, str(TURNOS))
import citas as CITAS  # noqa: E402
from estimador import duracion_turno  # noqa: E402
from parametros import Parametros  # noqa: E402

CAMPOS = ("proveedor", "origen", "estado", "hora", "hora_p25", "hora_p75", "hora_llegada", "orden", "dias", "plazo", "frecuencia", "fuera_de_franja",
          "probable", "rango_desde", "rango_hasta")


def hora_txt(v):
    """La hora de Logística: texto HH:MM[:SS] o una fecha con hora."""
    s = AR.txt(v)
    if len(s) >= 16 and s[4] == "-":
        s = s[11:16]
    try:
        h, m = s[:5].split(":")
        return dt.time(int(h), int(m))
    except ValueError:
        return None


def ocs_abiertas(cur, lunes):
    """Las OC abiertas (y las que entraron desde el lunes, para los días pasados), por edificio."""
    out = []
    for r in cur.execute("""SELECT empresa, orden_id, fecha, proveedor_id, proveedor_nombre, sucursal_id, pendiente, primera_entrada FROM mod.fct_oc
                            WHERE fecha >= ? AND (pendiente = 1 OR primera_entrada >= ?)""", lunes - dt.timedelta(days=45), lunes).fetchall():
        ed = AR.EDIF.get(str(r[5]))
        if not ed or not r[2]:
            continue
        out.append({"ed": ed, "orden": AR.txt(r[1]), "fecha": r[2], "pid": str(r[3] if r[3] is not None else AR.txt(r[4])),
                    "nombre": AR.txt(r[4]), "pendiente": bool(r[6]), "entrada": r[7]})
    return out


def proveedores_del_dia(ocs, ed, d, ventanas):
    """Lo que el WMS le habría mandado al servicio ese día: por proveedor, sus OC recientes dentro de la ventana."""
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


def llegadas(w, lunes, viernes, nombres):
    """Las llegadas de Logística como turnos de mentira: el nombre del proveedor llevado al del SIC cuando se reconoce."""
    por_clave = {AR.nombre_prov(n): n for n in nombres}
    por_prefijo = {}
    for k, n in por_clave.items():
        por_prefijo.setdefault(k[:12], n)
    out, vistos = collections.defaultdict(list), set()
    for r in w["WMS_Logistica_Historial"]:
        f = AR.momento(r.get("Fecha Registro"))
        ed = AR.EDIF.get(AR.txt(r.get("Almacén")))
        if not f or not ed or not (lunes <= f.date() <= viernes):
            continue
        rec = AR.txt(r.get("Conteo ID")) or AR.txt(r.get("Referencia"))
        if rec and rec in vistos:                  # la misma recepción guardada dos veces es una sola llegada
            continue
        vistos.add(rec)
        h = hora_txt(r.get("Hora Llegada")) or f.time()
        if h.hour < 7 and f.hour >= 12:            # «1:00» escrito a las 13:29 es la 1 de la tarde
            h = h.replace(hour=h.hour + 12)
        k = AR.nombre_prov(r.get("Proveedor"))
        nombre = por_clave.get(k) or por_prefijo.get(k[:12]) or AR.txt(r.get("Proveedor"))
        out[(ed, f.date())].append({"proveedor_nombre": nombre, "llegada": dt.datetime.combine(f.date(), h).isoformat(), "estado_cola": "espera"})
    return out


YA = {"llego", "en_atencion", "atendido", "salio"}


def habil(d):
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def una_ficha_por_oc(dias, param, hoy):
    """
    Opción C (03/12, quien opera): en la semana, cada OC «por OC» sale una sola vez, en su día más probable (fecha de la OC
    + mediana del plazo), con su rango (lo más rápido y lo más lento que suele tardar: la ventana de la TV). Si llegó un día
    del rango, sale ese día como «llegó»; «no vino» sale una sola vez, cuando el rango ya se acabó. La TV no cambia: sigue
    mostrándola «probable hoy» cada día del rango. Los datos son los mismos; cambia el dibujo de la semana.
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
            e["estado"] = "no_vino" if hi < hoy else "esperado"      # «no vino» una sola vez: con el rango acabado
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
    x = {k: e.get(k) for k in CAMPOS if e.get(k) not in (None, "", [], False)}
    for k in ("hora", "hora_p25", "hora_p75"):
        if k in x:
            x[k] = round(float(x[k]), 2)
    return x


def antes(hoy):
    """La lista de la primera maqueta (datos_recepcion.js), para decir en cuánto cambia."""
    try:
        d = json.loads((AQUI / "datos_recepcion.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";"))
    except (OSError, ValueError, IndexError):
        return {}
    out = {}
    for ed, e in (d.get("agenda") or {}).get("edificios", {}).items():
        out[ed] = {"citas": sum(1 for x in e["dias"] for i in x["items"] if i["estado"] != "sin_cita"),
                   "sin_cita": sum(1 for x in e["dias"] for i in x["items"] if i["estado"] == "sin_cita"),
                   "hoy": sum(1 for x in e["dias"] if x["dia"] == hoy.isoformat() for i in x["items"] if i["estado"] != "sin_cita")}
    return out


def main():
    hoy = dt.date.today()
    lunes = hoy - dt.timedelta(days=hoy.weekday())
    viernes = lunes + dt.timedelta(days=4)
    par = Parametros(TURNOS / "parametros")
    param, ventanas = par.citas(), par.ventanas()
    w, copia = AR.copia_wms()
    corte = AR.momento(copia) or dt.datetime.now()
    ahora = min(dt.datetime.now(), corte)          # lo que llegó después de la copia no se ve: no marcar «no vino» antes de tiempo

    import base as B
    for _ in range(40):                            # la base del cierre, fuera de los pulsos
        if not (AR.CIERRE / "logs" / "ciclo.lock").exists():
            break
        time.sleep(15)
    else:
        sys.exit("el cierre tiene el candado: probar en unos minutos")
    with B.conexion() as cn:
        ocs = ocs_abiertas(cn.cursor(), lunes)

    nombres = set(param.get("por_proveedor") or {}) | {o["nombre"] for o in ocs}
    lleg = llegadas(w, lunes, viernes, nombres)
    feriados = set(par.almacenes().get("feriados") or [])
    salida = {}
    for ed in AR.ALMACENES:
        dias = []
        for i in range(5):
            d = lunes + dt.timedelta(days=i)
            if d.isoformat() in feriados:
                continue
            cfg = par.almacen(ed, d) or {}
            horario = {"almacen": ed, "apertura": cfg.get("apertura"), "cierre": cfg.get("cierre"), "capacidad": cfg.get("capacidad") or 1}
            duracion, _f = duracion_turno(par.duraciones(), None, None, ed)
            pw = proveedores_del_dia(ocs, ed, d, ventanas)
            a = CITAS.agenda(d, ahora, horario, param, pw, [], lleg.get((ed, d), []), duracion)
            for fr in a["franjas"]:
                fr["esperados"] = [corta(e) for e in fr["esperados"]]
            oc = CITAS.oc_emitidas(param, pw, tope=999) if d == hoy else []
            dias.append({"dia": d.isoformat(), "nombre": a["dia"], "franjas": a["franjas"], "esperados": a["esperados"], "sin_cita": a["sin_cita"],
                         "no_vinieron": a["no_vinieron"], "oc_abiertas": len(oc), "oc_ya_deberian": sum(1 for o in oc if o.get("con_plazo") and o.get("hasta") == 0),
                         # lo que la TV pinta en «OC emitidas · posible llegada» (8, como la TV), para la foto de la TV
                         "oc_tv": [{k: o.get(k) for k in ("proveedor", "orden", "dias", "con_plazo", "desde", "hasta")} for o in oc[:8]]})
        i_hoy = next((i for i, x in enumerate(dias) if x["dia"] == hoy.isoformat()), None)
        tv_hoy = copy.deepcopy(dias[i_hoy]["franjas"]) if i_hoy is not None else []          # lo que pinta la TV hoy, tal cual
        tv_manana = copy.deepcopy(dias[i_hoy + 1]["franjas"]) if i_hoy is not None and i_hoy + 1 < len(dias) else []
        una_ficha_por_oc(dias, param, hoy)
        ap = par.almacen(ed, hoy) or {}
        salida[ed] = {"apertura": str(ap.get("apertura") or "")[:5], "cierre": str(ap.get("cierre") or "")[:5], "muelles": ap.get("capacidad") or 1,
                      "duracion": round(duracion) if duracion else None, "dias": dias, "tv_hoy": tv_hoy, "tv_manana": tv_manana}
    datos = {"armado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "copia_wms": copia, "hoy": hoy.isoformat(), "lunes": lunes.isoformat(),
             "ahora": ahora.strftime("%H:%M"), "citas_json": str(param.get("generado") or "")[:10], "edificios": salida, "antes": antes(hoy)}
    io.open(AQUI / "datos_agenda_tv.js", "w", encoding="utf-8").write("window.AGENDA_TV = " + json.dumps(datos, ensure_ascii=False, default=str) + ";\n")
    for ed, e in salida.items():
        print("%s · %s–%s · %s muelle(s) · descarga %s min · " % (ed, e["apertura"], e["cierre"], e["muelles"], e["duracion"]) +
              " | ".join("%s: %d esperados, %d sin cita, %d no vino, %s" % (x["dia"][5:], x["esperados"], x["sin_cita"], x["no_vinieron"],
                         "/".join("%d de %s" % (f["camiones"], f.get("capacidad")) for f in x["franjas"])) for x in e["dias"]))
    print("antes:", datos["antes"], "· copia", copia, "· citas.json", datos["citas_json"])


if __name__ == "__main__":
    main()
