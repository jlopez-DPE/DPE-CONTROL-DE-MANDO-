# -*- coding: utf-8 -*-
"""
Puente de solo lectura entre un banco de Node y el SIC: recibe una consulta por la entrada y devuelve las filas en JSON.

Hace de «ejecutarConsultaSQL» del WMS para probar en esta PC un reporte del Monitor contra el SIC de verdad, con el mismo SQL
que mandaría el WMS. Imita lo que entrega el servicio del WMS: cada valor llega como texto y una columna nula no llega.
Usa el lector del proyecto (src/sic.py): la misma conexión de solo lectura y el mismo rechazo de cualquier sentencia que
no sea un SELECT. No imprime datos por su cuenta: solo responde al banco.

    python puente_sic.py            la consulta llega por la entrada estándar
    python puente_sic.py --bases    los nombres de las dos bases, para armar los nombres de tres partes
"""
import datetime
import decimal
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import sic  # noqa: E402


def texto(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, decimal.Decimal):
        return format(v, "f")
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    if isinstance(v, bytes):
        return v.hex()
    return str(v)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if "--bases" in sys.argv:
        print(json.dumps({"dpe": sic.DPE, "opt": sic.OPT}))
        return 0
    sql = sys.stdin.buffer.read().decode("utf-8")
    if sic._PROHIBIDO.search(sql):
        print(json.dumps({"error": "solo lectura: la consulta trae una sentencia de escritura y no se ejecuta"}))
        return 2
    try:
        with sic.conexion(sic.DPE) as con:
            cur = con.cursor()
            t0 = time.time()
            cur.execute(sql)
            cols = [c[0] for c in cur.description]
            filas = cur.fetchall()
            s = time.time() - t0
    except Exception as e:  # el banco enseña el error de SQL tal cual
        print(json.dumps({"error": str(e)[:1500]}))
        return 1
    print(json.dumps({"s": round(s, 3), "filas": [{c: texto(v) for c, v in zip(cols, f) if v is not None} for f in filas]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
