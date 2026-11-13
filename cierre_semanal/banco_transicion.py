# -*- coding: utf-8 -*-
"""
banco_transicion.py - F6: la transicion aviso por aviso (transicion.py; plan, seccion 7).

La regla: el relevo de un aviso «de auditoria» del servicio sale por el bot de auditoria SOLO cuando el servicio deja de
mandarlo. Para cada uno de los once avisos, sale exactamente un mensaje por exactamente un bot, o una linea en el cierre diario:
ninguno por los dos y ninguno se queda sin salir.

  1. La lista es una sola: la de turnos/parametros/avisos.json. Los once avisos del servicio tienen su relevo aqui.
  2. La regla es la misma de los dos lados: transicion.servicio_manda contra turnos/eventos.sale_por_el_servicio, con todas
     las listas posibles (2,048) y la transicion en true y en false.
  3. EL MISMO DIA SIMULADO, con el bot de verdad (bot_auditoria.correr) y un n8n de mentira, con la transicion en true, en
     false y a medias: para cada aviso se mira si lo manda el servicio (su regla) y si salio su relevo (lo que el bot mando).
  4. Lo retenido no se cierra; lo que no releva a nada sale siempre; si avisos.json no se puede leer, se retiene todo y se dice.

Todo en una transaccion que se deshace. El lado del servicio (los once avisos emitidos de verdad) es turnos/banco_transicion.py.

    python banco_transicion.py
"""
import datetime as dt
import importlib.util
import itertools
import json
import sys
import tempfile
from pathlib import Path

import apoyo_reglas_recepcion as A
import bot_auditoria as BA
import transicion as T

debe = A.Debe()
RAIZ = Path(__file__).resolve().parent.parent
TURNOS = RAIZ / "turnos"


def del_servicio():
    """turnos/eventos.py, tal cual (solo necesita identidad.py, tambien del servicio). El cierre no lo usa: es para comparar."""
    sys.path.append(str(TURNOS))            # al final: los modulos del cierre mandan
    try:
        espec = importlib.util.spec_from_file_location("eventos_del_servicio", str(TURNOS / "eventos.py"))
        mod = importlib.util.module_from_spec(espec)
        espec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(TURNOS))


E = del_servicio()
ARCHIVO = json.loads((TURNOS / "parametros" / "avisos.json").read_text(encoding="utf-8"))


def plazos(aviso):
    """Lo que avisos.json dice de un aviso, como Parametros.plazos_aviso: lo de por_omision y encima lo suyo."""
    d = dict(ARCHIVO.get("por_omision") or {})
    d.update(ARCHIVO["eventos"].get(aviso) or {})
    return d


def servicio(aviso, transicion, cubre):
    return E.sale_por_el_servicio(aviso, plazos(aviso), {"transicion_auditoria": transicion, "auditoria_cubre": list(cubre)})[0]


AVISOS = sorted(T.AVISOS)
real = T.leer()

# ── 1. Una sola lista ───────────────────────────────────────────────────────
print("-- 1. Una sola lista: la de avisos.json del servicio --")
debe(real["error"] is None and real["de_auditoria"] == AVISOS and len(AVISOS) == 11,
     "los once avisos de auditoría de avisos.json tienen su relevo en transicion.AVISOS, y no sobra ninguno")
debe(real["transicion"] is bool(ARCHIVO["transicion_auditoria"]) and real["cubre"] == frozenset(ARCHIVO["auditoria_cubre"]),
     "el cierre lee del archivo lo mismo que el servicio: transición %s, %d cubiertos" % (real["transicion"], len(real["cubre"])))
solo_linea = sorted(a for a, d in T.AVISOS.items() if "mensaje" not in d and all(r in ("R23", "R24", "R26") for r, _ in d["regla"]))
debe(sorted(real["cubre_con"]) == solo_linea == ["conduce.sin_firma", "diferencia.menor_acumulada", "llegada.confirmo_conto"]
     and set(real["cubre_con"].values()) == {"resumen.diario"},
     "los tres cuyo relevo es solo una línea del cierre diario (R23, R24, R26) son los que llevan cubre_con: resumen.diario")
