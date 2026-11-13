# -*- coding: utf-8 -*-
"""
banco_ajustes.py - Pruebas de control_ajustes.py y de R01, R10, R11, R14 y R15.

  1. Las funciones puras, con casos donde la respuesta se sabe.
  2. PARIDAD del criterio «auditable» con el Expediente del WMS: las mismas
     observaciones reales que se juzgaron alla el 21/09 (sim_obs.json ->
     sim_auditable.json, hecho con _expAuditable) juzgadas aqui.
  3. Lo que las reglas escribieron en la base, contra la base misma.

    python banco_ajustes.py [ruta de las grabaciones]
"""
import datetime as dt
import io
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B               # noqa: E402
import control_ajustes as K    # noqa: E402

GRABACIONES = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"C:\Users\Owner\AppData\Local\Temp\claude\C--Users-Owner-Desktop-App-investigacion-Productos"
    r"\f9672b0c-5e0b-43ec-bc4b-9031df71f570\scratchpad")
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


D = dt.date

print("\n-- ¿Auditable? --")
debe(K.auditable("", 17)[0] is False, "sin observacion: no")
debe(K.auditable("ajuste de inventario", 17)[0] is False, "«ajuste de inventario»: una plantilla, no")
debe(K.auditable("Cruce encontrado en el conteo CIC-20260930-1527", 18)[0] is True, "cita el conteo del WMS: si")
debe(K.auditable("En la Recepcion #10104525 no se realizo la entrada de la bonificacion", 17)[0] is True, "cita el documento que lo motiva: si")
debe(K.auditable("se rompieron dos fardos al bajar la paleta del camion de Plastifar", 18)[0] is True, "explica con detalle (seis palabras que dicen algo): si")
debe(K.auditable("cualquier cosa", 8)[0] is None, "una toma fisica no se juzga: el ERP no guarda motivo")
c = K.citas("Ajuste por hallazgo H40-0012 del conteo RCT-20260928-1015-22, ver 10102970")
debe(c["hallazgo"] == "H40-0012" and c["conteo"] == "RCT-20260928-1015-22", "saca el hallazgo citable y el conteo de la observacion")

print("\n-- ¿Provisional? ¿De quien es el prestamo? --")
debe(K.es_provisional("ENTRADA PROVISIONAL PARA FACTURAR") and K.es_provisional("temporal hasta corregir") and not K.es_provisional("cruce de codigos"),
     "provisional, temporal, hasta corregir: si; un cruce: no")
debe(all(K.contraparte(t) == "DESECHABLES SM" for t in ("PRESTAMO A DESECHABLES S.M.", "prestamo desechables sm srl", "Devolucion de prestamo Desechable S M", "prestamo SM")),
     "Desechables SM, escrita de cuatro maneras, es la misma contraparte")
debe(K.contraparte("prestamo de mercancia") == "SIN IDENTIFICAR", "sin nombre: sin identificar")

print("\n-- El saldo de prestamos, FIFO en dinero --")
h = D(2026, 9, 30)
debe(K.saldo_fifo([(D(2026, 6, 1), 15, 1000), (D(2026, 7, 1), 16, 400)], h)[:2] == (600.0, 121), "presto 1,000 y le devolvieron 400: le deben 600, y el tramo vivo es del 01/06 (121 dias)")
debe(K.saldo_fifo([(D(2026, 6, 1), 16, 500), (D(2026, 7, 1), 15, 500)], h)[0] == 0.0, "le prestaron 500 y devolvio 500: cero, aunque sea otro producto y otra fecha")
s, v, cola = K.saldo_fifo([(D(2026, 5, 1), 15, 300), (D(2026, 6, 1), 15, 700), (D(2026, 7, 1), 16, 300)], h)
debe(s == 700.0 and cola[0][0] == D(2026, 6, 1), "la devolucion cancela el tramo MAS VIEJO: el que queda vivo es el del 01/06")
debe(K.saldo_fifo([(D(2026, 6, 1), 15, 300), (D(2026, 7, 1), 16, 800)], h)[0] == -500.0, "si devuelven de mas, el saldo cambia de signo: ahora se debe")
debe(K.saldo_fifo([(D(2026, 6, 1), 15, 300), (D(2026, 10, 5), 16, 300)], h)[0] == 300.0, "lo posterior al corte no cuenta")

print("\n-- El registro retrodatado --")
hab = lambda a, b: sum(1 for i in range((b - a).days) if (a + dt.timedelta(days=i + 1)).weekday() < 5)   # noqa: E731
foto = dt.datetime(2026, 9, 25, 19, 0)     # viernes 25/09, corte 18:00 + 1 h
debe(K.clasificar_retro(D(2026, 9, 24), dt.datetime(2026, 9, 24, 16, 0), foto, hab) is None, "registrado el mismo dia: al dia")
debe(K.clasificar_retro(D(2026, 9, 24), dt.datetime(2026, 9, 25, 9, 0), foto, hab) is None, "al dia habil siguiente: se tolera")
debe(K.clasificar_retro(D(2026, 9, 21), dt.datetime(2026, 9, 24, 9, 0), foto, hab) == "ATRASO", "tres dias habiles despues, dentro de la semana: atraso")
debe(K.clasificar_retro(D(2026, 9, 24), dt.datetime(2026, 9, 28, 10, 0), foto, hab) == "REABRE", "con fecha del jueves y registrado el lunes siguiente: reabre la semana")
debe(K.clasificar_retro(D(2026, 9, 25), dt.datetime(2026, 9, 25, 18, 30), foto, hab) is None, "el viernes a las 18:30, antes de la foto de las 19:00: entra")

