# -*- coding: utf-8 -*-
"""
banco_recalibrar.py - Pruebas de la recalibración (D16) con turnos sintéticos en una base temporal.

    turnos\\.venv\\Scripts\\python turnos\\banco_recalibrar.py
"""
import json
import sys
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import recalibrar as R                 # noqa: E402
from almacen import TZ, Almacen        # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema   # noqa: E402


def _base_limpia(nombre):
    b = base_de_pruebas(nombre)
    preparar_esquema(b, reiniciar=True)
    return b


fallas = []
tmp = Path(tempfile.mkdtemp(prefix="banco_recal_"))


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 14, 8, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


def completo(alm, almacen, llegada, espera_min, atencion_min, ocupacion_min, proveedor="", estimada_desvio=None, dia=14, unidades=None):
    """Crea un turno y lo lleva a atendido con salida, con horas exactas."""
    ll = datetime(2026, 10, dia, llegada[0], llegada[1], tzinfo=TZ)
    alm.reloj.t = ll
    extra = {"proveedor_nombre": proveedor, "proveedor_id": "8" if proveedor else "",
             "hora_estimada": (ll + timedelta(minutes=espera_min + (estimada_desvio or 0))).isoformat(timespec="seconds") if estimada_desvio is not None else None}
    t, _ = alm.crear_turno(str(almacen), str(almacen), {"chofer": "C", "placa": "A1234", "placa_motivo": "", "placa_motivo_texto": "", "factura": "F-1"},
                           [{"tipo": "image/jpeg", "datos": b"\xff\xd8\xff\xe0" + b"\x00" * 20}], str(uuid.uuid4()), "h", extra)
    ini = ll + timedelta(minutes=espera_min)
    alm.evento(t["id"], "llamado", ini.isoformat(timespec="seconds"), "7")
    alm.evento(t["id"], "atendido", (ini + timedelta(minutes=atencion_min)).isoformat(timespec="seconds"), "7",
               lineas=(3 if unidades is not None else None), unidades=unidades)
    alm.evento(t["id"], "salida", (ini + timedelta(minutes=ocupacion_min)).isoformat(timespec="seconds"), "7")
    return t


print("1. Medidas por turno y descartes")
alm = Almacen(_base_limpia("brecal_a"), reloj=Reloj())
# 101: 22 completos (ocupación 40..82), 5 de PLASTIFAR con 100; 202: 4 completos.
for i in range(22):
    # Los primeros 12 con tamaño: 6 chicos (30 unidades, 40-50 min) y 6 grandes (500 unidades, 70-80 min).
    completo(alm, 101, (7, i % 50), 10 + i % 5, 8, 40 + 2 * i, estimada_desvio=(-5 if i % 2 else 20), dia=1 + i % 9,
             unidades=(30 if i < 6 else (500 if i < 12 else None)))
for i in range(5):
    completo(alm, 101, (12, i), 5, 10, 100, proveedor=" PLASTIFAR  SA", estimada_desvio=0, dia=10)
for i in range(4):
    completo(alm, 202, (8, i), 6, 9, 30, dia=11)
# Uno incompleto (sin salida) y uno imposible (salida antes del inicio) no cuentan.
t_inc, _ = alm.crear_turno("203", "203", {"chofer": "C", "placa": "A1234", "placa_motivo": "", "placa_motivo_texto": "", "factura": "F-2"},
                           [{"tipo": "image/jpeg", "datos": b"\xff\xd8\xff\xe0" + b"\x00" * 20}], str(uuid.uuid4()), "h")
alm.evento(t_inc["id"], "llamado", "2026-10-12T09:00:00-04:00")
alm.evento(t_inc["id"], "atendido", "2026-10-12T09:10:00-04:00")
raro = completo(alm, 203, (9, 0), 5, 5, 20, dia=12)
with alm._con() as _c:
    _c.ejecutar("UPDATE {t}.turnos SET salida = '2026-10-12T08:00:00-04:00' WHERE id = ?", (raro["id"],))
