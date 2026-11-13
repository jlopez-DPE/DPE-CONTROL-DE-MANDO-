# -*- coding: utf-8 -*-
"""
tablero.py - Tablero de una pagina, para gerencia.

Reglas de este archivo:
  - El dinero va primero.
  - Cada bloque responde "y entonces que hago".
  - Nada de metodologia: eso vive en el Excel y en el codigo.
  - Si una linea no cambia una decision, se corta.
"""
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import config

CSS = """
:root{--paper:#FAFAF8;--surface:#FFF;--surface-2:#F2F3F1;--ink:#131A21;--ink-2:#4A5560;
--ink-3:#7E8992;--rule:#E3E5E3;--blue:#0369A1;--orange:#BC5215;--purple:#6B4CB8;
--critical:#A62B1F;--good:#2E6B4F;--crit-bg:#F7EBE9;--blue-bg:#E7F0F6;--purple-bg:#EFEBF8;
--good-bg:#E9F1ED;
--f-d:"Archivo","Helvetica Neue",Arial,sans-serif;--f-b:"Source Serif 4",Georgia,serif;
--f-m:"IBM Plex Mono",ui-monospace,Menlo,monospace}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){--paper:#14171A;--surface:#1B1F23;
--surface-2:#22272C;--ink:#E8EBEC;--ink-2:#A9B3BA;--ink-3:#79848C;--rule:#2A3036;
--blue:#2E90C9;--orange:#D0713A;--purple:#8C74D9;--critical:#E4796A;--good:#63A98A;
--crit-bg:#2B1E1C;--blue-bg:#16242D;--purple-bg:#211D2E;--good-bg:#1A2622}}
:root[data-theme="dark"]{--paper:#14171A;--surface:#1B1F23;--surface-2:#22272C;--ink:#E8EBEC;
--ink-2:#A9B3BA;--ink-3:#79848C;--rule:#2A3036;--blue:#2E90C9;--orange:#D0713A;
--purple:#8C74D9;--critical:#E4796A;--good:#63A98A;--crit-bg:#2B1E1C;--blue-bg:#16242D;
--purple-bg:#211D2E;--good-bg:#1A2622}
*{box-sizing:border-box}
body{background:var(--paper);color:var(--ink);font-family:var(--f-b);font-size:16px;
line-height:1.5;margin:0;padding:0 1.1rem 3.5rem;-webkit-font-smoothing:antialiased}
.wrap{max-width:52rem;margin:0 auto}
h1,h2,.n,.pill,th,.acc-t{font-family:var(--f-d)}
h1{font-size:clamp(1.7rem,4vw,2.3rem);line-height:1.05;font-weight:700;
letter-spacing:-.02em;margin:0 0 .35rem}
h2{font-size:1.15rem;font-weight:600;margin:0 0 .8rem;letter-spacing:-.01em}
p{margin:0 0 .75rem}
header{padding:2.6rem 0 1.6rem}
.sub{color:var(--ink-2);font-size:1rem;margin:0}
.eyebrow{font-family:var(--f-m);font-size:.65rem;letter-spacing:.12em;
text-transform:uppercase;color:var(--ink-3);display:block;margin-bottom:.4rem}
section{padding:1.7rem 0 0;border-top:1px solid var(--rule);margin-top:1.7rem}

/* dinero */
.plata{display:grid;gap:1px;background:var(--rule);border:1px solid var(--rule);
border-radius:4px;overflow:hidden;margin-bottom:1rem}
@media(min-width:620px){.plata{grid-template-columns:repeat(3,1fr)}}
.pz{background:var(--surface);padding:.9rem 1rem}
.pz .l{font-size:.74rem;color:var(--ink-3);line-height:1.3;margin-bottom:.3rem}
.pz .n{font-size:1.5rem;font-weight:700;letter-spacing:-.02em;line-height:1;
font-variant-numeric:tabular-nums}
.pz .c{font-size:.74rem;color:var(--ink-2);margin-top:.3rem;line-height:1.35}
.rojo{color:var(--critical)}.azul{color:var(--blue)}.gris{color:var(--ink)}

/* acciones */
.acc{display:grid;grid-template-columns:auto 1fr auto;gap:.7rem 1rem;
align-items:baseline;background:var(--surface);border:1px solid var(--rule);
border-radius:4px;padding:.8rem 1rem;margin-bottom:.5rem}
.acc-i{font-family:var(--f-m);font-size:.8rem;font-weight:600;color:var(--ink-3)}
.acc-t{font-weight:600;font-size:.95rem;line-height:1.35}
.acc-d{grid-column:2;font-size:.85rem;color:var(--ink-2);line-height:1.45;margin:0}
.acc-v{font-family:var(--f-m);font-size:.85rem;font-weight:600;white-space:nowrap;
font-variant-numeric:tabular-nums;text-align:right}

/* tablas compactas */
.tw{overflow-x:auto;border:1px solid var(--rule);border-radius:4px;
background:var(--surface);margin:.9rem 0}
table{border-collapse:collapse;width:100%;font-size:.85rem;min-width:23rem}
th{font-size:.64rem;letter-spacing:.07em;text-transform:uppercase;font-weight:600;
color:var(--ink-3);text-align:left;padding:.5rem .7rem;background:var(--surface-2);
border-bottom:1px solid var(--rule);white-space:nowrap}
td{padding:.48rem .7rem;border-bottom:1px solid var(--rule);color:var(--ink-2);
line-height:1.35}
tbody tr:last-child td{border-bottom:0}
td.m{font-family:var(--f-m);font-variant-numeric:tabular-nums;color:var(--ink);
white-space:nowrap;text-align:right}
td.k{color:var(--ink);font-weight:500}
.pill{font-family:var(--f-m);font-size:.6rem;font-weight:600;letter-spacing:.05em;
padding:.15rem .38rem;border-radius:2px;text-transform:uppercase;white-space:nowrap}
.p-inv{background:var(--crit-bg);color:var(--critical)}
.p-med{background:var(--purple-bg);color:var(--purple)}
.p-ok{background:var(--good-bg);color:var(--good)}
.nota{font-size:.82rem;color:var(--ink-2);line-height:1.45;margin:.7rem 0 0}
footer{margin-top:2.2rem;padding-top:1rem;border-top:1px solid var(--rule);
font-family:var(--f-m);font-size:.7rem;color:var(--ink-3);line-height:1.6}
"""


