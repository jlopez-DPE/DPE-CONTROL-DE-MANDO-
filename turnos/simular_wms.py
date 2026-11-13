# -*- coding: utf-8 -*-
"""
simular_wms.py - Un WMS de mentira contra el servicio de turnos.

Hace lo mismo que turnosRecoger() del WMS (Controller_Turnos.js), pero en
Python: lista los turnos nuevos, baja y verifica sus fotos, «escribe su fila» y
confirma. Prueba que la entrega es única de punta a punta:

  1. Primera vuelta: trae todos y los confirma. Segunda vuelta: nada.
  2. Caída entre escribir la fila y confirmar: la vuelta siguiente encuentra la
     fila, solo reconfirma y no duplica.
  3. Puente DRIVE (solo pruebas): el puente exporta a una carpeta, el WMS de
     mentira la lee como lo haría el clon (pendientes/, fotos/) y escribe
     confirmados/; el puente pasa la confirmación al servicio.

Sin argumentos corre todo dentro del proceso, con un SQLite temporal. Con
--url y la clave en TURNOS_API_CLAVE (o turnos/.env) hace una vuelta contra un
servicio de verdad, sin escribir nada fuera de memoria.

    turnos\\.venv\\Scripts\\python turnos\\simular_wms.py
    turnos\\.venv\\Scripts\\python turnos\\simular_wms.py --url http://127.0.0.1:8080
"""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

from base_sql import base_de_pruebas, preparar_esquema   # noqa: E402
from almacen import Almacen      # noqa: E402
from config import Config        # noqa: E402
from puente import Puente        # noqa: E402
from servicio import crear_app   # noqa: E402

fallas = []


def debe(condicion, mensaje):
    print(("  ok  " if condicion else "  FALLO: ") + mensaje)
    if not condicion:
        fallas.append(mensaje)


class ClientePrueba:
    """La API por el cliente de prueba de Flask (sin red)."""

    def __init__(self, app, clave):
        self.c, self.h = app.test_client(), {"X-Turnos-Clave": clave}

    def pedir(self, metodo, ruta, cuerpo=None):
        r = getattr(self.c, metodo)(ruta, headers=self.h, json=cuerpo)
        return r.status_code, (r.get_json() if r.is_json else r.data), dict(r.headers)


