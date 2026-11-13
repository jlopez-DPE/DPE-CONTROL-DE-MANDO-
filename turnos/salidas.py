# -*- coding: utf-8 -*-
"""
salidas.py - Por dónde sale cada aviso (corte 2, F1; ajuste 2 del visto bueno; etapa 5).

Una sola interfaz, dos salidas:

    SalidaDesarrollo   Telegram directo (api.telegram.org o el simulado) y el correo a un archivo
                       HTML en turnos/datos/salida/ (aquí no hay n8n); los adjuntos del correo quedan en
                       una carpeta al lado.
    SalidaN8n          POST al webhook de n8n, que solo entrega por el canal que toque (Telegram o
                       correo) y devuelve el ID del mensaje. n8n no decide, no recuerda, no escala.
                       Los adjuntos viajan como URL (n8n los baja del servicio con la clave de la API).

    enviar(aviso) -> Resultado(ok, mensaje_id, error, reintentar_seg)    sendMessage, o sendDocument si lleva adjuntos
    editar(aviso) -> Resultado                                            editMessageText sin botones
    borrar(aviso) -> Resultado                                            deleteMessage; si Telegram lo niega (400), edita a aviso.texto

El aviso trae: canal, direccion (telegram_id o correo), texto, botones, suena, adjuntos, mensaje_id (al editar o borrar).
`Adjuntos` resuelve cada {tipo: foto|documento, id, rec_id, nombre} a bytes (resolver) o a su URL en la API.
"""
import json
import re
import urllib.error
import urllib.request
from collections import namedtuple
from pathlib import Path

from telegram_api import ErrorTelegram

Resultado = namedtuple("Resultado", "ok mensaje_id error reintentar_seg")
EXTENSIONES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}


def _botones_telegram(botones):
    """[{texto, accion, datos}] -> filas de botones para telegram_api.teclado (callback_data = accion:datos)."""
    filas = []
    for b in botones or []:
        if b.get("url"):
            filas.append([{"texto": b["texto"], "url": b["url"]}])
        else:
            datos = (str(b.get("accion") or "") + ":" + str(b.get("datos") or "")).rstrip(":")
            filas.append([{"texto": b["texto"], "datos": datos[:64]}])
    return filas


def ruta_adjunto(a):
    """La ruta en la API privada de un adjunto (para n8n): fotos y documentos de una REC."""
    tipo, id_, rec = str(a.get("tipo") or ""), str(a.get("id") or ""), str(a.get("rec_id") or "")
    if tipo == "foto_turno":                    # etapa 5 (E3): la foto de la factura que el chofer tomó en la puerta
        return ("/api/v1/turnos/%s/fotos/%s" % (a.get("turno_id"), id_)) if (id_ and a.get("turno_id")) else None
    if not id_ or not rec:
        return None
    if tipo == "foto":
        return "/api/v1/recs/%s/fotos/%s" % (rec, id_)
    if tipo == "documento":
        return "/api/v1/recs/%s/documentos/%s" % (rec, id_)
    return None


def nombre_archivo(a, mime=""):
    ext = EXTENSIONES.get(mime or a.get("mime") or "", "bin")
    n = str(a.get("nombre") or ("%s_%s.%s" % (a.get("tipo") or "adjunto", str(a.get("id") or "")[:8], ext)))
    return re.sub(r"[^A-Za-z0-9._-]+", "_", n)[:100]


class Adjuntos:
    """Los adjuntos de un aviso: bytes (Telegram directo, correo a archivo) o URL (n8n)."""

    def __init__(self, resolver=None, base_url=""):
        self.resolver = resolver            # callable(adjunto) -> {"nombre", "mime", "datos"} | None
        self.base_url = (base_url or "").rstrip("/")

    def bytes(self, lista):
        out = []
        for a in lista or []:
            try:
                r = self.resolver(a) if self.resolver else None
            except Exception:  # noqa: BLE001
                r = None
            if r and r.get("datos"):
                out.append({"nombre": nombre_archivo(dict(a, nombre=r.get("nombre") or a.get("nombre")), r.get("mime")), "mime": r.get("mime") or "application/octet-stream", "datos": r["datos"]})
        return out

    def urls(self, lista):
        out = []
        for a in lista or []:
            ruta = ruta_adjunto(a)
            if ruta:
                out.append({"nombre": nombre_archivo(a), "tipo": a.get("tipo"), "url": self.base_url + ruta})
        return out


