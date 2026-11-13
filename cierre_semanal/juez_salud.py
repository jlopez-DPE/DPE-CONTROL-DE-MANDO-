# -*- coding: utf-8 -*-
"""
juez_salud.py - El juicio del latido (etapa 6, F5; plan, seccion 6). Funciones puras, sin red ni base.

Es el MISMO juicio que hace el flujo de n8n (n8n/salud_juzgar.js, dentro de salud_recepcion.json): aqui esta en Python para
el modo local del vigilante (vigilante_salud.py --sin-n8n). Los dos corren los mismos casos (n8n/casos_salud.json) y el banco
compara lo que deciden, accion por accion: si uno cambia, el otro tiene que cambiar igual.

QUE DECIDE

    juzgar(E, evento, P) -> [acciones]      E es el estado (un dict que se guarda entre llamadas) y se modifica.

    evento {tipo: "latido", ahora, latido}  lo que mando la PC: {ok, alertas[], hora, cierre, destinos, habil, proximo_habil}
           {tipo: "tic", ahora}             el reloj de n8n (cada 5 minutos), en modo empujado: ¿hay silencio?
           {tipo: "salud", ahora, latido}   en modo directo: lo que contesto /api/v1/salud (None si no contesto)

    accion {metodo: "sendMessage", clave, chat, texto, suena: True}            una alerta que se abre: a cada destino
           {metodo: "editMessageText", clave, chat, mensaje_id, texto}         una alerta que se resolvio: se edita el mismo mensaje

    anotar(E, acciones, resultados)         guarda el ID de cada mensaje que Telegram acepto (para editarlo despues)

LAS REGLAS

    - Una alerta sale si aparece en `confirmar` (2) latidos seguidos, y se da por resuelta con `resolver` (2) latidos sin ella.
      La que dura un solo latido no sale. La que sigue abierta no se repite.
    - La misma alerta con otros numeros es la misma («Telegram sin señal desde hace 12 min» y «… 17 min»): clave().
    - Silencio: sin latido por mas de `silencio_min` (15) dentro del horario (L-V, 07:00-19:00) -> «el servicio no responde o la
      PC esta apagada». Se resuelve con el primer latido que vuelve, y dice cuanto duro. Los dias entre el ultimo latido y el
      proximo dia habil que la PC anuncio (fines de semana y feriados) no se vigilan.
    - El cierre: si en su horario la ultima vuelta completa tiene mas de 45 minutos, o la corta mas de 20, y la PC lleva al
      menos ese tiempo mandando latidos sin cortes -> «el cierre no esta corriendo». Una vuelta que nunca corrio (la corta sin
      programar) no se vigila. Si la ultima vuelta completa termino con error, tambien se avisa.
    - Nada de lo que sale lleva direcciones, claves ni el detalle de un error: limpiar().

LOS MODOS (parametro `modo`)

    empujado   la PC manda el latido; el tic solo mira el silencio.
    directo    n8n consulta /salud en cada tic (cuando el servicio este en un servidor que n8n alcance). El latido de la PC,
               si llega, solo trae las horas del cierre y a quien avisar.
"""
import datetime as dt
import re

POR_OMISION = {
    "modo": "empujado",
    "url_salud": "",
    "utc_horas": -4,
    # 09:00 a 17:00 mientras el servicio este en la laptop (decision del 11/11/2026); en el servidor vuelve a 07:00 y 19:00.
    "horario": {"dias": [1, 2, 3, 4, 5], "desde": "09:00", "hasta": "17:00"},
    "silencio_min": 15,
    "confirmar": 2,
    "resolver": 2,
    "cierre": {"completa": {"desde": "07:30", "hasta": "18:10", "max_min": 45},
               "corta": {"desde": "07:05", "hasta": "18:55", "max_min": 20},
               "avisar_error": True},
    "destinos_respaldo": [],
}
MIN = 60000
TOPE_ALERTAS = 10
TOPE_TEXTO = 160
NO_RESPONDE = "El servicio de recepción no responde"


