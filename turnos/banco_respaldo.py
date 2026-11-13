# -*- coding: utf-8 -*-
"""
banco_respaldo.py - El respaldo diario (corte 2, F0): archivo verificado, rotación a 7, meta,
aviso en la cola cuando falla, y el «si toca» de 23 horas.

    turnos\\.venv\\Scripts\\python turnos\\banco_respaldo.py

Respalda Recepcion_pruebas (unos 20 MB) en C:\\ProgramData\\Recepcion\\respaldos\\pruebas y limpia al salir.
"""
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import respaldo as R                                        # noqa: E402
from almacen import TZ, Almacen                             # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema      # noqa: E402
from config import Config                                   # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


cfg = Config()
base = base_de_pruebas("brespaldo", cfg.base)
preparar_esquema(base, reiniciar=True)
alm = Almacen(base)
carpeta = Path(cfg.respaldo_dir) / "pruebas"
if carpeta.exists():
    shutil.rmtree(carpeta, ignore_errors=True)
ahora = datetime(2026, 10, 16, 15, 0, tzinfo=TZ)

print("1. Un respaldo verificado")
debe(R.debe_respaldar(base, ahora), "sin respaldo previo: toca")
r = R.respaldar(base, carpeta, conservar=7, ahora=ahora)
debe(r["ok"] and r["archivo"].endswith("Recepcion_pruebas_20261016_150000.bak") and r["bytes"] > 1_000_000, "respalda, verifica y deja el archivo (%s, %.1f MB, %.1f s)" % (r["error"] or "sin error", r["bytes"] / 1048576.0, r["segundos"]))
e = R.estado(base)
debe(e["respaldo_ultimo"] == "2026-10-16T15:00:00-04:00" and e["respaldo_archivo"] == r["archivo"] and e["respaldo_error"] == "", "meta: último, archivo y sin error")
debe(not R.debe_respaldar(base, ahora + timedelta(hours=22)), "22 horas después no toca")
debe(R.debe_respaldar(base, ahora + timedelta(hours=24)), "24 horas después sí")
debe(alm.avisos_operativos() == [], "sin fallo no hay aviso en la cola")

print("\n2. Rotación: se conservan los 7 más nuevos")
for i in range(9):
    (carpeta / ("Recepcion_pruebas_202610%02d_010000.bak" % (1 + i))).write_bytes(b"x")
(carpeta / "Otra_20261001_010000.bak").write_bytes(b"x")       # de otra base: no se toca
r2 = R.respaldar(base, carpeta, conservar=7, ahora=ahora + timedelta(days=1))
quedan = sorted(p.name for p in carpeta.glob("Recepcion_pruebas_*.bak"))
# 9 de mentira (01..09/10) + el real del 16 + el nuevo del 17 = 11; quedan los 7 más nuevos: del 05/10 al 17/10.
debe(r2["ok"] and len(quedan) == 7 and quedan[-1].endswith("20261017_150000.bak") and quedan[0] == "Recepcion_pruebas_20261005_010000.bak" and len(r2["borrados"]) == 4,
     "quedan 7 (los más nuevos): %s … %s; borrados %d" % (quedan[0], quedan[-1], len(r2["borrados"])))
debe((carpeta / "Otra_20261001_010000.bak").exists(), "el archivo de otra base no se toca")

print("\n3. Cuando falla: meta, aviso en la cola y registro")
mala = Path(r"C:\Users\Owner\AppData\Local\Temp\respaldo_sin_permiso_" + "x")      # SQL Server no puede escribir en el perfil del usuario
r3 = R.respaldar(base, mala, conservar=7, ahora=ahora + timedelta(days=2))
debe(not r3["ok"] and r3["error"], "el fallo vuelve en error, no como excepción: %s" % r3["error"][:90])
e = R.estado(base)
debe(e["respaldo_error"] == r3["error"] and e["respaldo_ultimo"] == "2026-10-17T15:00:00-04:00", "meta guarda el error y conserva el último bueno")
av = alm.avisos_operativos()
debe(len(av) == 1 and av[0].startswith("Respaldo de la base fallido") and "17/10" not in av[0] and "2026-10-17 15:00" in av[0], "la cola del WMS recibe el aviso con el último bueno: %s" % av[0][:120])


class Log:
    def __init__(self):
        self.lineas = []

    def info(self, m, *a):
        self.lineas.append(("info", m % a))

    def error(self, m, *a):
        self.lineas.append(("error", m % a))


