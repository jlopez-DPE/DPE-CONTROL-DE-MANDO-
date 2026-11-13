# -*- coding: utf-8 -*-
"""
identidad.py - Las reglas de identidad del servicio de recepción, sin base ni red (corte 2, F1).

    El WMS es dueño de los usuarios: manda WMS_Usuarios sin la contraseña (normalizar_usuario).
    El servicio agrega las funciones de recepción (FUNCIONES) y el vínculo con Telegram.
    Lo que se decide aquí: a qué equivale cada rol y función (puede), quién recibe cada evento
    (destinatarios), cómo se verifica la firma de Telegram (verificar_init_data) y cómo se
    generan códigos y tokens. La persistencia está en repositorio_id.py.
"""
import hashlib
import hmac
import json
import re
import secrets
from urllib.parse import parse_qsl, urlencode

FUNCIONES = ("auditor", "aprobador_ajustes", "compras", "contabilidad", "encargado")     # etapa 5: encargado (por almacén)
ROLES = ("ADMIN", "ALMACEN", "COMPRAS", "GERENCIA", "FINANZAS")
EDAD_MAX_INIT_DATA = 24 * 3600
RE_ALMACEN = re.compile(r"\d{3}")

# Qué hace falta para cada acción: el rol base del WMS o una función del servicio. ADMIN puede todo.
ACCIONES = {
    "atender":               {"roles": ("ALMACEN",), "funciones": (), "por_almacen": True},
    "contar":                {"roles": ("ALMACEN",), "funciones": (), "por_almacen": True},
    "recontar":              {"roles": ("ALMACEN",), "funciones": (), "por_almacen": True},
    "llegada":               {"roles": ("ALMACEN",), "funciones": (), "por_almacen": True},
    "confirmar_llegada":     {"roles": (), "funciones": ("encargado",), "por_almacen": True},        # etapa 5: solo un encargado confirma la llegada
    "camion_salio":          {"roles": (), "funciones": ("encargado",), "por_almacen": True},        # etapa 5: «Camión salió» (o el chofer con su QR)
    "cancelar_turnos_cierre": {"roles": (), "funciones": ("encargado",), "por_almacen": True},       # etapa 5: los turnos que quedan al cierre
    "devolver":              {"roles": (), "funciones": ("encargado",), "por_almacen": True},        # 04/11: el conduce de devolución lo decide el encargado
    "decidir_diferencia":    {"roles": (), "funciones": ("auditor",), "por_almacen": True},          # etapa 5 (D1): la función auditor; el ADMIN por su llave
    "aprobar_ajuste":        {"roles": ("GERENCIA",), "funciones": ("aprobador_ajustes",), "por_almacen": True},
    "autorizar_no_esperado": {"roles": ("COMPRAS",), "funciones": ("compras",), "por_almacen": True},
    "decidir_sobrante":      {"roles": ("COMPRAS",), "funciones": ("compras",), "por_almacen": True},
    "investigar":            {"roles": (), "funciones": ("auditor",), "por_almacen": True},
    "resumen":               {"roles": ("COMPRAS", "GERENCIA", "FINANZAS"), "funciones": ("compras", "contabilidad", "aprobador_ajustes"), "por_almacen": False},
    "ver_oficina":           {"roles": ("COMPRAS", "GERENCIA", "FINANZAS"), "funciones": ("compras", "contabilidad", "aprobador_ajustes"), "por_almacen": False},   # etapa 5
    "ver_expediente":        {"roles": ("GERENCIA",), "funciones": ("aprobador_ajustes", "auditor"), "por_almacen": False},    # etapa 5 (E5): el expediente (y el ADMIN); el bot de auditoría, con su enlace
    "administrar":           {"roles": (), "funciones": (), "por_almacen": False},     # solo ADMIN
    "ver":                   {"roles": ROLES, "funciones": FUNCIONES, "por_almacen": True},
}


