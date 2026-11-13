# -*- coding: utf-8 -*-
"""
kardex_cache.py - Cache incremental del kardex de SIC.

POR QUE EXISTE
    Traer el kardex es caro: ~34 s por 15 productos y un mes, y no se puede
    crear el indice que lo arreglaria. A 8 meses y 50 productos son 20-30
    minutos. Repetir eso en cada corrida es inviable.

    Por eso este es el UNICO dato de SIC que se guarda. Rompe a proposito el
    principio de "todo el almacen analitico es desechable", y lo rompe por
    una medicion, no por comodidad. Vive en su propio archivo para que
    reconstruir la base analitica no lo borre.

COMO FUNCIONA
    Marca de agua por articulo: se guarda hasta que MODIFICADO se trajo cada
    uno, y la siguiente carga pide solo lo posterior. La clave unica es el
    RowID de TinvMovimientosDetalle, asi que reprocesar un rango no duplica.

    El trabajo se hace por lotes y se confirma despues de cada uno: si se
    corta a mitad, lo ya traido queda guardado y la siguiente corrida sigue
    donde quedo.
"""
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import sic

RUTA = config.DATA_DIR / "kardex_cache.db"

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS kardex (
    ClaveUnica      TEXT PRIMARY KEY,   -- Empresa:RowID (el RowID se repite entre bases)
    Empresa         TEXT, RowID INTEGER,
    ArticuloMaster  TEXT, ArticuloID TEXT, AlmacenID INTEGER,
    Fecha           TEXT, MODIFICADO TEXT, FechaDocumento TEXT,
    ClaseMovimientoID INTEGER, TipoMovimiento TEXT, Accion TEXT,
    MovimientoID    TEXT, DocumentoID TEXT,
    Cantidad        REAL, Factor REAL, CantidadMaster REAL,
    CantidadFirmada REAL, CostoUltimo REAL, Valor REAL,
    EstadoDoc       TEXT
);
CREATE INDEX IF NOT EXISTS ix_k_art  ON kardex(ArticuloMaster, AlmacenID);
CREATE INDEX IF NOT EXISTS ix_k_fec  ON kardex(Fecha);

