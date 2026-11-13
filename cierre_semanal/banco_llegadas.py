# -*- coding: utf-8 -*-
"""
banco_llegadas.py - El banco de la pestana de turnos (WMS_Recepcion_Llegada).

La etapa 2 agrega al WMS una pestana con prefijo WMS_. El exportador copia toda
pestana con ese prefijo, y la extraccion rechaza la instantanea entera si trae
una hoja que no esta declarada: el cierre se detendria el dia que aparezca.
Lo que garantiza este banco:

  1. Una instantanea SIN la pestana se extrae con estado ok (lo de hoy).
  2. Una instantanea CON la pestana, con turnos, se extrae con estado ok.
  3. CON la pestana vacia (solo encabezado), tambien ok: es opcional.
  4. La pestana se compara por su llave natural, TurnoID.
  5. Control negativo: una pestana WMS_ que nadie declaro SI da error, asi que
     el banco ve la regla y no pasa de casualidad.

Todo ocurre en una carpeta temporal: no toca data/stg/wms ni su registro.

Correr:  python cierre_semanal/banco_llegadas.py
"""
import gzip
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))

import extraer_wms as E   # noqa: E402

fallas = []


def debe(condicion, mensaje):
    print(("  ok  " if condicion else "  FALLO: ") + mensaje)
    if not condicion:
        fallas.append(mensaje)


# Las columnas de la pestana nueva, en el orden del plan (planificacion/etapa-02/plan.md, seccion 3).
LLEGADA = ["TurnoID", "ServicioID", "Origen", "Puerta", "Almacen", "NumeroTurno", "FechaTurno",
           "HoraLlegada", "Chofer", "Placa", "PlacaMotivo", "PlacaMotivoTexto",
           "FacturaProveedor", "Fotos", "Estado", "Base", "ProveedorID", "ProveedorNombre",
           "ProveedorRNC", "OC_JSON", "Productos_JSON", "ConteoID", "AtendidoPor", "AtencionInicio",
           "AtencionFin", "MotivoCierre", "ClaveDuplicado", "RecogidoEn", "Actualizado"]


def _fila_de(columnas, n):
    """Una fila de relleno, del ancho justo, distinta para cada n."""
    return ["%s-%d" % (c[:6], n) for c in columnas]


def instantanea(con_llegada=False, filas_llegada=2, otra=False):
    """Una instantanea con la forma exacta que arma Controller_Exportador.gs."""
    hojas = {}
    for hoja, columnas in E.ESQUEMA.items():
        cols = [c for c in columnas if c not in E.PROHIBIDAS.get(hoja, set())]
        filas = [_fila_de(cols, 1)]
        hojas[hoja] = {"columnas": cols, "filas": filas, "total": len(filas)}
    hojas["WMS_Config"] = {"columnas": ["Clave", "Valor", "Descripción"], "filas": [], "total": 0}
    if con_llegada:
        filas = []
        for n in range(1, filas_llegada + 1):
            f = _fila_de(LLEGADA, n)
            f[0] = "turno-%04d" % n
            f[14] = "En espera"
            filas.append(f)
        hojas["WMS_Recepcion_Llegada"] = {"columnas": list(LLEGADA), "filas": filas, "total": len(filas)}
    if otra:
        hojas["WMS_Otra"] = {"columnas": ["A", "B"], "filas": [["1", "2"]], "total": 1}
    return {"generado": "2026-10-13 12:00:00", "zona": "America/Santo_Domingo",
            "libro": "Banco", "libro_id": "banco", "version": 1, "hojas": hojas,
            "conteos": {h: d["total"] for h, d in hojas.items()}}


tmp = Path(tempfile.mkdtemp(prefix="banco_llegadas_"))
registro_real = E.REGISTRO
antes_real = registro_real.stat().st_mtime if registro_real.exists() else None
E.DESTINO = tmp / "stg"
E.REGISTRO = E.DESTINO / "registro.json"
E.DESTINO.mkdir(parents=True)


