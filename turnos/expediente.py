# -*- coding: utf-8 -*-
"""
expediente.py - El expediente de una recepción (etapa 5, E5; plan 9): reglas puras, sin base ni red. Lo lee el ADMIN, Gerencia y
el auditor con sesión, o el bot de auditoría con un enlace de un solo uso.

    armar(rec, turno, viaje, eventos_turno, movimientos, conteos, diferencias, eventos_av, copias, docs, entrega, nombres)
        -> {linea_tiempo, banderas, evidencia, avisos, copias, erp, resumen}

    linea_tiempo: todo lo que pasó, en orden: el viaje, el turno (sus eventos), la REC, los conteos, las líneas, las diferencias
                  y los avisos (quién, cuándo, desde dónde: mini app, bot, WMS, sistema, chofer).
    banderas:     incompleta, con sobrante, no esperado, recuento, diferencias, entrada pendiente, fuera de horario, sin OC, cancelada.
    evidencia:    por conteo, la foto del SIC, lo contado y la diferencia en unidades y RD$, con quién; las diferencias con su salida;
                  las fotos y los documentos.
    avisos:       cada evento con a cuántos llegó, por qué canales, cuándo salió, quién lo atendió y en cuántos minutos.
    copias:       lo que viajó al WMS (copia.cambio) y cuándo se aplicó.
    erp:          la entrada del ERP (pendiente, avisada o ligada con su número).
"""
import json
from datetime import datetime, timezone

from llegada import TEXTO_REAPERTURA

ORIGENES = {"miniapp": "mini app", "bot": "bot", "wms": "WMS", "sistema": "sistema", "chofer": "chofer", "qr": "QR", "api": "API",
            "enlace": "enlace", "servicio": "servicio", "": ""}
TIPOS_TURNO = {"llamado": "Llamado a atención", "atendido": "Atendido (REC creada)", "rechazado": "Rechazado sin OC", "cancelado": "Turno cancelado",
               "espera": "Devuelto a la cola", "salida": "Camión salió", "me_voy": "El chofer se fue sin atender"}
ACCIONES_REC = {"creada": "Recepción creada", "estado": "Cambio de estado", "existencia": "Conteo del estante", "llegada_contada": "Llegada contada",
                "llegada_reabierta": "Llegada reabierta", "recibida": "Recepción finalizada", "cancelada": "Recepción cancelada", "entrada_erp": "Entrada en el SIC ligada",
                "documento": "Conduce de devolución emitido", "expediente_abierto": "Expediente abierto con enlace",
                "confirmacion_delegada": "La confirmación pasó a quien contó, por ausencia de los encargados"}
# 05/11 (L3): los avisos por su nombre en palabras (el tipo de la base, «etapa.llego», queda en data-aviso para quien lo busque)
NOMBRES_AVISO = {"turno.nuevo": "turno nuevo", "viaje.en_camino": "contar antes de que llegue", "conteo.asignar": "contar el estante",
                 "conteo.recuento": "recontar", "llegada.lista": "contar la llegada", "llegada.confirmar": "confirmar la llegada",
                 "salida.pendiente": "¿ya salió el camión?", "no_esperado.autorizar": "autorizar lo que llegó sin OC",
                 "devolucion.pendiente": "devolver en el camión", "conduce.devolucion": "conduce de devolución",
                 "diferencias.aviso": "diferencias en la recepción", "diferencia.decidir": "decidir una diferencia",
                 "diferencia.menor_acumulada": "diferencias menores acumuladas", "ajuste.aprobar": "aprobar un ajuste",
                 "ajuste.referencia": "referencia del ajuste en el SIC", "investigacion.asignada": "investigación asignada",
                 "investigacion.vence": "investigación por vencer", "entrada.pendiente": "registrar la entrada en el SIC",
                 "etapa.en_camino": "viene de camino", "etapa.llego": "llegó al almacén", "etapa.contando": "contando el estante",
                 "etapa.recibiendo": "recibiendo del camión", "etapa.finalizada": "recepción finalizada", "etapa.excepcion": "excepción en la recepción",
                 "jornada.manana": "hoy en el almacén", "jornada.cierre": "cierre del día", "resumen.diario": "resumen del día",
                 "conteo.corregido": "conteo corregido después de ver lo esperado",
                 "no_esperado.retenido": "lo sin OC quedó retenido", "llegada.confirmar_ausencia": "confirmar la llegada por ausencia de los encargados",
                 "conduce.testigo": "testigo del conduce sin firma", "conduce.sin_firma": "chofer se negó a firmar",
                 "llegada.confirmo_conto": "confirmó quien contó"}


