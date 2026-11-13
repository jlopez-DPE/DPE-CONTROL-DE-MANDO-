# -*- coding: utf-8 -*-
"""
banco_configuracion.py - Ninguna configuración que falte pasa en silencio (11/11/2026): sin turnos/.env, sin una clave
obligatoria, sin el SIC o sin un archivo de parámetros obligatorio, el servicio y el puente no arrancan; dicen qué falta y
terminan con el código 78.

    turnos\\.venv\\Scripts\\python turnos\\banco_configuracion.py

No toca el servicio ni la base: Config con un .env de mentira, y correr.py y puente.py de verdad con una variable vaciada
desde el entorno y una base que no existe (si la revisión fallara, no llegarían a ninguna parte).
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import config as CFG                    # noqa: E402
import vigia as V                       # noqa: E402
from config import Config               # noqa: E402
from parametros import Parametros       # noqa: E402
from sic_lectura import SIC             # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


def nombres(faltan):
    return [q for q, _ in faltan]


tmp = Path(tempfile.mkdtemp(prefix="bconfig_"))
ENV = tmp / ".env"
SECRETO = "valor-que-nunca-debe-salir-5512"
COMPLETO = {"TURNOS_API_CLAVE": SECRETO, "TURNOS_SECRETO": "s", "TURNOS_BASE_URL": "http://10.0.0.5:8080", "TURNOS_BOT_TOKEN": "t", "TURNOS_BOT_USERNAME": "bot",
            "TURNOS_PUENTE_DIR": str(tmp)}


def cfg(**extra):
    return Config(ruta_env=ENV, extra=dict(COMPLETO, **extra), usar_entorno=False)


# ── 1. Lo que falta ─────────────────────────────────────────────────────────
print("\n-- 1. Lo que falta para arrancar --")
f = CFG.faltantes(cfg())
debe(nombres(f) == [".env"] and "turnos\\.env.ejemplo" in f[0][1] and "preparar.py" in f[0][1], "sin el archivo .env: falta el archivo, y dice de dónde copiarlo y qué correr")
debe(nombres(CFG.faltantes(cfg(), "puente")) == [".env"] and nombres(CFG.faltantes(cfg(), "respaldo")) == [".env"], "también para el puente y para el respaldo")
ENV.write_text("# vacío\n", encoding="utf-8")
debe(CFG.faltantes(cfg()) == [], "con el archivo y todo puesto, no falta nada")
vacio = Config(ruta_env=ENV, usar_entorno=False)
debe(nombres(CFG.faltantes(vacio)) == ["TURNOS_API_CLAVE", "TURNOS_SECRETO", "TURNOS_BASE_URL", "TURNOS_BOT_TOKEN", "TURNOS_BOT_USERNAME"],
     "con el archivo vacío: la clave de la API, el secreto, la dirección y el bot")
debe(nombres(CFG.faltantes(cfg(TURNOS_API_CLAVE="   "))) == ["TURNOS_API_CLAVE"], "una variable con solo espacios es una que falta")
debe(CFG.faltantes(cfg(TURNOS_TELEGRAM_MODO="apagado", TURNOS_BOT_TOKEN="", TURNOS_BOT_USERNAME="")) == [], "con Telegram apagado a propósito, el bot no se exige")
debe(nombres(CFG.faltantes(cfg(TURNOS_TELEGRAM_MODO="webhook"))) == ["TURNOS_TELEGRAM_WEBHOOK_SECRETO"], "en modo webhook hace falta su secreto")
debe(nombres(CFG.faltantes(cfg(TURNOS_TELEGRAM_MODO="pollin"))) == ["TURNOS_TELEGRAM_MODO"], "un modo de Telegram mal escrito no se toma por otro: se dice")
debe(nombres(CFG.faltantes(cfg(TURNOS_SALIDA="n8n"))) == ["TURNOS_N8N_WEBHOOK", "TURNOS_N8N_TOKEN"], "con la salida por n8n hacen falta su dirección y su token")
debe(nombres(CFG.faltantes(cfg(TURNOS_SALIDA="correo"))) == ["TURNOS_SALIDA"], "una salida que no existe se dice")
debe(nombres(CFG.faltantes(vacio, "puente")) == ["TURNOS_PUENTE_DIR"] and CFG.faltantes(cfg(), "puente") == [], "el puente solo exige su carpeta")
debe(CFG.faltantes(vacio, "respaldo") == [], "el respaldo solo exige el archivo")
sin_sic = SIC.faltan_env({})
debe(nombres(sin_sic) == ["SQL_SERVER", "SQL_USER", "SQL_PASSWORD"], "sin nada del SIC: el servidor, el usuario y la clave")
debe(nombres(SIC.faltan_env({"SQL_SERVER": "x", "SQL_USE_WINDOWS_AUTH": "1"})) == [], "con la sesión de Windows no hacen falta usuario ni clave")
debe(nombres(SIC.faltan_env({"SQL_SERVER": "x", "SQL_USER": "u"})) == ["SQL_PASSWORD"], "con usuario y sin clave: falta la clave")
debe(nombres(CFG.faltantes(cfg(), "servicio", sin_sic)) == ["SQL_SERVER", "SQL_USER", "SQL_PASSWORD"] and CFG.faltantes(cfg(), "puente", sin_sic) == [],
     "lo del SIC cuenta para el servicio y no para el puente")
# El SIC puede ir en el .env de la raiz (la laptop, junto al cierre) o en turnos/.env (una instalacion solo de recepcion).
raiz_env, turnos_env = tmp / "raiz.env", tmp / "turnos.env"
raiz_env.write_text("SQL_SERVER=servidor-de-la-raiz\nSQL_USER=usuario-raiz\nSQL_PASSWORD=x\n", encoding="utf-8")
turnos_env.write_text("SQL_SERVER=\nSQL_USER=usuario-turnos\nSQL_DATABASE=\nTURNOS_API_CLAVE=no-es-del-sic\n", encoding="utf-8")
v = SIC.valores_env(raiz_env, turnos_env, {})
debe(v.get("SQL_SERVER") == "servidor-de-la-raiz" and v.get("SQL_USER") == "usuario-turnos" and "SQL_DATABASE" not in v and "TURNOS_API_CLAVE" not in v,
     "una línea del SIC que turnos/.env deja vacía no tapa la del .env de la raíz; una con valor sí manda")
solo = tmp / "solo_turnos.env"
solo.write_text("SQL_SERVER=servidor\nSQL_USER=u\nSQL_PASSWORD=p\nSQL_DATABASE=\nOPT_DATABASE=\nSQL_DRIVER=\n", encoding="utf-8")
debe(SIC.faltan_env(SIC.valores_env(tmp / "no_hay.env", solo, {})) == [] and nombres(SIC.faltan_env(SIC.valores_env(tmp / "no_hay.env", tmp / "tampoco.env", {}))) == ["SQL_SERVER", "SQL_USER", "SQL_PASSWORD"],
     "en una instalación solo de recepción (sin .env de la raíz), el SIC va completo en turnos/.env")
ejemplo = (AQUI / ".env.ejemplo").read_text(encoding="utf-8")
debe(all(("\n%s=\n" % k) in ejemplo for k in ("SQL_SERVER", "SQL_USER", "SQL_PASSWORD", "TURNOS_API_CLAVE", "TURNOS_SECRETO", "TURNOS_BASE_URL", "TURNOS_BOT_TOKEN", "TURNOS_BOT_USERNAME")),
     "turnos/.env.ejemplo nombra todo lo obligatorio del servicio, también lo del SIC, y sin valores")

# ── 2. Los parametros obligatorios ──────────────────────────────────────────
print("\n-- 2. Los archivos de parámetros obligatorios --")
par = tmp / "parametros"
par.mkdir()
f = Parametros(par).faltan_archivos()
debe(nombres(f) == ["turnos/parametros/almacenes.json", "turnos/parametros/duraciones.json", "turnos/parametros/llegadas.json"],
     "en una carpeta vacía faltan los tres: almacenes, duraciones y llegadas")
(par / "duraciones.json").write_text("{}", encoding="utf-8")
(par / "llegadas.json").write_text("{}", encoding="utf-8")
(par / "almacenes.json").write_text("{ esto no es json", encoding="utf-8")
f = Parametros(par).faltan_archivos()
debe(nombres(f) == ["turnos/parametros/almacenes.json"] and f[0][1].startswith("almacenes.json:"), "uno que existe y no se entiende también falta, con su error")
debe(Parametros(None).faltan_archivos() == [], "los de esta PC están los tres")

# ── 3. Lo que se dice y el codigo ───────────────────────────────────────────
print("\n-- 3. Lo que se dice y el código --")


def muere(fn):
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


e = muere(lambda: CFG.exigir(cfg(TURNOS_SECRETO=""), "servicio", sic=sin_sic[:1], archivos=[("turnos/parametros/almacenes.json", "no existe almacenes.json")]))
debe(e is not None and e.code == 78 == CFG.CODIGO_SIN_CONFIGURACION, "exigir termina el programa con el código 78")
debe(e is not None and e.texto.splitlines()[0] == "FALTA CONFIGURACIÓN: el servicio de recepción no arranca. Falta:" and len(e.texto.splitlines()) == 4,
     "dice qué programa no arranca y un renglón por cosa: la variable, el SIC y el archivo")
debe(e is not None and "TURNOS_SECRETO: firma la cookie del turno del chofer" in e.texto and "SQL_SERVER" in e.texto and "almacenes.json" in e.texto, "con el nombre y para qué sirve")
debe(e is not None and SECRETO not in e.texto, "nunca lleva el valor de nada")
debe(muere(lambda: CFG.exigir(cfg(), "servicio")) is None, "con todo puesto, exigir no hace nada")
e = muere(lambda: CFG.exigir(vacio, "puente"))
debe(e is not None and "el puente no arranca" in e.texto and nombres(e.faltan) == ["TURNOS_PUENTE_DIR"], "el puente sin su carpeta tampoco arranca")

# ── 4. Los programas de verdad ──────────────────────────────────────────────
print("\n-- 4. correr.py y puente.py de verdad --")
real = Config()
debe(CFG.faltantes(real, "servicio", SIC.faltan_env()) == [] and CFG.faltantes(real, "puente") == [], "la configuración de esta PC está completa para el servicio y para el puente")
PY = sys.executable
NO_EXISTE = "Recepcion_banco_configuracion_no_existe"      # si la revisión fallara, el programa no llegaría a la base de verdad
r = subprocess.run([PY, str(AQUI / "correr.py")], cwd=str(RAIZ), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                   env=dict(os.environ, TURNOS_API_CLAVE=" ", TURNOS_SQL_BASE=NO_EXISTE, PYTHONIOENCODING="utf-8"))
debe(r.returncode == 78, "correr.py sin la clave de la API termina con el código 78 (salió %d)" % r.returncode)
debe("FALTA CONFIGURACIÓN: el servicio de recepción no arranca" in r.stderr and "TURNOS_API_CLAVE" in r.stderr and "Traceback" not in r.stderr,
     "y lo dice por la salida de errores, sin un Traceback")
debe("Servicio de turnos en" not in r.stdout, "no llegó a abrir el puerto")
r = subprocess.run([PY, str(AQUI / "correr.py")], cwd=str(RAIZ), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                   env=dict(os.environ, TURNOS_BOT_TOKEN=" ", TURNOS_SQL_BASE=NO_EXISTE, PYTHONIOENCODING="utf-8"))
debe(r.returncode == 78 and "TURNOS_BOT_TOKEN" in r.stderr and "TURNOS_TELEGRAM_MODO=apagado" in r.stderr,
     "correr.py sin el token del bot tampoco arranca (antes era un «AVISO»), y dice cómo trabajar sin Telegram a propósito")
r = subprocess.run([PY, str(AQUI / "correr.py")], cwd=str(RAIZ), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                   env=dict(os.environ, SQL_SERVER=" ", TURNOS_SQL_BASE=NO_EXISTE, PYTHONIOENCODING="utf-8"))
debe(r.returncode == 78 and "SQL_SERVER" in r.stderr, "correr.py sin el servidor del SIC no arranca: antes seguía «sin SIC» sin decirlo")
r = subprocess.run([PY, str(AQUI / "puente.py"), "--una-vez"], cwd=str(RAIZ), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                   env=dict(os.environ, TURNOS_PUENTE_DIR=" ", TURNOS_SQL_BASE=NO_EXISTE, PYTHONIOENCODING="utf-8"))
debe(r.returncode == 78 and "el puente no arranca" in r.stderr and "TURNOS_PUENTE_DIR" in r.stderr, "puente.py sin su carpeta termina con 78 y lo dice")

LOGS = tmp / "logs"
cod = V.correr("prueba_config", "banco_config_%d" % os.getpid(), comando=[PY, "-c", "import sys; print('FALTA CONFIGURACIÓN: ...'); sys.exit(78)"], logs=LOGS, pausa=None)
ls = [l.split("\t") for l in (LOGS / "vigia.log").read_text(encoding="utf-8").splitlines()]
debe(cod == 78 and ls[-1][2].startswith("falta configuracion (ver prueba_config_") and ls[-1][4] == "78",
     "el vigía anota «falta configuracion» con el registro donde está el detalle: " + ls[-1][2])

# ── 5. El codigo ────────────────────────────────────────────────────────────
print("\n-- 5. El código no se traga un import --")
TRAGA = re.compile(r"except\s+(?:\(?[\w., ]*\b(?:ImportError|ModuleNotFoundError)\b[\w., ]*\)?)\s*(?:as\s+\w+\s*)?:\s*(?:#[^\n]*)?\n\s*(?:pass|continue)\b")
malos = [p.name for p in sorted(AQUI.glob("*.py")) if not p.name.startswith("banco_") and TRAGA.search(p.read_text(encoding="utf-8", errors="replace"))]
debe(not malos, "ningún «except ImportError: pass» en el servicio: %s" % (", ".join(malos) or "ninguno"))
correr = (AQUI / "correr.py").read_text(encoding="utf-8")
debe("exigir(cfg, \"servicio\"" in correr and correr.index("exigir(cfg, \"servicio\"") < correr.index("una_sola(") < correr.index("Almacen(cfg.base)"),
     "correr.py revisa la configuración antes del candado y antes de abrir la base")
debe("AVISO: no hay TURNOS_" not in correr, "y ya no arranca con un «AVISO: no hay TURNOS_…»")

if fallas:
    print("BANCO DE LA CONFIGURACIÓN: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE LA CONFIGURACIÓN: todo en orden")
