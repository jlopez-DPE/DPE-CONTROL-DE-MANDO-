
# -*- coding: utf-8 -*-
"""
reglas.py - Las reglas del cierre corriendo contra la base, y sus hallazgos.

QUE CAMBIA RESPECTO A regla_r12.py

    regla_r12.py mide contra archivos y consultas en vivo: sirve para
    investigar. Esto corre contra AuditoriaCierre y ESCRIBE lo que encuentra en
    aud.hallazgo, que es otra cosa: un hallazgo tiene huella, codigo citable,
    dueno, plazo y estado, y sobrevive a la proxima corrida.

LA HUELLA

    regla + empresa + almacen + documento + articulo. Es lo que hace que
    reejecutar ACTUALICE en vez de duplicar. Un hallazgo que vuelve a aparecer
    se toca; uno que desaparece sin que nadie lo cerrara NO se cierra solo:
    queda como «Desaparecida - revisar», porque eso fue exactamente lo que paso
    el 21/09 en el 202, donde los residuos «desaparecieron» porque alguien metio
    un ajuste manual.

EL CODIGO CITABLE

    H<semana><secuencia>, por ejemplo H40-0001. Es lo que el personal escribe en
    la observacion del ajuste para que el lector lo reconozca despues.
"""
import argparse
import datetime as dt
import hashlib
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))

import base as B   # noqa: E402
import pareo as P  # noqa: E402
import control_ajustes as K  # noqa: E402
import cierre_conteos as Q  # noqa: E402

DIAS_HABILES_REFLEJO = 3
TOL = 0.001


def _huella(*partes):
    return hashlib.sha256("|".join("" if p is None else str(p) for p in partes).encode("utf-8")).hexdigest()


def _semana(fecha):
    a, s, _ = fecha.isocalendar()
    return "%d-W%02d" % (a, s)


def abrir_ejecucion(cur, tipo="manual", modo="marcha_blanca", semana=None):
    cur.execute("""INSERT INTO aud.ejecucion (tipo, modo, semana_id, version_reglas, inicio_ts, estado)
                   OUTPUT INSERTED.ejecucion_id VALUES (?, ?, ?, 1, ?, 'corriendo')""",
                tipo, modo, semana, dt.datetime.now().replace(microsecond=0))
    return cur.fetchone()[0]


def _siguiente_codigo(cur, semana):
    """H<semana>-<secuencia>: la secuencia es por semana y no se reusa."""
    pre = "H%s-" % semana.split("-W")[1]
    fila = cur.execute("""SELECT MAX(CAST(RIGHT(codigo_citable, 4) AS int)) FROM aud.hallazgo
                          WHERE codigo_citable LIKE ?""", pre + "%").fetchone()
    return pre + "%04d" % ((fila[0] or 0) + 1)


EN_LINEA_BASE = {}     # regla -> True mientras la corrida que la estrena esta registrando


_CACHE = {}        # por proceso: los costos, el ABC y el calendario no cambian dentro de una corrida


def costo_kardex(cur, articulo):
    """El costo unitario del ultimo movimiento del articulo en el kardex (RD$), de cualquier clase, o None si nunca tuvo uno."""
    if "costos" not in _CACHE:
        _CACHE["costos"] = {P.cod(r[0]): float(r[1]) for r in cur.execute("""
            SELECT articulo_id, rd_costo FROM (
                SELECT articulo_id, rd_costo,
                       ROW_NUMBER() OVER (PARTITION BY articulo_id ORDER BY fecha_documento DESC, rowid_origen DESC) AS rn
                FROM mod.fct_movimiento WHERE rd_costo > 0 AND borrado_en_origen_ts IS NULL) x
            WHERE rn = 1""").fetchall()}
    return _CACHE["costos"].get(P.cod(articulo)) if articulo else None


FUENTE_KARDEX, FUENTE_MAESTRO = "kardex", "maestro"


def fuente_del_costo(cur):
    """«maestro» o «kardex» (valor.costo_fuente). Lo que no sea «maestro» es «kardex»: ante un valor que no se entiende, lo de antes."""
    if "fuente_costo" not in _CACHE:
        valor = str(parametro(cur, "valor.costo_fuente", FUENTE_KARDEX) or "").strip().lower()
        _CACHE["fuente_costo"] = FUENTE_MAESTRO if valor == FUENTE_MAESTRO else FUENTE_KARDEX
    return _CACHE["fuente_costo"]


def costo_maestro(cur, articulo):
    """El CostoUltimo del articulo en el maestro del SIC, como lo dejo la ultima carga (mod.costo_articulo), o None si no tiene."""
    if "costos_maestro" not in _CACHE:
        _CACHE["costos_maestro"] = {P.cod(r[0]): float(r[1]) for r in cur.execute(
            "SELECT articulo_id, rd_costo FROM mod.costo_articulo WHERE rd_costo > 0").fetchall()}
    return _CACHE["costos_maestro"].get(P.cod(articulo)) if articulo else None


def costo_de(cur, articulo):
    """
    Lo que cuesta una unidad del articulo (RD$), o None si no se sabe.

    Decision de la direccion del 25/11/2026: el monto de un faltante es lo que
    costara su ajuste en el SIC. El SIC le pone a un ajuste el CostoUltimo del
    maestro de articulos, asi que con valor.costo_fuente = maestro el costo es
    ese (mod.costo_articulo, que cargar.py refresca en cada vuelta); si el
    articulo no tiene costo en el maestro, el del kardex. Con «kardex» (como
    hasta ese dia) es el del ultimo movimiento, de cualquier clase: si lo
    ultimo fue una compra, el precio de esa compra.
    """
    if not articulo:
        return None
    if fuente_del_costo(cur) == FUENTE_MAESTRO:
        c = costo_maestro(cur, articulo)
        if c is not None:
            return c
    return costo_kardex(cur, articulo)


def abc_de(cur, articulo):
    """A, B o C del articulo (mod.der_abc), o None si todavia no se ha clasificado."""
    if "abc" not in _CACHE:
        _CACHE["abc"] = {P.cod(r[0]): _txt(r[1]) for r in cur.execute("SELECT articulo_id, clase FROM mod.der_abc").fetchall()}
    return _CACHE["abc"].get(P.cod(articulo)) if articulo else None


ACCION_FIRMA = "firma"
TOLERANCIA_RD = 0.02      # dos montos que difieren en menos son el mismo (centavos de redondeo)


def con_firma(cur):
    """
    Los casos (hallazgo_id) que ya tienen una firma. Decision de la direccion del 30/11/2026: «un caso que ya tiene firma
    no cambia de valor (con M2, el monto decide quien firma)».

    Una firma es un evento «firma» en la historia del caso (aud.hallazgo_evento). Hoy no hay ninguno: las firmas llegan
    con M2, que las anota ahi al cargar lo que la gente firma en el WMS. Ese es el contrato: quien registre una firma lo
    hace con ese evento, y desde entonces ni la revaloracion de la noche ni la regla que vuelve a ver el caso le cambian
    el monto ni el costo. Si el caso se cierra y vuelve a aparecer (se reabre), se valora de nuevo: es otra vuelta.
    """
    if "firmados" not in _CACHE:
        _CACHE["firmados"] = {int(r[0]) for r in cur.execute(
            "SELECT DISTINCT hallazgo_id FROM aud.hallazgo_evento WHERE accion = ?", ACCION_FIRMA).fetchall()}
    return _CACHE["firmados"]


def revalorar_abiertos(cur, ahora=None):
    """
    Revalora TODO lo abierto que se valora por costo. Decision de la direccion del 30/11/2026: «la vuelta de las 6:10
    p. m. revalora todo lo abierto. Un evento solo cuando el valor cambia. Un caso que ya tiene firma no cambia de valor».

    Por que hace falta. Una regla revalora lo que vuelve a ver: la semana en curso cada media hora y cinco semanas a las
    6:10 p. m. Lo abierto de semanas mas viejas (y lo heredado) no lo vuelve a mirar nadie, y se quedaba con el costo de
    la ultima vez que lo vieron.

    Que toca. Solo rd_impacto y costo_unitario de los renglones abiertos (heredados o no) que cumplen todo esto:
      - su monto guardado ES su diferencia por el costo que tienen guardado (los que traen el monto de su regla no
        dependen del costo y se quedan como estan);
      - ese monto ya NO es su diferencia por el costo de hoy (costo_de);
      - el caso no tiene firma (con_firma).
    A cada uno le deja un evento «revalora» con el antes y el despues. El que ya esta al dia ni se toca ni deja evento.
    No cambia estados, severidades, fechas ni responsables. No confirma: el que llama decide la transaccion.

    Devuelve {mirados, revalorados, con_firma, rd_antes, rd_despues} (los dos montos, de los revalorados).
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    firmados = con_firma(cur)
    filas = cur.execute("""SELECT hallazgo_id, estado, articulo_id, diferencia, rd_impacto, costo_unitario
                           FROM aud.hallazgo WHERE estado IN ('Abierta', 'Reabierta', 'En investigacion')
                           ORDER BY hallazgo_id""").fetchall()
    out = {"mirados": len(filas), "revalorados": 0, "con_firma": 0, "rd_antes": 0.0, "rd_despues": 0.0}
    for hid, estado, articulo, dif, rd, costo_guardado in filas:
        costo_hoy = costo_de(cur, articulo)
        if dif is None or rd is None or costo_guardado is None or costo_hoy is None:
            continue
        unidades, monto, costo_guardado = abs(float(dif)), abs(float(rd)), float(costo_guardado)
        nuevo = round(unidades * costo_hoy, 2)
        if abs(nuevo - monto) <= TOLERANCIA_RD:
            continue                                    # al dia: ni se toca ni deja evento
        if abs(unidades * costo_guardado - monto) > TOLERANCIA_RD:
            continue                                    # trae el monto de su regla: no depende del costo
        if int(hid) in firmados:
            out["con_firma"] += 1                       # con firma: su valor no cambia
            continue
        cur.execute("""UPDATE aud.hallazgo SET rd_impacto = ?, costo_unitario = ?
                       WHERE hallazgo_id = ? AND estado = ?""", nuevo, costo_hoy, hid, estado)
        if cur.rowcount != 1:
            continue                                    # cambio de estado mientras tanto: lo vera la proxima vuelta
        detalle = "de RD$ %.2f (costo %.4f) a RD$ %.2f (costo %.4f): lo abierto se revalora al costo de hoy" % (
            monto, costo_guardado, nuevo, costo_hoy)
        cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                       VALUES (?, ?, 'motor', 'revalora', ?, ?, ?)""", hid, ahora, estado, estado, detalle[:400])
        out["revalorados"] += 1
        out["rd_antes"] += monto
        out["rd_despues"] += nuevo
    out["rd_antes"], out["rd_despues"] = round(out["rd_antes"], 2), round(out["rd_despues"], 2)
    return out


