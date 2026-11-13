# -*- coding: utf-8 -*-
"""Capturas de celular de la mini app, sin ventana (etapa 5, E8).

Un solo Chrome (o Edge) en modo headless, manejado por su protocolo de depuración (DevTools) con un cliente WebSocket
mínimo de la biblioteca estándar: nada se instala. Emula un celular de 375×812 a escala 2 (750×1624 px) con la meta
viewport respetada, como el panel del navegador; el tema oscuro se emula con prefers-color-scheme, como lo hace el
teléfono. Cada captura entra por /app/dev?como=<id>&ir=<ruta>: la sesión de esa persona y derecho a la pantalla.

Por qué no basta `chrome --screenshot`: la ventana sin cabeza tiene un ancho mínimo (491 px en Windows) y el diseño
se arma a ese ancho aunque la imagen salga de 375: el contenido queda cortado por la derecha.

Uso:
  turnos\\.venv\\Scripts\\python turnos\\capturas_celular.py [--base http://127.0.0.1:8098] [--pantallas <pantallas.json>]
      [--salida planificacion/etapa-05/capturas] [--solo inicio_pedro,llegada_conteo] [--temas claro,oscuro]

Sin --pantallas toma el pantallas.json más reciente de %TEMP%\\capturas_*\\ (lo escribe el escenario al arrancar).
El escenario tiene que estar corriendo (preview «capturas», escenario_capturas.py).
"""
import argparse
import base64
import glob
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlparse

NAVEGADORES = (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
               r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
               r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
ANCHO, ALTO, ESCALA = 375, 812, 2

# quién entra: "" es TURNOS_DEV_USUARIO (Pedro, encargado del 101 en el escenario); los demás, ids de la copia de WMS_Usuarios del escenario
PERSONAS = {"pedro": "", "ana": "8", "carla": "20", "rosa": "40"}

# (archivo, persona, clave en pantallas.json o ruta /app/...)
PANTALLAS = [
    ("inicio_pedro", "pedro", "inicio"),
    ("llegadas", "pedro", "llegadas"),
    ("turno", "pedro", "turno"),
    ("ficha_estante", "pedro", "ficha_estante"),
    ("llegada_conteo", "pedro", "llegada"),
    ("llegada_confirmar", "pedro", "llegada_confirmar"),
    ("conteo", "pedro", "conteo_existencia"),
    ("diferencias", "pedro", "diferencias"),
    ("cola", "pedro", "cola"),
    ("inicio_ana", "ana", "inicio"),
    ("inicio_carla", "carla", "inicio"),
    ("oficina", "carla", "oficina"),
    ("inicio_rosa", "rosa", "inicio"),
    ("expediente", "rosa", "expediente"),
    # L2 (05/11): el resto de las pantallas del almacén
    ("diferencia", "pedro", "diferencia"),
    ("conteos", "pedro", "conteos"),
    ("recepciones", "pedro", "recepciones"),
    ("viaje", "pedro", "viaje_conteo"),
    ("recuento", "pedro", "recuento"),
    # 05/11: reabrir con su motivo, la línea corregida y el expediente con los dos valores (el cuarto valor: JS antes de capturar)
    ("llegada_reabrir", "pedro", "llegada_confirmar", "var d = document.querySelector('[data-reabrir]'); d.open = true; d.scrollIntoView({block: 'center'}); 'ok'"),
    ("llegada_corregida", "pedro", "llegada_corregida"),
    ("expediente_corregido", "rosa", "expediente_corregido", "document.querySelector('[data-correcciones]').scrollIntoView({block: 'start'}); window.scrollBy(0, -12); 'ok'"),
]


class WebSocket:
    """Lo mínimo de RFC 6455 para hablar con DevTools: texto, máscara al enviar, tramas largas y fragmentadas al recibir."""

    def __init__(self, url):
        u = urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=120)
        llave = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (u.path, u.hostname, u.port, llave)).encode())
        self.buf = b""
        while b"\r\n\r\n" not in self.buf:
            trozo = self.s.recv(4096)
            if not trozo:
                raise ConnectionError("DevTools cerró la conexión")
            self.buf += trozo
        cabecera, _, self.buf = self.buf.partition(b"\r\n\r\n")
        if b" 101 " not in cabecera.split(b"\r\n")[0]:
            raise ConnectionError(cabecera.decode(errors="replace"))
        self.n = 0
        self.eventos = []

    def _exacto(self, n):
        while len(self.buf) < n:
            trozo = self.s.recv(1 << 16)
            if not trozo:
                raise ConnectionError("DevTools cerró la conexión")
            self.buf += trozo
        datos, self.buf = self.buf[:n], self.buf[n:]
        return datos

    def enviar(self, texto):
        datos = texto.encode()
        mascara = os.urandom(4)
        cab = bytearray([0x81])
        n = len(datos)
        if n < 126:
            cab.append(0x80 | n)
        elif n < 65536:
            cab.append(0x80 | 126)
            cab += struct.pack(">H", n)
        else:
            cab.append(0x80 | 127)
            cab += struct.pack(">Q", n)
        cab += mascara
        self.s.sendall(bytes(cab) + bytes(b ^ mascara[i % 4] for i, b in enumerate(datos)))

    def recibir(self):
        mensaje = b""
        while True:
            b1, b2 = self._exacto(2)
            fin, op, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._exacto(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._exacto(8))[0]
            mascara = self._exacto(4) if b2 & 0x80 else None
            datos = self._exacto(n)
            if mascara:
                datos = bytes(b ^ mascara[i % 4] for i, b in enumerate(datos))
            if op == 8:
                raise ConnectionError("DevTools cerró la conexión")
            if op == 9:                                   # ping → pong
                self.s.sendall(bytes([0x8A, 0x80]) + b"\x00\x00\x00\x00")
                continue
            if op in (0, 1, 2):
                mensaje += datos
                if fin:
                    return mensaje.decode()

    def llamar(self, metodo, **params):
        self.n += 1
        mio = self.n
        self.enviar(json.dumps({"id": mio, "method": metodo, "params": params}))
        while True:
            m = json.loads(self.recibir())
            if m.get("id") == mio:
                if "error" in m:
                    raise RuntimeError("%s: %s" % (metodo, m["error"]))
                return m.get("result", {})
            self.eventos.append(m)


