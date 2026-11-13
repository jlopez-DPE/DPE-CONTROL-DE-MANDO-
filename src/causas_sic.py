# -*- coding: utf-8 -*-
"""
causas_sic.py - Evidencia que solo el kardex puede dar.

causas.py trabaja con lo que sabe el WMS y llega hasta cierto punto: de 273
productos, 142 quedaban en "Diferencia no explicada". Este modulo aporta lo
que faltaba, y ademas una causa nueva que salio de la prueba de integridad.

CAUSAS QUE HABILITA
    Diferencia despues de traslado    secuencia de movimientos
    Traslado sin contraparte          salida sin entrada que la reciba
    Ajuste incorrecto                 ajustes previos que no resolvieron
    Anulacion incorrecta              documento anulado con movimiento vivo
    Snapshot poco fiable              <- NUEVA, ver abajo

LA CAUSA NUEVA
    La prueba de integridad encontro que el Stock_Snapshot del WMS a veces
    cae y vuelve al valor anterior. Cuando eso le pasa a un producto, sus
    diferencias se midieron contra una existencia falsa: la discrepancia
    nunca fue real. Es una causa que no estaba en el catalogo original
    porque nadie sabia que el fenomeno existia.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import kardex_cache, quality

# Ventana hacia atras para preguntar "que paso justo antes de la diferencia"
DIAS_ANTES = 3

CLASES_AJUSTE = set(config_ajustes := (8, 17, 23, 9, 18))
CLASES_TRASLADO = {5, 10, 13, 27, 28, 29, 30}


def _fallas(DL, articulo):
    d = DL[(DL.ArticuloID.astype(str) == str(articulo)) & DL.apto_cantidad].copy()
    if d.empty:
        return d
    d["falla"] = ~quality.es_exacta(d)
    return d[d.falla]


def evidencia_kardex(articulo, DL, k=None, inestables=None):
    """Reune la evidencia que aporta el kardex. No concluye nada."""
    art = str(articulo)
    ev, sn = [], {}

    def add(tipo, texto, dato=None):
        ev.append({"tipo": tipo, "texto": texto, "dato": dato})

    if k is None:
        k = kardex_cache.leer([art])
    k = k[k.ArticuloMaster.astype(str) == art] if len(k) else k
    if k.empty:
        return {"evidencia": [], "senales": {"sin_kardex": True}}

    # --- 1. Snapshot poco fiable ---
    if inestables is not None and art in inestables:
        n_rev = int(inestables[art])
        add("HECHO", f"El Stock_Snapshot de este producto cae y vuelve al valor "
                     f"anterior en {n_rev} ocasiones: sus diferencias se midieron "
                     f"contra una existencia que el sistema no tenia", n_rev)
        sn["snapshot_inestable"] = n_rev

    # --- 2. Que paso justo antes de cada diferencia ---
    f = _fallas(DL, art)
    if len(f):
        previos = []
        for _, r in f.iterrows():
            fin = pd.Timestamp(r.FechaCreacion).normalize()
            ini = fin - pd.Timedelta(days=DIAS_ANTES)
            v = k[(k.Fecha >= ini) & (k.Fecha <= fin)
                  & (k.AlmacenID == r.AlmacenID)]
            if len(v):
                previos.append(v.ClaseMovimientoID.tolist())
        planos = [c for p in previos for c in p]
        if planos:
            s = pd.Series(planos)
            trasl = s.isin(CLASES_TRASLADO).mean()
            ajus = s.isin(CLASES_AJUSTE).mean()
            con_trasl = sum(1 for p in previos if any(c in CLASES_TRASLADO for c in p))
            if con_trasl >= 3 and con_trasl / max(len(f), 1) >= 0.4:
                add("INDICIO", f"En {con_trasl} de sus {len(f)} diferencias hubo un "
                              f"traslado en los {DIAS_ANTES} dias previos", con_trasl)
                sn["dif_tras_traslado"] = con_trasl / max(len(f), 1)
            if ajus > 0.1:
                sn["ajustes_previos"] = float(ajus)

    # --- 3. Ajustes sobre el producto ---
    aj = k[k.ClaseMovimientoID.isin(CLASES_AJUSTE)]
    if len(aj):
        add("HECHO", f"Tiene {len(aj)} ajustes de inventario en el periodo, "
                     f"por {aj.CantidadFirmada.sum():+,.0f} unidades netas", len(aj))
        sn["n_ajustes"] = len(aj)
        sn["neto_ajustes"] = float(aj.CantidadFirmada.sum())

    # --- 4. Traslados: ¿cuadran salida y entrada? ---
    tr = k[k.ClaseMovimientoID.isin(CLASES_TRASLADO)]
    if len(tr):
        neto = float(tr.CantidadFirmada.sum())
        sal = float(tr[tr.Accion != "Entrada"].CantidadFirmada.sum())
        if abs(neto) > 1 and abs(sal) > 0:
            add("INDICIO", f"Sus traslados no cuadran: {len(tr)} movimientos con "
                           f"un neto de {neto:+,.0f} unidades", neto)
            sn["traslado_descuadrado"] = neto
        else:
            add("HECHO", f"Sus {len(tr)} traslados cuadran entre salida y entrada", 0)
        sn["n_traslados"] = len(tr)

    # --- 5. Documentos anulados con movimiento vivo ---
    anul = k[k.EstadoDoc.isin(("Anulada", "Cancelada"))] if "EstadoDoc" in k else k.head(0)
    if len(anul):
        add("HECHO", f"{len(anul)} de sus movimientos pertenecen a documentos "
                     f"anulados o cancelados", len(anul))
        sn["movs_anulados"] = len(anul)

    # --- 6. Volumen: contexto, no causa ---
    sn["n_movimientos"] = len(k)
    sn["clase_dominante"] = (k.TipoMovimiento.value_counts().index[0]
                             if len(k) else None)
    return {"evidencia": ev, "senales": sn}


def hipotesis_kardex(sn):
    """De las senales del kardex a causas candidatas."""
    hip = []

    def prop(causa, confianza, razon, contra=""):
        hip.append({"causa": causa, "confianza": confianza,
                    "razonamiento": razon, "contra": contra})

    if sn.get("sin_kardex"):
        return hip

    if sn.get("snapshot_inestable"):
        n = sn["snapshot_inestable"]
        prop("Snapshot poco fiable", "Alto" if n >= 2 else "Medio",
             f"El Stock_Snapshot cae y vuelve al valor anterior en {n} ocasiones. "
             f"Las diferencias de este producto se midieron contra una existencia "
             f"que el sistema no tenia: no son discrepancias de inventario.",
             "Hay que revisar como el WMS captura el snapshot antes de "
             "investigar nada de este producto.")

    if sn.get("dif_tras_traslado", 0) >= 0.4:
        prop("Error de traslado", "Medio",
             f"En el {sn['dif_tras_traslado']*100:.0f}% de sus diferencias hubo un "
             f"traslado en los dias previos.",
             "Coincidencia temporal, no causalidad: los productos que mas se "
             "trasladan tambien son los que mas se cuentan.")

    if sn.get("traslado_descuadrado"):
        prop("Error de traslado", "Medio",
             f"Sus traslados tienen un neto de "
             f"{sn['traslado_descuadrado']:+,.0f} unidades: sale mas de lo que "
             f"entra, o al reves.",
             "Puede ser legitimo si el periodo corta un traslado a medias.")

    if sn.get("movs_anulados"):
        prop("Anulacion incorrecta", "Medio",
             f"{sn['movs_anulados']} de sus movimientos pertenecen a documentos "
             f"anulados. Si el saldo aun los refleja, el ERP quedo inconsistente.")

    n_aj = sn.get("n_ajustes", 0)
    if n_aj >= 3:
        prop("Ajuste incorrecto", "Medio" if n_aj >= 5 else "Bajo",
             f"Acumula {n_aj} ajustes por {sn.get('neto_ajustes',0):+,.0f} unidades. "
             f"Ajustar repetidamente el mismo producto indica que la causa nunca "
             f"se resolvio.")
    return hip


def productos_inestables(res_entre_conteos, umbral=0.35):
    """
    Productos cuyo snapshot se cae y vuelve. Sale de integridad.entre_conteos().

    Devuelve {ArticuloID: numero de reversiones}.
    """
    if res_entre_conteos is None or res_entre_conteos.empty:
        return {}
    r = res_entre_conteos.sort_values(["ArticuloID", "AlmacenID", "desde"]).copy()
    r["sig"] = r.groupby(["ArticuloID", "AlmacenID"]).error.shift(-1)
    m = r[(~r.cuadra) & r.sig.notna() & (r.sig != 0)].copy()
    if m.empty:
        return {}
    m["rev"] = ((np.sign(m.error) != np.sign(m.sig))
                & ((m.error + m.sig).abs() < m.error.abs() * umbral))
    c = m[m.rev].groupby("ArticuloID").size()
    return {str(k): int(v) for k, v in c.items()}


ORDEN_CONF = {"Alto": 0, "Medio": 1, "Bajo": 2, "-": 3, "—": 3}


def combinar(hip_wms, hip_kardex):
    """
    Une las hipotesis de los dos motores, deduplicando por causa.

    Dos senales distintas pueden apuntar a la misma causa -por ejemplo, un
    traslado previo a la diferencia y un traslado descuadrado-. Se queda la
    de mayor confianza y se acumulan los razonamientos: son evidencias
    independientes de lo mismo, y verlas juntas es justo lo que permite
    juzgar si la causa se sostiene.
    """
    todas = list(hip_kardex) + [h for h in hip_wms
                                if h["causa"] != "Diferencia no explicada"]
    por_causa = {}
    for h in todas:
        c = h["causa"]
        if c not in por_causa:
            por_causa[c] = dict(h)
            por_causa[c]["razones"] = [h["razonamiento"]]
            por_causa[c]["contras"] = [h["contra"]] if h.get("contra") else []
        else:
            p = por_causa[c]
            if ORDEN_CONF.get(h["confianza"], 3) < ORDEN_CONF.get(p["confianza"], 3):
                p["confianza"] = h["confianza"]
            p["razones"].append(h["razonamiento"])
            if h.get("contra"):
                p["contras"].append(h["contra"])

    r = list(por_causa.values())
    for h in r:
        h["razonamiento"] = " ".join(dict.fromkeys(h["razones"]))
        h["contra"] = " ".join(dict.fromkeys(h["contras"]))
        h["apoyos"] = len(h["razones"])
    if not r:
        r = [{"causa": "Diferencia no explicada", "confianza": "-", "apoyos": 0,
              "razonamiento": "Ni el WMS ni el kardex sostienen una causa. "
                              "No se puede determinar con la informacion actual.",
              "contra": ""}]
    r.sort(key=lambda h: (ORDEN_CONF.get(h["confianza"], 3), -h["apoyos"]))
    return r


def expediente(articulo, DL, perfil_fila, k=None, inestables=None):
    """Expediente completo de un producto: evidencia de los dos motores."""
    from src import causas
    pw = causas.evidencia(articulo, DL, perfil_fila)
    ek = evidencia_kardex(articulo, DL, k, inestables)
    hip = combinar(causas.evaluar(pw, perfil_fila), hipotesis_kardex(ek["senales"]))
    return {
        "ArticuloID": str(articulo),
        "Producto": pw.get("Producto", ""),
        "evidencia": pw.get("evidencia", []) + ek.get("evidencia", []),
        "senales": {**pw.get("senales", {}), **ek.get("senales", {})},
        "hipotesis": hip,
    }


def imprimir(exp):
    """El expediente en texto, listo para leer."""
    from src import causas
    h = exp["hipotesis"]
    out = ["=" * 72, f"  {exp['Producto']}", f"  {exp['ArticuloID']}", "=" * 72,
           "", "HECHOS COMPROBADOS"]
    out += [f"  · {e['texto']}" for e in exp["evidencia"] if e["tipo"] == "HECHO"]
    ind = [e for e in exp["evidencia"] if e["tipo"] == "INDICIO"]
    if ind:
        out += ["", "INDICIOS"] + [f"  · {e['texto']}" for e in ind]
    out += ["", "HIPOTESIS (ordenadas por respaldo)"]
    for x in h:
        out.append(f"  [{x['confianza']:^6}] {x['causa']}"
                   f"{'  (' + str(x['apoyos']) + ' evidencias)' if x.get('apoyos',0)>1 else ''}")
        out.append(f"           {x['razonamiento']}")
        if x.get("contra"):
            out.append(f"           EN CONTRA: {x['contra']}")
    out += ["", f"ACCION RECOMENDADA: "
                f"{causas.ACCION_POR_CAUSA.get(h[0]['causa'], 'F - Diferencia no explicada')}"]
    return "\n".join(out)
