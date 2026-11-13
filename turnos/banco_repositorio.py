# -*- coding: utf-8 -*-
"""
banco_repositorio.py - El almacén sobre SQL Server (corte 2, F0): esquema, numeración
concurrente, idempotencia de eventos, apertura real, proveedores, fotos y el guardia de pruebas.

    turnos\\.venv\\Scripts\\python turnos\\banco_repositorio.py

Usa Recepcion_pruebas con el prefijo p_brepo_ (sus propias tablas, limpias en cada corrida).
"""
import sys
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pyodbc                                                               # noqa: E402
from almacen import TZ, Almacen                                             # noqa: E402
from base_sql import BaseSQL, base_de_pruebas, borrar_esquemas, preparar_esquema, scripts, version_esquema, tamanos   # noqa: E402
from config import Config                                                   # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self):
        self.t = datetime(2026, 10, 19, 8, 0, 0, tzinfo=TZ)

    def __call__(self):
        return self.t


FOTO = {"tipo": "image/jpeg", "datos": b"\xff\xd8\xff\xe0" + b"\x01" * 100}
DATOS = {"chofer": "C", "placa": "A123456", "placa_motivo": "", "placa_motivo_texto": "", "factura": "F-1"}

print("1. Esquema, base de pruebas y guardia")
cfg = Config()
base = base_de_pruebas("brepo", cfg.base)
debe(base.base.endswith("_pruebas") and base.prefijo == "p_brepo_", "la base de pruebas es Recepcion_pruebas con prefijo p_brepo_ (%s)" % base.descripcion())
hechos = preparar_esquema(base, reiniciar=True)
TODOS = [r.name for r in scripts()]
debe(hechos == TODOS and version_esquema(base) == TODOS, "reiniciar deja el esquema recién aplicado y anotado en bit.version (%s)" % ", ".join(TODOS))
debe(preparar_esquema(base) == [], "volver a aplicar no hace nada")
try:
    borrar_esquemas(BaseSQL(base=cfg.base.base))
    debe(False, "el guardia debió impedir borrar la base real")
except RuntimeError:
    debe(True, "borrar_esquemas se niega fuera de una base *_pruebas")
try:
    Almacen(cfg.base.con_prefijo("no_existe_"))
    debe(False, "un prefijo sin esquema debió fallar")
except RuntimeError as e:
    debe("preparar_base" in str(e), "sin esquema, Almacen lo dice y manda a preparar_base.py")

print("\n2. Numeración concurrente: 12 hilos, 12 números distintos y seguidos")
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
alm.asegurar_puertas(["101", "202"])
numeros, errores = [], []


def crear(i):
    try:
        t, nuevo = alm.crear_turno("101", "101", dict(DATOS, factura="F-%d" % i), [FOTO], str(uuid.uuid4()), "h%d" % i)
        numeros.append(t["numero"])
    except Exception as e:   # noqa: BLE001
        errores.append(repr(e))


hilos = [threading.Thread(target=crear, args=(i,)) for i in range(12)]
[h.start() for h in hilos]
[h.join() for h in hilos]
debe(not errores and sorted(numeros) == list(range(1, 13)), "12 turnos a la vez: números 1..12 sin repetir (%s %s)" % (sorted(numeros), errores[:1]))
t_rep, nuevo = alm.crear_turno("101", "101", DATOS, [FOTO], "envio-repetido", "h")
t_rep2, nuevo2 = alm.crear_turno("101", "101", DATOS, [FOTO], "envio-repetido", "h")
debe(nuevo and not nuevo2 and t_rep["id"] == t_rep2["id"] and t_rep2["numero"] == 13, "el mismo envio_id devuelve el mismo turno y no gasta número")
t2, _ = alm.crear_turno("202", "202", DATOS, [FOTO, FOTO], str(uuid.uuid4()), "h")
debe(t2["numero"] == 1 and len(t2["fotos"]) == 2, "cada puerta numera aparte; las fotos quedan con su orden")
foto = alm.foto(t2["id"], t2["fotos"][0]["id"])
debe(foto and foto[1] == FOTO["datos"] and foto[0] == "image/jpeg", "los bytes de la foto vuelven iguales (varbinary)")

print("\n3. Entrega, eventos idempotentes y apertura real")
r1, _ = alm.confirmar(t2["id"], "wms-1", ["foto-pendiente"])
r2, t2b = alm.confirmar(t2["id"], "wms-1", [])
r3, _ = alm.confirmar(t2["id"], "wms-2")
debe((r1, r2, r3) == ("ok", "repetido", "conflicto") and t2b["fotos_completas_en"], "confirmar: ok, repetido completa las fotos, otro wms_id es conflicto")
e1, _ = alm.evento(t2["id"], "llamado", "2026-10-19T09:40:00-04:00", "7")
e2, _ = alm.evento(t2["id"], "llamado", "2026-10-19T09:40:00-04:00", "7")
e3, t2c = alm.evento(t2["id"], "atendido", "2026-10-19T10:05:00-04:00", "7", lineas=3, unidades=120.5)
debe((e1, e2, e3) == ("ok", "repetido", "ok") and t2c["estado_cola"] == "atendido" and t2c["rec_unidades"] == 120.5 and t2c["llamado_en"] == "2026-10-19T09:40:00-04:00",
     "el mismo evento dos veces es 'repetido'; el atendido guarda líneas y unidades")