# ── usuarios del WMS ─────────────────────────────────────────────────────────
def almacenes_de(texto):
    """'101, 102' o 101102 (Sheets lo vuelve número) -> ['101', '102']. Igual que Auth.js."""
    s = str(texto or "").strip()
    if not s:
        return []
    if "," in s:
        partes = [p.strip() for p in s.split(",")]
    else:
        partes = RE_ALMACEN.findall(s) or [s]
    vistos = []
    for p in partes:
        if p and p not in vistos:
            vistos.append(p)
    return vistos


def normalizar_usuario(crudo):
    """
    Una fila de WMS_Usuarios como la manda el WMS: {id, nombre, almacenes, rol, activo, correo, vistas}.
    Nunca trae contraseña; si viniera, se descarta aquí. Devuelve None si no tiene id.
    """
    uid = str((crudo or {}).get("id") or (crudo or {}).get("usuario_id") or "").strip()
    if not uid:
        return None
    activo = crudo.get("activo")
    if isinstance(activo, str):
        activo = activo.strip().upper() in ("TRUE", "1", "SI", "SÍ", "VERDADERO")
    return {"usuario_id": uid, "nombre": str(crudo.get("nombre") or uid).strip()[:120],
            "almacenes": ",".join(almacenes_de(crudo.get("almacenes"))), "rol": str(crudo.get("rol") or "").strip().upper()[:20],
            "activo": bool(activo), "correo": str(crudo.get("correo") or "").strip()[:120],
            "vistas": str(crudo.get("vistas") or "").strip().lower()[:200]}


# ── perfil y permisos ────────────────────────────────────────────────────────
def perfil(usuario, funciones=(), vinculo=None, todas_funciones=False):
    """
    Lo que el resto del servicio consulta: rol, almacenes, funciones activas {funcion: [almacenes]} y si tiene Telegram.
    todas_funciones (solo desarrollo, TURNOS_DEV_TODAS_FUNCIONES): el perfil puede todo en todos los almacenes y recibe todos los avisos.
    """
    if not usuario:
        return None
    f = {}
    for x in funciones or ():
        if x.get("activa", True):
            f[x["funcion"]] = almacenes_de(x.get("almacenes"))
    return {"usuario_id": usuario["usuario_id"], "nombre": usuario.get("nombre") or usuario["usuario_id"],
            "rol": (usuario.get("rol") or "").upper(), "almacenes": almacenes_de(usuario.get("almacenes")),
            "activo": bool(usuario.get("activo", True)), "funciones": f,
            "telegram_id": (vinculo or {}).get("telegram_id"), "correo": usuario.get("correo") or "",
            "es_admin": (usuario.get("rol") or "").upper() == "ADMIN", "todas_funciones": bool(todas_funciones)}


def _funcion_cubre(almacenes_funcion, almacen):
    return not almacen or not almacenes_funcion or str(almacen) in almacenes_funcion


def puede(p, accion, almacen=None):
    """¿Este perfil puede hacer `accion` en `almacen`? Un perfil inactivo no puede nada."""
    if not p or not p.get("activo"):
        return False
    if p.get("es_admin") or p.get("todas_funciones"):
        return True
    regla = ACCIONES.get(accion)
    if not regla:
        return False
    alm = str(almacen) if almacen is not None else None
    if p["rol"] in regla["roles"]:
        if not regla["por_almacen"] or not alm or alm in p["almacenes"] or p["rol"] in ("COMPRAS", "GERENCIA", "FINANZAS"):
            return True
    for f in regla["funciones"]:
        if f in p["funciones"] and _funcion_cubre(p["funciones"][f], alm if regla["por_almacen"] else None):
            return True
    return False


OFICINA_ROLES = ("COMPRAS", "GERENCIA", "FINANZAS")
class FuncionProhibida(ValueError):
    """06/11/2026: una asignación de función que la regla no permite (el auditor no es del almacén)."""


