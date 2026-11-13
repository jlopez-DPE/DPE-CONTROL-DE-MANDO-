# -*- coding: utf-8 -*-
"""
cargar_oc.py - Las ordenes de compra del SIC para el cierre (etapa 6, F1): las
pendientes, el historial del ultimo anio y el plazo de cada proveedor (P90),
con el mismo calculo que citas.parametros_desde del servicio de recepcion.

    python cargar_oc.py              las pendientes (siempre) y, una vez por dia, el historial y el plazo
    python cargar_oc.py --historial  el historial y el plazo aunque ya se hayan hecho hoy
    python cargar_oc.py --medir      cada consulta al SIC con su tope de tiempo: cuanto tarda y cuantas filas;
                                     no escribe nada

QUE LEE DEL SIC (solo SELECT, por src.sic; DPE y OPT)

    pendientes  TsupOrdenesCompras en 'Abierta' con algo por recibir: por
                articulo, lo pedido (Cantidad + Oferta) contra lo recibido en
                sus recepciones, la misma cuenta que hace el servicio
                (sic_lectura.sql_oc); una OC es pendiente si algun articulo
                tiene mas de 0.01 por recibir. De cualquier fecha.
    historial   TsupOrdenesCompras desde hace oc.semanas + 2 semanas (52 + 2),
                como citas.sql_oc.
    entradas    TsupRecepcionMercancias en 'Completa' desde la misma fecha,
                como citas.sql_recepciones.

    Las restricciones del SIC (SQL Server 2014): sin CTE ni comentarios de
    linea, subconsultas en el FROM, fechas 'YYYYMMDD'. Aqui no se compara texto
    entre bases, asi que no hace falta COLLATE DATABASE_DEFAULT. Cada consulta
    corre con tope de tiempo (consultar_medido) y su duracion queda en
    ctl.extraccion.

EL PLAZO (decision 7 del plan de la etapa 6)

    plazos(oc, entradas, hoy) es la seccion 2 de citas.parametros_desde: los
    dias de la fecha de la OC a su primera entrada completa en el SIC, por
    proveedor (por nombre, como citas), sin las OC canceladas o anuladas ni las
    de Optimar y D Plasticos Edison; P25, mediana, P75 y P90 interpolados. La
    llave de la primera entrada lleva la empresa (los numeros de OC se repiten
    entre DPE y OPT): con una sola empresa da exactamente lo de citas, y
    banco_oc.py lo mide.

    El plazo de vigilancia es el P90 si el proveedor tiene la muestra minima
    de citas (oc.muestra_minima, 5 OC con entrada); si no, oc.dias_sin_historial
    (15).

LA OC ATRASADA (regla del 10/11/2026, pendientes_vigiladas)

    Atrasada: la OC pendiente que NO tuvo ninguna entrada en el SIC (ninguna
    recepcion que no este anulada) y cuya edad paso el plazo de su proveedor.
    La que tuvo entrega parcial no es atrasada: va en una sola linea, «N OC con
    saldo pendiente», sin lista. Quedan fuera las de mas de oc.dias_fuera (180)
    dias, las de importacion (las de Optimar, oc.empresas_importacion, y las
    del almacen 102, oc.sucursales_importacion: GUANGZHOU y las demas de
    afuera) y las de un almacen fuera del alcance del cierre (el 204). Las de
    importacion tampoco entran en el P90.
"""
import argparse
import datetime as dt
import hashlib
import re
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
sys.path.insert(0, str(RAIZ))

import base as B          # noqa: E402

EMPRESAS = (("DPE", "dbSICdPlasticosEdison2020"), ("OPT", "dbSICOptimar"))
EXCLUIR_PROVEEDORES = ("OPTIMAR", "D PLASTICOS EDISON")      # los mismos que citas.py
POR_OMISION = {"semanas": 52, "muestra_minima": 5, "plazo_real_dias": 2, "dias_sin_historial": 15, "dias_fuera": 180,
               "empresas_importacion": ("OPT",), "sucursales_importacion": (102,)}
TOPE_SEG = 120
LOTE = 500


