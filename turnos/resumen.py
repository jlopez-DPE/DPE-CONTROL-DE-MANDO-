# -*- coding: utf-8 -*-
"""
resumen.py - El resumen diario de la recepción (corte 2, F6; plan, sección 7: `resumen.diario`).

Reglas puras:
    toca_enviar(ahora, hora, ultimo, dias_sin_recepcion, hubo_actividad)  -> bool
    armar(fecha, por_almacen, abiertos)  -> {"texto": para Telegram, "html": para el correo}

El proceso (ResumenDiario) junta los datos del día (turnos, REC, conteos, diferencias, entregas, no
esperados) y lo que sigue abierto, y lo emite a las 18:30 (avisos.json: resumen_diario_hora) una sola
vez por día: por correo a las funciones compras y contabilidad (y al rol FINANZAS), por Telegram a la
función aprobador_ajustes (y al rol GERENCIA). En desarrollo el correo queda en turnos/datos/salida/ y
además se guarda resumen_<fecha>.html.
"""
import html as H
import logging
from datetime import datetime, time as dtime, timedelta
from pathlib import Path

import identidad as I

log = logging.getLogger("turnos.resumen")
CLAVE_META = "resumen_diario_ultimo"
HORA_POR_OMISION = "18:30"

CAMPOS_DIA = ("turnos", "atendidos", "cancelados", "me_voy", "en_espera", "rec_creadas", "conteos", "recuentos", "menores", "mayores",
              "recibidas", "incompletas", "sobrantes", "no_esperados")
CAMPOS_ABIERTOS = ("diferencias_por_decidir", "ajustes_por_aprobar", "ajustes_sin_referencia", "investigaciones", "investigaciones_vencidas",
                   "sobrantes_retenidos", "no_esperados_pendientes", "recs_sin_recibir", "rd_abierto", "entradas_pendientes")


def dia_vacio():
    return {c: 0 for c in CAMPOS_DIA}


def abiertos_vacios():
    return {c: 0 for c in CAMPOS_ABIERTOS}


def hora_de(texto):
    try:
        h, m = str(texto or HORA_POR_OMISION).split(":")
        return dtime(int(h), int(m))
    except (ValueError, TypeError):
        return dtime(18, 30)


def toca_enviar(ahora, hora, ultimo, dias_sin_recepcion=(), hubo_actividad=False):
    """
    A la hora configurada, una vez por día. Los días sin recepción (sábado y domingo en almacenes.json) solo si
    hubo actividad. `ultimo` es la fecha ISO del último resumen enviado (meta).
    """
    if ahora.time() < hora:
        return False
    if ultimo == ahora.date().isoformat():
        return False
    if ahora.weekday() in set(dias_sin_recepcion or ()) and not hubo_actividad:
        return False
    return True


def hubo_actividad(por_almacen):
    return any(any(v for k, v in d.items() if k != "en_espera") for d in por_almacen.values())


def _rd(x):
    return "{:,.0f}".format(float(x or 0))


def _linea_almacen(alm, d):
    partes = []
    if d["turnos"]:
        partes.append("%d turno%s (%d atendido%s%s)" % (d["turnos"], "s" if d["turnos"] != 1 else "", d["atendidos"], "s" if d["atendidos"] != 1 else "",
                                                       (", %d cancelado%s" % (d["cancelados"], "s" if d["cancelados"] != 1 else "")) if d["cancelados"] else ""))
    if d["rec_creadas"]:
        partes.append("%d REC" % d["rec_creadas"])
    if d["conteos"] or d["recuentos"]:
        partes.append("%d conteo%s%s" % (d["conteos"], "s" if d["conteos"] != 1 else "", (" y %d recuento%s" % (d["recuentos"], "s" if d["recuentos"] != 1 else "")) if d["recuentos"] else ""))
    if d["mayores"] or d["menores"]:
        partes.append("%d diferencia%s mayor%s, %d menor%s" % (d["mayores"], "s" if d["mayores"] != 1 else "", "es" if d["mayores"] != 1 else "", d["menores"], "es" if d["menores"] != 1 else ""))
    if d["recibidas"]:
        partes.append("%d recibida%s%s%s" % (d["recibidas"], "s" if d["recibidas"] != 1 else "",
                                             (", %d incompleta%s" % (d["incompletas"], "s" if d["incompletas"] != 1 else "")) if d["incompletas"] else "",
                                             (", %d con sobrante" % d["sobrantes"]) if d["sobrantes"] else ""))
    if d["no_esperados"]:
        partes.append("%d no esperado%s" % (d["no_esperados"], "s" if d["no_esperados"] != 1 else ""))
    if d["en_espera"]:
        partes.append("%d en espera al cierre" % d["en_espera"])
    return "%s · %s" % (alm, " · ".join(partes) if partes else "sin movimiento")


