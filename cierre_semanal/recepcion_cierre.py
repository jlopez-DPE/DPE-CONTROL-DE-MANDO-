# -*- coding: utf-8 -*-
"""
recepcion_cierre.py - Lo que el cierre dice de la recepcion en un periodo (etapa 6, F4; plan, seccion 4). Solo lee.

De aqui salen el cierre diario del bot de auditoria (la seccion de control del Admin y la de recepcion de gerencia), los
mensajes de la semana y del mes y la pagina «Recepcion» de los tres PDF gerenciales. Un mismo calculo para el mensaje y para
el PDF: no pueden decir cosas distintas.

    datos(cur, desde, hasta, ahora, previo)   lo de gerencia, en tres partes:
        cerro        como cerro el periodo: recepciones, entregas por proveedor (incompletas con su valor, con sobrante,
                     averias y devoluciones), diferencias confirmadas y tiempo de camion en patio (mediana y maximo)
        decisiones   lo que espera a gerencia HOY: ajustes por aprobar, proveedores con entregas incompletas repetidas
                     (gerencia.incompletas_repetidas en gerencia.incompletas_dias) e investigaciones vencidas
        viene        los camiones esperados el proximo dia habil (aud.agenda) y las OC atrasadas por proveedor
                     (cargar_oc.pendientes_vigiladas: la regla de la decision 7)
        previo       `cerro` del periodo anterior, para la tendencia de la semana y del mes
    control(cur, desde, hasta)                lo del Admin: las banderas que nacieron en el periodo, por tipo, y aparte las
                                              de «modo prueba»; mas lo que no es hallazgo (las «Baja» del plan):
                                              conteos previos descartados y avisos sin respuesta o fallidos
    semana_control(cur, desde, hasta, ahora)  la semana del Admin: cuadre a la primera, recuentos por cada 100 lineas,
                                              diferencias por motivo, tiempos de respuesta y entradas tardias

Nada de lo marcado como prueba cuenta (es_prueba, 022): el mismo filtro que las reglas (reglas_recepcion.VIVO).
"""
import collections
import datetime as dt
import statistics

import cargar_oc as CO
import reglas as R
import reglas_recepcion as RR

VIVO = RR.VIVO
ABIERTOS = RR.ABIERTOS
TIPOS_R04 = ("ENTRADA DISTINTA DE LO RECIBIDO", "ENTRADA PENDIENTE", "ENTRADA PENDIENTE, VENCIDA")
TIPOS_R08 = ("NEGATIVO AL CONTAR",)
TIPOS_R12 = ("REFERENCIA QUE NO EXISTE",)
DE_RECEPCION = ("(h.regla_id IN (%s) OR (h.regla_id = 'R04' AND h.tipo IN (%s)) OR (h.regla_id = 'R08' AND h.tipo IN (%s))"
                " OR (h.regla_id = 'R12' AND h.tipo IN (%s)))"
                % (",".join("'%s'" % r for r in RR.REGLAS), ",".join("'%s'" % t for t in TIPOS_R04),
                   ",".join("'%s'" % t for t in TIPOS_R08), ",".join("'%s'" % t for t in TIPOS_R12)))
MOTIVO_PRUEBA = "marcado como prueba"      # la resolucion de reglas_recepcion.justificar_pruebas


# ── Fechas ──────────────────────────────────────────────────────────────────
def _ini(d):
    return dt.datetime.combine(d, dt.time())


def _fin(d):
    return dt.datetime.combine(d + dt.timedelta(days=1), dt.time())


