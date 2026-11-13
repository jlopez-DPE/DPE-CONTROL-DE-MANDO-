# -*- coding: utf-8 -*-
"""
limpiar_pruebas.py - Borra de la base de desarrollo las pruebas hechas hasta hoy (03/11/2026, plan-pruebas-por-rol.md).

    turnos\\.venv\\Scripts\\python turnos\\limpiar_pruebas.py --ver       cuenta lo que borraría y escribe la lista para el clon
    turnos\\.venv\\Scripts\\python turnos\\limpiar_pruebas.py --borrar    lo borra (con el servicio y el puente parados)

Borra turnos, viajes, recepciones, conteos, diferencias, ajustes, investigaciones, avisos, copias al WMS, la bitácora y las
sesiones. Se quedan los usuarios y sus funciones, los vínculos de Telegram, los códigos de puertas y TV, los parámetros,
bit.version, turnos.meta, turnos.contadores y rec.secuencia_id (los números nuevos no repiten los viejos).

- Con DELETE, nunca TRUNCATE: las columnas IDENTITY (turnos.cambios, copia.cambio) siguen creciendo. Si volvieran a 1, el
  WMS creería ya aplicadas las copias nuevas.
- Todo en una transacción, hijos antes que padres (por las llaves foráneas de la base).
- Antes de borrar escribe <TURNOS_PUENTE_DIR>/limpieza/ids.json: los números de REC, conteos y turnos, para que el clon
  borre solo esas filas (turnosLimpiarPruebasBorrar en WMS - CLON/Turnos_Limpieza.js).
- No corre en producción, ni con el servicio corriendo (el candado de instancia.py).
"""
import json
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import instancia                           # noqa: E402
from base_sql import MARCAS, conectar      # noqa: E402
from config import Config                  # noqa: E402

BORRAR = [
    "{t}.turnos", "{t}.fotos", "{t}.eventos", "{t}.cambios", "{t}.viaje", "{t}.viaje_oc", "{t}.oc_enlace", "{t}.intentos", "{t}.intentos_turno",
    "{t}.aperturas_reales", "{t}.agenda",
    "{r}.recepcion", "{r}.linea", "{r}.linea_oc", "{r}.conteo", "{r}.conteo_linea", "{r}.diferencia", "{r}.ajuste", "{r}.investigacion",
    "{r}.entrega", "{r}.foto", "{r}.documento", "{r}.rec_wms_abierta", "{r}.reapertura", "{r}.linea_version",
    "{a}.evento", "{a}.aviso",
    "{c}.cambio",
    "{b}.movimiento", "{b}.error",
    "{i}.sesion_app", "{i}.sesion_pc", "{i}.codigo_vinculacion", "{i}.enlace_expediente", "{i}.ausencia",
]
# La bitácora es de solo agregar (un INSTEAD OF UPDATE, DELETE): con el visto bueno del 03/11 se apaga solo para su DELETE.
PROTEGIDAS = {"{b}.movimiento": "{b}.tr_movimiento_solo_agregar"}


def _real(tabla, prefijo):
    """'{r}.conteo' -> ('p_rec', 'conteo') con el prefijo de la base."""
    esq, nombre = tabla.split(".")
    return prefijo + MARCAS[esq], nombre


def orden_por_llaves(con, tablas, prefijo):
    """Las tablas con las hijas antes que sus padres (sys.foreign_keys), para borrar sin romper llaves."""
    reales = {_real(t, prefijo): t for t in tablas}
    fks = con.todos("""SELECT SCHEMA_NAME(h.schema_id) AS he, h.name AS hn, SCHEMA_NAME(p.schema_id) AS pe, p.name AS pn
                       FROM sys.foreign_keys f JOIN sys.tables h ON h.object_id = f.parent_object_id
                       JOIN sys.tables p ON p.object_id = f.referenced_object_id""")
    hijas = {k: set() for k in reales}
    for f in fks:
        h, p = (f["he"], f["hn"]), (f["pe"], f["pn"])
        if h in reales and p in reales and h != p:
            hijas[p].add(h)
        elif p in reales and h not in reales:
            raise SystemExit("La tabla %s.%s (que se queda) apunta a %s.%s (que se borra): revise la lista." % (h + p))
    orden, vistos = [], set()

    def visitar(k, camino=()):
        if k in vistos:
            return
        if k in camino:
            raise SystemExit("Llaves en círculo: %s" % " -> ".join(".".join(x) for x in camino + (k,)))
        for h in sorted(hijas[k]):
            visitar(h, camino + (k,))
        vistos.add(k)
        orden.append(k)

    for k in sorted(reales):
        visitar(k)
    return [reales[k] for k in orden]


