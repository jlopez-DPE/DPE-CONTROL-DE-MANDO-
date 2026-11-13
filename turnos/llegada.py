# -*- coding: utf-8 -*-
"""
llegada.py - Las reglas de la llegada, sin base ni red (corte 2, F5; plan 3.1, 4.2, 6, 7).

    habilitada(conteos)                      la llegada se cuenta cuando el último conteo de la cadena terminó (Finalizado,
                                             Cerrado con ajuste, En investigación o Cerrado): nada más frena la recepción
    capturar(formulario, lineas)             recibido y averiado por master, a ciegas (sin esperado ni factura)
    validar_confirmacion(...)                todo contado; una avería lleva foto; incompleta o sobrante llevan conduce
    evaluar_entrega(lineas)                  completa, incompleta (recibido < esperado) o con sobrante (recibido > esperado); el servicio
                                             clasifica y no discute (21/10)
    decisiones_sobrante / aplicar_sobrantes  lo que llegó de más lo decide el almacén en la puerta: bonificación (entra) o devuelto
    repartir_recibido(recibido, ocs)         lo recibido por OC, de la más vieja a la más nueva
    los textos de los avisos y los datos de las copias rec.llegada, rec.entrega y rec.no_esperado

El proceso (quién, cuándo, la base, los avisos) está en recibo.py.
"""
import html
import re

TIPOS = ("completa", "incompleta", "sobrante")
CONTEO_TERMINADO = ("Finalizado", "Con diferencia", "Recontado", "Cerrado con ajuste", "En investigación", "Cerrado")   # 29/10: «Con diferencia» ya es terminado
ESTADOS_REC_LLEGADA = ("Existencia cerrada", "Existencia con diferencia", "Llegada en curso", "Llegada contada")   # etapa 5: dos pasos
DECISIONES_SOBRANTE = ("aceptar", "devolver")        # Compras, solo para lo recibido antes del 21/10 (retenido)
SOBRANTE_TIPOS = ("bonificacion", "devuelto")          # 21/10: lo decide el almacén en la puerta
TOL = 0.0001


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _r4(v):
    return round(float(v) + 0.0, 4)


def _g(v):
    return "{:g}".format(float(v or 0))


# ── el bloqueo ───────────────────────────────────────────────────────────────
def habilitada(conteos):
    """
    (ok, motivo, conteo). Con el conteo de existencia (el primero de la cadena) terminado se puede contar la llegada.
    29/10: el recuento no frena la recepción: se hace después de recibir o al día siguiente, con su propia trazabilidad.
    """
    if not conteos:
        return True, "", None
    primero = min(conteos, key=lambda c: int(c.get("numero") or 0))
    if primero.get("estado") in CONTEO_TERMINADO:
        return True, "", None
    return False, "Falta terminar el conteo del estante (%s)." % str(primero.get("estado") or "").lower(), primero


# ── 05/11: reabrir después de ver lo esperado deja constancia ───────────────
MOTIVOS_REAPERTURA = [("error_teclear", "Error al teclear"), ("no_contado", "Producto que no se contó"),
                      ("aparecio_mas", "Apareció más mercancía en el camión"), ("otro", "Otro")]
TEXTO_REAPERTURA = dict(MOTIVOS_REAPERTURA)


def validar_reapertura(motivo, nota):
    """(motivo, nota, errores): el motivo es obligatorio y de la lista; «otro» pide una nota."""
    m = str(motivo or "").strip()
    n = re.sub(r"\s+", " ", str(nota or "")).strip()[:200]
    if m not in TEXTO_REAPERTURA:
        return m, n, ["Elija por qué se reabre el conteo."]
    if m == "otro" and len(n) < 5:
        return m, n, ["Con «Otro», escriba en la nota qué pasó."]
    return m, n, []