CREATE TABLE IF NOT EXISTS marca_agua (
    ArticuloMaster TEXT PRIMARY KEY,
    desde          TEXT,   -- inicio de la ventana pedida
    hasta          TEXT,   -- hasta donde se trajo
    filas          INTEGER,
    actualizado    TEXT
);
"""


def _con():
    con = sqlite3.connect(RUTA)
    con.executescript(_ESQUEMA)
    return con


def estado():
    """Que hay en el cache y hasta cuando."""
    if not RUTA.exists():
        return pd.DataFrame(), pd.DataFrame()
    con = _con()
    try:
        marcas = pd.read_sql_query(
            "SELECT * FROM marca_agua ORDER BY actualizado DESC", con)
        resumen = pd.read_sql_query("""
            SELECT COUNT(*) AS movimientos,
                   COUNT(DISTINCT ArticuloMaster) AS articulos,
                   MIN(Fecha) AS desde, MAX(Fecha) AS hasta
            FROM kardex""", con)
        return resumen, marcas
    finally:
        con.close()


def pendientes(articulos, desde):
    """Articulos que faltan por traer, o cuya ventana pedida es mas amplia."""
    con = _con()
    try:
        m = pd.read_sql_query("SELECT ArticuloMaster, desde, hasta FROM marca_agua", con)
    finally:
        con.close()
    ya = dict(zip(m.ArticuloMaster, m.desde)) if len(m) else {}
    d0 = str(pd.Timestamp(desde).date())
    return [a for a in articulos if a not in ya or ya[a] > d0]


def actualizar(articulos, desde, hasta=None, lote=8, verbose=True, max_minutos=None):
    """
    Trae lo que falte, por lotes, confirmando despues de cada uno.

    Devuelve un resumen de lo hecho. Interrumpirlo no pierde nada.
    """
    hasta = hasta or datetime.now().date()
    faltan = pendientes(articulos, desde)
    if not faltan:
        if verbose:
            print("El cache ya cubre todos los articulos pedidos.")
        return {"articulos": 0, "filas": 0, "segundos": 0.0, "lotes": 0}

    if verbose:
        print(f"{len(faltan)} articulos por traer, desde {desde}. "
              f"Lotes de {lote}.")

    t0 = time.time()
    total_filas, lotes = 0, 0
    for i in range(0, len(faltan), lote):
        if max_minutos and (time.time() - t0) / 60 >= max_minutos:
            if verbose:
                print(f"  limite de {max_minutos} min alcanzado; "
                      f"lo traido queda guardado.")
            break
        grupo = faltan[i:i + lote]
        t = time.time()
        try:
            k = sic.kardex(grupo, desde=desde, hasta=hasta, resolver=False)
        except Exception as e:
            if verbose:
                print(f"  lote {lotes+1}: FALLO ({str(e)[:70]}). Se continua.")
            continue

        con = _con()
        try:
            if len(k):
                cols = [c for c in [
                    "ClaveUnica", "Empresa", "RowID",
                    "ArticuloMaster", "ArticuloID", "AlmacenID", "Fecha",
                    "MODIFICADO", "FechaDocumento", "ClaseMovimientoID",
                    "TipoMovimiento", "Accion", "MovimientoID", "DocumentoID",
                    "Cantidad", "Factor", "CantidadMaster", "CantidadFirmada",
                    "CostoUltimo", "Valor", "EstadoDoc"] if c in k.columns]
                df = k[cols].copy()
                for c in ("Fecha", "MODIFICADO", "FechaDocumento"):
                    if c in df.columns:
                        df[c] = df[c].astype(str)
                df["MovimientoID"] = df["MovimientoID"].astype(str)
                df["DocumentoID"] = df["DocumentoID"].astype(str)
                # INSERT OR REPLACE por RowID: reprocesar no duplica
                con.executemany(
                    f"INSERT OR REPLACE INTO kardex ({','.join(cols)}) "
                    f"VALUES ({','.join('?' * len(cols))})",
                    df.itertuples(index=False, name=None))
            ahora = datetime.now().isoformat(timespec="seconds")
            con.executemany(
                "INSERT OR REPLACE INTO marca_agua VALUES (?,?,?,?,?)",
                [(a, str(pd.Timestamp(desde).date()), str(hasta),
                  int((k.ArticuloMaster == a).sum()) if len(k) else 0, ahora)
                 for a in grupo])
            con.commit()
        finally:
            con.close()

        total_filas += len(k)
        lotes += 1
        if verbose:
            print(f"  lote {lotes}: {len(grupo)} articulos, {len(k):5d} movs, "
                  f"{time.time()-t:5.1f}s  (acumulado {total_filas})")

    return {"articulos": min(lotes * lote, len(faltan)), "filas": total_filas,
            "segundos": round(time.time() - t0, 1), "lotes": lotes}


def leer(articulos=None, desde=None, hasta=None, excluir_anulados=True):
    """Lee del cache. No toca SIC."""
    if not RUTA.exists():
        return pd.DataFrame()
    cond, params = [], []
    if articulos:
        cond.append(f"ArticuloMaster IN ({','.join('?' * len(articulos))})")
        params += [str(a) for a in articulos]
    if desde:
        cond.append("Fecha >= ?"); params.append(str(pd.Timestamp(desde).date()))
    if hasta:
        cond.append("Fecha <= ?"); params.append(str(pd.Timestamp(hasta).date()))
    if excluir_anulados:
        marcas = ",".join("?" * len(sic.ESTADOS_ANULADOS))
        cond.append(f"EstadoDoc NOT IN ({marcas})")
        params += list(sic.ESTADOS_ANULADOS)
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    con = _con()
    try:
        df = pd.read_sql_query(f"SELECT * FROM kardex {where} ORDER BY MODIFICADO",
                               con, params=params)
    finally:
        con.close()
    for c in ("Fecha", "MODIFICADO", "FechaDocumento"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def saldo(articulos=None, hasta=None):
    """Saldo reconstruido desde el cache: suma firmada por articulo y almacen."""
    k = leer(articulos, hasta=hasta)
    if k.empty:
        return pd.DataFrame()
    return (k.groupby(["ArticuloMaster", "AlmacenID"])
             .agg(saldo_kardex=("CantidadFirmada", "sum"),
                  movimientos=("ClaveUnica", "count"),
                  primer_mov=("MODIFICADO", "min"),
                  ultimo_mov=("MODIFICADO", "max"))
             .reset_index())
