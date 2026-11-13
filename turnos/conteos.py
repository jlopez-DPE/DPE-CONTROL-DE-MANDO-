# -*- coding: utf-8 -*-
"""
conteos.py - Las reglas del conteo de existencia y de los recuentos, sin base ni red (corte 2, F3; plan 3.2).

    transicion(conteo, accion, usuario_id, ...)   Por tomar → Tomado → Iniciado → Finalizado | Con diferencia; soltar; cancelar
    capturar(formulario, lineas, presentaciones)  lo que tecleó el encargado, a ciegas, por master y presentaciones
    evaluar(lineas, umbral)                       físico − foto, × costo: cerrada, menor (≤ umbral) o a_recontar
    textos de los avisos y los datos de cada copia (conteo.foto_sic, conteo.capturado, rct.crear)

El umbral y los demás parámetros vienen de turnos/parametros/conteos.json. El proceso (quién, cuándo, la base,
el SIC y los avisos) está en existencia.py.
"""
import html
import json
import re

ESTADOS_PROVISIONAL = ("Por tomar", "Tomado", "Iniciado", "Finalizado", "Confirmado", "Cancelado")   # C3: el provisional, sin evaluar
ESTADOS = ("Por tomar", "Tomado", "Iniciado", "Finalizado", "Con diferencia", "Recontado", "Cerrado con ajuste", "En investigación", "Cerrado", "Cancelado")
ABIERTOS = ("Por tomar", "Tomado", "Iniciado")
ESTADOS_LINEA = ("sin_contar", "contada", "cerrada", "menor", "a_recontar", "persistente", "ajuste", "investigacion")
TOLERANCIA = 0.0001
MAX_REENVIOS = 3                                   # el mismo tope que cerrarConRecuento del WMS
RE_CODIGO = re.compile(r"^[A-Za-z0-9]{1,20}$")


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _r4(v):
    return round(float(v) + 0.0, 4)


def _hhmm(iso):
    return str(iso or "")[11:16]


def _rd(v):
    return "{:,.0f}".format(abs(float(v or 0)))


# ── transiciones (plan 3.2) ───────────────────────────────────────────────────
def transicion(conteo, accion, usuario_id, es_admin=False, padre_contado_por=None, misma_persona_ok=False, nombre_dueno=""):
    """(ok, nuevo_estado, error) sobre rec.conteo.estado. El recuento no lo toma quien contó (salvo el parámetro de desarrollo)."""
    e = str(conteo.get("estado") or "")
    dueno = str(conteo.get("asignado_a") or "")
    mio = dueno != "" and dueno == str(usuario_id)
    quien = nombre_dueno or dueno or "otro usuario"
    if accion == "tomar":
        if e == "Tomado" and mio:
            return True, "Tomado", ""
        if e == "Tomado":
            return False, e, "Ya lo tomó %s." % quien
        if e != "Por tomar":
            return False, e, "El conteo ya no está por tomar (%s)." % e
        if conteo.get("tipo") == "recuento" and padre_contado_por and str(padre_contado_por) == str(usuario_id) and not misma_persona_ok:
            return False, e, "El recuento lo hace otra persona: este conteo lo hizo usted."
        return True, "Tomado", ""
    if accion == "soltar":
        if e != "Tomado":
            return False, e, "Solo se suelta un conteo tomado y sin iniciar (está %s)." % e
        return (True, "Por tomar", "") if (mio or es_admin) else (False, e, "Solo quien lo tomó, o un ADMIN, puede soltarlo.")
    if accion == "iniciar":
        if e == "Iniciado" and mio:
            return True, "Iniciado", ""
        if e != "Tomado":
            return False, e, "Primero hay que tomar el conteo." if e == "Por tomar" else "El conteo ya no se puede iniciar (%s)." % e
        return (True, "Iniciado", "") if mio else (False, e, "Este conteo lo tiene %s." % quien)
    if accion in ("guardar", "finalizar"):
        if e != "Iniciado":
            return False, e, "El conteo no está iniciado (%s)." % e
        return (True, e, "") if mio else (False, e, "Este conteo lo tiene %s." % quien)
    if accion == "cancelar":
        if e in ("Cancelado", "Cerrado", "Recontado"):
            return False, e, "El conteo ya está %s." % e.lower()
        return (True, "Cancelado", "") if es_admin else (False, e, "Un conteo solo lo cancela un ADMIN.")
    return False, e, "Acción desconocida: %s" % accion


