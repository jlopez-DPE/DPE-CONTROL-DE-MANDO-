"""
destinatarios.py - Quien recibe los mensajes del bot de auditoria (etapa 6, F3; plan, seccion 5).

La lista vive en cierre_semanal/parametros/destinatarios.json, que NO se versiona (lleva chats de Telegram); en el
repositorio va destinatarios.ejemplo.json, sin datos reales. La PC la relee en cada vuelta.

    {"personas": [{"nombre": "...", "rol": "admin_auditor", "telegram": "<chat>", "correo": "", "activo": true},
                  {"nombre": "...", "rol": "gerencial", "telegram": "<chat>", "activo": true},
                  {"nombre": "...", "rol": "compras", "telegram": "<chat>", "almacenes": "101,202", "activo": true}],
     "fallas": ["<chat>"]}

- rol: admin_auditor, gerencial o compras. Compras puede llevar sus almacenes (sin almacenes: todos).
- fallas: quienes reciben las caidas del sistema (F5), aparte.
- El alta: la persona le manda /start al bot y el flujo de n8n le contesta con su numero de chat; el Admin la agrega aqui.
"""
import json
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RUTA = AQUI / "parametros" / "destinatarios.json"
ROLES = ("admin_auditor", "gerencial", "compras")
CHAT = re.compile(r"^-?\d{3,20}$")


def _almacenes(v):
    if v in (None, "", []):
        return None
    if isinstance(v, (list, tuple)):
        partes = v
    else:
        partes = str(v).replace(";", ",").split(",")
    return {int(x) for x in (str(p).strip() for p in partes) if x.isdigit()} or None


def leer(ruta=None):
    """
    {personas: [{nombre, rol, telegram, correo, almacenes: set|None, activo}], fallas: [chat], errores: [texto]}. Un renglon con un
    rol o un chat que no se entiende queda fuera y lo dice en errores; sin archivo, la lista vacia y el error. Nunca lanza.
    """
    ruta = Path(ruta or RUTA)
    out = {"personas": [], "fallas": [], "errores": []}
    try:
        crudo = json.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError:
        out["errores"].append("no existe %s (copie destinatarios.ejemplo.json y ponga los chats)" % ruta.name)
        return out
    except (OSError, ValueError) as e:
        out["errores"].append("%s no se pudo leer: %s" % (ruta.name, e))
        return out
    for i, p in enumerate(crudo.get("personas") or [], 1):
        nombre = str(p.get("nombre") or "").strip() or "persona %d" % i
        rol = str(p.get("rol") or "").strip()
        chat = str(p.get("telegram") or "").strip()
        if rol not in ROLES:
            out["errores"].append("%s: el rol «%s» no es %s" % (nombre, rol, ", ".join(ROLES)))
            continue
        if not CHAT.match(chat):
            out["errores"].append("%s: el chat de Telegram «%s» no es un número" % (nombre, chat))
            continue
        out["personas"].append({"nombre": nombre, "rol": rol, "telegram": chat, "correo": str(p.get("correo") or "").strip(),
                                "almacenes": _almacenes(p.get("almacenes")), "activo": p.get("activo", True) is not False})
    for c in crudo.get("fallas") or []:
        c = str(c).strip()
        if CHAT.match(c):
            out["fallas"].append(c)
        else:
            out["errores"].append("fallas: el chat «%s» no es un número" % c)
    return out


def para(lista, rol, almacen=None):
    """Las personas activas de ese rol; compras, solo las de ese almacen (o sin almacenes). El 102 cuenta como el 101 (un edificio)."""
    alm = None if almacen in (None, "") else int(almacen)
    edificio = {101, 102} if alm in (101, 102) else ({alm} if alm is not None else None)
    out = []
    for p in lista["personas"]:
        if not p["activo"] or p["rol"] != rol:
            continue
        if rol == "compras" and edificio is not None and p["almacenes"] is not None and not (p["almacenes"] & edificio):
            continue
        out.append(p)
    return out