log = Log()
r4 = R.correr_si_toca(base, carpeta, 7, ahora=ahora + timedelta(days=2, hours=1), log=log)
debe(r4 and r4["ok"] and log.lineas and log.lineas[-1][0] == "info" and "respaldo de Recepcion_pruebas" in log.lineas[-1][1], "correr_si_toca respalda y lo anota en el registro")
debe(R.estado(base)["respaldo_error"] == "" and alm.avisos_operativos() == [], "un respaldo bueno limpia el aviso")
debe(R.correr_si_toca(base, carpeta, 7, ahora=ahora + timedelta(days=2, hours=2), log=log) is None, "una hora después no vuelve a respaldar")

print("\n4. Etapa 5 (E6, D7): la copia fuera de esta PC")
import tempfile                                                 # noqa: E402
from base_sql import conectar                                   # noqa: E402
copia_dir = Path(tempfile.mkdtemp(prefix="respaldo_copia_"))
r5 = R.respaldar(base, carpeta, conservar=7, ahora=ahora + timedelta(days=3), copia_dir=copia_dir)
c5 = r5["copia"] or {}
# 11/11/2026: la copia de afuera va comprimida (<nombre>.bak.zip, con el .bak adentro) y comprobada antes de copiarla.
debe(r5["ok"] and c5.get("ok") and Path(c5["destino"]).name == Path(r5["archivo"]).name + ".zip" and R.copia_buena(c5["destino"], r5["archivo"])
     and c5["bytes_original"] == r5["bytes"] and 0 < c5["bytes"] == Path(c5["destino"]).stat().st_size < r5["bytes"] / 2,
     "el respaldo se copia comprimido, con el .bak entero adentro: %s (%.1f MB, de %.1f MB)"
     % (Path(c5.get("destino") or c5.get("error") or "x").name, c5.get("bytes", 0) / 1048576.0, r5["bytes"] / 1048576.0))
debe(not (copia_dir / Path(r5["archivo"]).name).exists() and not list(Path(tempfile.gettempdir()).glob("respaldo_zip_*")),
     "afuera no queda el .bak suelto, ni aquí la carpeta de paso donde se comprimió")
e = R.estado(base)
debe(e["respaldo_copia_ultimo"] == "2026-10-19T15:00:00-04:00" and e["respaldo_copia_destino"] == c5.get("destino") and e["respaldo_copia_error"] == "", "meta: la copia última, su destino y sin error")
for mes, dias in (("08", 30), ("09", 2)):
    for d in range(1, dias + 1):
        (copia_dir / ("Recepcion_pruebas_2026%s%02d_010000.bak" % (mes, d))).write_bytes(b"x")
r6 = R.respaldar(base, carpeta, conservar=7, ahora=ahora + timedelta(days=4), copia_dir=copia_dir)
quedan = sorted(p_.name for p_ in R.copias(base, copia_dir))
# 32 sueltas de antes (sin comprimir) + la comprimida del 19 + la nueva del 20 = 34; quedan las 30 más nuevas, de las dos clases.
debe(r6["copia"]["ok"] and len(quedan) == 30 and len(r6["copia"]["borrados"]) == 4 and quedan[-1].endswith("20261020_150000.bak.zip") and quedan[0] == "Recepcion_pruebas_20260805_010000.bak",
     "en la copia se conservan 30 (las más nuevas, comprimidas o de antes): %s … %s; borradas %d" % (quedan[0], quedan[-1], len(r6["copia"]["borrados"])))
mala_copia = Path(c5["destino"])                                 # un archivo donde debería ir una carpeta: la copia falla, el respaldo no
r7 = R.respaldar(base, carpeta, conservar=7, ahora=ahora + timedelta(days=5), copia_dir=mala_copia)
e = R.estado(base)
with conectar(base) as con:
    n_err = con.escalar("SELECT COUNT(*) FROM {b}.error WHERE donde = 'respaldo copia'")
debe(r7["ok"] and not r7["copia"]["ok"] and r7["copia"]["error"] and e["respaldo_copia_error"] == r7["copia"]["error"] and e["respaldo_copia_ultimo"] == "2026-10-20T15:00:00-04:00" and n_err == 1 and e["respaldo_error"] == "",
     "si la copia falla, el respaldo local sigue bueno; el error queda en meta y en bit.error (%s)" % r7["copia"]["error"][:70])
log2 = Log()
r8 = R.correr_si_toca(base, carpeta, 7, ahora=ahora + timedelta(days=6, hours=1), log=log2, copia_dir=copia_dir)
debe(r8 and r8["copia"]["ok"] and any(l[0] == "info" and "copia del respaldo fuera de esta PC" in l[1] for l in log2.lineas) and R.estado(base)["respaldo_copia_error"] == "",
     "correr_si_toca copia y lo anota en el registro; el error de la copia se limpia")
shutil.rmtree(copia_dir, ignore_errors=True)

