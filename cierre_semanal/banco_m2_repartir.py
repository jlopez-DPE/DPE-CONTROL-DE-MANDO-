# -*- coding: utf-8 -*-
"""
banco_m2_repartir.py — El banco de la pieza 4.5 de M2 (08/12/2026): la fecha de arranque de cada capa y la decision de
politica.

    .venv\\Scripts\\python.exe banco_m2_repartir.py

Respuestas de quien opera del 08/12/2026 («a, a, b»): una sola fecha por capa (la de Repartir manda en la escalera y en las
portadas); «b» da 7 dias habiles desde la decision; en el clon, PRB1 a PRB3 tambien registran la decision.

Dos partes:
  1. Sin base: el motor (m2.decidir_politica), la escalera con una decision, la fecha de la tabla del WMS, la fecha de la
     capa en lo que se publica (mando.con_fecha) y la decision en lo que se publica (m2_buzon.aplicar_politica).
  2. Contra la base del cierre, DENTRO DE UNA TRANSACCION QUE SE DESHACE AL FINAL: con los casos de verdad, en la capa
     «original» (vacia en el clon), la fecha que llega del WMS, una decision «b», las que no entran, una «c», y lo que
     cuenta el cotejo con esas decisiones. Al terminar no queda nada. No toca el SIC, ni Drive, ni el WMS.

No corre la parte 2 si el cierre esta corriendo (logs/ciclo.lock) ni a menos de 3 minutos de su proxima vuelta. Cada consulta
tiene freno de 20 segundos. Lo que imprime: OK/MAL y cuentas; ni nombres ni numeros de usuario de verdad.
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


def bien(cond, msg):
    global fallas
    print(("OK    " if cond else "MAL   ") + msg)
    if not cond:
        fallas += 1


def cerca_de_la_vuelta(margen_s=180):
    """¿Hay una vuelta del cierre corriendo, o la próxima arranca en menos de `margen_s`? (como banco_m2_buzon.py)"""
    if (AQUI / "logs" / "ciclo.lock").exists():
        return True
    ahora = dt.datetime.now()
    try:
        v = json.loads((AQUI / "logs" / "vueltas.json").read_text(encoding="utf-8"))
        prox = dt.datetime.strptime(str(v["completa"]["inicio"])[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, KeyError, TypeError):
        return ahora.minute % 30 in range(9, 21)
    while prox <= ahora:
        prox += dt.timedelta(minutes=30)
    return (prox - ahora).total_seconds() < margen_s


HABIL = {dt.date(2026, 12, 25): False, dt.date(2027, 1, 1): False, dt.date(2027, 1, 4): False}
P = {"dias_dueno": 7.0, "dias_nivel": 3.0, "dias_firma": 2.0, "dias_investigar": 3.0, "dias_tanda": 20.0,
     "fecha_arranque": dt.date(2026, 12, 10)}


def T(dia, hora=0, minuto=0, mes=12):
    return dt.datetime(2026, mes, dia, hora, minuto)


# ── 1. Sin base ──────────────────────────────────────────────────────────────
print("== 1. El motor de la decisión de política")
uno = ["X1", "X2"]
bien(m2.decidir_politica("1", {"opcion": "b", "texto": "que las vea su dueño"}, "original", uno)[0], "el usuario 1, con b y su texto: entra")
bien(m2.decidir_politica("1", {"opcion": "C", "texto": "se aceptan por política"}, "original", uno)[:3] == (True, "", "c"), "c, aunque venga en mayúscula")
no = m2.decidir_politica("2", {"opcion": "b", "texto": "que las vea su dueño"}, "prueba", uno)
bien(not no[0] and "usuario 1" in no[1], "el usuario 2 (también Admin) no la registra: «%s»" % no[1])
bien(m2.decidir_politica("PRB1", {"opcion": "b", "texto": "que las vea su dueño"}, "prueba", uno)[0], "en el clon (capa de prueba), PRB1 sí")
bien(not m2.decidir_politica("PRB1", {"opcion": "b", "texto": "que las vea su dueño"}, "original", uno)[0], "en el original, PRB1 no")
bien(not m2.decidir_politica("1", {"opcion": "a", "texto": "que las vea su dueño"}, "original", uno)[0], "una opción que no es b ni c: no")
bien(not m2.decidir_politica("1", {"opcion": "b", "texto": "  corto   "}, "original", uno)[0], "un texto de menos de 10 letras: no")
bien(not m2.decidir_politica("1", {"opcion": "b", "texto": "que las vea su dueño"}, "original", [])[0], "un grupo sin casos que esperen: no")
bien(m2.grupo_de_accion("politica|7") == "7" and m2.grupo_de_accion("POLITICA|12") == "12" and m2.grupo_de_accion("R04|7") == ""
     and m2.grupo_de_accion("politica|x") == "", "el grupo sale del «caso» de la acción (politica|<número>)")
r = m2.decidir("justificar", "2021", {"causa": "x"}, m2.Caso("K", almacen="202", dueno="2021"), m2.Estado("aceptado"))
bien(r.aceptada is False and "aceptado por política" in r.motivo, "un caso aceptado por política ya no admite acciones: «%s»" % r.motivo)
bien("politica" not in m2.ACCIONES and m2.puede(m2.Caso("K", almacen="202", dueno="2021"), m2.Estado("aceptado")) == {},
     "la decisión no es una acción de caso: nadie la ve en los botones de un caso")

print("== 1b. La escalera con una decisión")
c = m2.Caso("K", almacen="202", dueno="2021", nivel4="2")
viejo = T(1, 10, mes=10)                          # detectado el 01/10: sin la decisión, entraría a la tanda del 10/12
x = ME.posicion(c, viejo, [], T(11, 9), HABIL, P, detectado=viejo)
bien(x.paso == "dueno" and ME._min(x.vence) == "2027-01-12 00:00", "sin decisión, lo de antes de la fecha va en la tanda: 20 días desde el 10/12 (%s)" % ME._min(x.vence))
hist = [(T(10, 9), m2.ACCION_POLITICA, "1", "abierto", "abierto")]
x = ME.posicion(c, viejo, hist, T(11, 9), HABIL, P, detectado=viejo)
bien((x.paso, x.tiene, ME._min(x.vence)) == ("dueno", "2021", "2026-12-21 09:00"),
     "con «b» el 10/12 a las 9:00: con su dueño, 7 días hábiles desde la decisión (%s)" % ME._min(x.vence))
x = ME.posicion(c, viejo, hist, T(22, 9), HABIL, P, detectado=viejo)
bien((x.paso, x.nivel, x.tiene) == ("nivel", 4, "2"), "si se le vencen, sube como cualquier caso (%r)" % x)
x = ME.posicion(c, viejo, [(T(10, 9), m2.ACCION_POLITICA, "1", "abierto", "aceptado")], T(11, 9), HABIL, P, detectado=viejo)
bien(x.paso == "terminado", "con «c»: terminado")
x = ME.posicion(c, viejo, [], T(11, 9), HABIL, P, en_espera=True, detectado=viejo)
bien(x.paso == "espera", "mientras espera, no corre")

print("== 1c. La fecha que manda el WMS en la tabla de «Quién responde»")
COLS = {"WMS_Mando_Areas": ["Area", "AlmacenID", "Dueno", "DuenoSinRecepcion", "Seguimiento"],
        "WMS_Mando_Config": ["AlmacenID", "Nivel4"], "WMS_Mando_SIC": ["UsuarioID", "Empresa", "UsuarioSIC", "Hasta"]}


def tabla_wms(carpeta, capa="no"):
    d = {"formato": M.FORMATO_WMS, "origen": "prueba", "generado": "2026-12-08 14:00:00", "generado_ms": 1,
         "hojas": {h: {"columnas": cols, "filas": [], "total": 0} for h, cols in COLS.items()}}
    if capa != "no":
        d["capa"] = capa
    (Path(carpeta) / M.ARCHIVO_WMS).write_text(json.dumps(d), encoding="utf-8")
    return M.leer_tabla(carpeta)


with tempfile.TemporaryDirectory() as t:
    x = tabla_wms(t)
    bien(x["estado"] == "ok" and x["trae_fecha"] is False and x["fecha_arranque"] is None, "un WMS de antes no trae la fecha: la capa sigue con la suya")
    x = tabla_wms(t, {"fecha_arranque": "2026-12-10"})
    bien(x["trae_fecha"] is True and x["fecha_arranque"] == dt.date(2026, 12, 10), "con la fecha: la trae")
    x = tabla_wms(t, {"fecha_arranque": ""})
    bien(x["trae_fecha"] is True and x["fecha_arranque"] is None, "vacía: la trae vacía (sin tanda)")
    x = tabla_wms(t, {"fecha_arranque": "10 de diciembre"})
    bien(x["estado"] == "ok" and x["trae_fecha"] is False, "mal escrita: como si no viniera (la tabla se lee igual)")
    bien(M.tabla_vacia("sin_tabla")["trae_fecha"] is False, "sin tabla: no trae fecha")

print("== 1d. La fecha de la capa y la decisión en lo que se publica")


def pub(id_, detectado, horas, espera="", **k):
    base = {"id": id_, "detectado": detectado, "horas": horas, "en_espera_de": espera, "edificio": "202", "area": "Logística",
            "critico": False, "vencido": horas >= 7 * 24, "rezago": False, "naturaleza": "por_cerrar", "monto": 100.0,
            "plazo": "2026-12-20 10:00", "con_responsable": False}
    base.update(k)
    return base


datos = {"revision": {"hora": "2026-12-11 09:00:00"}, "plazo_dias": 7, "rezago_dias": 10, "fecha_arranque": "",
         "montos": {"topes": [5000.0, 25000.0]},
         "casos": [pub("VIEJO", "2026-10-01 10:00", 900), pub("NUEVO", "2026-12-10 10:00", 23), pub("CASI", "2026-11-30 10:00", 200),
                   pub("XB", "2026-10-02 10:00", 0, "Compras sin recepción"), pub("XC", "2026-10-03 10:00", 0, "Compras sin recepción", monto=500.0),
                   pub("XQ", "2026-10-04 10:00", 0, "Compras sin recepción")]}
dec = {"XB": {"opcion": "b", "ts": T(10, 9)}, "XC": {"opcion": "c", "ts": T(10, 9)}}
d = MB.aplicar_politica(datos, dec, HABIL)
por = {c["id"]: c for c in d["casos"]}
bien("XC" not in por and len(d["casos"]) == 5, "con «c», el caso deja de publicarse")
bien(por["XB"]["en_espera_de"] == "" and por["XB"]["politica"] == "b" and por["XB"]["plazo"] == "2026-12-21 09:00"
     and por["XB"]["vence_en"] == 6 and por["XB"]["vencido"] is False, "con «b»: sale de la espera, con 7 días desde la decisión (%s, en %d días)" % (
         por["XB"]["plazo"], por["XB"]["vence_en"]))
bien(por["XQ"]["en_espera_de"] and "politica" not in por["XQ"], "lo que no tiene decisión sigue esperando")
f = M.con_fecha(d, dt.date(2026, 12, 10), {"202": 3})
por = {c["id"]: c for c in f["casos"]}
bien((por["VIEJO"]["rezago"], por["CASI"]["rezago"], por["NUEVO"]["rezago"], por["XB"]["rezago"], por["XQ"]["rezago"]) == (True, True, False, False, False),
     "con la fecha del 10/12: lo de antes va en la tanda (también lo del día a día), lo nuevo no, «b» y la espera tampoco")
k = f["kpi_edificio"]["202"]
bien((k["abiertos"], k["rezago"], k["del_dia"], k["en_espera_casos"], k["tanda_total"], k["tanda_cerrados"]) == (4, 2, 2, 1, 5, 3),
     "los indicadores salen con la fecha de la capa y su tanda (%r)" % ((k["abiertos"], k["rezago"], k["del_dia"], k["en_espera_casos"], k["tanda_total"]),))
bien(f["fecha_arranque"] == "2026-12-10" and [c["id"] for c in f["casos"]][-1] == "XQ" and f["repartir"][0]["rezago"] == 2,
     "y la fecha, el orden y el cuadro de Repartir")
s = M.con_fecha(d, None, None)
por = {c["id"]: c for c in s["casos"]}
bien((por["VIEJO"]["rezago"], por["CASI"]["rezago"], por["XB"]["rezago"]) == (True, False, False) and s["kpi_edificio"]["202"]["tanda_total"] == 0
     and s["fecha_arranque"] == "", "sin fecha: el rezago por edad (10 días), sin tanda")

print("== 1e. Lo de antes de los dueños, en mando.por_carpeta")
vistos = []


def pre_que_falla(cur, carpeta, datos, tabla):
    raise RuntimeError("algo se rompió")


def pre_bueno(cur, carpeta, datos, tabla):
    return {"datos": dict(datos, marca="pre")}


def m2_fn(cur, carpeta, d, t, previo=None):
    vistos.append((d.get("marca"), previo is not None))
    return d


base_datos = {"casos": [], "kpi_edificio": {"todos": {}}}
with tempfile.TemporaryDirectory() as t:
    M.por_carpeta(None, base_datos, [Path(t)], m2_fn=m2_fn, m2_pre=pre_que_falla)
    M.por_carpeta(None, base_datos, [Path(t)], m2_fn=m2_fn, m2_pre=pre_bueno)
    M.por_carpeta(None, base_datos, [Path(t)], m2_fn=lambda cur, c, d, t: vistos.append(("viejo", False)) or d)
bien(vistos == [(None, False), ("pre", True), ("viejo", False)],
     "si lo de antes falla, la carpeta sigue como si no estuviera; si sale, los dueños y M2 lo reciben; un m2_fn de antes sigue sirviendo (%r)" % vistos)

if "--sin-base" in sys.argv:
    print("\nFALLAS: %d" % fallas if fallas else "\nSOLO LA PARTE 1: sin fallas")
    sys.exit(1 if fallas else 0)
if cerca_de_la_vuelta():
    print("\nEl cierre está corriendo o su próxima vuelta arranca en menos de 3 minutos: la parte 2 no corre ahora.")
    print("FALLAS: %d" % fallas if fallas else "SOLO LA PARTE 1: sin fallas")
    sys.exit(1 if fallas else 2)

print("== 2. Contra la base del cierre (todo se deshace al final, en la capa «original»)")


def lotes(nombre):
    texto = (AQUI / "sql" / nombre).read_text(encoding="utf-8")
    return [x.strip() for x in re.split(r"(?im)^\s*GO\s*$", texto) if x.strip()]


def buzon_en(carpeta, filas, origen="original"):
    (Path(carpeta) / MB.ARCHIVO_BUZON).write_text(json.dumps({"formato": MB.FORMATO_BUZON, "origen": origen, "generado": "2026-12-08 14:00:00",
                                                             "filas": filas}), encoding="utf-8")


def politica(i, usuario, grupo, opcion, texto, ts):
    return {"id": "P45-%d" % i, "ts": ts.strftime("%Y-%m-%d %H:%M:%S"), "usuario": usuario, "caso": "politica|%s" % grupo,
            "accion": "politica", "datos": {"opcion": opcion, "texto": texto}}


pila = contextlib.ExitStack()
con = pila.enter_context(B.conexion(autocommit=False))
con.timeout = FRENO_S
cur = con.cursor()
try:
    if cur.execute("SELECT SCHEMA_ID('m2')").fetchone()[0] is None:
        for lote in lotes("15_m2.sql"):
            cur.execute(lote)
    if not ME.hay_capa(cur):
        for lote in lotes("16_m2_escalera.sql"):
            cur.execute(lote)
    for tabla_m2 in ("m2.escalera", "m2.evento", "m2.caso", "m2.accion", "m2.parametro"):
        cur.execute("DELETE FROM " + tabla_m2 + " WHERE origen = 'original'")
    # Lo que se publicaria: los casos de verdad, armados como en mando.armar (sin lo extra)
    p, habil = M.parametros(cur), M.calendario(cur)
    rev = M.revision(cur)
    ref = (rev or {}).get("inicio") or dt.datetime.now().replace(microsecond=0)
    crudos, detalle, nombres, exc = M.leer_casos(cur)
    casos = [M.armar_caso(c_, detalle.get(c_["caso"], []), ref, habil, p, nombres, exc) for c_ in crudos]
    datos = {"revision": {"hora": ref.strftime("%Y-%m-%d %H:%M:%S")}, "plazo_dias": p["plazo_dias"], "rezago_dias": p["rezago_dias"],
             "fecha_arranque": "", "casos": casos, "montos": M.tramos_de_monto(casos, p["topes"]), "kpi_edificio": M.kpi_edificio(casos, None),
             "repartir": M.cuadro_repartir(casos)}
    g = cur.execute("""SELECT TOP 1 aislado_por, COUNT(*) FROM aud.vw_caso WHERE aislado_por IS NOT NULL
                       GROUP BY aislado_por ORDER BY COUNT(*) DESC""").fetchone()
    if not g:
        bien(False, "hay al menos un grupo que espera política para probar la decisión (hoy no hay ninguno)")
        raise SystemExit(1)
    grupo, n_grupo = str(g[0]), int(g[1])
    carpetas = [c_ for c_ in M.carpetas() if (c_ / M.ARCHIVO_WMS).is_file()]
    tabla_real = M.leer_tabla(carpetas[0]) if carpetas else M.tabla_vacia("sin_tabla")
    fecha = dt.date(2026, 12, 10)
    tabla = dict(tabla_real, estado="ok", trae_fecha=True, fecha_arranque=fecha)
    ahora = dt.datetime.now().replace(microsecond=0)
    hace = ahora - dt.timedelta(minutes=5)

    with tempfile.TemporaryDirectory() as t:
        buzon_en(t, [politica(1, "5", grupo, "b", "que las revise su dueño", hace),
                     politica(2, "PRB1", grupo, "b", "que las revise su dueño", hace + dt.timedelta(seconds=10)),
                     politica(3, "1", grupo, "b", "que las revise su dueño", hace + dt.timedelta(seconds=20)),
                     politica(4, "1", grupo, "c", "se aceptan por política", hace + dt.timedelta(seconds=30)),
                     {"id": "P45-9", "ts": hace.strftime("%Y-%m-%d %H:%M:%S"), "usuario": "2", "caso": "R12|NADA", "accion": "investigar", "datos": {}}])
        previo = MB.antes(cur, t, datos, tabla, ahora=ahora)
        bien(previo["estado"] == "ok" and previo["origen"] == "original" and previo["tomadas"] == 4,
             "la vuelta toma solo las decisiones de política del buzón (%s, %d)" % (previo["estado"] + (": " + previo["falla"] if previo["falla"] else ""), previo["tomadas"]))
        bien(MB.leer_fecha(cur, "original") == fecha and previo["fecha"]["fuente"] == "tabla" and previo["fecha"]["cambio"] is True,
             "la fecha que trae la tabla queda como la de la capa (m2.parametro)")
        bien(previo["fecha"]["tanda_vence"] == "2027-01-12", "la tanda del 10/12 vence al terminar el 11/01/2027 (%s)" % previo["fecha"]["tanda_vence"])
        estados = {a: (e, (m or "")) for a, e, m in cur.execute(
            "SELECT buzon_id, estado, motivo FROM m2.accion WHERE origen = 'original'").fetchall()}
        bien(estados["P45-1"][0] == "rechazada" and "usuario 1" in estados["P45-1"][1], "el usuario 5 no la registra")
        bien(estados["P45-2"][0] == "rechazada", "PRB1 en el original no la registra")
        bien(estados["P45-3"][0] == "aceptada" and estados["P45-3"][1] == "%d casos" % n_grupo,
             "la del usuario 1 entra, con los %d casos del grupo (%s)" % (n_grupo, estados["P45-3"][1]))
        bien(estados["P45-4"][0] == "rechazada" and "ya no tiene casos" in estados["P45-4"][1], "una segunda decisión sobre el mismo grupo: no entra")
        bien("P45-9" not in estados, "lo que no es de política lo toma atender, no esto")
        evs = cur.execute("SELECT COUNT(*), MIN(despues), MAX(despues) FROM m2.evento WHERE origen = 'original' AND accion = 'politica'").fetchone()
        bien(tuple(evs) == (n_grupo, "abierto", "abierto"), "cada caso del grupo tiene su evento en la historia (%r)" % (tuple(evs),))
        d = previo["datos"]
        sal = [c_ for c_ in d["casos"] if c_.get("politica") == "b"]
        bien(len(sal) == n_grupo and all(not c_["en_espera_de"] and not c_["rezago"] for c_ in sal), "los %d salen de la espera y no van a la tanda" % len(sal))
        k = d["kpi_edificio"]["todos"]
        vivos = [c_ for c_ in d["casos"] if not c_["en_espera_de"]]
        antes_de = sum(1 for c_ in vivos if not c_.get("politica") and c_["detectado"][:10] < "2026-12-10")
        bien(k["rezago"] == antes_de and k["en_espera_casos"] == datos["kpi_edificio"]["todos"]["en_espera_casos"] - n_grupo
             and previo["fecha"]["tanda_casos"] == antes_de, "la tanda: %d casos detectados antes del 10/12; %d siguen esperando" % (k["rezago"], k["en_espera_casos"]))
        pol = previo["politica"]
        bien(pol["estado"] == "ok" and not any(x["grupo"] == grupo for x in pol["esperan"]) and len(pol["decididas"]) == 1
             and pol["decididas"][0]["opcion"] == "b" and pol["decididas"][0]["casos"] == n_grupo and pol["nuevas"]["aceptadas"] == 1
             and pol["nuevas"]["rechazadas"] == 3, "lo que vuelve al WMS: el grupo ya no espera y la decisión dice quién, cuándo y cuántos")
        # los dueños y la vuelta de M2 con lo de antes
        dr = M.con_responsables(d, tabla, {}, "")
        out = MB.atender(cur, t, dr, tabla, ahora=ahora, previo=previo)
        g2 = out["m2"]
        bien(g2["estado"] == "ok" and g2["tomadas"] == 5 and g2["fecha"]["fecha"] == "2026-12-10" and g2["politica"]["estado"] == "ok",
             "la vuelta de M2 recibe lo de antes: las 5 nuevas, la fecha y la política (%s)" % MB.nota(out))
        por = {c_["id"]: c_ for c_ in out["casos"]}
        uno = next((por[c_["id"]] for c_ in sal if por[c_["id"]].get("m2_paso")), None)
        decision = cur.execute("SELECT MIN(a.ts_wms) FROM m2.accion a WHERE a.origen = 'original' AND a.buzon_id = 'P45-3'").fetchone()[0]
        espera = ME._min(M.mover_habiles(decision, p["plazo_dias"] * 24.0, habil))
        bien(uno is None or (uno["m2_paso"] in ("dueno", "sin_dueno") and (uno["m2_paso"] == "sin_dueno" or uno["m2_vence"] == espera)),
             "en la escalera, un caso de la decisión va con su dueño y vence a los 7 días de la decisión (%s)" % (((uno["m2_paso"], uno["m2_vence"]) if uno else None),))
        tanda = next((c_ for c_ in out["casos"] if c_.get("rezago") and c_.get("m2_paso") == "dueno"), None)
        bien(tanda is None or tanda["m2_vence"] == "2027-01-12 00:00", "y uno de la tanda vence con la tanda (%s)" % (tanda and tanda["m2_vence"]))
        # la vuelta siguiente: la tabla ya no trae la fecha (un WMS de antes) y nada nuevo en el buzón
        previo2 = MB.antes(cur, t, datos, dict(tabla_real, estado="ok", trae_fecha=False, fecha_arranque=None), ahora=ahora + dt.timedelta(minutes=30))
        sal2 = [c_ for c_ in previo2["datos"]["casos"] if c_.get("politica") == "b"]
        bien(previo2["fecha"]["fuente"] == "guardada" and previo2["fecha"]["texto"] == "2026-12-10" and len(sal2) == n_grupo
             and previo2["tomadas"] == 0, "la vuelta siguiente sigue con la fecha guardada y con la decisión tomada")
        # el cotejo cuenta lo mismo con esas decisiones
        import cotejo_mando as CM
        pc = dict(p, fecha_arranque=fecha)
        b_ = CM.de_la_base(cur, pc, CM.politica_de(cur, "original", pc, ref))
        kk = previo2["datos"]["kpi_edificio"]["todos"]
        cifras = ("abiertos", "rezago", "del_dia", "vencidos", "en_espera_casos")
        base_ = (b_["todos"]["abiertos"], b_["todos"]["rezago"], b_["todos"]["del_dia"], b_["todos"]["vencidos"], b_["todos"]["espera_casos"])
        bien(tuple(kk[x] for x in cifras) == base_, "el cotejo, contado directo en la base, da lo mismo que lo publicado (%r)" % (base_,))

    # una «c» con un buzón nuevo, desde cero
    for tabla_m2 in ("m2.escalera", "m2.evento", "m2.caso", "m2.accion"):
        cur.execute("DELETE FROM " + tabla_m2 + " WHERE origen = 'original'")
    with tempfile.TemporaryDirectory() as t:
        buzon_en(t, [politica(5, "1", grupo, "c", "se aceptan por política", hace)])
        previo = MB.antes(cur, t, datos, tabla, ahora=ahora)
        ids = [c_["id"] for c_ in datos["casos"] if c_["en_espera_de"]]
        quedan = {c_["id"] for c_ in previo["datos"]["casos"]}
        acept = cur.execute("SELECT COUNT(*), SUM(valor_congelado) FROM m2.caso WHERE origen = 'original' AND estado = 'aceptado'").fetchone()
        monto = round(sum(abs(c_["monto"]) for c_ in datos["casos"] if c_["en_espera_de"] and c_["id"] in set(ids) - quedan), 2)
        bien(acept[0] == n_grupo and round(float(acept[1] or 0), 2) == monto and len(quedan) == len(datos["casos"]) - n_grupo,
             "con «c»: los %d quedan aceptados con su monto congelado y dejan de publicarse" % n_grupo)
        dec = previo["politica"]["decididas"]
        bien(len(dec) == 1 and dec[0]["opcion"] == "c" and round(dec[0]["monto"], 2) == monto, "la decisión lleva el monto aceptado, para la Directiva")
        r = m2.decidir("justificar", "1", {"causa": "x"}, m2.Caso(ids[0], almacen="202", dueno="1"), MB.estado_de(cur, "original", ids[0]))
        bien(r.aceptada is False, "y sobre un caso aceptado ya no entra ninguna acción")

    # en el clon (capa de prueba), PRB2 sí la registra (todo se deshace)
    with tempfile.TemporaryDirectory() as t:
        buzon_en(t, [politica(6, "PRB2", grupo, "b", "prueba de la decisión", ahora - dt.timedelta(seconds=5))], origen="prueba")
        ya = len(MB.decisiones_de(cur, "prueba"))
        previo = MB.antes(cur, t, datos, dict(tabla_real, estado="ok", trae_fecha=False, fecha_arranque=None), ahora=ahora)
        hecho = cur.execute("SELECT estado FROM m2.accion WHERE origen = 'prueba' AND buzon_id = 'P45-6'").fetchone()
        bien(previo["origen"] == "prueba" and hecho and (hecho[0] == "aceptada" or ya > 0),
             "en la capa de prueba, PRB2 registra la decisión (%s)" % (hecho[0] if hecho else "no llegó"))
finally:
    con.rollback()
    pila.close()

with B.conexion() as con2:
    n = con2.cursor().execute("SELECT COUNT(*) FROM m2.accion WHERE buzon_id LIKE 'P45-%'").fetchone()[0]
bien(n == 0, "al terminar, la base queda como estaba (ninguna acción del banco)")

print()
if fallas:
    print("FALLAS: %d" % fallas)
    sys.exit(1)
print("TODO BIEN")
