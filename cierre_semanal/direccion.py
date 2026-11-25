# -*- coding: utf-8 -*-
"""
direccion.py - La vista de direccion: una pagina por semana, para el CEO.

La vista de operaciones (reporte.py) dice que hay que resolver hoy y quien lo
hace. Al CEO eso no le sirve: necesita saber si el inventario esta sano, si va
mejor o peor que antes y que tiene que decidir el (06/10/2026). Esta pagina
cubre la ultima semana cerrada (lunes a viernes, corte del viernes a las 18:00)
y la compara con las siete anteriores:

    PERDIDA DE LA SEMANA   faltantes de conteo que se midieron por primera vez
                           esa semana (con su ultima medicion) + ajustes
                           negativos sin justificacion (dinero.py).
    EXACTITUD              productos contados que cuadraron con el ERP
                           (dentro de 1 unidad o del 2 %).
    COMPRAS EN EL WMS      lineas de compra del ERP que tienen recepcion en el
                           WMS. Las de Optimar no cuentan: son traspasos.
    PERDIDA ABIERTA        faltantes de conteo que nadie ha ajustado ni
                           recontado, de cualquier semana, contra el valor del
                           inventario.

y las decisiones que estan esperando: faltantes grandes sin resolver, lo que
espera una politica, ajustes sin justificar.

Desde el 06/10/2026 es el «reporte gerencial de la semana», una de las tres
versiones gerenciales (dia: reporte.py; mes: mensual.py), y trae una segunda
pagina, HACIA DONDE VA, con proyecciones (proyeccion.py, graficas.py):

    la perdida de las ultimas 16 semanas y las 4 que vienen: la semana tipica
    (mediana de 26), cuantas semanas grandes hubo (mas de RD$ 100k) y lo que
    sumaron de verdad cuatro semanas seguidas; el mes en curso, con lo que va
    y lo que falta; los faltantes sin resolver por antiguedad y adonde llegan
    en cuatro semanas si no se resuelve ninguno; la exactitud y el registro de
    compras de 12 semanas, con su recta solo si se distingue del vaiven.

    python direccion.py              arma el PDF en data/cierre/gerencial_AAAA-Wnn.pdf
    python direccion.py --html       deja tambien el HTML
    python direccion.py --semana 2026-09-28   otra semana (su lunes)
"""
import argparse
import collections
import datetime as dt
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B       # noqa: E402
import dinero as D     # noqa: E402
import graficas as G   # noqa: E402
import notificar as N  # noqa: E402
import proyeccion as PR  # noqa: E402
import pulso as P      # noqa: E402
import reglas as R     # noqa: E402
import reporte as RP   # noqa: E402

SEMANAS = 8
GRUPOS = (("101+102", (101, 102)), ("202", (202,)), ("203", (203,)))
UMBRAL_FALTANTE = 25000      # un faltante abierto desde este monto es una decision
UMBRAL_AJUSTE = 10000        # un ajuste sin justificar desde este monto, tambien
# La pagina de las proyecciones (06/10/2026).
LARGO = 26                   # semanas de historia para lo tipico y los tramos de cuatro semanas
MOSTRAR = 16                 # semanas en la grafica de la perdida
FUTURAS = 4                  # semanas que se proyectan
UMBRAL_GRANDE = 100000       # una semana con mas perdida que esto es una «semana grande»
MIN_CONTADOS = 10            # con menos productos contados, la exactitud de esa semana no entra a la tendencia
MIN_LINEAS = 10              # con menos lineas de compra, el registro en el WMS de esa semana tampoco
# 13/11/2026: los mismos minimos valen para la pagina: con menos, «muestra chica» en vez de un porcentaje grande y su flecha.
# Por almacen, la exactitud pide 5 productos contados y las compras, 10 lineas (vencidas).
MIN_CONTADOS_ALM = 5


def _grupo(alm):
    return next((n for n, alms in GRUPOS if alm in alms), str(alm))


def _comun(nombres):
    """Lo que comparten los nombres de varios productos, palabra por palabra: «PANALES CINTURIN»."""
    partes = [n.split() for n in nombres if n]
    if not partes:
        return ""
    comun = []
    for palabras in zip(*partes):
        if len(set(palabras)) != 1:
            break
        comun.append(palabras[0])
    return " ".join(comun)


def _corto(nombre):
    """El nombre de un producto hasta su primer « - » (la presentacion), en minusculas con mayuscula inicial."""
    n = (nombre or "").split(" - ")[0].strip()
    return n.title() if n.isupper() else n


def _sufijo(nombre, prefijo):
    """Lo que distingue a un producto de su familia: las dos primeras palabras despues del prefijo comun («#5 (XL)»)."""
    resto = (nombre or "")[len(prefijo):].split()
    return " ".join(resto[:2]) if resto else _corto(nombre)


