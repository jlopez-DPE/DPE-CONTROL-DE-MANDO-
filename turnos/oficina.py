# -*- coding: utf-8 -*-
"""
oficina.py - Lo que ven Compras y Contabilidad (etapa 5, E3; plan 5.3 y 5.5). Reglas puras: sin base ni red.

    etapas(rec, turno, viaje, conteos, entrega, docs, nombres)   la línea de tiempo de una recepción para la ficha de oficina
    estado_texto(rec, turno, viaje)                              la etiqueta de arriba («recibida», «en la puerta», «viene de camino»…)
    lineas(rec)                                                  los productos con esperado, recibido, averiado y el RD$ a precio de la OC (solo recibida)
    ocs_de(rec)                                                  las OC de la REC, sin repetir
    costos_por_master(lineas, costos_oc, familias)               {master: costo por unidad del master} desde el detalle de la OC (Costo / factor)
    que_vuelve(lineas, aplicados, docs)                          las líneas del conduce: lo devuelto en la puerta y los no esperados rechazados sin conduce
    por_etapa(viajes, turnos, recs)                              «Camiones de hoy» por etapa para el inicio de la oficina
    es_oficina_pura(perfil)                                      quién ve el inicio de la oficina en vez del operativo

La oficina nunca ve los conteos del estante ni las diferencias de inventario: aquí no entran (solo que la etapa pasó).
"""
import re

import ficha as F
import identidad as I

ETAPAS_INICIO = (("en_camino", "En camino"), ("puerta", "En la puerta"), ("contando", "Contando el estante"), ("recibiendo", "Recibiendo del camión"),
                 ("finalizadas", "Finalizadas"), ("excepciones", "Excepciones"))
MOTIVO_DEVUELTO = "Llegó de más (no se recibe)"                # 04/11: el mismo texto de devoluciones.json


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _hora(v):
    if not v:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%H:%M")
    return str(v)[11:16]


def _fecha_hora(v):
    if not v:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m %H:%M")
    s = str(v)
    return "%s/%s %s" % (s[8:10], s[5:7], s[11:16]) if len(s) >= 16 else s


def _junta(*partes):
    return " · ".join(str(p) for p in partes if p)


def ocs_de(rec):
    vistas = []
    for l in (rec or {}).get("lineas") or []:
        for o in l.get("ocs") or []:
            n = str(o.get("orden_oc") or "")
            if n and n not in vistas:
                vistas.append(n)
    return vistas


def costos_por_master(lineas, costos_oc, familias):
    """
    lineas: las de la REC (master_id, ocs: [{orden_oc}]); costos_oc: {orden: {articulo_id: costo}} (el detalle de la OC en el SIC);
    familias: {master: [{articulo_id, factor}]}. El costo por unidad del master = Costo del artículo en la OC / su factor; se toma
    la primera OC de la línea que traiga el producto (o una de sus presentaciones). Sin OC con el producto: None (sin precio).
    """
    out = {}
    for l in lineas or []:
        m = str(l["master_id"])
        fam = (familias or {}).get(m) or [{"articulo_id": m, "factor": 1.0}]
        factor = {str(p["articulo_id"]): (float(p.get("factor") or 1) or 1.0) for p in fam}
        costo = None
        for o in l.get("ocs") or []:
            det = (costos_oc or {}).get(str(o.get("orden_oc"))) or {}
            for art, c in det.items():
                if str(art) in factor and c is not None:
                    costo = round(float(c) / factor[str(art)], 6)
                    break
            if costo is not None:
                break
        out[m] = costo
    return out


