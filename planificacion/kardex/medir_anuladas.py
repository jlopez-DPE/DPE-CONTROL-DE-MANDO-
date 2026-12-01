# -*- coding: utf-8 -*-
"""
medir_anuladas.py — Paso 1 del arreglo del Kardex (plan con visto bueno de la direccion el 01/12/2026):
«medir primero las anuladas: cuantos movimientos de facturas anuladas hay en 90 dias y si mueven algun saldo».

SOLO LECTURA contra el SIC, directo a la base (src/sic.py). Por la salida van solo cuentas: ni documentos, ni productos,
ni nombres.

REGLA DE LA DIRECCION (01/12/2026): «Las mediciones contra el SIC, fuera de horas de trabajo». Este guion se niega a
correr entre las 7:00 a. m. y las 7:00 p. m. Con una orden expresa de la direccion: --con-orden.

    python planificacion/kardex/medir_anuladas.py [--dias 90] [--con-orden]

Lo que contesta:
  1. Que estados tienen las facturas de los ultimos N dias (el Kardex espera 'C', 'N', 'Anulado' y 'Cancelado').
  2. Cuantas facturas que no estan «Completa» tienen movimientos en el kardex, de que clase, y cuantas unidades.
  3. Si esos movimientos se anulan solos: el neto (entradas menos salidas) de todo lo que cuelga del mismo documento.
  4. Cuantas ventas del kardex (clase 6) no dan con ninguna factura ni buscando bien (sucursal + numero de factura).

Reglas del SIC que cumple: sin CTE, sin comentarios de linea, subconsultas en el FROM, fechas 'YYYYMMDD', SQL Server 2014.
Cada consulta tiene tope de tiempo: si no termina, lo dice y sigue con la que viene.
"""
import datetime as dt
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "src"))

TOPE_S = 180                      # tope de cada consulta
TRABAJO = (7, 19)                 # horas de trabajo: de las 7:00 a las 18:59


def de_dia(ahora=None):
    h = (ahora or dt.datetime.now()).hour
    return TRABAJO[0] <= h < TRABAJO[1]


def consultar(sql, base):
    """Un SELECT con tope de tiempo. Devuelve (filas, segundos) o (None, texto del problema)."""
    import sic
    if sic._PROHIBIDO.search(sql) or "--" in sql:
        raise PermissionError("solo lectura, y sin comentarios de linea")
    t = time.time()
    try:
        with sic.conexion(base) as con:
            con.timeout = TOPE_S
            cur = con.cursor()
            cur.execute(sql)
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, f)) for f in cur.fetchall()], round(time.time() - t, 1)
    except Exception as e:                                      # noqa: BLE001
        texto = str(e)
        return None, ("no termino en %d s" % TOPE_S) if ("timeout" in texto.lower() or "HYT00" in texto) else ("fallo: " + texto[:160])


# El movimiento de una venta lleva por documento la sucursal (3 cifras) seguida del numero de factura (8). Asi lo liga
# el Expediente desde el 13/11/2026 (_expSqlFacturasEfecto_).
LIGA = ("m.Documento = CAST(CAST(f.SucursalID AS varchar(10)) + CAST(f.FacturaID AS varchar(20)) AS bigint) "
        "AND m.SucursalID = f.SucursalID")
LLAVE = "CAST(f.SucursalID AS bigint) * 100000000 + f.FacturaID"


