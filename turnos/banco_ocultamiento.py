# -*- coding: utf-8 -*-
"""
banco_ocultamiento.py - Etapa 5, E2: ninguna respuesta del servicio a Operativo trae lo esperado, el pendiente de la OC, el stock,
el costo ni lo que llegó de más antes de confirmar la llegada. El encargado lo ve en su pantalla de confirmación (con el conteo
cerrado); la oficina y el ADMIN siempre; el almacén, cuando la REC está Recibida.

    turnos\\.venv\\Scripts\\python turnos\\banco_ocultamiento.py

Usa Recepcion_pruebas con el prefijo p_boculta_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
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

import identidad as I                                         # noqa: E402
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
        self.t = datetime(2026, 11, 3, 10, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t

    def mas(self, **kw):
        self.t += timedelta(**kw)


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="boculta_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"
# Cantidades raras a propósito: si aparecen en una pantalla del almacén, es que se filtró lo esperado, el stock o el costo.
ESPERADO = {"1652": 517, "1248": 293}
STOCK = [{"ArticuloID": "1652", "AlmacenID": 101, "Exist": 47.0}, {"ArticuloID": "1248", "AlmacenID": 101, "Exist": 23.0}]
COSTOS = [{"ArticuloID": "1652", "CostoUltimo": 48.47458}, {"ArticuloID": "1248", "CostoUltimo": 1022.3488}]
PROHIBIDO = [r"\b517\b", r"\b293\b", r"\b47\b", r"\b23\b", r"RD\$", r"\b1022\b", r"\b48[.,]47", r"\bEsperado\b", r"[Pp]endiente de la OC", r"stock_foto", r"costo_foto"]


def filtrado(html):
    """Qué cosas prohibidas aparecen en una respuesta de Operativo (lista vacía = limpia)."""
    return [p for p in PROHIBIDO if re.search(p, html)]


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
CATALOGO = [{"ArticuloID": "1652", "Nombre": "VASO #7", "UMB": "UNIDAD", "ProveedorID": "8", "MasterID": "", "Factor": 1},
            {"ArticuloID": "1248", "Nombre": "BANDEJA #1", "UMB": "PAQUETE", "ProveedorID": "8", "MasterID": "", "Factor": 1}]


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


print("1. Las reglas puras: quién ve las cantidades")
perfil = lambda rol, funciones=(), admin=False: {"usuario_id": "x", "rol": rol, "almacenes": ["101"], "activo": True, "es_admin": admin, "funciones": {f: ["101"] for f in funciones}, "todas_funciones": False}   # noqa: E731
debe(not I.cantidades_visibles(perfil("ALMACEN")) and not I.cantidades_visibles(perfil("ALMACEN"), "Llegada en curso", "101") and not I.cantidades_visibles(perfil("ALMACEN"), "Llegada contada", "101"),
     "el almacén no ve cantidades: ni al atender, ni contando la llegada, ni con el conteo cerrado si no es encargado")
debe(I.cantidades_visibles(perfil("ALMACEN"), "Recibida", "101") and not I.cantidades_visibles(perfil("ALMACEN", ("encargado",)), "Llegada en curso", "101")
     and I.cantidades_visibles(perfil("ALMACEN", ("encargado",)), "Llegada contada", "101"),
     "con la REC recibida sí; el encargado solo con la llegada contada (su confirmación), no mientras se cuenta")
debe(I.cantidades_visibles(perfil("COMPRAS")) and I.cantidades_visibles(perfil("", ("contabilidad",))) and I.cantidades_visibles(perfil("GERENCIA")) and I.cantidades_visibles(perfil("", ("auditor",)))
     and I.cantidades_visibles(perfil("ALMACEN", admin=True)), "la oficina, el auditor y el ADMIN siempre")

base = base_de_pruebas("boculta")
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
    ids, rav, avisador, rec, ex = ext["ids"], ext["avisos"], ext["avisador"], ext["recepcion"], ext["existencia"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    api = lambda c, metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731

    print("\n2. El recorrido como Otto (del equipo), Pedro (encargado) y Carla (Compras)")
    c = app.test_client()
    api(c, "post", "/api/v1/usuarios", json={"usuarios": [
        {"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
        {"id": "7", "nombre": "Pedro", "almacenes": "101,102", "rol": "ALMACEN", "activo": True},
        {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "13", "nombre": "Otto", "almacenes": "101", "rol": "ALMACEN", "activo": True},
        {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"}]})
    ids.asignar_funcion("7", "encargado", "101", por="1")
    ids.asignar_funcion("20", "compras", "", por="1")
    api(c, "post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 2, "unidades": 800}]})
    sesion = lambda uid: ids.crear_sesion(uid, "pc", "127.0.0.1")["sesion_id"]                            # noqa: E731
    ca = app.test_client(); ca.get("/app/dev"); toka = csrf_de(ca)                                       # Ana
    cp = app.test_client(); cp.set_cookie("sesion_app", sesion("7"), path="/app"); tokp = csrf_de(cp)     # Pedro
    co = app.test_client(); co.set_cookie("sesion_app", sesion("13"), path="/app"); toko = csrf_de(co)    # Otto
    cc = app.test_client(); cc.set_cookie("sesion_app", sesion("20"), path="/app")                        # Carla
    for aid, nombre, umb in (("1652", "VASO #7", "UNIDAD"), ("1248", "BANDEJA #1", "PAQUETE")):
        OC.append({"OrdenID": 10102001, "Fecha": "2026-11-02", "ReferenciaID": "", "ArticuloID": aid, "MasterID": aid, "Factor": 1, "Descripcion": nombre, "MasterNombre": nombre,
                   "UMB": umb, "Cantidad": ESPERADO[aid], "Oferta": 0, "RecCantidad": 0, "RecOferta": 0})
    sic.olvidar("oc|")
    r = registrar(app.test_client(), u101, datos(proveedor_id="8"))
    tA = r.get_json()["turno"]["id"]
    ca.post("/app/turno/%s/atender" % tA, data={"csrf": toka})
    html = ca.get("/app/turno/%s?proveedor=8" % tA).get_data(as_text=True)
    debe("VASO #7" in html and "BANDEJA #1" in html and 'data-paso-turno="2"' in html and not filtrado(html), "Atender (paso 2): los productos para marcar, sin el pendiente de la OC (%s)" % filtrado(html))
    # 03/11: el botón «¿Trae algo sin OC?» armaba la dirección con &amp;paso=3 (el escape de HTML dentro del <script>) y volvía al paso 2.
    m_js = re.search(r"location\.href=(.*?)\+encodeURIComponent\(m\.join", html)     # lo que el script pone antes de los marcados, como lo haría el navegador
    js = m_js.group(1) if m_js else ""
    ir3 = (json.loads(js[:js.index("+'&m='")]) + "&m=" if js.startswith('"') else js.strip("'")) + "1652&ne=" if js else ""
    debe(ir3 and "&amp;" not in ir3 and 'data-paso-turno="3"' in ca.get(ir3).get_data(as_text=True),
         "el botón «¿Trae algo sin OC?» lleva al paso 3: la dirección del script sin &amp; (%s)" % (ir3 or "no se encontró el script"))
    # 04/11: con «buscar un mes más atrás» (desde) el paso 3 perdía la fecha; al crear la REC lo marcado de una OC vieja «no está entre los pendientes».
    html_m = ca.get("/app/turno/%s?proveedor=8&desde=2026-09-01" % tA).get_data(as_text=True)
    m_js = re.search(r"location\.href=(\"[^\"]*\")\+'&m='", html_m)
    ir3m = json.loads(m_js.group(1)) + "&m=1652&ne=" if m_js else ""
    html3m = ca.get(ir3m).get_data(as_text=True) if ir3m else ""
    debe("desde=2026-09-01" in ir3m and 'name="desde" value="2026-09-01"' in html3m and "desde=2026-09-01" in html3m.split("Volver a los productos")[0].rsplit("href=", 1)[-1],
         "con «buscar un mes más atrás», el paso 3 y «Volver a los productos» conservan la fecha y la REC se crea con ella (%s)" % (ir3m or "no se encontró el script"))
    html1 =ca.get("/app/turno/%s?cambiar=1&paso=1" % tA).get_data(as_text=True)
    debe('data-paso-turno="1"' in html1 and "1. Proveedor" in html1, "paso 1: el proveedor, una pantalla")
    html3 = ca.get("/app/turno/%s?proveedor=8&paso=3&m=1652" % tA).get_data(as_text=True)
    debe('data-paso-turno="3"' in html3 and 'name="marcados" value="1652"' in html3 and not filtrado(html3), "paso 3: lo que llegó sin OC, con lo marcado en el paso 2 escondido en el formulario")
    r = ca.post("/app/turno/%s/rec" % tA, data={"csrf": toka, "proveedor_id": "8", "marcados": ["1652", "1248"]})
    rid = re.search(r"/app/recepcion/(REC-[0-9-]+)", loc(r)).group(1)
    html = co.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe('data-ficha="%s"' % rid in html and "VASO #7" in html and not filtrado(html) and "data-pregunta-estante" in html, "la ficha para Otto: productos sin esperado, sin RD$; la pregunta de quién cuenta (%s)" % filtrado(html))
    debe("Esperado" in cc.get("/app/recepcion/" + rid).get_data(as_text=True) and "517" in cc.get("/app/recepcion/" + rid).get_data(as_text=True), "la misma ficha para Carla (Compras) sí trae lo esperado")
    cad = app.test_client(); cad.set_cookie("sesion_app", sesion("1"), path="/app")
    debe("Esperado" in cad.get("/app/recepcion/" + rid).get_data(as_text=True), "y para el ADMIN")
    ca.post("/app/recepcion/%s/estante" % rid, data={"csrf": toka, "quien": "yo"})
    html = ca.get("/app/conteo/" + rid).get_data(as_text=True)
    debe("Iniciar el conteo" in html and not filtrado(html), "el conteo tomado: sin stock ni costo (%s)" % filtrado(html))
    ca.post("/app/conteo/%s/iniciar" % rid, data={"csrf": toka})
    html = ca.get("/app/conteo/" + rid).get_data(as_text=True)
    debe("Guardar y siguiente" in html and 'class="uno"' in html and "btn-siguiente" in html and not filtrado(html), "el conteo iniciado, un producto a la vez: sin la foto del SIC (%s)" % filtrado(html))
    j = ca.post("/app/conteo/%s/guardar" % rid, data={"csrf": toka, "c_1652": "47"}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(set(j) <= {"ok", "guardadas", "contados", "total", "ceros", "estado"}, "la respuesta JSON del guardado: contados, total y ceros, nada más")
    ca.post("/app/conteo/%s/finalizar" % rid, data={"csrf": toka, "c_1248": "23"})
    html = ca.get("/app/conteo/" + rid).get_data(as_text=True)
    debe("Resultado" in html and 'data-sin-sic' not in html and not [p for p in filtrado(html) if p not in (r"\b47\b", r"\b23\b")], "el resultado del conteo: físico y diferencia en cantidades, sin el stock ni el costo (%s)" % filtrado(html))
    html = co.get("/app/llegada/" + rid).get_data(as_text=True)
    debe("Terminé de contar" in html and "data-danado" in html and 'class="uno"' in html and "Conduce y nota" not in html and not filtrado(html),
         "la llegada para Otto: «Terminé de contar», «¿Algo dañado?», un producto a la vez, sin conduce ni esperado (%s)" % filtrado(html))
    j = co.post("/app/llegada/%s/guardar" % rid, data={"csrf": toko, "r_1652": "500"}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(set(j) <= {"ok", "guardadas", "contados", "total", "ceros", "estado"}, "el guardado de la llegada: solo contados, total y ceros")
    rs = co.post("/app/llegada/%s/resumen" % rid, data={"csrf": toko}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(rs["ok"] and "faltantes" not in rs and "sobrantes" not in rs and "tipo" not in rs and rs["puede_confirmar"] is False, "el resumen de Otto: sin faltantes, sobrantes ni clasificación")
    html = co.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe(not filtrado(html) and "recibido 500" in html, "la ficha mientras se cuenta: lo contado sí, lo esperado no")
    co.post("/app/llegada/%s/terminar" % rid, data={"csrf": toko, "r_1248": "293"})
    html = co.get("/app/llegada/" + rid).get_data(as_text=True)
    debe("Contado ✓" in html and "falta que un encargado confirme" in html and "data-contada" in html and not [p for p in filtrado(html) if p != r"\b293\b"], "con el conteo cerrado, Otto ve lo contado y que un encargado confirma; sin esperado")
    html = co.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe('data-paso="confirmacion" data-estado="actual"' in html and "La confirma un encargado" in html and not [p for p in filtrado(html) if p != r"\b293\b"], "su ficha: el paso actual es la confirmación del encargado, sin esperado")
    html = cp.get("/app/llegada/" + rid).get_data(as_text=True)
    debe("data-confirmacion" in html and "Revisar y confirmar" in html and ">Esperado<" in html and "517" in html and "293" in html and "Confirmar recibido" in html and "Reabrir" in html,
         "la pantalla de Pedro (encargado): esperado contra recibido, confirmar o reabrir")
    rs = cp.post("/app/llegada/%s/resumen" % rid, data={"csrf": tokp}, headers={"X-Requested-With": "fetch"}).get_json()
    debe(rs["puede_confirmar"] and rs["tipo"] == "incompleta" and rs["faltantes"], "el resumen de Pedro trae la clasificación y los faltantes")
    html = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe("Esperado" in html and "Confirmar la llegada" in html, "la ficha de Pedro con la llegada contada: esperado visible y el botón de confirmar")
    r = cp.post("/app/llegada/%s/confirmar" % rid, data={"csrf": tokp, "conduce": (io.BytesIO(JPG), "c.jpg")})
    debe(rec.rec(rid)["estado"] == "Recibida", "Pedro confirma (incompleta, con conduce)")
    html = co.get("/app/recepcion/" + rid).get_data(as_text=True)
    debe("Esperado" in html and "517" in html and "RD$" not in html, "recibida: Otto ya ve lo esperado contra lo recibido (nunca el dinero)")
    html = co.get("/app/llegada/" + rid).get_data(as_text=True)
    debe("Recibida" in html and "517" in html, "y en la pantalla de la llegada también")
    html = co.get("/app/").get_data(as_text=True)
    debe("Para usted ahora" in html and "RD$" not in html and "Administración" not in html, "el inicio de Otto: sin dinero ni administración")

print()
if fallas:
    print("BANCO DE OCULTAMIENTO: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE OCULTAMIENTO: todo en orden")
