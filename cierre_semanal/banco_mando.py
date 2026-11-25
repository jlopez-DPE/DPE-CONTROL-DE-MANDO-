# -*- coding: utf-8 -*-
"""
banco_mando.py - Pruebas de lo que el cierre le publica al Centro de mando del WMS (mando.py, M1, 25/11/2026).

  1. Las piezas puras: el edificio, el «que paso», mover horas habiles (salta sabados y domingos, hacia adelante y hacia
     atras), dias habiles entre dos fechas, el tramo de monto.
  2. Un caso: vencido a los 7 dias habiles; lo que espera politica NO cuenta como vencido ni como rezago; rezago sin y con
     fecha de arranque.
  2b. «Criticos vencidos» no cuenta el rezago (decision del 25/11); el rezago va aparte, con sus criticos y su tanda.
  3. Los indicadores, el cuadro de repartir, los tramos y el movimiento, con casos de mentira.
  4. Escribir: completo o nada. Con la escritura cortada, el archivo anterior queda como estaba y no queda ningun temporal.
  5. Contra la base (solo lee): las cifras de kpi_edificio cuadran con la cuenta directa sobre aud.vw_caso; todo caso tiene
     su texto; nada lleva personas ni terceros.
  6. La vuelta: el paso «mando» va despues de las reglas; si no puede escribir, la vuelta termina con error y el latido lo
     lleva (completa_codigo); la corta no publica; --mostrar no escribe.

    python banco_mando.py        (no con una vuelta del cierre corriendo: logs/ciclo.lock)

No escribe en la base ni en la carpeta de Drive: los archivos van a una carpeta temporal.
"""
import datetime as dt
import io
import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B                  # noqa: E402
import ciclo as C                 # noqa: E402
import mando as M                 # noqa: E402
import reglas as R                # noqa: E402
import vigilante_salud as V       # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0
D = dt.datetime


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


if C.CANDADO.exists():
    print("hay una vuelta del cierre corriendo (logs/ciclo.lock): este banco no corre junto a ella")
    sys.exit(2)

print("\n-- 1. Las piezas puras --")
debe([M.edificio(x) for x in (101, 102, 202, 203, None, "", 301)] == ["101", "101", "202", "203", "sin", "sin", "301"],
     "el 101 y el 102 son un edificio; sin almacén, «sin»; un almacén nuevo sale con su número")
debe(M.que_paso("R05", "ENVÍO ABIERTO") == "Envío abierto con mercancía reservada" and M.que_paso("R12", "AJUSTE TARDÍO") == "Ajuste que llegó tarde al SIC"
     and M.que_paso("R04", "SIN REGISTRO WMS") == "Compra sin recepción en el WMS", "el «qué pasó» se busca sin tildes: lo escriba el motor como lo escriba")
debe(M.que_paso("R99", "ALGO NUEVO", {"R99": "Regla nueva"}) == "Regla nueva: algo nuevo" and M.que_paso("R98", None) == "R98",
     "un tipo que no se conoce sale con el nombre de su regla: ningún caso se queda sin texto")
debe(M.referencia("R04", "10104817", "") == "Entrada 10104817" and M.referencia("R04", "", "REC-20260929-1240-560") == "Recepción REC-20260929-1240-560"
     and M.referencia("R12", None, "RCT-20261120-1658-67") == "Recuento RCT-20261120-1658-67" and M.referencia("R13", None, None) == "",
     "la referencia: «Entrada 10104817», «Recepción REC-…», «Recuento RCT-…»; sin documento, vacía")
CAL = {dt.date(2026, 11, 9): False}       # un lunes feriado; lo demás, de lunes a viernes
debe(M.mover_habiles(D(2026, 11, 13, 13, 0), 168, {}) == D(2026, 11, 24, 13, 0), "viernes 13/11 a la 1:00 p. m. más 7 días hábiles: martes 24/11 a la 1:00 p. m.")
debe(M.mover_habiles(D(2026, 11, 14, 10, 0), 24, {}) == D(2026, 11, 17, 0, 0), "lo detectado un sábado empieza a contar el lunes a las 00:00")
debe(M.mover_habiles(D(2026, 11, 17, 13, 0), -24, {}) == D(2026, 11, 16, 13, 0) and M.mover_habiles(D(2026, 11, 16, 8, 0), -24, {}) == D(2026, 11, 13, 8, 0),
     "hacia atrás también salta el fin de semana: lunes 8:00 menos un día hábil es viernes 8:00")
debe(M.mover_habiles(D(2026, 11, 6, 12, 0), 24, CAL) == D(2026, 11, 10, 12, 0) and M.mover_habiles(D(2026, 11, 10, 12, 0), -24, CAL) == D(2026, 11, 6, 12, 0),
     "y un feriado del calendario: del viernes 6 al martes 10 hay un día hábil")