def _lineas_abiertos(a):
    lineas = []
    if a["diferencias_por_decidir"]:
        lineas.append("%d diferencia%s por decidir" % (a["diferencias_por_decidir"], "s" if a["diferencias_por_decidir"] != 1 else ""))
    if a["ajustes_por_aprobar"]:
        lineas.append("%d ajuste%s por aprobar (gerencia)" % (a["ajustes_por_aprobar"], "s" if a["ajustes_por_aprobar"] != 1 else ""))
    if a["ajustes_sin_referencia"]:
        lineas.append("%d ajuste%s sin referencia del SIC" % (a["ajustes_sin_referencia"], "s" if a["ajustes_sin_referencia"] != 1 else ""))
    if a["investigaciones"]:
        lineas.append("%d investigaci%s abierta%s%s" % (a["investigaciones"], "ones" if a["investigaciones"] != 1 else "ón", "s" if a["investigaciones"] != 1 else "",
                                                       (" (%d vencida%s)" % (a["investigaciones_vencidas"], "s" if a["investigaciones_vencidas"] != 1 else "")) if a["investigaciones_vencidas"] else ""))
    if a["sobrantes_retenidos"]:
        lineas.append("%d sobrante%s retenido%s (Compras decide)" % (a["sobrantes_retenidos"], "s" if a["sobrantes_retenidos"] != 1 else "", "s" if a["sobrantes_retenidos"] != 1 else ""))
    if a["no_esperados_pendientes"]:
        lineas.append("%d no esperado%s sin autorizar (Compras)" % (a["no_esperados_pendientes"], "s" if a["no_esperados_pendientes"] != 1 else ""))
    if a["recs_sin_recibir"]:
        lineas.append("%d REC sin recibir" % a["recs_sin_recibir"])
    if a.get("entradas_pendientes"):
        lineas.append("%d REC recibida%s sin entrada en el ERP (Compras)" % (a["entradas_pendientes"], "" if a["entradas_pendientes"] == 1 else "s"))
    if a["rd_abierto"]:
        lineas.append("RD$ %s en diferencias abiertas" % _rd(a["rd_abierto"]))
    return lineas


def armar(fecha, por_almacen, abiertos):
    """fecha: date. por_almacen: {almacen: dia}. abiertos: dict. Devuelve {texto, html, asunto}."""
    ddmm = fecha.strftime("%d/%m")
    almacenes = sorted(por_almacen)
    texto = ["<b>Resumen del día</b> · %s" % ddmm]
    for alm in almacenes:
        texto.append(_linea_almacen(alm, por_almacen[alm]))
    ab = _lineas_abiertos(abiertos)
    texto.append("Abierto: " + (" · ".join(ab) if ab else "nada"))
    filas = "".join("<tr><td>%s</td>%s</tr>" % (H.escape(str(alm)), "".join("<td style='text-align:right'>%s</td>" % por_almacen[alm][c] for c in CAMPOS_DIA)) for alm in almacenes)
    cab = "".join("<th>%s</th>" % H.escape(c.replace("_", " ")) for c in CAMPOS_DIA)
    html = ("<!doctype html><meta charset='utf-8'><title>Resumen de recepción %s</title>"
            "<div style='font-family:Segoe UI,Arial,sans-serif;font-size:14px;color:#1b2430'>"
            "<h2 style='color:#0b3d91;margin:0 0 6px'>Resumen de recepción · %s</h2>"
            "<p>Lo que pasó hoy en cada almacén y lo que sigue abierto. Lo genera el servicio de recepción a las %s.</p>"
            "<table style='border-collapse:collapse;font-size:12px'><thead><tr style='background:#e8eef9'><th>almacén</th>%s</tr></thead><tbody>%s</tbody></table>"
            "<h3 style='margin:14px 0 4px'>Sigue abierto</h3>%s"
            "<p style='color:#666;font-size:12px'>Los detalles están en la mini app: diferencias, investigaciones, llegadas y la REC de cada caso.</p></div>"
            % (ddmm, fecha.strftime("%d/%m/%Y"), datetime.now().strftime("%H:%M"), cab, filas,
               ("<ul>" + "".join("<li>%s</li>" % H.escape(l) for l in ab) + "</ul>") if ab else "<p>Nada abierto.</p>"))
    html = html.replace("<td>", "<td style='border:1px solid #cfd6e4;padding:3px 6px'>").replace("<th>", "<th style='border:1px solid #cfd6e4;padding:3px 6px'>")
    return {"texto": "\n".join(texto), "html": html, "asunto": "Resumen de recepción · %s" % ddmm}


