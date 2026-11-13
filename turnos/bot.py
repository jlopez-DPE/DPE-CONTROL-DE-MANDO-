# -*- coding: utf-8 -*-
"""
bot.py - El bot de recepción: el único receptor de Telegram (corte 2, F1; ajuste 1 del visto bueno).

Recibe comandos y botones (callback_query) por getUpdates en desarrollo o por el webhook propio del
servicio en producción, y los convierte en acciones del servicio. Siempre contesta el botón
(answerCallbackQuery). No decide nada del proceso: llama a las acciones registradas por los módulos
(F3 en adelante registran «tomar», «aprobar»…); aquí viven solo las de identidad.

    /start [v_123456]   saludo; con código, vincula
    /vincular 123456    vincula este Telegram con el usuario del código
    /pendientes         lo que este usuario tiene por hacer (eventos abiertos con sus botones)
    /pc                 un enlace de un solo uso para seguir en el navegador de la PC
    /ayuda              los comandos
"""
import logging
import threading
import time

import identidad as I
from telegram_api import ErrorTelegram, escapar

log = logging.getLogger("turnos.bot")
CLAVE_OFFSET = "telegram_offset"


class Bot:
    def __init__(self, api, ids, avisador, meta, base_url="", bot_username="", repo_av=None):
        self.api = api
        self.ids = ids
        self.avisador = avisador
        self.meta = meta                      # algo con meta_leer / meta_poner (el Almacen): el offset de getUpdates
        self.base_url = (base_url or "").rstrip("/")
        self.bot_username = bot_username
        self.av = repo_av or (avisador.av if avisador else None)
        self.acciones = {}
        self.registrar_accion("nada", lambda perfil, datos, ctx: {"texto": "Listo."})

    def registrar_accion(self, nombre, fn):
        """fn(perfil, datos, ctx) -> {texto, alerta?, evento_id?, edicion?}. ctx: {telegram_id, chat_id, mensaje_id, update}."""
        self.acciones[nombre] = fn

    # ── entrada ────────────────────────────────────────────────────────────
    def procesar_update(self, u):
        """Un update de Telegram (dict). Devuelve un texto corto de lo que pasó, para el registro."""
        try:
            if "callback_query" in u:
                return self._boton(u["callback_query"])
            m = u.get("message") or u.get("edited_message")
            if m and m.get("text"):
                return self._mensaje(m)
            return "ignorado"
        except ErrorTelegram as e:
            log.warning("telegram al contestar: %s", e)
            return "error telegram: %s" % e.descripcion
        except Exception as e:  # noqa: BLE001
            log.exception("procesando update")
            try:
                self.ids.error("bot", repr(e))
            except Exception:  # noqa: BLE001
                pass
            return "error: %s" % e

    def _mensaje(self, m):
        chat_id = m["chat"]["id"]
        desde = m.get("from") or {}
        texto = (m.get("text") or "").strip()
        partes = texto.split(None, 1)
        comando = partes[0].lower().split("@")[0] if partes else ""
        arg = partes[1].strip() if len(partes) > 1 else ""
        perfil = self.ids.perfil_por_telegram(desde.get("id") or chat_id)
        if comando == "/start":
            if arg.startswith("v_"):
                return self._vincular(chat_id, desde, arg[2:])
            if perfil:
                self._decir(chat_id, "Hola, %s. Este Telegram ya está vinculado como <b>%s</b>%s.\n%s"
                            % (escapar(desde.get("first_name") or ""), escapar(perfil["nombre"]), self._rol_texto(perfil), self._ayuda(perfil)))
                return "start vinculado"
            self._decir(chat_id, "Hola. Este es el bot de recepción. Para usarlo, pida un código al administrador y mande:\n<code>/vincular 123456</code>")
            return "start sin vínculo"
        if comando == "/vincular":
            return self._vincular(chat_id, desde, arg)
        if comando == "/ayuda" or comando == "/help":
            self._decir(chat_id, self._ayuda(perfil))
            return "ayuda"
        if not perfil:
            self._decir(chat_id, "Este Telegram no está vinculado. Pida un código al administrador y mande <code>/vincular 123456</code>.")
            return "sin vínculo"
        if comando == "/pendientes":
            return self._pendientes(chat_id, perfil)
        if comando == "/pc":
            return self._enlace_pc(chat_id, perfil)
        self._decir(chat_id, "No entendí. " + self._ayuda(perfil))
        return "desconocido"

    def _boton(self, cq):
        cq_id = cq.get("id")
        desde = cq.get("from") or {}
        msg = cq.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id") or desde.get("id")
        datos = str(cq.get("data") or "")
        accion, _, resto = datos.partition(":")
        perfil = self.ids.perfil_por_telegram(desde.get("id"))
        if not perfil:
            self._contestar(cq_id, "Este Telegram no está vinculado.", alerta=True)
            return "botón sin vínculo"
        fn = self.acciones.get(accion)
        if not fn:
            self._contestar(cq_id, "Ese botón ya no está disponible.", alerta=True)
            return "botón desconocido: " + accion
        ctx = {"telegram_id": desde.get("id"), "chat_id": chat_id, "mensaje_id": msg.get("message_id"), "update": cq}
        try:
            r = fn(perfil, resto, ctx) or {}
        except Exception as e:  # noqa: BLE001
            log.exception("acción %s", accion)
            self._contestar(cq_id, "No se pudo: %s" % str(e)[:150], alerta=True)
            return "acción %s falló" % accion
        self._contestar(cq_id, (r.get("texto") or "Hecho.")[:200], alerta=bool(r.get("alerta")))
        if r.get("evento_id") and self.avisador:
            self.avisador.atender(r["evento_id"], perfil["usuario_id"], accion, r.get("edicion"))
        return "botón %s: %s" % (accion, (r.get("texto") or "")[:60])

    # ── comandos de identidad ──────────────────────────────────────────────
    def _vincular(self, chat_id, desde, codigo):
        codigo = (codigo or "").strip()
        if not codigo.isdigit() or len(codigo) != 6:
            self._decir(chat_id, "El código son 6 dígitos: <code>/vincular 123456</code>.")
            return "vincular: código mal escrito"
        estado, v = self.ids.canjear_codigo(codigo, desde.get("id") or chat_id, I.nombre_telegram(desde))
        textos = {"no_existe": "Ese código no existe. Pida uno nuevo al administrador.",
                  "usado": "Ese código ya se usó. Pida uno nuevo.",
                  "vencido": "Ese código venció (duran 15 minutos). Pida uno nuevo.",
                  "usuario_inactivo": "Ese usuario está inactivo en el WMS.",
                  "telegram_ocupado": "Este Telegram ya está vinculado a otro usuario. Un administrador tiene que desvincularlo primero."}
        if estado != "ok":
            self._decir(chat_id, textos.get(estado, "No se pudo vincular."))
            return "vincular: " + estado
        perfil = self.ids.perfil(v["usuario_id"])
        self._decir(chat_id, "Listo: este Telegram quedó vinculado como <b>%s</b>%s.\n%s" % (escapar(perfil["nombre"]), self._rol_texto(perfil), self._ayuda(perfil)))
        # Etapa 5 (E4): el vínculo nuevo ya no avisa al ADMIN: queda en la bitácora y en «Vínculos y funciones».
        return "vinculado " + perfil["usuario_id"]

    def _pendientes(self, chat_id, perfil):
        lista = self.av.pendientes_de_usuario(perfil["usuario_id"]) if self.av else []
        if not lista:
            self._decir(chat_id, "No tiene nada pendiente.")
            return "pendientes: 0"
        for e in lista[:10]:
            botones = None
            if e.get("botones"):
                import json
                try:
                    bs = e["botones"] if isinstance(e["botones"], list) else json.loads(e["botones"])
                    botones = [[{"texto": b["texto"], "datos": (str(b.get("accion") or "") + ":" + str(b.get("datos") or "")).rstrip(":")}] for b in bs]
                except (ValueError, KeyError, TypeError):
                    botones = None
            self.api.send_message(chat_id, e["texto"], botones)
        if len(lista) > 10:
            self._decir(chat_id, "… y %d más. Véalos en la mini app." % (len(lista) - 10))
        return "pendientes: %d" % len(lista)

    def _enlace_pc(self, chat_id, perfil):
        token = self.ids.crear_enlace_pc(perfil["usuario_id"])
        enlace = "%s/app/pc/%s" % (self.base_url, token) if self.base_url else "/app/pc/" + token
        self._decir(chat_id, "Enlace de un solo uso, vale 10 minutos. Ábralo en el navegador de la PC:\n%s" % escapar(enlace))
        return "enlace pc"

    def _ayuda(self, perfil):
        if not perfil:
            return "Comandos: /vincular 123456 · /ayuda"
        return "Comandos: /pendientes (lo que tiene por hacer) · /pc (seguir en la PC) · /ayuda"

    def _rol_texto(self, perfil):
        partes = []
        if perfil.get("rol"):
            partes.append(perfil["rol"])
        if perfil.get("almacenes"):
            partes.append("almacenes " + ", ".join(perfil["almacenes"]))
        if perfil.get("funciones"):
            partes.append("funciones " + ", ".join(sorted(perfil["funciones"])))
        return (" (" + " · ".join(partes) + ")") if partes else ""

    def _decir(self, chat_id, texto):
        self.api.send_message(chat_id, texto)

    def _contestar(self, cq_id, texto, alerta=False):
        try:
            self.api.answer_callback_query(cq_id, texto, alerta)
        except ErrorTelegram as e:
            log.warning("answerCallbackQuery: %s", e)

    # ── getUpdates (desarrollo) ────────────────────────────────────────────
    def correr_polling(self, detener=None, espera_larga=25):
        """Lee updates sin parar hasta que `detener` (threading.Event) se active. El offset se guarda en meta."""
        detener = detener or threading.Event()
        offset = None
        try:
            v = self.meta.meta_leer(CLAVE_OFFSET) if self.meta else None
            offset = int(v) if v else None
        except (TypeError, ValueError):
            offset = None
        try:
            self.api.delete_webhook()            # en desarrollo manda getUpdates; un webhook viejo lo bloquearía
        except ErrorTelegram as e:
            log.warning("deleteWebhook: %s", e)
        fallos = 0
        while not detener.is_set():
            try:
                for u in self.api.get_updates(offset=offset, timeout=espera_larga):
                    r = self.procesar_update(u)
                    log.info("update %s: %s", u.get("update_id"), r)
                    offset = int(u["update_id"]) + 1
                    if self.meta:
                        self.meta.meta_poner(CLAVE_OFFSET, offset)
                fallos = 0
                if self.meta and hasattr(self.meta, "ahora"):          # etapa 5 (E6): /salud sabe cuándo fue el último getUpdates bueno
                    try:
                        self.meta.meta_poner("telegram_ultimo_en", self.meta.ahora().isoformat(timespec="seconds"))
                    except Exception:  # noqa: BLE001
                        pass
            except ErrorTelegram as e:
                fallos += 1
                log.warning("getUpdates: %s (espera %d s)", e, min(60, 5 * fallos))
                detener.wait(min(60, 5 * fallos))
            except Exception:  # noqa: BLE001
                fallos += 1
                log.exception("polling")
                detener.wait(min(60, 5 * fallos))

    def una_vuelta(self, offset=None):
        """Para las pruebas: lee una vez y procesa. Devuelve (offset siguiente, resultados)."""
        res = []
        for u in self.api.get_updates(offset=offset, timeout=0):
            res.append(self.procesar_update(u))
            offset = int(u["update_id"]) + 1
        return offset, res


def hilo_despachador(avisador, segundos, detener, log_=None):
    """El hilo que manda los avisos pendientes cada `segundos`."""
    log_ = log_ or log
    while not detener.is_set():
        try:
            r = avisador.despachar()
            if r["enviados"] or r["fallidos"] or r["editados"]:
                log_.info("avisos: %s", r)
        except Exception:  # noqa: BLE001
            log_.exception("despachador")
        detener.wait(segundos)
    return True


def _esperar(seg):
    time.sleep(seg)
