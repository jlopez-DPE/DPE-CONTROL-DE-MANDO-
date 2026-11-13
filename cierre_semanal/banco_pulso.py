# -*- coding: utf-8 -*-
"""
banco_pulso.py - Pruebas del pulso, del reporte del dia y de las secciones del menu.

  1. El pulso: corto, un dato por renglon, sin detalle.
  2. Las tarjetas: renglones del mismo documento juntos, datos escapados.
  3. El paquete: una seccion por boton, cada regla en un solo boton, todo
     dentro del limite de Telegram y con las etiquetas cerradas.
  4. El renglon «OJO» cuando la carga o las reglas fallan.
  5. Contra la base real: lo que cuentan las secciones es lo del encabezado.

No manda nada y no escribe en la base.

    python banco_pulso.py
"""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import ciclo as C         # noqa: E402
import dinero as D        # noqa: E402
import pulso as P         # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


AHORA = dt.datetime(2026, 10, 2, 14, 30)
SEM = {"id": "2026-W40", "inicio": "28/09", "fin": "02/10", "estado": "No cerrada", "bloqueantes": 12, "advertencias": 4,
       "heredados_b": 1760, "heredados_a": 549}
OPS = {"conteos_abiertos_desde": dt.date(2026, 9, 30), "recep_wms": 3, "recep_sin_confirmar": 1, "recep_sin_entrada": 2, "compras_erp": 1, "conteos_cerrados": 4, "conteos_con_dif": 1,
       "conteos_abiertos": 2, "envios": 9, "envios_abiertos": 3, "envios_docs": 40, "packing_lineas": 120, "packing_sin_factura": 5,
       "packing_de_mas": 1, "ajustes_docs": 1, "ajustes_rd": 3801.4, "traslados": 5, "facturas": 116, "devoluciones": 2, "devoluciones_rd": 950.0}
DET = {"entradas_erp": [{"doc": "10104818", "factura": "90540679", "proveedor": "PLASTIFAR <SA>", "renglones": 4, "cantidad": 104.0}],
       "recepciones_wms": [{"id": "REC-1", "proveedor": "PLASTIFAR SA", "estado": "Cerrado", "lineas": 6, "confirmada": True, "entrada": False}],
       "ajustes": [{"doc": "10102976", "almacen": 101, "clase": "AJUSTES INVENTARIO NEGATIVO", "renglones": 1, "rd": 3801.4, "observacion": ""}],
       "conteos": [{"id": "CIC-1", "almacen": 101, "estado": "Conteo Iniciado", "en_curso": True, "lineas": 7, "con_dif": 0}],
       "traslados": [{"clase": "TRASLANDO DE ALMACEN SALIENTE", "docs": 5}]}
REGLAS = {"R%02d" % i: "Regla %d" % i for i in range(16)}


def h(codigo, regla, sev="B", doc="", producto="", detalle="Algo pasa con esto. Y algo más.", alm=101, rd=None, detectado=None, conteo=""):
    return {"hallazgo_id": 1, "codigo": codigo, "regla": regla, "severidad": sev, "almacen": alm, "articulo": "A1" if producto else "",
            "producto": producto, "documento": doc, "conteo": conteo, "rd": rd, "detectado": detectado or dt.datetime(2026, 10, 1, 9, 0),
            "detalle": detalle}


def ctx(abiertos=(), nuevos=(), anterior=None, aviso=None, ops=OPS, semana=SEM, erp=AHORA, wms=dt.datetime(2026, 10, 1, 19, 40), ahora=AHORA,
        dia_op=None):
    return {"ahora": ahora, "dia_op": dia_op or ahora.date(), "semana": semana, "anterior": anterior, "ops": ops, "det": DET, "abiertos": list(abiertos), "nuevos": list(nuevos),
            "resueltos": 3, "reglas": REGLAS, "erp_ts": erp, "wms_ts": wms, "aviso": aviso}


print("\n-- El pulso --")
t = "\n".join(P.armar_pulso(ctx()))
debe(t.startswith("🕒 <b>PULSO 14:30</b> · vie 02/10\n"), "el encabezado dice la hora y el dia")
debe("Semana W40 — 🔴 NO CIERRA" in t and "🔴 0 críticos · 🟡 0 observaciones" in t, "el estado de la semana, con su color; sin hallazgos, cero casos")
envio = [h("H40-%04d" % i, "R05", doc="10102527", producto="P%d" % i) for i in range(18)]
otros = [h("H40-0101", "R12", producto="FUNDAS", conteo="RCT-1"), h("H40-0102", "R12", producto="BANDEJAS", conteo="RCT-1"),
         h("H40-0103", "R04", sev="A", conteo="REC-9"), h("H40-0104", "R04", sev="A", conteo="REC-9"), h("H40-0105", "R04", doc="10104818")]
