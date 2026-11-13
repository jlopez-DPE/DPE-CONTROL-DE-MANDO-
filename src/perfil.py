# -*- coding: utf-8 -*-
"""
perfil.py - Perfil analitico por producto.

Todo se normaliza POR EXPOSICION. Un producto no es riesgoso por acumular
muchas discrepancias, sino por fallar una fraccion alta de las veces que
se cuenta. Si no, el ranking premia a los productos que mas se miran, que
son justo los que ya estan vigilados.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import quality


def _racha_final(serie_fallo):
    """Conteos consecutivos con diferencia, contados desde el mas reciente."""
    r = 0
    for v in reversed(list(serie_fallo)):
        if v:
            r += 1
        else:
            break
    return r


def construir(DL, P, verif=None, fecha_corte=None):
    """
    DL: detalle marcado + unido a cabecera.
    P:  maestro de productos.
    verif: salida de recuentos.perfil_verificacion (opcional).
    """
    base = DL[DL.apto_cantidad].copy()
    base["falla"] = ~quality.es_exacta(base)
    base = base.sort_values("FechaCreacion")

    corte = pd.Timestamp(fecha_corte) if fecha_corte else base["FechaCreacion"].max()

    g = base.groupby("ArticuloID").agg(
        veces_contado=("falla", "size"),
        veces_con_dif=("falla", "sum"),
        primera_fecha=("FechaCreacion", "min"),
        ultima_fecha=("FechaCreacion", "max"),
        almacenes=("AlmacenID", lambda s: ",".join(sorted({str(int(x)) for x in s.dropna()}))),
        n_almacenes=("AlmacenID", "nunique"),
        dif_media_abs=("Diferencia", lambda s: float(s.abs().mean())),
        dif_max_abs=("Diferencia", lambda s: float(s.abs().max())),
        dif_neta=("Diferencia", "sum"),
    ).reset_index()

    g["tasa_falla"] = g.veces_con_dif / g.veces_contado
    g["dias_desde_ultimo"] = (corte - g.ultima_fecha).dt.days

    # Racha: fallos consecutivos al final de la serie de cada producto
    rachas = (base.groupby("ArticuloID")["falla"]
                  .apply(_racha_final).rename("racha").reset_index())
    g = g.merge(rachas, on="ArticuloID", how="left")

    # --- Valor: solo sobre lineas aptas para valorar ---
    val = DL[DL.apto_valor].copy()
    val["falla"] = ~quality.es_exacta(val)
    v = val[val.falla].groupby("ArticuloID").agg(
        valor_abs=("ValorDif", lambda s: float(s.abs().sum())),
        valor_neto=("ValorDif", "sum"),
        valor_medio_abs=("ValorDif", lambda s: float(s.abs().mean())),
    ).reset_index()
    g = g.merge(v, on="ArticuloID", how="left")
    for c in ["valor_abs", "valor_neto", "valor_medio_abs"]:
        g[c] = g[c].fillna(0.0)

    # --- Direccion: sobra o falta ---
    d = base[base.falla]
    dirs = d.groupby("ArticuloID")["Diferencia"].agg(
        n_sobrante=lambda s: int((s > 0).sum()),
        n_faltante=lambda s: int((s < 0).sum()),
    ).reset_index()
    g = g.merge(dirs, on="ArticuloID", how="left")
    g[["n_sobrante", "n_faltante"]] = g[["n_sobrante", "n_faltante"]].fillna(0).astype(int)
    g["sesgo"] = np.where(
        g.n_sobrante + g.n_faltante == 0, "sin diferencias",
        np.where(g.n_sobrante > g.n_faltante * 1.5, "sobrante",
                 np.where(g.n_faltante > g.n_sobrante * 1.5, "faltante", "mixto")))

    # --- Verificacion por recuento ---
    if verif is not None and not verif.empty:
        g = g.merge(verif, on="ArticuloID", how="left")
    for c, val_def in [("n_verificaciones", 0), ("n_confirmadas", 0),
                       ("tasa_confirmacion", np.nan), ("volatilidad", np.nan)]:
        if c not in g.columns:
            g[c] = val_def
    g["n_verificaciones"] = g["n_verificaciones"].fillna(0).astype(int)

    # --- Catalogo ---
    cols_p = [c for c in ["ArticuloID", "Nombre", "Linea", "Clase", "SubClase",
                          "ProveedorID", "EsDependiente", "MasterID", "UMB", "Activo"]
              if c in P.columns]
    g = g.merge(P[cols_p], on="ArticuloID", how="left")
    # El maestro no cubre todos los articulos contados: se completa con la
    # descripcion que quedo registrada en el propio conteo.
    desde_conteo = base.groupby("ArticuloID")["Descripcion"].first()
    if "Nombre" not in g.columns:
        g["Nombre"] = pd.NA
    g["Nombre"] = g["Nombre"].fillna(g["ArticuloID"].map(desde_conteo))

    g["n_suficiente"] = g.veces_contado >= config.MIN_CONTEOS_RANKING
    return g.sort_values("valor_abs", ascending=False).reset_index(drop=True)


def cobertura(perfil, P):
    """Cuanto del catalogo se ha tocado. Define el techo de cualquier prediccion."""
    contados = set(perfil.ArticuloID)
    total = len(P)
    una_vez = int((perfil.veces_contado == 1).sum())
    return pd.DataFrame([
        {"Concepto": "Productos en catalogo", "N": total, "%": 100.0},
        {"Concepto": "Contados al menos una vez", "N": len(contados),
         "%": round(len(contados) / total * 100, 1)},
        {"Concepto": "Contados una sola vez", "N": una_vez,
         "%": round(una_vez / total * 100, 1)},
        {"Concepto": f"Contados >= {config.MIN_CONTEOS_RANKING} veces (aptos para ranking)",
         "N": int(perfil.n_suficiente.sum()),
         "%": round(perfil.n_suficiente.sum() / total * 100, 1)},
        {"Concepto": "NUNCA contados", "N": total - len(contados),
         "%": round((total - len(contados)) / total * 100, 1)},
    ])
