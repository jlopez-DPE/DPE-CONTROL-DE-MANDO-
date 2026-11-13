# -*- coding: utf-8 -*-
"""
base.py - La conexion a AuditoriaCierre, la base del cierre semanal.

POR QUE NO SE USA sic.py

    sic.py es de SOLO LECTURA y apunta al ERP. Este modulo es lo contrario:
    escribe, y apunta a una base propia. Mezclarlos seria darle al ERP un camino
    de escritura que hoy no tiene.

EL SEGURO

    Este modulo se NIEGA a conectarse si el servidor coincide con el del ERP.
    No es paranoia: el dia que alguien copie el .env de una maquina a otra, el
    unico que puede evitar que el cargador escriba en produccion es este if.

CREDENCIALES

    En el .env, junto a las del SIC:

        AUDIT_SERVER=localhost\\SQLEXPRESS     (por defecto)
        AUDIT_DATABASE=AuditoriaCierre         (por defecto)
        AUDIT_USER=                            (vacio = autenticacion de Windows)
        AUDIT_PASSWORD=

    Con SQL Server Express local, lo normal es dejar usuario y clave vacios: la
    sesion de Windows ya es duena de la instancia y no hay un secreto mas que
    guardar.
"""
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

# 11/11/2026: sin python-dotenv o sin el .env, el programa termina al arrancar y dice que falta (configuracion.py). Antes
# se tragaba el ImportError: el 10/11 el cierre corrio en un entorno sin la libreria, sin claves y sin decirlo.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import configuracion as CFG     # noqa: E402

CFG.cargar_env(RAIZ / ".env")

SERVIDOR = os.getenv("AUDIT_SERVER", r"localhost\SQLEXPRESS")
BASE = os.getenv("AUDIT_DATABASE", "AuditoriaCierre")
USUARIO = os.getenv("AUDIT_USER", "")
CLAVE = os.getenv("AUDIT_PASSWORD", "")
DRIVER = os.getenv("SQL_DRIVER", "ODBC Driver 17 for SQL Server")


def _es_el_erp(servidor):
    """¿Este servidor es el del ERP? Se compara por host, sin instancia ni puerto."""
    erp = os.getenv("SQL_SERVER", "")
    limpia = lambda s: re.split(r"[\\,]", str(s).strip())[0].lower()   # noqa: E731
    return bool(erp) and limpia(servidor) == limpia(erp)


def _cadena(database):
    if _es_el_erp(SERVIDOR):
        raise RuntimeError(
            "AUDIT_SERVER apunta al servidor del ERP (%s). Este modulo escribe: "
            "la base del cierre vive aparte. Corrige AUDIT_SERVER en el .env." % SERVIDOR)
    partes = ["DRIVER={%s}" % DRIVER, "SERVER=%s" % SERVIDOR, "DATABASE=%s" % database,
              "TrustServerCertificate=yes", "Connection Timeout=15"]
    if USUARIO:
        partes += ["UID=%s" % USUARIO, "PWD=%s" % CLAVE]
    else:
        partes += ["Trusted_Connection=yes"]
    return ";".join(partes)


@contextmanager
def conexion(database=None, autocommit=True):
    """Una conexion a la base del cierre. `master` para crearla."""
    import pyodbc
    con = pyodbc.connect(_cadena(database or BASE), autocommit=autocommit)
    try:
        yield con
    finally:
        con.close()


def ejecutar_script(ruta, database="master"):
    """
    Corre un .sql por lotes, separando en las lineas GO como hace SSMS.

    Empieza en `master` porque el primer lote crea la base; a partir del USE, el
    driver ya esta dentro. Devuelve cuantos lotes corrieron.
    """
    texto = Path(ruta).read_text(encoding="utf-8")
    lotes = [b.strip() for b in re.split(r"(?im)^\s*GO\s*$", texto) if b.strip()]
    hechos = 0
    with conexion(database) as con:
        cur = con.cursor()
        for i, lote in enumerate(lotes, 1):
            try:
                cur.execute(lote)
                while cur.nextset():
                    pass
                hechos += 1
            except Exception as e:                      # noqa: BLE001
                cabeza = " ".join(lote.split())[:90]
                raise RuntimeError("lote %d de %d fallo (%s...): %s" % (i, len(lotes), cabeza, e))
    return hechos


def probar():
    """Diagnostico: ¿hay motor, existe la base, cuantas tablas tiene?"""
    import pyodbc
    print("servidor: %s" % SERVIDOR)
    print("base:     %s" % BASE)
    print("acceso:   %s" % ("usuario " + USUARIO if USUARIO else "autenticacion de Windows"))
    try:
        with conexion("master") as con:
            v = con.cursor().execute("SELECT @@VERSION").fetchone()[0]
            print("motor:    %s" % v.split("\n")[0].strip())
            existe = con.cursor().execute("SELECT DB_ID(?)", BASE).fetchone()[0]
    except pyodbc.Error as e:
        print("NO se pudo conectar: %s" % str(e).split("]")[-1].strip()[:160])
        print("\nSi acabas de instalar SQL Server Express, revisa que el servicio")
        print("MSSQL$SQLEXPRESS este corriendo y que AUDIT_SERVER sea el nombre de la instancia.")
        return False
    if not existe:
        print("la base %s todavia no existe: corre cierre_semanal/sql/01_esquema.sql" % BASE)
        return True
    with conexion() as con:
        filas = con.cursor().execute("""
            SELECT s.name, COUNT(*) FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
            GROUP BY s.name ORDER BY s.name""").fetchall()
    print("tablas por capa: %s" % ", ".join("%s %d" % (r[0], r[1]) for r in filas))
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--crear":
        ruta = RAIZ / "cierre_semanal" / "sql" / "01_esquema.sql"
        print("ejecutando %s" % ruta.name)
        print("%d lotes ejecutados" % ejecutar_script(ruta))
        probar()
    else:
        probar()