tc = "\n".join(P.armar_pulso(ctx(envio + otros)))
debe("🔴 4 críticos · 🟡 1 observación" in tc, "se cuentan casos: un envio con 18 articulos es uno; cada producto de un conteo, uno; una recepcion, una")
debe(P.casos(envio + [h("H40-0201", "R05", sev="A", doc="10102527")]) == (1, 0), "un caso es critico si alguno de sus renglones lo es")
debe("Desde que empezó el día: 🆕 0 nuevos · ✅ 3 resueltos" in t and "había" not in t, "el primero del dia cuenta desde que empezo y no compara")
tf = "\n".join(P.armar_pulso(ctx(wms=dt.datetime(2026, 10, 2, 14, 10))))      # con el WMS de hoy
debe("📦 Compras: <b>1</b> en el ERP · 3 en el WMS" in tf and "🧾 Facturas: <b>116</b>" in tf and "🚚 Envíos de ruta: <b>9 (3 abiertos)</b>" in tf,
     "la operacion, un dato por renglon")
debe("⚖️ Ajustes manuales: <b>1 · RD$ 3,801</b>" in tf and "🔢 Conteos: <b>4 cerrados · 2 abiertos, desde el 30/09</b>" in tf,
     "ajustes con su dinero; conteos cerrados hoy y TODOS los abiertos, con el mas viejo")
debe("⏳" not in tf, "con el WMS de hoy no hay reloj de arena")
debe("<i>⏳ El WMS llega hasta el 01/10 19:40: lo que se hizo hoy en el WMS todavía no aparece.</i>" in t, "con el WMS de anoche, el pulso lo dice")
debe("📦 Compras: <b>1</b> en el ERP · WMS ⏳" in t and "🔢 Conteos ⏳: <b>2 abiertos, desde el 30/09</b>" in t and "cerrados" not in t,
     "y no da ceros por lo de hoy: los cerrados de hoy no se saben, los abiertos son los de anoche")
debe("Datos: ERP 14:30 · WMS 01/10 19:40" in t, "dice de que hora es cada fuente; la de ayer, con su fecha")
debe("📊 <b>Hoy</b> · de 00:00 a 14:30" in t, "y que horas cuenta de hoy: de la medianoche a la lectura del ERP")
debe("H40-" not in t and len(t) < 700, "el pulso no trae detalle: es corto (%d caracteres)" % len(t))
nuevos = [h("H40-%04d" % i, "R04") for i in range(8)]
t = "\n".join(P.armar_pulso(ctx(nuevos, nuevos, {"ts": dt.datetime(2026, 10, 2, 14, 0), "b": 10, "a": 5}, "la carga falló en: <kardex>")))
debe("Desde las 14:00: 🆕 8 nuevos · ✅ 3 resueltos" in t and "A las 14:00 había 🔴 10 · 🟡 5" in t, "con pulso anterior, cuenta desde su hora y lo pone al lado")
debe("⚠️ <b>OJO:</b> la carga falló en: &lt;kardex&gt;" in t, "el aviso de la vuelta va arriba, escapado")
vacio = dict.fromkeys(OPS, 0)
t = "\n".join(P.armar_pulso(ctx(ops=vacio, erp=None, wms=None)))
debe("ERP sin dato · WMS sin dato" in t and "⚖️ Ajustes manuales: <b>0</b>" in t, "un dia sin movimiento y sin fuentes no se cae: lo dice")

print("\n-- Las tarjetas --")
mismos = [h("H40-01%02d" % i, "R05", doc="10102534", producto="P%d" % i, detalle="Envío abierto (envío 10102534 del 2026-10-02, Abierto). El tránsito descontó %d.0." % i)
          for i in range(34)]
dos = [h("H40-0201", "R02", doc="20200134", producto="CLORO 1GL"), h("H40-0202", "R02", doc="20200134", producto="CLORO 64onz")]
aviso = [h("H40-0301", "R05", sev="A", doc="10102526", producto="BANDEJAS")]
tar = P.agrupar(mismos + dos + aviso)
debe(len(tar) == 4 and tar[0]["grupo"] and len(tar[0]["hs"]) == 34, "34 renglones del mismo envio son UNA tarjeta; dos renglones no se juntan")
debe(tar[-1]["sev"] == "A", "los bloqueantes van primero")
g = P._tarjeta(tar[0])
debe(g[0] == "🔴 <b>Envío 10102534</b> — 34 renglones" and g[1].startswith("Ej.: Envío abierto (envío 10102534 del 02/10, Abierto)."),
     "la tarjeta del grupo: el documento, cuantos renglones y un renglon de ejemplo, con la fecha en dd/mm")
