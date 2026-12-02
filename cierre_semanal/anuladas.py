# -*- coding: utf-8 -*-
"""
anuladas.py - R28: la factura anulada con movimiento en el kardex.

Direccion, 02/12/2026 (plan: planificacion/kardex/regla-anuladas-plan.md, con visto bueno ese mismo dia):
«Abre un caso por cada factura anulada cuya salida siga en el kardex, o cuya devolucion haya metido mercancia que nunca
salio con ese documento. Dueño: Sistemas. Los documentos van en el caso, no por chat.» Y al aprobarlo:
  1. La factura que reemplaza: «Completa», mismo cliente y sucursal, desde un dia antes de la anulada hasta un dia
     despues de la devolucion, y que su salida cubra lo devuelto, producto por producto.
  2. Todo cruce de documentos va por la llave entera (tipo de documento + sucursal + numero), nunca por el numero solo.
  3. Las 3 devoluciones del 203 entran como los primeros casos.
  4. La salida sin reversar es critica y cuenta como perdida; la devolucion sin salida es observacion y no cuenta como
     perdida.
  5. Sin linea base. Ventana de 400 dias.

    python anuladas.py --cargar      lee el SIC y rehace mod.der_factura_anulada (es un paso de cargar.py --diario)
    python anuladas.py --medir       las mismas consultas sin escribir nada: filas y segundos de cada una

LA LLAVE ENTERA
    El kardex guarda el documento de un movimiento como la sucursal seguida del numero, sin decir de que clase de
    documento es: una factura y una devolucion de la misma sucursal pueden llevar el mismo numero (los 4 de DPE del
    01/12 eran eso). Por eso cada cruce lleva las tres partes:
      - la salida de una factura: TinvMovimientos.Documento = sucursal+numero, de ESA sucursal, y clase 6 (venta);
      - la entrada de una devolucion: lo mismo con el numero de la devolucion, y clase 7;
      - la devolucion de una factura: TvenDevoluciones por FacturaID + SucursalIDfactura (nunca por el numero solo);
      - la factura del kardex que reemplazo a la anulada: TvenFacturas por SucursalID + FacturaID.

QUE LEE DEL SIC (solo SELECT, directo a la base, con freno de FRENO_S segundos por consulta; DPE y OPT)
    anuladas      TvenFacturas en 'Anulada' de los ultimos r28.dias (400): sucursal, numero, fecha y cliente (su numero;
                  nunca el nombre).
    salidas       lo que cuelga de cada anulada en el kardex con clase 6, por producto (el kardex ya va por el
                  producto principal: lo que se compara es kardex contra kardex).
    devoluciones  las hechas contra cada anulada y su entrada en el kardex (clase 7), por producto.
    reemplazo     solo donde lo devuelto no lo cubre la salida de la anulada: las facturas 'Completa' del mismo cliente
                  y sucursal en la ventana, con su fecha y su salida en el kardex de esos productos. Despues (cubrir),
                  devolucion por devolucion: la cubre una sola factura fechada desde un dia antes de la anulada hasta un
                  dia despues de ESA devolucion, con salida bastante de cada producto; lo que cubre se le descuenta.
                  (02/12/2026: sumar las devoluciones y pedirle a una factura que las cubriera todas sacaba un cuarto
                  caso que no lo era: tres devoluciones de una anulada, cada una con su factura.)
    Restricciones del SIC (SQL Server 2014): sin CTE ni comentarios de linea, subconsultas en el FROM, fechas 'YYYYMMDD'.

LO QUE DECIDE (juzgar, funcion pura), por factura anulada y producto
    SALIDA SIN REVERSAR    salio - metio > 0: la salida de la anulada sigue en el kardex y lo devuelto contra ella no
                           la cubre. Critico (B), perdida.
    DEVOLUCION SIN SALIDA  metio - salio > 0 y ninguna factura que la reemplazo cubre esa diferencia de ese producto.
                           Observacion (A), no es perdida.
    La que la reemplazo solo cuenta para la devolucion sin salida (decidido al programarlo, 02/12/2026): una factura
    nueva con su propia salida no reversa la salida de la anulada; seria la misma mercancia saliendo dos veces.

EL CASO
    Uno por factura anulada (documento_erp = «sucursal-numero»; la regla dice que es una factura anulada), un renglon
    por producto. Area Sistemas, plazo de 7 dias habiles (70 horas habiles). El monto es la diferencia por el costo del
    movimiento del kardex. Sin linea base: lo del primer dia es caso. Se cierra solo («Desaparecida») cuando deja de
    cumplirse, pero solo si su factura sigue dentro de la ventana: lo que sale de la ventana no desaparece por eso.
"""
import argparse
import datetime as dt
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent))

