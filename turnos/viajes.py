# -*- coding: utf-8 -*-
"""
viajes.py - La OC con QR y el aviso «voy de camino» del chofer (corte 3, C2; plan de etapa-04).

El WMS imprime la OC con un QR cuyo enlace firma este servicio (POST /api/v1/oc/enlaces: un código aleatorio por OC
y almacén, como los de las puertas). Al salir del proveedor, el chofer escanea la OC: la página /oc/<código> le muestra
la OC, las otras OC abiertas del mismo proveedor («¿trae también estas?») y el botón «Voy de camino». El aviso es un
**viaje** (varias OC caben en uno; dos avisos del mismo proveedor en 30 min se juntan), con una hora estimada de llegada:
de la ubicación del celular contra la del almacén (línea recta × factor de calle ÷ velocidad urbana; se guardan solo la
distancia y la hora, nunca las coordenadas), o a mano si el chofer no la da. No asegura turno: el turno del QR de la
puerta lo cumple (estado llego); si el día cierra sin turno, vence. Nada de esto escribe en el ERP.

29/10 (C9): varios camiones del mismo proveedor el mismo día. Dos avisos con OC distintas desde teléfonos distintos son dos
viajes (se juntan solo si repiten alguna OC o avisan desde el mismo teléfono en menos de 30 min); la página de la OC muestra
solo el viaje que la trae. En la puerta, si el proveedor avisó, el chofer marca qué OC trae y el turno cumple el viaje que
la contiene (elegir_viaje); sin respuesta, el más viejo del proveedor, como antes. El encargado puede corregir el viaje del
turno en la mini app antes de crear la REC (reasignar). Queda en viaje.ligado_por cómo se ligó.

Reglas puras arriba (sin base ni Flask); el proceso `Viajes` abajo usa el repositorio (almacen.py) y el avisador.
Lo prueba turnos/banco_viajes.py.
"""
import json
import logging
import math
import re
import secrets
import uuid
from datetime import datetime, timedelta

import mensajes as M

ESTADOS = ("en_camino", "llego", "vencido", "cancelado")
FUSION_MIN = 30                      # dos avisos del mismo proveedor y almacén en menos de esto son el mismo viaje
VENCE_TRAS_CIERRE_H = 2              # el viaje vence cuando pasan estas horas del cierre del almacén sin turno
OPCIONES_MANUALES = {"30": 30, "60": 60, "120": 120, "mas": 180}
ETA_POR_OMISION = {"velocidad_kmh": 30.0, "factor_calle": 1.3, "minimo_min": 10}


log = logging.getLogger("turnos.viajes")


class ErrorViaje(Exception):
    pass


