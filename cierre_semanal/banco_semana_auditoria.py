# -*- coding: utf-8 -*-
"""
banco_semana_auditoria.py - F6: una semana simulada del bot de auditoria (plan, seccion 8).

De lunes a viernes pasan recepciones con cada tipo de bandera, diferencias, una investigacion, un ajuste con gerencia y una
entrada que Compras tarda en registrar; unas cosas se resuelven y otras no. El bot corre de verdad (bot_auditoria.correr), con
un n8n de mentira, seis vueltas por dia (08:05, 10:05, 12:05, 14:05, 16:05 y la del cierre, 18:10) y la del lunes siguiente.
Con el bot prendido, sin marcha blanca y la transicion terminada (todo lo cubre el).

Lo que comprueba: cuantos mensajes recibe cada rol y cuantos suenan; que nada se repite; que lo que se cierra se edita; que lo
que no es critico no llega como mensaje sino como linea del cierre diario.

Lo que escribe (el contenido sale solo de este banco, sin la hora de la corrida: si un archivo cambia, cambio lo que el bot manda):
  planificacion/etapa-06/semana-simulada.md     la tabla por rol y por dia, y la semana vuelta por vuelta
  planificacion/etapa-06/catalogo-auditoria.md  el catalogo: el texto real de cada mensaje, por rol, tal como salio en esta semana
                                                (mas tres casos aparte: marcha blanca, la transicion a medias y el informe del mes)

Todo en una transaccion que se deshace.

    python banco_semana_auditoria.py
"""
import collections
import datetime as dt
import re
from pathlib import Path

import apoyo_reglas_recepcion as A
import bot_auditoria as BA
import transicion as T

debe = A.Debe()
SALIDA = Path(__file__).resolve().parent.parent / "planificacion" / "etapa-06" / "semana-simulada.md"
CATALOGO = SALIDA.with_name("catalogo-auditoria.md")
LUNES = dt.date(2026, 11, 16)
DIAS = [LUNES + dt.timedelta(days=i) for i in range(5)]
NOMBRE_DIA = ("lunes", "martes", "miércoles", "jueves", "viernes")
VUELTAS = ((8, 5, False), (10, 5, False), (12, 5, False), (14, 5, False), (16, 5, False), (18, 10, True))
SIGUIENTE_LUNES = dt.datetime(2026, 11, 23, 8, 5)
TODO_CUBIERTO = T.config(False)

LISTA = {"personas": [{"nombre": "Raúl", "rol": "admin_auditor", "telegram": "5551", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Gerente", "rol": "gerencial", "telegram": "5552", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Casandra", "rol": "compras", "telegram": "5553", "correo": "", "almacenes": {101, 202}, "activo": True},
                      {"nombre": "Pablo", "rol": "compras", "telegram": "5554", "correo": "", "almacenes": {203}, "activo": True}],
         "fallas": ["5551"], "errores": []}
QUIEN = collections.OrderedDict([("5551", "Admin / auditor"), ("5552", "Gerencia"), ("5553", "Compras (101 y 202)"), ("5554", "Compras (203)")])


def a(d, h, m=0):
    return dt.datetime.combine(d, dt.time(h, m))


class N8nFalso:
    def __init__(self):
        self.llamadas, self.siguiente, self.toques = [], 100, []

    def buzon(self):
        t, self.toques = self.toques, []
        return t

    def enviar(self, chat, msg):
        self.llamadas.append(("enviar", chat, msg))
        self.siguiente += 1
        return True, str(self.siguiente), None

    def editar(self, chat, mid, msg):
        self.llamadas.append(("editar", chat, mid, msg))
        return True, None

    def borrar(self, chat, mid):
        self.llamadas.append(("borrar", chat, mid))
        return True, None


def hallazgo(p, regla, sev, tipo, rec, entidad, cuando, tercero, alm=101):
    eid = A.R.abrir_ejecucion(p.cur, tipo="manual", modo="marcha_blanca")
    A.R.registrar(p.cur, eid, {"regla_id": regla, "severidad": sev, "tipo": tipo, "documento_erp": rec, "conteo_wms": entidad, "variante": entidad,
                               "almacen_id": alm, "empresa": "DPE", "tercero": tercero, "detalle": "%s en %s" % (tipo.capitalize(), rec), "sla_horas": 24,
                               "semana_hecho": "2026-W47", "es_heredado": False, "modo_prueba": False, "estado_inicial": None})
    hid = p.cur.execute("SELECT MAX(hallazgo_id) FROM aud.hallazgo").fetchone()[0]
    p.cur.execute("UPDATE aud.hallazgo SET detectado_ts = ? WHERE hallazgo_id = ?", cuando, hid)
    return hid


H = {}          # nombre -> hallazgo_id, para cerrarlos o revisarlos despues
n8 = N8nFalso()


