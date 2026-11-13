# -*- coding: utf-8 -*-
"""
banco_instancia.py - Un solo servicio, un solo puente y un solo escenario por base (instancia.py, 03/11/2026).

    turnos\\.venv\\Scripts\\python turnos\\banco_instancia.py

1. El candado dentro de un proceso: por programa y por base; soltado, se vuelve a tomar.
2. Entre procesos: lo tiene otro, se dice quién; si ese proceso muere (matado, no cerrado), el candado queda libre.
3. correr.py, puente.py y escenario_capturas.py no arrancan si ya corre otro sobre su base: salen con el mensaje,
   antes de abrir el puerto, el bot o las tablas.

Los programas de la sección 3 corren sobre Recepcion_pruebas (prefijos p_binst_ y p_binst_esc_), sin token de Telegram,
en 127.0.0.1 y con carpetas temporales: si el candado fallara, no mandarían nada ni tocarían la base real.
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import instancia as I                                         # noqa: E402
from base_sql import base_de_pruebas                          # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="binst_"))
A = SimpleNamespace(base="Recepcion_pruebas", prefijo="p_binst_a_")
B = SimpleNamespace(base="Recepcion_pruebas", prefijo="p_binst_b_")

print("1. El candado dentro de un proceso")
debe(I.clave("servicio", SimpleNamespace(base="Recepcion", prefijo="")) == "servicio.recepcion" and I.clave("escenario", A) == "escenario.recepcion_pruebas.p_binst_a_",
     "la clave: programa.base.prefijo, en minúsculas (la base real no tiene prefijo)")
c1 = I.tomar("prueba", A)
debe(c1 is not None, "el primero lo toma")
debe(I.tomar("prueba", A) is None, "el segundo, aunque sea el mismo proceso, no")
c2, c3 = I.tomar("prueba", B), I.tomar("otro", A)
debe(c2 is not None and c3 is not None, "otra base u otro programa: candados aparte (el escenario no estorba al servicio)")
q = I.quien("prueba", A)
debe(q and q["pid"] == os.getpid() and q["programa"] == "prueba" and len(q["desde"]) == 19, "queda escrito quién lo tiene: el PID y desde cuándo")
c1.soltar()
c1b = I.tomar("prueba", A)
debe(c1b is not None, "soltado, se vuelve a tomar")
for c in (c1b, c2, c3):
    c.soltar()

print("\n2. Entre procesos: quién lo tiene, y sin candado colgado")
# Con el Python base (sin el lanzador del entorno virtual): el PID del hijo es el del intérprete que toma el candado.
hijo = subprocess.Popen([getattr(sys, "_base_executable", sys.executable), "-c",
                         "import sys, time; sys.path.insert(0, %r); import instancia as I; from types import SimpleNamespace as N; "
                         "c = I.tomar('prueba', N(base=%r, prefijo=%r)); print('tomado' if c else 'ocupado', flush=True); time.sleep(120)"
                         % (str(AQUI), A.base, A.prefijo)], stdout=subprocess.PIPE, text=True)
linea = hijo.stdout.readline().strip()
debe(linea == "tomado", "otro proceso toma el candado")
debe(I.tomar("prueba", A) is None, "mientras ese proceso vive, aquí no se puede tomar")
m = I.mensaje("prueba", A, I.quien("prueba", A))
debe(("PID %d" % hijo.pid) in m and "Recepcion_pruebas (p_binst_a_)" in m and "Ctrl-C" in m, "el mensaje dice quién lo tiene (PID %d), la base y qué hacer" % hijo.pid)
hijo.kill()
hijo.wait(10)
c = I.tomar("prueba", A)
debe(c is not None, "matado el proceso (sin cerrarlo bien), el candado queda libre: el sistema lo suelta")
c.soltar()

print("\n3. Los programas no arrancan si ya corre otro")
base_esc = base_de_pruebas("binst_esc")
P = SimpleNamespace(base="Recepcion_pruebas", prefijo="p_binst_")
tenidos = [I.tomar("servicio", P), I.tomar("puente", P), I.tomar("escenario", base_esc)]
debe(all(tenidos), "este banco hace de «el que ya corre»: servicio y puente sobre p_binst_, escenario sobre p_binst_esc_")
(tmp / "puente").mkdir()
# 11/11/2026: correr.py ya no arranca sin sus parámetros obligatorios (config.exigir): este banco le da los de verdad, para
# que llegue al candado, que es lo que aquí se prueba.
(tmp / "parametros").mkdir(exist_ok=True)
for nombre in ("almacenes.json", "duraciones.json", "llegadas.json"):
    shutil.copy2(str(AQUI / "parametros" / nombre), str(tmp / "parametros" / nombre))
entorno = dict(os.environ, TURNOS_SQL_BASE=P.base, TURNOS_SQL_PREFIJO=P.prefijo, TURNOS_BOT_TOKEN="", TURNOS_TELEGRAM_MODO="apagado",
               TURNOS_HOST="127.0.0.1", TURNOS_PUERTO=str(puerto_libre()), TURNOS_BASE_URL="http://127.0.0.1:1", TURNOS_PARAMETROS_DIR=str(tmp / "parametros"),
               TURNOS_SALIDA_DIR=str(tmp / "salida"), TURNOS_RESPALDO_DIR=str(tmp / "respaldos"), TURNOS_RESPALDO_COPIA_DIR="",
               TURNOS_N8N_WEBHOOK="", TURNOS_PUENTE_DIR=str(tmp / "puente"), TURNOS_DEV_TODAS_FUNCIONES="", PYTHONIOENCODING="utf-8")
programas = [("servicio", [sys.executable, str(AQUI / "correr.py")], ["Servicio de turnos en", "Bot de Telegram"]),
             ("puente", [sys.executable, str(AQUI / "puente.py"), "--una-vez"], ["exportados:"]),
             ("escenario", [sys.executable, str(AQUI / "escenario_capturas.py"), "--puerto", str(puerto_libre()), "--nombre", "binst_esc"], ["ESCENARIO LISTO"])]
for programa, orden, no_debe in programas:
    t0 = time.time()
    try:
        r = subprocess.run(orden, env=entorno, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        salida, codigo = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        salida, codigo = "(no salió en 90 s) " + str(e.stdout or "") + str(e.stderr or ""), None
    seg = time.time() - t0
    debe(codigo not in (0, None) and ("Ya corre otro " + I.NOMBRES[programa]) in salida and ("PID %d" % os.getpid()) in salida,
         "%s: sale (código %s, %.1f s) con «Ya corre otro %s … (PID %d …)»" % (programa, codigo, seg, I.NOMBRES[programa], os.getpid()))
    debe(not any(x in salida for x in no_debe), "%s: sale antes de arrancar nada (sin «%s»)" % (programa, "», «".join(no_debe)))
    if codigo in (0, None) or "Ya corre otro" not in salida:
        print("    salida: " + salida.strip()[-400:].replace("\n", "\n    "))
for c in tenidos:
    if c:
        c.soltar()
for f in I.CARPETA.glob("*.p_binst*.json"):         # los «quién lo tiene» de este banco
    f.unlink(missing_ok=True)

print()
if fallas:
    print("BANCO DE INSTANCIA: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE INSTANCIA: todo en orden")
