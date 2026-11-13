# -*- coding: utf-8 -*-
"""
telegram_api.py - El cliente del Bot API de Telegram, con la biblioteca estándar y nada más (corte 2, F1; etapa 5).

    api = TelegramAPI(token)                       habla con https://api.telegram.org
    api = TelegramAPI(token, base_url=...)         o con un Telegram simulado (telegram_falso.py)

Métodos usados por el servicio: get_me, get_updates (espera larga), send_message (con teclado en línea y
disable_notification), edit_message_text, delete_message, send_document (multipart), answer_callback_query,
set_webhook, delete_webhook. Todos devuelven el `result` de Telegram o lanzan ErrorTelegram con el código y la
descripción. Nunca registra el token: los errores lo tapan.

La conexión se mantiene abierta por hilo (keep-alive) y se rehace sola si se cae: la red de la
oficina corta a veces el saludo TLS con api.telegram.org (19/10/2026, uno de cada tres intentos), y
con la conexión viva el getUpdates de cada 25 s no vuelve a saludar. Si aun así falla, insiste tres
veces antes de rendirse.
"""
import http.client
import json
import threading
import time
import uuid
from urllib.parse import urlsplit

API = "https://api.telegram.org"


class ErrorTelegram(Exception):
    def __init__(self, metodo, codigo, descripcion, reintentar_en=None):
        super().__init__("%s: HTTP %s %s" % (metodo, codigo, descripcion))
        self.metodo, self.codigo, self.descripcion, self.reintentar_en = metodo, codigo, descripcion, reintentar_en


