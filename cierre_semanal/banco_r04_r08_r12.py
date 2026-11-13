# -*- coding: utf-8 -*-
"""
banco_r04_r08_r12.py - Lo que la etapa 6 (F2) agrega a R04, R08 y R12 para la recepcion del servicio.

  R04  ENTRADA DISTINTA DE LO RECIBIDO (B): la entrada ligada no existe, es de otro proveedor, de otra OC o de otras cantidades
       (al master, media unidad). ENTRADA PENDIENTE (A) a las 48 horas habiles y ENTRADA PENDIENTE, VENCIDA (B) a las 120, sin
       juzgar lo recibido despues de la ultima lectura del SIC (la guarda de fuentes de distinta edad). La entrada que el SIC
       tiene con la REC en su referencia cuenta aunque el servicio no la ligue. Se cierra cuando el servicio la liga y cuadra.
       Lo que R04 tenia abierto de esas tareas del WMS pasa a esta regla. Su propia linea base (R04E).
  R08  NEGATIVO AL CONTAR (A): la existencia del SIC era negativa al empezar el conteo.
  R12  REFERENCIA QUE NO EXISTE (B): no hay ajuste con ese numero, o es de otro almacen, de otro producto o de otra cantidad;
       se cierra cuando ya cuadra; no juzga la referencia dada despues de la ultima lectura del SIC.

    python banco_r04_r08_r12.py
"""
import datetime as dt

import apoyo_reglas_recepcion as A
import reglas as R
import reglas_recepcion as RR

debe = A.Debe()
SIC = A.hace(minutos=30)          # la ultima lectura del SIC del cierre: el viernes a las 14:30

print("\n-- juzgar_referencia (funcion pura) --")
aj = {"cantidad": -100.0, "master": "T1652", "almacen": 101}
debe(RR.juzgar_referencia(aj, [(102, "T1652", -101.5)], 2) is None, "el 102 es el mismo edificio que el 101, y 1.5 de 100 cabe en el 2 %")
debe("otra cantidad" in RR.juzgar_referencia(aj, [(101, "T1652", -103)], 2), "3 de 100 no cabe: otra cantidad")
debe(RR.juzgar_referencia({"cantidad": -2.0, "master": "T1652", "almacen": 203}, [(203, "T1652", -2.4)], 2) is None, "con poca cantidad el margen es media unidad")
debe("otro almacén" in RR.juzgar_referencia(aj, [(203, "T1652", -100)], 2) and "otro producto" in RR.juzgar_referencia(aj, [(101, "T1248", -100)], 2)
     and "no hay en el SIC" in RR.juzgar_referencia(aj, [], 2), "otro almacén, otro producto y ningún ajuste con ese número")


def rec(p, r, recibida, entrada="pendiente", ent_id=None, prov="8", ent_en=None, ocs=("OC-1",), recibido=480.0):
    p.meter("mod.fct_rec_recepcion", [{"rec_id": r, "almacen": "101", "proveedor_id": prov, "proveedor_nombre": "PLASTIFAR SA", "estado": "Recibida",
                                      "creada_en": recibida - dt.timedelta(hours=1), "recibida_en": recibida, "entrada_erp": entrada,
                                      "entrada_erp_id": ent_id, "entrada_erp_base": "DPE" if ent_id else None, "entrada_erp_en": ent_en}])
    p.meter("mod.fct_rec_linea", [{"linea_id": "L-" + r, "rec_id": r, "almacen": "101", "master_id": "T1652", "vino": 1, "recibido": recibido}])
    for o in ocs:
        p.meter("mod.fct_rec_linea_oc", [{"linea_id": "L-" + r, "orden_oc": o, "rec_id": r, "master_id": "T1652"}])


def entrada_sic(p, num, cant, prov=8, orden="OC-1", referencia=None):
    p.poner("mod.fct_recepcion_erp", [{"empresa": "DPE", "recepcion_id": num, "registro": 1, "articulo_id": "T1652", "cantidad_total": cant,
                                       "proveedor_id": prov, "orden_id": orden, "estado": "Completa", "fecha": A.AHORA.date()}])
    if referencia:
        p.poner("stg.erp_recepcion", [{"extraccion_id": 0, "empresa": "DPE", "rowid_origen": num, "recepcion_id": num, "fecha": A.AHORA,
                                       "extraido_ts": A.AHORA, "proveedor_id": prov, "referencia_id": referencia, "estado": "Completa"}])


