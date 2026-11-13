# -*- coding: utf-8 -*-
"""
servicio.py - El servicio de turnos: la pagina publica del chofer y la API
privada que consulta el WMS.

PAGINA PUBLICA (la del QR)

    GET  /t/<puerta>-<codigo>            el formulario; con la cookie del turno, el estado del turno
    POST /t/<puerta>-<codigo>            registra el turno con su hora estimada; responde JSON
    GET  /t/<puerta>-<codigo>/empresas?q=   hasta 8 proveedores con OC abierta (3 letras o mas)
    GET  /t/<puerta>-<codigo>/mi-turno   el estado del propio turno (cookie o X-Turno-Token)
    POST /t/<puerta>-<codigo>/me-voy     el chofer se va sin ser atendido (solo en espera)
    POST /t/<puerta>-<codigo>/salida     el chofer registra su salida (solo atendido)

    El codigo es aleatorio por puerta: sin el, la direccion da 404 sin pistas.
    Todo se valida aqui, no solo en la pagina. Limites por IP (429).

API PRIVADA (para el WMS), con la clave en la cabecera X-Turnos-Clave

    GET  /api/v1/salud
    GET  /api/v1/turnos?estado=nuevo&puerta=101&limite=20
    GET  /api/v1/turnos/<id>
    GET  /api/v1/turnos/<id>/fotos/<foto_id>
    POST /api/v1/turnos/<id>/confirmar        {"wms_id": "...", "fotos_pendientes": [...]}
    POST /api/v1/sincronizar                   {"cola": {...}, "cursor": n}  -> nuevos + cambios
    POST /api/v1/turnos/<id>/eventos           {"tipo": "llamado", "hora": "...", ...}
    POST /api/v1/proveedores                   {"almacen": "101", "proveedores": [...]}
    corte 2: POST /api/v1/usuarios, POST /api/v1/telegram/<secreto>, GET /api/v1/recs/<id>/fotos/<foto_id>;
    sincronizar recibe ademas recs_abiertas y copias_aplicadas, y devuelve copias y atencion.

    El contrato completo esta en planificacion/etapa-02/contrato-api.md.

LA COOKIE DEL TURNO (corte 1.1)

    Al registrarse, el celular recibe una cookie firmada (HMAC con TURNOS_SECRETO)
    con el id del turno, HttpOnly, valida hasta las 06:00 del dia siguiente. Con ella,
    al volver a escanear el QR la pagina muestra el turno y permite «Me voy» o
    «Registrar salida». La pagina guarda ademas el mismo token en localStorage y lo
    manda en X-Turno-Token, por si el navegador pierde la cookie.

LO QUE NO SE REGISTRA

    Ni el nombre del chofer ni la placa van al log. La IP se guarda solo como
    huella (hash con sal), para los limites.
"""
import hmac
import hashlib
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, time, timedelta

from flask import Flask, Response, jsonify, make_response, render_template, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from pathlib import Path

from almacen import Almacen, TZ, TIPOS_EVENTO, _dt
import base64

import citas as CITAS
from viajes import ErrorViaje, Viajes
from entradas import Entradas
from atencion import Atencion
from config import Config
from estimador import duracion_turno, estimar, texto_para_chofer, siguiente_dia_habil
from existencia import Existencia
from jornada import Jornada
from parametros import Parametros
from recibo import Recibo
from resumen import ResumenDiario
from resolucion import ErrorDecision, Resolucion
import diferencias as DIF
from validar import MOTIVOS, RE_UUID, validar_envio
from bot import Bot
from eventos import Avisador
from miniapp import crear_blueprint
from repositorio_av import RepoAvisos
from repositorio_id import RepoIdentidad
from repositorio_rec import RepoRecepcion
import salud as SALUD
from salidas import Adjuntos, SalidaDesarrollo, SalidaN8n
from sic_lectura import SIC
from telegram_api import TelegramAPI, escapar


# La navegación de la mini app (21/10): la dirección de cada pantalla, compartida con miniapp.py y con banco_render.js.
RUTAS_APP = json.loads((Path(__file__).resolve().parent / "plantillas" / "app" / "rutas.json").read_text(encoding="utf-8"))


def ruta_app(pantalla, id_):
    return RUTAS_APP["pantallas"][pantalla].replace("{id}", str(id_))

log = logging.getLogger("turnos")
RE_ENTRADA = re.compile(r"^(\d{3})-([a-z0-9]{6,40})$")
RE_PROVEEDOR = re.compile(r"^[A-Za-z0-9]{1,20}$")
LIMITE_API = 100
EMPRESAS_MAX = 8
HORA_FIN_COOKIE = time(6, 0)          # la cookie del turno vale hasta las 06:00 del día siguiente


def error(status, codigo, mensaje, campos=None, **extra):
    cuerpo = {"error": {"codigo": codigo, "mensaje": mensaje}}
    if campos:
        cuerpo["error"]["campos"] = campos
    cuerpo["error"].update(extra)
    return jsonify(cuerpo), status


def _texto(v, largo):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:largo]


