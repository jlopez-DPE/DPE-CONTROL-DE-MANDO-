# -*- coding: utf-8 -*-
"""
ficha.py - La ficha de una recepción y «Para usted ahora» (corte 2, F7; navegación del 21/10). Reglas de presentación, puras.

La ficha enseña los pasos de la recepción en su orden (atención, conteo del estante, llegada del camión, salida, recuento
si hizo falta, diferencias, entrada en el ERP), cuál es el paso actual y qué botón toca. 29/10: el recuento va después de la
salida porque no frena la recepción: se hace después de recibir o al día siguiente. No decide nada del proceso: lee los estados que ya
decidieron atencion.py, existencia.py, resolucion.py y recibo.py. El inicio ordena las tareas de una persona por urgencia.

    f = pasos(rec, conteos, diferencias, llegada, turno, usuario_id, puede, ruta)
    f["pasos"]      -> [{clave, titulo, estado: hecho|actual|pendiente|bloqueado|omitido, detalle, url, boton, metodo}]
    f["actual"]     -> la clave del paso actual (None si no hay nada que hacer)
    f["principal"]  -> {texto, url, metodo} del botón grande, o None

Lo prueba turnos/banco_navegacion.py.
"""
ABIERTOS_CONTEO = ("Por tomar", "Tomado", "Iniciado")
PENDIENTES_DIF = ("Persistente", "Ajuste propuesto", "Ajuste aprobado", "En investigación", "Vencida")

# El orden de urgencia de lo que llega por aviso: el camión que espera primero, después el estante, después el papel.
PRIORIDAD = {"jornada.cierre": 1, "viaje.en_camino": 5, "turno.nuevo": 10, "llegada.lista": 11, "llegada.confirmar": 12, "salida.pendiente": 15,
             "conteo.asignar": 20, "conteo.recuento": 21, "diferencias.aviso": 25, "diferencia.decidir": 30,
             "ajuste.aprobar": 31, "ajuste.referencia": 32, "investigacion.asignada": 40, "no_esperado.autorizar": 41, "entrada.pendiente": 42,
             "llegada.confirmar_ausencia": 12, "conduce.testigo": 16, "no_esperado.retenido": 43}     # 07/11
VERBOS = {"entrada.pendiente": "Registrar la entrada en el ERP",
          "viaje.en_camino": "Preparar la llegada", "turno.nuevo": "Atender el turno", "llegada.lista": "Contar la llegada", "conteo.asignar": "Tomar el conteo",
          "conteo.recuento": "Tomar el recuento", "diferencia.decidir": "Ver la diferencia (se decide en el WMS)", "ajuste.aprobar": "Aprobar el ajuste",
          "ajuste.referencia": "Registrar la referencia del SIC", "investigacion.asignada": "Tomar la investigación",
          "no_esperado.autorizar": "Autorizar lo no esperado", "investigacion.vence": "Cerrar la investigación",
          "llegada.confirmar": "Confirmar la llegada", "salida.pendiente": "Marcar la salida del camión", "diferencias.aviso": "Ver las diferencias",
          "jornada.manana": "Ver el día", "jornada.cierre": "Resolver los turnos en espera", "etapa.en_camino": "Ver el viaje", "etapa.llego": "Ver el turno",
          "etapa.contando": "Ver la recepción", "etapa.recibiendo": "Ver la recepción", "etapa.finalizada": "Ver la recepción", "etapa.excepcion": "Ver",
          "conduce.devolucion": "Ver el conduce", "llegada.confirmar_ausencia": "Confirmar la llegada", "conduce.testigo": "Confirmar que el chofer no firmó",
          "no_esperado.retenido": "Ver lo sin OC retenido"}     # 07/11


def hora(m):
    if not m:
        return ""
    if hasattr(m, "strftime"):
        return m.strftime("%H:%M")
    return str(m)[11:16]


def corto(nombre):
    """L1 (04/11): en el piso basta el primer nombre."""
    return str(nombre or "").split(" ")[0]


