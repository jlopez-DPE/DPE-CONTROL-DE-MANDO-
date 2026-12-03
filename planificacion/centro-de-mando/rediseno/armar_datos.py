# -*- coding: utf-8 -*-
"""
armar_datos.py - Los datos reales de la maqueta del rediseño del Centro de mando (datos_mando.js).

Junta, sin tocar el WMS ni el SIC:
  - el último centro_mando.json que publicó el cierre (MANDO_SALIDA, la primera carpeta; o --mando RUTA);
  - la historia por mes de la línea base (exactitud por valor, líneas en tolerancia, conteos con recuento y merma neta),
    con las mismas cuentas de recalcular_linea_base.py sobre la copia de las hojas del 23/11/2026 (Handoff, en esta PC);
  - las tareas de conteo abiertas en la última copia buena del WMS que guardó el cierre (sus archivos, como los lee la R12).

datos_mando.js trae productos y montos reales: se queda en la PC (.gitignore), igual que las fotos.

    cierre_semanal\\.venv\\Scripts\\python.exe planificacion\\centro-de-mando\\rediseno\\armar_datos.py
    ...armar_datos.py --mando C:\\copia\\centro_mando.json --sin-wms
"""
import argparse
import datetime as dt
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
RAIZ = Path(__file__).resolve().parents[3]
CIERRE = RAIZ / "cierre_semanal"
HANDOFF = RAIZ / "Handoff_CentroMando_WMS" / "analisis_datos" / "scripts"
AQUI = Path(__file__).resolve().parent
EDIF = {"101": "101", "102": "101", "202": "202", "203": "203"}
CAMPOS_CASO = ("id", "regla", "tipo", "que", "edificio", "area", "ref", "producto", "productos", "dif", "monto", "detectado",
               "plazo", "vence_en", "vencido", "rezago", "critico", "naturaleza", "en_espera_de", "nivel_actual")


def leer_mando(ruta):
    if ruta:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    sys.path.insert(0, str(CIERRE))
    import configuracion as CFG
    CFG.cargar_env(programa="la maqueta del Centro de mando")
    import mando as M
    carpetas = M.carpetas()
    if not carpetas:
        sys.exit("No hay MANDO_SALIDA en el .env: pase --mando RUTA")
    return json.loads((carpetas[0] / M.ARCHIVO).read_text(encoding="utf-8"))


def tendencias():
    """Historia por mes de la línea base, por edificio y en total (los totales cuadran con linea_base del cierre)."""
    sys.path.insert(0, str(HANDOFF))
    import recalcular_linea_base as LB

    class Args:
        descargar = False
        csv_dir = None

    h, d, _ = LB.preparar(LB.cargar(Args()))
    d["edif"] = d.AlmacenID.astype(str).str.strip().map(EDIF)
    h["edif"] = h.AlmacenID.astype(str).str.strip().map(EDIF)
    d["mes"] = d.fc.dt.to_period("M").astype(str)
    p = d[d.valida & d.TipoOrigen.isin(["Recepcion", "Ciclico"]) & ~d.Estado.isin(["Cancelado", "Cancelado - No Cumplimiento", "Abierto"])].copy()
    p["absv"] = p.val.abs()
    p["sv"] = p.Stock_Snapshot_n * p.Costo_Snapshot_n
    p["tol"] = (p.Diferencia_n.abs() <= np.maximum(0.02 * p.Stock_Snapshot_n.abs(), 0.5)) & (p.absv <= 500)
    c = d[d.valida & d.final & d.Estado.isin(LB.CERRADOS)].copy()
    c["sv"] = c.Stock_Snapshot_n * c.Costo_Snapshot_n
    o = h[h.TipoOrigen.isin(["Recepcion", "Ciclico"])].copy()
    o["n"] = o.ConteoID.map(h[h.TipoOrigen == "Recuento"].groupby("raiz").size()).fillna(0).astype(int)
    o["mes"] = o.fc.dt.to_period("M").astype(str)

    def r(x, n=1):
        return None if x is None or x != x else round(float(x), n)

    def una(g):
        pp, cc, oo = (p, c, o) if g == "todos" else (p[p.edif == g], c[c.edif == g], o[o.edif == g])
        meses = {}
        for m in sorted((set(pp.mes) | set(cc.mes) | set(oo.mes)) - {"NaT"}):
            a, b, k = pp[pp.mes == m], cc[cc.mes == m], oo[oo.mes == m]
            meses[m] = {"lineas": int(len(a)),
                        "exactitud": r(100 * (1 - a.absv.sum() / a.sv.sum())) if len(a) and a.sv.sum() else None,
                        "tolerancia": r(100 * a.tol.mean()) if len(a) else None,
                        "merma_pct": r(100 * b.val.sum() / b.sv.sum(), 2) if len(b) and b.sv.sum() else None,
                        "merma_rd": r(b.val.sum(), 0) if len(b) else None,
                        "conteos": int(len(k)),
                        "con_recuento": r(100 * (k.n > 0).mean()) if len(k) else None}
        return {"meses": meses, "total": {"exactitud": r(100 * (1 - pp.absv.sum() / pp.sv.sum())), "tolerancia": r(100 * pp.tol.mean()),
                                          "merma_pct": r(100 * cc.val.sum() / cc.sv.sum(), 2), "merma_rd": r(cc.val.sum(), 0),
                                          "con_recuento": r(100 * (oo.n > 0).mean()), "lineas": int(len(pp))}}
    ten = {g: una(g) for g in ("todos", "101", "202", "203")}
    # Artículos sensibles (dirección, 03/12, respuesta 8): los 20 que más explican el faltante en dinero en 12 meses, sin
    # que nadie mantenga la lista. Mismas líneas que la pérdida neta; neto por artículo, los 20 más negativos.
    s = c.groupby(c.ArticuloID.astype(str).str.strip()).agg(nombre=("Descripcion", "last"), rd=("val", "sum"), lineas=("val", "size"))
    s = s[s.rd < 0].sort_values("rd").head(20)
    ten["_sensibles"] = [{"codigo": k, "nombre": str(v.nombre).strip(), "rd": r(v.rd, 0), "lineas": int(v.lineas)} for k, v in s.iterrows()]
    return ten