def medir(base, empresa, desde):
    print("\n== %s · facturas desde el %s" % (empresa, desde))

    # 1. Los estados.
    filas, seg = consultar("""
        SELECT RTRIM(f.Estado) AS Estado, COUNT(*) AS N
        FROM {b}.dbo.TvenFacturas f WITH (NOLOCK)
        WHERE f.Fecha >= '{d}'
        GROUP BY RTRIM(f.Estado)""".format(b=base, d=desde), base)
    if filas is None:
        print("   1. estados: %s" % seg)
        return
    total = sum(int(r["N"]) for r in filas)
    print("   1. estados de %d facturas (%.1f s): %s" % (
        total, seg, " · ".join("%s %d" % (r["Estado"] or "(vacio)", int(r["N"])) for r in sorted(filas, key=lambda r: -int(r["N"])))))
    no_completas = sum(int(r["N"]) for r in filas if (r["Estado"] or "") != "Completa")
    esperados = {"C", "N", "Anulado", "Cancelado"}
    print("      el Kardex saca los estados %s: de los de arriba, coincide %s" % (
        ", ".join(sorted(esperados)), ", ".join(sorted(e for e in esperados if any((r["Estado"] or "") == e for r in filas))) or "NINGUNO"))
    if not no_completas:
        print("      ninguna factura fuera de «Completa»: no hay nada que medir en esta empresa")
        return

    # 2 y 3. Los movimientos que cuelgan de las que no estan «Completa», y su neto por factura.
    filas, seg = consultar("""
        SELECT {k} AS Llave, RTRIM(f.Estado) AS Estado, d.ClaseMovimientoID AS Clase, RTRIM(cm.Accion) AS Accion,
               COUNT(*) AS Renglones, SUM(d.Cantidad) AS Unidades
        FROM {b}.dbo.TvenFacturas f WITH (NOLOCK)
        JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON {liga}
        JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID
        JOIN {b}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
        WHERE f.Fecha >= '{d}' AND f.Estado <> 'Completa'
        GROUP BY {k}, RTRIM(f.Estado), d.ClaseMovimientoID, RTRIM(cm.Accion)""".format(b=base, d=desde, liga=LIGA, k=LLAVE), base)
    if filas is None:
        print("   2. movimientos de las %d que no estan «Completa»: %s" % (no_completas, seg))
    else:
        por_estado, neto = {}, {}
        for r in filas:
            e = por_estado.setdefault(r["Estado"] or "(vacio)", {"facturas": set(), "renglones": 0, "clases": {}})
            e["facturas"].add(r["Llave"])
            e["renglones"] += int(r["Renglones"])
            c = "clase %s %s" % (r["Clase"], (r["Accion"] or "").lower())
            e["clases"][c] = e["clases"].get(c, 0.0) + float(r["Unidades"] or 0)
            signo = 1.0 if (r["Accion"] or "") == "Entrada" else -1.0
            neto[(r["Estado"] or "(vacio)", r["Llave"])] = neto.get((r["Estado"] or "(vacio)", r["Llave"]), 0.0) + signo * float(r["Unidades"] or 0)
        con = sum(len(e["facturas"]) for e in por_estado.values())
        print("   2. de %d facturas que no estan «Completa», %d tienen movimientos en el kardex (%.1f s)" % (no_completas, con, seg))
        for estado, e in sorted(por_estado.items()):
            print("      %s: %d facturas · %d renglones · %s" % (
                estado, len(e["facturas"]), e["renglones"], " · ".join("%s %.0f u" % (c, u) for c, u in sorted(e["clases"].items()))))
        print("   3. el neto de lo que cuelga de cada una (entradas menos salidas):")
        for estado in sorted(por_estado):
            netos = [v for (e, _), v in neto.items() if e == estado]
            sin_anular = [v for v in netos if abs(v) > 0.0005]
            print("      %s: %d con neto cero (se anularon solas) · %d con neto distinto de cero, que suman %.0f unidades" % (
                estado, len(netos) - len(sin_anular), len(sin_anular), sum(sin_anular)))

    # 4. Las ventas del kardex que no dan con ninguna factura, buscando bien.
    filas, seg = consultar("""
        SELECT COUNT(*) AS Movs,
               SUM(CASE WHEN f.FacturaID IS NULL THEN 1 ELSE 0 END) AS SinFactura,
               SUM(CASE WHEN f.FacturaID IS NOT NULL AND f.Estado <> 'Completa' THEN 1 ELSE 0 END) AS DeNoCompletas
        FROM (SELECT m.MovimientoID, m.Documento, m.SucursalID
              FROM {b}.dbo.TinvMovimientos m WITH (NOLOCK)
              WHERE m.Fecha >= '{d}'
                AND EXISTS (SELECT 1 FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
                            WHERE d.MovimientoID = m.MovimientoID AND d.ClaseMovimientoID = 6)) x
        LEFT JOIN {b}.dbo.TvenFacturas f WITH (NOLOCK)
          ON f.SucursalID = x.SucursalID AND f.FacturaID = x.Documento - CAST(x.SucursalID AS bigint) * 100000000""".format(b=base, d=desde), base)
    if filas is None:
        print("   4. ventas del kardex sin factura: %s" % seg)
    else:
        r = filas[0]
        print("   4. movimientos de venta (clase 6) en el kardex: %d · sin ninguna factura con ese numero: %d · de facturas que no estan «Completa»: %d (%.1f s)" % (
            int(r["Movs"] or 0), int(r["SinFactura"] or 0), int(r["DeNoCompletas"] or 0), seg))


def indices(base, empresa):
    """Para el paso 2 (el cruce nuevo): por que columnas tienen indice las tres tablas. Solo nombres de columnas."""
    filas, seg = consultar("""
        SELECT t.name AS Tabla, i.name AS Indice, i.is_unique AS Unico, c.name AS Columna, ic.key_ordinal AS Orden
        FROM {b}.sys.indexes i
        JOIN {b}.sys.tables t ON t.object_id = i.object_id
        JOIN {b}.sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
        JOIN {b}.sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
        WHERE t.name IN ('TvenFacturasDetalle', 'TvenFacturas', 'TinvMovimientos') AND i.type > 0 AND ic.is_included_column = 0
        ORDER BY t.name, i.name, ic.key_ordinal""".format(b=base), base)
    if filas is None:
        print("\n== %s · indices: %s" % (empresa, seg))
        return
    print("\n== %s · indices de las tres tablas (%.1f s)" % (empresa, seg))
    por = {}
    for r in filas:
        por.setdefault((r["Tabla"], r["Indice"], bool(r["Unico"])), []).append(r["Columna"])
    for (tabla, _indice, unico), cols in sorted(por.items()):
        print("   %s: %s%s" % (tabla, " + ".join(cols), " (unico)" if unico else ""))
    if not por:
        print("   (la cuenta de solo lectura no deja ver los indices)")


def main():
    dias = 90
    if "--dias" in sys.argv:
        dias = int(sys.argv[sys.argv.index("--dias") + 1])
    if de_dia() and "--con-orden" not in sys.argv:
        print("NO CORRE: son horas de trabajo (de 7:00 a. m. a 7:00 p. m.). Regla de la direccion del 01/12/2026: «Las mediciones contra el SIC, fuera de horas de trabajo».")
        return 3
    import sic
    desde = (dt.date.today() - dt.timedelta(days=dias)).strftime("%Y%m%d")
    print("medir_anuladas · %s · %d dias · tope de %d s por consulta · solo lectura" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), dias, TOPE_S))
    for empresa, base in (("DPE", sic.DPE), ("OPT", getattr(sic, "OPT", None) or getattr(sic, "OPTIMAR", None))):
        if not base:
            print("\n== %s: no se cual es su base en src/sic.py" % empresa)
            continue
        medir(base, empresa, desde)
    indices(sic.DPE, "DPE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
