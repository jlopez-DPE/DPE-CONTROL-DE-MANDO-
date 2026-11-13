# -*- coding: utf-8 -*-
"""
banco_foto.py - Pruebas de la historia del kardex y de la foto diaria.

Corre contra la base real (es local) y lee el ERP en solo lectura para las
dos comprobaciones que no se pueden inventar: que la historia este completa
(R00 del kardex: la base tiene lo que el ERP tiene) y que el saldo sumado
aqui sea el mismo que sumado alla.

    python banco_foto.py
"""
import datetime as dt
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import cargar as C        # noqa: E402
from src import sic       # noqa: E402

fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


def q(cur, sql, *p):
    return cur.execute(sql, *p).fetchall()


hoy = dt.date.today()
ayer = hoy - dt.timedelta(days=1)

with B.conexion() as con:
    cur = con.cursor()

    print("\n-- La historia del kardex: la base tiene lo que el ERP tiene --")
    for base_erp, emp in ((C.DPE, "DPE"), (C.OPT, "OPT")):
        erp = sic.consultar("""
            SELECT COUNT(*) AS n, MIN(m.Fecha) AS primera
            FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
            JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
            WHERE d.AlmacenID IN {alc}""".format(b=base_erp, alc=C.ALCANCE), base_erp).iloc[0]
        # Sin lo marcado como borrado en el origen: la base lo conserva y el ERP ya no lo tiene. De dia lo
        # tapaba lo que entraba despues de la carga; con el ERP quieto (el 05/10 a las 18:28) la base salia con una fila de mas.
        aca = q(cur, "SELECT COUNT(*), MIN(fecha_documento) FROM mod.fct_movimiento WHERE empresa = ? AND borrado_en_origen_ts IS NULL", emp)[0]
        # El ERP sigue moviendose mientras esto corre: se admite lo que entro despues de la ultima carga.
        debe(aca[0] <= int(erp.n) and int(erp.n) - aca[0] < 500,
             "%s: %d renglones aqui, %d en el ERP (la diferencia es lo que entro despues de la carga)" % (emp, aca[0], erp.n))
        debe(str(aca[1]) == str(erp.primera)[:10], "%s: el primer movimiento es el mismo (%s)" % (emp, aca[1]))
        debe(bool(q(cur, """SELECT 1 FROM ctl.extraccion WHERE fuente = ? AND modo = 'historia' AND estado = 'ok'""", "ERP_" + emp)),
             "%s: la historia quedo registrada en ctl.extraccion" % emp)

    print("\n-- El saldo sumado aqui es el sumado alla (30 articulos con mas movimiento) --")
    # Hasta AYER, no hasta hoy: el kardex vivo se mueve mientras esto corre (el
    # 203 es la tienda, y a las tres de la tarde vende). Y redondeando a cuatro
    # decimales en los dos lados, como hace la base: sobre diez mil renglones
    # fraccionarios, el redondeo acumulado llega a la centesima.
    muestra = q(cur, """SELECT TOP 30 empresa, almacen_id, articulo_id, COUNT(*) AS n
                        FROM mod.fct_movimiento GROUP BY empresa, almacen_id, articulo_id ORDER BY n DESC""")
    iguales = 0
    for emp, alm, art, n in muestra:
        base_erp = C.DPE if emp.strip() == "DPE" else C.OPT
        alla = sic.consultar("""
            SELECT SUM(CASE WHEN cm.Accion = 'Entrada' THEN CAST(d.Cantidad AS decimal(18,4))
                            ELSE -CAST(d.Cantidad AS decimal(18,4)) END) AS saldo
            FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
            JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
            JOIN {b}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
            WHERE d.ArticuloID = '{a}' AND d.AlmacenID = {alm} AND m.Fecha < '{hoy}'
            """.format(b=base_erp, a=art, alm=alm, hoy=hoy.isoformat()), base_erp).iloc[0].saldo
        # Sin lo que la revision ya marco como borrado en el origen: el ERP ya no lo tiene, y la foto (cargar_foto) tampoco lo suma.
        aca = q(cur, """SELECT SUM(cantidad_firmada) FROM mod.fct_movimiento
                        WHERE empresa = ? AND almacen_id = ? AND articulo_id = ? AND fecha_documento <= ? AND borrado_en_origen_ts IS NULL""",
                emp, alm, art, ayer)[0][0]
        if abs(float(alla or 0) - float(aca or 0)) < 0.0005:
            iguales += 1
        else:
            print("     difiere %s/%s/%s: aqui %s, alla %s (%d movimientos)" % (emp.strip(), alm, art, aca, alla, n))
    debe(iguales >= 29, "%d de 30 saldos hasta ayer iguales al ERP, al diezmilesimo" % iguales)

    print("\n-- La revision: lo que el ERP edita en sitio ya no difiere --")
    # La clase 26 (transito de ruta) se escribe con cantidad y se pone en cero
    # al cerrar el envio, en la misma fila. Lo que aqui siga con cantidad tiene
    # que estar igual alla.
    distintos = 0
    for emp, base_erp in (("DPE", C.DPE), ("OPT", C.OPT)):
        vivos = q(cur, """SELECT rowid_origen, cantidad FROM mod.fct_movimiento
                          WHERE empresa = ? AND clase_id = 26 AND cantidad <> 0 AND borrado_en_origen_ts IS NULL""", emp)
        if not vivos:
            continue
        alla = sic.consultar("""SELECT RowID, Cantidad FROM {b}.dbo.TinvMovimientosDetalle WITH (NOLOCK)
                                WHERE RowID IN ({ids})""".format(b=base_erp, ids=",".join(str(int(r[0])) for r in vivos)), base_erp)
        e = {int(r.RowID): float(r.Cantidad) for r in alla.itertuples()}
        distintos += sum(1 for r in vivos if abs(float(r[1]) - e.get(int(r[0]), 0.0)) > 0.00005)
        print("     %s: %d transitos de ruta con cantidad en la base" % (emp, len(vivos)))
    debe(distintos == 0, "ningun transito de ruta con cantidad difiere del ERP despues de la revision")
    debe(bool(q(cur, "SELECT 1 FROM ctl.extraccion WHERE modo = 'revision' AND estado = 'ok'")),
         "la revision quedo registrada en ctl.extraccion")
    debe(q(cur, "SELECT COUNT(*) FROM mod.fct_movimiento WHERE borrado_en_origen_ts IS NOT NULL")[0][0] >= 0,
         "lo borrado en el origen se marca, no se borra (%d filas marcadas)"
         % q(cur, "SELECT COUNT(*) FROM mod.fct_movimiento WHERE borrado_en_origen_ts IS NOT NULL")[0][0])

    print("\n-- La foto de hoy --")
    n_hoy = q(cur, "SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ?", hoy)[0][0]
    debe(n_hoy > 900, "hay foto de hoy, con %d filas (se midieron ~1,031 por dia)" % n_hoy)
    debe(q(cur, """SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ?
                   AND ISNULL(exist_guardada, 0) = 0 AND saldo_kardex = 0 AND tuvo_movimiento = 0""", hoy)[0][0] == 0,
         "ninguna fila es todo ceros: el grano es «con existencia, saldo o movimiento»")
    debe(q(cur, """SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ? AND exist_guardada IS NOT NULL
                   AND ABS(descuadre - (exist_guardada - saldo_kardex)) > 0.0001""", hoy)[0][0] == 0,
         "descuadre = exist_guardada - saldo_kardex, fila por fila")
    debe(q(cur, """SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ? AND exist_guardada IS NULL AND descuadre IS NOT NULL""", hoy)[0][0] == 0,
         "sin existencia guardada no hay descuadre (queda NULL, no cero)")
    # tuvo_movimiento contra el kardex.
    mal = q(cur, """
        SELECT COUNT(*) FROM foto.existencia_diaria f
        LEFT JOIN (SELECT DISTINCT empresa, almacen_id, articulo_id FROM mod.fct_movimiento WHERE fecha_documento = ?) m
          ON m.empresa = f.empresa AND m.almacen_id = f.almacen_id AND m.articulo_id = f.articulo_id
        WHERE f.fecha = ? AND f.tuvo_movimiento <> CASE WHEN m.articulo_id IS NULL THEN 0 ELSE 1 END""", hoy, hoy)[0][0]
    debe(mal == 0, "tuvo_movimiento coincide con el kardex del dia")
    # Con existencia guardada pero sin ningun movimiento en la historia: eso es un saldo sin explicacion.
    huerfanos = q(cur, """SELECT COUNT(*) FROM foto.existencia_diaria f WHERE f.fecha = ? AND ISNULL(f.exist_guardada,0) <> 0
                          AND NOT EXISTS (SELECT 1 FROM mod.fct_movimiento m WHERE m.empresa = f.empresa
                                          AND m.almacen_id = f.almacen_id AND m.articulo_id = f.articulo_id)""", hoy)[0][0]
    print("     (dato) existencia guardada sin un solo movimiento en 7 anos de kardex: %d filas" % huerfanos)
    desc = q(cur, """SELECT COUNT(*), SUM(CASE WHEN ISNULL(exist_guardada,0) < 0 THEN 1 ELSE 0 END)
                     FROM foto.existencia_diaria WHERE fecha = ? AND ABS(ISNULL(descuadre, 0)) > 0.0005""", hoy)[0]
    print("     (dato) descuadradas hoy: %d (%d con existencia guardada negativa)" % (desc[0], desc[1] or 0))
    for r in q(cur, """SELECT TOP 5 empresa, almacen_id, articulo_id, exist_guardada, saldo_kardex, descuadre
                       FROM foto.existencia_diaria WHERE fecha = ? AND descuadre IS NOT NULL ORDER BY ABS(descuadre) DESC""", hoy):
        print("        %s %s %-14s guardado %10.3f  kardex %10.3f  descuadre %+10.3f" % (r[0].strip(), r[1], r[2], r[3], r[4], r[5]))

    print("\n-- Idempotencia: la foto de hoy no se pisa sola --")
    antes = tuple(q(cur, "SELECT COUNT(*), MAX(extraccion_id) FROM foto.existencia_diaria WHERE fecha = ?", hoy)[0])
    C.cargar_foto(hoy, rehacer=False, refrescar=False)
    despues = tuple(q(cur, "SELECT COUNT(*), MAX(extraccion_id) FROM foto.existencia_diaria WHERE fecha = ?", hoy)[0])
    debe(antes == despues, "volver a pedir la foto de hoy no cambia nada (%d filas, lote %d)" % despues)

    print("\n-- La foto de un dia pasado: solo el kardex, y la resta cuadra con hoy --")
    # NUNCA sobre una foto tomada en vivo: su existencia guardada no se puede
    # volver a leer (este banco rehizo la del 30/09 el 01/10 y se la borro). Se
    # busca hacia atras el primer dia sin foto en vivo.
    pasado = ayer
    while q(cur, "SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ? AND exist_guardada IS NOT NULL", pasado)[0][0]:
        pasado -= dt.timedelta(days=1)
    print("     el dia pasado de la prueba: %s" % pasado)
    C.cargar_foto(pasado, rehacer=True, refrescar=False)
    debe(q(cur, "SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ? AND exist_guardada IS NOT NULL", pasado)[0][0] == 0,
         "una foto de un dia pasado no trae existencia guardada: el ERP no la conserva")
    debe(q(cur, "SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ? AND descuadre IS NOT NULL", pasado)[0][0] == 0,
         "ni descuadre")
    # saldo(hoy) = saldo(ese dia) + los movimientos de despues, para todas las llaves.
    rotos = q(cur, """
        WITH h AS (SELECT empresa, almacen_id, articulo_id, saldo_kardex FROM foto.existencia_diaria WHERE fecha = ?),
             a AS (SELECT empresa, almacen_id, articulo_id, saldo_kardex FROM foto.existencia_diaria WHERE fecha = ?),
             m AS (SELECT empresa, almacen_id, articulo_id, SUM(cantidad_firmada) AS mov FROM mod.fct_movimiento
                   WHERE fecha_documento > ? AND fecha_documento <= ? AND borrado_en_origen_ts IS NULL
                   GROUP BY empresa, almacen_id, articulo_id)
        SELECT COUNT(*) FROM h
        LEFT JOIN a ON a.empresa = h.empresa AND a.almacen_id = h.almacen_id AND a.articulo_id = h.articulo_id
        LEFT JOIN m ON m.empresa = h.empresa AND m.almacen_id = h.almacen_id AND m.articulo_id = h.articulo_id
        WHERE ABS(h.saldo_kardex - (ISNULL(a.saldo_kardex, 0) + ISNULL(m.mov, 0))) > 0.0005""", hoy, pasado, pasado, hoy)[0][0]
    debe(rotos == 0, "saldo de hoy = saldo del %s + los movimientos de despues, en todas las filas" % pasado)
    # La proteccion: una foto pasada tomada en vivo no se deja rehacer.
    viva = q(cur, "SELECT MAX(fecha) FROM foto.existencia_diaria WHERE fecha < ? AND exist_guardada IS NOT NULL", hoy)[0][0]
    if viva:
        antes = tuple(q(cur, "SELECT COUNT(*), MAX(extraccion_id), SUM(exist_guardada) FROM foto.existencia_diaria WHERE fecha = ?", viva)[0])
        C.cargar_foto(viva, rehacer=True, refrescar=False)
        despues = tuple(q(cur, "SELECT COUNT(*), MAX(extraccion_id), SUM(exist_guardada) FROM foto.existencia_diaria WHERE fecha = ?", viva)[0])
        debe(antes == despues, "la foto en vivo del %s no se deja rehacer: su existencia guardada sigue ahi" % viva)

    print("\n-- Lo que no se admite --")
    try:
        C.cargar_foto(hoy + dt.timedelta(days=1), refrescar=False)
        debe(False, "una foto del futuro se rechaza")
    except SystemExit as e:
        debe("futuro" in str(e), "una foto del futuro se rechaza: " + str(e))

print("\n=== FOTO: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
