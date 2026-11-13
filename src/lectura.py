# -*- coding: utf-8 -*-
"""
lectura.py - Convierte la observacion escrita a mano en senales estructuradas.

El campo Observacion de TinvTransacciones es donde el almacen ya escribio la
respuesta. "error de traslado". "Entrada Provisional hasta corregir error de
entrada". "Mercancia Sobrante Pendiente a Investigar". Ninguna prueba
aritmetica llega ahi.

ESTE MODULO NO CONCLUYE NADA

    Solo extrae afirmaciones, y cada una carga la cita literal que la
    sostiene. Decidir que significan es trabajo del motor de causas. Un
    extractor que ademas opina es un extractor del que no te puedes fiar,
    porque ya no se sabe que vino del texto y que vino de su criterio.

LOS PATRONES SALEN DEL CORPUS, NO DE LA IMAGINACION

    Se leyeron las 804 observaciones distintas de los 1,108 ajustes
    registrados desde 2024. De ahi salen tres cosas que no se habrian
    adivinado:

    1. El origen se cita como ID de conteo del WMS -CIC-, RCT-, REC-, y no
       como documento del ERP. Buscar solo numeros de ocho digitos declara
       huerfanos a ajustes que si dicen de donde vienen.
    2. "no procede" aparece 145 veces junto a "procede". Un buscador de
       palabras sueltas lee lo contrario de lo que dice el texto.
    3. Los nombres importan: "solicitud de Ramiro", "validada por Jorge Simulado, Dpto. contabilidad". Un ajuste con responsable nombrado no
       es lo mismo que uno anonimo, aunque el monto sea igual.

LO QUE ESTAS REGLAS NO ALCANZAN

    analizar() reporta su propia cobertura y devuelve las observaciones que
    no clasifico. Esa lista es el insumo de la capa de modelo, y es la unica
    forma honesta de saber cuanto falta: no se estima, se cuenta.
"""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

# Conteos del WMS: CIC-20260825-1458, RCT-20260820-0910-28, REC-20260821-1144-912
CONTEO_WMS = re.compile(r"\b(?:CIC|RCT|REC)-\d{8}-\d{3,4}(?:-\d{1,4})?\b", re.IGNORECASE)
# Documentos del ERP, con o sin numeral delante. La tercera alternativa cubre
# "desajuste de movimiento20300467", que el corpus escribe sin espacio: ahi no
# hay limite de palabra entre la letra y el numero y \b no encuentra nada.
DOCUMENTO_ERP = re.compile(
    r"#\s*(\d{7,9})\b|\b(\d{8})\b|(?:movimiento|documento|doc|mov)\.?\s*(\d{7,9})\b",
    re.IGNORECASE)
# Codigos de articulo: doce digitos
ARTICULO = re.compile(r"\b\d{12}\b")

