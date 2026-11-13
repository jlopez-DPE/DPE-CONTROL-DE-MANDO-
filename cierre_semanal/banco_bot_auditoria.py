# -*- coding: utf-8 -*-
"""
banco_bot_auditoria.py - F3b: el motor del bot de auditoria (bot_auditoria.py), con un flujo de n8n de mentira.

Por rol: la bandera alta al Admin (con [Revisado] en los hechos; ni lo A, ni lo heredado, ni el modo prueba), las diferencias
por decidir (una por REC), la investigacion (al abrirse y el dia habil anterior al vencimiento), el ajuste a gerencia (y su
recordatorio a la manana siguiente), la entrada pendiente a compras de su almacen (y el recordatorio diario que borra el de
ayer). Sin repetir; lo que se cierra se edita. Marcha blanca: todo al Admin. Apagado: no manda ni escribe. Si n8n no recibe,
queda fallido y se reintenta. Todo en una transaccion que se deshace.

    python banco_bot_auditoria.py
"""
import datetime as dt

import apoyo_reglas_recepcion as A
import bot_auditoria as BA
import transicion as T

# F6: este banco prueba el bot con la transición terminada (todo lo cubre él). La transición en true, en false y a medias
# es banco_transicion.py.
T.leer = lambda carpeta=None: T.config(False)

debe = A.Debe()
LUNES = dt.datetime(2026, 11, 16, 10, 0)      # un lunes de la semana 47, a las 10:00

LISTA = {"personas": [{"nombre": "Raúl", "rol": "admin_auditor", "telegram": "5551", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Gerente", "rol": "gerencial", "telegram": "5552", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Casandra", "rol": "compras", "telegram": "5553", "correo": "", "almacenes": {101, 202}, "activo": True},
                      {"nombre": "Pablo", "rol": "compras", "telegram": "5554", "correo": "", "almacenes": {203}, "activo": True}],
         "fallas": ["5551"], "errores": []}


class N8nFalso:
    def __init__(self):
        self.llamadas, self.siguiente, self.caido, self.toques = [], 100, False, []

    def buzon(self):
        t, self.toques = self.toques, []
        return t

    def enviar(self, chat, msg):
        self.llamadas.append(("enviar", chat, msg))
        if self.caido:
            return False, None, "http 500"
        self.siguiente += 1
        return True, str(self.siguiente), None

    def editar(self, chat, mid, msg):
        self.llamadas.append(("editar", chat, mid, msg))
        return True, None

    def borrar(self, chat, mid):
        self.llamadas.append(("borrar", chat, mid))
        return True, None

    def de(self, tipo):
        return [c for c in self.llamadas if c[0] == tipo]


def hallazgo(p, regla, sev, tipo, rec, entidad, heredado=False, modo_prueba=False, estado="Abierta"):
    eid = A.R.abrir_ejecucion(p.cur, tipo="manual", modo="marcha_blanca")
    A.R.registrar(p.cur, eid, {"regla_id": regla, "severidad": sev, "tipo": tipo, "documento_erp": rec, "conteo_wms": entidad, "variante": entidad,
                               "almacen_id": 101, "empresa": "DPE", "tercero": "PLASTIFAR SA", "detalle": "%s en %s" % (tipo, rec), "sla_horas": 24,
                               "semana_hecho": "2026-W47", "es_heredado": heredado, "modo_prueba": modo_prueba,
                               "estado_inicial": "Modo prueba" if modo_prueba else None})
    return p.cur.execute("SELECT MAX(hallazgo_id) FROM aud.hallazgo").fetchone()[0]


def mensajes(p, clave=None):
    sql = "SELECT clave, chat, estado, mensaje_id, para_rol, cierre_texto, texto FROM aud.mensaje"
    filas = p.cur.execute(sql + (" WHERE clave = ?" if clave else "") + " ORDER BY mensaje_pk", *([clave] if clave else [])).fetchall()
    return [dict(zip(("clave", "chat", "estado", "mid", "para_rol", "cierre", "texto"), f)) for f in filas]


