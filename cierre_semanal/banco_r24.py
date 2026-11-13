# -*- coding: utf-8 -*-
"""
banco_r24.py - R24, el chofer se nego a firmar (etapa 6, F2): A; el detalle dice si el testigo ya confirmo.

    python banco_r24.py
"""
import apoyo_reglas_recepcion as A

debe = A.Debe()

with A.Prueba(estrenadas=("R24",)) as p:
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "9", "nombre": "Otto"}])

    def rec(r, sin_firma, testigo=None, confirmado=None):
        p.meter("mod.fct_rec_recepcion", [{"rec_id": r, "almacen": "101", "estado": "Recibida", "creada_en": A.hace(dias=1), "recibida_en": A.hace(horas=20),
                                          "entrega_sin_firma": sin_firma, "entrega_testigo_id": testigo, "entrega_testigo_confirmado_en": confirmado,
                                          "proveedor_nombre": "PLASTIFAR SA"}])
    rec("REC-T-0001", 1, "9", A.hace(horas=19))
    rec("REC-T-0002", 1, "9", None)
    rec("REC-T-0003", 0)
    print("  " + p.correr("R24"))
    h = {x["rec"]: x for x in p.hallazgos("R24")}
    debe(set(h) == {"REC-T-0001", "REC-T-0002"} and all(x["sev"] == "A" and x["tipo"] == "CHOFER SE NEGÓ A FIRMAR" for x in h.values()),
         "A: las dos sin firma; la firmada, no")
    debe("Otto, confirmó" in h["REC-T-0001"]["detalle"] and "todavía no confirma" in h["REC-T-0002"]["detalle"],
         "el detalle dice si el testigo ya confirmó (%s | %s)" % (h["REC-T-0001"]["detalle"][-45:], h["REC-T-0002"]["detalle"][-40:]))
    p.cur.execute("UPDATE mod.fct_rec_recepcion SET entrega_testigo_confirmado_en = ? WHERE rec_id = 'REC-T-0002'", A.hace(minutos=5))
    print("  " + p.correr("R24"))
    h = {x["rec"]: x for x in p.hallazgos("R24")}
    debe(len(h) == 2 and all(x["estado"] == "Abierta" for x in h.values()),
         "que el testigo confirme no lo cierra: es un hecho y queda abierto hasta [Revisado] (F3)")

debe.fin("R24")
