# -*- coding: utf-8 -*-
"""
banco_piloto.py - Tres mejoras antes del piloto (07/11/2026):
  1. Lo que llega sin OC con el camión todavía en el patio: el recordatorio a Compras a los 15 min (no a las 4 h) con «el camión sigue
     en el patio»; al salir el camión vuelve el plazo normal y, si quedó sin decidir, el encargado que confirmó recibe (sin sonido)
     «Lo sin OC de … quedó retenido: Compras no decidió».
  2. El chofer se negó a firmar el conduce: la foto sin firma y un testigo del equipo que confirma con [Confirmo]; la oficina, el
     correo, el expediente y, en la transición, el Admin con «(auditoría) Chofer se negó a firmar».
  3. Si faltan los encargados, confirma quien contó la llegada: con los dos marcados ausentes, directo; si ninguno confirma en 40 min,
     «Confirmar la llegada de … · por ausencia de los encargados»; «¿Ya salió?» y el conduce van a esa persona; el expediente lo marca y
     el Admin recibe «(auditoría) Confirmó quien contó».

    turnos\\.venv\\Scripts\\python turnos\\banco_piloto.py

Usa Recepcion_pruebas con el prefijo p_bpiloto_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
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
        self.t = datetime(2026, 11, 3, 9, 0, 0, tzinfo=TZ)     # martes

    def __call__(self):
        return self.t

    def mas(self, **kw):
        self.t += timedelta(**kw)


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="bpiloto_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": [], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
        "almacenes": {"101": {"apertura": "07:00", "cierre": "18:00", "almuerzo": None, "capacidad": 2, "atencion_en": "miniapp"},
                      "202": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1},
                      "203": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1}}}), encoding="utf-8")
    (carpeta / "llegadas.json").write_text(json.dumps({"general": {"P90": 20.0}, "por_proveedor": {"PLASTIFAR SA": {"id": 8, "P90": 10.0}}}), encoding="utf-8")
    (carpeta / "duraciones.json").write_text(json.dumps({"n": 10, "minutos_general": {"mediana": 30.0}, "por_proveedor": {}, "tramos_unidades": [], "por_tramo_unidades": []}), encoding="utf-8")
    (carpeta / "avisos.json").write_text((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"), encoding="utf-8")
    (carpeta / "conteos.json").write_text(json.dumps({"umbral_menor_rd": 200, "menor_acumulada_rd": 200, "menor_acumulada_dias": 30, "tope_gerencia_rd": 5000, "recuento_misma_persona": False}), encoding="utf-8")
    return carpeta


OC = []
siguiente_oc = [10103001]
# un producto por caso: lo recibido sin entrada en el SIC de un caso no cambia el teórico del estante de otro
CATALOGO = [{"ArticuloID": a, "Nombre": n, "UMB": u, "ProveedorID": "8", "MasterID": "", "Factor": 1}
            for a, n, u in (("1652", "VASO #7", "UNIDAD"), ("1248", "BANDEJA #1", "PAQUETE"), ("2001", "PLATO #9", "PAQUETE"), ("2002", "TENEDOR", "PAQUETE"), ("2003", "CUCHILLO", "PAQUETE"),
                            ("2004", "SERVILLETA", "PAQUETE"), ("2005", "SORBETE", "PAQUETE"),
                            ("5000", "CUCHARA SOPERA", "PAQUETE"))]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}, {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0},
         {"ArticuloID": "2001", "AlmacenID": 101, "Exist": 10.0}, {"ArticuloID": "2002", "AlmacenID": 101, "Exist": 12.0},
         {"ArticuloID": "2003", "AlmacenID": 101, "Exist": 5.0}, {"ArticuloID": "2004", "AlmacenID": 101, "Exist": 7.0}, {"ArticuloID": "2005", "AlmacenID": 101, "Exist": 9.0}, {"ArticuloID": "5000", "AlmacenID": 101, "Exist": 0.0}]
COSTOS = [{"ArticuloID": a, "CostoUltimo": c} for a, c in (("1652", 48.47), ("1248", 1022.35), ("2001", 80.0), ("2002", 35.0), ("2003", 30.0), ("2004", 25.0), ("2005", 15.0), ("5000", 20.0))]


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
         "factura": "F-%08d" % (uuid.uuid4().int % 100000000), "sitio_web": "", "proveedor_id": "8"}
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


def botones_de(cuerpo):
    rm = cuerpo.get("reply_markup") or {}
    if isinstance(rm, str):
        rm = json.loads(rm)
    return [b for fila in rm.get("inline_keyboard", []) for b in fila]


def chats(mensajes):
    return sorted({int(m["chat_id"]) for m in mensajes})


CHAT = {"1": 1001, "6": 1006, "7": 1007, "8": 1008, "13": 1013, "20": 1020}

base = base_de_pruebas("bpiloto")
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
    ids, rav, avisador, rec, bot, rb, jornada = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["recibo"], ext["jornada"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731
    offset = [None]

    def enviados():
        return [c for m, c in tg.llamadas if m in ("sendMessage", "sendDocument")]

    def texto_de(m):
        return m.get("text") or m.get("caption") or ""

    def boton(chat, datos_):
        mid = [x for x in tg.enviados if str(x["chat_id"]) == str(chat)][-1]["message_id"]
        tg.llega_boton(chat, mid, datos_, nombre="x")
        offset[0], res = bot.una_vuelta(offset[0])
        avisador.despachar()
        return res

    def oc(art, cant):
        OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-11-02", "ReferenciaID": "", "ArticuloID": art, "MasterID": art, "Factor": 1,
                   "Descripcion": next(c["Nombre"] for c in CATALOGO if c["ArticuloID"] == art), "MasterNombre": next(c["Nombre"] for c in CATALOGO if c["ArticuloID"] == art),
                   "UMB": next(c["UMB"] for c in CATALOGO if c["ArticuloID"] == art), "Cantidad": cant, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
        siguiente_oc[0] += 1
        sic.olvidar("oc|")

    def nueva_rec(cli, tok, art, cant, no_esperados=""):
        """Un camión de PLASTIFAR con su OC: lo atiende `cli`, crea la REC y cuenta el estante él mismo. Devuelve (rec_id, turno_id)."""
        oc(art, cant)
        tid = registrar(app.test_client(), u101, datos()).get_json()["turno"]["id"]
        avisador.despachar()
        cli.post("/app/turno/%s/atender" % tid, data={"csrf": tok})
        r = cli.post("/app/turno/%s/rec" % tid, data={"csrf": tok, "proveedor_id": "8", "marcados": [art], "no_esperados": no_esperados, "sin_provisional": "1"})
        m_ = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
        if not m_:
            raise SystemExit("no se creó la REC: %s %s · %s" % (r.status_code, loc(r), r.get_data(as_text=True)[:300]))
        rid = m_.group(1)
        cli.post("/app/recepcion/%s/estante" % rid, data={"csrf": tok, "quien": "yo"})
        cli.post("/app/conteo/%s/iniciar" % rid, data={"csrf": tok})
        campos = {"csrf": tok, "c_" + art: "%g" % next(s["Exist"] for s in STOCK if s["ArticuloID"] == art)}
        if no_esperados:
            campos["c_" + no_esperados] = "0"
        cli.post("/app/conteo/%s/finalizar" % rid, data=campos)
        avisador.despachar()
        return rid, tid

    print("1. El 101: Santa y Pedro encargados; Ana y Otto del equipo; Carla de Compras; el Admin")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "6", "nombre": "Santa", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "13", "nombre": "Otto", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "101", "rol": "COMPRAS", "activo": True, "correo": "carla@x"}]})
    for uid, chat in CHAT.items():
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("6", "encargado", "101", por="1")
    ids.asignar_funcion("7", "encargado", "101", por="1")
    ids.asignar_funcion("20", "compras", "", por="1")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 1, "lineas": 1, "unidades": 100}]})
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    cli, tok = {}, {}
    for uid in CHAT:
        cli[uid] = app.test_client()
        cli[uid].set_cookie("sesion_app", sesion(uid), path="/app")
        tok[uid] = csrf_de(cli[uid])
    debe(all(tok.values()), "los seis entran a la mini app")

    # ── 1. Lo sin OC con el camión en el patio ──────────────────────────────
    print("\n2. Lo que llega sin OC con el camión todavía en el patio")
    tg.llamadas.clear()
    rid1, t1 = nueva_rec(cli["7"], tok["7"], "1652", 500, no_esperados="5000")
    ne1 = [l for l in rec.rec(rid1)["lineas"] if l["no_esperado"]][0]
    ev1 = rav.eventos_abiertos(tipo="no_esperado.autorizar", entidad_id=ne1["linea_id"])[0]
    m1 = [m for m in enviados() if "No esperado de PLASTIFAR SA" in texto_de(m)]
    rec1 = [a for a in rav.avisos_de(ev1["evento_id"]) if a["clase"] == "recordatorio"]
    debe(chats(m1) == [1020] and "el camión sigue en el patio" in texto_de(m1[0]) and len(rec1) == 1
         and rec1[0]["programado_para"] == ev1["creado_en"] + timedelta(minutes=15) and "el camión sigue en el patio" in rec1[0]["texto"],
         "Pedro crea la REC con la CUCHARA sin OC: a Carla «No esperado de PLASTIFAR SA · … · el camión sigue en el patio»; el recordatorio a los 15 min, no a las 4 h")
    reloj.mas(minutes=16)
    tg.llamadas.clear()
    d = avisador.despachar()
    mr = [m for m in enviados() if "No esperado de PLASTIFAR SA" in texto_de(m)]
    debe(chats(mr) == [1020] and "el camión sigue en el patio" in texto_de(mr[0]) and not mr[0].get("disable_notification") and d["borrados"] >= 1,
         "a los 16 min, el recordatorio: «el camión sigue en el patio», con sonido; el anterior se borra")
    cli["8"].post("/app/llegada/%s/guardar" % rid1, data={"csrf": tok["8"], "r_1652": "500", "r_5000": "3"})
    cli["8"].post("/app/llegada/%s/terminar" % rid1, data={"csrf": tok["8"]})
    avisador.despachar()
    r = cli["7"].post("/app/llegada/%s/confirmar" % rid1, data={"csrf": tok["7"]})
    avisador.despachar()
    debe(rec.rec(rid1)["estado"] == "Recibida" and rec.rec(rid1)["recibida_por"] == "7" and rec.linea(ne1["linea_id"])["autorizacion"] == "pendiente",
         "Pedro confirma la llegada (completa); la CUCHARA sigue retenida: Compras no ha decidido")
    tg.llamadas.clear()
    res = boton(1007, "salio:" + t1)
    avisos_ev1 = rav.avisos_de(ev1["evento_id"])
    rec_pend = [a for a in avisos_ev1 if a["clase"] == "recordatorio" and a["estado"] == "pendiente"]
    mret = [m for m in enviados() if "quedó retenido" in texto_de(m)]
    debe(alm.obtener(t1)["salida"] and len(rec_pend) == 1 and rec_pend[0]["programado_para"] == ev1["creado_en"] + timedelta(minutes=240)
         and "patio" not in rec_pend[0]["texto"] and "No esperado de PLASTIFAR SA" in rec_pend[0]["texto"],
         "el camión sale (Pedro, desde el bot): a Carla le vuelve el plazo normal: recordatorio a las 4 h de creado, sin «el camión sigue en el patio»")
    debe(chats(mret) == [1007] and texto_de(mret[0]).startswith("<b>Lo sin OC de PLASTIFAR SA quedó retenido: Compras no decidió</b>") and "CUCHARA SOPERA" in texto_de(mret[0])
         and mret[0].get("disable_notification"),
         "a Pedro, el encargado que confirmó (no a Santa), sin sonido: «Lo sin OC de PLASTIFAR SA quedó retenido: Compras no decidió» (%s)" % [texto_de(m)[:70] for m in mret])
    ev_ret = rav.eventos_abiertos(tipo="no_esperado.retenido", entidad_id=rid1)
    debe(ev_ret == [] and rav.hubo_evento("no_esperado.retenido", "recepcion", rid1), "es informativo: salió y se cerró solo")
    boton(1020, "autorizar_ne:" + ne1["linea_id"])
    debe(rec.linea(ne1["linea_id"])["autorizacion"] == "autorizado" and not [a for a in rav.avisos_de(ev1["evento_id"]) if a["estado"] == "pendiente"],
         "Carla autoriza después: el recordatorio de las 4 h se cancela")

    # ── 2. El chofer se negó a firmar el conduce ────────────────────────────
    print("\n3. El chofer se negó a firmar el conduce")
    reloj.t = reloj.t.replace(hour=11, minute=0)
    rid2, t2 = nueva_rec(cli["7"], tok["7"], "1248", 300)
    cli["8"].post("/app/llegada/%s/guardar" % rid2, data={"csrf": tok["8"], "r_1248": "280"})          # faltan 20: el conduce es obligatorio
    cli["8"].post("/app/llegada/%s/terminar" % rid2, data={"csrf": tok["8"]})
    avisador.despachar()
    html = cli["7"].get("/app/llegada/%s" % rid2).get_data(as_text=True)
    opciones = re.findall(r'<select name="testigo"[^>]*>(.*?)</select>', html, re.S)
    debe("data-sin-firma" in html and opciones and ">Ana<" in opciones[0] and ">Otto<" in opciones[0] and ">Santa<" in opciones[0] and ">Pedro<" not in opciones[0],
         "la confirmación de Pedro trae «El chofer se negó a firmar» con los testigos posibles: Ana, Otto y Santa (Pedro no: es quien confirma)")
    r = cli["7"].post("/app/llegada/%s/confirmar" % rid2, data={"csrf": tok["7"], "sin_firma": "1", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    debe("Elija+un+testigo" in loc(r) and rec.rec(rid2)["estado"] == "Llegada contada", "sin testigo, no confirma: «Elija un testigo del equipo (no puede ser quien confirma)»")
    r = cli["7"].post("/app/llegada/%s/confirmar" % rid2, data={"csrf": tok["7"], "sin_firma": "1", "testigo": "7"}, content_type="multipart/form-data")
    debe("Elija+un+testigo" in loc(r) and rec.rec(rid2)["estado"] == "Llegada contada", "con él mismo de testigo: tampoco (no puede ser quien confirma)")
    rid2c, t2c = nueva_rec(cli["7"], tok["7"], "2003", 10)
    cli["8"].post("/app/llegada/%s/guardar" % rid2c, data={"csrf": tok["8"], "r_2003": "8"})
    cli["8"].post("/app/llegada/%s/terminar" % rid2c, data={"csrf": tok["8"]})
    r = cli["7"].post("/app/llegada/%s/confirmar" % rid2c, data={"csrf": tok["7"], "sin_firma": "1", "testigo": "8"}, content_type="multipart/form-data")
    debe("foto+del+conduce+sin+firma" in loc(r) and "conduce+firmado" not in loc(r) and rec.rec(rid2c)["estado"] == "Llegada contada",
         "sin ninguna foto, pide «la foto del conduce sin firma» (no «firmado»)")
    cli["7"].post("/app/llegada/%s/confirmar" % rid2c, data={"csrf": tok["7"], "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    alm.salida_qr(t2c)
    tg.llamadas.clear()
    r = cli["7"].post("/app/llegada/%s/confirmar" % rid2, data={"csrf": tok["7"], "sin_firma": "1", "testigo": "8", "conduce": (io.BytesIO(JPG), "c.jpg")},
                      content_type="multipart/form-data")
    avisador.despachar()
    e2 = rec.entrega(rid2)
    debe(rec.rec(rid2)["estado"] == "Recibida" and e2["tipo"] == "incompleta" and e2["sin_firma"] and e2["testigo_id"] == "8" and e2["testigo_confirmado_en"] is None,
         "con la foto sin firma y Ana de testigo: Recibida, incompleta, «sin firma, testigo pendiente»")
    mt = [m for m in enviados() if "se negó a firmar" in texto_de(m)]
    m_ana = [m for m in mt if int(m["chat_id"]) == 1008]
    debe(len(m_ana) == 1 and texto_de(m_ana[0]).startswith("<b>Confirma que el chofer de PLASTIFAR SA se negó a firmar</b>") and "lo pide Pedro" in texto_de(m_ana[0])
         and [b["text"] for b in botones_de(m_ana[0])] == ["Confirmo"] and not m_ana[0].get("disable_notification"),
         "a Ana (la testigo), con sonido: «Confirma que el chofer de PLASTIFAR SA se negó a firmar» · lo pide Pedro, con [Confirmo]")
    m_adm = [m for m in mt if int(m["chat_id"]) == 1001]
    debe(len(m_adm) == 1 and texto_de(m_adm[0]).startswith("(auditoría) <b>Chofer se negó a firmar · PLASTIFAR SA</b>") and "testigo: Ana" in texto_de(m_adm[0]),
         "en la transición, al Admin: «(auditoría) Chofer se negó a firmar · PLASTIFAR SA» · testigo: Ana")
    m_fin = [m for m in enviados() if "recepción finalizada" in texto_de(m) and int(m["chat_id"]) == 1020]
    correos = [p.read_text(encoding="utf-8") for p in (tmp / "salida").glob("*.html") if "carla@x" in p.name]
    debe(m_fin and "el chofer se negó a firmar · testigo: Ana" in texto_de(m_fin[-1]) and any("data-sin-firma" in x and "El chofer se negó a firmar · testigo: Ana" in x for x in correos),
         "Compras: «recepción finalizada» dice «el chofer se negó a firmar · testigo: Ana», y el correo de cierre también")
    debe(not [m for m in mt if int(m["chat_id"]) in (1006, 1013)], "Santa y Otto no reciben nada de esto")
    html = cli["7"].get("/app/recepcion/%s" % rid2).get_data(as_text=True)
    debe('data-sin-firma="pendiente"' in html and "testigo: <b>Ana</b>" in html and "data-confirmo-testigo" not in html,
         "la ficha de Pedro dice «El chofer se negó a firmar · testigo: Ana · testigo pendiente» (el botón es solo de Ana)")
    r = cli["13"].post("/app/recepcion/%s/testigo" % rid2, data={"csrf": tok["13"]})
    debe("otra+persona" in loc(r) and rec.entrega(rid2)["testigo_confirmado_en"] is None, "Otto no puede confirmar por Ana: «El testigo de este conduce es otra persona.»")
    tg.llamadas.clear()
    res = boton(1008, "testigo:" + rid2)
    debe(rec.entrega(rid2)["testigo_confirmado_en"] is not None and any(str(e["chat_id"]) == "1008" and e["text"].startswith("✓ Confirmado por usted") for e in tg.editados)
         and not rav.eventos_abiertos(tipo="conduce.testigo", entidad_id=rid2),
         "Ana toca [Confirmo]: queda confirmado; su mensaje pasa a la línea gris")
    cadm = app.test_client(); cadm.set_cookie("sesion_app", sesion("1"), path="/app")
    hx = cadm.get("/app/expediente/%s" % rid2).get_data(as_text=True)
    debe("El chofer se negó a firmar · testigo: Ana (confirmó)" in hx and "El testigo confirmó que el chofer se negó a firmar" in hx,
         "el expediente: la bandera «El chofer se negó a firmar · testigo: Ana (confirmó)» y, en la línea de tiempo, la confirmación del testigo")
    # sin conduce obligatorio, la opción no procede
    rid2b, t2b = nueva_rec(cli["7"], tok["7"], "2002", 40)
    cli["8"].post("/app/llegada/%s/guardar" % rid2b, data={"csrf": tok["8"], "r_2002": "40"})
    cli["8"].post("/app/llegada/%s/terminar" % rid2b, data={"csrf": tok["8"]})
    r = cli["7"].post("/app/llegada/%s/confirmar" % rid2b, data={"csrf": tok["7"], "sin_firma": "1", "testigo": "8"}, content_type="multipart/form-data")
    debe("no+lleva+conduce" in loc(r) and rec.rec(rid2b)["estado"] == "Llegada contada", "en una entrega completa no hay conduce: «Esta entrega no lleva conduce: quite «El chofer se negó a firmar».»")
    cli["7"].post("/app/llegada/%s/confirmar" % rid2b, data={"csrf": tok["7"]}, content_type="multipart/form-data")
    avisador.despachar()
    debe(rec.rec(rid2b)["estado"] == "Recibida" and not rec.entrega(rid2b)["sin_firma"], "sin la opción, confirma normal")

    # ── 3a. Los dos encargados ausentes ─────────────────────────────────────
    print("\n4. Los dos encargados marcados ausentes: confirma quien contó")
    for t_ in (t1, t2, t2b):
        if not alm.obtener(t_).get("salida"):
            alm.salida_qr(t_)
    hoy = reloj.t.date()
    r = cli["13"].post("/app/ausencia", data={"csrf": tok["13"], "usuario_id": "7", "hasta": hoy.isoformat()})
    debe(r.status_code == 403, "Otto no marca la ausencia de Pedro (solo el Admin o el propio encargado)")
    r = cli["13"].post("/app/ausencia", data={"csrf": tok["13"], "hasta": hoy.isoformat()})
    debe("Solo+se+marca+ausente+a+un+encargado" in loc(r), "ni la suya: Otto no es encargado")
    r = cli["7"].post("/app/ausencia", data={"csrf": tok["7"], "hasta": (hoy - timedelta(days=1)).isoformat()})
    debe("ya+pas" in loc(r) and ids.ausentes() == {}, "una fecha que ya pasó no vale")
    r = cli["1"].post("/app/ausencia", data={"csrf": tok["1"], "usuario_id": "6", "hasta": hoy.isoformat(), "volver": "vinculos"})
    debe("/app/vinculos" in loc(r) and "Santa+queda+ausente" in loc(r) and ids.ausentes() == {"6": hoy.isoformat()}, "el Admin marca a Santa ausente hasta hoy desde «Vínculos y funciones»")
    hv = cli["1"].get("/app/vinculos").get_data(as_text=True)
    debe('data-ausencia="6"' in hv and "ausente hasta el %s" % hoy.strftime("%d/%m") in hv and 'data-ausencia="7"' in hv, "«Vínculos y funciones» muestra la ausencia de Santa y deja marcar a Pedro")
    r = cli["7"].post("/app/ausencia", data={"csrf": tok["7"], "hasta": hoy.isoformat()})
    hi = cli["7"].get("/app/").get_data(as_text=True)
    debe("Pedro+queda+ausente" in loc(r) and 'data-ausente="%s"' % hoy.isoformat() in hi and set(ids.ausentes()) == {"6", "7"}, "Pedro se marca ausente desde su inicio («¿No va a estar?»)")
    tg.llamadas.clear()
    rid3, t3 = nueva_rec(cli["8"], tok["8"], "2001", 60)
    cli["8"].post("/app/llegada/%s/guardar" % rid3, data={"csrf": tok["8"], "r_2001": "60"})
    r = cli["8"].post("/app/llegada/%s/terminar" % rid3, data={"csrf": tok["8"]})
    avisador.despachar()
    r3 = rec.rec(rid3)
    debe(r3["estado"] == "Llegada contada" and r3["confirmar_delegado_a"] == "8" and r3["confirmar_delegado_motivo"] == "ausentes" and ("/app/llegada/" + rid3) in loc(r)
         and not [m for m in enviados() if "Confirmar la llegada" in texto_de(m)],
         "Ana atiende, cuenta y termina: con los dos ausentes la confirmación pasa directo a ella (sin mensaje a los encargados)")
    html = cli["8"].get("/app/llegada/%s" % rid3).get_data(as_text=True)
    debe("Revisar y confirmar" in html and ">Esperado<" in html and "Confirmar recibido" in html, "su pantalla es la de confirmar: esperado contra recibido")
    tg.llamadas.clear()
    r = cli["8"].post("/app/llegada/%s/confirmar" % rid3, data={"csrf": tok["8"]}, content_type="multipart/form-data")
    avisador.despachar()
    m_adm = [m for m in enviados() if "Confirmó quien contó" in texto_de(m)]
    debe(rec.rec(rid3)["estado"] == "Recibida" and rec.rec(rid3)["recibida_por"] == "8" and chats(m_adm) == [1001]
         and texto_de(m_adm[0]).startswith("(auditoría) <b>Confirmó quien contó · PLASTIFAR SA</b>") and "los encargados estaban marcados ausentes" in texto_de(m_adm[0]),
         "Ana confirma; al Admin: «(auditoría) Confirmó quien contó · PLASTIFAR SA» · Ana · los encargados estaban marcados ausentes")
    reloj.mas(minutes=31)
    tg.llamadas.clear()
    jornada.correr()
    avisador.despachar()
    m6 = [m for m in enviados() if "¿Ya salió el camión" in texto_de(m)]
    debe(chats(m6) == [1008], "a los 31 min, «¿Ya salió el camión?» le llega a Ana, que confirmó (no a Santa ni a Pedro)")
    res = boton(1008, "salio:" + t3)
    debe(alm.obtener(t3)["salida"] and alm.obtener(t3)["salida_origen"] == "bot", "Ana marca la salida desde el bot (ese camión es suyo)")
    hx = cadm.get("/app/expediente/%s" % rid3).get_data(as_text=True)
    debe("Confirmó quien contó, por ausencia de los encargados" in hx and "La confirmación pasó a quien contó" in hx and "los encargados estaban marcados ausentes" in hx,
         "el expediente: la bandera «Confirmó quien contó, por ausencia de los encargados» y, en la línea de tiempo, a quién pasó y por qué")
    cli["1"].post("/app/ausencia", data={"csrf": tok["1"], "usuario_id": "6", "accion": "quitar", "volver": "vinculos"})
    cli["7"].post("/app/ausencia", data={"csrf": tok["7"], "accion": "quitar"})
    debe(ids.ausentes() == {}, "Santa y Pedro vuelven («Quitar la ausencia» y «Ya volví»)")

    # ── 3b. Ningún encargado confirma en 40 min ─────────────────────────────
    print("\n5. Ningún encargado confirma en 40 minutos: confirma quien contó")
    reloj.t = reloj.t.replace(hour=14, minute=0)
    rid4, t4 = nueva_rec(cli["13"], tok["13"], "2005", 50)
    tg.llamadas.clear()
    cli["13"].post("/app/llegada/%s/guardar" % rid4, data={"csrf": tok["13"], "r_2005": "45"})            # faltan 5: el conduce va con la confirmación
    cli["13"].post("/app/llegada/%s/terminar" % rid4, data={"csrf": tok["13"]})
    avisador.despachar()
    m5 = [m for m in enviados() if "Confirmar la llegada de PLASTIFAR SA" in texto_de(m)]
    debe(chats(m5) == [1006, 1007] and rec.rec(rid4)["confirmar_delegado_a"] is None, "Otto termina de contar: «Confirmar la llegada» a Santa y Pedro, como siempre")
    reloj.mas(minutes=39)
    jornada.correr()
    avisador.despachar()
    debe(rec.rec(rid4)["confirmar_delegado_a"] is None, "a los 39 min todavía no pasa a nadie")
    reloj.mas(minutes=1)
    tg.llamadas.clear()
    jornada.correr()
    avisador.despachar()
    m_otto = [m for m in enviados() if "por ausencia de los encargados" in texto_de(m)]
    r4 = rec.rec(rid4)
    debe(r4["confirmar_delegado_a"] == "13" and r4["confirmar_delegado_motivo"] == "sin_respuesta" and chats(m_otto) == [1013]
         and texto_de(m_otto[0]).startswith("<b>Confirmar la llegada de PLASTIFAR SA · por ausencia de los encargados</b>") and [b["text"] for b in botones_de(m_otto[0])] == ["Confirmar"]
         and not m_otto[0].get("disable_notification"),
         "a los 40 min sin confirmar: a Otto, que la contó, «Confirmar la llegada de PLASTIFAR SA · por ausencia de los encargados», con sonido y [Confirmar]")
    debe(jornada.correr().get("por_ausencia") is None, "no se repite")
    hi = cli["13"].get("/app/").get_data(as_text=True)
    debe('data-tarea="llegada.confirmar_ausencia"' in hi, "y le queda la tarea en «Para usted ahora»")
    tg.llamadas.clear()
    r = cli["13"].post("/app/llegada/%s/confirmar" % rid4, data={"csrf": tok["13"], "conduce": (io.BytesIO(JPG), "c.jpg"), "v_2005": "3", "vm_2005": "vencido"},
                       content_type="multipart/form-data")
    avisador.despachar()
    docs = [d for d in tg.documentos if "DEV-" in (d.get("nombre") or "") or (d.get("caption") or "").startswith("<b>Conduce")]
    m_adm = [m for m in enviados() if "Confirmó quien contó" in texto_de(m)]
    debe(rec.rec(rid4)["estado"] == "Recibida" and rec.rec(rid4)["recibida_por"] == "13" and not rav.eventos_abiertos(entidad="recepcion", entidad_id=rid4, tipo="llegada.confirmar")
         and not rav.eventos_abiertos(entidad="recepcion", entidad_id=rid4, tipo="llegada.confirmar_ausencia"),
         "Otto confirma (incompleta, con conduce); se retiran el «Confirmar» de los encargados y el suyo")
    debe(sorted(str(d["chat_id"]) for d in docs) == ["1013", "1020"], "el conduce en PDF va a Otto, que confirmó, y a Compras: no a Santa ni a Pedro (%s)" % [d["chat_id"] for d in docs])
    debe(chats(m_adm) == [1001] and "ningún encargado confirmó a tiempo" in texto_de(m_adm[0]), "al Admin: «(auditoría) Confirmó quien contó» · ningún encargado confirmó a tiempo")
    reloj.mas(minutes=31)
    tg.llamadas.clear()
    jornada.correr()
    avisador.despachar()
    debe(chats([m for m in enviados() if "¿Ya salió el camión" in texto_de(m)]) == [1013], "«¿Ya salió el camión?» a Otto")
    ids.desvincular("13", por="1")
    rid5, t5 = nueva_rec(cli["8"], tok["8"], "2004", 20)
    cli["8"].post("/app/llegada/%s/guardar" % rid5, data={"csrf": tok["8"], "r_2004": "20"})
    cli["8"].post("/app/llegada/%s/terminar" % rid5, data={"csrf": tok["8"]})
    reloj.mas(minutes=40)
    jornada.correr()
    avisador.despachar()
    cli["8"].post("/app/llegada/%s/confirmar" % rid5, data={"csrf": tok["8"]}, content_type="multipart/form-data")
    avisador.despachar()
    reloj.mas(minutes=31)
    tg.llamadas.clear()
    jornada.correr()
    avisador.despachar()
    debe(rec.rec(rid5)["recibida_por"] == "8" and chats([m for m in enviados() if "¿Ya salió el camión" in texto_de(m)]) == [1008],
         "otra llegada: Ana confirma a los 40 min y recibe su «¿Ya salió?» (Otto, sin vínculo, ya no recibe nada)")

print()
if fallas:
    print("BANCO DEL PILOTO: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DEL PILOTO: todo en orden")
