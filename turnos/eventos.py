# -*- coding: utf-8 -*-
"""
eventos.py - El avisador del servicio de recepción (corte 2, F1; etapa 5): quién recibe cada evento, con qué
botón y sonido, cuándo se recuerda y cuándo se escala. Las reglas del proceso viven aquí, no en n8n.

    av = Avisador(repo_id, repo_av, plazos, salida, puertas=cfg.puertas, calendario=par.calendario, config=par.avisos_config)
    eid, n = av.emitir("conteo.asignar", "conteo", "REC-…", almacen="101",
                       texto={"linea1": "Contar el estante de PLASTIFAR", "linea2": "8 productos · turno 3"},
                       botones=[{"texto": "Tomar", "accion": "tomar", "datos": "REC-…"}])
    av.atender(eid, por="7", accion="tomar", edicion="✓ Lo tomó usted · 10:45")
    av.reemitir(eid, suena=True)        # «le toca»: el aviso vuelve a salir abajo, con sonido
    av.despachar()                      # lo llama el hilo cada 5 s

Las reglas de la etapa 5 (prompt del 02/11):
  · dos líneas por destinatario: línea 1 qué hacer o qué pasó, línea 2 el contexto; el almacén solo si la
    persona tiene más de una puerta de recepción (o ninguna); el texto crudo (str) sale tal cual;
  · a quién, si suena, recordatorio y escalamiento salen de avisos.json (`para`, `suena`, `recordar_min`,
    `escalar_min` o `escalar_habiles_h`, `escalar_a`, `canales`, `informativo`, `bot`); el código puede
    pisar `regla`/`destinatarios`, `suena` y `excluir` (la persona que acaba de hacer el paso anterior en la
    mini app no recibe el siguiente);
  · un mensaje por cosa: al atender, el mensaje de quien actuó se edita a una línea gris y los de los demás
    se borran (si Telegram no deja, se editan); el recordatorio borra el anterior y lo manda de nuevo abajo;
    el escalamiento sale con sonido a `escalar_a` aunque ya lo tuvieran (borrándoles el suyo);
  · `bot: "auditoria"`: mientras avisos.json tenga transicion_auditoria = true, llega solo al ADMIN con el
    prefijo «(auditoría)»; en false, el evento se registra y no sale nada;
  · la transición aviso por aviso (etapa 6, F6): lo que está en `auditoria_cubre` ya lo releva el bot de auditoría (el
    cierre) y aquí solo se registra. La regla es sale_por_el_servicio(), y del otro lado la aplica cierre_semanal/transicion.py:
    para cada aviso de auditoría sale exactamente un mensaje por exactamente un bot. `cubre_con` (avisos.json): el relevo de ese
    aviso sale dentro de otro (la línea de una regla en el cierre diario, que releva a resumen.diario), así que no se da por
    cubierto hasta que ese otro también lo esté;
  · `escalar_habiles_h`: horas en días hábiles (sábado, domingo y feriados de almacenes.json no cuentan).
"""
import logging
import re
from datetime import datetime, time, timedelta
from html import escape

import identidad as I


# ── La transición al bot de auditoría (etapa 6, F6; plan, sección 7) ──────────────────────────────
def cubierto(tipo, cubre, cubre_con=None):
    """
    ¿El bot de auditoría ya cubre este aviso? Está en `auditoria_cubre` y, si su relevo sale dentro de otro (`cubre_con`: la
    línea de una regla en el cierre diario, que es el relevo de resumen.diario), ese otro también está. Función pura.
    """
    cubre = set(cubre or ())
    return tipo in cubre and (not cubre_con or cubre_con in cubre)


def sale_por_el_servicio(tipo, plazos, config, canal=None):
    """
    (sale, por qué no sale). La regla de la transición, de este lado. Función pura.
      · lo que el bot de auditoría ya cubre no sale: el evento solo se registra (para las vistas aud);
      · lo demás del bot de auditoría (`bot: auditoria` en avisos.json) sale mientras `transicion_auditoria` esté en true, y solo
        por Telegram (al ADMIN, con «(auditoría)»); en false no sale nada: lo cubre todo el bot de auditoría;
      · lo del bot de recepción sale siempre.
    El cierre aplica la misma regla al revés (cierre_semanal/transicion.py: el relevo sale solo cuando esto dice que aquí no sale),
    y cierre_semanal/banco_transicion.py compara las dos.
    """
    plazos, config = plazos or {}, config or {}
    if cubierto(tipo, config.get("auditoria_cubre"), plazos.get("cubre_con")):
        return False, "lo cubre el bot de auditoría"
    if str(plazos.get("bot") or "recepcion") == "auditoria":
        if not config.get("transicion_auditoria"):
            return False, "del bot de auditoría (sin transición)"
        if (canal or "telegram") == "correo":
            return False, "del bot de auditoría (por correo)"
    return True, ""