def diferencias(p, rec, prov, cuando, pares, alm="101"):
    p.meter("mod.fct_rec_diferencia", [{"dif_id": d, "rec_id": rec, "almacen": alm, "master_id": m, "cantidad": -5, "rd_impacto": -240, "estado": "Persistente",
                                       "creada_en": cuando, "proveedor_nombre": prov} for d, m in pares])


# Lo que pasa en la semana: (cuando, que se anota en la tabla, lo que hace). Cada cosa entra antes de la primera vuelta que la ve.
def guion(p):
    L, M, X, J, V = DIAS
    return [
        (a(L, 9, 40), "Factura repetida en REC-S-1 (R16, crítica)", lambda: H.__setitem__("R16", hallazgo(p, "R16", "B", "FACTURA REPETIDA EN EL SERVICIO", "REC-S-1", "T-1", a(L, 9, 40), "PROVEEDOR ROBLE"))),
        (a(L, 11, 0), "REC-S-2 con 2 diferencias por decidir", lambda: diferencias(p, "REC-S-2", "PROVEEDOR CIBAO", a(L, 11, 0), (("D-1", "PRB-1652"), ("D-2", "PRB-1248")))),
        (a(L, 15, 0), "Confirmó la llegada quien la contó (R23, observación)", lambda: hallazgo(p, "R23", "A", "CONFIRMÓ QUIEN CONTÓ", "REC-S-2", "LL-2", a(L, 15, 0), "PROVEEDOR CIBAO")),
        (a(M, 9, 0), "El Admin toca [Revisado] en la factura repetida", lambda: n8.toques.append({"hallazgo_id": H["R16"], "usuario": "Raúl Patrón", "chat": "5551", "ts": a(M, 9, 0).isoformat()})),
        (a(M, 9, 30), "Se deciden las diferencias de REC-S-2", lambda: p.cur.execute("UPDATE mod.fct_rec_diferencia SET estado = 'Decidida' WHERE rec_id = 'REC-S-2'")),
        (a(M, 10, 0), "Se abre una investigación (vence el viernes)", lambda: p.meter("mod.fct_rec_investigacion", [{"inv_id": "INV-S-1", "dif_id": "D-1", "rec_id": "REC-S-2", "almacen": "101", "master_id": "PRB-1652",
                                                                                                                 "estado": "abierta", "abierta_en": a(M, 10, 0), "vence_en": a(V, 17, 0)}])),
        (a(M, 10, 30), "Se propone un ajuste que necesita a gerencia", lambda: p.meter("mod.fct_rec_ajuste", [{"ajuste_id": "AJ-S-1", "dif_id": "D-2", "rec_id": "REC-S-2", "almacen": "101", "master_id": "PRB-1248",
                                                                                                          "cantidad": -12, "rd_monto": -12750, "requiere_gerencia": 1, "estado": "propuesto",
                                                                                                          "propuesto_por": "7", "propuesto_en": a(M, 10, 30)}])),
        (a(M, 14, 0), "Conteo corregido en REC-S-3 (R17, crítica)", lambda: H.__setitem__("R17", hallazgo(p, "R17", "B", "CONTEO CORREGIDO", "REC-S-3", "C-3", a(M, 14, 0), "PROVEEDOR ORIENTE", 202))),
        (a(M, 16, 0), "Conduce sin firma del chofer (R24, observación)", lambda: hallazgo(p, "R24", "A", "CONDUCE SIN FIRMA", "REC-S-3", "DEV-3", a(M, 16, 0), "PROVEEDOR ORIENTE", 202)),
        (a(X, 8, 0), "REC-S-3 lleva 2 días hábiles sin entrada en el SIC", lambda: p.cur.execute(
            """INSERT INTO mod.der_rec_entrada (rec_id, almacen, proveedor_nombre, recibida_en, situacion, entrada, lectura, horas_habiles, ejecucion_id, calculado_ts)
               VALUES ('REC-S-3', '202', 'PROVEEDOR ORIENTE', ?, 'ENTRADA PENDIENTE', NULL, ?, 20, 0, SYSDATETIME())""", a(L, 10, 0), a(X, 8, 0))),
        (a(X, 11, 0), "Gerencia aprueba el ajuste", lambda: p.cur.execute("UPDATE mod.fct_rec_ajuste SET estado = 'aprobado' WHERE ajuste_id = 'AJ-S-1'")),
        (a(X, 13, 0), "Ajuste registrado sin referencia del SIC (R20, crítica)", lambda: H.__setitem__("R20", hallazgo(p, "R20", "B", "AJUSTE SIN REFERENCIA", "REC-S-2", "AJ-S-1", a(X, 13, 0), "PROVEEDOR CIBAO"))),
        (a(X, 15, 0), "Diferencias menores acumuladas de un producto (R26, observación)", lambda: hallazgo(p, "R26", "A", "MENORES ACUMULADAS", "MENOR-101-PRB-1652", "PRB-1652", a(X, 15, 0), "")),
        (a(J, 9, 0), "La misma persona contó y recontó (R18, crítica)", lambda: H.__setitem__("R18", hallazgo(p, "R18", "B", "MISMA PERSONA", "REC-S-4", "C-4", a(J, 9, 0), "PROVEEDOR VEGA", 203))),
        (a(J, 9, 30), "Se pone la referencia al ajuste: la R20 se cierra", lambda: p.cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE hallazgo_id = ?", H["R20"])),
        (a(J, 11, 0), "REC-S-4 con 1 diferencia por decidir", lambda: diferencias(p, "REC-S-4", "PROVEEDOR VEGA", a(J, 11, 0), (("D-3", "PRB-2001"),), "203")),
        (a(J, 12, 0), "La entrada de REC-S-3 pasó su plazo (R04 vencida, crítica)", lambda: H.__setitem__("R04", hallazgo(p, "R04", "B", "ENTRADA PENDIENTE, VENCIDA", "REC-S-3", "REC-S-3", a(J, 12, 0), "PROVEEDOR ORIENTE", 202))),
        (a(J, 15, 0), "Un camión lleva horas en el patio (R25, observación)", lambda: hallazgo(p, "R25", "A", "CAMIÓN EN PATIO", "REC-S-5", "T-5", a(J, 15, 0), "PROVEEDOR NORTE")),
        (a(V, 9, 0), "Una diferencia de REC-S-4 sigue sin decidir (R21, observación)", lambda: hallazgo(p, "R21", "A", "DIFERENCIA SIN DECIDIR", "REC-S-4", "D-3", a(V, 9, 0), "PROVEEDOR VEGA", 203)),
        (a(V, 10, 0), "Compras registra la entrada de REC-S-3 con su referencia", lambda: (
            p.cur.execute("UPDATE mod.der_rec_entrada SET situacion = 'POR REFERENCIA' WHERE rec_id = 'REC-S-3'"),
            p.cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE hallazgo_id = ?", H["R04"]))),
        (a(V, 11, 0), "El ajuste cita una entrada que no existe en el SIC (R12, crítica)", lambda: H.__setitem__("R12", hallazgo(p, "R12", "B", "REFERENCIA QUE NO EXISTE", "REC-S-2", "AJ-S-1", a(V, 11, 0), "PROVEEDOR CIBAO"))),
        (a(V, 15, 0), "Se cierra la investigación", lambda: p.cur.execute("UPDATE mod.fct_rec_investigacion SET estado = 'cerrada' WHERE inv_id = 'INV-S-1'")),
    ]


def que_es(clave, tipo):
    cosa = {"bandera": "Bandera crítica", "diferencias": "Diferencias por decidir", "investigacion": "Investigación abierta", "investigacion_vence": "Investigación: vence mañana",
            "ajuste": "Aprobar ajuste", "ajuste_recuerda": "Recordatorio: aprobar ajuste", "entrada": "Entrada pendiente en el SIC", "cierre_control": "Cierre del día · control",
            "cierre_recepcion": "Cierre del día · recepción", "semana_admin": "La semana anterior · control", "semana_gerencial": "La semana anterior · recepción",
            "mes_gerencial": "El mes anterior · recepción"}
    return cosa.get(tipo, tipo)


with A.Prueba() as p:
    p.cur.execute("DELETE FROM aud.mensaje")
    p.cur.execute("DELETE FROM aud.revisado")
    # Lo que A.Prueba no vacia y el cierre de recepcion lee (la agenda y las OC de verdad): fuera, para que lo que se escribe
    # salga solo de este banco y no lleve ningun dato real.
    for tabla in ("mod.der_rec_entrada", "mod.fct_rec_agenda", "mod.fct_oc", "mod.der_oc_plazo"):
        p.cur.execute("DELETE FROM %s" % tabla)
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "7", "nombre": "Santa"}])
    p.parametro("auditoria.bot_activo", "1")
    p.cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'auditoria.marcha_blanca_hasta' AND vigente_hasta IS NULL")
    p.cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                     VALUES ('auditoria.marcha_blanca_hasta', DATEADD(second, 1, SYSDATETIME()), '2026-11-01', 'texto', 'banco')""")
    p.parametro("wms.url_diferencias", "0")
    A.time.sleep(1.1)
    # Las recepciones de la semana (y dos de la anterior, para la tendencia): con ellas el cierre de recepcion dice algo.
    rec = lambda rec_id, alm, prov, cuando, faltantes=0, tipo="completa": {      # noqa: E731
        "rec_id": rec_id, "almacen": alm, "proveedor_nombre": prov, "estado": "Recibida", "recibida_en": cuando, "entrega_faltantes": faltantes,
        "entrega_sobrantes": 0, "entrega_tipo": tipo}
    p.meter("mod.fct_rec_recepcion", [
        rec("REC-S-1", "101", "PROVEEDOR ROBLE", a(DIAS[0], 9, 30)), rec("REC-S-2", "101", "PROVEEDOR CIBAO", a(DIAS[0], 10, 30), 2, "incompleta"),
        rec("REC-S-3", "202", "PROVEEDOR ORIENTE", a(DIAS[0], 10, 0)), rec("REC-S-6", "101", "PROVEEDOR ROBLE", a(DIAS[1], 11, 0)),
        rec("REC-S-7", "203", "PROVEEDOR VEGA", a(DIAS[2], 9, 0), 1, "incompleta"), rec("REC-S-4", "203", "PROVEEDOR VEGA", a(DIAS[3], 8, 30)),
        rec("REC-S-5", "101", "PROVEEDOR NORTE", a(DIAS[3], 13, 0)), rec("REC-S-8", "101", "PROVEEDOR CIBAO", a(DIAS[4], 10, 0)),
        rec("REC-A-1", "101", "PROVEEDOR ROBLE", a(dt.date(2026, 11, 10), 10, 0), 1, "incompleta"), rec("REC-A-2", "202", "PROVEEDOR ORIENTE", a(dt.date(2026, 11, 12), 10, 0))])

    pendientes = sorted(guion(p), key=lambda x: x[0])
    hechos, vueltas, vistos = [], 0, []
    momentos = [a(d, h, m) for d in DIAS for h, m, _ in VUELTAS]
    for d in DIAS:
        for h, m, es_cierre in VUELTAS:
            ahora = a(d, h, m)
            while pendientes and pendientes[0][0] <= ahora:
                cuando, que, hacer = pendientes.pop(0)
                hacer()
                hechos.append((cuando, que))
                vistos.append((cuando, que, ahora))          # la vuelta que lo vio
            BA.correr(p.cur, ahora, n8, LISTA, enlazar=lambda rec: "http://servicio/exp/" + rec, dia=es_cierre, transicion=TODO_CUBIERTO)
            vueltas += 1
    BA.correr(p.cur, SIGUIENTE_LUNES, n8, LISTA, transicion=TODO_CUBIERTO)

    filas = [dict(zip(("clave", "tipo", "chat", "suena", "estado", "enviado", "cerrado", "cierre", "texto"), f)) for f in p.cur.execute(
        "SELECT clave, tipo, chat, suena, estado, enviado_ts, cerrado_ts, cierre_texto, texto FROM aud.mensaje ORDER BY mensaje_pk").fetchall()]
    for f in filas:
        f.update(clave=A.R._txt(f["clave"]), tipo=A.R._txt(f["tipo"]), chat=A.R._txt(f["chat"]), estado=A.R._txt(f["estado"]), cierre=A.R._txt(f["cierre"]), suena=bool(f["suena"]))
    semana = [f for f in filas if f["enviado"].date() <= DIAS[-1]]
    lunes_sig = [f for f in filas if f["enviado"].date() > DIAS[-1]]

    def de(chat, dia=None, suena=None, lista=semana):
        return [f for f in lista if f["chat"] == chat and (dia is None or f["enviado"].date() == dia) and (suena is None or f["suena"] == suena)]

    print("-- La semana, por rol --")
    debe(not pendientes and len(hechos) == 22 and vueltas == 30, "pasaron las 22 cosas del guion, en 30 vueltas de lunes a viernes (seis por día) y una el lunes siguiente")
    criticas = [f for f in de("5551") if f["tipo"] == "bandera"]
    debe(len(criticas) == 6 and all(f["suena"] for f in criticas) and {f["clave"] for f in criticas} == {"hallazgo:%d" % H[r] for r in ("R16", "R17", "R18", "R20", "R04", "R12")},
         "al Admin le suenan las 6 banderas críticas (R16, R17, R20, R18, R04 vencida, R12), una vez cada una")
    callados = collections.Counter(f["tipo"] for f in de("5551", suena=False))
    debe(len(de("5551", suena=True)) == 6 and callados == {"diferencias": 2, "investigacion": 1, "investigacion_vence": 1, "cierre_control": 5, "semana_admin": 1},
         "y sin sonido: 2 de diferencias por decidir, la investigación al abrirse y la víspera de vencer, 5 cierres de control y la semana anterior (%d)" % sum(callados.values()))
    g = collections.Counter((f["tipo"], f["suena"]) for f in de("5552"))
    debe(g == {("ajuste", True): 1, ("ajuste_recuerda", True): 1, ("cierre_recepcion", False): 5, ("semana_gerencial", False): 1},
         "a Gerencia le suenan 2 (aprobar el ajuste y su recordatorio a la mañana siguiente); sin sonido, 5 cierres del día y la semana anterior")
    c = de("5553")
    debe(len(c) == 3 and all(f["tipo"] == "entrada" and f["suena"] for f in c) and [f["enviado"].date() for f in c] == DIAS[2:] and [f["estado"] for f in c] == ["borrado", "borrado", "resuelto"],
         "a Compras del 202 le suena la entrada pendiente una vez por día (miércoles, jueves y viernes): el de ayer se borra y el último se cierra al registrarla")
    debe(de("5554") == [] and not [x for x in n8.llamadas if x[1] == "5554"], "a Compras del 203 no le llega nada: la entrada era del 202")

    print("\n-- Nada se repite, y lo que se cierra se edita --")
    repetidos = [k for k, n in collections.Counter((f["clave"], f["chat"]) for f in filas if f["tipo"] != "entrada").items() if n > 1]
    debe(not repetidos, "ningún mensaje sale dos veces a la misma persona (fuera del recordatorio diario de Compras)")
    por_clave = {f["clave"]: f for f in filas}
    cierres = {"hallazgo:%d" % H["R16"]: "revisado por Raúl Patrón", "difs:REC-S-2": "decididas", "ajuste:AJ-S-1": "aprobado", "ajuste_recuerda:AJ-S-1": "aprobado",
               "hallazgo:%d" % H["R20"]: "resuelto", "hallazgo:%d" % H["R04"]: "resuelto", "inv:INV-S-1": "cerrada", "inv_vence:INV-S-1": "cerrada"}
    debe(all(por_clave[k]["estado"] in ("resuelto", "revisado") and por_clave[k]["cierre"] == v for k, v in cierres.items()),
         "los 8 que se cerraron en la semana quedaron editados con cómo se cerraron (revisado por…, decididas, aprobado, resuelto, cerrada)")
    abiertos = sorted(f["clave"] for f in semana if f["estado"] == "enviado" and f["tipo"] not in BA.INFORMES)
    debe(abiertos == sorted(["hallazgo:%d" % H["R17"], "hallazgo:%d" % H["R18"], "hallazgo:%d" % H["R12"], "difs:REC-S-4"]),
         "y siguen sin editar los 4 que el viernes seguían abiertos (R17, R18, R12 y las diferencias de REC-S-4)")
    ediciones = [x for x in n8.llamadas if x[0] == "editar"]
    borrados = [x for x in n8.llamadas if x[0] == "borrar"]
    debe(len(ediciones) == 9 and len(borrados) == 2 and all(x[1] == "5553" for x in borrados), "n8n recibió 9 ediciones y 2 borrados (los dos recordatorios de Compras)")

    print("\n-- Lo que no es crítico no llega como mensaje --")
    sueltas = [f for f in filas if f["tipo"] == "bandera" and f["clave"] not in {"hallazgo:%d" % h for h in H.values()}]
    debe(not sueltas, "las observaciones (R21, R23, R24, R25, R26) no salen como mensaje")
    controles = {f["enviado"].date(): f["texto"] for f in filas if f["tipo"] == "cierre_control"}
    donde = {"R23": DIAS[0], "R24": DIAS[1], "R26": DIAS[2], "R25": DIAS[3], "R21": DIAS[4]}
    debe(all(("· %s" % r) in controles[d] for r, d in donde.items()), "van como línea del cierre de control de su día (R23 el lunes, R24 el martes, R26 el miércoles, R25 el jueves, R21 el viernes)")
    maximo = max(len(de(chat, d, True)) for chat in QUIEN for d in DIAS)
    debe(maximo <= 2, "en el peor día, a una persona le suenan %d mensajes" % maximo)
    debe(sorted((f["tipo"], f["chat"], f["suena"]) for f in lunes_sig) == [("semana_admin", "5551", False), ("semana_gerencial", "5552", False)],
         "el lunes siguiente a las 08:05 sale el informe de esta semana, sin sonido: el de control al Admin y el de recepción a Gerencia")

    # ── La tabla ────────────────────────────────────────────────────────────
    L = ["# Etapa 6 · Una semana simulada del bot de auditoría", "",
         "Lo genera `cierre_semanal/banco_semana_auditoria.py` con el bot de verdad (`bot_auditoria.correr`) y un n8n de mentira. No se edita a mano: si cambia, cambió lo que el bot manda.", "",
         "- **La semana:** del lunes 16 al viernes 20 de noviembre de 2026, seis vueltas por día (08:05, 10:05, 12:05, 14:05, 16:05 y la del cierre, 18:10).",
         "- **Con el bot prendido**, sin marcha blanca y con la transición terminada: todo lo cubre el bot de auditoría.",
         "- **Las personas:** un Admin / auditor, una persona de Gerencia, Compras del 101 y 202, y Compras del 203.", "",
         "## Cuántos mensajes recibe cada quien", "",
         "Cada celda dice los mensajes de ese día y, entre paréntesis, cuántos suenan.", "",
         "| Rol | " + " | ".join(n.capitalize() for n in NOMBRE_DIA) + " | La semana | Suenan |", "|---|" + "---|" * 7]
    for chat, nombre in QUIEN.items():
        celdas = ["%d (%d)" % (len(de(chat, d)), len(de(chat, d, True))) if de(chat, d) else "—" for d in DIAS]
        L.append("| %s | %s | **%d** | **%d** |" % (nombre, " | ".join(celdas), len(de(chat)), len(de(chat, suena=True))))
    L += ["", "- En total salieron **%d mensajes** en la semana y **%d sonaron**." % (len(semana), sum(1 for f in semana if f["suena"])),
          "- En el peor día, a una misma persona le sonaron **%d**." % maximo,
          "- El lunes, el Admin y Gerencia reciben además el informe de la semana anterior (sin sonido); el de esta semana les llega el lunes siguiente a las 08:05.", "",
          "## Por tipo de mensaje", "", "| Mensaje | Para | Cuántos | Suena |", "|---|---|---|---|"]
    por_tipo = collections.OrderedDict()
    for f in semana:
        k = (que_es(f["clave"], f["tipo"]), QUIEN[f["chat"]], "sí" if f["suena"] else "no")
        por_tipo[k] = por_tipo.get(k, 0) + 1
    for (cosa, para, suena), n in por_tipo.items():
        L.append("| %s | %s | %d | %s |" % (cosa, para, n, suena))
    L += ["", "## Vuelta por vuelta: lo que había pasado y lo que hizo el bot", "",
          "Solo las vueltas en que pasó algo. Los dos cierres de las 18:10 van aparte, abajo.", "",
          "| Vuelta | Lo que había pasado desde la anterior | Lo que hizo el bot |", "|---|---|---|"]
    corto = lambda chat: QUIEN[chat].split(" (")[0].replace("Admin / auditor", "Admin")      # noqa: E731
    for ahora in momentos:
        entraron = [(c, q) for c, q, v in vistos if v == ahora]
        nuevos = [f for f in semana if f["enviado"] == ahora and f["tipo"] not in BA.INFORMES]
        cerrados = [f for f in filas if f["cerrado"] == ahora]
        if not (entraron or nuevos or cerrados):
            continue
        hizo = ["%s a %s%s" % (que_es(f["clave"], f["tipo"]), corto(f["chat"]), " 🔔" if f["suena"] else "") for f in nuevos]
        hizo += ["borra el mensaje de ayer de Compras" if f["estado"] == "borrado" else "edita «%s» → «%s»" % (que_es(f["clave"], f["tipo"]), f["cierre"]) for f in cerrados]
        if not hizo:
            hizo = ["Nada: es una observación y va en el cierre de control de las 18:10"]
        L.append("| %s %s | %s | %s |" % (NOMBRE_DIA[ahora.weekday()], ahora.strftime("%H:%M"),
                                         "; ".join("%s · %s" % (c.strftime("%H:%M"), q) for c, q in entraron) if entraron else "Nada nuevo: le tocaba por el calendario",
                                         "; ".join(hizo)))
    L += ["", "- 🔔 = suena. Lo demás llega en silencio.",
          "- Cada día a las 18:10 salen además el cierre de control (Admin) y el cierre de recepción (Gerencia), sin sonido.",
          "- Las observaciones (R21, R23, R24, R25, R26) no llegan como mensaje: van como línea del cierre de control de su día.", "",
          "## Cómo quedó el viernes", "",
          "- **Cerrados y editados (%d):** %s." % (len(cierres), "; ".join(sorted({"%s → «%s»" % (que_es(k, por_clave[k]["tipo"]), v) for k, v in cierres.items()}))),
          "- **Siguen abiertos (%d):** las banderas de R17, R18 y R12, y las diferencias de REC-S-4. Su mensaje queda como salió hasta que el caso se cierre." % len(abiertos),
          "- **Compras:** tres mensajes en tres días por la misma entrada; el de ayer se borra cada mañana y el último quedó «en el SIC por la referencia».", ""]
    texto = "\n".join(L)
    antes = SALIDA.read_text(encoding="utf-8") if SALIDA.exists() else None
    if antes != texto:
        SALIDA.write_text(texto, encoding="utf-8", newline="\n")
    debe(SALIDA.read_text(encoding="utf-8") == texto and "| Admin / auditor |" in texto, "la tabla quedó en planificacion/etapa-06/semana-simulada.md%s" % ("" if antes == texto else " (escrita ahora)"))
    print("\n" + "\n".join(L[11:19]))

    # ── El catalogo: el texto real de cada mensaje, por rol ─────────────────
    print("\n-- El catálogo --")
    enviados = [x for x in n8.llamadas if x[0] == "enviar"]
    debe(len(enviados) == len(filas), "cada mensaje de aud.mensaje tiene su envío a n8n, en el mismo orden (%d)" % len(filas))
    for f, x in zip(filas, enviados):
        f["msg"] = x[2]
    editados = {}
    for x in n8.llamadas:
        if x[0] == "editar":
            editados[x[2]] = x[3]["texto"]             # por ID de mensaje: como quedo

    def ejemplo(clave=None, tipo=None, dia=None):
        for f in filas:
            if (clave is None or f["clave"] == clave) and (tipo is None or f["tipo"] == tipo) and (dia is None or f["enviado"].date() == dia):
                return f["msg"]
        raise KeyError((clave, tipo, dia))

    # Tres casos que la semana no trae: marcha blanca, la transicion a medias y el informe del mes.
    aparte = N8nFalso()
    p.cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'auditoria.marcha_blanca_hasta' AND vigente_hasta IS NULL")
    p.cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                     VALUES ('auditoria.marcha_blanca_hasta', DATEADD(second, 1, SYSDATETIME()), '2026-12-31', 'texto', 'banco')""")
    A.time.sleep(1.1)
    p.cur.execute("""INSERT INTO mod.der_rec_entrada (rec_id, almacen, proveedor_nombre, recibida_en, situacion, entrada, lectura, horas_habiles, ejecucion_id, calculado_ts)
                     VALUES ('REC-S-8', '101', 'PROVEEDOR CIBAO', ?, 'ENTRADA PENDIENTE', NULL, ?, 20, 0, SYSDATETIME())""", a(DIAS[4], 10, 0), a(dt.date(2026, 11, 24), 8, 0))
    BA.correr(p.cur, a(dt.date(2026, 11, 24), 8, 5), aparte, LISTA, enlazar=lambda r_: "http://servicio/exp/" + r_, transicion=TODO_CUBIERTO)
    blanca = next(x[2] for x in aparte.llamadas if x[0] == "enviar" and "Entrada pendiente" in x[2]["texto"])
    debe(blanca["texto"].startswith("<i>(para Compras: Casandra)</i>") and next(x[1] for x in aparte.llamadas if x[2] is blanca) == "5551",
         "en marcha blanca, lo de Compras le llega al Admin y dice para quién era")
    p.cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'auditoria.marcha_blanca_hasta' AND vigente_hasta IS NULL")
    p.cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                     VALUES ('auditoria.marcha_blanca_hasta', DATEADD(second, 1, SYSDATETIME()), '2026-11-01', 'texto', 'banco')""")
    A.time.sleep(1.1)
    hallazgo(p, "R17", "B", "CONTEO CORREGIDO", "REC-S-8", "C-8", a(dt.date(2026, 11, 24), 11, 0), "PROVEEDOR CIBAO")
    hallazgo(p, "R24", "A", "CONDUCE SIN FIRMA", "REC-S-8", "DEV-8", a(dt.date(2026, 11, 24), 12, 0), "PROVEEDOR CIBAO")
    medias = T.config(True, ["resumen.diario", "conteo.corregido"], T.leer()["cubre_con"])
    BA.correr(p.cur, a(dt.date(2026, 11, 24), 18, 10), aparte, LISTA, dia=True, transicion=medias)
    a_medias = next(x[2] for x in aparte.llamadas if x[0] == "enviar" and x[2]["texto"].startswith("<b>Cierre del día · control</b>") and "Fuera de esta lista" in x[2]["texto"])
    debe("· R17" in a_medias["texto"].split("Fuera de esta lista")[0] and "R24 (1)" in a_medias["texto"].split("Fuera de esta lista")[1],
         "con la transición a medias, el cierre de control trae lo cubierto (R17) y dice al pie lo que quedó fuera (R24)")
    BA.correr(p.cur, a(dt.date(2026, 12, 1), 8, 5), aparte, LISTA, transicion=TODO_CUBIERTO)
    del_mes = next(x[2] for x in aparte.llamadas if x[0] == "enviar" and x[1] == "5552" and "noviembre" in x[2]["texto"].split("\n")[0].lower())
    debe(not del_mes["suena"], "el primer día hábil de diciembre, Gerencia recibe el mes anterior, sin sonido")

    def bloque(titulo, cuando, msg, nota=None):
        botones = " ".join("[%s]" % b["texto"] for b in msg["botones"])
        out = ["### %s" % titulo, "", "- **Cuándo:** %s" % cuando, "- **Suena:** %s" % ("sí" if msg["suena"] else "no") + (" · **Botones:** %s" % botones if botones else "")]
        if nota:
            out.append("- %s" % nota)
        return out + ["", "```", msg["texto"], "```", ""]

    r16, r20 = "hallazgo:%d" % H["R16"], "hallazgo:%d" % H["R20"]
    K = ["# Etapa 6 · Catálogo de mensajes del bot de auditoría", "",
         "Lo genera `cierre_semanal/banco_semana_auditoria.py`: es el texto real que armó `mensajes_auditoria.py` en la semana simulada (`semana-simulada.md`), tal como se lo manda a Telegram. No se edita a mano.", "",
         "- Los `<b>` y `<a>` son el formato de Telegram: en el teléfono se ven en negrita y como enlace.",
         "- Los nombres, las recepciones y los montos son de la semana simulada.",
         "- Las observaciones (R21 a R26, salvo lo crítico) no tienen mensaje propio: van como línea del cierre de control.",
         "- Las alertas de salud («Falla en recepción», «Sin señal», «El cierre no está corriendo») salen por este mismo bot desde el flujo de salud; sus textos están en `n8n/salud_mensajes.js`.", "",
         "## Admin / auditor", ""]
    K += bloque("Bandera crítica de un hecho", "al nacer un hallazgo crítico de R16 (factura repetida), R17 (conteo corregido) o R18 (misma persona).",
                ejemplo(r16), "No se cierra sola: el Admin toca [Revisado] y el mensaje se edita a «✓ revisado por …».")
    K += bloque("Bandera crítica que se cierra sola", "al nacer un hallazgo crítico de R19, R20, R04 (entrada distinta o vencida) o R12 (referencia que no existe).",
                ejemplo(r20), "Se edita a «✓ resuelto» cuando el caso se cierra.")
    K += bloque("Diferencias por decidir", "cuando una recepción tiene diferencias que persisten. Una por recepción, no una por producto.", ejemplo("difs:REC-S-2"),
                "Se edita a «✓ decididas» cuando se deciden todas.")
    K += bloque("Investigación", "al abrirse una investigación.", ejemplo("inv:INV-S-1"))
    K += bloque("Investigación: vence mañana", "el día hábil anterior al vencimiento, si sigue abierta.", ejemplo("inv_vence:INV-S-1"))
    K += bloque("Cierre del día · control", "cada día hábil, en la vuelta del cierre (18:10). No se edita después.", ejemplo(tipo="cierre_control", dia=DIAS[3]),
                "Trae las banderas que nacieron ese día, por tipo, y lo que sigue abierto de antes. Cada bandera lleva su enlace a la recepción.")
    K += bloque("La semana anterior · control", "el lunes después de las 08:00 (o el primer día que pueda, hasta el viernes).", next(f["msg"] for f in lunes_sig if f["tipo"] == "semana_admin"))
    K += ["## Gerencia", ""]
    K += bloque("Aprobar ajuste", "cuando se propone un ajuste que necesita a gerencia.", ejemplo("ajuste:AJ-S-1"), "Se edita a «✓ aprobado» o «✓ rechazado».")
    K += bloque("Recordatorio: aprobar ajuste", "a la mañana siguiente (día hábil, después de las 08:00), si sigue sin aprobar. Una sola vez.", ejemplo("ajuste_recuerda:AJ-S-1"))
    K += bloque("Cierre del día · recepción", "cada día hábil, en la vuelta del cierre (18:10). No se edita después.", ejemplo(tipo="cierre_recepcion", dia=DIAS[0]))
    K += bloque("La semana anterior · recepción", "el lunes después de las 08:00, con su tendencia contra la semana de antes.", next(f["msg"] for f in lunes_sig if f["tipo"] == "semana_gerencial"))
    K += bloque("El mes anterior · recepción", "el primer día hábil del mes (o hasta el día 7).", del_mes)
    K += ["## Compras", ""]
    K += bloque("Entrada pendiente en el SIC", "a los 2 días hábiles de recibida sin entrada en el SIC, a Compras de ese almacén. Cada día hábil sale uno nuevo y el de ayer se borra.",
                ejemplo(tipo="entrada"), "Se edita cuando la entrada aparece en el SIC («✓ ligada · …» o «✓ en el SIC por la referencia»).")
    K += ["## Cuando el caso se cierra", "", "El mensaje se edita: queda su primera línea y cómo se cerró, sin botones.", ""]
    for titulo, clave in (("Revisado por el Admin", r16), ("Resuelto", r20), ("Diferencias decididas", "difs:REC-S-2"), ("Ajuste aprobado", "ajuste:AJ-S-1")):
        mid = next(A.R._txt(m) for (m,) in p.cur.execute("SELECT mensaje_id FROM aud.mensaje WHERE clave = ?", clave).fetchall())
        K += ["### %s" % titulo, "", "```", editados[mid], "```", ""]
    K += ["## En marcha blanca", "", "Mientras dure (`auditoria.marcha_blanca_hasta`), todo le llega solo al Admin y cada mensaje dice para quién era.", "",
          "```", blanca["texto"], "```", "",
          "## Durante la transición", "",
          "Lo que todavía avisa el bot de recepción no se repite aquí. El cierre de control lo dice al pie (aquí, con `resumen.diario` y `conteo.corregido` ya cubiertos y `conduce.sin_firma` todavía no).", "",
          "```", a_medias["texto"], "```", ""]
    texto_k = "\n".join(K)
    # Los codigos de hallazgo (H47-0003) salen del contador de la base de verdad: se renumeran por orden de aparicion, para que
    # el catalogo no cambie de una corrida a otra.
    codigos = {}
    texto_k = re.sub(r"\bH\d\d-\d{4}\b", lambda m: codigos.setdefault(m.group(0), "H47-%04d" % (len(codigos) + 1)), texto_k)
    debe(texto_k.count("### ") == 17 and "REC-S-1" in texto_k and "🔴" in texto_k, "el catálogo trae 13 mensajes por rol y 4 formas de cierre, con su texto real")
    antes_k = CATALOGO.read_text(encoding="utf-8") if CATALOGO.exists() else None
    if antes_k != texto_k:
        CATALOGO.write_text(texto_k, encoding="utf-8", newline="\n")
    debe(CATALOGO.read_text(encoding="utf-8") == texto_k, "quedó en planificacion/etapa-06/catalogo-auditoria.md%s" % ("" if antes_k == texto_k else " (escrito ahora)"))

debe.fin("LA SEMANA SIMULADA")