def _nombre(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().upper()


def codigo_nuevo():
    """29/10: secrets.token_urlsafe(12): 16 caracteres al azar (letras, dígitos, - y _). El servicio guarda solo su huella SHA-256."""
    return secrets.token_urlsafe(12)


RE_DIRECCION = re.compile(r"^(\d{3,20})-([A-Za-z0-9_-]{8,40})$")


def partir_direccion(entrada):
    """/oc/<número de OC>-<código> → (orden, codigo); None si no tiene esa forma. El número solo sirve para leerlo: lo que vale es el código."""
    m = RE_DIRECCION.match(str(entrada or ""))
    return (m.group(1), m.group(2)) if m else None


def direccion(orden, codigo):
    return "%s-%s" % (orden, codigo)


def url_enlace(base_url, orden, codigo):
    return "%s/oc/%s" % ((base_url or "").rstrip("/"), direccion(orden, codigo))


def _texto_fecha(v):
    return v.isoformat(timespec="seconds") if hasattr(v, "isoformat") else str(v or "")


def copia_enlace(rec, base_url, fila, codigo, revocado=False):
    """La copia oc.enlace para el WMS (pestaña WMS_OC_Enlaces): la única vez que el código viaja en claro. Devuelve sus datos."""
    datos = {"orden": fila["orden_id"], "almacen": fila["almacen"], "url": url_enlace(base_url, fila["orden_id"], codigo), "creado_en": _texto_fecha(fila.get("creado_en")),
             "revocaciones": int(fila.get("revocaciones") or 0), "revocado": bool(revocado)}
    if rec is not None:
        rec.anotar_cambio("oc.enlace", datos, almacen=fila["almacen"])
    return datos


def revocar_enlace(alm, rec, base_url, almacen, orden, por=""):
    """El código de esa OC se filtró: nace otro; el viejo deja de abrir al instante; el WMS recibe la copia oc.enlace con la dirección nueva."""
    o = str(orden or "").strip()
    if not re.match(r"^[0-9]{3,20}$", o):
        raise ErrorViaje("orden debe ser el número de la OC.")
    fila, codigo = alm.oc_enlace_revocar(o, str(almacen), por)
    if not fila:
        raise ErrorViaje("Esa OC no tiene enlace en el almacén %s." % almacen)
    d = copia_enlace(rec, base_url, fila, codigo, revocado=True)
    return {"orden": o, "almacen": str(almacen), "codigo": codigo, "url": d["url"], "ruta": "/oc/" + direccion(o, codigo), "revocaciones": d["revocaciones"]}


# ── la hora estimada de llegada ─────────────────────────────────────────────
def distancia_km(lat1, lon1, lat2, lon2):
    """Línea recta sobre la Tierra (haversine), en km."""
    r = 6371.0
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp, dl = math.radians(float(lat2) - float(lat1)), math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def estimar_llegada(ahora, ubicacion_chofer, ubicacion_almacen, eta=None, manual_min=None):
    """
    Devuelve (llegada_estimada, distancia_km, fuente). Con las dos ubicaciones: distancia × factor_calle ÷ velocidad
    (mínimo `minimo_min`); si no, con los minutos manuales; si no hay nada, (None, None, 'ninguna').
    """
    e = dict(ETA_POR_OMISION, **(eta or {}))
    if ubicacion_chofer and ubicacion_almacen and all(v is not None for v in (ubicacion_chofer + ubicacion_almacen)):
        try:
            d = distancia_km(ubicacion_chofer[0], ubicacion_chofer[1], ubicacion_almacen[0], ubicacion_almacen[1])
        except (TypeError, ValueError):
            d = None
        if d is not None and d < 2000:
            minutos = max(float(e["minimo_min"]), d * float(e["factor_calle"]) / float(e["velocidad_kmh"]) * 60.0)
            return ahora + timedelta(minutes=round(minutos)), round(d, 1), "ubicacion"
    if manual_min:
        return ahora + timedelta(minutes=int(manual_min)), None, "manual"
    return None, None, "ninguna"


def ubicacion_valida(lat, lon):
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= la <= 90 and -180 <= lo <= 180) or (la == 0 and lo == 0):
        return None
    return (la, lo)