u = P._tarjeta({"grupo": False, "sev": "B", "hs": [h("H40-0222", "R12", producto="FUNDAS #72 <BLANCA>", conteo="RCT-20260929-1242-973",
                                                    detalle="El conteo cerro con ajuste el 2026-09-29 con 5.0 de diferencia.")]})
debe(u[0] == "🔴 <b>FUNDAS #72 &lt;BLANCA&gt;</b>" and "el 29/09 con 5.0" in u[1], "la tarjeta de un producto: su nombre en negrita, escapado")
debe(u[2] == "<i>alm 101 · A1 · Conteo RCT-20260929-1242-973 · H40-0222</i>", "y al pie el almacen, el codigo, el documento y el codigo citable")
u = P._tarjeta({"grupo": False, "sev": "B", "hs": [h("H40-0322", "R10", doc="10102976",
                                                    detalle="Ajuste 10102976 del 2026-10-02 (1 renglones). Mueve RD$ 3,801 y no tiene aprobación registrada.")]})
debe(u[0] == "🔴 <b>Ajuste 10102976</b>" and u[1] == "Mueve RD$ 3,801 y no tiene aprobación registrada.", "si el titulo ya dice el documento, la frase que lo repite se quita")
debe(P._corto("x" * 50 + " " + "y" * 200, 60).endswith("…") and len(P._corto("palabra " * 60, 100)) <= 101, "el detalle largo se corta en una palabra")
debe(P._doc(h("X", "R04", doc="PAR-20260925-SERV")) == "PAR-20260925-SERV" and P._doc(h("X", "R04", conteo="REC-1")) == "Recepción REC-1",
     "el documento se nombra por lo que es")

print("\n-- El paquete --")
todas = sorted(r for rs in P.REGLAS_DE.values() for r in rs)
debe(todas == ["R%02d" % i for i in range(1, 16)], "cada regla, de la R01 a la R15, esta en un boton y solo en uno")
debe(set(k for k, _ in P.MENU) == set(P.CABEZAS) | {"resumen", "semana", "mas", "top", "almacenes", "tipos"}, "cada boton del menu tiene su seccion")
abiertos = mismos + dos + aviso + [h("H40-04%02d" % i, "R%02d" % (1 + i % 15), producto="PRODUCTO %d" % i, detalle="detalle largo " * 40, doc=str(900 + i))
                                    for i in range(300)]
pkg = P.secciones(ctx(abiertos, abiertos))
debe(set(k.split("#")[0] for k in pkg) == set(k for k, _ in P.MENU) - {"mas"}, "el paquete trae cada boton, con sus paginas")
debe(all(len(v) <= P.LIMITE for v in pkg.values()), "con 337 hallazgos largos ninguna seccion pasa de %d caracteres (la mayor, %d)" % (P.LIMITE, max(len(v) for v in pkg.values())))
debe(all(v.count("<b>") == v.count("</b>") and v.count("<i>") == v.count("</i>") for v in pkg.values()), "y ninguna deja una etiqueta abierta")
debe("PLASTIFAR &lt;SA&gt;" in pkg["compras"] and "✅ confirmada por Logística · ⏳ sin entrada del ERP" in pkg["compras"],
     "Compras: las entradas del ERP y las recepciones del WMS, con lo que les falta")
ventas = P.secciones(ctx(mismos + dos + aviso))["ventas"]
debe("🔴 5 sin factura" in ventas and "<i>2 casos en 35 renglones</i>" in ventas, "Ventas: el despacho del dia y lo pendiente, contado en casos")
sin_casos = "\n".join(P.armar_pulso(ctx(anterior={"ts": dt.datetime(2026, 10, 2, 14, 0), "b": None, "a": None})))
debe("Desde las 14:00" in sin_casos and "había" not in sin_casos, "un pulso anterior que contaba renglones no se compara con casos")
debe("⚠️ sin observación" in pkg["ajustes"] and "Ajustes inventario negativo" in pkg["ajustes"], "Ajustes: cada documento, y si no trae observacion lo dice")
debe("⏳ Conteo Iniciado" in pkg["conteos"] and "sin diferencias" in pkg["conteos"], "Conteos: el que sigue abierto se marca")
debe("Traslando de almacen saliente: <b>5</b>" in pkg["traslados"], "Traslados: por clase")
unos = [h("H40-07%02d" % i, "R04", producto="PRODUCTO %d" % i, doc=str(700 + i)) for i in range(18)]
pg = P.secciones(ctx(unos))
debe("compras#4" in pg and "compras#5" not in pg, "18 casos son 4 paginas de 5")
debe("toca ➕ Más para seguir" in pg["compras"] and pg["compras#2"].startswith("📦 <b>ENTRADAS POR COMPRAS</b> · vie 02/10 — página 2 de 4")
     and "fin de la lista" in pg["compras#4"], "cada pagina dice cual es, y la ultima que no hay mas")
