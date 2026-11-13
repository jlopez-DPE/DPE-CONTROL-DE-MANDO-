# -*- coding: utf-8 -*-
"""
analizar_lista.py - Detectar la causa probable de una lista de productos.

Uso:
    python analizar_lista.py 1003010011 2005020020 2001010012
    python analizar_lista.py mi_lista.txt        # un codigo por linea
    python analizar_lista.py mi_lista.xlsx       # primera columna = codigos

Salida:
    - Un expediente por producto en pantalla (hechos / indicios / hipotesis)
    - data/output/Causas_<fecha>.xlsx con la tabla resumen

Lo que NO puede determinar sin SIC: error de despacho, traslado sin
verificar, anulacion incorrecta. Esos casos salen como "Diferencia no
explicada", que es una conclusion valida y no un fallo del motor.
"""
import io
import sys
from datetime import datetime
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd

import config
from src import (extract, quality, recuentos, perfil, scoring, causas,
                 causas_sic, integridad, kardex_cache, export)


def leer_lista(args):
    """Acepta codigos sueltos, un .txt con uno por linea, o un .xlsx."""
    if not args:
        raise SystemExit(__doc__)
    if len(args) == 1 and Path(args[0]).exists():
        p = Path(args[0])
        if p.suffix.lower() in (".xlsx", ".xls"):
            df = pd.read_excel(p)
            col = df.columns[0]
            print(f"Leyendo columna «{col}» de {p.name}")
            return [str(x).strip() for x in df[col].dropna()]
        return [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [a.strip() for a in args]


def main(args):
    codigos = leer_lista(args)
    print(f"\n{len(codigos)} productos a analizar\n")

    d = extract.leer()
    H = recuentos.construir_cadenas(d["conteos"])
    D = quality.marcar(d["detalle"])
    DL = extract.unir_detalle_cabecera(D, H)
    V = recuentos.verificar(DL, H)
    _, tasa = recuentos.resumen_global(V)
    PR = scoring.calcular(
        perfil.construir(DL, d["productos"], recuentos.perfil_verificacion(V, tasa)),
        tasa)

    # Si hay kardex cacheado, el analisis usa las dos fuentes.
    k = kardex_cache.leer()
    con_sic = not k.empty
    if con_sic:
        DLx = DL[DL.ArticuloID.isin(codigos)]
        inest = causas_sic.productos_inestables(integridad.entre_conteos(DLx))
        print(f"Kardex disponible: {len(k):,} movimientos. "
              f"{len(inest)} productos con snapshot inestable." + chr(10))
    else:
        inest = {}
        print("Sin kardex cacheado: solo se usan las causas que alcanza el WMS.")
        print("Para habilitar el resto: python cargar_kardex.py" + chr(10))

    pidx = PR.set_index(PR.ArticuloID.astype(str))
    filas = []
    for art in codigos:
        pf = pidx.loc[art] if art in pidx.index else None
        if isinstance(pf, pd.DataFrame):
            pf = pf.iloc[0]
        if pf is None:
            filas.append({"ArticuloID": art, "Producto": "(sin conteos utilizables)",
                          "Causa probable": "No evaluable", "Confianza": "-",
                          "Accion": "Contarlo primero"})
            continue
        exp = causas_sic.expediente(art, DL, pf, k if con_sic else None, inest)
        print(causas_sic.imprimir(exp))
        print()
        top = exp["hipotesis"][0]
        filas.append({
            "ArticuloID": art, "Producto": exp["Producto"],
            "Conteos": int(pf["veces_contado"]),
            "Con diferencia": int(pf["veces_con_dif"]),
            "Causa probable": top["causa"], "Confianza": top["confianza"],
            "Evidencias": top.get("apoyos", 1),
            "Accion": causas.ACCION_POR_CAUSA.get(top["causa"],
                                                  "F - Diferencia no explicada"),
            "Otras hipotesis": " · ".join(h["causa"] for h in exp["hipotesis"][1:4]),
        })
    tabla = pd.DataFrame(filas)

    sin_datos = tabla[tabla["Causa probable"] == "No evaluable"]
    if len(sin_datos):
        print(f"{len(sin_datos)} productos sin conteos utilizables: "
              f"{', '.join(sin_datos.ArticuloID)}\n")

    sello = datetime.now().strftime("%Y-%m-%d_%H%M")
    ruta = config.OUTPUT_DIR / f"Causas_{sello}.xlsx"
    export.escribir({"Causa probable": tabla}, ruta)

    print("=" * 70)
    print(tabla["Causa probable"].value_counts().to_string())
    print("=" * 70)
    print(f"  {ruta}")
    return ruta


if __name__ == "__main__":
    main(sys.argv[1:])
