# -*- coding: utf-8 -*-
"""
banco_pareo.py - Pruebas del pareo de traslados y recepciones.

Dos partes:
  1. Casos armados a mano, donde la respuesta se sabe de antemano.
  2. PARIDAD con el WMS: los mismos rangos que el clon grabo contra el ERP el
     28/09/2026 (traslados_out.json, recepciones_out.json), corridos aqui con
     los datos de la base, tienen que dar el mismo estado fila por fila. Es la
     prueba de que el port es fiel y de que la base tiene lo que el ERP tenia.

    python banco_pareo.py [ruta de las grabaciones]
"""
import collections
import io
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B     # noqa: E402
import pareo as P    # noqa: E402
import reglas as R   # noqa: E402

GRABACIONES = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"C:\Users\Owner\AppData\Local\Temp\claude\C--Users-Owner-Desktop-App-investigacion-Productos"
    r"\f9672b0c-5e0b-43ec-bc4b-9031df71f570\scratchpad")
HOY = "2026-09-28"           # el dia de la grabacion de traslados: decide «en transito»
HOY_RECEP = "2026-08-28"     # la de recepciones se grabo con «hoy» = el export del WMS: decide «pendiente de Compras»

fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


# ── 1. Lo que se sabe de antemano ────────────────────────────────────────────

def mov(empresa, doc, fecha, alm, clase, accion, codigo, cant, mov=None, nombre=""):
    return {"empresa": empresa, "mov": mov or doc, "doc": doc, "fecha": fecha, "alm": alm, "clase": str(clase),
            "accion": accion, "codigo": codigo, "cant": cant, "nombre": nombre, "producto": ""}


print("\n-- Traslados entre almacenes --")
sal = mov("DPE", "T1", "2026-03-02", 101, 10, "Salida", "A", 10)
ent = mov("DPE", "T1", "2026-03-03", 203, 5, "Entrada", "A", 10)
e1 = lambda rows, **k: P.traslados_internos(rows, "2026-03-01", "2026-03-31", k.get("hoy", "2026-03-31"), dias_transito=k.get("t", 5))  # noqa: E731
debe(e1([sal, ent])[0]["estado"] == "CUADRA", "salida y entrada del mismo documento: CUADRA")
debe(e1([sal], hoy="2026-03-04")[0]["estado"] == "EN TRÁNSITO", "sin entrada y dentro del plazo: EN TRÁNSITO")
debe(e1([sal], hoy="2026-03-04", t=1)[0]["estado"] == "SIN RECIBIR", "con el plazo de Victor (1 dia), lo mismo es SIN RECIBIR")
debe(e1([sal])[0]["estado"] == "SIN RECIBIR", "sin entrada y fuera del plazo: SIN RECIBIR")
debe(e1([sal, dict(ent, cant=6)])[0]["estado"] == "RECIBIDO INCOMPLETO", "entro menos: RECIBIDO INCOMPLETO")
debe(e1([sal, dict(ent, cant=12)])[0]["estado"] == "RECIBIDO DE MÁS", "entro mas: RECIBIDO DE MÁS")
debe(e1([sal, dict(ent, cant=4), dict(ent, cant=6, fecha="2026-03-04")])[0]["estado"] == "CUADRA EN VARIAS ENTRADAS", "en dos entradas: CUADRA EN VARIAS ENTRADAS")
debe(e1([sal, dict(ent, fecha="2026-03-12")])[0]["estado"] == "RECIBIDO TARDE", "a los 10 dias: RECIBIDO TARDE")
debe(e1([sal, dict(ent, fecha="2026-03-12")])[0]["dias"] == 10, "y dice cuantos dias")
# El cierre cuenta dias HABILES: el viernes 2026-10-02 no esta «sin recibir» el domingo 04.
vie = mov("DPE", "T2", "2026-10-02", 101, 10, "Salida", "A", 10)
habil = lambda a, b: None if not a or not b else sum(1 for d in range(P.dia(a) + 1, P.dia(b) + 1) if __import__("datetime").date.fromordinal(d).weekday() < 5)  # noqa: E731
f1 = lambda hoy, fn=None: P.traslados_internos([vie], "2026-10-01", "2026-10-31", hoy, dias_transito=1, dias_fn=fn)[0]["estado"]  # noqa: E731
debe(f1("2026-10-04") == "SIN RECIBIR", "en dias de calendario (el WMS), lo del viernes esta SIN RECIBIR el domingo")
debe(f1("2026-10-04", habil) == "EN TRÁNSITO" and f1("2026-10-05", habil) == "EN TRÁNSITO", "en dias habiles sigue EN TRÁNSITO el domingo y el lunes")
debe(f1("2026-10-06", habil) == "SIN RECIBIR", "y es SIN RECIBIR el martes, al segundo dia habil")

