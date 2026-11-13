# -*- coding: utf-8 -*-
"""
banco_navegacion.py - La navegación de la mini app (corte 2, F7; mensaje del 21/10): el inicio «Para usted ahora» por
urgencia y «Hoy en el almacén»; la ficha de la recepción con sus pasos y el actual en cada estado; atrás en todas las
pantallas (tarea → ficha → inicio); el selector de almacén solo con más de uno y recordado; «Camión salió» desde la ficha;
cada botón del bot abre la pantalla que dice rutas.json; y la coherencia de rutas.json con las rutas del servicio.

    turnos\\.venv\\Scripts\\python turnos\\banco_navegacion.py

Arma el día de trabajo de escenario_capturas.py sobre Recepcion_pruebas (prefijo p_bnav_): nada sale de esta PC.
"""
import io
import json
import re
import sys
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import ficha as F                                             # noqa: E402
from escenario_capturas import armar, csrf_de, registrar      # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


def atras_de(html):
    m = re.search(r'data-atras="([^"]+)"', html)
    return m.group(1) if m else None


def paso_actual(html):
    m = re.search(r'data-paso-actual="([^"]*)"', html)
    return m.group(1) if m else None


def estados_pasos(html):
    return dict(re.findall(r'data-paso="(\w+)" data-estado="(\w+)"', html))


print("1. Las reglas puras de la ficha")
ruta = lambda p, i: "/x/%s/%s" % (p, i)                        # noqa: E731
si = lambda a: True                                            # noqa: E731
rec = {"rec_id": "REC-1", "estado": "Existencia pendiente", "turno_id": "t1", "encargado_id": "7", "creada_en": None}
f = F.pasos(rec, [{"conteo_id": "REC-1", "numero": 1, "tipo": "existencia", "estado": "Por tomar"}], [], {"habilitada": False, "bloqueo": "Falta terminar el conteo"}, {"numero": 2}, "7", si, ruta, nombres=lambda u: "Pedro")
debe([p["clave"] for p in f["pasos"]] == ["atencion", "estante", "camion", "confirmacion", "salida", "recuento", "diferencias", "erp"], "el orden (etapa 5): atención, estante, camión, confirmación del encargado, salida, recuento, diferencias, ERP")
debe([p["estado"] for p in f["pasos"]] == ["hecho", "actual", "bloqueado", "pendiente", "pendiente", "pendiente", "pendiente", "pendiente"] and f["actual"] == "estante" and f["principal"]["texto"] == "Tomar el conteo" and f["principal"]["url"] == "/x/conteo/REC-1",
     "conteo por tomar: el estante es el actual con «Tomar el conteo»; la llegada bloqueada; la salida, el recuento y las diferencias pendientes")
f = F.pasos(rec, [{"conteo_id": "REC-1", "numero": 1, "tipo": "existencia", "estado": "Iniciado", "asignado_a": "8"}], [], {}, {}, "7", si, ruta, nombres=lambda u: "Ana")
debe(f["principal"]["texto"] == "Ver el conteo" and "lo tiene Ana" in f["pasos"][1]["detalle"], "iniciado por otra persona: «Ver el conteo · lo tiene Ana»")
f = F.pasos(rec, [{"conteo_id": "REC-1", "numero": 1, "tipo": "existencia", "estado": "Iniciado", "asignado_a": "7"}], [], {}, {}, "7", si, ruta)
debe(f["principal"]["texto"] == "Continuar el conteo" and "usted" in f["pasos"][1]["detalle"], "iniciado por mí: «Continuar el conteo · usted»")
cs = [{"conteo_id": "REC-1", "numero": 1, "tipo": "existencia", "estado": "Con diferencia"}, {"conteo_id": "RCT-1", "numero": 2, "tipo": "recuento", "estado": "Por tomar"}]
f = F.pasos(rec, cs, [], {}, {}, "7", si, ruta)
debe(f["principal"]["texto"] == "Tomar el recuento" and f["principal"]["url"] == "/x/conteo/RCT-1" and "no cuadró" in f["pasos"][1]["detalle"].lower() and f["pasos"][1]["estado"] == "hecho" and f["pasos"][5]["estado"] == "actual",
     "con recuento por tomar y la llegada sin habilitar: el estante está hecho y el recuento es el paso actual: «Tomar el recuento»")
