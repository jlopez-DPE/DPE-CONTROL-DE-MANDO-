# -*- coding: utf-8 -*-
"""
preparar.py - Deja listo turnos/.env la primera vez.

    turnos\\.venv\\Scripts\\python turnos\\preparar.py

- Si turnos/.env no existe, lo crea con una TURNOS_API_CLAVE aleatoria (48
  caracteres) y TURNOS_BASE_URL con la IP de esta PC en la red local.
- Si ya existe y le falta la clave (o el secreto de la cookie, TURNOS_SECRETO),
  solo agrega lo que falta.
- NUNCA muestra la clave: hay que abrir turnos/.env para copiarla a la
  propiedad TURNOS_API_CLAVE del WMS.
- Con --actualizar-ip, si la IP de la PC cambió (el router da otra por DHCP),
  corrige TURNOS_BASE_URL. Después hay que correr qr.py: el QR viejo apunta a
  la dirección anterior.
"""
import secrets
import socket
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from config import Config, leer_env   # noqa: E402

ENV = AQUI / ".env"


def ip_local():
    """La IP de la red local. No manda nada: un socket UDP solo elige la interfaz de salida."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    actual = leer_env(ENV)
    lineas = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else [
        "# Servicio de turnos. Este archivo NO va a git (.gitignore: .env).",
        "# Las variables posibles y su valor por omision estan en turnos/config.py.",
    ]
    cambios = []
    if not actual.get("TURNOS_API_CLAVE"):
        lineas.append("TURNOS_API_CLAVE=" + secrets.token_urlsafe(36))
        cambios.append("TURNOS_API_CLAVE (nueva, aleatoria; no se muestra)")
    if not actual.get("TURNOS_SECRETO"):
        # Firma la cookie del turno del chofer (corte 1.1). Distinta de la clave de la API.
        lineas.append("TURNOS_SECRETO=" + secrets.token_urlsafe(36))
        cambios.append("TURNOS_SECRETO (nuevo, aleatorio; no se muestra)")
    if not actual.get("TURNOS_AUD_CLAVE"):
        # Etapa 5 (E6, D6): la clave del login aud_lector (SELECT solo sobre las vistas aud); preparar_base.py crea el login con ella.
        lineas.append("TURNOS_AUD_CLAVE=" + secrets.token_urlsafe(24))
        cambios.append("TURNOS_AUD_CLAVE (nueva, aleatoria; no se muestra)")
    if not actual.get("TURNOS_RESPALDO_COPIA_DIR"):
        # Etapa 5 (E6, D7): la copia de cada respaldo fuera de esta PC (Google Drive para escritorio); la carpeta se crea sola.
        lineas.append(r"TURNOS_RESPALDO_COPIA_DIR=G:\Mi unidad\Recepcion\respaldos")
        cambios.append(r"TURNOS_RESPALDO_COPIA_DIR=G:\Mi unidad\Recepcion\respaldos")
    url = "http://%s:%d" % (ip_local(), Config(ruta_env=ENV, usar_entorno=False).puerto)
    if not actual.get("TURNOS_BASE_URL"):
        lineas.append("TURNOS_BASE_URL=" + url)
        cambios.append("TURNOS_BASE_URL=" + url)
    elif "--actualizar-ip" in sys.argv and actual["TURNOS_BASE_URL"].rstrip("/") != url:
        # El router le cambió la IP a la PC (DHCP): los QR viejos apuntan a otra dirección.
        lineas = [("TURNOS_BASE_URL=" + url) if l.startswith("TURNOS_BASE_URL=") else l for l in lineas]
        cambios.append("TURNOS_BASE_URL=" + url + " (antes " + actual["TURNOS_BASE_URL"] + "; vuelva a correr qr.py)")
    if cambios:
        ENV.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print("turnos/.env: " + ("; ".join(cambios) if cambios else "ya estaba completo, sin cambios"))


if __name__ == "__main__":
    main()
