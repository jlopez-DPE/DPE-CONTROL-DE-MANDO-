# -*- coding: utf-8 -*-
"""
banco_conteos.py - El conteo de existencia y los recuentos (corte 2, F3): las reglas puras (transiciones, captura a
ciegas, umbral), la foto del SIC con un SIC de mentira, el conteo que nace con la REC y su aviso, «Tomar» por el bot
y a dos manos, iniciar, guardar, finalizar con menores y mayores, el recuento para otra persona, las copias
conteo.foto_sic / conteo.capturado / rct.crear, las menores acumuladas y la cancelación. Corte 3, C3 (sección 10):
el conteo provisional que nace cuando el chofer avisa «voy de camino», se cuenta con las pantallas de siempre, nunca
viaja al WMS, y al nacer la REC del turno se confirma (stock del SIC igual: pasa a ser el conteo 1, finalizado solo)
o se descarta (stock cambió, no se había iniciado, viaje vencido o cancelado).

    turnos\\.venv\\Scripts\\python turnos\\banco_conteos.py

Usa Recepcion_pruebas con el prefijo p_bconteos_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import io
import json
import re
import sys
import tempfile
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import conteos as C                                           # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema        # noqa: E402
from config import Config                                     # noqa: E402
from existencia import ErrorConteo                            # noqa: E402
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
tmp = Path(tempfile.mkdtemp(prefix="bconteos_"))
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
    (carpeta / "conteos.json").write_text(json.dumps({"umbral_menor_rd": 200, "menor_acumulada_rd": 200, "menor_acumulada_dias": 30, "recuento_misma_persona": False}), encoding="utf-8")
    return carpeta


# ── el SIC de mentira: OC, catálogo, stock y costo ────────────────────────────
OC = [{"OrdenID": 10102001, "Fecha": "2026-10-15", "ReferenciaID": "", "ArticuloID": "1652", "MasterID": "1652", "Factor": 1, "Descripcion": "VASO #7", "MasterNombre": "VASO #7",
       "UMB": "UNIDAD", "Cantidad": 500, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0},
      {"OrdenID": 10102002, "Fecha": "2026-10-12", "ReferenciaID": "", "ArticuloID": "1248", "MasterID": "1248", "Factor": 1, "Descripcion": "BANDEJA #1", "MasterNombre": "BANDEJA #1",
       "UMB": "PAQUETE", "Cantidad": 300, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0}]
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1653", "Nombre": "VASO #7 CAJA 12", "UMB": "CAJA", "ProveedorID": "8", "MasterID": "1652", "Factor": 12},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "5000", "Nombre": "CUCHARA SOPERA", "UMB": "PAQUETE", "ProveedorID": "", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}, {"ArticuloID": "1652", "AlmacenID": 102, "Exist": 2.0}, {"ArticuloID": "1653", "AlmacenID": 101, "Exist": 12.0},
         {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}, {"ArticuloID": "1248", "AlmacenID": 202, "Exist": 99.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.47458}, {"ArticuloID": "1653", "CostoUltimo": 40.0}, {"ArticuloID": "1248", "CostoUltimo": 1022.3488}, {"ArticuloID": "5000", "CostoUltimo": 10.0}]
consultas = []


def sic_falso(sql):
    consultas.append(sql)
    if "TsupProveedores" in sql:
        return [{"ProveedorID": 8, "Nombre": "PLASTIFAR SA", "RNC": "101592761"}] if "ProveedorID = 8" in sql else []
    if "TsupOrdenesComprasDetalle" in sql:
        return OC if ("ProveedorID = 8" in sql and "SucursalID = 101" in sql) else []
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
c0 = {"estado": "Por tomar", "asignado_a": None, "tipo": "existencia"}
debe(C.transicion(c0, "tomar", "7")[:2] == (True, "Tomado"), "tomar uno por tomar")
debe(C.transicion({"estado": "Tomado", "asignado_a": "7"}, "tomar", "8", nombre_dueno="Pedro") == (False, "Tomado", "Ya lo tomó Pedro."), "tomar uno tomado por otro: lo dice con nombre")
debe(C.transicion({"estado": "Tomado", "asignado_a": "7"}, "tomar", "7")[0], "volver a tomar el propio no hace nada")
debe(C.transicion({"estado": "Por tomar", "tipo": "recuento"}, "tomar", "7", padre_contado_por="7")[2].startswith("El recuento lo hace otra persona"), "el recuento no lo toma quien contó")
debe(C.transicion({"estado": "Por tomar", "tipo": "recuento"}, "tomar", "7", padre_contado_por="7", misma_persona_ok=True)[0], "…salvo con el parámetro de desarrollo")
debe(C.transicion({"estado": "Tomado", "asignado_a": "7"}, "soltar", "8", es_admin=True)[1] == "Por tomar" and not C.transicion({"estado": "Tomado", "asignado_a": "7"}, "soltar", "8")[0], "soltar: el dueño o un ADMIN")
debe(not C.transicion({"estado": "Iniciado", "asignado_a": "7"}, "soltar", "7")[0], "iniciado no se suelta")
debe(C.transicion({"estado": "Tomado", "asignado_a": "7"}, "iniciar", "7")[1] == "Iniciado" and not C.transicion({"estado": "Por tomar"}, "iniciar", "7")[0], "iniciar: tomado y propio")
debe(C.transicion({"estado": "Iniciado", "asignado_a": "7"}, "finalizar", "7")[0] and not C.transicion({"estado": "Iniciado", "asignado_a": "7"}, "finalizar", "8")[0], "finalizar: quien lo tiene")
debe(C.transicion({"estado": "Iniciado", "asignado_a": "7"}, "cancelar", "1", es_admin=True)[1] == "Cancelado" and not C.transicion({"estado": "Iniciado"}, "cancelar", "7")[0], "cancelar: solo ADMIN")
pres = {"1652": C.presentaciones_de("1652", [{"articulo_id": "1653", "factor": 12, "descripcion": "CAJA 12", "umb": "CAJA"}]), "1248": C.presentaciones_de("1248", [])}
lineas = [{"master_id": "1652", "descripcion": "VASO"}, {"master_id": "1248", "descripcion": "BANDEJA"}]
cap = C.capturar({"c_1652": "39", "p_1652_1653": "1", "c_1248": ""}, lineas, pres)
debe(cap["capturas"]["1652"]["fisico_total"] == 51 and cap["sin_tocar"] == ["1248"] and not cap["errores"], "captura: 39 + 1 caja de 12 = 51; la bandeja sin tocar")
debe(C.capturar({"c_1248": "0"}, lineas, pres)["capturas"]["1248"]["fisico_total"] == 0, "un cero es un conteo de cero")
debe("no es una cantidad" in C.capturar({"c_1248": "dos"}, lineas, pres)["errores"][0] and "negativa" in C.capturar({"c_1248": "-1"}, lineas, pres)["errores"][0], "texto y negativos se rechazan")
debe(C.capturar({"c_1248": "1,5"}, lineas, pres)["capturas"]["1248"]["fisico_total"] == 1.5, "la coma decimal vale")
ev, res = C.evaluar([{"master_id": "a", "fisico_total": 51, "stock_foto": 53, "costo_foto": 48.47}, {"master_id": "b", "fisico_total": 29, "stock_foto": 30, "costo_foto": 1022.35},
                     {"master_id": "c", "fisico_total": 0, "stock_foto": 0, "costo_foto": 10}, {"master_id": "d", "fisico_total": None, "stock_foto": 1, "costo_foto": 1}], 200)
debe([x["estado_linea"] for x in ev] == ["menor", "a_recontar", "cerrada"] and res["menores"] == 1 and res["mayores"] == 1 and res["cerradas"] == 1 and round(res["rd_menores"], 2) == 96.94,
     "evaluar: −2 × 48 es menor, −1 × 1,022 es mayor, 0 cuadra; la línea sin contar no se evalúa")
debe(C.resultado_finalizar({"tipo": "existencia"}, res)["conteo"] == "Con diferencia" and C.resultado_finalizar({"tipo": "existencia"}, res)["recuento"], "con mayores nace el recuento")
debe(C.resultado_finalizar({"tipo": "recuento"}, res)["persistentes"] and C.resultado_finalizar({"tipo": "recuento"}, res)["rec"] == "Existencia con diferencia", "en el recuento, las mayores quedan persistentes")
debe(C.resultado_finalizar({"tipo": "existencia"}, dict(res, mayores=0))["rec"] == "Existencia cerrada", "sin mayores la existencia queda cerrada")
debe(C.motivo_menores(res) == "Diferencias menores (1 renglones) cerradas sin ajuste" and C.motivo_reenvio(1, res).startswith("Reenvío 1/3") and "RD$" not in C.motivo_reenvio(1, res)
     and "RD$" not in C.resultado_finalizar({"tipo": "existencia"}, res)["texto"], "los motivos del Header y los textos, sin montos (29/10)")
debe(C.estado_wms("Con diferencia") == "Cerrado" and C.estado_wms("Finalizado") == "Finalizado" and C.estado_wms("Iniciado") == "Conteo Iniciado", "el Estado del WMS por estado del conteo")

base = base_de_pruebas("bconteos")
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
    ids, rav, avisador, at, rec, bot, ex = ext["ids"], ext["avisos"], ext["avisador"], ext["atencion"], ext["recepcion"], ext["bot"], ext["existencia"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    print("\n2. La foto del SIC (stock y costo) con la familia expandida")
    foto = sic.stock_costo(["1652", "1248", "5000"], "101")
    debe(round(foto["1652"]["stock"], 4) == 53 and round(foto["1652"]["costo"], 2) == 48.47, "VASO: 50 del 101 + 2 del 102 (Optimar) + 12 cajas / 12 = 53; costo el mayor de la familia con existencia")
    debe(foto["1248"]["stock"] == 30 and round(foto["1248"]["costo"], 2) == 1022.35, "BANDEJA: solo el 101 (el 202 no cuenta)")
    debe(foto["5000"]["stock"] == 0 and foto["5000"]["costo"] == 10, "CUCHARA sin existencia: stock 0 y el costo del propio master")
    debe(sic.stock_costo(["1248"], "202")["1248"]["stock"] == 99, "en el 202 vale su propia existencia")
    debe(all(("--" not in q and "WITH " not in q.upper().replace("WITH (NOLOCK)", "")) for q in consultas[-3:]), "las tres consultas van sin CTE ni comentarios")

    print("\n3. Usuarios y vínculos; la REC nace con su conteo")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"},
        {"id": "40", "nombre": "Rosa", "almacenes": "", "rol": "FINANZAS", "activo": True}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("40", 1040)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("40", "auditor", "", por="1")
    ids.asignar_funcion("7", "encargado", "101", por="1")      # etapa 5: Pedro es encargado del 101 (confirma la llegada, marca la salida)
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800}]})
    cp = app.test_client()
    cp.get("/app/dev")                                          # Pedro
    tokp = csrf_de(cp)
    ca = app.test_client()                                      # Ana
    ca.set_cookie("sesion_app", ids.crear_sesion("8", "pc", "127.0.0.1")["sesion_id"], path="/app")
    toka = csrf_de(ca)
    perfil_p, perfil_a, perfil_admin = ids.perfil("7"), ids.perfil("8"), ids.perfil("1")

    def nueva_rec(factura, marcados, no_esperados="", cliente=None, token=None):
        """Un turno de PLASTIFAR atendido por Pedro con su REC. Devuelve el rec_id."""
        cl, tk = cliente or cp, token or tokp
        r = registrar(c, u101, datos(proveedor_id="8", factura=factura))
        tid = r.get_json()["turno"]["id"]
        cl.post("/app/turno/%s/atender" % tid, data={"csrf": tk})
        r = cl.post("/app/turno/%s/rec" % tid, data={"csrf": tk, "proveedor_id": "8", "marcados": marcados, "no_esperados": no_esperados})
        m = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
        return m.group(1) if m else None

    tg.llamadas.clear()
    rid = nueva_rec("A-1", ["1652", "1248"], "5000")
    debe(rid is not None, "REC creada: %s" % rid)
    cc = rec.conteo(rid)
    debe(cc is not None and cc["estado"] == "Por tomar" and cc["tipo"] == "existencia" and cc["numero"] == 1 and [l["master_id"] for l in cc["lineas"]] == ["1248", "1652", "5000"],
         "nace el conteo de existencia con el mismo ID y las tres líneas que vinieron")
    debe(all(l["detalle_id"] == l["linea_id"] for l in cc["lineas"]), "sus DetalleID son los de la REC")
    debe(rec.rec(rid)["estado"] == "Existencia pendiente", "la REC pasa a «Existencia pendiente»")
    d = avisador.despachar()
    debe(not rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=rid) and not [m for m in enviados(tg) if "Contar el estante de" in m["text"]],
         "etapa 5: el aviso «Contar el estante» no sale solo: quien creó la REC elige quién cuenta")
    r = cp.post("/app/recepcion/%s/estante" % rid, data={"csrf": tokp, "quien": "equipo"})
    debe(r.status_code == 302 and "/app/recepcion/" + rid in loc(r) and len(rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=rid)) == 1, "«Avisar al equipo» nace el aviso (una sola vez)")
    cp.post("/app/recepcion/%s/estante" % rid, data={"csrf": tokp, "quien": "equipo"})
    d = avisador.despachar()
    msgs = [m for m in enviados(tg) if "Contar el estante de" in m["text"]]
    debe(len(msgs) == 1 and {m["chat_id"] for m in msgs} == {1008} and all(botones_de(m)[0]["callback_data"] == "tomar:" + rid for m in msgs) and len(rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=rid)) == 1,
         "el aviso con el botón Tomar llega a Ana; Pedro, que lo pidió desde la mini app, no lo recibe; repetirlo no duplica")
    debe("3 productos" in msgs[0]["text"] and "PLASTIFAR" in msgs[0]["text"], "el texto: proveedor y productos")
    r = cp.get("/app/conteos?almacen=101")
    debe(r.status_code == 200 and rid in r.get_data(as_text=True) and "por tomar" in r.get_data(as_text=True) and "Tomar</a>" in r.get_data(as_text=True), "la lista de conteos del 101 lo muestra (L2: «por tomar» y el botón Tomar)")
    r = ca.get("/app/")
    html = r.get_data(as_text=True)
    debe("Tomar el conteo" in html and ("/app/conteo/" + rid) in html, "el inicio de Ana (21/10): «Tomar el conteo» abre el pendiente (Pedro no lo tiene: él avisó al equipo)")
    html = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe('data-paso-actual="estante"' in html and 'data-paso="estante" data-estado="actual"' in html and "Tomar el conteo" in html and 'data-atras="/app/"' in html,
         "la ficha de la recepción: el paso actual es el conteo del estante, con «Tomar el conteo»; atrás = inicio")
    tg.llamadas.clear()

    print("\n4. Tomar por el bot; dos a la vez; soltar")
    tg.llega_boton(1008, 5, "tomar:" + rid, nombre="Ana")
    bot.una_vuelta()
    cc = rec.conteo(rid)
    debe(cc["estado"] == "Tomado" and cc["asignado_a"] == "8" and cc["tomado_en"], "Ana lo toma desde el botón")
    debe(any("/app/pc/" in m["text"] and ("ir=/app/conteo/" + rid) in m["text"] for m in enviados(tg)), "y recibe el enlace de un solo uso al conteo")
    avisador.despachar()
    debe(any(e["text"].startswith("✓ Lo tomó usted") and str(e["chat_id"]) == "1008" for e in editados(tg)), "el aviso de Ana se edita a la línea gris «Lo tomó usted» (Pedro no lo tenía)")
    r = cp.post("/app/conteo/%s/tomar" % rid, data={"csrf": tokp})
    debe("Ya+lo+tom%C3%B3+Ana" in loc(r), "Pedro no puede tomarlo: ya lo tomó Ana")
    r = ca.post("/app/conteo/%s/soltar" % rid, data={"csrf": toka})
    debe(rec.conteo(rid)["estado"] == "Por tomar" and len(rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=rid)) == 1, "soltar lo devuelve por tomar y vuelve a avisar")
    ganadores, errores = [], []

    def intento(perfil):
        try:
            ex.tomar(rid, perfil)
            ganadores.append(perfil["usuario_id"])
        except ErrorConteo as e:
            errores.append(str(e))

    hilos = [threading.Thread(target=intento, args=(perfil_p,)), threading.Thread(target=intento, args=(perfil_a,))]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    debe(len(ganadores) == 1 and len(errores) == 1 and errores[0].startswith("Ya lo tomó"), "dos «Tomar» a la vez: uno gana (%s) y el otro lo sabe" % (ganadores or ["nadie"])[0])
    if ganadores and ganadores[0] == "7":                     # que lo tenga Ana para lo que sigue
        ex.soltar(rid, perfil_p)
        ex.tomar(rid, perfil_a)
    tg.llamadas.clear()

    print("\n5. Iniciar: la foto del SIC, una sola vez")
    r = ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
    cc = rec.conteo(rid)
    por = {l["master_id"]: l for l in cc["lineas"]}
    debe(cc["estado"] == "Iniciado" and cc["iniciado_en"] and round(por["1652"]["stock_foto"], 4) == 53 and round(por["1248"]["costo_foto"], 2) == 1022.35 and por["5000"]["stock_foto"] == 0,
         "iniciado con la foto de stock y costo en cada línea")
    debe(rec.rec(rid)["estado"] == "Existencia en curso", "la REC pasa a «Existencia en curso»")
    copias = rec.cambios_pendientes(100)
    fotos = [x for x in copias if x["tipo"] == "conteo.foto_sic"]
    debe(len(fotos) == 1 and fotos[0]["datos"]["estado_wms"] == "Conteo Iniciado" and len(fotos[0]["datos"]["lineas"]) == 3 and fotos[0]["datos"]["lineas"][1]["stock"] == 53,
         "la copia conteo.foto_sic con las tres fotos")
    n = len(consultas)
    ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
    debe(len(consultas) == n and len([x for x in rec.cambios_pendientes(100) if x["tipo"] == "conteo.foto_sic"]) == 1, "volver a iniciar no toma otra foto ni deja otra copia")
    html = ca.get("/app/conteo/" + rid).get_data(as_text=True)
    debe('name="c_1652"' in html and 'name="p_1652_1653"' in html and "×12" in html and "1022" not in html and ">53<" not in html and "48.47" not in html,
         "la pantalla pide el master y la caja de 12, a ciegas (sin stock ni costo)")
    # F7: la pantalla nueva y el guardado por línea
    debe('class="rotulo estante"' in html and 'id="contador"' in html and html.count("data-producto") == 3 and 'inputmode="decimal"' in html and 'enterkeyhint="next"' in html
         and html.count('data-estado="sin_contar"') == 3 and html.count('value=""') >= 4 and not re.search(r'name="(c_|p_)[^"]*"[^>]*value="[0-9]', html) and "/app/captura.js" in html and "Guardar y siguiente" in html,
         "F7: rótulo ESTANTE · existencia, contador, tres productos sin contar, teclado decimal, ningún campo con número puesto, Guardar y siguiente")
    r = ca.post("/app/conteo/%s/guardar" % rid, data={"csrf": toka, "c_1652": "0"}, headers={"X-Requested-With": "fetch"})
    j = r.get_json()
    debe(r.status_code == 200 and j["ok"] and j["guardadas"] == ["1652"] and j["contados"] == 1 and j["total"] == 3 and j["ceros"] == ["1652"], "guardar una línea por fetch devuelve JSON: guardadas, contados, total y ceros (%s)" % j)
    r = ca.post("/app/conteo/%s/guardar" % rid, data={"csrf": toka, "c_5000": "0"}, headers={"X-Requested-With": "fetch"})
    j2 = r.get_json()
    html0 = ca.get("/app/conteo/" + rid).get_data(as_text=True)
    atributos = lambda m, nombre: re.search(r'data-m="%s"([^>]*)>' % m, html0).group(1).replace(nombre, "X").replace(m, "M")   # noqa: E731
    debe(j2["ceros"] == ["1652", "5000"] and atributos("1652", "VASO #7") == atributos("5000", "CUCHARA SOPERA") and 'data-cero="1"' in atributos("1652", "VASO #7") and ">53<" not in html0,
         "el cero se marca igual tenga o no stock el producto (VASO: 53 en el SIC; CUCHARA: 0): misma respuesta del servidor, misma pantalla, sin el stock")
    r = ca.post("/app/conteo/%s/guardar" % rid, data={"csrf": toka, "c_1652": "-1"}, headers={"X-Requested-With": "fetch"})
    debe(r.status_code == 400 and r.get_json()["ok"] is False and "negativa" in r.get_json()["error"], "por fetch, un error de validación vuelve como JSON 400")
    r = cp.post("/app/conteo/%s/guardar" % rid, data={"csrf": tokp, "c_1652": "1"})
    debe("lo+tiene+Ana" in loc(r), "Pedro no puede teclear en el conteo de Ana")

    print("\n6. Guardar y finalizar: menores, mayores y el recuento para otra persona")
    r = ca.post("/app/conteo/%s/guardar" % rid, data={"csrf": toka, "c_1652": "39", "p_1652_1653": "1"})
    debe("Avance+guardado" in loc(r) and rec.conteo(rid)["lineas"][1]["fisico_total"] == 51 and rec.conteo(rid)["lineas"][1]["estado_linea"] == "contada", "guardar el avance: VASO 39 + 1 caja = 51")
    r = ca.post("/app/conteo/%s/finalizar" % rid, data={"csrf": toka, "c_1652": "39", "p_1652_1653": "1"})
    debe("Faltan+1+producto" in loc(r), "finalizar con líneas sin contar lo dice (la cuchara ya quedó en 0 por el guardado por línea)")
    tg.llamadas.clear()
    r = ca.post("/app/conteo/%s/finalizar" % rid, data={"csrf": toka, "c_1652": "39", "p_1652_1653": "1", "c_1248": "29", "c_5000": "0"})
    debe("recuento+asignado" in loc(r) and "menores" in loc(r), "finalizar: el texto dice mayores con recuento y menores cerradas")
    cc = rec.conteo(rid)
    por = {l["master_id"]: l for l in cc["lineas"]}
    debe(cc["estado"] == "Con diferencia" and cc["contado_por"] == "8" and cc["finalizado_en"], "el conteo queda «Con diferencia», contado por Ana")
    debe(por["1652"]["estado_linea"] == "menor" and por["1652"]["diferencia"] == -2 and round(por["1652"]["impacto_rd"], 2) == -96.95, "VASO: −2, RD$ 97: menor")
    debe(por["1248"]["estado_linea"] == "a_recontar" and por["1248"]["diferencia"] == -1 and round(por["1248"]["impacto_rd"], 2) == -1022.35, "BANDEJA: −1, RD$ 1,022: a recontar")
    debe(por["5000"]["estado_linea"] == "cerrada" and por["5000"]["diferencia"] == 0, "CUCHARA cuadra")
    debe(rec.rec(rid)["estado"] == "Existencia con diferencia", "la REC queda «Existencia con diferencia»")
    difs = rec.diferencias_de(rid)
    debe(len(difs) == 1 and difs[0]["master_id"] == "1652" and difs[0]["estado"] == "Menor", "la menor queda registrada como Menor (cerrada sola)")
    hijos = [x for x in rec.conteos_de_rec(rid) if x["numero"] == 2]
    debe(len(hijos) == 1 and hijos[0]["tipo"] == "recuento" and hijos[0]["estado"] == "Por tomar" and hijos[0]["padre_id"] == rid and hijos[0]["conteo_id"].startswith("RCT-20261019-1000-"),
         "nace el recuento RCT por tomar")
    rct = hijos[0]["conteo_id"]
    crct = rec.conteo(rct)
    debe([l["master_id"] for l in crct["lineas"]] == ["1248"] and crct["lineas"][0]["detalle_id"] != por["1248"]["detalle_id"], "solo con la bandeja, con su propio DetalleID")
    copias = {x["tipo"]: x for x in rec.cambios_pendientes(100) if x["rec_id"] == rid}
    cap = copias["conteo.capturado"]["datos"]
    debe(cap["header"]["estado_wms"] == "Cerrado" and cap["header"]["motivo_cierre"].startswith("Reenvío 1/3") and len(cap["lineas"]) == 3
         and [l["diferencia"] for l in cap["lineas"]] == [-1, -2, 0], "la copia conteo.capturado: Header Cerrado con el reenvío y las tres líneas con su diferencia")
    debe(copias["rct.crear"]["datos"]["conteo_id"] == rct and copias["rct.crear"]["datos"]["padre_id"] == rid and copias["rct.crear"]["datos"]["referencia"] == "Recuento de " + rid
         and len(copias["rct.crear"]["datos"]["lineas"]) == 1, "la copia rct.crear con la referencia del WMS y la línea")
    d = avisador.despachar()
    recs_msgs = [m for m in enviados(tg) if "Recontar" in m["text"]]
    debe(len(recs_msgs) == 1 and recs_msgs[0]["chat_id"] == 1007 and "contó Ana" in recs_msgs[0]["text"] and botones_de(recs_msgs[0])[0]["callback_data"] == "tomar:" + rct,
         "el recuento se avisa solo a Pedro (Ana lo contó), con Tomar")
    r = ca.post("/app/conteo/%s/tomar" % rct, data={"csrf": toka})
    debe("otra+persona" in loc(r), "Ana no puede tomar el recuento")
    r = cp.post("/app/conteo/%s/tomar" % rct, data={"csrf": tokp})
    debe(rec.conteo(rct)["asignado_a"] == "7", "Pedro sí")
    tg.llamadas.clear()

    print("\n7. El recuento cuadra: la existencia queda cerrada")
    cp.post("/app/conteo/%s/iniciar" % rct, data={"csrf": tokp})
    crct = rec.conteo(rct)
    debe(crct["estado"] == "Iniciado" and crct["lineas"][0]["stock_foto"] == 30, "el recuento toma su propia foto")
    html = cp.get("/app/conteo/" + rct).get_data(as_text=True)
    debe('class="rotulo recuento"' in html and html.count("data-producto") == 1 and 'data-m="1248"' in html and 'data-m="1652"' not in html and 'data-m="5000"' not in html
         and 'name="c_1248"' in html and 'value="29"' not in html and ">29<" not in html and ">30<" not in html and "1022" not in html and "Solo los que no cuadraron" in html,
         "F7: la pantalla del recuento: ESTANTE · recuento, solo la bandeja, el campo vacío, sin el primer conteo (29), sin el stock (30) ni el costo")
    debe('data-trazabilidad="%s"' % rid in html and "¿Por qué este recuento?" in html and "de Ana" in html and "Lo tomó Pedro" in html and "No frena la llegada" in html,
         "29/10: la pantalla dice por qué existe el recuento (el conteo de Ana), quién lo tomó, y que no frena la llegada")
    debe(ext["recibo"].habilitada(rid)[0] and len(rav.eventos_abiertos(tipo="llegada.lista", entidad_id=rid)) == 1, "con el recuento iniciado, la llegada de la REC ya está lista y avisada")
    debe(rec.rec(rid)["estado"] == "Existencia con diferencia", "un recuento iniciado no mueve la REC")
    r = cp.post("/app/conteo/%s/finalizar" % rct, data={"csrf": tokp, "c_1248": "30"})
    debe("cuadraron" in loc(r), "finalizar el recuento: cuadró")
    debe(rec.conteo(rct)["estado"] == "Finalizado" and rec.conteo(rid)["estado"] == "Recontado" and rec.rec(rid)["estado"] == "Existencia cerrada", "recuento Finalizado, padre Recontado, REC «Existencia cerrada»")
    cap2 = [x for x in rec.cambios_pendientes(100) if x["tipo"] == "conteo.capturado" and x["datos"]["conteo_id"] == rct][0]["datos"]
    debe(cap2["header"]["estado_wms"] == "Finalizado" and cap2["header"]["fecha_cierre"] and cap2["header"]["motivo_cierre"] == "", "su copia: Finalizado con fecha de cierre y sin motivo")
    html = cp.get("/app/conteo/" + rct).get_data(as_text=True)
    debe("Resultado" in html and "cerrada" in html and "Recontado" not in html.split("Resultado")[0][:200], "la página del recuento muestra el resultado")
    html = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe(("Estante · recontado" in html) and ("Recuento · finalizado" in html), "la REC enlaza su conteo y su recuento")

    print("\n8. El recuento que no cuadra, y las menores acumuladas")
    reloj.t = reloj.t.replace(minute=20)
    # Cada REC reserva todo lo pendiente (las dos vías funcionan): para cada camión siguiente llegan OC nuevas de PLASTIFAR.
    siguiente_oc = [10102003]

    def mas_oc():
        for aid, nombre, umb, cant in (("1652", "VASO #7", "UNIDAD", 500), ("1248", "BANDEJA #1", "PAQUETE", 300)):
            OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-10-16", "ReferenciaID": "", "ArticuloID": aid, "MasterID": aid, "Factor": 1, "Descripcion": nombre, "MasterNombre": nombre,
                       "UMB": umb, "Cantidad": cant, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
            siguiente_oc[0] += 1
        sic.olvidar("oc|")

    mas_oc()
    rid2 = nueva_rec("A-2", ["1652", "1248"])
    debe(rid2 is not None, "REC 2 creada contra las OC nuevas")
    ex.tomar(rid2, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % rid2, data={"csrf": toka})
    ca.post("/app/conteo/%s/finalizar" % rid2, data={"csrf": toka, "c_1652": "51", "c_1248": "29"})
    # 29/10: el recuento no frena la recepción: con el recuento por tomar, la llegada se recibe; el recuento tardío no devuelve la REC
    r = cp.post("/app/llegada/%s/confirmar" % rid2, data={"csrf": tokp, "r_1652": "500", "r_1248": "300"})
    debe(rec.rec(rid2)["estado"] == "Recibida" and "Recibido" in loc(r), "la REC 2 se recibe con el recuento por tomar (%s)" % loc(r)[:60])
    # 29/10: lo recibido sin entrada en el SIC se suma al teórico del recuento (sección 11); aquí la entrada ya está ligada para medir solo la bandeja
    rec.ligar_entrada(rid2, {"id": 777002, "base": "DPE", "fecha": "2026-10-19", "factura": "A-2"}, "oc", reloj.t, {"rec_id": rid2})
    rct2 = [x for x in rec.conteos_de_rec(rid2) if x["numero"] == 2][0]["conteo_id"]
    ex.tomar(rct2, perfil_p)
    cp.post("/app/conteo/%s/iniciar" % rct2, data={"csrf": tokp})
    r = cp.post("/app/conteo/%s/finalizar" % rct2, data={"csrf": tokp, "c_1248": "29"})
    debe("siguen+con+diferencia" in loc(r) and rec.conteo(rct2)["estado"] == "Finalizado" and rec.conteo(rid2)["estado"] == "Recontado", "el recuento confirma la diferencia: Finalizado y el padre Recontado")
    debe(rec.rec(rid2)["estado"] == "Recibida", "la REC sigue Recibida: el recuento tardío no la devuelve a «existencia» (queda en el historial)")
    html = cp.get("/app/conteo/" + rct2).get_data(as_text=True)
    debe("La recepción ya se recibió" in html and "ya está en el SIC" in html and "RD$" not in html, "la pantalla del recuento lo dice: la REC ya se recibió y la entrada ya está en el SIC; sin montos")
    html = cp.get("/app/recepcion/" + rid2).get_data(as_text=True)
    debe('data-paso="recuento" data-estado="hecho"' in html and 'data-paso="camion" data-estado="hecho"' in html and "1 con diferencia" in html, "la ficha: la llegada hecha antes que el recuento, y el recuento hecho con 1 diferencia")
    difs2 = {d_["estado"]: d_ for d_ in rec.diferencias_de(rid2)}
    debe(set(difs2) == {"Menor", "Persistente"} and difs2["Persistente"]["master_id"] == "1248" and difs2["Persistente"]["conteo_id"] == rct2 and difs2["Persistente"]["cantidad"] == -1,
         "queda la diferencia Persistente, medida por el recuento")
    debe(rec.conteo(rct2)["lineas"][0]["estado_linea"] == "persistente", "y la línea del recuento lo dice")
    debe(not rav.eventos_abiertos(tipo="diferencia.menor_acumulada"), "dos menores de RD$ 97 del VASO (194) todavía no llegan al tope de 200")
    reloj.t = reloj.t.replace(minute=30)
    mas_oc()
    rid3 = nueva_rec("A-3", ["1652"])
    ex.tomar(rid3, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % rid3, data={"csrf": toka})
    tg.llamadas.clear()
    ca.post("/app/conteo/%s/finalizar" % rid3, data={"csrf": toka, "c_1652": "51"})
    ev = rav.eventos_abiertos(tipo="diferencia.menor_acumulada")
    debe(len(ev) == 1 and ev[0]["entidad_id"] == "101|1652", "la tercera menor del VASO pasa de RD$ 200 en 30 días: nace el aviso al auditor")
    avisador.despachar()
    debe(any(m["chat_id"] == 1001 and m["text"].startswith("(auditoría) <b>Diferencias menores acumuladas") and "RD$ 291" in m["text"] for m in enviados(tg))
         and not any(m["chat_id"] == 1040 and "menores acumuladas" in m["text"] for m in enviados(tg)),
         "es del bot de auditoría: en la transición lo recibe el ADMIN con (auditoría) y el total; Rosa (auditor) no, todavía")
    debe(rec.rec(rid3)["estado"] == "Existencia cerrada" and rec.conteo(rid3)["estado"] == "Finalizado", "esa REC quedó cerrada (solo menores)")
    cap3 = [x for x in rec.cambios_pendientes(100) if x["tipo"] == "conteo.capturado" and x["datos"]["conteo_id"] == rid3][0]["datos"]
    debe(cap3["header"]["estado_wms"] == "Finalizado" and cap3["header"]["motivo_cierre"].startswith("Diferencias menores (1 renglones)"), "su Header: Finalizado con el motivo de las menores")

    print("\n9. Cancelar la REC cancela su conteo; la sincronización entrega las copias nuevas")
    reloj.t = reloj.t.replace(minute=40)
    mas_oc()
    rid4 = nueva_rec("A-4", ["1248"])
    cp.post("/app/recepcion/%s/estante" % rid4, data={"csrf": tokp, "quien": "equipo"})
    debe(len(rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=rid4)) == 1, "REC 4 con su conteo avisado al equipo")
    r = cp.post("/app/rec/%s/cancelar" % rid4, data={"csrf": tokp, "motivo": "Factura equivocada"})
    debe(rec.conteo(rid4)["estado"] == "Cancelado" and rav.eventos_abiertos(entidad="conteo", entidad_id=rid4) == [], "cancelada la REC, el conteo queda cancelado y su aviso cerrado")
    r = api(c, "post", "/api/v1/sincronizar", json={"cola": {}, "cursor": 0, "limite": 100})
    tipos = sorted({x["tipo"] for x in r.get_json()["copias"]})
    debe(tipos == ["conteo.capturado", "conteo.foto_sic", "diferencia.fila", "rct.crear", "rec.cancelar", "rec.crear", "rec.entrada_erp", "rec.llegada", "turno.estado"], "las copias de F3 (y la fila de la diferencia, C5, y la llegada de la REC 2) salen por sincronizar junto con las de F2: %s" % ", ".join(tipos))

    print("\n10. Corte 3, C3: el conteo provisional nace del viaje y se confirma o se descarta al nacer la REC")
    viajes = ext["viajes"]
    debe(viajes.existencia is ex, "el servicio enlaza los viajes con el conteo (el provisional nace con el aviso)")

    def viaje_nuevo(ip, manual="60"):
        """OC nuevas de PLASTIFAR publicadas como esperadas (con su enlace) y el chofer que avisa desde la del vaso, con la de la bandeja marcada."""
        mas_oc()
        oc_v, oc_b = str(siguiente_oc[0] - 2), str(siguiente_oc[0] - 1)
        r = api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800, "esperadas": [
            {"orden": oc_v, "fecha": "2026-10-16", "dias": 3, "productos": [{"articulo": "1652", "nombre": "VASO #7", "cantidad": 500, "umb": "UNIDAD"}], "mas": 0},
            {"orden": oc_b, "fecha": "2026-10-16", "dias": 3, "productos": [{"articulo": "1248", "nombre": "BANDEJA #1", "cantidad": 300, "umb": "PAQUETE"}], "mas": 0}]}]})
        codigo = r.get_json()["enlaces"][oc_v].rsplit("/", 1)[1]
        r = c.post("/oc/" + codigo, data={"manual": manual, "otras": [oc_b]}, environ_base={"REMOTE_ADDR": ip})
        return r.get_json()["viaje"], oc_v, oc_b

    reloj.t = reloj.t.replace(hour=11, minute=0)
    tg.llamadas.clear()
    v, oc_v, oc_b = viaje_nuevo("10.9.1.1")
    prv = rec.provisional_de_viaje(v["viaje_id"])
    debe(prv is not None and prv["provisional"] and prv["rec_id"] is None and prv["estado"] == "Por tomar" and prv["conteo_id"].startswith("PRV-20261019-1100-")
         and [l["master_id"] for l in prv["lineas"]] == ["1652", "1248"] and prv["proveedor_nombre"] == "PLASTIFAR SA" and sorted(v["ordenes"]) == sorted([oc_v, oc_b]),
         "al avisar nace el conteo provisional PRV-… por tomar, sin REC, con un renglón por master de las dos OC del viaje (del SIC)")
    debe(all(l["detalle_id"] and l["linea_id"] is None for l in prv["lineas"]), "sus líneas tienen DetalleID propio y ninguna línea de REC")
    pid = prv["conteo_id"]
    debe(v.get("conteo") and v["conteo"]["conteo_id"] == pid and v["conteo"]["estado"] == "Por tomar", "la respuesta del aviso ya trae el conteo provisional")
    avisador.despachar()
    msgs = [m for m in enviados(tg) if "Contar antes de que llegue" in m["text"]]
    debe(len(msgs) == 2 and {m["chat_id"] for m in msgs} == {1007, 1008} and [b["callback_data"] for b in botones_de(msgs[0])] == ["tomar:" + pid, "verviaje:" + v["viaje_id"]]
         and "2 productos" in msgs[0]["text"] and pid not in msgs[0]["text"], "el mensaje 1 «Contar antes de que llegue» lleva «Contar ahora» (el PRV) y «Ver», sin nombrar el id (etapa 5)")
    html = cp.get("/app/conteos?almacen=101").get_data(as_text=True)
    debe("Conteo previo" in html and pid in html and "viene de camino" in html and ("/app/viaje/" + v["viaje_id"]) in html, "la lista de conteos lo muestra como conteo previo, con el enlace al viaje")
    tg.llamadas.clear()
    tg.llega_boton(1008, 61, "tomar:" + pid, nombre="Ana")
    bot.una_vuelta()
    prv = rec.conteo(pid)
    debe(prv["estado"] == "Tomado" and prv["asignado_a"] == "8", "Ana lo toma desde el botón del aviso del viaje")
    debe(not rav.eventos_abiertos(tipo="viaje.en_camino", entidad_id=v["viaje_id"]), "y el aviso del viaje se cierra (lo tomó Ana)")
    html = ca.get("/app/conteo/" + pid).get_data(as_text=True)
    debe('class="rotulo provisional"' in html and "Conteo previo · " in html and "antes de que llegue el camión" in html and ('data-atras="/app/viaje/' + v["viaje_id"]) in html and "Iniciar el conteo" in html,
         "la pantalla del conteo: rótulo PROVISIONAL, atrás = el viaje, Iniciar")
    n_copias = len([x for x in rec.cambios_pendientes(500) if x["tipo"] in ("conteo.foto_sic", "conteo.capturado")])
    ca.post("/app/conteo/%s/iniciar" % pid, data={"csrf": toka})
    prv = rec.conteo(pid)
    por = {l["master_id"]: l for l in prv["lineas"]}
    debe(prv["estado"] == "Iniciado" and round(por["1652"]["stock_foto"], 4) == 53 and por["1248"]["stock_foto"] == 30 and round(por["1248"]["costo_foto"], 2) == 1022.35, "iniciar toma la foto del SIC (VASO 53, BANDEJA 30)")
    r = ca.post("/app/conteo/%s/finalizar" % pid, data={"csrf": toka, "c_1652": "51", "c_1248": "30"})
    prv = rec.conteo(pid)
    debe("provisional+terminado" in loc(r) and prv["estado"] == "Finalizado" and prv["contado_por"] == "8" and prv["finalizado_en"] and all(l["diferencia"] is None for l in prv["lineas"]),
         "terminar el provisional: Finalizado sin evaluar (ninguna diferencia, ningún recuento)")
    debe(len([x for x in rec.cambios_pendientes(500) if x["tipo"] in ("conteo.foto_sic", "conteo.capturado")]) == n_copias and not any(pid in json.dumps(x["datos"]) for x in rec.cambios_pendientes(500)),
         "nada del provisional viaja al WMS: ni foto ni captura")
    html = cp.get("/app/viaje/" + v["viaje_id"]).get_data(as_text=True)
    debe(('data-conteo-provisional="%s"' % pid) in html and 'data-conteo-estado="Finalizado"' in html and "Vale cuando llegue el camión" in html, "la página del viaje muestra el conteo terminado a la espera del camión")
    html = ca.get("/app/conteo/" + pid).get_data(as_text=True)
    debe('data-prv-destino="espera"' in html and "Lo contado (antes del camión)" in html, "y la del conteo lo dice: terminado antes de la llegada")

    # llega el camión: el turno cumple el viaje, la REC nace con las OC marcadas y hereda el conteo (stock igual)
    reloj.t = reloj.t.replace(hour=11, minute=40)
    r = registrar(c, u101, datos(proveedor_id="8", factura="P-1"))
    tid = r.get_json()["turno"]["id"]
    debe(alm.viaje(v["viaje_id"])["estado"] == "llego" and alm.obtener(tid)["viaje_id"] == v["viaje_id"], "el turno del QR cumple el viaje")
    cp.post("/app/turno/%s/atender" % tid, data={"csrf": tokp})
    html = cp.get("/app/turno/%s?proveedor=8" % tid).get_data(as_text=True)
    debe('data-premarcados="2"' in html and html.count('checked data-del-viaje="1"') == 2, "al crear la REC, los dos productos de las OC del viaje vienen marcados")
    tg.llamadas.clear()
    r = cp.post("/app/turno/%s/rec" % tid, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652", "1248"]})
    rid5 = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    c5 = rec.conteo(rid5)
    por5 = {l["master_id"]: l for l in c5["lineas"]}
    debe(c5["heredado_de"] == pid and c5["estado"] == "Finalizado" and c5["contado_por"] == "8" and c5["asignado_a"] == "8" and c5["iniciado_en"] == prv["iniciado_en"],
         "el conteo de la REC hereda el provisional: Finalizado solo, contado por Ana, con la hora de inicio del provisional")
    debe(por5["1652"]["fisico_total"] == 51 and por5["1652"]["stock_foto"] == 53 and por5["1652"]["estado_linea"] == "menor" and por5["1652"]["diferencia"] == -2
         and por5["1248"]["fisico_total"] == 30 and por5["1248"]["estado_linea"] == "cerrada" and all(l["detalle_id"] == l["linea_id"] for l in c5["lineas"]),
         "con lo contado tal cual y la foto del provisional: VASO −2 (menor), BANDEJA cuadra; los DetalleID son los de la REC")
    debe(rec.rec(rid5)["estado"] == "Existencia cerrada" and len(rec.diferencias_de(rid5)) == 1, "la REC sigue las reglas de siempre: Existencia cerrada con su menor registrada")
    prv = rec.conteo(pid)
    debe(prv["estado"] == "Confirmado" and prv["heredado_por"] == rid5 and prv["confirmado_en"], "el provisional queda Confirmado y apunta al conteo que lo heredó")
    tipos5 = sorted(x["tipo"] for x in rec.cambios_pendientes(500) if x.get("rec_id") == rid5)
    debe(tipos5 == ["conteo.capturado", "conteo.foto_sic", "rec.crear"], "al WMS van las copias de siempre del conteo de la REC (foto y captura), nada del PRV: %s" % ", ".join(tipos5))
    debe(not rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=rid5) and not [m for m in enviados(tg) if "Contar el estante de" in m["text"]], "no hay aviso «Tomar» para un conteo que ya está contado")
    html = cp.get("/app/recepcion/" + rid5).get_data(as_text=True)
    debe("contado antes de llegar" in html, "la ficha de la REC lo dice")
    html = cp.get("/app/conteo/" + rid5).get_data(as_text=True)
    debe(('data-heredado="%s"' % pid) in html, "y la pantalla del conteo enlaza el provisional que heredó")

    # el stock cambió entre el provisional y la llegada: se descarta y la REC nace con un conteo nuevo
    reloj.t = reloj.t.replace(hour=12, minute=0)
    v2, _, _ = viaje_nuevo("10.9.1.2")
    p2 = rec.provisional_de_viaje(v2["viaje_id"])["conteo_id"]
    ex.tomar(p2, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % p2, data={"csrf": toka})
    ca.post("/app/conteo/%s/finalizar" % p2, data={"csrf": toka, "c_1652": "53", "c_1248": "30"})
    STOCK[0]["Exist"] = 45.0                                    # una venta del VASO en el 101: 53 → 48
    r = registrar(c, u101, datos(proveedor_id="8", factura="P-2"))
    tid2 = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % tid2, data={"csrf": tokp})
    tg.llamadas.clear()
    r = cp.post("/app/turno/%s/rec" % tid2, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652", "1248"]})
    rid6 = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    pp2 = rec.conteo(p2)
    debe(pp2["estado"] == "Cancelado" and pp2["descartado_motivo"].startswith("stock cambió: 1652 53 → 48"), "el stock del VASO cambió: el provisional se descarta y dice por qué")
    c6 = rec.conteo(rid6)
    debe(c6["estado"] == "Por tomar" and c6["heredado_de"] is None and not rav.eventos_abiertos(tipo="conteo.asignar", entidad_id=rid6) and rec.rec(rid6)["estado"] == "Existencia pendiente",
         "la REC nace con un conteo nuevo por tomar, como siempre (etapa 5: el aviso sale cuando el encargado elige «Avisar al equipo»)")
    html = cp.get("/app/viaje/" + v2["viaje_id"]).get_data(as_text=True)
    debe('data-conteo-estado="Cancelado"' in html and "Descartado: stock cambió" in html, "el viaje muestra el descarte")
    STOCK[0]["Exist"] = 50.0

    # tomado pero sin iniciar: no hay nada que heredar
    reloj.t = reloj.t.replace(hour=12, minute=20)
    v3, _, _ = viaje_nuevo("10.9.1.3")
    p3 = rec.provisional_de_viaje(v3["viaje_id"])["conteo_id"]
    ex.tomar(p3, perfil_a)
    r = registrar(c, u101, datos(proveedor_id="8", factura="P-3"))
    tid3 = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % tid3, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % tid3, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652"]})
    rid7 = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    debe(rec.conteo(p3)["estado"] == "Cancelado" and "no se había iniciado" in rec.conteo(p3)["descartado_motivo"] and rec.conteo(rid7)["estado"] == "Por tomar",
         "un provisional tomado pero no iniciado se descarta («no se había iniciado») y la REC nace como siempre")

    # la casilla «contar de nuevo» (28/10): el encargado descarta el provisional aunque esté terminado
    reloj.t = reloj.t.replace(hour=12, minute=30)
    v3b, _, _ = viaje_nuevo("10.9.1.6")
    p3b = rec.provisional_de_viaje(v3b["viaje_id"])["conteo_id"]
    ex.tomar(p3b, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % p3b, data={"csrf": toka})
    ca.post("/app/conteo/%s/finalizar" % p3b, data={"csrf": toka, "c_1652": "53", "c_1248": "30"})
    r = registrar(c, u101, datos(proveedor_id="8", factura="P-3b"))
    tid3b = r.get_json()["turno"]["id"]
    cp.post("/app/turno/%s/atender" % tid3b, data={"csrf": tokp})
    html = cp.get("/app/turno/%s?proveedor=8" % tid3b).get_data(as_text=True)
    debe(('data-provisional="%s"' % p3b) in html and 'name="sin_provisional"' in html and "El estante ya se contó antes de llegar" in html and ", a medias" not in html, "la pantalla del turno avisa del provisional terminado y ofrece «Contar de nuevo en vez de reutilizarlo»")
    r = cp.post("/app/turno/%s/rec" % tid3b, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652", "1248"], "sin_provisional": "1"})
    rid7b = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    debe(rec.conteo(p3b)["estado"] == "Cancelado" and "prefirió contar de nuevo" in rec.conteo(p3b)["descartado_motivo"] and rec.conteo(rid7b)["estado"] == "Por tomar" and rec.conteo(rid7b)["heredado_de"] is None,
         "con la casilla marcada, el provisional se descarta («el encargado prefirió contar de nuevo») y la REC nace con un conteo nuevo por tomar")

    # cancelar el viaje y vencerlo también descartan
    reloj.t = reloj.t.replace(hour=12, minute=40)
    v4, _, _ = viaje_nuevo("10.9.1.4")
    p4 = rec.provisional_de_viaje(v4["viaje_id"])["conteo_id"]
    cp.post("/app/viaje/%s/cancelar" % v4["viaje_id"], data={"csrf": tokp})
    debe(rec.conteo(p4)["estado"] == "Cancelado" and "viaje cancelado por Pedro" in rec.conteo(p4)["descartado_motivo"], "cancelar el viaje desde la mini app descarta el provisional")
    reloj.t = reloj.t.replace(hour=13, minute=0)
    v5, _, _ = viaje_nuevo("10.9.1.5")
    p5 = rec.provisional_de_viaje(v5["viaje_id"])["conteo_id"]
    ex.soltar(p5, perfil_a) if rec.conteo(p5)["estado"] == "Tomado" else None
    reloj.t = reloj.t.replace(hour=19, minute=30)
    debe(viajes.vencer() == 1 and rec.conteo(p5)["estado"] == "Cancelado" and "viaje vencido" in rec.conteo(p5)["descartado_motivo"] and not rav.eventos_abiertos(entidad="conteo", entidad_id=p5),
         "al vencer el viaje (cierre + 2 h) el provisional se descarta y no queda aviso abierto")
    from base_sql import conectar
    with conectar(base) as con:
        n_reales = con.escalar("SELECT COUNT(*) FROM {r}.conteo WHERE provisional = 0 AND tipo = 'existencia' AND finalizado_en IS NOT NULL")
        n_prv = con.escalar("SELECT COUNT(*) FROM {r}.conteo WHERE provisional = 1 AND finalizado_en IS NOT NULL")
    res, _ab = rec.datos_resumen(reloj.t.replace(hour=0, minute=0), reloj.t.replace(hour=23, minute=59), ["101"])
    debe(n_prv >= 2 and res["101"]["conteos"] == n_reales, "el resumen del día cuenta los conteos de las REC (%d) y ninguno de los %d provisionales terminados" % (n_reales, n_prv))

    print("\n11. 29/10: el teórico del recuento suma lo recibido por REC sin entrada en el SIC")
    reloj.t = reloj.t.replace(hour=15, minute=0)
    for x in rec.recs_sin_entrada():                      # lo recibido hasta aquí ya tiene su entrada en el SIC (para medir solo lo de esta sección)
        rec.ligar_entrada(x["rec_id"], {"id": 770000 + len(x["rec_id"]), "base": "DPE", "fecha": "2026-10-19", "factura": x["rec_id"][-3:]}, "oc", reloj.t, {"rec_id": x["rec_id"]})
    for o in OC:                                          # las OC viejas ya se recibieron en el SIC de mentira: solo la nueva queda pendiente
        o["RecCantidad"], o["RecOferta"] = o["Cantidad"], o["Oferta"]
    STOCK[1]["Exist"], STOCK[2]["Exist"] = 0.0, 0.0       # el VASO solo en el 101 (sin el 102 ni la caja): la foto es la que dice STOCK[0]
    siguiente_oc[0] = 10102090

    def oc_vasos(cantidad):
        for o in OC:                                      # lo anterior ya se recibió en el SIC de mentira: solo la OC nueva queda pendiente
            o["RecCantidad"], o["RecOferta"] = o["Cantidad"], o["Oferta"]
        OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-10-19", "ReferenciaID": "", "ArticuloID": "1652", "MasterID": "1652", "Factor": 1, "Descripcion": "VASO #7", "MasterNombre": "VASO #7",
                   "UMB": "UNIDAD", "Cantidad": cantidad, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
        siguiente_oc[0] += 1
        sic.olvidar("oc|")

    def vaso(cid):
        return [l for l in rec.conteo(cid)["lineas"] if l["master_id"] == "1652"][0]

    # A. La entrada ya ligada: el SIC dice 135 (35 + los 100 que llegaron) y no hay nada que sumar; recuento 150 → +15, sin aviso
    oc_vasos(100)
    rid6 = nueva_rec("A-6", ["1652"])
    esp6 = [l for l in rec.rec(rid6)["lineas"] if l["master_id"] == "1652"][0]["esperado"]
    debe(rid6 is not None and esp6 == 100, "REC 6 espera los 100 vasos de su OC (%s)" % esp6)
    STOCK[0]["Exist"] = 35.0
    ex.tomar(rid6, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % rid6, data={"csrf": toka})
    ca.post("/app/conteo/%s/finalizar" % rid6, data={"csrf": toka, "c_1652": "50"})
    debe(vaso(rid6)["stock_foto"] == 35 and rec.conteo(rid6)["estado"] == "Con diferencia", "el conteo del estante: SIC 35, contado 50: nace el recuento")
    cp.post("/app/llegada/%s/confirmar" % rid6, data={"csrf": tokp, "r_1652": "100"})
    rec.ligar_entrada(rid6, {"id": 777006, "base": "DPE", "fecha": "2026-10-19", "factura": "A-6"}, "oc", reloj.t, {"rec_id": rid6})
    STOCK[0]["Exist"] = 135.0
    rct6 = [x for x in rec.conteos_de_rec(rid6) if x["numero"] == 2][0]["conteo_id"]
    ex.tomar(rct6, perfil_p)
    cp.post("/app/conteo/%s/iniciar" % rct6, data={"csrf": tokp})
    debe(vaso(rct6)["stock_foto"] == 135 and not vaso(rct6)["recibido_sin_sic"], "el recuento toma su propia foto (135): la entrada ya está en el SIC, nada que sumar")
    html = cp.get("/app/conteo/" + rct6).get_data(as_text=True)
    debe("data-sin-sic" not in html, "y la pantalla no avisa nada")
    cp.post("/app/conteo/%s/finalizar" % rct6, data={"csrf": tokp, "c_1652": "150"})
    debe(vaso(rct6)["diferencia"] == 15 and vaso(rct6)["estado_linea"] == "persistente", "recuento 150 contra 135: +15")
    fila6 = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "diferencia.fila" and x["datos"]["fila"]["RecuentoID"] == rct6][-1]["datos"]["fila"]
    debe(fila6["RecibidoSinSIC"] == "" and fila6["SinEntradaSIC"] == "", "la fila para el WMS no trae nada sin entrada")

    # B. La entrada todavía no está ligada: SIC 35, llegaron 100, recuento 150 → teórico 135, +15, con aviso y con el detalle
    oc_vasos(100)
    rid7 = nueva_rec("A-7", ["1652"])
    STOCK[0]["Exist"] = 35.0
    ex.tomar(rid7, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % rid7, data={"csrf": toka})
    ca.post("/app/conteo/%s/finalizar" % rid7, data={"csrf": toka, "c_1652": "50"})
    reloj.t = reloj.t.replace(hour=15, minute=20)
    cp.post("/app/llegada/%s/confirmar" % rid7, data={"csrf": tokp, "r_1652": "100"})
    debe(rec.rec(rid7)["estado"] == "Recibida" and rec.rec(rid7)["entrada_erp"] != "ligada", "llegaron los 100 de la REC 7 y su entrada no está ligada en el SIC")
    rct7 = [x for x in rec.conteos_de_rec(rid7) if x["numero"] == 2][0]["conteo_id"]
    ex.tomar(rct7, perfil_p)
    cp.post("/app/conteo/%s/iniciar" % rct7, data={"csrf": tokp})
    l7 = vaso(rct7)
    debe(l7["stock_foto"] == 35 and l7["recibido_sin_sic"] == 100 and rid7 in (l7.get("sin_sic_detalle") or "") and rid6 not in (l7.get("sin_sic_detalle") or ""),
         "el recuento toma su foto (35) y suma lo recibido sin entrada en el SIC (100, solo la REC 7), con el detalle de la REC")
    html = cp.get("/app/conteo/" + rct7).get_data(as_text=True)
    debe('data-sin-sic="1652"' in html and "todavía no está en el SIC" in html and ">100<" not in html and "100 " not in html.split("data-sin-sic")[1][:300] and rid7 not in html.split("data-sin-sic")[1][:300],
         "quien recuenta ve el aviso («cuéntela también») sin cantidades ni la REC")
    cp.post("/app/conteo/%s/finalizar" % rct7, data={"csrf": tokp, "c_1652": "150"})
    l7 = vaso(rct7)
    debe(l7["diferencia"] == 15 and l7["estado_linea"] == "persistente", "recuento 150 contra el teórico 135 (35 + 100): diferencia +15, persistente")
    html = cp.get("/app/conteo/" + rct7).get_data(as_text=True)
    debe("data-sin-sic-nota" in html and "+15" in html, "el resultado del recuento dice que se midió contra la foto más lo recibido sin entrada")
    d7 = [d for d in rec.diferencias_de(rid7) if d["estado"] == "Persistente"][0]
    html = cp.get("/app/diferencia/" + d7["dif_id"]).get_data(as_text=True)
    debe("data-sin-sic" in html and "data-sin-sic-detalle" in html and rid7 in html and "sin entrada en el SIC" in html and "+100" in html and "teórico 135" in html,
         "la ficha de la diferencia trae la evidencia: recibido sin entrada +100, teórico 135, y el detalle (la REC, los 100, la fecha)")
    fila7 = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "diferencia.fila" and x["datos"]["fila"]["RecuentoID"] == rct7][-1]["datos"]["fila"]
    debe(fila7["RecibidoSinSIC"] == 100 and fila7["SinEntradaSIC"] == "%s · 100 el 19/10 · sin entrada en el SIC" % rid7 and fila7["Cantidad"] == 15,
         "y la fila para el WMS lleva RecibidoSinSIC = 100 y el detalle (%s)" % fila7["SinEntradaSIC"])
    foto7 = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "conteo.foto_sic" and x["datos"]["conteo_id"] == rct7][-1]["datos"]
    debe(foto7["lineas"][0]["recibido_sin_sic"] == 100 and foto7["lineas"][0]["stock"] == 35, "la copia conteo.foto_sic del recuento lleva la foto (35) y lo recibido sin entrada (100)")

    print("\n12. C9 (29/10): el primer conteo del segundo camión y el provisional también suman lo recibido sin entrada; nunca dos veces")
    reloj.t = reloj.t.replace(hour=16, minute=0)
    entradas_real = ex.entradas
    debe(entradas_real is ext["entradas"], "el servicio enlaza el conteo con el ligado de entradas (la vuelta previa)")
    # A. La REC 7 sigue recibida sin entrada en el SIC (100 vasos en el estante): el conteo de existencia de la REC 8 los toma en cuenta
    oc_vasos(100)
    rid8 = nueva_rec("A-8", ["1652"])
    STOCK[0]["Exist"] = 35.0
    ex.tomar(rid8, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % rid8, data={"csrf": toka})
    l8 = vaso(rid8)
    debe(rec.rec(rid7)["entrada_erp"] != "ligada" and l8["stock_foto"] == 35 and l8["recibido_sin_sic"] == 100 and rid7 in (l8.get("sin_sic_detalle") or ""),
         "el conteo de existencia de la REC 8 (segundo camión) toma la foto (35) y suma los 100 de la REC 7 que están en el estante sin entrada en el SIC")
    html = ca.get("/app/conteo/" + rid8).get_data(as_text=True)
    debe('data-sin-sic="1652"' in html and "todavía no está en el SIC" in html, "quien cuenta ve el aviso «cuéntela también»")
    ca.post("/app/conteo/%s/finalizar" % rid8, data={"csrf": toka, "c_1652": "135"})
    l8 = vaso(rid8)
    debe(l8["diferencia"] == 0 and l8["estado_linea"] == "cerrada" and rec.conteo(rid8)["estado"] == "Finalizado" and rec.rec(rid8)["estado"] == "Existencia cerrada",
         "contó 135 (35 + los 100 del camión A): cuadra; sin el sobrante falso de +100")
    html = ca.get("/app/conteo/" + rid8).get_data(as_text=True)
    debe("data-sin-sic-nota" in html, "y el resultado dice contra qué se midió")

    # B. Compras ya registró la entrada de la REC 7 y el servicio no la había ligado: la vuelta previa la liga y no se suma dos veces
    class Ligador:
        vueltas = 0

        def revisar(self):
            self.vueltas += 1
            rec.ligar_entrada(rid7, {"id": 777007, "base": "DPE", "fecha": "2026-10-19", "factura": "A-7"}, "referencia", reloj.t, {"rec_id": rid7})
            return {"ligadas": 1}
    ex.entradas = Ligador()
    STOCK[0]["Exist"] = 135.0                                   # el SIC ya tiene la entrada de la REC 7
    oc_vasos(100)
    rid9 = nueva_rec("A-9", ["1652"])
    ex.tomar(rid9, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % rid9, data={"csrf": toka})
    l9 = vaso(rid9)
    debe(ex.entradas.vueltas == 1 and rec.rec(rid7)["entrada_erp"] == "ligada" and l9["stock_foto"] == 135 and not l9["recibido_sin_sic"],
         "al iniciar, como había mercancía pendiente, el servicio dio una vuelta del ligado: la REC 7 quedó ligada y no se suma (foto 135, nada pendiente)")
    ca.post("/app/conteo/%s/finalizar" % rid9, data={"csrf": toka, "c_1652": "135"})
    debe(vaso(rid9)["diferencia"] == 0, "135 contra 135: cuadra, sin contar los 100 dos veces")
    ex.entradas = entradas_real

    # C. El conteo provisional del siguiente camión también lo suma, y la REC que lo hereda lo conserva con su evidencia
    cp.post("/app/llegada/%s/confirmar" % rid8, data={"csrf": tokp, "r_1652": "100"})
    debe(rec.rec(rid8)["estado"] == "Recibida" and rec.rec(rid8)["entrada_erp"] != "ligada", "la REC 8 se recibe: otros 100 vasos en el estante sin entrada en el SIC")
    reloj.t = reloj.t.replace(hour=16, minute=30)
    v9, oc_v9, oc_b9 = viaje_nuevo("10.9.1.9")
    p9 = rec.provisional_de_viaje(v9["viaje_id"])["conteo_id"]
    ex.tomar(p9, perfil_a)
    ca.post("/app/conteo/%s/iniciar" % p9, data={"csrf": toka})
    l = vaso(p9)
    debe(l["stock_foto"] == 135 and l["recibido_sin_sic"] == 100 and rid8 in (l.get("sin_sic_detalle") or "") and rid7 not in (l.get("sin_sic_detalle") or ""),
         "el provisional del tercer camión: foto 135 más los 100 de la REC 8 (la 7 ya está ligada y no cuenta)")
    lb = [x for x in rec.conteo(p9)["lineas"] if x["master_id"] == "1248"][0]
    ca.post("/app/conteo/%s/finalizar" % p9, data={"csrf": toka, "c_1652": "235", "c_1248": "%g" % (lb["stock_foto"] + (lb.get("recibido_sin_sic") or 0))})
    debe(rec.conteo(p9)["estado"] == "Finalizado", "el provisional queda terminado con 235 vasos")
    reloj.t = reloj.t.replace(hour=16, minute=50)
    r = registrar(c, u101, datos(proveedor_id="8", factura="P-9", ocs=[oc_v9]))
    tid9 = r.get_json()["turno"]["id"]
    debe(alm.obtener(tid9)["viaje_id"] == v9["viaje_id"] and alm.viaje(v9["viaje_id"])["ligado_por"] == "puerta:oc", "en la puerta el chofer marca la OC del viaje: el turno lo cumple por la OC")
    cp.post("/app/turno/%s/atender" % tid9, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % tid9, data={"csrf": tokp, "proveedor_id": "8", "marcados": ["1652", "1248"]})
    rid10 = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    c10, l10 = rec.conteo(rid10), vaso(rid10)
    debe(c10["heredado_de"] == p9 and c10["estado"] == "Finalizado" and l10["recibido_sin_sic"] == 100 and rid8 in (l10.get("sin_sic_detalle") or "") and l10["diferencia"] == 0 and l10["estado_linea"] == "cerrada",
         "la REC del tercer camión hereda el provisional con lo recibido sin entrada: 235 contra 135 + 100 cuadra, y la evidencia (la REC 8) viaja con la línea")
    foto10 = [x for x in rec.cambios_pendientes(500) if x["tipo"] == "conteo.foto_sic" and x["datos"]["conteo_id"] == rid10][-1]["datos"]
    debe([x for x in foto10["lineas"] if x["master_id"] == "1652"][0]["recibido_sin_sic"] == 100, "y la copia conteo.foto_sic lo lleva al WMS")
    # 02/11: sin viaje avisado, la OC que el chofer marcó en la puerta viene premarcada al crear la REC
    oc_vasos(100)                                           # una OC nueva de vasos (las anteriores quedan consumidas en el SIC de mentira)
    oc_p = str(siguiente_oc[0] - 1)
    r = registrar(c, u101, datos(proveedor_id="8", factura="P-10", ocs=[oc_p]))
    tid10 = r.get_json()["turno"]["id"]
    debe(not alm.obtener(tid10)["viaje_id"] and alm.obtener(tid10)["ocs_declaradas"] == [oc_p], "un turno sin viaje con la OC nueva de vasos marcada en la puerta")
    cp.post("/app/turno/%s/atender" % tid10, data={"csrf": tokp})
    html = cp.get("/app/turno/%s?proveedor=8" % tid10).get_data(as_text=True)
    debe(('data-ocs-puerta="%s"' % oc_p) in html and 'data-premarcados="1"' in html and html.count('checked data-del-viaje="1"') == 1 and "Trae la OC" in html,
         "la pantalla del turno dice la OC marcada y premarca solo su producto (el vaso), aunque no haya viaje")

print()
if fallas:
    print("BANCO DE CONTEOS: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE CONTEOS: todo en orden")
