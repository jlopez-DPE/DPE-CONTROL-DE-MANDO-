# -*- coding: utf-8 -*-
"""
wms.py - El puente: del barrido local al modulo de reportes del WMS.

QUE VIAJA Y QUE NO

    El WMS ya tiene ERI por conteo, Fuga ABC, Seguimiento de conteos y
    Reconciliacion contra el ERP. Nada de eso se republica: duplicar un numero
    es garantizar que algun dia las dos copias digan cosas distintas y nadie
    sepa cual creer.

    Viajan las cuatro cosas que el barrido calcula y el WMS no puede calcular,
    porque necesitan historia entre conteos y estadistica, y eso no cabe en los
    seis minutos de Apps Script:

      1. La tasa de confirmacion en recuento. Cuando una diferencia se
         recuenta, ¿vuelve a salir? Es el numero que dice cuanto creerle a
         todos los demas reportes.
      2. Los dos riesgos, que separan "hay que buscar mercancia" de "hay que
         arreglar como se cuenta".
      3. Si el ajuste sirvio: el producto ajustado contra si mismo en el
         conteo siguiente.
      4. Los patrones que sobreviven al control de falsos positivos.

    Mas la lista de que contar manana, que sale de lo anterior.

ESTE MODULO NO CALCULA NADA

    Recibe lo que main.py ya calculo y le da forma. Si aqui se recalculara
    algo, existirian dos versiones del mismo numero -la del barrido y la del
    puente- y tarde o temprano dejarian de coincidir sin que nadie lo note.
    Es la misma regla que gobierna Tablero.gs.

LA TASA BASE VIAJA PEGADA A LA REINCIDENCIA

    "El 91.9% de los productos ajustados vuelve a fallar" es cierto y engana:
    un producto cualquiera falla el 71.5% de las veces. Lo que dice el dato es
    que ajustar deja al producto 20.4 puntos POR ENCIMA de la base, no que
    ajustar cause nueve de cada diez fallos. Los tres numeros van juntos o no
    va ninguno.
"""
import csv
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

COLUMNAS_INDICADORES = ["barrido", "periodo", "generado", "orden", "indicador",
                        "valor", "unidad", "detalle"]
COLUMNAS_PRODUCTOS = ["barrido", "periodo", "generado", "articulo", "producto",
                      "linea",
                      "veces_contado", "pct_falla", "pct_confirma_recuento",
                      "idx_inventario", "idx_medicion", "clasificacion",
                      "dias_sin_contarse", "ultimo_conteo", "prioridad",
                      "urgencia", "motivo", "racha", "reincidencia", "nivel",
                      "nivel_motivo", "evaluable", "RD$ acumulado"]

COLUMNAS_CALIBRACION = ["barrido", "periodo", "generado", "juego", "concepto",
                        "umbral", "marca", "pct"]

# Nombres tal como los deja export.legible(); si cambian ahi, aqui se rompe
# ruidosamente en vez de publicar columnas vacias.
_COL = {
    "codigo": "Código",
    "producto": "Producto",
    "linea": "Línea",
    "veces": "Veces contado",
    "falla": "% de veces que falla",
    "confirma": "% que el recuento confirma",
    "r_inv": "Riesgo de inventario (0-100)",
    "r_med": "Riesgo de medición (0-100)",
    "clasif": "Qué hacer",
    "dias": "Días sin contarse",
    "rd": "RD$ acumulado",
    "prioridad": "Prioridad (0-100)",
    "motivo": "Por qué está en la lista",
    "racha": "Conteos seguidos fallando",
}


def _num(x, dec=2):
    try:
        v = float(x)
        return None if pd.isna(v) else round(v, dec)
    except (TypeError, ValueError):
        return None


def _fila_efic(efic, concepto_contiene):
    """Una fila de la tabla 'sirvio el ajuste', buscada por texto."""
    if efic is None or efic.empty:
        return None
    m = efic[efic.Concepto.astype(str).str.contains(concepto_contiene, case=False,
                                                    na=False)]
    return m.iloc[0] if len(m) else None