completos = alm.turnos_completos()
debe(len(completos) == 32, "turnos_completos: 22 + 5 + 4 + 1 raro = 32 (el incompleto no) → %d" % len(completos))
filas, descartes = R.medir(completos)
debe(len(filas) == 31 and descartes["orden imposible"] == 1, "la medición descarta la salida anterior al inicio")
f0 = [f for f in filas if f["almacen"] == "202"][0]
debe((f0["ocupacion"], f0["atencion"], f0["espera"]) == (30.0, 9.0, 6.0), "ocupación, atención y espera por turno")

print("\n2. Reglas de D16")
anterior = {"minutos_general": {"mediana": 111.0}, "por_proveedor": {"GRUPO PPF SRL": {"n": 12, "mediana": 42.0}},
            "por_almacen": {"202": {"n": 14, "mediana": 194.0}, "203": {"n": 28, "mediana": 85.0}},
            "por_tramo_unidades": [{"mediana": 30.0}], "tramos_unidades": [{"desde": 0, "hasta": 50}]}
nuevo, rep = R.recalibrar(completos, anterior, hoy=datetime(2026, 10, 19).date())
debe(nuevo is not None and rep["alcanza_general"] and rep["completos"] == 31, "con 31 completos entre los tres, la base general se recalibra")
debe(nuevo["minutos_general"]["n"] == 31 and 40 <= nuevo["minutos_general"]["mediana"] <= 100, "la mediana general sale de los turnos reales (%s)" % nuevo["minutos_general"]["mediana"])
debe(rep["almacenes_recalibrados"] == ["101"], "solo el 101 llega a 20 por sí solo")
debe(nuevo["por_almacen"]["101"]["n"] == 27 and nuevo["por_almacen"]["202"] == anterior["por_almacen"]["202"], "el 101 se recalibra; el 202 conserva lo anterior")
debe(nuevo["por_proveedor"] == {"PLASTIFAR SA": {"n": 5, "mediana": 100.0, "P75": 100.0}}, "el proveedor con 5 casos entra, con el nombre limpio; el de antes sale")
esc = {t["tramo"]: t for t in nuevo["por_tramo_unidades"]}
debe([t["tramo"] for t in nuevo["por_tramo_unidades"]] == ["≤50", "51–150", "151–400", "401–1000", ">1000"], "la escalera por unidades se conserva con los tramos de siempre")
debe(esc["≤50"]["n"] == 6 and 40 <= esc["≤50"]["mediana"] <= 50 and esc["401–1000"]["n"] == 6 and 52 <= esc["401–1000"]["mediana"] <= 62,
     "los tramos con 5 o más turnos toman la mediana real (chicos %s, grandes %s)" % (esc["≤50"]["mediana"], esc["401–1000"]["mediana"]))
debe(esc["51–150"]["n"] == 0 and esc["51–150"]["mediana"] is None, "un tramo sin casos queda sin mediana y el estimador no lo usa")
debe(rep["con_tamano"] == 12, "12 turnos traían el tamaño de la REC (evento atendido)")
debe(len(nuevo["tramos_unidades"]) == 5 and nuevo["tramos_unidades"][0]["hasta"] == 50, "la escalera es la de siempre (5 tramos), aunque el archivo anterior traiga otra")
e = rep["error"]
debe(e["n"] == 27 and e["dentro_de_15_min"] > 0 and e["adelantados_pct"] > 0 and e["atrasados_pct"] == 0,
     "el error se mide (la estimación iba 20 min tarde en la mitad: se atendieron antes de lo dicho): %s" % e)
debe(rep["por_almacen"]["101"]["error"]["n"] == 27 and rep["por_almacen"]["202"]["error"]["n"] == 0, "y por almacén")
pocos = [t for t in completos if t["almacen"] == "101"][:15]
nuevo2, rep2 = R.recalibrar(pocos, anterior)
debe(nuevo2 is None and not rep2["alcanza_general"] and rep2["completos"] == 15, "con 15 no se toca nada")