def funcion_prohibida(funcion, usuario, funciones_activas):
    """
    06/11/2026: el auditor decide lo que el almacén cuenta, así que no puede ser del almacén. Devuelve el texto del rechazo, o ""
    si se puede: `auditor` a quien tiene el rol ALMACEN o la función `encargado`, no; `encargado` a quien ya es auditor, tampoco.
    usuario: {usuario_id, nombre, rol}; funciones_activas: los nombres de las que ya tiene activas.
    """
    u = usuario or {}
    nombre = u.get("nombre") or u.get("usuario_id") or "Ese usuario"
    activas = {str(f) for f in (funciones_activas or ())} - {funcion}
    if funcion == "auditor" and u.get("rol") == "ALMACEN":
        return "No se puede: %s es del almacén (rol ALMACEN). El auditor decide lo que cuenta el almacén, así que no puede ser del almacén." % nombre
    if funcion == "auditor" and "encargado" in activas:
        return "No se puede: %s es encargado. El auditor no puede ser del almacén: quítele antes la función encargado." % nombre
    if funcion == "encargado" and "auditor" in activas:
        return "No se puede: %s es auditor. El encargado es del almacén y el auditor no puede serlo: quítele antes la función auditor." % nombre
    return ""


def funciones_en_conflicto(usuarios, funciones):
    """
    06/11/2026: las funciones activas que ya están en la base y violan la regla (auditor con el rol ALMACEN o con la función
    encargado). Se listan al arrancar y en «Vínculos y funciones»; no se quitan solas. Devuelve [{usuario_id, nombre, rol, activo,
    funciones, motivo}].
    """
    por_usuario = {}
    for f in funciones or ():
        if f.get("activa", True) is not False and f.get("activa") != 0:
            por_usuario.setdefault(str(f["usuario_id"]), []).append(f)
    salida = []
    for u in usuarios or ():
        fs = por_usuario.get(str(u["usuario_id"])) or []
        nombres = {f["funcion"] for f in fs}
        if "auditor" not in nombres:
            continue
        motivos = (["tiene el rol ALMACEN"] if u.get("rol") == "ALMACEN" else []) + (["también es encargado"] if "encargado" in nombres else [])
        if motivos:
            salida.append({"usuario_id": str(u["usuario_id"]), "nombre": u.get("nombre") or "", "rol": u.get("rol") or "", "activo": bool(u.get("activo", True)),
                           "funciones": ", ".join("%s%s" % (f["funcion"], (" (%s)" % f["almacenes"]) if f.get("almacenes") else "") for f in sorted(fs, key=lambda x: x["funcion"])),
                           "motivo": "auditor y " + " y ".join(motivos)})
    return salida


OFICINA_POR_ALMACEN = ("COMPRAS", "FINANZAS")              # 04/11/2026: sus avisos, solo de sus almacenes (destinatarios)
FUNCIONES_POR_ALMACEN = ("compras", "contabilidad")        # sin almacenes propios, cubren los del usuario
OFICINA_FUNCIONES = ("compras", "contabilidad", "aprobador_ajustes", "auditor")


def es_oficina(p):
    """Etapa 5: Compras, Contabilidad, Gerencia y el auditor: ven la ficha de oficina y las cantidades; no cuentan."""
    return bool(p) and (p.get("rol") in OFICINA_ROLES or any(f in (p.get("funciones") or {}) for f in OFICINA_FUNCIONES))


def cantidades_visibles(p, estado_rec=None, almacen=None):
    """
    Etapa 5: quién ve lo esperado, el pendiente de la OC y lo que llegó de más. El almacén no, mientras cuenta: solo cuando la
    REC está «Recibida», o un encargado con la llegada contada (su pantalla de confirmación). La oficina, el auditor y el ADMIN
    (y el usuario de desarrollo con todas las funciones) siempre.
    """
    if not p or not p.get("activo"):
        return False
    if p.get("es_admin") or p.get("todas_funciones") or es_oficina(p):
        return True
    if estado_rec == "Recibida":
        return True
    if estado_rec == "Llegada contada" and puede(p, "confirmar_llegada", almacen):
        return True
    return False