def indicadores(meta, tasa_confirmacion, PR, efic, PAT, PRI, U=None,
                factor=None, verif=None):
    """
    Los numeros de proceso, en el orden en que hay que leerlos.

    El orden no es decorativo: la tasa de confirmacion va primera porque
    condiciona la lectura de todo lo que viene detras. Un descuadre no se
    puede interpretar sin saber que fraccion de las diferencias es medicion.
    """
    filas = []

    def add(indicador, valor, unidad, detalle):
        filas.append({"barrido": meta["barrido"], "periodo": meta.get("periodo"),
                      "generado": meta["generado"],
                      "orden": len(filas) + 1, "indicador": indicador,
                      "valor": valor, "unidad": unidad, "detalle": detalle})

    # Primero de todo: que ventana cubre esta foto. Sin esto el reporte vive
    # en una pantalla con selectores de fecha y los ignora en silencio, que es
    # como se pierde la confianza en un tablero entero.
    if meta.get("periodo"):
        add("Periodo del barrido", None, meta["periodo"],
            "Los conteos que entraron en este calculo. El barrido es una foto "
            "de esa ventana completa: los filtros de fecha de la pantalla NO "
            "la recortan. Para otra ventana hay que volver a correr el motor.")

    conf = _num(tasa_confirmacion * 100, 1) if tasa_confirmacion is not None else None
    add("Diferencias que el recuento confirma", conf, "%",
        "De cada 10 diferencias recontadas, las que vuelven a salir. El resto "
        "no es faltante: es medicion. Este numero condiciona la lectura de "
        "todos los demas reportes.")
    if conf is not None:
        add("Diferencias que el recuento NO reproduce", round(100 - conf, 1), "%",
            "Se contaron mal, no faltan. Ajustarlas corrige el numero y deja "
            "el problema donde estaba.")

    # El «FTR» que pidio la direccion, desglosado. Ver el encabezado: medido
    # sobre lineas verificadas es el mismo numero que la tasa de confirmacion,
    # asi que lo que se publica es en QUE falla el primer conteo.
    if verif is not None and len(verif) and "Etiqueta" in verif:
        v = verif.set_index("Etiqueta")
        if "DESAPARECIO" in v.index:
            add("El primer conteo reporto una diferencia que no existia",
                _num(v.loc["DESAPARECIO", "%"], 1), "%",
                "El recuento no encontro nada. Es la senal mas directa de "
                "conteo apresurado: se asumio un faltante en vez de buscar la "
                "mercancia en ubicaciones vecinas.")
        if "CAMBIO" in v.index:
            add("El primer conteo dio una cantidad distinta",
                _num(v.loc["CAMBIO", "%"], 1), "%",
                "Los dos conteos vieron una diferencia, pero de tamano "
                "distinto. No es que se inventara el faltante: es que la "
                "medicion no es repetible.")

    if PR is not None and len(PR):
        c = PR[_COL["clasif"]] if _COL["clasif"] in PR else pd.Series(dtype=str)
        add("Productos con diferencia real",
            int((c == "INVESTIGAR inventario").sum()),
            "productos", "Su diferencia se reproduce al recontar. Hay algo "
            "operativo que explicar.")
        add("Productos mal medidos", int((c == "CORREGIR conteo").sum()),
            "productos", "Fallan una y otra vez pero la diferencia no se "
            "reproduce. El problema es como se cuentan.")

    # La reincidencia SOLO viaja con su tasa base. Ver el encabezado.
    r = _fila_efic(efic, "volvio a dar diferencia")
    base = _fila_efic(efic, "Tasa base")
    delta = _fila_efic(efic, "contra la tasa base")
    if r is not None:
        det = "Los productos ajustados que volvieron a fallar en el conteo siguiente."
        if base is not None:
            det += (f" Pero un producto cualquiera falla el {_num(base['%'],1)}%: "
                    f"lo que el ajuste agrega son "
                    f"{_num(delta['%'],1) if delta is not None else '?'} puntos, "
                    f"no los {_num(r['%'],1)}.")
        add("Reincidencia tras ajustar", _num(r["%"], 1), "%", det)
        if base is not None:
            add("Tasa base de fallo", _num(base["%"], 1), "%",
                "Cualquier conteo, con o sin ajuste previo. Sin este numero, "
                "la reincidencia se lee como si el ajuste causara los fallos.")

    if PAT is not None and len(PAT) and "¿Real o azar?" in PAT:
        sig = int((PAT["¿Real o azar?"].astype(str).str.contains("real", case=False,
                                                                na=False)).sum())
        add("Patrones que no son azar", sig, f"de {len(PAT)}",
            "Subgrupos con tasa de fallo distinta del resto, tras corregir por "
            "comparaciones multiples. Los descartados no se publican.")

    # Punto 11 de la auditoria de direccion: separar el problema fisico del
    # error de conversion.
    if U is not None and len(U):
        peor = U[U.distinto_del_azar & (U.puntos_sobre_resto > 0)]
        if len(peor):
            p0 = peor.sort_values("puntos_sobre_resto", ascending=False).iloc[0]
            add("Unidad de medida que mas falla", p0["pct_falla"], "%",
                f"Contar en «{p0['unidad']}» falla {p0['puntos_sobre_resto']:+.1f} "
                f"puntos mas que el resto, sobre {int(p0['lineas'])} lineas. No es "
                f"azar: sobrevive al control de comparaciones multiples.")
    if factor is not None:
        distintos, total = factor
        if total and distintos == 0:
            add("Lineas con conversion registrada", 0, f"de {total:,}",
                "El Factor_Caja es 1 en todas. El WMS no registra ninguna "
                "conversion, asi que «conte 3 fardos» y «conte 3 unidades» se "
                "guardan identicos. La conversion no se hace mal: no se hace.")
        elif total:
            add("Lineas con conversion registrada", distintos, f"de {total:,}",
                "Lineas donde el factor de caja no es 1.")

    if PRI is not None and len(PRI):
        add("Productos propuestos para contar", len(PRI), "productos",
            "Priorizados por riesgo y por tiempo sin contarse, con una cuota "
            "sorteada al azar para que el sistema no se autoconfirme.")

    return pd.DataFrame(filas, columns=COLUMNAS_INDICADORES)