debe(M.mover_habiles(D(2026, 11, 16, 0, 0), -24, {}) == D(2026, 11, 13, 0, 0) and M.mover_habiles(D(2026, 11, 18, 9, 30), 0, {}) == D(2026, 11, 18, 9, 30),
     "justo a medianoche y con cero horas no se pierde")
debe([M.dias_habiles(dt.date(2026, 11, 13), dt.date(2026, 11, d), {}) for d in (13, 14, 16, 17, 12, 9)] == [0, 0, 1, 2, -1, -4],
     "días hábiles entre fechas: de viernes a lunes hay 1; hacia atrás, negativo")
debe([M.tramo(m, [5000, 25000]) for m in (0, None, 0.5, 5000, 5000.01, 25000, 25000.01, -30000)] == ["sin_monto", "sin_monto", "t1", "t1", "t2", "t2", "t3", "t3"],
     "los tramos de firma: hasta RD$5,000, hasta RD$25,000 y más; sin monto aparte")
debe(M.fecha_de("2026-12-01") == dt.date(2026, 12, 1) and M.fecha_de("01/12/2026") == dt.date(2026, 12, 1) and M.fecha_de("") is None and M.fecha_de("pronto") is None,
     "la fecha de arranque: vacía o mal escrita es «sin fecha»")

print("\n-- 2. Un caso: vencido, en espera y rezago --")
REF = D(2026, 11, 24, 16, 8)          # martes
P = {"plazo_dias": 7.0, "rezago_dias": 10.0, "fecha_arranque": None, "topes": [5000.0, 25000.0], "movimiento_dias": 10, "publicar": False}


def crudo(horas, **k):
    base = {"caso": "R12|X%s" % horas, "regla": "R12", "severidad": "B", "aislado_por": None, "almacen": 203, "documento": "", "conteo": "CIC-20261119-1",
            "tipo": "CONTEO SIN REFLEJO EN ERP", "renglones": 2, "monto": 1500.0, "detectado": M.mover_habiles(REF, -horas, {}), "horas": horas, "naturaleza": "perdida"}
    base.update(k)
    return base


DET = [{"area": "Inventario", "articulo": "A1", "nombre": "VASOS FOAM #12", "dif": -12.0, "rd": 1400.0, "responsable": ""},
       {"area": "Inventario", "articulo": "A2", "nombre": "BANDEJAS 17S", "dif": 1.0, "rd": 100.0, "responsable": ""}]
c = M.armar_caso(crudo(100.0), DET, REF, {}, P)
debe(not c["vencido"] and not c["rezago"] and c["vence_en"] == 3 and c["plazo"] == "2026-11-27 12:08", "a las 100 horas hábiles no está vencido: vence en 3 días hábiles (el viernes)")
debe(c["que"] == "Conteo con diferencia que no llegó al SIC" and c["edificio"] == "203" and c["area"] == "Inventario" and c["ref"] == "Cíclico CIC-20261119-1"
     and c["producto"] == "VASOS FOAM #12" and c["productos"] == 2 and c["dif"] == -12.0 and c["critico"] and c["naturaleza"] == "perdida" and c["monto"] == 1500.0
     and c["nivel_actual"] == 3 and c["en_espera_de"] == "" and not c["con_responsable"],
     "lleva su texto, edificio, área, referencia, el producto de más dinero, la diferencia, el monto y el nivel del dueño (3)")
debe(M.armar_caso(crudo(167.9), DET, REF, {}, P)["vencido"] is False and M.armar_caso(crudo(168.0), DET, REF, {}, P)["vencido"] is True,
     "vencido: desde las 168 horas hábiles (7 días)")
c = M.armar_caso(crudo(168.0), DET, REF, {}, P)
debe(c["vence_en"] == 0 and not c["rezago"], "el que cumple los 7 días hoy vence hoy, y todavía no es rezago")
c = M.armar_caso(crudo(200.0), DET, REF, {}, P)
debe(c["vencido"] and c["vence_en"] == -1 and c["plazo"] == "2026-11-23 08:08" and not c["rezago"], "a las 200 horas venció hace 1 día hábil (el lunes a las 8:08)")
c = M.armar_caso(crudo(220.0), DET, REF, {}, P)
debe(c["vencido"] and c["vence_en"] == -2 and c["plazo"] == "2026-11-20 12:08" and not c["rezago"], "a las 220 horas venció hace 2 días hábiles (el viernes, saltando el fin de semana)")
debe(M.armar_caso(crudo(239.9), DET, REF, {}, P)["rezago"] is False and M.armar_caso(crudo(240.0), DET, REF, {}, P)["rezago"] is True,
     "rezago sin fecha de arranque: desde los 10 días hábiles")
