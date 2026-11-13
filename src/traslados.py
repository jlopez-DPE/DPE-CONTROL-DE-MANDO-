# -*- coding: utf-8 -*-
"""
traslados.py - Conciliacion de traslados entre almacenes.

UN TRASLADO SON DOS ASIENTOS
    Una salida en el almacen de origen y una entrada en el de destino, por
    el mismo articulo y la misma cantidad. Si falta uno de los dos, el
    sistema queda con mercancia que no existe -o sin mercancia que si
    existe- y ningun conteo puede explicarlo.

POR QUE NO SE EMPAREJA POR DocumentoID
    Porque no es unico. Verificado contra el ERP: **13,483 DocumentoID
    estan repetidos** en TinvMovimientos, incluso entre tipos de documento
    y anos distintos (un mismo numero es una recepcion de 2023 y un
    traslado de 2026). Emparejar por documento lleva a conclusiones falsas:
    la primera version de este analisis senalo un traslado que si tenia
    contraparte, y paso por alto el que no la tenia.

    La clave correcta es ARTICULO + CANTIDAD + FECHA CERCANA.

PERO ESA CLAVE SOLA CUENTA DOS VECES
    Exigir articulo Y cantidad exactos deja fuera tres cosas que pasan
    seguido, y en las tres el traslado SI tiene contraparte:

      · el que recibe parte la cantidad en dos movimientos (500 -> 450 + 50)
      · el que recibe usa otra referencia (salen 300 del #5, entran 175 del
        #5 y 125 del #4)
      · dos referencias se cruzan (salen 114 de C-60C y 5 de S-60C, entran
        114 de S-60C y 5 de C-60C)

    Sin reconocerlas, los dos lados salen reportados como huerfanos y sus
    dos valores se suman. En el barrido de agosto de 2026 eso inflaba el
    total en RD$ 1.7 millones sobre RD$ 4.3: cuatro de las seis filas de
    mayor valor eran dos parejas.

    Por eso hay una tercera pasada, _cruzar(), que trabaja a nivel de
    movimiento y no de asiento. Lo que encuentra no vuelve a "cuadrado":
    va aparte, con el residuo por articulo, porque un traslado recibido con
    la referencia equivocada tampoco esta bien -solo esta mal de otra
    manera, y se arregla de otra manera-.

LOS PARES DE TIPOS
    Dentro de DPE      SALIENTE            <-> ENTRANTE
    DPE hacia OPT      A OPT (-)           <-> DESDE DPE (+)
    OPT hacia DPE      A DPE (-)           <-> DESDE OPT (+)
    Contenedor         SALIDA CONTENEDORES <-> ENTRADA CONTENEDORES, o DESDE OPT

    La ultima fila no es simetrica y por eso costo verla: un contenedor sale
    de Optimar por la clase 21 y puede recibirse por la 12 o por la 28, segun
    quien lo reciba. Emparejar por clase habria fallado igual; se empareja por
    articulo, cantidad y fecha, y la clase solo decide que entra al analisis.

EL TRASLADO A OPT NO MUEVE MERCANCIA
    El 101 y el 102 son el mismo edificio. Los traslados a OPT se hacen para
    poder facturar por esa via; la mercancia sale fisicamente de DPE 101 y no
    se mueve del sitio. Un descuadre entre esos dos almacenes es un problema
    de registro, nunca de existencia fisica, y no manda a buscar nada.
"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import sic

# Las clases que mueven mercancia de un almacen a otro.
#
# El 12 y el 21 -ENTRADA y SALIDA CONTENEDORES OPTIMAR- entraron tarde. Son
# el contenedor importado: Optimar compra, el contenedor sale de Optimar y se
# recibe del lado de DPE. Faltando el 21, la salida de 1,815 fardos de Sup.
# Ines del 02/03/2026 era invisible y su entrada al 202 quedaba reportada como
# huerfana por RD$ 1,916,837 -el mayor hallazgo del informe, y no existia-.
#
# Las dos puntas de ese flujo no usan la misma clase: sale por 21 y entra por
# 28. Por eso no basta con emparejar clases opuestas; hay que tener las nueve
# y dejar que la conciliacion decida por articulo, cantidad y fecha.
CLASES = (5, 10, 12, 13, 21, 27, 28, 29, 30)
TOLERANCIA_DIAS = 7          # margen normal para emparejar salida con entrada
VENTANA_DEMORA = 120         # mas alla de TOLERANCIA_DIAS: traslado demorado, no huerfano
ALMACENES = (101, 102, 202, 203)

TOL_CRUCE = 0.01             # las cantidades de un mismo traslado coinciden exacto
EXPLICA_MINIMO = 0.5         # ver _cruzar: cuanto tienen que parecerse los dos lados

COLUMNAS_CRUCE = ["traslado", "lectura", "Empresa", "movimientos", "Fecha",
                  "almacenes", "ArticuloID", "Nombre", "sale", "entra",
                  "residuo", "CostoUltimo", "valor_residuo"]


def _bloque(base, empresa, desde, hasta):
    filtro = ""
    if desde:
        filtro += f" AND d.MODIFICADO >= CONVERT(datetime,'{pd.Timestamp(desde):%Y-%m-%d}',120)"
    if hasta:
        filtro += f" AND d.MODIFICADO < CONVERT(datetime,'{pd.Timestamp(hasta):%Y-%m-%d}',120)"
    return f"""
    SELECT '{empresa}' AS Empresa, d.RowID, d.ArticuloID, a.Nombre,
           d.AlmacenID, m.MovimientoID, m.DocumentoID, m.Descripcion,
           cm.Nombre AS Tipo, cm.Accion,
           CONVERT(date, d.MODIFICADO) AS Fecha,
           d.Cantidad, d.CostoUltimo
    FROM {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
    JOIN {base}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
    JOIN {base}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
    LEFT JOIN {base}.dbo.TinvArticulos a WITH (NOLOCK) ON a.ArticuloID = d.ArticuloID
    WHERE d.ClaseMovimientoID IN {CLASES}
      AND d.AlmacenID IN {ALMACENES}
      {filtro}"""


def traer(desde=None, hasta=None):
    """Todas las lineas de traslado de las dos bases."""
    sql = (_bloque(sic.DPE, "DPE", desde, hasta) + " UNION ALL "
           + _bloque(sic.OPT, "OPT", desde, hasta))
    t = sic.consultar(sql)
    if t.empty:
        return t
    t["Fecha"] = pd.to_datetime(t.Fecha)
    t["ArticuloID"] = t.ArticuloID.astype(str).str.strip()
    t["Cantidad"] = pd.to_numeric(t.Cantidad, errors="coerce")
    t["clave"] = t.Empresa + ":" + t.RowID.astype(str)
    return t


def _agregar(t):
    """
    Un traslado se compara por MOVIMIENTO y ARTICULO, no linea a linea.

    El mismo traslado puede venir partido en lineas distintas a cada lado
    -60+59 de un lado, 119 del otro-. Comparando lineas sueltas eso figura
    como dos huerfanos cuando en realidad cuadra.
    """
    g = (t.groupby(["Empresa", "MovimientoID", "DocumentoID", "Tipo", "Accion",
                    "Fecha", "AlmacenID", "ArticuloID"], as_index=False)
         .agg(Cantidad=("Cantidad", "sum"),
              CostoUltimo=("CostoUltimo", "max"),
              lineas=("RowID", "size"),
              Nombre=("Nombre", "first")))
    g["q"] = g.Cantidad.abs().round(3)
    return g


def _cruzar(sal, ent, tolerancia_dias=TOLERANCIA_DIAS):
    """
    Tercera pasada: empareja MOVIMIENTOS, no asientos.

    Las dos primeras exigen el mismo articulo y la misma cantidad. Cuando el
    que recibe parte la cantidad, se equivoca de referencia o cruza dos, esa
    exigencia falla y los dos lados salen como huerfanos, cada uno con su
    valor entero. Aqui se reconoce la pareja y solo se reporta lo que de
    verdad no cuadra: el residuo por articulo.

    COMO SE DECIDE QUE DOS MOVIMIENTOS SON EL MISMO TRASLADO

        Sentido opuesto, almacenes distintos, fecha dentro de la tolerancia y
        AL MENOS UN ARTICULO EN COMUN. Lo ultimo es lo que sostiene todo: sin
        eso, dos movimientos cualesquiera del mismo dia entre los mismos dos
        almacenes se emparejarian y el residuo diria cualquier cosa.

        Nunca por DocumentoID, que no es unico.

    CUANDO NO SE ABSORBE

        Los dos lados de un traslado mueven mas o menos lo mismo. Si el neto
        que queda pasa de la mitad del lado mayor, los dos movimientos no son
        el mismo traslado y siguen siendo huerfanos. Absorber una pareja mala
        es peor que no emparejar: esconde un huerfano real detras de una
        etiqueta de "recibido parcial" y nadie lo vuelve a mirar.

        Lo que mide el corte es el NETO, no la suma de los residuos. En un
        cruce de referencias los residuos son del tamano de todo el
        movimiento -sale 114 de una y entra 114 de la otra- y aun asi no
        falta una sola unidad. Medir por residuo bruto descarta justo el
        caso que mejor se explica; la primera version de esta funcion lo
        hacia y dejaba fuera el cruce de wipes del 02/03.

    LAS CUATRO LECTURAS

        recibido en partidas    los residuos son cero. La cantidad se
                                partio en varios movimientos y nada falta.
        recibido con otra       los residuos se compensan entre articulos:
        referencia              lo que falta en uno sobra en otro.
        recibido con otra       se compensan, pero queda un neto. Hay dos
        referencia, con         cosas distintas y se atienden por separado.
        diferencia
        recibido parcial        no se compensa: entro menos de lo que salio,
                                o al reves. El residuo es la diferencia real.
    """
    vacio = pd.DataFrame(columns=COLUMNAS_CRUCE)
    if sal.empty or ent.empty:
        return vacio, set(), set()

    s = sal.assign(mov=sal.Empresa + ":" + sal.MovimientoID.astype(str))
    e = ent.assign(mov=ent.Empresa + ":" + ent.MovimientoID.astype(str))

    info = {}
    for lado, df in (("sale", s), ("entra", e)):
        for m, g in df.groupby("mov"):
            info[m] = {"arts": set(g.ArticuloID), "fecha": g.Fecha.min(),
                       "almacen": int(g.AlmacenID.iloc[0]),
                       "entrada": lado == "entra"}

    padre = {m: m for m in info}

    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    for a, b in itertools.combinations(sorted(info), 2):
        A, B = info[a], info[b]
        if (A["entrada"] == B["entrada"]
                or A["almacen"] == B["almacen"]
                or abs((A["fecha"] - B["fecha"]).days) > tolerancia_dias
                or not (A["arts"] & B["arts"])):
            continue
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            padre[ra] = rb

    grupos = {}
    for m in info:
        grupos.setdefault(raiz(m), []).append(m)

    filas, abs_sal, abs_ent, n = [], set(), set(), 0
    for movs in sorted(grupos.values(), key=lambda v: min(v)):
        if len(movs) < 2:
            continue
        gs, ge = s[s.mov.isin(movs)], e[e.mov.isin(movs)]
        if gs.empty or ge.empty:
            continue

        qs, qe = gs.groupby("ArticuloID").q.sum(), ge.groupby("ArticuloID").q.sum()
        arts = sorted(set(qs.index) | set(qe.index))
        res = pd.Series({a: float(qe.get(a, 0.0) - qs.get(a, 0.0)) for a in arts})
        neto = float(res.sum())
        mayor = max(float(qs.sum()), float(qe.sum()))
        if mayor <= 0 or abs(neto) > mayor * (1 - EXPLICA_MINIMO):
            continue

        compensa = bool((res > TOL_CRUCE).any() and (res < -TOL_CRUCE).any())
        if float(res.abs().max()) <= TOL_CRUCE:
            lectura = "recibido en partidas"
        elif abs(neto) <= TOL_CRUCE and compensa:
            lectura = "recibido con otra referencia"
        elif compensa:
            lectura = "recibido con otra referencia, con diferencia"
        else:
            lectura = "recibido parcial"

        n += 1
        cat = pd.concat([gs, ge]).drop_duplicates("ArticuloID").set_index("ArticuloID")
        ruta = ("/".join(sorted({str(int(x)) for x in gs.AlmacenID})) + " -> "
                + "/".join(sorted({str(int(x)) for x in ge.AlmacenID})))
        etiquetas = " · ".join(sorted(m.split(":", 1)[1] for m in movs))
        fecha = min(info[m]["fecha"] for m in movs).date()
        for a in arts:
            costo = float(cat.CostoUltimo.get(a, 0) or 0)
            filas.append({
                "traslado": f"T{n:02d}", "lectura": lectura,
                "Empresa": cat.Empresa.get(a, ""), "movimientos": etiquetas,
                "Fecha": fecha, "almacenes": ruta, "ArticuloID": a,
                "Nombre": cat.Nombre.get(a, ""),
                "sale": round(float(qs.get(a, 0.0)), 3),
                "entra": round(float(qe.get(a, 0.0)), 3),
                "residuo": round(float(res[a]), 3), "CostoUltimo": costo,
                "valor_residuo": round(abs(float(res[a])) * costo, 0)})
        abs_sal.update(gs.index)
        abs_ent.update(ge.index)

    if not filas:
        return vacio, set(), set()
    c = pd.DataFrame(filas, columns=COLUMNAS_CRUCE)
    return c, abs_sal, abs_ent


def conciliar(t, tolerancia_dias=TOLERANCIA_DIAS):
    """
    Empareja cada salida con su entrada por articulo + cantidad + fecha.

    Dos decisiones que evitan falsos positivos, ambas aprendidas fallando:

    1. Se agrega por movimiento y articulo antes de comparar. El mismo
       traslado puede venir partido en lineas distintas a cada lado.

    2. Se empareja por ventanas crecientes: primero la misma fecha, luego
       un dia, luego dos... Asi una coincidencia lejana no roba la pareja de
       una cercana. La primera version era codiciosa y senalo un traslado
       que si tenia contraparte mientras pasaba por alto el que no la tenia.

    Devuelve (pares, huerfanas, demorados, cruces). Las cuatro salidas son
    excluyentes: un asiento aparece en una sola. Lo que llega a huerfanas ya
    paso por las tres pruebas y no tiene contraparte por ningun camino.
    """
    if t.empty:
        return (pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
                pd.DataFrame(columns=COLUMNAS_CRUCE))

    g = _agregar(t)
    sal = g[g.Accion != "Entrada"].copy()
    ent = g[g.Accion == "Entrada"].copy()

    usadas_ent, usadas_sal, pares = set(), set(), []
    for margen in range(0, tolerancia_dias + 1):
        for idx, s in sal.iterrows():
            if idx in usadas_sal:
                continue
            cand = ent[(~ent.index.isin(usadas_ent))
                       & (ent.ArticuloID == s.ArticuloID)
                       & (ent.q == s.q)
                       & ((ent.Fecha - s.Fecha).dt.days.abs() <= margen)]
            if cand.empty:
                continue
            e = cand.iloc[(cand.Fecha - s.Fecha).abs().argsort()[:1]].iloc[0]
            usadas_ent.add(e.name)
            usadas_sal.add(idx)
            pares.append({"ArticuloID": s.ArticuloID, "Cantidad": s.q,
                          "salida_mov": s.MovimientoID, "entrada_mov": e.MovimientoID,
                          "fecha_salida": s.Fecha.date(), "fecha_entrada": e.Fecha.date(),
                          "dias": int(abs((e.Fecha - s.Fecha).days))})

    # Segunda pasada, con ventana ancha: lo que empareja aqui NO es huerfano,
    # es un traslado que tardo semanas en recibirse. Mientras tanto la
    # mercancia no esta en los libros de ningun almacen, asi que cualquier
    # conteo en esa ventana da faltante en el origen. Es un hallazgo
    # distinto y merece nombre propio.
    demorados = []
    for idx, s_ in sal.iterrows():
        if idx in usadas_sal:
            continue
        cand = ent[(~ent.index.isin(usadas_ent))
                   & (ent.ArticuloID == s_.ArticuloID) & (ent.q == s_.q)
                   & ((ent.Fecha - s_.Fecha).dt.days.abs() <= VENTANA_DEMORA)]
        if cand.empty:
            continue
        e = cand.iloc[(cand.Fecha - s_.Fecha).abs().argsort()[:1]].iloc[0]
        usadas_ent.add(e.name); usadas_sal.add(idx)
        demorados.append({"ArticuloID": s_.ArticuloID, "Nombre": s_.Nombre,
                          "Cantidad": s_.q, "salida_mov": s_.MovimientoID,
                          "entrada_mov": e.MovimientoID,
                          "almacen_origen": s_.AlmacenID, "almacen_destino": e.AlmacenID,
                          "fecha_salida": s_.Fecha.date(), "fecha_entrada": e.Fecha.date(),
                          "dias_en_transito": int(abs((e.Fecha - s_.Fecha).days)),
                          "valor": round(s_.q * (s_.CostoUltimo or 0), 0)})

    # Tercera pasada, a nivel de movimiento. Va aqui y no despues porque lo
    # que reconoce no puede llegar a huerfanas: son traslados con contraparte,
    # y contarlos como huerfanos suma dos veces el mismo traslado.
    cruces, cruz_sal, cruz_ent = _cruzar(sal[~sal.index.isin(usadas_sal)],
                                         ent[~ent.index.isin(usadas_ent)],
                                         tolerancia_dias)
    usadas_sal |= cruz_sal
    usadas_ent |= cruz_ent

    huerfanas = pd.concat([
        sal[~sal.index.isin(usadas_sal)].assign(falta="ENTRADA que la reciba"),
        ent[~ent.index.isin(usadas_ent)].assign(falta="SALIDA que la origine"),
    ], ignore_index=True)
    if not huerfanas.empty:
        huerfanas["Valor"] = (huerfanas.Cantidad.abs()
                              * huerfanas.CostoUltimo).round(0)
        huerfanas = huerfanas.sort_values("Valor", ascending=False)
    return pd.DataFrame(pares), huerfanas, pd.DataFrame(demorados), cruces


def resumen(t, pares, huerfanas, cruces=None):
    """Lectura del barrido."""
    g = _agregar(t)
    n = len(g)
    cruces = cruces if cruces is not None else pd.DataFrame(columns=COLUMNAS_CRUCE)
    n_cruces = int(cruces.traslado.nunique()) if len(cruces) else 0
    return pd.DataFrame([
        {"Concepto": "Lineas de traslado en el periodo", "N": len(t), "%": None},
        {"Concepto": "Asientos (movimiento x articulo)", "N": n, "%": 100.0},
        {"Concepto": "Emparejados salida<->entrada", "N": len(pares) * 2,
         "%": round(len(pares) * 2 / n * 100, 1)},
        {"Concepto": "Con contraparte, pero mal recibidos", "N": n_cruces,
         "%": None},
        {"Concepto": "  valor del residuo (RD$)",
         "N": round(cruces.valor_residuo.sum(), 0) if len(cruces) else 0,
         "%": None},
        {"Concepto": "HUERFANOS", "N": len(huerfanas),
         "%": round(len(huerfanas) / n * 100, 1)},
        {"Concepto": "  entradas sin salida que las origine",
         "N": int((huerfanas.falta == "SALIDA que la origine").sum()) if len(huerfanas) else 0,
         "%": None},
        {"Concepto": "  salidas sin entrada que las reciba",
         "N": int((huerfanas.falta == "ENTRADA que la reciba").sum()) if len(huerfanas) else 0,
         "%": None},
        {"Concepto": "Valor de las huerfanas (RD$)",
         "N": round(huerfanas.Valor.sum(), 0) if len(huerfanas) else 0, "%": None},
    ])


def por_movimiento(huerfanas):
    """Agrupa las huerfanas por movimiento: un asiento suelto, no N lineas."""
    if huerfanas.empty:
        return pd.DataFrame()
    g = (huerfanas.groupby(["Empresa", "MovimientoID", "DocumentoID", "Tipo",
                            "Fecha", "AlmacenID", "falta"], as_index=False)
         .agg(articulos=("ArticuloID", "nunique"),
              unidades=("Cantidad", lambda s: round(s.abs().sum(), 2)),
              valor=("Valor", "sum")))
    return g.sort_values("valor", ascending=False).reset_index(drop=True)


DIAS_CONTRAPARTIDA = 3      # margen para reconocer un documento como la contraparte
TOL_CONTRAPARTIDA = 0.01    # las cantidades de un mismo traslado coinciden exacto


def contrapartida_abierta(huerfanas, dias=DIAS_CONTRAPARTIDA):
    """
    Busca, para cada huerfana, un documento que exista y no haya contabilizado.

    POR QUE ESTA PRUEBA EXISTE

        conciliar() empareja movimientos con movimientos. Un documento que
        quedo en estado Abierta no genera movimientos, asi que su lado del
        traslado es invisible aqui y el otro lado sale reportado como
        huerfano. Es exactamente lo que paso en julio de 2026: la entrada de
        615 cajas al almacen 101 se reporto sin salida que la origine, y la
        salida existia -la transaccion 10102887, misma fecha, mismas 615
        cajas, mismo costo- pero nunca contabilizo.

        La diferencia entre las dos lecturas no es de matiz. "No existe
        contrapartida" manda a buscar mercancia; "la contrapartida existe y
        no se contabilizo" manda a cerrar un documento. Sin esta prueba, el
        sistema publica la primera.

    Empareja por cantidad y fecha cercana, nunca por numero de documento.
    Devuelve una fila por huerfana con su candidato, si lo hay.

    Solo son candidatas las transacciones con CERO renglones. Una que no esta
    Completa pero si genero movimientos ya contabilizo algo, y decir de ella
    que "existe y no contabilizo" seria cambiar una afirmacion falsa por otra.
    """
    if huerfanas is None or huerfanas.empty:
        return pd.DataFrame()
    g = por_movimiento(huerfanas)
    if g.empty:
        return pd.DataFrame()
    desde = pd.Timestamp(g.Fecha.min()) - pd.Timedelta(days=dias)
    hasta = pd.Timestamp(g.Fecha.max()) + pd.Timedelta(days=dias)
    abiertas = sic.transacciones_sin_contabilizar(desde=desde, hasta=hasta)
    if not abiertas.empty and "renglones" in abiertas:
        abiertas = abiertas[abiertas.renglones == 0]
    filas = []
    for r in g.itertuples():
        f = pd.Timestamp(r.Fecha)
        cand = abiertas[
            (abiertas.Cantidades.sub(r.unidades).abs() < TOL_CONTRAPARTIDA)
            & (pd.to_datetime(abiertas.Fecha).sub(f).abs()
               <= pd.Timedelta(days=dias))] if not abiertas.empty else abiertas
        base = {"Empresa": r.Empresa, "MovimientoID": r.MovimientoID,
                "DocumentoID": r.DocumentoID, "Fecha": r.Fecha,
                "falta": r.falta, "unidades": r.unidades, "valor": r.valor}
        if len(cand):
            c = cand.iloc[0]
            filas.append({**base, "contraparte": c.TransaccionID,
                          "estado": c.Estado, "clase_contraparte": c.clase,
                          "lectura": "existe y no contabilizo"})
        else:
            filas.append({**base, "contraparte": None, "estado": None,
                          "clase_contraparte": None,
                          "lectura": "sin documento que la sostenga"})
    return pd.DataFrame(filas)