def estado_wms(estado, con_recuento=False):
    """El Estado del Header del WMS que corresponde a cada estado del conteo (lo que hoy escribe el propio WMS)."""
    return {"Por tomar": "Abierto", "Tomado": "Abierto", "Iniciado": "Conteo Iniciado", "Finalizado": "Finalizado", "Con diferencia": "Cerrado",
            "Recontado": "Cerrado", "Cerrado con ajuste": "Cerrado con Ajuste", "En investigación": "Finalizado", "Cerrado": "Cerrado con Ajuste",
            "Cancelado": "Cancelado"}.get(estado, "Abierto")


# ── la captura a ciegas ───────────────────────────────────────────────────────
def presentaciones_de(master, familia):
    """[{articulo_id, factor, descripcion, umb}]: el master (factor 1) y sus presentaciones del catálogo."""
    base = [{"articulo_id": master, "factor": 1.0, "descripcion": "", "umb": ""}]
    for d in familia or []:
        if str(d.get("articulo_id")) != master:
            base.append({"articulo_id": str(d["articulo_id"]), "factor": _num(d.get("factor")) or 1.0, "descripcion": d.get("descripcion") or "", "umb": d.get("umb") or ""})
    return base


def total_convertido(presentaciones):
    return _r4(sum(_num(p.get("cantidad")) * (_num(p.get("factor")) or 1.0) for p in presentaciones or []))


def capturar(formulario, lineas, presentaciones):
    """
    Lee lo tecleado: c_<master> (en la unidad del master) y p_<master>_<articulo> por presentación. Un campo vacío es
    «no tecleado»; un 0 es un conteo de cero. Devuelve {capturas: {master: {presentaciones, fisico_total}}, errores, sin_tocar}.
    """
    capturas, errores, sin_tocar = {}, [], []
    for l in lineas:
        m = str(l["master_id"])
        lista, tocada = [], False
        for p in presentaciones.get(m) or presentaciones_de(m, []):
            aid = str(p["articulo_id"])
            campo = "c_" + m if aid == m else "p_%s_%s" % (m, aid)
            crudo = str((formulario.get(campo) if formulario is not None else None) or "").strip().replace(",", ".")
            if crudo == "":
                lista.append({"articulo_id": aid, "factor": _num(p.get("factor")) or 1.0, "cantidad": None})
                continue
            try:
                cant = float(crudo)
            except ValueError:
                errores.append("%s: «%s» no es una cantidad." % (l.get("descripcion") or m, crudo))
                continue
            if cant < 0:
                errores.append("%s: la cantidad no puede ser negativa." % (l.get("descripcion") or m))
                continue
            tocada = True
            lista.append({"articulo_id": aid, "factor": _num(p.get("factor")) or 1.0, "cantidad": _r4(cant)})
        if tocada:
            capturas[m] = {"presentaciones": lista, "fisico_total": total_convertido([x for x in lista if x["cantidad"] is not None])}
        else:
            sin_tocar.append(m)
    return {"capturas": capturas, "errores": errores, "sin_tocar": sin_tocar}


# ── la evaluación al finalizar ────────────────────────────────────────────────
def evaluar(lineas, umbral_rd):
    """
    Por línea: teórico = foto + lo recibido por REC sin entrada en el SIC (29/10: está en el estante y el SIC no lo sabe);
    diferencia = físico − teórico, impacto = diferencia × costo. cerrada si no hay diferencia; menor si |impacto| ≤ umbral
    (se cierra sola); a_recontar si pasa del umbral. Devuelve (evaluadas, resumen).
    """
    evaluadas, res = [], {"lineas": 0, "cerradas": 0, "menores": 0, "mayores": 0, "rd_menores": 0.0, "rd_mayores": 0.0}
    for l in lineas:
        fisico, foto = l.get("fisico_total"), l.get("stock_foto")
        if fisico is None or foto is None:
            continue
        teorico = _r4(_num(foto) + _num(l.get("recibido_sin_sic")))
        l = dict(l, teorico=teorico)
        dif = _r4(_num(fisico) - teorico)
        imp = _r4(dif * _num(l.get("costo_foto")))
        if abs(dif) <= TOLERANCIA:
            est = "cerrada"
            res["cerradas"] += 1
        elif abs(imp) <= float(umbral_rd):
            est = "menor"
            res["menores"] += 1
            res["rd_menores"] += abs(imp)
        else:
            est = "a_recontar"
            res["mayores"] += 1
            res["rd_mayores"] += abs(imp)
        res["lineas"] += 1
        evaluadas.append(dict(l, diferencia=dif, impacto_rd=imp, estado_linea=est))
    res["rd_menores"], res["rd_mayores"] = _r4(res["rd_menores"]), _r4(res["rd_mayores"])
    return evaluadas, res


