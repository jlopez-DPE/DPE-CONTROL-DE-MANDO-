# -*- coding: utf-8 -*-
"""
miniapp.py - La mini app del servicio de recepción, bajo /app (corte 2: F1 identidad, F2 atención, F7 navegación).

Sesión de tres maneras:
  - dentro de Telegram: la página manda `initData` (cabecera X-Init-Data o POST /app/sesion); se verifica la
    firma con el token del bot y el usuario tiene que estar vinculado;
  - en la PC: el enlace de un solo uso del bot (/app/pc/<token>) abre una sesión de 12 h con cookie;
  - en desarrollo: /app/dev abre sesión como TURNOS_DEV_USUARIO, solo desde 127.0.0.1.

La cookie `sesion_app` es HttpOnly y SameSite=Lax; los formularios llevan un token contra CSRF
derivado de la sesión. La mini app no guarda nada en el teléfono salvo el almacén elegido (cookie `alm_app`).

Navegación (21/10): toda pantalla sale por `pagina()` con su «atrás» (solo el inicio no lo lleva): tarea → ficha → inicio.
El inicio es «Para usted ahora» (tareas por urgencia) y «Hoy en el almacén». La ficha de la recepción
(/app/recepcion/<rec_id>) enseña los pasos en orden y el actual; /app/rec/<id> redirige a ella. Las listas no repiten
el almacén: el selector (solo con más de uno) va arriba y se recuerda en la sesión. Las reglas del proceso están en
atencion.py, existencia.py, resolucion.py y recibo.py; aquí solo las rutas.
"""
import hashlib
import hmac
import json
import re
import time
from datetime import datetime, time as hora_cero
from functools import wraps

from pathlib import Path

from flask import Blueprint, Response, abort, g, jsonify, make_response, redirect, render_template, request, url_for

import expediente as X
import ficha as F
import identidad as I
import llegada as L
import oficina as O
import recepcion as R
from atencion import ErrorAtencion
from existencia import ErrorConteo
from recibo import ErrorLlegada
from resolucion import ErrorDecision
from viajes import ErrorViaje

COOKIE = "sesion_app"
COOKIE_ALM = "alm_app"
PUBLICAS = ("app.entrar", "app.sesion", "app.pc", "app.dev", "app.salir", "app.captura_js", "app.expediente_enlace")
COOKIE_EXP = "expediente"                 # etapa 5 (E5): 30 minutos para un expediente abierto con su enlace de un solo uso
EXPEDIENTE_LIBRE = ("app.expediente", "app.rec_foto", "app.turno_foto", "app.rec_documento")
CARPETA = Path(__file__).resolve().parent / "plantillas" / "app"
CAPTURA_JS = CARPETA / "captura.js"
RUTAS = json.loads((CARPETA / "rutas.json").read_text(encoding="utf-8"))


def pide_json():
    """F7: la mini app guarda cada línea con fetch y espera JSON; el formulario completo sigue recibiendo la redirección."""
    return request.headers.get("X-Requested-With") == "fetch" or "application/json" in (request.headers.get("Accept") or "")


