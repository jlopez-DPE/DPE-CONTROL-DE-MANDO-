# -*- coding: utf-8 -*-
"""
banco_cierre.py - Pruebas de las reglas de la foto (R08, R09, R13), de la
linea base, de «Desaparecida» y del cierre de semana con dos firmas.

Corre contra la base real, tenga lo que tenga: no supone una base recien
nacida, mide contra lo que habia al empezar. Lo que necesita fabricar lo
fabrica en fechas que no existen en la operacion (enero de 2025, antes del
primer movimiento de OPT y sin foto real) y con un articulo propio (BANCO-R08),
y lo borra al final. El cierre se prueba sobre la PRIMERA semana completa del
calendario, no sobre la semana en curso: la version anterior, al limpiar,
borraba el precierre real de la semana.

    python banco_cierre.py
"""
import datetime as dt
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B     # noqa: E402
import reglas as R   # noqa: E402

fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


def q(cur, sql, *p):
    return cur.execute(sql, *p).fetchall()


ART = "BANCO-R08"
DIA1, DIA2 = dt.date(2025, 1, 6), dt.date(2025, 1, 7)      # lunes y martes, antes de todo
SEMANA = None                                                # la primera semana completa del calendario; se fija al conectar


def limpiar(cur):
    for t, w in (("aud.hallazgo_evento", "hallazgo_id IN (SELECT hallazgo_id FROM aud.hallazgo WHERE articulo_id = ?)"),
                 ("aud.hallazgo", "articulo_id = ?")):
        cur.execute("DELETE FROM %s WHERE %s" % (t, w), ART)
    cur.execute("DELETE FROM mod.der_saldo_estado WHERE articulo_id = ?", ART)
    cur.execute("DELETE FROM foto.existencia_diaria WHERE articulo_id = ?", ART)
    cur.execute("DELETE FROM aud.cierre_semana WHERE semana_id = ?", SEMANA)
    cur.execute("DELETE FROM foto.corte WHERE semana_id = ?", SEMANA)


