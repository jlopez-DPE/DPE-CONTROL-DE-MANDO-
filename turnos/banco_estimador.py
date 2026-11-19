# -*- coding: utf-8 -*-
"""
banco_estimador.py - Pruebas del estimador y de los parámetros, sin servidor ni base.

    turnos\\.venv\\Scripts\\python turnos\\banco_estimador.py

Cubre la sección 8 del plan del corte 1.1: cola vacía, uno en atención, capacidad 1 y 2,
almuerzo, cierre (con y sin el interruptor de D13), sábado, domingo y feriado, redondeo,
duración por proveedor y por tamaño, parámetros vacíos, y la validación de almacenes.json.
"""
import json
import sys
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import estimador as E          # noqa: E402
import parametros as P         # noqa: E402

TZ = timezone(timedelta(hours=-4))
FALLAS = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLA ") + msg)
    if not cond:
        FALLAS.append(msg)


def en(d, h, m=0):
    return datetime(d.year, d.month, d.day, h, m, tzinfo=TZ)


def cfg(**k):
    base = {"apertura": time(7, 0), "cierre": time(16, 0), "almuerzo": (time(12, 0), time(13, 0)), "capacidad": 1,
            "negar_fuera_de_horario": False, "feriados": {date(2026, 11, 9)}, "dias_sin_recepcion": {5, 6}, "redondeo_min": 10}
    base.update(k)
    return base


DUR = {"minutos_general": {"mediana": 60.0}, "n": 100,
       "por_proveedor": {"PLASTIFAR SA": {"n": 20, "mediana": 90.0}, "GRUPO PPF SRL ": {"n": 12, "mediana": 42.0},
                         "POCOS": {"n": 3, "mediana": 10.0}, "PARECIDO": {"n": 9, "mediana": 70.0}},
       "tramos_unidades": [{"desde": 0, "hasta": 50}, {"desde": 51, "hasta": 150}, {"desde": 151, "hasta": None}],
       "por_tramo_unidades": [{"mediana": 30.0}, {"mediana": 62.0}, {"mediana": 120.0}]}

MIERCOLES = date(2026, 10, 14)     # miércoles

print("1. Duración de un camión")
debe(E.duracion_turno(DUR) == (60.0, "general"), "sin proveedor ni tamaño: la mediana general")
debe(E.duracion_turno(DUR, proveedor="plastifar  sa") == (90.0, "proveedor"), "proveedor con muestra y 30 min de diferencia: la suya (nombre sin importar mayúsculas ni espacios)")
debe(E.duracion_turno(DUR, proveedor="GRUPO PPF SRL") == (42.0, "proveedor"), "el nombre del archivo con espacio al final también casa")
debe(E.duracion_turno(DUR, proveedor="POCOS") == (60.0, "general"), "proveedor con 3 casos: no cuenta")
debe(E.duracion_turno(DUR, proveedor="PARECIDO") == (60.0, "general"), "proveedor a 10 min de la base: no cuenta")
debe(E.duracion_turno(DUR, proveedor="PLASTIFAR SA", unidades=40) == (30.0, "tamaño"), "tamaño chico gana al proveedor (la menor)")
debe(E.duracion_turno(DUR, proveedor="PLASTIFAR SA", unidades=5000) == (90.0, "proveedor"), "tamaño grande no sube la del proveedor")
debe(E.duracion_turno(DUR, unidades=100) == (60.0, "general"), "tramo con mediana mayor que la base: la base")
debe(E.duracion_turno({}) == (None, None) and E.duracion_turno(None) == (None, None), "sin duraciones: None")