juntas = "".join(v for k, v in pg.items() if k.split("#")[0] == "compras")
debe(all(juntas.count(x["codigo"]) == 1 for x in unos), "entre todas las paginas esta cada hallazgo, una sola vez: nada queda en «y 13 mas»")
muchos = [h("H40-%04d" % (1000 + i), "R04", producto="P %d" % i, doc=str(5000 + i)) for i in range(100)]
pg = P.secciones(ctx(muchos))
debe("compras#%d" % P.MAX_PAGINAS in pg and "compras#%d" % (P.MAX_PAGINAS + 1) not in pg and "… y 40 casos más que no caben aquí." in pg["compras#%d" % P.MAX_PAGINAS],
     "con 100 casos se llega a %d paginas y la ultima dice cuantos quedan fuera" % P.MAX_PAGINAS)
debe(pkg["semana"].startswith("🚦 <b>SEMANA 2026-W40</b> (28/09 al 02/10)") and "heredados del día uno (renglones): 🔴 1,760 · 🟡 549" in pkg["semana"],
     "Semana: el cierre semanal, y lo heredado aparte")
sin = P.secciones(ctx())
debe("✅ Nada pendiente en la semana." in sin["compras"] and "✅ No ha nacido ningún hallazgo." in sin["nuevos"], "sin hallazgos, las secciones lo dicen")
dia = "\n".join(P.armar_ejecutivo(ctx(abiertos, abiertos), mensaje=True))
debe(dia.startswith("📊 <b>CIERRE SEMANAL</b> · semana W40\n<i>Corte de las 14:30 · vie 02/10</i>") and "🚦 Estado: <b>🔴 NO CIERRA</b>" in dia
     and "📦 Compras" not in dia and "Facturas" not in dia, "el cierre semanal: estado y casos, sin el volumen del dia")
debe(P.plano("🔴 <b>A &lt;b&gt;</b> <i>x</i>") == "🔴 A <b> x", "el texto plano quita las etiquetas y deja los datos")

print("\n-- La perdida, lo que hay que vigilar, la edad y lo que espera politica --")
P.UMBRALES[:] = [24, 48, 72]
P.PESOS.update(abc={"A": 1.5, "B": 1.2, "C": 1.0}, nivel=0.25)


def hd(codigo, regla, rd, sev="B", doc="", nivel=0, abc="", aislado=None, alm=101, producto="P", **k):
    x = dict(h(codigo, regla, sev=sev, doc=doc, producto=producto, alm=alm, rd=rd, **k), nivel=nivel, horas=nivel * 24.0 + 1, abc=abc,
             aislado=aislado, aislado_nombre="Compras del 202 sin recepción en el WMS" if aislado else "", tercero="",
             tipo="SIN REGISTRO WMS" if regla == "R04" else "CONTEO SIN REFLEJO EN ERP" if regla == "R12" else "ENVÍO ABIERTO",
             diferencia=-1.0)
    return dict(x, naturaleza=D.naturaleza(x))


grande = [hd("H40-1001", "R04", 900000.0, doc="7001", abc="C"), hd("H40-1002", "R04", 100000.0, doc="7001", abc="C")]       # un caso de RD$ 1,000,000
chicos = [hd("H40-11%02d" % i, "R12", 100.0, producto="CHICO %d" % i) for i in range(10)]                                # diez casos de RD$ 100
obs = [hd("H40-1201", "R05", 5000.0, sev="A", doc="7201")]
espera = [hd("H40-1301", "R04", 300000.0, doc="7009", aislado=7, alm=202), hd("H40-1302", "R04", 200000.0, doc="7009", aislado=7, alm=202)]
todo = grande + chicos + obs + espera
debe(P.casos(todo) == (11, 1) and P.perdida(todo) == 1000.0 and P.a_vigilar(todo) == 1005000.0,
     "once criticos: una compra sin registrar de RD$ 1,000,000 (a vigilar) y diez faltantes de conteo de RD$ 100 (perdida, RD$ 1,000)")
