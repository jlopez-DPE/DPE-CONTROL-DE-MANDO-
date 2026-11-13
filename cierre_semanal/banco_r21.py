# -*- coding: utf-8 -*-
"""
banco_r21.py - R21, diferencia sin decidir (etapa 6, F2): persistente dos dias habiles despues es A (el borde del fin de
semana); se cierra cuando se decide.

    python banco_r21.py
"""
import datetime as dt

import apoyo_reglas_recepcion as A

debe = A.Debe()



with A.Prueba(estrenadas=("R21",)) as p:
    def dif(d, estado, creada, cant=-5.0):
        p.meter("mod.fct_rec_diferencia", [{"dif_id": d, "rec_id": "REC-T-0001", "almacen": "101", "master_id": "1652", "cantidad": cant,
                                           "rd_impacto": cant * 48.0, "estado": estado, "creada_en": creada}])
    dif("D-1", "Persistente", A.hace(dias=3))
    dif("D-2", "Persistente", A.hace(dias=1))
    dif("D-3", "Ajustada", A.hace(dias=5))
    dif("D-4", "Persistente", dt.datetime(2026, 11, 13, 15, 0))     # un viernes a las 15:00
    print("  " + p.correr("R21", ahora=dt.datetime(2026, 11, 16, 10, 0)))
    debe(not any(x["entidad"] == "D-4" for x in p.hallazgos("R21")), "la del viernes 15:00, el lunes 10:00: 19 horas hábiles, todavía no")
    print("  " + p.correr("R21", ahora=dt.datetime(2026, 11, 17, 16, 0)))
    debe(any(x["entidad"] == "D-4" for x in p.hallazgos("R21")), "el martes 16:00 ya lleva 49: sí")
    print("  " + p.correr("R21"))
    h = {x["entidad"]: x for x in p.hallazgos("R21")}
    debe(set(h) == {"D-1", "D-4"} and all(x["sev"] == "A" and x["tipo"] == "DIFERENCIA SIN DECIDIR" for x in h.values()),
         "A: las persistentes de más de dos días hábiles; no la de ayer ni la ajustada")
    debe(float(h["D-1"]["rd"]) == 240.0 and float(h["D-1"]["diferencia"]) == -5.0, "con la cantidad y su RD$")
    p.cur.execute("UPDATE mod.fct_rec_diferencia SET estado = 'En investigación', salida = 'investigacion', decidida_en = ? WHERE dif_id = 'D-1'",
                  A.hace(horas=1))
    print("  " + p.correr("R21"))
    h = {x["entidad"]: x for x in p.hallazgos("R21")}
    debe(h["D-1"]["estado"] == "Cerrada" and "investigacion" in (h["D-1"]["resolucion"] or ""), "se decidió (a investigación): «Cerrada» (%s)" % h["D-1"]["resolucion"])

A.probar_bordes(debe, "R21", lambda p, n, desde: p.meter("mod.fct_rec_diferencia", [{"dif_id": n, "rec_id": "REC-T-0001", "almacen": "101", "master_id": "1652",
              "cantidad": -5.0, "rd_impacto": -240.0, "estado": "Persistente", "creada_en": desde}]), 48)

debe.fin("R21")