print("\n-- R04: la entrada de las RECs del servicio --")
with A.Prueba(estrenadas=("R04E",)) as p:
    p.lote_recepcion(SIC)
    rec(p, "REC-T-L1", A.hace(dias=1), "ligada", 990001)
    entrada_sic(p, 990001, 480)                                  # cuadra
    rec(p, "REC-T-L2", A.hace(dias=1), "ligada", 990002)
    entrada_sic(p, 990002, 470)                                  # 10 de menos
    rec(p, "REC-T-L3", A.hace(dias=1), "ligada", 990003, ent_en=A.hace(dias=1))   # no existe en el SIC
    rec(p, "REC-T-L4", A.hace(dias=1), "ligada", 990004)
    entrada_sic(p, 990004, 480, prov=9)                          # otro proveedor
    rec(p, "REC-T-L5", A.hace(dias=1), "ligada", 990005, ocs=("OC-5",))
    entrada_sic(p, 990005, 480, orden="OC-9")                    # otra OC
    rec(p, "REC-T-P1", A.hace(dias=1))                           # 23.5 horas habiles: en plazo
    rec(p, "REC-T-P2", A.hace(dias=3))                           # 71.5: ENTRADA PENDIENTE
    rec(p, "REC-T-P3", A.hace(dias=8))                           # 143.5: VENCIDA
    rec(p, "REC-T-P4", A.hace(minutos=10))                       # despues de la lectura del SIC: no se juzga
    rec(p, "REC-T-R1", A.hace(dias=3))
    entrada_sic(p, 990010, 480, referencia="REC-T-R1 / PLASTIFAR")   # el SIC la tiene por la referencia y cuadra
    rec(p, "REC-T-R2", A.hace(dias=3))
    entrada_sic(p, 990011, 400, referencia="REC-T-R2")               # por la referencia, pero 80 de menos
    eid = R.abrir_ejecucion(p.cur)
    R.registrar(p.cur, eid, {"regla_id": "R04", "severidad": "B", "tipo": "EN WMS SIN ERP", "conteo_wms": "REC-T-P1", "articulo_id": "T1652",
                              "almacen_id": 101, "empresa": "DPE", "detalle": "lo de antes"})
    print("  " + p.correr_ampliacion("R04"))
    h = {x["rec"]: x for x in p.hallazgos("R04") if x["tipo"] in RR.TIPOS_R04}
    distintas = {k for k, x in h.items() if x["tipo"] == "ENTRADA DISTINTA DE LO RECIBIDO"}
    debe(distintas == {"REC-T-L2", "REC-T-L3", "REC-T-L4", "REC-T-L5", "REC-T-R2"} and all(h[k]["sev"] == "B" for k in distintas),
         "ENTRADA DISTINTA (B): 10 de menos, la ligada que no existe, otro proveedor, otra OC y la de la referencia con 80 de menos; la que cuadra, no")
    debe("recibido 480, en el SIC 470" in h["REC-T-L2"]["detalle"] and "no existe en el SIC" in h["REC-T-L3"]["detalle"]
         and "otro proveedor" in h["REC-T-L4"]["detalle"] and "OC-9" in h["REC-T-L5"]["detalle"] and "referencia" in h["REC-T-R2"]["detalle"],
         "el detalle dice qué no cuadra")
    debe(h["REC-T-P2"]["tipo"] == "ENTRADA PENDIENTE" and h["REC-T-P2"]["sev"] == "A" and h["REC-T-P3"]["tipo"] == "ENTRADA PENDIENTE, VENCIDA"
         and h["REC-T-P3"]["sev"] == "B", "sin entrada: A a las 71.5 horas hábiles, B («vencida») a las 143.5")
    debe("REC-T-P1" not in h and "REC-T-P4" not in h and "REC-T-R1" not in h and "REC-T-L1" not in h,
         "no son caso: la de ayer (en plazo), la recibida después de la lectura del SIC, la que el SIC tiene por la referencia y la ligada que cuadra")
    viejo = [x for x in p.hallazgos("R04") if x["tipo"] == "EN WMS SIN ERP"]
    debe(viejo and viejo[0]["estado"] == "Cerrada" and "REC del servicio" in (viejo[0]["resolucion"] or ""),
         "lo que R04 tenía abierto de la tarea del WMS de una REC del servicio se cierra: ahora la juzga esta regla")
    # El servicio liga la de P2 y cuadra: se cierra sola.
    p.cur.execute("UPDATE mod.fct_rec_recepcion SET entrada_erp = 'ligada', entrada_erp_id = 990012, entrada_erp_base = 'DPE', entrada_erp_en = ? WHERE rec_id = 'REC-T-P2'",
                  A.hace(horas=2))
    entrada_sic(p, 990012, 480)
    print("  " + p.correr_ampliacion("R04"))
    h2 = {x["rec"]: x for x in p.hallazgos("R04") if x["tipo"] in RR.TIPOS_R04}
    debe(h2["REC-T-P2"]["estado"] == "Cerrada" and "ligó la entrada" in (h2["REC-T-P2"]["resolucion"] or ""),
         "el servicio ligó la entrada y cuadra: «Cerrada» (%s)" % h2["REC-T-P2"]["resolucion"])
    debe(h2["REC-T-P3"]["estado"] == "Abierta" and len(h2) == len(h), "lo demás sigue igual, sin duplicar")
    # La guarda: con el SIC leido despues, la P4 ya se juzga (y esta en plazo).
    p.lote_recepcion(A.AHORA)
    print("  " + p.correr_ampliacion("R04"))
    debe(not any(x["rec"] == "REC-T-P4" for x in p.hallazgos("R04")), "con el SIC leído después, la P4 se juzga: 10 minutos, en plazo")

