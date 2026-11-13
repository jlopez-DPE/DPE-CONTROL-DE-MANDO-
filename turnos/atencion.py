# -*- coding: utf-8 -*-
"""
atencion.py - La atención del turno en el servicio (corte 2, F2): lo que en el corte 1.1 hacía la cola del WMS.

    at = Atencion(almacen, parametros, sic, repo_rec, repo_id, avisador, puertas, foto_max_bytes)
    at.turno_nuevo(turno)                 el aviso «turno.nuevo» a los ALMACEN del almacén (botón Atender si se atiende aquí)
    at.atender / soltar / rechazar / cancelar(turno_id, perfil, ...)
    at.productos(turno, proveedor_id, desde)      lo pendiente del proveedor, consolidado por master, por las dos vías
    at.crear_rec(turno_id, perfil, proveedor_id, marcados, no_esperados, desde)
    at.evento_del_wms(tipo, turno, usuario)        cuando el WMS atiende (almacén en modo wms), se cierra el aviso

Cada cambio deja su fila en copia.cambio (turno.estado, rec.crear, rec.cancelar, rec.fotos) para que el WMS
lo refleje. Las reglas (transiciones, armado, textos) están en recepcion.py; aquí solo el orden de las cosas.
Un almacén se atiende aquí solo si almacenes.json dice atencion_en = "miniapp"; si no, la mini app muestra y no toca.
"""
import logging

import correos as CO
import identidad as I
import mensajes as M
import recepcion as R
from validar import tipo_imagen

log = logging.getLogger("turnos.atencion")
ACCION_DE_EVENTO = {"llamado": "atender", "atendido": "atendido", "rechazado": "rechazar", "cancelado": "cancelar", "espera": "soltar"}


class ErrorAtencion(Exception):
    pass


