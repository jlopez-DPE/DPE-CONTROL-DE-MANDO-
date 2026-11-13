# -*- coding: utf-8 -*-
"""
banco_migracion.py - migrar_sqlite.py contra un SQLite sintético con el esquema del corte 1.1:
las mismas cuentas, los mismos seq, los mismos bytes, y el Almacen responde igual después.

    turnos\\.venv\\Scripts\\python turnos\\banco_migracion.py
"""
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import migrar_sqlite as M                                   # noqa: E402
from almacen import Almacen                                 # noqa: E402
from base_sql import base_de_pruebas, conectar, preparar_esquema   # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


# El esquema que tenía el servicio en SQLite (corte 1.1), para fabricar un origen de verdad.
ESQUEMA_SQLITE = """
CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE puertas (puerta TEXT PRIMARY KEY, almacen TEXT NOT NULL, codigo TEXT NOT NULL UNIQUE, activa INTEGER NOT NULL DEFAULT 1, creada TEXT NOT NULL);
CREATE TABLE contadores (puerta TEXT NOT NULL, fecha TEXT NOT NULL, ultimo INTEGER NOT NULL, PRIMARY KEY (puerta, fecha));
CREATE TABLE turnos (id TEXT PRIMARY KEY, envio_id TEXT NOT NULL UNIQUE, puerta TEXT NOT NULL, almacen TEXT NOT NULL, fecha TEXT NOT NULL,
    numero INTEGER NOT NULL, llegada TEXT NOT NULL, chofer TEXT NOT NULL, placa TEXT NOT NULL, placa_motivo TEXT NOT NULL, placa_motivo_texto TEXT NOT NULL,
    factura TEXT NOT NULL, ip_huella TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'nuevo', entregado_en TEXT, wms_id TEXT, fotos_completas_en TEXT, creado TEXT NOT NULL,
    proveedor_id TEXT NOT NULL DEFAULT '', proveedor_nombre TEXT NOT NULL DEFAULT '', empresa_texto TEXT NOT NULL DEFAULT '', estado_cola TEXT NOT NULL DEFAULT 'espera',
    hora_estimada TEXT, delante INTEGER, fuera_de_horario INTEGER NOT NULL DEFAULT 0, llamado_en TEXT, atencion_inicio TEXT, atencion_fin TEXT, salida TEXT,
    salida_origen TEXT NOT NULL DEFAULT '', cancelado_por TEXT NOT NULL DEFAULT '', actualizado TEXT, rec_lineas INTEGER, rec_unidades REAL, UNIQUE (puerta, fecha, numero));
CREATE TABLE fotos (id TEXT PRIMARY KEY, turno_id TEXT NOT NULL, orden INTEGER NOT NULL, tipo TEXT NOT NULL, bytes INTEGER NOT NULL, sha256 TEXT NOT NULL, datos BLOB);
CREATE TABLE intentos (huella TEXT NOT NULL, tipo TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE eventos (id INTEGER PRIMARY KEY AUTOINCREMENT, turno_id TEXT NOT NULL, tipo TEXT NOT NULL, hora TEXT NOT NULL, usuario TEXT NOT NULL DEFAULT '',
    wms_id TEXT, origen TEXT NOT NULL, recibido TEXT NOT NULL, UNIQUE (turno_id, tipo, hora));
CREATE TABLE cambios (seq INTEGER PRIMARY KEY AUTOINCREMENT, turno_id TEXT NOT NULL, tipo TEXT NOT NULL, hora TEXT NOT NULL, creado TEXT NOT NULL);
CREATE TABLE intentos_turno (id TEXT PRIMARY KEY, puerta TEXT NOT NULL, almacen TEXT NOT NULL, momento TEXT NOT NULL, hora_estimada TEXT,
    empresa_texto TEXT NOT NULL DEFAULT '', proveedor_id TEXT NOT NULL DEFAULT '', motivo TEXT NOT NULL, turno_id TEXT);
CREATE TABLE pantallas (almacen TEXT PRIMARY KEY, codigo TEXT NOT NULL UNIQUE, activa INTEGER NOT NULL DEFAULT 1, creada TEXT NOT NULL);
CREATE TABLE proveedores_almacen (almacen TEXT NOT NULL, proveedor_id TEXT NOT NULL, nombre TEXT NOT NULL, nombre_busca TEXT NOT NULL,
    ocs INTEGER NOT NULL DEFAULT 0, lineas INTEGER NOT NULL DEFAULT 0, unidades REAL NOT NULL DEFAULT 0, esperadas TEXT, generado TEXT NOT NULL, PRIMARY KEY (almacen, proveedor_id));
CREATE TABLE aperturas_reales (almacen TEXT NOT NULL, fecha TEXT NOT NULL, primer_atender TEXT NOT NULL, turno_id TEXT, PRIMARY KEY (almacen, fecha));
"""