ESTADO_CONTEO = {"Por tomar": "por tomar", "Tomado": "tomado", "Iniciado": "contando", "Finalizado": "terminado", "Con diferencia": "no cuadró",
                 "Recontado": "recontado", "Confirmado": "terminado", "Cancelado": "cancelado"}


def _estado_conteo(e):
    return ESTADO_CONTEO.get(str(e or ""), str(e or "").lower())


# L2 (05/11): los estados en palabras del piso, para las listas (el estado de la base no cambia)
ESTADO_REC = {"Creada": "recién creada", "Existencia pendiente": "estante por contar", "Existencia en curso": "contando el estante",
              "Existencia con diferencia": "el estante no cuadró", "Existencia cerrada": "estante contado", "Llegada en curso": "contando el camión",
              "Llegada contada": "por confirmar", "Recibida": "recibida", "Cancelada": "cancelada"}
ESTADO_DIF = {"Persistente": "por decidir", "Ajuste propuesto": "ajuste por aprobar", "Ajuste aprobado": "ajuste aprobado", "En investigación": "en investigación",
              "Vencida": "investigación vencida"}


def piso_rec(e):
    return ESTADO_REC.get(str(e or ""), str(e or "").lower())


def piso_conteo(e):
    return _estado_conteo(e)


def piso_dif(e):
    return ESTADO_DIF.get(str(e or ""), str(e or "").lower())


def _paso(clave, titulo, estado, detalle="", url=None, boton=None, metodo="get"):
    return {"clave": clave, "titulo": titulo, "estado": estado, "detalle": detalle, "url": url, "boton": boton, "metodo": metodo}