e = M.armar_caso(crudo(900.0, aislado_por=7, naturaleza="vigilar", regla="R04", tipo="SIN REGISTRO WMS"), DET, REF, {}, P, excepciones={7: "Compras del 202 sin recepción en el WMS"})
debe(e["vencido"] is False and e["rezago"] is False and e["en_espera_de"] == "Compras del 202 sin recepción en el WMS" and e["naturaleza"] == "por_cerrar",
     "lo que espera una decisión de política NO cuenta como vencido ni como rezago, tenga la edad que tenga")
PA = dict(P, fecha_arranque=dt.date(2026, 11, 20))
viejo, nuevo = M.armar_caso(crudo(30.0, detectado=D(2026, 11, 19, 17, 0)), DET, REF, {}, PA), M.armar_caso(crudo(500.0, detectado=D(2026, 11, 20, 8, 0)), DET, REF, {}, PA)
debe(viejo["rezago"] is True and nuevo["rezago"] is False and nuevo["vencido"] is True,
     "con fecha de arranque, rezago es lo detectado antes de esa fecha (aunque sea de ayer), y lo de después no lo es aunque esté vencido")
debe(M.armar_caso(crudo(900.0, aislado_por=7, detectado=D(2026, 10, 1, 9, 0)), DET, REF, {}, PA)["rezago"] is False, "y lo que espera política tampoco entra a la tanda")
debe(M.armar_caso(crudo(10.0, almacen=None), [], REF, {}, P)["edificio"] == "sin" and M.armar_caso(crudo(10.0), [], REF, {}, P)["area"] == "Sin área",
     "un caso sin almacén o sin renglones no se cae: «sin» y «Sin área»")
debe(M.armar_caso(crudo(10.0), [dict(DET[0], responsable="u7")], REF, {}, P)["con_responsable"] is True and "responsable" not in c and "tercero" not in c,
     "del responsable solo viaja si lo hay; ni su nombre ni el tercero van en el archivo")

print("\n-- 3. Los indicadores, el cuadro, los tramos y el movimiento --")
casos = [M.armar_caso(crudo(50.0, caso="a", monto=1000.0), DET, REF, {}, P),
         M.armar_caso(crudo(180.0, caso="b", monto=8000.0, severidad="A", naturaleza="vigilar"), DET, REF, {}, P),
         M.armar_caso(crudo(300.0, caso="c", monto=30000.0), DET, REF, {}, P),
         M.armar_caso(crudo(300.0, caso="d", monto=0.0, almacen=101, naturaleza="otro"), [dict(DET[0], area="Logistica")], REF, {}, P),
         M.armar_caso(crudo(900.0, caso="e", monto=50000.0, aislado_por=7, almacen=202, naturaleza="vigilar"), DET, REF, {}, P)]
k = M.kpi_edificio(casos)
debe(k["todos"]["abiertos"] == 4 and k["todos"]["en_espera_casos"] == 1 and k["todos"]["en_espera_rd"] == 50000.0 and k["202"]["abiertos"] == 0
     and k["202"]["en_espera_casos"] == 1, "lo que espera política no cuenta en abiertos: va en su propia cuenta")
debe(k["203"] == {"abiertos": 3, "criticos": 2, "vencidos": 2, "criticos_vencidos": 0, "rezago": 1, "del_dia": 2, "rezago_criticos": 1, "tanda_total": 0,
                  "tanda_cerrados": 0, "perdida_casos": 2, "perdida_rd": 31000.0, "por_cerrar_casos": 1, "por_cerrar_rd": 8000.0, "con_responsable": 0,
                  "en_espera_casos": 0, "en_espera_rd": 0.0},
     "por edificio: abiertos, críticos, vencidos, críticos vencidos (sin el rezago), el rezago con sus críticos y su tanda, pérdida y por cerrar por separado")
debe(set(k) == {"101", "202", "203", "todos"} and k["101"]["vencidos"] == 1 and k["todos"]["criticos_vencidos"] == 0 and k["todos"]["rezago_criticos"] == 2,
     "los tres edificios y el total: los dos críticos vencidos de aquí son rezago, así que no cuentan en el indicador")
del_dia = M.armar_caso(crudo(200.0, caso="f"), DET, REF, {}, P)               # crítico, vencido y del día a día
suave = M.armar_caso(crudo(200.0, caso="g", severidad="A"), DET, REF, {}, P)   # vencido del día a día, pero no crítico
kk = M.kpi_de(casos + [del_dia, suave])
debe(kk["criticos_vencidos"] == 1 and kk["vencidos"] == 5 and kk["rezago"] == 2 and kk["rezago_criticos"] == 2,
     "«críticos vencidos» cuenta solo lo crítico del día a día que pasó su plazo (1): ni el rezago ni lo que no es crítico")
