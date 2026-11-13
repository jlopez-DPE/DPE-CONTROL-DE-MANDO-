# -*- coding: utf-8 -*-
"""
mensajes.py - Los textos del bot de recepción, todos en un solo lugar (etapa 5, 02/11/2026).

Cada función devuelve {"linea1", "linea2"}: la línea 1 dice qué hacer o qué pasó, con el proveedor; la línea 2, el contexto
mínimo. Sin REC-… ni RCT-… (el id va en el botón), sin el almacén (lo agrega el avisador solo a quien tiene más de una
puerta). Todo lo que viene de la gente o del SIC va escapado para el HTML de Telegram. De aquí se genera el catálogo
(planificacion/etapa-05/catalogo-mensajes.md) con catalogo_mensajes.py.

Las ediciones (la línea gris que queda en el chat de quien actuó) salen de `hecho()`.
"""
import html


def _e(v):
    return html.escape(str("" if v is None else v))


def _hhmm(v):
    if hasattr(v, "strftime"):
        return v.strftime("%H:%M")
    return str(v or "")[11:16]


def _ddmm(v):
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m")
    s = str(v or "")[:10]
    return (s[8:10] + "/" + s[5:7]) if len(s) >= 10 else s


def _n(n, uno, varios):
    n = int(n or 0)
    return "%d %s" % (n, uno if n == 1 else varios)


def _rd(x):
    return "RD$ {:,.0f}".format(float(x or 0))


def _g(v):
    return "{:g}".format(float(v or 0))


def _prov(obj):
    return _e((obj or {}).get("proveedor_nombre") or (obj or {}).get("empresa_texto") or "proveedor")


def _lista(nombres, tope=3):
    nombres = [str(x) for x in nombres if x]
    if len(nombres) <= tope:
        return ", ".join(_e(x) for x in nombres)
    return ", ".join(_e(x) for x in nombres[:tope]) + " y %d más" % (len(nombres) - tope)


def _junta(*partes):
    return " · ".join(p for p in partes if p)


# ── Operativo (el almacén) ───────────────────────────────────────────────────
def contar_antes(conteo, n_productos, viaje=None):
    """Mensaje 1: «Contar antes de que llegue». El chofer avisó «voy de camino» y hay un conteo provisional por tomar."""
    v = viaje or {}
    return {"linea1": "Contar antes de que llegue " + _prov(conteo),
            "linea2": _junta(_n(n_productos, "producto", "productos"), ("llega ~" + _hhmm(v["llegada_estimada"])) if v.get("llegada_estimada") else "viene de camino")}


def atender(turno, modo="miniapp"):
    """Mensaje 2: «Atender a». El turno está en la puerta."""
    t = turno or {}
    prov = t.get("proveedor_nombre") or t.get("empresa_texto")
    linea1 = ("Atender a " + _e(prov)) if prov else "Atender el turno %s" % _e(t.get("numero"))
    partes = ["Turno %s" % _e(t.get("numero")), ("llegó " + _hhmm(t.get("llegada"))) if t.get("llegada") else ""]
    if not prov:
        partes.append("no dijo de dónde viene")
    if t.get("ocs_declaradas"):
        partes.append("OC " + _e(", ".join(str(o) for o in t["ocs_declaradas"])))
    elif t.get("sin_oc_declarada"):
        partes.append("dice no traer ninguna OC avisada")
    if (t.get("estimacion") or {}).get("fuera_de_horario"):
        partes.append("fuera de horario")
    if modo != "miniapp":
        partes.append("se atiende en la cola del WMS")
    return {"linea1": linea1, "linea2": _junta(*partes)}


def contar_estante(rec, n_productos, turno_numero=None):
    """Mensaje 3: «Contar el estante de». Quien atendió eligió «Avisar al equipo»."""
    return {"linea1": "Contar el estante de " + _prov(rec),
            "linea2": _junta(_n(n_productos, "producto", "productos"), ("turno %s" % _e(turno_numero)) if turno_numero else "")}


