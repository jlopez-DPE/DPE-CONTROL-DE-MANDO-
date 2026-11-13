# -*- coding: utf-8 -*-
"""
banco_cierre_diario.py - F4: el cierre diario del bot de auditoria y la pagina de recepcion de los PDF gerenciales.

Un miercoles sintetico (18/11/2026, con proveedores inventados) en una transaccion que se deshace:

  1. Los numeros (recepcion_cierre.py): como cerro el dia (recepciones por almacen, entregas por proveedor, diferencias,
     patio), decisiones (ajustes por aprobar, incompletas repetidas con su borde, investigaciones vencidas), lo que viene
     (agenda del proximo dia habil, OC atrasadas por proveedor) y el control (las banderas del dia por tipo, sin lo heredado
     ni lo de prueba, el modo prueba aparte, lo que sigue abierto, lo que no es hallazgo). Lo marcado como prueba no cuenta.
  2. Los textos (mensajes_auditoria.py): el cierre de control, el de recepcion, la semana y el mes; cortos, sin sonido ni
     botones; el de control con el enlace de cada bandera y su tope.
  3. El motor (bot_auditoria.py): los dos informes salen solo en la vuelta del cierre, una vez, a quien toca; no se editan
     despues; en marcha blanca van al Admin; apagado, se muestran sin pedir enlaces; el lunes la semana y el dia 1 el mes.
  4. La pagina (recepcion_pdf.py): las tres partes, la tendencia en la semana, el interruptor, y los PDF de verdad: el del dia
     con 2 paginas y los de la semana y el mes con 3 (entrega.py --mostrar --con-recepcion: no manda nada).

    python banco_cierre_diario.py              las pruebas
    python banco_cierre_diario.py --ejemplos   ademas escribe planificacion/etapa-06/cierre-diario-ejemplo.md y la captura
                                               de la pagina (ejemplo-pagina-recepcion.png), con el dia sintetico
"""
import datetime as dt
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import apoyo_reglas_recepcion as A
import bot_auditoria as BA
import transicion as T

# F6: este banco prueba el bot con la transición terminada (todo lo cubre él). La transición en true, en false y a medias
# es banco_transicion.py.
T.leer = lambda carpeta=None: T.config(False)
import mensajes_auditoria as M
import recepcion_cierre as RC
import recepcion_pdf as RX
import reporte as RP

debe = A.Debe()
AQUI = Path(__file__).resolve().parent
DIA = dt.date(2026, 11, 18)                         # miercoles
CIERRE = dt.datetime(2026, 11, 18, 18, 10)          # la vuelta del cierre
LUNES, DOMINGO = dt.date(2026, 11, 16), dt.date(2026, 11, 22)
ROBLE, CIBAO, ORIENTE, VEGA, NORTE = "PROVEEDOR ROBLE", "PROVEEDOR CIBAO", "PROVEEDOR ORIENTE", "PROVEEDOR VEGA", "PROVEEDOR NORTE"

LISTA = {"personas": [{"nombre": "Raúl", "rol": "admin_auditor", "telegram": "5551", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Gerente", "rol": "gerencial", "telegram": "5552", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Casandra", "rol": "compras", "telegram": "5553", "correo": "", "almacenes": {101, 202}, "activo": True}],
         "fallas": ["5551"], "errores": []}


class N8nFalso:
    def __init__(self):
        self.llamadas, self.siguiente = [], 100

    def buzon(self):
        return []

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

    def de(self, tipo):
        return [c for c in self.llamadas if c[0] == tipo]


def a(d, h, m=0):
    return dt.datetime.combine(d, dt.time(h, m))


def hallazgo(p, regla, sev, tipo, rec, entidad, tercero=ROBLE, heredado=False, modo_prueba=False, detectado=None):
    eid = A.R.abrir_ejecucion(p.cur, tipo="manual", modo="marcha_blanca")
    A.R.registrar(p.cur, eid, {"regla_id": regla, "severidad": sev, "tipo": tipo, "documento_erp": rec, "conteo_wms": entidad, "variante": entidad,
                               "almacen_id": 101, "empresa": "DPE", "tercero": tercero, "detalle": "%s en %s" % (tipo, rec), "sla_horas": 24,
                               "semana_hecho": "2026-W47", "es_heredado": heredado, "modo_prueba": modo_prueba,
                               "estado_inicial": "Modo prueba" if modo_prueba else None})
    hid = p.cur.execute("SELECT MAX(hallazgo_id) FROM aud.hallazgo").fetchone()[0]
    p.cur.execute("UPDATE aud.hallazgo SET detectado_ts = ? WHERE hallazgo_id = ?", detectado or a(DIA, 12), hid)
    return hid


def rec(rec_id, alm, prov, recibida, faltantes=0, sobrantes=0, tipo="completa", **mas):
    f = {"rec_id": rec_id, "almacen": alm, "proveedor_nombre": prov, "estado": "Recibida", "recibida_en": recibida, "entrega_faltantes": faltantes,
         "entrega_sobrantes": sobrantes, "entrega_tipo": tipo}
    f.update(mas)
    return f


def linea(linea_id, rec_id, **mas):
    f = {"linea_id": linea_id, "rec_id": rec_id, "almacen": "101", "master_id": "M-" + linea_id}
    f.update(mas)
    return f