def _evento_si_cambia_el_valor(cur, hallazgo_id, ahora, estado, antes, costo_antes, despues, costo_despues):
    """
    Decision de la direccion del 01/12/2026: «La revision que vuelve a ver un caso sin firma: si, un evento cada vez que le
    cambia el valor». Deja un evento «revalora», con el antes y el despues, cuando el monto guardado cambia (mas de la
    tolerancia, o pasa de no tener valor a tenerlo, o al reves). Si no cambia, nada. Devuelve si lo dejo.
    """
    if antes is None and despues is None:
        return False
    if antes is not None and despues is not None and abs(float(despues) - float(antes)) <= TOLERANCIA_RD:
        return False

    def lado(rd, costo):
        if rd is None:
            return "sin valor"
        return "RD$ %.2f" % float(rd) + ((" (costo %.4f)" % float(costo)) if costo is not None else "")

    detalle = "de %s a %s: la regla lo volvio a ver con otro valor" % (lado(antes, costo_antes), lado(despues, costo_despues))
    cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                   VALUES (?, ?, 'motor', 'revalora', ?, ?, ?)""", hallazgo_id, ahora, estado, estado, detalle[:400])
    return True


def registrar(cur, ejecucion_id, h):
    """
    Un hallazgo: nace, se actualiza o se reabre, y siempre deja su evento.
    Devuelve 'nuevo' | 'sigue' | 'reabierto'. Si la regla esta en su linea
    base (la primera corrida que la estrena), lo que nace es heredado.

    EL DINERO EN RIESGO (rd_impacto). Si la regla trae su monto, es ese. Si no,
    son las unidades en juego (`en_riesgo` o, sin el, `diferencia`) al costo
    del articulo (costo_de). Es lo que vale la mercancia cuya situacion
    el ERP y el almacen no cuentan igual; no es una perdida confirmada. Diez
    diferencias de RD$ 100 no pesan lo que una de RD$ 1,500,000.
    """
    if EN_LINEA_BASE.get(h["regla_id"]) and not h.get("es_heredado"):
        h = dict(h, es_heredado=True, arrastrado_desde=h.get("semana_hecho"))
    ahora = dt.datetime.now().replace(microsecond=0)
    partes = [h["regla_id"], h.get("empresa"), h.get("almacen_id"), h.get("documento_erp") or h.get("conteo_wms"), h.get("articulo_id")]
    if h.get("variante"):
        # Etapa 6 (F2): un caso de recepcion se distingue tambien por su id (la diferencia, el ajuste, el turno...). Sin
        # variante la huella es la de siempre: los hallazgos que ya existen no cambian.
        partes.append(h["variante"])
    huella = _huella(*partes)
    estado_inicial = h.get("estado_inicial") or "Abierta"     # F2: la R18 en «modo prueba» nace en «Modo prueba», no abierta
    costo = costo_de(cur, h.get("articulo_id"))
    rd = h.get("rd_impacto")
    if rd is None and costo is not None:
        unidades = h.get("en_riesgo", h.get("diferencia"))
        if unidades is not None:
            rd = round(abs(float(unidades)) * costo, 2)
    # Lo que describe al hallazgo y se refresca cada vez que la regla lo ve.
    datos = (h["severidad"], h.get("diferencia"), rd, costo, (h.get("tipo") or "")[:40] or None,
             (h.get("tercero") or "")[:120] or None, abc_de(cur, h.get("articulo_id")))
    prev = cur.execute("""SELECT hallazgo_id, estado, severidad_actual, rd_impacto, costo_unitario
                          FROM aud.hallazgo WHERE huella = ?""", huella).fetchone()
    if prev:
        estado_antes = prev[1]
        if estado_antes not in ("Cerrada", "Justificada", "Desaparecida") and int(prev[0]) in con_firma(cur):
            # Un caso con firma no cambia de valor (direccion, 30/11/2026): la regla le refresca todo menos el monto y su costo.
            datos = datos[:2] + (prev[3], prev[4]) + datos[4:]
        # «Desaparecida» tambien se reabre: si la corrida la vuelve a ver, no
        # desaparecio. Antes se quedaba asi para siempre, fuera de la cuenta de
        # la semana (un descuadre de R13 que va y viene entre dos fotos).
        if estado_antes in ("Cerrada", "Justificada", "Desaparecida"):
            cur.execute("""UPDATE aud.hallazgo SET estado = 'Reabierta', visto_ultima_vez_ts = ?, severidad_actual = ?, diferencia = ?,
                                  rd_impacto = ?, costo_unitario = ?, tipo = ?, tercero = ?, clase_abc = ?, nivel_escalamiento = 0
                           WHERE hallazgo_id = ?""", ahora, *datos, prev[0])
            cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                           VALUES (?, ?, 'motor', 'reabre', ?, 'Reabierta', 'la condicion volvio a aparecer')""",
                        prev[0], ahora, estado_antes)
            return "reabierto"
        cur.execute("""UPDATE aud.hallazgo SET visto_ultima_vez_ts = ?, severidad_actual = ?, diferencia = ?, rd_impacto = ?,
                              costo_unitario = ?, tipo = ?, tercero = ?, clase_abc = ? WHERE hallazgo_id = ?""", ahora, *datos, prev[0])
        # Si al volver a verlo le cambio el valor, queda en su historia (un caso con firma no cambia: no deja nada).
        _evento_si_cambia_el_valor(cur, prev[0], ahora, estado_antes, prev[3], prev[4], datos[2], datos[3])
        if _txt(prev[2]) and _txt(prev[2]) != h["severidad"]:
            # Que un critico pase a observacion (o al reves) se ve en su historia.
            cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                           VALUES (?, ?, 'motor', 'severidad', ?, ?, ?)""",
                        prev[0], ahora, estado_antes, estado_antes, "de %s a %s" % (_txt(prev[2]), h["severidad"]))
        return "sigue"

    semana = h.get("semana_hecho") or _semana(dt.date.today())
    codigo = _siguiente_codigo(cur, semana)
    cur.execute("""
        INSERT INTO aud.hallazgo (huella, codigo_citable, regla_id, regla_version, semana_hecho, semana_detectada,
            severidad_actual, estado, empresa, almacen_id, articulo_id, documento_erp, conteo_wms,
            cantidad_esperada, cantidad_observada, diferencia, unidad, rd_impacto, detectado_ts,
            visto_ultima_vez_ts, vence_ts, responsable, area, es_heredado, arrastrado_desde,
            costo_unitario, tipo, tercero, clase_abc, modo_prueba)
        OUTPUT INSERTED.hallazgo_id
        VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                huella, codigo, h["regla_id"], semana, _semana(dt.date.today()), h["severidad"], estado_inicial,
                h.get("empresa"), h.get("almacen_id"), h.get("articulo_id"), h.get("documento_erp"),
                h.get("conteo_wms"), h.get("cantidad_esperada"), h.get("cantidad_observada"),
                h.get("diferencia"), h.get("unidad"), rd, ahora, ahora,
                vence(cur, ahora, h.get("sla_horas", 24)), h.get("responsable"), h.get("area"),
                1 if h.get("es_heredado") else 0, h.get("arrastrado_desde"), *datos[3:], 1 if h.get("modo_prueba") else 0)
    hid = cur.fetchone()[0]
    cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_despues, detalle)
                   VALUES (?, ?, 'motor', 'nace', ?, ?)""", hid, ahora, estado_inicial, h.get("detalle", "")[:400])
    return "nuevo"


# ── El ABC, las excepciones de politica y la edad ───────────────────────────

def derivar_abc(cur, hoy=None, forzar=False):
    """
    El ABC de cada articulo, por lo que su FAMILIA (el master y sus codigos)
    vendio en los ultimos abc.meses (12), valorado al costo, en los almacenes
    del cierre. De mayor a menor: A son las familias que hacen el primer 80 %
    de la venta, B las que llegan al 95 %, C el resto y lo que no vendio
    (abc.cortes = «80,95»). Cada codigo hereda la clase de su familia.

    Se recalcula una vez al dia. Devuelve {A, B, C: cuantos} o None si ya
    estaba al dia.
    """
    ahora = dt.datetime.now().replace(microsecond=0)
    ultima = cur.execute("SELECT MAX(calculado_ts) FROM mod.der_abc").fetchone()[0]
    if ultima and not forzar and (ahora - ultima).total_seconds() < 20 * 3600:
        return None
    hoy = hoy or dt.date.today()
    meses = int(parametro(cur, "abc.meses", 12))
    corte_a, corte_b = [float(x) for x in str(parametro(cur, "abc.cortes", "80,95")).split(",")]
    venta = {}
    for r in cur.execute("""
        SELECT COALESCE(d.master_id, f.articulo_id), SUM(f.cantidad * f.rd_costo)
        FROM mod.fct_movimiento f
        JOIN mod.dim_almacen al ON al.almacen_id = f.almacen_id AND al.en_alcance = 1
        LEFT JOIN mod.dim_articulo d ON d.articulo_id = f.articulo_id AND d.es_vigente = 1
        WHERE f.clase_id = 6 AND f.borrado_en_origen_ts IS NULL AND f.rd_costo > 0 AND f.fecha_documento >= ?
        GROUP BY COALESCE(d.master_id, f.articulo_id)""", hoy - dt.timedelta(days=round(meses * 30.44))).fetchall():
        venta[P.cod(r[0])] = venta.get(P.cod(r[0]), 0.0) + float(r[1] or 0)
    clases = clasificar_abc(venta, corte_a, corte_b)
    filas = []
    for r in cur.execute("SELECT articulo_id, COALESCE(master_id, articulo_id) FROM mod.dim_articulo WHERE es_vigente = 1").fetchall():
        master = P.cod(r[1])
        clase, pct = clases.get(master, ("C", 100.0))
        filas.append((_txt(r[0]), master, round(venta.get(master, 0.0), 2), pct, clase, ahora))
    cur.execute("DELETE FROM mod.der_abc")
    if filas:
        cur.fast_executemany = True
        cur.executemany("INSERT INTO mod.der_abc (articulo_id, master_id, rd_venta, acumulado_pct, clase, calculado_ts) VALUES (?, ?, ?, ?, ?, ?)", filas)
        cur.fast_executemany = False
    _CACHE.pop("abc", None)
    cuenta = {"A": 0, "B": 0, "C": 0}
    for f in filas:
        cuenta[f[4]] += 1
    return cuenta


def clasificar_abc(venta, corte_a=80.0, corte_b=95.0):
    """
    {familia: (clase, acumulado %)}. Funcion pura. La familia que cruza un
    corte se queda del lado de arriba: la que lleva el acumulado de 79 a 82 es A.
    """
    total = sum(v for v in venta.values() if v > 0)
    out, acum = {}, 0.0
    for fam, v in sorted(venta.items(), key=lambda kv: (-kv[1], kv[0])):
        if v <= 0 or not total:
            out[fam] = ("C", 100.0)
            continue
        antes = acum / total * 100.0
        acum += v
        out[fam] = ("A" if antes < corte_a else "B" if antes < corte_b else "C", round(acum / total * 100.0, 4))
    return out


def aplicar_excepciones(cur, ahora=None):
    """
    Lo que espera una decision de politica (ctl.excepcion) no impide el cierre:
    se marca con aislado_por y el bot lo muestra aparte, con su dinero. Tampoco
    deja la semana limpia: con casos en espera, lo mejor que puede estar es
    «Con excepciones», que aprueba gerencia.

    Se decide en cada corrida y sobre TODO lo abierto, no solo lo que la corrida
    volvio a ver: una excepcion que se levanta (vigente_hasta) devuelve sus
    hallazgos al semaforo en la corrida siguiente. Deja evento.
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    cambios = cur.execute("""
        UPDATE h SET aislado_por = x.excepcion_id
        OUTPUT INSERTED.hallazgo_id, DELETED.aislado_por, INSERTED.aislado_por, INSERTED.estado
        FROM aud.hallazgo h
        OUTER APPLY (SELECT TOP 1 e.excepcion_id FROM ctl.excepcion e
                     WHERE e.regla_id = h.regla_id AND (e.tipo IS NULL OR e.tipo = h.tipo)
                       AND (e.almacen_id IS NULL OR e.almacen_id = h.almacen_id)
                       AND (e.tercero_like IS NULL OR h.tercero LIKE e.tercero_like)
                       AND e.vigente_desde <= ? AND (e.vigente_hasta IS NULL OR e.vigente_hasta > ?)
                     ORDER BY e.excepcion_id) x
        WHERE h.estado IN ('Abierta', 'Reabierta', 'En investigacion')
          AND ISNULL(h.aislado_por, 0) <> ISNULL(x.excepcion_id, 0)""", ahora, ahora).fetchall()
    nombres = {r[0]: _txt(r[1]) for r in cur.execute("SELECT excepcion_id, nombre FROM ctl.excepcion").fetchall()}
    for hid, antes, despues, estado in cambios:
        detalle = ("en espera de politica: %s" % nombres.get(despues, despues)) if despues else \
                  ("vuelve al semaforo: ya no aplica «%s»" % nombres.get(antes, antes))
        cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                       VALUES (?, ?, 'motor', ?, ?, ?, ?)""", hid, ahora, "aisla" if despues else "desaisla", estado, estado, detalle[:400])
    return len(cambios)


def horas_habiles_fn(cur):
    """
    horas(desde, hasta): las horas de reloj entre dos momentos, sin contar los
    dias que el calendario operativo da por no habiles (sabado, domingo,
    feriado). Lo detectado el viernes a las 13:00 cumple 24 horas habiles el
    lunes a las 13:00.
    """
    if "habil" not in _CACHE:
        _CACHE["habil"] = {r[0]: bool(r[1]) for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo").fetchall()}
    habil = _CACHE["habil"]

    def horas(desde, hasta):
        if not desde or not hasta or hasta <= desde:
            return 0.0
        total, d = 0.0, desde.date()
        while d <= hasta.date():
            if habil.get(d, d.weekday() < 5):
                ini = max(desde, dt.datetime.combine(d, dt.time()))
                fin = min(hasta, dt.datetime.combine(d + dt.timedelta(days=1), dt.time()))
                if fin > ini:
                    total += (fin - ini).total_seconds() / 3600.0
            d += dt.timedelta(days=1)
        return round(total, 1)
    return horas


def umbrales_escalamiento(cur):
    return sorted(int(x) for x in str(parametro(cur, "escalamiento.horas", "24,48,72")).split(",") if str(x).strip())


def nivel_de(horas, umbrales):
    """Cuantos umbrales (24, 48, 72 horas habiles) lleva cumplidos. Funcion pura."""
    return sum(1 for u in umbrales if horas >= u)


def actualizar_edades(cur, ahora=None):
    """
    La edad de cada hallazgo abierto que cuenta para la semana (sin lo
    heredado), en horas habiles desde que se detecto —o desde que se reabrio—,
    y su nivel de escalamiento: 1 a las 24 horas habiles, 2 a las 48, 3 a las
    72 (escalamiento.horas). Lo aislado no escala: espera una politica, no a
    una persona. Subir de nivel deja evento; devuelve cuantos subieron.
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    horas, umbrales = horas_habiles_fn(cur), umbrales_escalamiento(cur)
    filas = cur.execute("""
        SELECT h.hallazgo_id, CASE WHEN h.estado = 'Reabierta' THEN ISNULL(r.ts, h.detectado_ts) ELSE h.detectado_ts END,
               h.nivel_escalamiento, h.aislado_por, h.estado
        FROM aud.hallazgo h
        LEFT JOIN (SELECT hallazgo_id, MAX(ts) AS ts FROM aud.hallazgo_evento WHERE accion = 'reabre' GROUP BY hallazgo_id) r
               ON r.hallazgo_id = h.hallazgo_id
        WHERE h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')""").fetchall()
    subieron = 0
    for hid, desde, nivel_antes, aislado, estado in filas:
        hh = horas(desde, ahora)
        nivel = 0 if aislado is not None else nivel_de(hh, umbrales)
        cur.execute("UPDATE aud.hallazgo SET horas_habiles = ?, nivel_escalamiento = ? WHERE hallazgo_id = ?", hh, nivel, hid)
        if nivel > int(nivel_antes or 0):
            subieron += 1
            cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                           VALUES (?, ?, 'motor', 'escala', ?, ?, ?)""", hid, ahora, estado, estado,
                        "nivel %d: %s horas habiles abierto (umbral de %d)" % (nivel, hh, umbrales[nivel - 1]))
    return subieron


def vence(cur, desde, horas_habiles):
    """
    El plazo corre en horas HABILES, del calendario: un bloqueante que nace un
    viernes a las cinco no vence el sabado a las cinco.
    """
    jornada = 10          # 08:00 a 18:00
    dias, restantes = 0, horas_habiles
    d = desde.date()
    while restantes > 0:
        d += dt.timedelta(days=1)
        fila = cur.execute("SELECT es_habil FROM ctl.calendario_operativo WHERE fecha = ?", d).fetchone()
        if fila and fila[0]:
            restantes -= jornada
            dias += 1
        if dias > 60:
            break
    return dt.datetime.combine(d, dt.time(18, 0))


# ── R12 ─────────────────────────────────────────────────────────────────────

def filas_conteos(cur):
    """
    Lo que cierre_conteos.cerrar necesita, desde la base: los renglones contados
    de los almacenes en alcance, los ajustes del ERP (clases 8, 9, 17 y 18) por
    master y edificio, y el master de cada codigo. Es lo mismo que el modulo del
    WMS lee de sus hojas y del ERP.
    """
    lineas = []
    for r in cur.execute("""
        SELECT k.conteo_id, k.articulo_id, k.almacen_id, k.raiz_id, k.momento, k.estado, k.diferencia, k.contado, k.teorico, k.fisico
        FROM mod.fct_conteo_wms k
        JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id AND a.en_alcance = 1
        WHERE k.es_vigente = 1 AND k.momento IS NOT NULL
        ORDER BY k.momento, k.conteo_id, k.detalle_id""").fetchall():
        lineas.append({"conteo": _txt(r[0]), "codigo": P.cod(r[1]), "alm": str(r[2]), "raiz": _txt(r[3]) or _txt(r[0]),
                       "momento": r[4].strftime("%Y-%m-%d %H:%M:%S"), "fecha": r[4].date().isoformat(), "estado": _txt(r[5]),
                       "dif": None if r[6] is None else float(r[6]), "contado": bool(r[7]),
                       "teorico": None if r[8] is None else float(r[8]), "fisico": None if r[9] is None else float(r[9])})
    ajustes = {}
    for r in cur.execute("""
        SELECT COALESCE(d.master_id, f.articulo_id), a.edificio, f.fecha_documento, f.documento,
               SUM(f.cantidad_firmada * COALESCE(d.factor_a_master, 1))
        FROM mod.fct_movimiento f
        JOIN mod.dim_almacen a ON a.almacen_id = f.almacen_id AND a.en_alcance = 1
        LEFT JOIN mod.dim_articulo d ON d.articulo_id = f.articulo_id AND d.es_vigente = 1
        WHERE f.clase_id IN (8, 9, 17, 18) AND f.borrado_en_origen_ts IS NULL
        GROUP BY COALESCE(d.master_id, f.articulo_id), a.edificio, f.almacen_id, f.fecha_documento, f.documento, f.clase_id
        ORDER BY f.fecha_documento, f.documento""").fetchall():
        ajustes.setdefault((P.cod(r[0]), _txt(r[1])), []).append({"fecha": r[2].isoformat(), "doc": _txt(r[3]), "cant": float(r[4] or 0)})
    master = {P.cod(r[0]): P.cod(r[1]) for r in cur.execute(
        "SELECT articulo_id, master_id FROM mod.dim_articulo WHERE es_vigente = 1 AND master_id IS NOT NULL").fetchall()}
    return lineas, ajustes, master


def juicio_r12(sev, estado, dias_desde_el_conteo, plazo, gracia, es_residuo):
    """
    (severidad, tipo) de un asunto «cerrado con ajuste» que no quedo cerrado a
    tiempo. Funcion pura. `sev` es lo que dice cierre_conteos.para_r12: 'A' si
    el ajuste llego tarde, 'B' si la diferencia sigue abierta.

    Sin `gracia` (como se ha juzgado siempre): lo que nadie ha ajustado es
    critico desde que el conteo queda cerrado con ajuste; los 3 dias habiles
    solo deciden si un ajuste que YA entro fue a tiempo o tarde.

    Con `gracia` (conteo.reflejo_en_plazo = 1): lo que nadie ha ajustado todavia
    («SIN CERRAR») y esta dentro de los `plazo` dias habiles del conteo es
    observacion, «por ajustar, en plazo». La razon: un ajuste que entre en ese
    plazo cuenta como hecho a tiempo, asi que mientras tanto nada esta vencido.
    El 05/10/2026 se cerraron tres conteos por la tarde y el semaforo paso de
    18 a 28 criticos en esa misma media hora. Vuelto a ver por otro conteo o
    ajustado en parte no tienen gracia: ahi ya paso algo y no alcanzo.
    """
    if sev == "A":
        return "A", "AJUSTE TARDÍO"
    if gracia and estado == "SIN CERRAR" and dias_desde_el_conteo is not None and dias_desde_el_conteo <= plazo:
        return "A", "POR AJUSTAR, EN PLAZO"
    return ("A" if es_residuo else "B"), "CONTEO SIN REFLEJO EN ERP"


def r12(cur, ejecucion_id, desde=None, hasta=None, hoy=None):
    """
    El conteo que el WMS dio por «cerrado con ajuste» y cuya diferencia sigue
    sin cerrar, y el que sigue abierto.

    Decide como el modulo del WMS (cierre_conteos.cerrar, paridad en
    banco_conteos_base.py), no conteo por conteo:
      · la diferencia tambien se cierra con un conteo posterior que cuadra;
      · si nadie la cerro, el conteo siguiente del mismo producto vuelve a medir
        la MISMA diferencia, y el ajuste se compara con esa ultima medicion.
    Un hallazgo por ASUNTO (la diferencia de un producto hasta que se cierra),
    en su ultima fila «cerrada con ajuste»: antes la misma diferencia contada
    diez veces eran diez bloqueantes. Ajustada o recontada a tiempo, nada;
    ajustada tarde, advertencia; en parte, vuelta a ver o sin cerrar, bloqueante.
    """
    hoy = hoy or dt.date.today().isoformat()
    lineas, ajustes, master = filas_conteos(cur)
    filas = Q.cerrar(lineas, ajustes, master, "2000-01-01", hoy)
    residuo = residuo_fn(cur)
    habiles = _dias_habiles_fn(cur)
    # conteo.reflejo_en_plazo (0, apagado): ver juicio_r12. Cambia que es critico; lo enciende quien decide eso.
    gracia = str(parametro(cur, "conteo.reflejo_en_plazo", "0")).strip().lower() not in ("", "0", "no", "false")
    plazo_reflejo = int(parametro(cur, "conteo.dias_habiles_reflejo", DIAS_HABILES_REFLEJO))
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "al_dia": 0, "tarde": 0, "asuntos": 0, "abiertos": 0, "residuos": 0, "por_ajustar": 0}
    for f, sev in Q.para_r12(filas):
        if (desde and f["cierre"] < str(desde)) or (hasta and f["cierre"] > str(hasta)):
            continue
        cuenta["asuntos"] += 1
        if sev is None:
            cuenta["al_dia"] += 1
            continue
        tarde = sev == "A"
        menor = not tarde and residuo(f["dif"], f["codigo"])
        severidad, tipo = juicio_r12(sev, f["estado"], habiles(f["cierre"], hoy), plazo_reflejo, gracia, menor)
        por_ajustar = tipo == "POR AJUSTAR, EN PLAZO"
        cuenta["tarde" if tarde else "por_ajustar" if por_ajustar else "residuos" if menor else "abiertos"] += 1
        alm = int(f["alm"])
        # «cierre» es el dia del conteo: la base no sabe a que hora lo cerraron en el WMS.
        nota = (" Está dentro de los %d días hábiles que tiene para entrar al ERP: todavía no impide el cierre." % plazo_reflejo if por_ajustar
                else RESIDUO if menor else "")
        r = registrar(cur, ejecucion_id, {
            "regla_id": "R12", "severidad": severidad, "tipo": tipo,
            "empresa": "OPT" if alm == 102 else "DPE",
            "almacen_id": alm, "articulo_id": f["codigo"], "conteo_wms": f["conteo"],
            "cantidad_esperada": f["linea"]["teorico"], "cantidad_observada": f["linea"]["fisico"], "diferencia": f["dif"],
            "semana_hecho": _semana(dt.date.fromisoformat(f["cierre"])), "sla_horas": 24, "area": "Inventario",
            "detalle": ("El conteo del %s quedó cerrado con ajuste, con %s de diferencia. %s%s"
                        % (f["cierre"], Q.fmt_dif(f["dif"]), f["lectura"], nota))[:400]})
        cuenta[r] += 1

    # Los conteos que siguen abiertos, pasado su plazo: un conteo que se esta
    # haciendo hoy no es un pendiente. conteo.dias_abierto (1): observacion si
    # sigue abierto despues de ese numero de dias HABILES (el de hoy, mañana).
    # Decision del 05/10/2026: dos ciclicos de esa mañana salian como observacion.
    plazo = int(parametro(cur, "conteo.dias_abierto", 1))
    cuenta["en_plazo"] = 0
    for f in cur.execute("""
        SELECT DISTINCT k.conteo_id, k.almacen_id, CAST(k.momento AS date) AS f, k.estado
        FROM mod.fct_conteo_wms k
        JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id AND a.en_alcance = 1
        WHERE k.es_vigente = 1 AND k.en_curso = 1""").fetchall():
        if habiles(f.f, hoy) < plazo:
            cuenta["en_plazo"] += 1
            continue
        r = registrar(cur, ejecucion_id, {
            "regla_id": "R12", "severidad": "A", "almacen_id": f.almacen_id, "tipo": "CONTEO ABIERTO",
            "empresa": "OPT" if f.almacen_id == 102 else "DPE", "conteo_wms": f.conteo_id,
            "semana_hecho": _semana(f.f), "sla_horas": 24, "area": "Inventario",
            "detalle": "El conteo sigue en estado %s desde el %s." % (f.estado, f.f)})
        cuenta[r] += 1
    return cuenta


# ── Lo que las reglas leen de la base ───────────────────────────────────────

def parametro(cur, clave, defecto):
    fila = cur.execute("""SELECT TOP 1 valor FROM ctl.parametro WHERE clave = ? AND vigente_hasta IS NULL
                          ORDER BY vigente_desde DESC""", clave).fetchone()
    return fila[0] if fila and fila[0] is not None else defecto


def residuo_fn(cur):
    """
    residuo(cantidad, articulo): True si la diferencia es un residuo, menos de
    residuo.unidades (1) Y menos de residuo.rd (RD$ 500) al costo del articulo
    (costo_de; sin costo conocido, basta la cantidad). Un residuo
    no impide el cierre: queda como observacion (A).

    Decision del 05/10/2026: seis «criticos» de la semana eran 0.005, -0.005,
    0.4, 0.993, -0.1 y -0.007. El tope en dinero es para que menos de una
    unidad de un articulo caro (una caja de 3,000) siga siendo critico.
    """
    unidades = float(parametro(cur, "residuo.unidades", 1))
    tope_rd = float(parametro(cur, "residuo.rd", 500))

    def residuo(cantidad, articulo):
        q = abs(float(cantidad or 0))
        if q >= unidades:
            return False
        c = costo_de(cur, articulo)
        return c is None or q * c < tope_rd
    return residuo


RESIDUO = " Residuo: menos de una unidad y de RD$ 500; no impide el cierre."


def avisos_wms(cur, ahora=None):
    """
    R04 y R12 son las dos reglas que leen el WMS. Si el WMS de la base no se
    mueve, las dos callan, y callar no es estar limpio: con el clon congelado
    en el 21/09, R12 decia «0 nuevos» sin haber visto un solo conteo despues.
    Avisa si la ultima instantanea es vieja (el WMS no exporto o Drive no la
    bajo) y si el libro no registra conteos desde hace mas de 3 dias habiles
    antes de su propia instantanea (el libro no es el que se usa).
    """
    ahora = ahora or dt.datetime.now()
    avisos = []
    gen = cur.execute("SELECT ultimo_modificado FROM ctl.marca_agua WHERE fuente = 'WMS' AND tabla_origen = 'instantanea'").fetchone()
    gen = gen[0] if gen else None
    if not gen:
        return ["no hay ninguna instantanea del WMS cargada: R04 y R12 no tienen con que cruzar"]
    if isinstance(gen, str):
        gen = dt.datetime.fromisoformat(gen[:19].replace(" ", "T"))
    horas = (ahora - gen).total_seconds() / 3600.0
    if horas > 36:
        avisos.append("la ultima instantanea del WMS es de hace %.0f horas (%s): el WMS no exporto o Drive no la bajo" % (horas, gen))
    ult = cur.execute("SELECT MAX(momento) FROM mod.fct_conteo_wms WHERE es_vigente = 1").fetchone()[0]
    if ult:
        quietos = _habiles_fn(cur)(ult.date(), gen.date())
        if quietos > 3:
            avisos.append("el libro del WMS no registra un conteo desde el %s, %d dias habiles antes de su ultima instantanea (%s): "
                          "R04 y R12 no ven nada posterior. ¿Es el clon? (cargar.py --cambiar-libro-wms)" % (ult.date(), quietos, gen))
    return avisos


def _txt(v):
    return "" if v is None else str(v).strip()


def filas_traslados(cur, desde, hasta, margen=31):
    """
    Lo mismo que _trasSql del WMS, desde mod.fct_movimiento: los traslados entre
    almacenes (I), los de entre empresas (X) y las salidas de otras clases que
    pueden explicar una entrada (O), en la ventana ampliada por `margen` dias a
    cada lado. NADA se acota por almacen: la salida del 101 y su entrada en el
    203 son el mismo traslado.
    """
    ini = (dt.date.fromisoformat(desde) - dt.timedelta(days=margen)).isoformat()
    fin = (dt.date.fromisoformat(hasta) + dt.timedelta(days=margen)).isoformat()
    filas = cur.execute("""
        SELECT f.empresa, f.movimiento_id, f.documento_id, f.fecha_documento, f.almacen_id, f.clase_id,
               c.accion, c.nombre, f.articulo_id, ABS(f.cantidad) AS cant, ISNULL(a.nombre, '') AS producto
        FROM mod.fct_movimiento f
        JOIN mod.dim_clase_movimiento c ON c.clase_id = f.clase_id
        LEFT JOIN mod.dim_articulo a ON a.articulo_id = f.articulo_id AND a.es_vigente = 1
        WHERE f.almacen_id NOT IN (0, 204) AND f.cantidad <> 0 AND f.borrado_en_origen_ts IS NULL
          AND f.fecha_documento >= ? AND f.fecha_documento <= ?
          AND (f.clase_id IN (5, 10, 13, 27, 28, 29, 30)
               OR (c.accion = 'Salida' AND f.clase_id NOT IN (5, 6, 10, 13, 26, 27, 28, 29, 30)))""", ini, fin).fetchall()
    I, X, O, nombres = [], [], [], {}
    for r in filas:
        d = {"empresa": _txt(r[0]), "mov": str(r[1]), "doc": _txt(r[2]), "fecha": r[3].isoformat(), "alm": int(r[4]),
             "clase": str(r[5]), "accion": _txt(r[6]), "nombre": _txt(r[7]), "codigo": P.cod(r[8]), "cant": float(r[9]),
             "producto": _txt(r[10])}
        if d["producto"]:
            nombres[d["codigo"]] = d["producto"]
        if r[5] in (5, 10, 13):
            I.append(d)
        elif r[5] in (27, 28, 29, 30):
            X.append(d)
        else:
            O.append(d)
    return I, X, O, nombres


MARGEN_TAREAS = 35      # dias antes del rango: una compra puede ser de una tarea de hasta 30 dias atras


def filas_recepciones(cur, desde, hasta, margen=MARGEN_TAREAS):
    """
    Lo mismo que _recepLeerWMS + _recepSqlCabeceras + _recepSqlLineas, desde la
    base: las tareas de recepcion del WMS y las entradas de compra del ERP de
    la ventana (-3 / +30 dias) mas las que las tareas citan. Devuelve (tareas,
    cabeceras, lineas, primera).

    Las tareas se traen con `margen` dias ANTES del rango y los dias de
    adelanto del ERP DESPUES: el pareo necesita verlas aunque no se emitan.
    Sin el margen, una compra del 24/09 cuya tarea es del 22/09 salia «sin
    registro en el WMS» al pedir desde el 24; y una compra que el ERP registro
    dos dias antes de llegar, lo mismo al pedir hasta ese dia. Con margen=0 lee
    como el WMS: solo las tareas del rango.
    """
    import json
    primera = {}
    for r in cur.execute("SELECT almacen_id, MIN(fecha) FROM mod.fct_recepcion_wms GROUP BY almacen_id").fetchall():
        primera[str(r[0])] = r[1].isoformat()
    # De aqui en adelante `desde` y `hasta` son los de LECTURA; el rango que se
    # emite lo aplica pareo.filas_recepcion con los de quien llama.
    desde = (dt.date.fromisoformat(str(desde)) - dt.timedelta(days=margen)).isoformat()
    hasta = (dt.date.fromisoformat(str(hasta)) + dt.timedelta(days=P.RECEP_DIAS_ANTES if margen else 0)).isoformat()

    tareas, por_id = [], {}
    for r in cur.execute("""
        SELECT conteo_id, fecha, almacen_id, proveedor, estado, estado_logistica, entradas_tecleadas, ordenes, documentos
        FROM mod.fct_recepcion_wms WHERE fecha >= ? AND fecha <= ?""", desde, hasta).fetchall():
        try:
            entradas = json.loads(r[6]) if r[6] else []
        except ValueError:
            entradas = []
        try:
            ordenes = json.loads(r[7]) if r[7] else []
        except ValueError:
            ordenes = []
        try:
            docs = json.loads(r[8]) if r[8] else []
        except ValueError:
            docs = []
        f = r[1].isoformat()
        t = {"id": _txt(r[0]), "fecha": f, "dia": P.dia(f), "alm": _txt(r[2]), "edificio": P.edificio(r[2]),
             "proveedor": _txt(r[3]), "estado": _txt(r[4]), "estado_logistica": _txt(r[5]),
             "ordenes": {_txt(o): 1 for o in ordenes if _txt(o)}, "lineas": [],
             "tecleadas": [{"doc": _txt((x or {}).get("doc")), "entrada": "".join(ch for ch in _txt((x or {}).get("entryID")) if ch.isdigit()),
                            "archivo": _txt((x or {}).get("fileUrl"))} for x in entradas if isinstance(x, dict)],
             "docs": [str(d) for d in docs], "fotos": []}
        tareas.append(t)
        por_id[t["id"]] = t
    if tareas:
        ids = list(por_id)
        for i in range(0, len(ids), 500):
            trozo = ids[i:i + 500]
            for r in cur.execute("""
                SELECT k.conteo_id, k.articulo_id, ISNULL(a.nombre, ''), k.esperada, k.recibida_logistica, k.teorico, k.fisico,
                       k.diferencia, k.contado
                FROM mod.fct_conteo_wms k LEFT JOIN mod.dim_articulo a ON a.articulo_id = k.articulo_id AND a.es_vigente = 1
                WHERE k.es_vigente = 1 AND k.conteo_id IN (%s)""" % ",".join("?" * len(trozo)), *trozo).fetchall():
                t = por_id.get(_txt(r[0]))
                if t is None:
                    continue
                t["lineas"].append({"articulo": P.cod(r[1]), "descripcion": _txt(r[2]),
                                    "esperado": float(r[3] or 0), "recibido": None if r[4] is None else float(r[4]), "averia": 0.0,
                                    "teorico": None if r[5] is None else float(r[5]), "fisico": None if r[6] is None else float(r[6]),
                                    "diferencia": None if r[7] is None else float(r[7]), "costo": 0.0, "contado": bool(r[8])})

    ini = (dt.date.fromisoformat(desde) - dt.timedelta(days=P.RECEP_DIAS_ANTES)).isoformat()
    fin = (dt.date.fromisoformat(hasta) + dt.timedelta(days=P.RECEP_DIAS_DESPUES)).isoformat()
    citadas = sorted({x["entrada"] for t in tareas for x in t["tecleadas"] if x["entrada"]})
    extra = ""
    if citadas:
        extra = " OR r.recepcion_id IN (%s)" % ",".join(citadas)
    cab = [{"emp": _txt(r[0]), "id": str(r[1]), "suc": str(r[2]), "fecha": r[3].isoformat(), "orden": _txt(r[4]), "factura": _txt(r[5]),
            "ncf": _txt(r[6]), "fecha_factura": r[7].isoformat() if r[7] else "", "proveedor": _txt(r[8]), "estado": _txt(r[9])}
           for r in cur.execute("""
        SELECT DISTINCT r.empresa, r.recepcion_id, r.sucursal_id, r.fecha, r.orden_id, r.factura, r.ncf, r.fecha_factura,
               p.nombre, r.estado
        FROM mod.fct_recepcion_erp r LEFT JOIN mod.dim_proveedor p ON p.proveedor_id = r.proveedor_id
        WHERE (r.fecha >= ? AND r.fecha <= ?%s)""" % extra, ini, fin).fetchall()]
    llaves = {(c["emp"], c["id"]) for c in cab}
    lin = []
    # D: el detalle de la compra, por master (regular y oferta), en unidades de master.
    for r in cur.execute("""
        SELECT r.empresa, r.recepcion_id, COALESCE(a.master_id, r.articulo_id) AS master, MAX(ISNULL(m.nombre, '')),
               SUM(r.cantidad * COALESCE(a.factor_a_master, 1)), SUM(r.cantidad_oferta * COALESCE(a.factor_a_master, 1)),
               MAX(r.sucursal_id)
        FROM mod.fct_recepcion_erp r
        LEFT JOIN mod.dim_articulo a ON a.articulo_id = r.articulo_id AND a.es_vigente = 1
        LEFT JOIN mod.dim_articulo m ON m.articulo_id = COALESCE(a.master_id, r.articulo_id) AND m.es_vigente = 1
        WHERE r.fecha >= ? AND r.fecha <= ?%s
        GROUP BY r.empresa, r.recepcion_id, COALESCE(a.master_id, r.articulo_id)""" % extra, ini, fin).fetchall():
        if (_txt(r[0]), str(r[1])) not in llaves:
            continue
        lin.append({"emp": _txt(r[0]), "tipo": "D", "id": str(r[1]), "master": P.cod(r[2]), "nombre": _txt(r[3]),
                    "cant": float(r[4] or 0), "oferta": float(r[5] or 0), "kardex": "", "alm": str(r[6])})
    # M: lo que entro al kardex con la clase 2, ligado por documento (DPE) o por referencia (OPT).
    for r in cur.execute("""
        SELECT x.empresa, x.recepcion_id, COALESCE(a.master_id, f.articulo_id) AS master,
               SUM(f.cantidad * COALESCE(a.factor_a_master, 1)), MIN(f.fecha_documento), f.almacen_id
        FROM (SELECT DISTINCT r.empresa, r.recepcion_id FROM mod.fct_recepcion_erp r WHERE r.fecha >= ? AND r.fecha <= ?%s) x
        JOIN mod.fct_movimiento f ON f.empresa = x.empresa AND f.clase_id = 2 AND f.borrado_en_origen_ts IS NULL
             AND ((x.empresa = 'DPE' AND f.documento_id = CAST(x.recepcion_id AS varchar(30)))
                  OR (x.empresa = 'OPT' AND f.referencia = 'RECEPCION: ' + CAST(x.recepcion_id AS varchar(30))))
        LEFT JOIN mod.dim_articulo a ON a.articulo_id = f.articulo_id AND a.es_vigente = 1
        GROUP BY x.empresa, x.recepcion_id, COALESCE(a.master_id, f.articulo_id), f.almacen_id""" % extra, ini, fin).fetchall():
        if (_txt(r[0]), str(r[1])) not in llaves:
            continue
        lin.append({"emp": _txt(r[0]), "tipo": "M", "id": str(r[1]), "master": P.cod(r[2]), "nombre": "",
                    "cant": float(r[3] or 0), "oferta": 0.0, "kardex": r[4].isoformat() if r[4] else "", "alm": str(r[5])})
    return tareas, cab, lin, primera


# ── R02 y R03: traslados ────────────────────────────────────────────────────

R02_SEVERIDAD = {"RECIBIDO TARDE": "A", "SIN RECIBIR": "B", "RECIBIDO INCOMPLETO": "B", "RECIBIDO DE MÁS": "B",
                 "ENTRADA SIN SALIDA": "B"}
R03_SEVERIDAD = {"CUADRA CON CLASE EQUIVOCADA": "A", "RECIBIDO TARDE": "A", "CORREGIDO EN LA MISMA EMPRESA": "A",
                 "SIN RECIBIR": "B", "RECIBIDO INCOMPLETO": "B", "CÓDIGO CAMBIADO": "B", "ENTRADA DUPLICADA": "B",
                 "ENTRADA SIN SALIDA": "B", "SALIDA CON OTRA CLASE": "B"}


def _empresa_de(alm):
    return "OPT" if str(alm) == "102" else "DPE"


def r02_r03(cur, ejecucion_id, desde, hasta, hoy=None):
    """
    Los traslados de la ventana, pareados como lo hace el WMS (pareo.py), a
    mod.der_traslado_par entera —tambien los que cuadran, que son la mayoria— y
    a aud.hallazgo lo que no cuadra. R02 entre almacenes, R03 entre empresas.

    Lo estricto de Victor va aqui y no en el pareo: traslado.transito_dias (1)
    decide que es «en transito» y que es «sin recibir»; interempresa.ventana_dias
    (0) hace que un pareo que cuadro con dias de por medio sea un hallazgo.
    """
    hoy = hoy or dt.date.today().isoformat()
    transito = int(parametro(cur, "traslado.transito_dias", 1))
    ventana = int(parametro(cur, "interempresa.ventana_dias", 0))
    I, X, O, nombres = filas_traslados(cur, desde, hasta)
    # Dias HABILES: sabado y domingo no cuentan. Con dias de calendario, lo que
    # salio el viernes amanecia «sin recibir» el domingo sin que nadie pudiera recibirlo.
    habiles = _dias_habiles_fn(cur)
    internos = P.traslados_internos(I, desde, hasta, hoy, dias_transito=transito, dias_fn=habiles)
    inter = P.nombrar_inter(P.conciliar_inter(X, O), desde, hasta, hoy, nombres, dias_transito=transito, dias_fn=habiles)

    cur.execute("""DELETE FROM mod.der_traslado_par
                   WHERE COALESCE(fecha_envio, fecha_recepcion) >= ? AND COALESCE(fecha_envio, fecha_recepcion) <= ?""", desde, hasta)
    cuenta = {"R02": {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0},
              "R03": {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0}}
    for d in internos + inter:
        regla = "R03" if d["entre_empresas"] else "R02"
        cuenta[regla]["filas"] += 1
        cur.execute("""INSERT INTO mod.der_traslado_par (empresa, documento, articulo_id, entre_empresas, origen, destino,
                       fecha_envio, fecha_recepcion, enviado, recibido, pendiente, estado_pareo, doc_entrada, lectura, ejecucion_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    d["empresa"], d["doc"], d["codigo"], 1 if d["entre_empresas"] else 0, d["origen"], d["destino"],
                    d["fecha_envio"] or None, d["fecha_recepcion"] or None, d["enviado"], d["recibido"], d["pendiente"],
                    d["estado"], d.get("doc_entrada") or None, "; ".join(d.get("hallazgos") or [])[:300], ejecucion_id)
        sev = (R03_SEVERIDAD if regla == "R03" else R02_SEVERIDAD).get(d["estado"])
        detalle, tipo = None, d["estado"]
        if sev:
            detalle = "%s %s: %s" % (d["estado"].capitalize(), d["ruta"], "; ".join(d.get("hallazgos") or []) or
                                     "enviado %s, recibido %s." % (d["enviado"], d["recibido"]))
        elif regla == "R03" and d["estado"] in ("CUADRA", "CUADRA EN VARIAS ENTRADAS") and d.get("dias") is not None \
                and abs(d["dias"]) > ventana:
            sev, tipo = "A", "CUADRA CON DÍAS DE POR MEDIO"
            detalle = "Cuadra, pero la entrada es de %d dias %s de la salida y la ventana acordada es de %d." % (
                abs(d["dias"]), "despues" if d["dias"] > 0 else "antes", ventana)
        if not sev:
            continue
        fecha = d["fecha_envio"] or d["fecha_recepcion"]
        r = registrar(cur, ejecucion_id, {
            "regla_id": regla, "severidad": sev, "tipo": tipo, "empresa": d["empresa"],
            "almacen_id": d["origen"] if d["origen"] is not None else d["destino"], "articulo_id": d["codigo"],
            "documento_erp": d["doc"], "cantidad_esperada": d["enviado"], "cantidad_observada": d["recibido"],
            "diferencia": d["pendiente"], "semana_hecho": _semana(dt.date.fromisoformat(fecha)), "sla_horas": 24,
            "area": "Almacen" if regla == "R02" else "Inventario", "detalle": detalle})
        cuenta[regla][r] += 1
    return cuenta


