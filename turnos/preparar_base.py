# -*- coding: utf-8 -*-
"""
preparar_base.py - Crea la base del servicio en SQL Server y aplica el esquema (corte 2, F0).

    turnos\\.venv\\Scripts\\python turnos\\preparar_base.py              la base de la configuración (Recepcion)
    turnos\\.venv\\Scripts\\python turnos\\preparar_base.py --pruebas    además, Recepcion_pruebas
    turnos\\.venv\\Scripts\\python turnos\\preparar_base.py --ver        solo muestra qué hay

Se corre con la sesión de Windows del usuario (autorizado el 16/10/2026): crea la base si no
existe, la deja en nivel de compatibilidad 120 y corre turnos/sql/*.sql en orden, anotando cada
script en bit.version. Volver a correrlo no cambia nada.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from base_sql import aplicar_esquema, base_de_pruebas, conectar, crear_base, tamanos, version_esquema   # noqa: E402
from config import Config                                                                      # noqa: E402


def preparar(base, ver=False):
    print("Base:", base.descripcion())
    if ver:
        try:
            print("  scripts aplicados:", ", ".join(version_esquema(base)) or "(ninguno)")
        except Exception as e:   # noqa: BLE001
            print("  no se pudo leer:", str(e).splitlines()[0][:120])
        return
    creada, nivel = crear_base(base)
    print("  %s · compatibilidad %d" % ("creada" if creada else "ya existía", nivel))
    hechos = aplicar_esquema(base)
    print("  scripts aplicados ahora:", ", ".join(hechos) or "(ninguno nuevo)")
    print("  esquema:", ", ".join(version_esquema(base)))
    for t in tamanos(base):
        if t["filas"]:
            print("  %s.%s: %d filas, %.1f MB" % (t["esquema"], t["tabla"], t["filas"], t["mb"]))


def crear_login_aud(cfg):
    """
    Etapa 5 (E6, D6): el login aud_lector, con SELECT solo sobre las vistas aud de la base real, y nada más (ni rec, ni id, ni bit).
    Idempotente: si ya existe, le pone la clave de turnos/.env. Sin TURNOS_AUD_CLAVE no hace nada. En una base de pruebas, nada.
    """
    base = cfg.base
    if base.es_de_pruebas or base.prefijo:
        return
    if not cfg.aud_clave:
        print("  aud_lector: sin TURNOS_AUD_CLAVE en turnos/.env (corra turnos\\preparar.py); el login no se crea")
        return
    clave = cfg.aud_clave.replace("'", "''")
    with conectar(base, base_nombre="master") as con:
        solo_windows = int(con.escalar("SELECT CAST(SERVERPROPERTY('IsIntegratedSecurityOnly') AS int)") or 0) == 1
        if int(con.escalar("SELECT COUNT(*) FROM sys.sql_logins WHERE name = 'aud_lector'") or 0) == 0:
            con.ejecutar("CREATE LOGIN [aud_lector] WITH PASSWORD = N'%s', CHECK_POLICY = OFF, DEFAULT_DATABASE = [%s]" % (clave, base.base))
            print("  aud_lector: login creado en la instancia")
        else:
            con.ejecutar("ALTER LOGIN [aud_lector] WITH PASSWORD = N'%s', DEFAULT_DATABASE = [%s]" % (clave, base.base))
            print("  aud_lector: el login ya existía; la clave queda la de turnos/.env")
    with conectar(base) as con:
        if int(con.escalar("SELECT COUNT(*) FROM sys.database_principals WHERE name = 'aud_lector'") or 0) == 0:
            con.ejecutar("CREATE USER [aud_lector] FOR LOGIN [aud_lector]")
        con.ejecutar("GRANT SELECT ON SCHEMA::[aud] TO [aud_lector]")
        print("  aud_lector: usuario en %s con SELECT sobre el esquema aud (y nada más)" % base.base)
    if solo_windows:
        print("  AVISO: la instancia está en modo solo Windows: aud_lector no puede entrar hasta correr turnos\\modo_mixto.ps1 como administrador (D6).")


def main():
    p = argparse.ArgumentParser(description="Crea la base del servicio y aplica el esquema")
    p.add_argument("--pruebas", action="store_true", help="prepara también Recepcion_pruebas")
    p.add_argument("--ver", action="store_true", help="solo muestra")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg = Config()
    preparar(cfg.base, a.ver)
    if not a.ver:
        crear_login_aud(cfg)
    if a.pruebas:
        preparar(base_de_pruebas("x", cfg.base).con_prefijo(""), a.ver)
    return 0


if __name__ == "__main__":
    sys.exit(main())