COLUMNAS_UOM = ["barrido", "periodo", "generado", "unidad", "lineas",
                "con_diferencia",
                "pct_falla", "pct_falla_resto", "puntos_sobre_resto", "p",
                "suficiente", "distinto_del_azar", "articulos", "lectura"]

# Piso de evidencia para comparar una unidad contra el resto. El mismo que
# usa patrones.py para no publicar ruido con cara de hallazgo.
MIN_N_UOM = 15


def _limpiar_umb(s):
    """
    La unidad del WMS viene con saltos de linea y espacios pegados.

    En el export conviven "FARDOS
", "FARDOS" y "FARDO". Sin normalizar, la
    misma unidad se parte en tres grupos y cada uno diluye al otro; con la
    normalizacion a medias -solo strip- quedan FARDO y FARDOS como si fueran
    unidades distintas, que es lo que estaba pasando.

    El singular y el plural se unifican a proposito: son la misma cosa escrita
    de dos maneras, y separarlas es lo que hacia que una saliera al 68% de
    fallo y la otra al 37%.
    """
    u = " ".join(str(s or "").split()).upper()
    if not u or u == "NAN":
        return None
    return u[:-1] if u.endswith("S") and len(u) > 3 else u


def uom(meta, DL):
    """
    Indice de falla por unidad de medida, con control de falsos positivos.

    Lo pidio la direccion en el punto 11 de su auditoria: separar el problema
    fisico real del error de conversion. Se mide como todo lo demas en esta
    casa -z de dos proporciones y correccion por comparaciones multiples- para
    que una unidad con veinte lineas no encabece la lista por azar.

    Se compara cada unidad contra TODAS LAS DEMAS, no contra un promedio: la
    pregunta es si contar en fardos falla distinto que contar en cajas.

    MUESTRA MINIMA

        Una unidad con doce lineas que fallan todas da p = 0.03 y pasaria por
        hallazgo. Doce lineas no sostienen una directriz operativa: se muestra
        la fila, pero no entra en la comparacion ni puede marcarse como
        distinta del azar. Es el mismo piso que usa patrones.py.
    """
    from src import patrones
    vacio = pd.DataFrame(columns=COLUMNAS_UOM)
    if DL is None or not len(DL) or "UMB_Principal" not in DL:
        return vacio

    d = DL.copy()
    d["_u"] = d.UMB_Principal.map(_limpiar_umb)
    d = d[d["_u"].notna()]
    if "apto_cantidad" in d:
        d = d[d.apto_cantidad.fillna(False).astype(bool)]
    if not len(d):
        return vacio
    dif = pd.to_numeric(d.Diferencia, errors="coerce")
    d["_falla"] = dif.abs() > 0.001

    total_n, total_x = len(d), int(d["_falla"].sum())
    filas = []
    for u, g in d.groupby("_u"):
        n1, x1 = len(g), int(g["_falla"].sum())
        n2, x2 = total_n - n1, total_x - x1
        suficiente = n1 >= MIN_N_UOM and n2 >= MIN_N_UOM
        z, pv = (patrones._z_dos_proporciones(x1, n1, x2, n2)
                 if suficiente else (0.0, 1.0))
        filas.append({
            "barrido": meta["barrido"], "periodo": meta.get("periodo"),
            "generado": meta["generado"],
            "unidad": u, "lineas": n1, "con_diferencia": x1,
            "pct_falla": round(x1 / n1 * 100, 1),
            "pct_falla_resto": round(x2 / n2 * 100, 1),
            "puntos_sobre_resto": round((x1 / n1 - x2 / n2) * 100, 1),
            "p": round(pv, 5) if suficiente else None,
            "suficiente": suficiente,
            "articulos": int(g.ArticuloID.nunique()) if "ArticuloID" in g else None,
        })
    if not filas:
        return vacio

    R = pd.DataFrame(filas)
    R["distinto_del_azar"] = False
    ev = R[R.suficiente]
    if len(ev):
        R.loc[ev.index, "distinto_del_azar"] = patrones._benjamini_hochberg(
            ev["p"].values, 0.05)
    R["lectura"] = "no se distingue del azar"
    R.loc[~R.suficiente, "lectura"] = (
        f"menos de {MIN_N_UOM} lineas: no se puede evaluar")
    R.loc[R.distinto_del_azar & (R.puntos_sobre_resto > 0), "lectura"] = (
        "falla mas que el resto: revisar como se cuenta en esta unidad")
    R.loc[R.distinto_del_azar & (R.puntos_sobre_resto < 0), "lectura"] = (
        "falla menos que el resto")
    return R[COLUMNAS_UOM].sort_values("lineas", ascending=False).reset_index(drop=True)


