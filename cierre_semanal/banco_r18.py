# -*- coding: utf-8 -*-
"""
banco_r18.py - R18, la misma persona conto y reconto, con su «modo prueba» (etapa 6, F2; corregida el 10/11/2026).

  Con recuento_misma_persona en true: observacion «MISMA PERSONA · MODO PRUEBA» con modo_prueba = 1, en el estado «Modo
  prueba», sin linea base, fuera de la semana (sigue «Limpio»), de las listas del bot y del dinero; sin mensaje (no esta
  abierta: nada la manda).
  Al pasar a false: lo de «modo prueba» queda «Modo prueba cerrado» con su evento, la R18 arranca limpia (su linea base es
  esa corrida: lo que ya existe es heredado) y un caso nuevo sale B, la semana «No cerrada».

    python banco_r18.py
"""
import datetime as dt

import apoyo_reglas_recepcion as A
import pulso as P
import reglas as R

debe = A.Debe()


def linea(p, rec, master, quien_estante, quien_recuento, cuando):
    p.meter("mod.fct_rec_conteo_linea", [
        {"conteo_id": rec, "master_id": master, "rec_id": rec, "conteo_tipo": "existencia", "conteo_numero": 1, "almacen": "101",
         "contado_por": quien_estante, "contado_en": cuando, "descripcion": "VASO #7"},
        {"conteo_id": "RCT-" + rec[-5:], "master_id": master, "rec_id": rec, "conteo_tipo": "recuento", "conteo_numero": 2, "almacen": "101",
         "contado_por": quien_recuento, "contado_en": cuando + dt.timedelta(minutes=20), "descripcion": "VASO #7"}])


with A.Prueba() as p:
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "7", "nombre": "Pedro"}, {"usuario_id": "8", "nombre": "Ana"}])
    linea(p, "REC-T-0001", "1652", "7", "7", A.hace(dias=2))       # la misma persona
    linea(p, "REC-T-0002", "1248", "8", "7", A.hace(dias=2))       # otra persona: no es caso

    print("\n-- 1. recuento_misma_persona en true: modo prueba --")
    p.salud(True)
    debe(R.parametro(p.cur, "recepcion.reglas_activas", "0") == "1" and A.RR.modo_prueba_r18(p.cur), "el servicio dice true (mod.fct_rec_salud)")
    print("  " + p.correr("R18"))
    h = p.hallazgos("R18")
    debe(len(h) == 1 and h[0]["rec"] == "REC-T-0001" and h[0]["articulo"] == "1652", "un caso: Pedro contó y recontó el 1652 de la REC-T-0001; la de Ana y Pedro no")
    debe(h and h[0]["sev"] == "A" and h[0]["tipo"] == "MISMA PERSONA · MODO PRUEBA" and h[0]["modo_prueba"] and h[0]["estado"] == "Modo prueba",
         "es observación «MISMA PERSONA · MODO PRUEBA», con modo_prueba = 1, en el estado «Modo prueba» (no abierta)")
    debe(h and "Pedro" in h[0]["detalle"] and "Modo prueba" in h[0]["detalle"], "el detalle nombra a la persona y dice que es modo prueba")
    debe(not p.cur.execute("SELECT 1 FROM aud.linea_base WHERE regla_id = 'R18'").fetchone(), "no escribe la línea base de la R18")
    debe(p.semana() == "Limpio", "no cuenta para la semana: sigue «Limpio» (%s)" % p.semana())
    lista = P.hallazgos_abiertos(p.cur, R._semana(A.AHORA.date()))
    debe(not any(x["regla"] == "R18" for x in lista), "no está en lo abierto que lee el bot (ni la pérdida ni lo que hay que vigilar)")
    print("  " + p.correr("R18"))
    debe(len(p.hallazgos("R18")) == 1 and p.hallazgos("R18")[0]["estado"] == "Modo prueba", "otra corrida: el mismo caso, sin duplicar, sigue en «Modo prueba»")

    print("\n-- 2. Pasa a false: la R18 arranca limpia --")
    p.salud(False)
    print("  " + p.correr("R18"))
    h = p.hallazgos("R18")
    prueba = [x for x in h if x["modo_prueba"]]
    firme = [x for x in h if not x["modo_prueba"]]
    debe(prueba and prueba[0]["estado"] == "Modo prueba cerrado"
         and any(a == "cierra" and "terminó el modo prueba" in d for a, _e, d in p.eventos(prueba[0]["id"])),
         "lo de modo prueba queda «Modo prueba cerrado», con el evento «terminó el modo prueba»")
    debe(p.cur.execute("SELECT 1 FROM aud.linea_base WHERE regla_id = 'R18'").fetchone() is not None, "esta corrida es la línea base de la R18")
    debe(len(firme) == 1 and firme[0]["heredado"] and firme[0]["sev"] == "B" and firme[0]["estado"] == "Abierta",
         "el caso que ya existía nace heredado (B, pero de la línea base): no avisa ni cuenta")
    debe(p.semana() == "Limpio", "la semana sigue «Limpio»: lo heredado no la cierra")

    print("\n-- 3. Con false, un caso nuevo es crítico --")
    linea(p, "REC-T-0003", "5000", "8", "8", A.hace(horas=3))
    print("  " + p.correr("R18"))
    nuevo = [x for x in p.hallazgos("R18") if x["rec"] == "REC-T-0003"]
    debe(nuevo and nuevo[0]["sev"] == "B" and nuevo[0]["tipo"] == "MISMA PERSONA" and not nuevo[0]["heredado"] and not nuevo[0]["modo_prueba"]
         and nuevo[0]["estado"] == "Abierta", "Ana contó y recontó el 5000: B «MISMA PERSONA», abierta, no heredada")
    debe(p.semana() == "No cerrada", "la semana queda «No cerrada» (%s)" % p.semana())
    lista = P.hallazgos_abiertos(p.cur, R._semana(A.AHORA.date()))
    debe(any(x["regla"] == "R18" and x["documento"] == "REC-T-0003" for x in lista), "y está en lo abierto que lee el bot (la bandera alta sale en F3)")

debe.fin("R18")
