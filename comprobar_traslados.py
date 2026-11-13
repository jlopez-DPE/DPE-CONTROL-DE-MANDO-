# -*- coding: utf-8 -*-
"""
comprobar_traslados.py - Comprueba que la conciliacion sigue en pie.

    python comprobar_traslados.py

QUE COMPRUEBA Y POR QUE ESTOS CASOS

    Los tres traslados que se listan abajo se verificaron a mano contra el
    ERP. Son los tres que el emparejador exacto contaba dos veces, cada uno
    por una razon distinta:

      · el que recibe parte la cantidad en varios movimientos
      · el que recibe usa otra referencia
      · dos referencias se cruzan

    Y el cuarto caso es el del documento abierto: la entrada de 615 cajas al
    almacen 101 del 15/07, cuya salida existe -la transaccion 10102887- pero
    quedo Abierta y no genero renglones.

    Si alguno deja de reconocerse, el informe vuelve a publicar como faltante
    mercancia que esta en el almacen. Eso no da error: da un numero mas
    grande, que es peor.

QUE NO ES ESTO

    No es una prueba de que las cifras esten bien. Es una prueba de que las
    cuatro lecturas que ya se verificaron no se perdieron. Las cifras nuevas
    hay que mirarlas.
"""
import io
import sys
import warnings
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))

from src import traslados

DESDE = "2025-12-01"

# (movimientos que son el mismo traslado, lectura esperada, residuo neto)
ESPERADO = [
    (["102000002482", "101000056212", "101000056210"],
     "recibido en partidas", 0.0,
     "500 cajas de cucharas salen del 102 y entran al 101 en dos movimientos"),
    (["102000002508", "101000056523"],
     "recibido con otra referencia", 0.0,
     "S-60C y C-60C cruzadas, 109 unidades cada una"),
    (["101000056752", "102000002520"],
     "recibido con otra referencia, con diferencia", 14.0,
     "125 fardos del #5 (XL) recibidos como #4 (L), y 14 unidades de mas"),
]

# huerfano cuyo documento existe y no contabilizo
DOCUMENTO_ABIERTO = ("101000059823", "10102887")

# El contenedor de Sup. Ines: entra al 202 el 23/02 y sus 14 referencias se
# reparten en dos salidas de Optimar, una de ellas por SALIDA CONTENEDORES
# (clase 21). Sin esa clase en CLASES, cinco referencias quedaban huerfanas
# por RD$ 1,916,837 -el hallazgo mas grande del informe, y no existia-.
CONTENEDOR = ("202000059964", ["102000002495", "102000002511"], 14)


def main():
    print("=" * 78)
    print("  COMPROBACION DE LA CONCILIACION DE TRASLADOS")
    print("=" * 78)

    T = traslados.traer(desde=DESDE)
    pares, huerf, demor, cruces = traslados.conciliar(T)
    print(f"  {len(T):,} lineas desde {DESDE} · {len(pares)} pares exactos\n")

    fallas = []

    for movs, lectura, neto, nota in ESPERADO:
        g = cruces[cruces.movimientos.apply(
            lambda s: all(m in str(s) for m in movs))] if len(cruces) else cruces
        if not len(g):
            fallas.append(f"no se reconocio el traslado {' · '.join(movs)} ({nota})")
            print(f"  FALLA   {' · '.join(movs)}")
            print(f"          esperaba '{lectura}' y no aparece en los cruces")
            continue
        real_lectura = g.iloc[0].lectura
        real_neto = round(float(g.residuo.sum()), 2)
        ok = real_lectura == lectura and abs(real_neto - neto) < 0.01
        print(f"  {'ok' if ok else 'FALLA':<8}{' · '.join(movs)}")
        print(f"          {real_lectura}, neto {real_neto:+,.0f} · {nota}")
        if not ok:
            fallas.append(f"{' · '.join(movs)}: esperaba '{lectura}' neto {neto:+,.0f}, "
                          f"vino '{real_lectura}' neto {real_neto:+,.0f}")

    # Ninguno de esos movimientos puede seguir figurando como huerfano: son
    # los dos lados del mismo traslado y contarlos suma dos veces lo mismo.
    en_huerf = set(huerf.MovimientoID.astype(str)) if len(huerf) else set()
    repetidos = [m for movs, _, _, _ in ESPERADO for m in movs if m in en_huerf]
    print(f"\n  {'ok' if not repetidos else 'FALLA':<8}"
          f"ninguno de esos movimientos figura ademas como huerfano")
    if repetidos:
        fallas.append(f"contados dos veces: {', '.join(repetidos)}")
        print(f"          pero aparecen: {', '.join(repetidos)}")

    entrada, salidas, n_refs = CONTENEDOR
    p = pares[pares.entrada_mov.astype(str) == entrada] if len(pares) else pares
    con_quien = sorted(set(p.salida_mov.astype(str))) if len(p) else []
    ok = len(p) == n_refs and con_quien == sorted(salidas)
    print(f"\n  {'ok' if ok else 'FALLA':<8}el contenedor {entrada} cierra sus "
          f"{n_refs} referencias contra {' y '.join(salidas)}")
    if not ok:
        fallas.append(f"el contenedor {entrada} emparejo {len(p)} de {n_refs} "
                      f"referencias, contra {con_quien or 'nada'}; revisar que "
                      f"las clases 12 y 21 sigan en traslados.CLASES")
        print(f"          emparejo {len(p)} de {n_refs}, contra "
              f"{', '.join(con_quien) if con_quien else 'nada'}")

    mov, doc = DOCUMENTO_ABIERTO
    contra = traslados.contrapartida_abierta(huerf)
    fila = contra[contra.MovimientoID.astype(str) == mov] if len(contra) else contra
    hallado = (len(fila)
               and fila.iloc[0].lectura == "existe y no contabilizo"
               and str(fila.iloc[0].contraparte) == doc)
    print(f"  {'ok' if hallado else 'FALLA':<8}"
          f"el huerfano {mov} apunta al documento {doc}, abierto")
    if not hallado:
        fallas.append(f"{mov} ya no reconoce su contrapartida {doc}; el informe "
                      f"volveria a decir 'falta la salida'")
        if len(fila):
            print(f"          dice: {fila.iloc[0].lectura}")

    print()
    if len(huerf):
        m = traslados.por_movimiento(huerf)
        print(f"  Huerfanos reales: {len(m)} movimientos · "
              f"RD$ {huerf.Valor.sum():,.0f}")
    if len(cruces):
        print(f"  Mal recibidos:    {cruces.traslado.nunique()} traslados · "
              f"residuo RD$ {cruces.valor_residuo.sum():,.0f}")

    print("\n" + "=" * 78)
    if fallas:
        print(f"  {len(fallas)} COMPROBACIONES FALLARON")
        for f in fallas:
            print(f"     · {f}")
        return 1
    print("  Todo en pie.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