def destinatarios(perfiles, regla):
    """
    Quiénes reciben un evento. regla: {rol?, roles?: [], funcion?, funciones?: [], almacen?, excluir?: [usuario_id], canal?: 'telegram'|'correo',
    encargado?: usuario_id (06/11: de los encargados, solo ese si sigue con vínculo; si no, todos), sustituto?: usuario_id (07/11: en
    lugar de los encargados, esa persona, si tiene vínculo)}.
    Roles y funciones suman (basta una). Por Telegram solo cuentan los vinculados; por correo, los que tienen correo.
    ADMIN entra solo si la regla lo nombra (rol 'ADMIN'): no recibe todo por ser admin. ALMACEN solo si el almacén es suyo;
    COMPRAS y FINANZAS también (04/11/2026: lo de un camión del 101 a la oficina del 101, no a la del 202), y sus funciones
    compras y contabilidad sin almacenes propios cubren los almacenes del usuario; quien no tiene almacenes en el WMS recibe
    todo. GERENCIA no se filtra. Un perfil con todas_funciones (desarrollo) entra en toda regla, salvo que esté en excluir.
    """
    canal = regla.get("canal", "telegram")
    alm = str(regla["almacen"]) if regla.get("almacen") else None
    excluir = {str(x) for x in regla.get("excluir") or ()}
    roles = {r for r in [regla.get("rol")] + list(regla.get("roles") or ()) if r}
    funciones = {f for f in [regla.get("funcion")] + list(regla.get("funciones") or ()) if f}
    salida = []
    for p in perfiles:
        if not p.get("activo") or p["usuario_id"] in excluir:
            continue
        pega = False
        if p["rol"] in roles:
            if p["rol"] == "ALMACEN":
                pega = not alm or alm in p["almacenes"]
            elif p["rol"] in ("ADMIN",) + OFICINA_POR_ALMACEN:
                pega = not (alm and p["almacenes"] and alm not in p["almacenes"])
            else:
                pega = True
        for f in funciones:
            cubre = (p["funciones"].get(f) or (p["almacenes"] if f in FUNCIONES_POR_ALMACEN else [])) if f in p["funciones"] else None
            if cubre is not None and _funcion_cubre(cubre, alm):
                pega = True
        if p.get("todas_funciones"):
            pega = True
        if not pega:
            continue
        if canal == "telegram" and not p.get("telegram_id"):
            continue
        if canal == "correo" and not p.get("correo"):
            continue
        salida.append(p)
    def es_encargado(p):
        return "encargado" in (p.get("funciones") or {}) and _funcion_cubre(p["funciones"]["encargado"], alm)
    quien = str(regla.get("encargado") or "")
    if quien:
        # 06/11: de los encargados, solo el que confirmó esa llegada; si ya no está (sin vínculo activo, inactivo o no es encargado
        # de ese almacén), les llega a los demás encargados. Los demás destinatarios (Compras, por ejemplo) no cambian.
        if any(p["usuario_id"] == quien and es_encargado(p) for p in salida):
            salida = [p for p in salida if p["usuario_id"] == quien or not es_encargado(p)]
    sust = str(regla.get("sustituto") or "")
    if sust:
        # 07/11: confirmó quien contó, por ausencia de los encargados: lo que va con la confirmación le llega a esa persona en lugar
        # de los encargados. Si ya no tiene vínculo activo (o correo, por correo), les llega a los encargados como siempre.
        s = next((p for p in perfiles if p["usuario_id"] == sust and p.get("activo") and p["usuario_id"] not in excluir
                  and (p.get("telegram_id") if canal == "telegram" else p.get("correo"))), None)
        if s:
            salida = [p for p in salida if not es_encargado(p) and p["usuario_id"] != sust] + [s]
    return salida


def para_quien_confirmo(rec):
    """
    07/11: a quién va lo que acompaña la confirmación de una llegada («¿Ya salió el camión?», el conduce, lo sin OC retenido), como
    argumentos de Avisador.emitir: el encargado que confirmó (06/11) o, si confirmó quien contó por ausencia de los encargados, esa persona.
    """
    r = rec or {}
    uid = str(r.get("recibida_por") or "")
    if not uid:
        return {}
    if r.get("confirmar_delegado_a") and str(r["confirmar_delegado_a"]) == uid:
        return {"sustituto": uid}
    return {"encargado": uid}