def _e(t):
    return html.escape(str(t)) if t is not None else ""


def _m(v, dec=0):
    try:
        return f"{float(v):,.{dec}f}"
    except (TypeError, ValueError):
        return "—"


def _rd(v):
    try:
        f = float(v)
        return f"RD$ {f/1e6:,.2f}M" if abs(f) >= 1e6 else f"RD$ {f:,.0f}"
    except (TypeError, ValueError):
        return "—"


def _nom(s, n=34):
    s = str(s or "").strip().rstrip("-").strip()
    return s[:n] + ("…" if len(s) > n else "")


def construir(meta, dinero, acciones, tablas, ruta=None):
    ruta = Path(ruta or (config.OUTPUT_DIR / "Tablero.html"))

    plata = "".join(
        f'<div class="pz"><div class="l">{_e(d["etiqueta"])}</div>'
        f'<div class="n {d["tono"]}">{_e(d["valor"])}</div>'
        f'<div class="c">{d["nota"]}</div></div>' for d in dinero)

    acc = "".join(
        f'<div class="acc"><span class="acc-i">{i}</span>'
        f'<span class="acc-t">{_e(a["titulo"])}</span>'
        f'<span class="acc-v {a.get("tono","gris")}">{_e(a["valor"])}</span>'
        f'<p class="acc-d">{a["detalle"]}</p></div>'
        for i, a in enumerate(acciones, 1))

    doc = f"""<title>Inventario · Tablero Gerencial</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;700&family=IBM+Plex+Mono:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap">
<style>{CSS}</style>
<div class="wrap">

<header>
  <span class="eyebrow">Inventario · {_e(meta['Generado'])}</span>
  <h1>Dónde está el dinero</h1>
  <p class="sub">{_e(meta['Conteos'])} conteos · {_e(meta['Periodo'])} ·
  almacenes 101, 202, 203 y Optimar</p>
</header>

<section style="border-top:0;margin-top:0;padding-top:0">
  {plata}
  <p class="nota">Son tres problemas distintos y se arreglan de forma distinta.
  Sumarlos en una sola cifra de «descuadre» es lo que ha impedido atacarlos.</p>
</section>

<section>
  <span class="eyebrow">Esta semana</span>
  <h2>Qué hacer</h2>
  {acc}
</section>

{tablas}

<footer>
  Base: {_e(meta['Lineas aptas (cantidad)'])} líneas de conteo utilizables de
  {_e(meta['Lineas de detalle'])} · {_e(meta['Productos en catalogo'])} productos ·
  kardex del ERP con {_e(meta.get('Movimientos kardex','—'))} movimientos<br>
  El detalle por producto y la evidencia de cada caso están en el Excel.
</footer>

</div>"""
    ruta.write_text(doc, encoding="utf-8")
    return ruta