def sqlite_sintetico(ruta):
    con = sqlite3.connect(str(ruta))
    con.executescript(ESQUEMA_SQLITE)
    con.execute("INSERT INTO meta VALUES ('sal', 'sal-del-origen')")
    con.execute("INSERT INTO puertas VALUES ('101', '101', 'codigo101xx', 1, '2026-10-13T08:00:00-04:00')")
    con.execute("INSERT INTO contadores VALUES ('101', '2026-10-15', 3)")
    ids = []
    for n in (1, 2, 3):
        tid = str(uuid.uuid4())
        ids.append(tid)
        con.execute("""INSERT INTO turnos (id, envio_id, puerta, almacen, fecha, numero, llegada, chofer, placa, placa_motivo, placa_motivo_texto, factura, ip_huella,
                       estado, entregado_en, wms_id, fotos_completas_en, creado, proveedor_id, proveedor_nombre, estado_cola, hora_estimada, delante, fuera_de_horario,
                       llamado_en, atencion_inicio, atencion_fin, salida, salida_origen, actualizado, rec_lineas, rec_unidades)
                       VALUES (?, ?, '101', '101', '2026-10-15', ?, ?, 'Chofer', 'A1234', '', '', ?, 'h', 'entregado', '2026-10-15T09:01:00-04:00', ?, '2026-10-15T09:02:00-04:00',
                               ?, '8', 'PLASTIFAR SA', 'atendido', '2026-10-15T10:00:00-04:00', ?, ?, '2026-10-15T09:30:00-04:00', '2026-10-15T09:30:00-04:00',
                               '2026-10-15T09:50:00-04:00', '2026-10-15T11:00:00-04:00', 'qr', '2026-10-15T11:00:00-04:00', 3, 120.5)""",
                    (tid, "envio-%d" % n, n, "2026-10-15T09:0%d:00-04:00" % n, "F-%d" % n, "wms-%d" % n, "2026-10-15T09:0%d:00-04:00" % n, n - 1, 1 if n == 3 else 0))
        for k in range(1, 3):
            datos = bytes([0xff, 0xd8, 0xff, 0xe0]) + bytes([n * 10 + k]) * 50
            con.execute("INSERT INTO fotos VALUES (?, ?, ?, 'image/jpeg', ?, ?, ?)", (str(uuid.uuid4()), tid, k, len(datos), "sha%d%d" % (n, k), datos))
        con.execute("INSERT INTO eventos (turno_id, tipo, hora, usuario, wms_id, origen, recibido) VALUES (?, 'llamado', '2026-10-15T09:30:00-04:00', '7', ?, 'wms', '2026-10-15T09:30:05-04:00')", (tid, "wms-%d" % n))
    # Un hueco en los seq (el 2 se borró alguna vez): el destino tiene que conservar 1 y 3.
    con.execute("INSERT INTO cambios (seq, turno_id, tipo, hora, creado) VALUES (1, ?, 'salida', '2026-10-15T11:00:00-04:00', '2026-10-15T11:00:00-04:00')", (ids[0],))
    con.execute("INSERT INTO cambios (seq, turno_id, tipo, hora, creado) VALUES (3, ?, 'me_voy', '2026-10-15T11:10:00-04:00', '2026-10-15T11:10:00-04:00')", (ids[1],))
    con.execute("INSERT INTO intentos VALUES ('h', 'envio', 1760000000.5)")
    con.execute("INSERT INTO intentos_turno VALUES (?, '101', '101', '2026-10-15T17:10:00-04:00', NULL, 'X', '', 'cierre', NULL)", (str(uuid.uuid4()),))
    con.execute("INSERT INTO pantallas VALUES ('101', 'tv101xxxxx', 1, '2026-10-15T08:00:00-04:00')")
    con.execute("INSERT INTO proveedores_almacen VALUES ('101', '8', 'PLASTIFAR SA', 'PLASTIFAR SA', 2, 5, 300.0, '[{\"x\":1}]', '2026-10-15T08:00:00-04:00')")
    con.execute("INSERT INTO aperturas_reales VALUES ('101', '2026-10-15', '2026-10-15T09:30:00-04:00', ?)", (ids[0],))
    con.commit()
    con.close()
    return ids


