# -*- coding: utf-8 -*-
"""
banco_llegada.py - La llegada (corte 2, F5): las reglas puras (bloqueo, captura a ciegas, la entrega, el reparto por OC),
el no esperado que Compras autoriza o rechaza, el bloqueo hasta que el conteo de existencia termina, el aviso «llegada
lista», la captura con averías (foto obligatoria) y el conduce, la entrega incompleta (aviso a Compras) y la entrega con
sobrante (retenido hasta que Compras decida), las copias rec.llegada / rec.entrega / rec.no_esperado y la reserva de la
OC por lo recibido.

    turnos\\.venv\\Scripts\\python turnos\\banco_llegada.py

Usa Recepcion_pruebas con el prefijo p_bllegada_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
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

import llegada as L                                           # noqa: E402
import recepcion as R                                         # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, conectar, preparar_esquema  # noqa: E402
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
tmp = Path(tempfile.mkdtemp(prefix="bllegada_"))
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
    return carpeta


OC = []
siguiente_oc = [10102001]
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "5000", "Nombre": "CUCHARA SOPERA", "UMB": "PAQUETE", "ProveedorID": "", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}, {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.47458}, {"ArticuloID": "1248", "CostoUltimo": 1022.3488}, {"ArticuloID": "5000", "CostoUltimo": 10.0}]


def sic_falso(sql):
    if "TsupProveedores" in sql:
        return [{"ProveedorID": 8, "Nombre": "PLASTIFAR SA", "RNC": "101592761"}] if "ProveedorID = 8" in sql else []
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


def enviados(tg):
    return [c for m, c in tg.llamadas if m == "sendMessage"]


def editados(tg):
    return [c for m, c in tg.llamadas if m == "editMessageText"]


def botones_de(cuerpo):
    rm = cuerpo.get("reply_markup") or {}
    if isinstance(rm, str):
        rm = json.loads(rm)
    return [b for fila in (rm.get("inline_keyboard") or []) for b in fila]


def loc(r):
    return r.headers.get("Location", "")


print("1. Las reglas puras")
debe(L.habilitada([])[0] and L.habilitada([{"conteo_id": "R", "numero": 1, "estado": "Finalizado"}])[0], "sin conteo, o con el conteo Finalizado, la llegada se puede contar")
debe(not L.habilitada([{"conteo_id": "R", "numero": 1, "estado": "Iniciado"}])[0] and "Falta terminar" in L.habilitada([{"conteo_id": "R", "numero": 1, "estado": "Iniciado"}])[1], "con el conteo iniciado, no")
debe(L.habilitada([{"conteo_id": "R", "numero": 1, "estado": "Con diferencia"}, {"conteo_id": "T", "numero": 2, "estado": "Por tomar"}])[0], "con el recuento por tomar, sí: el recuento no frena la llegada (29/10)")
debe(not L.habilitada([{"conteo_id": "R", "numero": 1, "estado": "Iniciado"}, {"conteo_id": "T", "numero": 2, "estado": "Finalizado"}])[0], "manda el conteo del estante (el primero de la cadena)")
debe(L.habilitada([{"conteo_id": "R", "numero": 1, "estado": "Recontado"}, {"conteo_id": "T", "numero": 2, "estado": "En investigación"}])[0], "con el recuento en investigación, sí: nada frena la recepción")
lineas = [{"master_id": "1652", "descripcion": "VASO", "esperado": 500, "vino": True, "no_esperado": False}, {"master_id": "1248", "descripcion": "BANDEJA", "esperado": 300, "vino": True, "no_esperado": False},
          {"master_id": "5000", "descripcion": "CUCHARA", "esperado": 0, "vino": True, "no_esperado": True}, {"master_id": "2000", "descripcion": "PLATO", "esperado": 12, "vino": False, "no_esperado": False}]
cap = L.capturar({"r_1652": "480", "a_1652": "5", "r_1248": "", "r_5000": "0"}, lineas)
debe(cap["capturas"] == {"1652": {"recibido": 480, "averiado": 5}, "5000": {"recibido": 0, "averiado": 0}} and cap["sin_tocar"] == ["1248", "2000"], "captura: recibido y averiado; vacío es no contado; 0 cuenta")
debe("no puede ser más" in L.capturar({"r_1652": "10", "a_1652": "11"}, lineas)["errores"][0] and "negativas" in L.capturar({"r_1652": "-1"}, lineas)["errores"][0], "averiado > recibido y negativos se rechazan")
ev = L.evaluar_entrega([dict(lineas[0], recibido=480, averiado=5), dict(lineas[1], recibido=300, averiado=0), dict(lineas[2], recibido=0), lineas[3]], "incompleta")
debe(ev["tipo"] == "incompleta" and len(ev["faltantes"]) == 1 and ev["faltantes"][0]["falta"] == 20 and ev["totales"] == {"esperado": 800, "recibido": 780, "averiado": 5} and ev["diferencia_global"] == -20 and not ev["errores"],
     "480 de 500: incompleta; totales sin la «no vino»; el no esperado no cuenta como sobrante")
debe(L.evaluar_entrega([dict(lineas[0], recibido=480), dict(lineas[1], recibido=300)], "completa")["errores"] == [], "21/10: el servicio clasifica y no discute lo que el encargado marcó")
ev2 = L.evaluar_entrega([dict(lineas[0], recibido=520), dict(lineas[1], recibido=300)], "sobrante")
debe(ev2["tipo"] == "sobrante" and ev2["sobrantes"][0]["sobrante"] == 20 and ev2["diferencia_global"] == 20, "520 de 500: con sobrante de 20")
debe(L.evaluar_entrega([dict(lineas[0], recibido=500), dict(lineas[1], recibido=300)], "completa")["tipo"] == "completa", "todo cuadra: completa")
err = L.validar_confirmacion([dict(lineas[0], recibido=None), dict(lineas[1], recibido=300, averiado=2)], set(), "incompleta", False)
debe(len(err) == 3 and err[0].startswith("Faltan 1") and "foto" in err[1] and "conduce" in err[2], "todo contado, avería con foto, conduce si no es completa")
debe(L.validar_confirmacion([dict(lineas[1], recibido=300, averiado=2)], {"1248"}, "completa", False) == [], "con la foto y completa, sin conduce, vale")
# 21/10: lo que llega de más lo decide el almacén en la puerta
ev3 = L.evaluar_entrega([dict(lineas[0], recibido=520), dict(lineas[1], recibido=280)])
debe(L.decisiones_sobrante({"s_1652": "bonificacion"}, ev3["sobrantes"]) == {"1652": "bonificacion"} and L.decisiones_sobrante({"s_1652": "otra"}, ev3["sobrantes"]) == {}, "la decisión del sobrante se lee por producto: bonificación o devuelto")
e3 = L.validar_confirmacion([dict(lineas[0], recibido=520), dict(lineas[1], recibido=280)], set(), ev3, False, {})
debe(len(e3) == 2 and "bonificación" in e3[0] and e3[1] == "Falta mercancía en 1 producto(s): agregue la foto del conduce firmado.", "sin decidir el sobrante lo pide; con faltante pide el conduce como instrucción")
ev4 = L.evaluar_entrega([dict(lineas[0], recibido=520), dict(lineas[1], recibido=300)])
debe(L.validar_confirmacion([dict(lineas[0], recibido=520), dict(lineas[1], recibido=300)], set(), ev4, False, {"1652": "bonificacion"}) == [], "bonificación sin faltante: no hace falta conduce")
e4 = L.validar_confirmacion([dict(lineas[0], recibido=520), dict(lineas[1], recibido=300)], set(), ev4, False, {"1652": "devuelto"})
debe(len(e4) == 1 and e4[0] == "Vuelve mercancía en 1 producto(s): agregue la foto del conduce firmado.", "lo que vuelve en el camión sí lleva conduce")
ap = L.aplicar_sobrantes(ev3, {"1652": "devuelto"})
debe(ap["1652"] == {"sobrante": 20, "tipo": "devuelto", "recibido": 500}, "devuelto: se reciben 500, los 20 vuelven")
debe(L.aplicar_sobrantes(ev3, {"1652": "bonificacion"})["1652"]["recibido"] == 520 and L.totales_finales(ev3, ap)["recibido"] == 780, "bonificación: entran los 520; lo devuelto no cuenta en los totales")
debe("vuelven en el camión" in L.resumen_confirmacion(ev3, ap) and "Compras la registra como oferta" in L.resumen_confirmacion(ev3, L.aplicar_sobrantes(ev3, {"1652": "bonificacion"})), "los textos de la confirmación")
rep = L.repartir_recibido(480, [{"orden_oc": "B", "fecha_oc": "2026-09-01", "esperado": 200}, {"orden_oc": "A", "fecha_oc": "2026-07-01", "esperado": 300}])
debe(rep == [{"orden_oc": "A", "recibido": 300}, {"orden_oc": "B", "recibido": 180}], "lo recibido se reparte de la OC más vieja a la más nueva")
debe(L.repartir_recibido(520, [{"orden_oc": "A", "fecha_oc": "2026-07-01", "esperado": 500}]) == [{"orden_oc": "A", "recibido": 520}], "lo que sobra va a la última OC")
# 04/11: lo esperado al confirmar baja en lo que otra REC de la misma OC contó o recibió después de crear esta; nunca sube
mia = [{"linea_id": "X1", "master_id": "1652", "esperado": 150, "ocs": [{"orden_oc": "A", "fecha_oc": "2026-07-01", "esperado": 100}, {"orden_oc": "B", "fecha_oc": "2026-09-01", "esperado": 50}]},
       {"linea_id": "X2", "master_id": "5000", "esperado": 0, "no_esperado": True, "ocs": []}]
ocs_y = [{"orden_oc": "A", "fecha_oc": "2026-07-01", "esperado": 100, "recibido": 70}]
otras = [{"estado": "Recibida", "llegada_iniciada_en": "2026-11-04 10:05:00-04:00", "lineas": [{"master_id": "1652", "vino": True, "recibido": 70, "ocs": ocs_y}]},
         {"estado": "Llegada en curso", "llegada_iniciada_en": "2026-11-04T10:20:00-04:00", "lineas": [{"master_id": "1652", "vino": True, "recibido": 120,
          "ocs": [{"orden_oc": "A", "fecha_oc": "2026-07-01", "esperado": 100}, {"orden_oc": "B", "fecha_oc": "2026-09-01", "esperado": 50}]}]},
         {"estado": "Recibida", "llegada_iniciada_en": "2026-11-04 09:00:00-04:00", "lineas": [{"master_id": "1652", "vino": True, "recibido": 30, "ocs": [dict(ocs_y[0], recibido=30)]}]},
         {"estado": "Cancelada", "llegada_iniciada_en": "2026-11-04 10:30:00-04:00", "lineas": [{"master_id": "1652", "vino": True, "recibido": 9, "ocs": [dict(ocs_y[0], recibido=9)]}]}]
vig = L.esperado_vigente(mia, otras[:1], "2026-11-04 10:00:00-04:00")
debe(vig == {"X1": {"antes": 150, "esperado": 80, "ocs": {"A": 30, "B": 50}}}, "otra REC recibió 70 de la OC A después de crear esta: lo esperado baja de 150 a 80 (%s)" % vig)
vig = L.esperado_vigente(mia, otras, "2026-11-04 10:00:00-04:00")
debe(vig["X1"]["ocs"] == {"A": 0, "B": 30} and vig["X1"]["esperado"] == 30,
     "con otra abierta que contó 120 (100 a la A y 20 a la B, de la más vieja a la más nueva): A en 0 y B en 30; la de antes de crear esta y la cancelada no cuentan")
debe(L.esperado_vigente(mia, otras[2:], "2026-11-04 10:00:00-04:00") == {} and L.esperado_vigente(mia, [], "2026-11-04 10:00:00-04:00") == {},
     "lo que otra REC recibió antes de crear esta ya estaba descontado: nada baja")

base = base_de_pruebas("bllegada")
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
    ids, rav, avisador, rec, bot, ex, rb = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["existencia"], ext["recibo"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    print("\n2. Usuarios; la REC con un no esperado que Compras autoriza")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("20", 1020)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("7", "encargado", "101", por="1")      # etapa 5: Pedro es encargado del 101 (confirma la llegada, marca la salida)
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800}]})
    cp = app.test_client(); cp.get("/app/dev"); tokp = csrf_de(cp)                                       # Pedro
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    ca = app.test_client(); ca.set_cookie("sesion_app", sesion("8"), path="/app"); toka = csrf_de(ca)     # Ana
    cc = app.test_client(); cc.set_cookie("sesion_app", sesion("20"), path="/app"); tokc = csrf_de(cc)    # Carla
    perfil_a = ids.perfil("8")

    def mas_oc():
        for aid, nombre, umb, cant in (("1652", "VASO #7", "UNIDAD", 500), ("1248", "BANDEJA #1", "PAQUETE", 300)):
            OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-10-16", "ReferenciaID": "", "ArticuloID": aid, "MasterID": aid, "Factor": 1, "Descripcion": nombre, "MasterNombre": nombre,
                       "UMB": umb, "Cantidad": cant, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
            siguiente_oc[0] += 1
        sic.olvidar("oc|")

    def nueva_rec(factura, marcados, no_esperados=""):
        mas_oc()
        r = registrar(c, u101, datos(proveedor_id="8", factura=factura))
        tid = r.get_json()["turno"]["id"]
        cp.post("/app/turno/%s/atender" % tid, data={"csrf": tokp})
        r = cp.post("/app/turno/%s/rec" % tid, data={"csrf": tokp, "proveedor_id": "8", "marcados": marcados, "no_esperados": no_esperados})
        return re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)

    def existencia_limpia(rid, capt):
        ex.tomar(rid, perfil_a)
        ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
        return ca.post("/app/conteo/%s/finalizar" % rid, data=dict({"csrf": toka}, **capt))

    tg.llamadas.clear()
    rid = nueva_rec("L-1", ["1652", "1248"], "5000")
    ne = [l for l in rec.rec(rid)["lineas"] if l["no_esperado"]][0]
    ev_ne = rav.eventos_abiertos(tipo="no_esperado.autorizar", entidad_id=ne["linea_id"])
    debe(len(ev_ne) == 1, "el no esperado (CUCHARA) nace retenido y avisado a Compras")
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "No esperado" in m["text"]]
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1020 and [b["text"] for b in botones_de(msgs[0])] == ["Autorizar", "Rechazar"], "Carla (COMPRAS) lo recibe con Autorizar / Rechazar")
    r = cp.post("/app/linea/%s/autorizar" % ne["linea_id"], data={"csrf": tokp, "decision": "autorizado"})
    debe("No+tiene+permiso" in loc(r), "Pedro no autoriza no esperados")
    tg.llamadas.clear()
    tg.llega_boton(1020, 3, "autorizar_ne:" + ne["linea_id"], nombre="Carla")
    offset, _ = bot.una_vuelta()
    l2 = rec.linea(ne["linea_id"])
    debe(l2["autorizacion"] == "autorizado" and l2["autorizado_por"] == "20" and l2["comentario"] == "No esperado – autorizado por Compras (Carla) desde el bot", "Carla lo autoriza desde el botón; el comentario dice que fue desde el bot (E3)")
    cop = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "rec.no_esperado"]
    debe(len(cop) == 1 and cop[0]["datos"]["lineas"][0]["detalle_id"] == ne["linea_id"] and "autorizado" in cop[0]["datos"]["lineas"][0]["comentario"], "la copia rec.no_esperado lleva el comentario al Detalle")
    debe(rav.eventos_abiertos(entidad="linea", entidad_id=ne["linea_id"]) == [], "el aviso se cerró")

    print("\n3. La llegada está bloqueada hasta que el conteo de existencia termine")
    r = cp.get("/app/llegada/" + rid)
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "Falta terminar el conteo del estante" in html and 'name="r_1652"' not in html, "la página lo dice y no deja contar")
    r = cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_1652": "1"})
    debe("Falta+terminar" in loc(r), "guardar tampoco")
    html = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe('data-paso="camion" data-estado="bloqueado"' in html and "Falta terminar el conteo" in html and 'data-paso-actual="estante"' in html, "la ficha muestra la llegada bloqueada y el estante como paso actual")
    r = cp.get("/app/llegadas?almacen=101")
    debe(r.status_code == 200 and rid in r.get_data(as_text=True) and "Falta terminar" in r.get_data(as_text=True), "la lista de llegadas la muestra con su bloqueo")
    tg.llamadas.clear()
    r = existencia_limpia(rid, {"c_1652": "50", "c_1248": "30", "c_5000": "0"})
    debe(rec.rec(rid)["estado"] == "Existencia cerrada", "Ana cuenta la existencia y cuadra: la REC queda «Existencia cerrada»")
    ev = rav.eventos_abiertos(tipo="llegada.lista", entidad_id=rid)
    debe(len(ev) == 1, "nace «Llegada lista para contar»")
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "Contar lo que baja de" in m["text"]]
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1007 and botones_de(msgs[0])[0]["callback_data"] == "llegada:" + rid, "a Pedro, que atendió el turno, con «Contar llegada»")
    tg.llamadas.clear()
    tg.llega_boton(1007, 4, "llegada:" + rid, nombre="Pedro")
    offset, _ = bot.una_vuelta(offset)
    debe(any("/app/pc/" in m["text"] and ("ir=/app/llegada/" + rid) in m["text"] for m in enviados(tg)), "el botón manda el enlace a la llegada")

    print("\n4. La captura a ciegas, las averías con foto y la entrega incompleta")
    html = cp.get("/app/llegada/" + rid).get_data(as_text=True)
    debe('name="r_1652"' in html and 'name="a_1652"' in html and 'name="foto_1652"' in html and 'name="conduce"' in html and 'value="500"' not in html and ">500<" not in html and "L-1" not in html,
         "la pantalla pide recibido, averiado y foto por producto, y el conduce; sin esperado ni factura")
    # F7: el rótulo, el contador, los campos vacíos, el guardado por línea en JSON y los ceros sin mirar el esperado
    debe('class="rotulo camion"' in html and 'id="contador"' in html and html.count("data-producto") == 3 and html.count('data-estado="sin_contar"') == 3 and 'inputmode="decimal"' in html
         and "Guardar y siguiente" in html and "Confirmar recibido" in html, "F7: CAMIÓN · llegada, contador, tres productos sin contar, Guardar y siguiente, Confirmar recibido")
    orden = re.findall(r'data-producto data-m="([^"]+)"', html)
    debe(sorted(orden[:2]) == ["1248", "1652"] and orden[2:] == ["5000"] and "paso aparte" not in html and "data-sin-oc" not in html and "· sin OC (autorizado)" in html,
         "04/11: el no esperado (CUCHARA) va en la misma lista, después de lo de la OC y con su etiqueta «sin OC», no en un paso aparte (%s)" % orden)
    r = cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_1652": "480", "a_1652": "600"}, headers={"X-Requested-With": "fetch"})
    debe(r.status_code == 400 and r.get_json()["ok"] is False and "averiado" in r.get_json()["error"], "por fetch, un averiado mayor que lo recibido vuelve como JSON de error")
    r = cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_5000": "0"}, headers={"X-Requested-With": "fetch"})
    j = r.get_json()
    debe(r.status_code == 200 and j["ok"] and j["guardadas"] == ["5000"] and j["contados"] == 1 and j["total"] == 3 and j["ceros"] == ["5000"] and j["estado"] == "Llegada en curso",
         "guardar una línea por fetch: JSON con contados, total, ceros y el estado (%s)" % j)
    html = cp.get("/app/llegada/" + rid).get_data(as_text=True)
    debe('data-m="5000" data-estado="cero" data-contado="1" data-cero="1"' in html and 'data-m="1652" data-estado="sin_contar"' in html, "la línea en cero queda marcada en la pantalla sin mirar el esperado; las otras siguen sin contar")
    r = cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_1652": "480", "a_1652": "5"})
    debe("Avance+guardado" in loc(r) and rec.rec(rid)["estado"] == "Llegada en curso", "guardar el avance pone la REC en «Llegada en curso»")
    l = {x["master_id"]: x for x in rec.rec(rid)["lineas"]}
    debe(l["1652"]["recibido"] == 480 and l["1652"]["averiado"] == 5 and l["1652"]["recibido_por"] == "7", "VASO: 480 recibidas, 5 averiadas")
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "tipo_entrega": "completa"})
    e = loc(r)
    debe("Faltan+1+producto" in e and "foto" in e, "confirmar sin terminar: falta un producto (la cuchara ya quedó en 0 por el guardado por línea) y la foto de la avería")
    rs = cp.post("/app/llegada/%s/resumen" % rid, data={"csrf": tokp}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(rs["ok"] and rs["sin_contar"] == ["BANDEJA #1"] and rs["sin_foto"] == ["VASO #7"] and [f["master_id"] for f in rs["faltantes"]] == ["1652"] and "falta" not in rs["faltantes"][0] and rs["conduce_requerido"] and not rs["conduce_ya"] and rs["ceros"] == ["5000"],
         "el resumen antes de confirmar: qué falta por contar, qué avería sin foto, en qué falta mercancía (sin la cantidad), el conduce requerido y los ceros")
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "r_1248": "300", "r_5000": "0", "tipo_entrega": "completa", "foto_1652": (io.BytesIO(JPG), "av.jpg")}, content_type="multipart/form-data")
    debe("Falta+mercanc" in loc(r) and "agregue+la+foto+del+conduce" in loc(r) and "no+cuadra" not in loc(r), "con la foto y todo contado: el servicio no discute lo marcado; pide el conduce como instrucción")
    fotos = rec.fotos(rid)
    debe(len(fotos) == 1 and fotos[0]["uso"] == "averia" and fotos[0]["linea_id"] == l["1652"]["linea_id"], "la foto de la avería quedó guardada en la línea")
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "tipo_entrega": "incompleta"})
    debe("conduce" in loc(r), "incompleta sin el conduce: no")
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "tipo_entrega": "incompleta", "nota": "Faltaron 20 vasos", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    debe(r.status_code == 302 and "/app/recepcion/" + rid in loc(r) and "Entrega+incompleta" in loc(r), "con el conduce: recibida, incompleta")
    rr = rec.rec(rid)
    e = rec.entrega(rid)
    debe(rr["estado"] == "Recibida" and rr["recibida_por"] == "7" and e["tipo"] == "incompleta" and e["faltantes"] == 1 and e["nota"] == "Faltaron 20 vasos" and e["foto_conduce_id"], "la REC «Recibida» con su entrega")
    ocs = {x["master_id"]: x["ocs"] for x in rr["lineas"]}
    debe(ocs["1652"][0]["recibido"] == 480 and ocs["1248"][0]["recibido"] == 300, "lo recibido se repartió por OC")
    cop = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "rec.llegada"]
    d = cop[0]["datos"]
    debe(len(cop) == 1 and sorted((x["master_id"], x["recibido"], x["averiado"]) for x in d["lineas"]) == [("1248", 300, 0), ("1652", 480, 5), ("5000", 0, 0)] and d["docs_extra"] == ["conduce"],
         "la copia rec.llegada: Q y K por línea y el conduce en los documentos")
    h = d["historial"]
    debe(h["usuario"] == "Pedro (mini app)" and h["documentos"] == "L-1, conduce" and h["total_esperado"] == 800 and h["total_recibido"] == 780 and h["diferencia_global"] == -20 and h["total_averias"] == 5 and h["proveedor"] == "PLASTIFAR SA",
         "y la fila del historial de Logística con sus 16 columnas")
    debe(rav.eventos_abiertos(entidad="recepcion", entidad_id=rid, tipo="llegada.lista") == [], "el aviso de la llegada se cerró")
    dd = avisador.despachar()
    correos = [c.read_text(encoding="utf-8") for c in (tmp / "salida").glob("correo_carla*.html")]
    fin = [c for c in correos if "finalizada" in c.lower()]
    debe(len(fin) == 1 and "incompleta" in fin[0].lower() and rid in fin[0] and "Referencia" in fin[0] and any("lleg" in c and rid not in c for c in correos),
         "Compras recibe por correo «llegó» (al registrarse el turno, aunque Pedro lo atendiera antes de que saliera) y «recepción finalizada (incompleta)» con la REC para la Referencia (E3) (%d correos, %d finalizada)"
         % (len(correos), len(fin)))
    html = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe("Entrega <b>incompleta</b>" in html and "recibido 480" in html and "averiado 5" in html, "la REC muestra la entrega y lo recibido")
    html = cp.get("/app/llegada/" + rid).get_data(as_text=True)
    debe("Recibida" in html and 'name="r_1652"' not in html, "la llegada ya no se edita")

    print("\n5. Lo que llega de más lo decide el almacén en la puerta (21/10): bonificación entra; si no, no se recibe")
    reloj.t = reloj.t.replace(minute=20)
    rid2 = nueva_rec("L-2", ["1652"])
    existencia_limpia(rid2, {"c_1652": "50"})
    tg.llamadas.clear()
    # La REC 1 quedó recibida con 480 de 500: libera 20 de su OC (las dos vías), así que esta REC espera 520. Llegan 540.
    vaso2 = [x for x in rec.rec(rid2)["lineas"] if x["master_id"] == "1652"][0]
    debe(vaso2["esperado"] == 520, "la REC 2 espera 520 vasos: los 500 de la OC nueva y los 20 que la REC 1 no recibió")
    r = cp.post("/app/llegada/%s/confirmar" % rid2, data={"csrf": tokp, "r_1652": "540"})
    debe("bonificaci%C3%B3n" in loc(r) and "no+se+recibe" in loc(r), "540 de 520 sin decidir: pide decir si es bonificación o si no se recibe")
    rs = cp.post("/app/llegada/%s/resumen" % rid2, data={"csrf": tokp}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(rs["sobrantes"] == [{"master_id": "1652", "descripcion": "VASO #7", "sobrante": 20}] and rs["faltantes"] == [] and not rs["conduce_requerido"], "el resumen dice que llegaron 20 de más del VASO y que, sin faltante, el conduce depende de la decisión")
    r = cp.post("/app/llegada/%s/confirmar" % rid2, data={"csrf": tokp, "s_1652": "devuelto"})
    debe("Vuelve+mercanc" in loc(r) and "conduce" in loc(r), "no se recibe → vuelve en el camión: pide el conduce firmado")
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/confirmar" % rid2, data={"csrf": tokp, "s_1652": "devuelto", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    debe(r.status_code == 302 and rec.rec(rid2)["estado"] == "Recibida" and "vuelven+en+el+cami" in loc(r), "con el conduce: recibida; el texto dice que los 20 vuelven en el camión (%s)" % loc(r)[-100:])
    l = [x for x in rec.rec(rid2)["lineas"] if x["master_id"] == "1652"][0]
    debe(l["recibido"] == 520 and l["sobrante"] == 20 and l["sobrante_tipo"] == "devuelto", "entran 520; los 20 quedan anotados como devueltos, no recibidos")
    ocs2 = {x["master_id"]: x["ocs"] for x in rec.rec(rid2)["lineas"]}
    debe(sum(o["recibido"] or 0 for o in ocs2["1652"]) == 520, "las OC reciben 520 entre las dos (la vieja sus 20, la nueva 500), no 540")
    cop = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "rec.llegada" and x["rec_id"] == rid2][0]["datos"]
    debe(cop["lineas"][0]["recibido"] == 520 and cop["lineas"][0]["sobrante_tipo"] == "devuelto" and cop["historial"]["total_recibido"] == 520 and "devuelto (no recibido)" in cop["historial"]["documentos"],
         "la copia al WMS lleva Q = 520 y el historial dice qué llegó de más y que volvió")
    tg.llamadas.clear()
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "finalizada" in m["text"].lower()]
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1020 and botones_de(msgs[0])[0]["callback_data"] == "ver_oficina:" + rid2 and "con sobrante" in msgs[0]["text"],
         "Carla recibe «recepción finalizada · con sobrante» con [Ver] a la ficha de oficina (E3)")
    guardados = rec.documentos(rid2)
    docs2 = [d for d in tg.documentos if guardados and d["nombre"] == guardados[0]["nombre"]]                # 04/11: DEV-101-NNNNNN.pdf
    debe(sorted(int(d["chat_id"]) for d in docs2) == [1007, 1020] and all(d["tipo"] == "application/pdf" and d["bytes"] > 500 for d in docs2)
         and len(guardados) == 1 and guardados[0]["lineas"][0]["cantidad"] == 20 and guardados[0]["lineas"][0]["clase"] == "devuelto" and str(guardados[0]["folio"]).startswith("DEV-101-"),
         "el conduce de devolución (PDF) sale como documento a Pedro (encargado) y a Carla, con los 20 VASO que vuelven en el camión (D4b)")
    r = cc.post("/app/rec/%s/sobrante" % rid2, data={"csrf": tokc, "decision": "aceptar", "nota": "x"})
    debe("en+la+puerta" in loc(r), "Compras ya no decide: lo decidió el almacén en la puerta")
    debe(rav.eventos_abiertos(entidad="recepcion", entidad_id=rid2) == [], "sin avisos abiertos")
    html = cc.get("/app/recepcion/" + rid2).get_data(as_text=True)
    debe("no recibido (volvió en el camión)" in html and "lo decidió el almacén en la puerta" in html and 'name="decision"' not in html, "la REC lo muestra y no ofrece la decisión a Compras")
    # Una bonificación: entra sin conduce (no falta nada ni vuelve nada)
    reloj.t = reloj.t.replace(minute=25)
    rid2b = nueva_rec("L-2B", ["1652"])
    existencia_limpia(rid2b, {"c_1652": "50"})
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/confirmar" % rid2b, data={"csrf": tokp, "r_1652": "530", "s_1652": "bonificacion"})
    lb = [x for x in rec.rec(rid2b)["lineas"] if x["master_id"] == "1652"][0]
    debe(r.status_code == 302 and rec.rec(rid2b)["estado"] == "Recibida" and lb["recibido"] == 530 and lb["sobrante"] == 30 and lb["sobrante_tipo"] == "bonificacion" and "oferta" in loc(r),
         "530 esperando 500 como bonificación: entra sin conduce, los 30 quedan anotados como bonificación y el texto habla de la oferta")
    tg.llamadas.clear()
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "finalizada" in m["text"].lower()]
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1020 and "con sobrante" in msgs[0]["text"] and not [d for d in tg.documentos if rid2b in d["nombre"]] and rec.documentos(rid2b) == [],
         "Carla recibe «recepción finalizada · con sobrante»; la bonificación entró: sin conduce")
    abiertas = {a["conteoId"]: a for a in rec.recs_abiertas_servicio("101")}
    debe(rid in abiertas and abiertas[rid]["lineas"][0]["recibido"] in (300, 480) and rid2 in abiertas, "las REC recibidas siguen reservando la OC por lo recibido (plan 4.5)")

    print("\n6. Un no esperado rechazado desde la mini app, y las copias por sincronizar")
    reloj.t = reloj.t.replace(minute=30)
    rid3 = nueva_rec("L-3", ["1248"], "5000")
    ne3 = [l for l in rec.rec(rid3)["lineas"] if l["no_esperado"]][0]
    r = cc.post("/app/linea/%s/autorizar" % ne3["linea_id"], data={"csrf": tokc, "decision": "rechazado", "nota": "No se compró"})
    l3 = rec.linea(ne3["linea_id"])
    debe(l3["autorizacion"] == "rechazado" and l3["comentario"] == "No esperado – rechazado por Compras (Carla): No se compró" and "El+encargado+lo+devuelve+en+el+conduce" in loc(r) and rec.documentos(rid3) == [],
         "rechazado con su nota en el comentario; el encargado lo devuelve en el conduce al confirmar la llegada (04/11)")
    r = cc.post("/app/linea/%s/autorizar" % ne3["linea_id"], data={"csrf": tokc, "decision": "rechazado"})
    debe("ya+est%C3%A1+rechazado" in loc(r), "la segunda vez lo dice")
    html = cc.get("/app/recepcion/" + rid3).get_data(as_text=True)
    debe("no esperado · rechazado" in html, "la REC lo muestra")
    r = api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": 0, "limite": 100})
    tipos = {x["tipo"] for x in r.get_json()["copias"]}
    debe({"rec.llegada", "rec.no_esperado", "rec.fotos"} <= tipos and "rec.entrega" not in tipos, "las copias de F5 salen por sincronizar (rec.entrega ya no nace: el sobrante se decide en la puerta)")
    html = cp.get("/app/").get_data(as_text=True)
    debe("Hoy en el 101" in html and "camiones" in html and "Llegadas listas para contar" not in html, "el inicio (etapa 5): «Hoy en el 101» en dos líneas, sin la tarjeta de llegadas con número")

    print("\n7. Dos camiones con la misma OC a la vez (04/11: apartar solo lo contado y los avisos de la OC del chofer)")
    reloj.t = reloj.t.replace(minute=40)
    oc_pl = str(siguiente_oc[0])
    OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-08-01", "ReferenciaID": "", "ArticuloID": "2000", "MasterID": "2000", "Factor": 1, "Descripcion": "PLATO #9",
               "MasterNombre": "PLATO #9", "UMB": "PAQUETE", "Cantidad": 100, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
    siguiente_oc[0] += 1
    STOCK.append({"ArticuloID": "2000", "AlmacenID": 101, "Exist": 0.0})
    sic.olvidar("oc|")

    def turno_con_oc(factura):
        r = registrar(c, u101, datos(proveedor_id="8", factura=factura, ocs=[oc_pl]))
        tid = r.get_json()["turno"]["id"]
        cp.post("/app/turno/%s/atender" % tid, data={"csrf": tokp})
        return tid, cp.get("/app/turno/%s?proveedor=8" % tid).get_data(as_text=True)

    def crear_con(tid):
        r = cp.post("/app/turno/%s/rec" % tid, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["2000"]})
        return re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)

    def plato(rid_):
        return [x for x in rec.rec(rid_)["lineas"] if x["master_id"] == "2000"][0]

    ta, html = turno_con_oc("D-1")
    debe(alm.obtener(ta)["ocs_declaradas"] == [oc_pl] and 'name="marcados" value="2000"' in html and 'data-premarcados="1"' in html and "data-oc-chofer" not in html,
         "la OC del chofer es de agosto (fuera de la ventana) y aun así sale marcada; nadie la ha recibido: sin aviso")
    rid_a = crear_con(ta)
    debe(plato(rid_a)["esperado"] == 100, "el primer camión: su REC espera los 100 PLATO de la OC (aunque sea más vieja que la ventana)")
    existencia_limpia(rid_a, {"c_2000": "0"})
    cp.post("/app/llegada/%s/guardar" % rid_a, data={"csrf": tokp, "r_2000": "60"})
    reloj.t = reloj.t.replace(minute=45)
    tb, html = turno_con_oc("D-2")
    num_a = alm.obtener(ta)["numero"]
    debe(('data-oc-chofer="%s" data-oc-estado="en_curso"' % oc_pl) in html and ("El turno %s también está recibiendo la OC %s." % (num_a, oc_pl)) in html
         and 'data-premarcados="1"' in html, "el segundo camión con la misma OC: aviso informativo de la REC que la está recibiendo, y sus productos marcados")
    rid_b = crear_con(tb)
    debe(plato(rid_b)["esperado"] == 40, "la REC abierta apartó solo lo que ya contó (60): el segundo camión espera los 40 que faltan")
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/confirmar" % rid_a, data={"csrf": tokp, "r_2000": "60", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    debe(rec.rec(rid_a)["estado"] == "Recibida" and rec.entrega(rid_a)["tipo"] == "incompleta", "el primero se confirma «incompleta»: 60 de 100")
    for f in (tmp / "salida").glob("correo_carla*.html"):
        f.unlink()
    avisador.despachar()
    fin = [m for m in enviados(tg) if "finalizada" in m["text"].lower() and m["chat_id"] == 1020]
    debe(len(fin) == 1 and ("la OC %s sigue en la %s (turno %s)" % (oc_pl, rid_b, alm.obtener(tb)["numero"])) in fin[0]["text"],
         "el aviso a Compras dice que la OC sigue en la otra REC (%s)" % (fin[0]["text"][-160:] if fin else "sin mensaje"))
    correos = [x.read_text(encoding="utf-8") for x in (tmp / "salida").glob("correo_carla*.html")]
    debe(any("data-sigue" in x and ("sigue abierta en la %s" % rid_b) in x for x in correos), "y el correo de «recepción finalizada» también")
    existencia_limpia(rid_b, {"c_2000": "60"})
    r = cp.post("/app/llegada/%s/confirmar" % rid_b, data={"csrf": tokp, "r_2000": "40"})
    debe(rec.rec(rid_b)["estado"] == "Recibida" and rec.entrega(rid_b)["tipo"] == "completa", "el segundo trae los 40 que faltaban: completa, sin conduce")
    reloj.t = reloj.t.replace(minute=50)
    tc, html = turno_con_oc("D-3")
    debe(('data-oc-chofer="%s" data-oc-estado="completa"' % oc_pl) in html and ("La OC %s ya se recibió completa hoy a las 10:45 (turno %s). Si trae PLATO #9" % (oc_pl, alm.obtener(tb)["numero"])) in html
         and 'name="marcados" value="2000"' not in html, "un tercer camión con la misma OC: «ya se recibió completa» con la hora y el turno; el PLATO ya no se ofrece")
    cp.post("/app/turno/%s/rechazar" % tc, data={"csrf": tokp, "nota": "La OC ya se recibió"})
    # Los dos camiones a la vez de verdad: las dos REC nacen antes de que nadie cuente, así que las dos esperan la OC entera.
    reloj.t = reloj.t.replace(minute=52)
    oc_pl = str(siguiente_oc[0])
    OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-10-18", "ReferenciaID": "", "ArticuloID": "2000", "MasterID": "2000", "Factor": 1, "Descripcion": "PLATO #9",
               "MasterNombre": "PLATO #9", "UMB": "PAQUETE", "Cantidad": 100, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
    siguiente_oc[0] += 1
    sic.olvidar("oc|")
    td, _ = turno_con_oc("D-4")
    rid_d = crear_con(td)
    te, _ = turno_con_oc("D-5")
    rid_e = crear_con(te)
    debe(plato(rid_d)["esperado"] == 100 and plato(rid_e)["esperado"] == 100, "dos REC creadas antes de contar: las dos esperan los 100 de la OC nueva")
    existencia_limpia(rid_d, {"c_2000": "0"})
    existencia_limpia(rid_e, {"c_2000": "0"})
    r = cp.post("/app/llegada/%s/confirmar" % rid_d, data={"csrf": tokp, "r_2000": "70", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    debe(rec.entrega(rid_d)["tipo"] == "incompleta" and plato(rid_d)["esperado"] == 100, "el primero trae 70: incompleta contra los 100 (la otra REC no había contado nada)")
    cp.post("/app/llegada/%s/guardar" % rid_e, data={"csrf": tokp, "r_2000": "30"})
    rs = cp.post("/app/llegada/%s/resumen" % rid_e, data={"csrf": tokp}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(rs["tipo"] == "completa" and rs["faltantes"] == [] and not rs["conduce_requerido"], "el resumen del segundo ya mide contra lo que queda (30): completa, sin conduce (%s)" % rs.get("tipo"))
    r = cp.post("/app/llegada/%s/confirmar" % rid_e, data={"csrf": tokp, "r_2000": "30"})
    pe = plato(rid_e)
    debe(rec.rec(rid_e)["estado"] == "Recibida" and rec.entrega(rid_e)["tipo"] == "completa" and pe["esperado"] == 30 and [(o["orden_oc"], o["esperado"], o["recibido"]) for o in pe["ocs"]] == [(oc_pl, 30, 30)],
         "el segundo trae los 30 que faltaban: lo esperado baja a 30 al confirmar, completa y sin conduce")
    with conectar(base) as con:
        mov = con.todos("SELECT de_estado, a_estado, actor_origen FROM {b}.movimiento WHERE entidad = 'linea' AND entidad_id = ? AND accion = 'esperado'", (pe["linea_id"],))
    debe([(m["de_estado"], m["a_estado"], m["actor_origen"]) for m in mov] == [("100", "30", "servicio")], "la bitácora guarda que lo esperado bajó de 100 a 30, y por qué")
    cop = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "rec.llegada" and x["rec_id"] == rid_e][-1]["datos"]
    debe(cop["lineas"][0]["esperado"] == 30 and cop["lineas"][0]["ordenes"] == [{"orden": oc_pl, "cantidad": 30}] and cop["historial"]["total_esperado"] == 30,
         "la copia al WMS lleva lo esperado nuevo (la F y el OC_JSON del Detalle) y el historial con 30")

print()
if fallas:
    print("BANCO DE LLEGADA: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE LLEGADA: todo en orden")