print("\n-- Traslados entre empresas --")
S = [mov("DPE", "S1", "2026-03-02", 101, 27, "Salida", "A", 10, mov="m1"), mov("DPE", "S1", "2026-03-02", 101, 27, "Salida", "B", 5, mov="m1")]
E = [mov("OPT", "E1", "2026-03-02", 102, 30, "Entrada", "A", 10, mov="m2"), mov("OPT", "E1", "2026-03-02", 102, 30, "Entrada", "B", 5, mov="m2")]
nom = lambda lin, otras=None: P.nombrar_inter(P.conciliar_inter(lin, otras or []), "2026-03-01", "2026-03-31", "2026-03-31")  # noqa: E731
r = nom(S + E)
debe(len(r) == 2 and all(x["estado"] == "CUADRA" for x in r), "el documento entero en la otra empresa, misma clase: CUADRA")
debe(r[0]["doc_entrada"] == "E1" and r[0]["destino"] == 102, "con su documento de entrada y su almacen")
r = nom(S + [dict(e, clase="28") for e in E])
debe(all(x["estado"] == "CUADRA CON CLASE EQUIVOCADA" for x in r), "entro con la clase 28 en vez de la 30: CUADRA CON CLASE EQUIVOCADA")
r = nom(S + [dict(E[0], codigo="A", cant=10), dict(E[1], codigo="C", cant=5)])
debe(sorted(x["estado"] for x in r) == ["CUADRA", "CÓDIGO CAMBIADO"], "B entro como C: CÓDIGO CAMBIADO (y A cuadra)")
r = nom(S + E + [dict(e, mov="m3", doc="E2", fecha="2026-03-03") for e in E])
debe(collections.Counter(x["estado"] for x in r) == {"CUADRA": 2, "ENTRADA DUPLICADA": 2}, "la misma entrada al dia siguiente: ENTRADA DUPLICADA")
r = nom(S + [dict(e, empresa="DPE", alm=101) for e in E])
debe(all(x["estado"] == "CORREGIDO EN LA MISMA EMPRESA" for x in r), "salida y entrada iguales en la misma empresa: CORREGIDO EN LA MISMA EMPRESA")
r = nom(E, [mov("DPE", "V9", "2026-03-02", 101, 6, "Salida", "A", 10, nombre="Venta"), mov("DPE", "V9", "2026-03-02", 101, 6, "Salida", "B", 5, nombre="Venta")])
debe(all(x["estado"] == "SALIDA CON OTRA CLASE" for x in r), "entrada explicada por una venta de la otra empresa: SALIDA CON OTRA CLASE")
r = nom(E)
debe(all(x["estado"] == "ENTRADA SIN SALIDA" for x in r), "entrada sin nada que la explique: ENTRADA SIN SALIDA")
r = nom(S + [dict(e, fecha="2026-03-12") for e in E])
debe(all(x["estado"] == "RECIBIDO TARDE" for x in r), "recibido a los 10 dias: RECIBIDO TARDE")
r = nom(S)
debe(all(x["estado"] == "SIN RECIBIR" for x in r), "salida sin entrada: SIN RECIBIR")
r = nom(S + [E[0]])
debe(sorted(x["estado"] for x in r) == ["CUADRA", "SIN RECIBIR"], "entro un renglon de dos: A cuadra, B sin recibir")