# ── las consultas al SIC ────────────────────────────────────────────────────
def sql_pendientes(b):
    return ("SELECT oc.OrdenID, oc.Fecha, oc.ProveedorID, p.Nombre, oc.SucursalID, oc.Estado, t.Lineas, t.LineasPendientes, t.Pedido, t.Pendiente, t.Recibido "
            "FROM (SELECT x.OrdenID, COUNT(*) AS Lineas, "
            "SUM(CASE WHEN (x.Cantidad + x.Oferta) - (ISNULL(r.RecCantidad, 0) + ISNULL(r.RecOferta, 0)) > 0.01 THEN 1 ELSE 0 END) AS LineasPendientes, "
            "SUM(x.Cantidad + x.Oferta) AS Pedido, "
            "SUM(CASE WHEN (x.Cantidad + x.Oferta) - (ISNULL(r.RecCantidad, 0) + ISNULL(r.RecOferta, 0)) > 0.01 "
            "THEN (x.Cantidad + x.Oferta) - (ISNULL(r.RecCantidad, 0) + ISNULL(r.RecOferta, 0)) ELSE 0 END) AS Pendiente, "
            "SUM(ISNULL(r.RecValida, 0)) AS Recibido "
            "FROM (SELECT d.OrdenID, d.ArticuloID, SUM(d.Cantidad) AS Cantidad, SUM(ISNULL(d.CantidadOferta, 0)) AS Oferta "
            "FROM {b}.dbo.TsupOrdenesComprasDetalle d WITH (NOLOCK) INNER JOIN {b}.dbo.TsupOrdenesCompras o WITH (NOLOCK) ON o.OrdenID = d.OrdenID "
            "WHERE o.Estado = 'Abierta' GROUP BY d.OrdenID, d.ArticuloID) x "
            "LEFT JOIN (SELECT rm.OrdenID, rd.ArticuloID, SUM(rd.Cantidad) AS RecCantidad, SUM(ISNULL(rd.CantidadOferta, 0)) AS RecOferta, "
            "SUM(CASE WHEN rm.Estado IN ('Anulada', 'Cancelada') THEN 0 ELSE rd.Cantidad + ISNULL(rd.CantidadOferta, 0) END) AS RecValida "
            "FROM {b}.dbo.TsupRecepcionMercanciasDetalle rd WITH (NOLOCK) INNER JOIN {b}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rm.RecepcionID = rd.RecepcionID "
            "INNER JOIN (SELECT o2.OrdenID FROM {b}.dbo.TsupOrdenesCompras o2 WITH (NOLOCK) WHERE o2.Estado = 'Abierta') ab ON ab.OrdenID = rm.OrdenID "
            "GROUP BY rm.OrdenID, rd.ArticuloID) r ON r.OrdenID = x.OrdenID AND r.ArticuloID = x.ArticuloID "
            "GROUP BY x.OrdenID) t "
            "INNER JOIN {b}.dbo.TsupOrdenesCompras oc WITH (NOLOCK) ON oc.OrdenID = t.OrdenID "
            "LEFT JOIN {b}.dbo.TsupProveedores p WITH (NOLOCK) ON p.ProveedorID = oc.ProveedorID "
            "WHERE t.LineasPendientes > 0").format(b=b)


def sql_historial(b, desde):
    """La de citas.sql_oc: las cabeceras de OC desde `desde` ('YYYYMMDD')."""
    return ("SELECT oc.OrdenID, oc.Fecha, oc.ProveedorID, p.Nombre, oc.SucursalID, oc.Estado FROM {b}.dbo.TsupOrdenesCompras oc WITH (NOLOCK) "
            "LEFT JOIN {b}.dbo.TsupProveedores p WITH (NOLOCK) ON p.ProveedorID = oc.ProveedorID WHERE oc.Fecha >= '{d}'").format(b=b, d=desde)


def sql_entradas(b, desde):
    """La de citas.sql_recepciones: las entradas completas desde `desde` ('YYYYMMDD')."""
    return ("SELECT rm.RecepcionID, rm.Fecha, rm.MODIFICADO, rm.OrdenID, rm.ProveedorID, p.Nombre, rm.SucursalID, rm.Estado "
            "FROM {b}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) LEFT JOIN {b}.dbo.TsupProveedores p WITH (NOLOCK) ON p.ProveedorID = rm.ProveedorID "
            "WHERE rm.Fecha >= '{d}' AND rm.Estado = 'Completa'").format(b=b, d=desde)


