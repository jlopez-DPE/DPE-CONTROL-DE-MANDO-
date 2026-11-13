# -*- coding: utf-8 -*-
"""
copia_respaldo.py - La copia de los respaldos fuera de esta PC, desde la sesión del usuario (10/11/2026).

Cuando el servicio corre sin sesión (la tarea S4U del vigía), Google Drive para escritorio no le monta la unidad G: y la copia
del respaldo fallaría. Entonces el servicio solo respalda (TURNOS_RESPALDO_COPIA_EN_SESION=1 en turnos/.env) y esta tarea chica,
que corre en la sesión (al iniciarla y cada hora: «Recepcion - copia del respaldo», de programar_servicio.ps1), copia a
TURNOS_RESPALDO_COPIA_DIR los .bak que falten, y conserva los últimos 30 (respaldo.copiar). Desde el 11/11/2026 la copia va
comprimida (<nombre>.bak.zip): «falta» el respaldo cuyo .zip no está o no trae el .bak entero; el .bak suelto de antes, si
está, lo reemplaza la comprimida.

El resultado queda donde siempre: turnos.meta (respaldo_copia_ultimo, respaldo_copia_destino, respaldo_copia_error), así que
/salud, aud.salud y el aviso de la cola del WMS lo ven igual que antes; un fallo queda además en bit.error.

También copia los respaldos de la base del cierre (AuditoriaCierre_aaaammdd_HHMMSS.bak, cierre_semanal/respaldo_cierre.py), que
quedan en la misma carpeta: solo los que tienen fecha (AuditoriaCierre_para_pruebas.bak es de paso). Su resultado va en
turnos.meta como respaldo_copia_auditoriacierre_ultimo y _error. TURNOS_RESPALDO_COPIA_OTRAS cambia la lista (vacío = ninguna).

    turnos\\.venv\\Scripts\\python turnos\\copia_respaldo.py
"""
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import respaldo as RS                 # noqa: E402
from base_sql import conectar         # noqa: E402


def con_fecha(base, carpeta):
    """Los .bak de esa base con fecha (<base>_aaaammdd_HHMMSS.bak), del más nuevo al más viejo."""
    patron = re.compile(r"^%s_\d{8}_\d{6}\.bak$" % re.escape(base.base), re.I)
    return [p for p in RS.archivos(base, carpeta) if patron.match(p.name)]


def faltan(base, carpeta, copia_dir):
    """Los .bak locales de esa base cuya copia comprimida no está afuera (o está cortada), del más viejo al más nuevo."""
    destino = Path(copia_dir)
    return [p for p in reversed(con_fecha(base, carpeta)) if not RS.copia_buena(destino / (p.name + RS.SUFIJO_COPIA), p)]


def copiar_pendientes(base, carpeta, copia_dir, conservar=RS.COPIA_CONSERVAR, ahora=None, meta_base=None):
    """
    Copia lo que falta y lo anota en meta. Devuelve {ok, copiados: [nombres], error}. Nunca lanza.
    Sin carpeta de copia no hace nada (ok, nada copiado).
    """
    ahora = ahora or datetime.now(RS.TZ)
    r = {"ok": True, "copiados": [], "error": ""}
    if not copia_dir:
        return r
    if not Path(copia_dir).drive or Path(Path(copia_dir).drive + "\\").exists():
        try:
            pendientes = faltan(base, carpeta, copia_dir)
        except OSError as e:
            pendientes, r["ok"], r["error"] = [], False, "%s: %s" % (type(e).__name__, e)
    else:
        pendientes, r["ok"], r["error"] = [], False, "no está la unidad %s (¿Google Drive para escritorio no corre en esta sesión?)" % Path(copia_dir).drive
    ultimo_destino = None
    for p in pendientes:
        c = RS.copiar(base, p, copia_dir, conservar)
        if not c["ok"]:
            r["ok"], r["error"] = False, c["error"]
            break
        r["copiados"].append(p.name)
        ultimo_destino = c["destino"]
        if c["error"]:
            r["error"] = c["error"]
    # meta_base: la base del servicio, donde se anota, cuando se copian los respaldos de otra (la del cierre)
    prefijo = "respaldo_copia" if meta_base is None else "respaldo_copia_%s" % base.base.lower()
    try:
        with conectar(meta_base or base) as con:
            if r["ok"]:
                RS._meta_poner(con, prefijo + "_ultimo", ahora.isoformat(timespec="seconds"))
                if ultimo_destino:
                    RS._meta_poner(con, prefijo + "_destino", ultimo_destino)
            RS._meta_poner(con, prefijo + "_error", "" if r["ok"] else r["error"])
            if not r["ok"]:
                con.ejecutar("INSERT INTO {b}.error (ts, donde, detalle) VALUES (?, ?, ?)",
                             (ahora.isoformat(timespec="seconds"), "respaldo copia (sesión)" + ("" if meta_base is None else " " + base.base), r["error"][:4000]))
    except Exception as e:   # noqa: BLE001
        r["ok"], r["error"] = False, (r["error"] + " | no se pudo anotar en meta: %s" % e)[:400]
    return r


def main():
    sys.stdout.reconfigure(errors="replace")
    from config import Config
    cfg = Config()
    from config import exigir
    exigir(cfg, "respaldo")       # 11/11/2026: sin turnos/.env no hay carpeta de copia, y antes eso pasaba por «nada que copiar»
    if not cfg.respaldo_copia_dir:
        print("sin TURNOS_RESPALDO_COPIA_DIR en turnos/.env: no hay copia que hacer")
        return 0
    ok = True
    otras = [x.strip() for x in os.getenv("TURNOS_RESPALDO_COPIA_OTRAS", "AuditoriaCierre").split(",") if x.strip()]
    for base, meta in [(cfg.base, None)] + [(SimpleNamespace(base=n), cfg.base) for n in otras]:
        r = copiar_pendientes(base, cfg.respaldo_dir, cfg.respaldo_copia_dir, meta_base=meta)
        print("copia del respaldo de %s: %s%s" % (base.base, ("%d copiado(s): %s" % (len(r["copiados"]), ", ".join(r["copiados"]))) if r["copiados"] else "nada que copiar",
                                                  ("; ERROR: " + r["error"]) if r["error"] else ""))
        ok = ok and r["ok"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