class Navegador:
    """Arranca el navegador sin cabeza con un perfil temporal y abre la página de DevTools."""

    def __init__(self, exe):
        self.perfil = tempfile.mkdtemp(prefix="cap_perfil_")
        self.proc = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                                      "--disable-extensions", "--remote-debugging-port=0", "--user-data-dir=" + self.perfil, "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        puerto_txt = Path(self.perfil) / "DevToolsActivePort"
        limite = time.time() + 30
        while not puerto_txt.exists() or not puerto_txt.read_text().strip():
            if time.time() > limite or self.proc.poll() is not None:
                raise RuntimeError("el navegador no abrió DevTools")
            time.sleep(0.2)
        puerto = int(puerto_txt.read_text().splitlines()[0])
        for _ in range(50):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/json" % puerto, timeout=5) as r:
                    paginas = [p for p in json.load(r) if p.get("type") == "page"]
                if paginas:
                    break
            except OSError:
                pass
            time.sleep(0.2)
        else:
            raise RuntimeError("DevTools no lista ninguna página")
        self.ws = WebSocket(paginas[0]["webSocketDebuggerUrl"])
        self.ws.llamar("Page.enable")
        self.ws.llamar("Runtime.enable")
        self.ws.llamar("Emulation.setDeviceMetricsOverride", width=ANCHO, height=ALTO, deviceScaleFactor=ESCALA, mobile=True)
        self.ws.llamar("Emulation.setTouchEmulationEnabled", enabled=True)

    def tema(self, oscuro):
        self.ws.llamar("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if oscuro else "light"}])

    def evaluar(self, expresion):
        r = self.ws.llamar("Runtime.evaluate", expression=expresion, returnByValue=True, awaitPromise=True)
        return (r.get("result") or {}).get("value")

    def capturar(self, url, destino, js=None):
        self.ws.llamar("Page.navigate", url=url)
        limite = time.time() + 30
        while True:                                       # tras el redirect de /app/dev: el documento final, cargado
            estado = self.evaluar("location.pathname + ' ' + document.readyState")
            if estado and not estado.startswith("/app/dev ") and estado.endswith(" complete"):
                break
            if time.time() > limite:
                return "no cargó (%s)" % estado
            time.sleep(0.1)
        self.evaluar("document.fonts.ready.then(function(){ return 'ok'; })")
        self.evaluar("document.activeElement && document.activeElement.blur(); window.scrollTo(0, 0); 'ok'")
        if js:
            self.evaluar(js)
        time.sleep(0.4)
        ruta = self.evaluar("location.pathname + location.search")
        r = self.ws.llamar("Page.captureScreenshot", format="png")
        Path(destino).write_bytes(base64.b64decode(r["data"]))
        with open(destino, "rb") as f:
            cab = f.read(24)
        ancho, alto = struct.unpack(">II", cab[16:24]) if cab[:8] == b"\x89PNG\r\n\x1a\n" else (0, 0)
        return "%dx%d %s" % (ancho, alto, ruta)

    def cerrar(self):
        try:
            self.ws.llamar("Browser.close")
        except Exception:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.perfil, ignore_errors=True)


