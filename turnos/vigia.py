# -*- coding: utf-8 -*-
"""
vigia.py - Levanta el servicio o el puente si no corren (propuesta del 10/11/2026, con visto bueno).

Lo corre el Programador de tareas, sin sesión (programar_servicio.ps1): al iniciar el sistema y cada 5 minutos. Cada vez:
  1. Si turnos/datos/vigia.pausa existe (servicio.ps1 parar), no hace nada: alguien lo detuvo a propósito.
  2. Mira el candado de instancia.py (el mutex Global\\Recepcion.<programa>.<base>). Si ya lo tiene otro proceso (la tarea de
     antes, o una pestaña abierta a mano), sale con 0 y lo anota: «ya corre». El que llegó segundo nunca arranca.
  3. Si está libre, corre correr.py o puente.py como hijo, con la salida y los errores en
     turnos/datos/logs/<programa>_AAAAMMDD_HHMMSS.log, y espera. Si el hijo muere, sale con su código: la repetición de 5 minutos lo
     vuelve a levantar (a lo sumo 5 minutos caído).
Cada arranque, cada salida y cada «ya corre» quedan en turnos/datos/logs/vigia.log (hora, programa, PID, código). Los logs de los
programas se guardan 30 días.

    turnos\\.venv\\Scripts\\python turnos\\vigia.py servicio
    turnos\\.venv\\Scripts\\python turnos\\vigia.py puente

Sin librerías: solo la biblioteca estándar e instancia.py.
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))

import instancia as I      # noqa: E402

PROGRAMAS = {"servicio": "correr.py", "puente": "puente.py"}
LOGS = AQUI / "datos" / "logs"
PAUSA = AQUI / "datos" / "vigia.pausa"
DIAS_LOGS = 30


def ocupado(programa, base):
    """¿Otro proceso tiene el candado de este programa sobre esa base? No lo toma ni escribe quién lo tiene."""
    c = I.clave(programa, base)
    if os.name != "nt":
        h = I._archivo(c)
        if h is None:
            return True
        h.close()
        return False
    h = I._mutex("Global\\Recepcion." + c)
    if h is None:
        return True
    I._kernel32()[1].CloseHandle(h)
    return False


def anotar(logs, programa, que, pid="", codigo=""):
    logs.mkdir(parents=True, exist_ok=True)
    with open(logs / "vigia.log", "a", encoding="utf-8") as f:
        f.write("%s\t%s\t%s\t%s\t%s\n" % (datetime.now().isoformat(timespec="seconds"), programa, que, pid, codigo))


def podar(logs, programa, dias=DIAS_LOGS, ahora=None):
    """Borra los logs de ese programa con más de `dias` días. Devuelve cuántos."""
    limite = (ahora or time.time()) - dias * 86400
    n = 0
    for p in logs.glob("%s_*.log" % programa):
        try:
            if p.stat().st_mtime < limite:
                p.unlink()
                n += 1
        except OSError:
            pass
    return n


def base_de_config():
    """La base del servicio (la llave del candado), de turnos/.env: la misma que usa correr.py y puente.py."""
    from config import Config
    return Config().base


def correr(programa, base=None, comando=None, logs=LOGS, pausa=PAUSA, cwd=RAIZ):
    """Una vuelta del vigía. Devuelve el código de salida: 0 si ya corría o está en pausa; si no, el del programa."""
    if pausa is not None and Path(pausa).exists():
        anotar(logs, programa, "en pausa")
        return 0
    base = base if base is not None else base_de_config()
    if ocupado(programa, base):
        q = I.quien(programa, base) or {}
        anotar(logs, programa, "ya corre", q.get("pid", ""))
        return 0
    comando = comando or [sys.executable, "-u", str(AQUI / PROGRAMAS[programa])]
    logs.mkdir(parents=True, exist_ok=True)
    podar(logs, programa)
    ruta = logs / ("%s_%s.log" % (programa, datetime.now().strftime("%Y%m%d_%H%M%S")))
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    with open(ruta, "ab") as salida:
        hijo = subprocess.Popen(comando, cwd=str(cwd), stdout=salida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        anotar(logs, programa, "arranca", hijo.pid, ruta.name)
        codigo = hijo.wait()
    # 11/11/2026: el 78 es «falta configuracion» (config.exigir): el programa dijo que le falta en su registro, y repetirlo
    # cada 5 minutos no lo arregla. Queda dicho en vigia.log con el nombre del registro donde esta el detalle.
    anotar(logs, programa, "termina" if codigo != 78 else "falta configuracion (ver %s)" % ruta.name, hijo.pid, codigo)
    return codigo


def main(argv=None):
    p = argparse.ArgumentParser(description="Levanta el servicio o el puente si no corren")
    p.add_argument("programa", choices=sorted(PROGRAMAS))
    a = p.parse_args(argv)
    return correr(a.programa)


if __name__ == "__main__":
    sys.exit(main())
