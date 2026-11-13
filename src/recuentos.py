# -*- coding: utf-8 -*-
"""
recuentos.py - La verificacion independiente.

El WMS encadena recuentos con ConteoPadreID. Eso convierte cada recuento
en una SEGUNDA MEDICION del mismo hecho, y es el activo mas valioso del
sistema: la operacion genera etiquetas supervisadas sin capturar nada nuevo.

Diagnostico Fase 0 sobre 1,468 pares:
    CONFIRMADA   30.7%  -> la diferencia es real
    DESAPARECIO  31.7%  -> error del primer conteo
    CAMBIO       37.6%  -> el conteo no es reproducible
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config

CONFIRMADA = "CONFIRMADA"
DESAPARECIO = "DESAPARECIO"
CAMBIO = "CAMBIO"
APARECIO = "APARECIO"
# Padre e hijo coinciden en que no hay diferencia. Antes caian en CAMBIO por
# el default del np.select, y ahi decian lo contrario de lo que pasa: no
# cambio nada, los dos midieron lo mismo. Son pocas -7 de 1,067- porque un
# recuento arrastra las lineas que no fallaron del conteo original, pero
# contarlas como "no reproducible" es exactamente al reves.
SIN_DIFERENCIA = "SIN DIFERENCIA"


def construir_cadenas(H):
    """Anade raiz de cadena y profundidad a la cabecera de conteos."""
    h = H.copy()
    padre = dict(zip(h["ConteoID"], h["ConteoPadreID"]))

    def subir(cid):
        """Sube hasta la raiz de la cadena. Devuelve (raiz, saltos)."""
        visto, actual, saltos = set(), cid, 0
        while True:
            p = padre.get(actual)
            # Un padre valido es una cadena no vacia. Ojo: pandas devuelve el
            # ausente como NaN, no como None, y `NaN is None` es falso.
            if not isinstance(p, str) or not p.strip() or p in visto or saltos > 20:
                return actual, saltos
            visto.add(actual)
            actual, saltos = p, saltos + 1

    # Lista por comprension, no Series.map: map con funciones que devuelven
    # tuplas no conserva los valores en pandas 3.
    raices = [subir(c) for c in h["ConteoID"]]
    h["cadena_raiz"] = [r[0] for r in raices]
    h["profundidad"] = [r[1] for r in raices]
    h["es_recuento"] = h["ConteoPadreID"].notna()
    return h


def verificar(DL, H):
    """
    Compara cada recuento contra su conteo padre, articulo por articulo.
    DL: detalle ya marcado por quality y unido a cabecera.
    Devuelve un DataFrame de pares con su etiqueta.
    """
    apt = DL[DL.apto_cantidad].copy()
    por_conteo = {cid: g for cid, g in apt.groupby("ConteoID")}

    hijos = H[H["ConteoPadreID"].notna()]
    pares = []
    for _, fila in hijos.iterrows():
        hijo, padre = fila["ConteoID"], fila["ConteoPadreID"]
        dh, dp = por_conteo.get(hijo), por_conteo.get(padre)
        if dh is None or dp is None:
            continue
        cols_p = ["ArticuloID", "Descripcion", "Diferencia", "Total_Convertido",
                  "Stock_Snapshot", "Costo_Snapshot"]
        cols_h = ["ArticuloID", "Diferencia", "Total_Convertido"]
        m = dp[cols_p].merge(dh[cols_h], on="ArticuloID", suffixes=("_padre", "_hijo"))
        if m.empty:
            continue
        m["conteo_padre"] = padre
        m["conteo_hijo"] = hijo
        m["AlmacenID"] = fila["AlmacenID"]
        m["FechaCreacion"] = fila["FechaCreacion"]
        m["cadena_raiz"] = fila.get("cadena_raiz")
        pares.append(m)

    if not pares:
        return pd.DataFrame()

    V = pd.concat(pares, ignore_index=True)
    V = V.dropna(subset=["Diferencia_padre", "Diferencia_hijo"])

    tol = max(config.TOLERANCIA_UNIDADES, 0.001)
    dif_p, dif_h = V["Diferencia_padre"], V["Diferencia_hijo"]
    padre_fallo = dif_p.abs() > tol
    hijo_fallo = dif_h.abs() > tol
    igual = (dif_h - dif_p).abs() <= tol

    V["etiqueta"] = np.select(
        [~padre_fallo & ~hijo_fallo,
         ~padre_fallo & hijo_fallo,
         padre_fallo & hijo_fallo & igual,
         padre_fallo & ~hijo_fallo],
        [SIN_DIFERENCIA, APARECIO, CONFIRMADA, DESAPARECIO],
        default=CAMBIO,
    )
    # Solo los pares donde el conteo original detecto algo sirven para medir
    # si el sistema acierta al detectar. Los "APARECIO" se guardan aparte.
    V["evaluable"] = padre_fallo
    V["delta_medicion"] = (V["Total_Convertido_hijo"] - V["Total_Convertido_padre"]).abs()
    return V


def resumen_global(V):
    """El reparto 30.7 / 31.7 / 37.6 recalculado sobre los datos vigentes."""
    ev = V[V.evaluable]
    if ev.empty:
        return pd.DataFrame(), 0.0
    r = (ev["etiqueta"].value_counts(normalize=True) * 100).round(1)
    n = ev["etiqueta"].value_counts()
    tabla = pd.DataFrame({
        "Pares": n,
        "%": r,
        "Lectura": pd.Series({
            CONFIRMADA:  "Diferencia real: el recuento la reproduce",
            DESAPARECIO: "Error del primer conteo",
            CAMBIO:      "Conteo no reproducible",
        }),
    }).dropna(subset=["Pares"])
    tasa = float(ev["etiqueta"].eq(CONFIRMADA).mean())
    return tabla.reset_index(names="Etiqueta"), tasa


def perfil_verificacion(V, tasa_global):
    """
    Por producto: cuantas veces se verifico, cuantas se confirmo, y la tasa
    SUAVIZADA hacia la media global.

    Sin suavizar, un producto con 1 verificacion confirmada da 100% y se
    colaria al tope de cualquier ranking. Con K=3 hace falta evidencia real
    para separarse de la media.
    """
    ev = V[V.evaluable]
    if ev.empty:
        return pd.DataFrame(columns=[
            "ArticuloID", "n_verificaciones", "n_confirmadas",
            "tasa_confirmacion_cruda", "tasa_confirmacion", "volatilidad"])

    g = ev.groupby("ArticuloID").agg(
        n_verificaciones=("etiqueta", "size"),
        n_confirmadas=("etiqueta", lambda s: int((s == CONFIRMADA).sum())),
        n_desaparecio=("etiqueta", lambda s: int((s == DESAPARECIO).sum())),
        n_cambio=("etiqueta", lambda s: int((s == CAMBIO).sum())),
    ).reset_index()

    g["tasa_confirmacion_cruda"] = g.n_confirmadas / g.n_verificaciones
    k = config.SUAVIZADO_K
    g["tasa_confirmacion"] = (g.n_confirmadas + k * tasa_global) / (g.n_verificaciones + k)

    # Volatilidad: coeficiente de variacion del conteo fisico dentro de la
    # misma cadena. Mide "nadie logra contar esto dos veces igual".
    largo = pd.concat([
        ev[["cadena_raiz", "ArticuloID", "Total_Convertido_padre"]]
          .rename(columns={"Total_Convertido_padre": "fisico"}),
        ev[["cadena_raiz", "ArticuloID", "Total_Convertido_hijo"]]
          .rename(columns={"Total_Convertido_hijo": "fisico"}),
    ], ignore_index=True).dropna(subset=["fisico"])

    cad = largo.groupby(["cadena_raiz", "ArticuloID"])["fisico"].agg(["mean", "std", "size"])
    cad = cad[cad["size"] >= 2]
    cad["cv"] = cad["std"] / cad["mean"].abs().clip(lower=1)
    vol = cad.groupby("ArticuloID")["cv"].mean().rename("volatilidad").reset_index()

    return g.merge(vol, on="ArticuloID", how="left")