def nombre_aviso(tipo):
    return NOMBRES_AVISO.get(str(tipo or ""), str(tipo or "").replace(".", " ").replace("_", " "))


def _ts(v):
    """datetime (con zona) desde un datetime o un ISO; None si no hay."""
    if not v:
        return None
    if isinstance(v, datetime):
        dt = v
    else:
        try:
            dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except ValueError:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _fecha_hora(v):
    dt = _ts(v)
    return dt.strftime("%d/%m %H:%M") if dt else ""


def _min(desde, hasta):
    a, b = _ts(desde), _ts(hasta)
    return round((b - a).total_seconds() / 60.0, 1) if (a and b) else None


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _g(v):
    return "{:g}".format(_num(v))


def _junta(*partes):
    return " · ".join(str(p) for p in partes if p)


def _corto(entidad, entidad_id):
    s = str(entidad_id or "")
    return s if entidad in ("recepcion", "conteo") else (s[:8] + "…" if len(s) > 12 else s)


def banderas(rec, turno=None, conteos=(), diferencias=(), entrega=None, corregidas=()):
    r, t, e = rec or {}, turno or {}, entrega or {}
    out = []
    if corregidas:            # 05/11: bandera alta: el conteo se cambió después de ver lo esperado
        out.append({"clave": "conteo_corregido", "texto": "Conteo corregido después de ver lo esperado · %d producto%s" % (len(corregidas), "" if len(corregidas) == 1 else "s")})
    if e.get("sin_firma"):    # 07/11: el chofer se negó a firmar el conduce
        out.append({"clave": "sin_firma", "texto": "El chofer se negó a firmar · testigo: %s%s" % (e.get("testigo_nombre") or e.get("testigo_id") or "",
                                                                                                  " (confirmó)" if e.get("testigo_confirmado_en") else " (testigo pendiente)")})
    if r.get("confirmar_delegado_a") and str(r.get("recibida_por") or "") == str(r["confirmar_delegado_a"]):   # 07/11
        out.append({"clave": "confirmo_conto", "texto": "Confirmó quien contó, por ausencia de los encargados"})
    if r.get("estado") == "Cancelada":
        out.append({"clave": "cancelada", "texto": "Recepción cancelada" + ((": " + str(r["cancelada_motivo"])) if r.get("cancelada_motivo") else "")})
    if e.get("tipo") == "incompleta":
        out.append({"clave": "incompleta", "texto": "Entrega incompleta · %d producto%s" % (int(e.get("faltantes") or 0), "" if int(e.get("faltantes") or 0) == 1 else "s")})
    if e.get("tipo") == "sobrante":
        out.append({"clave": "sobrante", "texto": "Llegó de más · %d producto%s" % (int(e.get("sobrantes") or 0), "" if int(e.get("sobrantes") or 0) == 1 else "s")})
    ne = [l for l in r.get("lineas") or [] if l.get("no_esperado")]
    if ne:
        out.append({"clave": "no_esperado", "texto": "No esperado · " + ", ".join("%s (%s)" % (l.get("descripcion") or l.get("master_id"), l.get("autorizacion") or "pendiente") for l in ne[:3])})
    rcts = [c for c in conteos or [] if c.get("tipo") == "recuento"]
    if rcts:
        out.append({"clave": "recuento", "texto": "%d recuento%s" % (len(rcts), "" if len(rcts) == 1 else "s")})
    if diferencias:
        rd = sum(abs(_num(d.get("impacto_rd"))) for d in diferencias)
        out.append({"clave": "diferencias", "texto": "%d diferencia%s · RD$ %s" % (len(diferencias), "" if len(diferencias) == 1 else "s", "{:,.0f}".format(rd))})
    if r.get("estado") == "Recibida" and (r.get("entrada_erp") or "pendiente") != "ligada":
        out.append({"clave": "entrada_pendiente", "texto": "Entrada en el SIC pendiente" + (" (Compras avisada)" if r.get("entrada_erp") == "avisada" else "")})
    if (t.get("estimacion") or {}).get("fuera_de_horario"):
        out.append({"clave": "fuera_de_horario", "texto": "Llegó fuera de horario"})
    vino = [l for l in r.get("lineas") or [] if l.get("vino")]
    if vino and not any(l.get("ocs") for l in vino):
        out.append({"clave": "sin_oc", "texto": "Sin OC: todo lo que trajo era no esperado"})
    return out