with A.Prueba() as p:
    p.lote_recepcion(SIC)
    rec(p, "REC-T-P3", A.hace(dias=8))
    print("  " + p.correr_ampliacion("R04"))
    h = [x for x in p.hallazgos("R04") if x["tipo"] in RR.TIPOS_R04]
    debe(h and h[0]["heredado"] and p.cur.execute("SELECT 1 FROM aud.linea_base WHERE regla_id = 'R04E'").fetchone(),
         "la primera corrida es la línea base de R04E: lo vencido de antes nace heredado")

print("\n-- R08: negativo al contar --")
with A.Prueba(estrenadas=("R08N",)) as p:
    p.meter("mod.fct_rec_conteo_linea", [
        {"conteo_id": "REC-T-0001", "master_id": "T1652", "rec_id": "REC-T-0001", "conteo_tipo": "existencia", "almacen": "101", "stock_foto": -3.0,
         "foto_en": A.hace(horas=5), "descripcion": "VASO #7"},
        {"conteo_id": "REC-T-0001", "master_id": "T1248", "rec_id": "REC-T-0001", "conteo_tipo": "existencia", "almacen": "101", "stock_foto": 5.0,
         "foto_en": A.hace(horas=5)}])
    print("  " + p.correr_ampliacion("R08"))
    h = [x for x in p.hallazgos("R08") if x["tipo"] == "NEGATIVO AL CONTAR"]
    debe(len(h) == 1 and h[0]["articulo"] == "T1652" and h[0]["sev"] == "A" and float(h[0]["diferencia"]) == -3.0 and "-3" in h[0]["detalle"],
         "A: el T1652 tenía -3 en el SIC al empezar el conteo; el T1248 (5), no")

