# -*- coding: utf-8 -*-
"""
recalibrar.py - Vuelve a calcular cuánto dura una recepción con los turnos completos del
servicio (llegada, inicio y fin de atención, salida), y mide el error de la hora estimada.

    turnos\\.venv\\Scripts\\python turnos\\recalibrar.py            calcula y, si alcanza, reemplaza duraciones.json
    turnos\\.venv\\Scripts\\python turnos\\recalibrar.py --ver      solo muestra, no escribe

Reglas (D16, 15/10/2026):
  - La base general se recalibra cuando los tres almacenes SUMAN 20 turnos completos.
  - Cada almacén se recalibra por separado cuando llega a 20 por sí solo.
  - Un proveedor entra con 5 o más turnos completos.
  - En cada recalibración se mide y reporta el error: hora real de atención contra la estimada.

Qué mide por turno:
  - ocupación del muelle = salida − inicio de atención (lo que usa el estimador);
  - atención = fin − inicio (crear la REC);
  - espera = inicio − llegada.

Escribe turnos/parametros/duraciones.json (guarda el anterior en duraciones.anterior.json) y
turnos/parametros/recalibracion.md con el reporte. El servicio lo corre solo los lunes a las
06:00 (correr.py); también se puede correr a mano.

Apertura real (16/10/2026): el servicio guarda la hora del primer «Atender» de cada día y
almacén (tabla aperturas_reales). Aquí, por almacén y día de la semana, cuando hay 4 o más
días, la mediana de esa hora pasa a turnos/parametros/aperturas.json y el estimador la usa
como apertura de ese día; la de almacenes.json queda como valor por omisión.
"""
import argparse
import json
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from almacen import Almacen, _dt       # noqa: E402
from config import Config              # noqa: E402

MINIMO_GENERAL = 20
MINIMO_ALMACEN = 20
MINIMO_PROVEEDOR = 5
MINIMO_TRAMO = 5             # un tramo de la escalera por unidades entra con 5 o más turnos
MINIMO_APERTURA = 4          # un día de la semana tiene apertura real cuando junta 4 o más días con «Atender» (16/10/2026)
DIAS_RECALIBRAR = 7          # si el servicio estaba apagado el lunes, al arrancar recalibra cuando la última tiene más de 7 días
TOPE_MIN = 8 * 60
LETRAS_DIA = "LMXJVSD"       # weekday() 0..6, como en parametros.py
# La escalera por unidades (la misma de planificacion/etapa-02b/duraciones.py); los turnos reales la rellenan con
# las unidades esperadas de la REC que trae el evento «atendido».
TRAMOS_UNIDADES = [{"desde": 0, "hasta": 50, "etiqueta": "≤50"}, {"desde": 51, "hasta": 150, "etiqueta": "51–150"},
                   {"desde": 151, "hasta": 400, "etiqueta": "151–400"}, {"desde": 401, "hasta": 1000, "etiqueta": "401–1000"},
                   {"desde": 1001, "hasta": None, "etiqueta": ">1000"}]


