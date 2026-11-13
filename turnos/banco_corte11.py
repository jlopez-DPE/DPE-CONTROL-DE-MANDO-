# -*- coding: utf-8 -*-
"""
banco_corte11.py - Pruebas del servicio para el corte 1.1 (15/10/2026), con el cliente de
pruebas de Flask, una base temporal y un reloj fijo (miércoles 14/10/2026, 08:00).

    turnos\\.venv\\Scripts\\python turnos\\banco_corte11.py

Cubre: la lista de proveedores y la búsqueda de empresas; el registro con empresa y la
hora estimada; la cookie y el token del turno; «mi turno», «me voy» y la salida por QR;
los eventos del WMS; la sincronización con sus cambios y avisos; fuera de horario con y
sin el interruptor (D13); y los días sin recepción.
"""
import io
import json
import sys
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from base_sql import base_de_pruebas, preparar_esquema   # noqa: E402
ARMADOS = 0
from almacen import TZ, Almacen         # noqa: E402
from config import Config               # noqa: E402
from parametros import Parametros       # noqa: E402
from servicio import crear_app          # noqa: E402
from sic_lectura import SIC                                  # noqa: E402  un SIC de mentira vacío: nada sale al SIC real

fallas = []
CLAVE = "clave-" + uuid.uuid4().hex
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="banco_corte11_"))


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 14, 8, 0, 0, tzinfo=TZ)        # miércoles

    def __call__(self):
        return self.t

    def poner(self, y, m, d, hh, mm):
        self.t = datetime(y, m, d, hh, mm, 0, tzinfo=TZ)


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": ["2026-11-09"], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
        "almacenes": {
            "101": {"apertura": "07:00", "cierre": "16:00", "almuerzo": ["12:00", "13:00"], "capacidad": 1},
            "202": {"apertura": "07:00", "cierre": "16:00", "almuerzo": ["12:00", "13:00"], "capacidad": 1, "negar_fuera_de_horario": True},
            "203": {"apertura": "", "cierre": "", "almuerzo": ["", ""], "capacidad": 1}}}), encoding="utf-8")
    (carpeta / "llegadas.json").write_text(json.dumps({"general": {"P90": 10.5}, "por_proveedor": {"PLASTIFAR SA": {"id": 8, "P90": 10.0}, "SIN ID": {"P90": 3}}}), encoding="utf-8")
    (carpeta / "duraciones.json").write_text(json.dumps({
        "n": 100, "minutos_general": {"mediana": 60.0},
        "por_proveedor": {"PLASTIFAR SA": {"n": 20, "mediana": 90.0}, "GRUPO PPF SRL": {"n": 12, "mediana": 42.0}},
        "tramos_unidades": [{"desde": 0, "hasta": 50}, {"desde": 51, "hasta": 150}, {"desde": 151, "hasta": None}],
        "por_tramo_unidades": [{"mediana": 30.0}, {"mediana": 62.0}, {"mediana": 120.0}]}), encoding="utf-8")
    return carpeta


def armar():
    cfg = Config(ruta_env=tmp / "no.env", usar_entorno=False,
                 extra={"TURNOS_API_CLAVE": CLAVE,
                        "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba())})
    reloj = Reloj()
    global ARMADOS
    ARMADOS += 1
    sql = base_de_pruebas("bcorte11_%d" % ARMADOS, cfg.base)
    preparar_esquema(sql, reiniciar=True)
    alm = Almacen(sql, reloj=reloj)
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), sic=SIC(consultar=lambda sql: []))   # 02/11: sin esto tomaba el SIC real
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    return cfg, reloj, alm, app, cod


def datos(**cambios):
    d = {"envio_id": str(uuid.uuid4()), "chofer": "Juan Paulino", "placa": "L421883", "placa_motivo": "",
         "placa_motivo_texto": "", "factura": "9054131" + uuid.uuid4().hex[:3], "sitio_web": ""}
    d.update(cambios)
    return d


_ips = iter(range(1, 250))


def enviar(cliente, url, campos, ip=None):
    cuerpo = dict(campos)
    cuerpo["fotos"] = [(io.BytesIO(JPG), "f.jpg")]
    return cliente.post(url, data=cuerpo, content_type="multipart/form-data",
                        environ_base={"REMOTE_ADDR": ip or ("10.1.0.%d" % next(_ips))})


