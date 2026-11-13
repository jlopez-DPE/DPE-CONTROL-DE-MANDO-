# -*- coding: utf-8 -*-
"""
regla_r12.py - El conteo que se cerro con ajuste y nunca llego al ERP.

QUE MIDE

    La brecha mas grande que encontro la simulacion de ocho semanas. Un conteo
    del WMS se cierra "con ajuste": alguien conto, encontro diferencia y dio por
    cerrado el asunto. Si ese ajuste nunca se registro en el ERP, el libro sigue
    diciendo lo de antes y la diferencia volvera a aparecer en el proximo conteo.

    Tambien cuenta los conteos que siguen abiertos: un conteo de la semana que
    llega al corte sin cerrar deja la foto incompleta.

COMO DECIDE

    Para cada renglon contado con diferencia, busca en el ERP un ajuste del
    mismo master, en el mismo edificio, dentro de los 3 dias habiles siguientes
    al cierre del conteo. Las clases que valen son las cuatro que mueven un
    conteo: 8 y 9 (tomas fisicas) y 17 y 18 (ajustes manuales).

    El 101 y el 102 son el mismo edificio: un conteo del 101 puede ajustarse en
    cualquiera de los dos libros.

LO QUE NO HACE

    No dice quien tenia que registrarlo ni por que no se hizo. Dice que el
    renglon esta contado, que el WMS lo dio por cerrado y que el ERP no se
    entero. Eso es un hecho; el motivo lo pone el que responde.
"""
import argparse
import collections
import csv
import datetime as dt
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "cierre_semanal"))

import numpy as np                      # noqa: E402
import extraer_wms as E                 # noqa: E402
from src import sic                     # noqa: E402

CLASES_AJUSTE = (8, 9, 17, 18)
DIAS_HABILES = 3          # el ajuste tiene que entrar dentro de estos dias habiles
TOL = 0.001               # menos de esto es residuo de decimales
ALCANCE = (101, 102, 202, 203)
ABIERTOS = ("Abierto", "Conteo Iniciado")
DPE, OPT = "dbSICdPlasticosEdison2020", "dbSICOptimar"


def edificio(alm):
    """El 101 y el 102 son el mismo edificio, con dos libros."""
    return "SEDE" if str(alm).strip() in ("101", "102") else str(alm).strip()


def habiles(a, b):
    return int(np.busday_count(a, b))


