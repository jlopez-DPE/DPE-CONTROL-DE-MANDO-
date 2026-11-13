# -*- coding: utf-8 -*-
"""
preparar_funciones.py - Deja asignada la función `encargado` de cada almacén (etapa 5, E1) según
turnos/parametros/encargados.json (no se versiona; el ejemplo es encargados.ejemplo.json) y, en desarrollo, al usuario de
TURNOS_DEV_USUARIO. Idempotente: si ya la tienen, no hace nada. Sin el archivo, dice que falta y termina con 78 (salvo --ver).

    turnos\\.venv\\Scripts\\python turnos\\preparar_funciones.py            asigna
    turnos\\.venv\\Scripts\\python turnos\\preparar_funciones.py --ver      solo muestra quién tiene cada función
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import identidad as I                    # noqa: E402
from config import Config                 # noqa: E402
from repositorio_id import RepoIdentidad  # noqa: E402

ARCHIVO = Path(__file__).resolve().parent / "parametros" / "encargados.json"


def encargados(archivo=ARCHIVO):
    """{almacen: [usuario_id]} de turnos/parametros/encargados.json (13/11/2026: los encargados ya no viven en el codigo)."""
    datos = json.loads(Path(archivo).read_text(encoding="utf-8"))
    return {str(alm): [str(u) for u in us] for alm, us in (datos.get("encargados") or {}).items()}


def main():
    p = argparse.ArgumentParser(description="La función encargado del 101")
    p.add_argument("--ver", action="store_true")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg = Config()
    ids = RepoIdentidad(cfg.base)
    print("Base:", cfg.base.descripcion())
    if not a.ver:
        if not ARCHIVO.exists():
            print("Falta %s: copie encargados.ejemplo.json y ponga los usuario_id de cada almacén." % ARCHIVO)
            return 78
        quienes = encargados()
        if cfg.dev_usuario and not cfg.es_produccion:
            quienes.setdefault("101", []).append(cfg.dev_usuario)
        for alm, usuarios in quienes.items():
            for uid in usuarios:
                u = ids.usuario(uid)
                if not u or not u["activo"]:
                    print("  %s: no existe o está inactivo en la copia de WMS_Usuarios; no se asigna" % uid)
                    continue
                tiene = [f for f in ids.funciones(uid) if f["funcion"] == "encargado"]
                if tiene and (not tiene[0]["almacenes"] or alm in str(tiene[0]["almacenes"])):
                    print("  %s (%s) ya es encargado del %s" % (u["nombre"], uid, alm))
                    continue
                try:
                    ids.asignar_funcion(uid, "encargado", alm, por="sistema")
                except I.FuncionProhibida as e:       # 06/11: el auditor no es del almacén
                    print("  %s (%s): %s" % (u["nombre"], uid, e))
                    continue
                print("  %s (%s): encargado del %s asignado" % (u["nombre"], uid, alm))
    for f in sorted(ids.funciones(), key=lambda x: (x["funcion"], x["usuario_id"])):
        u = ids.usuario(f["usuario_id"]) or {}
        print("  %-18s %-6s %s%s" % (f["funcion"], f["usuario_id"], u.get("nombre") or "?", (" (%s)" % f["almacenes"]) if f.get("almacenes") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
