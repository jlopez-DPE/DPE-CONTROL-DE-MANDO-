# -*- coding: utf-8 -*-
"""
diferencias.py - Las reglas de la diferencia que queda después del recuento, sin base ni red (corte 2, F4; plan 3.3, 4.2, 9).

    validar_decision(dif, motivo, salida, texto, referencia, tope_gerencia)   motivo del catálogo obligatorio; «ajuste» no
                                                                             vale si el motivo exige investigación; > tope pide gerencia
    vence_en(abierta_en, cfg)                                                3 días hábiles (feriados y días sin recepción de almacenes.json)
    estado_conteo(difs, ajustes, invs)                                       qué queda el conteo que midió esas diferencias
    los textos de los avisos y los datos de las copias conteo.cerrado_ajuste / conteo.referencia_sic / conteo.investigacion

El proceso (quién, cuándo, la base, los avisos) está en resolucion.py.
"""
import html
import re

import conteos as C
from datetime import timedelta

from estimador import siguiente_dia_habil

SALIDAS = ("ajuste", "investigacion")
ESTADOS_DIF = ("Menor", "Persistente", "Ajuste propuesto", "Ajuste aprobado", "Ajuste rechazado", "Ajustada", "En investigación", "Investigada", "Vencida")
ACCIONES_INV = ("ajuste", "traslado", "nada")
DIAS_HABILES_INVESTIGACION = 3
RE_REFERENCIA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 /._-]{1,39}$")
TOL = 0.0001


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _rd(v):
    return "{:,.0f}".format(abs(float(v or 0)))


def _hhmm(iso):
    return str(iso or "")[11:16]


def referencia_valida(s):
    return bool(RE_REFERENCIA.match(str(s or "").strip()))


# ── la decisión ──────────────────────────────────────────────────────────────
def exige_investigacion(motivo, impacto_rd):
    """El motivo exige investigación siempre (bit) o solo desde un monto (AVERIA_MERMA > 5,000)."""
    if not motivo:
        return False
    if motivo.get("exige_investigacion"):
        return True
    desde = motivo.get("investigacion_desde_rd")
    return desde is not None and abs(_num(impacto_rd)) > float(desde)


def validar_decision(dif, motivo, salida, texto, referencia, tope_gerencia):
    """Devuelve {ok, errores, requiere_gerencia, texto, referencia}. `motivo` es la fila del catálogo (o None)."""
    errores = []
    texto = re.sub(r"\s+", " ", str(texto or "")).strip()[:300]
    referencia = str(referencia or "").strip()
    if dif.get("estado") not in ("Persistente",):
        errores.append("La diferencia ya no está pendiente de decisión (%s)." % dif.get("estado"))
    if not motivo or not motivo.get("activo", True):
        errores.append("Elija el motivo de la lista.")
    elif motivo.get("exige_texto") and len(texto) < 10:
        errores.append("Ese motivo exige un texto de 10 caracteres o más.")
    if salida not in SALIDAS:
        errores.append("Elija la salida: ajuste o investigación.")
    requiere = abs(_num(dif.get("impacto_rd"))) > float(tope_gerencia)
    if motivo and salida == "ajuste" and exige_investigacion(motivo, dif.get("impacto_rd")):
        errores.append("El motivo «%s» exige investigación: no admite ajuste directo." % motivo.get("nombre"))
    if salida == "ajuste" and referencia:
        if requiere:
            errores.append("Un ajuste de más de RD$ %s pide la aprobación de gerencia: la referencia del SIC se registra después." % _rd(tope_gerencia))
        elif not referencia_valida(referencia):
            errores.append("La referencia del SIC no tiene forma de documento (letras, números, guiones; 2 a 40 caracteres).")
    if salida == "investigacion" and referencia:
        errores.append("Una investigación no lleva referencia del SIC.")
    return {"ok": not errores, "errores": errores, "requiere_gerencia": requiere, "texto": texto, "referencia": referencia}


