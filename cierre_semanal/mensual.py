# -*- coding: utf-8 -*-
"""
mensual.py - El reporte gerencial del mes, en PDF: dos paginas por mes cerrado.

La tercera version gerencial (06/10/2026): el dia (reporte.py) dice que hay
abierto hoy; la semana (direccion.py) compara con las siete anteriores y
proyecta las cuatro que vienen; el mes mira mas lejos. El operativo
(operativo.py) no lleva montos.

    Pagina 1   el mes contra los seis anteriores: perdida, exactitud, compras
               registradas en el WMS y faltantes sin resolver; lo que mas peso;
               el reparto por almacen.
    Pagina 2   hacia donde va: el mes que viene (perdida, exactitud, compras), los
               faltantes sin resolver por antiguedad y las decisiones pendientes.

Las cuentas son las de la semana (dinero.py), juntadas por mes: la perdida de
un faltante va al mes en que se midio por primera vez, con su ultima medicion;
un ajuste sin justificar, al mes de su fecha. Las proyecciones salen de
proyeccion.py, con las mismas reglas que la semana.

EL MES CIERRA su ultimo dia habil a las 18:00, como la semana el viernes. El
reporte sale en la primera vuelta de las 18:10 despues de ese corte.

    python mensual.py                  el ultimo mes cerrado, en data/cierre/gerencial_AAAA-MM.pdf
    python mensual.py --mes 2026-09    otro mes
    python mensual.py --html           deja tambien el HTML
"""
import argparse
import collections
import datetime as dt
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B         # noqa: E402
import dinero as D       # noqa: E402
import direccion as DR   # noqa: E402
import graficas as G     # noqa: E402
import notificar as N    # noqa: E402
import proyeccion as PR  # noqa: E402
import pulso as P        # noqa: E402
import reglas as R       # noqa: E402
import reporte as RP     # noqa: E402

MESES_ANTES = 6          # meses contra los que se compara
TOP = 6                  # renglones de «lo que mas peso»
MIN_CONTADOS = 20        # con menos productos contados en el mes, su exactitud no entra a la tendencia
MIN_LINEAS = 20          # con menos lineas de compra, su registro en el WMS tampoco


def _mes_atras(m, n):
    for _ in range(n):
        m = (m - dt.timedelta(days=1)).replace(day=1)
    return m


def _mes_siguiente(m):
    return (DR._fin_de_mes(m) + dt.timedelta(days=1))


def ultimo_habil(cur, mes):
    """El ultimo dia habil del mes (calendario operativo; sin el, el ultimo de lunes a viernes)."""
    fin = DR._fin_de_mes(mes)
    f = cur.execute("SELECT MAX(fecha) FROM ctl.calendario_operativo WHERE es_habil = 1 AND fecha >= ? AND fecha <= ?", mes, fin).fetchone()[0]
    if f:
        return f
    while fin.weekday() >= 5:
        fin -= dt.timedelta(days=1)
    return fin


def mes_cerrado(cur, ahora):
    """El primero del ultimo mes cerrado: el mes cierra su ultimo dia habil a las 18:00."""
    hoy = ahora.date()
    este = hoy.replace(day=1)
    u = ultimo_habil(cur, este)
    if hoy > u or (hoy == u and ahora.time() >= dt.time(18, 0)):
        return este
    return _mes_atras(este, 1)


def nombre_mes(m, con_anio=True):
    return "%s de %d" % (RP.MESES[m.month - 1], m.year) if con_anio else RP.MESES[m.month - 1]