def sembrar(p):
    """El miercoles 18/11/2026 y lo de alrededor."""
    c = p.cur
    for t in ("mod.fct_rec_agenda", "mod.fct_oc", "mod.der_oc_plazo", "mod.der_rec_entrada", "aud.mensaje", "aud.revisado"):
        c.execute("DELETE FROM %s" % t)
    p.meter("mod.dim_rec_usuario", [{"usuario_id": "7", "nombre": "Santa"}])
    # Las recepciones del dia: cuatro que cuentan (tres del 101 y una del 202), una de prueba y una borrada en el origen.
    p.meter("mod.fct_rec_recepcion", [
        rec("REC-D-1", "101", ROBLE, a(DIA, 9, 30), faltantes=2, tipo="incompleta"),
        rec("REC-D-2", "101", CIBAO, a(DIA, 11)),
        rec("REC-D-3", "202", ORIENTE, a(DIA, 14), sobrantes=1, tipo="sobrante"),
        rec("REC-D-4", "101", ROBLE, a(DIA, 15), faltantes=1, tipo="incompleta"),
        rec("REC-D-P", "101", ROBLE, a(DIA, 10), faltantes=1, tipo="incompleta", es_prueba=1),
        rec("REC-D-B", "101", CIBAO, a(DIA, 10), faltantes=1, tipo="incompleta", borrado_en_origen_ts=a(DIA, 12)),
        # La semana: el martes, y el lunes una sin entrada (tardia el miercoles a las 18:10) y otra ligada el mismo dia.
        rec("REC-A-1", "202", ORIENTE, a(dt.date(2026, 11, 17), 10), faltantes=1, tipo="incompleta"),
        rec("REC-L-1", "101", CIBAO, a(LUNES, 8), entrada_erp="pendiente"),
        rec("REC-L-2", "101", CIBAO, a(LUNES, 9), entrada_erp="ligada", entrada_erp_en=a(LUNES, 15)),
        # La semana anterior (la tendencia) y las incompletas viejas (las repetidas: ROBLE llega a 4 en 30 dias; VEGA a 2, con una del dia 31).
        rec("REC-W-1", "101", NORTE, a(dt.date(2026, 11, 11), 10), faltantes=1, tipo="incompleta"),
        rec("REC-W-2", "101", NORTE, a(dt.date(2026, 11, 12), 10)),
        rec("REC-V-1", "101", ROBLE, a(dt.date(2026, 11, 2), 10), faltantes=1, tipo="incompleta"),
        rec("REC-V-2", "101", ROBLE, a(dt.date(2026, 10, 25), 10), faltantes=1, tipo="incompleta"),
        rec("REC-V-3", "101", VEGA, a(dt.date(2026, 10, 19), 10), faltantes=1, tipo="incompleta"),      # hace 31 dias: fuera de la ventana
        rec("REC-V-4", "101", VEGA, a(dt.date(2026, 10, 25), 10), faltantes=1, tipo="incompleta"),
        rec("REC-V-5", "101", VEGA, a(dt.date(2026, 11, 5), 10), faltantes=1, tipo="incompleta")])
    p.meter("mod.fct_rec_linea", [
        linea("L1", "REC-D-1", falta=10, rd_falta=12000), linea("L2", "REC-D-1", falta=5, rd_falta=7934.52), linea("L3", "REC-D-1", recibido=40),
        linea("L4", "REC-D-2", averiado=3, rd_averiado=900), linea("L5", "REC-D-2", devuelto=2, devuelto_motivo="calidad"),
        linea("L6", "REC-D-3", sobrante=4, sobrante_tipo="bonificacion"),
        linea("L7", "REC-D-4", falta=2, rd_falta=4100),
        linea("L8", "REC-D-P", falta=9, rd_falta=99999), linea("L9", "REC-D-B", falta=9, rd_falta=88888),
        linea("L10", "REC-A-1", falta=1, rd_falta=1500), linea("L11", "REC-W-1", falta=1, rd_falta=3000),
        linea("L12", "REC-V-1", falta=1, rd_falta=2000), linea("L13", "REC-V-2", falta=1, rd_falta=1000)])
    # El patio: 40, 70 y 150 minutos, y uno sin salida; el de prueba no cuenta.
    p.meter("mod.fct_rec_turno", [
        {"turno_id": "T1", "almacen": "101", "estado_cola": "atendido", "atencion_inicio": a(DIA, 9), "salida": a(DIA, 9, 40)},
        {"turno_id": "T2", "almacen": "101", "estado_cola": "atendido", "atencion_inicio": a(DIA, 10), "salida": a(DIA, 11, 10)},
        {"turno_id": "T3", "almacen": "202", "estado_cola": "atendido", "atencion_inicio": a(DIA, 13), "salida": a(DIA, 15, 30)},
        {"turno_id": "T4", "almacen": "101", "estado_cola": "atencion", "atencion_inicio": a(DIA, 16)},
        {"turno_id": "TP", "almacen": "101", "estado_cola": "atendido", "atencion_inicio": a(DIA, 8), "salida": a(DIA, 17), "es_prueba": 1}])
    p.meter("mod.fct_rec_diferencia", [
        {"dif_id": "D1", "rec_id": "REC-D-1", "almacen": "101", "master_id": "M1", "cantidad": -5, "rd_impacto": -5000, "estado": "Persistente",
         "creada_en": a(DIA, 12), "proveedor_nombre": ROBLE},
        {"dif_id": "D2", "rec_id": "REC-D-2", "almacen": "101", "master_id": "M2", "cantidad": 3, "rd_impacto": 2450, "estado": "Ajustada",
         "creada_en": a(DIA, 13), "motivo_nombre": "Error de despacho", "proveedor_nombre": CIBAO},
        {"dif_id": "D3", "rec_id": "REC-D-2", "almacen": "101", "master_id": "M3", "cantidad": 1, "rd_impacto": 80, "estado": "Menor", "creada_en": a(DIA, 13)},
        {"dif_id": "DP", "rec_id": "REC-D-P", "almacen": "101", "master_id": "M4", "cantidad": 9, "rd_impacto": 77777, "estado": "Persistente",
         "creada_en": a(DIA, 13), "es_prueba": 1}])
    p.meter("mod.fct_rec_ajuste", [
        {"ajuste_id": "AJ-1", "dif_id": "D1", "rec_id": "REC-D-1", "almacen": "101", "master_id": "M1", "cantidad": -12, "rd_monto": -12750,
         "requiere_gerencia": 1, "estado": "propuesto", "propuesto_por": "7", "propuesto_en": a(dt.date(2026, 11, 17), 9, 30)},
        {"ajuste_id": "AJ-2", "rec_id": "REC-D-2", "almacen": "101", "master_id": "M2", "cantidad": 4, "rd_monto": 8000, "requiere_gerencia": 1,
         "estado": "propuesto", "propuesto_por": "7", "propuesto_en": a(DIA, 14)},
        {"ajuste_id": "AJ-3", "rec_id": "REC-D-2", "almacen": "101", "master_id": "M3", "cantidad": 4, "rd_monto": 9000, "requiere_gerencia": 1,
         "estado": "aprobado", "propuesto_en": a(DIA, 14)},
        {"ajuste_id": "AJ-P", "rec_id": "REC-D-P", "almacen": "101", "master_id": "M4", "cantidad": 4, "rd_monto": 55555, "requiere_gerencia": 1,
         "estado": "propuesto", "propuesto_en": a(DIA, 14), "es_prueba": 1}])
    p.meter("mod.fct_rec_investigacion", [
        {"inv_id": "INV-1", "rec_id": "REC-A-1", "almacen": "202", "master_id": "M9", "estado": "abierta", "vence_en": a(dt.date(2026, 11, 17), 17)},
        {"inv_id": "INV-2", "rec_id": "REC-D-1", "almacen": "101", "master_id": "M1", "estado": "abierta", "vence_en": a(dt.date(2026, 11, 20), 17)},
        {"inv_id": "INV-3", "rec_id": "REC-V-1", "almacen": "101", "master_id": "M8", "estado": "cerrada", "vence_en": a(dt.date(2026, 11, 10), 17)}])
    # Los conteos: un previo descartado hoy y otro ayer; el del estante (8 cuadraron, 2 a recuento) y el recuento (1 persistente, 1 cuadro, 1 sin contar).
    p.meter("mod.fct_rec_conteo", [
        {"conteo_id": "PRV-1", "tipo": "existencia", "almacen": "101", "estado": "Cancelado", "provisional": 1, "cerrado_en": a(DIA, 10),
         "descartado_motivo": "el stock del SIC cambió"},
        {"conteo_id": "PRV-2", "tipo": "existencia", "almacen": "101", "estado": "Cancelado", "provisional": 1, "cerrado_en": a(dt.date(2026, 11, 17), 10),
         "descartado_motivo": "no se había iniciado"},
        {"conteo_id": "CE-1", "tipo": "existencia", "almacen": "101", "estado": "Con diferencia", "provisional": 0, "rec_id": "REC-D-1"},
        {"conteo_id": "CR-1", "tipo": "recuento", "almacen": "101", "estado": "Finalizado", "provisional": 0, "rec_id": "REC-D-1"}])
    p.meter("mod.fct_rec_conteo_linea",
            [{"conteo_id": "CE-1", "master_id": "E%d" % i, "conteo_tipo": "existencia", "estado_linea": "cerrada" if i < 8 else "a_recontar",
              "contado_en": a(DIA, 10)} for i in range(10)]
            + [{"conteo_id": "CR-1", "master_id": "E8", "conteo_tipo": "recuento", "estado_linea": "persistente", "contado_en": a(DIA, 11)},
               {"conteo_id": "CR-1", "master_id": "E9", "conteo_tipo": "recuento", "estado_linea": "cerrada", "contado_en": a(DIA, 11)},
               {"conteo_id": "CR-1", "master_id": "E7", "conteo_tipo": "recuento", "estado_linea": "sin_contar"}])
    # Los avisos: uno sin respuesta, uno fallido, tres atendidos por una persona (4, 10 y 30 minutos) y uno informativo.
    p.meter("mod.fct_rec_aviso", [
        {"evento_id": "E1", "aviso_id": 1, "tipo": "llegada.confirmar", "creado_en": a(DIA, 9), "canal": "telegram", "clase": "aviso", "estado": "enviado"},
        {"evento_id": "E1", "aviso_id": 2, "tipo": "llegada.confirmar", "creado_en": a(DIA, 9), "canal": "telegram", "clase": "recordatorio", "estado": "enviado"},
        {"evento_id": "E2", "aviso_id": 3, "tipo": "conteo.asignar", "creado_en": a(DIA, 9), "atendido_en": a(DIA, 9, 4), "canal": "telegram", "clase": "aviso",
         "estado": "retirado", "tiempo_respuesta_min": 4},
        {"evento_id": "E3", "aviso_id": 4, "tipo": "turno.nuevo", "creado_en": a(DIA, 10), "atendido_en": a(DIA, 10, 10), "canal": "telegram", "clase": "aviso",
         "estado": "retirado", "tiempo_respuesta_min": 10},
        {"evento_id": "E4", "aviso_id": 5, "tipo": "turno.nuevo", "creado_en": a(DIA, 11), "atendido_en": a(DIA, 11, 30), "canal": "telegram", "clase": "aviso",
         "estado": "retirado", "tiempo_respuesta_min": 30},
        {"evento_id": "E5", "aviso_id": 6, "tipo": "etapa.llego", "creado_en": a(DIA, 11), "atendido_en": a(DIA, 11), "canal": "correo", "clase": "aviso",
         "estado": "fallido"},
        {"evento_id": "E6", "aviso_id": 7, "tipo": "etapa.llego", "creado_en": a(DIA, 12), "atendido_en": a(DIA, 12), "canal": "telegram", "clase": "aviso",
         "estado": "enviado"}])
    # La agenda: el jueves 19 (tres camiones), el lunes 23 (uno) y la de hoy, que no es «lo que viene».
    p.meter("mod.fct_rec_agenda", [
        {"fecha": dt.date(2026, 11, 19), "almacen": "101", "proveedor": ROBLE, "origen": "acordada", "hora": "09:00"},
        {"fecha": dt.date(2026, 11, 19), "almacen": "101", "proveedor": CIBAO, "origen": "oc", "franja": "mañana", "orden": "OC-5"},
        {"fecha": dt.date(2026, 11, 19), "almacen": "202", "proveedor": ORIENTE, "origen": "habitual", "franja": "tarde"},
        {"fecha": dt.date(2026, 11, 23), "almacen": "101", "proveedor": VEGA, "origen": "habitual", "franja": "mañana"},
        {"fecha": DIA, "almacen": "101", "proveedor": NORTE, "origen": "habitual", "franja": "mañana"}])
    # Las OC: ROBLE (plazo 8) con dos atrasadas y una en plazo; CIBAO (sin historial: 15 dias) con una atrasada; una con entrega
    # parcial; y tres que no cuentan: de mas de 180 dias, de importacion y de un almacen fuera del alcance.
    c.execute("""INSERT INTO mod.der_oc_plazo (proveedor_clave, proveedor_nombre, proveedor_id, n, p25, mediana, p75, p90, con_plazo, plazo_dias,
                 con_historial, extraccion_id, calculado_ts) VALUES (?, ?, 1, 12, 3, 5, 7, 8, 1, 8, 1, 0, ?)""", ROBLE, ROBLE, CIERRE)
    for orden, prov, dias, suc, emp, recibidas in (("OC-1", ROBLE, 20, 101, "DPE", 0), ("OC-2", ROBLE, 30, 101, "DPE", 0), ("OC-3", ROBLE, 5, 101, "DPE", 0),
                                                   ("OC-4", CIBAO, 16, 202, "DPE", 0), ("OC-5", CIBAO, 10, 101, "DPE", 0), ("OC-6", ORIENTE, 40, 101, "DPE", 5),
                                                   ("OC-7", VEGA, 200, 101, "DPE", 0), ("OC-8", VEGA, 60, 101, "OPT", 0), ("OC-9", VEGA, 60, 204, "DPE", 0)):
        c.execute("""INSERT INTO mod.fct_oc (empresa, orden_id, fecha, proveedor_id, proveedor_nombre, sucursal_id, estado, pendiente, lineas,
                     lineas_pendientes, unidades_pedidas, unidades_pendientes, unidades_recibidas, extraccion_id, cargado_ts)
                     VALUES (?, ?, ?, 1, ?, ?, 'Abierta', 1, 1, 1, 100, 100, ?, 0, ?)""", emp, orden, DIA - dt.timedelta(days=dias), prov, suc, recibidas, CIERRE)


