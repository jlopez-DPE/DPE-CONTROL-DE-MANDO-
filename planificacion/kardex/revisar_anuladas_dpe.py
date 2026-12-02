# -*- coding: utf-8 -*-
"""
revisar_anuladas_dpe.py — Direccion, 02/12/2026: «Antes, revisa uno por uno los 4 de DPE: si la salida existe con la
factura que reemplazo a la anulada, ese no es caso.»

Parte de las facturas que no estan «Completa» (ultimos 400 dias) de cuyo NUMERO cuelga algo en el kardex. El kardex guarda
el documento de un movimiento como la sucursal seguida del numero, sin decir de que clase de documento es: una factura y
una devolucion de la misma sucursal pueden llevar el mismo numero. Por eso «cuelga de su numero» no quiere decir «es suyo».
Para cada una se mira, con lo que el SIC guarda:

  a. la factura anulada: fecha, renglones, unidades;
  b. lo que cuelga de su numero en el kardex: clase, fecha, productos y unidades;
  c. si hay una SALIDA (clase 6): si es de productos de la anulada, y si una devolucion hecha contra ella (que cuelga de
     otro numero, el de la devolucion) la reverso;
  d. si hay una ENTRADA de devolucion (clase 7): la devolucion que lleva ese mismo numero, de que factura es, si sus
     renglones son los de la entrada, y si la factura que devuelve tiene su salida en el kardex;
  e. aparte: si el cliente tiene otra factura «Completa» en los 7 dias siguientes con alguno de esos productos.

Y la otra mitad de la regla, que la lista de arriba no ve: las devoluciones hechas CONTRA una factura anulada (cuelgan del
numero de la devolucion). Para cada una: lo que metio al kardex, y si la salida de esos productos existe con otra factura
«Completa» del MISMO cliente, entre un dia antes de la anulada y un dia despues de la devolucion (la que la reemplazo).

SOLO LECTURA contra el SIC, directo a la base (src/sic.py), de dia y con freno de 20 s por consulta (direccion, 02/12).
POR LA SALIDA NO VA NINGUN DOCUMENTO, CLIENTE NI PRODUCTO: las facturas salen como F1, F2…; los productos se cuentan.
(«Los documentos van en el caso, no por chat.»)

    python planificacion/kardex/revisar_anuladas_dpe.py [--dias 400] [--empresa OPT] [--columnas]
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
    """Solo nombres de columnas: para saber que guarda el SIC de una factura, de un movimiento y de una devolucion."""
    for tabla in ("TvenFacturas", "TvenFacturasDetalle", "TinvMovimientos", "TinvMovimientosDetalle", "TvenDevoluciones", "TvenDevolucionesDetalle"):
        filas = consultar("SELECT c.name AS Col FROM {b}.sys.columns c JOIN {b}.sys.tables t ON t.object_id = c.object_id "
                          "WHERE t.name = '{t}' ORDER BY c.column_id".format(b=base, t=tabla), base)
        print("   %s (%d): %s" % (tabla, len(filas), ", ".join(str(r["Col"]) for r in filas)))
    filas = consultar("SELECT cm.ClaseMovimientoID AS C, RTRIM(cm.Nombre) AS N, RTRIM(cm.Accion) AS A FROM {b}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) "
                      "WHERE cm.ClaseMovimientoID IN (3, 6, 7)".format(b=base), base)
    print("   clases: " + " · ".join("%s = %s (%s)" % (r["C"], r["N"], r["A"]) for r in filas))


def num(suc, n):
    """El numero con que el kardex guarda un documento: la sucursal seguida del numero, sin ceros."""
    return int(str(int(suc)) + str(int(n)))


def dia(v):
    return v.strftime("%d/%m/%Y") if hasattr(v, "strftime") else str(v)[:10]


def renglones(filas):
    """{producto: unidades} de una lista de renglones."""
    o = {}
    for r in filas:
        a = str(r["Art"]).strip()
        o[a] = o.get(a, 0.0) + float(r["Cant"] or 0)
    return o


def cuenta(d):
    return "%d productos, %s unidades" % (len(d), ("%.2f" % sum(d.values())).rstrip("0").rstrip(".")) if d else "nada"


def kardex_de(B, suc, numero):
    return consultar("""
        SELECT d.ClaseMovimientoID AS Clase, RTRIM(cm.Accion) AS Accion, d.ArticuloID AS Art, d.Cantidad AS Cant, d.AlmacenID AS Alm, d.MODIFICADO AS Cuando
        FROM {b}.dbo.TinvMovimientos m WITH (NOLOCK)
        JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID
        JOIN {b}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
        WHERE m.Documento = {n} AND m.SucursalID = {s}""".format(b=B, n=num(suc, numero), s=int(suc)), B)


def devueltas(B, suc, fac):
    """Las devoluciones hechas CONTRA esa factura: lo que dicen devolver y lo que metieron de verdad al kardex (cuelga del
    numero de la devolucion, no del de la factura)."""
    devs = consultar("SELECT v.SucursalID AS Suc, v.DevolucionID AS Dev, RTRIM(v.Estado) AS Estado, v.Fecha FROM {b}.dbo.TvenDevoluciones v WITH (NOLOCK) "
                     "WHERE v.FacturaID = {f} AND v.SucursalIDfactura = {s}".format(b=B, f=fac, s=suc), B)
    dicen, metieron = {}, {}
    for v in devs:
        for r in consultar("SELECT x.ArticuloID AS Art, x.Cantidad AS Cant FROM {b}.dbo.TvenDevolucionesDetalle x WITH (NOLOCK) "
                           "WHERE x.DevolucionID = {d} AND x.SucursalID = {s}".format(b=B, d=int(v["Dev"]), s=int(v["Suc"])), B):
            a = str(r["Art"]).strip()
            dicen[a] = dicen.get(a, 0.0) + float(r["Cant"] or 0)
        for m in kardex_de(B, int(v["Suc"]), int(v["Dev"])):
            if int(m["Clase"]) == 7:
                a = str(m["Art"]).strip()
                metieron[a] = metieron.get(a, 0.0) + float(m["Cant"] or 0)
    return devs, dicen, metieron


def salida_con_otra(B, suc, fac, cliente, d1, d2, entro):
    """¿Otra factura «Completa» del MISMO cliente, de esa sucursal y de esos dias, cuya salida en el kardex cubre lo devuelto?
    Se parte del kardex (las salidas de venta de esos productos) y no del cliente: un cliente de mostrador tiene cientos de
    facturas al dia. Devuelve (documentos con salida de esos productos, los que cubren todo, los del mismo cliente)."""
    lista = ", ".join("'%s'" % a.replace("'", "") for a in entro)
    filas = consultar("""
        SELECT m.Documento AS Doc, d.ArticuloID AS Art, SUM(d.Cantidad) AS Cant
        FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
        JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
        WHERE d.ArticuloID IN ({l}) AND d.ClaseMovimientoID = 6 AND m.SucursalID = {s} AND d.MODIFICADO >= '{d1}' AND d.MODIFICADO < '{d2}'
        GROUP BY m.Documento, d.ArticuloID""".format(b=B, l=lista, s=suc, d1=d1.strftime("%Y%m%d"), d2=d2.strftime("%Y%m%d")), B)
    por_doc = {}
    for r in filas:
        por_doc.setdefault(int(r["Doc"]), {})[str(r["Art"]).strip()] = float(r["Cant"] or 0)
    cubren = [doc for doc, x in por_doc.items() if all(x.get(a, 0.0) + 0.0001 >= c for a, c in entro.items())]
    suyas = 0
    for doc in cubren[:80]:
        f2 = str(doc)[len(str(suc)):]
        if not f2.isdigit() or int(f2) == fac:
            continue
        fx = consultar("SELECT RTRIM(f.Estado) AS Estado, f.ClienteID AS Cli FROM {b}.dbo.TvenFacturas f WITH (NOLOCK) "
                       "WHERE f.FacturaID = {f} AND f.SucursalID = {s}".format(b=B, f=int(f2), s=suc), B)
        if fx and fx[0]["Estado"] == "Completa" and str(fx[0]["Cli"]).strip() == str(cliente).strip():
            suyas += 1
    return len(por_doc), len(cubren), suyas


def revisar(B, desde):
    anuladas = consultar("""
        SELECT f.SucursalID AS Suc, f.FacturaID AS Fac, f.Fecha, RTRIM(f.Estado) AS Estado, f.ClienteID AS Cli
        FROM {b}.dbo.TvenFacturas f WITH (NOLOCK)
        WHERE f.Fecha >= '{d}' AND f.Estado <> 'Completa'
          AND EXISTS (SELECT 1 FROM {b}.dbo.TinvMovimientos m WITH (NOLOCK)
                      WHERE m.Documento = CAST(CAST(f.SucursalID AS varchar(10)) + CAST(f.FacturaID AS varchar(20)) AS bigint)
                        AND m.SucursalID = f.SucursalID)
        ORDER BY f.Fecha""".format(b=B, d=desde), B)
    print("facturas que no estan «Completa» y de cuyo numero cuelga algun movimiento: %d" % len(anuladas))
    no_es, si_es, sin_saber = 0, 0, 0
    for i, f in enumerate(anuladas, 1):
        suc, fac = int(f["Suc"]), int(f["Fac"])
        lineas = renglones(consultar("SELECT x.ArticuloID AS Art, x.Cantidad AS Cant FROM {b}.dbo.TvenFacturasDetalle x WITH (NOLOCK) "
                                     "WHERE x.FacturaID = {f} AND x.SucursalID = {s}".format(b=B, f=fac, s=suc), B))
        print("\n== F%d · sucursal %d · %s · del %s" % (i, suc, f["Estado"], dia(f["Fecha"])))
        print("   a. sus renglones: %s" % cuenta(lineas))

        movs = kardex_de(B, suc, fac)
        por_clase = {}
        for m in movs:
            c = por_clase.setdefault((int(m["Clase"]), m["Accion"]), {"filas": [], "dias": set()})
            c["filas"].append(m)
            c["dias"].add(dia(m["Cuando"]))
        for (clase, accion), c in sorted(por_clase.items()):
            d = renglones(c["filas"])
            print("   b. en el kardex, con ese numero: clase %d (%s) · %s · el %s · productos que tambien estan en la factura anulada: %d de %d" % (
                clase, accion.lower(), cuenta(d), ", ".join(sorted(c["dias"])), sum(1 for a in d if a in lineas), len(d)))
        if not movs:
            no_es += 1
            print("   b. en el kardex, con ese numero: NADA. Hay una cabecera de movimiento sin ningun renglon")
            print("   → NO ES CASO: de la anulada no cuelga ninguna unidad")
            continue
        entradas = renglones([m for m in movs if int(m["Clase"]) == 7])
        salidas = renglones([m for m in movs if int(m["Clase"]) == 6])
        otras = [m for m in movs if int(m["Clase"]) not in (6, 7)]

        # e. Aparte: la que reemplazo a la anulada (mismo cliente, hasta 7 dias despues, «Completa», con alguno de sus productos).
        if lineas:
            lista = ", ".join("'%s'" % a.replace("'", "") for a in lineas)
            rep = consultar("""
                SELECT COUNT(DISTINCT CAST(f2.SucursalID AS varchar(10)) + '-' + CAST(f2.FacturaID AS varchar(20))) AS N
                FROM {b}.dbo.TvenFacturas f2 WITH (NOLOCK)
                JOIN {b}.dbo.TvenFacturasDetalle x WITH (NOLOCK) ON x.FacturaID = f2.FacturaID AND x.SucursalID = f2.SucursalID
                WHERE f2.ClienteID = '{c}' AND f2.Estado = 'Completa' AND f2.Fecha >= '{d1}' AND f2.Fecha < '{d2}'
                  AND NOT (f2.FacturaID = {f} AND f2.SucursalID = {s}) AND x.ArticuloID IN ({l})""".format(
                b=B, c=str(f["Cli"]).strip().replace("'", ""), d1=f["Fecha"].strftime("%Y%m%d"), d2=(f["Fecha"] + dt.timedelta(days=8)).strftime("%Y%m%d"), f=fac, s=suc, l=lista), B)
            print("   e. facturas «Completa» del mismo cliente, en los 7 dias siguientes, con alguno de esos productos: %d" % int(rep[0]["N"]))

        if otras:
            sin_saber += 1
            print("   → SIN ACLARAR: cuelgan movimientos de otra clase")
            continue

        # c. Hay una salida de venta con ese numero.
        if salidas:
            devs, dicen, metieron = devueltas(B, suc, fac)
            suya = all(a in lineas for a in salidas)
            cubierta = all(metieron.get(a, 0.0) + 0.0001 >= c for a, c in salidas.items())
            print("   c. la salida es de productos de la factura anulada: %s · devoluciones hechas contra ella: %d%s · dicen devolver: %s · metieron al kardex: %s" % (
                "SI" if suya else "NO", len(devs), (" (" + ", ".join("%s, del %s" % (v["Estado"], dia(v["Fecha"])) for v in devs) + ")") if devs else "", cuenta(dicen), cuenta(metieron)))
            if cubierta:
                no_es += 1
                print("   → NO ES CASO: la salida de la anulada esta reversada por una devolucion hecha contra ella")
            else:
                si_es += 1
                print("   → ES CASO: la factura anulada tiene su salida en el kardex, sin reversar")
            continue

        # d. Hay una entrada de devolucion con ese numero: ¿de quien es?
        dev = consultar("""
            SELECT v.DevolucionID AS Dev, v.Fecha, RTRIM(v.Estado) AS Estado, v.FacturaID AS Fac, v.SucursalIDfactura AS SucFac
            FROM {b}.dbo.TvenDevoluciones v WITH (NOLOCK)
            WHERE v.SucursalID = {s} AND v.DevolucionID = {f}""".format(b=B, s=suc, f=fac), B)
        if not dev:
            sin_saber += 1
            print("   d. NO hay una devolucion con ese mismo numero en esa sucursal")
            print("   → SIN ACLARAR: la entrada no se explica por una devolucion del mismo numero")
            continue
        v = dev[0]
        dlin = renglones(consultar("SELECT x.ArticuloID AS Art, x.Cantidad AS Cant FROM {b}.dbo.TvenDevolucionesDetalle x WITH (NOLOCK) "
                                   "WHERE x.DevolucionID = {d} AND x.SucursalID = {s}".format(b=B, d=int(v["Dev"]), s=suc), B))
        iguales = {a: round(c, 4) for a, c in dlin.items()} == {a: round(c, 4) for a, c in entradas.items()}
        misma = int(v["Fac"] or 0) == fac and int(v["SucFac"] or suc) == suc
        print("   d. SI hay una devolucion con ese mismo numero: del %s · %s · %s · sus renglones son los de la entrada del kardex: %s" % (
            dia(v["Fecha"]), v["Estado"], cuenta(dlin), "SI" if iguales else "NO"))
        print("      esa devolucion devuelve %s" % ("LA MISMA factura anulada" if misma else "OTRA factura (no la anulada)"))
        sx, fx = int(v["SucFac"] or suc), int(v["Fac"] or 0)
        otra = consultar("SELECT RTRIM(f.Estado) AS Estado, f.Fecha, f.ClienteID AS Cli FROM {b}.dbo.TvenFacturas f WITH (NOLOCK) "
                         "WHERE f.FacturaID = {f} AND f.SucursalID = {s}".format(b=B, f=fx, s=sx), B)
        if not otra:
            print("      la factura que devuelve no esta en el SIC")
        else:
            o = otra[0]
            sal = renglones([m for m in kardex_de(B, sx, fx) if int(m["Clase"]) == 6])
            cubre = all(sal.get(a, 0.0) + 0.0001 >= c for a, c in dlin.items())
            print("      la factura que devuelve: %s · del %s · del mismo cliente que la anulada: %s · su salida en el kardex: %s · cubre lo devuelto: %s" % (
                o["Estado"], dia(o["Fecha"]), "si" if str(o["Cli"]).strip() == str(f["Cli"]).strip() else "no", cuenta(sal) if sal else "NO ESTA", "SI" if cubre else "NO"))
        if iguales and not misma:
            no_es += 1
            print("   → NO ES CASO: la entrada es de una devolucion de OTRA factura que lleva el mismo numero. De la anulada no cuelga nada")
        elif iguales and misma:
            si_es += 1
            print("   → ES CASO: la devolucion es contra la factura anulada, y la anulada no tiene salida con su documento")
        else:
            sin_saber += 1
            print("   → SIN ACLARAR")
    # La otra mitad de la regla: una devolucion hecha CONTRA una anulada (cuelga del numero de la devolucion, asi que la
    # lista de arriba no la ve) que metio mercancia sin que la anulada tenga su salida.
    contra = consultar("""
        SELECT v.SucursalID AS Suc, v.DevolucionID AS Dev, v.Fecha AS FDev, f.SucursalID AS SucFac, f.FacturaID AS Fac, f.Fecha AS FFac, f.ClienteID AS Cli
        FROM {b}.dbo.TvenDevoluciones v WITH (NOLOCK)
        JOIN {b}.dbo.TvenFacturas f WITH (NOLOCK) ON f.FacturaID = v.FacturaID AND f.SucursalID = v.SucursalIDfactura
        WHERE f.Fecha >= '{d}' AND f.Estado <> 'Completa'
        ORDER BY f.Fecha""".format(b=B, d=desde), B)
    total = consultar("SELECT COUNT(*) AS N FROM {b}.dbo.TvenFacturas f WITH (NOLOCK) WHERE f.Fecha >= '{d}' AND f.Estado <> 'Completa'".format(b=B, d=desde), B)
    print("\n== La otra mitad: devoluciones hechas contra una factura que no esta «Completa»")
    print("   facturas que no estan «Completa»: %d · devoluciones hechas contra alguna de ellas: %d" % (int(total[0]["N"]), len(contra)))
    cubiertas, con_otra, candidatas, u_candidatas = 0, 0, 0, 0.0
    for i, v in enumerate(contra, 1):
        suc, fac = int(v["SucFac"]), int(v["Fac"])
        entro = renglones([m for m in kardex_de(B, int(v["Suc"]), int(v["Dev"])) if int(m["Clase"]) == 7])
        salio = renglones([m for m in kardex_de(B, suc, fac) if int(m["Clase"]) == 6])
        cabecera = "   D%d · sucursal %d · anulada el %s · devolucion el %s · metio al kardex %s" % (i, suc, dia(v["FFac"]), dia(v["FDev"]), cuenta(entro))
        if not entro or all(salio.get(a, 0.0) + 0.0001 >= c for a, c in entro.items()):
            cubiertas += 1
            print(cabecera + " → NO ES CASO: %s" % ("no metio nada" if not entro else "la anulada tiene su salida, y la cubre"))
            continue
        docs, cubren, suyas = salida_con_otra(B, suc, fac, v["Cli"], v["FFac"] - dt.timedelta(days=1), v["FDev"] + dt.timedelta(days=2), entro)
        if suyas:
            con_otra += 1
            print(cabecera + " → NO ES CASO: la salida existe con otra factura «Completa» del mismo cliente (%d)" % suyas)
        else:
            candidatas += 1
            u_candidatas += sum(entro.values())
            print(cabecera + " → SERIA CASO: la anulada no tiene salida, y ninguna otra factura del mismo cliente la cubre "
                             "(facturas de otros clientes con salida de esos productos en esos dias: %d; que cubren lo devuelto: %d)" % (docs, cubren))
    print("\n   la consulta mas lenta: %.1f s (el freno corta a los %d s)" % (lenta, FRENO_S))
    print("\nRESUMEN: por su numero, %d revisadas · no son caso %d · son caso %d · sin aclarar %d" % (len(anuladas), no_es, si_es, sin_saber))
    print("         devoluciones contra una anulada: %d · cubiertas por la salida de la anulada %d · por otra factura del mismo cliente %d · SERIAN CASO %d (%s unidades)" % (
        len(contra), cubiertas, con_otra, candidatas, ("%.2f" % u_candidatas).rstrip("0").rstrip(".")))
    return 0


def main():
    import sic
    dias = 400
    if "--dias" in sys.argv:
        dias = int(sys.argv[sys.argv.index("--dias") + 1])
    desde = (dt.date.today() - dt.timedelta(days=dias)).strftime("%Y%m%d")
    empresa = sys.argv[sys.argv.index("--empresa") + 1].upper() if "--empresa" in sys.argv else "DPE"
    B = sic.OPT if empresa == "OPT" else sic.DPE
    print("revisar_anuladas_dpe · %s · %s · desde el %s · freno de %d s por consulta · solo lectura" % (
        dt.datetime.now().strftime("%Y-%m-%d %H:%M"), empresa, desde, FRENO_S))
    try:
        if "--columnas" in sys.argv:
            columnas(B)
            return 0
        return revisar(B, desde)
    except Corte as e:
        print("\nCORTE: una consulta %s. Por el freno no se pide nada mas." % e)
        return 4
    except RuntimeError as e:
        print("\nMAL: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