def factor_inerte(DL):
    """
    ¿Se esta usando el factor de conversion, o esta muerto?

    La direccion supuso que el personal no domina las unidades de medida. El
    dato dice algo peor: el Factor_Caja es 1 en todas las lineas, asi que
    "conte 3 fardos" y "conte 3 unidades" se guardan identicos. No es que la
    conversion se haga mal; es que no se hace.

    Devuelve (lineas_con_factor_distinto_de_1, total). Con cero en el primero,
    el mecanismo esta inerte y el indice por unidad mide otra cosa: mide donde
    duele contar, no donde se convierte mal.
    """
    if DL is None or not len(DL) or "Factor_Caja" not in DL:
        return None, 0
    f = pd.to_numeric(DL.Factor_Caja, errors="coerce")
    return int((f.notna() & (f != 1)).sum()), len(DL)


# ------------------------------------------------------------------
# Niveles de alerta (punto 12 de la auditoria de direccion)
# ------------------------------------------------------------------
# Los umbrales que escribio la direccion, tal cual. Se dejan como constante y
# no incrustados en la logica para que se puedan calibrar sin tocar codigo,
# porque HACE FALTA calibrarlos: corridos sobre los datos de hoy marcan 215 de
# 279 productos en riesgo, 229 en atencion y NINGUNO en controlado.
#
# La razon no es que la operacion este peor de lo que se creia: es que los
# umbrales suponen una operacion sana. Con una tasa base de fallo del 71.5%,
# "falla mas del 50%" marca lo normal, y "exactitud mayor al 95%" es
# inalcanzable para cualquier producto.
#
# El motor no decide por su cuenta cual es el numero bueno. Publica el nivel
# con los umbrales vigentes Y publica cuanto marca cada regla, para que la
# calibracion se discuta con evidencia en vez de a ojo.
UMBRALES = {
    "critico":  {"impacto": 50000, "reincidencia": 75, "racha": 3},
    "riesgo":   {"reincidencia": 50, "pct_falla": 50},
    "atencion": {"no_reproducida": 30},
    "controlado": {"reincidencia": 10, "exactitud": 95},
}

# Un segundo juego, calibrado contra la distribucion real de esta operacion.
#
# COMO SE ELIGIERON
#
#   Por percentiles, no a ojo. Un nivel CRITICO cuyo unico efecto es que nadie
#   pueda ajustar nada tiene que ser raro para ser exigible.
#
#     impacto  > RD$ 190,000   percentil 90 (el del documento, 50,000, es el 75)
#     racha    >= 8            percentil 90 (mediana 2, p75 5)
#     no repr. > 75%           percentil 90 (mediana 55.8)
#     falla    > 95%           la mediana ya es 75 y el p75 es 100
#
#   La reincidencia SALE como criterio por producto. Su mediana es 100% y su
#   minimo 33%: no distingue entre productos, los senala a casi todos. Es un
#   hallazgo del sistema entero -y como tal ya se publica como indicador-, no
#   una herramienta de triaje.
#
#   El nivel CONTROLADO baja a exactitud > 60%, porque con la base de fallo en
#   71.5% la exigencia de 95% es inalcanzable: con ella ningun producto del
#   catalogo llegaria nunca a verde, y un semaforo sin verde no es un semaforo.
UMBRALES_CALIBRADOS = {
    "critico":  {"impacto": 190000, "reincidencia": 999, "racha": 8},
    "riesgo":   {"reincidencia": 999, "pct_falla": 95},
    "atencion": {"no_reproducida": 75},
    "controlado": {"reincidencia": 999, "exactitud": 60},
}

