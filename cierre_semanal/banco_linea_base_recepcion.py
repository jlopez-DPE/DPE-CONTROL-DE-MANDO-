# -*- coding: utf-8 -*-
"""
banco_linea_base_recepcion.py - La linea base del dia uno de TODAS las reglas de recepcion (etapa 6, F2).

  El dia que se estrenan (R16 a R26, y R04E, R08N y R12R para lo que se amplio), lo que ya existe nace heredado: no avisa ni
  cuenta para la semana, que sigue «Limpio». Cada una deja su fila en aud.linea_base con cuantos heredo. Desde el dia dos, un
  caso nuevo de cada una cuenta.

    python banco_linea_base_recepcion.py
"""
import datetime as dt
import json

import apoyo_reglas_recepcion as A
import reglas as R
import reglas_recepcion as RR

debe = A.Debe()
AMPLIADAS = {"R04": "R04E", "R08": "R08N", "R12": "R12R"}


def casos(p, sufijo, momento):
    """Un caso de cada regla, con ids que terminan en `sufijo`."""
    hace = lambda **k: momento - dt.timedelta(**k)      # noqa: E731
    r = "REC-T-%s" % sufijo
    p.meter("mod.fct_rec_movimiento", [{"mov_id": int(sufijo), "ts": hace(hours=1), "entidad": "turno", "entidad_id": "T-" + sufijo,
                                       "accion": "factura_repetida", "a_estado": r, "actor_id": "7", "datos": json.dumps({"factura": "F", "almacen": "101"})}])
    p.meter("mod.fct_rec_correccion", [{"version_id": int(sufijo), "rec_id": r, "almacen": "101", "linea_id": "L-" + sufijo, "master_id": "T1",
                                       "version": 2, "origen": "correccion", "en": hace(hours=2), "motivo": "teclear"}])
    p.meter("mod.fct_rec_conteo_linea", [
        {"conteo_id": r, "master_id": "T1", "rec_id": r, "conteo_tipo": "existencia", "almacen": "101", "contado_por": "7", "contado_en": hace(hours=3),
         "stock_foto": -2.0, "foto_en": hace(hours=3)},
        {"conteo_id": "RCT-" + sufijo, "master_id": "T1", "rec_id": r, "conteo_tipo": "recuento", "almacen": "101", "contado_por": "7", "contado_en": hace(hours=2)}])
    p.meter("mod.fct_rec_investigacion", [{"inv_id": "I-" + sufijo, "rec_id": r, "master_id": "T1", "almacen": "101", "estado": "abierta",
                                          "abierta_en": hace(days=6), "vence_en": hace(days=1)}])
    p.meter("mod.fct_rec_ajuste", [
        {"ajuste_id": "AR-" + sufijo, "rec_id": r, "master_id": "T1", "almacen": "101", "cantidad": -5.0, "requiere_gerencia": 0, "estado": "aprobado",
         "propuesto_en": hace(days=3), "aprobado_en": hace(days=3)},
        {"ajuste_id": "AG-" + sufijo, "rec_id": r, "master_id": "T1", "almacen": "101", "cantidad": -5.0, "requiere_gerencia": 1, "estado": "propuesto",
         "propuesto_en": hace(days=3)},
        {"ajuste_id": "AS-" + sufijo, "rec_id": r, "master_id": "T1", "almacen": "101", "cantidad": -5.0, "requiere_gerencia": 0, "estado": "registrado",
         "propuesto_en": hace(days=3), "referencia_sic": "S/N", "referencia_en": hace(days=3)}])
    p.meter("mod.fct_rec_diferencia", [
        {"dif_id": "DP-" + sufijo, "rec_id": r, "almacen": "101", "master_id": "T1", "cantidad": -5.0, "rd_impacto": -240.0, "estado": "Persistente",
         "creada_en": hace(days=3)},
        {"dif_id": "DM-" + sufijo, "rec_id": r, "almacen": "101", "master_id": "T" + sufijo, "cantidad": -1.0, "rd_impacto": -250.0, "estado": "Menor",
         "creada_en": hace(days=1)}])
    p.meter("mod.fct_rec_recepcion", [{"rec_id": r, "almacen": "101", "proveedor_id": "8", "estado": "Recibida", "creada_en": hace(days=8),
                                      "recibida_en": hace(days=8), "recibida_por": "8", "entrada_erp": "pendiente", "confirmar_delegado_a": "8",
                                      "confirmar_delegado_motivo": "ausentes", "confirmar_delegado_en": hace(days=8), "entrega_sin_firma": 1}])
    p.meter("mod.fct_rec_turno", [{"turno_id": "T-" + sufijo, "almacen": "101", "fecha": momento.date(), "numero": int(sufijo), "estado_cola": "atencion",
                                  "atencion_inicio": hace(hours=4), "rec_id": r}])


