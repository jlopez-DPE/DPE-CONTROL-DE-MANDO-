# -*- coding: utf-8 -*-
"""
correos.py - Los correos a Compras y Contabilidad (etapa 5, E3). Reglas puras: arman el asunto, el texto y el HTML.

    llego(turno, almacen, ocs, empresa)                               al llegar el camión: foto de la factura (adjunta), OC, chofer y placa
    finalizada(rec, lineas, entrega, turno, confirmo, ocs, docs, empresa)   al finalizar: la REC con el texto para Compras, factura, OC, horas,
                                                                     quién confirmó, por producto esperado/recibido/averiado con el RD$ de lo
                                                                     faltante y lo averiado a precio de la OC, los no esperados, lo que llegó
                                                                     de más y qué se decidió; las fotos y el conduce van adjuntos

Devuelven {"asunto", "texto", "html"}. Los adjuntos los arma recibo.py (fotos del turno y de la REC, el conduce en PDF).
En desarrollo los correos se escriben a archivo (salidas.SalidaDesarrollo); en producción salen por n8n.
"""
import html as H

ESTILO = "font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1b2430"


def _e(v):
    return H.escape(str("" if v is None else v))


def _g(v):
    try:
        return "{:g}".format(float(v or 0))
    except (TypeError, ValueError):
        return str(v or "")


def _rd(v):
    return "RD$ {:,.2f}".format(float(v or 0))


def _hhmm(v):
    if hasattr(v, "strftime"):
        return v.strftime("%H:%M")
    return str(v or "")[11:16]


def _ddmm(v):
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m/%Y")
    return str(v or "")[:10]


def llego(turno, almacen, ocs=(), empresa=None):
    t = turno or {}
    prov = t.get("proveedor_nombre") or t.get("empresa_texto") or "proveedor"
    asunto = "Recepción · %s llegó al %s" % (prov, almacen)
    partes = ["turno %s" % t.get("numero"), "llegó " + _hhmm(t.get("llegada")), ("factura " + str(t["factura"])) if t.get("factura") else "",
              ("OC " + ", ".join(str(o) for o in ocs)) if ocs else "sin OC avisada", "chofer %s" % (t.get("chofer") or ""), "placa %s" % (t.get("placa") or t.get("placa_motivo_texto") or t.get("placa_motivo") or "sin placa")]
    texto = "%s llegó al %s · " % (prov, almacen) + " · ".join(p for p in partes if p)
    html_ = ("<div style='%s'><h2 style='color:#0b3d91;margin:0 0 6px'>%s llegó al %s</h2>"
             "<p>Turno <b>%s</b> · llegó a las <b>%s</b>%s.</p>"
             "<p>OC: <b>%s</b><br>Chofer: %s · placa: %s</p>"
             "<p style='color:#666;font-size:12px'>La foto de la factura va adjunta. Lo manda el servicio de recepción%s.</p></div>"
             % (ESTILO, _e(prov), _e(almacen), _e(t.get("numero")), _hhmm(t.get("llegada")), (" · factura <b>%s</b>" % _e(t["factura"])) if t.get("factura") else "",
                _e(", ".join(str(o) for o in ocs)) if ocs else "sin OC avisada", _e(t.get("chofer")), _e(t.get("placa") or t.get("placa_motivo_texto") or t.get("placa_motivo") or "sin placa"),
                (" de " + _e((empresa or {}).get("nombre"))) if (empresa or {}).get("nombre") else ""))
    return {"asunto": asunto, "texto": texto, "html": html_}