def preparar(p, marcha_hasta="2026-11-01"):
    p.cur.execute("DELETE FROM aud.mensaje")
    p.cur.execute("DELETE FROM aud.revisado")
    p.parametro("auditoria.bot_activo", "1")
    p.cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'auditoria.marcha_blanca_hasta' AND vigente_hasta IS NULL")
    p.cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                     VALUES ('auditoria.marcha_blanca_hasta', DATEADD(second, 1, SYSDATETIME()), ?, 'texto', 'banco')""", marcha_hasta)
    p.parametro("wms.url_diferencias", "0")
    # F4: este banco prueba los mensajes por caso. El lunes tocaria ademas el informe de la semana (banco_cierre_diario.py):
    # con -1 dias no sale ningun dia.
    p.parametro("auditoria.informe_semana_dias", "-1")
    A.time.sleep(1.1)


print("-- Por rol, sin marcha blanca --")
with A.Prueba() as p:
    preparar(p)
    h16 = hallazgo(p, "R16", "B", "FACTURA REPETIDA EN EL SERVICIO", "REC-T-1", "T-1")
    h19 = hallazgo(p, "R19", "B", "INVESTIGACIÓN VENCIDA", "REC-T-2", "INV-0")
    hallazgo(p, "R21", "A", "DIFERENCIA SIN DECIDIR", "REC-T-3", "D-9")                       # A: no es bandera
    hallazgo(p, "R17", "B", "CONTEO CORREGIDO", "REC-T-4", None, heredado=True)                # heredado: no avisa
    hallazgo(p, "R18", "A", "MISMA PERSONA · MODO PRUEBA", "REC-T-5", None, modo_prueba=True)  # modo prueba: no avisa
    p.meter("mod.fct_rec_diferencia", [{"dif_id": d, "rec_id": "REC-T-6", "almacen": "101", "master_id": m, "cantidad": -5, "rd_impacto": -240,
                                       "estado": "Persistente", "creada_en": A.hace(dias=1, desde=LUNES), "proveedor_nombre": "GRUPO PPF"}
                                      for d, m in (("D-1", "T1652"), ("D-2", "T1248"))])
    p.meter("mod.fct_rec_investigacion", [{"inv_id": "INV-1", "dif_id": "D-1", "rec_id": "REC-T-6", "almacen": "101", "master_id": "T1652",
                                           "estado": "abierta", "abierta_en": A.hace(dias=1, desde=LUNES), "vence_en": dt.datetime(2026, 11, 18, 17, 0)}])
    p.meter("mod.fct_rec_ajuste", [{"ajuste_id": "AJ-1", "dif_id": "D-2", "rec_id": "REC-T-6", "almacen": "101", "master_id": "T1248", "cantidad": -12,
                                    "rd_monto": -12750, "requiere_gerencia": 1, "estado": "propuesto", "propuesto_por": "7",
                                    "propuesto_en": dt.datetime(2026, 11, 16, 9, 30)}])
    p.cur.execute("DELETE FROM mod.der_rec_entrada")
    p.cur.execute("""INSERT INTO mod.der_rec_entrada (rec_id, almacen, proveedor_nombre, recibida_en, situacion, entrada, lectura, horas_habiles, ejecucion_id, calculado_ts)
                     VALUES ('REC-T-7', '202', 'INDUSTRIAS NIGUA', ?, 'ENTRADA PENDIENTE', NULL, ?, 50, 0, SYSDATETIME()),
                            ('REC-T-8', '203', 'PLASTIFAR SA', ?, 'ENTRADA PENDIENTE', NULL, ?, 50, 0, SYSDATETIME())""",
                  A.hace(dias=3, desde=LUNES), LUNES, A.hace(dias=3, desde=LUNES), LUNES)
    n8 = N8nFalso()
    r = BA.correr(p.cur, LUNES, n8, LISTA, enlazar=lambda rec: "http://servicio/exp/" + rec)
    env = {(c[1], c[2]["texto"].split("\n")[0][:40]) for c in n8.de("enviar")}
    claves = {(m["clave"], m["chat"]) for m in mensajes(p)}
    debe(("hallazgo:%d" % h16, "5551") in claves and ("hallazgo:%d" % h19, "5551") in claves and not r["marcha_blanca"],
         "las banderas altas (R16, R19) al Admin; sin marcha blanca")
    debe(not any(m["clave"].startswith("hallazgo:") and m["clave"] not in ("hallazgo:%d" % h16, "hallazgo:%d" % h19) for m in mensajes(p)),
         "ni la R21 (A), ni la heredada, ni la de modo prueba")
    b16 = [c for c in n8.de("enviar") if "Factura repetida" in c[2]["texto"]][0][2]
    debe([x.get("url") or x.get("accion") for x in b16["botones"]] == ["http://servicio/exp/REC-T-1", "revisado"] and b16["suena"],
         "la de R16 trae [Ver la recepción] y [Revisado] (es un hecho) y suena")
    debe([m["chat"] for m in mensajes(p, "difs:REC-T-6")] == ["5551"] and "2 productos" in mensajes(p, "difs:REC-T-6")[0]["texto"],
         "diferencias por decidir: una sola por REC, al Admin, con 2 productos")
    debe([m["chat"] for m in mensajes(p, "inv:INV-1")] == ["5551"] and not mensajes(p, "inv_vence:INV-1"),
         "la investigación al abrirse, al Admin; el lunes todavía no avisa el vencimiento (vence el miércoles)")
    debe([m["chat"] for m in mensajes(p, "ajuste:AJ-1")] == ["5552"] and not mensajes(p, "ajuste_recuerda:AJ-1"),
         "aprobar ajuste a gerencia; el recordatorio es para mañana")
    debe([m["chat"] for m in mensajes(p, "entrada:REC-T-7")] == ["5553"] and [m["chat"] for m in mensajes(p, "entrada:REC-T-8")] == ["5554"],
         "la entrada pendiente a compras de su almacén (Casandra el 202, Pablo el 203)")
    debe(all(m["mid"] for m in mensajes(p)) and all(m["estado"] == "enviado" for m in mensajes(p)), "cada mensaje con el ID que devolvió n8n")
    total = len(n8.de("enviar"))
    r = BA.correr(p.cur, LUNES + dt.timedelta(minutes=30), n8, LISTA)
    debe(len(n8.de("enviar")) == total and not r["enviar"], "la vuelta siguiente no repite nada")

    print("\n-- El martes: recordatorios y avisos del día anterior --")
    martes = LUNES + dt.timedelta(days=1, hours=-2)            # martes 08:00
    r = BA.correr(p.cur, martes - dt.timedelta(minutes=30), n8, LISTA)
    debe(not mensajes(p, "ajuste_recuerda:AJ-1") and not n8.de("borrar"), "a las 07:30, antes de auditoria.recordar_hora, nada")
    r = BA.correr(p.cur, martes + dt.timedelta(minutes=5), n8, LISTA)
    debe([m["chat"] for m in mensajes(p, "ajuste_recuerda:AJ-1")] == ["5552"] and "Recordatorio" in mensajes(p, "ajuste_recuerda:AJ-1")[0]["texto"],
         "a las 08:05 el recordatorio del ajuste a gerencia, una vez")
    ent = mensajes(p, "entrada:REC-T-7")
    debe([m["estado"] for m in ent] == ["borrado", "enviado"] and ("borrar", "5553", ent[0]["mid"]) in n8.llamadas,
         "la entrada pendiente: el mensaje de ayer se borra y sale uno nuevo")
    debe([m["chat"] for m in mensajes(p, "inv_vence:INV-1")] == ["5551"] and "vence mañana" in mensajes(p, "inv_vence:INV-1")[0]["texto"],
         "el martes (día hábil anterior al miércoles 18) avisa que la investigación vence mañana")
    BA.correr(p.cur, martes + dt.timedelta(hours=3), n8, LISTA)
    debe(len(mensajes(p, "entrada:REC-T-7")) == 2 and len(mensajes(p, "ajuste_recuerda:AJ-1")) == 1, "el mismo día no se repite")

    print("\n-- Lo que se cierra se edita --")
    p.cur.execute("UPDATE mod.fct_rec_diferencia SET estado = 'Ajustada' WHERE rec_id = 'REC-T-6'")
    p.cur.execute("UPDATE mod.fct_rec_ajuste SET estado = 'aprobado' WHERE ajuste_id = 'AJ-1'")
    p.cur.execute("UPDATE mod.fct_rec_investigacion SET estado = 'cerrada' WHERE inv_id = 'INV-1'")
    p.cur.execute("UPDATE mod.fct_rec_recepcion SET entrada_erp_base = 'DPE', entrada_erp_id = 12345 WHERE rec_id = 'REC-T-7'")
    p.meter("mod.fct_rec_recepcion", [{"rec_id": "REC-T-7", "almacen": "202", "estado": "Recibida", "entrada_erp": "ligada", "entrada_erp_base": "DPE",
                                      "entrada_erp_id": 12345}])
    p.cur.execute("UPDATE mod.der_rec_entrada SET situacion = 'LIGADA Y CUADRA' WHERE rec_id = 'REC-T-7'")
    p.cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE hallazgo_id = ?", h19)
    r = BA.correr(p.cur, martes + dt.timedelta(hours=4), n8, LISTA)
    cierres = {m["clave"]: m["cierre"] for m in mensajes(p) if m["estado"] in ("resuelto", "revisado")}
    debe(cierres.get("difs:REC-T-6") == "decididas" and cierres.get("ajuste:AJ-1") == "aprobado" and cierres.get("ajuste_recuerda:AJ-1") == "aprobado"
         and cierres.get("inv:INV-1") == "cerrada" and cierres.get("inv_vence:INV-1") == "cerrada" and cierres.get("hallazgo:%d" % h19) == "resuelto"
         and cierres.get("entrada:REC-T-7") == "ligada · DPE 12345",
         "cada uno con lo que pasó: decididas, aprobado, cerrada, resuelto, ligada · DPE 12345 (%s)" % sorted(cierres.items()))
    ed = [c for c in n8.de("editar") if "✓ ligada · DPE 12345 · 12:00" in c[3]["texto"]]
    debe(ed and ed[0][3]["botones"] == [] and ed[0][1] == "5553", "la edición: «✓ ligada · DPE 12345 · 12:00», sin botones, en el chat de compras")
    n_ed = len(n8.de("editar"))
    BA.correr(p.cur, martes + dt.timedelta(hours=5), n8, LISTA)
    debe(len(n8.de("editar")) == n_ed, "y no se vuelve a editar")
    p.cur.execute("UPDATE aud.hallazgo SET estado = 'Reabierta' WHERE hallazgo_id = ?", h19)
    BA.correr(p.cur, martes + dt.timedelta(hours=6), n8, LISTA)
    debe([m["estado"] for m in mensajes(p, "hallazgo:%d" % h19)] == ["resuelto", "enviado"], "si el hallazgo se reabre, sale un mensaje nuevo")

print("\n-- Marcha blanca: todo al Admin --")
with A.Prueba() as p:
    preparar(p, marcha_hasta="2026-11-20")
    p.cur.execute("DELETE FROM mod.der_rec_entrada")
    p.cur.execute("""INSERT INTO mod.der_rec_entrada (rec_id, almacen, proveedor_nombre, recibida_en, situacion, entrada, lectura, horas_habiles, ejecucion_id, calculado_ts)
                     VALUES ('REC-T-7', '202', 'INDUSTRIAS NIGUA', ?, 'ENTRADA PENDIENTE', NULL, ?, 50, 0, SYSDATETIME())""", A.hace(dias=3, desde=LUNES), LUNES)
    p.meter("mod.fct_rec_ajuste", [{"ajuste_id": "AJ-1", "rec_id": "REC-T-6", "almacen": "101", "master_id": "T1248", "cantidad": -12, "rd_monto": -12750,
                                    "requiere_gerencia": 1, "estado": "propuesto", "propuesto_por": "7", "propuesto_en": dt.datetime(2026, 11, 16, 9, 30)}])
    n8 = N8nFalso()
    r = BA.correr(p.cur, LUNES, n8, LISTA)
    debe(r["marcha_blanca"] and {c[1] for c in n8.de("enviar")} == {"5551"}, "hasta auditoria.marcha_blanca_hasta, todo va solo al Admin")
    debe([m["para_rol"] for m in mensajes(p, "entrada:REC-T-7")] == ["compras"]
         and mensajes(p, "entrada:REC-T-7")[0]["texto"].startswith("<i>(para Compras: Casandra)</i>")
         and mensajes(p, "ajuste:AJ-1")[0]["texto"].startswith("<i>(para Gerencia: Gerente)</i>"),
         "y cada uno dice a quién le tocaba (Compras: Casandra; Gerencia: Gerente)")

print("\n-- Apagado y n8n caído --")
with A.Prueba() as p:
    preparar(p)
    p.parametro("auditoria.bot_activo", "0")
    hallazgo(p, "R16", "B", "FACTURA REPETIDA EN EL SIC", "FACT-1", "DPE|8|1")
    n8 = N8nFalso()
    r = BA.correr(p.cur, LUNES, n8, LISTA)
    debe(r["en_seco"] and len(r["enviar"]) == 1 and not n8.llamadas and not mensajes(p),
         "con auditoria.bot_activo = 0 dice lo que mandaría (1), pero no llama a n8n ni escribe aud.mensaje")
    p.parametro("auditoria.bot_activo", "1")
    n8.caido = True
    r = BA.correr(p.cur, LUNES, n8, LISTA)
    debe(r["fallidos"] == 1 and [m["estado"] for m in mensajes(p)] == ["fallido"], "si n8n no recibe, queda «fallido»")
    n8.caido = False
    r = BA.correr(p.cur, LUNES + dt.timedelta(minutes=10), n8, LISTA)
    debe(r["fallidos"] == 0 and [m["estado"] for m in mensajes(p)] == ["fallido", "enviado"], "y la vuelta siguiente lo reintenta")

print("\n-- [Revisado]: el buzón justifica el hecho y el mensaje se edita --")
with A.Prueba() as p:
    preparar(p)
    h16 = hallazgo(p, "R16", "B", "FACTURA REPETIDA EN EL SIC", "FACT-9", "DPE|8|9")
    h19 = hallazgo(p, "R19", "B", "INVESTIGACIÓN VENCIDA", "REC-T-2", "INV-0")
    n8 = N8nFalso()
    BA.correr(p.cur, LUNES, n8, LISTA)
    n8.toques = [{"hallazgo_id": h16, "usuario": "Raúl Patrón", "chat": "5551", "ts": "2026-11-16T14:20:00Z"},
                 {"hallazgo_id": h19, "usuario": "Raúl Patrón", "chat": "5551", "ts": "2026-11-16T14:21:00Z"},
                 {"hallazgo_id": 999999999, "usuario": "Raúl Patrón", "chat": "5551", "ts": "2026-11-16T14:22:00Z"}]
    r = BA.correr(p.cur, LUNES + dt.timedelta(minutes=30), n8, LISTA)
    est = dict(p.cur.execute("SELECT hallazgo_id, estado FROM aud.hallazgo WHERE hallazgo_id IN (?, ?)", h16, h19).fetchall())
    debe(r["revisados"] == {"justificado": 1, "ya_cerrado": 0, "no_es_hecho": 1, "desconocido": 1} and A.R._txt(est[h16]) == "Justificada"
         and A.R._txt(est[h19]) == "Abierta", "el hecho (R16) queda «Justificada»; la R19 no es un hecho y no se toca; el hallazgo que no existe se anota")
    ev = p.eventos(h16)
    debe(ev[-1][0] == "revisa" and "revisado por Raúl Patrón" in ev[-1][2], "con su evento «revisa» y quién lo revisó")
    m16 = mensajes(p, "hallazgo:%d" % h16)
    debe(m16[0]["estado"] == "revisado" and m16[0]["cierre"] == "revisado por Raúl Patrón"
         and any(c[0] == "editar" and "✓ revisado por Raúl Patrón" in c[3]["texto"] for c in n8.llamadas),
         "en la misma vuelta su mensaje se edita: «✓ revisado por Raúl Patrón · hh:mm»")
    n_rev = p.cur.execute("SELECT COUNT(*) FROM aud.revisado").fetchone()[0]
    debe(n_rev == 3, "los tres toques quedan en aud.revisado (%d)" % n_rev)
    p.parametro("auditoria.bot_activo", "0")
    n8.toques = [{"hallazgo_id": h16, "usuario": "X", "chat": "5551", "ts": "2026-11-16T15:00:00Z"}]
    BA.correr(p.cur, LUNES + dt.timedelta(hours=1), n8, LISTA)
    debe(len(n8.toques) == 1, "apagado, no pide el buzón (no se mandó nada que revisar)")

debe.fin("bot de auditoría")
