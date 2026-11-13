# -*- coding: utf-8 -*-
"""
banco_expediente.py - Etapa 5, E5: el expediente de una recepción. Las reglas puras de expediente.py (banderas, línea de tiempo,
avisos con tiempo de respuesta); una recepción completa (viaje, turno, REC con no esperado rechazado desde el bot, conteo con
diferencia, recuento persistente, llegada incompleta con conduce) vista por el ADMIN, Gerencia y el auditor; el almacén y Compras
no entran; el enlace de un solo uso por la API (24 h), la cookie de 30 minutos que deja (el expediente, sus fotos y su
documento; nada de otra REC), el enlace usado (410) y la cookie vencida o falsa (401).

    turnos\\.venv\\Scripts\\python turnos\\banco_expediente.py

Usa Recepcion_pruebas con el prefijo p_bexpediente_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import hashlib
import hmac
import io
import json
import re
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import expediente as X                                        # noqa: E402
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
        self.t = datetime(2026, 11, 3, 9, 0, 0, tzinfo=TZ)        # martes

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="bexpediente_"))
CLAVE, TOKEN_BOT, SECRETO = uuid.uuid4().hex, "123456:prueba", "secreto-de-prueba"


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


print("1. Las reglas puras de expediente.py")
rec_p = {"rec_id": "REC-1", "estado": "Recibida", "entrada_erp": "avisada", "lineas": [{"master_id": "1652", "descripcion": "VASO", "vino": 1, "ocs": [{"orden_oc": "A"}]}, {"master_id": "5000", "descripcion": "CUCHARA", "vino": 1, "no_esperado": 1, "autorizacion": "rechazado", "ocs": []}]}
b = X.banderas(rec_p, {"estimacion": {"fuera_de_horario": True}}, [{"tipo": "existencia"}, {"tipo": "recuento"}], [{"impacto_rd": -242.4}], {"tipo": "incompleta", "faltantes": 1})
debe([x["clave"] for x in b] == ["incompleta", "no_esperado", "recuento", "diferencias", "entrada_pendiente", "fuera_de_horario"] and "RD$ 242" in b[3]["texto"] and "(Compras avisada)" in b[4]["texto"],
     "las banderas en orden: incompleta, no esperado, recuento, diferencias (RD$), entrada pendiente (Compras avisada), fuera de horario")
debe([x["clave"] for x in X.banderas({"estado": "Recibida", "entrada_erp": "ligada", "lineas": [{"master_id": "1", "vino": 1, "no_esperado": 1, "ocs": []}]}, None, [], [], {"tipo": "completa"})] == ["no_esperado", "sin_oc"]
     and X.banderas({"estado": "Cancelada", "cancelada_motivo": "se fue"}, None, [], [], None)[0]["texto"] == "Recepción cancelada: se fue", "sin OC (todo no esperado) y la cancelada")
lt = X.linea_tiempo({"rec_id": "REC-1"}, {"numero": 3, "llegada": "2026-11-03T09:10:00-04:00", "chofer": "Juan", "factura": "F-1"}, {"avisado_en": datetime(2026, 11, 3, 8, 30, tzinfo=TZ), "ordenes": ["10102401"], "llegada_hora": "09:05", "estado": "llego"},
                    [{"tipo": "llamado", "hora": "2026-11-03T09:12:00-04:00", "usuario": "7", "origen": "miniapp"}, {"tipo": "salida", "hora": "2026-11-03T10:40:00-04:00", "usuario": "", "origen": "qr"}],
                    [{"entidad": "recepcion", "entidad_id": "REC-1", "accion": "creada", "de_estado": None, "a_estado": "Creada", "actor_id": "7", "actor_origen": "miniapp", "ts": datetime(2026, 11, 3, 9, 20, tzinfo=TZ)},
                     {"entidad": "conteo", "entidad_id": "REC-1", "accion": "estado", "de_estado": "Tomado", "a_estado": "Iniciado", "actor_id": "8", "actor_origen": "miniapp", "ts": datetime(2026, 11, 3, 9, 25, tzinfo=TZ)},
                     {"entidad": "linea", "entidad_id": "x", "accion": "no_esperado_rechazado", "de_estado": "pendiente", "a_estado": "rechazado", "actor_id": "20", "actor_origen": "bot", "ts": datetime(2026, 11, 3, 9, 22, tzinfo=TZ)}],
                    [{"tipo": "turno.nuevo", "creado_en": datetime(2026, 11, 3, 9, 10, 5, tzinfo=TZ), "atendido_en": datetime(2026, 11, 3, 9, 12, tzinfo=TZ), "atendido_por": "7", "atendido_con": "atender",
                      "avisos": [{"clase": "aviso", "destinatario_id": "7", "canal": "telegram", "estado": "enviado", "enviado_en": datetime(2026, 11, 3, 9, 10, 10, tzinfo=TZ)}, {"clase": "aviso", "destinatario_id": "8", "canal": "telegram", "estado": "enviado", "enviado_en": datetime(2026, 11, 3, 9, 10, 10, tzinfo=TZ)}]}],
                    lambda u: {"7": "Pedro", "8": "Ana", "20": "Carla"}.get(u, u))
debe([i["hora"] for i in lt] == sorted(i["hora"] for i in lt) and [i["que"] for i in lt][:4] == ["Avisó que venía (voy de camino)", "Turno 3 registrado en la puerta", "Aviso: turno nuevo", "Llamado a atención"]
     and lt[3]["quien"] == "Pedro" and lt[3]["desde"] == "mini app" and any(i["que"] == "Atendido: turno nuevo" and i["quien"] == "Pedro" for i in lt) and any(i["que"] == "No esperado: rechazado" and i["desde"] == "bot" for i in lt)
     and lt[-1]["que"] == "Camión salió" and lt[-1]["desde"] == "QR" and lt[2]["detalle"] == "a 2 personas · por telegram",
     "la línea de tiempo mezcla ISO y datetime, va en orden y dice quién y desde dónde (mini app, bot, QR); el aviso dice a cuántos y por qué canal")
_tipos_aviso = json.loads((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"))["eventos"]
debe(not [t for t in _tipos_aviso if t not in X.NOMBRES_AVISO] and X.nombre_aviso("etapa.llego") == "llegó al almacén" and X.nombre_aviso("otro.nuevo") == "otro nuevo",
     "05/11: cada tipo de aviso de avisos.json tiene su nombre en palabras (el expediente no enseña «etapa.llego»); uno desconocido sale legible")
av = X.avisos([lt and {"tipo": "turno.nuevo", "entidad": "turno", "entidad_id": "t", "creado_en": datetime(2026, 11, 3, 9, 10, 5, tzinfo=TZ), "atendido_en": datetime(2026, 11, 3, 9, 12, 10, tzinfo=TZ), "atendido_por": "7", "atendido_con": "atender",
                 "avisos": [{"clase": "aviso", "destinatario_id": "7", "canal": "telegram", "estado": "enviado", "enviado_en": datetime(2026, 11, 3, 9, 10, 10, tzinfo=TZ)}, {"clase": "recordatorio", "destinatario_id": "7", "canal": "telegram", "estado": "enviado"}, {"clase": "aviso", "destinatario_id": "9", "canal": "correo", "estado": "fallido"}]}],
              lambda u: {"7": "Pedro"}.get(u, u))
debe(av[0]["respuesta_min"] == 2.0 and av[0]["atendido_por"] == "Pedro" and av[0]["destinatarios"] == 2 and av[0]["canales"] == "correo, telegram" and av[0]["recordatorios"] == 1 and av[0]["fallidos"] == 1,
     "cada aviso: a cuántos, por qué canales, cuántos recordatorios y fallidos, quién lo atendió y en cuántos minutos desde que salió")
# 05/11: el conteo corregido después de ver lo esperado: los dos valores por línea, el motivo y la bandera alta
_cd = {"reaperturas": [{"reapertura_id": 4, "motivo": "no_contado", "nota": "", "por": "7", "en": datetime(2026, 11, 5, 10, 0, tzinfo=TZ)}],
       "versiones": [{"linea_id": "a", "master_id": "1652", "descripcion": "VASO #7", "umb": "UNIDAD", "version": 1, "origen": "original", "recibido": 480.0, "averiado": 0.0, "por": "13", "en": datetime(2026, 11, 5, 9, 40, tzinfo=TZ), "reapertura_id": None},
                     {"linea_id": "a", "master_id": "1652", "descripcion": "VASO #7", "umb": "UNIDAD", "version": 2, "origen": "correccion", "recibido": 470.0, "averiado": 0.0, "por": "13", "en": datetime(2026, 11, 5, 10, 2, tzinfo=TZ), "reapertura_id": 4},
                     {"linea_id": "a", "master_id": "1652", "descripcion": "VASO #7", "umb": "UNIDAD", "version": 3, "origen": "correccion", "recibido": 490.0, "averiado": 0.0, "por": "13", "en": datetime(2026, 11, 5, 10, 3, tzinfo=TZ), "reapertura_id": 4},
                     {"linea_id": "b", "master_id": "1248", "descripcion": "BANDEJA #1", "umb": "PAQUETE", "version": 1, "origen": "original", "recibido": None, "averiado": None, "por": None, "en": None, "reapertura_id": None},
                     {"linea_id": "b", "master_id": "1248", "descripcion": "BANDEJA #1", "umb": "PAQUETE", "version": 2, "origen": "correccion", "recibido": 300.0, "averiado": 0.0, "por": "7", "en": datetime(2026, 11, 5, 10, 4, tzinfo=TZ), "reapertura_id": 4},
                     {"linea_id": "c", "master_id": "1300", "descripcion": "PLATO #9", "umb": "UNIDAD", "version": 1, "origen": "original", "recibido": 50.0, "averiado": 0.0, "por": "13", "en": datetime(2026, 11, 5, 9, 41, tzinfo=TZ), "reapertura_id": None},
                     {"linea_id": "c", "master_id": "1300", "descripcion": "PLATO #9", "umb": "UNIDAD", "version": 2, "origen": "correccion", "recibido": 60.0, "averiado": 0.0, "por": "13", "en": datetime(2026, 11, 5, 10, 5, tzinfo=TZ), "reapertura_id": 4},
                     {"linea_id": "c", "master_id": "1300", "descripcion": "PLATO #9", "umb": "UNIDAD", "version": 3, "origen": "correccion", "recibido": 50.0, "averiado": 0.0, "por": "13", "en": datetime(2026, 11, 5, 10, 6, tzinfo=TZ), "reapertura_id": 4}]}
_nom = lambda u: {"7": "Pedro", "13": "Otto"}.get(u, u)   # noqa: E731
_c = X.correcciones(_cd, _nom)
debe([(c["master_id"], c["original"]["recibido"], c["corregido"]["recibido"], c["versiones"], c["motivo"]) for c in _c]
     == [("1652", 480.0, 490.0, 3, "Producto que no se contó"), ("1248", None, 300.0, 2, "Producto que no se contó")] and _c[0]["original"]["por"] == "Otto" and _c[1]["corregido"]["por"] == "Pedro",
     "05/11: cada línea corregida con su original (la versión 1: 480, o «sin contar») y la última corrección, el motivo y quién; la que volvió al original (PLATO) no cuenta")
_xc = X.armar({"rec_id": "REC-1", "estado": "Recibida", "entrada_erp": "ligada", "lineas": []}, None, None, [], [], [], [], [], [], [], {"tipo": "completa"}, _nom, correcciones_datos=_cd)
debe(_xc["banderas"][0] == {"clave": "conteo_corregido", "texto": "Conteo corregido después de ver lo esperado · 2 productos"} and len(_xc["correcciones"]) == 2
     and _xc["reaperturas"][0]["por"] == "Pedro" and _xc["reaperturas"][0]["motivo"] == "Producto que no se contó",
     "05/11: la bandera alta «Conteo corregido después de ver lo esperado» va primero, con cuántos productos; la reapertura dice quién y por qué")
_lt = X.linea_tiempo({"rec_id": "REC-1"}, None, None, [],
                     [{"entidad": "recepcion", "entidad_id": "REC-1", "accion": "llegada_reabierta", "de_estado": "Llegada contada", "a_estado": "Llegada en curso", "actor_id": "7", "actor_origen": "miniapp",
                       "ts": datetime(2026, 11, 5, 10, 0, tzinfo=TZ), "datos": '{"motivo": "otro", "nota": "el chofer bajó otra paleta"}'},
                      {"entidad": "linea", "entidad_id": "a", "accion": "corregida", "de_estado": "480", "a_estado": "490", "actor_id": "13", "actor_origen": "miniapp",
                       "ts": datetime(2026, 11, 5, 10, 3, tzinfo=TZ), "datos": '{"motivo": "otro"}'},
                      {"entidad": "linea", "entidad_id": "a", "accion": "esperado", "de_estado": "500", "a_estado": "470", "actor_id": "7", "actor_origen": "servicio", "ts": datetime(2026, 11, 5, 10, 9, tzinfo=TZ)}],
                     [], _nom)
debe([i["que"] for i in _lt] == ["Llegada reabierta", "Conteo corregido después de ver lo esperado", "Lo esperado bajó: otra recepción recibió parte de la OC"]
     and "el chofer bajó otra paleta" in _lt[0]["detalle"] and _lt[1]["detalle"] == "recibido 480 → 490 · Otro" and _lt[1]["quien"] == "Otto",
     "05/11: la línea de tiempo dice la reapertura con su motivo y cada corrección «antes → después» (ya no «No esperado: 490»)")
x = X.armar(rec_p, None, None, [], [], [], [], [], [{"seq": 1, "tipo": "rec.crear", "aplicado_en": None}], [], None, None)
debe(x["resumen"]["copias_pendientes"] == 1 and x["copias"][0]["pendiente"] and x["erp"]["estado"] == "avisada", "el resumen cuenta las copias al WMS sin aplicar y dice el estado de la entrada del ERP")

base = base_de_pruebas("bexpediente")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
cfg = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": SECRETO, "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                    "TURNOS_DEV_USUARIO": "7", "TURNOS_BASE_URL": "http://127.0.0.1:8080", "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba()),
                    "TURNOS_SALIDA_DIR": str(tmp / "salida")})

with TelegramFalso(TOKEN_BOT) as tg:
    sic = SIC(consultar=sic_falso)
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=sic)
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rav, avisador, rec, bot, ex, rb, at, viajes = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["existencia"], ext["recibo"], ext["atencion"], ext["viajes"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    print("\n2. Una recepción completa: viaje, turno, REC con no esperado rechazado desde el bot, conteo con diferencia, recuento, llegada incompleta")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"},
        {"id": "30", "nombre": "Gloria", "almacenes": "", "rol": "GERENCIA", "activo": True},
        {"id": "50", "nombre": "Josefa", "almacenes": "", "rol": "", "activo": True}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("20", 1020)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("7", "encargado", "101", por="1")
    ids.asignar_funcion("50", "auditor", "", por="1")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 1, "lineas": 2, "unidades": 800,
                                                                                  "esperadas": [{"orden": "10102401", "fecha": "2026-11-02", "dias": 1, "productos": [], "mas": 0}]}]})
    copias = {x_["datos"]["orden"]: x_["datos"] for x_ in rec.cambios_pendientes(500) if x_["tipo"] == "oc.enlace" and x_["datos"]["almacen"] == "101"}
    direccion_oc = "10102401-" + copias["10102401"]["url"].rsplit("/", 1)[1].split("-", 1)[1]
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    cp = app.test_client(); cp.get("/app/dev"); tokp = csrf_de(cp)                                       # Pedro
    ca = app.test_client(); ca.set_cookie("sesion_app", sesion("8"), path="/app"); toka = csrf_de(ca)     # Ana
    cc = app.test_client(); cc.set_cookie("sesion_app", sesion("20"), path="/app")                        # Carla
    cg = app.test_client(); cg.set_cookie("sesion_app", sesion("30"), path="/app")                        # Gloria
    cj = app.test_client(); cj.set_cookie("sesion_app", sesion("50"), path="/app")                        # Josefa (auditora)
    c1 = app.test_client(); c1.set_cookie("sesion_app", sesion("1"), path="/app")                         # Admin
    perfil = ids.perfil
    ch = app.test_client()
    r = ch.post("/oc/" + direccion_oc, data={"manual": "mas"}, environ_base={"REMOTE_ADDR": "10.9.0.4"})
    v = r.get_json()["viaje"]
    avisador.despachar()
    reloj.t += timedelta(minutes=40)
    r = registrar(c, u101, datos(proveedor_id="8", factura="F-1"))
    t1 = r.get_json()["turno"]["id"]
    avisador.despachar()
    reloj.t += timedelta(minutes=3)
    cp.post("/app/turno/%s/atender" % t1, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % t1, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652", "1248"], "no_esperados": "5000", "sin_provisional": "1"})
    rid = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    ne = [l for l in rec.rec(rid)["lineas"] if l["no_esperado"]][0]
    avisador.despachar()
    tg.llega_boton(1020, 5, "rechazar_ne:" + ne["linea_id"], nombre="Carla")
    bot.una_vuelta()
    avisador.despachar()
    reloj.t += timedelta(minutes=2)
    ex.tomar(rid, perfil("8"))
    ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
    r = ca.post("/app/conteo/%s/finalizar" % rid, data={"csrf": toka, "c_1652": "45", "c_1248": "30", "c_5000": "0"})
    conteos = rec.conteos_de_rec(rid)
    debe(r.status_code == 302 and len(conteos) == 2 and conteos[0]["estado"] == "Con diferencia" and conteos[1]["tipo"] == "recuento", "Ana cuenta 45 de 50 vasos (RD$ 242): nace el recuento")
    rct = conteos[1]["conteo_id"]
    avisador.despachar()
    reloj.t += timedelta(minutes=5)
    ex.tomar(rct, perfil("7"))
    cp.post("/app/conteo/%s/iniciar" % rct, data={"csrf": tokp})
    r = cp.post("/app/conteo/%s/finalizar" % rct, data={"csrf": tokp, "c_1652": "45"})
    difs = rec.diferencias_de(rid)
    debe(r.status_code == 302 and len(difs) == 1 and difs[0]["estado"] == "Persistente" and abs(float(difs[0]["impacto_rd"])) > 200, "Pedro recuenta 45: la diferencia queda persistente (se decide en el WMS)")
    avisador.despachar()
    reloj.t += timedelta(minutes=10)
    r = cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_1652": "480", "r_1248": "300"})
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "r_5000": "4", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    debe(r.status_code == 302 and rec.rec(rid)["estado"] == "Recibida" and len(rec.documentos(rid)) == 1, "Recibida, incompleta, con el conduce de devolución de la cuchara rechazada")
    avisador.despachar()
    reloj.t += timedelta(minutes=20)
    r = cp.post("/app/turno/%s/salida" % t1, data={"csrf": tokp})
    avisador.despachar()

    print("\n3. El expediente con sesión: ADMIN, Gerencia y la auditora sí; el almacén y Compras no")
    r = c1.get("/app/expediente/" + rid)
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and 'data-expediente="%s"' % rid in html and 'data-acceso="sesion"' in html, "el ADMIN abre el expediente")
    for clave in ("incompleta", "no_esperado", "recuento", "diferencias", "entrada_pendiente"):
        debe('data-bandera="%s"' % clave in html, "bandera %s" % clave)
    n_lt = int(re.search(r'data-linea-tiempo="(\d+)"', html).group(1))
    esperados_lt = ("Avisó que venía", "Turno 1 registrado en la puerta", "Atendido (REC creada)", "No esperado: rechazado", "Recepción finalizada", "Camión salió", "Aviso: turno nuevo", "Atendido: turno nuevo", "Pedro", "Ana", "Carla")
    faltan_lt = [s for s in esperados_lt if s not in html]
    debe(n_lt >= 20 and not faltan_lt,
         "la línea de tiempo (%d movimientos): el viaje, el turno, la REC, el no esperado rechazado por Carla desde el bot, la llegada, la salida y los avisos con quién los atendió%s" % (n_lt, (" (faltan: %s)" % faltan_lt) if faltan_lt else ""))
    debe('data-conteo="%s"' % rid in html and 'data-conteo="%s"' % rct in html and ">50<" in html and ">45<" in html and "-5" in html and 'data-diferencia="%s"' % difs[0]["dif_id"] in html and "Persistente" in html,
         "la evidencia: los dos conteos con la foto del SIC (50), lo contado (45), la diferencia (−5) y la diferencia persistente")
    fila_tn = re.search(r'<tr data-aviso="turno.nuevo">(.*?)</tr>', html, re.S)
    debe('data-aviso="turno.nuevo"' in html and 'data-aviso="no_esperado.autorizar"' in html and fila_tn and '<td class="n">3.0</td>' in fila_tn.group(1) and 'data-aviso="etapa.llego"' in html,
         "los avisos con su tiempo de respuesta (Pedro atendió el turno a los 3 minutos) (%s)" % re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", fila_tn.group(1)))[:160] if fila_tn else "sin fila")
    debe('data-fotos="2"' in html and 'data-documentos="1"' in html and 'data-erp="pendiente"' in html and re.search(r'data-copias="(\d+)"', html) and int(re.search(r'data-copias="(\d+)"', html).group(1)) >= 5,
         "las fotos (factura y conduce), el conduce en PDF, la entrada del ERP pendiente y las copias al WMS")
    debe(cg.get("/app/expediente/" + rid).status_code == 200 and cj.get("/app/expediente/" + rid).status_code == 200, "Gloria (Gerencia) y Josefa (auditora) también")
    debe(cp.get("/app/expediente/" + rid).status_code == 403 and ca.get("/app/expediente/" + rid).status_code == 403 and cc.get("/app/expediente/" + rid).status_code == 403, "Pedro, Ana y Carla no (403)")
    debe(c1.get("/app/expediente/REC-NO").status_code == 404, "una REC que no existe: 404")

    print("\n4. El enlace de un solo uso por la API y la cookie de 30 minutos")
    debe(c.post("/api/v1/expediente/enlace", json={"rec_id": rid}).status_code == 401, "sin la clave: 401")
    debe(api(c, "post", "/api/v1/expediente/enlace", json={"rec_id": "REC-NO"}).status_code == 404, "una REC que no existe: 404")
    r = api(c, "post", "/api/v1/expediente/enlace", json={"rec_id": rid, "por": "auditoria"})
    j = r.get_json()
    debe(r.status_code == 200 and j["ok"] and j["url"].startswith("http://127.0.0.1:8080/app/expediente/e/") and j["vence_en"].startswith("2026-11-04T") and j["rec_id"] == rid,
         "la API devuelve el enlace y cuándo vence (24 h): %s" % j["vence_en"])
    ruta = j["url"].replace("http://127.0.0.1:8080", "")
    cx = app.test_client()                                     # el bot de auditoría (o quien reciba el enlace), sin sesión
    debe(cx.get("/app/expediente/" + rid).status_code == 401, "sin sesión y sin cookie: 401 (la pantalla de entrar)")
    r = cx.get(ruta)
    debe(r.status_code == 302 and loc(r).endswith("/app/expediente/" + rid) and "expediente=" in r.headers.get("Set-Cookie", "") and "HttpOnly" in r.headers.get("Set-Cookie", ""),
         "el enlace redirige al expediente y deja la cookie HttpOnly")
    r = cx.get("/app/expediente/" + rid)
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and 'data-acceso="enlace"' in html and "vale 30 minutos" in html and "Expediente abierto con enlace" in html, "con la cookie se abre, y la apertura queda en la línea de tiempo")
    foto_rec = rec.fotos(rid)[0]["foto_id"]
    foto_turno = alm.obtener(t1)["fotos"][0]["id"]
    doc = rec.documentos(rid)[0]["documento_id"]
    debe(cx.get("/app/rec/%s/foto/%s" % (rid, foto_rec)).status_code == 200 and cx.get("/app/turno/%s/foto/%s" % (t1, foto_turno)).status_code == 200 and cx.get("/app/rec/%s/documento/%s" % (rid, doc)).status_code == 200,
         "las fotos de la REC y del turno y el conduce se ven con la cookie")
    r = registrar(c, u101, datos(proveedor_id="8", factura="F-2"))
    t2 = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % t2, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % t2, data={"csrf": tokp, "proveedor_id": "8", "marcados": [], "no_esperados": "5000"})
    rid2 = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    foto_t2 = alm.obtener(t2)["fotos"][0]["id"]
    debe(cx.get("/app/expediente/" + rid2).status_code == 403 and cx.get("/app/turno/%s/foto/%s" % (t2, foto_t2)).status_code == 403 and cx.get("/app/rec/%s/foto/%s" % (rid2, foto_rec)).status_code == 403
         and cx.get("/app/").status_code == 401,
         "la cookie no abre otro expediente, ni sus fotos, ni el inicio")
    debe(cx.get(ruta).status_code == 410 and app.test_client().get(ruta).status_code == 410, "el enlace ya se usó: 410")
    debe(any(m["accion"] == "expediente_enlace" for m in ids.bitacora("recepcion", rid)) and any(m["accion"] == "expediente_abierto" and m["actor_origen"] == "enlace" for m in ids.bitacora("recepcion", rid)),
         "la bitácora guarda el enlace creado y la apertura")
    vencida = int(time.time()) - 5
    falsa = app.test_client()
    falsa.set_cookie("expediente", "%s|%d|%s" % (rid, vencida, hmac.new(SECRETO.encode(), ("expediente|%s|%d" % (rid, vencida)).encode(), hashlib.sha256).hexdigest()[:32]), path="/app")
    debe(falsa.get("/app/expediente/" + rid).status_code == 401, "una cookie vencida: 401")
    falsa2 = app.test_client()
    falsa2.set_cookie("expediente", "%s|%d|%s" % (rid, int(time.time()) + 600, "0" * 32), path="/app")
    debe(falsa2.get("/app/expediente/" + rid).status_code == 401, "una cookie con firma falsa: 401")
    r = api(c, "post", "/api/v1/expediente/enlace", json={"rec_id": rid})
    reloj.t += timedelta(hours=25)
    debe(app.test_client().get(r.get_json()["url"].replace("http://127.0.0.1:8080", "")).status_code == 410, "un enlace de hace 25 horas: 410")

print()
if fallas:
    print("BANCO DEL EXPEDIENTE: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DEL EXPEDIENTE: todo en orden")