def foto(cur, fecha, emp, alm, exist, saldo, movio=0):
    cur.execute("""INSERT INTO foto.existencia_diaria (fecha, empresa, almacen_id, articulo_id, exist_guardada, saldo_kardex, descuadre,
                   tuvo_movimiento, extraccion_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                fecha, emp, alm, ART, exist, saldo, None if exist is None else round(exist - saldo, 4), movio)


with B.conexion() as con:
    cur = con.cursor()
    SEMANA = q(cur, """SELECT TOP 1 semana_id FROM ctl.calendario_operativo WHERE DATEPART(weekday, fecha) BETWEEN 2 AND 6
                        GROUP BY semana_id HAVING COUNT(*) = 5 ORDER BY MIN(fecha)""")[0][0].strip()
    limpiar(cur)
    eid = R.abrir_ejecucion(cur, tipo="verificacion", modo="marcha_blanca")
    # Lo que habia antes de fabricar nada: contra esto se mide todo lo demas.
    _, b0, a0, hb0, ha0 = R.estado_de_la_semana(cur, SEMANA)
    nuevos0 = q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE es_heredado = 0")[0][0]
    desap0 = q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE estado = 'Desaparecida'")[0][0]
    print("la base al empezar: %d hallazgos no heredados, %d desaparecidos; el cierre se prueba en %s (%d + %d abiertos, %d + %d heredados)"
          % (nuevos0, desap0, SEMANA, b0, a0, hb0, ha0))
    if b0 or a0:
        raise SystemExit("la semana %s tiene hallazgos nuevos abiertos (%d B, %d A): el banco necesita una semana sin operacion" % (SEMANA, b0, a0))

    print("\n-- La foto real de hoy: lo que R08/R09/R13 tienen que ver --")
    fecha = q(cur, "SELECT MAX(fecha) FROM foto.existencia_diaria WHERE exist_guardada IS NOT NULL")[0][0]
    esperados = q(cur, """SELECT SUM(CASE WHEN saldo_kardex < -0.005 THEN 1 ELSE 0 END), SUM(CASE WHEN ABS(ISNULL(descuadre, 0)) > 0.005 THEN 1 ELSE 0 END)
                          FROM foto.existencia_diaria WHERE fecha = ?""", fecha)[0]
    filas = q(cur, "SELECT negativo_libro, negativo_edificio, fraccion_imposible, CASE WHEN ABS(ISNULL(descuadre,0)) > 0.005 THEN 1 ELSE 0 END FROM mod.der_saldo_estado WHERE fecha = ?", fecha)
    debe(len(filas) > 0, "der_saldo_estado tiene la foto del %s (%d filas con algo que decir)" % (fecha, len(filas)))
    debe(sum(f[0] for f in filas) == esperados[0], "negativos por libro: %d, los mismos que la foto" % esperados[0])
    debe(sum(f[3] for f in filas) == esperados[1], "descuadres guardado/kardex: %d, los mismos que la foto" % esperados[1])
    debe(q(cur, "SELECT COUNT(*) FROM mod.der_saldo_estado WHERE fecha = ? AND negativo_edificio = 1 AND saldo_edificio >= -0.005", fecha)[0][0] == 0,
         "negativo por edificio solo cuando la suma de los libros es negativa")
    debe(q(cur, "SELECT COUNT(*) FROM mod.der_saldo_estado d JOIN mod.dim_articulo a ON a.articulo_id = d.articulo_id AND a.es_vigente = 1 WHERE d.fecha = ? AND d.fraccion_imposible = 1 AND a.es_fraccionable = 1", fecha)[0][0] == 0,
         "fraccion imposible solo en articulos que no se fraccionan")
    nf = q(cur, "SELECT COUNT(*) FROM mod.dim_articulo WHERE es_vigente = 1 AND es_fraccionable = 0")[0][0]
    debe(nf > 0, "es_fraccionable ya esta derivado: %d articulos no se fraccionan" % nf)

    print("\n-- La linea base: el dia uno todo es heredado, con plazo propio --")
    for rid in ("R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R12", "R13", "R15"):
        lb = q(cur, "SELECT heredados, fecha_arranque FROM aud.linea_base WHERE regla_id = ?", rid)
        n_h = q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = ? AND es_heredado = 1", rid)[0][0]
        debe(bool(lb) and lb[0][0] == n_h and lb[0][0] > 0, "%s: linea base del %s con %d heredados, y los hallazgos lo dicen"
             % (rid, lb[0][1] if lb else "?", lb[0][0] if lb else -1))
    hoy_sem = R._semana(dt.date.today())
    _, _, _, hb_hoy, ha_hoy = R.estado_de_la_semana(cur, hoy_sem)
    debe(hb_hoy > 0 and ha_hoy > 0, "a %s los heredados abiertos van aparte: %d bloqueantes y %d advertencias del dia uno" % (hoy_sem, hb_hoy, ha_hoy))

    print("\n-- Lo que se sabe de antemano: una foto fabricada --")
    foto(cur, DIA1, "DPE", 101, -3, -3)        # negativo por libro y por edificio
    foto(cur, DIA1, "OPT", 102, 1, 1)
    foto(cur, DIA1, "DPE", 203, 10, 7.5)       # guardado descuadrado del kardex
    c = R.r08_r09_r13(cur, eid, DIA1)
    est = {r[0]: r for r in q(cur, "SELECT almacen_id, negativo_libro, negativo_edificio, saldo_edificio, fraccion_imposible, descuadre_nuevo FROM mod.der_saldo_estado WHERE fecha = ? AND articulo_id = ?", DIA1, ART)}
    debe(101 in est and est[101][1] == 1 and est[101][2] == 1 and float(est[101][3]) == -2, "101 con -3 y 102 con +1: negativo por libro y por edificio (SEDE -2)")
    debe(102 in est and est[102][1] == 0 and est[102][2] == 1, "el 102 con +1 no es negativo por libro pero si por edificio")
    debe(203 in est and est[203][5] == 1, "el 203 con guardado 10 y kardex 7.5: descuadre, y es nuevo (no habia foto anterior)")
    hz = {(r[0], r[1].strip()): r for r in q(cur, "SELECT almacen_id, regla_id, severidad_actual, estado, es_heredado FROM aud.hallazgo WHERE articulo_id = ?", ART)}
    debe((101, "R08") in hz and hz[(101, "R08")][2] == "B" and hz[(101, "R08")][4] == 0, "el negativo del 101 es R08 bloqueante y NO heredado: la linea base ya existia")
    debe((102, "R08") not in hz, "el 102, con saldo positivo, no recibe un hallazgo propio por el edificio: el hallazgo va en el libro que miente")
    debe((203, "R13") in hz and hz[(203, "R13")][2] == "B", "el descuadre del 203 es R13 bloqueante")

    print("\n-- El cierre: un bloqueante nuevo no deja cerrar, por mas firmas que traiga --")
    r = R.cerrar_semana(cur, SEMANA)
    debe(r["calculado"] == "No cerrada" and r["bloqueantes"] == 2, "%s con %d bloqueantes nuevos abiertos (el 101 y el 203): No cerrada" % (SEMANA, r["bloqueantes"]))
    debe(r["heredados_b"] == hb0 and r["heredados_a"] == ha0, "los heredados van aparte y lo fabricado no los toca (%d bloqueantes y %d advertencias hasta esa semana)" % (r["heredados_b"], r["heredados_a"]))
    r = R.cerrar_semana(cur, SEMANA, "Ana Ejemplo", "Raúl Patrón")
    fila = q(cur, "SELECT estado, firma_analista, firma_gerente, inicio, fin FROM aud.cierre_semana WHERE semana_id = ?", SEMANA)[0]
    debe(r["estado"] == "No cerrada" and fila[0] == "No cerrada" and fila[1] is None, "con bloqueantes abiertos no hay firma que valga: No cerrada y sin firmas")
    debe(fila[3].weekday() == 0 and fila[4].weekday() == 4 and str(r["corte_ts"])[11:] == "18:00:00", "la semana va de lunes (%s) a viernes (%s) y corta a las 18:00" % (fila[3], fila[4]))
    fc = q(cur, "SELECT corte_ts, foto_ts, huella_conjunto, extracciones FROM foto.corte WHERE semana_id = ?", SEMANA)
    debe(bool(fc) and (fc[0][1] - fc[0][0]).seconds == 3600 and len(fc[0][2]) == 64, "foto.corte: la foto una hora despues del corte, con huella")

    print("\n-- Desaparecida: al dia siguiente el negativo se cubrio y el descuadre sigue --")
    foto(cur, DIA2, "DPE", 101, 4, 4, 1)
    foto(cur, DIA2, "DPE", 203, 10, 7.5)
    time.sleep(1.1)                                   # la corrida siguiente empieza en otro segundo
    inicio = dt.datetime.now().replace(microsecond=0)
    c = R.r08_r09_r13(cur, eid, DIA2)
    # Un rango que empieza el martes no cubre la semana entera: lo del lunes no
    # se miro, y no por eso desaparecio. El 01/10/2026 una corrida desde un
    # jueves marco 41 heredados de la semana como desaparecidos.
    debe(R.marcar_desaparecidas(cur, eid, "R08", inicio, DIA2.isoformat(), DIA2.isoformat()) == 0
         and q(cur, "SELECT estado FROM aud.hallazgo WHERE articulo_id = ? AND regla_id = 'R08'", ART)[0][0] == "Abierta",
         "un rango que empieza el martes no juzga la semana: nada desaparece")
    # ACOTADO a la semana fabricada: sin rango, la foto de enero de 2025 «no
    # vuelve a ver» los hallazgos reales de hoy y los marcaria desaparecidos.
    n = (R.marcar_desaparecidas(cur, eid, "R08", inicio, DIA1.isoformat(), DIA2.isoformat()) +
         R.marcar_desaparecidas(cur, eid, "R13", inicio, DIA1.isoformat(), DIA2.isoformat()))
    hz = {(r[0], r[1].strip()): r for r in q(cur, "SELECT almacen_id, regla_id, estado FROM aud.hallazgo WHERE articulo_id = ?", ART)}
    debe(n == 1 and hz[(101, "R08")][2] == "Desaparecida", "el negativo del 101 que nadie cerro queda «Desaparecida», no cerrado")
    debe(hz[(203, "R13")][2] == "Abierta", "el descuadre del 203 sigue abierto: la foto lo volvio a ver")
    debe(q(cur, "SELECT descuadre_nuevo FROM mod.der_saldo_estado WHERE fecha = ? AND articulo_id = ? AND almacen_id = 203", DIA2, ART)[0][0] == 0,
         "y ya no es «nuevo»: la foto anterior lo tenia")
    debe(q(cur, "SELECT COUNT(*) FROM aud.hallazgo_evento e JOIN aud.hallazgo h ON h.hallazgo_id = e.hallazgo_id WHERE h.articulo_id = ? AND e.accion = 'desaparece'", ART)[0][0] == 1,
         "con su evento en la bitacora")

    # Si la corrida lo vuelve a ver, no desaparecio: se reabre. Antes se quedaba
    # «Desaparecida» para siempre, fuera de la cuenta de la semana.
    h = q(cur, "SELECT empresa, semana_hecho FROM aud.hallazgo WHERE articulo_id = ? AND regla_id = 'R08'", ART)[0]
    r = R.registrar(cur, eid, {"regla_id": "R08", "severidad": "B", "empresa": h[0], "almacen_id": 101, "articulo_id": ART, "semana_hecho": h[1]})
    debe(r == "reabierto" and q(cur, "SELECT estado FROM aud.hallazgo WHERE articulo_id = ? AND regla_id = 'R08'", ART)[0][0] == "Reabierta",
         "un «Desaparecida» que la corrida vuelve a ver se reabre")
    cur.execute("UPDATE aud.hallazgo SET estado = 'Desaparecida' WHERE articulo_id = ? AND regla_id = 'R08'", ART)

    print("\n-- El cierre con lo nuevo resuelto: precierre, dos firmas, reapertura --")
    # Lo que queda abierto y no heredado es el descuadre del 203: se justifica, como haria el supervisor.
    cur.execute("UPDATE aud.hallazgo SET estado = 'Justificada', justificacion = 'banco: descuadre conocido', aprobado_por = 'banco' WHERE articulo_id = ? AND regla_id = 'R13'", ART)
    r = R.cerrar_semana(cur, SEMANA)
    debe(r["calculado"] == "Limpio" and r["estado"] == "Precierre", "sin bloqueantes nuevos y sin firmas: Precierre (calculado Limpio)")
    r = R.cerrar_semana(cur, SEMANA, "Ana Ejemplo", None)
    debe(r["estado"] == "Precierre", "con una sola firma sigue en Precierre")
    r = R.cerrar_semana(cur, SEMANA, "Ana Ejemplo", "Raúl Patrón")
    fila = q(cur, "SELECT estado, firma_analista, firma_gerente FROM aud.cierre_semana WHERE semana_id = ?", SEMANA)[0]
    debe(r["estado"] == "Limpio" and fila[0] == "Limpio" and fila[1] and fila[2], "con las dos firmas: Limpio, firmado por %s y %s" % (fila[1], fila[2]))
    # Una advertencia nueva: con excepciones solo con aprobacion de gerencia escrita.
    cur.execute("UPDATE aud.hallazgo SET estado = 'Abierta', severidad_actual = 'A' WHERE articulo_id = ? AND regla_id = 'R13'", ART)
    r = R.cerrar_semana(cur, SEMANA, "Ana Ejemplo", "Raúl Patrón")
    debe(r["calculado"] == "Con excepciones" and r["estado"] == "Precierre", "una advertencia abierta y sin aprobacion escrita: Precierre")
    r = R.cerrar_semana(cur, SEMANA, "Ana Ejemplo", "Raúl Patrón", "APROBADO por gerencia: descuadre en revision con Sistemas")
    fila = q(cur, "SELECT estado, aprobacion_excepciones FROM aud.cierre_semana WHERE semana_id = ?", SEMANA)[0]
    debe(r["estado"] == "Con excepciones" and fila[1] and fila[1].startswith("APROBADO"), "con la aprobacion escrita: Con excepciones")
    R.reabrir_semana(cur, SEMANA, "Ana Ejemplo", "llego un movimiento retrofechado")
    fila = q(cur, "SELECT estado, reabierta_por, reabierta_motivo, firma_analista FROM aud.cierre_semana WHERE semana_id = ?", SEMANA)[0]
    debe(fila[0] == "Reabierta" and fila[1] and fila[2] and fila[3], "reabierta con nombre y motivo, y la firma anterior queda escrita")

    limpiar(cur)
    cur.execute("UPDATE aud.ejecucion SET fin_ts = ?, estado = 'ok' WHERE ejecucion_id = ?", dt.datetime.now().replace(microsecond=0), eid)
    debe(q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE es_heredado = 0")[0][0] == nuevos0, "al final no queda nada fabricado (%d no heredados, como al empezar)" % nuevos0)
    debe(q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE estado = 'Desaparecida'")[0][0] == desap0,
         "y ningun hallazgo real quedo «Desaparecida» por culpa del banco (%d, como al empezar)" % desap0)
    debe(q(cur, "SELECT COUNT(*) FROM aud.cierre_semana WHERE semana_id = ?", SEMANA)[0][0] == 0, "ni queda escrito el cierre de prueba de %s" % SEMANA)

print("\n=== CIERRE: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