print("\n-- Recepciones --")
def tarea(id, fecha, alm, lineas, tecleadas=None, estado="Cerrado", logistica="Exportado ERP", ordenes=None):
    return {"id": id, "fecha": fecha, "dia": P.dia(fecha), "alm": str(alm), "edificio": P.edificio(alm), "proveedor": "PROV",
            "estado": estado, "estado_logistica": logistica, "ordenes": {o: 1 for o in (ordenes or [])},
            "lineas": [{"articulo": a, "descripcion": "", "esperado": e, "recibido": rc, "averia": 0.0} for a, e, rc in lineas],
            "tecleadas": [{"doc": d, "entrada": e, "archivo": ""} for d, e in (tecleadas or [])], "docs": [], "fotos": []}
def cab(emp, id, suc, fecha, orden="", factura="", estado="Completa"):
    return {"emp": emp, "id": str(id), "suc": str(suc), "fecha": fecha, "orden": orden, "factura": factura, "ncf": "", "fecha_factura": "", "proveedor": "PROV", "estado": estado}
def lin(emp, id, tipo, master, cant, alm, kardex=""):
    return {"emp": emp, "tipo": tipo, "id": str(id), "master": master, "nombre": "", "cant": cant, "oferta": 0.0, "kardex": kardex, "alm": str(alm)}
def corre(tareas, cabs, lins, primera=None, hoy="2026-03-31"):
    res = P.conciliar_recepciones(tareas, cabs, lins)
    return P.filas_recepcion(res, "2026-03-01", "2026-03-31", hoy, primera or {"101": "2026-01-01", "202": "2026-01-01"})
est = lambda filas: {(f["07_CONTEO"], f["02_ARTICULO"]): f["05_ESTADO"] for f in filas}  # noqa: E731

f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, 10)], [("F100", "500")])],
          [cab("DPE", 500, 101, "2026-03-02", factura="F100")], [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 500, "M", "A", 10, 101, "2026-03-02")])
debe(est(f) == {("R1", "A"): "CONCILIADO"}, "la entrada tecleada, exacta: CONCILIADO")
f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, 8)], [("F100", "500")])],
          [cab("DPE", 500, 101, "2026-03-02", factura="F100")], [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 500, "M", "A", 10, 101, "2026-03-02")])
debe(est(f) == {("R1", "A"): "BRECHA"} and f[0]["12_DIFF"] == -2, "el ERP entro 10 y Logistica confirmo 8: BRECHA de -2")
f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, 10)])], [], [])
debe(est(f) == {("R1", "A"): "EN WMS SIN ERP"}, "confirmado en el WMS y ninguna entrada del ERP: EN WMS SIN ERP")
f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, 10)], logistica="")], [], [], hoy="2026-03-05")
debe(est(f) == {("R1", "A"): "PENDIENTE DE COMPRAS"}, "lo mismo con la recepcion sin cerrar y de hace 3 dias: PENDIENTE DE COMPRAS")
f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, 10)], logistica="")], [], [], hoy="2026-03-20")
debe(est(f) == {("R1", "A"): "EN WMS SIN ERP"} and "no ha cerrado la recepción en 18 días" in f[0]["21_LECTURA"],
     "y a los 18 dias ya no es pendiente: EN WMS SIN ERP, diciendo cuantos dias lleva Compras sin cerrarla")