print("\n5. La copia desde la sesión (copia_respaldo.py, 10/11/2026): cuando el servicio corre sin sesión no hay G:")
import copia_respaldo as CR     # noqa: E402
copia_dir = Path(tempfile.mkdtemp(prefix="respaldo_copia_sesion_"))
locales = R.archivos(base, carpeta)
faltan = CR.faltan(base, carpeta, copia_dir)
debe(len(locales) >= 2 and [p_.name for p_ in faltan] == sorted(p_.name for p_ in locales), "con la copia vacía faltan todos los locales, del más viejo al más nuevo (%d)" % len(faltan))
r9 = CR.copiar_pendientes(base, carpeta, copia_dir, ahora=ahora + timedelta(days=7))
e = R.estado(base)
debe(r9["ok"] and len(r9["copiados"]) == len(locales) and all(R.copia_buena(copia_dir / (p_.name + ".zip"), p_) for p_ in locales)
     and not any((copia_dir / p_.name).exists() for p_ in locales)
     and e["respaldo_copia_ultimo"] == "2026-10-23T15:00:00-04:00" and e["respaldo_copia_error"] == "",
     "copia todos, comprimidos y enteros, y lo anota en meta como el servicio")
r10 = CR.copiar_pendientes(base, carpeta, copia_dir, ahora=ahora + timedelta(days=7, hours=1))
debe(r10["ok"] and r10["copiados"] == [], "la vuelta siguiente no copia nada: ya están")
(copia_dir / (locales[0].name + ".zip")).write_bytes(b"cortado")
r11 = CR.copiar_pendientes(base, carpeta, copia_dir, ahora=ahora + timedelta(days=7, hours=2))
debe(r11["copiados"] == [locales[0].name] and R.copia_buena(copia_dir / (locales[0].name + ".zip"), locales[0]), "una copia cortada (un zip que no abre) se vuelve a copiar")
# La copia sin comprimir de antes del 11/11: «falta» la comprimida; al copiarla, reemplaza a la suelta.
(copia_dir / (locales[1].name + ".zip")).unlink()
shutil.copy2(str(locales[1]), str(copia_dir / locales[1].name))
debe([p_.name for p_ in CR.faltan(base, carpeta, copia_dir)] == [locales[1].name], "un respaldo que afuera solo está sin comprimir (de antes del 11/11) cuenta como pendiente")
r11b = CR.copiar_pendientes(base, carpeta, copia_dir, ahora=ahora + timedelta(days=7, hours=2))
debe(r11b["copiados"] == [locales[1].name] and not (copia_dir / locales[1].name).exists() and R.copia_buena(copia_dir / (locales[1].name + ".zip"), locales[1]),
     "al copiarlo comprimido, la copia suelta de antes se quita: queda una sola, la comprimida")
r12 = CR.copiar_pendientes(base, carpeta, "Q:\\no\\existe", ahora=ahora + timedelta(days=7, hours=3))
e = R.estado(base)
debe(not r12["ok"] and "unidad Q:" in r12["error"] and e["respaldo_copia_error"] == r12["error"] and e["respaldo_copia_ultimo"] == "2026-10-23T17:00:00-04:00",
     "sin la unidad (Drive no corre en la sesión) lo dice en meta y no toca la última copia buena (%s)" % r12["error"][:60])
debe(CR.copiar_pendientes(base, carpeta, "", ahora=ahora)["ok"], "sin carpeta de copia no hace nada")
from config import Config     # noqa: E402
c_sin = Config(ruta_env=AQUI / "no.env", usar_entorno=False, extra={"TURNOS_RESPALDO_COPIA_DIR": "G:\\x"})
c_con = Config(ruta_env=AQUI / "no.env", usar_entorno=False, extra={"TURNOS_RESPALDO_COPIA_DIR": "G:\\x", "TURNOS_RESPALDO_COPIA_EN_SESION": "1"})
debe(not c_sin.respaldo_copia_en_sesion and c_con.respaldo_copia_en_sesion, "TURNOS_RESPALDO_COPIA_EN_SESION: 0 por omisión; con 1 el servicio deja la copia a la sesión")
# 10/11/2026: también los respaldos de la base del cierre, que quedan en la misma carpeta; solo los que tienen fecha
from types import SimpleNamespace     # noqa: E402
for nombre in ("AuditoriaCierre_20261109_184500.bak", "AuditoriaCierre_20261110_184500.bak", "AuditoriaCierre_para_pruebas.bak"):
    (carpeta / nombre).write_bytes(b"cierre " + nombre.encode())