debe(kk["tanda_total"] == 0 and kk["tanda_cerrados"] == 0, "sin fecha de arranque no hay tanda: total y cerrados van en 0")
kt = M.kpi_edificio(casos, {"203": 4, "101": 0, "sin": 2})
debe((kt["203"]["tanda_total"], kt["203"]["tanda_cerrados"], kt["203"]["rezago"]) == (5, 4, 1) and (kt["101"]["tanda_total"], kt["101"]["tanda_cerrados"]) == (1, 0)
     and (kt["202"]["tanda_total"], kt["202"]["tanda_cerrados"]) == (0, 0) and kt["sin"]["tanda_total"] == 2
     and (kt["todos"]["tanda_total"], kt["todos"]["tanda_cerrados"]) == (8, 6),
     "con fecha de arranque, la tanda de cada edificio es su rezago abierto más lo que ya se cerró; un edificio que solo tiene cerrados también sale")
debe(M.kpi_edificio(casos, {})["todos"]["tanda_total"] == 2 and M.kpi_edificio(casos, None)["todos"]["tanda_total"] == 0,
     "una tanda sin nada cerrado todavía es el rezago entero; sin tanda, 0")
cuadro = M.cuadro_repartir(casos)
debe([(x["area"], x["edificio"], x["casos"], x["rezago"], x["del_dia"], x["dias_mas_viejo"]) for x in cuadro] == [("Inventario", "203", 3, 1, 2, 12.5), ("Logística", "101", 1, 1, 0, 12.5)]
     and sum(x["casos"] for x in cuadro) == k["todos"]["abiertos"], "el cuadro área × edificio: casos, rezago, lo del día a día y los días del más viejo; suma los abiertos")
t = M.tramos_de_monto(casos, [5000.0, 25000.0])
debe(t["topes"] == [5000.0, 25000.0] and t["edificio"]["todos"] == {"sin_monto": 1, "t1": 1, "t2": 1, "t3": 1} and t["perdida"]["todos"] == {"sin_monto": 0, "t1": 1, "t2": 0, "t3": 1}
     and t["edificio"]["203"] == {"sin_monto": 0, "t1": 1, "t2": 1, "t3": 1}, "los casos por tramo de monto, en total, por edificio y solo la pérdida")
dias = [dt.date(2026, 11, 20), dt.date(2026, 11, 23)]
mov = M.armar_movimiento([(D(2026, 11, 20, 9, 0), "B", 203, 1, None), (D(2026, 11, 20, 10, 0), "A", 203, 0, D(2026, 11, 23, 9, 0)), (D(2026, 11, 23, 9, 0), "B", 101, 0, D(2026, 11, 23, 15, 0)),
                           (D(2026, 11, 2, 9, 0), "B", 102, 0, D(2026, 11, 23, 9, 30)), (D(2026, 11, 19, 9, 0), "B", 203, 2, None), (D(2026, 11, 21, 9, 0), "B", 203, 1, None)], dias)
debe(mov["dias"][0] == {"dia": "2026-11-20", "nacen": {"203": 2}, "nacen_criticos": {"203": 1}, "cierran": {}}
     and mov["dias"][1] == {"dia": "2026-11-23", "nacen": {"101": 1}, "nacen_criticos": {"101": 1}, "cierran": {"203": 1, "101": 2}}
     and mov["siguen"] == {"203": 1} and mov["siguen_criticos"] == {"203": 1} and (mov["desde"], mov["hasta"]) == ("2026-11-20", "2026-11-23"),
     "el movimiento: por día, cuántos nacen y cuántos se cierran (de cualquier edad), y cuántos de los nuevos siguen abiertos; lo de fuera de la ventana no cuenta")
debe(M.armar_movimiento([], []) == {"dias": [], "siguen": {}, "siguen_criticos": {}, "desde": "", "hasta": ""}, "sin días no se cae")