def datos(cur, ahora, mes=None):
    mes = mes or mes_cerrado(cur, ahora)
    fin = DR._fin_de_mes(mes)
    meses = [_mes_atras(mes, i) for i in range(MESES_ANTES, -1, -1)]
    lunes_largo = D.lunes(fin) - dt.timedelta(weeks=DR.LARGO - 1)
    desde = min(meses[0], lunes_largo)
    falt, docs_de_conteo = D.faltantes(cur, ahora.date())
    ajs = D.ajustes(cur, desde, docs_de_conteo)
    ex = D.exactitud(cur, meses[0], periodo=D.mes)
    cw = D.compras_wms(cur, meses[0], periodo=D.mes)
    foto, valor = D.valor_inventario(cur)
    nombres = {P._s(r[0]): P._s(r[1]) for r in cur.execute("SELECT articulo_id, nombre FROM mod.dim_articulo WHERE es_vigente = 1").fetchall()}

    def perdida(m, alms=None):
        f_fin = DR._fin_de_mes(m)
        f = sum(x["rd"] for x in falt if m <= x["desde"] <= f_fin and (alms is None or x["alm"] in alms))
        a = sum(x["sin_justificar"] for x in ajs if m <= x["fecha"] <= f_fin and (alms is None or x["alm"] in alms))
        return f, a

    serie = []
    for m in meses:
        f, a = perdida(m)
        n, ok = ex.get(m, (0, 0))
        tot, reg = cw.get(m, (0, 0))
        serie.append({"mes": m, "faltantes": f, "ajustes": a, "perdida": f + a, "contados": n, "exactitud": (100.0 * ok / n) if n else None,
                      "lineas": tot, "wms": (100.0 * reg / tot) if tot else None})
    abiertos = [x for x in falt if x["abierto"]]
    abierta = sum(x["rd"] for x in abiertos)
    valor_total = sum(valor.values())

    por_alm = []
    for nombre, alms in DR.GRUPOS:
        f, a = perdida(mes, alms)
        n = sum(ex.get((mes, al), (0, 0))[0] for al in alms)
        ok = sum(ex.get((mes, al), (0, 0))[1] for al in alms)
        tot = sum(cw.get((mes, al), (0, 0))[0] for al in alms)
        reg = sum(cw.get((mes, al), (0, 0))[1] for al in alms)
        por_alm.append({"nombre": nombre, "perdida": f + a, "abierta": sum(x["rd"] for x in abiertos if x["alm"] in alms),
                        "exactitud": (100.0 * ok / n) if n else None, "contados": n, "wms": (100.0 * reg / tot) if tot else None, "lineas": tot,
                        "valor": sum(valor.get(al, 0.0) for al in alms)})

    # Lo que mas peso: los faltantes medidos por primera vez en el mes y los ajustes sin justificar del mes.
    pesos = [{"que": DR._corto(nombres.get(x["codigo"], x["codigo"])), "alm": x["alm"], "ref": x["conteo"], "cantidad": x["cantidad"], "rd": x["rd"],
              "estado": "Sin resolver" if x["abierto"] else "Ajustado o recontado"} for x in falt if mes <= x["desde"] <= fin]
    pesos += [{"que": "Ajuste negativo: «%s»" % (x["texto"][:40] or "sin observación"), "alm": x["alm"], "ref": x["documento"], "cantidad": None,
               "rd": x["sin_justificar"], "estado": "Sin justificar"} for x in ajs if mes <= x["fecha"] <= fin and x["sin_justificar"] > 0]
    pesos.sort(key=lambda x: -x["rd"])
    total_mes = serie[-1]["perdida"]

    # Hacia donde va: el mes que viene con lo que sumaron tramos de semanas igual de largos (proyeccion.py).
    semanas = [D.lunes(fin) - dt.timedelta(weeks=i) for i in range(DR.LARGO - 1, -1, -1)]
    semanal = []
    for s in semanas:
        f_fin = s + dt.timedelta(days=6)
        semanal.append(DR.perdida_entre(falt, ajs, s, f_fin))
    siguiente = _mes_siguiente(mes)
    habiles = R._dias_habiles_fn(cur)
    dias_sig = max(0, habiles(fin, DR._fin_de_mes(siguiente)) or 0)
    proy = {"siguiente": siguiente, "dias": dias_sig, "perdida": PR.resto_del_periodo(0.0, dias_sig, semanal),
            "exactitud": [s["exactitud"] if s["contados"] >= MIN_CONTADOS else None for s in serie],
            "wms": [s["wms"] if s["lineas"] >= MIN_LINEAS else None for s in serie]}
    proy["ex_t"], proy["ex_sig"] = PR.tendencia(proy["exactitud"]), PR.siguiente(proy["exactitud"], piso=0, techo=100)
    proy["wms_t"], proy["wms_sig"] = PR.tendencia(proy["wms"]), PR.siguiente(proy["wms"], piso=0, techo=100)
    hoy = ahora.date()
    edades = [("Menos de 30 días", 0, 29), ("De 30 a 90 días", 30, 90), ("Más de 90 días", 91, 10 ** 6)]
    proy["por_edad"] = [(t, sum(1 for x in abiertos if a <= (hoy - x["desde"]).days <= b), sum(x["rd"] for x in abiertos if a <= (hoy - x["desde"]).days <= b))
                        for t, a, b in edades]
    # Las decisiones son las de la ultima semana cerrada: las mismas que vio gerencia el viernes.
    dd = DR.datos(cur, ahora, D.semana_cerrada(ahora))
    erp_ts, wms_ts = P.edades(cur)
    return {"ahora": ahora, "mes": mes, "fin": fin, "serie": serie, "actual": serie[-1], "previa": serie[-2], "abierta": abierta,
            "n_abiertos": len(abiertos), "valor": valor_total, "foto": foto, "por_alm": por_alm, "pesos": pesos[:TOP], "n_pesos": len(pesos),
            "top_pct": (100.0 * sum(x["rd"] for x in pesos[:TOP]) / total_mes) if total_mes else 0, "proy": proy,
            "decisiones": dd["decisiones"], "erp_ts": erp_ts, "wms_ts": wms_ts, "como_se_valora": dd["como_se_valora"],
            "averias": sum(x["rd"] for x in ajs if mes <= x["fecha"] <= fin and x["clase"] == 19 and x["justificado"])}


