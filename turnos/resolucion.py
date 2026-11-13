# -*- coding: utf-8 -*-
"""
resolucion.py - La diferencia que queda después del recuento, como proceso del servicio (corte 2, F4; plan 3.3, 6, 7).

    rs = Resolucion(almacen, parametros, repo_rec, repo_id, avisador, puertas)
    rs.avisar_decidir(conteo_id, perfil)                 al cerrar un recuento con diferencias persistentes: «Diferencia por decidir»
    rs.decidir(dif_id, perfil, motivo_id, salida, texto, referencia)
        · ajuste ≤ tope: aprobado por el encargado; con la referencia del SIC queda Ajustada; sin ella, aviso «falta la referencia»
        · ajuste > tope: propuesto; aviso a gerencia (función aprobador_ajustes) con Aprobar / Rechazar
        · investigación: nace con 3 días hábiles; aviso a la función auditor con Tomar
    rs.aprobar / rechazar(ajuste_id, perfil, motivo) · rs.registrar_referencia(ajuste_id, perfil, referencia)
    rs.tomar_investigacion / cerrar_investigacion(inv_id, perfil, hallazgo, accion, referencia)
    rs.revisar_vencimientos()                            desde el hilo de tareas: el aviso previo y el de vencida

Después de cada paso, el conteo que midió la diferencia se refleja en el WMS: «Cerrado con Ajuste» + fecha + motivo
(conteo.cerrado_ajuste), la referencia (conteo.referencia_sic) o «En investigación (auditor, vence)» (conteo.investigacion).
Las reglas están en diferencias.py; la persistencia en repositorio_rec.py.
"""
import logging

import conteos as C
import diferencias as D
import identidad as I
import mensajes as M

log = logging.getLogger("turnos.resolucion")


class ErrorDecision(Exception):
    pass


