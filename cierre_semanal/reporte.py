# -*- coding: utf-8 -*-
"""
reporte.py - El reporte gerencial del dia, en PDF.

Desde el 06/10/2026 el bot no manda el pulso de cada media hora: lo del dia
llega al final del dia en PDF. Ese mismo dia la persona que opera separo los
reportes: el operativo (operativo.py) no lleva montos, y el dinero va solo en
los gerenciales, en tres versiones: este, el del dia; el semanal, con
comparaciones y proyecciones (direccion.py); y el del mes (mensual.py).

Mide solo lo del dia (pedido el 06/10/2026, igual que el operativo): la
perdida de hoy (faltantes que un conteo midio por primera vez y ajustes de
salida sin justificar, como la semana: los dias suman la perdida de la
semana), lo nuevo a vigilar, lo que se resolvio y los ajustes manuales de hoy.
Lo acumulado (perdida abierta y su cambio desde ayer, a vigilar, lo que espera
una decision, las acciones criticas y si la semana cierra) va aparte, al final;
el detalle de lo abierto va en el gerencial de la semana.

    python reporte.py              arma el PDF de hoy en data/cierre/gerencial_AAAA-MM-DD.pdf
    python reporte.py --html       deja tambien el HTML al lado, para mirarlo en el navegador

QUE ES UNA ACCION

    Lo que una persona hace para cerrar uno o varios casos: registrar una
    recepcion, ajustar un conteo, cerrar un envio. Los siete productos de un
    mismo conteo son una accion; cada entrada de compra, otra. Se agrupa por
    regla y documento (o conteo); sin documento, cada caso es su propia accion.
    Solo cuentan los casos criticos que cuentan para el cierre: lo que espera
    una politica va aparte.

EL AREA

    El area de cada caso es la de sus hallazgos (la de aud.regla), con el
    nombre que le da el Centro de mando (mando.area_de). Desde el 02/12/2026
    (direccion: «una sola lista de areas para todo. Que el PDF la lea de donde
    la lee el Centro de mando, no de una lista propia»). Hasta ese dia el PDF
    llevaba su propia lista, una propuesta del 06/10/2026 nunca confirmada.

EL PDF LO IMPRIME EDGE

    El HTML se imprime con Microsoft Edge sin ventana (--print-to-pdf) y con
    fuentes de Windows (Bahnschrift y Segoe UI): no depende de internet. El
    PDF y el HTML van a data/, que no se versiona: traen nombres de productos.
"""
import argparse
import datetime as dt
import html
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))
import base as B       # noqa: E402
import dinero as D     # noqa: E402
import notificar as N  # noqa: E402
import pulso as P      # noqa: E402
import mando as M      # noqa: E402