def cambios_de_conteo(lineas, capturas):
    """Las capturas que cambian lo ya contado (recibido o averiado) de cada línea: {master: (antes, después)}."""
    por_m = {str(l["master_id"]): l for l in lineas or []}
    salida = {}
    for m, cap in (capturas or {}).items():
        l = por_m.get(str(m))
        if not l or l.get("recibido") is None:
            continue
        antes = (_r4(_num(l.get("recibido"))), _r4(_num(l.get("averiado"))))
        despues = (_r4(_num(cap.get("recibido"))), _r4(_num(cap.get("averiado"))))
        if antes != despues:
            salida[str(m)] = (antes, despues)
    return salida


# ── la captura a ciegas ──────────────────────────────────────────────────────
def capturar(formulario, lineas):
    """r_<master> (recibido) y a_<master> (averiado). Vacío = no contado; 0 cuenta. {capturas: {master: {recibido, averiado}}, errores, sin_tocar}."""
    capturas, errores, sin_tocar = {}, [], []
    for l in lineas:
        m = str(l["master_id"])
        nombre = l.get("descripcion") or m
        r = str((formulario.get("r_" + m) if formulario is not None else None) or "").strip().replace(",", ".")
        a = str((formulario.get("a_" + m) if formulario is not None else None) or "").strip().replace(",", ".")
        if r == "" and a == "":
            sin_tocar.append(m)
            continue
        try:
            recibido = float(r) if r != "" else 0.0
            averiado = float(a) if a != "" else 0.0
        except ValueError:
            errores.append("%s: la cantidad no es un número." % nombre)
            continue
        if recibido < 0 or averiado < 0:
            errores.append("%s: las cantidades no pueden ser negativas." % nombre)
            continue
        if averiado > recibido + TOL:
            errores.append("%s: lo averiado (%s) no puede ser más que lo recibido (%s)." % (nombre, _g(averiado), _g(recibido)))
            continue
        capturas[m] = {"recibido": _r4(recibido), "averiado": _r4(averiado)}
    return {"capturas": capturas, "errores": errores, "sin_tocar": sin_tocar}


def evaluar_entrega(lineas, declarada=None):
    """
    Compara lo recibido con lo esperado (las líneas «no vino» no cuentan; los no esperados tienen su propia autorización).
    faltantes: recibido < esperado; sobrantes: recibido > esperado (quedan retenidos). El tipo lo dice el servicio; si el
    encargado marcó otra cosa, se le dice en qué renglones no cuadra.
    """
    faltantes, sobrantes, totales = [], [], {"esperado": 0.0, "recibido": 0.0, "averiado": 0.0}
    for l in lineas:
        if not l.get("vino"):
            continue
        rec = l.get("recibido")
        if rec is None:
            continue
        totales["recibido"] += _num(rec)
        totales["averiado"] += _num(l.get("averiado"))
        if l.get("no_esperado"):
            continue
        esp = _num(l.get("esperado"))
        totales["esperado"] += esp
        if _num(rec) < esp - TOL:
            faltantes.append({"master_id": l["master_id"], "descripcion": l.get("descripcion") or l["master_id"], "esperado": esp, "recibido": _num(rec), "falta": _r4(esp - _num(rec))})
        elif _num(rec) > esp + TOL:
            sobrantes.append({"master_id": l["master_id"], "descripcion": l.get("descripcion") or l["master_id"], "esperado": esp, "recibido": _num(rec), "sobrante": _r4(_num(rec) - esp)})
    tipo = "sobrante" if sobrantes else ("incompleta" if faltantes else "completa")
    errores = []                                   # 21/10: el servicio clasifica y no discute lo que el encargado marcó; `declarada` queda por compatibilidad
    for k in totales:
        totales[k] = _r4(totales[k])
    return {"tipo": tipo, "faltantes": faltantes, "sobrantes": sobrantes, "totales": totales, "errores": errores,
            "diferencia_global": _r4(totales["recibido"] - totales["esperado"])}


def decisiones_sobrante(formulario, sobrantes):
    """s_<master> = bonificacion | devuelto por cada producto que llegó de más. Lo que no venga o no valga queda sin decidir."""
    out = {}
    for s in sobrantes or []:
        v = str((formulario.get("s_" + str(s["master_id"])) if formulario is not None else None) or "").strip().lower()
        if v in SOBRANTE_TIPOS:
            out[str(s["master_id"])] = v
    return out


