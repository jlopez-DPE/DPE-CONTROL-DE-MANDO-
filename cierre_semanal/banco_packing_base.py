# -*- coding: utf-8 -*-
"""
banco_packing_base.py - Pruebas del packing y del transito de ruta en la base.

  1. Casos armados a mano sobre las funciones puras de pareo.py (lectura de la
     linea, rotulos del reporte, sobreventa, estado del transito).
  2. PARIDAD con el WMS: las tres grabaciones del reporte de packing
     (packing_out*.json, del 25/09/2026, contra el ERP vivo) comparadas con
     mod.fct_packing y los mismos rotulos: PED/CNF/FAC, CALIDAD, AUDIT y
     ESTADO, fila por fila. DIAS no se compara (depende del dia en que se
     corre) ni SOBREVENTA (aqui se suma hacia adelante desde la base; alla se
     reconstruye hacia atras desde la existencia de hoy): esa se reporta.

    python banco_packing_base.py [ruta de las grabaciones]
"""
import collections
import io
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B     # noqa: E402
import pareo as P    # noqa: E402
import reglas as R   # noqa: E402

GRABACIONES = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"C:\Users\Owner\AppData\Local\Temp\claude\C--Users-Owner-Desktop-App-investigacion-Productos"
    r"\f9672b0c-5e0b-43ec-bc4b-9031df71f570\scratchpad")
CASOS = [  # archivo, desde, hasta, sucursal ('' = todas)
    ("packing_out_101_2026-08-16.json", "2026-08-16", "2026-09-15", "101"),
    ("packing_out_todas_2026-09-01.json", "2026-09-01", "2026-09-07", ""),
    ("packing_out.json", "2026-09-01", "2026-09-15", "101"),
]

fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


print("\n-- La lectura de la linea de packing --")
debe(P.lectura_packing(10, 10, 0) == "OK", "cargado 10, facturado 10: OK")
debe(P.lectura_packing(10, 0, 0) == "SIN FACTURA", "cargado 10, facturado 0: SIN FACTURA")
debe(P.lectura_packing(10, 0, 10) == "FACTURA ANULADA", "cargado 10, facturado 0 y 10 anulados: FACTURA ANULADA")
debe(P.lectura_packing(10, 7, 0) == "FACTURADO DE MENOS", "cargado 10, facturado 7: FACTURADO DE MENOS")
debe(P.lectura_packing(7, 10, 0) == "FACTURADO DE MÁS", "cargado 7, facturado 10: FACTURADO DE MÁS")
debe(P.lectura_packing(0, 0, 0) == "DESCARTADO", "nada cargado ni facturado: DESCARTADO")

print("\n-- Los rotulos del reporte (el SELECT final del script SQL) --")
debe(P.rotulos_packing(10, 10, 10, "Completado", "F1") == ("100% COMPLETO", "OK", "PROCESADO"), "todo igual: 100% COMPLETO / OK / PROCESADO")
debe(P.rotulos_packing(10, 0, 0, "Completado", None) == ("NO ENTREGADO", "OK", "DESCARTADO"), "completado sin cargar ni facturar: NO ENTREGADO / DESCARTADO")
debe(P.rotulos_packing(10, 10, 0, "Abierto", None) == ("PENDIENTE FACT", "ALERTA: Cargado NO Cobrado", "EN RUTA"), "cargado y sin factura en envio abierto: PENDIENTE FACT / Cargado NO Cobrado / EN RUTA")
debe(P.rotulos_packing(10, 8, 8, "Completado", "F1") == ("CORTE", "OK", "PROCESADO"), "facturado menos de lo pedido: CORTE")
debe(P.rotulos_packing(10, 10, 12, "Completado", "F1") == ("EXCEDENTE", "ALERTA: Fact > Cargado", "PROCESADO"), "facturado mas: EXCEDENTE / Fact > Cargado")
debe(P.rotulos_packing(10, 0, 10, "Completado", "F1")[1] == "ALERTA: Fact s/Conf", "facturado sin confirmar: Fact s/Conf")
debe(P.rotulos_packing(10, 10, 10, "Anulada", "F1")[2] == "ANULADA", "envio anulado: ANULADA")

print("\n-- La sobreventa --")
debe(P.sobreventa(5, 0, 8, 8) == (-3.0, True), "habia 5, se despacharon 8: quedo -3, sobreventa")
debe(P.sobreventa(5, 4, 8, 8) == (1.0, False), "habia 5 y entraron 4 ese dia: quedo 1, no")
debe(P.sobreventa(-5, 0, 0, 0) == (-5.0, False), "el sistema ya estaba en negativo pero la linea no despacho: no")
debe(P.sobreventa(5, 0, 8, 6)[1] is True, "se juzga lo mayor entre cargado y facturado")