debe(all(d.get("relevo") and (d.get("mensaje") or d.get("regla")) for d in T.AVISOS.values()), "cada aviso dice cuál es su relevo")
with tempfile.TemporaryDirectory() as tmp:
    sin = T.leer(tmp)
    debe(sin["error"] and sin["transicion"] is True and not sin["cubre"] and all(T.servicio_manda(a, sin) for a in AVISOS) and "AVISO" in T.resumen(sin)[0],
         "si avisos.json no se puede leer, el bot retiene todo lo que tiene relevo (no duplica) y lo dice")

# ── 2. La misma regla ───────────────────────────────────────────────────────
print("\n-- 2. La misma regla en los dos lados --")
distintos, n = [], 0
for k in range(len(AVISOS) + 1):
    for cubre in itertools.combinations(AVISOS, k):
        for tr in (True, False):
            cfg = T.config(tr, cubre, real["cubre_con"])
            for aviso in AVISOS:
                n += 1
                if T.servicio_manda(aviso, cfg) != servicio(aviso, tr, cubre):
                    distintos.append((aviso, tr, cubre))
debe(not distintos and n == 2048 * 2 * 11, "con las 2,048 listas posibles, en true y en false, los dos lados dicen lo mismo de cada aviso (%s comparaciones)" % format(n, ","))
debe(T.avisos_de("bandera", "R16", "FACTURA REPETIDA EN EL SERVICIO") == [] and T.avisos_de("cierre_recepcion") == [] and T.avisos_de("semana_admin") == []
     and T.avisos_de("bandera", "R04", "ENTRADA DISTINTA DE LO RECIBIDO") == [] and T.avisos_de("bandera", "R04", "ENTRADA PENDIENTE, VENCIDA") == ["entrada.pendiente"],
     "lo que no releva a ningún aviso del servicio (R16, R18, la entrada distinta, el cierre a gerencia, la semana) no se retiene nunca")