# ── Como se escribe ─────────────────────────────────────────────────────────

CSS = """
table.pesos td { vertical-align: middle; }
table.pesos td.r, table.pesos th.r { text-align: right; font-family: var(--f-titulo); font-variant-numeric: tabular-nums; white-space: nowrap; }
table.pesos td.t { max-width: 0; width: 42%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.etq { display: inline-block; font-family: var(--f-titulo); font-size: 6.6pt; font-weight: 600; letter-spacing: .06em; text-transform: uppercase;
  padding: .2mm 1.3mm; border-radius: 1mm; }
.etq.abierto { background: var(--rojo-fondo); color: var(--rojo); }
.etq.cerrado { background: var(--panel); color: var(--suave); }
.mini7 { display: grid; grid-template-columns: repeat(7, 1fr); gap: 1mm; align-items: end; height: 9mm; margin-top: .6mm; }
.mini7 div { background: var(--dato-claro); border-radius: .5mm .5mm 0 0; min-height: .6mm; }
.mini7 div.ult { background: var(--dato); }
.mini7 div.nada { background: none; border-bottom: .6pt dashed var(--linea); }
"""


def _mini(valores):
    tope = max((v for v in valores if v), default=0)
    out = []
    for i, v in enumerate(valores):
        if v is None:
            out.append('<div class="nada" style="height:1mm"></div>')
        else:
            out.append('<div class="%s" style="height:%d%%"></div>' % ("ult" if i == len(valores) - 1 else "", max(4, round(v / tope * 100)) if tope else 4))
    return '<div class="mini7">%s</div>' % "".join(out)


def _cambio(actual, previa, menos_es_mejor, formato, unidad=""):
    if actual is None or previa is None:
        return "&nbsp;"
    dlt = actual - previa
    if abs(dlt) < 1e-9:
        return "igual que el mes anterior"
    mejor = (dlt < 0) == menos_es_mejor
    return '<span class="%s">%s %s%s</span> vs. mes anterior' % ("baja" if mejor else "sube", "▲" if dlt > 0 else "▼", RP.e(formato(abs(dlt))), unidad)


