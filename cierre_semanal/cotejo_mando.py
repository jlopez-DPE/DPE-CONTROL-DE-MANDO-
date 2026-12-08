# -*- coding: utf-8 -*-
"""
cotejo_mando.py - Las cifras de cada portada del Centro de mando contra el cierre de la misma hora (M1, 25/11/2026).

QUE COMPARA

    «En la portada»   lo que arma el servidor del WMS (Controller_Mando.js) con el archivo que dejo el cierre. Sale de
                      pruebas_wms/manual/mando_local.js --cifras <ruta.json>: son cuentas y sumas, sin casos ni productos.
    «En el cierre»    tres fuentes, segun la cifra:
                        base     una cuenta directa sobre aud.vw_caso, hecha aqui, sin pasar por mando.py
                        archivo  centro_mando.json contado caso por caso aqui en Python (lo que no es una cuenta simple
                                 en la base: «vence hoy», el movimiento de los ultimos dias, las celdas de Repartir)
                        linea    mando_linea_base.json (los indicadores de conteo, fijos hasta M4)

    Solo vale si las dos cosas son de la misma revision: si el archivo es de otra ejecucion que la ultima de la base, no
    compara y lo dice.

COMO SE USA (solo lee; no escribe en la base)

    node pruebas_wms/manual/mando_local.js --cifras cifras.json
    python cotejo_mando.py --cifras cifras.json [--md tabla.md]

Termina con 1 si alguna cifra no cuadra.
"""
import argparse
import json
import sys
from pathlib import Path

import mando as M

EDIFICIOS = [e[0] for e in M.EDIFICIOS]
NOMBRE = {e[0]: e[1] for e in M.EDIFICIOS}


def _en(lista):
    """«c.caso IN (?, ?...)» y sus valores; sin casos, una condicion que nunca se cumple."""
    return ("c.caso IN (%s)" % ",".join("?" * len(lista)), list(lista)) if lista else ("1 = 0", [])