def vence_en(abierta_en, cfg_dias, dias=DIAS_HABILES_INVESTIGACION):
    """`dias` días hábiles después de `abierta_en`, a las 17:00; cfg_dias: {feriados, dias_sin_recepcion} de almacenes.json."""
    d = abierta_en.date()
    for _ in range(int(dias)):
        d = siguiente_dia_habil(d, cfg_dias or {})
    return abierta_en.replace(year=d.year, month=d.month, day=d.day, hour=17, minute=0, second=0, microsecond=0)


def dia_habil_anterior(fecha, cfg_dias):
    """El día hábil que precede a `fecha` (para el aviso previo del vencimiento)."""
    d = fecha - timedelta(days=1)
    for _ in range(400):
        if not ((cfg_dias or {}).get("dias_sin_recepcion") and d.weekday() in cfg_dias["dias_sin_recepcion"]) and d not in ((cfg_dias or {}).get("feriados") or set()):
            return d
        d -= timedelta(days=1)
    return d


# ── qué queda el conteo que midió las diferencias (plan 3.2 y 4.2) ───────────
def estado_conteo(difs, ajustes, investigaciones):
    """
    (estado, motivo_wms, referencias). Mientras alguna diferencia siga Persistente o con un ajuste propuesto, el conteo
    sigue Finalizado. Con todo decidido: si hay algún ajuste aprobado → «Cerrado con ajuste» (y «Cerrado» cuando todos
    tienen su referencia del SIC); si todo fue a investigación → «En investigación» («Cerrado» cuando todas cerraron sin ajuste).
    """
    persistentes = [d for d in difs if d["estado"] in ("Persistente", "Ajuste propuesto", "Ajuste rechazado")]
    if persistentes or not difs:
        return "Finalizado", "", []
    aprobados = [a for a in ajustes if a["estado"] in ("aprobado", "registrado")]
    if aprobados:
        motivos = []
        for d in difs:
            m = (d.get("motivo_nombre") or d.get("motivo_id") or "").strip()
            if m and m not in motivos:
                motivos.append(m)
        refs = [a["referencia_sic"] for a in aprobados if a.get("referencia_sic")]
        if len(refs) == len(aprobados):
            return "Cerrado", "; ".join(motivos), refs
        return "Cerrado con ajuste", "; ".join(motivos), refs
    abiertas = [i for i in investigaciones if i["estado"] != "cerrada"]
    if abiertas:
        return "En investigación", "", []
    return "Cerrado", "", []


def motivo_investigacion(investigaciones, nombres):
    """«En investigación (auditor X, vence dd/mm): motivo» para el Header del WMS; con las cerradas, su hallazgo."""
    partes = []
    for i in investigaciones:
        if i["estado"] == "cerrada":
            partes.append("Investigación cerrada (%s): %s" % (str(i.get("cerrada_en") or "")[:10], (i.get("hallazgo") or "")[:80]))
        else:
            quien = nombres.get(i.get("auditor_id") or "", "") or "sin auditor"
            partes.append("En investigación (auditor %s, vence %s): %s" % (quien, _ddmm(i.get("vence_en")), (i.get("motivo_nombre") or "")[:80]))
    return " | ".join(partes)[:300]


def _ddmm(v):
    s = str(v or "")
    return "%s/%s" % (s[8:10], s[5:7]) if len(s) >= 10 else ""


def datos_header(conteo_id, estado_wms=None, fecha_cierre=None, motivo_cierre=None, referencia_sic=None):
    d = {"conteo_id": conteo_id}
    if estado_wms is not None:
        d["estado_wms"] = estado_wms
    if fecha_cierre is not None:
        d["fecha_cierre"] = fecha_cierre
    if motivo_cierre is not None:
        d["motivo_cierre"] = motivo_cierre
    if referencia_sic is not None:
        d["referencia_sic"] = referencia_sic
    return d