f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, None)])], [], [])
debe(est(f) == {("R1", "A"): "SIN CONFIRMAR EN WMS"}, "Logistica no confirmo: SIN CONFIRMAR EN WMS")
f = corre([], [cab("DPE", 500, 101, "2026-03-02")], [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 500, "M", "A", 10, 101, "2026-03-02")])
debe(est(f) == {("—", "A"): "SIN REGISTRO WMS"}, "entrada del ERP que ningun WMS registro: SIN REGISTRO WMS")
f = corre([], [cab("DPE", 500, 101, "2026-03-02")], [lin("DPE", 500, "D", "A", 10, 101)], primera={"101": "2026-03-15"})
debe(not f, "pero antes de la primera recepcion del WMS en ese almacen no es una falta")
# El WMS de la base llega hasta un dia (el clon se quedo en el 21/09): de ese
# dia en adelante una compra sin recepcion no es una falta, es que no se sabe.
res = P.conciliar_recepciones([], [cab("DPE", 500, 101, "2026-03-20"), cab("DPE", 501, 101, "2026-03-10"), cab("DPE", 502, 101, "2026-03-18")],
                              [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 501, "D", "B", 5, 101), lin("DPE", 502, "D", "C", 7, 101)])
f = P.filas_recepcion(res, "2026-03-01", "2026-03-31", "2026-03-31", {"101": "2026-01-01"}, "2026-03-18")
debe(est(f) == {("—", "B"): "SIN REGISTRO WMS"} and res["pendientes_wms"] == {"DPE|500": 1, "DPE|502": 1},
     "con el WMS al 18/03: la compra del 10 es SIN REGISTRO, las del 18 y el 20 quedan pendientes y no se acusan")
f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, 10)], [("F100", "500")], estado="Cancelado")],
          [cab("DPE", 500, 101, "2026-03-02", factura="F100")], [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 500, "M", "A", 10, 101, "2026-03-02")])
debe(est(f) == {("R1", "A"): "CANCELADA CON ENTRADA ERP"}, "la tarea cancelada cita una entrada que si entro: CANCELADA CON ENTRADA ERP")
f = corre([tarea("R1", "2026-03-05", 101, [("A", 10, 10)], [("F100", "500")])],
          [cab("DPE", 500, 101, "2026-03-02", factura="F100")], [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 500, "M", "A", 10, 101, "2026-03-02")])
debe(f[0]["05_ESTADO"] == "CONCILIADO" and f[0]["24_DIAS_ERP_ANTES_DEL_WMS"] == 3, "el ERP la registro 3 dias antes de llegar: concilia, y lo dice")
f = corre([tarea("R1", "2026-03-02", 101, [("A", 10, 10)], ordenes=["77"])],
          [cab("DPE", 500, 101, "2026-03-03", orden="77")], [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 500, "M", "A", 10, 101, "2026-03-03")])
debe(est(f) == {("R1", "A"): "CONCILIADO"} and "no tecleó" in f[0]["21_LECTURA"], "sin teclear, por la orden: CONCILIADO y lo dice")
# La entrada 10104799 decia sucursal 101 y su compra entro en el 202: no es lo
# mismo que no haber entrado, y la lectura tiene que decir en cual.
f = corre([], [cab("DPE", 500, 101, "2026-03-02")], [lin("DPE", 500, "D", "A", 10, 101), lin("DPE", 500, "M", "A", 10, 202, "2026-03-02")])
debe(est(f) == {("—", "A"): "SIN REGISTRO WMS"} and "almacén 202, no en el 101" in f[0]["21_LECTURA"],
     "la entrada movio inventario en otro almacen: se dice cual")
f = corre([], [cab("DPE", 500, 101, "2026-03-02")], [lin("DPE", 500, "D", "A", 10, 101)])
debe("La entrada no movió inventario" in f[0]["21_LECTURA"], "y si no movio en ninguno, tambien se dice")

# ── 2. Paridad con el WMS ────────────────────────────────────────────────────

