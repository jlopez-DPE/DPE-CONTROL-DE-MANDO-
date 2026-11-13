# -*- coding: utf-8 -*-
"""
banco_turnos.py - El banco del servicio de turnos.

Corre la aplicación de verdad (Flask, sin red: con su cliente de prueba) sobre
un SQLite temporal y con un reloj que se mueve a mano. Lo que garantiza:

  1. Las validaciones dicen lo mismo que los casos compartidos con el WMS.
  2. El formulario solo existe con el código de la puerta.
  3. Un envío válido da turno con número y hora; los números van por puerta y
     día, sin repetirse aunque lleguen 20 a la vez, y vuelven a 1 al otro día.
  4. Un reintento con el mismo envio_id devuelve el mismo turno.
  5. Sin documento de factura, placa vacía sin motivo, placa y motivo juntos, «Otro» sin
     texto, sin fotos, algo que no es imagen, foto o envío demasiado grandes:
     todo rechazado en el servidor.
  6. Límites por IP: envíos por minuto y por hora, aperturas del formulario.
  7. La API exige la clave; sin clave configurada, nada pasa; las claves
     erradas repetidas bloquean la IP un minuto.
  8. La entrega al WMS es única: confirmar dos veces con el mismo wms_id no
     cambia nada, con otro es 409.
  9. Las fotos se bajan íntegras (sha256) y se retiran del servicio pasados los
     días de retención.
 10. El log no lleva nombre, placa ni factura.

Correr:  turnos\\.venv\\Scripts\\python turnos\\banco_turnos.py
"""
import hashlib
import io
import json
import logging
import shutil
import sys
import tempfile
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import validar as V                     # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema   # noqa: E402
ARMADOS = 0
from almacen import TZ, Almacen         # noqa: E402
from config import Config               # noqa: E402
from servicio import crear_app          # noqa: E402
from sic_lectura import SIC                                  # noqa: E402  un SIC de mentira vacío: nada sale al SIC real

fallas = []
CLAVE = "clave-de-prueba-" + uuid.uuid4().hex
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 600
PNG = b"\x89PNG\r\n\x1a\n" + b"\x01" * 600
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x02" * 600


def debe(condicion, mensaje):
    print(("  ok  " if condicion else "  FALLO: ") + mensaje)
    if not condicion:
        fallas.append(mensaje)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 14, 8, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t

    def mas(self, **kw):
        self.t += timedelta(**kw)


tmp = Path(tempfile.mkdtemp(prefix="banco_turnos_"))


def armar(**extra):
    base = {"TURNOS_API_CLAVE": CLAVE, "TURNOS_FOTO_MAX_MB": "0.01", "TURNOS_ENVIO_MAX_MB": "0.05"}
    base.update(extra)
    cfg = Config(ruta_env=tmp / "no-existe.env", extra=base, usar_entorno=False)
    reloj = Reloj()
    # Corte 2: cada armado tiene sus propias tablas en Recepcion_pruebas (prefijo p_bturnos_N_).
    global ARMADOS
    ARMADOS += 1
    sql = base_de_pruebas("bturnos_%d" % ARMADOS, cfg.base)
    preparar_esquema(sql, reiniciar=True)
    alm = Almacen(sql, reloj=reloj)
    app = crear_app(cfg, alm, sic=SIC(consultar=lambda sql: []))   # 02/11: sin esto tomaba el SIC real
    codigos = {p["puerta"]: p["codigo"] for p in alm.asegurar_puertas(cfg.puertas)}
    return cfg, reloj, alm, app.test_client(), codigos


def datos(**cambios):
    d = {"envio_id": str(uuid.uuid4()), "chofer": "Juan Paulino", "placa": "L421883", "placa_motivo": "",
         "placa_motivo_texto": "", "factura": "90541310", "sitio_web": ""}
    d.update(cambios)
    return d