print("\n-- La severidad de la linea (R06) --")
s = R.severidad_r06
debe(all(s(l, False, False) == "B" for l in R.R06_LECTURAS), "cada lectura mala es critica")
debe(s("SIN FACTURA", False, True) is None, "sin factura dentro del plazo de facturacion: todavia no es hallazgo")
debe(s("OK", True, False) == "A" and s("SIN FACTURA", True, True) == "A", "la sobreventa sola (o con una sin factura en plazo) es observacion")
debe(s("SIN FACTURA", True, False) == "B" and s("FACTURADO DE MENOS", True, False) == "B",
     "cargado sin factura Y sobrevendido sigue siendo critico: la sobreventa no le baja la severidad")
debe(s("OK", False, False) is None and s("PEDIDO DUPLICADO", False, False) is None, "lo que cuadra, y el pedido duplicado, no son hallazgo")

print("\n-- El transito de ruta --")
e = lambda tr, car, fa, est, dias, t=2: P.estado_ruta(tr, car, fa, est, dias, transito_dias=t)   # noqa: E731
debe(e(10, 10, 0, "Completado", 5)[1] == "CUADRA", "transito 10 y cargado 10: CUADRA")
debe(e(10, 10, 10, "Completado", 5)[1] == "ENVÍO CERRADO SIN REVERSO" and e(10, 10, 10, "Completado", 5)[0] == -10, "transito 10, cargado 10 y facturado 10: el sistema tiene 10 de menos")
debe(e(15, 0, 0, "Abierto", 40)[1] == "ENVÍO ABIERTO", "el envio 10102268: transito 15, nada cargado, abierto 40 dias: ENVÍO ABIERTO")
debe(e(15, 0, 0, "Abierto", 1)[1] == "EN RUTA", "el mismo, de ayer: EN RUTA")
debe(e(15, 0, 0, "Abierto", 2, t=1)[1] == "ENVÍO ABIERTO", "con el plazo de Victor (1 dia), a los 2 dias ya no esta en la calle")
debe(e(0.5, 0, 0, "Abierto", 40)[1] == "RESIDUO DECIMAL", "medio master de mas: RESIDUO DECIMAL")
debe(e(15, 0, 0, "", 40)[1] == "SIN ENVÍO", "sin envio con ese numero: SIN ENVÍO")


def rotulos_de(fila):
    return P.rotulos_packing(fila["pedida"], fila["cargada"], fila["facturada"], fila["estado_ruta"], fila["factura"])


