# -*- coding: utf-8 -*-
"""
cargar_kardex.py - Carga incremental del kardex de SIC al cache local.

La primera carga tarda (no hay indice en el ERP y no se puede crear). Las
siguientes son rapidas porque solo traen lo nuevo.

Uso:
    python cargar_kardex.py                  # los articulos con expediente abierto
    python cargar_kardex.py --todos          # todos los que tienen historial de conteo
    python cargar_kardex.py --meses 12       # ventana hacia atras (default: 9)
    python cargar_kardex.py --max-minutos 20 # corta y guarda lo hecho
    python cargar_kardex.py --estado         # que hay en el cache, sin traer nada

Se puede interrumpir sin perder nada: cada lote se confirma al terminar.
"""
import argparse
import io
import sys
from datetime import date, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd

import config
from src import almacen, kardex_cache


def articulos_objetivo(todos=False):
    if todos:
        sql = ("SELECT DISTINCT ArticuloID FROM perfil_producto "
               "WHERE n_suficiente = 1 ORDER BY riesgo_inventario DESC")
    else:
        sql = "SELECT DISTINCT ArticuloID FROM expediente ORDER BY riesgo_inventario DESC"
    try:
        return almacen.consultar(sql).ArticuloID.astype(str).tolist()
    except Exception:
        raise SystemExit("No hay base analitica todavia. Corre primero: python main.py")


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--todos", action="store_true")
    ap.add_argument("--meses", type=int, default=9)
    ap.add_argument("--lote", type=int, default=8)
    ap.add_argument("--max-minutos", type=float, default=None)
    ap.add_argument("--estado", action="store_true")
    a = ap.parse_args()

    if a.estado:
        resumen, marcas = kardex_cache.estado()
        print("=" * 66)
        print("  CACHE DE KARDEX")
        print("=" * 66)
        if resumen.empty or not resumen.iloc[0]["movimientos"]:
            print("  vacio")
        else:
            r = resumen.iloc[0]
            print(f"  {int(r['movimientos']):,} movimientos de "
                  f"{int(r['articulos'])} articulos")
            print(f"  periodo: {r['desde']} a {r['hasta']}")
            print(f"  archivo: {kardex_cache.RUTA}")
        return

    arts = articulos_objetivo(a.todos)
    desde = date.today() - timedelta(days=int(a.meses * 30.5))
    faltan = kardex_cache.pendientes(arts, desde)

    print("=" * 66)
    print(f"  CARGA DE KARDEX  ·  {len(arts)} articulos objetivo")
    print(f"  ventana: desde {desde}  ({a.meses} meses)")
    print(f"  faltan por traer: {len(faltan)}")
    print("=" * 66)
    if not faltan:
        print("  nada que hacer")
        return

    r = kardex_cache.actualizar(arts, desde=desde, lote=a.lote,
                                max_minutos=a.max_minutos)
    print("=" * 66)
    print(f"  {r['filas']:,} movimientos en {r['lotes']} lotes, "
          f"{r['segundos']}s")
    restantes = len(kardex_cache.pendientes(arts, desde))
    if restantes:
        print(f"  quedan {restantes} articulos: vuelve a correrlo para continuar")
    print(f"  {kardex_cache.RUTA}")


if __name__ == "__main__":
    main()
