# -*- coding: utf-8 -*-
"""
banco_citas.py - Las citas por proveedor (C1, 28/10/2026), reglas puras: los parámetros desde el historial del ERP
(día habitual, franja horaria, plazo real), las franjas del día, la agenda con sus estados por los turnos del QR
(esperado, llegó, fuera de su franja, en atención, salió, no vino, sin cita), la carga de cada franja y «mañana».

    turnos\\.venv\\Scripts\\python turnos\\banco_citas.py
"""
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import citas as C  # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


HOY = date(2026, 10, 28)                                      # miércoles
LUNES, MARTES, VIERNES = date(2026, 10, 26), date(2026, 10, 27), date(2026, 10, 23)


def rec(n, nombre, alm, fecha, hora, orden=None, pid=8, estado="Completa", creada_otro_dia=False):
    f = date.fromisoformat(fecha)
    m = datetime.combine(f + (timedelta(days=3) if creada_otro_dia else timedelta()), time(int(hora), int((hora % 1) * 60)))
    return {"RecepcionID": n, "Fecha": datetime.combine(f, time()), "MODIFICADO": m, "OrdenID": orden, "ProveedorID": pid, "Nombre": nombre, "SucursalID": alm, "Estado": estado}


print("1. Los parámetros desde el historial: día habitual, franja y plazo real")
recs, ocs = [], []
# PLASTIFAR en el 101: 40 semanas seguidas los viernes a las 14:00 y 10 martes a las 11:30; sus OC se hacen el mismo día
for i in range(40):
    f = VIERNES - timedelta(weeks=i)
    recs.append(rec(1000 + i, "PLASTIFAR SA", 101, f.isoformat(), 14.0, orden=5000 + i))
    ocs.append({"OrdenID": 5000 + i, "Fecha": f, "ProveedorID": 8, "Nombre": "PLASTIFAR SA", "SucursalID": 101, "Estado": "Completa"})
for i in range(10):
    f = MARTES - timedelta(weeks=i)
    recs.append(rec(2000 + i, "PLASTIFAR SA", 101, f.isoformat(), 11.5))
# FUNDAS RODRIGUEZ: lunes, con la OC 11 días antes (plazo real); solo 6 entradas
for i in range(6):
    f = LUNES - timedelta(weeks=2 * i)
    recs.append(rec(3000 + i, "FUNDAS RODRIGUEZ", 101, f.isoformat(), 15.5, orden=6000 + i, pid=30))
    ocs.append({"OrdenID": 6000 + i, "Fecha": f - timedelta(days=11), "ProveedorID": 30, "Nombre": "FUNDAS RODRIGUEZ", "SucursalID": 101, "Estado": "Completa"})
# un proveedor con 3 entradas (muestra insuficiente), Optimar (fuera) y una recepción creada otro día (sin hora válida)
for i in range(3):
    recs.append(rec(4000 + i, "NUEVO SRL", 101, (HOY - timedelta(weeks=i)).isoformat(), 9.0, pid=99))
recs.append(rec(5000, "OPTIMAR IMPORTACIONES SRL", 101, HOY.isoformat(), 10.0, pid=2))
recs.append(rec(5001, "PLASTIFAR SA", 202, (HOY - timedelta(days=3)).isoformat(), 9.0, creada_otro_dia=True))
recs.append(rec(5002, "PLASTIFAR SA", 101, (HOY - timedelta(weeks=60)).isoformat(), 8.0))          # fuera de la ventana
param = C.parametros_desde(ocs, recs, HOY)
pl = param["por_proveedor"]["PLASTIFAR SA"]["almacenes"]["101"]
debe(param["generado"] == "2026-10-28" and param["reglas"]["franja_horas"] == 2 and param["reglas"]["frecuencia_habitual"] == 0.33, "citas.json trae la fecha y las reglas (franjas de 2 h, habitual = 1 de cada 3 semanas)")
debe(pl["entradas"] == 50 and pl["dias"]["vie"] == round(40 / 52, 2) and pl["dias"]["mar"] == round(10 / 52, 2) and pl["habituales"] == ["vie"],
     "PLASTIFAR 101: 50 entradas; viernes 40 de 52 semanas (habitual), martes 10 de 52 (no llega a 1 de cada 3)")
