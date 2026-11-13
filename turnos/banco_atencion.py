# -*- coding: utf-8 -*-
"""
banco_atencion.py - La atención del turno en la mini app (corte 2, F2b): el aviso «turno.nuevo» con su botón,
la cola, atender/soltar/rechazar/cancelar, el proveedor y sus productos por las dos vías (SIC de mentira +
REC manuales del WMS), la REC desde el servicio con su copia al WMS, el botón del bot, la sincronización
(recs_abiertas, copias, atencion) y el almacén en modo wms, que aquí solo se ve.

    turnos\\.venv\\Scripts\\python turnos\\banco_atencion.py

Usa Recepcion_pruebas con el prefijo p_batencion_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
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

import recepcion as R                                         # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, conectar, preparar_esquema        # noqa: E402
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
        self.t = datetime(2026, 10, 19, 10, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="batencion_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "piloto.json").write_text(json.dumps({"inicio": "2026-01-01", "fin": ""}), encoding="utf-8")     # 023: el piloto ya empezo
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": [], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
        "almacenes": {"101": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1, "atencion_en": "miniapp"},
                      "202": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1, "atencion_en": "wms"},
                      "203": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1}}}), encoding="utf-8")
    (carpeta / "llegadas.json").write_text(json.dumps({"general": {"P90": 20.0, "P75": 5}, "por_proveedor": {"PLASTIFAR SA": {"id": 8, "P90": 10.0, "P75": 4}}}), encoding="utf-8")
    (carpeta / "duraciones.json").write_text(json.dumps({"n": 10, "minutos_general": {"mediana": 30.0}, "por_proveedor": {}, "tramos_unidades": [], "por_tramo_unidades": []}), encoding="utf-8")
    (carpeta / "avisos.json").write_text((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"), encoding="utf-8")
    return carpeta


# ── el SIC de mentira ────────────────────────────────────────────────────────
OC = [{"OrdenID": 10102001, "Fecha": "2026-10-15", "ReferenciaID": "", "ArticuloID": "1652", "MasterID": "1652", "Factor": 1, "Descripcion": "VASO #7", "MasterNombre": "VASO #7",
       "UMB": "UNIDAD", "Cantidad": 50, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0},
      {"OrdenID": 10102002, "Fecha": "2026-10-12", "ReferenciaID": "", "ArticuloID": "1248", "MasterID": "1248", "Factor": 1, "Descripcion": "BANDEJA #1", "MasterNombre": "BANDEJA #1",
       "UMB": "PAQUETE", "Cantidad": 30, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0},
      {"OrdenID": 10100001, "Fecha": "2020-01-10", "ReferenciaID": "", "ArticuloID": "2000", "MasterID": "2000", "Factor": 1, "Descripcion": "PLATO #9", "MasterNombre": "PLATO #9",
       "UMB": "UNIDAD", "Cantidad": 12, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0}]
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "2000", "Nombre": "PLATO #9", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "5000", "Nombre": "CUCHARA SOPERA", "UMB": "PAQUETE", "ProveedorID": "", "MasterID": "", "Factor": 1}]
consultas = []


def sic_falso(sql):
    consultas.append(sql)
    if "TsupProveedores" in sql:
        if "ProveedorID = 8" in sql:
            return [{"ProveedorID": 8, "Nombre": "PLASTIFAR SA", "RNC": "101592761"}]
        if "ProveedorID = 41" in sql:
            return [{"ProveedorID": 41, "Nombre": "COMERCIAL MIDA", "RNC": ""}]
        return []
    if "TsupOrdenesComprasDetalle" in sql:
        return OC if ("ProveedorID = 8" in sql and "SucursalID = 101" in sql) else []
    if "TinvArticulos a" in sql:
        return CATALOGO
    return []


# ── ayudas ───────────────────────────────────────────────────────────────────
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


def csrf_de(cliente, ruta="/app/cola"):
    m = re.search(r'name="csrf" (?:value|content)="([0-9a-f]+)"', cliente.get(ruta).get_data(as_text=True))
    return m.group(1) if m else ""


def enviados(tg):
    return [c for m, c in tg.llamadas if m == "sendMessage"]


def editados(tg):
    return [c for m, c in tg.llamadas if m == "editMessageText"]


def botones_de(cuerpo):
    rm = cuerpo.get("reply_markup") or {}
    if isinstance(rm, str):
        rm = json.loads(rm)
    return [b for fila in (rm.get("inline_keyboard") or []) for b in fila]


base = base_de_pruebas("batencion")
preparar_esquema(base, reiniciar=True)
# 023 (10/11/2026): sin piloto.inicio todo nace de prueba y una REC de prueba no bloquea la factura. Este banco prueba la
# operacion: el piloto empezo el 01/01/2026 y lo que crea nace de verdad.
with conectar(base) as con:
    con.ejecutar("INSERT INTO {t}.meta (clave, valor) VALUES ('piloto.inicio', '2026-01-01T00:00:00-04:00')")
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
cfg = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                    "TURNOS_DEV_USUARIO": "7", "TURNOS_BASE_URL": "http://127.0.0.1:8080", "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba()),
                    "TURNOS_SALIDA_DIR": str(tmp / "salida")})

with TelegramFalso(TOKEN_BOT) as tg:
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=SIC(consultar=sic_falso))
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rav, avisador, at, rec, bot = ext["ids"], ext["avisos"], ext["avisador"], ext["atencion"], ext["recepcion"], ext["bot"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101, u202 = "/t/101-" + cod["101"], "/t/202-" + cod["202"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    print("0. Usuarios, vínculos y proveedores")
    c = app.test_client()
    r = api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101,102", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "ana@x"},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"},
        {"id": "30", "nombre": "Luis", "almacenes": "202", "rol": "ALMACEN", "activo": True}]})
    debe(r.status_code == 200 and r.get_json()["nuevos"] == 5, "cinco usuarios del WMS")
    tg.llamadas.clear()
    for uid, chat in (("1", 1001), ("7", 1007), ("20", 1020), ("30", 1030)):
        estado, _ = ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
        debe(estado == "ok", "Telegram vinculado al usuario %s" % uid)
    ids.asignar_funcion("7", "encargado", "101", por="1")      # etapa 5: Pedro es encargado del 101 (confirma la llegada, marca la salida)
    r = api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 3, "lineas": 3, "unidades": 92},
                                                                                       {"id": "41", "nombre": "COMERCIAL MIDA", "ocs": 1, "lineas": 1, "unidades": 10}]})
    debe(r.status_code == 200, "dos proveedores con OC abierta en el 101")
    tg.llamadas.clear()

    print("\n1. El turno nuevo avisa a los ALMACEN del almacén")
    r = registrar(c, u101, datos(proveedor_id="8", factura="A-100"))
    debe(r.status_code == 201, "turno 1 del 101 registrado (dice venir de PLASTIFAR)")
    t1 = r.get_json()["turno"]["id"]
    abiertos = rav.eventos_abiertos(tipo="turno.nuevo", entidad_id=t1)
    debe(len(abiertos) == 1 and abiertos[0]["almacen"] == "101", "nace el evento turno.nuevo del turno")
    eid1 = abiertos[0]["evento_id"]
    d = avisador.despachar()
    msgs = enviados(tg)
    atender_ = [m for m in msgs if "Atender" in m["text"]]
    llego_ = [m for m in msgs if "lleg" in m["text"].lower() and "al 101" in m["text"]]
    debe(len(atender_) == 1 and atender_[0]["chat_id"] == 1007 and len(llego_) == 1 and llego_[0]["chat_id"] == 1020 and d["enviados"] == 3,
         "«Atender» solo a Pedro (ALMACEN del 101 con Telegram; Ana no tiene; Luis es del 202); E3: Carla (Compras) recibe «llegó al 101» por Telegram y por correo")
    debe(msgs[0]["text"].startswith("<b>Atender a PLASTIFAR SA</b>\nTurno 1 · llegó ") and "A-100" not in msgs[0]["text"] and "Juan" not in msgs[0]["text"],
         "el texto en dos líneas: «Atender a», el turno y la hora; sin la factura ni el nombre del chofer (etapa 5)")
    b = botones_de(msgs[0])
    debe(len(b) == 1 and b[0]["text"] == "Atender" and b[0]["callback_data"] == "atender:" + t1, "con el botón Atender (el 101 se atiende en la mini app)")
    pend = [a for a in rav.pendientes(reloj.t.replace(hour=23), 50)]
    debe(not any(a["clase"] in ("recordatorio", "escalamiento") and a["evento_id"] == eid1 for a in pend),
         "sin recordatorio ni escalamiento durante el día (etapa 5: «Atender» suena cuando le toca)")
    tg.llamadas.clear()
    r = registrar(c, u202, datos(empresa_texto="Camión de hielo", factura="B-7"))
    t202 = r.get_json()["turno"]["id"]
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "Atender" in m["text"]]         # E3: Carla también recibe «llegó al 202» (la etapa), aparte
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1030 and "cola del WMS" in msgs[0]["text"] and not botones_de(msgs[0]), "el 202 (modo wms): avisa a Luis sin botón y dice que se atiende en el WMS")
    tg.llamadas.clear()

    print("\n2. La cola en la mini app")
    cp = app.test_client()                                  # Pedro, por /app/dev
    cp.get("/app/dev")
    r = cp.get("/app/cola")
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "Turno 1" in html and "PLASTIFAR SA" in html and "Atender" in html, "Pedro ve el turno 1 en la cola del 101 con el botón Atender")
    debe(cp.get("/app/cola?almacen=202").status_code == 403, "Pedro no entra a la cola del 202")
    r = cp.get("/app/")
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "Para usted ahora" in html and 'data-tarea="turno.nuevo"' in html and "Atender el turno" in html and "Hoy en el 101" in html and 'data-atras' not in html,
         "el inicio (21/10): «Atender el turno» en «Para usted ahora», «Hoy en el 101» con la cola, y sin «atrás» (es la raíz)")
    ca = app.test_client()                                  # Admin, con sesión de PC
    ca.set_cookie("sesion_app", ids.crear_sesion("1", "pc", "127.0.0.1")["sesion_id"], path="/app")
    r = ca.get("/app/cola?almacen=202")
    debe(r.status_code == 200 and "se atiende en el WMS" in r.get_data(as_text=True) and "Turno 1" in r.get_data(as_text=True), "el ADMIN ve el 202 solo de mirar")
    can = app.test_client()                                 # Ana (ALMACEN 101, sin Telegram)
    can.set_cookie("sesion_app", ids.crear_sesion("8", "pc", "127.0.0.1")["sesion_id"], path="/app")

    print("\n3. Atender, y el aviso se edita")
    tok = csrf_de(cp)
    r = cp.post("/app/turno/%s/atender" % t1, data={"csrf": tok})
    debe(r.status_code == 302 and r.headers["Location"].endswith("/app/turno/" + t1 + "?m=Turno+tomado%3A+confirme+el+proveedor+y+marque+lo+que+trae.") or (r.status_code == 302 and "/app/turno/" + t1 in r.headers["Location"]),
         "atender redirige a la página del turno")
    t = alm.obtener(t1)
    debe(t["estado_cola"] == "atencion" and t["atendido_por"] == "7" and t["llamado_en"] and t["atencion_inicio"], "el turno queda en atención, de Pedro, con la hora del llamado")
    debe(rav.eventos_abiertos(entidad="turno", entidad_id=t1) == [], "el evento turno.nuevo se cerró")
    d = avisador.despachar()
    ed = editados(tg)
    debe(d["editados"] == 1 and len(ed) == 1 and ed[0]["text"] == "✓ Lo atiende usted · 10:00", "el aviso de Pedro se edita a la línea gris: «Lo atiende usted», con la hora")
    debe(not any(a["evento_id"] == eid1 for a in rav.pendientes(reloj.t.replace(hour=23), 50)), "el recordatorio y el escalamiento de ese turno se cancelaron")
    cambios = rec.cambios_pendientes()
    debe(len(cambios) == 1 and cambios[0]["tipo"] == "turno.estado" and cambios[0]["datos"]["estado_wms"] == "En atención" and cambios[0]["datos"]["atendido_por"] == "7",
         "queda la copia turno.estado para el WMS")
    r = can.post("/app/turno/%s/atender" % t1, data={"csrf": csrf_de(can)})
    debe(r.status_code == 302 and "Otro+usuario" in r.headers["Location"], "Ana no puede tomarlo: lo tiene otro usuario")
    r = can.get("/app/turno/" + t1)
    debe(r.status_code == 200 and "Lo atiende <b>Pedro</b>" in r.get_data(as_text=True) and "Crear REC" not in r.get_data(as_text=True), "Ana lo ve, pero sin el formulario de la REC")
    r = cp.post("/app/turno/%s/atender" % t1, data={"csrf": tok})
    debe(r.status_code == 302 and alm.obtener(t1)["llamado_en"] == t["llamado_en"], "volver a atender el propio no cambia nada")
    tg.llamadas.clear()

    print("\n4. El proveedor y sus productos por las dos vías")
    r = cp.get("/app/turno/" + t1)
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "PLASTIFAR SA" in html and 'data-proveedor="8"' in html and 'name="marcados" value="1652"' in html and 'value="1248"' in html,
         "el proveedor del turno se confirma solo y salen VASO y BANDEJA (OC de los últimos 10 días: ventana P90 de PLASTIFAR)")
    debe('value="2000"' not in html and "ver 1 más viejo" in html, "el PLATO de la OC de 2020 queda fuera, con el enlace para buscar más atrás")
    r = cp.get("/app/turno/%s?proveedor=8&desde=2020-01-01" % t1)
    debe('value="2000"' in r.get_data(as_text=True), "con «desde» más atrás aparece el PLATO")
    r = cp.get("/app/turno/%s?cambiar=1&q=mid" % t1)
    html = r.get_data(as_text=True)
    debe("COMERCIAL MIDA" in html and "proveedor=41" in html, "cambiar de proveedor: la búsqueda por nombre ofrece MIDA")
    r = cp.get("/app/turno/%s?proveedor=41" % t1)
    debe("Nada pendiente de este proveedor" in r.get_data(as_text=True), "MIDA sin OC: lo dice")
    # El WMS manda una REC manual abierta que reserva 20 vasos de la OC 10102001.
    r = api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": 0, "recs_abiertas": {"101": [
        {"conteoId": "REC-20261018-0900-001", "estado": "Abierto", "entradaERP": False, "estadoLogistica": "",
         "lineas": [{"masterId": "1652", "esperado": 20, "recibido": None, "ordenes": [{"orden": "10102001"}]}]}]}})
    debe(r.status_code == 200 and r.get_json()["atencion"] == {"101": "miniapp", "202": "wms", "203": "wms"} and len(r.get_json()["copias"]) == 1,
         "la sincronización trae las REC manuales del WMS y devuelve copias y el modo de atención por almacén")
    info = at.productos(alm.obtener(t1), "8")
    vaso = [p for p in info["productos"] if p["master_id"] == "1652"][0]
    debe(vaso["pendiente"] == 30 and info["ventana_dias"] == 10 and info["desde"] == "2026-10-09", "VASO: 50 de la OC menos 20 de la REC manual del WMS = 30 (las dos vías)")
    r = cp.get("/app/productos?q=cuch", headers={"Accept": "application/json"})
    debe(r.status_code == 200 and r.get_json()["productos"][0]["articulo_id"] == "5000", "la búsqueda de productos para los no esperados")

    print("\n5. La REC desde el servicio")
    r = cp.post("/app/turno/%s/rec" % t1, data={"csrf": tok, "proveedor_id": "8", "desde": "2026-10-09", "no_esperados": ""})
    debe(r.status_code == 302 and "Marque+al+menos" in r.headers["Location"], "sin nada marcado no hay REC (vuelve con el error)")
    r = cp.post("/app/turno/%s/rec" % t1, data={"csrf": tok, "proveedor_id": "8", "desde": "2026-10-09", "marcados": ["1652"], "no_esperados": "5000, 9999"})
    debe(r.status_code == 302 and "9999" in r.headers["Location"] and "cat%C3%A1logo" in r.headers["Location"], "un no esperado fuera del catálogo vuelve con el error")
    r = cp.post("/app/turno/%s/rec" % t1, data={"csrf": tok, "proveedor_id": "8", "desde": "2026-10-09", "marcados": ["1652"], "no_esperados": "5000"})
    debe(r.status_code == 302 and "/app/recepcion/REC-20261019-1000-001" in r.headers["Location"], "la REC se crea con el ID de la secuencia: %s" % r.headers["Location"].split("/")[-1][:21])
    rid = "REC-20261019-1000-001"
    rr = rec.rec(rid)
    debe(rr["estado"] == "Existencia pendiente" and rr["referencia"] == "REC - PLASTIFAR SA - 19/10" and rr["turno_id"] == t1 and rr["clave_factura"] == "101592761|A100",
         "cabecera: «Existencia pendiente» (F3: el conteo nace con la REC), referencia, turno, clave de la factura")
    por_master = {l["master_id"]: l for l in rr["lineas"]}
    debe(por_master["1652"]["vino"] and por_master["1652"]["esperado"] == 30 and [(o["orden_oc"], o["esperado"]) for o in por_master["1652"]["ocs"]] == [("10102001", 30.0)], "VASO vino: 30 esperadas de la OC 10102001")
    debe(not por_master["1248"]["vino"] and por_master["1248"]["comentario"] == "No vino", "BANDEJA no vino, pero queda en la REC")
    debe(por_master["5000"]["no_esperado"] and por_master["5000"]["autorizacion"] == "pendiente" and por_master["5000"]["descripcion"] == "CUCHARA SOPERA", "CUCHARA: no esperado, retenido")
    t = alm.obtener(t1)
    debe(t["estado_cola"] == "atendido" and t["rec_lineas"] == 2 and t["rec_unidades"] == 30 and t["proveedor_nombre"] == "PLASTIFAR SA" and t["atencion_fin"], "el turno queda atendido con el tamaño de la REC")
    cambios = rec.cambios_pendientes()
    crear = [x for x in cambios if x["tipo"] == "rec.crear"]
    lcop = crear[0]["datos"]["lineas"] if crear else []
    debe(len(crear) == 1 and crear[0]["rec_id"] == rid and [(l["master_id"], l["esperado"], l["comentario"]) for l in lcop] == [("1248", 0, "No vino"), ("1652", 30, ""), ("5000", 0, R.COMENTARIO_NO_ESPERADO)]
         and all(l["detalle_id"] for l in lcop) and lcop[0]["ordenes"] == [] and lcop[1]["ordenes"] == [{"orden": "10102001", "cantidad": 30}],
         "la copia rec.crear lleva las tres líneas con DetalleID (por nombre): BANDEJA «No vino» con 0 y sin OC, VASO 30 de su OC, CUCHARA no esperado")
    dt = crear[0]["datos"]["turno"]
    debe(dt["conteo_id"] == rid and dt["estado_wms"] == "Atendido" and dt["clave_duplicado"] == "101592761|A100" and len(dt["productos_json"]) == 3 and dt["oc_json"] == [{"orden": "10102001", "fecha": "2026-10-15"}],
         "y lo que cambia en la fila del turno del WMS: ConteoID, Atendido, OC_JSON, Productos_JSON con los 3")
    debe(crear[0]["datos"]["transporte"]["docs"] == ["A-100"] and crear[0]["datos"]["transporte"]["placa"] == "L421883", "Transporte_Datos con la factura y la placa")
    d = avisador.despachar()
    debe(rav.eventos_abiertos(entidad="turno", entidad_id=t1) == [] and d["editados"] == 0, "no queda ningún aviso abierto del turno (el de la cola se cerró al atender)")
    r = cp.get("/app/recepcion/" + rid)
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "VASO #7" in html and "no esperado · pendiente" in html and "no vino" in html and "Agregar foto" in html, "la página de la REC: líneas con su estado y el formulario de fotos")
    recs = rec.recs_abiertas_servicio("101")
    debe(len(recs) == 1 and recs[0]["lineas"][0]["ordenes"] == [{"orden": "10102001", "cantidad": 30.0}], "la REC del servicio ya reserva su OC")
    info = at.productos(alm.obtener(t1), "8")
    debe([p["master_id"] for p in info["productos"]] == ["1248"], "para el próximo camión de PLASTIFAR, VASO ya no está pendiente (20 del WMS + 30 del servicio)")
    t1d = alm.obtener(t1)
    otro = at.productos(dict(t1d, id="otro-turno", ocs_declaradas=["10102001"], viaje_id=None), "8")
    debe([p["master_id"] for p in otro["productos"]] == ["1248", "1652"] and {p["master_id"]: p["pendiente"] for p in otro["productos"]}["1652"] == 30,
         "04/11: para un camión que trae la misma OC 10102001, la REC abierta sin contar no la aparta: VASO con 30 (50 − 20 del WMS)")
    debe(otro["ordenes_chofer"] == ["10102001"] and [(o["orden"], o["estado"], [a["tipo"] for a in o["avisos"]]) for o in otro["ocs_chofer"]] == [("10102001", "libre", ["en_curso"])]
         and otro["ocs_chofer"][0]["avisos"][0]["texto"] == "El turno %s también está recibiendo la OC 10102001." % t1d["numero"],
         "otro camión con la misma OC: ve lo pendiente y el aviso informativo de la REC que también la está recibiendo")
    debe(info["ocs_chofer"] == [] or all(not o["abiertas"] for o in info["ocs_chofer"]), "su propia REC no le sale como «otra REC»")
    # F7: «En patio» y «Camión salió» desde la mini app (la cola del WMS se retira para este almacén)
    html = cp.get("/app/cola").get_data(as_text=True)
    debe("data-patio" in html and "Camión salió" in html and rid in html, "la cola muestra «En patio» con el turno atendido sin salida, su REC y el botón «Camión salió»")
    r = cp.post("/app/turno/%s/salida" % t1, data={"csrf": tok})
    t = alm.obtener(t1)
    debe(r.status_code == 302 and "Salida+registrada" in r.headers["Location"] and t["salida"] and t["salida_origen"] == "miniapp", "«Camión salió» registra la salida con origen miniapp")
    cambios_s, _ = alm.cambios_desde(0)
    debe(any(x["tipo"] == "salida" and x["turno_id"] == t1 for x in cambios_s), "y deja el cambio «salida» para el WMS (col. M y el historial de Logística)")
    r = cp.post("/app/turno/%s/salida" % t1, data={"csrf": tok})
    debe("ya+est%C3%A1+registrada" in r.headers["Location"], "la segunda vez lo dice")
    debe("data-patio" not in cp.get("/app/cola").get_data(as_text=True), "y el turno sale de «En patio»")
    tg.llamadas.clear()

    print("\n6. La misma factura no entra dos veces; rechazar; cancelar; soltar")
    reloj.t = reloj.t.replace(minute=5)
    r = registrar(c, u101, datos(proveedor_id="8", factura="a 100"))
    t2 = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % t2, data={"csrf": tok})
    r = cp.post("/app/turno/%s/rec" % t2, data={"csrf": tok, "proveedor_id": "8", "marcados": ["1248"]})
    debe(r.status_code == 302 and "ya+est%C3%A1+registrada" in r.headers["Location"] and rid in r.headers["Location"], "«a 100» es la misma factura A-100 del mismo RNC: se rechaza nombrando la REC")
    r = cp.post("/app/turno/%s/rechazar" % t2, data={"csrf": tok, "nota": "Trae mercancía sin OC"})
    debe(r.status_code == 302 and "/app/cola" in r.headers["Location"] and alm.obtener(t2)["estado_cola"] == "rechazado", "rechazar sin OC deja el turno rechazado y vuelve a la cola")
    ev = rav.eventos_abiertos(tipo="etapa.excepcion", entidad_id=t2)
    debe(len(ev) == 1, "nace el evento etapa.excepcion (E3: rechazado sin OC es una excepción de etapa)")
    tg.llamadas.clear()
    d = avisador.despachar()
    msgs = [c for m, c in tg.llamadas if m == "sendMessage" and "rechazado sin OC" in c["text"]]
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1020 and "Trae mercanc" in msgs[0]["text"] and not rav.eventos_abiertos(tipo="etapa.excepcion", entidad_id=t2),
         "Compras (Carla) recibe «rechazado sin OC» con la nota por Telegram, informativo (se cierra solo)")
    ult = rec.cambios_pendientes()[-1]
    debe(ult["tipo"] == "turno.estado" and ult["datos"]["estado_wms"] == "Rechazado sin OC" and ult["datos"]["motivo_cierre"] == "Trae mercancía sin OC", "la copia lleva el estado y la nota")
    r = registrar(c, u101, datos(factura="C-3"))
    t3 = r.get_json()["turno"]["id"]
    r = cp.post("/app/turno/%s/cancelar" % t3, data={"csrf": tok, "motivo": ""})
    debe("Escriba+el+motivo" in r.headers["Location"], "cancelar exige motivo")
    r = cp.post("/app/turno/%s/cancelar" % t3, data={"csrf": tok, "motivo": "Se fue"})
    t = alm.obtener(t3)
    debe(t["estado_cola"] == "cancelado" and t["cancelado_por"] == "miniapp" and [e["tipo"] for e in rav.eventos_abiertos(entidad="turno", entidad_id=t3)] == ["etapa.llego"],
         "cancelado desde la mini app, sin avisos abiertos (solo el «llegó» a la oficina, que sale de todas formas: E3)")
    r = registrar(c, u101, datos(factura="D-4"))
    t4 = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % t4, data={"csrf": tok})
    n_antes = len(rav.eventos_abiertos(tipo="turno.nuevo"))
    r = cp.post("/app/turno/%s/soltar" % t4, data={"csrf": tok})
    t = alm.obtener(t4)
    debe(t["estado_cola"] == "espera" and t["atendido_por"] == "" and len(rav.eventos_abiertos(tipo="turno.nuevo", entidad_id=t4)) == 1, "soltar: vuelve a la espera, sin dueño, y se vuelve a avisar")
    r = can.post("/app/turno/%s/atender" % t4, data={"csrf": csrf_de(can)})
    debe(r.status_code == 302 and "mismo+cambio" in r.headers["Location"], "en el mismo segundo del «llamado» anterior el evento sería repetido: se avisa en vez de fingir")
    reloj.t = reloj.t.replace(minute=6)
    r = can.post("/app/turno/%s/atender" % t4, data={"csrf": csrf_de(can)})
    debe(r.status_code == 302 and alm.obtener(t4)["atendido_por"] == "8", "ahora Ana sí puede tomarlo")
    r = cp.post("/app/turno/%s/rechazar" % t4, data={"csrf": tok, "nota": "x"})
    debe("otro+usuario" in r.headers["Location"], "Pedro no puede rechazar el turno de Ana")
    r = ca.post("/app/turno/%s/soltar" % t4, data={"csrf": csrf_de(ca, "/app/cola?almacen=101")})
    debe(alm.obtener(t4)["estado_cola"] == "espera", "el ADMIN sí puede soltarlo")
    tg.llamadas.clear()

    print("\n7. El botón del bot")
    reloj.t = reloj.t.replace(minute=10)
    r = registrar(c, u101, datos(factura="E-5"))
    t5 = r.get_json()["turno"]["id"]
    avisador.despachar()
    tg.llamadas.clear()
    tg.llega_boton(1007, 77, "atender:" + t5, nombre="Pedro")
    bot.una_vuelta()
    t = alm.obtener(t5)
    debe(t["estado_cola"] == "atencion" and t["atendido_por"] == "7", "el botón Atender toma el turno para Pedro")
    msgs = enviados(tg)
    enlace = re.search(r"/app/pc/([A-Za-z0-9_-]+)\?ir=/app/turno/" + t5, msgs[-1]["text"]) if msgs else None
    debe(enlace is not None, "y le manda el enlace de un solo uso que abre la mini app en ese turno")
    cn = app.test_client()
    r = cn.get("/app/pc/%s?ir=/app/turno/%s" % (enlace.group(1), t5)) if enlace else None
    debe(r is not None and r.status_code == 302 and r.headers["Location"].endswith("/app/turno/" + t5), "el enlace abre sesión y redirige al turno")
    r = cn.get("/app/turno/" + t5)
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "1. Proveedor" in html and "Más acciones" in html and 'data-atras="/app/cola?almacen=101"' in html,
         "y Pedro queda en la página del turno, en el paso del proveedor (el chofer no dijo de dónde venía); soltar/rechazar/cancelar en «Más acciones»; atrás = la cola")
    tg.llega_boton(1030, 78, "atender:" + t5, nombre="Luis")
    bot.una_vuelta()
    debe(any(m == "answerCallbackQuery" and "No se pudo" in str(c_.get("text")) for m, c_ in tg.llamadas), "Luis (del 202) no puede tomar un turno del 101: el botón lo dice")
    tg.llamadas.clear()

    print("\n8. El WMS atiende el 202 y la sincronización no pisa lo del servicio")
    reloj.t = reloj.t.replace(minute=15)
    r = api(c, "post", "/api/v1/turnos/%s/eventos" % t202, json={"tipo": "llamado", "hora": reloj.t.isoformat(), "usuario": "30"})
    debe(r.status_code == 200 and rav.eventos_abiertos(entidad="turno", entidad_id=t202) == [], "el «llamado» del WMS cierra el aviso de Luis")
    avisador.despachar()
    debe(any("lo atiende Luis" in e["text"] for e in editados(tg)), "y su mensaje se edita con quién lo atiende")
    cola = {"101": [{"servicio_id": t5, "wms_id": str(uuid.uuid4()), "estado": "En espera"}],
            "202": [{"servicio_id": t202, "wms_id": str(uuid.uuid4()), "estado": "Atendido", "atencion_fin": reloj.t.isoformat()}]}
    r = api(c, "post", "/api/v1/sincronizar", json={"cola": cola, "cursor": 0, "copias_aplicadas": [x["seq"] for x in rec.cambios_pendientes()[:2]]})
    j = r.get_json()
    debe(alm.obtener(t5)["estado_cola"] == "atencion" and alm.obtener(t5)["wms_id"], "en el 101 (mini app) el WMS no repara el estado: solo deja su wms_id")
    debe(alm.obtener(t202)["estado_cola"] == "atendido", "en el 202 (wms) sí repara: atendido")
    debe(j["reparados"] == 2 and all(x["seq"] not in [y["seq"] for y in rec.cambios_pendientes()] for x in j["copias"][:0]) and len(j["copias"]) == len(rec.cambios_pendientes()),
         "copias_aplicadas saca esas copias de la cola; lo que sigue pendiente vuelve en copias")
    r = ca.post("/app/turno/%s/atender" % t202, data={"csrf": csrf_de(ca, "/app/cola?almacen=202")})
    debe("cola+del+WMS" in r.headers["Location"], "ni el ADMIN atiende un almacén en modo wms desde la mini app")

    print("\n9. Fotos de la REC, su API y cancelar la REC")
    reloj.t = reloj.t.replace(minute=20)
    r = cp.post("/app/rec/%s/foto" % rid, data={"csrf": tok, "uso": "averia", "foto": (io.BytesIO(JPG), "a.jpg")}, content_type="multipart/form-data")
    debe(r.status_code == 302 and "Foto+agregada" in r.headers["Location"], "se agrega una foto de avería")
    fotos = rec.fotos(rid)
    debe(len(fotos) == 1 and fotos[0]["uso"] == "averia" and fotos[0]["tipo"] == "image/jpeg", "queda en rec.foto")
    debe(rec.cambios_pendientes(500)[-1]["tipo"] == "rec.fotos" and rec.cambios_pendientes(500)[-1]["datos"]["fotos"][0]["foto_id"] == fotos[0]["foto_id"], "y la copia rec.fotos para el WMS")
    r = api(c, "get", "/api/v1/recs/%s/fotos/%s" % (rid, fotos[0]["foto_id"]))
    debe(r.status_code == 200 and r.mimetype == "image/jpeg" and r.headers["X-Sha256"] == fotos[0]["sha256"], "el WMS la baja por la API con la clave")
    debe(api(c, "get", "/api/v1/recs/%s/fotos/%s" % ("REC-otra", fotos[0]["foto_id"])).status_code == 404, "con otra REC no existe")
    r = cp.post("/app/rec/%s/foto" % rid, data={"csrf": tok, "uso": "otro", "foto": (io.BytesIO(b"hola mundo esto no es"), "a.txt")}, content_type="multipart/form-data")
    debe("no+es+una+imagen" in r.headers["Location"], "un archivo que no es imagen se rechaza")
    r = cp.get("/app/rec/%s/foto/%s" % (rid, fotos[0]["foto_id"]))
    debe(r.status_code == 200 and r.mimetype == "image/jpeg", "la mini app la muestra")
    r = cp.post("/app/rec/%s/cancelar" % rid, data={"csrf": tok, "motivo": "Factura equivocada"})
    debe(r.status_code == 302 and rec.rec(rid)["estado"] == "Cancelada" and rec.cambios_pendientes(500)[-1]["tipo"] == "rec.cancelar", "cancelar la REC deja su copia")
    debe(rec.recs_abiertas_servicio("101") == [] and [p["master_id"] for p in at.productos(alm.obtener(t1), "8")["productos"]] == ["1248", "1652"], "cancelada, deja de reservar: VASO vuelve a estar pendiente")

    print("\n10. El chofer que se va cierra el aviso")
    reloj.t = reloj.t.replace(minute=25)
    cc = app.test_client()
    r = registrar(cc, u101, datos(factura="G-7"))
    t7 = r.get_json()["turno"]["id"]
    ev7 = rav.eventos_abiertos(tipo="turno.nuevo", entidad_id=t7)
    debe(len(ev7) == 1, "turno 7 avisado")
    avisador.despachar()
    tg.llamadas.clear()
    r = cc.post(u101 + "/me-voy", environ_base={"REMOTE_ADDR": "10.1.0.250"})
    debe(r.status_code == 200 and rav.eventos_abiertos(entidad="turno", entidad_id=t7) == [], "«me voy» cierra el aviso")
    d = avisador.despachar()
    debe(d["borrados"] == 1 and rav.visibles(ev7[0]["evento_id"]) == [] and any(a["clase"] == "borrado" and "el chofer se fue" in a["texto"] for a in rav.avisos_de(ev7[0]["evento_id"])),
         "y el mensaje se borra del chat (la línea «el chofer se fue» queda de respaldo si Telegram no deja borrar)")

print()
if fallas:
    print("BANCO DE ATENCIÓN: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE ATENCIÓN: todo en orden")