import base as B          # noqa: E402

REGLA = "R28"
EMPRESAS = (("DPE", "dbSICdPlasticosEdison2020"), ("OPT", "dbSICOptimar"))
DIAS = 400
FRENO_S = 20
TOL = 0.0001
SLA_HORAS = 70            # 7 dias habiles de 10 horas (reglas.vence)
SALIDA, DEVOLUCION = "SALIDA SIN REVERSAR", "DEVOLUCIÓN SIN SALIDA"
SEVERIDAD = {SALIDA: "B", DEVOLUCION: "A"}
TABLA_ORIGEN = "TvenFacturas.anuladas"


class Corte(Exception):
    """Una consulta al SIC no termino dentro del freno."""


# ── las consultas al SIC ────────────────────────────────────────────────────

def _f(d):
    return d.strftime("%Y%m%d")


def _txt(v):
    return "" if v is None else str(v).strip()


def _lista(valores):
    return ", ".join("'%s'" % _txt(v).replace("'", "") for v in sorted(valores))


def _anuladas_from(b, desde):
    """La subconsulta de las anuladas de la ventana, con el numero con que las guarda el kardex."""
    return ("(SELECT f.SucursalID AS Suc, f.FacturaID AS Fac, "
            "CAST(CAST(f.SucursalID AS varchar(10)) + CAST(f.FacturaID AS varchar(20)) AS bigint) AS Doc "
            "FROM {b}.dbo.TvenFacturas f WITH (NOLOCK) WHERE f.Fecha >= '{d}' AND f.Estado = 'Anulada')").format(b=b, d=_f(desde))


def sql_anuladas(b, desde):
    return ("SELECT f.SucursalID AS Suc, f.FacturaID AS Fac, f.Fecha, f.ClienteID AS Cli "
            "FROM {b}.dbo.TvenFacturas f WITH (NOLOCK) WHERE f.Fecha >= '{d}' AND f.Estado = 'Anulada'").format(b=b, d=_f(desde))


def sql_salidas(b, desde):
    """La salida de venta (clase 6) con el numero de cada anulada, de su misma sucursal."""
    return ("SELECT a.Suc, a.Fac, d.ArticuloID AS Art, MIN(d.AlmacenID) AS Alm, ABS(SUM(d.Cantidad)) AS Cant, MAX(d.Costo) AS Costo "
            "FROM " + _anuladas_from(b, desde) + " a "
            "JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.Documento = a.Doc AND m.SucursalID = a.Suc "
            "JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID "
            "WHERE d.ClaseMovimientoID = 6 "
            "GROUP BY a.Suc, a.Fac, d.ArticuloID").format(b=b)


