# -*- coding: utf-8 -*-
"""
etl_unificado.py - Una sola puerta a las dos bases del ERP.

EL PROBLEMA QUE RESUELVE

    El ERP vive en dos bases porque son dos empresas:
    dbSICdPlasticosEdison2020 y dbSICOptimar. Cada consulta escrita a mano
    decide por su cuenta si mira una o las dos, y la que mira solo una no da
    error: devuelve menos filas. Ya paso -consultar unicamente DPE devolvia
    nueve documentos donde habia diez, y el neto salia en +77.95 en vez de
    +78.95-.

    Aqui la union es lo predeterminado y mirar una sola base hay que pedirlo.

EL PUENTE ROTO CON EL WMS

    De 940 conteos, solo 24 traen el documento del ERP con el que cerraron, y
    la mitad vienen malformados. Estos son reales, tal cual estan guardados:

        10102635                              limpio
        10102647, 10102648                    coma
        10102753 , 10102752                   coma con espacios
        10102764-10102763                     guion
        10102736 -  10102736                  guion y repetido
        1010263610102630                      pegados, sin separador
        101028731010287002451968              tres pegados
        101254                                seis digitos: no es un documento

    Trocear "1010263610102630" en dos documentos de ocho es una HIPOTESIS, no
    una lectura. Por eso ningun troceo se acepta sin confirmarlo contra los
    documentos que existen de verdad en el ERP, y si solo confirma una parte,
    se marca parcial y no se usa. Inventar el vinculo entre un conteo y su
    ajuste es peor que no tenerlo: el informe quedaria explicando una
    diferencia con el documento equivocado.

Y EL DocumentoID NO ES UNICO

    13,483 numeros de documento estan repetidos en TinvMovimientos, incluso
    entre anos y tipos distintos. Que un candidato "exista" no alcanza para
    identificarlo. Por eso emparejar() pide la fecha del conteo y devuelve
    cuantos documentos comparten ese numero: con mas de uno, el vinculo queda
    AMBIGUO y no se resuelve solo.
"""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from src import sic

LARGO_DOCUMENTO = 8           # los documentos del ERP son de ocho digitos
SEPARADORES = re.compile(r"[,;/|\s\-–—_+]+")
INVISIBLES = str.maketrans("", "", "﻿​‌‎‏\xa0")
DIAS_AMBIGUEDAD = 45          # ventana para desempatar un numero repetido

EMPRESAS = ((sic.DPE, "DPE"), (sic.OPT, "OPT"))

COLUMNAS_EMPAREJADO = ["ConteoID", "referencia_original", "candidato", "metodo",
                       "estado", "coincidencias", "documento_fecha", "empresa"]


# ==================================================================
# 1. Extraccion consolidada
# ==================================================================
def extraer(plantilla, empresas=EMPRESAS, **fmt):
    """
    Corre la misma consulta en las dos bases y devuelve un solo DataFrame.

    La plantilla usa {b} donde va el nombre de la base. Se inyecta la columna
    empresa para que despues se pueda saber de donde salio cada fila sin
    volver a consultar.

    GUARDARRAIL - esquemas distintos
        Si las dos bases devuelven columnas distintas, concat rellena con NaN
        y el DataFrame resultante parece completo. Se detiene: una columna
        vacia a la mitad es un dato que miente, no un dato que falta.

    GUARDARRAIL - base caida
        Si una base falla y la otra responde, NO se devuelve el resultado
        parcial en silencio: se anota en el aviso y quien llama decide. Un
        analisis sobre media empresa es exactamente el fallo que este modulo
        existe para evitar.
    """
    partes, avisos = [], []
    for base, empresa in empresas:
        try:
            p = sic.consultar(plantilla.format(b=base, **fmt), base)
        except Exception as e:
            avisos.append(f"la base {empresa} no respondio: {str(e)[:110]}")
            continue
        if not len(p):
            avisos.append(f"{empresa} no devolvio filas")
            continue
        p["empresa"] = empresa
        partes.append(p)

    if not partes:
        return pd.DataFrame(), avisos

    firmas = {tuple(p.columns) for p in partes}
    if len(firmas) > 1:
        cols = [set(p.columns) for p in partes]
        dif = set.union(*cols) - set.intersection(*cols)
        raise ValueError(
            f"las bases devolvieron esquemas distintos; difieren en {sorted(dif)}. "
            f"Concatenar rellenaria esas columnas con nulos y el resultado "
            f"pareceria completo.")

    return pd.concat(partes, ignore_index=True), avisos


def documentos_erp(desde=None, hasta=None):
    """
    Los documentos que existen de verdad, contra los que se valida un troceo.

    Se agrega por numero para saber cuantas veces se repite: esa cuenta es lo
    que decide si un emparejamiento es unico o ambiguo.
    """
    filtro = ""
    if desde:
        filtro += f" AND d.MODIFICADO >= '{pd.Timestamp(desde):%Y-%m-%d}'"
    if hasta:
        filtro += f" AND d.MODIFICADO < '{pd.Timestamp(hasta):%Y-%m-%d}'"
    plantilla = f"""
        SELECT m.DocumentoID,
               COUNT(DISTINCT m.MovimientoID) AS movimientos,
               MIN(CONVERT(date, d.MODIFICADO)) AS primera,
               MAX(CONVERT(date, d.MODIFICADO)) AS ultima
        FROM {{b}}.dbo.TinvMovimientos m WITH (NOLOCK)
        JOIN {{b}}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
             ON d.MovimientoID = m.MovimientoID
        WHERE 1 = 1 {filtro}
        GROUP BY m.DocumentoID"""
    D, _ = extraer(plantilla)
    if D.empty:
        return pd.DataFrame(columns=["DocumentoID", "movimientos", "primera",
                                     "ultima", "empresa"])
    D["DocumentoID"] = D.DocumentoID.astype(str).str.strip()
    return D


