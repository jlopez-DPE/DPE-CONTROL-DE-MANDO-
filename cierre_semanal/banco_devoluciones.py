# -*- coding: utf-8 -*-
"""
banco_devoluciones.py - Pruebas de R07, la devolucion de tres vias.

  1. La bandera, con casos donde la respuesta se sabe.
  2. PARIDAD con el Expediente del WMS: las mismas filas de 2026 que R07 arma
     desde la base, pasadas por _expDevoluciones (Controller_Expediente.js) en
     node, tienen que dar la misma bandera una por una.
  3. Completitud contra el ERP: las devoluciones y lo devuelto en 2026.
  4. Lo que la regla escribio en la base.

    python banco_devoluciones.py
"""
import datetime as dt
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B     # noqa: E402
import cargar as C   # noqa: E402
import pareo as P    # noqa: E402
import reglas as R   # noqa: E402
from src import sic  # noqa: E402

CONTROLADOR = RAIZ / "WMS - CLON" / "Controller_Expediente.js"
DESDE, HASTA = "2026-01-01", (dt.date.today() - dt.timedelta(days=1)).isoformat()   # hasta ayer: el ERP vende mientras esto corre
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


b = lambda *a: P.bandera_devolucion(*a)   # noqa: E731

print("\n-- La bandera de la devolucion --")
debe(b(5, 5, 5, True, 101, 101) == ("", 0.0), "devuelta 5, facturada 5, reingresada 5, misma sucursal: concilia")
debe(b(5, 5, 0, True, 101, 101) == ("SIN REINGRESO", -5.0), "nada reingreso: SIN REINGRESO, el inventario tiene 5 de menos")
debe(b(5, 5, 3, True, 101, 101) == ("REINGRESO DESCUADRADO", -2.0), "reingresaron 3 de 5: REINGRESO DESCUADRADO")
debe(b(5, 5, 8, True, 101, 101) == ("REINGRESO DESCUADRADO", 3.0), "reingresaron 8 de 5: descuadrado hacia arriba")
debe(b(5, 0, 5, False, 101, None)[0] == "SIN FACTURA DE ORIGEN", "la factura de origen no existe: SIN FACTURA DE ORIGEN")
debe(b(5, 3, 5, True, 101, 101) == ("DEVUELTA DE MÁS", 2.0), "devolvio 5 y la factura traia 3: DEVUELTA DE MÁS")
debe(b(5, 5, 5, True, 203, 101)[0] == "EN OTRA SUCURSAL", "devuelta en la 203 lo facturado en la 101: EN OTRA SUCURSAL")
debe(b(5, 3, 0, False, 203, 101)[0] == "SIN REINGRESO", "una sola bandera, la de mayor efecto: sin reingreso gana a todo")
debe(b(5, 5.005, 5.004, True, 101, 101)[0] == "", "una centesima no es una diferencia")

