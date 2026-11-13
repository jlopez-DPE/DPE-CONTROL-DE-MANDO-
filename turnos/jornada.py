# -*- coding: utf-8 -*-
"""
jornada.py - El vigilante por minuto del almacén (etapa 5, E1): los mensajes que no nacen de una acción sino de la hora.

    j = Jornada(alm, par, rec, ids, avisador, atencion, existencia, resolucion, viajes, puertas)
    j.correr()                       lo llama el hilo de correr.py cada minuto (y los bancos a mano)

  · Mensaje 6, «¿Ya salió el camión de …?»: 30 min (avisos.json: salida_pendiente_min) después de «Recibida» sin salida marcada,
    a los encargados, sin sonido, con «Camión salió». Se cierra cuando se marca la salida (mini app o QR del chofer).
  · Mensaje 9, «Hoy en el 101»: a la hora de avisos.json (manana_hora, 9:45) en días hábiles, a todo el almacén, sin sonido:
    camiones esperados, recuentos pendientes, recepciones con diferencias abiertas. Si no hay nada, no sale.
  · Mensaje 10, «Turnos en espera al cierre»: a la hora de cierre del almacén (almacenes.json), si quedan turnos en espera o en
    atención, a los encargados, con sonido: «Cancelar turnos» (los cancela con el motivo «fin del día») y «Ver». Se cierra
    cuando ya no queda nadie en la cola.
Una vez por día cada uno (turnos.meta). Solo en los almacenes que se atienden en la mini app.
"""
import logging
from datetime import datetime, time as dtime, timedelta

import identidad as I
import mensajes as M

log = logging.getLogger("turnos.jornada")


def hora_de(texto, por_omision=dtime(9, 45)):
    try:
        h, m = str(texto or "").split(":")
        return dtime(int(h), int(m))
    except (ValueError, TypeError):
        return por_omision


def es_dia_habil(fecha, cal):
    cal = cal or {}
    return fecha.weekday() not in set(cal.get("dias_sin_recepcion") or ()) and fecha not in set(cal.get("feriados") or ())


