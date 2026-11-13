# -*- coding: utf-8 -*-
"""
config.py - La configuracion del servicio de turnos.

Sale de turnos/.env (fuera de git) y de las variables de entorno, que mandan
sobre el archivo. Sin librerias externas: el formato es CLAVE=valor por linea,
con # para comentarios. Lo que no viene toma el valor por omision de abajo.

La clave de la API (TURNOS_API_CLAVE) nunca tiene valor por omision: sin ella
la API rechaza toda llamada.
"""
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from base_sql import BaseSQL   # noqa: E402

POR_OMISION = {
    "TURNOS_HOST": "0.0.0.0",            # 0.0.0.0 = escucha en la red local, para probar desde un celular
    "TURNOS_PUERTO": "8080",
    "TURNOS_BASE_URL": "",               # la direccion que va en el QR, p. ej. http://192.168.4.31:8080
    "TURNOS_DB": str(AQUI / "datos" / "turnos.sqlite"),
    "TURNOS_API_CLAVE": "",
    "TURNOS_PUERTAS": "101,202,203",     # una puerta por almacen (ajuste D2 del 13/10)
    "TURNOS_LIM_ENVIOS_MIN": "6",        # envios por IP y minuto
    "TURNOS_LIM_ENVIOS_HORA": "30",      # envios por IP y hora
    "TURNOS_LIM_FORM_MIN": "60",         # aperturas del formulario por IP y minuto
    "TURNOS_LIM_CLAVE_MIN": "10",        # claves erradas por IP y minuto
    "TURNOS_FOTOS_MAX": "0",             # 0 = sin tope de cantidad (14/10/2026)
    "TURNOS_FOTO_MAX_MB": "5",           # por foto (el teléfono las achica antes: 150-400 KB; 15/10: 5 MB para los originales)
    "TURNOS_ENVIO_MAX_MB": "25",         # tope técnico del envío entero, contra abusos (15/10: 25 MB)
    "TURNOS_RETENER_DIAS": "30",         # dias que se guardan las fotos despues de entregadas al WMS
    "TURNOS_PROXY": "0",                 # 1 = detras de un proxy: la IP sale de X-Forwarded-For
    "TURNOS_PUENTE_DIR": "",             # carpeta sincronizada del puente DRIVE (solo pruebas)
    "TURNOS_PUENTE_SEGUNDOS": "20",
    # Corte 1.1 (15/10/2026)
    "TURNOS_SECRETO": "",                # firma la cookie del turno del chofer; la crea preparar.py y nunca se muestra
    "TURNOS_PARAMETROS_DIR": "",         # carpeta de almacenes.json, duraciones.json y llegadas.json (turnos/parametros)
    "TURNOS_LIM_EMPRESAS_MIN": "20",     # busquedas de empresa por IP y minuto
    "TURNOS_LIM_MITURNO_MIN": "30",      # consultas de «mi turno» por IP y minuto (la pagina pregunta cada 45 s)
    # Corte 2 (16/10/2026): la base del servicio es SQL Server. TURNOS_DB queda solo como origen de migrar_sqlite.py.
    "TURNOS_SQL_SERVER": r"localhost\SQLEXPRESS",
    "TURNOS_SQL_BASE": "Recepcion",
    "TURNOS_SQL_DRIVER": "ODBC Driver 17 for SQL Server",
    "TURNOS_SQL_PREFIJO": "",             # prefijo de esquema: vacio en la base real, p_<banco>_ en Recepcion_pruebas
    "TURNOS_SQL_USUARIO": "",             # vacio = autenticacion de Windows
    "TURNOS_SQL_CLAVE": "",
    "TURNOS_RESPALDO_DIR": r"C:\ProgramData\Recepcion\respaldos",   # la escribe SQL Server y la lee el servicio (medido 16/10)
    "TURNOS_RESPALDO_CONSERVAR": "7",
    "TURNOS_RESPALDO_COPIA_DIR": "",      # etapa 5 (E6, D7): copia de cada respaldo fuera de esta PC (G:\Mi unidad\Recepcion\respaldos); vacio = sin copia
    "TURNOS_RESPALDO_COPIA_EN_SESION": "0",   # 10/11/2026: 1 = la copia la hace copia_respaldo.py en la sesion (sin sesion no hay G:); lo pone programar_servicio.ps1
    "TURNOS_AUD_CLAVE": "",               # etapa 5 (E6, D6): la clave del login aud_lector (SELECT solo sobre las vistas aud); la crea preparar.py, nunca se muestra
    # Corte 2, F1 (19/10/2026): Telegram, salida de avisos, mini app.
    "TURNOS_BOT_TOKEN": "",               # el del bot de prueba (BotFather); nunca se registra
    "TURNOS_BOT_USERNAME": "",            # para los enlaces t.me/<bot>?start=v_<codigo>
    "TURNOS_TELEGRAM_MODO": "polling",    # polling (desarrollo) | webhook (produccion) | apagado
    "TURNOS_TELEGRAM_WEBHOOK_SECRETO": "",  # el secreto de la ruta /api/v1/telegram/<secreto> (produccion)
    "TURNOS_SALIDA": "telegram",          # telegram (directo, desarrollo) | n8n (produccion: solo entrega)
    "TURNOS_N8N_WEBHOOK": "",
    "TURNOS_N8N_TOKEN": "",
    "TURNOS_SALIDA_DIR": str(AQUI / "datos" / "salida"),   # correos y resumen diario en desarrollo
    "TURNOS_DEV_USUARIO": "",             # UsuarioID que abre sesion en /app/dev, solo desde 127.0.0.1
    "TURNOS_DEV_TODAS_FUNCIONES": "",     # 28/10: UsuarioID que, SOLO en desarrollo, tiene todos los roles y funciones y recibe todos los avisos
    "TURNOS_ROL_PRUEBA": "",              # 03/11: el archivo del rol de prueba (rol_prueba.py); vacío = turnos/datos/rol_de_prueba.json con el .env real, ninguno en los bancos
    "TURNOS_ENTORNO": "",                 # produccion: el servicio rechaza los ajustes de desarrollo (tambien si TURNOS_BASE_URL es https)
    "TURNOS_DESPACHO_SEGUNDOS": "5",
}


