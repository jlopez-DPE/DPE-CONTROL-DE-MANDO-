# -*- coding: utf-8 -*-
"""
banco_r22.py - R22, ajuste sin aprobar (etapa 6, F2): con gerencia y propuesto dos dias habiles despues es A; se cierra
cuando se aprueba.

    python banco_r22.py
"""
import apoyo_reglas_recepcion as A

debe = A.Debe()



with A.Prueba(estrenadas=("R22",)) as p:
    def ajuste(a, estado, req, propuesto):
        p.meter("mod.fct_rec_ajuste", [{"ajuste_id": a, "rec_id": "REC-T-0001", "master_id": "1652", "almacen": "101", "cantidad": -120.0,
                                       "rd_monto": 5800.0, "requiere_gerencia": req, "estado": estado, "propuesto_en": propuesto}])
    ajuste("A-1", "propuesto", 1, A.hace(dias=3))
    ajuste("A-2", "propuesto", 1, A.hace(dias=1))
    ajuste("A-3", "propuesto", 0, A.hace(dias=3))      # sin gerencia: no espera aprobación (es la R20)
    print("  " + p.correr("R22"))
    h = {x["entidad"]: x for x in p.hallazgos("R22")}
    debe(set(h) == {"A-1"} and h["A-1"]["sev"] == "A" and h["A-1"]["tipo"] == "AJUSTE SIN APROBAR" and float(h["A-1"]["rd"]) == 5800.0,
         "A: el de gerencia propuesto hace tres días, con su monto; no el de ayer ni el que no necesita gerencia")
    p.cur.execute("UPDATE mod.fct_rec_ajuste SET estado = 'aprobado', aprobado_en = ? WHERE ajuste_id = 'A-1'", A.hace(horas=2))
    print("  " + p.correr("R22"))
    h = {x["entidad"]: x for x in p.hallazgos("R22")}
    debe(h["A-1"]["estado"] == "Cerrada" and "se aprobó" in (h["A-1"]["resolucion"] or ""), "se aprobó: «Cerrada» (%s)" % h["A-1"]["resolucion"])

A.probar_bordes(debe, "R22", lambda p, n, desde: p.meter("mod.fct_rec_ajuste", [{"ajuste_id": n, "rec_id": "REC-T-0001", "master_id": "1652", "almacen": "101",
              "cantidad": -120.0, "rd_monto": 5800.0, "requiere_gerencia": 1, "estado": "propuesto", "propuesto_en": desde}]), 48)

debe.fin("R22")
