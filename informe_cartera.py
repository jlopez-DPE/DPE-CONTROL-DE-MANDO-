# -*- coding: utf-8 -*-
"""
informe_cartera.py - Control de Ajuste de inventario en formato de decision.

Antes se llamo "Cartera Reincidente". Victor lo renombro el 2026-09-17 porque
el nombre se leia como cartera de clientes. Es el espejo en Excel del reporte
del WMS (Controller_Cartera.gs): mismas filas, mismas acciones, mismos importes.
Si uno de los dos cambia un numero, el otro tambien.

Un ajuste cierra la diferencia en el libro; no cierra la causa. Este informe
mira todo articulo ajustado en la ventana, desde un solo ajuste, y responde
una sola pregunta por fila: que hay que ir a hacer manana.

    python informe_cartera.py
    python informe_cartera.py --desde 2026-01-01 --hasta 2026-06-30
    python informe_cartera.py --minimo 3     (solo los que se ajustaron 3 veces o mas)

Produce data/output/Control_de_Ajuste_de_inventario_<desde>_a_<hasta>.xlsx con dos hojas:

    Resumen   Las tres cifras de la ventana, el reparto de acciones y el Pareto.
    Detalle   Una fila por articulo, en orden Linea > Clase > Subclase y, dentro,
              por el valor absoluto del neto en unidades.

POR QUE DESDE UN AJUSTE

    Hasta el 2026-09-17 el piso era de 3 ajustes, y eso escondia el cruce mas
    comun: un articulo con tres salidas compensado por UNA entrada en el de al
    lado. Del 01/01 al 16/09/2026, la bandeja PC-751 transparente tuvo un solo
    ajuste de -17 y la de base negra +16: con el piso en 3 la primera no salia
    y el gemelo no se podia declarar. Las reglas que describen un habito ("se
    corrige a mano") siguen pidiendo 3 ajustes: con uno o dos no hay habito.

LO QUE MIDE Y POR QUE

    Indice de compensacion = 1 - |suma de ajustes| / suma de |ajustes|

    Separa dos enfermedades que en pantalla se ven iguales. Cerca de 1 el
    saldo vuelve solo: la mercancia nunca se movio, se confundio. Cerca de 0
    va en una sola direccion: o se pierde, o esta migrando a otro codigo.
    Sin este indice los articulos parecen el mismo problema y no lo son.

    Gemelo espejo = otro articulo de la familia cuyo neto es el opuesto

    Se declara solo si la magnitud coincide dentro del 25%. Sin esa tolerancia
    cualquier par de signos contrarios "coincide" y el archivo se llena de
    hallazgos falsos. Con gemelo confirmado la mercancia no se perdio: esta en
    el codigo de al lado, y mandar eso a una auditoria de seguridad quema al
    auditor en un problema de etiqueta.

LAS TRES CIFRAS

    Perdida real = ajustes positivos + ajustes negativos, solo manuales y
    averias. Antes la cabecera traia el "valor bruto movido", una cifra grande
    y positiva que escondia la perdida, y la toma fisica aparte; se quitaron
    igual que en el WMS.

UNA ACLARACION QUE VALE PARA LA CABECERA

    "Ajustes sin causa registrada" no mide indisciplina. Las clases 8 y 9,
    las que nacen de un conteo, van sin observacion el 100% de las veces
    porque el ERP no pide motivo ahi. Los ajustes manuales si la traen casi
    siempre. Por eso la nota se entrega con su desglose al lado: sin el, el
    numero acusa a la persona equivocada.
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).parent))
from src import ajustes, sic

RAIZ = Path(__file__).parent
SALIDA = RAIZ / "data" / "output"

MINIMO_AJUSTES = 1      # desde cuantos ajustes entra un articulo (era 3 hasta el 2026-09-17)
REINCIDE = 3            # desde cuantos ajustes hay habito: la regla gris lo pide
TOL_GEMELO = 0.25       # cuanto puede diferir la magnitud del espejo
COMPENSA_ALTA = 0.75    # por encima de esto el saldo vuelve solo
COMPENSA_BAJA = 0.25    # por debajo de esto va en una sola direccion
MANUAL_ALTO = 0.60      # mayoria de ajustes hechos a mano, sin contar
PARETO_CORTE = 0.80     # que fraccion de la perdida define "perdida alta"
LOTE_CATALOGO = 400     # articulos por consulta al catalogo

# Documentos que el ERP registro como ajuste pero que no son movimiento de
# mercancia. Van con su empresa y su fecha porque los numeros de documento se
# repiten entre anios: el 10102793 tambien existe como compra de 2023.
#
# 10102793 (Victor, 2026-09-18): reversion de los documentos 10104626 y 10104628
# -dos compras del 05 y 06/05/2026- "como parte del proceso de actualizacion de
# precios en el sistema". Toco 73 articulos con una unidad cada uno por
# RD$ 188,695: la entrada entro como compra (clase 2, fuera de este reporte) y la
# salida como ajuste, asi que solo se veia la mitad negativa y manchaba mayo.
EXCLUIDOS = [
    {"doc": "10102793", "empresa": "DPE", "fecha": "2026-05-08",
     "motivo": "reversion de los documentos 10104626 y 10104628 por la actualizacion de precios"},
]

# La unidad del catalogo viene en singular, en mayuscula y a veces con un salto
# de linea pegado ("PAQUETES\n").
PLURAL = {"fardo": "fardos", "unidad": "unidades", "caja": "cajas", "cajita": "cajitas",
          "paquete": "paquetes", "blister": "blisters", "libra": "libras", "saco": "sacos",
          "galon": "galones", "rollo": "rollos", "docena": "docenas", "pieza": "piezas"}


def unidad_de(medida):
    """La unidad de medida en plural y en minuscula: fardos, cajas, unidades."""
    u = " ".join(str(medida or "").split()).strip().lower()
    if not u:
        return "unidades"
    if u in PLURAL:
        return PLURAL[u]
    if u.endswith("s"):
        return u
    return u + "s" if u[-1] in "aeiou" else u + "es"


def descartar(A):
    """Saca los documentos que no son movimiento de mercancia. Devuelve (filas, avisos)."""
    if A.empty:
        return A, []
    fecha = pd.to_datetime(A.fecha).dt.strftime("%Y-%m-%d")
    fuera = pd.Series(False, index=A.index)
    avisos = []
    for x in EXCLUIDOS:
        m = (A.Documento.astype(str).str.strip() == x["doc"]) & (A.empresa == x["empresa"]) & (fecha == x["fecha"])
        if m.any():
            avisos.append("Se descarto el documento %s del %s (%d renglones): %s. No es movimiento de mercancia."
                          % (x["doc"], x["fecha"], int(m.sum()), x["motivo"]))
        fuera |= m
    return A[~fuera].copy(), avisos


# Un gemelo confirmado explica la perdida: la mercancia esta en el codigo de
# al lado. Se atiende con etiqueta y ubicacion, no con auditoria de seguridad.
# En False manda el dinero y esos casos suben a roja aunque tengan espejo.
GEMELO_SOBRE_PERDIDA = True

ROJA = "\U0001F534 Auditoria de seguridad + conteo ciego"
AMARILLA = "\U0001F7E1 Revisar etiquetado y segregacion"
GRIS = "⚪ Disciplina de ajuste: contar antes de corregir"
VERDE = "\U0001F535 Vigilancia - sin accion inmediata"

COLOR = {ROJA: "FDE2E1", AMARILLA: "FEF3C7", GRIS: "EEF2F6", VERDE: "E8F5E9"}

DESVIO = {"SANGRIA": "Sangria - va en una sola direccion",
          "RUIDO": "Ruido - el saldo vuelve solo",
          "MIXTO": "Mixto",
          "UNICO": "Un solo ajuste - sin patron"}

# clave interna, rotulo de negocio, formato de celda, ancho
COLUMNAS = [
    ("linea",         "Linea",                           None,            14),
    ("clase",         "Clase",                           None,            26),
    ("subclase",      "Subclase",                        None,            26),
    ("codigo",        "Codigo",                          "@",             13),
    ("descripcion",   "Articulo",                        None,            46),
    ("ajustes",       "Ajustes (veces)",                 "#,##0",         11),
    ("neto",          "Neto (unidades)",                 "#,##0.00",      13),
    ("unidad",        "Unidad",                          None,            12),
    ("desvio",        "Tipo de Desvio",                  None,            30),
    ("accion",        "Accion Sugerida",                 None,            38),
    ("dias_entre",    "Frecuencia (Dias entre ajustes)", "#,##0",         15),
    ("ultimo",        "Ultimo Ajuste",                   "dd/mm/yyyy",    13),
    ("almacenes",     "Almacenes",                       "@",             12),
    ("compensacion",  "% de Compensacion",               "0%",            13),
    ("rd_neto",       "Impacto Neto Final (RD$)",        '"RD$" #,##0',   17),
    ("rd_pos",        "Ajustes Positivos (RD$)",         '"RD$" #,##0',   16),
    ("rd_neg",        "Ajustes Negativos (RD$)",         '"RD$" #,##0',   16),
    ("rd_movido",     "Valor Bruto Movido (RD$)",        '"RD$" #,##0',   17),
    ("rd_toma_neto",  "Toma Fisica, aparte (RD$)",       '"RD$" #,##0',   16),
    ("tomas",         "Lineas de Toma Fisica",           "#,##0",         11),
    ("bruto",         "Unidades Movidas",                "#,##0.00",      13),
    ("gemelo_desc",   "Posible Cruce Con",               None,            46),
    ("gemelo_neto",   "Unidades del Gemelo",             "#,##0.00",      14),
    ("pct_manual",    "% Ajustes Manuales",              "0%",            13),
    ("pct_sin_causa", "% Sin Causa Registrada",          "0%",            14),
]


def _huecos(s):
    """Mediana de dias entre un ajuste y el siguiente.

    Un solo ajuste no tiene cadencia: devuelve vacio en vez de cero, que en
    la columna "Frecuencia" se leeria como "se ajusta todos los dias".
    """
    if len(s) < 2:
        return np.nan
    return float(np.median(np.diff(np.sort(s.values)).astype("timedelta64[D]").astype(int)))


def perfilar(A, minimo=MINIMO_AJUSTES):
    """De renglones de ajuste a una fila por articulo, con su firma de comportamiento."""
    A = A.copy()
    A["fecha"] = pd.to_datetime(A.fecha)
    A["ArticuloID"] = A.ArticuloID.astype(str).str.strip()
    A["sin_causa"] = A.obs.fillna("").str.strip() == ""

    # Decision de Victor (2026-09-11), medida. Los decimales (clase 23) son
    # redondeo -RD$ 5,023 en cuatro anios- y quedan fuera de todo. Las tomas
    # fisicas (8/9) cuentan como ajuste -que el articulo salga con diferencia
    # en el inventario general SI es senal de que se repite- pero su dinero va
    # aparte: un general descarga el dia del conteo meses de deriva acumulada,
    # y meterlo en la perdida del periodo miente sobre CUANDO se perdio.
    A = A[A.ClaseMovimientoID != 23].copy()
    toma = A.ClaseMovimientoID.isin([8, 9])
    A["valor_dinero"] = A.valor.where(~toma, 0.0)
    A["valor_toma"] = A.valor.where(toma, 0.0)
    A["es_toma"] = toma.astype(int)
    # Las dos mitades del neto, por separado (2026-09-17): juntas en una cifra
    # bruta positiva escondian cuanto salio de verdad.
    A["valor_pos"] = A.valor_dinero.where(A.firmada > 0, 0.0)
    A["valor_neg"] = A.valor_dinero.where(A.firmada <= 0, 0.0)

    g = A.groupby("ArticuloID").agg(
        descripcion=("producto", "first"),
        familia=("familia", "first"),
        ajustes=("firmada", "size"),
        dias_entre=("fecha", _huecos),
        ultimo=("fecha", "max"),
        almacenes=("AlmacenID", lambda s: ",".join(sorted(set(map(str, s))))),
        bruto=("firmada", lambda s: s.abs().sum()),
        neto=("firmada", "sum"),
        rd_movido=("valor_dinero", lambda s: s.abs().sum()),
        rd_neto=("valor_dinero", "sum"),
        rd_pos=("valor_pos", "sum"),
        rd_neg=("valor_neg", "sum"),
        rd_toma_neto=("valor_toma", "sum"),
        tomas=("es_toma", "sum"),
        pct_manual=("manual", "mean"),
        pct_sin_causa=("sin_causa", "mean"),
    ).reset_index().rename(columns={"ArticuloID": "codigo"})

    g["compensacion"] = 1 - g.neto.abs() / g.bruto.replace(0, np.nan)
    r = g[g.ajustes >= minimo].sort_values("rd_movido", ascending=False).reset_index(drop=True)

    # Con un solo ajuste la compensacion es cero y la firma diria "sangria":
    # es verdad en la aritmetica y falso en lo que sugiere. Se dice lo que es.
    r["firma"] = np.select(
        [r.ajustes == 1, r.compensacion > COMPENSA_ALTA, r.compensacion < COMPENSA_BAJA],
        ["UNICO", "RUIDO", "SANGRIA"], default="MIXTO")
    r["desvio"] = r.firma.map(DESVIO)
    return _emparejar_gemelos(r)


def _emparejar_gemelos(r):
    """Busca, dentro de cada familia, el articulo cuyo neto es el opuesto.

    Se entrega la descripcion y no el codigo: el codigo lleva ceros a la
    izquierda que Excel se come, y ademas nadie reconoce un producto por
    doce digitos.
    """
    r["gemelo"] = ""
    r["gemelo_desc"] = ""
    r["gemelo_neto"] = np.nan
    for _, blq in r.groupby("familia"):
        if len(blq) < 2:
            continue
        for i, a in blq.iterrows():
            if abs(a.neto) < 1:
                continue    # por debajo de una unidad cualquier par "coincide"
            cand = blq[(blq.index != i) & (np.sign(blq.neto) == -np.sign(a.neto))]
            if cand.empty:
                continue
            # Redondeado: dos vasos de -1.05 exactos daban errores distintos en la
            # cifra 17 y el WMS y el Excel elegian gemelos distintos. En empate
            # gana el primero, el de mas dinero movido, igual que en el WMS.
            err = ((cand.neto.abs() - abs(a.neto)).abs() / abs(a.neto)).round(9)
            j = err.idxmin()
            if err[j] <= TOL_GEMELO:
                r.at[i, "gemelo"] = cand.at[j, "codigo"]
                r.at[i, "gemelo_desc"] = cand.at[j, "descripcion"]
                r.at[i, "gemelo_neto"] = round(cand.at[j, "neto"], 2)
    return r


def catalogo(r):
    """Linea, clase y subclase de cada articulo, del catalogo del ERP.

    La subclase sale de TinvClasesSub, cuya llave es DOBLE: ClaseID +
    ClaseSubID. Con ClaseSubID sola, la subclase 1 de cada clase se mezcla con
    todas las demas. El catalogo es el mismo en las dos empresas (1,643
    articulos cada una, todos con subclase valida el 2026-09-17); se lee DPE y
    se completa con OPT lo que falte. Los nombres llegan con espacio al final:
    sin el strip, "PANALES DESECHABLES " y "PANALES DESECHABLES" serian dos.
    """
    faltan = sorted(set(r.codigo))
    partes = []
    for base in (sic.DPE, sic.OPT):
        for k in range(0, len(faltan), LOTE_CATALOGO):
            lote = ",".join("'%s'" % c.replace("'", "") for c in faltan[k:k + LOTE_CATALOGO])
            partes.append(sic.consultar(f"""
                SELECT a.ArticuloID AS codigo,
                       ISNULL(lin.Nombre, 'SIN LINEA') AS linea,
                       ISNULL(cls.Nombre, 'SIN CLASE') AS clase,
                       ISNULL(sub.Nombre, 'SIN SUBCLASE') AS subclase,
                       ISNULL(med.Nombre, '') AS medida
                FROM {base}.dbo.TinvArticulos a WITH (NOLOCK)
                LEFT JOIN {base}.dbo.TinvLineas lin WITH (NOLOCK) ON lin.LineaID = a.LineaID
                LEFT JOIN {base}.dbo.TinvClases cls WITH (NOLOCK) ON cls.ClaseID = a.ClaseID
                LEFT JOIN {base}.dbo.TinvClasesSub sub WITH (NOLOCK)
                     ON sub.ClaseID = a.ClaseID AND sub.ClaseSubID = a.ClaseSubID
                LEFT JOIN {base}.dbo.TinvMedidas med WITH (NOLOCK) ON med.MedidaID = a.MedidaID
                WHERE a.ArticuloID IN ({lote})""", base))
        vistos = set(pd.concat(partes).codigo.astype(str).str.strip()) if partes else set()
        faltan = [c for c in faltan if c not in vistos]
        if not faltan:
            break
    cat = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=["codigo", "linea", "clase", "subclase", "medida"])
    for c in ("codigo", "linea", "clase", "subclase"):
        cat[c] = cat[c].astype(str).str.strip()
    cat["unidad"] = cat.medida.map(unidad_de)
    cat = cat.drop(columns="medida").drop_duplicates("codigo")
    r = r.merge(cat, on="codigo", how="left")
    r["unidad"] = r.unidad.fillna("unidades")
    r["linea"] = r.linea.fillna("SIN LINEA").replace("", "SIN LINEA")
    r["clase"] = r.clase.fillna("SIN CLASE").replace("", "SIN CLASE")
    r["subclase"] = r.subclase.fillna("SIN SUBCLASE").replace("", "SIN SUBCLASE")
    return r


def ordenar(r):
    """El orden del arbol del WMS: Linea > Clase > Subclase > articulo.

    Los grupos, por impacto en dinero (el mas negativo arriba; en empate el que
    tiene mas articulos). Los articulos, por el valor absoluto del neto en
    unidades, el mayor arriba: un sobrante y un faltante del mismo tamano
    quedan uno al lado del otro y el cruce se ve sin buscarlo.
    """
    r = r.copy()
    for nivel, claves in (("l", ["linea"]), ("c", ["linea", "clase"]), ("s", ["linea", "clase", "subclase"])):
        grupo = r.groupby(claves)
        r["imp_" + nivel] = grupo.rd_neto.transform("sum")
        r["n_" + nivel] = grupo.codigo.transform("size")
    r["abs_neto"] = r.neto.abs()
    orden = ["imp_l", "n_l", "linea", "imp_c", "n_c", "clase", "imp_s", "n_s", "subclase", "abs_neto", "descripcion"]
    asc = [True, False, True, True, False, True, True, False, True, False, True]
    r = r.sort_values(orden, ascending=asc, kind="mergesort").reset_index(drop=True)
    return r.drop(columns=["imp_l", "n_l", "imp_c", "n_c", "imp_s", "n_s", "abs_neto"])


def umbral_perdida(r, corte=PARETO_CORTE):
    """La perdida a partir de la cual un articulo entra en el grueso del dano.

    Un numero fijo envejece: sirve para una ventana y miente en la siguiente.
    Este se recalcula con la ventana que se pidio y se publica en la hoja de
    acciones para que nadie tenga que adivinar de donde salio la alerta roja.
    """
    p = r[r.rd_neto < 0].rd_neto.abs().sort_values(ascending=False)
    if p.empty:
        return 0.0
    acum = p.cumsum() / p.sum()
    return float(p[acum <= corte].min() if (acum <= corte).any() else p.max())


def decidir(r, umbral):
    """Una accion por fila. El orden importa: la primera regla que aplica gana."""
    tiene_gemelo = r.gemelo_desc.astype(str).str.strip() != ""
    # La roja se decide por el dinero perdido, no por la firma. Exigir ademas
    # que fuera SANGRIA dejaba fuera a los MIXTO grandes -las Bandejas C/D con
    # -RD$135,313- que caian en gris como si fueran un problema de disciplina.
    perdida_alta = r.rd_neto < -umbral
    vuelve = r.compensacion > COMPENSA_ALTA
    # Corregir a mano es un habito: con uno o dos ajustes no lo hay.
    de_escritorio = (r.ajustes >= REINCIDE) & (r.pct_manual >= MANUAL_ALTO)

    reglas = [
        (tiene_gemelo, AMARILLA),          # el gemelo explica la perdida
        (perdida_alta, ROJA),
        (vuelve, AMARILLA),
        (de_escritorio, GRIS),
    ]
    if not GEMELO_SOBRE_PERDIDA:
        reglas[0], reglas[1] = reglas[1], reglas[0]

    r["accion"] = np.select([c for c, _ in reglas], [a for _, a in reglas], default=VERDE)
    return r


def kpis(r, A):
    """Las tres cifras de la ventana, las mismas tres tarjetas del WMS.

    Perdida real = positivos + negativos. Se quitaron el 2026-09-17 el valor
    bruto movido, la toma fisica aparte, la concentracion (con todo articulo
    ajustado adentro da siempre casi 100%), los articulos en sangria (con un
    solo ajuste cualquiera "va en una sola direccion"), la frecuencia mediana
    y el umbral, que pasa a la hoja de acciones.
    """
    return [
        ("Perdida real del periodo", r.rd_neto.sum(), "money",
         "Neto de los %d articulos ajustados: los ajustes positivos menos los negativos, "
         "solo manuales y averias. Las tomas fisicas van aparte; los decimales no cuentan" % len(r)),
        ("Ajustes positivos (+)", r.rd_pos.sum(), "money",
         "Lo que entro por ajuste en %d articulos: sobrantes que se subieron al sistema. "
         "Sumado a los negativos da la perdida real" % int((r.rd_pos > 0).sum())),
        ("Ajustes negativos (-)", r.rd_neg.sum(), "money",
         "Lo que salio por ajuste o averia en %d articulos: faltantes que se bajaron del "
         "sistema. Positivos mas negativos da la perdida real" % int((r.rd_neg < 0).sum())),
    ]


def notas(r, A, avisos=()):
    """Lo que en el WMS va como nota y como aviso, no como tarjeta."""
    A = A.copy()
    A["ArticuloID"] = A.ArticuloID.astype(str).str.strip()
    A["sin_causa"] = A.obs.fillna("").str.strip() == ""
    # Con la clase 23 adentro, igual que la nota del WMS: tambien es un ajuste manual.
    Ar = A[A.ArticuloID.isin(set(r.codigo))]
    man, cont = Ar[Ar.manual], Ar[~Ar.manual]
    salida = list(avisos)
    if len(Ar):
        salida.append(
            "El %d%% de los ajustes de este reporte no registra motivo - %d de %d nacidos de conteo "
            "(el ERP no pide motivo en las clases 8 y 9) y %d de %d manuales. El hueco es del "
            "sistema, no del que ajusta a mano."
            % (round(Ar.sin_causa.mean() * 100), cont.sin_causa.sum(), len(cont), man.sin_causa.sum(), len(man)))
    # Vigilante de la clase 23: una linea "por decimales" de una unidad entera
    # o de RD$ 500 no es redondeo, es la clase que nadie revisa.
    dec = A[(A.ClaseMovimientoID == 23) & ((A.Cantidad.abs() >= 1) | (A.valor.abs() >= 500))]
    if len(dec):
        salida.append(
            "Clase 23 'ajuste por decimales' con %d lineas que no son decimales: " % len(dec) +
            " | ".join("%s doc %s %s %+.2f RD$ %s" % (pd.Timestamp(x.fecha).date(), x.Documento, str(x.producto)[:28],
                                                      x.firmada, format(round(x.valor), ","))
                       for x in dec.head(4).itertuples()) +
            ". Esa clase queda fuera del reporte; estas lineas conviene mirarlas.")
    return salida


def _rd(v):
    return "RD$ %s" % format(round(v), ",")


def _plano(texto):
    """Lo mismo, pero imprimible en una consola de Windows.

    La consola sale en cp1252 y el emoji de la accion la revienta con
    UnicodeEncodeError. El libro conserva el emoji; solo el eco de la
    terminal se queda sin el.
    """
    return str(texto).encode("cp1252", "ignore").decode("cp1252").strip()


# ─────────────────────────────── el libro ──────────────────────────────────
AZUL = "1E3A5F"
GRIS_TEXTO = "6B7684"
ROJO_TEXTO = "C0392B"
VERDE_TEXTO = "1E7B4F"
BORDE = Border(*[Side(style="thin", color="D5DBE3")] * 4)


def _banda(ws, fila, texto, ancho, sub=None):
    """Titulo de seccion, con su linea de contexto debajo."""
    ws.cell(fila, 1, texto).font = Font(bold=True, size=14, color=AZUL)
    ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=ancho)
    if not sub:
        return fila + 2
    c = ws.cell(fila + 1, 1, sub)
    c.font = Font(size=9, italic=True, color=GRIS_TEXTO)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=fila + 1, start_column=1, end_row=fila + 1, end_column=ancho)
    ws.row_dimensions[fila + 1].height = 26
    return fila + 3


def _encabezados(ws, fila, rotulos):
    for j, t in enumerate(rotulos, start=1):
        c = ws.cell(fila, j, t)
        c.font = Font(bold=True, size=9, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL)
        c.border = BORDE
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    return fila + 1


def hoja_resumen(ws, r, ks, avisos, umbral, desde, hasta, minimo):
    ws.sheet_view.showGridLines = False
    for i, a in enumerate([40, 18, 22, 18, 16, 16, 14, 38], start=1):
        ws.column_dimensions[get_column_letter(i)].width = a

    de_uno = minimo == 1
    f = _banda(ws, 1, "Control de Ajuste de inventario", 8,
               "Articulos ajustados %s entre el %s y el %s (%d con 3 ajustes o mas). Un ajuste "
               "cierra la diferencia en el libro; no cierra la causa. Desde un ajuste, para ver "
               "la entrada unica que compensa las salidas de un gemelo."
               % ("desde un solo ajuste" if de_uno else "%d veces o mas" % minimo, desde, hasta,
                  int((r.ajustes >= REINCIDE).sum())))

    # Tres tarjetas en fila; cada una ocupa dos columnas y media pagina de ancho.
    for n, (rot, val, tipo, nota) in enumerate(ks):
        col, fila = 1 + n * 2, f
        c = ws.cell(fila, col, rot.upper())
        c.font = Font(bold=True, size=8, color=GRIS_TEXTO)
        ws.merge_cells(start_row=fila, start_column=col, end_row=fila, end_column=col + 1)

        v = ws.cell(fila + 1, col, val)
        v.font = Font(bold=True, size=18, color=ROJO_TEXTO if val < 0 else VERDE_TEXTO if val > 0 else AZUL)
        v.number_format = {"money": '"RD$" #,##0', "pct": "0.0%", "int": "#,##0"}[tipo]
        ws.merge_cells(start_row=fila + 1, start_column=col, end_row=fila + 1, end_column=col + 1)

        d = ws.cell(fila + 2, col, nota)
        d.font = Font(size=8, color=GRIS_TEXTO)
        d.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=fila + 2, start_column=col, end_row=fila + 2, end_column=col + 1)
        ws.row_dimensions[fila + 2].height = 40
    f += 4

    for texto in avisos:
        c = ws.cell(f, 1, texto)
        c.font = Font(size=9, italic=True, color=GRIS_TEXTO)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=f, start_column=1, end_row=f, end_column=8)
        ws.row_dimensions[f].height = 28
        f += 1
    f += 1

    f = _banda(ws, f, "Que hay que ir a hacer", 8,
               "Cada articulo cae en una sola accion: gana la primera regla que aplica. La roja "
               "la decide el dinero perdido (umbral de perdida alta: %s, corte de Pareto al %d%% de "
               "esta ventana); un gemelo confirmado manda sobre ella, porque esa mercancia no se "
               "perdio - esta en el codigo de al lado." % (_rd(umbral), PARETO_CORTE * 100))
    f = _encabezados(ws, f, ["Accion", "Articulos", "Ajustes positivos", "Ajustes negativos", "Impacto neto"])
    for acc in (ROJA, AMARILLA, GRIS, VERDE):
        b = r[r.accion == acc]
        if b.empty:
            continue
        for j, v in enumerate([acc, len(b), b.rd_pos.sum(), b.rd_neg.sum(), b.rd_neto.sum()], start=1):
            c = ws.cell(f, j, v)
            c.fill = PatternFill("solid", fgColor=COLOR[acc])
            c.border = BORDE
            if j == 2:
                c.number_format = "#,##0"
            elif j >= 3:
                c.number_format = '"RD$" #,##0'
                if v < 0:
                    c.font = Font(color=ROJO_TEXTO)
        f += 1

    perdedores = r[r.rd_neto < 0]
    total = perdedores.rd_neto.sum()
    f = _banda(ws, f + 2, "Pareto - donde esta la perdida", 8,
               "Los 10 articulos con mayor impacto neto negativo. Los otros %d pueden "
               "esperar." % max(len(r) - 10, 0))
    f = _encabezados(ws, f, ["Articulo", "Tipo de Desvio", "Impacto Neto (RD$)",
                             "% de la perdida", "% acumulado", "Ajustes", "Accion Sugerida"])
    top = perdedores.nsmallest(10, "rd_neto").copy()
    top["acum"] = top.rd_neto.cumsum() / total if total else 0
    for _, x in top.iterrows():
        vals = [x.descripcion, x.desvio, x.rd_neto,
                x.rd_neto / total if total else 0, x.acum, x.ajustes, x.accion]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(f, j, v)
            c.fill = PatternFill("solid", fgColor=COLOR[x.accion])
            c.border = BORDE
            c.number_format = {3: '"RD$" #,##0', 4: "0.0%", 5: "0.0%", 6: "#,##0"}.get(j, "General")
            if j == 3:
                c.font = Font(color=ROJO_TEXTO)
        f += 1

    if total:
        c = ws.cell(f + 1, 1, "Estos 10 son el %.0f%% de toda la perdida."
                    % (top.rd_neto.sum() / total * 100))
        c.font = Font(bold=True, size=10, color=AZUL)


def hoja_detalle(ws, r):
    ws.sheet_view.showGridLines = False
    d = r.copy()
    d["ultimo"] = pd.to_datetime(d.ultimo).dt.date

    _encabezados(ws, 1, [rot for _, rot, _, _ in COLUMNAS])
    for j, (_, _, _, ancho) in enumerate(COLUMNAS, start=1):
        ws.column_dimensions[get_column_letter(j)].width = ancho
    ws.row_dimensions[1].height = 32

    for i, (_, x) in enumerate(d.iterrows(), start=2):
        relleno = PatternFill("solid", fgColor=COLOR[x.accion])
        for j, (clave, _, fmt, _) in enumerate(COLUMNAS, start=1):
            v = x[clave]
            # NaN llega a Excel como #NUM!: la celda vacia se lee mejor que un error.
            if isinstance(v, float) and np.isnan(v):
                v = None
            c = ws.cell(i, j, v)
            c.fill = relleno
            c.border = BORDE
            if fmt:
                c.number_format = fmt
            if clave in ("rd_neto", "rd_neg", "neto") and isinstance(v, (int, float)) and v < 0:
                c.font = Font(color=ROJO_TEXTO)

    # Linea, clase, subclase, codigo y articulo quedan fijos al desplazarse.
    ws.freeze_panes = "F2"
    ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(COLUMNAS)), len(d) + 1)


def generar(desde, hasta, minimo=MINIMO_AJUSTES):
    A = ajustes.cargar(desde, hasta, articulos=None, almacenes=None)
    if A.empty:
        raise SystemExit("Sin ajustes entre %s y %s." % (desde, hasta))
    A, avisos = descartar(A)

    r = perfilar(A, minimo)
    if r.empty:
        raise SystemExit("Ningun articulo llego a %d ajuste%s entre %s y %s."
                         % (minimo, "" if minimo == 1 else "s", desde, hasta))

    umbral = umbral_perdida(r)
    r = decidir(r, umbral)
    r = ordenar(catalogo(r))

    SALIDA.mkdir(parents=True, exist_ok=True)
    dest = SALIDA / ("Control_de_Ajuste_de_inventario_%s_a_%s.xlsx" % (desde, hasta))
    with pd.ExcelWriter(dest, engine="openpyxl") as w:
        pd.DataFrame().to_excel(w, sheet_name="Resumen")
        pd.DataFrame().to_excel(w, sheet_name="Detalle")
        hoja_resumen(w.sheets["Resumen"], r, kpis(r, A), notas(r, A, avisos), umbral, desde, hasta, minimo)
        hoja_detalle(w.sheets["Detalle"], r)
    return dest, r, umbral


def main():
    hoy = dt.date.today()
    p = argparse.ArgumentParser(description="Control de Ajuste de inventario en formato de decision.")
    p.add_argument("--desde", default=str(hoy - dt.timedelta(days=280)))
    p.add_argument("--hasta", default=str(hoy))
    p.add_argument("--minimo", type=int, default=MINIMO_AJUSTES)
    a = p.parse_args()
    for f in (a.desde, a.hasta):
        dt.date.fromisoformat(f)   # revienta aqui, no a mitad de la consulta

    dest, r, umbral = generar(a.desde, a.hasta, a.minimo)
    print(dest)
    print("%d articulos - perdida real RD$ %s = positivos RD$ %s + negativos RD$ %s - umbral de perdida alta RD$ %s"
          % (len(r), format(round(r.rd_neto.sum()), ","), format(round(r.rd_pos.sum()), ","),
             format(round(r.rd_neg.sum()), ","), format(round(umbral), ",")))
    for acc, n in r.accion.value_counts().items():
        print("  %-3d %s" % (n, _plano(acc)))


if __name__ == "__main__":
    main()