def navegador():
    for p in NAVEGADORES:
        if os.path.exists(p):
            return p
    sys.exit("No hay Chrome ni Edge en esta PC.")


def pantallas_recientes():
    candidatos = glob.glob(os.path.join(tempfile.gettempdir(), "capturas_*", "pantallas.json"))
    if not candidatos:
        sys.exit("No encuentro pantallas.json: arranque el escenario (escenario_capturas.py) o pase --pantallas.")
    return max(candidatos, key=os.path.getmtime)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8098")
    ap.add_argument("--pantallas", default=None)
    ap.add_argument("--salida", default=str(Path(__file__).resolve().parent.parent / "planificacion" / "etapa-05" / "capturas"))
    ap.add_argument("--solo", default="")
    ap.add_argument("--temas", default="claro,oscuro")
    a = ap.parse_args()
    archivo_pantallas = a.pantallas or pantallas_recientes()
    rutas = json.loads(Path(archivo_pantallas).read_text(encoding="utf-8"))
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    solo = {s.strip() for s in a.solo.split(",") if s.strip()}
    temas = [s.strip() for s in a.temas.split(",") if s.strip()]
    exe = navegador()
    print("navegador:", exe)
    print("pantallas:", archivo_pantallas)
    nav = Navegador(exe)
    fallas = 0
    try:
        for tema in temas:
            nav.tema(tema == "oscuro")
            for n, (nombre, persona, clave, *js) in enumerate(PANTALLAS, 1):
                if solo and nombre not in solo:
                    continue
                ruta = rutas.get(clave, clave)
                if not ruta.startswith("/app/"):
                    print("  %-20s sin ruta (%s)" % (nombre, clave))
                    fallas += 1
                    continue
                if tema == "oscuro":                      # el tema por la dirección (?tema=oscuro), como el de Telegram: la media query sola no manda
                    ruta += ("&" if "?" in ruta else "?") + "tema=oscuro"
                url = "%s/app/dev?como=%s&ir=%s" % (a.base, PERSONAS[persona], quote(ruta, safe="/"))
                destino = salida / ("%02d_%s_%s.png" % (n, nombre, tema))
                try:
                    res = nav.capturar(url, str(destino), js[0] if js else None)
                except Exception as e:                    # noqa: BLE001
                    res = "error: %s" % e
                ok = res.startswith("%dx%d /app/" % (ANCHO * ESCALA, ALTO * ESCALA)) and "/app/dev" not in res
                fallas += 0 if ok else 1
                print("  %s %-20s %-6s %-6s %s" % ("ok" if ok else "FALLO", nombre, persona, tema, res))
    finally:
        nav.cerrar()
    print("%d falla(s)" % fallas if fallas else "todas las capturas en orden")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
