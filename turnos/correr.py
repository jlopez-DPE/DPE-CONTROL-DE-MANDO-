# -*- coding: utf-8 -*-
"""
correr.py - Arranca el servicio de turnos con Waitress.

    turnos\\.venv\\Scripts\\python turnos\\correr.py

Escucha en TURNOS_HOST:TURNOS_PUERTO (por omision 0.0.0.0:8080, toda la red
local, para probar desde un celular). Cada 6 horas borra los bytes de las fotos
de turnos entregados al WMS hace mas de TURNOS_RETENER_DIAS: desde la entrega,
el original vive en Drive.
"""
import logging
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from waitress import serve        # noqa: E402

from almacen import Almacen       # noqa: E402
from config import Config, exigir  # noqa: E402
from instancia import una_sola     # noqa: E402
from parametros import Parametros  # noqa: E402
from servicio import crear_app    # noqa: E402
from sic_lectura import SIC       # noqa: E402


def limpieza(alm, dias, carpeta_parametros, respaldo_dir=None, respaldo_conservar=7, vencimientos=None, resumen=None, cada_minuto=60, regenerar_citas=None, vencer_viajes=None,
             revisar_entradas=None, jornada=None, respaldo_copia_dir=None):
    """
    El hilo de tareas. Cada minuto mira si toca el resumen diario (F6, 18:30); cada hora retira fotos viejas, revisa los
    vencimientos de las investigaciones (F4), el respaldo (F0) y, los lunes a las 06:00, recalibra el estimador (D16).
    """
    log = logging.getLogger("turnos")
    ultima_hora = None
    ultima_entradas = None
    from recalibrar import correr as recalibrar, debe_recalibrar
    ultima_recalibracion = None
    # Si el servicio estaba apagado el lunes a las 06:00, al arrancar recalibra cuando la última tiene más de 7 días.
    try:
        if debe_recalibrar(carpeta_parametros, alm.ahora().date()):
            escribio, reporte = recalibrar(alm, carpeta_parametros)
            ultima_recalibracion = alm.ahora().date()
            log.info("recalibración al arrancar (la última tenía más de 7 días o no había): %d turnos completos; %s",
                     reporte["completos"], "duraciones.json reemplazado" if escribio else "sin cambios (no alcanza todavía)")
    except Exception:
        log.exception("recalibración al arrancar")
    # C1 (28/10): citas.json (día habitual, franja y plazo real por proveedor) se rehace los lunes; al arrancar, si tiene más de 7 días o no existe.
    from citas import debe_regenerar as debe_regenerar_citas
    ultima_citas = None
    try:
        if regenerar_citas and debe_regenerar_citas(carpeta_parametros, alm.ahora().date()):
            r = regenerar_citas()
            ultima_citas = alm.ahora().date()
            log.info("citas.json al arrancar: %s", ("%d proveedores" % len(r["por_proveedor"])) if r else "el SIC no está configurado; sigue el anterior")
    except Exception:
        log.exception("citas al arrancar")
    from respaldo import correr_si_toca
    while True:
        # Corte 2, F6: el resumen diario a la hora de avisos.json, una vez por día (la clase lleva la cuenta en meta).
        if resumen:
            try:
                r = resumen()
                if r:
                    log.info("resumen diario emitido: %d por correo, %d por Telegram", len(r["correo"]), len(r["telegram"]))
            except Exception:
                log.exception("resumen diario")
        # Etapa 5 (E1): el vigilante del almacén cada minuto: ¿ya salió el camión?, «Hoy en el 101» y los turnos al cierre.
        if jornada:
            try:
                r = jornada()
                if r and any(r.values()):
                    log.info("jornada: %s", r)
            except Exception:
                log.exception("jornada")
        # Corte 3, C4: cada 10 minutos, las recepciones nuevas del SIC se ligan a las REC recibidas; la tarea a Compras al vencer el plazo.
        if revisar_entradas:
            ahora_e = alm.ahora()
            if ultima_entradas is None or (ahora_e - ultima_entradas).total_seconds() >= 600:
                ultima_entradas = ahora_e
                try:
                    r = revisar_entradas()
                    if r and (r.get("ligadas") or r.get("avisadas") or r.get("error")):
                        log.info("entradas del ERP: %s", r)
                except Exception:
                    log.exception("entradas del ERP")
        ahora_h = alm.ahora()
        if ultima_hora is not None and (ahora_h - ultima_hora).total_seconds() < 3600:
            time.sleep(cada_minuto)
            continue
        ultima_hora = ahora_h
        # Corte 3, C2: los avisos «voy de camino» sin turno vencen pasado el cierre del almacén.
        if vencer_viajes:
            try:
                n = vencer_viajes()
                if n:
                    log.info("viajes vencidos sin turno: %d", n)
            except Exception:
                log.exception("vencer viajes")
        # Respaldo diario de la base (16/10/2026): si el último tiene más de 23 h. Un fallo queda en meta y sale en la cola del WMS.
        if respaldo_dir:
            try:
                correr_si_toca(alm.base, respaldo_dir, respaldo_conservar, log=log, copia_dir=respaldo_copia_dir)     # etapa 5 (E6, D7): y la copia fuera de esta PC
            except Exception:
                log.exception("respaldo de la base")
        try:
            n = alm.limpiar_fotos(dias)
            if n:
                log.info("fotos retiradas del servicio: %d", n)
        except Exception:
            log.exception("limpieza de fotos")
        if vencimientos:
            try:
                r = vencimientos()
                if r and (r.get("previos") or r.get("vencidas")):
                    log.info("investigaciones: %d aviso(s) previo(s), %d vencida(s)", r["previos"], r["vencidas"])
            except Exception:
                log.exception("vencimientos de investigaciones")
        try:
            ahora = alm.ahora()
            if ahora.weekday() == 0 and ahora.hour == 6 and ultima_recalibracion != ahora.date():
                escribio, reporte = recalibrar(alm, carpeta_parametros)
                ultima_recalibracion = ahora.date()
                log.info("recalibración: %d turnos completos; %s", reporte["completos"],
                         "duraciones.json reemplazado" if escribio else "sin cambios (no alcanza todavía)")
        except Exception:
            log.exception("recalibración")
        try:
            ahora = alm.ahora()
            if regenerar_citas and ahora.weekday() == 0 and ahora.hour == 6 and ultima_citas != ahora.date():
                r = regenerar_citas()
                ultima_citas = ahora.date()
                log.info("citas.json: %s", ("%d proveedores" % len(r["por_proveedor"])) if r else "el SIC no está configurado")
        except Exception:
            log.exception("citas")
        time.sleep(cada_minuto)