def pagina(d):
    a, p, serie, mes = d["actual"], d["previa"], d["serie"], d["mes"]
    nombre = nombre_mes(mes)
    antes = [s["perdida"] for s in serie[:-1]]
    prom = sum(antes) / len(antes) if antes else 0
    frases = ["%s dejó <b>%s</b> de pérdida%s." % (RP.e(RP.MESES[mes.month - 1].capitalize()), RP.e(RP.rd_corto(a["perdida"])),
                                                   " (el promedio de los seis meses anteriores fue %s)" % RP.e(RP.rd_corto(prom)) if antes else "")]
    if a["exactitud"] is not None:
        frases.append("De lo que se contó, cuadró con el ERP el <b>%s</b>." % DR._pct(a["exactitud"]))
    if a["wms"] is not None:
        frases.append("Se registró en el WMS el <b>%s</b> de las líneas de compra." % DR._pct(a["wms"]))
    if d["abierta"]:
        frases.append("Hoy siguen sin resolver <b>%s</b> en faltantes de conteo, el %.1f %% del inventario." % (
            RP.e(RP.rd_corto(d["abierta"])), 100.0 * d["abierta"] / d["valor"] if d["valor"] else 0))
    tiles = [
        ("Pérdida del mes", RP.e(RP.rd_corto(a["perdida"])), _cambio(a["perdida"], p["perdida"], True, RP.rd_corto), _mini([s["perdida"] for s in serie])),
        ("Exactitud del inventario", DR._pct(a["exactitud"]), _cambio(a["exactitud"], p["exactitud"], False, lambda x: "%d" % round(x), " pts"),
         _mini([s["exactitud"] for s in serie])),
        ("Compras en el WMS", DR._pct(a["wms"]), _cambio(a["wms"], p["wms"], False, lambda x: "%d" % round(x), " pts"), _mini([s["wms"] for s in serie])),
        ("Faltantes sin resolver", RP.e(RP.rd_corto(d["abierta"])), "%s, hoy" % N._plural(d["n_abiertos"], "faltante", "faltantes"),
         '<div class="mini-l"><span>Inventario %s</span><span>%.1f %%</span></div>' % (RP.e(RP.rd_corto(d["valor"])),
                                                                                    100.0 * d["abierta"] / d["valor"] if d["valor"] else 0)),
    ]
    tiles_html = "".join('<div class="tile"><div class="rotulo">%s</div><div class="valor">%s</div><div class="nota">%s</div>%s</div>' % t for t in tiles)
    etiquetas = '<div class="mini-l"><span>%s</span><span>%s</span></div>' % (RP.e(RP.MESES[serie[0]["mes"].month - 1][:3]), RP.e(RP.MESES[mes.month - 1][:3]))
    filas = []
    for x in d["pesos"]:
        filas.append('<tr><td class="t">%s</td><td>%s</td><td>%s</td><td class="r">%s</td><td class="r">%s</td><td><span class="etq %s">%s</span></td></tr>' % (
            RP.e(x["que"]), RP.e(x["alm"]), RP.e(x["ref"]), P._q(x["cantidad"]) if x["cantidad"] is not None else "—", RP.e(RP.rd(x["rd"])),
            "cerrado" if x["estado"] == "Ajustado o recontado" else "abierto", RP.e(x["estado"])))
    pesos = ('<table class="pesos"><thead><tr><th>Qué</th><th>Alm.</th><th>Conteo o documento</th><th class="r">Cantidad</th><th class="r">Monto</th>'
             '<th>Hoy</th></tr></thead><tbody>%s</tbody></table>' % "".join(filas)) if filas else "<p>No hubo faltantes ni ajustes sin justificar en el mes.</p>"
    filas = []
    for x in d["por_alm"]:
        filas.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            RP.e(x["nombre"]), RP.e(RP.rd_corto(x["perdida"])), RP.e(RP.rd_corto(x["abierta"])),
            DR._pct(x["exactitud"]) + ("" if not x["contados"] else " <small>(%d)</small>" % x["contados"]),
            DR._pct(x["wms"]) + ("" if not x["lineas"] else " <small>(%d)</small>" % x["lineas"]), RP.e(RP.rd_corto(x["valor"]))))
    filas.append('<tr class="total"><td>Total</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        RP.e(RP.rd_corto(a["perdida"])), RP.e(RP.rd_corto(d["abierta"])), DR._pct(a["exactitud"]), DR._pct(a["wms"]), RP.e(RP.rd_corto(d["valor"]))))
    tabla = ('<table class="alm"><thead><tr><th>Almacén</th><th>Pérdida del mes</th><th>Sin resolver hoy</th><th>Exactitud <small>(contados)</small></th>'
             '<th>Compras en WMS <small>(líneas)</small></th><th>Inventario</th></tr></thead><tbody>%s</tbody></table>' % "".join(filas))
    pagina1 = """
<div class="pagina">
  <header>
    <div>
      <p class="ceja2">Reporte gerencial del mes · Inventario</p>
      <h1>{Nombre}</h1>
      <div class="sub">Del 1 al {dia_fin} de {mes_txt} · Almacenes 101+102, 202 y 203 · comparado con los seis meses anteriores</div>
    </div>
    <div class="corte"><b>Preparado el {preparada}</b>Datos: ERP {erp} · WMS {wms}</div>
  </header>
  <section class="resumen">{resumen}</section>
  <section><div class="tiles">{tiles}</div>{etiquetas}</section>
  <section>
    <h2>Lo que más pesó <span>· {n_top} de {n_pesos}: el {top_pct:.0f} % de la pérdida del mes</span></h2>
    {pesos}
  </section>
  <section>
    <h2>Por almacén <span>· {mes_txt}</span></h2>
    {tabla}
  </section>
  <p class="aviso"><b>Pérdida</b>: lo que un conteo cerrado con ajuste encontró de menos (en el mes en que se midió por primera vez, con su última medición) y los ajustes negativos sin justificación, {como_se_valora}. <b>Exactitud</b>: productos contados cuyo último conteo del mes cuadró con el ERP (1 unidad o 2 %). <b>Compras en el WMS</b>: líneas de compra del ERP con recepción en el WMS; las de Optimar son traspasos y no cuentan.{averias}</p>
  <footer><span>Cierre semanal ERP ↔ WMS · Reporte gerencial del mes. Las cifras de meses anteriores se recalculan con lo que se sabe hoy.</span><span>Página 1</span></footer>
</div>""".format(Nombre=RP.e(nombre.capitalize()), dia_fin=d["fin"].day, mes_txt=RP.e(RP.MESES[mes.month - 1]),
                 preparada=RP.e(d["ahora"].strftime("%d/%m, %H:%M")), erp=RP.e(RP._hora(d["erp_ts"], d["ahora"].date())),
                 wms=RP.e(RP._hora(d["wms_ts"], d["ahora"].date())), resumen=" ".join(frases), tiles=tiles_html, etiquetas=etiquetas,
                 n_top=len(d["pesos"]), n_pesos=d["n_pesos"], top_pct=d["top_pct"], pesos=pesos, tabla=tabla,
                 como_se_valora=RP.e(d.get("como_se_valora") or D.AL_KARDEX),
                 averias=(" Averías y vencidos dados de baja en el mes, justificados: %s." % RP.e(RP.rd_corto(d["averias"]))) if d["averias"] else "")
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Reporte gerencial · %s</title><style>%s%s%s%s</style></head><body>%s%s</body></html>'
            % (RP.e(nombre), RP.CSS, DR.CSS, DR.CSS_PROY, CSS, pagina1, pagina_proyecciones(d)))


