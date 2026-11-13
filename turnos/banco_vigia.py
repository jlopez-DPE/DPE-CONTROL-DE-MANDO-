# -*- coding: utf-8 -*-
"""
banco_vigia.py - El vigía (vigia.py, 10/11/2026): con el candado ocupado no arranca nada; libre, corre el programa, guarda su
salida en un log y sale con su código; con la pausa no hace nada; los logs de más de 30 días se borran; todo queda en vigia.log.

    turnos\\.venv\\Scripts\\python turnos\\banco_vigia.py

No toca el servicio ni la base: un programa de mentira (python -c) y un candado con una base de mentira.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import instancia as I      # noqa: E402
import vigia as V          # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


tmp = Path(tempfile.mkdtemp(prefix="bvigia_"))
LOGS, PAUSA = tmp / "logs", tmp / "vigia.pausa"
BASE = "banco_vigia_%d" % os.getpid()        # la llave del candado: no choca con el servicio de verdad
PROG = "prueba_vigia"


def lineas():
    try:
        return [l.split("\t") for l in (LOGS / "vigia.log").read_text(encoding="utf-8").splitlines()]
    except OSError:
        return []


def falso(codigo=0, segundos=0.0, texto="hola desde el programa"):
    return [sys.executable, "-c", "import sys, time; print(%r); time.sleep(%s); sys.exit(%d)" % (texto, segundos, codigo)]


print("1. Con el candado libre: arranca, guarda la salida y devuelve el código")
debe(not V.ocupado(PROG, BASE), "el candado está libre")
cod = V.correr(PROG, BASE, comando=falso(3), logs=LOGS, pausa=PAUSA)
logs = sorted(LOGS.glob(PROG + "_*.log"))
debe(cod == 3, "el programa salió con 3 y el vigía también (la repetición de la tarea lo vuelve a levantar)")
debe(len(logs) == 1 and "hola desde el programa" in logs[0].read_text(encoding="utf-8"), "su salida quedó en %s" % (logs[0].name if logs else "?"))
ls = lineas()
debe([l[2] for l in ls] == ["arranca", "termina"] and ls[0][4] == logs[0].name and ls[1][4] == "3" and ls[0][3] == ls[1][3],
     "vigia.log: arranca (con su PID y su log) y termina (con su código)")
debe(not V.ocupado(PROG, BASE), "el vigía no se queda con el candado: solo mira")

print("\n2. Con el candado ocupado: no arranca nada")
c = I.tomar(PROG, BASE)
debe(c is not None and V.ocupado(PROG, BASE), "otro proceso (aquí, este banco) tiene el candado")
antes = len(list(LOGS.glob(PROG + "_*.log")))
cod = V.correr(PROG, BASE, comando=falso(5), logs=LOGS, pausa=PAUSA)
ls = lineas()
debe(cod == 0 and len(list(LOGS.glob(PROG + "_*.log"))) == antes and ls[-1][2] == "ya corre" and ls[-1][3] == str(os.getpid()),
     "sale con 0, no abre log y anota «ya corre» con el PID del que lo tiene")
c.soltar()

print("\n3. Mientras el programa corre, otro vigía no lo duplica")
# un programa de mentira que toma el candado como correr.py y se queda un rato
script = tmp / "tomar.py"
script.write_text("import sys, time\nsys.path.insert(0, %r)\nimport instancia\ninstancia.una_sola(%r, %r)\nprint('tengo el candado', flush=True)\ntime.sleep(6)\n"
                  % (str(AQUI), PROG, BASE), encoding="utf-8")
hijo = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, text=True)
hijo.stdout.readline()
cod = V.correr(PROG, BASE, comando=falso(7), logs=LOGS, pausa=PAUSA)
debe(cod == 0 and lineas()[-1][2] == "ya corre", "con el programa arriba, la vuelta siguiente dice «ya corre» y no arranca otro")
hijo.wait(timeout=20)
debe(not V.ocupado(PROG, BASE), "cuando el programa termina, el sistema suelta el candado")

print("\n4. La pausa (servicio.ps1 parar)")
PAUSA.write_text("parado a mano", encoding="utf-8")
cod = V.correr(PROG, BASE, comando=falso(9), logs=LOGS, pausa=PAUSA)
debe(cod == 0 and lineas()[-1][2] == "en pausa", "con turnos/datos/vigia.pausa no arranca nada y lo anota")
PAUSA.unlink()

print("\n5. Los logs viejos")
viejo = LOGS / (PROG + "_20200101_000000.log")
viejo.write_text("viejo", encoding="utf-8")
os.utime(viejo, (time.time() - 31 * 86400, time.time() - 31 * 86400))
otro = LOGS / ("otro_20200101_000000.log")
otro.write_text("de otro programa", encoding="utf-8")
os.utime(otro, (time.time() - 31 * 86400, time.time() - 31 * 86400))
cod = V.correr(PROG, BASE, comando=falso(0), logs=LOGS, pausa=PAUSA)
debe(cod == 0 and not viejo.exists() and otro.exists(), "al arrancar borra sus logs de más de 30 días (no los de otro programa)")

print("\n6. El programa de verdad")
debe(set(V.PROGRAMAS) == {"servicio", "puente"} and all((AQUI / f).exists() for f in V.PROGRAMAS.values()),
     "servicio → correr.py y puente → puente.py, junto al vigía")
r = subprocess.run([sys.executable, str(AQUI / "vigia.py"), "otro"], capture_output=True, text=True)
debe(r.returncode != 0 and "invalid choice" in r.stderr, "un programa que no es servicio ni puente no se acepta")

print()
if fallas:
    print("BANCO DEL VIGÍA: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DEL VIGÍA: todo en orden")