def leer_env(ruta):
    """CLAVE=valor por linea. Ignora vacias y comentarios; quita comillas alrededor."""
    valores = {}
    ruta = Path(ruta)
    if not ruta.exists():
        return valores
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        valores[clave.strip()] = valor
    return valores


class Config:
    """Los valores ya convertidos. `extra` permite pisar cualquiera (pruebas)."""

    def __init__(self, ruta_env=AQUI / ".env", extra=None, usar_entorno=True):
        crudo = dict(POR_OMISION)
        crudo.update(leer_env(ruta_env))
        if usar_entorno:
            crudo.update({k: v for k, v in os.environ.items() if k in POR_OMISION})
        crudo.update(extra or {})
        self.crudo = crudo
        self.ruta_env = Path(ruta_env)
        self.hay_env = self.ruta_env.is_file()       # 11/11/2026: sin el archivo, correr.py y puente.py no arrancan (faltantes)
        self.host = crudo["TURNOS_HOST"]
        self.puerto = int(crudo["TURNOS_PUERTO"])
        self.base_url = crudo["TURNOS_BASE_URL"].rstrip("/")
        self.db = crudo["TURNOS_DB"]
        self.api_clave = crudo["TURNOS_API_CLAVE"]
        self.puertas = [p.strip() for p in crudo["TURNOS_PUERTAS"].split(",") if p.strip()]
        self.lim_envios_min = int(crudo["TURNOS_LIM_ENVIOS_MIN"])
        self.lim_envios_hora = int(crudo["TURNOS_LIM_ENVIOS_HORA"])
        self.lim_form_min = int(crudo["TURNOS_LIM_FORM_MIN"])
        self.lim_clave_min = int(crudo["TURNOS_LIM_CLAVE_MIN"])
        self.fotos_max = int(crudo["TURNOS_FOTOS_MAX"])
        self.foto_max_bytes = int(float(crudo["TURNOS_FOTO_MAX_MB"]) * 1024 * 1024)
        self.envio_max_bytes = int(float(crudo["TURNOS_ENVIO_MAX_MB"]) * 1024 * 1024)
        self.retener_dias = int(crudo["TURNOS_RETENER_DIAS"])
        self.proxy = crudo["TURNOS_PROXY"] == "1"
        self.puente_dir = crudo["TURNOS_PUENTE_DIR"]
        self.puente_segundos = int(crudo["TURNOS_PUENTE_SEGUNDOS"])
        self.secreto = crudo["TURNOS_SECRETO"]
        self.base = BaseSQL(servidor=crudo["TURNOS_SQL_SERVER"], base=crudo["TURNOS_SQL_BASE"], driver=crudo["TURNOS_SQL_DRIVER"],
                            prefijo=crudo["TURNOS_SQL_PREFIJO"], usuario=crudo["TURNOS_SQL_USUARIO"], clave=crudo["TURNOS_SQL_CLAVE"])
        self.parametros_dir = crudo["TURNOS_PARAMETROS_DIR"]
        self.respaldo_dir = crudo["TURNOS_RESPALDO_DIR"]
        self.respaldo_conservar = int(crudo["TURNOS_RESPALDO_CONSERVAR"])
        self.respaldo_copia_dir = crudo["TURNOS_RESPALDO_COPIA_DIR"].strip()
        self.respaldo_copia_en_sesion = str(crudo["TURNOS_RESPALDO_COPIA_EN_SESION"]).strip().lower() in ("1", "true", "si", "sí")
        self.aud_clave = crudo["TURNOS_AUD_CLAVE"]
        self.bot_token = crudo["TURNOS_BOT_TOKEN"]
        self.bot_username = crudo["TURNOS_BOT_USERNAME"].lstrip("@")
        self.telegram_modo = crudo["TURNOS_TELEGRAM_MODO"].strip().lower() or "polling"
        self.telegram_webhook_secreto = crudo["TURNOS_TELEGRAM_WEBHOOK_SECRETO"]
        self.salida = crudo["TURNOS_SALIDA"].strip().lower() or "telegram"
        self.n8n_webhook = crudo["TURNOS_N8N_WEBHOOK"]
        self.n8n_token = crudo["TURNOS_N8N_TOKEN"]
        self.salida_dir = crudo["TURNOS_SALIDA_DIR"]
        self.dev_usuario = crudo["TURNOS_DEV_USUARIO"].strip()
        self.dev_todas = crudo["TURNOS_DEV_TODAS_FUNCIONES"].strip()
        self.rol_prueba = crudo["TURNOS_ROL_PRUEBA"].strip() or (str(AQUI / "datos" / "rol_de_prueba.json") if Path(ruta_env) == AQUI / ".env" else "")
        self.entorno = crudo["TURNOS_ENTORNO"].strip().lower()
        self.despacho_segundos = int(crudo["TURNOS_DESPACHO_SEGUNDOS"])
        self.lim_empresas_min = int(crudo["TURNOS_LIM_EMPRESAS_MIN"])
        self.lim_miturno_min = int(crudo["TURNOS_LIM_MITURNO_MIN"])

    @property
    def es_produccion(self):
        """Producción: TURNOS_ENTORNO=produccion o la dirección pública con https. Ahí no valen los ajustes de desarrollo."""
        return self.entorno == "produccion" or self.base_url.lower().startswith("https://")


