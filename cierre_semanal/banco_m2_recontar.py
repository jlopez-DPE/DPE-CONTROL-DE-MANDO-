# -*- coding: utf-8 -*-
"""
banco_m2_recontar.py — El banco de la pieza 4.6 de M2 (09/12/2026): el recuento pedido desde el Centro de mando y el
numero del SIC del ajuste, con el conteo del WMS.

    .venv\\Scripts\\python.exe banco_m2_recontar.py

Respuestas de quien opera del 09/12/2026 («a, a, a, a»): la tarea de recuento nace cuando el cierre acepta «Pedir
recuento»; el numero del SIC de un conteo «Cerrado con ajuste» entra solo desde el caso; la causa del ajuste se pide en
«Pedir el ajuste»; sin conteo AUTOPRUEBA (el cierre lee los conteos del original, no los del clon).

Dos partes:
  1. Sin base: el motor (un recuento a la vez, solo con producto, la causa del ajuste), en que va un recuento por los
     estados de sus tareas, y como se reconocen sus tareas.
  2. Contra la base del cierre, DENTRO DE UNA TRANSACCION QUE SE DESHACE AL FINAL, en la capa «original» (vacia en el clon)
     y con un caso R12 de verdad: el recuento entra y manda su tarea al WMS; una tarea de mentira en la copia del WMS
     (abierta, cerrada sin cuadrar, cancelada); el caso que vuelve a su dueño; lo que no cuenta (otra persona, antes de la
     accion, el caso ya cerrado, la capa de prueba); y el numero del SIC que el WMS copia al conteo. Al terminar no queda
     nada. No toca el SIC, ni Drive, ni el WMS.

No corre la parte 2 si el cierre esta corriendo (logs/ciclo.lock) ni a menos de 3 minutos de su proxima vuelta. Cada consulta
tiene freno de 20 segundos. Lo que imprime: OK/MAL y cuentas; ni nombres, ni productos, ni numeros de usuario de verdad.
"""
import contextlib
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

import base as B
import m2
import m2_buzon as MB
import m2_escalera as ME
import mando as M

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
FRENO_S = 20
DINERO = re.compile(r"monto|rd|costo|precio|valor|riesgo", re.I)
fallas = 0


def bien(cond, msg):
    global fallas
    print(("OK    " if cond else "MAL   ") + msg)
    if not cond:
        fallas += 1