rc = CR.copiar_pendientes(SimpleNamespace(base="AuditoriaCierre"), carpeta, copia_dir, ahora=ahora + timedelta(days=8), meta_base=base)
with conectar(base) as con:
    mc = {k: con.escalar("SELECT valor FROM {t}.meta WHERE clave = ?", (k,)) for k in ("respaldo_copia_auditoriacierre_ultimo", "respaldo_copia_auditoriacierre_error")}
debe(rc["ok"] and rc["copiados"] == ["AuditoriaCierre_20261109_184500.bak", "AuditoriaCierre_20261110_184500.bak"] and not list(copia_dir.glob("AuditoriaCierre_para_pruebas*"))
     and sorted(p_.name for p_ in copia_dir.glob("AuditoriaCierre_*")) == ["AuditoriaCierre_20261109_184500.bak.zip", "AuditoriaCierre_20261110_184500.bak.zip"]
     and mc["respaldo_copia_auditoriacierre_ultimo"] == "2026-10-24T15:00:00-04:00" and mc["respaldo_copia_auditoriacierre_error"] == "",
     "los de AuditoriaCierre con fecha también se copian (no el de paso de corrida_en_seco), y se anotan aparte en meta")

print("\n6. La copia comprimida sirve (11/11/2026): se descomprime y se restaura en una base de paso")
import hashlib                  # noqa: E402


def huella(ruta):
    h = hashlib.sha256()
    with open(str(ruta), "rb") as f_:
        for trozo in iter(lambda: f_.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


ultimo = locales[0]
zip_ultimo = copia_dir / (ultimo.name + ".zip")
suelto = R.descomprimir(zip_ultimo, tmp_rest := Path(tempfile.mkdtemp(prefix="respaldo_descomprimido_")))
debe(suelto.name == ultimo.name and suelto.stat().st_size == ultimo.stat().st_size and huella(suelto) == huella(ultimo),
     "lo que sale del zip es el mismo .bak, byte por byte (%.1f MB)" % (suelto.stat().st_size / 1048576.0))
shutil.rmtree(tmp_rest, ignore_errors=True)
DESTINO = "Recepcion_restauracion_banco"
antes_hay = R.filas_por_tabla(base, base.base)
rp = R.probar_copia(base, copia_dir, carpeta, destino=DESTINO, conservar=True)
debe(rp["ok"] and Path(rp["copia"]).name == zip_ultimo.name and rp["bytes_bak"] == ultimo.stat().st_size,
     "toma la copia comprimida más nueva, la descomprime y la restaura en %s (%.1f s%s)" % (DESTINO, rp["segundos"], ("; " + rp["error"]) if rp["error"] else ""))
tabla_meta = base.esquema("turnos") + ".meta"
iguales = sum(1 for t_, n_ in rp["restaurada"].items() if antes_hay.get(t_) == n_)
debe(rp["ok"] and set(rp["restaurada"]) == set(antes_hay) and rp["restaurada"].get(tabla_meta, 0) > 0 and iguales >= len(antes_hay) - 3,
     "la base restaurada trae las mismas %d tablas, y %d con las mismas filas que la de ahora (lo demás entró después del respaldo)" % (rp["tablas"], iguales))
with conectar(base, "master") as con:
    debe(con.escalar("SELECT DB_ID(?)", (DESTINO,)) is not None, "con conservar, la base restaurada sigue ahí para mirarla")
debe(not (carpeta / "restaurar").exists(), "el .bak descomprimido se borra siempre")
R.borrar_base(base, DESTINO)
rp2 = R.probar_copia(base, copia_dir, carpeta, destino=DESTINO)
with conectar(base, "master") as con:
    debe(rp2["ok"] and con.escalar("SELECT DB_ID(?)", (DESTINO,)) is None, "sin conservar (como corre --probar-copia), la base de paso se borra al terminar")
for fn, que in ((lambda: R.restaurar(base, ultimo, base.base), "restaurar"), (lambda: R.borrar_base(base, base.base), "borrar")):
    try:
        fn()
        debe(False, "%s sobre la base del servicio tiene que negarse" % que)
    except ValueError:
        debe(True, "%s sobre la base del servicio se niega: solo trabaja en otra base" % que)
(copia_dir / "Recepcion_pruebas_20991231_235959.bak.zip").write_bytes(b"esto no es un zip")
rp3 = R.probar_copia(base, copia_dir, carpeta, destino=DESTINO)
debe(not rp3["ok"] and rp3["error"] and not (carpeta / "restaurar").exists(), "una copia dañada lo dice y no lanza (%s)" % rp3["error"][:60])
shutil.rmtree(copia_dir, ignore_errors=True)

shutil.rmtree(carpeta, ignore_errors=True)
print()
if fallas:
    print("BANCO DE RESPALDO: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE RESPALDO: todo en orden")