def contar_llegada(rec, n_productos, turno_numero=None):
    """Mensaje 4: «Contar lo que baja de». El conteo del estante terminó (o se heredó el provisional)."""
    return {"linea1": "Contar lo que baja de " + _prov(rec),
            "linea2": _junta(_n(n_productos, "producto", "productos"), ("turno %s" % _e(turno_numero)) if turno_numero else "")}


def confirmar_llegada(rec, nombre_conto, n_productos=None):
    """Mensaje 5: «Confirmar la llegada de». El equipo terminó de contar y quien contó no es encargado."""
    return {"linea1": "Confirmar la llegada de " + _prov(rec),
            "linea2": _junta("la contó " + _e(nombre_conto), _n(n_productos, "producto", "productos") if n_productos else "")}


def camion_salio(rec, hora_recibido):
    """Mensaje 6: «¿Ya salió el camión de …?». 30 min después de recibir, sin salida marcada."""
    return {"linea1": "¿Ya salió el camión de %s?" % _prov(rec), "linea2": "recibido a las " + _hhmm(hora_recibido)}


def recontar(conteo, rec, n_productos, nombre_conto):
    """Mensaje 7: «Recontar N productos de». El conteo del estante no cuadró."""
    return {"linea1": "Recontar %s de %s" % (_n(n_productos, "producto", "productos"), _prov(rec or conteo)), "linea2": "contó " + _e(nombre_conto)}


def diferencias(rec, productos):
    """Mensaje 8: «Diferencias en la recepción de». El recuento confirmó diferencias; uno por recepción, sin botón."""
    return {"linea1": "Diferencias en la recepción de " + _prov(rec), "linea2": _lista(productos)}


def manana(almacen, esperados, recuentos, con_diferencias):
    """Mensaje 9: «Hoy en el 101», 9:45 en días hábiles."""
    partes = [_n(esperados, "camión esperado", "camiones esperados") if esperados else "",
              _n(recuentos, "recuento pendiente", "recuentos pendientes") if recuentos else "",
              _n(con_diferencias, "recepción con diferencias", "recepciones con diferencias") if con_diferencias else ""]
    return {"linea1": "Hoy en el %s" % _e(almacen), "linea2": _junta(*partes) or "nada pendiente"}


def cierre(turnos):
    """Mensaje 10: «Turnos en espera al cierre». turnos: los que quedan, con proveedor_nombre."""
    return {"linea1": "Turnos en espera al cierre",
            "linea2": "%s: %s" % (_n(len(turnos), "turno", "turnos"), _lista([t.get("proveedor_nombre") or t.get("empresa_texto") or ("turno %s" % t.get("numero")) for t in turnos]))}


# ── Oficina (Compras y Contabilidad): los anuncios de etapa ─────────────────
def etapa_en_camino(viaje, ordenes, almacen):
    v = viaje or {}
    partes = [("OC " + _e(", ".join(str(o) for o in ordenes))) if ordenes else "sin OC avisada",
              ("llega ~" + _hhmm(v["llegada_estimada"])) if v.get("llegada_estimada") else ""]
    return {"linea1": "🚚 %s viene al %s" % (_prov(v), _e(almacen)), "linea2": _junta(*partes)}


def etapa_llego(turno, almacen):
    t = turno or {}
    return {"linea1": "%s llegó al %s" % (_prov(t), _e(almacen)),
            "linea2": _junta("turno %s" % _e(t.get("numero")), ("factura " + _e(t.get("factura"))) if t.get("factura") else "")}


def etapa_contando(rec, n_productos):
    return {"linea1": "%s · contando el estante" % _prov(rec), "linea2": _n(n_productos, "producto", "productos")}


def etapa_recibiendo(rec):
    return {"linea1": "%s · recibiendo del camión" % _prov(rec), "linea2": ("factura " + _e(rec.get("factura"))) if (rec or {}).get("factura") else ""}


