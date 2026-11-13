# -*- coding: utf-8 -*-
"""
banco_prueba_recepcion.py - Lo de prueba no es operacion (10/11/2026, antes de F3; 022 del servicio, 05 del cierre).

Las RECs del 04/11 de la base real son pruebas del piloto y daban R21 (diferencia sin decidir), R25 (camion en patio) y R04
(entrada pendiente). Con es_prueba = 1 en las vistas aud, las reglas no las juzgan; las mismas, sin la marca, si. Si el Admin
marca una REC despues de que ya tenia hallazgos, la corrida siguiente los deja «Justificada», con el motivo. Una factura
repetida del servicio no cuenta si el turno es de prueba ni si la REC que ya tenia la factura lo es (023). Si el Admin le
quita la marca (024), lo justificado renace («Reabierta») y, marcada otra vez, vuelve a «Justificada». Y el R04 de las tareas
del WMS no juzga la REC de prueba (ni «registrada antes de llegar»).

    python banco_prueba_recepcion.py
"""
import datetime as dt
import json

import apoyo_reglas_recepcion as A
import reglas_recepcion as RR

debe = A.Debe()
SIC = A.hace(minutos=30)


def como_el_cuatro(p, sufijo, prueba):
    """Lo del 04/11: una REC recibida hace 4 dias sin entrada, con una diferencia persistente, y su turno 26 horas en el patio."""
    rec = "REC-T-04%s" % sufijo
    p.meter("mod.fct_rec_recepcion", [{"rec_id": rec, "turno_id": "T-04" + sufijo, "almacen": "101", "proveedor_id": "8", "proveedor_nombre": "PLASTIFAR SA",
                                      "estado": "Recibida", "creada_en": A.hace(dias=4, horas=1), "recibida_en": A.hace(dias=4), "entrada_erp": "pendiente",
                                      "es_prueba": prueba}])
    p.meter("mod.fct_rec_linea", [{"linea_id": "L-" + rec, "rec_id": rec, "almacen": "101", "master_id": "T1652", "vino": 1, "recibido": 480.0,
                                  "es_prueba": prueba}])
    p.meter("mod.fct_rec_linea_oc", [{"linea_id": "L-" + rec, "orden_oc": "OC-1", "rec_id": rec, "master_id": "T1652", "es_prueba": prueba}])
    p.meter("mod.fct_rec_diferencia", [{"dif_id": "D-04" + sufijo, "rec_id": rec, "almacen": "101", "master_id": "T1652", "cantidad": -263.0,
                                       "rd_impacto": -263.0 * 48, "estado": "Persistente", "creada_en": A.hace(dias=4), "es_prueba": prueba}])
    p.meter("mod.fct_rec_turno", [{"turno_id": "T-04" + sufijo, "almacen": "101", "fecha": A.AHORA.date(), "numero": 5, "estado_cola": "atendido",
                                  "atencion_inicio": A.hace(horas=27), "salida": A.hace(horas=1), "proveedor_nombre": "PLASTIFAR SA", "rec_id": rec,
                                  "es_prueba": prueba}])
    return rec


def correr_todo(p):
    print("  " + p.correr("R21"))
    print("  " + p.correr("R25"))
    print("  " + p.correr_ampliacion("R04"))


def de_estas(p, sufijo):
    out = []
    for regla in ("R21", "R25", "R04"):
        out += [x for x in p.hallazgos(regla) if sufijo in (x["rec"] or "") + "|" + (x["entidad"] or "")]
    return out


