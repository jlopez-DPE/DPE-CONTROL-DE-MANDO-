# -*- coding: utf-8 -*-
"""
alertas.py - Disparadores de conteo preventivo.

DE FORENSE A PREVENTIVO

    Hasta aqui el motor explica lo que ya paso. Este modulo usa lo mismo para
    decidir que hay que contar MANANA: si entra mercancia de un proveedor que
    historicamente llega mal, se dispara un conteo ciclico dirigido a ese
    producto antes de que se guarde y se mezcle con el resto.

    La ventana importa. Una diferencia de recepcion detectada el mismo dia se
    reclama al proveedor; detectada en el conteo ciclico de dentro de dos
    meses ya no se puede atribuir a nadie y se convierte en merma.

POR QUE NO BASTA CON "TASA DE ERROR > X"

    Un proveedor con 2 recepciones y 2 diferencias tiene tasa 100%. Otro con
    216 recepciones y 175 diferencias tiene 81%. Ordenar por tasa pone primero
    al de dos, y el equipo de conteo pierde el dia con el proveedor
    equivocado. Aqui se ordena por el LIMITE INFERIOR DE WILSON, que castiga
    la muestra pequena: el de 216 sube y el de 2 baja hasta que acumule
    historial.

    Es el mismo criterio que ya usa patrones.py para no publicar hallazgos que
    son ruido.

ADVERTENCIA SOBRE EL DATO DE ORIGEN

    La columna de diferencia del WMS -"Diferencia Global"- todavia no tiene
    semantica confirmada por operaciones: no consta si un positivo significa
    que llego de mas o que falto. Por eso este modulo NO afirma direccion ni
    convierte a dinero. Cuenta si una recepcion cuadro o no, que es una
    afirmacion sostenible con lo que hoy se sabe, y deja el campo y el umbral
    como parametros para el dia que se confirme.
"""
import math
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

MIN_RECEPCIONES = 5        # por debajo de esto no se perfila a nadie
UMBRAL_WILSON = 0.35       # limite inferior a partir del cual se dispara
TOL_CUADRE = 0.01          # una diferencia menor que esto es cuadre
DIAS_SNAPSHOT = 2          # antiguedad maxima del export para disparar
DIAS_SIN_REPETIR = 7       # no volver a pedir el mismo producto tan seguido
Z = 1.96                   # 95% de confianza

COLUMNAS_TICKET = ["generado", "prioridad", "ArticuloID", "producto", "almacen",
                   "proveedor", "recepcion", "fecha_recepcion", "motivo",
                   "tasa_historica", "piso_wilson", "recepciones_base"]


class SnapshotVencido(RuntimeError):
    """El export es viejo. Un aviso preventivo con dato viejo no es preventivo."""


def wilson_inferior(exitos, n, z=Z):
    """
    Limite inferior del intervalo de Wilson para una proporcion.

    Es lo que separa "falla mucho" de "fallo las dos veces que vino". Con
    n pequeno el limite se hunde aunque la tasa sea 1.0, que es exactamente el
    comportamiento que se quiere: no se acusa a un proveedor por dos
    recepciones.
    """
    if not n:
        return 0.0
    p = exitos / n
    d = 1 + z * z / n
    centro = p + z * z / (2 * n)
    margen = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centro - margen) / d)


# ------------------------------------------------------------------
# GUARDARRAIL: el dato de entrada antes que el analisis
# ------------------------------------------------------------------
def validar_recepciones(L, col_dif="Diferencia Global"):
    """
    Comprueba que la hoja de logistica sirva para lo que se le va a pedir.

    Devuelve (ok, avisos). No levanta: los avisos se imprimen ANTES del
    resultado, porque una columna vacia produce un perfil de proveedores
    perfecto en el que nadie falla nunca.
    """
    avisos = []
    if L is None or L.empty:
        return False, ["la hoja de logistica no tiene filas"]
    if col_dif not in L.columns:
        return False, [f"no existe la columna «{col_dif}»; "
                       f"hay: {list(L.columns)[:8]}"]
    d = pd.to_numeric(L[col_dif], errors="coerce")
    nulos = int(d.isna().sum())
    if nulos:
        avisos.append(f"{nulos} de {len(L)} recepciones sin diferencia legible; "
                      f"quedan fuera del perfil")
    if d.dropna().abs().max() == 0:
        return False, avisos + ["todas las diferencias son cero: o el proceso es "
                                "perfecto o la columna no se esta llenando"]
    if "Proveedor" not in L.columns:
        return False, avisos + ["falta la columna Proveedor; sin ella no hay a "
                                "quien perfilar"]
    sin_prov = int(L.Proveedor.isna().sum())
    if sin_prov:
        avisos.append(f"{sin_prov} recepciones sin proveedor asignado")
    return True, avisos