def conteo_corregido(rec, n_lineas, motivo, nota=""):
    """05/11: la bandera alta para auditoría: el conteo de la llegada se corrigió después de ver lo esperado."""
    return {"linea1": "Conteo corregido después de ver lo esperado · %s" % _prov(rec),
            "linea2": _junta(_n(n_lineas, "producto", "productos"), _e(motivo), _e(nota)[:80] if nota else "")}


def sigue_en(lista):
    """04/11: «la OC 10102392 sigue en la REC-… (turno 4)»: otra REC abierta recibe la misma OC (dos camiones a la vez)."""
    partes = []
    for s in lista or []:
        turno = (" (turno %s)" % _e(s.get("turno"))) if s.get("turno") not in (None, "") else ""
        partes.append("la OC %s sigue en la %s%s" % (_e(s.get("orden")), _e(s.get("rec_id")), turno))
    return "; ".join(partes)


def etapa_finalizada(rec, tipo, n_afectados=0, sigue=None, testigo_sin_firma=None):
    que = {"completa": "completa", "incompleta": "incompleta: " + _n(n_afectados, "producto", "productos"),
           "sobrante": "con sobrante: " + _n(n_afectados, "producto", "productos")}.get(str(tipo or ""), _e(tipo))
    firma = ("el chofer se negó a firmar · testigo: " + _e(testigo_sin_firma)) if testigo_sin_firma else ""      # 07/11
    return {"linea1": "%s · recepción finalizada" % _prov(rec), "linea2": _junta(que, firma, sigue_en(sigue))}


def etapa_no_llego(viaje):
    v = viaje or {}
    return {"linea1": "%s no llegó" % _prov(v), "linea2": "el aviso de las %s venció" % _hhmm(v.get("avisado_en"))}


def etapa_rechazado(turno, nota=""):
    t = turno or {}
    return {"linea1": "%s · rechazado sin OC" % _prov(t), "linea2": _junta("turno %s" % _e(t.get("numero")), _e(nota)[:120])}


def etapa_cancelado_cierre(turno):
    t = turno or {}
    return {"linea1": "%s · turno cancelado al cierre" % _prov(t), "linea2": "turno %s" % _e(t.get("numero"))}


def no_esperado(rec, linea, en_patio=False):
    """Compras: Autorizar / Rechazar en el mensaje. 07/11: con el camión todavía en el patio, la línea 2 lo dice."""
    l = linea or {}
    return {"linea1": "No esperado de " + _prov(rec), "linea2": _junta(_e(l.get("descripcion") or l.get("master_id")), ("(%s)" % _e(l.get("master_id"))) if l.get("descripcion") else "",
                                                                    "el camión sigue en el patio" if en_patio else "")}


def sin_oc_retenido(rec, nombres):
    """07/11: el camión salió con lo sin OC todavía sin decidir: al encargado que confirmó, sin sonido."""
    return {"linea1": "Lo sin OC de %s quedó retenido: Compras no decidió" % _prov(rec), "linea2": _junta(_lista(nombres), "el camión ya salió")}


def testigo_sin_firma(rec, confirmo):
    """07/11: al testigo que eligió quien confirmó: el chofer se negó a firmar el conduce. Con [Confirmo]."""
    r = rec or {}
    return {"linea1": "Confirma que el chofer de %s se negó a firmar" % _prov(r), "linea2": _junta("lo pide " + _e(confirmo), ("factura " + _e(r.get("factura"))) if r.get("factura") else "")}


def sin_firma_aud(rec, testigo):
    """07/11: para auditoría (en la transición, al Admin con «(auditoría)»)."""
    return {"linea1": "Chofer se negó a firmar · " + _prov(rec), "linea2": _junta("testigo: " + _e(testigo), "conduce sin firma")}


def confirmar_por_ausencia(rec, n_productos=None):
    """07/11: a quien contó la llegada, cuando los encargados no están: la confirma esa persona."""
    return {"linea1": "Confirmar la llegada de %s · por ausencia de los encargados" % _prov(rec),
            "linea2": _junta("usted la contó", _n(n_productos, "producto", "productos") if n_productos else "")}


