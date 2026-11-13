# -*- coding: utf-8 -*-
"""
proyeccion.py - Hacia donde va: las proyecciones de los reportes gerenciales.

Funciones puras, sin base. Una proyeccion supone que lo que viene se parece a
lo que paso; no es una meta ni una promesa, y cada reporte lo dice.

Por que no una recta para la perdida: la perdida de una semana es muy
dispareja. De las 40 semanas hasta la 40 de 2026, la mitad dejo menos de
RD$ 7k y cinco dejaron mas de RD$ 180k (un solo faltante de panales del 202
fueron RD$ 641k). Una recta por esos puntos sube o baja segun donde caiga la
semana grande. Lo que si se sostiene es lo empirico: que deja una semana
tipica, cada cuanto llega una semana grande, y cuanto sumaron de verdad
cuatro semanas seguidas.

    rango(valores)               mediana y cuartiles 25 y 75
    ventanas(valores, n)         lo que sumaron n periodos seguidos, en cada tramo de la serie
    frecuencia(valores, umbral)  cuantos periodos llegaron al umbral, de cuantos
    tendencia(valores)           pendiente por periodo (minimos cuadrados) y si se distingue del ruido
    siguiente(valores)           el proximo periodo: la tendencia si es clara, si no la mediana; con su rango
    llegar_a(valores, meta)      cuantos periodos faltan para una meta al ritmo de la tendencia
    resto_del_periodo(...)       lo que va de un mes mas lo que falta, con lo que sumaron tramos igual de largos
"""
import math


def _vals(valores):
    return [float(v) for v in valores if v is not None]


def cuantil(xs, q):
    """El cuantil q (0 a 1) por interpolacion lineal entre los ordenados. xs no vacia."""
    s = sorted(float(x) for x in xs)
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * q
    i = int(math.floor(pos))
    j = min(i + 1, len(s) - 1)
    return s[i] + (s[j] - s[i]) * (pos - i)


def rango(valores):
    """(mediana, cuartil 25, cuartil 75) de los valores con dato; None si no hay ninguno."""
    xs = _vals(valores)
    if not xs:
        return None
    return cuantil(xs, .5), cuantil(xs, .25), cuantil(xs, .75)


def ventanas(valores, n):
    """Las sumas de cada tramo de n periodos seguidos, todos con dato."""
    out = []
    for i in range(0, len(valores) - n + 1):
        tramo = valores[i:i + n]
        if all(v is not None for v in tramo):
            out.append(sum(float(v) for v in tramo))
    return out


def frecuencia(valores, umbral):
    """(cuantos periodos llegaron al umbral, de cuantos con dato)."""
    xs = _vals(valores)
    return sum(1 for x in xs if x >= umbral), len(xs)


def tendencia(valores):
    """
    La recta de minimos cuadrados por los puntos con dato (x = su lugar en la
    serie): {pendiente, ordenada, ruido, n, clara, ultimo_x}. «ruido» es la
    desviacion tipica de los puntos a la recta. Es «clara» con cuatro puntos o
    mas y si lo que la recta sube o baja de punta a punta supera al ruido; si
    no, la serie se mueve sin direccion. None con menos de dos puntos.
    """
    pts = [(i, float(v)) for i, v in enumerate(valores) if v is not None]
    n = len(pts)
    if n < 2:
        return None
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    if sxx == 0:
        return None
    m = sum((x - mx) * (y - my) for x, y in pts) / sxx
    b = my - m * mx
    ruido = math.sqrt(sum((y - (m * x + b)) ** 2 for x, y in pts) / (n - 2)) if n > 2 else 0.0
    recorrido = abs(m) * (pts[-1][0] - pts[0][0])
    return {"pendiente": m, "ordenada": b, "ruido": ruido, "n": n, "clara": n >= 4 and recorrido > ruido, "ultimo_x": pts[-1][0]}


def _acotar(x, piso, techo):
    if piso is not None:
        x = max(piso, x)
    if techo is not None:
        x = min(techo, x)
    return x


def siguiente(valores, pasos=1, piso=None, techo=None):
    """
    (central, bajo, alto, clara) del periodo que viene `pasos` adelante del
    ultimo de la serie. Con tendencia clara: la recta, mas y menos el ruido. Sin
    ella: la mediana y los cuartiles. Acotado entre piso y techo. None sin datos.
    """
    t = tendencia(valores)
    if t and t["clara"]:
        x = len(valores) - 1 + pasos
        c = t["pendiente"] * x + t["ordenada"]
        return _acotar(c, piso, techo), _acotar(c - t["ruido"], piso, techo), _acotar(c + t["ruido"], piso, techo), True
    r = rango(valores)
    if r is None:
        return None
    return _acotar(r[0], piso, techo), _acotar(r[1], piso, techo), _acotar(r[2], piso, techo), False


def llegar_a(valores, meta, subir=True):
    """
    Cuantos periodos faltan para que la tendencia llegue a `meta` (subiendo, o
    bajando con subir=False): 0 si el ultimo dato ya llego; None si no hay
    tendencia clara o si va para el otro lado.
    """
    xs = _vals(valores)
    t = tendencia(valores)
    if not xs:
        return None
    if (subir and xs[-1] >= meta) or (not subir and xs[-1] <= meta):
        return 0
    if t is None or not t["clara"] or t["pendiente"] == 0 or (t["pendiente"] > 0) != subir:
        return None
    hoy = t["pendiente"] * t["ultimo_x"] + t["ordenada"]
    return max(1, math.ceil((meta - hoy) / t["pendiente"]))


def resto_del_periodo(lo_que_va, dias_que_faltan, semanales):
    """
    (central, bajo, alto) de un periodo que no ha terminado: lo que va, mas lo
    que sumaron de verdad los tramos de semanas seguidas tan largos como lo que
    falta (mediana y cuartiles de `ventanas`; cinco dias habiles por semana).

    No se multiplica la semana tipica por las semanas que faltan: la semana
    tipica deja fuera las semanas grandes, y en cuatro semanas suele caer una.
    El 06/10/2026 eso dio «octubre cerraria en RD$ 41k» al lado de «las proximas
    cuatro semanas, RD$ 181k».
    """
    dias = max(0.0, float(dias_que_faltan))
    if dias == 0:
        return lo_que_va, lo_que_va, lo_que_va
    semanas = dias / 5.0
    n = max(1, int(round(semanas)))
    sumas = ventanas(semanales, n)
    if not sumas:
        r = rango(semanales)
        if r is None:
            return lo_que_va, lo_que_va, lo_que_va
        return lo_que_va + r[0] * semanas, lo_que_va + r[1] * semanas, lo_que_va + r[2] * semanas
    f = semanas / n
    return lo_que_va + cuantil(sumas, .5) * f, lo_que_va + cuantil(sumas, .25) * f, lo_que_va + cuantil(sumas, .75) * f
