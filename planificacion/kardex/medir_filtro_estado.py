# -*- coding: utf-8 -*-
"""
medir_filtro_estado.py — Antes de quitar el filtro de anuladas del Kardex (direccion, 02/12/2026: «Quita ese filtro en el
mismo arreglo del Kardex: no hace nada, y si alguien lo "arregla" despues, esconderia movimientos»).

El 01/12 se midio que no hace nada con las VENTAS (clase 6). El filtro cruza tambien otras cuatro clases de documento:
recepciones (2), devoluciones (3), despachos (5, 10, 13, 27 a 30) y transacciones (1). Este guion mide, con el mismo cruce
que hace hoy el WMS, que pasa con cada clase:

  - cuantos renglones del kardex dan con algun documento (el cruce «pega»);
  - cuantos saca hoy el filtro (el documento esta en 'C', 'N', 'Anulado' o 'Cancelado');
  - cuantos salen REPETIDOS (el cruce pega con mas de un documento, y el renglon saldria dos veces en el Kardex);
  - que estados tienen de verdad esas tablas.

Si las tres cuentas dan cero en todas las clases, quitar el filtro no cambia un solo renglon del Kardex.

SOLO LECTURA contra el SIC, directo a la base (src/sic.py). Por la salida van solo cuentas, clases y nombres de estado:
ni documentos, ni productos, ni personas.

REGLA DE LA DIRECCION (02/12/2026): lo que va directo a la base corre de dia, con freno: «si una consulta tarda mas de lo
normal, se corta». Cada consulta tiene un tope de 20 s; a la primera que se corta, no se pide nada mas.

    python planificacion/kardex/medir_filtro_estado.py [--dias 400]

Reglas del SIC que cumple: sin CTE, sin comentarios de linea, subconsultas en el FROM, fechas 'YYYYMMDD', SQL Server 2014.
"""
import datetime as dt
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "src"))

FRENO_S = 20
SACA = "('C', 'N', 'Anulado', 'Cancelado')"          # lo que saca hoy el filtro del Kardex

# (nombre, tabla, llave, clases en la consulta de movimientos, clases en la consulta del saldo)
CRUCES = (
    ("ventas", "TvenFacturas", "FacturaID", (6,), (6,)),
    ("recepciones", "TsupRecepcionMercancias", "RecepcionID", (2,), (2,)),
    ("devoluciones", "TvenDevoluciones", "DevolucionID", (3,), (3,)),
    ("despachos", "TinvDespachoMercancias", "DespachoID", (5, 10, 13, 27, 28, 29, 30), (5, 10)),
    ("transacciones", "TinvTransacciones", "TransaccionID", (1,), (1,)),
)


class Corte(Exception):
    pass


def consultar(sql, base):
    """Un SELECT con freno. Devuelve (filas, segundos). Si no termina a tiempo, levanta Corte."""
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
            return [dict(zip(cols, f)) for f in cur.fetchall()], round(time.time() - t, 1)
    except Exception as e:                                      # noqa: BLE001
        texto = str(e)
        if "timeout" in texto.lower() or "HYT00" in texto:
            raise Corte("no termino en %d s" % FRENO_S)
        raise RuntimeError("fallo: " + texto[:160])


def estados(dpe, nombre, tabla):
    filas, seg = consultar("""
        SELECT RTRIM(t.Estado) AS Estado, COUNT(*) AS N
        FROM {b}.dbo.{t} t WITH (NOLOCK)
        GROUP BY RTRIM(t.Estado)""".format(b=dpe, t=tabla), dpe)
    filas = sorted(filas, key=lambda r: -int(r["N"]))
    coincide = [str(r["Estado"]) for r in filas if str(r["Estado"] or "") in ("C", "N", "Anulado", "Cancelado")]
    print("   %-14s %s (%.1f s)" % (nombre + ":", " · ".join("%s %d" % (r["Estado"] or "(vacio)", int(r["N"])) for r in filas) or "(tabla vacia)", seg))
    print("   %-14s de los que saca el filtro, existe: %s" % ("", ", ".join(coincide) or "NINGUNO"))
    return seg


