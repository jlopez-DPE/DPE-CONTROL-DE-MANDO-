# -*- coding: utf-8 -*-
"""
banco_conteos_base.py - Pruebas de R12 con el cierre por producto.

  1. cierre_conteos.cerrar con casos donde la respuesta se sabe, y lo que R12
     dice de cada uno.
  2. PARIDAD con el WMS: el modulo «Conteos y como se cerro cada diferencia»
     (Controller_ConteosCierre.js) corrido en node sobre las mismas hojas de la
     instantanea que la base cargo, con los ajustes de la base; fila por fila
     tiene que dar el mismo estado, el mismo cierre y lo mismo que queda.
  3. Lo que R12 dejo en la base.

    python banco_conteos_base.py
"""
import datetime as dt
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B                 # noqa: E402
import cargar as C               # noqa: E402
import cierre_conteos as Q       # noqa: E402
import extraer_wms as E          # noqa: E402
import reglas as R               # noqa: E402

CONTROLADOR = RAIZ / "WMS - CLON" / "Controller_ConteosCierre.js"
sys.stdout.reconfigure(errors="replace")     # la consola de Windows no sabe escribir el signo menos tipografico
ALCANCE = ("101", "102", "202", "203")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


def lin(conteo, fecha, dif, estado="Cerrado", raiz=None, hora="09:00:00", cod="A", alm="101"):
    return {"conteo": conteo, "codigo": cod, "alm": alm, "raiz": raiz or conteo, "momento": fecha + " " + hora, "fecha": fecha,
            "estado": estado, "dif": dif, "contado": True, "teorico": 100.0, "fisico": 100.0 + dif}


def corre(lineas, ajustes=None):
    filas = Q.cerrar(lineas, {("A", "SEDE"): ajustes or []}, {}, "2026-01-01", "2026-12-31")
    return {f["conteo"]: f for f in filas}, {f["conteo"]: sev for f, sev in Q.para_r12(filas)}


aj = lambda fecha, cant, doc="AJ": {"fecha": fecha, "doc": doc, "cant": cant}   # noqa: E731

print("\n-- Lo que se sabe de antemano --")
f, r12 = corre([lin("C1", "2026-03-02", -10, "Cerrado con Ajuste")])
debe(f["C1"]["estado"] == "SIN CERRAR" and r12 == {"C1": "B"}, "cerrado con ajuste y el ERP no hizo nada: SIN CERRAR, bloqueante")
f, r12 = corre([lin("C1", "2026-03-02", -10, "Cerrado con Ajuste")], [aj("2026-03-04", -10)])
debe(f["C1"]["estado"] == "AJUSTADO" and r12 == {"C1": None}, "ajustado a los 2 dias habiles: nada que decir")
f, r12 = corre([lin("C1", "2026-03-02", -10, "Cerrado con Ajuste")], [aj("2026-03-17", -10)])
debe(f["C1"]["estado"] == "AJUSTADO TARDE" and r12 == {"C1": "A"}, "ajustado a los 11: advertencia")
f, r12 = corre([lin("C1", "2026-03-02", -10, "Cerrado")])
debe(r12 == {}, "si el WMS no lo dio por «cerrado con ajuste», no es de R12")
f, r12 = corre([lin("C1", "2026-03-02", -10, "Cerrado con Ajuste"), lin("C2", "2026-03-10", 0)])
debe(f["C1"]["estado"] == u"RECONTADO Y CUADRÓ" and r12 == {"C1": None}, "otro conteo cuadro despues: la diferencia se cerro sin ajuste, y R12 calla")

# El 001016010004: +5 (y su recuento, cerrado con ajuste), otra recepcion con +6, y un ajuste de +5.
caso = [lin("R1", "2026-08-26", 5, hora="09:04:00"), lin("R1b", "2026-08-26", 5, "Cerrado con Ajuste", raiz="R1", hora="09:07:00"),
        lin("R2", "2026-09-01", 6, hora="11:20:00")]
