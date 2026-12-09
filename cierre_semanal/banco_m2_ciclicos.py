# -*- coding: utf-8 -*-
"""
banco_m2_ciclicos.py — El banco de la pieza 4.8 de M2 (09/12/2026): el plan de cíclicos del día.

    .venv\\Scripts\\python.exe banco_m2_ciclicos.py

Respuestas de quien opera del 09/12/2026 («a, a, a, a»): alertas, sensibles cada semana, A cada mes y B cada 3 meses; tope de
12 por edificio, las alertas primero; tareas de hasta 6 que crea el WMS por asignar; lo no contado vuelve mañana (sin R27).

Dos partes:
  1. Sin base: el orden y los filtros de la lista (m2_ciclicos.elegir), las cuentas, y que la lista quede fija desde la
     primera vuelta de las 6:00 a. m. y la guarde solo la vuelta de verdad (con un archivo temporal, nunca el de logs).
  2. Contra la base del cierre, SOLO LECTURA: la lista de hoy (sin guardarla) y el archivo del Centro de mando con ella
     (mando.armar con guardar=False). No escribe nada, no toca el SIC, ni Drive, ni el WMS.

No corre la parte 2 si el cierre está corriendo (logs/ciclo.lock) ni a menos de 3 minutos de su próxima vuelta. Lo que
imprime: OK/MAL y cuentas; ni nombres ni códigos de productos.
"""
import datetime as dt
import json
import re
import sys
import tempfile
import time
from pathlib import Path

import m2_ciclicos as CI
import mando as M          # aquí arriba: base.py pone su carpeta primero en sys.path (importa si el banco corre desde una copia)
import mando_extra as X

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
DINERO = re.compile(r"monto|rd|costo|precio|valor|venta|riesgo", re.I)
fallas = 0


def bien(cond, msg):
    global fallas
    print(("OK    " if cond else "MAL   ") + msg)
    if not cond:
        fallas += 1


