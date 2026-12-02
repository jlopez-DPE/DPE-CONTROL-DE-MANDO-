# -*- coding: utf-8 -*-
"""medir_costo_itbis.py — ¿El costo del SIC trae ITBIS? (dirección, 02/12/2026, tarde: «Margen en el Kárdex: sin ITBIS.
Margen = (precio sin ITBIS − costo) / precio sin ITBIS. Si el costo del SIC trae ITBIS, dímelo antes de cambiar nada.»)

El Kárdex toma el costo de cada movimiento de `TinvMovimientosDetalle.CostoUltimo`. Aquí se compara, en las compras de los
últimos N días de las dos empresas, ese costo con lo que costó la compra:

  - por unidad SIN ITBIS: (SubTotal − DescMonto) / Cantidad del renglón de la recepción;
  - el `Costo` del renglón de la recepción;
  - y el `CostoUltimo` del maestro del producto contra su última compra.

Se cuenta por productos que llevan ITBIS (TinvArticulos.Itbis = 1) y, como control, por los que no. Si el costo trae ITBIS,
en los que lo llevan la razón costo / (unidad sin ITBIS) da 1.18; si no, 1.00.

SOLO LECTURA contra el SIC, directo a la base (src/sic.py), de día y con freno de 20 s por consulta (dirección, 02/12).
Solo imprime cuentas y razones: ningún producto, documento ni monto.

    python planificacion/kardex/medir_costo_itbis.py [--dias 60] [--columnas]
"""
import datetime as dt
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "src"))

FRENO_S = 20
lenta = 0.0


class Corte(Exception):
    pass


def consultar(sql, base):
    global lenta
    import sic
    if sic._PROHIBIDO.search(sql) or "--" in sql:
        raise PermissionError("solo lectura, y sin comentarios de linea")
    t = time.time()
    try:
        with sic.conexion(base) as con:
            con.timeout = FRENO_S
            cur = con.cursor()
            cur.execute(sql)
            cols = [c[0] for c in cur.description]
            filas = [dict(zip(cols, f)) for f in cur.fetchall()]
    except Exception as e:                                      # noqa: BLE001
        texto = str(e)
        if "timeout" in texto.lower() or "HYT00" in texto:
            raise Corte("no termino en %d s" % FRENO_S)
        raise RuntimeError("fallo: " + texto[:200])
    lenta = max(lenta, time.time() - t)
    return filas


def columnas(base):
    """Solo los nombres de las columnas que hablan de costo, precio o ITBIS."""
    for tabla in ("TsupRecepcionMercanciasDetalle", "TinvMovimientosDetalle", "TinvArticulos", "TvenFacturasDetalle"):
        filas = consultar("SELECT c.name AS Col FROM {b}.sys.columns c JOIN {b}.sys.tables t ON t.object_id = c.object_id "
                          "WHERE t.name = '{t}' ORDER BY c.column_id".format(b=base, t=tabla), base)
        cols = [str(r["Col"]) for r in filas]
        utiles = [c for c in cols if any(k in c.lower() for k in ("cost", "prec", "itbis", "impuest", "neto", "subtotal", "desc", "tasa"))]
        print("   %s: %s" % (tabla, ", ".join(utiles)))


def cubeta(r):
    if r is None:
        return "sin dato"
    if 0.98 <= r <= 1.02:
        return "≈ 1.00 (sin ITBIS)"
    if 1.16 <= r <= 1.20:
        return "≈ 1.18 (con ITBIS)"
    return "otra"