def detalle_sin_sic(linea):
    """La lista [{rec_id, cantidad, fecha}] guardada con la foto (JSON), o []."""
    crudo = linea.get("sin_sic_detalle") if isinstance(linea, dict) else None
    if not crudo:
        return []
    try:
        d = json.loads(crudo) if isinstance(crudo, str) else crudo
    except ValueError:
        return []
    return d if isinstance(d, list) else []


def texto_sin_sic(detalle):
    """«REC-… · 100 el 29/10 · sin entrada en el SIC; …»: el detalle para la evidencia (la pestaña del WMS y la ficha)."""
    partes = []
    for d in detalle or []:
        f = str(d.get("fecha") or "")
        partes.append("%s · %s el %s · sin entrada en el SIC" % (d.get("rec_id") or "", "{:g}".format(_num(d.get("cantidad"))), (f[8:10] + "/" + f[5:7]) if len(f) >= 10 else "?"))
    return "; ".join(partes)


def motivo_menores(resumen):
    if not resumen.get("menores"):
        return ""
    return "Diferencias menores (%d renglones) cerradas sin ajuste" % resumen["menores"]


def motivo_reenvio(numero_recuento, resumen):
    """29/10: sin el monto (el piso ve renglones y cantidades; el RD$ vive en WMS_Diferencias) y sin frenar la llegada."""
    return "Reenvío %d/%d: %d renglones con diferencia relevante, a recuento (no frena la llegada)" % (numero_recuento, MAX_REENVIOS, resumen["mayores"])


def resultado_finalizar(conteo, resumen):
    """Qué pasa con el conteo y con la REC al finalizar; el texto que ve el encargado."""
    es_recuento = conteo.get("tipo") == "recuento"
    if resumen["mayores"] == 0:
        return {"conteo": "Finalizado", "rec": "Existencia cerrada", "recuento": False, "persistentes": False,
                "texto": "Conteo finalizado. %d renglones cuadraron%s." % (resumen["cerradas"], (" y %d diferencias menores se cerraron solas" % resumen["menores"]) if resumen["menores"] else "")}
    if es_recuento:
        return {"conteo": "Finalizado", "rec": "Existencia con diferencia", "recuento": False, "persistentes": True,
                "texto": "Recuento finalizado: %d renglones siguen con diferencia. Se deciden en el WMS (Recepción → Diferencias)." % resumen["mayores"]}
    return {"conteo": "Con diferencia", "rec": "Existencia con diferencia", "recuento": True, "persistentes": False,
            "texto": "%d renglones con diferencia relevante: recuento asignado al equipo (otra persona), sin frenar la llegada.%s"
                     % (resumen["mayores"], (" %d diferencias menores se cerraron solas." % resumen["menores"]) if resumen["menores"] else "")}


# ── corte 3, C3: el conteo provisional ───────────────────────────────────────
def lineas_provisional(viaje, lineas_oc=None):
    """
    Las líneas del conteo provisional: un renglón por master de las OC del viaje, desde las líneas de OC del SIC
    (lineas_desde_sql) si las hay; si no, desde los productos que el WMS mandó en `esperadas` (viaje_oc.productos).
    Devuelve [{master_id, detalle_id: None, linea_id: None, orden, descripcion, umb}] en el orden de las OC.
    """
    ordenes = [str(o.get("orden_id")) for o in (viaje.get("ocs") or [])]
    salida, vistos = [], set()

    def poner(master, descripcion, umb):
        m = str(master or "").strip()
        if not m or m in vistos or not RE_CODIGO.match(m):
            return
        vistos.add(m)
        salida.append({"master_id": m, "detalle_id": None, "linea_id": None, "orden": len(salida) + 1, "descripcion": str(descripcion or m)[:200], "umb": str(umb or "")[:40]})

    for l in lineas_oc or []:
        if str(l.get("orden")) in ordenes:
            poner(l.get("masterId") or l.get("articuloId"), l.get("masterNombre") or l.get("descripcion"), l.get("umb"))
    if not salida:
        for o in viaje.get("ocs") or []:
            pr = o.get("productos")
            pr = pr.get("productos") if isinstance(pr, dict) else pr
            for x in pr or []:
                poner(x.get("master") or x.get("articulo"), x.get("nombre"), x.get("umb"))
    return salida