class Jornada:
    def __init__(self, alm, par, rec, ids, avisador, atencion=None, existencia=None, resolucion=None, viajes=None, puertas=()):
        self.alm, self.par, self.rec, self.ids, self.avisador = alm, par, rec, ids, avisador
        self.rav = avisador.av if avisador else None
        self.atencion, self.existencia, self.resolucion, self.viajes = atencion, existencia, resolucion, viajes
        self.puertas = [str(p) for p in (puertas or ())]
        self.recibo = None                      # 07/11: la confirmación por ausencia de los encargados (la pone servicio.py)

    # ── ayudas ─────────────────────────────────────────────────────────────
    def _almacenes(self):
        if self.atencion:
            return [a for a in self.puertas if self.atencion.modo(a) == "miniapp"]
        return list(self.puertas)

    def _config(self):
        try:
            return self.par.avisos_config() if self.par else {}
        except Exception:  # noqa: BLE001
            return {}

    def _meta(self, clave):
        try:
            return self.alm.meta_leer(clave)
        except Exception:  # noqa: BLE001
            return None

    def correr(self, ahora=None):
        """Una vuelta: devuelve cuántos mensajes de cada clase salieron o se cerraron."""
        if not self.avisador or not self.rav:
            return {"salidas": 0, "manana": 0, "cierre": 0, "cerrados": 0}
        ahora = ahora or self.alm.ahora()
        r = {"salidas": 0, "manana": 0, "cierre": 0, "cerrados": 0}
        try:
            self.anotar_parametros()
            n_ag = self.agenda(ahora)
            if n_ag:
                r["agenda"] = n_ag
        except Exception:  # noqa: BLE001
            log.exception("lo de aud (agenda y parámetros)")
        for alm in self._almacenes():
            try:
                r["salidas"] += self.salidas_pendientes(alm, ahora)
            except Exception:  # noqa: BLE001
                log.exception("salidas pendientes del %s", alm)
            if self.recibo:
                try:
                    n_aus = self.recibo.confirmar_por_ausencia(alm, ahora)
                    if n_aus:
                        r["por_ausencia"] = r.get("por_ausencia", 0) + n_aus
                except Exception:  # noqa: BLE001
                    log.exception("confirmaciones por ausencia del %s", alm)
            try:
                r["manana"] += self.manana(alm, ahora)
            except Exception:  # noqa: BLE001
                log.exception("mensaje de la mañana del %s", alm)
            try:
                r["cierre"] += self.cierre(alm, ahora)
                r["cerrados"] += self.cerrar_cierre_si_vacia(alm)
            except Exception:  # noqa: BLE001
                log.exception("turnos al cierre del %s", alm)
        return r

    # ── etapa 6 (F0): lo que el cierre lee de aud ───────────────────────────
    def agenda(self, ahora):
        """
        Etapa 6 (F0): a la hora de avisos.json (agenda_hora, 17:00), una vez por día, los camiones esperados el próximo día hábil de
        cada almacén (citas.manana: en camino, acordada, por OC o habitual) a turnos.agenda; el cierre los lee en aud.agenda para
        «Lo que viene» del cierre de gerencia. Todos los almacenes, no solo los de la mini app. Devuelve cuántas filas escribió.
        """
        hora = hora_de(self._config().get("agenda_hora") or "17:00")
        hoy = ahora.date()
        if ahora.time() < hora or self._meta("agenda_dia") == hoy.isoformat():
            return 0
        import citas as CITAS
        from estimador import siguiente_dia_habil
        sig = siguiente_dia_habil(hoy, self.par.almacenes() if self.par else {})
        n = 0
        for alm in self.puertas:
            try:
                m = CITAS.manana(sig, self.par.citas() if self.par else {}, self.alm.proveedores(alm), [], alm)
                n += self.alm.guardar_agenda(sig, alm, m["esperados"], ahora)
            except Exception:  # noqa: BLE001
                log.exception("agenda del %s para el %s", alm, sig)
        self.alm.meta_poner("agenda_dia", hoy.isoformat())
        return n

    def anotar_parametros(self):
        """
        Etapa 6 (F0): recuento_misma_persona de conteos.json a turnos.meta (conteos.recuento_misma_persona = 1 o 0), para que el cierre
        lo lea en aud.salud: mientras esté en 1, su R18 va en «modo prueba». Se escribe solo si cambió (el servicio relee el archivo solo).
        """
        if not self.par:
            return False
        cambio = self.anotar_piloto()
        valor = "1" if (self.par.conteos() or {}).get("recuento_misma_persona") else "0"
        if self._meta("conteos.recuento_misma_persona") == valor:
            return cambio
        self.alm.meta_poner("conteos.recuento_misma_persona", valor)
        return True

    def anotar_piloto(self):
        """
        022 (10/11/2026): piloto.json a turnos.meta (piloto.inicio con su zona, o vacío; piloto.fin AAAA-MM-DD, o vacío). De ahí lo
        lee el valor por defecto de es_prueba (turnos.prueba_al_crear) y el cierre (aud.salud). Con inicio, marca lo creado antes
        (Almacen.marcar_antes_del_piloto): solo cuando el inicio cambia, y una vez al arrancar. Devuelve True si algo cambió.
        """
        p = self.par.piloto() if hasattr(self.par, "piloto") else {"inicio": None, "fin": None}
        inicio = p["inicio"].isoformat(timespec="seconds") if p.get("inicio") else ""
        fin = p["fin"].isoformat() if p.get("fin") else ""
        cambio = False
        if self._meta("piloto.fin") != fin:
            self.alm.meta_poner("piloto.fin", fin)
            cambio = True
        if self._meta("piloto.inicio") != inicio or (inicio and not getattr(self, "_piloto_barrido", False)):
            if self._meta("piloto.inicio") != inicio:
                self.alm.meta_poner("piloto.inicio", inicio)
                cambio = True
            if inicio:
                n = self.alm.marcar_antes_del_piloto(p["inicio"])
                if any(n.values()):
                    log.info("piloto desde %s: quedaron de prueba %s", inicio, n)
                    cambio = True
            self._piloto_barrido = True
        return cambio

    # ── mensaje 6 ──────────────────────────────────────────────────────────
    def salidas_pendientes(self, almacen, ahora):
        minutos = int(self._config().get("salida_pendiente_min") or 30)
        n = 0
        for r in self.rec.recibidas_sin_salida(almacen, ahora - timedelta(minutes=minutos)):
            if self.rav.eventos_abiertos(tipo="salida.pendiente", entidad="turno", entidad_id=r["turno_id"]):
                continue
            self.avisador.emitir("salida.pendiente", "turno", r["turno_id"], almacen, M.camion_salio(r, r.get("recibida_en")),
                                 [{"texto": "Camión salió", "accion": "salio", "datos": r["turno_id"]}], datos={"rec_id": r["rec_id"], "numero": r.get("numero")},
                                 **I.para_quien_confirmo(r))      # 06/11: solo al encargado que confirmó (07/11: o a quien contó, por ausencia)
            n += 1
        return n

    # ── mensaje 9 ──────────────────────────────────────────────────────────
    def datos_manana(self, almacen, fecha):
        """Los números del día: camiones esperados (viajes en camino y citas), recuentos pendientes y recepciones con diferencias abiertas."""
        esperados = 0
        try:
            import citas as CITAS
            viajes = self.viajes.del_dia(almacen, fecha.isoformat()) if self.viajes else []
            esperados = len(CITAS.esperados_del_dia(fecha, almacen, self.par.citas() if self.par else {}, self.alm.proveedores(almacen), [], viajes=viajes) or {})
        except Exception:  # noqa: BLE001
            log.exception("esperados del día en el %s", almacen)
        recuentos = sum(1 for c in (self.existencia.lista(almacen) if self.existencia else []) if c.get("tipo") == "recuento")
        con_diferencias = len({d.get("rec_id") for d in (self.resolucion.pendientes(almacen) if self.resolucion else [])})
        return {"esperados": esperados, "recuentos": recuentos, "con_diferencias": con_diferencias}

    def manana(self, almacen, ahora):
        clave = "jornada_manana_" + str(almacen)
        hoy = ahora.date()
        if ahora.time() < hora_de(self._config().get("manana_hora")) or self._meta(clave) == hoy.isoformat():
            return 0
        if not es_dia_habil(hoy, self.par.calendario(almacen) if self.par else None):
            self.alm.meta_poner(clave, hoy.isoformat())
            return 0
        d = self.datos_manana(almacen, hoy)
        self.alm.meta_poner(clave, hoy.isoformat())
        if not any(d.values()):
            return 0
        self.avisador.emitir("jornada.manana", "jornada", "%s|%s" % (almacen, hoy.isoformat()), almacen, M.manana(almacen, d["esperados"], d["recuentos"], d["con_diferencias"]),
                             [{"texto": "Ver el día", "accion": "camiones", "datos": almacen}], datos=d)
        return 1

    # ── mensaje 10 ─────────────────────────────────────────────────────────
    def _en_cola(self, almacen):
        return [t for t in self.alm.en_cola(almacen) if t.get("estado_cola") in ("espera", "atencion")]

    def cierre(self, almacen, ahora):
        clave = "jornada_cierre_" + str(almacen)
        hoy = ahora.date()
        cfg = self.par.almacen(almacen, hoy) if self.par else None
        hora = (cfg or {}).get("cierre")
        if not hora or ahora.time() < hora or self._meta(clave) == hoy.isoformat():
            return 0
        turnos = self._en_cola(almacen)
        self.alm.meta_poner(clave, hoy.isoformat())
        if not turnos:
            return 0
        self.avisador.emitir("jornada.cierre", "jornada", "%s|%s" % (almacen, hoy.isoformat()), almacen, M.cierre(turnos),
                             [{"texto": "Cancelar turnos", "accion": "cancelar_turnos", "datos": almacen}, {"texto": "Ver", "accion": "camiones", "datos": almacen}],
                             datos={"turnos": [t["id"] for t in turnos]})
        return 1

    def cerrar_cierre_si_vacia(self, almacen):
        """El aviso del cierre se cierra solo cuando ya no queda nadie en espera ni en atención."""
        n = 0
        abiertos = [e for e in self.rav.eventos_abiertos(tipo="jornada.cierre", entidad="jornada") if str(e.get("almacen")) == str(almacen)]
        if abiertos and not self._en_cola(almacen):
            for e in abiertos:
                if self.avisador.atender(e["evento_id"], "sistema", "cola_vacia") == "ok":
                    n += 1
        return n

    def cerrar_cierre(self, almacen, por, edicion):
        n = 0
        for e in self.rav.eventos_abiertos(tipo="jornada.cierre", entidad="jornada"):
            if str(e.get("almacen")) == str(almacen) and self.avisador.atender(e["evento_id"], por, "cancelar_turnos", edicion) == "ok":
                n += 1
        return n
