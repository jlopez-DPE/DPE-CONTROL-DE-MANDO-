# -*- coding: utf-8 -*-
"""
migrar_sqlite.py - Lleva lo que el servicio tenía en SQLite (hasta el corte 1.1) a SQL Server (corte 2, F0).

    turnos\\.venv\\Scripts\\python turnos\\migrar_sqlite.py                 migra TURNOS_DB a la base de la configuración
    turnos\\.venv\\Scripts\\python turnos\\migrar_sqlite.py --ver           solo cuenta, no escribe
    turnos\\.venv\\Scripts\\python turnos\\migrar_sqlite.py --informe x.md  deja el informe en ese archivo

Se corre una vez, con el servicio apagado y la base ya preparada (preparar_base.py). Copia tabla por
tabla, conservando los seq de `cambios` y los id de `eventos` (el WMS guarda el cursor por seq),
dentro de una sola transacción; al final compara cuentas y sumas y escribe el informe. Si la base
destino ya tiene turnos, se detiene: no mezcla.
"""
import argparse
import datetime as dt
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pyodbc                                   # noqa: E402
from base_sql import conectar                   # noqa: E402
from config import Config                       # noqa: E402

# Tablas en orden de dependencia, con sus columnas tal como están en los dos lados.
TABLAS = [
    ("meta", ["clave", "valor"]),
    ("puertas", ["puerta", "almacen", "codigo", "activa", "creada"]),
    ("contadores", ["puerta", "fecha", "ultimo"]),
    ("turnos", ["id", "envio_id", "puerta", "almacen", "fecha", "numero", "llegada", "chofer", "placa", "placa_motivo",
                "placa_motivo_texto", "factura", "ip_huella", "estado", "entregado_en", "wms_id", "fotos_completas_en", "creado",
                "proveedor_id", "proveedor_nombre", "empresa_texto", "estado_cola", "hora_estimada", "delante", "fuera_de_horario",
                "llamado_en", "atencion_inicio", "atencion_fin", "salida", "salida_origen", "cancelado_por", "actualizado",
                "rec_lineas", "rec_unidades"]),
    ("fotos", ["id", "turno_id", "orden", "tipo", "bytes", "sha256", "datos"]),
    ("intentos", ["huella", "tipo", "ts"]),
    ("eventos", ["id", "turno_id", "tipo", "hora", "usuario", "wms_id", "origen", "recibido"]),
    ("cambios", ["seq", "turno_id", "tipo", "hora", "creado"]),
    ("intentos_turno", ["id", "puerta", "almacen", "momento", "hora_estimada", "empresa_texto", "proveedor_id", "motivo", "turno_id"]),
    ("pantallas", ["almacen", "codigo", "activa", "creada"]),
    ("proveedores_almacen", ["almacen", "proveedor_id", "nombre", "nombre_busca", "ocs", "lineas", "unidades", "esperadas", "generado"]),
    ("aperturas_reales", ["almacen", "fecha", "primer_atender", "turno_id"]),
]
CON_IDENTIDAD = {"eventos", "cambios"}
# Lo que se compara al final: cuentas por tabla y algunas sumas que delatan una fila a medias.
SUMAS = {"turnos": "numero", "fotos": "bytes", "cambios": "seq", "eventos": "id", "contadores": "ultimo"}


def columnas_sqlite(con, tabla):
    return [r[1] for r in con.execute("PRAGMA table_info(%s)" % tabla)]


def leer_sqlite(ruta):
    con = sqlite3.connect(str(ruta))
    con.row_factory = sqlite3.Row
    datos = {}
    for tabla, cols in TABLAS:
        existentes = set(columnas_sqlite(con, tabla))
        if not existentes:
            datos[tabla] = []
            continue
        usar = [c for c in cols if c in existentes]
        filas = []
        for r in con.execute("SELECT %s FROM %s" % (", ".join(usar), tabla)):
            d = {c: r[c] for c in usar}
            for c in cols:
                d.setdefault(c, None)
            filas.append(d)
        datos[tabla] = filas
    con.close()
    return datos


def _valor(tabla, col, v):
    if v is None:
        return None
    if tabla == "fotos" and col == "datos":
        return pyodbc.Binary(bytes(v))
    if col in ("activa", "fuera_de_horario"):
        return 1 if v else 0
    return v