def revisar_sql(sql):
    """Las restricciones del SIC, comprobadas antes de mandar la consulta: un SELECT, sin CTE ni comentarios, fechas 'YYYYMMDD'."""
    s = sql.strip()
    malas = []
    if not s.upper().startswith("SELECT"):
        malas.append("no empieza con SELECT")
    if re.search(r"^\s*WITH\s|\)\s*WITH\s+\w+\s+AS\s*\(", s, re.I):
        malas.append("usa CTE")
    if "--" in s or "/*" in s:
        malas.append("lleva comentarios")
    if re.search(r"'\d{4}-\d{2}-\d{2}", s):
        malas.append("fecha con guiones (va 'YYYYMMDD')")
    return malas


def consultar_medido(sql, base_erp, tope=TOPE_SEG):
    """Un SELECT al SIC con tope de tiempo: (filas como dicts, segundos). Se niega a lo que src.sic niega y a lo que revisar_sql objeta."""
    from src import sic
    malas = revisar_sql(sql)
    if malas:
        raise ValueError("consulta al SIC rechazada: " + ", ".join(malas))
    if sic._PROHIBIDO.search(sql):
        raise PermissionError("consulta al SIC con una sentencia de escritura")
    t0 = time.perf_counter()
    with sic.conexion(base_erp) as con:
        con.timeout = int(tope)
        cur = con.cursor()
        cur.execute(sql)
        nombres = [c[0] for c in cur.description]
        filas = [dict(zip(nombres, f)) for f in cur.fetchall()]
    return filas, time.perf_counter() - t0


# ── el plazo: la seccion 2 de citas.parametros_desde ───────────────────────
def _fecha(v):
    if v is None or v == "":
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v)[:10])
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


def _nombre(f):
    return re.sub(r"\s+", " ", str(f.get("Nombre") or "")).strip() or ("ID " + str(f.get("ProveedorID")))


def _orden(v):
    if v is None:
        return ""
    if isinstance(v, float):
        if v != v:
            return ""
        if v == int(v):
            v = int(v)
    return str(v).strip()


def plazos(oc, entradas, hoy, reglas=None):
    """
    {nombre: {id, n, mediana, P25, P75, P90, con_plazo}}: los dias de la OC a su primera entrada completa, por proveedor.
    oc: filas {OrdenID, Fecha, ProveedorID, Nombre, Estado[, empresa]}; entradas: {Fecha, OrdenID, Estado[, empresa]}. Funcion pura.
    """
    r = dict(POR_OMISION, **(reglas or {}))
    desde = hoy - dt.timedelta(weeks=int(r["semanas"]))
    primera = {}
    for f in entradas:
        if (f.get("Estado") or "Completa") != "Completa" or not f.get("OrdenID"):
            continue
        fecha = _fecha(f.get("Fecha"))
        o = (f.get("empresa") or "", _orden(f["OrdenID"]))
        if fecha and (o not in primera or fecha < primera[o]):
            primera[o] = fecha
    dias, ids = {}, {}
    for f in oc:
        if (f.get("Estado") or "") in ("Cancelada", "Anulada"):
            continue
        fecha = _fecha(f.get("Fecha"))
        if not fecha or fecha < desde:
            continue
        nombre = _nombre(f)
        if any(x in nombre.upper() for x in EXCLUIR_PROVEEDORES):
            continue
        ent = primera.get((f.get("empresa") or "", _orden(f.get("OrdenID"))))
        if ent is None or ent < fecha:
            continue
        dias.setdefault(nombre, []).append((ent - fecha).days)
        ids.setdefault(nombre, f.get("ProveedorID"))
    out = {}
    for nombre, d in dias.items():
        med = _percentil(d, 0.5)
        out[nombre] = {"id": ids[nombre], "n": len(d), "mediana": med, "P25": _percentil(d, 0.25), "P75": _percentil(d, 0.75), "P90": _percentil(d, 0.9),
                       "con_plazo": bool(len(d) >= r["muestra_minima"] and med is not None and med >= r["plazo_real_dias"])}
    return out


