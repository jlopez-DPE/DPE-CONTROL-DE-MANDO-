# -*- coding: utf-8 -*-
"""
exportar_datos.py - Saca los datos de la base del servicio en un paquete que se carga en otra instancia de SQL Server, también
de una versión anterior (19/11/2026). Un respaldo (.bak) no baja de versión; esto sí.

    turnos\\.venv\\Scripts\\python turnos\\exportar_datos.py                    el paquete, en turnos\\datos\\traslado\\<base>_<fecha>
    turnos\\.venv\\Scripts\\python turnos\\exportar_datos.py --ensayo --zip     además ensaya la carga y deja el .zip (lo de siempre)
    turnos\\.venv\\Scripts\\python turnos\\exportar_datos.py --destino D:\\paquete

Se corre con el servicio detenido (si está encendido, lo dice y no hace nada). Solo lee la base. Con --ensayo carga el paquete en
una base de paso de esta misma instancia (Recepcion_traslado_ensayo), creada con la ordenación del servidor, la compara con la
de origen y la borra. El paquete lleva datos confidenciales: se entrega en una memoria USB, nunca por correo ni por chat.
La carga, en el destino, es cargar_datos.py. Todo lo demás está en traslado.py y en el LEEME-TI.txt del paquete.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import traslado as T               # noqa: E402
from config import Config          # noqa: E402


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Exporta los datos de la base del servicio con bcp nativo, un archivo por tabla.")
    ap.add_argument("--destino", help="carpeta nueva donde armar el paquete (por omisión, turnos\\datos\\traslado\\<base>_<fecha>)")
    ap.add_argument("--ensayo", action="store_true", help="ensaya la carga en una base de paso de esta instancia y la borra")
    ap.add_argument("--ordenacion", default=T.ORDENACION_SERVIDOR, help="la ordenación de la instancia de destino (por omisión, %s)" % T.ORDENACION_SERVIDOR)
    ap.add_argument("--zip", action="store_true", help="deja además el paquete comprimido, al lado de la carpeta")
    a = ap.parse_args(argv)
    base = Config().base
    carpeta = Path(a.destino) if a.destino else T.carpeta_por_omision(base)
    print("Origen: %s" % base.descripcion())
    print("Paquete: %s" % carpeta)
    try:
        m = T.exportar(base, carpeta, ordenacion_destino=a.ordenacion)
    except T.NoSePuede as e:
        print("\nNO SE EXPORTÓ: %s" % e)
        return 1
    print("\nExportado: %d tablas, %d filas en el origen; viajan %d filas en %d archivos. Scripts del esquema: %d."
          % (len(m["tablas"]), m["filas_origen"], m["filas_que_viajan"], sum(1 for t in m["tablas"] if t["viaja"]), len(m["scripts"])))
    if m["ordenacion_destino"]["indices_unicos_con_repetidos"]:
        print("OJO: con la ordenación %s hay índices únicos que chocarían: %s" % (a.ordenacion, ", ".join(m["ordenacion_destino"]["indices_unicos_con_repetidos"])))
    if m["tablas_de_fuera"]:
        print("OJO: tablas fuera de los esquemas del servicio, que no viajan: %s" % ", ".join(m["tablas_de_fuera"]))
    if a.ensayo:
        print("\nEnsayo de carga en %s (ordenación %s):" % (T.ENSAYO, a.ordenacion))
        try:
            r = T.ensayar(base, carpeta, ordenacion=a.ordenacion)
        except Exception as e:   # noqa: BLE001
            r = {"ok": False, "problemas": ["el ensayo no pudo correr: %s" % str(e).splitlines()[0][:300]], "tablas": 0, "filas": 0}
        bien = T.anotar_ensayo(carpeta, r)
        for p in r.get("problemas") or []:
            print("  problema: " + p)
        if not bien:
            print("\nEL ENSAYO NO QUEDÓ IGUAL AL ORIGEN: este paquete no se entrega. Detalle en %s" % (carpeta / "ENSAYO.txt"))
            return 1
        print("Ensayo: %d tablas y %d filas cargadas, todas iguales a la base de origen; llaves foráneas validadas. La base de paso se borró."
              % (r["tablas"], r["filas"]))
    if a.zip:
        z = T.comprimir(carpeta)
        print("\nComprimido: %s (%.1f MB)\nSHA-256 del .zip: %s" % (z, z.stat().st_size / 1048576, T.sha256_de(z)))
    print("\nEl paquete es confidencial: memoria USB, nunca correo ni chat.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