def pasos(rec, conteos, diferencias, llegada, turno, usuario_id, puede, ruta, modo="miniapp", nombres=None):
    """
    rec: la REC (estado, turno_id, encargado_id, creada_en, hora_salida); conteos: los de la REC (numero, tipo, estado, asignado_a);
    diferencias: las de la REC (estado, dif_id, descripcion); llegada: lo de recibo.ver (habilitada, bloqueo, entrega, recibida_en);
    turno: el turno (numero, salida); puede(accion) ya con el almacén; ruta(pantalla, id) -> dirección.
    """
    largos = nombres or (lambda uid: uid or "")
    nombres = lambda uid: corto(largos(uid))          # noqa: E731 — L1: el primer nombre
    llegada = llegada or {}
    t = turno or {}
    estado_rec = rec.get("estado") or ""
    cancelada = estado_rec == "Cancelada"
    lista = []

    # 1. la atención: la REC existe porque alguien atendió el turno
    quien = nombres(rec.get("encargado_id") or rec.get("creada_por"))
    detalle = " · ".join(x for x in [quien, hora(rec.get("creada_en"))] if x)
    lista.append(_paso("atencion", "Atención", "hecho", detalle, ruta("turno", rec["turno_id"]) if rec.get("turno_id") else None, "Ver el turno"))

    # 2. el conteo del estante: el primero de la cadena. 29/10: el recuento es su propio paso (5) y no frena la llegada
    cs = sorted(conteos or [], key=lambda c: c.get("numero") or 0)
    primero = cs[0] if cs else None
    rcts = cs[1:]
    if cancelada:
        lista.append(_paso("estante", "Estante", "omitido", "Cancelada"))
    elif not primero:
        lista.append(_paso("estante", "Estante", "pendiente", "Todavía no"))
    elif primero.get("estado") == "Cancelado":
        lista.append(_paso("estante", "Estante", "omitido", "Cancelado", ruta("conteo", primero["conteo_id"]), "Ver el conteo"))
    elif primero.get("estado") in ABIERTOS_CONTEO:
        mio = (primero.get("asignado_a") or "") == usuario_id
        tiene = nombres(primero.get("asignado_a")) if primero.get("asignado_a") else ""
        det = _estado_conteo(primero.get("estado")).capitalize()
        if mio:
            det += " · usted"
        elif tiene:
            det += " · lo tiene " + tiene
        if primero.get("heredado_de"):
            det += " · contado antes de llegar"
        if primero["estado"] == "Por tomar" and puede("contar"):
            boton = "Tomar el conteo"
        elif primero["estado"] == "Tomado" and mio:
            boton = "Iniciar el conteo"
        elif primero["estado"] == "Iniciado" and mio:
            boton = "Continuar el conteo"
        else:
            boton = "Ver el conteo"
        lista.append(_paso("estante", "Estante", "actual", det, ruta("conteo", primero["conteo_id"]), boton))
    else:
        det = "Cuadró"
        if rcts or primero.get("estado") in ("Con diferencia", "Recontado"):
            det = "No cuadró: hay recuento"
        if primero.get("heredado_de"):
            det += " · contado antes de llegar"
        lista.append(_paso("estante", "Estante", "hecho", det, ruta("conteo", primero["conteo_id"]), "Ver el conteo"))
    estante_hecho = lista[-1]["estado"] == "hecho"

    # 3. la llegada del camión: espera al conteo del estante, no al recuento. Etapa 5: el equipo cuenta (3) y un encargado confirma (4).
    contada = estado_rec == "Llegada contada"
    quien_conto = nombres(rec.get("llegada_contada_por")) if rec.get("llegada_contada_por") else ""
    if cancelada:
        lista.append(_paso("camion", "Camión", "omitido", "Cancelada"))
    elif estado_rec == "Recibida":
        det = " · ".join(x for x in ["Contado", quien_conto, hora(rec.get("llegada_contada_en") or rec.get("recibida_en"))] if x)
        lista.append(_paso("camion", "Camión", "hecho", det, ruta("llegada", rec["rec_id"]), "Ver lo recibido"))
    elif contada:
        det = " · ".join(x for x in ["Contado", quien_conto, hora(rec.get("llegada_contada_en"))] if x)
        lista.append(_paso("camion", "Camión", "hecho", det, ruta("llegada", rec["rec_id"]), "Ver lo contado"))
    elif estado_rec == "Llegada en curso":
        lista.append(_paso("camion", "Camión", "actual", "Contando", ruta("llegada", rec["rec_id"]), "Continuar la llegada" if puede("llegada") else "Ver la llegada"))
    elif llegada.get("habilitada"):
        lista.append(_paso("camion", "Camión", "actual", "Listo para contar", ruta("llegada", rec["rec_id"]), "Contar la llegada" if puede("llegada") else "Ver la llegada"))
    else:
        lista.append(_paso("camion", "Camión", "bloqueado", llegada.get("bloqueo") or "Después del estante", ruta("llegada", rec["rec_id"]), None))

    # 4 (etapa 5). la confirmación del encargado: esperado contra recibido, con el conteo cerrado
    if cancelada:
        lista.append(_paso("confirmacion", "Confirmación", "omitido", "Cancelada"))
    elif estado_rec == "Recibida":
        ent = llegada.get("entrega") or {}
        quien = nombres(rec.get("recibida_por")) if rec.get("recibida_por") else ""
        det = " · ".join(x for x in [("entrega " + str(ent.get("tipo"))) if ent.get("tipo") else "Recibida", quien, hora(rec.get("recibida_en") or ent.get("confirmada_en"))] if x)
        lista.append(_paso("confirmacion", "Confirmación", "hecho", det))
    elif contada:
        if puede("confirmar_llegada"):
            lista.append(_paso("confirmacion", "Confirmación", "actual", "Revise lo contado y confirme", ruta("llegada", rec["rec_id"]), "Confirmar la llegada"))
        else:
            lista.append(_paso("confirmacion", "Confirmación", "actual", "La confirma un encargado"))
    else:
        lista.append(_paso("confirmacion", "Confirmación", "pendiente", "Después de contar"))

    # 4. la salida del camión
    salida = t.get("salida") or rec.get("hora_salida")
    if cancelada:
        lista.append(_paso("salida", "Salida", "omitido", "Cancelada"))
    elif salida:
        lista.append(_paso("salida", "Salida", "hecho", "Salió a las " + hora(salida)))
    elif estado_rec == "Recibida":
        if puede("camion_salio") and modo == "miniapp" and rec.get("turno_id"):      # etapa 5: solo los encargados (o el chofer con su QR)
            lista.append(_paso("salida", "Salida", "actual", "En el patio", ruta("turno_salida", rec["turno_id"]), "Camión salió", "post"))
        else:
            lista.append(_paso("salida", "Salida", "actual", "En el patio: la marca el chofer con el QR o un encargado"))
    else:
        lista.append(_paso("salida", "Salida", "pendiente", "Después de recibir"))

    # 5. el recuento (29/10): nace si el conteo del estante no cuadró; lo hace otra persona, después de recibir o al día siguiente
    ds = [d for d in (diferencias or []) if d.get("estado") != "Menor"]
    rct = rcts[-1] if rcts else None
    recibida = estado_rec == "Recibida" or bool(salida)
    if cancelada:
        lista.append(_paso("recuento", "Recuento", "omitido", "Cancelada"))
    elif not estante_hecho:
        lista.append(_paso("recuento", "Recuento", "pendiente", "Solo si el estante no cuadra"))
    elif not rct:
        lista.append(_paso("recuento", "Recuento", "omitido", "No hizo falta"))
    elif rct.get("estado") == "Cancelado":
        lista.append(_paso("recuento", "Recuento", "omitido", "Recuento cancelado", ruta("conteo", rct["conteo_id"]), "Ver el recuento"))
    elif rct.get("estado") in ABIERTOS_CONTEO:
        mio = (rct.get("asignado_a") or "") == usuario_id
        tiene = nombres(rct.get("asignado_a")) if rct.get("asignado_a") else ""
        partes = [_estado_conteo(rct.get("estado")).capitalize()]
        if mio:
            partes.append("usted")
        elif tiene:
            partes.append("lo tiene " + tiene)
        if len(rcts) > 1:
            partes.append("%d recuentos" % len(rcts))
        if not recibida:
            partes.append("no frena la llegada")
        if rct["estado"] == "Por tomar" and puede("recontar"):
            boton = "Tomar el recuento"
        elif rct["estado"] == "Tomado" and mio:
            boton = "Iniciar el recuento"
        elif rct["estado"] == "Iniciado" and mio:
            boton = "Continuar el recuento"
        else:
            boton = "Ver el recuento"
        lista.append(_paso("recuento", "Recuento", "actual", " · ".join(partes), ruta("conteo", rct["conteo_id"]), boton))
    else:
        quien = nombres(rct.get("contado_por")) if rct.get("contado_por") else ""
        det = " · ".join(x for x in [_estado_conteo(rct.get("estado")).capitalize(), quien] if x)
        det += (" · %d con diferencia" % len(ds)) if ds else " · cuadró"
        if len(rcts) > 1:
            det += " · %d recuentos" % len(rcts)
        lista.append(_paso("recuento", "Recuento", "hecho", det, ruta("conteo", rct["conteo_id"]), "Ver el recuento"))
    recuento_abierto = lista[-1]["estado"] == "actual"

    # 6. las diferencias que quedaron después del recuento (se deciden en el WMS, C5)
    pend = [d for d in ds if d.get("estado") in PENDIENTES_DIF]
    if cancelada:
        lista.append(_paso("diferencias", "Diferencias", "omitido", "Cancelada"))
    elif not ds:
        if estante_hecho and not recuento_abierto:
            lista.append(_paso("diferencias", "Diferencias", "omitido", "Sin diferencias"))
        else:
            lista.append(_paso("diferencias", "Diferencias", "pendiente", "Se ven al terminar el recuento" if estante_hecho else "Se ven al terminar el estante"))
    elif pend:
        d0 = pend[0]
        det = "%d por resolver · %s" % (len(pend), d0.get("descripcion") or d0.get("master_id") or "")
        if len(pend) == 1:
            det = "1 por resolver · %s · %s" % (d0.get("descripcion") or d0.get("master_id") or "", str(d0.get("estado") or "").lower())
        boton = "Ver la diferencia"          # C5: se decide en el WMS
        lista.append(_paso("diferencias", "Diferencias", "actual", det, ruta("diferencia", d0["dif_id"]), boton))
    else:
        lista.append(_paso("diferencias", "Diferencias", "hecho", "%d resuelta%s" % (len(ds), "" if len(ds) == 1 else "s"), ruta("diferencia", ds[0]["dif_id"]), "Ver las diferencias"))

    # 7. la entrada en el ERP (corte 3, C4): Compras la registra en el SIC con el id de la REC en Referencia; el servicio la liga
    ent = rec.get("entrada_erp") or "pendiente"
    if cancelada:
        lista.append(_paso("erp", "Entrada en el SIC", "omitido", "Cancelada"))
    elif ent == "ligada":
        det = "Registrada · entrada %s%s por %s · %s" % (rec.get("entrada_erp_id") or "", (" (%s)" % rec["entrada_erp_base"]) if rec.get("entrada_erp_base") else "",
                                                         "referencia" if rec.get("entrada_erp_fuente") == "referencia" else "OC", hora(rec.get("entrada_erp_en")))
        lista.append(_paso("erp", "Entrada en el SIC", "hecho", det))
    elif estado_rec == "Recibida":
        det = "Compras la registra con %s en Referencia" % rec["rec_id"]
        if ent == "avisada":      # la tarea ya es de Compras: el paso es el actual (para el almacén sigue siendo informativo)
            det += " · Compras avisada el " + hora(rec.get("entrada_avisada_en"))
        lista.append(_paso("erp", "Entrada en el SIC", "actual" if ent == "avisada" else "pendiente", det))
    else:
        lista.append(_paso("erp", "Entrada en el SIC", "pendiente", "Después de recibir"))

    actual = next((p for p in lista if p["estado"] == "actual"), None)
    principal = {"texto": actual["boton"], "url": actual["url"], "metodo": actual["metodo"]} if actual and actual.get("boton") and actual.get("url") else None
    hechos = [p for p in lista if p["estado"] == "hecho"]
    faltan = [p for p in lista if p["estado"] in ("pendiente", "bloqueado")]
    return {"pasos": lista, "actual": actual["clave"] if actual else None, "principal": principal, "cancelada": cancelada,
            "hechos": hechos, "faltan": faltan, "paso_actual": actual}


