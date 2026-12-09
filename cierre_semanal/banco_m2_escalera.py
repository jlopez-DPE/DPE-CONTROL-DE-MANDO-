# -*- coding: utf-8 -*-
"""
banco_m2_escalera.py — El banco de m2_escalera.py (M2 bloque 3): la escalera y los plazos.

    .venv\\Scripts\\python.exe banco_m2_escalera.py

Dos partes:
  1. Sin base: los relojes (dias habiles, el reloj que se para, la cadena que sube, la firma que pasa al alterno) y lo que
     el motor (m2.decidir) deja hacer con la escalera.
  2. Contra la base del cierre, DENTRO DE UNA TRANSACCION QUE SE DESHACE AL FINAL: crea la capa (sql/15_m2.sql si falta y
     sql/16_m2_escalera.sql), corre la escalera con casos de mentira y una vuelta entera de m2_buzon.atender, y despues la
     escalera con los casos que el Centro de mando publico de verdad (solo cuentas). Al terminar no queda nada. No toca el
     SIC, ni Drive, ni el WMS.

No corre la parte 2 si el cierre esta corriendo (logs/ciclo.lock) ni cerca de sus vueltas. Cada consulta tiene freno de
20 segundos. Lo que imprime: OK/MAL y cuentas; ni nombres ni numeros de usuario de verdad (los de las pruebas son los de la
configuracion del clon, que ya estan en el plan).
"""
import contextlib
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

import base as B
import m2
import m2_buzon as MB
import m2_escalera as ME
import mando as M

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
FRENO_S = 20
fallas = 0


