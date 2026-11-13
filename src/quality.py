# -*- coding: utf-8 -*-
"""
quality.py - Marcado de calidad de dato.

Principio de auditoria: ninguna fila se elimina jamas. Todas se marcan,
y cada indicador declara sobre que base se calculo.

Los cuatro defectos vienen del diagnostico de Fase 0:
  - 1,159 lineas (26.7%) sin conteo fisico registrado
  -     6 lineas con digitaciones de 10k/100k/1M que inyectan RD$202.7M
  - 1,037 lineas sin costo utilizable
  -    98 lineas con stock negativo en el ERP
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config


def marcar(D):
    """Anade las banderas de calidad al detalle. No borra nada."""
    d = D.copy()

    # 1. No se registro conteo fisico.
    #    Ojo: el WMS calcula Diferencia = 0 - Stock, o sea trata "no contado"
    #    como "contado en cero" y genera faltantes que nunca existieron.
    d["sin_conteo_fisico"] = d["Total_Convertido"].isna()
    d["faltante_fantasma"] = (
        d["sin_conteo_fisico"]
        & d["Diferencia"].notna()
        & ((d["Diferencia"] + d["Stock_Snapshot"]).abs() < 0.01)
    )

    # 2. Cantidad fuera de rango: digitacion, no conteo.
    redonda = d["Total_Convertido"].isin(config.CANTIDADES_IMPOSIBLES)
    desproporcionada = (
        d["Total_Convertido"].notna()
        & (d["Total_Convertido"] > config.PISO_ABSOLUTO_SOSPECHA)
        & (d["Total_Convertido"]
           > config.RATIO_FISICO_VS_STOCK * d["Stock_Snapshot"].abs().clip(lower=1))
    )
    d["cantidad_fuera_rango"] = redonda | desproporcionada

    # 3. Sin costo -> la linea existe, pero no se puede valorar.
    d["sin_costo"] = d["Costo_Snapshot"].isna() | (d["Costo_Snapshot"] == 0)

    # 4. Stock negativo en el ERP: imposibilidad fisica, error de sistema.
    d["stock_negativo"] = d["Stock_Snapshot"].fillna(0) < 0

    # --- Aptitud: dos niveles distintos, no uno ---
    # Sin costo se puede analizar en cantidad, pero no en valor.
    d["apto_cantidad"] = ~d["sin_conteo_fisico"] & ~d["cantidad_fuera_rango"]
    d["apto_valor"] = d["apto_cantidad"] & ~d["sin_costo"]

    # Valor de la diferencia (solo tiene sentido donde hay costo)
    d["ValorDif"] = np.where(d["apto_valor"], d["Diferencia"] * d["Costo_Snapshot"], np.nan)

    # Diferencia relativa al stock del sistema
    d["dif_pct"] = np.where(
        d["Stock_Snapshot"].abs() > 0.001,
        d["Diferencia"] / d["Stock_Snapshot"].abs() * 100,
        np.nan,
    )
    return d


def es_exacta(d, tol_unidades=None, tol_valor=None):
    """Serie booleana: la linea cuadra dentro de la tolerancia configurada."""
    tol_u = config.TOLERANCIA_UNIDADES if tol_unidades is None else tol_unidades
    tol_v = config.TOLERANCIA_VALOR if tol_valor is None else tol_valor
    dentro_u = d["Diferencia"].abs() <= max(tol_u, 0.001)
    if tol_v and tol_v > 0:
        dentro_v = (d["Diferencia"] * d["Costo_Snapshot"]).abs() <= tol_v
        return dentro_u | dentro_v.fillna(False)
    return dentro_u


def resumen(d, conteos_duplicados=None):
    """Tabla de defectos, para el reporte y para la conversacion con el negocio."""
    n = len(d)
    filas = [
        ("Lineas totales", n, ""),
        ("ConteoID duplicados en cabecera", len(conteos_duplicados or []),
         "Los ciclicos usan CIC-fecha-HHMM sin sufijo: dos en el mismo minuto colisionan"),
        ("Sin conteo fisico registrado", int(d.sin_conteo_fisico.sum()),
         "Se confunde 'no contado' con 'contado en cero'"),
        ("  de esas, faltante fantasma", int(d.faltante_fantasma.sum()),
         "Registran un faltante que nunca existio"),
        ("Cantidad fuera de rango", int(d.cantidad_fuera_rango.sum()),
         "Digitacion, no conteo. Sin control de rango en el campo"),
        ("Sin costo utilizable", int(d.sin_costo.sum()),
         "La linea no se puede valorar"),
        ("Stock negativo en el ERP", int(d.stock_negativo.sum()),
         "Imposibilidad fisica: error de sistema comprobado"),
        ("APTAS para analisis de cantidad", int(d.apto_cantidad.sum()), ""),
        ("APTAS para analisis de valor", int(d.apto_valor.sum()), ""),
    ]
    r = pd.DataFrame(filas, columns=["Concepto", "Lineas", "Consecuencia"])
    r["% del total"] = (r["Lineas"] / n * 100).round(1)
    return r[["Concepto", "Lineas", "% del total", "Consecuencia"]]


def eri_por_tolerancia(d):
    """ERI a distintos niveles de tolerancia. La decision es del negocio."""
    base = d[d.apto_cantidad]
    filas = []
    for tol in config.TOLERANCIAS_REPORTE:
        ex = (base["Diferencia"].abs() <= max(tol, 0.001)).sum()
        filas.append({
            "Tolerancia (unidades)": tol,
            "Lineas exactas": int(ex),
            "Base": len(base),
            "ERI %": round(ex / len(base) * 100, 1) if len(base) else 0.0,
        })
    return pd.DataFrame(filas)
