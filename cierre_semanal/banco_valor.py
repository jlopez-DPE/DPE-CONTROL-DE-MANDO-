# -*- coding: utf-8 -*-
"""
banco_valor.py - Pruebas del dinero en riesgo, el ABC, las excepciones de
politica, la edad en horas habiles y las vistas ejecutivas.

  1. Las funciones puras: el ABC, el nivel de escalamiento.
  2. Las horas habiles, contra el calendario operativo de la base.
  3. registrar(): de donde sale el dinero de un hallazgo (dentro de una
     transaccion que se deshace: no deja nada escrito).
  4. Las excepciones: aislan, dejan evento, y al levantarse devuelven.
  5. Lo que hay en la base: cada hallazgo de la semana con su dinero y su
     tipo; el semaforo sin lo aislado; las vistas contra el bot.

    python banco_valor.py
"""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import notificar as N     # noqa: E402
import pulso as P         # noqa: E402
import reglas as R        # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


print("\n-- El ABC --")
c = R.clasificar_abc({"F1": 800.0, "F2": 150.0, "F3": 50.0, "F4": 0.0})
debe(c["F1"] == ("A", 80.0) and c["F2"][0] == "B" and c["F3"][0] == "C" and c["F4"] == ("C", 100.0),
     "800/150/50/0: la que hace el 80 % es A, la que llega al 95 % es B, el resto y lo que no vendio es C")
c = R.clasificar_abc({"X": 790.0, "Y": 30.0, "Z": 180.0})
debe(c["X"][0] == "A" and c["Z"][0] == "A" and c["Y"][0] == "C", "la familia que cruza el corte se queda del lado de arriba (79 % -> 97 %: A)")
debe(R.clasificar_abc({}) == {} and R.clasificar_abc({"S": 0.0})["S"][0] == "C", "sin ventas no se cae: todo es C")
c = R.clasificar_abc({"F1": 500.0, "F2": 500.0}, 50.0, 90.0)
debe(sorted(v[0] for v in c.values()) == ["A", "B"], "los cortes son parametro (50/90)")

print("\n-- El nivel de escalamiento --")
U = [24, 48, 72]
debe([R.nivel_de(h, U) for h in (0, 23.9, 24, 47.9, 48, 72, 500)] == [0, 0, 1, 1, 2, 3, 3], "24, 48 y 72 horas habiles: niveles 1, 2 y 3")

