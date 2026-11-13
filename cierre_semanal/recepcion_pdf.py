# -*- coding: utf-8 -*-
"""
recepcion_pdf.py - La pagina «Recepcion» de los tres PDF gerenciales (etapa 6, F4; plan, seccion 4).

Una pagina carta que se agrega al final del gerencial del dia (reporte.py), de la semana (direccion.py) y del mes
(mensual.py), con las tres partes del cierre de gerencia: como cerro el periodo, decisiones para usted y lo que viene. En
la semana y el mes cada cifra dice su cambio contra el periodo anterior. Los numeros son los de recepcion_cierre.datos():
los mismos del mensaje del bot.

Los PDF operativos no cambian: van sin montos y la recepcion ya la ve el almacen en su bot.

    agregar(html, d, tipo, numero)   el HTML del reporte con la pagina al final (tipo: dia, semana o mes)
    activa(cur)                      recepcion.pagina_pdf = 1 (nace en 0: se revisa antes con entrega.py --mostrar --con-recepcion)

    python recepcion_pdf.py                  la pagina sola de hoy, en data/cierre/recepcion_AAAA-MM-DD.pdf (no manda nada)
    python recepcion_pdf.py --semana         la de la semana anterior
    python recepcion_pdf.py --mes            la del mes anterior
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B                  # noqa: E402
import mensajes_auditoria as M    # noqa: E402
import notificar as N             # noqa: E402
import recepcion_cierre as RC     # noqa: E402
import reglas as R                # noqa: E402
import reporte as RP              # noqa: E402

TOP = 8             # renglones de cada tabla
TOP_DECISIONES = 5  # decisiones que se listan
PERIODO = {"dia": ("del día", "el día", "ayer"), "semana": ("de la semana", "la semana", "la semana anterior"), "mes": ("del mes", "el mes", "el mes anterior")}

CSS = """
/* La pagina de recepcion (F4): las tres partes del cierre de gerencia. Usa las variables de reporte.CSS. */
.pagina + .pagina { break-before: page; }
.pagina.rec { display: grid; gap: 3.6mm; grid-template-columns: minmax(0, 1fr); }
.rec .ceja { color: var(--dato); }
.rec-tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 3mm; }
.rec-tile { border: .8pt solid var(--linea); border-radius: 2mm; padding: 2.6mm 3.2mm 2.2mm; display: grid; gap: .6mm; align-content: start; }
.rec-tile .rotulo { font-size: 7.2pt; color: var(--suave); text-transform: uppercase; letter-spacing: .08em; font-family: var(--f-titulo); }
.rec-tile .valor { font-family: var(--f-titulo); font-weight: 600; font-size: 17pt; line-height: 1.1; }
.rec-tile .nota { font-size: 7.6pt; color: var(--suave); }
.rec-tile .cambio { font-size: 7.6pt; color: var(--suave); min-height: 3.2mm; }
table.rec-t td, table.rec-t th { text-align: right; }
table.rec-t td:first-child, table.rec-t th:first-child { text-align: left; }
table.rec-t td { font-family: var(--f-titulo); font-variant-numeric: tabular-nums; }
table.rec-t td:first-child { font-family: var(--f-texto); max-width: 70mm; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
table.rec-t td.cero { color: var(--tenue); }
.rec-dos table.rec-t { table-layout: fixed; }
.rec-dos table.rec-t th:first-child { width: 46%; }
.rec-dos table.rec-t td:first-child { max-width: none; }
.rec-dos table.rec-t th { white-space: normal; }
.rec-dos { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr); gap: 6mm; align-items: start; }
.rec-dec { counter-reset: d; display: grid; gap: 1.8mm; margin: 0; padding: 0; list-style: none; }
.rec-dec li { counter-increment: d; display: grid; grid-template-columns: 7mm minmax(0, 1fr); gap: 2mm; align-items: start; }
.rec-dec li::before { content: counter(d); font-family: var(--f-titulo); font-weight: 600; font-size: 10pt; color: #fff; background: var(--tinta);
  width: 6mm; height: 6mm; border-radius: 50%; display: grid; place-items: center; }
