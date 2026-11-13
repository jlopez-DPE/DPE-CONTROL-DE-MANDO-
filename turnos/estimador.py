# -*- coding: utf-8 -*-
"""
estimador.py - «Le podemos atender a las HH:MM aprox.» Funciones puras, sin reloj ni base.

Cómo se calcula (plan del corte 1.1, sección 2, con D13 del 15/10/2026):

  1. La duración de cada camión: la mediana general de duraciones.json; la del proveedor
     si tiene 5 o más casos y se aparta más de 15 min; y, si se conoce el tamaño (unidades
     pendientes del proveedor), la menor entre esa y la de la escalera por unidades.
  2. Un «muelle» por unidad de capacidad (1, configurable a 2). El que está en atención
     ocupa el suyo hasta su salida; sin salida, hasta atencion_inicio + duración (mínimo
     5 min por delante). Los que esperan toman, en orden, el muelle que se libera antes.
  3. Almuerzo: si el inicio cae dentro, se corre al final (y el muelle también).
     Apertura (16/10/2026): la estimación empieza en el máximo entre la apertura y la hora
     actual; pero si ya hay un camión en atención antes de abrir (la carga de los camiones
     propios terminó temprano), la cola se calcula desde esa atención, no desde la apertura.
     Antes de abrir, la página lo dice (antes_de_apertura).
  4. Redondeo hacia arriba (10 min por omisión).
  5. Cierre: si la hora estimada pasa del cierre, el turno se da igual y se marca
     fuera_de_horario (D13). Solo con negar_fuera_de_horario encendido se niega.
     Sábados, domingos y feriados: igual, con motivo dia_sin_recepcion.

La duración de arranque viene de las horas que Logística teclea a mano (llegada a salida)
y es pesimista; recalibrar.py la reemplaza con turnos completos.
"""
import re
from datetime import date, datetime, time, timedelta

MINIMO_RESTANTE_MIN = 5
PROVEEDOR_MUESTRA = 5
PROVEEDOR_DIFERENCIA_MIN = 15
ESTADOS_EN_COLA = ("espera", "atencion")


