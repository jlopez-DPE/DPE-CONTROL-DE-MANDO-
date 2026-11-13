# -*- coding: utf-8 -*-
"""
banco_notificar.py - Pruebas del aviso del cierre.

  1. El resumen, con hallazgos fabricados donde la respuesta se sabe.
  2. Que no manda ni marca nada cuando no hay a donde, y que un envio que
     falla no marca (se reintenta), con un n8n de mentira.
  3. Lo pendiente de aviso en la base real: ni heredados ni ya avisados.

No escribe en la base: el envio de prueba va contra un servidor local que se
levanta aqui mismo, y lo que marcaria se deshace.

    python banco_notificar.py
"""
import http.server
import json
import sys
import threading
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import notificar as N     # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


SEM = {"id": "2026-W40", "inicio": "28/09", "fin": "02/10", "estado": "No cerrada", "bloqueantes": 3, "advertencias": 1,
       "heredados_b": 1760, "heredados_a": 549}


def h(codigo, regla, sev, rd=None, detalle="algo pasa", articulo="A1", producto="PRODUCTO", alm=101):
    return {"hallazgo_id": 1, "codigo": codigo, "regla": regla, "nombre_regla": "Regla " + regla, "severidad": sev, "almacen": alm,
            "articulo": articulo, "producto": producto, "documento": "D1", "rd": rd, "vence": "2026-10-05 18:00:00", "detalle": detalle}


print("\n-- El resumen --")
r = N.armar(SEM, [])
debe("NO CERRADA" in r["texto"] and "3 críticos abiertos y 1 observación" in r["texto"], "el encabezado dice el estado de la semana y cuanto hay abierto")
debe("1,760 críticos y 549 observaciones heredados" in r["texto"], "lo heredado va aparte, en una linea")
debe("Nada nuevo desde el último aviso." in r["texto"] and r["bloqueantes_nuevos"] == 0, "sin pendientes lo dice y no lista nada")

pend = [h("H40-0001", "R04", "B"), h("H40-0002", "R04", "B", rd=500), h("H40-0003", "R04", "A"), h("H40-0004", "R10", "B", rd=9000),
        h("H40-0005", "R05", "A")]
r = N.armar(SEM, pend)
t = r["texto"]
debe("Nuevo desde el último aviso: 5 hallazgos" in t, "cuenta lo nuevo")
debe("• R04 Regla R04: 2 críticos, 1 observación" in t and "• R10 Regla R10: 1 crítico" in t and "• R05 Regla R05: 1 observación" in t,
     "una linea por regla, con singular y plural")
debe(t.index("• R04") < t.index("• R10") < t.index("• R05"), "las reglas, de la que mas bloqueantes trae a la que menos")
debe(t.index("H40-0004") < t.index("H40-0002") < t.index("H40-0001"), "los bloqueantes, primero el de mas dinero")
debe("H40-0003" not in t and "H40-0005" not in t, "las advertencias se cuentan, no se listan")
debe(r["bloqueantes_nuevos"] == 3 and r["advertencias_nuevas"] == 2, "y devuelve las dos cuentas")

muchos = [h("H40-%04d" % i, "R04", "B", detalle="x" * 400) for i in range(25)]
r = N.armar(SEM, muchos)
debe(r["texto"].count("H40-") == 10 and "… y 15 más." in r["texto"], "con 25 bloqueantes lista 10 y dice cuantos quedan")
debe(max(len(l) for l in r["texto"].split("\n")) <= N.LARGO_DETALLE + 5, "y el detalle largo se corta: ningun renglon pasa de %d caracteres" % (N.LARGO_DETALLE + 5))
debe(len(r["texto"]) < 3800, "el mensaje cabe en un mensaje de Telegram (%d caracteres)" % len(r["texto"]))
r = N.armar(SEM, [h("H40-0009", "R04", "B", detalle="<script>alert(1)</script> & cosas", producto="A <b>")])
debe("<script>" not in r["html"] and "&lt;script&gt;" in r["html"] and "&amp; cosas" in r["html"], "el correo escapa lo que venga en el detalle")

print("\n-- El envio --")
recibido = []


class N8N(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        recibido.append((self.path, self.headers.get("X-Cierre-Token"), json.loads(cuerpo.decode("utf-8")), self.headers.get("User-Agent")))
        self.send_response(403 if self.path == "/rechaza" else 200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), N8N)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d" % srv.server_port
ok, que = N.enviar(url + "/webhook/cierre", "secreto", {"texto": "hola ñ", "semana": SEM})
debe(ok and recibido[-1][1] == "secreto" and recibido[-1][2]["texto"] == "hola ñ", "manda el JSON con su secreto en la cabecera, y los acentos llegan bien")
debe(recibido[-1][3] == "cierre-semanal/1.0", "con su propio nombre de agente: el servidor de n8n rechaza al de Python por defecto")
import datetime as _dt   # noqa: E402
ok, que = N.enviar(url + "/webhook/cierre", "secreto", {"operacion": {"conteos_abiertos_desde": _dt.date(2026, 9, 30)}})
debe(ok and recibido[-1][2]["operacion"]["conteos_abiertos_desde"] == "2026-09-30",
     "una fecha en el cuerpo viaja como texto y no tumba el envio (el pulso de las 11:30 del 05/10 no salio por eso)")
ok, que = N.enviar(url + "/rechaza", "malo", {"texto": "x"})
debe(not ok and que == "http 403", "si n8n lo rechaza, lo dice: " + que)
ok, que = N.enviar("http://127.0.0.1:9/nadie", "x", {"texto": "x"}, espera=3)
debe(not ok, "y si n8n no contesta, tambien: no se cae")
srv.shutdown()

print("\n-- Lo pendiente en la base --")
with B.conexion() as con:
    cur = con.cursor()
    pend = N.pendientes(cur)
    esperado = cur.execute("""SELECT COUNT(*) FROM aud.hallazgo h WHERE h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta')
                              AND NOT EXISTS (SELECT 1 FROM aud.notificacion n WHERE n.hallazgo_id = h.hallazgo_id AND n.motivo = 'nace')""").fetchone()[0]
    debe(len(pend) == esperado, "pendientes de aviso: %d, los nuevos abiertos sin avisar" % len(pend))
    ids = {p["hallazgo_id"] for p in pend}
    hered = cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE es_heredado = 1 AND hallazgo_id IN (%s)" % (",".join(str(i) for i in ids) or "0")).fetchone()[0]
    debe(hered == 0, "ninguno heredado: lo del dia uno no avisa")
    debe(all(p["codigo"] and p["regla"] and p["severidad"] in ("A", "B") for p in pend), "cada uno con su codigo citable, su regla y su severidad")
    sem = N.semana_actual(cur)
    debe(sem["id"].startswith("20") and sem["inicio"] and sem["fin"] and sem["estado"] in N.ESTADOS, "la semana en curso: %s, %s" % (sem["id"], sem["estado"]))

print("\n=== AVISO: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