log = logging.getLogger("turnos.avisos")
REINTENTOS_MIN = [0.17, 1, 5, 15, 60]
TEXTO_RETIRADO = "✓ Atendido."
TEXTO_REEMPLAZADO = "↓ Este aviso sigue más abajo."
# Etapa 5 (E4): los avisos que dejaron de existir; lo que quedó abierto de ellos se cierra al arrancar (cerrar_retirados).
TIPOS_RETIRADOS = ("turno.rechazado", "viaje.vencido", "entrega.incompleta", "entrega.sobrante", "entrada.ligada", "vinculo.nuevo", "respaldo.fallido", "conteo.tomado")


def sumar_horas_habiles(inicio, horas, cal=None):
    """
    inicio + `horas` horas contadas solo en días hábiles: un sábado, un domingo o un feriado (cal: {dias_sin_recepcion: {weekday},
    feriados: {date}}) no gasta horas. Viernes 11:00 + 24 h = lunes 11:00. Sin calendario, horas corridas.
    """
    restante = timedelta(hours=float(horas or 0))
    if not cal:
        return inicio + restante
    sin, feriados = set(cal.get("dias_sin_recepcion") or ()), set(cal.get("feriados") or ())
    t = inicio
    for _ in range(400):
        dia = t.date()
        manana = datetime.combine(dia + timedelta(days=1), time(0, 0), tzinfo=t.tzinfo)
        if dia.weekday() in sin or dia in feriados:
            t = manana
            continue
        if manana - t >= restante:
            return t + restante
        restante -= manana - t
        t = manana
    return t


def componer(mensaje, con_almacen=False, almacen="", prefijo="", sufijo=""):
    """
    El texto de Telegram de un mensaje: str crudo tal cual; dict {linea1, linea2} como «<b>linea1</b>\\nlinea2 [· almacén N] [· sufijo]»;
    dict {texto} crudo. `prefijo` va delante de todo («(auditoría) »).
    """
    if mensaje is None:
        return prefijo
    if isinstance(mensaje, str):
        return prefijo + mensaje
    if mensaje.get("texto"):
        return prefijo + str(mensaje["texto"])
    l1 = str(mensaje.get("linea1") or "").strip()
    l2 = str(mensaje.get("linea2") or "").strip()
    if con_almacen and almacen and not re.search(r"\b(al|del) %s\b" % re.escape(str(almacen)), l1):   # 05/11: «viene al 101» ya lo dice
        l2 = (l2 + " · " if l2 else "") + "almacén " + str(almacen)
    if sufijo:
        l2 = (l2 + " · " if l2 else "") + sufijo
    return prefijo + ("<b>%s</b>" % l1 if l1 else "") + (("\n" + l2) if l2 else "")


