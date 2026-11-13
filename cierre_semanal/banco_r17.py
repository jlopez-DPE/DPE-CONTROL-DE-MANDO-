# -*- coding: utf-8 -*-
"""
banco_r17.py - R17, conteo corregido despues de ver lo esperado (etapa 6, F2): uno por REC, con las lineas y el motivo.

    python banco_r17.py
"""
import apoyo_reglas_recepcion as A

debe = A.Debe()

with A.Prueba(estrenadas=("R17",)) as p:
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "7", "nombre": "Pedro"}])

    def version(vid, rec, linea, master, v, origen, motivo=None, nota=None):
        p.meter("mod.fct_rec_correccion", [{"version_id": vid, "rec_id": rec, "almacen": "101", "linea_id": linea, "master_id": master, "version": v,
                                           "origen": origen, "recibido": 480.0, "por": "7", "en": A.hace(dias=1, horas=v), "motivo": motivo, "nota": nota}])
    version(1, "REC-T-0001", "L-1", "1652", 1, "original")
    version(2, "REC-T-0001", "L-1", "1652", 2, "correccion", "teclear")
    version(3, "REC-T-0001", "L-2", "1248", 1, "original")
    version(4, "REC-T-0001", "L-2", "1248", 2, "correccion", "otro", "contó dos veces la tarima")
    version(5, "REC-T-0002", "L-3", "5000", 1, "original")       # se reabrió y no se corrigió: no es caso
    print("  " + p.correr("R17"))
    h = p.hallazgos("R17")
    debe(len(h) == 1 and h[0]["rec"] == "REC-T-0001" and h[0]["sev"] == "B" and h[0]["tipo"] == "CONTEO CORREGIDO" and not h[0]["heredado"],
         "uno por REC: la REC-T-0001 con dos líneas corregidas es un caso B; la REC-T-0002, sin corrección, no")
    d = h[0]["detalle"] if h else ""
    debe("2 líneas" in d and "1248" in d and "1652" in d and "teclear" in d and "contó dos veces la tarima" in d and "Pedro" in d,
         "el detalle trae las líneas, los motivos (con la nota de «otro») y quién: %s" % d[:110])
    print("  " + p.correr("R17"))
    debe(len(p.hallazgos("R17")) == 1 and p.hallazgos("R17")[0]["estado"] == "Abierta", "es un hecho: sigue abierto en la otra corrida, sin duplicar (se revisa en F3)")

debe.fin("R17")