def ids_para_el_clon(con):
    recs = [r["rec_id"] for r in con.todos("SELECT rec_id FROM {r}.recepcion ORDER BY rec_id")]
    conteos = [r["conteo_id"] for r in con.todos("SELECT conteo_id FROM {r}.conteo ORDER BY conteo_id")]
    turnos = [r["id"] for r in con.todos("SELECT id FROM {t}.turnos ORDER BY id")]
    return {"generado": datetime.now().isoformat(timespec="seconds"), "recs": recs, "conteos": sorted(set(recs) | set(conteos)), "turnos": turnos}


def main():
    borrar = "--borrar" in sys.argv
    if not borrar and "--ver" not in sys.argv:
        raise SystemExit(__doc__)
    cfg = Config()
    if cfg.es_produccion:
        raise SystemExit("Esto es para la base de desarrollo: el servicio está configurado como producción.")
    base = cfg.base
    if base.base.lower() != "recepcion" or base.prefijo:
        raise SystemExit("Se esperaba la base de desarrollo Recepcion sin prefijo; es %s (%s)." % (base.base, base.prefijo or "sin prefijo"))
    if borrar:
        for programa in ("servicio", "puente"):
            c = instancia.tomar(programa, base)
            if c is None:
                raise SystemExit("El %s está corriendo: páralo con Ctrl-C antes de borrar. %s" % (instancia.NOMBRES[programa], instancia.mensaje(programa, base, instancia.quien(programa, base))))
            instancia._vivos.append(c)      # que no arranquen mientras se borra
    with conectar(base) as con:
        tablas = orden_por_llaves(con, BORRAR, base.prefijo or "")
        cuentas = {t: con.escalar("SELECT COUNT(*) FROM " + t) for t in tablas}
        ids = ids_para_el_clon(con)
        if cfg.puente_dir and (ids["recs"] or ids["turnos"]):
            destino = Path(cfg.puente_dir) / "limpieza" / "ids.json"
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(json.dumps(ids, ensure_ascii=False, indent=1), encoding="utf-8")
            print("Lista para el clon: %s (%d REC, %d conteos, %d turnos)" % (destino, len(ids["recs"]), len(ids["conteos"]), len(ids["turnos"])))
        print(("Borrando" if borrar else "Se borrarían") + " %d filas de %d tablas:" % (sum(cuentas.values()), len(tablas)))
        for t in tablas:
            print("  %-26s %6d" % (t, cuentas[t]))
        if not borrar:
            print("Nada borrado (--ver). Con el servicio y el puente parados: --borrar")
            return
        with con.transaccion():
            for t in tablas:
                disparador = PROTEGIDAS.get(t)
                if disparador:                  # 03/11: la bitácora es de solo agregar; se apaga solo para este DELETE, en la misma transacción
                    con.ejecutar("DISABLE TRIGGER %s ON %s" % (disparador, t))
                con.ejecutar("DELETE FROM " + t)
                if disparador:
                    con.ejecutar("ENABLE TRIGGER %s ON %s" % (disparador, t))
        quedan = {t: con.escalar("SELECT COUNT(*) FROM " + t) for t in tablas}
        apagados = con.todos("SELECT name FROM sys.triggers WHERE is_disabled = 1")
    if any(quedan.values()):
        raise SystemExit("Quedaron filas: %s" % {t: n for t, n in quedan.items() if n})
    if apagados:
        raise SystemExit("ATENCIÓN: quedó apagado el disparador %s. Enciéndalo antes de seguir." % ", ".join(a["name"] for a in apagados))
    print("El disparador de la bitácora quedó encendido: sigue siendo de solo agregar.")
    print("Listo: las %d tablas quedaron en cero." % len(tablas))


if __name__ == "__main__":
    main()