f = F.pasos(dict(rec, estado="Existencia con diferencia"), cs, [], {"habilitada": True}, {}, "7", si, ruta)
debe(f["actual"] == "camion" and f["principal"]["texto"] == "Contar la llegada" and f["pasos"][5]["estado"] == "actual" and "no frena la llegada" in f["pasos"][5]["detalle"] and f["pasos"][6]["estado"] == "pendiente"
     and "al terminar el recuento" in f["pasos"][6]["detalle"],
     "29/10: con la llegada lista, el camión manda aunque el recuento siga por tomar; el recuento dice que no frena la llegada; las diferencias se sabrán al terminar el recuento")
cs[1]["estado"] = "Finalizado"
difs = [{"dif_id": "d1", "estado": "Persistente", "descripcion": "PLATO"}, {"dif_id": "d2", "estado": "Menor"}]
f = F.pasos(dict(rec, estado="Existencia con diferencia"), cs, difs, {"habilitada": False, "bloqueo": "Falta decidir"}, {}, "7", si, ruta)
debe(f["actual"] == "diferencias" and f["principal"]["texto"] == "Ver la diferencia" and f["principal"]["url"] == "/x/diferencia/d1" and f["pasos"][5]["estado"] == "hecho" and "1 con diferencia" in f["pasos"][5]["detalle"]
     and "PLATO" in f["pasos"][6]["detalle"],
     "diferencia persistente: el recuento está hecho «1 con diferencia» y el paso actual es «Diferencias» con «Ver la diferencia» (se decide en el WMS, C5; las menores no cuentan)")
f = F.pasos(dict(rec, estado="Existencia con diferencia"), cs, difs, {}, {}, "7", lambda a: a != "decidir_diferencia", ruta)
debe(f["principal"]["texto"] == "Ver la diferencia", "quien no decide ve «Ver la diferencia»")
difs[0]["estado"] = "Ajustada"; cs[1]["estado"] = "Cerrado"
f = F.pasos(dict(rec, estado="Existencia cerrada"), cs, difs, {"habilitada": True}, {}, "7", si, ruta)
debe(f["actual"] == "camion" and f["principal"]["texto"] == "Contar la llegada" and f["pasos"][6]["estado"] == "hecho" and "1 resuelta" in f["pasos"][6]["detalle"], "diferencia resuelta y llegada habilitada: «Contar la llegada»")
f = F.pasos(dict(rec, estado="Llegada en curso"), cs, difs, {"habilitada": True}, {}, "7", si, ruta)
debe(f["principal"]["texto"] == "Continuar la llegada", "llegada en curso: «Continuar la llegada»")
f = F.pasos(dict(rec, estado="Recibida"), cs, [], {"entrega": {"tipo": "completa"}}, {"numero": 2, "salida": None}, "7", si, ruta)
debe(f["actual"] == "salida" and f["principal"] == {"texto": "Camión salió", "url": "/x/turno_salida/t1", "metodo": "post"} and "entrega completa" in f["pasos"][3]["detalle"] and f["pasos"][2]["estado"] == "hecho" and f["pasos"][6]["estado"] == "omitido",
     "recibida sin salida: «Camión salió» (POST) es el principal; sin diferencias el paso queda omitido")
f = F.pasos(dict(rec, estado="Recibida"), [cs[0], dict(cs[1], estado="Por tomar")], [], {"entrega": {"tipo": "completa"}}, {"numero": 2, "salida": "2026-10-20T11:30:00-04:00"}, "7", si, ruta)
debe(f["actual"] == "recuento" and f["principal"]["texto"] == "Tomar el recuento" and "no frena la llegada" not in f["pasos"][5]["detalle"] and f["pasos"][4]["detalle"] == "Salió a las 11:30",
     "29/10: recibida y con el camión fuera, el recuento pendiente es el paso actual (ya no dice «no frena la llegada»)")
