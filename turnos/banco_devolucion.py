# -*- coding: utf-8 -*-
"""
banco_devolucion.py - El conduce de devolución lo decide el encargado (04/11/2026, plan-conduce-devolucion.md).

    turnos\\.venv\\Scripts\\python turnos\\banco_devolucion.py

1. Las reglas puras (devolucion.py): qué se captura, lo forzado, qué se resta de lo recibido y de la avería.
2. Los motivos (devoluciones.json) y el folio DEV-<almacén>-NNNNNN: consecutivo por almacén y único aunque lo pidan varios a la vez.
3. Al confirmar: el encargado devuelve con motivo; el no esperado que Compras rechazó vuelve completo; lo que vuelve se resta
   (como la columna Q del WMS), la entrega queda incompleta, la OC suelta lo devuelto, el conduce sale con su folio y el WMS
   recibe Q y K con el folio.
4. Después de confirmar, en la ficha, solo el encargado y con el camión en el patio; Compras que rechaza tarde avisa a los
   encargados; con el camión fuera o la entrada en el SIC ya no se puede.

Usa Recepcion_pruebas con el prefijo p_bdevol_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import io
import json
import re
import sys
import tempfile
import threading
import uuid
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import devolucion as D                                        # noqa: E402
import recepcion as R                                         # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, conectar, preparar_esquema   # noqa: E402
from config import Config                                     # noqa: E402
from parametros import MOTIVOS_DEVOLUCION, Parametros         # noqa: E402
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
        self.t = datetime(2026, 11, 4, 10, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="bdevol_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"
MOT = [dict(m) for m in MOTIVOS_DEVOLUCION]


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": [], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
        "almacenes": {"101": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 2, "atencion_en": "miniapp"},
                      "202": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1},
                      "203": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1}}}), encoding="utf-8")
    (carpeta / "llegadas.json").write_text(json.dumps({"general": {"P90": 20.0}, "por_proveedor": {"PLASTIFAR SA": {"id": 8, "P90": 10.0}}}), encoding="utf-8")
    (carpeta / "duraciones.json").write_text(json.dumps({"n": 10, "minutos_general": {"mediana": 30.0}, "por_proveedor": {}, "tramos_unidades": [], "por_tramo_unidades": []}), encoding="utf-8")
    (carpeta / "avisos.json").write_text((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"), encoding="utf-8")
    (carpeta / "devoluciones.json").write_text((AQUI / "parametros" / "devoluciones.json").read_text(encoding="utf-8"), encoding="utf-8")
    (carpeta / "conteos.json").write_text(json.dumps({"umbral_menor_rd": 200, "menor_acumulada_rd": 200, "menor_acumulada_dias": 30, "tope_gerencia_rd": 5000, "recuento_misma_persona": False}), encoding="utf-8")
    return carpeta


OC = []
siguiente_oc = [10103001]
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "5000", "Nombre": "CUCHARA SOPERA", "UMB": "PAQUETE", "ProveedorID": "", "MasterID": "", "Factor": 1}]
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 50.0}, {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 30.0}, {"ArticuloID": "5000", "AlmacenID": 101, "Exist": 0.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.0}, {"ArticuloID": "1248", "CostoUltimo": 1000.0}, {"ArticuloID": "5000", "CostoUltimo": 10.0}]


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
    return cliente.post(url, data=cuerpo, content_type="multipart/form-data", environ_base={"REMOTE_ADDR": "10.2.0.%d" % next(_ips)})


def csrf_de(cliente, ruta="/app/"):
    m = re.search(r'name="csrf" (?:value|content)="([0-9a-f]+)"', cliente.get(ruta).get_data(as_text=True))
    return m.group(1) if m else ""


def loc(r):
    return r.headers.get("Location", "")


def por_m(lineas):
    return {str(l["master_id"]): l for l in lineas}


print("1. Las reglas puras")
L3 = [{"master_id": "1652", "descripcion": "VASO", "umb": "UNIDAD", "averiado": 10, "no_esperado": False},
      {"master_id": "1248", "descripcion": "BANDEJA", "umb": "PAQUETE", "averiado": 0, "no_esperado": False},
      {"master_id": "5000", "descripcion": "CUCHARA", "umb": "PAQUETE", "averiado": 0, "no_esperado": True, "autorizacion": "rechazado"}]
DISP = {"1652": 500, "1248": 300, "5000": 4}
debe(D.forzadas(L3, DISP) == {"5000": {"cantidad": 4, "motivo": "rechazo_compras", "nota": "", "forzada": True}} and D.forzadas(L3, {"5000": 0}) == {},
     "lo forzado: el no esperado rechazado con algo contado vuelve todo (sin contar, nada)")
d, e = D.capturar({"v_1652": "", "v_1248": "0"}, L3, DISP, MOT)
debe(list(d) == ["5000"] and e == [], "vacío y cero: no vuelve nada (solo lo forzado)")
d, e = D.capturar({"v_1652": "600", "vm_1652": "averia_transporte"}, L3, DISP, MOT)
debe("no pueden volver 600 si se quedaron 500" in e[0], "no puede volver más de lo que se quedó")
d, e = D.capturar({"v_1652": "5"}, L3, DISP, MOT)
debe("escoja por qué vuelve" in e[0], "sin motivo, no")
d, e = D.capturar({"v_1652": "5", "vm_1652": "de_mas"}, L3, DISP, MOT)
debe("escoja por qué vuelve" in e[0], "los motivos del servicio (llegó de más, rechazo de Compras) no se escogen a mano")
d, e = D.capturar({"v_1248": "2", "vm_1248": "otro"}, L3, DISP, MOT)
debe("escriba la nota de «Otro»" in e[0], "«Otro» pide su nota")
d, e = D.capturar({"v_1652": "10", "vm_1652": "averia_transporte", "v_1248": "2,5", "vm_1248": "otro", "vn_1248": "tapas sueltas"}, L3, DISP, MOT)
debe(e == [] and d["1652"] == {"cantidad": 10, "motivo": "averia_transporte", "nota": "", "forzada": False} and d["1248"]["cantidad"] == 2.5 and d["1248"]["nota"] == "tapas sueltas",
     "con motivo y nota: vale; la coma decimal se lee")
cambios, conduce = D.aplicar(L3, DISP, d, MOT)
debe(cambios["1652"] == {"recibido": 490, "averiado": 0, "devuelto": 10, "motivo": "averia_transporte", "nota": ""} and cambios["1248"]["recibido"] == 297.5 and cambios["1248"]["averiado"] == 0
     and cambios["5000"]["recibido"] == 0 and cambios["5000"]["devuelto"] == 4,
     "lo que vuelve se resta de lo recibido; con motivo de avería, sale primero de lo averiado (10 averiados vuelven: queda 0)")
c2, _ = D.aplicar(L3, DISP, {"1652": {"cantidad": 10, "motivo": "vencido", "nota": ""}}, MOT)
debe(c2["1652"]["averiado"] == 10 and c2["1652"]["recibido"] == 490, "con otro motivo, la avería se queda anotada (como la columna K del WMS)")
c3, _ = D.aplicar([dict(L3[0], devuelto=5)], DISP, {"1652": {"cantidad": 497, "motivo": "vencido", "nota": ""}}, MOT)
debe(c3["1652"]["averiado"] == 3 and c3["1652"]["devuelto"] == 502, "la avería que se queda nunca es más que lo que se queda; lo devuelto se acumula")
debe([(x["master_id"], x["motivo"], x["clase"]) for x in conduce] == [("1652", "Avería en el transporte", "devolucion"), ("1248", "Otro: tapas sueltas", "devolucion"), ("5000", "No esperado rechazado por Compras", "no_esperado")]
     and D.resumen(conduce) == "Avería en el transporte, Otro, No esperado rechazado por Compras", "las líneas del conduce con el texto del motivo; el resumen sin repetir")

print("\n2. Los motivos y el folio")
par_p = Parametros(parametros_de_prueba())
debe([m["id"] for m in par_p.motivos_devolucion()] == [m["id"] for m in MOT] and len(MOT) == 10 and [m for m in MOT if m.get("nota")][0]["id"] == "otro",
     "devoluciones.json: los diez motivos, «Otro» con nota")
debe(len(Parametros(tmp / "no_existe").motivos_devolucion()) == 10, "sin el archivo, la misma lista: la pantalla nunca queda sin motivos")

base = base_de_pruebas("bdevol")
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
    ids, rav, avisador, rec, ex, rb = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["existencia"], ext["recibo"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "101", "rol": "COMPRAS", "activo": True, "correo": "carla@x"}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("20", 1020)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("7", "encargado", "101", por="1")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800}]})
    cp = app.test_client(); cp.get("/app/dev"); tokp = csrf_de(cp)                                       # Pedro, encargado
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    ca = app.test_client(); ca.set_cookie("sesion_app", sesion("8"), path="/app"); toka = csrf_de(ca)     # Ana, del equipo
    cc = app.test_client(); cc.set_cookie("sesion_app", sesion("20"), path="/app"); tokc = csrf_de(cc)    # Carla, Compras
    perfil_a = ids.perfil("8")

    def mas_oc():
        for aid, nombre, umb, cant in (("1652", "VASO #7", "UNIDAD", 500), ("1248", "BANDEJA #1", "PAQUETE", 300)):
            OC.append({"OrdenID": siguiente_oc[0], "Fecha": "2026-11-01", "ReferenciaID": "", "ArticuloID": aid, "MasterID": aid, "Factor": 1, "Descripcion": nombre, "MasterNombre": nombre,
                       "UMB": umb, "Cantidad": cant, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
            siguiente_oc[0] += 1
        sic.olvidar("oc|")

    def nueva_rec(factura, marcados, no_esperados=""):
        mas_oc()
        r = registrar(c, u101, datos(proveedor_id="8", factura=factura))
        tid = r.get_json()["turno"]["id"]
        cp.post("/app/turno/%s/atender" % tid, data={"csrf": tokp})
        r = cp.post("/app/turno/%s/rec" % tid, data={"csrf": tokp, "proveedor_id": "8", "marcados": marcados, "no_esperados": no_esperados})
        m = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
        if not m:
            raise SystemExit("no se creó la REC: %s" % loc(r))
        return m.group(1), tid

    def existencia_limpia(rid, capt):
        ex.tomar(rid, perfil_a)
        ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
        return ca.post("/app/conteo/%s/finalizar" % rid, data=dict({"csrf": toka}, **capt))

    def confirmar(rid, campos, con_conduce=True):
        cuerpo = dict({"csrf": tokp}, **campos)
        cuerpo["foto_1652"] = (io.BytesIO(JPG), "averia.jpg")
        if con_conduce:
            cuerpo["conduce"] = (io.BytesIO(JPG), "conduce.jpg")
        return cp.post("/app/llegada/%s/confirmar" % rid, data=cuerpo, content_type="multipart/form-data")

    rid0, _t0 = nueva_rec("D-0", ["1652", "1248"])
    with conectar(base) as con:
        with con.transaccion():
            f202 = rec._siguiente_folio(con, "DEV-202")
    debe(f202 == "DEV-202-000001", "cada almacén lleva su serie: el primero del 202 es DEV-202-000001")
    folios, errores_hilos = [], []

    def un_documento():
        try:
            folios.append(rec.crear_documento(rid0, "conduce_devolucion", [], lambda n, f: ("x.pdf", b"%PDF"), "7")["folio"])
        except Exception as ex_:  # noqa: BLE001
            errores_hilos.append(str(ex_))

    hilos = [threading.Thread(target=un_documento) for _ in range(5)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    debe(not errores_hilos and sorted(folios) == ["DEV-101-%06d" % i for i in range(1, 6)], "cinco conduces a la vez en el 101: DEV-101-000001 a 000005, sin repetir ni saltar (%s)" % (errores_hilos or sorted(folios)))
    with conectar(base) as con:
        dup = con.escalar("SELECT COUNT(*) FROM {r}.documento WHERE folio IS NOT NULL") == con.escalar("SELECT COUNT(DISTINCT folio) FROM {r}.documento WHERE folio IS NOT NULL")
    debe(dup, "y la base no tiene dos documentos con el mismo folio (índice único)")

    print("\n3. Al confirmar: el encargado decide qué vuelve")
    rid, tid = nueva_rec("D-1", ["1652", "1248"], "5000")
    ne = [l for l in rec.rec(rid)["lineas"] if l["no_esperado"]][0]
    r = cc.post("/app/linea/%s/autorizar" % ne["linea_id"], data={"csrf": tokc, "decision": "rechazado"})
    debe("El+encargado+lo+devuelve+en+el+conduce+al+confirmar" in loc(r) and not rav.eventos_abiertos(tipo="devolucion.pendiente"),
         "Compras rechaza antes de la llegada: no sale conduce ni aviso; el encargado lo devuelve al confirmar")
    existencia_limpia(rid, {"c_1652": "50", "c_1248": "30", "c_5000": "0"})
    html = cp.get("/app/llegada/" + rid).get_data(as_text=True)
    debe("¿Algo vuelve en el camión?" in html and 'name="v_1652"' in html and 'data-vuelve-forzada="5000"' in html and 'name="v_5000"' not in html
         and 'value="de_mas"' not in html and 'value="otro" data-nota="1"' in html, "la confirmación del encargado: «¿Algo vuelve?» con los motivos para escoger; la CUCHARA rechazada va fija")
    debe("¿Algo vuelve en el camión?" not in ca.get("/app/llegada/" + rid).get_data(as_text=True), "Ana (del equipo) cuenta, pero no ve «¿Algo vuelve?»")
    base_campos = {"r_1652": "500", "a_1652": "10", "r_1248": "300", "r_5000": "4"}
    # (las fotos se guardan aunque la confirmación no pase: el primer intento va sin el conduce)
    r = confirmar(rid, dict(base_campos, v_1248="5", vm_1248="otro"), con_conduce=False)
    debe("escriba+la+nota" in loc(r) and "conduce+firmado" in loc(r) and rec.rec(rid)["estado"] != "Recibida",
         "«Otro» sin nota y algo vuelve sin la foto del conduce firmado: no confirma y dice las dos cosas")
    tg.llamadas.clear()
    r = confirmar(rid, dict(base_campos, v_1652="10", vm_1652="averia_transporte", v_1248="5", vm_1248="otro", vn_1248="tapas sueltas"))
    r2 = rec.rec(rid)
    lm = por_m(r2["lineas"])
    debe(r2["estado"] == "Recibida" and "DEV-101-000006" in loc(r), "confirmada; el mensaje dice el conduce DEV-101-000006 (%s)" % loc(r)[-120:])
    debe(lm["1652"]["recibido"] == 490 and lm["1652"]["averiado"] == 0 and lm["1652"]["devuelto"] == 10 and lm["1652"]["devuelto_motivo"] == "averia_transporte"
         and lm["1248"]["recibido"] == 295 and lm["1248"]["devuelto"] == 5 and lm["1248"]["devuelto_nota"] == "tapas sueltas"
         and lm["5000"]["recibido"] == 0 and lm["5000"]["devuelto"] == 4 and lm["5000"]["devuelto_motivo"] == "rechazo_compras",
         "lo que vuelve se restó: VASO 490 (los 10 averiados volvieron), BANDEJA 295, la CUCHARA rechazada 0; cada una con su motivo")
    e = rec.entrega(rid)
    debe(e["tipo"] == "incompleta" and e["faltantes"] == 2, "la entrega queda incompleta: lo devuelto es faltante (2 productos)")
    oc_rep = {o["orden_oc"]: o["recibido"] for l in r2["lineas"] for o in (l.get("ocs") or [])}
    debe(sorted(oc_rep.values()) == [295, 490], "lo recibido por OC es lo que se quedó (%s)" % oc_rep)
    recs = rec.recs_abiertas_servicio("101")
    mia = [x for x in recs if x["conteoId"] == rid][0]
    debe(sorted(l["recibido"] for l in mia["lineas"]) == [295, 490], "la reserva de la OC es lo que se quedó: los 10 y los 5 quedan libres para otro camión")
    docs = rec.documentos(rid)
    debe(len(docs) == 1 and docs[0]["folio"] == "DEV-101-000006" and docs[0]["nombre"] == "DEV-101-000006.pdf" and sorted(x["master_id"] for x in docs[0]["lineas"]) == ["1248", "1652", "5000"],
         "un conduce con folio, el archivo con su nombre y las tres líneas que vuelven (%s)" % [(x.get("folio"), x["nombre"], [y["master_id"] for y in x["lineas"]]) for x in docs])
    avisador.despachar()
    docs_tg = tg.documentos
    debe(len(docs_tg) == 2 and all(dd["nombre"] == "DEV-101-000006.pdf" for dd in docs_tg) and docs_tg[0]["caption"].startswith("<b>Conduce de devolución DEV-101-000006 · PLASTIFAR SA</b>")
         and "Avería en el transporte" in docs_tg[0]["caption"], "el PDF sale por Telegram a Pedro (encargado) y a Carla (Compras), con el folio y los motivos")
    copias = [x for x in rec.cambios_pendientes(500) if x.get("rec_id") == rid and x["tipo"] == "rec.llegada"]
    q = {l["master_id"]: l["recibido"] for l in copias[0]["datos"]["lineas"]}
    debe(len(copias) == 2 and q == {"1652": 490, "1248": 295, "5000": 0} and {l["master_id"]: l["averiado"] for l in copias[0]["datos"]["lineas"]}["1652"] == 0
         and copias[1]["datos"]["docs_extra"] == ["DEV-101-000006"] and copias[1]["datos"]["historial"]["documentos"].startswith("Conduce de devolución DEV-101-000006: ")
         and "VASO #7 ×10 (Avería en el transporte)" in copias[1]["datos"]["historial"]["documentos"] and "BANDEJA #1 ×5 (Otro: tapas sueltas)" in copias[1]["datos"]["historial"]["documentos"],
         "al WMS: Q y K con lo que se quedó, y una segunda copia con el folio en los documentos y en el historial de Logística (%d copias, Q %s, %s)" % (len(copias), q, (copias[-1]["datos"].get("docs_extra"), copias[-1]["datos"]["historial"]["documentos"][:90]) if copias else ""))
    html = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe('data-folio="DEV-101-000006"' in html and "DEV-101-000006 · 3 productos · PDF" in html and "data-crear-conduce" in html, "la ficha muestra el conduce por su folio, y a Pedro, «Crear conduce de devolución»")
    debe("data-crear-conduce" not in ca.get("/app/recepcion/" + rid).get_data(as_text=True) and ca.get("/app/recepcion/%s/devolucion" % rid).status_code == 403,
         "a Ana (equipo) no: ni el botón ni la pantalla")
    debe("data-crear-conduce" not in cc.get("/app/recepcion/" + rid).get_data(as_text=True), "ni a Carla (Compras)")

    print("\n4. Después de confirmar, en la ficha")
    html = cp.get("/app/recepcion/%s/devolucion" % rid).get_data(as_text=True)
    debe("¿Qué vuelve en el camión?" in html and "se quedaron 490" in html and 'name="v_1652"' in html, "la pantalla del conduce: lo que se quedó de cada producto")
    r = cp.post("/app/recepcion/%s/devolucion" % rid, data={"csrf": tokp})
    debe("Diga+qu" in loc(r), "sin nada que devolver, no se crea conduce")
    tg.llamadas.clear()
    r = cp.post("/app/recepcion/%s/devolucion" % rid, data={"csrf": tokp, "v_1652": "20", "vm_1652": "vencido"})
    lm = por_m(rec.rec(rid)["lineas"])
    docs = rec.documentos(rid)
    debe("DEV-101-000007" in loc(r) and lm["1652"]["recibido"] == 470 and lm["1652"]["devuelto"] == 30 and lm["1652"]["devuelto_motivo"] == "vencido" and docs[-1]["folio"] == "DEV-101-000007",
         "al estibar aparecen 20 vencidos: conduce DEV-101-000007; el VASO queda en 470 y lleva 30 devueltos")
    copias = [x for x in rec.cambios_pendientes(500) if x.get("rec_id") == rid and x["tipo"] == "rec.llegada"]
    debe(copias[-1]["datos"]["docs_extra"] == ["DEV-101-000007"] and {l["master_id"]: l["recibido"] for l in copias[-1]["datos"]["lineas"]}["1652"] == 470,
         "el WMS recibe Q corregida (470) con el folio nuevo")
    debe(sorted(l["recibido"] for l in [x for x in rec.recs_abiertas_servicio("101") if x["conteoId"] == rid][0]["lineas"]) == [295, 470], "y la reserva de la OC suelta lo devuelto")

    # Compras rechaza tarde: la REC ya está recibida y el camión sigue en el patio
    rid2, tid2 = nueva_rec("D-2", ["1652"], "5000")
    existencia_limpia(rid2, {"c_1652": "50", "c_5000": "0"})
    r = confirmar(rid2, {"r_1652": "500", "r_5000": "3"})
    debe(rec.rec(rid2)["estado"] == "Recibida" and not rec.documentos(rid2), "con el no esperado todavía sin decidir, se confirma sin conduce")
    ne2 = [l for l in rec.rec(rid2)["lineas"] if l["no_esperado"]][0]
    tg.llamadas.clear()
    r = cc.post("/app/linea/%s/autorizar" % ne2["linea_id"], data={"csrf": tokc, "decision": "rechazado"})
    ev = rav.eventos_abiertos(tipo="devolucion.pendiente", entidad_id=rid2)
    avisador.despachar()
    msgs = [x for m, x in tg.llamadas if m == "sendMessage" and "Devolver CUCHARA SOPERA de PLASTIFAR SA" in x["text"]]
    debe(len(ev) == 1 and not rec.documentos(rid2) and len(msgs) == 1 and msgs[0]["chat_id"] == 1007 and "Se+avis" in loc(r),
         "Compras rechaza tarde: no sale conduce; a Pedro (encargado) le llega «Devolver CUCHARA SOPERA de PLASTIFAR SA»")
    html = cp.get("/app/recepcion/" + rid2).get_data(as_text=True)
    debe("Compras rechazó CUCHARA SOPERA" in html and 'data-vuelve-forzada="5000"' in cp.get("/app/recepcion/%s/devolucion" % rid2).get_data(as_text=True),
         "la ficha lo pide y la pantalla trae la CUCHARA fija")
    r = cp.post("/app/recepcion/%s/devolucion" % rid2, data={"csrf": tokp})
    lm2 = por_m(rec.rec(rid2)["lineas"])
    debe(rec.documentos(rid2)[-1]["folio"] == "DEV-101-000008" and lm2["5000"]["recibido"] == 0 and lm2["5000"]["devuelto"] == 3 and not rav.eventos_abiertos(tipo="devolucion.pendiente", entidad_id=rid2),
         "Pedro crea el conduce DEV-101-000008 con la CUCHARA y el aviso «Devolver» se cierra")
    # 05/11: quien crea el conduce recibe su PDF para imprimirlo aunque su rol no esté en la regla (aquí, el ADMIN)
    cadm = app.test_client(); cadm.set_cookie("sesion_app", sesion("1"), path="/app"); tokadm = csrf_de(cadm)
    n_docs = len(tg.documentos)
    r = cadm.post("/app/recepcion/%s/devolucion" % rid2, data={"csrf": tokadm, "v_1652": "1", "vm_1652": "vencido"})
    avisador.despachar()
    nuevos = [d for d in tg.documentos[n_docs:] if d["nombre"] == "DEV-101-000009.pdf"]
    debe(rec.documentos(rid2)[-1]["folio"] == "DEV-101-000009" and sorted(int(d["chat_id"]) for d in nuevos) == [1001, 1007, 1020] and "DEV-101-000009" in loc(r),
         "el ADMIN crea el DEV-101-000009: el PDF le llega a él (lo imprime), a Pedro (encargado) y a Carla (Compras) (%s)" % sorted(int(d["chat_id"]) for d in nuevos))

    # con el camión fuera, o la entrada ya en el SIC, ya no
    cp.post("/app/turno/%s/salida" % tid2, data={"csrf": tokp})
    html = cp.get("/app/recepcion/%s/devolucion" % rid2).get_data(as_text=True)
    r = cp.post("/app/recepcion/%s/devolucion" % rid2, data={"csrf": tokp, "v_1652": "1", "vm_1652": "vencido"})
    debe("El camión ya salió" in html and "data-crear-conduce" not in cp.get("/app/recepcion/" + rid2).get_data(as_text=True) and "cami%C3%B3n+ya+sali" in loc(r),
         "el camión salió: ni botón ni conduce")
    with conectar(base) as con:
        con.ejecutar("UPDATE {r}.recepcion SET entrada_erp = 'ligada' WHERE rec_id = ?", (rid,))
    debe("La entrada ya está en el SIC" in cp.get("/app/recepcion/%s/devolucion" % rid).get_data(as_text=True), "la entrada ya está en el SIC: la devolución la coordina Compras")

print()
if fallas:
    print("BANCO DE LA DEVOLUCIÓN: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE LA DEVOLUCIÓN: todo en orden")