# ── Texto ───────────────────────────────────────────────────────────────────
def limpiar(texto):
    """Lo que se puede decir de una alerta: sin el detalle del error (lo que sigue a «: »), sin direcciones y sin claves."""
    t = " ".join(str(texto if texto is not None else "").split())
    corte = t.find(": ")
    if corte > 0:
        t = t[:corte]
    t = re.sub(r"https?://[^\s]+", "(dirección)", t)
    t = re.sub(r"[0-9]{6,}:[A-Za-z0-9_-]{20,}", "(clave)", t)
    t = re.sub(r"[0-9]{1,3}(\.[0-9]{1,3}){3}(:[0-9]+)?", "(dirección)", t)
    t = re.sub(r"[A-Za-z0-9_-]{24,}", "(clave)", t)
    return t[:TOPE_TEXTO].strip()


def clave(texto):
    """La identidad de una alerta del servicio: la misma con otros numeros, o en plural, es la misma."""
    t = limpiar(texto).lower()
    t = re.sub(r"[0-9]+([.,][0-9]+)*", "#", t)
    t = re.sub(r"s(?=$|[^a-z0-9áéíóúñü#])", "", t)
    return "svc:" + " ".join(t.split())


def escapar(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ── Tiempo (milisegundos desde 1970, como en JavaScript) ────────────────────
def _local(ms, P):
    return dt.datetime.fromtimestamp((ms + P["utc_horas"] * 3600000) / 1000.0, dt.timezone.utc)


def fecha(ms, P):
    return _local(ms, P).strftime("%Y-%m-%d")


def hm(ms, P):
    return _local(ms, P).strftime("%H:%M")


def cuando(ms, ahora, P):
    """«a las 10:42», o «el 10/11 a las 18:20» si fue otro dia."""
    if fecha(ms, P) == fecha(ahora, P):
        return "a las " + hm(ms, P)
    return "el %s a las %s" % (_local(ms, P).strftime("%d/%m"), hm(ms, P))


def duracion(ms):
    """23 min · 2 h 5 min · 1 d 3 h."""
    m = int((max(ms, 0) + MIN // 2) // MIN)
    if m < 60:
        return "%d min" % m
    if m < 1440:
        return "%d h" % (m // 60) if m % 60 == 0 else "%d h %d min" % (m // 60, m % 60)
    d, h = m // 1440, (m % 1440) // 60
    return "%d d" % d if h == 0 else "%d d %d h" % (d, h)


def _minutos(hhmm):
    h, m = str(hhmm).split(":")
    return int(h) * 60 + int(m)


def _del_dia(ms, P):
    t = _local(ms, P)
    return t.isoweekday(), t.hour * 60 + t.minute


def dia_vigilado(ms, E, P):
    """Falso en los dias que la PC anuncio como no habiles: los que van entre su ultimo latido y su proximo dia habil."""
    f = fecha(ms, P)
    ultimo, proximo = E.get("dia_ultimo"), E.get("proximo_habil")
    if ultimo and proximo and ultimo < f < proximo:
        return False
    if ultimo and f == ultimo and E.get("habil_hoy") is False:
        return False
    return True


def en_horario(ms, horario, E, P, corrido=0):
    """Dentro de [desde + corrido, hasta + corrido] de un dia del horario que se vigila."""
    dia, minuto = _del_dia(ms, P)
    if dia not in P["horario"]["dias"] or not dia_vigilado(ms, E, P):
        return False
    return _minutos(horario["desde"]) + corrido <= minuto <= _minutos(horario["hasta"]) + corrido


def a_ms(iso):
    """Una hora ISO con su zona («2026-11-10T16:02:11-04:00») a milisegundos; None si no se entiende."""
    if not iso or not isinstance(iso, str):
        return None
    try:
        t = dt.datetime.fromisoformat(iso.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        return None
    return int(round(t.timestamp() * 1000))


# ── Los mensajes ────────────────────────────────────────────────────────────
def _texto_abierta(k, a, P):
    cola = (" · desde las %s" % hm(a["desde"], P)) if k.startswith("svc:") else ""
    return "🔴 <b>%s</b>\n%s%s" % (escapar(a["titulo"]), escapar(a["detalle"]), cola)


def _texto_resuelta(a, ahora, P):
    return "<b>%s</b>\n%s\n✓ resuelto · %s · duró %s" % (escapar(a["titulo"]), escapar(a["detalle"]), hm(ahora, P), duracion(ahora - a["desde"]))


def _destinos(E, P):
    return list(E.get("destinos") or P.get("destinos_respaldo") or [])


def _abrir(E, k, a, P, acc):
    destinos = _destinos(E, P)
    if not destinos:
        return False            # todavia no se sabe a quien avisar: sigue pendiente
    a["abierta"] = True
    a["mensajes"] = []
    texto = _texto_abierta(k, a, P)
    for chat in destinos:
        acc.append({"metodo": "sendMessage", "clave": k, "chat": str(chat), "texto": texto, "suena": True})
    return True


def _cerrar(E, k, ahora, P, acc):
    a = E["alertas"].pop(k)
    texto = _texto_resuelta(a, ahora, P)
    for chat, mid in a.get("mensajes") or []:
        acc.append({"metodo": "editMessageText", "clave": k, "chat": str(chat), "mensaje_id": str(mid), "texto": texto, "suena": False})


# ── Lo que trae un latido ───────────────────────────────────────────────────
def _recibir(E, L, ahora, P):
    """El latido llego: la racha de latidos sin cortes, a quien avisar, el calendario y las horas del cierre."""
    if not E.get("ultimo") or ahora - E["ultimo"] > P["silencio_min"] * MIN:
        E["racha_desde"] = ahora
    E["ultimo"] = ahora
    destinos = []
    for x in L.get("destinos") or []:
        x = str(x).strip()
        if x and x not in destinos:
            destinos.append(x)
    if destinos:
        E["destinos"] = destinos
    E["dia_ultimo"] = fecha(ahora, P)
    E["habil_hoy"] = L.get("habil") if isinstance(L.get("habil"), bool) else None
    prox = L.get("proximo_habil")
    E["proximo_habil"] = prox if isinstance(prox, str) and re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", prox) else None
    c = L.get("cierre")
    if isinstance(c, dict):
        cod = c.get("completa_codigo")
        E["cierre"] = {"completa": a_ms(c.get("completa")), "corta": a_ms(c.get("corta")),
                       "completa_codigo": cod if isinstance(cod, int) and not isinstance(cod, bool) else None}


def _alertas_servicio(L):
    """{clave: [titulo, detalle]} de lo que dice /salud (o el latido): cada alerta, limpia."""
    if not isinstance(L, dict):
        return {"svc:no responde": ["Falla en recepción", NO_RESPONDE]}
    out = {}
    lista = L.get("alertas") if isinstance(L.get("alertas"), list) else []
    for x in lista[:TOPE_ALERTAS]:
        detalle = limpiar(x)
        if detalle:
            out[clave(x)] = ["Falla en recepción", detalle]
    if not out and L.get("ok") is False:
        out["svc:sin detalle"] = ["Falla en recepción", "El servicio avisa de una falla, sin detalle"]
    return out


def _alertas_cierre(E, ahora, P):
    """{clave: [titulo, detalle]}: el cierre parado (cierre) y la ultima vuelta completa con error (cierre.error)."""
    c = E.get("cierre")
    if not c:
        return {}
    out, viejas = {}, []
    for k, nombre in (("completa", "vuelta completa"), ("corta", "vuelta corta")):
        t, cfg = c.get(k), P["cierre"][k]
        if t is None:
            continue                # nunca corrio (la corta sin programar): no se vigila
        tope = cfg["max_min"] * MIN
        if not en_horario(ahora, cfg, E, P, corrido=cfg["max_min"]):
            continue
        if ahora - E.get("racha_desde", ahora) < tope:
            continue                # la PC acaba de volver: todavia no le toco correr
        if ahora - t > tope:
            viejas.append("la última %s terminó %s (hace %s)" % (nombre, cuando(t, ahora, P), duracion(ahora - t)))
    if viejas:
        out["cierre"] = ["El cierre no está corriendo", "; ".join(viejas)]
    cod = c.get("completa_codigo")
    if P["cierre"].get("avisar_error") and cod not in (None, 0) and c.get("completa") is not None:
        out["cierre.error"] = ["El cierre terminó con error", "la vuelta completa que terminó %s salió con código %d" % (cuando(c["completa"], ahora, P), cod)]
    return out


def _contar(E, presentes, ahora, P, acc, es_del_ambito):
    """Un latido mas: lo presente suma (y sale al confirmarse); lo ausente del ambito resta (y se resuelve, o se olvida)."""
    for k in sorted(presentes):
        a = E["alertas"].get(k)
        if a is None:
            a = E["alertas"][k] = {"vistos": 0, "ausentes": 0, "desde": ahora, "abierta": False, "mensajes": []}
        a["vistos"] += 1
        a["ausentes"] = 0
        if not a["abierta"]:
            a["titulo"], a["detalle"] = presentes[k][0], presentes[k][1]
            if a["vistos"] >= P["confirmar"]:
                _abrir(E, k, a, P, acc)
    for k in sorted(E["alertas"]):
        if k in presentes or not es_del_ambito(k):
            continue
        a = E["alertas"][k]
        a["ausentes"] += 1
        if not a["abierta"]:
            del E["alertas"][k]         # se vio una vez y no volvio: no sale
        elif a["ausentes"] >= P["resolver"]:
            _cerrar(E, k, ahora, P, acc)


def _es_servicio(k):
    return k.startswith("svc:")


def _es_cierre(k):
    return k == "cierre" or k.startswith("cierre.")


def juzgar(E, evento, P):
    """Lo que hay que mandar o editar por este evento. Modifica E. Ver el encabezado."""
    ahora = int(evento["ahora"])
    E.setdefault("alertas", {})
    acc = []
    tipo, directo = evento.get("tipo"), P["modo"] == "directo"
    if tipo == "latido":
        L = evento.get("latido") if isinstance(evento.get("latido"), dict) else {}
        _recibir(E, L, ahora, P)
        if not directo:
            if "silencio" in E["alertas"]:
                _cerrar(E, "silencio", ahora, P, acc)        # volvio: se edita con cuanto duro
            presentes = _alertas_servicio(L)
            presentes.update(_alertas_cierre(E, ahora, P))
            _contar(E, presentes, ahora, P, acc, lambda k: _es_servicio(k) or _es_cierre(k))
    elif tipo == "salud" and directo:
        _contar(E, _alertas_servicio(evento.get("latido")), ahora, P, acc, _es_servicio)
        _contar(E, _alertas_cierre(E, ahora, P), ahora, P, acc, _es_cierre)
    elif tipo == "tic" and not directo:
        if (E.get("ultimo") and "silencio" not in E["alertas"] and ahora - E["ultimo"] > P["silencio_min"] * MIN
                and en_horario(ahora, P["horario"], E, P)):
            a = {"vistos": 1, "ausentes": 0, "desde": E["ultimo"], "abierta": False, "mensajes": [], "titulo": "Sin señal de recepción",
                 "detalle": "El servicio no responde o la PC está apagada · último latido %s" % cuando(E["ultimo"], ahora, P)}
            if _abrir(E, "silencio", a, P, acc):
                E["alertas"]["silencio"] = a
    return acc


def anotar(E, acciones, resultados):
    """
    Lo que contesto Telegram a cada accion (en el mismo orden): {ok, mensaje_id}. Guarda el ID de cada mensaje que salio, para
    editarlo al resolverse. Si una alerta no llego a nadie, se da por no abierta: el latido siguiente la vuelve a mandar.
    """
    intentos = {}
    for acc, res in zip(acciones, resultados):
        if acc.get("metodo") != "sendMessage":
            continue
        k = acc["clave"]
        intentos.setdefault(k, 0)
        a = E.get("alertas", {}).get(k)
        if a is not None and isinstance(res, dict) and res.get("ok") and res.get("mensaje_id") not in (None, ""):
            a["mensajes"].append([str(acc["chat"]), str(res["mensaje_id"])])
            intentos[k] += 1
    for k, llegaron in intentos.items():
        a = E.get("alertas", {}).get(k)
        if a is None or llegaron:
            continue
        if k == "silencio":
            del E["alertas"][k]
        else:
            a["abierta"] = False
            a["vistos"] = max(0, a["vistos"] - 1)
    return E