def pagina_proyecciones(d):
    pr, serie, mes = d["proy"], d["serie"], d["mes"]
    sig = pr["siguiente"]
    c, b, a = pr["perdida"]
    graf = G.barras([s["perdida"] for s in serie], [RP.MESES[s["mes"].month - 1][:3] for s in serie], RP._cifra, mm=(191, 46), futuros=1,
                    proyeccion=(c, b, a), rotulo_futuro=RP.MESES[sig.month - 1])
    txt = ("Si %s se parece a las últimas %d semanas, dejaría cerca de <b>%s</b> de pérdida (la mitad de las veces, entre %s y %s), en %s. "
           "Es lo que sumaron de verdad los tramos de semanas seguidas de ese largo, con sus semanas grandes."
           % (RP.MESES[sig.month - 1], DR.LARGO, RP.rd_corto(c), RP.rd_corto(b), RP.rd_corto(a), N._plural(pr["dias"], "día hábil", "días hábiles")))
    etq = [RP.MESES[s["mes"].month - 1][:3] for s in serie]

    def graf_pct(valores, t, s):
        return G.linea(valores, etq, DR._pct, mm=(92, 36), futuros=1, proyeccion=s[:3] if s else None, tendencia=t)

    def txt_pct(t, s):
        return DR._tendencia_txt({"tendencia": t, "siguiente": s}, "El mes que viene").replace("por semana", "por mes").replace("las semanas", "los meses")

    filas = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (RP.e(t), N._n(n), RP.e(RP.rd_corto(v))) for t, n, v in pr["por_edad"])
    filas += '<tr class="total"><td>Total</td><td>%s</td><td>%s</td></tr>' % (N._n(d["n_abiertos"]), RP.e(RP.rd_corto(d["abierta"])))
    edad = '<table class="edad"><thead><tr><th>Desde que se midió</th><th>Faltantes</th><th>Monto</th></tr></thead><tbody>%s</tbody></table>' % filas
    # En el mes, la decision en una linea y su pregunta: el detalle esta en el reporte de la semana.
    decis = "".join("<li><div><b>%s</b><em>%s</em></div></li>" % (RP.e(x["titulo"]), RP.e(x["pregunta"]))
                    for x in d["decisiones"]) or "<li><div><b>No hay decisiones pendientes.</b></div></li>"
    return """
<div class="pagina">
  <header>
    <div>
      <p class="ceja2">Reporte gerencial del mes · Hacia dónde va</p>
      <h1>{Sig}: lo que viene</h1>
      <div class="sub">Proyecciones con los últimos meses y las últimas {largo} semanas. Suponen que lo que viene se parece a lo que pasó: no son metas ni promesas.</div>
    </div>
  </header>
  <section>
    <h2>Pérdida por mes <span>· los últimos siete y el que viene</span></h2>
    {graf}
    <p style="margin:1.2mm 0 0">{txt}</p>
  </section>
  <section class="dos-p">
    <div><h2>Exactitud del inventario <span>· por mes</span></h2>{graf_ex}<p>{txt_ex}</p></div>
    <div><h2>Compras registradas en el WMS <span>· por mes</span></h2>{graf_wms}<p>{txt_wms}</p></div>
  </section>
  <section class="dos-p">
    <div><h2>Faltantes sin resolver <span>· hoy, por antigüedad</span></h2>{edad}</div>
    <div><h2>Lo que hay que decidir</h2><ol class="decisiones">{decis}</ol></div>
  </section>
  <p class="aviso">Cómo se proyecta. La pérdida se mueve a saltos (casi siempre poca, a veces un faltante grande): no se traza una recta, se usa lo que sumaron de verdad los tramos de semanas seguidas. Para la exactitud y el registro de compras se traza la recta de los últimos siete meses solo si se distingue del vaivén de cada mes; si no, se usa la mediana. Los meses con menos de {minc} productos contados o {minl} líneas de compra no entran.</p>
  <footer><span>Cierre semanal ERP ↔ WMS · Reporte gerencial del mes.</span><span>Página 2</span></footer>
</div>""".format(Sig=RP.e(RP.MESES[sig.month - 1].capitalize()), largo=DR.LARGO, graf=graf, txt=txt,
                 graf_ex=graf_pct(pr["exactitud"], pr["ex_t"], pr["ex_sig"]), txt_ex=RP.e(txt_pct(pr["ex_t"], pr["ex_sig"])),
                 graf_wms=graf_pct(pr["wms"], pr["wms_t"], pr["wms_sig"]), txt_wms=RP.e(txt_pct(pr["wms_t"], pr["wms_sig"])),
                 edad=edad, decis=decis, minc=MIN_CONTADOS, minl=MIN_LINEAS)