print("\n2. Cola vacía y redondeo")
r = E.estimar([], en(MIERCOLES, 9, 3), cfg(), 60)
debe(r["delante"] == 0 and r["hora"] == en(MIERCOLES, 9, 10) and not r["fuera_de_horario"], "9:03 sin nadie → 9:10 (redondeo a 10)")
r = E.estimar([], en(MIERCOLES, 9, 0), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 9, 0), "9:00 en punto no se mueve")
r = E.estimar([], en(MIERCOLES, 9, 1), cfg(redondeo_min=5), 60)
debe(r["hora"] == en(MIERCOLES, 9, 5), "redondeo a 5")
r = E.estimar([], en(MIERCOLES, 6, 20), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 7, 0), "antes de abrir: a la apertura")
debe(r["antes_de_apertura"] and r["apertura"] == time(7, 0) and E.texto_para_chofer(r) ==
     "La recepción de proveedores empieza después de la carga de nuestros camiones, normalmente a partir de las 07:00.",
     "y la página lo dice: la recepción empieza después de la carga, normalmente a partir de la apertura")
r = E.estimar([], en(MIERCOLES, 9, 3), cfg(), 60)
debe(not r["antes_de_apertura"] and E.texto_para_chofer(r) == "" and r["hora"] == en(MIERCOLES, 9, 10), "después de abrir: la hora (09:10) se calcula para el almacén, pero al chofer no se le dice nada (28/10)")

print("\n3. Uno en atención")
cola = [{"estado": "atencion", "llegada": en(MIERCOLES, 8, 0), "atencion_inicio": en(MIERCOLES, 8, 30), "salida": None, "duracion_min": 60}]
r = E.estimar(cola, en(MIERCOLES, 9, 0), cfg(), 60)
debe(r["delante"] == 1 and r["hora"] == en(MIERCOLES, 9, 30), "empezó 8:30 con 60 min, son las 9:00 → 9:30")
r = E.estimar(cola, en(MIERCOLES, 9, 50), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 10, 0), "se pasó de su duración: 5 min por delante, redondeado → 10:00")
# 16/10/2026: la carga de los camiones propios terminó temprano y ya atienden antes de la apertura (10:00).
abre10 = cfg(apertura=time(10, 0))
temprano = [{"estado": "atencion", "llegada": en(MIERCOLES, 8, 30), "atencion_inicio": en(MIERCOLES, 8, 40), "salida": None, "duracion_min": 60}]
r = E.estimar(temprano, en(MIERCOLES, 9, 20), abre10, 60)
debe(r["hora"] == en(MIERCOLES, 9, 40) and not r["antes_de_apertura"], "uno en atención desde 8:40 antes de abrir a las 10: el nuevo sale de esa atención, 9:40, no de las 10:00")
r = E.estimar([], en(MIERCOLES, 9, 20), abre10, 60)
debe(r["hora"] == en(MIERCOLES, 10, 0) and r["antes_de_apertura"], "sin nadie en atención a las 9:20: a la apertura, 10:00, y se avisa")
dos = temprano + [{"estado": "espera", "llegada": en(MIERCOLES, 9, 0), "numero": 2, "atencion_inicio": None, "salida": None, "duracion_min": 60}]
r = E.estimar(dos, en(MIERCOLES, 9, 20), abre10, 60)
debe(r["hora"] == en(MIERCOLES, 10, 40) and r["delante"] == 2, "el que espera entra a las 9:40 (tampoco se corre a las 10) y el nuevo a las 10:40")
cola_salio = [dict(cola[0], salida=en(MIERCOLES, 9, 10))]
r = E.estimar(cola_salio, en(MIERCOLES, 9, 20), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 9, 20), "con salida registrada el muelle está libre")

print("\n4. Capacidad 1 contra 2, cuatro en espera")
espera = [{"estado": "espera", "llegada": en(MIERCOLES, 8, 0 + i), "numero": i, "atencion_inicio": None, "salida": None, "duracion_min": 30} for i in range(4)]
r1 = E.estimar(espera, en(MIERCOLES, 8, 10), cfg(capacidad=1), 30)
r2 = E.estimar(espera, en(MIERCOLES, 8, 10), cfg(capacidad=2), 30)
debe(r1["delante"] == 4 and r1["hora"] == en(MIERCOLES, 10, 10), "capacidad 1: 4 × 30 min → 10:10")
debe(r2["delante"] == 4 and r2["hora"] == en(MIERCOLES, 9, 10), "capacidad 2: dos a la vez → 9:10")
desordenada = list(reversed(espera))
debe(E.estimar(desordenada, en(MIERCOLES, 8, 10), cfg(), 30)["hora"] == r1["hora"], "el orden de la lista no importa")

