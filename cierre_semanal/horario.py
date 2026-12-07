# -*- coding: utf-8 -*-
"""
horario.py - A qué hora es la próxima vuelta del cierre (dirección, 04/12/2026: «el cierre publica en el archivo a qué hora
es su próxima vuelta, y el WMS avisa solo si ya pasó esa hora (con un margen)». El horario no se escribe dos veces: lo
dice el Programador de tareas de esta PC.)

Las dos tareas: «Cierre semanal - pulso» (de lunes a viernes, desde las 7:30 cada 30 minutos por 10 h 45 min) y «Cierre
semanal - reporte del dia» (de lunes a viernes, 6:10 p. m.). La próxima vuelta es la más temprana de:
  - esta vuelta + 30 minutos, si cae dentro de la ventana de los pulsos de hoy;
  - la próxima corrida que dice el Programador para el reporte, y para el pulso solo si hoy ya no quedan pulsos.
El Programador da la hora del pulso en su cuadrícula (:00 y :30). Cuando la PC se apaga o viaja, los pulsos se corren de
minuto y esa hora llega ANTES que la vuelta de verdad: el 04/12 a las 10:22 decía 10:30 y el pulso corrió a las 10:50.
Por eso, mientras quedan pulsos hoy, manda «esta vuelta + 30».
Si no se puede preguntar, devuelve None y el WMS se queda con la regla de antes (más de 60 minutos).

Solo lee el Programador de tareas. No cambia nada.
"""
import datetime as dt
import re
import subprocess

TAREAS = ("Cierre semanal - pulso", "Cierre semanal - reporte del dia")
PULSO, REPORTE = TAREAS
CADA_MIN = 30

_PS = (
    "$r = @(); foreach ($n in @('%s','%s')) { try { $t = Get-ScheduledTask -TaskName $n -ErrorAction Stop; "
    "$i = $t | Get-ScheduledTaskInfo; $g = $t.Triggers | Select-Object -First 1; "
    "$p = if ($i.NextRunTime) { $i.NextRunTime.ToString('yyyy-MM-dd HH:mm:ss') } else { '' }; "
    "$r += ('{0}|{1}|{2}|{3}|{4}|{5}' -f $n, $p, $g.StartBoundary, $g.Repetition.Duration, $g.DaysOfWeek, $t.State) } "
    "catch { $r += ('{0}|||||' -f $n) } }; $r -join [char]10"
) % TAREAS


def _minutos(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?$", iso or "")
    return (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if m and (m.group(1) or m.group(2)) else None


def leer_texto(texto):
    """{tarea: {proxima, arranque (time), dura_min, dias (máscara: domingo 1 ... sábado 64), estado}} de la salida de _PS.
    Función pura."""
    out = {}
    for linea in (texto or "").splitlines():
        p = linea.strip().split("|")
        if len(p) != 6 or p[0] not in TAREAS:
            continue
        try:
            prox = dt.datetime.strptime(p[1], "%Y-%m-%d %H:%M:%S") if p[1] else None
        except ValueError:
            prox = None
        try:
            arranque = dt.datetime.fromisoformat(p[2][:19]).time() if p[2] else None
        except ValueError:
            arranque = None
        out[p[0]] = {"proxima": prox, "arranque": arranque, "dura_min": _minutos(p[3]),
                     "dias": int(p[4]) if p[4].isdigit() else None, "estado": p[5]}
    return out


def tareas(timeout=30):
    """Lo que dice el Programador de tareas, o {} si no se pudo preguntar."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS], capture_output=True, text=True,
                           timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return leer_texto(r.stdout)
    except Exception:       # noqa: BLE001 - sin Programador, sin próxima vuelta: el WMS usa la regla de antes
        return {}


def _en_dias(mascara, d):
    """¿El día `d` está en la máscara del disparador? (domingo 1, lunes 2, ..., sábado 64)."""
    if not mascara:
        return True
    return bool(mascara & (1 << ((d.weekday() + 1) % 7)))


def proxima_vuelta(inicio, ahora, t):
    """La próxima vuelta del cierre después de `ahora`, o None. `inicio`: cuándo arrancó esta vuelta. `t`: lo de tareas().
    Función pura."""
    cand, quedan_pulsos = [], False
    pulso = t.get(PULSO) or {}
    if pulso.get("arranque") and pulso.get("dura_min") is not None and inicio:
        siguiente = inicio + dt.timedelta(minutes=CADA_MIN)
        ini = dt.datetime.combine(siguiente.date(), pulso["arranque"])
        fin = ini + dt.timedelta(minutes=pulso["dura_min"])
        if siguiente.date() == inicio.date() and ini <= siguiente <= fin and _en_dias(pulso.get("dias"), siguiente):
            cand.append(siguiente)
            quedan_pulsos = True
    for nombre in TAREAS:
        if nombre == PULSO and quedan_pulsos:
            continue        # la cuadrícula del Programador llega antes que el pulso corrido de minuto
        x = (t.get(nombre) or {})
        if x.get("proxima") and str(x.get("estado", "")).lower() != "disabled":
            cand.append(x["proxima"])
    cand = [c for c in cand if c > ahora]
    return min(cand) if cand else None