def enviar(cliente, url, campos, fotos=(JPG,), ip="10.0.0.1"):
    cuerpo = dict(campos)
    cuerpo["fotos"] = [(io.BytesIO(f), "f%d.jpg" % i) for i, f in enumerate(fotos)]
    return cliente.post(url, data=cuerpo, content_type="multipart/form-data", environ_base={"REMOTE_ADDR": ip})


def api(cliente, metodo, ruta, clave=CLAVE, ip="10.0.0.9", **kw):
    h = {"X-Turnos-Clave": clave} if clave is not None else {}
    return getattr(cliente, metodo)(ruta, headers=h, environ_base={"REMOTE_ADDR": ip}, **kw)


try:
    print("1. Las validaciones dicen lo que dicen los casos compartidos")
    casos = json.loads((AQUI / "casos_validacion.json").read_text(encoding="utf-8"))
    malos = []
    for c in casos["factura"]:
        valor, err = V.validar_factura(c["entrada"])
        if (err is None) != c["ok"] or (c["ok"] and valor != c["valor"]):
            malos.append(c["entrada"])
    debe(not malos, "documento de factura: %d casos (fallan: %s)" % (len(casos["factura"]), malos or "ninguno"))
    malos = [c["entrada"] for c in casos["clave_factura"] if V.clave_factura(c["entrada"]) != c["clave"]]
    debe(not malos, "clave de la factura: %d casos reales (fallan: %s)" % (len(casos["clave_factura"]), malos or "ninguno"))
    malos = []
    for c in casos["placa"]:
        r, err = V.validar_placa(c["placa"], c["motivo"], c["texto"])
        ok = not err
        if ok != c["ok"]:
            malos.append((c["placa"], c["motivo"], err))
        elif ok and (r["placa"] != c["placa_n"] or r["motivo"] != c["motivo_n"]
                     or ("texto_n" in c and r["motivo_texto"] != c["texto_n"])):
            malos.append((c["placa"], c["motivo"], r))
        elif not ok and c.get("error_en") not in err:
            malos.append((c["placa"], c["motivo"], err))
    debe(not malos, "placa: %d casos (fallan: %s)" % (len(casos["placa"]), malos or "ninguno"))
    debe(V.tipo_imagen(JPG) == "image/jpeg" and V.tipo_imagen(PNG) == "image/png"
         and V.tipo_imagen(WEBP) == "image/webp" and V.tipo_imagen(b"hola, no soy foto") is None,
         "el tipo de imagen sale de los primeros bytes")

    cfg, reloj, alm, c, cod = armar()
    u101 = "/t/101-" + cod["101"]
    u202 = "/t/202-" + cod["202"]

    print("\n2. El formulario solo existe con el código de la puerta")
    r = c.get(u101)
    debe(r.status_code == 200 and "Almacén 101".encode() in r.data, "con el código: 200 y dice «Almacén 101»")
    debe(r.headers.get("X-Content-Type-Options") == "nosniff" and "frame-ancestors 'none'" in
         r.headers.get("Content-Security-Policy", ""), "cabeceras de seguridad en la página")
    debe(b"cdn" not in r.data.lower() and b"https://" not in r.data, "la página no carga nada de afuera")
    debe(c.get("/t/101-zzzzzzzzzz").status_code == 404, "código equivocado: 404")
    debe(c.get("/t/101").status_code == 404, "sin código: 404")
    debe(c.get("/t/102-" + cod["101"]).status_code == 404, "el código de otra puerta: 404 (el 102 no está)")
    debe("102" not in cod and "204" not in cod, "puertas del corte: 101, 202 y 203")

    print("\n3. Turno con número y hora, por puerta y día")
    r = enviar(c, u101, datos())
    j = r.get_json()
    debe(r.status_code == 201 and j["turno"]["numero"] == 1 and j["turno"]["hora"] == "08:00",
         "primer envío: 201, turno 1, 08:00 (%s %s)" % (r.status_code, j))
    reloj.mas(minutes=3)
    j2 = enviar(c, u101, datos(factura="A31-006168"), fotos=(PNG, WEBP)).get_json()
    debe(j2["turno"]["numero"] == 2 and j2["turno"]["hora"] == "08:03", "segundo envío del 101: turno 2, 08:03")
    j3 = enviar(c, u202, datos(), ip="10.0.0.2").get_json()
    debe(j3["turno"]["numero"] == 1 and j3["turno"]["almacen"] == "202", "otra puerta empieza en 1")
    reloj.mas(days=1)
    j4 = enviar(c, u101, datos()).get_json()
    debe(j4["turno"]["numero"] == 1 and j4["turno"]["fecha"] == "2026-10-15", "al otro día el 101 vuelve a 1")
    reloj.mas(minutes=2)

    print("\n4. Un reintento no crea otro turno")
    d = datos()
    a = enviar(c, u101, d)
    b = enviar(c, u101, d)
    debe(a.status_code == 201 and b.status_code == 200 and b.get_json()["repetido"] is True,
         "mismo envio_id: 201 y luego 200 con repetido")
    debe(a.get_json()["turno"]["numero"] == b.get_json()["turno"]["numero"], "y el mismo número")
    reloj.mas(minutes=2)

    print("\n5. El servidor rechaza lo que no sirve")
    casos_malos = [
        ("sin documento de factura", datos(factura="  "), (JPG,), 400, "factura"),
        ("documento con caracteres raros", datos(factura="12;DROP"), (JPG,), 400, "factura"),
        ("placa vacía sin motivo", datos(placa=""), (JPG,), 400, "placa"),
        ("placa escrita como motivo", datos(placa="NO TIENE"), (JPG,), 400, "placa"),
        ("placa y motivo juntos", datos(placa_motivo="NO_TIENE"), (JPG,), 400, "placa"),
        ("«Otro» sin texto", datos(placa="", placa_motivo="OTRO"), (JPG,), 400, "placa_motivo_texto"),
        ("motivo fuera de la lista", datos(placa="", placa_motivo="CUALQUIERA"), (JPG,), 400, "placa_motivo"),
        ("sin foto", datos(), (), 400, "fotos"),
        ("algo que no es imagen", datos(), (b"%PDF-1.4 no es foto" * 10,), 415, "fotos"),
        ("foto de más de 10 KB (tope de esta prueba)", datos(), (JPG + b"\x00" * 12000,), 400, "fotos"),
        
        ("sin nombre", datos(chofer="  "), (JPG,), 400, "chofer"),
    ]
    for i, (nombre, campos, fotos, status, campo) in enumerate(casos_malos):
        r = enviar(c, u101, campos, fotos, ip="10.1.%d.1" % i)
        j = r.get_json() or {}
        debe(r.status_code == status and campo in j.get("error", {}).get("campos", {}),
             "%s: %d en «%s» (%s)" % (nombre, status, campo, r.status_code))
    r = enviar(c, u101, datos(), fotos=(JPG,) * 12, ip="10.3.0.1")
    debe(r.status_code == 201, "doce fotos: se aceptan (sin tope de cantidad por omisión)")
    _, _, _, ctope, codtope = armar(TURNOS_FOTOS_MAX="3")
    r = enviar(ctope, "/t/101-" + codtope["101"], datos(), fotos=(JPG,) * 4, ip="10.3.0.2")
    debe(r.status_code == 400 and "fotos" in r.get_json()["error"]["campos"],
         "con TURNOS_FOTOS_MAX=3, cuatro fotos se rechazan")
    r = enviar(c, u101, datos(placa="", placa_motivo="NO_SE_VE"), ip="10.2.0.1")
    debe(r.status_code == 201, "sin placa pero con motivo de la lista: se acepta")
    r = enviar(c, u101, datos(), fotos=(JPG + b"\x00" * 400000,), ip="10.2.0.2")
    debe(r.status_code == 413 and r.get_json()["error"]["codigo"] == "muy_grande", "envío de 400 KB: 413")
    r = enviar(c, u101, datos(sitio_web="http://spam"), ip="10.2.0.3")
    debe(r.status_code == 400, "campo trampa lleno: 400")
    r = enviar(c, u101, datos(envio_id="123"), ip="10.2.0.4")
    debe(r.status_code == 400, "envio_id que no es UUID: 400")
    r = enviar(c, "/t/101-zzzzzzzzzz", datos(), ip="10.2.0.5")
    debe(r.status_code == 404, "envío a un código equivocado: 404")

    print("\n6. Límites por IP")
    cfg6, reloj6, alm6, c6, cod6 = armar()
    u = "/t/203-" + cod6["203"]
    estados = [enviar(c6, u, datos(), ip="10.6.0.1").status_code for _ in range(7)]
    debe(estados[:6] == [201] * 6 and estados[6] == 429, "6 envíos por minuto pasan, el 7.º da 429 (%s)" % estados)
    r = enviar(c6, u, datos(), ip="10.6.0.1")
    debe(r.get_json()["error"].get("reintentar_en", 0) > 0, "el 429 dice en cuántos segundos reintentar")
    debe(enviar(c6, u, datos(), ip="10.6.0.2").status_code == 201, "otra IP no se ve afectada")
    reloj6.mas(seconds=61)
    debe(enviar(c6, u, datos(), ip="10.6.0.1").status_code == 201, "pasado el minuto, vuelve a pasar")
    hora = []
    for _ in range(35):
        reloj6.mas(seconds=61)
        hora.append(enviar(c6, u, datos(), ip="10.6.0.3").status_code)
    debe(hora.count(201) == 30 and hora[30] == 429, "por hora: 30 pasan y el siguiente da 429")
    form = [c6.get(u, environ_base={"REMOTE_ADDR": "10.6.0.4"}).status_code for _ in range(61)]
    debe(form[:60] == [200] * 60 and form[60] == 429, "60 aperturas del formulario por minuto; la 61.ª, 429")

    print("\n7. La API exige la clave")
    debe(api(c, "get", "/api/v1/turnos", clave=None).status_code == 401, "sin cabecera: 401")
    r1 = api(c, "get", "/api/v1/turnos", clave="otra")
    r2 = api(c, "get", "/api/v1/turnos", clave=None, ip="10.0.0.8")
    debe(r1.status_code == 401 and r1.get_json() == r2.get_json(), "clave errada: 401, mismo mensaje que sin clave")
    debe(api(c, "get", "/api/v1/salud").status_code == 200, "con la clave: 200")
    debe(api(c, "get", "/api/v1/salud", clave=CLAVE.upper()).status_code == 401, "la clave distingue mayúsculas")
    _, _, _, csin, _ = armar(TURNOS_API_CLAVE="")
    debe(api(csin, "get", "/api/v1/salud", clave="").status_code == 401
         and api(csin, "get", "/api/v1/salud", clave="x").status_code == 401,
         "sin clave configurada en el servicio, nada pasa")
    for _ in range(10):
        api(c, "get", "/api/v1/salud", clave="mal", ip="10.7.0.1")
    debe(api(c, "get", "/api/v1/salud", ip="10.7.0.1").status_code == 429,
         "10 claves erradas en un minuto bloquean esa IP, aun con la clave buena")
    reloj.mas(seconds=61)
    debe(api(c, "get", "/api/v1/salud", ip="10.7.0.1").status_code == 200, "un minuto después, vuelve a pasar")

    print("\n8. Entrega única al WMS")
    r = api(c, "get", "/api/v1/turnos?limite=100")
    lista = r.get_json()["turnos"]
    debe(r.status_code == 200 and len(lista) >= 5 and all(t["estado"] == "nuevo" for t in lista),
         "lista los nuevos (%d)" % len(lista))
    llegadas = [t["llegada"] for t in lista]
    debe(llegadas == sorted(llegadas), "en orden de llegada")
    debe(lista[0]["llegada"].endswith("-04:00"), "la hora va con -04:00")
    t = next(x for x in lista if len(x["fotos"]) == 2)
    debe(set(t) >= {"id", "puerta", "almacen", "numero", "fecha", "llegada", "chofer", "placa", "placa_motivo",
                    "placa_motivo_texto", "factura", "fotos", "estado"}, "el turno trae todos los campos")
    debe("ncf" not in t, "el turno ya no lleva NCF")
    bien = True
    for f in t["fotos"]:
        rf = api(c, "get", "/api/v1/turnos/%s/fotos/%s" % (t["id"], f["id"]))
        bien &= (rf.status_code == 200 and hashlib.sha256(rf.data).hexdigest() == f["sha256"] == rf.headers["X-Sha256"]
                 and rf.mimetype == f["tipo"])
    debe(bien, "las fotos llegan íntegras (sha256) y con su tipo")
    wms = str(uuid.uuid4())
    r = api(c, "post", "/api/v1/turnos/%s/confirmar" % t["id"], json={"wms_id": wms})
    debe(r.status_code == 200 and r.get_json()["estado"] == "entregado" and not r.get_json()["repetido"],
         "confirmar: 200, entregado")
    nuevos = [x["id"] for x in api(c, "get", "/api/v1/turnos?limite=100").get_json()["turnos"]]
    debe(t["id"] not in nuevos, "ya no sale entre los nuevos")
    r = api(c, "post", "/api/v1/turnos/%s/confirmar" % t["id"], json={"wms_id": wms})
    debe(r.status_code == 200 and r.get_json()["repetido"] is True, "reconfirmar con el mismo wms_id: 200 repetido")
    r = api(c, "post", "/api/v1/turnos/%s/confirmar" % t["id"], json={"wms_id": str(uuid.uuid4())})
    debe(r.status_code == 409 and r.get_json()["error"]["wms_id"] == wms, "con otro wms_id: 409 y dice cuál")
    debe(api(c, "post", "/api/v1/turnos/%s/confirmar" % t["id"], json={"wms_id": "x"}).status_code == 400,
         "wms_id que no es UUID: 400")
    debe(api(c, "post", "/api/v1/turnos/%s/confirmar" % uuid.uuid4(), json={"wms_id": wms}).status_code == 404,
         "turno que no existe: 404")
    entregados = api(c, "get", "/api/v1/turnos?estado=entregado").get_json()["turnos"]
    debe([x["id"] for x in entregados] == [t["id"]], "estado=entregado trae solo ese")
    debe(api(c, "get", "/api/v1/turnos?estado=raro").status_code == 400
         and api(c, "get", "/api/v1/turnos?limite=0").status_code == 400
         and api(c, "get", "/api/v1/turnos?puerta=102").status_code == 400, "parámetros inválidos: 400")
    solo202 = api(c, "get", "/api/v1/turnos?puerta=202").get_json()["turnos"]
    debe(solo202 and all(x["puerta"] == "202" for x in solo202), "filtra por puerta")
    r = api(c, "get", "/api/v1/turnos?limite=2").get_json()
    debe(len(r["turnos"]) == 2 and r["hay_mas"] is True, "límite y hay_mas")
    debe(api(c, "get", "/api/v1/turnos/%s" % t["id"]).get_json()["wms_id"] == wms, "un turno por id")

    print("\n8b. Fotos por partes (15/10/2026): la confirmación dice cuáles faltan")
    enviar(c, u101, datos(factura="F-PEND-1"), fotos=(JPG, PNG), ip="10.0.0.77")
    tp = [x for x in api(c, "get", "/api/v1/turnos?limite=100").get_json()["turnos"] if x["factura"] == "F-PEND-1"][0]
    wmsp = str(uuid.uuid4())
    r = api(c, "post", "/api/v1/turnos/%s/confirmar" % tp["id"], json={"wms_id": wmsp, "fotos_pendientes": [tp["fotos"][1]["id"]]})
    debe(r.status_code == 200 and r.get_json()["estado"] == "entregado" and r.get_json()["fotos_completas"] is False,
         "confirmar con una foto pendiente: entregado y fotos_completas=false")
    debe(api(c, "get", "/api/v1/turnos/%s/fotos/%s" % (tp["id"], tp["fotos"][1]["id"])).status_code == 200,
         "la foto pendiente se sigue sirviendo aunque el turno ya esté entregado")
    debe(api(c, "post", "/api/v1/turnos/%s/confirmar" % tp["id"], json={"wms_id": wmsp, "fotos_pendientes": "x"}).status_code == 400,
         "fotos_pendientes que no es lista: 400")
    r = api(c, "post", "/api/v1/turnos/%s/confirmar" % tp["id"], json={"wms_id": wmsp, "fotos_pendientes": []})
    debe(r.status_code == 200 and r.get_json()["repetido"] is True and r.get_json()["fotos_completas"] is True,
         "reconfirmar sin pendientes: repetido y fotos completas")

    print("\n9. Numeración con 20 envíos a la vez")
    _, reloj9, alm9, _, _ = armar()
    numeros, errores = [], []

    def uno(i):
        try:
            tt, _ = alm9.crear_turno("101", "101", {"chofer": "C", "placa": "A1234", "placa_motivo": "",
                                                    "placa_motivo_texto": "", "factura": "F-1"},
                                     [{"tipo": "image/jpeg", "datos": JPG}], str(uuid.uuid4()), "h")
            numeros.append(tt["numero"])
        except Exception as e:   # noqa: BLE001
            errores.append(repr(e))

    hilos = [threading.Thread(target=uno, args=(i,)) for i in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    debe(not errores and sorted(numeros) == list(range(1, 21)), "20 a la vez: del 1 al 20, sin repetir (%s)" %
         (errores[:1] or "sin errores"))

    print("\n10. Retención de fotos")
    enviar(c, u101, datos(factura="F-INC-2"), fotos=(JPG,), ip="10.0.0.78")
    ti = [x for x in api(c, "get", "/api/v1/turnos?limite=100").get_json()["turnos"] if x["factura"] == "F-INC-2"][0]
    api(c, "post", "/api/v1/turnos/%s/confirmar" % ti["id"], json={"wms_id": str(uuid.uuid4()), "fotos_pendientes": [ti["fotos"][0]["id"]]})
    reloj.mas(days=31)
    n = alm.limpiar_fotos(cfg.retener_dias)
    debe(n == 4, "pasados 30 días de la entrega se retiran las fotos de los turnos completos: 2 + 2 (%d)" % n)
    debe(api(c, "get", "/api/v1/turnos/%s/fotos/%s" % (ti["id"], ti["fotos"][0]["id"])).status_code == 200,
         "la del turno con foto pendiente se conserva aunque pasen los 30 días")
    f = t["fotos"][0]
    debe(api(c, "get", "/api/v1/turnos/%s/fotos/%s" % (t["id"], f["id"])).status_code == 404,
         "la foto retirada ya no se sirve")
    debe(api(c, "get", "/api/v1/turnos/%s" % t["id"]).status_code == 200, "el turno sigue")
    otro = next(x for x in lista if x["id"] != t["id"])
    debe(alm.foto(otro["id"], otro["fotos"][0]["id"]) is not None, "las fotos de turnos no entregados no se tocan")

    print("\n11. El log no lleva datos del chofer")
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    logging.getLogger("turnos").addHandler(manejador)
    logging.getLogger("turnos").setLevel(logging.INFO)
    enviar(c, u202, datos(chofer="Ramona Secreta", placa="Z999888", factura="FACT-SECRETA-99"), ip="10.11.0.1")
    logging.getLogger("turnos").removeHandler(manejador)
    texto = salida.getvalue()
    debe("turno nuevo" in texto, "el log registra el turno (%s)" % texto.strip())
    debe(not any(x in texto for x in ("Ramona", "Z999888", "FACT-SECRETA-99", "10.11.0.1")),
         "sin nombre, placa, factura ni IP")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n" + ("BANCO DE TURNOS: %d FALLOS" % len(fallas) if fallas else "BANCO DE TURNOS: todo en orden"))
sys.exit(1 if fallas else 0)