class TelegramAPI:
    REINTENTOS_RED = 3

    def __init__(self, token, base_url=API, espera=35):
        self.token = str(token or "")
        self.base_url = base_url.rstrip("/")
        self.espera = espera
        u = urlsplit(self.base_url)
        self._https = u.scheme == "https"
        self._host = u.hostname
        self._puerto = u.port or (443 if self._https else 80)
        self._local = threading.local()

    # ── la conexión persistente por hilo ───────────────────────────────────
    def _conexion(self):
        con = getattr(self._local, "con", None)
        if con is None:
            clase = http.client.HTTPSConnection if self._https else http.client.HTTPConnection
            con = clase(self._host, self._puerto, timeout=self.espera)
            self._local.con = con
        return con

    def _cerrar(self):
        con = getattr(self._local, "con", None)
        if con is not None:
            try:
                con.close()
            except Exception:  # noqa: BLE001
                pass
            self._local.con = None

    def _pedir(self, metodo, datos, tipo_contenido):
        ruta = "/bot%s/%s" % (self.token, metodo)
        cabeceras = {"Content-Type": tipo_contenido, "User-Agent": "recepcion-dpe/1.0", "Connection": "keep-alive"}
        ultimo = None
        for intento in range(self.REINTENTOS_RED):
            con = self._conexion()
            try:
                con.request("POST", ruta, body=datos, headers=cabeceras)
                resp = con.getresponse()
                crudo = resp.read()
                estado = resp.status
                if resp.getheader("Connection", "").lower() == "close":
                    self._cerrar()
            except (OSError, http.client.HTTPException) as e:
                self._cerrar()
                ultimo = e
                if intento + 1 < self.REINTENTOS_RED:
                    time.sleep(0.5 * (intento + 1))
                continue
            try:
                cuerpo = json.loads(crudo.decode("utf-8")) if crudo else {}
            except ValueError:
                cuerpo = {}
            if estado != 200 or not cuerpo.get("ok"):
                raise ErrorTelegram(metodo, cuerpo.get("error_code", estado), str(cuerpo.get("description") or resp.reason or "?")[:200],
                                    (cuerpo.get("parameters") or {}).get("retry_after"))
            return cuerpo.get("result")
        raise ErrorTelegram(metodo, 0, ("sin red o Telegram no responde (%d intentos): %s" % (self.REINTENTOS_RED, ultimo))[:200])

    def llamar(self, metodo, **params):
        datos = json.dumps({k: v for k, v in params.items() if v is not None}, ensure_ascii=False).encode("utf-8")
        return self._pedir(metodo, datos, "application/json; charset=utf-8")

    def llamar_multipart(self, metodo, campos, archivo):
        """
        Etapa 5: un método con un archivo (sendDocument). campos: {nombre: valor} (los dict van como JSON; None se omite);
        archivo: (campo, nombre_archivo, mime, bytes).
        """
        limite = "----recepcion" + uuid.uuid4().hex
        partes = []
        for k, v in campos.items():
            if v is None:
                continue
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            elif isinstance(v, bool):
                v = "true" if v else "false"
            partes.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n" % (limite, k)).encode("utf-8") + str(v).encode("utf-8") + b"\r\n")
        campo, nombre, mime, datos = archivo
        nombre = str(nombre or "archivo").replace("\"", "").replace("\r", "").replace("\n", "")
        partes.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n" % (limite, campo, nombre, mime or "application/octet-stream")).encode("utf-8")
                      + bytes(datos or b"") + b"\r\n")
        cuerpo = b"".join(partes) + ("--%s--\r\n" % limite).encode("utf-8")
        return self._pedir(metodo, cuerpo, "multipart/form-data; boundary=" + limite)

    # ── lo que usa el servicio ───────────────────────────────────────────
    def get_me(self):
        return self.llamar("getMe")

    def get_updates(self, offset=None, timeout=25):
        return self.llamar("getUpdates", offset=offset, timeout=timeout, allowed_updates=["message", "callback_query"]) or []

    def send_message(self, chat_id, texto, botones=None, parse_mode="HTML", disable_notification=False):
        """botones: [[{texto, datos}]] filas de botones en línea (callback_data) o {texto, url}. disable_notification: sin sonido."""
        return self.llamar("sendMessage", chat_id=chat_id, text=texto, parse_mode=parse_mode,
                           disable_web_page_preview=True, reply_markup=teclado(botones), disable_notification=True if disable_notification else None)

    def edit_message_text(self, chat_id, message_id, texto, botones=None, parse_mode="HTML"):
        # Sin botones (None o lista vacía) se quita el teclado del mensaje: el aviso ya se atendió.
        return self.llamar("editMessageText", chat_id=chat_id, message_id=message_id, text=texto, parse_mode=parse_mode,
                           disable_web_page_preview=True, reply_markup=teclado(botones) or {"inline_keyboard": []})

    def delete_message(self, chat_id, message_id):
        """Etapa 5: borra un mensaje del bot (Telegram solo lo permite hasta 48 h después; si no, 400)."""
        return self.llamar("deleteMessage", chat_id=chat_id, message_id=message_id)

    def send_document(self, chat_id, nombre, datos, mime="application/octet-stream", caption=None, botones=None, parse_mode="HTML", disable_notification=False):
        """Etapa 5: un documento (el conduce en PDF) con su texto como caption (hasta 1024 caracteres) y, si hace falta, botones."""
        campos = {"chat_id": chat_id, "caption": (caption or "")[:1024] or None, "parse_mode": parse_mode if caption else None,
                  "reply_markup": teclado(botones), "disable_notification": True if disable_notification else None}
        return self.llamar_multipart("sendDocument", campos, ("document", nombre, mime, datos))

    def answer_callback_query(self, callback_query_id, texto=None, alerta=False):
        return self.llamar("answerCallbackQuery", callback_query_id=callback_query_id, text=texto, show_alert=bool(alerta))

    def set_webhook(self, url, secreto=None):
        return self.llamar("setWebhook", url=url, secret_token=secreto, allowed_updates=["message", "callback_query"], drop_pending_updates=False)

    def delete_webhook(self):
        return self.llamar("deleteWebhook", drop_pending_updates=False)


def teclado(botones):
    """[[{texto, datos}|{texto, url}]] -> reply_markup de Telegram; None si no hay botones."""
    if not botones:
        return None
    filas = []
    for fila in botones:
        if isinstance(fila, dict):
            fila = [fila]
        f = []
        for b in fila:
            if b.get("url"):
                f.append({"text": b["texto"], "url": b["url"]})
            else:
                f.append({"text": b["texto"], "callback_data": str(b.get("datos") or "")[:64]})
        if f:
            filas.append(f)
    return {"inline_keyboard": filas} if filas else None


def escapar(texto):
    """Para parse_mode HTML: lo que escribe la gente va escapado."""
    return str(texto or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