def extraer(nombre, datos):
    ruta = tmp / (nombre + ".json.gz")
    with gzip.open(ruta, "wt", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
    lote = E.extraer(fuente="instantanea", origen=ruta, etiqueta="banco_llegadas")
    time.sleep(1.1)      # el id de cada extraccion es la hora al segundo
    return lote


try:
    print("0. La pestana esta declarada")
    debe("WMS_Recepcion_Llegada" in E.OPCIONALES, "WMS_Recepcion_Llegada esta en OPCIONALES")
    debe(E.LLAVES.get("WMS_Recepcion_Llegada") == ["TurnoID"], "su llave natural es TurnoID")
    debe("WMS_Recepcion_Llegada" not in E.ESQUEMA,
         "no esta en ESQUEMA: si faltara del WMS, no seria reparo")

    print("\n1. Sin la pestana (lo de hoy)")
    sin = extraer("sin", instantanea())
    debe(sin["estado"] == "ok", "estado ok (reparos: %s)" % (sin["reparos"] or "ninguno"))
    debe("WMS_Recepcion_Llegada" not in sin["hojas"], "la pestana no aparece en el lote")

    print("\n2. Con la pestana y dos turnos")
    con = extraer("con", instantanea(con_llegada=True, filas_llegada=2))
    debe(con["estado"] == "ok", "estado ok (reparos: %s)" % (con["reparos"] or "ninguno"))
    d = con["hojas"].get("WMS_Recepcion_Llegada", {})
    debe(d.get("filas_cargadas") == 2, "se cargan los 2 turnos (cargadas: %s)" % d.get("filas_cargadas"))
    debe(d.get("columnas_guardadas") == len(LLEGADA), "se guardan las %d columnas" % len(LLEGADA))
    debe(not d.get("reparos"), "la pestana no trae reparos")
    filas = list(E.cargar(con["extraccion_id"], "WMS_Recepcion_Llegada").values())
    debe(sorted(f["valores"]["TurnoID"] for f in filas) == ["turno-0001", "turno-0002"],
         "los turnos se leen por nombre de encabezado")

    print("\n3. Con la pestana vacia (solo encabezado)")
    vacia = extraer("vacia", instantanea(con_llegada=True, filas_llegada=0))
    debe(vacia["estado"] == "ok", "estado ok (reparos: %s)" % (vacia["reparos"] or "ninguno"))

    print("\n4. Se compara por TurnoID")
    tres = extraer("tres", instantanea(con_llegada=True, filas_llegada=3))
    cmp = E.comparar(con["extraccion_id"], tres["extraccion_id"])
    c = cmp.get("WMS_Recepcion_Llegada", {})
    debe(c.get("llave") == "TurnoID", "la comparacion usa la llave TurnoID")
    debe(c.get("nuevas") == 1 and c.get("desaparecidas") == 0 and c.get("cambiadas") == 0,
         "de 2 a 3 turnos: 1 nuevo, ninguno cambiado ni desaparecido (%s)" % c)

    print("\n5. Control negativo: una pestana WMS_ sin declarar")
    otra = extraer("otra", instantanea(con_llegada=True, otra=True))
    debe(otra["estado"] == "error", "una pestana sin declarar deja la extraccion en error")
    debe(any("WMS_Otra" in r and "no declarada" in r for r in otra["reparos"]),
         "el reparo nombra la pestana: %s" % otra["reparos"][:1])

    print("\n6. El registro real no se toco")
    despues_real = registro_real.stat().st_mtime if registro_real.exists() else None
    debe(despues_real == antes_real, "data/stg/wms/registro.json sigue igual")
finally:
    E.DESTINO = registro_real.parent
    E.REGISTRO = registro_real
    shutil.rmtree(tmp, ignore_errors=True)

print("\n" + ("BANCO DE LLEGADAS: %d FALLOS" % len(fallas) if fallas
              else "BANCO DE LLEGADAS: todo en orden"))
sys.exit(1 if fallas else 0)