def de_la_base(cur, p, politica=None):
    """
    {edificio: {indicador: valor}} contado directo en aud.vw_caso. Los edificios: 101 y 102 juntos, 202, 203 y «sin».
    p["fecha_arranque"]: la fecha con que se armo el archivo (desde la pieza 4.5, la de la capa de esa carpeta).
    politica (pieza 4.5): {caso: {opcion, vencido}} de las decisiones de politica de esa capa (politica_de). «b» cuenta como
    vivo, sin rezago y con su propio vencido (7 dias desde la decision); «c» ya no cuenta en nada.
    """
    politica = politica or {}
    b, ab = _en(sorted(k for k, x in politica.items() if x["opcion"] == "b"))
    c_, ac = _en(sorted(k for k, x in politica.items() if x["opcion"] == "c"))
    bv, abv = _en(sorted(k for k, x in politica.items() if x["opcion"] == "b" and x.get("vencido")))
    plazo, rezago_h = p["plazo_dias"] * 24.0, p["rezago_dias"] * 24.0
    if p["fecha_arranque"]:
        es_rezago, args_rezago = "CAST(c.detectado_ts AS date) < ?", [p["fecha_arranque"]]
    else:
        es_rezago, args_rezago = "c.horas_habiles >= ?", [rezago_h]
    es_rezago, args_rezago = "(" + es_rezago + " AND NOT " + b + ")", args_rezago + ab
    vence, args_vence = "((NOT " + b + " AND c.horas_habiles >= ?) OR " + bv + ")", ab + [plazo] + abv
    vivo, av = "(c.aislado_por IS NULL OR " + b + ")", ab
    espera, ae = "(c.aislado_por IS NOT NULL AND NOT " + b + " AND NOT " + c_ + ")", ab + ac
    columnas = [
        ("abiertos", vivo, av),
        ("vencidos", vivo + " AND " + vence, av + args_vence),
        ("criticos_vencidos", vivo + " AND " + vence + " AND RTRIM(c.severidad) = 'B' AND NOT (" + es_rezago + ")", av + args_vence + args_rezago),
        ("rezago_criticos", vivo + " AND RTRIM(c.severidad) = 'B' AND " + es_rezago, av + args_rezago),
        ("rezago", vivo + " AND " + es_rezago, av + args_rezago),
        ("del_dia", vivo + " AND NOT (" + es_rezago + ")", av + args_rezago),
        ("vencidos_dia", vivo + " AND NOT (" + es_rezago + ") AND " + vence, av + args_rezago + args_vence),
        ("perdida_casos", vivo + " AND c.naturaleza = 'perdida'", av),
        ("por_cerrar_casos", vivo + " AND c.naturaleza = 'vigilar'", av),
        ("espera_casos", espera, ae),
        ("rezago_perdida_casos", vivo + " AND c.naturaleza = 'perdida' AND " + es_rezago, av + args_rezago),
        ("rezago_por_cerrar_casos", vivo + " AND c.naturaleza = 'vigilar' AND " + es_rezago, av + args_rezago),
    ]
    sumas = [("perdida_rd", vivo + " AND c.naturaleza = 'perdida'", av), ("por_cerrar_rd", vivo + " AND c.naturaleza = 'vigilar'", av),
             ("espera_rd", espera, ae),
             ("rezago_perdida_rd", vivo + " AND c.naturaleza = 'perdida' AND " + es_rezago, av + args_rezago),        # 02/12/2026: el rezago
             ("rezago_por_cerrar_rd", vivo + " AND c.naturaleza = 'vigilar' AND " + es_rezago, av + args_rezago)]     # con su dinero
    edificio = "CASE WHEN c.almacen_id IN (101, 102) THEN '101' WHEN c.almacen_id = 202 THEN '202' WHEN c.almacen_id = 203 THEN '203' ELSE 'sin' END"
    sql = "SELECT " + edificio + " AS edificio"
    args = []
    for nombre, cond, a in columnas:
        sql += ", SUM(CASE WHEN " + cond + " THEN 1 ELSE 0 END) AS " + nombre
        args += a
    for nombre, cond, a in sumas:
        sql += ", SUM(CASE WHEN " + cond + " THEN CAST(c.rd_en_riesgo AS float) ELSE 0 END) AS " + nombre
        args += a
    sql += " FROM aud.vw_caso c GROUP BY " + edificio
    claves = [c[0] for c in columnas] + [s[0] for s in sumas]
    out = {e: dict.fromkeys(claves, 0) for e in EDIFICIOS + ["sin"]}
    for f in cur.execute(sql, *args).fetchall():
        out[f[0]] = {k: (float(v or 0) if k.endswith("_rd") else int(v or 0)) for k, v in zip(claves, f[1:])}
    total = {k: sum(out[e][k] for e in out) for k in claves}
    out["todos"] = total
    con_dueno = cur.execute("""
        SELECT COUNT(*) FROM (SELECT DISTINCT """ + M.LLAVE + """ AS caso FROM aud.hallazgo h
                              WHERE h.es_heredado = 0 AND h.aislado_por IS NULL AND h.estado IN """ + M.ABIERTOS + """
                                AND NULLIF(LTRIM(RTRIM(h.responsable)), '') IS NOT NULL) x""").fetchone()[0]
    out["todos"]["con_responsable"] = int(con_dueno or 0)
    # La tanda del rezago: sin fecha de arranque no existe (0); con ella, el rezago abierto más lo que ya se cerró.
    cerrados = M.leer_tanda(cur, p["fecha_arranque"])
    for e in out:
        c = 0 if cerrados is None else (sum(cerrados.values()) if e == "todos" else cerrados.get(e, 0))
        out[e]["tanda_cerrados"] = c
        out[e]["tanda_total"] = 0 if cerrados is None else out[e]["rezago"] + c
    return out