with B.conexion() as con:
    cur = con.cursor()
    filas = R.filas_devoluciones(cur, DESDE, HASTA)

    print("\n-- Paridad con el Expediente del WMS (%d filas de 2026) --" % len(filas))
    entrada = [{"Empresa": d["empresa"], "Suc": d["sucursal"], "SucFactura": d["sucursal_factura"], "Dev": d["devolucion"],
                "DevDoc": d["doc"], "Fecha": d["fecha"].isoformat(), "Observacion": d["observacion"], "Devuelta": d["devuelta"],
                "NetoRD": d["rd_neto"], "TieneFactura": 1 if d["tiene_factura"] else 0, "DocFactura": d["factura"],
                "Facturada": d["facturada"], "Reingresada": d["reingresada"], "_k": i} for i, d in enumerate(filas)]
    with tempfile.TemporaryDirectory() as tmp:
        ent, sal = Path(tmp) / "entrada.json", Path(tmp) / "salida.json"
        ent.write_text(json.dumps(entrada), encoding="utf-8")
        # 30/11/2026: desde la Fase 0 (bloque B, 26/11) las funciones internas del WMS terminan en «_».
        guion = ("const fs=require('fs');global.cleanID_=id=>String(id||'').replace(/['\"]/g,'').trim().toUpperCase();"
                 "eval(fs.readFileSync(%s,'utf8'));const rows=JSON.parse(fs.readFileSync(%s,'utf8'));"
                 "const out=rows.map(r=>_expDevoluciones_([r],'2099-12-31')[0].bandera);fs.writeFileSync(%s,JSON.stringify(out));"
                 % (json.dumps(str(CONTROLADOR)), json.dumps(str(ent)), json.dumps(str(sal))))
        res = subprocess.run(["node", "-e", guion], capture_output=True, text=True)
        if res.returncode != 0:
            debe(False, "node corrio _expDevoluciones: " + res.stderr[:300])
            suyas = []
        else:
            suyas = json.loads(sal.read_text(encoding="utf-8"))
    mias = [P.bandera_devolucion(d["devuelta"], d["facturada"], d["reingresada"], d["tiene_factura"], d["sucursal"], d["sucursal_factura"])[0]
            for d in filas]
    iguales = sum(1 for a, c in zip(mias, suyas) if a == c)
    print("  %d filas: %d con la misma bandera que el WMS (%.2f%%)" % (len(filas), iguales, 100.0 * iguales / max(len(filas), 1)))
    for d, a, c in [(d, a, c) for d, a, c in zip(filas, mias, suyas) if a != c][:5]:
        print("     difiere %s: aqui «%s», WMS «%s» (dev %s, fac %s, reing %s)" % (d["doc"], a, c, d["devuelta"], d["facturada"], d["reingresada"]))
    debe(len(suyas) == len(filas) and iguales == len(filas), "la bandera es la misma, fila por fila")

    print("\n-- Completitud contra el ERP (2026, hasta ayer) --")
    for base_erp, emp in ((C.DPE, "DPE"), (C.OPT, "OPT")):
        erp = sic.consultar("""
            SELECT COUNT(DISTINCT CAST(dv.SucursalID AS varchar(10)) + '|' + CAST(dv.DevolucionID AS varchar(20))) AS n, SUM(dd.Cantidad) AS q
            FROM {b}.dbo.TvenDevoluciones dv WITH (NOLOCK)
            JOIN {b}.dbo.TvenDevolucionesDetalle dd WITH (NOLOCK) ON dd.DevolucionID = dv.DevolucionID AND dd.SucursalID = dv.SucursalID
            WHERE dv.SucursalID NOT IN (0, 204) AND dv.Estado <> 'Anulada' AND dd.Cantidad <> 0
              AND dv.Fecha >= '{d}' AND dv.Fecha < DATEADD(day, 1, '{h}')""".format(b=base_erp, d=DESDE, h=HASTA), base_erp).iloc[0]
        aca = cur.execute("""SELECT COUNT(DISTINCT CAST(sucursal_id AS varchar(10)) + '|' + CAST(devolucion_id AS varchar(20))), SUM(devuelta)
                             FROM mod.fct_devolucion WHERE empresa = ? AND ISNULL(estado, '') <> 'Anulada' AND fecha >= ? AND fecha <= ?""",
                          emp, DESDE, HASTA).fetchone()
        debe(int(erp.n or 0) == int(aca[0] or 0), "%s: %d devoluciones aqui, %d en el ERP" % (emp, aca[0] or 0, erp.n or 0))
        debe(abs(float(erp.q or 0) - float(aca[1] or 0)) < 0.01, "%s: lo devuelto suma lo mismo (%s)" % (emp, round(float(aca[1] or 0), 3)))

    print("\n-- Lo que R07 dejo en la base --")
    n_ciclo = cur.execute("""SELECT COUNT(*) FROM mod.der_devolucion_ciclo c WHERE EXISTS (SELECT 1 FROM mod.fct_devolucion d
                             WHERE d.empresa = c.empresa AND d.documento_id = c.documento AND d.fecha >= ? AND d.fecha <= ?)""", DESDE, HASTA).fetchone()[0]
    debe(n_ciclo == len(filas), "der_devolucion_ciclo: una fila por devolucion y master (%d)" % len(filas))
    est = dict((r[0], r[1]) for r in cur.execute("SELECT estado, COUNT(*) FROM mod.der_devolucion_ciclo GROUP BY estado").fetchall())
    print("     estados:", est)
    hz = cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = 'R07' AND estado IN ('Abierta', 'Reabierta')").fetchone()[0]
    debe(hz == sum(v for k, v in est.items() if k not in ("CONCILIADA", "PENDIENTE DE KARDEX")), "un hallazgo por cada devolucion que no concilia (%d)" % hz)
    # La guarda: con las devoluciones cargadas hoy y el kardex de ayer, 14 de 15 «sin reingreso» eran falsas.
    k = cur.execute("""SELECT MAX(inicio_ts) FROM ctl.extraccion WHERE tabla_origen = 'TinvMovimientosDetalle'
                       AND estado = 'ok' AND modo IN ('incremental', 'completa')""").fetchone()[0]
    debe(cur.execute("""SELECT COUNT(*) FROM mod.der_devolucion_ciclo c WHERE c.estado = 'SIN REINGRESO' AND EXISTS
                        (SELECT 1 FROM mod.fct_devolucion d WHERE d.empresa = c.empresa AND d.documento_id = c.documento AND d.fecha >= ?)""",
                     k.date()).fetchone()[0] == 0,
         "ningun «sin reingreso» en una devolucion del dia del kardex (%s) o posterior: esas quedan pendientes" % k.date())
    # 07/12/2026: «fantasma» es el que salio con un kardex mas viejo que la devolucion (la guarda de arriba). Uno que salio
    # con el kardex al dia y desaparecio despues es un reingreso que llego tarde: el 04/12, 3 devoluciones del 03/12 salieron
    # a las 4:53 p. m. con el kardex de las 4:50 y su reingreso entro esa tarde. Ese caso se cuenta aparte, como dato.
    desaparecidas = cur.execute("""
        SELECT h.hallazgo_id,
               (SELECT MAX(d.fecha) FROM mod.fct_devolucion d WHERE d.empresa = h.empresa AND d.documento_id = h.documento_erp),
               (SELECT MAX(x.inicio_ts) FROM ctl.extraccion x WHERE x.tabla_origen = 'TinvMovimientosDetalle' AND x.estado = 'ok'
                  AND x.modo IN ('incremental', 'completa') AND x.inicio_ts <= h.detectado_ts)
        FROM aud.hallazgo h WHERE h.regla_id = 'R07' AND h.estado = 'Desaparecida'""").fetchall()
    fantasmas = [r for r in desaparecidas if r[2] is None or r[1] is None or r[1] >= r[2].date()]
    print("     (dato) desaparecidas con el kardex al dia (el reingreso llego despues): %d" % (len(desaparecidas) - len(fantasmas)))
    debe(not fantasmas, "y no queda ningun hallazgo fantasma de una corrida con el kardex viejo (%d)" % len(fantasmas))
    lb = cur.execute("SELECT heredados FROM aud.linea_base WHERE regla_id = 'R07'").fetchone()
    debe(lb is not None and lb[0] == cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = 'R07' AND es_heredado = 1").fetchone()[0],
         "R07: linea base con %s heredados" % (lb[0] if lb else "?"))
    # La unidad contra la caja: sin sumar la familia, saldrian «devueltas de mas» que no lo son.
    falsas = cur.execute("""SELECT COUNT(*) FROM mod.fct_devolucion d WHERE d.fecha >= ? AND ISNULL(d.estado, '') <> 'Anulada' AND d.doc_factura IS NOT NULL
                            AND d.articulo_id <> d.master_id AND d.devuelta * d.factor <= d.facturada + 0.01""", DESDE).fetchone()[0]
    print("     (dato) devoluciones de un dependiente que la factura cubre al sumar la familia del master: %d" % falsas)

print("\n=== DEVOLUCIONES: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
