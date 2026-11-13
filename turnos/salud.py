# -*- coding: utf-8 -*-
"""
salud.py - La salud del servicio (etapa 5, E6; plan 10.3): lo que devuelve GET /api/v1/salud con la clave de la API (n8n la
manda en la cabecera y el WMS la lee). Un bloque por cosa y la lista de alertas; `ok` es «sin alertas».

    armar(ahora, alm, rec, rav, sic, cfg, par) -> {ok, alertas, hora, version, base, respaldo, respaldo_copia, copias_wms, telegram, avisos_bot, sic, puertas, avisos}

`puertas` y `avisos` (los avisos operativos para la cola del WMS) siguen como antes de la etapa 5.
"""
import time
from datetime import datetime, timedelta

import respaldo as RESP
from base_sql import conectar, version_esquema

MAX_MS_BASE = 2000
MAX_H_RESPALDO = 26
MAX_MIN_COPIAS = 30
MAX_MIN_TELEGRAM = 10


def _ts(v):
    if not v:
        return None
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None


def minutos_desde(v, ahora):
    """Cuántos minutos pasaron desde `v` (datetime o ISO) hasta `ahora`; None si no hay."""
    dt = _ts(v)
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ahora.tzinfo)
    return round((ahora - dt).total_seconds() / 60.0, 1)


def _iso(v):
    dt = _ts(v)
    return dt.isoformat(timespec="seconds") if dt else None


def _epoch_iso(ts, tz):
    return datetime.fromtimestamp(float(ts), tz).isoformat(timespec="seconds") if ts else None


def armar(ahora, alm, rec, rav, sic, cfg, par=None):
    alertas = []
    # la base
    t0 = time.time()
    try:
        with conectar(alm.base) as con:
            con.escalar("SELECT 1")
        base = {"responde": True, "ms": round((time.time() - t0) * 1000.0, 1)}
    except Exception as e:  # noqa: BLE001
        base = {"responde": False, "ms": None, "error": str(e).splitlines()[0][:200]}
        alertas.append("la base no responde")
    if base.get("ms") is not None and base["ms"] > MAX_MS_BASE:
        alertas.append("la base tarda %d ms en responder" % base["ms"])
    # el respaldo y su copia
    try:
        est = RESP.estado(alm.base)
    except Exception as e:  # noqa: BLE001
        est = {"respaldo_error": "no se pudo leer meta: %s" % str(e)[:120]}
    resp = {"ultimo": est.get("respaldo_ultimo") or None, "archivo": est.get("respaldo_archivo") or None, "error": est.get("respaldo_error") or None}
    if est.get("respaldo_error"):
        alertas.append("respaldo fallido: " + est["respaldo_error"][:120])
    elif not est.get("respaldo_ultimo"):
        alertas.append("sin respaldo todavía")
    elif (minutos_desde(est["respaldo_ultimo"], ahora) or 0) > MAX_H_RESPALDO * 60:
        alertas.append("el último respaldo tiene más de %d horas" % MAX_H_RESPALDO)
    copia = {"carpeta": getattr(cfg, "respaldo_copia_dir", "") or None, "ultimo": est.get("respaldo_copia_ultimo") or None, "destino": est.get("respaldo_copia_destino") or None,
             "error": est.get("respaldo_copia_error") or None}
    if copia["carpeta"] and copia["error"]:
        alertas.append("la copia del respaldo falló: " + copia["error"][:120])
    # las copias al WMS
    try:
        pend = rec.cambios_pendientes(500)
    except Exception as e:  # noqa: BLE001
        pend = []
        alertas.append("no se pudieron leer las copias al WMS: %s" % str(e)[:120])
    vieja = min((c.get("creado_en") for c in pend if c.get("creado_en")), default=None)
    copias = {"pendientes": len(pend), "mas_vieja": _iso(vieja), "minutos": minutos_desde(vieja, ahora)}
    if copias["minutos"] is not None and copias["minutos"] > MAX_MIN_COPIAS:
        alertas.append("%d copia%s al WMS sin aplicar desde hace %d min" % (len(pend), "" if len(pend) == 1 else "s", copias["minutos"]))
    # Telegram
    tg_ultimo = alm.meta_leer("telegram_ultimo_en") if hasattr(alm, "meta_leer") else None
    telegram = {"modo": getattr(cfg, "telegram_modo", ""), "ultimo": tg_ultimo or None, "minutos": minutos_desde(tg_ultimo, ahora)}
    if telegram["modo"] == "polling" and getattr(cfg, "bot_token", ""):
        if telegram["minutos"] is None:
            alertas.append("Telegram sin señal todavía (getUpdates)")
        elif telegram["minutos"] > MAX_MIN_TELEGRAM:
            alertas.append("Telegram sin señal desde hace %d min" % telegram["minutos"])
    # los avisos del bot
    try:
        ultimo = rav.ultimo_envio_ok()
        fallidos = rav.fallidos_desde(ahora - timedelta(hours=24))
    except Exception as e:  # noqa: BLE001
        ultimo, fallidos = None, None
        alertas.append("no se pudieron leer los avisos: %s" % str(e)[:120])
    avisos_bot = {"ultimo_envio": _iso(ultimo), "fallidos_24h": fallidos}
    if fallidos:
        alertas.append("%d aviso%s fallido%s en 24 h" % (fallidos, "" if fallidos == 1 else "s", "" if fallidos == 1 else "s"))
    # el SIC
    configurado = bool(sic is not None and getattr(sic, "disponible", False))
    ult_ok = getattr(sic, "ultima_ok", None) if configurado else None
    ult_err = getattr(sic, "ultimo_error", None) if configurado else None
    sic_b = {"configurado": configurado, "ultima_lectura": _epoch_iso(ult_ok, ahora.tzinfo),
             "ultimo_error": {"en": _epoch_iso(ult_err[0], ahora.tzinfo), "detalle": ult_err[1]} if ult_err else None}
    if configurado and ult_err and (not ult_ok or ult_err[0] > ult_ok):
        alertas.append("el SIC falló en la última lectura: " + str(ult_err[1])[:120])
    try:
        esquema = version_esquema(alm.base)
    except Exception:  # noqa: BLE001
        esquema = []
    return {"ok": not alertas, "alertas": alertas, "hora": ahora.isoformat(timespec="seconds"), "hora_servidor": ahora.isoformat(timespec="seconds"),
            "version": {"etapa": "5", "esquema": esquema[-1] if esquema else None},
            "puertas": list(getattr(cfg, "puertas", []) or []), "avisos": (par.avisos(ahora.date()) if par else []) + alm.avisos_operativos(),
            "base": base, "respaldo": resp, "respaldo_copia": copia, "copias_wms": copias, "telegram": telegram, "avisos_bot": avisos_bot, "sic": sic_b}
