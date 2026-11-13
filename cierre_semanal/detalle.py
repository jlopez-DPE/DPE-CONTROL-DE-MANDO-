# -*- coding: utf-8 -*-
"""
detalle.py - Todo lo que la semana tiene abierto, renglon por renglon, en Excel.

El bot muestra lo abierto de cinco en cinco casos. Esto es la lista entera,
para filtrar y repartir: una hoja con cada hallazgo y otra con los casos (los
renglones de un mismo documento, juntos).

    python detalle.py            escribe data/cierre/detalle_<semana>_<fecha>.xlsx
    python detalle.py --casos    ademas imprime los casos en la consola

No se versiona: va en data/, que trae nombres de productos y de proveedores.
"""
import argparse
import datetime as dt
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import notificar as N     # noqa: E402
import pulso as P         # noqa: E402

SEVERIDAD = {"B": "Crítico", "A": "Observación"}      # lo que la base llama bloqueante y advertencia
BOTON = {r: dict(P.MENU)[clave].split(" ", 1)[1] for clave, reglas in P.REGLAS_DE.items() for r in reglas}


def _hoja(wb, titulo, encabezados, filas, anchos):
    h = wb.create_sheet(titulo)
    h.append(encabezados)
    for c in h[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for f in filas:
        h.append(f)
    for i, ancho in enumerate(anchos):
        h.column_dimensions[chr(65 + i)].width = ancho
    h.freeze_panes = "A2"
    h.auto_filter.ref = h.dimensions
    return h


def casos(abiertos, reglas):
    """
    Los hallazgos, por caso (pulso.lista_casos: lo mismo que cuenta el bot),
    con su dinero en riesgo, su edad y si espera politica. Primero lo que
    cuenta para el cierre, por prioridad; lo que espera politica, al final.
    """
    out = []
    for c in sorted(P.lista_casos(abiertos), key=lambda c: (c["espera"], c["sev"] != "B", -P.prioridad(c), c["hs"][0]["codigo"])):
        h = c["hs"][0]
        out.append({"severidad": "En espera de política" if c["espera"] else SEVERIDAD[c["sev"]], "regla": h["regla"], "nombre": reglas.get(h["regla"], ""),
                    "tema": BOTON.get(h["regla"], ""), "tipo": P._tipo(h.get("tipo")), "tercero": h.get("tercero") or "",
                    "caso": P._doc(h) if (c["grupo"] or not h["producto"]) else h["producto"], "almacen": h["almacen"], "renglones": len(c["hs"]),
                    "rd": c["rd"], "abc": c["abc"], "horas": c["horas"], "mas_de": P._mas_de(c["nivel"]) if not c["espera"] else "",
                    "espera": h.get("aislado_nombre") or "", "que": P._corto(P._primera(h["detalle"]) if c["grupo"] else h["detalle"], 400),
                    "codigos": ", ".join(x["codigo"] for x in c["hs"][:6]) + ("…" if len(c["hs"]) > 6 else "")})
    return out


def main():
    p = argparse.ArgumentParser(description="El detalle de lo abierto en la semana, en Excel")
    p.add_argument("--casos", action="store_true", help="imprimir los casos")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion() as con:
        cur = con.cursor()
        P.cargar_pesos(cur)
        semana = N.semana_actual(cur, ahora.date())
        abiertos = P.hallazgos_abiertos(cur, semana["id"])
        reglas = P.nombres_de_reglas(cur)
    cs = casos(abiertos, reglas)
    wb = Workbook()
    wb.remove(wb.active)
    _hoja(wb, "Casos", ["Severidad", "Tema", "Tipo", "Caso", "Almacén", "Proveedor / contraparte", "Renglones", "RD$ en riesgo", "ABC", "Horas hábiles",
                        "Vencido", "Espera política", "Qué pasa", "Regla", "Códigos"],
          [[c["severidad"], c["tema"], c["tipo"], c["caso"], c["almacen"], c["tercero"], c["renglones"], round(c["rd"], 2) or None, c["abc"], c["horas"] or None,
            c["mas_de"], c["espera"], c["que"], c["regla"], c["codigos"]] for c in cs], [20, 12, 28, 44, 9, 30, 10, 14, 6, 10, 9, 38, 110, 7, 40])
    orden = sorted(abiertos, key=lambda h: (h["severidad"] != "B", h["regla"], h["documento"] or h["conteo"], h["codigo"]))
    _hoja(wb, "Hallazgos", ["Código", "Severidad", "Tema", "Tipo", "Regla", "Semana", "Almacén", "Artículo", "Producto", "ABC", "Documento ERP", "Conteo WMS",
                            "Proveedor / contraparte", "RD$ en riesgo", "Detectado", "Horas hábiles", "Espera política", "Qué pasa"],
          [[h["codigo"], SEVERIDAD[h["severidad"]], BOTON.get(h["regla"], ""), P._tipo(h["tipo"]), h["regla"], h["semana"], h["almacen"], h["articulo"],
            h["producto"], h["abc"], h["documento"], h["conteo"], h["tercero"], h["rd"], h["detectado"], h["horas"] or None, h["aislado_nombre"],
            P._corto(h["detalle"], 600)] for h in orden],
          [11, 13, 12, 28, 7, 10, 9, 15, 44, 6, 16, 26, 30, 14, 18, 10, 38, 120])
    destino = RAIZ / "data" / "cierre"
    destino.mkdir(parents=True, exist_ok=True)
    ruta = destino / ("detalle_%s_%s.xlsx" % (semana["id"], ahora.strftime("%Y%m%d_%H%M")))
    wb.save(ruta)
    b, o = P.casos(abiertos)
    n_esp, rd_esp = P.en_espera(abiertos)
    print("%s: %d críticos (RD$ %s en riesgo) y %d observaciones; %d casos en espera de política (RD$ %s) -> %s"
          % (semana["id"], b, N._n(round(P.en_riesgo(abiertos))), o, n_esp, N._n(round(rd_esp)), ruta))
    if a.casos:
        for c in cs:
            print("%-21s %s %-40s alm %-4s %3d renglon(es)  RD$ %10s %-2s %-6s | %s" % (c["severidad"], c["regla"], c["caso"][:40], c["almacen"] or "", c["renglones"],
                                                                                      N._n(round(c["rd"])) if c["rd"] else "", c["abc"], c["mas_de"], c["que"][:200]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
