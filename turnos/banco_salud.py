# -*- coding: utf-8 -*-
"""
banco_salud.py - Etapa 5, E6: GET /api/v1/salud por bloques (base, respaldo y su copia, copias al WMS, Telegram, avisos del bot,
SIC) con `ok` y `alertas`; las marcas de Telegram y del SIC; `puertas` y `avisos` como antes.

    turnos\\.venv\\Scripts\\python turnos\\banco_salud.py

Usa Recepcion_pruebas con el prefijo p_bsalud_, un TelegramFalso y un SIC de mentira: nada sale de esta PC.
"""
import json
import sys
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import salud as S                                             # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, conectar, preparar_esquema   # noqa: E402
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


tmp = Path(tempfile.mkdtemp(prefix="bsalud_"))
CLAVE, TOKEN_BOT = uuid.uuid4().hex, "123456:prueba"
(tmp / "parametros").mkdir()
(tmp / "parametros" / "almacenes.json").write_text(json.dumps({"feriados": [], "dias_sin_recepcion": ["S", "D"], "redondeo_min": 10,
                                                               "almacenes": {"101": {"apertura": "07:00", "cierre": "17:00", "almuerzo": None, "capacidad": 1, "atencion_en": "miniapp"}}}), encoding="utf-8")
(tmp / "parametros" / "avisos.json").write_text((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"), encoding="utf-8")

print("1. Las reglas puras")
ahora = datetime(2026, 11, 3, 9, 0, tzinfo=TZ)
debe(S.minutos_desde("2026-11-03T08:30:00-04:00", ahora) == 30.0 and S.minutos_desde(ahora - timedelta(hours=2), ahora) == 120.0 and S.minutos_desde(None, ahora) is None and S.minutos_desde("x", ahora) is None,
     "minutos_desde: ISO, datetime, nada y basura")

falla_sic = [False]


def sic_falso(sql):
    if falla_sic[0]:
        raise RuntimeError("el SIC no responde (simulado)")
    return [{"ProveedorID": 8, "Nombre": "PLASTIFAR SA", "RNC": ""}] if "TsupProveedores" in sql else []


base = base_de_pruebas("bsalud")
preparar_esquema(base, reiniciar=True)
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
cfg = Config(ruta_env=AQUI / "no.env", usar_entorno=False,
             extra={"TURNOS_API_CLAVE": CLAVE, "TURNOS_SECRETO": "secreto-de-prueba", "TURNOS_BOT_TOKEN": TOKEN_BOT, "TURNOS_BOT_USERNAME": "prueba_bot", "TURNOS_PUERTAS": "101",
                    "TURNOS_BASE_URL": "http://127.0.0.1:8080", "TURNOS_PARAMETROS_DIR": str(tmp / "parametros"), "TURNOS_SALIDA_DIR": str(tmp / "salida"),
                    "TURNOS_RESPALDO_COPIA_DIR": str(tmp / "copia")})

with TelegramFalso(TOKEN_BOT) as tg:
    sic = SIC(consultar=sic_falso)
    app = crear_app(cfg, alm, Parametros(cfg.parametros_dir), telegram_api=TelegramAPI(TOKEN_BOT, base_url=tg.url), sic=sic)
    app.config["TESTING"] = True
    ext = app.extensions["turnos"]
    ids, rav, rec, bot = ext["ids"], ext["avisos"], ext["recepcion"], ext["bot"]
    c = app.test_client()
    api = lambda ruta: c.get(ruta, headers={"X-Turnos-Clave": CLAVE}, environ_base={"REMOTE_ADDR": "10.0.0.9"})   # noqa: E731

    print("\n2. /api/v1/salud: la clave, los bloques y las alertas de arranque")
    debe(c.get("/api/v1/salud").status_code == 401, "sin la clave: 401")
    r = api("/api/v1/salud")
    s = r.get_json()
    debe(r.status_code == 200 and set(s) >= {"ok", "alertas", "hora", "hora_servidor", "version", "puertas", "avisos", "base", "respaldo", "respaldo_copia", "copias_wms", "telegram", "avisos_bot", "sic"},
         "todos los bloques (%s)" % ", ".join(sorted(s)))
    debe(s["base"]["responde"] and s["base"]["ms"] is not None and s["base"]["ms"] < 2000 and s["version"]["esquema"] == sorted(p.name for p in (AQUI / "sql").glob("*.sql"))[-1] and s["version"]["etapa"] == "5" and s["puertas"] == ["101"] and isinstance(s["avisos"], list),
         "la base responde en %s ms; esquema %s; puertas y avisos como antes" % (s["base"]["ms"], s["version"]["esquema"]))
    debe(not s["ok"] and any("sin respaldo" in a for a in s["alertas"]) and any("Telegram sin señal" in a for a in s["alertas"]) and s["respaldo"]["ultimo"] is None and s["telegram"]["modo"] == "polling" and s["telegram"]["ultimo"] is None,
         "recién arrancado: sin respaldo y Telegram sin señal todavía (%s)" % s["alertas"])
    debe(s["copias_wms"]["pendientes"] >= 0 and s["avisos_bot"]["fallidos_24h"] == 0 and s["sic"]["configurado"] and s["sic"]["ultima_lectura"] is None and s["sic"]["ultimo_error"] is None and s["respaldo_copia"]["carpeta"] == str(tmp / "copia"),
         "copias, avisos y SIC en cero; la carpeta de la copia del respaldo")

    print("\n3. Las marcas: el respaldo, Telegram, los avisos fallidos, el SIC, las copias al WMS")
    alm.meta_poner("respaldo_ultimo", reloj.t.isoformat(timespec="seconds"))
    alm.meta_poner("respaldo_archivo", r"C:\x\Recepcion_x.bak")
    alm.meta_poner("respaldo_error", "")
    offset, _ = bot.una_vuelta()
    debe(alm.meta_leer("telegram_ultimo_en") is None, "una_vuelta (pruebas) no marca Telegram; la marca la pone el polling de verdad (correr_polling) o el webhook")
    alm.meta_poner("telegram_ultimo_en", reloj.t.isoformat(timespec="seconds"))
    s = api("/api/v1/salud").get_json()
    debe(s["ok"] and s["alertas"] == [] and s["respaldo"]["ultimo"] == reloj.t.isoformat(timespec="seconds") and s["telegram"]["minutos"] == 0.0, "con respaldo y Telegram al día: ok sin alertas")
    reloj.t += timedelta(minutes=11)
    s = api("/api/v1/salud").get_json()
    debe(not s["ok"] and any("Telegram sin señal desde hace 11 min" in a for a in s["alertas"]), "11 minutos sin getUpdates: alerta")
    alm.meta_poner("telegram_ultimo_en", reloj.t.isoformat(timespec="seconds"))
    reloj.t += timedelta(hours=27)
    alm.meta_poner("telegram_ultimo_en", reloj.t.isoformat(timespec="seconds"))
    s = api("/api/v1/salud").get_json()
    debe(any("más de 26 horas" in a for a in s["alertas"]), "27 horas desde el respaldo: alerta")
    alm.meta_poner("respaldo_ultimo", reloj.t.isoformat(timespec="seconds"))
    alm.meta_poner("respaldo_error", "BACKUP falló (simulado)")
    s = api("/api/v1/salud").get_json()
    debe(any(a.startswith("respaldo fallido") for a in s["alertas"]) and s["respaldo"]["error"].startswith("BACKUP"), "un respaldo fallido: alerta con el error")
    alm.meta_poner("respaldo_error", "")
    alm.meta_poner("respaldo_copia_error", "no se pudo copiar (simulado)")
    s = api("/api/v1/salud").get_json()
    debe(any("copia del respaldo falló" in a for a in s["alertas"]) and s["respaldo_copia"]["error"].startswith("no se pudo"), "la copia fallida: alerta")
    alm.meta_poner("respaldo_copia_error", "")
    alm.meta_poner("respaldo_copia_ultimo", reloj.t.isoformat(timespec="seconds"))
    eid = rav.crear_evento("prueba.x", "x", "1", "101")
    aid = rav.programar(eid, "7", "telegram", "404", "aviso", "x", None, reloj.t)
    rav.marcar_fallo(aid, "bloqueado (simulado)", None)
    s = api("/api/v1/salud").get_json()
    debe(any("1 aviso fallido en 24 h" in a for a in s["alertas"]) and s["avisos_bot"]["fallidos_24h"] == 1, "un aviso fallido en 24 h: alerta")
    reloj.t += timedelta(hours=25)
    alm.meta_poner("telegram_ultimo_en", reloj.t.isoformat(timespec="seconds"))
    alm.meta_poner("respaldo_ultimo", reloj.t.isoformat(timespec="seconds"))
    s = api("/api/v1/salud").get_json()
    debe(s["avisos_bot"]["fallidos_24h"] == 0 and s["ok"], "25 horas después ya no cuenta: ok")
    sic.consultar("SELECT TOP 1 ProveedorID FROM x.dbo.TsupProveedores WITH (NOLOCK) WHERE ProveedorID = 8", "p")
    s = api("/api/v1/salud").get_json()
    debe(s["sic"]["ultima_lectura"] and s["sic"]["ultimo_error"] is None and s["ok"], "una lectura buena del SIC queda marcada")
    falla_sic[0] = True
    try:
        sic.consultar("SELECT TOP 1 ProveedorID FROM x.dbo.TsupProveedores WITH (NOLOCK) WHERE ProveedorID = 9", "p")
    except RuntimeError:
        pass
    s = api("/api/v1/salud").get_json()
    debe(not s["ok"] and any("el SIC falló" in a for a in s["alertas"]) and "simulado" in s["sic"]["ultimo_error"]["detalle"], "una lectura fallida después: alerta con el detalle")
    falla_sic[0] = False
    sic.consultar("SELECT TOP 1 ProveedorID FROM x.dbo.TsupProveedores WITH (NOLOCK) WHERE ProveedorID = 8", "p")
    s = api("/api/v1/salud").get_json()
    debe(s["ok"] and s["sic"]["ultimo_error"] is not None, "una lectura buena después del error: sin alerta, el error queda anotado")
    rec.anotar_cambio("prueba.copia", {"x": 1}, almacen="101")
    s = api("/api/v1/salud").get_json()
    debe(s["copias_wms"]["pendientes"] == 1 and s["copias_wms"]["minutos"] == 0.0 and s["ok"], "una copia al WMS recién nacida: pendiente, sin alerta")
    reloj.t += timedelta(minutes=31)
    alm.meta_poner("telegram_ultimo_en", reloj.t.isoformat(timespec="seconds"))
    s = api("/api/v1/salud").get_json()
    debe(not s["ok"] and any("sin aplicar desde hace 31 min" in a for a in s["alertas"]), "31 minutos sin que el WMS la aplique: alerta")
    with conectar(base) as con:
        n_meta = con.escalar("SELECT COUNT(*) FROM {t}.meta WHERE clave = 'telegram_ultimo_en'")
    debe(n_meta == 1, "la marca de Telegram vive en turnos.meta (y en aud.salud)")

print()
if fallas:
    print("BANCO DE SALUD: %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("BANCO DE SALUD: todo en orden")
