# -*- coding: utf-8 -*-
"""
recortar_export.py - Un export del WMS cortado a una fecha, para tener historia.

    python recortar_export.py 2026-04-30
    python recortar_export.py 2026-04-30 --origen data/input/WMS_export_2026-08-28.xlsx

PARA QUE SIRVE

    Comparar barridos exige tener mas de uno, y para eso hacen falta exports
    de ventanas distintas. Si solo se guardo el ultimo, esta herramienta
    reconstruye los anteriores cortando por fecha de creacion del conteo.

LO QUE ESTO NO ES, Y HAY QUE DECIRLO

    Un export recortado NO es igual a un export tomado ese dia.

    Los registros se editan despues: un conteo que el 30/04 estaba «Abierto»
    hoy puede figurar «Cerrado con Ajuste», y al recortar se lleva el estado
    de HOY, no el que tenia entonces. Lo mismo con las cantidades corregidas
    a posteriori.

    Asi que un barrido reconstruido dice «como se ve hoy lo que paso hasta
    abril», no «como se veia abril en abril». Para las medidas de proceso
    -tasa de confirmacion, reincidencia, patrones- eso sirve, y hasta es mas
    limpio. Para auditar que sabia la operacion en su momento, no sirve.

    Por eso el archivo se marca en el nombre y el aviso sale en pantalla: el
    dia que alguien compare dos barridos y uno sea reconstruido, tiene que
    saberlo sin preguntar.

LO QUE SE CORTA Y LO QUE NO

    Se cortan los conteos por FechaCreacion y su detalle. Los maestros
    -productos, proveedores, usuarios, config- se copian enteros: son el
    catalogo vigente, no un hecho fechado, y recortarlos dejaria lineas de
    conteo apuntando a articulos que el archivo ya no describe.
"""
import argparse
import io
import sys
from pathlib import Path

import pandas as pd

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).parent))
import config

# Las que se recortan por fecha, y por que columna se atan al conteo.
HOJAS_FECHADAS = {
    "WMS_Conteos_Header": None,          # se corta por FechaCreacion
    "WMS_Conteos_Detalle": "ConteoID",
    "WMS_Logistica_Historial": "Conteo ID",
}
# Codigos que deben leerse como texto o pierden los ceros de la izquierda.
COMO_TEXTO = ("ArticuloID", "MasterID", "ProveedorID", "ConteoID",
              "ConteoPadreID", "DetalleID", "ReferenciaERP_Cierre", "UsuarioID")


def recortar(origen, corte, salida=None):
    corte = pd.Timestamp(corte)
    xl = pd.ExcelFile(origen)
    hojas = {}
    for h in xl.sheet_names:
        d = xl.parse(h)
        cols = [c for c in d.columns if c in COMO_TEXTO]
        if cols:
            d = xl.parse(h, dtype={c: str for c in cols})
        hojas[h] = d

    H = hojas.get("WMS_Conteos_Header")
    if H is None:
        raise SystemExit("El archivo no trae WMS_Conteos_Header.")

    f = pd.to_datetime(H.FechaCreacion, errors="coerce")
    dentro = H[f <= corte].copy()
    ids = set(dentro.ConteoID.astype(str).str.strip())

    # GUARDARRAIL: un recuento cuyo padre queda fuera del corte.
    #
    # No deberia pasar -un hijo se crea despues del padre- pero si el WMS
    # permitio crear uno con fecha anterior, al recortar quedaria un recuento
    # sin conteo original, y la cadena de verificacion lo contaria como raiz.
    # La tasa de confirmacion saldria calculada sobre pares que no existen.
    # Leer la columna como texto convierte los nulos en la CADENA "nan", y
    # tratarla como identificador marca todas las raices como huerfanas: la
    # primera version de esta comprobacion reporto 224 de 468.
    VACIOS = {"", "nan", "none", "nat", "null"}
    huerfanos = []
    for r in dentro.itertuples():
        padre = str(getattr(r, "ConteoPadreID", "") or "").strip()
        if padre.lower() in VACIOS:
            continue
        if padre not in ids:
            huerfanos.append((str(r.ConteoID), padre))

    hojas["WMS_Conteos_Header"] = dentro
    for hoja, col in HOJAS_FECHADAS.items():
        if not col or hoja not in hojas:
            continue
        d = hojas[hoja]
        if col not in d.columns:
            continue
        hojas[hoja] = d[d[col].astype(str).str.strip().isin(ids)]

    salida = Path(salida or (config.INPUT_DIR /
                             f"WMS_export_{corte:%Y-%m-%d}_reconstruido.xlsx"))
    salida.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(salida, engine="openpyxl") as w:
        for h, d in hojas.items():
            d.to_excel(w, sheet_name=h, index=False)
    return salida, dentro, huerfanos, len(H)


def main():
    p = argparse.ArgumentParser(
        description="Recorta un export del WMS a una fecha de corte.")
    p.add_argument("corte", help="fecha de corte, AAAA-MM-DD")
    p.add_argument("--origen", default=None,
                   help="export a recortar (por defecto, el mas reciente)")
    p.add_argument("--salida", default=None)
    args = p.parse_args()

    origen = args.origen
    if not origen:
        cands = sorted(config.INPUT_DIR.glob(config.INPUT_GLOB))
        cands = [c for c in cands if "reconstruido" not in c.name]
        if not cands:
            raise SystemExit(f"No hay ningun {config.INPUT_GLOB} en {config.INPUT_DIR}")
        origen = cands[-1]

    print("=" * 74)
    print(f"  RECORTE A {args.corte}")
    print("=" * 74)
    print(f"  origen: {Path(origen).name}")

    salida, dentro, huerfanos, total = recortar(origen, args.corte, args.salida)
    f = pd.to_datetime(dentro.FechaCreacion, errors="coerce")
    print(f"  conteos: {len(dentro)} de {total}")
    print(f"  ventana: {f.min():%Y-%m-%d} a {f.max():%Y-%m-%d}")
    if huerfanos:
        print(f"\n  AVISO: {len(huerfanos)} recuento(s) cuyo conteo original queda "
              f"fuera del corte.\n  Se quedan dentro y el motor los tratara como "
              f"raiz, asi que la tasa de\n  confirmacion de este barrido sale "
              f"sobre menos pares. Ejemplos: {huerfanos[:3]}")
    print(f"\n  {salida}")
    print("\n  RECUERDA: esto es «como se ve HOY lo que paso hasta esa fecha»,")
    print("  no «como se veia entonces». Los registros se editan despues.")
    print(f"\n  Ahora: python main.py \"{salida}\"")


if __name__ == "__main__":
    main()