print("\n-- 4. Escribir: completo o nada --")
with tempfile.TemporaryDirectory() as tmp:
    carpeta = Path(tmp)
    uno = {"formato": 1, "casos": [{"id": "a", "que": "Compra sin recepción en el WMS"}], "revision": {"hora": "2026-11-24 16:08:00"}}
    ruta, n = M.escribir(uno, carpeta)
    antes = ruta.read_bytes()
    debe(ruta.name == "centro_mando.json" and json.loads(antes.decode("utf-8")) == uno and n == len(antes) and not list(carpeta.glob("*.tmp")),
         "escribe centro_mando.json entero, en UTF-8, y no deja el temporal")
    dos = {"formato": 1, "casos": [{"id": "a"}, {"id": "b"}]}
    real_replace = os.replace

    def se_corta(a, b):
        raise OSError("la carpeta de Drive se desconectó")
    os.replace = se_corta
    try:
        try:
            M.escribir(dos, carpeta)
            cortado = False
        except OSError:
            cortado = True
    finally:
        os.replace = real_replace
    debe(cortado and ruta.read_bytes() == antes and not list(carpeta.glob("*.tmp")),
         "si el cambio de nombre se corta, lanza, el archivo anterior queda como estaba y no queda ningún temporal")
    real_loads = M.json.loads
    M.json.loads = lambda s: {"formato": 1, "casos": []}          # como si el temporal hubiera quedado a medias
    try:
        try:
            M.escribir(dos, carpeta)
            a_medias = False
        except ValueError:
            a_medias = True
    finally:
        M.json.loads = real_loads
    debe(a_medias and ruta.read_bytes() == antes and not list(carpeta.glob("*.tmp")), "un temporal que no se lee como se escribió no reemplaza nada")
    try:
        M.escribir({"formato": 1, "casos": [object()]}, carpeta)
        no_serializa = False
    except TypeError:
        no_serializa = True
    debe(no_serializa and ruta.read_bytes() == antes and not list(carpeta.glob("*.tmp")), "algo que no se puede escribir en JSON tampoco toca el archivo")
    try:
        M.escribir(uno, carpeta / "no-existe")
        sin_carpeta = False
    except OSError as err:
        sin_carpeta = "no existe la carpeta" in str(err)
    debe(sin_carpeta and not (carpeta / "no-existe").exists(), "si la carpeta no existe (Drive cerrado) lanza y no inventa otra")
    ruta2, _ = M.escribir(dos, carpeta)
    debe(json.loads(ruta2.read_bytes().decode("utf-8")) == dos, "y la siguiente escritura buena reemplaza el archivo de un golpe")
debe(M.carpetas(' "G:\\a b" ; ;C:\\x ') == [Path("G:\\a b"), Path("C:\\x")] and M.carpetas("") == [] and M.carpetas(" ; ") == [],
     "MANDO_SALIDA: una carpeta o varias separadas por «;»")
debe(M.que_hacer(False, None, [Path("x")]) == ("apagado", []) and M.que_hacer(True, None, [Path("x")]) == ("publicar", [Path("x")]) and M.que_hacer(True, None, []) == ("falta", [])
     and M.que_hacer(False, "t", []) == ("publicar", [Path("t")]), "apagado no publica; prendido sin carpeta es falta de configuración; --salida escribe donde se le diga")

