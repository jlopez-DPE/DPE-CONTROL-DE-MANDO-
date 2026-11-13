# -*- coding: utf-8 -*-
"""
scoring.py - Los dos riesgos.

Consecuencia directa del hallazgo del 30.7%: un producto que falla siempre
pero cuyas diferencias desaparecen al recontar NO tiene un problema de
inventario, tiene un problema de conteo. Son dos rankings con dos acciones
distintas, y mezclarlos hace que se investigue lo que no hay que investigar.

    Riesgo de INVENTARIO -> investigar
    Riesgo de MEDICION   -> arreglar el proceso de conteo

Se usa promedio geometrico ponderado: si un factor es ~0, el score cae.
Es la semantica correcta ("hacen falta todos"), a diferencia de una suma,
donde un solo factor alto arrastra el resto.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config


def _rango_percentil(s):
    """Normaliza a 0-1 por rango percentil. Robusto ante outliers."""
    s = pd.to_numeric(s, errors="coerce")
    if s.notna().sum() <= 1:
        return pd.Series(np.zeros(len(s)), index=s.index)
    return s.rank(pct=True, na_option="bottom").fillna(0.0)


def _geom(factores, pesos):
    """Promedio geometrico ponderado, con piso para evitar ceros absolutos."""
    piso = config.PISO_FACTOR
    log = np.zeros(len(next(iter(factores.values()))))
    total = 0.0
    for nombre, w in pesos.items():
        f = np.clip(np.asarray(factores[nombre], dtype=float), piso, 1.0)
        log += w * np.log(f)
        total += w
    return np.exp(log / total) if total else np.zeros_like(log)


def calcular(perfil, tasa_global):
    """Anade los dos scores y sus factores al perfil de producto."""
    p = perfil.copy()

    # --- Factores comunes, todos en 0-1 ---
    p["f_impacto"] = _rango_percentil(p["valor_medio_abs"])
    p["f_frecuencia"] = p["tasa_falla"].clip(0, 1).fillna(0)

    # Confianza: tasa de confirmacion suavizada. Sin verificaciones se asume
    # la media global -> ni premia ni castiga por falta de evidencia.
    p["f_confianza"] = p["tasa_confirmacion"].fillna(tasa_global).clip(0, 1)

    recencia = 1 - (p["dias_desde_ultimo"].clip(0, config.DIAS_RECENCIA_MAX)
                    / config.DIAS_RECENCIA_MAX)
    racha = _rango_percentil(p["racha"].fillna(0))
    p["f_persistencia"] = (0.5 * recencia.fillna(0) + 0.5 * racha).clip(0, 1)

    p["f_inconsistencia"] = (1 - p["f_confianza"]).clip(0, 1)
    p["f_volatilidad"] = _rango_percentil(p["volatilidad"].fillna(0))
    p["f_exposicion"] = _rango_percentil(p["veces_contado"])

    # --- Score A: riesgo de inventario ---
    p["riesgo_inventario"] = 100 * _geom(
        {"impacto": p.f_impacto, "frecuencia": p.f_frecuencia,
         "confianza": p.f_confianza, "persistencia": p.f_persistencia},
        config.PESOS_RIESGO_INVENTARIO)

    # --- Score B: riesgo de medicion ---
    p["riesgo_medicion"] = 100 * _geom(
        {"frecuencia": p.f_frecuencia, "inconsistencia": p.f_inconsistencia,
         "volatilidad": p.f_volatilidad, "exposicion": p.f_exposicion},
        config.PESOS_RIESGO_MEDICION)

    # Nada con menos de MIN_CONTEOS_RANKING entra a un ranking.
    p.loc[~p.n_suficiente, ["riesgo_inventario", "riesgo_medicion"]] = np.nan

    p["clasificacion"] = np.select(
        [p.riesgo_inventario.isna(),
         p.riesgo_inventario >= p.riesgo_medicion * 1.25,
         p.riesgo_medicion >= p.riesgo_inventario * 1.25],
        ["evidencia insuficiente", "INVESTIGAR inventario", "CORREGIR conteo"],
        default="mixto")
    return p


def _formatear(rank, cols_extra):
    cols = ["ArticuloID", "Nombre", "Linea", "veces_contado", "veces_con_dif",
            "tasa_falla", "n_verificaciones", "tasa_confirmacion"] + cols_extra
    cols = [c for c in cols if c in rank.columns]
    r = rank[cols].copy()
    for c in ["tasa_falla", "tasa_confirmacion", "volatilidad"]:
        if c in r.columns:
            r[c] = r[c].round(3)
    for c in ["riesgo_inventario", "riesgo_medicion", "valor_abs", "valor_neto",
              "valor_medio_abs"]:
        if c in r.columns:
            r[c] = r[c].round(1)
    return r.reset_index(drop=True)


def ranking_inventario(p, n=40):
    r = p[p.n_suficiente].nlargest(n, "riesgo_inventario")
    return _formatear(r, ["valor_abs", "valor_neto", "racha", "dias_desde_ultimo",
                          "sesgo", "riesgo_inventario", "clasificacion"])


def ranking_medicion(p, n=40):
    r = p[p.n_suficiente].nlargest(n, "riesgo_medicion")
    return _formatear(r, ["volatilidad", "dif_media_abs", "riesgo_medicion",
                          "clasificacion"])


def priorizar_conteos(p, n=None, cuota=None, semilla=None):
    """
    Que contar manana. Distinto de que investigar.

    El ultimo termino es deliberadamente irracional: una fraccion se sortea
    entre productos sin historial reciente. Sin ese grupo de control el
    sistema solo aprende de lo que ya se mira, se autoconfirma, y los
    productos donde probablemente esta la perdida real quedan invisibles.
    """
    n = n or config.TOP_PRIORIZACION
    cuota = config.CUOTA_ALEATORIA if cuota is None else cuota
    rng = np.random.default_rng(config.SEMILLA if semilla is None else semilla)

    d = p.copy()
    espera = _rango_percentil(d["dias_desde_ultimo"].fillna(config.DIAS_RECENCIA_MAX))
    riesgo = (d["riesgo_inventario"].fillna(0) / 100).clip(0, 1)
    d["score_prioridad"] = (0.6 * riesgo + 0.4 * espera) * 100

    n_azar = int(round(n * cuota))
    n_riesgo = n - n_azar

    dirigidos = d[d.n_suficiente].nlargest(n_riesgo, "score_prioridad").copy()
    dirigidos["motivo"] = "riesgo + tiempo sin contar"

    universo = d[~d.ArticuloID.isin(dirigidos.ArticuloID)]
    if len(universo):
        idx = rng.choice(len(universo), size=min(n_azar, len(universo)), replace=False)
        azar = universo.iloc[idx].copy()
        azar["motivo"] = "CUOTA ALEATORIA (grupo de control)"
        azar["score_prioridad"] = np.nan
    else:
        azar = universo.head(0).copy()
        azar["motivo"] = ""

    out = pd.concat([dirigidos, azar], ignore_index=True)
    cols = ["ArticuloID", "Nombre", "Linea", "motivo", "score_prioridad",
            "riesgo_inventario", "dias_desde_ultimo", "veces_contado",
            "tasa_falla", "valor_abs"]
    cols = [c for c in cols if c in out.columns]
    out = out[cols].copy()
    for c in ["score_prioridad", "riesgo_inventario", "valor_abs"]:
        if c in out.columns:
            out[c] = out[c].round(1)
    if "tasa_falla" in out.columns:
        out["tasa_falla"] = out["tasa_falla"].round(3)
    return out


def pareto(p, sobre="valor_abs"):
    """Concentracion del valor. La buena noticia del diagnostico."""
    d = p[p[sobre] > 0].sort_values(sobre, ascending=False)
    if d.empty:
        return pd.DataFrame()
    total = d[sobre].sum()
    filas = []
    for n in [5, 10, 20, 50, 100]:
        if len(d) >= n:
            filas.append({"Top N productos": n,
                          "Valor acumulado": round(d[sobre].head(n).sum(), 0),
                          "% del total": round(d[sobre].head(n).sum() / total * 100, 1)})
    filas.append({"Top N productos": f"TODOS ({len(d)})",
                  "Valor acumulado": round(total, 0), "% del total": 100.0})
    return pd.DataFrame(filas)