def datos(cur, ahora, lunes=None):
    lunes = lunes or D.semana_cerrada(ahora)
    viernes = lunes + dt.timedelta(days=4)
    largas = [lunes - dt.timedelta(weeks=i) for i in range(LARGO - 1, -1, -1)]
    semanas = largas[-SEMANAS:]
    falt, docs_de_conteo = D.faltantes(cur, ahora.date())
    ajs = D.ajustes(cur, largas[0], docs_de_conteo)
    ex = D.exactitud(cur, largas[0])
    # 13/11/2026: solo las compras cuyo plazo de 3 dias habiles ya vencio; las demas, aparte («todavia en plazo»).
    en_plazo = {}
    cw = D.compras_wms(cur, largas[0], corte=ahora.date(), en_plazo=en_plazo)
    foto, valor = D.valor_inventario(cur)
    nombres = {P._s(r[0]): P._s(r[1]) for r in cur.execute("SELECT articulo_id, nombre FROM mod.dim_articulo WHERE es_vigente = 1").fetchall()}

    def perdida_de(s, alms=None):
        f = sum(x["rd"] for x in falt if D.lunes(x["desde"]) == s and (alms is None or x["alm"] in alms))
        a = sum(x["sin_justificar"] for x in ajs if D.lunes(x["fecha"]) == s and (alms is None or x["alm"] in alms))
        return f, a

    largo = []
    for s in largas:
        f, a = perdida_de(s)
        n, ok = ex.get(s, (0, 0))
        tot, reg = cw.get(s, (0, 0))
        largo.append({"lunes": s, "faltantes": f, "ajustes": a, "perdida": f + a, "contados": n, "exactos": ok,
                      "exactitud": (100.0 * ok / n) if n else None, "lineas": tot, "registradas": reg,
                      "wms": (100.0 * reg / tot) if tot else None, "en_plazo": en_plazo.get(s, 0)})
    serie = largo[-SEMANAS:]
    abiertos = [x for x in falt if x["abierto"]]
    abierta = sum(x["rd"] for x in abiertos)
    valor_total = sum(valor.values())

    por_alm = []
    for nombre, alms in GRUPOS:
        f, a = perdida_de(lunes, alms)
        n = sum(ex.get((lunes, al), (0, 0))[0] for al in alms)
        ok = sum(ex.get((lunes, al), (0, 0))[1] for al in alms)
        tot = sum(cw.get((lunes, al), (0, 0))[0] for al in alms)
        reg = sum(cw.get((lunes, al), (0, 0))[1] for al in alms)
        por_alm.append({"nombre": nombre, "perdida": f + a, "abierta": sum(x["rd"] for x in abiertos if x["alm"] in alms),
                        "exactitud": (100.0 * ok / n) if n else None, "contados": n, "wms": (100.0 * reg / tot) if tot else None, "lineas": tot,
                        "en_plazo": sum(en_plazo.get((lunes, al), 0) for al in alms),
                        "valor": sum(valor.get(al, 0.0) for al in alms)})

    # Lo que esta abierto hoy en el cierre: lo que hay que vigilar y lo que espera una politica.
    base = P.contexto(cur, ahora, dia=True)
    hs = base["abiertos"]
    salidas = D.documentos_de_salida(cur, {h["documento"] for h in hs if h["regla"] == "R10"})
    dif = {r[0]: r[1] for r in cur.execute("""SELECT hallazgo_id, diferencia FROM aud.hallazgo
                                              WHERE es_heredado = 0 AND estado IN ('Abierta', 'Reabierta', 'En investigacion')""").fetchall()}
    vigilar = collections.defaultdict(lambda: [0, 0.0])
    espera = collections.defaultdict(lambda: [0, 0.0, set()])
    for c in P.lista_casos(hs):
        h = c["hs"][0]
        if D.naturaleza(dict(h, diferencia=dif.get(h["hallazgo_id"])), salidas) != D.VIGILAR:
            continue
        if c["espera"]:
            g = espera[h.get("aislado_nombre") or "Sin nombre"]
            g[0] += 1
            g[1] += c["rd"]
            g[2].add(h.get("almacen"))
        else:
            g = vigilar[RP.que({"regla": h["regla"], "tipo": (h.get("tipo") or "").strip()})]
            g[0] += 1
            g[1] += c["rd"]

    # Las decisiones.
    decisiones = []
    por_conteo = collections.defaultdict(list)
    for x in abiertos:
        por_conteo[(x["alm"], x["conteo"])].append(x)
    for (alm, conteo), xs in sorted(por_conteo.items(), key=lambda kv: -sum(x["rd"] for x in kv[1])):
        rd = sum(x["rd"] for x in xs)
        if rd < UMBRAL_FALTANTE:
            continue
        xs.sort(key=lambda x: -x["rd"])
        prefijo = _comun([nombres.get(x["codigo"], "") for x in xs]) if len(xs) > 1 else ""
        if len(prefijo.split()) >= 2:
            etiqueta = prefijo.title() if prefijo.isupper() else prefijo
            mayores = " y ".join("%s del %s" % (N._n(round(x["cantidad"])), _sufijo(nombres.get(x["codigo"], ""), prefijo)) for x in xs[:2])
        else:
            etiqueta = _corto(nombres.get(xs[0]["codigo"], xs[0]["codigo"])) + (" y %s más" % N._plural(len(xs) - 1, "producto", "productos") if len(xs) > 1 else "")
            mayores = "%s de %s" % (N._n(round(xs[0]["cantidad"])), _corto(nombres.get(xs[0]["codigo"], "")))
        desde = min(x["desde"] for x in xs)
        repetido = desde < D.lunes(xs[0]["ultima"])
        decisiones.append({
            "orden": 0 if not decisiones else 2,
            "titulo": "%s en el %s: faltan %s" % (etiqueta, alm, RP.rd(rd)),
            "detalle": "Faltan %s. %s (%s)." % (
                mayores, ("Faltaba desde el %s y nadie lo ajustó; se volvió a contar el %s" % (desde.strftime("%d/%m"), xs[0]["ultima"].strftime("%d/%m")))
                if repetido else "Contado el %s" % xs[0]["ultima"].strftime("%d/%m"), conteo),
            "pregunta": "¿Se investiga (recuento con testigo, entradas y traslados) o se ajusta?"})
    for nombre, (n, rd, alms) in sorted(espera.items(), key=lambda kv: -kv[1][1]):
        alm = next(iter(alms)) if len(alms) == 1 else None
        ult = [s for s in serie[-4:] if s["lineas"]]
        if alm is not None:
            reg = sum(cw.get((s["lunes"], alm), (0, 0))[1] for s in ult)
            tot = sum(cw.get((s["lunes"], alm), (0, 0))[0] for s in ult)
        else:
            reg = tot = 0
        decisiones.append({
            "orden": 1,
            "titulo": "%s: %s" % (nombre, RP.rd(rd)),
            "detalle": "%s sin registrar%s. No es pérdida: son compras sin rastro en el WMS." % (
                N._plural(n, "compra", "compras"),
                "; en las últimas cuatro semanas el %s registró en el WMS %d de cada 10 líneas de compra" % (alm, round(10.0 * reg / tot)) if tot else ""),
            "pregunta": "¿El %s registra todas sus compras en el WMS, o se acepta otro control (factura firmada al recibir)?" % (alm or "almacén")})
    for x in sorted((a for a in ajs if D.lunes(a["fecha"]) == lunes and a["sin_justificar"] >= UMBRAL_AJUSTE), key=lambda a: -a["sin_justificar"]):
        decisiones.append({"orden": 1, "titulo": "Ajuste negativo %s del %s sin justificar: %s" % (x["documento"], x["alm"], RP.rd(x["sin_justificar"])),
                           "detalle": "Dice: «%s»." % (x["texto"][:90] or "sin observación"),
                           "pregunta": "¿Quién lo justifica, o se trata como pérdida?"})
    averias = sum(x["rd"] for x in ajs if D.lunes(x["fecha"]) == lunes and x["clase"] == 19 and x["justificado"])
    erp_ts, wms_ts = P.edades(cur)
    proy = proyecciones(cur, ahora, viernes, largo, falt, ajs, abiertos, abierta, valor_total)
    return {"ahora": ahora, "lunes": lunes, "viernes": viernes, "serie": serie, "actual": serie[-1], "previa": serie[-2] if len(serie) > 1 else None,
            "abierta": abierta, "n_abiertos": len(abiertos), "valor": valor_total, "foto": foto, "por_alm": por_alm,
            "vigilar": sorted(vigilar.items(), key=lambda kv: -kv[1][1]), "espera": espera, "decisiones": sorted(decisiones, key=lambda x: x["orden"])[:4],
            "averias": averias, "estado": base["semana"]["estado"], "erp_ts": erp_ts, "wms_ts": wms_ts, "largo": largo, "proy": proy,
            "como_se_valora": D.como_se_valora(cur)}       # 25/11/2026: a que costo va la perdida («Cómo se mide»)