print("\n-- Las RECs de prueba del 04/11 ya no dan R21, R25 ni R04 --")
with A.Prueba(estrenadas=("R21", "R25", "R04E")) as p:
    p.lote_recepcion(SIC)
    como_el_cuatro(p, "P", 1)
    como_el_cuatro(p, "X", 0)
    correr_todo(p)
    pruebas, reales = de_estas(p, "04P"), de_estas(p, "04X")
    debe(not pruebas, "las de prueba: ningún hallazgo de R21, R25 ni R04 (%d)" % len(pruebas))
    tipos = sorted({x["tipo"] for x in reales})
    debe(tipos == ["CAMIÓN EN PATIO", "DIFERENCIA SIN DECIDIR", "ENTRADA PENDIENTE"],
         "las mismas sin la marca sí: diferencia sin decidir, camión en patio y entrada pendiente (%s)" % ", ".join(tipos))
    n_entrada = p.cur.execute("SELECT COUNT(*) FROM mod.der_rec_entrada WHERE rec_id = 'REC-T-04P'").fetchone()[0]
    debe(n_entrada == 0, "la de prueba tampoco entra en mod.der_rec_entrada (lo que se reporta de las entradas)")

print("\n-- El Admin la marca después: lo que ya tenía queda «Justificada» --")
with A.Prueba(estrenadas=("R21", "R25", "R04E")) as p:
    p.lote_recepcion(SIC)
    rec = como_el_cuatro(p, "M", 0)
    correr_todo(p)
    antes = de_estas(p, "04M")
    debe(len(antes) == 3 and all(x["estado"] == "Abierta" for x in antes), "sin la marca: tres abiertos (%d)" % len(antes))
    for tabla in ("mod.fct_rec_recepcion", "mod.fct_rec_linea", "mod.fct_rec_linea_oc", "mod.fct_rec_diferencia", "mod.fct_rec_turno"):
        p.cur.execute("UPDATE %s SET es_prueba = 1 WHERE rec_id = ?" % tabla, rec)
    correr_todo(p)
    despues = de_estas(p, "04M")
    debe(len(despues) == 3 and all(x["estado"] == "Justificada" and "prueba" in (x["resolucion"] or "") for x in despues),
         "marcada la REC (y lo que cuelga de ella): los tres «Justificada» por prueba (%s)" % ", ".join(sorted({x["estado"] for x in despues})))
    ev = p.eventos(despues[0]["id"])
    debe(any(e[0] == "justifica" for e in ev), "con su evento «justifica» en la historia del hallazgo")
    correr_todo(p)
    debe(all(x["estado"] == "Justificada" for x in de_estas(p, "04M")) and len(de_estas(p, "04M")) == 3, "otra corrida: no renacen")

    # 024: el Admin quita la marca (la REC, su turno y su viaje; lo demás la sigue): el cierre la vuelve a juzgar
    for tabla in ("mod.fct_rec_recepcion", "mod.fct_rec_linea", "mod.fct_rec_linea_oc", "mod.fct_rec_diferencia", "mod.fct_rec_turno"):
        p.cur.execute("UPDATE %s SET es_prueba = 0 WHERE rec_id = ?" % tabla, rec)
    correr_todo(p)
    renacen = de_estas(p, "04M")
    debe(len(renacen) == 3 and all(x["estado"] == "Reabierta" for x in renacen),
         "desmarcada, los tres renacen: «Reabierta» (%s)" % ", ".join(sorted({x["estado"] for x in renacen})))
    ev = p.eventos(renacen[0]["id"])
    debe([e[0] for e in ev][-2:] == ["justifica", "reabre"], "su historia: nace, justifica, reabre (%s)" % [e[0] for e in ev])
    # y se vuelve a marcar
    for tabla in ("mod.fct_rec_recepcion", "mod.fct_rec_linea", "mod.fct_rec_linea_oc", "mod.fct_rec_diferencia", "mod.fct_rec_turno"):
        p.cur.execute("UPDATE %s SET es_prueba = 1 WHERE rec_id = ?" % tabla, rec)
    correr_todo(p)
    otra = de_estas(p, "04M")
    debe(len(otra) == 3 and all(x["estado"] == "Justificada" for x in otra), "marcada otra vez: «Justificada» otra vez, sin duplicarse")

