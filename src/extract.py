# -*- coding: utf-8 -*-
"""
extract.py - Lectura del export del WMS.

Responsabilidad unica: leer el libro y devolver DataFrames tipados.
No calcula nada, no juzga nada. Solo normaliza tipos y nombres.
"""
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config

# La pestana WMS_Usuarios trae contrasenas en texto plano. Nunca entran
# al almacen analitico ni a ningun export.
COLUMNAS_PROHIBIDAS = {"Password", "Contrasena", "Clave"}

NUMERICAS_DETALLE = [
    "Cantidad_Esperada", "Stock_Snapshot", "Costo_Snapshot", "Conteo_Cajas",
    "Conteo_Unidades", "Cantidad_Averiada", "Total_Convertido", "Factor_Caja",
    "Diferencia", "Cantidad_Recibida_Logistica",
]


def localizar_export(ruta=None):
    """Devuelve el export a usar: el indicado, o el mas reciente de data/input."""
    if ruta:
        p = Path(ruta)
        if not p.exists():
            raise FileNotFoundError(f"No existe el export indicado: {p}")
        return p
    candidatos = sorted(config.INPUT_DIR.glob(config.INPUT_GLOB))
    if not candidatos:
        raise FileNotFoundError(
            f"No hay ningun archivo {config.INPUT_GLOB} en {config.INPUT_DIR}.\n"
            f"Exporta la hoja del WMS a .xlsx y dejala ahi."
        )
    return candidatos[-1]


def _quitar_prohibidas(df):
    sobran = [c for c in df.columns if c in COLUMNAS_PROHIBIDAS]
    return df.drop(columns=sobran) if sobran else df


def leer(ruta=None):
    """Lee el libro completo. Devuelve dict de DataFrames."""
    archivo = localizar_export(ruta)
    xl = pd.ExcelFile(archivo)
    faltan = [h for h in config.HOJAS.values() if h not in xl.sheet_names]
    if faltan:
        raise ValueError(
            f"Al export le faltan pestanas: {faltan}\n"
            f"Encontradas: {xl.sheet_names}"
        )

    # Los codigos son TEXTO, no numeros: ArticuloID en SIC es varchar de 12
    # con ceros a la izquierda ("001003010006"). Leerlos como numero los
    # trunca y el cruce contra el ERP devuelve vacio en silencio.
    COMO_TEXTO = ("ArticuloID", "MasterID", "ProveedorID", "ConteoID",
                  "ConteoPadreID", "DetalleID", "ReferenciaERP_Cierre")
    d = {}
    for clave, hoja in config.HOJAS.items():
        df = xl.parse(hoja)
        cols = [c for c in df.columns if c in COMO_TEXTO]
        if cols:
            df = xl.parse(hoja, dtype={c: str for c in cols})
        d[clave] = _quitar_prohibidas(df)

    # --- Cabecera de conteos ---
    H = d["conteos"]
    H["FechaCreacion"] = pd.to_datetime(H["FechaCreacion"], errors="coerce")
    H["FechaCierre"] = pd.to_datetime(H["FechaCierre"], errors="coerce")
    H["ConteoID"] = H["ConteoID"].astype(str).str.strip()
    H["ConteoPadreID"] = (H["ConteoPadreID"].astype(str).str.strip()
                          .replace({"nan": None, "": None, "None": None}))
    H["AlmacenID"] = pd.to_numeric(H["AlmacenID"], errors="coerce").astype("Int64")
    H["exportado_erp"] = H["Estado_Logistica"].eq("Exportado ERP")
    # Las referencias son identificadores, no cantidades. Se tratan como texto:
    # hay al menos una de 24 digitos (dos numeros pegados) que desborda cualquier
    # entero, y sumarlas o compararlas como numero no tendria sentido igualmente.
    for c in ("ReferenciaERP_Cierre", "ReferenciaOrigen"):
        if c in H.columns:
            H[c] = (H[c].astype(str).str.strip()
                    .replace({"nan": None, "": None, "None": None}))

    # Colision de identificadores: los conteos ciclicos usan CIC-fecha-HHMM,
    # sin el sufijo aleatorio que si llevan las recepciones (REC-...-83). Dos
    # ciclicos creados en el mismo minuto comparten ConteoID. Si no se resuelve,
    # el cruce con el detalle duplica lineas.
    dup = H[H.duplicated("ConteoID", keep=False)]
    d["_conteos_duplicados"] = sorted(dup["ConteoID"].unique().tolist())
    if len(dup):
        H = (H.sort_values("FechaCreacion")
               .drop_duplicates(subset="ConteoID", keep="last"))

    # --- Detalle ---
    D = d["detalle"]
    D["ConteoID"] = D["ConteoID"].astype(str).str.strip()
    D["ArticuloID"] = D["ArticuloID"].astype(str).str.strip()
    for c in NUMERICAS_DETALLE:
        if c in D.columns:
            D[c] = pd.to_numeric(D[c], errors="coerce")

    # Guarda contra truncado: en SIC los codigos son de 12 caracteres (con
    # ceros a la izquierda) o de 4. Un largo intermedio es la firma de que
    # alguien los leyo como numero y les comio los ceros. Si eso pasa, el
    # cruce contra el ERP devuelve vacio SIN dar error, que es la peor
    # forma de fallar.
    LARGOS_VALIDOS = {4, 10, 12}          # el 10 es un articulo mal dado de alta
    largos = D["ArticuloID"].str.len()
    sospechosos = D.loc[~largos.isin(LARGOS_VALIDOS), "ArticuloID"].unique()
    d["_articulos_truncados"] = sorted(sospechosos.tolist())

    # --- Maestro de productos ---
    P = d["productos"]
    P["ArticuloID"] = P["ArticuloID"].astype(str).str.strip()
    P["MasterID"] = P["MasterID"].astype(str).str.strip().replace({"nan": None, "": None})
    P = P.drop_duplicates(subset="ArticuloID", keep="first")

    d["conteos"], d["detalle"], d["productos"] = H, D, P
    d["_archivo"] = archivo
    return d


def unir_detalle_cabecera(D, H):
    """Detalle enriquecido con el contexto de su conteo."""
    cols = ["ConteoID", "FechaCreacion", "TipoOrigen", "AlmacenID", "Estado",
            "UsuarioAsignado", "Prioridad", "ConteoPadreID", "exportado_erp",
            "ReferenciaOrigen", "ReferenciaERP_Cierre"]
    return D.merge(H[cols], on="ConteoID", how="left")