def politica_de(cur, origen, p, ref):
    """
    Pieza 4.5: {caso: {opcion, vencido}} de las decisiones de politica de esa capa, si ya esta la capa de M2. vencido (solo
    en «b»): la revision `ref` ya paso los mando.plazo_dias habiles desde la decision.
    """
    import m2_buzon as MB
    if not origen or not MB.hay_capa(cur):
        return {}
    habil = M.calendario(cur)
    out = {}
    for caso, x in MB.decisiones_de(cur, origen).items():
        vencido = x["opcion"] == "b" and ref is not None and ref >= M.mover_habiles(x["ts"], p["plazo_dias"] * 24.0, habil)
        out[caso] = {"opcion": x["opcion"], "vencido": vencido}
    return out


def del_archivo(datos):
    """Lo que se cuenta caso por caso en centro_mando.json."""
    vivos = [c for c in datos["casos"] if not c["en_espera_de"]]
    out = {"vencen_hoy": {}, "celdas": 0, "areas": set(), "mov": {}}
    for e in EDIFICIOS:
        dia = [c for c in vivos if c["edificio"] == e and not c["rezago"]]
        out["vencen_hoy"][e] = sum(1 for c in dia if not c["vencido"] and c["vence_en"] <= 0)
    out["celdas"] = len({(c["area"], c["edificio"]) for c in vivos if c["edificio"] in EDIFICIOS})
    mv = datos["movimiento"]
    out["mov"] = {"nacen": sum(sum(d["nacen"].values()) for d in mv["dias"]), "cierran": sum(sum(d["cierran"].values()) for d in mv["dias"]),
                  "siguen": sum(mv["siguen"].values()), "dias": len(mv["dias"])}
    out["mov_ed"] = {e: {"nacen": sum(d["nacen"].get(e, 0) for d in mv["dias"]), "cierran": sum(d["cierran"].get(e, 0) for d in mv["dias"]),
                         "siguen": mv["siguen"].get(e, 0)} for e in EDIFICIOS}
    esperas = {}
    for c in datos["casos"]:
        if c["en_espera_de"]:
            x = esperas.setdefault(c["en_espera_de"], {"casos": 0, "rd": 0.0})
            x["casos"] += 1
            x["rd"] += c["monto"]
    out["esperas"] = esperas
    # M2, bloque 1: los dueños los pone la tabla de «Quién responde» que dejó el WMS de esa carpeta, no la base. Con tabla,
    # «sin dueño» se cuenta aquí caso por caso; sin ella (None) vale la cuenta de la base, como en M1.
    con_tabla = (datos.get("responsables") or {}).get("estado") == "ok"
    out["sin_dueno"] = sum(1 for c in vivos if not c.get("dueno")) if con_tabla else None
    return out


def dinero_del_dia(b, k):
    """Desde el 03/12/2026 la pérdida y lo por cerrar de arriba son solo del día a día: el total menos el rezago."""
    return b[k] - b["rezago_" + k]


def dinero_del_rezago(fila, portada, z, base, edificios=None):
    """El dinero del rezago de una portada (Coordinador y Directiva desde el 02/12/2026; la Sucursal desde el 03/12/2026)
    contra la base, de esos edificios (sin decir: los tres, sin lo que no tiene almacén, igual que la cuenta del rezago; la
    Directiva lleva también «sin», que ya no cuenta arriba). Un WMS que todavía no lo trae sale «NO»."""
    tres = {k: sum(base[e][k] for e in (edificios or EDIFICIOS)) for k in ("rezago_perdida_rd", "rezago_perdida_casos", "rezago_por_cerrar_rd", "rezago_por_cerrar_casos")}
    fila(portada, "Rezago: pérdida RD$", z.get("perdida_rd"), tres["rezago_perdida_rd"], "base", 0.5)
    fila(portada, "Rezago: pérdida, casos", z.get("perdida_casos"), tres["rezago_perdida_casos"], "base")
    fila(portada, "Rezago: por cerrar RD$", z.get("por_cerrar_rd"), tres["rezago_por_cerrar_rd"], "base", 0.5)
    fila(portada, "Rezago: por cerrar, casos", z.get("por_cerrar_casos"), tres["rezago_por_cerrar_casos"], "base")