def finalizada(rec, lineas, entrega, turno=None, confirmo="", ocs=(), docs=(), empresa=None, sigue=()):
    """
    rec: la REC (rec_id, proveedor_nombre, factura, almacen, recibida_en, chofer, placa); lineas: las que vinieron, con esperado, recibido,
    averiado, sobrante, sobrante_tipo, no_esperado, autorizacion, costo_oc; entrega: {tipo, faltantes, sobrantes, nota}; turno: {numero,
    llegada, salida}; docs: [{tipo, numero, nombre}] (el conduce en PDF, si lo hubo); sigue: [{orden, rec_id, turno}] las otras REC
    abiertas con la misma OC (04/11: dos camiones a la vez; lo que faltó puede venir en el otro).
    """
    r = rec or {}
    t = turno or {}
    ent = entrega or {}
    prov = r.get("proveedor_nombre") or "proveedor"
    tipo = str(ent.get("tipo") or "completa")
    asunto = "Recepción · %s · recepción finalizada (%s) · %s" % (prov, tipo, r.get("rec_id") or "")
    falt_rd = aver_rd = 0.0
    sin_precio = False
    filas = []
    for l in lineas or []:
        esperado, recibido, averiado = float(l.get("esperado") or 0), l.get("recibido"), float(l.get("averiado") or 0)
        recibido_n = float(recibido or 0) if recibido is not None else None
        costo = l.get("costo_oc")
        falta = max(0.0, esperado - (recibido_n or 0.0)) if (recibido_n is not None and not l.get("no_esperado")) else 0.0
        if costo is None and (falta > 0 or averiado > 0):
            sin_precio = True
        f_rd = falta * float(costo) if (costo is not None) else None
        a_rd = averiado * float(costo) if (costo is not None) else None
        falt_rd += f_rd or 0.0
        aver_rd += a_rd or 0.0
        filas.append({"descripcion": l.get("descripcion") or l.get("master_id"), "master_id": l.get("master_id"), "umb": l.get("umb") or "", "esperado": esperado,
                      "recibido": recibido_n, "averiado": averiado, "falta": falta, "falta_rd": f_rd, "averiado_rd": a_rd, "costo": costo,
                      "no_esperado": bool(l.get("no_esperado")), "autorizacion": l.get("autorizacion") or "", "sobrante": float(l.get("sobrante") or 0), "sobrante_tipo": l.get("sobrante_tipo") or ""})
    texto = ["%s · recepción finalizada: %s" % (prov, tipo), "REC %s · factura %s · OC %s" % (r.get("rec_id"), r.get("factura") or "", ", ".join(str(o) for o in ocs) or "—"),
             "Compras: al registrar la entrada en el SIC, ponga %s en Referencia." % r.get("rec_id"),
             "llegó %s · salió %s · confirmó %s" % (_hhmm(t.get("llegada")), _hhmm(t.get("salida")) or "—", confirmo or "")]
    if falt_rd or aver_rd:
        texto.append("faltante %s · averiado %s (a precio de la OC)" % (_rd(falt_rd), _rd(aver_rd)))
    sigue_txt = ["La OC %s sigue abierta en la %s%s: lo que faltó puede venir en ese camión." % (s.get("orden"), s.get("rec_id"), (" (turno %s)" % s["turno"]) if s.get("turno") not in (None, "") else "")
                 for s in sigue or ()]
    texto += sigue_txt
    firma = ("El chofer se negó a firmar · testigo: %s" % (ent.get("testigo_nombre") or ent.get("testigo_id") or "")) if ent.get("sin_firma") else ""   # 07/11
    if firma:
        texto.append(firma)
    cab = "<tr style='background:#e8eef9'><th>Producto</th><th>Esperado</th><th>Recibido</th><th>Averiado</th><th>Falta</th><th>RD$ faltante</th><th>RD$ averiado</th><th>Nota</th></tr>"
    cuerpo = []
    for f in filas:
        nota = []
        if f["no_esperado"]:
            nota.append("no esperado · " + f["autorizacion"])
        if f["sobrante"]:
            nota.append("+%s %s" % (_g(f["sobrante"]), {"bonificacion": "bonificación (entró)", "devuelto": "no recibido (volvió en el camión)"}.get(f["sobrante_tipo"], "retenido")))
        cuerpo.append("<tr><td>%s <span style='color:#666'>#%s</span></td><td align='right'>%s</td><td align='right'>%s</td><td align='right'>%s</td><td align='right'>%s</td><td align='right'>%s</td><td align='right'>%s</td><td>%s</td></tr>"
                      % (_e(f["descripcion"]), _e(f["master_id"]), _g(f["esperado"]) if not f["no_esperado"] else "—", _g(f["recibido"]) if f["recibido"] is not None else "—",
                         _g(f["averiado"]) if f["averiado"] else "", _g(f["falta"]) if f["falta"] else "", _rd(f["falta_rd"]) if f["falta_rd"] else ("sin precio" if (f["falta"] and f["costo"] is None) else ""),
                         _rd(f["averiado_rd"]) if f["averiado_rd"] else ("sin precio" if (f["averiado"] and f["costo"] is None) else ""), _e(" · ".join(nota))))
    html_ = ("<div style='%s'><h2 style='color:#0b3d91;margin:0 0 6px'>%s · recepción finalizada: %s</h2>"
             "<p style='background:#fff3d6;border:1px solid #c98c00;border-radius:8px;padding:8px 10px'><b>Compras:</b> al registrar la entrada en el SIC, ponga <b style='font-family:Consolas,monospace'>%s</b> en Referencia.</p>"
             "<p>Factura <b>%s</b> · OC <b>%s</b> · turno %s<br>Llegó <b>%s</b> · salió <b>%s</b> · confirmó la llegada <b>%s</b>%s</p>"
             "<table style='border-collapse:collapse;font-size:12px' border='1' cellpadding='4'>%s%s</table>"
             "<p><b>Faltante a precio de la OC: %s</b> · <b>averiado: %s</b>%s</p>%s"
             "%s<p style='color:#666;font-size:12px'>Adjuntos: la factura, el conduce firmado y las averías (fotos)%s. Lo manda el servicio de recepción%s.</p></div>"
             % (ESTILO, _e(prov), _e(tipo), _e(r.get("rec_id")), _e(r.get("factura")), _e(", ".join(str(o) for o in ocs)) or "—", _e(t.get("numero") or "—"),
                _hhmm(t.get("llegada")) or "—", _hhmm(t.get("salida")) or "—", _e(confirmo), (" · nota: " + _e(ent.get("nota"))) if ent.get("nota") else "",
                cab, "".join(cuerpo), _rd(falt_rd), _rd(aver_rd), " · <i>hay productos sin precio en la OC</i>" if sin_precio else "",
                "".join("<p style='background:#e8eef9;border-radius:8px;padding:6px 10px' data-sigue>%s</p>" % _e(x) for x in sigue_txt)
                + ("<p style='background:#fde8e8;border:1px solid #b42318;border-radius:8px;padding:6px 10px' data-sin-firma><b>%s</b></p>" % _e(firma) if firma else ""),
                ("<p>Conduce de devolución: %s.</p>" % _e(", ".join(d.get("nombre") or "" for d in docs))) if docs else "",
                " y el conduce de devolución en PDF" if docs else "", (" de " + _e((empresa or {}).get("nombre"))) if (empresa or {}).get("nombre") else ""))
    return {"asunto": asunto, "texto": "\n".join(texto), "html": html_, "faltante_rd": round(falt_rd, 2), "averiado_rd": round(aver_rd, 2), "sin_precio": sin_precio}