def paridad_traslados(cur, caso):
    desde, hasta = caso["filtros"]["fechaInicio"], caso["filtros"]["fechaFin"]
    I, X, O, nombres = R.filas_traslados(cur, desde, hasta)
    aqui = P.traslados_internos(I, desde, hasta, HOY, dias_transito=P.DIAS_TRANSITO) + \
        P.nombrar_inter(P.conciliar_inter(X, O), desde, hasta, HOY, nombres, dias_transito=P.DIAS_TRANSITO)
    if caso["filtros"].get("sucursal"):
        alms = {101, 102} if caso["filtros"]["sucursal"] in ("101", "102") else {int(caso["filtros"]["sucursal"])}
        aqui = [d for d in aqui if d["entre_empresas"] or d["origen"] in alms or d["destino"] in alms]
    if caso["filtros"].get("soloAbiertos"):
        return None
    mio = collections.Counter((d["empresa"], d["doc"], d["codigo"], d["estado"]) for d in aqui)
    suyo = collections.Counter((r["03_EMPRESA"], str(r["02_DOC"]), P.cod(r["06_CODIGO"]), r["15_ESTADO"]) for r in caso["res"]["data"])
    return mio, suyo, aqui


def paridad_recepciones(cur, caso):
    desde, hasta = caso["filtros"]["fechaInicio"], caso["filtros"]["fechaFin"]
    tareas, cab, lin, primera = R.filas_recepciones(cur, desde, hasta, margen=0)   # el WMS lee solo las tareas del rango
    res = P.conciliar_recepciones(tareas, cab, lin)
    filas = P.filas_recepcion(res, desde, hasta, HOY_RECEP, primera)
    if caso["filtros"].get("sucursal"):
        alms = {"101", "102"} if caso["filtros"]["sucursal"] in ("101", "102") else {caso["filtros"]["sucursal"]}
        filas = [f for f in filas if str(f["04_ALM"]) in alms]
    # Sin 06_ENTRY_IDS en la llave: el WMS solo conserva la primera cabecera
    # (ver _unicos en pareo.py); la fila del ERP sin WMS lleva «—» en 07_CONTEO
    # y se distingue por articulo y cantidad. La cantidad va como %g: en JSON es
    # 400 y en Python 400.0, y eso no es una diferencia.
    q = lambda v: "%g" % float(v or 0)   # noqa: E731
    mio = collections.Counter((f["07_CONTEO"], P.cod(f["02_ARTICULO"]), q(f["10_QTY_ERP_TOT"]), f["05_ESTADO"]) for f in filas)
    suyo = collections.Counter((r["07_CONTEO"], P.cod(r["02_ARTICULO"]), q(r["10_QTY_ERP_TOT"]), r["05_ESTADO"]) for r in caso["res"]["data"])
    return mio, suyo, filas


def recorte_estable(cur, largo, corto):
    """
    El rango corto tiene que dar lo mismo que el largo recortado a sus fechas:
    con el margen de tareas, donde empieza o acaba el rango no cambia el pareo.
    """
    def filas(desde, hasta):
        tareas, cab, lin, primera = R.filas_recepciones(cur, desde, hasta)
        res = P.conciliar_recepciones(tareas, cab, lin)
        return P.filas_recepcion(res, desde, hasta, HOY_RECEP, primera)
    llave = lambda f: (f["01_FECHA"], f["07_CONTEO"], f["06_ENTRY_IDS"], P.cod(f["02_ARTICULO"]), f["05_ESTADO"])   # noqa: E731
    a = collections.Counter(llave(f) for f in filas(*largo) if corto[0] <= f["01_FECHA"] <= corto[1])
    b = collections.Counter(llave(f) for f in filas(*corto))
    return a, b


def comparar(nombre, mio, suyo, minimo):
    comunes = sum((mio & suyo).values())
    total = sum(suyo.values())
    print("  %s: el WMS dio %d filas, aqui %d; iguales en llave y estado: %d (%.1f%%)"
          % (nombre, total, sum(mio.values()), comunes, 100.0 * comunes / max(total, 1)))
    solo_suyo = suyo - mio
    solo_mio = mio - suyo
    por_estado = collections.Counter(k[-1] for k in solo_suyo.elements())
    if por_estado:
        print("     el WMS y no aqui, por estado: %s" % dict(por_estado))
    for k in list(solo_suyo.elements())[:6]:
        print("        WMS  %s" % (k,))
    for k in list(solo_mio.elements())[:6]:
        print("        aqui %s" % (k,))
    debe(comunes >= minimo * total, "%s: al menos el %d%% igual al WMS" % (nombre, int(minimo * 100)))


