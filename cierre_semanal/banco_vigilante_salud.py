# -*- coding: utf-8 -*-
"""
banco_vigilante_salud.py - F5: el latido, el juicio (en Python y en el flujo de n8n) y la vuelta corta.

  1. El flujo de n8n: n8n/probar_salud.js con Node (la forma del flujo, el token, los dos modos y los casos).
  2. El mismo juicio en Python (juez_salud.py) sobre los mismos casos (n8n/casos_salud.json), y la comparacion paso a paso
     con lo que decidio el flujo: las mismas acciones, con el mismo texto, y el mismo estado al final. Los parametros de
     fabrica de los dos lados son los mismos.
  3. limpiar() y clave(): con los textos de alerta que el servicio escribe de verdad.
  4. El latido (vigilante_salud.py): solo sus siete campos; ni claves, ni tokens, ni direcciones, ni el detalle de un error,
     ni nada mas de /salud; el servicio que no responde; las horas del cierre; el calendario; a quien avisar; el latido de
     verdad de ahora sin ningun secreto de los .env; y una corrida con pythonw.exe (sin consola, como la tarea) contra un
     n8n de mentira: el token va en la cabecera y no en el cuerpo.
  5. El modo local (--sin-n8n): el mismo juicio aqui, los mensajes por el bot de auditoria a la lista de fallas.
  6. El ciclo: una vuelta a la vez (la corta no espera; la completa espera a la corta), el registro de las vueltas, los pasos
     de la corta, cargar.py --corta y reglas.py --recepcion (solo las reglas de recepcion; las demas no se tocan).
  7. Las tareas: el latido sin sesion (S4U), al iniciar el sistema y cada 5 minutos; la vuelta corta cada 10.

    python banco_vigilante_salud.py
"""
import contextlib
import copy
import argparse
import datetime as dt
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import apoyo_reglas_recepcion as A
import ciclo as C
import juez_salud as J
import vigilante_salud as V

debe = A.Debe()
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
CASOS = json.loads((AQUI / "n8n" / "casos_salud.json").read_text(encoding="utf-8"))
ZONA = dt.timezone(dt.timedelta(hours=-4))
sys.stdout.reconfigure(errors="replace")


# ── Los casos, como los corre probar_salud.js ───────────────────────────────
def a_ms(local):
    return int(dt.datetime.fromisoformat(local + ":00").replace(tzinfo=ZONA).timestamp() * 1000)


def a_local(ms):
    return dt.datetime.fromtimestamp(ms / 1000, ZONA).strftime("%Y-%m-%dT%H:%M")


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).isoformat()


