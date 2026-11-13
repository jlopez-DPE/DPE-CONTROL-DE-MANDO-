# -*- coding: utf-8 -*-
"""
graficas.py - Las graficas de los reportes gerenciales, en SVG dentro del HTML.

Funciones puras: reciben numeros y devuelven el SVG como texto. Edge las
imprime en el PDF sin pedir nada a internet. Los colores salen de las
variables de reporte.CSS (--dato, --dato-claro, --rojo, --linea, --suave).

Cada grafica se pide con su tamano en milimetros: una unidad del dibujo mide
0.3 mm, asi el texto sale del mismo tamano (unos 7 puntos) en una grafica de
media pagina que en una de pagina entera.

    barras(...)   la historia en barras, la franja de un periodo tipico y los
                  periodos que vienen como barras punteadas con su rango. Una
                  barra que se sale de la escala se corta con su valor encima:
                  una semana de RD$ 641k no aplasta a las de RD$ 7k.
    linea(...)    la historia en puntos, la recta de la tendencia (si es clara)
                  y la franja de lo que se espera en los periodos que vienen.
"""
import html

import proyeccion as PR

MM = 0.3                         # milimetros por unidad del dibujo
IZQ, DER, ARR, ABA = 4, 4, 16, 16


def _e(x):
    return html.escape("" if x is None else str(x))


def _lienzo(mm):
    return round(mm[0] / MM), round(mm[1] / MM)


def _svg(w, h, mm, partes):
    return ('<svg class="grafica" viewBox="0 0 %d %d" width="%.1fmm" height="%.1fmm" xmlns="http://www.w3.org/2000/svg" '
            'font-family="Bahnschrift, Segoe UI, Arial, sans-serif">%s</svg>' % (w, h, mm[0], mm[1], "".join(partes)))


def _etiquetas(etiquetas, x, h):
    paso = 1 if len(etiquetas) <= 9 else 2
    return ['<text x="%.1f" y="%d" font-size="7.5" text-anchor="middle" fill="var(--suave)">%s</text>' % (x(i), h - 4, _e(t))
            for i, t in enumerate(etiquetas) if (len(etiquetas) - 1 - i) % paso == 0]


def escala(valores, extra=()):
    """El tope de la escala de barras: holgado para lo tipico y lo proyectado, sin que una semana enorme lo decida."""
    xs = [float(v) for v in valores if v is not None and v > 0]
    ex = [float(v) for v in extra if v]
    if not xs and not ex:
        return 1.0
    base = PR.cuantil(xs, .8) * 1.6 if xs else 0.0
    tope = max(base, max(ex) * 1.15 if ex else 0.0, 1.0)
    # Solo se corta lo que de verdad se sale: una barra apenas por encima del tope estira la escala.
    if xs and max(xs) <= tope * 1.3:
        tope = max(tope, max(xs) * 1.05)
    return tope


def barras(valores, etiquetas, formato, mm=(180, 45), futuros=0, proyeccion=None, banda=None,
           rotulo_banda="típico", rotulo_futuro="lo que viene"):
    """
    valores     la historia (None = sin dato)
    etiquetas   una por valor (con muchas, una de cada dos)
    formato     numero -> texto corto
    futuros     cuantos periodos proyectados dibujar a la derecha
    proyeccion  (central, bajo, alto) de cada periodo futuro
    banda       (bajo, alto) de un periodo tipico, como franja sobre la historia
    """
    w, h = _lienzo(mm)
    n = len(valores) + futuros
    if n == 0:
        return ""
    tope = escala(valores, list(banda or ()) + (list(proyeccion[:3]) if proyeccion else []))
    ancho = (w - IZQ - DER) / n
    util = h - ARR - ABA

    def y(v):
        return ARR + util * (1 - min(max(float(v), 0.0), tope) / tope)

    def xc(i):
        return IZQ + ancho * i + ancho / 2

    partes = []
    x_hist = IZQ + ancho * len(valores)
    if banda:
        y1, y2 = y(banda[1]), y(banda[0])
        partes.append('<rect x="%d" y="%.1f" width="%.1f" height="%.1f" fill="var(--panel)" stroke="var(--linea)" stroke-width=".6"/>'
                      % (IZQ, y1, x_hist - IZQ, max(1.0, y2 - y1)))
        partes.append('<text x="%d" y="%.1f" font-size="7.5" fill="var(--suave)">%s</text>' % (IZQ + 2, y1 - 2, _e(rotulo_banda)))
    for i, v in enumerate(valores):
        bw = ancho * .62
        x = xc(i) - bw / 2
        if v is None:
            partes.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--linea)" stroke-dasharray="2 2"/>' % (x, x + bw, h - ABA, h - ABA))
            continue
        top = y(v)
        color = "var(--dato)" if i == len(valores) - 1 else "var(--dato-claro)"
        partes.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" rx="1"/>' % (x, top, bw, max(.8, h - ABA - top), color))
        if float(v) > tope:      # cortada: una muesca blanca y el valor encima
            partes.append('<path d="M%.1f %.1f l%.1f -3 l%.1f 3" fill="none" stroke="#fff" stroke-width="1.6"/>' % (x, top + 6, bw / 2, bw / 2))
            partes.append('<text x="%.1f" y="%.1f" font-size="7.5" text-anchor="middle" fill="var(--rojo)" font-weight="600">%s</text>'
                          % (xc(i), top - 3, _e(formato(v))))
    if futuros and proyeccion:
        c, b, a = proyeccion[:3]
        for j in range(futuros):
            bw = ancho * .62
            x = xc(len(valores) + j) - bw / 2
            partes.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="var(--dato)" stroke-dasharray="3 2" rx="1"/>'
                          % (x, y(c), bw, max(.8, h - ABA - y(c))))
            partes.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="var(--dato)" stroke-width="1.2"/>' % (xc(len(valores) + j), xc(len(valores) + j), y(a), y(b)))
        partes.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="var(--linea)" stroke-dasharray="1 2"/>' % (x_hist, x_hist, ARR - 8, h - ABA))
        partes.append('<text x="%.1f" y="%d" font-size="7.5" fill="var(--suave)">%s</text>' % (x_hist + 2, ARR - 8, _e(rotulo_futuro)))
    partes += _etiquetas(etiquetas, xc, h)
    partes.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="var(--tinta)" stroke-width=".8"/>' % (IZQ, w - DER, h - ABA, h - ABA))
    return _svg(w, h, mm, partes)