f = F.pasos(dict(rec, estado="Recibida"), cs, [], {"entrega": {"tipo": "completa"}}, {"numero": 2, "salida": None}, "7", si, ruta, modo="wms")
debe(f["principal"] is None and f["pasos"][4]["estado"] == "actual" and "QR" in f["pasos"][4]["detalle"], "en un almacén que atiende en el WMS no hay botón: la salida la pone el QR o el encargado")
f = F.pasos(dict(rec, estado="Recibida"), cs, [], {}, {"numero": 2, "salida": "2026-10-20T11:30:00-04:00"}, "7", si, ruta)
debe(f["actual"] is None and f["principal"] is None and f["pasos"][4]["detalle"] == "Salió a las 11:30", "con salida: todo hecho, sin paso actual")
f = F.pasos(dict(rec, estado="Cancelada"), cs, [], {}, {}, "7", si, ruta)
debe(f["cancelada"] and [p["estado"] for p in f["pasos"]][1:] == ["omitido"] * 7, "cancelada: todos los pasos omitidos (con la confirmación, el recuento y la entrada en el ERP)")
t = F.ordenar_tareas([F.tarea("Decidir", "", "/d", "diferencia.decidir", desde="2026-10-20T09:00", clave=("d", 1)),
                      F.tarea("Contar llegada", "", "/l", "llegada.lista", desde="2026-10-20T10:00", clave=("r", 1)),
                      F.tarea("Continuar", "", "/c", "conteo.asignar", desde="2026-10-20T10:30", rango=0, clave=("c", 1)),
                      F.tarea("Atender", "", "/t", "turno.nuevo", desde="2026-10-20T10:40", clave=("t", 1)),
                      F.tarea("Continuar", "", "/c", "conteo.asignar", desde="2026-10-20T10:30", rango=1, clave=("c", 1))])
debe([x["verbo"] for x in t] == ["Continuar", "Atender", "Contar llegada", "Decidir"], "las tareas se ordenan: lo que tengo a medias, el camión que espera, el estante, el papel; sin repetir")
from datetime import datetime, timedelta, timezone  # noqa: E402
ahora = datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc)
debe(F.hace(ahora - timedelta(minutes=5), ahora) == "hace 5 min" and F.hace(ahora - timedelta(hours=3), ahora) == "hace 3 h" and F.hace(ahora - timedelta(days=1), ahora) == "ayer" and F.hace(None, ahora) == "",
     "«hace 5 min», «hace 3 h», «ayer»")

