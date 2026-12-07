# -*- coding: utf-8 -*-
"""
armar_datos_m2.py - Los datos reales de la maqueta de M2, bloque 4 (la ventana del caso y las bandejas): datos_m2.js.

Junta, sin tocar el WMS, el SIC ni la base del cierre (solo lee archivos):
  - el último centro_mando.json que publicó el cierre en la primera carpeta de MANDO_SALIDA (la capa de prueba), con lo
    que ya publica la escalera de cada caso (m2_paso, m2_nivel, m2_tiene, m2_vence, m2_marcado, m2_vencio, m2_estado);
  - quién es quién por almacén, del mando_wms.json que dejó el WMS en esa carpeta («Quién responde»: Encargado, nivel 4
    y 5, firma y su alterno, quien registra en el SIC y su alterno). Solo números de usuario;
  - los ajustes y la comparación con el conteo anterior de la maqueta del 03/12 (../rediseno/datos_recepcion.js), para los
    casos de ejemplo en visto bueno, firma y registro: hoy no hay ninguno de verdad.

datos_m2.js trae productos y montos reales: se queda en la PC (.gitignore).

    cierre_semanal\\.venv\\Scripts\\python.exe planificacion\\centro-de-mando\\m2-maqueta\\armar_datos_m2.py
"""
import datetime as dt
import io
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
RAIZ = Path(__file__).resolve().parents[3]
CIERRE = RAIZ / "cierre_semanal"
AQUI = Path(__file__).resolve().parent
RECEPCION = AQUI.parent / "rediseno" / "datos_recepcion.js"
CAMPOS_CASO = ("id", "codigo", "regla", "tipo", "que", "edificio", "almacen", "area", "ref", "producto", "dif", "monto",
               "detectado", "plazo", "vence_en", "vencido", "rezago", "critico", "naturaleza", "en_espera_de", "dueno",
               "seguimiento", "m2_paso", "m2_nivel", "m2_tiene", "m2_vence", "m2_marcado", "m2_vencio", "m2_estado", "m2_texto")
CAMPOS_AJUSTE = ("id", "nombre", "umb", "edificio", "dif", "val", "conto", "reconto", "mismo", "espejo", "repetido")


def proxima_vuelta(revision):
    """La próxima revisión: el inicio de la última vuelta completa + 30 minutos (logs/vueltas.json); si no, revisión + 30."""
    try:
        v = json.loads((CIERRE / "logs" / "vueltas.json").read_text(encoding="utf-8"))
        ini = dt.datetime.strptime(v["completa"]["inicio"][:16], "%Y-%m-%d %H:%M")
    except (OSError, ValueError, KeyError, TypeError):
        ini = dt.datetime.strptime(revision[:16], "%Y-%m-%d %H:%M")
    return (ini + dt.timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M")


def main():
    sys.path.insert(0, str(CIERRE))
    import configuracion as CFG
    CFG.cargar_env(programa="la maqueta de M2")
    import mando as M
    import m2_buzon as MB
    carpetas = M.carpetas()
    if not carpetas:
        sys.exit("No hay MANDO_SALIDA en el .env")
    carpeta = carpetas[0]
    m = json.loads((carpeta / M.ARCHIVO).read_text(encoding="utf-8"))
    cfg, tabla = MB.config_de(carpeta), M.leer_tabla(carpeta)
    quien = {}
    for alm, x in cfg.items():
        inv = (tabla.get("areas") or {}).get((M.sin_tildes("Inventario"), alm)) or {}
        quien[alm] = {"encargado": inv.get("dueno", ""), "nivel4": x.get("Nivel4", ""), "nivel5": x.get("Nivel5", ""),
                      "firma": x.get("FirmaTitular", ""), "firma_alterno": x.get("FirmaAlterno", ""),
                      "firma_desde": float(x.get("FirmaDesde") or 0), "registra": x.get("RegistraSIC", ""),
                      "registra_alterno": x.get("RegistraSICAlterno", "")}
    r = json.loads(RECEPCION.read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    con_comp = [a for a in r["ajustes"] if a["id"] in r["comparacion"]]
    sin_comp = [a for a in r["ajustes"] if a["id"] not in r["comparacion"]]
    m2 = m.get("m2") or {}
    datos = {
        "armado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "revision": m["revision"], "proxima": proxima_vuelta(m["revision"]["hora"]), "rezago_dias": m.get("rezago_dias"),
        "escalera": m2.get("escalera"), "acciones": m2.get("acciones", []), "origen": m2.get("origen", ""),
        "quien": quien,
        "casos": [{k: c.get(k) for k in CAMPOS_CASO} for c in m["casos"]],
        "recepcion": {"armado": r.get("armado"), "firma_rd": r.get("firma_rd"), "usuarios_almacen": r.get("usuarios_almacen", []),
                      "ajustes": [{k: a.get(k) for k in CAMPOS_AJUSTE} for a in con_comp + sin_comp[:6]],
                      "comparacion": {a["id"]: r["comparacion"][a["id"]] for a in con_comp}},
    }
    salida = AQUI / "datos_m2.js"
    io.open(salida, "w", encoding="utf-8").write("window.M2 = " + json.dumps(datos, ensure_ascii=False, default=str) + ";\n")
    e = datos["escalera"] or {}
    print("datos_m2.js: revisión %s · próxima %s · %d casos · por paso %s · %d ajustes de ejemplo (%d con comparación)" % (
        m["revision"]["hora"][11:16], datos["proxima"][11:16], len(datos["casos"]), json.dumps(e.get("por_paso"), ensure_ascii=False),
        len(datos["recepcion"]["ajustes"]), len(con_comp)))


if __name__ == "__main__":
    main()
