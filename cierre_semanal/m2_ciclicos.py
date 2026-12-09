# -*- coding: utf-8 -*-
"""
m2_ciclicos.py - M2, pieza 4.8 (09/12/2026): el plan de cíclicos del día.

Plan: planificacion/centro-de-mando/m2-bloque4-plan.md, sección «4.8». Quien opera, 09/12/2026 («a, a, a, a»):
  1. Entran las alertas, los sensibles cada semana, los A cada mes y los B cada 3 meses.
  2. Tope de 12 familias por edificio al día; las alertas primero.
  3. En el WMS, el botón «Crear los cíclicos de hoy» crea las tareas por asignar, de hasta 6 familias cada una.
  4. Lo que no se cuenta vuelve mañana arriba (sigue sin contarse). La R27 de cobertura no se enciende.

QUÉ HACE

  Arma, por edificio (el 101 y el 102 son uno; el WMS cuenta los dos en el 101), la lista ordenada de las familias (el
  código madre: así cuenta el WMS) que toca contar hoy:
    1. las alertas abiertas que piden contar: sobreventa (R06), saldo negativo (R08), saldo con decimales (R09) y existencia
       descuadrada (R13), salvo si ya se contó la familia después de que saltó la alerta. Las más viejas primero;
    2. los 20 sensibles (dirección, 03/12/2026) sin contar en 7 días: los nunca contados primero, después los más viejos;
    3. los A sin contar en 30 días, de más venta a menos;
    4. los B sin contar en 90 días, de más venta a menos.
  Cada familia va una sola vez. Solo entra lo que tiene existencia en el edificio, salvo el saldo negativo. «Contar» es un
  renglón contado de un cíclico o de un recuento (no de una recepción: esa cuenta lo que llegó, no el estante).

  Publica hasta MAX_PUBLICADOS por edificio, en orden, con el tope (12) y el tamaño de cada tarea (6): el WMS toma los
  primeros 12 que no estén ya en una tarea abierta SUYA (la copia que lee el cierre es la del original, no la del clon).

UNA VEZ AL DÍA

  La primera vuelta desde las 6:00 a. m. la guarda en logs/ciclicos_del_dia.json; las demás del mismo día publican esa misma
  lista: no cambia bajo los pies de quien asigna. Lo que salte durante el día entra mañana. Solo la guarda la publicación de
  verdad (mando.py sin --mostrar le pasa guardar=True); un banco o «mando.py --mostrar» la arman sin guardarla, aunque su
  conexión venga en autocommit. Antes de las 6:00 se arma y se publica sin guardar.

Solo lee la base del cierre (mod.*, foto.*, aud.*). Ni el SIC, ni el WMS. Sin montos en lo publicado: la venta solo ordena.
"""
import datetime as dt
import json
import math
import os
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
VERSION = 1
CACHE = AQUI / "logs" / "ciclicos_del_dia.json"
HORA_ARMADO = 6              # desde esta hora la lista del día queda fija
TOPE = 12                    # familias por edificio al día (quien opera, 09/12/2026)
LOTE = 6                     # familias por tarea (ídem)
MAX_PUBLICADOS = 30          # lo que se publica de más es reserva: el WMS salta lo que ya está en una tarea abierta suya
DIAS = {"sensible": 7, "clase_a": 30, "clase_b": 90}
EDIFICIO = {101: "101", 102: "101", 202: "202", 203: "203"}
ORDEN_EDIFICIOS = ("101", "202", "203")
# (regla, tipo sin tildes) → lo que se lee en el WMS. Solo los tipos que se arreglan contando.
ALERTAS = {("R06", "SOBREVENTA"): "sobreventa", ("R08", "SALDO NEGATIVO"): "saldo negativo",
           ("R09", "FRACCION IMPOSIBLE"): "saldo con decimales", ("R13", "EXISTENCIA DESCUADRADA"): "existencia descuadrada"}
SIN_EXISTENCIA_ENTRA = {"saldo negativo"}
TEXTO = {"sensible": "Sensible", "clase_a": "Clase A", "clase_b": "Clase B"}


def _txt(v):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def _cod(v):
    return _txt(v).replace("'", "").replace('"', "").upper()


def _sin_tildes(s):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", _txt(s).upper()) if unicodedata.category(ch) != "Mn")


# ── La lista de un edificio (función pura) ─────────────────────────────────