# ── R04: recepciones ────────────────────────────────────────────────────────

R04_SEVERIDAD = {"BRECHA": "B", "EN WMS SIN ERP": "B", "SIN REGISTRO WMS": "B", "CANCELADA CON ENTRADA ERP": "B",
                 "PENDIENTE DE COMPRAS": "A", "SIN CONFIRMAR EN WMS": "A", "RECIBIDO EN CERO": "A"}


PROVEEDOR_HERMANO = "OPTIMAR IMPORTACIONES"
ALMACEN_HERMANO = 102


def traspasos_de_optimar(cur, desde, hasta, margen=5):
    """
    Las compras de DPE a Optimar Importaciones no traen mercancia: Optimar la
    tiene en el 102, el mismo edificio, y se la factura a DPE (venta, clase 6,
    del libro de OPT). El 06/10/2026 las dos compras que esperaban politica
    (10104815 y 10104816, RD$ 1.04 M) tenian cada articulo y cada cantidad en
    las facturas 10220001330 y 10220001329 de OPT del dia anterior: no hay
    recepcion que hacer.

    Devuelve buscar(articulo, cantidad, fecha) -> (fecha, factura) de la venta
    de OPT, misma cantidad y a no mas de `margen` dias, o None. Cada venta
    cubre una sola compra.
    """
    ini = dt.date.fromisoformat(str(desde)[:10]) - dt.timedelta(days=margen)
    fin = dt.date.fromisoformat(str(hasta)[:10]) + dt.timedelta(days=margen)
    ventas = {}
    for r in cur.execute("""SELECT articulo_id, fecha_documento, documento, cantidad FROM mod.fct_movimiento
                            WHERE empresa = 'OPT' AND almacen_id = ? AND clase_id = 6 AND borrado_en_origen_ts IS NULL
                              AND fecha_documento BETWEEN ? AND ?""", ALMACEN_HERMANO, ini, fin).fetchall():
        ventas.setdefault(P.cod(r[0]), []).append([r[1], str(r[2]).strip(), abs(float(r[3] or 0)), False])

    def buscar(articulo, cantidad, fecha):
        f = dt.date.fromisoformat(str(fecha)[:10])
        for v in sorted(ventas.get(P.cod(articulo), []), key=lambda v: abs((v[0] - f).days)):
            if not v[3] and abs(v[2] - abs(float(cantidad or 0))) < 0.01 and abs((v[0] - f).days) <= margen:
                v[3] = True
                return v[0], v[1]
        return None
    return buscar