f, r12 = corre(caso, [aj("2026-09-30", 5, "10102970")])
debe(f["R1b"]["estado"] == "AJUSTADO TARDE" and f["R2"]["estado"] == "AJUSTADO EN PARTE" and f["R2"]["queda"] == 1 and f["R2"]["vigente"],
     "el +5 ajustado tarde; el +6 vigente, ajustado en parte, queda +1")
debe(f["R1b"]["asunto"] == f["R2"]["asunto"] and r12 == {"R1b": "A"}, "es un solo asunto, y R12 dice una sola cosa de el")
f, r12 = corre(caso)
debe(f["R1b"]["estado"] == "RECONTADO, SIGUE" and f["R2"]["estado"] == "SIN CERRAR" and r12 == {"R1b": "B"},
     "sin ajuste: un bloqueante, no dos, aunque se conto dos veces")
debe("lo volvió a contar y salió 6" in f["R1b"]["lectura"], "y dice que la recepcion siguiente lo volvio a ver")

# Diez conteos del mismo residuo no son diez bloqueantes.
diez = [lin("K%d" % i, "2026-03-%02d" % (2 + i), -0.1, "Cerrado con Ajuste") for i in range(10)]
f, r12 = corre(diez)
debe(len(f) == 10 and len(r12) == 1 and r12 == {"K9": "B"}, "diez conteos del mismo −0.1: diez filas, un bloqueante, en el ultimo")
f, r12 = corre(diez, [aj("2026-03-12", -0.1)])
debe(len(r12) == 1 and list(r12.values()) == [None], "y ajustado el ultimo, el asunto entero queda cerrado")
# Ajustado ANTES del conteo siguiente: son dos asuntos.
f, r12 = corre([lin("C1", "2026-03-02", -10, "Cerrado con Ajuste"), lin("C2", "2026-03-10", -5, "Cerrado con Ajuste")], [aj("2026-03-04", -10)])
debe(f["C1"]["asunto"] != f["C2"]["asunto"] and r12 == {"C1": None, "C2": "B"}, "ajustado el −10 antes del segundo conteo: el −5 es otro asunto, y ese si esta abierto")
# El recuento mal tecleado no reabre lo que el ajuste cerro, pero queda dicho.
f, r12 = corre([lin("C1", "2026-03-02", 1.4, "Cerrado con Ajuste"), lin("C2", "2026-03-10", 1.4, hora="10:00:00"),
                lin("C2b", "2026-03-10", 140, "Cerrado con Ajuste", raiz="C2", hora="11:00:00")], [aj("2026-03-11", 1.4, "AJ-14")])
debe(f["C1"]["estado"].startswith("AJUSTADO") and f["C2b"]["estado"] == "SIN CERRAR" and "el ajuste no lo cubre" in f["C2b"]["lectura"] and r12 == {"C2b": "B"},
     "un recuento tecleado +140 por +1.4: el +1.4 sigue ajustado y el +140 es el bloqueante, diciendo que hubo un ajuste que no lo cubre")
debe(Q.red(0.0005) == 0.001 and Q.red(-0.0015) == -0.001 and Q.num(5.0) == "5" and Q.fmt_dif(-0.1) == u"−0.1",
     "los numeros se redondean y se escriben como en el WMS")

print("\n-- El juicio de R12, con y sin plazo para ajustar --")
j = R.juicio_r12
debe(j("B", "SIN CERRAR", 1, 3, False, False) == ("B", "CONTEO SIN REFLEJO EN ERP"), "sin gracia (como siempre): cerrado con ajuste y sin ajustar es critico desde el primer dia")
debe(j("B", "SIN CERRAR", 1, 3, True, False) == ("A", "POR AJUSTAR, EN PLAZO") and j("B", "SIN CERRAR", 3, 3, True, False)[0] == "A",
     "con gracia: dentro de los 3 dias habiles del conteo es observacion, «por ajustar, en plazo»")