def api(cliente, metodo, ruta, **kw):
    return getattr(cliente, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **kw)


def ahora_iso(reloj, mas_min=0):
    return (reloj.t + timedelta(minutes=mas_min)).isoformat(timespec="seconds")


try:
    cfg, reloj, alm, app, cod = armar()
    c = app.test_client()
    u101, u202, u203 = ["/t/%s-%s" % (p, cod[p]) for p in ("101", "202", "203")]

    print("1. La lista de proveedores y la búsqueda de empresas")
    lista = [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 4, "lineas": 12, "unidades": 600},
             {"id": "41", "nombre": "COMERCIAL MIDA", "ocs": 1, "lineas": 2, "unidades": 30},
             {"id": "55", "nombre": "GRUPO PPF SRL ", "ocs": 2, "lineas": 3, "unidades": 100},
             {"id": "70", "nombre": "PLÁSTICOS DEL CARIBE", "ocs": 1, "lineas": 1, "unidades": 10}]
    r = api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "generado": ahora_iso(reloj), "proveedores": lista})
    debe(r.status_code == 200 and r.get_json()["cantidad"] == 4, "el WMS manda 4 proveedores del 101")
    debe(api(c, "post", "/api/v1/proveedores", json={"almacen": "999", "proveedores": []}).status_code == 400, "almacén desconocido: 400")
    debe(api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": "x"}).status_code == 400, "proveedores que no es lista: 400")
    debe(c.get(u101 + "/empresas?q=pl").get_json()["empresas"] == [], "con 2 letras no busca")
    e = c.get(u101 + "/empresas?q=pla").get_json()["empresas"]
    debe([x["nombre"] for x in e] == ["PLÁSTICOS DEL CARIBE", "PLASTIFAR SA"], "«pla» trae los dos plásticos, en orden sin tildes (%s)" % e)
    debe(c.get(u101 + "/empresas?q=PLÁST").get_json()["empresas"][0]["id"] == "70", "con tilde también casa")
    debe(c.get(u101 + "/empresas?q=mida").get_json()["empresas"] == [{"id": "41", "nombre": "COMERCIAL MIDA"}], "busca dentro del nombre")
    debe(c.get(u202 + "/empresas?q=pla").get_json()["empresas"] == [], "el 202 no tiene lista: nada")
    debe(c.get("/t/101-zzzzzzzzzz/empresas?q=pla").status_code == 404, "sin el código de la puerta: 404")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": lista[:2]})
    debe(c.get(u101 + "/empresas?q=ppf").get_json()["empresas"] == [], "una lista nueva reemplaza a la anterior")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": lista})
    otra_ip = {"REMOTE_ADDR": "10.9.9.9"}
    codigos = [c.get(u101 + "/empresas?q=pla", environ_base=otra_ip).status_code for _ in range(cfg.lim_empresas_min + 1)]
    debe(codigos[-1] == 429 and codigos[-2] == 200, "la búsqueda %d del minuto, desde la misma IP: 429" % (cfg.lim_empresas_min + 1))

    print("\n2. Registro con empresa y hora estimada")
    r = enviar(c, u101, datos(proveedor_id="8"))
    j = r.get_json()
    debe(r.status_code == 201 and j["estimacion"]["delante"] == 0 and "hora" not in j["estimacion"] and "hora_iso" not in j["estimacion"]
         and alm.obtener(j["turno"]["id"])["estimacion"]["hora"].startswith("2026-10-14T08:00")
         and not j["estimacion"]["fuera_de_horario"], "primer turno a las 08:00: nadie delante; la hora estimada (08:00) queda en el turno y no se le manda al chofer (28/10) (%s)" % j.get("estimacion"))
    debe(j["token"].startswith(j["turno"]["id"] + ".") and len(j["token"]) == 36 + 1 + 32, "trae el token firmado")
    cookie = r.headers.get("Set-Cookie", "")
    debe("turno_101=" in cookie and "HttpOnly" in cookie and "Path=/t/" in cookie, "deja la cookie HttpOnly del turno (%s)" % cookie[:60])
    t1 = alm.obtener(j["turno"]["id"])
    debe(t1["proveedor_id"] == "8" and t1["proveedor_nombre"] == "PLASTIFAR SA" and t1["empresa_texto"] == "", "guarda el proveedor elegido")
    token1 = j["token"]
    c2 = app.test_client()
    r = enviar(c2, u101, datos(empresa_texto="  Fulano   SRL ", proveedor_id="999"))
    j2 = r.get_json()
    debe(r.status_code == 201 and j2["estimacion"]["delante"] == 1 and alm.obtener(j2["turno"]["id"])["estimacion"]["hora"].startswith("2026-10-14T09:30"),
         "segundo turno: 1 delante; PLASTIFAR dura 90 (proveedor con muestra) → 09:30 guardado en el turno (%s)" % j2.get("estimacion"))
    t2 = alm.obtener(j2["turno"]["id"])
    debe(t2["proveedor_id"] == "" and t2["empresa_texto"] == "Fulano SRL", "un proveedor que no está en la lista no se acepta; el texto sí, limpio")
    c3 = app.test_client()
    r = enviar(c3, u101, datos(proveedor_id="41"))
    j3 = r.get_json()
    debe(j3["estimacion"]["delante"] == 2 and "hora" not in j3["estimacion"], "tercero: 2 delante, sin hora para el chofer (%s)" % j3["estimacion"])
    debe(alm.obtener(j3["turno"]["id"])["estimacion"]["hora"].startswith("2026-10-14T10:30"), "la estimación queda guardada en el turno")
    mismo, c6 = datos(proveedor_id="41"), app.test_client()
    r1, r2 = enviar(c6, u101, mismo), enviar(c6, u101, mismo)
    debe(r1.status_code == 201 and r2.status_code == 200 and r2.get_json()["repetido"] and r2.get_json()["turno"]["id"] == r1.get_json()["turno"]["id"]
         and r2.get_json()["estimacion"]["delante"] == r1.get_json()["estimacion"]["delante"], "un reintento con el mismo envio_id devuelve el mismo turno y su estimación")
    api(c, "post", "/api/v1/turnos/%s/eventos" % r1.get_json()["turno"]["id"], json={"tipo": "cancelado", "hora": ahora_iso(reloj, 1)})

    print("\n3. Mi turno: por cookie y por token")
    r = c.get(u101 + "/mi-turno")
    m = r.get_json()
    debe(r.status_code == 200 and m["numero"] == 1 and m["estado"] == "espera" and m["puede_irse"] and not m["puede_salir"]
         and m["estimacion"]["delante"] == 0 and "hora" not in m["estimacion"], "con la cookie: el turno 1 en espera, nadie delante, sin hora")
    r = c3.get(u101 + "/mi-turno")
    debe(r.get_json()["estimacion"]["delante"] == 2 and "hora" not in r.get_json()["estimacion"], "el tercero ve 2 delante, sin hora")
    c4 = app.test_client()
    debe(c4.get(u101 + "/mi-turno").status_code == 404, "sin cookie ni token: 404")
    debe(c4.get(u101 + "/mi-turno", headers={"X-Turno-Token": token1}).get_json()["numero"] == 1, "con el token en la cabecera: el mismo turno")
    falso = token1[:-4] + ("0000" if token1[-4:] != "0000" else "1111")
    debe(c4.get(u101 + "/mi-turno", headers={"X-Turno-Token": falso}).status_code == 404, "token con la firma tocada: 404")
    debe(c4.get(u202 + "/mi-turno", headers={"X-Turno-Token": token1}).status_code == 404, "el token del 101 no sirve en el 202")
    html = c.get(u101).data.decode("utf-8")
    debe('"numero": 1' in html and '"estado": "espera"' in html, "la página con la cookie trae el turno")
    debe('MI_TURNO = null' in c.get(u101 + "?nuevo=1").data.decode("utf-8"), "con ?nuevo=1 vuelve al formulario")

    print("\n4. Me voy sin ser atendido")
    r = c2.post(u101 + "/me-voy")
    debe(r.status_code == 200 and r.get_json()["estado"] == "cancelado" and r.get_json()["cancelado_por"] == "chofer", "el segundo se va: cancelado por el chofer")
    debe(c2.post(u101 + "/me-voy").status_code == 409, "otra vez: 409, ya no está en espera")
    debe(c3.get(u101 + "/mi-turno").get_json()["estimacion"]["delante"] == 1, "el tercero ahora tiene 1 delante")
    r = api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": 0})
    s = r.get_json()
    debe(r.status_code == 200 and [x["tipo"] for x in s["cambios"]] == ["me_voy"] and s["cambios"][0]["turno_id"] == t2["id"] and s["cursor"] >= 1,
         "sincronizar: el cambio «me_voy» sale para el WMS, con cursor")
    debe(s["base_url"] == cfg.base_url.rstrip("/"), "30/10: sincronizar lleva la dirección del servicio (base_url) para que el WMS arme los enlaces de las OC con la IP de hoy")
    cursor = s["cursor"]
    debe(len(s["nuevos"]) == 4 and any("203" in a for a in s["avisos"]), "y trae los turnos nuevos y el aviso de que al 203 le faltan horarios")
    debe(s["ventanas"] == {"general": 10.5, "por_proveedor": {"8": 10.0}}, "y las ventanas P90 por id de proveedor (llegadas.json), para la lista de proveedores del WMS")
    debe(api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": cursor}).get_json()["cambios"] == [], "con el cursor al día, sin cambios")
    # El WMS tomó el turno del JSON viejo del puente y lo cree en espera: el servicio no cede y vuelve a avisar (recorrido del 15/10).
    s2 = api(c, "post", "/api/v1/sincronizar", json={"cursor": cursor, "cola": {"101": [{"servicio_id": t2["id"], "wms_id": str(uuid.uuid4()), "estado": "En espera"}]}}).get_json()
    debe(alm.obtener(t2["id"])["estado_cola"] == "cancelado" and [x["tipo"] for x in s2["cambios"]] == ["me_voy"] and s2["reparados"] == 1,
         "si el WMS dice «en espera» de un turno que el chofer canceló, sigue cancelado y el cambio me_voy sale otra vez")
    cursor = s2["cursor"]

    print("\n5. Eventos del WMS: llamado, atendido, salida; la salida por QR")
    wms1 = str(uuid.uuid4())
    r = api(c, "post", "/api/v1/turnos/%s/eventos" % t1["id"], json={"tipo": "llamado", "hora": ahora_iso(reloj, 5), "usuario": "7", "wms_id": wms1,
                                                                   "proveedor_id": "8", "proveedor_nombre": "PLASTIFAR SA"})
    debe(r.status_code == 200 and not r.get_json()["repetido"] and r.get_json()["turno"]["estado_cola"] == "atencion", "llamado: el turno pasa a atención")
    debe(api(c, "post", "/api/v1/turnos/%s/eventos" % t1["id"], json={"tipo": "llamado", "hora": ahora_iso(reloj, 5)}).get_json()["repetido"] is True,
         "el mismo evento otra vez: repetido")
    m = c.get(u101 + "/mi-turno").get_json()
    debe(m["llamado"] is True and m["estado"] == "atencion" and not m["puede_irse"] and not m["puede_salir"], "el chofer ve el llamado")
    debe(c.post(u101 + "/salida").status_code == 409, "la salida antes de atendido: 409")
    debe(c.post(u101 + "/me-voy").status_code == 409, "«me voy» en atención: 409")
    debe(api(c, "post", "/api/v1/turnos/%s/eventos" % t1["id"], json={"tipo": "raro"}).status_code == 400, "tipo desconocido: 400")
    debe(api(c, "post", "/api/v1/turnos/%s/eventos" % uuid.uuid4(), json={"tipo": "llamado"}).status_code == 404, "turno inexistente: 404")
    debe(api(c, "post", "/api/v1/turnos/%s/eventos" % t1["id"], json={"tipo": "espera", "hora": "ayer"}).status_code == 400, "hora ilegible: 400")
    m3 = c3.get(u101 + "/mi-turno").get_json()
    debe(m3["estimacion"]["delante"] == 1 and "hora" not in m3["estimacion"], "el tercero: 1 delante; la hora recalculada no se le manda (28/10) (%s)" % m3["estimacion"])
    r = api(c, "post", "/api/v1/turnos/%s/eventos" % t1["id"], json={"tipo": "atendido", "hora": ahora_iso(reloj, 20), "usuario": "7", "wms_id": wms1,
                                                                   "lineas": 4, "unidades": 125.5})
    debe(r.status_code == 200 and r.get_json()["turno"]["rec_lineas"] == 4 and r.get_json()["turno"]["rec_unidades"] == 125.5,
         "el atendido guarda las líneas y unidades de la REC (para la escalera de la recalibración)")
    debe(api(c, "post", "/api/v1/turnos/%s/eventos" % t1["id"], json={"tipo": "atendido", "hora": ahora_iso(reloj, 21), "lineas": "x"}).status_code == 400,
         "líneas que no son número: 400")
    m = c.get(u101 + "/mi-turno").get_json()
    debe(m["estado"] == "atendido" and m["puede_salir"] and not m["salida"], "atendido: ya puede registrar la salida")
    reloj.poner(2026, 10, 14, 9, 40)
    r = c.post(u101 + "/salida")
    debe(r.status_code == 200 and r.get_json()["salida"] == "09:40" and not r.get_json()["puede_salir"], "salida por QR a las 09:40")
    debe(c.post(u101 + "/salida").status_code == 200 and c.post(u101 + "/salida").get_json()["salida"] == "09:40", "repetir la salida no la cambia")
    debe(alm.obtener(t1["id"])["salida_origen"] == "qr", "origen qr")
    s = api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": cursor}).get_json()
    debe([x["tipo"] for x in s["cambios"]] == ["salida"] and s["cambios"][0]["wms_id"] == wms1 and s["cambios"][0]["hora"].startswith("2026-10-14T09:40"),
         "la salida sale como cambio para el WMS, con su wms_id")
    r = api(c, "post", "/api/v1/turnos/%s/eventos" % t1["id"], json={"tipo": "salida", "hora": ahora_iso(reloj, 30), "usuario": "7"})
    debe(r.get_json()["turno"]["salida"].startswith("2026-10-14T09:40"), "una salida del WMS después de la del QR no la pisa")

    print("\n6. Sincronizar repara lo que el WMS sabe")
    t3 = alm.obtener(j3["turno"]["id"])
    wms3 = str(uuid.uuid4())
    r = api(c, "post", "/api/v1/sincronizar", json={"cursor": s["cursor"], "cola": {"101": [
        {"servicio_id": t3["id"], "wms_id": wms3, "estado": "En atención", "atencion_inicio": ahora_iso(reloj), "proveedor_id": "41", "proveedor_nombre": "COMERCIAL MIDA"},
        {"servicio_id": "no-existe", "estado": "Atendido"}]}})
    t3b = alm.obtener(t3["id"])
    debe(r.get_json()["reparados"] == 1 and t3b["estado_cola"] == "atencion" and t3b["wms_id"] == wms3 and t3b["proveedor_nombre"] == "COMERCIAL MIDA",
         "el tercero quedó en atención, con su wms_id y su proveedor, aunque el evento se hubiera perdido")
    debe(api(c, "post", "/api/v1/sincronizar", json={"cola": "x"}).status_code == 400, "cola que no es objeto: 400")

    print("\n7. Fuera de horario (D13): el turno se da y se marca; con el interruptor se niega")
    reloj.poner(2026, 10, 14, 15, 55)
    c5 = app.test_client()
    r = enviar(c5, u101, datos())
    j5 = r.get_json()
    debe(r.status_code == 201 and j5["estimacion"]["fuera_de_horario"] and j5["estimacion"]["motivo"] == "cierre"
         and "encargado le confirmará" in j5["estimacion"]["mensaje"], "101 a las 15:55 con el tercero en atención: turno dado, marcado fuera de horario")
    intentos = alm.intentos()
    debe(len(intentos) == 1 and intentos[0]["turno_id"] == j5["turno"]["id"] and intentos[0]["motivo"] == "cierre", "y queda el intento, con su turno, para medir")
    debe(alm.obtener(j5["turno"]["id"])["estimacion"]["fuera_de_horario"] is True, "la marca queda en el turno (el WMS la muestra)")
    r = enviar(c5, u202, datos())
    debe(r.status_code == 409 and r.get_json()["error"]["codigo"] == "sin_turno" and r.get_json()["error"]["vuelva"] == "2026-10-15"
         and "Vuelva el 15/10" in r.get_json()["error"]["mensaje"], "202 (interruptor encendido) a las 15:55 → 16:00: sin turno, vuelva mañana")
    negados = [i for i in alm.intentos() if i["almacen"] == "202"]
    debe(len(alm.intentos()) == 2 and len(negados) == 1 and negados[0]["turno_id"] is None and negados[0]["motivo"] == "cierre", "el intento negado también queda, sin turno")
    debe(len(alm.listar("nuevo", "202", 10)[0]) == 0, "y no se numeró nada en el 202")
    r = enviar(c5, u203, datos())
    debe(r.status_code == 201 and alm.obtener(r.get_json()["turno"]["id"])["estimacion"]["hora"].startswith("2026-10-14T16:00") and not r.get_json()["estimacion"]["fuera_de_horario"],
         "203 sin horarios cargados: calcula la hora (16:00) sin almuerzo ni cierre y la guarda en el turno")

    print("\n8. Día sin recepción")
    reloj.poner(2026, 10, 17, 9, 0)                 # sábado
    r = enviar(c5, u101, datos())
    j = r.get_json()
    debe(r.status_code == 201 and j["estimacion"]["motivo"] == "dia_sin_recepcion" and j["estimacion"]["vuelva"] == "2026-10-19"
         and j["estimacion"]["fuera_de_horario"], "sábado en el 101: turno dado, marcado, vuelva el lunes")
    r = enviar(c5, u202, datos())
    debe(r.status_code == 409 and r.get_json()["error"]["motivo"] == "dia_sin_recepcion", "sábado en el 202: sin turno")
    reloj.poner(2026, 11, 9, 9, 0)                  # feriado
    debe(enviar(c5, u202, datos()).get_json()["error"]["vuelva"] == "2026-11-10", "feriado en el 202: vuelva el 10/11")

    print("\n9. La pantalla de la TV: número y hora de los turnos, el llamado, y la agenda de hoy (D14; C1 28/10)")
    reloj.poner(2026, 10, 14, 10, 0)
    cod_tv = {p["almacen"]: p["codigo"] for p in alm.asegurar_pantallas(cfg.puertas)}
    debe(cod_tv["101"] != cod["101"], "la pantalla tiene su propio código, distinto del QR")
    debe(c.get("/pantalla/101-" + cod["101"]).status_code == 404 and c.get("/pantalla/101-zzzzzzzzzz/datos").status_code == 404, "con el código del QR o uno inventado: 404")
    r = c.get("/pantalla/101-" + cod_tv["101"])
    debe(r.status_code == 200 and "Almacén 101".encode("utf-8") in r.data and b"/datos" in r.data, "la página de la pantalla")
    lista_tv = [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 3, "unidades": 600,
                 "esperadas": [{"orden": "10102400", "fecha": "2026-10-12", "dias": 2, "productos": [{"articulo": "1", "nombre": "VASO 7", "cantidad": 80, "umb": "CAJA"}], "mas": 2},
                               {"orden": "10102300", "fecha": "2026-09-20", "dias": 24, "productos": [], "mas": 0}]},
                {"id": "41", "nombre": "COMERCIAL MIDA", "ocs": 1, "lineas": 1, "unidades": 30,
                 "esperadas": [{"orden": "10102401", "fecha": "2026-10-13", "dias": 1, "productos": [{"articulo": "9", "nombre": "PAPEL", "cantidad": 8, "umb": "FARDO"}], "mas": 0}]}]
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": lista_tv})
    d = c.get("/pantalla/101-" + cod_tv["101"] + "/datos").get_json()
    debe(d["hora"] == "10:00" and d["almacen"] == "101", "trae la hora del servicio")
    texto = json.dumps(d, ensure_ascii=False)
    debe("9054131" not in texto, "la factura no sale en la pantalla (02/11: chofer y placa sí, para la ventana del detalle)")
    CAMPOS_TV = {"proveedor", "chofer", "placa", "ocs", "sin_oc", "ocs_detalle", "viaje"}
    debe([x["numero"] for x in d["en_espera"]] and all(set(x) == {"numero", "llegada", "espera_min"} | CAMPOS_TV for x in d["en_espera"]),
         "en espera: número, llegada, minutos y el detalle (empresa, chofer, placa, OC declaradas con sus productos, viaje); sin hora estimada")
    debe(d["en_atencion"] and set(d["en_atencion"][0]) == {"numero", "desde", "minutos"} | CAMPOS_TV, "en atención: número, desde, minutos y el mismo detalle")
    mida_tv = [x for x in d["en_espera"] + d["en_atencion"] if x["proveedor"] == "COMERCIAL MIDA"]
    debe(mida_tv and mida_tv[0]["chofer"] == "Juan Paulino" and mida_tv[0]["placa"] == "L421883" and [o["orden"] for o in mida_tv[0]["ocs_detalle"]] == ["10102401"]
         and mida_tv[0]["ocs_detalle"][0]["productos"][0]["nombre"] == "PAPEL" and mida_tv[0]["viaje"] is None,
         "el turno de MIDA trae chofer, placa y las OC abiertas del proveedor con sus productos (no marcó ninguna en la puerta: todas); sin viaje avisado")
    debe(d["llamado"] and d["llamado"]["numero"] == t3["numero"] and d["llamado"]["hace_seg"] > 0 and "proveedor" in d["llamado"], "el llamado es el último turno llamado (el tercero, por la sincronización), con su empresa")
    debe(d["en_patio"] == sum(1 for t in alm.turnos_del_dia("101") if t["estado_cola"] == "atendido" and not t["salida"]) and "atendidos_hoy" in d, "30/10: cuántos atendidos siguen en el patio")
    html_tv = c.get("/pantalla/101-" + cod_tv["101"]).get_data(as_text=True)
    debe('<body class="">' in html_tv and 'id="kpis"' in html_tv and 'id="camino"' in html_tv and 'id="cita"' in html_tv and 'id="probables"' in html_tv and 'id="sin"' in html_tv and 'id="oc"' in html_tv,
         "30/10: la TV rediseñada: tema claro por omisión, tarjetas y una sección por tipo de orden")
    debe('id="modal"' in html_tv and 'data-det' in html_tv and 'id="escenario"' in html_tv, "02/11: los proveedores como botones con la ventana del detalle, y la página escalada a la pantalla")
    debe('<body class="oscuro">' in c.get("/pantalla/101-" + cod_tv["101"] + "?tema=oscuro").get_data(as_text=True), "con ?tema=oscuro, el tema oscuro")
    # C1 (28/10): la lista de OC por edad se fue; la pantalla trae la agenda de hoy por franjas (sin citas.json en este banco: los turnos salen «sin cita»)
    ag = d["agenda"]
    debe("llegadas_probables" not in d and ag["fecha"] == "2026-10-14" and ag["dia"] == "miércoles" and len(ag["franjas"]) >= 3 and ag["franjas"][-1]["hasta"] is None,
         "la agenda de hoy: la fecha, el día y las franjas del horario del almacén, con «después del cierre» al final (%s)" % [f["etiqueta"] for f in ag["franjas"]])
    enfr = [x for f in ag["franjas"] for x in f["esperados"]]
    debe({x["proveedor"] for x in enfr} >= {"PLASTIFAR SA", "COMERCIAL MIDA"} and all(x["origen"] == "sin_cita" for x in enfr) and ag["esperados"] == 0,
         "sin citas.json nadie está previsto: los camiones del día salen en su franja como «sin cita» (%s)" % [(x["proveedor"], x["estado"], x["hora_llegada"]) for x in enfr])
    debe(all(x["estado"] in ("llego", "en_atencion", "atendido", "salio") for x in enfr) and all(f["camiones"] == len(f["esperados"]) for f in ag["franjas"]), "cada uno con su estado por el turno y la carga de la franja")
    debe(d["manana"]["fecha"] == "2026-10-15" and "esperados" in d["manana"], "y «mañana» es el siguiente día hábil")
    debe(any("203" in a for a in d["avisos"]), "los avisos de parámetros salen al pie")

    print("\n10. La cookie de ayer ya no sirve al día siguiente de las 06:00")
    reloj.poner(2026, 10, 16, 7, 0)
    debe(c.get(u101 + "/mi-turno").status_code == 404, "el turno del 14 no se muestra el 16")
    debe(api(c, "get", "/api/v1/salud").get_json()["avisos"], "salud trae los avisos de parámetros")

finally:
    pass

print()
if fallas:
    print("BANCO DEL CORTE 1.1: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DEL CORTE 1.1: todo en orden")