print("\n3. La corrida: escribe duraciones.json, guarda el anterior y el reporte")
carpeta = tmp / "parametros"
carpeta.mkdir()
(carpeta / "duraciones.json").write_text(json.dumps(anterior), encoding="utf-8")
escribio, rep3 = R.correr(alm, carpeta, hoy=datetime(2026, 10, 19).date())
d = json.loads((carpeta / "duraciones.json").read_text(encoding="utf-8"))
debe(escribio and d["n"] == 31 and (carpeta / "duraciones.anterior.json").exists(), "reemplaza y respalda")
md = (carpeta / "recalibracion.md").read_text(encoding="utf-8")
debe("Se reemplazó" in md and "Error de la hora estimada" in md and "| 101 |" in md, "el reporte dice qué pasó y el error")
alm2 = Almacen(_base_limpia("brecal_b"), reloj=Reloj())
carpeta2 = tmp / "p2"
carpeta2.mkdir()
escribio2, rep4 = R.correr(alm2, carpeta2)
debe(not escribio2 and not (carpeta2 / "duraciones.json").exists() and "hacen falta 20" in (carpeta2 / "recalibracion.md").read_text(encoding="utf-8"),
     "sin turnos: no escribe duraciones.json y el reporte dice cuántos faltan")
escribio3, _ = R.correr(alm, carpeta, escribir=False)
debe(not escribio3, "--ver no escribe")

print("\n4. Recalibración perdida: el servicio estaba apagado el lunes y arranca el martes")
import datetime as _dt  # noqa: E402
carpeta3 = tmp / "p3"
carpeta3.mkdir()
martes = _dt.date(2026, 10, 20)
debe(R.debe_recalibrar(carpeta3, martes), "sin recalibracion.json: recalibra al arrancar")
(carpeta3 / "recalibracion.json").write_text(json.dumps({"ultima": "2026-10-12"}), encoding="utf-8")     # el lunes anterior
debe(R.debe_recalibrar(carpeta3, martes), "la última fue el lunes 12 (8 días): recalibra el martes 20")
(carpeta3 / "recalibracion.json").write_text(json.dumps({"ultima": "2026-10-19"}), encoding="utf-8")     # ayer
debe(not R.debe_recalibrar(carpeta3, martes), "la última fue ayer: no")
(carpeta3 / "recalibracion.json").write_text(json.dumps({"ultima": "2026-10-13"}), encoding="utf-8")     # hace exactamente 7 días
debe(not R.debe_recalibrar(carpeta3, martes), "hace 7 días justos: todavía no (más de 7)")
(carpeta3 / "recalibracion.json").write_text("{roto", encoding="utf-8")
debe(R.debe_recalibrar(carpeta3, martes), "archivo roto: recalibra")
R.correr(alm, carpeta3, hoy=martes)
debe(json.loads((carpeta3 / "recalibracion.json").read_text(encoding="utf-8"))["ultima"] == "2026-10-20" and not R.debe_recalibrar(carpeta3, martes),
     "después de correr, la fecha queda y ya no toca")
R.correr(alm2, carpeta2, hoy=martes)
debe(json.loads((carpeta2 / "recalibracion.json").read_text(encoding="utf-8"))["escribio"] is False, "la fecha queda aunque no haya alcanzado para reemplazar")

print("\n5. Apertura real por día de la semana (primer «Atender» de cada día y almacén)")
from datetime import date, time  # noqa: E402
import parametros as P           # noqa: E402
regs = alm.aperturas_reales()
debe(all(r["almacen"] in ("101", "202", "203") for r in regs) and len([r for r in regs if r["almacen"] == "101"]) == 10,
     "cada «llamado» deja el primer Atender del día: el 101 tiene 10 días (1 al 10 de octubre) → %d" % len([r for r in regs if r["almacen"] == "101"]))
primero = [r for r in regs if r["almacen"] == "101" and r["fecha"] == "2026-10-01"][0]
debe(primero["primer_atender"].endswith("T07:10:00-04:00"), "el 1/10 el primero fue el de las 7:00 con 10 min de espera → 07:10 (%s)" % primero["primer_atender"])
ap, tabla = R.aperturas(regs, hoy=date(2026, 10, 19))
debe(ap["por_almacen"] == {} and all(not f["alcanza"] for f in tabla) and any(f["almacen"] == "101" and f["dia"] == "J" and f["n"] == 2 for f in tabla),
     "ningún día de la semana junta 4 días todavía: aperturas vacías, pero la tabla del reporte los lista (jueves del 101: 2)")
