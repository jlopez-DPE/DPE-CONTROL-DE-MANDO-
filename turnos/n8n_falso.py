# -*- coding: utf-8 -*-
"""
n8n_falso.py - El webhook de n8n de mentira para los bancos (corte 2, F1): recibe los paquetes
`enviar` y `editar`, exige el token y devuelve un ID de mensaje. Guarda todo en `paquetes`.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class N8nFalso:
    def __init__(self, token="token-n8n-prueba"):
        self.token = token
        self.paquetes = []
        self.fallar_veces = 0
        self._id = 500
        falso = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                largo = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(largo) or b"{}") if largo else {}
                if self.headers.get("X-Turnos-Token") != falso.token:
                    return self._json(401, {"ok": False, "error": "token"})
                if falso.fallar_veces > 0:
                    falso.fallar_veces -= 1
                    return self._json(502, {"ok": False, "error": "caído (simulado)"})
                falso.paquetes.append(cuerpo)
                falso._id += 1
                self._json(200, {"ok": True, "mensaje_id": str(falso._id) if cuerpo.get("tipo") == "enviar" else cuerpo.get("mensaje_id")})

            def _json(self, codigo, obj):
                datos = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.url = "http://127.0.0.1:%d/webhook/recepcion" % self._servidor.server_address[1]
        threading.Thread(target=self._servidor.serve_forever, daemon=True).start()

    def cerrar(self):
        self._servidor.shutdown()
        self._servidor.server_close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrar()
        return False
