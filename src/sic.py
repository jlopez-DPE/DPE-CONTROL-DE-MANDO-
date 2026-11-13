# -*- coding: utf-8 -*-
"""
sic.py - Conexion de SOLO LECTURA al ERP SIC.

SIC es la fuente de la existencia en sistema y del kardex. Nada mas.
Este modulo no escribe nunca: la unica sentencia que ejecuta es SELECT,
y hay una comprobacion explicita que lo impide.

Dos bases en el mismo servidor:
    dbSICdPlasticosEdison2020   DPE   almacenes 101, 202, 203
    dbSICOptimar                OPT   almacen 102 (logico, alojado en el 101)

Credenciales en .env (fuera del repositorio). Este modulo las lee por
variable de entorno y nunca las imprime.
"""
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

# 11/11/2026: sin python-dotenv no se lee el .env y el ERP se queda sin credenciales. Antes se tragaba el ImportError;
# ahora el programa termina al arrancar, con el codigo 78, y dice que falta.
try:
    from dotenv import load_dotenv
except ImportError:
    sys.stderr.write("FALTA CONFIGURACIÓN: python-dotenv no está en este entorno (%s). Sin ella no se lee el .env y el ERP "
                     "se queda sin credenciales. Instálela: python -m pip install python-dotenv\n" % sys.prefix)
    raise SystemExit(78)
load_dotenv(Path(__file__).parent.parent / ".env")

DPE = os.getenv("SQL_DATABASE", "dbSICdPlasticosEdison2020")
OPT = os.getenv("OPT_DATABASE", "dbSICOptimar")

# Movimientos que NO son inventario operativo (tienen su propio circuito)
ALMACENES_EXCLUIDOS = (0, 204)

# Clases de movimiento, del handoff del panel de auditoria
CLASES = {
    "compra_recepcion": (2, 12),
    "traslado": (5, 10, 13, 27, 28, 29, 30),
    "ajuste_positivo": (8, 17, 23),
    "ajuste_negativo": (9, 18),
    "venta_directa": (6,),
    "devolucion": (3, 7),
    "transito_ruta": (26,),
    "transaccion": (1,),
}

# Estados REALES de los documentos, verificados contra el ERP.
# El patron heredado de Existencias.gs filtra ('C','N','Anulado','Cancelado'):
# ninguno de esos cuatro valores existe. Los reales son femeninos -Anulada,
# Cancelada-, asi que ese filtro NUNCA excluyo nada, ni en el panel de
# produccion ni en la primera version de este modulo.
ESTADOS_ANULADOS = ("Anulada", "Cancelada")
# Documentos que aun no se han consumado: existen, pero no movieron nada.
ESTADOS_PENDIENTES = ("Transito", "Abierta", "Enviada")

_PROHIBIDO = re.compile(
    r"\b(insert|update|delete|drop|truncate|alter|create|merge|exec|execute)\b",
    re.IGNORECASE)


def _cadena(database):
    faltan = [v for v in ("SQL_SERVER", "SQL_USER", "SQL_PASSWORD")
              if not os.getenv(v)]
    if faltan:
        raise RuntimeError(
            "Faltan credenciales de SIC en .env: " + ", ".join(faltan) +
            "\nCopia .env.example a .env y completalo.")
    return ";".join([
        f"DRIVER={{{os.getenv('SQL_DRIVER', 'ODBC Driver 17 for SQL Server')}}}",
        f"SERVER={os.getenv('SQL_SERVER')}",
        f"DATABASE={database}",
        f"UID={os.getenv('SQL_USER')}",
        f"PWD={os.getenv('SQL_PASSWORD')}",
        "TrustServerCertificate=yes",
        "Connection Timeout=30",
    ])


@contextmanager
def conexion(database=None):
    import pyodbc
    con = pyodbc.connect(_cadena(database or DPE), readonly=True)
    try:
        yield con
    finally:
        con.close()


def consultar(sql, database=None, params=None):
    """Ejecuta un SELECT y devuelve un DataFrame. Rechaza cualquier otra cosa."""
    if _PROHIBIDO.search(sql):
        raise PermissionError(
            "Este modulo es de solo lectura. La consulta contiene una "
            "sentencia de escritura y no se ejecuta.")
    with conexion(database) as con:
        return pd.read_sql(sql, con, params=params)