debe(P.en_espera(todo) == (1, 500000.0) and P.casos_en_espera(todo) == 1, "lo que espera politica no cuenta como critico ni entra en la perdida: va aparte")
debe(P.a_vigilar(obs) == 5000.0 and P.perdida(obs) == 0, "un envio abierto, aunque sea observacion, se vigila; no es perdida")
mixto = [hd("H40-1401", "R04", 10.0, doc="7005"), hd("H40-1402", "R04", 20.0, doc="7005", aislado=7)]
debe(P.casos(mixto) == (1, 0) and P.en_espera(mixto) == (1, 20.0), "si de un documento un renglon espera politica y otro no, son dos casos: lo que cuenta sigue contando")
tar = P.agrupar(todo)
debe(tar[0]["hs"][0]["codigo"] == "H40-1001" and tar[-1]["espera"], "el orden es por dinero: primero el de RD$ 900,000; lo que espera politica, al final")
viejo_a = hd("H40-1501", "R04", 100000.0, doc="7101", abc="A", nivel=3)
nuevo_c = hd("H40-1502", "R04", 200000.0, doc="7102", abc="C", nivel=0)
debe(P.prioridad(P._junta([viejo_a], False)) == 100000.0 * 1.5 * 1.75 and P.agrupar([nuevo_c, viejo_a])[0]["hs"][0]["codigo"] == "H40-1501",
     "la prioridad pesa el ABC y la edad: RD$ 100,000 de clase A con 72 h va antes que RD$ 200,000 de clase C recien nacido")
t = P._tarjeta(P._junta([viejo_a], False))
debe(t[-1] == "👁 RD$ 100,000 · clase A · ⏰ +72 h", "la tarjeta dice su dinero (👁 a vigilar), su clase y su edad: " + t[-1])
t = P._tarjeta(P._junta(espera, True))
debe(t[0].startswith("🧱 <b>Entrada 7009</b>") and t[-1] == "<i>En espera de política: Compras del 202 sin recepción en el WMS</i>" and "⏰" not in "".join(t),
     "lo que espera politica se marca 🧱, dice que excepcion lo tiene y no muestra edad")
debe(P._tarjeta(P._junta([hd("H40-1601", "R12", None, producto="SIN MONTO", abc="C")], False))[-1].startswith("<i>"),
     "sin dinero, sin clase que pese y sin edad, la tarjeta no agrega renglon")
debe(P.vencidos([viejo_a, nuevo_c, hd("H40-1503", "R04", 1.0, doc="7301", nivel=1), hd("H40-1504", "R04", 1.0, doc="7302", nivel=2, aislado=7)]) == [2, 1, 1],
     "vencidos: los criticos que cuentan con mas de 24, 48 y 72 h (lo aislado no escala)")
debe(P._vencidos_texto([12, 3, 0]) == "12 llevan más de 24 h · 3 más de 48 h" and P._vencidos_texto([1, 0, 0]) == "1 lleva más de 24 h"
     and P._vencidos_texto([0, 0, 0]) == "", "y se dicen en una linea, con su singular")

c = ctx(todo, anterior={"ts": dt.datetime(2026, 10, 2, 14, 0), "b": 12, "a": 1, "rd": 8000.0})
t = "\n".join(P.armar_pulso(c))
debe("🔴 11 críticos · 🟡 1 observación" in t and "💸 Pérdida: <b>RD$ 1,000</b> (▼ RD$ 7,000 desde las 14:00)" in t and "👁 A vigilar: RD$ 1,005,000" in t,
     "el pulso lleva la perdida, cuanto cambio desde el pulso anterior y lo que hay que vigilar")
debe("🧱 En espera de política: 1 caso · RD$ 500,000" in t, "y lo que espera politica, en su renglon")
sec = P.secciones(c)
debe("<b>Pendiente en la semana</b>: 🔴 1 · 🟡 0\n👁 RD$ 1,000,000 a vigilar" in sec["compras"] and "🧱 En espera de política: 1 caso · RD$ 500,000" in sec["compras"]
     and sec["compras"].index("Entrada 7001") < sec["compras"].index("Entrada 7009"), "Compras: lo que cuenta con su dinero, y lo que espera politica al final")