def calibrar(viajes_llegados, eta=None):
    """
    Los lunes: con los viajes que llegaron por ubicación, la mediana de (real ÷ estimado) corrige el factor de calle
    (entre 1.0 y 3.0). Devuelve el bloque `eta` nuevo con `calibrado` {n, mediana_ratio, fecha} o el mismo si no hay 10 viajes.
    """
    e = dict(ETA_POR_OMISION, **(eta or {}))
    ratios = []
    for v in viajes_llegados:
        if v.get("estimacion_fuente") != "ubicacion" or not v.get("llegada_estimada") or not v.get("llego_en") or not v.get("avisado_en"):
            continue
        est = (_m(v["llegada_estimada"]) - _m(v["avisado_en"])).total_seconds()
        real = (_m(v["llego_en"]) - _m(v["avisado_en"])).total_seconds()
        if est > 0 and real > 0:
            ratios.append(real / est)
    if len(ratios) < 10:
        return e
    ratios.sort()
    mediana = ratios[len(ratios) // 2] if len(ratios) % 2 else (ratios[len(ratios) // 2 - 1] + ratios[len(ratios) // 2]) / 2
    e["factor_calle"] = round(min(3.0, max(1.0, float(e["factor_calle"]) * mediana)), 2)
    e["calibrado"] = {"n": len(ratios), "mediana_ratio": round(mediana, 2)}
    return e


def _m(v):
    if isinstance(v, datetime):
        return v
    return datetime.fromisoformat(str(v).replace("Z", "+00:00"))


# ── las reglas del aviso ────────────────────────────────────────────────────
def ordenes_del_aviso(codigo_oc, orden_principal, marcadas, abiertas):
    """Las OC del viaje: la escaneada siempre, más las marcadas que estén entre las abiertas del proveedor."""
    validas = {str(o.get("orden")) for o in abiertas or []}
    out = [str(orden_principal)]
    for m in marcadas or []:
        m = str(m).strip()
        if m and m in validas and m not in out:
            out.append(m)
    return out


def fusionable(viaje_abierto, ahora, ordenes=None, huella=""):
    """
    Un viaje en camino del mismo proveedor avisado hace menos de FUSION_MIN es el mismo camión… si repite alguna OC o avisa
    desde el mismo teléfono (C9, 29/10): dos avisos con OC distintas desde teléfonos distintos son dos camiones. Sin `ordenes`
    (la regla vieja) solo mira el tiempo.
    """
    if not viaje_abierto or viaje_abierto.get("estado") != "en_camino":
        return False
    if (ahora - _m(viaje_abierto["avisado_en"])).total_seconds() > FUSION_MIN * 60:
        return False
    if ordenes is None:
        return True
    de_viaje = {str(o.get("orden_id")) for o in viaje_abierto.get("ocs") or []}
    if de_viaje & {str(o) for o in ordenes}:
        return True
    return bool(huella) and str(viaje_abierto.get("huella") or "") == str(huella)


def elegir_viaje(abiertos, ocs_declaradas=(), ninguna=False):
    """
    C9: qué viaje en camino cumple el turno de la puerta. Con OC declaradas, el primero (más viejo) que traiga alguna; si el
    chofer dijo que no trae ninguna de las avisadas, ninguno; sin respuesta, el más viejo del proveedor (la regla de antes).
    Devuelve (viaje | None, 'oc' | 'proveedor' | 'ninguno').
    """
    abiertos = [v for v in abiertos or [] if v.get("estado") == "en_camino"]
    if ninguna:
        return None, "ninguno"
    declaradas = {str(o).strip() for o in ocs_declaradas or [] if str(o).strip()}
    if declaradas:
        for v in abiertos:
            if declaradas & {str(o.get("orden_id")) for o in v.get("ocs") or []}:
                return v, "oc"
        return None, "ninguno"
    return (abiertos[0], "proveedor") if abiertos else (None, "ninguno")


def vence_a(fecha, cierre, tz):
    """Cuándo vence un viaje del día: el cierre del almacén + VENCE_TRAS_CIERRE_H (o las 20:00 si no hay cierre)."""
    h = cierre.hour if cierre else 18
    m = cierre.minute if cierre else 0
    return datetime(fecha.year, fecha.month, fecha.day, h, m, tzinfo=tz) + timedelta(hours=VENCE_TRAS_CIERRE_H)


def escapar(s):
    return str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ── el proceso ──────────────────────────────────────────────────────────────
def asegurar_enlaces(alm, almacen, proveedores, rec=None, base_url="", nuevos=None):
    """Al recibir la lista de proveedores del WMS (por HTTP o por el puente DRIVE): un código por cada OC esperada,
    sin marcarla como impresa; los que nacen salen al WMS como copia oc.enlace (y en `nuevos`: {orden: url}).
    Devuelve cuántas OC esperadas se revisaron."""
    n = 0
    for p in proveedores or []:
        if not isinstance(p, dict):
            continue
        for e in p.get("esperadas") or []:
            o = str((e or {}).get("orden") or "").strip() if isinstance(e, dict) else ""
            if re.match(r"^[0-9]{3,20}$", o):
                fila, codigo = alm.oc_enlace_asegurar(o, almacen, str(p.get("id") or ""), "", marcar_impreso=False)
                if codigo:
                    d = copia_enlace(rec, base_url, fila, codigo)
                    if nuevos is not None:
                        nuevos[o] = d["url"]
                n += 1
    return n


class Viajes:
    def __init__(self, alm, par, avisador=None, base_url="", puertas=(), sic=None):
        self.alm = alm
        self.par = par
        self.avisador = avisador
        self.base_url = (base_url or "").rstrip("/")
        self.puertas = list(puertas)
        self.sic = sic                   # para la OC impresa: las líneas completas vienen del SIC (solo SELECT)
        self.existencia = None           # C3: el conteo provisional nace con el aviso (lo pone servicio.py)
        self.rec = None                  # 29/10: las copias oc.enlace hacia el WMS (lo pone servicio.py)

    # el enlace de cada OC (lo pide el WMS al imprimir). 29/10: el código en claro solo cuando nace; si ya existía, el WMS lo tiene en WMS_OC_Enlaces
    def enlaces(self, almacen, ordenes, por=""):
        if str(almacen) not in self.puertas:
            raise ErrorViaje("almacen debe ser una de las puertas: " + ", ".join(self.puertas) + ".")
        out = {}
        for o in ordenes or []:
            o = str(o).strip()
            if not re.match(r"^[0-9]{3,20}$", o):
                continue
            prov = self.alm.proveedor_de_orden(almacen, o)
            fila, codigo = self.alm.oc_enlace_asegurar(o, almacen, (prov or {}).get("proveedor_id") or "", por)
            if codigo:
                d = copia_enlace(self.rec, self.base_url, fila, codigo)
                out[o] = {"codigo": codigo, "url": d["url"], "ruta": "/oc/" + direccion(o, codigo), "nuevo": True, "existente": False}
            else:
                out[o] = {"codigo": None, "url": None, "ruta": None, "nuevo": False, "existente": True}
        return out

    def url(self, orden, codigo):
        return url_enlace(self.base_url, orden, codigo)

    def revocar(self, almacen, orden, por=""):
        """El QR de la OC se filtró: nace otro código (el viejo muere al instante) y el WMS recibe la dirección nueva."""
        if str(almacen) not in self.puertas:
            raise ErrorViaje("almacen debe ser una de las puertas: " + ", ".join(self.puertas) + ".")
        return revocar_enlace(self.alm, self.rec, self.base_url, almacen, orden, por)

    def asegurar_para_esperadas(self, almacen, proveedores):
        """Al recibir la lista de proveedores del WMS por HTTP: un código por cada OC esperada (asegurar_enlaces). Devuelve {orden: url} de los que nacen."""
        nuevos = {}
        asegurar_enlaces(self.alm, almacen, proveedores, rec=self.rec, base_url=self.base_url, nuevos=nuevos)
        return nuevos

    def qr_png(self, orden, codigo, escala=6):
        """El QR del enlace como PNG (segno, ya en el venv): el WMS lo imprime; no sale a internet."""
        import io
        import segno
        buf = io.BytesIO()
        segno.make(self.url(orden, codigo), error="m").save(buf, kind="png", scale=escala, border=2)
        return buf.getvalue()

    def productos_sic(self, orden, tope=15):
        """
        02/11: las líneas de la OC desde el SIC (solo SELECT), con lo que falta por entregar, cuando el WMS no mandó la mercancía de
        esa OC (la lista de esperadas solo lleva las OC dentro de la ventana de días del proveedor). Devuelve (productos, mas).
        """
        if self.sic is None or not getattr(self.sic, "disponible", False):
            return [], 0
        try:
            lineas = self.sic.oc_detalle(orden)
        except Exception:  # noqa: BLE001  (sin respuesta del SIC, sin mercancía)
            return [], 0
        out = []
        for l in lineas or []:
            pend = float(l.get("cantidad") or 0) + float(l.get("oferta") or 0) - float(l.get("recibido") or 0)
            out.append({"articulo": l.get("articulo"), "nombre": l.get("descripcion"), "cantidad": round(pend if pend > 0 else float(l.get("cantidad") or 0), 2), "umb": l.get("umb")})
        return out[:tope], max(0, len(out) - tope)

    def _oc_recibida(self, orden):
        """«Esta orden ya fue recibida»: la OC del SIC está cerrada o no le queda nada pendiente. Sin SIC no se sabe: False."""
        if self.sic is None or not getattr(self.sic, "disponible", False):
            return False
        try:
            lineas = self.sic.oc_detalle(orden)
        except Exception:  # noqa: BLE001  (sin respuesta del SIC, la página normal)
            return False
        if not lineas:
            return False
        if any(str(l.get("estado") or "").strip() and str(l.get("estado") or "").strip() != "Abierta" for l in lineas):
            return True
        return all(float(l.get("cantidad") or 0) + float(l.get("oferta") or 0) - float(l.get("recibido") or 0) <= 0.0001 for l in lineas)

    def para_imprimir(self, codigo, hoy=None):
        """La OC con sus líneas (del SIC si está; si no, lo esperado que mandó el WMS) y el QR inline, para imprimirla desde el WMS."""
        import base64
        p = self.pagina(codigo)
        if not p:
            return None
        lineas, fuente, fecha, prov = [], "esperadas", None, {}
        if self.sic is not None and getattr(self.sic, "disponible", False):
            try:
                for l in self.sic.oc_detalle(p["orden"]):          # 28/10: el detalle completo de la OC, en el orden del SIC, como la hoja del ERP
                    pend = max(0.0, l["cantidad"] + l["oferta"] - l.get("recibido", 0.0))
                    lineas.append({"articulo": l["articulo"], "descripcion": l["descripcion"], "cantidad": l["cantidad"], "oferta": l["oferta"], "cajas": l["cajas"], "umb": l["umb"],
                                   "recibido": l.get("recibido", 0.0), "pendiente": pend})
                    fecha = fecha or l.get("fecha")
                if lineas:
                    fuente = "sic"
                if p.get("proveedor_id"):
                    prov = self.sic.proveedor(p["proveedor_id"]) or {}
            except Exception:  # noqa: BLE001  (sin SIC se imprime con lo esperado)
                lineas, fuente = [], "esperadas"
        if not lineas:
            for x in p.get("productos") or []:
                lineas.append({"articulo": x.get("articulo") or "", "descripcion": x.get("nombre") or "", "cantidad": None, "oferta": None, "cajas": None, "umb": x.get("umb") or "",
                               "recibido": None, "pendiente": x.get("cantidad")})
        fecha_texto = ("%s/%s/%s" % (fecha[8:10], fecha[5:7], fecha[:4])) if fecha and len(fecha) >= 10 else ""
        return dict(p, lineas=lineas, fuente=fuente, rnc=prov.get("rnc") or "", telefonos=prov.get("telefonos") or "", direccion=prov.get("direccion") or "",
                    fecha=fecha, fecha_texto=fecha_texto, empresa=(self.par.empresa() if self.par and hasattr(self.par, "empresa") else {}),
                    url=self.url(p["orden"], p["codigo"]), hoy=(hoy or self.alm.ahora().date()).strftime("%d/%m/%Y"),
                    qr="data:image/png;base64," + base64.b64encode(self.qr_png(p["orden"], p["codigo"], escala=5)).decode("ascii"))

    # la página del chofer
    def pagina(self, codigo, ahora=None):
        """
        Lo que ve el chofer al escanear: la OC, el proveedor, las otras OC abiertas y, si ya avisó hoy, su viaje. `codigo` es
        lo que viene en la dirección: <número de OC>-<código> (29/10); si no tiene esa forma o el código no corresponde a
        esa OC, None (la misma página «no existe», sin decir si la OC existe). `recibida`: la OC ya está cerrada o completa en el SIC.
        """
        par = partir_direccion(codigo)
        if not par:
            return None
        orden, cod = par
        e = self.alm.oc_enlace_por(orden, cod)
        if not e or e.get("anulado_en"):
            return None
        ahora = ahora or self.alm.ahora()
        prov = self.alm.proveedor(e["almacen"], e["proveedor_id"]) if e.get("proveedor_id") else None
        if not prov:
            prov = self.alm.proveedor_de_orden(e["almacen"], e["orden_id"])
        esperadas = (prov or {}).get("esperadas") or []
        if isinstance(esperadas, str):
            try:
                esperadas = json.loads(esperadas)
            except ValueError:
                esperadas = []
        principal = next((x for x in esperadas if str(x.get("orden")) == str(e["orden_id"])), None)
        otras = [x for x in esperadas if str(x.get("orden")) != str(e["orden_id"])]
        productos, mas = (principal or {}).get("productos") or [], (principal or {}).get("mas") or 0
        if not productos:                                   # 02/11: el WMS no mandó la mercancía de esta OC: del SIC
            productos, mas = self.productos_sic(e["orden_id"])
        viaje = self.alm.viaje_abierto_con_oc(e["almacen"], e["orden_id"], ahora.date().isoformat())   # C9: solo el viaje que trae esta OC; el de otro camión del proveedor no es el suyo
        return {"codigo": cod, "ruta": direccion(e["orden_id"], cod), "orden": e["orden_id"], "almacen": e["almacen"], "proveedor_id": (prov or {}).get("proveedor_id") or e.get("proveedor_id") or "",
                "impreso_por": e.get("impreso_por") or "", "recibida": self._oc_recibida(e["orden_id"]),
                "proveedor_nombre": (prov or {}).get("nombre") or "", "productos": productos, "mas": mas,
                "otras": [{"orden": x.get("orden"), "dias": x.get("dias"), "productos": x.get("productos") or [], "mas": x.get("mas") or 0} for x in otras],
                "viaje": self._viaje_json(viaje) if viaje else None, "ubicacion_almacen": self._ubicacion(e["almacen"]) is not None}

    def _ubicacion(self, almacen):
        cfg = self.par.almacen(almacen) if self.par else None
        u = (cfg or {}).get("ubicacion")
        return (u[0], u[1]) if u else None

    def _eta(self):
        return ((self.par.citas() if self.par else {}) or {}).get("eta") or {}

    def avisar(self, codigo, marcadas, lat=None, lon=None, manual=None, huella="", ahora=None):
        """«Voy de camino»: crea el viaje (o lo junta al de hace menos de 30 min) con sus OC y la hora estimada. Devuelve el viaje."""
        p = self.pagina(codigo, ahora)
        if not p:
            raise ErrorViaje("Esta dirección no existe.")
        if p.get("recibida"):
            raise ErrorViaje("Esta orden ya fue recibida.")
        ahora = ahora or self.alm.ahora()
        ordenes = ordenes_del_aviso(codigo, p["orden"], marcadas, p["otras"])
        ubic = ubicacion_valida(lat, lon) if lat is not None and lon is not None else None
        manual_min = OPCIONES_MANUALES.get(str(manual or "").strip()) if manual else None
        llegada, dist, fuente = estimar_llegada(ahora, ubic, self._ubicacion(p["almacen"]), self._eta(), manual_min)
        prov = self.alm.proveedor(p["almacen"], p["proveedor_id"]) or {}
        productos = {str(x.get("orden")): x for x in [dict(o) for o in p["otras"]] + [{"orden": p["orden"], "productos": p["productos"], "mas": p["mas"]}]}
        for o in ordenes:                                   # 02/11: una OC marcada sin mercancía del WMS: sus líneas del SIC
            if not (productos.get(o) or {}).get("productos"):
                pr, mas = self.productos_sic(o)
                if pr:
                    productos[o] = dict(productos.get(o) or {"orden": o}, productos=pr, mas=mas)
        abiertos = self.alm.viajes_abiertos(p["almacen"], p["proveedor_id"], ahora.date().isoformat())
        abierto = next((x for x in abiertos if fusionable(x, ahora, ordenes, huella)), None)     # C9: el mismo camión solo si repite una OC o es el mismo teléfono
        if abierto:
            v = self.alm.viaje_agregar_ocs(abierto["viaje_id"], ordenes, productos, llegada, dist, fuente)
            nuevo = False
        else:
            v = self.alm.viaje_crear({"viaje_id": str(uuid.uuid4()), "almacen": p["almacen"], "proveedor_id": p["proveedor_id"], "proveedor_nombre": prov.get("nombre") or p["proveedor_nombre"],
                                      "fecha": ahora.date().isoformat(), "avisado_en": ahora, "distancia_km": dist, "llegada_estimada": llegada, "estimacion_fuente": fuente,
                                      "estado": "en_camino", "huella": huella, "codigo_origen": p["orden"]}, ordenes, productos)
            nuevo = True
        if nuevo:
            prv = self._provisional(v)
            self._avisar_en_camino(v, prv)
            self._avisar_oficina(v, ordenes)        # etapa 5 (E3): la oficina siempre sabe que viene (D11)
        return dict(v, nuevo=nuevo)

    def _provisional(self, v):
        """C3: el conteo provisional del viaje (sin REC); si no se puede, el viaje sigue igual."""
        if not self.existencia:
            return None
        try:
            return self.existencia.nacer_provisional(v)
        except Exception:  # noqa: BLE001
            log.exception("no nació el conteo provisional del viaje %s", v.get("viaje_id"))
            return None

    def _descartar_provisional(self, viaje_id, motivo):
        if not self.existencia:
            return None
        try:
            return self.existencia.descartar_provisional(viaje_id, motivo)
        except Exception:  # noqa: BLE001
            log.exception("no se descartó el provisional del viaje %s", viaje_id)
            return None

    def cancelar(self, codigo, por="chofer", ahora=None):
        p = self.pagina(codigo, ahora)
        if not p or not p.get("viaje") or p["viaje"]["estado"] != "en_camino":
            raise ErrorViaje("No hay un aviso en camino que cancelar.")
        self.alm.viaje_mover(p["viaje"]["viaje_id"], "cancelado", cancelado_por=por)
        self._cerrar_aviso(p["viaje"]["viaje_id"], por, "cancelar", "Aviso cancelado por %s." % por)
        self._descartar_provisional(p["viaje"]["viaje_id"], "viaje cancelado por el chofer")
        return self.alm.viaje(p["viaje"]["viaje_id"])

    def cancelar_por_id(self, viaje_id, perfil):
        v = self.alm.viaje(viaje_id)
        if not v or v["estado"] != "en_camino":
            raise ErrorViaje("Ese viaje ya no está en camino.")
        self.alm.viaje_mover(viaje_id, "cancelado", cancelado_por=str(perfil.get("usuario_id") or "encargado"))
        self._cerrar_aviso(viaje_id, perfil.get("usuario_id"), "cancelar", "Aviso cancelado por %s." % escapar(perfil.get("nombre") or "el encargado"))
        self._descartar_provisional(viaje_id, "viaje cancelado por %s" % (perfil.get("nombre") or "el encargado"))
        return self.alm.viaje(viaje_id)

    # el turno del QR de la puerta cumple el viaje
    def cumplir_con_turno(self, turno):
        """
        El turno cumple un viaje en camino del mismo proveedor y almacén ese día. C9 (29/10): si el chofer declaró en la puerta
        qué OC trae, el viaje que contiene alguna (el más viejo si hay varios); si dijo que no trae ninguna de las avisadas,
        ninguno; sin respuesta, el más viejo del proveedor, como antes. Devuelve el viaje ligado o None.
        """
        if not turno.get("proveedor_id"):
            return None
        abiertos = self.alm.viajes_abiertos(turno["almacen"], turno["proveedor_id"], turno["fecha"])
        v, como = elegir_viaje(abiertos, turno.get("ocs_declaradas") or [], bool(turno.get("sin_oc_declarada")))
        if not v:
            return None
        return self._ligar(v, turno, "puerta:" + como)

    def _ligar(self, v, turno, ligado_por):
        self.alm.viaje_mover(v["viaje_id"], "llego", turno_id=turno["id"], ligado_por=ligado_por)
        self.alm.turno_poner_viaje(turno["id"], v["viaje_id"])
        self._cerrar_aviso(v["viaje_id"], "sistema", "llego", "Llegó: turno %s a las %s." % (turno.get("numero"), str(turno.get("llegada") or "")[11:16]))
        return self.alm.viaje(v["viaje_id"])

    def en_camino_de(self, almacen, proveedor_id, fecha):
        """C9: lo que la puerta necesita para preguntar «¿qué OC trae?»: por viaje en camino del proveedor ese día, sus OC y la hora del aviso (sin ids)."""
        return [{"ordenes": [o["orden_id"] for o in v.get("ocs") or []], "avisado_hora": _m(v["avisado_en"]).strftime("%H:%M")}
                for v in self.alm.viajes_abiertos(almacen, proveedor_id, fecha)]

    def alternativas(self, turno, proveedor_id=None):
        """C9: los viajes en camino del proveedor ese día, para que el encargado corrija cuál cumple el turno."""
        pid = proveedor_id or turno.get("proveedor_id")
        if not pid:
            return []
        return [self._viaje_json(v) for v in self.alm.viajes_abiertos(turno["almacen"], pid, turno["fecha"])]

    def reasignar(self, turno, viaje_id, perfil):
        """
        C9: el encargado dice qué viaje cumple este turno (o ninguno, con viaje_id vacío) antes de crear la REC. El viaje que
        tenía vuelve a «en camino» (otro camión puede cumplirlo); el elegido queda «llegó» con este turno y ligado_por = quien
        lo decidió. Devuelve el viaje ligado o None.
        """
        actual = turno.get("viaje_id")
        nuevo = None
        if viaje_id:
            nuevo = self.alm.viaje(viaje_id)
            if not nuevo or nuevo["almacen"] != turno["almacen"] or nuevo["fecha"] != turno["fecha"]:
                raise ErrorViaje("Ese viaje no es de este almacén y este día.")
            if nuevo["viaje_id"] == actual:
                return nuevo
            if nuevo["estado"] != "en_camino":
                raise ErrorViaje("Ese viaje ya no está en camino.")
        if actual:
            self.alm.viaje_desligar(actual)
            self.alm.turno_poner_viaje(turno["id"], None)
            log.info("turno %s: el viaje %s vuelve a en camino (lo corrigió %s)", turno.get("numero"), actual, perfil.get("usuario_id"))
        if not nuevo:
            return None
        return self._ligar(nuevo, turno, str(perfil.get("usuario_id") or "encargado"))

    # los viajes que vencen (hilo de tareas, cada hora)
    def vencer(self, ahora=None):
        ahora = ahora or self.alm.ahora()
        n = 0
        for v in self.alm.viajes_en_camino():
            cfg = self.par.almacen(v["almacen"]) if self.par else None
            fecha = datetime.fromisoformat(v["fecha"]).date()
            if ahora >= vence_a(fecha, (cfg or {}).get("cierre"), ahora.tzinfo):
                self.alm.viaje_mover(v["viaje_id"], "vencido")
                self._cerrar_aviso(v["viaje_id"], "sistema", "vencido", "No llegó: el aviso venció.")
                self._descartar_provisional(v["viaje_id"], "viaje vencido: el camión no llegó")
                if self.avisador:                   # etapa 5 (E3): «no llegó» es una excepción de etapa: a Compras, con [Ver] a la ficha de oficina
                    try:
                        self.avisador.emitir("etapa.excepcion", "viaje", v["viaje_id"], v["almacen"], M.etapa_no_llego(v),
                                             [{"texto": "Ver", "accion": "ver_oficina_viaje", "datos": v["viaje_id"]}], datos={"que": "no_llego", "avisado_en": str(v.get("avisado_en") or "")})
                    except Exception:  # noqa: BLE001
                        pass
                n += 1
        return n

    def del_dia(self, almacen, fecha):
        return [self._viaje_json(v) for v in self.alm.viajes_del_dia(almacen, fecha)]

    def ver(self, viaje_id):
        v = self.alm.viaje(viaje_id)
        return self._viaje_json(v) if v else None

    def _viaje_json(self, v):
        if not v:
            return None
        out = dict(v)
        for k in ("avisado_en", "llegada_estimada", "llego_en", "vencido_en", "cancelado_en"):
            if isinstance(out.get(k), datetime):
                out[k] = out[k].isoformat(timespec="seconds")
        out["ordenes"] = [o["orden_id"] for o in v.get("ocs") or []]
        out["avisado_hora"] = _m(v["avisado_en"]).strftime("%H:%M") if v.get("avisado_en") else ""
        out["llegada_hora"] = _m(v["llegada_estimada"]).strftime("%H:%M") if v.get("llegada_estimada") else None
        out["conteo"] = None
        if self.existencia:
            try:
                prv = self.existencia.provisional_de_viaje(v["viaje_id"])
                if prv:
                    out["conteo"] = {"conteo_id": prv["conteo_id"], "estado": prv["estado"], "asignado_a": prv.get("asignado_a"), "lineas": len(prv.get("lineas") or []),
                                     "contadas": sum(1 for l in prv.get("lineas") or [] if l.get("fisico_total") is not None), "heredado_por": prv.get("heredado_por"),
                                     "descartado_motivo": prv.get("descartado_motivo")}
            except Exception:  # noqa: BLE001
                out["conteo"] = None
        return out

    def _avisar_en_camino(self, v, prv=None):
        if not self.avisador:
            return None
        if not prv:                             # etapa 5 (D11): sin mercancía que contar no se avisa al almacén (la oficina sí recibe la etapa)
            return None
        botones = [{"texto": "Contar ahora", "accion": "tomar", "datos": prv["conteo_id"]}, {"texto": "Ver", "accion": "verviaje", "datos": v["viaje_id"]}]
        try:
            return self.avisador.emitir("viaje.en_camino", "viaje", v["viaje_id"], v["almacen"], M.contar_antes({"proveedor_nombre": v.get("proveedor_nombre")}, len(prv.get("lineas") or []), v),
                                        botones, regla={"rol": "ALMACEN"},
                                        datos={"proveedor": v.get("proveedor_nombre"), "ordenes": [o["orden_id"] for o in v.get("ocs") or []], "conteo_provisional": (prv or {}).get("conteo_id")})
        except Exception:  # noqa: BLE001  (el aviso nunca le quita el viaje al chofer)
            return None

    def _avisar_oficina(self, v, ordenes):
        """Etapa 5 (E3): «viene al 101» a la oficina, siempre (D11: aunque no haya nada que contar en el almacén)."""
        if not self.avisador:
            return None
        try:
            eid, _n = self.avisador.emitir("etapa.en_camino", "viaje", v["viaje_id"], v["almacen"], M.etapa_en_camino(v, [str(o) for o in (ordenes or [])], v["almacen"]),
                                           [{"texto": "Ver", "accion": "ver_oficina_viaje", "datos": v["viaje_id"]}], datos={"ordenes": [str(o) for o in (ordenes or [])]})
            return eid
        except Exception:  # noqa: BLE001  (el aviso nunca le quita el viaje al chofer)
            return None

    def _cerrar_aviso(self, viaje_id, por, accion, edicion):
        if not self.avisador or not getattr(self.avisador, "av", None):
            return
        try:
            for e in self.avisador.av.eventos_abiertos(entidad="viaje", entidad_id=viaje_id):
                self.avisador.atender(e["evento_id"], str(por or "sistema"), accion, edicion)
        except Exception:  # noqa: BLE001
            pass