print("\n-- 5. Contra la base (solo lee) --")
with B.conexion() as con:
    cur = con.cursor()
    p = M.parametros(cur)
    datos = M.armar(cur, p=p)
    cuerpo = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    debe(set(datos) >= {"formato", "generado", "generado_ms", "revision", "fecha_arranque", "plazo_dias", "rezago_dias", "edificios", "areas", "casos", "kpi_edificio",
                        "movimiento", "repartir", "montos", "linea_base"} and datos["formato"] == M.FORMATO and json.loads(cuerpo)["formato"] == M.FORMATO,
         "el archivo trae la cabecera y los seis bloques, y se escribe en JSON (%d casos, %.0f KB)" % (len(datos["casos"]), len(cuerpo.encode("utf-8")) / 1024.0))
    rev = M.revision(cur)
    debe(datos["revision"]["ejecucion"] == rev["ejecucion"] and datos["revision"]["hora"] == rev["inicio"].strftime("%Y-%m-%d %H:%M:%S")
         and datos["revision"]["hora_ms"] == int(rev["inicio"].timestamp() * 1000) and datos["fecha_arranque"] == (p["fecha_arranque"].isoformat() if p["fecha_arranque"] else ""),
         "la cabecera lleva la hora y el número de la última revisión buena, y la fecha de arranque (hoy «%s»)" % datos["fecha_arranque"])
    n = cur.execute("SELECT COUNT(*) FROM aud.vw_caso").fetchone()[0]
    debe(len(datos["casos"]) == n and len({c["id"] for c in datos["casos"]}) == n, "un renglón por caso de aud.vw_caso (%d), sin repetir" % n)
    REZ = ("CAST(detectado_ts AS date) < '%s'" % p["fecha_arranque"].isoformat()) if p["fecha_arranque"] else ("horas_habiles >= %s" % (p["rezago_dias"] * 24))
    ED = "CASE WHEN almacen_id IN (101, 102) THEN '101' WHEN almacen_id IS NULL THEN 'sin' ELSE CAST(almacen_id AS varchar(5)) END"
    directo = {r[0]: r[1:] for r in cur.execute("""
        SELECT %s,
               SUM(CASE WHEN aislado_por IS NULL THEN 1 ELSE 0 END),
               SUM(CASE WHEN aislado_por IS NULL AND severidad = 'B' THEN 1 ELSE 0 END),
               SUM(CASE WHEN aislado_por IS NULL AND horas_habiles >= %s THEN 1 ELSE 0 END),
               SUM(CASE WHEN aislado_por IS NULL AND horas_habiles >= %s AND severidad = 'B' AND NOT (%s) THEN 1 ELSE 0 END),
               SUM(CASE WHEN aislado_por IS NULL AND severidad = 'B' AND %s THEN 1 ELSE 0 END),
               SUM(CASE WHEN aislado_por IS NULL AND %s THEN 1 ELSE 0 END),
               SUM(CASE WHEN aislado_por IS NULL AND naturaleza = 'perdida' THEN 1 ELSE 0 END),
               CAST(SUM(CASE WHEN aislado_por IS NULL AND naturaleza = 'perdida' THEN rd_en_riesgo ELSE 0 END) AS float),
               SUM(CASE WHEN aislado_por IS NULL AND naturaleza = 'vigilar' THEN 1 ELSE 0 END),
               CAST(SUM(CASE WHEN aislado_por IS NULL AND naturaleza = 'vigilar' THEN rd_en_riesgo ELSE 0 END) AS float),
               SUM(CASE WHEN aislado_por IS NOT NULL THEN 1 ELSE 0 END),
               CAST(SUM(CASE WHEN aislado_por IS NOT NULL THEN rd_en_riesgo ELSE 0 END) AS float)
        FROM aud.vw_caso GROUP BY %s""" % (ED, p["plazo_dias"] * 24, p["plazo_dias"] * 24, REZ, REZ, REZ, ED)).fetchall()}
    K = datos["kpi_edificio"]
    campos = ("abiertos", "criticos", "vencidos", "criticos_vencidos", "rezago_criticos", "rezago", "perdida_casos", "perdida_rd", "por_cerrar_casos", "por_cerrar_rd",
              "en_espera_casos", "en_espera_rd")
    malos = []
    for ed, fila in directo.items():
        for campo, valor in zip(campos, fila):
            if abs(float(K[ed][campo]) - float(valor or 0)) > (0.01 * max(1, K[ed]["abiertos"] + K[ed]["en_espera_casos"]) if campo.endswith("_rd") else 0):
                malos.append((ed, campo, K[ed][campo], valor))
    debe(not malos and set(directo) <= set(K), "kpi_edificio cuadra con la cuenta directa sobre aud.vw_caso, edificio por edificio (%s)%s"
         % (", ".join("%s: %d" % (e, K[e]["abiertos"]) for e in sorted(directo)), "" if not malos else " · NO CUADRA: %s" % malos[:4]))
    T = K["todos"]
    debe(T["abiertos"] == sum(K[e]["abiertos"] for e in directo) and abs(T["perdida_rd"] - sum(K[e]["perdida_rd"] for e in directo)) < 0.05
         and T["del_dia"] + T["rezago"] == T["abiertos"], "el total es la suma de los edificios, y día a día más rezago da los abiertos (%d = %d + %d)"
         % (T["abiertos"], T["del_dia"], T["rezago"]))
    debe(T["criticos_vencidos"] + T["rezago_criticos"] <= T["criticos"] and T["criticos_vencidos"] <= T["vencidos"] and T["rezago_criticos"] <= T["rezago"],
         "críticos vencidos sin el rezago: %d; el rezago aparte: %d casos, %d de ellos críticos" % (T["criticos_vencidos"], T["rezago"], T["rezago_criticos"]))
    if p["fecha_arranque"]:
        debe(all(K[e]["tanda_total"] == K[e]["rezago"] + K[e]["tanda_cerrados"] for e in K), "hay fecha de arranque: la tanda de cada edificio es su rezago más lo ya cerrado")
    else:
        debe(M.leer_tanda(cur, None) is None and all(K[e]["tanda_total"] == 0 and K[e]["tanda_cerrados"] == 0 for e in K),
             "sin fecha de arranque todavía no hay tanda: nada se cuenta como avance")
    # La tanda, como si el arranque hubiera sido hace 10 días hábiles: se lee de verdad, sin tocar el parámetro.
    ensayo = M.mover_habiles(rev["inicio"], -240.0, M.calendario(cur)).date()
    pe = dict(p, fecha_arranque=ensayo)
    crudos, det, nombres, exc = M.leer_casos(cur)
    de_ensayo = [M.armar_caso(c, det.get(c["caso"], []), rev["inicio"], M.calendario(cur), pe, nombres, exc) for c in crudos]
    cerrados = M.leer_tanda(cur, ensayo)
    ke = M.kpi_edificio(de_ensayo, cerrados)
    antes = cur.execute("""SELECT COUNT(*) FROM aud.vw_caso WHERE aislado_por IS NULL AND CAST(detectado_ts AS date) < ?""", ensayo).fetchone()[0]
    debe(ke["todos"]["rezago"] == antes and ke["todos"]["tanda_total"] == antes + sum(cerrados.values()) and ke["todos"]["tanda_cerrados"] == sum(cerrados.values())
         and all(v >= 0 for v in cerrados.values()),
         "con el arranque el %s, la tanda sería de %d casos: %d siguen abiertos y %d ya se cerraron" % (ensayo.strftime("%d/%m"), ke["todos"]["tanda_total"], antes, sum(cerrados.values())))
    sin_abiertos = cur.execute("""
        SELECT COUNT(*) FROM (SELECT """ + M.LLAVE + """ AS caso FROM aud.hallazgo h
                              WHERE h.es_heredado = 0 AND h.aislado_por IS NULL AND h.detectado_ts < ? GROUP BY """ + M.LLAVE + """
                              HAVING SUM(CASE WHEN h.estado IN """ + M.ABIERTOS + """ THEN 1 ELSE 0 END) = 0) x""", dt.datetime.combine(ensayo, dt.time())).fetchone()[0]
    debe(sum(cerrados.values()) <= sin_abiertos, "y los cerrados de la tanda son parte de los %d casos de antes de esa fecha que hoy no tienen nada abierto" % sin_abiertos)
    resp = cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE es_heredado = 0 AND estado IN " + M.ABIERTOS + " AND NULLIF(LTRIM(RTRIM(responsable)), '') IS NOT NULL").fetchone()[0]
    debe((T["con_responsable"] > 0) == (resp > 0), "casos con responsable: %d (en la base hay %d renglones con responsable)" % (T["con_responsable"], resp))
    espera = [c for c in datos["casos"] if c["en_espera_de"]]
    debe(all(not c["vencido"] and not c["rezago"] for c in espera) and len(espera) == T["en_espera_casos"],
         "los %d casos en espera de política no cuentan como vencidos ni como rezago" % len(espera))
    debe(all(c["que"] and c["edificio"] and c["area"] and c["detectado"] and c["plazo"] and c["nivel_actual"] == 3 for c in datos["casos"]),
         "todo caso lleva su «qué pasó», edificio, área, detectado, plazo y nivel del dueño")
    sin_texto = sorted({(c["regla"], c["tipo"]) for c in datos["casos"] if (c["regla"], M.sin_tildes(c["tipo"])) not in M.QUE_PASO})
    debe(not sin_texto, "todos los tipos de hoy tienen texto operativo propio%s" % ("" if not sin_texto else " · FALTAN: %s" % sin_texto))
    debe(all(not ({"tercero", "responsable", "proveedor", "cliente", "usuario"} & set(c)) for c in datos["casos"]) and '"tercero"' not in cuerpo,
         "ningún caso lleva tercero, responsable ni usuario")
    hh = R.horas_habiles_fn(cur)
    ref = rev["inicio"]
    desfase = []
    for c in datos["casos"][::7]:
        plazo = D.strptime(c["plazo"], "%Y-%m-%d %H:%M")
        resto = p["plazo_dias"] * 24 - c["horas"]
        medido = hh(ref, plazo) if resto >= 0 else -hh(plazo, ref)
        if abs(medido - resto) > 0.2:
            desfase.append((c["id"], resto, medido))
    debe(not desfase, "el plazo de cada caso queda a (7 días − su edad) horas hábiles de la revisión, medido con el calendario del cierre%s"
         % ("" if not desfase else " · %s" % desfase[:3]))
    vivos = [c for c in datos["casos"] if not c["en_espera_de"]]
    debe(all(c["vence_en"] <= 0 for c in vivos if c["vencido"]) and all(c["vence_en"] >= 0 for c in vivos if not c["vencido"]),
         "«vence en» nunca es positivo en un vencido ni negativo en uno que está en plazo")
    debe(sum(x["casos"] for x in datos["repartir"]) == T["abiertos"] and sum(x["rezago"] for x in datos["repartir"]) == T["rezago"],
         "el cuadro de repartir suma los abiertos y el rezago (%d celdas)" % len(datos["repartir"]))
    mt = datos["montos"]
    debe(sum(mt["edificio"]["todos"].values()) == T["abiertos"] and sum(mt["perdida"]["todos"].values()) == T["perdida_casos"] and mt["topes"] == p["topes"],
         "los tramos de monto suman los abiertos (%s) y la pérdida (%s)" % (mt["edificio"]["todos"], mt["perdida"]["todos"]))
    mv = datos["movimiento"]
    es_habil = M.es_habil_fn(M.calendario(cur))
    fechas = [dt.date.fromisoformat(x["dia"]) for x in mv["dias"]]
    debe(len(fechas) == p["movimiento_dias"] and fechas == sorted(fechas) and all(es_habil(f) and f < ref.date() for f in fechas),
         "el movimiento trae los últimos %d días hábiles completos antes de la revisión (%s a %s)" % (p["movimiento_dias"], mv["desde"], mv["hasta"]))
    nacen, cierran, siguen = (sum(sum(x[que].values()) for x in mv["dias"]) for que in ("nacen", "cierran", "nacen_criticos"))
    debe(nacen > 0 and sum(mv["siguen"].values()) <= nacen and siguen <= nacen, "nacieron %d, se cerraron %d y siguen abiertos %d de los nuevos" % (nacen, cierran, sum(mv["siguen"].values())))
    lb = datos["linea_base"]
    debe(lb["fecha"] == "23/11/2026" and lb["fuente"] and lb["metas"]["sin_contar"] == 0 and lb["metas"]["criticos_vencidos"] == 0 and lb["metas"]["con_responsable"] == 100
         and lb["total"]["merma_rd"] == sum(m["rd"] for m in lb["meses"]) and set(lb["edificio"]) == {"101", "202", "203"},
         "la línea base va fija, con su fecha (23/11/2026), su fuente y las tres metas nuevas; los meses suman la merma")

