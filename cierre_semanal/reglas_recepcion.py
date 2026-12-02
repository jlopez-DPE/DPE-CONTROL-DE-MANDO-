# -*- coding: utf-8 -*-
"""
reglas_recepcion.py - Las reglas de la recepcion del servicio (etapa 6, F2; plan
con visto bueno del 07/11/2026, la R18 corregida el 10/11).

Leen lo que cargar_recepcion.py dejo en mod.fct_rec_* (las vistas aud del
servicio) y, para lo que cruza con el SIC, lo que el propio cierre leyo del SIC
(mod.fct_recepcion_erp, stg.erp_recepcion, mod.fct_movimiento). Escriben con el
mismo registrar de reglas.py: la huella las hace idempotentes, nacen con su
linea base (lo que ya existe el dia que se estrenan es heredado y no avisa) y
cada una deja su evento.

LAS REGLAS NUEVAS (Alta = B, Media = A)

    R16 B  Factura repetida: el servicio rechazo una factura que ya estaba en
           otra REC (factura_repetida), o el SIC tiene dos entradas no anuladas
           del mismo proveedor con la misma factura (sin espacios, guiones ni
           puntos), una de ellas en la ventana.
    R17 B  Conteo corregido despues de ver lo esperado: una por REC.
    R18 B  La misma persona conto la linea en el estante y la reconto. Mientras
           recuento_misma_persona este en true en el servicio, va en «modo
           prueba»: A, estado «Modo prueba», modo_prueba = 1, sin linea base;
           fuera de la semana, del dinero y de las listas. Al pasar a false, lo
           de «modo prueba» queda en «Modo prueba cerrado» y la R18 arranca
           limpia (su linea base es esa corrida).
    R19 B  Investigacion vencida y abierta.
    R20 B  Ajuste aprobado (o sin gerencia) sin referencia del SIC un dia habil
           despues.
    R21 A  Diferencia persistente sin decidir dos dias habiles despues.
    R22 A  Ajuste con gerencia sin aprobar dos dias habiles despues.
    R23 A  Confirmo quien conto (por ausencia de los encargados).
    R24 A  El chofer se nego a firmar el conduce.
    R25 A  El camion paso mas de patio.horas (2) entre la atencion y la salida,
           o sigue sin salida.
    R26 A  Menores acumuladas: RD$ 200 en 30 dias por master y almacen.

LO QUE SE AMPLIA (bajo su regla, con su propia linea base)

    R04 (R04E) las RECs del servicio: si el servicio ligo la entrada, que exista
           en el SIC, del mismo proveedor, con una de sus OC y con lo recibido
           por producto (al master, media unidad): si no, ENTRADA DISTINTA DE
           LO RECIBIDO (B). Si no la ligo y el SIC no la tiene por la
           referencia: ENTRADA PENDIENTE (A) a los 2 dias habiles y ENTRADA
           PENDIENTE, VENCIDA (B) a los 5. R04 ya no juzga esas tareas del WMS
           (salvo «registrada antes de llegar»).
    R08 (R08N) NEGATIVO AL CONTAR (A): la existencia del SIC era negativa al
           empezar el conteo (stock_foto).
    R12 (R12R) REFERENCIA QUE NO EXISTE (B): la referencia que el servicio dio
           por registrada no es en el SIC un ajuste de ese master, en ese
           edificio y por esa cantidad (el 2 % o media unidad).

FUENTES DE DISTINTA EDAD

    Lo que cruza con el SIC no juzga lo posterior a la ultima lectura del SIC
    del cierre que guardo el lote de recepcion (ctl.extraccion.sic_cierre_ts):
    una REC recibida a las 10:00 con el SIC leido a las 09:30 no esta «sin
    entrada»; se cuenta su plazo hasta esa lectura.

QUE SE CIERRA SOLO

    Solo con un registro explicito del servicio: la investigacion cerrada, el
    ajuste con referencia (o aprobado, o rechazado), la diferencia decidida, la
    entrada ligada y cuadrada, la referencia que ya cuadra. Queda «Cerrada» con
    el motivo. Lo demas que deja de verse queda «Desaparecida». Los hechos
    (R16, R17, R18, R23, R24, R25 y NEGATIVO AL CONTAR) no se cierran solos: se
    revisan (F3, el boton [Revisado]).
"""
import calendar
import datetime as dt
import json
import re

import reglas as R

REGLAS = ("R16", "R17", "R18", "R19", "R20", "R21", "R22", "R23", "R24", "R25", "R26")
# R08 es de «Saldos» desde el 02/12/2026 (direccion, 01/12: «Saldos» = R08, R09 y R14), tambien el negativo al contar.
AREA = {"R04": "Compras", "R08": "Saldos", "R12": "Inventario", "R16": "Compras", "R17": "Auditoria", "R18": "Auditoria",
        "R19": "Auditoria", "R20": "Inventario", "R21": "Recepcion", "R22": "Gerencia", "R23": "Auditoria", "R24": "Recepcion",
        "R25": "Recepcion", "R26": "Inventario"}
SLA = {"B": 24, "A": 48}
ABIERTOS = ("Abierta", "Reabierta", "En investigacion")
# 022 del servicio (10/11/2026): lo marcado como prueba (antes de piloto.inicio, o por el Admin) no se juzga ni se cuenta.
VIVO = "borrado_en_origen_ts IS NULL AND es_prueba = 0"
TIPOS_R04 = ("ENTRADA DISTINTA DE LO RECIBIDO", "ENTRADA PENDIENTE", "ENTRADA PENDIENTE, VENCIDA")


# ── ayudas ───────────────────────────────────────────────────────────────────
def activas(cur):
    """El interruptor de estas reglas (ctl.parametro recepcion.reglas_activas): 1 desde que sus bancos pasan y corre su primera vuelta."""
    return str(R.parametro(cur, "recepcion.reglas_activas", "0")).strip() == "1"



def _num(cur, clave, defecto):
    return float(R.parametro(cur, clave, defecto))


