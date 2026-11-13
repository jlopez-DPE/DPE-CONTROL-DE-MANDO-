# -*- coding: utf-8 -*-
"""
control_ajustes.py - Lo que las reglas de ajustes, prestamos y registro atrasado
necesitan decidir, como funciones puras.

  auditable(obs, clase)   ¿se puede ir a comprobar lo que dice el ajuste? Es el
                          _expAuditable del Expediente (Controller_Expediente.js),
                          sobre el lector de observaciones de src/lectura.py.
  citas(obs)              el conteo, el documento y el hallazgo (H38-0012) que cita.
  es_provisional(obs)     «provisional», «temporal», «hasta corregir»… (src/ajustes.py)
  contraparte(obs)        de quien es el prestamo: el ERP no tiene campo.
  saldo_fifo(movs, hasta) el saldo neto de prestamos en dinero, con antiguedad FIFO.
  clasificar_retro(...)   registrado despues de la foto de su semana, o con atraso.

Nada de esto toca la base ni el ERP.
"""
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from src import lectura   # noqa: E402

TOMA_FISICA = {8, 9}                 # el ERP no guarda motivo en ellas: no se juzgan
MANUALES = (17, 18, 19)              # ajustes que alguien decide y escribe
PALABRAS_MIN = 6                     # con menos palabras que digan algo, es una plantilla
VACIAS = set(("de del la las el los en para por al y con se que un una unos unas lo le les su sus es fue ya mas como este "
              "esta esto son hay ajuste ajustes ajustar entrada salida mercancia almacen inventario sistema positivo negativo "
              "producto productos articulo articulos movimiento existencia").split())
PROVISIONAL = re.compile(r"provisional|provicional|temporal|pendiente|hasta corregir|hasta que|mientras", re.IGNORECASE)
HALLAZGO = re.compile(r"\bH\d{2}-\d{4}\b")


def sin_acentos(t):
    t = str(t or "").lower().replace("ñ", "\x00")
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return t.replace("\x00", "ñ")


def auditable(obs, clase):
    """(True | False | None, motivo). None = no aplica (toma fisica)."""
    if int(clase or 0) in TOMA_FISICA:
        return None, "toma física: el ERP no guarda motivo"
    t = str(obs or "").strip()
    if not t:
        return False, "sin observación"
    claims = lectura.extraer(t)
    if lectura.tiene_origen(claims):
        return True, "cita el conteo o documento de origen"
    if any(c["tipo"] in ("cita_articulo", "responsable") for c in claims):
        return True, "nombra el artículo o al responsable"
    n = len([w for w in re.findall(r"[a-zñ]{3,}|\d+", sin_acentos(t)) if w not in VACIAS])
    if n >= PALABRAS_MIN:
        return True, "explica con detalle"
    return False, "plantilla: no cita origen ni explica"


def citas(obs):
    t = str(obs or "")
    claims = lectura.extraer(t)
    h = HALLAZGO.search(t)
    return {"conteo": next((c["valor"] for c in claims if c["tipo"] == "cita_conteo_wms"), None),
            "documento": next((c["valor"] for c in claims if c["tipo"] == "cita_documento"), None),
            "hallazgo": h.group(0) if h else None,
            "tipos": sorted({c["tipo"] for c in claims})}


def es_provisional(obs):
    return bool(PROVISIONAL.search(str(obs or "")))


def contraparte(obs):
    """El ERP no tiene campo de contraparte; la observacion la nombra de seis maneras."""
    t = sin_acentos(obs)
    if re.search(r"desech|\bs\.?\s?m\b", t):
        return "DESECHABLES SM"
    return "SIN IDENTIFICAR"


def saldo_fifo(movs, hasta):
    """
    movs: [(fecha, clase 15|16, rd)]. Una salida en prestamo (15) es dinero que
    nos deben; una entrada (16), que debemos. Una cancela a la otra aunque sea
    otro producto y otra fecha: lo que se controla es el saldo neto, y su
    antiguedad es la del tramo mas viejo que sigue vivo (FIFO).
    Devuelve (saldo, dias_del_mas_viejo, cola).
    """
    cola = []
    for f, clase, rd in sorted(movs, key=lambda m: (m[0], m[1])):
        if f > hasta:
            continue
        x = float(rd) if int(clase) == 15 else -float(rd)
        while cola and abs(x) > 0.005 and (cola[0][1] > 0) != (x > 0):
            f0, y = cola[0]
            if abs(y) > abs(x):
                cola[0] = (f0, y + x)
                x = 0.0
            else:
                x += y
                cola.pop(0)
        if abs(x) > 0.005:
            cola.append((f, x))
    tot = sum(y for _, y in cola)
    viejo = max(((hasta - f0).days for f0, _ in cola), default=0)
    return round(tot, 2), viejo, cola


def clasificar_retro(fecha, registrado_ts, foto_ts_semana, habiles, dias=1):
    """
    'REABRE' si se registro despues de la foto de corte de la semana de su
    fecha (entra a una semana que ya se dictamino); 'ATRASO' si se registro con
    mas de `dias` habiles de atraso; None si esta al dia.
    """
    if registrado_ts is None or fecha is None:
        return None
    if foto_ts_semana is not None and registrado_ts > foto_ts_semana:
        return "REABRE"
    if habiles(fecha, registrado_ts.date()) > dias:
        return "ATRASO"
    return None


def familia(prefijo, subclase, es_rubro, articulo):
    """La familia de un cruce: la subclase si agrupa de verdad; si es un rubro, el prefijo de seis."""
    if subclase and not es_rubro:
        return "S" + str(subclase).strip()
    return "P" + (str(prefijo or "").strip() or str(articulo)[:6])