def avisos_funciones(ids):
    """06/11/2026: al arrancar, las funciones de la base que chocan con la regla del auditor (no se quitan solas)."""
    try:
        conflictos = ids.funciones_en_conflicto()
    except Exception:  # noqa: BLE001
        logging.getLogger("turnos").exception("revisar las funciones")
        return []
    lineas = []
    for c in conflictos:
        lineas.append("AVISO: %s (#%s, %s) tiene %s: %s. El auditor no puede ser del almacén; quite la que sobra en «Vínculos y funciones» "
                      "(no se quita sola)." % (c["nombre"], c["usuario_id"], c["rol"] or "sin rol", c["funciones"], c["motivo"]))
        logging.getLogger("turnos").warning("función que choca con la regla: %s (#%s): %s", c["nombre"], c["usuario_id"], c["motivo"])
    return lineas


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config()
    par = Parametros(cfg.parametros_dir or None)
    # 11/11/2026: ninguna configuracion que falte pasa en silencio. Sin turnos/.env, sin una clave obligatoria, sin el SIC o
    # sin un archivo de parametros obligatorio, el servicio no arranca: dice que falta y termina con el codigo 78.
    exigir(cfg, "servicio", sic=SIC.faltan_env(), archivos=par.faltan_archivos())
    una_sola("servicio", cfg.base)     # 03/11/2026: dos servicios a la vez mandaban cada aviso dos veces (Windows deja abrir el puerto dos veces)
    if cfg.dev_todas:
        if cfg.es_produccion:
            raise SystemExit("TURNOS_DEV_TODAS_FUNCIONES es un ajuste de desarrollo y el servicio está en producción (TURNOS_ENTORNO=produccion o https): "
                             "quítelo de turnos/.env antes de arrancar.")
        import rol_prueba
        rp = rol_prueba.leer(cfg.rol_prueba) if cfg.rol_prueba else None
        if rp:                                                # 04/11: con rol de prueba, el aviso dice ese rol (probar_rol.py), no «todos»
            print("AVISO (desarrollo): el usuario %s tiene el rol de prueba «%s» (probar_rol.py; «todo» le devuelve todos los roles)." % (rp["usuario"], rp["rol"]))
        else:
            print("AVISO (desarrollo): el usuario %s tiene todos los roles y funciones y recibe todos los avisos (TURNOS_DEV_TODAS_FUNCIONES)." % cfg.dev_todas)
    alm = Almacen(cfg.base)
    for aviso in par.avisos():
        print("AVISO:", aviso)
    app = crear_app(cfg, alm, par)
    for linea in avisos_funciones(app.extensions["turnos"]["ids"]):
        print(linea)
    try:
        n_ret = app.extensions["turnos"]["avisador"].cerrar_retirados()      # etapa 5 (E4): lo abierto de avisos que ya no existen
        if n_ret:
            print("Etapa 5: %d evento(s) de avisos retirados quedaron cerrados (sus mensajes pasan a la línea gris)." % n_ret)
    except Exception:  # noqa: BLE001
        logging.getLogger("turnos").exception("cerrar los avisos retirados")
    threading.Thread(target=limpieza, args=(alm, cfg.retener_dias, par.carpeta, cfg.respaldo_dir, cfg.respaldo_conservar,
                                            lambda: app.extensions["turnos"]["resolucion"].revisar_vencimientos(),
                                            lambda: app.extensions["turnos"]["resumen"].correr_si_toca(), 60,
                                            app.extensions["turnos"]["regenerar_citas"], lambda: app.extensions["turnos"]["viajes"].vencer(),
                                            lambda: app.extensions["turnos"]["entradas"].revisar()),
                     kwargs={"jornada": lambda: app.extensions["turnos"]["jornada"].correr(),
                             # 10/11/2026: con la copia en la sesión (copia_respaldo.py), el servicio solo respalda
                             "respaldo_copia_dir": None if cfg.respaldo_copia_en_sesion else (cfg.respaldo_copia_dir or None)}, daemon=True).start()
    # Corte 2, F1: el despachador de avisos y el bot (único receptor de Telegram).
    from bot import hilo_despachador
    ext = app.extensions["turnos"]
    detener = threading.Event()
    threading.Thread(target=hilo_despachador, args=(ext["avisador"], cfg.despacho_segundos, detener), daemon=True).start()
    if cfg.telegram_modo == "apagado":
        print("AVISO: Telegram está apagado a propósito (TURNOS_TELEGRAM_MODO=apagado): el bot no escucha%s."
              % ("" if cfg.bot_token else " y, sin TURNOS_BOT_TOKEN, los avisos por Telegram quedan pendientes"))
    elif cfg.telegram_modo == "polling":
        threading.Thread(target=ext["bot"].correr_polling, args=(detener,), daemon=True).start()
        print("Bot de Telegram: escuchando por getUpdates" + ((" (@" + cfg.bot_username + ")") if cfg.bot_username else ""))
    elif cfg.telegram_modo == "webhook":
        try:
            ext["bot"].api.set_webhook(cfg.base_url + "/api/v1/telegram/" + cfg.telegram_webhook_secreto, cfg.telegram_webhook_secreto)
            print("Bot de Telegram: webhook registrado en " + cfg.base_url + "/api/v1/telegram/…")
        except Exception as e:  # noqa: BLE001
            print("AVISO: no se pudo registrar el webhook de Telegram:", e)
    if cfg.dev_usuario:
        print("Usuario de prueba de la mini app: http://127.0.0.1:%d/app/dev (solo desde esta PC)" % cfg.puerto)
    print("Servicio de turnos en http://%s:%d  (Ctrl+C para detener)" % (cfg.host, cfg.puerto))
    if cfg.base_url:
        print("Direcciones de las puertas: turnos\\qr\\imprimir.html (las genera turnos\\qr.py)")
        # En la red local el router puede cambiarle la IP a la PC: el QR quedaría apuntando a otra.
        from preparar import ip_local
        actual = "http://%s:%d" % (ip_local(), cfg.puerto)
        if cfg.host == "0.0.0.0" and cfg.base_url.startswith("http://") and cfg.base_url.rstrip("/") != actual:
            print("AVISO: los QR apuntan a %s, pero esta PC hoy está en %s. Corra:\n"
                  "  turnos\\.venv\\Scripts\\python turnos\\preparar.py --actualizar-ip\n"
                  "  turnos\\.venv\\Scripts\\python turnos\\qr.py" % (cfg.base_url, actual))
    serve(app, host=cfg.host, port=cfg.puerto, threads=8,
          max_request_body_size=cfg.envio_max_bytes + 512 * 1024, ident="turnos")


if __name__ == "__main__":
    main()