# Cuatro lunes del 203. El 12/10 ya tiene un Atender a las 09:00 (el turno incompleto de la sección 1); los otros:
# 5/10 09:50, 19/10 09:40 y 26/10 10:30 seguido de uno que se registra después pero fue antes (10:20): manda el más
# temprano. Un segundo turno a las 11:10 cada lunes no cuenta. Mediana de 09:00, 09:40, 09:50 y 10:20 = 09:45.
for dia, (h, m) in zip((5, 12, 19, 26), ((9, 50), (10, 10), (9, 40), (10, 30))):
    completo(alm, 203, (h, m - 10), 10, 5, 30, dia=dia)
    completo(alm, 203, (11, 0), 10, 5, 30, dia=dia)
completo(alm, 203, (10, 10), 10, 5, 30, dia=26)
ap, tabla = R.aperturas(alm.aperturas_reales(), hoy=date(2026, 10, 27))
debe(ap["por_almacen"] == {"203": {"L": {"hora": "09:45", "n": 4}}}, "cuatro lunes del 203: mediana de 09:00, 09:40, 09:50 y 10:20 = 09:45; el más temprano del día manda (%s)" % ap["por_almacen"])
f203 = [f for f in tabla if f["almacen"] == "203" and f["dia"] == "L"][0]
debe(f203["mas_temprano"] == "09:00" and f203["mas_tarde"] == "10:20" and f203["alcanza"], "la tabla trae el más temprano y el más tarde (%s, %s)" % (f203["mas_temprano"], f203["mas_tarde"]))
# El WMS pasó un turno a atención sin que llegara el evento «llamado»: la sincronización también anota.
t_sync, _ = alm.crear_turno("202", "202", {"chofer": "C", "placa": "A1234", "placa_motivo": "", "placa_motivo_texto": "", "factura": "F-9"},
                            [{"tipo": "image/jpeg", "datos": b"\xff\xd8\xff\xe0" + b"\x00" * 20}], str(uuid.uuid4()), "h")
alm.sincronizar_cola({"202": [{"servicio_id": t_sync["id"], "estado": "atencion", "atencion_inicio": "2026-10-13T09:30:00-04:00"}]})
debe(any(r["almacen"] == "202" and r["fecha"] == "2026-10-13" and r["primer_atender"].endswith("T09:30:00-04:00") for r in alm.aperturas_reales()),
     "un turno que el WMS tomó sin evento también cuenta (09:30 del 13/10 en el 202)")
escribio5, rep5 = R.correr(alm, carpeta, hoy=date(2026, 10, 27))
apj = json.loads((carpeta / "aperturas.json").read_text(encoding="utf-8"))
md5 = (carpeta / "recalibracion.md").read_text(encoding="utf-8")
debe(apj["por_almacen"] == {"203": {"L": {"hora": "09:45", "n": 4}}} and apj["minimo_dias"] == 4, "la corrida escribe aperturas.json")
debe("Apertura real por día de la semana" in md5 and "| 203 | L | 4 | 09:45 |" in md5 and "menos de 4 días" in md5, "y el reporte la anota junto con el error, con los días que no alcanzan")
(carpeta / "almacenes.json").write_text(json.dumps({"almacenes": {"203": {"apertura": "10:00", "cierre": "17:00", "almuerzo": None}}}), encoding="utf-8")
p5 = P.Parametros(carpeta)
debe(p5.almacen("203", date(2026, 11, 2))["apertura"] == time(9, 45) and p5.almacen("203", date(2026, 11, 3))["apertura"] == time(10, 0),
     "el estimador abre el lunes a las 09:45 (recalibrada) y el martes a las 10:00 (almacenes.json)")
R.correr(alm2, carpeta2, hoy=date(2026, 10, 27))
debe(json.loads((carpeta2 / "aperturas.json").read_text(encoding="utf-8"))["por_almacen"] == {} and "ningún «Atender» registrado" in (carpeta2 / "recalibracion.md").read_text(encoding="utf-8"),
     "sin ningún Atender: aperturas.json vacío y el reporte lo dice")

print()
if fallas:
    print("BANCO DE RECALIBRACIÓN: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE RECALIBRACIÓN: todo en orden")