def cotejar(cifras, base, archivo, linea):
    """[(portada, cifra, en la portada, en el cierre, fuente, cuadra)]"""
    filas = []

    def fila(portada, cifra, visto, cierre, fuente, tol=0):
        try:
            bien = abs(float(visto) - float(cierre)) <= tol
        except (TypeError, ValueError):
            bien = visto == cierre
        filas.append((portada, cifra, visto, cierre, fuente, bien))

    T = base["todos"]
    r = cifras["repartir"]
    fila("Admin · Repartir", "Casos abiertos", r["cuenta"]["abiertos"], T["abiertos"], "base")
    if archivo.get("sin_dueno") is None:
        fila("Admin · Repartir", "Sin dueño", r["cuenta"]["sin_dueno"], T["abiertos"] - T["con_responsable"], "base")
    else:
        fila("Admin · Repartir", "Sin dueño (con la tabla de «Quién responde»)", r["cuenta"]["sin_dueno"], archivo["sin_dueno"], "archivo")
    fila("Admin · Repartir", "Del día a día", r["cuenta"]["del_dia"], T["del_dia"], "base")
    fila("Admin · Repartir", "Rezago", r["cuenta"]["rezago"], T["rezago"], "base")
    fila("Admin · Repartir", "Tanda del rezago: total / ya cerrados", "%d / %d" % (r["tanda"]["total"], r["tanda"]["cerrados"]),
         "%d / %d" % (T["tanda_total"], T["tanda_cerrados"]), "base")
    fila("Admin · Repartir", "Esperan a la Directiva", r["en_espera"], T["espera_casos"], "base")
    fila("Admin · Repartir", "Sin almacén", r["sinAlmacen"], base["sin"]["abiertos"], "base")
    fila("Admin · Repartir", "Celdas con casos (área por almacén)", r["cuenta"]["celdas"], archivo["celdas"], "archivo")
    for e in EDIFICIOS:
        fila("Admin · Repartir", "Casos del " + NOMBRE[e], (r["porEdificio"].get(e) or {}).get("casos", 0), base[e]["abiertos"], "base")
        fila("Admin · Repartir", "Rezago del " + NOMBRE[e], (r["porEdificio"].get(e) or {}).get("rezago", 0), base[e]["rezago"], "base")
    fila("Admin · Repartir", "Suma de las celdas del cuadro", sum(c["casos"] for c in r["celdas"].values()), T["abiertos"] - base["sin"]["abiertos"], "base")
    mv = r["movimiento"]
    fila("Admin · Repartir", "Nacieron en %d días hábiles" % archivo["mov"]["dias"], mv["nacen"], archivo["mov"]["nacen"], "archivo")
    fila("Admin · Repartir", "Se cerraron en esos días", mv["cierran"], archivo["mov"]["cierran"], "archivo")
    fila("Admin · Repartir", "De los nuevos, siguen abiertos", mv["siguen"], archivo["mov"]["siguen"], "archivo")

    for e in EDIFICIOS:
        x, b, lb = cifras["porEdificio"][e]["encargado"], base[e], linea["edificio"][e]
        p = "3 · Encargado de Almacén (" + NOMBRE[e] + ")"
        fila(p, "Por resolver (día a día)", x["cuenta"]["por_resolver"], b["del_dia"], "base")
        fila(p, "Casos en la lista", x["casos"], b["del_dia"], "base")
        fila(p, "Vencen hoy", x["cuenta"]["vencen_hoy"], archivo["vencen_hoy"][e], "archivo")
        fila(p, "Vencidos (sin el rezago)", x["cuenta"]["vencidos"], b["vencidos_dia"], "base")
        fila(p, "Rezago", x["rezago"]["total"], b["rezago"], "base")
        fila(p, "Rezago crítico", x["rezago"]["criticos"], b["rezago_criticos"], "base")
        fila(p, "Tanda del rezago: total / ya cerrados", "%d / %d" % (x["rezago"]["tanda"], x["rezago"]["cerrados"]),
             "%d / %d" % (b["tanda_total"], b["tanda_cerrados"]), "base")
        fila(p, "Esperan a la Directiva", x["cuenta"]["en_espera"], b["espera_casos"], "base")
        fila(p, "Críticos vencidos (sin el rezago)", x["meta"]["criticos_vencidos"][0], b["criticos_vencidos"], "base")
        fila(p, "Nacieron / se cerraron / siguen", "%d / %d / %d" % (x["avance"]["nacen"], x["avance"]["cierran"], x["avance"]["siguen"]),
             "%d / %d / %d" % (archivo["mov_ed"][e]["nacen"], archivo["mov_ed"][e]["cierran"], archivo["mov_ed"][e]["siguen"]), "archivo")
        fila(p, "Exactitud del primer conteo %", x["meta"]["exactitud"][0], lb["exactitud"], "línea base")
        fila(p, "En tolerancia %", x["meta"]["tolerancia"][0], lb["tolerancia"], "línea base")
        fila(p, "Merma neta %", x["meta"]["merma_pct"][0], lb["merma_pct"], "línea base")

    c = cifras["coordinador"]
    tres = {k: sum(base[e][k] for e in EDIFICIOS) for k in ("vencidos_dia", "criticos_vencidos", "rezago", "rezago_criticos", "tanda_total", "tanda_cerrados")}
    fila("4 · Coordinador", "Vencidos (sin el rezago)", c["cuenta"]["vencidos"], tres["vencidos_dia"], "base")
    fila("4 · Coordinador", "Críticos vencidos (sin el rezago)", c["cuenta"]["criticos_vencidos"], tres["criticos_vencidos"], "base")
    fila("4 · Coordinador", "Rezago", c["cuenta"]["rezago"], tres["rezago"], "base")
    fila("4 · Coordinador", "Rezago crítico", c["rezago"]["criticos"], tres["rezago_criticos"], "base")
    fila("4 · Coordinador", "Tanda del rezago: total / ya cerrados", "%d / %d" % (c["rezago"]["tanda"], c["rezago"]["cerrados"]),
         "%d / %d" % (tres["tanda_total"], tres["tanda_cerrados"]), "base")
    dinero_del_rezago(fila, "4 · Coordinador", c["rezago"], base)
    for g in c["grupos"]:
        e = g["edificio"]
        fila("4 · Coordinador", "Vencidos del " + NOMBRE[e], g["vencidos"], base[e]["vencidos_dia"], "base")
        fila("4 · Coordinador", "Casos en la lista del " + NOMBRE[e], g["casos"], base[e]["vencidos_dia"], "base")
        fila("4 · Coordinador", "Críticos vencidos del " + NOMBRE[e], g["criticos_vencidos"], base[e]["criticos_vencidos"], "base")
        fila("4 · Coordinador", "Rezago del " + NOMBRE[e], g["rezago"], base[e]["rezago"], "base")
    fila("4 · Coordinador", "Artículos con diferencia 3 veces o más", c["lineaBase"]["repetidos"], linea["total"]["repetidos"], "línea base")

    for e in EDIFICIOS:
        x, b, lb = cifras["porEdificio"][e]["sucursal"], base[e], linea["edificio"][e]
        p = "5 · Encargado de Sucursal (" + NOMBRE[e] + ")"
        fila(p, "Pérdida abierta RD$ (día a día)", x["dinero"]["perdida_rd"], dinero_del_dia(b, "perdida_rd"), "base", 0.5)
        fila(p, "Pérdida abierta, casos (día a día)", x["dinero"]["perdida_casos"], dinero_del_dia(b, "perdida_casos"), "base")
        fila(p, "Por cerrar RD$ (día a día)", x["dinero"]["por_cerrar_rd"], dinero_del_dia(b, "por_cerrar_rd"), "base", 0.5)
        fila(p, "Por cerrar, casos (día a día)", x["dinero"]["por_cerrar_casos"], dinero_del_dia(b, "por_cerrar_casos"), "base")
        dinero_del_rezago(fila, p, x["rezago"], base, [e])
        fila(p, "Críticos vencidos (sin el rezago)", x["cuenta"]["criticos_vencidos"], b["criticos_vencidos"], "base")
        fila(p, "Rezago crítico", x["rezago"]["criticos"], b["rezago_criticos"], "base")
        fila(p, "Por resolver (día a día)", x["cuenta"]["por_resolver"], b["del_dia"], "base")
        fila(p, "Vencidos (sin el rezago)", x["cuenta"]["vencidos"], b["vencidos_dia"], "base")
        fila(p, "Rezago", x["cuenta"]["rezago"], b["rezago"], "base")
        fila(p, "Esperando a la Directiva, casos", sum(z["casos"] for z in x.get("espera") or []), b["espera_casos"], "base")
        fila(p, "Esperando a la Directiva RD$", sum(z["rd"] for z in x.get("espera") or []), b["espera_rd"], "base", 0.5)
        fila(p, "Merma neta %", x["meta"]["merma_pct"][0], lb["merma_pct"], "línea base")

    d = cifras["directiva"]
    fila("6 · Directiva", "Pérdida abierta RD$ (día a día)", d["dinero"]["perdida_rd"], dinero_del_dia(T, "perdida_rd"), "base", 0.5)
    fila("6 · Directiva", "Pérdida abierta, casos (día a día)", d["dinero"]["perdida_casos"], dinero_del_dia(T, "perdida_casos"), "base")
    fila("6 · Directiva", "Por cerrar RD$ (día a día)", d["dinero"]["por_cerrar_rd"], dinero_del_dia(T, "por_cerrar_rd"), "base", 0.5)
    fila("6 · Directiva", "Por cerrar, casos (día a día)", d["dinero"]["por_cerrar_casos"], dinero_del_dia(T, "por_cerrar_casos"), "base")
    fila("6 · Directiva", "Merma neta de 12 meses RD$", d["dinero"]["merma_rd"], linea["total"]["merma_rd"], "línea base")
    fila("6 · Directiva", "Faltantes RD$", d["dinero"]["faltantes_rd"], linea["total"]["faltantes_rd"], "línea base")
    fila("6 · Directiva", "Sobrantes RD$", d["dinero"]["sobrantes_rd"], linea["total"]["sobrantes_rd"], "línea base")
    fila("6 · Directiva", "Decisiones de política que esperan", len(d["decisiones"]), len(archivo["esperas"]), "archivo")
    fila("6 · Directiva", "Casos dentro de esas decisiones", sum(z["casos"] for z in d["decisiones"]), T["espera_casos"], "base")
    fila("6 · Directiva", "RD$ de esas decisiones", sum(z["rd"] for z in d["decisiones"]), T["espera_rd"], "base", 0.5)
    suma = {k: sum(base[e][k] for e in EDIFICIOS) for k in ("criticos_vencidos", "rezago", "rezago_criticos", "tanda_total", "tanda_cerrados")}
    fila("6 · Directiva", "Críticos vencidos de las tres sucursales (sin el rezago)", d["cuenta"]["criticos_vencidos"], suma["criticos_vencidos"], "base")
    fila("6 · Directiva", "Rezago de las tres sucursales", d["rezago"]["total"], suma["rezago"], "base")
    fila("6 · Directiva", "Rezago crítico", d["rezago"]["criticos"], suma["rezago_criticos"], "base")
    fila("6 · Directiva", "Tanda del rezago: total / ya cerrados", "%d / %d" % (d["rezago"]["tanda"], d["rezago"]["cerrados"]),
         "%d / %d" % (suma["tanda_total"], suma["tanda_cerrados"]), "base")
    dinero_del_rezago(fila, "6 · Directiva", d["rezago"], base, EDIFICIOS + ["sin"])
    for s in d["sucursales"]:
        e = s["edificio"]
        fila("6 · Directiva", "Pérdida abierta del " + NOMBRE[e] + " RD$ (día a día)", s["perdida_rd"], dinero_del_dia(base[e], "perdida_rd"), "base", 0.5)
        fila("6 · Directiva", "Por cerrar del " + NOMBRE[e] + " RD$ (día a día)", s["por_cerrar_rd"], dinero_del_dia(base[e], "por_cerrar_rd"), "base", 0.5)
        fila("6 · Directiva", "Críticos vencidos del " + NOMBRE[e] + " (sin el rezago)", s["criticos_vencidos"], base[e]["criticos_vencidos"], "base")
        fila("6 · Directiva", "Rezago del " + NOMBRE[e], s["rezago"], base[e]["rezago"], "base")
        fila("6 · Directiva", "Merma neta del " + NOMBRE[e] + " %", s["merma_pct"], linea["edificio"][e]["merma_pct"], "línea base")
    return filas


