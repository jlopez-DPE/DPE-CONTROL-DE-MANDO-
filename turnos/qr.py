# -*- coding: utf-8 -*-
"""
qr.py - El código y el QR de cada puerta, y la dirección de la pantalla de cada almacén.

    turnos\\.venv\\Scripts\\python turnos\\qr.py              crea lo que falte y genera los QR
    turnos\\.venv\\Scripts\\python turnos\\qr.py --rotar 101  cambia el código de la puerta 101
    turnos\\.venv\\Scripts\\python turnos\\qr.py --tv         además, las direcciones de las pantallas (TV)
    turnos\\.venv\\Scripts\\python turnos\\qr.py --tv --rotar-tv 101   cambia el código de la pantalla del 101

Cada puerta (101, 202, 203: una por almacén) tiene un código aleatorio de 10
caracteres. La dirección del QR es TURNOS_BASE_URL/t/<puerta>-<código>: sin el
código, la página no existe. Rotar el código invalida el QR impreso.

La pantalla de la TV (corte 1.1) tiene su propio código, distinto del QR:
TURNOS_BASE_URL/pantalla/<almacén>-<código>. Con --tv se escriben en
turnos/qr/pantallas.txt, para pegarlas en la Mini PC (ver mini-pc.md).

Deja turnos/qr/<puerta>.svg y turnos/qr/imprimir.html (una hoja por puerta,
lista para imprimir). La carpeta qr/ no va a git.
"""
import argparse
import html
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import segno                      # noqa: E402

from almacen import Almacen       # noqa: E402
from config import Config         # noqa: E402

SALIDA = AQUI / "qr"


def main():
    p = argparse.ArgumentParser(description="Códigos y QR de las puertas; direcciones de las pantallas")
    p.add_argument("--rotar", nargs="*", default=[], help="puertas cuyo código se cambia")
    p.add_argument("--tv", action="store_true", help="escribe también las direcciones de las pantallas de TV")
    p.add_argument("--rotar-tv", nargs="*", default=[], help="almacenes cuya pantalla cambia de código")
    a = p.parse_args()
    cfg = Config()
    if not cfg.base_url:
        raise SystemExit("Falta TURNOS_BASE_URL en turnos/.env (corra turnos\\preparar.py).")
    alm = Almacen(cfg.base)
    puertas = alm.asegurar_puertas(cfg.puertas, rotar=a.rotar)
    SALIDA.mkdir(exist_ok=True)
    hojas = []
    for pu in puertas:
        if not pu["activa"]:
            continue
        url = "%s/t/%s-%s" % (cfg.base_url, pu["puerta"], pu["codigo"])
        qr = segno.make(url, error="m")
        qr.save(str(SALIDA / ("%s.svg" % pu["puerta"])), scale=10, border=2)
        svg = qr.svg_inline(scale=12, border=2)
        hojas.append("<section><h1>Almacén %s</h1><p>Escanee para registrar su llegada</p>%s"
                     "<p class='url'>%s</p></section>" % (html.escape(pu["almacen"]), svg, html.escape(url)))
        print("Puerta %s: %s" % (pu["puerta"], url))
    (SALIDA / "imprimir.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>QR de llegada</title><style>"
        "body{font-family:system-ui,sans-serif;margin:0}section{page-break-after:always;text-align:center;padding:40px}"
        "h1{font-size:40px;margin:0 0 8px}p{font-size:22px;margin:0 0 20px}.url{font-size:12px;color:#555}"
        "svg{width:420px;height:420px}</style>" + "".join(hojas), encoding="utf-8")
    print("Listo: %s" % (SALIDA / "imprimir.html"))
    if a.tv or a.rotar_tv:
        pantallas = alm.asegurar_pantallas(cfg.puertas, rotar=a.rotar_tv)
        lineas = ["%s/pantalla/%s-%s" % (cfg.base_url, pa["almacen"], pa["codigo"]) for pa in pantallas if pa["activa"]]
        (SALIDA / "pantallas.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
        print("Pantallas de TV: %d direcciones en %s (no se muestran aquí; una por almacén)" % (len(lineas), SALIDA / "pantallas.txt"))


if __name__ == "__main__":
    main()
