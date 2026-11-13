# -*- coding: utf-8 -*-
"""
banco_r16.py - R16, factura repetida (etapa 6, F2): el intento que el servicio rechazo y las dos entradas del SIC con la
misma factura del mismo proveedor. La linea base del dia uno, sin duplicar, y lo que no es caso.

10/11/2026: la misma factura del mismo proveedor cuenta solo si las entradas caen a 12 meses o menos
(recepcion.factura_repetida_meses): la «001» de Optimar de 2021 y la de 2026 no son caso; la misma a 11 meses si.

    python banco_r16.py
"""
import json

import apoyo_reglas_recepcion as A
import reglas_recepcion as RR

debe = A.Debe()
debe(RR.clave_factura(" b01-000.0123/ ") == "B010000123" and RR.clave_factura(None) == "", "la clave de la factura: sin espacios, guiones, puntos ni barras")

# Paridad con validar.clave_factura del servicio (el mismo archivo, cargado por su ruta).
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("validar_servicio", str(A.RAIZ / "turnos" / "validar.py"))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)
MUESTRAS = ["6231-2333", "6231 2333", "06231-2333", "A31-006168", "  a31-006168 ", "B01.0000.123", "B01/0000/123", "0000", "000-0", "SN", "F 12 3",
            "ñ-12", "", None, "00A1", "e-0001", "B0100000123", "  b01  0000123  ", "NCF: B0100000123"]
malas = [(m, RR.clave_factura(m), V.clave_factura(m)) for m in MUESTRAS if RR.clave_factura(m) != V.clave_factura(m)]
debe(not malas, "la clave es la misma de validar.clave_factura del servicio en %d muestras (ceros a la izquierda, espacios, puntos, barras, minúsculas)%s"
     % (len(MUESTRAS), (": " + str(malas)) if malas else ""))

