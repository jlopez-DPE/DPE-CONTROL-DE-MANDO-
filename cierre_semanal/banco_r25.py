# -*- coding: utf-8 -*-
"""
banco_r25.py - R25, camion en patio (etapa 6, F2): mas de 2 horas entre la atencion y la salida, o sin salida, es A.

    python banco_r25.py
"""
import apoyo_reglas_recepcion as A

debe = A.Debe()

with A.Prueba(estrenadas=("R25",)) as p:
    def turno(t, estado, inicio, salida, numero):
        p.meter("mod.fct_rec_turno", [{"turno_id": t, "almacen": "101", "fecha": A.AHORA.date(), "numero": numero, "estado_cola": estado,
                                      "atencion_inicio": inicio, "salida": salida, "proveedor_nombre": "PLASTIFAR SA", "rec_id": "REC-" + t}])
    turno("T-1", "atendido", A.hace(horas=3), A.hace(minutos=30), 1)      # 2.5 horas
    turno("T-2", "atendido", A.hace(horas=1), A.AHORA, 2)                 # 1 hora
    turno("T-3", "atencion", A.hace(horas=4), None, 3)                    # sin salida desde hace 4 horas
    turno("T-4", "espera", None, None, 4)
    turno("T-5", "atendido", A.hace(horas=2), A.AHORA, 5)                 # exactamente 2 horas: no pasa
    print("  " + p.correr("R25"))
    h = {x["entidad"]: x for x in p.hallazgos("R25")}
    debe(set(h) == {"T-1", "T-3"} and all(x["sev"] == "A" and x["tipo"] == "CAMIÓN EN PATIO" for x in h.values()),
         "A: el de 2.5 horas y el que sigue sin salida; no el de 1 hora, el que espera ni el de 2 horas exactas")
    debe("2.5 horas" in h["T-1"]["detalle"] and "no tiene salida" in h["T-3"]["detalle"], "el detalle dice cuánto y si tiene salida")

debe.fin("R25")