CERRADOS = {"Cerrado", "Cerrado con Ajuste", "Finalizado", "Cancelado", "Cancelado - No Cumplimiento"}


def agenda_wms():
    """Tareas de conteo abiertas en la última copia buena del WMS que guardó el cierre (archivos de la extracción,
    como las lee la R12). No toca la base del cierre, así que no choca con un pulso."""
    sys.path.insert(0, str(CIERRE))
    import configuracion as CFG
    CFG.cargar_env(programa="la maqueta del Centro de mando")
    import extraer_wms as E
    buenas = [e for e in E._registro()["extracciones"] if e["estado"] == "ok" and e["fuente"] == "instantanea"]
    if not buenas:
        raise RuntimeError("no hay ninguna copia buena del WMS")
    ult = buenas[-1]
    grupos = {}
    for r in E.cargar(ult["extraccion_id"], "WMS_Conteos_Header").values():
        v = r["valores"]
        if not str(v.get("ConteoID", "")).strip() or str(v.get("Estado", "")).strip() in CERRADOS:
            continue
        ed = EDIF.get(str(v.get("AlmacenID", "")).strip(), "sin")
        g = grupos.setdefault((ed, str(v.get("TipoOrigen", "")).strip() or "Sin tipo"), {"tareas": 0, "desde": "9999"})
        g["tareas"] += 1
        g["desde"] = min(g["desde"], str(v.get("FechaCreacion", "")).strip()[:10] or "9999")
    copia = str(ult.get("generado_en_origen") or ult.get("fin_ts") or "")
    return {"copia": copia[:16].replace("T", " ") if copia[:2] == "20" else None,
            "abiertas": [{"edificio": k[0], "tipo": k[1], "tareas": g["tareas"], "desde": g["desde"]} for k, g in sorted(grupos.items())]}


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    a.add_argument("--mando", help="otro centro_mando.json (por defecto, el de MANDO_SALIDA)")
    a.add_argument("--sin-wms", action="store_true", help="no leer la copia del WMS (la agenda sale sin conteos abiertos)")
    a.add_argument("--tendencias", help="usar este tendencias.json ya calculado")
    x = a.parse_args()
    m = leer_mando(x.mando)
    ten = json.loads(Path(x.tendencias).read_text(encoding="utf-8")) if x.tendencias else tendencias()
    agenda = {"copia": None, "abiertas": []}
    if not x.sin_wms:
        try:
            agenda = agenda_wms()
        except Exception as e:      # la maqueta sale igual; la agenda dice que no llegó
            print("la agenda del WMS no se pudo leer:", str(e)[:120])
    datos = {
        "armado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "revision": m["revision"], "edificios": m["edificios"], "kpi": m["kpi_edificio"], "repartir": m.get("repartir", []),
        "linea_base": {k: m["linea_base"].get(k) for k in ("fecha", "periodo", "metas", "total", "edificio", "faltantes", "repiten", "senales", "meses")},
        "movimiento": m["movimiento"], "plazo_dias": m.get("plazo_dias"), "rezago_dias": m.get("rezago_dias"),
        "casos": [{k: c.get(k) for k in CAMPOS_CASO} for c in m["casos"]],
        "tendencias": {k: v for k, v in ten.items() if not k.startswith("_")}, "sensibles": ten.get("_sensibles", []), "agenda_wms": agenda,
    }
    salida = AQUI / "datos_mando.js"
    io.open(salida, "w", encoding="utf-8").write("window.MANDO = " + json.dumps(datos, ensure_ascii=False, default=str) + ";\n")
    k = m["kpi_edificio"]["todos"]
    print("datos_mando.js: revisión %s · %d casos · %d críticos vencidos · agenda %s" % (
        m["revision"]["hora"][11:16], len(m["casos"]), k["criticos_vencidos"], "sí" if agenda["abiertas"] else "vacía"))


if __name__ == "__main__":
    main()