with A.Prueba() as p:
    p.cur.execute("DELETE FROM stg.erp_recepcion")
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "7", "nombre": "Pedro"}])
    p.meter("mod.fct_rec_movimiento", [{"mov_id": 1, "ts": A.hace(dias=1), "entidad": "turno", "entidad_id": "T-9", "accion": "factura_repetida",
                                       "a_estado": "REC-T-0002", "actor_id": "7",
                                       "datos": json.dumps({"factura": "F-1", "proveedor_nombre": "PLASTIFAR SA", "almacen": "101"})}])

    def entrada(n, prov, fac, dias, estado="Completa", empresa="DPE"):
        p.poner("stg.erp_recepcion", [{"extraccion_id": 0, "empresa": empresa, "rowid_origen": n, "recepcion_id": n, "fecha": A.hace(dias=dias),
                                       "extraido_ts": A.AHORA, "proveedor_id": prov, "factura_id": fac, "estado": estado, "sucursal_id": 101}])
    entrada(9001, 8, "B01-0000123", 10)
    entrada(9002, 8, "B010000123", 3)            # la misma factura sin guion: caso
    entrada(9003, 8, "B01-555", 2)
    entrada(9004, 8, "B01-555", 1, "Anulada")    # la anulada no cuenta
    entrada(9005, 9, "B01-0000123", 2)           # otro proveedor con el mismo numero: no es caso
    entrada(9006, 8, "0", 2)
    entrada(9007, 8, "0", 1)                     # factura de relleno: no es caso
    entrada(9010, 11, "06231-2333", 5)
    entrada(9011, 11, "6231 2333", 4)            # los ceros a la izquierda y el espacio: la misma factura, como en el servicio
    entrada(9008, 10, "X-77", 200)
    entrada(9009, 10, "X-77", 190)               # las dos fuera de la ventana de 45 dias
    # Los 12 meses (10/11/2026).
    entrada(9020, 12, "001", 1930, empresa="OPT")
    entrada(9021, 12, "001", 29, empresa="OPT")  # la «001» de Optimar de 2021 y la de 2026: cinco años, no es caso
    entrada(9022, 13, "B01-4040", 335)
    entrada(9023, 13, "B01-4040", 3)             # la misma a 11 meses: caso
    entrada(9024, 14, "B01-5050", 400)
    entrada(9025, 14, "B01-5050", 3)             # a 13 meses: no es caso
    entrada(9026, 15, "B01-6060", 1900)
    entrada(9027, 15, "B01-6060", 1890)
    entrada(9028, 15, "B01-6060", 2)             # la repetida es de 2021 y está fuera de la ventana; la de ahora, cinco años después: no es caso
    entrada(9029, 16, "B01-7070", 1900)
    entrada(9030, 16, "B01-7070", 40)
    entrada(9031, 16, "B01-7070", 3)             # caso con las dos de 2026; la de 2021 no entra en la lista

    print("\n-- La primera corrida es la linea base --")
    print("  " + p.correr("R16"))
    h = p.hallazgos("R16")
    srv = [x for x in h if x["tipo"] == "FACTURA REPETIDA EN EL SERVICIO"]
    sic = [x for x in h if x["tipo"] == "FACTURA REPETIDA EN EL SIC"]
    debe(len(srv) == 1 and srv[0]["rec"] == "REC-T-0002" and srv[0]["entidad"] == "T-9" and "Pedro" in srv[0]["detalle"] and "F-1" in srv[0]["detalle"],
         "el intento que el servicio rechazó: con la REC que ya la tenía, la factura y quién lo intentó")
    debe(len([x for x in sic if x["rec"] == "FACT-B010000123"]) == 1 and "9001" in sic[0]["detalle"] and "9002" in sic[0]["detalle"],
         "las dos entradas del SIC del proveedor 8 con la factura B01-0000123 y B010000123: un caso con las dos")
    debe(any(x["rec"] == "FACT-62312333" for x in sic), "06231-2333 y 6231 2333 del proveedor 11 son la misma factura (la clave del servicio)")
    debe(not any(x["rec"] == "FACT-1" and "OPT" in x["detalle"] for x in sic) and not any("9020" in x["detalle"] for x in sic),
         "la «001» de Optimar de 2021 y la de 2026 no son caso: cinco años entre una y otra")
    caso11 = [x for x in sic if "9022" in x["detalle"]]
    debe(len(caso11) == 1 and "9023" in caso11[0]["detalle"] and "12 meses o menos" in caso11[0]["detalle"],
         "la misma factura a 11 meses sí es caso, y el detalle dice la ventana")
    debe(not any("9024" in x["detalle"] for x in sic), "a 13 meses no es caso")
    debe(not any("9026" in x["detalle"] or "9028" in x["detalle"] for x in sic),
         "la repetida de 2021 queda fuera de la ventana y la de ahora está a cinco años: no es caso")
    caso16 = [x for x in sic if "9030" in x["detalle"]]
    debe(len(caso16) == 1 and "9031" in caso16[0]["detalle"] and "9029" not in caso16[0]["detalle"],
         "dos de 2026 y una de 2021: caso con las dos de 2026, sin la de 2021")
    debe(len(h) == 5, "ni la anulada, ni otro proveedor, ni la factura «0», ni lo que está fuera de la ventana, ni lo de más de 12 meses (%d casos)" % len(h))
    debe(all(x["heredado"] and x["sev"] == "B" for x in h), "el día uno los dos nacen heredados: no avisan ni cuentan")
    print("  " + p.correr("R16"))
    debe(len(p.hallazgos("R16")) == 5 and all(x["estado"] == "Abierta" for x in p.hallazgos("R16")),
         "otra corrida: los mismos cinco, sin duplicar y abiertos (son hechos: se revisan en F3)")

    print("\n-- Despues de la linea base --")
    p.meter("mod.fct_rec_movimiento", [{"mov_id": 2, "ts": A.hace(horas=1), "entidad": "turno", "entidad_id": "T-10", "accion": "factura_repetida",
                                       "a_estado": "REC-T-0005", "actor_id": "7",
                                       "datos": json.dumps({"factura": "F-9", "proveedor_nombre": "MEGAPLAX", "almacen": "202"})}])
    print("  " + p.correr("R16"))
    nuevo = [x for x in p.hallazgos("R16") if x["entidad"] == "T-10"]
    debe(nuevo and not nuevo[0]["heredado"] and nuevo[0]["sev"] == "B" and nuevo[0]["almacen"] == 202, "un intento nuevo: B, no heredado, en el 202")
    debe(p.semana() == "No cerrada", "y la semana no cierra")

print("\n-- El parametro de los meses --")
with A.Prueba() as p:
    p.cur.execute("DELETE FROM stg.erp_recepcion")
    p.estrenar("R16")
    for n, dias in ((9101, 200), (9102, 5)):
        p.poner("stg.erp_recepcion", [{"extraccion_id": 0, "empresa": "DPE", "rowid_origen": n, "recepcion_id": n, "fecha": A.hace(dias=dias),
                                       "extraido_ts": A.AHORA, "proveedor_id": 21, "factura_id": "B01-9191", "estado": "Completa", "sucursal_id": 101}])
    p.parametro("recepcion.factura_repetida_meses", "6")
    print("  " + p.correr("R16"))
    debe(not p.hallazgos("R16"), "con 6 meses, dos entradas a 6 meses y medio no son caso")
with A.Prueba() as p:
    p.cur.execute("DELETE FROM stg.erp_recepcion")
    p.estrenar("R16")
    for n, dias in ((9101, 200), (9102, 5)):
        p.poner("stg.erp_recepcion", [{"extraccion_id": 0, "empresa": "DPE", "rowid_origen": n, "recepcion_id": n, "fecha": A.hace(dias=dias),
                                       "extraido_ts": A.AHORA, "proveedor_id": 21, "factura_id": "B01-9191", "estado": "Completa", "sucursal_id": 101}])
    p.parametro("recepcion.factura_repetida_meses", "7")
    print("  " + p.correr("R16"))
    debe(len(p.hallazgos("R16")) == 1 and "7 meses o menos" in p.hallazgos("R16")[0]["detalle"], "con 7, las mismas dos sí: el parámetro manda")

debe.fin("R16")
