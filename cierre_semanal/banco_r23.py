# -*- coding: utf-8 -*-
"""
banco_r23.py - R23, confirmo quien conto (etapa 6, F2): A con el motivo; la linea base del dia uno; un caso nuevo cuenta.

    python banco_r23.py
"""
import apoyo_reglas_recepcion as A

debe = A.Debe()

with A.Prueba() as p:
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "7", "nombre": "Pedro"}, {"usuario_id": "8", "nombre": "Ana"}])

    def rec(r, delegado, recibida_por, motivo):
        p.meter("mod.fct_rec_recepcion", [{"rec_id": r, "almacen": "101", "estado": "Recibida", "creada_en": A.hace(dias=1), "recibida_en": A.hace(horas=20),
                                          "recibida_por": recibida_por, "confirmar_delegado_a": delegado, "confirmar_delegado_en": A.hace(horas=21),
                                          "confirmar_delegado_motivo": motivo, "proveedor_nombre": "PLASTIFAR SA"}])
    rec("REC-T-0001", "8", "8", "ausentes")
    rec("REC-T-0002", "8", "7", "sin_respuesta")       # se delegó, pero al final confirmó el encargado: no es caso
    rec("REC-T-0003", None, "7", None)
    print("  " + p.correr("R23"))
    h = p.hallazgos("R23")
    debe(len(h) == 1 and h[0]["rec"] == "REC-T-0001" and h[0]["sev"] == "A" and h[0]["heredado"],
         "el día uno: la REC-T-0001 (Ana contó y confirmó) nace heredada; la que confirmó el encargado y la normal, no son caso")
    debe(h and "Ana" in h[0]["detalle"] and "ausentes" in h[0]["detalle"], "el detalle dice quién y por qué: %s" % (h[0]["detalle"] if h else ""))
    rec("REC-T-0004", "8", "8", "sin_respuesta")
    print("  " + p.correr("R23"))
    nuevo = [x for x in p.hallazgos("R23") if x["rec"] == "REC-T-0004"]
    debe(nuevo and not nuevo[0]["heredado"] and "ningún encargado confirmó a tiempo" in nuevo[0]["detalle"],
         "después de la línea base, la REC-T-0004 cuenta, con «ningún encargado confirmó a tiempo»")
    debe(p.semana() == "Con excepciones", "una observación nueva: la semana queda «Con excepciones» (%s)" % p.semana())
    print("  " + p.correr("R23"))
    debe(all(x["estado"] == "Abierta" for x in p.hallazgos("R23")) and len(p.hallazgos("R23")) == 2,
         "es un hecho: sigue abierto en la otra corrida, sin duplicar (se revisa con [Revisado], F3)")

debe.fin("R23")