print("1. Origen sintético y destino limpio")
tmp = Path(tempfile.mkdtemp(prefix="banco_migra_"))
origen = tmp / "turnos.sqlite"
ids = sqlite_sintetico(origen)
base = base_de_pruebas("bmigra")
preparar_esquema(base, reiniciar=True)
datos = M.leer_sqlite(origen)
debe(len(datos["turnos"]) == 3 and len(datos["fotos"]) == 6 and [c["seq"] for c in datos["cambios"]] == [1, 3], "se lee el origen completo: 3 turnos, 6 fotos, cambios 1 y 3")

print("\n2. La migración")
hechas = M.escribir_sql(base, datos)
filas, bien, bytes_fotos = M.comparar(base, datos)
debe(bien and hechas["turnos"] == 3 and hechas["fotos"] == 6, "cuentas y sumas iguales en las 12 tablas")
debe(bytes_fotos == 6 * 54, "los bytes de las fotos llegaron enteros (%d)" % bytes_fotos)
with conectar(base) as con:
    seqs = [r["seq"] for r in con.todos("SELECT seq FROM {t}.cambios ORDER BY seq")]
    sal = con.escalar("SELECT valor FROM {t}.meta WHERE clave = 'sal'")
    con.ejecutar("INSERT INTO {t}.cambios (turno_id, tipo, hora, creado) VALUES (?, 'salida', 'x', 'y')", (ids[2],))
    siguiente = con.escalar("SELECT MAX(seq) FROM {t}.cambios")
debe(seqs == [1, 3] and siguiente == 4, "los seq se conservan con su hueco y el siguiente sigue después del mayor (%s, %s)" % (seqs, siguiente))
debe(sal == "sal-del-origen", "la sal de meta es la del origen")
try:
    M.escribir_sql(base, datos)
    debe(False, "migrar sobre una base con turnos debió detenerse")
except SystemExit as e:
    debe("no se mezcla" in str(e), "una segunda migración sobre la misma base se detiene")

print("\n3. El Almacen responde igual sobre lo migrado")
alm = Almacen(base)
t = alm.obtener(ids[0])
debe(t and t["numero"] == 1 and t["estado"] == "entregado" and t["wms_id"] == "wms-1" and t["estado_cola"] == "atendido" and t["rec_unidades"] == 120.5
     and t["salida"] == "2026-10-15T11:00:00-04:00" and len(t["fotos"]) == 2 and t["estimacion"]["delante"] == 0, "el turno 1 vuelve con todo lo del corte 1.1")
f = alm.foto(ids[0], t["fotos"][1]["id"])
debe(f and f[1][4] == 12 and len(f[1]) == 54, "la segunda foto del turno 1 trae sus bytes")
debe(alm.obtener(ids[2])["estimacion"]["fuera_de_horario"] is True, "el entero 1 de SQLite es el bit fuera_de_horario")
debe(alm.aperturas_reales() == [{"almacen": "101", "fecha": "2026-10-15", "primer_atender": "2026-10-15T09:30:00-04:00"}], "las aperturas reales llegaron")
debe(alm.proveedor("101", "8")["esperadas"] == [{"x": 1}] and alm.buscar_empresas("101", "plasti")[0]["id"] == "8", "los proveedores y su JSON llegaron")
debe(alm.pantalla("101", "tv101xxxxx") == {"almacen": "101"} and alm.puerta("101", "codigo101xx") == {"puerta": "101", "almacen": "101"}, "puertas y pantallas con sus códigos")
debe(len(alm.turnos_completos()) == 3 and alm.contar(alm.huella("x"), "envio", 10) == 0, "turnos completos para la recalibración; los límites arrancan limpios")
informe = tmp / "migracion.md"
M.informe(informe, origen, base, hechas, filas, bien, bytes_fotos, False)
debe("coinciden" in informe.read_text(encoding="utf-8") and "| turnos | 3 | 3 |" in informe.read_text(encoding="utf-8"), "el informe dice que coinciden, tabla por tabla")

print()
if fallas:
    print("BANCO DE MIGRACIÓN: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE MIGRACIÓN: todo en orden")
