# -*- coding: utf-8 -*-
"""
banco_bot.py - El bot como único receptor y el despachador de avisos (corte 2, F1), contra un
Telegram simulado y un n8n simulado.

    turnos\\.venv\\Scripts\\python turnos\\banco_bot.py

Cubre: /start, /vincular (todas las respuestas), /pendientes, /pc, /ayuda; botones con acción
registrada, desconocida y sin vínculo, siempre con answerCallbackQuery; emitir con destinatarios por
rol+almacén y por función, recordatorio y escalamiento programados por el servicio y cancelados al
atender; la edición del mensaje («Lo tomó Pedro»); reintentos con espera creciente y fallo definitivo;
la salida n8n (solo entrega, devuelve el ID) con paquetes enviar/editar; el offset de getUpdates.
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema        # noqa: E402
from bot import Bot                                           # noqa: E402
from eventos import Avisador                                  # noqa: E402
from n8n_falso import N8nFalso                                # noqa: E402
from repositorio_av import RepoAvisos                         # noqa: E402
from repositorio_id import RepoIdentidad                      # noqa: E402
from salidas import SalidaDesarrollo, SalidaN8n               # noqa: E402
from telegram_api import TelegramAPI                          # noqa: E402
from telegram_falso import TelegramFalso                      # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 19, 10, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t

    def mas(self, **kw):
        self.t += timedelta(**kw)


PLAZOS = {"conteo.asignar": {"recordar_min": 10, "escalar_min": 30, "escalar_a": {"funcion": "encargado"}},   # etapa 5: como avisos.json
          "vinculo.nuevo": {"recordar_min": None, "escalar_min": None, "escalar_a": None},
          "prueba.sin_plazos": {}}


def plazos(tipo):
    if tipo == "_reintentos":
        return {"reintentos_min": [0.1, 1, 5]}
    return PLAZOS.get(tipo, {"recordar_min": None, "escalar_min": None, "escalar_a": None})


USUARIOS = [{"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
            {"id": "7", "nombre": "Pedro", "almacenes": "101,102", "rol": "ALMACEN", "activo": True},
            {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "ana@x"},
            {"id": "9", "nombre": "Carla", "almacenes": "202", "rol": "COMPRAS", "activo": True}]

base = base_de_pruebas("bbot")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
ids = RepoIdentidad(base, reloj=reloj)
rav = RepoAvisos(base, reloj=reloj)
ids.guardar_usuarios(USUARIOS)

with TelegramFalso() as tg:
    api = TelegramAPI(tg.token, base_url=tg.url)
    salida = SalidaDesarrollo(api, AQUI / "datos" / "salida_pruebas")
    av = Avisador(ids, rav, plazos, salida)
    bot = Bot(api, ids, av, alm, base_url="http://192.168.4.47:8080", bot_username="prueba_bot")
    tomados = []

    def tomar(perfil, datos, ctx):
        if tomados:
            return {"texto": "Ya lo tomó %s." % tomados[0], "alerta": True}
        tomados.append(perfil["nombre"])
        return {"texto": "Es suyo.", "evento_id": datos, "edicion": "Lo tomó %s a las 10:45" % perfil["nombre"]}
    bot.registrar_accion("tomar", tomar)

    print("1. Comandos sin vínculo y vinculación")
    tg.llega_mensaje(5551, "/start", nombre="Pedro", username="pp")
    offset, r = bot.una_vuelta()
    debe(r == ["start sin vínculo"] and "pida un código" in tg.ultimo_mensaje(5551)["text"].lower(), "/start sin vínculo explica cómo vincularse")
    tg.llega_mensaje(5551, "/vincular 12")
    offset, r = bot.una_vuelta(offset)
    debe(r == ["vincular: código mal escrito"], "un código de 2 dígitos se rechaza")
    tg.llega_mensaje(5551, "/vincular 999999")
    offset, r = bot.una_vuelta(offset)
    debe(r[0].startswith("vincular: no_existe") or r[0] == "vincular: usado", "un código inexistente: %s" % r[0])
    c7 = ids.crear_codigo("7", por="1")
    tg.llega_mensaje(5551, "/vincular " + c7["codigo"])
    offset, r = bot.una_vuelta(offset)
    debe(r == ["vinculado 7"] and "Pedro" in tg.ultimo_mensaje(5551)["text"] and ids.vinculo_por_telegram(5551)["usuario_id"] == "7", "/vincular con código bueno vincula y saluda con el nombre del WMS")
    debe(not rav.eventos_abiertos(tipo="vinculo.nuevo"), "el vínculo nuevo ya no emite ningún aviso (E4: sale del bot; queda en la bitácora y en «Vínculos y funciones»)")
    c1 = ids.crear_codigo("1", por="1")
    tg.llega_mensaje(1001, "/start v_" + c1["codigo"], nombre="Admin")
    c8 = ids.crear_codigo("8", por="1")
    tg.llega_mensaje(8008, "/vincular " + c8["codigo"], nombre="Ana")
    offset, r = bot.una_vuelta(offset)
    debe(r == ["vinculado 1", "vinculado 8"], "/start v_<código> también vincula (enlace t.me); Ana vinculada")
    tg.llega_mensaje(5551, "/start")
    offset, r = bot.una_vuelta(offset)
    debe(r == ["start vinculado"] and "ya está vinculado" in tg.ultimo_mensaje(5551)["text"], "/start con vínculo lo dice")
    tg.llega_mensaje(5551, "/pc")
    offset, r = bot.una_vuelta(offset)
    m = tg.ultimo_mensaje(5551)["text"]
    token = m.split("/app/pc/")[1].split()[0]
    debe(r == ["enlace pc"] and m.startswith("Enlace de un solo uso") and ids.canjear_enlace_pc(token) is not None, "/pc manda un enlace que abre sesión de PC")
    tg.llega_mensaje(5551, "hola que tal")
    offset, r = bot.una_vuelta(offset)
    debe(r == ["desconocido"] and "/pendientes" in tg.ultimo_mensaje(5551)["text"], "texto suelto: ayuda")
    tg.llega_mensaje(5551, "/pendientes")
    offset, r = bot.una_vuelta(offset)
    debe(r == ["pendientes: 0"], "sin eventos, /pendientes dice que no hay nada")
    debe(alm.meta_leer("telegram_offset") is None, "una_vuelta (pruebas) no toca el offset guardado")

    print("\n2. Emitir: destinatarios, recordatorio y escalamiento programados")
    eid, n = av.emitir("conteo.asignar", "conteo", "REC-1", almacen="101", texto="Conteo de existencia · 101 · PLASTIFAR · 8 productos",
                       botones=[{"texto": "Tomar", "accion": "tomar", "datos": "EVENTO"}], regla={"rol": "ALMACEN"})
    avisos = rav.avisos_de(eid)
    clases = sorted((a["clase"], a["destinatario_id"]) for a in avisos)
    debe(n == 2 and clases == [("aviso", "7"), ("aviso", "8"), ("recordatorio", "7"), ("recordatorio", "8")],
         "ALMACEN del 101 con Telegram: Pedro y Ana; recordatorio para los dos; sin escalamiento (en este banco no hay encargados) (%s)" % clases)
    rec = [a for a in avisos if a["clase"] == "recordatorio"][0]
    debe(rec["programado_para"] == reloj.t + timedelta(minutes=10), "a los 10 minutos, según avisos.json")
    r = av.despachar()
    # 2 = los 2 avisos del conteo (E4: el «Vínculo nuevo» ya no avisa al Admin).
    debe(r["enviados"] == 2 and tg.botones_de(tg.ultimo_mensaje(5551)) == ["tomar:EVENTO"] and not (tg.ultimo_mensaje(1001) and "Vínculo nuevo" in (tg.ultimo_mensaje(1001).get("text") or "")),
         "despachar manda los 2 avisos con el botón Tomar; lo programado espera; el vínculo nuevo ya no avisa al Admin (E4) (%s)" % r)
    debe([a["estado"] for a in rav.avisos_de(eid) if a["clase"] == "aviso"] == ["enviado", "enviado"] and all(a["mensaje_id"] for a in rav.avisos_de(eid) if a["clase"] == "aviso"), "quedan enviados con su ID de mensaje")
    tg.llega_mensaje(8008, "/pendientes")
    offset, r = bot.una_vuelta(offset)
    debe(r == ["pendientes: 1"] and tg.botones_de(tg.ultimo_mensaje(8008)) == ["tomar:EVENTO"], "/pendientes de Ana trae el evento abierto con su botón")
    reloj.mas(minutes=11)
    r = av.despachar()
    debe(r["enviados"] == 2 and r["borrados"] == 2 and len([m for m in tg.vivos(5551) if m.get("reply_markup")]) == 1 and tg.botones_de(tg.ultimo_mensaje(8008)) == ["tomar:EVENTO"],
         "a los 11 minutos los 2 recordatorios reemplazan al aviso: un solo mensaje vivo por chat (Ana conserva además la copia que pidió con /pendientes), con su botón")

    print("\n3. Botones: uno gana, el otro ve quién fue; la edición llega a los enviados")
    # El dato del botón real es el evento_id: se corrige en los mensajes del simulador.
    for mm in tg.enviados:
        if mm.get("reply_markup"):
            for fila in mm["reply_markup"]["inline_keyboard"]:
                for b in fila:
                    b["callback_data"] = "tomar:" + eid
    m_pedro = [x for x in tg.enviados if str(x["chat_id"]) == "5551" and x.get("reply_markup")][0]
    m_ana = [x for x in tg.enviados if str(x["chat_id"]) == "8008" and x.get("reply_markup")][0]
    tg.llega_boton(5551, m_pedro["message_id"], "tomar:" + eid, nombre="Pedro")
    tg.llega_boton(8008, m_ana["message_id"], "tomar:" + eid, nombre="Ana")
    tg.llega_boton(8008, m_ana["message_id"], "volar:" + eid, nombre="Ana")
    tg.llega_boton(4040, 1, "tomar:" + eid, nombre="Nadie")
    offset, r = bot.una_vuelta(offset)
    debe(r[0].startswith("botón tomar: Es suyo") and r[1].startswith("botón tomar: Ya lo tomó Pedro") and r[2].startswith("botón desconocido") and r[3] == "botón sin vínculo",
         "Pedro toma, Ana ve quién fue, un botón desconocido y un Telegram sin vínculo se contestan (%s)" % r)
    debe(len(tg.respuestas) == 4 and tg.respuestas[1]["show_alert"] and tg.respuestas[3]["text"].startswith("Este Telegram no está vinculado"), "los 4 botones recibieron answerCallbackQuery")
    e = rav.evento(eid)
    debe(e["atendido_en"] is not None and e["atendido_por"] == "7" and e["atendido_con"] == "tomar", "el evento quedó atendido por Pedro con «tomar»")
    estados = {(a["clase"], a["destinatario_id"]): a["estado"] for a in rav.avisos_de(eid)}
    debe(estados[("edicion", "7")] == "pendiente" and estados[("borrado", "8")] == "pendiente" and ("edicion", "8") not in estados, "nacieron la edición gris para Pedro (actuó) y el borrado para Ana")
    r = av.despachar()
    debe(r["editados"] == 1 and r["borrados"] == 1 and tg.editados[-1]["text"] == "Lo tomó Pedro a las 10:45" and tg.editados[-1]["reply_markup"] == {"inline_keyboard": []}
         and len(tg.borrados) == 3 and str(tg.borrados[-1]["chat_id"]) == "8008",
         "la edición sale a Pedro sin botones; a Ana se le borra el mensaje (%s)" % (r,))
    reloj.mas(minutes=30)
    debe(av.despachar() == {"enviados": 0, "fallidos": 0, "reintentos": 0, "editados": 0, "borrados": 0}, "después de atender ya no sale nada más de ese evento")
    tg.llega_boton(5551, m_pedro["message_id"], "tomar:" + eid, nombre="Pedro")
    offset, r = bot.una_vuelta(offset)
    debe(r[0].startswith("botón tomar: Ya lo tomó"), "volver a tocar el botón viejo no rompe nada")

    print("\n4. Reintentos y fallo definitivo")
    tg.fallar_veces = 2
    eid2, n = av.emitir("prueba.sin_plazos", "x", "1", texto="Prueba de reintento", destinatarios=[ids.perfil("7")])
    r1 = av.despachar()
    a = rav.avisos_de(eid2)[0]
    debe(r1["reintentos"] == 1 and a["estado"] == "pendiente" and a["intentos"] == 1 and a["proximo_intento"] == reloj.t + timedelta(minutes=1) and "502" in a["error"], "un 502 deja el aviso pendiente con el próximo intento en 1 min")
    debe(av.despachar()["reintentos"] == 0, "antes de la hora no se reintenta")
    reloj.mas(minutes=1)
    debe(av.despachar()["reintentos"] == 1 and rav.avisos_de(eid2)[0]["intentos"] == 2, "segundo intento, falla, espera 5 min")
    reloj.mas(minutes=5)
    debe(av.despachar()["enviados"] == 1 and rav.avisos_de(eid2)[0]["estado"] == "enviado", "al tercer intento Telegram volvió y salió")
    tg.fallar_veces = 5
    eid3, _ = av.emitir("prueba.sin_plazos", "x", "2", texto="Fallo definitivo", destinatarios=[ids.perfil("7")])
    for k in range(3):
        av.despachar()
        reloj.mas(minutes=6)
    a3 = rav.avisos_de(eid3)[0]
    debe(a3["estado"] == "fallido" and a3["intentos"] == 3, "tras agotar los reintentos queda fallido (%s, %d intentos)" % (a3["estado"], a3["intentos"]))
    tg.fallar_veces = 0
    eid4, _ = av.emitir("prueba.sin_plazos", "x", "3", texto="Bloqueado", destinatarios=[dict(ids.perfil("7"), telegram_id=404)])
    r4 = av.despachar()
    debe(r4["fallidos"] == 1 and rav.avisos_de(eid4)[0]["estado"] == "fallido", "un 403 (bot bloqueado) es definitivo: no se reintenta")
    eid5, n5 = av.emitir("prueba.sin_plazos", "x", "4", texto="Por correo", canal="correo", destinatarios=[ids.perfil("8")])
    r5 = av.despachar()
    archivo = AQUI / "datos" / "salida_pruebas" / rav.avisos_de(eid5)[0]["mensaje_id"]
    debe(n5 == 1 and r5["enviados"] == 1 and archivo.exists() and "Por correo" in archivo.read_text(encoding="utf-8"), "en desarrollo el correo queda como archivo HTML")
    archivo.unlink()

    print("\n5. La salida n8n: solo entrega y devuelve el ID")
    with N8nFalso() as n8n:
        av_n8n = Avisador(ids, rav, plazos, SalidaN8n(n8n.url, n8n.token))
        eid6, _ = av_n8n.emitir("conteo.asignar", "conteo", "REC-2", almacen="101", texto="Por n8n", botones=[{"texto": "Tomar", "accion": "tomar", "datos": "REC-2"}], regla={"rol": "ALMACEN"})
        r6 = av_n8n.despachar()
        paq = n8n.paquetes
        debe(r6["enviados"] == 2 and len(paq) == 2 and paq[0]["tipo"] == "enviar" and paq[0]["canal"] == "telegram" and paq[0]["destinatario"]["telegram_id"] in ("5551", "8008")
             and paq[0]["botones"][0]["accion"] == "tomar", "n8n recibe un paquete enviar por destinatario, con canal, destinatario, texto y botones")
        debe(all(a["mensaje_id"] in ("501", "502") for a in rav.avisos_de(eid6) if a["clase"] == "aviso"), "el ID que devuelve n8n se guarda en el aviso")
        av_n8n.atender(eid6, por="8", accion="tomar", edicion="Lo tomó Ana")
        r7 = av_n8n.despachar()
        ed = [p for p in n8n.paquetes if p["tipo"] == "editar"]
        bo = [p for p in n8n.paquetes if p["tipo"] == "borrar"]
        debe(r7["editados"] == 1 and r7["borrados"] == 1 and len(ed) == 1 and len(bo) == 1 and {ed[0]["mensaje_id"], bo[0]["mensaje_id"]} == {"501", "502"} and ed[0]["texto"] == "Lo tomó Ana"
             and ed[0]["destinatario"]["telegram_id"] == "8008" and bo[0]["destinatario"]["telegram_id"] == "5551" and "suena" in ed[0] and "adjuntos" in bo[0],
             "a n8n van la edición de Ana (actuó) y el borrado de Pedro, cada uno con su mensaje_id")
        n8n.fallar_veces = 1
        eid7, _ = av_n8n.emitir("prueba.sin_plazos", "x", "5", texto="n8n caído", destinatarios=[ids.perfil("7")])
        debe(av_n8n.despachar()["reintentos"] == 1, "si n8n no responde, el aviso espera y se reintenta")
        malo = Avisador(ids, rav, plazos, SalidaN8n(n8n.url, "token-malo"))
        eid8, _ = malo.emitir("prueba.sin_plazos", "x", "6", texto="token malo", destinatarios=[ids.perfil("7")])
        debe(malo.despachar()["fallidos"] == 1, "un 401 de n8n (token malo) es definitivo")

    print("\n6. El polling de verdad y el offset")
    import threading
    tg.updates.clear()
    tg.llega_mensaje(5551, "/pendientes")
    detener = threading.Event()
    hilo = threading.Thread(target=bot.correr_polling, args=(detener, 0), daemon=True)
    hilo.start()
    import time
    for _ in range(50):
        if alm.meta_leer("telegram_offset"):
            break
        time.sleep(0.1)
    detener.set()
    hilo.join(timeout=5)
    debe(alm.meta_leer("telegram_offset") is not None and int(alm.meta_leer("telegram_offset")) == tg.updates[-1]["update_id"] + 1 and tg.webhook is None,
         "el polling procesa, guarda el offset en meta y borra el webhook al arrancar")

print()
if fallas:
    print("BANCO DEL BOT: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DEL BOT: todo en orden")