.rec-dec b { display: block; font-weight: 600; font-size: 9.4pt; }
.rec-dec span { display: block; color: var(--suave); font-size: 8pt; }
.rec h3 { font-family: var(--f-titulo); font-weight: 600; font-size: 8.6pt; margin: 2.4mm 0 1mm; color: var(--dato); }
.rec h3:first-of-type { margin-top: 0; }
.rec ul.cam { margin: 0; padding: 0; list-style: none; display: grid; gap: .8mm; }
.rec ul.cam li { display: grid; grid-template-columns: 11mm minmax(0, 1fr); gap: 2mm; font-size: 8.2pt; }
.rec ul.cam li b { font-family: var(--f-titulo); font-weight: 600; }
.rec p.bien, .rec p.mas { margin: 0; color: var(--suave); }
.rec p.mas { font-size: 7.8pt; margin-top: 1mm; }
"""


def activa(cur):
    return str(R.parametro(cur, "recepcion.pagina_pdf", "0")).strip() == "1"


def _cambio(actual, previa, menos_es_mejor, formato, contra):
    """«▲ RD$ 12k vs. la semana anterior», en rojo si empeora y en verde si mejora."""
    if actual is None or previa is None:
        return "&nbsp;"
    d = float(actual) - float(previa)
    if abs(d) < 0.5:
        return "igual que %s" % RP.e(contra)
    mejor = (d < 0) == menos_es_mejor
    return '<span class="%s">%s %s</span> vs. %s' % ("baja" if mejor else "sube", "▲" if d > 0 else "▼", RP.e(formato(abs(d))), RP.e(contra))


def _celda(n, formato=N._n):
    return '<td class="cero">—</td>' if not n else "<td>%s</td>" % RP.e(formato(n))


def _rango(d, tipo):
    if tipo == "mes":
        return "%s de %d" % (M.nombre_mes(d["desde"]).capitalize(), d["desde"].year)
    if tipo == "semana":
        return "Semana %d · del %s al %s" % (d["desde"].isocalendar()[1], d["desde"].strftime("%d/%m"), d["hasta"].strftime("%d/%m"))
    if d["desde"] == d["hasta"]:
        return RP._fecha_larga(d["hasta"])
    return "Del %s al %s" % (d["desde"].strftime("%d/%m"), d["hasta"].strftime("%d/%m"))


def pagina(d, tipo="dia", numero=2):
    """El <div class="pagina rec"> de un periodo. d: recepcion_cierre.datos(); tipo: dia, semana o mes."""
    del_p, el_p, contra = PERIODO[tipo]
    c, x, v, p = d["cerro"], d["decisiones"], d["viene"], d.get("previo")
    con_previo = bool(p) and tipo != "dia"

    def cambio(actual, previa, menos_es_mejor, formato):
        return _cambio(actual, previa, menos_es_mejor, formato, contra) if con_previo else "&nbsp;"

    pt, ptp = c["patio"], (p or {}).get("patio") or {}
    dif, difp = c["diferencias"], (p or {}).get("diferencias") or {}
    tiles = [("Recepciones", N._n(c["recepciones"]), M._por_almacen(c["por_almacen"]) or "ninguna por el servicio",
              cambio(c["recepciones"], (p or {}).get("recepciones"), False, N._n)),
             ("Faltó en entregas incompletas", RP.rd_corto(c["rd_falta"]),
              "%s de %s" % (N._plural(c["incompletas"], "incompleta", "incompletas"), N._plural(c["recepciones"], "recepción", "recepciones")),
              cambio(c["rd_falta"], (p or {}).get("rd_falta"), True, RP.rd_corto)),
             ("Diferencias confirmadas", RP.rd_corto(dif["rd"]),
              N._plural(dif["n"], "producto", "productos") + ((" · %s" % N._plural(dif["menores"], "menor aparte", "menores aparte")) if dif["menores"] else ""),
              cambio(dif["rd"], difp.get("rd"), True, RP.rd_corto)),
             ("Camión en patio", M.minutos(pt["mediana_min"]) if pt["n"] else "—",
              ("mediana · máximo %s · %s" % (M.minutos(pt["max_min"]), N._plural(pt["n"], "camión", "camiones")) if pt["n"] else "sin camiones con salida")
              + ((" · %s sin salida" % N._n(pt["sin_salida"])) if pt["sin_salida"] else ""),
              cambio(pt["mediana_min"], ptp.get("mediana_min"), True, M.minutos))]
    tiles_html = "".join('<div class="rec-tile"><div class="rotulo">%s</div><div class="valor">%s</div><div class="nota">%s</div><div class="cambio">%s</div></div>'
                         % (RP.e(a), RP.e(b), RP.e(n), ch) for a, b, n, ch in tiles)

    # Como cerro: las entregas por proveedor.
    if c["proveedores"]:
        filas = "".join("<tr><td>%s</td><td>%s</td>%s%s%s%s%s</tr>" % (
            RP.e(q["proveedor"]), N._n(q["recepciones"]), _celda(q["incompletas"]), _celda(q["rd_falta"], RP.rd), _celda(q["con_sobrante"]),
            _celda(q["rd_averia"], RP.rd), _celda(q["devueltas"])) for q in c["proveedores"][:TOP])
        tabla = ('<table class="rec-t"><thead><tr><th>Proveedor</th><th>Recepciones</th><th>Incompletas</th><th>Faltó</th><th>Con sobrante</th>'
                 '<th>Averías</th><th>Líneas devueltas</th></tr></thead><tbody>%s</tbody></table>' % filas)
        if len(c["proveedores"]) > TOP:
            tabla += '<p class="mas">… y %s más.</p>' % N._plural(len(c["proveedores"]) - TOP, "proveedor", "proveedores")
    else:
        tabla = '<p class="bien">En %s no se recibió nada por el servicio de recepción.</p>' % RP.e(el_p)

    # Decisiones para usted.
    items = []
    for a in x["ajustes"]:
        items.append(("Aprobar ajuste de %s" % RP.rd(a["monto"]),
                      " · ".join(q for q in (RP._corto_producto(a["producto"], 44), "cantidad %s" % "{:g}".format(a["cantidad"]), a["rec"],
                                             ("propuesto hace %s" % N._plural(a["dias"], "día", "días")) if a["dias"] else "propuesto hoy" if a["dias"] == 0 else "",
                                             ("por %s" % a["propuso"]) if a["propuso"] else "") if q)))
    for r in x["repetidas"]:
        items.append(("%s: %d entregas incompletas en %d días" % (r["proveedor"][:44], r["n"], r["dias"]),
                      "faltó %s en total%s" % (RP.rd(r["rd_falta"]), (" · la última, el %s" % r["ultima"].strftime("%d/%m")) if r["ultima"] else "")))
    for i in x["investigaciones"]:
        items.append(("Investigación vencida: %s" % RP._corto_producto(i["producto"], 40),
                      " · ".join(q for q in ("venció el %s" % i["vence"].strftime("%d/%m"), i["rec"], "almacén %s" % i["almacen"] if i["almacen"] else "") if q)))
    if items:
        decis = '<ol class="rec-dec">%s</ol>' % "".join("<li><div><b>%s</b><span>%s</span></div></li>" % (RP.e(a), RP.e(b)) for a, b in items[:TOP_DECISIONES])
        if len(items) > TOP_DECISIONES:
            decis += '<p class="mas">… y %s más.</p>' % N._n(len(items) - TOP_DECISIONES)
    else:
        decis = '<p class="bien">Nada de la recepción espera su decisión.</p>'

    # Lo que viene.
    if v["agenda"]:
        cam = "".join("<li><b>%s</b><span>%s</span></li>" % (
            RP.e(a["almacen"]), RP.e(" · ".join(q for q in (a["proveedor"][:40], a["hora"] or a["franja"],
                                                            {"acordada": "cita acordada", "oc": "por su OC", "habitual": "día habitual", "viaje": "avisó que viene"}.get(a["origen"], a["origen"])) if q)))
                      for a in v["agenda"][:TOP])
        camiones = '<ul class="cam">%s</ul>' % cam
        if len(v["agenda"]) > TOP:
            camiones += '<p class="mas">… y %s más.</p>' % N._n(len(v["agenda"]) - TOP)
    else:
        camiones = '<p class="bien">Sin camiones en la agenda.</p>'
    if v["oc_proveedores"]:
        filas = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            RP.e(q["proveedor"]), N._n(q["n"]), RP.e(N._plural(q["mas_vieja_dias"], "día", "días")),
            RP.e(N._plural(round(q["plazo_dias"]), "día", "días") + ("" if q["con_historial"] else " *"))) for q in v["oc_proveedores"][:TOP])
        ocs = ('<table class="rec-t"><thead><tr><th>Proveedor</th><th>OC</th><th>La más vieja</th><th>Su plazo</th></tr></thead><tbody>%s</tbody></table>' % filas)
        resto = len(v["oc_proveedores"]) - TOP
        ocs += '<p class="mas">%s%s de %s.%s</p>' % (
            ("… y %s más. " % N._plural(resto, "proveedor", "proveedores")) if resto > 0 else "",
            N._plural(v["oc_atrasadas"], "OC atrasada", "OC atrasadas"), N._plural(len(v["oc_proveedores"]), "proveedor", "proveedores"),
            (" Aparte, %s (entrega parcial)." % RP.e(v["oc_saldo_txt"])) if v["oc_saldo"] else "")
    else:
        ocs = '<p class="bien">Ninguna OC atrasada.%s</p>' % ((" %s (entrega parcial)." % RP.e(v["oc_saldo_txt"]).capitalize()) if v["oc_saldo"] else "")

    return """
