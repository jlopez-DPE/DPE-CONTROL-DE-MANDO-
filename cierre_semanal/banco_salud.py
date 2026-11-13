# -*- coding: utf-8 -*-
"""
banco_salud.py - Pruebas de R00, la revision de las fuentes antes de juzgar.

  1. El juicio del ERP y del WMS, con horas fabricadas.
  2. Lo que el ciclo hace con ese juicio: el renglon «OJO» y si corre las reglas.
  3. Contra la base: la revision no escribe, y con un reloj adelantado bloquea.

    python banco_salud.py
"""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import ciclo as C         # noqa: E402
import salud as S         # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


AHORA = dt.datetime(2026, 10, 5, 15, 31)
hace = lambda m: AHORA - dt.timedelta(minutes=m)   # noqa: E731

print("\n-- El ERP --")
frescas = {(f, t): hace(1) for f in ("ERP_DPE", "ERP_OPT") for t in S.ERP}
debe(S.juzgar_erp(frescas, AHORA, 45) == ("ok", "leído a las 15:30"), "todas las tablas leidas hace un minuto: bien")
una = {**frescas, ("ERP_DPE", "TinvMovimientosDetalle"): hace(61)}
debe(S.juzgar_erp(una, AHORA, 45) == ("bloquea", "el ERP no se lee desde las 14:30 (kardex)"), "el kardex de una empresa con mas de 45 minutos: bloquea y dice cual")
varias = {**una, ("ERP_OPT", "packing"): None, ("ERP_OPT", "TsupRecepcionMercancias"): dt.datetime(2026, 10, 2, 18, 0)}
n, d = S.juzgar_erp(varias, AHORA, 45)
debe(n == "bloquea" and d == "el ERP no se lee desde el 02/10 a las 18:00 (compras, kardex, packing)", "varias viejas: la mas vieja y todas las que son, sin repetir")
debe(S.juzgar_erp({k: hace(44) for k in frescas}, AHORA, 45)[0] == "ok", "a los 44 minutos todavia vale")
debe(S.juzgar_erp({("ERP_DPE", "packing"): None}, AHORA, 45) == ("bloquea", "el ERP no se lee desde nunca (packing)"), "lo que nunca se leyo tambien bloquea")

print("\n-- El WMS --")
debe(S.juzgar_wms(hace(8), AHORA, 90) == [("ok", "copia de las 15:23")], "copia de hace ocho minutos: bien")
debe(S.juzgar_wms(hace(200), AHORA, 90) == [("avisa", "el WMS no exporta desde las 12:11: recepciones y conteos son de esa hora")],
     "copia de hace mas de 90 minutos: avisa, no bloquea (R04 y R12 tienen su propia guarda)")
debe(S.juzgar_wms(dt.datetime(2026, 10, 4, 19, 43), AHORA, 90)[0][1].startswith("el WMS no exporta desde el 04/10 a las 19:43"), "la de ayer, con su fecha")
r = S.juzgar_wms(hace(5), AHORA, 90, filas_ultima=4000, filas_anterior=7800)
debe(r == [("avisa", "la última copia del WMS trae 4,000 filas y la anterior traía 7,800: puede haber llegado a medias")], "una copia con la mitad de las filas: avisa")
debe(S.juzgar_wms(hace(5), AHORA, 90, filas_ultima=7790, filas_anterior=7800)[0][0] == "ok", "diez filas menos no es una copia a medias")
debe(S.juzgar_wms(None, AHORA, 90)[0][0] == "avisa", "sin ninguna copia, avisa")
debe(S.peor([{"nivel": "ok"}, {"nivel": "avisa"}]) == "avisa" and S.peor([{"nivel": "avisa"}, {"nivel": "bloquea"}]) == "bloquea" and S.peor([]) == "ok",
     "el peor nivel manda")

print("\n-- Lo que hace el ciclo --")
debe(C.avisos((0, ""), (0, ""), (0, "OK ERP: leído a las 15:30\nOK WMS: copia de las 15:23\nOK FOTO: foto del 05/10")) is None, "todo bien: el mensaje no lleva OJO")
o = C.avisos((0, ""), None, (2, "BLOQUEA ERP: el ERP no se lee desde las 14:30 (kardex)\nOK WMS: copia de las 15:23"))
debe(o == "el ERP no se lee desde las 14:30 (kardex). No se juzgó: los casos son los de la vuelta anterior", "si R00 bloquea, lo dice y dice que no se juzgo")
o = C.avisos((0, ""), (0, ""), (0, "OK ERP: leído\nAVISA WMS: el WMS no exporta desde las 12:11: recepciones y conteos son de esa hora"))
debe(o == "el WMS no exporta desde las 12:11: recepciones y conteos son de esa hora", "un aviso de R00 va al mensaje, y las reglas si corrieron")
o = C.avisos((1, "x\nPASOS QUE FALLARON: kardex del ERP\n"), None, (2, "BLOQUEA ERP: el ERP no se lee desde las 14:30 (kardex)"))
debe(o.startswith("la carga falló en: kardex del ERP. el ERP no se lee desde las 14:30"), "la carga que fallo y lo que R00 vio, juntos")
debe(C.avisos((0, ""), (0, ""), (1, "Traceback")) == "la revisión de las fuentes (R00) no corrió", "si la revision misma falla, tambien se dice")
debe(C.avisos((0, ""), (0, "")) is None and C.avisos((0, ""), (1, "x")) == "las reglas no corrieron: los hallazgos son de la vuelta anterior",
     "sin revision (como antes), sigue diciendo lo de la carga y las reglas")

print("\n-- Contra la base --")
with B.conexion() as con:
    cur = con.cursor()
    antes = cur.execute("SELECT COUNT(*) FROM ctl.salud").fetchone()[0]
    r = S.revisar(cur)
    debe({x["fuente"] for x in r} >= {"ERP", "WMS", "FOTO"} and all(x["nivel"] in S.ORDEN and x["detalle"] for x in r),
         "la revision mira el ERP, el WMS y la foto: " + " · ".join("%s %s" % (x["fuente"], x["nivel"]) for x in r))
    futuro = S.revisar(cur, dt.datetime.now() + dt.timedelta(days=3))
    por = {x["fuente"]: x["nivel"] for x in futuro}
    debe(por["ERP"] == "bloquea" and por["WMS"] == "avisa" and S.peor(futuro) == "bloquea", "con el reloj tres dias adelante: el ERP bloquea y el WMS avisa")
    debe("kardex" in next(x["detalle"] for x in futuro if x["fuente"] == "ERP"), "y nombra las tablas que estan viejas")
    debe(cur.execute("SELECT COUNT(*) FROM ctl.salud").fetchone()[0] == antes, "revisar no escribe en ctl.salud")

print("\n=== SALUD: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