print("\n5. Almuerzo")
r = E.estimar([], en(MIERCOLES, 12, 15), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 13, 0), "llega a las 12:15: se atiende al terminar el almuerzo")
uno = [{"estado": "espera", "llegada": en(MIERCOLES, 11, 0), "numero": 1, "atencion_inicio": None, "salida": None, "duracion_min": 60}]
r = E.estimar(uno, en(MIERCOLES, 11, 55), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 13, 0), "el de adelante empieza 11:55 y termina 12:55; el nuevo cae en el almuerzo y pasa a la 13:00")
r = E.estimar(uno, en(MIERCOLES, 12, 5), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 14, 0) and r["delante"] == 1, "a las 12:05 el de adelante se corre a la 13:00 y el nuevo, a las 14:00")

print("\n6. Cierre: con D13 el turno se da y se marca; con el interruptor se niega")
tarde = [{"estado": "espera", "llegada": en(MIERCOLES, 15, 0), "numero": 1, "atencion_inicio": None, "salida": None, "duracion_min": 60}]
r = E.estimar(tarde, en(MIERCOLES, 15, 30), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 16, 30) and r["fuera_de_horario"] and r["motivo"] == "cierre" and not r["sin_turno"] and r["vuelva"] is None,
     "16:30 pasa el cierre de las 16:00: fuera de horario, pero con turno")
debe("encargado le confirmará" in E.texto_para_chofer(r) and "16:30" not in E.texto_para_chofer(r), "la frase lo dice, sin la hora")
r = E.estimar(tarde, en(MIERCOLES, 15, 30), cfg(negar_fuera_de_horario=True), 60)
debe(r["sin_turno"] and r["vuelva"] == date(2026, 10, 15), "con el interruptor: sin turno, vuelva mañana")
debe(E.texto_para_chofer(r).startswith("Hoy ya no alcanzamos"), "la frase de la negativa")
r = E.estimar([], en(MIERCOLES, 15, 30), cfg(), 60)
debe(r["hora"] == en(MIERCOLES, 15, 30) and not r["fuera_de_horario"], "15:30 sin cola: dentro del horario")
r = E.estimar([], en(MIERCOLES, 16, 0), cfg(), 60)
debe(r["fuera_de_horario"], "a la hora exacta del cierre ya es fuera de horario")

print("\n7. Días sin recepción")
sabado, domingo, feriado, viernes = date(2026, 10, 17), date(2026, 10, 18), date(2026, 11, 9), date(2026, 11, 6)
r = E.estimar([], en(sabado, 9, 0), cfg(), 60)
debe(r["fuera_de_horario"] and r["motivo"] == "dia_sin_recepcion" and not r["sin_turno"] and r["vuelva"] == date(2026, 10, 19) and r["hora"] == en(sabado, 9, 0),
     "sábado: marcado como día sin recepción, vuelva el lunes, pero con turno (D13)")
r = E.estimar([], en(domingo, 9, 0), cfg(negar_fuera_de_horario=True), 60)
debe(r["sin_turno"] and r["vuelva"] == date(2026, 10, 19), "domingo con el interruptor: sin turno, vuelva el lunes")
r = E.estimar([], en(feriado, 9, 0), cfg(negar_fuera_de_horario=True), 60)
debe(r["sin_turno"] and r["motivo"] == "dia_sin_recepcion" and r["vuelva"] == date(2026, 11, 10), "feriado: igual que un domingo")
r = E.estimar([], en(viernes, 15, 30), cfg(negar_fuera_de_horario=True), 60)
debe(E.siguiente_dia_habil(viernes, cfg()) == date(2026, 11, 10), "el siguiente día hábil del viernes 6/11 salta el fin de semana y el feriado del 9")