def lineas(rec, recibida=None):
    """
    Los productos de la REC para la oficina: esperado y OC siempre; recibido, averiado, lo que falta y su RD$ a precio de la OC
    (rec.linea.costo_oc) solo cuando la REC está recibida. Devuelve {filas, faltante_rd, averiado_rd, sin_precio, recibida}.
    """
    r = rec or {}
    recibida = (r.get("estado") == "Recibida") if recibida is None else bool(recibida)
    filas, falt_rd, aver_rd, sin_precio = [], 0.0, 0.0, False
    for l in r.get("lineas") or []:
        if not l.get("vino"):
            continue
        esperado, recibido, averiado, costo = _num(l.get("esperado")), l.get("recibido"), _num(l.get("averiado")), l.get("costo_oc")
        fila = {"linea_id": l.get("linea_id"), "master_id": l.get("master_id"), "descripcion": l.get("descripcion") or l.get("master_id"), "umb": l.get("umb") or "",
                "esperado": esperado, "ocs": [str(o.get("orden_oc")) for o in (l.get("ocs") or [])], "no_esperado": bool(l.get("no_esperado")),
                "autorizacion": l.get("autorizacion") or "", "comentario": l.get("comentario") or "", "recibido": None, "averiado": None, "falta": 0.0,
                "falta_rd": None, "averiado_rd": None, "sobrante": _num(l.get("sobrante")), "sobrante_tipo": l.get("sobrante_tipo") or "", "costo": costo}
        if recibida and recibido is not None:
            rcv = _num(recibido)
            fila["recibido"], fila["averiado"] = rcv, averiado
            if not l.get("no_esperado"):
                fila["falta"] = max(0.0, round(esperado - rcv, 4))
            if costo is not None:
                fila["falta_rd"] = round(fila["falta"] * float(costo), 2)
                fila["averiado_rd"] = round(averiado * float(costo), 2)
                falt_rd += fila["falta_rd"]
                aver_rd += fila["averiado_rd"]
            elif fila["falta"] > 0 or averiado > 0:
                sin_precio = True
        filas.append(fila)
    return {"filas": filas, "faltante_rd": round(falt_rd, 2), "averiado_rd": round(aver_rd, 2), "sin_precio": sin_precio, "recibida": recibida}


def motivo_no_esperado(linea):
    """«No esperado: rechazado por Compras (Carla)», a partir del comentario de la línea."""
    m = re.search(r"\(([^)]*)\)", str((linea or {}).get("comentario") or ""))
    return "No esperado: rechazado por Compras" + ((" (%s)" % m.group(1)) if m else "")


def que_vuelve(lineas_rec, aplicados=None, docs=()):
    """
    Las líneas del conduce de devolución (D4b): lo que llegó de más y no se recibió (aplicados: {master: {tipo, sobrante}})
    y los no esperados rechazados que ya tienen cantidad contada y todavía no salieron en un conduce (docs: los documentos de
    la REC con sus líneas). Cada línea: master_id, descripcion, cantidad, umb, motivo, clase.
    """
    ya = {(str(x.get("master_id")), x.get("clase")) for d in docs or [] for x in (d.get("lineas") or [])}
    out = []
    for l in lineas_rec or []:
        m = str(l["master_id"])
        a = (aplicados or {}).get(m) or {}
        if a.get("tipo") == "devuelto" and _num(a.get("sobrante")) > 0 and (m, "devuelto") not in ya:
            out.append({"master_id": m, "descripcion": l.get("descripcion") or m, "cantidad": _num(a["sobrante"]), "umb": l.get("umb") or "", "motivo": MOTIVO_DEVUELTO, "clase": "devuelto"})
        if l.get("no_esperado") and l.get("autorizacion") == "rechazado" and _num(l.get("recibido")) > 0 and (m, "no_esperado") not in ya:
            out.append({"master_id": m, "descripcion": l.get("descripcion") or m, "cantidad": _num(l["recibido"]), "umb": l.get("umb") or "", "motivo": motivo_no_esperado(l), "clase": "no_esperado"})
    return out


def resumen_conduce(lineas_conduce):
    """La línea 2 del documento por Telegram: «llegó de más», «no esperado rechazado» o las dos."""
    clases = {l.get("clase") for l in lineas_conduce or []}
    partes = [t for c, t in (("devuelto", "llegó de más"), ("no_esperado", "no esperado rechazado")) if c in clases]
    return " y ".join(partes)


def _conteo_hecho(c):
    return str((c or {}).get("estado") or "") not in ("Por tomar", "Tomado", "Iniciado", "Cancelado")


