# -*- coding: utf-8 -*-
"""
consola.py - Leer respuestas de una persona sin que la entrada mande.

POR QUE ESTO NO ES input()

    Tres cosas rompen un input() pelado en esta casa, y ninguna da un error
    que se entienda:

    1. Los codigos se copian de Excel o del WMS y arrastran caracteres que
       no se ven: marca de orden de bytes, espacio de ancho cero, espacio
       duro. '﻿002026020002' no es '002026020002' y el catalogo
       responde que el articulo no existe.

    2. Si la entrada se agota -la ventana se cierra, alguien redirige un
       archivo que termina antes de tiempo- input() levanta EOFError y el
       programa muere con una traza de Python en pantalla.

    3. Ctrl+C en mitad de una pregunta hace lo mismo.

    En los tres casos lo correcto es lo mismo: devolver None y dejar que
    quien pregunta decida. Cancelar no es un error.
"""
# Lo que viaja pegado a un texto copiado y no se ve.
INVISIBLES = str.maketrans("", "", "﻿​‌‎‏\xa0")

SALIDAS = ("salir", "q", "exit")


def leer(etiqueta, defecto=None):
    """Una respuesta limpia, o None si la persona se fue o cancelo."""
    d = f" [{defecto}]" if defecto else ""
    try:
        v = input(f"  {etiqueta}{d}: ").translate(INVISIBLES).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None
    return v or defecto


def se_va(v):
    """True si la respuesta significa terminar: None, «salir», «q», «exit»."""
    return v is None or str(v).strip().lower() in SALIDAS


def si(etiqueta, defecto="N"):
    """Una pregunta de si o no. Cancelar cuenta como no."""
    v = leer(etiqueta, defecto)
    return bool(v) and not se_va(v) and v.lower().startswith("s")
