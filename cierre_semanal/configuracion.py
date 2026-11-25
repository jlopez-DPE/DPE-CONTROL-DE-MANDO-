# -*- coding: utf-8 -*-
"""
configuracion.py - Ninguna configuracion que falte pasa en silencio (decision del 11/11/2026).

POR QUE

    El 10/11 el cierre paso a su propio entorno (cierre_semanal/.venv) y python-dotenv no estaba en el: base.py se tragaba
    el ImportError, nadie leia el .env y el cierre corria sin claves y sin decirlo (los mensajes «no salian» y el ERP «no
    respondia»). Desde hoy, lo que falta detiene el programa AL ARRANCAR, dice que falta y para que sirve, y termina con
    error (codigo 78).

QUE SE EXIGE

    Siempre (lo hace base.py al importarse, o sea cualquier programa del cierre):
        python-dotenv instalada en el entorno, y el archivo .env de la raiz.
    Por programa (cada main lo pide con exigir()):
        erp        SQL_SERVER, SQL_USER, SQL_PASSWORD            la carga y la vuelta
        avisos     N8N_CIERRE_WEBHOOK, N8N_CIERRE_TOKEN          lo que manda mensajes o PDF (no con --mostrar)
        recepcion  RECEPCION_API_CLAVE                           la R00 de recepcion, el enlace de la ficha y el latido
        auditoria  N8N_AUDITORIA_WEBHOOK, N8N_AUDITORIA_TOKEN    solo con el bot de auditoria prendido (auditoria.bot_activo = 1)
        salud      N8N_SALUD_WEBHOOK, N8N_SALUD_TOKEN            el latido (vigilante_salud.py), salvo --sin-n8n y --mostrar
        mando      MANDO_SALIDA                                  solo con el Centro de mando prendido (mando.publicar = 1)

    Lo que tiene un valor por omision escrito en el codigo y documentado (AUDIT_SERVER, AUDIT_DATABASE, SQL_DRIVER,
    SQL_DATABASE, OPT_DATABASE, WMS_INSTANTANEAS, RECEPCION_SALUD_URL...) no es obligatorio: el valor por omision es el de
    esta PC.

COMO SE USA

    import configuracion as CFG
    CFG.exigir("erp", "avisos", programa="la vuelta del cierre")     termina con 78 y lo dice, si falta algo
    CFG.faltantes("erp", "avisos")                                   [(variable, para que sirve)], sin terminar (la R00)

Sin dependencias: solo la biblioteca estandar. No importa base.py (es base.py quien lo importa).
"""
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
ENV = RAIZ / ".env"
CODIGO = 78                     # el codigo de salida de «falta configuracion» (EX_CONFIG de sysexits.h)
MARCA = "FALTA CONFIGURACIÓN"   # asi empieza lo que se dice: la R00 y el latido lo buscan por esta marca

INSTALAR = r"cierre_semanal\.venv\Scripts\python -m pip install -r cierre_semanal\requirements.txt"

GRUPOS = {
    "erp": (("SQL_SERVER", "el servidor del ERP: sin él la carga no lee nada"),
            ("SQL_USER", "el usuario de solo lectura del ERP"),
            ("SQL_PASSWORD", "la clave del usuario del ERP")),
    "avisos": (("N8N_CIERRE_WEBHOOK", "la dirección del flujo de n8n del cierre: sin ella no sale ningún mensaje ni PDF"),
               ("N8N_CIERRE_TOKEN", "el token que n8n le exige al cierre")),
    "recepcion": (("RECEPCION_API_CLAVE", "la clave para preguntarle al servicio de recepción: sin ella parece apagado"),),
    "auditoria": (("N8N_AUDITORIA_WEBHOOK", "la dirección del flujo del bot de auditoría: está prendido y no tiene por dónde mandar"),
                  ("N8N_AUDITORIA_TOKEN", "el token que n8n le exige al bot de auditoría")),
    "salud": (("N8N_SALUD_WEBHOOK", "la dirección del flujo de salud: sin ella el latido no sale y nadie se entera de una falla"),
              ("N8N_SALUD_TOKEN", "el token que n8n le exige al latido")),
    "mando": (("MANDO_SALIDA", "la carpeta de Drive donde se deja centro_mando.json: está prendido (mando.publicar = 1) y el WMS no recibiría nada"),),
}


class FaltaConfiguracion(SystemExit):
    """Termina el programa con CODIGO. `faltan` es [(que, para que sirve)] y `texto`, lo que se dijo."""

    def __init__(self, faltan, programa):
        self.faltan = list(faltan)
        self.programa = programa
        self.texto = texto(self.faltan, programa)
        super().__init__(CODIGO)


def texto(faltan, programa="el cierre"):
    """Lo que se dice: una linea de titulo y un renglon por cosa que falta. Nunca lleva el valor de nada."""
    lineas = ["%s: %s no arranca. Falta:" % (MARCA, programa)]
    lineas += ["  - %s: %s" % (que, para) for que, para in faltan]
    return "\n".join(lineas)


def corto(faltan):
    """En un renglon, para un registro o para la R00: «SQL_PASSWORD, N8N_CIERRE_TOKEN»."""
    return ", ".join(que for que, _ in faltan)


def morir(faltan, programa="el cierre"):
    """Lo dice por la salida de errores (ciclo.py la guarda en su registro) y termina con CODIGO."""
    e = FaltaConfiguracion(faltan, programa)
    for salida in (sys.stderr, sys.stdout):
        if salida is None:          # pythonw.exe: no hay consola
            continue
        try:
            print(e.texto, file=salida, flush=True)
            break
        except (OSError, ValueError):
            continue
    raise e


def _dotenv():
    from dotenv import load_dotenv
    return load_dotenv


def cargar_env(ruta=None, programa="el cierre", importar=None):
    """
    Lee el .env de la raiz hacia el entorno (lo que ya este en el entorno manda, como siempre). Sin python-dotenv, o sin
    el archivo, el programa termina con error y dice que falta: nunca mas «corre sin claves».
    """
    ruta = Path(ruta or ENV)
    try:
        load_dotenv = (importar or _dotenv)()
    except ImportError:
        morir([("python-dotenv", "la librería que lee el .env no está en este entorno (%s). Instálela: %s" % (sys.prefix, INSTALAR))], programa)
    if not ruta.is_file():
        morir([(ruta.name, "no existe %s: copie .env.ejemplo a .env y complételo (las claves no van en el repositorio)" % ruta)], programa)
    load_dotenv(ruta)
    return ruta


def faltantes(*grupos, entorno=None):
    """[(variable, para que sirve)] de esos grupos que no estan o estan vacias. No termina nada."""
    e = os.environ if entorno is None else entorno
    return [(v, para) for g in grupos for v, para in GRUPOS[g] if not str(e.get(v) or "").strip()]


def exigir(*grupos, programa="el cierre", entorno=None):
    """Si falta alguna variable de esos grupos, lo dice y termina con CODIGO."""
    f = faltantes(*grupos, entorno=entorno)
    if f:
        morir(f, programa)