print("\n-- Paridad con el WMS: el reporte de packing --")
q = lambda v: "%g" % float(v or 0)   # noqa: E731
with B.conexion() as con:
    cur = con.cursor()
    for archivo, desde, hasta, suc in CASOS:
        ruta = GRABACIONES / archivo
        if not ruta.exists():
            print("  (no esta %s)" % archivo)
            continue
        data = json.load(io.open(ruta, encoding="utf-8"))["data"]
        filtro = ""
        if suc in ("101", "102"):
            filtro = " AND (almacen_id IN (101, 102) OR almacen_id IS NULL)"
        elif suc:
            filtro = " AND almacen_id = %d" % int(suc)
        aqui = {}
        for r in cur.execute("""SELECT envio_id, pedido, articulo_id, pedida, cargada, facturada, estado_ruta, factura, sobreventa
                                FROM mod.fct_packing WHERE fecha >= ? AND fecha <= ?""" + filtro, desde, hasta).fetchall():
            f = {"pedida": float(r[3] or 0), "cargada": float(r[4] or 0), "facturada": float(r[5] or 0), "estado_ruta": r[6], "factura": r[7]}
            cal, aud, est = rotulos_de(f)
            aqui[(int(r[0]), str(r[1]), P.cod(r[2]))] = (q(f["pedida"]), q(f["cargada"]), q(f["facturada"]), cal, aud, est, bool(r[8]))
        suyo = {(int(r["PACKING"]), str(r["PEDIDO"]), P.cod(r["CODIGO"])): (q(r["PED"]), q(r["CNF"]), q(r["FAC"]), r["CALIDAD"], r["AUDIT"], r["ESTADO"], r["SOBREVENTA"] == "SÍ")
                for r in data}
        comunes = [k for k in suyo if k in aqui]
        iguales = [k for k in comunes if aqui[k][:6] == suyo[k][:6]]
        print("  %s (%s a %s, %s): el WMS dio %d filas, aqui %d; en comun %d; iguales en cantidades y rotulos %d (%.1f%%)"
              % (archivo, desde, hasta, suc or "todas", len(suyo), len(aqui), len(comunes), len(iguales), 100.0 * len(iguales) / max(len(suyo), 1)))
        dist = collections.Counter()
        for k in comunes:
            if aqui[k][:6] != suyo[k][:6]:
                dist[(suyo[k][5], aqui[k][5])] += 1
        if dist:
            print("     difieren (WMS -> aqui):", dict(dist))
            for k in [k for k in comunes if aqui[k][:6] != suyo[k][:6]][:5]:
                print("        %s  WMS %s  aqui %s" % (k, suyo[k][:6], aqui[k][:6]))
        faltan = [k for k in suyo if k not in aqui]
        if faltan:
            print("     el WMS y no aqui: %d, p.ej. %s" % (len(faltan), faltan[:3]))
        debe(len(iguales) >= 0.97 * len(suyo), "%s: al menos el 97%% igual al WMS en cantidades y rotulos" % archivo)
        sv_wms = sum(1 for k in suyo if suyo[k][6])
        sv_aqui = sum(1 for k in comunes if aqui[k][6])
        coinciden = sum(1 for k in comunes if suyo[k][6] and aqui[k][6])
        print("     sobreventa (informativo): el WMS marca %d, aqui %d, coinciden %d" % (sv_wms, sv_aqui, coinciden))

    print("\n-- R05 y R06 sobre la base --")
    n_ruta = cur.execute("SELECT COUNT(*) FROM mod.der_ruta").fetchone()[0]
    debe(n_ruta > 0, "der_ruta tiene filas (%d): un transito con cantidad por envio, articulo y almacen" % n_ruta)
    debe(cur.execute("SELECT COUNT(*) FROM mod.der_ruta WHERE ABS(transito) < 0.0001").fetchone()[0] == 0, "ninguna con transito cero")
    r = cur.execute("""SELECT estado, COUNT(*) FROM mod.der_ruta GROUP BY estado""").fetchall()
    print("     estados:", {x[0]: x[1] for x in r})
    # Las servilletas AGUILA (envio 10102268, +15 exactos el 15/09) ya no estan
    # aqui: el ERP puso ese transito en cero entre el 15/09 y el 30/09 con el
    # envio todavia «Abierto», y la revision del kardex lo trajo. Por eso la
    # prueba es de forma, no de un caso: cada estado con su envio y su signo.
    mal = cur.execute("""SELECT COUNT(*) FROM mod.der_ruta
                         WHERE (estado = 'ENVÍO ABIERTO' AND LOWER(ISNULL(estado_envio, '')) NOT LIKE 'abiert%')
                            OR (estado = 'ENVÍO CERRADO SIN REVERSO' AND LOWER(ISNULL(estado_envio, '')) LIKE 'abiert%')
                            OR (estado = 'SIN ENVÍO' AND ISNULL(estado_envio, '') <> '')
                            OR (estado IN ('ENVÍO ABIERTO', 'ENVÍO CERRADO SIN REVERSO', 'SIN ENVÍO') AND efecto >= 0)
                            OR (estado = 'RESIDUO DECIMAL' AND ABS(efecto) >= 1)
                            OR (estado = 'CUADRA' AND ABS(efecto) > 0.001)""").fetchone()[0]
    debe(mal == 0, "cada estado del transito va con el estado de su envio y con el signo de su efecto")
    zombis = cur.execute("""SELECT envio_id, MIN(dia), SUM(transito) FROM mod.der_ruta WHERE estado = 'ENVÍO ABIERTO' AND dia < '2026-01-01'
                            GROUP BY envio_id ORDER BY 2""").fetchall()
    print("     (dato) envios abiertos desde 2025 con transito: %s" % ", ".join("%s (%s, %g)" % (z[0], z[1], z[2]) for z in zombis))
    dup = cur.execute("SELECT COUNT(*) FROM mod.fct_packing WHERE lectura = 'PEDIDO DUPLICADO'").fetchone()[0]
    fantasma = cur.execute("""SELECT COUNT(*) FROM mod.fct_packing WHERE envio_id = 10102048 AND lectura = 'PEDIDO DUPLICADO'""").fetchone()[0]
    debe(fantasma > 0, "el fantasma del envio 10102048: sus renglones sin factura tienen gemelo facturado (%d)" % fantasma)
    # Por pedido Y articulo: el mismo pedido puede tener un renglon con gemelo y otro sin el.
    debe(cur.execute("""SELECT COUNT(*) FROM aud.hallazgo h JOIN mod.fct_packing p
                        ON p.empresa = h.empresa AND p.pedido = h.documento_erp AND p.articulo_id = h.articulo_id
                        WHERE h.regla_id = 'R06' AND p.lectura = 'PEDIDO DUPLICADO' AND ISNULL(p.sobreventa, 0) = 0""").fetchone()[0] == 0,
         "y ningun renglon con gemelo es hallazgo (%d duplicados en total)" % dup)
    debe(cur.execute("SELECT COUNT(*) FROM mod.fct_packing WHERE fecha >= '2026-01-01' AND sobreventa IS NULL").fetchone()[0] == 0,
         "toda linea de 2026 tiene la sobreventa juzgada")

print("\n=== PACKING EN LA BASE: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
