# -*- coding: utf-8 -*-
"""
instancia.py - Un solo servicio, un solo puente y un solo escenario por base (03/11/2026).

El 03/11 corrían dos correr.py a la vez. En Windows Waitress abre el mismo puerto dos veces sin dar error, los dos
despachaban los avisos pendientes y en Telegram todo llegaba repetido; la única señal era el 409 de getUpdates en el
log. Ahora cada programa largo toma al arrancar un mutex con nombre de Windows (Global\\Recepcion.<programa>.<base>);
si ya lo tiene otro proceso, sale con el PID y la hora del que corre. El sistema suelta el mutex cuando el proceso
termina, también si se cierra la pestaña o se mata el proceso: no queda candado colgado.

    from instancia import una_sola
    una_sola("servicio", cfg.base)      # SystemExit si ya corre otro servicio sobre esa base

Quién lo tiene queda en turnos/datos/instancias/<clave>.json (solo para el mensaje; el candado es el mutex).
"""
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CARPETA = AQUI / "datos" / "instancias"
NOMBRES = {"servicio": "servicio de turnos", "puente": "puente", "escenario": "escenario de capturas"}
EFECTO = {"servicio": "Dos a la vez mandan cada aviso dos veces por Telegram.",
          "puente": "Dos a la vez se pisan las copias al WMS.",
          "escenario": "Dos a la vez se pisan los datos de prueba."}
YA_EXISTE, ACCESO_DENEGADO = 183, 5     # ERROR_ALREADY_EXISTS; ERROR_ACCESS_DENIED: lo tiene un proceso de otro usuario o elevado
_vivos = []                             # los candados de este proceso: viven hasta que termina


def clave(programa, base):
    """programa.base.prefijo en minúsculas y sin caracteres raros: el nombre del mutex y del archivo de quién lo tiene."""
    crudo = "%s.%s.%s" % (programa, getattr(base, "base", base), getattr(base, "prefijo", "") or "")
    return re.sub(r"[^a-z0-9._-]+", "_", crudo.lower()).strip(".")


def _kernel32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = wintypes.HANDLE
    k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return ctypes, k


def _mutex(nombre):
    """El handle del mutex recién creado, o None si ya existía (otro proceso, o este mismo, lo tiene)."""
    ctypes, k = _kernel32()
    h = k.CreateMutexW(None, False, nombre)
    err = ctypes.get_last_error()
    if not h:
        if err == ACCESO_DENEGADO:
            return None
        raise ctypes.WinError(err)
    if err == YA_EXISTE:
        k.CloseHandle(h)
        return None
    return h


def _archivo(c):
    """Fuera de Windows: un flock sobre turnos/datos/instancias/<clave>.lock (el sistema lo suelta al terminar)."""
    import fcntl
    CARPETA.mkdir(parents=True, exist_ok=True)
    f = open(CARPETA / (c + ".lock"), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


class Candado:
    def __init__(self, clave_, handle):
        self.clave = clave_
        self.handle = handle

    def soltar(self):
        """Para las pruebas: el programa nunca lo suelta, lo suelta el sistema al terminar."""
        if self.handle is None:
            return
        if os.name == "nt":
            _kernel32()[1].CloseHandle(self.handle)
        else:
            self.handle.close()
        self.handle = None
        if self in _vivos:
            _vivos.remove(self)


def tomar(programa, base):
    """El candado de este programa sobre esa base, o None si ya lo tiene otro proceso (o este mismo, tomado antes)."""
    c = clave(programa, base)
    h = _mutex("Global\\Recepcion." + c) if os.name == "nt" else _archivo(c)
    if h is None:
        return None
    try:
        CARPETA.mkdir(parents=True, exist_ok=True)
        (CARPETA / (c + ".json")).write_text(json.dumps({"programa": programa, "pid": os.getpid(), "desde": datetime.now().isoformat(timespec="seconds"),
                                                         "comando": " ".join(sys.argv)}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return Candado(c, h)


def quien(programa, base):
    """Lo que dejó escrito el que tiene el candado: pid, desde, comando. None si no hay nada legible."""
    try:
        return json.loads((CARPETA / (clave(programa, base) + ".json")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def mensaje(programa, base, q=None):
    nombre_base = getattr(base, "base", base)
    if getattr(base, "prefijo", ""):
        nombre_base = "%s (%s)" % (nombre_base, base.prefijo)
    detalle = ""
    if q and q.get("pid"):
        desde = str(q.get("desde") or "")
        detalle = " (PID %s%s)" % (q["pid"], (", desde las %s del %s/%s" % (desde[11:16], desde[8:10], desde[5:7])) if len(desde) >= 16 else "")
    return ("Ya corre otro %s sobre la base %s%s. %s Use el que ya corre, o ciérrelo con Ctrl-C en su pestaña y arranque este otra vez."
            % (NOMBRES.get(programa, programa), nombre_base, detalle, EFECTO.get(programa, "")))


def una_sola(programa, base):
    """Toma el candado y lo guarda hasta que el proceso termine; si ya lo tiene otro, sale (SystemExit) diciendo cuál."""
    c = tomar(programa, base)
    if c is None:
        raise SystemExit(mensaje(programa, base, quien(programa, base)))
    _vivos.append(c)
    return c