class Avisador:
    def __init__(self, repo_id, repo_av, plazos, salida, reintentos_min=None, puertas=(), calendario=None, config=None):
        self.ids = repo_id
        self.av = repo_av
        self.plazos = plazos                    # callable(tipo) -> lo de avisos.json para ese tipo (Parametros.plazos_aviso)
        self.salida = salida
        self.reintentos_min = reintentos_min
        self.puertas = [str(p) for p in (puertas or ())]
        self.calendario = calendario            # callable(almacen) -> {apertura, cierre, dias_sin_recepcion, feriados}
        self.config = config                    # callable() -> {transicion_auditoria, ...} (Parametros.avisos_config)

    def ahora(self):
        return self.av.ahora()

    def _decir_una_vez(self, que, error):
        """11/11/2026: una configuración que no se pudo leer ya no pasa en silencio. Se dice una vez por error, no en cada despacho."""
        dicho = self.__dict__.setdefault("_dicho", {})
        if dicho.get(que) != repr(error):
            dicho[que] = repr(error)
            log.error("%s no se pudo leer (%s): valen los valores por omisión hasta que se corrija", que, str(error)[:160])

    def _config(self):
        try:
            return (self.config() if self.config else None) or {}
        except Exception as e:  # noqa: BLE001
            self._decir_una_vez("la configuración de los avisos (avisos.json)", e)
            return {}

    def _calendario(self, almacen):
        if not self.calendario or not almacen:
            return None
        try:
            return self.calendario(almacen)
        except Exception as e:  # noqa: BLE001
            self._decir_una_vez("el calendario del almacén %s (almacenes.json)" % almacen, e)
            return None

    # ── el texto por destinatario ──────────────────────────────────────────
    def muestra_almacen(self, perfil, almacen=""):
        """El almacén va en la línea 2 salvo que la persona tenga exactamente esa puerta de recepción y ninguna otra."""
        mios = [a for a in (perfil.get("almacenes") or []) if (not self.puertas or a in self.puertas)]
        return not (len(mios) == 1 and (not almacen or mios[0] == str(almacen)))

    def texto_para(self, mensaje, perfil, almacen="", prefijo="", sufijo=""):
        return componer(mensaje, self.muestra_almacen(perfil, almacen), almacen, prefijo, sufijo)

    # ── emitir ─────────────────────────────────────────────────────────────
    def emitir(self, tipo, entidad, entidad_id, almacen="", texto="", botones=None, regla=None, datos=None, canal=None,
               destinatarios=None, html=None, excluir=(), suena=None, adjuntos=None, ademas=(), encargado=None, sustituto=None,
               recordar_min=None, texto_recordatorio=None):
        """
        Crea el evento y programa: el aviso a cada destinatario ahora (con el texto de esa persona), el recordatorio a los
        mismos a los recordar_min y el escalamiento a escalar_a a los escalar_min / escalar_habiles_h (si el tipo los tiene).
        `texto`: str crudo o dict {linea1, linea2}. `regla` o `destinatarios` (lista de perfiles) pisan el `para` de avisos.json.
        `excluir`: usuario_ids que no reciben el aviso (quien acaba de hacer el paso anterior en la mini app). `suena` pisa el del
        archivo. `adjuntos`: [{tipo: foto|documento, id, rec_id, nombre}]. `ademas`: usuario_ids que lo reciben aunque la regla no
        los nombre (05/11: quien crea el conduce recibe su PDF para imprimirlo, sea cual sea su rol). `encargado`: de los encargados, solo
        ese usuario (06/11: el que confirmó la llegada); si ya no tiene vínculo activo, los demás. `sustituto`: en lugar de los encargados, ese
        usuario (07/11: quien contó y confirmó por ausencia de los encargados). `recordar_min` y `texto_recordatorio` pisan el plazo y el texto
        del recordatorio (07/11: lo sin OC con el camión en el patio). Devuelve (evento_id, cuántos avisos inmediatos).
        """
        ahora = self.ahora()
        plazos = dict(self.plazos(tipo) or {})
        eid = self.av.crear_evento(tipo, entidad, entidad_id, almacen, datos)
        # etapa 6 (F0 y F6): la transición aviso por aviso. Lo que ya cubre el bot de auditoría (el cierre), y lo suyo cuando ya no
        # hay transición, queda registrado (para las vistas aud) y no sale nada.
        sale, por_que = sale_por_el_servicio(tipo, plazos, self._config(), canal)
        if not sale:
            log.info("evento %s (%s %s): %s: registrado sin avisos", tipo, entidad, entidad_id, por_que)
            return eid, 0
        perfiles = self.ids.perfiles()
        prefijo = ""
        if str(plazos.get("bot") or "recepcion") == "auditoria":
            prefijo = "(auditoría) "
            destinatarios = I.destinatarios(perfiles, {"rol": "ADMIN", "almacen": almacen, "canal": "telegram"})
            canales = ["telegram"]
            plazos.update(recordar_min=None, escalar_min=None, escalar_habiles_h=None)
        else:
            canales = list(plazos.get("canales") or [canal or "telegram"])
        if regla is None and destinatarios is None:
            regla = dict(plazos.get("para") or {})
        if encargado and regla is not None:
            regla = dict(regla, encargado=str(encargado))
        if sustituto and regla is not None:
            regla = dict(regla, sustituto=str(sustituto))
        if recordar_min is not None:
            plazos["recordar_min"] = recordar_min
        excl = {str(x) for x in (excluir or ())}
        suena_ = bool(plazos.get("suena", True)) if suena is None else bool(suena)
        # E3: los adjuntos van siempre con el correo; por Telegram solo si el evento lo dice (adjuntos_telegram: el conduce como documento).
        adj_tg = adjuntos if (adjuntos and plazos.get("adjuntos_telegram")) else None
        n = 0
        for c in canales:
            if destinatarios is not None:
                gente = [p for p in destinatarios if p]
            else:
                r = dict(regla or {})
                r["canal"] = c
                if almacen and "almacen" not in r:
                    r["almacen"] = almacen
                gente = I.destinatarios(perfiles, r)
            ya = {p["usuario_id"] for p in gente if p}
            gente = list(gente) + [p for p in perfiles if str(p.get("usuario_id")) in {str(x) for x in (ademas or ())} and p["usuario_id"] not in ya
                                   and p.get("activo", True) is not False]
            for p in gente:
                if p["usuario_id"] in excl:
                    continue
                direccion = p.get("telegram_id") if c == "telegram" else p.get("correo")
                if not direccion:
                    continue
                t = self.texto_para(texto, p, almacen, prefijo)
                self.av.programar(eid, p["usuario_id"], c, direccion, "aviso", t, botones, ahora, html=html, suena=suena_, adjuntos=(adjuntos if c == "correo" else adj_tg))
                n += 1
                if c == "telegram" and plazos.get("recordar_min"):
                    t_rec = self.texto_para(texto_recordatorio, p, almacen, prefijo) if texto_recordatorio is not None else t
                    self.av.programar(eid, p["usuario_id"], c, direccion, "recordatorio", t_rec, botones, ahora + timedelta(minutes=float(plazos["recordar_min"])),
                                      suena=True, adjuntos=adj_tg)
        cuando, etiqueta = self._escalamiento(plazos, ahora, almacen)
        if cuando and plazos.get("escalar_a"):
            regla_esc = dict(plazos["escalar_a"])
            regla_esc["canal"] = "telegram"
            if almacen:
                regla_esc.setdefault("almacen", almacen)
            for p in I.destinatarios(perfiles, regla_esc):
                if p.get("telegram_id"):
                    self.av.programar(eid, p["usuario_id"], "telegram", p["telegram_id"], "escalamiento", self.texto_para(texto, p, almacen, prefijo, etiqueta),
                                      botones, cuando, suena=True, adjuntos=adj_tg)
        if n == 0:
            log.warning("evento %s (%s %s) sin destinatarios: %s", tipo, entidad, entidad_id, regla if destinatarios is None else "lista vacía")
            if plazos.get("informativo"):           # E3: un informativo sin nadie a quien avisar no se queda abierto para siempre
                self.av.atender_evento(eid, "sistema", "sin_destinatarios")
        return eid, n

    def reprogramar_recordatorio(self, evento_id, minutos, texto=None):
        """
        07/11: el recordatorio de un evento pasa a `minutos` desde que nació (con `texto` si se da; si no, el del aviso). Lo pendiente
        se cancela; si esa hora ya pasó, no queda recordatorio. Va a los que recibieron el aviso por Telegram. Devuelve cuántos quedaron.
        """
        e = self.av.evento(evento_id)
        if not e or e.get("atendido_en"):
            return 0
        self.av.cancelar_pendientes(evento_id, clase="recordatorio")
        creado = e.get("creado_en")
        if isinstance(creado, str):
            creado = datetime.fromisoformat(creado)
        cuando = creado + timedelta(minutes=float(minutos))
        if cuando <= self.ahora():
            return 0
        perfiles = {p["usuario_id"]: p for p in self.ids.perfiles()}
        n = 0
        for a in self.av.avisos_de(evento_id):
            if a["clase"] != "aviso" or a["canal"] != "telegram":
                continue
            p = perfiles.get(str(a["destinatario_id"]))
            if not p or not p.get("telegram_id"):
                continue
            t = self.texto_para(texto, p, e.get("almacen") or "") if texto is not None else a["texto"]
            self.av.programar(evento_id, p["usuario_id"], "telegram", p["telegram_id"], "recordatorio", t, a.get("botones"), cuando, suena=True)
            n += 1
        return n

    def _escalamiento(self, plazos, ahora, almacen):
        """(cuándo, etiqueta de la línea 2) del escalamiento, o (None, '')."""
        if plazos.get("escalar_habiles_h"):
            h = float(plazos["escalar_habiles_h"])
            return sumar_horas_habiles(ahora, h, self._calendario(almacen)), "sin atender hace %g h hábiles" % h
        if plazos.get("escalar_min"):
            m = float(plazos["escalar_min"])
            return ahora + timedelta(minutes=m), "sin atender hace %d min" % int(m)
        return None, ""

    def avisar_a(self, tipo, entidad, entidad_id, usuario_id, texto, botones=None, almacen="", datos=None, adjuntos=None):
        """Un aviso a una persona concreta (p. ej. el enlace de la PC o un error para quien lo pidió)."""
        p = self.ids.perfil(usuario_id)
        return self.emitir(tipo, entidad, entidad_id, almacen, texto, botones, destinatarios=[p] if p else [], datos=datos, adjuntos=adjuntos)

    # ── atender ────────────────────────────────────────────────────────────
    def atender(self, evento_id, por, accion, edicion=None):
        """
        Cierra el evento: cancela lo pendiente; el mensaje de quien actuó (`por`) se edita a `edicion` (la línea gris, sin
        botones) y los de los demás se borran (si Telegram lo niega, se editan a esa misma línea). E3: un evento informativo
        (una etapa a la oficina) no lo atiende nadie: se cierra solo cuando salió; si alguien cierra «todo lo del turno»
        antes de que saliera, el anuncio sigue su camino.
        """
        e = self.av.evento(evento_id)
        if e and not e.get("atendido_en") and (self.plazos(e.get("tipo")) or {}).get("informativo"):
            return "informativo"
        estado, visibles = self.av.atender_evento(evento_id, por, accion)
        if estado == "ok":
            ahora = self.ahora()
            gris = edicion or TEXTO_RETIRADO
            # 04/11: la línea de quien actuó dice «usted» («✓ Lo tomó usted»); a los demás, quién fue. Las que ya están en tercera
            # persona («Turno 2 · el chofer se fue a las 09:40») sirven para todos.
            otros = (edicion if "usted" not in edicion else self._gris_de_otro(por, ahora)) if edicion else TEXTO_RETIRADO
            for a in visibles:
                mio = bool(edicion) and str(a["destinatario_id"]) == str(por)
                self.av.programar(evento_id, a["destinatario_id"], a["canal"], a["direccion"], "edicion" if mio else "borrado", gris if mio else otros, None, ahora,
                                  mensaje_id=a["mensaje_id"], suena=False)
        return estado

    def _gris_de_otro(self, por, ahora):
        """
        La línea gris de los demás si Telegram no deja borrarles el mensaje (más de 48 h): «✓ Atendido por Clara Inventada · 09:30».
        Hasta el 04/11 se les ponía la de quien actuó («✓ Lo atiende usted»), que a ellos les decía algo falso.
        """
        try:
            nombre = (self.ids.perfil(por) or {}).get("nombre") if por else None
        except Exception:  # noqa: BLE001
            nombre = None
        return "✓ Atendido por %s · %s" % (escape(nombre), ahora.strftime("%H:%M")) if nombre else TEXTO_RETIRADO

    def reemitir(self, evento_id, suena=True, sufijo=""):
        """
        «Le toca» (etapa 5): el aviso vuelve a salir abajo, con sonido, a quienes ya lo tenían (el anterior se borra); los
        avisos todavía pendientes salen con ese sonido. Devuelve cuántos mensajes se reenvían.
        """
        e = self.av.evento(evento_id)
        if not e or e.get("atendido_en"):
            return 0
        ahora = self.ahora()
        n = 0
        for v in self.av.visibles(evento_id):
            self.av.programar(evento_id, v["destinatario_id"], "telegram", v["direccion"], "borrado", TEXTO_REEMPLAZADO, None, ahora, mensaje_id=v["mensaje_id"], suena=False)
            t = v["texto"] + ((" · " + sufijo) if sufijo else "")
            self.av.programar(evento_id, v["destinatario_id"], "telegram", v["direccion"], "aviso", t, v.get("botones"), ahora, suena=suena, adjuntos=v.get("adjuntos"))
            n += 1
        self.av.poner_suena(evento_id, suena)
        return n

    def despertar(self, evento_id):
        """«Le toca» (etapa 5): si el aviso salió sin sonido, vuelve a salir con sonido; si todavía no salió, saldrá con sonido."""
        if any(not v.get("suena", True) for v in self.av.visibles(evento_id)):
            return self.reemitir(evento_id, suena=True)
        return int(self.av.poner_suena(evento_id, True) or 0)

    def cerrar_retirados(self, tipos=TIPOS_RETIRADOS, accion="etapa5"):
        """E4: al arrancar, los eventos abiertos de tipos que ya no existen se cierran (atendido_con = etapa5) y sus mensajes quedan en la línea gris."""
        n = 0
        for tipo in tipos:
            for e in self.av.eventos_abiertos(tipo=tipo):
                estado, visibles = self.av.atender_evento(e["evento_id"], "sistema", accion)
                if estado != "ok":
                    continue
                ahora = self.ahora()
                for a in visibles:
                    self.av.programar(e["evento_id"], a["destinatario_id"], a["canal"], a["direccion"], "edicion", TEXTO_RETIRADO, None, ahora, mensaje_id=a["mensaje_id"], suena=False)
                n += 1
        return n

    # ── despachar ──────────────────────────────────────────────────────────
    def _retirar_previos(self, a, r=None):
        """Antes de un recordatorio o un escalamiento: el mensaje anterior de esa persona se borra (o se edita si no se puede)."""
        for v in self.av.visibles(a["evento_id"], a["destinatario_id"]):
            if v["aviso_id"] == a["aviso_id"]:
                continue
            try:
                res = self.salida.borrar(dict(v, texto=TEXTO_REEMPLAZADO))
            except Exception as e:  # noqa: BLE001
                log.warning("no se pudo retirar el aviso %s antes del %s: %s", v["aviso_id"], a["clase"], e)
                continue
            if res.ok:
                self.av.marcar_retirado(v["aviso_id"])
                if r is not None:
                    r["borrados"] += 1

    def despachar(self, limite=50):
        """Manda lo que toca. Devuelve {enviados, fallidos, reintentos, editados, borrados}."""
        r = {"enviados": 0, "fallidos": 0, "reintentos": 0, "editados": 0, "borrados": 0}
        for a in self.av.pendientes(self.ahora(), limite):
            try:
                if a["clase"] == "edicion":
                    res = self.salida.editar(a)
                elif a["clase"] == "borrado":
                    res = self.salida.borrar(a)
                else:
                    if a["clase"] in ("recordatorio", "escalamiento") and a["canal"] == "telegram":
                        self._retirar_previos(a, r)
                    res = self.salida.enviar(a)
            except Exception as e:  # noqa: BLE001
                res = type("R", (), {"ok": False, "mensaje_id": None, "error": ("salida: %s" % e)[:300], "reintentar_seg": 60})()
            if res.ok:
                self.av.marcar_enviado(a["aviso_id"], res.mensaje_id)
                if a["clase"] in ("edicion", "borrado"):
                    self.av.retirar_mensaje(a["evento_id"], a["mensaje_id"])
                    r["editados" if a["clase"] == "edicion" else "borrados"] += 1
                else:
                    r["enviados"] += 1
                # 21/10: un evento informativo (avisos.json: "informativo": true) no espera a nadie: cuando salió su último aviso, se cierra solo
                # y no se queda en «pendientes». Lo que pide una acción sigue abierto hasta que alguien actúe.
                if a["clase"] == "aviso" and (self.plazos(a.get("tipo")) or {}).get("informativo") and self.av.pendientes_del_evento(a["evento_id"]) == 0:
                    self.av.atender_evento(a["evento_id"], "sistema", "informativo")
                continue
            esperas = self.reintentos_min or (self.plazos("_reintentos") or {}).get("reintentos_min") or REINTENTOS_MIN
            if res.reintentar_seg is None or a["intentos"] + 1 >= len(esperas):
                self.av.marcar_fallo(a["aviso_id"], res.error, None)
                r["fallidos"] += 1
                log.error("aviso %s (%s a %s) fallido: %s", a["aviso_id"], a["clase"], a["destinatario_id"], res.error)
                try:
                    self.ids.error("aviso %s" % a["aviso_id"], res.error)
                except Exception:  # noqa: BLE001
                    pass
            else:
                espera = max(float(res.reintentar_seg) / 60.0, float(esperas[a["intentos"] + 1]))
                self.av.marcar_fallo(a["aviso_id"], res.error, self.ahora() + timedelta(minutes=espera))
                r["reintentos"] += 1
        return r