def linea_tiempo(rec, turno=None, viaje=None, eventos_turno=(), movimientos=(), eventos_av=(), nombres=None):
    nombres = nombres or (lambda u: u or "")
    r, t, v = rec or {}, turno or {}, viaje or {}
    items = []

    def pon(ts, que, quien="", desde="", grupo="recepcion", detalle=""):
        dt = _ts(ts)
        if dt:
            items.append({"ts": dt, "hora": dt.strftime("%d/%m %H:%M"), "que": que, "quien": quien, "desde": ORIGENES.get(desde, desde), "grupo": grupo, "detalle": detalle})

    if v:
        pon(v.get("avisado_en"), "Avisó que venía (voy de camino)", "", "chofer", "viaje", _junta(("OC " + ", ".join(str(o) for o in v["ordenes"])) if v.get("ordenes") else "sin OC avisada", ("llega ~" + v["llegada_hora"]) if v.get("llegada_hora") else ""))
        if v.get("estado") == "vencido":
            pon(v.get("vencido_en"), "El aviso venció: el camión no llegó", "", "sistema", "viaje")
        elif v.get("estado") == "cancelado":
            pon(v.get("cancelado_en"), "El aviso del viaje se canceló", nombres(v.get("cancelado_por")) if v.get("cancelado_por") not in (None, "", "chofer") else "", v.get("cancelado_por") or "", "viaje")
    if t:
        pon(t.get("llegada"), "Turno %s registrado en la puerta" % t.get("numero"), t.get("chofer") or "", "qr", "turno", _junta(("factura " + str(t["factura"])) if t.get("factura") else "", t.get("placa") or ""))
        for e in eventos_turno or []:
            pon(e.get("hora"), TIPOS_TURNO.get(e.get("tipo"), "Turno: %s" % e.get("tipo")), nombres(e.get("usuario")) if e.get("usuario") else "", e.get("origen") or "", "turno")
        if t.get("salida") and not any(e.get("tipo") == "salida" for e in eventos_turno or []):     # la salida por QR o desde la mini app no deja evento, solo la hora
            pon(t.get("salida"), "Camión salió", "", t.get("salida_origen") or "qr", "turno")
    for m in movimientos or []:
        ent, acc = str(m.get("entidad") or ""), str(m.get("accion") or "")
        quien = nombres(m.get("actor_id")) if m.get("actor_id") else ""
        if ent == "recepcion":
            que = ACCIONES_REC.get(acc, acc.replace("_", " ").capitalize())
            if acc.startswith("sobrante_"):
                que = "Sobrante %s por Compras" % acc[9:]
            det = _junta((("%s → %s" % (m["de_estado"], m["a_estado"])) if m.get("de_estado") else str(m["a_estado"])) if m.get("a_estado") else "")
            if acc == "llegada_reabierta":         # 05/11: con su motivo
                dd = _datos(m)
                det = _junta(TEXTO_REAPERTURA.get(dd.get("motivo"), dd.get("motivo") or ""), dd.get("nota") or "")
            if acc == "confirmacion_delegada":     # 07/11: a quién, y por qué
                dd = _datos(m)
                det = _junta(nombres(m.get("a_estado")), {"ausentes": "los encargados estaban marcados ausentes",
                                                          "sin_respuesta": "ningún encargado confirmó a tiempo"}.get(dd.get("motivo"), dd.get("motivo") or ""))
        elif ent == "entrega" and acc == "testigo_confirmo":     # 07/11
            que, det = "El testigo confirmó que el chofer se negó a firmar", ""
        elif ent == "conteo":
            que = "%s %s: %s" % ("Recuento" if str(m.get("entidad_id") or "").startswith("RCT") else "Conteo", _corto(ent, m.get("entidad_id")), m.get("a_estado") or acc)
            det = ("desde " + str(m["de_estado"])) if m.get("de_estado") and m.get("a_estado") else ""
        elif ent == "linea" and acc == "corregida":       # 05/11
            dd = _datos(m)
            que = "Conteo corregido después de ver lo esperado"
            det = _junta("recibido %s → %s" % (m.get("de_estado"), m.get("a_estado")), TEXTO_REAPERTURA.get(dd.get("motivo"), dd.get("motivo") or ""))
        elif ent == "linea" and acc == "esperado":        # 04/11: otra REC recibió parte de la misma OC (antes salía como «No esperado: 30»)
            que = "Lo esperado bajó: otra recepción recibió parte de la OC"
            det = "%s → %s" % (m.get("de_estado"), m.get("a_estado"))
        elif ent == "linea":
            que = "No esperado: %s" % (m.get("a_estado") or acc.replace("no_esperado_", ""))
            det = ""
        elif ent == "diferencia":
            que = "Diferencia: %s" % (m.get("a_estado") or acc)
            det = ("desde " + str(m["de_estado"])) if m.get("de_estado") else ""
        elif ent in ("ajuste", "investigacion"):
            que = "%s: %s" % ("Ajuste" if ent == "ajuste" else "Investigación", m.get("a_estado") or acc)
            det = ""
        else:
            que = "%s: %s" % (ent, acc)
            det = ""
        pon(m.get("ts"), que, quien, m.get("actor_origen") or "", ent, det)
    for e in eventos_av or []:
        avs = [a for a in (e.get("avisos") or []) if a.get("clase") == "aviso"]
        gente = {str(a.get("destinatario_id")) for a in avs}
        pon(e.get("creado_en"), "Aviso: %s" % nombre_aviso(e.get("tipo")), "", "sistema", "aviso", _junta(("a %d persona%s" % (len(gente), "" if len(gente) == 1 else "s")) if gente else "sin destinatarios",
                                                                                              "por " + ", ".join(sorted({str(a.get("canal")) for a in avs})) if avs else ""))
        if e.get("atendido_en") and e.get("atendido_por") not in (None, "", "sistema"):
            pon(e.get("atendido_en"), "Atendido: %s" % nombre_aviso(e.get("tipo")), nombres(e.get("atendido_por")), e.get("atendido_con") or "", "aviso")
    items.sort(key=lambda x: x["ts"])
    return items