print("\n8. Sin parámetros o sin duraciones")
r = E.estimar([], en(MIERCOLES, 9, 0), None, 60)
debe(r["hora"] is None and r["sin_hora_motivo"] == "sin parámetros del almacén" and r["delante"] == 0, "sin parámetros: posición sin hora")
r = E.estimar(espera, en(MIERCOLES, 9, 0), cfg(), None)
debe(r["hora"] is None and r["sin_hora_motivo"] == "sin duraciones" and r["delante"] == 4, "sin duraciones: posición sin hora")
sin_horas = cfg(apertura=None, cierre=None, almuerzo=None)
r = E.estimar(uno, en(MIERCOLES, 11, 55), sin_horas, 60)
debe(r["hora"] == en(MIERCOLES, 13, 0) and not r["fuera_de_horario"], "sin almuerzo ni cierre cargados: la hora sale igual, sin ajustes")

print("\n9. almacenes.json: validación y avisos")
limpio, err, falt = P.validar_almacenes(json.loads((AQUI / "parametros" / "almacenes.json").read_text(encoding="utf-8")))
debe(not err and len(limpio["feriados"]) == 24 and limpio["dias_sin_recepcion"] == {5, 6} and limpio["redondeo_min"] == 10,
     "el archivo entregado: 24 feriados (12 de 2026 y 12 de 2027), S y D, redondeo 10, sin errores")
# 19/11/2026: los de 2027, del calendario del Ministerio de Trabajo; Reyes y Duarte pasan al lunes (Ley 139-97).
F27 = {date(2027, m, d) for m, d in ((1, 1), (1, 4), (1, 21), (1, 25), (2, 27), (3, 26), (5, 1), (5, 27), (8, 16), (9, 24), (11, 6), (12, 25))}
debe({f for f in limpio["feriados"] if f.year == 2027} == F27, "los 12 de 2027, con Reyes el lunes 4 y Duarte el lunes 25 de enero")
debe(set(limpio["almacenes"]) == {"101", "202", "203"} and all(a["capacidad"] == 1 for a in limpio["almacenes"].values()), "tres almacenes con capacidad 1")
debe(not falt and all(a["apertura"] == time(10, 0) and a["cierre"] == time(17, 0) and a["almuerzo"] is None for a in limpio["almacenes"].values()),
     "horarios del 16/10: apertura 10:00, cierre 17:00 y almuerzo null en los tres, sin faltantes (%d)" % len(falt))
_, _, falt = P.validar_almacenes({"almacenes": {"101": {"apertura": "10:00", "cierre": "17:00", "almuerzo": None},
                                                "202": {"apertura": "10:00", "cierre": "17:00", "almuerzo": ["", ""]},
                                                "203": {"apertura": "10:00", "cierre": "17:00"}}})
debe(falt == ["202: almuerzo", "203: almuerzo"], "almuerzo null: no falta; en blanco o sin la clave: falta (%s)" % falt)
_, err, _ = P.validar_almacenes({"almacenes": {"101": {"apertura": "7h", "cierre": "25:00", "almuerzo": ["12:00", "11:00"], "capacidad": 3}}})
debe(len(err) == 4, "hora mal escrita, hora imposible, almuerzo al revés y capacidad 3: cuatro errores (%d)" % len(err))
_, err, _ = P.validar_almacenes({"feriados": ["2026-13-01"], "dias_sin_recepcion": ["Q"], "redondeo_min": 0, "almacenes": {"101": {}}})
debe(len(err) == 3, "feriado, día y redondeo inválidos: tres errores (%d)" % len(err))
debe(P.cobertura_feriados(limpio["feriados"]) == date(2027, 12, 31), "la lista entregada cubre hasta el 31/12/2027")
debe(not P.avisos_de(limpio, date(2026, 11, 19)), "con los de 2027 cargados, el 19/11/2026 ya no avisa")
solo_2026 = dict(limpio, feriados={f for f in limpio["feriados"] if f.year == 2026})
debe(P.cobertura_feriados(solo_2026["feriados"]) == date(2026, 12, 31), "una lista que solo trae 2026 cubre hasta el 31/12/2026")
debe(not P.avisos_de(solo_2026, date(2026, 10, 15)), "el 15/10 no avisa (quedan 77 días)")
debe(len(P.avisos_de(solo_2026, date(2026, 11, 2))) == 1 and "2027" in P.avisos_de(solo_2026, date(2026, 11, 2))[0], "el 2/11 avisa que faltan los de 2027")
debe(len(P.avisos_de(limpio, date(2027, 11, 2))) == 1 and "2028" in P.avisos_de(limpio, date(2027, 11, 2))[0], "y el 2/11/2027 avisará que faltan los de 2028")
debe(len(P.avisos_de({"feriados": set()}, date(2026, 10, 15))) == 1, "sin feriados: avisa")