def crear_app(cfg=None, almacen=None, parametros=None, telegram_api=None, salida=None, sic=None):
    cfg = cfg or Config()
    alm = almacen or Almacen(cfg.base)
    alm.asegurar_puertas(cfg.puertas)
    alm.asegurar_pantallas(cfg.puertas)
    par = parametros or Parametros(cfg.parametros_dir or None)
    secreto = (cfg.secreto or cfg.api_clave or secrets.token_hex(32)).encode()
    # Corte 2, F1: identidad, avisos y el bot (el único receptor de Telegram).
    ids = RepoIdentidad(alm.base, reloj=alm.reloj, dev_todas=(cfg.dev_todas if not cfg.es_produccion else None),      # la MISMA base del almacén (en los bancos, la de pruebas)
                        rol_prueba=(cfg.rol_prueba if not cfg.es_produccion else None), dev_usuarios=(cfg.dev_todas, cfg.dev_usuario))  # 03/11: el rol de prueba
    rav = RepoAvisos(alm.base, reloj=alm.reloj)
    tg = telegram_api or TelegramAPI(cfg.bot_token)
    if salida is None:
        salida = SalidaN8n(cfg.n8n_webhook, cfg.n8n_token) if cfg.salida == "n8n" else SalidaDesarrollo(tg, cfg.salida_dir)
    # Etapa 5: el avisador sabe las puertas (el almacén en la línea 2 solo a quien tiene más de una), el calendario (horas hábiles)
    # y lo general de avisos.json (la transición al bot de auditoría).
    avisador = Avisador(ids, rav, par.plazos_aviso, salida, puertas=cfg.puertas, calendario=par.calendario, config=par.avisos_config)
    bot = Bot(tg, ids, avisador, alm, cfg.base_url, cfg.bot_username, rav)
    # Corte 2, F2: la recepción como proceso del servicio: el SIC solo lectura, la REC y la copia al WMS, la atención.
    rec = RepoRecepcion(alm.base, reloj=alm.reloj)
    if sic is None:
        sic = SIC.desde_env()

    def resolver_adjunto(a):
        """Etapa 5: los bytes de un adjunto de un aviso (una foto o un documento de una REC), para Telegram directo y el correo."""
        if a.get("tipo") == "foto_turno":          # E3: la foto de la factura (la puerta)
            f = alm.foto(a.get("turno_id"), a["id"])
            return {"nombre": a.get("nombre"), "mime": f[0], "datos": f[1]} if f else None
        if a.get("tipo") == "foto":
            f = rec.foto(a["id"])
            return {"nombre": a.get("nombre"), "mime": f[0], "datos": f[1]} if f else None
        if a.get("tipo") == "documento" and hasattr(rec, "documento"):
            d = rec.documento(a["id"])
            return {"nombre": d["nombre"], "mime": d["mime"], "datos": d["datos"]} if d and d.get("datos") else None
        return None

    adj = getattr(salida, "adjuntos", None)
    if adj is not None and adj.resolver is None:
        adj.resolver, adj.base_url = resolver_adjunto, (cfg.base_url or "").rstrip("/")
    atencion = Atencion(alm, par, sic, rec, ids, avisador, cfg.puertas, cfg.foto_max_bytes)

    def accion_atender(perfil, datos, ctx):
        """El botón «Atender» del aviso: toma el turno y manda el enlace de un solo uso que abre la mini app en él."""
        t = atencion.atender(str(datos or "").strip(), perfil)
        token = ids.crear_enlace_pc(perfil["usuario_id"])
        enlace = "%s/app/pc/%s?ir=%s" % (cfg.base_url, token, ruta_app("turno", t["id"]))
        tg.send_message(ctx["chat_id"], "Turno %s es suyo. Siga en la mini app (enlace de un solo uso, vale 10 minutos):\n%s" % (t["numero"], escapar(enlace)))
        return {"texto": "Turno %s es suyo." % t["numero"]}

    bot.registrar_accion("atender", accion_atender)
    # Corte 2, F3: el conteo de existencia y los recuentos.
    existencia = Existencia(alm, par, sic, rec, ids, avisador, cfg.puertas)
    atencion.existencia = existencia

    def accion_tomar(perfil, datos, ctx):
        """El botón «Tomar» de un conteo: lo toma y manda el enlace de un solo uso que abre la mini app en él."""
        c = existencia.tomar(str(datos or "").strip(), perfil, origen="bot")
        token = ids.crear_enlace_pc(perfil["usuario_id"])
        enlace = "%s/app/pc/%s?ir=%s" % (cfg.base_url, token, ruta_app("conteo", c["conteo_id"]))
        tg.send_message(ctx["chat_id"], "%s %s es suyo. Siga en la mini app (enlace de un solo uso, vale 10 minutos):\n%s"
                        % ("Recuento" if c.get("tipo") == "recuento" else "Conteo", escapar(c["conteo_id"]), escapar(enlace)))
        return {"texto": "%s es suyo." % c["conteo_id"]}

    bot.registrar_accion("tomar", accion_tomar)
    # Corte 2, F4: las diferencias que quedan después del recuento.
    resolucion = Resolucion(alm, par, rec, ids, avisador, cfg.puertas)
    existencia.resolucion = resolucion

    def enlace_pc(perfil, ruta):
        return "%s/app/pc/%s?ir=%s" % (cfg.base_url, ids.crear_enlace_pc(perfil["usuario_id"]), ruta)

    def mandar_enlace(ctx, perfil, ruta, texto):
        tg.send_message(ctx["chat_id"], "%s Siga en la mini app (enlace de un solo uso, vale 10 minutos):\n%s" % (texto, escapar(enlace_pc(perfil, ruta))))

    # C5 (28/10): las diferencias se deciden en el WMS (Recepción → Diferencias); los botones viejos solo lo recuerdan.
    EN_WMS = "Las diferencias se deciden en el WMS: Recepción → Diferencias, en la PC. Aquí solo se consultan."

    def accion_decidir(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("diferencia", str(datos or "").strip()), EN_WMS)
        return {"texto": "Se decide en el WMS."}

    def accion_verdif(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("diferencia", str(datos or "").strip()), "")
        return {"texto": "Abra la diferencia en la mini app."}

    # Etapa 5 (E4): los botones Aprobar / Rechazar / Registrar referencia / Tomar la investigación salieron del bot: todo eso se decide en el WMS.
    for nombre, fn in (("decidir", accion_decidir), ("verdif", accion_verdif)):
        bot.registrar_accion(nombre, fn)
    # Corte 2, F5: la llegada.
    recibo = Recibo(alm, par, rec, ids, avisador, cfg.puertas, cfg.foto_max_bytes, sic=sic)      # E3: el costo de la OC al confirmar
    existencia.recibo = recibo
    # Corte 2, F6: el resumen diario (18:30, avisos.json) a compras y contabilidad por correo y al aprobador por Telegram.
    resumen = ResumenDiario(alm, par, rec, ids, avisador, cfg.salida_dir)
    # Corte 3, C4: la entrada del ERP ligada a la REC (lectura del SIC cada 10 minutos; la tarea a Compras a los N días hábiles).
    entradas = Entradas(alm, par, sic, rec, ids, avisador, cfg.puertas)

    def accion_llegada(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("llegada", str(datos or "").strip()), "La llegada se cuenta en la mini app, a ciegas.")
        return {"texto": "Abra la llegada en la mini app."}

    def accion_verrec(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("recepcion", str(datos or "").strip()), "")
        return {"texto": "Abra la REC en la mini app."}

    def accion_autorizar_ne(perfil, datos, ctx):
        l = recibo.autorizar_no_esperado(str(datos or "").strip(), perfil, "autorizado", origen="bot")
        return {"texto": "%s autorizado." % (l.get("descripcion") or l["master_id"])}

    def accion_rechazar_ne(perfil, datos, ctx):
        """Etapa 5 (D4): «Rechazar» desde el bot va sin nota. 04/11: el conduce de devolución lo hace el encargado (al confirmar, o en la ficha si ya se confirmó)."""
        l = recibo.autorizar_no_esperado(str(datos or "").strip(), perfil, "rechazado", origen="bot")
        return {"texto": texto_rechazo(l)}

    def texto_rechazo(l):
        que = l.get("descripcion") or l["master_id"]
        if l.get("devolver"):
            return "%s rechazado. Se avisó a los encargados: lo devuelven en un conduce antes de que salga el camión." % que
        return "%s rechazado. El encargado lo devuelve en el conduce al confirmar la llegada." % que

    for nombre, fn in (("llegada", accion_llegada), ("verrec", accion_verrec), ("autorizar_ne", accion_autorizar_ne), ("rechazar_ne", accion_rechazar_ne)):
        bot.registrar_accion(nombre, fn)

    def accion_verviaje(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("viaje", str(datos or "").strip()), "")
        return {"texto": "Abra el viaje en la mini app."}

    bot.registrar_accion("verviaje", accion_verviaje)

    def accion_verexp(perfil, datos, ctx):
        """05/11: el [Ver] de la bandera «conteo corregido» abre el expediente (lo ven el Admin / auditor y Gerencia)."""
        mandar_enlace(ctx, perfil, ruta_app("expediente", str(datos or "").strip()), "")
        return {"texto": "Abra el expediente en la mini app."}

    bot.registrar_accion("verexp", accion_verexp)

    # Etapa 5 (E3): los [Ver] de la oficina abren la ficha de oficina (de la REC, del turno o del viaje, según la etapa)
    def accion_ver_oficina(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("oficina", str(datos or "").strip()), "")
        return {"texto": "Abra la ficha de oficina en la mini app."}

    def accion_ver_oficina_turno(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("oficina_turno", str(datos or "").strip()), "")
        return {"texto": "Abra la ficha de oficina en la mini app."}

    def accion_ver_oficina_viaje(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("oficina_viaje", str(datos or "").strip()), "")
        return {"texto": "Abra la ficha de oficina en la mini app."}

    for nombre, fn in (("ver_oficina", accion_ver_oficina), ("ver_oficina_turno", accion_ver_oficina_turno), ("ver_oficina_viaje", accion_ver_oficina_viaje)):
        bot.registrar_accion(nombre, fn)
    # Corte 3, C2: la OC con QR y el aviso «voy de camino» del chofer.
    viajes = Viajes(alm, par, avisador, cfg.base_url, cfg.puertas, sic=sic)
    viajes.existencia = existencia          # C3: el conteo provisional nace con el aviso y muere con el viaje
    viajes.rec = rec                        # 29/10: las copias oc.enlace (la dirección del QR de la OC) hacia el WMS
    atencion.viajes = viajes                # C9: el encargado corrige el viaje del turno antes de crear la REC
    existencia.entradas = entradas          # C9: antes de medir lo recibido sin entrada en el SIC, una vuelta del ligado (no se suma dos veces)
    # Etapa 5 (E1): el vigilante por minuto (mensajes 6, 9 y 10) y sus botones.
    jornada = Jornada(alm, par, rec, ids, avisador, atencion, existencia, resolucion, viajes, cfg.puertas)
    atencion.jornada = jornada
    jornada.recibo = recibo                 # 07/11: la confirmación pasa a quien contó si ningún encargado confirma
    atencion.al_salir = recibo.camion_salio  # 07/11: el camión salió con lo sin OC sin decidir

    def accion_salio(perfil, datos, ctx):
        t = atencion.salida(str(datos or "").strip(), perfil, origen="bot")
        return {"texto": "Salida del turno %s registrada." % t["numero"]}

    def accion_cancelar_turnos(perfil, datos, ctx):
        n = atencion.cancelar_turnos_cierre(str(datos or "").strip(), perfil)
        return {"texto": "%d turno%s cancelado%s (fin del día)." % (n, "" if n == 1 else "s", "" if n == 1 else "s")}

    def accion_camiones(perfil, datos, ctx):
        alm_ = str(datos or "").strip()
        mandar_enlace(ctx, perfil, "/app/cola" + ("?almacen=" + alm_ if alm_ else ""), "")
        return {"texto": "Abra los camiones de hoy en la mini app."}

    def accion_confirmar(perfil, datos, ctx):
        mandar_enlace(ctx, perfil, ruta_app("llegada", str(datos or "").strip()), "La confirmación de la llegada se hace en la mini app.")
        return {"texto": "Confirme la llegada en la mini app."}

    def accion_testigo(perfil, datos, ctx):
        recibo.confirmar_testigo(str(datos or "").strip(), perfil, origen="bot")       # 07/11: el chofer se negó a firmar
        return {"texto": "Listo: quedó que el chofer se negó a firmar, con usted de testigo."}

    for nombre, fn in (("salio", accion_salio), ("cancelar_turnos", accion_cancelar_turnos), ("camiones", accion_camiones), ("confirmar", accion_confirmar),
                       ("testigo", accion_testigo)):
        bot.registrar_accion(nombre, fn)
    app = Flask(__name__, template_folder="plantillas")
    app.register_blueprint(crear_blueprint(cfg, ids, rav, avisador, secreto, atencion, existencia, resolucion, recibo, viajes=viajes))
    # El multipart trae sus separadores: un poco de holgura sobre el tope de las fotos.
    app.config["MAX_CONTENT_LENGTH"] = cfg.envio_max_bytes + 256 * 1024
    app.json.ensure_ascii = False
    def regenerar_citas():
        """C1 (28/10): citas.json desde el SIC (solo SELECT); el hilo de tareas lo llama los lunes a las 06:00 y al arrancar si está viejo."""
        if not sic or not sic.disponible:
            return None
        return CITAS.regenerar(sic, par.carpeta, alm.ahora().date())

    app.extensions["turnos"] = {"cfg": cfg, "almacen": alm, "parametros": par, "ids": ids, "avisos": rav, "avisador": avisador, "bot": bot, "jornada": jornada,
                                "sic": sic, "recepcion": rec, "atencion": atencion, "existencia": existencia, "resolucion": resolucion, "recibo": recibo, "resumen": resumen,
                                "regenerar_citas": regenerar_citas, "viajes": viajes, "entradas": entradas}
    if cfg.proxy:
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    def huella():
        return alm.huella(request.remote_addr or "?")

    def puerta_de(entrada):
        m = RE_ENTRADA.match(entrada or "")
        return alm.puerta(m.group(1), m.group(2)) if m else None

    # ── la cookie del turno ───────────────────────────────────────────────
    def firmar(turno_id):
        return turno_id + "." + hmac.new(secreto, turno_id.encode(), hashlib.sha256).hexdigest()[:32]

    def turno_del_token(token, puerta):
        """El turno de un token firmado, si la firma vale, es de esa puerta y es de hoy o de ayer."""
        partes = str(token or "").split(".")
        if len(partes) != 2 or not RE_UUID.match(partes[0]):
            return None
        if not hmac.compare_digest(firmar(partes[0]), token):
            return None
        t = alm.obtener(partes[0])
        if not t or t["puerta"] != puerta:
            return None
        hoy = alm.ahora().date()
        if t["fecha"] < (hoy - timedelta(days=1)).isoformat():
            return None
        return t

    def mi_turno_de(puerta):
        token = request.headers.get("X-Turno-Token") or request.cookies.get("turno_" + puerta)
        return turno_del_token(token, puerta) if token else None

    def poner_cookie(resp, turno):
        ahora = alm.ahora()
        fin = datetime.combine(ahora.date() + timedelta(days=1), HORA_FIN_COOKIE, tzinfo=TZ)
        resp.set_cookie("turno_" + turno["puerta"], firmar(turno["id"]), max_age=max(60, int((fin - ahora).total_seconds())),
                        httponly=True, samesite="Lax", secure=request.is_secure, path="/t/")
        return resp

    # ── la estimación ─────────────────────────────────────────────────────
    def duracion_de(t, almacen, duraciones):
        prov = alm.proveedor(almacen, t.get("proveedor_id")) if t.get("proveedor_id") else None
        nombre = t.get("proveedor_nombre") or (prov["nombre"] if prov else None)
        minutos, _ = duracion_turno(duraciones, proveedor=nombre, unidades=(prov["unidades"] if prov else None), almacen=almacen)
        return minutos

    def estimar_para(almacen, proveedor_id=None, proveedor_nombre=None, excluir_id=None, antes_de=None):
        """
        La estimación de un camión nuevo (o de uno en espera: `excluir_id` lo saca de la cola y
        `antes_de` deja solo los que llegaron antes que él).
        """
        duraciones = par.duraciones()
        cfg_alm = par.almacen(almacen, alm.ahora().date())      # con la apertura real de ese día de la semana, si la hay
        cola = alm.cola(almacen)
        if excluir_id:
            cola = [t for t in cola if t["id"] != excluir_id]
        if antes_de is not None:
            cola = [t for t in cola if t["estado"] == "atencion" or (t["llegada"], t["numero"]) < antes_de]
        for t in cola:
            t["duracion_min"] = duracion_de(t, almacen, duraciones)
        dur = duracion_de({"proveedor_id": proveedor_id, "proveedor_nombre": proveedor_nombre}, almacen, duraciones)
        return estimar(cola, alm.ahora(), cfg_alm, dur)

    def estimacion_json(r):
        # 28/10: al chofer no se le manda la hora estimada (ni en la página ni en el JSON); se guarda en el turno para el almacén y el WMS.
        return {"delante": r["delante"],
                "fuera_de_horario": bool(r.get("fuera_de_horario")), "motivo": r.get("motivo"),
                "sin_hora_motivo": r.get("sin_hora_motivo"), "mensaje": texto_para_chofer(r),
                "antes_de_apertura": bool(r.get("antes_de_apertura")),
                "apertura": r["apertura"].strftime("%H:%M") if r.get("apertura") else None,
                "vuelva": r["vuelva"].isoformat() if r.get("vuelva") else None}

    def estado_json(t, recalcular=True):
        """Lo que ve el chofer de su turno, con la posición y la hora al día."""
        est = dict(t["estimacion"])
        est["mensaje"] = ""
        if recalcular and t["estado_cola"] == "espera":
            r = estimar_para(t["almacen"], t["proveedor_id"], t["proveedor_nombre"], excluir_id=t["id"],
                             antes_de=(_dt(t["llegada"]), t["numero"]))
            est = estimacion_json(r)
        else:
            est = {"delante": est.get("delante"), "fuera_de_horario": est.get("fuera_de_horario"), "mensaje": ""}
        return {"id": t["id"], "numero": t["numero"], "almacen": t["almacen"], "fecha": t["fecha"], "hora": t["llegada"][11:16],
                "estado": t["estado_cola"], "llamado": t["estado_cola"] == "atencion", "llamado_en": t["llamado_en"],
                "salida": t["salida"][11:16] if t["salida"] else None, "cancelado_por": t["cancelado_por"],
                "puede_irse": t["estado_cola"] == "espera", "puede_salir": t["estado_cola"] == "atendido" and not t["salida"],
                "estimacion": est, "empresa": t["proveedor_nombre"] or t["empresa_texto"]}

    @app.after_request
    def cabeceras(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        if resp.mimetype == "text/html":
            resp.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' blob: data:; style-src 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline' https://telegram.org; connect-src 'self'; form-action 'self'; frame-ancestors 'none'")
        return resp

    # ── página pública ────────────────────────────────────────────────────
    @app.get("/t/<entrada>")
    def formulario(entrada):
        p = puerta_de(entrada)
        if not p:
            return render_template("no_existe.html"), 404
        h = huella()
        espera = alm.espera_para(h, "form", 60, cfg.lim_form_min)
        if espera:
            return render_template("no_existe.html", espera=espera), 429
        alm.anotar(h, "form")
        mio = None if request.args.get("nuevo") else mi_turno_de(p["puerta"])
        return render_template("turno.html", almacen=p["almacen"], motivos=MOTIVOS,
                               fotos_max=cfg.fotos_max, foto_max_mb=cfg.foto_max_bytes // (1024 * 1024),
                               mi_turno=estado_json(mio) if mio else None)

    @app.post("/t/<entrada>")
    def registrar(entrada):
        p = puerta_de(entrada)
        if not p:
            return error(404, "no_existe", "Esta dirección no existe.")
        h = huella()
        espera = max(alm.espera_para(h, "envio", 60, cfg.lim_envios_min),
                     alm.espera_para(h, "envio", 3600, cfg.lim_envios_hora))
        if espera:
            return error(429, "demasiados_intentos",
                         "Demasiados envíos desde este teléfono. Intente en %d segundos." % espera,
                         reintentar_en=espera)
        alm.anotar(h, "envio")
        f = request.form
        if f.get("sitio_web"):                       # campo trampa: ninguna persona lo ve ni lo llena
            return error(400, "datos_invalidos", "No se pudo registrar.")
        envio_id = (f.get("envio_id") or "").strip()
        if not RE_UUID.match(envio_id):
            return error(400, "datos_invalidos", "Recargue la página e intente de nuevo.")
        fotos = [archivo.read() for archivo in request.files.getlist("fotos") if archivo]
        datos, limpias, errores = validar_envio(f, fotos, cfg.fotos_max, cfg.foto_max_bytes)
        # La empresa (opcional): un proveedor de la lista del almacén, o el texto que escribió.
        proveedor_id, proveedor_nombre = "", ""
        pid = (f.get("proveedor_id") or "").strip()
        if pid and RE_PROVEEDOR.match(pid):
            prov = alm.proveedor(p["almacen"], pid)
            if prov:
                proveedor_id, proveedor_nombre = prov["proveedor_id"], prov["nombre"]
        empresa_texto = _texto(f.get("empresa_texto"), 60) if not proveedor_id else ""
        # C9 (29/10): si el proveedor avisó que venía, la puerta preguntó qué OC trae este camión (o «ninguna de estas»)
        ocs = [o for o in dict.fromkeys(re.sub(r"[^0-9]", "", str(x))[:20] for x in f.getlist("ocs")) if len(o) >= 3][:10]
        ocs_declaradas = "ninguna" if (f.get("ocs_ninguna") or "").strip() == "1" else ",".join(ocs)
        if errores:
            codigo = "no_es_imagen" if "no es una imagen" in errores.get("fotos", "") else "datos_invalidos"
            status = 415 if codigo == "no_es_imagen" else 400
            return error(status, codigo, "Revise los datos marcados.", campos=errores)
        r = estimar_para(p["almacen"], proveedor_id, proveedor_nombre)
        extra = {"proveedor_id": proveedor_id, "proveedor_nombre": proveedor_nombre, "empresa_texto": empresa_texto,
                 "hora_estimada": r["hora"].isoformat(timespec="seconds") if r.get("hora") else None,
                 "delante": r["delante"], "fuera_de_horario": r.get("fuera_de_horario"), "ocs_declaradas": ocs_declaradas}
        if r.get("sin_turno"):
            # Solo con el interruptor negar_fuera_de_horario del almacén (D13). Queda para medir, sin numerar.
            if not alm.obtener_por_envio(envio_id.lower()):
                alm.registrar_intento(p["puerta"], p["almacen"], extra["hora_estimada"], empresa_texto, proveedor_id, r["motivo"])
            return error(409, "sin_turno", texto_para_chofer(r), motivo=r["motivo"], vuelva=r["vuelva"].isoformat(),
                         estimacion=estimacion_json(r))
        turno, nuevo = alm.crear_turno(p["puerta"], p["almacen"], datos, limpias, envio_id.lower(), h, extra)
        if nuevo:
            log.info("turno nuevo: puerta %s, numero %s, %d foto(s)%s", turno["puerta"], turno["numero"], len(turno["fotos"]),
                     ", fuera de horario" if r.get("fuera_de_horario") else "")
            if r.get("fuera_de_horario"):
                alm.registrar_intento(p["puerta"], p["almacen"], extra["hora_estimada"], empresa_texto, proveedor_id, r["motivo"], turno["id"])
            try:
                atencion.turno_nuevo(turno)              # corte 2: el aviso a los ALMACEN del almacén
            except Exception:  # noqa: BLE001 — el aviso nunca le quita el turno al chofer
                log.exception("aviso turno.nuevo del turno %s", turno["id"])
            try:
                v = viajes.cumplir_con_turno(turno)   # corte 3: el turno del QR cumple el viaje avisado («voy de camino»)
                if v:
                    log.info("turno %s cumple el viaje %s", turno["numero"], v["viaje_id"])
            except Exception:  # noqa: BLE001
                log.exception("viaje del turno %s", turno["id"])
            try:
                atencion.etapa_llego(alm.obtener(turno["id"]) or turno)     # etapa 5 (E3): «llegó al 101» a la oficina, con la foto de la factura
            except Exception:  # noqa: BLE001
                log.exception("etapa.llego del turno %s", turno["id"])
        est = estimacion_json(r) if nuevo else estado_json(turno)["estimacion"]
        cuerpo = {"ok": True, "repetido": not nuevo, "token": firmar(turno["id"]),
                  "turno": {"id": turno["id"], "numero": turno["numero"], "almacen": turno["almacen"], "fecha": turno["fecha"],
                            "hora": turno["llegada"][11:16], "estado": turno["estado_cola"]},
                  "estimacion": est}
        resp = make_response(jsonify(cuerpo), 201 if nuevo else 200)
        return poner_cookie(resp, turno)

    # ── corte 3, C2: la OC con QR y «voy de camino» (pública, sin datos del chofer) ──
    @app.get("/oc/<codigo>")
    def oc_pagina(codigo):
        h = huella()
        espera = alm.espera_para(h, "form", 60, cfg.lim_form_min)
        if espera:
            return render_template("no_existe.html", espera=espera), 429
        alm.anotar(h, "form")
        p = viajes.pagina(codigo)
        if not p:
            return render_template("no_existe.html"), 404
        if p.get("recibida"):                        # 29/10: cerrada o recibida completa en el SIC
            return render_template("no_existe.html", recibida=True)
        return render_template("oc.html", p=p)

    @app.get("/oc/<codigo>/qr.png")
    def oc_qr(codigo):
        """El QR del enlace, para la OC impresa desde el WMS (el navegador de Compras lo carga del servicio; nada sale a internet)."""
        h = huella()
        if alm.espera_para(h, "form", 60, cfg.lim_form_min):
            return error(429, "demasiados_intentos", "Espere un minuto.")
        alm.anotar(h, "form")
        p = viajes.pagina(codigo)
        if not p:
            return render_template("no_existe.html"), 404
        resp = make_response(viajes.qr_png(p["orden"], p["codigo"], escala=8))
        resp.mimetype = "image/png"
        return resp

    @app.get("/oc/<codigo>/imprimir")
    def oc_imprimir(codigo):
        """La OC para imprimir con su QR: la abre el módulo «Imprimir OC» del WMS en el navegador de Compras (mismo origen que el QR: sin contenido mixto)."""
        h = huella()
        if alm.espera_para(h, "form", 60, cfg.lim_form_min):
            return render_template("no_existe.html", espera=60), 429
        alm.anotar(h, "form")
        p = viajes.para_imprimir(codigo)
        if not p:
            return render_template("no_existe.html"), 404
        return render_template("oc_imprimir.html", p=p)

    @app.post("/oc/<codigo>")
    def oc_avisar(codigo):
        h = huella()
        espera = alm.espera_para(h, "envio", 60, cfg.lim_envios_min)
        if espera:
            return error(429, "demasiados_intentos", "Demasiados avisos desde este teléfono. Intente en %d segundos." % espera, reintentar_en=espera)
        alm.anotar(h, "envio")
        f = request.form
        try:
            v = viajes.avisar(codigo, f.getlist("otras"), f.get("lat"), f.get("lon"), f.get("manual"), h)
        except ErrorViaje as e:
            return error(404 if "no existe" in str(e) else 400, "sin_aviso", str(e))
        log.info("viaje %s: %s viene al %s (hora por %s)", v["viaje_id"], v["proveedor_nombre"], v["almacen"], v["estimacion_fuente"])
        return jsonify({"ok": True, "viaje": viajes.ver(v["viaje_id"])}), (201 if v.get("nuevo") else 200)

    @app.post("/oc/<codigo>/cancelar")
    def oc_cancelar(codigo):
        h = huella()
        alm.anotar(h, "envio")
        try:
            v = viajes.cancelar(codigo, "chofer")
        except ErrorViaje as e:
            return error(400, "sin_aviso", str(e))
        return jsonify({"ok": True, "viaje": viajes.ver(v["viaje_id"])})

    @app.post("/api/v1/oc/enlaces")
    def oc_enlaces():
        """El WMS pide el enlace (y el QR) de cada OC que va a imprimir: {"almacen", "ordenes": [...], "qr": true, "usuario"}."""
        cuerpo = request.get_json(force=True, silent=True) or {}
        ordenes = cuerpo.get("ordenes") or []
        if not isinstance(ordenes, list) or len(ordenes) > 50:
            return error(400, "datos_invalidos", "ordenes debe ser una lista (máximo 50).")
        try:
            out = viajes.enlaces(str(cuerpo.get("almacen") or "").strip(), ordenes, str(cuerpo.get("usuario") or "wms"))
        except ErrorViaje as e:
            return error(400, "datos_invalidos", str(e))
        if cuerpo.get("qr"):
            for o, e in out.items():
                if e.get("codigo"):
                    e["qr_png"] = "data:image/png;base64," + base64.b64encode(viajes.qr_png(o, e["codigo"])).decode("ascii")
        return jsonify({"ok": True, "enlaces": out})

    @app.post("/api/v1/oc/revocar")
    def oc_revocar():
        """29/10: el QR de la OC se filtró: {"almacen", "orden", "usuario"} → nace otro código (el viejo muere al instante); el WMS guarda la dirección nueva."""
        cuerpo = request.get_json(force=True, silent=True) or {}
        try:
            e = viajes.revocar(str(cuerpo.get("almacen") or "").strip(), str(cuerpo.get("orden") or "").strip(), str(cuerpo.get("usuario") or "wms"))
        except ErrorViaje as x:
            return error(400, "datos_invalidos", str(x))
        log.info("enlace de la OC %s del %s revocado por %s (%d veces)", e["orden"], e["almacen"], cuerpo.get("usuario") or "wms", e["revocaciones"])
        return jsonify({"ok": True, "enlace": e})

    # ── Corte 3, C5: las decisiones sobre las diferencias llegan del módulo «Diferencias» del WMS, con el UsuarioID del WMS ──
    def decision_wms(accion, ident):
        cuerpo = request.get_json(force=True, silent=True) or {}
        uid = str(cuerpo.get("usuario") or "").strip()
        perfil = ids.perfil(uid) if uid else None
        if not perfil or not perfil.get("activo"):
            return error(403, "usuario_desconocido", "El usuario %s no está en la copia de WMS_Usuarios del servicio." % (uid or "?"))
        try:
            dif_id = DIF.aplicar_decision(resolucion, dict(cuerpo, accion=accion, id=ident), perfil, origen="wms")
        except ErrorDecision as e:
            return error(400, "decision", str(e))
        except ValueError as e:
            return error(400, "datos_invalidos", str(e))
        return jsonify({"ok": True, "diferencia": resolucion.fila_wms(dif_id)})

    @app.post("/api/v1/diferencias/<dif_id>/decidir")
    def api_dif_decidir(dif_id):
        return decision_wms("decidir", dif_id)

    @app.post("/api/v1/ajustes/<ajuste_id>/aprobar")
    def api_ajuste_aprobar(ajuste_id):
        return decision_wms("aprobar", ajuste_id)

    @app.post("/api/v1/ajustes/<ajuste_id>/rechazar")
    def api_ajuste_rechazar(ajuste_id):
        return decision_wms("rechazar", ajuste_id)

    @app.post("/api/v1/ajustes/<ajuste_id>/referencia")
    def api_ajuste_referencia(ajuste_id):
        return decision_wms("referencia", ajuste_id)

    @app.post("/api/v1/investigaciones/<inv_id>/tomar")
    def api_inv_tomar(inv_id):
        return decision_wms("tomar_investigacion", inv_id)

    @app.post("/api/v1/investigaciones/<inv_id>/cerrar")
    def api_inv_cerrar(inv_id):
        return decision_wms("cerrar_investigacion", inv_id)

    @app.get("/t/<entrada>/empresas")
    def empresas(entrada):
        p = puerta_de(entrada)
        if not p:
            return error(404, "no_existe", "Esta dirección no existe.")
        h = huella()
        if alm.espera_para(h, "empresas", 60, cfg.lim_empresas_min):
            return error(429, "demasiados_intentos", "Demasiadas búsquedas. Espere un momento.")
        alm.anotar(h, "empresas")
        q = _texto(request.args.get("q"), 60)
        empresas = alm.buscar_empresas(p["almacen"], q, EMPRESAS_MAX) if len(q) >= 3 else []
        hoy = alm.ahora().date().isoformat()
        for e in empresas:                         # C9 (29/10): si ese proveedor avisó que venía, la puerta pregunta qué OC trae este camión
            en_camino = viajes.en_camino_de(p["almacen"], e["id"], hoy)
            if en_camino:
                e["en_camino"] = en_camino
            # 02/11: aunque no haya avisado, la puerta ofrece sus últimas 5 OC abiertas (lo que mandó el WMS) para que el chofer marque las que trae
            prov = alm.proveedor(p["almacen"], e["id"]) or {}
            esperadas = prov.get("esperadas") or []
            if isinstance(esperadas, str):
                try:
                    esperadas = json.loads(esperadas)
                except ValueError:
                    esperadas = []
            ocs = sorted([x for x in esperadas if isinstance(x, dict) and x.get("orden")], key=lambda x: str(x.get("fecha") or ""), reverse=True)[:5]
            if ocs:
                e["ocs"] = [{"orden": str(x["orden"]), "fecha": str(x.get("fecha") or "")} for x in ocs]
        return jsonify({"empresas": empresas})

    def con_mi_turno(entrada, fn):
        p = puerta_de(entrada)
        if not p:
            return error(404, "no_existe", "Esta dirección no existe.")
        h = huella()
        if alm.espera_para(h, "miturno", 60, cfg.lim_miturno_min):
            return error(429, "demasiados_intentos", "Demasiadas consultas. Espere un momento.")
        alm.anotar(h, "miturno")
        t = mi_turno_de(p["puerta"])
        if not t:
            return error(404, "sin_turno_propio", "Este teléfono no tiene un turno registrado hoy.")
        return fn(t)

    @app.get("/t/<entrada>/mi-turno")
    def mi_turno(entrada):
        return con_mi_turno(entrada, lambda t: jsonify(estado_json(t)))

    @app.post("/t/<entrada>/me-voy")
    def me_voy(entrada):
        def hacer(t):
            resultado, t2 = alm.me_voy(t["id"])
            if resultado != "ok":
                return error(409, "estado_no_permite", "El turno ya no está en espera (%s)." % t["estado_cola"])
            log.info("turno %s del %s: el chofer se fue sin ser atendido", t["numero"], t["almacen"])
            try:
                atencion.chofer_se_fue(t2)
            except Exception:  # noqa: BLE001
                log.exception("cierre del aviso del turno %s", t["id"])
            return jsonify(estado_json(t2, recalcular=False))
        return con_mi_turno(entrada, hacer)

    @app.post("/t/<entrada>/salida")
    def salida(entrada):
        def hacer(t):
            resultado, t2 = alm.salida_qr(t["id"])
            if resultado == "repetido":
                return jsonify(estado_json(t2, recalcular=False))
            if resultado != "ok":
                return error(409, "estado_no_permite", "La salida solo se registra con el turno atendido (está %s)." % t["estado_cola"])
            log.info("turno %s del %s: salida registrada por el chofer", t["numero"], t["almacen"])
            try:
                atencion.cerrar_eventos(t["id"], "chofer", "✓ El chofer registró la salida con su QR.", "salida")   # etapa 5: el mensaje 6 se retira
            except Exception:  # noqa: BLE001
                log.exception("cierre del aviso de salida del turno %s", t["id"])
            atencion.despues_de_salida(t["id"])                                  # 07/11: lo sin OC sin decidir
            return jsonify(estado_json(t2, recalcular=False))
        return con_mi_turno(entrada, hacer)

    # ── la pantalla de la TV (corte 1.1, D14; C1 28/10): solo número y hora de los turnos; la agenda de hoy con citas por proveedor ──
    def pantalla_de(entrada):
        m = RE_ENTRADA.match(entrada or "")
        return alm.pantalla(m.group(1), m.group(2)) if m else None

    def datos_pantalla(almacen):
        ahora = alm.ahora()
        turnos = alm.turnos_del_dia(almacen)
        proveedores_wms = alm.proveedores(almacen)
        esperadas_de = {}                                          # 02/11: las OC abiertas de cada proveedor (lo que mandó el WMS), para el detalle del turno
        for pw in proveedores_wms:
            esp = pw.get("esperadas") or []
            if isinstance(esp, str):
                try:
                    esp = json.loads(esp)
                except ValueError:
                    esp = []
            esperadas_de[str(pw.get("proveedor_id") or pw.get("id") or "")] = esp

        def turno_tv(t):
            """02/11: lo que la ventana del detalle de la TV muestra de un turno: empresa, chofer y placa (decisión del 02/11; la factura no),
            las OC que dijo traer con sus productos (o todas las abiertas del proveedor si no marcó ninguna) y el viaje avisado, si lo hay."""
            declaradas = [str(o) for o in (t.get("ocs_declaradas") or [])]
            esp = esperadas_de.get(str(t.get("proveedor_id") or ""), [])
            detalle = [{"orden": e.get("orden"), "fecha": e.get("fecha"), "dias": e.get("dias"), "productos": e.get("productos") or [], "mas": e.get("mas") or 0}
                       for e in esp if not declaradas or str(e.get("orden")) in declaradas]
            for o in declaradas:                                    # 02/11: una OC marcada que el WMS no mandó con mercancía: sus líneas del SIC
                if not any(str(d.get("orden")) == o and d.get("productos") for d in detalle):
                    pr, mas = viajes.productos_sic(o)
                    if pr:
                        detalle = [d for d in detalle if str(d.get("orden")) != o] + [{"orden": o, "productos": pr, "mas": mas}]
            motivo = t.get("placa_motivo") or ""
            placa = t.get("placa") or t.get("placa_motivo_texto") or (MOTIVOS.get(motivo, motivo) if isinstance(MOTIVOS, dict) else motivo) or ""
            v = viajes.ver(t["viaje_id"]) if t.get("viaje_id") else None
            return {"proveedor": t.get("proveedor_nombre") or t.get("empresa_texto") or "", "chofer": t.get("chofer") or "", "placa": placa,
                    "ocs": declaradas, "sin_oc": bool(t.get("sin_oc_declarada")), "ocs_detalle": detalle,
                    "viaje": {"avisado_hora": v.get("avisado_hora"), "llegada_hora": v.get("llegada_hora"), "distancia_km": v.get("distancia_km"), "ordenes": v.get("ordenes") or []} if v else None}

        espera, atencion, llamado = [], [], None
        for t in turnos:
            ll = _dt(t["llegada"])
            if t["estado_cola"] == "espera":
                # 28/10: la TV (que ven los choferes) tampoco muestra la hora estimada de atención
                espera.append(dict(turno_tv(t), numero=t["numero"], llegada=ll.strftime("%H:%M") if ll else "", espera_min=int((ahora - ll).total_seconds() // 60) if ll else 0))
            elif t["estado_cola"] == "atencion":
                ini = _dt(t["atencion_inicio"]) or ahora
                atencion.append(dict(turno_tv(t), numero=t["numero"], desde=ini.strftime("%H:%M"), minutos=int((ahora - ini).total_seconds() // 60)))
                lla = _dt(t["llamado_en"])
                if lla and (llamado is None or lla > llamado["_en"]):
                    llamado = {"numero": t["numero"], "llamado_en": t["llamado_en"], "hace_seg": int((ahora - lla).total_seconds()), "proveedor": atencion[-1]["proveedor"], "_en": lla}
        if llamado:
            llamado.pop("_en")
        # C1 (28/10): la agenda de hoy por franjas, con las citas por proveedor (citas.py), en vez de la lista de OC por edad.
        hoy = ahora.date()
        cfg_alm = par.almacen(almacen, hoy) or {}
        horario = {"almacen": almacen, "apertura": cfg_alm.get("apertura"), "cierre": cfg_alm.get("cierre"), "capacidad": cfg_alm.get("capacidad") or 1}
        duracion, _fuente = duracion_turno(par.duraciones(), None, None, almacen)
        citas_param = par.citas()
        agenda = CITAS.agenda(hoy, ahora, horario, citas_param, proveedores_wms, [], turnos, duracion, viajes=viajes.del_dia(almacen, hoy.isoformat()))
        siguiente = siguiente_dia_habil(hoy, par.almacenes())
        manana = CITAS.manana(siguiente, citas_param, proveedores_wms, [], almacen)
        return {"almacen": almacen, "hora": ahora.strftime("%H:%M"), "en_espera": sorted(espera, key=lambda x: x["llegada"]), "en_atencion": atencion,
                "llamado": llamado, "atendidos_hoy": sum(1 for t in turnos if t["estado_cola"] == "atendido"),
                "en_patio": sum(1 for t in turnos if t["estado_cola"] == "atendido" and not t.get("salida")),       # 30/10: atendidos que no han salido
                "agenda": agenda, "manana": manana, "oc_emitidas": CITAS.oc_emitidas(citas_param, proveedores_wms),
                "avisos": par.avisos(ahora.date()) + alm.avisos_operativos()}

    @app.get("/pantalla/<entrada>")
    def pantalla(entrada):
        p = pantalla_de(entrada)
        if not p:
            return render_template("no_existe.html"), 404
        # 30/10: tema claro por omisión, ?tema=oscuro para el oscuro; la empresa (empresa.json) bajo el reloj
        return render_template("pantalla.html", almacen=p["almacen"], tema=("oscuro" if request.args.get("tema") == "oscuro" else "claro"),
                               empresa=(par.empresa().get("nombre") if hasattr(par, "empresa") else "") or "")

    @app.get("/pantalla/<entrada>/datos")
    def pantalla_datos(entrada):
        p = pantalla_de(entrada)
        if not p:
            return error(404, "no_existe", "Esta dirección no existe.")
        h = huella()
        if alm.espera_para(h, "pantalla", 60, 30):
            return error(429, "demasiados_intentos", "Demasiadas consultas.")
        alm.anotar(h, "pantalla")
        return jsonify(datos_pantalla(p["almacen"]))

    # ── API privada ───────────────────────────────────────────────────────
    @app.before_request
    def clave():
        if not request.path.startswith("/api/") or request.path.startswith("/api/v1/telegram/"):
            return None
        h = huella()
        if alm.espera_para(h, "clave", 60, cfg.lim_clave_min):
            return error(429, "demasiados_intentos", "Demasiadas claves erradas. Espere un minuto.")
        dada = request.headers.get("X-Turnos-Clave", "")
        if not cfg.api_clave or not dada or not secrets.compare_digest(dada.encode(), cfg.api_clave.encode()):
            alm.anotar(h, "clave")
            return error(401, "clave_invalida", "Clave ausente o inválida.")
        return None

    @app.get("/api/v1/salud")
    def salud():
        """Etapa 5 (E6; plan 10.3): la salud por bloques (base, respaldo y su copia, copias al WMS, Telegram, avisos, SIC) con `ok` y `alertas`; `puertas` y `avisos` siguen para el WMS."""
        return jsonify(SALUD.armar(alm.ahora(), alm, rec, rav, sic, cfg, par))

    @app.get("/api/v1/turnos")
    def listar():
        estado = request.args.get("estado", "nuevo")
        if estado not in ("nuevo", "entregado", "todos"):
            return error(400, "datos_invalidos", "estado debe ser nuevo, entregado o todos.")
        puerta = request.args.get("puerta") or None
        if puerta and puerta not in cfg.puertas:
            return error(400, "datos_invalidos", "Puerta desconocida.")
        try:
            limite = int(request.args.get("limite", "20"))
        except ValueError:
            return error(400, "datos_invalidos", "limite debe ser un número.")
        if not 1 <= limite <= LIMITE_API:
            return error(400, "datos_invalidos", "limite debe estar entre 1 y %d." % LIMITE_API)
        turnos, hay_mas = alm.listar(estado, puerta, limite)
        return jsonify({"turnos": turnos, "hay_mas": hay_mas,
                        "hora_servidor": alm.ahora().isoformat(timespec="seconds")})

    @app.get("/api/v1/turnos/<turno_id>")
    def uno(turno_id):
        t = alm.obtener(turno_id)
        return jsonify(t) if t else error(404, "no_existe", "No existe ese turno.")

    @app.get("/api/v1/turnos/<turno_id>/fotos/<foto_id>")
    def foto(turno_id, foto_id):
        f = alm.foto(turno_id, foto_id)
        if not f:
            return error(404, "no_existe", "No existe esa foto.")
        tipo, datos, sha = f
        return Response(datos, mimetype=tipo, headers={"X-Sha256": sha})

    @app.get("/api/v1/recs/<rec_id>/fotos/<foto_id>")
    def rec_foto_api(rec_id, foto_id):
        """Las fotos nuevas de una REC del servicio (avería, conduce): el WMS las baja al aplicar rec.fotos."""
        f = rec.foto(foto_id)
        if not f or not any(x["foto_id"] == foto_id for x in rec.fotos(rec_id)):
            return error(404, "no_existe", "No existe esa foto.")
        tipo, datos, sha = f
        return Response(datos, mimetype=tipo, headers={"X-Sha256": sha})

    @app.get("/api/v1/recs/<rec_id>/documentos/<documento_id>")
    def rec_documento_api(rec_id, documento_id):
        """Etapa 5 (E3): los documentos que emite el servicio (el conduce de devolución en PDF); n8n los baja para adjuntarlos al correo."""
        d = rec.documento(documento_id)
        if not d or d.get("rec_id") != rec_id or not d.get("datos"):
            return error(404, "no_existe", "No existe ese documento.")
        return Response(d["datos"], mimetype=d["mime"], headers={"X-Sha256": d["sha256"], "Content-Disposition": 'inline; filename="%s"' % d["nombre"]})

    @app.post("/api/v1/turnos/<turno_id>/confirmar")
    def confirmar(turno_id):
        # force: el cuerpo es JSON aunque el cliente no mande Content-Type.
        cuerpo = request.get_json(force=True, silent=True) or {}
        wms_id = str(cuerpo.get("wms_id") or "").strip()
        if not RE_UUID.match(wms_id):
            return error(400, "datos_invalidos", "wms_id debe ser el UUID de la fila del WMS.")
        # 15/10/2026: el WMS baja las fotos por partes y dice cuáles le faltan.
        pendientes = cuerpo.get("fotos_pendientes") or []
        if not isinstance(pendientes, list) or len(pendientes) > 500 or any(not isinstance(x, str) for x in pendientes):
            return error(400, "datos_invalidos", "fotos_pendientes debe ser una lista de ids de foto.")
        resultado, t = alm.confirmar(turno_id, wms_id, pendientes)
        if resultado == "no_existe":
            return error(404, "no_existe", "No existe ese turno.")
        if resultado == "conflicto":
            return error(409, "ya_confirmado", "El turno ya fue confirmado por otra fila del WMS.",
                         wms_id=t["wms_id"])
        return jsonify({"id": t["id"], "estado": t["estado"], "entregado_en": t["entregado_en"],
                        "wms_id": t["wms_id"], "repetido": resultado == "repetido",
                        "fotos_completas": bool(t["fotos_completas_en"])})

    @app.post("/api/v1/expediente/enlace")
    def expediente_enlace_api():
        """Etapa 5 (E5): el enlace de un solo uso al expediente de una REC (vale 24 h; al abrirse deja una cookie de 30 min). Lo pide el bot de auditoría."""
        datos = request.get_json(silent=True) or {}
        rec_id = str(datos.get("rec_id") or "").strip()
        if not rec_id or not rec.rec(rec_id):
            return error(404, "no_existe", "No existe esa REC.")
        token, vence = ids.crear_enlace_expediente(rec_id, por=str(datos.get("por") or "api")[:20])
        return jsonify({"ok": True, "rec_id": rec_id, "url": "%s/app/expediente/e/%s" % (cfg.base_url, token), "vence_en": vence.isoformat(timespec="seconds")})

    @app.post("/api/v1/sincronizar")
    def sincronizar():
        """Una llamada por vuelta del WMS: su cola entra, los turnos nuevos y los cambios del servicio salen."""
        cuerpo = request.get_json(force=True, silent=True) or {}
        cola = cuerpo.get("cola") or {}
        if not isinstance(cola, dict):
            return error(400, "datos_invalidos", "cola debe ser un objeto {almacen: [turnos]}.")
        try:
            cursor = int(cuerpo.get("cursor") or 0)
            limite = int(cuerpo.get("limite") or 20)
        except (TypeError, ValueError):
            return error(400, "datos_invalidos", "cursor y limite deben ser números.")
        if not 1 <= limite <= LIMITE_API:
            return error(400, "datos_invalidos", "limite debe estar entre 1 y %d." % LIMITE_API)
        # Corte 2: las REC manuales abiertas del WMS (lo pendiente por las dos vías) y el acuse de las copias aplicadas.
        recs_wms = cuerpo.get("recs_abiertas")
        if recs_wms is not None and not isinstance(recs_wms, dict):
            return error(400, "datos_invalidos", "recs_abiertas debe ser un objeto {almacen: [REC]}.")
        aplicadas = cuerpo.get("copias_aplicadas") or []
        if not isinstance(aplicadas, list) or any(not isinstance(x, (int, float)) for x in aplicadas):
            return error(400, "datos_invalidos", "copias_aplicadas debe ser una lista de números (seq).")
        reparados = alm.sincronizar_cola(cola, dueno_servicio=atencion.almacenes_miniapp())
        if recs_wms:
            atencion.recibir_recs_wms(recs_wms)
        if aplicadas:
            rec.marcar_aplicados([int(x) for x in aplicadas], "wms")
        nuevos, hay_mas = alm.listar("nuevo", None, limite)
        cambios, ultimo = alm.cambios_desde(cursor)
        copias = rec.cambios_pendientes(limite)
        for c in copias:
            if hasattr(c.get("creado_en"), "isoformat"):
                c["creado_en"] = c["creado_en"].isoformat(timespec="seconds")
        funciones = {}                              # etapa 5 (E7, D1): {usuario_id: [{funcion, almacenes}]}, solo las de recepción, sin datos personales
        for f in ids.funciones():
            funciones.setdefault(str(f["usuario_id"]), []).append({"funcion": f["funcion"], "almacenes": str(f.get("almacenes") or "")})
        return jsonify({"nuevos": nuevos, "hay_mas": hay_mas, "cambios": cambios, "cursor": ultimo, "reparados": reparados, "funciones": funciones,
                        "copias": copias, "atencion": par.atencion(),
                        "avisos": par.avisos(alm.ahora().date()) + alm.avisos_operativos(), "ventanas": par.ventanas(),
                        "motivos_diferencia": rec.motivos(),        # C5: el módulo Diferencias del WMS los ofrece al decidir
                        "base_url": cfg.base_url,                   # 30/10: la dirección del servicio viaja sola (los enlaces de las OC en el WMS)
                        "hora_servidor": alm.ahora().isoformat(timespec="seconds")})

    @app.post("/api/v1/turnos/<turno_id>/eventos")
    def eventos(turno_id):
        cuerpo = request.get_json(force=True, silent=True) or {}
        tipo = str(cuerpo.get("tipo") or "").strip().lower()
        if tipo not in TIPOS_EVENTO:
            return error(400, "datos_invalidos", "tipo debe ser uno de: " + ", ".join(TIPOS_EVENTO) + ".")
        hora = cuerpo.get("hora")
        if hora and not _dt(hora):
            return error(400, "datos_invalidos", "hora debe ser ISO 8601 con zona.")
        wms_id = str(cuerpo.get("wms_id") or "").strip() or None
        if wms_id and not RE_UUID.match(wms_id):
            return error(400, "datos_invalidos", "wms_id debe ser un UUID.")
        lineas, unidades = cuerpo.get("lineas"), cuerpo.get("unidades")
        try:
            lineas = None if lineas is None else max(0, int(lineas))
            unidades = None if unidades is None else max(0.0, float(unidades))
        except (TypeError, ValueError):
            return error(400, "datos_invalidos", "lineas y unidades deben ser números.")
        resultado, t = alm.evento(turno_id, tipo, hora, usuario=_texto(cuerpo.get("usuario"), 40), wms_id=wms_id,
                                  origen=("wms" if str(cuerpo.get("origen") or "wms") != "qr" else "qr"),
                                  proveedor_id=cuerpo.get("proveedor_id"), proveedor_nombre=cuerpo.get("proveedor_nombre"),
                                  lineas=lineas, unidades=unidades)
        if resultado == "no_existe":
            return error(404, "no_existe", "No existe ese turno.")
        if resultado == "ok":
            try:
                atencion.evento_del_wms(tipo, t, _texto(cuerpo.get("usuario"), 40))     # corte 2: el aviso se cierra con lo que pasó
            except Exception:  # noqa: BLE001
                log.exception("cierre de avisos por el evento %s del turno %s", tipo, turno_id)
        return jsonify({"ok": True, "repetido": resultado == "repetido", "turno": t})

    @app.post("/api/v1/proveedores")
    def proveedores():
        cuerpo = request.get_json(force=True, silent=True) or {}
        almacen = str(cuerpo.get("almacen") or "").strip()
        nuevos = {}
        if almacen not in cfg.puertas:
            return error(400, "datos_invalidos", "almacen debe ser una de las puertas: " + ", ".join(cfg.puertas) + ".")
        lista = cuerpo.get("proveedores")
        if not isinstance(lista, list) or len(lista) > 2000:
            return error(400, "datos_invalidos", "proveedores debe ser una lista (máximo 2000).")
        n = alm.guardar_proveedores(almacen, lista, cuerpo.get("generado"))
        try:
            nuevos.update(viajes.asegurar_para_esperadas(almacen, lista))      # corte 3: cada OC esperada tiene su enlace con QR desde que el WMS la manda (29/10: sale como copia oc.enlace)
        except Exception:  # noqa: BLE001
            log.exception("enlaces de las OC esperadas del %s", almacen)
        return jsonify({"ok": True, "almacen": almacen, "cantidad": n, "enlaces": nuevos})

    # ── corte 2, F1: la copia de WMS_Usuarios y el webhook de Telegram ─────
    @app.post("/api/v1/usuarios")
    def usuarios():
        """WMS_Usuarios sin contraseña, completa, cada 15 minutos (el WMS es el dueño; aquí es una copia)."""
        cuerpo = request.get_json(force=True, silent=True) or {}
        lista = cuerpo.get("usuarios")
        if not isinstance(lista, list) or len(lista) > 2000:
            return error(400, "datos_invalidos", "usuarios debe ser una lista (máximo 2000).")
        if any(isinstance(u, dict) and ("password" in u or "contrasena" in u or "contraseña" in u) for u in lista):
            return error(400, "datos_invalidos", "La copia no puede traer contraseñas.")
        r = ids.guardar_usuarios(lista, cuerpo.get("generado"))
        log.info("usuarios del WMS: %s", r)
        return jsonify(dict(r, ok=True))

    @app.post("/api/v1/telegram/<secreto_ruta>")
    def telegram_webhook(secreto_ruta):
        """Producción: Telegram manda aquí los updates (modo webhook). El secreto va en la ruta y en la cabecera."""
        esperado = cfg.telegram_webhook_secreto
        cabecera = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not esperado or not secrets.compare_digest(secreto_ruta, esperado) or (cabecera and not secrets.compare_digest(cabecera, esperado)):
            return error(404, "no_existe", "No existe.")
        u = request.get_json(force=True, silent=True) or {}
        r = bot.procesar_update(u)
        log.info("webhook update %s: %s", u.get("update_id"), r)
        alm.meta_poner("telegram_ultimo_en", alm.ahora().isoformat(timespec="seconds"))      # etapa 5 (E6): /salud
        return jsonify({"ok": True})

    # ── errores ───────────────────────────────────────────────────────────
    @app.errorhandler(RequestEntityTooLarge)
    def muy_grande(_e):
        return error(413, "muy_grande", "El envío pesa demasiado (máximo %d MB entre todas las fotos)."
                     % (cfg.envio_max_bytes // (1024 * 1024)))

    @app.errorhandler(HTTPException)
    def http(e):
        if request.path.startswith("/api/") or request.method == "POST" or request.path.count("/") > 2:
            return error(e.code, "no_existe" if e.code == 404 else "error", e.description or e.name)
        return render_template("no_existe.html"), e.code

    @app.errorhandler(Exception)
    def interno(e):
        log.exception("error interno en %s %s", request.method, request.path)
        return error(500, "error_interno", "Error interno. Intente de nuevo.")

    return app


def nuevo_envio_id():
    return str(uuid.uuid4())


__all__ = ["crear_app", "TZ", "nuevo_envio_id"]