def es_habil_fn(cur):
    habil = {r[0]: bool(r[1]) for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo").fetchall()}
    return lambda d: habil.get(d, d.weekday() < 5)


def siguiente_habil(es_habil, d):
    d += dt.timedelta(days=1)
    while not es_habil(d):
        d += dt.timedelta(days=1)
    return d


def semana_anterior(hoy):
    """(lunes, domingo) de la semana anterior a la de `hoy`."""
    lunes = hoy - dt.timedelta(days=hoy.weekday() + 7)
    return lunes, lunes + dt.timedelta(days=6)


def mes_anterior(hoy):
    """(primer dia, ultimo dia) del mes anterior al de `hoy`."""
    fin = hoy.replace(day=1) - dt.timedelta(days=1)
    return fin.replace(day=1), fin


def periodo_previo(desde, hasta):
    """El periodo de antes, del mismo largo: la semana anterior, el mes anterior o el dia de antes."""
    if desde.day == 1 and (hasta + dt.timedelta(days=1)).day == 1:
        return mes_anterior(desde)
    dias = (hasta - desde).days + 1
    return desde - dt.timedelta(days=dias), desde - dt.timedelta(days=1)


def _num(cur, clave, defecto):
    try:
        return float(R.parametro(cur, clave, defecto))
    except (TypeError, ValueError):
        return float(defecto)


def _f(x):
    return float(x) if x is not None else 0.0


def _nombres_articulo(cur, masters):
    masters = sorted({R._txt(m) for m in masters if m})
    if not masters:
        return {}
    filas = cur.execute("SELECT articulo_id, nombre FROM mod.dim_articulo WHERE es_vigente = 1 AND articulo_id IN (%s)" % ",".join("?" * len(masters)),
                        *masters).fetchall()
    return {R._txt(a): R._txt(n) for a, n in filas if n}


# ── Como cerro el periodo ───────────────────────────────────────────────────
def cerro(cur, desde, hasta):
    """
    Lo que entro por el servicio entre `desde` y `hasta` (las dos fechas cuentan), por la fecha en que se recibio. Devuelve
    {recepciones, por_almacen, proveedores, incompletas, rd_falta, con_sobrante, rd_averia, devueltas, diferencias, patio}.
    """
    ini, fin = _ini(desde), _fin(hasta)
    por_alm, prov = collections.OrderedDict(), {}
    recs = cur.execute("""SELECT rec_id, almacen, proveedor_nombre, ISNULL(entrega_faltantes, 0), ISNULL(entrega_sobrantes, 0), entrega_tipo
                          FROM mod.fct_rec_recepcion WHERE recibida_en >= ? AND recibida_en < ? AND """ + VIVO + " ORDER BY almacen, rec_id",
                       ini, fin).fetchall()
    lineas = {R._txt(r[0]): r[1:] for r in cur.execute("""
        SELECT l.rec_id, SUM(ISNULL(l.rd_falta, 0)), SUM(CASE WHEN ISNULL(l.falta, 0) > 0 THEN 1 ELSE 0 END),
               SUM(ISNULL(l.rd_averiado, 0)), SUM(CASE WHEN ISNULL(l.averiado, 0) > 0 THEN 1 ELSE 0 END),
               SUM(CASE WHEN ISNULL(l.devuelto, 0) > 0 THEN 1 ELSE 0 END)
        FROM mod.fct_rec_linea l JOIN mod.fct_rec_recepcion r ON r.rec_id = l.rec_id
        WHERE r.recibida_en >= ? AND r.recibida_en < ? AND r.borrado_en_origen_ts IS NULL AND r.es_prueba = 0 AND l.borrado_en_origen_ts IS NULL
        GROUP BY l.rec_id""", ini, fin).fetchall()}
    for rec, alm, nombre, faltantes, sobrantes, tipo in recs:
        alm, nombre = R._txt(alm) or "?", R._txt(nombre) or "(sin proveedor)"
        por_alm[alm] = por_alm.get(alm, 0) + 1
        rd_falta, n_falta, rd_averia, n_averia, n_dev = (lineas.get(R._txt(rec)) or (0, 0, 0, 0, 0))
        p = prov.setdefault(nombre, {"proveedor": nombre, "recepciones": 0, "incompletas": 0, "rd_falta": 0.0, "lineas_falta": 0, "con_sobrante": 0,
                                     "con_averia": 0, "rd_averia": 0.0, "devueltas": 0})
        incompleta = int(faltantes or 0) > 0 or R._txt(tipo) == "incompleta"
        p["recepciones"] += 1
        p["incompletas"] += 1 if incompleta else 0
        p["rd_falta"] += _f(rd_falta) if incompleta else 0.0
        p["lineas_falta"] += int(n_falta or 0) if incompleta else 0
        p["con_sobrante"] += 1 if (int(sobrantes or 0) > 0 or R._txt(tipo) == "sobrante") else 0
        p["con_averia"] += 1 if int(n_averia or 0) > 0 else 0
        p["rd_averia"] += _f(rd_averia)
        p["devueltas"] += int(n_dev or 0)
    proveedores = sorted(prov.values(), key=lambda p: (-p["rd_falta"], -p["incompletas"], -p["recepciones"], p["proveedor"]))
    f = cur.execute("""SELECT SUM(CASE WHEN estado = 'Menor' THEN 0 ELSE 1 END), SUM(CASE WHEN estado = 'Menor' THEN 0 ELSE ABS(ISNULL(rd_impacto, 0)) END),
                              SUM(CASE WHEN estado = 'Menor' THEN 1 ELSE 0 END)
                       FROM mod.fct_rec_diferencia WHERE creada_en >= ? AND creada_en < ? AND """ + VIVO, ini, fin).fetchone()
    minutos, sin_salida = [], 0
    for inicio, salida in cur.execute("""SELECT atencion_inicio, salida FROM mod.fct_rec_turno
                                         WHERE atencion_inicio >= ? AND atencion_inicio < ? AND estado_cola IN ('atencion', 'atendido') AND """ + VIVO,
                                      ini, fin).fetchall():
        if salida and salida >= inicio:
            minutos.append((salida - inicio).total_seconds() / 60.0)
        else:
            sin_salida += 1
    return {"desde": desde, "hasta": hasta, "recepciones": len(recs), "por_almacen": list(por_alm.items()), "proveedores": proveedores,
            "incompletas": sum(p["incompletas"] for p in proveedores), "rd_falta": sum(p["rd_falta"] for p in proveedores),
            "con_sobrante": sum(p["con_sobrante"] for p in proveedores), "con_averia": sum(p["con_averia"] for p in proveedores),
            "rd_averia": sum(p["rd_averia"] for p in proveedores), "devueltas": sum(p["devueltas"] for p in proveedores),
            "diferencias": {"n": int(f[0] or 0), "rd": _f(f[1]), "menores": int(f[2] or 0)},
            "patio": {"n": len(minutos), "mediana_min": statistics.median(minutos) if minutos else None,
                      "max_min": max(minutos) if minutos else None, "sin_salida": sin_salida}}


# ── Lo que espera a gerencia ────────────────────────────────────────────────
def decisiones(cur, ahora, hasta=None):
    """Lo abierto a `ahora`: {ajustes: [...], rd_ajustes, repetidas: [...], investigaciones: [...]}. `hasta`: el ultimo dia de la ventana de las repetidas."""
    hasta = hasta or ahora.date()
    filas = cur.execute("""SELECT a.ajuste_id, a.rec_id, a.master_id, a.almacen, a.cantidad, a.rd_monto, a.propuesto_en, u.nombre, r.proveedor_nombre
                           FROM mod.fct_rec_ajuste a
                           LEFT JOIN mod.dim_rec_usuario u ON u.usuario_id = a.propuesto_por
                           LEFT JOIN mod.fct_rec_recepcion r ON r.rec_id = a.rec_id
                           WHERE a.requiere_gerencia = 1 AND a.estado = 'propuesto' AND a.borrado_en_origen_ts IS NULL AND a.es_prueba = 0""").fetchall()
    nombres = _nombres_articulo(cur, [f[2] for f in filas])
    ajustes = sorted(({"ajuste_id": R._txt(f[0]), "rec": R._txt(f[1]), "master": R._txt(f[2]), "producto": nombres.get(R._txt(f[2])) or R._txt(f[2]),
                       "almacen": R._txt(f[3]), "cantidad": _f(f[4]), "monto": abs(_f(f[5])), "propuesto_en": f[6], "propuso": R._txt(f[7]),
                       "proveedor": R._txt(f[8]), "dias": (ahora.date() - f[6].date()).days if f[6] else None} for f in filas),
                     key=lambda a: (-a["monto"], a["ajuste_id"]))
    minimo = int(_num(cur, "gerencia.incompletas_repetidas", 3))
    dias = int(_num(cur, "gerencia.incompletas_dias", 30))
    ini, fin = _ini(hasta - dt.timedelta(days=dias - 1)), _fin(hasta)
    repetidas = []
    for nombre, n, ultima in cur.execute("""SELECT proveedor_nombre, COUNT(*), MAX(recibida_en) FROM mod.fct_rec_recepcion
                                            WHERE (ISNULL(entrega_faltantes, 0) > 0 OR entrega_tipo = 'incompleta') AND recibida_en >= ? AND recibida_en < ?
                                              AND """ + VIVO + " GROUP BY proveedor_nombre HAVING COUNT(*) >= ?", ini, fin, minimo).fetchall():
        rd = cur.execute("""SELECT SUM(ISNULL(l.rd_falta, 0)) FROM mod.fct_rec_linea l JOIN mod.fct_rec_recepcion r ON r.rec_id = l.rec_id
                            WHERE r.proveedor_nombre = ? AND (ISNULL(r.entrega_faltantes, 0) > 0 OR r.entrega_tipo = 'incompleta')
                              AND r.recibida_en >= ? AND r.recibida_en < ? AND r.borrado_en_origen_ts IS NULL AND r.es_prueba = 0
                              AND l.borrado_en_origen_ts IS NULL""", nombre, ini, fin).fetchone()[0]
        repetidas.append({"proveedor": R._txt(nombre) or "(sin proveedor)", "n": int(n), "dias": dias, "rd_falta": _f(rd), "ultima": ultima})
    repetidas.sort(key=lambda x: (-x["n"], -x["rd_falta"], x["proveedor"]))
    filas = cur.execute("""SELECT inv_id, rec_id, master_id, almacen, vence_en FROM mod.fct_rec_investigacion
                           WHERE ISNULL(estado, '') <> 'cerrada' AND vence_en < ? AND """ + VIVO + " ORDER BY vence_en", ahora).fetchall()
    nombres = _nombres_articulo(cur, [f[2] for f in filas])
    invs = [{"inv_id": R._txt(f[0]), "rec": R._txt(f[1]), "producto": nombres.get(R._txt(f[2])) or R._txt(f[2]), "almacen": R._txt(f[3]),
             "vence": f[4], "dias": (ahora.date() - f[4].date()).days} for f in filas]
    return {"ajustes": ajustes, "rd_ajustes": sum(a["monto"] for a in ajustes), "repetidas": repetidas, "repetidas_minimo": minimo,
            "repetidas_dias": dias, "investigaciones": invs}


# ── Lo que viene ────────────────────────────────────────────────────────────
def viene(cur, hasta, hoy, es_habil=None):
    """Los camiones esperados el dia habil que sigue a `hasta` y las OC atrasadas por proveedor, a `hoy`."""
    es_habil = es_habil or es_habil_fn(cur)
    manana = siguiente_habil(es_habil, hasta)
    agenda = [{"almacen": R._txt(f[0]), "proveedor": R._txt(f[1]), "hora": R._txt(f[2]), "franja": R._txt(f[3]), "origen": R._txt(f[4]), "orden": R._txt(f[5])}
              for f in cur.execute("""SELECT almacen, proveedor, hora, franja, origen, orden FROM mod.fct_rec_agenda
                                      WHERE fecha = ? AND borrado_en_origen_ts IS NULL ORDER BY almacen, hora, proveedor""", manana).fetchall()]
    por_alm = collections.OrderedDict()
    for a in agenda:
        por_alm[a["almacen"]] = por_alm.get(a["almacen"], 0) + 1
    v = CO.pendientes_vigiladas(cur, hoy)
    prov = {}
    for oc in v["atrasada"]:
        nombre = R._txt(oc["proveedor_nombre"]) or "(sin proveedor)"
        p = prov.setdefault(nombre, {"proveedor": nombre, "n": 0, "mas_vieja_dias": 0, "plazo_dias": oc["plazo_dias"], "con_historial": oc["con_historial"],
                                     "ordenes": []})
        p["n"] += 1
        p["mas_vieja_dias"] = max(p["mas_vieja_dias"], int(oc["edad_dias"]))
        p["ordenes"].append(R._txt(oc["orden_id"]))
    oc_prov = sorted(prov.values(), key=lambda p: (-p["n"], -p["mas_vieja_dias"], p["proveedor"]))
    return {"manana": manana, "agenda": agenda, "agenda_por_almacen": list(por_alm.items()), "oc_atrasadas": len(v["atrasada"]),
            "oc_proveedores": oc_prov, "oc_saldo": len(v["saldo_pendiente"]), "oc_saldo_txt": CO.renglon_saldo(len(v["saldo_pendiente"]))}


def datos(cur, desde, hasta, ahora, previo=None, es_habil=None):
    """Lo de gerencia de un periodo, en sus tres partes. `previo`: (desde, hasta) del periodo con que se compara, o None."""
    return {"desde": desde, "hasta": hasta, "ahora": ahora, "cerro": cerro(cur, desde, hasta), "decisiones": decisiones(cur, ahora, min(hasta, ahora.date())),
            "viene": viene(cur, min(hasta, ahora.date()), ahora.date(), es_habil), "previo": cerro(cur, *previo) if previo else None}


def hay_algo(d):
    """¿Hubo recepciones o hay algo que decidir? (lo que viene siempre trae las OC)."""
    x = d["decisiones"]
    return bool(d["cerro"]["recepciones"] or x["ajustes"] or x["repetidas"] or x["investigaciones"])


# ── Lo que no es hallazgo: las «Baja» del plan ──────────────────────────────
def bajas(cur, desde, hasta):
    """{descartados: {n, motivos}, avisos: {sin_respuesta, fallidos, tipos}} del periodo."""
    ini, fin = _ini(desde), _fin(hasta)
    motivos = collections.Counter()
    for (motivo,) in cur.execute("""SELECT descartado_motivo FROM mod.fct_rec_conteo WHERE provisional = 1 AND estado = 'Cancelado' AND descartado_motivo IS NOT NULL
                                   AND cerrado_en >= ? AND cerrado_en < ? AND """ + VIVO, ini, fin).fetchall():
        motivos[R._txt(motivo)[:60] or "sin motivo"] += 1
    sin_resp = collections.Counter()
    for tipo, n in cur.execute("""SELECT x.tipo, COUNT(*) FROM (
                                      SELECT evento_id, MAX(tipo) AS tipo FROM mod.fct_rec_aviso
                                      WHERE creado_en >= ? AND creado_en < ? AND atendido_en IS NULL AND canal = 'telegram' AND estado = 'enviado'
                                        AND clase IN ('aviso', 'recordatorio', 'escalamiento') AND """ + VIVO + """
                                      GROUP BY evento_id) x GROUP BY x.tipo""", ini, fin).fetchall():
        sin_resp[R._txt(tipo) or "?"] += int(n)
    fallidos = cur.execute("""SELECT COUNT(*) FROM mod.fct_rec_aviso WHERE estado = 'fallido' AND ISNULL(enviado_en, creado_en) >= ?
                              AND ISNULL(enviado_en, creado_en) < ? AND """ + VIVO, ini, fin).fetchone()[0]
    return {"descartados": {"n": sum(motivos.values()), "motivos": motivos.most_common()},
            "avisos": {"sin_respuesta": sum(sin_resp.values()), "fallidos": int(fallidos or 0), "tipos": sin_resp.most_common()}}


# ── La seccion de control (Admin / auditor) ─────────────────────────────────
def control(cur, desde, hasta, fuera=None):
    """
    Las banderas de recepcion que nacieron entre `desde` y `hasta`: {grupos: [{regla, tipo, sev, casos: [...]}], criticos,
    observaciones, modo_prueba: [...], siguen: {B, A}, bajas, transicion: [(regla, n)]}. Sin lo heredado ni lo que se justifico
    por ser de prueba; lo de «modo prueba» va aparte y no cuenta (plan, seccion 3). `siguen`: lo de recepcion que sigue abierto
    de antes de `desde`.
    `fuera` (F6, transicion.reglas_retenidas): las reglas cuyo aviso todavia manda el bot de recepcion. Sus hallazgos no van en
    la lista ni en las cuentas (saldrian por los dos bots); `transicion` dice cuantos quedaron fuera, por regla.
    """
    import transicion as T
    ini, fin = _ini(desde), _fin(hasta)
    grupos, modo, nb, na = collections.OrderedDict(), [], 0, 0
    aparte = collections.Counter()
    for hid, cod, regla, tipo, sev, estado, alm, tercero, doc, mp, resol in cur.execute("""
            SELECT h.hallazgo_id, h.codigo_citable, RTRIM(h.regla_id), h.tipo, h.severidad_actual, h.estado, h.almacen_id, h.tercero, h.documento_erp,
                   ISNULL(h.modo_prueba, 0), h.resolucion
            FROM aud.hallazgo h
            WHERE h.detectado_ts >= ? AND h.detectado_ts < ? AND h.es_heredado = 0 AND """ + DE_RECEPCION + """
            ORDER BY CASE WHEN h.severidad_actual = 'B' THEN 0 ELSE 1 END, h.regla_id, h.tipo, h.hallazgo_id""", ini, fin).fetchall():
        if R._txt(estado) == "Justificada" and MOTIVO_PRUEBA in R._txt(resol):
            continue
        if fuera and not (mp or R._txt(estado) == "Modo prueba") and T.fuera(regla, R._txt(tipo), fuera):
            aparte[regla] += 1
            continue
        caso = {"hallazgo_id": hid, "codigo": R._txt(cod), "regla": regla, "tipo": R._txt(tipo), "sev": R._txt(sev), "estado": R._txt(estado),
                "almacen": alm, "tercero": R._txt(tercero), "rec": R._txt(doc), "abierto": R._txt(estado) in ABIERTOS}
        if mp or R._txt(estado) == "Modo prueba":
            modo.append(caso)
            continue
        g = grupos.setdefault((regla, caso["tipo"]), {"regla": regla, "tipo": caso["tipo"], "sev": caso["sev"], "casos": []})
        g["casos"].append(caso)
        nb += 1 if caso["sev"] == "B" else 0
        na += 1 if caso["sev"] != "B" else 0
    siguen = {"B": 0, "A": 0}
    for regla, tipo, sev, n in cur.execute("""SELECT RTRIM(h.regla_id), h.tipo, h.severidad_actual, COUNT(*) FROM aud.hallazgo h
                                 WHERE h.detectado_ts < ? AND h.es_heredado = 0 AND ISNULL(h.modo_prueba, 0) = 0
                                   AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion') AND """ + DE_RECEPCION + """
                                 GROUP BY RTRIM(h.regla_id), h.tipo, h.severidad_actual""", ini).fetchall():
        if fuera and T.fuera(regla, R._txt(tipo), fuera):
            continue
        siguen["B" if R._txt(sev) == "B" else "A"] += int(n)
    return {"desde": desde, "hasta": hasta, "grupos": list(grupos.values()), "criticos": nb, "observaciones": na, "modo_prueba": modo,
            "siguen": siguen, "bajas": bajas(cur, desde, hasta), "transicion": sorted(aparte.items())}


# ── La semana del Admin ─────────────────────────────────────────────────────
def semana_control(cur, desde, hasta, ahora):
    """
    {lineas, cuadraron, cuadre_pct, recuentos, recuentos_100, confirmaron, motivos: [(motivo, n)], respuesta: {n, mediana_min,
    p90_min}, entradas: {recibidas, tardias}} de la semana (o del periodo que sea).
    """
    ini, fin = _ini(desde), _fin(hasta)
    # El cuadre a la primera: las lineas del conteo del estante (no del conteo previo, que la REC hereda) que cuadraron sin recuento.
    cuenta = collections.Counter()
    for tipo, estado, n in cur.execute("""
            SELECT cl.conteo_tipo, cl.estado_linea, COUNT(*) FROM mod.fct_rec_conteo_linea cl
            JOIN mod.fct_rec_conteo c ON c.conteo_id = cl.conteo_id
            WHERE cl.contado_en >= ? AND cl.contado_en < ? AND ISNULL(c.provisional, 0) = 0 AND cl.borrado_en_origen_ts IS NULL AND cl.es_prueba = 0
            GROUP BY cl.conteo_tipo, cl.estado_linea""", ini, fin).fetchall():
        cuenta[(R._txt(tipo), R._txt(estado))] += int(n)
    cuadraron, a_recontar = cuenta[("existencia", "cerrada")], cuenta[("existencia", "a_recontar")]
    lineas = cuadraron + a_recontar
    recuentos = sum(n for (tipo, estado), n in cuenta.items() if tipo == "recuento" and estado != "sin_contar")
    motivos = [(R._txt(m), int(n)) for m, n in cur.execute("""
        SELECT ISNULL(NULLIF(LTRIM(RTRIM(motivo_nombre)), ''), 'sin decidir'), COUNT(*) FROM mod.fct_rec_diferencia
        WHERE creada_en >= ? AND creada_en < ? AND estado <> 'Menor' AND """ + VIVO + """
        GROUP BY ISNULL(NULLIF(LTRIM(RTRIM(motivo_nombre)), ''), 'sin decidir') ORDER BY COUNT(*) DESC""", ini, fin).fetchall()]
    tiempos = sorted(_f(t) for (t,) in cur.execute("""
        SELECT MIN(tiempo_respuesta_min) FROM mod.fct_rec_aviso WHERE tiempo_respuesta_min IS NOT NULL AND creado_en >= ? AND creado_en < ? AND """ + VIVO + """
        GROUP BY evento_id""", ini, fin).fetchall())
    horas = RR.horas_exactas(cur)
    plazo = _num(cur, "recepcion.entrada_aviso_horas", 48)
    recibidas = tardias = 0
    for recibida, entrada, ligada_en in cur.execute("""SELECT recibida_en, entrada_erp, entrada_erp_en FROM mod.fct_rec_recepcion
                                                       WHERE recibida_en >= ? AND recibida_en < ? AND """ + VIVO, ini, fin).fetchall():
        recibidas += 1
        fin_plazo = ligada_en if (R._txt(entrada) == "ligada" and ligada_en) else ahora
        if horas(recibida, fin_plazo) > plazo:
            tardias += 1
    return {"desde": desde, "hasta": hasta, "lineas": lineas, "cuadraron": cuadraron, "cuadre_pct": (cuadraron * 100.0 / lineas) if lineas else None,
            "recuentos": recuentos, "recuentos_100": (recuentos * 100.0 / lineas) if lineas else None,
            "confirmaron": cuenta[("recuento", "persistente")], "motivos": motivos,
            "respuesta": {"n": len(tiempos), "mediana_min": statistics.median(tiempos) if tiempos else None,
                          "p90_min": tiempos[min(len(tiempos) - 1, int(round(0.9 * (len(tiempos) - 1))))] if tiempos else None},
            "entradas": {"recibidas": recibidas, "tardias": tardias, "plazo_horas": plazo}}