def sql_devoluciones(b, desde):
    """Las devoluciones hechas contra cada anulada (por FacturaID + SucursalIDfactura) y su entrada (clase 7), que cuelga
    del numero de la devolucion en la sucursal de la devolucion. Una devolucion sin entrada sale con Art vacio."""
    return ("SELECT x.SucFac, x.Fac, x.SucDev, x.Dev, x.FDev, d.ArticuloID AS Art, MIN(d.AlmacenID) AS Alm, "
            "ABS(SUM(d.Cantidad)) AS Cant, MAX(d.Costo) AS Costo "
            "FROM (SELECT v.SucursalIDfactura AS SucFac, v.FacturaID AS Fac, v.SucursalID AS SucDev, v.DevolucionID AS Dev, v.Fecha AS FDev, "
            "CAST(CAST(v.SucursalID AS varchar(10)) + CAST(v.DevolucionID AS varchar(20)) AS bigint) AS Doc "
            "FROM {b}.dbo.TvenDevoluciones v WITH (NOLOCK) "
            "JOIN {b}.dbo.TvenFacturas f WITH (NOLOCK) ON f.FacturaID = v.FacturaID AND f.SucursalID = v.SucursalIDfactura "
            "WHERE f.Fecha >= '{d}' AND f.Estado = 'Anulada') x "
            "LEFT JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.Documento = x.Doc AND m.SucursalID = x.SucDev "
            "LEFT JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID AND d.ClaseMovimientoID = 7 "
            "GROUP BY x.SucFac, x.Fac, x.SucDev, x.Dev, x.FDev, d.ArticuloID").format(b=b, d=_f(desde))


def sql_reemplazo(b, suc, fac, cliente, d1, d2, articulos):
    """Las facturas 'Completa' del mismo cliente y sucursal con fecha en [d1, d2), sin la anulada, y su salida (clase 6)
    de esos productos en el kardex: por producto y factura."""
    return ("SELECT d.ArticuloID AS Art, f.FacturaID AS Fac, MIN(f.Fecha) AS Fecha, ABS(SUM(d.Cantidad)) AS Cant "
            "FROM (SELECT f0.SucursalID, f0.FacturaID, f0.Fecha, "
            "CAST(CAST(f0.SucursalID AS varchar(10)) + CAST(f0.FacturaID AS varchar(20)) AS bigint) AS Doc "
            "FROM {b}.dbo.TvenFacturas f0 WITH (NOLOCK) "
            "WHERE f0.SucursalID = {s} AND f0.ClienteID = '{c}' AND f0.Estado = 'Completa' "
            "AND f0.Fecha >= '{d1}' AND f0.Fecha < '{d2}' AND f0.FacturaID <> {fac}) f "
            "JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.Documento = f.Doc AND m.SucursalID = f.SucursalID "
            "JOIN {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) ON d.MovimientoID = m.MovimientoID "
            "WHERE d.ClaseMovimientoID = 6 AND d.ArticuloID IN ({l}) "
            "GROUP BY d.ArticuloID, f.FacturaID").format(b=b, s=int(suc), c=_txt(cliente).replace("'", ""), d1=_f(d1), d2=_f(d2),
                                                       fac=int(fac), l=_lista(articulos))


def consultar_sic(sql, base_erp, freno=FRENO_S):
    """Un SELECT al SIC con freno: (filas como dicts, segundos). Se niega a lo que src.sic niega y a lo que el SIC no acepta."""
    from src import sic
    if sic._PROHIBIDO.search(sql) or "--" in sql or sql.lstrip().upper().startswith("WITH"):
        raise PermissionError("consulta al SIC rechazada: solo SELECT, sin comentarios de linea ni CTE")
    t0 = time.perf_counter()
    try:
        with sic.conexion(base_erp) as con:
            con.timeout = int(freno)
            cur = con.cursor()
            cur.execute(sql)
            nombres = [c[0] for c in cur.description]
            filas = [dict(zip(nombres, f)) for f in cur.fetchall()]
    except Exception as e:                      # noqa: BLE001
        if "timeout" in str(e).lower() or "HYT00" in str(e):
            raise Corte("una consulta no termino en %d s" % freno)
        raise
    return filas, time.perf_counter() - t0


# ── juntar y juzgar (funciones puras) ───────────────────────────────────────

def _dia(v):
    if v is None:
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    return dt.date.fromisoformat(str(v)[:10])


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if x != x else x