def probar():
    """Diagnostico de conexion. Devuelve un DataFrame con el resultado."""
    filas = []
    for etiqueta, base in (("DPE", DPE), ("OPT", OPT)):
        try:
            df = consultar("SELECT DB_NAME() AS base, GETDATE() AS ahora", base)
            filas.append({"Empresa": etiqueta, "Base": base, "Estado": "OK",
                          "Detalle": str(df.iloc[0]["ahora"])})
        except Exception as e:
            filas.append({"Empresa": etiqueta, "Base": base, "Estado": "FALLO",
                          "Detalle": str(e).split("\n")[0][:120]})
    return pd.DataFrame(filas)


# ------------------------------------------------------------------
# KARDEX
# ------------------------------------------------------------------
def resolver_masters(articulos, database=None):
    """
    Traduce cada articulo a su Master.

    CRITICO: el kardex se registra contra el MASTER, no contra el dependiente
    (asi lo dice el propio Controller_Reportes.js del WMS). Consultar
    movimientos por el codigo de un dependiente devuelve vacio, y el analisis
    concluiria en silencio que el producto no tiene movimientos.
    """
    if not articulos:
        return pd.DataFrame(columns=["ArticuloID", "MasterID", "Factor"])
    lista = ",".join(f"'{str(a).strip()}'" for a in articulos)
    sql = f"""
    SELECT a.ArticuloID,
           COALESCE(dep.MasterID, a.ArticuloID) AS MasterID,
           COALESCE(dep.Factor, 1)              AS Factor
    FROM TinvArticulos a WITH (NOLOCK)
    LEFT JOIN TinvArticulosDependientes dep WITH (NOLOCK)
           ON dep.ArticuloID = a.ArticuloID
    WHERE a.ArticuloID IN ({lista})
    """
    return consultar(sql, database)


def _bloque_kardex(base, empresa, lista, alm, filtro):
    """Un bloque de kardex para una base. Se unen con UNION ALL."""
    return f"""
      SELECT
        '{empresa}'                           AS Empresa,
        d.RowID,
        COALESCE(dep.MasterID, d.ArticuloID)  AS ArticuloMaster,
        d.ArticuloID,
        COALESCE(dep.Factor, 1)               AS Factor,
        d.AlmacenID,
        CONVERT(date, d.MODIFICADO)           AS Fecha,
        d.MODIFICADO,
        m.Fecha                               AS FechaDocumento,
        d.ClaseMovimientoID,
        cm.Nombre                             AS TipoMovimiento,
        cm.Accion,
        m.MovimientoID,
        m.DocumentoID,
        d.Cantidad,
        d.CostoUltimo,
        COALESCE(
          CASE WHEN d.ClaseMovimientoID = 6  THEN fac.Estado END,
          CASE WHEN d.ClaseMovimientoID = 2  THEN rec.Estado END,
          CASE WHEN d.ClaseMovimientoID = 3  THEN dev.Estado END,
          CASE WHEN d.ClaseMovimientoID IN (5,10,13,27,28,29,30) THEN dsp.Estado END,
          CASE WHEN d.ClaseMovimientoID = 1  THEN trx.Estado END,
          'V')                                AS EstadoDoc
      FROM {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
      JOIN {base}.dbo.TinvMovimientos        m  WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
      JOIN {base}.dbo.TinvClaseMovimientos   cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
      LEFT JOIN {base}.dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = d.ArticuloID
      LEFT JOIN {base}.dbo.TvenFacturas            fac WITH (NOLOCK) ON m.DocumentoID = CAST(fac.FacturaID     AS varchar(50)) AND d.ClaseMovimientoID = 6
      LEFT JOIN {base}.dbo.TsupRecepcionMercancias rec WITH (NOLOCK) ON m.DocumentoID = CAST(rec.RecepcionID   AS varchar(50)) AND d.ClaseMovimientoID = 2
      LEFT JOIN {base}.dbo.TvenDevoluciones        dev WITH (NOLOCK) ON m.DocumentoID = CAST(dev.DevolucionID  AS varchar(50)) AND d.ClaseMovimientoID = 3
      LEFT JOIN {base}.dbo.TinvDespachoMercancias  dsp WITH (NOLOCK) ON m.DocumentoID = CAST(dsp.DespachoID    AS varchar(50)) AND d.ClaseMovimientoID IN (5,10,13,27,28,29,30)
      LEFT JOIN {base}.dbo.TinvTransacciones       trx WITH (NOLOCK) ON m.DocumentoID = CAST(trx.TransaccionID AS varchar(50)) AND d.ClaseMovimientoID = 1
      WHERE COALESCE(dep.MasterID, d.ArticuloID) IN ({lista})
        AND d.AlmacenID IN ({alm})
        AND d.AlmacenID NOT IN {ALMACENES_EXCLUIDOS}
        {filtro}"""