def r04(cur, ejecucion_id, desde, hasta, hoy=None):
    """
    La recepcion del WMS contra la compra del ERP, como lo hace la auditoria del
    WMS: a mod.der_recepcion_conc todas las filas, a aud.hallazgo lo que no
    concilia y lo que el ERP registro antes de que la mercancia llegara.

    Una compra a Optimar que Optimar facturo desde el 102 (traspasos_de_optimar)
    queda como «TRASPASO DE OPTIMAR» y no es hallazgo. Esto se decide despues
    de la conciliacion: la paridad con el WMS no cambia.
    """
    hoy = hoy or dt.date.today().isoformat()
    traspaso = traspasos_de_optimar(cur, desde, hasta)
    # Etapa 6 (F2): las RECs del servicio llegan al WMS como tareas con su mismo id. Su entrada la juzga el ligado del
    # servicio (reglas_recepcion.r04_recepcion: ENTRADA DISTINTA y ENTRADA PENDIENTE por etapas); aqui solo queda
    # «registrada antes de llegar». La conciliacion de la base y la paridad con el WMS no cambian.
    try:
        del_servicio = {str(r[0]) for r in cur.execute("SELECT rec_id FROM mod.fct_rec_recepcion").fetchall()}
    except Exception:       # noqa: BLE001  (antes de la 03 no existe)
        del_servicio = set()
    # 022 (10/11/2026): una REC de prueba del servicio, aunque llegue al WMS como tarea, no se juzga (ni «registrada antes de llegar»).
    try:
        de_prueba = {str(r[0]) for r in cur.execute("SELECT rec_id FROM mod.fct_rec_recepcion WHERE es_prueba = 1").fetchall()}
    except Exception:       # noqa: BLE001  (antes de la 05 no existe la columna)
        de_prueba = set()
    tareas, cab, lin, primera = filas_recepciones(cur, desde, hasta)
    # Hasta donde llega el WMS de la base: el ultimo dia con actividad. Despues
    # de ese dia una compra del ERP sin recepcion no es una falta, es un WMS que
    # todavia no llego (el clon es una copia: su ultimo conteo es del 21/09).
    u = cur.execute("SELECT MAX(CAST(momento AS date)) FROM mod.fct_conteo_wms WHERE es_vigente = 1").fetchone()[0]
    wms_al = u.isoformat() if u else None
    res = P.conciliar_recepciones(tareas, cab, lin)
    filas = P.filas_recepcion(res, desde, hasta, hoy, primera, wms_al)

    cur.execute("DELETE FROM mod.der_recepcion_conc WHERE fecha >= ? AND fecha <= ?", desde, hasta)
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": len(filas), "conciliadas": 0, "antes": 0,
              "pendientes_wms": len(res.get("pendientes_wms") or {}), "wms_al": wms_al, "traspasos": 0}
    for f in filas:
        es_erp = "_x" in f
        empresa = f["_recep"]["emp"] if es_erp else _empresa_de(f["04_ALM"])
        entrada = f["06_ENTRY_IDS"] or None
        conteo = None if (es_erp and f["07_CONTEO"] == "—") else f["07_CONTEO"]
        wms = None if f["11_QTY_WMS"] == "" else float(f["11_QTY_WMS"])
        erp = float(f["10_QTY_ERP_TOT"])
        if (es_erp and f["05_ESTADO"] == "SIN REGISTRO WMS" and empresa == "DPE"
                and PROVEEDOR_HERMANO in str(f.get("13_PROVEEDOR") or "").upper()):
            venta = traspaso(f["02_ARTICULO"], erp, f["01_FECHA"])
            if venta:
                cuenta["traspasos"] += 1
                f = dict(f, **{"05_ESTADO": "TRASPASO DE OPTIMAR",
                               "21_LECTURA": "Optimar la facturó a DPE desde el %d el %s (factura %s): la mercancía no salió del edificio; "
                                             "no hay recepción que hacer." % (ALMACEN_HERMANO, venta[0].strftime("%d/%m"), venta[1])})
        brecha = None if wms is None else round(wms - erp, 4)
        antes = f["24_DIAS_ERP_ANTES_DEL_WMS"]
        antes = None if antes == "" else int(antes)
        movio_en = " y ".join(f["_x"]["movio_en"]) if es_erp and f["_x"].get("movio_en") else None
        cur.execute("""INSERT INTO mod.der_recepcion_conc (empresa, entrada_erp, conteo_wms, articulo_id, almacen_id, fecha, erp, wms,
                       brecha, dias_erp_antes, estado, movio_en, lectura, ejecucion_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    empresa, (entrada or "")[:30] or None, conteo, f["02_ARTICULO"], int(f["04_ALM"]) if str(f["04_ALM"]).isdigit() else None,
                    f["01_FECHA"], erp, wms, brecha, antes, f["05_ESTADO"], movio_en, (f["21_LECTURA"] or "")[:400], ejecucion_id)
        sev, tipo = R04_SEVERIDAD.get(f["05_ESTADO"]), f["05_ESTADO"]
        detalle = f["21_LECTURA"] or f["05_ESTADO"]
        if f["05_ESTADO"] == "CONCILIADO":
            cuenta["conciliadas"] += 1
            if antes is not None and antes >= 1:
                sev, cuenta["antes"] = "A", cuenta["antes"] + 1
                tipo = "REGISTRADA ANTES DE LLEGAR"
                detalle = "Registrada antes de llegar. " + detalle
        if not sev:
            continue
        if conteo and str(conteo) in de_prueba:
            cuenta["de_prueba"] = cuenta.get("de_prueba", 0) + 1
            continue
        if conteo and str(conteo) in del_servicio and tipo != "REGISTRADA ANTES DE LLEGAR" and parametro(cur, "recepcion.reglas_activas", "0") == "1":
            cuenta["del_servicio"] = cuenta.get("del_servicio", 0) + 1
            continue
        r = registrar(cur, ejecucion_id, {
            "regla_id": "R04", "severidad": sev, "tipo": tipo, "tercero": f.get("13_PROVEEDOR"), "empresa": empresa,
            "almacen_id": int(f["04_ALM"]) if str(f["04_ALM"]).isdigit() else None, "articulo_id": f["02_ARTICULO"],
            "documento_erp": (entrada or "")[:30] if es_erp else None, "conteo_wms": conteo,
            "cantidad_esperada": erp, "cantidad_observada": wms, "diferencia": brecha,
            "semana_hecho": _semana(dt.date.fromisoformat(f["01_FECHA"])), "sla_horas": 24, "area": "Logistica",
            "detalle": detalle})
        cuenta[r] += 1
    return cuenta


# ── R05: el transito de ruta (clase 26) con cantidad ────────────────────────

R05_SEVERIDAD = {"SIN ENVÍO": "A", "ENVÍO CERRADO SIN REVERSO": "A", "ENVÍO ABIERTO": "B"}


def r05(cur, ejecucion_id, hasta, hoy=None):
    """
    La clase 26 casi siempre va en cero; cuando trae cantidad descuenta de
    verdad, y si el envio no se cargo o se cerro sin reversarla, el sistema
    queda con menos de lo que hay (las servilletas AGUILA: +15 exactos).

    Se evaluan TODOS los transitos con cantidad hasta `hasta`, de cualquier
    fecha: un envio abierto desde 2025 sigue descontando hoy. der_ruta se
    rehace entera (son decenas de filas). El efecto es en unidades del master:
    transito + facturado - cargado, cuando es positivo.
    """
    hoy = hoy or dt.date.today().isoformat()
    transito_dias = int(parametro(cur, "ruta.transito_dias", 1))
    habiles = _dias_habiles_fn(cur)
    envios = {}
    for r in cur.execute("""SELECT empresa, envio_id, MAX(ISNULL(estado, '')), MIN(fecha) FROM mod.fct_envio
                            WHERE es_vigente = 1 GROUP BY empresa, envio_id""").fetchall():
        envios[(_txt(r[0]), int(r[1]))] = (_txt(r[2]), r[3])
    packing = {}
    for r in cur.execute("""SELECT empresa, envio_id, articulo_id, SUM(cargada), SUM(facturada) FROM mod.fct_packing
                            GROUP BY empresa, envio_id, articulo_id""").fetchall():
        packing[(_txt(r[0]), int(r[1]), P.cod(r[2]))] = (float(r[3] or 0), float(r[4] or 0))
    filas = cur.execute("""
        SELECT f.empresa, f.documento_id, MIN(f.fecha_documento), f.almacen_id, f.articulo_id, SUM(f.cantidad),
               COALESCE(a.factor_a_master, 1)
        FROM mod.fct_movimiento f
        LEFT JOIN mod.dim_articulo a ON a.articulo_id = f.articulo_id AND a.es_vigente = 1
        WHERE f.clase_id = 26 AND f.cantidad <> 0 AND f.borrado_en_origen_ts IS NULL AND f.fecha_documento <= ?
        GROUP BY f.empresa, f.documento_id, f.almacen_id, f.articulo_id, COALESCE(a.factor_a_master, 1)
        -- El transito que se desconto y se reverso en el mismo envio (-0.5 y +0.5) suma cero: no es un transito con cantidad.
        HAVING ABS(SUM(f.cantidad)) >= 0.0001""", hasta).fetchall()
    cur.execute("DELETE FROM mod.der_ruta")
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0, "estados": {}}
    for r in filas:
        emp, doc, dia, alm, art, cant, factor = _txt(r[0]), _txt(r[1]), r[2], int(r[3]), P.cod(r[4]), float(r[5]), float(r[6] or 1)
        envio = int(doc) if doc.isdigit() else None
        est, fecha_env = envios.get((emp, envio), ("", None)) if envio is not None else ("", None)
        car, fa = packing.get((emp, envio, art), (0.0, 0.0)) if envio is not None else (0.0, 0.0)
        dias = habiles(dia, hoy)       # habiles: el envio del viernes sigue «en ruta» el fin de semana
        efecto, estado, lectura = P.estado_ruta(cant * factor, car * factor, fa * factor, est, dias, transito_dias)
        cuenta["filas"] += 1
        cuenta["estados"][estado] = cuenta["estados"].get(estado, 0) + 1
        cur.execute("""INSERT INTO mod.der_ruta (empresa, envio_id, articulo_id, dia, almacen_id, cargado, facturado, transito, efecto,
                       estado_envio, estado, ejecucion_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    emp, envio or 0, art, dia, alm, round(car, 4), round(fa, 4), round(cant, 4), round(efecto / factor, 4),
                    est or None, estado, ejecucion_id)
        sev = R05_SEVERIDAD.get(estado)
        if not sev:
            continue
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R05", "severidad": sev, "tipo": estado, "empresa": emp, "almacen_id": alm, "articulo_id": art,
            "documento_erp": doc[:30], "cantidad_esperada": round(car, 4), "cantidad_observada": round(cant, 4),
            "diferencia": round(efecto / factor, 4), "semana_hecho": _semana(dia), "sla_horas": 24, "area": "Despacho",
            "detalle": "%s (envío %s del %s%s). %s" % (estado.capitalize(), doc, dia, (", %s" % est) if est else "", lectura)})
        cuenta[rr] += 1
    return cuenta


# ── R06: despacho sin factura y sobreventa ──────────────────────────────────

R06_LECTURAS = {"SIN FACTURA": "B", "FACTURADO DE MENOS": "B", "FACTURA ANULADA": "B", "FACTURADO DE MÁS": "B"}


def familia_articulos(cur):
    """master -> [(articulo, factor a master)], el mismo y sus dependientes."""
    fam = {}
    for r in cur.execute("""SELECT articulo_id, COALESCE(master_id, articulo_id), COALESCE(factor_a_master, 1)
                            FROM mod.dim_articulo WHERE es_vigente = 1""").fetchall():
        fam.setdefault(P.cod(r[1]), []).append((P.cod(r[0]), float(r[2] or 1)))
    return fam