def encargados_de(perfiles, almacen):
    """07/11: los encargados activos de ese almacén (la función encargado lo cubre)."""
    return [p for p in perfiles or () if p.get("activo") and "encargado" in (p.get("funciones") or {}) and _funcion_cubre(p["funciones"]["encargado"], almacen)]


def todos_ausentes(perfiles, almacen, ausentes):
    """07/11: ¿están marcados ausentes todos los encargados del almacén? Sin encargados, no (no hay a quién reemplazar)."""
    enc = encargados_de(perfiles, almacen)
    return bool(enc) and all(p["usuario_id"] in (ausentes or {}) for p in enc)


def validar_ausencia(texto, hoy):
    """07/11: la fecha hasta la que alguien está ausente (incluida): 'YYYY-MM-DD', hoy o después. Devuelve (date, error)."""
    from datetime import date
    try:
        d = date.fromisoformat(str(texto or "").strip()[:10])
    except ValueError:
        return None, "Ponga hasta qué día no va a estar."
    if d < hoy:
        return None, "Esa fecha ya pasó: ponga hoy o un día que venga."
    if (d - hoy).days > 60:
        return None, "Como máximo 60 días; después se marca otra vez."
    return d, ""


# ── Telegram: initData ───────────────────────────────────────────────────────
def _clave_web_app(token):
    return hmac.new(b"WebAppData", str(token).encode(), hashlib.sha256).digest()


def firmar_init_data(campos, token):
    """Arma un initData firmado (para las pruebas): campos sin `hash`, con auth_date y user (dict o JSON)."""
    c = dict(campos)
    if isinstance(c.get("user"), dict):
        c["user"] = json.dumps(c["user"], separators=(",", ":"), ensure_ascii=False)
    cadena = "\n".join("%s=%s" % (k, c[k]) for k in sorted(c))
    c["hash"] = hmac.new(_clave_web_app(token), cadena.encode(), hashlib.sha256).hexdigest()
    return urlencode(c)


def verificar_init_data(init_data, token, ahora_ts, max_edad=EDAD_MAX_INIT_DATA):
    """
    (ok, datos, motivo). datos = {user: {id, first_name, username...}, auth_date, ...} si la firma vale,
    tiene menos de max_edad segundos y trae un usuario. Comparación en tiempo constante.
    """
    if not token:
        return False, None, "sin token del bot"
    try:
        pares = parse_qsl(str(init_data or ""), keep_blank_values=True, strict_parsing=True)
    except ValueError:
        return False, None, "initData mal formada"
    d = dict(pares)
    firma = d.pop("hash", None)
    if not firma or not d:
        return False, None, "sin firma"
    cadena = "\n".join("%s=%s" % (k, d[k]) for k in sorted(d))
    calculada = hmac.new(_clave_web_app(token), cadena.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculada, firma):
        return False, None, "firma inválida"
    try:
        edad = int(ahora_ts) - int(d.get("auth_date") or 0)
    except ValueError:
        return False, None, "auth_date inválida"
    if edad > max_edad or edad < -300:
        return False, None, "initData vencida"
    try:
        usuario = json.loads(d.get("user") or "null")
    except ValueError:
        usuario = None
    if not isinstance(usuario, dict) or not usuario.get("id"):
        return False, None, "sin usuario"
    d["user"] = usuario
    return True, d, ""


# ── códigos y tokens ─────────────────────────────────────────────────────────
def generar_codigo():
    return "%06d" % secrets.randbelow(1_000_000)


def nuevo_token():
    return secrets.token_urlsafe(32)


def hash_token(token):
    return hashlib.sha256(str(token or "").encode()).hexdigest()


def nombre_telegram(u):
    """Nombre para mostrar del usuario de Telegram, sin datos de más."""
    u = u or {}
    partes = [str(u.get("first_name") or "").strip(), str(u.get("last_name") or "").strip()]
    nombre = " ".join(p for p in partes if p)
    if u.get("username"):
        nombre = (nombre + " (@%s)" % u["username"]).strip()
    return nombre[:120] or str(u.get("id") or "")