debe(sec["top"].index("Entrada 7001") < sec["top"].index("CHICO") and "Entrada 7009" not in sec["top"] and "💸 RD$ 1,000 de pérdida · 👁 RD$ 1,000,000 a vigilar" in sec["top"],
     "Lo que mas pesa: la perdida y lo critico que hay que vigilar, de mayor a menor monto")
debe("top#3" in sec and "top#4" not in sec, "y se recorre con Más: 11 casos, 3 paginas")
debe("🔴 <b>Sin registro WMS</b> · Compras\n   1 caso · RD$ 1,000,000 · 2 renglones" in sec["tipos"] and "🧱 <b>Sin registro WMS</b> · Compras" in sec["tipos"],
     "Por tipo: lo que el sistema detecto, con su dinero; lo que espera, aparte")
FS = [P.TODOS, {"clave": "sede", "corto": "101+102", "nombre": "101+102 Sede", "alms": (101, 102)}, {"clave": "a202", "corto": "202", "nombre": "202 San Cristobal", "alms": (202,)},
      {"clave": "a203", "corto": "203", "nombre": "203 Detalle", "alms": (203,)}]
c = dict(c, filtros=FS, abiertos_todos=todo)
ej = "\n".join(P.armar_ejecutivo(c, mensaje=True))
debe("💸 Pérdida abierta: <b>RD$ 1,000</b>" in ej and "👁 A vigilar: RD$ 1,005,000" in ej and "🔴 Casos críticos: <b>11</b>" in ej and "🟡 Observaciones: <b>1</b>" in ej,
     "el cierre semanal: perdida, lo que hay que vigilar, criticos y observaciones")
debe("• 100% de la pérdida está en Conteos (10 casos)" in ej and "• El caso mayor: CHICO" in ej, "de donde sale la perdida: el tema y el caso mayor")
debe(P._nombre_caso(P._junta([h("H40-0362", "R12", producto="VASOS #10", conteo="RCT-20261002-1146-779", rd=278073.0)], False)) == "VASOS #10 · Conteo RCT-20261002-1146-779"
     and P._nombre_caso(P._junta([h("H1", "R08", producto="FUNDAS")], False)) == "FUNDAS" and P._nombre_caso(P._junta([h("H2", "R01", doc="555")], False)) == "Transacción 555",
     "un caso de un solo producto se nombra por el producto y su conteo: «Conteo RCT-…» solo se leia como el conteo entero")
debe("🔴 <b>101+102</b> · 11 críticos · 💸 RD$ 1,000" in ej and "🟡 <b>202</b> · sin críticos · 🧱 1 en espera" in ej and "🟢 <b>203</b> · sin críticos" in ej,
     "por almacen, con su color: rojo si tiene criticos, amarillo si solo espera politica u observaciones, verde si nada")
debe("🧱 <b>En espera de política</b> (no cuentan para el semáforo)\n1 caso · RD$ 500,000\n• Compras del 202 sin recepción en el WMS: 1 caso · RD$ 500,000" in ej,
     "y lo que espera politica, excepcion por excepcion")
alm = "\n".join(P.sec_almacenes(c))
debe("🔴 <b>101+102 Sede</b>\n   🔴 11 críticos · 🟡 1 observación\n   💸 RD$ 1,000 de pérdida\n   Más pérdida en: Conteos (RD$ 1,000)\n   👁 RD$ 1,005,000 a vigilar" in alm
     and "🧱 1 caso en espera de política · RD$ 500,000" in alm, "Almacenes: cada uno con lo suyo")
esc_cs = [P._junta([viejo_a], False), P._junta([hd("H40-1701", "R05", 50.0, doc="7207", nivel=2)], False)]
al = "\n".join(P.armar_escalamiento(c, 2, esc_cs))
debe(al.startswith("🚨 <b>ESCALAMIENTO · más de 48 horas hábiles</b>\n2 casos críticos siguen abiertos y dejan la semana sin cerrar.\n💰 RD$ 100,050")
     and al.index("Entrada 7101") < al.index("Envío 7207"), "la alerta de escalamiento: cuantos, cuanto dinero y los casos por prioridad")
debe(P._tipo("SIN REGISTRO WMS") == "Sin registro WMS" and P._tipo("CONTEO SIN REFLEJO EN ERP") == "Conteo sin reflejo en ERP" and P._tipo("") == "",
     "el tipo se escribe como se lee, con sus siglas")