def _mediana(v):
    v = sorted(v)
    n = len(v)
    if not n:
        return None
    return float(v[n // 2]) if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def _percentil(v, p):
    v = sorted(v)
    if not v:
        return None
    k = (len(v) - 1) * p
    i, f = int(k), k - int(k)
    return float(v[i]) if i + 1 >= len(v) else float(v[i] + (v[i + 1] - v[i]) * f)


def _r(x):
    return None if x is None else round(float(x), 1)


def _nombre(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().upper()


def medir(turnos):
    """Por turno: ocupación, atención, espera y error de la estimación, descartando lo imposible."""
    filas, descartes = [], {"sin horas": 0, "orden imposible": 0, "más de 8 horas": 0}
    for t in turnos:
        ll, ini, fin, sal = _dt(t.get("llegada")), _dt(t.get("atencion_inicio")), _dt(t.get("atencion_fin")), _dt(t.get("salida"))
        if not (ll and ini and fin and sal):
            descartes["sin horas"] += 1
            continue
        ocupacion = (sal - ini).total_seconds() / 60
        atencion = (fin - ini).total_seconds() / 60
        espera = (ini - ll).total_seconds() / 60
        if ocupacion <= 0 or atencion < 0 or espera < 0:
            descartes["orden imposible"] += 1
            continue
        if ocupacion > TOPE_MIN:
            descartes["más de 8 horas"] += 1
            continue
        est = _dt(t.get("hora_estimada"))
        filas.append({"almacen": str(t.get("almacen")), "proveedor": _nombre(t.get("proveedor_nombre")), "fecha": t.get("fecha"),
                      "ocupacion": ocupacion, "atencion": atencion, "espera": espera,
                      "unidades": (float(t["rec_unidades"]) if t.get("rec_unidades") is not None else None),
                      "error": ((ini - est).total_seconds() / 60) if est else None})
    return filas, descartes


def resumen(valores):
    return {"n": len(valores), "mediana": _r(_mediana(valores)), "P25": _r(_percentil(valores, 0.25)),
            "P75": _r(_percentil(valores, 0.75)), "P90": _r(_percentil(valores, 0.9)),
            "promedio": _r(sum(valores) / len(valores)) if valores else None}


def error_de(filas):
    e = [f["error"] for f in filas if f["error"] is not None]
    if not e:
        return {"n": 0}
    return {"n": len(e), "mediana": _r(_mediana(e)), "P90_absoluto": _r(_percentil([abs(x) for x in e], 0.9)),
            "dentro_de_15_min": round(100.0 * sum(1 for x in e if abs(x) <= 15) / len(e), 1),
            "adelantados_pct": round(100.0 * sum(1 for x in e if x < -15) / len(e), 1),
            "atrasados_pct": round(100.0 * sum(1 for x in e if x > 15) / len(e), 1)}


def recalibrar(turnos, anterior, hoy=None, minimo_general=MINIMO_GENERAL, minimo_almacen=MINIMO_ALMACEN):
    """
    (nuevo duraciones o None si no alcanza, reporte). `anterior` es el duraciones.json vigente.
    El nuevo conserva lo que no se pudo recalcular (almacenes con pocos turnos, la escalera por
    unidades se retira porque el servicio no mide unidades por turno).
    """
    hoy = hoy or date.today()
    filas, descartes = medir(turnos)
    por_alm = {}
    for f in filas:
        por_alm.setdefault(f["almacen"], []).append(f)
    reporte = {"generado": hoy.isoformat(), "completos": len(filas), "descartes": descartes,
               "con_tamano": sum(1 for f in filas if f["unidades"] is not None),
               "general": resumen([f["ocupacion"] for f in filas]), "atencion": resumen([f["atencion"] for f in filas]),
               "espera": resumen([f["espera"] for f in filas]), "error": error_de(filas),
               "por_almacen": {a: {"ocupacion": resumen([f["ocupacion"] for f in v]), "error": error_de(v)} for a, v in sorted(por_alm.items())},
               "alcanza_general": len(filas) >= minimo_general,
               "almacenes_recalibrados": sorted(a for a, v in por_alm.items() if len(v) >= minimo_almacen)}
    if not reporte["alcanza_general"]:
        return None, reporte
    nuevo = dict(anterior or {})
    nuevo.update({
        "generado": hoy.isoformat(), "fuente": "recalibrar.py: %d turnos completos del servicio" % len(filas),
        "calidad": "turnos reales: ocupación del muelle de Atender a la salida",
        "n": len(filas), "modelo_recomendado": "mediana general", "minutos_general": reporte["general"],
        "por_tramo_lineas": [], "recta": None,
    })
    # La escalera por unidades, con las unidades esperadas de la REC (evento «atendido»). Un tramo sin 5 casos
    # queda sin mediana y el estimador no lo usa.
    tramos = TRAMOS_UNIDADES            # la escalera de siempre: así la lectura es comparable entre recalibraciones
    escalera = []
    for tr in tramos:
        v = [f["ocupacion"] for f in filas if f["unidades"] is not None and f["unidades"] >= (tr.get("desde") or 0)
             and (tr.get("hasta") is None or f["unidades"] <= tr["hasta"])]
        alcanza = len(v) >= MINIMO_TRAMO
        escalera.append({"tramo": tr.get("etiqueta") or "", "n": len(v), "mediana": _r(_mediana(v)) if alcanza else None,
                         "P75": _r(_percentil(v, 0.75)) if alcanza else None})
    nuevo["tramos_unidades"] = tramos
    nuevo["por_tramo_unidades"] = escalera
    reporte["escalera"] = escalera
    prov = {}
    for f in filas:
        if f["proveedor"]:
            prov.setdefault(f["proveedor"], []).append(f["ocupacion"])
    nuevo["por_proveedor"] = {p: {"n": len(v), "mediana": _r(_mediana(v)), "P75": _r(_percentil(v, 0.75))}
                              for p, v in sorted(prov.items()) if len(v) >= MINIMO_PROVEEDOR}
    por_almacen = dict((anterior or {}).get("por_almacen") or {})
    for a in reporte["almacenes_recalibrados"]:
        v = [f["ocupacion"] for f in por_alm[a]]
        por_almacen[a] = {"n": len(v), "mediana": _r(_mediana(v)), "P75": _r(_percentil(v, 0.75)), "recalibrado": hoy.isoformat()}
    nuevo["por_almacen"] = por_almacen
    nuevo["error_estimacion"] = reporte["error"]
    return nuevo, reporte


def _hhmm(minutos):
    m = max(0, min(24 * 60 - 1, int(round(minutos))))
    return "%02d:%02d" % divmod(m, 60)


def aperturas(registros, hoy=None, minimo=MINIMO_APERTURA):
    """
    Apertura real por almacén y día de la semana (16/10/2026): la mediana de la hora del primer
    «Atender» de cada día (tabla aperturas_reales), cuando ese día de la semana junta `minimo` o más
    días. Devuelve (lo que va a aperturas.json, tabla completa para el reporte: también los días que
    no alcanzan). La apertura de almacenes.json sigue rigiendo donde no hay mediana.
    """
    por = {}
    for r in registros or []:
        h = _dt(r.get("primer_atender"))
        if not h:
            continue
        por.setdefault((str(r.get("almacen")), h.weekday()), []).append(h.hour * 60 + h.minute + h.second / 60.0)
    tabla, salida = [], {}
    for (alm, wd), v in sorted(por.items()):
        alcanza = len(v) >= minimo
        med = _hhmm(_mediana(v))
        tabla.append({"almacen": alm, "dia": LETRAS_DIA[wd], "n": len(v), "mediana": med,
                      "mas_temprano": _hhmm(min(v)), "mas_tarde": _hhmm(max(v)), "alcanza": alcanza})
        if alcanza:
            salida.setdefault(alm, {})[LETRAS_DIA[wd]] = {"hora": med, "n": len(v)}
    return {"generado": (hoy or date.today()).isoformat(), "minimo_dias": minimo,
            "fuente": "recalibrar.py: mediana de la hora del primer «Atender» de cada día (aperturas_reales)",
            "por_almacen": salida}, tabla


def escribir_reporte(reporte, carpeta, escribio):
    md = ["# Recalibración del estimador", "", "Generado el %s por `recalibrar.py`." % reporte["generado"], "",
          "- Turnos completos (llegada, atención y salida): **%d**. Descartados: %s." % (reporte["completos"], ", ".join("%s %d" % (k, v) for k, v in reporte["descartes"].items())),
          "- %s" % ("**Se reemplazó `duraciones.json`** (el anterior quedó en `duraciones.anterior.json`)." if escribio else
                    "Todavía no alcanza para la base general: hacen falta %d turnos completos entre los tres almacenes." % MINIMO_GENERAL),
          "- Almacenes recalibrados por separado (20 o más): %s." % (", ".join(reporte["almacenes_recalibrados"]) or "ninguno todavía"), ""]
    if reporte.get("escalera"):
        md += ["## Escalera por unidades (unidades esperadas de la REC)", "", "| Tramo | n | Mediana | P75 |", "|---|---|---|---|"]
        md += ["| %s | %d | %s | %s |" % (t["tramo"], t["n"], t["mediana"] if t["mediana"] is not None else "— (menos de %d)" % MINIMO_TRAMO,
                                           t["P75"] if t["P75"] is not None else "—") for t in reporte["escalera"]]
        md += ["", "Turnos con tamaño conocido: %d de %d." % (reporte.get("con_tamano", 0), reporte["completos"]), ""]
    g = reporte["general"]
    if g["n"]:
        md += ["## Ocupación del muelle (de «Atender» a la salida), minutos", "", "| n | Mediana | P25 | P75 | P90 | Promedio |", "|---|---|---|---|---|---|",
               "| %d | %s | %s | %s | %s | %s |" % (g["n"], g["mediana"], g["P25"], g["P75"], g["P90"], g["promedio"]), "",
               "Atención (de «Atender» a crear la REC): mediana %s min. Espera en patio (de la llegada a «Atender»): mediana %s min." % (reporte["atencion"]["mediana"], reporte["espera"]["mediana"]), ""]
    e = reporte["error"]
    md += ["## Error de la hora estimada (hora real de atención − hora estimada)", ""]
    if e.get("n"):
        md += ["- Turnos con estimación: %d." % e["n"], "- Mediana del desvío: **%s min** (negativo = se atendió antes de lo dicho)." % e["mediana"],
               "- P90 del desvío absoluto: %s min." % e["P90_absoluto"], "- Dentro de ±15 min: %s%%; adelantados: %s%%; atrasados: %s%%." % (e["dentro_de_15_min"], e["adelantados_pct"], e["atrasados_pct"]), ""]
    else:
        md += ["- Sin turnos con hora estimada todavía.", ""]
    if reporte["por_almacen"]:
        md += ["## Por almacén", "", "| Almacén | n | Mediana ocupación | P75 | Error mediana | Dentro de ±15 min |", "|---|---|---|---|---|---|"]
        for a, v in reporte["por_almacen"].items():
            md.append("| %s | %d | %s | %s | %s | %s |" % (a, v["ocupacion"]["n"], v["ocupacion"]["mediana"], v["ocupacion"]["P75"],
                                                          v["error"].get("mediana", "—"), ("%s%%" % v["error"]["dentro_de_15_min"]) if v["error"].get("n") else "—"))
        md.append("")
    md += ["## Apertura real por día de la semana (hora del primer «Atender» de cada día)", ""]
    tabla = reporte.get("aperturas") or []
    if tabla:
        md += ["| Almacén | Día | Días con registro | Mediana | Más temprano | Más tarde | Rige |", "|---|---|---|---|---|---|---|"]
        md += ["| %s | %s | %d | %s | %s | %s | %s |" % (f["almacen"], f["dia"], f["n"], f["mediana"], f["mas_temprano"], f["mas_tarde"],
                                                       "la mediana (aperturas.json)" if f["alcanza"] else "almacenes.json (menos de %d días)" % MINIMO_APERTURA) for f in tabla]
        md += ["", "Con %d o más días, la mediana reemplaza la apertura de almacenes.json para ese día de la semana (`aperturas.json`); con menos, rige almacenes.json." % MINIMO_APERTURA, ""]
    else:
        md += ["- Todavía no hay ningún «Atender» registrado: rige la apertura de almacenes.json.", ""]
    (Path(carpeta) / "recalibracion.md").write_text("\n".join(md), encoding="utf-8")


def ultima_recalibracion(carpeta):
    """La fecha de la última corrida (recalibracion.json), o None."""
    try:
        return date.fromisoformat(json.loads((Path(carpeta) / "recalibracion.json").read_text(encoding="utf-8"))["ultima"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def debe_recalibrar(carpeta, hoy, dias=DIAS_RECALIBRAR):
    """Al arrancar el servicio: ¿la última recalibración tiene más de `dias` días (o nunca hubo)?"""
    ultima = ultima_recalibracion(carpeta)
    return ultima is None or (hoy - ultima).days > dias


def correr(alm, carpeta, escribir=True, hoy=None):
    """La corrida completa. Devuelve (escribió, reporte). Deja la fecha en recalibracion.json aunque no reemplace nada."""
    carpeta = Path(carpeta)
    hoy = hoy or date.today()
    ruta = carpeta / "duraciones.json"
    anterior = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    nuevo, reporte = recalibrar(alm.turnos_completos(), anterior, hoy)
    # La apertura real por día de la semana va aparte: no depende de los 20 turnos completos.
    ap, reporte["aperturas"] = aperturas(alm.aperturas_reales(), hoy)
    escribio = False
    if nuevo and escribir:
        if ruta.exists():
            shutil.copyfile(ruta, carpeta / "duraciones.anterior.json")
        ruta.write_text(json.dumps(nuevo, ensure_ascii=False, indent=1), encoding="utf-8")
        escribio = True
    if escribir:
        (carpeta / "aperturas.json").write_text(json.dumps(ap, ensure_ascii=False, indent=1), encoding="utf-8")
        escribir_reporte(reporte, carpeta, escribio)
        (carpeta / "recalibracion.json").write_text(
            json.dumps({"ultima": hoy.isoformat(), "escribio": escribio, "completos": reporte["completos"]}), encoding="utf-8")
    return escribio, reporte


def main():
    p = argparse.ArgumentParser(description="Recalibra el estimador con los turnos completos del servicio")
    p.add_argument("--ver", action="store_true", help="solo muestra; no escribe nada")
    a = p.parse_args()
    cfg = Config()
    carpeta = Path(cfg.parametros_dir) if cfg.parametros_dir else AQUI / "parametros"
    escribio, reporte = correr(Almacen(cfg.base), carpeta, escribir=not a.ver)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(json.dumps(reporte, ensure_ascii=False, indent=1))
    print("duraciones.json reemplazado" if escribio else ("no alcanza todavía" if not reporte["alcanza_general"] else "solo se mostró"))


if __name__ == "__main__":
    main()