print("\n-- Paridad de «auditable» con el Expediente del WMS --")
ruta = GRABACIONES / "sim_auditable.json"
if ruta.exists():
    docs = json.load(io.open(ruta, encoding="utf-8"))
    iguales, distintos = 0, []
    for d in docs:
        mio = K.auditable(d.get("obs") or "", int(d.get("clase") or 0))[0]
        if mio == d.get("auditable"):
            iguales += 1
        else:
            distintos.append((d.get("obs"), d.get("auditable"), mio))
    print("  %d observaciones reales: %d con el mismo veredicto (%.1f%%)" % (len(docs), iguales, 100.0 * iguales / max(len(docs), 1)))
    for o, a, m in distintos[:5]:
        print("     difiere: WMS %s, aqui %s · «%s»" % (a, m, str(o)[:90]))
    debe(iguales >= 0.98 * len(docs), "al menos el 98% igual al veredicto del WMS")
else:
    print("  (no esta sim_auditable.json)")

print("\n-- Lo que las reglas dejaron en la base --")
with B.conexion() as con:
    cur = con.cursor()
    m = q(cur, "SELECT COUNT(*), SUM(CASE WHEN transaccion_id IS NOT NULL THEN 1 ELSE 0 END) FROM mod.fct_movimiento WHERE clase_id IN (17,18,19) AND fecha_documento >= '2026-01-01'")[0]
    debe(m[0] > 0 and m[1] >= 0.98 * m[0], "movimientos manuales de 2026 enlazados con su transaccion: %d de %d" % (m[1], m[0]))
    docs = q(cur, "SELECT COUNT(DISTINCT CAST(empresa AS varchar(3)) + '|' + CAST(documento AS varchar(30))) FROM mod.fct_movimiento WHERE clase_id IN (17,18,19) AND fecha_documento >= '2026-01-01' AND borrado_en_origen_ts IS NULL AND almacen_id IN (101,102,202,203)")[0][0]
    ctl = q(cur, "SELECT COUNT(*) FROM mod.der_ajuste_control WHERE fecha >= '2026-01-01'")[0][0]
    debe(ctl == docs, "der_ajuste_control: una fila por documento manual de 2026 (%d)" % docs)
    debe(q(cur, """SELECT COUNT(*) FROM aud.hallazgo h JOIN mod.der_ajuste_control c ON c.empresa = h.empresa AND c.documento = h.documento_erp
                   WHERE h.regla_id = 'R10' AND h.severidad_actual = 'B' AND h.documento_erp NOT LIKE 'PAR-%' AND (c.rd_total <= 1000 OR c.aprobacion_id IS NOT NULL)""")[0][0] == 0,
         "R10 bloqueante por documento solo si pasa de RD$ 1,000 y no tiene aprobacion")
    debe(q(cur, """SELECT COUNT(*) FROM aud.hallazgo h JOIN mod.der_ajuste_control c ON c.empresa = h.empresa AND c.documento = h.documento_erp
                   WHERE h.regla_id = 'R10' AND h.severidad_actual = 'A' AND c.auditable = 1""")[0][0] == 0,
         "R10 advertencia solo si el ajuste no es auditable")
    ab = q(cur, "SELECT COUNT(*) FROM mod.fct_transaccion WHERE es_vigente = 1 AND ISNULL(estado, '') <> 'Completa'")[0][0]
    debe(q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = 'R01' AND estado IN ('Abierta', 'Reabierta')")[0][0] == ab,
         "R01: un hallazgo por cada transaccion que sigue abierta (%d)" % ab)
    debe(q(cur, """SELECT COUNT(*) FROM aud.hallazgo h WHERE h.regla_id = 'R14' AND ABS(ISNULL(h.diferencia, 0)) < 1 AND ISNULL(h.rd_impacto, 0) < 500""")[0][0] == 0,
         "R14 solo con una unidad o mas, o RD$ 500 o mas")
    # El FIFO conserva el neto: el saldo es lo prestado menos lo devuelto.
    for emp, contra, saldo in q(cur, "SELECT s.empresa, s.contraparte, s.rd_saldo FROM mod.der_prestamo_saldo s WHERE s.semana_id = (SELECT MAX(semana_id) FROM mod.der_prestamo_saldo)"):
        neto = q(cur, "SELECT SUM(CASE WHEN clase_id = 15 THEN rd_valor ELSE -rd_valor END) FROM mod.fct_prestamo WHERE empresa = ? AND contraparte = ?", emp, contra)[0][0]
        debe(abs(float(saldo) - float(neto or 0)) < 0.05, "prestamos %s / %s: el saldo FIFO (RD$ %s) es lo prestado menos lo devuelto" % (emp.strip(), contra, "{:,.0f}".format(float(saldo))))
    debe(q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = 'R15' AND severidad_actual = 'B'")[0][0] ==
         q(cur, """SELECT COUNT(*) FROM aud.hallazgo h JOIN aud.hallazgo_evento e ON e.hallazgo_id = h.hallazgo_id AND e.accion = 'nace'
                   WHERE h.regla_id = 'R15' AND e.detalle LIKE '%la reabre%'""")[0][0],
         "R15 bloqueante = registrado despues de la foto de su semana")
    for rid in ("R01", "R10", "R11", "R14", "R15"):
        lb = q(cur, "SELECT heredados FROM aud.linea_base WHERE regla_id = ?", rid)
        n = q(cur, "SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = ? AND es_heredado = 1", rid)[0][0]
        debe(bool(lb) and lb[0][0] == n, "%s: linea base con %d heredados" % (rid, n))

print("\n=== AJUSTES: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