def existencia_familia(cur, familia, master, alms, fe, ligado):
    """
    (existia, entradas) en unidades del master: la existencia del grupo de
    almacenes al inicio del dia `fe`, sumando el kardex HACIA ADELANTE desde el
    primer movimiento, y las entradas de ese dia (sin traslados entre los dos
    libros cuando el grupo es el edificio). El script SQL del WMS lo hace hacia
    atras desde la existencia de hoy; aqui la historia esta en la base.
    """
    arts = familia.get(master) or [(master, 1.0)]
    factor = dict(arts)
    marcas = ",".join("?" * len(arts))
    alm_marcas = ",".join("?" * len(alms))
    existia = entradas = 0.0
    for r in cur.execute("""
        SELECT f.articulo_id,
               SUM(CASE WHEN f.fecha_documento < ? THEN f.cantidad_firmada ELSE 0 END),
               SUM(CASE WHEN f.fecha_documento = ? AND c.accion = 'Entrada' AND (? = 0 OR f.clase_id NOT IN (27, 28, 29, 30))
                        THEN f.cantidad_firmada ELSE 0 END)
        FROM mod.fct_movimiento f
        LEFT JOIN mod.dim_clase_movimiento c ON c.clase_id = f.clase_id
        WHERE f.articulo_id IN (%s) AND f.almacen_id IN (%s) AND f.borrado_en_origen_ts IS NULL AND f.fecha_documento <= ?
        GROUP BY f.articulo_id""" % (marcas, alm_marcas), fe, fe, 1 if ligado else 0, *[a for a, _ in arts], *alms, fe).fetchall():
        fct = factor.get(P.cod(r[0]), 1.0)
        existia += float(r[1] or 0) * fct
        entradas += float(r[2] or 0) * fct
    return existia, entradas


def severidad_r06(lectura, sobre, en_plazo):
    """
    La severidad de una linea de packing, o None si no es hallazgo. Funcion pura.

    La lectura manda (R06_LECTURAS, todas criticas); «SIN FACTURA» dentro de su
    plazo de facturacion todavia no es nada. La sobreventa sola es observacion,
    y NO le baja la severidad a una lectura critica: cargado sin factura y,
    ademas, sobrevendido, sigue siendo critico. Hasta el 05/10/2026 la bajaba
    (un `if sobre: sev = "A"` despues de la lectura); ninguna linea habia caido
    en las dos cosas a la vez.
    """
    sev = None if en_plazo else R06_LECTURAS.get(lectura)
    return sev or ("A" if sobre else None)


def r06(cur, ejecucion_id, desde, hasta, hoy=None):
    """
    La linea de packing: lo cargado sin factura (o facturado de menos, o con la
    factura anulada) es mercancia que salio y el kardex no sabe; y la
    sobreventa —despachar lo que el sistema no tenia— se juzga con la existencia
    del edificio al inicio del dia del envio, sumada desde la base.

    Un despacho sin factura todavia no es hallazgo mientras no pase
    ruta.transito_dias (1) dia HABIL desde el envio, este abierto o completado:
    el camion se carga y se completa en la tarde y se factura a la manana
    siguiente. En septiembre de 2026, de 1,131 facturas de packing, 346 se
    hicieron el dia del envio, 609 al dia siguiente, 75 a los dos y 101 a los
    tres (viernes a lunes). Antes solo esperaba el envio abierto, y el 01/10 la
    corrida de las 09:06 levanto 45 «sin factura» del camion del 30/09 que se
    facturo a las 09:07. El pedido duplicado (gemelo facturado) queda escrito y
    no dispara.
    """
    hoy = hoy or dt.date.today().isoformat()
    transito_dias = int(parametro(cur, "ruta.transito_dias", 1))
    habiles = _habiles_fn(cur)
    hoy_d = dt.date.fromisoformat(str(hoy))
    familia = familia_articulos(cur)
    filas = cur.execute("""
        SELECT p.empresa, p.envio_id, p.pedido, p.articulo_id, p.fecha, p.fecha_envio, p.almacen_id, p.estado_ruta, p.pedida,
               p.cargada, p.facturada, p.facturada_anulada, p.factura, p.lectura, p.pedido_gemelo, p.factura_gemela,
               COALESCE(a.master_id, p.articulo_id), COALESCE(a.factor_a_master, 1)
        FROM mod.fct_packing p LEFT JOIN mod.dim_articulo a ON a.articulo_id = p.articulo_id AND a.es_vigente = 1
        WHERE p.fecha >= ? AND p.fecha <= ?""", desde, hasta).fetchall()
    cache = {}
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": len(filas), "sin_factura": 0, "duplicados": 0, "sobreventas": 0,
              "lecturas": {}}
    for r in filas:
        emp, envio, pedido, art = _txt(r[0]), int(r[1]), _txt(r[2]), P.cod(r[3])
        fecha, fe, alm, est_ruta = r[4], r[5] or r[4], r[6], _txt(r[7])
        cargada, facturada, lectura = float(r[9] or 0), float(r[10] or 0), _txt(r[13])
        master, factor = P.cod(r[16]), float(r[17] or 1)
        cuenta["lecturas"][lectura] = cuenta["lecturas"].get(lectura, 0) + 1
        if lectura == "PEDIDO DUPLICADO":
            cuenta["duplicados"] += 1
        if lectura == "SIN FACTURA":
            cuenta["sin_factura"] += 1
        # La sobreventa, con la existencia del edificio al inicio del dia del envio.
        grupo = [101, 102] if alm in (101, 102) else ([alm] if alm else [])
        sobre, quedo_c, existia_c, entr_c = False, None, None, None
        if grupo and fe:
            k = (master, tuple(grupo), fe)
            if k not in cache:
                cache[k] = existencia_familia(cur, familia, master, grupo, fe, len(grupo) > 1)
            existia, entradas = cache[k]
            quedo, sobre = P.sobreventa(existia, entradas, cargada * factor, facturada * factor)
            existia_c, entr_c, quedo_c = round(existia / factor, 3), round(entradas / factor, 3), round(quedo / factor, 3)
        cur.execute("""UPDATE mod.fct_packing SET existia = ?, entradas = ?, quedo = ?, sobreventa = ?
                       WHERE empresa = ? AND envio_id = ? AND pedido = ? AND articulo_id = ?""",
                    existia_c, entr_c, quedo_c, 1 if sobre else 0, emp, envio, pedido, art)
        if sobre:
            cuenta["sobreventas"] += 1
        en_plazo = lectura == "SIN FACTURA" and habiles(fe, hoy_d) <= transito_dias
        if en_plazo:
            cuenta["por_facturar"] = cuenta.get("por_facturar", 0) + 1
        sev = severidad_r06(lectura, sobre, en_plazo)
        if not sev:
            continue
        partes = []
        if lectura in R06_LECTURAS:
            partes.append("%s: cargado %s, facturado %s (pedido %s, envío %s del %s, %s)."
                          % (lectura.capitalize(), round(cargada, 3), round(facturada, 3), pedido, envio, fecha, est_ruta or "sin estado"))
        if sobre:
            partes.append("Sobreventa: el edificio tenía %s al inicio del %s, entraron %s, se despacharon %s y quedó %s."
                          % (existia_c, fe, entr_c, round(max(cargada, facturada), 3), quedo_c))
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R06", "severidad": sev, "tipo": lectura if lectura in R06_LECTURAS else "SOBREVENTA",
            "empresa": emp, "almacen_id": alm, "articulo_id": art,
            "documento_erp": pedido[:30], "cantidad_esperada": round(cargada, 4), "cantidad_observada": round(facturada, 4),
            "diferencia": round(cargada - facturada, 4), "semana_hecho": _semana(fecha), "sla_horas": 24, "area": "Facturacion",
            "detalle": " ".join(partes)})
        cuenta[rr] += 1
    return cuenta


# ── Lo que desaparece sin que nadie lo cerrara ──────────────────────────────

def marcar_desaparecidas(cur, ejecucion_id, regla_id, inicio_ts, desde=None, hasta=None):
    """
    Un hallazgo abierto que esta corrida de su regla NO volvio a ver queda como
    «Desaparecida», no como cerrado: el 21/09 en el 202 los residuos
    «desaparecieron» porque alguien metio un ajuste manual. Solo se juzga lo que
    la corrida cubrio: si corrio con rango, los hallazgos cuya semana cae en el.
    """
    filtro, params = "", [regla_id, inicio_ts]
    if desde and hasta:
        # Solo las semanas que el rango cubre desde su lunes. Con un rango que
        # empieza un jueves, la semana de ese jueves se evaluo a medias: lo del
        # lunes al miercoles no se miro, y no por eso desaparecio.
        lunes = dt.date.fromisoformat(str(desde))
        while lunes.weekday() != 0:
            lunes += dt.timedelta(days=1)
        if lunes > dt.date.fromisoformat(str(hasta)):
            return 0
        filtro = " AND semana_hecho >= ? AND semana_hecho <= ?"
        params += [_semana(lunes), _semana(dt.date.fromisoformat(str(hasta)))]
    filas = cur.execute("""SELECT hallazgo_id, estado FROM aud.hallazgo
                           WHERE regla_id = ? AND estado IN ('Abierta', 'Reabierta', 'En investigacion')
                             AND visto_ultima_vez_ts < ?""" + filtro, *params).fetchall()
    ahora = dt.datetime.now().replace(microsecond=0)
    for hid, antes in filas:
        cur.execute("""UPDATE aud.hallazgo SET estado = 'Desaparecida', verificado_en = ? WHERE hallazgo_id = ?""", ejecucion_id, hid)
        cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                       VALUES (?, ?, 'motor', 'desaparece', ?, 'Desaparecida',
                               'la corrida ya no lo detecto y nadie lo habia cerrado: revisar que lo cerro')""", hid, ahora, antes)
    return len(filas)


def linea_base(cur, ejecucion_id, regla_id, fecha):
    """
    El dia uno lo existente es «heredado» con plazo propio (decision de Victor).
    Devuelve True si esta corrida ES la linea base de la regla (no habia una) y
    deja el renglon en aud.linea_base; el conteo lo escribe quien registra.
    """
    ya = cur.execute("SELECT 1 FROM aud.linea_base WHERE regla_id = ?", regla_id).fetchone()
    if ya:
        EN_LINEA_BASE[regla_id] = False
        return False
    cur.execute("""INSERT INTO aud.linea_base (fecha_arranque, regla_id, heredados, rd_total, ejecucion_id)
                   VALUES (?, ?, 0, NULL, ?)""", fecha, regla_id, ejecucion_id)
    EN_LINEA_BASE[regla_id] = True
    return True


def _cerrar_linea_base(cur, regla_id, heredados):
    cur.execute("UPDATE aud.linea_base SET heredados = ? WHERE regla_id = ? AND heredados = 0", heredados, regla_id)
    EN_LINEA_BASE[regla_id] = False


def con_linea_base(cur, ejecucion_id, regla_id, cuenta_fn, fecha=None):
    """Corre una regla dentro de su linea base si es la primera vez; cierra la linea con lo que nacio."""
    es_base = linea_base(cur, ejecucion_id, regla_id, fecha or dt.date.today())
    cuenta = cuenta_fn()
    if es_base:
        nuevos = cuenta.get("nuevo", 0) if "nuevo" in cuenta else sum(v.get("nuevo", 0) for v in cuenta.values() if isinstance(v, dict))
        _cerrar_linea_base(cur, regla_id, nuevos)
        cuenta["heredados"] = nuevos
    return cuenta


# ── R08, R09 y R13: lo que la foto del dia deja ver ─────────────────────────

SALDO_TOL = 0.005
FRACCION_TOL = 0.001


def r08_r09_r13(cur, ejecucion_id, fecha=None):
    """
    Sobre foto.existencia_diaria del dia:
      R08 saldo negativo, por libro (el kardex del almacen) y por edificio (el
          101 y el 102 sumados): un negativo que el otro libro cubre es
          igualmente un libro que miente. Critico apenas ocurre (Victor), salvo
          el residuo (residuo_fn), que queda como observacion.
      R09 fraccion imposible: decimales en el saldo de un articulo que en doce
          meses nunca se fracciono (es_fraccionable = 0). Bloqueante.
      R13 saldo guardado descuadrado: exist_guardada distinta del kardex. Solo
          se puede juzgar con una foto de hoy (una foto pasada no trae lo
          guardado). descuadre_nuevo = la foto anterior con existencia no lo
          tenia.
    El dia uno todo lo hallado es heredado, y queda escrito en aud.linea_base.
    """
    if fecha is None:
        fila = cur.execute("SELECT MAX(fecha) FROM foto.existencia_diaria WHERE exist_guardada IS NOT NULL").fetchone()
        fecha = fila[0] if fila and fila[0] else cur.execute("SELECT MAX(fecha) FROM foto.existencia_diaria").fetchone()[0]
    if fecha is None:
        raise SystemExit("no hay ninguna foto; corre cargar.py --foto")
    fecha = dt.date.fromisoformat(str(fecha))
    con_exist = bool(cur.execute("SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ? AND exist_guardada IS NOT NULL", fecha).fetchone()[0])
    anterior = cur.execute("SELECT MAX(fecha) FROM foto.existencia_diaria WHERE fecha < ? AND exist_guardada IS NOT NULL", fecha).fetchone()[0]

    filas = cur.execute("""
        SELECT f.empresa, f.almacen_id, f.articulo_id, f.saldo_kardex, f.exist_guardada, f.descuadre, a.edificio,
               ISNULL(d.es_fraccionable, 1)
        FROM foto.existencia_diaria f
        JOIN mod.dim_almacen a ON a.almacen_id = f.almacen_id AND a.en_alcance = 1
        LEFT JOIN mod.dim_articulo d ON d.articulo_id = f.articulo_id AND d.es_vigente = 1
        WHERE f.fecha = ?""", fecha).fetchall()
    # El edificio: la suma de los libros del mismo articulo.
    edificio = {}
    for r in filas:
        k = (r[6], P.cod(r[2]))
        edificio[k] = edificio.get(k, 0.0) + float(r[3])
    previos = {}
    if anterior:
        for r in cur.execute("""SELECT empresa, almacen_id, articulo_id, descuadre FROM foto.existencia_diaria
                                WHERE fecha = ? AND descuadre IS NOT NULL""", anterior).fetchall():
            previos[(_txt(r[0]), int(r[1]), P.cod(r[2]))] = float(r[3])

    # Un descuadre que es la misma diferencia que un envio dejo en el transito (R05) no es un problema nuevo: el
    # 06/10/2026 diez avisos de envio cerrado sin reverso desaparecieron a las 11:01 y los mismos diez articulos, con
    # la misma diferencia, aparecieron como existencia descuadrada; ocho pasaron de observacion a critico.
    envios = {}
    for r in cur.execute("""SELECT almacen_id, articulo_id, diferencia, documento_erp, codigo_citable FROM aud.hallazgo
                            WHERE regla_id = 'R05' AND diferencia IS NOT NULL AND visto_ultima_vez_ts >= DATEADD(day, -10, ?)""", fecha).fetchall():
        if r[0] is not None and r[1]:
            envios.setdefault((int(r[0]), P.cod(r[1])), []).append((abs(float(r[2])), _txt(r[3]), _txt(r[4])))
    base = {rid: linea_base(cur, ejecucion_id, rid, fecha) for rid in ("R08", "R09", "R13")}
    cuenta = {rid: {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0, "heredados": 0} for rid in ("R08", "R09", "R13")}
    residuo = residuo_fn(cur)
    cur.execute("DELETE FROM mod.der_saldo_estado WHERE fecha = ?", fecha)
    semana = _semana(fecha)
    for r in filas:
        emp, alm, art, saldo = _txt(r[0]), int(r[1]), P.cod(r[2]), float(r[3])
        exist = None if r[4] is None else float(r[4])
        descuadre = None if r[5] is None else float(r[5])
        edif, fraccionable = r[6], bool(r[7])
        saldo_ed = edificio.get((edif, art), saldo)
        neg_libro = saldo < -SALDO_TOL
        neg_edif = saldo_ed < -SALDO_TOL
        fraccion = (not fraccionable) and abs(saldo - round(saldo)) > FRACCION_TOL
        desc = descuadre is not None and abs(descuadre) > SALDO_TOL
        desc_nuevo = desc and abs(previos.get((emp, alm, art), 0.0)) <= SALDO_TOL
        if not (neg_libro or neg_edif or fraccion or desc):
            continue
        cur.execute("""INSERT INTO mod.der_saldo_estado (fecha, articulo_id, almacen_id, saldo, saldo_edificio, negativo_libro,
                       negativo_edificio, fraccion_imposible, descuadre, descuadre_nuevo, ejecucion_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    fecha, art, alm, round(saldo, 4), round(saldo_ed, 4), 1 if neg_libro else 0, 1 if neg_edif else 0,
                    1 if fraccion else 0, None if descuadre is None else round(descuadre, 4), 1 if desc_nuevo else 0, ejecucion_id)
        comun = {"empresa": emp, "almacen_id": alm, "articulo_id": art, "semana_hecho": semana}
        if neg_libro:
            # El edificio solo informa: si el otro libro cubre el negativo, se dice; si no, tambien.
            if edif == str(alm):
                detalle = "El kardex del %s suma %s al %s: hay salidas registradas sin la entrada que las cubra." % (alm, round(saldo, 3), fecha)
            elif neg_edif:
                detalle = ("El kardex del %s suma %s al %s y el edificio %s queda en %s: el otro libro no lo cubre."
                           % (alm, round(saldo, 3), fecha, edif, round(saldo_ed, 3)))
            else:
                detalle = ("El kardex del %s suma %s al %s; el edificio %s queda en %s: el otro libro lo cubre, pero este libro miente."
                           % (alm, round(saldo, 3), fecha, edif, round(saldo_ed, 3)))
            menor = residuo(saldo, art)
            h = dict(comun, regla_id="R08", tipo="SALDO NEGATIVO", severidad="A" if menor else "B", cantidad_observada=round(saldo, 4),
                     diferencia=round(min(saldo, saldo_ed), 4), sla_horas=24, area="Saldos", detalle=detalle + (RESIDUO if menor else ""),
                     es_heredado=base["R08"], arrastrado_desde=semana if base["R08"] else None)
            cuenta["R08"]["filas"] += 1
            cuenta["R08"][registrar(cur, ejecucion_id, h)] += 1
        if fraccion:
            h = dict(comun, regla_id="R09", tipo="FRACCIÓN IMPOSIBLE", severidad="B", cantidad_observada=round(saldo, 4), diferencia=round(saldo - round(saldo), 4),
                     sla_horas=48, area="Saldos", es_heredado=base["R09"], arrastrado_desde=semana if base["R09"] else None,
                     detalle="El saldo del %s es %s y el artículo no se fracciona (doce meses sin un movimiento con decimales)." % (alm, round(saldo, 4)))
            cuenta["R09"]["filas"] += 1
            cuenta["R09"][registrar(cur, ejecucion_id, h)] += 1
        if desc:
            menor = residuo(descuadre, art)
            de_envio = next((x for x in envios.get((alm, art), []) if abs(x[0] - abs(descuadre)) <= SALDO_TOL), None)
            h = dict(comun, regla_id="R13", tipo="DESCUADRE DE UN ENVÍO" if de_envio else "EXISTENCIA DESCUADRADA",
                     severidad="A" if (menor or de_envio) else "B", cantidad_esperada=round(exist, 4), cantidad_observada=round(saldo, 4),
                     diferencia=round(descuadre, 4), sla_horas=48, area="Sistemas", es_heredado=base["R13"],
                     arrastrado_desde=semana if base["R13"] else None,
                     detalle="El ERP guarda %s y su kardex suma %s al %s: descuadre de %s%s.%s%s" % (
                         round(exist, 3), round(saldo, 3), fecha, round(descuadre, 3),
                         "" if desc_nuevo or not anterior else " (ya estaba en la foto del %s)" % anterior, RESIDUO if menor else "",
                         (" Es la misma diferencia que el envío %s dejó en el tránsito (%s): no es un problema nuevo." % (de_envio[1], de_envio[2]))
                         if de_envio else ""))
            cuenta["R13"]["filas"] += 1
            cuenta["R13"][registrar(cur, ejecucion_id, h)] += 1
    for rid in ("R08", "R09", "R13"):
        if base[rid]:
            cuenta[rid]["heredados"] = cuenta[rid]["nuevo"]
            _cerrar_linea_base(cur, rid, cuenta[rid]["nuevo"])
    cuenta["fecha"] = fecha
    cuenta["con_exist"] = con_exist
    return cuenta