debe(pl["hora_p25"] == 14.0 and pl["hora_mediana"] == 14.0 and pl["hora_p75"] == 14.0 and pl["con_hora"] == 50, "su franja: la hora a la que se crea la recepción (14:00)")
debe(param["por_proveedor"]["PLASTIFAR SA"]["plazo"] == {"n": 40, "mediana": 0.0, "P25": 0.0, "P75": 0.0, "P90": 0.0, "con_plazo": False}, "PLASTIFAR: la OC se hace el mismo día, sin plazo real")
fr = param["por_proveedor"]["FUNDAS RODRIGUEZ"]
debe(fr["plazo"]["mediana"] == 11.0 and fr["plazo"]["con_plazo"] is True and fr["almacenes"]["101"]["habituales"] == ["lun"] and fr["almacenes"]["101"]["dias"]["lun"] == round(6 / 52, 2) or fr["almacenes"]["101"]["habituales"] == [],
     "FUNDAS RODRIGUEZ: plazo real de 11 días (con 6 OC alcanza la muestra); lunes 6 de 52 semanas no es habitual")
debe(fr["almacenes"]["101"]["habituales"] == [], "  (el lunes no llega a 1 de cada 3 semanas: no es habitual)")
debe(param["por_proveedor"]["NUEVO SRL"]["almacenes"]["101"]["habituales"] == [] and param["por_proveedor"]["NUEVO SRL"]["almacenes"]["101"]["entradas"] == 3, "con 3 entradas no hay día habitual (muestra mínima 5)")
debe("OPTIMAR IMPORTACIONES SRL" not in param["por_proveedor"], "Optimar queda fuera")
p202 = param["por_proveedor"]["PLASTIFAR SA"]["almacenes"]["202"]
debe(p202["entradas"] == 1 and p202["con_hora"] == 0 and p202["hora_mediana"] is None, "una recepción creada otro día cuenta como entrada pero no da hora")
debe(pl["entradas"] == 50, "lo de hace más de 52 semanas no cuenta")

print("\n2. Las franjas del día")
fr_ = C.franjas_de(time(10, 0), time(17, 0))
debe([f[2] for f in fr_] == ["10:00–12:00", "12:00–14:00", "14:00–16:00", "16:00–17:00", "después de las 17:00"], "de 10 a 17 en tramos de 2 horas, la última corta, y «después de las 17:00» (%s)" % [f[2] for f in fr_])
debe(C._franja_de_hora(fr_, 14.0) == 2 and C._franja_de_hora(fr_, 15.99) == 2 and C._franja_de_hora(fr_, 16.5) == 3 and C._franja_de_hora(fr_, 18.0) == 4 and C._franja_de_hora(fr_, 9.0) == 0,
     "cada hora cae en su franja; antes de abrir, en la primera; después del cierre, en la última")

print("\n3. La agenda de hoy: esperados, estados por el turno del QR, carga, sin cita, no vino")
horario = {"almacen": "101", "apertura": time(10, 0), "cierre": time(17, 0), "capacidad": 1}
viernes = date(2026, 10, 30)
wms = [{"nombre": "PLASTIFAR SA", "esperadas": [{"orden": "10102400", "dias": 0, "productos": [{"nombre": "VASO 7", "cantidad": 80, "umb": "CAJA"}], "mas": 2}]},
       {"nombre": "FUNDAS RODRIGUEZ", "esperadas": [{"orden": "10102390", "dias": 11, "productos": [{"nombre": "FUNDA 30x40", "cantidad": 50, "umb": "PAQ"}], "mas": 0}]},
       {"nombre": "COMERCIAL MIDA", "esperadas": [{"orden": "10102401", "dias": 1, "productos": [], "mas": 0}]}]