def aplicar_sobrantes(ev, decisiones):
    """Por producto que llegó de más: bonificación entra (recibido se queda); devuelto no se recibe (recibido = esperado, lo de más vuelve en el camión)."""
    out = {}
    for s in ev["sobrantes"]:
        t = (decisiones or {}).get(str(s["master_id"]))
        out[str(s["master_id"])] = {"sobrante": s["sobrante"], "tipo": t, "recibido": _r4(s["esperado"]) if t == "devuelto" else s["recibido"]}
    return out


def validar_confirmacion(lineas, con_foto_averia, ev_o_tipo, con_conduce, decisiones=None):
    """
    Todo contado; cada avería con su foto; cada sobrante decidido (bonificación o devuelto); el conduce firmado cuando falta
    mercancía o cuando algo vuelve en el camión. Los mensajes son instrucciones. (Con un tipo en texto vale la regla anterior.)
    """
    errores = []
    sin = [l for l in lineas if l.get("vino") and l.get("recibido") is None]
    if sin:
        errores.append("Faltan %d producto(s) por contar (%s). Un cero también cuenta." % (len(sin), ", ".join((l.get("descripcion") or l["master_id"]) for l in sin[:3])))
    sin_foto = [l for l in lineas if l.get("vino") and _num(l.get("averiado")) > TOL and str(l["master_id"]) not in set(con_foto_averia or ())]
    if sin_foto:
        errores.append("Agregue la foto de la avería de %s." % ", ".join((l.get("descripcion") or l["master_id"]) for l in sin_foto[:3]))
    if isinstance(ev_o_tipo, dict):
        ev, dec = ev_o_tipo, (decisiones or {})
        sin_decidir = [s for s in ev["sobrantes"] if dec.get(str(s["master_id"])) not in SOBRANTE_TIPOS]
        if sin_decidir:
            errores.append("Llegó de más en %s: diga si es bonificación del proveedor (entra) o si no se recibe (vuelve en el camión)." % ", ".join(s["descripcion"] for s in sin_decidir[:3]))
        devueltos = [s for s in ev["sobrantes"] if dec.get(str(s["master_id"])) == "devuelto"]
        if (ev["faltantes"] or devueltos) and not con_conduce:
            partes = []
            if ev["faltantes"]:
                partes.append("falta mercancía en %d producto(s)" % len(ev["faltantes"]))
            if devueltos:
                partes.append("vuelve mercancía en %d producto(s)" % len(devueltos))
            texto = " y ".join(partes)
            errores.append("%s%s: agregue la foto del conduce firmado." % (texto[:1].upper(), texto[1:]))
    elif ev_o_tipo in ("incompleta", "sobrante") and not con_conduce:
        errores.append("Una entrega %s lleva la foto del conduce firmado." % ("incompleta" if ev_o_tipo == "incompleta" else "con sobrante"))
    return errores


def repartir_recibido(recibido, ocs):
    """Lo recibido por OC, de la más vieja a la más nueva, hasta lo esperado de cada una; lo que sobra va a la última."""
    queda, salida = _num(recibido), []
    ordenadas = sorted(ocs or [], key=lambda o: (str(o.get("fecha_oc") or ""), str(o.get("orden_oc") or "")))
    for o in ordenadas:
        toma = max(0.0, min(queda, _num(o.get("esperado"))))
        salida.append({"orden_oc": o["orden_oc"], "recibido": _r4(toma)})
        queda -= toma
    if queda > TOL and salida:
        salida[-1]["recibido"] = _r4(salida[-1]["recibido"] + queda)
    return salida

def _instante(v):
    return str(v or "").replace("T", " ")[:19]