def linea(valores, etiquetas, formato, mm=(90, 40), futuros=0, proyeccion=None, piso=0.0, techo=100.0, tendencia=None):
    """
    La historia en puntos unidos, entre piso y techo (un porcentaje: 0 a 100).
    Con `tendencia` clara ({pendiente, ordenada}), su recta punteada hasta el
    final; con `proyeccion` (central, bajo, alto), la franja de los periodos que vienen.
    """
    w, h = _lienzo(mm)
    n = len(valores) + futuros
    if n == 0:
        return ""
    ancho = (w - IZQ - DER) / n
    util = h - ARR - ABA

    def y(v):
        v = min(max(float(v), piso), techo)
        return ARR + util * (1 - (v - piso) / ((techo - piso) or 1))

    def x(i):
        return IZQ + ancho * i + ancho / 2

    partes = []
    for ref in (piso + (techo - piso) * .5, techo):
        partes.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--linea)" stroke-width=".5"/>' % (IZQ, w - DER, y(ref), y(ref)))
        partes.append('<text x="%d" y="%.1f" font-size="7" fill="var(--tenue)">%s</text>' % (IZQ, y(ref) - 2, _e(formato(ref))))
    if futuros and proyeccion:
        c, b, a = proyeccion[:3]
        x0 = IZQ + ancho * len(valores)
        partes.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="var(--panel)" stroke="var(--linea)" stroke-width=".6"/>'
                      % (x0, y(a), ancho * futuros, max(1.0, y(b) - y(a))))
        partes.append('<line x1="%.1f" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--dato)" stroke-dasharray="3 2" stroke-width="1.2"/>'
                      % (x0, w - DER, y(c), y(c)))
        partes.append('<text x="%.1f" y="%.1f" font-size="7.5" fill="var(--dato)" font-weight="600">%s</text>'
                      % (x0 + 2, max(ARR - 2, y(a) - 3), _e(formato(c))))
    if tendencia and tendencia.get("clara"):
        fin = len(valores) - 1 + futuros
        partes.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="var(--suave)" stroke-dasharray="4 3" stroke-width=".9"/>'
                      % (x(0), x(fin), y(tendencia["ordenada"]), y(tendencia["pendiente"] * fin + tendencia["ordenada"])))
    puntos = [(x(i), y(v)) for i, v in enumerate(valores) if v is not None]
    if len(puntos) > 1:
        partes.append('<polyline points="%s" fill="none" stroke="var(--dato)" stroke-width="1.5"/>' % " ".join("%.1f,%.1f" % p for p in puntos))
    for k, (px, py) in enumerate(puntos):
        partes.append('<circle cx="%.1f" cy="%.1f" r="%s" fill="var(--dato)"/>' % (px, py, "2.8" if k == len(puntos) - 1 else "1.8"))
    if puntos:
        v_ult = [v for v in valores if v is not None][-1]
        partes.append('<text x="%.1f" y="%.1f" font-size="8" text-anchor="middle" fill="var(--tinta)" font-weight="600">%s</text>'
                      % (puntos[-1][0], max(ARR - 4, puntos[-1][1] - 6), _e(formato(v_ult))))
    partes += _etiquetas(etiquetas, x, h)
    partes.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="var(--tinta)" stroke-width=".8"/>' % (IZQ, w - DER, h - ABA, h - ABA))
    return _svg(w, h, mm, partes)