# ── textos de los avisos ──────────────────────────────────────────────────────
# ── corte 3, C5 (28/10): la pestaña WMS_Diferencias y las decisiones que llegan del WMS ──
COLUMNAS_WMS = ("DifID", "ConteoID", "RecuentoID", "Proveedor", "AlmacenID", "ArticuloID", "Descripcion", "UMB", "Cantidad", "ImpactoRD", "StockSIC", "Fisico",
                "ContadoPor", "FechaMedida", "Estado", "Motivo", "MotivoTexto", "Salida", "DecididoPor", "FechaDecision",
                "AjusteID", "EstadoAjuste", "RequiereGerencia", "AprobadoPor", "FechaAprobacion", "RechazadoMotivo", "ReferenciaSIC",
                "InvID", "EstadoInvestigacion", "Auditor", "VenceInvestigacion", "Hallazgo", "AccionInvestigacion", "FechaCierre", "Actualizado",
                "RecibidoSinSIC", "SinEntradaSIC")   # 29/10: lo recibido por REC sin entrada en el SIC que el recuento sumó al teórico, y su detalle
ACCIONES_WMS = ("decidir", "aprobar", "rechazar", "referencia", "tomar_investigacion", "cerrar_investigacion")


def _iso_o_texto(v):
    return v.isoformat(timespec="seconds") if hasattr(v, "isoformat") else (str(v) if v else "")


def fila_wms(dif, nombre_de, actualizado_iso):
    """La fila de WMS_Diferencias: la diferencia con su último ajuste y su última investigación; los usuarios como nombres."""
    a = (dif.get("ajustes") or [])[-1] if dif.get("ajustes") else {}
    i = (dif.get("investigaciones") or [])[-1] if dif.get("investigaciones") else {}
    n = lambda uid: (nombre_de(uid) or "") if uid else ""   # noqa: E731
    cierre = ""
    if dif.get("estado") == "Ajustada":
        cierre = _iso_o_texto(a.get("referencia_en") or a.get("aprobado_en"))
    elif dif.get("estado") == "Investigada":
        cierre = _iso_o_texto(i.get("cerrada_en"))
    return {"DifID": dif["dif_id"], "ConteoID": dif.get("rec_id") or "", "RecuentoID": dif.get("conteo_id") or "", "Proveedor": dif.get("proveedor_nombre") or "",
            "AlmacenID": str(dif.get("almacen") or ""), "ArticuloID": str(dif.get("master_id") or ""), "Descripcion": dif.get("descripcion") or "", "UMB": dif.get("umb") or "",
            "Cantidad": _num(dif.get("cantidad")), "ImpactoRD": round(_num(dif.get("impacto_rd")), 2),
            "StockSIC": _num(dif.get("stock_foto")) if dif.get("stock_foto") is not None else "", "Fisico": _num(dif.get("fisico_total")) if dif.get("fisico_total") is not None else "",
            "ContadoPor": n(dif.get("contado_por")), "FechaMedida": _iso_o_texto(dif.get("creada_en")), "Estado": dif.get("estado") or "",
            "Motivo": dif.get("motivo_nombre") or "", "MotivoTexto": dif.get("motivo_texto") or "", "Salida": dif.get("salida") or "",
            "DecididoPor": n(dif.get("decidida_por")), "FechaDecision": _iso_o_texto(dif.get("decidida_en")),
            "AjusteID": a.get("ajuste_id") or "", "EstadoAjuste": a.get("estado") or "", "RequiereGerencia": "SI" if a.get("requiere_gerencia") else "",
            "AprobadoPor": n(a.get("aprobado_por")), "FechaAprobacion": _iso_o_texto(a.get("aprobado_en")), "RechazadoMotivo": a.get("rechazado_motivo") or "",
            "ReferenciaSIC": a.get("referencia_sic") or "",
            "InvID": i.get("inv_id") or "", "EstadoInvestigacion": i.get("estado") or "", "Auditor": n(i.get("auditor_id")), "VenceInvestigacion": _iso_o_texto(i.get("vence_en")),
            "Hallazgo": i.get("hallazgo") or "", "AccionInvestigacion": i.get("accion") or "", "FechaCierre": cierre, "Actualizado": actualizado_iso,
            "RecibidoSinSIC": _num(dif.get("recibido_sin_sic")) if dif.get("recibido_sin_sic") else "", "SinEntradaSIC": C.texto_sin_sic(C.detalle_sin_sic(dif))}


