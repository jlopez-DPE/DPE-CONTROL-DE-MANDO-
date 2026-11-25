# -*- coding: utf-8 -*-
"""
banco_configuracion.py - Ninguna configuracion que falte pasa en silencio (11/11/2026).

  1. configuracion.py: lo que falta, lo que se dice y el codigo 78. Sin python-dotenv y sin el .env.
  2. Procesos de verdad: importar base.py o sic.py sin python-dotenv termina con 78 y dice que falta.
  3. Cada programa exige lo suyo al arrancar, antes de tocar la base: la vuelta, la carga, el mensaje, los PDF, el aviso,
     el bot de auditoria y el latido.
  4. La R00: la fila CONFIGURACION.
  5. El codigo no se traga un import: ningun «except ImportError: pass» en el cierre.

Nada de esto escribe en la base: las pruebas que llaman a un main() le ponen antes una conexion que explota.

    python banco_configuracion.py
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
AQUI = RAIZ / "cierre_semanal"
sys.path.insert(0, str(AQUI))
import base as B                # noqa: E402
import configuracion as CFG     # noqa: E402
import ciclo as C               # noqa: E402
import salud as S               # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


def muere(fn):
    """La excepcion FaltaConfiguracion con que termina fn(), o None si no termino asi. Calla lo que se dice por la salida de errores."""
    viejo = sys.stderr
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
    try:
        fn()
        return None
    except CFG.FaltaConfiguracion as e:
        return e
    finally:
        sys.stderr.close()
        sys.stderr = viejo


COMPLETO = {v: "x" for g in CFG.GRUPOS.values() for v, _ in g}
SECRETO = "valor-que-nunca-debe-salir-9431"

# ── 1. configuracion.py ─────────────────────────────────────────────────────
print("\n-- 1. Lo que falta, lo que se dice y el código --")
debe(CFG.faltantes("erp", "avisos", "recepcion", "auditoria", "salud", entorno=COMPLETO) == [], "con todo puesto no falta nada")
debe([v for v, _ in CFG.faltantes("erp", entorno={})] == ["SQL_SERVER", "SQL_USER", "SQL_PASSWORD"], "sin nada, del ERP faltan el servidor, el usuario y la clave")
debe([v for v, _ in CFG.faltantes("avisos", "recepcion", entorno=dict(COMPLETO, N8N_CIERRE_TOKEN="   ", RECEPCION_API_CLAVE=""))]
     == ["N8N_CIERRE_TOKEN", "RECEPCION_API_CLAVE"], "una variable vacía o con solo espacios es una que falta")
debe(CFG.faltantes("auditoria", entorno=dict(COMPLETO, N8N_SALUD_WEBHOOK="")) == [], "lo de un grupo que no se pidió no cuenta")
e = muere(lambda: CFG.exigir("erp", "avisos", programa="la vuelta del cierre", entorno={"SQL_SERVER": SECRETO, "SQL_USER": "u", "N8N_CIERRE_WEBHOOK": SECRETO}))
debe(e is not None and e.code == CFG.CODIGO == 78, "exigir termina el programa con el código 78")
debe(e is not None and e.texto.startswith("FALTA CONFIGURACIÓN: la vuelta del cierre no arranca. Falta:") and len(e.texto.splitlines()) == 3,
     "dice qué programa no arranca y un renglón por cada cosa que falta")
debe(e is not None and "SQL_PASSWORD: la clave del usuario del ERP" in e.texto and "N8N_CIERRE_TOKEN" in e.texto, "nombra la variable y para qué sirve")
debe(e is not None and SECRETO not in e.texto and CFG.corto(e.faltan) == "SQL_PASSWORD, N8N_CIERRE_TOKEN", "nunca lleva el valor de nada, solo los nombres")
debe(muere(lambda: CFG.exigir("erp", entorno=COMPLETO)) is None, "con todo puesto, exigir no hace nada")


def sin_libreria():
    raise ImportError("No module named 'dotenv'")


e = muere(lambda: CFG.cargar_env(programa="la carga", importar=sin_libreria))
debe(e is not None and e.code == 78 and "python-dotenv" in e.texto and "pip install -r cierre_semanal\\requirements.txt" in e.texto,
     "sin python-dotenv: termina con 78, la nombra y dice cómo instalarla")
with tempfile.TemporaryDirectory() as tmp:
    e = muere(lambda: CFG.cargar_env(Path(tmp) / ".env"))
    debe(e is not None and e.code == 78 and ".env" in e.texto and ".env.ejemplo" in e.texto, "sin el archivo .env: termina con 78 y dice de dónde copiarlo")
    (Path(tmp) / ".env").write_text("BANCO_CONFIGURACION_PRUEBA=leida\n", encoding="utf-8")
    os.environ.pop("BANCO_CONFIGURACION_PRUEBA", None)
    debe(muere(lambda: CFG.cargar_env(Path(tmp) / ".env")) is None and os.environ.pop("BANCO_CONFIGURACION_PRUEBA", None) == "leida",
         "con la librería y el archivo, el .env se lee")

# ── 2. Procesos de verdad ───────────────────────────────────────────────────
print("\n-- 2. Sin python-dotenv, de verdad --")
PY = sys.executable
# Los procesos hijos escriben en UTF-8, como cuando los lanza ciclo.py: aqui se lee su salida en UTF-8, y sin esto el banco
# solo pasaba si quien lo corria tenia PYTHONIOENCODING o PYTHONUTF8 puestos («CONFIGURACIÓN» llegaba en cp1252). 25/11/2026.
ENTORNO = dict(os.environ, PYTHONIOENCODING="utf-8")
SIN = "import sys; sys.modules['dotenv'] = None; "      # asi falla «from dotenv import ...» aunque este instalada
r = subprocess.run([PY, "-c", SIN + "import base"], cwd=str(AQUI), capture_output=True, text=True, env=ENTORNO, encoding="utf-8", errors="replace")
debe(r.returncode == 78, "importar base.py sin python-dotenv termina con el código 78 (salió %d)" % r.returncode)
debe("FALTA CONFIGURACIÓN" in r.stderr and "python-dotenv" in r.stderr and "Traceback" not in r.stderr, "y lo dice por la salida de errores, sin un Traceback")
r = subprocess.run([PY, "-c", SIN + "import ciclo, sys; sys.argv = ['ciclo.py', '--mostrar']; import base"], cwd=str(AQUI), capture_output=True, text=True, env=ENTORNO,
                   encoding="utf-8", errors="replace")
debe(r.returncode == 78, "ciclo.py importa sin la librería, pero base.py no")
r = subprocess.run([PY, "-c", SIN + "sys.path.insert(0, 'src'); import sic"], cwd=str(RAIZ), capture_output=True, text=True, env=ENTORNO, encoding="utf-8", errors="replace")
debe(r.returncode == 78 and "python-dotenv" in r.stderr and "Traceback" not in r.stderr, "importar src/sic.py sin python-dotenv también termina con 78 y lo dice")
r = subprocess.run([PY, "-c", "import base; print('ok')"], cwd=str(AQUI), capture_output=True, text=True, env=ENTORNO, encoding="utf-8", errors="replace")
debe(r.returncode == 0 and r.stdout.strip() == "ok", "con la librería y el .env de esta PC, base.py importa")
debe(muere(lambda: CFG.exigir("erp", "avisos", "recepcion")) is None, "el .env de esta PC tiene lo obligatorio: el ERP, el flujo del cierre y la clave de recepción")

# ── 3. Cada programa, antes de tocar la base ────────────────────────────────
print("\n-- 3. Cada programa exige lo suyo al arrancar --")
debe(C.grupos_de_la_vuelta(False, False, False) == ["erp", "recepcion", "avisos"], "la vuelta completa: el ERP, recepción y el flujo del cierre")
debe(C.grupos_de_la_vuelta(True, False, False) == ["erp", "recepcion"], "la vuelta corta no manda por el flujo del cierre")
debe(C.grupos_de_la_vuelta(False, False, True) == ["erp", "recepcion", "avisos", "auditoria"] and C.grupos_de_la_vuelta(True, False, True)[-1] == "auditoria",
     "con el bot de auditoría prendido, también su flujo")
debe(C.grupos_de_la_vuelta(False, True, True) == ["erp", "recepcion"], "con --mostrar no manda: no pide los flujos")
debe(C.grupos_de_la_vuelta(False, False, False, True) == ["erp", "recepcion", "avisos", "mando"] and C.grupos_de_la_vuelta(True, False, False, True) == ["erp", "recepcion"]
     and C.grupos_de_la_vuelta(False, True, False, True) == ["erp", "recepcion"],
     "con el Centro de mando prendido (25/11) la vuelta completa pide su carpeta; la corta y --mostrar, no")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    logs_de_verdad = C.LOGS
    C.LOGS = tmp
    try:
        vueltas = tmp / "vueltas.json"
        vueltas.write_text(json.dumps({"completa": {"tipo": "pulso", "codigo": 0}, "corta": {"tipo": "corta", "codigo": 0}}), encoding="utf-8")
        ahora = dt.datetime(2026, 11, 11, 9, 30)
        a = argparse.Namespace(corta=False, dia=False, mostrar=False)
        sin_clave = lambda: CFG.exigir("erp", "avisos", programa="la vuelta del cierre", entorno=dict(COMPLETO, SQL_PASSWORD=""))   # noqa: E731
        cod = None
        e = muere(lambda: globals().__setitem__("cod", C.sin_configuracion(a, ahora, vueltas, sin_clave)))
        debe(e is None and cod == 78, "la vuelta a la que le falta una variable no arranca: devuelve 78")
        v = json.loads(vueltas.read_text(encoding="utf-8"))
        debe(v["completa"]["codigo"] == 78 and v["completa"]["pasos"] == {"configuracion": 78} and v["corta"]["codigo"] == 0,
             "queda anotada como la última vuelta completa, con código 78: el latido lo lleva y n8n avisa")
        registro = (tmp / "ciclo_2026-11-11.log").read_text(encoding="utf-8")
        debe("la vuelta no arranca" in registro and "SQL_PASSWORD: la clave del usuario del ERP" in registro, "y lo dice en el registro de la vuelta")
        a_corta = argparse.Namespace(corta=True, dia=False, mostrar=False)
        muere(lambda: C.sin_configuracion(a_corta, ahora, vueltas, sin_clave))
        debe(json.loads(vueltas.read_text(encoding="utf-8"))["corta"]["codigo"] == 78, "la corta, en la suya")
        vueltas.write_text(json.dumps({"completa": {"tipo": "pulso", "codigo": 0}}), encoding="utf-8")
        a_ver = argparse.Namespace(corta=False, dia=True, mostrar=True)
        muere(lambda: globals().__setitem__("cod", C.sin_configuracion(a_ver, ahora, vueltas, sin_clave)))
        debe(cod == 78 and json.loads(vueltas.read_text(encoding="utf-8"))["completa"]["codigo"] == 0, "con --mostrar tampoco arranca, pero no anota nada")
        debe(C.sin_configuracion(a, ahora, vueltas, lambda: None) is None, "con todo puesto, la vuelta sigue")
    finally:
        C.LOGS = logs_de_verdad
debe(C.sin_configuracion(argparse.Namespace(corta=False, dia=False, mostrar=True)) is None, "con el .env de esta PC, la vuelta de verdad pasa la revisión")


def main_sin(modulo, argv, quitar, poner=None):
    """
    Corre modulo.main() con esas variables fuera del entorno y una conexion que explota: si el programa pasara de la revision,
    tocaria la base y la prueba lo diria. Devuelve (FaltaConfiguracion o None, llego a la base).
    """
    viejo_argv, viejo_con, guardado = sys.argv, B.conexion, {k: os.environ.get(k) for k in list(quitar) + list(poner or {})}
    llego = []

    def explota(*a, **k):
        llego.append(1)
        raise AssertionError("llegó a la base")

    sys.argv = [modulo.__name__ + ".py"] + argv
    B.conexion = explota
    for k in quitar:
        os.environ.pop(k, None)
    os.environ.update(poner or {})
    try:
        try:
            e = muere(modulo.main)
        except AssertionError:
            e = None
        return e, bool(llego)
    finally:
        sys.argv, B.conexion = viejo_argv, viejo_con
        for k, v in guardado.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


import cargar as CA             # noqa: E402
import entrega as EN            # noqa: E402
import notificar as NO          # noqa: E402
import pulso as PU              # noqa: E402
import vigilante_salud as V     # noqa: E402

e, llego = main_sin(CA, ["--diario"], ["SQL_PASSWORD"])
debe(e is not None and e.code == 78 and CFG.corto(e.faltan) == "SQL_PASSWORD" and not llego, "la carga sin la clave del ERP: termina con 78 antes de tocar la base")
for modulo, nombre in ((PU, "el mensaje del cierre"), (EN, "los reportes en PDF"), (NO, "el aviso del cierre")):
    e, llego = main_sin(modulo, [], ["N8N_CIERRE_WEBHOOK", "N8N_CIERRE_TOKEN"])
    debe(e is not None and e.code == 78 and CFG.corto(e.faltan) == "N8N_CIERRE_WEBHOOK, N8N_CIERRE_TOKEN" and not llego and nombre in e.texto,
         "%s sin el flujo de n8n: termina con 78 y no «manda a nadie» en silencio" % nombre)
    e, llego = main_sin(modulo, ["--mostrar"], ["N8N_CIERRE_WEBHOOK", "N8N_CIERRE_TOKEN"])
    debe(e is None and llego, "  con --mostrar no manda: no lo exige y sigue")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    logs_latido, armar = V.LOGS, V.armar
    V.LOGS = tmp

    def no_debe_armar(*a, **k):
        raise AssertionError("armó el latido")

    V.armar = no_debe_armar
    try:
        e, _ = main_sin(V, [], ["N8N_SALUD_WEBHOOK", "N8N_SALUD_TOKEN"])
        debe(e is not None and e.code == 78 and CFG.corto(e.faltan) == "N8N_SALUD_WEBHOOK, N8N_SALUD_TOKEN", "el latido sin su flujo: termina con 78 y no arma nada")
        hoy = dt.date.today()
        renglon = S.ultimo_latido(hoy, tmp)
        debe(renglon is not None and "FALTA CONFIGURACIÓN: el latido no sale. Falta N8N_SALUD_WEBHOOK, N8N_SALUD_TOKEN" in renglon,
             "y lo deja en el registro del latido de hoy")
        e, _ = main_sin(V, [], ["RECEPCION_API_CLAVE"], {"N8N_SALUD_WEBHOOK": "http://127.0.0.1:9/x", "N8N_SALUD_TOKEN": "x"})
        debe(e is not None and CFG.corto(e.faltan) == "RECEPCION_API_CLAVE", "el latido sin la clave de recepción no arranca: sin ella el servicio «parece apagado»")
        e, _ = main_sin(V, ["--sin-n8n"], ["N8N_AUDITORIA_WEBHOOK", "N8N_AUDITORIA_TOKEN"])
        debe(e is not None and CFG.corto(e.faltan) == "N8N_AUDITORIA_WEBHOOK, N8N_AUDITORIA_TOKEN", "el latido en modo local pide el flujo del bot de auditoría, que es por donde manda")
        debe(S.ultimo_latido(hoy - dt.timedelta(days=1), tmp) is None, "sin registro del latido de ese día, no hay renglón")
    finally:
        V.LOGS, V.armar = logs_latido, armar

# ── 4. La R00 ───────────────────────────────────────────────────────────────
print("\n-- 4. La R00: la fila CONFIGURACION --")
debe(S.juzgar_configuracion([]) == ("ok", "completa"), "sin nada que falte: ok")
debe(S.juzgar_configuracion(CFG.faltantes("erp", "avisos", entorno=dict(COMPLETO, SQL_PASSWORD="", N8N_CIERRE_TOKEN="")))
     == ("avisa", "falta en el .env: SQL_PASSWORD, N8N_CIERRE_TOKEN"), "una variable obligatoria que falta: avisa y la nombra")
faltan_bot = CFG.faltantes("auditoria", entorno={})
debe(S.juzgar_configuracion([], False, faltan_bot, ["no existe destinatarios.json"]) == ("ok", "completa"), "con el bot de auditoría apagado, lo suyo no cuenta")
n, d = S.juzgar_configuracion([], True, faltan_bot, ["no existe destinatarios.json", "otro"])
debe(n == "avisa" and "el bot de auditoría está prendido y falta en el .env: N8N_AUDITORIA_WEBHOOK, N8N_AUDITORIA_TOKEN" in d
     and "destinatarios.json: no existe destinatarios.json (y 1 más)" in d, "con el bot prendido: su flujo y su lista de destinatarios")
n, d = S.juzgar_configuracion([], latido="09:35:00 FALTA CONFIGURACIÓN: el latido no sale. Falta N8N_SALUD_WEBHOOK, N8N_SALUD_TOKEN")
debe((n, d) == ("avisa", "el latido no sale. Falta N8N_SALUD_WEBHOOK, N8N_SALUD_TOKEN"), "si el latido de hoy dijo que no sale por configuración, la R00 lo repite")
debe(S.juzgar_configuracion([], latido="09:35:00 ok · 0 alertas · n8n: http 200") == ("ok", "completa"), "un latido que salió bien no dice nada")
ojo = C.avisos((0, ""), (0, ""), (0, "OK ERP: leído a las 09:30\nAVISA CONFIGURACION: falta en el .env: N8N_CIERRE_TOKEN"))
debe(ojo == "falta en el .env: N8N_CIERRE_TOKEN", "y sale en el renglón «OJO» del mensaje: " + str(ojo))
with B.conexion() as con:
    cur = con.cursor()
    antes = cur.execute("SELECT COUNT(*) FROM ctl.salud").fetchone()[0]
    fila = S.revisar_configuracion(cur, dt.datetime.now(), entorno=dict(COMPLETO, RECEPCION_API_CLAVE=""), destinatarios={"errores": []}, latido=None)
    debe(fila["fuente"] == "CONFIGURACION" and fila["nivel"] == "avisa" and "RECEPCION_API_CLAVE" in fila["detalle"], "contra la base: la fila dice lo que falta")
    r = S.revisar(cur)
    conf = [x for x in r if x["fuente"] == "CONFIGURACION"]
    debe(len(conf) == 1 and conf[0]["nivel"] in ("ok", "avisa") and len("CONFIGURACION") <= 20, "la revisión de la R00 trae su fila CONFIGURACION: %s · %s"
         % (conf[0]["nivel"] if conf else "—", conf[0]["detalle"] if conf else "—"))
    debe(cur.execute("SELECT COUNT(*) FROM ctl.salud").fetchone()[0] == antes, "revisar no escribe")

# ── 5. El codigo ────────────────────────────────────────────────────────────
print("\n-- 5. El código no se traga un import --")
TRAGA = re.compile(r"except\s+(?:\(?[\w., ]*\b(?:ImportError|ModuleNotFoundError)\b[\w., ]*\)?)\s*(?:as\s+\w+\s*)?:\s*(?:#[^\n]*)?\n\s*(?:pass|continue)\b")
malos = []
for ruta in sorted(AQUI.glob("*.py")) + sorted((RAIZ / "src").glob("*.py")):
    if ruta.name.startswith("banco_"):
        continue
    if TRAGA.search(ruta.read_text(encoding="utf-8", errors="replace")):
        malos.append(ruta.name)
debe(not malos, "ningún «except ImportError: pass» en el cierre ni en src: %s" % (", ".join(malos) or "ninguno"))
debe(TRAGA.search("try:\n    from dotenv import load_dotenv\nexcept ImportError:\n    pass\n") is not None, "  (la búsqueda sí encuentra el de antes)")
base_py = (AQUI / "base.py").read_text(encoding="utf-8")
debe("CFG.cargar_env(RAIZ / \".env\")" in base_py and "load_dotenv" not in base_py, "base.py lee el .env por configuracion.py, sin su propio try/except")

print("\n=== CONFIGURACIÓN: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