def cerca_de_la_vuelta(margen_s=180):
    """¿Hay una vuelta del cierre corriendo, o la próxima arranca en menos de `margen_s`? (como banco_m2_buzon.py)"""
    if (AQUI / "logs" / "ciclo.lock").exists():
        return True
    ahora = dt.datetime.now()
    try:
        v = json.loads((AQUI / "logs" / "vueltas.json").read_text(encoding="utf-8"))
        prox = dt.datetime.strptime(str(v["completa"]["inicio"])[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, KeyError, TypeError):
        return ahora.minute % 30 in range(9, 21)
    while prox <= ahora:
        prox += dt.timedelta(minutes=30)
    return (prox - ahora).total_seconds() < margen_s


def llaves_de_dinero(o):
    """Las llaves con nombre de dinero en cualquier parte de `o`."""
    if isinstance(o, dict):
        return [k for k in o if DINERO.search(str(k))] + [x for v in o.values() for x in llaves_de_dinero(v)]
    if isinstance(o, list):
        return [x for v in o for x in llaves_de_dinero(v)]
    return []


# ── 1. Sin base ──────────────────────────────────────────────────────────────
print("== 1. El motor: un recuento a la vez, solo con producto, y la causa del ajuste")
LINEA = [("A1", 202, -3.0)]


def caso(**k):
    base = dict(caso="|R12-B46", almacen="202", dueno="2021", nivel4="2", encargado="2021", firma_titular="A11",
                firma_alterno="10", firma_desde=5000, registra="2", registra_alterno="32", contaron=["2022"], monto=1200.0, lineas=LINEA)
    base.update(k)
    return m2.Caso(**base)


r = m2.decidir("recontar", "2021", {"persona": "2024"}, caso(), m2.Estado())
bien(r.aceptada and r.despues.estado == "en_recuento" and r.despues.recuento_a == "2024", "abierto y con producto: el recuento entra (%r)" % r)
r2 = m2.decidir("recontar", "2021", {"persona": "2025"}, caso(), r.despues)
bien(not r2.aceptada and "Ya hay un recuento pedido al usuario 2024" in r2.motivo, "en recuento, otro recuento no entra: «%s»" % r2.motivo)
r3 = m2.decidir("recontar", "2021", {"persona": "2024"}, caso(lineas=[]), m2.Estado())
bien(not r3.aceptada and "no tiene producto" in r3.motivo, "un caso sin producto no admite recuento: «%s»" % r3.motivo)
bien("recontar" not in m2.puede(caso(), r.despues).get("2021", []) and "ajustar" in m2.puede(caso(), r.despues).get("2021", []),
     "en recuento, el dueño ya no ve «Pedir recuento», pero puede pedir el ajuste o justificar")
bien("recontar" not in m2.puede(caso(lineas=[]), m2.Estado()).get("2021", []), "sin producto, nadie ve «Pedir recuento»")
a = m2.decidir("ajustar", "2021", {"causa": "Avería, merma o vencido"}, caso(), m2.Estado())
bien(a.aceptada and a.detalle == "Avería, merma o vencido", "«Pedir el ajuste» guarda su causa (%r)" % a)
bien(m2.AJUSTAR_PIDE_CAUSA is True, "desde la 153 (publicada el 10/12/2026) el cierre exige la causa (AJUSTAR_PIDE_CAUSA = True)")
_PIDE_ANTES = m2.AJUSTAR_PIDE_CAUSA
try:
    m2.AJUSTAR_PIDE_CAUSA = True
    sin = m2.decidir("ajustar", "2021", {}, caso(), m2.Estado())
    bien(not sin.aceptada and sin.motivo == "Falta la causa.", "con AJUSTAR_PIDE_CAUSA, sin causa no entra")
    bien(m2.puede(caso(), m2.Estado()).get("2021") == ["recontar", "justificar", "ajustar"], "y el botón se sigue publicando (la causa la pide la ventana)")
    m2.AJUSTAR_PIDE_CAUSA = False
    bien(m2.decidir("ajustar", "2021", {}, caso(), m2.Estado()).aceptada,
         "con el interruptor apagado (si el clon vuelve a la 152), el ajuste sin causa entra")
finally:
    m2.AJUSTAR_PIDE_CAUSA = _PIDE_ANTES

print("== 1b. En qué va un recuento, por los estados de sus tareas en el WMS")
F = m2.fin_de_recuento
bien(F([]) == "pedido", "sin tarea todavía: «pedido»")
bien(F(["Abierto"]) == "en_curso" and F(["Cerrado", "Abierto"]) == "en_curso" and F(["Conteo Iniciado"]) == "en_curso",
     "con alguna abierta (o reenviada con su tarea nueva abierta): «en curso»")
bien(F(["Cancelado - No Cumplimiento"]) == "no_hecho" and F(["Cancelado", "Cancelado - No Cumplimiento"]) == "no_hecho",
     "todas canceladas (a las 120 horas o por el usuario 1): «no se hizo»")
bien(F(["Cerrado con Ajuste"]) == "hecho" and F(["Finalizado"]) == "hecho" and F(["Cerrado", "Cancelado - No Cumplimiento"]) == "hecho",
     "terminadas y alguna contada: «hecho»")

print("== 1c. Cuáles son sus tareas")
D0 = dt.datetime(2026, 12, 9, 10, 0)
REF = MB.referencia_recuento({"id": "|R12-B46", "codigo": "R12-B46"})
bien(REF == "Centro de mando · R12-B46" and MB.referencia_recuento({"id": "R04|X"}) == "Centro de mando · R04|X",
     "la referencia lleva el código del caso (o su llave si no tiene código)")
TAREAS = {
    "RCT-1": {"ref": REF, "padre": "REC-0", "creado": D0 + dt.timedelta(minutes=20), "estado": "Cerrado", "asignado": "2024"},
    "RCT-2": {"ref": "Recuento de RCT-1", "padre": "RCT-1", "creado": D0 + dt.timedelta(hours=5), "estado": "Abierto", "asignado": "2024"},
    "RCT-3": {"ref": REF, "padre": "REC-0", "creado": D0 + dt.timedelta(minutes=20), "estado": "Abierto", "asignado": "2025"},
    "RCT-4": {"ref": REF, "padre": "REC-0", "creado": D0 - dt.timedelta(days=1), "estado": "Abierto", "asignado": "2024"},
    "RCT-5": {"ref": "Centro de mando · R12-OTRO", "padre": "REC-9", "creado": D0 + dt.timedelta(minutes=20), "estado": "Abierto", "asignado": "2024"},
}
bien(MB.tareas_del_recuento(TAREAS, REF, "2024", D0) == ["RCT-1", "RCT-2"],
     "la suya y la que salió al reenviarla; no la de otra persona, ni una de antes de la acción, ni la de otro caso (%r)"
     % MB.tareas_del_recuento(TAREAS, REF, "2024", D0))

# ── 2. Contra la base ────────────────────────────────────────────────────────
if cerca_de_la_vuelta():
    print("\nEl cierre está corriendo o su próxima vuelta arranca en menos de 3 minutos: la parte 2 no corre ahora.")
    print("FALLAS: %d" % fallas if fallas else "SOLO LA PARTE 1: sin fallas")
    sys.exit(1 if fallas else 2)

print("== 2. Contra la base del cierre (todo se deshace al final, en la capa «original»)")
DUENO, PERSONA, OTRA = "X461", "X462", "X463"     # usuarios que no existen en el WMS


def lotes(nombre):
    texto = (AQUI / "sql" / nombre).read_text(encoding="utf-8")
    return [x.strip() for x in re.split(r"(?im)^\s*GO\s*$", texto) if x.strip()]


def buzon_en(carpeta, filas, origen="original"):
    (Path(carpeta) / MB.ARCHIVO_BUZON).write_text(json.dumps({"formato": MB.FORMATO_BUZON, "origen": origen, "generado": "2026-12-09 10:00:00",
                                                             "filas": filas}), encoding="utf-8")


def fila(i, accion, usuario, caso_, ts, **datos):
    return {"id": "B46-%d" % i, "ts": ts.strftime("%Y-%m-%d %H:%M:%S"), "usuario": usuario, "caso": caso_, "accion": accion, "datos": datos}


pila = contextlib.ExitStack()
con = pila.enter_context(B.conexion(autocommit=False))
con.timeout = FRENO_S
cur = con.cursor()
try:
    if cur.execute("SELECT SCHEMA_ID('m2')").fetchone()[0] is None:
        for lote in lotes("15_m2.sql"):
            cur.execute(lote)
    if not ME.hay_capa(cur):
        for lote in lotes("16_m2_escalera.sql"):
            cur.execute(lote)
    for tabla_m2 in ("m2.escalera", "m2.evento", "m2.caso", "m2.accion", "m2.parametro"):
        cur.execute("DELETE FROM " + tabla_m2 + " WHERE origen = 'original'")
    p, habil = M.parametros(cur), M.calendario(cur)
    rev = M.revision(cur)
    ref = (rev or {}).get("inicio") or dt.datetime.now().replace(microsecond=0)
    crudos, detalle, nombres, exc = M.leer_casos(cur)
    casos = [M.armar_caso(c_, detalle.get(c_["caso"], []), ref, habil, p, nombres, exc) for c_ in crudos]
    renglones = MB.renglones_de_los_casos(cur)
    k = next((c_["id"] for c_ in casos if c_["regla"] == "R12" and c_["productos"] == 1 and not c_.get("en_espera_de")
              and (renglones.get(c_["id"]) or {}).get("lineas") and (renglones.get(c_["id"]) or {}).get("conteos")), None)
    if not k:
        bien(False, "hay al menos un caso R12 con producto y conteo para probar (hoy no hay ninguno)")
        raise SystemExit(1)
    for c_ in casos:
        if c_["id"] == k:
            c_["dueno"] = DUENO
    K = next(c_ for c_ in casos if c_["id"] == k)
    REFK = MB.referencia_recuento(K)
    datos = {"revision": {"hora": ref.strftime("%Y-%m-%d %H:%M:%S")}, "plazo_dias": p["plazo_dias"], "rezago_dias": p["rezago_dias"],
             "fecha_arranque": "", "casos": casos, "montos": M.tramos_de_monto(casos, p["topes"]), "kpi_edificio": M.kpi_edificio(casos, None),
             "repartir": M.cuadro_repartir(casos)}
    carpetas = [c_ for c_ in M.carpetas() if (c_ / M.ARCHIVO_WMS).is_file()]
    tabla = dict(M.leer_tabla(carpetas[0]) if carpetas else M.tabla_vacia("sin_tabla"), estado="ok")
    ahora = dt.datetime.now().replace(microsecond=0)
    hace = ahora - dt.timedelta(minutes=5)

    # 2a. El dueño pide el recuento: entra y le manda al WMS su tarea
    with tempfile.TemporaryDirectory() as t:
        buzon_en(t, [fila(1, "recontar", DUENO, k, hace, persona=PERSONA)])
        out = MB.atender(cur, t, datos, tabla, ahora=ahora)
    m = out["m2"]
    acc = next((x for x in m["acciones"] if x["id"] == "B46-1"), {})
    bien(m["estado"] == "ok" and acc.get("estado") == "aceptada", "el recuento del dueño entra (%s)" % MB.nota(out))
    tarea = acc.get("tarea") or {}
    conteos_k = sorted((renglones.get(k) or {}).get("conteos") or [])
    bien(tarea.get("referencia") == REFK and tarea.get("persona") == PERSONA and tarea.get("padre") in conteos_k,
         "su respuesta lleva la tarea: la referencia del caso, a quién y el conteo del caso como padre")
    arts = {MB.P.cod(a_) for a_, _al, _d in renglones[k]["lineas"]}
    bien(len(tarea.get("articulos") or []) == 1 and MB.P.cod(tarea["articulos"][0]["articulo"]) in arts and tarea.get("almacen") == str(K["almacen"]),
         "con el producto del caso y su almacén (%s)" % tarea.get("almacen"))
    bien(not llaves_de_dinero(tarea), "la tarea no lleva montos")
    pk = next(c_ for c_ in out["casos"] if c_["id"] == k)
    bien(pk["m2_estado"] == "en_recuento" and (pk.get("m2_recuento") or {}).get("estado") == "pedido"
         and pk["m2_recuento"]["texto"] == "Recuento pedido al usuario %s." % PERSONA,
         "el caso dice «en recuento» y «Recuento pedido al usuario …»: el WMS todavía no muestra la tarea")
    bien(PERSONA not in [x for v in (pk["m2_puede"] or {}).values() for x in v] and "recontar" not in (pk["m2_puede"] or {}).get(DUENO, []),
         "y el dueño ya no ve «Pedir recuento» mientras tanto")
    bien(m.get("recuento", {}).get("pedidos") == 1, "m2.recuento lo cuenta (%r)" % m.get("recuento"))
    otros = [c_ for c_ in out["casos"] if c_["id"] != k and c_.get("m2_recuento")]
    bien(not otros, "ningún otro caso lleva m2_recuento")

    # 2b. La tarea aparece en la copia del WMS, abierta; luego otra persona, y una de antes de la acción
    lote = cur.execute("""SELECT TOP 1 extraccion_id FROM ctl.extraccion WHERE fuente = 'WMS' AND estado = 'ok'
                          ORDER BY extraccion_id DESC""").fetchone()[0]

    def tarea_wms(n, conteo, estado, asignado, creado, ref_=REFK, padre=None):
        v = {"ConteoID": conteo, "FechaCreacion": creado.strftime("%Y-%m-%d %H:%M:%S") + ".000", "TipoOrigen": "Recuento",
             "ReferenciaOrigen": ref_, "AlmacenID": str(K["almacen"]), "Estado": estado, "UsuarioAsignado": asignado,
             "ConteoPadreID": padre if padre is not None else tarea.get("padre", "")}
        cur.execute("DELETE FROM stg.wms_hoja WHERE extraccion_id = ? AND hoja = 'WMS_Conteos_Header' AND fila_hoja = ?", lote, 990000 + n)
        cur.execute("""INSERT INTO stg.wms_hoja (extraccion_id, hoja, fila_hoja, hash_fila, valores, extraido_ts)
                       VALUES (?, 'WMS_Conteos_Header', ?, ?, ?, SYSDATETIME())""", lote, 990000 + n, "0" * 64, json.dumps(v))

    tarea_wms(1, "RCT-B46-1", "Abierto", PERSONA, hace + dt.timedelta(minutes=12))
    tarea_wms(2, "RCT-B46-2", "Cerrado con Ajuste", OTRA, hace + dt.timedelta(minutes=12))
    tarea_wms(3, "RCT-B46-3", "Cerrado con Ajuste", PERSONA, hace - dt.timedelta(days=2))
    t1 = ahora + dt.timedelta(minutes=30)
    rc, cuenta = MB.recuentos(cur, "original", casos, t1)
    bien(rc.get(k, {}).get("estado") == "en_curso" and rc[k]["tareas"] == ["RCT-B46-1"] and rc[k]["texto"] == "Recuento pedido al usuario %s · abierto." % PERSONA,
         "la tarea abierta: «en curso», solo la suya (ni la de otra persona ni una de antes) (%r)" % rc.get(k, {}).get("tareas"))
    bien(MB.estado_de(cur, "original", k).estado == "en_recuento" and cuenta["vuelven"] == 0, "y el caso sigue «en recuento»")

    # 2c. Se cierra sin cuadrar: el caso vuelve a su dueño, una sola vez
    tarea_wms(1, "RCT-B46-1", "Cerrado con Ajuste", PERSONA, hace + dt.timedelta(minutes=12))
    t2 = t1 + dt.timedelta(minutes=30)
    rc, cuenta = MB.recuentos(cur, "original", casos, t2)
    e = MB.estado_de(cur, "original", k)
    ev = cur.execute("""SELECT accion, usuario, antes, despues, accion_id FROM m2.evento
                        WHERE origen = 'original' AND caso = ? AND accion LIKE 'recuento[_]%'""", k).fetchall()
    bien(e.estado == "abierto" and not e.recuento_a and cuenta["vuelven"] == 1, "cerrada sin cuadrar: el caso vuelve «abierto» a su dueño")
    bien([tuple(x) for x in ev] == [("recuento_hecho", "cierre", "en_recuento", "abierto", None)],
         "con un evento del cierre, sin acción del buzón (la escalera no lo cuenta: el plazo no se detiene)")
    bien(rc[k]["estado"] == "hecho" and rc[k]["texto"] == "Recontado por el usuario %s: la diferencia sigue." % PERSONA,
         "y dice «Recontado por el usuario …: la diferencia sigue»")
    rc, cuenta = MB.recuentos(cur, "original", casos, t2 + dt.timedelta(minutes=30))
    n_ev = cur.execute("SELECT COUNT(*) FROM m2.evento WHERE origen = 'original' AND caso = ? AND accion LIKE 'recuento[_]%'", k).fetchone()[0]
    bien(n_ev == 1 and cuenta["vuelven"] == 0 and rc[k]["estado"] == "hecho", "la vuelta siguiente no lo repite")
    ctx = MB.contexto_de(datos, tabla, MB.config_de(carpetas[0]) if carpetas else {}, renglones,
                         MB.quien_conto(cur, renglones[k]["conteos"]), 5000)
    bien("recontar" in m2.puede(ctx(k), e).get(DUENO, []), "el dueño puede volver a pedir un recuento")

    # 2d. Otro recuento, que el WMS cancela a las 120 horas
    ts2 = t2 + dt.timedelta(minutes=40)
    with tempfile.TemporaryDirectory() as t:
        buzon_en(t, [fila(2, "recontar", DUENO, k, ts2, persona=OTRA)])
        out = MB.atender(cur, t, datos, tabla, ahora=ts2 + dt.timedelta(minutes=5))
    bien(next((x for x in out["m2"]["acciones"] if x["id"] == "B46-2"), {}).get("estado") == "aceptada", "el segundo recuento entra")
    tarea_wms(4, "RCT-B46-4", "Cancelado - No Cumplimiento", OTRA, ts2 + dt.timedelta(minutes=10))
    rc, cuenta = MB.recuentos(cur, "original", casos, ts2 + dt.timedelta(days=6))
    bien(MB.estado_de(cur, "original", k).estado == "abierto" and rc[k]["estado"] == "no_hecho"
         and rc[k]["texto"] == "El recuento del usuario %s no se hizo: el WMS lo canceló." % OTRA and rc[k]["tareas"] == ["RCT-B46-4"],
         "cancelado: vuelve a su dueño con «no se hizo», y la tarea vieja (de otra persona) ya no cuenta")

    # 2e. El caso que ya se cerró en la revisión no se toca; la capa de prueba no sigue tareas
    ts3 = ts2 + dt.timedelta(days=6, minutes=10)
    with tempfile.TemporaryDirectory() as t:
        buzon_en(t, [fila(3, "recontar", DUENO, k, ts3, persona=PERSONA)])
        MB.atender(cur, t, datos, tabla, ahora=ts3 + dt.timedelta(minutes=5))
    tarea_wms(5, "RCT-B46-5", "Finalizado", PERSONA, ts3 + dt.timedelta(minutes=10))
    sin_k = [c_ for c_ in casos if c_["id"] != k]
    rc, cuenta = MB.recuentos(cur, "original", sin_k, ts3 + dt.timedelta(hours=1))
    bien(MB.estado_de(cur, "original", k).estado == "en_recuento" and cuenta["vuelven"] == 0,
         "si la revisión ya no publica el caso (cuadró y se cerró), M2 no lo mueve")
    with tempfile.TemporaryDirectory() as t:
        buzon_en(t, [fila(4, "recontar", DUENO, k, ts3, persona=PERSONA)], origen="prueba")
        outp = MB.atender(cur, t, datos, tabla, ahora=ts3 + dt.timedelta(minutes=5))
    pp = next(c_ for c_ in outp["casos"] if c_["id"] == k)
    bien(outp["m2"]["origen"] == "prueba" and (pp.get("m2_recuento") or {}).get("estado") == "pedido",
         "en la capa de prueba el recuento se queda «pedido», aunque la copia del WMS tenga una tarea igual (es la del original)")

    # 2f. «Ajustado en el SIC» aceptado: el WMS copia el número a los conteos del caso, aunque el caso ya se haya cerrado
    cur.execute("""INSERT INTO m2.accion (origen, buzon_id, ts_wms, usuario, caso, accion, datos, estado, decidida_ts)
                   VALUES ('original', 'B46-9', ?, ?, ?, 'ajustado_sic', ?, 'aceptada', ?)""", ahora, DUENO, k, '{"documento": "12345"}', ahora)
    tr = MB.trabajos_wms(cur, "original", sin_k, renglones, ahora)
    refe = (tr.get("B46-9") or {}).get("referencia") or {}
    bien(refe.get("documento") == "12345" and refe.get("conteos") and set(refe["conteos"]) >= set(conteos_k),
         "su respuesta lleva el documento y los conteos del caso, aunque la revisión ya no lo publique")
    bien("B46-3" not in tr, "y un recuento de un caso que ya no se publica no manda tarea (no hay nada que contar)")
    bien(not llaves_de_dinero(tr), "nada de eso lleva montos")
finally:
    con.rollback()
    pila.close()

with B.conexion() as con2:
    c2 = con2.cursor()
    n = c2.execute("SELECT COUNT(*) FROM m2.accion WHERE buzon_id LIKE 'B46-%'").fetchone()[0]
    n += c2.execute("SELECT COUNT(*) FROM stg.wms_hoja WHERE hoja = 'WMS_Conteos_Header' AND fila_hoja >= 990000").fetchone()[0]
bien(n == 0, "al terminar, la base queda como estaba (ni acciones ni tareas del banco)")

print()
if fallas:
    print("FALLAS: %d" % fallas)
    sys.exit(1)
print("TODO BIEN")