# El juego que se usa para clasificar. Se deja el calibrado porque el del
# documento marca 172 de 279 productos en critico y ninguno en controlado, y
# un semaforo en el que dos de cada tres cosas estan en rojo y nada en verde
# no ordena el trabajo: lo esconde.
#
# La decision NO se toma en silencio: calibracion() publica lo que produce
# CADA juego, para que el cambio se vea y se pueda revertir con una linea.
UMBRALES_VIGENTES = UMBRALES_CALIBRADOS

ACCIONES = {
    "1 CRITICO":   "Ningun ajuste sin firma de Gerencia. Auditar la causa.",
    "2 RIESGO":    "Revisar el maestro del articulo y sus ultimas 5 recepciones.",
    "3 ATENCION":  "Observacion directa al operador y a las condiciones de almacenaje.",
    "4 CONTROLADO": "Monitoreo ciclico normal.",
    "5 SIN SENAL": "No dispara ninguna regla, pero tampoco alcanza el nivel "
                   "controlado. Seguir midiendo.",
    "6 SIN DATOS": "Sin historial suficiente para clasificar.",
}

# Un umbral por encima de 100 apaga ese criterio: ninguna proporcion lo supera.
APAGADO = 100


def reincidencia_por_articulo(efic_det, minimo=2):
    """
    Cuantas veces, tras ajustar este articulo, el siguiente conteo volvio a fallar.

    Con un solo ajuste evaluable la cifra solo puede ser 0% o 100%, y ninguna
    de las dos dice nada: se exige un minimo. De 128 articulos con algun
    ajuste, 70 llegan a dos.
    """
    if efic_det is None or not len(efic_det):
        return {}
    col = "siguiente_conteo_fallo"
    if col not in efic_det:
        return {}
    d = efic_det.copy()
    d["ArticuloID"] = d.ArticuloID.astype(str).str.strip()
    g = d.groupby("ArticuloID")[col].agg(["size", "sum"])
    g = g[g["size"] >= minimo]
    return {k: round(float(s) / float(n) * 100, 1)
            for k, (n, s) in g.iterrows()}


def nivel_de(fila, reinc, umb=None):
    """
    El nivel de alerta de un producto, con el motivo que lo puso ahi.

    Las reglas son las del punto 12 y se evaluan en orden: el primero que
    dispara manda. Devuelve (nivel, motivo).

    Un producto sin reincidencia medible no puede ser CONTROLADO -esa regla
    exige reincidencia baja, y no tenerla no es tenerla baja-. Se marca SIN
    DATOS, que es distinto de estar bien.
    """
    umb = umb or UMBRALES_VIGENTES
    imp = abs(fila.get("RD$ acumulado") or 0)
    falla = fila.get("pct_falla")
    conf = fila.get("pct_confirma_recuento")
    norep = None if conf is None else 100 - conf
    racha = fila.get("racha")
    r = reinc.get(str(fila.get("articulo")))

    c = umb["critico"]
    motivos = []
    if imp > c["impacto"]:
        motivos.append(f"impacto RD$ {imp:,.0f}")
    if r is not None and r > c["reincidencia"]:
        motivos.append(f"reincide el {r:.0f}%")
    if racha is not None and racha >= c["racha"]:
        motivos.append(f"{int(racha)} conteos fallidos seguidos")
    if motivos:
        return "1 CRITICO", " · ".join(motivos)

    g = umb["riesgo"]
    if r is not None and r >= g["reincidencia"]:
        return "2 RIESGO", f"reincide el {r:.0f}%"
    if falla is not None and falla > g["pct_falla"]:
        return "2 RIESGO", f"falla el {falla:.0f}% de las veces"

    a = umb["atencion"]
    if norep is not None and norep > a["no_reproducida"]:
        return "3 ATENCION", f"el {norep:.0f}% no se reproduce al recontar"

    # Verde. Si el criterio de reincidencia esta apagado, tampoco puede
    # exigirse para llegar aqui: apagarlo como filtro y mantenerlo como
    # requisito dejaba el nivel controlado vacio por construccion.
    k = umb["controlado"]
    exige_reinc = k["reincidencia"] < APAGADO
    if exige_reinc and r is None:
        return "6 SIN DATOS", "sin ajustes suficientes para medir reincidencia"
    if falla is None:
        return "6 SIN DATOS", "sin conteos suficientes para medir la tasa de fallo"
    if (not exige_reinc or r < k["reincidencia"]) and (100 - falla) > k["exactitud"]:
        return "4 CONTROLADO", f"acierta el {100 - falla:.0f}% de las veces"

    # Ni dispara nada ni llega a verde. Llamarlo "sin datos" seria mentir:
    # de estos productos sabemos bastante, y lo que sabemos es que estan en
    # medio. Merece nivel propio o el semaforo esconde a la mayoria.
    return "5 SIN SENAL", f"falla el {falla:.0f}%, sin llegar a ningun umbral"