def plazo_de_vigilancia(p, reglas=None):
    """(dias, con_historial): el P90 del proveedor si tiene la muestra minima; si no, oc.dias_sin_historial."""
    r = dict(POR_OMISION, **(reglas or {}))
    if p and p.get("n", 0) >= r["muestra_minima"] and p.get("P90") is not None:
        return float(p["P90"]), True
    return float(r["dias_sin_historial"]), False


def clave_proveedor(nombre):
    return re.sub(r"\s+", " ", str(nombre or "")).strip().upper()


# ── a la base ────────────────────────────────────────────────────────────────
def reglas_de(cur):
    import reglas as R
    return {"semanas": int(R.parametro(cur, "oc.semanas", POR_OMISION["semanas"])),
            "muestra_minima": int(R.parametro(cur, "oc.muestra_minima", POR_OMISION["muestra_minima"])),
            "plazo_real_dias": float(R.parametro(cur, "oc.plazo_real_dias", POR_OMISION["plazo_real_dias"])),
            "dias_sin_historial": float(R.parametro(cur, "oc.dias_sin_historial", POR_OMISION["dias_sin_historial"])),
            "dias_fuera": int(R.parametro(cur, "oc.dias_fuera", POR_OMISION["dias_fuera"])),
            "empresas_importacion": tuple(x.strip().upper() for x in str(R.parametro(cur, "oc.empresas_importacion", "OPT")).split(",") if x.strip()),
            "sucursales_importacion": tuple(int(x) for x in str(R.parametro(cur, "oc.sucursales_importacion", "102")).split(",") if x.strip())}


def es_importacion(empresa, sucursal_id, reglas=None):
    """Una OC de importacion: de Optimar o del almacen 102 (decision del 10/11/2026). Quedan fuera de la vigilancia y del P90."""
    r = dict(POR_OMISION, **(reglas or {}))
    return str(empresa or "").strip().upper() in r["empresas_importacion"] or (sucursal_id is not None and int(sucursal_id) in r["sucursales_importacion"])


def _huella(*vals):
    return hashlib.sha256("\x1f".join("" if v is None else str(v) for v in vals).encode("utf-8")).hexdigest()


def _num(v, nd=4):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else round(f, nd)


def _ent(v):
    try:
        return None if v is None or (isinstance(v, float) and v != v) else int(v)
    except (TypeError, ValueError):
        return None


def _abrir_lote(cur, fuente, tabla, modo, ahora, desde=None):
    cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, inicio_ts, estado)
                   OUTPUT INSERTED.extraccion_id VALUES (?, ?, ?, ?, ?, 'corriendo')""", fuente, tabla, modo, desde, ahora)
    return cur.fetchone()[0]


def _cerrar_lote(cur, lote, leidas, cargadas, segundos=None, error=None):
    cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = ?, error = ?, segundos = ?
                   WHERE extraccion_id = ?""", leidas, cargadas, dt.datetime.now().replace(microsecond=0),
                "error" if error else "ok", (str(error)[:500] if error else None), (round(segundos, 3) if segundos is not None else None), lote)