def correr_todo(p, momento):
    inicio = p._inicio()
    eid = R.abrir_ejecucion(p.cur)
    RR.correr(p.cur, eid, set(RR.REGLAS), inicio, momento)
    RR.r04_recepcion(p.cur, eid, inicio, momento)
    RR.r08_recepcion(p.cur, eid, inicio)
    RR.r12_recepcion(p.cur, eid, inicio)


def por_regla(p):
    out = {}
    for regla in list(RR.REGLAS) + list(AMPLIADAS):
        for h in p.hallazgos(regla):
            if regla in AMPLIADAS and h["tipo"] not in RR.TIPOS_R04 + ("NEGATIVO AL CONTAR", "REFERENCIA QUE NO EXISTE"):
                continue
            out.setdefault(regla, []).append(h)
    return out


with A.Prueba() as p:
    p.salud(False)
    p.lote_recepcion(A.AHORA)
    casos(p, "1001", A.AHORA)
    print("\n-- Dia uno: cada regla se estrena --")
    correr_todo(p, A.AHORA)
    h = por_regla(p)
    faltan = [r for r in list(RR.REGLAS) + list(AMPLIADAS) if r not in h]
    debe(not faltan, "el día uno, cada una de las %d reglas encuentra su caso%s" % (len(RR.REGLAS) + len(AMPLIADAS), (" (faltan: %s)" % faltan) if faltan else ""))
    no_heredados = ["%s %s" % (r, x["tipo"]) for r, lista in h.items() for x in lista if not x["heredado"]]
    debe(not no_heredados, "todo lo que ya existía nace heredado%s" % ((": " + ", ".join(no_heredados)) if no_heredados else ""))
    debe(p.semana() == "Limpio", "no cuenta para la semana: «Limpio» (%s)" % p.semana())
    lb = {R._txt(r[0]): r[1] for r in p.cur.execute("SELECT regla_id, heredados FROM aud.linea_base WHERE regla_id IN (%s)"
                                                     % ",".join("?" * (len(RR.REGLAS) + 3)), *(list(RR.REGLAS) + list(AMPLIADAS.values()))).fetchall()}
    debe(set(lb) == set(RR.REGLAS) | set(AMPLIADAS.values()) and all(n >= 1 for n in lb.values()),
         "cada una dejó su línea base con lo que heredó (%s)" % ", ".join("%s %d" % (k, v) for k, v in sorted(lb.items())))

    print("\n-- Dia dos: lo nuevo cuenta --")
    casos(p, "2002", A.AHORA + dt.timedelta(days=1))
    p.lote_recepcion(A.AHORA + dt.timedelta(days=1))
    correr_todo(p, A.AHORA + dt.timedelta(days=1))
    h = por_regla(p)
    nuevos = {r: [x for x in lista if not x["heredado"]] for r, lista in h.items()}
    sin_nuevo = [r for r in list(RR.REGLAS) + list(AMPLIADAS) if not nuevos.get(r)]
    debe(not sin_nuevo, "el día dos, cada regla tiene su caso nuevo, no heredado%s" % ((" (sin nuevo: %s)" % sin_nuevo) if sin_nuevo else ""))
    debe(all(not x["heredado"] for r, lista in nuevos.items() for x in lista) and all(x["heredado"] for lista in h.values() for x in lista if "1001" in (x["rec"] or "") + (x["entidad"] or "") + (x["articulo"] or "")),
         "lo del día uno sigue heredado y lo del día dos no")
    debe(p.semana(A.AHORA + dt.timedelta(days=1)) == "No cerrada", "y la semana deja de estar limpia: «No cerrada»")

debe.fin("LINEA BASE DE RECEPCION")
