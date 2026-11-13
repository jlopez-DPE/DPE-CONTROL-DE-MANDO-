# -*- coding: utf-8 -*-
"""
verificador.py - Intenta romper cada hipotesis antes de que llegue a un reporte.

El motor de hipotesis propone. Este modulo se dedica a refutar, y solo deja
pasar lo que sobrevive. Nunca sube una confianza: un verificador que puede
mejorar lo que revisa no esta verificando, esta opinando.

LAS PRUEBAS SALEN DE ERRORES REALES, NO DE UNA LISTA DE BUENAS PRACTICAS

    Durante la investigacion del conteo del 26/08 se produjeron cuatro
    hallazgos falsos. Cada prueba de aqui existe porque uno de ellos paso
    inadvertido hasta que alguien lo cuestiono a mano.

    temporalidad         Un ajuste posterior al conteo no puede explicar lo
                         que el conteo encontro. Es el unico falsador
                         absoluto: si dispara, la hipotesis se cae entera.

    unicidad_documental  En el ERP hay numeros de documento repetidos entre
                         movimientos de anos distintos. Cruzar por Documento
                         fabrico trece devoluciones en exceso que no existian,
                         con nombres de clientes y de usuarios. Esta prueba
                         cuenta cuantos movimientos comparten cada documento
                         citado.

    exclusividad         Si el mismo documento se cita como causa de seis
                         articulos, no explica a ninguno en particular. Es el
                         problema de la tasa base: una senal que aparece en
                         todas partes no distingue nada.

    reproducibilidad     Las cantidades se vuelven a leer de los renglones,
                         no se aceptan del razonamiento. El informe entero se
                         escribio mal por dar por supuesto que un documento
                         contenia 695 cajas cuando contenia 615.

    coherencia_interna   Se recalcula la confianza por fuera del motor y se
                         compara con la declarada. Si el motor dijo "Alto"
                         sobre magnitudes que coinciden en un 6%, la
                         contradiccion es del motor, no del dato.

VEREDICTOS

    REFUTADA      un falsador absoluto disparo
    DEBILITADA    sobrevive, pero con menos confianza de la que pedia
    CONFIRMADA    paso todo lo que se le pudo aplicar
    NO VERIFICABLE  falta el dato que haria falta para intentar romperla
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from src import hipotesis, sic

# Cuantos articulos distintos puede tocar una senal antes de dejar de ser
# especifica de uno. Los cruces de mayo tocaron tres cada uno.
MAX_ARTICULOS_POR_SENAL = 4
ORDEN = {"Alto": 0, "Medio": 1, "Bajo": 2, "-": 3}
BAJAR = {"Alto": "Medio", "Medio": "Bajo", "Bajo": "Bajo", "-": "-"}


# Que senal sostiene a cada causa. Sin este mapa, el verificador juzgaba una
# hipotesis con los documentos de todas las demas: la de S-120C salia debilitada
# por unos cruces que no la sostenian.
SOPORTE = {
    "Movimiento pendiente": ("reverso_pendiente",),
    "Ajuste incorrecto": ("par_desbalanceado", "par_que_se_anula"),
    "Error de conversion de empaque": ("declarado",),
    "Error de registro": ("declarado",),
    "Error de ubicacion": ("declarado",),
    "Perdida fisica": ("declarado",),
    "Problema del sistema": ("declarado",),
}


def _docs_citados(sn, causa=None):
    """
    Documentos que sostienen la causa que se esta verificando.

    Sin causa devuelve todos, que es lo correcto para las pruebas que miran el
    expediente entero; con causa devuelve solo los suyos, que es lo correcto
    para juzgar si esa causa en particular se sostiene.
    """
    claves = SOPORTE.get(causa) if causa else None
    if not claves:
        claves = ("par_desbalanceado", "par_que_se_anula", "reverso_pendiente",
                  "declarado")
    docs = set()
    for k in claves:
        v = sn.get(k)
        if not v:
            continue
        if k == "declarado":
            for lista in v.values():
                docs |= {d["doc"] for d in lista}
        else:
            docs |= set(v["docs"].replace("/", " ").split())
    return {d for d in docs if d}


def temporalidad(exp, A, fecha_conteo=None):
    """Ninguna senal posterior al conteo puede explicar lo que el conteo vio."""
    if fecha_conteo is None:
        return ("temporalidad", "no_aplica",
                "Sin fecha de conteo no se puede ordenar causa y efecto.")
    f = pd.Timestamp(fecha_conteo)
    docs = _docs_citados(exp["senales"], exp["principal"]["causa"])
    g = A[A.Documento.isin(docs)] if docs else A.iloc[0:0]
    if g.empty:
        return ("temporalidad", "no_aplica", "La hipotesis no cita documentos.")
    tarde = g[g.fecha > f]
    if not tarde.empty:
        cual = sorted(set(tarde.Documento))
        return ("temporalidad", "falla",
                f"{', '.join(cual)} es posterior al conteo del {f:%d/%m/%Y}: "
                f"no puede explicar una diferencia que ya existia.")
    return ("temporalidad", "pasa",
            f"Todas las senales son anteriores al conteo "
            f"(la ultima, {g.fecha.max():%d/%m/%Y}).")


def unicidad_documental(exp, A, consultar_erp=False):
    """Cada documento citado debe corresponder a un solo movimiento."""
    docs = _docs_citados(exp["senales"], exp["principal"]["causa"])
    if not docs:
        return ("unicidad_documental", "no_aplica", "No hay documentos citados.")
    g = A[A.Documento.isin(docs)]
    repetidos = {d: n for d, n in g.groupby("Documento").MovimientoID.nunique().items()
                 if n > 1}
    if repetidos:
        return ("unicidad_documental", "falla",
                f"En la ventana cargada, {repetidos} comparten numero entre varios "
                f"movimientos: la evidencia puede venir mezclada.")
    if consultar_erp:
        lista = ",".join(f"'{d}'" for d in sorted(docs))
        try:
            t = sic.consultar(f"""
                SELECT Documento, COUNT(DISTINCT MovimientoID) AS n
                FROM {sic.DPE}.dbo.TinvMovimientos WITH (NOLOCK)
                WHERE Documento IN ({lista}) GROUP BY Documento HAVING COUNT(DISTINCT MovimientoID) > 1""")
        except Exception as e:
            return ("unicidad_documental", "no_aplica", f"No se pudo consultar: {e}")
        if len(t):
            cual = {str(r.Documento).strip(): int(r.n) for r in t.itertuples()}
            return ("unicidad_documental", "pasa",
                    f"En toda la historia del ERP {cual} comparten numero, pero la "
                    f"guarda de fecha de ajustes.cargar los separo bien.")
    return ("unicidad_documental", "pasa",
            f"Los {len(docs)} documentos citados son un movimiento cada uno.")


def exclusividad(exp, A):
    """Una senal que explica a todos no explica a ninguno."""
    docs = _docs_citados(exp["senales"], exp["principal"]["causa"])
    if not docs:
        return ("exclusividad", "no_aplica", "No hay documentos citados.")
    n = A[A.Documento.isin(docs)].ArticuloID.nunique()
    if n > MAX_ARTICULOS_POR_SENAL:
        return ("exclusividad", "falla",
                f"Los documentos que sostienen esta hipotesis tocan {n} articulos "
                f"distintos: la senal no es especifica de este.")
    return ("exclusividad", "pasa",
            f"Los documentos citados tocan {n} articulos: la senal es acotada.")


def reproducibilidad(exp, A):
    """Las cantidades se releen de los renglones, no se creen del razonamiento."""
    sn = exp["senales"]
    art = sn["articulo"]
    g = A[A.ArticuloID == art]
    if g.empty:
        return ("reproducibilidad", "no_aplica", "El articulo no tiene renglones.")
    neto = round(float(g.firmada.sum()), 2)
    declarado = round(float(sn.get("neto_ajustes", 0)), 2)
    if abs(neto - declarado) > 0.01:
        return ("reproducibilidad", "falla",
                f"El razonamiento usa un neto de {declarado:+,.2f} y los renglones "
                f"suman {neto:+,.2f}.")
    par = sn.get("par_desbalanceado")
    if par:
        docs = set(par["docs"].replace("/", " ").split())
        recalc = round(float(g[g.Documento.isin(docs)].firmada.sum()), 2)
        if abs(recalc - round(par["movio_de_este"], 2)) > 0.01:
            return ("reproducibilidad", "falla",
                    f"El par declara mover {par['movio_de_este']:+,.2f} de este "
                    f"articulo y los renglones dan {recalc:+,.2f}.")
    return ("reproducibilidad", "pasa",
            f"El neto de {neto:+,.2f} se reproduce desde los renglones.")


def coherencia_interna(exp):
    """Se recalcula la confianza por fuera y se compara con la declarada."""
    sn, h = exp["senales"], exp["principal"]
    dif = exp.get("diferencia")
    if h["causa"] == "Diferencia no explicada":
        return ("coherencia_interna", "no_aplica", "No hay causa que verificar.")
    if not dif:
        return ("coherencia_interna", "no_aplica", "Sin diferencia no hay escala.")
    par = sn.get("par_desbalanceado") or {}
    rev = sn.get("reverso_pendiente") or {}
    magnitud = (rev.get("cantidad") if h["causa"] == "Movimiento pendiente"
                else par.get("movio_de_este", sn.get("neto_ajustes", 0)))
    f = hipotesis._fuerza(magnitud, dif)
    coh = hipotesis._coherente(magnitud, dif)
    esperada = hipotesis._nivel(f, admision=(h["causa"] == "Movimiento pendiente"))
    if coh is False:
        esperada = "Bajo"
    if ORDEN[h["confianza"]] < ORDEN[esperada]:
        return ("coherencia_interna", "falla",
                f"El motor declara «{h['confianza']}» y las magnitudes "
                f"({magnitud:+,.2f} contra {dif:+,.2f}, {f*100:.0f}% de parecido"
                f"{', sentidos opuestos' if coh else ', mismo sentido'}) sostienen "
                f"como mucho «{esperada}».")
    return ("coherencia_interna", "pasa",
            f"La confianza declarada «{h['confianza']}» no supera a la que dan "
            f"las magnitudes ({f*100:.0f}% de parecido).")


# El unico falsador absoluto: lo demas debilita, no tumba
ABSOLUTAS = {"temporalidad", "reproducibilidad"}


def verificar(exp, A, fecha_conteo=None, consultar_erp=False):
    """
    Somete la hipotesis principal a todas las pruebas.

    Devuelve el veredicto y la confianza ajustada, que nunca sube.
    """
    pruebas = [
        temporalidad(exp, A, fecha_conteo),
        unicidad_documental(exp, A, consultar_erp),
        exclusividad(exp, A),
        reproducibilidad(exp, A),
        coherencia_interna(exp),
    ]
    fallas = [p for p in pruebas if p[1] == "falla"]
    graves = [p for p in fallas if p[0] in ABSOLUTAS]
    declarada = exp["principal"]["confianza"]

    # No se confirma la ausencia de una causa. Sin esto, un articulo sin
    # senales cuyo unico chequeo aplicable pasa -tiene renglones, luego el
    # neto se reproduce- salia CONFIRMADA con causa "Diferencia no
    # explicada": el veredicto mas fuerte sobre un no-hallazgo.
    if exp["principal"]["causa"] == "Diferencia no explicada":
        return {"articulo": exp["articulo"], "causa": exp["principal"]["causa"],
                "confianza_declarada": declarada, "confianza_verificada": "-",
                "veredicto": "NO VERIFICABLE", "pruebas": pruebas,
                "fallas": [p[0] for p in fallas],
                "razonamiento": exp["principal"].get("razonamiento", ""),
                "contra": exp["principal"].get("contra", "")}

    if graves:
        veredicto, ajustada = "REFUTADA", "-"
    elif fallas:
        veredicto, ajustada = "DEBILITADA", BAJAR[declarada]
    elif all(p[1] == "no_aplica" for p in pruebas):
        veredicto, ajustada = "NO VERIFICABLE", BAJAR[declarada]
    else:
        veredicto, ajustada = "CONFIRMADA", declarada

    return {"articulo": exp["articulo"], "causa": exp["principal"]["causa"],
            "confianza_declarada": declarada, "confianza_verificada": ajustada,
            "veredicto": veredicto, "pruebas": pruebas,
            "fallas": [p[0] for p in fallas],
            # El redactor necesita el razonamiento y la contraevidencia para
            # escribir la narrativa; sin ellos solo puede publicar la tabla.
            "razonamiento": exp["principal"].get("razonamiento", ""),
            "contra": exp["principal"].get("contra", "")}


def verificar_todos(exps, A, fecha_conteo=None, consultar_erp=False):
    return [verificar(e, A, fecha_conteo, consultar_erp) for e in exps]


def imprimir(v, nombre=None, detalle=True):
    print(f"\n  {nombre or v['articulo']}   {v['causa']}")
    flecha = ("" if v["confianza_declarada"] == v["confianza_verificada"]
              else f"  ->  {v['confianza_verificada']}")
    print(f"  {v['veredicto']}   confianza {v['confianza_declarada']}{flecha}")
    if not detalle:
        return
    for nombre_p, res, det in v["pruebas"]:
        marca = {"pasa": "ok ", "falla": "NO ", "no_aplica": " - "}[res]
        print(f"     [{marca}] {nombre_p:<22}", end="")
        lineas = hipotesis._envolver(det, 46)
        print(lineas[0] if lineas else "")
        for l in lineas[1:]:
            print(f"                                 {l}")