def guardar_oc(cur, empresa, filas, lote, ahora, pendientes=False):
    """
    Las cabeceras a mod.fct_oc por (empresa, orden_id), en sitio. Con pendientes=True ademas marca pendiente = 1 a las
    que vinieron y pendiente = 0 a las que estaban pendientes y ya no. Devuelve (insertadas, cambiadas).
    """
    vistas = {}
    for f in filas:
        o = _orden(f.get("OrdenID"))
        if not o:
            continue
        fila = {"orden_id": o, "fecha": _fecha(f.get("Fecha")), "proveedor_id": _ent(f.get("ProveedorID")),
                "proveedor_nombre": (re.sub(r"\s+", " ", str(f.get("Nombre") or "")).strip() or None),
                "sucursal_id": _ent(f.get("SucursalID")), "estado": (str(f.get("Estado") or "").strip() or None)}
        if pendientes:
            fila.update(lineas=_ent(f.get("Lineas")), lineas_pendientes=_ent(f.get("LineasPendientes")),
                        unidades_pedidas=_num(f.get("Pedido")), unidades_pendientes=_num(f.get("Pendiente")),
                        unidades_recibidas=_num(f.get("Recibido")) or 0.0)
        vistas[o] = fila
    cur.execute("IF OBJECT_ID('tempdb..#oc') IS NOT NULL DROP TABLE #oc")
    cur.execute("""CREATE TABLE #oc (orden_id varchar(20) PRIMARY KEY, fecha date NULL, proveedor_id int NULL, proveedor_nombre nvarchar(160) NULL,
                   sucursal_id int NULL, estado varchar(20) NULL, lineas int NULL, lineas_pendientes int NULL, unidades_pedidas decimal(18,4) NULL,
                   unidades_pendientes decimal(18,4) NULL, unidades_recibidas decimal(18,4) NULL, huella char(64) NOT NULL)""")
    datos = []
    for v in vistas.values():
        h = _huella(v["fecha"], v["proveedor_id"], v["proveedor_nombre"], v["sucursal_id"], v["estado"],
                    v.get("lineas"), v.get("lineas_pendientes"), v.get("unidades_pedidas"), v.get("unidades_pendientes"), pendientes,
                    v.get("unidades_recibidas"))
        datos.append((v["orden_id"], v["fecha"], v["proveedor_id"], v["proveedor_nombre"], v["sucursal_id"], v["estado"], v.get("lineas"),
                      v.get("lineas_pendientes"), v.get("unidades_pedidas"), v.get("unidades_pendientes"), v.get("unidades_recibidas"), h))
    cur.fast_executemany = True
    for i in range(0, len(datos), LOTE):
        cur.executemany("INSERT INTO #oc VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", datos[i:i + LOTE])
    cur.fast_executemany = False
    if pendientes:
        sets = """fecha = s.fecha, proveedor_id = s.proveedor_id, proveedor_nombre = s.proveedor_nombre, sucursal_id = s.sucursal_id, estado = s.estado,
                  pendiente = 1, lineas = s.lineas, lineas_pendientes = s.lineas_pendientes, unidades_pedidas = s.unidades_pedidas,
                  unidades_pendientes = s.unidades_pendientes, unidades_recibidas = s.unidades_recibidas, huella_pendiente = s.huella"""
        cond = "(t.pendiente = 0 OR ISNULL(t.huella_pendiente, '') <> s.huella)"
    else:
        sets = """fecha = s.fecha, proveedor_id = s.proveedor_id, proveedor_nombre = s.proveedor_nombre, sucursal_id = s.sucursal_id, estado = s.estado,
                  huella = s.huella"""
        cond = "ISNULL(t.huella, '') <> s.huella"
    cur.execute("""
        MERGE mod.fct_oc AS t
        USING #oc AS s ON t.empresa = ? AND t.orden_id = s.orden_id
        WHEN MATCHED AND {cond} THEN UPDATE SET {sets}, extraccion_id = ?, actualizado_ts = ?
        WHEN NOT MATCHED THEN INSERT (empresa, orden_id, fecha, proveedor_id, proveedor_nombre, sucursal_id, estado, pendiente, lineas, lineas_pendientes,
             unidades_pedidas, unidades_pendientes, unidades_recibidas, huella, huella_pendiente, extraccion_id, cargado_ts)
             VALUES (?, s.orden_id, s.fecha, s.proveedor_id, s.proveedor_nombre, s.sucursal_id, s.estado, ?, s.lineas, s.lineas_pendientes,
             s.unidades_pedidas, s.unidades_pendientes, s.unidades_recibidas, {h1}, {h2}, ?, ?)
        OUTPUT $action;""".format(cond=cond, sets=sets, h1="NULL" if pendientes else "s.huella", h2="s.huella" if pendientes else "NULL"),
                empresa, lote, ahora, empresa, 1 if pendientes else 0, lote, ahora)
    acciones = [r[0] for r in cur.fetchall()]
    ins, cam = acciones.count("INSERT"), acciones.count("UPDATE")
    if pendientes:
        cur.execute("""UPDATE t SET pendiente = 0, lineas_pendientes = 0, unidades_pendientes = 0, huella_pendiente = NULL, extraccion_id = ?, actualizado_ts = ?
                       FROM mod.fct_oc t WHERE t.empresa = ? AND t.pendiente = 1 AND NOT EXISTS (SELECT 1 FROM #oc s WHERE s.orden_id = t.orden_id)""",
                    lote, ahora, empresa)
        cam += cur.rowcount
    cur.execute("DROP TABLE #oc")
    return ins, cam