print("\n-- Por almacen --")
F203 = {"clave": "a203", "corto": "203", "nombre": "203 Detalle", "alms": (203,)}
en203 = [h("H40-0901", "R04", producto="EN EL 203", doc="901", alm=203), h("H40-0902", "R04", sev="A", producto="TAMBIEN 203", doc="902", alm=203)]
en101 = [h("H40-0903", "R04", producto="EN EL 101", doc="903", alm=101)]
v203 = dict(ctx(en203, en203), filtro=F203)
t = "\n".join(P.armar_pulso(v203))
debe(t.startswith("🕒 <b>PULSO 14:30</b> · vie 02/10 · 🏬 203 Detalle"), "la vista de un almacen lo dice en el titulo")
debe("Semana W40 — 🔴 NO CIERRA" in t and "En el 203: 🔴 1 crítico · 🟡 1 observación" in t,
     "el estado de la semana es de todos; las cuentas, del almacen")
s203 = P.secciones(v203)
debe(s203["compras"].startswith("📦 <b>ENTRADAS POR COMPRAS</b> · vie 02/10 · 🏬 203 Detalle") and "heredados" not in s203["semana"]
     and "El estado es de toda la semana; las cuentas, del 203." in s203["semana"],
     "las secciones tambien; lo heredado solo va en la vista de todos")
pk = P.paquete([ctx(en203 + en101), v203])
debe("todos/compras" in pk and "a203/compras" in pk and "compras" not in pk, "el paquete pone el almacen delante de cada clave")
debe("EN EL 101" in pk["todos/compras"] and "EN EL 101" not in pk["a203/compras"], "y cada vista trae solo lo suyo")
debe(P._en("x", None) == "" and P._en("m.almacen_id", (101, 102)) == " AND m.almacen_id IN (101, 102)", "el filtro de las consultas")

print("\n-- Un dia no laborable --")
DOM = dt.datetime(2026, 10, 4, 18, 30)
c = ctx(ahora=DOM, dia_op=dt.date(2026, 10, 2), erp=DOM)
t = "\n".join(P.armar_pulso(c))
debe(t.startswith("🕒 <b>PULSO 18:30</b> · dom 04/10\n<i>Hoy no es laborable: se muestra el vie 02/10.</i>"), "el domingo, el pulso dice que muestra el viernes")
debe("📊 <b>Operación del vie 02/10</b>" in t and "Desde el vie 02/10: 🆕" in t and "<b>Hoy</b>" not in t, "y no llama «hoy» a lo que es del viernes")
pg = P.secciones(c)
debe("<b>El vie 02/10 en el ERP</b>" in pg["compras"] and pg["ajustes"].startswith("⚖️ <b>AJUSTES MANUALES</b> · vie 02/10"), "las secciones tambien")
viernes = h("H40-0801", "R04", producto="DEL VIERNES", doc="801", detectado=dt.datetime(2026, 10, 2, 9, 0))
jueves = h("H40-0802", "R04", producto="DEL JUEVES", doc="802", detectado=dt.datetime(2026, 10, 1, 9, 0))
nv = P.secciones(ctx([viernes, jueves], ahora=DOM, dia_op=dt.date(2026, 10, 2)))["nuevos"]
debe("desde el vie 02/10" in nv and "DEL VIERNES" in nv and "DEL JUEVES" not in nv, "Nuevos cuenta desde que empezo el dia de operacion")

print("\n-- El renglon OJO --")
debe(C.avisos((0, ""), (0, "")) is None, "una vuelta limpia no avisa")
debe(C.avisos((1, "algo\nPASOS QUE FALLARON: kardex del ERP, la foto del dia\n"), (0, "")) == "la carga falló en: kardex del ERP, la foto del dia",
     "si la carga falla, dice en que pasos")
debe(C.avisos((124, "se colgo"), (0, "")) == "la carga no terminó (código 124)", "si no termino, tambien")
debe(C.avisos((0, ""), (1, "Traceback")) == "las reglas no corrieron: los hallazgos son de la vuelta anterior", "si las reglas no corren, lo dice")

