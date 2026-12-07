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
  7. Quien responde (M2, bloque 1, 02/12/2026): la tabla que deja el WMS (mando_wms.json) se lee o se dice por que no; el
     dueño de cada caso (su area y su almacen; Logistica con dos dueños; nunca quien registro la entrada en el SIC; el
     usuario del SIC compartido; lo que espera politica no es de nadie); «con responsable» recontado; a quien registro se le
     pregunta al SIC solo por lo nuevo y con freno (aqui, con un SIC de mentira); dos carpetas, cada una con su tabla.
  7b. Contra la base y el SIC (solo lee): «Saldos» son la R08, la R09 y la R14; con la tabla confirmada, ningun caso queda
     con quien registro su entrada.

    python banco_mando.py        (no con una vuelta del cierre corriendo: logs/ciclo.lock)

No escribe en la base ni en la carpeta de Drive: los archivos van a una carpeta temporal. Lo unico que sale de esta PC es
la pregunta del 7b al SIC (un SELECT sobre su rastro, con tope de 20 s), directo a la base: no pasa por el servicio web.

Como termina: 0, todo bien; 1, algo falla; 2, habia una vuelta del cierre corriendo; 4, todo bien pero el SIC no contesto
a tiempo la pregunta del 7b (el freno: la subida va con esa salvedad). Corre con pruebas_wms/antes_de_subir.js.
"""
import datetime as dt
import io
import json
import os
import re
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
    debe("sin tabla del WMS" in bien[1] and json.loads(escrito.read_text(encoding="utf-8"))["responsables"]["estado"] == "sin_tabla",
         "y en una carpeta donde el WMS no ha dejado su tabla, lo dice y publica igual (los casos, sin dueño)")
    m2_dice = re.search(r" · (M2[^\r\n]*)", bien[1])
    debe(m2_dice and "m2" in json.loads(escrito.read_text(encoding="utf-8")),
         "y pasa la carpeta por su buzón de M2: el archivo lleva el bloque «m2» y la salida dice cómo le fue (%s)" % (m2_dice.group(1)[:80] if m2_dice else "no lo dice"))
    cortada = C._correr("mando", ["mando.py", "--salida", str(Path(tmp) / "no-existe")], registro)
    reg = Path(tmp) / "vueltas.json"
    C.anotar_vuelta("pulso", D(2026, 11, 25, 11, 8), D(2026, 11, 25, 11, 9), cortada[0], {"mando": cortada[0]}, reg)
    debe(cortada[0] == M.CODIGO_FALLA and M.MARCA_FALLA in cortada[1] and V.horas_del_cierre(reg)["completa_codigo"] == M.CODIGO_FALLA,
         "con la escritura cortada a propósito (la carpeta no existe), el programa termina con error, lo dice («%s») y el latido lo avisa" % M.MARCA_FALLA)
    debe(M.MARCA_FALLA in registro.getvalue() and "codigo 1" in registro.getvalue(), "y queda en el registro de la vuelta")

print("\n-- 7. Quién responde (M2, bloque 1): la tabla del WMS, el dueño de cada caso y quién registró la entrada --")
ALM = ["101", "102", "202", "203"]
ENCARGADO, LOGISTICA, SIN_RECEP, FACTURA = ["6", "7", "2021", "2031"], ["A6", "A6", "2023", "60"], ["5", "5", "", ""], ["FAC101", "FAC101", "FAC202", "FAC203"]
CRUCE = [["5", "DPE", 20, ""], ["A6", "DPE", 10, ""], ["A6", "OPT", 10, ""], ["2", "DPE", 47, ""], ["2", "OPT", 22, ""], ["32", "DPE", 32, ""], ["32", "OPT", 23, ""],
         ["5", "OPT", 27, ""], ["A6", "OPT", 27, ""]]


def tabla_wms(cruce=None, **cambios):
    """mando_wms.json como lo deja el WMS, con la tabla confirmada por la dirección el 01/12/2026 (las personas, por su número)."""
    areas, config = [], []
    for i, a in enumerate(ALM):
        areas += [[nombre, a, ENCARGADO[i], "", ""] for nombre in ("Inventario", "Almacén", "Despacho")]
        areas += [[nombre, a, "2", "", ""] for nombre in ("Saldos", "Sistemas")]
        areas += [["Logística", a, LOGISTICA[i], SIN_RECEP[i], "2"], ["Facturación", a, FACTURA[i], "", "2"]]
        config.append([a, "2", "10", "10", "1", 5000, "2", "32"])
    cruce = CRUCE if cruce is None else cruce
    return dict({"formato": 1, "origen": "prueba", "generado": "2026-12-02 11:40:00", "generado_ms": 1796226000000, "hojas": {
        "WMS_Mando_Areas": {"columnas": ["Area", "AlmacenID", "Dueno", "DuenoSinRecepcion", "Seguimiento"], "filas": areas, "total": len(areas)},
        "WMS_Mando_Config": {"columnas": ["AlmacenID", "Nivel4", "Nivel5", "FirmaTitular", "FirmaAlterno", "FirmaDesde", "RegistraSIC", "RegistraSICAlterno"],
                             "filas": config, "total": len(config)},
        "WMS_Mando_SIC": {"columnas": ["UsuarioID", "Empresa", "UsuarioSIC", "Hasta"], "filas": cruce, "total": len(cruce)}}}, **cambios)


def dejar(carpeta, contenido):
    (Path(carpeta) / M.ARCHIVO_WMS).write_text(contenido if isinstance(contenido, str) else json.dumps(contenido, ensure_ascii=False), encoding="utf-8")
    return M.leer_tabla(carpeta)


def un_caso(caso, area, almacen, regla="R12", tipo="CONTEO SIN REFLEJO EN ERP", **k):
    return M.armar_caso(crudo(50.0, caso=caso, almacen=almacen, regla=regla, tipo=tipo, **k), [dict(DET[0], area=area)], REF, {}, P)


with tempfile.TemporaryDirectory() as tmp:
    carpeta = Path(tmp)
    debe(M.leer_tabla(carpeta)["estado"] == "sin_tabla" and M.leer_tabla(carpeta / "no-existe")["estado"] == "sin_tabla", "sin mando_wms.json en la carpeta: «sin_tabla», y no se cae")
    rota = tabla_wms()
    del rota["hojas"]["WMS_Mando_SIC"]
    corta, sin_col = tabla_wms(), tabla_wms()
    corta["hojas"]["WMS_Mando_Areas"]["total"] += 1
    sin_col["hojas"]["WMS_Mando_Areas"]["columnas"][2] = "Otro"
    debe([dejar(carpeta, x)["estado"] for x in ("{medio archivo", "[]", tabla_wms(formato=2), rota, corta, sin_col)] == ["ilegible"] * 6,
         "un archivo a medias, de otro formato, sin una hoja, con una hoja incompleta o sin una columna: «ilegible», y no se usa nada de él")
    raro = tabla_wms(cruce=[[" a6 ", "opt", "27", "2026-11-20"], ["5", "OPT", 27.0, ""], ["9", "XYZ", 3, ""], ["9", "DPE", "no", ""]])
    raro["hojas"]["WMS_Mando_Areas"]["filas"][0] = ["inventario", 101.0, " 6 ", "", ""]
    raro["hojas"]["WMS_Mando_Areas"]["columnas"].append("Nota")           # una columna de más no estorba: se lee por nombre
    for f in raro["hojas"]["WMS_Mando_Areas"]["filas"]:
        f.append("x")
    t = dejar(carpeta, raro)
    debe(t["estado"] == "ok" and t["areas"][("INVENTARIO", "101")] == {"dueno": "6", "sin_recepcion": "", "seguimiento": ""}
         and t["areas"][("LOGISTICA", "101")] == {"dueno": "A6", "sin_recepcion": "5", "seguimiento": "2"} and t["config"]["203"] == {"nivel4": "2"}
         and t["sic"] == [{"usuario": "A6", "empresa": "OPT", "sic": 27, "hasta": dt.date(2026, 11, 20)}, {"usuario": "5", "empresa": "OPT", "sic": 27, "hasta": None}]
         and (t["generado"], t["generado_ms"], t["origen"]) == ("2026-12-02 11:40:00", 1796226000000, "prueba"),
         "la tabla se lee por el nombre de cada columna; números y textos quedan iguales («6», «A6»), y un cruce mal escrito no entra")
    T = dejar(carpeta, tabla_wms())
    debe(M.personas_de(T, "OPT", 27) == ["5", "A6"] and M.personas_de(T, "DPE", 20) == ["5"] and M.personas_de(T, "DPE", 27) == [] and M.personas_de(T, "OPT", 10) == ["A6"],
         "qué persona es cada usuario del SIC, por empresa; el 27 de Optimar lo comparten dos")

    inv, sal, sis = un_caso("i", "Inventario", 203), un_caso("s", "Saldos", 203, regla="R08", tipo="SALDO NEGATIVO"), un_caso("x", "Sistemas", 101, regla="R13", tipo="EXISTENCIA DESCUADRADA")
    debe(inv["area"] == "Inventario" and sal["area"] == "Saldos" and inv["dueno"] == "" and inv["seguimiento"] == "" and inv["nivel_actual"] == 3,
         "el caso nace sin dueño (lo pone la tabla de cada carpeta) y «Saldos» es un área")
    debe(M.dueno_de(inv, T) == ("2031", "", 3, "regla") and M.dueno_de(un_caso("d", "Despacho", 102), T) == ("7", "", 3, "regla")
         and M.dueno_de(un_caso("f", "Facturacion", 102), T) == ("FAC101", "2", 3, "regla"),
         "el dueño es el de su área y su almacén (el 101 y el 102, cada uno el suyo), con su seguimiento")
    debe(M.dueno_de(sal, T) == ("2", "", 4, "regla") and M.dueno_de(sis, T) == ("2", "", 4, "regla"), "cuando el dueño es el nivel 4 del almacén, el caso ya está en el nivel 4")
    L = lambda tipo, alm=101, **k: un_caso("l" + tipo[:5] + str(alm), "Logistica", alm, regla="R04", tipo=tipo, **k)       # noqa: E731
    debe([M.dueno_de(L(x), T)[0] for x in ("SIN REGISTRO WMS", "REGISTRADA ANTES DE LLEGAR", "SIN CONFIRMAR EN WMS", "CANCELADA CON ENTRADA ERP", "BRECHA", "RECIBIDO EN CERO")]
         == ["5", "5", "A6", "A6", "A6", "A6"] and M.dueno_de(L("SIN REGISTRO WMS", 203), T)[:2] == ("60", "2"),
         "Logística del 101: la compra sin recepción (o antes de ella) es del usuario 5; lo que tiene una recepción del WMS, del A6. En el 203 hay un solo dueño")
    DIA = dt.date(2026, 11, 10)
    debe(M.dueno_de(L("SIN REGISTRO WMS"), T, [("DPE", 20, DIA)]) == ("A6", "2", 3, "registro") and M.dueno_de(L("CANCELADA CON ENTRADA ERP"), T, [("DPE", 10, DIA)]) == ("5", "2", 3, "registro"),
         "el caso nunca es de quien registró la entrada en el SIC: si la registró el usuario 5 pasa al A6, y al revés")
    debe(M.dueno_de(L("SIN REGISTRO WMS"), T, [("DPE", 10, DIA)])[::3] == ("5", "regla") and M.dueno_de(L("SIN REGISTRO WMS"), T, [("DPE", 47, DIA)])[::3] == ("5", "regla")
         and M.dueno_de(L("SIN REGISTRO WMS"), T, [("DPE", 58, DIA)])[::3] == ("5", "regla") and M.dueno_de(L("SIN REGISTRO WMS"), T, [])[::3] == ("5", "regla"),
         "si la registró otro (el otro dueño, el usuario 2 o alguien sin cruce), o no se sabe, se queda con el dueño de su regla")
    debe(M.dueno_de(L("SIN REGISTRO WMS", 102), T, [("OPT", 27, DIA)]) == ("2", "2", 4, "registro") and M.dueno_de(L("CANCELADA CON ENTRADA ERP", 102), T, [("OPT", 27, DIA)])[0] == "2",
         "la entrada que registró un usuario del SIC compartido no es de ninguno de los que lo comparten: va al nivel 4 del almacén")
    viejo = dejar(carpeta, tabla_wms(cruce=CRUCE[:7] + [["5", "OPT", 27, "2026-11-20"], ["A6", "OPT", 27, ""]]))
    debe(M.dueno_de(L("CANCELADA CON ENTRADA ERP", 102), viejo, [("OPT", 27, dt.date(2026, 11, 20))])[0] == "2"
         and M.dueno_de(L("CANCELADA CON ENTRADA ERP", 102), viejo, [("OPT", 27, dt.date(2026, 11, 21))]) == ("5", "2", 3, "registro"),
         "cuando el usuario deja de ser compartido, lo que registró hasta esa fecha se sigue leyendo como compartido; lo de después, de quien lo tiene")
    solo = dejar(carpeta, tabla_wms(cruce=[["60", "DPE", 99, ""]]))
    debe(M.dueno_de(L("SIN REGISTRO WMS", 203), solo, [("DPE", 99, DIA)]) == ("2", "2", 4, "registro"), "y si el área tiene un solo dueño y fue él quien la registró, va al nivel 4 del almacén")
    espera = un_caso("e", "Logistica", 202, regla="R04", tipo="SIN REGISTRO WMS", aislado_por=7)
    debe(M.dueno_de(espera, T) == ("", "", 3, "espera") and M.dueno_de(un_caso("n", "Inventario", None), T)[::3] == ("", "sin_fila")
         and M.dueno_de(un_caso("o", "Otra área", 203), T)[::3] == ("", "sin_fila") and M.dueno_de(un_caso("p", "Inventario", 301), T)[::3] == ("", "sin_fila"),
         "lo que espera política no es de nadie; sin almacén, o con un área o un almacén que la tabla no tiene, sale sin dueño")

    lista = [inv, sal, L("SIN REGISTRO WMS"), L("CANCELADA CON ENTRADA ERP"), espera, un_caso("n", "Inventario", None)]
    base7 = {"formato": M.FORMATO, "casos": lista, "kpi_edificio": M.kpi_edificio(lista)}
    antes7 = json.dumps(base7, sort_keys=True)
    d = M.con_responsables(base7, T, {lista[3]["id"]: [("DPE", 10, DIA)]}, "ok")
    debe([(c["dueno"], c["seguimiento"], c["nivel_actual"], c["con_responsable"]) for c in d["casos"]]
         == [("2031", "", 3, True), ("2", "", 4, True), ("5", "2", 3, True), ("5", "2", 3, True), ("", "", 3, False), ("", "", 3, False)],
         "cada caso sale con su dueño, su seguimiento y su nivel, y «con responsable» es tener dueño")
    debe({k: v["con_responsable"] for k, v in d["kpi_edificio"].items()} == {"101": 2, "202": 0, "203": 2, "sin": 0, "todos": 4}
         and d["kpi_edificio"]["203"]["abiertos"] == base7["kpi_edificio"]["203"]["abiertos"] and json.dumps(base7, sort_keys=True) == antes7,
         "«con responsable» se recuenta por edificio; lo demás no cambia y los datos de base no se tocan (cada carpeta lleva su copia)")
    debe(d["responsables"] == {"estado": "ok", "generado": "2026-12-02 11:40:00", "generado_ms": 1796226000000, "origen": "prueba", "registro": "ok", "con_dueno": 4, "por_registro": 1}
         and M.nota_responsables(d) == "tabla del WMS de las 11:40 (de prueba): 4 casos con dueño y 1 sin dueño; el SIC dijo quién registró las entradas: 1 cambian de dueño",
         "el archivo dice con qué tabla se pusieron los dueños y si se supo quién registró las entradas; la nota de la vuelta lleva solo cuentas")
    s = M.con_responsables(base7, M.leer_tabla(carpeta / "no-existe"))
    debe(s["casos"] == lista and s["kpi_edificio"] == base7["kpi_edificio"] and s["responsables"]["estado"] == "sin_tabla" and "sin dueño" in M.nota_responsables(s)
         and M.con_responsables(base7, dejar(carpeta, "{"))["responsables"]["estado"] == "ilegible",
         "sin tabla, o con una que no se puede leer, los casos van como estaban (sin dueño) y el archivo lo dice")
    sin_cruce = M.con_responsables(base7, dejar(carpeta, tabla_wms(cruce=[])), {}, "sin_sic")
    debe(sin_cruce["responsables"]["registro"] == "" and M.con_responsables(base7, T, {}, "sin_sic")["responsables"]["registro"] == "sin_sic",
         "«el SIC no contestó» solo se dice cuando la tabla trae el cruce de usuarios: sin cruce no había nada que preguntar")

    # Quién registró: al SIC solo se le pregunta por lo nuevo, con freno, y lo ya sabido queda guardado (aquí, con un SIC de mentira).
    real_entradas, pedidos = M.entradas_de_los_casos, []
    ENTRADAS = {"c1": [("DPE", 11)], "c2": [("DPE", 12), ("DPE", 13)], "c3": [("OPT", 21)]}
    RASTRO = {("DPE", 11): (10, dt.date(2026, 11, 3)), ("DPE", 12): (20, dt.date(2026, 11, 4)), ("OPT", 21): (27, None)}      # la fila 13 no tiene rastro

    def sic_de_mentira(empresa, filas):
        pedidos.append((empresa, list(filas)))
        if empresa in caido:
            raise TimeoutError("el SIC no contestó")
        return {f: RASTRO[(empresa, f)] for f in filas if (empresa, f) in RASTRO}

    M.entradas_de_los_casos = lambda cur: {k: list(v) for k, v in ENTRADAS.items()}
    try:
        sabido, caido = carpeta / "sabido.json", set()
        r, estado = M.quien_registro(None, sic_de_mentira, sabido)
        debe(estado == "ok" and r == {"c1": [("DPE", 10, dt.date(2026, 11, 3))], "c2": [("DPE", 20, dt.date(2026, 11, 4))], "c3": [("OPT", 27, None)]}
             and pedidos == [("DPE", [11, 12, 13]), ("OPT", [21])] and sorted(json.loads(sabido.read_text(encoding="utf-8"))) == ["DPE|11", "DPE|12", "OPT|21"],
             "la primera vez pregunta por todas las entradas, una vez por empresa, y guarda lo que supo (por fila de origen, sin documentos)")
        del pedidos[:]
        ENTRADAS["c4"] = [("OPT", 22)]
        RASTRO[("OPT", 22)] = (10, dt.date(2026, 12, 1))
        r2, estado2 = M.quien_registro(None, sic_de_mentira, sabido)
        debe(estado2 == "ok" and pedidos == [("DPE", [13]), ("OPT", [22])] and r2["c4"] == [("OPT", 10, dt.date(2026, 12, 1))] and r2["c1"] == r["c1"],
             "la vez siguiente solo pregunta por lo nuevo (y por lo que no tenía rastro)")
        del pedidos[:]
        caido, ENTRADAS["c5"], ENTRADAS["c6"] = {"DPE"}, [("DPE", 14)], [("OPT", 23)]
        r3, estado3 = M.quien_registro(None, sic_de_mentira, sabido)
        debe(estado3 == "sin_sic" and pedidos == [("DPE", [13, 14])] and "c5" not in r3 and "c6" not in r3 and r3["c1"] == r["c1"] and r3["c4"] == r2["c4"],
             "si el SIC no contesta: se dice («sin_sic»), a la otra empresa no se le pregunta, y lo ya sabido sigue valiendo (ningún caso cambia de dueño por eso)")
        del ENTRADAS["c1"], ENTRADAS["c5"], ENTRADAS["c6"]
        caido = set()
        antes_guardado = sabido.read_text(encoding="utf-8")
        M.quien_registro(None, sic_de_mentira, sabido, guardar=False)
        debe(sabido.read_text(encoding="utf-8") == antes_guardado, "con --mostrar no se guarda nada")
        M.quien_registro(None, sic_de_mentira, sabido)
        debe(sorted(json.loads(sabido.read_text(encoding="utf-8"))) == ["DPE|12", "OPT|21", "OPT|22"] and not list(carpeta.glob("*.tmp")), "lo de los casos que ya se cerraron se borra de lo guardado")
        M.entradas_de_los_casos = lambda cur: {}
        del pedidos[:]
        debe(M.quien_registro(None, sic_de_mentira, sabido) == ({}, "") and not pedidos, "sin casos que traigan su entrada no se le pregunta nada al SIC")

        # Dos carpetas: cada una lleva los dueños de la tabla que dejó su WMS; la que no tiene tabla sale sin dueños.
        M.entradas_de_los_casos = lambda cur: {lista[3]["id"]: [("DPE", 11)]}
        con, sin = carpeta / "con", carpeta / "sin"
        con.mkdir()
        sin.mkdir()
        dejar(con, tabla_wms())
        del pedidos[:]
        datos7, hechos7, notas7 = M.publicar(None, [con, sin], armar_fn=lambda cur, ahora: base7, registro_fn=lambda cur: M.quien_registro(cur, sic_de_mentira, carpeta / "s2.json"))
        a, b = (json.loads((x / M.ARCHIVO).read_text(encoding="utf-8")) for x in (con, sin))
        debe([c["dueno"] for c in a["casos"]] == ["2031", "2", "5", "5", "", ""] and all(c["dueno"] == "" for c in b["casos"]) and a["responsables"]["estado"] == "ok"
             and b["responsables"]["estado"] == "sin_tabla" and len(hechos7) == 2 and len(notas7) == 2 and datos7 is base7 and pedidos == [("DPE", [11])],
             "con dos carpetas, cada archivo lleva los dueños de su propia tabla; al SIC se le pregunta una sola vez")
        del pedidos[:]
        M.publicar(None, [sin], armar_fn=lambda cur, ahora: base7, registro_fn=lambda cur: M.quien_registro(cur, sic_de_mentira, carpeta / "s3.json"))
        debe(not pedidos, "y si ninguna tabla trae el cruce de usuarios, al SIC no se le pregunta nada")

        def se_cae(cur):
            raise RuntimeError("lo que sea")
        (_c, caida), = M.por_carpeta(None, base7, [con], se_cae)
        debe(caida["responsables"]["registro"] == "sin_sic" and [c["dueno"] for c in caida["casos"]][:4] == ["2031", "2", "5", "A6"],
             "si saber quién registró falla por lo que sea, el archivo sale igual: cada caso con el dueño de su regla")

        # M2, bloque 2: con m2_fn (m2_buzon.atender), cada carpeta pasa por su buzón y lo que escribe es lo que M2 devuelve.
        vistos = []

        def m2_de_mentira(cur, c, d, t):
            vistos.append((c, [x["dueno"] for x in d["casos"]][:1]))
            return dict(d, m2={"estado": "sin_buzon", "origen": "prueba", "descartadas": 0, "tomadas": 0, "aceptadas": 0,
                               "rechazadas": 0, "esperan": 0, "acciones": [], "casos": {}, "falla": ""})
        _d8, _h8, notas8 = M.publicar(None, [con, sin], armar_fn=lambda cur, ahora: base7, m2_fn=m2_de_mentira,
                                      registro_fn=lambda cur: M.quien_registro(cur, sic_de_mentira, carpeta / "s4.json"))
        a8 = json.loads((con / M.ARCHIVO).read_text(encoding="utf-8"))
        debe([v[0] for v in vistos] == [con, sin] and vistos[0][1] == ["2031"] and a8["m2"]["estado"] == "sin_buzon" and "m2" not in a
             and len(notas8) == 2 and all(" · M2 (prueba): buzón sin_buzon, 0 nuevas" in n for n in notas8),
             "con M2, cada carpeta pasa por su buzón ya con sus dueños, el archivo lleva lo que M2 contestó y la salida lo dice; sin M2, nada de eso")
    finally:
        M.entradas_de_los_casos = real_entradas

    print("\n-- 7b. Quién responde, contra la base y el SIC (solo lee) --")
    T = dejar(carpeta, tabla_wms())
    with B.conexion() as con:
        cur = con.cursor()
        datos = M.armar(cur)
        debe(all(c["dueno"] == "" and c["seguimiento"] == "" for c in datos["casos"]) and "responsables" not in datos, "lo que arma la base no trae dueños: los pone la tabla de cada carpeta")
        saldos = cur.execute("""SELECT SUM(CASE WHEN RTRIM(regla_id) IN ('R08', 'R09', 'R14') AND ISNULL(area, '') <> 'Saldos' THEN 1 ELSE 0 END),
                                       SUM(CASE WHEN RTRIM(regla_id) NOT IN ('R08', 'R09', 'R14') AND area = 'Saldos' THEN 1 ELSE 0 END),
                                       SUM(CASE WHEN RTRIM(regla_id) IN ('R08', 'R09', 'R14') THEN 1 ELSE 0 END) FROM aud.hallazgo""").fetchone()
        reglas_saldos = [r[0].strip() for r in cur.execute("SELECT regla_id FROM aud.regla WHERE area_responsable = 'Saldos' ORDER BY regla_id").fetchall()]
        de_saldos = [c for c in datos["casos"] if c["regla"] in ("R08", "R09", "R14")]
        debe(not saldos[0] and not saldos[1] and reglas_saldos == ["R08", "R09", "R14"] and all(c["area"] == "Saldos" for c in de_saldos)
             and not [c for c in datos["casos"] if c["area"] == "Saldos" and c["regla"] not in ("R08", "R09", "R14")],
             "«Saldos» son la R08, la R09 y la R14, y nada más: %d renglones en la base y %d casos abiertos hoy" % (saldos[2] or 0, len(de_saldos)))
        entradas = M.entradas_de_los_casos(cur)
        con_doc = cur.execute("SELECT COUNT(*) FROM aud.vw_caso c WHERE RTRIM(c.regla_id) = 'R04' AND NULLIF(LTRIM(RTRIM(c.documento_erp)), '') IS NOT NULL").fetchone()[0]
        debe(len(entradas) == con_doc and all(e in ("DPE", "OPT") and f > 0 for v in entradas.values() for e, f in v),
             "de los %d casos de compras que traen su entrada, %d tienen su fila de origen en el SIC" % (con_doc, len(entradas)))
        registros, estado = M.quien_registro(cur, ruta=carpeta / "registro.json")
        (_c, d), = M.por_carpeta(cur, datos, [carpeta], lambda c: (registros, estado))
    # El freno (dirección, 02/12/2026): si el SIC tarda más de su tope, la pregunta se corta. Eso no es una falla del
    # programa: lo que depende de esa respuesta no se revisa, se dice, y el banco termina con el código 4 («con salvedad»).
    cortado = estado == "sin_sic"
    if cortado:
        print("  CORTE  el SIC no contestó en %d s quién registró las entradas: lo que depende de eso no se revisó" % M.ESPERA_SIC)
    else:
        debe(estado == "ok" and len(registros) == len(entradas), "el SIC dijo quién registró %d de las %d entradas (con tope de %d s; solo lectura)" % (len(registros), len(entradas), M.ESPERA_SIC))
    vivos = [c for c in d["casos"] if not c["en_espera_de"]]
    sin_dueno = [c for c in vivos if not c["dueno"]]
    debe(all(c["almacen"] is None or (M.sin_tildes(c["area"]), str(c["almacen"])) not in T["areas"] for c in sin_dueno) and not [c for c in d["casos"] if c["en_espera_de"] and c["dueno"]]
         and d["kpi_edificio"]["todos"]["con_responsable"] == len(vivos) - len(sin_dueno) == d["responsables"]["con_dueno"],
         "con la tabla confirmada, %d de los %d casos de hoy tienen dueño; los %d sin dueño no tienen almacén o su área no está en la tabla; lo que espera política no es de nadie"
         % (len(vivos) - len(sin_dueno), len(vivos), len(sin_dueno)))
    suyos = [c["id"] for c in vivos if c["id"] in registros and c["dueno"] in {p for e, u, f in registros[c["id"]] for p in M.personas_de(T, e, u, f)}
             and c["dueno"] != T["config"].get(str(c["almacen"]), {}).get("nivel4")]
    logistica = [c for c in vivos if c["area"] == "Logística" and c["almacen"] in (101, 102)]
    debe(not suyos and all(c["dueno"] in ("5", "A6", "2") for c in logistica),
         "ningún caso quedó con quien registró su entrada en el SIC. Logística del 101 y del 102 hoy: %d para el usuario 5, %d para el A6 y %d para el 2 (%d cambiaron por quién registró)"
         % (sum(1 for c in logistica if c["dueno"] == "5"), sum(1 for c in logistica if c["dueno"] == "A6"), sum(1 for c in logistica if c["dueno"] == "2"), d["responsables"]["por_registro"]))
    debe(all((c["nivel_actual"] == 4) == (c["dueno"] == "2") for c in vivos if c["dueno"]) and all(c["nivel_actual"] == 3 for c in d["casos"] if not c["dueno"]),
         "nivel 4 solo donde el dueño es el nivel 4 del almacén (%d casos); lo demás, nivel 3" % sum(1 for c in vivos if c["nivel_actual"] == 4))
    cuerpo7 = json.dumps(d, ensure_ascii=False)
    debe(all(not ({"tercero", "responsable", "proveedor", "cliente", "usuario", "nombre"} & set(c)) for c in d["casos"]) and '"tercero"' not in cuerpo7,
         "el archivo con dueños sigue sin nombres ni terceros: el dueño y el seguimiento van por número de usuario")

print("\n-- 8. Formato 3 (rediseño R1, 03/12/2026): el código corto, los 12 meses y las dos agendas (solo lee) --")
import mando_extra as X  # noqa: E402
if M.FORMATO < 3:
    print("  (mando.py publica el formato %d: sin lo de más)" % M.FORMATO)
else:
    import re  # noqa: E402
    cods = [c.get("codigo", "") for c in datos["casos"]]
    debe(all(re.match(r"^CAS-\d{4,}$", x) for x in cods) and len(set(cods)) == len(cods),
         "cada caso lleva su código corto, sin repetir (%d casos, de %s a %s)" % (len(cods), min(cods or ["—"]), max(cods or ["—"])))
    with B.conexion() as con:
        cur = con.cursor()
        m1, m2 = X.codigos(cur, M.LLAVE), X.codigos(cur, M.LLAVE)
    debe(m1 == m2 and all(X.codigo_de(k, m1) == X.codigo_de("X" + k, m1) for k in list(m1)[:50]),
         "el código no cambia de una revisión a otra ni cuando el caso se aísla (la X de lo aislado no cuenta)")
    orden = sorted(m1.values(), key=lambda x: int(x[4:]))
    debe(orden == ["CAS-%04d" % (i + 1) for i in range(len(orden))], "los códigos van seguidos desde CAS-0001 (%d llaves en la historia)" % len(orden))
    s = datos.get("series") or {}
    lb = M.linea_base()
    debe(bool(s.get("al")) and len(s.get("meses") or []) == 12 and {"todos", "101", "202", "203"} <= set(s.get("edificios") or {})
         and s["edificios"]["todos"]["total"].get("exactitud") == (lb.get("total") or {}).get("exactitud"),
         "los 12 meses (%s a %s, al %s) cuadran con la línea base: exactitud %s" % ((s.get("meses") or ["—"])[0], (s.get("meses") or ["—"])[-1], s.get("al"),
                                                                                 s.get("edificios", {}).get("todos", {}).get("total", {}).get("exactitud")))
    debe(isinstance(datos.get("sensibles"), list) and len(datos["sensibles"]) == 20, "los 20 artículos sensibles")
    ah = datos.get("agenda_hoy") or {}
    debe(isinstance(ah.get("abiertas"), list) and all({"edificio", "tipo", "tareas", "desde"} <= set(a) for a in ah["abiertas"]),
         "la agenda de hoy: %d grupos de conteos abiertos en la copia del WMS de las %s" % (len(ah.get("abiertas") or []), (ah.get("copia") or "—")[11:16]))
    at = datos.get("agenda_tv") or {}
    eds = at.get("edificios") or {}
    debe(set(eds) == {"101", "202", "203"} and all(1 <= len(e["dias"]) <= 5 and all(d["franjas"] for d in e["dias"]) for e in eds.values()),
         "la agenda de la semana con la lista de la TV: tres almacenes, de lunes a viernes, por franjas")
    fichas = [(ed, e2.get("proveedor"), e2.get("orden")) for ed, e in eds.items() for d in e["dias"] for f in d["franjas"] for e2 in f["esperados"] if e2.get("origen") == "por_oc"]
    debe(len(fichas) == len(set(fichas)) and all(e2.get("rango_desde") and e2.get("rango_hasta") for e in eds.values() for d in e["dias"] for f in d["franjas"]
                                                  for e2 in f["esperados"] if e2.get("origen") == "por_oc"),
         "«por OC» sale una sola vez en la semana, con su rango (opción C): %d fichas" % len(fichas))
    debe(not datos.get("extra_notas", {}).get("codigos") and set(datos.get("extra_notas", {})) <= {"segundos"},
         "nada de lo de más falló (%s s)" % datos.get("extra_notas", {}).get("segundos"))
    # Lo que falle se queda fuera y lo dice; la publicación sale igual.
    with B.conexion() as con:
        cur = con.cursor()
        original = X._turnos
        X._turnos = lambda: (_ for _ in ()).throw(ImportError("turnos de mentira, roto"))
        try:
            roto = X.armar(cur, [{"id": "X|nada"}], dt.datetime.now(), M.LLAVE, series_ruta=AQUI / "no-existe.json")
        finally:
            X._turnos = original
    debe(roto["series"] is None and roto["agenda_tv"] is None and "series" in roto["extra_notas"] and "turnos de mentira" in roto["extra_notas"].get("agenda_tv", "")
         and roto["agenda_hoy"] is not None,
         "si una parte falla (los 12 meses sin archivo, la TV sin turnos), va en None con su nota y lo demás sale")
    debe("sin series, agenda_tv" in M.resumen(dict(datos, series=None, agenda_tv=None)), "y el resumen de la vuelta dice qué no salió")

print("\n-- 9. La 146 (04/12/2026): la próxima vuelta y los ajustes cerrados sin firma --")
import horario as H  # noqa: E402
# El horario de esta PC: pulsos de lunes a viernes desde las 7:30 por 10 h 45 min, reporte a las 6:10 p. m.
T9 = H.leer_texto("Cierre semanal - pulso|2026-12-07 07:30:00|2026-10-05T07:30:00-04:00|PT10H45M|62|Ready\n"
                  "Cierre semanal - reporte del dia|2026-12-07 18:10:00|2026-10-05T18:10:00-04:00||62|Ready")
debe(T9[H.PULSO]["dura_min"] == 645 and T9[H.PULSO]["arranque"] == dt.time(7, 30) and T9[H.REPORTE]["dias"] == 62,
     "lee lo que dice el Programador de tareas (ventana de 645 minutos desde las 7:30, de lunes a viernes)")
vie = D(2026, 12, 4)
debe(H.proxima_vuelta(vie.replace(hour=18, minute=10), vie.replace(hour=18, minute=12), T9) == D(2026, 12, 7, 7, 30),
     "después del reporte del viernes, la próxima vuelta es el lunes a las 7:30 (el sábado no se espera ninguna)")
T9b = H.leer_texto("Cierre semanal - pulso|2026-12-04 10:00:00|2026-10-05T07:30:00-04:00|PT10H45M|62|Ready\n"
                   "Cierre semanal - reporte del dia|2026-12-04 18:10:00|2026-10-05T18:10:00-04:00||62|Ready")
debe(H.proxima_vuelta(vie.replace(hour=9, minute=20), vie.replace(hour=9, minute=22), T9b) == vie.replace(hour=9, minute=50),
     "con los pulsos corridos de minuto (9:20) la próxima es 9:50, aunque el Programador diga las 10:00")
debe(H.proxima_vuelta(vie.replace(hour=10, minute=22), vie.replace(hour=10, minute=24),
                      dict(T9b, **{H.PULSO: dict(T9b[H.PULSO], proxima=vie.replace(hour=10, minute=30))})) == vie.replace(hour=10, minute=52),
     "mientras quedan pulsos hoy manda esta vuelta + 30: el 04/12 el Programador decía 10:30 y el pulso corrió a las 10:50")
debe(H.proxima_vuelta(vie.replace(hour=17, minute=50), vie.replace(hour=17, minute=52),
                      dict(T9b, **{H.PULSO: dict(T9b[H.PULSO], proxima=D(2026, 12, 7, 7, 30))})) == vie.replace(hour=18, minute=10),
     "el último pulso del día espera al reporte de las 6:10 p. m.")
debe(H.proxima_vuelta(vie.replace(hour=9), vie.replace(hour=9, minute=2), {}) is None,
     "sin el Programador de tareas no hay próxima vuelta (el WMS usa la regla de antes)")
debe(H.proxima_vuelta(vie.replace(hour=18, minute=10), vie.replace(hour=18, minute=12),
                      {H.PULSO: dict(T9[H.PULSO], estado="Disabled"), H.REPORTE: T9[H.REPORTE]}) == D(2026, 12, 7, 18, 10),
     "una tarea deshabilitada no cuenta como próxima vuelta")
debe(bool(H.tareas()), "el Programador de tareas de esta PC contesta")
rv = datos.get("revision") or {}
debe(bool(rv.get("proxima")) and rv.get("proxima_ms", 0) > rv.get("hora_ms", 0),
     "el archivo dice su próxima vuelta: %s (revisión de las %s)" % (rv.get("proxima"), (rv.get("hora") or "")[11:16]))
aj = datos.get("ajustes") or {}
filas9 = aj.get("filas") or []
debe(isinstance(aj.get("filas"), list) and aj.get("dias") == 30 and bool(aj.get("copia")),
     "los ajustes cerrados sin firma de los últimos 30 días: %d, de la copia del WMS de las %s" % (len(filas9), (aj.get("copia") or "—")[11:16]))
debe(all({"id", "art", "edificio", "dif", "monto", "conto", "reconto", "firma", "espejo", "repetido", "mismo", "recuentos"} <= set(f) for f in filas9)
     and all(f["firma"] in ("almacen", "sucursal") and (f["firma"] == "sucursal") == (abs(f["monto"]) > X.FIRMA_RD) for f in filas9),
     "cada uno con su valor en «monto» (el WMS se lo quita al nivel 3) y quién lo firmaría: más de RD$ 5,000, el de Sucursal")
debe(all(str(f["conto"] or "0").isdigit() and str(f["reconto"] or "0").isdigit() for f in filas9),
     "quién contó y quién recontó van por número de usuario")
w9 = {"WMS_Conteos_Header": [
    {"ConteoID": "C1", "Estado": "Cerrado con Ajuste", "AlmacenID": "202", "UsuarioAsignado": "7", "FechaCreacion": "2026-12-01 09:00"},
    {"ConteoID": "C2", "Estado": "Cerrado con Ajuste", "AlmacenID": "202", "ConteoPadreID": "C1", "UsuarioAsignado": "7", "FechaCreacion": "2026-12-01 10:00"},
    {"ConteoID": "C3", "Estado": "Cerrado con Ajuste", "AlmacenID": "203", "UsuarioAsignado": "8", "FechaCreacion": "2026-10-01 10:00"}],
    "WMS_Conteos_Detalle": [
    {"ConteoID": "C2", "ArticuloID": "A", "Stock_Snapshot": "100", "Diferencia": "-10", "Costo_Snapshot": "600"},
    {"ConteoID": "C2", "ArticuloID": "B", "Stock_Snapshot": "100", "Diferencia": "10", "Costo_Snapshot": "590"},
    {"ConteoID": "C2", "ArticuloID": "C", "Stock_Snapshot": "100", "Diferencia": "1", "Costo_Snapshot": "10"},
    {"ConteoID": "C2", "ArticuloID": "D", "Stock_Snapshot": "100", "Diferencia": "-5", "Costo_Snapshot": "200"},
    {"ConteoID": "C3", "ArticuloID": "A", "Stock_Snapshot": "100", "Diferencia": "-50", "Costo_Snapshot": "600"}]}
a9 = {f["art"]: f for f in X.ajustes(w9, "2026-12-04 09:00", dt.date(2026, 12, 4))["filas"]}
# A (-6,000) y B (+5,900) pasan de RD$ 5,000: los dos llevan la firma de Sucursal; D (-1,000), solo la de Almacén.
debe(set(a9) == {"A", "B", "D"} and a9["A"]["firma"] == "sucursal" and a9["B"]["firma"] == "sucursal" and a9["D"]["firma"] == "almacen"
     and a9["A"]["espejo"] == "B" and a9["B"]["espejo"] == "A" and not a9["D"]["espejo"]
     and a9["A"]["mismo"] and a9["A"]["recuentos"] == 1 and a9["A"]["conto"] == "7",
     "con un WMS de mentira: dentro de tolerancia no sale, lo de hace más de 30 días tampoco; el espejo, «recontó quien contó» y la segunda firma")

if fallas:
    print("\n%d FALLA(S)" % fallas)
    sys.exit(1)
if cortado:
    print("\nBIEN, CON SALVEDAD: el SIC iba lento y no dijo quién registró las entradas")
    sys.exit(4)
print("\nTODO BIEN")
sys.exit(0)
