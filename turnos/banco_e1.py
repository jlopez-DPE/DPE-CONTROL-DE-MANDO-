# -*- coding: utf-8 -*-
"""
banco_e1.py - Etapa 5, E1: las reglas del almacén. «Atender» suena cuando le toca; ¿quién cuenta el estante?; la llegada en dos
pasos (el equipo cuenta, un encargado confirma; reabrir); el recuento sin sonido con escalamiento en horas hábiles; los mensajes
de la jornada (¿ya salió el camión?, «Hoy en el 101», los turnos al cierre); la supresión de quien está en la mini app; las
líneas grises; los permisos de encargado.

    turnos\\.venv\\Scripts\\python turnos\\banco_e1.py

Usa Recepcion_pruebas con el prefijo p_be1_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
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
from eventos import sumar_horas_habiles                       # noqa: E402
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
        self.t = datetime(2026, 11, 3, 10, 0, 0, tzinfo=TZ)     # martes

    def __call__(self):
        return self.t

    def mas(self, **kw):
        self.t += timedelta(**kw)


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="be1_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": ["2026-11-09"], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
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
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}, {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.47458}, {"ArticuloID": "1248", "CostoUltimo": 1022.3488}]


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


def loc(r):
    return r.headers.get("Location") or ""


def enviados(tg):
    return [c for m, c in tg.llamadas if m == "sendMessage"]


def botones_de(cuerpo):
    rm = cuerpo.get("reply_markup") or {}
    if isinstance(rm, str):
        rm = json.loads(rm)
    return [b for fila in rm.get("inline_keyboard", []) for b in fila]


CHAT = {"1": 1001, "6": 1006, "7": 1007, "8": 1008, "13": 1013, "20": 1020}


def chats(mensajes):
    return sorted({int(m["chat_id"]) for m in mensajes})


base = base_de_pruebas("be1")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
cfg = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                    "TURNOS_DEV_USUARIO": "8", "TURNOS_BASE_URL": "http://127.0.0.1:8080", "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba()),
                    "TURNOS_SALIDA_DIR": str(tmp / "salida")})

with TelegramFalso(TOKEN_BOT) as tg:
    sic = SIC(consultar=sic_falso)
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=sic)
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rav, avisador, rec, bot, ex, rb, at, jornada = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["existencia"], ext["recibo"], ext["atencion"], ext["jornada"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731
    offset = None

    print("1. El 101: Santa y Pedro encargados, Ana y Otto del equipo, Carla de Compras")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "6", "nombre": "Santa", "almacenes": "101,102", "rol": "ALMACEN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101,102", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "13", "nombre": "Otto", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"}]})
    for uid, chat in CHAT.items():
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("6", "encargado", "101", por="1")
    ids.asignar_funcion("7", "encargado", "101", por="1")
    ids.asignar_funcion("20", "compras", "", por="1")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800}]})
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    ca = app.test_client(); ca.get("/app/dev"); toka = csrf_de(ca)                                       # Ana (TURNOS_DEV_USUARIO)
    cp = app.test_client(); cp.set_cookie("sesion_app", sesion("7"), path="/app"); tokp = csrf_de(cp)     # Pedro, encargado
    co = app.test_client(); co.set_cookie("sesion_app", sesion("13"), path="/app"); toko = csrf_de(co)    # Otto, del equipo
    perfil_a, perfil_o = ids.perfil("8"), ids.perfil("13")
    debe(perfil_a["funciones"] == {} and "encargado" in ids.perfil("7")["funciones"] and ids.perfil("7")["funciones"]["encargado"] == ["101"], "Pedro es encargado del 101; Ana y Otto no")

    def mas_oc():
        for aid, nombre, umb, cant in (("1652", "VASO #7", "UNIDAD", 500), ("1248", "BANDEJA #1", "PAQUETE", 300)):
            OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-11-02", "ReferenciaID": "", "ArticuloID": aid, "MasterID": aid, "Factor": 1, "Descripcion": nombre, "MasterNombre": nombre,
                       "UMB": umb, "Cantidad": cant, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
            siguiente_oc[0] += 1
        sic.olvidar("oc|")

    def turno(cliente=None):
        cl = cliente or app.test_client()
        r = registrar(cl, u101, datos(proveedor_id="8"))
        j = r.get_json() or {}
        if "turno" not in j:
            raise SystemExit("la puerta no registró el turno (%s): %s" % (r.status_code, j))
        return j["turno"]["id"], cl

    def rec_de(tid, cliente, tok, marcados=("1652", "1248")):
        cliente.post("/app/turno/%s/atender" % tid, data={"csrf": tok})
        mas_oc()
        r = cliente.post("/app/turno/%s/rec" % tid, data={"csrf": tok, "proveedor_id": "8", "marcados": list(marcados)})
        return re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)

    # ── 2. «Atender» suena cuando le toca ──────────────────────────────────
    print("\n2. «Atender» suena cuando le toca")
    tg.llamadas.clear()
    tA, chA = turno()
    avisador.despachar()
    mA = [m for m in enviados(tg) if "Atender a PLASTIFAR SA" in m["text"]]
    debe(chats(mA) == [1006, 1007, 1008, 1013] and all(not m.get("disable_notification") for m in mA) and all(b["text"] == "Atender" for m in mA for b in botones_de(m)),
         "turno A con el muelle libre: «Atender a PLASTIFAR SA» a los cuatro del almacén, con sonido y el botón")
    evA = rav.eventos_abiertos(tipo="turno.nuevo", entidad_id=tA)
    debe(len(evA) == 1 and json.loads(evA[0]["datos"])["suena"] is True and not [a for a in rav.avisos_de(evA[0]["evento_id"]) if a["clase"] in ("recordatorio", "escalamiento")],
         "el evento sabe que sonó; sin recordatorio ni escalamiento durante el día")
    ca.post("/app/turno/%s/atender" % tA, data={"csrf": toka})
    avisador.despachar()
    debe(any(e["text"] == "✓ Lo atiende usted · 10:00" and str(e["chat_id"]) == "1008" for e in tg.editados) and len(tg.vivos(1013)) == 0 and len(tg.vivos(1006)) == 0,
         "Ana atiende: su mensaje queda en gris «Lo atiende usted · 10:00»; a los demás se les borra")
    tg.llamadas.clear()
    reloj.mas(minutes=5)
    tB, chB = turno()
    avisador.despachar()
    mB = [m for m in enviados(tg) if "Atender a PLASTIFAR SA" in m["text"]]
    debe(chats(mB) == [1006, 1007, 1008, 1013] and all(m.get("disable_notification") for m in mB), "turno B con el muelle ocupado (Ana atiende A): entra a la cola sin sonido")
    tg.llamadas.clear()
    reloj.mas(minutes=10)
    ridA = rec_de(tA, ca, toka)
    d = avisador.despachar()
    mB2 = [m for m in enviados(tg) if "Atender a PLASTIFAR SA" in m["text"]]
    debe(ridA.startswith("REC-") and d["borrados"] == 4 and len(mB2) == 4 and all(not m.get("disable_notification") for m in mB2) and all(len(tg.vivos(CHAT[u])) == 1 for u in ("6", "7", "13"))
         and tg.botones_de(tg.ultimo_mensaje(1007)) == ["atender:" + tB],
         "Ana crea la REC de A: el muelle queda libre y a B le toca: el mismo «Atender» vuelve a salir abajo, con sonido; el silencioso se borró")
    debe(not rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=ridA), "la REC nace sin el aviso «Contar el estante»: Ana elige quién cuenta")

    # ── 3. ¿Quién cuenta el estante? ────────────────────────────────────────
    print("\n3. ¿Quién cuenta el estante?")
    tg.llamadas.clear()
    r = ca.post("/app/recepcion/%s/estante" % ridA, data={"csrf": toka, "quien": "yo"})
    cA = rec.conteo(ridA)
    d_yo = avisador.despachar()
    debe(r.status_code == 302 and ("/app/conteo/" + ridA) in loc(r) and cA["estado"] == "Tomado" and cA["asignado_a"] == "8"
         and [str(m["chat_id"]) for m in enviados(tg)] == ["1020"] and "contando el estante" in enviados(tg)[0]["text"] and d_yo["enviados"] == 1,
         "«Lo cuento yo»: el conteo es de Ana y abre su pantalla; nadie del almacén recibe mensaje (E3: la oficina sí, «contando el estante»)")
    r = ca.post("/app/recepcion/%s/estante" % ridA, data={"csrf": toka, "quien": "equipo"})
    debe("ya+est" in loc(r) and not rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=ridA), "ya tomado, «Avisar al equipo» no procede")
    cp.post("/app/turno/%s/atender" % tB, data={"csrf": tokp})
    mas_oc()
    r = cp.post("/app/turno/%s/rec" % tB, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652", "1248"]})
    ridB = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    tg.llamadas.clear()
    r = cp.post("/app/recepcion/%s/estante" % ridB, data={"csrf": tokp, "quien": "equipo"})
    avisador.despachar()
    m3 = [m for m in enviados(tg) if "Contar el estante de PLASTIFAR SA" in m["text"]]
    ev3 = rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=ridB)
    debe(("/app/recepcion/" + ridB) in loc(r) and chats(m3) == [1006, 1008, 1013] and all(not m.get("disable_notification") for m in m3) and len(ev3) == 1
         and sorted({a["destinatario_id"] for a in rav.avisos_de(ev3[0]["evento_id"]) if a["clase"] == "escalamiento"}) == ["6", "7"],
         "«Avisar al equipo» (Pedro, con la REC B): mensaje 3 con sonido a Santa, Ana y Otto, no a Pedro; escala a los dos encargados a los 30 min")

    # ── 4. La llegada en dos pasos ──────────────────────────────────────────
    print("\n4. La llegada en dos pasos: el equipo cuenta, un encargado confirma")
    tg.llamadas.clear()
    ca.post("/app/conteo/%s/iniciar" % ridA, data={"csrf": toka})
    r = ca.post("/app/conteo/%s/finalizar" % ridA, data={"csrf": toka, "c_1652": "50", "c_1248": "30"})
    debe(rec.conteo(ridA)["estado"] == "Finalizado" and rec.rec(ridA)["estado"] == "Existencia cerrada", "Ana cuenta el estante exacto: Finalizado, la REC cerrada en existencia")
    avisador.despachar()
    m4 = [m for m in enviados(tg) if "Contar lo que baja de PLASTIFAR SA" in m["text"]]
    debe(chats(m4) == [1006, 1007, 1013] and all(b["text"] == "Contar la llegada" for m in m4 for b in botones_de(m)) and "2 productos" in m4[0]["text"],
         "mensaje 4 a Santa, Pedro y Otto, no a Ana (acaba de terminar el estante en la mini app)")
    tg.llamadas.clear()
    r = co.post("/app/llegada/%s/guardar" % ridA, data={"csrf": toko, "r_1652": "480"}, headers={"X-Requested-With": "fetch"})
    d = avisador.despachar()
    debe(r.get_json()["ok"] and rec.rec(ridA)["estado"] == "Llegada en curso" and d["editados"] == 1 and d["borrados"] == 2 and tg.editados[-1]["text"].startswith("✓ Contando usted")
         and not rav.eventos_abiertos(tipo="llegada.lista", entidad_id=ridA),
         "Otto guarda la primera línea: la llegada empieza, el mensaje 4 se retira (gris para Otto, borrado para Santa y Pedro)")
    rs = co.post("/app/llegada/%s/resumen" % ridA, data={"csrf": toko}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(rs["ok"] and rs["puede_confirmar"] is False and "faltantes" not in rs and "sobrantes" not in rs and "tipo" not in rs and rs["sin_contar"] == ["BANDEJA #1"],
         "el resumen de Otto (no confirma) trae solo qué falta por contar, averías sin foto y ceros: nada de esperado ni sobrantes")
    r = co.post("/app/llegada/%s/terminar" % ridA, data={"csrf": toko, "r_1652": "480", "a_1652": "3"})
    debe("Faltan+1+producto" in loc(r) and "foto" in loc(r), "terminar sin todo contado y con una avería sin foto: los dos reclamos juntos")
    r = co.post("/app/llegada/%s/terminar" % ridA, data={"csrf": toko, "r_1248": "300", "foto_1652": (io.BytesIO(JPG), "a.jpg")})
    rA = rec.rec(ridA)
    avisador.despachar()
    m5 = [m for m in enviados(tg) if "Confirmar la llegada de PLASTIFAR SA" in m["text"]]
    debe(("/app/recepcion/" + ridA) in loc(r) and rA["estado"] == "Llegada contada" and rA["llegada_contada_por"] == "13" and chats(m5) == [1006, 1007]
         and "la contó Otto" in m5[0]["text"] and all(b["text"] == "Confirmar" for m in m5 for b in botones_de(m)) and all(not m.get("disable_notification") for m in m5),
         "Otto termina de contar: la REC queda «Llegada contada» y el mensaje 5 va a Santa y Pedro con «Confirmar» y sonido")
    r = co.post("/app/llegada/%s/confirmar" % ridA, data={"csrf": toko})
    debe("No+tiene+permiso" in loc(r) and rec.rec(ridA)["estado"] == "Llegada contada", "Otto no puede confirmar")
    r = co.post("/app/llegada/%s/guardar" % ridA, data={"csrf": toko, "r_1652": "470"})
    debe("ya+se+cerr" in loc(r) and [l for l in rec.rec(ridA)["lineas"] if l["master_id"] == "1652"][0]["recibido"] == 480, "con el conteo cerrado, Otto ya no corrige")
    rs = cp.post("/app/llegada/%s/resumen" % ridA, data={"csrf": tokp}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(rs["puede_confirmar"] and rs["tipo"] == "incompleta" and [f["descripcion"] for f in rs["faltantes"]] == ["VASO #7"] and rs["conduce_requerido"],
         "el resumen de Pedro (encargado) sí trae la clasificación, los faltantes y que hace falta el conduce")
    # 05/11: Pedro ya vio lo esperado: cambiar una cantidad sin reabrir no procede; reabrir pide el motivo de la lista y deja constancia
    r = cp.post("/app/llegada/%s/guardar" % ridA, data={"csrf": tokp, "r_1652": "470"})
    debe("reabra+el+conteo+con+su+motivo" in loc(r) and [l for l in rec.rec(ridA)["lineas"] if l["master_id"] == "1652"][0]["recibido"] == 480,
         "05/11: Pedro (ya vio lo esperado) no cambia una cantidad sin reabrir: «reabra el conteo con su motivo»")
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/reabrir" % ridA, data={"csrf": tokp})
    debe("Elija+por+qu" in loc(r) and rec.rec(ridA)["estado"] == "Llegada contada" and rec.correcciones_de(ridA) == {"reaperturas": [], "versiones": []},
         "05/11: reabrir sin motivo no procede: sigue «Llegada contada», sin reapertura ni versiones")
    r = cp.post("/app/llegada/%s/reabrir" % ridA, data={"csrf": tokp, "motivo": "otro", "nota": ""})
    debe("escriba+en+la+nota" in loc(r) and rec.rec(ridA)["estado"] == "Llegada contada", "05/11: con «Otro» y sin nota, tampoco")
    r = cp.post("/app/llegada/%s/reabrir" % ridA, data={"csrf": tokp, "motivo": "error_teclear"})
    d = avisador.despachar()
    c0 = rec.correcciones_de(ridA)
    v1 = {v["master_id"]: (v["version"], v["origen"], v["recibido"], v["averiado"], v["por"]) for v in c0["versiones"]}
    debe(rec.rec(ridA)["estado"] == "Llegada en curso" and not rav.eventos_abiertos(tipo="llegada.confirmar", entidad_id=ridA) and d["editados"] == 1 and d["borrados"] == 1
         and [(x["motivo"], x["por"]) for x in c0["reaperturas"]] == [("error_teclear", "7")] and v1 == {"1652": (1, "original", 480, 3, "13"), "1248": (1, "original", 300, 0, "13")},
         "Pedro reabre con «Error al teclear»: vuelve a «en curso», el mensaje 5 se retira y el conteo original de Otto queda como versión 1 (%s)" % v1)
    r = co.post("/app/llegada/%s/guardar" % ridA, data={"csrf": toko, "r_1652": "490", "a_1652": "3", "r_1248": "300"})
    c1 = rec.correcciones_de(ridA)
    l1652 = [l for l in rec.rec(ridA)["lineas"] if l["master_id"] == "1652"][0]
    l1248 = [l for l in rec.rec(ridA)["lineas"] if l["master_id"] == "1248"][0]
    debe(sorted((v["master_id"], v["version"], v["origen"], v["recibido"], v["averiado"], v["reapertura_id"] is not None) for v in c1["versiones"])
         == [("1248", 1, "original", 300, 0, False), ("1652", 1, "original", 480, 3, False), ("1652", 2, "correccion", 490, 3, True)]
         and l1652["recibido"] == 490 and l1652["corregida"] and not l1248["corregida"],
         "Otto corrige solo el VASO (490): versión 2 con la reapertura; el original (480) no se pisa; la BANDEJA igual no se marca")
    r = co.post("/app/llegada/%s/terminar" % ridA, data={"csrf": toko})
    avisador.despachar()
    debe(rec.rec(ridA)["estado"] == "Llegada contada" and len(rav.eventos_abiertos(tipo="llegada.confirmar", entidad_id=ridA)) == 1, "Otto corrige (490) y vuelve a terminar: mensaje 5 otra vez")
    html = cp.get("/app/llegada/%s" % ridA).get_data(as_text=True)
    debe('data-corregida="1652"' in html and 'data-corregida="1248"' not in html and "corregida después de ver lo esperado" in html and "data-reabrir-form" in html and 'name="motivo"' in html,
         "la confirmación de Pedro marca el VASO «corregida después de ver lo esperado» y «Reabrir para corregir» pide el motivo")
    tg.llamadas.clear()
    r = cp.post("/app/llegada/%s/confirmar" % ridA, data={"csrf": tokp})
    debe("conduce" in loc(r), "Pedro confirma: incompleta sin conduce, no")
    r = cp.post("/app/llegada/%s/confirmar" % ridA, data={"csrf": tokp, "conduce": (io.BytesIO(JPG), "c.jpg")})
    rA = rec.rec(ridA)
    d = avisador.despachar()
    debe(rA["estado"] == "Recibida" and rA["recibida_por"] == "7" and rec.entrega(ridA)["tipo"] == "incompleta" and ("/app/recepcion/" + ridA) in loc(r)
         and not rav.eventos_abiertos(entidad="recepcion", entidad_id=ridA) and any(e["text"].startswith("✓ Llegada confirmada por usted") for e in tg.editados),
         "Pedro confirma con el conduce: Recibida, incompleta; el mensaje 5 se retira (gris para Pedro)")
    # 05/11: la bandera alta para auditoría: en la transición, solo al Admin, con «(auditoría)», [Ver] al expediente
    mc = [m for m in enviados(tg) if "Conteo corregido después de ver lo esperado" in m["text"]]
    debe(chats(mc) == [1001] and mc[0]["text"].startswith("(auditoría)") and "PLASTIFAR SA" in mc[0]["text"] and "1 producto" in mc[0]["text"] and "Error al teclear" in mc[0]["text"]
         and [b["text"] for b in botones_de(mc[0])] == ["Ver"] and "RD$" not in mc[0]["text"],
         "05/11: al confirmar, «Conteo corregido después de ver lo esperado» le llega solo al Admin con «(auditoría)», 1 producto y el motivo, con [Ver]")
    r = cp.post("/app/llegada/%s/reabrir" % ridA, data={"csrf": tokp, "motivo": "error_teclear"})
    debe(rec.rec(ridA)["estado"] == "Recibida" and len(rec.correcciones_de(ridA)["reaperturas"]) == 1, "05/11: después de confirmar ya no se reabre")
    cadm = app.test_client(); cadm.set_cookie("sesion_app", sesion("1"), path="/app")
    hx = cadm.get("/app/expediente/%s" % ridA).get_data(as_text=True)
    fila = re.search(r'data-correccion="1652".*?data-original>([^<]*)<.*?data-corregido[^>]*>([^<]*)<', hx, re.S)
    debe('data-correcciones="1"' in hx and fila and fila.groups() == ("480", "490") and "Error al teclear" in hx
         and "Conteo corregido después de ver lo esperado · 1 producto" in hx and 'data-correccion="1248"' not in hx,
         "05/11: el expediente (Admin) muestra el VASO con el original (480, a ciegas) y el corregido (490), el motivo y la bandera; la BANDEJA no")
    # el encargado que cuenta confirma de una vez
    tg.llamadas.clear()
    ex.tomar(ridB, ids.perfil("7"))
    cp.post("/app/conteo/%s/iniciar" % ridB, data={"csrf": tokp})
    cp.post("/app/conteo/%s/finalizar" % ridB, data={"csrf": tokp, "c_1652": "540", "c_1248": "330"})     # el teórico suma lo recibido de A sin entrada en el SIC (C9): 490 y 300
    debe(rec.conteo(ridB)["estado"] == "Finalizado", "REC B: el estante cuadra contando lo que A dejó sin entrada en el SIC (540 y 330)")
    avisador.despachar()
    m4b = [m for m in enviados(tg) if "Contar lo que baja de PLASTIFAR SA" in m["text"]]
    debe(chats(m4b) == [1006, 1008, 1013], "REC B: Pedro terminó el estante; el mensaje 4 va a Santa, Ana y Otto")
    # 04/11: sin OC del chofer, la REC A abierta seguía apartando su OC: B espera solo la suya (500 y 300), también al confirmar
    r = cp.post("/app/llegada/%s/confirmar" % ridB, data={"csrf": tokp, "r_1652": "500", "r_1248": "300"})
    esp_b = {l["master_id"]: l["esperado"] for l in rec.rec(ridB)["lineas"]}
    debe(rec.rec(ridB)["estado"] == "Recibida" and not rav.eventos_abiertos(tipo="llegada.confirmar", entidad_id=ridB) and rec.rec(ridB)["llegada_contada_por"] == "7"
         and rec.entrega(ridB)["tipo"] == "completa" and esp_b == {"1652": 500, "1248": 300},
         "Pedro (encargado) cuenta y confirma de una vez: Recibida, completa contra su OC (%s), sin mensaje 5" % esp_b)

    # ── 5. Mensaje 6: ¿ya salió el camión? ──────────────────────────────────
    print("\n5. ¿Ya salió el camión? (30 min después de recibir, sin salida)")
    tg.llamadas.clear()
    debe(jornada.correr()["salidas"] == 0, "recién recibida: nada que preguntar")
    reloj.mas(minutes=31)
    r = jornada.correr()
    avisador.despachar()
    m6 = [m for m in enviados(tg) if "¿Ya salió el camión de PLASTIFAR SA?" in m["text"]]
    debe(r["salidas"] == 2 and chats(m6) == [1007] and len(m6) == 2 and all(m.get("disable_notification") for m in m6) and all(b["text"] == "Camión salió" for m in m6 for b in botones_de(m)),
         "a los 31 min, por las dos REC: «¿Ya salió el camión?» solo a Pedro, el encargado que confirmó las dos (06/11: Santa no), sin sonido, con «Camión salió»")
    debe(jornada.correr()["salidas"] == 0, "no se repite mientras siga abierto")
    r = co.post("/app/turno/%s/salida" % tA, data={"csrf": toko})
    debe("No+tiene+permiso" in loc(r), "Otto no marca la salida (solo encargados)")
    tg.llamadas.clear()
    mP = [m for m in m6 if int(m["chat_id"]) == 1007 and ("salio:" + tA) in [b["callback_data"] for b in botones_de(m)]][0]
    mid = [x for x in tg.enviados if str(x["chat_id"]) == "1007" and x["text"] == mP["text"]][-1]["message_id"]
    tg.llega_boton(1007, mid, "salio:" + tA, nombre="Pedro")
    offset, res = bot.una_vuelta(offset)
    d = avisador.despachar()
    debe(res[-1].startswith("botón salio: Salida del turno") and alm.obtener(tA)["salida"] and not rav.eventos_abiertos(tipo="salida.pendiente", entidad_id=tA)
         and d["editados"] == 1 and d["borrados"] == 0 and tg.editados[-1]["text"].startswith("✓ Salida marcada por usted") and alm.obtener(tA)["salida_origen"] == "bot",
         "Pedro toca «Camión salió» en el bot: salida registrada; su mensaje en gris (no hay otro que borrar: a Santa no le llegó)")
    r = chB.post(u101 + "/salida")
    d = avisador.despachar()
    debe(r.status_code == 200 and not rav.eventos_abiertos(tipo="salida.pendiente", entidad_id=tB) and d["borrados"] == 1, "el chofer de B registra la salida con su QR: el mensaje se retira del chat de Pedro")

    # ── 6. Mensaje 7 sin sonido y mensaje 9 por la mañana ───────────────────
    print("\n6. El recuento sin sonido (escala en horas hábiles) y «Hoy en el 101»")
    tC, _ = turno()
    ridC = rec_de(tC, ca, toka, marcados=("1248",))
    ca.post("/app/recepcion/%s/estante" % ridC, data={"csrf": toka, "quien": "yo"})
    ca.post("/app/conteo/%s/iniciar" % ridC, data={"csrf": toka})
    tg.llamadas.clear()
    t0 = reloj.t
    r = ca.post("/app/conteo/%s/finalizar" % ridC, data={"csrf": toka, "c_1248": "629"})      # teórico 30 + 300 (A) + 300 (B) sin entrada en el SIC: falta 1
    rcts = [x for x in rec.conteos_de_rec(ridC) if x.get("tipo") == "recuento"]
    avisador.despachar()
    m7 = [m for m in enviados(tg) if "Recontar 1 producto de PLASTIFAR SA" in m["text"]]
    ev7 = rav.eventos_abiertos(tipo="conteo.recuento")
    esc7 = [a for a in rav.avisos_de(ev7[0]["evento_id"]) if a["clase"] == "escalamiento"] if ev7 else []
    debe(len(rcts) == 1 and chats(m7) == [1006, 1007, 1013] and all(m.get("disable_notification") for m in m7) and "contó Ana" in m7[0]["text"]
         and not [a for a in rav.avisos_de(ev7[0]["evento_id"]) if a["clase"] == "recordatorio"] and sorted({a["destinatario_id"] for a in esc7}) == ["6", "7"]
         and esc7[0]["programado_para"] == sumar_horas_habiles(t0, 24, ext["parametros"].calendario("101")),
         "la bandeja no cuadra (629 de 630, RD$ 1,022): «Recontar 1 producto» a Santa, Pedro y Otto sin sonido ni recordatorio; escala a los encargados a las 24 h hábiles (%s · %s · %s)"
         % (len(rcts), chats(m7), [(a["destinatario_id"], str(a["programado_para"])) for a in esc7]))
    tg.llamadas.clear()
    reloj.t = datetime(2026, 11, 4, 9, 44, tzinfo=TZ)
    debe(jornada.correr()["manana"] == 0, "a las 9:44 todavía no")
    reloj.t = datetime(2026, 11, 4, 9, 46, tzinfo=TZ)
    r = jornada.correr()
    avisador.despachar()
    m9 = [m for m in enviados(tg) if "<b>Hoy en el 101</b>" in m["text"]]
    debe(r["manana"] == 1 and chats(m9) == [1006, 1007, 1008, 1013] and all(m.get("disable_notification") for m in m9) and "1 recuento pendiente" in m9[0]["text"]
         and [b["text"] for b in botones_de(m9[0])] == ["Ver el día"] and jornada.correr()["manana"] == 0,
         "a las 9:46 «Hoy en el 101» a todo el almacén, sin sonido, con el recuento pendiente y «Ver el día»; una vez por día (%s · %s)" % (r, [m["text"] for m in m9][:1]))
    reloj.t = datetime(2026, 11, 7, 9, 50, tzinfo=TZ)        # sábado
    debe(jornada.correr()["manana"] == 0 and alm.meta_leer("jornada_manana_101") == "2026-11-07", "el sábado no sale (y el día queda cerrado)")

    # ── 7. Mensaje 10: los turnos al cierre ─────────────────────────────────
    print("\n7. Los turnos en espera al cierre")
    reloj.t = datetime(2026, 11, 10, 16, 0, tzinfo=TZ)        # martes (el lunes 9 es feriado)
    co.set_cookie("sesion_app", sesion("13"), path="/app"); toko = csrf_de(co)      # las sesiones caducan al saltar días
    cp.set_cookie("sesion_app", sesion("7"), path="/app"); tokp = csrf_de(cp)
    tD, chD = turno()
    tE, chE = turno()
    avisador.despachar()
    tg.llamadas.clear()
    debe(jornada.correr()["cierre"] == 0, "a las 16:00 nada")
    reloj.t = datetime(2026, 11, 10, 17, 1, tzinfo=TZ)
    r = jornada.correr()
    avisador.despachar()
    m10 = [m for m in enviados(tg) if "<b>Turnos en espera al cierre</b>" in m["text"]]
    debe(r["cierre"] == 1 and chats(m10) == [1006, 1007] and all(not m.get("disable_notification") for m in m10) and "2 turnos: PLASTIFAR SA, PLASTIFAR SA" in m10[0]["text"]
         and [b["text"] for b in botones_de(m10[0])] == ["Cancelar turnos", "Ver"] and jornada.correr()["cierre"] == 0,
         "a las 17:01 con dos turnos en espera: a los encargados, con sonido, «Cancelar turnos» y «Ver»; una vez")
    r = co.post("/app/cola/cancelar-turnos", data={"csrf": toko, "almacen": "101"})
    debe("No+tiene+permiso" in loc(r) and alm.obtener(tD)["estado_cola"] == "espera", "Otto no cancela los turnos del cierre")
    tg.llamadas.clear()
    mid = [x for x in tg.enviados if str(x["chat_id"]) == "1006" and "Turnos en espera al cierre" in (x["text"] or "")][-1]["message_id"]
    tg.llega_boton(1006, mid, "cancelar_turnos:101", nombre="Santa")
    offset, res = bot.una_vuelta(offset)
    d = avisador.despachar()
    tD2, tE2 = alm.obtener(tD), alm.obtener(tE)
    debe(res[-1].startswith("botón cancelar_turnos: 2 turnos cancelados") and tD2["estado_cola"] == "cancelado" and tE2["estado_cola"] == "cancelado" and tD2.get("motivo_cierre", "fin del día") in ("fin del día", None, "")
         and not rav.eventos_abiertos(tipo="jornada.cierre") and d["editados"] == 3 and d["borrados"] == 7 and tg.editados[-1]["text"] == "✓ 2 turnos cancelados por usted · 17:01",
         "Santa toca «Cancelar turnos»: los dos quedan cancelados (fin del día); el aviso del cierre y los «Atender» de los dos turnos se retiran (gris para Santa, borrados para los demás)")
    j = chD.get(u101 + "/mi-turno").get_json()
    debe(j.get("estado") == "cancelado", "el chofer de D lo ve cancelado en su página")
    reloj.t = datetime(2026, 11, 11, 17, 1, tzinfo=TZ)
    tF, chF = turno()
    avisador.despachar()
    r = jornada.correr()
    debe(r["cierre"] == 1 and len(rav.eventos_abiertos(tipo="jornada.cierre")) == 1, "al día siguiente, otro turno al cierre: otro aviso")
    ca.get("/app/dev")
    toka = csrf_de(ca)
    ridF = rec_de(tF, ca, toka)
    r = jornada.correr()
    debe(r["cerrados"] == 1 and not rav.eventos_abiertos(tipo="jornada.cierre"), "Ana lo atiende y crea la REC: la cola queda vacía y el aviso del cierre se cierra solo")

    # ── 7. La puerta y un interbloqueo (10/11) ──────────────────────────────
    # La falla aislada de este banco (una vez en la regresión del 10/11, por la mañana) fue la puerta respondiendo sin turno: lo
    # que hace cuando algo de la base levanta un error. Con el SQL Server cargado, SQL Server elige víctimas de interbloqueo
    # (1205): se vio con dos bancos rehaciendo sus esquemas a la vez. Ahora la puerta repite la operación.
    print("\n7. Si SQL Server elige a la puerta como víctima de un interbloqueo, la operación se repite")
    import pyodbc
    reloj.t = datetime(2026, 11, 12, 9, 0, tzinfo=TZ)
    original = alm._con
    caer = {"faltan": 1, "caidas": 0}

    def con_caida():
        # El interbloqueo de verdad es en la transacción del número de turno (crear_turno, MERGE con HOLDLOCK): ahí se simula.
        if caer["faltan"] > 0 and sys._getframe(1).f_code.co_name == "crear_turno":
            caer["faltan"] -= 1
            caer["caidas"] += 1
            raise pyodbc.Error("40001", "[40001] [SQL Server]Transaction (Process ID 76) was deadlocked on lock resources with another process "
                                        "and has been chosen as the deadlock victim. Rerun the transaction. (1205)")
        return original()
    alm._con = con_caida
    try:
        tG, _ = turno()
    finally:
        alm._con = original
    debe(caer["caidas"] == 1 and alm.obtener(tG) is not None, "crear el turno pierde un interbloqueo, se repite y el chofer recibe su turno igual")
    caer.update(faltan=99, caidas=0)
    alm._con = con_caida
    try:
        r = registrar(app.test_client(), u101, datos(proveedor_id="8"))
    finally:
        alm._con = original
    j = r.get_json() or {}
    debe(r.status_code == 500 and (j.get("error") or {}).get("codigo") == "error_interno" and "turno" not in j and caer["caidas"] == 3,
         "si sigue bloqueada después de 3 intentos, responde «Error interno» y no inventa un turno (%s, %d intentos)" % (r.status_code, caer["caidas"]))

print()
if fallas:
    print("BANCO E1: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO E1: todo en orden")
