# -*- coding: utf-8 -*-
"""
integridad.py - ¿El saldo del ERP es explicable por sus propios movimientos?

LA PRUEBA
    No se puede comparar Exist (saldo de todos los tiempos) contra 9 meses
    de kardex: falta el punto de partida. Pero el WMS congelo
    Stock_Snapshot en cada conteo, y eso ES el punto de partida.

        Exist_predicho = Stock_Snapshot(conteo T) + suma_firmada(kardex, T..hoy)

    Si el predicho no coincide con el Exist real, el saldo se movio sin un
    movimiento que lo explique. Eso es error de sistema y ningun ajuste
    operativo lo resuelve: hay que arreglar el ERP.

DE PASO RESUELVE OTRA DUDA
    ¿El Stock_Snapshot del almacen 101 incluye al 102, o no? La operacion
    dice que si; el codigo no se ha auditado. Aqui se prueban las dos
    hipotesis y gana la que reconstruya mejor. Es una pregunta empirica.

LA HORQUILLA (y por que existe)
    El kardex no trae hora salvo en venta directa: compras, ajustes y
    transitos quedan en 00:00. Los movimientos del MISMO dia del conteo son
    irresolubles - no se sabe si ocurrieron antes (y ya estan dentro del
    Stock_Snapshot) o despues.

    La primera version tomaba solo lo estrictamente posterior y produjo un
    sesgo negativo sistematico: el peor caso "descuadraba" en -641 unidades
    y resulto ser una COMPRA de exactamente 641 unidades registrada el mismo
    dia del conteo. Es el mismo error que el equipo cometio en el validador
    de sobreventa (bug 8 del handoff: MODIFICADO < FechaEnvio con FechaEnvio
    a las 00:00), y por la misma razon.

    Ahora se calculan las dos cotas y solo se acusa al ERP cuando el
    descuadre sobrevive a AMBAS.

LIMITES
    - Solo aplica a articulos Master. Un dependiente exigiria convertir por
      Factor y el margen de error se comeria la señal.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import kardex_cache, quality


def _anclas(DL):
    """El conteo mas reciente de cada articulo x almacen que sirve de ancla."""
    d = DL[DL.apto_cantidad & DL.Stock_Snapshot.notna()].copy()
    if d.empty:
        return pd.DataFrame()
    d = d.sort_values("FechaCreacion")
    return (d.groupby(["ArticuloID", "AlmacenID"])
             .agg(fecha_ancla=("FechaCreacion", "last"),
                  stock_ancla=("Stock_Snapshot", "last"),
                  fisico_ancla=("Total_Convertido", "last"),
                  conteo=("ConteoID", "last"),
                  costo=("Costo_Snapshot", "last"))
             .reset_index())


def evaluar(DL, existencias, hipotesis_sitio=True):
    """
    hipotesis_sitio=True  -> el conteo del 101 cubre 101+102 (lo que dice la operacion)
    hipotesis_sitio=False -> el conteo del 101 cubre solo el 101
    """
    anclas = _anclas(DL)
    if anclas.empty:
        return pd.DataFrame()

    ex = existencias.copy()
    ex["ArticuloID"] = ex.ArticuloID.astype(str).str.strip()
    ex["AlmacenID"] = pd.to_numeric(ex.AlmacenID, errors="coerce").astype("Int64")
    # Se SUMA por articulo-almacen, no se sobreescribe: al unir DPE y OPT
    # hay dos filas por combinacion, y quedarse con la ultima -la de OPT, en
    # cero- borraba el saldo real de DPE.
    ex = ex.dropna(subset=["AlmacenID"])
    agr = ex.groupby(["ArticuloID", "AlmacenID"], as_index=False)["Exist"].sum()
    saldo = {(a, int(al)): float(v)
             for a, al, v in zip(agr.ArticuloID, agr.AlmacenID, agr.Exist)}

    k = kardex_cache.leer()
    if k.empty:
        return pd.DataFrame()
    k["ArticuloMaster"] = k.ArticuloMaster.astype(str).str.strip()

    filas = []
    for _, a in anclas.iterrows():
        art, alm = str(a.ArticuloID), int(a.AlmacenID)
        sitio = (config.SITIOS.get(str(alm), [alm]) if hipotesis_sitio else [alm])

        real = sum(saldo.get((art, x), 0.0) for x in sitio)
        if not any((art, x) in saldo for x in sitio):
            continue                       # el articulo no esta en el cache/ERP

        fecha = pd.Timestamp(a.fecha_ancla).normalize()
        base = k[(k.ArticuloMaster == art) & (k.AlmacenID.isin(sitio))]
        # El kardex no trae hora salvo en venta directa, asi que los
        # movimientos del MISMO dia del conteo son irresolubles: no se sabe
        # si ocurrieron antes (ya estan en el snapshot) o despues. En vez de
        # elegir, se calculan las dos cotas y solo se acusa al ERP cuando el
        # descuadre sobrevive a AMBAS.
        estricto = base[base.Fecha > fecha]
        amplio = base[base.Fecha >= fecha]
        s_min, s_max = float(estricto.CantidadFirmada.sum()), float(amplio.CantidadFirmada.sum())
        e_a = float(a.stock_ancla) + s_min - real
        e_b = float(a.stock_ancla) + s_max - real
        lo, hi = min(e_a, e_b), max(e_a, e_b)
        # cuadra si el cero cae dentro de la horquilla
        dentro = lo <= 0.01 and hi >= -0.01
        error = 0.0 if dentro else (lo if lo > 0 else hi)
        mov = estricto
        suma = s_min
        predicho = float(a.stock_ancla) + s_min

        filas.append({
            "ArticuloID": art, "AlmacenID": alm, "sitio": "+".join(map(str, sitio)),
            "conteo_ancla": a.conteo, "fecha_ancla": fecha.date(),
            "stock_ancla": round(float(a.stock_ancla), 2),
            "movs_desde": len(mov),
            "suma_kardex": round(suma, 2),
            "exist_predicho": round(predicho, 2),
            "exist_real": round(real, 2),
            "movs_mismo_dia": len(amplio) - len(estricto),
            "error": round(error, 2),
            "error_abs": round(abs(error), 2),
            "horquilla_min": round(lo, 2), "horquilla_max": round(hi, 2),
            "costo": float(a.costo) if pd.notna(a.costo) else np.nan,
        })

    r = pd.DataFrame(filas)
    if r.empty:
        return r
    r["error_valor"] = (r.error * r.costo).round(0)
    r["cuadra"] = r.error_abs <= 0.01
    return r.sort_values("error_abs", ascending=False).reset_index(drop=True)


def comparar_hipotesis(DL, existencias):
    """¿Que reconstruye mejor el 101: contarlo solo, o contarlo con el 102?"""
    filas = []
    for etiqueta, sitio in (("101 incluye al 102", True), ("101 va solo", False)):
        r = evaluar(DL, existencias, hipotesis_sitio=sitio)
        if r.empty:
            continue
        r101 = r[r.AlmacenID == 101]
        filas.append({
            "Hipotesis": etiqueta,
            "Casos 101": len(r101),
            "Cuadran": int(r101.cuadra.sum()),
            "% cuadran": round(r101.cuadra.mean() * 100, 1) if len(r101) else 0,
            "Error absoluto mediano": round(r101.error_abs.median(), 2) if len(r101) else None,
            "Error absoluto total": round(r101.error_abs.sum(), 0) if len(r101) else None,
        })
    return pd.DataFrame(filas)


def resumen(r):
    """Lectura del resultado, con la base declarada."""
    if r.empty:
        return pd.DataFrame([{"Concepto": "(sin casos evaluables)", "N": 0, "%": None}])
    n = len(r)
    cuadran = int(r.cuadra.sum())
    graves = int((r.error_abs > 1).sum())
    return pd.DataFrame([
        {"Concepto": "Pares articulo-almacen evaluados", "N": n, "%": 100.0},
        {"Concepto": "El saldo cuadra con su kardex", "N": cuadran,
         "%": round(cuadran / n * 100, 1)},
        {"Concepto": "Descuadre mayor a 1 unidad", "N": graves,
         "%": round(graves / n * 100, 1)},
        {"Concepto": "Descuadre absoluto total (unidades)",
         "N": round(r.error_abs.sum(), 0), "%": None},
        {"Concepto": "Descuadre absoluto total (RD$)",
         "N": round(r.error_valor.abs().sum(), 0), "%": None},
    ])


def entre_conteos(DL, min_movs=0):
    """
    Prueba interna, sin usar el saldo de hoy.

    Entre dos conteos consecutivos del mismo articulo y almacen:

        Snapshot(T2) - Snapshot(T1)  ==  suma_firmada(kardex, T1..T2)

    Si cuadra, tres cosas quedan probadas a la vez: el WMS captura bien el
    snapshot, el kardex esta completo, y el saldo del ERP se mueve solo por
    sus movimientos.

    Si no cuadra, hay un problema real — pero esta prueba TAMPOCO dice de
    quien es. Lo que si hace, y la prueba contra el saldo de hoy no podia
    hacer, es medirlo sobre cientos de tramos independientes en vez de sobre
    un solo punto final, y ver si el descuadre es sistematico o puntual.
    """
    d = DL[DL.apto_cantidad & DL.Stock_Snapshot.notna()].copy()
    if d.empty:
        return pd.DataFrame()
    d = d.sort_values("FechaCreacion")
    k = kardex_cache.leer()
    if k.empty:
        return pd.DataFrame()
    k["ArticuloMaster"] = k.ArticuloMaster.astype(str).str.strip()

    filas = []
    for (art, alm), g in d.groupby(["ArticuloID", "AlmacenID"]):
        if len(g) < 2:
            continue
        art, alm = str(art), int(alm)
        sitio = config.SITIOS.get(str(alm), [alm])
        mov = k[(k.ArticuloMaster == art) & (k.AlmacenID.isin(sitio))]
        g = g.reset_index(drop=True)
        for i in range(len(g) - 1):
            t1, t2 = g.loc[i], g.loc[i + 1]
            f1 = pd.Timestamp(t1.FechaCreacion).normalize()
            f2 = pd.Timestamp(t2.FechaCreacion).normalize()
            if f2 <= f1:
                continue
            # horquilla por la ambiguedad de hora en ambos extremos
            estricto = mov[(mov.Fecha > f1) & (mov.Fecha < f2)]
            amplio = mov[(mov.Fecha >= f1) & (mov.Fecha <= f2)]
            delta = float(t2.Stock_Snapshot) - float(t1.Stock_Snapshot)
            e_a = delta - float(estricto.CantidadFirmada.sum())
            e_b = delta - float(amplio.CantidadFirmada.sum())
            lo, hi = min(e_a, e_b), max(e_a, e_b)
            dentro = lo <= 0.01 and hi >= -0.01
            filas.append({
                "ArticuloID": art, "AlmacenID": alm,
                "desde": f1.date(), "hasta": f2.date(),
                "dias": int((f2 - f1).days),
                "snapshot_1": round(float(t1.Stock_Snapshot), 2),
                "snapshot_2": round(float(t2.Stock_Snapshot), 2),
                "delta_snapshot": round(delta, 2),
                "movs": len(estricto),
                "suma_kardex": round(float(estricto.CantidadFirmada.sum()), 2),
                "horquilla_min": round(lo, 2), "horquilla_max": round(hi, 2),
                "cuadra": dentro,
                "error": 0.0 if dentro else round(lo if lo > 0 else hi, 2),
            })
    r = pd.DataFrame(filas)
    if r.empty:
        return r
    r["error_abs"] = r.error.abs()
    return r[r.movs >= min_movs].sort_values("error_abs", ascending=False).reset_index(drop=True)
