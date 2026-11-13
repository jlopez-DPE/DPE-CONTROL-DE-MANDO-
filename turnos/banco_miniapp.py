# -*- coding: utf-8 -*-
"""
banco_miniapp.py - La mini app (corte 2, F1): sesiones por initData, por enlace de PC y de desarrollo;
la página de vínculos del ADMIN (códigos, funciones, desvincular, CSRF); la copia de WMS_Usuarios por
la API y el webhook de Telegram del servicio.

    turnos\\.venv\\Scripts\\python turnos\\banco_miniapp.py
"""
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import identidad as I                                         # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema        # noqa: E402
from config import Config                                     # noqa: E402
from servicio import crear_app                                # noqa: E402
from sic_lectura import SIC                                  # noqa: E402  un SIC de mentira vacío: nada sale al SIC real
from telegram_api import TelegramAPI                          # noqa: E402
from telegram_falso import TelegramFalso                      # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 19, 11, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


CLAVE, TOKEN_BOT, SECRETO_WH = uuid.uuid4().hex, "123456:prueba", "wh-" + uuid.uuid4().hex
base = base_de_pruebas("bminiapp")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
cfg = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                    "TURNOS_DEV_USUARIO": "7", "TURNOS_TELEGRAM_WEBHOOK_SECRETO": SECRETO_WH, "TURNOS_BASE_URL": "http://127.0.0.1:8080"})

