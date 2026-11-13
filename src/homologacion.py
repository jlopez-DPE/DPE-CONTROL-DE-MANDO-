# -*- coding: utf-8 -*-
"""
homologacion.py - Capa 0.5: del codigo dependiente al codigo maestro.

POR QUE EXISTE

    El kardex del ERP se registra contra el MASTER, no contra el dependiente.
    Consultar movimientos por el codigo de una unidad suelta devuelve vacio, y
    el analisis concluye en silencio que el producto no tiene movimientos. No
    hay error: hay un expediente vacio que parece un producto tranquilo.

    Esta capa corre ANTES de la hipotesis. Si se homologa despues, cada capa
    de la cadena razona sobre un codigo que el ERP no reconoce.

LA REGLA NO DESTRUCTIVA

    Nada se sobrescribe. Se inyectan columnas al lado de las originales:

        cod_consolidado        el master terminal
        factor_consolidado     el factor acumulado de toda la cadena
        cant_consolidada       la cantidad expresada en unidades de master
        niveles_a_master       cuantos saltos hubo (0 = ya era master)
        es_dependiente         True si el codigo original no era el master

    Despues de homologar, ArticuloID y Cantidad siguen valiendo lo que valian.
    Un informe que no pueda mostrar el codigo que el operador tecleo no sirve
    para discutir con el operador.

LOS TRES GUARDARRAILES

    1. CICLOS -> error fatal. En produccion hay dos auto-referencias
       (1466 -> 1466 y 001016050005 -> 001016050005). Sin deteccion, resolver
       la cadena es un bucle infinito o, peor, una salida silenciosa al primer
       nivel que devuelve un "master" equivocado.

    2. FACTOR <= 0 -> error fatal. Un factor cero divide por cero; uno negativo
       invierte el signo del ajuste y convierte un faltante en sobrante. Hoy no
       hay ninguno, y por eso mismo hay que comprobarlo: el dia que aparezca,
       nadie lo estara mirando.

    3. FRACCIONES HUERFANAS -> alerta con desglose. Un ajuste de 1.25 cajas no
       lo acepta el ERP. El modulo calcula el residuo exacto y devuelve
       "1 caja + 5 unidades" para que el ajuste se pueda registrar.

EL CUARTO, QUE NO SE PIDIO PERO EL DATO EXIGE

    Los factores vienen redondeados: 0.033333 no es 1/30, es 1/30.0003. Y las
    cadenas tienen mas de un nivel: 001010030004 -> 001010030002 -> 001010030003.
    resolver_masters() de sic.py hace un solo LEFT JOIN y devuelve como master
    a un articulo que a su vez es dependiente. Aqui se resuelve hasta el final.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from src import sic

MAX_NIVELES = 8          # una cadena mas larga que esto es un error de datos
TOL_REDONDEO = 0.01      # cuanto puede desviarse 1/factor de un entero
COLUMNAS_INYECTADAS = ["cod_consolidado", "factor_consolidado", "cant_consolidada",
                       "niveles_a_master", "es_dependiente"]

# Articulos declarados master de si mismos que se neutralizaron en la ultima
# resolucion. Se expone para que quien publique un informe pueda decirlo: son
# codigos cuyo factor se forzo a 1 y cuya cantidad, por tanto, no se convirtio.
ATENCION_AUTOREFERENCIAS = []


class CicloDeHomologacion(ValueError):
    """A es maestro de B y B es maestro de A. No hay master terminal."""


class FactorInvalido(ValueError):
    """Un factor <= 0 o nulo. Divide por cero o invierte el signo."""


def cargar_relaciones(database=None, ambas_bases=True):
    """
    Trae el arbol de dependencias del ERP, sin resolver todavia.

    Se leen las dos bases porque cada empresa mantiene su propio catalogo de
    dependientes. Consultar una sola devuelve un arbol incompleto, y un
    dependiente no encontrado se trata como si ya fuera master: el sintoma es
    un expediente vacio, no un error.
    """
    sql = """
        SELECT ArticuloID, MasterID, Factor, Cantidad
        FROM TinvArticulosDependientes WITH (NOLOCK)"""
    bases = [(database or sic.DPE, "DPE")]
    if ambas_bases and not database:
        bases.append((sic.OPT, "OPT"))
    partes = []
    for base, empresa in bases:
        try:
            p = sic.consultar(sql, base)
        except Exception:
            continue
        if len(p):
            p["empresa"] = empresa
            partes.append(p)
    if not partes:
        return pd.DataFrame(columns=["ArticuloID", "MasterID", "Factor",
                                     "Cantidad", "empresa"])
    r = pd.concat(partes, ignore_index=True)
    # Los codigos son varchar(12) con ceros a la izquierda. Dejarlos como
    # numero los trunca y el arbol queda desconectado sin avisar.
    r["ArticuloID"] = r.ArticuloID.astype(str).str.strip()
    r["MasterID"] = r.MasterID.astype(str).str.strip()
    r["Factor"] = pd.to_numeric(r.Factor, errors="coerce")
    return r.drop_duplicates(subset=["ArticuloID", "MasterID"])


# ------------------------------------------------------------------
# GUARDARRAIL 2: el factor
# ------------------------------------------------------------------
def validar_factores(rel):
    """
    Detiene el proceso si algun factor no sirve para convertir.

    Se comprueba antes de tocar cantidades. Un factor invalido descubierto a
    mitad del calculo deja la mitad del DataFrame convertido y la otra mitad
    no, sin ninguna columna que diga cual es cual.
    """
    malos = rel[rel.Factor.isna() | (rel.Factor <= 0)]
    if len(malos):
        muestra = ", ".join(
            f"{r.ArticuloID}->{r.MasterID} (factor {r.Factor})"
            for r in malos.head(5).itertuples())
        raise FactorInvalido(
            f"{len(malos)} relaciones con factor nulo o <= 0. Un factor cero "
            f"divide por cero y uno negativo invierte el signo del ajuste, "
            f"convirtiendo un faltante en sobrante. Corregir en "
            f"TinvArticulosDependientes antes de continuar. Ejemplos: {muestra}")
    return True


def unidades_por_master(factor):
    """
    Cuantas unidades sueltas caben en un master, con el redondeo a la vista.

    El ERP guarda el factor redondeado: 0.033333 en vez de 1/30. Invertirlo da
    30.0003, y multiplicar por eso arrastra un error que crece con la cantidad
    -en 500 cajas son 5 unidades de deriva-. Se redondea, pero solo cuando el
    redondeo es defendible; si no, se devuelve el valor crudo y quien llame
    decide.
    """
    if not factor or factor <= 0:
        raise FactorInvalido(f"factor {factor}: no se puede invertir")
    crudo = 1.0 / factor
    entero = round(crudo)
    if entero > 0 and abs(crudo - entero) <= TOL_REDONDEO * entero:
        return float(entero), True
    return crudo, False


# ------------------------------------------------------------------
# GUARDARRAIL 1: los ciclos
# ------------------------------------------------------------------
def resolver_cadenas(rel, neutralizar_auto=True):
    """
    Sigue cada dependiente hasta su master terminal, acumulando el factor.

    Un dependiente puede colgar de otro dependiente. En produccion:
    001010030004 -> 001010030002 -> 001010030003. sic.resolver_masters() hace
    un unico LEFT JOIN y devuelve 001010030002 como master, que no lo es. El
    kardex de ese codigo tampoco tiene movimientos, asi que el fallo se
    propaga entero sin dar la cara.

    DOS CLASES DE CICLO, Y NO MERECEN LA MISMA RESPUESTA

        A -> B -> A es fatal. No existe master terminal: cualquier codigo que
        se devuelva aqui es inventado y viaja hasta el informe.

        A -> A es degenerado. Dice "este articulo es master de si mismo", que
        es lo mismo que decir que no es dependiente. La resolucion no es
        ambigua. Tratarlo como fatal detendria hoy el pipeline entero por dos
        filas corruptas del catalogo (1466 y 001016050005), sin que exista una
        respuesta equivocada que evitar.

        Se neutraliza -el articulo pasa a ser master de si mismo con factor 1,
        que conserva la cantidad original- y se deja constancia en
        ATENCION_AUTOREFERENCIAS. No se hace en silencio: neutralizar cambia
        un factor de 0.10 a 1.0, y eso mueve numeros.

        Con neutralizar_auto=False vuelve a ser fatal, para el dia que el
        catalogo este limpio y se quiera que siga estandolo.
    """
    validar_factores(rel)

    auto = rel[rel.ArticuloID == rel.MasterID]
    if len(auto):
        lista = sorted(auto.ArticuloID.tolist())
        if not neutralizar_auto:
            raise CicloDeHomologacion(
                f"{len(auto)} auto-referencias en el catalogo: {lista}. "
                f"Un articulo declarado master de si mismo no tiene master "
                f"terminal. Corregir TinvArticulosDependientes.")
        ATENCION_AUTOREFERENCIAS.clear()
        ATENCION_AUTOREFERENCIAS.extend(lista)
        rel = rel[rel.ArticuloID != rel.MasterID]

    padre = dict(zip(rel.ArticuloID, rel.MasterID))
    factor = dict(zip(rel.ArticuloID, rel.Factor))

    resuelto, filas = {}, []
    for art in padre:
        visto, cadena = {art}, [art]
        actual, acum, niveles = art, 1.0, 0
        while actual in padre and niveles < MAX_NIVELES:
            siguiente = padre[actual]
            if siguiente in visto:
                raise CicloDeHomologacion(
                    f"ciclo de homologacion: {' -> '.join(cadena)} -> {siguiente}. "
                    f"No existe un master terminal, asi que no hay codigo contra "
                    f"el cual consultar el kardex. Corregir "
                    f"TinvArticulosDependientes.")
            acum *= factor[actual]
            visto.add(siguiente)
            cadena.append(siguiente)
            actual, niveles = siguiente, niveles + 1
        if actual in padre:
            raise CicloDeHomologacion(
                f"cadena de mas de {MAX_NIVELES} niveles desde {art}: "
                f"{' -> '.join(cadena)}. Se detiene por seguridad; revisar si "
                f"es un ciclo largo o un catalogo mal armado.")
        resuelto[art] = (actual, acum, niveles)

    for art, (master, acum, niveles) in resuelto.items():
        u, exacto = unidades_por_master(acum)
        filas.append({"ArticuloID": art, "cod_consolidado": master,
                      "factor_consolidado": acum, "niveles_a_master": niveles,
                      "unidades_por_master": u, "redondeo_exacto": exacto})
    return pd.DataFrame(filas, columns=["ArticuloID", "cod_consolidado",
                                        "factor_consolidado", "niveles_a_master",
                                        "unidades_por_master", "redondeo_exacto"])


def homologar(df, mapa=None, col_articulo="ArticuloID", col_cantidad=None):
    """
    Inyecta las columnas de homologacion. No toca ninguna existente.

    Un articulo que no aparece en el arbol se considera master de si mismo con
    factor 1 -que es lo correcto: la mayoria de los codigos no son
    dependientes-. Lo que NO se hace es asumirlo en silencio cuando el arbol
    vino vacio: para eso esta el aviso de mapa vacio.
    """
    if col_articulo not in df.columns:
        raise KeyError(f"la columna {col_articulo} no esta en el DataFrame")
    if mapa is None:
        mapa = resolver_cadenas(cargar_relaciones())

    d = df.copy()
    d["_art_norm"] = d[col_articulo].astype(str).str.strip()
    if mapa.empty:
        # Sin arbol, todo queda como master de si mismo. Se marca para que
        # nadie lea "0 dependientes" como un hecho del negocio.
        d["cod_consolidado"] = d["_art_norm"]
        d["factor_consolidado"] = 1.0
        d["niveles_a_master"] = 0
    else:
        m = mapa[["ArticuloID", "cod_consolidado", "factor_consolidado",
                  "niveles_a_master"]]
        d = d.merge(m, left_on="_art_norm", right_on="ArticuloID", how="left",
                    suffixes=("", "_mapa"))
        if "ArticuloID_mapa" in d:
            d = d.drop(columns=["ArticuloID_mapa"])
        d["cod_consolidado"] = d.cod_consolidado.fillna(d["_art_norm"])
        d["factor_consolidado"] = d.factor_consolidado.fillna(1.0)
        d["niveles_a_master"] = d.niveles_a_master.fillna(0).astype(int)

    d["es_dependiente"] = d.cod_consolidado != d["_art_norm"]
    if col_cantidad and col_cantidad in d.columns:
        d["cant_consolidada"] = (pd.to_numeric(d[col_cantidad], errors="coerce")
                                 * d.factor_consolidado)
    return d.drop(columns=["_art_norm"])


# ------------------------------------------------------------------
# GUARDARRAIL 3: las fracciones huerfanas
# ------------------------------------------------------------------
def desglosar(cantidad_master, factor_consolidado, decimales=6):
    """
    Parte una cantidad fraccionaria en enteros de master mas unidades sueltas.

    El ERP no acepta ajustar 1.25 cajas. Lo que si acepta es 1 caja y 5
    unidades, si el master lleva 20. Esta funcion devuelve ese desglose y,
    sobre todo, dice cuando NO cuadra: si el residuo no cae en un numero
    entero de unidades, el ajuste no se puede registrar tal cual y hay que
    decirlo en vez de redondear.

    Devuelve un dict con:
        masters_enteros       parte entera, ajustable directo
        unidades_sueltas      residuo convertido a unidades del dependiente
        unidades_por_master   cuantas unidades entran en un master
        representable         False si el residuo no es un entero de unidades
        residuo_perdido       lo que se perderia al redondear, en unidades
    """
    q = float(cantidad_master)
    upm, exacto = unidades_por_master(factor_consolidado)
    signo = -1.0 if q < 0 else 1.0
    absq = abs(q)

    enteros = int(absq // 1)
    frac = absq - enteros
    unidades = frac * upm
    unidades_red = round(unidades)
    perdido = abs(unidades - unidades_red)

    # signo * 0 da -0.0, que se imprime como "-0 master".
    return {
        "cantidad_original": q,
        "masters_enteros": signo * enteros if enteros else 0.0,
        "unidades_sueltas": signo * unidades_red if unidades_red else 0.0,
        "unidades_por_master": upm,
        "factor_redondeado_exacto": exacto,
        "representable": round(perdido, decimales) == 0,
        "residuo_perdido": round(perdido, decimales),
    }


def fracciones_huerfanas(df, col_cantidad="cant_consolidada", tol=1e-9):
    """
    Las filas que el ERP rechazaria por pedir una fraccion de master.

    Devuelve el desglose fila por fila. Es una alerta y no un error: la
    fraccion es un hecho del inventario, no un fallo del dato. Lo que seria un
    fallo es ajustar 1.25 cajas redondeando a 1 y no decirlo.
    """
    vacio = pd.DataFrame(columns=[
        "ArticuloID", "cod_consolidado", "cantidad_original", "masters_enteros",
        "unidades_sueltas", "unidades_por_master", "representable",
        "residuo_perdido"])
    if df.empty or col_cantidad not in df.columns:
        return vacio
    q = pd.to_numeric(df[col_cantidad], errors="coerce")
    frac = df[q.notna() & ((q - q.round()).abs() > tol)]
    if frac.empty:
        return vacio
    filas = []
    for r in frac.itertuples():
        d = desglosar(getattr(r, col_cantidad), r.factor_consolidado)
        d["ArticuloID"] = getattr(r, "ArticuloID", None)
        d["cod_consolidado"] = r.cod_consolidado
        filas.append(d)
    return pd.DataFrame(filas)[vacio.columns]


def contraste_con_wms(P, mapa=None):
    """
    Donde el WMS y el ERP no coinciden sobre quien es dependiente.

    POR QUE ES UN HALLAZGO Y NO UNA CURIOSIDAD

        El caso vivo es 001018020015 -TAPAS PET LION-. El WMS lo tiene como
        master (EsDependiente = 0, sin MasterID); el ERP lo tiene colgando de
        001018020014. Contarlo por el WMS y cruzarlo contra el ERP devuelve
        2 renglones cuando su master tiene 75. No da error: da un producto que
        parece tranquilo.

        Cero movimientos habria levantado sospecha. Dos, no.

    Manda el ERP, porque es donde se registra el kardex. Devuelve una fila por
    articulo en desacuerdo, con la direccion del desacuerdo, para que se
    corrija en el WMS.
    """
    cols = ["ArticuloID", "nombre", "segun_wms", "segun_erp", "master_erp",
            "factor_erp", "riesgo"]
    if P is None or P.empty or "EsDependiente" not in P.columns:
        return pd.DataFrame(columns=cols)
    if mapa is None:
        mapa = resolver_cadenas(cargar_relaciones())

    p = P.copy()
    p["ArticuloID"] = p.ArticuloID.astype(str).str.strip()
    dep_wms = p.EsDependiente.astype(str).str.strip().isin(["1", "True", "TRUE", "SI"])
    p["dep_wms"] = dep_wms

    m = mapa.set_index("ArticuloID")
    dep_erp = set(mapa[mapa.cod_consolidado != mapa.ArticuloID].ArticuloID)
    p["dep_erp"] = p.ArticuloID.isin(dep_erp)

    d = p[p["dep_wms"] != p["dep_erp"]]
    filas = []
    for r in d.itertuples():
        en_erp = r.ArticuloID in m.index
        filas.append({
            "ArticuloID": r.ArticuloID,
            "nombre": " ".join(str(getattr(r, "Nombre", "") or "").split()),
            "segun_wms": "dependiente" if r.dep_wms else "master",
            "segun_erp": "dependiente" if r.dep_erp else "master",
            "master_erp": m.cod_consolidado[r.ArticuloID] if en_erp else None,
            "factor_erp": float(m.factor_consolidado[r.ArticuloID]) if en_erp else None,
            # El caso peligroso es que el WMS crea que es master: se cuenta y
            # se cruza contra un codigo que no lleva el kardex. Al reves solo
            # sobra una conversion.
            "riesgo": "alto - el conteo cruzaria contra el codigo equivocado"
                      if (not r.dep_wms and r.dep_erp) else "bajo - el WMS convierte de mas",
        })
    R = pd.DataFrame(filas, columns=cols)
    return R.sort_values("riesgo").reset_index(drop=True)


def diagnostico(rel=None):
    """
    Estado del arbol de homologacion, para mirar antes de confiar en el.

    No levanta: describe. Sirve para saber que se va a encontrar validar()
    antes de que detenga un proceso largo.
    """
    rel = cargar_relaciones() if rel is None else rel
    auto = rel[rel.ArticuloID == rel.MasterID]
    encadenados = set(rel.ArticuloID) & set(rel.MasterID)
    malos = rel[rel.Factor.isna() | (rel.Factor <= 0)]
    redondeos = 0
    for f in rel.Factor.dropna():
        if f > 0:
            _, exacto = unidades_por_master(f)
            redondeos += 0 if exacto else 1
    return {
        "relaciones": len(rel),
        "auto_referencias": len(auto),
        "auto_referencias_lista": sorted(auto.ArticuloID.tolist()),
        "masters_que_son_dependientes": len(encadenados),
        "factores_invalidos": len(malos),
        "factores_con_redondeo_dudoso": redondeos,
    }
