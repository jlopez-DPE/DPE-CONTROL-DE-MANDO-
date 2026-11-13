# -*- coding: utf-8 -*-
"""
export.py - Salida en Excel.

Cada hoja declara sobre que base se calculo. Un numero suelto que nadie
puede auditar no sirve para una investigacion.
"""
import sys
from datetime import datetime
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config

ANCHOS = {"Nombre": 46, "Descripcion": 46, "Concepto": 44, "Consecuencia": 52,
          "Lectura": 40, "lectura": 34, "motivo": 30, "clasificacion": 24,
          "ArticuloID": 14, "Valor": 22, "Dimension": 20, "Etiqueta": 14}


def _ajustar(ws, df):
    from openpyxl.utils import get_column_letter
    for i, col in enumerate(df.columns, start=1):
        if col in ANCHOS:
            ancho = ANCHOS[col]
        else:
            largos = df[col].astype(str).str.len()
            mayor = largos.max() if len(largos) else 0
            mayor = 0 if pd.isna(mayor) else int(mayor)
            ancho = min(max(mayor, len(str(col))) + 2, 30)
        ws.column_dimensions[get_column_letter(i)].width = max(ancho, 9)
    ws.freeze_panes = "A2"


def escribir(hojas, ruta=None):
    """hojas: dict {nombre_hoja: DataFrame}, en el orden en que deben aparecer."""
    if ruta is None:
        sello = datetime.now().strftime("%Y-%m-%d_%H%M")
        ruta = config.OUTPUT_DIR / f"Investigacion_Inventario_{sello}.xlsx"
    ruta = Path(ruta)

    with pd.ExcelWriter(ruta, engine="openpyxl") as xw:
        for nombre, df in hojas.items():
            if df is None or not isinstance(df, pd.DataFrame):
                continue
            hoja = nombre[:31]
            if df.empty:
                pd.DataFrame({"(sin datos)": []}).to_excel(xw, sheet_name=hoja, index=False)
                continue
            df.to_excel(xw, sheet_name=hoja, index=False)
            _ajustar(xw.sheets[hoja], df)

    return ruta


def portada(meta):
    """Hoja 0: que se corrio, sobre que datos, y con que parametros."""
    filas = [(k, v) for k, v in meta.items()]
    return pd.DataFrame(filas, columns=["Concepto", "Valor"])


# ============================================================
# Nombres legibles. El Excel lo lee gente que no escribio el codigo.
# ============================================================
NOMBRES = {
    "ArticuloID": "Código", "Nombre": "Producto", "Linea": "Línea",
    "Clase": "Clase", "SubClase": "Subclase",
    "veces_contado": "Veces contado", "veces_con_dif": "Veces con diferencia",
    "tasa_falla": "% de veces que falla",
    "n_verificaciones": "Recuentos hechos",
    "tasa_confirmacion": "% que el recuento confirma",
    "volatilidad": "Variación entre recuentos",
    "valor_abs": "RD$ acumulado", "valor_neto": "RD$ neto (− = falta)",
    "valor_medio_abs": "RD$ promedio por diferencia",
    "dif_media_abs": "Diferencia promedio (unidades)",
    "racha": "Conteos seguidos fallando",
    "dias_desde_ultimo": "Días sin contarse",
    "sesgo": "Tiende a", "clasificacion": "Qué hacer",
    "riesgo_inventario": "Riesgo de inventario (0-100)",
    "riesgo_medicion": "Riesgo de medición (0-100)",
    "score_prioridad": "Prioridad (0-100)",
    "motivo": "Por qué está en la lista",
    "n_almacenes": "En cuántos almacenes", "almacenes": "Almacenes",
    "Dimension": "Se agrupó por", "Valor": "Grupo", "n": "Líneas",
    "fallas": "Con diferencia", "tasa_resto": "% que falla el resto",
    "diferencia_pp": "Puntos por encima del resto",
    "significativo": "¿Real o azar?", "lectura": "Lectura",
    "p": "p (probabilidad de azar)", "z": "z",
    "tasa_base_global": "% base global",
    "Concepto": "Concepto", "Lineas": "Líneas", "Consecuencia": "Qué implica",
}

PORCENTAJES = {"tasa_falla", "tasa_confirmacion", "tasa_resto", "tasa_base_global"}


def legible(df):
    """Renombra columnas, pasa tasas a porcentaje y traduce booleanos."""
    if df is None or df.empty:
        return df
    d = df.copy()
    for c in PORCENTAJES & set(d.columns):
        d[c] = (d[c] * 100).round(1)
    if "significativo" in d.columns:
        d["significativo"] = d["significativo"].map(
            {True: "REAL", False: "puede ser azar", 1: "REAL", 0: "puede ser azar"})
    for c in ["volatilidad", "score_prioridad", "riesgo_inventario", "riesgo_medicion"]:
        if c in d.columns:
            d[c] = d[c].round(2 if c == "volatilidad" else 1)
    return d.rename(columns={k: v for k, v in NOMBRES.items() if k in d.columns})