print("\n-- 6. La vuelta del cierre --")
corridos, normal = [], C._correr
codigos = {}


def de_mentira(nombre, args, log, esperas=None):
    corridos.append((nombre, args))
    return codigos.get(nombre, 0), ""


class Args:
    def __init__(self, **k):
        self.dia, self.corta, self.mostrar, self.forzar = k.get("dia", False), k.get("corta", False), k.get("mostrar", False), k.get("forzar", False)


C._correr = de_mentira
try:
    cod, pasos = C.vuelta_completa(Args(), None)
    debe([c[0] for c in corridos] == ["carga", "salud", "reglas", "mando", "mensaje", "bot"] and corridos[3] == ("mando", ["mando.py"]) and cod == 0 and pasos["mando"] == 0,
         "el Centro de mando se publica después de las reglas y antes del mensaje")
    del corridos[:]
    codigos["mando"] = 1
    cod, pasos = C.vuelta_completa(Args(), None)
    debe(cod == 1 and pasos == {"carga": 0, "salud": 0, "reglas": 0, "mando": 1, "mensaje": 0, "bot": 0} and [c[0] for c in corridos][-2:] == ["mensaje", "bot"],
         "si no puede escribir, la vuelta sigue (el mensaje y el bot salen) pero termina con error")
    with tempfile.TemporaryDirectory() as tmp:
        reg = Path(tmp) / "vueltas.json"
        C.anotar_vuelta("pulso", D(2026, 11, 25, 10, 38), D(2026, 11, 25, 10, 39, 5), cod, pasos, reg)
        h = V.horas_del_cierre(reg)
        debe(h["completa_codigo"] == 1 and json.loads(reg.read_text(encoding="utf-8"))["completa"]["pasos"]["mando"] == 1,
             "queda anotado en vueltas.json (paso «mando») y el latido lo lleva: completa_codigo = 1")
    del corridos[:]
    codigos.update(mando=0, salud=2)
    cod, pasos = C.vuelta_completa(Args(), None)
    debe([c[0] for c in corridos] == ["carga", "salud", "mando", "mensaje", "bot"], "si la R00 salta las reglas, el archivo sale igual: lleva la hora de la última revisión buena")
    codigos["salud"] = 0
    del corridos[:]
    C.vuelta_completa(Args(mostrar=True), None)
    debe(("mando", ["mando.py", "--mostrar"]) in corridos, "con --mostrar no escribe: solo dice lo que escribiría")
    del corridos[:]
    C.vuelta_corta(Args(corta=True), None)
    debe("mando" not in [c[0] for c in corridos], "la vuelta corta no publica")
    debe(C.ESPERA["mando"] == 120, "el paso tiene su tope: 2 minutos")