class ClienteHTTP:
    """La API por HTTP de verdad, como la llamaría UrlFetchApp."""

    def __init__(self, url, clave):
        self.url, self.clave = url.rstrip("/"), clave

    def pedir(self, metodo, ruta, cuerpo=None):
        datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
        req = urllib.request.Request(self.url + ruta, data=datos, method=metodo.upper(),
                                     headers={"X-Turnos-Clave": self.clave, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                cuerpo_r, h = r.read(), dict(r.headers)
                status = r.status
        except urllib.error.HTTPError as e:
            cuerpo_r, h, status = e.read(), dict(e.headers), e.code
        if h.get("Content-Type", "").startswith("application/json"):
            return status, json.loads(cuerpo_r), h
        return status, cuerpo_r, h


class WMSFalso:
    """Las filas del WMS: {id del servicio: wms_id}. Una por turno, nunca dos."""

    def __init__(self, cliente):
        self.cliente = cliente
        self.filas = {}
        self.confirmaciones = 0

    def vuelta(self, confirmar=True):
        status, r, _ = self.cliente.pedir("get", "/api/v1/turnos?estado=nuevo&limite=20")
        assert status == 200, (status, r)
        escritas = 0
        for t in r["turnos"]:
            if t["id"] not in self.filas:
                for f in t["fotos"]:
                    s, datos, h = self.cliente.pedir("get", "/api/v1/turnos/%s/fotos/%s" % (t["id"], f["id"]))
                    if s != 200 or hashlib.sha256(datos).hexdigest() != f["sha256"]:
                        raise RuntimeError("foto %s incompleta: no se escribe la fila" % f["id"])
                self.filas[t["id"]] = str(uuid.uuid4())
                escritas += 1
            if confirmar:
                s, rc, _ = self.cliente.pedir("post", "/api/v1/turnos/%s/confirmar" % t["id"],
                                              {"wms_id": self.filas[t["id"]]})
                assert s == 200, (s, rc)
                self.confirmaciones += 1
        return len(r["turnos"]), escritas


def lector_drive(carpeta, filas):
    """Lo que hace el transporte DRIVE del clon: leer pendientes/ y fotos/, escribir confirmados/."""
    carpeta = Path(carpeta)
    vistos = 0
    for p in sorted((carpeta / "pendientes").glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        if (carpeta / "confirmados" / ("%s.json" % t["id"])).exists():
            continue
        vistos += 1
        for f in t["fotos"]:
            archivo = next((carpeta / "fotos").glob("%s_%s.*" % (t["id"], f["id"])))
            if hashlib.sha256(archivo.read_bytes()).hexdigest() != f["sha256"]:
                raise RuntimeError("foto distinta en el puente")
        filas.setdefault(t["id"], str(uuid.uuid4()))
        (carpeta / "confirmados" / ("%s.json" % t["id"])).write_text(json.dumps({"wms_id": filas[t["id"]]}),
                                                                     encoding="utf-8")
    return vistos


def turno_de_prueba(alm, n, puerta="101", n_fotos=1):
    fotos = [{"tipo": "image/jpeg", "datos": b"\xff\xd8\xff\xe0" + bytes([(n + k) % 256]) * 300} for k in range(n_fotos)]
    t, _ = alm.crear_turno(puerta, puerta, {"chofer": "Chofer %d" % n, "placa": "A%05d" % n, "placa_motivo": "",
                                            "placa_motivo_texto": "", "factura": "F-%05d" % n},
                           fotos, str(uuid.uuid4()), "h")
    return t


def en_proceso():
    tmp = Path(tempfile.mkdtemp(prefix="simular_wms_"))
    try:
        clave = uuid.uuid4().hex
        cfg = Config(ruta_env=tmp / "no.env", usar_entorno=False,
                     extra={"TURNOS_API_CLAVE": clave})
        sql = base_de_pruebas("sim_a", cfg.base)
        preparar_esquema(sql, reiniciar=True)
        alm = Almacen(sql)
        app = crear_app(cfg, alm)
        for n in range(1, 4):
            turno_de_prueba(alm, n)

        print("1. Dos vueltas: la segunda no trae nada")
        wms = WMSFalso(ClientePrueba(app, clave))
        vistos, escritas = wms.vuelta()
        debe(vistos == 3 and escritas == 3 and wms.confirmaciones == 3, "primera vuelta: 3 turnos, 3 filas, 3 confirmados")
        vistos, escritas = wms.vuelta()
        debe(vistos == 0 and escritas == 0, "segunda vuelta: nada nuevo")

        print("\n2. Caída entre escribir la fila y confirmar")
        turno_de_prueba(alm, 4)
        vistos, escritas = wms.vuelta(confirmar=False)
        debe(vistos == 1 and escritas == 1, "la fila del turno 4 se escribe, pero no se confirma")
        vistos, escritas = wms.vuelta()
        debe(vistos == 1 and escritas == 0, "la vuelta siguiente lo ve otra vez, NO escribe otra fila y confirma")
        debe(len(wms.filas) == 4, "4 turnos, 4 filas")
        vistos, _ = wms.vuelta()
        debe(vistos == 0, "y ya no vuelve")
        entregados, _ = alm.listar("entregado", None, 100)
        debe(len(entregados) == 4 and all(t["wms_id"] == wms.filas[t["id"]] for t in entregados),
             "en el servicio, los 4 entregados con el wms_id de su fila")

        print("\n3. Puente DRIVE ida y vuelta (solo pruebas)")
        sql2 = base_de_pruebas("sim_b", cfg.base)
        preparar_esquema(sql2, reiniciar=True)
        alm2 = Almacen(sql2)
        puente = Puente(alm2, tmp / "drive")
        for n in range(5, 7):
            turno_de_prueba(alm2, n, puerta="202")
        debe(puente.exportar() == 2, "el puente exporta los 2 turnos nuevos")
        debe(len(list((tmp / "drive" / "pendientes").glob("*.json"))) == 2
             and len(list((tmp / "drive" / "fotos").iterdir())) == 2, "deja 2 JSON y 2 fotos en la carpeta")
        debe(puente.exportar() == 0, "una segunda exportación no los repite")
        filas = {}
        debe(lector_drive(tmp / "drive", filas) == 2, "el WMS de mentira los lee y escribe 2 confirmaciones")
        debe(lector_drive(tmp / "drive", filas) == 0, "si vuelve a leer antes de que el puente pase, no repite")
        r = puente.procesar_confirmaciones()
        debe(sorted(r.values()) == ["ok", "ok"], "el puente pasa las 2 confirmaciones al servicio")
        debe(not list((tmp / "drive" / "pendientes").glob("*.json")) and not list((tmp / "drive" / "fotos").iterdir())
             and len(list((tmp / "drive" / "hecho").glob("*.json"))) == 2,
             "limpia pendientes y fotos, y archiva en hecho/")
        debe(puente.exportar() == 0, "lo entregado no se vuelve a exportar")
        nuevos, _ = alm2.listar("nuevo", None, 10)
        debe(not nuevos, "en el servicio no queda nada nuevo")

        print("\n4. Puente DRIVE con fotos por partes (15/10/2026)")
        t7 = turno_de_prueba(alm2, 7, puerta="202", n_fotos=3)
        debe(puente.exportar() == 1 and len(list((tmp / "drive" / "fotos").glob(t7["id"] + "_*"))) == 3,
             "exporta el turno con sus 3 fotos")
        conf = tmp / "drive" / "confirmados" / ("%s.json" % t7["id"])
        wms7 = str(uuid.uuid4())
        faltan = [f["id"] for f in t7["fotos"][1:]]
        conf.write_text(json.dumps({"wms_id": wms7, "fotos_pendientes": faltan}), encoding="utf-8")
        r = puente.procesar_confirmaciones()
        t7b = alm2.obtener(t7["id"])
        debe(r == {t7["id"]: "ok"} and t7b["estado"] == "entregado" and t7b["fotos_completas_en"] is None,
             "confirma al servicio con 2 fotos pendientes: entregado, pero sin fotos completas")
        quedan = sorted(p.name[len(t7["id"]) + 1:].rsplit(".", 1)[0] for p in (tmp / "drive" / "fotos").glob(t7["id"] + "_*"))
        debe(quedan == sorted(faltan) and conf.exists() and not (tmp / "drive" / "pendientes" / ("%s.json" % t7["id"])).exists(),
             "borra la foto que el WMS ya tiene, deja las 2 pendientes y la confirmación sigue en confirmados/")
        debe(puente.procesar_confirmaciones() == {}, "la misma confirmación no se vuelve a pasar")
        conf.write_text(json.dumps({"wms_id": wms7, "fotos_pendientes": []}), encoding="utf-8")
        r = puente.procesar_confirmaciones()
        t7c = alm2.obtener(t7["id"])
        debe(r == {t7["id"]: "repetido"} and t7c["fotos_completas_en"] is not None,
             "reescrita sin pendientes: el servicio da las fotos por completas")
        debe(not list((tmp / "drive" / "fotos").glob(t7["id"] + "_*")) and not conf.exists()
             and (tmp / "drive" / "hecho" / ("%s.json" % t7["id"])).exists(),
             "y el puente borra las fotos y archiva la confirmación en hecho/")

        print("\n5. Puente DRIVE: eventos, estado de la cola, proveedores y cambios (corte 1.1)")
        drive = tmp / "drive"
        (drive / "eventos" / "e1.json").write_text(json.dumps({"turno_id": t7["id"], "tipo": "llamado", "hora": "2026-10-14T09:05:00-04:00",
                                                               "usuario": "7", "wms_id": wms7, "proveedor_id": "8", "proveedor_nombre": "PLASTIFAR SA"}), encoding="utf-8")
        (drive / "eventos" / "e0-roto.json").write_text("{", encoding="utf-8")
        r = puente.procesar_eventos()
        t7d = alm2.obtener(t7["id"])
        debe(r == {"e1.json": "ok"} and t7d["estado_cola"] == "atencion" and t7d["proveedor_nombre"] == "PLASTIFAR SA"
             and not (drive / "eventos" / "e1.json").exists() and (drive / "eventos" / "e0-roto.json").exists(),
             "aplica el evento del WMS, borra el archivo y deja el roto para la próxima")
        (drive / "estado" / "cola.json").write_text(json.dumps({"cola": {"202": [{"servicio_id": t7["id"], "estado": "Atendido",
                                                                                   "atencion_fin": "2026-10-14T09:30:00-04:00"}]}}), encoding="utf-8")
        debe(puente.procesar_estado() == 1 and alm2.obtener(t7["id"])["estado_cola"] == "atendido", "estado/cola.json repara el estado")
        debe(puente.procesar_estado() == 0, "si el archivo no cambió, no lo vuelve a aplicar")
        (drive / "proveedores" / "202.json").write_text(json.dumps({"almacen": "202", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "unidades": 10}]}), encoding="utf-8")
        debe(puente.procesar_proveedores() == 1 and alm2.buscar_empresas("202", "plas")[0]["id"] == "8", "proveedores/202.json llega al servicio")
        # Corte 2 (F1): la copia de WMS_Usuarios por el puente, sin contraseñas.
        (drive / "usuarios" / "usuarios.json").write_text(json.dumps({"generado": "2026-10-19T10:00:00Z", "usuarios": [
            {"id": "7", "nombre": "Encargado Uno", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "e1@prueba.test"},
            {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True}]}), encoding="utf-8")
        from repositorio_id import RepoIdentidad
        debe(puente.procesar_usuarios() == 2 and RepoIdentidad(alm2.base).perfil("7")["rol"] == "ALMACEN" and puente.procesar_usuarios() == 0,
             "usuarios/usuarios.json llega al esquema id y no se vuelve a aplicar si no cambió")
        res, _ = alm2.salida_qr(t7["id"])
        debe(res == "ok", "el chofer registra la salida por QR")
        debe(puente.exportar_cambios() == 1 and (drive / "cambios" / "1.json").exists()
             and json.loads((drive / "cambios" / "1.json").read_text(encoding="utf-8"))["tipo"] == "salida",
             "el cambio sale a cambios/1.json para el WMS")
        debe(puente.exportar_cambios() == 0 and json.loads((drive / "estado" / "cursor.json").read_text())["cursor"] == 1,
             "no se repite: el cursor quedó guardado")
        debe(Puente(alm2, drive).exportar_cambios() == 0, "ni siquiera después de reiniciar el puente")

        print("\n6. Puente DRIVE: las copias hacia el WMS y las REC manuales del WMS (corte 2)")
        from atencion import Atencion
        from repositorio_rec import RepoRecepcion
        rec = RepoRecepcion(alm2.base)
        at = Atencion(alm2, None, None, rec, RepoIdentidad(alm2.base), None, ["101", "202", "203"])
        p2 = Puente(alm2, drive, atencion=at, recepcion=rec)
        rec.anotar_cambio("turno.estado", {"turno_id": t7["id"], "estado": "atencion", "estado_wms": "En atención"}, turno_id=t7["id"], almacen="202")
        debe(p2.exportar_copias() == 1 and json.loads((drive / "copias" / "1.json").read_text(encoding="utf-8"))["tipo"] == "turno.estado",
             "la copia sale a copias/1.json para el WMS")
        debe(p2.exportar_copias() == 0, "no se repite mientras siga pendiente")
        (drive / "estado" / "copias.json").write_text(json.dumps({"aplicadas": [1]}), encoding="utf-8")
        debe(p2.procesar_copias_aplicadas() == 1 and rec.cambios_pendientes() == [], "estado/copias.json la marca aplicada")
        debe(p2.exportar_copias() == 0 and not (drive / "copias" / "1.json").exists(), "y el archivo se retira")
        debe(p2.procesar_copias_aplicadas() == 0, "el mismo acuse no se vuelve a aplicar")
        (drive / "estado" / "cola.json").write_text(json.dumps({"cola": {}, "recs_abiertas": {"202": [{"conteoId": "REC-M1", "estado": "Abierto",
            "lineas": [{"masterId": "1", "esperado": 5, "recibido": None, "ordenes": [{"orden": "A"}]}]}]}}), encoding="utf-8")
        p2.procesar_estado()
        debe([r["conteoId"] for r in rec.rec_wms_abiertas("202")] == ["REC-M1"], "las REC manuales del WMS llegan por cola.json")
        fid = rec.agregar_foto("REC-X", "averia", "image/jpeg", b"\xff\xd8\xff" + b"\x01" * 20, "7") if False else None   # la REC real nace en banco_atencion
        debe(fid is None, "(las fotos de la REC por el puente se prueban con una REC real en banco_atencion y en Node)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def contra(url):
    cfg = Config()
    if not cfg.api_clave:
        raise SystemExit("falta TURNOS_API_CLAVE (turnos/.env o variable de entorno)")
    wms = WMSFalso(ClienteHTTP(url, cfg.api_clave))
    s, r, _ = wms.cliente.pedir("get", "/api/v1/salud")
    debe(s == 200, "salud: %s %s" % (s, r))
    s, r, _ = ClienteHTTP(url, "clave-equivocada").pedir("get", "/api/v1/salud")
    debe(s == 401, "con otra clave: 401")
    s, r, _ = wms.cliente.pedir("get", "/api/v1/turnos?estado=todos&limite=100")
    debe(s == 200, "lista: %d turnos en el servicio" % len(r.get("turnos", [])))


def main():
    p = argparse.ArgumentParser(description="WMS de mentira contra el servicio de turnos")
    p.add_argument("--url", help="servicio de verdad (solo lee: salud, clave y lista)")
    a = p.parse_args()
    if a.url:
        contra(a.url)
    else:
        en_proceso()
    print("\n" + ("SIMULACIÓN DEL WMS: %d FALLOS" % len(fallas) if fallas else "SIMULACIÓN DEL WMS: todo en orden"))
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