def elegir(hoy, existencia, clase, venta, sensibles, ultimo, alertas, nombres=None, maximo=MAX_PUBLICADOS):
    """
    La lista ordenada de un edificio: [{codigo, nombre, motivo, detalle, ultimo}].
      existencia: {familia} con existencia en el edificio
      clase: {familia: 'A'|'B'|'C'}; venta: {familia: número} (solo ordena; no se publica)
      sensibles: {familia}
      ultimo: {familia: datetime del último renglón contado en un cíclico o un recuento del edificio}
      alertas: {familia: {"desde": datetime de la alerta abierta más vieja, "que": {texto de ALERTAS}}}
    """
    nombres = nombres or {}
    out, vistos = [], set()

    def poner(m, motivo, detalle):
        u = ultimo.get(m)
        out.append({"codigo": m, "nombre": _txt(nombres.get(m)), "motivo": motivo, "detalle": detalle,
                    "ultimo": u.strftime("%Y-%m-%d") if u else ""})
        vistos.add(m)

    def sin_contar(m, dias):
        u = ultimo.get(m)
        return u is None or u.date() < hoy - dt.timedelta(days=dias)

    for m in sorted(alertas, key=lambda m: (alertas[m]["desde"], m)):
        a = alertas[m]
        if m not in existencia and not (a["que"] & SIN_EXISTENCIA_ENTRA):
            continue
        u = ultimo.get(m)
        if u is not None and u >= a["desde"]:
            continue                       # ya se contó después de la alerta: el caso sigue por su camino
        poner(m, "alerta", "Alerta: " + " y ".join(sorted(a["que"])))
    viejo = dt.datetime(1900, 1, 1)
    for m in sorted((m for m in sensibles if m in existencia and m not in vistos and sin_contar(m, DIAS["sensible"])),
                    key=lambda m: (ultimo.get(m) or viejo, -float(venta.get(m) or 0), m)):
        poner(m, "sensible", TEXTO["sensible"])
    for motivo, letra in (("clase_a", "A"), ("clase_b", "B")):
        for m in sorted((m for m in existencia if clase.get(m) == letra and m not in vistos and sin_contar(m, DIAS[motivo])),
                        key=lambda m: (-float(venta.get(m) or 0), m)):
            poner(m, motivo, TEXTO[motivo])
    return out[:maximo]


def cuentas(lista, tope=TOPE):
    """De los primeros `tope`: cuántos por motivo (lo que el WMS enseña si no hay nada abierto)."""
    c = {"alerta": 0, "sensible": 0, "clase_a": 0, "clase_b": 0}
    for x in lista[:tope]:
        c[x["motivo"]] = c.get(x["motivo"], 0) + 1
    return c


# ── Lo que se lee de la base ───────────────────────────────────────────────

def leer(cur, ahora):
    """Todo lo que hace falta, por edificio. Solo SELECT a la base del cierre."""
    master, activo, nombres = {}, {}, {}
    for a, m, n, act in cur.execute("SELECT articulo_id, master_id, nombre, activo FROM mod.dim_articulo WHERE es_vigente = 1").fetchall():
        a = _cod(a)
        master[a] = _cod(m) or a
        nombres[a] = _txt(n)
        activo[a] = bool(act)
    mst = lambda a: master.get(_cod(a), _cod(a))      # noqa: E731
    fila = cur.execute("SELECT MAX(fecha) FROM foto.existencia_diaria WHERE fecha <= ?", ahora.date()).fetchone()
    foto = fila[0] if fila else None
    existencia = {e: set() for e in ORDEN_EDIFICIOS}
    if foto:
        for alm, art in cur.execute("""SELECT almacen_id, articulo_id FROM foto.existencia_diaria
                                       WHERE fecha = ? AND COALESCE(exist_guardada, saldo_kardex) > 0""", foto).fetchall():
            e = EDIFICIO.get(int(alm))
            if e:
                existencia[e].add(mst(art))
    clase, venta = {}, {}
    for m, c, v in cur.execute("SELECT master_id, clase, rd_venta FROM mod.der_abc").fetchall():
        clase[mst(m)] = _txt(c)
        venta[mst(m)] = float(v or 0)
    ultimo = {e: {} for e in ORDEN_EDIFICIOS}
    for alm, art, mom in cur.execute("""SELECT almacen_id, articulo_id, MAX(momento) FROM mod.fct_conteo_wms
                                        WHERE es_vigente = 1 AND contado = 1 AND origen = 'conteo' AND momento IS NOT NULL
                                        GROUP BY almacen_id, articulo_id""").fetchall():
        e = EDIFICIO.get(int(alm)) if alm is not None else None
        if e:
            m = mst(art)
            if m not in ultimo[e] or ultimo[e][m] < mom:
                ultimo[e][m] = mom
    alertas = {e: {} for e in ORDEN_EDIFICIOS}
    for regla, tipo, alm, art, desde in cur.execute("""SELECT h.regla_id, h.tipo, h.almacen_id, h.articulo_id, h.detectado_ts FROM aud.hallazgo h
                                                       WHERE h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta', 'En investigacion')
                                                         AND h.regla_id IN ('R06', 'R08', 'R09', 'R13') AND h.articulo_id IS NOT NULL""").fetchall():
        que = ALERTAS.get((_txt(regla), _sin_tildes(tipo)))
        e = EDIFICIO.get(int(alm)) if alm is not None else None
        if not que or not e:
            continue
        m = mst(art)
        a = alertas[e].setdefault(m, {"desde": desde, "que": set()})
        a["que"].add(que)
        if desde < a["desde"]:
            a["desde"] = desde
    inactivos = {m for m, act in activo.items() if not act and master.get(m, m) == m}
    return {"foto": foto, "existencia": existencia, "clase": clase, "venta": venta, "ultimo": ultimo, "alertas": alertas,
            "nombres": nombres, "inactivos": inactivos, "mst": mst}