print("\n10. Parametros: relectura al cambiar el archivo y archivo roto")
tmp = Path(tempfile.mkdtemp(prefix="param_"))
(tmp / "almacenes.json").write_text(json.dumps({"almacenes": {"101": {"apertura": "07:00", "cierre": "16:00", "almuerzo": ["12:00", "13:00"], "capacidad": 1}}}), encoding="utf-8")
(tmp / "duraciones.json").write_text(json.dumps(DUR), encoding="utf-8")
p = P.Parametros(tmp)
a = p.almacen("101")
debe(a and a["cierre"] == time(16, 0) and a["redondeo_min"] == 10 and p.almacen("202") is None, "lee el almacén 101; el 202 no está")
debe(p.duraciones()["n"] == 100 and p.llegadas() == {}, "duraciones sí, llegadas no existe → vacío")
import os, time as _t  # noqa: E402
_t.sleep(0.05)
(tmp / "almacenes.json").write_text(json.dumps({"almacenes": {"101": {"apertura": "08:00", "cierre": "17:00", "almuerzo": ["", ""], "capacidad": 2}}}), encoding="utf-8")
os.utime(tmp / "almacenes.json", None)
a = p.almacen("101")
debe(a["cierre"] == time(17, 0) and a["capacidad"] == 2 and a["almuerzo"] is None, "al cambiar el archivo se relee solo")
debe(any("Faltan horarios" in x for x in p.avisos(date(2026, 10, 15))), "avisa del almuerzo en blanco")
_t.sleep(0.05)
(tmp / "almacenes.json").write_text("{esto no es json", encoding="utf-8")
a = p.almacen("101")
debe(a["cierre"] == time(17, 0) and any("almacenes.json" in x for x in p.avisos(date(2026, 10, 15))), "roto: conserva lo último válido y avisa")

print("\n11. Apertura real por día de la semana (aperturas.json de la recalibración)")
debe(p.almacen("101", date(2026, 10, 19))["apertura"] == time(8, 0) and p.almacen("101", date(2026, 10, 19))["apertura_fuente"] == "almacenes.json",
     "sin aperturas.json rige la de almacenes.json")
(tmp / "aperturas.json").write_text(json.dumps({"por_almacen": {"101": {"L": {"hora": "09:55", "n": 4}}}}), encoding="utf-8")
a = p.almacen("101", date(2026, 10, 19))        # lunes
debe(a["apertura"] == time(9, 55) and a["apertura_fuente"] == "recalibrada", "lunes: la mediana real del lunes, 09:55")
a = p.almacen("101", date(2026, 10, 20))        # martes
debe(a["apertura"] == time(8, 0) and a["apertura_fuente"] == "almacenes.json", "martes sin muestra: la de almacenes.json")
debe(p.almacen("101")["apertura"] == time(8, 0), "sin fecha: la de almacenes.json")
r = E.estimar([], en(date(2026, 10, 19), 9, 20), p.almacen("101", date(2026, 10, 19)), 60)
debe(r["hora"] == en(date(2026, 10, 19), 10, 0) and "a partir de las 09:55" in E.texto_para_chofer(r), "el estimador usa la real: 9:20 del lunes → 09:55, redondeado 10:00, y la frase dice 09:55")

print()
if FALLAS:
    print("BANCO DEL ESTIMADOR: %d fallas" % len(FALLAS))
    sys.exit(1)
print("BANCO DEL ESTIMADOR: todo en orden")