# ------------------------------------------------------------------
# Tablas compactas
# ------------------------------------------------------------------
def tabla_traslados(m, contra=None, n=6):
    """
    Los huerfanos, con la lectura de cada uno.

    "Falta la salida" y "la salida existe y no contabilizo" mandan a sitios
    distintos: el primero a buscar mercancia en el almacen, el segundo a
    cerrar un documento. La diferencia la pone contrapartida_abierta(), que
    busca donde el kardex no llega.
    """
    if m is None or m.empty:
        return ""
    doc = {}
    if contra is not None and len(contra):
        for r in contra.itertuples():
            if r.lectura == "existe y no contabilizo" and r.contraparte:
                doc[str(r.MovimientoID)] = str(r.contraparte)

    def _que(r):
        d = doc.get(str(r.MovimientoID))
        if d:
            return f"el documento {d} existe, sin contabilizar"
        return "falta la salida" if "SALIDA" in r.falta else "falta la entrada"

    filas = "".join(
        f'<tr><td class="m">{_e(r.MovimientoID)}</td>'
        f'<td class="m">{r.Fecha:%d/%m/%y}</td>'
        f'<td class="m">{int(r.AlmacenID)}</td>'
        f'<td class="k">{_e(_que(r))}</td>'
        f'<td class="m">{_m(r.unidades)}</td>'
        f'<td class="m">{_m(r.valor)}</td></tr>'
        for _, r in m.head(n).iterrows())
    resto = len(m) - min(n, len(m))
    extra = (f'<p class="nota">Y {resto} movimientos más, de menor valor. '
             f'La lista completa está en el Excel.</p>' if resto > 0 else "")
    con_doc = m[m.MovimientoID.astype(str).isin(doc)] if doc else m.iloc[0:0]
    if len(con_doc):
        uno = len(con_doc) == 1
        extra += (
            f'<p class="nota">'
            f'{"En uno de ellos el documento existe y quedó" if uno else f"En {len(con_doc)} de ellos los documentos existen y quedaron"} '
            f'sin contabilizar, por {_rd(con_doc.valor.sum())}. Ahí no hay nada que '
            f'buscar en el almacén: hay que cerrar {"ese documento" if uno else "esos documentos"} '
            f'en el ERP. El kardex no {"lo" if uno else "los"} ve porque una '
            f'transacción sin contabilizar no genera un solo renglón.</p>')
    return f"""
<section>
  <span class="eyebrow">Hallazgo principal</span>
  <h2>Traslados sin contraparte</h2>
  <p>Un traslado son dos asientos: una salida y una entrada. En estos falta uno de
  los dos en el kardex, así que el sistema quedó con mercancía que no existe — o sin
  mercancía que sí existe. <strong>Ningún conteo puede explicarlos.</strong></p>
  <div class="tw"><table>
    <thead><tr><th>Movimiento</th><th>Fecha</th><th>Almacén</th><th>Qué falta</th>
    <th style="text-align:right">Unidades</th><th style="text-align:right">RD$</th></tr></thead>
    <tbody>{filas}</tbody>
  </table></div>
  {extra}
</section>"""