# ── Ninguna configuracion que falte pasa en silencio (decision del 11/11/2026) ──
# Antes, sin turnos/.env todo tomaba su valor por omision sin decirlo, y sin TURNOS_API_CLAVE, TURNOS_SECRETO o
# TURNOS_BOT_TOKEN el servicio arrancaba con un «AVISO» que nadie lee cuando corre sin ventana. Ahora correr.py y puente.py
# no arrancan: dicen que falta y para que sirve, y terminan con el codigo 78. Los bancos arman su Config con `extra` y no
# pasan por aqui.
CODIGO_SIN_CONFIGURACION = 78           # EX_CONFIG de sysexits.h; el vigia lo anota como «falta configuracion»
MARCA = "FALTA CONFIGURACIÓN"

OBLIGATORIAS = (
    ("TURNOS_API_CLAVE", "la clave de la API: sin ella el WMS, el puente y el cierre no pueden leer nada (la crea turnos\\preparar.py)"),
    ("TURNOS_SECRETO", "firma la cookie del turno del chofer: sin él cambia en cada arranque y los choferes pierden su turno (lo crea turnos\\preparar.py)"),
    ("TURNOS_BASE_URL", "la dirección del servicio que va en los QR y en los enlaces de los mensajes (turnos\\preparar.py --actualizar-ip)"),
)