print("\n-- Paridad con el WMS: traslados --")
if (GRABACIONES / "traslados_out.json").exists() and (GRABACIONES / "recepciones_out.json").exists():
    tr = json.load(io.open(GRABACIONES / "traslados_out.json", encoding="utf-8"))
    re_ = json.load(io.open(GRABACIONES / "recepciones_out.json", encoding="utf-8"))
else:
    # 10/11: las grabaciones del WMS (28/08 y 28/09) vivian en una carpeta temporal que ya no existe. Sin ellas esta
    # paridad no se mide; se pasa la carpeta como argumento si se vuelven a grabar. No cuenta como falla.
    print("  --  sin las grabaciones del WMS en %s: la paridad de traslados y recepciones no se mide (no cuenta como falla)" % GRABACIONES)
    tr, re_ = [], []
with B.conexion() as con:
    cur = con.cursor()
    for caso in tr:
        r = paridad_traslados(cur, caso)
        if r is None:
            continue
        comparar("traslados «%s»" % caso["nombre"], r[0], r[1], 0.98)
    print("\n-- Paridad con el WMS: recepciones --")
    for caso in re_:
        if not caso["res"].get("data"):
            continue
        r = paridad_recepciones(cur, caso)
        # El WMS se grabo el 28/08 y la base tiene la instantanea del 29/09: la
        # ultima semana de agosto todavia estaba abierta en el WMS al grabar
        # (seis «pendiente de Compras» que un mes despues ya son brecha o sin ERP,
        # y entradas que despues alguien registro en una tarea). Sobre el ano
        # entero eso pesa poco; sobre «agosto, 101» es la mitad de lo que hay.
        comparar("recepciones «%s»" % caso["nombre"], r[0], r[1], 0.97 if caso["nombre"].startswith("enero") else 0.90)
        if caso["nombre"].startswith("enero a agosto"):
            print("     estados aqui: %s" % dict(collections.Counter(k[-1] for k in r[0].elements())))
            print("     estados WMS:  %s" % dict(collections.Counter(k[-1] for k in r[1].elements())))

    print("\n-- R04: donde empieza el rango no cambia el pareo --")
    for corto in (("2026-06-08", "2026-06-14"), ("2026-07-16", "2026-07-22"), ("2026-08-03", "2026-08-09")):
        a, b = recorte_estable(cur, ("2026-04-01", "2026-09-15"), corto)
        for k in list((a - b).elements())[:3]:
            print("        solo en el largo %s" % (k,))
        for k in list((b - a).elements())[:3]:
            print("        solo en el corto %s" % (k,))
        debe(a == b and sum(a.values()) > 0, "la semana del %s al %s sola da las mismas %d filas que dentro de abril a septiembre" % (corto[0], corto[1], sum(b.values())))

print("\n-- Los dias habiles del calendario operativo --")
with B.conexion() as con:
    dh = R._dias_habiles_fn(con.cursor())
    debe(dh("2026-10-02", "2026-10-04") == 0 and dh("2026-10-02", "2026-10-05") == 1, "del viernes al domingo, cero dias habiles; al lunes, uno")
    debe(dh("2026-10-01", "2026-10-05") == 2 and dh("2026-10-05", "2026-10-02") == -1, "del jueves al lunes, dos; hacia atras, negativo")
    debe(dh("", "2026-10-05") is None and dh(__import__("datetime").date(2026, 10, 2), "2026-10-05") == 1, "sin fecha no hay cuenta; acepta fechas y textos")

print("\n=== PAREO: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
