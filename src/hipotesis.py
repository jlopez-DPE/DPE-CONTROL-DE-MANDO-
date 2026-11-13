# -*- coding: utf-8 -*-
"""
hipotesis.py - De las senales de control a causas candidatas.

ajustes.py dice que paso con los documentos. lectura.py dice que escribio
quien los hizo. Este modulo junta las dos cosas y propone una causa del
catalogo de config.CAUSAS, con su nivel de confianza y su contraevidencia.

DE DONDE SALE LA CONFIANZA

    No del numero de senales. Tres senales debiles no hacen una fuerte, y
    contar apoyos es como un motor termina diciendo "Alto" sobre nada.

    Sale de dos cosas:

    1. Cuanto de la diferencia explica la senal. Un ajuste de 190 cajas
       frente a una diferencia de 238 explica el 80%. Uno de 2.42 frente a
       la misma diferencia explica el 1%, y no merece el mismo trato aunque
       el texto diga exactamente lo mismo.

    2. Quien lo afirma. Cuando el propio autor del movimiento escribe "error
       de traslado", eso no es un indicio: es una admision. Pesa mas que
       cualquier coincidencia que encuentre el motor, y por eso es la unica
       senal que puede sostener "Alto" sin respaldo aritmetico.

LA CONTRAEVIDENCIA NO ES ADORNO

    Cada hipotesis carga lo que la debilita, y se calcula, no se redacta.
    Si un par desbalanceado explica el 30% de la diferencia, el campo
    "contra" dice cuanto queda fuera. Un motor que solo publica lo que
    apoya su conclusion es un motor que no se puede auditar.

CUANDO EL TEXTO Y LA ARITMETICA SE CONTRADICEN

    Gana la aritmetica, y la contradiccion se reporta. Si la observacion
    dice "cruce de inventario" y el par cuadra en cero, el cruce se hizo
    bien y no explica nada: el texto describe la intencion, no el resultado.

"DIFERENCIA NO EXPLICADA" ES UNA RESPUESTA VALIDA

    Es la salida por defecto y no un fallo del motor. La 202 no tiene una
    sola senal de estas y su faltante es real: forzar una causa ahi seria
    peor que no decir nada.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import ajustes, lectura

# Que parte de la diferencia tiene que explicar una senal para cada nivel
UMBRAL_ALTO = 0.80
UMBRAL_MEDIO = 0.35
# Proporcion de ajustes sin origen a partir de la cual el almacen es el problema
UMBRAL_SIN_ORIGEN = 0.60
# Correspondencia minima para que una admision escrita pueda subir la confianza
PISO_ADMISION = 0.20

ORDEN_CONF = {"Alto": 0, "Medio": 1, "Bajo": 2, "-": 3}


def _fuerza(magnitud, diferencia):
    """
    Cuanto se parecen las dos magnitudes, no cuanto cubre una a la otra.

    La primera version dividia senal entre diferencia y truncaba en 1. Con eso,
    un ajuste de 240 frente a una diferencia de 13 daba 1.00 y salia "Alto":
    dieciocho veces mas grande y calificado como explicacion perfecta. La
    razon simetrica da 0.06 y lo manda a "Bajo", que es lo que corresponde
    cuando las cantidades no se corresponden en ningun sentido.
    """
    a, b = abs(magnitud), abs(diferencia or 0)
    if not a or not b:
        return 0.0
    return min(a, b) / max(a, b)


def _coherente(magnitud, diferencia):
    """
    Un ajuste solo explica una diferencia si apunta en el sentido contrario.

    Meter cantidad al saldo teorico sin mercancia detras hace que el conteo la
    encuentre faltando. Si el ajuste saco cantidad y el conteo tambien encontro
    faltante, el ajuste no explica nada: agrava.
    """
    if not magnitud or not diferencia:
        return None
    return (magnitud > 0) != (diferencia > 0)


def _nivel(fuerza, admision=False):
    """
    Traduce fuerza a confianza.

    Una admision del propio autor sube un escalon, pero solo si la senal
    guarda alguna relacion de tamano con la diferencia. La admision hace
    creible lo que el texto dice; no hace relevante a esta diferencia un
    movimiento de otro tamano.

    Sin ese piso, un provisional de 2.00 fardos frente a una diferencia de
    16.17 -un 12% de correspondencia- subia a "Medio" y terminaba siendo el
    unico hallazgo CONFIRMADO de su familia. La nota del autor era cierta y
    no explicaba nada.
    """
    if fuerza >= UMBRAL_ALTO:
        base = "Alto"
    elif fuerza >= UMBRAL_MEDIO:
        base = "Medio"
    else:
        base = "Bajo"
    if admision and fuerza >= PISO_ADMISION:
        base = {"Bajo": "Medio", "Medio": "Alto", "Alto": "Alto"}[base]
    return base


def senales_articulo(articulo, A, pruebas, diferencia=None):
    """
    Lo que las cuatro pruebas y el texto dicen sobre un articulo concreto.

    diferencia es la del conteo, con signo. Sin ella el motor puede decir
    que paso, pero no cuanto pesa: todas las hipotesis salen en "Bajo".
    """
    art = str(articulo).strip()
    g = A[A.ArticuloID == art] if not A.empty else pd.DataFrame()
    sn = {"articulo": art, "diferencia": diferencia,
          "sin_movimientos": g.empty}
    if g.empty:
        return sn

    docs = set(g.Documento)
    sn["n_ajustes"] = len(docs)
    sn["neto_ajustes"] = float(g.firmada.sum())
    sn["valor_ajustes"] = float(g.valor.sum())

    par = pruebas.get("pares_desbalanceados")
    if par is not None and not par.empty:
        tocados = par[par.docs_entrada.apply(lambda d: bool(docs & set(d.split())))
                      | par.docs_salida.apply(lambda d: bool(docs & set(d.split())))]
        if not tocados.empty:
            fila = tocados.iloc[0]
            # Lo que el par movio de ESTE articulo, no el total del par
            propio = g[g.Documento.isin(
                set(fila.docs_entrada.split()) | set(fila.docs_salida.split()))]
            sn["par_desbalanceado"] = {
                "fecha": fila.fecha, "neto_par": float(fila.neto),
                "movio_de_este": float(propio.firmada.sum()),
                "docs": f"{fila.docs_entrada} / {fila.docs_salida}"}

    anu = pruebas.get("pares_que_se_anulan")
    if anu is not None and not anu.empty:
        t = anu[anu.doc_entrada.isin(docs) | anu.doc_salida.isin(docs)]
        if not t.empty:
            sn["par_que_se_anula"] = {"docs": f"{t.iloc[0].doc_entrada} / "
                                              f"{t.iloc[0].doc_salida}"}

    rev = pruebas.get("reverso_pendiente")
    if rev is not None and not rev.empty:
        t = rev[rev.articulo == art]
        if not t.empty:
            sn["reverso_pendiente"] = {
                "cantidad": float(t.cantidad.sum()),
                "dias": int(t.dias_sin_reversar.max()),
                # Dos numeros pegados por un espacio se leen como uno solo
                "docs": " y ".join(sorted(set(t.documento))),
                "cita": t.iloc[0].obs}

    huer = pruebas.get("sin_origen")
    if huer is not None and not huer.empty:
        n = len(set(huer.Documento) & docs)
        if n:
            sn["sin_origen"] = {"n": n, "de": len(docs),
                                "proporcion": round(n / len(docs), 2)}

    # Lo que declararon los textos de los documentos que tocaron el articulo
    dichos = {}
    for doc, obs in g[["Documento", "obs"]].drop_duplicates().itertuples(index=False):
        for c in lectura.extraer(obs):
            dichos.setdefault(c["tipo"], []).append({"doc": doc, "cita": c["cita"]})
    if dichos:
        sn["declarado"] = dichos
    return sn


def hipotesis_ajustes(sn):
    """De las senales de un articulo a causas candidatas del catalogo."""
    hip = []
    dif = sn.get("diferencia")
    dicho = sn.get("declarado", {})

    def prop(causa, confianza, razon, contra=""):
        assert causa in config.CAUSAS, f"causa fuera del catalogo: {causa}"
        hip.append({"causa": causa, "confianza": confianza,
                    "razonamiento": razon, "contra": contra})

    if sn.get("sin_movimientos"):
        return hip

    # --- 1. El par que no cuadra
    par = sn.get("par_desbalanceado")
    if par:
        movio = par["movio_de_este"]
        f = _fuerza(movio, dif)
        coh = _coherente(movio, dif)
        if coh is False:
            # El ajuste va en el mismo sentido que la diferencia: no la explica
            nivel, contra = "Bajo", (
                f"El ajuste movio {movio:+,.2f} y el conteo encontro {dif:+,.2f}: "
                f"van en el mismo sentido. Un ajuste solo explica una diferencia "
                f"si apunta al contrario, asi que este la agrava en vez de "
                f"justificarla.")
        elif dif:
            nivel = _nivel(f)
            contra = (f"El par movio {movio:+,.2f} de este articulo contra una "
                      f"diferencia de {dif:+,.2f}: las magnitudes coinciden en un "
                      f"{f*100:.0f}%.")
        else:
            nivel, contra = "Bajo", ("Sin la diferencia del conteo no se puede "
                                     "medir cuanto pesa este ajuste.")
        prop("Ajuste incorrecto", nivel,
             f"El {par['fecha']:%d/%m} un par de ajustes ({par['docs']}) movio "
             f"{movio:+,.2f} unidades de este articulo y dejo el conjunto "
             f"descuadrado en {par['neto_par']:+,.2f}. Un cruce entre codigos "
             f"deberia netear cero.", contra)

    # --- 2. Lo provisional que nadie reverso
    rev = sn.get("reverso_pendiente")
    if rev:
        f = _fuerza(rev["cantidad"], dif)
        if _coherente(rev["cantidad"], dif) is False:
            f = 0.0
        prop("Movimiento pendiente", _nivel(f, admision=True),
             f"{'Los documentos' if ' y ' in rev['docs'] else 'El documento'} "
             f"{rev['docs']} {'entraron' if ' y ' in rev['docs'] else 'entro'} "
             f"{rev['cantidad']:+,.2f} unidades "
             f"declarandolas transitorias y lleva {rev['dias']} dias sin "
             f"reversarse. Su propia observacion dice: «{rev['cita'][:90]}»",
             "Un ajuste provisional puede haberse consumido por ventas "
             "posteriores sin que nadie lo reversara formalmente.")

    # --- 3. El par que se anula a si mismo
    if sn.get("par_que_se_anula"):
        prop("Ajuste incorrecto", "Bajo",
             f"Los documentos {sn['par_que_se_anula']['docs']} se cancelan entre "
             f"si: mismos articulos, mismas cantidades, sentido contrario. Alguien "
             f"intento corregir algo y el saldo quedo donde estaba.",
             "Efecto neto cero: no explica la diferencia, solo indica que la "
             "correccion no llego a aplicarse.")

    # --- 4. Lo que el autor admitio por escrito
    if "declara_error" in dicho:
        d = dicho["declara_error"][0]
        neto = sn.get("neto_ajustes", 0)
        # Que alguien admita un error es un hecho; que ese error explique ESTA
        # diferencia es otra cosa. Si el ajuste va en el mismo sentido que la
        # diferencia, la admision no puede sostener "Alto" por si sola.
        if _coherente(neto, dif) is False:
            nivel = "Bajo"
            contra = (f"El error esta admitido, pero los ajustes de este articulo "
                      f"netean {neto:+,.2f} y el conteo encontro {dif:+,.2f}: van en "
                      f"el mismo sentido, asi que ese error no explica esta "
                      f"diferencia.")
        else:
            nivel = _nivel(_fuerza(neto, dif), admision=True)
            contra = "El texto admite el error pero no dice si llego a corregirse."
        prop("Error de registro", nivel,
             f"El documento {d['doc']} admite un error en su propia observacion: "
             f"«{d['cita'][:100]}»", contra)

    if "declara_robo" in dicho:
        d = dicho["declara_robo"][0]
        prop("Perdida fisica", "Alto",
             f"El documento {d['doc']} declara sustraccion: «{d['cita'][:100]}»")

    if "prueba_de_sistema" in dicho:
        d = dicho["prueba_de_sistema"][0]
        prop("Problema del sistema", "Alto",
             f"El documento {d['doc']} es un movimiento de prueba que quedo "
             f"afectando un saldo real: «{d['cita'][:90]}»")

    if "declara_reempaque" in dicho:
        d = dicho["declara_reempaque"][0]
        prop("Error de conversion de empaque", "Medio",
             f"El documento {d['doc']} declara reempaque: «{d['cita'][:100]}»",
             "Un reempaque legitimo cambia de codigo con respaldo; el problema "
             "es solo si el movimiento contrario no se registro.")

    # El cruce declarado solo sostiene una causa si la aritmetica lo acompana
    if "declara_cruce" in dicho and not sn.get("par_desbalanceado"):
        d = dicho["declara_cruce"][0]
        prop("Error de ubicacion", "Bajo",
             f"El documento {d['doc']} declara un cruce entre productos: "
             f"«{d['cita'][:100]}»",
             "El texto declara el cruce pero los ajustes de este articulo "
             "netean sin descuadre: describe la intencion, no un error.")

    # --- 5. El almacen que ajusta sin justificar
    #
    # Solo acompana a otra hipotesis, nunca va sola. Un ajuste sin origen
    # documentado es un indicio de control y no una causa: si es lo unico que
    # hay, la respuesta honesta es "Diferencia no explicada". Yendo sola
    # producia articulos con veredicto sobre un neto de 0.00.
    so = sn.get("sin_origen")
    if hip and so and so["proporcion"] >= UMBRAL_SIN_ORIGEN and so["de"] >= 2:
        prop("Ajuste incorrecto", "Bajo",
             f"{so['n']} de los {so['de']} ajustes de este articulo no citan "
             f"conteo ni documento que los motive.",
             "Es un indicio de control, no una causa: un ajuste sin origen "
             "documentado puede ser correcto.")

    return hip


def combinar(hip):
    """
    Deduplica por causa quedandose con la mayor confianza y acumulando razones.

    Misma politica que causas_sic.combinar, para que un expediente se pueda
    armar con los tres motores sin que cada uno imponga su formato.
    """
    por_causa = {}
    for h in hip:
        c = h["causa"]
        if c not in por_causa:
            por_causa[c] = {**h, "razones": [h["razonamiento"]],
                            "contras": [h["contra"]] if h.get("contra") else []}
        else:
            p = por_causa[c]
            if ORDEN_CONF.get(h["confianza"], 3) < ORDEN_CONF.get(p["confianza"], 3):
                p["confianza"] = h["confianza"]
            p["razones"].append(h["razonamiento"])
            if h.get("contra"):
                p["contras"].append(h["contra"])
    r = []
    for h in por_causa.values():
        h["razonamiento"] = " ".join(dict.fromkeys(h["razones"]))
        h["contra"] = " ".join(dict.fromkeys(h["contras"]))
        h["apoyos"] = len(h["razones"])
        r.append(h)
    if not r:
        r = [{"causa": "Diferencia no explicada", "confianza": "-", "apoyos": 0,
              "razonamiento": "Ningun ajuste, documento u observacion de este "
                              "articulo sostiene una causa. La diferencia existe y "
                              "no esta explicada por el registro.",
              "contra": ""}]
    r.sort(key=lambda h: (ORDEN_CONF.get(h["confianza"], 3), -h["apoyos"]))
    return r


def expediente(articulo, A, pruebas, diferencia=None):
    """Expediente de un articulo: senales, hipotesis ordenadas y la principal."""
    sn = senales_articulo(articulo, A, pruebas, diferencia)
    hip = combinar(hipotesis_ajustes(sn))
    return {"articulo": str(articulo), "diferencia": diferencia,
            "senales": sn, "hipotesis": hip, "principal": hip[0]}


def analizar(diferencias, desde, hasta, almacenes=None):
    """
    Corre el motor sobre un conjunto de articulos con diferencia.

    diferencias es {ArticuloID: diferencia del conteo}. Devuelve un expediente
    por articulo, en el orden en que se recibieron.
    """
    arts = [str(a).strip() for a in diferencias]
    A = ajustes.cargar(desde, hasta, articulos=arts, almacenes=almacenes)
    pruebas = ajustes.evidencia_ajustes(A)["pruebas"] if not A.empty else {}
    return [expediente(a, A, pruebas, diferencias[a]) for a in diferencias]


def imprimir(exp, nombre=None):
    """Un expediente legible, con la contraevidencia a la vista."""
    d = exp["diferencia"]
    print(f"\n  {nombre or exp['articulo']}"
          + (f"   diferencia del conteo {d:+,.2f}" if d is not None else ""))
    print("  " + "-" * 74)
    for i, h in enumerate(exp["hipotesis"], 1):
        print(f"   {i}. {h['causa']}   [{h['confianza']}]"
              + (f"   {h['apoyos']} apoyos" if h.get("apoyos", 0) > 1 else ""))
        for linea in _envolver(h["razonamiento"], 70):
            print(f"      {linea}")
        if h.get("contra"):
            for j, linea in enumerate(_envolver(h["contra"], 68)):
                print(f"      {'en contra: ' if j == 0 else '           '}{linea}")


def _envolver(texto, ancho):
    palabras, linea, out = texto.split(), "", []
    for p in palabras:
        if len(linea) + len(p) + 1 > ancho:
            out.append(linea); linea = p
        else:
            linea = f"{linea} {p}".strip()
    if linea:
        out.append(linea)
    return out
