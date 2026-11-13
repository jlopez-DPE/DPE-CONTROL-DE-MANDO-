# -*- coding: utf-8 -*-
"""
citas.py - Las citas por proveedor para la pantalla de la TV (C1, propuesta del 28/10/2026). Reglas puras.

Una cita es proveedor + almacén + día + franja horaria, con un origen:
  - acordada: Compras la registró (C2; aquí ya se acepta la lista, vacía en C1);
  - por OC: proveedores con plazo real (la OC se hace antes de que llegue la mercancía): la fecha de la OC
    más su plazo (P25–P75 de días OC → entrada en el ERP) cae hoy;
  - habitual: el patrón del historial del ERP: el proveedor entra ese día de semana en al menos 1 de cada 3
    semanas, en su franja de siempre (P25–P75 de la hora a la que se crea la recepción).
La cumple el turno del QR: llegó hh:mm (fuera de su franja si llegó en otra), en atención, salió; si la franja
cierra sin turno, «no vino». Un turno sin cita aparece en la franja en que llegó.

    parametros_desde(oc, recepciones, hoy)      -> lo que va en turnos/parametros/citas.json (el SIC leído en filas)
    franjas_de(apertura, cierre, horas=2)       -> [(desde, hasta, etiqueta)]; la última es «después del cierre»
    agenda(fecha, ahora, horario, param, proveedores_wms, acordadas, turnos, duracion_min) -> la agenda del día
    manana(fecha, param, proveedores_wms, acordadas, almacen) -> lo esperado mañana (resumen)

Lo prueba turnos/banco_citas.py. `python turnos/citas.py` regenera citas.json leyendo el SIC (solo SELECT).
"""
import json
import re
import statistics
from datetime import date, datetime, time, timedelta
from pathlib import Path

DIAS = ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]
NOMBRE_DIA = {"lun": "lunes", "mar": "martes", "mie": "miércoles", "jue": "jueves", "vie": "viernes", "sab": "sábado", "dom": "domingo"}
EXCLUIR_PROVEEDORES = ("OPTIMAR", "D PLASTICOS EDISON")
POR_OMISION = {"franja_horas": 2, "frecuencia_habitual": 0.33, "muestra_minima": 5, "plazo_real_dias": 2, "semanas": 52}
ORIGEN_ORDEN = {"en_camino": -1, "acordada": 0, "por_oc": 1, "habitual": 2, "sin_cita": 3}