# El orden importa: lo que niega se evalua antes que lo que afirma.
PATRONES = [
    ("declara_improcedente", re.compile(r"\bno\s+procede\b", re.I),
     "el propio autor dice que el movimiento no corresponde"),
    # El corpus escribe "EROR", "ERRONERO", "REPARANDO EROR": una sola r y
    # terminaciones libres. Se acepta la raiz, no la palabra completa.
    ("declara_error", re.compile(
        r"\berr?or|err[oó]ne|equivocad[ao]|correc?ci|correcion|coreccion|"
        r"reparando|c[oó]digo\s+mal|mal\s+el\s+c[oó]digo", re.I),
     "el texto admite un error o se declara correccion de otro movimiento"),
    ("declara_provisional", re.compile(
        r"provisional|provicional|temporal(?!mente\s+cerrad)|"
        r"pendiente|hasta\s+corregir|hasta\s+que|mientras", re.I),
     "el ajuste se declara transitorio y espera un reverso"),
    # La categoria mas frecuente del corpus y la que peor cubria la primera
    # version: solo tenia el sustantivo. El almacen la escribe casi siempre en
    # verbo -"SE CRUZARON", "CRUZADOS", "cruze", "CRUC CON"-, y esos 7 casos
    # quedaban mudos justo en el hallazgo mas importante.
    ("declara_cruce", re.compile(r"cruc|cruz|mernancia|invenrtario", re.I),
     "el texto dice que la mercancia se confundio con otra"),
    ("declara_averia", re.compile(
        r"mal\s+estado|aver[ií]a|averiad|da[ñn]ad|vencimiento|vencid|carcoma|"
        r"mojad|deteriorad|decomiso", re.I),
     "mercancia inutilizable"),
    # "sobrando", "sobrande", "sobrente": la raiz cubre las tres.
    ("declara_sobrante", re.compile(r"sobra|sobre[nm]te|excedente", re.I),
     "mercancia aparecida sin respaldo"),
    ("declara_faltante", re.compile(r"falta|incompleto|no\s+aparec", re.I),
     "mercancia ausente"),
    ("declara_robo", re.compile(
        r"robad|robo|sustra[ií]d|hurt|indigente|desaparec", re.I),
     "sustraccion declarada por el propio almacen"),
    ("declara_prestamo", re.compile(r"pr[eé]stamo|prestad[ao]", re.I),
     "mercancia movida en prestamo entre empresas o sucursales"),
    ("declara_reempaque", re.compile(
        r"reempac|re-empac|reenvasad|cambi[oó]\s+de\s+funda", re.I),
     "el producto cambio de presentacion y por eso cambio de codigo"),
    ("prueba_de_sistema", re.compile(r"\bprueba|\bpruev|\btest\b", re.I),
     "movimiento de prueba que quedo afectando un saldo real"),
    ("declara_decimales", re.compile(r"decimal", re.I),
     "ajuste de redondeo, sin efecto material"),
    ("proposito_cuadre", re.compile(
        r"para\s+cuadrar|cuadrar\s+el|refrescar\s+el\s+inventario", re.I),
     "el ajuste se hizo para que el sistema cuadre, sin causa declarada"),
    ("proposito_traslado", re.compile(
        r"para\s+(?:realizar\s+)?(?:un\s+)?traslado|traslad[ao]\s+a\s+la\s+sucursal|"
        r"traspa[sd]|traslado\s+de\s+inventario|enviad[ao]\s+desde|"
        r"desde\s+(?:almacen|cede|sede)", re.I),
     "el ajuste habilita un traslado, no corrige el saldo"),
    ("proposito_despacho", re.compile(
        r"despach|para\s+facturar|poder\s+realizar\s+la\s+factura|"
        r"alimentar\s+sistema", re.I),
     "el ajuste se hizo para poder mover mercancia, no para corregir el saldo"),
    ("declara_cambio", re.compile(
        r"\bcambio\b|\bcanje\b|cambiad[ao]\s+por", re.I),
     "intercambio de mercancia con un cliente o entre codigos"),
    ("declara_disponibilidad", re.compile(
        # El corpus escribe mal esta palabra: disponivilidad, dispoible.
        r"disponib|disponiv|dispoib|se\s+encuentra\s+en\s+almac[eé]n|"
        r"fuera\s+de(?:l)?\s+(?:inventario|sistema)|"
        r"no\s+ten[ií]amos\s+en\s+inventario|f[ií]sicamente\s+s[ií]|"
        r"no\s+contabilizada|no\s+contada", re.I),
     "mercancia que estaba fisicamente pero no en el sistema"),
    ("declara_conteo", re.compile(
        r"conteo\s+(?:c[ií]clico|general)|toma\s+f[ií]sica|recuento|"
        r"inventario\s+general|recontad", re.I),
     "el ajuste dice nacer de un conteo"),
    ("declara_devolucion", re.compile(r"devoluci|devuelt|desmontada", re.I),
     "mercancia que regreso de un cliente o de una ruta"),
    ("declara_facturado", re.compile(
        r"ya\s+(?:fue|estaba)\s+factura|ya\s+fue\s+facturad", re.I),
     "la mercancia salio porque ya se habia facturado"),
    # "no estaban sumadas al inventario", "tenemos 6 fisicamente y no tenemos
    # sumados": misma idea que disponibilidad, escrita de seis formas distintas.
    ("declara_no_sumado", re.compile(
        r"no\s+(?:est[aá]n?|estaban|tenemos|ten[ií]amos|tenimaos)\s+sumad|"
        r"sumad[ao]s?\s+al\s+inventario|no\s+lo\s+ten[ií]amos\s+sumad", re.I),
     "el producto estaba fisicamente pero no sumado al sistema"),
    # El texto que existe pero no dice nada es, en si mismo, un hallazgo de
    # control: el ajuste se registro sin explicacion.
    ("sin_explicacion", re.compile(
        r"^\s*(?:ajuste|movimiento|salida|entrada)[\s\w]{0,28}$", re.I),
     "la observacion existe pero no declara ninguna causa"),
]

# "solicitud de Ramiro", "validada por Jorge Simulado", "requerimiento de Yanet"
RESPONSABLE = re.compile(
    r"(?:solicit(?:ud|ado|ada|a)|requerimiento|validad[ao]|autorizad[ao]|aprobad[ao]|"
    r"pedid[ao]\s+por)\s*(?:de|por|del)?\s+"
    r"([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ]+){0,2})",
    re.IGNORECASE)