def evidencia(conteos=(), diferencias=(), fotos=(), docs=(), nombres=None):
    nombres = nombres or (lambda u: u or "")
    out_c = []
    for c in conteos or []:
        lineas = []
        for l in c.get("lineas") or []:
            lineas.append({"master_id": l.get("master_id"), "descripcion": l.get("descripcion") or l.get("master_id"), "umb": l.get("umb") or "",
                           "stock_foto": l.get("stock_foto"), "costo_foto": l.get("costo_foto"), "recibido_sin_sic": l.get("recibido_sin_sic"),
                           "fisico": l.get("fisico_total"), "diferencia": l.get("diferencia"), "impacto_rd": l.get("impacto_rd"),
                           "contado_por": nombres(l.get("contado_por")) if l.get("contado_por") else "", "estado": l.get("estado_linea") or ""})
        out_c.append({"conteo_id": c.get("conteo_id"), "tipo": c.get("tipo"), "numero": c.get("numero"), "estado": c.get("estado"), "heredado_de": c.get("heredado_de"),
                      "contado_por": nombres(c.get("contado_por") or c.get("asignado_a")) if (c.get("contado_por") or c.get("asignado_a")) else "",
                      "iniciado": _fecha_hora(c.get("iniciado_en")), "finalizado": _fecha_hora(c.get("finalizado_en")), "cerrado": _fecha_hora(c.get("cerrado_en")),
                      "motivo_cierre": c.get("motivo_cierre") or "", "referencia_sic": c.get("referencia_sic") or "", "lineas": lineas,
                      "impacto_rd": round(sum(abs(_num(l.get("impacto_rd"))) for l in c.get("lineas") or []), 2)})
    out_d = []
    for d in diferencias or []:
        out_d.append({"dif_id": d.get("dif_id"), "master_id": d.get("master_id"), "descripcion": d.get("descripcion") or d.get("master_id"), "cantidad": d.get("cantidad"),
                      "impacto_rd": d.get("impacto_rd"), "estado": d.get("estado"), "salida": d.get("salida") or "", "motivo": d.get("motivo_nombre") or d.get("motivo_texto") or "",
                      "decidida_por": nombres(d.get("decidida_por")) if d.get("decidida_por") else "", "decidida": _fecha_hora(d.get("decidida_en")),
                      "ajustes": [{"estado": a.get("estado"), "monto_rd": a.get("monto_rd"), "referencia_sic": a.get("referencia_sic"), "propuesto": _fecha_hora(a.get("propuesto_en"))} for a in d.get("ajustes") or []],
                      "investigaciones": [{"estado": i.get("estado"), "auditor": nombres(i.get("auditor_id")) if i.get("auditor_id") else "", "vence": _fecha_hora(i.get("vence_en")), "resultado": i.get("resultado") or ""} for i in d.get("investigaciones") or []]})
    return {"conteos": out_c, "diferencias": out_d, "fotos": list(fotos or []), "documentos": list(docs or [])}


