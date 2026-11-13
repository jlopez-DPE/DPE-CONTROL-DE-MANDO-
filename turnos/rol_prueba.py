# -*- coding: utf-8 -*-
"""
rol_prueba.py - El rol de prueba del usuario de desarrollo (03/11/2026, plan-pruebas-por-rol.md).

Para probar rol por rol con un solo Telegram: el usuario de desarrollo (TURNOS_DEV_TODAS_FUNCIONES o TURNOS_DEV_USUARIO)
toma UN rol a la vez, y la mini app y el bot lo ven así: sus pantallas, sus permisos y sus avisos. El rol vive en
turnos/datos/rol_de_prueba.json, que el servicio y el puente releen en cada consulta (se cambia sin reiniciar). La copia de
WMS_Usuarios no se toca: el puente la reescribe cada vuelta; lo que cambia es cómo se arma el perfil. En producción no se lee.

    turnos\\.venv\\Scripts\\python turnos\\probar_rol.py compras      (la orden; probar_rol.py sin nada dice cuál hay)
"""
import json
import os
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ARCHIVO = AQUI / "datos" / "rol_de_prueba.json"

# Cada rol de prueba: el rol del WMS que toma, sus almacenes (None = los suyos) y sus funciones {funcion: almacenes}.
ROLES = {
    "encargado":    {"rol": "ALMACEN", "almacenes": "101", "funciones": {"encargado": "101"},
                     "texto": "Operativo del 101, encargado: atiende, cuenta, confirma la llegada, «¿Ya salió?» y cierra el día"},
    "equipo":       {"rol": "ALMACEN", "almacenes": "101", "funciones": {},
                     "texto": "Operativo del 101, del equipo: atiende y cuenta; no confirma la llegada ni cierra el día"},
    "compras":      {"rol": "COMPRAS", "almacenes": None, "funciones": {"compras": ""},
                     "texto": "Compras: anuncios de etapa con excepciones, «No esperado» con Autorizar y Rechazar, la oficina"},
    "contabilidad": {"rol": "FINANZAS", "almacenes": None, "funciones": {"contabilidad": ""},
                     "texto": "Contabilidad: solo anuncios y correos; la oficina sin tareas"},
    "gerencial":    {"rol": "GERENCIA", "almacenes": None, "funciones": {},
                     "texto": "Gerencial: nada por el bot de recepción; el expediente"},
    "auditor":      {"rol": "", "almacenes": None, "funciones": {"auditor": ""},
                     "texto": "Auditor: «(auditoría)» decidir la diferencia, investigaciones, el expediente"},
    "admin":        {"rol": "ADMIN", "almacenes": None, "funciones": {"auditor": ""},
                     "texto": "Admin: vínculos y funciones; en el bot, solo lo de la transición con «(auditoría)»"},
}
_cache = {"clave": None, "valor": None}


def leer(archivo=ARCHIVO):
    """{usuario, rol, desde} o None. Se relee solo si el archivo cambió."""
    archivo = Path(archivo)
    try:
        st = archivo.stat()
    except OSError:
        return None
    clave = (str(archivo), st.st_mtime_ns, st.st_size)
    if _cache["clave"] != clave:
        try:
            v = json.loads(archivo.read_text(encoding="utf-8"))
            v = v if isinstance(v, dict) and v.get("rol") in ROLES and v.get("usuario") else None
        except (OSError, ValueError):
            v = None
        _cache.update(clave=clave, valor=v)
    return _cache["valor"]


def poner(rol, usuario, archivo=ARCHIVO):
    """Pone el rol (o lo quita con 'todo'). Devuelve lo que quedó, o None."""
    archivo = Path(archivo)
    if rol == "todo":
        try:
            archivo.unlink()
        except FileNotFoundError:
            pass
        return None
    if rol not in ROLES:
        raise ValueError("Rol desconocido: %s. Los roles: %s, todo." % (rol, ", ".join(ROLES)))
    archivo.parent.mkdir(parents=True, exist_ok=True)
    v = {"usuario": str(usuario), "rol": rol, "desde": datetime.now().isoformat(timespec="seconds")}
    tmp = archivo.with_suffix(".tmp")
    tmp.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, archivo)
    return v


def aplicar(usuario, funciones, archivo, permitidos):
    """
    El usuario y sus funciones como los vería el rol de prueba, si el archivo le pone uno y ese usuario está permitido
    (el de desarrollo). Si no, los mismos. Devuelve (usuario, funciones, con_rol).
    """
    v = leer(archivo) if archivo else None
    if not v or str(usuario.get("usuario_id")) != str(v["usuario"]) or str(v["usuario"]) not in permitidos:
        return usuario, funciones, False
    r = ROLES[v["rol"]]
    u = dict(usuario, rol=r["rol"])
    if r["almacenes"] is not None:
        u["almacenes"] = r["almacenes"]
    fs = [{"usuario_id": u["usuario_id"], "funcion": f, "almacenes": a, "activa": True} for f, a in r["funciones"].items()]
    return u, fs, True
