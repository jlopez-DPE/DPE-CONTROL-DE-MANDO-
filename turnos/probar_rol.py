# -*- coding: utf-8 -*-
"""
probar_rol.py - Le pone al usuario de desarrollo un solo rol para probar (03/11/2026, plan-pruebas-por-rol.md).

    turnos\\.venv\\Scripts\\python turnos\\probar_rol.py                 dice qué rol tiene ahora
    turnos\\.venv\\Scripts\\python turnos\\probar_rol.py compras         le pone Compras (entra en efecto enseguida, sin reiniciar)
    turnos\\.venv\\Scripts\\python turnos\\probar_rol.py todo            lo devuelve a todos los roles (TURNOS_DEV_TODAS_FUNCIONES)

Roles: encargado, equipo, compras, contabilidad, gerencial, auditor, admin, todo. Solo en desarrollo; en producción no se lee.
"""
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import rol_prueba as RP                # noqa: E402
from config import Config              # noqa: E402


def main():
    cfg = Config()
    if cfg.es_produccion:
        raise SystemExit("El servicio está en producción (TURNOS_ENTORNO=produccion o https): el rol de prueba no existe ahí.")
    usuario = cfg.dev_todas or cfg.dev_usuario
    if not usuario:
        raise SystemExit("No hay usuario de desarrollo (TURNOS_DEV_TODAS_FUNCIONES o TURNOS_DEV_USUARIO en turnos/.env).")
    archivo = Path(cfg.rol_prueba)
    if len(sys.argv) > 1:
        rol = sys.argv[1].strip().lower()
        try:
            RP.poner(rol, usuario, archivo)
        except ValueError as e:
            raise SystemExit(str(e))
    v = RP.leer(archivo)
    if v:
        print("El usuario %s tiene el rol de prueba «%s» (desde %s)." % (v["usuario"], v["rol"], v["desde"].replace("T", " ")[:16]))
        print("  " + RP.ROLES[v["rol"]]["texto"])
    else:
        print("El usuario %s no tiene rol de prueba: %s." % (usuario, "todos los roles y funciones (TURNOS_DEV_TODAS_FUNCIONES)" if cfg.dev_todas else "su rol del WMS"))
    print("Roles: %s, todo." % ", ".join(RP.ROLES))


if __name__ == "__main__":
    main()