def juntar(anuladas, salidas, devoluciones):
    """
    {(suc, fac): {fecha, cliente, devoluciones: [(suc, dev, fecha)], por_dev: {(suc, dev, fecha): {art: metio}},
                  productos: {art: {salio, metio, alm, costo}}}}
    de las anuladas con algo en el kardex (una salida o una entrada de devolucion). Funcion pura.
    """
    base = {(int(a["Suc"]), int(a["Fac"])): {"fecha": _dia(a["Fecha"]), "cliente": _txt(a["Cli"])} for a in anuladas}
    out = {}

    def producto(k, art):
        f = out.setdefault(k, dict(base.get(k, {"fecha": None, "cliente": ""}), devoluciones=[], por_dev={}, productos={}))
        return f["productos"].setdefault(art, {"salio": 0.0, "metio": 0.0, "alm": None, "costo": None})

    for s in salidas:
        k, art = (int(s["Suc"]), int(s["Fac"])), _txt(s["Art"])
        if not art or k not in base:
            continue
        p = producto(k, art)
        p["salio"] += _num(s["Cant"])
        p["alm"] = p["alm"] or (int(s["Alm"]) if s.get("Alm") is not None else None)
        p["costo"] = p["costo"] if p["costo"] else (_num(s.get("Costo")) or None)
    for v in devoluciones:
        k = (int(v["SucFac"]), int(v["Fac"]))
        if k not in base:
            continue
        dev = (int(v["SucDev"]), int(v["Dev"]), _dia(v["FDev"]))
        art = _txt(v.get("Art"))
        if not art:
            if k in out and dev not in out[k]["devoluciones"]:
                out[k]["devoluciones"].append(dev)
            continue
        p = producto(k, art)
        if dev not in out[k]["devoluciones"]:
            out[k]["devoluciones"].append(dev)
        p["metio"] += _num(v["Cant"])
        pd = out[k]["por_dev"].setdefault(dev, {})
        pd[art] = pd.get(art, 0.0) + _num(v["Cant"])
        p["alm"] = p["alm"] or (int(v["Alm"]) if v.get("Alm") is not None else None)
        p["costo"] = p["costo"] if p["costo"] else (_num(v.get("Costo")) or None)
    return out


def falta_cubrir(productos):
    """{art: lo devuelto que la salida de la anulada no cubre}, solo lo que pasa de TOL. Funcion pura."""
    return {a: round(p["metio"] - p["salio"], 4) for a, p in productos.items() if p["metio"] - p["salio"] > TOL}


def ventana_reemplazo(fecha_anulada, devoluciones):
    """[desde, hasta): de un dia antes de la anulada a un dia despues de la ultima devolucion (hasta = ese dia + 1)."""
    ultima = max((d[2] for d in devoluciones if d[2]), default=fecha_anulada)
    return fecha_anulada - dt.timedelta(days=1), ultima + dt.timedelta(days=2)


def cubrir(fecha_anulada, por_dev, falta, reemplazos):
    """
    Lo devuelto que cubre una factura que la reemplazo, devolucion por devolucion (direccion, 02/12/2026: «desde un dia
    antes de la anulada hasta un dia despues de la devolucion, y que su salida cubra lo devuelto, producto por producto»).

    Cada devolucion, por fecha, y cada producto suyo que falta cubrir: la cubre UNA factura «Completa» del mismo cliente y
    sucursal (las de `reemplazos`: Art, Fac, Fecha, Cant) fechada en [un dia antes de la anulada, un dia despues de ESA
    devolucion], cuya salida de ese producto, lo que le quede, alcance para lo devuelto. Lo que una factura cubre se le
    descuenta: la misma mercancia no cubre dos devoluciones. Devuelve {art: (cubierto, [facturas usadas])}. Funcion pura.
    """
    queda, fecha_de = {}, {}
    for r in reemplazos:
        fac, art = int(r["Fac"]), _txt(r["Art"])
        queda.setdefault(fac, {})
        queda[fac][art] = queda[fac].get(art, 0.0) + _num(r["Cant"])
        fecha_de[fac] = _dia(r.get("Fecha"))
    desde = fecha_anulada - dt.timedelta(days=1) if fecha_anulada else None
    cubierto, usadas = {}, {}
    for dev in sorted(por_dev, key=lambda d: (d[2] or dt.date.max, d[0], d[1])):
        hasta = dev[2] + dt.timedelta(days=2) if dev[2] else None
        for art, cant in sorted(por_dev[dev].items()):
            if art not in falta or cant <= TOL:
                continue
            cands = [fac for fac, q in queda.items()
                     if q.get(art, 0.0) + TOL >= cant and fecha_de.get(fac) and (desde is None or fecha_de[fac] >= desde)
                     and (hasta is None or fecha_de[fac] < hasta)]
            if not cands:
                continue
            fac = max(cands, key=lambda x: (queda[x][art], -x))
            queda[fac][art] -= cant
            cubierto[art] = cubierto.get(art, 0.0) + cant
            if fac not in usadas.setdefault(art, []):
                usadas[art].append(fac)
    return {art: (round(cubierto.get(art, 0.0), 4), usadas.get(art, [])) for art in falta}