print("\n2. El día de trabajo: el inicio de Pedro por urgencia, y «Hoy en el 101»")
app, pantallas, tg, D = armar(8099, nombre="bnav")
try:
    ext = app.extensions["turnos"]
    ids = ext["ids"]
    cp = app.test_client()
    cp.get("/app/dev")                                          # Pedro
    html = cp.get("/app/").get_data(as_text=True)
    verbos = re.findall(r'<div class="verbo">([^<]+)</div>', html)
    debe(atras_de(html) is None and "Para usted ahora" in html, "el inicio no tiene «atrás» (es la raíz)")
    debe(verbos[:2] == ["Continuar el conteo", "Continuar el recuento"], "primero lo que Pedro tiene a medias: el conteo y el recuento iniciados (%s)" % verbos[:2])
    debe(len(verbos) == 3 and "Ver la diferencia (se decide en el WMS)" not in verbos and re.search(r'data-mas-tareas="\d+"', html) and "Contar la llegada" not in verbos,
         "etapa 5: como máximo 3 tareas (las de a medias primero); el resto queda en las listas («Y N más»); la diferencia por decidir ya no es del almacén (%s)" % verbos)
    debe(("/app/conteo/" + D["rec_a"]) in html and ("/app/conteo/" + D["rct_b"]) in html and ("/app/diferencia/" + D["dif"]) not in html and html.count("data-tarea=") == 3, "cada tarjeta abre su tarea, con su botón")
    debe("Turno" in html and "PLASTIFAR SA" in html and "productos" in html, "las tarjetas dicen el turno, el proveedor y los productos")
    debe('data-hoy="101"' in html and "Hoy en el 101" in html and 'class="almacenes"' not in html, "«Hoy en el 101» sin selector (Pedro tiene un solo almacén)")
    equipo = re.search(r'data-equipo="(\d+)"', html)
    camiones = re.search(r'data-camiones="(\d+)"', html)
    por_tomar = sum(1 for x in ext["existencia"].lista("101") if x["estado"] == "Por tomar")
    listas = sum(1 for x in ext["recibo"].lista("101") if x["habilitada"] and x["estado"] not in ("Llegada en curso", "Llegada contada"))
    en_camino = sum(1 for v in ext["viajes"].del_dia("101", ext["almacen"].ahora().date().isoformat()) if v.get("estado") == "en_camino")
    contadas = sum(1 for x in ext["recibo"].lista("101") if x["estado"] == "Llegada contada")    # E8: la de Ana que espera a Pedro; 05/11: y la H, corregida
    debe(equipo and contadas == 2 and int(equipo.group(1)) == por_tomar + listas + contadas and "2 por confirmar" in html
         and camiones and int(camiones.group(1)) == en_camino + 1 + 7 and "1 en la puerta" in html and "7 en patio" in html,
         "«Hoy en el 101» en dos líneas: «Del equipo · N sin tomar» (%s: conteos por tomar, llegadas listas sin empezar y 2 por confirmar) y «Camiones hoy» (%d en camino, 1 en la puerta, 7 en patio); sin números en cero" % (equipo and equipo.group(1), en_camino))
    debe("Conteos por tomar o en curso" not in html and "Llegadas listas para contar" not in html and "Diferencias abiertas" not in html, "ya no hay cinco tarjetas con números")
    debe("data-administracion" not in html, "Pedro no ve «Administración»")

    print("\n3. La ficha de la recepción en cada paso, y atrás: tarea → ficha → inicio")
    fichas = {"estante": D["rec_a"], "estante (recuento)": D["rec_b"], "diferencias": D["rec_d"], "camion": D["rec_c"], "salida": D["rec_e"], "hecha": D["rec_f"]}
    esperado = {"estante": "estante", "estante (recuento)": "camion", "diferencias": "camion", "camion": "camion", "salida": "salida", "hecha": ""}   # 29/10: el camión manda sobre el recuento y la diferencia
    for nombre, rid in fichas.items():
        h = cp.get("/app/recepcion/" + rid).get_data(as_text=True)
        debe(paso_actual(h) == esperado[nombre] and atras_de(h) == "/app/", "ficha %s: paso actual «%s», atrás = inicio" % (rid, esperado[nombre] or "ninguno"))
    h = cp.get("/app/recepcion/" + D["rec_a"]).get_data(as_text=True)
    debe(estados_pasos(h) == {"atencion": "hecho", "estante": "actual", "camion": "bloqueado", "confirmacion": "pendiente", "salida": "pendiente", "recuento": "pendiente", "diferencias": "pendiente", "erp": "pendiente"} and "Continuar el conteo" in h and "Más acciones" in h,
         "REC A: atención hecha, estante actual («Continuar el conteo»), llegada bloqueada; lo secundario en «Más acciones»")
    h = cp.get("/app/recepcion/" + D["rec_b"]).get_data(as_text=True)
    debe("Continuar el recuento" in h and "no cuadró" in h.lower() and estados_pasos(h)["camion"] == "actual" and estados_pasos(h)["recuento"] == "actual" and "no frena la llegada" in h,
         "REC B: el camión está listo (paso actual) y el recuento a medias es su propio paso: «Continuar el recuento», el primer conteo no cuadró, no frena la llegada")
    h = cp.get("/app/recepcion/" + D["rec_d"]).get_data(as_text=True)
    debe(estados_pasos(h)["estante"] == "hecho" and estados_pasos(h)["diferencias"] == "actual" and "Ver la diferencia" in h and "PLATO" in h and estados_pasos(h)["camion"] == "actual" and "Contar la llegada" in h,
         "REC D: estante hecho, el paso actual es «Ver la diferencia» (el plato, se decide en el WMS); la llegada también está lista (el recuento terminó) y conserva su botón")
    h = cp.get("/app/recepcion/" + D["rec_c"]).get_data(as_text=True)
    debe(estados_pasos(h)["diferencias"] == "omitido" and "Contar la llegada" in h and ("/app/llegada/" + D["rec_c"]) in h, "REC C: sin diferencias, «Contar la llegada»")
    h = cp.get("/app/recepcion/" + D["rec_e"]).get_data(as_text=True)
    debe(estados_pasos(h)["camion"] == "hecho" and "entrega completa" in h and 'action="/app/turno/%s/salida"' % D["turno_e"] in h and 'name="volver" value="/app/recepcion/%s"' % D["rec_e"] in h,
         "REC E: recibida completa; «Camión salió» es un POST desde la ficha que vuelve a la ficha")
    h = cp.get("/app/recepcion/" + D["rec_f"]).get_data(as_text=True)
    debe(set(v for k, v in estados_pasos(h).items() if k != "erp") <= {"hecho", "omitido"} and estados_pasos(h)["erp"] == "pendiente" and "Salió a las" in h and "data-principal" not in h,
         "REC F: todo hecho para el almacén (la entrada en el ERP queda pendiente de Compras, C4), con la hora de salida y sin botón principal")
    # atrás en las pantallas de tarea y en las listas
    casos = {"/app/conteo/" + D["rec_a"]: "/app/recepcion/" + D["rec_a"], "/app/conteo/" + D["rct_b"]: "/app/recepcion/" + D["rec_b"],
             "/app/llegada/" + D["rec_c"]: "/app/recepcion/" + D["rec_c"], "/app/diferencia/" + D["dif"]: "/app/recepcion/" + D["rec_d"],
             "/app/turno/" + D["turno_a"]: "/app/cola?almacen=101", "/app/cola": "/app/", "/app/conteos": "/app/", "/app/llegadas": "/app/",
             "/app/diferencias": "/app/", "/app/recepciones": "/app/"}
    for ruta_, esperada in casos.items():
        r = cp.get(ruta_)
        h = r.get_data(as_text=True)
        debe(r.status_code == 200 and atras_de(h) == esperada and ("Captura.navegacion({ atras: %s })" % json.dumps(esperada)) in h, "%s → atrás %s (y el BackButton de Telegram va allí)" % (ruta_, esperada))
    h = cp.get("/app/conteo/" + D["rec_a"]).get_data(as_text=True)
    debe('href="/app/conteos' not in h and "Más acciones" in h and "Soltar" in h, "la pantalla del conteo ya no lleva píldoras de navegación: lo secundario (soltar) está en «Más acciones»")
    h = cp.get("/app/diferencia/" + D["dif"]).get_data(as_text=True)
    debe("Más acciones" in h and "Ver el conteo que la midió" in h, "la diferencia: «Más acciones» con el conteo que la midió")
    r = cp.get("/app/rec/" + D["rec_a"])
    debe(r.status_code == 302 and r.headers["Location"].endswith("/app/recepcion/" + D["rec_a"]), "/app/rec/<id> (la dirección vieja) redirige a la ficha")
    debe(cp.get("/app/recepcion/REC-NO-EXISTE").status_code == 404, "una REC que no existe: 404")
    h = cp.get("/app/recepciones").get_data(as_text=True)
    debe(h.count('data-rec="REC-') == 8 and ("/app/recepcion/" + D["rec_f"]) in h and ("/app/recepcion/" + D["rec_g"]) in h and ("/app/recepcion/" + D["rec_h"]) in h, "la lista de recepciones de hoy: las 8 (con las dos contadas por confirmar), cada una con su ficha")

    print("\n4. «Camión salió» desde la ficha")
    tok = csrf_de(cp)
    r = cp.post("/app/turno/%s/salida" % D["turno_e"], data={"csrf": tok, "volver": "/app/recepcion/" + D["rec_e"]})
    debe(r.status_code == 302 and ("/app/recepcion/" + D["rec_e"]) in r.headers["Location"] and "Salida+registrada" in r.headers["Location"], "vuelve a la ficha con el mensaje")
    h = cp.get("/app/recepcion/" + D["rec_e"]).get_data(as_text=True)
    debe(estados_pasos(h)["salida"] == "hecho" and paso_actual(h) == "" and "Salió a las" in h, "y la ficha queda con la salida hecha")
    r = cp.post("/app/turno/%s/salida" % D["turno_e"], data={"csrf": tok, "volver": "/app/recepcion/" + D["rec_e"]})
    debe(r.status_code == 302 and ("/app/recepcion/" + D["rec_e"]) in r.headers["Location"] and "ya+est" in r.headers["Location"], "la segunda vez vuelve a la ficha con el error")
    r = cp.post("/app/turno/%s/salida" % D["turno_c"], data={"csrf": tok, "volver": "http://malo/x"})
    debe(r.status_code == 302 and "/app/cola" in r.headers["Location"], "un «volver» fuera de /app se ignora y vuelve a la cola")

    print("\n5. El selector de almacén: solo con más de uno, recordado en la sesión")
    cadm = app.test_client()
    cadm.set_cookie("sesion_app", ids.crear_sesion("1", "pc", "127.0.0.1")["sesion_id"], path="/app")
    h = cadm.get("/app/").get_data(as_text=True)
    debe('class="almacenes"' in h and h.count('href="?almacen=') == 3 and 'href="?almacen=101" class="on"' in h and "Hoy en el 101" in h, "el Admin (tres almacenes) ve el selector, con el 101 por omisión")
    r = cadm.get("/app/cola?almacen=202")
    debe(r.status_code == 200 and "alm_app=202" in r.headers.get("Set-Cookie", "") and "almacén 202" in r.get_data(as_text=True), "elegir el 202 lo recuerda en la cookie alm_app")
    h = cadm.get("/app/conteos").get_data(as_text=True)
    debe("almacén 202" in h and 'href="?almacen=202" class="on"' in h, "la lista siguiente abre en el 202 sin repetirlo en la ruta")
    h = cadm.get("/app/").get_data(as_text=True)
    debe("Hoy en el 202" in h and "data-administracion" in h and "Vínculos" in h, "el inicio del Admin también: «Hoy en el 202»; «Administración» al final")
    debe(cp.get("/app/cola?almacen=202").status_code == 403, "Pedro no puede pedir el 202")
    h = cp.get("/app/").get_data(as_text=True)
    debe("Hoy en el 101" in h, "y sigue en el 101")

    print("\n6. Cada botón del bot abre la pantalla que dice rutas.json")
    rutas = json.loads((AQUI / "plantillas" / "app" / "rutas.json").read_text(encoding="utf-8"))
    bot = ext["bot"]

    desplazamiento = [None]

    def pulsa(chat, datos):
        """Pulsa un botón del bot y devuelve (token, ruta) del enlace de un solo uso que mandó (el último mensaje a ese chat)."""
        n = len(tg.enviados)
        tg.llega_boton(chat, 1, datos, nombre="x")
        desplazamiento[0], _res = bot.una_vuelta(desplazamiento[0])
        nuevos = [m for m in tg.enviados[n:] if str(m["chat_id"]) == str(chat)]
        texto = (nuevos[-1].get("text") or "") if nuevos else ""
        m = re.search(r"/app/pc/([A-Za-z0-9_-]+)\?ir=(/app/\S+)", texto)
        return (m.group(1), m.group(2)) if m else (None, texto[:120])

    linea_ne = next(l for l in ext["recepcion"].rec(D["rec_a"])["lineas"] if l.get("no_esperado"))
    r = registrar(app.test_client(), D["u101"], {"envio_id": str(uuid.uuid4()), "chofer": "Nuevo Chofer", "placa": "L421899", "placa_motivo": "", "placa_motivo_texto": "", "factura": "F-99", "sitio_web": "", "proveedor_id": "8"})
    debe(r.status_code in (200, 201) and "turno" in (r.get_json() or {}), "un turno nuevo en espera (%s)" % str(r.get_json())[:120])
    turno_h = r.get_json()["turno"]["id"]
    casos = [(1007, "verrec:" + D["rec_c"], "/app/recepcion/" + D["rec_c"]), (1007, "llegada:" + D["rec_c"], "/app/llegada/" + D["rec_c"]),
             (1007, "verdif:" + D["dif"], "/app/diferencia/" + D["dif"]), (1007, "decidir:" + D["dif"], "/app/diferencia/" + D["dif"]),
             (1008, "atender:" + turno_h, "/app/turno/" + turno_h)]
    for chat, datos, esperado_ in casos:
        token, ir = pulsa(chat, datos)
        accion = datos.split(":")[0]
        patron = rutas["pantallas"][rutas["acciones"][accion]].replace("{id}", "")
        debe(ir == esperado_ and ir.startswith(patron), "el botón %s manda el enlace a %s" % (accion, esperado_))
        if token:
            cn = app.test_client()
            r = cn.get("/app/pc/%s?ir=%s" % (token, ir))
            h = cn.get(ir).get_data(as_text=True)
            debe(r.status_code == 302 and r.headers["Location"].endswith(ir) and atras_de(h) is not None, "  y el enlace abre esa pantalla, que tiene atrás (%s)" % atras_de(h))
    # rechazar_ne (E3, D4): actúa desde el bot, sin nota y sin enlace; el conduce saldrá cuando se cuente cuánto llegó
    token, ir = pulsa(1007, "rechazar_ne:" + linea_ne["linea_id"])
    l_ne = ext["recepcion"].linea(linea_ne["linea_id"])
    resp_ne = [c_ for m_, c_ in tg.llamadas if m_ == "answerCallbackQuery"]
    debe(token is None and l_ne["autorizacion"] == "pendiente" and resp_ne and "No tiene permiso" in resp_ne[-1]["text"],
         "el botón rechazar_ne actúa desde el bot, sin enlace: Pedro (almacén) no es de Compras y el bot se lo dice (%s)" % (resp_ne[-1]["text"] if resp_ne else ""))
    # tomar: un conteo por tomar (la REC del turno nuevo de Ana)
    cana = app.test_client()
    cana.set_cookie("sesion_app", ids.crear_sesion("8", "pc", "127.0.0.1")["sesion_id"], path="/app")
    toka = csrf_de(cana)
    r = cana.post("/app/turno/%s/rec" % turno_h, data={"csrf": toka, "proveedor_id": "8", "marcados": [], "no_esperados": "5000"})
    rec_h = re.search(r"/app/recepcion/(REC-[0-9-]+)", r.headers.get("Location", ""))
    rec_h = rec_h.group(1) if rec_h else None
    token, ir = pulsa(1007, "tomar:" + str(rec_h))
    debe(rec_h and ir == "/app/conteo/" + rec_h, "el botón tomar manda el enlace al conteo (%s)" % ir)

    print("\n7. rutas.json es coherente con el servicio")
    reglas = {re.sub(r"<[^>]+>", "{id}", r_.rule): r_ for r_ in app.url_map.iter_rules() if r_.rule.startswith("/app/") and "GET" in (r_.methods or ())}
    for nombre, patron in rutas["pantallas"].items():
        debe(patron in reglas, "la pantalla «%s» (%s) es una ruta GET del servicio" % (nombre, patron))
    faltan = [a for a in bot.acciones if a not in rutas["acciones"] and a != "nada"]
    debe(not faltan, "todas las acciones del bot están en rutas.json (%s)" % (faltan or "todas; «nada» es el botón vacío del propio bot"))
    sobran = [a for a in rutas["acciones"] if a not in bot.acciones]
    debe(not sobran, "y rutas.json no inventa acciones (%s)" % (sobran or "ninguna"))
    avisos = json.loads((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"))["eventos"]
    faltan = [e for e in avisos if e not in rutas["eventos"]]
    debe(not faltan, "todos los eventos de avisos.json dicen qué pantalla abren (%s)" % (faltan or "todos"))
    for e, p in rutas["eventos"].items():
        debe(p is None or p in rutas["pantallas"], "el evento %s abre una pantalla conocida (%s)" % (e, p))
finally:
    tg.__exit__(None, None, None)

print()
if fallas:
    print("BANCO DE NAVEGACIÓN: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE NAVEGACIÓN: todo en orden")