with B.conexion(autocommit=False) as con:
    cur = con.cursor()

    print("\n-- Las horas habiles --")
    hh = R.horas_habiles_fn(cur)
    D = dt.datetime
    debe(hh(D(2026, 10, 2, 13, 0), D(2026, 10, 5, 13, 0)) == 24.0, "del viernes a las 13:00 al lunes a las 13:00 son 24 horas habiles")
    debe(hh(D(2026, 10, 2, 13, 0), D(2026, 10, 4, 10, 0)) == 11.0, "el fin de semana no suma: viernes 13:00 a domingo 10:00 son 11")
    debe(hh(D(2026, 10, 3, 10, 0), D(2026, 10, 5, 8, 0)) == 8.0, "lo detectado un sabado empieza a contar el lunes a las 00:00")
    debe(hh(D(2026, 10, 5, 9, 0), D(2026, 10, 5, 9, 0)) == 0.0 and hh(D(2026, 10, 5, 9, 0), D(2026, 10, 5, 8, 0)) == 0.0 and hh(None, D(2026, 10, 5)) == 0.0,
         "sin tiempo transcurrido, o sin fecha, cero")
    debe(hh(D(2026, 9, 28, 0, 0), D(2026, 10, 5, 0, 0)) == 120.0, "una semana entera son cinco dias: 120 horas habiles")

    print("\n-- De donde sale el dinero de un hallazgo --")
    art, costo = cur.execute("""SELECT TOP 1 articulo_id, rd_costo FROM mod.fct_movimiento WHERE rd_costo > 100 AND borrado_en_origen_ts IS NULL
                                ORDER BY fecha_documento DESC, rowid_origen DESC""").fetchone()
    art, costo = R._txt(art), R.costo_de(cur, art)
    debe(costo is not None and costo > 0, "el ultimo costo del kardex de %s: RD$ %s" % (art, costo))
    debe(R.costo_de(cur, "NO-EXISTE-XYZ") is None and R.costo_de(cur, None) is None, "un articulo sin kardex no tiene costo, y no se inventa")
    eid = R.abrir_ejecucion(cur, tipo="verificacion", modo="marcha_blanca")
    sem = R._semana(dt.date.today())

    def nace(doc, **k):
        h = dict({"regla_id": "R05", "severidad": "B", "empresa": "DPE", "almacen_id": 101, "articulo_id": art, "documento_erp": doc,
                  "semana_hecho": sem, "detalle": "prueba"}, **k)
        R.registrar(cur, eid, h)
        return cur.execute("""SELECT rd_impacto, costo_unitario, tipo, tercero, clase_abc, hallazgo_id FROM aud.hallazgo
                              WHERE regla_id = 'R05' AND documento_erp = ? AND articulo_id = ?""", doc, art).fetchone()

    f = nace("BANCO-VAL-1", diferencia=-3.0, tipo="ENVÍO ABIERTO")
    debe(abs(float(f[0]) - round(3 * costo, 2)) < 0.01 and abs(float(f[1]) - costo) < 0.0001, "sin monto propio: |diferencia| x ultimo costo (3 x %s = RD$ %s)" % (costo, f[0]))
    debe(R._txt(f[2]) == "ENVÍO ABIERTO" and f[4] == R.abc_de(cur, art), "guarda el tipo que le dio la regla y el ABC del articulo (%s)" % f[4])
    f = nace("BANCO-VAL-2", diferencia=-3.0, rd_impacto=1234.5)
    debe(float(f[0]) == 1234.5, "si la regla trae su monto, se respeta")
    f = nace("BANCO-VAL-3", diferencia=-3.0, en_riesgo=10)
    debe(abs(float(f[0]) - round(10 * costo, 2)) < 0.01, "«en_riesgo» manda sobre la diferencia cuando las unidades en juego son otras")
    f4 = nace("BANCO-VAL-4", tercero="PROVEEDOR DE PRUEBA SRL")
    debe(f4[0] is None and R._txt(f4[3]) == "PROVEEDOR DE PRUEBA SRL", "sin unidades no hay monto (no se inventa); el tercero se guarda")
    f = nace("BANCO-VAL-1", diferencia=-5.0, tipo="ENVÍO ABIERTO")
    debe(abs(float(f[0]) - round(5 * costo, 2)) < 0.01, "al volver a verlo con otra cantidad, el dinero se actualiza")
    cur.execute("UPDATE aud.hallazgo SET estado = 'Desaparecida', nivel_escalamiento = 2 WHERE hallazgo_id = ?", f[5])
    f = nace("BANCO-VAL-1", diferencia=-2.0, tipo="ENVÍO CERRADO SIN REVERSO")
    fila = cur.execute("SELECT estado, nivel_escalamiento FROM aud.hallazgo WHERE hallazgo_id = ?", f[5]).fetchone()
    debe(fila[0] == "Reabierta" and fila[1] == 0 and abs(float(f[0]) - round(2 * costo, 2)) < 0.01 and R._txt(f[2]) == "ENVÍO CERRADO SIN REVERSO",
         "al reabrirse trae su dinero y su tipo de ahora, y su escalamiento empieza de cero")

    print("\n-- Las excepciones de politica --")
    antes = N.semana_actual(cur)
    cur.execute("""INSERT INTO ctl.excepcion (nombre, regla_id, tipo, almacen_id, tercero_like, motivo, vigente_desde, aprobado_por)
                   VALUES ('Excepcion de prueba', 'R05', NULL, NULL, 'PROVEEDOR DE PRUEBA%', 'banco', ?, 'banco')""", dt.datetime(2026, 1, 1))
    exc = cur.execute("SELECT MAX(excepcion_id) FROM ctl.excepcion").fetchone()[0]
    n = R.aplicar_excepciones(cur)
    fila = cur.execute("SELECT aislado_por FROM aud.hallazgo WHERE regla_id = 'R05' AND documento_erp = 'BANCO-VAL-4'").fetchone()
    otros = cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE aislado_por = ? AND documento_erp <> 'BANCO-VAL-4'", exc).fetchone()[0]
    debe(n >= 1 and fila[0] == exc and otros == 0, "aisla lo que cumple (regla y tercero) y nada mas")
    ev = cur.execute("""SELECT TOP 1 accion, detalle FROM aud.hallazgo_evento WHERE hallazgo_id = ? ORDER BY evento_id DESC""", f4[5]).fetchone()
    debe(ev[0] == "aisla" and "Excepcion de prueba" in ev[1], "y deja evento con el nombre de la excepcion")
    debe(R.aplicar_excepciones(cur) == 0, "correrlo otra vez no cambia nada")
    con_exc = N.semana_actual(cur)
    debe(con_exc["bloqueantes"] == antes["bloqueantes"] - 1, "lo aislado no cuenta para el semaforo: un critico menos")
    cur.execute("UPDATE aud.hallazgo SET nivel_escalamiento = 0, detectado_ts = ? WHERE documento_erp LIKE 'BANCO-VAL-%'", dt.datetime(2026, 9, 1))
    R.actualizar_edades(cur)
    niveles = {R._txt(r[0]): (r[1], float(r[2])) for r in cur.execute(
        "SELECT documento_erp, nivel_escalamiento, horas_habiles FROM aud.hallazgo WHERE documento_erp LIKE 'BANCO-VAL-%'").fetchall()}
    debe(niveles["BANCO-VAL-2"][0] == 3 and niveles["BANCO-VAL-2"][1] > 72 and niveles["BANCO-VAL-4"][0] == 0,
         "lo que lleva mas de 72 horas habiles sube a nivel 3; lo aislado no escala")
    debe(niveles["BANCO-VAL-1"][0] == 0 and niveles["BANCO-VAL-1"][1] < 1, "lo reabierto cuenta su edad desde que se reabrio, no desde que nacio")
    cur.execute("UPDATE ctl.excepcion SET vigente_hasta = ? WHERE excepcion_id = ?", dt.datetime(2026, 1, 2), exc)
    R.aplicar_excepciones(cur)
    fila = cur.execute("SELECT aislado_por FROM aud.hallazgo WHERE regla_id = 'R05' AND documento_erp = 'BANCO-VAL-4'").fetchone()
    debe(fila[0] is None and N.semana_actual(cur)["bloqueantes"] == antes["bloqueantes"], "al levantar la excepcion, el hallazgo vuelve al semaforo")
    con.rollback()