def _nombre(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().upper()


def _fecha(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v)
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _momento(v):
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None


def _percentil(valores, p):
    v = sorted(x for x in valores if x is not None)
    if not v:
        return None
    k = (len(v) - 1) * p
    i = int(k)
    if i + 1 < len(v):
        return round(v[i] + (v[i + 1] - v[i]) * (k - i), 2)
    return round(float(v[i]), 2)


def _hhmm(h):
    return "%02d:%02d" % (int(h), int(round((h - int(h)) * 60)))


# ── los parámetros (citas.json) desde el historial del ERP ──────────────────
def parametros_desde(oc, recepciones, hoy, reglas=None):
    """
    oc: filas {OrdenID, Fecha, ProveedorID, Nombre, SucursalID, Estado}; recepciones: filas {RecepcionID, Fecha, MODIFICADO, OrdenID,
    ProveedorID, Nombre, SucursalID, Estado} (solo Completa). Devuelve el diccionario de citas.json.
    """
    r = dict(POR_OMISION, **(reglas or {}))
    desde = hoy - timedelta(weeks=r["semanas"])
    semanas_ventana = r["semanas"]
    por = {}

    # 1. el día de semana y la hora a la que entra cada proveedor en cada almacén (la hora solo vale si la recepción se creó el día de su fecha)
    semanas_dia, horas, entradas = {}, {}, {}
    for f in recepciones:
        if (f.get("Estado") or "Completa") != "Completa":
            continue
        fecha = _fecha(f.get("Fecha"))
        if not fecha or fecha < desde:
            continue
        nombre = re.sub(r"\s+", " ", str(f.get("Nombre") or "")).strip() or ("ID " + str(f.get("ProveedorID")))
        if any(x in nombre.upper() for x in EXCLUIR_PROVEEDORES):
            continue
        alm = str(f.get("SucursalID") or "")
        k = (nombre, alm)
        entradas[k] = entradas.get(k, 0) + 1
        semanas_dia.setdefault(k, {}).setdefault(DIAS[fecha.weekday()], set()).add(fecha.isocalendar()[1] + 100 * fecha.isocalendar()[0])
        m = _momento(f.get("MODIFICADO"))
        if m and m.date() == fecha:
            horas.setdefault(k, []).append(m.hour + m.minute / 60.0)
        por.setdefault(nombre, {"id": f.get("ProveedorID"), "almacenes": {}, "plazo": {}})
    for (nombre, alm), n in entradas.items():
        dias = {d: round(len(semanas) / float(semanas_ventana), 2) for d, semanas in semanas_dia[(nombre, alm)].items()}
        hs = horas.get((nombre, alm), [])
        por[nombre]["almacenes"][alm] = {"entradas": n, "semanas": semanas_ventana, "dias": dias,
                                         "habituales": sorted([d for d, fr in dias.items() if fr >= r["frecuencia_habitual"]], key=DIAS.index) if n >= r["muestra_minima"] else [],
                                         "hora_p25": _percentil(hs, 0.25), "hora_mediana": _percentil(hs, 0.5), "hora_p75": _percentil(hs, 0.75), "con_hora": len(hs)}

    # 2. el plazo real: días de la fecha de la OC a su primera entrada en el ERP
    primera = {}
    for f in recepciones:
        if (f.get("Estado") or "Completa") != "Completa" or not f.get("OrdenID"):
            continue
        fecha = _fecha(f.get("Fecha"))
        o = str(f["OrdenID"])
        if fecha and (o not in primera or fecha < primera[o]):
            primera[o] = fecha
    plazos = {}
    for f in oc:
        if (f.get("Estado") or "") in ("Cancelada", "Anulada"):
            continue
        fecha = _fecha(f.get("Fecha"))
        if not fecha or fecha < desde:
            continue
        nombre = re.sub(r"\s+", " ", str(f.get("Nombre") or "")).strip() or ("ID " + str(f.get("ProveedorID")))
        if any(x in nombre.upper() for x in EXCLUIR_PROVEEDORES):
            continue
        ent = primera.get(str(f.get("OrdenID")))
        if ent is None or ent < fecha:
            continue
        plazos.setdefault(nombre, []).append((ent - fecha).days)
        por.setdefault(nombre, {"id": f.get("ProveedorID"), "almacenes": {}, "plazo": {}})
    for nombre, d in plazos.items():
        med = _percentil(d, 0.5)
        por[nombre]["plazo"] = {"n": len(d), "mediana": med, "P25": _percentil(d, 0.25), "P75": _percentil(d, 0.75), "P90": _percentil(d, 0.9),
                                "con_plazo": bool(len(d) >= r["muestra_minima"] and med is not None and med >= r["plazo_real_dias"])}
    return {"generado": hoy.isoformat(), "desde": desde.isoformat(), "fuente": "citas.py: TsupRecepcionMercancias (Completa) y TsupOrdenesCompras del SIC, solo lectura",
            "reglas": {k: r[k] for k in ("franja_horas", "frecuencia_habitual", "muestra_minima", "plazo_real_dias", "semanas")},
            "por_proveedor": dict(sorted(por.items()))}


# ── las franjas del día ──────────────────────────────────────────────────────
def franjas_de(apertura, cierre, horas=2):
    """[(desde, hasta, etiqueta)] en horas decimales desde la apertura hasta el cierre, y una última abierta «después del cierre»."""
    a = apertura.hour + apertura.minute / 60.0 if isinstance(apertura, time) else float(apertura or 8)
    c = cierre.hour + cierre.minute / 60.0 if isinstance(cierre, time) else float(cierre or 17)
    out, h = [], a
    while h < c - 1e-9:
        fin = min(h + horas, c)
        out.append((h, fin, "%s–%s" % (_hhmm(h), _hhmm(fin))))
        h = fin
    out.append((c, None, "después de las %s" % _hhmm(c)))
    return out


def _franja_de_hora(franjas, h):
    if h is None:
        return None
    for i, (d, f, _e) in enumerate(franjas):
        if f is None or h < f:
            return i if (h >= d or i == 0) else i
    return len(franjas) - 1


def _parametros_proveedor(param, nombre):
    buscado = _nombre(nombre)
    for n, p in (param.get("por_proveedor") or {}).items():
        if _nombre(n) == buscado:
            return p
    return None


# ── la agenda del día ───────────────────────────────────────────────────────
def _hora_de(v):
    m = _momento(v)
    return (m.hour + m.minute / 60.0) if m else None


def esperados_del_dia(fecha, almacen, param, proveedores_wms, acordadas, viajes=None):
    """Quién se espera ese día en ese almacén, con su origen y la hora habitual. Sin estados todavía."""
    reglas = dict(POR_OMISION, **(param.get("reglas") or {}))
    out = {}
    # C2 (corte 3): el aviso «voy de camino» del chofer manda sobre todo lo demás; un viaje cancelado no cuenta
    for v in viajes or []:
        if v.get("estado") == "cancelado" or str(v.get("almacen")) != str(almacen):
            continue
        k = _nombre(v.get("proveedor_nombre"))
        ocs = v.get("ocs") or []
        primera = (ocs[0].get("productos") if ocs else None) or {}
        if isinstance(primera, list):
            primera = {"productos": primera, "mas": 0}
        hora = _hora_de(v.get("llegada_estimada")) if v.get("llegada_estimada") else None
        if hora is None and v.get("avisado_en"):
            hora = (_hora_de(v["avisado_en"]) or 0) + 1.0
        detalle = []                                                    # 02/11: cada OC del viaje con sus productos, para la ventana del detalle de la TV
        for o in ocs:
            pr = o.get("productos") or {}
            if isinstance(pr, list):
                pr = {"productos": pr, "mas": 0}
            detalle.append({"orden": o.get("orden_id"), "productos": pr.get("productos") or [], "mas": pr.get("mas") or 0})
        out[k] = {"proveedor": v.get("proveedor_nombre") or "", "origen": "en_camino", "hora": hora, "viaje_id": v.get("viaje_id"), "viaje_estado": v.get("estado"),
                  "avisado_hora": _momento(v["avisado_en"]).strftime("%H:%M") if v.get("avisado_en") else "", "llegada_hora": _hhmm(hora) if hora is not None and v.get("llegada_estimada") else None,
                  "distancia_km": v.get("distancia_km"), "ordenes": [o.get("orden_id") for o in ocs], "orden": ocs[0].get("orden_id") if ocs else None,
                  "productos": primera.get("productos") or [], "mas": (primera.get("mas") or 0) + max(0, len(ocs) - 1), "ocs_detalle": detalle}
    for a in acordadas or []:
        if str(a.get("almacen")) == str(almacen) and _fecha(a.get("fecha")) == fecha:
            k = _nombre(a.get("proveedor"))
            out[k] = {"proveedor": a.get("proveedor"), "origen": "acordada", "hora": a.get("hora"), "franja_texto": a.get("franja") or "", "nota": a.get("nota") or "", "productos": [], "mas": 0, "orden": None}
    dia = DIAS[fecha.weekday()]
    for nombre, p in (param.get("por_proveedor") or {}).items():
        pa = (p.get("almacenes") or {}).get(str(almacen))
        if not pa or dia not in (pa.get("habituales") or []):
            continue
        k = _nombre(nombre)
        if k in out:
            continue
        out[k] = {"proveedor": nombre, "origen": "habitual", "hora": pa.get("hora_mediana"), "hora_p25": pa.get("hora_p25"), "hora_p75": pa.get("hora_p75"),
                  "frecuencia": (pa.get("dias") or {}).get(dia), "productos": [], "mas": 0, "orden": None}
    for pw in proveedores_wms or []:
        nombre = pw.get("nombre") or ""
        k = _nombre(nombre)
        p = _parametros_proveedor(param, nombre) or {}
        plazo = p.get("plazo") or {}
        esperadas = pw.get("esperadas") or []
        if isinstance(esperadas, str):
            try:
                esperadas = json.loads(esperadas)
            except ValueError:
                esperadas = []
        if plazo.get("con_plazo") and k not in out:
            lo, hi = plazo.get("P25"), plazo.get("P75")
            for e in esperadas:
                edad = e.get("dias")
                if edad is not None and lo is not None and hi is not None and lo <= float(edad) <= max(float(hi), float(lo) + 1):
                    pa = (p.get("almacenes") or {}).get(str(almacen)) or {}
                    out[k] = {"proveedor": nombre, "origen": "por_oc", "hora": pa.get("hora_mediana"), "orden": e.get("orden"), "dias": edad,
                              "plazo": plazo.get("mediana"), "productos": e.get("productos") or [], "mas": e.get("mas") or 0}
                    break
        if k in out and not out[k]["productos"] and esperadas:
            e = esperadas[0]
            out[k].update(productos=e.get("productos") or [], mas=e.get("mas") or 0, orden=out[k].get("orden") or e.get("orden"))
        if k in out and esperadas and not out[k].get("ocs_detalle"):    # 02/11: todas las OC abiertas del proveedor, para la ventana del detalle de la TV
            out[k]["ocs_detalle"] = [{"orden": e.get("orden"), "fecha": e.get("fecha"), "dias": e.get("dias"), "productos": e.get("productos") or [], "mas": e.get("mas") or 0} for e in esperadas]
    return list(out.values())


def _estado_turno(t, franja, franjas):
    """El estado de un esperado según su turno del QR: llegó / en atención / salió, y si llegó fuera de su franja."""
    ll = _momento(t.get("llegada"))
    h = (ll.hour + ll.minute / 60.0) if ll else None
    estado_cola = t.get("estado_cola") or t.get("estado") or ""
    if estado_cola == "atencion":
        estado = "en_atencion"
    elif estado_cola == "atendido":
        estado = "salio" if t.get("salida") else "atendido"
    elif estado_cola in ("rechazado", "cancelado"):
        estado = estado_cola
    else:
        estado = "llego"
    fuera = franja is not None and h is not None and _franja_de_hora(franjas, h) != franja
    return {"estado": estado, "hora_llegada": ll.strftime("%H:%M") if ll else "", "numero": t.get("numero"), "fuera_de_franja": bool(fuera),
            "franja_llegada": _franja_de_hora(franjas, h)}


def agenda(fecha, ahora, horario, param, proveedores_wms=None, acordadas=None, turnos=None, duracion_min=None, viajes=None):
    """
    La agenda del día para la TV: las franjas del horario del almacén con sus esperados y el estado de cada uno
    por los turnos del QR, la carga de cada franja y lo que llegó sin cita.
    horario: {apertura: time, cierre: time, capacidad: n}. ahora: datetime con la hora actual (para «no vino»).
    """
    reglas = dict(POR_OMISION, **((param or {}).get("reglas") or {}))
    almacen = horario.get("almacen") or ""
    franjas = franjas_de(horario.get("apertura") or time(8, 0), horario.get("cierre") or time(17, 0), reglas["franja_horas"])
    esperados = esperados_del_dia(fecha, almacen, param or {}, proveedores_wms, acordadas, viajes)
    turnos = [t for t in (turnos or []) if (t.get("estado_cola") or t.get("estado")) not in ("cancelado",)]
    por_prov = {}
    for t in turnos:
        por_prov.setdefault(_nombre(t.get("proveedor_nombre") or t.get("empresa_texto")), []).append(t)
    h_ahora = ahora.hour + ahora.minute / 60.0 if ahora and ahora.date() == fecha else (24.0 if ahora and ahora.date() > fecha else -1.0)
    filas = [{"desde": _hhmm(d), "hasta": _hhmm(f) if f is not None else None, "etiqueta": e, "esperados": [], "camiones": 0} for d, f, e in franjas]
    vistos = set()
    for esp in esperados:
        i = _franja_de_hora(franjas, esp.get("hora")) if esp.get("hora") is not None else len(franjas) // 2
        k = _nombre(esp["proveedor"])
        fila = dict(esp, franja=i, estado="esperado", hora_llegada="", fuera_de_franja=False, numero=None)
        ts = por_prov.get(k) or []
        if ts:
            vistos.add(k)
            t = sorted(ts, key=lambda x: str(x.get("llegada") or ""))[0]
            fila.update(_estado_turno(t, i, franjas))
            if fila["fuera_de_franja"] and fila["franja_llegada"] is not None:
                i = fila["franja_llegada"]
                fila["franja"] = i
        elif esp.get("viaje_estado") == "vencido" or (franjas[i][1] is not None and h_ahora >= franjas[i][1]):
            fila["estado"] = "no_vino"           # la franja cerró sin turno, o el aviso «voy de camino» venció
        fila.pop("franja_llegada", None)
        filas[i]["esperados"].append(fila)
    sin_cita = []
    for k, ts in por_prov.items():
        if k in vistos:
            continue
        for t in sorted(ts, key=lambda x: str(x.get("llegada") or "")):
            est = _estado_turno(t, None, franjas)
            i = est.pop("franja_llegada")
            if i is None:
                continue
            fila = {"proveedor": t.get("proveedor_nombre") or t.get("empresa_texto") or "sin proveedor", "origen": "sin_cita", "hora": None, "productos": [], "mas": 0, "orden": None, "franja": i}
            fila.update(est)
            filas[i]["esperados"].append(fila)
            sin_cita.append(fila)
    capacidad_muelles = int(horario.get("capacidad") or 1)
    for fila, (d, f, _e) in zip(filas, franjas):
        fila["esperados"].sort(key=lambda x: (ORIGEN_ORDEN.get(x["origen"], 9), x.get("hora_llegada") or "", x["proveedor"]))
        fila["camiones"] = len(fila["esperados"])
        if f is not None and duracion_min:
            fila["capacidad"] = max(1, int((f - d) * 60 // float(duracion_min)) * capacidad_muelles)
            fila["llena"] = fila["camiones"] > fila["capacidad"]
        else:
            fila["capacidad"], fila["llena"] = None, False
        fila["actual"] = bool(h_ahora >= d and (f is None or h_ahora < f))
    return {"fecha": fecha.isoformat(), "dia": NOMBRE_DIA[DIAS[fecha.weekday()]], "franjas": filas, "esperados": sum(1 for x in esperados),
            "sin_cita": len(sin_cita), "no_vinieron": sum(1 for fr in filas for x in fr["esperados"] if x["estado"] == "no_vino")}


def oc_emitidas(param, proveedores_wms, tope=8):
    """
    C2: las OC abiertas que mandó el WMS, para la TV: con plazo real, «posible llegada en X–Y días» (P25–P75 del proveedor
    menos la edad de la OC); sin plazo, «sin plazo conocido». Primero las que tienen plazo, después las más nuevas.
    """
    out = []
    for pw in proveedores_wms or []:
        esperadas = pw.get("esperadas") or []
        if isinstance(esperadas, str):
            try:
                esperadas = json.loads(esperadas)
            except ValueError:
                esperadas = []
        plazo = ((_parametros_proveedor(param or {}, pw.get("nombre")) or {}).get("plazo") or {})
        for e in esperadas:
            edad = float(e.get("dias") or 0)
            fila = {"proveedor": pw.get("nombre") or "", "orden": e.get("orden"), "dias": int(edad), "productos": (e.get("productos") or [])[:2], "mas": e.get("mas") or 0}
            if plazo.get("con_plazo") and plazo.get("P25") is not None and plazo.get("P75") is not None:
                fila.update(con_plazo=True, desde=max(0, int(round(float(plazo["P25"]) - edad))), hasta=max(0, int(round(float(plazo["P75"]) - edad))))
            else:
                fila.update(con_plazo=False, desde=None, hasta=None)
            out.append(fila)
    out.sort(key=lambda x: (not x["con_plazo"], x["hasta"] if x["hasta"] is not None else 999, -x["dias"], x["proveedor"]))
    return out[:tope]


def manana(fecha, param, proveedores_wms=None, acordadas=None, almacen=""):
    """Lo esperado para `fecha` (el próximo día hábil), resumido: proveedor, origen y hora habitual."""
    out = []
    for e in esperados_del_dia(fecha, almacen, param or {}, proveedores_wms, acordadas):
        out.append({"proveedor": e["proveedor"], "origen": e["origen"], "hora": _hhmm(e["hora"]) if e.get("hora") is not None else None,
                    "franja": "%s–%s" % (_hhmm(e["hora_p25"]), _hhmm(e["hora_p75"])) if e.get("hora_p25") is not None and e.get("hora_p75") is not None else None,
                    "orden": e.get("orden")})
    out.sort(key=lambda x: (ORIGEN_ORDEN.get(x["origen"], 9), x["hora"] or "", x["proveedor"]))
    return {"fecha": fecha.isoformat(), "dia": NOMBRE_DIA[DIAS[fecha.weekday()]], "esperados": out}


# ── regenerar citas.json desde el SIC (el servicio, los lunes; o a mano) ───────
def sql_oc(base, desde):
    return ("SELECT oc.OrdenID, oc.Fecha, oc.ProveedorID, p.Nombre, oc.SucursalID, oc.Estado FROM %s.dbo.TsupOrdenesCompras oc WITH (NOLOCK) "
            "LEFT JOIN %s.dbo.TsupProveedores p WITH (NOLOCK) ON p.ProveedorID = oc.ProveedorID WHERE oc.Fecha >= '%s'" % (base, base, desde))


def sql_recepciones(base, desde):
    return ("SELECT rm.RecepcionID, rm.Fecha, rm.MODIFICADO, rm.OrdenID, rm.ProveedorID, p.Nombre, rm.SucursalID, rm.Estado FROM %s.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) "
            "LEFT JOIN %s.dbo.TsupProveedores p WITH (NOLOCK) ON p.ProveedorID = rm.ProveedorID WHERE rm.Fecha >= '%s' AND rm.Estado = 'Completa'" % (base, base, desde))


def regenerar(sic, carpeta, hoy=None, reglas=None):
    """Lee el SIC (solo SELECT) y escribe citas.json; guarda el anterior en citas.anterior.json. Devuelve el diccionario."""
    hoy = hoy or date.today()
    r = dict(POR_OMISION, **(reglas or {}))
    desde = (hoy - timedelta(weeks=r["semanas"] + 2)).strftime("%Y%m%d")
    oc = sic.consultar(sql_oc(sic.dpe, desde), "citas_oc")
    rec = sic.consultar(sql_recepciones(sic.dpe, desde), "citas_recepciones")
    param = parametros_desde(oc, rec, hoy, reglas)
    carpeta = Path(carpeta)
    destino = carpeta / "citas.json"
    if destino.exists():
        try:                                   # C2: el bloque eta (velocidad, factor de calle, calibrado) se conserva entre regeneraciones
            anterior = json.loads(destino.read_text(encoding="utf-8"))
            if isinstance(anterior.get("eta"), dict):
                param["eta"] = anterior["eta"]
        except (ValueError, OSError):
            pass
        destino.replace(carpeta / "citas.anterior.json")
    destino.write_text(json.dumps(param, ensure_ascii=False, indent=1), encoding="utf-8")
    return param


def debe_regenerar(carpeta, hoy):
    """Si no hay citas.json o tiene más de 7 días (el servicio estaba apagado el lunes), toca regenerar."""
    ruta = Path(carpeta) / "citas.json"
    if not ruta.exists():
        return True
    try:
        gen = date.fromisoformat(json.loads(ruta.read_text(encoding="utf-8")).get("generado") or "")
    except (ValueError, OSError):
        return True
    return (hoy - gen).days > 7


def main():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sic_lectura import SIC
    sic = SIC.desde_env(timeout=120)
    if not sic or not sic.disponible:
        raise SystemExit("El SIC no está configurado (SQL_* en turnos/.env o en el .env de la raíz).")
    param = regenerar(sic, Path(__file__).resolve().parent / "parametros")
    n = len(param["por_proveedor"])
    hab = sum(1 for p in param["por_proveedor"].values() for a in p["almacenes"].values() if a["habituales"])
    plazo = sorted(k for k, p in param["por_proveedor"].items() if (p.get("plazo") or {}).get("con_plazo"))
    print("citas.json: %d proveedores; %d proveedor-almacén con día habitual; con plazo real: %s" % (n, hab, ", ".join(plazo) or "ninguno"))


if __name__ == "__main__":
    main()