def avisos(eventos_av=(), nombres=None):
    nombres = nombres or (lambda u: u or "")
    out = []
    for e in eventos_av or []:
        avs = [a for a in (e.get("avisos") or []) if a.get("clase") == "aviso"]
        enviados = [a for a in avs if a.get("enviado_en")]                 # también los retirados (al atender, el mensaje se edita o se borra)
        primero = min((_ts(a["enviado_en"]) for a in enviados), default=None)
        out.append({"tipo": e.get("tipo"), "nombre": nombre_aviso(e.get("tipo")), "entidad": e.get("entidad"), "entidad_id": e.get("entidad_id"), "creado": _fecha_hora(e.get("creado_en")),
                    "destinatarios": len({str(a.get("destinatario_id")) for a in avs}), "canales": ", ".join(sorted({str(a.get("canal")) for a in avs})),
                    "enviado": primero.strftime("%d/%m %H:%M") if primero else "", "fallidos": sum(1 for a in avs if a.get("estado") == "fallido"),
                    "atendido": _fecha_hora(e.get("atendido_en")), "atendido_por": nombres(e.get("atendido_por")) if e.get("atendido_por") not in (None, "", "sistema") else (e.get("atendido_por") or ""),
                    "atendido_con": e.get("atendido_con") or "", "respuesta_min": _min(primero, e.get("atendido_en")) if (primero and e.get("atendido_en") and e.get("atendido_por") not in (None, "", "sistema")) else None,
                    "recordatorios": sum(1 for a in (e.get("avisos") or []) if a.get("clase") == "recordatorio" and a.get("estado") == "enviado"),
                    "escalamientos": sum(1 for a in (e.get("avisos") or []) if a.get("clase") == "escalamiento" and a.get("estado") == "enviado")})
    return out


def erp(rec):
    r = rec or {}
    estado = r.get("entrada_erp") or "pendiente"
    return {"estado": estado, "id": r.get("entrada_erp_id"), "base": r.get("entrada_erp_base"), "fecha": str(r.get("entrada_erp_fecha") or "")[:10],
            "fuente": r.get("entrada_erp_fuente") or "", "en": _fecha_hora(r.get("entrada_erp_en")), "factura": r.get("entrada_erp_factura") or ""}


def _datos(m):
    d = m.get("datos")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            d = {}
    return d if isinstance(d, dict) else {}


