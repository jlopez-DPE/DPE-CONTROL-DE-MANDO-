# -*- coding: utf-8 -*-
"""
banco_r19.py - R19, investigacion vencida (etapa 6, F2): vencida y abierta es B; se cierra sola cuando el servicio la cierra;
si desaparece sin explicacion queda «Desaparecida».

    python banco_r19.py
"""
import apoyo_reglas_recepcion as A

debe = A.Debe()

with A.Prueba(estrenadas=("R19",)) as p:
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "70", "nombre": "Auditora"}])

    def inv(i, vence, estado="abierta", auditor="70"):
        p.meter("mod.fct_rec_investigacion", [{"inv_id": i, "dif_id": "D-" + i, "rec_id": "REC-T-0001", "master_id": "1652", "almacen": "101",
                                              "estado": estado, "abierta_en": A.hace(dias=5), "vence_en": vence, "auditor_id": auditor}])
    inv("I-1", A.hace(dias=1))
    inv("I-2", A.hace(dias=-1))                   # vence mañana
    inv("I-3", A.hace(dias=2), "cerrada")         # vencida pero cerrada
    inv("I-4", A.hace(horas=1), auditor=None)
    inv("I-5", A.hace(minutos=-1))              # vence dentro de un minuto: no
    inv("I-6", A.hace(minutos=1))               # vencio hace un minuto: si
    print("  " + p.correr("R19"))
    h = {x["entidad"]: x for x in p.hallazgos("R19")}
    debe(set(h) == {"I-1", "I-4", "I-6"} and all(x["sev"] == "B" and x["tipo"] == "INVESTIGACIÓN VENCIDA" for x in h.values()),
         "las vencidas y abiertas (I-1, I-4 e I-6, que venció hace un minuto) son B; la que vence en un minuto, la de mañana y la cerrada, no")
    debe("Auditora" in h["I-1"]["detalle"] and "sin auditor" in h["I-4"]["detalle"], "el detalle dice quién la tiene (o que no la tiene nadie)")
    p.cur.execute("UPDATE mod.fct_rec_investigacion SET estado = 'cerrada', cerrada_en = ? WHERE inv_id = 'I-1'", A.hace(minutos=10))
    p.cur.execute("UPDATE mod.fct_rec_investigacion SET borrado_en_origen_ts = ? WHERE inv_id = 'I-4'", A.AHORA)
    print("  " + p.correr("R19"))
    h = {x["entidad"]: x for x in p.hallazgos("R19")}
    debe(h["I-1"]["estado"] == "Cerrada" and "se cerró en el servicio" in (h["I-1"]["resolucion"] or ""),
         "el servicio la cerró: «Cerrada», con el motivo (%s)" % h["I-1"]["resolucion"])
    debe(h["I-4"]["estado"] == "Desaparecida", "la que dejó de verse sin un cierre del servicio: «Desaparecida»")

debe.fin("R19")