class FaltaConfiguracion(SystemExit):
    """Termina el programa con el codigo 78. `faltan` es [(que, para que sirve)] y `texto`, lo que se dijo."""

    def __init__(self, faltan, programa):
        self.faltan = list(faltan)
        self.programa = programa
        self.texto = texto_faltantes(self.faltan, programa)
        super().__init__(CODIGO_SIN_CONFIGURACION)


def texto_faltantes(faltan, programa):
    """Una linea de titulo y un renglon por cosa que falta. Nunca lleva el valor de nada."""
    return "\n".join(["%s: %s no arranca. Falta:" % (MARCA, programa)] + ["  - %s: %s" % (que, para) for que, para in faltan])


def faltantes(cfg, programa="servicio", sic=()):
    """
    Lo obligatorio que falta para arrancar DE VERDAD: [(que, para que sirve)]. Funcion pura sobre cfg.
    programa: «servicio» (correr.py), «puente» (puente.py) o «respaldo» (respaldo.py y copia_respaldo.py: solo el archivo).
    sic: lo que le falta al lector del SIC (SIC.faltan_env()); solo cuenta para el servicio.
    """
    if not cfg.hay_env:
        return [(cfg.ruta_env.name, "no existe %s: copie turnos\\.env.ejemplo a turnos\\.env y corra turnos\\preparar.py, que crea las claves" % cfg.ruta_env)]
    vacia = lambda k: not str(cfg.crudo.get(k) or "").strip()      # noqa: E731
    out = []
    if programa == "respaldo":
        return out
    if programa == "puente":
        if vacia("TURNOS_PUENTE_DIR"):
            out.append(("TURNOS_PUENTE_DIR", "la carpeta sincronizada por Drive por donde el puente habla con el WMS"))
        return out
    out += [(k, para) for k, para in OBLIGATORIAS if vacia(k)]
    modo = cfg.telegram_modo
    if modo not in ("polling", "webhook", "apagado"):
        out.append(("TURNOS_TELEGRAM_MODO", "vale «%s» y solo puede ser polling, webhook o apagado" % modo))
    elif modo != "apagado":
        if vacia("TURNOS_BOT_TOKEN"):
            out.append(("TURNOS_BOT_TOKEN", "el token del bot: sin él el bot no escucha y los avisos por Telegram se quedan pendientes "
                                            "(para trabajar sin Telegram a propósito: TURNOS_TELEGRAM_MODO=apagado)"))
        if vacia("TURNOS_BOT_USERNAME"):
            out.append(("TURNOS_BOT_USERNAME", "el nombre del bot, para los enlaces t.me/<bot> de la mini app y de los QR"))
        if modo == "webhook" and vacia("TURNOS_TELEGRAM_WEBHOOK_SECRETO"):
            out.append(("TURNOS_TELEGRAM_WEBHOOK_SECRETO", "el secreto de la ruta por donde Telegram entrega los mensajes (modo webhook)"))
    if cfg.salida not in ("telegram", "n8n"):
        out.append(("TURNOS_SALIDA", "vale «%s» y solo puede ser telegram o n8n" % cfg.salida))
    elif cfg.salida == "n8n":
        if vacia("TURNOS_N8N_WEBHOOK"):
            out.append(("TURNOS_N8N_WEBHOOK", "la dirección del flujo de n8n que entrega los avisos (TURNOS_SALIDA=n8n)"))
        if vacia("TURNOS_N8N_TOKEN"):
            out.append(("TURNOS_N8N_TOKEN", "el token que n8n le exige al servicio (TURNOS_SALIDA=n8n)"))
    return out + list(sic or ())


def exigir(cfg, programa="servicio", sic=(), archivos=(), nombre=None):
    """Si falta algo, lo dice por la salida de errores (el vigia la guarda en el registro del programa) y termina con 78."""
    faltan = faltantes(cfg, programa, sic) + list(archivos or ())
    if not faltan:
        return
    e = FaltaConfiguracion(faltan, nombre or {"servicio": "el servicio de recepción", "puente": "el puente", "respaldo": "el respaldo"}.get(programa, programa))
    for salida in (sys.stderr, sys.stdout):
        if salida is None:
            continue
        try:
            print(e.texto, file=salida, flush=True)
            break
        except (OSError, ValueError):
            continue
    raise e