<div class="pagina rec">
  <header>
    <div>
      <p class="ceja">Cierre semanal ERP ↔ WMS · Reporte gerencial {del_p} · Recepción</p>
      <h1>Recepción de mercancía</h1>
      <div class="sub">{rango} · lo que entró por el servicio de recepción: turno con QR, conteo a ciegas y entrega confirmada</div>
    </div>
    <div class="corte"><b>Datos de las {corte}</b>servicio de recepción y OC del SIC</div>
  </header>

  <section class="rec-tiles">{tiles}</section>

  <section>
    <h2>Cómo cerró {el_p} <span>· las entregas por proveedor</span></h2>
    {tabla}
  </section>

  <section class="rec-dos">
    <div>
      <h2>Decisiones para usted <span>· lo que hoy espera a gerencia</span></h2>
      {decis}
    </div>
    <div>
      <h2>Lo que viene</h2>
      <h3>Camiones esperados el {manana}</h3>
      {camiones}
      <h3>OC atrasadas por proveedor</h3>
      {ocs}
    </div>
  </section>

  <footer>
    <span>Faltó: lo que la OC esperaba y no llegó, al costo de la OC. Diferencia confirmada: lo que el recuento del estante confirmó contra el SIC. Camión en patio: de la atención a la salida. OC atrasada: sin ninguna entrada en el SIC y con más días que el plazo de su proveedor (el que cumple 9 de cada 10 veces; * 15 días si no tiene historial); no cuentan las de más de 180 días ni las de importación. Lo marcado como prueba no cuenta.</span>
    <span>Página {numero}</span>
  </footer>