# ── 3. El mismo dia, con la transicion en true, en false y a medias ─────────
DIA = dt.date(2026, 11, 17)                         # martes
CIERRE = dt.datetime(2026, 11, 17, 18, 10)          # la vuelta del cierre
LISTA = {"personas": [{"nombre": "Raúl", "rol": "admin_auditor", "telegram": "5551", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Gerente", "rol": "gerencial", "telegram": "5552", "correo": "", "almacenes": None, "activo": True},
                      {"nombre": "Casandra", "rol": "compras", "telegram": "5553", "correo": "", "almacenes": {101, 202}, "activo": True}],
         "fallas": ["5551"], "errores": []}
MITAD = ["resumen.diario", "conduce.sin_firma", "diferencia.decidir", "ajuste.aprobar", "conteo.corregido"]
CONFIGS = [("transición en true, nada cubierto", True, []),
           ("a medias: cinco cubiertos", True, MITAD),
           ("a medias y en mal orden: líneas del cierre sin resumen.diario", True, ["llegada.confirmo_conto", "diferencia.menor_acumulada", "investigacion.vence", "entrada.pendiente"]),
           ("todos en la lista, todavía en true", True, AVISOS),
           ("transición en false", False, [])]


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


def hallazgo(p, regla, sev, tipo, rec, entidad):
    eid = A.R.abrir_ejecucion(p.cur, tipo="manual", modo="marcha_blanca")
    A.R.registrar(p.cur, eid, {"regla_id": regla, "severidad": sev, "tipo": tipo, "documento_erp": rec, "conteo_wms": entidad, "variante": entidad,
                               "almacen_id": 101, "empresa": "DPE", "tercero": "PROVEEDOR ROBLE", "detalle": "%s en %s" % (tipo, rec), "sla_horas": 24,
                               "semana_hecho": "2026-W47", "es_heredado": False, "modo_prueba": False, "estado_inicial": None})
    hid = p.cur.execute("SELECT MAX(hallazgo_id) FROM aud.hallazgo").fetchone()[0]
    p.cur.execute("UPDATE aud.hallazgo SET detectado_ts = ? WHERE hallazgo_id = ?", dt.datetime.combine(DIA, dt.time(12, 0)), hid)
    return hid


print("\n-- 3. El mismo día simulado, con cada configuración --")
with A.Prueba() as p:
    p.cur.execute("DELETE FROM aud.mensaje")
    p.cur.execute("DELETE FROM aud.revisado")
    p.parametro("auditoria.bot_activo", "1")
    p.cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'auditoria.marcha_blanca_hasta' AND vigente_hasta IS NULL")
    p.cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                     VALUES ('auditoria.marcha_blanca_hasta', DATEADD(second, 1, SYSDATETIME()), '2026-11-01', 'texto', 'banco')""")
    p.parametro("wms.url_diferencias", "0")
    p.parametro("auditoria.informe_semana_dias", "-1")      # el informe de la semana no es de este banco
    A.time.sleep(1.1)
    # Un hecho por cada aviso del servicio, y dos cosas que el servicio nunca avisó (la factura repetida y el cierre a gerencia).
    ayer = dt.datetime(2026, 11, 16, 9, 30)
    p.meter("mod.fct_rec_diferencia", [{"dif_id": d, "rec_id": "REC-T-6", "almacen": "101", "master_id": m, "cantidad": -5, "rd_impacto": -240,
                                       "estado": "Persistente", "creada_en": ayer, "proveedor_nombre": "GRUPO PPF"} for d, m in (("D-1", "T1652"), ("D-2", "T1248"))])
    p.meter("mod.fct_rec_investigacion", [{"inv_id": "INV-1", "dif_id": "D-1", "rec_id": "REC-T-6", "almacen": "101", "master_id": "T1652",
                                           "estado": "abierta", "abierta_en": ayer, "vence_en": dt.datetime(2026, 11, 18, 17, 0)}])
    p.meter("mod.fct_rec_ajuste", [{"ajuste_id": "AJ-1", "dif_id": "D-2", "rec_id": "REC-T-6", "almacen": "101", "master_id": "T1248", "cantidad": -12,
                                    "rd_monto": -12750, "requiere_gerencia": 1, "estado": "propuesto", "propuesto_por": "7", "propuesto_en": ayer}])
    p.cur.execute("DELETE FROM mod.der_rec_entrada")
    p.cur.execute("""INSERT INTO mod.der_rec_entrada (rec_id, almacen, proveedor_nombre, recibida_en, situacion, entrada, lectura, horas_habiles, ejecucion_id, calculado_ts)
                     VALUES ('REC-T-7', '202', 'INDUSTRIAS NIGUA', ?, 'ENTRADA PENDIENTE', NULL, ?, 50, 0, SYSDATETIME())""", dt.datetime(2026, 11, 12, 10, 0), CIERRE)
    H = {"R16": hallazgo(p, "R16", "B", "FACTURA REPETIDA EN EL SERVICIO", "REC-T-1", "T-1"),
         "R17": hallazgo(p, "R17", "B", "CONTEO CORREGIDO", "REC-T-2", "C-2"),
         "R19": hallazgo(p, "R19", "B", "INVESTIGACIÓN VENCIDA", "REC-T-3", "INV-0"),
         "R20": hallazgo(p, "R20", "B", "AJUSTE SIN REFERENCIA", "REC-T-4", "AJ-0"),
         "R04": hallazgo(p, "R04", "B", "ENTRADA PENDIENTE, VENCIDA", "REC-T-7", "REC-T-7"),
         "R23": hallazgo(p, "R23", "A", "CONFIRMÓ QUIEN CONTÓ", "REC-T-8", "LL-8"),
         "R24": hallazgo(p, "R24", "A", "CONDUCE SIN FIRMA", "REC-T-9", "DEV-9"),
         "R26": hallazgo(p, "R26", "A", "DIFERENCIAS MENORES ACUMULADAS", "REC-T-10", "T1652")}

    def un_dia(transicion, cubre):
        """Corre la vuelta del cierre con esa configuracion y dice que salio por el bot de auditoria."""
        p.cur.execute("DELETE FROM aud.mensaje")
        n8 = N8nFalso()
        r = BA.correr(p.cur, CIERRE, n8, LISTA, dia=True, transicion=T.config(transicion, cubre, real["cubre_con"]))
        claves = {c for c, _ in r["enviar"]}
        control = [m["texto"] for _, _, m in [c for c in n8.llamadas if c[0] == "enviar"] if m["texto"].startswith("<b>Cierre del día · control</b>")]
        lista = control[0].split("Fuera de esta lista")[0] if control else ""
        pie = control[0].split("Fuera de esta lista")[1] if control and "Fuera de esta lista" in control[0] else ""
        en_control = lambda regla: ("· %s" % regla) in lista      # noqa: E731
        bandera = lambda regla: ("hallazgo:%d" % H[regla]) in claves      # noqa: E731
        partes = {
            "diferencia.decidir": [("difs:REC-T-6") in claves],
            "ajuste.aprobar": ["ajuste:AJ-1" in claves, "ajuste_recuerda:AJ-1" in claves],
            "ajuste.referencia": [bandera("R20")],
            "investigacion.asignada": ["inv:INV-1" in claves],
            "investigacion.vence": ["inv_vence:INV-1" in claves, bandera("R19")],
            "diferencia.menor_acumulada": [en_control("R26")],
            "entrada.pendiente": ["entrada:REC-T-7" in claves, bandera("R04")],
            "resumen.diario": [bool(control)],
            "conteo.corregido": [bandera("R17")],
            "conduce.sin_firma": [en_control("R24")],
            "llegada.confirmo_conto": [en_control("R23")],
        }
        # El relevo de un aviso es su mensaje (o, en los tres de solo linea, su linea). Aparte, el cierre de control lista las
        # banderas del dia: la de una regla va ahi solo si el cierre de control salio y el servicio ya no manda su aviso.
        lineas = {regla: en_control(regla) for regla in ("R04", "R17", "R19", "R20", "R23", "R24", "R26")}
        return {"r": r, "n8": n8, "claves": claves, "partes": partes, "lineas": lineas, "control": control[0] if control else "", "pie": pie,
                "siempre": bandera("R16") and ("cierre_recepcion:%s" % DIA.isoformat()) in claves}

    DE_REGLA = {"R04": "entrada.pendiente", "R17": "conteo.corregido", "R19": "investigacion.vence", "R20": "ajuste.referencia",
                "R23": "llegada.confirmo_conto", "R24": "conduce.sin_firma", "R26": "diferencia.menor_acumulada"}
    resultados = {}
    for nombre, transicion, cubre in CONFIGS:
        d = un_dia(transicion, cubre)
        resultados[nombre] = d
        por_servicio = [a for a in AVISOS if servicio(a, transicion, cubre)]
        por_bot = [a for a in AVISOS if all(d["partes"][a])]
        a_medias = [a for a in AVISOS if any(d["partes"][a]) and not all(d["partes"][a])]
        dos = sorted(set(por_servicio) & (set(por_bot) | set(a_medias)))
        ninguno = sorted(set(AVISOS) - set(por_servicio) - set(por_bot))
        debe(not dos and not ninguno and not a_medias and len(por_servicio) + len(por_bot) == 11,
             "%s: %d por el bot de recepción y %d por el de auditoría; por los dos, %d; sin salir, %d%s"
             % (nombre, len(por_servicio), len(por_bot), len(dos), len(ninguno),
                (" (%s)" % ", ".join(dos + ninguno + a_medias)) if dos or ninguno or a_medias else ""))
        debe(d["siempre"], "  la factura repetida (R16) y el cierre a gerencia salen igual: el servicio nunca los avisó")
        mal_linea = [regla for regla, aviso in DE_REGLA.items() if d["lineas"][regla] != (bool(d["control"]) and aviso not in por_servicio)]
        debe(not mal_linea, "  en el cierre de control va la línea de una regla solo si su aviso ya no lo manda el servicio%s"
             % (" (sin cierre de control: no hay lista)" if not d["control"] else (": %s" % ", ".join(r for r, v in sorted(d["lineas"].items()) if v))))
        debe(sorted({a for _, a in d["r"]["retenidos"]}) == sorted(a for a in por_servicio if a != "diferencia.menor_acumulada" and a != "conduce.sin_firma" and a != "llegada.confirmo_conto"),
             "  el bot dice qué retuvo y por cuál aviso (%d mensajes retenidos)" % len(d["r"]["retenidos"]))

    todo, nada, medias, mal_orden = (resultados[CONFIGS[i][0]] for i in (4, 0, 1, 2))
    debe(nada["claves"] == {"hallazgo:%d" % H["R16"], "cierre_recepcion:%s" % DIA.isoformat()} and not nada["control"],
         "con la transición en true y nada cubierto, del bot de auditoría solo sale lo que el servicio nunca avisó (2 mensajes) y no hay cierre de control")
    debe("Fuera de esta lista" not in todo["control"] and all(("· %s" % r) in todo["control"] for r in ("R04", "R17", "R19", "R20", "R23", "R24", "R26")),
         "con la transición en false, el cierre de control trae las siete reglas y ningún pie de «fuera de esta lista»")
    debe(medias["control"] and "· R24" in medias["control"].split("Fuera de esta lista")[0] and "· R17" in medias["control"].split("Fuera de esta lista")[0]
         and all(("%s (1)" % r) in medias["pie"] for r in ("R04", "R19", "R20", "R23", "R26")),
         "a medias: el cierre de control trae R17 y R24 (cubiertas) y dice al pie cuáles quedaron fuera: " + medias["pie"].strip(" ,.:")[:90])
    debe(not mal_orden["control"] and not any("R23" in c or "R26" in c for c in mal_orden["claves"]) and "inv_vence:INV-1" in mal_orden["claves"]
         and ("hallazgo:%d" % H["R19"]) in mal_orden["claves"] and "entrada:REC-T-7" in mal_orden["claves"],
         "en mal orden (R23 y R26 en la lista sin resumen.diario): no hay cierre de control y el servicio las sigue mandando; lo demás de la lista sí cambia de bot")
    aviso_orden = T.resumen(T.config(True, ["llegada.confirmo_conto"], real["cubre_con"]))
    debe(len(aviso_orden) == 2 and "llegada.confirmo_conto" in aviso_orden[1] and "falta resumen.diario" in aviso_orden[1], "y el registro de la vuelta lo dice: " + aviso_orden[1][:80])

    # ── 4. Lo retenido no se cierra ─────────────────────────────────────────
    print("\n-- 4. Lo retenido ni sale ni se cierra --")
    p.cur.execute("DELETE FROM aud.mensaje")
    n8 = N8nFalso()
    cfg_todo, cfg_nada = T.config(False, [], real["cubre_con"]), T.config(True, [], real["cubre_con"])
    r1 = BA.correr(p.cur, CIERRE, n8, LISTA, dia=True, transicion=cfg_todo)
    enviados = len([c for c in n8.llamadas if c[0] == "enviar"])
    r2 = BA.correr(p.cur, CIERRE + dt.timedelta(minutes=10), n8, LISTA, dia=True, transicion=cfg_nada)
    debe(enviados >= 12 and not r2["enviar"] and not r2["editar"] and not r2["borrar"] and len([c for c in n8.llamadas if c[0] != "enviar"]) == 0,
         "si la lista se devuelve (un aviso vuelve al servicio), sus mensajes ya mandados (%d) no se editan a «resuelto» ni se repiten" % enviados)
    debe(len(r2["retenidos"]) >= 8, "quedan retenidos (%d), con el aviso de cada uno" % len(r2["retenidos"]))
    r3 = BA.correr(p.cur, CIERRE + dt.timedelta(minutes=20), n8, LISTA, dia=True, transicion=cfg_todo)
    debe(not r3["enviar"] and not r3["editar"], "y al volver a cubrirlos no salen otra vez: ya habían salido")
    p.cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE hallazgo_id = ?", H["R17"])
    r4 = BA.correr(p.cur, CIERRE + dt.timedelta(minutes=30), n8, LISTA, dia=True, transicion=cfg_todo)
    debe([c for c, _, _ in r4["editar"]] == ["hallazgo:%d" % H["R17"]], "lo que de verdad se cierra sí se edita a «✓ resuelto»")

debe.fin("LA TRANSICIÓN (cierre)")