def etapas(rec, turno=None, viaje=None, conteos=(), entrega=None, docs=(), nombres=None):
    """
    La línea de tiempo para la oficina: avisó que venía, llegó, atendido, conteo del estante (solo que pasó), recibiendo,
    llegada contada, recepción finalizada, camión salió, entrada en el SIC; las excepciones (rechazado, cancelado, no llegó).
    Cada etapa: {clave, titulo, hora, detalle, estado: hecha | en_curso | pendiente | excepcion}.
    """
    nombres = nombres or (lambda u: u or "")
    r, t, v = rec or {}, turno or {}, viaje or {}
    lista = []

    def pon(clave, titulo, cuando, detalle="", estado="hecha"):
        lista.append({"clave": clave, "titulo": titulo, "hora": _fecha_hora(cuando), "detalle": detalle, "estado": estado})

    if v:
        det = _junta(("OC " + ", ".join(str(o) for o in v["ordenes"])) if v.get("ordenes") else "sin OC avisada", ("llega ~" + v["llegada_hora"]) if v.get("llegada_hora") else "")
        if v.get("estado") == "vencido":
            pon("en_camino", "Avisó que venía", v.get("avisado_en"), _junta(det, "no llegó: el aviso venció"), "excepcion")
        elif v.get("estado") == "cancelado":
            pon("en_camino", "Avisó que venía", v.get("avisado_en"), _junta(det, "el aviso se canceló"), "excepcion")
        else:
            pon("en_camino", "Avisó que venía", v.get("avisado_en"), det)
    if t:
        base = ""      # L3 (05/11): turno, factura, chofer y placa ya van arriba de la ficha; aquí solo la excepción
        ec = t.get("estado_cola")
        if ec == "rechazado":
            pon("llego", "Llegó al %s" % t.get("almacen"), t.get("llegada"), _junta(base, "rechazado sin OC"), "excepcion")
        elif ec == "cancelado":
            pon("llego", "Llegó al %s" % t.get("almacen"), t.get("llegada"), _junta(base, "turno cancelado"), "excepcion")
        else:
            pon("llego", "Llegó al %s" % t.get("almacen"), t.get("llegada"), base)
            if ec == "espera":
                pon("puerta", "En la puerta", None, "esperando que lo atiendan", "en_curso")
            elif ec == "atencion" and not r:
                pon("puerta", "Lo están atendiendo", t.get("llamado_en"), nombres(t.get("atendido_por")) if t.get("atendido_por") else "", "en_curso")
    if r:
        if r.get("estado") == "Cancelada":
            pon("rec", "Recepción cancelada", r.get("cancelada_en"), r.get("cancelada_motivo") or "", "excepcion")
            return lista
        n = sum(1 for l in r.get("lineas") or [] if l.get("vino"))
        pon("atendido", "Atendido", r.get("creada_en"), _junta("por " + nombres(r.get("encargado_id") or r.get("creada_por")), "%d producto%s" % (n, "" if n == 1 else "s")))
        cs = sorted([c for c in conteos or [] if c.get("estado") != "Cancelado"], key=lambda c: int(c.get("numero") or 0))
        primero = cs[0] if cs else None
        if primero and primero.get("estado") != "Por tomar":
            hecho = _conteo_hecho(primero)
            cuando = (primero.get("finalizado_en") or primero.get("cerrado_en") or primero.get("iniciado_en") or primero.get("tomado_en")) if hecho else primero.get("tomado_en")
            pon("estante", "Conteo del estante", cuando, ("por " + nombres(primero.get("asignado_a"))) if primero.get("asignado_a") else "", "hecha" if hecho else "en_curso")
        if r.get("llegada_iniciada_en"):
            pon("recibiendo", "Recibiendo del camión", r["llegada_iniciada_en"], "", "hecha" if (r.get("llegada_contada_en") or r.get("estado") == "Recibida") else "en_curso")
        if r.get("llegada_contada_en"):
            pon("contada", "Llegada contada", r["llegada_contada_en"], ("por " + nombres(r.get("llegada_contada_por"))) if r.get("llegada_contada_por") else "")
        if r.get("estado") == "Recibida":
            e = entrega or {}
            tipo = str(e.get("tipo") or "")
            det = _junta(tipo, ("%d faltante%s" % (int(e["faltantes"]), "" if int(e["faltantes"]) == 1 else "s")) if e.get("faltantes") else "",
                         ("%d de más" % int(e["sobrantes"])) if e.get("sobrantes") else "", ("confirmó " + nombres(r.get("recibida_por"))) if r.get("recibida_por") else "", e.get("nota") or "")
            pon("finalizada", "Recepción finalizada", r.get("recibida_en"), det)
            for d in docs or []:
                pon("conduce", "Conduce de devolución %s" % (d.get("folio") or "%s / %s" % (r.get("rec_id"), d.get("numero"))), d.get("creado_en"), "%d producto%s" % (len(d.get("lineas") or []), "" if len(d.get("lineas") or []) == 1 else "s"))
        if t.get("salida"):
            pon("salida", "Camión salió", t.get("salida"))
        if r.get("estado") == "Recibida":
            ee = r.get("entrada_erp") or "pendiente"
            if ee == "ligada":
                pon("erp", "Entrada en el SIC", r.get("entrada_erp_en"), _junta("entrada %s" % r.get("entrada_erp_id"), r.get("entrada_erp_base") or "", ("del " + str(r["entrada_erp_fecha"])[:10]) if r.get("entrada_erp_fecha") else "",
                                                                                 ("ligada por " + ("referencia" if r.get("entrada_erp_fuente") == "referencia" else "OC")) if r.get("entrada_erp_fuente") else ""))
            else:
                pon("erp", "Entrada en el SIC", None, _junta("pendiente", "Compras ya fue avisada" if ee == "avisada" else ""), "pendiente")
    return lista