def perfil_proveedores(L, col_dif="Diferencia Global", min_recepciones=MIN_RECEPCIONES):
    """
    Historial de cumplimiento por proveedor, ordenado por evidencia y no por tasa.

    'falla' significa que la recepcion no cuadro, sin afirmar en que direccion:
    ver la advertencia del encabezado del modulo.
    """
    cols = ["proveedor", "recepciones", "no_cuadran", "tasa", "piso_wilson",
            "averias", "suficiente"]
    ok, _ = validar_recepciones(L, col_dif)
    if not ok:
        return pd.DataFrame(columns=cols)

    d = L.copy()
    d["_dif"] = pd.to_numeric(d[col_dif], errors="coerce")
    d["_av"] = pd.to_numeric(d.get("Total Averías", 0), errors="coerce").fillna(0)
    d = d[d["_dif"].notna() & d.Proveedor.notna()]
    d["_falla"] = d["_dif"].abs() > TOL_CUADRE

    g = (d.groupby("Proveedor")
         .agg(recepciones=("_falla", "size"), no_cuadran=("_falla", "sum"),
              averias=("_av", "sum"))
         .reset_index().rename(columns={"Proveedor": "proveedor"}))
    g["tasa"] = (g.no_cuadran / g.recepciones).round(4)
    g["piso_wilson"] = [round(wilson_inferior(x, n), 4)
                        for x, n in zip(g.no_cuadran, g.recepciones)]
    g["suficiente"] = g.recepciones >= min_recepciones
    return g[cols].sort_values(["suficiente", "piso_wilson"],
                              ascending=[False, False]).reset_index(drop=True)


def proveedores_disparadores(perfiles, umbral=UMBRAL_WILSON):
    """Los que superan el umbral CON evidencia suficiente. Los demas no entran."""
    if perfiles.empty:
        return perfiles
    return perfiles[perfiles.suficiente & (perfiles.piso_wilson >= umbral)]


# ------------------------------------------------------------------
# El disparo
# ------------------------------------------------------------------
def disparar(recepciones_recientes, perfiles, conteos_previos=None,
             umbral=UMBRAL_WILSON, generado=None,
             dias_snapshot=DIAS_SNAPSHOT, col_fecha="Fecha Registro"):
    """
    Genera los tickets de conteo dirigido para manana.

    GUARDARRAIL - snapshot vencido
        Si la recepcion mas nueva tiene mas de dias_snapshot dias, se levanta
        SnapshotVencido. Un ticket "cuenta esto manana" salido de un export de
        hace tres semanas manda a auditar mercancia que ya se despacho, y
        quema la confianza en el sistema mas rapido que no tener alertas.

    GUARDARRAIL - no repetir trabajo
        Un producto contado en los ultimos DIAS_SIN_REPETIR dias no vuelve a
        pedirse. Sin esto, el mismo proveedor problematico genera el mismo
        ticket cada dia y el equipo deja de leerlos.

    GUARDARRAIL - solo con evidencia
        Solo disparan los proveedores que pasan el piso de Wilson Y tienen
        muestra suficiente. La tasa cruda no dispara nunca por si sola.
    """
    hoy = pd.Timestamp(generado or datetime.now())
    if recepciones_recientes is None or recepciones_recientes.empty:
        return pd.DataFrame(columns=COLUMNAS_TICKET)

    R = recepciones_recientes.copy()
    if col_fecha in R.columns:
        R["_f"] = pd.to_datetime(R[col_fecha], errors="coerce")
        ultima = R["_f"].max()
        if pd.notna(ultima) and (hoy - ultima).days > dias_snapshot:
            raise SnapshotVencido(
                f"la recepcion mas reciente es del {ultima:%d/%m/%Y}, hace "
                f"{(hoy - ultima).days} dias. Un conteo dirigido a partir de "
                f"este dato apuntaria a mercancia que ya se movio. Exporta el "
                f"WMS de nuevo, o sube dias_snapshot si sabes lo que haces.")
    else:
        R["_f"] = pd.NaT

    riesgo = proveedores_disparadores(perfiles, umbral)
    if riesgo.empty:
        return pd.DataFrame(columns=COLUMNAS_TICKET)
    mapa = riesgo.set_index("proveedor").to_dict("index")

    recientes = set()
    if conteos_previos is not None and len(conteos_previos):
        C = conteos_previos.copy()
        C["_f"] = pd.to_datetime(C.get("FechaCreacion"), errors="coerce")
        C = C[C["_f"] >= hoy - pd.Timedelta(days=DIAS_SIN_REPETIR)]
        if "ArticuloID" in C.columns:
            recientes = set(C.ArticuloID.astype(str).str.strip())

    filas = []
    for r in R[R.Proveedor.isin(mapa)].itertuples():
        p = mapa[r.Proveedor]
        art = str(getattr(r, "ArticuloID", "") or "").strip()
        if art and art in recientes:
            continue
        filas.append({
            "generado": hoy.strftime("%Y-%m-%d %H:%M"),
            "prioridad": "Alta" if p["piso_wilson"] >= 0.6 else "Media",
            "ArticuloID": art or None,
            "producto": getattr(r, "Descripcion", None),
            "almacen": getattr(r, "Almacén", None) or getattr(r, "Almacen", None),
            "proveedor": r.Proveedor,
            "recepcion": getattr(r, "Referencia", None),
            "fecha_recepcion": (r._f.strftime("%Y-%m-%d")
                                if pd.notna(r._f) else None),
            "motivo": (f"{p['no_cuadran']} de {p['recepciones']} recepciones de "
                       f"este proveedor no cuadraron"),
            "tasa_historica": p["tasa"],
            "piso_wilson": p["piso_wilson"],
            "recepciones_base": p["recepciones"],
        })
    T = pd.DataFrame(filas, columns=COLUMNAS_TICKET)
    if T.empty:
        return T
    return T.sort_values(["piso_wilson", "proveedor"],
                         ascending=[False, True]).reset_index(drop=True)