</div>""".format(del_p=RP.e(del_p), el_p=RP.e(el_p), rango=RP.e(_rango(d, tipo)), corte=RP.e(d["ahora"].strftime("%H:%M")), tiles=tiles_html, tabla=tabla,
                 decis=decis, manana=RP.e(M._dia(v["manana"])), camiones=camiones, ocs=ocs, numero=numero)


def agregar(html_txt, d, tipo="dia", numero=2):
    """El HTML de un reporte gerencial con la pagina de recepcion al final. Si el reporte no tiene la forma esperada, lo devuelve igual."""
    cola = "</body></html>"
    if not html_txt.rstrip().endswith(cola) or "</style>" not in html_txt:
        return html_txt
    cuerpo = html_txt.rstrip()[:-len(cola)]
    return cuerpo.replace("</style>", CSS + "</style>", 1) + pagina(d, tipo, numero) + cola


def sola(d, tipo="dia"):
    """La pagina sola, como documento: para mirarla sin armar el gerencial entero."""
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Recepción · %s</title><style>%s%s</style></head><body>%s</body></html>'
            % (RP.e(_rango(d, tipo)), RP.CSS, CSS, pagina(d, tipo, 1)))


def datos_de(cur, ahora, tipo="dia", desde=None, hasta=None):
    """recepcion_cierre.datos() del periodo de un gerencial: el dia (o desde..hasta), la semana anterior o el mes anterior."""
    hoy = ahora.date()
    if tipo == "semana" and not desde:
        desde, hasta = RC.semana_anterior(hoy)
    elif tipo == "mes" and not desde:
        desde, hasta = RC.mes_anterior(hoy)
    desde, hasta = desde or hoy, hasta or hoy
    return RC.datos(cur, desde, hasta, ahora, previo=RC.periodo_previo(desde, hasta) if tipo != "dia" else None)


def main():
    p = argparse.ArgumentParser(description="La pagina de recepcion de los PDF gerenciales, sola")
    p.add_argument("--semana", action="store_true", help="la de la semana anterior")
    p.add_argument("--mes", action="store_true", help="la del mes anterior")
    p.add_argument("--html", action="store_true", help="deja tambien el HTML al lado del PDF")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    tipo = "mes" if a.mes else "semana" if a.semana else "dia"
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        d = datos_de(cur, ahora, tipo)
        con.rollback()
    destino = RP.imprimir(sola(d, tipo), RP.SALIDA / ("recepcion_%s%s.pdf" % (d["desde"].isoformat(), "" if tipo == "dia" else "_" + tipo)), a.html)
    print("%s · %s · %d recepciones · faltó %s · %d OC atrasadas" % (destino, _rango(d, tipo), d["cerro"]["recepciones"], RP.rd(d["cerro"]["rd_falta"]),
                                                                    d["viene"]["oc_atrasadas"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
