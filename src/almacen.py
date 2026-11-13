# -*- coding: utf-8 -*-
"""
almacen.py - Almacen analitico.

Principio: esta base es DESECHABLE. No es el sistema de registro de nada.
Si se borra, la siguiente corrida la regenera integra desde el WMS (y mas
adelante desde SIC). Eso elimina de un golpe respaldo, migracion y
corrupcion, y es viable porque el volumen es pequeno: menos de 20,000
filas proyectadas a tres anos.

La unica excepcion sera la tabla de expedientes (Fase 4), que sera el unico
dato no reconstruible y por eso vivira en una hoja de Google, donde el
multiusuario ya esta resuelto.

Se usa sqlite3 (libreria estandar, cero instalacion). Si algun dia el
volumen lo pide, DuckDB entra como reemplazo directo.
"""
import sqlite3
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config


INT64_MAX = 2**63 - 1


def _valor_seguro(v):
    """sqlite solo admite enteros de 64 bits; los datos sucios traen mas."""
    if v is None or isinstance(v, (str, float)):
        return v
    if isinstance(v, int):
        return v if abs(v) <= INT64_MAX else str(v)
    return str(v)


def reconstruir(tablas, db_path=None):
    """Recrea la base desde cero. Devuelve la ruta."""
    ruta = Path(db_path or config.DB_PATH)
    if ruta.exists():
        ruta.unlink()
    con = sqlite3.connect(ruta)
    try:
        for nombre, df in tablas.items():
            if df is None or not isinstance(df, pd.DataFrame) or df.empty:
                continue
            limpio = df.copy()
            # sqlite no maneja datetimes ni booleanos nativos
            for c in limpio.columns:
                if pd.api.types.is_datetime64_any_dtype(limpio[c]):
                    limpio[c] = limpio[c].astype(str)
                elif limpio[c].dtype == bool:
                    limpio[c] = limpio[c].astype(int)
                elif limpio[c].dtype == object:
                    limpio[c] = limpio[c].map(_valor_seguro)
            limpio.to_sql(nombre, con, index=False, if_exists="replace")
        _indices(con)
        con.commit()
    finally:
        con.close()
    return ruta


def _indices(con):
    for sql in [
        "CREATE INDEX IF NOT EXISTS ix_linea_conteo ON fact_linea(ConteoID)",
        "CREATE INDEX IF NOT EXISTS ix_linea_art ON fact_linea(ArticuloID)",
        "CREATE INDEX IF NOT EXISTS ix_conteo_padre ON fact_conteo(ConteoPadreID)",
        "CREATE INDEX IF NOT EXISTS ix_perfil_art ON perfil_producto(ArticuloID)",
    ]:
        try:
            con.execute(sql)
        except sqlite3.OperationalError:
            pass    # la tabla puede no existir en una corrida parcial


def consultar(sql, db_path=None):
    """Atajo para explorar la base desde un notebook o la consola."""
    con = sqlite3.connect(Path(db_path or config.DB_PATH))
    try:
        return pd.read_sql_query(sql, con)
    finally:
        con.close()
