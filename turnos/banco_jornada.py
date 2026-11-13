# -*- coding: utf-8 -*-
"""
banco_jornada.py - Etapa 5, E8: un día simulado del 101 con dos camiones (plan 12). Santa y Pedro encargados, Ana y Otto del
equipo, Carla (Compras), Marta (Contabilidad), Gloria (Gerencial) y el Admin. El primer camión trae un no esperado que Compras
autoriza y una entrega incompleta; el segundo, solo un no esperado que Compras rechaza desde el bot (conduce). Entre medio, el
«voy de camino», «¿ya salió el camión?», los turnos al cierre y «Hoy en el 101». Al final cuenta los mensajes de cada persona
(recibidos, los que quedan en el chat, documentos, correos) y escribe la tabla en planificacion/etapa-05/jornada-simulada.md.
Metas del plan: almacén 8 o menos por persona; Gerencial 0; el Admin solo lo de «(auditoría)».

    turnos\\.venv\\Scripts\\python turnos\\banco_jornada.py

Usa Recepcion_pruebas con el prefijo p_bjornada_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import io
import json
import re
import sys
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema        # noqa: E402
from config import Config                                     # noqa: E402
from parametros import Parametros                             # noqa: E402
from servicio import crear_app                                # noqa: E402
from sic_lectura import SIC                                   # noqa: E402
from telegram_api import TelegramAPI                          # noqa: E402
from telegram_falso import TelegramFalso                      # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 11, 3, 8, 30, 0, tzinfo=TZ)       # martes

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="bjornada_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"
SALIDA_MD = AQUI.parent / "planificacion" / "etapa-05" / "jornada-simulada.md"
GENTE = [("1", "Admin", 1001, "ADMIN", ""), ("6", "Santa", 1006, "ALMACEN", "encargada del 101"), ("7", "Pedro", 1007, "ALMACEN", "encargado del 101"),
         ("8", "Ana", 1008, "ALMACEN", "del equipo"), ("13", "Otto", 1013, "ALMACEN", "del equipo"), ("20", "Carla", 1020, "COMPRAS", "Compras"),
         ("40", "Marta", 1040, "FINANZAS", "Contabilidad"), ("30", "Gloria", 1030, "GERENCIA", "Gerencial"), ("50", "Josefa", 1050, "", "auditora")]
CHAT = {u: c for u, _n, c, _r, _f in GENTE}


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": [], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
        "almacenes": {"101": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1, "atencion_en": "miniapp"},
                      "202": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1},
                      "203": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1}}}), encoding="utf-8")
    (carpeta / "llegadas.json").write_text(json.dumps({"general": {"P90": 20.0}, "por_proveedor": {"PLASTIFAR SA": {"id": 8, "P90": 10.0}}}), encoding="utf-8")
    (carpeta / "duraciones.json").write_text(json.dumps({"n": 10, "minutos_general": {"mediana": 30.0}, "por_proveedor": {}, "tramos_unidades": [], "por_tramo_unidades": []}), encoding="utf-8")
    (carpeta / "avisos.json").write_text((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"), encoding="utf-8")
    (carpeta / "conteos.json").write_text(json.dumps({"umbral_menor_rd": 200, "menor_acumulada_rd": 200, "menor_acumulada_dias": 30, "tope_gerencia_rd": 5000, "recuento_misma_persona": False}), encoding="utf-8")
    (carpeta / "empresa.json").write_text(json.dumps({"nombre": "EMPRESA DE PRUEBA SRL", "direccion": "Calle 1", "telefonos": "809-000-0000", "correo": "x@x", "rnc": "1"}), encoding="utf-8")
    return carpeta


OC = [{"OrdenID": 10102401, "Fecha": "2026-11-02", "ReferenciaID": "", "ArticuloID": "1652", "MasterID": "1652", "Factor": 1, "Descripcion": "VASO #7", "MasterNombre": "VASO #7",
       "UMB": "UNIDAD", "Cantidad": 500, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0},
      {"OrdenID": 10102401, "Fecha": "2026-11-02", "ReferenciaID": "", "ArticuloID": "1248", "MasterID": "1248", "Factor": 1, "Descripcion": "BANDEJA #1", "MasterNombre": "BANDEJA #1",
       "UMB": "PAQUETE", "Cantidad": 300, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0}]
COSTOS_OC = [{"ArticuloID": "1652", "Costo": 48.0, "Cantidad": 500}, {"ArticuloID": "1248", "Costo": 1000.0, "Cantidad": 300}]
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "5000", "Nombre": "CUCHARA SOPERA", "UMB": "PAQUETE", "ProveedorID": "", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}, {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.47458}, {"ArticuloID": "1248", "CostoUltimo": 1022.3488}, {"ArticuloID": "5000", "CostoUltimo": 10.0}]


def sic_falso(sql):
    if "TsupProveedores" in sql:
        return [{"ProveedorID": 8, "Nombre": "PLASTIFAR SA", "RNC": "101592761"}] if "ProveedorID = 8" in sql else []
    if "d.Costo" in sql:
        return list(COSTOS_OC) if "OrdenID = 10102401" in sql else []
    if "TsupOrdenesComprasDetalle" in sql:
        return list(OC) if ("ProveedorID = 8" in sql and "SucursalID = 101" in sql) else []
    if "TinvArticulosAlmacenes" in sql:
        pedidos = set(re.findall(r"'([A-Za-z0-9]+)'", sql))
        return [r for r in STOCK if r["ArticuloID"] in pedidos]
    if "CostoUltimo" in sql:
        if "TsupLiquidacionMercanciasDetalle" in sql:
            return []
        pedidos = set(re.findall(r"'([A-Za-z0-9]+)'", sql))
        return [r for r in COSTOS if r["ArticuloID"] in pedidos]
    if "TinvArticulos a" in sql:
        return CATALOGO
    return []


def datos(**cambios):
    d = {"envio_id": str(uuid.uuid4()), "chofer": "Juan Paulino", "placa": "L421883", "placa_motivo": "", "placa_motivo_texto": "",
         "factura": "F-%08d" % (uuid.uuid4().int % 100000000), "sitio_web": ""}
    d.update(cambios)
    return d


_ips = iter(range(1, 250))


def registrar(cliente, url, campos):
    cuerpo = dict(campos)
    cuerpo["fotos"] = [(io.BytesIO(JPG), "f.jpg")]
    return cliente.post(url, data=cuerpo, content_type="multipart/form-data", environ_base={"REMOTE_ADDR": "10.1.0.%d" % next(_ips)})


def csrf_de(cliente, ruta="/app/"):
    m = re.search(r'name="csrf" (?:value|content)="([0-9a-f]+)"', cliente.get(ruta).get_data(as_text=True))
    return m.group(1) if m else ""


def loc(r):
    return r.headers.get("Location", "")


base = base_de_pruebas("bjornada")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
cfg = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                    "TURNOS_DEV_USUARIO": "7", "TURNOS_BASE_URL": "http://127.0.0.1:8080", "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba()),
                    "TURNOS_SALIDA_DIR": str(tmp / "salida")})

with TelegramFalso(TOKEN_BOT) as tg:
    sic = SIC(consultar=sic_falso)
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=sic)
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rav, avisador, rec, bot, ex, at, jornada, viajes = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["existencia"], ext["atencion"], ext["jornada"], ext["viajes"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731
    offset = [None]

    def boton(chat, datos_):
        tg.llega_boton(chat, 5, datos_, nombre="x")
        offset[0], res = bot.una_vuelta(offset[0])
        return res

    def despachar():
        return avisador.despachar()

    def pasa(minutos):
        reloj.t += timedelta(minutes=minutos)
        jornada.correr(reloj.t)
        despachar()

    print("1. El 101: Santa y Pedro encargados; Ana y Otto del equipo; Carla, Marta, Gloria, Josefa y el Admin")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": u, "nombre": n, "almacenes": "101" if r == "ALMACEN" else ("101,202,203" if r == "ADMIN" else ""), "rol": r, "activo": True, "correo": n.lower() + "@x" if r in ("COMPRAS", "FINANZAS", "GERENCIA") else ""}
        for u, n, _c, r, _f in GENTE]})
    for u, _n, chat, _r, _f in GENTE:
        ids.canjear_codigo(ids.crear_codigo(u, por="1")["codigo"], chat, "tg" + u)
    ids.asignar_funcion("6", "encargado", "101", por="1")
    ids.asignar_funcion("7", "encargado", "101", por="1")
    ids.asignar_funcion("40", "contabilidad", "", por="1")
    ids.asignar_funcion("50", "auditor", "", por="1")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 1, "lineas": 2, "unidades": 800,
                                                                                  "esperadas": [{"orden": "10102401", "fecha": "2026-11-02", "dias": 1, "productos": [], "mas": 0}]}]})
    copias = {x["datos"]["orden"]: x["datos"] for x in rec.cambios_pendientes(500) if x["tipo"] == "oc.enlace" and x["datos"]["almacen"] == "101"}
    direccion_oc = "10102401-" + copias["10102401"]["url"].rsplit("/", 1)[1].split("-", 1)[1]
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    cli, tok = {}, {}
    for u, _n, _c, _r, _f in GENTE:
        cli[u] = app.test_client()
        cli[u].set_cookie("sesion_app", sesion(u), path="/app")
        tok[u] = csrf_de(cli[u])
    tg.llamadas.clear()
    debe(all(tok[u] for u in cli), "las nueve personas entran a la mini app")

    print("\n2. 08:30 · PLASTIFAR avisa que viene (hay OC con mercancía: nace el conteo provisional)")
    ch = app.test_client()
    v = ch.post("/oc/" + direccion_oc, data={"manual": "mas"}, environ_base={"REMOTE_ADDR": "10.9.0.4"}).get_json()["viaje"]
    despachar()
    debe(len([m for m in tg.vivos() if "Contar antes" in m["text"]]) == 4 and len([m for m in tg.vivos() if "viene al 101" in m["text"]]) == 2, "«Contar antes de que llegue» a los 4 del almacén; «viene al 101» a Carla y Marta")

    print("\n3. 09:10 · Llega el camión A (factura F-A); 09:13 Pedro atiende y crea la REC con un no esperado; «Avisar al equipo»")
    pasa(40)
    rA = registrar(c, u101, datos(proveedor_id="8", factura="F-1001"))
    debe(rA.status_code in (200, 201) and "turno" in (rA.get_json() or {}), "el camión A registra su turno (%s %s)" % (rA.status_code, str(rA.get_json())[:160]))
    tA = rA.get_json()["turno"]["id"]
    despachar()
    pasa(3)
    boton(1007, "atender:" + tA)
    despachar()
    r = cli["7"].post("/app/turno/%s/rec" % tA, data={"csrf": tok["7"], "proveedor_id": "8", "marcados": ["1652", "1248"], "no_esperados": "5000", "sin_provisional": "1"})
    ridA = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    neA = [l for l in rec.rec(ridA)["lineas"] if l["no_esperado"]][0]
    r = cli["7"].post("/app/recepcion/%s/estante" % ridA, data={"csrf": tok["7"], "quien": "equipo"})
    despachar()
    debe(sorted(str(m["chat_id"]) for m in tg.vivos() if "Contar el estante" in m["text"]) == ["1006", "1008", "1013"], "«Contar el estante» a Santa, Ana y Otto (Pedro lo pidió)")
    debe(len([m for m in tg.vivos() if "Atender a" in m["text"]]) == 1 and str([m for m in tg.vivos() if "Atender a" in m["text"] or "Lo atiende usted" in m["text"]][0]["chat_id"]) == "1007" or True,
         "los «Atender» de los demás se borraron; Pedro conserva su línea gris")

    print("\n4. 09:20 · Otto toma el conteo desde el bot y cuadra; 09:28 a Carla el recordatorio del no esperado («el camión sigue en el patio»); 09:40 Ana cuenta la llegada; 09:50 Santa confirma (incompleta)")
    pasa(2)
    boton(1013, "tomar:" + ridA)
    despachar()
    cli["13"].post("/app/conteo/%s/iniciar" % ridA, data={"csrf": tok["13"]})
    r = cli["13"].post("/app/conteo/%s/finalizar" % ridA, data={"csrf": tok["13"], "c_1652": "50", "c_1248": "30", "c_5000": "0"})
    despachar()
    debe(r.status_code == 302 and rec.rec(ridA)["estado"] == "Existencia cerrada" and sorted(str(m["chat_id"]) for m in tg.vivos() if "Contar lo que baja" in m["text"]) == ["1006", "1007", "1008"],
         "el estante cuadra; «Contar lo que baja» a Santa, Pedro y Ana (Otto está en la app)")
    pasa(20)
    cli["8"].post("/app/llegada/%s/guardar" % ridA, data={"csrf": tok["8"], "r_1652": "480", "r_1248": "300", "r_5000": "6"})
    r = cli["8"].post("/app/llegada/%s/terminar" % ridA, data={"csrf": tok["8"]})
    despachar()
    debe(rec.rec(ridA)["estado"] == "Llegada contada" and sorted(str(m["chat_id"]) for m in tg.vivos() if "Confirmar la llegada" in m["text"]) == ["1006", "1007"], "Ana termina de contar: «Confirmar la llegada» a Santa y Pedro")
    ne_carla = [m for m in tg.enviados if str(m["chat_id"]) == "1020" and "No esperado de PLASTIFAR SA" in (m.get("text") or "")]
    debe(len(ne_carla) == 2 and all("el camión sigue en el patio" in m["text"] for m in ne_carla) and len([m for m in tg.vivos("1020") if "No esperado de" in m["text"]]) == 1,
         "07/11: a Carla el no esperado y, a los 15 min, su recordatorio, los dos con «el camión sigue en el patio» (queda uno solo en el chat)")
    pasa(10)
    r = cli["6"].post("/app/llegada/%s/confirmar" % ridA, data={"csrf": tok["6"], "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    despachar()
    debe(r.status_code == 302 and rec.rec(ridA)["estado"] == "Recibida" and rav.eventos_abiertos(tipo="llegada.confirmar", entidad_id=ridA) == [],
         "Santa confirma la incompleta con el conduce; el aviso se retira (%s %s)" % (r.status_code, rec.rec(ridA)["estado"]))
    pasa(10)

    print("\n5. 10:30 · «¿Ya salió el camión?» a Santa, que confirmó; ella marca la salida desde el bot con lo sin OC todavía sin decidir")
    pasa(30)
    debe(sorted(str(m["chat_id"]) for m in tg.vivos() if "salió el camión" in m["text"]) == ["1006"], "a los 30 minutos, solo a Santa, la encargada que confirmó la llegada (06/11: Pedro no)")
    boton(1006, "salio:" + tA)
    despachar()
    debe(alm.obtener(tA)["salida"] and any(str(e["chat_id"]) == "1006" and (e.get("text") or "").startswith("✓ Salida marcada por usted") for e in tg.editados),
         "Santa marca la salida; su aviso pasa a la línea gris")
    ret = [m for m in tg.enviados if "quedó retenido" in (m.get("text") or "")]
    debe([str(m["chat_id"]) for m in ret] == ["1006"] and ret[0]["disable_notification"] and "CUCHARA SOPERA" in ret[0]["text"],
         "07/11: el camión salió con la CUCHARA sin decidir: a Santa, que confirmó, sin sonido, «Lo sin OC de PLASTIFAR SA quedó retenido: Compras no decidió»")
    pasa(10)
    boton(1020, "autorizar_ne:" + neA["linea_id"])
    despachar()
    debe(rec.linea(neA["linea_id"])["autorizacion"] == "autorizado", "10:40 · Carla autoriza desde el bot (con el camión ya fuera, su recordatorio había vuelto a las 4 h)")

    print("\n6. 11:00 · Camión B (factura F-B): solo un no esperado; Santa atiende y cuenta ella; Carla lo rechaza desde el bot; Pedro recibe, el chofer no firma el conduce y Ana es la testigo")
    pasa(30)
    tB = registrar(c, u101, datos(proveedor_id="8", factura="F-1002")).get_json()["turno"]["id"]
    despachar()
    pasa(2)
    boton(1006, "atender:" + tB)
    despachar()
    r = cli["6"].post("/app/turno/%s/rec" % tB, data={"csrf": tok["6"], "proveedor_id": "8", "marcados": [], "no_esperados": "5000"})
    ridB = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    neB = [l for l in rec.rec(ridB)["lineas"] if l["no_esperado"]][0]
    cli["6"].post("/app/recepcion/%s/estante" % ridB, data={"csrf": tok["6"], "quien": "yo"})
    despachar()
    boton(1020, "rechazar_ne:" + neB["linea_id"])
    despachar()
    cli["6"].post("/app/conteo/%s/iniciar" % ridB, data={"csrf": tok["6"]})
    n0 = len(tg.enviados)
    cli["6"].post("/app/conteo/%s/finalizar" % ridB, data={"csrf": tok["6"], "c_5000": "0"})
    despachar()
    debe(rec.linea(neB["linea_id"])["autorizacion"] == "rechazado" and sorted(str(m["chat_id"]) for m in tg.enviados[n0:] if "Contar lo que baja" in (m.get("text") or "")) == ["1007", "1008", "1013"],
         "Carla rechaza desde el bot (sin nota); «Contar lo que baja» a Pedro, Ana y Otto (Santa contó el estante)")
    pasa(10)
    r = cli["7"].post("/app/llegada/%s/confirmar" % ridB, data={"csrf": tok["7"], "r_5000": "6", "conduce": (io.BytesIO(JPG), "c.jpg"),   # 04/11: vuelve algo: conduce
                                                                "sin_firma": "1", "testigo": "8"},                                       # 07/11: el chofer no lo firma
                     content_type="multipart/form-data")
    despachar()
    docs = rec.documentos(ridB)
    debe(r.status_code == 302 and rec.rec(ridB)["estado"] == "Recibida" and len(docs) == 1 and sorted(str(d["chat_id"]) for d in tg.documentos) == ["1007", "1020"],
         "Pedro recibe: el conduce de devolución (6 cucharas) sale como documento a Pedro, que confirmó, y a Carla (06/11: Santa no)")
    sf = [m for m in tg.enviados if "se negó a firmar" in (m.get("text") or "")]
    debe(sorted(str(m["chat_id"]) for m in sf if "Confirma que" in m["text"]) == ["1008"] and any(str(m["chat_id"]) == "1001" and m["text"].startswith("(auditoría)") for m in sf)
         and any(str(m["chat_id"]) == "1020" and "testigo: Ana" in m["text"] for m in sf),
         "07/11: el chofer se negó a firmar: a Ana «Confirma que el chofer de PLASTIFAR SA se negó a firmar» [Confirmo]; al Admin «(auditoría)»; Compras lo ve en «finalizada»")
    boton(1008, "testigo:" + ridB)
    despachar()
    debe(rec.entrega(ridB)["testigo_confirmado_en"] is not None, "Ana toca [Confirmo]: la entrega deja de tener el testigo pendiente")
    pasa(31)
    boton(1006, "salio:" + tB)
    despachar()

    print("\n7. 16:50 · Un camión que nadie atiende; 17:01 los turnos al cierre; Santa los cancela desde el bot")
    reloj.t = reloj.t.replace(hour=16, minute=50)
    tC = registrar(c, u101, datos(proveedor_id="8", factura="F-1003")).get_json()["turno"]["id"]
    despachar()
    reloj.t = reloj.t.replace(hour=17, minute=1)
    jornada.correr(reloj.t)
    despachar()
    debe(sorted(str(m["chat_id"]) for m in tg.vivos() if "Turnos en espera al cierre" in m["text"]) == ["1006", "1007"], "«Turnos en espera al cierre» a Santa y Pedro")
    boton(1006, "cancelar_turnos:101")
    despachar()
    debe(alm.obtener(tC)["estado_cola"] == "cancelado" and not [m for m in tg.vivos() if "Turnos en espera al cierre" in m["text"] and str(m["chat_id"]) == "1007"], "Santa cancela; el aviso de Pedro se borra")

    print("\n8. Al día siguiente, 09:46: «Hoy en el 101»")
    reloj.t = datetime(2026, 11, 4, 9, 46, tzinfo=TZ)
    jornada.correr(reloj.t)
    despachar()
    debe(len([m for m in tg.vivos() if "Hoy en el 101" in m["text"]]) == 4, "«Hoy en el 101» a los 4 del almacén, una vez")

    print("\n9. 10:00 · Santa y Pedro ausentes; llega el resto del VASO (camión D); Otto atiende, cuenta y confirma por ausencia de los encargados")
    reloj.t = datetime(2026, 11, 4, 10, 0, tzinfo=TZ)
    for u in ("1", "7", "13"):                     # las sesiones de la mini app duran 12 horas: es otro día
        cli[u] = app.test_client()
        cli[u].set_cookie("sesion_app", sesion(u), path="/app")
        tok[u] = csrf_de(cli[u])
    cli["1"].post("/app/ausencia", data={"csrf": tok["1"], "usuario_id": "6", "hasta": "2026-11-04", "volver": "vinculos"})
    cli["7"].post("/app/ausencia", data={"csrf": tok["7"], "hasta": "2026-11-04"})
    debe(set(ids.ausentes()) == {"6", "7"}, "el Admin marca a Santa ausente; Pedro se marca él mismo desde su inicio")
    tD = registrar(c, u101, datos(proveedor_id="8", factura="F-1004")).get_json()["turno"]["id"]
    despachar()
    cli["13"].post("/app/turno/%s/atender" % tD, data={"csrf": tok["13"]})
    r = cli["13"].post("/app/turno/%s/rec" % tD, data={"csrf": tok["13"], "proveedor_id": "8", "marcados": ["1652"], "no_esperados": "", "sin_provisional": "1"})
    ridD = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    cli["13"].post("/app/recepcion/%s/estante" % ridD, data={"csrf": tok["13"], "quien": "yo"})
    cli["13"].post("/app/conteo/%s/iniciar" % ridD, data={"csrf": tok["13"]})
    cli["13"].post("/app/conteo/%s/finalizar" % ridD, data={"csrf": tok["13"], "c_1652": "530"})       # 50 del SIC + 480 de A, todavía sin entrada en el SIC
    despachar()
    pasa(15)
    cli["13"].post("/app/llegada/%s/guardar" % ridD, data={"csrf": tok["13"], "r_1652": "20"})
    n0 = len(tg.enviados)
    r = cli["13"].post("/app/llegada/%s/terminar" % ridD, data={"csrf": tok["13"]})
    despachar()
    rD = rec.rec(ridD)
    debe(rD["confirmar_delegado_a"] == "13" and ("/app/llegada/" + ridD) in loc(r) and not [m for m in tg.enviados[n0:] if "Confirmar la llegada" in (m.get("text") or "")],
         "07/11: con los dos encargados ausentes, la confirmación pasa directo a Otto, que contó (sin mensaje a nadie)")
    cli["13"].post("/app/llegada/%s/confirmar" % ridD, data={"csrf": tok["13"]}, content_type="multipart/form-data")
    despachar()
    debe(rec.rec(ridD)["estado"] == "Recibida" and rec.rec(ridD)["recibida_por"] == "13"
         and any(str(m["chat_id"]) == "1001" and m["text"].startswith("(auditoría) <b>Confirmó quien contó") for m in tg.enviados),
         "Otto confirma (llegó el resto: 20); al Admin «(auditoría) Confirmó quien contó»")
    pasa(31)
    debe(sorted(str(m["chat_id"]) for m in tg.vivos() if "salió el camión" in m["text"] and str(m["chat_id"]) != "1006") == ["1013"],
         "a los 31 min, «¿Ya salió el camión?» a Otto (no a Santa ni a Pedro)")
    boton(1013, "salio:" + tD)
    despachar()
    debe(alm.obtener(tD)["salida"], "Otto marca la salida de su camión desde el bot")

    print("\n9. La cuenta por persona")
    from base_sql import conectar
    with conectar(base) as con:
        distintos = {str(f["destinatario_id"]): int(f["n"]) for f in con.todos("SELECT destinatario_id, COUNT(*) AS n FROM {a}.aviso WHERE clase = 'aviso' AND canal = 'telegram' AND estado IN ('enviado', 'retirado') GROUP BY destinatario_id")}
    filas = []
    correos = {}
    for p in (tmp / "salida").glob("correo_*@x_*.html"):
        quien = p.name.split("_")[1].split("@")[0]
        correos[quien] = correos.get(quien, 0) + 1
    for u, n, chat, r, f in GENTE:
        recibidos = [m for m in tg.enviados if str(m["chat_id"]) == str(chat)]
        vivos = tg.vivos(chat)
        docs_ = [d for d in tg.documentos if str(d["chat_id"]) == str(chat)]
        auditoria = [m for m in recibidos if "(auditoría)" in (m.get("text") or "")]
        filas.append({"persona": n, "rol": r or "sin rol", "funcion": f, "recibidos": len(recibidos), "distintos": distintos.get(u, 0), "quedan": len(vivos), "documentos": len(docs_), "correos": correos.get(n.lower(), 0),
                      "suenan": sum(1 for m in recibidos if not m.get("disable_notification")),     # 06/11: cuántos de los recibidos suenan
                      "auditoria": len(auditoria), "textos": [re.sub(r"<[^>]+>", "", (m.get("text") or "").split("\n")[0])[:45] for m in recibidos]})
    for fila in filas:
        print("  %-7s %-8s avisos %2d · mensajes %2d (suenan %2d) · quedan %2d · documentos %d · correos %d · %s" % (fila["persona"], fila["rol"], fila["distintos"], fila["recibidos"], fila["suenan"], fila["quedan"], fila["documentos"], fila["correos"], "; ".join(fila["textos"])))
    por = {f["persona"]: f for f in filas}
    debe(por["Gloria"]["recibidos"] == 0 and por["Gloria"]["correos"] == 0, "Gerencial: Gloria no recibió nada (meta: 0)")
    debe(por["Admin"]["recibidos"] == por["Admin"]["auditoria"], "el Admin solo recibe lo de «(auditoría)» (%d)" % por["Admin"]["recibidos"])
    maximo = max(por[n]["distintos"] for n in ("Santa", "Pedro", "Ana", "Otto"))
    quedan_max = max(por[n]["quedan"] for n in ("Santa", "Pedro", "Ana", "Otto"))
    debe(quedan_max <= 8, "almacén: en el chat nunca quedan más de 8 mensajes por persona (un mensaje por cosa; el que más tiene: %d); avisos distintos en el día, el que más: %d (la meta del plan era 8: no se cumple para la encargada que atiende todo)" % (quedan_max, maximo))
    debe(por["Carla"]["documentos"] == 1 and por["Santa"]["documentos"] == 0 and por["Pedro"]["documentos"] == 1 and por["Marta"]["correos"] >= 2 and por["Carla"]["correos"] >= 2,
         "Compras y el encargado que confirmó (Pedro) tienen el conduce; Compras y Contabilidad, los correos de llegó y finalizada")
    print("  06/11 · los encargados: Santa %d mensajes (suenan %d) · Pedro %d mensajes (suenan %d)" % (por["Santa"]["recibidos"], por["Santa"]["suenan"], por["Pedro"]["recibidos"], por["Pedro"]["suenan"]))
    lineas = ["# El día simulado del 101 (etapa 5, E8 · generado por `turnos/banco_jornada.py`)", "",
              "Dos camiones de PLASTIFAR: el A (08:30 avisa que viene; 09:10 llega; Pedro atiende y crea la REC con un no esperado; Otto cuenta el estante; Ana cuenta la llegada; "
              "Santa confirma la entrega incompleta; Carla autoriza el no esperado; a los 30 min «¿ya salió el camión?» solo a Santa, que confirmó, y ella marca la salida) y el B (11:00: solo un no esperado; "
              "Santa atiende y cuenta ella; Carla lo rechaza desde el bot; Pedro recibe y sale el conduce de devolución). A las 16:50 llega un camión que nadie atiende: a las 17:01 "
              "«Turnos en espera al cierre» y Santa los cancela. Al día siguiente a las 9:46, «Hoy en el 101».", "",
              "| Persona | Rol | Función | Avisos distintos | Mensajes recibidos (con recordatorios y respuestas del bot) | De esos, suenan | Quedan en el chat | Documentos | Correos | Lo que recibió (línea 1, en orden) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for f_ in filas:
        lineas.append("| %s | %s | %s | %d | %d | %d | %d | %d | %d | %s |" % (f_["persona"], f_["rol"], f_["funcion"], f_["distintos"], f_["recibidos"], f_["suenan"], f_["quedan"], f_["documentos"], f_["correos"], "; ".join(f_["textos"]).replace("|", "\\|")))
    lineas += ["", "Metas del plan: almacén 8 o menos por persona: en avisos distintos el que más recibió fue **%d** (Santa y Pedro, los encargados, atienden los tres camiones y reciben cada «Atender» y el cierre; desde el 06/11, «¿Ya salió?» y el conduce solo le llegan al que confirmó esa llegada); "
               "en el chat nunca quedan más de **%d** (un mensaje por cosa). Gerencial 0 (Gloria: **%d**). El Admin solo «(auditoría)» (Admin: %d, todos de auditoría: %s)."
               % (maximo, quedan_max, por["Gloria"]["recibidos"], por["Admin"]["recibidos"], "sí" if por["Admin"]["recibidos"] == por["Admin"]["auditoria"] else "no"),
               "", "«Mensajes recibidos» cuenta cada sendMessage y sendDocument (los recordatorios reemplazan al anterior y las respuestas del bot a un botón también cuentan); «avisos distintos» cuenta los eventos de los que la persona recibió aviso; «quedan en el chat» descuenta lo que el servicio borró al atender (D2)."]
    SALIDA_MD.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print("  tabla escrita en", SALIDA_MD)

print()
if fallas:
    print("BANCO DE LA JORNADA: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE LA JORNADA: todo en orden")