def aplicar_decision(res, cuerpo, perfil, origen="wms"):
    """
    Una decisión que llega del WMS: {accion, id, …campos}. Llama a la misma función que usaba la mini app, con el perfil del
    usuario del WMS (el servicio vuelve a comprobar el permiso). Devuelve el dif_id tocado; ErrorDecision si no se puede.
    """
    accion, ident = str(cuerpo.get("accion") or "").strip(), str(cuerpo.get("id") or "").strip()
    if accion not in ACCIONES_WMS or not ident:
        raise ValueError("Decisión sin forma: accion (%s) e id." % ", ".join(ACCIONES_WMS))
    g = lambda k: str(cuerpo.get(k) or "")   # noqa: E731
    if accion == "decidir":
        return res.decidir(ident, perfil, g("motivo_id"), g("salida"), g("texto"), g("referencia"), origen=origen)["dif_id"]
    if accion == "aprobar":
        return res.aprobar(ident, perfil, origen=origen)["dif_id"]
    if accion == "rechazar":
        return res.rechazar(ident, perfil, g("motivo"), origen=origen)["dif_id"]
    if accion == "referencia":
        return res.registrar_referencia(ident, perfil, g("referencia"), origen=origen)["dif_id"]
    if accion == "tomar_investigacion":
        return res.tomar_investigacion(ident, perfil, origen=origen)["dif_id"]
    return res.cerrar_investigacion(ident, perfil, g("hallazgo"), g("accion_inv"), g("referencia"), origen=origen)["dif_id"]


def resumen_dif(dif):
    """29/10: sin el monto. El piso ve la cantidad; el RD$ queda en WMS_Diferencias (ImpactoRD) y en el aviso a gerencia."""
    umb = str(dif.get("umb") or "").strip()
    return "%s · %s%s%s" % (html.escape(str(dif.get("descripcion") or dif.get("master_id"))), "+" if _num(dif.get("cantidad")) > 0 else "−",
                            "{:g}".format(abs(_num(dif.get("cantidad")))), (" " + html.escape(umb)) if umb else "")


def texto_decidir(dif, rec):
    return "<b>Diferencia por decidir</b> · %s · %s\n%s\n%s" % (html.escape(str(dif.get("almacen"))), html.escape(str((rec or {}).get("proveedor_nombre") or "")), resumen_dif(dif), html.escape(str(dif.get("conteo_id"))))


def texto_aprobar(dif, ajuste, motivo_nombre):
    return "<b>Ajuste RD$ %s</b> · %s · motivo: %s\n%s" % (_rd(ajuste.get("monto_rd")), resumen_dif(dif), html.escape(str(motivo_nombre or "")), html.escape(str(dif.get("conteo_id"))))


def texto_referencia(dif, ajuste):
    return "<b>Ajuste aprobado</b> · %s · falta la referencia del SIC\n%s" % (resumen_dif(dif), html.escape(str(dif.get("conteo_id"))))


def texto_investigacion(dif, inv):
    return "<b>Investigación</b> · %s · vence %s\n%s" % (resumen_dif(dif), _ddmm(inv.get("vence_en")), html.escape(str(dif.get("conteo_id"))))


def texto_vence(dif, inv, fase):
    if fase == "previo":
        return "<b>Investigación vence mañana</b> (%s) · %s\n%s" % (_ddmm(inv.get("vence_en")), resumen_dif(dif), html.escape(str(dif.get("conteo_id"))))
    return "<b>Investigación vencida</b> (%s) · %s · sigue abierta\n%s" % (_ddmm(inv.get("vence_en")), resumen_dif(dif), html.escape(str(dif.get("conteo_id"))))


def edicion(dif, que, nombre, hora_iso):
    return "%s · %s · %s %s a las %s" % (resumen_dif(dif), html.escape(str(dif.get("conteo_id"))), que, html.escape(str(nombre or "")), _hhmm(hora_iso))