class Atencion:
    def __init__(self, alm, par, sic, rec, ids, avisador, puertas=(), foto_max_bytes=6 * 1024 * 1024):
        self.alm = alm
        self.par = par
        self.sic = sic
        self.rec = rec
        self.ids = ids
        self.avisador = avisador
        self.rav = avisador.av if avisador else None
        self.puertas = list(puertas or [])
        self.foto_max_bytes = foto_max_bytes
        self.existencia = None                  # F3: el conteo de existencia nace con la REC (lo pone servicio.py)
        self.viajes = None                      # C9 (29/10): el viaje del turno se corrige desde la pantalla del turno (lo pone servicio.py)
        self.jornada = None                     # etapa 5: el aviso de los turnos al cierre se cierra al cancelarlos (lo pone servicio.py)

    # ── dónde se atiende ───────────────────────────────────────────────────
    def modo(self, almacen):
        return (self.par.atencion() if self.par else {}).get(str(almacen), "wms")

    def almacenes_miniapp(self):
        return {a for a, m in (self.par.atencion() if self.par else {}).items() if m == "miniapp"}

    def almacenes_de(self, perfil):
        """Los almacenes de recepción que este perfil puede ver: todos para ADMIN, los suyos para los demás."""
        if not perfil:
            return []
        if perfil.get("es_admin"):
            return list(self.puertas)
        return [a for a in self.puertas if I.puede(perfil, "ver", a)]

    def _exigir(self, perfil, accion, almacen):
        if not I.puede(perfil, accion, almacen):
            raise ErrorAtencion("No tiene permiso para esto en el almacén %s." % almacen)

    def _exigir_miniapp(self, almacen):
        if self.modo(almacen) != "miniapp":
            raise ErrorAtencion("El almacén %s se atiende en la cola del WMS (atencion_en = wms)." % almacen)

    def _turno(self, turno_id):
        t = self.alm.obtener(turno_id)
        if not t:
            raise ErrorAtencion("No existe ese turno.")
        return t

    def _ahora_iso(self):
        return self.alm.ahora().isoformat(timespec="seconds")

    def _evento(self, turno_id, tipo, hora, perfil, **extra):
        """Un evento del turno desde la mini app. Los eventos son únicos por (turno, tipo, segundo): si se repite, se dice."""
        resultado, t = self.alm.evento(turno_id, tipo, hora, usuario=perfil["usuario_id"], origen="miniapp", **extra)
        if resultado == "repetido":
            raise ErrorAtencion("Ese mismo cambio se registró hace un instante; vuelva a cargar la página.")
        if resultado != "ok" or not t:
            raise ErrorAtencion("No se pudo registrar el cambio (%s)." % resultado)
        return t

    # ── avisos ─────────────────────────────────────────────────────────────
    def _capacidad(self, almacen):
        try:
            cfg = self.par.almacen(almacen, self.alm.ahora().date()) if self.par else None
        except Exception:  # noqa: BLE001
            cfg = None
        return max(1, int((cfg or {}).get("capacidad") or 1))

    def _muelle_libre(self, almacen, cola=None):
        """Etapa 5: el muelle está libre cuando los turnos en atención no llegan a la capacidad del almacén."""
        cola = cola if cola is not None else self.alm.en_cola(almacen)
        return sum(1 for t in cola if t.get("estado_cola") == "atencion") < self._capacidad(almacen)

    def turno_nuevo(self, turno):
        """
        El aviso a los ALMACEN del almacén. Con el almacén en la mini app lleva el botón Atender y suena solo si le toca (etapa 5):
        el muelle libre y nadie delante en la cola; si no, entra sin sonido y sonará cuando le toque (le_toca).
        """
        if not self.avisador:
            return None
        modo = self.modo(turno["almacen"])
        botones = [{"texto": "Atender", "accion": "atender", "datos": turno["id"]}] if modo == "miniapp" else None
        suena = True
        if modo == "miniapp":
            cola = self.alm.en_cola(turno["almacen"])
            delante = [t for t in cola if t.get("estado_cola") == "espera" and t["id"] != turno["id"] and str(t.get("llegada") or "") < str(turno.get("llegada") or "")]
            suena = self._muelle_libre(turno["almacen"], cola) and not delante
        eid, n = self.avisador.emitir("turno.nuevo", "turno", turno["id"], turno["almacen"], M.atender(turno, modo), botones, regla={"rol": "ALMACEN"},
                                      datos={"numero": turno["numero"], "modo": modo, "suena": suena}, suena=suena)
        return eid

    def le_toca(self, almacen):
        """Etapa 5: cuando un turno deja el muelle, al siguiente en espera se le reenvía «Atender» con sonido si entró sin él."""
        if not self.avisador or not self.rav or self.modo(almacen) != "miniapp":
            return 0
        cola = self.alm.en_cola(almacen)
        if not self._muelle_libre(almacen, cola):
            return 0
        espera = sorted([t for t in cola if t.get("estado_cola") == "espera"], key=lambda t: str(t.get("llegada") or ""))
        if not espera:
            return 0
        n = 0
        for e in self.rav.eventos_abiertos(tipo="turno.nuevo", entidad="turno", entidad_id=espera[0]["id"]):
            n += self.avisador.despertar(e["evento_id"])
        return n

    def _ocs_del_turno(self, t):
        if t.get("ocs_declaradas"):
            return [str(o) for o in t["ocs_declaradas"]]
        if t.get("viaje_id") and self.viajes:
            try:
                return [str(o) for o in ((self.viajes.ver(t["viaje_id"]) or {}).get("ordenes") or [])]
            except Exception:  # noqa: BLE001
                return []
        return []

    def etapa_llego(self, turno):
        """
        Etapa 5 (E3): «llegó al 101» a la oficina, una vez por turno: por Telegram (dos líneas) y por correo con la foto de la
        factura adjunta (D8), las OC, el chofer y la placa. Nunca le quita el turno al chofer.
        """
        if not self.avisador or not turno or (self.rav and hasattr(self.rav, "hubo_evento") and self.rav.hubo_evento("etapa.llego", "turno", turno["id"])):
            return None
        ocs = self._ocs_del_turno(turno)
        try:
            correo = CO.llego(turno, turno["almacen"], ocs, self.par.empresa() if self.par else None)
            adjuntos = [{"tipo": "foto_turno", "id": f["id"], "turno_id": turno["id"], "nombre": f.get("nombre") or ("factura_%d.jpg" % i)}
                        for i, f in enumerate(turno.get("fotos") or [], start=1)]
            eid, _n = self.avisador.emitir("etapa.llego", "turno", turno["id"], turno["almacen"], M.etapa_llego(turno, turno["almacen"]),
                                           [{"texto": "Ver", "accion": "ver_oficina_turno", "datos": turno["id"]}], html=correo["html"], adjuntos=adjuntos,
                                           datos={"numero": turno["numero"], "ocs": ocs})
            return eid
        except Exception:  # noqa: BLE001
            log.exception("etapa.llego del turno %s", turno.get("id"))
            return None

    def _excepcion(self, t, texto, datos=None):
        """Etapa 5 (E3): una excepción de etapa (rechazado sin OC, cancelado al cierre) a Compras, con [Ver] a la ficha de oficina."""
        if not self.avisador:
            return None
        try:
            eid, _n = self.avisador.emitir("etapa.excepcion", "turno", t["id"], t["almacen"], texto, [{"texto": "Ver", "accion": "ver_oficina_turno", "datos": t["id"]}], datos=datos)
            return eid
        except Exception:  # noqa: BLE001
            log.exception("etapa.excepcion del turno %s", t.get("id"))
            return None

    def cancelar_turnos_cierre(self, almacen, perfil, motivo="fin del día"):
        """Etapa 5, mensaje 10: un encargado cancela los turnos que quedaron en espera al cierre. Devuelve cuántos."""
        self._exigir(perfil, "cancelar_turnos_cierre", almacen)
        self._exigir_miniapp(almacen)
        n = 0
        for t in self.alm.en_cola(almacen):
            if t.get("estado_cola") != "espera":
                continue
            try:
                self.cancelar(t["id"], perfil, motivo)
                n += 1
            except ErrorAtencion:
                log.exception("cancelar al cierre el turno %s", t["id"])
                continue
            self._excepcion(t, M.etapa_cancelado_cierre(t), {"que": "cancelado_cierre", "por": perfil["usuario_id"]})     # E3: la oficina lo sabe
        if self.jornada:
            self.jornada.cerrar_cierre(almacen, perfil["usuario_id"], M.hecho("%d turno%s cancelado%s por usted" % (n, "" if n == 1 else "s", "" if n == 1 else "s"), self.alm.ahora()))
        return n

    def cerrar_eventos(self, turno_id, por, edicion, accion):
        if not self.avisador or not self.rav:
            return 0
        n = 0
        for e in self.rav.eventos_abiertos(entidad="turno", entidad_id=turno_id):
            if self.avisador.atender(e["evento_id"], por, accion, edicion) == "ok":
                n += 1
        return n

    def evento_del_wms(self, tipo, turno, usuario=""):
        """El WMS movió el turno (almacén en modo wms, o un evento repetido): el aviso se cierra con lo que pasó."""
        accion = ACCION_DE_EVENTO.get(tipo)
        if not accion or not turno:
            return 0
        u = self.ids.usuario(usuario) if usuario else None
        nombre = (u or {}).get("nombre") or (usuario or "el WMS")
        hora = turno.get("atencion_fin") if tipo in ("atendido", "rechazado", "cancelado") else turno.get("llamado_en")
        return self.cerrar_eventos(turno["id"], str(usuario or "wms"), R.edicion_turno(turno, accion, nombre, hora or self._ahora_iso()), "wms")

    def chofer_se_fue(self, turno):
        return self.cerrar_eventos(turno["id"], "chofer", R.edicion_turno(turno, "me_voy", "", turno.get("atencion_fin") or self._ahora_iso()), "me_voy")

    # ── la cola ────────────────────────────────────────────────────────────
    def cola(self, almacen):
        turnos = self.alm.en_cola(almacen)
        nombres = {}
        for t in turnos:
            uid = t.get("atendido_por") or ""
            if uid and uid not in nombres:
                u = self.ids.usuario(uid)
                nombres[uid] = (u or {}).get("nombre") or uid
            t["atendido_por_nombre"] = nombres.get(uid, "")
            t["rec_id"] = None
        return turnos

    def en_patio(self, almacen):
        """F7: los atendidos sin salida, con su REC, para «Camión salió» en la mini app."""
        filas = self.alm.en_patio(almacen)
        for t in filas:
            r = self.rec.por_turno(t["id"])
            t["rec_id"] = r["rec_id"] if r else None
        return filas

    def salida(self, turno_id, perfil, origen="miniapp"):
        """
        F7: «Camión salió» desde la mini app (el almacén en modo miniapp ya no tiene cola en el WMS); etapa 5, también el botón «Salió»
        del bot (origen «bot»: 04/11, el expediente dice desde dónde). La hora llega al WMS como el cambio «salida».
        """
        t = self._turno(turno_id)
        r_ = self.rec.por_turno(turno_id) if self.rec else None
        delegado = bool(r_ and r_.get("confirmar_delegado_a") and str(r_["confirmar_delegado_a"]) == str(perfil.get("usuario_id"))
                        and str(r_.get("recibida_por") or "") == str(r_["confirmar_delegado_a"]))
        if not delegado:                                           # 07/11: quien confirmó por ausencia de los encargados marca la salida de ese camión
            self._exigir(perfil, "camion_salio", t["almacen"])      # etapa 5: solo los encargados (o el chofer con su QR)
        self._exigir_miniapp(t["almacen"])
        resultado, t2 = self.alm.salida_qr(turno_id, origen=origen)
        if resultado == "repetido":
            raise ErrorAtencion("La salida de ese turno ya está registrada (%s)." % (str(t2.get("salida") or "")[11:16]))
        if resultado != "ok":
            raise ErrorAtencion("La salida solo se registra con el turno atendido (está %s)." % t["estado_cola"])
        self.cerrar_eventos(turno_id, perfil["usuario_id"], M.hecho("Salida marcada por usted", self.alm.ahora()), "salio")   # mensaje 6
        self.despues_de_salida(turno_id)
        return t2

    def _anotar_factura_repetida(self, t, prov, otra, perfil):
        """
        Etapa 6 (F0): el intento de crear una REC con una factura que ya está en otra queda en la bitácora (entidad turno, accion
        factura_repetida), con la REC que ya la tiene, el proveedor y la factura. Antes solo se decía en pantalla y no dejaba rastro.
        Nunca frena el rechazo.
        """
        try:
            self.ids.anotar("turno", t["id"], "factura_repetida", None, otra.get("rec_id"), perfil.get("usuario_id"), "miniapp",
                            {"rec_existente": otra.get("rec_id"), "factura": t.get("factura"), "proveedor_id": prov.get("id"),
                             "proveedor_nombre": prov.get("nombre"), "almacen": t.get("almacen"), "numero": t.get("numero")})
        except Exception:  # noqa: BLE001
            log.exception("anotar la factura repetida del turno %s", t.get("id"))

    def despues_de_salida(self, turno_id):
        """07/11: lo que pasa cuando el camión sale (QR del chofer, mini app o bot): lo sin OC sin decidir (recibo.camion_salio)."""
        fn = getattr(self, "al_salir", None)
        if not fn:
            return
        try:
            fn(turno_id)
        except Exception:  # noqa: BLE001  (la salida ya quedó)
            log.exception("después de la salida del turno %s", turno_id)

    def turno(self, turno_id):
        t = self.alm.obtener(turno_id)
        if t:
            uid = t.get("atendido_por") or ""
            t["atendido_por_nombre"] = ((self.ids.usuario(uid) or {}).get("nombre") or uid) if uid else ""
            r = self.rec.por_turno(turno_id)
            t["rec_id"] = r["rec_id"] if r else None
        return t

    # ── las acciones del encargado ─────────────────────────────────────────
    def atender(self, turno_id, perfil):
        t = self._turno(turno_id)
        self._exigir(perfil, "atender", t["almacen"])
        self._exigir_miniapp(t["almacen"])
        ok, _nuevo, err = R.transicion(t["estado_cola"], "atender", perfil["usuario_id"], t.get("atendido_por"), perfil.get("es_admin"))
        if not ok:
            raise ErrorAtencion(err)
        if t["estado_cola"] == "espera":
            hora = self._ahora_iso()
            t = self._evento(turno_id, "llamado", hora, perfil)
            self.rec.anotar_cambio("turno.estado", R.datos_turno_estado(t, hora), turno_id=turno_id, almacen=t["almacen"])
            self.cerrar_eventos(turno_id, perfil["usuario_id"], M.hecho("Lo atiende usted", hora), "atender")
        return self.turno(turno_id)

    def soltar(self, turno_id, perfil):
        t = self._turno(turno_id)
        self._exigir(perfil, "atender", t["almacen"])
        self._exigir_miniapp(t["almacen"])
        ok, _nuevo, err = R.transicion(t["estado_cola"], "soltar", perfil["usuario_id"], t.get("atendido_por"), perfil.get("es_admin"))
        if not ok:
            raise ErrorAtencion(err)
        hora = self._ahora_iso()
        t = self._evento(turno_id, "espera", hora, perfil)
        self.rec.anotar_cambio("turno.estado", R.datos_turno_estado(t, hora), turno_id=turno_id, almacen=t["almacen"])
        self.cerrar_eventos(turno_id, perfil["usuario_id"], M.hecho("Lo soltó usted", hora), "soltar")
        self.turno_nuevo(t)                       # vuelve a la cola: se vuelve a avisar
        self.le_toca(t["almacen"])
        return self.turno(turno_id)

    def rechazar(self, turno_id, perfil, nota):
        t = self._turno(turno_id)
        self._exigir(perfil, "atender", t["almacen"])
        self._exigir_miniapp(t["almacen"])
        if self.rec.por_turno(turno_id):
            raise ErrorAtencion("Este turno ya tiene su REC.")
        ok, _nuevo, err = R.transicion(t["estado_cola"], "rechazar", perfil["usuario_id"], t.get("atendido_por"), perfil.get("es_admin"))
        if not ok:
            raise ErrorAtencion(err)
        nota = str(nota or "").strip()[:200]
        hora = self._ahora_iso()
        t = self._evento(turno_id, "rechazado", hora, perfil)
        self.rec.anotar_cambio("turno.estado", R.datos_turno_estado(t, hora, motivo_cierre=nota), turno_id=turno_id, almacen=t["almacen"])
        self.cerrar_eventos(turno_id, perfil["usuario_id"], M.hecho("Rechazado por usted", hora), "rechazar")
        self.le_toca(t["almacen"])
        self._excepcion(t, M.etapa_rechazado(t, nota), {"que": "rechazado", "nota": nota, "por": perfil["usuario_id"]})     # E3: a Compras, como excepción de etapa
        return self.turno(turno_id)

    def cancelar(self, turno_id, perfil, motivo):
        t = self._turno(turno_id)
        self._exigir(perfil, "atender", t["almacen"])
        self._exigir_miniapp(t["almacen"])
        r = self.rec.por_turno(turno_id)
        ok, _nuevo, err = R.transicion(t["estado_cola"], "cancelar", perfil["usuario_id"], t.get("atendido_por"), perfil.get("es_admin"), rec_cancelada=(r is None))
        if not ok:
            raise ErrorAtencion(err)
        motivo = str(motivo or "").strip()[:200]
        if not motivo:
            raise ErrorAtencion("Escriba el motivo de la cancelación.")
        hora = self._ahora_iso()
        t = self._evento(turno_id, "cancelado", hora, perfil)
        self.rec.anotar_cambio("turno.estado", R.datos_turno_estado(t, hora, motivo_cierre=motivo), turno_id=turno_id, almacen=t["almacen"])
        self.cerrar_eventos(turno_id, perfil["usuario_id"], M.hecho("Cancelado por usted", hora), "cancelar")
        self.le_toca(t["almacen"])
        return self.turno(turno_id)

    # ── el proveedor y sus productos ───────────────────────────────────────
    def _exigir_sic(self):
        if not self.sic or not self.sic.disponible:
            raise ErrorAtencion("El SIC no está configurado en el servicio (SQL_SERVER y compañía en turnos/.env): no se pueden leer las OC.")

    def proveedor_de(self, almacen, proveedor_id):
        pid = str(proveedor_id or "").strip()
        if not pid.isdigit():
            raise ErrorAtencion("Elija el proveedor de la lista.")
        self._exigir_sic()
        p = self.sic.proveedor(pid)
        if not p:
            local = self.alm.proveedor(almacen, pid)
            if not local:
                raise ErrorAtencion("Ese proveedor no existe en el SIC.")
            p = {"id": pid, "nombre": local["nombre"], "rnc": ""}
        return p

    def ventana_dias(self, proveedor):
        v = self.par.ventanas() if self.par else {}
        por = (v or {}).get("por_proveedor") or {}
        dias = por.get(str(proveedor["id"])) or (v or {}).get("general")
        return int(round(float(dias))) if dias else R.VENTANA_SIN_DATOS_DIAS

    def productos(self, turno, proveedor_id, desde=None):
        """
        Lo pendiente del proveedor en el almacén del turno, por las dos vías (las REC del servicio y las manuales
        del WMS), consolidado por master, solo las OC desde `desde` (la ventana P90 del proveedor por omisión).
        """
        prov = self.proveedor_de(turno["almacen"], proveedor_id)
        lineas = self.sic.ocs_proveedor(prov["id"], turno["almacen"])
        ordenes = self.ordenes_chofer(turno)
        # 04/11: las REC abiertas apartan lo esperado, menos de la OC que trae este chofer: de esa, solo lo que ya contaron
        recs = R.compartir_ocs(self.rec.recs_abiertas_servicio(turno["almacen"]), ordenes) + self.rec.rec_wms_abiertas(turno["almacen"])
        filas = R.pendiente_por_oc(lineas, recs)
        hoy = self.alm.ahora().date().isoformat()
        ventana = self.ventana_dias(prov)
        desde = str(desde or "")[:10] or R.restar_dias(hoy, ventana)
        prods = R.consolidar(filas, desde, incluir=ordenes)       # 04/11: la OC del chofer aparece aunque sea más vieja que la ventana
        todos = R.consolidar(filas)
        dentro = {p["master_id"] for p in prods}
        ocs_chofer = []
        if ordenes:
            recs_oc = [x for x in self.rec.recs_de_ocs(turno["almacen"], ordenes) if str(x.get("turno_id") or "") != str(turno.get("id") or "")]
            ocs_chofer = R.estado_ocs_chofer(ordenes, filas, recs_oc, hoy)
        return {"proveedor": prov, "productos": prods, "desde": desde, "mas_antiguos": sum(1 for p in todos if p["master_id"] not in dentro),
                "ventana_dias": ventana, "hoy": hoy, "ocs": len({o["orden"] for p in prods for o in p["ocs"]}),
                "mas_atras": R.restar_meses(desde, 1), "ordenes_chofer": ordenes, "ocs_chofer": ocs_chofer}

    def ordenes_chofer(self, t):
        """C3 y 02/11: las OC del viaje avisado y las que el chofer marcó en la puerta (las dos), sin repetir."""
        salida = [str(o) for o in (t or {}).get("ocs_declaradas") or []]
        if (t or {}).get("viaje_id") and self.viajes:
            try:
                salida += [str(o) for o in ((self.viajes.ver(t["viaje_id"]) or {}).get("ordenes") or [])]
            except Exception:  # noqa: BLE001
                log.exception("las OC del viaje %s", t.get("viaje_id"))
        return list(dict.fromkeys(o for o in salida if o.strip()))

    def buscar_productos(self, q):
        self._exigir_sic()
        return self.sic.buscar_productos(q)

    def buscar_empresas(self, almacen, q):
        return self.alm.buscar_empresas(almacen, q)

    # ── la REC ─────────────────────────────────────────────────────────────
    def crear_rec(self, turno_id, perfil, proveedor_id, marcados, no_esperados, desde=None, usar_provisional=True):
        t = self._turno(turno_id)
        self._exigir(perfil, "atender", t["almacen"])
        self._exigir_miniapp(t["almacen"])
        ok, _nuevo, err = R.transicion(t["estado_cola"], "crear_rec", perfil["usuario_id"], t.get("atendido_por"), perfil.get("es_admin"))
        if not ok:
            raise ErrorAtencion(err)
        previa = self.rec.por_turno(turno_id)
        if previa:
            raise ErrorAtencion("Este turno ya tiene su REC (%s)." % previa["rec_id"])
        info = self.productos(t, proveedor_id, desde)
        prov = info["proveedor"]
        clave = R.clave_factura(prov.get("rnc"), prov["id"], t["factura"])
        otra = self.rec.existe_clave(clave)
        if otra:
            self._anotar_factura_repetida(t, prov, otra, perfil)      # etapa 6 (F0): el cierre lo ve en aud.movimientos (R16)
            raise ErrorAtencion("Esa factura ya está registrada: %s, factura %s (%s del %s)."
                                % (prov["nombre"], t["factura"], otra["rec_id"], otra["creada_en"].strftime("%d/%m %H:%M") if otra.get("creada_en") else "?"))
        no_esp = [{"articulo_id": a} for a in (no_esperados or []) if str(a).strip()]
        catalogo = None
        if no_esp:
            catalogo = {k: {"descripcion": v["descripcion"], "umb": v["umb"]} for k, v in self.sic.catalogo().items()}
        arm = R.armar_rec(info["productos"], marcados, no_esp, catalogo)
        if arm["errores"]:
            raise ErrorAtencion(" ".join(arm["errores"]))
        hora = self._ahora_iso()
        llegada = str(t.get("llegada") or "")
        transporte = R.transporte_datos(t, [], (llegada[:10] + " " + llegada[11:16]) if llegada else "")
        cab = {"turno_id": turno_id, "almacen": t["almacen"], "proveedor_id": prov["id"], "proveedor_nombre": prov["nombre"], "proveedor_rnc": prov.get("rnc") or "",
               "factura": t["factura"], "clave_factura": clave, "referencia": lambda ddmm: R.referencia_rec(prov["nombre"], ddmm), "creada_por": perfil["usuario_id"],
               "encargado_id": perfil["usuario_id"], "placa": t.get("placa") or "", "placa_motivo": t.get("placa_motivo") or "", "chofer": t.get("chofer") or "",
               "hora_llegada": t.get("llegada"), "viaje_id": t.get("viaje_id")}

        def copia(rid, lineas_con_id, momento):
            return R.datos_rec_crear(rid, R.referencia_rec(prov["nombre"], momento.strftime("%d/%m")), t, lineas_con_id, transporte, prov, clave,
                                     perfil["usuario_id"], momento.isoformat(timespec="seconds"))

        rid = self.rec.crear_rec(cab, arm["lineas"], copia)
        tam = R.tamano_rec(arm["lineas"])
        _, t2 = self.alm.evento(turno_id, "atendido", hora, usuario=perfil["usuario_id"], origen="miniapp", proveedor_id=prov["id"], proveedor_nombre=prov["nombre"],
                                lineas=tam["lineas"], unidades=tam["unidades"])
        # El aviso del turno ya se cerró al atender; si quedara alguno abierto (p. ej. tras soltar), se cierra con esto.
        self.cerrar_eventos(turno_id, perfil["usuario_id"], M.hecho("Recepción creada por usted", hora), "crear_rec")
        self.le_toca(t["almacen"])
        self.sic.olvidar("oc|")                   # lo reservado cambió: la próxima lectura va al SIC
        if self.existencia:
            try:
                if t.get("viaje_id") and not usar_provisional:     # 28/10: el encargado prefirió contar de nuevo (la casilla de la pantalla del turno)
                    self.existencia.descartar_provisional(t["viaje_id"], "el encargado prefirió contar de nuevo", por=perfil["usuario_id"])
                self.existencia.nacer(rid, perfil, viaje_id=t.get("viaje_id") if usar_provisional else None)    # F3: el conteo de existencia; C3: hereda el provisional del viaje
            except Exception:  # noqa: BLE001 — la REC ya existe; el conteo se puede volver a crear a mano
                log.exception("no nació el conteo de existencia de la %s", rid)
            recibo = getattr(self.existencia, "recibo", None)
            if recibo:
                try:
                    recibo.avisar_no_esperados(rid)   # F5: lo no esperado queda retenido hasta que Compras lo autorice
                except Exception:  # noqa: BLE001
                    log.exception("aviso de no esperados de la %s", rid)
        return rid

    def cambiar_viaje(self, turno_id, perfil, viaje_id):
        """
        C9 (29/10): el encargado dice qué viaje avisado cumple este turno (o ninguno, con viaje_id vacío) antes de crear la
        REC: solo quien lo atiende (o un ADMIN), en un almacén de la mini app. Devuelve el viaje ligado o None.
        """
        from viajes import ErrorViaje
        t = self._turno(turno_id)
        self._exigir(perfil, "atender", t["almacen"])
        self._exigir_miniapp(t["almacen"])
        if t["estado_cola"] != "atencion" or ((t.get("atendido_por") or "") != perfil["usuario_id"] and not perfil.get("es_admin")):
            raise ErrorAtencion("El viaje lo cambia quien atiende el turno.")
        if self.rec.por_turno(turno_id):
            raise ErrorAtencion("Este turno ya tiene su REC: el viaje no se cambia.")
        if not self.viajes:
            raise ErrorAtencion("Los viajes no están disponibles en este servicio.")
        try:
            return self.viajes.reasignar(t, viaje_id, perfil)
        except ErrorViaje as e:
            raise ErrorAtencion(str(e))

    def ver_rec(self, rec_id):
        """La REC con sus líneas, sus fotos (sin bytes) y el nombre de quien la creó."""
        r = self.rec.rec(rec_id)
        if r:
            r["fotos"] = self.rec.fotos(rec_id)
            u = self.ids.usuario(r["creada_por"]) if r.get("creada_por") else None
            r["creada_por_nombre"] = (u or {}).get("nombre") or r.get("creada_por") or ""
        return r

    def agregar_foto_rec(self, rec_id, perfil, uso, datos):
        r = self.rec.rec(rec_id)
        if not r:
            raise ErrorAtencion("No existe esa REC.")
        self._exigir(perfil, "atender", r["almacen"])
        if r["estado"] in ("Cancelada", "Recibida"):
            raise ErrorAtencion("La REC está %s: ya no se le agregan fotos." % r["estado"].lower())
        if not datos or len(datos) > self.foto_max_bytes:
            raise ErrorAtencion("La foto falta o pesa más de %d MB." % (self.foto_max_bytes // (1024 * 1024)))
        tipo = tipo_imagen(datos)
        if not tipo:
            raise ErrorAtencion("El archivo no es una imagen (JPEG, PNG o WebP).")
        uso = uso if uso in ("factura", "averia", "conduce", "otro") else "otro"
        fid = self.rec.agregar_foto(rec_id, uso, tipo, datos, perfil["usuario_id"])
        f = [x for x in self.rec.fotos(rec_id) if x["foto_id"] == fid][0]
        self.rec.anotar_cambio("rec.fotos", {"rec_id": rec_id, "fotos": [{"foto_id": fid, "uso": uso, "tipo": tipo, "bytes": f["bytes"], "sha256": f["sha256"]}]},
                               rec_id=rec_id, turno_id=r.get("turno_id"), almacen=r["almacen"])
        return fid

    def cancelar_rec(self, rec_id, perfil, motivo):
        r = self.rec.rec(rec_id)
        if not r:
            raise ErrorAtencion("No existe esa REC.")
        self._exigir(perfil, "atender", r["almacen"])
        if r["estado"] not in ("Creada", "Existencia pendiente") and not perfil.get("es_admin"):
            raise ErrorAtencion("Una REC que ya empezó su conteo solo la cancela un ADMIN.")
        motivo = str(motivo or "").strip()[:200]
        if not motivo:
            raise ErrorAtencion("Escriba el motivo.")
        if not self.rec.cancelar(rec_id, motivo, perfil["usuario_id"]):
            raise ErrorAtencion("La REC ya estaba cancelada.")
        if self.existencia:
            self.existencia.cancelar_de_rec(rec_id, perfil, motivo)
        self.sic.olvidar("oc|") if self.sic else None
        return True

    def piloto_en_curso(self, hoy=None):
        """022: el Admin puede marcar una REC como prueba mientras el piloto siga (piloto.json: fin vacío o todavía no pasó)."""
        p = self.par.piloto() if (self.par and hasattr(self.par, "piloto")) else {"fin": None}
        hoy = hoy or self.alm.ahora().date()
        return p.get("fin") is None or hoy <= p["fin"]

    def marcar_prueba(self, rec_id, perfil, motivo):
        """022 (10/11/2026): solo el Admin, durante el piloto y con motivo. La REC y su turno quedan de prueba; el cierre no los juzga."""
        if not perfil.get("es_admin"):
            raise ErrorAtencion("Solo el Admin marca una recepción como prueba.")
        r = self.rec.rec(rec_id)
        if not r:
            raise ErrorAtencion("No existe esa REC.")
        if not self.piloto_en_curso():
            raise ErrorAtencion("El piloto terminó (piloto.json, fin): una recepción ya no se marca como prueba.")
        motivo = str(motivo or "").strip()
        if len(motivo) < 5:
            raise ErrorAtencion("Escriba por qué es de prueba.")
        if not self.rec.marcar_prueba(rec_id, motivo, perfil["usuario_id"]):
            raise ErrorAtencion("Esa REC ya estaba marcada como prueba.")
        return True

    def desmarcar_prueba(self, rec_id, perfil, motivo):
        """024 (10/11/2026): solo el Admin y con motivo. La REC, su turno y su viaje dejan de ser prueba; el cierre la vuelve a juzgar."""
        if not perfil.get("es_admin"):
            raise ErrorAtencion("Solo el Admin quita la marca de prueba.")
        if not self.rec.rec(rec_id):
            raise ErrorAtencion("No existe esa REC.")
        motivo = str(motivo or "").strip()
        if len(motivo) < 5:
            raise ErrorAtencion("Escriba por qué deja de ser de prueba.")
        try:
            hecho = self.rec.desmarcar_prueba(rec_id, motivo, perfil["usuario_id"])
        except ValueError as e:
            raise ErrorAtencion(str(e))
        if not hecho:
            raise ErrorAtencion("Esa REC no es de prueba.")
        return True

    def foto_turno(self, perfil, turno_id, foto_id):
        t = self._turno(turno_id)
        self._exigir(perfil, "ver", t["almacen"])
        return self.alm.foto(turno_id, foto_id)

    def foto_rec(self, perfil, rec_id, foto_id):
        r = self.rec.rec(rec_id)
        if not r:
            return None
        self._exigir(perfil, "ver", r["almacen"])
        f = self.rec.foto(foto_id)
        return f if f and any(x["foto_id"] == foto_id for x in self.rec.fotos(rec_id)) else None

    # ── lo que manda el WMS en cada sincronización ─────────────────────────
    def recibir_recs_wms(self, por_almacen):
        """{almacen: [REC manuales abiertas]}: solo se reemplazan los almacenes que vienen en el paquete."""
        n = {}
        for alm, lista in (por_almacen or {}).items():
            if str(alm) in self.puertas and isinstance(lista, list):
                n[str(alm)] = self.rec.guardar_rec_wms_abiertas(str(alm), lista)
        return n