class ResumenDiario:
    """El proceso: junta los datos, decide si toca y emite."""

    def __init__(self, alm, par, rec, ids, avisador, carpeta_salida=None):
        self.alm, self.par, self.rec, self.ids, self.avisador = alm, par, rec, ids, avisador
        self.carpeta = Path(carpeta_salida) if carpeta_salida else None

    def hora(self):
        return hora_de(self.par.resumen_diario_hora())

    def datos(self, fecha):
        """Los datos del día `fecha` (date): por almacén y lo abierto. Turnos del almacén y REC del esquema rec."""
        almacenes = sorted(str(a) for a in (self.par.almacenes().get("almacenes") or {}).keys()) or ["101", "202", "203"]
        inicio = datetime.combine(fecha, dtime(0, 0), tzinfo=self.alm.ahora().tzinfo)
        fin = inicio + timedelta(days=1)
        por_alm = {a: dia_vacio() for a in almacenes}
        for a in almacenes:
            for t in self.alm.turnos_del_dia(a, fecha.isoformat()):
                d = por_alm[a]
                d["turnos"] += 1
                if t.get("estado_cola") == "atendido":
                    d["atendidos"] += 1
                elif t.get("estado_cola") == "cancelado" or t.get("cancelado_por"):
                    d["cancelados"] += 1
                    if t.get("cancelado_por") == "chofer":
                        d["me_voy"] += 1
                elif t.get("estado_cola") in ("espera", "atencion"):
                    d["en_espera"] += 1
        rec_dia, abiertos = self.rec.datos_resumen(inicio, fin, almacenes)
        for a, d in rec_dia.items():
            if a in por_alm:
                por_alm[a].update({k: v for k, v in d.items() if k in CAMPOS_DIA})
        ab = abiertos_vacios()
        ab.update({k: v for k, v in abiertos.items() if k in CAMPOS_ABIERTOS})
        return por_alm, ab

    def correr_si_toca(self, ahora=None):
        """Lo llama el hilo de tareas cada minuto. Devuelve None si no tocaba, o {evento_ids, destinatarios}."""
        ahora = ahora or self.alm.ahora()
        ultimo = self.alm.meta_leer(CLAVE_META)
        if ahora.time() < self.hora() or ultimo == ahora.date().isoformat():
            return None
        por_alm, ab = self.datos(ahora.date())
        if not toca_enviar(ahora, self.hora(), ultimo, self.par.almacenes().get("dias_sin_recepcion") or (), hubo_actividad(por_alm)):
            self.alm.meta_poner(CLAVE_META, ahora.date().isoformat())      # día sin recepción y sin actividad: no se manda, pero se da por hecho
            return None
        return self.emitir(ahora.date(), por_alm, ab)

    def emitir(self, fecha, por_alm, ab):
        r = armar(fecha, por_alm, ab)
        perfiles = self.ids.perfiles()
        correo = {p["usuario_id"]: p for regla in ({"funcion": "compras"}, {"funcion": "contabilidad"}, {"rol": "FINANZAS"})
                  for p in I.destinatarios(perfiles, dict(regla, canal="correo"))}
        telegram = {p["usuario_id"]: p for regla in ({"funcion": "aprobador_ajustes"}, {"rol": "GERENCIA"})
                    for p in I.destinatarios(perfiles, dict(regla, canal="telegram"))}
        eventos = []
        if correo:
            eid, n = self.avisador.emitir("resumen.diario", "dia", fecha.isoformat(), texto=r["texto"], canal="correo", destinatarios=list(correo.values()),
                                          html=r["html"], datos={"asunto": r["asunto"], "por_almacen": por_alm, "abiertos": ab})
            eventos.append(eid)
        if telegram:
            eid, n = self.avisador.emitir("resumen.diario", "dia", fecha.isoformat(), texto=r["texto"], canal="telegram", destinatarios=list(telegram.values()),
                                          datos={"por_almacen": por_alm, "abiertos": ab})
            eventos.append(eid)
        if self.carpeta:
            try:
                self.carpeta.mkdir(parents=True, exist_ok=True)
                (self.carpeta / ("resumen_%s.html" % fecha.isoformat())).write_text(r["html"], encoding="utf-8")
            except OSError:
                log.exception("no se pudo guardar el resumen del día")
        self.alm.meta_poner(CLAVE_META, fecha.isoformat())
        if not correo and not telegram:
            log.warning("resumen diario del %s sin destinatarios: nadie tiene las funciones compras/contabilidad/aprobador_ajustes con correo o Telegram", fecha)
        return {"eventos": eventos, "correo": sorted(correo), "telegram": sorted(telegram), "texto": r["texto"]}