def tabla_cruces(c, n=8):
    """
    Traslados que si tienen los dos asientos, pero mal recibidos.

    Van en su propia seccion y no entre los huerfanos porque la accion es
    otra: aqui no hay que buscar mercancia, hay que corregir con que
    referencia se recibio. Meterlos en el mismo saco fue lo que inflo el
    total de huerfanos: los dos lados del mismo traslado contados aparte,
    cada uno por su valor entero.
    """
    if c is None or len(c) == 0:
        return ""
    filas = ""
    resumen = []
    for etq, g in c.groupby("traslado", sort=False):
        r = g.iloc[0]
        neto = float((g.residuo * g.CostoUltimo).sum())
        movidas = float(g.residuo[g.residuo > 0].sum())
        resumen.append((abs(neto), movidas, r, g, neto))
    for _, movidas, r, g, neto in sorted(resumen, key=lambda x: -x[0]):
        refs = int((g.residuo.abs() > 0).sum())
        # Un traslado recibido en partidas no tiene nada mal puesto. Un cero en
        # esa columna se lee como dato que falta; la raya dice que no aplica.
        filas += (f'<tr><td class="m">{r.Fecha:%d/%m/%y}</td>'
                  f'<td class="m">{_e(r.almacenes.replace("->", "→"))}</td>'
                  f'<td class="k">{_e(r.lectura)}</td>'
                  f'<td class="m">{_m(movidas) if movidas else "—"}</td>'
                  f'<td class="m">{refs if refs else "—"}</td>'
                  f'<td class="m">{_rd(neto) if abs(neto) >= 1 else "cuadra"}</td></tr>')
    peor = max(resumen, key=lambda x: x[1])
    det = " · ".join(
        f"{_nom(x.Nombre, 26)} {'+' if x.residuo > 0 else '−'}{abs(x.residuo):,.0f}"
        for x in peor[3].itertuples() if abs(x.residuo) > 0)
    return f"""
<section>
  <span class="eyebrow">Hallazgo relacionado</span>
  <h2>Traslados con contraparte, mal recibidos</h2>
  <p>Estos sí tienen la salida y la entrada. Lo que falló es cómo se recibieron:
  con otra referencia, o partidos en varios movimientos. <strong>No falta
  mercancía por el valor del traslado</strong> — falta, o sobra, solo el residuo.
  Contarlos como huérfanos sumaba dos veces el mismo traslado.</p>
  <div class="tw"><table>
    <thead><tr><th>Fecha</th><th>Ruta</th><th>Qué pasó</th>
    <th style="text-align:right">Unidades mal puestas</th>
    <th style="text-align:right">Referencias</th>
    <th style="text-align:right">Residuo neto</th></tr></thead>
    <tbody>{filas}</tbody>
  </table></div>
  <p class="nota">El de mayor volumen es el del {peor[2].Fecha:%d/%m/%Y}
  ({_e(peor[2].movimientos)}): {det}. Lo que hay que corregir es la referencia
  con que se recibió; la mercancía está en el almacén.</p>
</section>"""


def tabla_causas(t, n=8):
    if t is None or t.empty:
        return ""
    conteo = t["Causa probable"].value_counts()
    filas = "".join(
        f'<tr><td class="k">{_e(c)}</td><td class="m">{v}</td>'
        f'<td>{_e(ACCION_CORTA.get(c, ""))}</td></tr>'
        for c, v in conteo.head(n).items())
    return f"""
<section>
  <span class="eyebrow">Diagnóstico</span>
  <h2>Por qué aparecen las diferencias</h2>
  <div class="tw"><table>
    <thead><tr><th>Causa probable</th><th style="text-align:right">Productos</th>
    <th>Qué corresponde hacer</th></tr></thead>
    <tbody>{filas}</tbody>
  </table></div>
</section>"""


ACCION_CORTA = {
    "Error de conteo": "Revisar cómo se cuenta ese producto",
    "Snapshot poco fiable": "Corregir el WMS · no investigar todavía",
    "Error de traslado": "Conciliar con el almacén de origen",
    "Ajuste incorrecto": "Escalar: se ajustó sin resolver la causa",
    "Problema del sistema": "Escalar a sistemas",
    "Error de recepcion": "Revisar el documento de recepción",
    "Perdida fisica": "Investigar en el almacén",
    "Diferencia no explicada": "Sin evidencia suficiente todavía",
}


def tabla_top(rank, titulo, subtitulo, pill, n=5):
    if rank is None or rank.empty:
        return ""
    col_val = "RD$ acumulado" if "RD$ acumulado" in rank.columns else None
    filas = ""
    for _, r in rank.head(n).iterrows():
        val = f'<td class="m">{_m(r[col_val])}</td>' if col_val else "<td></td>"
        filas += (f'<tr><td class="m">{_e(r["Código"])}</td>'
                  f'<td class="k">{_e(_nom(r["Producto"]))}</td>'
                  f'<td class="m">{int(r["Veces contado"])}</td>'
                  f'<td class="m">{_m(r["% de veces que falla"],0)}%</td>{val}</tr>')
    return f"""
  <h2 style="margin-top:1.4rem">{titulo} <span class="pill {pill}">
  {"investigar" if pill == "p-inv" else "corregir conteo"}</span></h2>
  <p class="nota" style="margin:0 0 .5rem">{subtitulo}</p>
  <div class="tw"><table>
    <thead><tr><th>Código</th><th>Producto</th><th style="text-align:right">Conteos</th>
    <th style="text-align:right">% falla</th>
    <th style="text-align:right">{"RD$" if col_val else ""}</th></tr></thead>
    <tbody>{filas}</tbody>
  </table></div>"""
