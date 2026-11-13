# -*- coding: utf-8 -*-
"""
banco_respaldo_cierre.py - El respaldo diario de AuditoriaCierre (respaldo_cierre.py, 10/11/2026): COPY_ONLY y CHECKSUM,
verificado, rotado (7 aqui y 30 en la copia, solo los archivos con fecha), copiado afuera COMPRIMIDO (11/11/2026: un zip con
el .bak adentro), anotado en ctl.respaldo, cada 23 horas, y restaurable en AuditoriaCierre_pruebas desde la copia comprimida.

    python banco_respaldo_cierre.py

Trabaja en una carpeta propia dentro de C:\\ProgramData\\Recepcion\\respaldos (la que escribe SQL Server) y en otra de copia;
las borra al final, y tambien los renglones de ctl.respaldo que deja. Hace dos respaldos de verdad (unos segundos cada uno).
"""
import datetime as dt
import os
import shutil
import sys
import tempfile
from pathlib import Path

import base as B
import respaldo_cierre as RC

sys.stdout.reconfigure(errors="replace")
fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


CARPETA = RC.CARPETA / ("banco_cierre_%d" % os.getpid())
COPIA = Path(tempfile.mkdtemp(prefix="bcierre_copia_"))
AHORA = dt.datetime.now().replace(microsecond=0)
try:
    print("1. Un respaldo verificado, con su copia y su renglón")
    r = RC.respaldar(CARPETA, AHORA, destino_copia=COPIA)
    arch = Path(r["archivo"] or "x")
    debe(r["ok"] and not r["error"] and arch.exists() and arch.name.startswith(B.BASE + "_") and r["bytes"] > 10 * 1048576,
         "BACKUP COPY_ONLY con CHECKSUM y RESTORE VERIFYONLY: %s, %.0f MB en %.1f s" % (arch.name, r["bytes"] / 1048576, r["segundos"]))
    comprimida = COPIA / (arch.name + ".zip")
    debe(r["copia"]["ok"] and RC.copia_buena(comprimida, arch) and r["copia"]["bytes_original"] == r["bytes"]
         and 0 < r["copia"]["bytes"] == comprimida.stat().st_size < r["bytes"] / 2 and not (COPIA / arch.name).exists(),
         "la copia afuera, comprimida y con el .bak entero adentro: %.0f MB de %.0f MB" % (r["copia"]["bytes"] / 1048576, r["bytes"] / 1048576))
    with B.conexion() as con:
        f = con.cursor().execute("SELECT ok, bytes, copia_ok, copia_destino FROM ctl.respaldo WHERE archivo = ?", str(arch)).fetchone()
    debe(f and f[0] and f[1] == r["bytes"] and f[2] and str(COPIA) in (f[3] or ""), "queda en ctl.respaldo: bueno, su tamaño y la copia")

    print("\n2. Cada 23 horas")
    debe(not RC.debe_respaldar(AHORA + dt.timedelta(hours=1)) and RC.debe_respaldar(AHORA + dt.timedelta(hours=24)),
         "una hora después no toca; un día después sí")

    print("\n3. La rotación: 7 aquí y 30 en la copia, solo los que tienen fecha")
    for d in range(1, 10):
        (CARPETA / ("%s_202610%02d_010000.bak" % (B.BASE, d))).write_bytes(b"viejo")
    (CARPETA / ("%s_para_pruebas.bak" % B.BASE)).write_bytes(b"de corrida_en_seco")
    for d in range(1, 33):
        (COPIA / ("%s_2026%02d%02d_010000.bak" % (B.BASE, 7 + d // 28, 1 + d % 28))).write_bytes(b"x")
    r2 = RC.respaldar(CARPETA, AHORA + dt.timedelta(minutes=1), destino_copia=COPIA, anotar=False)
    locales = [p.name for p in RC.archivos(CARPETA)]
    debe(r2["ok"] and len(locales) == 7 and locales[0] == Path(r2["archivo"]).name and len(r2["borrados"]) == 4,
         "aquí quedan los 7 más nuevos (los 2 de verdad y 5 viejos; se borraron 4)")
    debe((CARPETA / ("%s_para_pruebas.bak" % B.BASE)).exists(), "AuditoriaCierre_para_pruebas.bak no cuenta ni se borra")
    afuera = [p.name for p in RC.copias(COPIA)]
    debe(len(afuera) == 30 and r2["copia"]["ok"] and afuera[0] == Path(r2["archivo"]).name + ".zip" and sum(1 for n in afuera if n.endswith(".zip")) == 2,
         "en la copia quedan 30: las 2 comprimidas de verdad y 28 sueltas de antes, que salen cuando les toca")

    print("\n4. Si la copia falla, el respaldo sigue bueno")
    mala = COPIA / "soy_un_archivo"
    mala.write_bytes(b"x")
    c = RC.copiar(r2["archivo"], mala / "sub")
    debe(not c["ok"] and c["error"], "una copia que no se puede hacer lo dice y no lanza (%s)" % c["error"][:60])

    print("\n5. La copia en la sesión (el servicio sin sesión no tiene G:)")
    viejo = RC._env_turnos
    RC._env_turnos = lambda: {"TURNOS_RESPALDO_COPIA_DIR": str(COPIA), "TURNOS_RESPALDO_COPIA_EN_SESION": "1"}
    debe(RC.copia_dir() == (str(COPIA), True), "con TURNOS_RESPALDO_COPIA_EN_SESION=1 la copia es de la sesión")
    RC._env_turnos = lambda: {"TURNOS_RESPALDO_COPIA_DIR": str(COPIA)}
    debe(RC.copia_dir() == (str(COPIA), False), "sin ella, el respaldo copia solo, a la misma carpeta que Recepción")
    RC._env_turnos = viejo

    print("\n6. La copia comprimida se descomprime y se restaura en AuditoriaCierre_pruebas")
    suelto = RC.descomprimir(comprimida, CARPETA / "restaurar")
    debe(suelto.name == arch.name and suelto.stat().st_size == arch.stat().st_size, "lo que sale del zip es el .bak, del mismo tamaño (%.0f MB)" % (suelto.stat().st_size / 1048576))
    RC.restaurar(suelto)
    comp = RC.comparar()
    debe(comp["aud.regla"][0] == comp["aud.regla"][1] and comp["ctl.parametro"][0] == comp["ctl.parametro"][1] and comp["aud.hallazgo"][1] > 0,
         "la base restaurada tiene las mismas reglas y parámetros, y sus hallazgos (%s)" % comp["aud.hallazgo"][1])
finally:
    with B.conexion() as con:
        con.cursor().execute("DELETE FROM ctl.respaldo WHERE archivo LIKE ?", str(CARPETA) + "%")
    shutil.rmtree(CARPETA, ignore_errors=True)
    shutil.rmtree(COPIA, ignore_errors=True)

print("\n=== RESPALDO DEL CIERRE: %s ===" % ("todo pasa" if not fallas else "%d FALLOS" % len(fallas)))
sys.exit(1 if fallas else 0)
