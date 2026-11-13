# -*- coding: utf-8 -*-
"""
escenario_capturas.py - Un servicio de mentira para mirar las pantallas de la mini app (corte 2, F7) en el navegador.

    turnos\\.venv\\Scripts\\python turnos\\escenario_capturas.py [--puerto 8099] [--nombre capturas]

Uno a la vez por prefijo (03/11/2026, instancia.py): un segundo escenario con el mismo --nombre sale sin tocar las tablas.

Arma, sobre Recepcion_pruebas (prefijo p_capturas_), un día de trabajo con el SIC y el Telegram simulados: un conteo
de existencia iniciado, un recuento iniciado, una llegada habilitada, una diferencia persistente, una recepción recibida
en patio y otra con el camión ya salido (21/10: una ficha en cada paso); y sirve la app con Waitress en 127.0.0.1:<puerto>.
La sesión de prueba es Pedro (ALMACEN 101) por /app/dev. banco_navegacion.py arma lo mismo (prefijo p_bnav_) sin servirlo.
Al terminar imprime las direcciones de cada pantalla (capturas_f7.ps1 / el navegador las abren). Ctrl+C para parar.
No toca la base real ni el SIC.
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
from instancia import una_sola                                # noqa: E402
from parametros import Parametros                             # noqa: E402
from servicio import crear_app                                # noqa: E402
from sic_lectura import SIC                                   # noqa: E402
from telegram_api import TelegramAPI                          # noqa: E402
from telegram_falso import TelegramFalso                      # noqa: E402


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 20, 9, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="capturas_"))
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
    (carpeta / "conteos.json").write_text(json.dumps({"umbral_menor_rd": 200, "menor_acumulada_rd": 200, "menor_acumulada_dias": 30, "tope_gerencia_rd": 5000, "recuento_misma_persona": True}), encoding="utf-8")
    # C1: las citas reales (citas.json del SIC) para que la TV del escenario tenga agenda; si no está, la TV sale sin esperados
    if (AQUI / "parametros" / "citas.json").exists():
        (carpeta / "citas.json").write_text((AQUI / "parametros" / "citas.json").read_text(encoding="utf-8"), encoding="utf-8")
    return carpeta


# ── el SIC de mentira: cada REC reserva todo lo pendiente, así que cada camión trae OC nuevas ──
OC = []
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7 OZ TRANSPARENTE", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1653", "Nombre": "VASO #7 CAJA 12", "UMB": "CAJA", "ProveedorID": "8", "MasterID": "1652", "Factor": 12},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1 BLANCA", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1300", "Nombre": "PLATO #9 FOAM", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1301", "Nombre": "PLATO #9 FOAM FARDO 20", "UMB": "FARDO", "ProveedorID": "8", "MasterID": "1300", "Factor": 20},
            {"ArticuloID": "5000", "Nombre": "CUCHARA SOPERA", "UMB": "PAQUETE", "ProveedorID": "", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}, {"ArticuloID": "1652", "AlmacenID": 102, "Exist": 2.0}, {"ArticuloID": "1653", "AlmacenID": 101, "Exist": 12.0},
         {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}, {"ArticuloID": "1300", "AlmacenID": 101, "Exist": -4.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.47458}, {"ArticuloID": "1653", "CostoUltimo": 40.0}, {"ArticuloID": "1248", "CostoUltimo": 1022.3488},
          {"ArticuloID": "1300", "CostoUltimo": 310.5}, {"ArticuloID": "1301", "CostoUltimo": 300.0}, {"ArticuloID": "5000", "CostoUltimo": 10.0}]
_oc_n = [10102000]


def mas_oc(*lineas):
    """OC nuevas de PLASTIFAR: (articulo, cantidad) por línea."""
    for art, cant in lineas:
        _oc_n[0] += 1
        c = next(x for x in CATALOGO if x["ArticuloID"] == art)
        OC.append({"OrdenID": _oc_n[0], "Fecha": "2026-10-15", "ReferenciaID": "", "ArticuloID": art, "MasterID": art, "Factor": 1, "Descripcion": c["Nombre"], "MasterNombre": c["Nombre"],
                   "UMB": c["UMB"], "Cantidad": cant, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})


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


def armar(puerto, nombre="capturas"):
    base = base_de_pruebas(nombre)
    preparar_esquema(base, reiniciar=True)
    reloj = Reloj()
    alm = Almacen(base, reloj=reloj)
    cfg = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
                 extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                        "TURNOS_DEV_USUARIO": "7", "TURNOS_BASE_URL": "http://127.0.0.1:%d" % puerto, "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba()),
                        "TURNOS_SALIDA_DIR": str(tmp / "salida"), "TURNOS_TELEGRAM_MODO": "apagado"})
    tg = TelegramFalso(TOKEN_BOT)
    tg.__enter__()
    sic = SIC(consultar=sic_falso)
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=sic)
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rec = ext["ids"], ext["recepcion"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    c = app.test_client()
    api = lambda metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731
    api("post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Clara Inventada", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana Reyes", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla Mota", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"},
        {"id": "40", "nombre": "Rosa Lara", "almacenes": "", "rol": "FINANZAS", "activo": True}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("40", 1040)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("40", "auditor", "", por="1")
    ids.asignar_funcion("7", "encargado", "101", por="1")      # etapa 5: Pedro es encargado del 101 (confirma la llegada, marca la salida)
    api("post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [
        {"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800,
         "esperadas": [{"orden": "10102400", "fecha": "2026-10-20", "dias": 0, "productos": [{"articulo": "1652", "nombre": "VASO #7 OZ TRANSPARENTE", "cantidad": 500, "umb": "UNIDAD"}, {"articulo": "1248", "nombre": "BANDEJA #1 BLANCA", "cantidad": 300, "umb": "PAQUETE"}], "mas": 1}]},
        {"id": "30", "nombre": "FUNDAS RODRIGUEZ", "ocs": 1, "lineas": 1, "unidades": 50,
         "esperadas": [{"orden": "10102390", "fecha": "2026-10-09", "dias": 11, "productos": [{"articulo": "7001", "nombre": "FUNDA 30x40", "cantidad": 50, "umb": "PAQUETE"}], "mas": 0}]},
        {"id": "41", "nombre": "COMERCIAL MIDA", "ocs": 1, "lineas": 1, "unidades": 30, "esperadas": []}]})
    cp = app.test_client()
    cp.get("/app/dev")                                          # Pedro
    tokp = csrf_de(cp)
    ca = app.test_client()                                      # Ana
    ca.set_cookie("sesion_app", ids.crear_sesion("8", "pc", "127.0.0.1")["sesion_id"], path="/app")
    toka = csrf_de(ca)

    def nueva_rec(factura, lineas_oc, marcados, no_esperados="", cliente=None, token=None, chofer="Juan Paulino"):
        cl, tk = cliente or cp, token or tokp
        mas_oc(*lineas_oc)
        r = registrar(c, u101, {"envio_id": str(uuid.uuid4()), "chofer": chofer, "placa": "L4218%02d" % (_oc_n[0] % 100), "placa_motivo": "", "placa_motivo_texto": "",
                                "factura": factura, "sitio_web": "", "proveedor_id": "8"})
        tid = r.get_json()["turno"]["id"]
        reloj.t += timedelta(minutes=1)
        cl.post("/app/turno/%s/atender" % tid, data={"csrf": tk})
        reloj.t += timedelta(minutes=1)
        r = cl.post("/app/turno/%s/rec" % tid, data={"csrf": tk, "proveedor_id": "8", "marcados": marcados, "no_esperados": no_esperados})
        m = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
        reloj.t += timedelta(minutes=1)
        return m.group(1), tid

    def contar(cl, tk, conteo_id, campos):
        cl.post("/app/conteo/%s/tomar" % conteo_id, data={"csrf": tk})
        cl.post("/app/conteo/%s/iniciar" % conteo_id, data={"csrf": tk})
        reloj.t += timedelta(minutes=2)
        r = cl.post("/app/conteo/%s/finalizar" % conteo_id, data=dict({"csrf": tk}, **campos))
        reloj.t += timedelta(minutes=1)
        return r

    pantallas = {}
    # A. El conteo de existencia iniciado por Pedro (3 productos: vaso con caja, bandeja, plato con fardo; la cuchara no esperada)
    rec_a, turno_a = nueva_rec("F-10021", [("1652", 500), ("1248", 300), ("1300", 200)], ["1652", "1248", "1300"], "5000")
    cp.post("/app/conteo/%s/tomar" % rec_a, data={"csrf": tokp})
    cp.post("/app/conteo/%s/iniciar" % rec_a, data={"csrf": tokp})
    cp.post("/app/conteo/%s/guardar" % rec_a, data={"csrf": tokp, "c_1248": "28"}, headers={"X-Requested-With": "fetch"})
    pantallas["conteo_existencia"] = "/app/conteo/" + rec_a
    # B. El recuento iniciado por Pedro: Ana contó con diferencia en la bandeja
    rec_b, _ = nueva_rec("F-10022", [("1652", 480), ("1248", 240)], ["1652", "1248"], cliente=ca, token=toka, chofer="Ramón Peña")
    contar(ca, toka, rec_b, {"c_1652": "41", "p_1652_1653": "1", "c_1248": "27"})
    rct_b = [x for x in rec.conteos_de_rec(rec_b) if x["numero"] == 2][0]["conteo_id"]
    cp.post("/app/conteo/%s/tomar" % rct_b, data={"csrf": tokp})
    cp.post("/app/conteo/%s/iniciar" % rct_b, data={"csrf": tokp})
    pantallas["recuento"] = "/app/conteo/" + rct_b
    # C. La llegada habilitada: Pedro atendió el turno (la llegada es suya) y el conteo de Ana cuadró
    rec_c, turno_c = nueva_rec("F-10023", [("1652", 520), ("1248", 250)], ["1652", "1248"], chofer="Eva Patrón")
    contar(ca, toka, rec_c, {"c_1652": "53", "c_1248": "30"})
    pantallas["llegada"] = "/app/llegada/" + rec_c
    # D. La diferencia persistente: el recuento de Pedro confirmó −1 bandeja y el plato con stock negativo
    rec_d, _ = nueva_rec("F-10024", [("1248", 260), ("1300", 120)], ["1248", "1300"], cliente=ca, token=toka, chofer="Nelson Cruz")
    contar(ca, toka, rec_d, {"c_1248": "29", "c_1300": "6"})
    rct_d = [x for x in rec.conteos_de_rec(rec_d) if x["numero"] == 2][0]["conteo_id"]
    contar(cp, tokp, rct_d, {"c_1248": "29", "c_1300": "6"})
    difs = [d for d in rec.diferencias_de(rec_d) if d["estado"] == "Persistente"]
    plato = [d for d in difs if d["master_id"] == "1300"] or difs          # el plato tenía stock negativo en el SIC: la marca visible
    pantallas["diferencia"] = "/app/diferencia/" + plato[0]["dif_id"] if difs else "/app/diferencias"
    # E. Recibida y en patio (21/10): Pedro atendió, Ana contó (cuadró), Pedro recibió completa; el camión no ha salido
    rec_e, turno_e = nueva_rec("F-10025", [("1652", 100), ("1248", 50)], ["1652", "1248"], chofer="Félix Soto")
    contar(ca, toka, rec_e, {"c_1652": "53", "c_1248": "30"})
    cp.post("/app/llegada/%s/confirmar" % rec_e, data={"csrf": tokp, "r_1652": "100", "r_1248": "50"})
    reloj.t += timedelta(minutes=1)
    # F. Igual que E, y el camión ya salió: la ficha con todo hecho. C9 (29/10): lo de E ya está en el estante y Compras no ha
    # registrado su entrada, así que el conteo de F lo suma al teórico (53 + 100 vasos, 30 + 50 bandejas) y Ana lo cuenta todo
    rec_f, turno_f = nueva_rec("F-10026", [("1652", 60), ("1248", 40)], ["1652", "1248"], chofer="Wilson Mena")
    contar(ca, toka, rec_f, {"c_1652": "153", "c_1248": "80"})
    cp.post("/app/llegada/%s/confirmar" % rec_f, data={"csrf": tokp, "r_1652": "60", "r_1248": "40"})
    reloj.t += timedelta(minutes=1)
    cp.post("/app/turno/%s/salida" % turno_f, data={"csrf": tokp})
    # Etapa 5 (E8): la llegada contada por Ana que espera la confirmación del encargado (Pedro); la ficha de oficina (Carla, ?como=20),
    # el inicio de la oficina y el expediente (Rosa, auditora, ?como=40). /app/dev?como=<id> abre sesión como esa persona (solo desarrollo).
    rec_g, turno_g = nueva_rec("F-10027", [("1652", 200), ("1248", 90)], ["1652", "1248"], chofer="Mario Peña")
    contar(ca, toka, rec_g, {"c_1652": "213", "c_1248": "120"})
    ca.post("/app/llegada/%s/guardar" % rec_g, data={"csrf": toka, "r_1652": "190", "r_1248": "90"})
    ca.post("/app/llegada/%s/terminar" % rec_g, data={"csrf": toka})
    reloj.t += timedelta(minutes=1)
    pantallas["llegada_confirmar"] = "/app/llegada/" + rec_g
    # 05/11: H, la llegada que Pedro reabrió después de ver lo esperado («Error al teclear») y Ana corrigió el vaso (190 → 200): la
    # confirmación marca la línea corregida y el expediente (Rosa, auditora) enseña el conteo original y el corregido
    rec_h, turno_h = nueva_rec("F-10028", [("1652", 200), ("1248", 90)], ["1652", "1248"], chofer="Luis Ortega")
    contar(ca, toka, rec_h, {"c_1652": "213", "c_1248": "120"})
    ca.post("/app/llegada/%s/guardar" % rec_h, data={"csrf": toka, "r_1652": "190", "r_1248": "90"})
    ca.post("/app/llegada/%s/terminar" % rec_h, data={"csrf": toka})
    reloj.t += timedelta(minutes=2)
    cp.post("/app/llegada/%s/reabrir" % rec_h, data={"csrf": tokp, "motivo": "error_teclear"})
    reloj.t += timedelta(minutes=1)
    ca.post("/app/llegada/%s/guardar" % rec_h, data={"csrf": toka, "r_1652": "200", "r_1248": "90"})
    ca.post("/app/llegada/%s/terminar" % rec_h, data={"csrf": toka})
    reloj.t += timedelta(minutes=1)
    pantallas["llegada_corregida"] = "/app/llegada/" + rec_h
    pantallas["expediente_corregido"] = "/app/expediente/" + rec_h
    pantallas["oficina"] = "/app/oficina/" + rec_e
    pantallas["oficina_inicio"] = "/app/?vista=oficina"
    pantallas["expediente"] = "/app/expediente/" + rec_d
    pantallas["diferencias"] = "/app/diferencias"
    pantallas["cola"] = "/app/cola"
    pantallas["inicio"] = "/app/"
    pantallas["conteos"] = "/app/conteos"
    pantallas["llegadas"] = "/app/llegadas"
    pantallas["recepciones"] = "/app/recepciones"
    pantallas["turno"] = "/app/turno/" + turno_a
    pantallas["ficha_estante"] = "/app/recepcion/" + rec_a
    pantallas["ficha_recuento"] = "/app/recepcion/" + rec_b
    pantallas["ficha_diferencias"] = "/app/recepcion/" + rec_d
    pantallas["ficha_camion"] = "/app/recepcion/" + rec_c
    pantallas["ficha_salida"] = "/app/recepcion/" + rec_e
    pantallas["ficha_hecha"] = "/app/recepcion/" + rec_f
    # C1: la TV con la agenda de hoy; MIDA llega sin cita y queda en espera
    reloj.t = reloj.t.replace(hour=10, minute=35)
    registrar(c, u101, {"envio_id": str(uuid.uuid4()), "chofer": "Pedro Mota", "placa": "L421877", "placa_motivo": "", "placa_motivo_texto": "", "factura": "M-5501", "sitio_web": "", "proveedor_id": "41"})
    # C2 (corte 3): FUNDAS avisa a las 13:20 que viene (a mano: 1 hora); PLASTIFAR tiene su OC con QR sin avisar
    reloj.t = reloj.t.replace(hour=13, minute=20)
    ext["viajes"].enlaces("101", ["10102400", "10102390"], "escenario")
    enlaces = {x["datos"]["orden"]: {"ruta": "/oc/" + x["datos"]["url"].rsplit("/", 1)[1]}          # 29/10: la dirección solo viaja en la copia oc.enlace
               for x in ext["recepcion"].cambios_pendientes(1000) if x["tipo"] == "oc.enlace" and x["datos"]["almacen"] == "101"}
    r = c.post(enlaces["10102390"]["ruta"], data={"manual": "60"}, environ_base={"REMOTE_ADDR": "10.1.0.250"})
    viaje_f = r.get_json()["viaje"]
    pantallas["oc_chofer"] = enlaces["10102400"]["ruta"]
    pantallas["oc_avisado"] = enlaces["10102390"]["ruta"]
    # C3: el conteo provisional de FUNDAS; Pedro lo toma, lo inicia y ya contó la funda
    prv_f = (viaje_f.get("conteo") or {}).get("conteo_id")
    if prv_f:
        reloj.t = reloj.t.replace(hour=13, minute=32)
        cp.post("/app/conteo/%s/tomar" % prv_f, data={"csrf": tokp})
        cp.post("/app/conteo/%s/iniciar" % prv_f, data={"csrf": tokp})
        cp.post("/app/conteo/%s/guardar" % prv_f, data={"csrf": tokp, "c_7001": "12"}, headers={"X-Requested-With": "fetch"})
        pantallas["conteo_provisional"] = "/app/conteo/" + prv_f
        pantallas["viaje_conteo"] = "/app/viaje/" + viaje_f["viaje_id"]
    reloj.t = reloj.t.replace(hour=14, minute=32)
    cod_tv = {p["almacen"]: p["codigo"] for p in alm.asegurar_pantallas(cfg.puertas)}
    pantallas["tv"] = "/pantalla/101-" + cod_tv["101"]
    datos = {"rec_a": rec_a, "rec_b": rec_b, "rec_c": rec_c, "rec_d": rec_d, "rec_e": rec_e, "rec_f": rec_f, "rec_g": rec_g, "rec_h": rec_h, "turno_a": turno_a, "turno_c": turno_c, "turno_e": turno_e, "turno_f": turno_f, "turno_g": turno_g,
             "rct_b": rct_b, "rct_d": rct_d, "dif": plato[0]["dif_id"] if difs else None, "u101": u101, "clave": CLAVE, "tokp": tokp, "toka": toka}
    return app, pantallas, tg, datos


def main():
    puerto = int(sys.argv[sys.argv.index("--puerto") + 1]) if "--puerto" in sys.argv else 8099
    nombre = sys.argv[sys.argv.index("--nombre") + 1] if "--nombre" in sys.argv else "capturas"
    una_sola("escenario", base_de_pruebas(nombre))     # 03/11/2026: dos escenarios a la vez se reescriben las mismas tablas
    app, pantallas, tg, _datos = armar(puerto, nombre)
    print("ESCENARIO LISTO en http://127.0.0.1:%d  (sesión: /app/dev = Pedro)" % puerto)
    for k, v in pantallas.items():
        print("  %-18s http://127.0.0.1:%d%s" % (k, puerto, v))
    (tmp / "pantallas.json").write_text(json.dumps(pantallas), encoding="utf-8")
    print("  pantallas.json:", tmp / "pantallas.json", flush=True)
    from waitress import serve
    try:
        serve(app, host="127.0.0.1", port=puerto, threads=4, ident="capturas")
    finally:
        tg.__exit__(None, None, None)


if __name__ == "__main__":
    main()
