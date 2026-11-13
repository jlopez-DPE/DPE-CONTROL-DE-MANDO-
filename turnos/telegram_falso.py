# -*- coding: utf-8 -*-
"""
telegram_falso.py - Un Telegram de mentira para los bancos (corte 2, F1; etapa 5).

    with TelegramFalso() as tg:
        api = TelegramAPI("123:prueba", base_url=tg.url)
        tg.llega_mensaje(chat_id=5551, texto="/start")            # el usuario escribe
        tg.llega_boton(chat_id=5551, mensaje_id=1, datos="tomar:abc")
        ... el bot hace api.get_updates() y responde ...
        tg.enviados   -> [{chat_id, text, reply_markup, message_id, disable_notification, documento?}]
        tg.editados   -> [{chat_id, message_id, text, reply_markup}]
        tg.borrados   -> [{chat_id, message_id}]                   (etapa 5: deleteMessage)
        tg.documentos -> [{chat_id, message_id, nombre, tipo, bytes, caption, disable_notification}]   (sendDocument)
        tg.respuestas -> [{callback_query_id, text, show_alert}]
        tg.no_borrables.add(message_id)   simula un mensaje de más de 48 h: deleteMessage contesta 400
        tg.vivos()    -> los mensajes que siguen en los chats (enviados menos borrados), por chat

Es un servidor HTTP en 127.0.0.1 con el mismo contrato que api.telegram.org: /bot<token>/<metodo>
con JSON o multipart. Devuelve message_id crecientes y, con `fallar_veces`, simula caídas (HTTP 502)
para probar los reintentos. `getUpdates` entrega lo que se inyectó y respeta `offset`.
"""
import json
import threading
from email.parser import BytesParser
from email.policy import default as POLITICA
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class TelegramFalso:
    def __init__(self, token="123456:prueba"):
        self.token = token
        self.enviados, self.editados, self.borrados, self.documentos, self.respuestas, self.llamadas = [], [], [], [], [], []
        self.no_borrables = set()
        self.updates = []
        self._update_id = 100
        self._message_id = 0
        self.fallar_veces = 0
        self.webhook = None
        self._lock = threading.Lock()
        falso = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                largo = int(self.headers.get("Content-Length") or 0)
                crudo = self.rfile.read(largo) if largo else b""
                tipo = self.headers.get("Content-Type") or ""
                if tipo.startswith("multipart/form-data"):
                    cuerpo = falso._multipart(tipo, crudo)
                else:
                    cuerpo = json.loads(crudo or b"{}")
                partes = self.path.strip("/").split("/", 1)
                if partes[0] != "bot" + falso.token:
                    return self._json(401, {"ok": False, "error_code": 401, "description": "Unauthorized"})
                metodo = partes[1] if len(partes) > 1 else ""
                codigo, respuesta = falso._atender(metodo, cuerpo)
                self._json(codigo, respuesta)

            def _json(self, codigo, obj):
                datos = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.url = "http://127.0.0.1:%d" % self._servidor.server_address[1]
        self._hilo = threading.Thread(target=self._servidor.serve_forever, daemon=True)
        self._hilo.start()

    @staticmethod
    def _multipart(tipo, crudo):
        """Un cuerpo multipart/form-data (sendDocument) -> {campo: valor | {nombre, tipo, datos}}."""
        msg = BytesParser(policy=POLITICA).parsebytes(b"Content-Type: " + tipo.encode("latin-1") + b"\r\n\r\n" + crudo)
        out = {}
        for parte in msg.iter_parts():
            nombre = parte.get_param("name", header="content-disposition")
            archivo = parte.get_filename()
            datos = parte.get_payload(decode=True) or b""
            if archivo:
                out[nombre] = {"nombre": archivo, "tipo": parte.get_content_type(), "datos": datos}
            else:
                v = datos.decode("utf-8")
                if nombre == "reply_markup":
                    try:
                        v = json.loads(v)
                    except ValueError:
                        pass
                elif nombre == "disable_notification":
                    v = v == "true"
                out[nombre] = v
        return out

    # ── lo que inyecta la prueba ───────────────────────────────────────────
    def _nuevo_update(self):
        self._update_id += 1
        return self._update_id

    def llega_mensaje(self, chat_id, texto, nombre="Prueba", username="prueba"):
        with self._lock:
            self.updates.append({"update_id": self._nuevo_update(),
                                 "message": {"message_id": self._siguiente_message_id(), "date": 1760000000, "text": texto,
                                             "chat": {"id": chat_id, "type": "private"},
                                             "from": {"id": chat_id, "is_bot": False, "first_name": nombre, "username": username}}})

    def llega_boton(self, chat_id, mensaje_id, datos, nombre="Prueba"):
        with self._lock:
            self._update_id += 1
            self.updates.append({"update_id": self._update_id,
                                 "callback_query": {"id": "cq%d" % self._update_id, "data": datos,
                                                    "from": {"id": chat_id, "is_bot": False, "first_name": nombre},
                                                    "message": {"message_id": mensaje_id, "chat": {"id": chat_id, "type": "private"}}}})

    def _siguiente_message_id(self):
        self._message_id += 1
        return self._message_id

    # ── lo que contesta ────────────────────────────────────────────────────
    def _atender(self, metodo, cuerpo):
        with self._lock:
            self.llamadas.append((metodo, cuerpo))
            if self.fallar_veces > 0 and metodo in ("sendMessage", "editMessageText", "deleteMessage", "sendDocument"):
                self.fallar_veces -= 1
                return 502, {"ok": False, "error_code": 502, "description": "Bad Gateway (simulado)"}
            if metodo == "getMe":
                return 200, {"ok": True, "result": {"id": 1, "is_bot": True, "first_name": "Bot de prueba", "username": "prueba_bot"}}
            if metodo == "getUpdates":
                offset = int(cuerpo.get("offset") or 0)
                pendientes = [u for u in self.updates if u["update_id"] >= offset]
                return 200, {"ok": True, "result": pendientes}
            if metodo == "sendMessage":
                if str(cuerpo.get("chat_id")) == "404":
                    return 403, {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
                mid = self._siguiente_message_id()
                self.enviados.append({"chat_id": cuerpo.get("chat_id"), "text": cuerpo.get("text"), "reply_markup": cuerpo.get("reply_markup"), "message_id": mid,
                                      "disable_notification": bool(cuerpo.get("disable_notification"))})
                return 200, {"ok": True, "result": {"message_id": mid, "chat": {"id": cuerpo.get("chat_id")}, "text": cuerpo.get("text")}}
            if metodo == "sendDocument":
                if str(cuerpo.get("chat_id")) == "404":
                    return 403, {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
                doc = cuerpo.get("document") or {}
                if not isinstance(doc, dict) or not doc.get("datos"):
                    return 400, {"ok": False, "error_code": 400, "description": "Bad Request: there is no document in the request"}
                mid = self._siguiente_message_id()
                d = {"chat_id": cuerpo.get("chat_id"), "message_id": mid, "nombre": doc.get("nombre"), "tipo": doc.get("tipo"), "bytes": len(doc["datos"]),
                     "caption": cuerpo.get("caption"), "disable_notification": bool(cuerpo.get("disable_notification")), "reply_markup": cuerpo.get("reply_markup")}
                self.documentos.append(d)
                self.enviados.append({"chat_id": cuerpo.get("chat_id"), "text": cuerpo.get("caption"), "reply_markup": cuerpo.get("reply_markup"), "message_id": mid,
                                      "disable_notification": bool(cuerpo.get("disable_notification")), "documento": doc.get("nombre")})
                return 200, {"ok": True, "result": {"message_id": mid, "chat": {"id": cuerpo.get("chat_id")}, "document": {"file_name": doc.get("nombre")}}}
            if metodo == "editMessageText":
                self.editados.append({"chat_id": cuerpo.get("chat_id"), "message_id": cuerpo.get("message_id"), "text": cuerpo.get("text"), "reply_markup": cuerpo.get("reply_markup")})
                return 200, {"ok": True, "result": {"message_id": cuerpo.get("message_id"), "text": cuerpo.get("text")}}
            if metodo == "deleteMessage":
                try:
                    mid = int(cuerpo.get("message_id"))
                except (TypeError, ValueError):
                    return 400, {"ok": False, "error_code": 400, "description": "Bad Request: message to delete not found"}
                if mid in self.no_borrables:
                    return 400, {"ok": False, "error_code": 400, "description": "Bad Request: message can't be deleted for everyone"}
                if not any(m["message_id"] == mid and str(m["chat_id"]) == str(cuerpo.get("chat_id")) for m in self.enviados):
                    return 400, {"ok": False, "error_code": 400, "description": "Bad Request: message to delete not found"}
                self.borrados.append({"chat_id": cuerpo.get("chat_id"), "message_id": mid})
                return 200, {"ok": True, "result": True}
            if metodo == "answerCallbackQuery":
                self.respuestas.append({"callback_query_id": cuerpo.get("callback_query_id"), "text": cuerpo.get("text"), "show_alert": cuerpo.get("show_alert")})
                return 200, {"ok": True, "result": True}
            if metodo == "setWebhook":
                self.webhook = cuerpo.get("url")
                return 200, {"ok": True, "result": True}
            if metodo == "deleteWebhook":
                self.webhook = None
                return 200, {"ok": True, "result": True}
            return 404, {"ok": False, "error_code": 404, "description": "Not Found: method " + metodo}

    def ultimo_mensaje(self, chat_id=None):
        for m in reversed(self.enviados):
            if chat_id is None or str(m["chat_id"]) == str(chat_id):
                return m
        return None

    def vivos(self, chat_id=None):
        """Los mensajes que siguen en el chat (enviados y no borrados), en orden; con chat_id, solo los de ese chat."""
        fuera = {(str(b["chat_id"]), int(b["message_id"])) for b in self.borrados}
        return [m for m in self.enviados if (str(m["chat_id"]), int(m["message_id"])) not in fuera and (chat_id is None or str(m["chat_id"]) == str(chat_id))]

    def botones_de(self, mensaje):
        return [b["callback_data"] for fila in ((mensaje or {}).get("reply_markup") or {}).get("inline_keyboard", []) for b in fila if "callback_data" in b]

    def cerrar(self):
        self._servidor.shutdown()
        self._servidor.server_close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrar()
        return False