with TelegramFalso(TOKEN_BOT) as tg:
    app = crear_app(cfg, alm, telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=SIC(consultar=lambda sql: []))   # 02/11: sin esto tomaba el SIC real
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids = ext["ids"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, **k)   # noqa: E731

    print("1. La copia de WMS_Usuarios por la API")
    c = app.test_client()
    r = api(c, "post", "/api/v1/usuarios", json={"usuarios": [{"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
                                                              {"id": "7", "nombre": "Pedro", "almacenes": 101102, "rol": "ALMACEN", "activo": True},
                                                              {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "ana@x"}]})
    debe(r.status_code == 200 and r.get_json()["nuevos"] == 3, "la copia entra: 3 nuevos")
    r = api(c, "post", "/api/v1/usuarios", json={"usuarios": [{"id": "9", "nombre": "X", "password": "no"}]})
    debe(r.status_code == 400 and "contraseñas" in r.get_json()["error"]["mensaje"], "una copia con contraseña se rechaza")
    debe(c.post("/api/v1/usuarios", json={"usuarios": []}).status_code == 401, "sin la clave de la API, 401")

    print("\n2. Sin sesión, el usuario de prueba y el enlace de la PC")
    r = c.get("/app/")
    debe(r.status_code == 401 and b"desde el bot de Telegram" in r.data, "/app sin sesión pide entrar por el bot")
    r = c.get("/app/yo", headers={"Accept": "application/json"})
    debe(r.status_code == 401 and r.get_json()["error"]["codigo"] == "sin_sesion", "en JSON, 401 sin_sesion")
    r = c.get("/app/dev", environ_base={"REMOTE_ADDR": "192.168.4.9"})
    debe(r.status_code == 404, "/app/dev desde otra dirección no existe")
    r = c.get("/app/dev")                                   # el cliente de pruebas llega por 127.0.0.1
    debe(r.status_code == 302 and r.headers["Location"].endswith("/app/") and "sesion_app=" in r.headers.get("Set-Cookie", ""), "/app/dev desde 127.0.0.1 abre sesión y redirige al inicio")
    r = c.get("/app/yo")
    yo = r.get_json()
    debe(r.status_code == 200 and yo["perfil"]["usuario_id"] == "7" and yo["sesion"]["origen"] == "dev", "la cookie vale: soy Pedro, origen dev")
    r = c.get("/app/")
    debe(r.status_code == 200 and "Pedro".encode() in r.data and "Nada pendiente".encode() in r.data, "el inicio muestra el nombre y lo pendiente")
    # F7: captura.js, la CSP con Telegram y el tema
    rj = c.get("/app/captura.js")
    debe(rj.status_code == 200 and rj.mimetype == "application/javascript" and b"raiz.Captura" in rj.data, "/app/captura.js se sirve como JavaScript")
    csp = r.headers.get("Content-Security-Policy", "")
    debe("script-src 'self' 'unsafe-inline' https://telegram.org" in csp, "la CSP deja el script de Telegram y el captura.js propio (%s)" % csp[:90])
    debe(b"telegram-web-app.js" in r.data and b"Captura.tema()" in r.data and b'name="color-scheme" content="light dark"' in r.data, "todas las páginas cargan el script de Telegram, aplican su tema y declaran claro y oscuro")
    debe(b'data-tema="oscuro"' in c.get("/app/?tema=oscuro").data, "?tema=oscuro fuerza el tema oscuro (para las capturas y las pruebas)")
    r = c.get("/app/vinculos")
    debe(r.status_code == 403, "Pedro (ALMACEN) no entra a vínculos")
    r = c.get("/app/salir")
    debe(r.status_code == 200 and c.get("/app/yo", headers={"Accept": "application/json"}).status_code == 401, "salir cierra la sesión")
    cfg_sin = Config(ruta_env=AQUI / "no.env", usar_entorno=False, extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "s", "TURNOS_BOT_TOKEN": TOKEN_BOT})
    app_sin = crear_app(cfg_sin, alm, telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=SIC(consultar=lambda sql: []))
    debe(app_sin.test_client().get("/app/dev").status_code == 404, "sin TURNOS_DEV_USUARIO no existe /app/dev ni desde 127.0.0.1")
    tok = ids.crear_enlace_pc("8")
    c2 = app.test_client()
    r = c2.get("/app/pc/" + tok)
    debe(r.status_code == 302 and c2.get("/app/yo").get_json()["perfil"]["usuario_id"] == "8", "el enlace de la PC abre sesión como Ana")
    debe(app.test_client().get("/app/pc/" + tok).status_code == 410, "el mismo enlace por segunda vez: vencido")

    print("\n3. Dentro de Telegram: initData")
    c1 = ids.crear_codigo("1", por="1")
    ids.canjear_codigo(c1["codigo"], 1001, "Admin TG")
    ahora_ts = int(time.time())
    init_admin = I.firmar_init_data({"query_id": "q1", "user": {"id": 1001, "first_name": "Admin"}, "auth_date": str(ahora_ts - 5)}, TOKEN_BOT)
    init_nadie = I.firmar_init_data({"query_id": "q2", "user": {"id": 9999, "first_name": "Nadie"}, "auth_date": str(ahora_ts - 5)}, TOKEN_BOT)
    c3 = app.test_client()
    r = c3.post("/app/sesion", json={"init_data": init_nadie})
    debe(r.status_code == 401 and r.get_json()["motivo"] == "telegram sin vínculo", "un Telegram sin vínculo no entra aunque la firma valga")
    r = c3.post("/app/sesion", json={"init_data": init_admin.replace("Admin", "Admon")})
    debe(r.status_code == 401 and r.get_json()["motivo"] == "firma inválida", "firma alterada: 401")
    r = c3.post("/app/sesion", json={"init_data": init_admin})
    debe(r.status_code == 200 and r.get_json()["usuario"]["id"] == "1" and "sesion_app=" in r.headers.get("Set-Cookie", ""), "initData firmada del Admin vinculado abre sesión")
    debe(c3.get("/app/yo").get_json()["sesion"]["origen"] == "telegram", "la sesión nace como telegram")
    c4 = app.test_client()
    r = c4.get("/app/yo", headers={"X-Init-Data": init_admin})
    debe(r.status_code == 200 and r.get_json()["perfil"]["usuario_id"] == "1", "la cabecera X-Init-Data también sirve en cada petición")

    print("\n4. La página de vínculos del ADMIN")
    r = c3.get("/app/vinculos")
    debe(r.status_code == 200 and b"Pedro" in r.data and b"Ana" in r.data and "sin Telegram".encode() in r.data, "lista a los usuarios de la copia con su estado de vínculo")
    import re
    csrf = re.search(rb'name="csrf" value="([0-9a-f]+)"', r.data).group(1).decode()
    r = c3.post("/app/vinculos/codigo", data={"usuario_id": "7"})
    debe(r.status_code == 400, "sin el token CSRF el formulario se rechaza")
    r = c3.post("/app/vinculos/codigo", data={"usuario_id": "7", "csrf": csrf}, follow_redirects=True)
    m = re.search(rb'class="codigo">(\d{6})<', r.data)
    debe(r.status_code == 200 and m and b"t.me/prueba_bot?start=v_" in r.data, "generar código lo muestra en grande y con el enlace t.me")
    codigo = m.group(1).decode()
    tg.llega_mensaje(5551, "/vincular " + codigo, nombre="Pedro")
    ext["bot"].una_vuelta()
    debe(ids.vinculo_por_usuario("7")["telegram_id"] == 5551, "Pedro canjea ese código desde el bot")
    r = c3.post("/app/vinculos/funcion", data={"usuario_id": "7", "funcion": "encargado", "almacenes": "101", "csrf": csrf}, follow_redirects=True)
    debe(r.status_code == 200 and ids.perfil("7")["funciones"] == {"encargado": ["101"]}, "asignar una función con almacén (Pedro, encargado del 101)")
    # 06/11: el auditor no es del almacén: la pantalla lo rechaza con un mensaje claro y no asigna nada
    r = c3.post("/app/vinculos/funcion", data={"usuario_id": "8", "funcion": "auditor", "almacenes": "101", "csrf": csrf}, follow_redirects=True)
    html = r.data.decode("utf-8")
    debe(r.status_code == 200 and "data-error-funcion" in html and "Ana es del almacén (rol ALMACEN)" in html and ids.perfil("8")["funciones"] == {},
         "06/11: auditor a Ana (rol ALMACEN) desde «Vínculos y funciones»: se rechaza con el mensaje en rojo y no se asigna")
    r = c3.post("/app/vinculos/funcion", data={"usuario_id": "7", "funcion": "auditor", "csrf": csrf}, follow_redirects=True)
    debe("Pedro es del almacén" in r.data.decode("utf-8") and set(ids.perfil("7")["funciones"]) == {"encargado"}, "06/11: auditor a Pedro (ALMACEN y encargado): tampoco")
    r = c3.post("/app/vinculos/funcion", data={"usuario_id": "1", "funcion": "auditor", "csrf": csrf}, follow_redirects=True)
    debe("Función auditor asignada a 1" in r.data.decode("utf-8") and "auditor" in ids.perfil("1")["funciones"], "el Admin sí puede ser auditor")
    r = c3.post("/app/vinculos/funcion", data={"usuario_id": "1", "funcion": "encargado", "almacenes": "101", "csrf": csrf}, follow_redirects=True)
    debe("Admin es auditor" in r.data.decode("utf-8") and "encargado" not in ids.perfil("1")["funciones"], "06/11: y al revés: encargado a quien ya es auditor se rechaza")
    # lo que ya estaba en la base y choca: la página lo lista arriba; no se quita solo
    with ids._con() as con:
        con.ejecutar("INSERT INTO {i}.funcion (usuario_id, funcion, almacenes, asignada_por, asignada_en, activa) VALUES ('8', 'auditor', '', '1', '2026-11-01T00:00:00-04:00', 1)")
    html = c3.get("/app/vinculos").data.decode("utf-8")
    debe('data-conflictos="1"' in html and "auditor y tiene el rol ALMACEN" in html and "auditor" in ids.perfil("8")["funciones"],
         "06/11: una función vieja que choca (Ana auditora) sale listada arriba de «Vínculos y funciones» y sigue asignada hasta que se quite")
    r = c3.post("/app/vinculos/funcion", data={"usuario_id": "8", "funcion": "jefe", "csrf": csrf})
    debe(r.status_code == 400, "una función desconocida no pasa")
    r = c3.post("/app/vinculos/funcion", data={"usuario_id": "8", "funcion": "auditor", "accion": "quitar", "csrf": csrf}, follow_redirects=True)
    debe(ids.perfil("8")["funciones"] == {} and "data-conflictos" not in r.data.decode("utf-8"), "quitar la función (y la lista de lo que choca desaparece)")
    for uid, fn in (("7", "encargado"), ("1", "auditor")):
        c3.post("/app/vinculos/funcion", data={"usuario_id": uid, "funcion": fn, "accion": "quitar", "csrf": csrf})
    r = c3.post("/app/vinculos/desvincular", data={"usuario_id": "7", "csrf": csrf}, follow_redirects=True)
    debe(r.status_code == 200 and ids.vinculo_por_usuario("7") is None, "desvincular desde la página")
    debe(c.get("/app/yo", headers={"Accept": "application/json"}).status_code == 401, "la sesión de Pedro (que había salido) sigue cerrada")

    print("\n5. El webhook de Telegram del servicio (producción)")
    c7b = ids.crear_codigo("7", por="1")
    u = {"update_id": 900, "message": {"message_id": 1, "text": "/vincular " + c7b["codigo"], "chat": {"id": 5551, "type": "private"}, "from": {"id": 5551, "first_name": "Pedro"}}}
    r = c.post("/api/v1/telegram/" + SECRETO_WH, json=u, headers={"X-Telegram-Bot-Api-Secret-Token": SECRETO_WH})
    debe(r.status_code == 200 and ids.vinculo_por_usuario("7")["telegram_id"] == 5551, "el webhook procesa el update sin la clave de la API y con el secreto")
    debe(c.post("/api/v1/telegram/otro", json=u).status_code == 404, "una ruta con otro secreto no existe")
    debe(c.post("/api/v1/telegram/" + SECRETO_WH, json=u, headers={"X-Telegram-Bot-Api-Secret-Token": "malo"}).status_code == 404, "una cabecera con otro secreto tampoco")
    r = c.post("/api/v1/telegram/" + SECRETO_WH, json={"update_id": 901, "callback_query": {"id": "cq1", "data": "nada:", "from": {"id": 5551, "first_name": "Pedro"}, "message": {"message_id": 1, "chat": {"id": 5551}}}})
    debe(r.status_code == 200 and tg.respuestas and tg.respuestas[-1]["callback_query_id"] == "cq1", "un botón por webhook recibe su answerCallbackQuery")

    print("\n6. La navegación (21/10): atrás, el selector de almacén recordado, la ficha")
    r = c3.get("/app/")
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "Para usted ahora" in html and 'data-atras' not in html and 'class="almacenes"' in html and html.count('href="?almacen=') == 3, "el inicio del Admin: «Para usted ahora», sin atrás, con el selector de sus tres almacenes")
    r = c3.get("/app/cola?almacen=203")
    debe(r.status_code == 200 and "alm_app=203" in r.headers.get("Set-Cookie", "") and 'data-atras="/app/"' in r.get_data(as_text=True), "la cola del 203 recuerda el almacén en la cookie y lleva atrás al inicio")
    html = c3.get("/app/conteos").get_data(as_text=True)
    debe('href="?almacen=203" class="on"' in html and "almacén 203" in html, "la lista siguiente abre en el 203 sin repetirlo en la ruta")
    debe('data-atras="/app/"' in c3.get("/app/vinculos").get_data(as_text=True), "vínculos tiene atrás")
    debe(c3.get("/app/recepcion/REC-NADA").status_code == 404 and c3.get("/app/rec/REC-NADA").status_code == 302, "la ficha de una REC que no existe da 404; /app/rec/ redirige a la ficha")
    debe(b"Captura.navegacion({ atras: null })" in c3.get("/app/").data and b'Captura.navegacion({ atras: "/app/" })' in c3.get("/app/cola").data, "cada página le dice a Telegram su «atrás» (el BackButton va allí; en el inicio se esconde)")

print()
if fallas:
    print("BANCO DE LA MINI APP: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE LA MINI APP: todo en orden")