a = C.agenda(viernes, datetime(2026, 10, 30, 9, 0), horario, param, wms, [], [], duracion_min=45)
fr3 = a["franjas"][2]
debe(a["dia"] == "viernes" and len(a["franjas"]) == 5 and [x["proveedor"] for x in fr3["esperados"]] == ["FUNDAS RODRIGUEZ", "PLASTIFAR SA"],
     "el viernes a las 9: en la franja 14–16 se esperan FUNDAS (por OC: la OC tiene 11 días, su plazo) y PLASTIFAR (habitual); MIDA no (sin historial)")
pla = [x for x in fr3["esperados"] if x["proveedor"] == "PLASTIFAR SA"][0]
fun = [x for x in fr3["esperados"] if x["proveedor"] == "FUNDAS RODRIGUEZ"][0]
debe(pla["origen"] == "habitual" and pla["estado"] == "esperado" and pla["productos"][0]["nombre"] == "VASO 7" and pla["mas"] == 2 and pla["orden"] == "10102400",
     "PLASTIFAR: habitual, esperado, con la mercancía de su OC abierta (+2 productos)")
debe(fun["origen"] == "por_oc" and fun["orden"] == "10102390" and fun["dias"] == 11 and fun["plazo"] == 11.0, "FUNDAS: por OC, con la orden y su edad")
debe(fr3["camiones"] == 2 and fr3["capacidad"] == 2 and fr3["llena"] is False and a["franjas"][0]["capacidad"] == 2, "la carga: 2 camiones en 2 horas con turnos de 45 min caben (capacidad 2)")
debe(a["franjas"][0]["actual"] is False and all(x["estado"] == "esperado" for f in a["franjas"] for x in f["esperados"]), "a las 9 ninguna franja está en curso y nadie ha dejado de venir")
# PLASTIFAR llega a las 14:12 y queda en espera; MIDA llega sin cita a las 10:30 y está en atención; FUNDAS no viene
turnos = [{"numero": 3, "proveedor_nombre": "PLASTIFAR SA", "estado_cola": "espera", "llegada": "2026-10-30T14:12:00-04:00"},
          {"numero": 1, "proveedor_nombre": "COMERCIAL MIDA", "estado_cola": "atencion", "llegada": "2026-10-30T10:30:00-04:00"},
          {"numero": 2, "proveedor_nombre": "", "empresa_texto": "", "estado_cola": "cancelado", "llegada": "2026-10-30T10:40:00-04:00"}]
