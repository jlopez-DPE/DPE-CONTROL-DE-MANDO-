# -*- coding: utf-8 -*-
"""
banco_r26.py - R26, menores acumuladas (etapa 6, F2): RD$ 200 en 30 dias por master y almacen es A; cuando la ventana las
deja atras, «Desaparecida».

    python banco_r26.py
"""
import datetime as dt

import apoyo_reglas_recepcion as A

debe = A.Debe()

with A.Prueba(estrenadas=("R26",)) as p:
    n = [0]

    def menor(master, alm, rd, dias):
        n[0] += 1
        p.meter("mod.fct_rec_diferencia", [{"dif_id": "D-%d" % n[0], "rec_id": "REC-T-%04d" % n[0], "almacen": alm, "master_id": master,
                                           "cantidad": -1.0, "rd_impacto": -rd, "estado": "Menor", "creada_en": A.hace(dias=dias)}])
    menor("1652", "101", 80, 5)
    menor("1652", "101", 70, 10)
    menor("1652", "101", 60, 20)          # 210 en 30 dias: caso
    menor("1652", "202", 150, 3)          # el mismo master en otro almacen: aparte
    menor("1248", "101", 100, 2)
    menor("1248", "101", 90, 4)           # 190: no llega
    menor("5000", "101", 150, 1)
    menor("5000", "101", 100, 40)         # una fuera de los 30 dias: 150, no llega
    print("  " + p.correr("R26"))
    h = p.hallazgos("R26")
    debe(len(h) == 1 and h[0]["articulo"] == "1652" and h[0]["almacen"] == 101 and float(h[0]["rd"]) == 210.0 and h[0]["sev"] == "A",
         "A: el 1652 del 101 con RD$ 210 en tres menores; no el del 202, el 1248 (190) ni el 5000 (una fuera de los 30 días)")
    debe(h and "3 diferencias menores" in h[0]["detalle"], "el detalle dice cuántas y cuánto suman")
    print("  " + p.correr("R26", ahora=A.AHORA + dt.timedelta(days=15)))
    h = p.hallazgos("R26")
    debe(h and h[0]["estado"] == "Desaparecida", "quince días después, dos de las tres salen de la ventana: «Desaparecida» (no se resolvió: se fue)")

print("\n-- Paridad con el servicio: RepoRecepcion.menores_acumuladas, sobre los mismos datos --")
import random  # noqa: E402
import sys  # noqa: E402
sys.path.append(str(A.RAIZ / "turnos"))
from almacen import TZ  # noqa: E402
from base_sql import BaseSQL, conectar, preparar_esquema  # noqa: E402
from repositorio_rec import RepoRecepcion  # noqa: E402

base_srv = BaseSQL(base="Recepcion_pruebas", prefijo="p_cr26_")
preparar_esquema(base_srv, reiniciar=True)
azar = random.Random(26)
filas = []
for i in range(80):
    filas.append({"dif_id": "P-%02d" % i, "rec_id": "REC-T-%04d" % i, "almacen": azar.choice(["101", "202", "203"]),
                  "master_id": azar.choice(["1652", "1248", "5000"]), "cantidad": -1.0, "rd": round(azar.uniform(10, 140), 2),
                  "estado": azar.choice(["Menor"] * 5 + ["Persistente", "Ajustada"]), "creada_en": A.hace(dias=azar.randrange(0, 45), horas=azar.randrange(0, 20))})
with conectar(base_srv) as con:
    for f in filas:
        con.ejecutar("INSERT INTO [%s].diferencia (dif_id, rec_id, almacen, master_id, conteo_id, cantidad, impacto_rd, estado, creada_en) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)" % base_srv.esquema("rec"),
                     (f["dif_id"], f["rec_id"], f["almacen"], f["master_id"], f["rec_id"], f["cantidad"], -f["rd"], f["estado"],
                      f["creada_en"].replace(tzinfo=TZ).isoformat()))
repo = RepoRecepcion(base_srv, reloj=lambda: A.AHORA.replace(tzinfo=TZ))
desde = A.AHORA.replace(tzinfo=TZ) - dt.timedelta(days=30)
del_servicio = {}
for alm, master in {(f["almacen"], f["master_id"]) for f in filas}:
    total = repo.menores_acumuladas(alm, master, desde)
    if total >= 200:                                  # existencia._vigilar_menores: avisa desde menor_acumulada_rd
        del_servicio[(int(alm), master)] = round(total, 2)
with A.Prueba(estrenadas=("R26",)) as p:
    p.meter("mod.fct_rec_diferencia", [{"dif_id": f["dif_id"], "rec_id": f["rec_id"], "almacen": f["almacen"], "master_id": f["master_id"],
                                        "cantidad": f["cantidad"], "rd_impacto": -f["rd"], "estado": f["estado"], "creada_en": f["creada_en"]} for f in filas])
    p.correr("R26")
    del_cierre = {(x["almacen"], x["articulo"]): round(float(x["rd"]), 2) for x in p.hallazgos("R26")}
debe(del_cierre == del_servicio and len(del_servicio) >= 3,
     "80 diferencias al azar: los mismos %d productos por almacén y los mismos montos que el servicio (%s)%s"
     % (len(del_servicio), ", ".join("%s/%s RD$ %.2f" % (k[0], k[1], v) for k, v in sorted(del_servicio.items())),
        "" if del_cierre == del_servicio else " · el cierre: %s" % sorted(del_cierre.items())))

debe.fin("R26")