def juzgar(p):
    """
    El tipo de un producto de una anulada (SALIDA, DEVOLUCION o None) y su diferencia (metio - salio). Funcion pura.
    p: {salio, metio, con_otra}: con_otra es lo devuelto de ese producto que cubre una factura que la reemplazo (cubrir).
    """
    dif = round(p["metio"] - p["salio"], 4)
    if dif < -TOL:
        return SALIDA, dif
    if dif > TOL and p.get("con_otra", 0.0) + TOL < dif:
        return DEVOLUCION, dif
    return None, dif


# ── la carga ────────────────────────────────────────────────────────────────

def leer_empresa(base_erp, desde, consultar=None):
    """Lo de una empresa: (filas para mod.der_factura_anulada sin empresa ni hora, {consulta: (filas, segundos)})."""
    consultar = consultar or consultar_sic
    medido = {}
    anuladas, medido["anuladas"] = consultar(sql_anuladas(base_erp, desde), base_erp)
    salidas, medido["salidas"] = consultar(sql_salidas(base_erp, desde), base_erp)
    devoluciones, medido["devoluciones"] = consultar(sql_devoluciones(base_erp, desde), base_erp)
    medido = {k: (len(x), s) for k, x, s in (("anuladas", anuladas, medido["anuladas"]), ("salidas", salidas, medido["salidas"]),
                                               ("devoluciones", devoluciones, medido["devoluciones"]))}
    juntas = juntar(anuladas, salidas, devoluciones)
    n_rep, s_rep = 0, 0.0
    filas = []
    for (suc, fac), f in sorted(juntas.items()):
        falta = falta_cubrir(f["productos"])
        otra = {}
        if falta and f["fecha"] and f["cliente"]:
            d1, d2 = ventana_reemplazo(f["fecha"], f["devoluciones"])
            rep, s = consultar(sql_reemplazo(base_erp, suc, fac, f["cliente"], d1, d2, falta), base_erp)
            n_rep, s_rep = n_rep + 1, max(s_rep, s)
            otra = cubrir(f["fecha"], f["por_dev"], falta, rep)
        devs = sorted(f["devoluciones"], key=lambda d: (d[2] or dt.date.min, d[0], d[1]))
        for art, p in sorted(f["productos"].items()):
            con_otra, facs_otra = otra.get(art, (0.0, []))
            filas.append({"sucursal_id": suc, "factura_id": fac, "articulo_id": art[:20], "fecha": f["fecha"],
                          "cliente_id": f["cliente"][:20] or None, "almacen_id": p["alm"], "salio": round(p["salio"], 4),
                          "metio": round(p["metio"], 4), "con_otra": round(con_otra, 4),
                          "otra_factura": (", ".join("%d-%d" % (suc, x) for x in facs_otra))[:200] or None,
                          "devoluciones": (", ".join("%d-%d" % (d[0], d[1]) for d in devs))[:200] or None,
                          "ultima_devolucion": max((d[2] for d in devs if d[2]), default=None),
                          "costo": round(p["costo"], 4) if p["costo"] else None})
    medido["reemplazo"] = (n_rep, s_rep)
    return filas, medido


COLUMNAS = ("empresa", "sucursal_id", "factura_id", "articulo_id", "fecha", "cliente_id", "almacen_id", "salio", "metio", "con_otra",
            "otra_factura", "devoluciones", "ultima_devolucion", "costo", "cargado_ts")