def escribir_sql(base, datos):
    """Todo en una transacción. Devuelve cuántas filas por tabla."""
    hechas = {}
    with conectar(base) as con:
        if int(con.escalar("SELECT COUNT(*) FROM {t}.turnos") or 0) > 0:
            raise SystemExit("La base destino ya tiene turnos (%s): no se mezcla. Vacíela o apunte a otra." % base.descripcion())
        with con.transaccion():
            for tabla, cols in TABLAS:
                filas = datos.get(tabla) or []
                if tabla == "meta":
                    # La sal del destino se reemplaza por la del origen: las huellas de IP siguen valiendo.
                    con.ejecutar("DELETE FROM {t}.meta")
                if not filas:
                    hechas[tabla] = 0
                    continue
                sql = "INSERT INTO {t}.%s (%s) VALUES (%s)" % (tabla, ", ".join(cols), ", ".join("?" * len(cols)))
                valores = [tuple(_valor(tabla, c, f[c]) for c in cols) for f in filas]
                if tabla in CON_IDENTIDAD:
                    con.ejecutar("SET IDENTITY_INSERT {t}.%s ON" % tabla)
                    for v in valores:              # con IDENTITY_INSERT no conviene fast_executemany
                        con.ejecutar(sql, v)
                    con.ejecutar("SET IDENTITY_INSERT {t}.%s OFF" % tabla)
                elif tabla == "fotos":
                    for v in valores:              # los bytes, uno por uno: sin cargar todo en el lote
                        con.ejecutar(sql, v)
                else:
                    con.muchos(sql, valores)
                hechas[tabla] = len(filas)
    return hechas


def comparar(base, datos):
    """Cuentas y sumas en los dos lados. Devuelve (filas del informe, todo_igual)."""
    filas, bien = [], True
    with conectar(base) as con:
        for tabla, _cols in TABLAS:
            origen = datos.get(tabla) or []
            n_sql = int(con.escalar("SELECT COUNT(*) FROM {t}.%s" % tabla) or 0)
            col = SUMAS.get(tabla)
            s_ori = round(sum(float(f[col] or 0) for f in origen), 3) if col else None
            s_sql = round(float(con.escalar("SELECT COALESCE(SUM(CAST(%s AS float)), 0) FROM {t}.%s" % (col, tabla)) or 0), 3) if col else None
            igual = (len(origen) == n_sql) and (s_ori == s_sql)
            bien = bien and igual
            filas.append((tabla, len(origen), n_sql, col or "", s_ori, s_sql, "igual" if igual else "DISTINTO"))
        bytes_fotos = int(con.escalar("SELECT COALESCE(SUM(DATALENGTH(datos)), 0) FROM {t}.fotos") or 0)
    return filas, bien, bytes_fotos


def informe(ruta, origen, base, hechas, filas, bien, bytes_fotos, solo_ver):
    md = ["# Migración de SQLite a SQL Server (corte 2, F0)", "",
          "Generado el %s por `migrar_sqlite.py`. Origen: `%s`. Destino: %s." % (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), origen, base.descripcion()), "",
          "- Modo: %s." % ("solo lectura (--ver): no se escribió nada" if solo_ver else "migración completa en una transacción"),
          "- Resultado: **%s**." % ("las cuentas y las sumas coinciden" if bien else "HAY DIFERENCIAS: revisar"),
          "- Fotos en el destino: %.1f MB en bytes de imagen." % (bytes_fotos / 1048576.0), "",
          "| Tabla | Filas origen | Filas destino | Suma de | Origen | Destino | |", "|---|---|---|---|---|---|---|"]
    md += ["| %s | %d | %d | %s | %s | %s | %s |" % f for f in filas]
    md += ["", "Los `seq` de `cambios` y los `id` de `eventos` se conservaron (IDENTITY_INSERT): el cursor del WMS sigue valiendo.",
           "La sal de `meta` es la del origen: las huellas de IP de los límites siguen siendo las mismas."]
    Path(ruta).write_text("\n".join(md), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description="Migra el SQLite del servicio a SQL Server")
    p.add_argument("--origen", default=None, help="ruta del .sqlite (por omisión TURNOS_DB)")
    p.add_argument("--ver", action="store_true", help="solo cuenta y compara; no escribe")
    p.add_argument("--informe", default=None, help="archivo .md del informe")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg = Config()
    origen = Path(a.origen or cfg.db)
    if not origen.exists():
        raise SystemExit("No existe el SQLite de origen: %s" % origen)
    datos = leer_sqlite(origen)
    print("Origen %s: %s" % (origen, ", ".join("%s %d" % (t, len(datos[t])) for t, _ in TABLAS if datos[t])))
    hechas = {}
    if not a.ver:
        hechas = escribir_sql(cfg.base, datos)
        print("Escrito en %s: %s" % (cfg.base.descripcion(), ", ".join("%s %d" % kv for kv in hechas.items() if kv[1])))
    filas, bien, bytes_fotos = comparar(cfg.base, datos)
    for f in filas:
        print("  %-20s origen %6d  destino %6d  %s" % (f[0], f[1], f[2], f[6]))
    ruta = a.informe or (Path(__file__).resolve().parent.parent / "planificacion" / "etapa-03" / "migracion.md")
    informe(ruta, origen, cfg.base, hechas, filas, bien, bytes_fotos, a.ver)
    print("Informe:", ruta)
    print("MIGRACION: %s" % ("en orden" if bien else "CON DIFERENCIAS"))
    return 0 if bien else 1


if __name__ == "__main__":
    sys.exit(main())
