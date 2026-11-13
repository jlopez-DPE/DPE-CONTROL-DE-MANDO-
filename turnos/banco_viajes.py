# -*- coding: utf-8 -*-
"""
banco_viajes.py - La OC con QR y el aviso «voy de camino» (corte 3, C2): las reglas puras (distancia, hora estimada,
calibración, las OC del aviso, la fusión, el vencimiento), la API de enlaces para el WMS (código y QR), la página pública
del chofer, el viaje con una y con varias OC, la hora por la ubicación o a mano, el turno del QR que lo cumple, la
cancelación, el vencimiento pasado el cierre, la agenda de la TV con «en camino» y las OC emitidas, y la mini app.

    turnos\\.venv\\Scripts\\python turnos\\banco_viajes.py

Usa Recepcion_pruebas con el prefijo p_bviajes_, un TelegramFalso y un SIC de mentira vacío (02/11: antes, sin
SIC, la app tomaba el real por el .env y el banco dependía de OC reales que cambian): nada sale de esta PC.
"""
import hashlib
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

import viajes as V                                            # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema        # noqa: E402
from config import Config                                     # noqa: E402
from parametros import Parametros                             # noqa: E402
from servicio import crear_app                                # noqa: E402
from sic_lectura import SIC                                  # noqa: E402  un SIC de mentira vacío: nada sale al SIC real
from telegram_api import TelegramAPI                          # noqa: E402
from telegram_falso import TelegramFalso                      # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 28, 10, 0, 0, tzinfo=TZ)        # miércoles

    def __call__(self):
        return self.t


JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
tmp = Path(tempfile.mkdtemp(prefix="bviajes_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"
ALMACEN_101 = (18.4861, -69.9312)


def parametros_de_prueba():
    carpeta = tmp / "parametros"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "almacenes.json").write_text(json.dumps({
        "feriados": [], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
        "almacenes": {"101": {"apertura": "10:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1, "atencion_en": "miniapp", "ubicacion": list(ALMACEN_101)},
                      "202": {"apertura": "10:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1},
                      "203": {"apertura": "10:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1}}}), encoding="utf-8")
    (carpeta / "llegadas.json").write_text(json.dumps({"general": {"P90": 20.0}, "por_proveedor": {}}), encoding="utf-8")
    (carpeta / "duraciones.json").write_text(json.dumps({"n": 10, "minutos_general": {"mediana": 45.0}, "por_proveedor": {}, "tramos_unidades": [], "por_tramo_unidades": []}), encoding="utf-8")
    (carpeta / "avisos.json").write_text((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"), encoding="utf-8")
    (carpeta / "citas.json").write_text(json.dumps({"generado": "2026-10-27", "reglas": {"franja_horas": 2, "frecuencia_habitual": 0.33, "muestra_minima": 5, "plazo_real_dias": 2, "semanas": 52},
                                                    "eta": {"velocidad_kmh": 30, "factor_calle": 1.3, "minimo_min": 10},
                                                    "por_proveedor": {"FUNDAS RODRIGUEZ": {"id": 30, "almacenes": {}, "plazo": {"n": 12, "mediana": 9.0, "P25": 0.75, "P75": 13.5, "P90": 15.0, "con_plazo": True}}}}), encoding="utf-8")
    return carpeta


print("1. Las reglas puras")
debe(V.distancia_km(18.4861, -69.9312, 18.4861, -69.9312) == 0 and 110 < V.distancia_km(18.0, -69.9, 19.0, -69.9) < 112, "la distancia en línea recta: 0 en el mismo punto, ~111 km por grado de latitud")
ahora = datetime(2026, 10, 28, 13, 5, tzinfo=TZ)
ll, d, f = V.estimar_llegada(ahora, (18.45, -69.95), ALMACEN_101)
debe(f == "ubicacion" and 4.0 < d < 5.0 and ll == ahora + timedelta(minutes=round(max(10, d * 1.3 / 30 * 60))), "con la ubicación: distancia × 1.3 ÷ 30 km/h (%s km → %s)" % (d, ll.strftime("%H:%M")))
ll, d, f = V.estimar_llegada(ahora, (18.4862, -69.9313), ALMACEN_101)
debe(f == "ubicacion" and ll == ahora + timedelta(minutes=10), "al lado del almacén: mínimo 10 minutos")
ll, d, f = V.estimar_llegada(ahora, None, ALMACEN_101, manual_min=60)
debe(f == "manual" and d is None and ll == ahora + timedelta(minutes=60), "sin ubicación, la hora a mano")
ll, d, f = V.estimar_llegada(ahora, (18.45, -69.95), None)
debe(f == "ninguna" and ll is None, "sin la ubicación del almacén no hay hora (ni se inventa)")
debe(V.ubicacion_valida(0, 0) is None and V.ubicacion_valida("x", 1) is None and V.ubicacion_valida("18.5", "-69.9") == (18.5, -69.9), "una ubicación 0,0 o ilegible no vale")
debe(V.ordenes_del_aviso("c", "10102400", ["10102401", "999", "10102400"], [{"orden": "10102401"}, {"orden": "10102402"}]) == ["10102400", "10102401"],
     "las OC del aviso: la escaneada y las marcadas que estén entre las abiertas, sin repetir")
v0 = {"estado": "en_camino", "avisado_en": ahora.isoformat()}
debe(V.fusionable(v0, ahora + timedelta(minutes=29)) and not V.fusionable(v0, ahora + timedelta(minutes=31)) and not V.fusionable(dict(v0, estado="llego"), ahora), "dos avisos en menos de 30 min son el mismo viaje; uno que ya llegó, no")
va = {"estado": "en_camino", "avisado_en": ahora.isoformat(), "ocs": [{"orden_id": "10102400"}], "huella": "tel-a"}
debe(V.fusionable(va, ahora + timedelta(minutes=5), ["10102400", "10102401"], "tel-b") and not V.fusionable(va, ahora + timedelta(minutes=5), ["10102401"], "tel-b")
     and V.fusionable(va, ahora + timedelta(minutes=5), ["10102401"], "tel-a") and not V.fusionable(va, ahora + timedelta(minutes=31), ["10102400"], "tel-a"),
     "C9: en menos de 30 min se juntan si repiten una OC o es el mismo teléfono; otra OC desde otro teléfono es otro camión")
vb = dict(va, ocs=[{"orden_id": "10102401"}], avisado_en=(ahora + timedelta(minutes=40)).isoformat())
debe(V.elegir_viaje([va, vb], ["10102401"]) == (vb, "oc") and V.elegir_viaje([va, vb]) == (va, "proveedor") and V.elegir_viaje([va, vb], ninguna=True) == (None, "ninguno")
     and V.elegir_viaje([va, vb], ["999"]) == (None, "ninguno") and V.elegir_viaje([], ["10102400"]) == (None, "ninguno"),
     "C9: el turno cumple el viaje que trae la OC declarada; sin respuesta el más viejo; «ninguna» o una OC que nadie avisó: ninguno")
from datetime import time as hora_  # noqa: E402
debe(V.vence_a(ahora.date(), hora_(17, 0), TZ) == datetime(2026, 10, 28, 19, 0, tzinfo=TZ) and V.vence_a(ahora.date(), None, TZ).hour == 20, "vence al cierre + 2 h (20:00 si no hay cierre)")
base = {"velocidad_kmh": 30, "factor_calle": 1.3, "minimo_min": 10}
llegados = [{"estimacion_fuente": "ubicacion", "avisado_en": ahora.isoformat(), "llegada_estimada": (ahora + timedelta(minutes=20)).isoformat(), "llego_en": (ahora + timedelta(minutes=30)).isoformat()}] * 12
e = V.calibrar(llegados, base)
debe(e["factor_calle"] == round(1.3 * 1.5, 2) and e["calibrado"]["n"] == 12 and V.calibrar(llegados[:5], base) == base, "la calibración: con 12 viajes la mediana de real÷estimado corrige el factor (1.3 → 1.95); con 5 no toca nada")
debe(V.calibrar([dict(x, llego_en=(ahora + timedelta(minutes=200)).isoformat()) for x in llegados], base)["factor_calle"] == 3.0, "el factor no pasa de 3.0")

print("\n2. El servicio: los enlaces de la OC para el WMS")
base_sql = base_de_pruebas("bviajes")
preparar_esquema(base_sql, reiniciar=True)
reloj = Reloj()
alm = Almacen(base_sql, reloj=reloj)
cfg = Config(ruta_env=tmp / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot",
                    "TURNOS_DEV_USUARIO": "7", "TURNOS_BASE_URL": "http://127.0.0.1:8080", "TURNOS_PARAMETROS_DIR": str(parametros_de_prueba()), "TURNOS_SALIDA_DIR": str(tmp / "salida")})
with TelegramFalso(TOKEN_BOT) as tg:
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=SIC(consultar=lambda sql: []))
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rav, viajes = ext["ids"], ext["avisos"], ext["viajes"]
    cod = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    u101 = "/t/101-" + cod["101"]
    c = app.test_client()
    api = lambda metodo, ruta, **k: getattr(c, metodo)(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"}, **k)   # noqa: E731
    api("post", "/api/v1/usuarios", json={"usuarios": [{"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
                                                       {"id": "7", "nombre": "Clara Inventada", "almacenes": "101", "rol": "ALMACEN", "activo": True},
                                                       {"id": "20", "nombre": "Carla", "almacenes": "", "rol": "COMPRAS", "activo": True, "correo": "carla@x"}]})
    ids.canjear_codigo(ids.crear_codigo("7", por="1")["codigo"], 1007, "tg7")
    ids.canjear_codigo(ids.crear_codigo("20", por="1")["codigo"], 1020, "tg20")      # E3: la oficina recibe las etapas
    lista = [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 2, "lineas": 3, "unidades": 800,
              "esperadas": [{"orden": "10102400", "fecha": "2026-10-28", "dias": 0, "productos": [{"articulo": "1652", "nombre": "VASO #7", "cantidad": 500, "umb": "UNIDAD"}], "mas": 1},
                            {"orden": "10102401", "fecha": "2026-10-25", "dias": 3, "productos": [{"articulo": "1248", "nombre": "BANDEJA #1", "cantidad": 300, "umb": "PAQUETE"}], "mas": 0}]},
             {"id": "30", "nombre": "FUNDAS RODRIGUEZ", "ocs": 1, "lineas": 1, "unidades": 50,
              "esperadas": [{"orden": "10102390", "fecha": "2026-10-17", "dias": 11, "productos": [{"articulo": "7001", "nombre": "FUNDA 30x40", "cantidad": 50, "umb": "PAQUETE"}], "mas": 0}]},
             {"id": "41", "nombre": "COMERCIAL MIDA", "ocs": 0, "lineas": 0, "unidades": 0, "esperadas": []}]
    api("post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": lista})
    debe(c.post("/api/v1/oc/enlaces", json={"almacen": "101", "ordenes": ["10102400"]}).status_code == 401, "sin la clave de la API: 401")
    r = api("post", "/api/v1/oc/enlaces", json={"almacen": "101", "ordenes": ["10102400", "10102401", "x"], "qr": True, "usuario": "carla"})
    enl = r.get_json()["enlaces"]
    debe(r.status_code == 200 and set(enl) == {"10102400", "10102401"} and all(e["existente"] and not e["codigo"] for e in enl.values()),
         "las OC esperadas ya tenían su enlace desde que el WMS mandó la lista: la API no repite el código (solo el WMS lo conserva); una orden mal escrita se ignora")
    copias = {x["datos"]["orden"]: x["datos"] for x in ext["recepcion"].cambios_pendientes(500) if x["tipo"] == "oc.enlace" and x["datos"]["almacen"] == "101"}
    codigo_de = lambda url: url.rsplit("/", 1)[1].split("-", 1)[1]   # noqa: E731  el código puede traer '-': se corta después del número de la OC
    enl = {o: {"codigo": codigo_de(copias[o]["url"]), "url": copias[o]["url"]} for o in ("10102400", "10102401")}
    dir = lambda o: o + "-" + enl[o]["codigo"]   # noqa: E731  29/10: /oc/<número de OC>-<código>
    debe(all(re.match(r"^[A-Za-z0-9_-]{16}$", e["codigo"]) for e in enl.values()) and enl["10102400"]["url"] == "http://127.0.0.1:8080/oc/" + dir("10102400"),
         "la copia oc.enlace trae el código al azar (secrets.token_urlsafe(12): 16 caracteres) y la dirección /oc/<número de OC>-<código>")
    nuevo_api = api("post", "/api/v1/oc/enlaces", json={"almacen": "101", "ordenes": ["10102499"], "qr": True, "usuario": "carla"}).get_json()["enlaces"]["10102499"]
    debe(nuevo_api["nuevo"] and re.match(r"^[A-Za-z0-9_-]{16}$", nuevo_api["codigo"]) and nuevo_api["qr_png"].startswith("data:image/png;base64,iVBOR"),
         "una OC que no tenía enlace: la API lo crea y devuelve el código una sola vez, con el QR como PNG (segno, sin salir a internet)")
    r2 = api("post", "/api/v1/oc/enlaces", json={"almacen": "101", "ordenes": ["10102400"]})
    debe(r2.get_json()["enlaces"]["10102400"]["existente"] and not r2.get_json()["enlaces"]["10102400"]["codigo"],
         "la misma OC no vuelve a dar el código: el servicio guarda solo la huella; el WMS conserva la dirección (WMS_OC_Enlaces) y reimprime el mismo QR")
    cop = [x for x in ext["recepcion"].cambios_pendientes(500) if x["tipo"] == "oc.enlace" and x["datos"]["orden"] == "10102400"]
    debe(len(cop) == 1 and cop[0]["datos"]["url"] == enl["10102400"]["url"] and cop[0]["datos"]["almacen"] == "101" and not cop[0]["datos"]["revocado"],
         "la copia oc.enlace (la única vez que el código viaja en claro) lleva la dirección al WMS")
    debe(api("post", "/api/v1/oc/enlaces", json={"almacen": "999", "ordenes": ["1"]}).status_code == 400, "un almacén que no es puerta: 400")
    fundas = "10102390-" + codigo_de(copias["10102390"]["url"])        # FUNDAS tambien estaba en las esperadas: su codigo salio en la copia
    e = alm.oc_enlace_por("10102400", enl["10102400"]["codigo"])
    debe(e and e["proveedor_id"] == "8" and e["impreso_por"] == "wms" and e["impreso_en"], "el enlace recuerda el proveedor de la OC y quién la imprimió por última vez (carla, después el WMS)")

    print("\n3. La página del chofer y «voy de camino» con la ubicación")
    ch = app.test_client()                                     # el celular del chofer
    ip = {"REMOTE_ADDR": "10.9.0.1"}
    debe(ch.get("/oc/zzzzzzzzzzzz", environ_base=ip).status_code == 404 and ch.get("/oc/" + dir("10102400")[:-1], environ_base=ip).status_code == 404, "un código inventado o recortado: 404 sin pistas")
    debe(ch.get("/oc/10102401-" + enl["10102400"]["codigo"], environ_base=ip).status_code == 404 and ch.get("/oc/10102400", environ_base=ip).status_code == 404
         and ch.get("/oc/10102400-", environ_base=ip).status_code == 404 and "no existe" in ch.get("/oc/10102400", environ_base=ip).get_data(as_text=True),
         "29/10: otro número de OC con el mismo código, o el número sin código: la misma página «no existe», sin decir si la OC existe")
    r = ch.get("/oc/" + dir("10102400"), environ_base=ip)
    debe('id="l-hora"' in r.get_data(as_text=True), "antes de avisar, la página ya trae el hueco de la hora (28/10: el script lo llenaba y no existía)")
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "PLASTIFAR SA" in html and "10102400" in html and "VASO #7" in html and "Voy de camino" in html, "la página: proveedor, OC, mercancía y el botón")
    debe('value="10102401"' in html and "BANDEJA #1" in html and "10102390" not in html, "ofrece las otras OC abiertas del mismo proveedor (no las de otros)")
    debe("Juan" not in html and "placa" not in html.lower(), "sin nombre ni placa: eso es del QR de la puerta")
    reloj.t = datetime(2026, 10, 28, 13, 5, tzinfo=TZ)
    r = ch.post("/oc/" + dir("10102400"), data={"lat": "18.45", "lon": "-69.95"}, environ_base=ip)
    j = r.get_json()
    v1 = j["viaje"]
    debe(r.status_code == 201 and v1["estado"] == "en_camino" and v1["estimacion_fuente"] == "ubicacion" and 4 < v1["distancia_km"] < 5 and v1["ordenes"] == ["10102400"] and v1["avisado_hora"] == "13:05",
         "«Voy de camino» con la ubicación: viaje en camino, distancia %s km, OC 10102400" % v1["distancia_km"])
    dist = v1["distancia_km"]
    debe(v1["llegada_hora"] == (reloj.t + timedelta(minutes=round(max(10, dist * 1.3 / 30 * 60)))).strftime("%H:%M"), "la hora estimada: 13:05 + distancia × 1.3 ÷ 30 km/h (%s)" % v1["llegada_hora"])
    vv = alm.viaje(v1["viaje_id"])
    debe(vv["huella"] and "18.45" not in json.dumps(vv, default=str) and "lat" not in json.dumps(vv, default=str), "se guardan la distancia y la hora, nunca las coordenadas")
    ev = rav.eventos_abiertos(tipo="viaje.en_camino")
    txt1 = rav.avisos_de(ev[0]["evento_id"])[0]["texto"] if ev else ""
    debe(len(ev) == 1 and ev[0]["entidad_id"] == v1["viaje_id"] and txt1.startswith("<b>Contar antes de que llegue PLASTIFAR SA</b>") and "llega ~" in txt1
         and rav.avisos_de(ev[0]["evento_id"])[0]["botones"][0]["texto"] == "Contar ahora",
         "el mensaje 1 a los ALMACEN: «Contar antes de que llegue», los productos y la hora estimada, con «Contar ahora» (%s)" % txt1.replace(chr(10), " / "))
    # el segundo escaneo del mismo camión con la otra OC marcada: el mismo viaje
    reloj.t += timedelta(minutes=10)
    r = ch.post("/oc/" + dir("10102401"), data={"otras": ["10102400"], "manual": "60"}, environ_base=ip)
    v2 = r.get_json()["viaje"]
    debe(r.status_code == 200 and v2["viaje_id"] == v1["viaje_id"] and sorted(v2["ordenes"]) == ["10102400", "10102401"] and v2["estimacion_fuente"] == "ubicacion",
         "otro escaneo en menos de 30 min se junta al mismo viaje (2 OC) y conserva la hora por ubicación")
    debe(len(rav.eventos_abiertos(tipo="viaje.en_camino")) == 1, "y no avisa dos veces")
    html = ch.get("/oc/" + dir("10102400"), environ_base=ip).get_data(as_text=True)
    debe("Avisado" in html and "13:05" in html and "2 órdenes" in html and "No voy hoy" in html, "al volver a abrir la página ve su aviso (13:05, 2 órdenes) y puede cancelarlo")
    # FUNDAS avisa a mano; otro proveedor sin ubicación ni hora
    r = ch.post("/oc/" + fundas, data={"manual": "120"}, environ_base={"REMOTE_ADDR": "10.9.0.2"})
    vf = r.get_json()["viaje"]
    debe(r.status_code == 201 and vf["estimacion_fuente"] == "manual" and vf["llegada_hora"] == "15:15" and vf["distancia_km"] is None, "FUNDAS avisa a mano «2 horas»: llegada ~15:15")
    r = ch.post("/oc/" + fundas, data={"lat": "0", "lon": "0"}, environ_base={"REMOTE_ADDR": "10.9.0.2"})
    debe(r.status_code == 200 and r.get_json()["viaje"]["viaje_id"] == vf["viaje_id"] and r.get_json()["viaje"]["estimacion_fuente"] == "manual", "una ubicación 0,0 no pisa la hora a mano")

    print("\n4. La TV y la mini app ven el viaje")
    cod_tv = {p["almacen"]: p["codigo"] for p in alm.asegurar_pantallas(cfg.puertas)}
    d = c.get("/pantalla/101-" + cod_tv["101"] + "/datos").get_json()
    enc = [x for fr in d["agenda"]["franjas"] for x in fr["esperados"] if x["origen"] == "en_camino"]
    debe(len(enc) == 2 and {x["proveedor"] for x in enc} == {"PLASTIFAR SA", "FUNDAS RODRIGUEZ"} and all(x["estado"] == "esperado" and x["viaje_id"] for x in enc),
         "la agenda de la TV: PLASTIFAR y FUNDAS «en camino», esperados, con su viaje")
    pl = [x for x in enc if x["proveedor"] == "PLASTIFAR SA"][0]
    debe(pl["avisado_hora"] == "13:05" and pl["llegada_hora"] == v1["llegada_hora"] and pl["ordenes"] == ["10102400", "10102401"] and pl["productos"][0]["nombre"] == "VASO #7" and pl["franja"] == 1,
         "con la hora del aviso, la llegada estimada, las OC y la mercancía, en la franja 12–14")
    debe([o["orden"] for o in pl["ocs_detalle"]] == ["10102400", "10102401"] and pl["ocs_detalle"][1]["productos"][0]["nombre"] == "BANDEJA #1",
         "02/11: ocs_detalle trae cada OC del viaje con sus productos, para la ventana del detalle de la TV")
    debe(d["oc_emitidas"] and d["oc_emitidas"][0]["proveedor"] == "FUNDAS RODRIGUEZ" and d["oc_emitidas"][0]["con_plazo"] and d["oc_emitidas"][0]["hasta"] == 2 and any(not o["con_plazo"] for o in d["oc_emitidas"]),
         "«OC emitidas»: FUNDAS primero con «posible llegada en 0–2 días» (plazo 0.75–13.5 menos 11 de edad); PLASTIFAR sin plazo conocido")
    cp = app.test_client()
    cp.get("/app/dev")
    html = cp.get("/app/").get_data(as_text=True)
    debe("Preparar la llegada" in html and ("/app/viaje/" + v1["viaje_id"]) in html and "2 OC" in html, "el inicio de Pedro: «Preparar la llegada · PLASTIFAR SA · 2 OC»")
    r = cp.get("/app/viaje/" + v1["viaje_id"])
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and 'data-viaje="%s"' % v1["viaje_id"] in html and "VASO #7" in html and "BANDEJA #1" in html and "Cancelar el viaje" in html and 'data-atras="/app/"' in html,
         "la página del viaje: las OC con su mercancía, «Cancelar el viaje» en Más acciones, atrás = inicio")
    debe(cp.get("/app/viaje/no-existe").status_code == 404, "un viaje que no existe: 404")

    print("\n5. El turno del QR cumple el viaje")
    reloj.t = datetime(2026, 10, 28, 13, 40, tzinfo=TZ)
    r = c.post(u101, data={"envio_id": str(uuid.uuid4()), "chofer": "Juan Paulino", "placa": "L421883", "placa_motivo": "", "placa_motivo_texto": "", "factura": "9054131", "sitio_web": "", "proveedor_id": "41",
                           "fotos": [(io.BytesIO(JPG), "f.jpg")]}, content_type="multipart/form-data", environ_base={"REMOTE_ADDR": "10.1.0.11"})
    debe(r.status_code == 201 and alm.viaje(v1["viaje_id"])["estado"] == "en_camino", "un turno de otro proveedor (MIDA) no cumple el viaje de PLASTIFAR")
    r = c.post(u101, data={"envio_id": str(uuid.uuid4()), "chofer": "Ramón Peña", "placa": "L421884", "placa_motivo": "", "placa_motivo_texto": "", "factura": "9054132", "sitio_web": "", "proveedor_id": "8",
                           "fotos": [(io.BytesIO(JPG), "f.jpg")]}, content_type="multipart/form-data", environ_base={"REMOTE_ADDR": "10.1.0.12"})
    tid = r.get_json()["turno"]["id"]
    vv = alm.viaje(v1["viaje_id"])
    debe(r.status_code == 201 and vv["estado"] == "llego" and vv["turno_id"] == tid and alm.obtener(tid)["viaje_id"] == v1["viaje_id"], "el turno de PLASTIFAR cumple el viaje: llegó, con su turno")
    debe(not rav.eventos_abiertos(tipo="viaje.en_camino", entidad_id=v1["viaje_id"]), "el aviso del viaje se cierra")
    d = c.get("/pantalla/101-" + cod_tv["101"] + "/datos").get_json()
    pl = [x for fr in d["agenda"]["franjas"] for x in fr["esperados"] if x["proveedor"] == "PLASTIFAR SA"][0]
    debe(pl["origen"] == "en_camino" and pl["estado"] == "llego" and pl["hora_llegada"] == "13:40", "en la TV: PLASTIFAR en camino → llegó 13:40")
    html = cp.get("/app/turno/" + tid).get_data(as_text=True)
    debe('data-viaje="%s"' % v1["viaje_id"] in html and "13:05" in html and "10102400, 10102401" in html, "la página del turno dice que avisó a las 13:05 con las dos OC")

    print("\n6. Cancelar y vencer")
    r = ch.post("/oc/" + fundas + "/cancelar", environ_base={"REMOTE_ADDR": "10.9.0.2"})
    debe(r.status_code == 200 and r.get_json()["viaje"]["estado"] == "cancelado" and alm.viaje(vf["viaje_id"])["cancelado_por"] == "chofer", "el chofer cancela su aviso")
    debe(ch.post("/oc/" + fundas + "/cancelar", environ_base={"REMOTE_ADDR": "10.9.0.2"}).status_code == 400, "cancelar dos veces: 400")
    d = c.get("/pantalla/101-" + cod_tv["101"] + "/datos").get_json()
    debe(not any(x["proveedor"] == "FUNDAS RODRIGUEZ" and x["origen"] == "en_camino" for fr in d["agenda"]["franjas"] for x in fr["esperados"]), "un viaje cancelado sale de la agenda")
    reloj.t = datetime(2026, 10, 28, 14, 0, tzinfo=TZ)
    r = ch.post("/oc/" + fundas, data={"manual": "30"}, environ_base={"REMOTE_ADDR": "10.9.0.3"})
    vf2 = r.get_json()["viaje"]
    debe(r.status_code == 201 and vf2["viaje_id"] != vf["viaje_id"] and vf2["estado"] == "en_camino", "después de cancelar, un aviso nuevo es otro viaje")
    tokp = re.search(r'name="csrf" (?:value|content)="([0-9a-f]+)"', cp.get("/app/").get_data(as_text=True)).group(1)
    r = cp.post("/app/viaje/%s/cancelar" % vf2["viaje_id"], data={"csrf": tokp})
    debe(r.status_code == 302 and alm.viaje(vf2["viaje_id"])["estado"] == "cancelado" and alm.viaje(vf2["viaje_id"])["cancelado_por"] == "7", "el encargado cancela desde la mini app")
    r = ch.post("/oc/" + fundas, data={"manual": "mas"}, environ_base={"REMOTE_ADDR": "10.9.0.4"})
    vf3 = r.get_json()["viaje"]
    reloj.t = datetime(2026, 10, 28, 18, 59, tzinfo=TZ)
    debe(viajes.vencer() == 0 and alm.viaje(vf3["viaje_id"])["estado"] == "en_camino", "a las 18:59 (cierre 17:00 + 2 h no cumplidas) nada vence")
    reloj.t = datetime(2026, 10, 28, 19, 1, tzinfo=TZ)
    debe(viajes.vencer() == 1 and alm.viaje(vf3["viaje_id"])["estado"] == "vencido", "a las 19:01 el viaje sin turno vence")
    ev = [e for e in rav.eventos_abiertos(tipo="etapa.excepcion") if e["entidad_id"] == vf3["viaje_id"]]
    debe(len(ev) == 1 and "FUNDAS RODRIGUEZ no llegó" in rav.avisos_de(ev[0]["evento_id"])[0]["texto"] and {a["destinatario_id"] for a in rav.avisos_de(ev[0]["evento_id"])} == {"20"},
         "y avisa «no llegó» a Compras (etapa.excepcion, E3), no al almacén")
    d = c.get("/pantalla/101-" + cod_tv["101"] + "/datos").get_json()
    fu = [x for fr in d["agenda"]["franjas"] for x in fr["esperados"] if x["proveedor"] == "FUNDAS RODRIGUEZ"]
    debe(fu and fu[0]["origen"] == "en_camino" and fu[0]["estado"] == "no_vino", "en la TV queda como «no vino»")

    print("\n8. Los enlaces llegan al WMS solos: al publicar las esperadas, por sincronizar, y el QR público")
    r = api("post", "/api/v1/proveedores", json={"almacen": "202", "proveedores": [{"id": "8", "nombre": "PLASTIFAR SA", "ocs": 1, "lineas": 1, "unidades": 10,
                                                                                   "esperadas": [{"orden": "20200900", "fecha": "2026-10-27", "dias": 1, "productos": [], "mas": 0}]}]})
    j = r.get_json()
    debe(r.status_code == 200 and "20200900" in j["enlaces"] and j["enlaces"]["20200900"].startswith("http://127.0.0.1:8080/oc/20200900-"), "al recibir las esperadas del 202 el servicio crea el enlace de cada OC y devuelve los que nacen")
    e202 = alm.oc_enlace_por("20200900", codigo_de(j["enlaces"]["20200900"]))
    debe(e202 and e202["impreso_en"] is None and e202["impreso_por"] == "", "ese enlace existe pero nadie lo ha impreso todavía")
    s = api("post", "/api/v1/sincronizar", json={"cola": {}, "cursor": 0, "limite": 5}).get_json()
    cop = [x for x in ext["recepcion"].cambios_pendientes(1000) if x["tipo"] == "oc.enlace" and x["datos"]["orden"] == "20200900"]
    debe("oc_enlaces" not in s and len(cop) == 1 and cop[0]["datos"]["url"] == j["enlaces"]["20200900"] and cop[0]["datos"]["almacen"] == "202",
         "sincronizar ya no manda {almacén: {orden: url}}: la dirección viaja una sola vez como copia oc.enlace y el WMS la guarda en WMS_OC_Enlaces")
    from puente import Puente
    pu = Puente(alm, tmp / "drive", recepcion=ext["recepcion"], base_url="http://127.0.0.1:8080", identidad=ids)
    (tmp / "drive" / "proveedores" / "203.json").write_text(json.dumps({"almacen": "203", "generado": "2026-10-28T14:00:00Z", "proveedores": [
        {"id": "8", "nombre": "PLASTIFAR SA", "ocs": 1, "lineas": 1, "unidades": 5, "esperadas": [{"orden": "20300950", "fecha": "2026-10-27", "dias": 1, "productos": [], "mas": 0}]},
        {"id": "26", "nombre": "MEGAPLAX , SRL", "ocs": 0, "lineas": 0, "unidades": 0, "esperadas": None}]}), encoding="utf-8")
    debe(pu.procesar_proveedores() == 2 and "20300950" in alm.oc_enlaces_vigentes().get("203", {}), "por DRIVE también: el puente crea el enlace de cada OC esperada al aplicar proveedores/<almacén>.json (el hueco del 28/10)")
    pu.par = Parametros(cfg.parametros_dir)                 # el puente del banco nace sin parámetros; estado/avisos.json los necesita
    (tmp / "drive" / "estado").mkdir(parents=True, exist_ok=True)
    pu.exportar_avisos()
    debe(json.loads((tmp / "drive" / "estado" / "avisos.json").read_text(encoding="utf-8")).get("base_url") == "http://127.0.0.1:8080",
         "30/10: estado/avisos.json lleva la dirección del servicio (base_url): el WMS la guarda y arma con ella los enlaces de las OC")
    cop = [x for x in ext["recepcion"].cambios_pendientes(1000) if x["tipo"] == "oc.enlace" and x["datos"]["orden"] == "20300950"]
    debe(len(cop) == 1 and cop[0]["datos"]["url"].startswith("http://127.0.0.1:8080/oc/20300950-") and "oc_enlaces" not in json.dumps(pu.exportar_avisos() or {}),
         "y la dirección sale como copia oc.enlace (estado/avisos.json ya no lleva la lista)")
    r = ch.get("/oc/%s/qr.png" % dir("10102400"), environ_base={"REMOTE_ADDR": "10.9.0.7"})
    debe(r.status_code == 200 and r.mimetype == "image/png" and r.data[:8] == b"\x89PNG\r\n\x1a\n", "el QR del enlace como PNG público (lo carga el navegador de Compras al imprimir)")
    debe(ch.get("/oc/zzzzzzzzzzzz/qr.png", environ_base={"REMOTE_ADDR": "10.9.0.7"}).status_code == 404, "sin el código, 404")

    print("\n9. La OC impresa con su QR (la abre el WMS)")
    r = ch.get("/oc/%s/imprimir" % dir("10102400"), environ_base={"REMOTE_ADDR": "10.9.0.8"})
    html = r.get_data(as_text=True)
    debe(r.status_code == 200 and "Formulario para recibir orden de compra" in html and "10102400" in html and "PLASTIFAR SA" in html and "VASO #7" in html
         and 'src="data:image/png;base64,iVBOR' in html and enl["10102400"]["url"] in html and "D PLASTICOS EDISON SRL" in html,
         "la OC impresa como la hoja del SIC: título, empresa, número, proveedor, líneas (sin SIC, lo esperado), el QR inline y la dirección escrita")
    debe("Recibido por:" in html and "Ordenado" in html and "Diferencia" not in html and "FACTURA DEL PROVEEDOR" not in html and "No asegura turno" in html and "window.print()" in html,
         "con ID, artículo, descripción, cajas y ordenado (sin casillas para recibir ni factura: 28/10), las firmas, las instrucciones para el chofer y el botón de imprimir")
    debe(ch.get("/oc/zzzzzzzzzzzz/imprimir", environ_base={"REMOTE_ADDR": "10.9.0.8"}).status_code == 404, "sin el código, 404")

    print("\n10. 29/10: el código al azar, la huella, la revocación y la orden ya recibida")
    from base_sql import conectar
    with conectar(base_sql) as con:
        fila = con.uno("SELECT * FROM {t}.oc_enlace WHERE orden_id = '10102400'")
    debe("codigo" not in fila and len(fila["codigo_hash"]) == 64 and fila["codigo_hash"] == hashlib.sha256(enl["10102400"]["codigo"].encode()).hexdigest() and fila["revocaciones"] == 0,
         "en la base queda solo la huella SHA-256 del código (secrets.token_urlsafe(12)); la dirección la conserva el WMS")
    r = api("post", "/api/v1/oc/revocar", json={"almacen": "101", "orden": "10102400", "usuario": "carla"})
    nuevo = r.get_json()["enlace"]
    debe(r.status_code == 200 and nuevo["codigo"] != enl["10102400"]["codigo"] and nuevo["url"] == "http://127.0.0.1:8080/oc/10102400-" + nuevo["codigo"] and nuevo["revocaciones"] == 1,
         "revocar desde el WMS: nace otro código para la misma OC")
    debe(ch.get("/oc/" + dir("10102400"), environ_base=ip).status_code == 404 and ch.get("/oc/10102400-" + nuevo["codigo"], environ_base=ip).status_code == 200, "el QR viejo deja de abrir al instante; el nuevo abre")
    cop = [x for x in ext["recepcion"].cambios_pendientes(1000) if x["tipo"] == "oc.enlace" and x["datos"]["orden"] == "10102400"]
    debe(len(cop) == 2 and cop[-1]["datos"]["url"] == nuevo["url"] and cop[-1]["datos"]["revocado"] and cop[-1]["datos"]["revocaciones"] == 1, "y la copia oc.enlace lleva la dirección nueva al WMS, marcada como revocación")
    enl["10102400"]["codigo"] = nuevo["codigo"]
    debe(api("post", "/api/v1/oc/revocar", json={"almacen": "101", "orden": "999999", "usuario": "carla"}).status_code == 400, "revocar una OC sin enlace: 400")
    (tmp / "drive" / "decisiones").mkdir(parents=True, exist_ok=True)
    (tmp / "drive" / "decisiones" / "k1.json").write_text(json.dumps({"accion": "oc_revocar", "almacen": "101", "id": "10102401", "usuario": "7", "clave": "k1"}), encoding="utf-8")
    debe(pu.procesar_decisiones() == 1 and pu._decisiones["k1"]["ok"] and pu._decisiones["k1"]["enlace"]["url"].startswith("http://127.0.0.1:8080/oc/10102401-"),
         "por DRIVE: el puente revoca (decisiones/<clave>.json, accion oc_revocar) y deja la dirección nueva en el resultado")
    debe(ch.get("/oc/" + dir("10102401"), environ_base=ip).status_code == 404, "el QR viejo de la 10102401 tampoco abre ya")
    enl["10102401"]["codigo"] = pu._decisiones["k1"]["enlace"]["codigo"]

    class SicRecibida:            # un SIC de mentira que da la 10102401 por recibida completa
        disponible = True

        def oc_detalle(self, orden):
            return [{"articulo": "1248", "descripcion": "BANDEJA #1", "cantidad": 300.0, "oferta": 0.0, "cajas": 0, "umb": "PAQUETE", "recibido": 300.0, "fecha": "2026-10-25", "sucursal": "101", "estado": "Abierta"}] if str(orden) == "10102401" else []

        def proveedor(self, pid):
            return {}
    viajes.sic = SicRecibida()
    r = ch.get("/oc/" + dir("10102401"), environ_base=ip)
    debe(r.status_code == 200 and "Esta orden ya fue recibida" in r.get_data(as_text=True) and "Voy de camino" not in r.get_data(as_text=True), "la OC recibida completa en el SIC: «Esta orden ya fue recibida», sin el botón")
    debe(ch.post("/oc/" + dir("10102401"), data={"manual": "30"}, environ_base=ip).status_code == 400, "y no se puede avisar con ella")
    r = ch.get("/oc/" + dir("10102400"), environ_base=ip)
    debe(r.status_code == 200 and "Voy de camino" in r.get_data(as_text=True), "la 10102400 sigue abierta (el SIC de mentira no la conoce): la página normal")
    viajes.sic = None

    print("\n11. C9 (29/10): dos camiones del mismo proveedor el mismo día")
    reloj.t = datetime(2026, 10, 29, 9, 0, tzinfo=TZ)
    lista3 = json.loads(json.dumps(lista))
    lista3[0]["esperadas"].append({"orden": "10102402", "fecha": "2026-10-29", "dias": 0, "productos": [{"articulo": "1700", "nombre": "PLATO #9", "cantidad": 200, "umb": "UNIDAD"}], "mas": 0})
    j = api("post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": lista3}).get_json()
    enl["10102402"] = {"codigo": codigo_de(j["enlaces"]["10102402"]), "url": j["enlaces"]["10102402"]}
    ipA, ipB = {"REMOTE_ADDR": "10.9.2.1"}, {"REMOTE_ADDR": "10.9.2.2"}
    r = ch.post("/oc/" + dir("10102400"), data={"manual": "60"}, environ_base=ipA)
    va = r.get_json()["viaje"]
    debe(r.status_code == 201 and va["ordenes"] == ["10102400"], "el camión A avisa a las 09:00 con la OC 10102400")
    reloj.t += timedelta(minutes=10)
    html = ch.get("/oc/" + dir("10102401"), environ_base=ipB).get_data(as_text=True)
    debe('id="formulario" class=""' in html and "Voy de camino" in html, "otro chofer abre la OC 10102401 diez minutos después: ve el formulario, no el aviso del camión A")
    r = ch.post("/oc/" + dir("10102401"), data={"manual": "30"}, environ_base=ipB)
    vb = r.get_json()["viaje"]
    debe(r.status_code == 201 and vb["viaje_id"] != va["viaje_id"] and vb["ordenes"] == ["10102401"], "su aviso es otro viaje: otra OC desde otro teléfono en menos de 30 min no se junta (antes se juntaba)")
    html = ch.get("/oc/" + dir("10102400"), environ_base=ipA).get_data(as_text=True)
    debe("Avisado" in html and "09:00" in html and 'id="formulario" class="oculto"' in html, "el chofer A vuelve a abrir su OC y ve su aviso de las 09:00, no el del otro")
    reloj.t += timedelta(minutes=5)
    r = ch.post("/oc/" + dir("10102402"), data={"manual": "60"}, environ_base=ipA)
    debe(r.status_code == 200 and r.get_json()["viaje"]["viaje_id"] == va["viaje_id"] and sorted(r.get_json()["viaje"]["ordenes"]) == ["10102400", "10102402"],
         "el chofer A escanea otra OC desde el mismo teléfono: se junta a su viaje (mismo camión)")
    e = c.get(u101 + "/empresas?q=plast", environ_base={"REMOTE_ADDR": "10.1.0.30"}).get_json()["empresas"][0]
    debe(e["id"] == "8" and [x["ordenes"] for x in e["en_camino"]] == [["10102400", "10102402"], ["10102401"]] and e["en_camino"][0]["avisado_hora"] == "09:00" and "viaje_id" not in json.dumps(e),
         "la puerta sabe que PLASTIFAR avisó dos viajes y con qué OC (sin ids): le pregunta al chofer cuál trae")
    debe("en_camino" not in c.get(u101 + "/empresas?q=mida", environ_base={"REMOTE_ADDR": "10.1.0.30"}).get_json()["empresas"][0], "un proveedor sin aviso no trae la pregunta")

    def turno(chofer, placa, factura, ip, **extra):
        d = {"envio_id": str(uuid.uuid4()), "chofer": chofer, "placa": placa, "placa_motivo": "", "placa_motivo_texto": "", "factura": factura, "sitio_web": "", "proveedor_id": "8",
             "fotos": [(io.BytesIO(JPG), "f.jpg")]}
        d.update(extra)
        return c.post(u101, data=d, content_type="multipart/form-data", environ_base={"REMOTE_ADDR": ip})

    reloj.t = datetime(2026, 10, 29, 10, 40, tzinfo=TZ)
    r = turno("Ramón Peña", "L500001", "9060001", "10.1.0.31", ocs=["10102401"])
    t1 = r.get_json()["turno"]["id"]
    debe(r.status_code == 201 and alm.obtener(t1)["viaje_id"] == vb["viaje_id"] and alm.viaje(vb["viaje_id"])["estado"] == "llego" and alm.viaje(vb["viaje_id"])["ligado_por"] == "puerta:oc"
         and alm.viaje(va["viaje_id"])["estado"] == "en_camino" and alm.obtener(t1)["ocs_declaradas"] == ["10102401"],
         "el camión B llega primero y marca la OC 10102401: cumple SU viaje (el de las 09:10), no el más viejo; el del camión A sigue en camino")
    ev = [x for x in rav.eventos_abiertos(tipo="turno.nuevo") if x["entidad_id"] == t1]
    debe(ev and "OC 10102401" in rav.avisos_de(ev[0]["evento_id"])[0]["texto"], "el aviso del turno a los ALMACEN dice qué OC declaró")
    r = turno("Luis Soto", "L500002", "9060002", "10.1.0.32", ocs_ninguna="1")
    t2 = r.get_json()["turno"]["id"]
    debe(r.status_code == 201 and not alm.obtener(t2)["viaje_id"] and alm.obtener(t2)["sin_oc_declarada"] and alm.viaje(va["viaje_id"])["estado"] == "en_camino",
         "un tercer camión de PLASTIFAR que dice no traer ninguna de las OC avisadas no cumple ningún viaje")
    cp.get("/app/dev")                                       # la sesión de la mini app es del día: Pedro entra de nuevo el 29/10
    tokp = re.search(r'name="csrf" (?:value|content)="([0-9a-f]+)"', cp.get("/app/").get_data(as_text=True)).group(1)
    cp.post("/app/turno/%s/atender" % t2, data={"csrf": tokp})
    html = cp.get("/app/turno/" + t2).get_data(as_text=True)
    debe('data-viajes-alternativos="1"' in html and 'data-ocs-declaradas="ninguna"' in html and va["viaje_id"] in html and "09:00" in html and "Cambiar el viaje" in html,
         "en la pantalla del turno el encargado ve que el chofer dijo «ninguna» y el viaje de las 09:00 como alternativa")
    r = cp.post("/app/turno/%s/viaje" % t2, data={"csrf": tokp, "viaje_id": va["viaje_id"]})
    vA = alm.viaje(va["viaje_id"])
    debe(r.status_code == 302 and alm.obtener(t2)["viaje_id"] == va["viaje_id"] and vA["estado"] == "llego" and vA["turno_id"] == t2 and vA["ligado_por"] == "7",
         "el encargado liga el turno al viaje del camión A: llegó, con ese turno, y queda quién lo decidió")
    html = cp.get("/app/turno/" + t2).get_data(as_text=True)
    debe(('data-viaje="%s"' % va["viaje_id"]) in html and "el de ahora" in html and 'data-viajes-alternativos="0"' in html, "la pantalla lo muestra ligado y sin más alternativas")
    r = cp.post("/app/turno/%s/viaje" % t2, data={"csrf": tokp, "viaje_id": ""})
    vA = alm.viaje(va["viaje_id"])
    debe(r.status_code == 302 and not alm.obtener(t2)["viaje_id"] and vA["estado"] == "en_camino" and vA["turno_id"] is None and vA["ligado_por"] == "",
         "y lo deshace: el viaje vuelve a en camino para que otro camión lo cumpla")
    r = cp.post("/app/turno/%s/viaje" % t2, data={"csrf": tokp, "viaje_id": vb["viaje_id"]})
    debe(r.status_code == 302 and not alm.obtener(t2)["viaje_id"] and "camino" in r.headers.get("Location", ""), "un viaje que ya llegó (el del camión B) no se puede ligar")
    r = turno("Ana Mena", "L500003", "9060003", "10.1.0.33")
    t3 = r.get_json()["turno"]["id"]
    debe(alm.obtener(t3)["viaje_id"] == va["viaje_id"] and alm.viaje(va["viaje_id"])["ligado_por"] == "puerta:proveedor", "un camión que no contesta la pregunta cumple el más viejo del proveedor, como antes (ligado_por = puerta:proveedor)")
    # 02/11: sin aviso previo, la puerta igual ofrece las últimas 5 OC abiertas de la empresa y lo marcado llega al turno y a la TV
    e = c.get(u101 + "/empresas?q=plast", environ_base={"REMOTE_ADDR": "10.1.0.34"}).get_json()["empresas"][0]
    debe("en_camino" not in e and [o["orden"] for o in e["ocs"]] == ["10102402", "10102400", "10102401"] and e["ocs"][0]["fecha"] == "2026-10-29",
         "sin viajes en camino, la puerta ofrece las OC abiertas de PLASTIFAR, la más nueva primero (hasta 5)")
    debe("ocs" not in c.get(u101 + "/empresas?q=mida", environ_base={"REMOTE_ADDR": "10.1.0.34"}).get_json()["empresas"][0], "una empresa sin OC abiertas no trae la pregunta")
    r = turno("Rosa Gil", "L500004", "9060004", "10.1.0.35", ocs=["10102402"])
    t4 = r.get_json()["turno"]["id"]
    debe(r.status_code == 201 and alm.obtener(t4)["ocs_declaradas"] == ["10102402"] and not alm.obtener(t4)["viaje_id"], "el chofer marca la OC 10102402 sin haber avisado: el turno la guarda y no cumple ningún viaje")
    d = c.get("/pantalla/101-" + cod_tv["101"] + "/datos").get_json()
    t4_tv = [x for x in d["en_espera"] if x["numero"] == alm.obtener(t4)["numero"]][0]
    debe(t4_tv["ocs"] == ["10102402"] and [o["orden"] for o in t4_tv["ocs_detalle"]] == ["10102402"] and t4_tv["ocs_detalle"][0]["productos"][0]["nombre"] == "PLATO #9" and t4_tv["chofer"] == "Rosa Gil",
         "en la TV el turno trae la OC marcada con sus productos (solo esa), el chofer y la placa")
    cp.post("/app/turno/%s/atender" % t4, data={"csrf": tokp})
    html = cp.get("/app/turno/" + t4).get_data(as_text=True)
    debe('data-ocs-puerta="10102402"' in html and "Trae la OC" in html, "la pantalla del turno dice qué OC marcó en la puerta aunque no haya viaje")
    # 02/11: la OC que el WMS mandó sin mercancía (su ventana de días la dejó fuera) toma las líneas del SIC al escanearla, al avisar y en la TV
    lista4 = json.loads(json.dumps(lista3))
    lista4[0]["esperadas"].append({"orden": "10102403", "fecha": "2026-10-20", "dias": 9, "productos": [], "mas": 0})
    api("post", "/api/v1/proveedores", json={"almacen": "101", "proveedores": lista4})
    cop = [x for x in ext["recepcion"].cambios_pendientes(2000) if x["tipo"] == "oc.enlace" and x["datos"]["orden"] == "10102403"][-1]["datos"]
    dir403 = "10102403-" + codigo_de(cop["url"])

    class SicConLineas:
        disponible = True

        def oc_detalle(self, orden):
            return [{"articulo": "1800", "descripcion": "CUBO 5 GAL", "cantidad": 40.0, "oferta": 0.0, "cajas": 0, "umb": "UNIDAD", "recibido": 10.0, "fecha": "2026-10-20", "sucursal": "101", "estado": "Abierta"}] if str(orden) == "10102403" else []

        def proveedor(self, pid):
            return {}
    viajes.sic = SicConLineas()
    reloj.t = datetime(2026, 10, 29, 11, 30, tzinfo=TZ)
    html = ch.get("/oc/" + dir403, environ_base={"REMOTE_ADDR": "10.9.2.7"}).get_data(as_text=True)
    debe("CUBO 5 GAL" in html and "Voy de camino" in html, "la página del chofer muestra la mercancía de la OC desde el SIC cuando el WMS no la mandó")
    r = ch.post("/oc/" + dir403, data={"manual": "30"}, environ_base={"REMOTE_ADDR": "10.9.2.7"})
    v4 = r.get_json()["viaje"]
    oc4 = alm.viaje(v4["viaje_id"])["ocs"][0]["productos"]
    debe(r.status_code == 201 and oc4["productos"][0]["nombre"] == "CUBO 5 GAL" and oc4["productos"][0]["cantidad"] == 30, "y el viaje guarda esas líneas con lo que falta por entregar (40 − 10 = 30): la TV y el provisional las ven")
    r = turno("Pablo Brea", "L500005", "9060005", "10.1.0.36", ocs=["10102403"])
    t5 = r.get_json()["turno"]["id"]
    t5_tv = [x for x in c.get("/pantalla/101-" + cod_tv["101"] + "/datos").get_json()["en_espera"] if x["numero"] == alm.obtener(t5)["numero"]][0]
    debe(t5_tv["ocs_detalle"] and t5_tv["ocs_detalle"][0]["productos"][0]["nombre"] == "CUBO 5 GAL", "en la TV, el turno que marcó esa OC también trae las líneas del SIC")
    viajes.sic = None
    reloj.t = datetime(2026, 10, 28, 19, 1, tzinfo=TZ)

    print("\n7. Límites y lo que no se guarda")
    for i in range(cfg.lim_envios_min):
        ch.post("/oc/" + dir("10102401"), data={"manual": "30"}, environ_base={"REMOTE_ADDR": "10.9.0.9"})
    debe(ch.post("/oc/" + dir("10102401"), data={"manual": "30"}, environ_base={"REMOTE_ADDR": "10.9.0.9"}).status_code == 429, "demasiados avisos desde el mismo teléfono: 429")
    debe(alm.viaje(v1["viaje_id"])["huella"] != "10.9.0.1" and len(alm.viaje(v1["viaje_id"])["huella"]) == 20, "la IP del chofer queda solo como huella")

print()
if fallas:
    print("BANCO DE VIAJES: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE VIAJES: todo en orden")
