# -*- coding: utf-8 -*-
"""
banco_dinero.py - Pruebas de lo que es perdida y lo que no (06/10/2026).

  1. La naturaleza de cada hallazgo (dinero.naturaleza), con hallazgos fabricados.
  2. La semana cerrada (el corte es el viernes a las 18:00).
  3. Contra la base: los faltantes por asunto, los ajustes sin justificar, los
     traspasos de Optimar, los descuadres que vienen de un envio, y que el
     reporte del dia y la vista de direccion se arman y cuadran entre si.

No escribe en la base.

    python banco_dinero.py
"""
import datetime as dt
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B         # noqa: E402
import dinero as D       # noqa: E402
import direccion as DR   # noqa: E402
import reglas as R       # noqa: E402
import reporte as RP     # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


def h(regla, tipo="", dif=None, doc=""):
    return {"regla": regla, "tipo": tipo, "diferencia": dif, "documento": doc}


print("\n-- Que es perdida --")
n = D.naturaleza
debe(n(h("R12", "CONTEO SIN REFLEJO EN ERP", -188.6)) == D.PERDIDA, "un conteo que encontro de menos es perdida")
debe(n(h("R12", "CONTEO SIN REFLEJO EN ERP", 17.5)) == D.OTRO, "un conteo que encontro de mas no es perdida: el ERP tiene de menos")
debe(n(h("R12", "POR AJUSTAR, EN PLAZO", -3)) == D.PERDIDA, "el faltante en plazo de ajuste tambien es perdida (el plazo no cambia lo que falta)")
debe(n(h("R12", "AJUSTE TARDÍO", -3)) == D.OTRO and n(h("R12", "CONTEO ABIERTO")) == D.VIGILAR, "lo ajustado tarde ya se registro; un conteo abierto se vigila")
debe(n(h("R10", "NO AUDITABLE", doc="10102967"), {"10102967"}) == D.PERDIDA, "un ajuste de salida sin justificar es perdida")
debe(n(h("R10", "NO AUDITABLE", doc="10102999"), {"10102967"}) == D.VIGILAR, "un ajuste de entrada sin justificar se vigila")
debe(n(h("R10", "PAR DE CRUCE DESCUADRADO", -2)) == D.PERDIDA and n(h("R10", "PAR DE CRUCE DESCUADRADO", 2)) == D.OTRO,
     "el par de cruce que no cuadra hacia abajo es perdida; hacia arriba, no")
debe(all(n(h(r, "X")) == D.VIGILAR for r in ("R01", "R02", "R03", "R04", "R05", "R06", "R07", "R11")),
     "compras sin registrar, envios, despachos, devoluciones, traslados, documentos, provisionales: a vigilar")
debe(all(n(h(r, "X", -5)) == D.OTRO for r in ("R08", "R09", "R13", "R14", "R15")), "saldos negativos, fracciones, descuadres, decimales y retrodatados: no son perdida")

print("\n-- La semana cerrada --")
sc = D.semana_cerrada
debe(sc(dt.datetime(2026, 10, 6, 12, 0)) == dt.date(2026, 9, 28), "un martes: la semana anterior")
debe(sc(dt.datetime(2026, 10, 9, 17, 59)) == dt.date(2026, 9, 28) and sc(dt.datetime(2026, 10, 9, 18, 0)) == dt.date(2026, 10, 5),
     "el viernes, hasta las 17:59 la anterior; desde el corte de las 18:00, la de esa semana")
debe(sc(dt.datetime(2026, 10, 10, 9, 0)) == dt.date(2026, 10, 5) and sc(dt.datetime(2026, 10, 12, 8, 0)) == dt.date(2026, 10, 5),
     "el sabado y el lunes siguiente: la que acaba de cerrar")

