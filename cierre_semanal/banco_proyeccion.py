# -*- coding: utf-8 -*-
"""
banco_proyeccion.py - Pruebas de las proyecciones (proyeccion.py) y de las
graficas (graficas.py) de los reportes gerenciales. Funciones puras: no toca
la base.

  1. Cuantiles, rango y tramos de semanas seguidas, con cuentas hechas a mano.
  2. La tendencia: una recta limpia es clara; el vaiven sin direccion no.
  3. El proximo periodo: con tendencia clara, la recta; sin ella, la mediana;
     un porcentaje no pasa de 100.
  4. El resto de un mes cuenta las semanas grandes: el 06/10/2026 la semana
     tipica dio «octubre cerraria en RD$ 41k» al lado de «las proximas cuatro
     semanas, RD$ 181k». Con los tramos, las dos cifras cuadran.
  5. Las graficas: SVG bien formado, una barra que se sale de la escala se corta
     con su valor encima, una apenas por encima no.

    python banco_proyeccion.py
"""
import sys
import xml.dom.minidom
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import graficas as G      # noqa: E402
import proyeccion as PR   # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


def cerca(a, b, tol=1e-6):
    return a is not None and b is not None and abs(a - b) <= tol


# Las 26 semanas que tenia la semana 40 de 2026 (del 06/04 al 28/09), en pesos.
SEMANAS = [40797, 14701, 189794, 75295, 2380, 367258, 0, 28520, 2037, 985, 926, 1480, 1949, 8751, 83092, 3247, 85975, 651, 0, 755,
           395624, 641229, 4595, 3124, 0, 28220]

print("\n-- Cuantiles, rango y tramos --")
debe(cerca(PR.cuantil([1, 2, 3, 4], .5), 2.5) and cerca(PR.cuantil([5], .9), 5.0) and cerca(PR.cuantil([0, 10], .25), 2.5),
     "el cuantil interpola entre los ordenados")
m, b, a = PR.rango(SEMANAS)
debe(cerca(m, (3247 + 4595) / 2) and cerca(b, 985 + .25 * (1480 - 985)) and cerca(a, 40797 + .75 * (75295 - 40797)),
     "la semana típica de la 40: mediana RD$ 3,921, la mitad del medio entre RD$ 1,109 y RD$ 66,670")
debe(PR.rango([None, None]) is None and PR.rango([]) is None, "sin datos, no hay rango")
debe(PR.ventanas([1, 2, 3, 4], 2) == [3.0, 5.0, 7.0] and PR.ventanas([1, None, 3, 4], 2) == [7.0], "los tramos saltan los que tienen un hueco")
debe(PR.frecuencia(SEMANAS, 100000) == (4, 26), "4 de las 26 semanas pasaron de RD$ 100k")

print("\n-- La tendencia --")
t = PR.tendencia([50, 52, 54, 56, 58, 60])
debe(t and cerca(t["pendiente"], 2.0) and cerca(t["ordenada"], 50.0) and t["clara"] and cerca(t["ruido"], 0.0), "una recta limpia: 2 puntos por semana, clara")
t = PR.tendencia([60, 72, 58, 70, 61, 69, 59, 71])
debe(t and not t["clara"], "el vaivén sin dirección no es tendencia (pendiente %.2f, ruido %.2f)" % (t["pendiente"], t["ruido"]))
debe(PR.tendencia([None, 5, None]) is None and PR.tendencia([3, 3]) is not None, "con menos de dos puntos no hay recta")
debe(not PR.tendencia([50, 60, 70])["clara"], "con tres puntos no se declara tendencia")

print("\n-- El próximo periodo --")
c, b, a, clara = PR.siguiente([50, 52, 54, 56, 58, 60])
debe(clara and cerca(c, 62.0) and cerca(b, 62.0) and cerca(a, 62.0), "con tendencia clara, la recta un paso adelante")
c, b, a, clara = PR.siguiente([90, 93, 96, 99, 102 - 2, 100], techo=100)
debe(a <= 100 and c <= 100, "un porcentaje no pasa de 100")
c, b, a, clara = PR.siguiente([60, 72, 58, 70, 61, 69, 59, 71])
debe(not clara and cerca(c, 65.0), "sin tendencia, la mediana (65 %)")
debe(PR.siguiente([None, None]) is None, "sin datos, nada")
debe(PR.llegar_a([50, 52, 54, 56, 58, 60], 70) == 5 and PR.llegar_a([60, 72, 58, 70, 61, 69, 59, 71], 90) is None
     and PR.llegar_a([80, 85, 90, 95], 90) == 0, "llegar a una meta: 5 semanas a 2 puntos; sin tendencia no se dice; si ya llegó, 0")

print("\n-- El resto de un mes --")
cuatro = PR.ventanas(SEMANAS, 4)
mediana4 = PR.cuantil(cuatro, .5)
c, b, a = PR.resto_del_periodo(25002, 20, SEMANAS)
debe(cerca(c, 25002 + mediana4) and b <= c <= a, "20 días hábiles = un tramo de 4 semanas: lo que va + la mediana de los tramos (%s)" % round(c))
debe(c > 25002 + 4 * PR.rango(SEMANAS)[0] * 2, "cuenta las semanas grandes: más que cuatro semanas típicas (%s contra %s)"
     % (round(c), round(25002 + 4 * PR.rango(SEMANAS)[0])))
debe(PR.resto_del_periodo(1000, 0, SEMANAS) == (1000, 1000, 1000), "un mes cerrado no proyecta nada")
c1 = PR.resto_del_periodo(0, 7, SEMANAS)[0]
debe(cerca(c1, PR.cuantil(PR.ventanas(SEMANAS, 1), .5) * 1.4), "7 días = un tramo de una semana, estirado a 1.4 semanas")

print("\n-- Las gráficas --")
svg = G.barras(SEMANAS[-16:], ["%02d" % i for i in range(16)], lambda x: "%dk" % round(x / 1000), futuros=4,
               proyeccion=(3921, 1109, 66670), banda=(1109, 66670))
try:
    xml.dom.minidom.parseString(svg)
    bien = True
except Exception as e:      # noqa: BLE001
    bien, error = False, e
debe(bien, "las barras son un SVG bien formado")
debe(svg.count("641k") == 1 and svg.count("396k") == 1, "las semanas de RD$ 396k y 641k se cortan con su valor encima")
debe(svg.count('stroke-dasharray="3 2" rx="1"') == 4, "las 4 semanas que vienen van punteadas")
tope = G.escala([100, 200, 300, 650], ())
debe(tope >= 650, "una barra apenas por encima del tope estira la escala en vez de cortarse (tope %s)" % round(tope))
svg = G.linea([60, None, 72, 58, 70], list("abcde"), lambda x: "%d %%" % round(x), futuros=2, proyeccion=(65, 60, 70),
              tendencia=PR.tendencia([60, None, 72, 58, 70]))
try:
    xml.dom.minidom.parseString(svg)
    bien = True
except Exception:          # noqa: BLE001
    bien = False
debe(bien and svg.count("<circle") == 4, "la línea es un SVG bien formado y salta el hueco (4 puntos)")
debe('width="90.0mm"' in svg, "la gráfica lleva su tamaño en milímetros")

print("\n=== %s ===" % ("TODO BIEN" if not fallas else "%d FALLAS" % fallas))
sys.exit(1 if fallas else 0)