def sembrar_banderas(p):
    """Las banderas del dia. Devuelve los ids por nombre."""
    h = {"r17a": hallazgo(p, "R17", "B", "CONTEO CORREGIDO", "REC-D-1", None),
         "r17b": hallazgo(p, "R17", "B", "CONTEO CORREGIDO", "REC-D-4", None),
         "r24": hallazgo(p, "R24", "A", "CHOFER SE NEGÓ A FIRMAR", "REC-D-2", None, tercero=CIBAO),
         "r04": hallazgo(p, "R04", "B", "ENTRADA PENDIENTE, VENCIDA", "REC-A-1", "REC-A-1", tercero=ORIENTE),
         "modo": hallazgo(p, "R18", "A", "MISMA PERSONA · MODO PRUEBA", "REC-D-3", "CE-9", modo_prueba=True),
         "heredado": hallazgo(p, "R19", "B", "INVESTIGACIÓN VENCIDA", "REC-V-1", "INV-9", heredado=True),
         "prueba": hallazgo(p, "R16", "B", "FACTURA REPETIDA EN EL SERVICIO", "REC-D-P", "T-9"),
         "revisado": hallazgo(p, "R23", "A", "CONFIRMÓ QUIEN CONTÓ", "REC-D-3", None, tercero=ORIENTE),
         "ayer": hallazgo(p, "R20", "B", "AJUSTE SIN REFERENCIA", "REC-A-1", "AJ-9", detectado=a(dt.date(2026, 11, 17), 12)),
         "otra": hallazgo(p, "R04", "B", "SIN ENTRADA ERP", "REC-20261118-1", "X-1")}
    p.cur.execute("UPDATE aud.hallazgo SET estado = 'Justificada', resolucion = 'marcado como prueba en el servicio (022): no es operación' WHERE hallazgo_id = ?",
                  h["prueba"])
    p.cur.execute("UPDATE aud.hallazgo SET estado = 'Justificada', resolucion = 'revisado por Raúl Patrón en el bot de auditoría' WHERE hallazgo_id = ?",
                  h["revisado"])
    return h