def medir(base, empresa, dpe, desde, nombre, tabla, llave, clases):
    """Con el cruce de hoy (la referencia del movimiento, a numero, contra la llave sola de la tabla de DPE)."""
    filas, seg = consultar("""
        SELECT x.Clase,
               COUNT(*) AS Renglones,
               SUM(CASE WHEN x.Cruces > 0 THEN 1 ELSE 0 END) AS ConCruce,
               SUM(CASE WHEN x.Cruces > 0 AND x.Sacados = x.Cruces THEN 1 ELSE 0 END) AS Desaparecen,
               SUM(CASE WHEN x.Sacados > 0 AND x.Sacados < x.Cruces THEN 1 ELSE 0 END) AS SacadosAMedias,
               SUM(CASE WHEN x.Cruces - x.Sacados > 1 THEN 1 ELSE 0 END) AS Repetidos,
               SUM(CASE WHEN x.Cruces - x.Sacados > 1 THEN x.Cruces - x.Sacados - 1 ELSE 0 END) AS FilasDeMas,
               SUM(CASE WHEN x.Cruces > 0 AND x.Sacados = x.Cruces THEN x.Cantidad ELSE 0 END) AS UnidadesQueDesaparecen
        FROM (SELECT d.ClaseMovimientoID AS Clase, d.Cantidad,
                     (SELECT COUNT(*) FROM {dpe}.dbo.{t} t WITH (NOLOCK)
                       WHERE t.{k} = TRY_CAST(m.DocumentoID AS bigint)) AS Cruces,
                     (SELECT COUNT(*) FROM {dpe}.dbo.{t} t WITH (NOLOCK)
                       WHERE t.{k} = TRY_CAST(m.DocumentoID AS bigint) AND t.Estado IN {saca}) AS Sacados
              FROM {b}.dbo.TinvMovimientos m WITH (NOLOCK)
              JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID
              WHERE m.Fecha >= '{d}' AND m.DocumentoID IS NOT NULL
                AND d.ClaseMovimientoID IN ({c})) x
        GROUP BY x.Clase""".format(b=base, dpe=dpe, t=tabla, k=llave, saca=SACA, d=desde, c=", ".join(str(c) for c in clases)), base)
    tot = {"Renglones": 0, "ConCruce": 0, "Desaparecen": 0, "SacadosAMedias": 0, "Repetidos": 0, "FilasDeMas": 0}
    for r in filas:
        for k in tot:
            tot[k] += int(r[k] or 0)
    unidades = sum(float(r["UnidadesQueDesaparecen"] or 0) for r in filas)
    print("   %s · %-13s clases %-22s renglones %7d · dan con un documento %7d · el filtro saca %d (%.0f u) · a medias %d · repetidos %d (+%d filas) (%.1f s)" % (
        empresa, nombre, ",".join(str(c) for c in clases), tot["Renglones"], tot["ConCruce"], tot["Desaparecen"], unidades,
        tot["SacadosAMedias"], tot["Repetidos"], tot["FilasDeMas"], seg))
    if tot["ConCruce"]:
        # En que estado esta el documento de los renglones que si dan con uno: lo que esconderia un filtro «arreglado».
        filas, seg2 = consultar("""
            SELECT RTRIM(t.Estado) AS Estado, COUNT(*) AS Renglones, SUM(d.Cantidad) AS Unidades
            FROM {b}.dbo.TinvMovimientos m WITH (NOLOCK)
            JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID
            JOIN {dpe}.dbo.{t} t WITH (NOLOCK) ON t.{k} = TRY_CAST(m.DocumentoID AS bigint)
            WHERE m.Fecha >= '{d}' AND m.DocumentoID IS NOT NULL AND d.ClaseMovimientoID IN ({c})
            GROUP BY RTRIM(t.Estado)""".format(b=base, dpe=dpe, t=tabla, k=llave, d=desde, c=", ".join(str(c) for c in clases)), base)
        print("        el documento de esos renglones esta: %s (%.1f s)" % (
            " · ".join("%s %d (%.0f u)" % (r["Estado"] or "(vacio)", int(r["Renglones"]), float(r["Unidades"] or 0))
                       for r in sorted(filas, key=lambda r: -int(r["Renglones"]))), seg2))
        seg = max(seg, seg2)
    return tot, seg


def main():
    dias = 400
    if "--dias" in sys.argv:
        dias = int(sys.argv[sys.argv.index("--dias") + 1])
    import sic
    desde = (dt.date.today() - dt.timedelta(days=dias)).strftime("%Y%m%d")
    print("medir_filtro_estado · %s · %d dias · freno de %d s por consulta · solo lectura" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), dias, FRENO_S))
    lenta, cambia = 0.0, 0
    try:
        print("\n== Los estados que tienen de verdad las cinco tablas (las de DPE, que son las que cruza el Kardex)")
        for nombre, tabla, _llave, _c, _s in CRUCES:
            lenta = max(lenta, estados(sic.DPE, nombre, tabla))
        print("\n== El cruce de hoy, renglon por renglon, desde el %s" % desde)
        for empresa, base in (("DPE", sic.DPE), ("OPT", sic.OPT)):
            for nombre, tabla, llave, clases, _saldo in CRUCES:
                tot, seg = medir(base, empresa, sic.DPE, desde, nombre, tabla, llave, clases)
                lenta = max(lenta, seg)
                cambia += tot["Desaparecen"] + tot["SacadosAMedias"] + tot["Repetidos"]
        # Aparte, y sin tocarlo: el Kardex pide «m.DocumentoID IS NOT NULL». Cuantos renglones deja fuera esa condicion.
        print("\n== Aparte: renglones del kardex cuyo movimiento no tiene documento (el Kardex del WMS no los ensena)")
        for empresa, base in (("DPE", sic.DPE), ("OPT", sic.OPT)):
            filas, seg = consultar("""
                SELECT COUNT(*) AS Renglones, SUM(CASE WHEN m.DocumentoID IS NULL THEN 1 ELSE 0 END) AS SinDocumento
                FROM {b}.dbo.TinvMovimientos m WITH (NOLOCK)
                JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID
                WHERE m.Fecha >= '{d}'""".format(b=base, d=desde), base)
            lenta = max(lenta, seg)
            print("   %s · renglones %d · sin documento %d (%.1f s)" % (empresa, int(filas[0]["Renglones"] or 0), int(filas[0]["SinDocumento"] or 0), seg))
    except Corte as e:
        print("\nCORTE: una consulta %s. Por el freno no se pide nada mas. La medicion queda incompleta." % e)
        return 4
    except RuntimeError as e:
        print("\nMAL: %s" % e)
        return 1
    print("\n   la consulta mas lenta: %.1f s (el freno corta a los %d s)" % (lenta, FRENO_S))
    print("\n" + ("QUITAR EL FILTRO NO CAMBIA NINGUN RENGLON: no saca nada y no repite nada, en ninguna clase."
                  if cambia == 0 else "OJO: quitar el filtro SI cambia %d renglones. Ver arriba cuales clases." % cambia))
    return 0


if __name__ == "__main__":
    sys.exit(main())