SALIDA = RAIZ / "data" / "cierre"
EDGE = (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
TOP = 6                   # renglones de cada tabla del dia: la pagina se lee en treinta segundos
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
LETRA = ("L", "M", "X", "J", "V")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
RESUELTOS = "('Desaparecida', 'Cerrada', 'Justificada')"
# A quien le toca: el area de sus hallazgos, como en el Centro de mando (ver «EL AREA» arriba). Ya no hay lista propia.
# Lo que paso, dicho como lo dice la operacion.
QUE = {("R04", "SIN REGISTRO WMS"): "Compra sin recibir en el WMS",
       ("R04", "CANCELADA CON ENTRADA ERP"): "Recepción cancelada; la compra sí entró al ERP",
       ("R04", "SIN ENTRADA ERP"): "Recepción del WMS sin entrada en el ERP",
       ("R04", "DIFERENCIA"): "Lo recibido no es lo que entró al ERP",
       ("R12", "CONTEO SIN REFLEJO EN ERP"): "Conteo cerrado con ajuste, sin ajustar en el ERP",
       ("R13", "EXISTENCIA DESCUADRADA"): "Existencia del ERP distinta a su kardex",
       ("R05", "ENVÍO ABIERTO"): "Envío abierto con tránsito descontado",
       ("R05", "ENVÍO CERRADO SIN REVERSO"): "Envío cerrado sin reversar el tránsito",
       ("R06", "SIN FACTURA"): "Mercancía despachada sin factura",
       ("R06", "FACTURADO DE MENOS"): "Despachado más de lo facturado",
       ("R06", "FACTURADO DE MÁS"): "Facturado más de lo despachado",
       ("R08", ""): "Saldo negativo", ("R09", ""): "Fracción en un artículo que no se fracciona",
       ("R01", "TRANSACCIÓN ABIERTA"): "Documento del ERP abierto sin mover el kardex",
       ("R11", "PROVISIONAL SIN REVERSAR"): "Entrada provisional sin reversar",
       ("R11", "PRÉSTAMO SIN SALDAR"): "Préstamo sin saldar",
       ("R15", "REABRE SEMANA"): "Registro con fecha de una semana ya cerrada",
       ("R02", "SIN RECIBIR"): "Traslado sin recibir", ("R03", "SIN RECIBIR"): "Traslado entre empresas sin recibir",
       ("R04", "PENDIENTE DE COMPRAS"): "Recepción del WMS esperando la entrada de Compras",
       ("R04", "SIN CONFIRMAR EN WMS"): "Recepción sin confirmar por Logística",
       ("R07", "SIN REINGRESO"): "Devolución sin reingreso al inventario",
       ("R12", "CONTEO ABIERTO"): "Conteo abierto pasado su plazo"}


# ── Los numeros ─────────────────────────────────────────────────────────────

def _clave_accion(h):
    doc = h.get("documento") or h.get("conteo")
    return (h["regla"], doc or h["codigo"])


def acciones(casos, hoy):
    """Los casos criticos, juntados por accion y de mayor a menor dinero. Funcion pura."""
    por = {}
    for c in casos:
        por.setdefault(_clave_accion(c["hs"][0]), []).append(c)
    out = []
    for (regla, _), cs in por.items():
        hs = [h for c in cs for h in c["hs"]]
        h = cs[0]["hs"][0]
        out.append({"regla": regla, "tipo": (h.get("tipo") or "").strip(), "almacen": h.get("almacen"), "rd": sum(c["rd"] for c in cs),
                    # El area, como la decide mando.py: la de los hallazgos del caso (la menor, si hubiera dos).
                    "area": M.area_de(min((x["area"] for x in hs if x.get("area")), default="")),
                    "naturaleza": h.get("naturaleza") or D.OTRO, "critica": any(c["sev"] == "B" for c in cs),
                    "casos": len(cs), "horas": max(float(c["horas"] or 0) for c in cs), "nivel": max(int(c["nivel"] or 0) for c in cs),
                    "doc": P._doc(h), "tercero": next((x["tercero"] for x in hs if x.get("tercero")), ""),
                    "producto": h.get("producto") or "", "productos": len({x["articulo"] for x in hs if x.get("articulo")}) or len(hs),
                    "nueva": all(x.get("detectado") and x["detectado"].date() == hoy for x in hs)})
    # De mayor a menor monto: una perdida de RD$ 4 no va antes que una compra de RD$ 250k sin registrar. La marca dice cual es cual.
    return sorted(out, key=lambda a: (-a["rd"], a["naturaleza"] != D.PERDIDA, a["doc"]))


def que(a):
    return QUE.get((a["regla"], a["tipo"])) or QUE.get((a["regla"], "")) or P._tipo(a["tipo"]) or P.TEMA.get(a["regla"], a["regla"])


def detalle(a):
    partes = [a["doc"]] if a["doc"] else []
    if a["tercero"]:
        partes.append(a["tercero"][:30].strip())
    partes.append("%d productos" % a["productos"] if a["productos"] > 1 else a["producto"][:42].strip())
    return " · ".join(p for p in partes if p)


def antiguedad(horas):
    d = int(float(horas or 0) // 24)
    return "menos de 1 día" if d == 0 else "1 día" if d == 1 else "%d días" % d


def _ultimo_valor(cur, dia):
    """La perdida abierta con que termino un dia (la ultima vuelta que llego a n8n). Antes del 06/10/2026 no hay."""
    r = cur.execute("""SELECT TOP 1 rd_perdida FROM aud.pulso WHERE enviado = 1 AND rd_perdida IS NOT NULL AND ts >= ? AND ts < ?
                       ORDER BY ts DESC""", dt.datetime.combine(dia, dt.time()), dt.datetime.combine(dia + dt.timedelta(days=1), dt.time())).fetchone()
    return float(r[0]) if r else None


def _resueltas_hoy(cur, hoy):
    """(acciones, dinero) de lo critico que dejo de estar abierto hoy."""
    filas = cur.execute("""
        SELECT h.regla_id, COALESCE(NULLIF(h.documento_erp, ''), NULLIF(h.conteo_wms, ''), h.codigo_citable), SUM(ABS(ISNULL(h.rd_impacto, 0)))
        FROM aud.hallazgo h
        WHERE h.es_heredado = 0 AND h.severidad_actual = 'B' AND h.aislado_por IS NULL AND h.estado IN %s
          AND EXISTS (SELECT 1 FROM aud.hallazgo_evento e WHERE e.hallazgo_id = h.hallazgo_id AND e.ts >= ? AND e.estado_despues IN %s)
        GROUP BY h.regla_id, COALESCE(NULLIF(h.documento_erp, ''), NULLIF(h.conteo_wms, ''), h.codigo_citable)""" % (RESUELTOS, RESUELTOS),
                        dt.datetime.combine(hoy, dt.time())).fetchall()
    return len(filas), sum(float(r[2] or 0) for r in filas)


COMO = {"Desaparecida": "Dejó de verse", "Cerrada": "Cerrado", "Justificada": "Justificado"}


def del_dia(cur, hoy, hs):
    """
    Lo del dia en dinero. El 06/10/2026 la persona que opera pidio que el
    gerencial del dia, como el operativo, mida solo lo del dia; lo acumulado va
    aparte. La perdida de hoy se cuenta como la de la semana (dinero.py):
    faltantes que un conteo midio por primera vez hoy y ajustes negativos sin
    justificar de hoy; asi los dias de una semana suman la perdida de la semana.
    Lo nuevo a vigilar son los casos que nacieron hoy y siguen abiertos (hs ya
    trae su naturaleza); lo resuelto, los que hoy pasaron a desaparecida,
    cerrada o justificada. El lunes, «hoy» empieza el sabado. No escribe.
    """
    desde = P.dia_operativo(cur, hoy - dt.timedelta(days=1)) + dt.timedelta(days=1)
    inicio = dt.datetime.combine(desde, dt.time())
    nombres = {P._s(r[0]): P._s(r[1]) for r in cur.execute("SELECT articulo_id, nombre FROM mod.dim_articulo WHERE es_vigente = 1").fetchall()}
    falt, docs_de_conteo = D.faltantes(cur, hoy)
    nuevos = sorted((x for x in falt if desde <= x["desde"] <= hoy), key=lambda x: -x["rd"])
    remedidos = sorted((x for x in falt if x["desde"] < desde and desde <= x["ultima"] <= hoy), key=lambda x: -x["rd"])
    for x in nuevos + remedidos:
        x["nombre"] = nombres.get(x["codigo"], x["codigo"])
    ajs = [a for a in D.ajustes(cur, desde, docs_de_conteo) if desde <= a["fecha"] <= hoy]
    sin_just = sorted((a for a in ajs if a["sin_justificar"] > 0), key=lambda a: -a["sin_justificar"])
    # Lo que nacio hoy y sigue abierto.
    casos_nuevos = P.lista_casos([h for h in hs if h.get("detectado") and h["detectado"] >= inicio])
    vig = [c for c in casos_nuevos if not c["espera"] and c["hs"][0]["naturaleza"] == D.VIGILAR]
    esp = [c for c in casos_nuevos if c["espera"]]
    otros = [c for c in casos_nuevos if not c["espera"] and c["hs"][0]["naturaleza"] == D.OTRO]
    # Lo que hoy paso a desaparecida, cerrada o justificada, y sigue asi; agrupado como las acciones.
    filas = cur.execute("""
        SELECT h.regla_id, h.tipo, h.diferencia, h.documento_erp, h.conteo_wms, h.almacen_id, ABS(ISNULL(h.rd_impacto, 0)), h.estado,
               h.articulo_id, h.tercero, h.codigo_citable
        FROM aud.hallazgo h
        WHERE h.es_heredado = 0 AND h.estado IN %s
          AND EXISTS (SELECT 1 FROM aud.hallazgo_evento e WHERE e.hallazgo_id = h.hallazgo_id AND e.ts >= ? AND e.estado_despues IN %s)"""
                        % (RESUELTOS, RESUELTOS), inicio).fetchall()
    salidas = D.documentos_de_salida(cur, {P._s(r[3]) for r in filas if P._s(r[0]) == "R10"})
    res = {}
    for r in filas:
        h = {"regla": P._s(r[0]), "tipo": P._s(r[1]), "diferencia": r[2], "documento": P._s(r[3])}
        doc = h["documento"] or P._s(r[4])
        g = res.setdefault((h["regla"], doc or P._s(r[10])), {"regla": h["regla"], "tipo": h["tipo"], "doc": doc, "almacen": r[5], "rd": 0.0,
                                                              "como": COMO.get(P._s(r[7]), P._s(r[7])), "naturaleza": D.naturaleza(h, salidas),
                                                              "casos": 0, "tercero": P._s(r[9]), "productos": []})
        g["rd"] += float(r[6] or 0)
        g["casos"] += 1
        if r[8] and P._s(r[8]) not in g["productos"]:
            g["productos"].append(P._s(r[8]))
    resueltos = sorted(res.values(), key=lambda x: -x["rd"])
    for g in resueltos:
        g["nombres"] = [nombres.get(a, a) for a in g["productos"]]
    return {"desde": desde, "faltantes": nuevos, "remedidos": remedidos, "ajustes": ajs, "sin_justificar": sin_just,
            "perdida": sum(x["rd"] for x in nuevos) + sum(a["sin_justificar"] for a in sin_just),
            "vigilar": acciones(vig, hoy) if vig else [], "vigilar_rd": sum(c["rd"] for c in vig), "vigilar_n": len(vig),
            "espera": esp, "espera_rd": sum(c["rd"] for c in esp), "otros": otros,
            "resueltos": resueltos, "resuelto_rd": sum(x["rd"] for x in resueltos), "resuelto_n": sum(x["casos"] for x in resueltos),
            "ajustes_rd": sum(a["rd"] for a in ajs)}


def datos(cur, ahora):
    """Todo lo que la primera pagina dice, leido de la base de una vez. No escribe."""
    base = P.contexto(cur, ahora, dia=True)
    hoy = base["dia_op"]
    hs = base["abiertos"]
    # Que es perdida y que hay que vigilar (dinero.py, 06/10/2026).
    salidas = D.documentos_de_salida(cur, {h["documento"] for h in hs if h["regla"] == "R10"})
    dif = {r[0]: r[1] for r in cur.execute("""SELECT hallazgo_id, diferencia FROM aud.hallazgo
                                              WHERE es_heredado = 0 AND estado IN ('Abierta', 'Reabierta', 'En investigacion')""").fetchall()}
    for h in hs:
        if "diferencia" not in h:
            h["diferencia"] = dif.get(h["hallazgo_id"])
        h["naturaleza"] = D.naturaleza(h, salidas)
    todos = [c for c in P.lista_casos(hs) if not c["espera"]]
    criticos = [c for c in todos if c["sev"] == "B"]
    perdida = [c for c in todos if c["hs"][0]["naturaleza"] == D.PERDIDA]
    vigilar = [c for c in todos if c["hs"][0]["naturaleza"] == D.VIGILAR]
    # Lo que hay que resolver: toda la perdida (critica u observacion) y lo critico que hay que vigilar.
    acc = acciones(perdida + [c for c in criticos if c["hs"][0]["naturaleza"] == D.VIGILAR], hoy)
    total = sum(a["rd"] for a in acc)
    top = acc[:TOP]
    vig_tipo = {}
    for c in vigilar:
        h = c["hs"][0]
        g = vig_tipo.setdefault(que({"regla": h["regla"], "tipo": (h.get("tipo") or "").strip()}), [0, 0.0])
        g[0] += 1
        g[1] += c["rd"]
    lunes = hoy - dt.timedelta(days=hoy.weekday())
    semana = []
    for i in range(5):
        d = lunes + dt.timedelta(days=i)
        semana.append((d, total if d == hoy else (_ultimo_valor(cur, d) if d < hoy else None)))
    ayer = P.dia_operativo(cur, hoy - dt.timedelta(days=1))
    por_area, por_alm = {}, []
    for a in acc:
        g = por_area.setdefault(a.get("area") or M.SIN_AREA, [0, 0.0])
        g[0] += 1
        g[1] += a["rd"]
    for f in base["filtros"]:
        if f["alms"]:
            del_alm = [a for a in acc if a["almacen"] in f["alms"]]
            por_alm.append((f["corto"], len(del_alm), sum(a["rd"] for a in del_alm)))
    n_esp, rd_esp = P.en_espera(hs)
    espera = {}
    for c in P.lista_casos(hs):
        if c["espera"]:
            g = espera.setdefault(c["hs"][0].get("aislado_nombre") or "Sin nombre", [0, 0.0])
            g[0] += 1
            g[1] += c["rd"]
    nuevas = [a for a in acc if a["nueva"]]
    erp_ts, wms_ts = P.edades(cur)
    lunes_s, viernes_s = lunes, lunes + dt.timedelta(days=4)
    return {"dia": del_dia(cur, hoy, hs), "ahora": ahora, "hoy": hoy, "estado": base["semana"]["estado"], "casos": len(criticos), "observaciones": P.casos(hs)[1],
            "acciones": acc, "top": top, "total": total, "top_pct": (sum(a["rd"] for a in top) / total * 100) if total else 0,
            "perdida": (len(perdida), sum(c["rd"] for c in perdida)), "vigilar": (len(vigilar), sum(c["rd"] for c in vigilar)),
            "vig_tipo": sorted(vig_tipo.items(), key=lambda kv: -kv[1][1]), "acciones_criticas": len(acciones(criticos, hoy)),
            "ayer": _ultimo_valor(cur, ayer), "ayer_dia": ayer, "semana": semana,
            "vencidas": [a for a in acc if a["nivel"] >= 2], "por_area": sorted(por_area.items(), key=lambda kv: -kv[1][1]), "por_alm": por_alm,
            "espera": (n_esp, rd_esp, sorted(espera.items(), key=lambda kv: -kv[1][1])), "nuevas": (len(nuevas), sum(a["rd"] for a in nuevas)),
            "resueltas": _resueltas_hoy(cur, hoy), "erp_ts": erp_ts, "wms_ts": wms_ts,
            # 25/11/2026: a que costo va la perdida (el pie) y, la primera vez despues del cambio, la linea que lo avisa.
            "como_se_valora": D.como_se_valora(cur), "aviso_valor": base.get("nota"),
            "semana_txt": "Semana del %d al %d de %s" % (lunes_s.day, viernes_s.day, MESES[viernes_s.month - 1]) if lunes_s.month == viernes_s.month
            else "Semana del %d de %s al %d de %s" % (lunes_s.day, MESES[lunes_s.month - 1], viernes_s.day, MESES[viernes_s.month - 1])}


# ── Como se escribe ─────────────────────────────────────────────────────────

def e(s):
    return html.escape("" if s is None else str(s))


def rd(x):
    return "RD$ " + N._n(round(x or 0))


def rd_corto(x):
    x = float(x or 0)
    if x >= 1e6:
        return "RD$ %.2f M" % (x / 1e6)
    if x >= 1e3:
        return "RD$ %dk" % round(x / 1e3)
    return rd(x)


def _cifra(x):
    """1.94 M, 651k: para las barras."""
    x = float(x or 0)
    return "%.2f M" % (x / 1e6) if x >= 1e6 else "%dk" % round(x / 1e3) if x >= 1e3 else N._n(round(x))


def _fecha_larga(d):
    return "%s %d de %s de %d" % (DIAS[d.weekday()].capitalize(), d.day, MESES[d.month - 1], d.year)


def _hora(t, hoy):
    if not t:
        return "sin dato"
    return t.strftime("%H:%M") if t.date() == hoy else t.strftime("%d/%m %H:%M")


ESTADO = {"No cerrada": ("NO CIERRA", "rojo"), "Con excepciones": ("CIERRA CON EXCEPCIONES", "ambar"), "Limpio": ("CIERRA LIMPIA", "verde")}

CSS = """
/* Una pagina carta de reporte operativo: la conclusion arriba, la lista de acciones al centro,
   el contexto abajo. Rojo, ambar y verde solo para estado; el azul pizarra es para los datos. */
:root {
  --tinta: #17212b; --suave: #5b6876; --tenue: #8a96a3; --linea: #d8dee4; --panel: #f3f5f7;
  --dato: #2f4a63; --dato-claro: #c9d5e0; --rojo: #b23a2e; --rojo-fondo: #f8e6e3;
  --ambar: #a86a0c; --ambar-fondo: #f8eedb; --verde: #1d7a46; --verde-fondo: #e2f2e8;
  --f-titulo: "Bahnschrift", "Segoe UI", Arial, sans-serif;
  --f-texto: "Segoe UI", Arial, sans-serif;
}
@page { size: Letter; margin: 11mm 12mm 11mm; }
/* En pantalla, la misma hoja: para mirarla en el navegador antes de imprimir. */
@media screen { body { width: 215.9mm; min-height: 279.4mm; padding: 11mm 12mm; margin: 0 auto; } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; color: var(--tinta); background: #fff; font-family: var(--f-texto); font-size: 8.6pt; line-height: 1.35; }
.num { font-family: var(--f-titulo); font-variant-numeric: tabular-nums; }
.pagina { display: grid; gap: 3.6mm; }

header { display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 1.6pt solid var(--tinta); padding-bottom: 2.4mm; }
.ceja { font-family: var(--f-titulo); font-size: 7.6pt; letter-spacing: .14em; text-transform: uppercase; color: var(--suave); margin: 0 0 1mm; }
h1 { font-family: var(--f-titulo); font-weight: 600; font-size: 19pt; line-height: 1.05; margin: 0; letter-spacing: -.01em; }
.sub { color: var(--suave); margin-top: 1mm; }
.corte { text-align: right; color: var(--suave); font-size: 8pt; }
.corte b { display: block; font-family: var(--f-titulo); font-size: 12pt; color: var(--tinta); font-weight: 600; }

.veredicto { display: grid; grid-template-columns: 48mm 1fr; border-radius: 2mm; overflow: hidden; }
.veredicto .sello { display: flex; align-items: center; justify-content: center; text-align: center; padding: 3.2mm 3mm;
  font-family: var(--f-titulo); font-weight: 700; font-size: 15pt; letter-spacing: .04em; color: #fff; }
.veredicto .texto { padding: 3mm 4mm; font-size: 10pt; line-height: 1.4; }
.veredicto .texto small { display: block; color: var(--suave); font-size: 8pt; margin-top: .8mm; }
.rojo .sello { background: var(--rojo); } .rojo .texto { background: var(--rojo-fondo); }
.ambar .sello { background: var(--ambar); } .ambar .texto { background: var(--ambar-fondo); }
.verde .sello { background: var(--verde); } .verde .texto { background: var(--verde-fondo); }

.cifras { display: grid; grid-template-columns: 1.25fr 1fr 1fr 1.25fr; border: .8pt solid var(--linea); border-radius: 2mm; }
.cifra { padding: 2.6mm 3.4mm; border-left: .8pt solid var(--linea); }
.cifra:first-child { border-left: 0; }
.cifra .rotulo { font-size: 7.4pt; color: var(--suave); text-transform: uppercase; letter-spacing: .08em; font-family: var(--f-titulo); }
.cifra .valor { font-family: var(--f-titulo); font-weight: 600; font-size: 18pt; line-height: 1.15; margin-top: .6mm; }
.cifra .nota { font-size: 7.8pt; color: var(--suave); }
.sube { color: var(--rojo); font-weight: 600; } .baja { color: var(--verde); font-weight: 600; }
.cifra.aparte .valor { color: var(--suave); }

h2 { font-family: var(--f-titulo); font-weight: 600; font-size: 10.5pt; margin: 0 0 1.6mm; letter-spacing: .01em; }
h2 span { color: var(--suave); font-weight: 400; }
table { width: 100%; border-collapse: collapse; }
th { font-family: var(--f-titulo); font-weight: 400; font-size: 7.2pt; text-transform: uppercase; letter-spacing: .08em; color: var(--suave);
  text-align: left; padding: 0 1.6mm 1.2mm; border-bottom: .8pt solid var(--tinta); white-space: nowrap; }
td { padding: 1.15mm 1.6mm; border-bottom: .6pt solid var(--linea); vertical-align: middle; }
tr:last-child td { border-bottom: 0; }
td.n { font-family: var(--f-titulo); color: var(--suave); width: 5mm; }
td.accion b { font-weight: 600; display: block; }
td.accion i { font-style: normal; color: var(--suave); font-size: 7.8pt; display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 92mm; }
td.alm, td.area { white-space: nowrap; }
td.edad { white-space: nowrap; }
.tipo { display: inline-block; font-family: var(--f-titulo); font-size: 6.6pt; font-weight: 600; letter-spacing: .06em; text-transform: uppercase;
  padding: .2mm 1.3mm; border-radius: 1mm; margin-right: 1.6mm; vertical-align: .3mm; }
.tipo.perdida { background: var(--rojo-fondo); color: var(--rojo); }
.tipo.vigilar { background: var(--ambar-fondo); color: var(--ambar); }
.valor.perdida { color: var(--rojo); }
.pista.roja div { background: var(--rojo); }
.gris { color: var(--suave); }
.etiqueta { display: inline-block; font-size: 6.8pt; padding: .2mm 1.4mm; border-radius: 1mm; margin-left: 1mm; font-weight: 600; }
.etiqueta.v48 { background: var(--ambar-fondo); color: var(--ambar); }
.etiqueta.v72 { background: var(--rojo-fondo); color: var(--rojo); }
.etiqueta.hoy { background: var(--panel); color: var(--suave); }
td.dinero { width: 40mm; text-align: right; }
td.dinero .monto { font-family: var(--f-titulo); font-variant-numeric: tabular-nums; font-size: 9.4pt; font-weight: 600; }
.pista { height: 1.6mm; background: var(--panel); border-radius: .8mm; margin-top: .8mm; overflow: hidden; }
.pista div { height: 100%; background: var(--dato); border-radius: .8mm; }

.tres { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 5mm; }
.barras { display: grid; gap: 2.1mm; }
.barra { display: grid; grid-template-columns: 1fr auto; align-items: baseline; column-gap: 2mm; }
.barra .que { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.barra .que small { color: var(--suave); font-size: 7.6pt; }
.barra .val { text-align: right; font-family: var(--f-titulo); font-variant-numeric: tabular-nums; font-weight: 600; }
.barra .pista { grid-column: 1 / -1; margin-top: .5mm; }
.dias { display: grid; grid-template-columns: repeat(5, 1fr); gap: 2mm; align-items: end; height: 22mm; }
.dia { display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; }
.dia .v { font-family: var(--f-titulo); font-size: 7.4pt; color: var(--suave); margin-bottom: .6mm; }
.dia .col { width: 70%; background: var(--dato-claro); border-radius: .8mm .8mm 0 0; }
.dia.hoy .col { background: var(--dato); }
.dia.hoy .v { color: var(--tinta); font-weight: 600; }
.dia.falta .col { background: none; border: .6pt dashed var(--linea); border-bottom: 0; height: 4mm; }
.dia .l { font-family: var(--f-titulo); font-size: 7.6pt; color: var(--suave); border-top: .8pt solid var(--tinta); width: 100%; text-align: center; padding-top: .6mm; }

.pie2 { display: grid; grid-template-columns: 1fr 1.35fr; gap: 5mm; }
.caja { background: var(--panel); border-radius: 2mm; padding: 2.6mm 3.4mm; }
.caja p { margin: .6mm 0 0; }
.caja .grande { font-family: var(--f-titulo); font-size: 11pt; font-weight: 600; }
.caja ul { margin: 1mm 0 0; padding-left: 4mm; }
.caja li { margin: .3mm 0; }
.caja .gris { color: var(--suave); font-size: 7.8pt; }

footer { display: flex; justify-content: space-between; gap: 6mm; border-top: .8pt solid var(--linea); padding-top: 1.8mm; font-size: 7.2pt; color: var(--tenue); }
footer span:last-child { white-space: nowrap; }
"""


def _barras(filas, maximo):
    """[(rotulo, detalle, valor)] como barras horizontales."""
    out = []
    for rotulo, sub, valor in filas:
        ancho = 0 if not maximo else max(2, round(valor / maximo * 100))
        out.append('<div class="barra"><div class="que">%s <small>· %s</small></div><div class="val">%s</div>'
                   '<div class="pista"><div style="width:%d%%"></div></div></div>' % (e(rotulo), e(sub), e(_cifra(valor)), ancho))
    return '<div class="barras">%s</div>' % "".join(out)


CSS_DIA = """
/* La pagina del dia (06/10/2026): lo del dia arriba, lo acumulado aparte al final. */
.pagina { grid-template-columns: minmax(0, 1fr); }
table.del-dia td { padding: .75mm 1.6mm; }
table.del-dia td.accion b { font-size: 8.4pt; }
table.del-dia td.accion i { max-width: none; font-size: 7.4pt; line-height: 1.25; }
table.del-dia td.dinero .monto { font-size: 8.8pt; }
table.del-dia td.d { text-align: right; font-family: var(--f-titulo); font-variant-numeric: tabular-nums; white-space: nowrap; }
table.del-dia td.dinero { width: 1%; white-space: nowrap; }
table.del-dia td.como { white-space: nowrap; color: var(--suave); }
.bloque { break-inside: avoid; display: grid; gap: 1.2mm; }
.bloque p.bien { margin: 0; color: var(--suave); }
.bloque p.mas { margin: 0; color: var(--suave); font-size: 7.8pt; }
.dos-g { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 3mm 6mm; align-items: start; }
.dos-g h2 span { display: block; font-size: 8pt; }
table.del-dia td.accion { max-width: 0; width: 100%; }
table.del-dia td.accion b, table.del-dia td.accion i { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.acum-g { break-inside: avoid; border: .8pt solid var(--linea); border-radius: 2mm; padding: 2.6mm 3.2mm; display: grid; gap: 1.8mm; }
.acum-g h2 { margin: 0; }
.cinco { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 3mm; }
.cinco .rotulo { font-size: 7pt; color: var(--suave); text-transform: uppercase; letter-spacing: .07em; font-family: var(--f-titulo); }
.cinco .valor { font-family: var(--f-titulo); font-weight: 600; font-size: 12.5pt; line-height: 1.2; margin-top: .4mm; }
.cinco .nota { font-size: 7.4pt; color: var(--suave); }
/* 25/11/2026: la linea que avisa de un cambio en como se valora (sale una vez). Azul de dato: no es un estado. */
p.cambio { margin: 0; padding: 1.4mm 3mm; border-left: 1.2mm solid var(--dato); background: #eef2f6; font-size: 8.4pt; line-height: 1.35; }
"""


def _tabla(columnas, filas):
    cab = "".join('<th%s>%s</th>' % (' style="text-align:right"' if c.endswith("·d") else "", e(c.replace("·d", ""))) for c in columnas)
    return '<table class="del-dia"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (cab, "".join(filas))


def _bloque(titulo, sub, cuerpo, notas=()):
    pie = "".join('<p class="mas">%s</p>' % n for n in notas if n)
    return '<section class="bloque"><h2>%s <span>· %s</span></h2>%s%s</section>' % (e(titulo), e(sub), cuerpo, pie)


def _corto_producto(nombre, n=46):
    nombre = (nombre or "").strip()
    return nombre if len(nombre) <= n else nombre[:n - 1].rstrip() + "…"


def portada(d, top=TOP, top_perdida=None):
    """
    La pagina del gerencial del dia: lo del dia en dinero y, aparte, lo acumulado.
    top: renglones de cada tabla del dia. Lo que no entra lo dice el «… y N más» de su tabla. portada_que_cabe() lo baja
    hasta que la pagina entra en una hoja. top_perdida: los de la tabla de la perdida (si no se dice, top); es lo primero
    que gerencia lee y portada_que_cabe() la recorta al final.
    """
    top_perdida = top if top_perdida is None else top_perdida
    x, hoy = d["dia"], d["hoy"]
    hoy_txt = "hoy" if x["desde"] == hoy else "desde el %s" % x["desde"].strftime("%d/%m")
    n_falt, n_aj = len(x["faltantes"]), len(x["sin_justificar"])
    if x["perdida"] > 0:
        color, sello = "rojo", "HUBO PÉRDIDA"
    elif x["vigilar_n"]:
        color, sello = "ambar", "SIN PÉRDIDA"
    else:
        color, sello = "verde", "DÍA LIMPIO"
    frases = []
    if x["perdida"] > 0:
        partes = ([N._plural(n_falt, "faltante nuevo de conteo", "faltantes nuevos de conteo")] if n_falt else []) + \
                 ([N._plural(n_aj, "ajuste negativo sin justificar", "ajustes negativos sin justificar")] if n_aj else [])
        frases.append("%s se perdieron <b>%s</b>: %s." % (hoy_txt.capitalize(), e(rd_corto(x["perdida"])), " y ".join(partes)))
    else:
        frases.append("%s no hubo pérdida nueva." % hoy_txt.capitalize())
    if x["vigilar_n"]:
        frases.append("Apareció <b>%s</b> a vigilar en %s." % (e(rd_corto(x["vigilar_rd"])), N._plural(x["vigilar_n"], "caso", "casos")))
    if x["resuelto_n"]:
        frases.append("Se resolvieron o dejaron de verse %s, por %s." % (N._plural(x["resuelto_n"], "caso", "casos"), e(rd_corto(x["resuelto_rd"]))))
    docs_aj = len(x["ajustes"])
    cifras = [("Pérdida de hoy", rd_corto(x["perdida"]), ", ".join(p for p in (
                  N._plural(n_falt, "faltante nuevo", "faltantes nuevos") if n_falt else "", N._plural(n_aj, "ajuste sin justificar", "ajustes sin justificar")
                  if n_aj else "") if p) or "ningún faltante nuevo ni ajuste sin justificar", "perdida" if x["perdida"] else ""),
              ("Nuevo a vigilar", rd_corto(x["vigilar_rd"]), "%s · todavía no es pérdida" % N._plural(x["vigilar_n"], "caso", "casos"), ""),
              ("Resuelto hoy", rd_corto(x["resuelto_rd"]), "%s cerrados o que dejaron de verse" % N._plural(x["resuelto_n"], "caso", "casos"), ""),
              ("Ajustes manuales de hoy", rd_corto(x["ajustes_rd"]), "%s · %s sin justificar" % (N._plural(docs_aj, "documento", "documentos"), N._n(n_aj)), "")]
    cifras_html = "".join('<div class="cifra"><div class="rotulo">%s</div><div class="valor %s">%s</div><div class="nota">%s</div></div>'
                          % (e(r), cls, e(v), e(n)) for r, v, n, cls in cifras)

    # La perdida de hoy. Desde el 13/11/2026 es una tabla como las demas: a lo mas `top_perdida` renglones entre faltantes y
    # ajustes, lo que mas pesa primero (antes iban hasta TOP de cada uno y la hoja no cabia).
    filas = [(f["rd"], '<tr><td class="accion"><b>Faltante de conteo</b><i>%s · conteo %s</i></td><td>%s</td><td class="d">%s</td><td class="dinero"><span class="monto">%s</span></td></tr>'
              % (e(_corto_producto(f["nombre"])), e(f["conteo"]), e(f["alm"]), e(P._q(-f["cantidad"])), e(rd(f["rd"])))) for f in x["faltantes"]]
    filas += [(a["sin_justificar"], '<tr><td class="accion"><b>Ajuste negativo sin justificar</b><i>%s · %s</i></td><td>%s</td><td class="d">—</td><td class="dinero"><span class="monto">%s</span></td></tr>'
               % (e(a["documento"]), e("«%s»" % a["texto"][:60] if a["texto"] else "sin observación"), e(a["alm"]), e(rd(a["sin_justificar"]))))
              for a in x["sin_justificar"]]
    fuera = max(len(filas) - top_perdida, 0)
    filas = [f for _, f in sorted(filas, key=lambda t: -float(t[0] or 0))[:top_perdida]]
    remed = ["%s en el %s: faltan %s (%s); faltaba desde el %s" % (_corto_producto(f["nombre"], 40), f["alm"], P._q(f["cantidad"]), rd_corto(f["rd"]),
                                                                   f["desde"].strftime("%d/%m")) for f in x["remedidos"][:3]]
    nota_remed = ("Se volvió a medir %s de antes: %s." % (N._plural(len(x["remedidos"]), "faltante", "faltantes"), e("; ".join(remed)))
                  if remed else "")
    nota_fuera = "… y %s más." % N._n(fuera) if fuera else ""
    perdida = _bloque("La pérdida de hoy", "faltantes que un conteo midió por primera vez y ajustes de salida sin justificar",
                      _tabla(["Qué", "Almacén", "Cantidad·d", "Monto·d"], filas) if filas else
                      '<p class="bien">Ningún conteo encontró un faltante nuevo y todo ajuste de salida se justificó.</p>', [nota_fuera, nota_remed])

    # Lo nuevo a vigilar.
    filas = ['<tr><td class="accion"><b>%s</b><i>%s</i></td><td class="dinero"><span class="monto">%s</span></td></tr>'
             % (e(que(a)), e(" · ".join(q for q in ("Alm. %s" % a["almacen"] if a["almacen"] else "", a.get("area") or M.SIN_AREA, detalle(a)) if q)),
                e(rd(a["rd"]))) for a in x["vigilar"][:top]]
    notas = []
    if len(x["vigilar"]) > top:
        notas.append("… y %s más." % N._n(len(x["vigilar"]) - top))
    if x["espera"]:
        nombres_esp = sorted({c["hs"][0].get("aislado_nombre") or "sin nombre" for c in x["espera"]})
        notas.append("Además, %s a esperar una decisión de gerencia (%s): %s." % (
            N._plural(len(x["espera"]), "caso entró", "casos entraron"), e(", ".join("«%s»" % n for n in nombres_esp)), e(rd_corto(x["espera_rd"]))))
    if x["otros"]:
        notas.append("Y %s que no son pérdida ni hay que vigilar, como descuadres que repiten un envío o sobrantes de conteo."
                     % N._plural(len(x["otros"]), "observación", "observaciones"))
    vigilar = _bloque("Lo nuevo a vigilar", "nació %s, sigue abierto y todavía no es pérdida" % hoy_txt,
                      _tabla(["Qué", "Monto·d"], filas) if filas else '<p class="bien">No apareció nada nuevo a vigilar.</p>', notas)

    # Lo resuelto hoy.
    filas = []
    for g in x["resueltos"][:top]:
        prod = _corto_producto(g["nombres"][0], 40) if len(g["nombres"]) == 1 else (N._plural(len(g["nombres"]), "producto", "productos") if g["nombres"] else "")
        quien = " · ".join(p for p in (g["doc"], g["tercero"][:28], prod) if p)
        filas.append('<tr><td class="accion"><b>%s</b><i>%s</i></td><td class="dinero"><span class="monto">%s</span></td></tr>'
                     % (e(que({"regla": g["regla"], "tipo": g["tipo"]})),
                        e(" · ".join(q for q in ("Alm. %s" % g["almacen"] if g["almacen"] else "", g["como"], quien) if q)), e(rd(g["rd"]))))
    notas = ["… y %s más." % N._n(len(x["resueltos"]) - top)] if len(x["resueltos"]) > top else []
    resuelto = _bloque("Lo que se resolvió hoy", "se cerró, se justificó o dejó de verse",
                       _tabla(["Qué", "Monto·d"], filas) if filas else '<p class="bien">Hoy no se cerró nada.</p>', notas)

    # Los ajustes manuales de hoy, si los hubo.
    ajustes = ""
    if x["ajustes"]:
        filas = []
        for a in sorted(x["ajustes"], key=lambda a: -a["rd"])[:top]:
            porque = ("Cierra un conteo" if a["de_conteo"] else "Justificado" if a["justificado"] else
                      "Sin justificar" if a["justificado"] is False else "—")
            filas.append('<tr><td class="accion"><b>%s</b><i>%s</i></td><td>%s</td><td class="como">%s</td><td class="dinero"><span class="monto">%s</span></td></tr>'
                         % (e("Ajuste %s %s" % ({17: "positivo", 18: "negativo", 19: "por avería"}.get(a["clase"], ""), a["documento"])),
                            e("«%s»" % a["texto"][:70] if a["texto"] else "sin observación"), e(a["alm"]), e(porque), e(rd(a["rd"]))))
        ajustes = _bloque("Los ajustes manuales de hoy", "cada documento y si se justificó", _tabla(["Qué", "Almacén", "Justificación", "Monto·d"], filas),
                          ["… y %s más." % N._n(len(x["ajustes"]) - top)] if len(x["ajustes"]) > top else [])

    # Lo acumulado, aparte.
    n_per, rd_per = d["perdida"]
    n_vig, rd_vig = d["vigilar"]
    n_esp, rd_esp, _ = d["espera"]
    sello_sem = ESTADO.get(d["estado"], (d["estado"].upper(), ""))[0]
    if d["ayer"] is not None:
        dif = rd_per - d["ayer"]
        vs = "igual que ayer" if abs(dif) < 1 else "%s %s vs. ayer" % ("▲" if dif > 0 else "▼", rd_corto(abs(dif)))
    else:
        vs = N._plural(n_per, "caso", "casos")
    cinco = [("Pérdida abierta", rd_corto(rd_per), vs), ("A vigilar", rd_corto(rd_vig), N._plural(n_vig, "caso", "casos")),
             ("Esperan decisión", rd_corto(rd_esp), N._plural(n_esp, "caso", "casos") + " · no cuentan para el cierre"),
             ("Acciones críticas", N._n(d["acciones_criticas"]), "%s con más de 48 h hábiles" % N._n(len(d["vencidas"]))),
             ("La semana", sello_sem.capitalize(), d["semana_txt"])]
    acumulado = ('<section class="acum-g"><h2>Lo acumulado <span>· aparte de lo del día: lo que sigue abierto, de cualquier fecha</span></h2>'
                 '<div class="cinco">%s</div><p class="gris" style="margin:0;font-size:7.8pt">El detalle de lo abierto, con sus decisiones, va en el reporte '
                 'gerencial de la semana.</p></section>'
                 % "".join('<div><div class="rotulo">%s</div><div class="valor">%s</div><div class="nota">%s</div></div>' % (e(r), e(v), e(n))
                           for r, v, n in cinco))

    cuerpo = """
<div class="pagina">
  <header>
    <div>
      <p class="ceja">Cierre semanal ERP ↔ WMS · Reporte gerencial del día</p>
      <h1>{fecha}</h1>
      <div class="sub">{que_mide} · Almacenes 101+102, 202 y 203 · lo acumulado va aparte, al final</div>
    </div>
    <div class="corte"><b>Datos de las {corte}</b>ERP {erp} · WMS {wms}</div>
  </header>

  <section class="veredicto {color}">
    <div class="sello">{sello}</div>
    <div class="texto">{frase}<small>Lo del día: lo que se midió, nació o se resolvió {hoy_txt}, hasta la hora del corte.</small></div>
  </section>

  {aviso_valor}<section class="cifras">{cifras}</section>
  {perdida}
  <div class="dos-g">{vigilar}{resuelto}</div>
  {ajustes}
  {acumulado}

  <footer>
    <span>Pérdida: lo que un conteo encontró de menos al medirlo por primera vez y los ajustes negativos sin justificación, {como_se_valora}; los días de una semana suman la pérdida de la semana. A vigilar: operaciones abiertas (compras sin registrar en el WMS, envíos, traslados) que todavía no son pérdida.</span>
    <span>Página 1</span>
  </footer>
</div>""".format(fecha=e(_fecha_larga(hoy)), que_mide="Solo lo de hoy" if x["desde"] == hoy else "Lo del %s al %s" % (
        x["desde"].strftime("%d/%m"), hoy.strftime("%d/%m")), corte=e(d["ahora"].strftime("%H:%M")), erp=e(_hora(d["erp_ts"], hoy)),
        wms=e(_hora(d["wms_ts"], hoy)), color=color, sello=e(sello), frase=" ".join(frases), hoy_txt=e(hoy_txt), cifras=cifras_html,
        perdida=perdida, vigilar=vigilar, resuelto=resuelto, ajustes=ajustes, acumulado=acumulado,
        como_se_valora=e(d.get("como_se_valora") or D.AL_KARDEX),
        aviso_valor='<p class="cambio">%s</p>\n  ' % e(d["aviso_valor"]) if d.get("aviso_valor") else "")
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Reporte gerencial · %s</title><style>%s%s</style></head>'
            '<body>%s</body></html>' % (e(hoy.strftime("%d/%m/%Y")), CSS, CSS_DIA, cuerpo))


# ── El PDF ──────────────────────────────────────────────────────────────────

def ruta(hoy):
    return SALIDA / ("gerencial_%s.pdf" % hoy.isoformat())


def imprimir(html_txt, destino, dejar_html=False):
    """El HTML, impreso a PDF por Edge sin ventana. Devuelve la ruta del PDF."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    fuente = destino.with_suffix(".html")
    fuente.write_text(html_txt, encoding="utf-8")
    edge = next((x for x in EDGE if Path(x).exists()), None)
    if not edge:
        raise SystemExit("no encuentro Microsoft Edge para imprimir el PDF")
    if destino.exists():
        destino.unlink()
    r = subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--virtual-time-budget=4000",
                        "--print-to-pdf=" + str(destino), fuente.as_uri()], capture_output=True, text=True, timeout=120,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not dejar_html:
        fuente.unlink()
    if not destino.exists() or destino.stat().st_size < 2000:
        raise SystemExit("Edge no dejó el PDF: " + (r.stderr or "")[-300:])
    return destino


def paginas(ruta_pdf):
    """Cuantas paginas tiene un PDF que imprimio Edge (cuenta los objetos /Type /Page, no /Pages)."""
    return len(re.findall(rb"/Type\s*/Page[^s]", Path(ruta_pdf).read_bytes()))


MINIMO_FILAS = 2          # por debajo de esto la pagina deja de decir algo: sale con 2 aunque no entre (y se dice)
# (renglones de las demas tablas, renglones de la perdida), en el orden en que se prueban: la perdida baja de 3 a 2 al final.
NIVELES = [(t, t) for t in range(TOP, 2, -1)] + [(2, 3), (2, 2)]


def portada_que_cabe(d):
    """
    El HTML del gerencial del dia que cabe en UNA hoja (13/11/2026). Ese dia todas las tablas venian llenas y las dos lineas
    del pie se fueron a una segunda hoja. Imprime de prueba y cuenta: si pasa de una hoja, baja los renglones de cada tabla
    (NIVELES: 6, 5, 4, 3; despues las demas a 2 y al final la perdida a 2); el «… y N más» de cada tabla dice lo que quedo
    fuera. Devuelve (html, renglones de las tablas, renglones de la perdida).
    Si ni con MINIMO_FILAS entra, sale asi y lo dice: el reporte del dia no se detiene por una hoja de mas.
    """
    prueba = SALIDA / ("_cabe_%s.pdf" % d["hoy"].isoformat())
    try:
        for top, top_perdida in NIVELES:
            html_txt = portada(d, top, top_perdida)
            if paginas(imprimir(html_txt, prueba)) <= 1:
                if top < TOP:
                    print("gerencial del día: con %d renglones por tabla (la pérdida, %d) para que entre en una hoja" % (top, top_perdida))
                return html_txt, top, top_perdida
        print("ojo: el gerencial del día no entra en una hoja ni con %d renglones por tabla: sale con más de una" % MINIMO_FILAS)
        return html_txt, top, top_perdida
    finally:
        if prueba.exists():
            prueba.unlink()


def main():
    p = argparse.ArgumentParser(description="El reporte del final del dia, en PDF")
    p.add_argument("--html", action="store_true", help="deja tambien el HTML al lado del PDF")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        d = datos(cur, ahora)
        con.rollback()
    destino = imprimir(portada_que_cabe(d)[0], ruta(d["hoy"]), a.html)
    print("%s · %s · pérdida abierta %s · a vigilar %s · %d acciones críticas" % (destino, ESTADO.get(d["estado"], (d["estado"],))[0],
                                                                                 rd(d["perdida"][1]), rd(d["vigilar"][1]), d["acciones_criticas"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
