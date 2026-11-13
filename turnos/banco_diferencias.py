# -*- coding: utf-8 -*-
"""
banco_diferencias.py - La diferencia que queda después del recuento (corte 2, F4): las reglas puras (la decisión, los
días hábiles, el estado del conteo), el aviso «por decidir», el ajuste hasta el tope con su referencia, el ajuste que pide
gerencia (aprobar por el bot, rechazar con motivo), la investigación del auditor (tomar, vencimientos, cerrar) y las
copias del Header (cerrado con ajuste, referencia del SIC, investigación).

    turnos\\.venv\\Scripts\\python turnos\\banco_diferencias.py

Usa Recepcion_pruebas con el prefijo p_bdif_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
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

import diferencias as D                                       # noqa: E402
import identidad as I                                         # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema        # noqa: E402
from config import Config                                     # noqa: E402
from parametros import Parametros                             # noqa: E402
from resolucion import ErrorDecision                          # noqa: E402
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
tmp = Path(tempfile.mkdtemp(prefix="bdif_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": ["2026-10-26"], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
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
CATALOGO = [{"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}, {"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}]
COSTOS = [{"ArticuloID": "1248", "CostoUltimo": 1022.3488}, {"ArticuloID": "1652", "CostoUltimo": 48.47458}]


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
dif = {"estado": "Persistente", "impacto_rd": -1022.35, "cantidad": -1}
m_entrada = {"motivo_id": "ENTRADA_NO_REGISTRADA", "nombre": "Compra recibida sin entrada", "exige_investigacion": False, "exige_texto": False, "activo": True}
m_faltante = {"motivo_id": "FALTANTE_SIN_EXPLICAR", "nombre": "Faltante sin causa conocida", "exige_investigacion": True, "exige_texto": False, "activo": True}
m_averia = {"motivo_id": "AVERIA_MERMA", "nombre": "Avería", "exige_investigacion": False, "investigacion_desde_rd": 5000, "exige_texto": False, "activo": True}
m_otro = {"motivo_id": "OTRO", "nombre": "Otro", "exige_investigacion": False, "exige_texto": True, "activo": True}
v = D.validar_decision(dif, m_entrada, "ajuste", "", "AJ-100", 5000)
debe(v["ok"] and not v["requiere_gerencia"] and v["referencia"] == "AJ-100", "ajuste hasta el tope con referencia: vale")
debe("exige investigación" in D.validar_decision(dif, m_faltante, "ajuste", "", "", 5000)["errores"][0], "un motivo que exige investigación no admite ajuste")
debe(D.validar_decision(dif, m_averia, "ajuste", "", "", 5000)["ok"] and not D.validar_decision(dict(dif, impacto_rd=-6134), m_averia, "ajuste", "", "", 5000)["ok"], "avería: ajuste hasta 5,000; más, investigación")
debe("10 caracteres" in D.validar_decision(dif, m_otro, "ajuste", "corto", "", 5000)["errores"][0] and D.validar_decision(dif, m_otro, "ajuste", "se cayó una tarima", "", 5000)["ok"], "«Otro» exige texto")
v = D.validar_decision(dict(dif, impacto_rd=-6134), m_entrada, "ajuste", "", "AJ-1", 5000)
debe(v["requiere_gerencia"] and "aprobación de gerencia" in v["errores"][0], "más del tope: pide gerencia y la referencia se registra después")
debe("Elija el motivo" in D.validar_decision(dif, None, "ajuste", "", "", 5000)["errores"][0] and "Elija la salida" in D.validar_decision(dif, m_entrada, "x", "", "", 5000)["errores"][0], "motivo y salida obligatorios")
debe(not D.validar_decision(dict(dif, estado="Ajustada"), m_entrada, "ajuste", "", "", 5000)["ok"], "una diferencia ya decidida no se decide otra vez")
debe(D.referencia_valida("AJ-2026/10-001") and not D.referencia_valida("x") and not D.referencia_valida("a;b"), "la referencia del SIC tiene forma de documento")
cfg_dias = {"feriados": {datetime(2026, 10, 26).date()}, "dias_sin_recepcion": {5, 6}}
lunes = datetime(2026, 10, 19, 10, 0, tzinfo=TZ)
debe(D.vence_en(lunes, cfg_dias).strftime("%Y-%m-%d %H:%M") == "2026-10-22 17:00", "3 días hábiles desde el lunes: jueves a las 17:00")
debe(D.vence_en(datetime(2026, 10, 22, 9, 0, tzinfo=TZ), cfg_dias).strftime("%Y-%m-%d") == "2026-10-28", "desde el jueves 22: viernes, martes (el lunes 26 es feriado), miércoles 28")
debe(D.dia_habil_anterior(datetime(2026, 10, 27).date(), cfg_dias).isoformat() == "2026-10-23", "el día hábil anterior al martes 27 salta el feriado y el fin de semana")
difs = [{"estado": "Persistente", "motivo_nombre": "A"}]
debe(D.estado_conteo(difs, [], [])[0] == "Finalizado", "con una persistente, el conteo sigue Finalizado")
debe(D.estado_conteo([{"estado": "Ajuste aprobado", "motivo_nombre": "Entrada"}], [{"estado": "aprobado", "referencia_sic": None}], []) == ("Cerrado con ajuste", "Entrada", []), "ajuste aprobado sin referencia: Cerrado con ajuste")
debe(D.estado_conteo([{"estado": "Ajustada", "motivo_nombre": "Entrada"}], [{"estado": "registrado", "referencia_sic": "AJ-1"}], []) == ("Cerrado", "Entrada", ["AJ-1"]), "con la referencia: Cerrado")
debe(D.estado_conteo([{"estado": "En investigación"}], [], [{"estado": "abierta"}])[0] == "En investigación" and D.estado_conteo([{"estado": "Investigada"}], [], [{"estado": "cerrada"}])[0] == "Cerrado", "investigación abierta / cerrada sin ajuste")
debe(D.estado_conteo([{"estado": "Ajuste propuesto"}], [{"estado": "propuesto"}], [])[0] == "Finalizado", "un ajuste propuesto todavía no cierra nada")

base = base_de_pruebas("bdif")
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
    ids, rav, avisador, rec, bot, ex, rs = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["existencia"], ext["resolucion"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    def wms(ruta, usuario, **campos):
        """C5 (28/10): la decisión como la manda el módulo Diferencias del WMS: por la API, con el UsuarioID del WMS."""
        return api(c, "post", ruta, json=dict(campos, usuario=usuario))

    def filas_wms(dif_id):
        return [x["datos"]["fila"] for x in rec.cambios_pendientes(500) if x["tipo"] == "diferencia.fila" and x["datos"]["dif_id"] == dif_id]

    print("\n2. Usuarios: encargados, gerencia, aprobador y auditor")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "40", "nombre": "Rosa", "almacenes": "", "rol": "FINANZAS", "activo": True},
        {"id": "50", "nombre": "Luis", "almacenes": "", "rol": "FINANZAS", "activo": True},
        {"id": "60", "nombre": "Gloria", "almacenes": "", "rol": "GERENCIA", "activo": True},
        {"id": "70", "nombre": "Auditora", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True}]})     # 06/11: el auditor, aparte del almacén (decide en el WMS; sin Telegram)
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("40", 1040), ("50", 1050), ("60", 1060)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("40", "aprobador_ajustes", "", por="1")
    ids.asignar_funcion("50", "auditor", "", por="1")
    ids.asignar_funcion("70", "auditor", "101", por="1")       # etapa 5 (D1): decide la función auditor y el ADMIN; 06/11: Ana (ALMACEN) ya no puede ser auditora
    try:
        ids.asignar_funcion("8", "auditor", "101", por="1")
        debe(False, "06/11: auditor a Ana (ALMACEN) debió rechazarse")
    except I.FuncionProhibida as e:
        debe("Ana es del almacén" in str(e), "06/11: Ana (ALMACEN) ya no puede ser auditora; decide la Auditora (rol ADMIN, aparte del almacén)")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800}]})
    cp = app.test_client(); cp.get("/app/dev"); tokp = csrf_de(cp)                                       # Pedro
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    ca = app.test_client(); ca.set_cookie("sesion_app", sesion("8"), path="/app"); toka = csrf_de(ca)     # Ana
    cr = app.test_client(); cr.set_cookie("sesion_app", sesion("40"), path="/app"); tokr = csrf_de(cr)    # Rosa
    cl = app.test_client(); cl.set_cookie("sesion_app", sesion("50"), path="/app"); tokl = csrf_de(cl)    # Luis
    perfil_p, perfil_a = ids.perfil("7"), ids.perfil("8")

    def mas_oc():
        OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-10-16", "ReferenciaID": "", "ArticuloID": "1248", "MasterID": "1248", "Factor": 1, "Descripcion": "BANDEJA #1",
                   "MasterNombre": "BANDEJA #1", "UMB": "PAQUETE", "Cantidad": 300, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
        siguiente_oc[0] += 1
        sic.olvidar("oc|")

    def persistente(factura, contado):
        """Una REC de BANDEJA (stock 30, RD$ 1,022 c/u) contada dos veces en `contado`: Ana cuenta, Pedro recuenta. Devuelve (rec_id, rct_id, dif)."""
        mas_oc()
        r = registrar(c, u101, datos(proveedor_id="8", factura=factura))
        tid = r.get_json()["turno"]["id"]
        cp.post("/app/turno/%s/atender" % tid, data={"csrf": tokp})
        r = cp.post("/app/turno/%s/rec" % tid, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1248"], "no_esperados": ""})
        rid = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
        ex.tomar(rid, perfil_a)
        ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
        ca.post("/app/conteo/%s/finalizar" % rid, data={"csrf": toka, "c_1248": str(contado)})
        rct = [x for x in rec.conteos_de_rec(rid) if x["numero"] == 2][0]["conteo_id"]
        ex.tomar(rct, perfil_p)
        cp.post("/app/conteo/%s/iniciar" % rct, data={"csrf": tokp})
        cp.post("/app/conteo/%s/finalizar" % rct, data={"csrf": tokp, "c_1248": str(contado)})
        d = [x for x in rec.diferencias_de_conteo(rct)][0]
        return rid, rct, d

    print("\n3. Ajuste hasta el tope, con su referencia")
    tg.llamadas.clear()
    rid, rct, d = persistente("D-1", 29)
    debe(d["estado"] == "Persistente" and round(d["impacto_rd"], 2) == -1022.35 and d["contado_por"] == "7", "la diferencia persistente del recuento de Pedro: −1, RD$ 1,022")
    ev = rav.eventos_abiertos(tipo="diferencia.decidir", entidad_id=d["dif_id"])
    debe(len(ev) == 1, "nace «Diferencia por decidir»")
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "Decidir la diferencia de" in m["text"]]
    debe({m["chat_id"] for m in msgs} == {1001} and all(botones_de(m)[0]["callback_data"] == "verdif:" + d["dif_id"] and "se decide en el WMS" in m["text"] and m["text"].startswith("(auditoría) ") for m in msgs),
         "solo al ADMIN, con (auditoría), «Ver» y «se decide en el WMS»: es del bot de auditoría y estamos en la transición (etapa 5)")
    m8 = [m for m in enviados(tg) if "Diferencias en la recepción de PLASTIFAR SA" in m["text"]]
    debe({m["chat_id"] for m in m8} == {1007, 1008} and all(not botones_de(m) for m in m8) and all(m["disable_notification"] for m in m8) and "BANDEJA" in m8[0]["text"],
         "etapa 5 (mensaje 8): «Diferencias en la recepción de …» a todo el almacén, sin botón y sin sonido, con los productos")
    debe(len(filas_wms(d["dif_id"])) == 1 and filas_wms(d["dif_id"])[0]["Estado"] == "Persistente" and filas_wms(d["dif_id"])[0]["ContadoPor"] == "Pedro",
         "al nacer, la fila de WMS_Diferencias (copia diferencia.fila) con el estado y quien recontó")
    r = cp.get("/app/diferencias?almacen=101")
    debe(r.status_code == 200 and "BANDEJA #1" in r.get_data(as_text=True) and "por decidir" in r.get_data(as_text=True), "la lista de diferencias del 101 la muestra (L2: «por decidir»)")
    html = cp.get("/app/diferencia/" + d["dif_id"]).get_data(as_text=True)
    debe('class="rotulo diferencia"' in html and "SIC al iniciar" in html and ">29<" in html and ">30<" in html and 'data-nivel="auditor"' in html and "La decide el auditor en el WMS" in html
         and 'data-gestion-wms' in html and 'name="motivo_id"' not in html and 'id="btn-ajustar"' not in html,
         "la página (C5): el rótulo neutro, la evidencia (SIC 30, recuento 29), el nivel, y «se decide en el WMS» sin el formulario")
    debe("faltante grave" not in html.lower() and 'data-stock-negativo' not in html, "sin «faltante grave»; sin marca de stock negativo (la foto fue 30)")
    # 05/11 (correcciones, punto 1): ninguna respuesta del servicio a un usuario del almacén trae el dinero de una diferencia
    prohibido = [r"RD\$", r"\bcosto", r"\bmonto", r"\b1,?022\b", r"impacto"]
    rutas_alm = ["/app/", "/app/diferencias", "/app/diferencia/" + d["dif_id"], "/app/recepcion/" + rid, "/app/conteo/" + rid, "/app/conteo/" + rct,
                 "/app/llegada/" + rid, "/app/conteos", "/app/llegadas", "/app/recepciones", "/app/cola"]
    filtra = {}
    for ruta in rutas_alm:
        r = cp.get(ruta)
        txt = r.get_data(as_text=True)
        malos = [p for p in prohibido if re.search(p, txt, re.I)]
        if r.status_code != 200 or malos:
            filtra[ruta] = (r.status_code, malos)
    no_ve = {ruta: cp.get(ruta).status_code for ruta in ("/app/expediente/" + rid, "/app/oficina/" + rid)}
    m_alm = [m for m in enviados(tg) if str(m["chat_id"]) in ("1007", "1008")]
    debe(not filtra and all(v in (302, 403) for v in no_ve.values()) and not [m for m in m_alm if re.search(r"RD\$|costo|monto", m["text"], re.I)],
         "Pedro (almacén) recorre once pantallas con la diferencia: ni RD$, ni costo, ni «monto»; el expediente y la ficha de oficina le dicen que no (%s %s); los mensajes al almacén tampoco traen dinero"
         % (filtra, no_ve))
    r = cp.post("/app/diferencia/%s/decidir" % d["dif_id"], data={"csrf": tokp, "motivo_id": "OTRO", "salida": "ajuste", "texto": "corto"})
    debe("se+deciden+en+el+WMS" in loc(r) and rec.diferencia(d["dif_id"])["estado"] == "Persistente", "la mini app ya no decide: lo dice y no toca nada (C5)")
    r = wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "70", motivo_id="OTRO", salida="ajuste", texto="corto")
    debe(r.status_code == 400 and "10 caracteres" in r.get_json()["error"]["mensaje"], "«Otro» sin texto: lo dice (por la API del WMS)")
    r = wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "70", motivo_id="FALTANTE_SIN_EXPLICAR", salida="ajuste")
    debe(r.status_code == 400 and "exige investigación" in r.get_json()["error"]["mensaje"], "faltante sin explicar no admite ajuste")
    debe(wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "99", motivo_id="ENTRADA_NO_REGISTRADA", salida="ajuste").status_code == 403, "un usuario que no está en la copia de WMS_Usuarios: 403")
    r = wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "70", motivo_id="ENTRADA_NO_REGISTRADA", salida="ajuste", referencia="AJ-100")
    debe(r.status_code == 200 and r.get_json()["ok"] and r.get_json()["diferencia"]["Estado"] == "Ajustada" and r.get_json()["diferencia"]["ReferenciaSIC"] == "AJ-100",
         "la Auditora decide desde el WMS: ajuste con referencia; la respuesta trae la fila de la pestaña")
    d2 = rec.diferencia(d["dif_id"])
    debe(d2["estado"] == "Ajustada" and d2["motivo_id"] == "ENTRADA_NO_REGISTRADA" and d2["ajustes"][0]["estado"] == "registrado" and d2["ajustes"][0]["referencia_sic"] == "AJ-100",
         "queda Ajustada con el ajuste registrado")
    debe(rec.conteo(rct)["estado"] == "Cerrado" and rec.conteo(rct)["referencia_sic"] == "AJ-100" and rec.rec(rid)["estado"] == "Existencia cerrada", "el recuento queda Cerrado con la referencia; la REC «Existencia cerrada»")
    copias = [x for x in rec.cambios_pendientes(500) if x["rec_id"] == rid and x["tipo"].startswith("conteo.")]
    tipos = [x["tipo"] for x in copias]
    debe(tipos[-2:] == ["conteo.cerrado_ajuste", "conteo.referencia_sic"] and copias[-2]["datos"]["estado_wms"] == "Cerrado con Ajuste" and copias[-2]["datos"]["fecha_cierre"]
         and copias[-2]["datos"]["motivo_cierre"] == "Compra recibida sin entrada en el SIC" and copias[-1]["datos"]["referencia_sic"] == "AJ-100",
         "las copias: Header «Cerrado con Ajuste» con fecha y motivo, y la referencia")
    debe(rav.eventos_abiertos(entidad="diferencia", entidad_id=d["dif_id"]) == [], "el aviso «por decidir» se cerró")
    debe(rav.eventos_abiertos(tipo="diferencias.aviso", entidad="recepcion", entidad_id=rid) == [], "y el mensaje 8 del almacén también: ya no queda ninguna diferencia pendiente en la REC")
    avisador.despachar()
    debe(any(a["clase"] == "borrado" and "decidió Auditora" in a["texto"] for a in rav.avisos_de(ev[0]["evento_id"])) and rav.visibles(ev[0]["evento_id"]) == [], "y el mensaje del ADMIN se borró (la Auditora decidió desde el WMS)")
    f = filas_wms(d["dif_id"])
    debe(len(f) == 2 and f[-1]["Estado"] == "Ajustada" and f[-1]["DecididoPor"] == "Auditora" and f[-1]["Motivo"] == "Compra recibida sin entrada en el SIC" and f[-1]["FechaCierre"],
         "la pestaña recibe la fila otra vez: Ajustada, por la Auditora, con el motivo y la fecha de cierre")

    print("\n4. Ajuste que pide gerencia: aprobar por el bot, la referencia después")
    reloj.t = reloj.t.replace(minute=10)
    tg.llamadas.clear()
    rid, rct, d = persistente("D-2", 24)
    debe(round(d["impacto_rd"], 2) == -6134.09, "−6 × RD$ 1,022 = RD$ 6,134: más del tope")
    html = cp.get("/app/diferencia/" + d["dif_id"]).get_data(as_text=True)
    debe('data-nivel="auditor"' in html and "Por su monto" not in html and 'name="referencia"' not in html and 'data-gestion-wms' in html, "la página dice que aprueba gerencia, sin formulario ni referencia (se decide en el WMS)")
    r = wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "70", motivo_id="ENTRADA_NO_REGISTRADA", salida="ajuste")
    d2 = rec.diferencia(d["dif_id"])
    aj = d2["ajustes"][0]
    debe(r.status_code == 200 and d2["estado"] == "Ajuste propuesto" and aj["estado"] == "propuesto" and aj["requiere_gerencia"], "queda Ajuste propuesto")
    debe(rec.conteo(rct)["estado"] == "Finalizado", "el recuento sigue Finalizado mientras gerencia no apruebe")
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "RD$ 6,134" in m["text"]]
    debe({m["chat_id"] for m in msgs} == {1001} and [b["text"] for b in botones_de(msgs[0])] == ["Ver"] and "se decide en el WMS" in msgs[0]["text"] and msgs[0]["text"].startswith("(auditoría) <b>Aprobar el ajuste de PLASTIFAR SA · RD$ 6,134</b>"),
         "«Aprobar el ajuste» le llega al ADMIN con (auditoría) y «Ver» (transición; gerencia aprueba en el WMS)")
    r = wms("/api/v1/ajustes/%s/aprobar" % aj["ajuste_id"], "7")
    debe(r.status_code == 400 and "No tiene permiso" in r.get_json()["error"]["mensaje"], "Pedro no aprueba")
    tg.llamadas.clear()
    r = wms("/api/v1/ajustes/%s/aprobar" % aj["ajuste_id"], "40")
    d2 = rec.diferencia(d["dif_id"])
    debe(r.status_code == 200 and d2["estado"] == "Ajuste aprobado" and d2["ajustes"][0]["aprobado_por"] == "40", "Rosa aprueba desde el WMS")
    debe(rec.conteo(rct)["estado"] == "Cerrado con ajuste" and rec.rec(rid)["estado"] == "Existencia cerrada", "el recuento pasa a Cerrado con ajuste; la REC, cerrada")
    nb = len(tg.borrados)
    avisador.despachar()
    debe(len(tg.borrados) == nb + 1, "el aviso del ADMIN se borra (Rosa aprobó desde el WMS)")
    ref_msgs = [m for m in enviados(tg) if "Registrar la referencia del SIC" in m["text"]]
    debe(len(ref_msgs) == 1 and ref_msgs[0]["chat_id"] == 1001 and botones_de(ref_msgs[0])[0]["callback_data"] == "verdif:" + d["dif_id"], "«Registrar la referencia del SIC» le llega al ADMIN (transición; se registra en el WMS)")
    copias = [x for x in rec.cambios_pendientes(500) if x["rec_id"] == rid and x["tipo"].startswith("conteo.")]
    debe(copias[-1]["tipo"] == "conteo.cerrado_ajuste", "copia cerrado_ajuste al aprobar")
    r = wms("/api/v1/ajustes/%s/referencia" % aj["ajuste_id"], "70", referencia="x")
    debe(r.status_code == 400 and "forma de documento" in r.get_json()["error"]["mensaje"], "una referencia que no parece documento se rechaza")
    r = wms("/api/v1/ajustes/%s/referencia" % aj["ajuste_id"], "70", referencia="AJ-2026-200")
    debe(rec.diferencia(d["dif_id"])["estado"] == "Ajustada" and rec.conteo(rct)["estado"] == "Cerrado", "con la referencia: Ajustada y el recuento Cerrado")
    debe([x for x in rec.cambios_pendientes(500) if x["rec_id"] == rid and x["tipo"] == "conteo.referencia_sic"][-1]["datos"].get("referencia_sic") == "AJ-2026-200", "y la copia de la referencia")
    debe(rav.eventos_abiertos(entidad="diferencia", entidad_id=d["dif_id"]) == [], "sin avisos abiertos")

    print("\n5. Rechazo con motivo, investigación con plazo, vencimientos y cierre")
    reloj.t = reloj.t.replace(minute=20)
    tg.llamadas.clear()
    rid, rct, d = persistente("D-3", 24)
    wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "70", motivo_id="ENTRADA_NO_REGISTRADA", salida="ajuste")
    aj = rec.diferencia(d["dif_id"])["ajustes"][0]
    r = wms("/api/v1/ajustes/%s/rechazar" % aj["ajuste_id"], "40", motivo="no")
    debe(r.status_code == 400 and "5 caracteres" in r.get_json()["error"]["mensaje"], "rechazar exige motivo")
    avisador.despachar(); tg.llamadas.clear()
    r = wms("/api/v1/ajustes/%s/rechazar" % aj["ajuste_id"], "40", motivo="Esa compra sí tiene entrada")
    d2 = rec.diferencia(d["dif_id"])
    debe(d2["estado"] == "Persistente" and d2["salida"] is None and d2["ajustes"][0]["estado"] == "rechazado" and d2["ajustes"][0]["rechazado_motivo"] == "Esa compra sí tiene entrada",
         "rechazado: la diferencia vuelve a Persistente con el ajuste rechazado")
    debe(len(rav.eventos_abiertos(tipo="diferencia.decidir", entidad_id=d["dif_id"])) == 1, "y vuelve a avisarse para decidir")
    avisador.despachar()
    debe(any("ajuste rechazado: Esa compra" in m["text"] and m["chat_id"] == 1001 for m in enviados(tg)), "el ADMIN recibe el rechazo con su motivo (transición)")
    r = wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "70", motivo_id="TRASLADO_SIN_REGISTRAR", salida="investigacion")
    d2 = rec.diferencia(d["dif_id"])
    inv = d2["investigaciones"][0]
    debe(d2["estado"] == "En investigación" and inv["estado"] == "abierta" and inv["vence_en"].strftime("%Y-%m-%d %H:%M") == "2026-10-22 17:00", "investigación abierta, vence el jueves 22 a las 17:00")
    debe(rec.conteo(rct)["estado"] == "En investigación" and rec.rec(rid)["estado"] == "Existencia cerrada", "el recuento queda En investigación; la REC cerrada (nada frena la recepción)")
    cop = [x for x in rec.cambios_pendientes(500) if x["rec_id"] == rid and x["tipo"] == "conteo.investigacion"]
    debe(len(cop) == 1 and cop[0]["datos"]["estado_wms"] == "Finalizado" and cop[0]["datos"]["motivo_cierre"].startswith("En investigación (auditor sin auditor, vence 22/10)"), "copia conteo.investigacion: Finalizado con el motivo")
    tg.llamadas.clear(); avisador.despachar()
    msgs = [m for m in enviados(tg) if "Investigar la diferencia de" in m["text"]]
    debe(len(msgs) == 1 and msgs[0]["chat_id"] == 1001 and botones_de(msgs[0])[0]["callback_data"] == "verdif:" + d["dif_id"], "«Investigar la diferencia» le llega al ADMIN con «Ver» (transición; se toma en el WMS)")
    r = wms("/api/v1/investigaciones/%s/tomar" % inv["inv_id"], "7")
    debe(r.status_code == 400 and "No tiene permiso" in r.get_json()["error"]["mensaje"], "Pedro no toma investigaciones")
    tg.llamadas.clear()
    r = wms("/api/v1/investigaciones/%s/tomar" % inv["inv_id"], "50")
    inv2 = rec.investigacion(inv["inv_id"])
    debe(r.status_code == 200 and inv2["estado"] == "tomada" and inv2["auditor_id"] == "50", "Luis la toma desde el WMS")
    cop = [x for x in rec.cambios_pendientes(500) if x["rec_id"] == rid and x["tipo"] == "conteo.investigacion"]
    debe(len(cop) == 2 and "auditor Luis" in cop[-1]["datos"]["motivo_cierre"], "el Header se actualiza con el auditor")
    # Vencimientos: el miércoles 21 (día hábil anterior) avisa; el viernes 23 ya venció.
    tg.llamadas.clear()
    debe(rs.revisar_vencimientos(datetime(2026, 10, 20, 9, 0, tzinfo=TZ)) == {"previos": 0, "vencidas": 0}, "el martes no hay nada que avisar")
    debe(rs.revisar_vencimientos(datetime(2026, 10, 21, 9, 0, tzinfo=TZ)) == {"previos": 1, "vencidas": 0}, "el miércoles sale el aviso previo")
    debe(rs.revisar_vencimientos(datetime(2026, 10, 21, 15, 0, tzinfo=TZ)) == {"previos": 0, "vencidas": 0}, "una sola vez")
    debe(rs.revisar_vencimientos(datetime(2026, 10, 23, 9, 0, tzinfo=TZ)) == {"previos": 0, "vencidas": 1} and rec.diferencia(d["dif_id"])["estado"] == "Vencida", "el viernes queda vencida (sigue abierta)")
    debe(filas_wms(d["dif_id"])[-1]["Estado"] == "Vencida" and filas_wms(d["dif_id"])[-1]["Auditor"] == "Luis", "y la pestaña lo sabe: Vencida, auditor Luis")
    avisador.despachar()
    chats = {m["chat_id"] for m in enviados(tg) if "vencida" in m["text"]}
    debe(chats == {1001} and any("vence mañana" in m["text"] and m["chat_id"] == 1001 for m in enviados(tg)), "el previo y la vencida le llegan al ADMIN (transición)")
    r = wms("/api/v1/investigaciones/%s/cerrar" % inv["inv_id"], "50", hallazgo="corto", accion_inv="nada")
    debe(r.status_code == 400 and "10 caracteres" in r.get_json()["error"]["mensaje"], "cerrar exige hallazgo")
    r = wms("/api/v1/investigaciones/%s/cerrar" % inv["inv_id"], "50", hallazgo="Las 6 bandejas estaban en el 202 sin traslado", accion_inv="traslado")
    d2 = rec.diferencia(d["dif_id"])
    debe(d2["estado"] == "Investigada" and d2["investigaciones"][0]["estado"] == "cerrada" and d2["investigaciones"][0]["accion"] == "traslado", "cerrada con hallazgo y acción traslado: Investigada")
    debe(rec.conteo(rct)["estado"] == "Cerrado", "el recuento queda Cerrado")
    cop = [x for x in rec.cambios_pendientes(500) if x["rec_id"] == rid and x["tipo"] == "conteo.investigacion"]
    debe(cop[-1]["datos"]["motivo_cierre"].startswith("Investigación cerrada (2026-10-19)"), "el Header dice que la investigación cerró, con el hallazgo")
    debe(rav.eventos_abiertos(entidad="diferencia", entidad_id=d["dif_id"]) == [], "sin avisos abiertos")

    print("\n6. La investigación que termina en ajuste")
    reloj.t = reloj.t.replace(minute=30)
    rid, rct, d = persistente("D-4", 29)
    wms("/api/v1/diferencias/%s/decidir" % d["dif_id"], "70", motivo_id="SOBRANTE_SIN_EXPLICAR", salida="investigacion")
    inv = rec.diferencia(d["dif_id"])["investigaciones"][0]
    wms("/api/v1/investigaciones/%s/tomar" % inv["inv_id"], "50")
    r = wms("/api/v1/investigaciones/%s/cerrar" % inv["inv_id"], "50", hallazgo="Era una devolución sin registrar", accion_inv="ajuste", referencia="AJ-300")
    d2 = rec.diferencia(d["dif_id"])
    debe(d2["estado"] == "Ajustada" and d2["ajustes"][0]["estado"] == "registrado" and d2["ajustes"][0]["referencia_sic"] == "AJ-300" and d2["investigaciones"][0]["estado"] == "cerrada",
         "cerrada con ajuste hasta el tope y referencia: Ajustada de una vez")
    debe(rec.conteo(rct)["estado"] == "Cerrado", "el recuento Cerrado")
    tipos = [x["tipo"] for x in rec.cambios_pendientes(500) if x["rec_id"] == rid and x["tipo"].startswith("conteo.")]
    debe(tipos[-2:] == ["conteo.cerrado_ajuste", "conteo.referencia_sic"], "las copias del ajuste salen igual que si lo hubiera decidido el encargado")
    r = api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": 0, "limite": 100})
    debe({"conteo.cerrado_ajuste", "conteo.referencia_sic", "conteo.investigacion", "diferencia.fila"} <= {x["tipo"] for x in r.get_json()["copias"]} and len(r.get_json()["motivos_diferencia"]) >= 5,
         "las copias de F4 y las filas de C5 salen por sincronizar, con los motivos para el módulo del WMS")
    r = cp.get("/app/")
    debe("Hoy en el 101" in r.get_data(as_text=True) and "Diferencias abiertas" not in r.get_data(as_text=True), "el inicio (etapa 5): «Hoy en el 101» sin la tarjeta de diferencias con número (las diferencias no son del almacén)")

print()
if fallas:
    print("BANCO DE DIFERENCIAS: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE DIFERENCIAS: todo en orden")