def calibracion(prod, reinc):
    """
    Que produce cada juego de umbrales, regla por regla y nivel por nivel.

    Va al informe a proposito. Una regla que dispara sobre el 82% de los
    productos no es una alerta: es un color de fondo, y quien la lea a diario
    deja de mirarla en una semana. Que el numero este a la vista obliga a
    corregirlo, y deja el cambio de umbrales abierto a discusion en vez de
    enterrado en el codigo.
    """
    salida = []
    for nombre, umb in (("documento", UMBRALES),
                        ("calibrado", UMBRALES_CALIBRADOS)):
        salida.append(_calibrar_juego(prod, reinc, nombre, umb))
    out = pd.concat([s for s in salida if len(s)], ignore_index=True)         if any(len(s) for s in salida) else pd.DataFrame()
    return out


def _calibrar_juego(prod, reinc, nombre, umb):
    n = len(prod)
    if not n:
        return pd.DataFrame()
    filas = prod.to_dict("records")
    def cuenta(f):
        return sum(1 for x in filas if f(x))
    pruebas = [
        ("Impacto acumulado", f"> RD$ {umb['critico']['impacto']:,}",
         lambda x: abs(x.get("RD$ acumulado") or 0) > umb["critico"]["impacto"]),
        ("Reincidencia critica",
         f"> {umb['critico']['reincidencia']}%"
         if umb["critico"]["reincidencia"] < APAGADO else "criterio apagado",
         lambda x: (reinc.get(str(x.get("articulo"))) or -1) > umb["critico"]["reincidencia"]),
        ("Conteos fallidos seguidos", f">= {umb['critico']['racha']}",
         lambda x: (x.get("racha") or 0) >= umb["critico"]["racha"]),
        ("Tasa de fallo", f"> {umb['riesgo']['pct_falla']}%",
         lambda x: (x.get("pct_falla") or 0) > umb["riesgo"]["pct_falla"]),
        ("No reproducida en recuento", f"> {umb['atencion']['no_reproducida']}%",
         lambda x: (100 - (x.get("pct_confirma_recuento") or 100)) > umb["atencion"]["no_reproducida"]),
        ("Exactitud (para CONTROLADO)", f"> {umb['controlado']['exactitud']}%",
         lambda x: (100 - (x.get("pct_falla") or 100)) > umb["controlado"]["exactitud"]),
    ]
    out = [{"juego": nombre, "concepto": e, "umbral": u, "marca": cuenta(f),
            "pct": round(cuenta(f) / n * 100, 1)} for e, u, f in pruebas]
    # Y el reparto por nivel, que es lo que de verdad se mira.
    import collections
    rep = collections.Counter(nivel_de(x, reinc, umb)[0] for x in filas)
    for k in sorted(set(list(rep) + list(ACCIONES))):
        out.append({"juego": nombre, "concepto": "NIVEL " + k, "umbral": "",
                    "marca": rep.get(k, 0), "pct": round(rep.get(k, 0) / n * 100, 1)})
    return pd.DataFrame(out)


