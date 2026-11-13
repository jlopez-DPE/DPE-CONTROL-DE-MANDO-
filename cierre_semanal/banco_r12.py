# -*- coding: utf-8 -*-
"""
banco_r12.py - El banco de la regla R12.

Lo que garantiza, sin tocar el ERP:

  1. Un ajuste que cuadra dentro de la ventana cierra el asunto.
  2. Uno que cuadra pero llega tarde es otro hallazgo, no el mismo.
  3. Que exista un ajuste posterior NO basta: tiene que cuadrar en cantidad.
  4. El signo importa: contar de menos se ajusta sacando.
  5. Un renglon sin diferencia no se mira, y el 101 y el 102 son un edificio.

Correr:  python cierre_semanal/banco_r12.py
"""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))

import regla_r12 as R   # noqa: E402

fallas = []


def debe(condicion, mensaje):
    print(("  ok  " if condicion else "  FALLO: ") + mensaje)
    if not condicion:
        fallas.append(mensaje)


CIERRE = dt.date(2026, 9, 2)          # miercoles
def aj(dias, cant):                   # noqa: E302
    return {"fecha": CIERRE + dt.timedelta(days=dias), "cant": cant, "clase": 17, "doc": "X"}


print("1. El ajuste que cuadra a tiempo")
e, a = R.veredicto(-162.17, CIERRE, [aj(1, -162.17)])
debe(e == "AL DIA", "mismo dia habil siguiente y misma cantidad: al dia")
e, a = R.veredicto(-162.17, CIERRE, [aj(3, -162.0)])
debe(e == "AL DIA", "tres dias despues y con el redondeo del ERP (-162.0): al dia")
e, a = R.veredicto(204, CIERRE, [aj(0, 204)])
debe(e == "AL DIA", "el mismo dia del cierre tambien cuenta")

print("\n2. El que llega tarde")
e, a = R.veredicto(-162.17, CIERRE, [aj(14, -162.17)])
debe(e == "REFLEJADO TARDE" and a["fecha"] == CIERRE + dt.timedelta(days=14),
     "a los 14 dias: reflejado tarde, y dice cual")
e, a = R.veredicto(-100, CIERRE, [aj(20, -100), aj(40, -100)])
debe(e == "REFLEJADO TARDE" and a["fecha"] == CIERRE + dt.timedelta(days=20),
     "con dos que cuadran, se queda con el primero")

print("\n3. Que exista un ajuste no basta")
e, a = R.veredicto(-97, CIERRE, [aj(37, -6), aj(54, 2)])
debe(e == "SIN REFLEJO (hay otros ajustes)" and a is None,
     "ajustes posteriores de otra magnitud (-6 y +2 contra -97): no lo reflejan")
e, a = R.veredicto(204, CIERRE, [])
debe(e == "SIN REFLEJO", "sin ningun ajuste posterior: sin reflejo")
e, a = R.veredicto(204, CIERRE, [aj(-5, 204)])
debe(e == "SIN REFLEJO", "un ajuste ANTERIOR no refleja un conteo que aun no se habia cerrado")

print("\n4. El signo")
e, a = R.veredicto(-50, CIERRE, [aj(1, 50)])
debe(e == "SIN REFLEJO (hay otros ajustes)", "conto de menos y el ERP metio: no es el reflejo")
e, a = R.veredicto(-50, CIERRE, [aj(1, -50)])
debe(e == "AL DIA", "conto de menos y el ERP saco: ese si")

print("\n5. Lo que no se mira")
debe(R.veredicto(None, CIERRE, [])[0] is None, "un renglon sin diferencia calculada no se mira")
debe(R.veredicto(0.0004, CIERRE, [])[0] is None, "una diferencia por debajo de la tolerancia tampoco")
debe(R.veredicto(-0.5, CIERRE, [aj(1, -0.5)])[0] == "AL DIA", "media unidad si se mira")

print("\n6. El 101 y el 102 son un edificio")
debe(R.edificio(101) == R.edificio(102) == "SEDE", "el 101 y el 102 comparten edificio")
debe(R.edificio(202) != R.edificio(203) and R.edificio(202) == "202", "el 202 y el 203 van solos")

print("\n7. El margen se adapta al tamano")
e, a = R.veredicto(-1000, CIERRE, [aj(1, -1015)])
debe(e == "AL DIA", "en 1,000 unidades, 15 de diferencia entran en el 2%")
e, a = R.veredicto(-10, CIERRE, [aj(1, -25)])
debe(e != "AL DIA", "en 10 unidades, 15 de diferencia no")

print("\n" + ("BANCO R12: %d FALLOS" % len(fallas) if fallas else "banco r12: todo pasa"))
sys.exit(1 if fallas else 0)
