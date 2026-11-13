# -*- coding: utf-8 -*-
"""
Levanta el servicio de turnos REAL (Flask + Waitress) en 127.0.0.1, con un
SQLite temporal y la clave que se le pase, para que recoger.test.js pruebe el
código del WMS contra él por HTTP. Escribe una línea JSON con los códigos de las
puertas y se queda sirviendo hasta que lo maten.

    turnos\\.venv\\Scripts\\python pruebas_wms\\servicio_de_prueba.py <puerto> <clave>
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "turnos"))

from waitress import serve        # noqa: E402

from almacen import Almacen       # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema   # noqa: E402
from config import Config         # noqa: E402
from servicio import crear_app    # noqa: E402

puerto, clave = int(sys.argv[1]), sys.argv[2]
tmp = Path(tempfile.mkdtemp(prefix="servicio_de_prueba_"))
cfg = Config(ruta_env=tmp / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": clave, "TURNOS_HOST": "127.0.0.1", "TURNOS_PUERTO": str(puerto)})
# Corte 2: tablas propias en Recepcion_pruebas (prefijo p_node_), limpias en cada arranque.
sql = base_de_pruebas("node", cfg.base)
preparar_esquema(sql, reiniciar=True)
alm = Almacen(sql)
app = crear_app(cfg, alm)
print(json.dumps({p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}), flush=True)
# Segunda línea: los códigos de las pantallas de TV (corte 1.1), para mirarlas en el navegador.
print(json.dumps({"pantallas": {p["almacen"]: p["codigo"] for p in alm.asegurar_pantallas(cfg.puertas)}}), flush=True)
serve(app, host="127.0.0.1", port=puerto, threads=4, _quiet=True)