print("\n-- Contra la base --")
ahora = dt.datetime.now().replace(microsecond=0)
with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    falt, docs = D.faltantes(cur, ahora.date())
    debe(all(x["cantidad"] > 0 and x["rd"] >= 0 for x in falt), "los faltantes son cantidades de menos, con su dinero (%d asuntos)" % len(falt))
    panal = [x for x in falt if x["codigo"] == "002001010016" and x["alm"] == 202 and x["abierto"]]
    debe(len(panal) == 1 and panal[0]["desde"] == dt.date(2026, 9, 2) and panal[0]["cantidad"] > 150,
         "los panales XL del 202 son UN faltante abierto, medido desde el 02/09 (no dos: el de octubre vuelve a medir el de septiembre)")
    ajs = D.ajustes(cur, dt.date(2026, 8, 3), docs)
    debe(all(a["sin_justificar"] == 0 for a in ajs if a["de_conteo"] or a["clase"] == 17 or a["justificado"] is not False),
         "solo cuenta como sin justificar un ajuste de salida que no explica nada y que no registra un conteo")
    debe(all(a["sin_justificar"] <= a["rd"] + 0.01 for a in ajs), "lo sin justificar nunca pasa del monto del ajuste")
    # Las compras a Optimar: las quince lineas de las dos entradas del 30/09 tienen su venta en el libro de OPT.
    buscar = R.traspasos_de_optimar(cur, "2026-09-28", "2026-10-02")
    lineas = cur.execute("""SELECT r.articulo_id, r.cantidad_total, r.fecha FROM mod.fct_recepcion_erp r
                            WHERE r.empresa = 'DPE' AND r.recepcion_id IN (10104815, 10104816)""").fetchall()
    halladas = [buscar(r[0], r[1], r[2]) for r in lineas]
    debe(len(lineas) == 15 and all(halladas), "las 15 lineas de las compras a Optimar tienen su venta en el 102 (%d de %d)" % (sum(1 for x in halladas if x), len(lineas)))
    debe(len({(v[1], str(r[0]).strip()) for v, r in zip(halladas, lineas) if v}) == 15, "cada venta cubre una sola linea")
    # Una venta usada no cubre otra compra: la misma linea se puede volver a cubrir solo tantas veces como ventas iguales quedan.
    a0, q0, f0 = lineas[0]
    iguales = cur.execute("""SELECT COUNT(*) FROM mod.fct_movimiento WHERE empresa = 'OPT' AND almacen_id = 102 AND clase_id = 6
                             AND borrado_en_origen_ts IS NULL AND articulo_id = ? AND ABS(ABS(cantidad) - ?) < 0.01
                             AND fecha_documento BETWEEN DATEADD(day, -5, ?) AND DATEADD(day, 5, ?)""", a0, float(q0), f0, f0).fetchone()[0]
    mas = 0
    while buscar(a0, q0, f0) and mas < 50:
        mas += 1
    debe(mas == iguales - 1, "una venta usada no cubre otra compra: quedaban %d ventas iguales y se usaron %d más" % (iguales - 1, mas))
    debe(cur.execute("""SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = 'R04' AND documento_erp IN ('10104815', '10104816')
                        AND estado IN ('Abierta', 'Reabierta', 'En investigacion')""").fetchone()[0] == 0,
         "y no queda abierto ningun hallazgo de esas compras")
    # 13/11/2026: antes miraba solo los abiertos y fallo el dia que el ultimo se cerro solo (dejo de verse). Se miran todos los
    # que ha habido, abiertos o cerrados: cada uno nacio y quedo como observacion.
    envio = cur.execute("""SELECT COUNT(*), SUM(CASE WHEN severidad_actual = 'A' THEN 1 ELSE 0 END),
                                  SUM(CASE WHEN estado IN ('Abierta', 'Reabierta', 'En investigacion') THEN 1 ELSE 0 END) FROM aud.hallazgo
                           WHERE regla_id = 'R13' AND tipo = 'DESCUADRE DE UN ENVÍO'""").fetchone()
    debe(envio[0] >= 1 and envio[0] == envio[1], "el descuadre que repite un envio es observacion y lo dice (%d, %d abiertos)" % (envio[0], envio[2] or 0))

    d = RP.datos(cur, ahora)
    dd = DR.datos(cur, ahora)
    debe(d["perdida"][1] >= 0 and d["vigilar"][1] >= 0, "el reporte del dia separa perdida (%s) y a vigilar (%s)" % (RP.rd(d["perdida"][1]), RP.rd(d["vigilar"][1])))
    debe(all(a["naturaleza"] in (D.PERDIDA, D.VIGILAR) for a in d["acciones"]), "lo que hay que resolver es perdida o a vigilar, nunca otra cosa")
    debe(not any(a["regla"] == "R04" and a["naturaleza"] == D.PERDIDA for a in d["acciones"]), "una compra sin registrar en el WMS nunca es perdida")
    debe(len(dd["serie"]) == DR.SEMANAS and dd["serie"][-1]["lunes"] == D.semana_cerrada(ahora), "la vista de direccion trae ocho semanas y termina en la cerrada")
    debe(abs(dd["abierta"] - sum(x["rd"] for x in falt if x["abierto"])) < 1, "la perdida abierta de direccion es la suma de los faltantes abiertos")
    debe(sum(x["perdida"] for x in dd["por_alm"]) == dd["actual"]["perdida"] or abs(sum(x["perdida"] for x in dd["por_alm"]) - dd["actual"]["perdida"]) < 1,
         "por almacen suma lo mismo que el total de la semana")
    debe(len(dd["decisiones"]) <= 4 and all(x["titulo"] and x["pregunta"] for x in dd["decisiones"]), "a lo mas cuatro decisiones, cada una con su pregunta")
    debe(len(RP.portada(d)) > 1000 and len(DR.pagina(dd)) > 1000, "las dos paginas se arman")
    con.rollback()

print("\n=== DINERO: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