print("\n-- R12: la referencia que no existe --")
with A.Prueba(estrenadas=("R12R",)) as p:
    p.lote_recepcion(SIC)
    n = [9900000001]

    def mov(doc, art, alm, firmada):
        n[0] += 1
        p.poner("mod.fct_movimiento", [{"empresa": "DPE", "rowid_origen": n[0], "movimiento_id": n[0], "articulo_id": art, "almacen_id": alm, "clase_id": 8,
                                        "cantidad": abs(firmada), "cantidad_firmada": firmada, "fecha_documento": A.AHORA.date(),
                                        "visto_primera_vez_ts": A.AHORA, "semana_id": R._semana(A.AHORA.date()), "documento": doc}])
    mov(990004455, "T1652", 102, -5)
    mov(990004457, "T1248", 101, -5)
    mov(990004458, "T1652", 101, -2)
    mov(990004459, "T1652", 203, -5)

    def ajuste(a, ref, ref_en=None):
        p.meter("mod.fct_rec_ajuste", [{"ajuste_id": a, "rec_id": "REC-T-0001", "master_id": "T1652", "almacen": "101", "cantidad": -5.0,
                                       "estado": "registrado", "referencia_sic": ref, "referencia_en": ref_en or A.hace(horas=3)}])
    ajuste("AJ-1", "990004455")              # cuadra (el 102 es el mismo edificio)
    ajuste("AJ-2", "990004456")              # no existe
    ajuste("AJ-3", "990004457")              # otro producto
    ajuste("AJ-4", "990004458")              # otra cantidad
    ajuste("AJ-5", "S/N")                    # no es un numero
    ajuste("AJ-6", "990004459")              # otro almacen
    ajuste("AJ-7", "990004455", A.hace(minutos=5))     # dada despues de la lectura del SIC
    print("  " + p.correr_ampliacion("R12"))
    h = {x["entidad"]: x for x in p.hallazgos("R12") if x["tipo"] == "REFERENCIA QUE NO EXISTE"}
    debe(set(h) == {"AJ-2", "AJ-3", "AJ-4", "AJ-5", "AJ-6"} and all(x["sev"] == "B" for x in h.values()),
         "B: no existe, otro producto, otra cantidad, no es un número y otro almacén; la que cuadra y la dada después de la lectura del SIC, no")
    debe("no hay en el SIC" in h["AJ-2"]["detalle"] and "otro producto" in h["AJ-3"]["detalle"] and "otra cantidad" in h["AJ-4"]["detalle"]
         and "no es un número" in h["AJ-5"]["detalle"] and "otro almacén" in h["AJ-6"]["detalle"], "cada uno dice por qué")
    mov(990004456, "T1652", 101, -5)
    print("  " + p.correr_ampliacion("R12"))
    h = {x["entidad"]: x for x in p.hallazgos("R12") if x["tipo"] == "REFERENCIA QUE NO EXISTE"}
    debe(h["AJ-2"]["estado"] == "Cerrada" and "ya cuadra" in (h["AJ-2"]["resolucion"] or ""), "apareció el ajuste en el SIC: «Cerrada» (%s)" % h["AJ-2"]["resolucion"])

print("\n-- R04: los bordes, la guarda y lo que dice de cada REC --")
# Los plazos: 48 horas habiles para ENTRADA PENDIENTE (A, a Compras) y 120 para VENCIDA (B). Un minuto antes no sale.
# Recibida el lunes 16/11 a las 10:00; recibida el jueves 24/12 (el 25 es feriado y luego el fin de semana); recibida un viernes.
casos = [("lunes 47:59", dt.datetime(2026, 11, 16, 10, 0), dt.datetime(2026, 11, 18, 9, 59), None),
         ("lunes 48:00", dt.datetime(2026, 11, 16, 10, 0), dt.datetime(2026, 11, 18, 10, 0), "ENTRADA PENDIENTE"),
         ("lunes 119:59", dt.datetime(2026, 11, 16, 10, 0), dt.datetime(2026, 11, 23, 9, 59), "ENTRADA PENDIENTE"),
         ("lunes 120:00", dt.datetime(2026, 11, 16, 10, 0), dt.datetime(2026, 11, 23, 10, 0), "ENTRADA PENDIENTE, VENCIDA"),
         ("24/12, el lunes 28", dt.datetime(2026, 12, 24, 10, 0), dt.datetime(2026, 12, 28, 10, 0), None),
         ("24/12, martes 29 09:59", dt.datetime(2026, 12, 24, 10, 0), dt.datetime(2026, 12, 29, 9, 59), None),
         ("24/12, martes 29 10:00", dt.datetime(2026, 12, 24, 10, 0), dt.datetime(2026, 12, 29, 10, 0), "ENTRADA PENDIENTE"),
         ("viernes, martes 09:59", dt.datetime(2026, 11, 13, 10, 0), dt.datetime(2026, 11, 17, 9, 59), None),
         ("viernes, martes 10:00", dt.datetime(2026, 11, 13, 10, 0), dt.datetime(2026, 11, 17, 10, 0), "ENTRADA PENDIENTE")]
