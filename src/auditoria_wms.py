# -*- coding: utf-8 -*-
"""
auditoria_wms.py - Auditoria de comportamiento en el origen del dato.

QUE BUSCA

    Si una diferencia se explica por "error de conteo" o "captura poco fiable",
    la causa no esta en el almacen: esta en como se registro. Este modulo cruza
    el veredicto del motor con quien hizo el conteo, en que turno y en que
    almacen, y senala donde la asociacion no se explica por azar.

QUE NO HACE, Y POR QUE IMPORTA

    No dice que nadie sea responsable. Dice que una combinacion merece
    revisarse. La diferencia no es diplomatica, es tecnica: un operador al que
    se le asignan los productos mas dificiles va a salir peor en cualquier
    conteo, y eso es un sesgo de asignacion, no de desempeno. El modulo mide
    asociacion; la causa hay que ir a buscarla.

    Por eso todo el vocabulario de salida es "requiere revision" y nunca
    "responsable de". Es la misma disciplina de redactor.py, aplicada al caso
    en que equivocarse le cuesta a una persona y no a una cifra.

LOS CUATRO GUARDARRAILES

    0. EL CONFUSOR, que en estos datos resulto ser el decisivo. Cada operador
       trabaja practicamente un solo almacen: el operador A el 202, el operador B el 203,
       el operador C el 101. Comparar operadores ES comparar almacenes, y las tres
       senales significativas que salen con nombre propio dicen en realidad lo
       que dice el 202 -el almacen que nunca se ha contado-. Se detecta y se
       marca; ver marcar_confusion().

    1. MUESTRA MINIMA. Con seis conteos, una tasa de fallo del 50% no
       distingue nada. Por debajo de MIN_N el operador se perfila pero se
       marca como no evaluable, y no entra en las comparaciones.

    2. COMPARACIONES MULTIPLES. Ocho operadores por tres metricas son
       veinticuatro pruebas: a 5% de significancia se esperan mas de una
       "senal" solo por azar. Se controla la tasa de falsos descubrimientos
       con Benjamini-Hochberg, la misma funcion que ya usa patrones.py.

    3. USUARIOS HUERFANOS. Hay conteos asignados a IDs que no estan en el
       maestro de usuarios. Un merge normal los convierte en nulos y el
       informe perfila solo a una parte de la gente sin decirlo. Se cuentan y
       se reportan antes que cualquier resultado.

SOBRE EL ESCANER DE RADIOFRECUENCIA

    El export no trae telemetria del escaner: no hay campo que diga si una
    linea se capturo leyendo el codigo o tecleandola a mano, ni cuantas
    lecturas fallidas hubo. Sin ese dato, atribuir un fallo al uso del escaner
    seria una conjetura vestida de metrica.

    Lo que si se puede medir hoy queda implementado: cancelaciones por
    incumplimiento, conteos que terminan en ajuste, y asociacion con las
    causas de captura. Para llegar al escaner haria falta que el WMS exporte,
    por linea, el metodo de captura y el conteo de lecturas fallidas. Esta
    dicho aqui para que se pida, no para que se simule.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import patrones

MIN_N = getattr(config, "MIN_N_SUBGRUPO", 20)
ALFA = getattr(config, "ALFA_FDR", 0.05)

ESTADOS_INCUMPLIMIENTO = ("Cancelado - No Cumplimiento",)
ESTADOS_CON_AJUSTE = ("Cerrado con Ajuste",)
CAUSAS_DE_CAPTURA = ("Error de conteo", "Snapshot poco fiable",
                     "Captura poco fiable", "Problema del sistema")

TURNOS = [(0, 6, "Madrugada"), (6, 12, "Manana"),
          (12, 18, "Tarde"), (18, 24, "Noche")]

COLUMNAS_SENAL = ["dimension", "valor", "metrica", "n", "casos", "tasa",
                  "tasa_resto", "diferencia_pp", "z", "p", "significativo",
                  "lectura"]


def turno_de(hora):
    """El turno de una hora del dia. Sale de FechaCreacion, que trae hora."""
    if pd.isna(hora):
        return None
    h = int(hora)
    for ini, fin, nombre in TURNOS:
        if ini <= h < fin:
            return nombre
    return None


# ------------------------------------------------------------------
# GUARDARRAIL 3: los usuarios que no existen en el maestro
# ------------------------------------------------------------------
def preparar(H, U=None, causas=None, detalle=None):
    """
    Arma la tabla de analisis sin perder una sola fila.

    Se usa merge left y se rellena el nombre desconocido con una etiqueta
    explicita en vez de dejarlo nulo. Un nulo se filtra solo en el groupby
    siguiente y el informe sale perfilando a media plantilla.

    Devuelve (tabla, avisos).
    """
    avisos = []
    d = H.copy()
    d["UsuarioAsignado"] = d.get("UsuarioAsignado").astype(str).str.strip()

    f = pd.to_datetime(d.get("FechaCreacion"), errors="coerce")
    d["turno"] = f.dt.hour.map(turno_de)
    d["fecha"] = f
    cierre = pd.to_datetime(d.get("FechaCierre"), errors="coerce")
    d["horas_hasta_cierre"] = (cierre - f).dt.total_seconds() / 3600

    d["operador"] = d.UsuarioAsignado
    if U is not None and len(U):
        u = U.copy()
        u["UsuarioID"] = u.UsuarioID.astype(str).str.strip()
        conocidos = dict(zip(u.UsuarioID, u.NombreCompleto))
        roles = dict(zip(u.UsuarioID, u.get("Rol")))
        huerfanos = sorted(set(d.UsuarioAsignado) - set(conocidos) - {"nan", ""})
        if huerfanos:
            n = int(d.UsuarioAsignado.isin(huerfanos).sum())
            avisos.append(
                f"{len(huerfanos)} usuarios asignados no estan en el maestro "
                f"({', '.join(huerfanos)}), con {n} conteos entre todos. "
                f"Se perfilan igual, etiquetados como «ID sin maestro».")
        d["operador"] = d.UsuarioAsignado.map(
            lambda x: conocidos.get(x, f"ID sin maestro ({x})"))
        d["rol"] = d.UsuarioAsignado.map(lambda x: roles.get(x))

    d["incumplimiento"] = d.get("Estado").isin(ESTADOS_INCUMPLIMIENTO)
    d["con_ajuste"] = d.get("Estado").isin(ESTADOS_CON_AJUSTE)

    # Asociacion con las causas de captura, si el barrido las aporto.
    d["causa_de_captura"] = False
    if causas is not None and len(causas) and detalle is not None and len(detalle):
        col = "Causa probable" if "Causa probable" in causas else "causa"
        marcados = set(causas[causas[col].isin(CAUSAS_DE_CAPTURA)]
                       .get("Codigo", causas.get("articulo")).astype(str).str.strip())
        det = detalle.copy()
        det["ArticuloID"] = det.ArticuloID.astype(str).str.strip()
        conteos = set(det[det.ArticuloID.isin(marcados)].ConteoID.astype(str))
        d["causa_de_captura"] = d.ConteoID.astype(str).isin(conteos)
        if not conteos:
            avisos.append("ningun conteo quedo asociado a una causa de captura; "
                          "la metrica correspondiente no dira nada")
    else:
        avisos.append("sin tabla de causas: solo se evalua cancelacion y ajuste")

    return d, avisos


def perfil(d, dimension="operador"):
    """Descriptivo por operador o turno. Sin inferencia todavia."""
    g = (d.groupby(dimension)
         .agg(conteos=("ConteoID", "size"),
              incumplimientos=("incumplimiento", "sum"),
              con_ajuste=("con_ajuste", "sum"),
              causa_captura=("causa_de_captura", "sum"),
              horas_medianas=("horas_hasta_cierre", "median"))
         .reset_index())
    for c, base in (("incumplimientos", "conteos"), ("con_ajuste", "conteos"),
                    ("causa_captura", "conteos")):
        g[f"tasa_{c}"] = (g[c] / g[base]).round(4)
    g["evaluable"] = g.conteos >= MIN_N
    return g.sort_values("conteos", ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------
# GUARDARRAILES 1 y 2: muestra minima y comparaciones multiples
# ------------------------------------------------------------------
def auditar(d, dimensiones=("operador", "turno"),
            metricas=("incumplimiento", "con_ajuste", "causa_de_captura"),
            min_n=MIN_N, alfa=ALFA):
    """
    Compara cada valor contra el resto y devuelve solo lo que resiste el azar.

    Cada prueba es una z de dos proporciones -el grupo contra todos los demas-
    y el conjunto pasa por Benjamini-Hochberg. Sin ese control, veinticuatro
    comparaciones al 5% producen mas de un hallazgo falso por construccion, y
    ese hallazgo llevaria el nombre de una persona.
    """
    filas = []
    for dim in dimensiones:
        if dim not in d.columns:
            continue
        for met in metricas:
            if met not in d.columns:
                continue
            total_x = int(d[met].sum())
            total_n = len(d)
            for valor, g in d.groupby(dim):
                n1, x1 = len(g), int(g[met].sum())
                if n1 < min_n:
                    continue
                n2, x2 = total_n - n1, total_x - x1
                if n2 < min_n:
                    continue
                z, p = patrones._z_dos_proporciones(x1, n1, x2, n2)
                filas.append({
                    "dimension": dim, "valor": valor, "metrica": met,
                    "n": n1, "casos": x1, "tasa": round(x1 / n1, 4),
                    "tasa_resto": round(x2 / n2, 4),
                    "diferencia_pp": round((x1 / n1 - x2 / n2) * 100, 1),
                    "z": round(z, 2), "p": round(p, 5)})

    if not filas:
        return pd.DataFrame(columns=COLUMNAS_SENAL)
    R = pd.DataFrame(filas)
    R["significativo"] = patrones._benjamini_hochberg(R["p"].values, alfa)

    # El vocabulario es parte del guardarrail: describe la asociacion, no
    # atribuye la causa.
    R["lectura"] = "no se distingue del azar"
    R.loc[R.significativo & (R.diferencia_pp > 0), "lectura"] = (
        "por encima del resto: requiere revision")
    R.loc[R.significativo & (R.diferencia_pp < 0), "lectura"] = (
        "por debajo del resto: sin senal de riesgo")
    return R.sort_values(["significativo", "diferencia_pp"],
                         ascending=[False, False])[COLUMNAS_SENAL].reset_index(drop=True)


UMBRAL_CONFUSION = 0.80


def marcar_confusion(senales, d, dimension="operador", umbral=UMBRAL_CONFUSION):
    """
    GUARDARRAIL 4: separar al operador del almacen que le toca.

    En estos datos cada operador trabaja practicamente un solo almacen -el operador A
    el 202, el operador B el 203, el operador C el 101-. Cuando eso pasa, la comparacion
    entre operadores y la comparacion entre almacenes son la MISMA
    comparacion, y no hay forma de saber cual de las dos produjo la senal.

    El resultado sin esta marca es completo, significativo y equivocado: dice
    con nombre y apellido lo que en realidad dice el 202, que es el almacen que
    nunca se ha contado. Es el mismo modo de fallo que el resto del motor
    persigue, con la diferencia de que aqui el falso positivo lleva el nombre
    de una persona.

    No se descarta la senal: se marca como no atribuible y se dice con que
    esta confundida. Descartarla escondería un problema real del 202.
    """
    if senales is None or senales.empty or "AlmacenID" not in d.columns:
        return senales
    mezcla = pd.crosstab(d[dimension], d.AlmacenID, normalize="index")
    if mezcla.empty:
        return senales
    dominante = mezcla.max(axis=1)
    cual = mezcla.idxmax(axis=1)

    s = senales.copy()
    s["confundido_con"] = None
    s["concentracion"] = None
    for i, r in s.iterrows():
        if r["dimension"] != dimension or r["valor"] not in dominante.index:
            continue
        conc = float(dominante[r["valor"]])
        s.at[i, "concentracion"] = round(conc, 3)
        if conc >= umbral:
            s.at[i, "confundido_con"] = f"almacen {cual[r['valor']]}"
            if r["significativo"] and r["diferencia_pp"] > 0:
                s.at[i, "lectura"] = (
                    f"por encima del resto, pero el {conc:.0%} de sus conteos "
                    f"son del almacen {cual[r['valor']]}: no se puede separar "
                    f"al operador del almacen")
    return s


def confusion_por_almacen(d, dimension="operador"):
    """
    Cuanto de la diferencia entre operadores puede ser el almacen que les toca.

    No corrige el resultado: lo expone. Si un operador concentra el almacen mas
    problematico, su tasa dice mas del almacen que de el. Sin esta tabla al
    lado, la comparacion entre personas no se puede leer honestamente.
    """
    if "AlmacenID" not in d.columns:
        return pd.DataFrame()
    t = pd.crosstab(d[dimension], d.AlmacenID, normalize="index").round(3)
    t.columns = [f"almacen_{c}" for c in t.columns]
    return t.reset_index()


def reporte(H, U=None, causas=None, detalle=None, min_n=MIN_N):
    """Todo junto: avisos primero, descriptivo, senales y el confusor."""
    d, avisos = preparar(H, U, causas, detalle)
    senales = marcar_confusion(auditar(d, min_n=min_n), d)
    if len(senales) and "confundido_con" in senales:
        conf = senales[senales.significativo & senales.confundido_con.notna()
                       & (senales.diferencia_pp > 0)]
        if len(conf):
            avisos.append(
                f"{len(conf)} senal(es) por encima del resto no se pueden "
                f"atribuir al operador: cada uno trabaja practicamente un solo "
                f"almacen, asi que comparar operadores es comparar almacenes.")
    return {
        "avisos": avisos,
        "perfil_operador": perfil(d, "operador"),
        "perfil_turno": perfil(d, "turno"),
        "senales": senales,
        "mezcla_por_almacen": confusion_por_almacen(d),
        "min_n": min_n,
        "sin_telemetria_escaner": (
            "El export no trae metodo de captura ni lecturas fallidas por "
            "linea. La asociacion con el uso del escaner no se puede medir "
            "con este dato; para habilitarla el WMS tendria que exportar, por "
            "linea de conteo, si se leyo el codigo o se tecleo."),
    }