def numero(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    return "{:,.0f}".format(v) if abs(v) >= 1000 or float(v).is_integer() else "{:,.2f}".format(v)


def tabla(filas):
    lineas = ["| Portada | Cifra | En la portada | En el cierre | De dónde sale | ¿Cuadra? |", "|---|---|---:|---:|---|---|"]
    for portada, cifra, visto, cierre, fuente, bien in filas:
        lineas.append("| %s | %s | %s | %s | %s | %s |" % (portada, cifra, numero(visto), numero(cierre), fuente, "sí" if bien else "**NO**"))
    return "\n".join(lineas)


def main(argv=None):
    a = argparse.ArgumentParser(description="Coteja las cifras de las portadas del Centro de mando con el cierre")
    a.add_argument("--cifras", required=True, help="el JSON que deja mando_local.js --cifras")
    a.add_argument("--archivo", help="centro_mando.json (por defecto, el de MANDO_SALIDA)")
    a.add_argument("--md", help="guarda la tabla en este archivo")
    a = a.parse_args(argv)
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import base as B
    cifras = json.loads(Path(a.cifras).read_text(encoding="utf-8"))
    ruta = Path(a.archivo) if a.archivo else (M.carpetas()[0] / M.ARCHIVO if M.carpetas() else None)
    if not ruta or not ruta.exists():
        print("no encuentro centro_mando.json: dame la ruta con --archivo")
        return 2
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    with B.conexion() as con:
        cur = con.cursor()
        rev = M.revision(cur)
        # Pieza 4.5: la fecha con que se armo el archivo (la de la capa de esa carpeta) y sus decisiones de politica.
        p = dict(M.parametros(cur), fecha_arranque=M.fecha_de(datos.get("fecha_arranque")))
        ejecuciones = (cifras["revision"]["ejecucion"], datos["revision"]["ejecucion"], rev["ejecucion"] if rev else None)
        if len(set(ejecuciones)) != 1:
            print("NO SE PUEDE COTEJAR: las cifras son de la ejecución %s, el archivo de la %s y la base va por la %s. "
                  "Saca las cifras otra vez, justo después de una vuelta del cierre." % ejecuciones)
            return 2
        base = de_la_base(cur, p, politica_de(cur, (datos.get("m2") or {}).get("origen"), p, rev["inicio"] if rev else None))
    filas = cotejar(cifras, base, del_archivo(datos), M.linea_base())
    t = tabla(filas)
    malas = [f for f in filas if not f[5]]
    cabeza = "Revisión de las %s (ejecución %d): %d cifras, %s." % (str(datos["revision"]["hora"])[11:16], datos["revision"]["ejecucion"], len(filas),
                                                                "todas cuadran" if not malas else "%d NO cuadran" % len(malas))
    print(cabeza)
    print(t)
    if a.md:
        Path(a.md).write_text(cabeza + "\n\n" + t + "\n", encoding="utf-8")
    return 1 if malas else 0


if __name__ == "__main__":
    sys.exit(main())