def guardar_primeras(cur, empresa, entradas, ahora):
    """La primera entrada completa de cada OC a mod.fct_oc.primera_entrada (solo las OC que ya estan cargadas). Devuelve cuantas cambio."""
    primera = {}
    for f in entradas:
        o, fecha = _orden(f.get("OrdenID")), _fecha(f.get("Fecha"))
        if o and fecha and (f.get("Estado") or "Completa") == "Completa" and (o not in primera or fecha < primera[o]):
            primera[o] = fecha
    cur.execute("IF OBJECT_ID('tempdb..#pe') IS NOT NULL DROP TABLE #pe")
    cur.execute("CREATE TABLE #pe (orden_id varchar(20) PRIMARY KEY, primera date NOT NULL)")
    datos = list(primera.items())
    cur.fast_executemany = True
    for i in range(0, len(datos), LOTE):
        cur.executemany("INSERT INTO #pe VALUES (?, ?)", datos[i:i + LOTE])
    cur.fast_executemany = False
    cur.execute("""UPDATE t SET primera_entrada = s.primera, actualizado_ts = ? FROM mod.fct_oc t JOIN #pe s ON s.orden_id = t.orden_id
                   WHERE t.empresa = ? AND (t.primera_entrada IS NULL OR t.primera_entrada <> s.primera)""", ahora, empresa)
    n = cur.rowcount
    cur.execute("DROP TABLE #pe")
    return n


def _fila_plazo(nombre, p, reglas):
    dias, con_hist = plazo_de_vigilancia(p, reglas)
    return (clave_proveedor(nombre)[:160], nombre[:160], _ent(p.get("id")), int(p["n"]), _num(p["P25"], 2), _num(p["mediana"], 2), _num(p["P75"], 2),
            _num(p["P90"], 2), 1 if p["con_plazo"] else 0, _num(dias, 2), 1 if con_hist else 0)


