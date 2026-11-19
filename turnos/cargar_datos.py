# -*- coding: utf-8 -*-
"""
cargar_datos.py - Carga en la base del servicio el paquete que armó exportar_datos.py en otra instancia (19/11/2026).

    turnos\\.venv\\Scripts\\python turnos\\cargar_datos.py <carpeta del paquete>             solo revisa; no escribe nada
    turnos\\.venv\\Scripts\\python turnos\\cargar_datos.py <carpeta del paquete> --cargar    carga

La base es la de turnos\\.env, recién creada con preparar_base.py (mismos scripts que el origen) y con sus tablas vacías; el
servicio, detenido. Carga con «bcp in -n -E -k -q», deja los contadores de identidad donde iban, valida las llaves foráneas y
compara cada tabla (filas y huella del contenido) contra el origen. No toca bit.version y reemplaza las filas de
rec.motivo_diferencia. Si algo falla, deshace lo cargado y la base queda como estaba.
Termina con 0 si se puede cargar (o si cargó y todo quedó igual al origen) y con 1 si no.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import traslado as T               # noqa: E402
from config import Config          # noqa: E402


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Carga en la base del servicio un paquete de exportar_datos.py.")
    ap.add_argument("carpeta", help="la carpeta del paquete (donde están MANIFIESTO.json y datos\\)")
    ap.add_argument("--cargar", action="store_true", help="carga de verdad; sin esto solo revisa")
    a = ap.parse_args(argv)
    base = Config().base
    print("Destino: %s" % base.descripcion())
    print("Paquete: %s" % a.carpeta)
    if not a.cargar:
        r = T.revisar(base, a.carpeta)
        _decir(r)
        if r["ok"]:
            m = r["manifiesto"]
            print("\nREVISIÓN: se puede cargar. Son %d filas en %d tablas, del %s. Para cargar, repita la orden con --cargar."
                  % (m["filas_que_viajan"], sum(1 for t in m["tablas"] if t["viaja"]), m["hecho"]))
            return 0
        print("\nREVISIÓN: no se puede cargar todavía (%d problemas). No se escribió nada." % len(r["problemas"]))
        return 1
    print()
    r = T.cargar(base, a.carpeta)
    _decir(r)
    if r["ok"]:
        print("\nCARGADO: %d tablas y %d filas, iguales al origen (filas y huella de cada tabla). Las llaves foráneas quedaron validadas, "
              "los contadores de identidad donde iban y bit.version sin tocar." % (r["tablas"], r["filas"]))
        print("Antes de arrancar el servicio, lea el punto 5 del LEEME-TI.txt (telegram_offset).")
        return 0
    if r["deshecho"]:
        print("\nNO SE CARGÓ. Lo que había entrado se deshizo: la base quedó como estaba antes de empezar.")
    else:
        print("\nNO SE CARGÓ. No se escribió nada.")
    return 1


def _decir(r):
    for x in r["avisos"]:
        print("  " + x)
    for x in r["problemas"]:
        print("  PROBLEMA: " + x)


if __name__ == "__main__":
    sys.exit(main())