print("\n-- La factura repetida del servicio no cuenta las RECs de prueba (023) --")
with A.Prueba(estrenadas=("R16",)) as p:
    p.cur.execute("DELETE FROM stg.erp_recepcion")
    p.meter("mod.fct_rec_recepcion", [{"rec_id": "REC-T-VIEJA", "almacen": "101", "estado": "Recibida", "creada_en": A.hace(dias=6), "es_prueba": 1}])
    p.meter("mod.fct_rec_turno", [{"turno_id": "T-REAL", "almacen": "101", "fecha": A.AHORA.date(), "numero": 1, "estado_cola": "atencion", "es_prueba": 0}])
    p.meter("mod.fct_rec_turno", [{"turno_id": "T-PRUEBA", "almacen": "101", "fecha": A.AHORA.date(), "numero": 2, "estado_cola": "atencion", "es_prueba": 1}])
    for n, turno, prueba in ((1, "T-REAL", 0), (2, "T-PRUEBA", 1)):
        p.meter("mod.fct_rec_movimiento", [{"mov_id": n, "ts": A.hace(horas=1), "entidad": "turno", "entidad_id": turno, "accion": "factura_repetida",
                                           "a_estado": "REC-T-VIEJA", "actor_id": "7", "es_prueba": prueba,
                                           "datos": json.dumps({"factura": "F-1", "proveedor_nombre": "PLASTIFAR SA", "almacen": "101"})}])
    p.meter("mod.fct_rec_recepcion", [{"rec_id": "REC-T-REAL", "almacen": "101", "estado": "Recibida", "creada_en": A.hace(dias=3), "es_prueba": 0}])
    p.meter("mod.fct_rec_movimiento", [{"mov_id": 3, "ts": A.hace(horas=1), "entidad": "turno", "entidad_id": "T-REAL", "accion": "factura_repetida",
                                       "a_estado": "REC-T-REAL", "actor_id": "7", "es_prueba": 0,
                                       "datos": json.dumps({"factura": "F-2", "proveedor_nombre": "PLASTIFAR SA", "almacen": "101"})}])
    print("  " + p.correr("R16"))
    h = {(x["entidad"], x["rec"]): x for x in p.hallazgos("R16")}
    debe(set(h) == {("T-REAL", "REC-T-REAL")},
         "solo el intento contra una REC de verdad es caso; contra una REC de prueba, o desde un turno de prueba, no (%s)" % sorted(h))
    p.cur.execute("UPDATE mod.fct_rec_recepcion SET es_prueba = 1 WHERE rec_id = 'REC-T-REAL'")
    print("  " + p.correr("R16"))
    debe(p.hallazgos("R16")[0]["estado"] == "Justificada", "si la REC que ya tenía la factura pasa a prueba, el caso queda «Justificada»")

print("\n-- El R04 de las tareas del WMS no juzga la REC de prueba --")
with A.Prueba() as p:
    p.meter("mod.fct_rec_recepcion", [{"rec_id": "REC-T-WMS", "almacen": "101", "estado": "Recibida", "creada_en": A.hace(dias=2), "es_prueba": 1}])
    de_prueba = {r[0] for r in p.cur.execute("SELECT rec_id FROM mod.fct_rec_recepcion WHERE es_prueba = 1").fetchall()}
    debe("REC-T-WMS" in de_prueba, "reglas.r04 lee la marca de mod.fct_rec_recepcion (la tarea con ese id se salta)")
    debe(RR.es_de_prueba(p.cur, "REC-T-WMS", None) and not RR.es_de_prueba(p.cur, "REC-T-OTRA", None)
         and RR.es_de_prueba(p.cur, "REC-T-WMS", "T-X", "FACTURA REPETIDA EN EL SERVICIO"),
         "es_de_prueba: por la REC, también en la factura repetida del servicio (023)")

debe.fin("prueba de recepción")