finally:
    C._correr = normal

with tempfile.TemporaryDirectory() as tmp:
    registro = io.StringIO()
    bien = C._correr("mando", ["mando.py", "--salida", tmp], registro)
    escrito = Path(tmp) / "centro_mando.json"
    debe(bien[0] == 0 and "MANDO publicado" in bien[1] and escrito.is_file() and json.loads(escrito.read_text(encoding="utf-8"))["formato"] == M.FORMATO
         and not list(Path(tmp).glob("*.tmp")), "el programa de verdad escribe el archivo y lo dice")
    cortada = C._correr("mando", ["mando.py", "--salida", str(Path(tmp) / "no-existe")], registro)
    reg = Path(tmp) / "vueltas.json"
    C.anotar_vuelta("pulso", D(2026, 11, 25, 11, 8), D(2026, 11, 25, 11, 9), cortada[0], {"mando": cortada[0]}, reg)
    debe(cortada[0] == M.CODIGO_FALLA and M.MARCA_FALLA in cortada[1] and V.horas_del_cierre(reg)["completa_codigo"] == M.CODIGO_FALLA,
         "con la escritura cortada a propósito (la carpeta no existe), el programa termina con error, lo dice («%s») y el latido lo avisa" % M.MARCA_FALLA)
    debe(M.MARCA_FALLA in registro.getvalue() and "codigo 1" in registro.getvalue(), "y queda en el registro de la vuelta")

print("\n%s" % ("TODO BIEN" if not fallas else "%d FALLA(S)" % fallas))
sys.exit(1 if fallas else 0)