def cargar(cur=None, consultar=None, hoy=None, escribir=True):
    """
    Rehace mod.der_factura_anulada, empresa por empresa. Una empresa cuya lectura falla (o se corta) se queda con lo que
    tenia: la regla sigue viendo lo de la ultima lectura buena y no cierra nada por un SIC que no contesto.
    `cur`: el de quien llama (los bancos, dentro de su transaccion); sin el, abre su conexion. Devuelve {empresa: resumen}.
    """
    if cur is None:
        with B.conexion() as con:
            return cargar(con.cursor(), consultar, hoy, escribir)
    import reglas as R
    hoy = hoy or dt.date.today()
    dias = int(R.parametro(cur, "r28.dias", DIAS))
    desde = hoy - dt.timedelta(days=dias)
    out = {}
    for emp, base_erp in EMPRESAS:
        ahora = dt.datetime.now().replace(microsecond=0)
        lote = None
        if escribir:
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id VALUES (?, ?, 'completa', ?, ?, 'corriendo')""",
                        "ERP_" + emp, TABLA_ORIGEN, dt.datetime.combine(desde, dt.time()), ahora)
            lote = cur.fetchone()[0]
        t0 = time.perf_counter()
        try:
            filas, medido = leer_empresa(base_erp, desde, consultar)
        except Exception as e:                  # noqa: BLE001
            texto = "%s: %s" % (type(e).__name__, str(e)[:300])
            if escribir:
                cur.execute("""UPDATE ctl.extraccion SET fin_ts = ?, estado = 'error', error = ?, segundos = ? WHERE extraccion_id = ?""",
                            dt.datetime.now().replace(microsecond=0), texto, round(time.perf_counter() - t0, 3), lote)
            out[emp] = {"error": texto}
            print("  %s: NO se leyó (%s). Se queda lo de la última lectura buena." % (emp, texto))
            continue
        if escribir:
            cur.execute("DELETE FROM mod.der_factura_anulada WHERE empresa = ?", emp)
            for f in filas:
                f = dict(f, empresa=emp, cargado_ts=ahora)
                cur.execute("INSERT INTO mod.der_factura_anulada (%s) VALUES (%s)" % (", ".join(COLUMNAS), ", ".join("?" * len(COLUMNAS))),
                            *[f[c] for c in COLUMNAS])
            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok', segundos = ?
                           WHERE extraccion_id = ?""", medido["anuladas"][0], len(filas), dt.datetime.now().replace(microsecond=0),
                        round(time.perf_counter() - t0, 3), lote)
        lenta = max(s for _, s in medido.values())
        out[emp] = {"anuladas": medido["anuladas"][0], "con_algo": len({(f["sucursal_id"], f["factura_id"]) for f in filas}),
                    "renglones": len(filas), "reemplazo": medido["reemplazo"][0], "lenta": lenta}
        print("  %s: %d anuladas en %d días · %d con algo en el kárdex (%d renglones) · %d buscaron la que la reemplazó · "
              "la consulta más lenta, %.1f s" % (emp, medido["anuladas"][0], dias, out[emp]["con_algo"], len(filas),
                                                 medido["reemplazo"][0], lenta))
    return out


# ── la regla ────────────────────────────────────────────────────────────────