malos, area = [], set()
for nombre, recibida, momento, esperado in casos:
    with A.Prueba(estrenadas=("R04E",)) as p:
        p.lote_recepcion(momento)
        rec(p, "REC-T-B1", recibida)
        p.correr_ampliacion("R04", ahora=momento)
        h = [x for x in p.hallazgos("R04") if x["tipo"] in RR.TIPOS_R04]
        tipo = h[0]["tipo"] if h else None
        area |= {x["area"] for x in h}
        if tipo != esperado:
            malos.append((nombre, tipo, esperado))
debe(not malos, "los bordes de 48 y 120 horas hábiles al minuto, con el feriado del 25/12 y el fin de semana%s" % ((" (fallan: %s)" % malos) if malos else ""))
debe(area == {"Compras"}, "la entrada pendiente es de Compras (la tarea le llega en F3)")

with A.Prueba(estrenadas=("R04E",)) as p:
    # El caso del plan: recibida a las 10:00 y el SIC leido a las 09:30. Y una ligada a las 10:05 a una entrada que el SIC todavia no trae.
    p.lote_recepcion(dt.datetime(2026, 11, 20, 9, 30))
    rec(p, "REC-T-G1", dt.datetime(2026, 11, 18, 10, 0) + dt.timedelta(days=2))
    rec(p, "REC-T-G2", dt.datetime(2026, 11, 16, 10, 0), "ligada", 990020, ent_en=dt.datetime(2026, 11, 20, 10, 5))
    rec(p, "REC-T-L1", A.hace(dias=1), "ligada", 990001)
    entrada_sic(p, 990001, 480)
    rec(p, "REC-T-R1", A.hace(dias=3))
    entrada_sic(p, 990010, 480, referencia="REC-T-R1 / PLASTIFAR")
    rec(p, "REC-T-P1", dt.datetime(2026, 11, 19, 10, 0))
    print("  " + p.correr_ampliacion("R04", ahora=dt.datetime(2026, 11, 20, 10, 30)))
    debe(not [x for x in p.hallazgos("R04") if x["rec"] in ("REC-T-G1", "REC-T-G2")],
         "recibida a las 10:00 con el SIC leído a las 09:30: no sale «sin entrada»; ligada a las 10:05 a una entrada que el SIC todavía no trae: no sale «no existe»")
    s = {r[0]: (R._txt(r[1]), R._txt(r[2])) for r in p.cur.execute("SELECT rec_id, situacion, lectura FROM mod.der_rec_entrada").fetchall()}
    debe(s["REC-T-G1"][0] == "SIN JUZGAR" and s["REC-T-G2"][0] == "SIN JUZGAR" and "después de la última lectura del SIC" in s["REC-T-G1"][1],
         "mod.der_rec_entrada las deja «SIN JUZGAR» y dice por qué")
    debe(s["REC-T-R1"][0] == "POR REFERENCIA" and "se da por buena" in s["REC-T-R1"][1] and "no la ligó" in s["REC-T-R1"][1],
         "la entrada que el SIC tiene con la REC en su referencia y el servicio no ligó: se da por buena y lo dice (%s)" % s["REC-T-R1"][1])
    debe(s["REC-T-L1"][0] == "LIGADA Y CUADRA" and s["REC-T-P1"][0] == "PENDIENTE, EN PLAZO", "y las demás: ligada y cuadra, pendiente en plazo")

debe.fin("R04, R08 Y R12 DE RECEPCION")