def esperado_vigente(lineas, otras, creada_en):
    """
    04/11 (apartar solo lo contado): lo que esta REC espera de cada OC, medido otra vez al confirmar. Una REC abierta no aparta lo
    que no ha contado, así que dos camiones con la misma OC pueden nacer esperando la OC entera; el que confirma después no debe
    salir «incompleta» por lo que trajo el otro. Lo esperado de cada OC baja en lo que contaron o recibieron de ella las `otras`
    REC del servicio cuya llegada empezó después de crear esta (`creada_en`): lo de antes ya estaba descontado al crearla. Nunca
    sube y no mira el SIC (una entrada tecleada antes de tiempo no la vacía). otras: REC con estado, llegada_iniciada_en y
    lineas [{master_id, vino, no_esperado, recibido, ocs: [{orden_oc, fecha_oc, esperado, recibido}]}].
    Devuelve {linea_id: {antes, esperado, ocs: {orden: esperado}}} solo de las líneas que bajan.
    """
    desde = _instante(creada_en)
    tomado = {}
    for y in otras or []:
        if str(y.get("estado") or "").startswith("Cancelad") or not y.get("llegada_iniciada_en") or _instante(y["llegada_iniciada_en"]) < desde:
            continue
        for ly in y.get("lineas") or []:
            if not ly.get("vino") or ly.get("no_esperado") or ly.get("recibido") is None:
                continue
            if y.get("estado") == "Recibida":
                partes = [{"orden_oc": o["orden_oc"], "recibido": _num(o.get("recibido"))} for o in ly.get("ocs") or []]
            else:
                partes = repartir_recibido(ly["recibido"], ly.get("ocs") or [])
            for p in partes:
                k = (str(p["orden_oc"]), str(ly["master_id"]))
                tomado[k] = tomado.get(k, 0.0) + _num(p["recibido"])
    salida = {}
    for l in lineas or []:
        if l.get("no_esperado") or not l.get("ocs"):
            continue
        nuevas, baja = {}, 0.0
        for o in l["ocs"]:
            e = _num(o.get("esperado"))
            n = _r4(max(0.0, e - tomado.get((str(o["orden_oc"]), str(l["master_id"])), 0.0)))
            nuevas[str(o["orden_oc"])] = n
            baja += e - n
        if baja > TOL:
            antes = _num(l.get("esperado"))
            salida[l["linea_id"]] = {"antes": antes, "esperado": _r4(max(0.0, antes - baja)), "ocs": nuevas}
    return salida


def totales_finales(ev, aplicados=None):
    """Lo que de verdad entró: lo contado menos lo que volvió en el camión."""
    devuelto = sum(_num(a.get("sobrante")) for a in (aplicados or {}).values() if a.get("tipo") == "devuelto")
    recibido = _r4(ev["totales"]["recibido"] - devuelto)
    return {"esperado": ev["totales"]["esperado"], "recibido": recibido, "averiado": ev["totales"]["averiado"], "devuelto": _r4(devuelto),
            "diferencia_global": _r4(recibido - ev["totales"]["esperado"])}


def resumen_confirmacion(ev, aplicados=None):
    t = totales_finales(ev, aplicados)
    base = "Recibido: %s de %s esperadas%s." % (_g(t["recibido"]), _g(t["esperado"]), (" · averías %s" % _g(t["averiado"])) if t["averiado"] else "")
    partes = []
    if ev["faltantes"]:
        partes.append("Entrega incompleta: falta en %d producto(s); Compras queda avisado." % len(ev["faltantes"]))
    bon = [a for a in (aplicados or {}).values() if a.get("tipo") == "bonificacion"]
    dev = [a for a in (aplicados or {}).values() if a.get("tipo") == "devuelto"]
    if bon:
        partes.append("Bonificación del proveedor en %d producto(s): entra; Compras la registra como oferta." % len(bon))
    if dev:
        partes.append("%s unidades de más no se recibieron: vuelven en el camión." % _g(t["devuelto"]))
    if ev["tipo"] == "sobrante" and aplicados is None:
        partes.append("Entrega con sobrante: %d producto(s) quedan retenidos hasta que Compras decida." % len(ev["sobrantes"]))
    if not partes:
        partes.append("Entrega completa.")
    return base + " " + " ".join(partes)


def comentario_no_esperado(decision, nombre, nota="", desde_bot=False):
    """Etapa 5 (D4): desde el bot no hay nota; el comentario dice que se decidió desde el bot."""
    bot = " desde el bot" if desde_bot else ""
    if decision == "autorizado":
        return ("No esperado – autorizado por Compras (%s)%s" % (nombre, bot))[:200]
    return ("No esperado – rechazado por Compras (%s)%s%s" % (nombre, bot, (": " + nota) if nota else ""))[:200]