def r28(cur, ejecucion_id, inicio_ts, hoy=None):
    """
    R28 sobre mod.der_factura_anulada: un renglon por producto de cada anulada que cumple (juzgar). Sin linea base.
    Devuelve la cuenta {filas, SALIDA, DEVOLUCION, fuera_alcance, nuevo, sigue, reabierto, desaparecidos}.
    """
    import reglas as R
    hoy = hoy or dt.date.today()
    alcance = {int(r[0]) for r in cur.execute("SELECT almacen_id FROM mod.dim_almacen WHERE en_alcance = 1").fetchall()}
    cuenta = {"filas": 0, SALIDA: 0, DEVOLUCION: 0, "fuera_alcance": 0, "nuevo": 0, "sigue": 0, "reabierto": 0}
    filas = cur.execute("""SELECT empresa, sucursal_id, factura_id, articulo_id, fecha, cliente_id, almacen_id, salio, metio, con_otra,
                                  otra_factura, devoluciones, ultima_devolucion, costo
                           FROM mod.der_factura_anulada ORDER BY empresa, sucursal_id, factura_id, articulo_id""").fetchall()
    for r in filas:
        cuenta["filas"] += 1
        p = {"salio": float(r[7] or 0), "metio": float(r[8] or 0), "con_otra": float(r[9] or 0)}
        tipo, dif = juzgar(p)
        if not tipo:
            continue
        almacen = int(r[6]) if r[6] is not None else int(r[1])
        if alcance and almacen not in alcance:
            cuenta["fuera_alcance"] += 1
            continue
        cuenta[tipo] += 1
        doc = "%d-%d" % (int(r[1]), int(r[2]))
        costo = float(r[13]) if r[13] is not None else None
        fecha = r[4]
        if tipo == SALIDA:
            lectura = ("salieron %s con su número (clase 6) y lo devuelto contra ella metió %s: quedan %s sin reversar"
                       % (_u(p["salio"]), _u(p["metio"]), _u(-dif)))
        else:
            lectura = ("las devoluciones hechas contra ella (%s) metieron %s y con su número salieron %s; ninguna factura «Completa» "
                       "del mismo cliente y sucursal, de esos días, sacó la diferencia" % (_txt(r[11]) or "—", _u(p["metio"]), _u(p["salio"])))
        rr = R.registrar(cur, ejecucion_id, {
            "regla_id": REGLA, "severidad": SEVERIDAD[tipo], "tipo": tipo, "empresa": _txt(r[0]), "almacen_id": almacen,
            "articulo_id": _txt(r[3]), "documento_erp": doc, "cantidad_esperada": round(p["salio"], 4),
            "cantidad_observada": round(p["metio"], 4), "diferencia": dif,
            "rd_impacto": round(abs(dif) * costo, 2) if costo else None,
            "semana_hecho": R._semana(fecha) if fecha else None, "sla_horas": SLA_HORAS, "area": "Sistemas",
            "tercero": ("Cliente %s" % _txt(r[5])) if _txt(r[5]) else None,
            "detalle": "Factura anulada %s del %s (%s): %s." % (doc, fecha.strftime("%d/%m/%Y") if fecha else "—", _txt(r[0]), lectura)})
        cuenta[rr] += 1
    # Lo que ya no se cumple se cierra solo, pero solo dentro de la ventana: una factura que sale de los 400 dias no
    # desaparece por eso (su caso sigue abierto hasta que alguien lo cierre).
    dias = int(R.parametro(cur, "r28.dias", DIAS))
    cuenta["desaparecidos"] = R.marcar_desaparecidas(cur, ejecucion_id, REGLA, inicio_ts,
                                                     (hoy - dt.timedelta(days=dias)).isoformat(), hoy.isoformat())
    return cuenta


def _u(x):
    return ("%.4f" % x).rstrip("0").rstrip(".")


def renglon(c):
    """La linea de la bitacora de reglas.py."""
    return ("R28: %d productos de facturas anuladas con algo en el kárdex · %d salidas sin reversar, %d devoluciones sin salida"
            "%s · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
            % (c["filas"], c[SALIDA], c[DEVOLUCION], (" · %d fuera del alcance" % c["fuera_alcance"]) if c["fuera_alcance"] else "",
               c["nuevo"], c["sigue"], c["reabierto"], c["desaparecidos"]))


def main():
    p = argparse.ArgumentParser(description="R28: las facturas anuladas con movimiento en el kardex")
    p.add_argument("--cargar", action="store_true", help="lee el SIC y rehace mod.der_factura_anulada")
    p.add_argument("--medir", action="store_true", help="las mismas consultas sin escribir: filas y segundos")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    if not (a.cargar or a.medir):
        p.print_help()
        return 2
    B.CFG.exigir("erp", programa="la carga de las anuladas")
    try:
        r = cargar(escribir=not a.medir)
    except Corte as e:
        print("CORTE: %s" % e)
        return 4
    return 1 if any("error" in v for v in r.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