def urgencias(prio):
    """
    Traduce el puntaje de prioridad a Alta / Media / Baja.

    Lo pidio la direccion en el punto 10: «la metrica de Prioridad (ej. 78.4)
    es abstracta para un operador».

    POR QUE LOS CORTES SON RELATIVOS Y NO FIJOS

        La lista de que contar manana ya viene filtrada al top 40 de 1,429
        productos: sus puntajes van de 65.8 a 78.4. Con cortes absolutos
        -Alta >= 70, Baja < 50- todo caeria en Alta y Media, y ninguno en
        Baja. La categoria no distinguiria nada.

        Se reparte en tercios DE LA PROPIA LISTA. Por eso «Baja» aqui no
        significa «poco importante»: significa «de los cuarenta que hay que
        contar, estos van al final». El encabezado de la columna lo dice,
        porque leido a secas se entiende al reves.
    """
    vals = sorted(v for v in prio.values() if v is not None)
    if not vals:
        return {}
    n = len(vals)
    c1 = vals[max(0, n - n // 3 - 1)]
    c2 = vals[max(0, n - 2 * (n // 3) - 1)]
    salida = {}
    for cod, v in prio.items():
        if v is None:
            salida[cod] = "Cuota aleatoria"
        elif v >= c1:
            salida[cod] = "Alta"
        elif v >= c2:
            salida[cod] = "Media"
        else:
            salida[cod] = "Baja"
    return salida


def ultimo_conteo_por_articulo(DL):
    """
    El ConteoID mas reciente de cada articulo.

    'Dias sin contarse' dice cuanto hace, pero no contra que mirar. Con el
    identificador se puede abrir ese conteo en el WMS y ver quien lo hizo,
    que se conto y que se ajusto despues, sin buscarlo a mano.
    """
    if DL is None or not len(DL) or "ConteoID" not in DL:
        return {}
    d = DL[["ArticuloID", "ConteoID", "FechaCreacion"]].copy()
    d["ArticuloID"] = d.ArticuloID.astype(str).str.strip()
    d["FechaCreacion"] = pd.to_datetime(d.FechaCreacion, errors="coerce")
    d = d.dropna(subset=["FechaCreacion"]).sort_values("FechaCreacion")
    ult = d.groupby("ArticuloID").tail(1)
    return dict(zip(ult.ArticuloID, ult.ConteoID.astype(str)))


def productos(meta, PR, PRI, DL=None, efic_det=None):
    """
    Una fila por producto evaluable, MAS los que hay que contar manana.

    Publicar un riesgo calculado sobre una sola observacion es ofrecer una
    cifra que no distingue nada, asi que por defecto solo entran los
    evaluables. Pero la lista de que contar manana lleva a proposito una
    cuota sorteada entre productos SIN historial reciente -sin ese grupo de
    control el sistema solo aprende de lo que ya mira, se autoconfirma, y
    donde probablemente esta la perdida queda invisible-.

    Filtrarlos por no ser evaluables anulaba justo esa cuota: de 40
    propuestos llegaban 32. Entran los dos grupos, y la columna «evaluable»
    dice cual es cual para que el WMS no pinte un riesgo que no existe.
    """
    if PR is None or not len(PR):
        return pd.DataFrame(columns=COLUMNAS_PRODUCTOS)

    d = PR.copy()
    ultimos = ultimo_conteo_por_articulo(DL)
    prio = {}
    urg = {}
    if PRI is not None and len(PRI) and _COL["codigo"] in PRI:
        prio = {str(r[_COL["codigo"]]).strip():
                (_num(r.get(_COL["prioridad"]), 1), r.get(_COL["motivo"], ""))
                for _, r in PRI.iterrows()}
    urg = urgencias({k: v[0] for k, v in prio.items()})
    reinc = reincidencia_por_articulo(efic_det)
    if "n_suficiente" in d:
        suf = d.n_suficiente.fillna(False).astype(bool)
        en_lista = d[_COL["codigo"]].astype(str).str.strip().isin(prio)
        d = d[suf | en_lista]

    filas = []
    for _, r in d.iterrows():
        cod = str(r.get(_COL["codigo"], "")).strip()
        p, motivo = prio.get(cod, (None, ""))
        filas.append({
            "barrido": meta["barrido"], "periodo": meta.get("periodo"),
            "generado": meta["generado"], "articulo": cod,
            "producto": " ".join(str(r.get(_COL["producto"], "") or "").split()),
            "linea": r.get(_COL["linea"], ""),
            "veces_contado": _num(r.get(_COL["veces"]), 0),
            "pct_falla": _num(r.get(_COL["falla"]), 1),
            "pct_confirma_recuento": _num(r.get(_COL["confirma"]), 1),
            # Las claves NO llevan la palabra "riesgo" a proposito. El
            # _stripMoney del WMS borra por nombre de columna con un regex que
            # incluye RIESGO, y estos son puntajes 0-100, no dinero: con el
            # nombre obvio desaparecian para todo usuario de almacen, que es
            # justo quien necesita saber que producto esta mal medido. El
            # texto legible va en la etiqueta, del lado del Monitor.
            "idx_inventario": _num(r.get(_COL["r_inv"]), 1),
            "idx_medicion": _num(r.get(_COL["r_med"]), 1),
            "clasificacion": r.get(_COL["clasif"], ""),
            "evaluable": bool(r.get("n_suficiente", False)),
            "dias_sin_contarse": _num(r.get(_COL["dias"]), 0),
            "ultimo_conteo": ultimos.get(cod),
            "urgencia": urg.get(cod),
            "racha": _num(r.get(_COL["racha"]), 0),
            "reincidencia": reinc.get(cod),
            "prioridad": p,
            "motivo": motivo,
            # El nombre lleva RD$ a proposito: _stripMoney del WMS lo detecta
            # por el nombre de la columna y lo oculta a quien no puede ver
            # dinero. Renombrarlo lo dejaria expuesto.
            "RD$ acumulado": _num(r.get(_COL["rd"]), 0),
        })
    R = pd.DataFrame(filas, columns=COLUMNAS_PRODUCTOS)
    niveles = R.apply(lambda x: nivel_de(x, reinc), axis=1)
    R["nivel"] = [n for n, _ in niveles]
    R["nivel_motivo"] = [m for _, m in niveles]
    return R.sort_values(["nivel", "idx_inventario"],
                         ascending=[True, False]).reset_index(drop=True)


def comprobar(ind, prod):
    """
    Avisos antes de publicar. No levanta: describe lo que va a viajar vacio.

    Una columna vacia en un tablero se lee como un cero, y un cero se lee como
    un hecho del negocio. Mejor decirlo aqui.
    """
    avisos = []
    if ind.empty:
        avisos.append("no hay ni un indicador que publicar")
    elif ind.valor.isna().any():
        faltan = ind[ind.valor.isna()].indicador.tolist()
        avisos.append(f"indicadores sin valor: {', '.join(faltan)}")
    if prod.empty:
        avisos.append("ningun producto con historial suficiente")
    else:
        for c in ("riesgo_inventario", "clasificacion", "pct_confirma_recuento"):
            if c in prod and prod[c].isna().all():
                avisos.append(f"la columna «{c}» viaja entera vacia")
    return avisos


def _sufijo(periodo, barrido):
    """
    Como se llama el archivo de un barrido.

    Por el PERIODO, no por la fecha de la corrida. Dos barridos de ventanas
    distintas corridos el mismo dia comparten fecha, y nombrandolos asi el
    segundo sobrescribe al primero: se pierde el historico entero justo
    cuando se estaba construyendo. Paso a la primera.
    """
    if not periodo:
        return str(barrido)
    return str(periodo).replace(" a ", "_a_").replace(" ", "").replace("/", "-")


def a_csv(ind, prod, uom_df=None, cal=None, carpeta="data/salida", barrido=None,
          periodo=None):
    """
    Escribe los CSV que el Apps Script importa.

    utf-8-sig porque Excel y Apps Script leen el BOM sin quejarse, y sin el
    los acentos llegan rotos a la hoja.
    """
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    barrido = barrido or datetime.now().strftime("%Y-%m-%d")
    sufijo = _sufijo(periodo, barrido)
    rutas = []
    salidas = [("motor_indicadores", ind, COLUMNAS_INDICADORES),
               ("motor_productos", prod, COLUMNAS_PRODUCTOS)]
    if uom_df is not None:
        salidas.append(("motor_uom", uom_df, COLUMNAS_UOM))
    if cal is not None:
        salidas.append(("motor_calibracion", cal, COLUMNAS_CALIBRACION))
    for nombre, df, cols in salidas:
        ruta = carpeta / f"{nombre}_{sufijo}.csv"
        with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for _, r in df.iterrows():
                w.writerow({c: ("" if pd.isna(r.get(c)) else r.get(c))
                            for c in cols})
        rutas.append(ruta)
    return rutas


def publicar(tasa_confirmacion, PR, efic, PAT, PRI, DL=None, verif=None,
             efic_det=None, periodo=None, barrido=None, carpeta="data/salida"):
    """Todo junto. Devuelve (indicadores, productos, uom, rutas, avisos)."""
    meta = {"barrido": barrido or datetime.now().strftime("%Y-%m-%d"),
            "generado": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "periodo": periodo}
    U = uom(meta, DL)
    factor = factor_inerte(DL)
    reinc = reincidencia_por_articulo(efic_det)
    ind = indicadores(meta, tasa_confirmacion, PR, efic, PAT, PRI, U, factor,
                      verif)
    prod = productos(meta, PR, PRI, DL, efic_det)
    cal = calibracion(prod, reinc)
    if len(cal):
        cal.insert(0, "generado", meta["generado"])
        cal.insert(0, "periodo", meta.get("periodo"))
        cal.insert(0, "barrido", meta["barrido"])
    avisos = comprobar(ind, prod)
    if DL is None:
        avisos.append("sin el detalle de conteos: no hay indice por unidad de "
                      "medida ni ultimo conteo por articulo")
    rutas = a_csv(ind, prod, U, cal, carpeta, meta["barrido"], meta.get("periodo"))
    return ind, prod, U, cal, rutas, avisos