def preparar_bot(p, marcha_hasta="2026-11-01"):
    p.parametro("auditoria.bot_activo", "1")
    p.cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'auditoria.marcha_blanca_hasta' AND vigente_hasta IS NULL")
    p.cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                     VALUES ('auditoria.marcha_blanca_hasta', DATEADD(second, 1, SYSDATETIME()), ?, 'texto', 'banco')""", marcha_hasta)
    p.parametro("wms.url_diferencias", "0")
    A.time.sleep(1.1)


def mensajes(p, tipo=None):
    filas = p.cur.execute("SELECT clave, chat, estado, tipo, para_rol, texto, suena FROM aud.mensaje ORDER BY mensaje_pk").fetchall()
    out = [dict(zip(("clave", "chat", "estado", "tipo", "para_rol", "texto", "suena"), f)) for f in filas]
    return [m for m in out if tipo is None or m["tipo"] == tipo]


def sin_etiquetas(t):
    return re.sub(r"<[^>]+>", "", t)


EJEMPLOS = {}

print("-- 1. Los números del día --")
with A.Prueba() as p:
    sembrar(p)
    ids = sembrar_banderas(p)
    d = RC.datos(p.cur, DIA, DIA, CIERRE)
    c = d["cerro"]
    debe(c["recepciones"] == 4 and c["por_almacen"] == [("101", 3), ("202", 1)],
         "cuatro recepciones (101: 3, 202: 1); la de prueba y la borrada en el origen no cuentan (%s, %s)" % (c["recepciones"], c["por_almacen"]))
    roble = c["proveedores"][0]
    debe(c["incompletas"] == 2 and abs(c["rd_falta"] - 24034.52) < 0.01 and roble["proveedor"] == ROBLE and roble["recepciones"] == 2
         and roble["incompletas"] == 2 and abs(roble["rd_falta"] - 24034.52) < 0.01,
         "dos incompletas, las dos de %s, por RD$ 24,034.52; el proveedor que más faltó va primero (%s)" % (ROBLE, round(c["rd_falta"], 2)))
    por = {q["proveedor"]: q for q in c["proveedores"]}
    debe(c["con_sobrante"] == 1 and por[ORIENTE]["con_sobrante"] == 1 and abs(c["rd_averia"] - 900) < 0.01 and por[CIBAO]["con_averia"] == 1
         and c["devueltas"] == 1 and por[CIBAO]["devueltas"] == 1, "una con sobrante (ORIENTE), una avería de RD$ 900 y una línea devuelta (CIBAO)")
    debe(c["diferencias"] == {"n": 2, "rd": 7450.0, "menores": 1}, "dos diferencias confirmadas por RD$ 7,450; la menor va aparte y la de prueba no cuenta (%s)" % c["diferencias"])
    t = c["patio"]
    debe(t["n"] == 3 and t["mediana_min"] == 70 and t["max_min"] == 150 and t["sin_salida"] == 1,
         "el patio: mediana 70 min, máximo 150, uno sin salida; el turno de prueba no cuenta (%s)" % t)
    x = d["decisiones"]
    debe([j["ajuste_id"] for j in x["ajustes"]] == ["AJ-1", "AJ-2"] and x["rd_ajustes"] == 20750 and x["ajustes"][0]["dias"] == 1
         and x["ajustes"][0]["propuso"] == "Santa", "dos ajustes por aprobar, el mayor primero, RD$ 20,750; ni el aprobado ni el de prueba")
    debe([(r["proveedor"], r["n"]) for r in x["repetidas"]] == [(ROBLE, 4)] and abs(x["repetidas"][0]["rd_falta"] - 27034.52) < 0.01,
         "incompletas repetidas: solo ROBLE (4 en 30 días, RD$ 27,034.52); VEGA tiene 2 dentro de la ventana y una del día 31 (%s)"
         % [(r["proveedor"], r["n"]) for r in x["repetidas"]])
    p.parametro("gerencia.incompletas_dias", "31")
    A.time.sleep(1.1)
    debe({r["proveedor"]: r["n"] for r in RC.decisiones(p.cur, CIERRE)["repetidas"]} == {ROBLE: 4, VEGA: 3}, "con la ventana en 31 días entra VEGA con 3")
    p.parametro("gerencia.incompletas_dias", "30")
    p.parametro("gerencia.incompletas_repetidas", "2")
    A.time.sleep(1.1)
    debe({r["proveedor"]: r["n"] for r in RC.decisiones(p.cur, CIERRE)["repetidas"]} == {ROBLE: 4, VEGA: 2}, "y con el mínimo en 2, también (con sus 2)")
    p.parametro("gerencia.incompletas_repetidas", "3")
    A.time.sleep(1.1)
    debe([i["inv_id"] for i in x["investigaciones"]] == ["INV-1"], "una investigación vencida (la del 17/11); ni la que vence el 20 ni la cerrada")
    v = d["viene"]
    debe(v["manana"] == dt.date(2026, 11, 19) and len(v["agenda"]) == 3 and v["agenda_por_almacen"] == [("101", 2), ("202", 1)],
         "lo que viene: el jueves 19, tres camiones (101: 2, 202: 1); la agenda de hoy no entra")
    v2 = RC.viene(p.cur, dt.date(2026, 11, 20), CIERRE.date())
    debe(v2["manana"] == dt.date(2026, 11, 23) and len(v2["agenda"]) == 1, "desde el viernes 20, lo que viene es el lunes 23 (un camión)")
    oc = {q["proveedor"]: q for q in v["oc_proveedores"]}
    debe(v["oc_atrasadas"] == 3 and set(oc) == {ROBLE, CIBAO} and oc[ROBLE]["n"] == 2 and oc[ROBLE]["mas_vieja_dias"] == 30 and oc[ROBLE]["plazo_dias"] == 8
         and oc[ROBLE]["con_historial"] and oc[CIBAO]["n"] == 1 and oc[CIBAO]["plazo_dias"] == 15 and not oc[CIBAO]["con_historial"]
         and v["oc_proveedores"][0]["proveedor"] == ROBLE,
         "tres OC atrasadas de dos proveedores: ROBLE 2 (plazo 8, la más vieja de 30 días) y CIBAO 1 (sin historial: 15); la de 5 y la de 10 días están en plazo")
    debe(v["oc_saldo"] == 1 and v["oc_saldo_txt"] == "1 OC con saldo pendiente",
         "la de entrega parcial va en un renglón aparte; no cuentan la de 200 días, la de importación ni la del 204")
    debe(RC.hay_algo(d), "hay algo que decir del día")

    print("\n-- 2. El control del Admin --")
    k = RC.control(p.cur, DIA, DIA)
    tipos = [(g["regla"], g["tipo"], g["sev"], len(g["casos"])) for g in k["grupos"]]
    debe(tipos == [("R04", "ENTRADA PENDIENTE, VENCIDA", "B", 1), ("R17", "CONTEO CORREGIDO", "B", 2), ("R23", "CONFIRMÓ QUIEN CONTÓ", "A", 1),
                   ("R24", "CHOFER SE NEGÓ A FIRMAR", "A", 1)] and k["criticos"] == 3 and k["observaciones"] == 2,
         "las banderas del día por tipo, lo crítico primero: 3 críticos y 2 observaciones (%s)" % tipos)
    todos = {cc["hallazgo_id"] for g in k["grupos"] for cc in g["casos"]}
    debe(not ({ids["heredado"], ids["prueba"], ids["otra"], ids["ayer"], ids["modo"]} & todos),
         "fuera: lo heredado, lo justificado por ser de prueba, lo de ayer, lo de modo prueba y lo que no es de recepción (R04 de una tarea del WMS)")
    rev = [cc for g in k["grupos"] for cc in g["casos"] if cc["hallazgo_id"] == ids["revisado"]]
    debe(rev and not rev[0]["abierto"], "lo que ya se revisó hoy sigue en la lista, marcado como cerrado")
    debe([cc["hallazgo_id"] for cc in k["modo_prueba"]] == [ids["modo"]] and k["siguen"] == {"B": 1, "A": 0},
         "el modo prueba va aparte (1) y de antes sigue abierto 1 crítico (%s)" % k["siguen"])
    b = k["bajas"]
    debe(b["descartados"]["n"] == 1 and b["descartados"]["motivos"][0][0] == "el stock del SIC cambió" and b["avisos"]["sin_respuesta"] == 1
         and b["avisos"]["tipos"] == [("llegada.confirmar", 1)] and b["avisos"]["fallidos"] == 1,
         "lo que no es hallazgo: un conteo previo descartado hoy (el de ayer no), un aviso sin respuesta (un evento, aunque tuvo recordatorio) y uno fallido")

    print("\n-- 3. La semana --")
    s = RC.semana_control(p.cur, LUNES, DOMINGO, CIERRE)
    debe(s["lineas"] == 10 and s["cuadraron"] == 8 and s["cuadre_pct"] == 80 and s["recuentos"] == 2 and s["recuentos_100"] == 20 and s["confirmaron"] == 1,
         "cuadre a la primera 80 % (8 de 10); 20 recuentos por cada 100 líneas (lo sin contar no cuenta); 1 confirmó la diferencia")
    debe(dict(s["motivos"]) == {"Error de despacho": 1, "sin decidir": 1}, "las diferencias por motivo, sin las menores (%s)" % s["motivos"])
    debe(s["respuesta"] == {"n": 3, "mediana_min": 10, "p90_min": 30}, "tiempos de respuesta: 3 avisos, mediana 10 min, 9 de cada 10 en 30 (%s)" % s["respuesta"])
    debe(s["entradas"]["recibidas"] == 7 and s["entradas"]["tardias"] == 1,
         "entradas tardías: 1 de 7 (la del lunes a las 8:00 sin entrada lleva más de 48 horas hábiles; la ligada el mismo día no) (%s)" % s["entradas"])
    sem = RC.datos(p.cur, LUNES, DOMINGO, CIERRE, previo=RC.periodo_previo(LUNES, DOMINGO))
    debe(sem["cerro"]["recepciones"] == 7 and sem["previo"]["recepciones"] == 2 and abs(sem["previo"]["rd_falta"] - 3000) < 0.01
         and sem["previo"]["desde"] == dt.date(2026, 11, 9), "la semana (7 recepciones) contra la anterior (2, RD$ 3,000 que faltaron)")
    debe(RC.periodo_previo(dt.date(2026, 11, 1), dt.date(2026, 11, 30)) == (dt.date(2026, 10, 1), dt.date(2026, 10, 31))
         and RC.semana_anterior(dt.date(2026, 11, 23)) == (LUNES, DOMINGO) and RC.mes_anterior(dt.date(2026, 12, 1)) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30)),
         "los periodos: noviembre contra octubre; la semana anterior al lunes 23 es la del 16; el mes anterior al 1/12 es noviembre")

    print("\n-- 4. Los textos --")
    enlaces = {"REC-D-1": "http://servicio/exp/REC-D-1?c=1&d=2", "REC-A-1": "http://servicio/exp/REC-A-1"}
    mc = M.cierre_control(k, enlaces)
    tc = mc["texto"]
    EJEMPLOS["control"] = M.cierre_control(k, {})["texto"]
    debe(tc.split("\n")[0] == "<b>Cierre del día · control</b> · mié 18/11" and "🔴 3 críticos · 🟡 2 observaciones de recepción" in tc,
         "el cierre de control: la fecha y la cuenta (3 críticos, 2 observaciones)")
    debe(tc.count("\n• ") + tc.count("\n✓ ") == 5 and "🔴 <b>Conteo corregido</b> · R17" in tc and "🟡 <b>Chofer se negó a firmar</b> · R24" in tc
         and "\n✓ PROVEEDOR ORIENTE" in tc, "por tipo, un renglón por bandera (5) y lo ya revisado con ✓")
    debe('<a href="http://servicio/exp/REC-D-1?c=1&amp;d=2">ver</a>' in tc and tc.count("<a href=") == 2,
         "cada bandera con enlace lo trae (el & va escapado); la que no tiene enlace, sin él")
    debe("Modo prueba (no cuenta): 1 · Misma persona" in tc and "Conteos previos descartados: 1 (el stock del SIC cambió 1)" in tc
         and "Avisos sin respuesta: 1 · Avisos fallidos: 1" in tc and "Siguen abiertos de antes: 1 crítico" in tc,
         "aparte: el modo prueba, lo descartado, los avisos y lo que sigue abierto")
    debe(not mc["suena"] and mc["botones"] == [] and len(tc) <= M.LARGO and "RD$" not in tc, "sin sonido, sin botones, sin montos y dentro del largo de Telegram")
    muchos = dict(k, grupos=[{"regla": "R17", "tipo": "CONTEO CORREGIDO", "sev": "B",
                              "casos": [{"hallazgo_id": i, "codigo": "H47-%04d" % i, "regla": "R17", "tipo": "CONTEO CORREGIDO", "sev": "B", "estado": "Abierta",
                                         "almacen": 101, "tercero": ROBLE, "rec": "REC-X-%d" % i, "abierto": True} for i in range(20)]}], criticos=20, observaciones=0)
    tm = M.cierre_control(muchos, {})["texto"]
    debe(tm.count("\n• ") == M.TOPE_BANDERAS and "… y 8 más." in tm and len(tm) <= M.LARGO, "con 20 banderas lista %d y dice «… y 8 más»" % M.TOPE_BANDERAS)
    vacio = RC.control(p.cur, dt.date(2026, 11, 13), dt.date(2026, 11, 13))
    debe("✅ Hoy no nació ninguna bandera de recepción." in M.cierre_control(vacio)["texto"], "un día sin banderas lo dice en un renglón")
    mr = M.cierre_recepcion(d)
    tr = mr["texto"]
    EJEMPLOS["recepcion"] = tr
    plano = sin_etiquetas(tr).split("\n")
    debe(plano[:2] == ["Cierre del día · recepción · mié 18/11", "Cómo cerró"] and "Decisiones para usted" in plano and "Lo que viene" in plano,
         "el cierre de recepción, en sus tres partes")
    debe("• 4 recepciones · 101: 3 · 202: 1" in plano and "• Incompletas: 2 · faltó RD$ 24,035 · PROVEEDOR ROBLE" in plano
         and "• Diferencias confirmadas: 2 · RD$ 7,450" in plano and "• Camión en patio: mediana 1 h 10 min · máximo 2 h 30 min · 1 sin salida" in plano,
         "cómo cerró: recepciones por almacén, lo que faltó y de quién, las diferencias y el patio")
    debe("• 2 ajustes por aprobar · RD$ 20,750" in plano and "• Incompletas repetidas: PROVEEDOR ROBLE (4 en 30 días)" in plano
         and "• 1 investigación vencida" in plano, "decisiones: los ajustes, el proveedor que repite y la investigación vencida")
    debe("• Jue 19/11: 3 camiones esperados · 101: 2 · 202: 1" in plano and "• 3 OC atrasadas de 2 proveedores · 1 OC con saldo pendiente" in plano,
         "lo que viene: los camiones de mañana y las OC atrasadas")
    debe(not mr["suena"] and mr["botones"] == [] and len(plano) <= 14 and len(tr) <= M.LARGO, "sin sonido ni botones y en %d renglones" % len(plano))
    dv = RC.datos(p.cur, dt.date(2026, 11, 13), dt.date(2026, 11, 13), dt.datetime(2026, 11, 13, 18, 10))
    tv = sin_etiquetas(M.cierre_recepcion(dv)["texto"])
    debe("• Hoy no se recibió nada por el servicio." in tv and "Decisiones para usted" in tv, "un día sin recepciones lo dice y sigue con lo que hay que decidir")
    ms = M.periodo_gerencial(sem, M.titulo_semana(LUNES, DOMINGO), "la semana anterior", "En la semana")
    ts = sin_etiquetas(ms["texto"])
    EJEMPLOS["semana_gerencial"] = ms["texto"]
    debe(ts.split("\n")[0] == "Recepción · semana 47 (16/11 al 22/11)" and "• 7 recepciones · ▲ 5 vs. la semana anterior" in ts
         and "faltó RD$ 25,535 · ▲ RD$ 22,535 vs. la semana anterior" in ts and "• Decisiones pendientes hoy: 2 ajustes por aprobar" in ts,
         "la semana de gerencia, con su tendencia contra la anterior")
    ma = M.semana_admin(s, M.titulo_semana(LUNES, DOMINGO))
    ta = sin_etiquetas(ma["texto"])
    EJEMPLOS["semana_admin"] = ma["texto"]
    debe("• Cuadre a la primera: 80 % (8 de 10 líneas)" in ta and "• Recuentos: 20 por cada 100 líneas · 1 confirmó la diferencia" in ta
         and "• Tiempo de respuesta: mediana 10 min · 9 de cada 10 en 30 min o menos · 3 avisos" in ta
         and "• Entradas tardías: 1 de 7 recepciones (más de 2 días hábiles)" in ta and "Diferencias por motivo:" in ta,
         "la semana del Admin: cuadre, recuentos, motivos, tiempos y entradas tardías")
    debe("Sin recepciones por el servicio en la semana." in M.semana_admin(RC.semana_control(p.cur, dt.date(2026, 9, 7), dt.date(2026, 9, 13), CIERRE), "semana 37")["texto"],
         "una semana sin nada lo dice en un renglón")
    debe(M.minutos(48) == "48 min" and M.minutos(60) == "1 h" and M.minutos(130) == "2 h 10 min" and M.minutos(None) == "sin dato", "los minutos: 48 min, 1 h, 2 h 10 min")

    print("\n-- 5. La página de los PDF --")
    hp = RX.pagina(d, "dia", 2)
    vis = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", hp))
    debe(all(x in vis for x in ("Recepción de mercancía", "Cómo cerró el día", "Decisiones para usted", "Lo que viene", "Página 2")),
         "la página del día: el título, las tres partes y su número")
    debe("PROVEEDOR ROBLE 2 2 RD$ 24,035" in vis and "Aprobar ajuste de RD$ 12,750" in vis and "PROVEEDOR ROBLE: 4 entregas incompletas en 30 días" in vis
         and "Investigación vencida" in vis and "Camiones esperados el jue 19/11" in vis and "3 OC atrasadas de 2 proveedores" in vis
         and "15 días *" in vis, "con las entregas por proveedor, las decisiones, los camiones y las OC (la de sin historial, con *)")
    debe("vs." not in vis, "la del día no compara con nada")
    hs = RX.pagina(sem, "semana", 3)
    debe("vs. la semana anterior" in hs and "Página 3" in hs and "Cómo cerró la semana" in hs and "Semana 47" in hs, "la de la semana, con la tendencia y su número")
    doc = "<!doctype html><html><head><style>body{}</style></head><body><div class=\"pagina\">uno</div></body></html>"
    con = RX.agregar(doc, d, "dia", 2)
    debe(con.endswith("</body></html>") and con.count("</body>") == 1 and con.count("pagina rec") >= 1 and con.index("uno") < con.index("Recepción de mercancía")
         and ".pagina + .pagina { break-before: page; }" in con and con.count("</style>") == 1,
         "agregar(): la página va al final del reporte, con su hoja de estilos, y el documento sigue entero")
    debe(RX.agregar("<html>otra cosa</html>", d, "dia", 2) == "<html>otra cosa</html>", "si el reporte no tiene la forma esperada, sale igual")
    debe(not RX.activa(p.cur), "recepcion.pagina_pdf nace en 0: los gerenciales salen como siempre")
    p.parametro("recepcion.pagina_pdf", "1")
    A.time.sleep(1.1)
    debe(RX.activa(p.cur), "y con 1 la llevan")
    carpeta = Path(tempfile.mkdtemp(prefix="banco_cierre_diario_"))
    pdf = RP.imprimir(RX.sola(d, "dia"), carpeta / "recepcion.pdf", dejar_html=True)
    n = len(re.findall(rb"/Type\s*/Page[^s]", pdf.read_bytes()))
    debe(n == 1, "impresa por Edge con el día lleno, la página cabe en una hoja (%d)" % n)
    if "--ejemplos" in sys.argv:
        destino = AQUI.parent / "planificacion" / "etapa-06" / "ejemplo-pagina-recepcion.png"
        edge = next((e for e in RP.EDGE if Path(e).exists()), None)
        subprocess.run([edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=816,1056", "--screenshot=" + str(destino),
                        (carpeta / "recepcion.html").as_uri()], capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        print("  la captura: %s (%s)" % (destino.name, "escrita" if destino.exists() else "NO SE ESCRIBIÓ"))

print("\n-- 6. El motor: el cierre diario --")
with A.Prueba() as p:
    sembrar(p)
    ids = sembrar_banderas(p)
    preparar_bot(p)
    n8, pedidos = N8nFalso(), []

    def enlazar(r):
        pedidos.append(r)
        return "http://servicio/exp/" + r

    BA.correr(p.cur, a(DIA, 10), n8, LISTA, enlazar=enlazar)
    debe(not mensajes(p, "cierre_control") and not mensajes(p, "cierre_recepcion"), "en una vuelta cualquiera (10:00) no sale el cierre diario")
    r = BA.correr(p.cur, CIERRE, n8, LISTA, enlazar=enlazar, dia=True)
    mc, mr = mensajes(p, "cierre_control"), mensajes(p, "cierre_recepcion")
    debe([(m["clave"], m["chat"]) for m in mc] == [("cierre_control:2026-11-18", "5551")] and [(m["clave"], m["chat"]) for m in mr] == [("cierre_recepcion:2026-11-18", "5552")],
         "en la vuelta del cierre: el de control al Admin y el de recepción a gerencia")
    env = {c[2]["texto"].split("\n")[0]: c for c in n8.de("enviar")}
    ec, er = env.get("<b>Cierre del día · control</b> · mié 18/11"), env.get("<b>Cierre del día · recepción</b> · mié 18/11")
    debe(ec and er and not ec[2]["suena"] and not er[2]["suena"] and ec[2]["botones"] == [] and er[2]["botones"] == [] and not mc[0]["suena"],
         "los dos sin sonido y sin botones")
    debe(ec and ec[2]["texto"].count('<a href="http://servicio/exp/') == 5 and "• 4 recepciones" in er[2]["texto"],
         "el de control con el enlace de cada bandera (5, todas de una REC) y el de recepción con los números del día")
    total = len(n8.de("enviar"))
    BA.correr(p.cur, CIERRE + dt.timedelta(minutes=5), n8, LISTA, enlazar=enlazar, dia=True)
    debe(len(n8.de("enviar")) == total, "si la vuelta del cierre se repite, no salen otra vez")
    antes = len(n8.de("editar"))
    BA.correr(p.cur, a(dt.date(2026, 11, 19), 8, 5), n8, LISTA, enlazar=enlazar)
    editados = [c for c in n8.de("editar")[antes:] if "Cierre del día" in c[3]["texto"]]
    debe(not editados and [m["estado"] for m in mensajes(p, "cierre_control") + mensajes(p, "cierre_recepcion")] == ["enviado", "enviado"],
         "a la mañana siguiente los informes siguen como salieron: no se editan a «✓ resuelto»")
    sa = mensajes(p, "semana_admin")
    debe([m["clave"] for m in sa] == ["semana_admin:2026-W46"], "entre el miércoles y el jueves, la semana anterior (la 46) salió una sola vez")

print("\n-- 7. El motor: día no hábil, marcha blanca y apagado --")
with A.Prueba() as p:
    sembrar(p)
    sembrar_banderas(p)
    preparar_bot(p)
    n8 = N8nFalso()
    BA.correr(p.cur, a(dt.date(2026, 11, 21), 18, 10), n8, LISTA, dia=True)
    debe(not [m for m in mensajes(p) if m["tipo"] in BA.INFORMES], "un sábado no sale ningún informe, aunque sea la vuelta del cierre")
with A.Prueba() as p:
    sembrar(p)
    sembrar_banderas(p)
    preparar_bot(p, marcha_hasta="2026-11-30")
    n8 = N8nFalso()
    r = BA.correr(p.cur, CIERRE, n8, LISTA, dia=True)
    mr = mensajes(p, "cierre_recepcion")
    debe(r["marcha_blanca"] and [m["chat"] for m in mr] == ["5551"] and mr[0]["para_rol"] == "gerencial"
         and mr[0]["texto"].startswith("<i>(para Gerencia: Gerente)</i>\n<b>Cierre del día · recepción</b>") and [m["chat"] for m in mensajes(p, "cierre_control")] == ["5551"],
         "en marcha blanca los dos van al Admin, y el de recepción dice que era para Gerencia")
with A.Prueba() as p:
    sembrar(p)
    sembrar_banderas(p)
    preparar_bot(p)
    p.parametro("auditoria.bot_activo", "0")
    A.time.sleep(1.1)
    n8, pedidos = N8nFalso(), []
    r = BA.correr(p.cur, CIERRE, n8, LISTA, enlazar=lambda rec_id: pedidos.append(rec_id) or "http://x/" + rec_id, dia=True, ver=True)
    claves = [x[0] for x in r["informes"]]
    debe(r["en_seco"] and not n8.llamadas and not mensajes(p) and "cierre_control:2026-11-18" in claves and "cierre_recepcion:2026-11-18" in claves,
         "apagado: no manda ni escribe, y con --ver muestra el texto de los informes")
    debe(not pedidos and all("<a href" not in x[3] for x in r["informes"]), "en seco no le pide enlaces de un solo uso al servicio")
    r = BA.correr(p.cur, CIERRE, n8, LISTA, dia=True)
    debe(r["informes"] == [] and ("cierre_control:2026-11-18", "Raúl") in r["enviar"], "sin --ver no arma los textos: solo dice qué mandaría")
    r = BA.correr(p.cur, CIERRE, n8, {"personas": [], "fallas": [], "errores": ["no existe destinatarios.json"]}, dia=True, ver=True)
    debe({"cierre_control:2026-11-18", "cierre_recepcion:2026-11-18"} <= {x[0] for x in r["informes"]} and not r["enviar"],
         "y sin nadie en destinatarios.json, --ver los muestra igual")

print("\n-- 8. El motor: la semana y el mes --")
with A.Prueba() as p:
    sembrar(p)
    preparar_bot(p)
    n8 = N8nFalso()
    lunes = dt.date(2026, 11, 23)
    BA.correr(p.cur, a(lunes, 7, 30), n8, LISTA)
    debe(not [m for m in mensajes(p) if m["tipo"] in BA.INFORMES], "el lunes a las 07:30, antes de auditoria.recordar_hora, nada")
    BA.correr(p.cur, a(lunes, 8, 5), n8, LISTA)
    sa, sg = mensajes(p, "semana_admin"), mensajes(p, "semana_gerencial")
    debe([(m["clave"], m["chat"]) for m in sa] == [("semana_admin:2026-W47", "5551")] and [(m["clave"], m["chat"]) for m in sg] == [("semana_gerencial:2026-W47", "5552")]
         and "Cuadre a la primera: 80 %" in sa[0]["texto"] and "7 recepciones" in sg[0]["texto"] and not sa[0]["suena"] and not sg[0]["suena"],
         "el lunes a las 08:05: la semana 47 al Admin (control) y a gerencia (con tendencia), sin sonido")
    total = len(n8.de("enviar"))
    BA.correr(p.cur, a(lunes, 12), n8, LISTA)
    BA.correr(p.cur, a(dt.date(2026, 11, 24), 8, 5), n8, LISTA)
    debe(len([c for c in n8.de("enviar")[total:] if "Recepción · semana" in c[2]["texto"]]) == 0, "ni más tarde ni el martes se repite")
with A.Prueba() as p:
    sembrar(p)
    preparar_bot(p)
    n8 = N8nFalso()
    BA.correr(p.cur, a(dt.date(2026, 11, 25), 8, 5), n8, LISTA)
    debe([m["clave"] for m in mensajes(p, "semana_admin")] == ["semana_admin:2026-W47"], "si el lunes no hubo vuelta, sale el miércoles")
with A.Prueba() as p:
    sembrar(p)
    preparar_bot(p)
    p.parametro("auditoria.informe_semana_dias", "0")
    A.time.sleep(1.1)
    n8 = N8nFalso()
    BA.correr(p.cur, a(dt.date(2026, 11, 25), 8, 5), n8, LISTA)
    debe(not mensajes(p, "semana_admin"), "con auditoria.informe_semana_dias = 0 solo sale el lunes")
with A.Prueba() as p:
    sembrar(p)
    preparar_bot(p)
    n8 = N8nFalso()
    BA.correr(p.cur, a(dt.date(2026, 12, 1), 8, 5), n8, LISTA)
    mm = mensajes(p, "mes_gerencial")
    debe([(m["clave"], m["chat"]) for m in mm] == [("mes_gerencial:2026-11", "5552")] and mm[0]["texto"].startswith("<b>Recepción · noviembre de 2026</b>")
         and "vs. octubre" in mm[0]["texto"] and not mm[0]["suena"], "el 1 de diciembre a gerencia: noviembre contra octubre")
    EJEMPLOS["mes_gerencial"] = mm[0]["texto"] if mm else ""
    total = len(mensajes(p, "mes_gerencial"))
    BA.correr(p.cur, a(dt.date(2026, 12, 2), 8, 5), n8, LISTA)
    debe(len(mensajes(p, "mes_gerencial")) == total, "y el día 2 no se repite")
with A.Prueba() as p:
    sembrar(p)
    preparar_bot(p)
    n8 = N8nFalso()
    BA.correr(p.cur, a(dt.date(2026, 12, 9), 8, 5), n8, LISTA)
    debe(not mensajes(p, "mes_gerencial"), "pasado el día 7 (auditoria.informe_mes_dias), el del mes ya no sale")

print("\n-- 9. Los PDF de verdad, con la página (entrega.py --mostrar --con-recepcion: no manda nada) --")
if (AQUI / "logs" / "ciclo.lock").exists():
    print("  hay una vuelta corriendo (logs/ciclo.lock): los PDF de verdad se prueban entre vuelta y vuelta")
    debe(False, "no se pudo probar los PDF con la página: había una vuelta corriendo")
else:
    entorno = dict(os.environ, PYTHONIOENCODING="utf-8", N8N_CIERRE_WEBHOOK="http://banco-cierre-diario.invalid/no-existe", N8N_CIERRE_TOKEN="banco")
    r = subprocess.run([sys.executable, str(AQUI / "entrega.py"), "--mostrar", "--con-recepcion", "--direccion", "--mes"], cwd=str(AQUI), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=900, env=entorno)
    salida = (r.stdout or "") + (r.stderr or "")
    rutas = dict(re.findall(r"^(gerencial del día|gerencial de la semana|gerencial del mes)[^:\n]*: (.+\.pdf)\s*$", salida, flags=re.M))

    def hojas(nombre):
        ruta = rutas.get(nombre)
        return len(re.findall(rb"/Type\s*/Page[^s]", Path(ruta).read_bytes())) if ruta and Path(ruta).exists() else None

    debe(r.returncode == 0 and "no se pudo armar" not in salida, "entrega.py --mostrar --con-recepcion termina bien (código %d)%s"
         % (r.returncode, "" if r.returncode == 0 else ": " + salida[-300:]))
    debe(hojas("gerencial del día") == 2, "el gerencial del día: dos páginas, la suya y la de recepción (%s)" % hojas("gerencial del día"))
    debe(hojas("gerencial de la semana") == 3, "el gerencial de la semana: tres páginas (%s)" % hojas("gerencial de la semana"))
    debe(hojas("gerencial del mes") == 3, "el gerencial del mes: tres páginas (%s)" % hojas("gerencial del mes"))
    debe("enviado (" not in salida and "n8n no lo recibió" not in salida, "y no se mandó nada")

if "--ejemplos" in sys.argv:
    destino = AQUI.parent / "planificacion" / "etapa-06" / "cierre-diario-ejemplo.md"
    partes = ["# Etapa 6, F4 · El cierre diario, la semana y el mes: ejemplo", "",
              "Escrito por `cierre_semanal/banco_cierre_diario.py --ejemplos` con su día sintético (miércoles 18/11/2026, proveedores inventados). "
              "Es el texto tal como llega a Telegram (las etiquetas `<b>` son negrita). Ninguno suena ni lleva botones.", "",
              "La página «Recepción» de los PDF gerenciales con ese mismo día: [ejemplo-pagina-recepcion.png](ejemplo-pagina-recepcion.png).", ""]
    for titulo, clave in (("Cierre del día · control (Admin / auditor, 18:10)", "control"), ("Cierre del día · recepción (Gerencial, 18:10)", "recepcion"),
                          ("La semana (Admin / auditor, el lunes)", "semana_admin"), ("La semana (Gerencial, el lunes)", "semana_gerencial"),
                          ("El mes (Gerencial, el primer día hábil)", "mes_gerencial")):
        partes += ["## " + titulo, "", "```", EJEMPLOS.get(clave, "(no se armó)"), "```", ""]
    partes += ["En el cierre de control, cada bandera de una recepción lleva además el enlace «ver» a su expediente (de un solo uso, 24 horas); aquí va sin él.", ""]
    destino.write_text("\n".join(partes), encoding="utf-8")
    print("\nlos ejemplos: %s" % destino)

debe.fin("cierre diario y página de recepción")