def _fin_de_mes(d):
    return (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)


def perdida_entre(falt, ajs, desde, hasta):
    """La perdida con fecha entre desde y hasta (incluidos): faltantes por su primera medicion y ajustes sin justificar."""
    return (sum(x["rd"] for x in falt if desde <= x["desde"] <= hasta)
            + sum(a["sin_justificar"] for a in ajs if desde <= a["fecha"] <= hasta))


def proyecciones(cur, ahora, viernes, largo, falt, ajs, abiertos, abierta, valor_total):
    """
    Hacia donde va, con lo que paso en las ultimas LARGO semanas (proyeccion.py):
    la semana tipica, las semanas grandes, cuatro semanas seguidas, el mes en
    curso, la exactitud y el registro de compras, y los faltantes sin resolver.
    """
    perd = [s["perdida"] for s in largo]
    tipica = PR.rango(perd)
    k, de = PR.frecuencia(perd, UMBRAL_GRANDE)
    grande = next(((s["lunes"], s["perdida"]) for s in reversed(largo) if s["perdida"] >= UMBRAL_GRANDE), None)
    cuatro = PR.ventanas(perd, FUTURAS)
    tramo = (PR.cuantil(cuatro, .5), PR.cuantil(cuatro, .25), PR.cuantil(cuatro, .75)) if cuatro else None
    # El mes de la semana cerrada: lo que va y lo que falta, al ritmo de una semana tipica.
    habiles = R._dias_habiles_fn(cur)
    ini, fin = viernes.replace(day=1), _fin_de_mes(viernes)
    va = perdida_entre(falt, ajs, ini, viernes)
    faltan = max(0, habiles(viernes, fin) or 0)
    mes = {"inicio": ini, "va": va, "dias_van": max(0, habiles(ini - dt.timedelta(days=1), viernes) or 0), "dias_faltan": faltan,
           "cierre": PR.resto_del_periodo(va, faltan, perd), "antes": []}
    m = ini
    for _ in range(3):
        m = (m - dt.timedelta(days=1)).replace(day=1)
        mes["antes"].append((m, perdida_entre(falt, ajs, m, _fin_de_mes(m))))
    # Exactitud y registro de compras: las ultimas doce semanas, sin las de pocos datos.
    ult = largo[-12:]
    exs = [s["exactitud"] if s["contados"] >= MIN_CONTADOS else None for s in ult]
    wms = [s["wms"] if s["lineas"] >= MIN_LINEAS else None for s in ult]
    # Los faltantes sin resolver: por antiguedad, y adonde llegan en cuatro semanas si no se resuelve ninguno.
    hoy = ahora.date()
    edades = [("Menos de 30 días", 0, 29), ("De 30 a 90 días", 30, 90), ("Más de 90 días", 91, 10 ** 6)]
    por_edad = [(t, sum(1 for x in abiertos if a <= (hoy - x["desde"]).days <= b), sum(x["rd"] for x in abiertos if a <= (hoy - x["desde"]).days <= b))
                for t, a, b in edades]
    nuevos = PR.ventanas([s["faltantes"] for s in largo], FUTURAS)
    en_cuatro = abierta + (PR.cuantil(nuevos, .5) if nuevos else 0.0)
    return {"tipica": tipica, "grandes": (k, de), "grande": grande, "tramo": tramo, "mes": mes,
            "exactitud": {"serie": exs, "lunes": [s["lunes"] for s in ult], "tendencia": PR.tendencia(exs), "siguiente": PR.siguiente(exs, piso=0, techo=100)},
            "wms": {"serie": wms, "lunes": [s["lunes"] for s in ult], "tendencia": PR.tendencia(wms), "siguiente": PR.siguiente(wms, piso=0, techo=100)},
            "por_edad": por_edad, "en_cuatro": en_cuatro, "en_cuatro_pct": (100.0 * en_cuatro / valor_total) if valor_total else None}


