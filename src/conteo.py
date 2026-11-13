# -*- coding: utf-8 -*-
"""
conteo.py - Lee la lista de discrepancias que sale del WMS.

El motor no se ejecuta solo ni todos los dias: se ejecuta cuando hay una
diferencia que investigar. Para eso hace falta que la entrada sea un archivo
que el analista pueda producir en un minuto, no un diccionario dentro de un
.py que hay que editar cada vez.

QUE ESPERA

    Un CSV o un Excel con las columnas del Reporte de Discrepancias del WMS.
    Los nombres se reconocen con tolerancia porque cada exportacion los
    escribe distinto: "SKU" o "PRODUCTO / SKU" o "Articulo ID", "DIFERENCIA"
    o "Dif.", "IMPACTO $" o "Impacto".

    Solo hacen falta dos columnas: el codigo y la diferencia. El resto
    -teorico, fisico, costo, impacto- se usa si viene y se calcula o se
    consulta al ERP si no.

EL CODIGO SE LEE COMO TEXTO, SIEMPRE

    Los articulos del SIC son varchar(12) con ceros a la izquierda:
    002026010004. Cualquier lector que los interprete como numero devuelve
    2026010004 y todas las consultas al ERP salen vacias sin dar un solo
    error. Es el fallo mas caro de este proyecto y aqui se cierra en la
    lectura, antes de que el dato entre al sistema.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from src import sic

# Cada exportacion del WMS nombra las columnas a su manera
ALIAS = {
    "articulo": ["sku", "producto / sku", "articulo", "articuloid", "articulo id",
                 "codigo", "código", "item"],
    "nombre":   ["producto", "nombre", "descripcion", "descripción"],
    "teorico":  ["teorico", "teórico", "sistema", "stock"],
    "fisico":   ["fisico", "físico", "contado", "conteo"],
    "diferencia": ["diferencia", "dif", "dif.", "ajuste", "dif ant", "dif. ant."],
    "costo":    ["costo u.", "costo u", "costo", "costo unitario"],
    "impacto":  ["impacto $", "impacto", "valor", "impacto rd$"],
    # El ERP agrupa por clase y ahi Adulto y Cinturin caen juntos en "PAÑALES
    # DESECHABLES". Si el analista distingue mas fino que el catalogo, lo
    # escribe en esta columna y manda sobre el ERP.
    "familia":  ["familia", "grupo", "linea", "línea"],
}
# Un codigo de articulo del SIC tiene doce digitos; los cortos son heredados
LARGOS_VALIDOS = {4, 10, 12}


def _normalizar(col):
    return str(col).strip().lower().replace("\n", " ").replace("  ", " ")


def _mapear(columnas):
    """Traduce las cabeceras del archivo a los nombres que usa el motor."""
    encontrado, usadas = {}, set()
    norm = {c: _normalizar(c) for c in columnas}
    for destino, posibles in ALIAS.items():
        for col, n in norm.items():
            if col in usadas:
                continue
            if n in posibles or any(n.startswith(p) for p in posibles):
                encontrado[destino] = col
                usadas.add(col)
                break
    return encontrado


def leer(ruta, hoja=0):
    """
    Lee el archivo y devuelve un DataFrame con lo que el motor necesita.

    No inventa nada: si falta el costo, la columna queda vacia y quien la
    necesite decide si consultarla o prescindir de ella.
    """
    ruta = Path(ruta)
    if ruta.suffix.lower() in (".xlsx", ".xls"):
        # dtype=str en todo: dejar que pandas adivine es como se pierden los
        # ceros a la izquierda del codigo de articulo.
        d = pd.read_excel(ruta, sheet_name=hoja, dtype=str)
    else:
        d = pd.read_csv(ruta, dtype=str, sep=None, engine="python")
    if d.empty:
        raise ValueError(f"{ruta.name} no tiene filas")

    mapa = _mapear(d.columns)
    if "articulo" not in mapa:
        raise ValueError(
            f"No se encontro la columna del codigo de articulo en {ruta.name}. "
            f"Cabeceras leidas: {list(d.columns)}")
    if "diferencia" not in mapa:
        raise ValueError(
            f"No se encontro la columna de diferencia en {ruta.name}. "
            f"Cabeceras leidas: {list(d.columns)}")

    out = pd.DataFrame()
    out["ArticuloID"] = d[mapa["articulo"]].astype(str).str.strip()
    for campo in ("nombre", "familia"):
        if campo in mapa:
            out[campo] = d[mapa[campo]].astype(str).str.strip()
    for campo in ("teorico", "fisico", "diferencia", "costo", "impacto"):
        if campo in mapa:
            out[campo] = pd.to_numeric(
                d[mapa[campo]].astype(str).str.replace(r"[,$\s]", "", regex=True)
                .str.replace("−", "-", regex=False), errors="coerce")

    out = out[out.ArticuloID.str.len() > 0].copy()
    out = out[out.diferencia.notna()].copy()
    return out


def validar(d):
    """
    Devuelve los avisos que hay que mirar antes de confiar en la lectura.

    No levanta: un archivo con una fila rara sigue siendo util. Pero el que
    lo corre tiene que ver los avisos, porque un codigo truncado no da error
    y devuelve un analisis vacio que parece correcto.
    """
    avisos = []
    raros = d[~d.ArticuloID.str.len().isin(LARGOS_VALIDOS)]
    if len(raros):
        avisos.append(
            f"{len(raros)} codigos con largo inesperado "
            f"({sorted(set(raros.ArticuloID.str.len()))}): "
            f"{', '.join(raros.ArticuloID.head(3))}. "
            f"Un codigo truncado devuelve analisis vacio sin dar error.")
    if "teorico" in d and "fisico" in d:
        calc = (d.fisico - d.teorico).round(3)
        desvia = d[(calc - d.diferencia.round(3)).abs() > 0.01]
        if len(desvia):
            avisos.append(
                f"{len(desvia)} filas donde fisico - teorico no da la diferencia "
                f"declarada. Se usa la diferencia del archivo.")
    dup = d[d.ArticuloID.duplicated(keep=False)]
    if len(dup):
        avisos.append(f"{dup.ArticuloID.nunique()} codigos repetidos en el archivo.")
    return avisos


def enriquecer(d, decimales_ignorados=1.0):
    """
    Completa nombre, familia y costo desde el ERP.

    La familia sale de la clase del catalogo -"PAÑALES DESECHABLES", "WIPES -
    PAÑITOS HÚMEDOS"- y no de los digitos del codigo. Agrupar por prefijo
    parecia razonable y estaba mal: 002001 cubre Adulto y Cinturin por igual,
    y el informe salia con las dos familias mezcladas bajo un titulo tomado
    del primer producto de la lista.

    Si el archivo trae columna de familia, esa manda: el analista distingue
    Adulto de Cinturin y el catalogo no.

    El nombre del ERP manda sobre el del archivo, que viene recortado por el
    ancho de una pantalla.
    """
    d = d.copy()
    d["familia_id"] = d.ArticuloID.str[:6]
    arts = sorted(set(d.ArticuloID))
    if arts:
        lista = ",".join(f"'{a}'" for a in arts)
        cat = sic.consultar(f"""
            SELECT a.ArticuloID, a.Nombre, m.Nombre AS Medida, a.CostoPromedio,
                   c.Nombre AS clase_erp
            FROM TinvArticulos a WITH (NOLOCK)
            LEFT JOIN TinvMedidas m WITH (NOLOCK) ON m.MedidaID = a.MedidaID
            LEFT JOIN TinvClases c WITH (NOLOCK) ON c.ClaseID = a.ClaseID
            WHERE a.ArticuloID IN ({lista})""")
        if len(cat):
            cat["ArticuloID"] = cat.ArticuloID.astype(str).str.strip()
            d = d.merge(cat, on="ArticuloID", how="left")
            d["nombre"] = d.Nombre.fillna(d.get("nombre"))
            d["unidad"] = d.Medida.fillna("unidades").str.lower()
            del_archivo = d["familia"] if "familia" in d else None
            d["familia"] = d.clase_erp.fillna("Familia " + d.familia_id).str.title()
            if del_archivo is not None:
                d["familia"] = del_archivo.fillna(d.familia)
    if "impacto" not in d or d.impacto.isna().all():
        base = d.get("costo")
        if base is None or base.isna().all():
            base = d.get("CostoPromedio")
        if base is not None:
            d["impacto"] = (d.diferencia * pd.to_numeric(base, errors="coerce")).round(0)
    d["material"] = d.diferencia.abs() >= decimales_ignorados
    return d


def desde_archivo(ruta, hoja=0, decimales_ignorados=1.0):
    """Lectura completa: leer, avisar y enriquecer. Devuelve (datos, avisos)."""
    d = leer(ruta, hoja)
    avisos = validar(d)
    return enriquecer(d, decimales_ignorados), avisos