def correcciones(datos, nombres=None):
    """
    05/11: cada línea corregida después de ver lo esperado: el conteo original (versión 1, a ciegas), el corregido (la última
    versión), el motivo de la reapertura y quién y cuándo. datos: repositorio_rec.correcciones_de (reaperturas y versiones).
    """
    nombres = nombres or (lambda u: u or "")
    d = datos or {}
    reaps = {r["reapertura_id"]: r for r in d.get("reaperturas") or []}
    por_linea, orden = {}, []
    for v in d.get("versiones") or []:
        if v["linea_id"] not in por_linea:
            orden.append(v["linea_id"])
        por_linea.setdefault(v["linea_id"], []).append(v)
    salida = []
    for lid in orden:
        vs = sorted(por_linea[lid], key=lambda v: int(v["version"]))
        corr = [v for v in vs if v.get("origen") == "correccion"]
        if not corr:
            continue
        orig, ult = vs[0], corr[-1]
        if (orig.get("recibido"), float(orig.get("averiado") or 0)) == (ult.get("recibido"), float(ult.get("averiado") or 0)):
            continue          # volvió al conteo original: no quedó corregida (las versiones siguen en la línea de tiempo)
        rp = reaps.get(ult.get("reapertura_id")) or {}
        salida.append({"linea_id": lid, "master_id": ult.get("master_id"), "descripcion": ult.get("descripcion") or ult.get("master_id"), "umb": ult.get("umb") or "",
                       "original": {"recibido": orig.get("recibido"), "averiado": orig.get("averiado"), "por": nombres(orig.get("por")), "en": _fecha_hora(orig.get("en"))},
                       "corregido": {"recibido": ult.get("recibido"), "averiado": ult.get("averiado"), "por": nombres(ult.get("por")), "en": _fecha_hora(ult.get("en"))},
                       "versiones": len(vs), "motivo": TEXTO_REAPERTURA.get(rp.get("motivo"), rp.get("motivo") or ""), "nota": rp.get("nota") or "",
                       "reabrio": nombres(rp.get("por")), "reabierta": _fecha_hora(rp.get("en"))})
    return salida


def armar(rec, turno=None, viaje=None, eventos_turno=(), movimientos=(), conteos=(), diferencias=(), eventos_av=(), copias=(), docs=(), entrega=None, nombres=None, fotos=(),
          correcciones_datos=None):
    nombres = nombres or (lambda u: u or "")
    lt = linea_tiempo(rec, turno, viaje, eventos_turno, movimientos, eventos_av, nombres)
    av = avisos(eventos_av, nombres)
    respondidos = [a["respuesta_min"] for a in av if a.get("respuesta_min") is not None]
    corr = correcciones(correcciones_datos, nombres)
    ent2 = dict(entrega or {})
    if ent2.get("sin_firma"):                      # 07/11: el testigo por su nombre
        ent2["testigo_nombre"] = nombres(ent2.get("testigo_id"))
    return {"linea_tiempo": lt, "banderas": banderas(rec, turno, conteos, diferencias, ent2, corr), "correcciones": corr,
            "reaperturas": [{"motivo": TEXTO_REAPERTURA.get(x.get("motivo"), x.get("motivo") or ""), "nota": x.get("nota") or "", "por": nombres(x.get("por")), "en": _fecha_hora(x.get("en"))}
                            for x in (correcciones_datos or {}).get("reaperturas") or []],
            "evidencia": evidencia(conteos, diferencias, fotos, docs, nombres), "avisos": av,
            "copias": [{"seq": c.get("seq"), "tipo": c.get("tipo"), "aplicado": _fecha_hora(c.get("aplicado_en")), "pendiente": not c.get("aplicado_en")} for c in copias or []],
            "erp": erp(rec),
            "resumen": {"movimientos": len(lt), "avisos": len(av), "respuesta_media_min": round(sum(respondidos) / len(respondidos), 1) if respondidos else None,
                        "copias_pendientes": sum(1 for c in copias or [] if not c.get("aplicado_en")), "conteos": len(conteos or []), "diferencias": len(diferencias or [])}}