with B.conexion() as con:
    cur = con.cursor()
    debe(cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE documento_erp LIKE 'BANCO-VAL-%'").fetchone()[0] == 0
         and cur.execute("SELECT COUNT(*) FROM ctl.excepcion WHERE nombre = 'Excepcion de prueba'").fetchone()[0] == 0, "el banco no deja nada escrito")

    print("\n-- Lo que hay en la base --")
    AB = "h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')"
    total, sin_tipo = cur.execute("SELECT COUNT(*), SUM(CASE WHEN h.tipo IS NULL THEN 1 ELSE 0 END) FROM aud.hallazgo h WHERE " + AB).fetchone()
    debe(total > 0 and not sin_tipo, "cada hallazgo abierto de la semana tiene su tipo (%d)" % total)
    mal = cur.execute("""SELECT COUNT(*) FROM aud.hallazgo h WHERE """ + AB + """ AND h.regla_id IN ('R02', 'R03', 'R04', 'R05', 'R08', 'R12', 'R13')
                         AND h.costo_unitario IS NOT NULL AND h.diferencia IS NOT NULL
                         AND ABS(ISNULL(h.rd_impacto, -1) - ROUND(ABS(h.diferencia) * h.costo_unitario, 2)) > 0.02""").fetchone()[0]
    con_rd = cur.execute("SELECT COUNT(*) FROM aud.hallazgo h WHERE " + AB + " AND h.rd_impacto IS NOT NULL").fetchone()[0]
    debe(mal == 0 and con_rd > 0, "el dinero de cada uno es su diferencia por su costo (%d con monto)" % con_rd)
    criticos_sin = cur.execute("SELECT COUNT(*) FROM aud.hallazgo h WHERE " + AB + """ AND h.severidad_actual = 'B' AND h.rd_impacto IS NULL
                                  AND h.articulo_id IS NOT NULL AND h.diferencia IS NOT NULL""").fetchone()[0]
    print("     criticos con articulo y diferencia pero sin costo en el kardex: %d" % criticos_sin)
    fuera = cur.execute("""SELECT COUNT(*) FROM aud.hallazgo h WHERE h.estado IN ('Abierta', 'Reabierta', 'En investigacion') AND
                           ISNULL(h.aislado_por, 0) <> ISNULL((SELECT TOP 1 e.excepcion_id FROM ctl.excepcion e
                               WHERE e.regla_id = h.regla_id AND (e.tipo IS NULL OR e.tipo = h.tipo) AND (e.almacen_id IS NULL OR e.almacen_id = h.almacen_id)
                                 AND (e.tercero_like IS NULL OR h.tercero LIKE e.tercero_like)
                                 AND e.vigente_desde <= SYSDATETIME() AND (e.vigente_hasta IS NULL OR e.vigente_hasta > SYSDATETIME())
                               ORDER BY e.excepcion_id), 0)""").fetchone()[0]
    debe(fuera == 0, "lo aislado es exactamente lo que las excepciones vigentes dicen")

    print("\n-- Las vistas contra el bot --")
    sem = N.semana_actual(cur)
    abiertos = P.anotar_naturaleza(cur, P.hallazgos_abiertos(cur, sem["id"]))
    v = cur.execute("SELECT estado, criticos, observaciones, rd_perdida, en_espera, rd_en_espera, rd_vigilar FROM aud.vw_cierre_ejecutivo").fetchone()
    b, a = P.casos(abiertos)
    debe((v[1], v[2]) == (b, a), "vw_cierre_ejecutivo cuenta los mismos casos que el bot: %d criticos y %d observaciones" % (b, a))
    rd_bot, vg_bot = P.perdida(abiertos), P.a_vigilar(abiertos)
    debe(abs(float(v[3] or 0) - rd_bot) < 1.0 and abs(float(v[6] or 0) - vg_bot) < 1.0,
         "y la misma perdida (RD$ {:,.0f}) y lo mismo a vigilar (RD$ {:,.0f})".format(rd_bot, vg_bot))
    n_esp, rd_esp = P.en_espera(abiertos)
    debe(v[4] == n_esp and abs(float(v[5] or 0) - rd_esp) < 1.0, "y lo mismo en espera de politica: %d casos, RD$ %s" % (n_esp, "{:,.0f}".format(rd_esp)))
    v48 = cur.execute("SELECT criticos_mas_48h, criticos_mas_72h FROM aud.vw_cierre_ejecutivo").fetchone()
    debe(list(v48) == P.vencidos(abiertos)[1:], "y los mismos vencidos de mas de 48 y de 72 horas habiles: %s" % list(v48))
    debe(v[0] == sem["estado"], "el estado de la semana es el mismo en la vista y en las reglas: " + v[0])
    top = cur.execute("SELECT articulo_id, rd_en_riesgo FROM aud.vw_top_sku").fetchall()
    debe(len(top) <= 5 and all(float(top[i][1]) >= float(top[i + 1][1]) for i in range(len(top) - 1)), "vw_top_sku: los cinco articulos, de mayor a menor")

print("\n=== VALOR: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