def _alm(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _empresa(alm):
    return "OPT" if _alm(alm) == 102 else "DPE"


def _fecha(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    return dt.date.today()


def meses_despues(f, n):
    """La misma fecha n meses despues; el 31 cae en el ultimo dia del mes si no existe (31/01 + 1 = 28 o 29/02)."""
    a, m = divmod(f.month - 1 + n, 12)
    a, m = f.year + a, m + 1
    return f.replace(year=a, month=m, day=min(f.day, calendar.monthrange(a, m)[1]))


def repetidas_en_meses(filas, meses):
    """
    De las entradas de una misma factura del mismo proveedor (rid, fecha, ...), los grupos de las que caen a `meses`
    meses o menos una de otra (decision del 10/11/2026: la «001» de Optimar de 2021 y la de 2026 no son la misma
    factura; la misma a 11 meses si). Ordenadas por fecha, dos seguidas a menos de `meses` quedan en el mismo grupo.
    Las sin fecha no se juntan con nadie. Devuelve solo los grupos con dos entradas distintas o mas.
    """
    con_fecha = sorted((f for f in filas if f[1]), key=lambda f: (f[1], f[0]))
    grupos, actual = [], []
    for f in con_fecha:
        if actual and _fecha(f[1]) > meses_despues(_fecha(actual[-1][1]), meses):
            grupos.append(actual)
            actual = []
        actual.append(f)
    if actual:
        grupos.append(actual)
    return [g for g in grupos if len({f[0] for f in g}) >= 2]


def _nombres(cur):
    try:
        return {str(r[0]): str(r[1]) for r in cur.execute("SELECT usuario_id, nombre FROM mod.dim_rec_usuario").fetchall() if r[1]}
    except Exception:       # noqa: BLE001
        return {}


def horas_exactas(cur):
    """
    horas(desde, hasta): las horas de reloj entre dos momentos sin contar los dias no habiles del calendario del cierre (fines
    de semana y feriados), SIN redondear. reglas.horas_habiles_fn redondea a la decima (6 minutos): con ella 47 h 59 min daban
    48.0 y la regla salia un minuto antes. El borde de estas reglas es exacto.
    """
    if "habil" not in R._CACHE:
        R._CACHE["habil"] = {r[0]: bool(r[1]) for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo").fetchall()}
    habil = R._CACHE["habil"]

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
        return total
    return horas


def _cuenta():
    return {"nuevo": 0, "sigue": 0, "reabierto": 0, "filas": 0}


def _reg(cur, eid, cuenta, regla, sev, tipo, rec=None, entidad=None, articulo=None, almacen=None, tercero=None, detalle="",
         cuando=None, diferencia=None, rd=None, heredado=False, modo_prueba=False, variante=None):
    h = {"regla_id": regla, "severidad": sev, "tipo": tipo[:40], "documento_erp": (str(rec)[:30] if rec else None),
         "conteo_wms": (str(entidad)[:40] if entidad else None), "variante": variante if variante is not None else entidad,
         "articulo_id": (str(articulo)[:20] if articulo else None), "almacen_id": _alm(almacen), "empresa": _empresa(almacen) if almacen else None,
         "tercero": (str(tercero)[:120] if tercero else None), "detalle": detalle[:400], "sla_horas": SLA[sev], "area": AREA.get(regla),
         "semana_hecho": R._semana(_fecha(cuando)), "diferencia": diferencia, "rd_impacto": rd}
    if heredado:
        h.update(es_heredado=True, arrastrado_desde=h["semana_hecho"])
    if modo_prueba:
        h.update(modo_prueba=True, estado_inicial="Modo prueba")
    r = R.registrar(cur, eid, h)
    cuenta[r] += 1
    cuenta["filas"] += 1
    return r


def ultima_lectura_sic(cur):
    """{cierre, servicio}: lo que guardo el ultimo lote bueno de aud.recepciones (la guarda de fuentes de distinta edad)."""
    f = cur.execute("""SELECT TOP 1 sic_cierre_ts, sic_servicio_ts FROM ctl.extraccion WHERE fuente = 'RECEPCION'
                       AND tabla_origen = 'aud.recepciones' AND estado = 'ok' ORDER BY extraccion_id DESC""").fetchone()
    return {"cierre": f[0] if f else None, "servicio": f[1] if f else None}


def modo_prueba_r18(cur):
    """True mientras recuento_misma_persona este en true en el servicio. Sin el dato (el servicio nunca se leyo), tambien: no se alarma sin saber."""
    f = cur.execute("SELECT valor FROM mod.fct_rec_salud WHERE clave = 'conteos.recuento_misma_persona' AND borrado_en_origen_ts IS NULL").fetchone()
    return True if not f else str(f[0]).strip().lower() in ("1", "true", "si", "sí")


TABLAS_PRUEBA = (("mod.fct_rec_recepcion", "rec_id"), ("mod.fct_rec_turno", "turno_id"), ("mod.fct_rec_conteo", "conteo_id"),
                 ("mod.fct_rec_diferencia", "dif_id"), ("mod.fct_rec_ajuste", "ajuste_id"), ("mod.fct_rec_investigacion", "inv_id"))


def es_de_prueba(cur, doc, ent, tipo=None):
    """
    ¿El hallazgo es de algo que el servicio marco como prueba (022)? Su REC o conteo (documento_erp) o su entidad (conteo_wms):
    turno, REC, conteo, diferencia, ajuste o investigacion. En la factura repetida del servicio la REC es la que ya tenia la
    factura: desde la 023 una de prueba tampoco cuenta (decision del 10/11/2026), asi que cuentan las dos.
    """
    claves = [x for x in (ent, doc) if x]
    if not claves:
        return False
    marcas = ",".join("?" * len(claves))
    sql = " UNION ALL ".join("SELECT 1 FROM %s WHERE %s IN (%s) AND es_prueba = 1" % (tabla, col, marcas) for tabla, col in TABLAS_PRUEBA)
    return bool(cur.execute(sql, *(claves * len(TABLAS_PRUEBA))).fetchone())


def justificar_pruebas(cur, eid, regla, inicio_ts, tipos=None):
    """
    Lo abierto de la regla que esta corrida no volvio a ver porque el servicio lo marco como prueba (el Admin, durante el piloto,
    o piloto.inicio): «Justificada», con el motivo en el evento. Antes que lo resuelto y que lo desaparecido. Devuelve cuantos.
    """
    sql = """SELECT hallazgo_id, estado, documento_erp, conteo_wms, tipo FROM aud.hallazgo
             WHERE regla_id = ? AND estado IN ('Abierta', 'Reabierta', 'En investigacion', 'Modo prueba') AND visto_ultima_vez_ts < ?"""
    params = [regla, inicio_ts]
    if tipos:
        sql += " AND tipo IN (%s)" % ",".join("?" * len(tipos))
        params += list(tipos)
    ahora = dt.datetime.now().replace(microsecond=0)
    motivo = "marcado como prueba en el servicio (022): no es operación"
    n = 0
    for hid, antes, doc, ent, tipo in cur.execute(sql, *params).fetchall():
        if not es_de_prueba(cur, R._txt(doc), R._txt(ent), R._txt(tipo)):
            continue
        cur.execute("UPDATE aud.hallazgo SET estado = 'Justificada', cerrado_por = 'servicio', resolucion = ?, verificado_en = ? WHERE hallazgo_id = ?",
                    motivo, eid, hid)
        cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                       VALUES (?, ?, 'motor', 'justifica', ?, 'Justificada', ?)""", hid, ahora, antes, motivo)
        n += 1
    return n


def cerrar_resueltos(cur, eid, regla, inicio_ts, explica, tipos=None):
    """
    Lo abierto de la regla que esta corrida no volvio a ver y que el servicio resolvio con un registro explicito: «Cerrada»,
    con el motivo. Devuelve cuantos. Lo que no tiene explicacion lo deja para marcar_desaparecidas.
    """
    sql = """SELECT hallazgo_id, estado, documento_erp, conteo_wms, articulo_id, tipo FROM aud.hallazgo
             WHERE regla_id = ? AND estado IN ('Abierta', 'Reabierta', 'En investigacion') AND visto_ultima_vez_ts < ?"""
    params = [regla, inicio_ts]
    if tipos:
        sql += " AND tipo IN (%s)" % ",".join("?" * len(tipos))
        params += list(tipos)
    ahora = dt.datetime.now().replace(microsecond=0)
    n = 0
    for hid, antes, doc, ent, art, tipo in cur.execute(sql, *params).fetchall():
        motivo = explica(cur, R._txt(doc), R._txt(ent), R._txt(art), R._txt(tipo))
        if not motivo:
            continue
        cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada', cerrado_por = 'servicio', resolucion = ?, verificado_en = ? WHERE hallazgo_id = ?",
                    motivo[:400], eid, hid)
        cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                       VALUES (?, ?, 'motor', 'cierra', ?, 'Cerrada', ?)""", hid, ahora, antes, motivo[:400])
        n += 1
    return n


def _linea_base_propia(cur, eid, codigo):
    """La linea base de una ampliacion (R04E, R08N, R12R): True si esta corrida la estrena."""
    if cur.execute("SELECT 1 FROM aud.linea_base WHERE regla_id = ?", codigo).fetchone():
        return False
    cur.execute("INSERT INTO aud.linea_base (fecha_arranque, regla_id, heredados, rd_total, ejecucion_id) VALUES (?, ?, 0, NULL, ?)",
                dt.date.today(), codigo, eid)
    return True


# ── R16: factura repetida ────────────────────────────────────────────────────
def clave_factura(f):
    """
    La clave de la factura, la misma de validar.clave_factura del servicio (y turnosClaveFactura del WMS): mayusculas, solo
    letras y numeros, sin ceros a la izquierda. «6231-2333», «6231 2333» y «06231-2333» son la misma. banco_r16 mide la paridad.
    """
    return re.sub(r"[^A-Z0-9]", "", re.sub(r"\s+", " ", str(f or "")).strip().upper()).lstrip("0")


def r16(cur, eid, ahora, desde):
    c = _cuenta()
    nombres = _nombres(cur)
    # 023 (10/11/2026): un intento contra una REC de prueba no cuenta (el servicio ya no lo rechaza; lo de antes, tampoco).
    for mov, ts, turno, rec_ya, actor, datos in cur.execute("""SELECT mov_id, ts, entidad_id, a_estado, actor_id, datos FROM mod.fct_rec_movimiento m
                                                               WHERE accion = 'factura_repetida' AND """ + VIVO + """
                                                                 AND NOT EXISTS (SELECT 1 FROM mod.fct_rec_recepcion r WHERE r.rec_id = m.a_estado
                                                                                 AND r.es_prueba = 1 AND r.borrado_en_origen_ts IS NULL)""").fetchall():
        try:
            d = json.loads(datos or "{}")
        except ValueError:
            d = {}
        _reg(cur, eid, c, "R16", "B", "FACTURA REPETIDA EN EL SERVICIO", rec=rec_ya, entidad=turno, almacen=d.get("almacen"),
             tercero=d.get("proveedor_nombre"), cuando=ts,
             detalle="El servicio rechazó la factura %s de %s el %s: ya estaba en %s. Lo intentó %s."
                     % (d.get("factura") or "?", d.get("proveedor_nombre") or "?", ts.strftime("%d/%m %H:%M") if ts else "?", rec_ya or "?",
                        nombres.get(str(actor), actor or "?")))
    grupos = {}
    for emp, rid, prov, fac, fecha, suc in cur.execute("""SELECT empresa, recepcion_id, proveedor_id, factura_id, fecha, sucursal_id FROM stg.erp_recepcion
                                                          WHERE factura_id IS NOT NULL AND ISNULL(estado, '') NOT IN ('Anulada', 'Cancelada')""").fetchall():
        k = clave_factura(fac)
        if not k or not re.search(r"\d", k):
            continue                 # como el servicio: una factura sin digitos o solo ceros no es una factura
        grupos.setdefault((R._txt(emp), prov, k), []).append((rid, fecha, suc, R._txt(fac)))
    if grupos:
        meses = int(float(R.parametro(cur, "recepcion.factura_repetida_meses", 12)))
        prov_nombre = {r[0]: R._txt(r[1]) for r in cur.execute("SELECT proveedor_id, nombre FROM mod.dim_proveedor").fetchall()}
        for (emp, prov, k), todas in grupos.items():
            if len({f[0] for f in todas}) < 2:
                continue
            # Solo el grupo que llega a la ventana; si hubiera dos (uno viejo y otro reciente), el reciente.
            recientes = [g for g in repetidas_en_meses(todas, meses) if any(_fecha(f[1]) >= desde for f in g)]
            if not recientes:
                continue
            filas = recientes[-1]
            _reg(cur, eid, c, "R16", "B", "FACTURA REPETIDA EN EL SIC", rec="FACT-" + k[:25], entidad="%s|%s|%s" % (emp, prov, k), almacen=filas[-1][2],
                 tercero=prov_nombre.get(prov), cuando=filas[-1][1],
                 detalle="El SIC tiene %d entradas no anuladas de %s con la factura %s en %d meses o menos: %s."
                         % (len(filas), prov_nombre.get(prov) or ("proveedor %s" % prov), filas[0][3], meses,
                            ", ".join("%s %s del %s" % (emp, f[0], f[1].strftime("%d/%m/%Y")) for f in filas)))
    return c


# ── R17: conteo corregido despues de ver lo esperado ─────────────────────────
def r17(cur, eid, ahora, desde):
    c = _cuenta()
    por_rec = {}
    for rec, alm, master, desc, motivo, nota, por, en in cur.execute("""SELECT rec_id, almacen, master_id, descripcion, motivo, nota, por, en
                                                                        FROM mod.fct_rec_correccion WHERE origen = 'correccion' AND """ + VIVO).fetchall():
        x = por_rec.setdefault(rec, {"alm": alm, "lineas": [], "motivos": set(), "en": en, "por": set()})
        x["lineas"].append(master)
        if motivo:
            x["motivos"].add(R._txt(motivo) + ((": " + R._txt(nota)) if nota else ""))
        x["por"].add(R._txt(por))
        if en and (not x["en"] or en > x["en"]):
            x["en"] = en
    nombres = _nombres(cur)
    for rec, x in por_rec.items():
        _reg(cur, eid, c, "R17", "B", "CONTEO CORREGIDO", rec=rec, almacen=x["alm"], cuando=x["en"],
             detalle="%d línea%s corregida%s después de ver lo esperado (%s), por %s. Motivo: %s."
                     % (len(x["lineas"]), "" if len(x["lineas"]) == 1 else "s", "" if len(x["lineas"]) == 1 else "s", ", ".join(sorted(set(x["lineas"])))[:120],
                        ", ".join(nombres.get(p, p) for p in sorted(x["por"]) if p) or "?", "; ".join(sorted(x["motivos"])) or "sin motivo"))
    return c


# ── R18: la misma persona conto y reconto ────────────────────────────────────
def r18(cur, eid, ahora, desde, modo_prueba=False):
    c = _cuenta()
    nombres = _nombres(cur)
    for rec, master, alm, quien, en, desc in cur.execute("""
            SELECT e.rec_id, e.master_id, e.almacen, e.contado_por, r.contado_en, e.descripcion
            FROM mod.fct_rec_conteo_linea e
            JOIN mod.fct_rec_conteo_linea r ON r.rec_id = e.rec_id AND r.master_id = e.master_id AND r.conteo_tipo = 'recuento'
                                           AND r.borrado_en_origen_ts IS NULL AND r.es_prueba = 0
            WHERE e.conteo_tipo = 'existencia' AND e.borrado_en_origen_ts IS NULL AND e.es_prueba = 0 AND e.contado_por IS NOT NULL
              AND e.contado_por = r.contado_por
            """).fetchall():
        quien_n = nombres.get(str(quien), quien)
        if modo_prueba:
            _reg(cur, eid, c, "R18", "A", "MISMA PERSONA · MODO PRUEBA", rec=rec, articulo=master, almacen=alm, cuando=en, modo_prueba=True,
                 variante="prueba", detalle="%s contó y recontó %s (%s) en %s. Modo prueba: recuento_misma_persona está en true en el servicio."
                                            % (quien_n, master, R._txt(desc)[:60], rec))
        else:
            _reg(cur, eid, c, "R18", "B", "MISMA PERSONA", rec=rec, articulo=master, almacen=alm, cuando=en,
                 detalle="%s contó y recontó %s (%s) en %s: el recuento tiene que hacerlo otra persona." % (quien_n, master, R._txt(desc)[:60], rec))
    return c


def terminar_modo_prueba(cur, eid):
    """Al pasar recuento_misma_persona a false: lo de «modo prueba» queda en «Modo prueba cerrado», con su evento. Devuelve cuantos."""
    ahora = dt.datetime.now().replace(microsecond=0)
    filas = cur.execute("SELECT hallazgo_id FROM aud.hallazgo WHERE regla_id = 'R18' AND estado = 'Modo prueba'").fetchall()
    for (hid,) in filas:
        cur.execute("UPDATE aud.hallazgo SET estado = 'Modo prueba cerrado', verificado_en = ? WHERE hallazgo_id = ?", eid, hid)
        cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                       VALUES (?, ?, 'motor', 'cierra', 'Modo prueba', 'Modo prueba cerrado',
                               'terminó el modo prueba: recuento_misma_persona pasó a false en el servicio')""", hid, ahora)
    return len(filas)


# ── R19 a R22: lo que el servicio tiene que decidir ──────────────────────────
def r19(cur, eid, ahora, desde):
    c = _cuenta()
    nombres = _nombres(cur)
    for inv, rec, master, alm, vence_en, abierta_en, auditor in cur.execute("""
            SELECT inv_id, rec_id, master_id, almacen, vence_en, abierta_en, auditor_id FROM mod.fct_rec_investigacion
            WHERE ISNULL(estado, '') <> 'cerrada' AND vence_en < ? AND """ + VIVO, ahora).fetchall():
        _reg(cur, eid, c, "R19", "B", "INVESTIGACIÓN VENCIDA", rec=rec, entidad=inv, articulo=master, almacen=alm, cuando=vence_en,
             detalle="La investigación de %s en %s venció el %s y sigue abierta%s."
                     % (master, rec, vence_en.strftime("%d/%m %H:%M"), (" (la tiene %s)" % nombres.get(str(auditor), auditor)) if auditor else ", sin auditor"))
    return c


def _explica_r19(cur, rec, inv, master, tipo):
    f = cur.execute("SELECT estado, cerrada_en FROM mod.fct_rec_investigacion WHERE inv_id = ?", inv).fetchone()
    if f and R._txt(f[0]) == "cerrada":
        return "la investigación se cerró en el servicio%s" % ((" el " + f[1].strftime("%d/%m %H:%M")) if f[1] else "")
    return None


def r20(cur, eid, ahora, desde):
    c = _cuenta()
    horas = horas_exactas(cur)
    tope = _num(cur, "r20.horas", 24)
    for aj, rec, master, alm, estado, req, apr_en, prop_en, monto in cur.execute("""
            SELECT ajuste_id, rec_id, master_id, almacen, estado, requiere_gerencia, aprobado_en, propuesto_en, rd_monto FROM mod.fct_rec_ajuste
            WHERE referencia_sic IS NULL AND (estado = 'aprobado' OR (estado = 'propuesto' AND requiere_gerencia = 0)) AND """ + VIVO).fetchall():
        desde_ts = apr_en if estado == "aprobado" and apr_en else prop_en
        if not desde_ts or horas(desde_ts, ahora) < tope:
            continue
        _reg(cur, eid, c, "R20", "B", "AJUSTE SIN REFERENCIA", rec=rec, entidad=aj, articulo=master, almacen=alm, cuando=desde_ts,
             rd=float(monto) if monto is not None else None,
             detalle="El ajuste de %s en %s está %s desde el %s y no tiene la referencia del SIC."
                     % (master, rec, "aprobado" if estado == "aprobado" else "propuesto (sin gerencia)", desde_ts.strftime("%d/%m %H:%M")))
    return c


def _explica_ajuste(cur, rec, aj, master, tipo):
    f = cur.execute("SELECT estado, referencia_sic, aprobado_en, rechazado_en FROM mod.fct_rec_ajuste WHERE ajuste_id = ?", aj).fetchone()
    if not f:
        return None
    if f[1]:
        return "el ajuste tiene su referencia del SIC (%s)" % R._txt(f[1])
    if R._txt(f[0]) == "rechazado":
        return "el ajuste se rechazó%s" % ((" el " + f[3].strftime("%d/%m %H:%M")) if f[3] else "")
    if tipo == "AJUSTE SIN APROBAR" and R._txt(f[0]) in ("aprobado", "registrado"):
        return "el ajuste se aprobó%s" % ((" el " + f[2].strftime("%d/%m %H:%M")) if f[2] else "")
    return None


def r21(cur, eid, ahora, desde):
    c = _cuenta()
    horas = horas_exactas(cur)
    tope = _num(cur, "r21.horas", 48)
    for dif, rec, master, alm, creada, cant, rd in cur.execute("""
            SELECT dif_id, rec_id, master_id, almacen, creada_en, cantidad, rd_impacto FROM mod.fct_rec_diferencia
            WHERE estado = 'Persistente' AND """ + VIVO).fetchall():
        if not creada or horas(creada, ahora) < tope:
            continue
        _reg(cur, eid, c, "R21", "A", "DIFERENCIA SIN DECIDIR", rec=rec, entidad=dif, articulo=master, almacen=alm, cuando=creada,
             diferencia=float(cant) if cant is not None else None, rd=abs(float(rd)) if rd is not None else None,
             detalle="La diferencia de %s en %s (%s) es persistente desde el %s y nadie la ha decidido (ajuste o investigación)."
                     % (master, rec, cant, creada.strftime("%d/%m %H:%M")))
    return c


def _explica_r21(cur, rec, dif, master, tipo):
    f = cur.execute("SELECT estado, salida, decidida_en FROM mod.fct_rec_diferencia WHERE dif_id = ?", dif).fetchone()
    if f and R._txt(f[0]) != "Persistente" and (f[2] or f[1]):
        return "la diferencia se decidió: %s%s" % (R._txt(f[1]) or R._txt(f[0]), (" el " + f[2].strftime("%d/%m %H:%M")) if f[2] else "")
    return None


def r22(cur, eid, ahora, desde):
    c = _cuenta()
    horas = horas_exactas(cur)
    tope = _num(cur, "r22.horas", 48)
    for aj, rec, master, alm, prop_en, monto in cur.execute("""
            SELECT ajuste_id, rec_id, master_id, almacen, propuesto_en, rd_monto FROM mod.fct_rec_ajuste
            WHERE requiere_gerencia = 1 AND estado = 'propuesto' AND """ + VIVO).fetchall():
        if not prop_en or horas(prop_en, ahora) < tope:
            continue
        _reg(cur, eid, c, "R22", "A", "AJUSTE SIN APROBAR", rec=rec, entidad=aj, articulo=master, almacen=alm, cuando=prop_en,
             rd=float(monto) if monto is not None else None,
             detalle="El ajuste de %s en %s necesita gerencia y está propuesto desde el %s sin respuesta." % (master, rec, prop_en.strftime("%d/%m %H:%M")))
    return c


# ── R23 a R25: hechos de la llegada ──────────────────────────────────────────
def r23(cur, eid, ahora, desde):
    c = _cuenta()
    nombres = _nombres(cur)
    for rec, alm, quien, motivo, en, prov in cur.execute("""
            SELECT rec_id, almacen, confirmar_delegado_a, confirmar_delegado_motivo, confirmar_delegado_en, proveedor_nombre
            FROM mod.fct_rec_recepcion WHERE confirmar_delegado_a IS NOT NULL AND recibida_por = confirmar_delegado_a AND """ + VIVO).fetchall():
        por = {"ausentes": "todos los encargados estaban marcados ausentes", "sin_respuesta": "ningún encargado confirmó a tiempo"}.get(R._txt(motivo), R._txt(motivo))
        _reg(cur, eid, c, "R23", "A", "CONFIRMÓ QUIEN CONTÓ", rec=rec, almacen=alm, tercero=prov, cuando=en,
             detalle="%s contó la llegada de %s y también la confirmó: %s." % (nombres.get(str(quien), quien), rec, por or "sin motivo"))
    return c


def r24(cur, eid, ahora, desde):
    c = _cuenta()
    nombres = _nombres(cur)
    for rec, alm, testigo, conf_en, recibida, prov in cur.execute("""
            SELECT rec_id, almacen, entrega_testigo_id, entrega_testigo_confirmado_en, recibida_en, proveedor_nombre FROM mod.fct_rec_recepcion
            WHERE entrega_sin_firma = 1 AND """ + VIVO).fetchall():
        t = ("el testigo, %s, confirmó el %s" % (nombres.get(str(testigo), testigo), conf_en.strftime("%d/%m %H:%M")) if conf_en
             else ("el testigo, %s, todavía no confirma" % nombres.get(str(testigo), testigo)) if testigo else "sin testigo")
        _reg(cur, eid, c, "R24", "A", "CHOFER SE NEGÓ A FIRMAR", rec=rec, almacen=alm, tercero=prov, cuando=recibida,
             detalle="El chofer de %s se negó a firmar el conduce: %s." % (rec, t))
    return c


def r25(cur, eid, ahora, desde):
    c = _cuenta()
    tope = _num(cur, "patio.horas", 2)
    for turno, alm, rec, inicio, salida, prov, numero in cur.execute("""
            SELECT turno_id, almacen, rec_id, atencion_inicio, salida, proveedor_nombre, numero FROM mod.fct_rec_turno
            WHERE atencion_inicio IS NOT NULL AND estado_cola IN ('atencion', 'atendido') AND """ + VIVO).fetchall():
        fin = salida or ahora
        horas = (fin - inicio).total_seconds() / 3600.0
        if horas <= tope:
            continue
        _reg(cur, eid, c, "R25", "A", "CAMIÓN EN PATIO", rec=rec, entidad=turno, almacen=alm, tercero=prov, cuando=inicio,
             detalle=("El camión del turno %s (%s) estuvo %.1f horas entre la atención (%s) y la salida (%s)."
                      % (numero, prov or "?", horas, inicio.strftime("%d/%m %H:%M"),
                         salida.strftime("%H:%M" if salida.date() == inicio.date() else "%d/%m %H:%M"))) if salida
             else ("El camión del turno %s (%s) lleva %.1f horas desde la atención (%s) y no tiene salida."
                   % (numero, prov or "?", horas, inicio.strftime("%d/%m %H:%M"))))
    return c


# ── R26: menores acumuladas ──────────────────────────────────────────────────
def r26(cur, eid, ahora, desde):
    c = _cuenta()
    tope_rd = _num(cur, "menor_acumulada_rd", 200)
    dias = int(_num(cur, "menor_acumulada_dias", 30))
    for alm, master, total, n, ultima in cur.execute("""
            SELECT almacen, master_id, SUM(ABS(rd_impacto)), COUNT(*), MAX(creada_en) FROM mod.fct_rec_diferencia
            WHERE estado = 'Menor' AND creada_en >= ? AND """ + VIVO + """ GROUP BY almacen, master_id HAVING SUM(ABS(rd_impacto)) >= ?""",
            ahora - dt.timedelta(days=dias), tope_rd).fetchall():
        _reg(cur, eid, c, "R26", "A", "MENORES ACUMULADAS", rec=("MENOR-%s-%s" % (alm, master))[:30], articulo=master, almacen=alm, cuando=ultima,
             rd=round(float(total), 2),
             detalle="%d diferencias menores de %s en el %s suman RD$ %s en %d días: cada una no llega al umbral, juntas sí."
                     % (n, master, alm, "{:,.2f}".format(float(total)), dias))
    return c


FUNCIONES = {"R16": r16, "R17": r17, "R18": r18, "R19": r19, "R20": r20, "R21": r21, "R22": r22, "R23": r23, "R24": r24, "R25": r25, "R26": r26}
EXPLICA = {"R19": _explica_r19, "R20": _explica_ajuste, "R21": _explica_r21, "R22": _explica_ajuste}


def correr(cur, eid, reglas, inicio_ts, ahora=None, desde=None):
    """Corre R16 a R26 (las que esten en `reglas`), con su linea base, lo resuelto y lo desaparecido. Devuelve los renglones para la bitacora."""
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    desde = desde or (ahora.date() - dt.timedelta(days=int(_num(cur, "recepcion.dias_ventana", 45))))
    out = []
    for regla in REGLAS:
        if regla not in reglas:
            continue
        if regla == "R18":
            modo = modo_prueba_r18(cur)
            if modo:
                c = r18(cur, eid, ahora, desde, modo_prueba=True)
                c["modo_prueba"] = True
            else:
                c = R.con_linea_base(cur, eid, "R18", lambda: r18(cur, eid, ahora, desde))
                c["fin_modo_prueba"] = terminar_modo_prueba(cur, eid)
        else:
            c = R.con_linea_base(cur, eid, regla, lambda f=FUNCIONES[regla]: f(cur, eid, ahora, desde))
        pruebas = justificar_pruebas(cur, eid, regla, inicio_ts)
        cerrados = cerrar_resueltos(cur, eid, regla, inicio_ts, EXPLICA[regla]) if regla in EXPLICA else 0
        desap = R.marcar_desaparecidas(cur, eid, regla, inicio_ts)
        out.append("%s: %d casos · %d nuevos (%d heredados), %d que siguen, %d reabiertos · %d cerrados por el servicio · %d desaparecidos%s%s"
                   % (regla, c["filas"], c["nuevo"], c.get("heredados", 0), c["sigue"], c["reabierto"], cerrados, desap,
                      " · modo prueba" if c.get("modo_prueba") else (" · %d de modo prueba cerrados" % c["fin_modo_prueba"]) if c.get("fin_modo_prueba") else "",
                      (" · %d justificados por prueba" % pruebas) if pruebas else ""))
    return out


# ── R04: la entrada de las RECs del servicio ─────────────────────────────────
def _masters(cur, articulos):
    """{articulo: (master, factor)} del catalogo del cierre."""
    out = {}
    lista = sorted({str(a) for a in articulos if a})
    for i in range(0, len(lista), 500):
        t = lista[i:i + 500]
        for a, m, f in cur.execute("SELECT articulo_id, COALESCE(master_id, articulo_id), COALESCE(factor_a_master, 1) FROM mod.dim_articulo "
                                   "WHERE articulo_id IN (%s)" % ",".join("?" * len(t)), *t).fetchall():
            out[R._txt(a)] = (R._txt(m), float(f))
    return out


def comparar_entrada(cur, rec, entrada_lineas, tolerancia):
    """
    Lo que no cuadra entre la REC y su entrada del SIC: [texto]. entrada_lineas: [(articulo, cantidad_total, proveedor_id, orden_id)].
    Proveedor, OC y producto por producto al master. Funcion de la base (lee las lineas de la REC).
    """
    malas = []
    rec_id, prov_rec = rec["rec_id"], rec["proveedor_id"]
    provs = {p for _, _, p, _ in entrada_lineas if p is not None}
    if prov_rec and provs and str(prov_rec).strip() not in {str(p) for p in provs}:
        malas.append("la entrada es de otro proveedor (%s; la REC, %s)" % (", ".join(str(p) for p in sorted(provs)), prov_rec))
    ocs_rec = {R._txt(r[0]) for r in cur.execute("SELECT DISTINCT orden_oc FROM mod.fct_rec_linea_oc WHERE rec_id = ? AND " + VIVO, rec_id).fetchall()}
    ocs_ent = {R._txt(o) for _, _, _, o in entrada_lineas if o}
    if ocs_rec and ocs_ent and not (ocs_rec & ocs_ent):
        malas.append("la OC de la entrada (%s) no es de la REC (%s)" % (", ".join(sorted(ocs_ent)), ", ".join(sorted(ocs_rec))))
    mp = _masters(cur, [a for a, _, _, _ in entrada_lineas])
    sic = {}
    for a, cant, _, _ in entrada_lineas:
        m, f = mp.get(R._txt(a), (R._txt(a), 1.0))
        sic[m] = sic.get(m, 0.0) + float(cant or 0) * f
    recibido = {}
    for m, r in cur.execute("SELECT master_id, SUM(ISNULL(recibido, 0)) FROM mod.fct_rec_linea WHERE rec_id = ? AND vino = 1 AND " + VIVO + " GROUP BY master_id",
                            rec_id).fetchall():
        recibido[R._txt(m)] = float(r or 0)
    distintos = []
    for m in sorted(set(sic) | set(recibido)):
        a, b = recibido.get(m, 0.0), sic.get(m, 0.0)
        if abs(a - b) > tolerancia:
            distintos.append("%s: recibido %s, en el SIC %s" % (m, "{:g}".format(round(a, 4)), "{:g}".format(round(b, 4))))
    if distintos:
        malas.append("por producto: " + "; ".join(distintos[:6]) + (" y %d más" % (len(distintos) - 6) if len(distintos) > 6 else ""))
    return malas


def _entrada_del_sic(cur, base, entrada_id):
    return cur.execute("""SELECT articulo_id, cantidad_total, proveedor_id, orden_id FROM mod.fct_recepcion_erp
                          WHERE empresa = ? AND recepcion_id = ? AND ISNULL(estado, '') NOT IN ('Anulada', 'Cancelada')""",
                       base, entrada_id).fetchall()


def _entrada_por_referencia(cur, rec_id):
    """(empresa, recepcion_id) de una entrada del SIC que lleva la REC en su referencia, aunque el servicio no la haya ligado."""
    f = cur.execute("""SELECT TOP 1 empresa, recepcion_id FROM stg.erp_recepcion WHERE referencia_id LIKE ? AND ISNULL(estado, '') NOT IN ('Anulada', 'Cancelada')
                       ORDER BY recepcion_id""", "%" + rec_id + "%").fetchone()
    return (R._txt(f[0]), int(f[1])) if f else None


def r04_recepcion(cur, eid, inicio_ts, ahora=None):
    """La entrada de las RECs del servicio (R04, linea base R04E). Devuelve el renglon para la bitacora."""
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    base = _linea_base_propia(cur, eid, "R04E")
    c = _cuenta()
    horas = horas_exactas(cur)
    tol = _num(cur, "recepcion.tolerancia_unidades", 0.5)
    aviso, vencida = _num(cur, "recepcion.entrada_aviso_horas", 48), _num(cur, "recepcion.entrada_vencida_horas", 120)
    sic = ultima_lectura_sic(cur)["cierre"]
    tope = min(ahora, sic) if sic else None
    sin_juzgar = 0
    situacion = []          # mod.der_rec_entrada: una fila por REC recibida, con lo que el cierre ve de su entrada

    def anota(rec_id, alm, prov, recibida, que, entrada=None, lectura="", h=None):
        situacion.append((rec_id, alm, prov, recibida, que, entrada, lectura[:400], round(h, 2) if h is not None else None))
    for (rec_id, alm, prov_id, prov, estado, recibida, entrada, ent_id, ent_base, ent_en) in cur.execute("""
            SELECT rec_id, almacen, proveedor_id, proveedor_nombre, estado, recibida_en, entrada_erp, entrada_erp_id, entrada_erp_base, entrada_erp_en
            FROM mod.fct_rec_recepcion WHERE estado = 'Recibida' AND recibida_en IS NOT NULL AND """ + VIVO).fetchall():
        rec = {"rec_id": rec_id, "proveedor_id": prov_id}
        if not tope or recibida > tope:
            sin_juzgar += 1          # recibida despues de la ultima lectura del SIC: no se juzga todavia
            anota(rec_id, alm, prov, recibida, "SIN JUZGAR", None,
                  "se recibió a las %s, después de la última lectura del SIC (%s): no se juzga todavía"
                  % (recibida.strftime("%d/%m %H:%M"), tope.strftime("%d/%m %H:%M") if tope else "nunca"))
            continue
        ligada = R._txt(entrada) == "ligada" and ent_id
        ref = None if ligada else _entrada_por_referencia(cur, rec_id)
        if ligada or ref:
            emp, num = (R._txt(ent_base) or "DPE", int(ent_id)) if ligada else ref
            lineas = _entrada_del_sic(cur, emp, num)
            como = "ligada por el servicio" if ligada else "que el SIC tiene con la REC en su referencia (el servicio no la ligó)"
            if not lineas:
                if ligada and ent_en and ent_en > tope:
                    sin_juzgar += 1
                    anota(rec_id, alm, prov, recibida, "SIN JUZGAR", "%s %s" % (emp, num),
                          "el servicio la ligó a las %s, después de la última lectura del SIC: no se juzga todavía" % ent_en.strftime("%d/%m %H:%M"))
                    continue
                malas = ["la entrada %s %s %s no existe en el SIC (o está anulada)" % (emp, num, como)]
            else:
                malas = comparar_entrada(cur, rec, lineas, tol)
            if malas:
                _reg(cur, eid, c, "R04", "B", "ENTRADA DISTINTA DE LO RECIBIDO", rec=rec_id, almacen=alm, tercero=prov, cuando=recibida, heredado=base,
                     detalle="%s, entrada %s %s %s: %s." % (rec_id, emp, num, como, "; ".join(malas)))
                anota(rec_id, alm, prov, recibida, "ENTRADA DISTINTA", "%s %s" % (emp, num), "; ".join(malas))
            elif ligada:
                anota(rec_id, alm, prov, recibida, "LIGADA Y CUADRA", "%s %s" % (emp, num), "el servicio la ligó y cuadra con lo recibido")
            else:
                # Plan, seccion 2: el SIC la tiene con la REC en su referencia y el servicio no la ligo: se da por buena y se dice.
                anota(rec_id, alm, prov, recibida, "POR REFERENCIA", "%s %s" % (emp, num),
                      "el SIC tiene la entrada %s %s con la REC en su referencia; el servicio no la ligó: se da por buena" % (emp, num))
            continue
        h = horas(recibida, tope)
        if h >= vencida:
            sev, tipo = "B", "ENTRADA PENDIENTE, VENCIDA"
        elif h >= aviso:
            sev, tipo = "A", "ENTRADA PENDIENTE"
        else:
            anota(rec_id, alm, prov, recibida, "PENDIENTE, EN PLAZO", None, "sin entrada en el SIC: %.1f horas hábiles de %g" % (h, aviso), h)
            continue
        anota(rec_id, alm, prov, recibida, tipo, None, "sin entrada en el SIC: %.1f horas hábiles" % h, h)
        _reg(cur, eid, c, "R04", sev, tipo, rec=rec_id, almacen=alm, tercero=prov, cuando=recibida, heredado=base,
             detalle="%s (%s) se recibió el %s y el SIC no tiene su entrada después de %.0f horas hábiles (leído a las %s)."
                     % (rec_id, prov or "?", recibida.strftime("%d/%m %H:%M"), h, tope.strftime("%d/%m %H:%M")))
    if base:
        cur.execute("UPDATE aud.linea_base SET heredados = ? WHERE regla_id = 'R04E' AND heredados = 0", c["nuevo"])
    cur.execute("DELETE FROM mod.der_rec_entrada")
    for f in situacion:
        cur.execute("""INSERT INTO mod.der_rec_entrada (rec_id, almacen, proveedor_nombre, recibida_en, situacion, entrada, lectura, horas_habiles,
                       ejecucion_id, calculado_ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", *f, eid, ahora)

    def explica(cur_, rec_id, _e, _a, _t):
        f = cur_.execute("SELECT entrada_erp, entrada_erp_id, entrada_erp_base FROM mod.fct_rec_recepcion WHERE rec_id = ?", rec_id).fetchone()
        if f and R._txt(f[0]) == "ligada":
            return "el servicio ligó la entrada %s %s y cuadra con lo recibido" % (R._txt(f[2]) or "DPE", f[1])
        if _entrada_por_referencia(cur_, rec_id):
            return "el SIC tiene la entrada con la REC en su referencia y cuadra"
        return None
    pruebas = justificar_pruebas(cur, eid, "R04", inicio_ts, TIPOS_R04)
    cerrados = cerrar_resueltos(cur, eid, "R04", inicio_ts, explica, TIPOS_R04)
    # Lo que R04 tenia abierto de las tareas del WMS que son RECs del servicio: desde F2 lo juzga lo de arriba.
    viejos = 0
    for (hid, antes) in cur.execute("""SELECT h.hallazgo_id, h.estado FROM aud.hallazgo h JOIN mod.fct_rec_recepcion r ON r.rec_id = h.conteo_wms
                                       WHERE h.regla_id = 'R04' AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')
                                       AND ISNULL(h.tipo, '') NOT IN ('REGISTRADA ANTES DE LLEGAR', 'ENTRADA DISTINTA DE LO RECIBIDO', 'ENTRADA PENDIENTE',
                                                                      'ENTRADA PENDIENTE, VENCIDA')""").fetchall():
        cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada', cerrado_por = 'motor', resolucion = ?, verificado_en = ? WHERE hallazgo_id = ?",
                    "la tarea es una REC del servicio: su entrada la juzga el ligado del servicio (etapa 6)", eid, hid)
        cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                       VALUES (?, ?, 'motor', 'cierra', ?, 'Cerrada', 'la tarea es una REC del servicio: su entrada la juzga el ligado del servicio (etapa 6)')""",
                    hid, ahora, antes)
        viejos += 1
    return ("R04 (RECs del servicio): %d casos · %d nuevos%s, %d que siguen, %d reabiertos · %d cerrados por el servicio · %d sin juzgar (después de la lectura del SIC)%s%s"
            % (c["filas"], c["nuevo"], " (heredados: línea base)" if base else "", c["sigue"], c["reabierto"], cerrados, sin_juzgar,
               (" · %d de las tareas del WMS pasan a esta regla" % viejos) if viejos else "",
               (" · %d justificados por prueba" % pruebas) if pruebas else ""))


# ── R08: negativo al contar ──────────────────────────────────────────────────
def r08_recepcion(cur, eid, inicio_ts):
    base = _linea_base_propia(cur, eid, "R08N")
    c = _cuenta()
    for conteo, rec, master, alm, foto, foto_en, desc in cur.execute("""
            SELECT conteo_id, rec_id, master_id, almacen, stock_foto, foto_en, descripcion FROM mod.fct_rec_conteo_linea
            WHERE stock_foto < -0.0001 AND """ + VIVO).fetchall():
        _reg(cur, eid, c, "R08", "A", "NEGATIVO AL CONTAR", rec=conteo, articulo=master, almacen=alm, cuando=foto_en, heredado=base,
             diferencia=float(foto), variante="conteo",
             detalle="Al empezar el conteo %s%s, el SIC tenía %s de %s (%s): negativo." % (conteo, (" de " + rec) if rec and rec != conteo else "",
                                                                                     "{:g}".format(round(float(foto), 4)), master, R._txt(desc)[:50]))
    if base:
        cur.execute("UPDATE aud.linea_base SET heredados = ? WHERE regla_id = 'R08N' AND heredados = 0", c["nuevo"])
    justificar_pruebas(cur, eid, "R08", inicio_ts, ("NEGATIVO AL CONTAR",))
    return "R08 (negativo al contar): %d casos · %d nuevos%s, %d que siguen" % (c["filas"], c["nuevo"], " (heredados: línea base)" if base else "", c["sigue"])


# ── R12: la referencia que no existe ─────────────────────────────────────────
EDIFICIO = {101: (101, 102), 102: (101, 102)}


def juzgar_referencia(ajuste, movimientos, margen_pct):
    """
    Por que la referencia no sirve, o None si cuadra. ajuste: {cantidad, master, almacen}. movimientos: [(almacen, master, cantidad_al_master)]
    del documento en el SIC, clases 8, 9, 17 y 18. Funcion pura.
    """
    if not movimientos:
        return "no hay en el SIC un ajuste (clases 8, 9, 17 o 18) con ese número"
    edificio = EDIFICIO.get(ajuste["almacen"], (ajuste["almacen"],))
    en_edificio = [m for m in movimientos if m[0] in edificio]
    if not en_edificio:
        return "el ajuste del SIC es de otro almacén (%s)" % ", ".join(sorted({str(m[0]) for m in movimientos}))
    del_master = [m for m in en_edificio if m[1] == ajuste["master"]]
    if not del_master:
        return "el ajuste del SIC es de otro producto (%s)" % ", ".join(sorted({m[1] for m in en_edificio}))[:80]
    total = sum(m[2] for m in del_master)
    esperado = float(ajuste["cantidad"] or 0)
    margen = max(0.5, abs(esperado) * margen_pct / 100.0)
    if abs(abs(total) - abs(esperado)) > margen:
        return "el ajuste del SIC es de otra cantidad (%s; la diferencia del servicio, %s)" % ("{:g}".format(round(total, 4)), "{:g}".format(esperado))
    return None


def r12_recepcion(cur, eid, inicio_ts):
    base = _linea_base_propia(cur, eid, "R12R")
    c = _cuenta()
    margen = _num(cur, "r12.referencia_margen_pct", 2)
    sic = ultima_lectura_sic(cur)["cierre"]
    sin_juzgar = 0
    for aj, rec, master, alm, cant, ref, ref_en in cur.execute("""
            SELECT ajuste_id, rec_id, master_id, almacen, cantidad, referencia_sic, referencia_en FROM mod.fct_rec_ajuste
            WHERE referencia_sic IS NOT NULL AND """ + VIVO).fetchall():
        if not sic or (ref_en and ref_en > sic):
            sin_juzgar += 1
            continue
        motivo = _motivo_referencia(cur, R._txt(ref), {"cantidad": cant, "master": R._txt(master), "almacen": _alm(alm)}, margen)
        if motivo:
            _reg(cur, eid, c, "R12", "B", "REFERENCIA QUE NO EXISTE", rec=rec, entidad=aj, articulo=master, almacen=alm, cuando=ref_en, heredado=base,
                 diferencia=float(cant) if cant is not None else None,
                 detalle="El ajuste de %s en %s se dio por registrado con la referencia %s, pero %s." % (master, rec, R._txt(ref), motivo))
    if base:
        cur.execute("UPDATE aud.linea_base SET heredados = ? WHERE regla_id = 'R12R' AND heredados = 0", c["nuevo"])

    def explica(cur_, rec, aj, master, tipo):
        f = cur_.execute("SELECT referencia_sic, cantidad, master_id, almacen FROM mod.fct_rec_ajuste WHERE ajuste_id = ?", aj).fetchone()
        if f and f[0] and not _motivo_referencia(cur_, R._txt(f[0]), {"cantidad": f[1], "master": R._txt(f[2]), "almacen": _alm(f[3])}, margen):
            return "la referencia %s ya cuadra con un ajuste del SIC" % R._txt(f[0])
        return None
    justificar_pruebas(cur, eid, "R12", inicio_ts, ("REFERENCIA QUE NO EXISTE",))
    cerrados = cerrar_resueltos(cur, eid, "R12", inicio_ts, explica, ("REFERENCIA QUE NO EXISTE",))
    return ("R12 (referencias del servicio): %d casos · %d nuevos%s, %d que siguen · %d cerrados por el servicio · %d sin juzgar (después de la lectura del SIC)"
            % (c["filas"], c["nuevo"], " (heredados: línea base)" if base else "", c["sigue"], cerrados, sin_juzgar))


def _motivo_referencia(cur, ref, ajuste, margen):
    num = re.sub(r"\D", "", ref or "")
    if not num:
        return "«%s» no es un número de documento del SIC" % ref
    movs = []
    for alm, art, cant, master, factor in cur.execute("""
            SELECT f.almacen_id, f.articulo_id, f.cantidad_firmada, COALESCE(a.master_id, f.articulo_id), COALESCE(a.factor_a_master, 1)
            FROM mod.fct_movimiento f LEFT JOIN mod.dim_articulo a ON a.articulo_id = f.articulo_id
            WHERE f.documento = ? AND f.clase_id IN (8, 9, 17, 18) AND f.borrado_en_origen_ts IS NULL""", int(num[-18:])).fetchall():
        movs.append((alm, R._txt(master), float(cant or 0) * float(factor or 1)))
    return juzgar_referencia(ajuste, movs, margen)
