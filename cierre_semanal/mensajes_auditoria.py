"""
mensajes_auditoria.py - Los textos del bot de auditoria (etapa 6, F3; plan, seccion 4). Funciones puras.

El formato es el del bot de recepcion: dos lineas (que paso, con el proveedor o el producto; y el contexto minimo) y el boton
debajo. Cada funcion devuelve {texto, botones, suena}:
  - texto: HTML de Telegram (<b>, <i>); lo que viene de los datos va escapado.
  - botones: [{texto, url}] (un enlace) o [{texto, accion, datos}] (callback «aud:accion:datos»: el prefijo «aud:» lo pone el flujo de n8n, que lo contesta).
  - suena: False para los que no suenan (disable_notification).
Cuando el caso se resuelve, el mensaje se edita con cerrado(): su primera linea y «✓ resuelto · 11:02», sin botones.
"""
import html

LARGO = 4096          # lo que admite Telegram en un mensaje
DETALLE = 220         # la segunda linea de una bandera, recortada
ROL_LEGIBLE = {"admin_auditor": "Admin", "gerencial": "Gerencia", "compras": "Compras"}


def _e(x):
    return html.escape(str(x if x is not None else ""), quote=False)


def _corto(x, n):
    s = " ".join(str(x or "").split())
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _alm(a):
    return ("almacén %s" % a) if a not in (None, "") else ""


def _rd(x):
    try:
        v = abs(float(x))
    except (TypeError, ValueError):
        return "RD$ ?"
    return "RD$ {:,.0f}".format(v)


def _fecha(d):
    return d.strftime("%d/%m") if hasattr(d, "strftime") else str(d or "?")


def _junta(*partes):
    return " · ".join(p for p in partes if p)


def _msg(lineas, botones=(), suena=True):
    texto = "\n".join(l for l in lineas if l)
    return {"texto": texto[:LARGO], "botones": [b for b in botones if b], "suena": bool(suena)}


def boton_url(texto, url):
    return {"texto": texto, "url": url} if url else None


def boton_revisado(hallazgo_id):
    return {"texto": "Revisado", "accion": "revisado", "datos": str(hallazgo_id)}


# ── Admin / auditor ─────────────────────────────────────────────────────────
def bandera(h, url_rec=None):
    """
    Bandera alta (crítico): un hallazgo B de las reglas de recepción. h: {hallazgo_id, codigo, regla, tipo, almacen, tercero, rec,
    detalle, hecho}. [Ver la recepción] si hay enlace; [Revisado] si es un hecho (R16, R17, R18, R23, R24), que no se cierra solo.
    """
    tipo = str(h.get("tipo") or h.get("regla") or "").capitalize()
    l1 = "🔴 " + _junta("<b>%s</b>" % _e(tipo), _e(h.get("tercero") or h.get("rec") or ""), _e(_alm(h.get("almacen"))))
    l2 = _junta(_e(_corto(h.get("detalle"), DETALLE)), _e(h.get("codigo") or ""))
    botones = [boton_url("Ver la recepción", url_rec)]
    if h.get("hecho"):
        botones.append(boton_revisado(h["hallazgo_id"]))
    return _msg([l1, l2], botones, suena=True)


def diferencias(rec, proveedor, almacen, n, url_wms=None):
    """Diferencias por decidir: una por recepción (hoy el servicio manda una por diferencia). No suena."""
    l1 = _junta("<b>Diferencias por decidir</b>", _e(proveedor), "%d producto%s" % (n, "" if n == 1 else "s"))
    l2 = _junta(_e(rec), _e(_alm(almacen)))
    return _msg([l1, l2], [boton_url("Abrir en el WMS", url_wms)], suena=False)


def investigacion(inv, producto, vence, almacen, rec=None, vence_manana=False, url_wms=None):
    """Investigación: al abrirse, y el día hábil anterior al vencimiento. No suena."""
    titulo = "<b>Investigación: vence mañana</b>" if vence_manana else "<b>Investigación</b>"
    l1 = _junta(titulo, _e(_corto(producto, 60)), "vence %s" % _fecha(vence))
    l2 = _junta(_e(rec or inv), _e(_alm(almacen)))
    return _msg([l1, l2], [boton_url("Abrir en el WMS", url_wms)], suena=False)


