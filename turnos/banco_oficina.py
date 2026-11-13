# -*- coding: utf-8 -*-
"""
banco_oficina.py - Etapa 5, E3: la oficina (Compras y Contabilidad). Las reglas puras de oficina.py; los anuncios de etapa
(viene de camino, llegó, contando el estante, recibiendo, finalizada, excepciones) a quién y una sola vez; los correos «llegó»
y «finalizada» con sus adjuntos y el RD$ a precio de la OC; «Rechazar» un no esperado desde el bot sin nota (D4) y el conduce
de devolución en PDF (D4b: lo devuelto en la puerta y el no esperado rechazado, en un solo conduce) como documento por Telegram,
guardado en rec.documento y descargable por la API y por la mini app; la ficha de oficina y el inicio de la oficina; Gerencial
no recibe nada; el almacén no entra a la oficina.

    turnos\\.venv\\Scripts\\python turnos\\banco_oficina.py

Usa Recepcion_pruebas con el prefijo p_boficina_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import io
import json
import re
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import oficina as O                                           # noqa: E402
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
tmp = Path(tempfile.mkdtemp(prefix="boficina_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"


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
consultas = []


def sic_falso(sql):
    consultas.append(sql)
    if "TsupProveedores" in sql:
        if "ProveedorID = 41" in sql:
            return [{"ProveedorID": 41, "Nombre": "COMERCIAL MIDA", "RNC": ""}]
        return [{"ProveedorID": 8, "Nombre": "PLASTIFAR SA", "RNC": "101592761"}] if "ProveedorID = 8" in sql else []
    if "d.Costo" in sql:                                       # E3: el costo de la OC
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


def enviados(tg, chat=None):
    return [c for m, c in tg.llamadas if m == "sendMessage" and (chat is None or str(c.get("chat_id")) == str(chat))]


def botones_de(cuerpo):
    rm = cuerpo.get("reply_markup") or {}
    if isinstance(rm, str):
        rm = json.loads(rm)
    return [b for fila in (rm.get("inline_keyboard") or []) for b in fila]


def loc(r):
    return r.headers.get("Location", "")


def correos_de(quien):
    return [c.read_text(encoding="utf-8") for c in sorted((tmp / "salida").glob("correo_%s@x_*.html" % quien))]


def adjuntos_de(quien):
    return sorted(p.name for d in (tmp / "salida").glob("correo_%s@x_*_adjuntos" % quien) for p in d.iterdir())


print("1. Las reglas puras de oficina.py")
fam = {"1652": [{"articulo_id": "1652", "factor": 1.0}, {"articulo_id": "1652C", "factor": 12.0}], "1248": [{"articulo_id": "1248", "factor": 1.0}]}
lineas_r = [{"master_id": "1652", "ocs": [{"orden_oc": "A"}, {"orden_oc": "B"}]}, {"master_id": "1248", "ocs": [{"orden_oc": "B"}]}, {"master_id": "5000", "ocs": []}]
costos = O.costos_por_master(lineas_r, {"A": {"1652C": 120.0}, "B": {"1248": 1000.0, "1652": 48.0}}, fam)
debe(costos == {"1652": 10.0, "1248": 1000.0, "5000": None}, "el costo por unidad del master = Costo de la OC / factor de la presentación (1652C a 120 por caja de 12 = 10); sin OC, sin precio")
rec_p = {"estado": "Recibida", "lineas": [{"master_id": "1652", "descripcion": "VASO", "umb": "UNIDAD", "esperado": 500, "recibido": 478, "averiado": 2, "vino": 1, "costo_oc": 48.0, "ocs": [{"orden_oc": "A"}]},
                                           {"master_id": "1248", "descripcion": "BANDEJA", "umb": "PAQUETE", "esperado": 300, "recibido": 300, "averiado": 0, "vino": 1, "sobrante": 20, "sobrante_tipo": "devuelto", "ocs": []},
                                           {"master_id": "5000", "descripcion": "CUCHARA", "umb": "PAQUETE", "esperado": 0, "recibido": 4, "vino": 1, "no_esperado": 1, "autorizacion": "rechazado", "comentario": "No esperado – rechazado por Compras (Carla) desde el bot", "ocs": []},
                                           {"master_id": "2000", "descripcion": "PLATO", "esperado": 12, "vino": 0, "ocs": []}]}
pr = O.lineas(rec_p)
debe(len(pr["filas"]) == 3 and pr["filas"][0]["falta"] == 22 and pr["filas"][0]["falta_rd"] == 1056.0 and pr["filas"][0]["averiado_rd"] == 96.0 and pr["faltante_rd"] == 1056.0 and pr["averiado_rd"] == 96.0 and not pr["sin_precio"],
     "los productos para la oficina: lo que falta y lo averiado en RD$ a precio de la OC (22 × 48 y 2 × 48); el que no vino no sale")
debe(O.lineas(dict(rec_p, estado="Llegada en curso"))["filas"][0]["recibido"] is None and O.lineas(rec_p, recibida=False)["faltante_rd"] == 0, "antes de recibida, sin recibido ni RD$")
debe(O.lineas({"estado": "Recibida", "lineas": [{"master_id": "1", "esperado": 10, "recibido": 8, "vino": 1, "ocs": []}]})["sin_precio"], "falta sin costo de OC: «sin precio»")
vuelve = O.que_vuelve(rec_p["lineas"], {"1248": {"tipo": "devuelto", "sobrante": 20}}, [])
debe([(v["master_id"], v["cantidad"], v["clase"]) for v in vuelve] == [("1248", 20.0, "devuelto"), ("5000", 4.0, "no_esperado")] and vuelve[1]["motivo"] == "No esperado: rechazado por Compras (Carla)" and vuelve[0]["motivo"] == "Llegó de más (no se recibe)",
     "lo que vuelve en el camión: lo devuelto en la puerta y el no esperado rechazado ya contado, cada uno con su motivo")
debe(O.que_vuelve(rec_p["lineas"], {"1248": {"tipo": "devuelto", "sobrante": 20}}, [{"lineas": [{"master_id": "5000", "clase": "no_esperado"}]}]) == vuelve[:1], "el no esperado que ya salió en un conduce no se repite")
debe(O.que_vuelve(rec_p["lineas"], {"1248": {"tipo": "bonificacion", "sobrante": 20}}, [{"lineas": [{"master_id": "5000", "clase": "no_esperado"}]}]) == [], "la bonificación entra: no vuelve nada")
debe(O.resumen_conduce(vuelve) == "llegó de más y no esperado rechazado" and O.resumen_conduce(vuelve[:1]) == "llegó de más", "la línea 2 del documento por Telegram")
et = O.etapas(dict(rec_p, rec_id="REC-1", creada_en=datetime(2026, 11, 3, 9, 20, tzinfo=TZ), encargado_id="7", llegada_iniciada_en=datetime(2026, 11, 3, 10, 0, tzinfo=TZ), recibida_en=datetime(2026, 11, 3, 10, 30, tzinfo=TZ), recibida_por="7", entrada_erp="pendiente"),
              {"numero": 3, "almacen": "101", "llegada": "2026-11-03T09:10:00-04:00", "estado_cola": "atendido", "factura": "F-1", "chofer": "Juan", "salida": "2026-11-03T10:40:00-04:00"},
              {"estado": "llego", "avisado_en": datetime(2026, 11, 3, 8, 30, tzinfo=TZ), "ordenes": ["10102401"], "llegada_hora": "09:05"},
              [{"numero": 1, "estado": "Finalizado", "asignado_a": "8", "tomado_en": datetime(2026, 11, 3, 9, 25, tzinfo=TZ)}], {"tipo": "sobrante", "faltantes": 1, "sobrantes": 1}, [], lambda u: {"7": "Pedro", "8": "Ana"}.get(u, u))
claves = [e["clave"] for e in et]
debe(claves == ["en_camino", "llego", "atendido", "estante", "recibiendo", "finalizada", "salida", "erp"] and et[0]["hora"] == "03/11 08:30" and "OC 10102401" in et[0]["detalle"] and "por Ana" in et[3]["detalle"]
     and et[5]["detalle"].startswith("sobrante · 1 faltante · 1 de más · confirmó Pedro") and et[7]["estado"] == "pendiente" and et[7]["detalle"] == "pendiente",
     "las etapas en orden con su hora: avisó, llegó, atendido, estante (solo que pasó, por quién), recibiendo, finalizada, salió, entrada en el SIC pendiente")
et2 = O.etapas(None, {"numero": 4, "almacen": "101", "llegada": "2026-11-03T11:00:00-04:00", "estado_cola": "rechazado"}, None)
debe([(e["clave"], e["estado"]) for e in et2] == [("llego", "excepcion")] and "rechazado sin OC" in et2[0]["detalle"] and O.estado_texto(None, {"estado_cola": "rechazado"}) == "rechazado sin OC", "un turno rechazado: la excepción")
grupos = O.por_etapa([{"viaje_id": "v1", "estado": "en_camino", "proveedor_nombre": "A", "avisado_hora": "08:00", "ordenes": ["1"]}, {"viaje_id": "v2", "estado": "vencido", "proveedor_nombre": "B"}],
                     [{"id": "t1", "estado_cola": "espera", "numero": 1, "llegada": "2026-11-03T09:00:00", "proveedor_nombre": "C"}, {"id": "t2", "estado_cola": "atendido", "numero": 2, "llegada": "2026-11-03T09:10:00"},
                      {"id": "t3", "estado_cola": "rechazado", "numero": 3, "llegada": "2026-11-03T09:20:00"}],
                     [{"rec_id": "R1", "turno_id": "t2", "estado": "Recibida", "proveedor_nombre": "D", "recibida_en": "2026-11-03T10:00:00", "entrada_erp": "ligada"}, {"rec_id": "R2", "turno_id": "t9", "estado": "Existencia pendiente", "proveedor_nombre": "E"}])
debe({k: [f["id"] for f in v] for k, v in grupos.items()} == {"en_camino": ["v1"], "puerta": ["t1"], "contando": ["R2"], "recibiendo": [], "finalizadas": ["R1"], "excepciones": ["v2", "t3"]}
     and grupos["finalizadas"][0]["pantalla"] == "oficina" and grupos["puerta"][0]["pantalla"] == "oficina_turno" and grupos["en_camino"][0]["pantalla"] == "oficina_viaje",
     "«Camiones de hoy» por etapa: el turno con REC se ve por su REC; cada fila sabe qué pantalla abre")
debe(O.es_oficina_pura({"rol": "COMPRAS", "funciones": {}, "activo": True}) and O.es_oficina_pura({"rol": "", "funciones": {"contabilidad": []}, "activo": True}) and O.es_oficina_pura({"rol": "GERENCIA", "funciones": {}, "activo": True})
     and not O.es_oficina_pura({"rol": "ALMACEN", "funciones": {"compras": []}, "activo": True}) and not O.es_oficina_pura({"rol": "ADMIN", "funciones": {}, "activo": True, "es_admin": True}),
     "el inicio de la oficina: Compras, Contabilidad y Gerencia; no el almacén con función ni el ADMIN")

base = base_de_pruebas("boficina")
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
    ids, rav, avisador, rec, bot, ex, rb, at, viajes = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["existencia"], ext["recibo"], ext["atencion"], ext["viajes"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    print("\n2. Usuarios: Pedro encargado del 101, Ana del equipo, Carla (Compras), Marta (Finanzas), Gloria (Gerencia)")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"},
        {"id": "40", "nombre": "Marta", "almacenes": "", "rol": "FINANZAS", "activo": True, "correo": "marta@x"},
        {"id": "30", "nombre": "Gloria", "almacenes": "", "rol": "GERENCIA", "activo": True, "correo": "gloria@x"}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("20", 1020), ("40", 1040), ("30", 1030)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("7", "encargado", "101", por="1")
    lista = [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 1, "lineas": 2, "unidades": 800,
              "esperadas": [{"orden": "10102401", "fecha": "2026-11-02", "dias": 1, "productos": [], "mas": 0}]},
             {"id": "41", "nombre": "COMERCIAL MIDA", "ocs": 1, "lineas": 0, "unidades": 0,
              "esperadas": [{"orden": "10102499", "fecha": "2026-11-02", "dias": 1, "productos": [], "mas": 0}]}]
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": lista})
    copias = {x["datos"]["orden"]: x["datos"] for x in rec.cambios_pendientes(500) if x["tipo"] == "oc.enlace" and x["datos"]["almacen"] == "101"}
    direccion_oc = "10102401-" + copias["10102401"]["url"].rsplit("/", 1)[1].split("-", 1)[1]
    direccion_mida = "10102499-" + copias["10102499"]["url"].rsplit("/", 1)[1].split("-", 1)[1]
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    cp = app.test_client(); cp.get("/app/dev"); tokp = csrf_de(cp)                                       # Pedro
    ca = app.test_client(); ca.set_cookie("sesion_app", sesion("8"), path="/app"); toka = csrf_de(ca)     # Ana
    cc = app.test_client(); cc.set_cookie("sesion_app", sesion("20"), path="/app"); tokc = csrf_de(cc)    # Carla
    cm = app.test_client(); cm.set_cookie("sesion_app", sesion("40"), path="/app")                        # Marta
    cg = app.test_client(); cg.set_cookie("sesion_app", sesion("30"), path="/app")                        # Gloria
    c1 = app.test_client(); c1.set_cookie("sesion_app", sesion("1"), path="/app")                         # Admin
    perfil = ids.perfil
    debe(tokc and csrf_de(cg) and csrf_de(cm), "Carla, Marta y Gloria entran a la mini app")
    tg.llamadas.clear()

    print("\n3. «Viene de camino»: la oficina siempre; el almacén solo si hay algo que contar (D11)")
    ch = app.test_client()
    r = ch.post("/oc/" + direccion_oc, data={"manual": "mas"}, environ_base={"REMOTE_ADDR": "10.9.0.4"})
    v = r.get_json()["viaje"]
    d = avisador.despachar()
    etapa = [m for m in enviados(tg) if "viene al 101" in m["text"]]
    debe(r.status_code in (200, 201) and sorted(str(m["chat_id"]) for m in etapa) == ["1020", "1040"] and all(botones_de(m)[0]["callback_data"] == "ver_oficina_viaje:" + v["viaje_id"] for m in etapa)
         and "OC 10102401" in etapa[0]["text"] and [m for m in enviados(tg, 1007) if "Contar antes" in m["text"]] and not enviados(tg, 1030) and d["enviados"] == 4,
         "PLASTIFAR (con mercancía en el SIC): «viene al 101 · OC 10102401» a Carla y Marta con [Ver] a la ficha de oficina; al almacén, «Contar antes de que llegue»; nada a Gloria")
    debe(rav.eventos_abiertos(tipo="etapa.en_camino") == [], "informativo: se cierra solo al salir")
    tg.llamadas.clear()
    r = ch.post("/oc/" + direccion_mida, data={"manual": "mas"}, environ_base={"REMOTE_ADDR": "10.9.0.5"})
    v_mida = r.get_json()["viaje"]
    d = avisador.despachar()
    debe(r.status_code in (200, 201) and sorted(str(m["chat_id"]) for m in enviados(tg)) == ["1020", "1040"] and all("COMERCIAL MIDA viene al 101" in m["text"] for m in enviados(tg)) and d["enviados"] == 2
         and not v_mida.get("conteo"),
         "D11: COMERCIAL MIDA avisa con una OC sin mercancía conocida: sin provisional, nada al almacén; la oficina sí lo sabe")
    r = cc.get("/app/oficina/viaje/" + v["viaje_id"])
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and 'data-etapa="en_camino"' in html and "viene de camino" in html and "PLASTIFAR SA" in html, "la ficha de oficina del viaje: «Avisó que venía», viene de camino")
    debe(cp.get("/app/oficina/viaje/" + v["viaje_id"]).status_code == 403 and ca.get("/app/oficina/viaje/" + v["viaje_id"]).status_code == 403, "Pedro y Ana (almacén) no entran a la oficina")
    debe(cg.get("/app/oficina/viaje/" + v["viaje_id"]).status_code == 200 and c1.get("/app/oficina/viaje/" + v["viaje_id"]).status_code == 200, "Gloria (Gerencia) y el ADMIN sí")

    print("\n4. «Llegó al 101»: Telegram y correo con la foto de la factura adjunta")
    tg.llamadas.clear()
    r = registrar(c, u101, datos(proveedor_id="8", factura="F-1"))
    t1 = r.get_json()["turno"]["id"]
    d = avisador.despachar()
    llego = [m for m in enviados(tg) if "llegó al 101" in m["text"]]
    debe(sorted(str(m["chat_id"]) for m in llego) == ["1020", "1040"] and all(botones_de(m)[0]["callback_data"] == "ver_oficina_turno:" + t1 for m in llego) and "factura F-1" in llego[0]["text"],
         "«PLASTIFAR SA llegó al 101 · turno 1 · factura F-1» a Carla y Marta por Telegram, con [Ver]")
    debe(len(correos_de("carla")) == 1 and len(correos_de("marta")) == 1 and correos_de("gloria") == [] and "lleg" in correos_de("carla")[0] and "10102401" in correos_de("carla")[0] and "Juan Paulino" in correos_de("carla")[0],
         "y por correo a Carla y Marta (no a Gloria): la OC, el chofer y la placa")
    debe(adjuntos_de("carla") == ["turno-101-2026-11-03-1.jpg"], "la foto de la factura (la de la puerta) va adjunta: %s" % adjuntos_de("carla"))
    debe(not [m for m in enviados(tg, 1007) if "llegó al" in m["text"]] and any("Atender" in m["text"] for m in enviados(tg, 1007)), "Pedro recibe «Atender», no la etapa")
    r = cc.get("/app/oficina/viaje/" + v["viaje_id"])
    debe(r.status_code == 302 and loc(r).endswith("/app/oficina/turno/" + t1), "la ficha del viaje redirige a la del turno (el viaje se cumplió)")
    html = cc.get("/app/oficina/turno/" + t1).get_data(as_text=True)
    debe('data-etapa="en_camino"' in html and 'data-etapa="llego"' in html and 'data-etapa="puerta"' in html and "en la puerta" in html, "la ficha del turno: avisó, llegó, en la puerta")

    print("\n5. La REC con un no esperado; Compras lo rechaza desde el bot sin nota (D4)")
    tg.llamadas.clear()
    cp.post("/app/turno/%s/atender" % t1, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % t1, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652", "1248"], "no_esperados": "5000"})
    rid = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    ne = [l for l in rec.rec(rid)["lineas"] if l["no_esperado"]][0]
    avisador.despachar()
    msj_ne = [m for m in enviados(tg, 1020) if "No esperado" in m["text"]]
    debe(len(msj_ne) == 1 and [b["text"] for b in botones_de(msj_ne[0])] == ["Autorizar", "Rechazar"], "Carla recibe el no esperado con Autorizar / Rechazar")
    r = cc.get("/app/oficina/turno/" + t1)
    debe(r.status_code == 302 and loc(r).endswith("/app/oficina/" + rid), "la ficha del turno redirige a la de la REC")
    r5 = cc.get("/app/oficina/" + rid)
    html = r5.get_data(as_text=True)
    debe(r5.status_code == 200 and 'data-por-autorizar="1"' in html and 'name="decision" value="rechazado"' in html and 'placeholder="nota (opcional)"' in html and 'data-recibida="0"' in html and "RD$" not in html,
         "la ficha de oficina: el no esperado por autorizar con nota opcional; antes de recibida, sin recibido ni RD$ (%s; %s)"
         % (r5.status_code, [x for x in ('data-por-autorizar="1"', 'name="decision" value="rechazado"', 'placeholder="nota (opcional)"', 'data-recibida="0"') if x not in html] + (["RD$ en: " + html[max(0, html.find("RD$") - 80):html.find("RD$") + 20]] if "RD$" in html else [])))
    tg.llamadas.clear()
    tg.llega_boton(1020, msj_ne[0]["message_id"] if "message_id" in msj_ne[0] else 5, "rechazar_ne:" + ne["linea_id"], nombre="Carla")
    offset, _ = bot.una_vuelta()
    l2 = rec.linea(ne["linea_id"])
    resp = [c_ for m, c_ in tg.llamadas if m == "answerCallbackQuery"]
    debe(l2["autorizacion"] == "rechazado" and l2["comentario"] == "No esperado – rechazado por Compras (Carla) desde el bot" and resp and "el encargado lo devuelve en el conduce" in resp[-1]["text"].lower(),
         "rechazado sin nota desde el bot; el bot dice que el encargado lo devuelve en el conduce al confirmar (04/11) (%s)" % (resp[-1]["text"] if resp else ""))
    debe(rec.documentos(rid) == [] and not tg.documentos, "todavía no hay conduce: no se sabe cuánto llegó")
    avisador.despachar()
    debe(any("rechazado por usted" in e["text"] for e in tg.editados) and rav.eventos_abiertos(entidad="linea", entidad_id=ne["linea_id"]) == [], "el mensaje de Carla queda en gris (D2) y el evento cerrado")

    print("\n6. «Contando el estante» una sola vez; «recibiendo del camión»")
    tg.llamadas.clear()
    ex.tomar(rid, perfil("8"))
    ex.soltar(rid, perfil("8"))
    ex.tomar(rid, perfil("7"))
    avisador.despachar()
    cont = [m for m in enviados(tg) if "contando el estante" in m["text"]]
    debe(sorted(str(m["chat_id"]) for m in cont) == ["1020", "1040"] and "3 productos" in cont[0]["text"] and botones_de(cont[0])[0]["callback_data"] == "ver_oficina:" + rid,
         "«PLASTIFAR SA · contando el estante · 3 productos» a Carla y Marta una sola vez aunque el conteo se suelte y se vuelva a tomar")
    debe(not [m for m in enviados(tg, 1007) if "contando" in m["text"]], "Pedro no recibe la etapa")
    cp.post("/app/conteo/%s/iniciar" % rid, data={"csrf": tokp})
    r = cp.post("/app/conteo/%s/finalizar" % rid, data={"csrf": tokp, "c_1652": "50", "c_1248": "30", "c_5000": "0"})
    debe(r.status_code == 302 and rec.rec(rid)["estado"] == "Existencia cerrada", "Pedro cuenta el estante y cuadra")
    html = cc.get("/app/oficina/" + rid).get_data(as_text=True)
    debe('data-etapa="estante" data-estado="hecha"' in html and "por Pedro" in html and "stock" not in html.lower() and "Diferencia" not in html and "fisico" not in html.lower(),
         "la ficha de oficina dice que el estante se contó y por quién, sin cantidades ni diferencias")
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_1652": "478", "a_1652": "2", "foto_1652": (io.BytesIO(JPG), "a.jpg")}, content_type="multipart/form-data")
    avisador.despachar()
    recib = [m for m in enviados(tg) if "recibiendo del camión" in m["text"]]
    debe(r.status_code == 302 and sorted(str(m["chat_id"]) for m in recib) == ["1020", "1040"] and "factura F-1" in recib[0]["text"], "al guardar la primera línea: «recibiendo del camión · factura F-1» a la oficina")
    cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_1248": "320"})
    avisador.despachar()
    debe(len([m for m in enviados(tg) if "recibiendo del camión" in m["text"]]) == 2, "la segunda vez no se repite")

    print("\n7. «Recepción finalizada»: el conduce de devolución (lo devuelto y el no esperado rechazado), el RD$ a precio de la OC, el correo con adjuntos")
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "r_5000": "4", "s_1248": "devuelto", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    rr = rec.rec(rid)
    por_m = {l["master_id"]: l for l in rr["lineas"]}
    debe(r.status_code == 302 and rr["estado"] == "Recibida" and por_m["1652"]["costo_oc"] == 48.0 and por_m["1248"]["costo_oc"] == 1000.0 and por_m["5000"]["costo_oc"] is None,
         "Recibida; el costo de la OC quedó en las líneas (48 y 1000; la cuchara sin OC, sin precio)")
    debe(sum(1 for s in consultas if "d.Costo" in s) == 1, "el costo se leyó del SIC una sola vez (solo SELECT)")
    docs = rec.documentos(rid)
    debe(len(docs) == 1 and docs[0]["numero"] == 1 and docs[0]["tipo"] == "conduce_devolucion" and docs[0]["nombre"] == "DEV-101-000001.pdf" and docs[0]["folio"] == "DEV-101-000001" and docs[0]["mime"] == "application/pdf" and docs[0]["bytes"] > 1000
         and [(x["master_id"], x["cantidad"], x["clase"]) for x in docs[0]["lineas"]] == [("1248", 20.0, "devuelto"), ("5000", 4.0, "no_esperado")] and docs[0]["creado_por"] == "7",
         "un solo conduce (DEV-101-000001, 04/11) con las dos líneas que vuelven: 20 BANDEJA devueltas y 4 CUCHARA rechazadas")
    d = avisador.despachar()
    docs_tg = [x for x in tg.documentos if x["nombre"] == docs[0]["nombre"]]
    debe(sorted(str(x["chat_id"]) for x in docs_tg) == ["1007", "1020"] and all(x["tipo"] == "application/pdf" and x["disable_notification"] for x in docs_tg) and "2 productos vuelven en el camión" in docs_tg[0]["caption"]
         and "Llegó de más (no se recibe), No esperado rechazado por Compras" in docs_tg[0]["caption"] and docs_tg[0]["caption"].startswith("<b>Conduce de devolución DEV-101-000001 · "),
         "el conduce sale como documento, sin sonido, a Pedro (encargado, lo imprime) y a Carla (constancia)")
    fin = [m for m in enviados(tg) if "recepción finalizada" in m["text"]]
    debe(sorted(str(m["chat_id"]) for m in fin) == ["1020", "1040"] and "con sobrante: 1 producto" in fin[0]["text"] and botones_de(fin[0])[0]["callback_data"] == "ver_oficina:" + rid,
         "«PLASTIFAR SA · recepción finalizada · con sobrante: 1 producto» a Carla y Marta con [Ver]")
    cf = [x for x in correos_de("carla") if "finalizada" in x.lower()]
    cm_ = [x for x in correos_de("marta") if "finalizada" in x.lower()]
    debe(len(cf) == 1 and len(cm_) == 1 and rid in cf[0] and "Referencia" in cf[0] and "1,056.00" in cf[0] and "96.00" in cf[0] and "no recibido (volvió en el camión)" in cf[0] and "no esperado · rechazado" in cf[0] and "EMPRESA DE PRUEBA" in cf[0],
         "el correo «finalizada» a Carla y Marta: la REC para la Referencia, RD$ 1,056.00 faltante (22 × 48) y 96.00 averiado (2 × 48), lo devuelto y el no esperado")
    adj = adjuntos_de("carla")
    debe(len([a for a in adj if a.endswith(".pdf")]) == 1 and sum(1 for a in adj if a.startswith("averia_")) == 1 and sum(1 for a in adj if a.startswith("conduce_") and a.endswith(".jpg")) == 1 and sum(1 for a in adj if a.startswith("turno-")) == 2,
         "adjuntos del correo: la factura (foto de la puerta), la avería, el conduce firmado y el conduce de devolución en PDF (%s)" % adj)
    debe(correos_de("gloria") == [] and not enviados(tg, 1030) and not [x for x in tg.documentos if str(x["chat_id"]) == "1030"], "Gerencial: Gloria no recibió nada (ni Telegram ni correo)")
    debe(not [m for m in enviados(tg, 1007) if "finalizada" in m["text"]] and not [m for m in enviados(tg, 1008) if "finalizada" in m["text"]], "el almacén (Pedro, Ana) no recibe «recepción finalizada»")
    r = api(c, "get", "/api/v1/recs/%s/documentos/%s" % (rid, docs[0]["documento_id"]))
    debe(r.status_code == 200 and r.mimetype == "application/pdf" and r.data.startswith(b"%PDF") and r.headers["X-Sha256"] == docs[0]["sha256"], "la API entrega el PDF (n8n lo baja para adjuntarlo)")
    debe(c.get("/api/v1/recs/%s/documentos/%s" % (rid, docs[0]["documento_id"])).status_code == 401 and api(c, "get", "/api/v1/recs/REC-X/documentos/%s" % docs[0]["documento_id"]).status_code == 404, "sin clave 401; otra REC 404")
    for cli, quien in ((cc, "Carla"), (cp, "Pedro"), (ca, "Ana"), (cm, "Marta")):
        r = cli.get("/app/rec/%s/documento/%s" % (rid, docs[0]["documento_id"]))
        debe(r.status_code == 200 and r.data.startswith(b"%PDF") and "inline" in r.headers.get("Content-Disposition", ""), "%s descarga el conduce desde la mini app" % quien)
    html = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe('data-documentos="1"' in html and "Conduce de devoluci" in html and "/documento/" in html, "la ficha del almacén enseña el conduce para imprimirlo")
    html = cc.get("/app/oficina/" + rid).get_data(as_text=True)
    debe('data-etapa="finalizada" data-estado="hecha"' in html and 'data-etapa="conduce"' in html and 'data-recibida="1"' in html and "1,056.00" in html and "96.00" in html and 'data-copiar="%s"' % rid in html
         and 'data-entrada-erp="pendiente"' in html and "ponga" in html and 'data-documentos="1"' in html and "Autorizar" not in html and "Copiar" in html,
         "la ficha de oficina recibida: las etapas, el RD$, la REC con «Copiar», la entrada en el SIC pendiente, el conduce; nada por autorizar")
    debe('data-etapa="estante"' in html and "stock" not in html.lower() and "Diferencia" not in html and 'data-fotos="3"' in html, "sin conteos ni diferencias; las tres fotos (factura, avería, conduce)")

    print("\n8. El inicio de la oficina: «Por autorizar» y los camiones por etapa; el almacén sigue con el suyo")
    r = registrar(c, u101, datos(proveedor_id="8", factura="F-2"))
    t2 = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % t2, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % t2, data={"csrf": tokp, "proveedor_id": "8", "marcados": [], "no_esperados": "5000"})
    rid2 = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    html = cc.get("/app/").get_data(as_text=True)
    debe('data-por-autorizar="1"' in html and "CUCHARA SOPERA" in html and ("/app/oficina/" + rid2) in html and 'data-camiones-oficina' in html and 'data-grupo="finalizadas"' in html and 'data-grupo="contando"' in html
         and "Hoy en el 101" not in html and "Para usted ahora" in html,
         "Carla: «Por autorizar · 1 no esperado» arriba y los camiones de hoy por etapa (finalizadas, contando), sin el inicio del almacén")
    html_g = cg.get("/app/").get_data(as_text=True)
    debe("data-por-autorizar" not in html_g and "data-sin-tareas" in html_g and 'data-camiones-oficina' in html_g, "Gloria: nada por autorizar (no decide), los camiones sí")
    html_p = cp.get("/app/").get_data(as_text=True)
    debe("Hoy en el 101" in html_p and "data-camiones-oficina" not in html_p, "Pedro sigue con el inicio del almacén")
    debe("data-camiones-oficina" in c1.get("/app/?vista=oficina").get_data(as_text=True) and "Hoy en el 101" in c1.get("/app/").get_data(as_text=True), "el ADMIN ve la oficina con ?vista=oficina y su inicio sin él")
    ne2 = [l for l in rec.rec(rid2)["lineas"] if l["no_esperado"]][0]
    r = cc.post("/app/linea/%s/autorizar" % ne2["linea_id"], data={"csrf": tokc, "decision": "autorizado", "nota": "", "volver": "/app/oficina/" + rid2})
    debe(r.status_code == 302 and loc(r).startswith("/app/oficina/" + rid2) and "autorizado" in loc(r) and rec.linea(ne2["linea_id"])["autorizacion"] == "autorizado", "Carla autoriza desde la ficha de oficina y vuelve a ella")
    debe("data-por-autorizar" not in cc.get("/app/").get_data(as_text=True), "y ya no queda nada por autorizar")

    print("\n9. Las excepciones de etapa: rechazado sin OC y los turnos al cierre, solo a Compras")
    tg.llamadas.clear()
    r = registrar(c, u101, datos(proveedor_id="8", factura="F-3"))
    t3 = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % t3, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rechazar" % t3, data={"csrf": tokp, "nota": "Trae mercancía sin OC"})
    avisador.despachar()
    exc = [m for m in enviados(tg) if "rechazado sin OC" in m["text"]]
    debe(r.status_code == 302 and len(exc) == 1 and str(exc[0]["chat_id"]) == "1020" and "Trae mercanc" in exc[0]["text"] and botones_de(exc[0])[0]["callback_data"] == "ver_oficina_turno:" + t3,
         "«PLASTIFAR SA · rechazado sin OC · turno 3 · Trae mercancía sin OC» solo a Carla (Marta no), con [Ver]")
    html = cc.get("/app/oficina/turno/" + t3).get_data(as_text=True)
    debe('data-etapa="llego" data-estado="excepcion"' in html and "rechazado sin OC" in html, "la ficha de oficina del turno rechazado: la excepción en rojo")
    r = registrar(c, u101, datos(proveedor_id="8", factura="F-4"))
    t4 = r.get_json()["turno"]["id"]
    tg.llamadas.clear()
    n = at.cancelar_turnos_cierre("101", perfil("7"))
    avisador.despachar()
    canc = [m for m in enviados(tg) if "cancelado al cierre" in m["text"]]
    debe(n == 1 and len(canc) == 1 and str(canc[0]["chat_id"]) == "1020" and alm.obtener(t4)["estado_cola"] == "cancelado", "los turnos cancelados al cierre: «turno cancelado al cierre» solo a Carla")
    html = cc.get("/app/").get_data(as_text=True)
    debe('data-grupo="excepciones"' in html and html.count('data-etapa="excepciones"') == 2, "el inicio de la oficina los lista en «Excepciones» (el rechazado y el cancelado)")
    debe(not enviados(tg, 1030) and not [m for m in tg.enviados if str(m["chat_id"]) == "1030"], "Gerencial: Gloria sigue sin recibir nada")

print()
if fallas:
    print("BANCO DE OFICINA: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE OFICINA: todo en orden")
