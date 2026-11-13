# -*- coding: utf-8 -*-
"""
devolucion.py - Lo que vuelve en el camión, decidido por el encargado (04/11/2026, plan-conduce-devolucion.md). Reglas puras.

Como en Logística del WMS: Recibido (la columna Q) es lo que se queda y la Avería (K) también se queda; lo que no se acepta no
se cuenta como recibido. Aquí, lo que vuelve se resta de lo recibido (y de lo averiado si el motivo es de avería) y queda como
faltante de la OC; la cantidad que volvió, su motivo y su nota quedan en la línea (devuelto, devuelto_motivo, devuelto_nota).

    capturar(formulario, lineas, disponible, motivos)   v_<master> (cuántos vuelven), vm_<master> (motivo), vn_<master> (nota de «Otro»)
    forzadas(lineas, disponible)                         el no esperado que Compras rechazó: vuelve todo, con su motivo, y no se quita
    aplicar(lineas, disponible, devoluciones, motivos)  lo que se queda por línea y las líneas del conduce
"""
TOL = 1e-6
MOTIVO_RECHAZO = "rechazo_compras"
MOTIVO_DE_MAS = "de_mas"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _r4(x):
    return round(float(x), 4)


def _g(x):
    return "{:g}".format(_r4(x))


def por_id(motivos):
    return {m["id"]: m for m in motivos or []}


def texto_motivo(motivo_id, motivos, nota=""):
    m = por_id(motivos).get(motivo_id) or {}
    t = m.get("texto") or str(motivo_id or "")
    return ("%s: %s" % (t, nota)) if nota else t


def forzadas(lineas, disponible):
    """{master: {cantidad, motivo, nota, forzada}}: el no esperado rechazado por Compras con algo contado que todavía no volvió."""
    out = {}
    for l in lineas or []:
        m = str(l["master_id"])
        if l.get("no_esperado") and l.get("autorizacion") == "rechazado" and _num(disponible.get(m)) > TOL:
            out[m] = {"cantidad": _r4(disponible[m]), "motivo": MOTIVO_RECHAZO, "nota": "", "forzada": True}
    return out


def capturar(formulario, lineas, disponible, motivos):
    """
    Lo que el encargado tecleó, más lo forzado. Devuelve ({master: {cantidad, motivo, nota, forzada}}, errores). Un campo vacío o en
    cero es «no vuelve nada»; no puede volver más de lo que hay; el motivo es obligatorio y de la lista (los de solo_sistema no se
    escogen: los pone el servicio); «Otro» pide su nota.
    """
    f = formulario if formulario is not None else {}
    idx = por_id(motivos)
    out, errores = forzadas(lineas, disponible), []
    for l in lineas or []:
        m = str(l["master_id"])
        if m in out:
            continue
        crudo = str(f.get("v_" + m) or "").strip().replace(",", ".")
        if not crudo:
            continue
        nombre = l.get("descripcion") or m
        try:
            cant = float(crudo)
        except ValueError:
            errores.append("%s: «%s» no es una cantidad." % (nombre, crudo))
            continue
        if cant <= TOL:
            continue
        hay = _num(disponible.get(m))
        if cant > hay + TOL:
            errores.append("%s: no pueden volver %s si se quedaron %s." % (nombre, _g(cant), _g(hay)))
            continue
        motivo = str(f.get("vm_" + m) or "").strip()
        mo = idx.get(motivo)
        if not mo or mo.get("solo_sistema"):
            errores.append("%s: escoja por qué vuelve." % nombre)
            continue
        nota = str(f.get("vn_" + m) or "").strip()[:200]
        if mo.get("nota") and not nota:
            errores.append("%s: escriba la nota de «%s»." % (nombre, mo["texto"]))
            continue
        out[m] = {"cantidad": _r4(cant), "motivo": motivo, "nota": nota if mo.get("nota") else "", "forzada": False}
    return out, errores


def aplicar(lineas, disponible, devoluciones, motivos):
    """
    Por línea con devolución: {recibido (lo que se queda), averiado (la avería que se queda), devuelto (lo que volvió en total),
    motivo, nota}; y las líneas del conduce [{master_id, descripcion, cantidad, umb, motivo, clase}]. Con un motivo de avería, lo
    que vuelve sale primero de lo averiado.
    """
    idx = por_id(motivos)
    cambios, conduce = {}, []
    for l in lineas or []:
        m = str(l["master_id"])
        d = (devoluciones or {}).get(m)
        if not d:
            continue
        cant = _num(d["cantidad"])
        queda = _r4(max(0.0, _num(disponible.get(m)) - cant))
        av = _num(l.get("averiado"))
        if (idx.get(d["motivo"]) or {}).get("averia"):
            av = max(0.0, av - cant)
        av = min(av, queda)                        # la avería que se queda nunca es más que lo que se queda
        cambios[m] = {"recibido": queda, "averiado": _r4(av), "devuelto": _r4(_num(l.get("devuelto")) + cant), "motivo": d["motivo"], "nota": d.get("nota") or ""}
        conduce.append({"master_id": m, "descripcion": l.get("descripcion") or m, "cantidad": _r4(cant), "umb": l.get("umb") or "",
                        "motivo": texto_motivo(d["motivo"], motivos, d.get("nota") or ""), "clase": "no_esperado" if d["motivo"] == MOTIVO_RECHAZO else "devolucion"})
    return cambios, conduce


def resumen(conduce):
    """La línea 2 del aviso: los motivos sin repetir, en el orden en que salen."""
    vistos = []
    for l in conduce or []:
        t = str(l.get("motivo") or "").split(":")[0]
        if t and t not in vistos:
            vistos.append(t)
    return ", ".join(vistos)