# ── Gerencial ───────────────────────────────────────────────────────────────
def ajuste(aj, producto, cantidad, monto, motivo, propuso, rec=None, recordatorio=False, url_wms=None):
    """Aprobar ajuste: al proponerse, y el recordatorio a la mañana siguiente. Suena."""
    titulo = "<b>%sAprobar ajuste de %s</b>" % ("Recordatorio: " if recordatorio else "", _rd(monto))
    try:
        cant = "{:g}".format(float(cantidad))
    except (TypeError, ValueError):
        cant = str(cantidad or "?")
    l1 = _junta(titulo, _e(_corto(producto, 60)))
    l2 = _junta("cantidad %s" % _e(cant), _e(_corto(motivo, 80)), "lo propuso %s" % _e(propuso) if propuso else "", _e(rec or aj))
    return _msg([l1, l2], [boton_url("Abrir en el WMS", url_wms)], suena=True)


# ── Compras ─────────────────────────────────────────────────────────────────
def entrada(rec, proveedor, recibida, almacen, url_rec=None):
    """Entrada pendiente en el SIC: a los 2 días hábiles; recordatorio cada día hábil (el anterior se borra). Suena."""
    l1 = _junta("<b>Entrada pendiente en el SIC</b>", _e(proveedor), "recibida el %s" % _fecha(recibida), _e(_alm(almacen)))
    l2 = "Ponga <b>%s</b> en Referencia de la entrada." % _e(rec)
    return _msg([l1, l2], [boton_url("Ver la recepción", url_rec)], suena=True)


# ── Marcha blanca y cierre ──────────────────────────────────────────────────
def para_otro(msg, rol, nombre=None):
    """En marcha blanca todo va al Admin: el mensaje dice a quién le tocaba."""
    quien = ROL_LEGIBLE.get(rol, rol) + ((": " + nombre) if nombre else "")
    return dict(msg, texto=("<i>(para %s)</i>\n" % _e(quien) + msg["texto"])[:LARGO])


def primera_linea(texto):
    """La línea de qué pasó (sin la de marcha blanca)."""
    lineas = [l for l in str(texto or "").split("\n") if l.strip()]
    if lineas and lineas[0].startswith("<i>(para "):
        lineas = lineas[1:]
    return lineas[0] if lineas else ""


def cerrado(texto, como, cuando):
    """La edición cuando el caso se cierra: la primera línea de antes y «✓ resuelto · 11:02» (o revisado por…, ligada · EN-…), sin botones."""
    hora = cuando.strftime("%H:%M") if hasattr(cuando, "strftime") else str(cuando or "")
    return _msg([primera_linea(texto).replace("🔴 ", ""), "✓ %s · %s" % (_e(como), hora)], (), suena=False)


# ── El cierre diario, la semana y el mes (F4) ───────────────────────────────
# Informes: no suenan, no llevan botones y no se editan después. Un dato por renglón; el detalle va en la página «Recepción»
# de los PDF gerenciales. Los datos son los de recepcion_cierre.py (control, datos, semana_control).
DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
TOPE_BANDERAS = 12        # renglones de banderas en el cierre de control; lo demás, «… y N más»
TOPE_NOMBRES = 3          # proveedores que se nombran en un renglón


def _n(x):
    return "{:,}".format(int(round(float(x or 0))))


def _plural(n, uno, varios):
    return "%s %s" % (_n(n), uno if int(n) == 1 else varios)


def _dia(d):
    return "%s %s" % (DIAS[d.weekday()], d.strftime("%d/%m"))