# ── Como se escribe ─────────────────────────────────────────────────────────

CSS = """
.ceja2 { font-family: var(--f-titulo); font-size: 7.6pt; letter-spacing: .14em; text-transform: uppercase; color: var(--dato); margin: 0 0 1mm; }
.resumen { border-left: 3pt solid var(--dato); background: var(--panel); padding: 3mm 4mm; font-size: 10.4pt; line-height: 1.45; border-radius: 0 2mm 2mm 0; }
.resumen b { font-weight: 600; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 3mm; }
.tile { border: .8pt solid var(--linea); border-radius: 2mm; padding: 2.6mm 3.2mm 2.2mm; display: grid; gap: .6mm; }
.tile .rotulo { font-size: 7.2pt; color: var(--suave); text-transform: uppercase; letter-spacing: .08em; font-family: var(--f-titulo); }
.tile .valor { font-family: var(--f-titulo); font-weight: 600; font-size: 17pt; line-height: 1.1; }
.tile .nota { font-size: 7.6pt; color: var(--suave); min-height: 3.2mm; }
.tile .valor .chica { font-size: 11pt; color: var(--suave); } .tile .valor .chica small { font-size: 8.6pt; font-weight: 400; }
.alm .chica-t { font-size: 7.4pt; white-space: nowrap; color: var(--suave); } .alm .chica-t small { font-size: 7.4pt; }
.mini { display: grid; grid-template-columns: repeat(8, 1fr); gap: .8mm; align-items: end; height: 9mm; margin-top: .6mm; }
.mini div { background: var(--dato-claro); border-radius: .5mm .5mm 0 0; min-height: .6mm; }
.mini div.ult { background: var(--dato); }
.mini div.nada { background: none; border-bottom: .6pt dashed var(--linea); }
.mini-l { display: flex; justify-content: space-between; font-size: 6.4pt; color: var(--tenue); font-family: var(--f-titulo); }
.decisiones { counter-reset: d; display: grid; gap: 1.8mm; margin: 0; padding: 0; list-style: none; }
.decisiones li { counter-increment: d; display: grid; grid-template-columns: 7mm 1fr; gap: 2mm; align-items: start; }
.decisiones li::before { content: counter(d); font-family: var(--f-titulo); font-weight: 600; font-size: 10pt; color: #fff; background: var(--tinta);
  width: 6mm; height: 6mm; border-radius: 50%; display: grid; place-items: center; }
.decisiones b { display: block; font-weight: 600; font-size: 9.6pt; }
.decisiones span { display: block; color: var(--suave); font-size: 8.2pt; }
.decisiones em { display: block; font-style: normal; font-weight: 600; color: var(--dato); font-size: 8.4pt; margin-top: .4mm; }
table.alm td, table.alm th { text-align: right; }
table.alm td:first-child, table.alm th:first-child { text-align: left; }
table.alm tr.total td { border-top: .8pt solid var(--tinta); font-weight: 600; }
table.alm td { font-family: var(--f-titulo); font-variant-numeric: tabular-nums; }
.dos { display: grid; grid-template-columns: 1.15fr 1fr; gap: 5mm; }
.vigilar { display: grid; gap: 1.2mm; }
.vigilar div { display: flex; justify-content: space-between; gap: 3mm; border-bottom: .6pt solid var(--linea); padding-bottom: .8mm; }
.vigilar div span:last-child { font-family: var(--f-titulo); font-variant-numeric: tabular-nums; white-space: nowrap; }
"""


CSS_PROY = """
.pagina + .pagina { break-before: page; }
.grafica { display: block; width: 100%; height: auto; }
.claves { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 3mm; margin-top: 1.6mm; }
.claves div { border-top: 1.4pt solid var(--dato); padding-top: 1.2mm; }
.claves b { display: block; font-family: var(--f-titulo); font-weight: 400; font-size: 7.2pt; letter-spacing: .08em; text-transform: uppercase; color: var(--suave); }
.claves .v { display: block; font-family: var(--f-titulo); font-weight: 600; font-size: 14pt; line-height: 1.15; }
.claves span { display: block; font-size: 7.8pt; color: var(--suave); }
.dos-p { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 6mm; align-items: start; }
.dos-p p { margin: 1.2mm 0 0; font-size: 8.4pt; }
table.edad td, table.edad th { text-align: right; }
table.edad td:first-child, table.edad th:first-child { text-align: left; }
table.edad td { font-family: var(--f-titulo); font-variant-numeric: tabular-nums; }
.aviso { font-size: 7.8pt; color: var(--suave); border-left: 2pt solid var(--linea); padding-left: 2.4mm; }
"""