# ==================================================================
# 2. Limpieza y troceo de referencias
# ==================================================================
def limpiar_referencia(texto, largo=LARGO_DOCUMENTO):
    """
    Saca los documentos candidatos de una referencia escrita a mano.

    Devuelve [(candidato, metodo)]. El metodo importa tanto como el candidato,
    porque decide cuanta prueba hace falta despues:

        limpio      ya venia bien; basta comprobar que existe
        separado    venia con coma, guion o espacio; separacion inequivoca
        troceado    venia pegado; la separacion es una HIPOTESIS y hay que
                    confirmar TODAS las piezas antes de aceptarla
        corto       menos digitos de los que tiene un documento; no se
                    rellena con ceros, se devuelve como irreconocible
    """
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return []
    s = str(texto).translate(INVISIBLES).strip()
    if not s:
        return []

    piezas = [p for p in SEPARADORES.split(s) if p]
    separado = len(piezas) > 1
    salida = []
    for p in piezas:
        p = re.sub(r"\D", "", p)
        if not p:
            continue
        if len(p) == largo:
            salida.append((p, "separado" if separado else "limpio"))
        elif len(p) > largo and len(p) % largo == 0:
            # Pegados sin separador. Se trocea en bloques del largo exacto y
            # se marca: sin confirmacion contra el ERP esto no es una lectura.
            for i in range(0, len(p), largo):
                salida.append((p[i:i + largo], "troceado"))
        else:
            salida.append((p, "corto" if len(p) < largo else "irregular"))

    # Repetidos dentro de la misma referencia -"10102736 -  10102736"- no son
    # dos documentos, es el mismo escrito dos veces.
    vistos, unicos = set(), []
    for c, m in salida:
        if c not in vistos:
            vistos.add(c)
            unicos.append((c, m))
    return unicos


# ==================================================================
# 3. Emparejamiento verificado
# ==================================================================
def emparejar(referencias, docs=None, col_ref="ReferenciaERP_Cierre",
              col_id="ConteoID", col_fecha=None):
    """
    Empareja cada referencia del WMS con documentos que existen en el ERP.

    GUARDARRAIL - el troceo se confirma entero o no vale
        Un numero de 16 digitos partido en dos: si el ERP confirma los dos,
        el vinculo se acepta. Si confirma uno solo, la particion era una
        coincidencia y el conjunto queda en 'troceo_parcial'. Aceptar la mitad
        seria explicar un conteo con un documento elegido por casualidad.

    GUARDARRAIL - el numero repetido no identifica
        Si el numero existe en mas de un movimiento, el estado es 'ambiguo'.
        Con fecha del conteo se intenta desempatar por cercania; sin fecha, no
        se resuelve. 13,483 documentos comparten numero con otro.

    Devuelve una fila por candidato. No modifica el DataFrame de entrada.
    """
    vacio = pd.DataFrame(columns=COLUMNAS_EMPAREJADO)
    if referencias is None or referencias.empty or col_ref not in referencias:
        return vacio
    if docs is None:
        docs = documentos_erp()

    indice = {}
    if len(docs):
        for r in docs.itertuples():
            indice.setdefault(str(r.DocumentoID).strip(), []).append(r)

    filas = []
    for r in referencias[referencias[col_ref].notna()].itertuples():
        ref = getattr(r, col_ref)
        cid = getattr(r, col_id, None)
        fecha = pd.to_datetime(getattr(r, col_fecha), errors="coerce") \
            if col_fecha else pd.NaT
        candidatos = limpiar_referencia(ref)
        if not candidatos:
            filas.append({"ConteoID": cid, "referencia_original": ref,
                          "candidato": None, "metodo": "vacio",
                          "estado": "irreconocible", "coincidencias": 0,
                          "documento_fecha": None, "empresa": None})
            continue

        grupo = []
        for cand, metodo in candidatos:
            hits = indice.get(cand, [])
            if metodo in ("corto", "irregular"):
                estado = "irreconocible"
            elif not hits:
                estado = "no_existe"
            elif len(hits) == 1:
                estado = "confirmado"
            else:
                estado = "ambiguo"
                if pd.notna(fecha):
                    cerca = [h for h in hits
                             if abs((pd.Timestamp(h.primera) - fecha).days)
                             <= DIAS_AMBIGUEDAD]
                    if len(cerca) == 1:
                        hits, estado = cerca, "confirmado_por_fecha"
            grupo.append({
                "ConteoID": cid, "referencia_original": ref, "candidato": cand,
                "metodo": metodo, "estado": estado, "coincidencias": len(hits),
                "documento_fecha": (hits[0].primera if hits else None),
                "empresa": (hits[0].empresa if hits else None)})

        # El troceo es todo o nada.
        troceados = [g for g in grupo if g["metodo"] == "troceado"]
        if troceados and not all(
                g["estado"].startswith("confirmado") for g in troceados):
            for g in troceados:
                g["estado"] = "troceo_parcial"
        filas.extend(grupo)

    return pd.DataFrame(filas, columns=COLUMNAS_EMPAREJADO)


def resumen_puente(emparejado):
    """Cuanto del puente WMS-ERP quedo utilizable, y por que no el resto."""
    if emparejado is None or emparejado.empty:
        return pd.DataFrame(columns=["estado", "candidatos", "conteos"])
    g = (emparejado.groupby("estado")
         .agg(candidatos=("candidato", "size"),
              conteos=("ConteoID", "nunique"))
         .reset_index()
         .sort_values("candidatos", ascending=False))
    return g