a = C.agenda(viernes, datetime(2026, 10, 30, 16, 30), horario, param, wms, [], turnos, duracion_min=45)
fr3 = a["franjas"][2]
pla = [x for x in fr3["esperados"] if x["proveedor"] == "PLASTIFAR SA"][0]
fun = [x for x in fr3["esperados"] if x["proveedor"] == "FUNDAS RODRIGUEZ"][0]
debe(pla["estado"] == "llego" and pla["hora_llegada"] == "14:12" and pla["numero"] == 3 and pla["fuera_de_franja"] is False, "PLASTIFAR llegó a las 14:12, dentro de su franja, turno 3")
debe(fun["estado"] == "no_vino", "a las 16:30 la franja 14–16 cerró y FUNDAS no vino")
mida = [x for x in a["franjas"][0]["esperados"] if x["proveedor"] == "COMERCIAL MIDA"]
debe(mida and mida[0]["origen"] == "sin_cita" and mida[0]["estado"] == "en_atencion" and mida[0]["hora_llegada"] == "10:30", "MIDA llegó sin cita a las 10:30 y está en atención, en la franja 10–12")
debe(a["sin_cita"] == 1 and a["no_vinieron"] == 1 and a["esperados"] == 2 and a["franjas"][3]["actual"] is True, "los totales: 2 esperados, 1 sin cita, 1 no vino; la franja en curso es 16–17")
debe(not any(x["proveedor"] == "sin proveedor" for f in a["franjas"] for x in f["esperados"]), "un turno cancelado no aparece")
# PLASTIFAR llega a las 10:40: fuera de su franja, y se muestra en la franja en que llegó
turnos2 = [{"numero": 4, "proveedor_nombre": "Plastifar  SA", "estado_cola": "atendido", "llegada": "2026-10-30T10:40:00-04:00", "salida": "2026-10-30T11:30:00-04:00"}]
a = C.agenda(viernes, datetime(2026, 10, 30, 12, 0), horario, param, wms, [], turnos2, duracion_min=45)
pla = [x for f in a["franjas"] for x in f["esperados"] if x["proveedor"] == "PLASTIFAR SA"][0]
debe(pla["fuera_de_franja"] is True and pla["franja"] == 0 and pla["estado"] == "salio" and a["franjas"][2]["camiones"] == 1, "PLASTIFAR llegó a las 10:40 (el nombre con dos espacios casa igual): fuera de su franja, salió, y se muestra en 10–12")
# una cita acordada manda sobre el historial
acordada = [{"proveedor": "PLASTIFAR SA", "almacen": "101", "fecha": "2026-10-30", "hora": 10.5, "franja": "10–12", "nota": "confirmó el chofer"}]
a = C.agenda(viernes, datetime(2026, 10, 30, 9, 0), horario, param, wms, acordada, [], duracion_min=45)
pla = [x for f in a["franjas"] for x in f["esperados"] if x["proveedor"] == "PLASTIFAR SA"][0]
debe(pla["origen"] == "acordada" and pla["franja"] == 0 and pla["productos"] and pla["nota"] == "confirmó el chofer", "una cita acordada (C2) manda sobre el patrón: PLASTIFAR en 10–12 con su mercancía")
# sin duraciones no hay capacidad; sin parámetros no hay esperados, pero los turnos sí salen
a = C.agenda(viernes, datetime(2026, 10, 30, 12, 0), horario, {}, wms, [], turnos, None)
debe(all(f["capacidad"] is None and f["llena"] is False for f in a["franjas"]) and a["esperados"] == 0 and a["sin_cita"] == 2, "sin citas.json ni duraciones: franjas sin capacidad y todos los turnos como sin cita")
# el lunes, PLASTIFAR no es habitual; la agenda del martes con sus 10 entradas tampoco (1 de cada 5 semanas)
a = C.agenda(MARTES, datetime(2026, 10, 27, 9, 0), horario, param, wms, [], [], 45)
nombres = [x["proveedor"] for f in a["franjas"] for x in f["esperados"]]
debe(nombres == ["FUNDAS RODRIGUEZ"], "el martes PLASTIFAR no está (1 de cada 5 semanas no es habitual); FUNDAS sí, porque su OC tiene 11 días (%s)" % nombres)

print("\n4. Mañana")
m = C.manana(viernes, param, wms, [], "101")
debe(m["dia"] == "viernes" and [x["proveedor"] for x in m["esperados"]] == ["FUNDAS RODRIGUEZ", "PLASTIFAR SA"] and m["esperados"][1]["hora"] == "14:00" and m["esperados"][1]["franja"] == "14:00–14:00",
     "mañana (viernes): FUNDAS por OC y PLASTIFAR habitual a las 14:00")

print("\n5. debe_regenerar")
import json, tempfile  # noqa: E402
carpeta = Path(tempfile.mkdtemp(prefix="citas_"))
debe(C.debe_regenerar(carpeta, HOY), "sin citas.json toca regenerar")
(carpeta / "citas.json").write_text(json.dumps({"generado": "2026-10-26"}), encoding="utf-8")
debe(not C.debe_regenerar(carpeta, HOY) and C.debe_regenerar(carpeta, HOY + timedelta(days=8)), "con uno de 2 días no; con uno de 10 días sí")


class SICFalso:
    dpe = "dbSICdPlasticosEdison2020"

    def consultar(self, sql, nombre=""):
        return ocs if "TsupOrdenesCompras oc" in sql else recs


param2 = C.regenerar(SICFalso(), carpeta, HOY)
debe((carpeta / "citas.json").exists() and (carpeta / "citas.anterior.json").exists() and param2["por_proveedor"]["PLASTIFAR SA"]["almacenes"]["101"]["habituales"] == ["vie"],
     "regenerar escribe citas.json y guarda el anterior")

print()
if fallas:
    print("BANCO DE CITAS: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE CITAS: todo en orden")