debe(j("B", "SIN CERRAR", 4, 3, True, False) == ("B", "CONTEO SIN REFLEJO EN ERP"), "con gracia: al cuarto dia habil sin ajuste, critico")
debe(j("B", "RECONTADO, SIGUE", 1, 3, True, False)[0] == "B" and j("B", "AJUSTADO EN PARTE", 1, 3, True, False)[0] == "B",
     "vuelto a ver o ajustado en parte no tienen gracia: ahi ya paso algo y no alcanzo")
debe(j("B", "SIN CERRAR", 9, 3, True, True) == ("A", "CONTEO SIN REFLEJO EN ERP") and j("B", "SIN CERRAR", 9, 3, False, True)[0] == "A",
     "el residuo sigue siendo observacion, con gracia o sin ella")
debe(j("A", "AJUSTADO TARDE", 9, 3, True, False) == ("A", "AJUSTE TARDÍO") and j("B", "SIN CERRAR", None, 3, True, False)[0] == "B",
     "el ajuste tardio no cambia; sin fecha de conteo no hay gracia")

with B.conexion() as con:
    cur = con.cursor()
    hoy = dt.date.today().isoformat()
    # 07/12/2026: desde el 01/11/2025 eran 401 dias y el reporte del WMS no pasa de 400 (CCIERRE_MAX_DIAS): la ventana es
    # la de los conteos (desde el 01/11/2025) pero nunca mas de 400 dias hacia atras. Las dos mitades usan la misma.
    desde = max(dt.date(2025, 11, 1), dt.date.today() - dt.timedelta(days=400)).isoformat()
    lineas, ajustes, master = R.filas_conteos(cur)
    mias = Q.cerrar(lineas, ajustes, master, desde, hoy)

    print("\n-- Paridad con el modulo del WMS (%d filas aqui) --" % len(mias))
    libro = C.libro_wms(cur)
    lote = [e for e in E._registro()["extracciones"] if e["estado"] == "ok" and e["fuente"] == "instantanea" and e.get("libro_id") == libro][-1]
    origen = Path(lote["origen"])
    if origen.is_dir():
        origen = sorted(origen.glob("wms_instantanea_*.json*"))[-1]
    copia = RAIZ / "data" / "stg" / "wms" / str(lote["extraccion_id"])
    if origen.exists():
        abrir = gzip.open if origen.suffix == ".gz" else open
        with abrir(origen, "rt", encoding="utf-8") as fh:
            hojas = json.load(fh)["hojas"]
    else:
        # 10/11: la carpeta del WMS en Drive solo guarda las ultimas instantaneas; la que la base cargo puede ya no estar.
        # La copia que el cierre extrajo de esa misma instantanea sigue en data/stg/wms/<lote>, hoja por hoja.
        print("  (la instantanea %s ya no esta en la carpeta del WMS: se usa la copia extraida en %s)" % (origen.name, copia.relative_to(RAIZ)))
        hojas = {}
        for n in ("WMS_Conteos_Header", "WMS_Conteos_Detalle"):
            with gzip.open(copia / (n + ".jsonl.gz"), "rt", encoding="utf-8") as fh:
                filas = sorted((json.loads(x) for x in fh), key=lambda r: int(r.get("fila_hoja") or 0))
            hojas[n] = {"filas": [list(r["valores"].values()) for r in filas]}
    debe(lote["generado_en_origen"] == str(cur.execute("SELECT ultimo_modificado FROM ctl.marca_agua WHERE fuente = 'WMS'").fetchone()[0])[:19],
         "la instantanea que se compara es la que la base cargo (%s)" % lote["generado_en_origen"])
    aj_js = [{"Empresa": "", "Master": k[0], "Alm": "101" if k[1] == "SEDE" else k[1], "Fecha": a["fecha"], "Doc": a["doc"], "Clase": "", "Cant": a["cant"]}
             for k, lista in ajustes.items() for a in lista]
    with tempfile.TemporaryDirectory() as tmp:
        ent, sal = Path(tmp) / "entrada.json", Path(tmp) / "salida.json"
        ent.write_text(json.dumps({"H": {n: hojas[n]["filas"] for n in ("WMS_Conteos_Header", "WMS_Conteos_Detalle")},
                                   "ajustes": aj_js, "masters": [{"Art": a, "Master": m} for a, m in master.items()],
                                   "filtros": {"fechaInicio": desde, "fechaFin": hoy}, "hoy": hoy}), encoding="utf-8")
        guion = ("const fs=require('fs');const X=JSON.parse(fs.readFileSync(%s,'utf8'));"
                 # 30/11/2026: desde la Fase 0 (bloques B y C, 26 y 30/11) las funciones internas del WMS terminan en «_»
                 # y el reporte es getReporteConteosCierre_ (la puerta con sesion la pone Controller_Reportes.js).
                 "global.cleanID_=id=>String(id||'').replace(/['\"]/g,'').trim().toUpperCase();"
                 "global.getDbConfig_=()=>({dbDpe:'dbDPE',dbSic:'dbOPT'});global.SCRIPT_TIMEZONE='America/Santo_Domingo';"
                 "global.Utilities={formatDate:()=>X.hoy};"
                 "global.ejecutarConsultaSQL_=sql=>/SELECT ArticuloID AS Art/.test(sql)?X.masters:X.ajustes;"
                 "const hoja=rows=>({getLastRow:()=>rows.length+1,getDataRange:()=>({getValues:()=>[[]].concat(rows)})});"
                 "global.getWmsSheet_=()=>({getSheetByName:n=>X.H[n]?hoja(X.H[n]):null});"
                 "eval(fs.readFileSync(%s,'utf8'));fs.writeFileSync(%s,JSON.stringify(getReporteConteosCierre_(X.filtros).data));"
                 % (json.dumps(str(ent)), json.dumps(str(CONTROLADOR)), json.dumps(str(sal))))
        res = subprocess.run(["node", "-e", guion], capture_output=True, text=True)
        suyas = json.loads(sal.read_text(encoding="utf-8")) if res.returncode == 0 else []
        debe(res.returncode == 0, "node corrio el modulo del WMS" + ("" if res.returncode == 0 else ": " + res.stderr[:300]))
    suyas = [r for r in suyas if str(r["05_ALM"]) in ALCANCE]
    llave = lambda c, a, k: (c, str(a), k)   # noqa: E731
    mio = {llave(f["conteo"], f["alm"], f["codigo"]): f for f in mias}
    suyo = {llave(r["02_CONTEO"], r["05_ALM"], r["06_CODIGO"]): r for r in suyas}
    debe(len(mio) == len(mias) and len(suyo) == len(suyas), "una fila por conteo, almacen y codigo en los dos lados")
    debe(set(mio) == set(suyo), "las mismas filas: %d aqui, %d en el WMS (%d solo aqui, %d solo alla)"
         % (len(mio), len(suyo), len(set(mio) - set(suyo)), len(set(suyo) - set(mio))))
    campos = (("estado", "13_CIERRE_DIF"), ("cerro_fecha", "15_CERRO_FECHA"), ("dias", "16_DIAS"), ("queda", "24_QUEDA"),
              ("dif", "11_DIFERENCIA"), ("trayectoria", "21_TRAYECTORIA"), ("cerro_con", "14_CERRO_CON"), ("lectura", "18_LECTURA"))
    # La base guarda la diferencia con cuatro decimales y la hoja con el float
    # entero: -0.0875 justo redondea a -0.087 aqui y a -0.088 alla. Es la misma
    # cifra; esas filas se cuentan aparte y no se les compara el texto.
    redondeo = {k for k in set(mio) & set(suyo) if 0.0005 < abs(mio[k]["dif"] - float(suyo[k]["11_DIFERENCIA"])) <= 0.0011}
    debe(len(redondeo) <= 5, "%d filas difieren en una milesima por el redondeo del medio (-0.0875)" % len(redondeo))
    for aqui, alla in campos:
        dist = []
        for k in (set(mio) & set(suyo)) - (redondeo if aqui in ("dif", "trayectoria", "lectura") else set()):
            a, b = mio[k][aqui], suyo[k][alla]
            if aqui == "lectura":
                b = b.replace(" Ojo: el fisico tecleado no es creible frente al teorico.", "")
            if (abs(float(a) - float(b)) > 0.0005) if isinstance(a, float) and b != "" else (a != b):
                dist.append((k, a, b))
        for k, a, b in dist[:3]:
            print("     difiere %s en %s: aqui «%s», WMS «%s»" % (k, aqui, str(a)[:110], str(b)[:110]))
        debe(not dist, "%s: igual en las %d filas" % (aqui, len(set(mio) & set(suyo))) if not dist else "%s: %d filas distintas" % (aqui, len(dist)))
    vig_mio = {k for k, f in mio.items() if f["vigente"]}
    vig_suyo = {k for k, r in suyo.items() if r["25_VIGENTE"]}
    debe(vig_mio == vig_suyo, "la medicion vigente es la misma (%d)" % len(vig_mio))

    print("\n-- Lo que R12 dejo en la base --")
    veredictos = Q.para_r12(Q.cerrar(lineas, ajustes, master, "2000-01-01", hoy))
    # Un «sin cerrar» de menos de una unidad y de RD$ 500 es residuo: observacion, no critico (05/10/2026).
    residuo = R.residuo_fn(cur)
    abiertos = {(f["conteo"], f["codigo"]): ("A" if sev == "B" and residuo(f["dif"], f["codigo"]) else sev) for f, sev in veredictos if sev}
    print("     asuntos «cerrados con ajuste»: %d · a tiempo %d · tarde %d · sin cerrar %d"
          % (len(veredictos), sum(1 for _, s in veredictos if s is None), sum(1 for _, s in veredictos if s == "A"),
             sum(1 for _, s in veredictos if s == "B")))
    en_base = {(R._txt(r[0]), R._txt(r[1])): R._txt(r[2]) for r in cur.execute(
        """SELECT conteo_wms, articulo_id, severidad_actual FROM aud.hallazgo
           WHERE regla_id = 'R12' AND articulo_id IS NOT NULL AND estado IN ('Abierta', 'Reabierta')""").fetchall()}
    debe(en_base == abiertos, "un hallazgo abierto por asunto sin cerrar o cerrado tarde, con su severidad (%d)" % len(en_base))
    # Un conteo abierto hoy esta en su plazo (conteo.dias_abierto): no es observacion todavia.
    de_hoy = cur.execute("""SELECT COUNT(*) FROM aud.hallazgo h JOIN mod.fct_conteo_wms k ON k.conteo_id = h.conteo_wms AND k.es_vigente = 1
                            WHERE h.regla_id = 'R12' AND h.articulo_id IS NULL AND h.estado IN ('Abierta', 'Reabierta')
                              AND k.en_curso = 1 AND CAST(k.momento AS date) = CAST(GETDATE() AS date)""").fetchone()[0]
    debe(de_hoy == 0, "ningun conteo abierto hoy figura como observacion: esta en su plazo de un dia habil")
    dh = R._dias_habiles_fn(cur)
    debe(dh("2026-10-05", "2026-10-05") == 0 and dh("2026-10-05", "2026-10-06") == 1 and dh("2026-10-02", "2026-10-05") == 1,
         "abierto el lunes, el martes ya lleva un dia habil; abierto el viernes, el lunes tambien")
    por_producto = {}
    for f, sev in veredictos:
        if sev == "B":
            por_producto[(f["codigo"], f["alm"])] = por_producto.get((f["codigo"], f["alm"]), 0) + 1
    debe(all(v == 1 for v in por_producto.values()), "ningun producto tiene dos bloqueantes de R12 a la vez en el mismo almacen")
    lb = cur.execute("SELECT heredados FROM aud.linea_base WHERE regla_id = 'R12'").fetchone()
    debe(lb is not None and lb[0] == cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE regla_id = 'R12' AND es_heredado = 1").fetchone()[0],
         "R12: linea base con %s heredados" % (lb[0] if lb else "?"))

print("\n=== CONTEOS EN LA BASE: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