def mezclar(a, b):
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        out[k] = mezclar(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def latido_de(ev, ms):
    L = {"ok": ev["ok"] if "ok" in ev else not ev.get("alertas"), "alertas": ev.get("alertas") or [], "hora": iso(ms)}
    if not ev.get("sin_destinos"):
        L["destinos"] = ev.get("destinos") or CASOS["destinos"]
    L["habil"] = ev["habil"] if "habil" in ev else True
    if ev.get("proximo_habil"):
        L["proximo_habil"] = ev["proximo_habil"]
    if ev.get("cierre"):
        c = {}
        for k in ("completa", "corta"):
            v = ev["cierre"].get(k)
            c[k] = None if v is None else iso(ms - v["hace"] * 60000 if isinstance(v, dict) else a_ms(v))
        c["completa_codigo"] = ev["cierre"].get("codigo", 0)
        L["cierre"] = c
    return L


def expandir(eventos):
    out = []
    for orden, ev in enumerate(eventos):
        if ev.get("en"):
            out.append((a_ms(ev["en"]), orden, ev))
        else:
            ms = a_ms(ev["desde"])
            while ms <= a_ms(ev["hasta"]):
                out.append((ms, orden, ev))
                ms += ev["cada_min"] * 60000
    return sorted(out, key=lambda x: (x[0], x[1]))


def correr_caso(caso):
    """(pasos, estado, malos) de un caso con juez_salud.py."""
    P = mezclar(J.POR_OMISION, caso.get("parametros"))
    E, envios, pasos, malos = {}, 0, [], []
    for ms, _, ev in expandir(caso["eventos"]):
        if ev["tipo"] == "latido":
            evento = {"tipo": "latido", "ahora": ms, "latido": latido_de(ev, ms)}
        elif ev["tipo"] == "salud":
            evento = {"tipo": "salud", "ahora": ms, "latido": ev.get("salud")}
        else:
            evento = {"tipo": "tic", "ahora": ms}
        acciones = J.juzgar(E, evento, P)
        resultados, ids = [], []
        for acc in acciones:
            if ev.get("telegram") == "falla":
                resultados.append({"ok": False, "mensaje_id": ""})
                ids.append(None)
            elif acc["metodo"] == "sendMessage":
                envios += 1
                resultados.append({"ok": True, "mensaje_id": str(envios)})
                ids.append("m%d" % envios)
            else:
                resultados.append({"ok": True, "mensaje_id": acc["mensaje_id"]})
                ids.append("m" + acc["mensaje_id"])
        if acciones:
            J.anotar(E, acciones, resultados)
        pasos.append({"en": a_local(ms), "tipo": ev["tipo"], "acciones": copy.deepcopy(acciones)})
        espera = ev.get("espera") or []
        if len(acciones) != len(espera):
            malos.append("%s: salieron %d acciones y se esperaban %d" % (a_local(ms), len(acciones), len(espera)))
            continue
        for i, x in enumerate(espera):
            acc, dice = acciones[i], []
            if acc["metodo"] != x["metodo"]:
                dice.append("método " + acc["metodo"])
            if acc["chat"] != x["chat"]:
                dice.append("chat " + acc["chat"])
            if "suena" in x and acc["suena"] != x["suena"]:
                dice.append("suena %s" % acc["suena"])
            if "mensaje" in x and ids[i] != x["mensaje"]:
                dice.append("mensaje %s" % ids[i])
            dice += ["falta «%s»" % t for t in x.get("contiene", []) if t not in acc["texto"]]
            dice += ["sobra «%s»" % t for t in x.get("no_contiene", []) if t in acc["texto"]]
            if len(acc["texto"]) > 4096:
                dice.append("largo")
            if dice:
                malos.append("%s #%d: %s" % (a_local(ms), i + 1, ", ".join(dice)))
    return pasos, E, malos


print("-- 1. El flujo de n8n (probar_salud.js) --")
node = shutil.which("node")
traza = None
if not node:
    debe(False, "no está Node en el PATH (lo usa la regresión del servicio para las pruebas del WMS)")
else:
    r = subprocess.run([node, str(AQUI / "n8n" / "probar_salud.js"), "--traza"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    lineas = (r.stdout + r.stderr).splitlines()
    for l in lineas:
        if l.startswith("  FALLO"):
            print(l[:400])
    oks = sum(1 for l in lineas if l.startswith("  ok "))
    debe(r.returncode == 0 and oks >= 50, "probar_salud.js termina bien: %d comprobaciones del flujo (la forma, el token, los dos modos y los casos)" % oks)
    linea = next((l for l in lineas if l.startswith("TRAZA ")), None)
    traza = json.loads(linea[6:]) if linea else None
    debe(traza is not None and len(traza["casos"]) == len(CASOS["casos"]), "y deja la traza de los %d casos" % len(CASOS["casos"]))

print("\n-- 2. El mismo juicio en Python, y la paridad con el flujo --")
pedidos = {"ok", "alerta", "alerta resuelta", "silencio", "silencio fuera de horario", "vuelve", "la misma alerta tres veces seguidas",
           "una alerta que dura un solo latido", "el cierre parado"}
nombres = " | ".join(c["nombre"] for c in CASOS["casos"])
debe(all(x in nombres for x in pedidos), "están los nueve casos pedidos (ok, alerta, alerta resuelta, silencio, fuera de horario, vuelve, tres veces, un solo latido, el cierre parado)")
resultados_py = {}
for caso in CASOS["casos"]:
    pasos, E, malos = correr_caso(caso)
    resultados_py[caso["nombre"]] = (pasos, E)
    debe(not malos, caso["nombre"] + ((" → " + " | ".join(malos)) if malos else ""))
if traza:
    distintos = []
    for c in traza["casos"]:
        pasos, E = resultados_py[c["nombre"]]
        if c["pasos"] != pasos:
            primero = next((i for i, (x, y) in enumerate(zip(c["pasos"], pasos)) if x != y), min(len(c["pasos"]), len(pasos)))
            distintos.append("%s (paso %d)" % (c["nombre"][:50], primero))
        elif c["estado"] != json.loads(json.dumps(E)):
            distintos.append("%s (el estado final)" % c["nombre"][:50])
    n_pasos = sum(len(c["pasos"]) for c in traza["casos"])
    n_acc = sum(len(p["acciones"]) for c in traza["casos"] for p in c["pasos"])
    debe(not distintos, "paridad: en los %d pasos de los %d casos, el flujo y Python deciden lo mismo (%d mensajes, con el mismo texto) y terminan con el mismo estado%s"
         % (n_pasos, len(traza["casos"]), n_acc, (" · DISTINTOS: " + "; ".join(distintos)) if distintos else ""))
    p_js = {k: v for k, v in traza["parametros"].items() if k != "url_salud"}
    p_py = {k: v for k, v in J.POR_OMISION.items() if k != "url_salud"}
    debe(p_js == p_py, "los parámetros de fábrica del flujo y los de juez_salud.py son los mismos (15 min de silencio, L–V 09:00–17:00, 2 y 2 latidos, 45 y 20 minutos)")
    debe(p_py["silencio_min"] == 15 and p_py["horario"] == {"dias": [1, 2, 3, 4, 5], "desde": "09:00", "hasta": "17:00"} and p_py["confirmar"] == 2 and p_py["resolver"] == 2
         and p_py["cierre"]["completa"]["max_min"] == 45 and p_py["cierre"]["corta"]["max_min"] == 20 and p_py["modo"] == "empujado",
         "y son los pedidos: modo empujado, 15 minutos, L–V 09:00–17:00 (mientras esté en la laptop), 2 latidos para salir y 2 para resolverse, 45 y 20 minutos")
E = {}
debe(J.juzgar(E, {"tipo": "tic", "ahora": a_ms("2026-11-11T10:00")}, mezclar(J.POR_OMISION, {"modo": "directo"})) == []
     and J.juzgar(E, {"tipo": "salud", "ahora": a_ms("2026-11-11T10:00"), "latido": None}, J.POR_OMISION) == [] and E == {"alertas": {}},
     "un tic en modo directo y una consulta en modo empujado no hacen nada")

print("\n-- 3. Lo que se dice de una alerta --")
REALES = ["la base no responde", "la base tarda 812 ms en responder", "respaldo fallido: [Errno 13] Permission denied: 'C:\\\\ProgramData\\\\Recepcion\\\\respaldos\\\\x.bak'",
          "sin respaldo todavía", "el último respaldo tiene más de 26 horas", "la copia del respaldo falló: [WinError 3] G:\\\\Mi unidad\\\\respaldos",
          "no se pudieron leer las copias al WMS: ('08S01', '[08S01] Communication link failure 10.20.30.40')", "3 copias al WMS sin aplicar desde hace 14 min",
          "Telegram sin señal todavía (getUpdates)", "Telegram sin señal desde hace 12 min", "no se pudieron leer los avisos: timeout",
          "2 avisos fallidos en 24 h", "el SIC falló en la última lectura: ('08001', 'TCP Provider 172.16.5.9,1433')"]
claves = [J.clave(x) for x in REALES]
debe(len(set(claves)) == len(REALES), "cada una de las %d alertas del servicio tiene su propia identidad" % len(REALES))
debe(J.clave("Telegram sin señal desde hace 12 min") == J.clave("Telegram sin señal desde hace 47 min")
     and J.clave("1 copia al WMS sin aplicar desde hace 6 min") == J.clave("12 copias al WMS sin aplicar desde hace 31 min")
     and J.clave("1 aviso fallido en 24 h") == J.clave("5 avisos fallidos en 24 h") and J.clave("la base tarda 812 ms en responder") == J.clave("la base tarda 1,204.5 ms en responder"),
     "con otros números, o en plural, es la misma alerta")
limpias = [J.limpiar(x) for x in REALES]
debe(not any(re.search(r"[0-9]{1,3}(\.[0-9]{1,3}){3}|Errno|WinError|08S01|08001|\\\\|Permission|timeout|1433", x) for x in limpias)
     and "respaldo fallido" in limpias and "el SIC falló en la última lectura" in limpias,
     "de un error solo queda qué falló: ni la ruta, ni el código, ni la dirección del servidor")
debe(J.limpiar("copia a 10.1.2.3:8080 sin aplicar") == "copia a (dirección) sin aplicar" and J.limpiar("ver https://x.y/t/abc?k=1 ya") == "ver (dirección) ya"
     and J.limpiar("clave 123456789:AAEabcdefghijklmnopqrstu vista") == "clave (clave) vista" and J.limpiar("x " + "A1b2" * 8) == "x (clave)"
     and J.limpiar(None) == "" and len(J.limpiar("palabra " * 80)) <= J.TOPE_TEXTO,
     "una dirección, un enlace, un token o una cadena larga quedan tapados; y el texto, corto")
debe(J.duracion(0) == "0 min" and J.duracion(89999) == "1 min" and J.duracion(90000) == "2 min" and J.duracion(59 * 60000) == "59 min" and J.duracion(60 * 60000) == "1 h"
     and J.duracion(125 * 60000) == "2 h 5 min" and J.duracion(1440 * 60000) == "1 d" and J.duracion((1440 + 185) * 60000) == "1 d 3 h",
     "cuánto duró: 2 min, 59 min, 1 h, 2 h 5 min, 1 d, 1 d 3 h")

print("\n-- 4. El latido --")
SUCIO = {"ok": False, "alertas": ["Telegram sin señal desde hace 12 min", "el SIC falló en la última lectura: ('08001', 'TCP Provider 172.16.5.9,1433')",
                                  "aviso en http://192.168.9.9:8080/t/CODIGOSECRETO1234567890abcd roto"],
         "hora": "2026-11-11T10:00:00-04:00", "base": {"ms": 0.3}, "respaldo": {"archivo": "C:\\ProgramData\\Recepcion\\respaldos\\Recepcion_x.bak"},
         "base_url": "http://192.168.9.9:8080", "puertas": ["101", "202"], "token": "123456789:AAEabcdefghijklmnopqrstu", "avisos": ["feriados"]}
LISTA = {"personas": [{"nombre": "Raúl", "rol": "admin_auditor", "telegram": "5551", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Gerente", "rol": "gerencial", "telegram": "5552", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Inactivo", "rol": "admin_auditor", "telegram": "5559", "correo": "", "almacenes": None, "activo": False}],
         "fallas": ["5551", "5557", "no-es-un-chat"], "errores": []}
carpeta = Path(tempfile.mkdtemp(prefix="banco_vigilante_"))
vueltas = carpeta / "vueltas.json"
C.anotar_vuelta("pulso", dt.datetime(2026, 11, 11, 9, 30), dt.datetime(2026, 11, 11, 9, 32, 10), 0, {"carga": 0}, vueltas)
C.anotar_vuelta("corta", dt.datetime(2026, 11, 11, 9, 55), dt.datetime(2026, 11, 11, 9, 55, 40), 0, {"carga": 0}, vueltas)
ahora = dt.datetime(2026, 11, 11, 10, 0)
L = V.armar(ahora, respuesta=SUCIO, vueltas=vueltas, lista=LISTA, feriados=[dt.date(2026, 11, 9)])
texto = json.dumps(L, ensure_ascii=False)
debe(tuple(L) == V.CLAVES and set(L["cierre"]) == {"completa", "corta", "completa_codigo"},
     "el latido lleva sus siete campos y nada más: ok, alertas, hora, cierre, destinos, habil y proximo_habil")
debe(L["ok"] is False and L["alertas"] == ["Telegram sin señal desde hace 12 min", "el SIC falló en la última lectura", "aviso en (dirección) roto"],
     "las alertas van limpias: sin el detalle del error y sin la dirección")
debe(not re.search(r"192\.168|172\.16|CODIGOSECRETO|AAEabc|ProgramData|base_url|puertas|respaldo|08001|1433|http", texto),
     "ni claves, ni tokens, ni direcciones con código, ni lo demás que trae /salud (la ruta del respaldo, la dirección del servicio, las puertas)")
debe(L["hora"].startswith("2026-11-11T10:00:00") and re.search(r"[+-][0-9]{2}:[0-9]{2}$", L["hora"]) and J.a_ms(L["hora"]) is not None, "la hora va con su zona")
debe(L["cierre"]["completa"].startswith("2026-11-11T09:32:10") and L["cierre"]["corta"].startswith("2026-11-11T09:55:40") and L["cierre"]["completa_codigo"] == 0,
     "las horas del cierre: cuándo terminó la última vuelta completa (09:32) y la última corta (09:55), y con qué código")
debe(L["destinos"] == ["5551", "5557"] and L["habil"] is True and L["proximo_habil"] == "2026-11-12",
     "a quién avisar: el Admin activo y la lista de fallas, sin repetir y sin lo que no es un chat; y el próximo día hábil")
C.anotar_vuelta("dia", dt.datetime(2026, 11, 11, 18, 10), dt.datetime(2026, 11, 11, 18, 16), 1, {"pdf": 1}, vueltas)
h = V.horas_del_cierre(vueltas)
debe(h["completa"].startswith("2026-11-11T18:16:00") and h["corta"].startswith("2026-11-11T18:16:00") and h["completa_codigo"] == 1,
     "la vuelta completa hace lo de la corta: si terminó después, cuenta también como la última corta; y su código de error viaja")
solo = carpeta / "solo.json"
C.anotar_vuelta("pulso", dt.datetime(2026, 11, 11, 9, 30), dt.datetime(2026, 11, 11, 9, 32), 0, {}, solo)
debe(V.horas_del_cierre(solo)["corta"] is None and V.horas_del_cierre(carpeta / "no-existe.json") == {"completa": None, "corta": None, "completa_codigo": None},
     "si la corta nunca corrió va vacía (n8n no la vigila); sin registro, todo vacío")
(carpeta / "roto.json").write_text("{esto no es json", encoding="utf-8")
debe(V.horas_del_cierre(carpeta / "roto.json")["completa"] is None, "un registro ilegible no tumba el latido")
L2 = V.armar(ahora, respuesta=None, vueltas=vueltas, lista=LISTA, feriados=[])
debe(L2["ok"] is False and L2["alertas"] == [J.NO_RESPONDE], "si el servicio no responde, el latido sale igual y lo dice: es una alerta, no un silencio")
debe(V.consultar(lambda: (_ for _ in ()).throw(OSError("connection refused"))) is None and V.consultar(lambda: "no es json") is None
     and V.consultar(lambda: {"ok": True}) == {"ok": True}, "consultar(): lo que contesta /salud, o nada si no responde")
# 25/11/2026 (dirección): con la recepción en pausa en el cierre, el latido no le pregunta al servicio ni lo reporta como falla.
preguntas = []
consultar_de_verdad = V.consultar
V.consultar = lambda pedir=None: preguntas.append(1) or None
try:
    L3 = V.armar(ahora, vueltas=solo, lista=LISTA, feriados=[], pausa=True)
    debe(L3["ok"] is True and L3["alertas"] == [] and not preguntas and tuple(L3) == V.CLAVES and L3["cierre"]["completa"].startswith("2026-11-11T09:32:00")
         and L3["destinos"] == ["5551", "5557"],
         "con la recepción en pausa en el cierre el latido no le pregunta al servicio ni lo da por caído: ok, sin alertas, y con las horas del cierre de siempre")
    L4 = V.armar(ahora, vueltas=solo, lista=LISTA, feriados=[], pausa=False)
    debe(L4["ok"] is False and L4["alertas"] == [J.NO_RESPONDE] and len(preguntas) == 1, "sin pausa le pregunta; si no responde, es una alerta como siempre")
finally:
    V.consultar = consultar_de_verdad
debe(V.recepcion_en_pausa(lambda: True) is True and V.recepcion_en_pausa(lambda: False) is False
     and V.recepcion_en_pausa(lambda: (_ for _ in ()).throw(OSError("la base no contesta"))) is False,
     "si la base del cierre no contesta no se sabe si hay pausa: el latido le pregunta al servicio como siempre")


def dos_latidos(latido):
    """Lo que el juicio manda con dos latidos iguales seguidos (a las 10:00 y a las 10:05)."""
    E, t = {}, J.a_ms(latido["hora"])
    return (J.juzgar(E, {"tipo": "latido", "ahora": t, "latido": latido}, J.POR_OMISION)
            + J.juzgar(E, {"tipo": "latido", "ahora": t + 5 * J.MIN, "latido": latido}, J.POR_OMISION))


debe(dos_latidos(L3) == [] and [a["clave"] for a in dos_latidos(L4)] == ["svc:el servicio de recepción no responde"] * 2,
     "y con dos latidos seguidos el juicio no avisa nada en pausa; sin pausa avisa a los dos destinos que el servicio no responde")
fer = [dt.date(2026, 11, 9)]
debe(V.calendario(dt.date(2026, 11, 6), fer) == (True, "2026-11-10") and V.calendario(dt.date(2026, 11, 9), fer) == (False, "2026-11-10")
     and V.calendario(dt.date(2026, 11, 7), fer) == (False, "2026-11-10") and V.calendario(dt.date(2026, 11, 11), fer) == (True, "2026-11-12"),
     "el calendario: del viernes 06/11 el próximo hábil es el martes 10 (el lunes 9 es feriado); el feriado y el sábado no son hábiles")
debe(V.destinos(LISTA, solo_fallas=True) == ["5551", "5557"] and V.destinos({"personas": [], "fallas": [], "errores": []}) == [],
     "en modo local, solo la lista de fallas; sin destinatarios.json, nadie (n8n usa la última lista que recibió)")

# El latido de verdad de ahora, contra los secretos de verdad de los .env (no se imprime ninguno).
secretos = set()
for ruta in (RAIZ / ".env", RAIZ / "turnos" / ".env"):
    if ruta.exists():
        for l in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
            k, _, v = l.partition("=")
            v = v.strip().strip('"').strip("'")
            if v and not l.lstrip().startswith("#") and len(v) >= 6 and re.search(r"CLAVE|SECRET|TOKEN|PASSWORD|SERVER|WEBHOOK|URL|USER", k.upper()):
                secretos.add(v)
                secretos.update(p for p in re.split(r"[/:@,;]", v) if len(p) >= 8)
real = V.armar()
real_txt = json.dumps(real, ensure_ascii=False)
debe(tuple(real) == V.CLAVES and not any(s in real_txt for s in secretos) and not re.search(r"https?://|[0-9]{1,3}(\.[0-9]{1,3}){3}", real_txt),
     "el latido de verdad de ahora (servicio %s): sus siete campos, ninguno de los %d valores secretos de los .env y ninguna dirección"
     % ("en pausa en el cierre: no se le pregunta" if V.recepcion_en_pausa() else "arriba" if real["alertas"] != [J.NO_RESPONDE] else "sin responder",
        len(secretos)))

# enviar(): el token en la cabecera, no en el cuerpo
llamadas = []
normal = V.N.enviar
V.N.enviar = lambda url, token, cuerpo, espera=40: (llamadas.append((url, token, cuerpo, espera)) or (True, "http 200"))
try:
    debe(V.enviar(L, url="", token="t") == (False, "sin N8N_SALUD_WEBHOOK en .env") and not llamadas, "sin N8N_SALUD_WEBHOOK no manda y lo dice")
    r = V.enviar(L, url="https://n8n.ejemplo/webhook/salud-recepcion", token="secreto-n8n")
    debe(r == (True, "http 200") and llamadas[0][1] == "secreto-n8n" and llamadas[0][2] == L and "secreto-n8n" not in json.dumps(llamadas[0][2]),
         "manda el latido tal cual; el token de n8n va aparte (en la cabecera), no en el cuerpo")
finally:
    V.N.enviar = normal

# Sin consola, como lo corre la tarea: pythonw.exe contra un n8n de mentira en esta misma PC.
recibidos = []


class N8n(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
        recibidos.append((dict(self.headers), cuerpo))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true, "acciones": 0}')

    def log_message(self, *a):
        pass


servidor = http.server.HTTPServer(("127.0.0.1", 0), N8n)
threading.Thread(target=servidor.serve_forever, daemon=True).start()
pythonw = Path(sys.executable).with_name("pythonw.exe")
entorno = dict(os.environ, N8N_SALUD_WEBHOOK="http://127.0.0.1:%d/webhook/salud-recepcion" % servidor.server_address[1], N8N_SALUD_TOKEN="token-del-banco",
               VIGILANTE_SALUD_DIR=str(carpeta), PYTHONIOENCODING="utf-8")
r = subprocess.run([str(pythonw if pythonw.exists() else sys.executable), str(AQUI / "vigilante_salud.py")], cwd=str(AQUI), env=entorno, capture_output=True,
                   stdin=subprocess.DEVNULL, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
servidor.shutdown()
log = "".join(p.read_text(encoding="utf-8") for p in carpeta.glob("latido_*.log"))
cab = {k.lower(): v for k, v in recibidos[0][0].items()} if recibidos else {}
cuerpo = json.loads(recibidos[0][1]) if recibidos else {}
debe(pythonw.exists() and r.returncode == 0 and len(recibidos) == 1, "con pythonw.exe (sin consola, como la tarea) el latido sale y termina en 0 (%s, %d recibido)" % (r.returncode, len(recibidos)))
debe(cab.get("x-cierre-token") == "token-del-banco" and tuple(cuerpo) == V.CLAVES and "token-del-banco" not in recibidos[0][1] if recibidos else False,
     "n8n recibe el token en la cabecera X-Cierre-Token y, en el cuerpo, solo los siete campos")
debe("n8n: http 200" in log and "token-del-banco" not in log and "127.0.0.1" not in log, "y deja su renglón en el log, sin el token ni la dirección")

print("\n-- 5. El modo local (--sin-n8n) --")


class Bot:
    def __init__(self):
        self.llamadas, self.siguiente, self.caido = [], 500, False

    def enviar(self, chat, msg):
        self.llamadas.append(("enviar", chat, msg))
        if self.caido:
            return False, None, "sin N8N_AUDITORIA_WEBHOOK en .env"
        self.siguiente += 1
        return True, str(self.siguiente), None

    def editar(self, chat, mid, msg):
        self.llamadas.append(("editar", chat, mid, msg))
        return True, None


estado = carpeta / "juez.json"
bot = Bot()


def latido_local(minuto, alertas):
    en = dt.datetime(2026, 11, 11, 10, minuto)
    lat = V.armar(en, respuesta={"ok": not alertas, "alertas": alertas}, vueltas=carpeta / "no-existe.json", lista=LISTA, feriados=[], solo_fallas=True)
    return V.local(lat, en, enviador=bot, estado=estado)


latido_local(0, [])
latido_local(5, ["la base no responde"])
debe(not bot.llamadas, "modo local: el primer latido con la alerta no manda nada")
acc, res = latido_local(10, ["la base no responde"])
env = [c for c in bot.llamadas if c[0] == "enviar"]
debe([c[1] for c in env] == ["5551", "5557"] and all(c[2]["suena"] and c[2]["botones"] == [] and "Falla en recepción" in c[2]["texto"] and "la base no responde" in c[2]["texto"] for c in env),
     "al segundo sale por el bot de auditoría a la lista de fallas (dos chats), con sonido y sin botones")
latido_local(15, ["la base no responde"])
debe(len([c for c in bot.llamadas if c[0] == "enviar"]) == 2, "y no se repite; lo que recuerda entre un latido y otro queda en un archivo")
latido_local(20, [])
latido_local(25, [])
ed = [c for c in bot.llamadas if c[0] == "editar"]
debe([(c[1], c[2]) for c in ed] == [("5551", "501"), ("5557", "502")] and all("✓ resuelto · 10:25 · duró 20 min" in c[3]["texto"] for c in ed),
     "al resolverse edita los mismos dos mensajes: «✓ resuelto · 10:25 · duró 20 min»")
bot2, estado2 = Bot(), carpeta / "juez2.json"
bot2.caido = True
for minuto in (0, 5, 10):
    lat = V.armar(dt.datetime(2026, 11, 11, 11, minuto), respuesta=None, vueltas=carpeta / "no-existe.json", lista=LISTA, feriados=[], solo_fallas=True)
    acc, res = V.local(lat, dt.datetime(2026, 11, 11, 11, minuto), enviador=bot2, estado=estado2)
debe(len(bot2.llamadas) == 4 and not res[0]["ok"] and "sin N8N_AUDITORIA_WEBHOOK" in res[0]["error"],
     "si el bot de auditoría no puede mandar (su flujo sin importar), lo dice y lo vuelve a intentar en el latido siguiente")

print("\n-- 6. El ciclo: una vuelta a la vez, el registro y la vuelta corta --")
candado = carpeta / "ciclo.lock"
debe(C.puede_arrancar(False, candado) == (True, None) and C.puede_arrancar(True, candado) == (True, None), "sin candado, arranca cualquiera")
candado.write_text("2026-11-11 10:00:00 pulso", encoding="utf-8")
debe(C.puede_arrancar(True, candado) == (False, "2026-11-11 10:00:00 pulso") and C.puede_arrancar(False, candado, dormir=lambda s: None) == (False, "2026-11-11 10:00:00 pulso"),
     "con una vuelta completa corriendo, no arranca ni la corta ni otra completa")
candado.write_text("2026-11-11 10:05:00 corta", encoding="utf-8")
debe(C.puede_arrancar(True, candado)[0] is False, "con una corta corriendo, otra corta no arranca")
esperas = []


def duerme(s):
    esperas.append(s)
    if len(esperas) == 2:
        candado.unlink()


debe(C.puede_arrancar(False, candado, dormir=duerme) == (True, None) and len(esperas) == 2, "la completa espera a la corta y arranca cuando termina")
candado.write_text("2026-11-11 10:05:00 corta", encoding="utf-8")
reloj = [time.time()]


def pasa(s):
    reloj[0] += 100


debe(C.puede_arrancar(False, candado, espera=180, reloj=lambda: reloj[0], dormir=pasa)[0] is False, "pero no la espera más de tres minutos")
# La vuelta del cierre espera al pulso (decision de la direccion del 01/12/2026): hasta 20 minutos.
candado.write_text("2026-11-27 18:00:00 pulso", encoding="utf-8")
siestas = []


def siesta(s):
    siestas.append(s)
    if len(siestas) == 3:
        candado.unlink()


debe(C.puede_arrancar(False, candado, dia=True, dormir=siesta) == (True, None) and len(siestas) == 3,
     "la vuelta del cierre espera al pulso que tiene el candado y arranca cuando termina")
candado.write_text("2026-11-27 18:00:00 pulso", encoding="utf-8")
reloj = [time.time()]
veces = []


def cinco_minutos(s):
    veces.append(s)
    reloj[0] += 300


debe(C.puede_arrancar(False, candado, dia=True, reloj=lambda: reloj[0], dormir=cinco_minutos) == (False, "2026-11-27 18:00:00 pulso") and len(veces) == 4
     and C.ESPERA_AL_PULSO == 1200, "pero no lo espera mas de 20 minutos")
candado.write_text("2026-11-27 18:05:00 corta", encoding="utf-8")
siestas[:] = []
debe(C.puede_arrancar(False, candado, dia=True, dormir=siesta) == (True, None), "a una corta tambien la espera")
candado.write_text("2026-11-27 18:00:00 pulso", encoding="utf-8")
nadie = []
debe(C.puede_arrancar(False, candado, dormir=nadie.append) == (False, "2026-11-27 18:00:00 pulso") and not nadie,
     "un pulso NO espera a otro pulso: no arranca, al momento")
candado.write_text("2026-11-27 18:10:00 dia", encoding="utf-8")
debe(C.puede_arrancar(False, candado, dia=True, dormir=nadie.append) == (False, "2026-11-27 18:10:00 dia") and not nadie,
     "y la vuelta del cierre no espera a otra vuelta del cierre")
# Toda vuelta que no arranca deja su renglon en el registro del dia (tambien un pulso).
cuando = dt.datetime(2026, 11, 27, 18, 30, 5)
for corta, dia, titulo in ((False, True, "reporte del dia"), (False, False, "pulso"), (True, False, "vuelta corta")):
    C.no_arranco(argparse.Namespace(corta=corta, dia=dia), "2026-11-27 18:00:00 pulso", 1200 if dia else 0, ahora=cuando, carpeta=carpeta)
registro = (carpeta / "ciclo_2026-11-27.log").read_text(encoding="utf-8")
debe(registro.count("NO ARRANCO: otra vuelta sigue corriendo (2026-11-27 18:00:00 pulso)") == 3
     and "===== 2026-11-27 18:30:05 · reporte del dia NO ARRANCO: otra vuelta sigue corriendo (2026-11-27 18:00:00 pulso) · la espero 20 min 00 s =====" in registro
     and "· pulso NO ARRANCO" in registro and "· vuelta corta NO ARRANCO" in registro,
     "una vuelta que no arranca deja su renglon en el registro del dia: la del cierre (con lo que espero), un pulso y una corta")
debe(C.no_arranco(argparse.Namespace(corta=False, dia=True), "x", 0, ahora=cuando, carpeta=carpeta / "no-existe") .endswith("(x)"),
     "y si el registro no se puede escribir, la vuelta termina igual")
candado.write_text("2026-11-11 10:05:00 corta", encoding="utf-8")
viejo = time.time() - (C.CANDADO_MIN + 1) * 60
os.utime(candado, (viejo, viejo))
debe(C.puede_arrancar(True, candado) == (True, None), "un candado de más de %d minutos es de una vuelta que murió: no cuenta" % C.CANDADO_MIN)
reg = carpeta / "registro.json"
reg.write_text("basura", encoding="utf-8")
C.anotar_vuelta("pulso", dt.datetime(2026, 11, 11, 10, 0), dt.datetime(2026, 11, 11, 10, 2), 0, {"carga": 0, "bot": 0}, reg)
C.anotar_vuelta("corta", dt.datetime(2026, 11, 11, 10, 5), dt.datetime(2026, 11, 11, 10, 5, 30), 1, {"reglas": 1}, reg)
C.anotar_vuelta("dia", dt.datetime(2026, 11, 11, 18, 10), dt.datetime(2026, 11, 11, 18, 16), 0, {"pdf": 0}, reg)
v = json.loads(reg.read_text(encoding="utf-8"))
debe(v["completa"]["tipo"] == "dia" and v["completa"]["fin"] == "2026-11-11 18:16:00" and v["corta"]["codigo"] == 1 and v["corta"]["pasos"] == {"reglas": 1}
     and not list(carpeta.glob("registro.json.tmp")), "el registro guarda la última completa y la última corta, cada una con su fin, su código y sus pasos")
corridos = []
normal = C._correr


def de_mentira(nombre, args, log, esperas=None):
    corridos.append((nombre, args))
    return {"salud": salud_codigo[0], "reglas": reglas_codigo[0]}.get(nombre, 0), ""


salud_codigo, reglas_codigo = [0], [0]
C._correr = de_mentira


class Args:
    def __init__(self, **k):
        self.dia, self.corta, self.mostrar, self.forzar = k.get("dia", False), k.get("corta", False), k.get("mostrar", False), k.get("forzar", False)


try:
    cod, pasos = C.vuelta_corta(Args(corta=True), None)
    debe(corridos == [("carga", ["cargar.py", "--corta"]), ("salud", ["salud.py"]), ("reglas", ["reglas.py", "--recepcion"]), ("bot", ["bot_auditoria.py"])] and cod == 0
         and pasos == {"carga": 0, "salud": 0, "reglas": 0, "bot": 0}, "la vuelta corta: la carga corta, la R00, las reglas de recepción y el bot; sin pulso ni PDF")
    del corridos[:]
    salud_codigo[0] = 2
    cod, pasos = C.vuelta_corta(Args(corta=True), None)
    debe([c[0] for c in corridos] == ["carga", "salud", "bot"] and "reglas" not in pasos, "si la R00 bloquea, la corta tampoco juzga")
    salud_codigo[0], reglas_codigo[0] = 0, 1
    debe(C.vuelta_corta(Args(corta=True), None)[0] == 1, "y si sus reglas fallan, la vuelta termina con error")
    reglas_codigo[0] = 0
    del corridos[:]
    C.vuelta_completa(Args(), None)
    debe(corridos == [("carga", ["cargar.py", "--diario"]), ("salud", ["salud.py"]), ("reglas", ["reglas.py", "--semanas", "1"]), ("mando", ["mando.py"]),
                      ("mensaje", ["pulso.py"]), ("bot", ["bot_auditoria.py"])],
         "la vuelta completa sigue igual que antes, con el Centro de mando (25/11) después de las reglas")
    del corridos[:]
    C.vuelta_completa(Args(dia=True), None)
    debe([c[1] for c in corridos][2:] == [["reglas.py", "--semanas", "5", "--revalorar"], ["mando.py"], ["pulso.py", "--dia"], ["bot_auditoria.py", "--dia"], ["entrega.py"]],
         "y la del cierre también")

    # 11/11/2026: la vuelta que empezó otro día (la PC se durmió a media vuelta) se abandona sin juzgar ni mandar nada.
    ayer = dt.datetime.now().replace(microsecond=0) - dt.timedelta(days=1)
    debe(C.vencida(dt.datetime(2026, 11, 10, 22, 19), dt.date(2026, 11, 11)) and not C.vencida(dt.datetime(2026, 11, 10, 22, 19), dt.date(2026, 11, 10)),
         "una vuelta está vencida cuando ya no es el día en que empezó")

    def abandonada(vuelta, args, inicio):
        del corridos[:]
        try:
            vuelta(args, None, inicio)
            return None
        except C.Vencida as e:
            return str(e)

    debe(abandonada(C.vuelta_completa, Args(dia=True), ayer) == "revisar las fuentes y juzgar" and [c[0] for c in corridos] == ["carga"],
         "la vuelta del cierre que empezó ayer se abandona al terminar la carga: ni reglas, ni mensaje, ni bot, ni PDF")
    debe(abandonada(C.vuelta_completa, Args(), ayer) == "revisar las fuentes y juzgar" and abandonada(C.vuelta_corta, Args(corta=True), ayer) == "revisar las fuentes y juzgar"
         and [c[0] for c in corridos] == ["carga"], "lo mismo la de cada media hora y la corta")
    debe(abandonada(C.vuelta_completa, Args(dia=True), dt.datetime.now()) is None and [c[0] for c in corridos] == ["carga", "salud", "reglas", "mando", "mensaje", "bot", "pdf"],
         "la que empezó hoy corre entera")
    salto, hoy_real = [0], C.hoy

    def cambia_el_dia(nombre, args, log, esperas=None):
        corridos.append((nombre, args))
        if nombre == "reglas":
            salto[0] = 1            # pasa la medianoche mientras corren las reglas
        return 0, ""

    C._correr, C.hoy = cambia_el_dia, (lambda: dt.date.today() + dt.timedelta(days=salto[0]))
    try:
        debe(abandonada(C.vuelta_completa, Args(dia=True), dt.datetime.now()) == "el mensaje" and [c[0] for c in corridos] == ["carga", "salud", "reglas"],
             "si el día cambia más adelante (durante las reglas), se abandona antes del mensaje: no sale nada con fecha de otro día")
    finally:
        C._correr, C.hoy = de_mentira, hoy_real
    reg2 = carpeta / "registro2.json"
    C.anotar_vuelta("pulso", dt.datetime(2026, 11, 10, 16, 0), dt.datetime(2026, 11, 10, 16, 1, 41), 0, {"carga": 0}, reg2)
    dicho = C.abandonar("dia", dt.datetime(2026, 11, 10, 22, 19, 30), "revisar las fuentes y juzgar", reg2, ahora=dt.datetime(2026, 11, 11, 8, 52))
    v2 = json.loads(reg2.read_text(encoding="utf-8"))
    debe("empezó el 10/11 a las 22:19 y ya es 11/11 a las 08:52" in dicho and "no manda nada" in dicho and v2["abandonada"]["tipo"] == "dia"
         and v2["abandonada"]["pasos"] == {"antes_de": "revisar las fuentes y juzgar"} and v2["completa"]["fin"] == "2026-11-10 16:01:41",
         "lo dice («empezó el 10/11 a las 22:19 y ya es 11/11 a las 08:52… no manda nada») y lo anota aparte: no cuenta como vuelta hecha")
    debe(V.horas_del_cierre(reg2)["completa"].startswith("2026-11-10T16:01:41"), "para el latido, la última vuelta completa sigue siendo la que sí terminó")

    # 11/11/2026: la vuelta del cierre, solo a su hora.
    seis = dt.time(18, 0)

    def tipo(hora, **k):
        return C.tipo_de_vuelta(Args(**k), dt.datetime(2026, 11, 11, *hora), seis)

    debe(tipo((9, 0), dia=True) == ("pulso", True) and tipo((17, 59), dia=True) == ("pulso", True),
         "una vuelta del cierre que arranca antes de las 18:00 (la de ayer, que el Programador lanza al encender) corre como una vuelta normal")
    debe(tipo((18, 0), dia=True) == ("dia", False) and tipo((18, 10), dia=True) == ("dia", False) and tipo((22, 19), dia=True) == ("dia", False),
         "desde las 18:00 es la del cierre (también si se atrasó hasta la noche del mismo día)")
    debe(tipo((9, 0), dia=True, forzar=True) == ("dia", False) and tipo((9, 0), dia=True, mostrar=True) == ("dia", False),
         "--forzar la deja ser la del cierre a cualquier hora, y --mostrar también (no manda nada)")
    debe(tipo((9, 0)) == ("pulso", False) and tipo((9, 5), corta=True) == ("corta", False), "las demás vueltas no cambian")
    debe(C.hora_del_cierre() == dt.time(18, 0), "la hora sale de entrega.dia_desde (18:00); sin base, también 18:00")
    del corridos[:]
    C.vuelta_completa(Args(dia=True, forzar=True), None)
    debe(corridos[-1] == ("pdf", ["entrega.py", "--forzar-dia"]), "con --forzar, entrega.py recibe --forzar-dia")
    del corridos[:]
    C.vuelta_completa(Args(dia=True), None)
    debe(corridos[-1] == ("pdf", ["entrega.py"]), "sin él, entrega.py decide: una vez por día y nunca antes de la hora")

    # 11/11/2026: la carga tiene su tope; si se pasa, la vuelta termina con error y lo dice.
    def se_atasca(nombre, args, log, esperas=None):
        corridos.append((nombre, args, (esperas or {}).get(nombre)))
        return (C.NO_TERMINO if nombre == "carga" else 0), ""

    C._correr = se_atasca
    hoy_mismo = dt.datetime.now().replace(microsecond=0)

    def termina(vuelta, args, inicio, **k):
        del corridos[:]
        try:
            vuelta(args, None, inicio, **k)
            return None
        except C.Atascada as e:
            return e.args
        except C.Vencida as e:
            return ("vencida", str(e))

    debe(termina(C.vuelta_completa, Args(), hoy_mismo, tope_carga=1200) == ("La carga", {"carga": C.NO_TERMINO})
         and [c[0] for c in corridos] == ["carga"] and corridos[0][2] == 1200,
         "si la carga pasa su tope (20 minutos), la vuelta termina ahí: ni la R00, ni las reglas, ni el mensaje, ni el bot")
    debe(termina(C.vuelta_completa, Args(dia=True), hoy_mismo, tope_carga=1200) == ("La carga", {"carga": C.NO_TERMINO})
         and termina(C.vuelta_corta, Args(corta=True), hoy_mismo) == ("La carga", {"carga": C.NO_TERMINO}) and corridos[0][2] == C.ESPERA_CORTA["carga"],
         "lo mismo la del cierre (sin PDF) y la corta, que tiene 5 minutos")
    debe(termina(C.vuelta_completa, Args(dia=True), ayer, tope_carga=1200) == ("vencida", "revisar las fuentes y juzgar"),
         "y si además ya es otro día, gana lo de «empezó otro día»: se abandona sin error (lo del 10/11)")
    C._correr = de_mentira
    reg3 = carpeta / "registro3.json"
    C.anotar_vuelta("pulso", dt.datetime(2026, 11, 11, 9, 0), dt.datetime(2026, 11, 11, 9, 2), 0, {"carga": 0}, reg3)
    dicho = C.atascada("pulso", dt.datetime(2026, 11, 11, 9, 30), "La carga", {"carga": C.NO_TERMINO}, reg3, ahora=dt.datetime(2026, 11, 11, 9, 50))
    v3 = json.loads(reg3.read_text(encoding="utf-8"))
    debe("La carga pasó su tope de tiempo" in dicho and "termina aquí, con error (código 124)" in dicho and v3["completa"]["codigo"] == 124
         and v3["completa"]["fin"] == "2026-11-11 09:50:00" and V.horas_del_cierre(reg3)["completa_codigo"] == 124,
         "lo dice y queda como la última vuelta, con código 124: el latido lo lleva y n8n avisa «el cierre terminó con error»")
    debe(C.tope_de_la_carga() == 1200, "el tope sale de ciclo.carga_tope_min (20 minutos); sin base, también 20")
finally:
    C._correr = normal

# El tope de un paso, de verdad: se mide con la hora real, que cuenta lo que la PC pasó dormida.
registro = io.StringIO()
with contextlib.redirect_stdout(io.StringIO()):
    t0 = time.time()
    rapido = C._correr("carga", ["-c", "print('hola')"], registro)
    lento = C._correr("carga", ["-c", "import time; print('empezó', flush=True); time.sleep(60)"], registro, {"carga": 2}, cada=1)
    tardo = time.time() - t0
    vistas = [0]

    def reloj_que_duerme():
        vistas[0] += 1
        return time.time() + (10 * 3600 if vistas[0] > 2 else 0)        # después de la segunda mirada, la PC «durmió» diez horas

    t1 = time.time()
    dormido = C._correr("carga", ["-c", "import time; time.sleep(60)"], registro, {"carga": 1200}, reloj=reloj_que_duerme, cada=1)
    desperto = time.time() - t1
debe(rapido == (0, "hola\n") and lento[0] == C.NO_TERMINO and "empezó" in lento[1] and "NO TERMINO" in lento[1] and tardo < 15,
     "un paso que pasa su tope se detiene (código 124) y conserva lo que alcanzó a decir; el que termina a tiempo, igual que antes")
debe(dormido[0] == C.NO_TERMINO and desperto < 10 and "codigo 124" in registro.getvalue(),
     "si la PC duerme diez horas a media carga, al despertar el paso muere en segundos (%.0f s), no 37,945 segundos después" % desperto)

import cargar as CG       # noqa: E402
orden = []
guardados = (CG.cargar_kardex, CG.cargar_movimientos, CG.cargar_recepciones, sys.modules.get("cargar_recepcion"))
import cargar_recepcion as CRx      # noqa: E402
import salud as Sx                  # noqa: E402
cargar_rec = CRx.cargar
pausada_real = Sx.pausada
# 13/11/2026: la recepcion del servicio puede estar en pausa en la base real (recepcion.reglas_activas = 0, mientras se muda a
# SERVIDOR-DPE). La vuelta corta se prueba con la recepcion prendida (simulada) y, aparte, en pausa.
Sx.pausada = lambda cur: False
CG.cargar_kardex = lambda *a, **k: orden.append("kardex")
CG.cargar_movimientos = lambda *a, **k: orden.append("movimientos")
CG.cargar_recepciones = lambda *a, **k: orden.append("compras")
CRx.cargar = lambda *a, **k: orden.append("recepcion")
try:
    with contextlib.redirect_stdout(io.StringIO()):
        codigo = CG.corta()
    debe(orden == ["kardex", "movimientos", "compras", "recepcion"] and codigo == 0,
         "cargar.py --corta: el kardex incremental, las compras del ERP y la recepción del servicio, en ese orden, y nada más")
    CG.cargar_recepciones = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("el SIC no contesta"))
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = CG.corta()
    debe(codigo == 1 and "PASOS QUE FALLARON: compras del ERP" in salida.getvalue() and orden[-1] == "recepcion", "si un paso falla lo dice y sigue con los demás")
    CG.cargar_recepciones = lambda *a, **k: orden.append("compras")
    Sx.pausada = lambda cur: True
    del orden[:]
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = CG.corta()
    debe(orden == ["kardex", "movimientos", "compras"] and codigo == 0 and "en pausa" in salida.getvalue(),
         "con la recepción del servicio en pausa, la vuelta corta no lee su base y lo dice (%s)" % ", ".join(orden))
finally:
    CG.cargar_kardex, CG.cargar_movimientos, CG.cargar_recepciones = guardados[:3]
    CRx.cargar = cargar_rec
    Sx.pausada = pausada_real

print("\n-- 6b. reglas.py --recepcion: solo las reglas de recepción --")
with A.Prueba(estrenadas=("R24",)) as p:
    p.meter("mod.fct_rec_recepcion", [{"rec_id": "REC-T-1", "almacen": "101", "proveedor_nombre": "PROVEEDOR ROBLE", "estado": "Recibida",
                                      "recibida_en": dt.datetime.now().replace(microsecond=0) - dt.timedelta(days=20), "entrega_sin_firma": 1}])
    p.lote_recepcion(dt.datetime.now().replace(microsecond=0))
    eid = A.R.abrir_ejecucion(p.cur, tipo="manual", modo="marcha_blanca")
    A.R.registrar(p.cur, eid, {"regla_id": "R05", "severidad": "A", "tipo": "ENVÍO ABIERTO", "documento_erp": "ENV-BANCO-1", "almacen_id": 101, "empresa": "DPE",
                               "detalle": "de otra regla: la vuelta corta no la toca", "sla_horas": 48, "semana_hecho": "2026-W46"})
    otra = p.cur.execute("SELECT MAX(hallazgo_id) FROM aud.hallazgo").fetchone()[0]
    time.sleep(1.1)

    class SinGuardar:
        def cursor(self):
            return p.con.cursor()

        def commit(self):
            pass

        def rollback(self):
            pass

    @contextlib.contextmanager
    def misma(database=None, autocommit=True):
        yield SinGuardar()

    normal_con, argv = A.B.conexion, sys.argv
    A.B.conexion, sys.argv = misma, ["reglas.py", "--recepcion"]
    salida = io.StringIO()
    try:
        with contextlib.redirect_stdout(salida):
            codigo = A.R.main()
    finally:
        A.B.conexion, sys.argv = normal_con, argv
    texto = salida.getvalue()
    debe(codigo == 0 and all(x in texto for x in ("R16:", "R24:", "R26:", "R04 (RECs del servicio)", "R08 (negativo al contar)", "R12 (referencias del servicio)")),
         "corre R16 a R26 y lo de R04, R08 y R12 que juzga las RECs del servicio")
    debe(not re.search(r"^R(01|02|03|05|06|07|09|10|11|13|14|15):|^R04: |^R12: |^R08 \(foto", texto, flags=re.M), "y ninguna de las otras reglas")
    h24 = p.hallazgos("R24")
    h04 = [x for x in p.hallazgos("R04") if x["tipo"] == "ENTRADA PENDIENTE, VENCIDA"]
    debe(len(h24) == 1 and h24[0]["rec"] == "REC-T-1" and len(h04) == 1, "nacen sus hallazgos: el chofer que no firmó (R24) y la entrada vencida de la misma REC (R04)")
    est = A.R._txt(p.cur.execute("SELECT estado FROM aud.hallazgo WHERE hallazgo_id = ?", otra).fetchone()[0])
    debe(est == "Abierta", "lo abierto de otra regla queda como estaba: la vuelta corta no lo da por desaparecido (%s)" % est)

print("\n-- 7. Las tareas y las variables --")
ps1 = (AQUI / "programar_tareas.ps1").read_text(encoding="utf-8")
bloque = ps1[ps1.index("# El latido (etapa 6, F5)"):ps1.index("# El historial del Programador de tareas")]
debe("'Cierre semanal - latido'" in ps1 and "vigilante_salud.py" in bloque and "-LogonType S4U" in bloque and "Interactive" not in bloque and "-AtStartup" in bloque
     and "New-TimeSpan -Minutes 5" in bloque and "$sinSesion" in bloque and "-Trigger @($alIniciar, $desdeAhora)" in bloque,
     "el latido: sin sesión iniciada (S4U, como el vigía), al iniciar el sistema y cada 5 minutos; no «solo con la sesión iniciada»")
corta = ps1[ps1.index("# La vuelta corta (etapa 6, F5)"):ps1.index("# El latido (etapa 6, F5)")]
debe("'Cierre semanal - vuelta corta'" in ps1 and "' --corta'" in corta and "'07:05'" in corta and "New-TimeSpan -Minutes 10" in corta and "-Principal $quien" in corta
     and "$quien = New-ScheduledTaskPrincipal -UserId $usuario -LogonType S4U" in ps1,
     "la vuelta corta: de lunes a viernes cada 10 minutos desde las 07:05 (nunca junto con la completa), también sin sesión")
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$e = $null; $t = $null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s', [ref]$t, [ref]$e); $e.Count" % (AQUI / "programar_tareas.ps1")],
                   capture_output=True, text=True, timeout=120)
debe(r.stdout.strip() == "0", "programar_tareas.ps1 no tiene errores de sintaxis (%s)" % (r.stdout.strip() or r.stderr.strip()[:120]))
ejemplo = (RAIZ / ".env.ejemplo").read_text(encoding="utf-8")
debe("N8N_SALUD_WEBHOOK=" in ejemplo and "N8N_SALUD_TOKEN=" in ejemplo, ".env.ejemplo trae N8N_SALUD_WEBHOOK y N8N_SALUD_TOKEN (sin valores)")
shutil.rmtree(carpeta, ignore_errors=True)

debe.fin("vigilante de salud")