ap = alm.aperturas_reales()
debe(ap == [{"almacen": "202", "fecha": "2026-10-19", "primer_atender": "2026-10-19T09:40:00-04:00"}], "el llamado anota la apertura real del día (%s)" % ap)
t3, _ = alm.crear_turno("202", "202", DATOS, [FOTO], str(uuid.uuid4()), "h")
alm.evento(t3["id"], "llamado", "2026-10-19T09:10:00-04:00", "7")
debe(alm.aperturas_reales()[0]["primer_atender"] == "2026-10-19T09:10:00-04:00", "un llamado más temprano del mismo día manda")
alm.evento(t3["id"], "espera", "2026-10-19T09:12:00-04:00", "7")
r, t3b = alm.me_voy(t3["id"])
debe(r == "ok" and t3b["estado_cola"] == "cancelado" and t3b["cancelado_por"] == "chofer", "me voy: solo en espera, y queda cancelado por el chofer")
cambios, ultimo = alm.cambios_desde(0)
debe([c["tipo"] for c in cambios] == ["me_voy"] and ultimo == 1 and cambios[0]["seq"] == 1, "el cambio nace con seq 1 y el cursor lo devuelve")
r, _ = alm.salida_qr(t2["id"])
debe(r == "ok" and alm.cambios_desde(1)[0][0]["tipo"] == "salida", "la salida por QR del atendido es un cambio nuevo")
n = alm.sincronizar_cola({"202": [{"servicio_id": t3["id"], "estado": "En espera"}]})
debe(n == 1 and alm.cambios_desde(2)[0][0]["tipo"] == "me_voy", "la sincronización no cede un cancelado por el chofer: lo vuelve a avisar")

print("\n4. Cola, listado, proveedores, pantallas y límites")
cola = alm.cola("101")
debe(len(cola) == 13 and all(c["estado"] == "espera" for c in cola) and cola[0]["numero"] == 1, "la cola del 101 trae los 13 en orden")
lista, hay_mas = alm.listar("nuevo", None, 5)
debe(len(lista) == 5 and hay_mas, "listar con tope: 5 y hay más")
n = alm.guardar_proveedores("101", [{"id": "8", "nombre": " PLASTIFAR  SA ", "ocs": 2}, {"id": "8", "nombre": "PLASTIFAR SA"}, {"id": "41", "nombre": "Comercial Mída", "esperadas": [{"x": 1}]}])
debe(n == 2 and alm.buscar_empresas("101", "mida") == [{"id": "41", "nombre": "Comercial Mída"}] and alm.proveedor("101", "41")["esperadas"] == [{"x": 1}],
     "proveedores: el repetido se funde, la búsqueda ignora tildes y el JSON vuelve")
pant = alm.asegurar_pantallas(["101"])
debe(alm.pantalla("101", pant[0]["codigo"]) == {"almacen": "101"} and alm.pantalla("101", "otro") is None, "la pantalla de TV se abre solo con su código")
h = alm.huella("192.168.4.9")
for _ in range(3):
    alm.anotar(h, "envio")
debe(alm.contar(h, "envio", 60) == 3 and alm.espera_para(h, "envio", 60, 3) >= 1 and alm.espera_para(h, "envio", 60, 4) == 0, "los límites por IP cuentan y calculan la espera")
alm.registrar_intento("101", "101", None, "X", "", "cierre")
debe(len(alm.intentos()) == 1, "el intento fuera de horario queda")

print("\n5. Retención de fotos y medición")
reloj.t += timedelta(days=31)
n = alm.limpiar_fotos(30)
debe(n == 2 and alm.foto(t2["id"], t2["fotos"][0]["id"]) is None and alm.obtener(t2["id"])["fotos"][0]["sha256"], "31 días después de completarse, las 2 fotos del entregado pierden los bytes y conservan su ficha")
tam = {t["tabla"]: t for t in alm.tamanos()}
debe(tam["turnos"]["filas"] == 15 and tam["fotos"]["filas"] >= 15, "tamanos() mide filas y MB por tabla (fotos %.2f MB)" % tam["fotos"]["mb"])
debe(len(alm.turnos_del_dia("202", "2026-10-19")) == 2, "turnos_del_dia por fecha")

print()
if fallas:
    print("BANCO DEL REPOSITORIO: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DEL REPOSITORIO: todo en orden")