def minutos(m):
    """48 min · 2 h 10 min."""
    if m is None:
        return "sin dato"
    m = int(round(float(m)))
    return "%d min" % m if m < 60 else ("%d h" % (m // 60) if m % 60 == 0 else "%d h %d min" % (m // 60, m % 60))


def _por_almacen(pares):
    return " · ".join("%s: %s" % (a, _n(n)) for a, n in pares)


def _nombres(lista, tope=TOPE_NOMBRES):
    lista = [str(x) for x in lista if x]
    return ", ".join(_e(_corto(x, 28)) for x in lista[:tope]) + (" y %d más" % (len(lista) - tope) if len(lista) > tope else "")


def _cambio(actual, previo, formato, contra):
    """«▲ 4 vs. la semana anterior»; vacío si no hay con qué comparar."""
    if actual is None or previo is None:
        return ""
    d = float(actual) - float(previo)
    if abs(d) < 0.5:
        return "igual que %s" % contra
    return "%s %s vs. %s" % ("▲" if d > 0 else "▼", formato(abs(d)), contra)


def cierre_control(k, enlaces=None):
    """
    Admin / auditor, a la hora del cierre: las banderas de recepción que nacieron hoy, por tipo, cada una con su enlace al expediente
    (enlaces: {REC: url}); aparte lo de «modo prueba», que no cuenta; lo que no es hallazgo (conteos previos descartados, avisos sin
    respuesta o fallidos) y lo que sigue abierto de antes. k: recepcion_cierre.control().
    """
    enlaces = enlaces or {}
    l = ["<b>Cierre del día · control</b> · %s" % _dia(k["hasta"])]
    aparte = k.get("transicion") or []
    if not k["grupos"]:
        l.append("✅ Hoy no nació ninguna bandera de recepción." if not aparte else "✅ Hoy no nació ninguna bandera de las que ya avisa este bot.")
    else:
        l.append(_junta("🔴 %s" % _plural(k["criticos"], "crítico", "críticos") if k["criticos"] else "",
                        "🟡 %s" % _plural(k["observaciones"], "observación", "observaciones") if k["observaciones"] else "") + " de recepción")
    puestas, total = 0, sum(len(g["casos"]) for g in k["grupos"])
    for g in k["grupos"]:
        if puestas >= TOPE_BANDERAS:
            break
        l.append("%s <b>%s</b> · %s" % ("🔴" if g["sev"] == "B" else "🟡", _e(str(g["tipo"]).capitalize()), _e(g["regla"])))
        for c in g["casos"]:
            if puestas >= TOPE_BANDERAS:
                break
            url = enlaces.get(c["rec"])
            l.append(("✓ " if not c["abierto"] else "• ") + _junta(_e(_corto(c["tercero"] or c["rec"], 36)), _e(_alm(c["almacen"])), _e(c["codigo"]),
                                                                    '<a href="%s">ver</a>' % html.escape(url, quote=True) if url else ""))
            puestas += 1
    if total > puestas:
        l.append("… y %d más." % (total - puestas))
    if k["modo_prueba"]:
        tipos = sorted({str(c["tipo"]).replace(" · MODO PRUEBA", "").capitalize() for c in k["modo_prueba"]})
        l.append("Modo prueba (no cuenta): %s · %s" % (_n(len(k["modo_prueba"])), _e(", ".join(tipos))))
    b = k["bajas"]
    if b["descartados"]["n"]:
        l.append("Conteos previos descartados: %s (%s)" % (_n(b["descartados"]["n"]),
                                                           _e("; ".join("%s %d" % (_corto(m, 40), n) for m, n in b["descartados"]["motivos"][:3]))))
    if b["avisos"]["sin_respuesta"] or b["avisos"]["fallidos"]:
        l.append(_junta("Avisos sin respuesta: %s" % _n(b["avisos"]["sin_respuesta"]) if b["avisos"]["sin_respuesta"] else "",
                        "Avisos fallidos: %s" % _n(b["avisos"]["fallidos"]) if b["avisos"]["fallidos"] else ""))
    s = k["siguen"]
    if s["B"] or s["A"]:
        l.append("Siguen abiertos de antes: " + _junta(_plural(s["B"], "crítico", "críticos") if s["B"] else "",
                                                       _plural(s["A"], "observación", "observaciones") if s["A"] else ""))
    if aparte:
        # F6, la transición: lo que todavía avisa el bot de recepción no se repite aquí, pero se dice que quedó fuera.
        l.append("Fuera de esta lista, todavía por el bot de recepción: %s." % ", ".join("%s (%s)" % (_e(r), _n(n)) for r, n in aparte))
    return _msg(l, (), suena=False)


def _lineas_cerro(c, contra=None, previo=None, hoy_txt="Hoy"):
    """Los renglones de «cómo cerró»; con `previo`, cada uno dice su cambio."""
    if not c["recepciones"]:
        return ["• %s no se recibió nada por el servicio." % hoy_txt]
    p = previo or {}
    l = ["• " + _junta(_plural(c["recepciones"], "recepción", "recepciones"), _por_almacen(c["por_almacen"]) if not previo else "",
                       _cambio(c["recepciones"], p.get("recepciones"), _n, contra) if previo else "")]
    if c["incompletas"] or (previo and p.get("incompletas")):
        quienes = _nombres([x["proveedor"] for x in c["proveedores"] if x["incompletas"]]) if not previo else ""
        l.append("• " + _junta("Incompletas: %s" % _n(c["incompletas"]), "faltó %s" % _rd(c["rd_falta"]), quienes,
                               _cambio(c["rd_falta"], p.get("rd_falta"), _rd, contra) if previo else ""))
    else:
        l.append("• Ninguna entrega incompleta.")
    d, dp = c["diferencias"], (p.get("diferencias") or {})
    if d["n"] or (previo and dp.get("n")):
        l.append("• " + _junta("Diferencias confirmadas: %s" % _n(d["n"]), _rd(d["rd"]), _cambio(d["rd"], dp.get("rd"), _rd, contra) if previo else ""))
    else:
        l.append("• Ninguna diferencia confirmada.")
    t, tp = c["patio"], (p.get("patio") or {})
    if t["n"]:
        l.append("• " + _junta("Camión en patio: mediana %s" % minutos(t["mediana_min"]), "máximo %s" % minutos(t["max_min"]),
                               "%s sin salida" % _n(t["sin_salida"]) if t["sin_salida"] else "",
                               _cambio(t["mediana_min"], tp.get("mediana_min"), minutos, contra) if previo else ""))
    elif t["sin_salida"]:
        l.append("• Camión en patio: %s sin salida registrada." % _n(t["sin_salida"]))
    return l


def _lineas_decisiones(x):
    l = []
    if x["ajustes"]:
        l.append("• " + _junta(_plural(len(x["ajustes"]), "ajuste por aprobar", "ajustes por aprobar"), _rd(x["rd_ajustes"])))
    if x["repetidas"]:
        l.append("• Incompletas repetidas: " + ", ".join("%s (%d en %d días)" % (_e(_corto(r["proveedor"], 28)), r["n"], r["dias"])
                                                         for r in x["repetidas"][:TOPE_NOMBRES])
                 + (" y %d más" % (len(x["repetidas"]) - TOPE_NOMBRES) if len(x["repetidas"]) > TOPE_NOMBRES else ""))
    if x["investigaciones"]:
        l.append("• " + _plural(len(x["investigaciones"]), "investigación vencida", "investigaciones vencidas"))
    return l or ["• Nada espera su decisión."]


def _lineas_viene(v):
    l = []
    if v["agenda"]:
        l.append("• " + _junta("%s: %s" % (_dia(v["manana"]).capitalize(), _plural(len(v["agenda"]), "camión esperado", "camiones esperados")),
                               _por_almacen(v["agenda_por_almacen"])))
    else:
        l.append("• Sin camiones en la agenda del %s." % _dia(v["manana"]))
    if v["oc_atrasadas"]:
        l.append("• " + _junta("%s de %s" % (_plural(v["oc_atrasadas"], "OC atrasada", "OC atrasadas"),
                                            _plural(len(v["oc_proveedores"]), "proveedor", "proveedores")),
                               v["oc_saldo_txt"] if v["oc_saldo"] else ""))
    else:
        l.append("• " + _junta("Ninguna OC atrasada", v["oc_saldo_txt"] if v["oc_saldo"] else ""))
    return l


def cierre_recepcion(d):
    """Gerencial, a la hora del cierre: cómo cerró el día, decisiones para usted y lo que viene. d: recepcion_cierre.datos()."""
    rango = _dia(d["hasta"]) if d["desde"] == d["hasta"] else "%s al %s" % (d["desde"].strftime("%d/%m"), d["hasta"].strftime("%d/%m"))
    hoy_txt = "Hoy" if d["desde"] == d["hasta"] else "Desde el %s" % d["desde"].strftime("%d/%m")
    l = ["<b>Cierre del día · recepción</b> · %s" % rango, "<b>Cómo cerró</b>"] + _lineas_cerro(d["cerro"], hoy_txt=hoy_txt)
    l += ["<b>Decisiones para usted</b>"] + _lineas_decisiones(d["decisiones"])
    l += ["<b>Lo que viene</b>"] + _lineas_viene(d["viene"])
    return _msg(l, (), suena=False)


def periodo_gerencial(d, titulo, contra, vacio):
    """
    Gerencial, la semana (lunes) y el mes (primer día hábil), con la tendencia contra el periodo anterior. titulo: «semana 45 (02/11
    al 08/11)» o «octubre»; contra: «la semana anterior» o «septiembre»; vacio: «En la semana» / «En octubre».
    """
    l = ["<b>Recepción · %s</b>" % _e(titulo)] + _lineas_cerro(d["cerro"], contra=contra, previo=d.get("previo") or {}, hoy_txt=vacio)
    x = d["decisiones"]
    pend = _junta(_plural(len(x["ajustes"]), "ajuste por aprobar", "ajustes por aprobar") if x["ajustes"] else "",
                  _plural(len(x["repetidas"]), "proveedor con incompletas repetidas", "proveedores con incompletas repetidas") if x["repetidas"] else "",
                  _plural(len(x["investigaciones"]), "investigación vencida", "investigaciones vencidas") if x["investigaciones"] else "")
    l.append("• Decisiones pendientes hoy: %s" % (pend or "ninguna"))
    v = d["viene"]
    if v["oc_atrasadas"]:
        l.append("• %s de %s" % (_plural(v["oc_atrasadas"], "OC atrasada", "OC atrasadas"), _plural(len(v["oc_proveedores"]), "proveedor", "proveedores")))
    return _msg(l, (), suena=False)


def semana_admin(s, titulo):
    """Admin / auditor, el lunes: cuadre a la primera, recuentos por cada 100 líneas, diferencias por motivo, tiempos de respuesta y
    entradas tardías. s: recepcion_cierre.semana_control()."""
    l = ["<b>Recepción · %s · control</b>" % _e(titulo)]
    if not (s["lineas"] or s["recuentos"] or s["motivos"] or s["respuesta"]["n"] or s["entradas"]["recibidas"]):
        l.append("Sin recepciones por el servicio en la semana.")
        return _msg(l, (), suena=False)
    if s["lineas"]:
        l.append("• Cuadre a la primera: %d %% (%s de %s)" % (round(s["cuadre_pct"]), _n(s["cuadraron"]), _plural(s["lineas"], "línea", "líneas")))
        l.append("• " + _junta("Recuentos: %s por cada 100 líneas" % "{:g}".format(round(s["recuentos_100"], 1)),
                               "%s la diferencia" % (_n(s["confirmaron"]) + (" confirmó" if s["confirmaron"] == 1 else " confirmaron")) if s["recuentos"] else ""))
    else:
        l.append("• Sin conteos del estante en la semana.")
    if s["motivos"]:
        l.append("• Diferencias por motivo: " + " · ".join("%s %d" % (_e(_corto(m, 30)), n) for m, n in s["motivos"][:4])
                 + (" · otros %d" % sum(n for _, n in s["motivos"][4:]) if len(s["motivos"]) > 4 else ""))
    r = s["respuesta"]
    if r["n"]:
        l.append("• " + _junta("Tiempo de respuesta: mediana %s" % minutos(r["mediana_min"]), "9 de cada 10 en %s o menos" % minutos(r["p90_min"]),
                               _plural(r["n"], "aviso", "avisos")))
    e = s["entradas"]
    if e["recibidas"]:
        l.append("• Entradas tardías: %s de %s (más de %s hábiles)" % (_n(e["tardias"]), _plural(e["recibidas"], "recepción", "recepciones"),
                                                                       _plural(round(e["plazo_horas"] / 24.0), "día", "días")))
    return _msg(l, (), suena=False)


def titulo_semana(lunes, domingo):
    return "semana %d (%s al %s)" % (lunes.isocalendar()[1], lunes.strftime("%d/%m"), domingo.strftime("%d/%m"))


def nombre_mes(d):
    return MESES[d.month - 1]