def _pct(x):
    return "—" if x is None else "%d %%" % round(x)


def _tendencia_txt(p, nombre_siguiente="La semana que viene"):
    """Lo que dice la tendencia de un porcentaje, en una o dos frases."""
    t, sig = p["tendencia"], p["siguiente"]
    if sig is None:
        return "Sin datos suficientes para proyectar."
    c, b, a, clara = sig
    if clara:
        return ("Va %s unos %.1f puntos por semana. %s, cerca del %s (entre %s y %s)."
                % ("subiendo" if t["pendiente"] > 0 else "bajando", abs(t["pendiente"]), nombre_siguiente, _pct(c), _pct(b), _pct(a)))
    return "Sin tendencia clara: se mueve alrededor del %s; la mitad de las semanas, entre %s y %s." % (_pct(c), _pct(b), _pct(a))


def pagina_proyecciones(d):
    """La segunda pagina: hacia donde va. Todo sale de d["proy"] (proyecciones)."""
    p, largo = d["proy"], d["largo"]
    sem = d["lunes"].isocalendar()[1]
    vista = largo[-MOSTRAR:]
    tip = p["tipica"] or (0.0, 0.0, 0.0)
    graf = G.barras([s["perdida"] for s in vista], [s["lunes"].strftime("%d/%m") for s in vista], RP._cifra, mm=(191, 40),
                    futuros=FUTURAS, proyeccion=tip, banda=(tip[1], tip[2]), rotulo_banda="semana típica", rotulo_futuro="las 4 que vienen")
    k, de = p["grandes"]
    if p["grande"]:
        grande = "la última, la del %s (%s)" % (p["grande"][0].strftime("%d/%m"), RP.rd_corto(p["grande"][1]))
    else:
        grande = "ninguna en las últimas %d semanas" % de
    tramo = p["tramo"]
    claves = [("Semana típica", RP.rd_corto(tip[0]), "la mitad de las semanas, entre %s y %s" % (RP.rd_corto(tip[1]), RP.rd_corto(tip[2]))),
              ("Semanas grandes", "%d de %d" % (k, de), "más de %s; %s" % (RP.rd_corto(UMBRAL_GRANDE), grande)),
              ("Próximas 4 semanas", RP.rd_corto(tramo[0]) if tramo else "—",
               "lo que sumaron 4 semanas seguidas (mediana); la mitad de las veces, entre %s y %s" % (RP.rd_corto(tramo[1]), RP.rd_corto(tramo[2]))
               if tramo else "sin historia")]
    claves_html = "".join('<div><b>%s</b><span class="v">%s</span><span>%s</span></div>' % (RP.e(a), RP.e(b), RP.e(c)) for a, b, c in claves)

    m = p["mes"]
    nombre_mes = RP.MESES[m["inicio"].month - 1]
    c, b, a = m["cierre"]
    antes = list(reversed(m["antes"]))
    graf_mes = G.barras([v for _, v in antes], [RP.MESES[x.month - 1][:3] for x, _ in antes], RP._cifra, mm=(92, 30), futuros=1,
                        proyeccion=(c, b, a), rotulo_futuro=nombre_mes)
    if m["dias_faltan"]:
        txt_mes = ("%s lleva %s en %s; faltan %s. Si lo que falta se parece a las últimas %d semanas, cerraría cerca de <b>%s</b> (la mitad de las veces, entre %s y %s)."
                   % (nombre_mes.capitalize(), RP.rd_corto(m["va"]), N._plural(m["dias_van"], "día hábil", "días hábiles"),
                      N._n(m["dias_faltan"]), LARGO, RP.rd_corto(c), RP.rd_corto(b), RP.rd_corto(a)))
    else:
        txt_mes = "%s cerró en <b>%s</b>." % (nombre_mes.capitalize(), RP.rd_corto(m["va"]))
    txt_mes += " " + "; ".join("%s cerró en %s" % (RP.MESES[x.month - 1].capitalize(), RP.rd_corto(v)) for x, v in m["antes"][:2]) + "."

    filas = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (RP.e(t), N._n(n), RP.e(RP.rd_corto(v))) for t, n, v in p["por_edad"])
    filas += '<tr class="total"><td>Total</td><td>%s</td><td>%s</td></tr>' % (N._n(d["n_abiertos"]), RP.e(RP.rd_corto(d["abierta"])))
    edad = ('<table class="edad"><thead><tr><th>Desde que se midió</th><th>Faltantes</th><th>Monto</th></tr></thead><tbody>%s</tbody></table>' % filas)
    txt_edad = ("Si no se resuelve ninguno y siguen apareciendo como hasta ahora, en 4 semanas serían cerca de <b>%s</b>%s."
                % (RP.rd_corto(p["en_cuatro"]), " (%.1f %% del inventario)" % p["en_cuatro_pct"] if p["en_cuatro_pct"] is not None else ""))

    def graf_pct(q):
        return G.linea(q["serie"], [x.strftime("%d/%m") for x in q["lunes"]], _pct, mm=(92, 30), futuros=2,
                       proyeccion=q["siguiente"][:3] if q["siguiente"] else None, tendencia=q["tendencia"])

    # El registro de compras se mueve por almacen (el 202 espera una politica): el mas bajo de la semana, para leer la proyeccion.
    bajos = sorted((x for x in d["por_alm"] if x["wms"] is not None and x["lineas"] >= MIN_LINEAS), key=lambda x: x["wms"])
    txt_wms = _tendencia_txt(p["wms"])
    if bajos:
        txt_wms += " Esta semana el más bajo fue el %s: %s de %s." % (bajos[0]["nombre"], _pct(bajos[0]["wms"]),
                                                                     N._plural(bajos[0]["lineas"], "línea", "líneas"))

    return """
<div class="pagina">
  <header>
    <div>
      <p class="ceja2">Reporte gerencial de la semana · Hacia dónde va</p>
      <h1>Semana {sem}: lo que viene</h1>
      <div class="sub">Proyecciones con las últimas {largo} semanas. Suponen que lo que viene se parece a lo que pasó: no son metas ni promesas.</div>
    </div>
  </header>

  <section>
    <h2>Pérdida por semana <span>· las últimas {mostrar} y las {futuras} que vienen</span></h2>
    {graf}
    <div class="claves">{claves}</div>
  </section>

  <section class="dos-p">
    <div><h2>{Mes} <span>· el mes en curso</span></h2>{graf_mes}<p>{txt_mes}</p></div>
    <div><h2>Faltantes sin resolver <span>· hoy, por antigüedad</span></h2>{edad}<p>{txt_edad}</p></div>
  </section>

  <section class="dos-p">
    <div><h2>Exactitud del inventario <span>· por semana</span></h2>{graf_ex}<p>{txt_ex}</p></div>
    <div><h2>Compras registradas en el WMS <span>· por semana</span></h2>{graf_wms}<p>{txt_wms}</p></div>
  </section>

  <p class="aviso">Cómo se proyecta. La pérdida semanal va a saltos (casi siempre poca, a veces un faltante grande): no se traza una recta. «Semana típica» es la mediana de las últimas {largo}; «próximas 4 semanas» y el cierre del mes salen de lo que sumaron de verdad los tramos de semanas seguidas, con sus semanas grandes. La exactitud y el registro de compras siguen su recta de 12 semanas solo si se distingue del vaivén; si no, la mediana. No entran las semanas con menos de {minc} productos contados o {minl} líneas de compra.</p>

  <footer><span>Cierre semanal ERP ↔ WMS · Reporte gerencial de la semana.</span><span>Página 2</span></footer>
</div>""".format(sem=sem, largo=LARGO, mostrar=MOSTRAR, futuras=FUTURAS, graf=graf, claves=claves_html, Mes=RP.e(nombre_mes.capitalize()),
                 graf_mes=graf_mes, txt_mes=txt_mes, edad=edad, txt_edad=txt_edad,
                 graf_ex=graf_pct(p["exactitud"]), txt_ex=RP.e(_tendencia_txt(p["exactitud"])),
                 graf_wms=graf_pct(p["wms"]), txt_wms=RP.e(txt_wms), minc=MIN_CONTADOS, minl=MIN_LINEAS)


