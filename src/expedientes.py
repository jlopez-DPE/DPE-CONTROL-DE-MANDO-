# -*- coding: utf-8 -*-
"""
expedientes.py - El expediente de investigacion.

Es lo que separa un reporte de un sistema de auditoria: aqui vive lo que
una persona descubrio, y tiene que sobrevivir a todas las corridas
siguientes del motor.

CONTRATO CENTRAL
    El motor escribe SOLO las columnas de CAMPOS_MOTOR.
    Las de CAMPOS_HUMANO no las toca nunca, bajo ninguna circunstancia.
    Si el motor pisara una conclusion escrita a mano, el sistema dejaria
    de ser confiable y nadie volveria a escribir nada en el.

La unidad es PRODUCTO x ALMACEN. No la linea de conteo: se investiga
"este producto en este almacen", y esa clave es estable entre corridas.
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config

# --- Lo que recalcula el motor en cada corrida ---
CAMPOS_MOTOR = [
    "expediente_id", "ArticuloID", "Producto", "Linea", "Almacenes",
    "clasificacion", "riesgo_inventario", "riesgo_medicion",
    "veces_contado", "veces_con_dif", "tasa_falla",
    "n_verificaciones", "tasa_confirmacion", "volatilidad",
    "valor_abs", "valor_neto", "racha", "dias_desde_ultimo",
    "ultima_actualizacion", "alerta_motor",
]

# --- Lo que escribe una persona. El motor NUNCA lo toca. ---
CAMPOS_HUMANO = [
    "estado", "investigador", "fecha_asignacion",
    "hechos_confirmados", "indicios", "hipotesis",
    "causa_probable", "nivel_confianza", "accion_recomendada",
    "accion_tomada", "ajuste_realizado", "numero_ajuste",
    "fecha_resolucion", "observaciones",
]

# --- Derivados del ciclo de vida, calculados pero no editables ---
CAMPOS_CICLO = ["primera_deteccion", "corridas_en_lista", "veces_reabierto",
                "dias_abierto", "seguimiento"]

COLUMNAS = CAMPOS_MOTOR + CAMPOS_CICLO + CAMPOS_HUMANO


def _clave(articulo, almacenes):
    return f"EXP-{articulo}-{almacenes or 'NA'}"


def _vacio():
    return pd.DataFrame(columns=COLUMNAS)


def cargar(ruta=None):
    """Lee el archivo de expedientes. Si no existe, arranca vacio."""
    ruta = Path(ruta or config.EXPEDIENTES_PATH)
    if not ruta.exists():
        return _vacio()
    df = pd.read_excel(ruta)
    for c in COLUMNAS:
        if c not in df.columns:
            df[c] = pd.NA
    return df[COLUMNAS]


def guardar(df, ruta=None):
    """Escribe respaldando la version anterior antes de tocar nada."""
    ruta = Path(ruta or config.EXPEDIENTES_PATH)
    if ruta.exists():
        respaldo = ruta.with_name(f"{ruta.stem}_respaldo{ruta.suffix}")
        shutil.copy2(ruta, respaldo)
    df.to_excel(ruta, index=False)
    return ruta


def _alerta(f):
    """Aviso automatico cuando el ciclo de vida dice algo que hay que mirar."""
    estado = str(f.get("estado") or "")
    if estado == "Cerrada" and f.get("seguimiento") == "VOLVIO A FALLAR":
        return "Se cerro y el producto volvio a fallar: el ajuste no resolvio la causa"
    if estado in ("Detectada",) and (f.get("corridas_en_lista") or 0) >= 3:
        return f"Lleva {int(f['corridas_en_lista'])} corridas detectada sin que nadie la tome"
    if f.get("veces_reabierto") and f["veces_reabierto"] >= 2:
        return f"Reabierta {int(f['veces_reabierto'])} veces: el problema es de proceso"
    if estado in config.ESTADOS_ABIERTOS and (f.get("dias_abierto") or 0) > 30:
        return f"Abierta hace {int(f['dias_abierto'])} dias"
    return ""


def sincronizar(perfil, DL, previos=None, hoy=None):
    """
    Cruza el perfil de la corrida actual con los expedientes existentes.

    - Producto que supera el umbral y no tiene expediente -> se crea en 'Detectada'.
    - Producto que ya tiene expediente -> se actualizan SOLO los campos del motor.
    - Expediente cerrado cuyo producto vuelve a fallar -> se marca para reabrir.
    """
    hoy = pd.Timestamp(hoy or datetime.now().date())
    previos = _vacio() if previos is None else previos.copy()

    apto = perfil[perfil.n_suficiente].copy()
    tope = config.MAX_EXPEDIENTES_POR_RIESGO
    umbral = config.UMBRAL_ABRIR_EXPEDIENTE
    inv = apto[apto.riesgo_inventario.fillna(0) >= umbral].nlargest(tope, "riesgo_inventario")
    med = apto[apto.riesgo_medicion.fillna(0) >= umbral].nlargest(tope, "riesgo_medicion")
    candidatos = pd.concat([inv, med]).drop_duplicates(subset="ArticuloID").copy()

    nuevo = pd.DataFrame({
        "ArticuloID": candidatos.ArticuloID.astype(str),
        "Producto": candidatos.Nombre,
        "Linea": candidatos.get("Linea"),
        "Almacenes": candidatos.almacenes,
        "clasificacion": candidatos.clasificacion,
        "riesgo_inventario": candidatos.riesgo_inventario.round(1),
        "riesgo_medicion": candidatos.riesgo_medicion.round(1),
        "veces_contado": candidatos.veces_contado,
        "veces_con_dif": candidatos.veces_con_dif,
        "tasa_falla": candidatos.tasa_falla.round(3),
        "n_verificaciones": candidatos.n_verificaciones,
        "tasa_confirmacion": candidatos.tasa_confirmacion.round(3),
        "volatilidad": candidatos.volatilidad.round(3),
        "valor_abs": candidatos.valor_abs.round(0),
        "valor_neto": candidatos.valor_neto.round(0),
        "racha": candidatos.racha,
        "dias_desde_ultimo": candidatos.dias_desde_ultimo,
    })
    nuevo["expediente_id"] = [
        _clave(a, al) for a, al in zip(nuevo.ArticuloID, nuevo.Almacenes)]
    nuevo["ultima_actualizacion"] = hoy

    prev_idx = previos.set_index("expediente_id") if len(previos) else None
    filas = []
    for _, r in nuevo.iterrows():
        eid = r["expediente_id"]
        fila = {c: r.get(c) for c in CAMPOS_MOTOR if c in r}
        if prev_idx is not None and eid in prev_idx.index:
            ant = prev_idx.loc[eid]
            if isinstance(ant, pd.DataFrame):      # clave repetida: se toma la primera
                ant = ant.iloc[0]
            for c in CAMPOS_HUMANO:
                fila[c] = ant.get(c)
            fila["primera_deteccion"] = ant.get("primera_deteccion") or hoy
            fila["corridas_en_lista"] = (ant.get("corridas_en_lista") or 0) + 1
            fila["veces_reabierto"] = ant.get("veces_reabierto") or 0
            # Cerrada y vuelve a aparecer -> reabrir
            if str(ant.get("estado")) == "Cerrada":
                fila["estado"] = "Reabierta"
                fila["veces_reabierto"] = (fila["veces_reabierto"] or 0) + 1
        else:
            for c in CAMPOS_HUMANO:
                fila[c] = pd.NA
            fila["estado"] = "Detectada"
            fila["primera_deteccion"] = hoy
            fila["corridas_en_lista"] = 1
            fila["veces_reabierto"] = 0
        filas.append(fila)

    df = pd.DataFrame(filas)

    # Expedientes previos cuyo producto ya no supera el umbral: se conservan
    # si tienen trabajo humano encima; si no, se dejan ir.
    if len(previos):
        fuera = previos[~previos.expediente_id.isin(df.expediente_id)]
        con_trabajo = fuera[fuera.estado.notna() & (fuera.estado != "Detectada")]
        if len(con_trabajo):
            con_trabajo = con_trabajo.copy()
            con_trabajo["alerta_motor"] = "Ya no supera el umbral de riesgo"
            df = pd.concat([df, con_trabajo], ignore_index=True)

    if df.empty:
        return _vacio()

    df["primera_deteccion"] = pd.to_datetime(df["primera_deteccion"], errors="coerce")
    df["dias_abierto"] = np.where(
        df["estado"].isin(config.ESTADOS_ABIERTOS),
        (hoy - df["primera_deteccion"]).dt.days, np.nan)

    df = seguimiento_post_ajuste(df, DL, hoy)
    df["alerta_motor"] = df.apply(_alerta, axis=1)

    for c in COLUMNAS:
        if c not in df.columns:
            df[c] = pd.NA
    orden = ["riesgo_inventario", "riesgo_medicion"]
    return df[COLUMNAS].sort_values(orden, ascending=False).reset_index(drop=True)


def seguimiento_post_ajuste(df, DL, hoy):
    """
    ¿El ajuste resolvio el problema, o solo lo tapo?

    Para cada expediente resuelto con ajuste, mira si el producto volvio a
    dar diferencia DESPUES de la fecha de resolucion. Es la prueba directa
    del principio del proyecto: el ajuste no puede sustituir a la
    investigacion, y aqui se ve cuando lo hizo.
    """
    d = df.copy()
    d["seguimiento"] = ""
    if "fecha_resolucion" not in d.columns:
        return d

    base = DL[DL.apto_cantidad & (DL.Diferencia.abs() > 0.001)]
    for i, f in d.iterrows():
        fr = pd.to_datetime(f.get("fecha_resolucion"), errors="coerce")
        if pd.isna(fr):
            continue
        posteriores = base[(base.ArticuloID.astype(str) == str(f["ArticuloID"]))
                           & (base.FechaCreacion > fr)]
        limite = fr + pd.Timedelta(days=config.VENTANA_SEGUIMIENTO_DIAS)
        if len(posteriores):
            d.at[i, "seguimiento"] = "VOLVIO A FALLAR"
        elif hoy > limite:
            d.at[i, "seguimiento"] = "sin reincidencia"
        else:
            d.at[i, "seguimiento"] = "en ventana de observacion"
    return d


def eficacia_ajustes(H, DL):
    """
    ¿Sirvio el ajuste?

    Mide UNA cosa concreta: tras ajustar un producto en un almacen, ¿el
    SIGUIENTE conteo de ese producto ahi cuadro?

    No sirve preguntar si "volvio a fallar alguna vez": un producto contado
    ochenta veces falla alguna vez por construccion, y la cifra saldria
    inflada. El siguiente conteo es la prueba limpia.

    Y el numero solo significa algo contra la tasa base: si el 71% de todos
    los conteos falla, un 76% despues de ajustar no dice que el ajuste
    empeore las cosas — dice que no cambia nada.
    """
    ajustados = set(H[H.Estado == "Cerrado con Ajuste"].ConteoID)
    if not ajustados:
        return pd.DataFrame(), pd.DataFrame()

    base = DL[DL.apto_cantidad].copy()
    base["falla"] = base.Diferencia.abs() > 0.001
    base["ArticuloID"] = base.ArticuloID.astype(str)
    tasa_base = float(base.falla.mean())

    lineas = base[base.ConteoID.isin(ajustados) & base.falla]
    por_clave = {k: g.sort_values("FechaCreacion")
                 for k, g in base.groupby(["ArticuloID", "AlmacenID"])}

    filas = []
    for _, r in lineas.iterrows():
        g = por_clave.get((r.ArticuloID, r.AlmacenID))
        if g is None:
            continue
        sig = g[g.FechaCreacion > r.FechaCreacion]
        if sig.empty:
            continue                      # todavia no se ha vuelto a contar
        n = sig.iloc[0]
        filas.append({
            "ArticuloID": r.ArticuloID,
            "Producto": r.Descripcion,
            "AlmacenID": r.AlmacenID,
            "fecha_ajuste": r.FechaCreacion,
            "fecha_siguiente_conteo": n.FechaCreacion,
            "dias_hasta_recontar": int((n.FechaCreacion - r.FechaCreacion).days),
            "siguiente_conteo_fallo": bool(n.falla),
            "diferencia_siguiente": round(float(n.Diferencia), 2),
        })
    if not filas:
        return pd.DataFrame(), pd.DataFrame()

    det = pd.DataFrame(filas)
    n_tot = len(det)
    fallo = int(det.siguiente_conteo_fallo.sum())
    pct = fallo / n_tot * 100
    resumen = pd.DataFrame([
        {"Concepto": "Ajustes con un conteo posterior que permita evaluarlos",
         "N": n_tot, "%": 100.0},
        {"Concepto": "El SIGUIENTE conteo volvio a dar diferencia",
         "N": fallo, "%": round(pct, 1)},
        {"Concepto": "El siguiente conteo cuadro",
         "N": n_tot - fallo, "%": round(100 - pct, 1)},
        {"Concepto": "Tasa base: cualquier conteo que falla",
         "N": None, "%": round(tasa_base * 100, 1)},
        {"Concepto": "Diferencia contra la tasa base (puntos)",
         "N": None, "%": round(pct - tasa_base * 100, 1)},
        {"Concepto": "Mediana de dias hasta el siguiente conteo",
         "N": int(det.dias_hasta_recontar.median()), "%": None},
    ])
    return resumen, det.sort_values("fecha_ajuste", ascending=False)


def resumen_cartera(df):
    """Estado de la cartera de investigaciones."""
    if df.empty:
        return pd.DataFrame([{"Estado": "(sin expedientes)", "Expedientes": 0}])
    r = (df.estado.fillna("Detectada").value_counts()
         .rename_axis("Estado").reset_index(name="Expedientes"))
    r["Abiertos"] = r.Estado.isin(config.ESTADOS_ABIERTOS)
    return r


def casos_similares(df, expediente_id, n=5):
    """
    Aprendizaje historico: casos ya cerrados que se parecen a este.

    Similitud por linea de producto, clasificacion y sesgo del riesgo.
    Empieza sin devolver nada y gana valor a medida que se cierran casos.
    """
    if df.empty or expediente_id not in set(df.expediente_id):
        return pd.DataFrame()
    obj = df[df.expediente_id == expediente_id].iloc[0]
    cerrados = df[(df.estado.isin(["Cerrada", "Resuelta"]))
                  & (df.expediente_id != expediente_id)
                  & df.causa_probable.notna()]
    if cerrados.empty:
        return pd.DataFrame()
    sim = cerrados.copy()
    sim["puntos"] = (
        (sim.Linea == obj.Linea).astype(int) * 2
        + (sim.clasificacion == obj.clasificacion).astype(int) * 2
        + (np.sign(sim.valor_neto.fillna(0)) == np.sign(obj.valor_neto or 0)).astype(int)
    )
    sim = sim[sim.puntos > 0].nlargest(n, "puntos")
    return sim[["expediente_id", "Producto", "Linea", "causa_probable",
                "accion_tomada", "nivel_confianza", "puntos"]]