# ── lo que viaja al WMS (plan 4.2: Detalle K y Q, Transporte_Datos.docs, el historial de Logística) ──
def _hhmm(iso):
    return str(iso or "")[11:16]


def datos_rec_llegada(rec, lineas, ev, entrega, nombre_encargado, hora_salida_iso, con_conduce, aplicados=None):
    """Q es lo que entró (lo devuelto en la puerta no), K lo averiado; el historial dice qué llegó de más y qué se hizo con eso."""
    aplicados = aplicados or {}
    docs = [d for d in [rec.get("factura")] if d] + (["conduce"] if con_conduce else [])
    notas = []
    for s in ev["sobrantes"]:
        a = aplicados.get(str(s["master_id"])) or {}
        if a.get("tipo"):
            notas.append("%s +%s %s" % (s["descripcion"], _g(s["sobrante"]), "bonificación" if a["tipo"] == "bonificacion" else "devuelto (no recibido)"))
    t = totales_finales(ev, aplicados)
    lineas_out = []
    for l in lineas:
        if not l.get("vino") or l.get("recibido") is None:
            continue
        a = aplicados.get(str(l["master_id"])) or {}
        lineas_out.append({"detalle_id": l["linea_id"], "master_id": l["master_id"], "recibido": a.get("recibido", l.get("recibido")), "averiado": _num(l.get("averiado")),
                           "sobrante": a.get("sobrante"), "sobrante_tipo": a.get("tipo"),
                           # 04/11: lo esperado al confirmar (baja si otra REC recibió parte de la misma OC); el WMS corrige la F y el OC_JSON del Detalle
                           "esperado": _num(l.get("esperado")), "ordenes": [{"orden": str(o.get("orden_oc")), "cantidad": _num(o.get("esperado"))} for o in l.get("ocs") or []]})
    return {"rec_id": rec["rec_id"], "almacen": rec["almacen"], "lineas": lineas_out,
            "docs_extra": ["conduce"] if con_conduce else [],
            "entrega": {"tipo": entrega["tipo"], "nota": entrega.get("nota") or "", "faltantes": len(ev["faltantes"]), "sobrantes": len(ev["sobrantes"])},
            "historial": {"fecha": entrega["confirmada_en"], "referencia": rec.get("referencia") or "", "proveedor": rec.get("proveedor_nombre") or "General", "almacen": rec["almacen"],
                          "usuario": "%s (mini app)" % nombre_encargado, "placa": rec.get("placa") or "", "chofer": rec.get("chofer") or "",
                          "hora_llegada": _hhmm(rec.get("hora_llegada")), "hora_salida": _hhmm(hora_salida_iso),
                          "documentos": ", ".join(docs) + (("; llegó de más: " + "; ".join(notas)) if notas else ""),
                          "total_esperado": t["esperado"], "total_recibido": t["recibido"], "diferencia_global": t["diferencia_global"],
                          "total_averias": t["averiado"]}}


def datos_rec_entrega(rec, entrega, nombre_compras):
    texto = "Sobrante %s por Compras%s" % ("aceptado" if entrega.get("decision_compras") == "aceptar" else "devuelto", (": " + entrega["decision_nota"]) if entrega.get("decision_nota") else "")
    return {"rec_id": rec["rec_id"], "almacen": rec["almacen"], "historial": {"fecha": entrega.get("decidido_en"), "referencia": rec.get("referencia") or "", "proveedor": rec.get("proveedor_nombre") or "General",
                                                                           "almacen": rec["almacen"], "usuario": "Compras: %s" % nombre_compras, "documentos": texto}}


def datos_no_esperado(rec, linea, comentario):
    return {"rec_id": rec["rec_id"], "almacen": rec["almacen"], "lineas": [{"detalle_id": linea["linea_id"], "master_id": linea["master_id"], "comentario": comentario, "autorizacion": linea.get("autorizacion")}]}