def caption(d):
    a = d["actual"]
    return "\n".join([
        "📅 <b>Reporte gerencial del mes</b> · %s" % nombre_mes(d["mes"]),
        "Pérdida del mes %s · Exactitud %s · Compras en el WMS %s" % (RP.rd_corto(a["perdida"]), DR._pct(a["exactitud"]), DR._pct(a["wms"])),
        "Faltantes sin resolver %s · %s" % (RP.rd_corto(d["abierta"]), N._plural(len(d["decisiones"]), "decisión pendiente", "decisiones pendientes"))])


def clave(mes):
    """Como queda en aud.pulso.semana_id (char 8): AAAA-MM."""
    return mes.strftime("%Y-%m")


def ruta(mes):
    return RP.SALIDA / ("gerencial_%s.pdf" % clave(mes))


def main():
    p = argparse.ArgumentParser(description="El reporte gerencial del mes")
    p.add_argument("--html", action="store_true", help="deja tambien el HTML al lado del PDF")
    p.add_argument("--mes", default=None, help="el mes (AAAA-MM); sin el, el ultimo mes cerrado")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        d = datos(cur, ahora, dt.date.fromisoformat(a.mes + "-01") if a.mes else None)
        con.rollback()
    destino = RP.imprimir(pagina(d), ruta(d["mes"]), a.html)
    s = d["actual"]
    print("%s · %s · pérdida %s · exactitud %s · compras en WMS %s · sin resolver %s"
          % (destino, nombre_mes(d["mes"]), RP.rd(s["perdida"]), DR._pct(s["exactitud"]), DR._pct(s["wms"]), RP.rd(d["abierta"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
