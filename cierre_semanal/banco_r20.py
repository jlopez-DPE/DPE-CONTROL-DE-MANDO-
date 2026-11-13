# -*- coding: utf-8 -*-
"""
banco_r20.py - R20, ajuste sin referencia del SIC (etapa 6, F2): aprobado (o propuesto sin gerencia) y sin referencia un dia
habil despues es B; se cierra cuando llega la referencia o se rechaza.

    python banco_r20.py
"""
import datetime as dt

import apoyo_reglas_recepcion as A

debe = A.Debe()



with A.Prueba(estrenadas=("R20",)) as p:
    def ajuste(a, estado, req, aprobado=None, propuesto=None, ref=None, monto=1500.0):
        p.meter("mod.fct_rec_ajuste", [{"ajuste_id": a, "dif_id": "D-" + a, "rec_id": "REC-T-0001", "master_id": "1652", "almacen": "101",
                                       "cantidad": -5.0, "rd_monto": monto, "requiere_gerencia": req, "estado": estado,
                                       "propuesto_en": propuesto or A.hace(dias=3), "aprobado_en": aprobado, "referencia_sic": ref}])
    ajuste("A-1", "aprobado", 1, aprobado=A.hace(dias=2))
    ajuste("A-2", "aprobado", 1, aprobado=A.hace(horas=2))          # aprobado hace 2 horas: en plazo
    ajuste("A-3", "propuesto", 0, propuesto=A.hace(dias=3))         # sin gerencia: cuenta desde que se propuso
    ajuste("A-4", "propuesto", 1, propuesto=A.hace(dias=3))         # con gerencia y sin aprobar: es la R22
    ajuste("A-5", "registrado", 1, aprobado=A.hace(dias=3), ref="4455")
    # aprobado el viernes a las 16:00: el lunes a las 10:00 lleva 18 horas hábiles (el fin de semana no cuenta)
    ajuste("A-6", "aprobado", 1, aprobado=dt.datetime(2026, 11, 13, 16, 0))
    print("  " + p.correr("R20", ahora=dt.datetime(2026, 11, 16, 10, 0)))
    debe(not any(x["entidad"] == "A-6" for x in p.hallazgos("R20")), "aprobado el viernes 16:00, el lunes 10:00 lleva 18 horas hábiles: todavía no")
    print("  " + p.correr("R20"))
    h = {x["entidad"]: x for x in p.hallazgos("R20")}
    debe(set(h) == {"A-1", "A-3", "A-6"} and all(x["sev"] == "B" for x in h.values()),
         "B: el aprobado hace dos días, el propuesto sin gerencia y el del viernes (el viernes siguiente); no el de hace 2 horas, el de gerencia ni el registrado")
    debe(h["A-1"]["rd"] is not None and float(h["A-1"]["rd"]) == 1500.0, "con su monto (RD$ 1,500)")
    p.cur.execute("UPDATE mod.fct_rec_ajuste SET referencia_sic = 'AJ-778', estado = 'registrado' WHERE ajuste_id = 'A-1'")
    p.cur.execute("UPDATE mod.fct_rec_ajuste SET estado = 'rechazado', rechazado_en = ? WHERE ajuste_id = 'A-3'", A.hace(horas=1))
    print("  " + p.correr("R20"))
    h = {x["entidad"]: x for x in p.hallazgos("R20")}
    debe(h["A-1"]["estado"] == "Cerrada" and "AJ-778" in (h["A-1"]["resolucion"] or ""), "llegó la referencia: «Cerrada» (%s)" % h["A-1"]["resolucion"])
    debe(h["A-3"]["estado"] == "Cerrada" and "rechazó" in (h["A-3"]["resolucion"] or ""), "se rechazó: «Cerrada»")
    debe(h["A-6"]["estado"] == "Abierta", "el que sigue sin referencia, abierto")

A.probar_bordes(debe, "R20", lambda p, n, desde: p.meter("mod.fct_rec_ajuste", [{"ajuste_id": n, "rec_id": "REC-T-0001", "master_id": "1652", "almacen": "101",
              "cantidad": -5.0, "requiere_gerencia": 1, "estado": "aprobado", "propuesto_en": desde, "aprobado_en": desde}]), 24)

debe.fin("R20")