def estado_texto(rec, turno=None, viaje=None):
    r, t, v = rec or {}, turno or {}, viaje or {}
    if r:
        return {"Recibida": "recibida", "Cancelada": "cancelada", "Llegada en curso": "recibiendo del camión", "Llegada contada": "llegada contada"}.get(r.get("estado"), "contando el estante")
    if t:
        return {"espera": "en la puerta", "atencion": "en atención", "atendido": "atendido", "rechazado": "rechazado sin OC", "cancelado": "turno cancelado"}.get(t.get("estado_cola"), t.get("estado_cola") or "")
    if v:
        return {"en_camino": "viene de camino", "llego": "llegó", "vencido": "no llegó", "cancelado": "aviso cancelado"}.get(v.get("estado"), v.get("estado") or "")
    return ""


def por_etapa(viajes, turnos, recs):
    """
    «Camiones de hoy» por etapa: en camino, en la puerta, contando el estante, recibiendo del camión, finalizadas, excepciones.
    Cada fila: {proveedor, hora, detalle, pantalla, id, almacen}. Un turno con REC se ve por su REC.
    """
    grupos = {k: [] for k, _ in ETAPAS_INICIO}
    con_rec = {r.get("turno_id") for r in recs or [] if r.get("turno_id")}
    for v in viajes or []:
        fila = {"proveedor": v.get("proveedor_nombre") or "proveedor", "hora": v.get("llegada_hora") or v.get("avisado_hora") or "", "pantalla": "oficina_viaje", "id": v["viaje_id"], "almacen": v.get("almacen")}
        if v.get("estado") == "en_camino":
            grupos["en_camino"].append(dict(fila, detalle=_junta("avisó " + (v.get("avisado_hora") or ""), ("OC " + ", ".join(str(o) for o in v["ordenes"])) if v.get("ordenes") else "sin OC avisada")))
        elif v.get("estado") in ("vencido", "cancelado"):
            grupos["excepciones"].append(dict(fila, detalle="no llegó: el aviso venció" if v["estado"] == "vencido" else "el aviso se canceló"))
    for t in turnos or []:
        if t["id"] in con_rec:
            continue
        ec = t.get("estado_cola")
        fila = {"proveedor": t.get("proveedor_nombre") or t.get("empresa_texto") or ("turno %s" % t.get("numero")), "hora": _hora(t.get("llegada")), "pantalla": "oficina_turno", "id": t["id"], "almacen": t.get("almacen")}
        if ec in ("espera", "atencion"):
            grupos["puerta"].append(dict(fila, detalle=_junta("turno %s" % t.get("numero"), "en atención" if ec == "atencion" else "en espera")))
        elif ec in ("rechazado", "cancelado"):
            grupos["excepciones"].append(dict(fila, detalle=_junta("turno %s" % t.get("numero"), "rechazado sin OC" if ec == "rechazado" else "turno cancelado")))
        elif ec == "atendido":
            grupos["finalizadas"].append(dict(fila, detalle=_junta("turno %s" % t.get("numero"), "atendido en el WMS")))
    for r in recs or []:
        e = r.get("estado")
        fila = {"proveedor": r.get("proveedor_nombre") or "proveedor", "hora": _hora(r.get("creada_en")), "pantalla": "oficina", "id": r["rec_id"], "almacen": r.get("almacen")}
        if e == "Cancelada":
            grupos["excepciones"].append(dict(fila, detalle="recepción cancelada"))
        elif e == "Recibida":
            grupos["finalizadas"].append(dict(fila, hora=_hora(r.get("recibida_en")), detalle=_junta("factura " + str(r.get("factura") or ""), "con entrada en el SIC" if r.get("entrada_erp") == "ligada" else "falta la entrada en el SIC")))
        elif e in ("Llegada en curso", "Llegada contada"):
            grupos["recibiendo"].append(dict(fila, detalle=_junta("factura " + str(r.get("factura") or ""), F.piso_rec(e))))
        else:
            grupos["contando"].append(dict(fila, detalle=_junta("factura " + str(r.get("factura") or ""), F.piso_rec(e))))
    return grupos


def es_oficina_pura(p):
    """El inicio de la oficina lo ven Compras, Contabilidad y Gerencia que no son del almacén ni ADMIN (el ADMIN lo pide con ?vista=oficina)."""
    return bool(p) and I.es_oficina(p) and p.get("rol") not in ("ALMACEN", "ADMIN") and not p.get("todas_funciones")
