# -*- coding: utf-8 -*-
"""
_reglas_en_transaccion.py - Para corrida_en_seco.py: corre reglas.py de OTRA carpeta (la version de antes) contra la base del
cierre en UNA transaccion que se deshace al final, y guarda los veredictos de R01 a R15 (estado, severidad y tipo por huella).

    python _reglas_en_transaccion.py <carpeta con el reglas.py de antes> <salida.json>
"""
import contextlib
import io
import json
import sys
from pathlib import Path

carpeta, salida = sys.argv[1], sys.argv[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, carpeta)                # su reglas.py primero; lo demas (pareo, base...) de la carpeta del cierre
import pyodbc  # noqa: E402
import base as B  # noqa: E402

con = pyodbc.connect(B._cadena(B.BASE), autocommit=False)


@contextlib.contextmanager
def en_la_transaccion(database=None, autocommit=True):
    yield con


B.conexion = en_la_transaccion
import reglas as R  # noqa: E402

assert str(Path(R.__file__).resolve().parent) == str(Path(carpeta).resolve()), R.__file__
try:
    sys.argv = ["reglas.py", "--semanas", "5"]
    with contextlib.redirect_stdout(io.StringIO()):
        R.main()
    cur = con.cursor()
    foto = {r[0]: {"regla": r[1].strip(), "estado": r[2], "sev": r[3], "tipo": r[4] or "", "conteo": r[5] or "", "doc": r[6] or ""}
            for r in cur.execute("""SELECT huella, regla_id, estado, severidad_actual, tipo, conteo_wms, documento_erp FROM aud.hallazgo
                                    WHERE regla_id IN (%s)""" % ",".join("?" * 15), *["R%02d" % i for i in range(1, 16)]).fetchall()}
    Path(salida).write_text(json.dumps(foto, ensure_ascii=False), encoding="utf-8")
    print("veredictos de antes: %d" % len(foto))
finally:
    con.rollback()
    con.close()