def crear_blueprint(cfg, ids, repo_av, avisador=None, secreto=b"", atencion=None, existencia=None, resolucion=None, recibo=None, viajes=None):
    bp = Blueprint("app", __name__, url_prefix="/app", template_folder="plantillas")
    repo_rec = getattr(atencion, "rec", None)

    # ── sesión ─────────────────────────────────────────────────────────────
    def csrf_de(sesion_id):
        return hmac.new(secreto, ("csrf|" + str(sesion_id)).encode(), hashlib.sha256).hexdigest()[:32]

    # E5: la cookie del expediente (rec_id | vence | firma), 30 minutos, solo para ese expediente y sus fotos
    def firmar_expediente(rec_id, vence_ts):
        return hmac.new(secreto, ("expediente|%s|%d" % (rec_id, int(vence_ts))).encode(), hashlib.sha256).hexdigest()[:32]

    def cookie_expediente(rec_id, minutos=30):
        vence = int(time.time()) + int(minutos) * 60
        return "%s|%d|%s" % (rec_id, vence, firmar_expediente(rec_id, vence))

    def expediente_de_cookie():
        """El rec_id de la cookie «expediente» si la firma vale y no venció; lo deja en g.expediente_rec."""
        g.expediente_rec = None
        partes = (request.cookies.get(COOKIE_EXP) or "").split("|")
        if len(partes) != 3 or not partes[1].isdigit():
            return None
        rec_id, vence, firma = partes[0], int(partes[1]), partes[2]
        if vence < int(time.time()) or not hmac.compare_digest(firma, firmar_expediente(rec_id, vence)):
            return None
        g.expediente_rec = rec_id
        return rec_id

    def perfil_por_init_data(init_data):
        ok, datos, motivo = I.verificar_init_data(init_data, cfg.bot_token, int(time.time()))
        if not ok:
            return None, motivo
        p = ids.perfil_por_telegram(datos["user"]["id"])
        if not p or not p.get("activo"):
            return None, "telegram sin vínculo"
        return p, ""

    def resolver_sesion():
        """g.perfil y g.sesion desde la cookie o desde initData; g.poner_cookie si nació una sesión nueva."""
        g.perfil, g.sesion, g.poner_cookie, g.motivo = None, None, None, ""
        sid = request.cookies.get(COOKIE)
        if sid:
            s = ids.sesion(sid)
            if s:
                g.sesion = s
                g.perfil = ids.perfil(s["usuario_id"])
                if g.perfil and g.perfil.get("activo"):
                    return
                g.perfil = g.sesion = None
        init = request.headers.get("X-Init-Data") or ""
        if init:
            p, motivo = perfil_por_init_data(init)
            if p:
                s = ids.crear_sesion(p["usuario_id"], "telegram", request.remote_addr)
                g.perfil, g.sesion, g.poner_cookie = p, s, s["sesion_id"]
            else:
                g.motivo = motivo

    def resolver_almacen():
        """g.almacenes (los que ve el perfil) y g.almacen (el pedido con ?almacen=, si no el recordado, si no el primero)."""
        g.almacenes = atencion.almacenes_de(g.perfil) if (atencion and g.perfil) else []
        g.poner_alm = None
        pedido = request.args.get("almacen")
        if pedido and pedido in g.almacenes:
            g.almacen = pedido
            if request.cookies.get(COOKIE_ALM) != pedido:
                g.poner_alm = pedido
            return
        recordado = request.cookies.get(COOKIE_ALM)
        g.almacen = recordado if recordado in g.almacenes else (g.almacenes[0] if g.almacenes else None)

    @bp.before_request
    def antes():
        resolver_sesion()
        if request.endpoint in PUBLICAS or request.endpoint is None:
            return None
        if not g.perfil and request.endpoint in EXPEDIENTE_LIBRE and expediente_de_cookie():
            g.almacenes, g.almacen, g.poner_alm = [], None, None
            return None                           # E5: el expediente abierto con su enlace (cookie de 30 min), sin sesión
        if not g.perfil:
            if request.headers.get("Accept", "").startswith("application/json") or request.headers.get("X-Init-Data"):
                return jsonify({"error": {"codigo": "sin_sesion", "mensaje": g.motivo or "Sin sesión."}}), 401
            return render_template("app/entrar.html", motivo=g.motivo, bot=cfg.bot_username), 401
        resolver_almacen()
        if request.method == "POST" and not request.is_json:
            if not hmac.compare_digest(request.form.get("csrf", ""), csrf_de(g.sesion["sesion_id"])):
                abort(400, "Formulario vencido: vuelva a cargar la página.")
        return None

    @bp.after_request
    def despues(resp):
        if getattr(g, "poner_cookie", None):
            resp.set_cookie(COOKIE, g.poner_cookie, max_age=12 * 3600, httponly=True, samesite="Lax", secure=request.is_secure, path="/app")
        if getattr(g, "poner_alm", None):
            resp.set_cookie(COOKIE_ALM, g.poner_alm, max_age=12 * 3600, httponly=True, samesite="Lax", secure=request.is_secure, path="/app")
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @bp.context_processor
    def contexto():
        return {"perfil": getattr(g, "perfil", None), "csrf": csrf_de(g.sesion["sesion_id"]) if getattr(g, "sesion", None) else "",
                "puede": lambda accion, alm=None: I.puede(g.perfil, accion, alm), "bot": cfg.bot_username,
                "ve_cantidades": lambda estado=None, alm=None: I.cantidades_visibles(g.perfil, estado, alm),      # etapa 5: el ocultamiento
                "es_oficina": I.es_oficina(getattr(g, "perfil", None)), "ver_oficina": I.puede(getattr(g, "perfil", None), "ver_oficina"),
                "almacenes": getattr(g, "almacenes", []), "almacen": getattr(g, "almacen", None), "atras": None, "selector": False,
                "piso_rec": F.piso_rec, "piso_conteo": F.piso_conteo, "piso_dif": F.piso_dif}       # L2: los estados en palabras del piso

    def pagina(nombre, atras=None, selector=False, **ctx):
        """Toda pantalla sale por aquí: con su «atrás» (None solo en el inicio) y, si es una lista, el selector de almacén."""
        return render_template("app/%s.html" % nombre, atras=atras, selector=selector, **ctx)

    def ruta_app(pantalla, id_):
        """La dirección de una pantalla según rutas.json (la misma que usa el bot en sus enlaces)."""
        if pantalla == "turno_salida":
            return url_for("app.turno_salida", turno_id=id_)
        patron = RUTAS["pantallas"].get(pantalla)
        return patron.replace("{id}", str(id_)) if patron else None

    def nombre_de(uid):
        if not uid:
            return ""
        return (ids.usuario(uid) or {}).get("nombre") or str(uid)

    def exige(accion):
        def deco(fn):
            @wraps(fn)
            def envoltura(*a, **k):
                if not I.puede(g.perfil, accion):
                    abort(403, "No tiene permiso para esto.")
                return fn(*a, **k)
            return envoltura
        return deco

    def volver_o(destino):
        """Un POST puede decir a dónde volver (`volver`, dentro de /app): la ficha lo usa para «Camión salió»."""
        v = request.form.get("volver") or ""
        return v if (v.startswith("/app/") and "//" not in v and "\\" not in v) else destino

    # ── entrar y salir ─────────────────────────────────────────────────────
    @bp.get("/captura.js")
    def captura_js():
        """F7: el módulo de la captura a ciegas (y de la decisión y la navegación), compartido por todas las pantallas."""
        return Response(CAPTURA_JS.read_text(encoding="utf-8"), mimetype="application/javascript; charset=utf-8")

    @bp.get("/entrar")
    def entrar():
        return render_template("app/entrar.html", motivo=g.motivo, bot=cfg.bot_username)

    @bp.post("/sesion")
    def sesion():
        """La página dentro de Telegram manda initData; si vale, nace la sesión y queda la cookie."""
        cuerpo = request.get_json(force=True, silent=True) or {}
        p, motivo = perfil_por_init_data(cuerpo.get("init_data") or "")
        if not p:
            return jsonify({"ok": False, "motivo": motivo}), 401
        s = ids.crear_sesion(p["usuario_id"], "telegram", request.remote_addr)
        g.poner_cookie = s["sesion_id"]
        return jsonify({"ok": True, "usuario": {"id": p["usuario_id"], "nombre": p["nombre"], "rol": p["rol"]}})

    @bp.get("/pc/<token>")
    def pc(token):
        s = ids.canjear_enlace_pc(token, request.remote_addr)
        if not s:
            return pagina("aviso", atras=None, titulo="Enlace vencido", texto="Este enlace ya se usó o pasaron más de 10 minutos. Pida otro al bot con /pc."), 410
        g.poner_cookie = s["sesion_id"]
        ir = request.args.get("ir") or ""
        if ir.startswith("/app/") and "//" not in ir and "\\" not in ir:
            return redirect(ir)                   # el botón del bot lleva derecho a la pantalla de la tarea
        return redirect(url_for("app.inicio"))

    @bp.get("/dev")
    def dev():
        """Solo en esta PC (127.0.0.1) y solo si TURNOS_DEV_USUARIO está definido: nunca en producción."""
        if request.remote_addr not in ("127.0.0.1", "::1") or not cfg.dev_usuario:
            abort(404)
        como = (request.args.get("como") or "").strip()      # etapa 5 (E8): /app/dev?como=<id> abre sesión como otro usuario (solo desarrollo, solo esta PC): las capturas por rol
        s = ids.crear_sesion(como or cfg.dev_usuario, "dev", request.remote_addr)
        if not s:
            return pagina("aviso", atras=None, titulo="Usuario de prueba", texto="TURNOS_DEV_USUARIO no existe o está inactivo en la copia de WMS_Usuarios."), 400
        g.poner_cookie = s["sesion_id"]
        ir = request.args.get("ir") or ""                   # E8: &ir=/app/... cae derecho en esa pantalla (capturas_celular.py)
        if ir.startswith("/app/") and "//" not in ir and "\\" not in ir:
            return redirect(ir)
        return redirect(url_for("app.inicio"))

    @bp.get("/salir")
    def salir():
        sid = request.cookies.get(COOKIE)
        if sid:
            ids.cerrar_sesion(sid)
        resp = make_response(pagina("aviso", atras=None, titulo="Sesión cerrada", texto="Puede cerrar esta ventana."))
        resp.delete_cookie(COOKIE, path="/app")
        resp.delete_cookie(COOKIE_ALM, path="/app")
        return resp

    # ── el inicio: «Para usted ahora» y «Hoy en el almacén» ───────────────
    def contexto_rec(r, turno=None):
        """«Turno 2 · PLASTIFAR · 4 productos»: lo que una tarjeta de tarea dice de su REC."""
        if not r:
            return ""
        t = turno if turno is not None else (atencion.turno(r["turno_id"]) if (atencion and r.get("turno_id")) else None)
        n = sum(1 for l in (r.get("lineas") or []) if l.get("vino", 1))
        partes = ["Turno %s" % t["numero"] if t and t.get("numero") else "", r.get("proveedor_nombre") or "", ("%d producto%s" % (n, "" if n == 1 else "s")) if n else ""]
        return " · ".join(x for x in partes if x)

    def contexto_turno(t):
        return " · ".join(x for x in ["almacén %s" % t.get("almacen") if t.get("almacen") else "", t.get("proveedor_nombre") or t.get("empresa_texto") or "no dijo de dónde viene", t.get("chofer") or ""] if x)

    def tarea_de_evento(e):
        """Una tarjeta de «Para usted ahora» a partir de un aviso abierto: el verbo, el contexto y la pantalla que abre."""
        tipo, entidad, eid = e.get("tipo") or "", e.get("entidad") or "", str(e.get("entidad_id") or "")
        pantalla = RUTAS["eventos"].get(tipo)
        contexto, url = "", None
        try:
            if entidad == "turno" and atencion:
                t = atencion.turno(eid)
                contexto, url = contexto_turno(t) if t else "", ruta_app("turno", eid)
                if t and t.get("numero"):
                    contexto = "Turno %s · %s" % (t["numero"], contexto)
            elif entidad == "conteo" and repo_rec:
                c = repo_rec.conteo(eid)
                r = repo_rec.rec(c["rec_id"]) if c and c.get("rec_id") else None
                contexto, url = (contexto_rec(r) if r else "Conteo provisional · " + ((c or {}).get("proveedor_nombre") or "")), ruta_app("conteo", eid)
            elif entidad == "diferencia" and repo_rec:
                d = repo_rec.diferencia(eid)
                contexto = " · ".join(x for x in [d.get("descripcion") or d.get("master_id") or "", d.get("proveedor_nombre") or "", ("%+g %s" % (float(d["cantidad"]), d.get("umb") or "")) if d.get("cantidad") is not None else ""] if x) if d else ""
                url = ruta_app("diferencia", eid)
            elif entidad == "recepcion" and repo_rec:
                r = repo_rec.rec(eid)
                contexto, url = contexto_rec(r), ruta_app(pantalla or "recepcion", eid)
            elif entidad == "linea" and repo_rec:
                l = repo_rec.linea(eid)
                r = repo_rec.rec(l["rec_id"]) if l else None
                contexto = ((l.get("descripcion") or l.get("master_id")) + " · " if l else "") + contexto_rec(r)
                url = ruta_app("recepcion", r["rec_id"]) if r else None
        except Exception:  # noqa: BLE001  (una entidad que ya no está no tumba el inicio)
            contexto, url = "", None
        if not contexto:
            contexto = F.sin_etiquetas(e.get("texto"))[:120]
        return F.tarea(F.verbo_de(tipo), contexto, url, tipo=tipo, desde=e.get("creado_en"), rango=1 if url else 2, clave=(entidad, eid))

    def tareas_a_medias(uid):
        """Lo que esta persona tiene empezado: el turno que atiende, el conteo que tomó, la llegada que cuenta, su investigación."""
        tareas = []
        for alm_ in g.almacenes:
            if atencion:
                for t in atencion.cola(alm_):
                    if t.get("estado_cola") == "atencion" and (t.get("atendido_por") or "") == uid:
                        tareas.append(F.tarea("Seguir con el turno %s" % t["numero"], contexto_turno(t), ruta_app("turno", t["id"]), tipo="turno.nuevo", desde=t.get("llegada"), rango=0, clave=("turno", t["id"])))
            if existencia:
                for c in existencia.lista(alm_):
                    if c.get("estado") in ("Tomado", "Iniciado") and (c.get("asignado_a") or "") == uid:
                        verbo = ("Continuar el " if c["estado"] == "Iniciado" else "Iniciar el ") + ("recuento" if c.get("tipo") == "recuento" else ("conteo previo" if c.get("provisional") else "conteo"))
                        rc = repo_rec.rec(c["rec_id"]) if (repo_rec and c.get("rec_id")) else None
                        ctx = contexto_rec(rc) if rc else " · ".join(x for x in [c.get("proveedor_nombre") or "", "%d producto%s" % (c.get("n_lineas") or 0, "" if c.get("n_lineas") == 1 else "s"), "viene de camino" if c.get("provisional") else ""] if x)
                        tareas.append(F.tarea(verbo, ctx, ruta_app("conteo", c["conteo_id"]), tipo="conteo.asignar", desde=c.get("creado_en"), rango=0, clave=("conteo", c["conteo_id"])))
            if recibo:
                for r in recibo.lista(alm_):
                    if r.get("estado") == "Llegada en curso" and (r.get("encargado_id") or "") == uid:
                        ctx = " · ".join(x for x in [r.get("proveedor_nombre") or "", "%d producto%s" % (r.get("n_lineas") or 0, "" if r.get("n_lineas") == 1 else "s")] if x)
                        tareas.append(F.tarea("Continuar la llegada", ctx, ruta_app("llegada", r["rec_id"]), tipo="llegada.lista", desde=r.get("llegada_iniciada_en"), rango=0, clave=("recepcion", r["rec_id"])))
            # Corte 3, C2: los viajes avisados («voy de camino») del almacén: preparar la llegada
            if viajes:
                for v in viajes.del_dia(alm_, (atencion.alm.ahora().date() if atencion else datetime.now().date()).isoformat()):
                    if v.get("estado") != "en_camino":
                        continue
                    n = len(v.get("ordenes") or [])
                    ctx = " · ".join(x for x in [v.get("proveedor_nombre") or "", "%d OC" % n, ("llega ~" + v["llegada_hora"]) if v.get("llegada_hora") else "", "avisó " + (v.get("avisado_hora") or "")] if x)
                    try:
                        desde = datetime.fromisoformat(str(v.get("avisado_en")).replace("Z", "+00:00")) if not hasattr(v.get("avisado_en"), "year") else v.get("avisado_en")
                    except ValueError:
                        desde = None
                    tareas.append(F.tarea("Preparar la llegada", ctx, ruta_app("viaje", v["viaje_id"]), tipo="viaje.en_camino", desde=desde, rango=1, clave=("viaje", v["viaje_id"])))
        if resolucion and repo_rec:
            for i in repo_rec.investigaciones_abiertas():
                if (i.get("auditor_id") or "") == uid and i.get("estado") != "cerrada":
                    d = repo_rec.diferencia(i["dif_id"])
                    ctx = " · ".join(x for x in [(d or {}).get("descripcion") or i.get("master_id") or "", "vence el %s" % str(i.get("vence_en") or "")[:10]] if x)
                    tareas.append(F.tarea("Cerrar la investigación", ctx, ruta_app("diferencia", i["dif_id"]), tipo="investigacion.asignada", desde=i.get("tomada_en") or i.get("abierta_en"), rango=0, clave=("diferencia", i["dif_id"])))
        return tareas

    def hoy_en(alm_):
        """Los números de «Hoy en el almacén»: la cola, las recepciones de hoy, lo abierto."""
        if not alm_ or not atencion:
            return None
        ahora = atencion.alm.ahora()
        inicio_dia = datetime.combine(ahora.date(), hora_cero(0, 0), tzinfo=ahora.tzinfo)
        cola = atencion.cola(alm_)
        modo = atencion.modo(alm_)
        recs = repo_rec.recepciones_recientes(alm_, inicio_dia) if repo_rec else []
        de_hoy = [r for r in recs if r.get("creada_en") and r["creada_en"] >= inicio_dia]
        return {"almacen": alm_, "modo": modo,
                "espera": sum(1 for t in cola if t.get("estado_cola") == "espera"), "atencion": sum(1 for t in cola if t.get("estado_cola") == "atencion"),
                "patio": len(atencion.en_patio(alm_)) if modo == "miniapp" else 0,
                "recepciones": len(de_hoy), "recibidas": sum(1 for r in de_hoy if r.get("estado") == "Recibida"),
                "abiertas": sum(1 for r in recs if r.get("estado") not in ("Recibida", "Cancelada")),
                "conteos": len(existencia.lista(alm_)) if existencia else 0,
                "llegadas": sum(1 for f in recibo.lista(alm_) if f.get("habilitada")) if recibo else 0,
                "diferencias": len(resolucion.pendientes(alm_)) if resolucion else 0}

    def del_equipo(alm_):
        """Etapa 5: lo del almacén que nadie ha tomado: conteos por tomar, llegadas listas sin empezar y llegadas contadas sin confirmar."""
        if not alm_:
            return None
        conteos = [c for c in (existencia.lista(alm_) if existencia else []) if c.get("estado") == "Por tomar"]
        llegadas = [r for r in (recibo.lista(alm_) if recibo else []) if r.get("habilitada") and r.get("estado") not in ("Llegada en curso", "Llegada contada")]
        contadas = [r for r in (recibo.lista(alm_) if recibo else []) if r.get("estado") == "Llegada contada"] if I.puede(g.perfil, "confirmar_llegada", alm_) else []
        partes = [("%d conteo%s" % (len(conteos), "" if len(conteos) == 1 else "s")) if conteos else "",
                  ("%d llegada%s" % (len(llegadas), "" if len(llegadas) == 1 else "s")) if llegadas else "",
                  ("%d por confirmar" % len(contadas)) if contadas else ""]
        return {"n": len(conteos) + len(llegadas) + len(contadas), "detalle": " · ".join(p for p in partes if p)}

    def camiones_hoy(alm_):
        """Etapa 5: los camiones del día en una línea: en camino, en la puerta, en patio."""
        if not alm_ or not atencion:
            return None
        hoy = atencion.alm.ahora().date().isoformat()
        en_camino = [v for v in (viajes.del_dia(alm_, hoy) if viajes else []) if v.get("estado") == "en_camino"]
        cola = atencion.cola(alm_)
        patio = atencion.en_patio(alm_) if atencion.modo(alm_) == "miniapp" else []
        partes = [("%d en camino" % len(en_camino)) if en_camino else "", ("%d en la puerta" % len(cola)) if cola else "", ("%d en patio" % len(patio)) if patio else ""]
        return {"n": len(en_camino) + len(cola) + len(patio), "detalle": " · ".join(p for p in partes if p)}

    def inicio_oficina():
        """Etapa 5 (E3): el inicio de la oficina: «Por autorizar · N no esperados» (quien autoriza) y los camiones de hoy por etapa, de todos sus almacenes."""
        ahora = atencion.alm.ahora() if atencion else datetime.now()
        inicio_dia = datetime.combine(ahora.date(), hora_cero(0, 0), tzinfo=ahora.tzinfo)
        hoy = ahora.date().isoformat()
        pendientes = repo_rec.no_esperados_pendientes(g.almacenes) if (repo_rec and hasattr(repo_rec, "no_esperados_pendientes") and g.almacenes) else []
        por_autorizar = [l for l in pendientes if I.puede(g.perfil, "autorizar_no_esperado", l["almacen"])]
        grupos = {k: [] for k, _t in O.ETAPAS_INICIO}
        for alm_ in g.almacenes:
            vs = viajes.del_dia(alm_, hoy) if viajes else []
            ts = atencion.alm.turnos_del_dia(alm_, hoy) if atencion else []
            rs = repo_rec.recepciones_recientes(alm_, inicio_dia) if repo_rec else []
            for k, filas in O.por_etapa(vs, ts, rs).items():
                grupos[k].extend(filas)
        total = sum(len(x) for x in grupos.values())
        return pagina("oficina_inicio", atras=None, selector=False, por_autorizar=por_autorizar, grupos=grupos, grupos_orden=O.ETAPAS_INICIO, total=total, ruta=ruta_app)

    @bp.get("/")
    def inicio():
        """Etapa 5: como máximo 3 tareas (primero lo que tiene a medias), «Del equipo · N sin tomar» y «Camiones hoy» en una línea cada uno; nada en cero."""
        if O.es_oficina_pura(g.perfil) or (request.args.get("vista") == "oficina" and I.puede(g.perfil, "ver_oficina")):
            return inicio_oficina()                 # etapa 5 (E3): Compras, Contabilidad y Gerencia ven la oficina
        uid = g.perfil["usuario_id"]
        tareas = tareas_a_medias(uid)
        for e in (repo_av.pendientes_de_usuario(uid) if repo_av else []):
            tareas.append(tarea_de_evento(e))
        tareas = F.ordenar_tareas(tareas)
        ahora = atencion.alm.ahora() if atencion else datetime.now()
        for t in tareas:
            t["hace"] = F.hace(t.get("desde"), ahora)
        es_enc = "encargado" in (g.perfil.get("funciones") or {})
        return pagina("inicio", atras=None, selector=True, tareas=tareas[:3], mas_tareas=max(0, len(tareas) - 3), hoy=hoy_en(g.almacen),
                      equipo=del_equipo(g.almacen), camiones=camiones_hoy(g.almacen), error=request.args.get("e"), mensaje=request.args.get("m"),
                      es_encargado=es_enc, mi_ausencia=ids.ausentes().get(uid) if es_enc else None, hoy_iso=ahora.date().isoformat())

    @bp.get("/yo")
    def yo():
        return jsonify({"perfil": g.perfil, "sesion": {"id": g.sesion["sesion_id"], "origen": g.sesion["origen"]}})

    # ── vínculos y funciones (ADMIN) ───────────────────────────────────────
    @bp.get("/vinculos")
    @exige("administrar")
    def vinculos():
        return pagina("vinculos", atras=url_for("app.inicio"), filas=ids.vinculos(), funciones=I.FUNCIONES, codigo=request.args.get("codigo"),
                      para=request.args.get("para"), mensaje=request.args.get("m"), error=request.args.get("e"), conflictos=ids.funciones_en_conflicto(),
                      ausentes=ids.ausentes(), hoy=(atencion.alm.ahora() if atencion else datetime.now()).date().isoformat())

    @bp.post("/ausencia")
    def ausencia():
        """
        07/11: marcar a un encargado ausente hasta una fecha (o quitar la marca). El Admin a cualquiera, en «Vínculos y funciones»;
        el encargado a sí mismo, desde su inicio. Si todos los encargados del almacén están ausentes, confirma quien contó la llegada.
        """
        uid = str(request.form.get("usuario_id") or g.perfil["usuario_id"]).strip()
        volver = "app.vinculos" if request.form.get("volver") == "vinculos" else "app.inicio"
        admin = I.puede(g.perfil, "administrar")
        if not admin and uid != str(g.perfil["usuario_id"]):
            abort(403, "Solo el Admin marca la ausencia de otra persona.")
        p = ids.perfil(uid)
        if not p or "encargado" not in (p.get("funciones") or {}):
            return redirect(url_for(volver, e="Solo se marca ausente a un encargado."))
        if request.form.get("accion") == "quitar":
            ids.quitar_ausencia(uid, por=g.perfil["usuario_id"])
            return redirect(url_for(volver, m="%s ya no está marcado ausente." % p["nombre"]))
        hoy = (atencion.alm.ahora() if atencion else datetime.now()).date()
        hasta, err = I.validar_ausencia(request.form.get("hasta"), hoy)
        if err:
            return redirect(url_for(volver, e=err))
        ids.marcar_ausente(uid, hasta, por=g.perfil["usuario_id"])
        return redirect(url_for(volver, m="%s queda ausente hasta el %s." % (p["nombre"], hasta.strftime("%d/%m"))))

    @bp.post("/vinculos/codigo")
    @exige("administrar")
    def vinculos_codigo():
        uid = str(request.form.get("usuario_id") or "").strip()
        u = ids.usuario(uid)
        if not u or not u["activo"]:
            abort(400, "Ese usuario no existe o está inactivo.")
        c = ids.crear_codigo(uid, por=g.perfil["usuario_id"])
        return redirect(url_for("app.vinculos", codigo=c["codigo"], para=uid))

    @bp.post("/vinculos/desvincular")
    @exige("administrar")
    def vinculos_desvincular():
        uid = str(request.form.get("usuario_id") or "").strip()
        hecho = ids.desvincular(uid, por=g.perfil["usuario_id"])
        return redirect(url_for("app.vinculos", m=("Desvinculado %s." % uid) if hecho else "No tenía vínculo."))

    @bp.post("/vinculos/funcion")
    @exige("administrar")
    def vinculos_funcion():
        uid = str(request.form.get("usuario_id") or "").strip()
        funcion = str(request.form.get("funcion") or "").strip()
        if funcion not in I.FUNCIONES or not ids.usuario(uid):
            abort(400, "Función o usuario no válidos.")
        if request.form.get("accion") == "quitar":
            ids.quitar_funcion(uid, funcion, por=g.perfil["usuario_id"])
            m = "Función %s quitada a %s." % (funcion, uid)
        else:
            try:
                ids.asignar_funcion(uid, funcion, request.form.get("almacenes") or "", por=g.perfil["usuario_id"])
            except I.FuncionProhibida as e:          # 06/11: el auditor no es del almacén
                return redirect(url_for("app.vinculos", e=str(e)))
            m = "Función %s asignada a %s." % (funcion, uid)
        return redirect(url_for("app.vinculos", m=m))

    # ── las listas del almacén (cola, recepciones, conteos, llegadas, diferencias) ──
    def almacen_de_lista():
        """El almacén de una lista: el recordado o el pedido; sin almacenes, la página lo dice; uno ajeno, 403."""
        if not g.almacenes:
            return None
        pedido = request.args.get("almacen")
        if pedido and pedido not in g.almacenes:
            abort(403, "No tiene acceso a ese almacén.")
        return g.almacen

    def sin_almacenes():
        return pagina("aviso", atras=url_for("app.inicio"), titulo="Sin almacenes", texto="Su usuario no tiene almacenes de recepción en el WMS."), 403

    # ── corte 2, F2: la cola y la atención ─────────────────────────────────
    def exigir_atencion():
        if atencion is None:
            abort(503, "La atención no está disponible en este servicio.")

    def turno_o_404(turno_id):
        exigir_atencion()
        t = atencion.turno(turno_id)
        if not t:
            abort(404, "No existe ese turno.")
        if not I.puede(g.perfil, "ver", t["almacen"]):
            abort(403, "Este turno es de otro almacén.")
        return t

    def accion_turno(turno_id, fn, exito, destino="turno"):
        """Ejecuta una acción de atención y vuelve a la página que toca (o a `volver`), con el mensaje o el error."""
        t = turno_o_404(turno_id)
        try:
            fn(t)
        except ErrorAtencion as e:
            if destino == "turno":
                return redirect(volver_o(url_for("app.turno", turno_id=turno_id, e=str(e))) if request.form.get("volver") is None else url_for("app.turno", turno_id=turno_id, e=str(e)))
            return redirect(_con_mensaje(volver_o(url_for("app.cola", almacen=t["almacen"])), e=str(e)))
        if destino == "turno":
            return redirect(url_for("app.turno", turno_id=turno_id, m=exito))
        return redirect(_con_mensaje(volver_o(url_for("app.cola", almacen=t["almacen"])), m=exito))

    def _con_mensaje(url, **params):
        from urllib.parse import urlencode
        return url + ("&" if "?" in url else "?") + urlencode(params)

    @bp.get("/cola")
    def cola():
        exigir_atencion()
        alm = almacen_de_lista()
        if not alm:
            return sin_almacenes()
        modo = atencion.modo(alm)
        ahora = atencion.alm.ahora()
        hoy = ahora.date().isoformat()
        inicio_dia = datetime.combine(ahora.date(), hora_cero(0, 0), tzinfo=ahora.tzinfo)
        en_camino = [v for v in (viajes.del_dia(alm, hoy) if viajes else []) if v.get("estado") == "en_camino"]
        recibidos = [r for r in (repo_rec.recepciones_recientes(alm, inicio_dia) if repo_rec else []) if r.get("estado") == "Recibida"]
        # Etapa 5: «Camiones de hoy»: en camino, en la puerta, en patio y, plegados, los recibidos. Sin facturas ni montos.
        return pagina("cola", atras=url_for("app.inicio"), selector=True, turnos=atencion.cola(alm), modo=modo, en_camino=en_camino, recibidos=recibidos,
                      patio=atencion.en_patio(alm) if modo == "miniapp" else [],
                      hoy=hoy, mensaje=request.args.get("m"), error=request.args.get("e"))

    @bp.post("/cola/cancelar-turnos")
    def cola_cancelar_turnos():
        """Etapa 5 (mensaje 10): un encargado cancela los turnos que quedaron en espera al cierre («fin del día»)."""
        exigir_atencion()
        alm = request.form.get("almacen") or g.almacen
        try:
            n = atencion.cancelar_turnos_cierre(alm, g.perfil)
        except ErrorAtencion as e:
            return redirect(url_for("app.cola", almacen=alm, e=str(e)))
        return redirect(url_for("app.cola", almacen=alm, m="%d turno%s cancelado%s (fin del día)." % (n, "" if n == 1 else "s", "" if n == 1 else "s")))

    @bp.get("/recepciones")
    def recepciones():
        """Las recepciones de hoy y las que siguen abiertas en el almacén, cada una con su ficha."""
        exigir_atencion()
        alm = almacen_de_lista()
        if not alm:
            return sin_almacenes()
        ahora = atencion.alm.ahora()
        inicio_dia = datetime.combine(ahora.date(), hora_cero(0, 0), tzinfo=ahora.tzinfo)
        filas = repo_rec.recepciones_recientes(alm, inicio_dia) if repo_rec else []
        return pagina("recepciones", atras=url_for("app.inicio"), selector=True, filas=filas, hoy=ahora.date())

    @bp.post("/turno/<turno_id>/atender")
    def turno_atender(turno_id):
        return accion_turno(turno_id, lambda t: atencion.atender(turno_id, g.perfil), "Turno tomado: confirme el proveedor y marque lo que trae.")

    @bp.post("/turno/<turno_id>/soltar")
    def turno_soltar(turno_id):
        return accion_turno(turno_id, lambda t: atencion.soltar(turno_id, g.perfil), "El turno volvió a la cola.", destino="cola")

    @bp.post("/turno/<turno_id>/rechazar")
    def turno_rechazar(turno_id):
        nota = request.form.get("nota")
        return accion_turno(turno_id, lambda t: atencion.rechazar(turno_id, g.perfil, nota), "Turno rechazado sin OC; Compras recibe el aviso.", destino="cola")

    @bp.post("/turno/<turno_id>/salida")
    def turno_salida(turno_id):
        """F7: «Camión salió» desde la mini app (la cola o la ficha de la recepción, con `volver`)."""
        return accion_turno(turno_id, lambda t: atencion.salida(turno_id, g.perfil), "Salida registrada; llega a la REC y a Logística.", destino="cola")

    @bp.post("/turno/<turno_id>/cancelar")
    def turno_cancelar(turno_id):
        motivo = request.form.get("motivo")
        return accion_turno(turno_id, lambda t: atencion.cancelar(turno_id, g.perfil, motivo), "Turno cancelado.", destino="cola")

    @bp.get("/turno/<turno_id>")
    def turno(turno_id):
        t = turno_o_404(turno_id)
        modo = atencion.modo(t["almacen"])
        mio = t["estado_cola"] == "atencion" and (t.get("atendido_por") or "") == g.perfil["usuario_id"]
        proveedor_id = "" if request.args.get("cambiar") else (request.args.get("proveedor") or t.get("proveedor_id") or "")
        q = (request.args.get("q") or "").strip()
        info = proveedor = None
        error = request.args.get("e")
        resultados = atencion.buscar_empresas(t["almacen"], q) if q else []
        if mio and modo == "miniapp" and proveedor_id:
            try:
                info = atencion.productos(t, proveedor_id, request.args.get("desde"))
                proveedor = info["proveedor"]
            except ErrorAtencion as e:
                error = str(e)
        viaje_t = viajes.ver(t["viaje_id"]) if (viajes and t.get("viaje_id")) else None
        alternativas = []
        if viajes and mio and modo == "miniapp" and not t.get("rec_id"):   # C9: otros viajes en camino del proveedor, para corregir cuál cumple este turno
            alternativas = [v for v in viajes.alternativas(t, proveedor_id) if v["viaje_id"] != t.get("viaje_id")]
        premarcados = set()
        ordenes = set((info or {}).get("ordenes_chofer") or [])    # C3 y 02/11: las OC del viaje y las que marcó en la puerta (atencion.ordenes_chofer)
        if ordenes and info:                       # la REC nace con esas OC marcadas (04/11: aunque sean más viejas que la ventana)
            premarcados = {str(p["master_id"]) for p in info.get("productos") or [] if any(str(o.get("orden")) in ordenes for o in p.get("ocs") or [])}
        # Etapa 5: tres pasos, uno por pantalla (proveedor, qué trae, lo que llegó sin OC); con la OC marcada, la recepción en un toque.
        paso = request.args.get("paso") or ("2" if (proveedor and info) else "1")
        marcados_previos = [x for x in (request.args.get("m") or "").split(",") if x] or sorted(premarcados)
        return pagina("turno", atras=url_for("app.cola", almacen=t["almacen"]), t=t, modo=modo, mio=mio, proveedor=proveedor, info=info, q=q, resultados=resultados,
                      estado_texto=R.ESTADO_WMS.get(t["estado_cola"], t["estado_cola"]), error=error, mensaje=request.args.get("m"),
                      no_esperados=request.args.get("ne"), viaje=viaje_t, premarcados=premarcados, alternativas=alternativas,
                      paso=paso if paso in ("1", "2", "3") else "1", marcados_previos=marcados_previos, hoy=atencion.alm.ahora().date().isoformat())

    @bp.post("/turno/<turno_id>/viaje")
    def turno_viaje(turno_id):
        """C9 (29/10): el encargado corrige qué viaje avisado cumple este turno (o ninguno) antes de crear la REC."""
        vid = (request.form.get("viaje_id") or "").strip()
        return accion_turno(turno_id, lambda t: atencion.cambiar_viaje(turno_id, g.perfil, vid or None), "Viaje cambiado." if vid else "El turno queda sin viaje avisado.")

    @bp.post("/turno/<turno_id>/rec")
    def turno_rec(turno_id):
        turno_o_404(turno_id)
        f = request.form
        no_esperados = [x for x in re.split(r"[,\s;]+", f.get("no_esperados") or "") if x]
        try:
            rid = atencion.crear_rec(turno_id, g.perfil, f.get("proveedor_id"), f.getlist("marcados"), no_esperados, f.get("desde"),
                                     usar_provisional=not f.get("sin_provisional"))
        except ErrorAtencion as e:
            return redirect(url_for("app.turno", turno_id=turno_id, proveedor=f.get("proveedor_id"), desde=f.get("desde"), ne=f.get("no_esperados"), e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rid, m="REC creada."))

    @bp.get("/turno/<turno_id>/foto/<foto_id>")
    def turno_foto(turno_id, foto_id):
        exigir_atencion()
        if not g.perfil and getattr(g, "expediente_rec", None):          # E5: con el enlace del expediente, solo las fotos de su turno
            r_ = repo_rec.rec(g.expediente_rec) if repo_rec else None
            if not r_ or r_.get("turno_id") != turno_id:
                abort(403)
            f = atencion.alm.foto(turno_id, foto_id)
            if not f:
                abort(404)
            return Response(f[1], mimetype=f[0])
        try:
            f = atencion.foto_turno(g.perfil, turno_id, foto_id)
        except ErrorAtencion:
            abort(403)
        if not f:
            abort(404)
        return Response(f[1], mimetype=f[0])

    @bp.get("/productos")
    def productos():
        """Masters activos por nombre o código (3 letras o más), para los no esperados."""
        exigir_atencion()
        if not I.puede(g.perfil, "ver"):
            abort(403)
        try:
            return jsonify({"productos": atencion.buscar_productos((request.args.get("q") or "").strip())})
        except ErrorAtencion as e:
            return jsonify({"productos": [], "error": str(e)})

    # ── corte 3, C2: el viaje avisado («voy de camino») ─────────────────────
    @bp.get("/viaje/<viaje_id>")
    def viaje(viaje_id):
        if viajes is None:
            abort(503, "Los viajes no están disponibles en este servicio.")
        v = viajes.ver(viaje_id)
        if not v:
            abort(404, "No existe ese viaje.")
        if not I.puede(g.perfil, "ver", v["almacen"]):
            abort(403, "Este viaje es de otro almacén.")
        return pagina("viaje", atras=url_for("app.inicio"), v=v, mensaje=request.args.get("m"), error=request.args.get("e"))

    @bp.post("/viaje/<viaje_id>/cancelar")
    def viaje_cancelar(viaje_id):
        if viajes is None:
            abort(503)
        v = viajes.ver(viaje_id)
        if not v:
            abort(404, "No existe ese viaje.")
        if not I.puede(g.perfil, "atender", v["almacen"]):
            abort(403, "No tiene permiso para esto.")
        try:
            viajes.cancelar_por_id(viaje_id, g.perfil)
        except ErrorViaje as e:
            return redirect(url_for("app.viaje", viaje_id=viaje_id, e=str(e)))
        return redirect(url_for("app.viaje", viaje_id=viaje_id, m="Viaje cancelado."))

    # ── la ficha de la recepción (F7, 21/10) ───────────────────────────────
    @bp.get("/recepcion/<rec_id>")
    def recepcion(rec_id):
        exigir_atencion()
        r = atencion.ver_rec(rec_id)
        if not r:
            abort(404, "No existe esa REC.")
        if not I.puede(g.perfil, "ver", r["almacen"]):
            abort(403, "Esta REC es de otro almacén.")
        conteos = existencia.de_rec(rec_id) if existencia else []
        for c in conteos:
            c["asignado_nombre"] = nombre_de(c.get("asignado_a"))
        llegada = recibo.ver(rec_id) if recibo else None
        difs = repo_rec.diferencias_de(rec_id) if repo_rec else []
        nombres_master = {str(l["master_id"]): l.get("descripcion") for l in r.get("lineas") or []}
        for d in difs:                            # la fila de la diferencia no trae el nombre del producto; la REC sí
            d.setdefault("descripcion", None)
            d["descripcion"] = d["descripcion"] or nombres_master.get(str(d.get("master_id")))
        t = atencion.turno(r["turno_id"]) if r.get("turno_id") else None
        f = F.pasos(r, conteos, difs, llegada, t, g.perfil["usuario_id"], lambda a: I.puede(g.perfil, a, r["almacen"]), ruta_app,
                    modo=atencion.modo(r["almacen"]), nombres=nombre_de)
        # Etapa 5: ¿quién cuenta el estante? (solo mientras el conteo esté por tomar y nadie haya sido avisado); el historial, plegado
        primero = min(conteos, key=lambda c: int(c.get("numero") or 0)) if conteos else None
        pregunta_estante = bool(primero and primero.get("estado") == "Por tomar" and not primero.get("heredado_de") and I.puede(g.perfil, "contar", r["almacen"])
                                and repo_av and not repo_av.eventos_abiertos(tipo="conteo.asignar", entidad="conteo", entidad_id=primero["conteo_id"]))
        historial = []
        for m in (ids.bitacora("recepcion", rec_id) if ids else []):
            historial.append({"ts": m.get("ts"), "accion": m.get("accion"), "de": m.get("de_estado"), "a": m.get("a_estado"), "quien": nombre_de(m.get("actor_id")) if m.get("actor_id") else "",
                              "origen": m.get("actor_origen")})
        # 04/11: el conduce de devolución después de confirmar: solo el encargado, con el camión en el patio
        puede_devolver = bool(llegada and llegada.get("estado") == "Recibida" and I.puede(g.perfil, "devolver", r["almacen"]) and recibo.puede_devolver_aun(llegada) is None)
        por_devolver = [l for l in (llegada or {}).get("lineas") or [] if l.get("vino") and l.get("no_esperado") and l.get("autorizacion") == "rechazado" and float(l.get("recibido") or 0) > 0]
        return pagina("recepcion", atras=url_for("app.inicio"), r=r, conteos=conteos, llegada=llegada, turno=t, ficha=f, pregunta_estante=pregunta_estante, historial=historial,
                      mensaje=request.args.get("m"), error=request.args.get("e"), puede_devolver=puede_devolver, por_devolver=por_devolver,
                      prueba=repo_rec.prueba(rec_id) if (repo_rec and g.perfil.get("es_admin")) else None,      # 022: solo el Admin la ve
                      piloto_en_curso=atencion.piloto_en_curso())

    @bp.get("/rec/<rec_id>")
    def rec(rec_id):
        """La dirección vieja (F2–F5) sigue valiendo: lleva a la ficha."""
        return redirect(url_for("app.recepcion", rec_id=rec_id, **{k: v for k, v in request.args.items() if k in ("m", "e")}))

    # ── etapa 5 (E3): la ficha de oficina (Compras, Contabilidad, Gerencia, ADMIN): solo lectura, salvo autorizar ──
    def exigir_oficina():
        if not I.puede(g.perfil, "ver_oficina"):
            abort(403, "La ficha de oficina es de Compras, Contabilidad y Gerencia.")

    def pagina_oficina(r=None, t=None, v=None, conteos=(), entrega=None, docs=()):
        et = O.etapas(r, t, v, conteos, entrega, docs, nombre_de)
        pend = [l for l in (r or {}).get("lineas") or [] if l.get("no_esperado") and l.get("autorizacion") == "pendiente"]
        prov = (r or t or v or {}).get("proveedor_nombre") or (t or {}).get("empresa_texto") or "proveedor"
        ocs = O.ocs_de(r) if r else [str(o) for o in ((v or {}).get("ordenes") or (t or {}).get("ocs_declaradas") or [])]
        return pagina("oficina", atras=url_for("app.inicio"), r=r, t=t, v=v, etapas=et, prod=O.lineas(r) if r else None, ocs=ocs, docs=list(docs or []),
                      pendientes_ne=pend, entrega=entrega, proveedor=prov, almacen_ficha=(r or t or v or {}).get("almacen"), estado_texto=O.estado_texto(r, t, v),
                      volver=request.path, mensaje=request.args.get("m"), error=request.args.get("e"))

    @bp.get("/oficina/<rec_id>")
    def oficina(rec_id):
        exigir_oficina()
        exigir_atencion()
        r = atencion.ver_rec(rec_id)
        if not r:
            abort(404, "No existe esa REC.")
        t = atencion.turno(r["turno_id"]) if r.get("turno_id") else None
        v = viajes.ver(r["viaje_id"]) if (viajes and r.get("viaje_id")) else None
        conteos = existencia.de_rec(rec_id) if existencia else []
        entrega = repo_rec.entrega(rec_id) if repo_rec else None
        docs = repo_rec.documentos(rec_id) if (repo_rec and hasattr(repo_rec, "documentos")) else []
        return pagina_oficina(r, t, v, conteos, entrega, docs)

    @bp.get("/oficina/turno/<turno_id>")
    def oficina_turno(turno_id):
        """Antes de la REC («llegó»): las etapas conocidas hasta ahí; con REC, redirige a ella."""
        exigir_oficina()
        exigir_atencion()
        t = atencion.turno(turno_id)
        if not t:
            abort(404, "No existe ese turno.")
        if t.get("rec_id"):
            return redirect(url_for("app.oficina", rec_id=t["rec_id"]))
        v = viajes.ver(t["viaje_id"]) if (viajes and t.get("viaje_id")) else None
        return pagina_oficina(None, t, v)

    @bp.get("/oficina/viaje/<viaje_id>")
    def oficina_viaje(viaje_id):
        """Antes del turno («viene de camino»); con turno, redirige a él (y de ahí a la REC)."""
        exigir_oficina()
        if viajes is None:
            abort(503, "Los viajes no están disponibles en este servicio.")
        v = viajes.ver(viaje_id)
        if not v:
            abort(404, "No existe ese viaje.")
        if v.get("turno_id"):
            return redirect(url_for("app.oficina_turno", turno_id=v["turno_id"]))
        return pagina_oficina(None, None, v)

    @bp.get("/rec/<rec_id>/documento/<documento_id>")
    def rec_documento(rec_id, documento_id):
        """El conduce de devolución en PDF: el almacén (ver), la oficina y el ADMIN."""
        if repo_rec is None or not hasattr(repo_rec, "documento"):
            abort(503)
        r = repo_rec.rec(rec_id)
        if not r:
            abort(404, "No existe esa REC.")
        if not (I.puede(g.perfil, "ver", r["almacen"]) or I.puede(g.perfil, "ver_oficina") or getattr(g, "expediente_rec", None) == rec_id):
            abort(403)
        d = repo_rec.documento(documento_id)
        if not d or d.get("rec_id") != rec_id or not d.get("datos"):
            abort(404, "No existe ese documento.")
        return Response(d["datos"], mimetype=d["mime"], headers={"Content-Disposition": 'inline; filename="%s"' % d["nombre"], "X-Sha256": d["sha256"]})

    # ── etapa 5 (E5): el expediente de una recepción (ADMIN, Gerencia, auditor; o el enlace de un solo uso del bot de auditoría) ──
    def puede_expediente(rec_id):
        return bool(g.perfil and I.puede(g.perfil, "ver_expediente")) or getattr(g, "expediente_rec", None) == rec_id

    @bp.get("/expediente/e/<token>")
    def expediente_enlace(token):
        """El enlace de un solo uso (24 h): se consume y deja una cookie de 30 minutos para ese expediente (para que carguen las fotos)."""
        rec_id = ids.canjear_enlace_expediente(token, request.remote_addr)
        if not rec_id:
            return pagina("aviso", atras=None, titulo="Enlace vencido", texto="Este enlace ya se usó o pasaron más de 24 horas. Pida otro."), 410
        resp = redirect(url_for("app.expediente", rec_id=rec_id))
        resp.set_cookie(COOKIE_EXP, cookie_expediente(rec_id), max_age=30 * 60, httponly=True, samesite="Lax", secure=request.is_secure, path="/app")
        return resp

    @bp.get("/expediente/<rec_id>")
    def expediente(rec_id):
        if not puede_expediente(rec_id):
            abort(403, "El expediente lo ven el ADMIN, Gerencia y el auditor, o quien tenga su enlace.")
        if repo_rec is None or atencion is None:
            abort(503)
        r = repo_rec.rec(rec_id)
        if not r:
            abort(404, "No existe esa REC.")
        r["fotos"] = repo_rec.fotos(rec_id)
        t = atencion.turno(r["turno_id"]) if r.get("turno_id") else None
        ev_t = atencion.alm.eventos_del_turno(r["turno_id"]) if (r.get("turno_id") and hasattr(atencion.alm, "eventos_del_turno")) else []
        v = viajes.ver(r["viaje_id"]) if (viajes and r.get("viaje_id")) else None
        conteos = [repo_rec.conteo(c["conteo_id"]) for c in repo_rec.conteos_de_rec(rec_id)]
        difs = [repo_rec.diferencia(d["dif_id"]) for d in repo_rec.diferencias_de(rec_id)]
        nombres_master = {str(l["master_id"]): l.get("descripcion") for l in r.get("lineas") or []}
        for d in difs:
            d["descripcion"] = d.get("descripcion") or nombres_master.get(str(d.get("master_id")))
        movs = list(ids.bitacora("recepcion", rec_id)) + list(ids.bitacora("entrega", rec_id))     # 07/11: el testigo del conduce sin firma
        for c in conteos:
            movs += ids.bitacora("conteo", c["conteo_id"])
        for l in r.get("lineas") or []:
            movs += ids.bitacora("linea", l["linea_id"])
        for d in difs:
            movs += ids.bitacora("diferencia", d["dif_id"])
            for a in d.get("ajustes") or []:
                movs += ids.bitacora("ajuste", a["ajuste_id"])
            for i in d.get("investigaciones") or []:
                movs += ids.bitacora("investigacion", i["inv_id"])
        ent_ids = ([rec_id, r.get("turno_id"), r.get("viaje_id")] + [c["conteo_id"] for c in conteos] + [l["linea_id"] for l in r.get("lineas") or []] + [d["dif_id"] for d in difs]
                   + [a["ajuste_id"] for d in difs for a in d.get("ajustes") or []] + [i["inv_id"] for d in difs for i in d.get("investigaciones") or []])
        eventos_av = repo_av.eventos_de_entidades(ent_ids) if (repo_av is not None and hasattr(repo_av, "eventos_de_entidades")) else []
        x = X.armar(r, t, v, ev_t, movs, conteos, difs, eventos_av, repo_rec.cambios_de(rec_id), repo_rec.documentos(rec_id) if hasattr(repo_rec, "documentos") else [],
                    repo_rec.entrega(rec_id), nombre_de, fotos=r["fotos"],
                    correcciones_datos=repo_rec.correcciones_de(rec_id) if hasattr(repo_rec, "correcciones_de") else None)
        return pagina("expediente", atras=(url_for("app.inicio") if g.perfil else None), r=r, turno=t, viaje=v, x=x, ocs=O.ocs_de(r), fotos_turno=(t or {}).get("fotos") or [])

    # ── corte 2, F5: la llegada ────────────────────────────────────────────
    def exigir_recibo():
        if recibo is None:
            abort(503, "La llegada no está disponible en este servicio.")

    def rec_llegada_o_404(rec_id):
        exigir_recibo()
        r = recibo.ver(rec_id)
        if not r:
            abort(404, "No existe esa REC.")
        if not I.puede(g.perfil, "ver", r["almacen"]):
            abort(403, "Esta REC es de otro almacén.")
        return r

    @bp.get("/llegadas")
    def llegadas():
        exigir_recibo()
        alm = almacen_de_lista()
        if not alm:
            return sin_almacenes()
        return pagina("llegadas", atras=url_for("app.inicio"), selector=True, filas=recibo.lista(alm))

    @bp.get("/llegada/<rec_id>")
    def llegada(rec_id):
        r = rec_llegada_o_404(rec_id)
        puede_confirmar = recibo._puede_confirmar(g.perfil, r)          # 07/11: también quien contó, si confirma por ausencia de los encargados
        motivos, forzadas = [], {}
        if puede_confirmar:                        # 04/11: «¿Algo vuelve en el camión?»: los motivos y el no esperado rechazado, que vuelve completo
            motivos = recibo._motivos()
            forzadas = {str(l["master_id"]): {"cantidad": l.get("recibido")} for l in r["lineas"] if l.get("vino") and l.get("no_esperado") and l.get("autorizacion") == "rechazado"}
        return pagina("llegada", atras=url_for("app.recepcion", rec_id=rec_id), r=r, error=request.args.get("e"), mensaje=request.args.get("m"),
                      puede_confirmar=puede_confirmar, motivos=motivos, forzadas=forzadas, motivos_reapertura=L.MOTIVOS_REAPERTURA,
                      testigos=recibo.testigos_posibles(r, g.perfil) if puede_confirmar else [])

    @bp.get("/recepcion/<rec_id>/devolucion")
    def devolucion(rec_id):
        """04/11: el conduce de devolución después de confirmar: lo decide el encargado mientras el camión siga en el patio."""
        r = rec_llegada_o_404(rec_id)
        if not I.puede(g.perfil, "devolver", r["almacen"]):
            abort(403, "El conduce de devolución lo crea un encargado del almacén.")
        motivo_no = recibo.puede_devolver_aun(r)
        lineas, forzadas, motivos = recibo.lineas_para_devolver(rec_id)
        disponible = {str(l["master_id"]): float(l.get("recibido") or 0) for l in lineas}
        return pagina("devolucion", atras=url_for("app.recepcion", rec_id=rec_id), r=r, lineas=lineas, forzadas=forzadas, motivos=motivos, disponible=disponible,
                      motivo_no=motivo_no, error=request.args.get("e"), mensaje=request.args.get("m"))

    @bp.post("/recepcion/<rec_id>/devolucion")
    def devolucion_crear(rec_id):
        rec_llegada_o_404(rec_id)
        try:
            res = recibo.devolver(rec_id, g.perfil, request.form)
        except ErrorLlegada as e:
            return redirect(url_for("app.devolucion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m=res["texto"]))

    def resumen_llegada(rec_id):
        """F7: lo que la pantalla necesita después de guardar una línea: contados, total y ceros, sin esperado ni stock."""
        r = recibo.ver(rec_id)
        lineas = [l for l in r["lineas"] if l.get("vino")]
        return {"contados": sum(1 for l in lineas if l.get("recibido") is not None), "total": len(lineas),
                "ceros": [l["master_id"] for l in lineas if l.get("recibido") is not None and float(l["recibido"]) == 0], "estado": r["estado"]}

    @bp.post("/llegada/<rec_id>/guardar")
    def llegada_guardar(rec_id):
        rec_llegada_o_404(rec_id)
        try:
            cap = recibo.guardar(rec_id, g.perfil, request.form, request.files)
        except ErrorLlegada as e:
            if pide_json():
                return jsonify({"ok": False, "error": str(e)}), 400
            return redirect(url_for("app.llegada", rec_id=rec_id, e=str(e)))
        if pide_json():
            return jsonify(dict({"ok": True, "guardadas": sorted(cap["capturas"])}, **resumen_llegada(rec_id)))
        return redirect(url_for("app.llegada", rec_id=rec_id, m="Avance guardado."))

    @bp.post("/llegada/<rec_id>/terminar")
    def llegada_terminar(rec_id):
        """Etapa 5: el equipo terminó de contar; si quien contó es encargado sigue a la confirmación, si no, los encargados reciben el mensaje 5."""
        rec_llegada_o_404(rec_id)
        try:
            r = recibo.terminar_conteo(rec_id, g.perfil, request.form, request.files)
        except ErrorLlegada as e:
            if pide_json():
                return jsonify({"ok": False, "error": str(e)}), 400
            return redirect(url_for("app.llegada", rec_id=rec_id, e=str(e)))
        if pide_json():
            return jsonify(dict({"ok": True}, **r))
        if r.get("confirmar"):
            return redirect(url_for("app.llegada", rec_id=rec_id, m="Conteo cerrado: revise lo esperado contra lo recibido y confirme la llegada."))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="Conteo cerrado. Un encargado confirma la llegada."))

    @bp.post("/llegada/<rec_id>/reabrir")
    def llegada_reabrir(rec_id):
        rec_llegada_o_404(rec_id)
        try:
            recibo.reabrir_conteo(rec_id, g.perfil, request.form.get("motivo"), request.form.get("nota"))
        except ErrorLlegada as e:
            return redirect(url_for("app.llegada", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.llegada", rec_id=rec_id, m="La llegada volvió a «en curso»: corrija el conteo."))

    @bp.post("/llegada/<rec_id>/resumen")
    def llegada_resumen(rec_id):
        """21/10: lo que la pantalla muestra en la única confirmación: faltantes, lo que llegó de más (para decidir), el conduce, los ceros."""
        rec_llegada_o_404(rec_id)
        try:
            return jsonify(recibo.resumen(rec_id, g.perfil))
        except ErrorLlegada as e:
            return jsonify({"ok": False, "error": str(e)}), 400

    @bp.post("/llegada/<rec_id>/confirmar")
    def llegada_confirmar(rec_id):
        rec_llegada_o_404(rec_id)
        try:
            r = recibo.confirmar(rec_id, g.perfil, request.form, request.files)
        except ErrorLlegada as e:
            return redirect(url_for("app.llegada", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m=r["texto"]))

    @bp.post("/recepcion/<rec_id>/testigo")
    def rec_testigo(rec_id):
        """07/11: el testigo confirma desde la ficha que el chofer se negó a firmar el conduce (lo mismo que «Confirmo» en el bot)."""
        exigir_recibo()
        try:
            recibo.confirmar_testigo(rec_id, g.perfil, origen="miniapp")
        except ErrorLlegada as e:
            return redirect(url_for("app.recepcion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="Listo: quedó que el chofer se negó a firmar, con usted de testigo."))

    @bp.post("/rec/<rec_id>/sobrante")
    def rec_sobrante(rec_id):
        exigir_recibo()
        try:
            recibo.decidir_sobrante(rec_id, g.perfil, request.form.get("decision"), request.form.get("nota"))
        except ErrorLlegada as e:
            return redirect(url_for("app.recepcion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="Sobrante decidido."))

    @bp.post("/linea/<linea_id>/autorizar")
    def linea_autorizar(linea_id):
        exigir_recibo()
        l = recibo.rec.linea(linea_id)
        if not l:
            abort(404, "No existe esa línea.")
        from urllib.parse import urlencode
        volver = volver_o(url_for("app.recepcion", rec_id=l["rec_id"]))          # E3: desde la ficha de oficina se vuelve a ella
        sep = "&" if "?" in volver else "?"
        try:
            l2 = recibo.autorizar_no_esperado(linea_id, g.perfil, request.form.get("decision"), request.form.get("nota"))
        except ErrorLlegada as e:
            return redirect(volver + sep + urlencode({"e": str(e)}))
        m = "No esperado %s." % request.form.get("decision")
        if request.form.get("decision") == "rechazado":                       # 04/11: el conduce lo hace el encargado
            m += (" Se avisó a los encargados: lo devuelven en un conduce antes de que salga el camión." if l2.get("devolver")
                  else " El encargado lo devuelve en el conduce al confirmar la llegada.")
        return redirect(volver + sep + urlencode({"m": m}))

    # ── corte 2, F3: el conteo de existencia y los recuentos ──────────────
    def exigir_existencia():
        if existencia is None:
            abort(503, "Los conteos no están disponibles en este servicio.")

    def conteo_o_404(conteo_id):
        exigir_existencia()
        c = existencia.ver(conteo_id)
        if not c:
            abort(404, "No existe ese conteo.")
        if not I.puede(g.perfil, "ver", c["almacen"]):
            abort(403, "Este conteo es de otro almacén.")
        return c

    def accion_conteo(conteo_id, fn, exito):
        conteo_o_404(conteo_id)
        try:
            r = fn()
        except ErrorConteo as e:
            return redirect(url_for("app.conteo", conteo_id=conteo_id, e=str(e)))
        return redirect(url_for("app.conteo", conteo_id=conteo_id, m=(r if isinstance(r, str) else exito)))

    @bp.get("/conteos")
    def conteos():
        exigir_existencia()
        alm = almacen_de_lista()
        if not alm:
            return sin_almacenes()
        return pagina("conteos", atras=url_for("app.inicio"), selector=True, conteos=existencia.lista(alm))

    @bp.get("/conteo/<conteo_id>")
    def conteo(conteo_id):
        c = conteo_o_404(conteo_id)
        mio = (c.get("asignado_a") or "") == g.perfil["usuario_id"]
        atras = url_for("app.recepcion", rec_id=c["rec_id"]) if c.get("rec_id") else (url_for("app.viaje", viaje_id=c["viaje_id"]) if c.get("viaje_id") else url_for("app.inicio"))
        return pagina("conteo", atras=atras, c=c, mio=mio, parametros=existencia._parametros(),
                      error=request.args.get("e"), mensaje=request.args.get("m"))

    @bp.post("/recepcion/<rec_id>/estante")
    def recepcion_estante(rec_id):
        """Etapa 5: después de crear la REC, ¿quién cuenta el estante? «Lo cuento yo» (toma el conteo, sin mensaje) o «Avisar al equipo»."""
        exigir_existencia()
        try:
            if (request.form.get("quien") or "") == "yo":
                c = existencia.contar_yo(rec_id, g.perfil)
                return redirect(url_for("app.conteo", conteo_id=c["conteo_id"], m="El conteo es suyo. Cuando esté frente a la mercancía, inícielo."))
            existencia.avisar_equipo(rec_id, g.perfil)
        except ErrorConteo as e:
            return redirect(url_for("app.recepcion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="El equipo recibe el aviso para contar el estante."))

    @bp.post("/conteo/<conteo_id>/tomar")
    def conteo_tomar(conteo_id):
        return accion_conteo(conteo_id, lambda: existencia.tomar(conteo_id, g.perfil) and "Conteo tomado. Cuando esté frente a la mercancía, inicie el conteo.", "")

    @bp.post("/conteo/<conteo_id>/soltar")
    def conteo_soltar(conteo_id):
        return accion_conteo(conteo_id, lambda: existencia.soltar(conteo_id, g.perfil) and "El conteo volvió a quedar por tomar; el equipo recibe el aviso otra vez.", "")

    @bp.post("/conteo/<conteo_id>/iniciar")
    def conteo_iniciar(conteo_id):
        return accion_conteo(conteo_id, lambda: existencia.iniciar(conteo_id, g.perfil) and "Foto del SIC tomada. Cuente a ciegas y guarde o finalice.", "")

    def resumen_conteo(conteo_id):
        """F7: contados, total y ceros después de guardar una línea; nunca el esperado ni el stock."""
        c = existencia.ver(conteo_id)
        return {"contados": sum(1 for l in c["lineas"] if l.get("fisico_total") is not None), "total": len(c["lineas"]),
                "ceros": [l["master_id"] for l in c["lineas"] if l.get("fisico_total") is not None and float(l["fisico_total"]) == 0], "estado": c["estado"]}

    @bp.post("/conteo/<conteo_id>/guardar")
    def conteo_guardar(conteo_id):
        if pide_json():
            conteo_o_404(conteo_id)
            try:
                cap = existencia.guardar(conteo_id, g.perfil, request.form)
            except ErrorConteo as e:
                return jsonify({"ok": False, "error": str(e)}), 400
            return jsonify(dict({"ok": True, "guardadas": sorted(cap["capturas"])}, **resumen_conteo(conteo_id)))
        return accion_conteo(conteo_id, lambda: existencia.guardar(conteo_id, g.perfil, request.form) and "Avance guardado.", "Avance guardado.")

    @bp.post("/conteo/<conteo_id>/finalizar")
    def conteo_finalizar(conteo_id):
        return accion_conteo(conteo_id, lambda: existencia.finalizar(conteo_id, g.perfil, request.form)["texto"], "")

    # ── corte 2, F4: las diferencias ───────────────────────────────────────
    def exigir_resolucion():
        if resolucion is None:
            abort(503, "Las diferencias no están disponibles en este servicio.")

    def dif_o_404(dif_id):
        exigir_resolucion()
        d = resolucion.ver(dif_id)
        if not d:
            abort(404, "No existe esa diferencia.")
        if not I.puede(g.perfil, "ver", d["almacen"]):
            abort(403, "Esta diferencia es de otro almacén.")
        return d

    def accion_dif(dif_id, fn, exito):
        # C5 (28/10): las diferencias se deciden en el WMS (Recepción → Diferencias); la mini app avisa y muestra, no decide.
        dif_o_404(dif_id)
        return redirect(url_for("app.diferencia", dif_id=dif_id, e="Las diferencias se deciden en el WMS (Recepción → Diferencias). Aquí solo se consultan."))

    @bp.get("/diferencias")
    def diferencias():
        exigir_resolucion()
        alm = almacen_de_lista()
        if not alm:
            return sin_almacenes()
        filas = resolucion.pendientes(alm)
        for f in filas:                    # etapa 5: quién la tiene (el auditor de la investigación, o quien la decidió)
            inv = [i for i in (repo_rec.investigaciones_abiertas() if repo_rec else []) if i.get("dif_id") == f.get("dif_id")]
            f["tiene"] = nombre_de(inv[0].get("auditor_id")) if inv and inv[0].get("auditor_id") else (f.get("decidida_nombre") or "")
        por_rec = {}
        for f in filas:
            por_rec.setdefault(f.get("rec_id"), {"rec_id": f.get("rec_id"), "proveedor_nombre": f.get("proveedor_nombre"), "filas": []})["filas"].append(f)
        return pagina("diferencias", atras=url_for("app.inicio"), selector=True, filas=filas, grupos=list(por_rec.values()))

    @bp.get("/diferencia/<dif_id>")
    def diferencia(dif_id):
        d = dif_o_404(dif_id)
        return pagina("diferencia", atras=url_for("app.recepcion", rec_id=d["rec_id"]), d=d, error=request.args.get("e"), mensaje=request.args.get("m"))

    @bp.post("/diferencia/<dif_id>/decidir")
    def diferencia_decidir(dif_id):
        f = request.form
        return accion_dif(dif_id, lambda: resolucion.decidir(dif_id, g.perfil, f.get("motivo_id"), f.get("salida"), f.get("texto"), f.get("referencia")) and "Decisión guardada.", "")

    def dif_de_ajuste(ajuste_id):
        exigir_resolucion()
        a = resolucion.rec.ajuste(ajuste_id)
        if not a:
            abort(404, "No existe ese ajuste.")
        return a["dif_id"]

    @bp.post("/ajuste/<ajuste_id>/aprobar")
    def ajuste_aprobar(ajuste_id):
        return accion_dif(dif_de_ajuste(ajuste_id), lambda: resolucion.aprobar(ajuste_id, g.perfil) and "Ajuste aprobado: quien lo decidió registra la referencia del SIC.", "")

    @bp.post("/ajuste/<ajuste_id>/rechazar")
    def ajuste_rechazar(ajuste_id):
        return accion_dif(dif_de_ajuste(ajuste_id), lambda: resolucion.rechazar(ajuste_id, g.perfil, request.form.get("motivo")) and "Ajuste rechazado: la diferencia vuelve a quien la decidió.", "")

    @bp.post("/ajuste/<ajuste_id>/referencia")
    def ajuste_referencia(ajuste_id):
        return accion_dif(dif_de_ajuste(ajuste_id), lambda: resolucion.registrar_referencia(ajuste_id, g.perfil, request.form.get("referencia")) and "Referencia del SIC registrada.", "")

    def dif_de_inv(inv_id):
        exigir_resolucion()
        i = resolucion.rec.investigacion(inv_id)
        if not i:
            abort(404, "No existe esa investigación.")
        return i["dif_id"]

    @bp.post("/investigacion/<inv_id>/tomar")
    def investigacion_tomar(inv_id):
        return accion_dif(dif_de_inv(inv_id), lambda: resolucion.tomar_investigacion(inv_id, g.perfil) and "Investigación tomada.", "")

    @bp.post("/investigacion/<inv_id>/cerrar")
    def investigacion_cerrar(inv_id):
        f = request.form
        return accion_dif(dif_de_inv(inv_id), lambda: resolucion.cerrar_investigacion(inv_id, g.perfil, f.get("hallazgo"), f.get("accion"), f.get("referencia")) and "Investigación cerrada.", "")

    @bp.post("/rec/<rec_id>/foto")
    def rec_foto_subir(rec_id):
        exigir_atencion()
        archivo = request.files.get("foto")
        datos = archivo.read() if archivo else b""
        try:
            atencion.agregar_foto_rec(rec_id, g.perfil, request.form.get("uso"), datos)
        except ErrorAtencion as e:
            return redirect(url_for("app.recepcion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="Foto agregada."))

    @bp.get("/rec/<rec_id>/foto/<foto_id>")
    def rec_foto(rec_id, foto_id):
        exigir_atencion()
        if not g.perfil and getattr(g, "expediente_rec", None):          # E5: con el enlace del expediente, solo las fotos de esa REC
            if g.expediente_rec != rec_id or not repo_rec:
                abort(403)
            f = repo_rec.foto(foto_id) if any(x["foto_id"] == foto_id for x in repo_rec.fotos(rec_id)) else None
            if not f:
                abort(404)
            return Response(f[1], mimetype=f[0])
        try:
            f = atencion.foto_rec(g.perfil, rec_id, foto_id)
        except ErrorAtencion:
            abort(403)
        if not f:
            abort(404)
        return Response(f[1], mimetype=f[0])

    @bp.post("/rec/<rec_id>/cancelar")
    def rec_cancelar(rec_id):
        exigir_atencion()
        try:
            atencion.cancelar_rec(rec_id, g.perfil, request.form.get("motivo"))
        except ErrorAtencion as e:
            return redirect(url_for("app.recepcion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="REC cancelada."))

    @bp.post("/recepcion/<rec_id>/prueba")
    def rec_prueba(rec_id):
        """022 (10/11/2026): el Admin marca la REC como prueba, con motivo; el cierre deja de juzgarla."""
        exigir_atencion()
        try:
            atencion.marcar_prueba(rec_id, g.perfil, request.form.get("motivo"))
        except ErrorAtencion as e:
            return redirect(url_for("app.recepcion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="Marcada como prueba: el cierre no la juzga."))

    @bp.post("/recepcion/<rec_id>/no-prueba")
    def rec_no_prueba(rec_id):
        """024 (10/11/2026): el Admin quita la marca, con motivo; el cierre la vuelve a juzgar."""
        exigir_atencion()
        try:
            atencion.desmarcar_prueba(rec_id, g.perfil, request.form.get("motivo"))
        except ErrorAtencion as e:
            return redirect(url_for("app.recepcion", rec_id=rec_id, e=str(e)))
        return redirect(url_for("app.recepcion", rec_id=rec_id, m="Ya no es de prueba: el cierre la vuelve a juzgar."))

    return bp
