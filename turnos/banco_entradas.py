# -*- coding: utf-8 -*-
"""
banco_entradas.py - La entrada del ERP ligada a la REC (corte 3, C4): las reglas puras (la consulta sin CTE, ligar por
referencia y por OC, la ambigüedad, el plazo en días hábiles), la REC recibida que reserva su OC hasta que se liga, la
copia rec.entrada_erp al WMS, el aviso a quien recibió, la tarea a Compras a los N días hábiles (y su cierre al ligarse),
el paso «Entrada en el ERP» de la ficha, la REC que nace del viaje con su viaje_id y el resumen.

    turnos\\.venv\\Scripts\\python turnos\\banco_entradas.py

Usa Recepcion_pruebas con el prefijo p_bentradas_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import io
import json
import re
import sys
import tempfile
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import entradas as E                                          # noqa: E402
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
        self.t = datetime(2026, 10, 19, 10, 0, 0, tzinfo=TZ)        # lunes

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="bentradas_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": ["2026-10-22"], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
        "almacenes": {"101": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1, "atencion_en": "miniapp"},
                      "202": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1},
                      "203": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1}}}), encoding="utf-8")
    (carpeta / "llegadas.json").write_text(json.dumps({"general": {"P90": 20.0}, "por_proveedor": {"PLASTIFAR SA": {"id": 8, "P90": 10.0}}}), encoding="utf-8")
    (carpeta / "duraciones.json").write_text(json.dumps({"n": 10, "minutos_general": {"mediana": 30.0}, "por_proveedor": {}, "tramos_unidades": [], "por_tramo_unidades": []}), encoding="utf-8")
    (carpeta / "avisos.json").write_text((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"), encoding="utf-8")
    (carpeta / "conteos.json").write_text(json.dumps({"umbral_menor_rd": 200, "menor_acumulada_rd": 200, "menor_acumulada_dias": 30, "recuento_misma_persona": False}), encoding="utf-8")
    (carpeta / "entradas.json").write_text(json.dumps({"dias_habiles": 2}), encoding="utf-8")
    return carpeta


# ── el SIC de mentira: OC, catálogo, stock, costo y las recepciones de compra ──
OC = []
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 53.0}, {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.47458}, {"ArticuloID": "1248", "CostoUltimo": 1022.3488}]
ENTRADAS = {"DPE": [], "OPT": []}
consultas = []


def sic_falso(sql):
    consultas.append(sql)
    if "TsupRecepcionMercancias rm" in sql and "Estado = 'Completa'" in sql and "RecepcionID" in sql and "rm.ReferenciaID" in sql:
        return list(ENTRADAS["OPT"] if "dbSICOptimar" in sql else ENTRADAS["DPE"])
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


siguiente_oc = [10102001]


def mas_oc():
    """Dos OC nuevas de PLASTIFAR (vaso y bandeja), con la fecha del reloj (dentro de la ventana P90); devuelve (oc_vaso, oc_bandeja)."""
    ids = []
    fecha = reloj.t.date().isoformat() if "reloj" in globals() else "2026-10-15"
    for aid, nombre, umb, cant in (("1652", "VASO #7", "UNIDAD", 500), ("1248", "BANDEJA #1", "PAQUETE", 300)):
        OC.append({"OrdenID": siguiente_oc[0], "Fecha": fecha, "ReferenciaID": "", "ArticuloID": aid, "MasterID": aid, "Factor": 1, "Descripcion": nombre, "MasterNombre": nombre,
                   "UMB": umb, "Cantidad": cant, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
        ids.append(str(siguiente_oc[0]))
        siguiente_oc[0] += 1
    return ids[0], ids[1]


siguiente_entrada = [10104600]


def entrada(base, orden, referencia, fecha, sucursal=101, proveedor=8, factura=None):
    e = {"RecepcionID": siguiente_entrada[0], "Fecha": fecha, "OrdenID": int(orden), "ProveedorID": proveedor, "SucursalID": sucursal,
         "ReferenciaID": referencia, "FacturaID": factura or referencia, "Estado": "Completa"}
    siguiente_entrada[0] += 1
    ENTRADAS[base].append(e)
    for o in OC:                                   # como en el SIC: la entrada consume lo pendiente de la OC
        if str(o["OrdenID"]) == str(orden):
            o["RecCantidad"] = o["Cantidad"]
    return e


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
sql = E.sql_entradas("dbX", ["REC-20261019-1000-001", "rec-20261019-1000-002 ", "otra cosa"], ["10102001", "x", 10102002], "20261012")
debe("rm.ReferenciaID IN ('REC-20261019-1000-001', 'REC-20261019-1000-002')" in sql and "rm.OrdenID IN (10102001, 10102002)" in sql and "Estado = 'Completa'" in sql and "Fecha >= '20261012'" in sql
     and "--" not in sql and "WITH " not in sql.upper().replace("WITH (NOLOCK)", ""), "la consulta: solo referencias con forma de REC y OC numéricas, Completa, desde la fecha, sin CTE ni comentarios")
debe(E.sql_entradas("dbX", ["mala"], ["x"], "20261012") is None, "sin candidatas no hay consulta")
try:
    E.sql_entradas("dbX", ["REC-20261019-1000-001"], [], "2026-10-12")
    debe(False, "la fecha mal formada se rechaza")
except ValueError:
    debe(True, "la fecha mal formada se rechaza")
n = E.normalizar({"RecepcionID": "10104600", "Fecha": "2026-10-19", "OrdenID": 10102001, "ProveedorID": 8, "SucursalID": "101", "ReferenciaID": " rec-20261019-1000-001 ", "FacturaID": "F-1"}, "DPE")
debe(n == {"id": 10104600, "base": "DPE", "fecha": "2026-10-19", "orden": "10102001", "proveedor_id": "8", "sucursal": 101, "referencia": "REC-20261019-1000-001", "factura": "F-1"},
     "normalizar: tipos y la referencia sin espacios en mayúsculas")
RA = {"rec_id": "REC-20261019-1000-001", "almacen": "101", "proveedor_id": "8", "recibida_fecha": "2026-10-19", "ocs": ["10102001", "10102002"]}
RB = {"rec_id": "REC-20261019-1000-002", "almacen": "101", "proveedor_id": "8", "recibida_fecha": "2026-10-19", "ocs": ["10102003"]}
e1 = {"id": 1, "base": "DPE", "fecha": "2026-10-18", "orden": "999", "proveedor_id": "8", "sucursal": 101, "referencia": "REC-20261019-1000-001", "factura": "F"}
e2 = {"id": 2, "base": "DPE", "fecha": "2026-10-19", "orden": "10102003", "proveedor_id": "8", "sucursal": 101, "referencia": "F-2", "factura": "F-2"}
ligas, amb = E.ligar([RA, RB], [e1, e2])
debe([(l["rec_id"], l["entrada"]["id"], l["fuente"]) for l in ligas] == [("REC-20261019-1000-001", 1, "referencia"), ("REC-20261019-1000-002", 2, "oc")] and amb == [],
     "por referencia aunque la fecha sea anterior; por OC cuando es la única del proveedor en la sucursal desde la fecha de recibida")
e3 = dict(e2, id=3, sucursal=202)
e4 = dict(e2, id=4, fecha="2026-10-18")
e5 = dict(e2, id=5, proveedor_id="9")
debe(E.ligar([RB], [e3, e4, e5]) == ([], []), "otra sucursal, fecha anterior a recibida u otro proveedor: no es candidata")
e6 = dict(e2, id=6, sucursal=102)
debe(E.ligar([RB], [e6])[0][0]["entrada"]["id"] == 6, "el 102 (Optimar) cuenta para el almacén 101")
ligas, amb = E.ligar([RB], [e2, dict(e2, id=7)])
debe(ligas == [] and amb == [{"rec_id": "REC-20261019-1000-002", "candidatas": [2, 7]}], "dos recepciones de la misma OC: ambigua, no se liga")
RC = dict(RB, rec_id="REC-20261019-1000-003")
ligas, amb = E.ligar([RB, RC], [e2])
debe(ligas == [] and [a["rec_id"] for a in amb] == ["REC-20261019-1000-002", "REC-20261019-1000-003"], "una recepción que dos REC reclaman por OC: ambigua para las dos")
debe(E.ligar([RB], [e2], ya_ligadas=[("DPE", 2)]) == ([], []), "una entrada ya ligada a otra REC no se vuelve a usar")
cfg = {"dias_sin_recepcion": {5, 6}, "feriados": {date(2026, 10, 22)}}
debe(E.vence_aviso(datetime(2026, 10, 19, 12, 0, tzinfo=TZ), 2, cfg) == date(2026, 10, 21) and E.vence_aviso(datetime(2026, 10, 21, 12, 0, tzinfo=TZ), 2, cfg) == date(2026, 10, 26)
     and E.vence_aviso(datetime(2026, 10, 23, 12, 0, tzinfo=TZ), 2, cfg) == date(2026, 10, 27),
     "el plazo en días hábiles: lunes → miércoles; miércoles → lunes (jueves feriado, fin de semana); viernes → martes")
d = E.datos_entrada_erp({"rec_id": "REC-1", "almacen": "101", "referencia": "REC - PLASTIFAR SA - 19/10", "proveedor_nombre": "PLASTIFAR SA"}, e2, "oc", "2026-10-19T12:00:00-04:00")
debe(d["entrada_erp_datos"][0]["entryID"] == "2" and d["estado_logistica"] == "Exportado ERP" and d["historial"]["documentos"] == "Entrada ERP 2 ligada por OC" and d["historial"]["usuario"] == "servicio de recepción",
     "la copia: P como la lista que teclea Compras (entryID), Q Exportado ERP y la fila del historial")

base = base_de_pruebas("bentradas")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
cfg_app = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
                 extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                        "TURNOS_DEV_USUARIO": "7", "TURNOS_BASE_URL": "http://127.0.0.1:8080", "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba()),
                        "TURNOS_SALIDA_DIR": str(tmp / "salida")})

with TelegramFalso(TOKEN_BOT) as tg:
    sic = SIC(consultar=sic_falso)
    par = Parametros(cfg_app.parametros_dir)
    app = crear_app(cfg_app, alm, par, telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=sic)
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rav, avisador, at, rec, ex, en, viajes = ext["ids"], ext["avisos"], ext["avisador"], ext["atencion"], ext["recepcion"], ext["existencia"], ext["entradas"], ext["viajes"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg_app.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731
    debe(par.entradas() == {"dias_habiles": 2} and en.dias_habiles() == 2, "entradas.json: 2 días hábiles")

    print("\n2. Una REC recibida reserva su OC hasta que el servicio liga su entrada del SIC (por referencia)")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"},
        {"id": "30", "nombre": "Gloria", "almacenes": "", "rol": "GERENCIA", "activo": True}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("20", 1020), ("30", 1030)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("30", "aprobador_ajustes", "", por="1")
    ids.asignar_funcion("7", "encargado", "101", por="1")      # etapa 5: Pedro es encargado del 101 (confirma la llegada, marca la salida)
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800}]})
    cp = app.test_client()
    cp.get("/app/dev")                                          # Pedro
    tokp = csrf_de(cp)
    ca = app.test_client()                                      # Ana
    ca.set_cookie("sesion_app", ids.crear_sesion("8", "pc", "127.0.0.1")["sesion_id"], path="/app")
    toka = csrf_de(ca)
    cc = app.test_client()                                      # Carla (Compras)
    cc.set_cookie("sesion_app", ids.crear_sesion("20", "pc", "127.0.0.1")["sesion_id"], path="/app")
    perfil_a = ids.perfil("8")

    def renovar():
        """Las sesiones de la mini app caducan: tras cada salto del reloj, sesiones y tokens nuevos."""
        global tokp, toka
        cp.get("/app/dev")
        tokp = csrf_de(cp)
        ca.set_cookie("sesion_app", ids.crear_sesion("8", "pc", "127.0.0.1")["sesion_id"], path="/app")
        toka = csrf_de(ca)
        cc.set_cookie("sesion_app", ids.crear_sesion("20", "pc", "127.0.0.1")["sesion_id"], path="/app")

    def rec_recibida(factura, marcados=("1652",)):
        """Un camión de PLASTIFAR contra dos OC nuevas: turno, REC, conteo de Ana que cuadra, llegada completa de Pedro. Devuelve (rec_id, oc_vaso, oc_bandeja, turno_id)."""
        oc_v, oc_b = mas_oc()
        sic.olvidar("oc|")
        r = registrar(c, u101, datos(proveedor_id="8", factura=factura))
        sic.olvidar("oc|")
        tid = r.get_json()["turno"]["id"]
        cp.post("/app/turno/%s/atender" % tid, data={"csrf": tokp})
        r = cp.post("/app/turno/%s/rec" % tid, data={"csrf": tokp, "proveedor_id": "8", "marcados": list(marcados)})
        m = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
        assert m, ("la REC no nació", factura, loc(r))
        rid = m.group(1)
        ex.tomar(rid, perfil_a)
        ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
        ca.post("/app/conteo/%s/finalizar" % rid, data={"csrf": toka, "c_1652": "53", "c_1248": "30"})
        esperado = {"1652": "500", "1248": "300"}
        cp.post("/app/llegada/%s/guardar" % rid, data=dict({"csrf": tokp}, **{"r_" + m: esperado[m] for m in marcados}))
        r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "tipo_entrega": "completa"})
        assert rec.rec(rid)["estado"] == "Recibida", (rid, loc(r))
        return rid, oc_v, oc_b, tid

    reloj.t = reloj.t.replace(hour=10, minute=30)
    rid_a, oc_va, oc_ba, _ = rec_recibida("A-1")
    ra = rec.rec(rid_a)
    debe(ra["estado"] == "Recibida" and ra["entrada_erp"] == "pendiente" and ra["entrada_erp_id"] is None, "REC A recibida: entrada del ERP pendiente")
    debe([x["conteoId"] for x in rec.recs_abiertas_servicio("101")] == [rid_a], "recibida y sin entrada: sigue reservando sus OC")
    r = en.revisar()
    debe(r == {"pendientes": 1, "ligadas": 0, "avisadas": 0, "ambiguas": 0, "sic": True}, "revisar sin recepciones en el SIC: 1 pendiente, nada que ligar (%s)" % r)
    debe(any("rm.ReferenciaID IN ('%s')" % rid_a in q and ("rm.OrdenID IN (%s)" % oc_va) in q for q in consultas[-2:]) and any("dbSICOptimar" in q for q in consultas[-2:]),
         "buscó por la referencia y la OC de la REC, en DPE y en Optimar")
    debe(alm.meta_leer("entrada_erp_revisado") == reloj.t.isoformat(timespec="seconds"), "y deja en meta cuándo revisó")
    tg.llamadas.clear()
    ent_a = entrada("DPE", oc_va, rid_a, "2026-10-19", factura="A-1")
    reloj.t = reloj.t.replace(hour=11, minute=0)
    r = en.revisar()
    ra = rec.rec(rid_a)
    debe(r["ligadas"] == 1 and ra["entrada_erp"] == "ligada" and ra["entrada_erp_id"] == ent_a["RecepcionID"] and ra["entrada_erp_base"] == "DPE" and str(ra["entrada_erp_fecha"]) == "2026-10-19"
         and ra["entrada_erp_fuente"] == "referencia" and ra["entrada_erp_factura"] == "A-1" and ra["entrada_erp_en"],
         "Compras registró la entrada con la REC en Referencia: ligada por referencia, con el número, la base, la fecha y la factura")
    debe(rec.recs_abiertas_servicio("101") == [], "al ligarse, la REC deja de reservar la OC (ajuste 8)")
    debe(rec.entradas_ligadas() == [("DPE", ent_a["RecepcionID"])], "la entrada queda tomada")
    cop = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "rec.entrada_erp"]
    dcop = cop[-1]["datos"]
    debe(len(cop) == 1 and cop[0]["rec_id"] == rid_a and dcop["entrada_erp_datos"][0]["entryID"] == str(ent_a["RecepcionID"]) and dcop["estado_logistica"] == "Exportado ERP"
         and dcop["historial"]["documentos"] == "Entrada ERP %d ligada por referencia" % ent_a["RecepcionID"] and dcop["historial"]["referencia"] == ra["referencia"],
         "la copia rec.entrada_erp al WMS: P con el entryID, Q Exportado ERP y la fila del historial")
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "ligada" in m["text"].lower()]
    debe(len(msgs) == 0, "nadie recibe aviso de la entrada ligada (E4, D5: se ve en la ficha de oficina y en el expediente)")
    html = cp.get("/app/recepcion/" + rid_a).get_data(as_text=True)
    debe('data-paso="erp" data-estado="hecho"' in html and ("entrada %d (DPE) por referencia" % ent_a["RecepcionID"]) in html, "la ficha: paso «Entrada en el ERP» hecho, con el número")
    r = en.revisar()
    debe(r["pendientes"] == 0 and r["ligadas"] == 0 and len([x for x in rec.cambios_pendientes(500) if x["tipo"] == "rec.entrada_erp"]) == 1, "volver a revisar no liga ni copia dos veces")

    print("\n3. Sin referencia: por la OC cuando es única; con dos candidatas no se liga; otra sucursal o fecha anterior no cuentan")
    reloj.t = reloj.t.replace(hour=11, minute=30)
    rid_b, oc_vb, oc_bb, _ = rec_recibida("B-1")
    entrada("DPE", oc_vb, "B-1", "2026-10-19")                     # Compras olvidó la referencia: puso la factura, como hoy
    r = en.revisar()
    rb = rec.rec(rid_b)
    debe(r["ligadas"] == 1 and rb["entrada_erp"] == "ligada" and rb["entrada_erp_fuente"] == "oc", "REC B: una sola recepción de su OC, del proveedor, en el 101, de hoy: ligada por OC")
    html = cp.get("/app/recepcion/" + rid_b).get_data(as_text=True)
    debe("por OC" in html, "la ficha lo dice: por OC")
    reloj.t = reloj.t.replace(hour=12, minute=0)
    rid_c, oc_vc, oc_bc, _ = rec_recibida("C-1")
    entrada("DPE", oc_vc, "C-x", "2026-10-19", sucursal=202)
    entrada("DPE", oc_bc, "C-y", "2026-10-16")
    r = en.revisar()
    debe(r["ligadas"] == 0 and r["ambiguas"] == 0 and rec.rec(rid_c)["entrada_erp"] == "pendiente", "REC C: una en el 202 y otra de antes de recibir: ninguna es candidata")
    entrada("DPE", oc_vc, "C-1", "2026-10-19")
    entrada("DPE", oc_vc, "C-2", "2026-10-19")
    r = en.revisar()
    debe(r["ligadas"] == 0 and r["ambiguas"] == 1 and rec.rec(rid_c)["entrada_erp"] == "pendiente", "dos recepciones de la misma OC el mismo día: ambigua, queda para Compras")
    entrada("OPT", oc_vc, rid_c, "2026-10-19", sucursal=102)
    r = en.revisar()
    rc = rec.rec(rid_c)
    debe(r["ligadas"] == 1 and rc["entrada_erp_base"] == "OPT" and rc["entrada_erp_fuente"] == "referencia", "con la referencia (en Optimar, sucursal 102) se liga aunque haya ambigüedad por OC")

    print("\n4. La tarea a Compras a los 2 días hábiles, su cierre al ligarse, y el fin de semana que no cuenta")
    reloj.t = reloj.t.replace(hour=14, minute=0)                 # lunes 19/10
    rid_d, oc_vd, oc_bd, _ = rec_recibida("D-1")
    tg.llamadas.clear()
    reloj.t = datetime(2026, 10, 20, 9, 0, tzinfo=TZ)            # martes: primer día hábil
    renovar()
    r = en.revisar()
    debe(r["avisadas"] == 0 and rec.rec(rid_d)["entrada_erp"] == "pendiente" and not rav.eventos_abiertos(tipo="entrada.pendiente"), "al día hábil 1 todavía no se avisa")
    reloj.t = datetime(2026, 10, 21, 9, 0, tzinfo=TZ)            # miércoles: segundo día hábil
    renovar()
    r = en.revisar()
    rd = rec.rec(rid_d)
    ev = rav.eventos_abiertos(tipo="entrada.pendiente", entidad_id=rid_d)
    debe(r["avisadas"] == 1 and rd["entrada_erp"] == "avisada" and rd["entrada_avisada_en"] and len(ev) == 1, "al segundo día hábil nace entrada.pendiente y la REC queda «avisada»")
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "Registrar la entrada en el SIC de" in m["text"]]
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1001 and rid_d in msgs[0]["text"] and "en Referencia" in msgs[0]["text"] and botones_de(msgs[0])[0]["callback_data"] == "verrec:" + rid_d
         and msgs[0]["text"].startswith("(auditoría) "),
         "la tarea, con el id para copiarlo en Referencia y el botón Ver REC, le llega al ADMIN con (auditoría): es del bot de auditoría y estamos en la transición (etapa 5)")
    av_ev = rav.avisos_de(ev[0]["evento_id"])
    debe(not any(a_["clase"] in ("recordatorio", "escalamiento") for a_ in av_ev), "en la transición, sin recordatorio ni escalamiento (los tendrá el bot de auditoría)")
    html = cc.get("/app/").get_data(as_text=True)
    debe("Registrar la entrada en el ERP" not in html, "el inicio de Carla no la tiene: en la transición la tarea es del ADMIN")
    html = cc.get("/app/recepcion/" + rid_d).get_data(as_text=True)
    debe('data-paso="erp" data-estado="actual"' in html and ("con %s en Referencia" % rid_d) in html and "Compras avisada el" in html, "la ficha: el paso actual dice qué poner en Referencia y que Compras fue avisada")
    r = en.revisar()
    debe(r["avisadas"] == 0 and len(rav.eventos_abiertos(tipo="entrada.pendiente", entidad_id=rid_d)) == 1, "una REC avisada no se vuelve a avisar")
    tg.llamadas.clear()
    entrada("DPE", oc_vd, rid_d, "2026-10-21")
    r = en.revisar()
    debe(r["ligadas"] == 1 and rec.rec(rid_d)["entrada_erp"] == "ligada" and not rav.eventos_abiertos(tipo="entrada.pendiente", entidad_id=rid_d), "Compras la registra con la referencia: ligada y la tarea cerrada")
    avisador.despachar()
    debe(any(a_["clase"] == "borrado" and "ligada por referencia" in a_["texto"] for a_ in rav.avisos_de(ev[0]["evento_id"])) and rav.visibles(ev[0]["evento_id"]) == [], "el mensaje del ADMIN se borra: ligada")
    reloj.t = datetime(2026, 10, 23, 15, 0, tzinfo=TZ)           # viernes
    renovar()
    rid_e, oc_ve, oc_be, _ = rec_recibida("E-1")
    reloj.t = datetime(2026, 10, 26, 9, 0, tzinfo=TZ)            # lunes: día hábil 1 (sábado y domingo no cuentan)
    renovar()
    r = en.revisar()
    debe(r["avisadas"] == 0 and rec.rec(rid_e)["entrada_erp"] == "pendiente", "recibida el viernes: el lunes todavía no (el fin de semana no cuenta)")
    reloj.t = datetime(2026, 10, 27, 9, 0, tzinfo=TZ)            # martes: día hábil 2
    renovar()
    r = en.revisar()
    debe(r["avisadas"] == 1 and rec.rec(rid_e)["entrada_erp"] == "avisada", "el martes sí")

    print("\n5. La REC que nace del viaje lleva su viaje_id; el resumen cuenta las REC sin entrada; la copia sale por sincronizar")
    reloj.t = datetime(2026, 10, 27, 10, 0, tzinfo=TZ)
    renovar()
    oc_vf, oc_bf = mas_oc()
    sic.olvidar("oc|")
    r = api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800, "esperadas": [
        {"orden": oc_vf, "fecha": "2026-10-26", "dias": 1, "productos": [{"articulo": "1652", "nombre": "VASO #7", "cantidad": 500, "umb": "UNIDAD"}], "mas": 0}]}]})
    codigo = r.get_json()["enlaces"][oc_vf].rsplit("/", 1)[1]
    v = c.post("/oc/" + codigo, data={"manual": "60"}, environ_base={"REMOTE_ADDR": "10.9.2.1"}).get_json()["viaje"]
    r = registrar(c, u101, datos(proveedor_id="8", factura="F-1"))
    tid = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % tid, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % tid, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652"]})
    m = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
    assert m, ("la REC del viaje no nació", r.status_code, loc(r), re.sub(r"<[^>]+>", " ", r.get_data(as_text=True))[:400])
    rid_f = m.group(1)
    debe(rec.rec(rid_f)["viaje_id"] == v["viaje_id"] and alm.viaje(v["viaje_id"])["estado"] == "llego", "la REC guarda el viaje que el turno cumplió")
    dia, ab = rec.datos_resumen(reloj.t.replace(hour=0, minute=0), reloj.t.replace(hour=23, minute=59), ["101"])
    debe(ab["entradas_pendientes"] == 1, "el resumen: 1 REC recibida sin entrada en el ERP (la E; la F no está recibida)")
    from resumen import _lineas_abiertos
    debe(any("sin entrada en el ERP" in x for x in _lineas_abiertos(ab)), "y lo dice en el texto del resumen")
    r = api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": 0, "limite": 100})
    tipos = {x["tipo"] for x in (r.get_json() or {}).get("copias") or []}
    debe("rec.entrada_erp" in tipos, "la copia rec.entrada_erp sale por sincronizar con las demás")

print()
if fallas:
    print("BANCO DE ENTRADAS: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE ENTRADAS: todo en orden")