def _num(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _fecha(v):
    s = str(v or "").strip()[:10]
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def leer_wms(extraccion):
    """Cabeceras y detalle del WMS desde una extraccion de stg."""
    cab = {}
    for r in E.cargar(extraccion, "WMS_Conteos_Header").values():
        v = r["valores"]
        cid = v.get("ConteoID", "").strip()
        if cid:
            cab[cid] = v
    det = collections.defaultdict(list)
    for r in E.cargar(extraccion, "WMS_Conteos_Detalle").values():
        v = r["valores"]
        det[v.get("ConteoID", "").strip()].append(v)
    return cab, det


def ajustes_erp(desde, hasta):
    """Ajustes del ERP por master y edificio, con sus fechas."""
    q = """
    SELECT d.ArticuloID AS art, COALESCE(dep.MasterID, d.ArticuloID) AS master,
           d.AlmacenID AS alm, CONVERT(varchar(10), m.Fecha, 120) AS fecha,
           d.ClaseMovimientoID AS clase, m.Documento AS doc,
           CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE -d.Cantidad END
             * COALESCE(dep.Factor, 1) AS cant
    FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
    JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
    JOIN {b}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
    LEFT JOIN {dpe}.dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID
    WHERE d.ClaseMovimientoID IN {clases} AND d.AlmacenID IN {alc}
      AND m.Fecha >= '{desde}' AND m.Fecha < DATEADD(day, 1, '{hasta}')
    """
    idx = collections.defaultdict(list)
    for base in (DPE, OPT):
        df = sic.consultar(q.format(b=base, dpe=DPE, clases=CLASES_AJUSTE, alc=ALCANCE,
                                    desde=desde, hasta=hasta), base)
        for r in df.itertuples():
            f = _fecha(r.fecha)
            if f:
                idx[(str(r.master).strip().upper(), edificio(r.alm))].append(
                    {"fecha": f, "clase": int(r.clase), "doc": str(r.doc), "cant": float(r.cant or 0)})
    return idx


def masters():
    df = sic.consultar(
        "SELECT ArticuloID art, MasterID master FROM {d}.dbo.TinvArticulosDependientes WITH (NOLOCK)".format(d=DPE), DPE)
    return {str(r.art).strip().upper(): str(r.master).strip().upper() for r in df.itertuples()}


def veredicto(dif, f_cierre, ajustes):
    """
    Que decir de un renglon contado con diferencia, dados los ajustes del ERP de
    ese master y ese edificio.

    Devuelve (estado, ajuste). El ajuste que refleja un conteo mueve el
    inventario hacia el fisico: si se conto de menos, el ERP tiene que sacar. Se
    acepta con la misma magnitud, con media unidad o un 2% de margen, lo que sea
    mayor: el ERP redondea y el WMS no.

        None                              el renglon cuadra o nadie lo conto
        'AL DIA'                          el ajuste entro dentro de la ventana
        'REFLEJADO TARDE'                 cuadra, pero llego despues
        'SIN REFLEJO'                     el ERP no toco ese codigo despues
        'SIN REFLEJO (hay otros ajustes)' los toco, pero de otra magnitud
    """
    if dif is None or abs(dif) < TOL:
        return None, None
    posteriores = [a for a in ajustes if a["fecha"] >= f_cierre]
    margen = max(0.5, abs(dif) * 0.02)
    cuadra = sorted([a for a in posteriores if abs(a["cant"] - dif) <= margen], key=lambda a: a["fecha"])
    a_tiempo = [a for a in cuadra if habiles(f_cierre, a["fecha"]) <= DIAS_HABILES]
    if a_tiempo:
        return "AL DIA", a_tiempo[0]
    if cuadra:
        return "REFLEJADO TARDE", cuadra[0]
    return ("SIN REFLEJO (hay otros ajustes)" if posteriores else "SIN REFLEJO"), None


def raiz_del_conteo(cid, cab, vistos=None):
    """Sube por ConteoPadreID hasta el conteo que originó la cadena."""
    vistos = vistos or set()
    while cid in cab and cab[cid].get("ConteoPadreID", "").strip() and cid not in vistos:
        vistos.add(cid)
        cid = cab[cid]["ConteoPadreID"].strip()
    return cid


def correr(extraccion=None, desde=None, hasta=None):
    reg = E._registro()["extracciones"]
    if extraccion is None:
        buenas = [e for e in reg if e["estado"] == "ok" and e["fuente"] == "instantanea"]
        if not buenas:
            raise SystemExit("no hay ninguna extraccion buena de la instantanea; corre extraer_wms.py")
        extraccion = buenas[-1]["extraccion_id"]
    print("extraccion del WMS: %s" % extraccion)

    cab, det = leer_wms(extraccion)
    fechas = [_fecha(v.get("FechaCreacion")) for v in cab.values()]
    fechas = [f for f in fechas if f]
    desde = desde or str(min(fechas))
    hasta = hasta or str(max(fechas))
    print("ventana: %s a %s · %d conteos en el WMS" % (desde, hasta, len(cab)))

    mst = masters()
    # El ajuste puede entrar despues del cierre: se busca con holgura.
    idx = ajustes_erp(desde, str(dt.date.fromisoformat(hasta) + dt.timedelta(days=15)))
    print("ajustes del ERP en la ventana: %d combinaciones master/edificio" % len(idx))

    sin_reflejo, abiertos = [], []
    for cid, v in cab.items():
        alm = str(v.get("AlmacenID", "")).strip()
        if alm not in [str(a) for a in ALCANCE]:
            continue
        f_creacion = _fecha(v.get("FechaCreacion"))
        if not f_creacion or not (desde <= str(f_creacion) <= hasta):
            continue
        estado = str(v.get("Estado", "")).strip()
        origen = "recepción" if "recep" in str(cab.get(raiz_del_conteo(cid, cab), {}).get("TipoOrigen", "")).lower() else "conteo"

        if estado in ABIERTOS:
            abiertos.append({"conteo": cid, "fecha": str(f_creacion), "almacen": alm,
                             "estado": estado, "origen": origen, "renglones": len(det.get(cid, []))})
            continue
        if estado != "Cerrado con Ajuste":
            continue

        f_cierre = _fecha(v.get("FechaCierre")) or f_creacion
        for l in det.get(cid, []):
            contado = str(l.get("Conteo_Unidades", "")).strip() != "" or str(l.get("Conteo_Cajas", "")).strip() != ""
            dif = _num(l.get("Diferencia"))
            if not contado or dif is None or abs(dif) < TOL:
                continue
            cod = str(l.get("ArticuloID", "")).replace("'", "").strip().upper()
            master = mst.get(cod, cod)
            estado, ajuste = veredicto(dif, f_cierre, idx.get((master, edificio(alm)), []))
            if estado is None or estado == "AL DIA":
                continue
            tarde = [ajuste] if ajuste else []
            costo = _num(l.get("Costo_Snapshot")) or 0
            sin_reflejo.append({
                "conteo": cid, "fecha_cierre": str(f_cierre), "almacen": alm, "origen": origen,
                "codigo": cod, "master": master, "producto": str(l.get("Descripcion", ""))[:60],
                "teorico": _num(l.get("Stock_Snapshot")), "fisico": _num(l.get("Total_Convertido")),
                "diferencia": round(dif, 3), "RD$": round(dif * costo, 2),
                "estado": estado,
                "ajuste_tardio": str(tarde[0]["fecha"]) if tarde else "",
                "dias_tarde": habiles(f_cierre, tarde[0]["fecha"]) if tarde else "",
                "doc_tardio": tarde[0]["doc"] if tarde else "",
                "motivo_cierre": str(l.get("Comentario_Linea", ""))[:80] or str(v.get("MotivoCierre", ""))[:80]})

    return sin_reflejo, abiertos, extraccion


def main():
    p = argparse.ArgumentParser(description="R12: conteos cerrados con ajuste que nunca llegaron al ERP")
    p.add_argument("--extraccion", default=None, help="id de la extraccion de stg (por defecto, la ultima buena)")
    p.add_argument("--desde", default=None)
    p.add_argument("--hasta", default=None)
    p.add_argument("--csv", default=None, help="guardar el detalle en este archivo")
    a = p.parse_args()

    sin_reflejo, abiertos, extraccion = correr(a.extraccion, a.desde, a.hasta)

    nunca = [x for x in sin_reflejo if x["estado"].startswith("SIN REFLEJO")]
    tarde = [x for x in sin_reflejo if x["estado"] == "REFLEJADO TARDE"]

    print("\n=== R12a/b: cerrados con ajuste que el ERP no registro a tiempo ===")
    print("%d renglones en %d conteos · RD$ %s" % (
        len(sin_reflejo), len({x["conteo"] for x in sin_reflejo}),
        format(round(sum(x["RD$"] for x in sin_reflejo), 2), ",.2f")))
    print("   SIN REFLEJO       %4d renglones · RD$ %14s   (el ERP nunca lo ajusto)" % (
        len(nunca), format(round(sum(x["RD$"] for x in nunca), 2), ",.2f")))
    print("   REFLEJADO TARDE   %4d renglones · RD$ %14s   (el ajuste cuadra, pero llego fuera de %d dias habiles)" % (
        len(tarde), format(round(sum(x["RD$"] for x in tarde), 2), ",.2f"), DIAS_HABILES))
    if tarde:
        dias = sorted(x["dias_tarde"] for x in tarde)
        print("      dias habiles de retraso: mediana %d, maximo %d" % (dias[len(dias) // 2], dias[-1]))
    print("   por origen: %s" % dict(collections.Counter(x["origen"] for x in sin_reflejo)))

    print("\nlos diez de mas dinero que el ERP nunca ajusto:")
    for x in sorted(nunca, key=lambda y: -abs(y["RD$"]))[:10]:
        print("   %-24s %s alm %-4s %-13s %-34s dif %9.2f  RD$ %12s%s" % (
            x["conteo"], x["fecha_cierre"], x["almacen"], x["codigo"], x["producto"][:34],
            x["diferencia"], format(x["RD$"], ",.2f"),
            "  (ajuste el " + x["ajuste_tardio"] + ")" if x["ajuste_tardio"] else ""))

    print("\n=== R12: conteos que siguen abiertos ===")
    print("%d conteos · por origen: %s" % (len(abiertos), dict(collections.Counter(x["origen"] for x in abiertos))))
    for x in sorted(abiertos, key=lambda y: y["fecha"])[:10]:
        print("   %-24s %s alm %-4s %-16s %d renglones" % (x["conteo"], x["fecha"], x["almacen"], x["estado"], x["renglones"]))

    destino = a.csv or str(RAIZ / "data" / "output" / ("r12_%s.csv" % extraccion))
    Path(destino).parent.mkdir(parents=True, exist_ok=True)
    if sin_reflejo:
        with open(destino, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(sin_reflejo[0].keys()))
            w.writeheader()
            w.writerows(sin_reflejo)
        print("\ndetalle en %s" % destino)
    return 0


if __name__ == "__main__":
    sys.exit(main())