def contar(nombre, razones):
    tot = len(razones)
    if not tot:
        print("      %s: sin renglones" % nombre)
        return
    c = {}
    for r in razones:
        k = cubeta(r)
        c[k] = c.get(k, 0) + 1
    orden = ["≈ 1.00 (sin ITBIS)", "≈ 1.18 (con ITBIS)", "otra", "sin dato"]
    print("      %s (%d): %s" % (nombre, tot, " · ".join("%s %d (%.0f%%)" % (k, c[k], 100.0 * c[k] / tot) for k in orden if k in c)))
    otras = sorted(r for r in razones if r is not None and cubeta(r) == "otra")
    if otras:
        frec = {}
        for r in otras:
            k = round(r, 2)
            frec[k] = frec.get(k, 0) + 1
        top = sorted(frec.items(), key=lambda kv: -kv[1])[:6]
        print("         las «otra»: mediana %.2f · las más repetidas: %s" % (
            otras[len(otras) // 2], ", ".join("%.2f (%d)" % kv for kv in top)))


def medir(base, emp, desde, maestro_base):
    """El maestro de productos (TinvArticulos) está en la base de DPE para las dos empresas, como lo lee el Kárdex."""
    print("\n== %s" % emp)
    rec = consultar(
        "SELECT rm.SucursalID AS Suc, rm.RecepcionID AS Rec, CONVERT(varchar(10), rm.Fecha, 112) AS Dia, RTRIM(d.ArticuloID) AS Art, "
        "d.Cantidad AS Cant, d.Costo AS Costo, d.SubTotal AS Sub, d.DescMonto AS Desc_, a.Itbis AS Itb "
        "FROM {b}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) "
        "JOIN {b}.dbo.TsupRecepcionMercanciasDetalle d WITH (NOLOCK) ON d.RecepcionID = rm.RecepcionID "
        "JOIN {m}.dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = d.ArticuloID COLLATE DATABASE_DEFAULT "
        "WHERE rm.Fecha >= '{f}' AND rm.Estado = 'Completa' AND d.Cantidad > 0".format(b=base, m=maestro_base, f=desde), base)
    kar = consultar(
        "SELECT d.AlmacenID AS Alm, CONVERT(varchar(10), d.MODIFICADO, 112) AS Dia, RTRIM(d.ArticuloID) AS Art, "
        "d.CostoUltimo AS CostoU, d.Costo AS Costo, d.Cantidad AS Cant "
        "FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) "
        "WHERE d.MODIFICADO >= '{f}' AND d.ClaseMovimientoID = 2".format(b=base, f=desde), base)
    art = consultar(
        "SELECT RTRIM(a.ArticuloID) AS Art, a.CostoUltimo AS Costo, a.Itbis AS Itb FROM {m}.dbo.TinvArticulos a WITH (NOLOCK)".format(m=maestro_base), maestro_base)
    print("   %d renglones de recepción · %d entradas de compra en el kárdex" % (len(rec), len(kar)))

    karx = {}
    for k in kar:
        karx.setdefault((str(k["Art"]), str(k["Dia"])), []).append(k)

    grupos = {True: {"kardex": [], "kardex_costo": [], "recepcion": []}, False: {"kardex": [], "kardex_costo": [], "recepcion": []}}
    ultima = {}
    sin_par = 0
    for r in rec:
        cant = float(r["Cant"] or 0)
        sub = float(r["Sub"] or 0) - float(r["Desc_"] or 0)
        if cant <= 0 or sub <= 0:
            continue
        unidad = sub / cant
        con_itbis = str(r["Itb"]) in ("1", "True")
        g = grupos[con_itbis]
        g["recepcion"].append(float(r["Costo"] or 0) / unidad if r["Costo"] else None)
        pares = karx.get((str(r["Art"]), str(r["Dia"])))
        if pares:
            g["kardex"].append(min((float(p["CostoU"] or 0) / unidad for p in pares), key=lambda x: abs(x - 1.0)))
            g["kardex_costo"].append(min((float(p["Costo"] or 0) / unidad for p in pares), key=lambda x: abs(x - 1.0)))
        else:
            sin_par += 1
        clave = str(r["Art"])
        if clave not in ultima or str(r["Dia"]) >= ultima[clave][0]:
            ultima[clave] = (str(r["Dia"]), unidad, con_itbis)

    for con_itbis, etiqueta in ((True, "productos CON ITBIS"), (False, "productos SIN ITBIS (control)")):
        print("   %s · razón contra la unidad comprada sin ITBIS:" % etiqueta)
        contar("costo del kárdex (CostoUltimo de la entrada, mismo producto y día)", grupos[con_itbis]["kardex"])
        contar("columna Costo de esa misma entrada del kárdex", grupos[con_itbis]["kardex_costo"])
        contar("costo del renglón de la recepción", grupos[con_itbis]["recepcion"])
    print("   renglones de recepción sin entrada del mismo producto ese día en el kárdex: %d" % sin_par)

    maestro = {True: [], False: []}
    for a in art:
        u = ultima.get(str(a["Art"]))
        if not u or not a["Costo"]:
            continue
        maestro[u[2]].append(float(a["Costo"]) / u[1])
    print("   el CostoUltimo del maestro contra la última compra del producto:")
    contar("productos CON ITBIS", maestro[True])
    contar("productos SIN ITBIS (control)", maestro[False])


def main():
    import sic
    dias = 60
    if "--dias" in sys.argv:
        dias = int(sys.argv[sys.argv.index("--dias") + 1])
    desde = (dt.date.today() - dt.timedelta(days=dias)).strftime("%Y%m%d")
    print("medir_costo_itbis · %s · desde el %s · freno de %d s por consulta · solo lectura" % (
        dt.datetime.now().strftime("%Y-%m-%d %H:%M"), desde, FRENO_S))
    try:
        if "--columnas" in sys.argv:
            for base, emp in ((sic.DPE, "DPE"), (sic.OPT, "OPT")):
                print("== %s" % emp)
                columnas(base)
            return 0
        for base, emp in ((sic.DPE, "DPE"), (sic.OPT, "OPT")):
            medir(base, emp, desde, sic.DPE)
        print("\n   la consulta más lenta: %.1f s (el freno corta a los %d s)" % (lenta, FRENO_S))
        return 0
    except Corte as e:
        print("\nCORTE: una consulta %s. Por el freno no se pide nada más." % e)
        return 4
    except RuntimeError as e:
        print("\nMAL: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