# ── «Para usted ahora» ─────────────────────────────────────────────────────
def tarea(verbo, contexto, url, tipo="", desde=None, rango=1, clave=None):
    """rango 0 = lo que la persona tiene a medias; 1 = lo que le pide un aviso; 2 = lo demás."""
    return {"verbo": verbo, "contexto": contexto, "url": url, "tipo": tipo, "desde": desde, "rango": rango,
            "prioridad": PRIORIDAD.get(tipo, 90), "clave": clave or (tipo, url)}


def ordenar_tareas(tareas):
    """Por urgencia: primero lo que tengo a medias, después por la prioridad del tipo y lo más viejo antes. Sin repetir la misma cosa."""
    vistas, limpias = {}, []
    for t in tareas:
        k = t.get("clave")
        if k in vistas:
            if t["rango"] < vistas[k]["rango"]:
                limpias[limpias.index(vistas[k])] = t
                vistas[k] = t
            continue
        vistas[k] = t
        limpias.append(t)
    return sorted(limpias, key=lambda t: (t["rango"], t["prioridad"], _clave_tiempo(t.get("desde"))))


def _clave_tiempo(m):
    if not m:
        return "9999"
    return m.isoformat() if hasattr(m, "isoformat") else str(m)


def hace(desde, ahora):
    """«hace 5 min», «hace 2 h», «ayer», «el 19/10»: lo que lleva esperando una tarea."""
    if not desde or not hasattr(desde, "year"):
        return ""
    try:
        seg = (ahora - desde).total_seconds()
    except TypeError:
        return ""
    if seg < 60:
        return "ahora mismo"
    if seg < 3600:
        return "hace %d min" % int(seg // 60)
    if seg < 86400 and desde.date() == ahora.date():
        return "hace %d h" % int(seg // 3600)
    if (ahora.date() - desde.date()).days == 1:
        return "ayer"
    return "el %s" % desde.strftime("%d/%m")


def verbo_de(tipo):
    return VERBOS.get(tipo, "Ver")


def sin_etiquetas(html):
    import re
    return re.sub(r"<[^>]+>", "", str(html or "")).replace("&amp;", "&").strip()