# ── R07: la devolucion de tres vias ─────────────────────────────────────────

R07_SEVERIDAD = {"SIN REINGRESO": "B", "REINGRESO DESCUADRADO": "B", "DEVUELTA DE MÁS": "B",
                 "SIN FACTURA DE ORIGEN": "A", "EN OTRA SUCURSAL": "A"}


def filas_devoluciones(cur, desde, hasta):
    """
    Una fila por devolucion y master, en unidades del master: lo devuelto, lo
    que su factura de origen traia de esa familia, y lo que reingreso al
    inventario con la clase 7 (el kardex la conoce como sucursal + devolucion).
    """
    reing = {}
    ini = (dt.date.fromisoformat(str(desde)) - dt.timedelta(days=1)).isoformat()
    fin = (dt.date.fromisoformat(str(hasta)) + dt.timedelta(days=2)).isoformat()
    for r in cur.execute("""
        SELECT f.empresa, f.documento_id, COALESCE(a.master_id, f.articulo_id), SUM(ABS(f.cantidad) * COALESCE(a.factor_a_master, 1))
        FROM mod.fct_movimiento f LEFT JOIN mod.dim_articulo a ON a.articulo_id = f.articulo_id AND a.es_vigente = 1
        WHERE f.clase_id = 7 AND f.borrado_en_origen_ts IS NULL AND f.fecha_documento >= ? AND f.fecha_documento <= ?
        GROUP BY f.empresa, f.documento_id, COALESCE(a.master_id, f.articulo_id)""", ini, fin).fetchall():
        reing[(_txt(r[0]), _txt(r[1]), P.cod(r[2]))] = float(r[3] or 0)
    por = {}
    for r in cur.execute("""
        SELECT empresa, sucursal_id, devolucion_id, documento_id, doc_kardex, fecha, sucursal_factura, doc_factura, master_id, factor,
               devuelta, facturada, rd_neto, observacion
        FROM mod.fct_devolucion
        WHERE ISNULL(estado, '') <> 'Anulada' AND fecha >= ? AND fecha <= ? AND devuelta <> 0""", desde, hasta).fetchall():
        k = (_txt(r[0]), int(r[1]), int(r[2]), P.cod(r[8]))
        d = por.setdefault(k, {"empresa": k[0], "sucursal": k[1], "devolucion": k[2], "master": k[3], "doc": _txt(r[3]), "doc_kardex": _txt(r[4]),
                               "fecha": r[5], "sucursal_factura": r[6], "factura": _txt(r[7]), "devuelta": 0.0, "facturada": 0.0,
                               "rd_neto": 0.0, "observacion": _txt(r[13])})
        d["devuelta"] += float(r[10] or 0) * float(r[9] or 1)
        d["facturada"] = max(d["facturada"], float(r[11] or 0))      # la misma para toda la familia en esa factura
        d["rd_neto"] += float(r[12] or 0)
    filas = []
    for k, d in por.items():
        d["reingresada"] = reing.get((d["empresa"], d["doc_kardex"], d["master"]), 0.0)
        d["tiene_factura"] = bool(d["factura"])
        filas.append(d)
    return filas