def armar(cur, ahora, sensibles, leer_fn=leer):
    """El plan del día, como se publica (sin la venta ni ningún monto)."""
    L = leer_fn(cur, ahora)
    sens = {L["mst"](s.get("codigo")) for s in (sensibles or []) if isinstance(s, dict) and s.get("codigo")}
    edificios = {}
    for e in ORDEN_EDIFICIOS:
        fuera = L["inactivos"]
        lista = elegir(ahora.date(), L["existencia"][e] - fuera, L["clase"], L["venta"], sens - fuera, L["ultimo"][e],
                       {m: a for m, a in L["alertas"][e].items() if m not in fuera}, L["nombres"])
        edificios[e] = {"almacen": e, "lista": lista, "cuenta": cuentas(lista)}
    return {"version": VERSION, "fecha": ahora.strftime("%Y-%m-%d"), "armado": ahora.strftime("%Y-%m-%d %H:%M:%S"),
            "tope": TOPE, "lote": LOTE, "existencia_de": L["foto"].isoformat() if L["foto"] else "",
            "sensibles": len(sens), "edificios": edificios}


# ── Una vez al día ─────────────────────────────────────────────────────────

def _leer_cache(ruta):
    try:
        d = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("version") == VERSION else None
    except (OSError, ValueError):
        return None


def _guardar_cache(ruta, d):
    ruta = Path(ruta)
    if not ruta.parent.exists():
        ruta.parent.mkdir(parents=True)
    tmp = ruta.with_name(ruta.name + ".nuevo")
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, ruta)


def fija(d, ahora):
    """¿Esa lista guardada es la de hoy, armada desde las 6:00?"""
    return bool(d) and d.get("fecha") == ahora.strftime("%Y-%m-%d") and _txt(d.get("armado"))[11:13] >= "%02d" % HORA_ARMADO


def del_dia(cur, ahora, sensibles, guardar=False, cache=CACHE, armar_fn=armar):
    """
    La lista de hoy: la guardada si ya está fija; si no, se arma (y, con guardar=True y desde las 6:00, se guarda).
    guardar: solo la publicación de verdad (mando.main) lo pide.
    """
    if cache:
        g = _leer_cache(cache)
        if fija(g, ahora):
            return g
    d = armar_fn(cur, ahora, sensibles)
    if guardar and cache and ahora.hour >= HORA_ARMADO:
        _guardar_cache(cache, d)
    return d


def nota(d):
    """Una línea para el registro de la vuelta: cuántas familias por edificio (de las primeras 12)."""
    if not d:
        return "sin cíclicos del día"
    partes = ["%s: %d" % (e, min(len(x["lista"]), d.get("tope", TOPE))) for e, x in sorted(d.get("edificios", {}).items())]
    return "cíclicos del día (%s, armados %s): %s" % (d.get("fecha", ""), _txt(d.get("armado"))[11:16], ", ".join(partes))