def _mini(valores, formato):
    """Ocho barras chicas: las semanas, la ultima resaltada."""
    tope = max((v for v in valores if v), default=0)
    barras = []
    for i, v in enumerate(valores):
        if v is None:
            barras.append('<div class="nada" style="height:1mm"></div>')
        else:
            alto = max(4, round(v / tope * 100)) if tope else 4
            barras.append('<div class="%s" style="height:%d%%" title="%s"></div>' % ("ult" if i == len(valores) - 1 else "", alto, RP.e(formato(v))))
    return '<div class="mini">%s</div>' % "".join(barras)


def chica(n, singular, plural):
    """«muestra chica (N líneas)»: lo que se muestra en vez de un porcentaje cuando la muestra no alcanza."""
    return '<span class="chica-t">muestra chica <small>(%s)</small></span>' % RP.e(N._plural(n, singular, plural))


def exactitud_txt(n, pct, minimo):
    """La exactitud de un almacen o del total: el porcentaje con sus contados, o cuantos se contaron si no alcanza (13/11/2026)."""
    if not n:
        return "—"
    if n < minimo:
        return chica(n, "producto", "productos") if minimo == MIN_CONTADOS else \
            '<span class="chica-t">%s</span>' % RP.e(N._plural(n, "producto contado", "productos contados"))
    return "%s <small>(%d)</small>" % (_pct(pct), n)


def wms_txt(lineas, pct, en_plazo):
    """Las compras en el WMS de un almacen o del total: el porcentaje sobre las lineas vencidas, o «muestra chica», y lo que sigue en plazo."""
    plazo = " <small>· %s en plazo</small>" % N._n(en_plazo) if en_plazo else ""
    if not lineas:
        return "%s en plazo" % N._n(en_plazo) if en_plazo else "—"
    if lineas < MIN_LINEAS:
        return chica(lineas, "línea", "líneas") + plazo
    return "%s <small>(%d)</small>%s" % (_pct(pct), lineas, plazo)


def _cambio(actual, previa, menos_es_mejor, formato, unidad=""):
    if actual is None or previa is None:
        return "&nbsp;"
    d = actual - previa
    if abs(d) < 1e-9:
        return "igual que la semana anterior"
    mejor = (d < 0) == menos_es_mejor
    return '<span class="%s">%s %s%s</span> vs. semana anterior' % ("baja" if mejor else "sube", "▲" if d > 0 else "▼", RP.e(formato(abs(d))), unidad)