def r07(cur, ejecucion_id, desde, hasta):
    """
    La devolucion de venta, conciliada en tres vias (mod.der_devolucion_ciclo):
    sin reingreso al inventario, reingreso que no cuadra con lo devuelto, sin
    factura de origen, devuelto mas de lo facturado, o en otra sucursal. En
    2026 el ERP reingresa todo solo: el riesgo que queda no es el reingreso que
    falta, es el reingreso automatico de mercancia que nadie inspecciono.
    """
    filas = filas_devoluciones(cur, desde, hasta)
    # Hasta donde llega el kardex de la base. Una devolucion de ese dia o
    # posterior todavia no puede tener su reingreso aqui: el 01/10/2026, con las
    # devoluciones cargadas hoy y el kardex de ayer, 14 de 15 «sin reingreso»
    # eran falsas. Se dejan como pendientes de kardex, sin hallazgo.
    k = cur.execute("""SELECT MAX(inicio_ts) FROM ctl.extraccion WHERE tabla_origen = 'TinvMovimientosDetalle'
                        AND estado = 'ok' AND modo IN ('incremental', 'completa')""").fetchone()[0]
    kardex_al = k.date() if k else None
    cur.execute("""DELETE c FROM mod.der_devolucion_ciclo c
                   WHERE EXISTS (SELECT 1 FROM mod.fct_devolucion d WHERE d.empresa = c.empresa AND d.documento_id = c.documento
                                 AND d.fecha >= ? AND d.fecha <= ?)""", desde, hasta)
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": len(filas), "banderas": {}}
    for d in filas:
        bandera, efecto = P.bandera_devolucion(d["devuelta"], d["facturada"], d["reingresada"], d["tiene_factura"],
                                               d["sucursal"], d["sucursal_factura"])
        if bandera == "SIN REINGRESO" and kardex_al is not None and d["fecha"] >= kardex_al:
            cuenta["pendientes_kardex"] = cuenta.get("pendientes_kardex", 0) + 1
            cur.execute("""INSERT INTO mod.der_devolucion_ciclo (empresa, documento, articulo_id, factura, devuelta, facturada, reingresada,
                           rd_neto, estado, ejecucion_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDIENTE DE KARDEX', ?)""",
                        d["empresa"], d["doc"], d["master"], d["factura"] or None, round(d["devuelta"], 4), round(d["facturada"], 4),
                        round(d["reingresada"], 4), round(d["rd_neto"], 2), ejecucion_id)
            continue
        cur.execute("""INSERT INTO mod.der_devolucion_ciclo (empresa, documento, articulo_id, factura, devuelta, facturada, reingresada,
                       rd_neto, estado, ejecucion_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    d["empresa"], d["doc"], d["master"], d["factura"] or None, round(d["devuelta"], 4), round(d["facturada"], 4),
                    round(d["reingresada"], 4), round(d["rd_neto"], 2), bandera or "CONCILIADA", ejecucion_id)
        if not bandera:
            continue
        cuenta["banderas"][bandera] = cuenta["banderas"].get(bandera, 0) + 1
        lectura = {
            "SIN REINGRESO": "se devolvieron %s y nada reingresó al inventario" % round(d["devuelta"], 3),
            "REINGRESO DESCUADRADO": "se devolvieron %s y reingresaron %s" % (round(d["devuelta"], 3), round(d["reingresada"], 3)),
            "SIN FACTURA DE ORIGEN": "reingresaron %s y la factura de origen no existe" % round(d["reingresada"], 3),
            "DEVUELTA DE MÁS": "se devolvieron %s y la factura %s solo traía %s" % (round(d["devuelta"], 3), d["factura"], round(d["facturada"], 3)),
            "EN OTRA SUCURSAL": "se devolvió en la %s lo que se facturó en la %s" % (d["sucursal"], d["sucursal_factura"]),
        }[bandera]
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R07", "severidad": R07_SEVERIDAD[bandera], "tipo": bandera, "empresa": d["empresa"], "almacen_id": d["sucursal"],
            "articulo_id": d["master"], "documento_erp": d["doc"][:30], "cantidad_esperada": round(d["devuelta"], 4),
            "cantidad_observada": round(d["reingresada"], 4), "diferencia": round(efecto, 4), "rd_impacto": round(abs(d["rd_neto"]), 2),
            "semana_hecho": _semana(d["fecha"]), "sla_horas": 48, "area": "Facturacion",
            "detalle": "%s en la devolución %s del %s: %s.%s" % (bandera.capitalize(), d["doc"], d["fecha"], lectura,
                                                               (" Dice: «%s»" % d["observacion"][:100]) if d["observacion"] else "")})
        cuenta[rr] += 1
    return cuenta


# ── R01, R10, R11, R14 y R15: lo que alguien escribe a mano ─────────────────

def _observaciones(cur):
    """(empresa, transaccion, clase) -> la transaccion vigente; y por (empresa, transaccion) para el movimiento."""
    por = {}
    for r in cur.execute("""SELECT empresa, transaccion_id, clase_id, observacion, estado, fecha, registrado_ts, auditable,
                                   conteo_citado, hallazgo_citado, sucursal_id
                            FROM mod.fct_transaccion WHERE es_vigente = 1""").fetchall():
        d = {"obs": _txt(r[3]), "estado": _txt(r[4]), "fecha": r[5], "registrado": r[6], "auditable": r[7],
             "conteo": r[8], "hallazgo": r[9], "sucursal": r[10], "clase": int(r[2])}
        por[(_txt(r[0]), int(r[1]), int(r[2]))] = d
        por.setdefault((_txt(r[0]), int(r[1])), d)
    return por


def _habiles_fn(cur):
    habil = {r[0]: r[1] for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo").fetchall()}

    def habiles(a, b):
        n, d = 0, a
        while d < b:
            d += dt.timedelta(days=1)
            n += 1 if habil.get(d, d.weekday() < 5) else 0
        return n
    return habiles


def _dias_habiles_fn(cur):
    """
    dias(a, b) en dias habiles del calendario operativo, con fechas o textos
    AAAA-MM-DD; negativo si b es anterior, None si falta alguna. Es la forma
    que pareo.py espera en dias_fn.
    """
    habiles = _habiles_fn(cur)

    def fecha(v):
        if isinstance(v, dt.datetime):
            return v.date()
        return v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v)[:10])

    def dias(a, b):
        if not a or not b:
            return None
        a, b = fecha(a), fecha(b)
        return habiles(a, b) if b >= a else -habiles(b, a)
    return dias


def r01(cur, ejecucion_id, hasta):
    """
    Documentos del ERP que siguen abiertos. Una transaccion Abierta existe pero
    no ha movido el kardex: «no existe contrapartida» fue una conclusion falsa
    por no mirar aqui. Se evaluan todas, de cualquier fecha.
    """
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0}
    for r in cur.execute("""SELECT empresa, transaccion_id, clase_id, sucursal_id, fecha, estado, registros, observacion, rd_costo_total
                            FROM mod.fct_transaccion
                            WHERE es_vigente = 1 AND ISNULL(estado, '') <> 'Completa' AND fecha <= ?""", hasta).fetchall():
        cuenta["filas"] += 1
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R01", "severidad": "B", "tipo": "TRANSACCIÓN ABIERTA", "empresa": _txt(r[0]), "almacen_id": r[3], "documento_erp": str(r[1]),
            "rd_impacto": None if r[8] is None else round(abs(float(r[8])), 2),
            "articulo_id": "clase %d" % int(r[2]), "semana_hecho": _semana(r[4]), "sla_horas": 24, "area": "Inventario",
            "detalle": "La transacción %s (clase %d, %s renglones) del %s sigue «%s»: existe y no ha movido el kardex. %s"
                       % (r[1], int(r[2]), r[6], r[4], _txt(r[5]) or "sin estado", _txt(r[7])[:160])})
        cuenta[rr] += 1
    return cuenta


def r10(cur, ejecucion_id, desde, hasta):
    """
    El ajuste manual (clases 17, 18, 19), por documento, a mod.der_ajuste_control:
      · mas de ajuste.umbral_aprobacion_rd y sin aprobacion valida -> critico,
        solo si ajuste.exigir_aprobacion no es 0. Se suspendio el 05/10/2026:
        la captura de aprobaciones no existe todavia y el sistema no las ve;
      · no auditable (la observacion no cita origen ni explica) -> advertencia;
      · y el PAR DE CRUCE: entradas y salidas del mismo dia, edificio y familia
        cuyo neto, en unidades del master, pasa de la unidad minima de venta.
    """
    umbral = float(parametro(cur, "ajuste.umbral_aprobacion_rd", 1000))
    exigir = str(parametro(cur, "ajuste.exigir_aprobacion", "1")).strip().lower() not in ("0", "no", "false")
    obs = _observaciones(cur)
    aprob = {}
    for r in cur.execute("SELECT documento_citado, MIN(aprobacion_id) FROM mod.fct_aprobacion WHERE valida = 1 GROUP BY documento_citado").fetchall():
        aprob[_txt(r[0])] = r[1]
    # La unidad minima de venta de cada master: el menor factor de sus dependientes, o 1.
    umin = {}
    for r in cur.execute("""SELECT COALESCE(master_id, articulo_id), MIN(factor_a_master) FROM mod.dim_articulo
                            WHERE es_vigente = 1 AND factor_a_master > 0 AND factor_a_master < 1 GROUP BY COALESCE(master_id, articulo_id)""").fetchall():
        umin[P.cod(r[0])] = float(r[1])
    filas = cur.execute("""
        SELECT f.empresa, f.documento, f.fecha_documento, f.almacen_id, f.articulo_id, f.clase_id, f.cantidad_firmada,
               f.cantidad * ISNULL(f.rd_costo, 0), f.transaccion_id, a.edificio, COALESCE(d.master_id, f.articulo_id),
               COALESCE(d.factor_a_master, 1), d.familia_prefijo, d.subclase, d.subclase_es_rubro
        FROM mod.fct_movimiento f
        JOIN mod.dim_almacen a ON a.almacen_id = f.almacen_id AND a.en_alcance = 1
        LEFT JOIN mod.dim_articulo d ON d.articulo_id = f.articulo_id AND d.es_vigente = 1
        WHERE f.clase_id IN (17, 18, 19) AND f.borrado_en_origen_ts IS NULL AND f.fecha_documento >= ? AND f.fecha_documento <= ?""",
                       desde, hasta).fetchall()
    docs, pares = {}, {}
    for r in filas:
        emp, doc, fecha = _txt(r[0]), str(r[1]), r[2]
        d = docs.setdefault((emp, doc), {"fecha": fecha, "alm": int(r[3]), "rd": 0.0, "clase": int(r[5]), "tid": r[8], "renglones": 0})
        d["rd"] += abs(float(r[7] or 0))
        d["renglones"] += 1
        fam = K.familia(r[12], r[13], r[14], r[4])
        g = pares.setdefault((fecha, r[9], fam), {"neto": 0.0, "ent": False, "sal": False, "docs": set(), "masters": set(), "emp": emp, "alm": int(r[3])})
        q = float(r[6]) * float(r[11] or 1)
        g["neto"] += q
        g["ent"] = g["ent"] or q > 0
        g["sal"] = g["sal"] or q < 0
        g["docs"].add((emp, doc))
        g["masters"].add(P.cod(r[10]))
    netos = {}
    for (fecha, edif, fam), g in pares.items():
        if not (g["ent"] and g["sal"]):
            continue
        tol = min(umin.get(m, 1.0) for m in g["masters"])
        for k in g["docs"]:
            netos[k] = (round(g["neto"], 4), tol)

    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": len(docs), "sin_aprobacion": 0, "no_auditables": 0, "pares": 0}
    for (emp, doc), d in docs.items():
        t = obs.get((emp, int(d["tid"]), d["clase"])) or obs.get((emp, int(d["tid"]))) if d["tid"] is not None else None
        texto = t["obs"] if t else ""
        aud, motivo = K.auditable(texto, d["clase"])
        c = K.citas(texto)
        ap = aprob.get(doc)
        neto, tol = netos.get((emp, doc), (None, None))
        cur.execute("""MERGE mod.der_ajuste_control AS x USING (SELECT ? AS e, ? AS d) AS s ON x.empresa = s.e AND x.documento = s.d
                       WHEN MATCHED THEN UPDATE SET fecha = ?, auditable = ?, conteo_citado = ?, hallazgo_citado = ?, neto_par = ?, tolerancia = ?,
                            rd_total = ?, aprobacion_id = ?, ejecucion_id = ?
                       WHEN NOT MATCHED THEN INSERT (empresa, documento, fecha, auditable, conteo_citado, hallazgo_citado, neto_par, tolerancia,
                            rd_total, aprobacion_id, ejecucion_id) VALUES (s.e, s.d, ?, ?, ?, ?, ?, ?, ?, ?, ?);""",
                    emp, doc, d["fecha"], 1 if aud else 0, c["conteo"], c["hallazgo"], neto, tol, round(d["rd"], 2), ap, ejecucion_id,
                    d["fecha"], 1 if aud else 0, c["conteo"], c["hallazgo"], neto, tol, round(d["rd"], 2), ap, ejecucion_id)
        sin_aprob = exigir and d["rd"] > umbral and ap is None
        partes, sev = [], None
        if sin_aprob:
            sev = "B"
            cuenta["sin_aprobacion"] += 1
            partes.append("Mueve RD$ %s y no tiene aprobación registrada (el umbral es RD$ %s)." % ("{:,.0f}".format(d["rd"]), "{:,.0f}".format(umbral)))
        if aud is False:
            sev = sev or "A"
            cuenta["no_auditables"] += 1
            partes.append("No es auditable: %s." % motivo)
        if not sev:
            continue
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R10", "severidad": sev, "tipo": "SIN APROBACIÓN" if sin_aprob else "NO AUDITABLE",
            "empresa": emp, "almacen_id": d["alm"], "documento_erp": doc,
            "rd_impacto": round(d["rd"], 2), "semana_hecho": _semana(d["fecha"]), "sla_horas": 48, "area": "Inventario",
            "detalle": "Ajuste %s del %s (%d renglones). %s%s" % (doc, d["fecha"], d["renglones"], " ".join(partes),
                                                                  (" Dice: «%s»" % texto[:120]) if texto else "")})
        cuenta[rr] += 1
    for (fecha, edif, fam), g in pares.items():
        if not (g["ent"] and g["sal"]):
            continue
        tol = min(umin.get(m, 1.0) for m in g["masters"])
        if abs(g["neto"]) <= tol + 1e-9:
            continue
        cuenta["pares"] += 1
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R10", "severidad": "B", "tipo": "PAR DE CRUCE DESCUADRADO", "empresa": g["emp"], "almacen_id": g["alm"],
            "documento_erp": ("PAR-%s-%s" % (fecha.strftime("%Y%m%d"), fam))[:30], "diferencia": round(g["neto"], 4),
            "semana_hecho": _semana(fecha), "sla_horas": 48, "area": "Inventario",
            "detalle": "Par de cruce descuadrado el %s en %s, familia %s: entradas y salidas dejan un neto de %s (tolerancia %s). Documentos: %s."
                       % (fecha, edif, fam, round(g["neto"], 3), tol, ", ".join(sorted(d for _, d in g["docs"]))[:120])})
        cuenta[rr] += 1
    return cuenta


def r11(cur, ejecucion_id, hasta, hoy=None):
    """
    a) El ajuste declarado provisional que nadie reverso en provisional.dias
       (7): por RENGLON, no por documento (el 10102706 metio 18 y 20 fardos y el
       10102708 corrigio solo los 18). Se evaluan todos, de cualquier fecha.
    b) Los prestamos (clases 15 y 16): saldo neto en dinero por contraparte con
       antiguedad FIFO; advertencia a los prestamo.dias_advertencia (70),
       bloqueante a los prestamo.dias_bloqueante (100), tolerancia en RD$.
    """
    hoy = dt.date.fromisoformat(hoy) if hoy else dt.date.today()
    hasta_d = dt.date.fromisoformat(str(hasta))
    dias = int(parametro(cur, "provisional.dias", 7))
    obs = _observaciones(cur)
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "provisionales": 0, "sin_reversar": 0, "prestamos": 0}
    M = cur.execute("""SELECT empresa, documento, fecha_documento, almacen_id, articulo_id, cantidad_firmada, cantidad * ISNULL(rd_costo, 0),
                              transaccion_id, clase_id
                       FROM mod.fct_movimiento
                       WHERE clase_id IN (17, 18, 19) AND cantidad <> 0 AND borrado_en_origen_ts IS NULL AND fecha_documento <= ?""", hasta).fetchall()
    idx = {}
    for r in M:
        idx.setdefault((P.cod(r[4]), int(r[3])), []).append(r)
    for r in M:
        t = (obs.get((_txt(r[0]), int(r[7]), int(r[8]))) or obs.get((_txt(r[0]), int(r[7])))) if r[7] is not None else None
        if not t or not K.es_provisional(t["obs"]):
            continue
        cuenta["provisionales"] += 1
        firmada = float(r[5])
        reverso = any(o[2] >= r[2] and o[1] != r[1] and abs(float(o[5]) + firmada) < 0.01 for o in idx[(P.cod(r[4]), int(r[3]))])
        if reverso or (hoy - r[2]).days <= dias:
            continue
        cuenta["sin_reversar"] += 1
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R11", "severidad": "B", "tipo": "PROVISIONAL SIN REVERSAR", "empresa": _txt(r[0]), "almacen_id": int(r[3]),
            "articulo_id": P.cod(r[4]),
            "documento_erp": str(r[1]), "diferencia": round(firmada, 4), "rd_impacto": round(abs(float(r[6] or 0)), 2),
            "semana_hecho": _semana(r[2]), "sla_horas": 72, "area": "Inventario",
            "detalle": "Declarado provisional el %s y sin reversar en %d días (el plazo es %d): %s de %s. Dice: «%s»"
                       % (r[2], (hoy - r[2]).days, dias, round(firmada, 3), P.cod(r[4]), t["obs"][:120])})
        cuenta[rr] += 1

    # b) prestamos
    adv, blo = int(parametro(cur, "prestamo.dias_advertencia", 70)), int(parametro(cur, "prestamo.dias_bloqueante", 100))
    tol = float(parametro(cur, "prestamo.tolerancia_rd", 1000))
    docs = {}
    for r in cur.execute("""SELECT empresa, documento, clase_id, MIN(fecha_documento), SUM(cantidad * ISNULL(rd_costo, 0)), MIN(transaccion_id)
                            FROM mod.fct_movimiento WHERE clase_id IN (15, 16) AND borrado_en_origen_ts IS NULL
                            GROUP BY empresa, documento, clase_id""").fetchall():
        t = (obs.get((_txt(r[0]), int(r[5]), int(r[2]))) or obs.get((_txt(r[0]), int(r[5])))) if r[5] is not None else None
        docs[(_txt(r[0]), str(r[1]), int(r[2]))] = (r[3], round(float(r[4] or 0), 2), K.contraparte(t["obs"] if t else ""))
    cur.execute("DELETE FROM mod.fct_prestamo")
    for (emp, doc, clase), (fecha, rd, contra) in docs.items():
        cur.execute("INSERT INTO mod.fct_prestamo (empresa, documento, clase_id, fecha, rd_valor, contraparte) VALUES (?, ?, ?, ?, ?, ?)",
                    emp, doc, clase, fecha, rd, contra)
    grupos = {}
    for (emp, doc, clase), (fecha, rd, contra) in docs.items():
        grupos.setdefault((contra, emp), []).append((fecha, clase, rd))
    semana = _semana(hasta_d)
    for (contra, emp), movs in grupos.items():
        saldo, viejo, cola = K.saldo_fifo(movs, hasta_d)
        cur.execute("""MERGE mod.der_prestamo_saldo AS x USING (SELECT ? AS c, ? AS e, ? AS s) AS k
                         ON x.contraparte = k.c AND x.empresa = k.e AND x.semana_id = k.s
                       WHEN MATCHED THEN UPDATE SET rd_saldo = ?, dias_mas_viejo = ?, ejecucion_id = ?
                       WHEN NOT MATCHED THEN INSERT (contraparte, empresa, semana_id, rd_saldo, dias_mas_viejo, ejecucion_id)
                            VALUES (k.c, k.e, k.s, ?, ?, ?);""", contra, emp, semana, saldo, viejo, ejecucion_id, saldo, viejo, ejecucion_id)
        cuenta["prestamos"] += 1
        sev = "B" if viejo > blo else "A" if viejo > adv else None
        if abs(saldo) < tol or not sev:
            continue
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R11", "severidad": sev, "tipo": "PRÉSTAMO SIN SALDAR", "tercero": contra, "empresa": emp,
            "documento_erp": ("PRESTAMO-" + contra)[:30],
            "rd_impacto": abs(saldo), "semana_hecho": semana, "sla_horas": 72, "area": "Inventario",
            "detalle": "Préstamos con %s: saldo neto de RD$ %s %s, y el tramo más viejo lleva %d días (observación a los %d, crítico a los %d). Sin acuerdo escrito."
                       % (contra, "{:,.0f}".format(abs(saldo)), "a favor" if saldo > 0 else "en contra", viejo, adv, blo)})
        cuenta[rr] += 1
    return cuenta


def r14(cur, ejecucion_id, desde, hasta):
    """Decimales residuales (clase 23) que no son residuo: una unidad o mas, o RD$ 500 o mas."""
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0}
    for r in cur.execute("""SELECT empresa, documento, fecha_documento, almacen_id, articulo_id, cantidad_firmada, cantidad * ISNULL(rd_costo, 0)
                            FROM mod.fct_movimiento
                            WHERE clase_id = 23 AND borrado_en_origen_ts IS NULL AND fecha_documento >= ? AND fecha_documento <= ?
                              AND (ABS(cantidad) >= 1 OR ABS(cantidad * ISNULL(rd_costo, 0)) >= 500)""", desde, hasta).fetchall():
        cuenta["filas"] += 1
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R14", "severidad": "A", "tipo": "DECIMALES QUE NO SON RESIDUO", "empresa": _txt(r[0]), "almacen_id": int(r[3]),
            "articulo_id": P.cod(r[4]),
            "documento_erp": str(r[1]), "diferencia": round(float(r[5]), 4), "rd_impacto": round(abs(float(r[6] or 0)), 2),
            "semana_hecho": _semana(r[2]), "sla_horas": 72, "area": "Saldos",       # «Saldos» = R08, R09 y R14 (direccion, 01/12/2026)
            "detalle": "Entró como «decimales» %s unidades (RD$ %s) el %s: eso no es un residuo."
                       % (round(float(r[5]), 3), "{:,.0f}".format(abs(float(r[6] or 0))), r[2])})
        cuenta[rr] += 1
    return cuenta


def r15(cur, ejecucion_id, desde, hasta):
    """
    El registro retrodatado: la transaccion cuya hora REAL de registro
    (MODIFICADO) es posterior a la foto de corte de la semana de su fecha
    (bloqueante: entra a una semana ya dictaminada y la reabre), o que se
    registro con mas de retrodatado.dias habiles de atraso (advertencia).
    """
    dias = int(parametro(cur, "retrodatado.dias", 1))
    hora = parametro(cur, "corte.hora", "18:00")
    habiles = _habiles_fn(cur)
    viernes = {}
    for r in cur.execute("SELECT semana_id, MAX(fecha) FROM ctl.calendario_operativo WHERE DATEPART(weekday, fecha) BETWEEN 2 AND 6 GROUP BY semana_id").fetchall():
        viernes[_txt(r[0])] = dt.datetime.combine(r[1], dt.time(int(hora[:2]), int(hora[3:5]))) + dt.timedelta(hours=1)
    cuenta = {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0, "reabren": 0, "atraso": 0}
    for r in cur.execute("""SELECT empresa, transaccion_id, clase_id, sucursal_id, fecha, registrado_ts, rd_costo_total
                            FROM mod.fct_transaccion WHERE es_vigente = 1 AND fecha >= ? AND fecha <= ? AND registrado_ts IS NOT NULL""",
                         desde, hasta).fetchall():
        fecha, reg = r[4], r[5]
        foto = viernes.get(_semana(fecha))
        que = K.clasificar_retro(fecha, reg, foto, habiles, dias)
        if not que:
            continue
        cuenta["filas"] += 1
        cuenta["reabren" if que == "REABRE" else "atraso"] += 1
        rr = registrar(cur, ejecucion_id, {
            "regla_id": "R15", "severidad": "B" if que == "REABRE" else "A", "tipo": "REABRE SEMANA" if que == "REABRE" else "REGISTRO CON ATRASO",
            "rd_impacto": None if r[6] is None else round(abs(float(r[6])), 2), "empresa": _txt(r[0]), "almacen_id": r[3],
            "documento_erp": str(r[1]), "articulo_id": "clase %d" % int(r[2]), "semana_hecho": _semana(fecha), "sla_horas": 24,
            "area": "Inventario",
            "detalle": ("La transacción %s tiene fecha %s y se registró el %s, después de la foto de corte de su semana (%s): la reabre."
                        % (r[1], fecha, reg, foto) if que == "REABRE" else
                        "La transacción %s tiene fecha %s y se registró el %s: %d días hábiles de atraso (se tolera %d)."
                        % (r[1], fecha, reg, habiles(fecha, reg.date()), dias))})
        cuenta[rr] += 1
    return cuenta


# ── El cierre de la semana: dos firmas ──────────────────────────────────────

ABIERTOS = ("Abierta", "Reabierta", "En investigacion")


def estado_de_la_semana(cur, semana_id):
    """
    Lo que la semana tiene abierto: bloqueantes (B) y advertencias (A) de esa
    semana o arrastrados. Un bloqueante abierto = No cerrada; solo advertencias
    = Con excepciones (con aprobacion de gerencia); nada = Limpio.

    Lo aislado por una excepcion de politica (aislado_por) no cuenta en b ni en
    a: no impide el cierre. Pero mientras haya algo aislado la semana no queda
    «Limpia»: es, a lo mas, «Con excepciones».
    """
    b, a, hb, ha, ais = cur.execute("""
        SELECT SUM(CASE WHEN es_heredado = 0 AND aislado_por IS NULL AND severidad_actual = 'B' THEN 1 ELSE 0 END),
               SUM(CASE WHEN es_heredado = 0 AND aislado_por IS NULL AND severidad_actual = 'A' THEN 1 ELSE 0 END),
               SUM(CASE WHEN es_heredado = 1 AND severidad_actual = 'B' THEN 1 ELSE 0 END),
               SUM(CASE WHEN es_heredado = 1 AND severidad_actual = 'A' THEN 1 ELSE 0 END),
               SUM(CASE WHEN es_heredado = 0 AND aislado_por IS NOT NULL THEN 1 ELSE 0 END)
        FROM aud.hallazgo
        WHERE estado IN ('Abierta', 'Reabierta', 'En investigacion') AND semana_hecho <= ?""", semana_id).fetchone()
    b, a, hb, ha, ais = int(b or 0), int(a or 0), int(hb or 0), int(ha or 0), int(ais or 0)
    # Lo heredado (la linea base del dia uno) tiene plazo propio y no cierra la
    # semana; va en el acta, aparte. Lo nuevo de esta semana o arrastrado de
    # una anterior si.
    return ("No cerrada" if b else "Con excepciones" if (a or ais) else "Limpio"), b, a, hb, ha


def cerrar_semana(cur, semana_id, analista=None, gerente=None, aprobacion=None, ejecucion_id=None):
    """
    Precierre: calcula el estado y lo escribe. Con las dos firmas y sin
    bloqueantes abiertos, cierra (Limpio o Con excepciones, esta ultima con la
    aprobacion de gerencia escrita). Con bloqueantes abiertos no hay firma que
    valga: queda No cerrada y arrastra. Deja la foto de corte en foto.corte.
    """
    import json
    import hashlib
    dias = cur.execute("SELECT MIN(fecha), MAX(fecha) FROM ctl.calendario_operativo WHERE semana_id = ? AND DATEPART(weekday, fecha) BETWEEN 2 AND 6", semana_id).fetchone()
    if not dias or not dias[0]:
        raise SystemExit("la semana %s no esta en ctl.calendario_operativo" % semana_id)
    inicio, fin = dias
    hora = parametro(cur, "corte.hora", "18:00")
    corte_ts = dt.datetime.combine(fin, dt.time(int(hora[:2]), int(hora[3:5])))
    foto_ts = corte_ts + dt.timedelta(hours=1)
    estado, b, a, hb, ha = estado_de_la_semana(cur, semana_id)
    firmada = bool(analista and gerente)
    if estado == "No cerrada":
        final = "No cerrada"
    elif estado == "Con excepciones":
        final = "Con excepciones" if (firmada and aprobacion) else "Precierre"
    else:
        final = "Limpio" if firmada else "Precierre"

    # La foto de corte: que extracciones y cuantas filas habia al cerrar.
    extr = [int(r[0]) for r in cur.execute("SELECT extraccion_id FROM ctl.extraccion WHERE estado = 'ok' AND inicio_ts >= ? AND inicio_ts < ?",
                                            dt.datetime.combine(inicio, dt.time()), foto_ts + dt.timedelta(days=3)).fetchall()]
    filas = {}
    for t in ("foto.existencia_diaria", "mod.fct_movimiento", "mod.fct_conteo_wms", "mod.fct_recepcion_erp", "mod.fct_recepcion_wms",
              "mod.fct_envio", "mod.fct_packing", "aud.hallazgo"):
        filas[t] = cur.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
    conjunto = json.dumps({"semana": semana_id, "extracciones": extr, "filas": filas}, sort_keys=True)
    huella = hashlib.sha256(conjunto.encode("utf-8")).hexdigest()
    cur.execute("""MERGE foto.corte AS t USING (SELECT ? AS s) AS x ON t.semana_id = x.s
                   WHEN MATCHED THEN UPDATE SET corte_ts = ?, foto_ts = ?, extracciones = ?, filas_por_tabla = ?, huella_conjunto = ?
                   WHEN NOT MATCHED THEN INSERT (semana_id, corte_ts, foto_ts, extracciones, filas_por_tabla, huella_conjunto)
                        VALUES (?, ?, ?, ?, ?, ?);""",
                semana_id, corte_ts, foto_ts, json.dumps(extr), json.dumps(filas), huella,
                semana_id, corte_ts, foto_ts, json.dumps(extr), json.dumps(filas), huella)
    cur.execute("""MERGE aud.cierre_semana AS t USING (SELECT ? AS s) AS x ON t.semana_id = x.s
                   WHEN MATCHED THEN UPDATE SET estado = ?, corte_ts = ?, foto_semana_id = ?, version_reglas = 1,
                        firma_analista = CASE WHEN ? IN ('Limpio', 'Con excepciones') THEN ? ELSE NULL END,
                        firma_gerente = CASE WHEN ? IN ('Limpio', 'Con excepciones') THEN ? ELSE NULL END,
                        aprobacion_excepciones = CASE WHEN ? = 'Con excepciones' THEN ? ELSE NULL END
                   WHEN NOT MATCHED THEN INSERT (semana_id, inicio, fin, corte_ts, estado, foto_semana_id, version_reglas, firma_analista,
                        firma_gerente, aprobacion_excepciones)
                        VALUES (?, ?, ?, ?, ?, ?, 1,
                                CASE WHEN ? IN ('Limpio', 'Con excepciones') THEN ? ELSE NULL END,
                                CASE WHEN ? IN ('Limpio', 'Con excepciones') THEN ? ELSE NULL END,
                                CASE WHEN ? = 'Con excepciones' THEN ? ELSE NULL END);""",
                semana_id, final, corte_ts, semana_id, final, analista, final, gerente, final, aprobacion,
                semana_id, inicio, fin, corte_ts, final, semana_id, final, analista, final, gerente, final, aprobacion)
    return {"semana": semana_id, "inicio": inicio, "fin": fin, "corte_ts": corte_ts, "calculado": estado, "estado": final,
            "bloqueantes": b, "advertencias": a, "heredados_b": hb, "heredados_a": ha, "firmada": firmada, "huella": huella[:12]}


def reabrir_semana(cur, semana_id, por, motivo):
    """Una semana cerrada se reabre con nombre y motivo; lo que estaba firmado queda en la fila."""
    if not cur.execute("SELECT 1 FROM aud.cierre_semana WHERE semana_id = ?", semana_id).fetchone():
        raise SystemExit("la semana %s no tiene cierre" % semana_id)
    cur.execute("""UPDATE aud.cierre_semana SET estado = 'Reabierta', reabierta_por = ?, reabierta_motivo = ? WHERE semana_id = ?""",
                por, (motivo or "")[:300], semana_id)
    return True


def main():
    p = argparse.ArgumentParser(description="Las reglas del cierre contra la base")
    p.add_argument("--desde", default=None)
    p.add_argument("--hasta", default=None)
    p.add_argument("--semanas", type=int, default=5, help="sin --desde: cuantas semanas mirar, contando la que corre (5)")
    p.add_argument("--modo", default="marcha_blanca", choices=("marcha_blanca", "firme"))
    p.add_argument("--reglas", default="R12,R01,R02,R03,R04,R05,R06,R07,R08,R09,R10,R11,R13,R14,R15,R16,R17,R18,R19,R20,R21,R22,R23,R24,R25,R26,R28",
                   help="cuales correr, separadas por coma")
    p.add_argument("--foto-fecha", default=None, help="la foto que juzgan R08/R09/R13 (sin el, la ultima con existencia)")
    p.add_argument("--cerrar", default=None, help="semana a cerrar, p.ej. 2026-W40 (precierre sin firmas)")
    p.add_argument("--analista", default=None)
    p.add_argument("--gerente", default=None)
    p.add_argument("--aprobacion", default=None, help="texto de la aprobacion de gerencia para cerrar con excepciones")
    p.add_argument("--reabrir", default=None, help="semana a reabrir")
    p.add_argument("--por", default=None)
    p.add_argument("--motivo", default=None)
    p.add_argument("--recepcion", action="store_true",
                   help="solo las reglas de la recepcion del servicio (la vuelta corta): R16 a R26 y lo de R04, R08 y R12 que juzga sus RECs")
    p.add_argument("--revalorar", action="store_true",
                   help="al final, revalora todo lo abierto que se valora por costo (la vuelta de las 6:10 p. m.)")
    a = p.parse_args()
    if a.recepcion:
        a.reglas = "R16,R17,R18,R19,R20,R21,R22,R23,R24,R25,R26"
    if a.cerrar or a.reabrir:
        a.reglas = ""   # cerrar o reabrir no vuelve a correr las reglas
    reglas = {x.strip().upper() for x in a.reglas.split(",")}
    # Las reglas de rango necesitan uno: sin el, las ultimas --semanas (5), desde
    # su lunes. Semanas enteras, para que «desaparecida» pueda juzgarlas; y
    # cinco, porque un hallazgo solo se vuelve a mirar si la corrida cubre su
    # semana: el pareo de recepciones espera la entrada del ERP hasta 30 dias, y
    # con una ventana corta lo que Compras cierra tarde quedaba abierto para
    # siempre. Lo mas viejo se repasa con --desde (el domingo, el año entero).
    hoy = dt.date.today()
    lunes = hoy - dt.timedelta(days=hoy.weekday())
    desde_rango = a.desde or (lunes - dt.timedelta(days=7 * (max(a.semanas, 1) - 1))).isoformat()
    hasta_rango = a.hasta or hoy.isoformat()

    with B.conexion() as con:
        cur = con.cursor()
        eid = abrir_ejecucion(cur, tipo="corte" if a.cerrar else "manual", modo=a.modo)
        print("ejecucion %d (modo %s) · del %s al %s" % (eid, a.modo, desde_rango, hasta_rango))
        if reglas & {"R04", "R12"}:
            for aviso in avisos_wms(cur):
                print("AVISO WMS: " + aviso)
        if reglas - {""}:
            abc = derivar_abc(cur)
            if abc is not None:
                print("ABC: %d articulos clasificados · A %d, B %d, C %d" % (sum(abc.values()), abc["A"], abc["B"], abc["C"]))
        inicio_ts = dt.datetime.now().replace(microsecond=0)
        if "R12" in reglas:
            c = con_linea_base(cur, eid, "R12", lambda: r12(cur, eid, a.desde, a.hasta))
            import reglas_recepcion as RR
            if RR.activas(cur):
                print(RR.r12_recepcion(cur, eid, inicio_ts))
            print("R12: %d asuntos «cerrados con ajuste»: %d cerrados a tiempo, %d tarde, %d sin cerrar · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["asuntos"], c["al_dia"], c["tarde"], c["abiertos"], c["nuevo"], c["sigue"], c["reabierto"],
                     marcar_desaparecidas(cur, eid, "R12", inicio_ts, a.desde, a.hasta)))
        if "R02" in reglas or "R03" in reglas:
            b2 = linea_base(cur, eid, "R02", dt.date.today())
            b3 = linea_base(cur, eid, "R03", dt.date.today())
            c = r02_r03(cur, eid, desde_rango, hasta_rango)
            if b2:
                _cerrar_linea_base(cur, "R02", c["R02"]["nuevo"])
            if b3:
                _cerrar_linea_base(cur, "R03", c["R03"]["nuevo"])
            for k in ("R02", "R03"):
                print("%s: %d filas pareadas · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                      % (k, c[k]["filas"], c[k]["nuevo"], c[k]["sigue"], c[k]["reabierto"],
                         marcar_desaparecidas(cur, eid, k, inicio_ts, desde_rango, hasta_rango)))
        if "R04" in reglas:
            c = con_linea_base(cur, eid, "R04", lambda: r04(cur, eid, desde_rango, hasta_rango))
            import reglas_recepcion as RR
            if RR.activas(cur):
                print(RR.r04_recepcion(cur, eid, inicio_ts))
            if c["pendientes_wms"]:
                print("R04: %d entradas del ERP del %s en adelante, ultimo dia del WMS en la base: no se juzgan" % (c["pendientes_wms"], c["wms_al"]))
            print("R04: %d filas · %d conciliadas (%d registradas antes de llegar) · %d traspasos de Optimar · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], c["conciliadas"], c["antes"], c.get("traspasos", 0), c["nuevo"], c["sigue"], c["reabierto"],
                     marcar_desaparecidas(cur, eid, "R04", inicio_ts, desde_rango, hasta_rango)))
        if "R05" in reglas:
            c = con_linea_base(cur, eid, "R05", lambda: r05(cur, eid, hasta_rango))
            print("R05: %d transitos con cantidad · %s · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], ", ".join("%s %d" % (k, v) for k, v in sorted(c["estados"].items())), c["nuevo"], c["sigue"], c["reabierto"],
                     marcar_desaparecidas(cur, eid, "R05", inicio_ts)))
        if "R06" in reglas:
            c = con_linea_base(cur, eid, "R06", lambda: r06(cur, eid, desde_rango, hasta_rango))
            if c.get("por_facturar"):
                print("R06: %d lineas sin factura todavia dentro del plazo (un dia habil): no se juzgan" % c["por_facturar"])
            print("R06: %d lineas · %d sin factura, %d con gemelo, %d sobreventas · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], c["sin_factura"], c["duplicados"], c["sobreventas"], c["nuevo"], c["sigue"], c["reabierto"],
                     marcar_desaparecidas(cur, eid, "R06", inicio_ts, desde_rango, hasta_rango)))
        if "R07" in reglas:
            c = con_linea_base(cur, eid, "R07", lambda: r07(cur, eid, desde_rango, hasta_rango))
            print("R07: %d devoluciones por articulo · %s · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], ", ".join("%s %d" % (k, v) for k, v in sorted(c["banderas"].items())) or "todas concilian",
                     c["nuevo"], c["sigue"], c["reabierto"], marcar_desaparecidas(cur, eid, "R07", inicio_ts, desde_rango, hasta_rango)))
        if "R01" in reglas:
            c = con_linea_base(cur, eid, "R01", lambda: r01(cur, eid, hasta_rango))
            print("R01: %d documentos abiertos · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], c["nuevo"], c["sigue"], c["reabierto"], marcar_desaparecidas(cur, eid, "R01", inicio_ts)))
        if "R10" in reglas:
            c = con_linea_base(cur, eid, "R10", lambda: r10(cur, eid, desde_rango, hasta_rango))
            print("R10: %d ajustes manuales · %d sin aprobacion, %d no auditables, %d pares de cruce descuadrados · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], c["sin_aprobacion"], c["no_auditables"], c["pares"], c["nuevo"], c["sigue"], c["reabierto"],
                     marcar_desaparecidas(cur, eid, "R10", inicio_ts, desde_rango, hasta_rango)))
        if "R11" in reglas:
            c = con_linea_base(cur, eid, "R11", lambda: r11(cur, eid, hasta_rango))
            print("R11: %d provisionales, %d sin reversar · %d saldos de prestamo · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["provisionales"], c["sin_reversar"], c["prestamos"], c["nuevo"], c["sigue"], c["reabierto"],
                     marcar_desaparecidas(cur, eid, "R11", inicio_ts)))
        if "R14" in reglas:
            c = con_linea_base(cur, eid, "R14", lambda: r14(cur, eid, desde_rango, hasta_rango))
            print("R14: %d decimales que no son residuo · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], c["nuevo"], c["sigue"], c["reabierto"], marcar_desaparecidas(cur, eid, "R14", inicio_ts, desde_rango, hasta_rango)))
        if "R15" in reglas:
            c = con_linea_base(cur, eid, "R15", lambda: r15(cur, eid, desde_rango, hasta_rango))
            print("R15: %d registros retrodatados (%d reabren su semana, %d con atraso) · %d nuevos, %d que siguen, %d reabiertos · %d desaparecidos"
                  % (c["filas"], c["reabren"], c["atraso"], c["nuevo"], c["sigue"], c["reabierto"],
                     marcar_desaparecidas(cur, eid, "R15", inicio_ts, desde_rango, hasta_rango)))
        if "R28" in reglas:
            # 02/12/2026 (direccion): la factura anulada con movimiento en el kardex (anuladas.py). SIN linea base: lo que
            # encuentre el primer dia es caso (si no, quedaria «heredado» y no se veria en ninguna parte).
            # Si falla, lo dice y las demas reglas siguen.
            try:
                import anuladas as AN
                print(AN.renglon(AN.r28(cur, eid, inicio_ts)))
            except Exception as e:     # noqa: BLE001
                print("AVISO: la R28 no corrio (%s: %s). Las demas reglas siguen." % (type(e).__name__, str(e)[:200]))
        import reglas_recepcion as RR
        if reglas & set(RR.REGLAS) and RR.activas(cur):
            for linea in RR.correr(cur, eid, reglas, inicio_ts):
                print(linea)
        if a.recepcion and RR.activas(cur):
            # La vuelta corta (etapa 6, F5): de R04, R08 y R12, solo lo que juzga las RECs del servicio. Las reglas enteras, y
            # su «desaparecida», las corre la vuelta completa de cada media hora.
            print(RR.r04_recepcion(cur, eid, inicio_ts))
            print(RR.r08_recepcion(cur, eid, inicio_ts))
            print(RR.r12_recepcion(cur, eid, inicio_ts))
        if reglas & {"R08", "R09", "R13"}:
            c = r08_r09_r13(cur, eid, a.foto_fecha)
            if "R08" in reglas and RR.activas(cur):
                print(RR.r08_recepcion(cur, eid, inicio_ts))
            for k in ("R08", "R09", "R13"):
                print("%s (foto del %s%s): %d filas · %d nuevos (%d heredados), %d que siguen, %d reabiertos · %d desaparecidos"
                      % (k, c["fecha"], "" if c["con_exist"] or k != "R13" else ", sin existencia guardada", c[k]["filas"],
                         c[k]["nuevo"], c[k]["heredados"], c[k]["sigue"], c[k]["reabierto"], marcar_desaparecidas(cur, eid, k, inicio_ts)))
        if reglas - {""}:
            aislados = aplicar_excepciones(cur)
            subieron = actualizar_edades(cur)
            print("politica: %d hallazgos cambiaron de lado · edad: %d subieron de nivel de escalamiento" % (aislados, subieron))
        if a.revalorar and not (a.cerrar or a.reabrir):
            # La vuelta de las 6:10 p. m. (direccion, 30/11/2026): todo lo abierto, al costo de hoy. Va entero o no va, y si
            # falla no tumba la corrida: las reglas ya quedaron registradas.
            try:
                con.autocommit = False
                r = revalorar_abiertos(cur)
                con.commit()
                print("REVALORACION: %d abiertos mirados · %d revalorados (RD$ %s -> RD$ %s) · %d con firma, sin tocar"
                      % (r["mirados"], r["revalorados"], format(r["rd_antes"], ",.2f"), format(r["rd_despues"], ",.2f"), r["con_firma"]))
            except Exception as e:     # noqa: BLE001
                try:
                    con.rollback()
                except Exception:      # noqa: BLE001
                    pass
                print("AVISO: la revaloracion de lo abierto no corrio (%s: %s). Lo demas de la corrida quedo como siempre."
                      % (type(e).__name__, str(e)[:200]))
            finally:
                con.autocommit = True
        if a.cerrar:
            r = cerrar_semana(cur, a.cerrar, a.analista, a.gerente, a.aprobacion, eid)
            print("cierre %s (%s a %s, corte %s): calculado %s · %d bloqueantes, %d advertencias abiertas (y %d + %d heredados aparte) · %s%s · huella %s"
                  % (r["semana"], r["inicio"], r["fin"], r["corte_ts"], r["calculado"], r["bloqueantes"], r["advertencias"],
                     r["heredados_b"], r["heredados_a"],
                     r["estado"], " · firmado por %s y %s" % (a.analista, a.gerente) if r["firmada"] and r["estado"] in ("Limpio", "Con excepciones") else "",
                     r["huella"]))
        if a.reabrir:
            reabrir_semana(cur, a.reabrir, a.por or "sin nombre", a.motivo or "")
            print("semana %s reabierta por %s: %s" % (a.reabrir, a.por, a.motivo))
        cur.execute("""UPDATE aud.ejecucion SET fin_ts = ?, estado = 'ok' WHERE ejecucion_id = ?""",
                    dt.datetime.now().replace(microsecond=0), eid)

        print("\n=== aud.hallazgo ===")
        for r in cur.execute("""SELECT regla_id, severidad_actual, estado, COUNT(*), SUM(ABS(rd_impacto))
                                FROM aud.hallazgo GROUP BY regla_id, severidad_actual, estado""").fetchall():
            print("  %-4s %s %-12s %5d" % (r[0], r[1], r[2], r[3]))
        for r in cur.execute("""SELECT TOP 5 codigo_citable, conteo_wms, articulo_id, diferencia, vence_ts
                                FROM aud.hallazgo ORDER BY ABS(diferencia) DESC""").fetchall():
            print("  %-9s %-24s %-14s dif %9s  vence %s" % tuple(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