def kardex(articulos, almacenes=None, desde=None, hasta=None,
           database=None, excluir_anulados=True, resolver=True, ambas_bases=True):
    """
    Movimientos de inventario de una lista de articulos.

    Cuatro decisiones, todas tomadas del codigo del WMS o verificadas contra
    el ERP:

    1. Filtra por d.MODIFICADO, no por m.Fecha. MODIFICADO es cuando el
       registro entro al sistema: es lo que hay que usar para reconstruir
       que sabia el ERP en un instante dado.

    2. Normaliza a Master con COALESCE(dep.MasterID, ArticuloID) por Factor.
       El kardex se registra contra el MASTER: consultar por el codigo de un
       dependiente devuelve vacio.

    3. UNE LAS DOS BASES. dbSICdPlasticosEdison2020 y dbSICOptimar tienen
       cada una su propio TinvMovimientosDetalle. Consultar solo DPE deja
       fuera todo lo que Optimar registre por su cuenta, y el saldo
       reconstruido sale corto sin dar ningun error. Los reportes del WMS
       hacen este UNION; la primera version de este modulo no.

    4. Excluye anulados con los estados REALES ('Anulada','Cancelada'). El
       patron heredado usaba ('C','N','Anulado','Cancelado'), que no existen.

    Ojo con la hora: solo VENTA DIRECTA (clase 6) trae hora real. Compras,
    ajustes y transitos quedan en 00:00.
    """
    if not articulos:
        return pd.DataFrame()

    if resolver:
        mp = resolver_masters(articulos, database)
        objetivo = sorted(set(mp.MasterID.astype(str))) if len(mp) else \
            [str(a).strip() for a in articulos]
    else:
        objetivo = [str(a).strip() for a in articulos]

    lista = ",".join(f"'{a}'" for a in objetivo)
    alm = ",".join(str(int(a)) for a in (almacenes or [101, 102, 202, 203]))
    filtro = ""
    if desde:
        filtro += f" AND d.MODIFICADO >= '{pd.Timestamp(desde):%Y-%m-%d} 00:00:00'"
    if hasta:
        filtro += f" AND d.MODIFICADO <= '{pd.Timestamp(hasta):%Y-%m-%d} 23:59:59'"

    bloques = [_bloque_kardex(DPE, "DPE", lista, alm, filtro)]
    if ambas_bases:
        bloques.append(_bloque_kardex(OPT, "OPT", lista, alm, filtro))

    donde = (f"WHERE EstadoDoc NOT IN {ESTADOS_ANULADOS}" if excluir_anulados else "")
    sql = f"""
    WITH Base AS (
      {" UNION ALL ".join(bloques)}
    )
    SELECT *,
      Empresa + ':' + CAST(RowID AS varchar(20)) AS ClaveUnica,
      Cantidad * Factor AS CantidadMaster,
      CASE WHEN Accion = 'Entrada' THEN Cantidad * Factor
           ELSE -(Cantidad * Factor) END AS CantidadFirmada,
      Cantidad * CostoUltimo AS Valor
    FROM Base
    {donde}
    ORDER BY ArticuloMaster, AlmacenID, MODIFICADO
    """
    return consultar(sql, database)


def existencias_consolidadas(articulos, database=None):
    """
    Saldo por articulo y almacen, uniendo las dos bases.

    El almacen 102 vive en dbSICOptimar. Consultar solo DPE devuelve sus
    filas en cero y hace creer que Optimar no tiene existencia.
    """
    lista = ",".join(f"'{str(a).strip()}'" for a in articulos)
    def bloque(base, empresa):
        return f"""
        SELECT '{empresa}' AS Empresa, aa.ArticuloID, aa.AlmacenID, aa.Exist,
               a.Nombre
        FROM {base}.dbo.TinvArticulosAlmacenes aa WITH (NOLOCK)
        LEFT JOIN {base}.dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = aa.ArticuloID
        WHERE aa.ArticuloID IN ({lista})"""
    sql = bloque(DPE, "DPE") + " UNION ALL " + bloque(OPT, "OPT")
    return consultar(sql, database)


def saldo_reconstruido(articulos, almacenes=None, hasta=None, database=None):
    """
    Existencia segun el kardex: suma firmada de movimientos hasta una fecha.

    Comparar esto contra TinvArticulosAlmacenes.Exist es LA prueba de
    integridad del ERP. Si no coinciden, el saldo no es explicable por sus
    propios movimientos: es error de sistema, y ningun ajuste operativo lo
    resuelve.
    """
    k = kardex(articulos, almacenes, hasta=hasta, database=database)
    if k.empty:
        return pd.DataFrame()
    return (k.groupby(["ArticuloMaster", "AlmacenID"])
             .agg(saldo_kardex=("CantidadFirmada", "sum"),
                  movimientos=("MovimientoID", "count"),
                  primer_mov=("MODIFICADO", "min"),
                  ultimo_mov=("MODIFICADO", "max"))
             .reset_index())