def pagina(d):
    a, p, serie = d["actual"], d["previa"], d["serie"]
    sem = d["lunes"].isocalendar()[1]
    if d["lunes"].month == d["viernes"].month:
        rango = "Del %d al %d de %s" % (d["lunes"].day, d["viernes"].day, RP.MESES[d["viernes"].month - 1])
    else:
        rango = "Del %d de %s al %d de %s" % (d["lunes"].day, RP.MESES[d["lunes"].month - 1], d["viernes"].day, RP.MESES[d["viernes"].month - 1])
    prom = [s["perdida"] for s in serie[:-1]]
    prom = sum(prom) / len(prom) if prom else 0
    frases = ["La semana dejó <b>%s</b> de pérdida nueva%s." % (RP.e(RP.rd_corto(a["perdida"])),
                                                             " (el promedio de las siete anteriores fue %s)" % RP.e(RP.rd_corto(prom)) if prom else "")]
    if a["exactitud"] is not None and a["contados"] >= MIN_CONTADOS:
        frases.append("De lo que se contó, cuadró con el ERP el <b>%s</b>." % _pct(a["exactitud"]))
    elif a["contados"]:
        frases.append("Se %s: muestra chica." % ("contó 1 producto" if a["contados"] == 1 else "contaron %d productos" % a["contados"]))
    if d["abierta"]:
        frases.append("Siguen sin resolver <b>%s</b> en faltantes de conteo, el %.1f %% del inventario." % (RP.e(RP.rd_corto(d["abierta"])),
                                                                                                    100.0 * d["abierta"] / d["valor"] if d["valor"] else 0))
    # 13/11/2026: con muestra chica no hay porcentaje grande ni flecha; la flecha solo compara dos semanas que alcanzan.
    ex_ok = a["exactitud"] is not None and a["contados"] >= MIN_CONTADOS
    ex_prev = p is not None and p["exactitud"] is not None and p["contados"] >= MIN_CONTADOS
    wms_ok = a["wms"] is not None and a["lineas"] >= MIN_LINEAS
    wms_prev = p is not None and p["wms"] is not None and p["lineas"] >= MIN_LINEAS
    en_plazo_txt = ("%s todavía en plazo" % N._plural(a["en_plazo"], "línea", "líneas")) if a.get("en_plazo") else ""
    if ex_ok:
        ex_val = _pct(a["exactitud"])
        ex_nota = _cambio(a["exactitud"], p["exactitud"], False, lambda x: "%d" % round(x), " pts") if ex_prev else \
            "%d contados · la anterior, muestra chica" % a["contados"]
    else:
        ex_val = '<span class="chica">muestra chica</span>' if a["contados"] else "—"
        ex_nota = ("%s; hacen falta %d" % (N._plural(a["contados"], "producto contado", "productos contados"), MIN_CONTADOS)) if a["contados"] else "&nbsp;"
    if wms_ok:
        wms_val = _pct(a["wms"])
        wms_nota = " · ".join(x for x in ((_cambio(a["wms"], p["wms"], False, lambda x: "%d" % round(x), " pts") if wms_prev else ""), en_plazo_txt) if x) or "&nbsp;"
    elif a["lineas"]:
        wms_val = '<span class="chica">muestra chica</span>'
        wms_nota = " · ".join(x for x in (N._plural(a["lineas"], "línea vencida", "líneas vencidas"), en_plazo_txt) if x)
    else:
        wms_val = '<span class="chica">%s</span>' % ("sin líneas vencidas" if a.get("en_plazo") else "sin compras")
        wms_nota = en_plazo_txt or "&nbsp;"
    tiles = [
        ("Pérdida de la semana", RP.e(RP.rd_corto(a["perdida"])), _cambio(a["perdida"], p and p["perdida"], True, RP.rd_corto),
         _mini([s["perdida"] for s in serie], RP.rd_corto)),
        ("Exactitud del inventario", ex_val, ex_nota,
         _mini([s["exactitud"] if s["contados"] >= MIN_CONTADOS else None for s in serie], _pct)),
        ("Compras en el WMS", wms_val, wms_nota,
         _mini([s["wms"] if s["lineas"] >= MIN_LINEAS else None for s in serie], _pct)),
        ("Faltantes sin resolver", RP.e(RP.rd_corto(d["abierta"])), "%s de cualquier semana" % N._plural(d["n_abiertos"], "faltante", "faltantes"),
         '<div class="mini-l"><span>Inventario %s</span><span>%.1f %%</span></div>' % (RP.e(RP.rd_corto(d["valor"])),
                                                                                    100.0 * d["abierta"] / d["valor"] if d["valor"] else 0)),
    ]
    tiles_html = "".join('<div class="tile"><div class="rotulo">%s</div><div class="valor">%s</div><div class="nota">%s</div>%s</div>' % t for t in tiles)
    etiquetas = '<div class="mini-l"><span>%s</span><span>sem. %d</span></div>' % (serie[0]["lunes"].strftime("%d/%m"), sem)
    decis = "".join("<li><div><b>%s</b><span>%s</span><em>%s</em></div></li>" % (RP.e(x["titulo"]), RP.e(x["detalle"]), RP.e(x["pregunta"]))
                    for x in d["decisiones"]) or "<li><div><b>No hay decisiones pendientes esta semana.</b></div></li>"
    filas = []
    for x in d["por_alm"]:
        filas.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            RP.e(x["nombre"]), RP.e(RP.rd_corto(x["perdida"])), RP.e(RP.rd_corto(x["abierta"])),
            exactitud_txt(x["contados"], x["exactitud"], MIN_CONTADOS_ALM),
            wms_txt(x["lineas"], x["wms"], x.get("en_plazo", 0)), RP.e(RP.rd_corto(x["valor"]))))
    filas.append('<tr class="total"><td>Total</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        RP.e(RP.rd_corto(a["perdida"])), RP.e(RP.rd_corto(d["abierta"])), exactitud_txt(a["contados"], a["exactitud"], MIN_CONTADOS),
        wms_txt(a["lineas"], a["wms"], a.get("en_plazo", 0)), RP.e(RP.rd_corto(d["valor"]))))
    tabla = ('<table class="alm"><thead><tr><th>Almacén</th><th>Pérdida de la semana</th><th>Sin resolver</th><th>Exactitud <small>(contados)</small></th>'
             '<th>Compras en WMS <small>(líneas)</small></th><th>Inventario</th></tr></thead><tbody>%s</tbody></table>' % "".join(filas))
    vig = "".join("<div><span>%s · %s</span><span>%s</span></div>" % (RP.e(q), N._plural(g[0], "caso", "casos"), RP.e(RP.rd_corto(g[1])))
                  for q, g in d["vigilar"][:5])
    for nombre, (n, rd, _) in d["espera"].items():
        vig += "<div><span>%s · %s · espera decisión</span><span>%s</span></div>" % (RP.e(nombre), N._plural(n, "caso", "casos"), RP.e(RP.rd_corto(rd)))
    if d["averias"]:
        vig += "<div><span>Averías y vencidos dados de baja en la semana (justificados)</span><span>%s</span></div>" % RP.e(RP.rd_corto(d["averias"]))
    cuerpo = """
<div class="pagina">
  <header>
    <div>
      <p class="ceja2">Reporte gerencial de la semana · Inventario</p>
      <h1>Semana {sem}</h1>
      <div class="sub">{rango} · Almacenes 101+102, 202 y 203 · comparada con las siete semanas anteriores</div>
    </div>
    <div class="corte"><b>Preparada el {preparada}</b>Datos: ERP {erp} · WMS {wms}</div>
  </header>

  <section class="resumen">{resumen}</section>

  <section>
    <div class="tiles">{tiles}</div>
    {etiquetas}
  </section>

  <section>
    <h2>Lo que hay que decidir</h2>
    <ol class="decisiones">{decisiones}</ol>
  </section>

  <section>
    <h2>Por almacén <span>· semana {sem}</span></h2>
    {tabla}
  </section>

  <section class="dos">
    <div><h2>A vigilar <span>· no es pérdida todavía</span></h2><div class="vigilar">{vigilar}</div></div>
    <div><h2>Cómo se mide</h2>
      <p class="gris" style="margin:0;font-size:7.8pt;color:var(--suave)"><b>Pérdida</b>: lo que un conteo cerrado con ajuste encontró de menos (en la semana en que se midió por primera vez, con su última medición) y los ajustes negativos sin justificación. {como_se_valora}.<br>
      <b>Exactitud</b>: conteos que cuadraron con el ERP (±1 unidad o 2 %); sin % con menos de {minc} contados ({mina} por almacén).<br>
      <b>Compras en el WMS</b>: líneas del ERP recibidas en el WMS, pasados sus {plazo} días hábiles; sin % con menos de {minl}. Optimar no cuenta.<br>
      <b>A vigilar</b>: operaciones abiertas que todavía no son pérdida.</p></div>
  </section>

  <footer><span>Cierre semanal ERP ↔ WMS · Reporte gerencial de la semana. Las cifras de semanas anteriores se recalculan con lo que se sabe hoy.</span><span>Página 1</span></footer>
</div>""".format(sem=sem, rango=RP.e(rango), preparada=RP.e(d["ahora"].strftime("%d/%m, %H:%M")), erp=RP.e(RP._hora(d["erp_ts"], d["ahora"].date())),
                  wms=RP.e(RP._hora(d["wms_ts"], d["ahora"].date())), resumen=" ".join(frases), tiles=tiles_html, etiquetas=etiquetas,
                  decisiones=decis, tabla=tabla, vigilar=vig or "<div><span>Nada abierto.</span><span></span></div>",
                  minc=MIN_CONTADOS, mina=MIN_CONTADOS_ALM, minl=MIN_LINEAS, plazo=D.PLAZO_WMS_DIAS,
                  como_se_valora=RP.e((lambda s: s[:1].upper() + s[1:])(d.get("como_se_valora") or D.AL_KARDEX)))
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Reporte gerencial · semana %d</title><style>%s%s%s</style></head><body>%s%s</body></html>'
            % (sem, RP.CSS, CSS, CSS_PROY, cuerpo, pagina_proyecciones(d)))


def ruta(lunes):
    return RP.SALIDA / ("gerencial_%d-W%02d.pdf" % lunes.isocalendar()[:2])


def main():
    p = argparse.ArgumentParser(description="El reporte gerencial de la semana")
    p.add_argument("--html", action="store_true", help="deja tambien el HTML al lado del PDF")
    p.add_argument("--semana", default=None, help="el lunes de la semana (AAAA-MM-DD); sin el, la ultima semana cerrada")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        d = datos(cur, ahora, dt.date.fromisoformat(a.semana) if a.semana else None)
        con.rollback()
    destino = RP.imprimir(pagina(d), ruta(d["lunes"]), a.html)
    s = d["actual"]
    print("%s · semana del %s · pérdida %s · exactitud %s · compras en WMS %s · abierta %s"
          % (destino, d["lunes"].strftime("%d/%m"), RP.rd(s["perdida"]), _pct(s["exactitud"]), _pct(s["wms"]), RP.rd(d["abierta"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