class Resolucion:
    def __init__(self, alm, par, rec, ids, avisador, puertas=()):
        self.alm = alm
        self.par = par
        self.rec = rec
        self.ids = ids
        self.avisador = avisador
        self.rav = avisador.av if avisador else None
        self.puertas = list(puertas or [])

    # ── ayudas ─────────────────────────────────────────────────────────────
    def _ahora(self):
        return self.alm.ahora()

    def _iso(self, m):
        return m.isoformat(timespec="seconds")

    def _tope(self):
        return float((self.par.conteos() if self.par else {}).get("tope_gerencia_rd") or 5000)

    def _cfg_dias(self):
        g = self.par.almacenes() if self.par else {}
        return {"feriados": g.get("feriados") or set(), "dias_sin_recepcion": g.get("dias_sin_recepcion") or set()}

    def _nombre(self, uid):
        if not uid:
            return ""
        u = self.ids.usuario(uid)
        return (u or {}).get("nombre") or str(uid)

    def _dif(self, dif_id):
        d = self.rec.diferencia(dif_id)
        if not d:
            raise ErrorDecision("No existe esa diferencia.")
        return d

    def _exigir(self, perfil, accion, almacen):
        if not I.puede(perfil, accion, almacen):
            raise ErrorDecision("No tiene permiso para esto en el almacén %s." % almacen)

    def cerrar_eventos(self, dif_id, por, edicion, accion, tipo=None):
        if not self.avisador or not self.rav:
            return 0
        n = 0
        for e in self.rav.eventos_abiertos(tipo=tipo, entidad="diferencia", entidad_id=dif_id):
            if self.avisador.atender(e["evento_id"], por, accion, edicion) == "ok":
                n += 1
        return n

    GESTION_WMS = ("diferencia.decidir", "ajuste.aprobar", "ajuste.referencia", "investigacion.asignada")

    def _emitir(self, tipo, dif, texto, botones, regla, destinatarios=None, datos=None):
        if not self.avisador:
            return None
        if tipo in self.GESTION_WMS:        # C5 (28/10): se decide en el WMS; el aviso avisa y muestra, no decide
            botones = [{"texto": "Ver", "accion": "verdif", "datos": dif["dif_id"]}]
            if isinstance(texto, dict):
                texto = dict(texto, linea2=(texto.get("linea2") + " · " if texto.get("linea2") else "") + "se decide en el WMS")
            else:
                texto = texto + "\nSe decide en el WMS: Recepción → Diferencias."
        eid, _n = self.avisador.emitir(tipo, "diferencia", dif["dif_id"], dif["almacen"], texto, botones, regla=regla, destinatarios=destinatarios,
                                       datos=dict(datos or {}, conteo_id=dif["conteo_id"], rec_id=dif["rec_id"]))
        return eid

    # ── corte 3, C5: la fila de WMS_Diferencias ────────────────────────────
    def fila_wms(self, dif_id):
        d = self.rec.diferencia(dif_id)
        return D.fila_wms(d, self._nombre, self._iso(self._ahora())) if d else None

    def _copiar(self, dif_id):
        """La copia diferencia.fila (idempotente por DifID) en cada cambio de estado: la pestaña WMS_Diferencias."""
        d = self.rec.diferencia(dif_id)
        if not d or d.get("estado") == "Menor":
            return None
        fila = D.fila_wms(d, self._nombre, self._iso(self._ahora()))
        self.rec.anotar_cambio("diferencia.fila", {"dif_id": dif_id, "fila": fila}, rec_id=d["rec_id"], almacen=d["almacen"])
        return fila

    # ── nace la decisión ───────────────────────────────────────────────────
    def avisar_decidir(self, conteo_id, perfil=None):
        """Una «Diferencia por decidir» por cada persistente del recuento: a quien lo hizo (si tiene Telegram) y al ADMIN."""
        n = 0
        rec = None
        for d in self.rec.diferencias_de_conteo(conteo_id):
            if d["estado"] != "Persistente" or (self.rav and self.rav.eventos_abiertos(tipo="diferencia.decidir", entidad_id=d["dif_id"])):
                continue
            rec = rec or self.rec.rec(d["rec_id"])
            perfiles = self.ids.perfiles() if self.avisador else []
            gente = [p for p in perfiles if p["usuario_id"] == str(d.get("contado_por") or "") or (p["rol"] == "ADMIN" and (not p["almacenes"] or d["almacen"] in p["almacenes"]))]
            self._emitir("diferencia.decidir", d, M.decidir(rec, D.resumen_dif(d)), [{"texto": "Decidir", "accion": "decidir", "datos": d["dif_id"]}], None, destinatarios=gente)
            self._copiar(d["dif_id"])
            n += 1
        if n and rec:
            self._avisar_diferencias_rec(rec)
        return n

    PENDIENTES_DIF = ("Persistente", "Ajuste propuesto", "Ajuste aprobado", "En investigación", "Vencida")

    def _avisar_diferencias_rec(self, rec):
        """Etapa 5 (mensaje 8): «Diferencias en la recepción de …», uno por REC, a todo el almacén, sin botón; se cierra cuando se deciden todas."""
        if not self.avisador or not self.rav or not rec:
            return None
        if self.rav.eventos_abiertos(tipo="diferencias.aviso", entidad="recepcion", entidad_id=rec["rec_id"]):
            return None
        nombres = {str(l["master_id"]): l.get("descripcion") for l in rec.get("lineas") or []}
        pend = [d for d in self.rec.diferencias_de(rec["rec_id"]) if d.get("estado") in self.PENDIENTES_DIF]
        if not pend:
            return None
        productos = [nombres.get(str(d.get("master_id"))) or d.get("master_id") for d in pend]
        eid, _n = self.avisador.emitir("diferencias.aviso", "recepcion", rec["rec_id"], rec["almacen"], M.diferencias(rec, productos), None,
                                       datos={"rec_id": rec["rec_id"], "n": len(productos)})
        return eid

    def _cerrar_aviso_diferencias(self, rec_id):
        """Cuando ninguna diferencia de la REC sigue pendiente, el mensaje 8 se retira de los chats."""
        if not self.avisador or not self.rav or not rec_id:
            return 0
        abiertos = self.rav.eventos_abiertos(tipo="diferencias.aviso", entidad="recepcion", entidad_id=rec_id)
        if not abiertos:
            return 0
        if any(d.get("estado") in self.PENDIENTES_DIF for d in self.rec.diferencias_de(rec_id)):
            return 0
        n = 0
        for e in abiertos:
            if self.avisador.atender(e["evento_id"], "sistema", "decididas") == "ok":
                n += 1
        return n

    # ── la decisión ────────────────────────────────────────────────────────
    def decidir(self, dif_id, perfil, motivo_id, salida, texto="", referencia="", origen="miniapp"):
        d = self._dif(dif_id)
        self._exigir(perfil, "decidir_diferencia", d["almacen"])
        motivo = self.rec.motivo(motivo_id)
        v = D.validar_decision(d, motivo, salida, texto, referencia, self._tope())
        if not v["ok"]:
            raise ErrorDecision(" ".join(v["errores"]))
        ahora = self._ahora()
        if salida == "ajuste":
            if v["requiere_gerencia"]:
                aj = {"estado": "propuesto", "requiere_gerencia": True}
                estado_dif = "Ajuste propuesto"
            elif v["referencia"]:
                aj = {"estado": "registrado", "requiere_gerencia": False, "referencia_sic": v["referencia"]}
                estado_dif = "Ajustada"
            else:
                aj = {"estado": "aprobado", "requiere_gerencia": False}
                estado_dif = "Ajuste aprobado"
            nuevo = self.rec.decidir_diferencia(dif_id, estado_dif, motivo_id, v["texto"], "ajuste", perfil["usuario_id"], ahora, ajuste=aj, origen=origen)
        else:
            vence = D.vence_en(ahora, self._cfg_dias())
            nuevo = self.rec.decidir_diferencia(dif_id, "En investigación", motivo_id, v["texto"], "investigacion", perfil["usuario_id"], ahora, investigacion={"vence_en": vence}, origen=origen)
        self.cerrar_eventos(dif_id, perfil["usuario_id"], D.edicion(d, "decidió", perfil["nombre"], self._iso(ahora)), "decidir", tipo="diferencia.decidir")
        d2 = self._dif(dif_id)
        if salida == "ajuste":
            a = self.rec.ajuste(nuevo)
            if a["estado"] == "propuesto":
                self._emitir("ajuste.aprobar", d2, M.aprobar(self.rec.rec(d2["rec_id"]), a.get("monto_rd"), D.resumen_dif(d2), motivo["nombre"]),
                             [{"texto": "Ver", "accion": "verdif", "datos": d2["dif_id"]}],
                             {"rol": "GERENCIA", "funcion": "aprobador_ajustes"}, datos={"ajuste_id": nuevo})
            elif a["estado"] == "aprobado":
                self._avisar_referencia(d2, a)
        else:
            inv = self.rec.investigacion(nuevo)
            self._emitir("investigacion.asignada", d2, M.investigacion(self.rec.rec(d2["rec_id"]), D.resumen_dif(d2), inv.get("vence_en")), [{"texto": "Ver", "accion": "verdif", "datos": d2["dif_id"]}],
                         {"funcion": "auditor"}, datos={"inv_id": nuevo, "vence_en": self._iso(inv["vence_en"])})
        self._reflejar(d["conteo_id"], perfil["usuario_id"])
        self._copiar(dif_id)
        return self._dif(dif_id)

    def _avisar_referencia(self, dif, ajuste):
        p = self.ids.perfil(ajuste.get("propuesto_por"))
        self._emitir("ajuste.referencia", dif, M.referencia(self.rec.rec(dif["rec_id"]), D.resumen_dif(dif)), [{"texto": "Ver", "accion": "verdif", "datos": dif["dif_id"]}],
                     None, destinatarios=[p] if p else [], datos={"ajuste_id": ajuste["ajuste_id"]})

    # ── el ajuste ──────────────────────────────────────────────────────────
    def aprobar(self, ajuste_id, perfil, origen="miniapp"):
        a = self.rec.ajuste(ajuste_id)
        if not a:
            raise ErrorDecision("No existe ese ajuste.")
        self._exigir(perfil, "aprobar_ajuste", a["almacen"])
        if a["estado"] != "propuesto":
            raise ErrorDecision("El ajuste ya no está por aprobar (%s)." % a["estado"])
        ahora = self._ahora()
        a2, d2 = self.rec.mover_ajuste(ajuste_id, "aprobado", "Ajuste aprobado", perfil["usuario_id"], ahora, origen, aprobado_por=perfil["usuario_id"], aprobado_en=ahora)
        self.cerrar_eventos(d2["dif_id"], perfil["usuario_id"], D.edicion(d2, "ajuste aprobado por", perfil["nombre"], self._iso(ahora)), "aprobar", tipo="ajuste.aprobar")
        self._avisar_referencia(d2, a2)
        self._reflejar(d2["conteo_id"], perfil["usuario_id"])
        self._copiar(d2["dif_id"])
        return a2

    def rechazar(self, ajuste_id, perfil, motivo, origen="miniapp"):
        a = self.rec.ajuste(ajuste_id)
        if not a:
            raise ErrorDecision("No existe ese ajuste.")
        self._exigir(perfil, "aprobar_ajuste", a["almacen"])
        if a["estado"] != "propuesto":
            raise ErrorDecision("El ajuste ya no está por aprobar (%s)." % a["estado"])
        motivo = str(motivo or "").strip()
        if len(motivo) < 5:
            raise ErrorDecision("Escriba por qué se rechaza (5 caracteres o más).")
        ahora = self._ahora()
        a2, d2 = self.rec.mover_ajuste(ajuste_id, "rechazado", "Persistente", perfil["usuario_id"], ahora, origen, rechazado_por=perfil["usuario_id"], rechazado_en=ahora, rechazado_motivo=motivo[:300])
        self.cerrar_eventos(d2["dif_id"], perfil["usuario_id"], D.edicion(d2, "ajuste rechazado por", perfil["nombre"], self._iso(ahora)), "rechazar", tipo="ajuste.aprobar")
        # Vuelve a quien decidió: otra salida.
        rec = self.rec.rec(d2["rec_id"])
        p = self.ids.perfil(a["propuesto_por"])
        gente = [p] if p else []
        for x in self.ids.perfiles():
            if x["rol"] == "ADMIN" and (not x["almacenes"] or d2["almacen"] in x["almacenes"]) and all(x["usuario_id"] != y["usuario_id"] for y in gente):
                gente.append(x)
        self._emitir("diferencia.decidir", d2, M.decidir(rec, D.resumen_dif(d2) + " · ajuste rechazado: " + D.html.escape(motivo[:120])), [{"texto": "Decidir", "accion": "decidir", "datos": d2["dif_id"]}],
                     None, destinatarios=gente, datos={"rechazo": motivo[:120]})
        self._copiar(d2["dif_id"])
        return a2

    def registrar_referencia(self, ajuste_id, perfil, referencia, origen="miniapp"):
        a = self.rec.ajuste(ajuste_id)
        if not a:
            raise ErrorDecision("No existe ese ajuste.")
        if not (perfil.get("es_admin") or perfil["usuario_id"] == a["propuesto_por"] or I.puede(perfil, "decidir_diferencia", a["almacen"])):
            raise ErrorDecision("La referencia la registra quien decidió el ajuste, un encargado del almacén o un ADMIN.")
        if a["estado"] != "aprobado":
            raise ErrorDecision("El ajuste no está aprobado sin referencia (%s)." % a["estado"])
        referencia = str(referencia or "").strip()
        if not D.referencia_valida(referencia):
            raise ErrorDecision("La referencia del SIC no tiene forma de documento (letras, números, guiones; 2 a 40 caracteres).")
        ahora = self._ahora()
        a2, d2 = self.rec.mover_ajuste(ajuste_id, "registrado", "Ajustada", perfil["usuario_id"], ahora, origen, referencia_sic=referencia, referencia_por=perfil["usuario_id"], referencia_en=ahora)
        self.cerrar_eventos(d2["dif_id"], perfil["usuario_id"], D.edicion(d2, "referencia %s registrada por" % D.html.escape(referencia), perfil["nombre"], self._iso(ahora)), "referencia", tipo="ajuste.referencia")
        self._reflejar(d2["conteo_id"], perfil["usuario_id"])
        self._copiar(d2["dif_id"])
        return a2

    # ── la investigación ───────────────────────────────────────────────────
    def tomar_investigacion(self, inv_id, perfil, origen="miniapp"):
        i = self.rec.investigacion(inv_id)
        if not i:
            raise ErrorDecision("No existe esa investigación.")
        self._exigir(perfil, "investigar", i["almacen"])
        if i["estado"] == "cerrada":
            raise ErrorDecision("La investigación ya está cerrada.")
        if i["estado"] == "tomada" and i["auditor_id"] != perfil["usuario_id"] and not perfil.get("es_admin"):
            raise ErrorDecision("La investigación la tiene %s." % self._nombre(i["auditor_id"]))
        ahora = self._ahora()
        i2, d2 = self.rec.mover_investigacion(inv_id, "tomada", None, perfil["usuario_id"], ahora, origen, auditor_id=perfil["usuario_id"], tomada_en=ahora)
        self.cerrar_eventos(d2["dif_id"], perfil["usuario_id"], D.edicion(d2, "investigación tomada por", perfil["nombre"], self._iso(ahora)), "investigar", tipo="investigacion.asignada")
        self._reflejar(d2["conteo_id"], perfil["usuario_id"])
        self._copiar(d2["dif_id"])
        return i2

    def cerrar_investigacion(self, inv_id, perfil, hallazgo, accion, referencia="", origen="miniapp"):
        i = self.rec.investigacion(inv_id)
        if not i:
            raise ErrorDecision("No existe esa investigación.")
        self._exigir(perfil, "investigar", i["almacen"])
        if i["estado"] == "cerrada":
            raise ErrorDecision("La investigación ya está cerrada.")
        if i["estado"] == "tomada" and i["auditor_id"] != perfil["usuario_id"] and not perfil.get("es_admin"):
            raise ErrorDecision("La investigación la tiene %s." % self._nombre(i["auditor_id"]))
        hallazgo = str(hallazgo or "").strip()
        if len(hallazgo) < 10:
            raise ErrorDecision("Escriba el hallazgo (10 caracteres o más).")
        if accion not in D.ACCIONES_INV:
            raise ErrorDecision("Elija la acción: ajuste, traslado o nada.")
        ahora = self._ahora()
        d = self._dif(i["dif_id"])
        if accion == "ajuste":
            requiere = abs(float(d["impacto_rd"] or 0)) > self._tope()
            referencia = str(referencia or "").strip()
            if referencia and (requiere or not D.referencia_valida(referencia)):
                raise ErrorDecision("La referencia se registra después de la aprobación de gerencia." if requiere else "La referencia del SIC no tiene forma de documento.")
            estado_aj = "propuesto" if requiere else ("registrado" if referencia else "aprobado")
            estado_dif = {"propuesto": "Ajuste propuesto", "registrado": "Ajustada", "aprobado": "Ajuste aprobado"}[estado_aj]
            aj_id = self.rec.decidir_diferencia(i["dif_id"], estado_dif, d["motivo_id"], d.get("motivo_texto"), "ajuste", perfil["usuario_id"], ahora,
                                                ajuste={"estado": estado_aj, "requiere_gerencia": requiere, "referencia_sic": referencia or None}, origen=origen)
            self.rec.mover_investigacion(inv_id, "cerrada", None, perfil["usuario_id"], ahora, origen, cerrada_por=perfil["usuario_id"], cerrada_en=ahora, hallazgo=hallazgo[:500], accion=accion,
                                         auditor_id=i["auditor_id"] or perfil["usuario_id"])
            d2 = self._dif(i["dif_id"])
            a = self.rec.ajuste(aj_id)
            if a["estado"] == "propuesto":
                self._emitir("ajuste.aprobar", d2, M.aprobar(self.rec.rec(d2["rec_id"]), a.get("monto_rd"), D.resumen_dif(d2), d2.get("motivo_nombre")),
                             [{"texto": "Ver", "accion": "verdif", "datos": d2["dif_id"]}],
                             {"rol": "GERENCIA", "funcion": "aprobador_ajustes"}, datos={"ajuste_id": aj_id})
            elif a["estado"] == "aprobado":
                self._avisar_referencia(d2, a)
        else:
            self.rec.mover_investigacion(inv_id, "cerrada", "Investigada", perfil["usuario_id"], ahora, origen, cerrada_por=perfil["usuario_id"], cerrada_en=ahora,
                                         hallazgo=hallazgo[:500], accion=accion, auditor_id=i["auditor_id"] or perfil["usuario_id"])
        self.cerrar_eventos(i["dif_id"], perfil["usuario_id"], D.edicion(d, "investigación cerrada (%s) por" % accion, perfil["nombre"], self._iso(ahora)), "cerrar_investigacion")
        self._reflejar(i["conteo_id"], perfil["usuario_id"])
        self._copiar(i["dif_id"])
        return self.rec.investigacion(inv_id)

    def revisar_vencimientos(self, ahora=None):
        """El aviso previo (el día hábil anterior al vencimiento) y el de vencida (sigue abierta), una vez cada uno."""
        if not self.avisador:
            return {"previos": 0, "vencidas": 0}
        ahora = ahora or self._ahora()
        cfg = self._cfg_dias()
        r = {"previos": 0, "vencidas": 0}
        for i in self.rec.investigaciones_abiertas():
            vence = i["vence_en"]
            d = self.rec.diferencia(i["dif_id"])
            if not d:
                continue
            if not i["aviso_vencida"] and ahora >= vence:
                self._emitir("investigacion.vence", d, M.vence(self.rec.rec(d["rec_id"]), D.resumen_dif(d), "vencida", i.get("vence_en")), [{"texto": "Ver", "accion": "verdif", "datos": d["dif_id"]}],
                             {"funcion": "auditor"}, datos={"inv_id": i["inv_id"], "fase": "vencida"})
                for p in I.destinatarios(self.ids.perfiles(), {"funcion": "aprobador_ajustes", "almacen": d["almacen"]}):
                    self.avisador.avisar_a("investigacion.vence", "diferencia", d["dif_id"], p["usuario_id"], M.vence(self.rec.rec(d["rec_id"]), D.resumen_dif(d), "vencida", i.get("vence_en")),
                                           almacen=d["almacen"], datos={"inv_id": i["inv_id"], "fase": "vencida"})
                self.rec.marcar_aviso_investigacion(i["inv_id"], "vencida")
                self.rec.mover_investigacion(i["inv_id"], i["estado"], "Vencida", "sistema", ahora, "sistema")
                self._copiar(d["dif_id"])
                r["vencidas"] += 1
            elif not i["aviso_previo"] and ahora.date() >= D.dia_habil_anterior(vence.date(), cfg) and ahora < vence:
                self._emitir("investigacion.vence", d, M.vence(self.rec.rec(d["rec_id"]), D.resumen_dif(d), "previo", i.get("vence_en")), [{"texto": "Ver", "accion": "verdif", "datos": d["dif_id"]}],
                             {"funcion": "auditor"}, datos={"inv_id": i["inv_id"], "fase": "previo"})
                self.rec.marcar_aviso_investigacion(i["inv_id"], "previo")
                r["previos"] += 1
        return r

    # ── el reflejo en el conteo y en el WMS ────────────────────────────────
    def _reflejar(self, conteo_id, usuario_id):
        c = self.rec.conteo(conteo_id)
        if not c:
            return None
        try:
            self._cerrar_aviso_diferencias(c.get("rec_id"))
        except Exception:  # noqa: BLE001
            log.exception("cerrar el aviso de diferencias de la %s", c.get("rec_id"))
        difs = self.rec.diferencias_de_conteo(conteo_id)
        ajustes = self.rec.ajustes_de_conteo(conteo_id)
        invs = self.rec.investigaciones_de_conteo(conteo_id)
        estado, motivo, refs = D.estado_conteo(difs, ajustes, invs)
        ahora = self._ahora()
        copias, motivo_cierre, referencia = [], None, None
        rec_estado = None
        if estado in ("Cerrado con ajuste", "Cerrado") and any(a["estado"] in ("aprobado", "registrado") for a in ajustes):
            motivo_cierre = motivo
            if c["estado"] not in ("Cerrado con ajuste", "Cerrado"):
                copias.append(("conteo.cerrado_ajuste", D.datos_header(conteo_id, "Cerrado con Ajuste", self._iso(ahora), motivo)))
            if estado == "Cerrado" and c["estado"] != "Cerrado":
                referencia = ", ".join(refs)
                copias.append(("conteo.referencia_sic", D.datos_header(conteo_id, referencia_sic=referencia)))
            rec_estado = "Existencia cerrada"
        elif estado in ("En investigación", "Cerrado"):
            nombres = {i.get("auditor_id"): self._nombre(i.get("auditor_id")) for i in invs if i.get("auditor_id")}
            motivo_cierre = D.motivo_investigacion(invs, nombres)
            if c["estado"] != estado or c.get("motivo_cierre") != motivo_cierre:
                copias.append(("conteo.investigacion", D.datos_header(conteo_id, "Finalizado", motivo_cierre=motivo_cierre)))
            rec_estado = "Existencia cerrada"
        if estado == "Finalizado" and c["estado"] in ("Finalizado", "Con diferencia"):
            return estado
        self.rec.cerrar_conteo_por_decision(conteo_id, estado, usuario_id, ahora, copias, rec_estado, motivo_cierre, referencia)
        return estado

    # ── lo que ve la mini app ──────────────────────────────────────────────
    def pendientes(self, almacen):
        filas = self.rec.diferencias_pendientes(almacen)
        for f in filas:
            f["decidida_nombre"] = self._nombre(f.get("decidida_por"))
        return filas

    def ver(self, dif_id):
        d = self.rec.diferencia(dif_id)
        if not d:
            return None
        d["decidida_nombre"] = self._nombre(d.get("decidida_por"))
        d["contado_nombre"] = self._nombre(d.get("contado_por"))
        for a in d["ajustes"]:
            a["propuesto_nombre"], a["aprobado_nombre"] = self._nombre(a.get("propuesto_por")), self._nombre(a.get("aprobado_por"))
        for i in d["investigaciones"]:
            i["auditor_nombre"] = self._nombre(i.get("auditor_id"))
        d["tope"] = self._tope()
        d["requiere_gerencia"] = abs(float(d.get("impacto_rd") or 0)) > self._tope()
        # F7: los motivos con los más usados primero; cuáles exigen investigación para este monto; la evidencia del primer conteo; el stock negativo.
        uso = self.rec.motivos_por_uso()
        motivos = self.rec.motivos()
        d["motivos"] = sorted(motivos, key=lambda m: (-uso.get(m["motivo_id"], 0), m.get("orden") or 0))
        d["motivos_exigen"] = [m["motivo_id"] for m in motivos if D.exige_investigacion(m, d.get("impacto_rd"))]
        d["stock_negativo"] = d.get("stock_foto") is not None and float(d["stock_foto"]) < 0
        d["sin_sic"] = C.detalle_sin_sic(d)                                            # 29/10: lo recibido sin entrada en el SIC que el recuento sumó
        d["teorico"] = (float(d["stock_foto"]) + float(d.get("recibido_sin_sic") or 0)) if d.get("stock_foto") is not None else None
        d["primer_conteo"] = None
        c = self.rec.conteo(d["conteo_id"])
        if c and c.get("padre_id"):
            padre = self.rec.conteo(c["padre_id"])
            l = next((x for x in (padre or {}).get("lineas", []) if str(x["master_id"]) == str(d["master_id"])), None)
            if l:
                d["primer_conteo"] = {"fisico_total": l.get("fisico_total"), "nombre": self._nombre(padre.get("contado_por")), "conteo_id": padre["conteo_id"]}
        linea = next((x for x in (c or {}).get("lineas", []) if str(x["master_id"]) == str(d["master_id"])), None)
        d["foto_en"] = (linea or {}).get("foto_en")
        rec = self.rec.rec(d["rec_id"]) if d.get("rec_id") else None
        d["turno_numero"] = (self.alm.obtener(rec["turno_id"]) or {}).get("numero") if rec and rec.get("turno_id") else None
        return d