def _cita(texto, m, margen=42):
    """Devuelve el fragmento literal alrededor de la coincidencia."""
    i, j = max(0, m.start() - margen), min(len(texto), m.end() + margen)
    frag = texto[i:j].replace("\n", " ").strip()
    return ("…" if i else "") + re.sub(r"\s+", " ", frag) + ("…" if j < len(texto) else "")


def extraer(texto):
    """
    Afirmaciones que el texto sostiene, cada una con su cita.

    No pondera ni descarta: si el texto dice dos cosas contradictorias,
    devuelve las dos. Resolver la contradiccion es de otra capa.
    """
    t = (texto or "").strip()
    if not t:
        return []
    claims = []

    def add(tipo, cita, valor=None):
        claims.append({"tipo": tipo, "cita": cita, "valor": valor})

    improcedente = PATRONES[0][1].search(t)
    for tipo, rx, _ in PATRONES:
        m = rx.search(t)
        if not m:
            continue
        # "no procede" ya niega el movimiento entero: no se lee como error propio
        if tipo == "declara_error" and improcedente and m.start() >= improcedente.start():
            continue
        add(tipo, _cita(t, m))

    for m in CONTEO_WMS.finditer(t):
        add("cita_conteo_wms", _cita(t, m), m.group(0).upper())
    sin_conteos = CONTEO_WMS.sub(lambda m: "#" * len(m.group(0)), t)
    vistos = set()
    for m in DOCUMENTO_ERP.finditer(sin_conteos):
        num = m.group(1) or m.group(2) or m.group(3)
        if num in vistos:
            continue
        vistos.add(num)
        add("cita_documento", _cita(t, m), num)
    for m in ARTICULO.finditer(t):
        add("cita_articulo", _cita(t, m), m.group(0))
    for m in RESPONSABLE.finditer(t):
        add("responsable", _cita(t, m), m.group(1).strip())
    return claims


def analizar(A, col="obs", clave="Documento"):
    """
    Aplica el lector a un conjunto de ajustes y mide su propia cobertura.

    Devuelve las afirmaciones, un resumen por tipo, y la lista de textos que
    no produjeron ninguna. Esa ultima es la que dice cuanto falta.
    """
    if A.empty:
        return {"afirmaciones": pd.DataFrame(), "resumen": {}, "sin_clasificar": []}
    D = A[[clave, col]].drop_duplicates(subset=[clave])
    filas, mudos = [], []
    for r in D.itertuples():
        texto = getattr(r, col) or ""
        cs = extraer(texto)
        if not cs and texto.strip():
            mudos.append((getattr(r, clave), texto[:150]))
        for c in cs:
            filas.append({clave: getattr(r, clave), **c})
    af = pd.DataFrame(filas)
    con_texto = int((D[col].fillna("").str.strip().str.len() > 0).sum())
    resumen = {
        "documentos": len(D),
        "con_observacion": con_texto,
        "sin_observacion": len(D) - con_texto,
        "clasificados": 0 if af.empty else af[clave].nunique(),
        "sin_clasificar": len(mudos),
        "cobertura": round((con_texto - len(mudos)) / con_texto, 3) if con_texto else 0.0,
    }
    if not af.empty:
        resumen["por_tipo"] = af.tipo.value_counts().to_dict()
    return {"afirmaciones": af, "resumen": resumen, "sin_clasificar": mudos}


def tiene_origen(claims):
    """
    Un ajuste tiene origen si cita el conteo o el documento que lo motiva.

    Esta es la correccion que impuso el corpus: buscar solo documentos del
    ERP declaraba huerfanos a los ajustes que citan un conteo del WMS, que
    son la forma normal de referenciar el origen en esta operacion.
    """
    return any(c["tipo"] in ("cita_conteo_wms", "cita_documento", "declara_conteo")
               for c in claims)


def imprimir(res, mostrar_mudos=8):
    r = res["resumen"]
    print("=" * 78)
    print("  LECTURA DE OBSERVACIONES")
    print("=" * 78)
    print(f"  documentos              {r['documentos']:>5}")
    print(f"  con observacion         {r['con_observacion']:>5}")
    print(f"  clasificados            {r['clasificados']:>5}   "
          f"cobertura {r['cobertura'] * 100:.1f}%")
    print(f"  sin clasificar          {r['sin_clasificar']:>5}")
    if r.get("por_tipo"):
        print("\n  afirmaciones por tipo:")
        for t, n in sorted(r["por_tipo"].items(), key=lambda x: -x[1]):
            print(f"     {t:<24}{n:>5}")
    if res["sin_clasificar"] and mostrar_mudos:
        print(f"\n  lo que las reglas no alcanzaron (insumo de la capa de modelo):")
        for doc, txt in res["sin_clasificar"][:mostrar_mudos]:
            print(f"     {doc}  {txt[:96]}")