def existencias(articulos=None, database=None):
    """
    Saldo por articulo y almacen segun TinvArticulosAlmacenes.

    ADVERTENCIA: el handoff del panel marca las columnas Exist/CostoUltimo
    como ASUMIDAS y no verificadas. Comparar este saldo contra la suma del
    kardex es, precisamente, una de las pruebas que hay que correr: si no
    coinciden, el error es del sistema y ningun ajuste operativo lo resuelve.
    """
    filtro = ""
    if articulos:
        lista = ",".join(f"'{str(a).strip()}'" for a in articulos)
        filtro = f"WHERE aa.ArticuloID IN ({lista})"
    sql = f"""
    SELECT aa.ArticuloID, aa.AlmacenID, aa.Exist, a.CostoUltimo, a.Nombre
    FROM TinvArticulosAlmacenes aa WITH (NOLOCK)
    LEFT JOIN TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = aa.ArticuloID
    {filtro}
    """
    return consultar(sql, database)


def transacciones_sin_contabilizar(desde=None, hasta=None, clases=None,
                                   ambas_bases=True):
    """
    Documentos que existen y no generaron un solo renglon de movimiento.

    EL ERROR QUE ESTA FUNCION EXISTE PARA NO REPETIR

        Durante la investigacion del conteo del 26/08 se concluyo que un
        ingreso de 615 cajas al almacen 101 "no tenia salida que lo origine
        en ninguna de las dos empresas". Se habian revisado los movimientos
        de las dos bases y de todo julio, y era cierto: no habia movimiento.

        La salida existia. Es la transaccion 10102887, creada siete minutos
        antes de la entrada, por las mismas 615 cajas y el mismo costo. Quedo
        en estado Abierta y nunca genero renglones, asi que el kardex no la
        ve. La conclusion correcta no era "no existe contrapartida" sino "la
        contrapartida existe y no se contabilizo", que es una afirmacion
        distinta y senala a otra parte: al proceso, no al inventario.

        Antes de escribir que algo no existe, hay que buscarlo donde el
        kardex no llega.

    Devuelve una fila por transaccion, con cuantos renglones de movimiento
    tiene -que deberian ser cero- para que se pueda auditar el criterio.
    """
    bases = [(DPE, "DPE")] + ([(OPT, "OPT")] if ambas_bases else [])
    filtro = ""
    if desde:
        filtro += f" AND t.Fecha >= '{pd.Timestamp(desde):%Y-%m-%d}'"
    if hasta:
        filtro += f" AND t.Fecha <= '{pd.Timestamp(hasta):%Y-%m-%d}'"
    if clases:
        filtro += f" AND t.ClaseMovimientoID IN ({','.join(str(int(c)) for c in clases)})"
    partes = []
    for base, empresa in bases:
        sql = f"""
        SELECT '{empresa}' AS empresa, t.TransaccionID, t.Fecha, t.SucursalID,
               t.ClaseMovimientoID, cm.Nombre AS clase, t.Estado,
               t.Registros, t.Cantidades, t.CostoTotal, t.Observacion,
               (SELECT COUNT(*) FROM {base}.dbo.TinvMovimientos m WITH (NOLOCK)
                 JOIN {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
                      ON d.MovimientoID = m.MovimientoID
                WHERE m.Documento = CAST(t.TransaccionID AS varchar(50))
                  AND m.SucursalID = t.SucursalID
                  AND ABS(DATEDIFF(day, t.Fecha, d.MODIFICADO)) <= 2) AS renglones
        FROM {base}.dbo.TinvTransacciones t WITH (NOLOCK)
        LEFT JOIN {base}.dbo.TinvClaseMovimientos cm WITH (NOLOCK)
               ON cm.ClaseMovimientoID = t.ClaseMovimientoID
        WHERE t.Estado NOT IN {ESTADOS_ANULADOS + ('Completa',)}
          {filtro}
        """
        p = consultar(sql, base)
        if not p.empty:
            partes.append(p)
    if not partes:
        return pd.DataFrame(columns=["empresa", "TransaccionID", "Fecha", "SucursalID",
                                     "ClaseMovimientoID", "clase", "Estado", "Registros",
                                     "Cantidades", "CostoTotal", "Observacion", "renglones"])
    T = pd.concat(partes, ignore_index=True)
    T["TransaccionID"] = T.TransaccionID.astype(str).str.strip()
    return T.sort_values("Fecha")