def cerca_de_la_vuelta(margen_s=180):
    if (AQUI / "logs" / "ciclo.lock").exists():
        return True
    ahora = dt.datetime.now()
    try:
        v = json.loads((AQUI / "logs" / "vueltas.json").read_text(encoding="utf-8"))
        prox = dt.datetime.strptime(v["completa"]["inicio"][:19], "%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, KeyError):
        return False
    while prox <= ahora:
        prox += dt.timedelta(minutes=30)
    return (prox - ahora).total_seconds() < margen_s


# ── 1. Sin base ────────────────────────────────────────────────────────────

def parte_1():
    print("— 1. La lista, sin base")
    hoy = dt.date(2026, 12, 10)
    D = lambda d, h=9: dt.datetime(2026, 12, d, h, 0)       # noqa: E731
    existencia = {"A1", "A2", "A3", "B1", "B2", "S1", "S2", "S3", "AL1", "AL2", "C1"}
    clase = {"A1": "A", "A2": "A", "A3": "A", "B1": "B", "B2": "B", "S1": "A", "S2": "B", "S3": "C", "AL1": "C", "AL2": "A", "C1": "C", "NEG": "C"}
    venta = {"A1": 100, "A2": 300, "A3": 200, "B1": 50, "B2": 80, "S1": 999, "S2": 10, "S3": 1, "AL2": 5000}
    sensibles = {"S1", "S2", "S3", "AL2", "FUERA"}
    ultimo = {
        "A1": D(1),                                   # 9 días: A al día
        "A3": dt.datetime(2026, 10, 1, 9),            # 70 días: A vencido
        "B1": dt.datetime(2026, 10, 1, 9),            # 70 días: B al día
        "B2": dt.datetime(2026, 8, 1, 9),             # 131 días: B vencido
        "S1": D(1),                                   # 9 días: sensible vencido
        "S2": D(8),                                   # 2 días: sensible al día
        "AL1": D(9, 15),                              # contado DESPUÉS de su alerta
        "AL2": D(5),                                  # contado ANTES de su alerta
    }
    alertas = {
        "AL1": {"desde": D(9, 8), "que": {"sobreventa"}},
        "AL2": {"desde": D(7), "que": {"existencia descuadrada", "sobreventa"}},
        "NEG": {"desde": D(3), "que": {"saldo negativo"}},            # sin existencia, pero es saldo negativo: entra
        "SINEX": {"desde": D(2), "que": {"sobreventa"}},              # sin existencia y no es saldo negativo: no entra
    }
    L = CI.elegir(hoy, existencia, clase, venta, sensibles, ultimo, alertas, {"AL2": "NOMBRE"})
    cods = [x["codigo"] for x in L]
    bien(cods == ["NEG", "AL2", "S3", "S1", "A2", "A3", "B2"],
         "el orden: alertas (la más vieja primero), sensibles (nunca contado primero), A por venta, B por venta")
    bien("AL1" not in cods, "una alerta ya contada después de saltar no entra")
    bien("SINEX" not in cods, "una alerta sin existencia que no es saldo negativo no entra")
    bien("A1" not in cods and "B1" not in cods and "S2" not in cods, "lo contado dentro de su plazo no entra (A 30, B 90, sensible 7 días)")
    bien("C1" not in cods and "FUERA" not in cods, "un C sin alerta y un sensible sin existencia no entran")
    bien(len(cods) == len(set(cods)), "cada familia una sola vez (AL2 es alerta, sensible y A: va como alerta)")
    al2 = L[cods.index("AL2")]
    bien(al2["detalle"] == "Alerta: existencia descuadrada y sobreventa" and al2["nombre"] == "NOMBRE" and al2["ultimo"] == "2026-12-05",
         "la alerta dice sus motivos, el nombre y cuándo se contó por última vez")
    bien(L[cods.index("S3")]["ultimo"] == "" and L[cods.index("A2")]["detalle"] == "Clase A" and L[cods.index("B2")]["detalle"] == "Clase B",
         "nunca contado = vacío; los textos de A y B")
    bien(all(set(x) == {"codigo", "nombre", "motivo", "detalle", "ultimo"} for x in L), "cada renglón trae solo código, nombre, motivo, detalle y último (sin venta)")
    bien(len(CI.elegir(hoy, existencia, clase, venta, sensibles, ultimo, alertas, maximo=3)) == 3, "se publica hasta el máximo")
    c = CI.cuentas(L, tope=4)
    bien(c == {"alerta": 2, "sensible": 2, "clase_a": 0, "clase_b": 0}, "las cuentas miran solo los primeros del tope")

    print("— 1b. Una vez al día")
    llamadas = []

    def armar_fn(cur, ahora, sens):
        llamadas.append(ahora)
        return {"version": CI.VERSION, "fecha": ahora.strftime("%Y-%m-%d"), "armado": ahora.strftime("%Y-%m-%d %H:%M:%S"),
                "tope": 12, "lote": 6, "edificios": {}}

    class Con:
        def __init__(self, auto):
            self.autocommit = auto

    class Cur:
        def __init__(self, auto):
            self.connection = Con(auto)

    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "ciclicos_del_dia.json"
        d = CI.del_dia(Cur(True), dt.datetime(2026, 12, 10, 5, 40), [], cache=ruta, armar_fn=armar_fn, guardar=True)
        bien(not ruta.exists() and d["armado"].endswith("05:40:00"), "antes de las 6:00 se arma y no se guarda")
        CI.del_dia(Cur(True), dt.datetime(2026, 12, 10, 6, 10), [], cache=ruta, armar_fn=armar_fn)
        bien(not ruta.exists(), "sin guardar=True no se guarda, aunque la conexión venga en autocommit (un banco, --mostrar)")
        d1 = CI.del_dia(Cur(True), dt.datetime(2026, 12, 10, 6, 12), [], cache=ruta, armar_fn=armar_fn, guardar=True)
        bien(ruta.exists() and d1["armado"].endswith("06:12:00"), "la primera vuelta de verdad desde las 6:00 la guarda")
        n = len(llamadas)
        d2 = CI.del_dia(Cur(True), dt.datetime(2026, 12, 10, 15, 22), [], cache=ruta, armar_fn=armar_fn, guardar=True)
        bien(len(llamadas) == n and d2["armado"].endswith("06:12:00"), "las demás vueltas del día publican esa misma (no se vuelve a armar)")
        d3 = CI.del_dia(Cur(True), dt.datetime(2026, 12, 11, 6, 10), [], cache=ruta, armar_fn=armar_fn, guardar=True)
        bien(len(llamadas) == n + 1 and d3["fecha"] == "2026-12-11", "al día siguiente se arma otra")
        ruta.write_text(json.dumps({"version": 999, "fecha": "2026-12-11", "armado": "2026-12-11 06:10:00"}), encoding="utf-8")
        CI.del_dia(Cur(True), dt.datetime(2026, 12, 11, 7, 0), [], cache=ruta, armar_fn=armar_fn, guardar=True)
        bien(len(llamadas) == n + 2, "una lista guardada de otra versión no se usa")
        ruta.write_text("{roto", encoding="utf-8")
        CI.del_dia(Cur(True), dt.datetime(2026, 12, 11, 7, 30), [], cache=ruta, armar_fn=armar_fn, guardar=True)
        bien(len(llamadas) == n + 3 and json.loads(ruta.read_text(encoding="utf-8"))["armado"].endswith("07:30:00"), "un archivo roto se rehace")
    bien(CI.nota(None) == "sin cíclicos del día", "la nota sin lista")


# ── 2. Contra la base (solo lectura) ───────────────────────────────────────

def parte_2():
    print("— 2. Contra la base del cierre (solo lectura)")
    if cerca_de_la_vuelta():
        print("SALTO la parte 2: el cierre está corriendo o su próxima vuelta arranca en menos de 3 minutos")
        return
    import base as B
    import configuracion as CFG
    CFG.cargar_env(programa="banco_m2_ciclicos")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion() as cn:
        cur = cn.cursor()
        t0 = time.time()
        _, sens = X.series()
        d = CI.del_dia(cur, ahora, sens, guardar=False, cache=None)
        seg = time.time() - t0
        bien(seg < 10, "la lista de hoy en menos de 10 s (%.1f s)" % seg)
        bien(sorted(d["edificios"]) == ["101", "202", "203"] and d["tope"] == 12 and d["lote"] == 6 and d["fecha"] == ahora.strftime("%Y-%m-%d"),
             "tres edificios, tope 12, tareas de 6, la fecha de hoy")
        bien(d["sensibles"] == 20 and d["existencia_de"] >= (ahora.date() - dt.timedelta(days=3)).isoformat(),
             "los 20 sensibles y la existencia de los últimos 3 días")
        orden = {"alerta": 0, "sensible": 1, "clase_a": 2, "clase_b": 3}
        for e, x in sorted(d["edificios"].items()):
            L = x["lista"]
            ms = [orden[i["motivo"]] for i in L]
            bien(len(L) <= CI.MAX_PUBLICADOS and ms == sorted(ms) and len({i["codigo"] for i in L}) == len(L) and all(i["codigo"] for i in L),
                 "%s: %d publicados, en orden de motivo y sin repetir (en los 12: %s)" % (e, len(L), x["cuenta"]))
        texto = json.dumps(d, ensure_ascii=False)
        bien(not any(DINERO.search(k) for k in re.findall(r'"([a-z_]+)":', texto)), "ninguna llave de dinero en lo publicado")
        t0 = time.time()
        antes = CI.CACHE.exists()
        datos = M.armar(cur)
        bien(CI.CACHE.exists() == antes, "mando.armar sin guardar=True no fija la lista (así la arman los bancos y --mostrar)")
        bien(isinstance(datos.get("ciclicos"), dict) and sorted(datos["ciclicos"]["edificios"]) == ["101", "202", "203"],
             "el archivo del Centro de mando trae los cíclicos del día (%.0f s)" % (time.time() - t0))
        bien("ciclicos" not in M.resumen(datos).split(" · sin ")[-1] or " · sin " not in M.resumen(datos), "el resumen de la vuelta no dice que faltan")


if __name__ == "__main__":
    parte_1()
    if "--sin-base" not in sys.argv:
        parte_2()
    print("\n%s: %d mal" % ("TODO BIEN" if not fallas else "HAY FALLAS", fallas))
    sys.exit(1 if fallas else 0)