def confirmo_conto_aud(rec, nombre, motivo):
    """07/11: para auditoría: confirmó quien contó, por ausencia de los encargados."""
    por = "los encargados estaban marcados ausentes" if motivo == "ausentes" else "ningún encargado confirmó a tiempo"
    return {"linea1": "Confirmó quien contó · " + _prov(rec), "linea2": _junta(_e(nombre), por)}


def conduce(rec, n_productos, motivo="", folio=None):
    """El conduce de devolución en PDF, como documento (caption). 04/11: con su número (DEV-101-000001) en la línea 1."""
    return {"linea1": "Conduce de devolución%s · %s" % ((" " + _e(folio)) if folio else "", _prov(rec)),
            "linea2": _junta(_n(n_productos, "producto vuelve", "productos vuelven") + " en el camión", _e(motivo))}


def devolver(rec, linea):
    """04/11: Compras rechazó un no esperado de una REC ya recibida, con el camión todavía en el patio: el encargado hace el conduce."""
    return {"linea1": "Devolver %s de %s" % (_e(linea.get("descripcion") or linea.get("master_id")), _prov(rec)),
            "linea2": "Compras lo rechazó · cree el conduce antes de que salga el camión"}


# ── Auditoría (mientras dure la transición, con el prefijo «(auditoría)») ───
def decidir(rec, resumen):
    return {"linea1": "Decidir la diferencia de " + _prov(rec), "linea2": resumen or ""}


def aprobar(rec, monto_rd, resumen, motivo_nombre=""):
    return {"linea1": "Aprobar el ajuste de %s · %s" % (_prov(rec), _rd(monto_rd)), "linea2": _junta(resumen or "", ("motivo: " + _e(motivo_nombre)) if motivo_nombre else "")}


def referencia(rec, resumen):
    return {"linea1": "Registrar la referencia del SIC", "linea2": _junta(_prov(rec), resumen or "", "ajuste aprobado")}


def investigacion(rec, resumen, vence):
    return {"linea1": "Investigar la diferencia de " + _prov(rec), "linea2": _junta(resumen or "", "vence el " + _ddmm(vence))}


def vence(rec, resumen, fase, vence_en):
    if fase == "previo":
        return {"linea1": "La investigación vence mañana (%s)" % _ddmm(vence_en), "linea2": _junta(_prov(rec), resumen or "")}
    return {"linea1": "Investigación vencida (%s) · sigue abierta" % _ddmm(vence_en), "linea2": _junta(_prov(rec), resumen or "")}


def menor_acumulada(almacen, master, descripcion, total_rd, dias):
    return {"linea1": "Diferencias menores acumuladas · " + _e(descripcion or master), "linea2": _junta("%s en %d días" % (_rd(total_rd), int(dias)), "(%s)" % _e(master))}


def entrada_pendiente(rec, dias):
    d = int(dias or 0)
    return {"linea1": "Registrar la entrada en el SIC de " + _prov(rec),
            "linea2": _junta("recibida el " + _ddmm((rec or {}).get("recibida_en")), "hace %d día%s hábil%s" % (d, "" if d == 1 else "s", "" if d == 1 else "es"),
                             "ponga <code>%s</code> en Referencia" % _e((rec or {}).get("rec_id")))}


# ── la línea gris de quien actuó ────────────────────────────────────────────
def hecho(que, hora=None):
    """«✓ Lo tomó usted · 10:45»: lo que queda en el chat de quien actuó, sin botones."""
    return _junta("✓ " + _e(que), _hhmm(hora) if hora else "")


def hecho_por(que, nombre, hora=None):
    """«✓ Lo tomó Pedro · 10:45»."""
    return _junta("✓ %s %s" % (_e(que), _e(nombre)), _hhmm(hora) if hora else "")