def cerca_de_la_vuelta(margen_s=180):
    """
    ¿Hay una vuelta del cierre corriendo, o la próxima arranca en menos de `margen_s`? Como antes_de_subir.js: la próxima es
    la última completa (logs/vueltas.json) más 30, 60... minutos; los pulsos cambian de minuto de un día a otro.
    """
    if (AQUI / "logs" / "ciclo.lock").exists():
        return True
    ahora = dt.datetime.now()
    try:
        v = json.loads((AQUI / "logs" / "vueltas.json").read_text(encoding="utf-8"))
        prox = dt.datetime.strptime(str(v["completa"]["inicio"])[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, KeyError, TypeError):
        return ahora.minute % 30 in range(9, 21)          # sin registro: el margen de siempre
    while prox <= ahora:
        prox += dt.timedelta(minutes=30)
    return (prox - ahora).total_seconds() < margen_s


def bien(cond, msg):
    global fallas
    print(("OK    " if cond else "MAL   ") + msg)
    if not cond:
        fallas += 1


def T(dia, hora=0, minuto=0):
    return dt.datetime(2026, 12, dia, hora, minuto)


def mins(t):
    return ME._min(t)


HABIL = {dt.date(2026, 12, 25): False}           # lunes a viernes, sin el 25 de diciembre
P = {"dias_dueno": 7.0, "dias_nivel": 3.0, "dias_firma": 2.0, "dias_investigar": 3.0, "dias_tanda": 20.0, "fecha_arranque": None}


def caso(**k):
    base = dict(almacen="202", dueno="2021", nivel4="2", nivel5="A11", encargado="2021", firma_titular="A11", firma_alterno="10",
                registra="2", registra_alterno="32", contaron={"2022"}, lineas=[("A1", 202, -3.0)])   # 4.6: con producto
    base.update(k)
    return m2.Caso("K", **base)


def pos(c, ahora, historia=(), **k):
    return ME.posicion(c, T(1, 10), list(historia), ahora, HABIL, P, **k)


def ev(t, accion, usuario, antes, despues):
    return (t, accion, usuario, antes, despues)


# ── 1. Sin base ──────────────────────────────────────────────────────────────
print("== 1. Los relojes (detectado el martes 01/12 a las 10:00)")
bien(ME.horas_habiles(T(4, 13), T(7, 13), HABIL) == 24.0, "del viernes 13:00 al lunes 13:00 hay 24 horas hábiles")
bien(ME.horas_habiles(T(24, 0), T(28, 0), HABIL) == 24.0, "el 25 de diciembre no cuenta (feriado del calendario)")

c = caso()
x = pos(c, T(9, 9))
bien((x.paso, x.nivel, x.tiene, mins(x.vence), x.marcado, x.actuan) == ("dueno", 3, "2021", "2026-12-10 10:00", False, ("2021",)),
     "a los 6 días sigue con su dueño, y vence a los 7 hábiles: el jueves 10/12 a las 10:00 (%r)" % x)
x = pos(c, T(10, 11))
bien((x.paso, x.nivel, x.tiene, mins(x.vence), x.actuan) == ("nivel", 4, "2", "2026-12-15 10:00", ("2021", "2")),
     "vencido: sube al Coordinador (nivel 4) con 3 días; el dueño y el Coordinador lo pueden mover (%r)" % x)
bien([(mins(a), b) for a, b, _ in x.cambios] == [("2026-12-10 10:00", "sube")], "la subida queda con la hora en que pasó de verdad")
x = pos(c, T(16, 9))
bien((x.paso, x.nivel, x.tiene, mins(x.vence)) == ("nivel", 5, "A11", "2026-12-18 10:00"), "vencido el nivel 4: sube al nivel 5 con 3 días (%r)" % x)
x = pos(c, T(21, 9))
bien((x.paso, x.nivel, x.tiene, x.marcado, mins(x.vence)) == ("nivel", 5, "A11", True, "2026-12-18 10:00")
     and [b for _, b, _ in x.cambios] == ["sube", "sube", "marcado"],
     "vencido el nivel 5: se queda con él, marcado (la Directiva se entera), con la hora en que venció (%r)" % x)
y = pos(c, T(23, 9))
bien([(a, b) for a, b, _ in y.cambios] == [(a, b) for a, b, _ in x.cambios], "dos vueltas distintas sacan las mismas horas: los eventos no se repiten")
x = pos(caso(nivel5=""), T(16, 9))
bien((x.paso, x.nivel, x.tiene, x.marcado) == ("nivel", 4, "2", True) and [b for _, b, _ in x.cambios] == ["sube", "marcado"],
     "un almacén sin nivel 5: lo que vence en el Coordinador se queda con él, marcado (%r)" % x)
x = pos(caso(dueno="2"), T(11, 9))
bien((x.paso, x.nivel, x.tiene) == ("nivel", 5, "A11") and x.cambios[0][2] == "al nivel 5: lo tiene el A11",
     "si el dueño es el Coordinador, sube directo al nivel 5 (%r)" % x)
x = pos(caso(dueno="2", nivel5=""), T(11, 9))
bien((x.paso, x.nivel, x.tiene, x.marcado) == ("dueno", 4, "2", True), "dueño Coordinador y sin nivel 5: se queda con él, marcado (%r)" % x)

print("== 1b. El reloj se para mientras espera a otra persona")
h = [ev(T(3, 10), "justificar", "2021", "abierto", "justificacion")]
x = pos(c, T(4, 9), h)
bien((x.paso, x.tiene, mins(x.vence)) == ("aprobar", "2", "2026-12-07 10:00"), "la justificación espera al Coordinador, 2 días (%r)" % x)
x = pos(c, T(8, 9), h)
bien((x.paso, x.tiene, x.marcado, x.vencio) == ("aprobar", "2", True, False), "la aprobación vencida no tiene alterno: se queda marcada (%r)" % x)
x = pos(caso(dueno="2", nivel4="2"), T(4, 9), [ev(T(3, 10), "justificar", "2", "abierto", "justificacion")])
bien(x.tiene == "1", "si justificó el Coordinador, la aprobación la tiene un Admin que no es él (%r)" % x)
h2 = h + [ev(T(7, 10), "devolver", "2", "justificacion", "abierto")]
x = pos(c, T(9, 9), h2)
bien((x.paso, x.tiene, mins(x.vence)) == ("dueno", "2021", "2026-12-14 10:00"),
     "devuelta: el dueño sigue con lo que le quedaba (gastó 2 días; le quedan 5 desde el lunes 07/12 a las 10:00) (%r)" % x)
x = pos(c, T(5, 12), [ev(T(1, 11), "recontar", "2021", "abierto", "en_recuento")])
bien((x.paso, mins(x.vence)) == ("dueno", "2026-12-10 10:00"), "el recuento no para el plazo (%r)" % x)

print("== 1c. Las firmas y su alterno")
hf = [ev(T(2, 10), "ajustar", "2021", "abierto", "ajuste_visto_bueno"), ev(T(2, 11), "visto_bueno", "2021", "ajuste_visto_bueno", "ajuste_segunda_firma")]
x = pos(c, T(3, 9), hf)
bien((x.paso, x.tiene, mins(x.vence), x.vencio, x.alterno) == ("firma", "A11", "2026-12-04 11:00", False, ""), "la segunda firma: el titular, 2 días (%r)" % x)
x = pos(c, T(4, 12), hf)
bien((x.paso, x.tiene, mins(x.vence), x.vencio, x.alterno, x.marcado) == ("firma", "10", "2026-12-08 11:00", True, "10", False)
     and [b for _, b, _ in x.cambios] == ["al_alterno"], "vencida: pasa al alterno con 2 días más, y sale como «firma vencida» (%r)" % x)
x = pos(c, T(9, 9), hf)
bien((x.tiene, x.marcado, x.vencio) == ("10", True, True) and [b for _, b, _ in x.cambios] == ["al_alterno", "marcado"],
     "si el alterno tampoco firma: se queda marcada (%r)" % x)
x = pos(caso(contaron={"A11"}), T(4, 12), hf)
bien((x.tiene, x.marcado, x.alterno) == ("10", True, ""), "si el titular contó, la tiene el alterno desde el principio, y al vencer se marca (%r)" % x)
x = pos(caso(firma_alterno="2"), T(4, 12), hf)
bien((x.tiene, x.marcado) == ("A11", True), "el Coordinador nunca firma: si es el alterno, no le pasa (%r)" % x)
x = pos(c, T(3, 9), hf[:1])
bien((x.paso, x.tiene, mins(x.vence)) == ("visto_bueno", "2021", "2026-12-04 10:00"), "el visto bueno: el Encargado, 2 días (%r)" % x)
x = pos(c, T(7, 9), hf[:1])
bien((x.paso, x.marcado, x.vencio) == ("visto_bueno", True, True), "el visto bueno vencido: marcado y «firma vencida» (no tiene alterno)")
hr = hf + [ev(T(3, 9), "firmar", "A11", "ajuste_segunda_firma", "ajuste_firmado")]
x = pos(c, T(4, 9), hr)
bien((x.paso, x.tiene, mins(x.vence)) == ("registrar", "2", "2026-12-07 09:00"), "«Ajustado en el SIC»: quien registra, 2 días (%r)" % x)
x = pos(c, T(7, 12), hr)
bien((x.tiene, x.alterno, x.vencio) == ("32", "32", True), "vencido el registro: pasa a su alterno (%r)" % x)
x = pos(c, T(10, 9), hr + [ev(T(8, 9), "ajustado_sic", "32", "ajuste_firmado", "ajustado")])
bien(x.paso == "terminado", "ajustado en el SIC: la escalera termina")
x = pos(c, T(4, 12), hf + [ev(T(4, 11, 30), "firmar", "10", "ajuste_segunda_firma", "ajuste_firmado")])
bien(x.paso == "registrar" and [b for _, b, _ in x.cambios] == ["al_alterno"], "lo que pasó en una firma ya cerrada queda en la historia (%r)" % x)
x = pos(c, T(7, 11), [ev(T(2, 10), "investigar", "2", "abierto", "en_investigacion")])
bien((x.paso, x.tiene, x.marcado) == ("investigar", "2", True) and mins(x.vence) == "2026-12-07 10:00",
     "la investigación del Coordinador: 3 días; vencida, marcada (%r)" % x)

print("== 1d. Devolver con plazo nuevo, tomarlo, rezago y política")
hd = [ev(T(11, 9), "devolver_plazo", "2", "abierto", "abierto")]
x = pos(c, T(15, 9), hd)
bien((x.paso, x.nivel, x.tiene, mins(x.vence), x.actuan) == ("dueno", 3, "2021", "2026-12-16 09:00", ("2021",)),
     "devuelto con plazo nuevo: vuelve al dueño con 3 días desde ese momento (%r)" % x)
x = pos(c, T(17, 9), hd)
bien((x.paso, x.nivel, x.tiene) == ("nivel", 4, "2") and [b for _, b, _ in x.cambios] == ["sube", "sube"], "si vuelve a vencer, sube otra vez (%r)" % x)
ht = [ev(T(16, 12), "tomar", "A11", "abierto", "abierto")]
x = pos(c, T(17, 9), ht)
bien((x.paso, x.nivel, x.tiene, mins(x.vence), x.actuan) == ("tomado", 5, "A11", "2026-12-21 12:00", ("A11",)),
     "tomado: el nivel 5 se queda como dueño, con 3 días, y solo él lo mueve (%r)" % x)
x = pos(c, T(22, 9), ht)
bien((x.paso, x.marcado) == ("tomado", True), "tomado y vencido: se queda con él, marcado")
x = pos(c, T(20, 9), rezago=True)
bien((x.paso, x.vence, x.marcado) == ("rezago", None, False), "el rezago no sube sin fecha de arranque")
P["fecha_arranque"] = dt.date(2026, 12, 8)
x = ME.posicion(c, dt.datetime(2026, 10, 1, 8), [], T(30, 9), HABIL, P, rezago=True)
bien((x.paso, mins(x.vence)) == ("dueno", "2027-01-06 00:00"), "con fecha de arranque: 20 días desde ella, sin el 25 de diciembre (%r)" % x)
x = ME.posicion(c, T(9, 10), [], T(10, 9), HABIL, P, rezago=True)
bien((x.paso, mins(x.vence)) == ("dueno", "2026-12-18 10:00"), "lo detectado después del arranque va con sus 7 días (%r)" % x)
P["fecha_arranque"] = None
bien(pos(c, T(20, 9), en_espera=True).paso == "espera", "lo que espera política no corre")
bien(pos(caso(dueno=""), T(20, 9)).paso == "sin_dueno", "sin dueño en «Quién responde»: no sube")
x = pos(c, T(12, 11))
bien(mins(pos(c, T(14, 9)).vence) == mins(x.vence) == "2026-12-15 10:00", "un sábado no corre: el plazo es el mismo el sábado y el lunes")

print("== 1e. Lo que el motor deja hacer con la escalera")
abierto, lo = m2.Estado(), lambda r: (r.aceptada, r.despues.estado, r.motivo)      # noqa: E731
en4, en5, en_dueno = pos(c, T(10, 11)), pos(c, T(16, 9)), pos(c, T(9, 9))
r = m2.decidir("recontar", "2", {"persona": "2024"}, c, abierto, esc=en4)
bien(r.aceptada and r.despues.estado == "en_recuento", "subido al nivel 4: el Coordinador puede recontar (lo del dueño)")
bien(m2.decidir("recontar", "2", {"persona": "2024"}, c, abierto).aceptada is False, "sin la escalera, como antes: solo el dueño")
bien(m2.decidir("recontar", "2021", {"persona": "2024"}, c, abierto, esc=en4).aceptada, "y el dueño también puede")
r = m2.decidir("devolver_plazo", "2", {"motivo": "tiene lo que necesita"}, c, abierto, esc=en4)
bien(r.aceptada and r.despues.estado == "abierto" and r.detalle == "tiene lo que necesita", "devolver con plazo nuevo: quien lo tiene, con motivo")
bien("Falta el motivo" in m2.decidir("devolver_plazo", "2", {}, c, abierto, esc=en4).motivo, "sin motivo no entra")
bien("quien tiene el caso ahora" in m2.decidir("devolver_plazo", "2021", {"motivo": "x"}, c, abierto, esc=en4).motivo, "el dueño no se lo devuelve a sí mismo")
bien("no ha subido" in m2.decidir("devolver_plazo", "2", {"motivo": "x"}, c, abierto, esc=en_dueno).motivo, "si no ha subido, no hay qué devolver")
bien("todavía no corre" in m2.decidir("devolver_plazo", "2", {"motivo": "x"}, c, abierto).motivo, "sin la escalera, no entra")
bien(lo(m2.decidir("tomar", "A11", {}, c, abierto, esc=en5))[:2] == (True, "abierto"), "tomarlo: el nivel 5, cuando le llegó")
bien("no ha llegado al nivel 5" in m2.decidir("tomar", "A11", {}, c, abierto, esc=en4).motivo, "antes de llegarle, no")
bien("el nivel 5" in m2.decidir("tomar", "2", {}, c, abierto, esc=en5).motivo, "otro que no es el nivel 5, no")
bien("ese paso" in m2.decidir("tomar", "A11", {}, c, m2.Estado("justificacion", justifico="2021"), esc=en5).motivo, "a mitad de una justificación, no")
ef = pos(c, T(4, 12), hf)
firma = m2.Estado("ajuste_segunda_firma")
bien(m2.decidir("firmar", "10", {}, c, firma, esc=ef).aceptada, "firma vencida: el alterno firma")
bien(m2.decidir("firmar", "A11", {}, c, firma, esc=ef).aceptada, "y el titular todavía puede")
bien(m2.decidir("firmar", "10", {}, c, firma, esc=pos(c, T(3, 9), hf)).aceptada is False, "antes de vencer, el alterno no")
bien(m2.decidir("firmar", "10", {}, c, firma).aceptada is False, "sin la escalera, el alterno no")
bien(m2.decidir("devolver", "10", {"motivo": "no cuadra"}, c, firma, esc=ef).aceptada, "el alterno también puede devolverlo")
er = pos(c, T(7, 12), hr)
r = m2.decidir("ajustado_sic", "32", {"documento": "123"}, c, m2.Estado("ajuste_firmado"), lambda k, d: (True, ""), esc=er)
bien(r.aceptada and r.despues.estado == "ajustado", "registro vencido: lo registra su alterno")
tomado = pos(c, T(17, 9), ht)
bien(m2.decidir("justificar", "A11", {"causa": "x"}, c, abierto, esc=tomado).aceptada
     and m2.decidir("justificar", "2021", {"causa": "x"}, c, abierto, esc=tomado).aceptada is False, "tomado: solo el nivel 5 hace lo del dueño")

# ── 2. Contra la base, en una transacción que se deshace ─────────────────────
ahora = dt.datetime.now()
if cerca_de_la_vuelta():
    print("\nLa parte 2 no corre ahora: el cierre está corriendo o está por arrancar. Vuelve a correrlo en unos minutos.")
    print("\nFALLAS: %d" % fallas if fallas else "\nSOLO LA PARTE 1: sin fallas")
    sys.exit(1 if fallas else 2)

print("== 2. Contra la base del cierre (todo se deshace al final)")


def lotes(nombre):
    texto = (AQUI / "sql" / nombre).read_text(encoding="utf-8")
    return [x.strip() for x in re.split(r"(?im)^\s*GO\s*$", texto) if x.strip()]


pila = contextlib.ExitStack()
con = pila.enter_context(B.conexion(autocommit=False))
con.timeout = FRENO_S
cur = con.cursor()
habia = cur.execute("SELECT OBJECT_ID('m2.escalera')").fetchone()[0] is not None
try:
    if cur.execute("SELECT SCHEMA_ID('m2')").fetchone()[0] is None:
        for lote in lotes("15_m2.sql"):
            cur.execute(lote)
    if not habia:
        with tempfile.TemporaryDirectory() as t:
            out = MB.atender(cur, t, {"casos": []}, {})
            bien(out["m2"]["escalera"]["estado"] == "sin_capa" and "falta la capa (sql/16_m2_escalera.sql)" in MB.nota(out),
                 "sin 16_m2_escalera.sql: la escalera no corre y la línea lo dice")
    for _ in range(2):              # dos veces: se puede correr las veces que haga falta
        for lote in lotes("16_m2_escalera.sql"):
            cur.execute(lote)
    bien(ME.hay_capa(cur), "la capa de la escalera se crea (y se puede volver a correr)")
    nulo = cur.execute("SELECT COLUMNPROPERTY(OBJECT_ID('m2.evento'), 'accion_id', 'AllowsNull')").fetchone()[0]
    bien(nulo == 1, "m2.evento acepta eventos sin acción (los que pone el cierre)")

    p = ME.parametros(cur, "prueba")
    bien(p["dias_dueno"] == 7 and p["dias_nivel"] == 3 and p["dias_firma"] == 2 and p["dias_tanda"] == 20, "los plazos de siempre: 7, 3, 2 y 20")
    cur.execute("DELETE FROM m2.parametro WHERE origen = 'original'")
    cur.execute("INSERT INTO m2.parametro (origen, clave, valor) VALUES ('original', 'fecha_arranque', '08/12/2026')")
    bien(ME.parametros(cur, "original")["fecha_arranque"] == dt.date(2026, 12, 8), "la fecha de arranque se lee de su capa (dd/mm/aaaa o aaaa-mm-dd)")
    cur.execute("DELETE FROM m2.parametro WHERE origen = 'original'")

    # 2b. la escalera con casos de mentira, en «original» (vacío en el clon)
    cur.execute("DELETE FROM m2.escalera WHERE origen = 'original'")
    cur.execute("DELETE FROM m2.evento WHERE origen = 'original'")
    habil = M.calendario(cur)
    casos = [{"id": "BANCO-E1", "almacen": 202, "dueno": "2021", "detectado": "2026-12-01 10:00", "rezago": False, "en_espera_de": ""},
             {"id": "BANCO-E2", "almacen": 202, "dueno": "2021", "detectado": "2026-12-09 10:00", "rezago": False, "en_espera_de": ""},
             {"id": "BANCO-E3", "almacen": 202, "dueno": "2021", "detectado": "2026-10-01 10:00", "rezago": True, "en_espera_de": ""},
             {"id": "BANCO-E4", "almacen": 202, "dueno": "2021", "detectado": "2026-12-01 10:00", "rezago": False, "en_espera_de": "política"}]
    config = {"202": {"Nivel4": "2", "Nivel5": "A11", "FirmaTitular": "A11", "FirmaAlterno": "10", "FirmaDesde": "", "RegistraSIC": "2",
                      "RegistraSICAlterno": "32"}}
    tabla = {"areas": {(M.sin_tildes("Inventario"), "202"): {"dueno": "2021"}}, "config": {"202": {"nivel4": "2"}}}
    ctx = MB.contexto_de({"casos": casos}, tabla, config, {}, {}, 5000)
    pe = dict(ME.parametros(cur, "original"), fecha_arranque=None)
    e = ME.escalar(cur, "original", casos, ctx, dt.datetime(2026, 12, 11, 9, 0), habil, pe)
    pasos = {k: (v.paso, v.nivel, v.tiene) for k, v in e["casos"].items()}
    bien(pasos == {"BANCO-E1": ("nivel", 4, "2"), "BANCO-E2": ("dueno", 3, "2021"), "BANCO-E3": ("rezago", 3, "2021"), "BANCO-E4": ("espera", 0, "")},
         "una vuelta: el vencido sube, el nuevo sigue, el rezago y la política no corren (%r)" % pasos)
    filas = cur.execute("SELECT caso, paso, nivel, tiene FROM m2.escalera WHERE origen = 'original' ORDER BY caso").fetchall()
    evs = cur.execute("SELECT caso, accion, usuario, ts, accion_id FROM m2.evento WHERE origen = 'original'").fetchall()
    bien(len(filas) == 4 and e["filas"] == 4, "cada caso queda en m2.escalera")
    bien(len(evs) == 1 and evs[0][1] == "sube" and evs[0][2] == "cierre" and evs[0][4] is None and evs[0][3] == dt.datetime(2026, 12, 10, 10, 0),
         "la subida queda en la historia, puesta por el cierre, a la hora en que venció")
    e = ME.escalar(cur, "original", casos, ctx, dt.datetime(2026, 12, 11, 9, 30), habil, pe)
    n = cur.execute("SELECT COUNT(*) FROM m2.evento WHERE origen = 'original'").fetchone()[0]
    bien(e["filas"] == 0 and n == 1 and e["suben"] == 0, "la vuelta siguiente: nada cambió, nada se reescribe ni se repite")
    e = ME.escalar(cur, "original", casos, ctx, dt.datetime(2026, 12, 21, 9, 0), habil, pe)
    acc = [r[0] for r in cur.execute("SELECT accion FROM m2.evento WHERE origen = 'original' AND caso = 'BANCO-E1' ORDER BY ts").fetchall()]
    bien(acc == ["sube", "sube", "marcado"] and e["casos"]["BANCO-E1"].marcado and e["filas"] >= 1,
         "con la PC apagada días: la vuelta siguiente pone lo que pasó, cada cosa a su hora (%r)" % acc)
    r = ME.resumen(e)
    bien(r["marcados"] == 1 and r["por_nivel"] == {"4": 1, "5": 1} and r["por_paso"] == {"nivel": 2, "rezago": 1, "espera": 1},
         "el resumen cuenta pasos, niveles y marcados (%r)" % r)

    # 2c. una vuelta entera con el buzón: devolver con plazo nuevo y tomarlo
    cur.execute("DELETE FROM m2.escalera WHERE origen = 'original'")
    cur.execute("DELETE FROM m2.evento WHERE origen = 'original'")
    cur.execute("DELETE FROM m2.accion WHERE origen = 'original'")
    cur.execute("DELETE FROM m2.caso WHERE origen = 'original'")

    def config_wms(carpeta):
        cols = ["AlmacenID", "Nivel4", "Nivel5", "FirmaTitular", "FirmaAlterno", "FirmaDesde", "RegistraSIC", "RegistraSICAlterno"]
        p = Path(carpeta) / M.ARCHIVO_WMS
        p.write_text(json.dumps({"hojas": {"WMS_Mando_Config": {"columnas": cols, "filas": [["202", "2", "A11", "A11", "10", "", "2", "32"]]}}}),
                     encoding="utf-8")

    def buzon(carpeta, filas):
        (Path(carpeta) / MB.ARCHIVO_BUZON).write_text(json.dumps({"formato": MB.FORMATO_BUZON, "origen": "original", "generado": "2026-12-11 10:00:00",
                                                                 "filas": filas}), encoding="utf-8")

    datos = {"casos": casos[:2], "montos": {"topes": [5000.0, 25000.0]}, "responsables": {"estado": "ok"}}
    # Pieza 4.6 (09/12/2026): sin producto no hay botón de recuento. Los casos inventados no tienen renglones en la base: se
    # les da uno aquí, sin tocarla (los demás, los de verdad).
    _renglones_de_verdad = MB.renglones_de_los_casos

    def _renglones_con_los_del_banco(cur_):
        r_ = _renglones_de_verdad(cur_)
        for c_ in casos:
            r_.setdefault(c_["id"], {"conteos": set(), "lineas": [("A1", 202, -3.0)]})
        return r_
    MB.renglones_de_los_casos = _renglones_con_los_del_banco
    with tempfile.TemporaryDirectory() as t:
        config_wms(t)
        buzon(t, [{"id": "E1", "ts": "2026-12-11 09:00:00", "usuario": "2", "caso": "BANCO-E1", "accion": "devolver_plazo", "datos": {"motivo": "con lo que falta"}},
                  {"id": "E2", "ts": "2026-12-11 09:05:00", "usuario": "2", "caso": "BANCO-E2", "accion": "devolver_plazo", "datos": {"motivo": "x"}},
                  {"id": "E3", "ts": "2026-12-11 09:10:00", "usuario": "A11", "caso": "BANCO-E1", "accion": "tomar", "datos": {}}])
        # la PC estuvo apagada: la escalera no se sabe todavía y la primera vuelta es a las 10:00 (el WMS dice que lo hizo a las 9:00)
        out = MB.atender(cur, t, datos, tabla, ahora=dt.datetime(2026, 12, 11, 10, 0))
        g, por = out["m2"], {a["id"]: a for a in out["m2"]["acciones"]}
        bien(g["estado"] == "ok" and por["E1"]["estado"] == "aceptada", "devolver con plazo nuevo entra: a las 9:00 el caso ya había subido al Coordinador")
        bien(por["E2"]["estado"] == "rechazada" and "no ha subido" in por["E2"]["motivo"], "en un caso que no ha subido, no entra y dice por qué")
        bien(por["E3"]["estado"] == "rechazada" and "nivel 5" in por["E3"]["motivo"], "tomarlo antes de que llegue al nivel 5: no")
        uno = {c["id"]: c for c in out["casos"]}["BANCO-E1"]
        bien((uno["m2_paso"], uno["m2_nivel"], uno["m2_tiene"], uno["m2_vence"], uno["m2_marcado"]) == ("dueno", 3, "2021", "2026-12-16 09:00", False),
             "vuelve al dueño con 3 días desde que se devolvió, y el caso lo lleva en el archivo (%r)" % ({k: v for k, v in uno.items() if k.startswith("m2_")},))
        bien(g["escalera"]["estado"] == "ok" and "escalera:" in MB.nota(out) and not any("monto" in k for k in uno if k.startswith("m2_")),
             "la línea de la salida dice cómo va la escalera, y lo que se publica no lleva montos (%s)" % MB.nota(out))
        # Pieza 4.2 (08/12/2026): los botones salen de la misma escalera. BANCO-E1 volvió al dueño con plazo nuevo; BANCO-E2
        # está con su dueño. El nivel 5 (A11) no tiene nada en ninguno de los dos: ninguno le ha llegado.
        dos = {c["id"]: c for c in out["casos"]}
        bien(uno["m2_puede"] == {"2021": ["recontar", "justificar", "ajustar"], "2": ["investigar"]} and uno["m2_contaron"] == []
             and "A11" not in dos["BANCO-E2"]["m2_puede"] and g["puede"]["casos"] == 2,
             "cada caso publicado dice quién puede qué con lo que dice la escalera (%r)" % (uno["m2_puede"],))
        acc = [r[0] for r in cur.execute("SELECT accion FROM m2.evento WHERE origen = 'original' AND caso = 'BANCO-E1' ORDER BY ts, evento_id").fetchall()]
        bien(acc == ["sube", "devolver_plazo"], "en la historia: la subida del 10/12 y la devolución (%r)" % acc)
        sin = MB.atender(cur, t, dict(datos, responsables={"estado": "ilegible"}), tabla, ahora=dt.datetime(2026, 12, 11, 10, 30))
        bien(sin["m2"]["escalera"]["estado"] == "sin_tabla" and "m2_paso" not in sin["casos"][0],
             "sin la tabla de «Quién responde» la escalera no corre (no se sabe a quién sube)")

    # 2d. la escalera con lo que el Centro de mando publicó de verdad (solo cuentas, en «prueba» y deshecho al final)
    carpetas = [str(x) for x in M.carpetas()]
    hechos = 0
    for n, carpeta in enumerate(carpetas, 1):
        archivo = Path(carpeta.strip()) / M.ARCHIVO
        if not archivo.is_file():
            continue
        pub = json.loads(archivo.read_bytes().decode("utf-8"))
        cfg = MB.config_de(carpeta.strip())
        ctx = MB.contexto_de(pub, M.leer_tabla(carpeta.strip()), cfg, {}, {}, 5000)
        pe = ME.parametros(cur, "prueba")
        e = ME.escalar(cur, "prueba", pub.get("casos") or [], ctx, dt.datetime.now(), habil, pe)
        r = ME.resumen(e)
        bien(len(e["casos"]) == len(pub.get("casos") or []), "carpeta %d: los %d casos publicados tienen su lugar en la escalera" % (n, len(e["casos"])))
        print("      carpeta %d hoy: por paso %s · por nivel %s · marcados %d · subirían en la primera vuelta %d" % (
            n, json.dumps(r["por_paso"], sort_keys=True), json.dumps(r["por_nivel"], sort_keys=True), r["marcados"], r["suben"]))
        # Pieza 4.2: quién puede qué, con los casos de verdad y quién contó de verdad (solo cuentas)
        t0 = dt.datetime.now()
        ren = MB.renglones_de_los_casos(cur)
        conteos = set()
        for c in pub.get("casos") or []:
            conteos |= (ren.get(c["id"]) or {}).get("conteos", set())
        ctx2 = MB.contexto_de(pub, M.leer_tabla(carpeta.strip()), cfg, ren, MB.quien_conto(cur, conteos), 5000)
        bot = MB.quien_puede(cur, "prueba", pub.get("casos") or [], ctx2, e["casos"])
        seg = (dt.datetime.now() - t0).total_seconds()
        con_algo = sum(1 for p, _ in bot.values() if p)
        personas = sorted({u for p, _ in bot.values() for u in p})
        texto = json.dumps({k: v for k, v in bot.items()})
        bien(len(bot) == len(pub.get("casos") or []) and con_algo > 0 and "RD$" not in texto and "monto" not in texto,
             "carpeta %d: %d de %d casos con alguna acción, para %d personas, en %.1f s; sin montos" % (n, con_algo, len(bot), len(personas), seg))
        bien(seg < 20, "carpeta %d: quién puede qué tarda menos de 20 s (%.1f s)" % (n, seg))
        hechos += 1
    bien(hechos > 0, "se probó con lo publicado de verdad en %d carpeta(s)" % hechos)
finally:
    con.rollback()
    pila.close()

with B.conexion() as con2:
    queda = con2.cursor().execute("SELECT OBJECT_ID('m2.escalera')").fetchone()[0] is not None
bien(queda == habia, "al terminar, la base queda como estaba (m2.escalera %s)" % ("sigue" if habia else "no quedó"))

print()
if fallas:
    print("FALLAS: %d" % fallas)
    sys.exit(1)
print("TODO BIEN")