class SalidaDesarrollo:
    def __init__(self, api, carpeta_correos, adjuntos=None):
        self.api = api
        self.carpeta = Path(carpeta_correos)
        self.adjuntos = adjuntos or Adjuntos()

    def _resultado_error(self, e):
        definitivo = e.codigo in (400, 403)          # chat inexistente, bot bloqueado, mensaje imposible: no se reintenta
        return Resultado(False, None, str(e)[:300], None if definitivo else (e.reintentar_en or 60))

    def enviar(self, aviso):
        archivos = self.adjuntos.bytes(aviso.get("adjuntos")) if aviso.get("adjuntos") else []
        if aviso["canal"] == "correo":
            return self._correo(aviso, archivos)
        silencio = not aviso.get("suena", True)
        try:
            chat = int(aviso["direccion"])
            botones = _botones_telegram(aviso.get("botones"))
            if archivos:
                primero = None
                for i, f in enumerate(archivos):
                    r = self.api.send_document(chat, f["nombre"], f["datos"], f["mime"], caption=aviso["texto"] if i == 0 else None,
                                               botones=botones if i == 0 else None, disable_notification=silencio or i > 0)
                    primero = primero or r
                return Resultado(True, str((primero or {}).get("message_id")), "", None)
            r = self.api.send_message(chat, aviso["texto"], botones, disable_notification=silencio)
            return Resultado(True, str(r.get("message_id")), "", None)
        except ErrorTelegram as e:
            return self._resultado_error(e)
        except ValueError:
            return Resultado(False, None, "telegram_id no numérico: %s" % aviso["direccion"], None)

    def editar(self, aviso):
        if aviso["canal"] != "telegram" or not aviso.get("mensaje_id"):
            return Resultado(True, aviso.get("mensaje_id"), "", None)          # el correo no se edita: se da por hecho
        try:
            self.api.edit_message_text(int(aviso["direccion"]), int(aviso["mensaje_id"]), aviso["texto"], _botones_telegram(aviso.get("botones")) or [])
            return Resultado(True, str(aviso["mensaje_id"]), "", None)
        except ErrorTelegram as e:
            if e.codigo == 400 and "not modified" in e.descripcion.lower():
                return Resultado(True, str(aviso["mensaje_id"]), "", None)
            return self._resultado_error(e)

    def borrar(self, aviso):
        """deleteMessage; si Telegram lo niega (más de 48 h, o ya no está), se edita a la línea gris de aviso.texto."""
        if aviso["canal"] != "telegram" or not aviso.get("mensaje_id"):
            return Resultado(True, aviso.get("mensaje_id"), "", None)
        try:
            self.api.delete_message(int(aviso["direccion"]), int(aviso["mensaje_id"]))
            return Resultado(True, str(aviso["mensaje_id"]), "", None)
        except ErrorTelegram as e:
            if e.codigo != 400:
                return self._resultado_error(e)
            if "not found" in e.descripcion.lower():
                return Resultado(True, str(aviso["mensaje_id"]), "", None)        # ya no estaba
            return self.editar(dict(aviso, botones=None))

    def _correo(self, aviso, archivos=()):
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            nombre = "correo_%s_%s.html" % (re.sub(r"[^A-Za-z0-9@._-]", "_", str(aviso["direccion"]))[:40], aviso.get("aviso_id") or "x")
            cuerpo = aviso.get("html") or ("<pre style='white-space:pre-wrap;font-family:inherit'>%s</pre>" % aviso["texto"])   # F6: HTML propio si lo trae
            adjuntos_html = ""
            if archivos:
                carpeta = self.carpeta / (nombre[:-5] + "_adjuntos")
                carpeta.mkdir(parents=True, exist_ok=True)
                enlaces = []
                for f in archivos:
                    (carpeta / f["nombre"]).write_bytes(f["datos"])
                    enlaces.append("<li><a href='%s/%s'>%s</a> (%d KB)</li>" % (carpeta.name, f["nombre"], f["nombre"], max(1, len(f["datos"]) // 1024)))
                adjuntos_html = "<p><b>Adjuntos:</b></p><ul>%s</ul>" % "".join(enlaces)
            (self.carpeta / nombre).write_text(
                "<!doctype html><meta charset='utf-8'><title>%s</title><p><b>Para:</b> %s</p>%s%s"
                % (aviso.get("tipo") or "aviso", aviso["direccion"], cuerpo, adjuntos_html), encoding="utf-8")
            return Resultado(True, nombre, "", None)
        except OSError as e:
            return Resultado(False, None, "no se pudo escribir el correo: %s" % e, 60)


class SalidaN8n:
    def __init__(self, url, token, espera=40, adjuntos=None):
        self.url, self.token, self.espera = url, token, espera
        self.adjuntos = adjuntos or Adjuntos()

    def _post(self, paquete):
        datos = json.dumps(paquete, ensure_ascii=False, default=str).encode("utf-8")
        req = urllib.request.Request(self.url, data=datos, method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8", "X-Turnos-Token": self.token or "",
                                              "User-Agent": "recepcion-dpe/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.espera) as r:
                cuerpo = r.read().decode("utf-8")
                try:
                    j = json.loads(cuerpo) if cuerpo else {}
                except ValueError:
                    j = {}
                if isinstance(j, list) and j:
                    j = j[0]
                if j.get("ok") is False:
                    definitivo = bool(j.get("definitivo")) or j.get("error_code") in (400, 403)
                    return Resultado(False, None, str(j.get("error") or j.get("description") or "n8n dijo que no")[:300], None if definitivo else 60)
                return Resultado(True, str(j.get("mensaje_id") or j.get("message_id") or "") or None, "", None)
        except urllib.error.HTTPError as e:
            return Resultado(False, None, "n8n: HTTP %d" % e.code, None if e.code in (400, 401, 403) else 60)
        except Exception as e:  # noqa: BLE001
            return Resultado(False, None, ("n8n no responde: %s" % e)[:300], 60)

    def _paquete(self, tipo, aviso):
        return {"tipo": tipo, "aviso_id": aviso.get("aviso_id"), "evento_id": aviso.get("evento_id"), "evento": aviso.get("tipo"),
                "canal": aviso["canal"], "destinatario": ({"telegram_id": aviso["direccion"]} if aviso["canal"] == "telegram" else {"correo": aviso["direccion"]}),
                "texto": aviso["texto"], "html": aviso.get("html") or aviso["texto"].replace("\n", "<br>"),
                "botones": [{"texto": b["texto"], "accion": b.get("accion"), "datos": b.get("datos"), "url": b.get("url")} for b in (aviso.get("botones") or [])],
                "mensaje_id": aviso.get("mensaje_id"), "suena": bool(aviso.get("suena", True)),
                "adjuntos": self.adjuntos.urls(aviso.get("adjuntos")) if aviso.get("adjuntos") else []}

    def enviar(self, aviso):
        return self._post(self._paquete("enviar", aviso))

    def editar(self, aviso):
        if aviso["canal"] != "telegram" or not aviso.get("mensaje_id"):
            return Resultado(True, aviso.get("mensaje_id"), "", None)
        return self._post(self._paquete("editar", aviso))

    def borrar(self, aviso):
        if aviso["canal"] != "telegram" or not aviso.get("mensaje_id"):
            return Resultado(True, aviso.get("mensaje_id"), "", None)
        r = self._post(self._paquete("borrar", aviso))
        if not r.ok and r.reintentar_seg is None:          # Telegram no deja borrarlo (400): la línea gris, sin botones
            return self._post(self._paquete("editar", dict(aviso, botones=None)))
        return r