def guardar_plazos(cur, resultado, reglas, lote, ahora):
    """
    mod.der_oc_plazo: el plazo de cada proveedor. Es una derivada: si el calculo dio lo mismo que ya estaba, no se toca (dos
    cargas seguidas no cambian nada); si cambio, se reemplaza entera. Devuelve (proveedores, reemplazada).
    """
    nuevas = sorted(_fila_plazo(n, p, reglas) for n, p in resultado.items())
    actuales = sorted((r[0], r[1], r[2], int(r[3]), _num(r[4], 2), _num(r[5], 2), _num(r[6], 2), _num(r[7], 2), int(r[8]), _num(r[9], 2), int(r[10]))
                      for r in cur.execute("""SELECT proveedor_clave, proveedor_nombre, proveedor_id, n, p25, mediana, p75, p90, con_plazo, plazo_dias,
                                              con_historial FROM mod.der_oc_plazo""").fetchall())
    if nuevas == actuales:
        return len(nuevas), False
    cur.execute("DELETE FROM mod.der_oc_plazo")
    for f in nuevas:
        cur.execute("""INSERT INTO mod.der_oc_plazo (proveedor_clave, proveedor_nombre, proveedor_id, n, p25, mediana, p75, p90, con_plazo,
                       plazo_dias, con_historial, extraccion_id, calculado_ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", *(f + (lote, ahora)))
    return len(nuevas), True


def situacion(oc, reglas, alcance):
    """
    Que es una OC pendiente para la vigilancia (regla del 10/11/2026). oc: {empresa, sucursal_id, edad_dias, plazo_dias,
    unidades_recibidas}. Devuelve 'fuera_edad', 'importacion', 'fuera_alcance', 'saldo_pendiente', 'atrasada' o 'en_plazo'. Funcion pura.
    """
    r = dict(POR_OMISION, **(reglas or {}))
    if oc["edad_dias"] > r["dias_fuera"]:
        return "fuera_edad"
    if es_importacion(oc["empresa"], oc.get("sucursal_id"), r):
        return "importacion"
    if alcance is not None and oc.get("sucursal_id") not in alcance:
        return "fuera_alcance"
    if (oc.get("unidades_recibidas") or 0) > 0.01:
        return "saldo_pendiente"
    return "atrasada" if oc["edad_dias"] > oc["plazo_dias"] else "en_plazo"


def pendientes_vigiladas(cur, hoy, reglas=None):
    """
    Las OC pendientes, repartidas por su situacion: {'atrasada': [...], 'en_plazo': [...], 'saldo_pendiente': [...],
    'fuera_edad': [...], 'importacion': [...], 'fuera_alcance': [...]}. Cada una con su edad y su plazo de vigilancia (el P90 de
    su proveedor o 15 dias). Lo usaran la regla de la OC atrasada (F2) y «Lo que viene»: la lista solo de las atrasadas; las de
    saldo pendiente, en un renglon con su cuenta.
    """
    r = reglas or reglas_de(cur)
    plazo = {}
    for row in cur.execute("SELECT proveedor_clave, plazo_dias, con_historial FROM mod.der_oc_plazo").fetchall():
        plazo[row[0]] = (float(row[1]), bool(row[2]))
    alcance = {int(x[0]) for x in cur.execute("SELECT almacen_id FROM mod.dim_almacen WHERE en_alcance = 1").fetchall()} or None
    out = {k: [] for k in ("atrasada", "en_plazo", "saldo_pendiente", "fuera_edad", "importacion", "fuera_alcance")}
    for row in cur.execute("""SELECT empresa, orden_id, fecha, proveedor_id, proveedor_nombre, sucursal_id, unidades_pendientes, unidades_recibidas
                              FROM mod.fct_oc WHERE pendiente = 1 AND fecha IS NOT NULL ORDER BY fecha, empresa, orden_id""").fetchall():
        dias, con_hist = plazo.get(clave_proveedor(row[4]), (float(r["dias_sin_historial"]), False))
        oc = {"empresa": row[0].strip(), "orden_id": row[1], "fecha": row[2], "proveedor_id": row[3], "proveedor_nombre": row[4],
              "sucursal_id": row[5], "unidades_pendientes": float(row[6]) if row[6] is not None else None,
              "unidades_recibidas": float(row[7]) if row[7] is not None else 0.0, "edad_dias": (hoy - row[2]).days, "plazo_dias": dias,
              "con_historial": con_hist}
        oc["situacion"] = situacion(oc, r, alcance)
        oc["atrasada"] = oc["situacion"] == "atrasada"
        out[oc["situacion"]].append(oc)
    return out


def renglon_saldo(n):
    """El renglon de las OC con entrega parcial: sin lista."""
    return "%d OC con saldo pendiente" % n if n != 1 else "1 OC con saldo pendiente"


def _historial_de_hoy(cur, hoy):
    n = cur.execute("""SELECT COUNT(*) FROM ctl.extraccion WHERE tabla_origen = 'TsupOrdenesCompras' AND modo = 'historial' AND estado = 'ok'
                       AND inicio_ts >= ?""", dt.datetime.combine(hoy, dt.time())).fetchone()[0]
    return n >= len(EMPRESAS)


def cargar(historial=None, consultar=None, ahora=None, cur=None):
    """
    Las pendientes de DPE y OPT y, si toca (una vez por dia, o historial=True), el historial con su primera entrada y el plazo
    por proveedor. `consultar(sql, base) -> (filas, segundos)` es consultar_medido (los bancos le pasan otro). `cur`: un cursor
    de AuditoriaCierre ya abierto (los bancos, dentro de su transaccion); sin el, abre su conexion.
    """
    consultar = consultar or consultar_medido
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    if cur is None:
        with B.conexion() as con:
            return cargar(historial, consultar, ahora, con.cursor())
    hoy = ahora.date()
    r = reglas_de(cur)
    tiempos = []
    for emp, base_erp in EMPRESAS:
        lote = _abrir_lote(cur, "ERP_" + emp, "TsupOrdenesCompras", "pendientes", ahora)
        try:
            filas, seg = consultar(sql_pendientes(base_erp), base_erp)
        except Exception as e:      # noqa: BLE001
            _cerrar_lote(cur, lote, 0, 0, error=e)
            raise
        ins, cam = guardar_oc(cur, emp, filas, lote, ahora, pendientes=True)
        _cerrar_lote(cur, lote, len(filas), len(filas), seg)
        tiempos.append(("pendientes", emp, len(filas), seg))
        print("  %s: %4d OC pendientes en %.1f s (%d nuevas, %d cambiadas)" % (emp, len(filas), seg, ins, cam))
    if historial is None:
        historial = not _historial_de_hoy(cur, hoy)
    if not historial:
        print("  el historial y el plazo ya se hicieron hoy")
        return tiempos
    desde = hoy - dt.timedelta(weeks=r["semanas"] + 2)
    todas_oc, todas_ent = [], []
    for emp, base_erp in EMPRESAS:
        lote = _abrir_lote(cur, "ERP_" + emp, "TsupOrdenesCompras", "historial", ahora, dt.datetime.combine(desde, dt.time()))
        try:
            oc, seg_oc = consultar(sql_historial(base_erp, desde.strftime("%Y%m%d")), base_erp)
            ent, seg_ent = consultar(sql_entradas(base_erp, desde.strftime("%Y%m%d")), base_erp)
        except Exception as e:      # noqa: BLE001
            _cerrar_lote(cur, lote, 0, 0, error=e)
            raise
        ins, cam = guardar_oc(cur, emp, oc, lote, ahora)
        n_pe = guardar_primeras(cur, emp, ent, ahora)
        _cerrar_lote(cur, lote, len(oc) + len(ent), len(oc), seg_oc + seg_ent)
        tiempos += [("historial", emp, len(oc), seg_oc), ("entradas", emp, len(ent), seg_ent)]
        print("  %s: %5d OC del historial en %.1f s (%d nuevas, %d cambiadas); %5d entradas completas en %.1f s (%d primeras entradas)"
              % (emp, len(oc), seg_oc, ins, cam, len(ent), seg_ent, n_pe))
        # Las de importacion (Optimar, el 102) no entran en el plazo: quedan fuera de la vigilancia (10/11).
        todas_oc += [dict(f, empresa=emp) for f in oc if not es_importacion(emp, _ent(f.get("SucursalID")), r)]
        todas_ent += [dict(f, empresa=emp) for f in ent]
    lote = _abrir_lote(cur, "CIERRE", "der_oc_plazo", "derivada", ahora)
    resultado = plazos(todas_oc, todas_ent, hoy, r)
    n, reemplazada = guardar_plazos(cur, resultado, r, lote, ahora)
    _cerrar_lote(cur, lote, len(todas_oc), n if reemplazada else 0)
    con_hist = sum(1 for p in resultado.values() if plazo_de_vigilancia(p, r)[1])
    print("  plazo por proveedor: %d proveedores, %d con la muestra minima (P90) y %d con %g dias%s"
          % (n, con_hist, n - con_hist, r["dias_sin_historial"], "" if reemplazada else " (igual que antes: no se toco)"))
    return tiempos


def medir(tope=TOPE_SEG):
    """Cada consulta, con su tope; no escribe. Devuelve [(consulta, empresa, filas, segundos)]."""
    hoy = dt.date.today()
    desde = (hoy - dt.timedelta(weeks=POR_OMISION["semanas"] + 2)).strftime("%Y%m%d")
    out = []
    for emp, base_erp in EMPRESAS:
        for nombre, sql in (("pendientes", sql_pendientes(base_erp)), ("historial", sql_historial(base_erp, desde)), ("entradas", sql_entradas(base_erp, desde))):
            try:
                filas, seg = consultar_medido(sql, base_erp, tope)
                out.append((nombre, emp, len(filas), seg))
                print("  %-10s %s: %6d filas en %6.2f s" % (nombre, emp, len(filas), seg))
            except Exception as e:      # noqa: BLE001
                out.append((nombre, emp, None, None))
                print("  %-10s %s: FALLO %s" % (nombre, emp, str(e)[:200]))
    return out


def main():
    p = argparse.ArgumentParser(description="Las OC del SIC y el plazo de cada proveedor")
    p.add_argument("--historial", action="store_true", help="el historial y el plazo aunque ya se hayan hecho hoy")
    p.add_argument("--medir", action="store_true", help="solo medir las consultas al SIC; no escribe")
    p.add_argument("--tope", type=int, default=TOPE_SEG, help="segundos por consulta")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    if a.medir:
        r = medir(a.tope)
        return 1 if any(x[2] is None for x in r) else 0
    cargar(historial=True if a.historial else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
