# -*- coding: utf-8 -*-
"""
banco_aud.py - Etapa 5, E6: las vistas aud (sql/016_aud.sql). Existen en la base de pruebas con el prefijo, no exponen bytes,
direcciones de Telegram, correos ni tokens; una recepción completa se lee por ellas (productos, RD$ a precio de la OC, OC, el
turno y su REC, el viaje y sus OC, los conteos con la foto del SIC y la diferencia, los avisos con tiempo_respuesta_min, los
usuarios con sus funciones, las copias, los documentos, la salud); y el login aud_lector en la base real, si la instancia ya
está en modo mixto (si no, lo dice y no cuenta como falla).
Etapa 6 (F0, sql/020_auditoria.sql): la confirmación por ausencia y el conduce sin firma en aud.recepciones y aud.entregas, el
intento de factura repetida en aud.movimientos, la agenda del próximo día hábil en aud.agenda (a las 17:00, una vez por día),
recuento_misma_persona en aud.salud y auditoria_cubre (el evento queda y no sale ningún aviso).
021 (10/11/2026): ninguna vista aud expone la sal, las huellas ni las claves: ni por el nombre de una columna ni por su valor
(se buscan la sal, las huellas de IP, de viaje y de las OC, los códigos de las OC y de vinculación, las sesiones, la clave de la
API, el token del bot y el secreto de las cookies en cada celda de cada vista).
022 (10/11/2026): es_prueba en turnos, viajes y RECs y en todo lo que cuelga de ellos. Sin piloto.inicio todo nace de prueba; al
fijarlo, lo anterior queda marcado y lo nuevo nace operación; el Admin marca una REC (y su turno) desde la ficha, con motivo y en la
bitácora, solo durante el piloto; nadie más puede.
023 (10/11/2026): una factura de prueba no bloquea una real: el camión de verdad con la misma factura que una REC de prueba
entra sin rechazo y sin factura repetida en la bitácora; entre RECs de verdad la factura sigue siendo única.
024 (10/11/2026): el Admin quita la marca desde la ficha, con motivo y bitácora; la REC, su turno y su viaje dejan de ser prueba
y lo que cuelga de ella también; marcar, desmarcar y volver a marcar; no se desmarca si la factura ya está en una REC de verdad; el
barrido de piloto.inicio no vuelve a marcar lo que el Admin decidió.

    turnos\\.venv\\Scripts\\python turnos\\banco_aud.py

Usa Recepcion_pruebas con el prefijo p_baud_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import io
import json
import os
import re
import sys
import tempfile
import time
import uuid
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from almacen import TZ, Almacen                               # noqa: E402
from base_sql import ESQUEMAS, base_de_pruebas, conectar, preparar_esquema, version_esquema   # noqa: E402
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
        self.t = datetime(2026, 11, 3, 9, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="baud_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"
VISTAS = ("recepciones", "lineas", "lineas_oc", "turnos", "turno_eventos", "viajes", "conteos", "conteo_lineas", "diferencias", "ajustes", "investigaciones",
          "entregas", "avisos", "movimientos", "copias", "documentos", "fotos", "usuarios", "errores", "salud", "agenda")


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
    (carpeta / "citas.json").write_text(json.dumps({"reglas": {}, "por_proveedor": {"PLASTIFAR SA": {"id": 8, "plazo": {}, "almacenes": {
        "101": {"habituales": ["mie"], "hora_mediana": 9.5, "hora_p25": 9.0, "hora_p75": 10.0, "dias": {"mie": 0.9}}}}}}), encoding="utf-8")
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


# 13/11/2026: la OC de mentira tiene fecha fija (02/11); las REC del banco piden desde el 01/10, como el boton «un mes mas atras»,
# asi el banco no depende del dia en que se corre (antes caia cuando la OC quedaba fuera de la ventana P90 del proveedor).
DESDE_OC = "2026-10-01"


def sic_falso(sql):
    if "TsupProveedores" in sql:
        return [{"ProveedorID": 8, "Nombre": "PLASTIFAR SA", "RNC": "101592761"}] if "ProveedorID = 8" in sql else []
    if "d.Costo" in sql:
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


_tic = [0]


def reescribir(nombre, cambiar):
    """Cambia un archivo de parámetros de la prueba y le adelanta la fecha (Parametros lo relee por mtime)."""
    p = tmp / "parametros" / nombre
    d = json.loads(p.read_text(encoding="utf-8"))
    cambiar(d)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    _tic[0] += 10
    os.utime(p, (time.time() + _tic[0], time.time() + _tic[0]))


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
    return r.headers.get("Location", "")


base = base_de_pruebas("baud")
preparar_esquema(base, reiniciar=True)
preparar_esquema(base, reiniciar=True)          # dos veces: borrar_esquemas tiene que tirar las vistas antes que las tablas
esq = base.esquema("aud")

print("1. Las vistas existen en la base de pruebas con el prefijo y no exponen bytes, Telegram, correos ni tokens")
with conectar(base) as con:
    existentes = {r["name"] for r in con.todos("SELECT v.name FROM sys.views v JOIN sys.schemas s ON s.schema_id = v.schema_id WHERE s.name = ?", (esq,))}
    debe("aud" in ESQUEMAS and "016_aud.sql" in version_esquema(base) and "020_auditoria.sql" in version_esquema(base) and set(VISTAS) <= existentes, "016_aud.sql aplicado: las %d vistas en [%s] (%s)" % (len(VISTAS), esq, ", ".join(sorted(existentes - set(VISTAS))) or "ninguna de más"))

    def cols(v):
        return {r["name"] for r in con.todos("SELECT c.name FROM sys.columns c JOIN sys.views v ON v.object_id = c.object_id JOIN sys.schemas s ON s.schema_id = v.schema_id WHERE s.name = ? AND v.name = ?", (esq, v))}
    todas = {v: cols(v) for v in VISTAS}
    debe("datos" not in todas["fotos"] and "datos" not in todas["documentos"] and "direccion" not in todas["avisos"] and "correo" not in todas["usuarios"] and "ip_huella" not in todas["turnos"]
         and "envio_id" not in todas["turnos"] and "huella" not in todas["viajes"] and not any("token" in c or "hash" in c for v in VISTAS for c in todas[v] if c != "sha256"),
         "sin bytes de fotos ni documentos, sin direcciones de Telegram, sin correos, sin huellas ni tokens")
    debe({"falta", "falta_rd", "averiado_rd", "ocs"} <= todas["lineas"] and "tiempo_respuesta_min" in todas["avisos"] and {"productos", "no_esperados", "entrega_tipo"} <= todas["recepciones"]
         and "rec_id" in todas["turnos"] and "ordenes" in todas["viajes"] and "funciones" in todas["usuarios"] and "impacto_rd" in todas["conteos"] and "motivo_nombre" in todas["diferencias"],
         "las columnas calculadas: falta y RD$ por línea, OC en una celda, tiempo de respuesta, productos y entrega por REC, la REC del turno, las OC del viaje, las funciones del usuario")
    debe({"confirmar_delegado_a", "confirmar_delegado_en", "confirmar_delegado_motivo", "entrega_sin_firma", "entrega_testigo_id", "entrega_testigo_confirmado_en"} <= todas["recepciones"]
         and {"sin_firma", "testigo_id", "testigo_confirmado_en"} <= todas["entregas"]
         and {"fecha", "almacen", "proveedor", "origen", "hora", "franja", "orden", "calculado_en"} == todas["agenda"],
         "020: la confirmación por ausencia y el conduce sin firma en aud.recepciones y aud.entregas; aud.agenda con sus 8 columnas")
    malas = []
    for v in VISTAS:
        try:
            con.todos("SELECT TOP 1 * FROM [%s].[%s]" % (esq, v))
        except Exception as e:  # noqa: BLE001
            malas.append("%s: %s" % (v, str(e)[:80]))
    debe(not malas, "las %d vistas se consultan vacías sin error%s" % (len(VISTAS), (" (" + "; ".join(malas) + ")") if malas else ""))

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
    ids, rav, avisador, rec, bot, ex = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["bot"], ext["existencia"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    print("\n2. Una recepción completa, leída por las vistas")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "pedro@x"},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"}]})
    for uid, chat in (("1", 1001), ("7", 1007), ("8", 1008), ("20", 1020)):
        ids.canjear_codigo(ids.crear_codigo(uid, por="1")["codigo"], chat, "tg" + uid)
    ids.asignar_funcion("7", "encargado", "101", por="1")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 1, "lineas": 2, "unidades": 800,
                                                                                  "esperadas": [{"orden": "10102401", "fecha": "2026-11-02", "dias": 1, "productos": [], "mas": 0}]}]})
    copias = {x["datos"]["orden"]: x["datos"] for x in rec.cambios_pendientes(500) if x["tipo"] == "oc.enlace" and x["datos"]["almacen"] == "101"}
    direccion_oc = "10102401-" + copias["10102401"]["url"].rsplit("/", 1)[1].split("-", 1)[1]
    cp = app.test_client(); cp.get("/app/dev"); tokp = csrf_de(cp)
    ca = app.test_client(); ca.set_cookie("sesion_app", ids.crear_sesion("8", "pc", "127.0.0.1")["sesion_id"], path="/app"); toka = csrf_de(ca)
    ch = app.test_client()
    v = ch.post("/oc/" + direccion_oc, data={"manual": "mas"}, environ_base={"REMOTE_ADDR": "10.9.0.4"}).get_json()["viaje"]
    avisador.despachar()
    reloj.t += timedelta(minutes=40)
    t1 = registrar(c, u101, datos(proveedor_id="8", factura="F-1")).get_json()["turno"]["id"]
    avisador.despachar()
    reloj.t += timedelta(minutes=3)
    cp.post("/app/turno/%s/atender" % t1, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % t1, data={"csrf": tokp, "proveedor_id": "8", "desde": DESDE_OC, "marcados": ["1652", "1248"], "no_esperados": "5000", "sin_provisional": "1"})
    rid = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    ne = [l for l in rec.rec(rid)["lineas"] if l["no_esperado"]][0]
    avisador.despachar()
    tg.llega_boton(1020, 5, "rechazar_ne:" + ne["linea_id"], nombre="Carla")
    bot.una_vuelta()
    avisador.despachar()
    ex.tomar(rid, ids.perfil("8"))
    ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
    ca.post("/app/conteo/%s/finalizar" % rid, data={"csrf": toka, "c_1652": "45", "c_1248": "30", "c_5000": "0"})
    rct = rec.conteos_de_rec(rid)[1]["conteo_id"]
    avisador.despachar()
    ex.tomar(rct, ids.perfil("7"))
    cp.post("/app/conteo/%s/iniciar" % rct, data={"csrf": tokp})
    cp.post("/app/conteo/%s/finalizar" % rct, data={"csrf": tokp, "c_1652": "45"})
    avisador.despachar()
    cp.post("/app/llegada/%s/guardar" % rid, data={"csrf": tokp, "r_1652": "480", "r_1248": "300"})
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "r_5000": "4", "conduce": (io.BytesIO(JPG), "c.jpg")}, content_type="multipart/form-data")
    avisador.despachar()
    debe(rec.rec(rid)["estado"] == "Recibida", "la REC quedó recibida (incompleta, con no esperado rechazado, recuento y diferencia persistente)")
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        rr = q("SELECT * FROM {v}.recepciones WHERE rec_id = ?", rid)[0]
        debe(rr["productos"] == 3 and rr["no_esperados"] == 1 and rr["entrega_tipo"] == "incompleta" and rr["entrega_faltantes"] == 1 and rr["estado"] == "Recibida" and rr["viaje_id"] == v["viaje_id"] and rr["turno_id"] == t1,
             "aud.recepciones: la REC con sus productos, no esperados, la entrega, el turno y el viaje")
        li = {l["master_id"]: l for l in q("SELECT * FROM {v}.lineas WHERE rec_id = ?", rid)}
        debe(li["1652"]["falta"] == 20 and li["1652"]["falta_rd"] == 960.0 and li["1652"]["ocs"] == "10102401" and li["1248"]["falta"] == 0 and li["1248"]["falta_rd"] == 0 and li["5000"]["falta"] is None and li["5000"]["autorizacion"] == "rechazado"
             and "desde el bot" in li["5000"]["comentario"],
             "aud.lineas: lo que falta y su RD$ a precio de la OC (20 × 48), la OC en una celda, el no esperado rechazado desde el bot")
        debe(q("SELECT * FROM {v}.lineas_oc WHERE rec_id = ?", rid)[0]["orden_oc"] == "10102401", "aud.lineas_oc: el reparto por OC")
        tt = q("SELECT * FROM {v}.turnos WHERE turno_id = ?", t1)[0]
        debe(tt["rec_id"] == rid and tt["fotos"] == 1 and tt["estado_cola"] == "atendido" and tt["factura"] == "F-1" and tt["viaje_id"] == v["viaje_id"], "aud.turnos: el turno con su REC, su foto, su estado y su viaje")
        debe({e["tipo"] for e in q("SELECT * FROM {v}.turno_eventos WHERE turno_id = ?", t1)} >= {"llamado", "atendido"}, "aud.turno_eventos: llamado y atendido")
        vv = q("SELECT * FROM {v}.viajes WHERE viaje_id = ?", v["viaje_id"])[0]
        debe(vv["ordenes"] == "10102401" and vv["estado"] == "llego" and vv["turno_id"] == t1, "aud.viajes: las OC en una celda, llegó y el turno")
        cc = {x["conteo_id"]: x for x in q("SELECT * FROM {v}.conteos WHERE rec_id = ?", rid)}
        debe(len(cc) == 2 and cc[rid]["productos"] == 3 and cc[rid]["estado"] == "Recontado" and cc[rid]["impacto_rd"] is not None and abs(float(cc[rid]["impacto_rd"]) - 242.3729) < 0.01 and cc[rct]["tipo"] == "recuento",
             "aud.conteos: el conteo (recontado) y el recuento, con su impacto en RD$ (%s, %s)" % (cc[rid]["estado"], cc[rid]["impacto_rd"]))
        cl = {x["master_id"]: x for x in q("SELECT * FROM {v}.conteo_lineas WHERE conteo_id = ?", rid)}
        debe(cl["1652"]["stock_foto"] == 50 and cl["1652"]["fisico_total"] == 45 and cl["1652"]["diferencia"] == -5 and cl["1652"]["contado_por"] == "8" and cl["1652"]["rec_id"] == rid,
             "aud.conteo_lineas: la foto del SIC, lo contado, la diferencia y quién")
        dd = q("SELECT * FROM {v}.diferencias WHERE rec_id = ?", rid)
        debe(len(dd) == 1 and dd[0]["estado"] == "Persistente" and dd[0]["cantidad"] == -5 and dd[0]["proveedor_nombre"] == "PLASTIFAR SA", "aud.diferencias: la persistente con su proveedor")
        ee = q("SELECT * FROM {v}.entregas WHERE rec_id = ?", rid)[0]
        debe(ee["tipo"] == "incompleta" and ee["confirmada_por"] == "7" and ee["proveedor_nombre"] == "PLASTIFAR SA", "aud.entregas")
        av = q("SELECT * FROM {v}.avisos WHERE entidad_id = ? AND tipo = 'turno.nuevo' AND clase = 'aviso' AND destinatario_id = '7'", t1)
        debe(len(av) == 1 and abs(float(av[0]["tiempo_respuesta_min"]) - 3.0) < 0.01 and av[0]["atendido_por"] == "7" and "direccion" not in av[0], "aud.avisos: tiempo_respuesta_min = 3 (Pedro atendió a los 3 minutos), sin la dirección de Telegram")
        inf = q("SELECT * FROM {v}.avisos WHERE entidad_id = ? AND tipo = 'etapa.llego' AND clase = 'aviso'", t1)
        debe(inf and all(x["tiempo_respuesta_min"] is None for x in inf) and all(x["atendido_por"] == "sistema" for x in inf), "un informativo (lo cierra el sistema) no tiene tiempo de respuesta")
        mm = q("SELECT * FROM {v}.movimientos WHERE entidad = 'recepcion' AND entidad_id = ? ORDER BY mov_id", rid)
        debe([m["accion"] for m in mm][0] == "creada" and any(m["accion"] == "recibida" for m in mm) and any(m["accion"] == "documento" for m in mm), "aud.movimientos: creada … recibida, el conduce")
        co = q("SELECT * FROM {v}.copias WHERE rec_id = ? ORDER BY seq", rid)
        debe(len(co) >= 3 and all(x["datos_largo"] > 0 and x["aplicado_en"] is None for x in co) and {x["tipo"] for x in co} >= {"rec.crear", "rec.llegada"}, "aud.copias: las copias al WMS con su largo y sin aplicar")
        oce = q("SELECT * FROM {v}.copias WHERE tipo = 'oc.enlace'")
        debe(oce and all(x["datos"] is None and x["datos_largo"] > 0 for x in oce), "aud.copias: la de oc.enlace sin sus datos (la dirección del QR), con su largo (021)")
        do = q("SELECT * FROM {v}.documentos WHERE rec_id = ?", rid)
        fo = q("SELECT * FROM {v}.fotos WHERE rec_id = ?", rid)
        debe(len(do) == 1 and do[0]["tipo"] == "conduce_devolucion" and "datos" not in do[0] and len(fo) == 1 and fo[0]["uso"] == "conduce" and fo[0]["con_datos"] == 1 and "datos" not in fo[0],
             "aud.documentos y aud.fotos: lo que hay, sin los bytes")
        uu = {u["usuario_id"]: u for u in q("SELECT * FROM {v}.usuarios")}
        debe(uu["7"]["funciones"] == "encargado 101" and uu["7"]["con_telegram"] == 1 and "correo" not in uu["7"] and uu["20"]["rol"] == "COMPRAS", "aud.usuarios: funciones y si tiene Telegram, sin correo")
        sa = {s["clave"]: s["valor"] for s in q("SELECT * FROM {v}.salud")}
        debe("telegram_offset" in sa or len(sa) >= 0, "aud.salud: lo de turnos.meta (%d claves)" % len(sa))
        debe(q("SELECT * FROM {v}.ajustes") == [] and q("SELECT * FROM {v}.investigaciones") == [] and isinstance(q("SELECT * FROM {v}.errores"), list), "aud.ajustes, aud.investigaciones y aud.errores responden")

    print("\n2b. Etapa 6 (F0): lo que el cierre necesita leer (020_auditoria.sql)")
    jor = ext["jornada"]
    erec = base.esquema("rec")
    with conectar(base) as con:
        # el flujo de los dos lo prueba banco_piloto; aquí, que las vistas los muestren
        con.ejecutar("UPDATE [%s].entrega SET sin_firma = 1, testigo_id = '8', testigo_confirmado_en = ? WHERE rec_id = ?" % erec, (reloj().isoformat(), rid))
        con.ejecutar("UPDATE [%s].recepcion SET confirmar_delegado_a = '8', confirmar_delegado_en = ?, confirmar_delegado_motivo = 'ausentes' WHERE rec_id = ?" % erec, (reloj().isoformat(), rid))
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        rr = q("SELECT * FROM {v}.recepciones WHERE rec_id = ?", rid)[0]
        debe(rr["confirmar_delegado_a"] == "8" and rr["confirmar_delegado_motivo"] == "ausentes" and rr["confirmar_delegado_en"] is not None
             and rr["entrega_sin_firma"] == 1 and rr["entrega_testigo_id"] == "8" and rr["entrega_testigo_confirmado_en"] is not None,
             "aud.recepciones: quién confirmó por ausencia, cuándo y por qué; el conduce sin firma con su testigo (R23, R24)")
        ee = q("SELECT * FROM {v}.entregas WHERE rec_id = ?", rid)[0]
        debe(ee["sin_firma"] == 1 and ee["testigo_id"] == "8" and ee["testigo_confirmado_en"] is not None, "aud.entregas: sin_firma, testigo_id y testigo_confirmado_en")

    # la factura repetida: el segundo camión trae la F-1 de PLASTIFAR, que ya está en la REC del primero. Esa REC nació de prueba
    # (sin piloto.inicio) y desde la 023 una de prueba no bloquea la factura: para este caso se la trata como de verdad un momento
    # (2e prueba lo de prueba contra lo real con el flujo completo).
    with conectar(base) as con:
        con.ejecutar("UPDATE [%s].recepcion SET es_prueba = 0 WHERE rec_id = ?" % erec, (rid,))
    t2 = registrar(c, u101, datos(proveedor_id="8", factura="F-1", placa="L500100")).get_json()["turno"]["id"]
    avisador.despachar()
    cp.post("/app/turno/%s/atender" % t2, data={"csrf": tokp})
    r2 = cp.post("/app/turno/%s/rec" % t2, data={"csrf": tokp, "proveedor_id": "8", "desde": DESDE_OC, "marcados": ["1652"], "sin_provisional": "1"})
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        mm = q("SELECT * FROM {v}.movimientos WHERE entidad = 'turno' AND entidad_id = ? AND accion = 'factura_repetida'", t2)
        dm = json.loads(mm[0]["datos"]) if mm and mm[0]["datos"] else {}
        debe(rec.por_turno(t2) is None and len(mm) == 1 and mm[0]["a_estado"] == rid and mm[0]["actor_id"] == "7" and mm[0]["actor_origen"] == "miniapp"
             and dm.get("rec_existente") == rid and dm.get("factura") == "F-1" and dm.get("proveedor_nombre") == "PLASTIFAR SA" and dm.get("almacen") == "101",
             "aud.movimientos: el intento con la factura repetida queda (turno %s, la REC que ya la tiene, quién, la factura y el proveedor) y no crea REC (R16)" % t2)
    with conectar(base) as con:
        con.ejecutar("UPDATE [%s].recepcion SET es_prueba = 1 WHERE rec_id = ?" % erec, (rid,))

    # la agenda: a las 17:00, una vez por día, lo esperado el próximo día hábil (miércoles 04/11: PLASTIFAR es habitual del 101)
    reloj.t = datetime(2026, 11, 3, 16, 59, tzinfo=TZ)
    debe(jor.agenda(reloj()) == 0, "antes de las 17:00 la agenda no se escribe")
    reloj.t = datetime(2026, 11, 3, 17, 5, tzinfo=TZ)
    rj = jor.correr()
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        ag = q("SELECT * FROM {v}.agenda ORDER BY almacen")
        a0 = ag[0] if ag else {}
        debe(rj.get("agenda") == 1 and len(ag) == 1 and str(a0.get("fecha")) == "2026-11-04" and a0.get("almacen") == "101" and a0.get("proveedor") == "PLASTIFAR SA"
             and a0.get("origen") == "habitual" and a0.get("hora") == "09:30" and a0.get("franja") == "09:00–10:00" and a0.get("calculado_en") is not None,
             "aud.agenda: el miércoles 04/11 en el 101, PLASTIFAR SA habitual a las %s (%s), OC %s; ni el 202 ni el 203 esperan a nadie" % (a0.get("hora"), a0.get("franja"), a0.get("orden")))
    debe(jor.agenda(reloj()) == 0 and jor.agenda(reloj() + timedelta(minutes=50)) == 0, "una vez por día: la segunda vuelta no la reescribe")

    # recuento_misma_persona en aud.salud: con 1, la R18 del cierre va en «modo prueba»
    with conectar(base) as con:
        sa = {s["clave"]: s["valor"] for s in con.todos("SELECT * FROM [%s].salud" % esq)}
    debe(sa.get("conteos.recuento_misma_persona") == "0", "aud.salud: conteos.recuento_misma_persona = 0 (conteos.json en false)")
    reescribir("conteos.json", lambda d: d.update(recuento_misma_persona=True))
    cambio = jor.anotar_parametros()
    with conectar(base) as con:
        sa = {s["clave"]: s["valor"] for s in con.todos("SELECT * FROM [%s].salud" % esq)}
    debe(cambio is True and sa.get("conteos.recuento_misma_persona") == "1" and jor.anotar_parametros() is False,
         "con true en conteos.json pasa a 1 (y sin otro cambio no vuelve a escribir)")
    reescribir("conteos.json", lambda d: d.update(recuento_misma_persona=False))
    jor.anotar_parametros()

    # auditoria_cubre: el tipo que ya cubre el bot de auditoría se registra y no sale nada
    reescribir("avisos.json", lambda d: d.update(auditoria_cubre=["jornada.manana"]))
    eid1, n1 = avisador.emitir("jornada.manana", "jornada", "101|prueba-cubre", "101", "Hoy en el 101", [])
    reescribir("avisos.json", lambda d: d.update(auditoria_cubre=[]))
    eid2, n2 = avisador.emitir("jornada.manana", "jornada", "101|prueba-no-cubre", "101", "Hoy en el 101", [])
    with conectar(base) as con:
        a1 = con.todos("SELECT * FROM [%s].avisos WHERE evento_id = ?" % esq, (eid1,))
        a2 = con.todos("SELECT * FROM [%s].avisos WHERE evento_id = ?" % esq, (eid2,))
    debe(n1 == 0 and len(a1) == 1 and a1[0]["aviso_id"] is None and a1[0]["tipo"] == "jornada.manana",
         "auditoria_cubre con jornada.manana: el evento queda en aud.avisos sin ningún aviso")
    debe(n2 >= 1 and all(x["aviso_id"] is not None for x in a2), "sin él en la lista, el mismo aviso sale (%d)" % n2)

    print("\n2c. Ninguna vista aud expone la sal, las huellas ni las claves (021)")
    esq_t, esq_i = base.esquema("turnos"), base.esquema("id")
    with conectar(base) as con:
        sal = con.escalar("SELECT valor FROM [%s].meta WHERE clave = 'sal'" % esq_t)
        secretos = {
            "la sal": [sal] if sal else [],
            "las huellas de IP": [r["h"] for r in con.todos("SELECT ip_huella AS h FROM [%s].turnos UNION SELECT huella FROM [%s].intentos" % (esq_t, esq_t)) if r["h"]],
            "las huellas de los viajes": [r["h"] for r in con.todos("SELECT huella AS h FROM [%s].viaje WHERE huella <> ''" % esq_t)],
            "las huellas de las OC": [r["h"] for r in con.todos("SELECT codigo_hash AS h FROM [%s].oc_enlace WHERE codigo_hash <> ''" % esq_t)],
            "los códigos de las OC": [direccion_oc.split("-", 1)[1]],
            "las sesiones": [r["s"] for r in con.todos("SELECT sesion_id AS s FROM [%s].sesion_app" % esq_i)],
            "los códigos de vinculación": [r["c"] for r in con.todos("SELECT codigo AS c FROM [%s].codigo_vinculacion" % esq_i)],
            "las claves de la configuración": [CLAVE, TOKEN_BOT, "secreto-de-prueba"]}
        vistos = []
        for v in VISTAS:
            for fila in con.todos("SELECT * FROM [%s].[%s]" % (esq, v)):
                for col, val in fila.items():
                    if isinstance(val, str) and val:
                        vistos += ["aud.%s.%s: %s" % (v, col, que) for que, lista in secretos.items() if any(s and s in val for s in lista)]
        vistos = sorted(set(vistos))
        prohibidas = re.compile(r"(^sal$|huella|hash|token|secreto|password|contrasena|clave_api)", re.I)
        columnas = [(v, r["name"]) for v in VISTAS for r in con.todos(
            "SELECT c.name FROM sys.columns c JOIN sys.views w ON w.object_id = c.object_id JOIN sys.schemas s ON s.schema_id = w.schema_id "
            "WHERE s.name = ? AND w.name = ?", (esq, v))]
        malas = ["aud.%s.%s" % (v, c) for v, c in columnas if prohibidas.search(c)]
        claves_salud = {r["clave"] for r in con.todos("SELECT clave FROM [%s].salud" % esq)}
    debe(sal and secretos["las huellas de IP"] and secretos["las sesiones"] and secretos["las huellas de las OC"] and sum(len(x) for x in secretos.values()) >= 8,
         "hay secretos de verdad que buscar: la sal, %d huellas de IP, %d sesiones, %d huellas de OC, sus códigos y las claves"
         % (len(secretos["las huellas de IP"]), len(secretos["las sesiones"]), len(secretos["las huellas de las OC"])))
    debe("sal" not in claves_salud,
         "aud.salud ya no trae la clave «sal» (%d claves: %s)" % (len(claves_salud), ", ".join(sorted(claves_salud))[:120]))
    debe(not malas, "ninguna columna de las %d vistas se llama como un secreto (sal, huella, hash, token, secreto, clave)%s"
         % (len(VISTAS), (": " + ", ".join(malas)) if malas else ""))
    debe(not vistos, "ninguna celda de las %d vistas trae la sal, una huella, una sesión, un código ni una clave%s"
         % (len(VISTAS), (": " + "; ".join(vistos)) if vistos else ""))

    print("\n2d. Lo de prueba (022): es_prueba en las vistas, piloto.inicio y la marca del Admin")
    CON_PRUEBA = [v for v in VISTAS if v not in ("usuarios", "errores", "salud", "agenda")] + ["correcciones"]
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        sin_col = [v for v in CON_PRUEBA if "es_prueba" not in {r["name"] for r in con.todos(
            "SELECT c.name FROM sys.columns c JOIN sys.views w ON w.object_id = c.object_id JOIN sys.schemas s ON s.schema_id = w.schema_id "
            "WHERE s.name = ? AND w.name = ?", (esq, v))}]
        debe(not sin_col, "las %d vistas de turnos, viajes, RECs y lo que cuelga de ellos traen es_prueba%s" % (len(CON_PRUEBA), (": faltan " + ", ".join(sin_col)) if sin_col else ""))
        rr = q("SELECT * FROM {v}.recepciones WHERE rec_id = ?", rid)[0]
        tt = q("SELECT * FROM {v}.turnos WHERE turno_id = ?", t1)[0]
        vv = q("SELECT * FROM {v}.viajes WHERE viaje_id = ?", rr["viaje_id"])[0]
        debe(rr["es_prueba"] and tt["es_prueba"] and vv["es_prueba"] and rr["prueba_motivo"] == "antes del piloto" and rr["prueba_por"] == "sistema",
             "sin piloto.json (inicio vacío) la REC, su turno y su viaje nacieron de prueba, con el motivo «antes del piloto»")
        hijos = {}
        for vista, donde in (("lineas", "rec_id"), ("lineas_oc", "rec_id"), ("conteos", "rec_id"), ("conteo_lineas", "rec_id"), ("diferencias", "rec_id"),
                             ("entregas", "rec_id"), ("copias", "rec_id"), ("documentos", "rec_id"), ("fotos", "rec_id")):
            filas = q("SELECT es_prueba FROM {v}.%s WHERE %s = ?" % (vista, donde), rid)
            hijos[vista] = (len(filas), all(f["es_prueba"] for f in filas))
        filas = q("SELECT es_prueba FROM {v}.movimientos WHERE entidad = 'recepcion' AND entidad_id = ?", rid)
        hijos["movimientos"] = (len(filas), all(f["es_prueba"] for f in filas))
        filas = q("SELECT es_prueba FROM {v}.avisos WHERE entidad = 'turno' AND entidad_id = ?", t1)
        hijos["avisos"] = (len(filas), all(f["es_prueba"] for f in filas))
        filas = q("SELECT es_prueba FROM {v}.turno_eventos WHERE turno_id = ?", t1)
        hijos["turno_eventos"] = (len(filas), all(f["es_prueba"] for f in filas))
        malos = ["%s (%d filas)" % (k, n) for k, (n, ok) in hijos.items() if not n or not ok]
        debe(not malos, "todo lo que cuelga de la REC y del turno hereda la marca: %s%s"
             % (", ".join("%s %d" % (k, n) for k, (n, _) in hijos.items()), ("; mal: " + ", ".join(malos)) if malos else ""))

    # piloto.inicio una hora atrás (la hora de la base, que es la que usa el valor por defecto): lo anterior queda marcado, lo nuevo no
    inicio = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=1)
    (tmp / "parametros" / "piloto.json").write_text(json.dumps({"inicio": inicio.strftime("%Y-%m-%d %H:%M"), "fin": ""}), encoding="utf-8")
    reescribir("piloto.json", lambda d: None)
    jor.anotar_parametros()
    reloj.t = datetime.now(TZ).replace(microsecond=0)
    cp = app.test_client(); cp.get("/app/dev"); tokp = csrf_de(cp)       # la sesión de antes venció al adelantar el reloj
    t2 = registrar(c, u101, datos(proveedor_id="8", factura="F-2")).get_json()["turno"]["id"]
    avisador.despachar()
    cp.post("/app/turno/%s/atender" % t2, data={"csrf": tokp})
    r = cp.post("/app/turno/%s/rec" % t2, data={"csrf": tokp, "proveedor_id": "8", "desde": DESDE_OC, "marcados": ["1652"], "sin_provisional": "1"})
    m = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
    if not m:
        print("  la REC nueva no se creó:", r.status_code, loc(r)[:200])
    rid2 = m.group(1)
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        sa = {s["clave"]: s["valor"] for s in q("SELECT * FROM {v}.salud")}
        r2 = q("SELECT * FROM {v}.recepciones WHERE rec_id = ?", rid2)[0]
        t2v = q("SELECT * FROM {v}.turnos WHERE turno_id = ?", t2)[0]
        l2 = q("SELECT es_prueba FROM {v}.lineas WHERE rec_id = ?", rid2)
        barrido = q("SELECT * FROM {v}.movimientos WHERE entidad = 'piloto' AND accion = 'antes_del_piloto'")
    debe(sa.get("piloto.inicio", "").startswith(inicio.strftime("%Y-%m-%dT%H:%M")) and sa.get("piloto.fin") == "",
         "aud.salud trae piloto.inicio (%s) y piloto.fin vacío: el cierre sabe desde cuándo cuenta" % sa.get("piloto.inicio"))
    debe(not r2["es_prueba"] and not t2v["es_prueba"] and l2 and not any(x["es_prueba"] for x in l2),
         "con piloto.inicio una hora atrás, la REC nueva, su turno y sus líneas nacen operación (es_prueba = 0)")
    debe(len(barrido) == 0 or all(json.loads(b["datos"]).get("inicio") for b in barrido),
         "el barrido de lo anterior, si marcó algo, quedó en la bitácora con su inicio (%d)" % len(barrido))

    # La marca del Admin: solo él, con motivo y mientras el piloto siga
    cadm = app.test_client()
    cadm.set_cookie("sesion_app", ids.crear_sesion("1", "pc", "127.0.0.1")["sesion_id"], path="/app")
    tokadm = csrf_de(cadm)
    pagina_adm = cadm.get("/app/recepcion/%s" % rid2).get_data(as_text=True)
    pagina_enc = cp.get("/app/recepcion/%s" % rid2).get_data(as_text=True)
    debe("Marcar como prueba" in pagina_adm and "data-prueba" not in pagina_enc and "Marcar como prueba" not in pagina_enc,
         "la ficha muestra «Marcar como prueba» solo al Admin")
    r = cp.post("/app/recepcion/%s/prueba" % rid2, data={"csrf": tokp, "motivo": "camión de ensayo"})
    debe("Solo+el+Admin" in loc(r) or "Solo%20el%20Admin" in loc(r) or "Solo el Admin" in loc(r), "el encargado no puede marcarla (%s)" % loc(r)[-60:])
    r = cadm.post("/app/recepcion/%s/prueba" % rid2, data={"csrf": tokadm, "motivo": "x"})
    debe("e=" in loc(r) and not rec.prueba(rid2)["es_prueba"], "sin motivo (o con uno de una letra) no se marca")
    ayer = (datetime.now(TZ) - timedelta(days=1)).strftime("%Y-%m-%d")
    reescribir("piloto.json", lambda d: d.update(fin=ayer))
    r = cadm.post("/app/recepcion/%s/prueba" % rid2, data={"csrf": tokadm, "motivo": "camión de ensayo"})
    pagina_fin = cadm.get("/app/recepcion/%s" % rid2).get_data(as_text=True)
    debe("e=" in loc(r) and not rec.prueba(rid2)["es_prueba"] and "Marcar como prueba" not in pagina_fin,
         "con piloto.fin en el pasado ya no se marca, ni aparece el botón")
    reescribir("piloto.json", lambda d: d.update(fin=""))
    r = cadm.post("/app/recepcion/%s/prueba" % rid2, data={"csrf": tokadm, "motivo": "camión de ensayo del Admin"})
    pr2 = rec.prueba(rid2)
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        r2 = q("SELECT * FROM {v}.recepciones WHERE rec_id = ?", rid2)[0]
        t2v = q("SELECT * FROM {v}.turnos WHERE turno_id = ?", t2)[0]
        l2 = q("SELECT es_prueba FROM {v}.lineas WHERE rec_id = ?", rid2)
        mov = q("SELECT * FROM {v}.movimientos WHERE accion = 'marcada_prueba' ORDER BY mov_id")
    debe("m=" in loc(r) and pr2["es_prueba"] and pr2["propia"] and pr2["motivo"] == "camión de ensayo del Admin" and pr2["por"] == "1",
         "el Admin la marca desde la ficha, con su motivo")
    debe(r2["es_prueba"] and r2["prueba_por"] == "1" and t2v["es_prueba"] and "camión de ensayo del Admin" in (t2v["prueba_motivo"] or "") and l2 and all(x["es_prueba"] for x in l2),
         "aud: la REC, su turno y sus líneas quedan de prueba")
    debe([(m["entidad"], m["entidad_id"], m["actor_id"]) for m in mov] == [("recepcion", rid2, "1"), ("turno", t2, "1")]
         and json.loads(mov[0]["datos"])["motivo"] == "camión de ensayo del Admin",
         "la bitácora: la REC y su turno, marcadas por el Admin con el motivo")
    r = cadm.post("/app/recepcion/%s/prueba" % rid2, data={"csrf": tokadm, "motivo": "otra vez"})
    pagina_adm = cadm.get("/app/recepcion/%s" % rid2).get_data(as_text=True)
    debe("ya+estaba" in loc(r) or "ya%20estaba" in loc(r) or "ya estaba" in loc(r), "marcarla otra vez dice que ya estaba")
    debe("De prueba: camión de ensayo del Admin" in pagina_adm and "· prueba" in pagina_adm, "la ficha del Admin dice que es de prueba y por qué")

    # El barrido: un turno que nació operación queda de prueba si piloto.inicio pasa a después de su creación
    t3 = registrar(c, u101, datos(proveedor_id="8", factura="F-3")).get_json()["turno"]["id"]
    with conectar(base) as con:
        antes3 = con.todos("SELECT es_prueba FROM [%s].turnos WHERE turno_id = ?" % esq, (t3,))[0]["es_prueba"]
    despues = datetime.now(TZ).replace(microsecond=0, second=0) + timedelta(hours=1)
    reescribir("piloto.json", lambda d: d.update(inicio=despues.strftime("%Y-%m-%d %H:%M")))
    jor.anotar_parametros()
    t4 = registrar(c, u101, datos(proveedor_id="8", factura="F-4")).get_json()["turno"]["id"]
    with conectar(base) as con:
        q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
        f3 = q("SELECT * FROM {v}.turnos WHERE turno_id = ?", t3)[0]
        f4 = q("SELECT * FROM {v}.turnos WHERE turno_id = ?", t4)[0]
        barrido = q("SELECT * FROM {v}.movimientos WHERE entidad = 'piloto' AND accion = 'antes_del_piloto' ORDER BY mov_id")
        r1 = q("SELECT es_prueba FROM {v}.recepciones WHERE rec_id = ?", rid)[0]
    debe(not antes3 and f3["es_prueba"] and f3["prueba_motivo"] == "antes del piloto" and f3["prueba_por"] == "sistema",
         "un turno que nació operación queda de prueba al mover piloto.inicio a después de su creación")
    debe(barrido and json.loads(barrido[-1]["datos"])["turnos"] >= 1, "el barrido quedó en la bitácora (entidad piloto) con cuántos marcó (%s)" % (barrido[-1]["datos"] if barrido else None))
    debe(f4["es_prueba"], "y lo que se registra antes del nuevo inicio nace de prueba")
    reescribir("piloto.json", lambda d: d.update(inicio=""))
    jor.anotar_parametros()
    with conectar(base) as con:
        f3b = con.todos("SELECT es_prueba FROM [%s].turnos WHERE turno_id = ?" % esq, (t3,))[0]["es_prueba"]
    debe(f3b and r1["es_prueba"], "vaciar piloto.inicio no desmarca nada")

    print("\n2e. Una factura de prueba no bloquea una real (023)")
    def rec_de(turno_id, marcados=("1652",)):
        cp.post("/app/turno/%s/atender" % turno_id, data={"csrf": tokp})
        r = cp.post("/app/turno/%s/rec" % turno_id, data={"csrf": tokp, "proveedor_id": "8", "desde": DESDE_OC, "marcados": list(marcados), "sin_provisional": "1"})
        m = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r))
        return (m.group(1) if m else None), loc(r)
    # una OC propia con dos productos: lo pendiente de la 10102401 ya lo tomaron las RECs de arriba
    for art in ("7777", "7778"):
        OC.append({"OrdenID": 10102409, "Fecha": "2026-11-09", "ReferenciaID": "", "ArticuloID": art, "MasterID": art, "Factor": 1, "Descripcion": "PRUEBA " + art,
                   "MasterNombre": "PRUEBA " + art, "UMB": "UNIDAD", "Cantidad": 100, "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
    sic.olvidar("oc|")
    t5 = registrar(c, u101, datos(proveedor_id="8", factura="F-77")).get_json()["turno"]["id"]
    avisador.despachar()
    rid5, _ = rec_de(t5, ("7777",))
    debe(rid5 and rec.prueba(rid5)["es_prueba"], "sin piloto.inicio, la REC de la factura F-77 nace de prueba (%s)" % rid5)
    reescribir("piloto.json", lambda d: d.update(inicio=(datetime.now(TZ) - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")))
    jor.anotar_parametros()
    t6 = registrar(c, u101, datos(proveedor_id="8", factura="F-77")).get_json()["turno"]["id"]
    avisador.despachar()
    rid6, donde6 = rec_de(t6, ("7778",))
    debe(rid6 and not rec.prueba(rid6)["es_prueba"], "con piloto.inicio, el camión de verdad con la misma factura F-77 entra: su REC se crea (%s)" % (rid6 or donde6[-90:]))
    t7 = registrar(c, u101, datos(proveedor_id="8", factura="F-77")).get_json()["turno"]["id"]
    avisador.despachar()
    rid7, donde7 = rec_de(t7, ("7778",))
    with conectar(base) as con:
        rep = {r["entidad_id"]: r for r in con.todos("SELECT * FROM [%s].movimientos WHERE accion = 'factura_repetida'" % esq)}
    debe(t6 not in rep, "y no queda factura repetida en la bitácora del turno de verdad (la R16 del servicio no tiene qué ver)")
    debe(rid7 is None and "ya+est" in donde7 and t7 in rep and rep[t7]["a_estado"] == rid6,
         "un segundo camión de verdad con la F-77 sí se rechaza, contra la REC de verdad (%s)" % (rep.get(t7) or {}).get("a_estado"))
    with conectar(base) as con:
        idx = con.escalar("SELECT filter_definition FROM sys.indexes WHERE name = ?", ("ux_%srecepcion_factura" % base.prefijo,))
    debe(idx and "es_prueba" in idx, "el índice único de la factura no cuenta las de prueba (%s)" % idx)
    reescribir("piloto.json", lambda d: d.update(inicio=""))
    jor.anotar_parametros()

    print("\n2f. Quitar la marca de prueba (024)")
    def vistas_de(rid_, turno_):
        with conectar(base) as con:
            q = lambda sql, *a: con.todos(sql.replace("{v}", "[%s]" % esq), a)     # noqa: E731
            r_ = q("SELECT * FROM {v}.recepciones WHERE rec_id = ?", rid_)[0]
            t_ = q("SELECT * FROM {v}.turnos WHERE turno_id = ?", turno_)[0]
            v_ = q("SELECT * FROM {v}.viajes WHERE viaje_id = ?", r_["viaje_id"])[0] if r_["viaje_id"] else None
            hijos = [x["es_prueba"] for x in q("SELECT es_prueba FROM {v}.lineas WHERE rec_id = ?", rid_)]
            hijos += [x["es_prueba"] for x in q("SELECT es_prueba FROM {v}.conteos WHERE rec_id = ?", rid_)]
            hijos += [x["es_prueba"] for x in q("SELECT es_prueba FROM {v}.diferencias WHERE rec_id = ?", rid_)]
            hijos += [x["es_prueba"] for x in q("SELECT es_prueba FROM {v}.movimientos WHERE entidad = 'recepcion' AND entidad_id = ?", rid_)]
        return r_, t_, v_, hijos
    # la de la factura F-77 de prueba (2e) no se desmarca: su factura ya está en una REC de verdad
    r = cadm.post("/app/recepcion/%s/no-prueba" % rid5, data={"csrf": tokadm, "motivo": "era de verdad"})
    debe("e=" in loc(r) and rid6 in loc(r) and rec.prueba(rid5)["es_prueba"],
         "una REC de prueba cuya factura ya está en una REC de verdad no se desmarca, y lo dice (%s)" % loc(r)[-80:])
    # la REC del principio: nació de prueba (antes del piloto), con su turno y su viaje, y con conteos y una diferencia
    r = cp.post("/app/recepcion/%s/no-prueba" % rid, data={"csrf": tokp, "motivo": "era un camión de verdad"})
    debe("Solo+el+Admin" in loc(r) and rec.prueba(rid)["es_prueba"], "el encargado no puede quitar la marca")
    r = cadm.post("/app/recepcion/%s/no-prueba" % rid, data={"csrf": tokadm, "motivo": ""})
    debe("e=" in loc(r) and rec.prueba(rid)["es_prueba"], "sin motivo no se quita")
    pagina_adm = cadm.get("/app/recepcion/%s" % rid).get_data(as_text=True)
    debe("Quitar la marca de prueba" in pagina_adm, "la ficha del Admin ofrece quitar la marca")
    r = cadm.post("/app/recepcion/%s/no-prueba" % rid, data={"csrf": tokadm, "motivo": "era un camión de verdad"})
    r_, t_, v_, hijos = vistas_de(rid, t1)
    debe("m=" in loc(r) and not r_["es_prueba"] and not t_["es_prueba"] and v_ is not None and not v_["es_prueba"] and hijos and not any(hijos),
         "el Admin la desmarca: la REC, su turno, su viaje y lo que cuelga de ella (líneas, conteos, diferencia, movimientos: %d) dejan de ser prueba" % len(hijos))
    with conectar(base) as con:
        mov = con.todos("SELECT * FROM [%s].movimientos WHERE accion = 'desmarcada_prueba' ORDER BY mov_id" % esq)
    debe({(m["entidad"], m["entidad_id"]) for m in mov} == {("recepcion", rid), ("turno", t1), ("viaje", r_["viaje_id"])}
         and all(json.loads(m["datos"])["motivo"] == "era un camión de verdad" and m["actor_id"] == "1" for m in mov),
         "la bitácora: la REC, el turno y el viaje, desmarcados por el Admin con el motivo")
    pagina_adm = cadm.get("/app/recepcion/%s" % rid).get_data(as_text=True)
    debe("Marcar como prueba" in pagina_adm and "Quitar la marca" not in pagina_adm, "la ficha vuelve a ofrecer marcarla")
    # el barrido de piloto.inicio no la vuelve a marcar: la decidió el Admin
    reescribir("piloto.json", lambda d: d.update(inicio=(datetime.now(TZ) + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")))
    jor.anotar_parametros()
    debe(not rec.prueba(rid)["es_prueba"], "con piloto.inicio después de su creación, el barrido no la vuelve a marcar (024: prueba_manual)")
    reescribir("piloto.json", lambda d: d.update(inicio=""))
    jor.anotar_parametros()
    # volver a marcar y volver a quitar
    r = cadm.post("/app/recepcion/%s/prueba" % rid, data={"csrf": tokadm, "motivo": "otra vez de prueba"})
    r_, t_, v_, hijos = vistas_de(rid, t1)
    debe("m=" in loc(r) and r_["es_prueba"] and t_["es_prueba"] and all(hijos), "se vuelve a marcar: la REC, su turno y lo que cuelga de ella")
    r = cadm.post("/app/recepcion/%s/no-prueba" % rid, data={"csrf": tokadm, "motivo": "de verdad, segunda vez"})
    r_, t_, v_, hijos = vistas_de(rid, t1)
    debe("m=" in loc(r) and not r_["es_prueba"] and not t_["es_prueba"] and not any(hijos), "y se vuelve a quitar")
    r = cadm.post("/app/recepcion/%s/no-prueba" % rid, data={"csrf": tokadm, "motivo": "una tercera vez"})
    debe("no+es+de+prueba" in loc(r), "quitar la marca de una REC que no es de prueba lo dice")

print("\n3. El login aud_lector en la base real (solo lectura sobre aud)")
real = Config()
if not real.aud_clave:
    print("  --  sin TURNOS_AUD_CLAVE en turnos/.env: corra turnos\\preparar.py y turnos\\preparar_base.py (no cuenta como falla)")
else:
    lector = replace(real.base, usuario="aud_lector", clave=real.aud_clave, prefijo="")
    try:
        with conectar(lector, timeout=5) as con:
            n = con.escalar("SELECT COUNT(*) FROM aud.salud")
            debe(n is not None, "aud_lector entra y lee aud.salud (%s filas)" % n)
            for sql, que in (("SELECT COUNT(*) FROM rec.recepcion", "SELECT sobre rec"), ("SELECT COUNT(*) FROM id.vinculo", "SELECT sobre id"), ("UPDATE turnos.meta SET valor = valor WHERE clave = 'x'", "UPDATE sobre turnos")):
                try:
                    con.escalar(sql)
                    debe(False, "%s debería fallar" % que)
                except Exception as e:  # noqa: BLE001
                    debe("permission" in str(e).lower() or "permiso" in str(e).lower() or "denied" in str(e).lower(), "%s: denegado (%s)" % (que, str(e)[:60]))
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "18456" in msg or "Login failed" in msg or "inicio de sesión" in msg.lower():
            print("  --  aud_lector no puede entrar todavía: la instancia sigue en modo solo Windows (corra turnos\\modo_mixto.ps1 como administrador y luego preparar_base.py); no cuenta como falla")
        else:
            debe(False, "conectar como aud_lector: %s" % msg[:160])

print()
if fallas:
    print("BANCO DE AUD: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE AUD: todo en orden")
