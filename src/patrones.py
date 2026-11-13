# -*- coding: utf-8 -*-
"""
patrones.py - Deteccion de patrones con control de falsos positivos.

Un patron es una afirmacion estadistica. Con estos volumenes es facilisimo
producir afirmaciones falsas: "el usuario X falla el 60% de las veces" sobre
cinco conteos no es un patron, es azar.

Tres filtros antes de mostrar nada:
  1. Tamano minimo de subgrupo (config.MIN_N_SUBGRUPO)
  2. Comparacion contra la tasa base, no contra cero
  3. Correccion por comparaciones multiples (Benjamini-Hochberg)
"""
import math
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import quality

DIMENSIONES = [
    ("AlmacenID",      "Almacen"),
    ("TipoOrigen",     "Tipo de conteo"),
    ("UsuarioAsignado", "Usuario"),
    ("Linea",          "Linea de producto"),
    ("Clase",          "Clase"),
    ("SubClase",       "Subclase"),
    ("ProveedorID",    "Proveedor"),
    ("dia_semana",     "Dia de la semana"),
    ("mes",            "Mes"),
    ("exportado_erp",  "Exportado al ERP"),
]


def _phi(z):
    """CDF normal estandar via erf. Evita depender de scipy."""
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _z_dos_proporciones(x1, n1, x2, n2):
    """z y p (dos colas) para diferencia de proporciones."""
    if n1 == 0 or n2 == 0:
        return 0.0, 1.0
    p1, p2 = x1 / n1, x2 / n2
    p = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 0.0, 1.0
    z = (p1 - p2) / se
    return z, 2 * (1 - _phi(abs(z)))


def _benjamini_hochberg(pvals, alfa):
    """Devuelve mascara de significativos controlando FDR."""
    n = len(pvals)
    if n == 0:
        return np.array([], dtype=bool)
    orden = np.argsort(pvals)
    sig = np.zeros(n, dtype=bool)
    umbral_max = -1
    for rango, i in enumerate(orden, start=1):
        if pvals[i] <= alfa * rango / n:
            umbral_max = rango
    if umbral_max > 0:
        sig[orden[:umbral_max]] = True
    return sig


def detectar(DL, P, min_n=None, alfa=None):
    """
    DL: detalle marcado + unido a cabecera. P: maestro de productos.
    Devuelve subgrupos cuya tasa de falla se aparta de la base global.
    """
    min_n = config.MIN_N_SUBGRUPO if min_n is None else min_n
    alfa = config.ALFA if alfa is None else alfa

    d = DL[DL.apto_cantidad].copy()
    if d.empty:
        return pd.DataFrame()

    d["falla"] = ~quality.es_exacta(d)
    d["dia_semana"] = d["FechaCreacion"].dt.day_name()
    d["mes"] = d["FechaCreacion"].dt.to_period("M").astype(str)

    cols_p = [c for c in ["ArticuloID", "Linea", "Clase", "SubClase", "ProveedorID"]
              if c in P.columns]
    d = d.merge(P[cols_p], on="ArticuloID", how="left")

    n_total = len(d)
    x_total = int(d.falla.sum())
    tasa_base = x_total / n_total

    filas = []
    for col, etiqueta in DIMENSIONES:
        if col not in d.columns:
            continue
        for valor, g in d.groupby(col, dropna=True):
            n1 = len(g)
            if n1 < min_n:
                continue
            x1 = int(g.falla.sum())
            # Comparar el subgrupo contra TODO LO DEMAS, no contra el total
            n2, x2 = n_total - n1, x_total - x1
            z, p = _z_dos_proporciones(x1, n1, x2, n2)
            filas.append({
                "Dimension": etiqueta,
                "Valor": str(valor),
                "n": n1,
                "fallas": x1,
                "tasa_falla": round(x1 / n1, 3),
                "tasa_resto": round(x2 / n2, 3) if n2 else np.nan,
                "diferencia_pp": round((x1 / n1 - (x2 / n2 if n2 else 0)) * 100, 1),
                "z": round(z, 2),
                "p": p,
            })

    if not filas:
        return pd.DataFrame()

    R = pd.DataFrame(filas)
    R["significativo"] = _benjamini_hochberg(R["p"].values, alfa)
    R["p"] = R["p"].round(4)
    R["tasa_base_global"] = round(tasa_base, 3)
    R = R.sort_values(["significativo", "diferencia_pp"], ascending=[False, False])
    R["lectura"] = np.where(
        ~R.significativo, "no distinguible del azar",
        np.where(R.diferencia_pp > 0, "falla MAS que el resto", "falla MENOS que el resto"))
    return R.reset_index(drop=True)


def reincidentes(perfil, min_conteos=3):
    """Productos que fallan siempre. No necesitan modelo: necesitan que alguien mire."""
    r = perfil[(perfil.veces_contado >= min_conteos) & (perfil.tasa_falla >= 0.999)]
    cols = [c for c in ["ArticuloID", "Nombre", "Linea", "veces_contado",
                        "valor_abs", "valor_neto", "sesgo", "n_verificaciones",
                        "tasa_confirmacion", "dias_desde_ultimo"] if c in r.columns]
    return r[cols].sort_values("valor_abs", ascending=False).reset_index(drop=True)