def _nombre(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().upper()


def duracion_turno(duraciones, proveedor=None, unidades=None, almacen=None):
    """
    (minutos, fuente). fuente: 'general', 'proveedor', 'tamaño' o None si no hay duraciones.
    `proveedor` es el nombre (como lo escribe el WMS en la REC); `unidades`, las pendientes del
    proveedor en ese almacén, si el WMS las mandó.
    """
    if not duraciones:
        return None, None
    general = ((duraciones.get("minutos_general") or {}).get("mediana"))
    if general is None:
        return None, None
    minutos, fuente = float(general), "general"
    if proveedor:
        buscado = _nombre(proveedor)
        for nombre, d in (duraciones.get("por_proveedor") or {}).items():
            if _nombre(nombre) == buscado and (d.get("n") or 0) >= PROVEEDOR_MUESTRA and d.get("mediana") is not None:
                if abs(float(d["mediana"]) - minutos) > PROVEEDOR_DIFERENCIA_MIN:
                    minutos, fuente = float(d["mediana"]), "proveedor"
                break
    if unidades is not None and unidades >= 0:
        por_tramo = duraciones.get("por_tramo_unidades") or []
        tramos = duraciones.get("tramos_unidades") or []
        for t, medida in zip(tramos, por_tramo):
            hasta = t.get("hasta")
            if unidades >= (t.get("desde") or 0) and (hasta is None or unidades <= hasta) and medida.get("mediana") is not None:
                if float(medida["mediana"]) < minutos:
                    minutos, fuente = float(medida["mediana"]), "tamaño"
                break
    return minutos, fuente


def es_dia_sin_recepcion(fecha, cfg):
    return fecha.weekday() in (cfg.get("dias_sin_recepcion") or set()) or fecha in (cfg.get("feriados") or set())


def siguiente_dia_habil(fecha, cfg):
    d = fecha + timedelta(days=1)
    for _ in range(400):
        if not es_dia_sin_recepcion(d, cfg):
            return d
        d += timedelta(days=1)
    return d


def redondear_arriba(momento, minutos):
    if not minutos or minutos <= 1:
        return momento.replace(second=0, microsecond=0) + (timedelta(minutes=1) if momento.second or momento.microsecond else timedelta())
    base = momento.replace(second=0, microsecond=0)
    sobra = (base.minute % minutos, momento.second, momento.microsecond)
    if sobra == (0, 0, 0):
        return base
    return base + timedelta(minutes=minutos - base.minute % minutos)


def _en(fecha, hora_, tz):
    return datetime.combine(fecha, hora_, tzinfo=tz)


def _ajustar(inicio, cfg):
    """Almuerzo y apertura: un inicio dentro del almuerzo se corre a su fin; antes de abrir, a la apertura."""
    tz = inicio.tzinfo
    apertura = cfg.get("apertura")
    if apertura and inicio.time() < apertura:
        inicio = _en(inicio.date(), apertura, tz)
    almuerzo = cfg.get("almuerzo")
    if almuerzo:
        ini, fin = _en(inicio.date(), almuerzo[0], tz), _en(inicio.date(), almuerzo[1], tz)
        if ini <= inicio < fin:
            inicio = fin
    return inicio


def estimar(cola, ahora, cfg, duracion_nuevo):
    """
    cola: turnos del almacén de hoy en espera o atención, cada uno con
          {estado, llegada, atencion_inicio, salida, duracion_min}. El orden lo pone esta función.
    ahora: datetime con zona.
    cfg: lo que devuelve Parametros.almacen(): apertura, cierre, almuerzo, capacidad,
         negar_fuera_de_horario, feriados, dias_sin_recepcion, redondeo_min. None = sin parámetros.
    duracion_nuevo: minutos del camión que llega (duracion_turno), o None si no hay duraciones.

    Devuelve un dict:
      delante, hora (datetime o None), fuera_de_horario, motivo ('cierre' | 'dia_sin_recepcion' | None),
      sin_turno (solo con el interruptor), vuelva (date o None), sin_hora_motivo (texto o None),
      antes_de_apertura (llegó antes de abrir y nadie está en atención), apertura (time o None).
    """
    cfg = cfg or {}
    en_atencion = [t for t in cola if t.get("estado") == "atencion"]
    en_espera = sorted([t for t in cola if t.get("estado") == "espera"], key=lambda t: (t.get("llegada") or ahora, t.get("numero") or 0))
    apertura = cfg.get("apertura")
    antes = bool(apertura and not en_atencion and ahora.time() < apertura)
    r = {"delante": len(en_atencion) + len(en_espera), "hora": None, "fuera_de_horario": False, "motivo": None,
         "sin_turno": False, "vuelva": None, "sin_hora_motivo": None, "antes_de_apertura": antes, "apertura": apertura}
    if en_atencion and cfg:
        # Ya están recibiendo: la apertura no corre a nadie; la cola sale de la atención en curso.
        cfg = dict(cfg, apertura=None)
    negar = bool(cfg.get("negar_fuera_de_horario"))
    if es_dia_sin_recepcion(ahora.date(), cfg):
        r.update(fuera_de_horario=True, motivo="dia_sin_recepcion", vuelva=siguiente_dia_habil(ahora.date(), cfg), sin_turno=negar)
    if duracion_nuevo is None:
        r["sin_hora_motivo"] = "sin duraciones"
        return r
    if not cfg:
        r["sin_hora_motivo"] = "sin parámetros del almacén"
        return r
    capacidad = max(1, int(cfg.get("capacidad") or 1))
    libres = [ahora] * capacidad
    for t in en_atencion:
        dur = timedelta(minutes=float(t.get("duracion_min") or duracion_nuevo))
        if t.get("salida"):
            fin = t["salida"]
        else:
            ini = t.get("atencion_inicio") or ahora
            fin = max(ini + dur, ahora + timedelta(minutes=MINIMO_RESTANTE_MIN))
        k = libres.index(min(libres))
        libres[k] = max(libres[k], fin)
    for t in en_espera:
        k = libres.index(min(libres))
        inicio = _ajustar(max(libres[k], ahora), cfg)
        libres[k] = inicio + timedelta(minutes=float(t.get("duracion_min") or duracion_nuevo))
    inicio = _ajustar(max(min(libres), ahora), cfg)
    inicio = redondear_arriba(inicio, int(cfg.get("redondeo_min") or 10))
    r["hora"] = inicio
    cierre = cfg.get("cierre")
    if cierre and (inicio.date() > ahora.date() or inicio.time() >= cierre):
        r["fuera_de_horario"] = True
        r["motivo"] = r["motivo"] or "cierre"
        if negar:
            r["sin_turno"] = True
            r["vuelva"] = r["vuelva"] or siguiente_dia_habil(ahora.date(), cfg)
    return r


def texto_para_chofer(r):
    """La frase de la página, según el resultado de estimar(). Sin la hora estimada desde el 28/10: esa es para el almacén."""
    if r.get("sin_turno"):
        return "Hoy ya no alcanzamos a atenderle. Vuelva el %s." % r["vuelva"].strftime("%d/%m")
    partes = []
    if r.get("antes_de_apertura") and r.get("apertura"):
        partes.append("La recepción de proveedores empieza después de la carga de nuestros camiones, normalmente a partir de las %s."
                      % r["apertura"].strftime("%H:%M"))
    # 28/10: la hora estimada ya no se le dice al chofer (condiciona y crea problemas si no se cumple); es para el almacén.
    if r.get("fuera_de_horario"):
        partes.append("Puede que hoy no alcancemos a atenderle; el encargado le confirmará.")
    return " ".join(partes)


__all__ = ["duracion_turno", "estimar", "es_dia_sin_recepcion", "siguiente_dia_habil", "redondear_arriba", "texto_para_chofer",
           "date", "time"]