print("\n-- Contra la base --")
with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    antes = cur.execute("SELECT OBJECT_ID('aud.pulso')").fetchone()[0]
    if antes is None:
        cur.execute(P.ESQUEMA)      # contexto() la lee; se deshace al final
    debe(P.dia_operativo(cur, dt.date(2026, 10, 4)) == dt.date(2026, 10, 2) and P.dia_operativo(cur, dt.date(2026, 10, 2)) == dt.date(2026, 10, 2),
         "el dia de operacion de un domingo es su viernes; el de un viernes, el mismo")
    c = P.contexto(cur, dt.datetime.now().replace(microsecond=0))
    sem = c["semana"]
    cuentan = [x for x in c["abiertos"] if not x["aislado"]]
    b = sum(1 for x in cuentan if x["severidad"] == "B")
    debe(b == sem["bloqueantes"] and len(cuentan) - b == sem["advertencias"],
         "los hallazgos de las secciones que cuentan son los del semaforo: %d criticos y %d observaciones, en renglones (y %d en espera de politica)"
         % (sem["bloqueantes"], sem["advertencias"], len(c["abiertos"]) - len(cuentan)))
    repartidos = sum(len(P._de(c, k)) for k in P.REGLAS_DE)
    debe(repartidos == len(c["abiertos"]), "y todos caen en algun boton: %d de %d" % (repartidos, len(c["abiertos"])))
    debe(set(c["ops"]) == set(OPS) and all(v >= 0 for v in c["ops"].values() if isinstance(v, (int, float))), "la operacion del dia trae todas sus cuentas")
    debe(set(c["det"]) == set(DET), "y el detalle del dia, todas sus listas")
    vacio = P.operacion_del_dia(cur, dt.date(2099, 1, 1))
    debe(all(v == 0 for k, v in vacio.items() if k not in ("conteos_abiertos", "conteos_abiertos_desde")), "un dia sin nada da ceros, no errores")
    abiertos_bd = cur.execute("""SELECT COUNT(DISTINCT k.conteo_id) FROM mod.fct_conteo_wms k JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id
                                 AND a.en_alcance = 1 WHERE k.es_vigente = 1 AND k.en_curso = 1 AND ISNULL(k.tipo_origen, '') <> 'Recepcion'""").fetchone()[0]
    debe(vacio["conteos_abiertos"] == abiertos_bd == c["ops"]["conteos_abiertos"],
         "los conteos abiertos son los que siguen abiertos hoy, de cualquier dia, con los recuentos de recepcion (%d)" % abiertos_bd)
    fs = P.filtros(cur)
    debe([f["corto"] for f in fs] == ["Todos", "101+102", "202", "203"], "los botones de almacen: Todos, 101+102 (un edificio), 202 y 203")
    vs = [P.vista(cur, c, f) for f in fs]
    for k in ("facturas", "compras_erp", "ajustes_docs", "envios", "conteos_cerrados", "recep_wms", "devoluciones", "packing_lineas"):
        debe(sum(v["ops"][k] for v in vs[1:]) == c["ops"][k], "%s del dia: la suma de los almacenes (%s) es la de todos (%d)"
             % (k, " + ".join(str(v["ops"][k]) for v in vs[1:]), c["ops"][k]))
    vie = dt.date(2026, 10, 2)          # un dia con movimiento en todos los almacenes
    total = P.operacion_del_dia(cur, vie)
    partes = [P.operacion_del_dia(cur, vie, f["alms"]) for f in fs[1:]]
    for k in ("facturas", "compras_erp", "ajustes_docs", "envios", "envios_abiertos", "conteos_cerrados", "conteos_abiertos", "recep_wms", "devoluciones",
              "packing_lineas"):
        debe(sum(o[k] for o in partes) == total[k], "el vie 02/10, %s: %s = %d" % (k, " + ".join(str(o[k]) for o in partes), total[k]))
    # Un hallazgo sin almacen (el saldo de un prestamo, R11, es de la empresa) solo puede salir en «Todos».
    sin_alm = [h for h in c["abiertos"] if h["almacen"] is None]
    debe(sum(len(v["abiertos"]) for v in vs[1:]) == len(c["abiertos"]) - len(sin_alm) and all(h["regla"] == "R11" for h in sin_alm),
         "los hallazgos abiertos se reparten entre los almacenes sin perder ninguno (%d sin almacen, prestamos R11, solo en «Todos»)" % len(sin_alm))
    pkg = P.paquete(vs)
    debe(all(0 < len(v) <= P.LIMITE for v in pkg.values()), "el paquete real cabe en Telegram: %d paginas, la mayor de %d caracteres"
         % (len(pkg), max(len(v) for v in pkg.values())))
    debe(all(len(k) <= 64 - 4 for k in pkg), "cada clave cabe en el dato de un boton de Telegram (64 bytes)")
    debe(isinstance(c["erp_ts"], dt.datetime) and isinstance(c["wms_ts"], dt.datetime), "la edad de cada fuente: ERP %s, WMS %s" % (c["erp_ts"], c["wms_ts"]))
    con.rollback()
    debe(cur.execute("SELECT OBJECT_ID('aud.pulso')").fetchone()[0] == antes, "el banco no deja nada escrito")

print("\n=== PULSO: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