def comparar_stock(lineas_provisional, fotos_frescas):
    """
    La comprobación de C3: por cada línea del provisional con foto, el stock de ahora contra el de la foto.
    Devuelve (igual, cambiadas: [{master_id, foto, ahora}]). Una línea sin foto fresca (ya no está en la REC) no se compara.
    """
    cambiadas = []
    for l in lineas_provisional or []:
        m = str(l.get("master_id"))
        if l.get("foto_en") is None or m not in (fotos_frescas or {}):
            continue
        ahora = _num(fotos_frescas[m].get("stock"))
        if abs(ahora - _num(l.get("stock_foto"))) > TOLERANCIA:
            cambiadas.append({"master_id": m, "foto": _num(l.get("stock_foto")), "ahora": ahora})
    return (not cambiadas), cambiadas


def texto_provisional(conteo, n_lineas):
    return "<b>Conteo provisional</b> · %s · %s · %d productos · viene de camino\n%s" % (html.escape(str(conteo["almacen"])), html.escape(str(conteo.get("proveedor_nombre") or "")),
                                                                                       n_lineas, html.escape(str(conteo["conteo_id"])))


def motivo_descarte(cambiadas=None, razon=""):
    if cambiadas:
        return "stock cambió: " + "; ".join("%s %g → %g" % (c["master_id"], c["foto"], c["ahora"]) for c in cambiadas[:4]) + (" …" if len(cambiadas) > 4 else "")
    return razon or "descartado"


# ── textos de los avisos ──────────────────────────────────────────────────────
def texto_asignar(conteo, rec, n_lineas):
    return "<b>Conteo de existencia</b> · %s · %s · %d productos\n%s" % (html.escape(str(conteo["almacen"])), html.escape(str(rec.get("proveedor_nombre") or "")), n_lineas, html.escape(str(conteo["conteo_id"])))


def texto_recuento(conteo, rec, n_lineas, nombre_conto):
    return "<b>Recuento</b> · %s · %s · %d productos · lo contó %s\n%s" % (html.escape(str(conteo["almacen"])), html.escape(str(rec.get("proveedor_nombre") or "")), n_lineas,
                                                                           html.escape(str(nombre_conto or "")), html.escape(str(conteo["conteo_id"])))


def edicion_tomado(conteo, nombre, hora_iso):
    return "%s · %s · lo tomó %s a las %s" % ("Recuento" if conteo.get("tipo") == "recuento" else "Conteo de existencia", html.escape(str(conteo["conteo_id"])), html.escape(str(nombre or "")), _hhmm(hora_iso))


def texto_menor_acumulada(almacen, master, descripcion, total_rd, dias):
    return "Diferencias menores acumuladas · %s · %s (%s) · RD$ %s en %d días" % (html.escape(str(almacen)), html.escape(str(descripcion or master)), html.escape(str(master)), _rd(total_rd), int(dias))


# ── lo que viaja al WMS ───────────────────────────────────────────────────────
def datos_foto_sic(conteo, lineas, iniciado_en_iso):
    return {"conteo_id": conteo["conteo_id"], "rec_id": conteo["rec_id"], "almacen": conteo["almacen"], "iniciado_en": iniciado_en_iso, "estado_wms": "Conteo Iniciado",
            "lineas": [{"detalle_id": l["detalle_id"], "master_id": l["master_id"], "stock": l.get("stock_foto"), "costo": l.get("costo_foto"), "recibido_sin_sic": l.get("recibido_sin_sic")} for l in lineas]}


def datos_capturado(conteo, evaluadas, resumen, resultado, finalizado_en_iso, numero_recuento=None):
    cab = {"estado_wms": estado_wms(resultado["conteo"]), "fecha_cierre": finalizado_en_iso, "motivo_cierre": ""}
    if resultado["recuento"]:
        cab["motivo_cierre"] = motivo_reenvio(numero_recuento or 1, resumen)
    elif resumen.get("menores"):
        cab["motivo_cierre"] = motivo_menores(resumen)
    return {"conteo_id": conteo["conteo_id"], "rec_id": conteo["rec_id"], "almacen": conteo["almacen"], "finalizado_en": finalizado_en_iso, "header": cab,
            "lineas": [{"detalle_id": l["detalle_id"], "master_id": l["master_id"], "contado": l.get("fisico_total"), "total": l.get("fisico_total"), "diferencia": l.get("diferencia")}
                       for l in evaluadas]}


def datos_rct_crear(rct, lineas, creado_en_iso):
    return {"conteo_id": rct["conteo_id"], "rec_id": rct["rec_id"], "padre_id": rct["padre_id"], "referencia": "Recuento de %s" % rct["padre_id"], "almacen": rct["almacen"],
            "creada_por": rct.get("creado_por") or "", "creada_en": creado_en_iso,
            "lineas": [{"detalle_id": l["detalle_id"], "master_id": l["master_id"], "descripcion": l.get("descripcion") or "", "umb": l.get("umb") or ""} for l in lineas]}
