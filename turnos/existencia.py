# -*- coding: utf-8 -*-
"""
existencia.py - El conteo de existencia y los recuentos como proceso del servicio (corte 2, F3; plan 3.2, 4.2, 6, 7).

    ex = Existencia(almacen, parametros, sic, repo_rec, repo_id, avisador, puertas)
    ex.nacer(rec_id, perfil)                 al crear la REC: el conteo «Por tomar» y el aviso conteo.asignar al equipo
    ex.tomar / soltar(conteo_id, perfil)     bot o mini app; dos «Tomar» a la vez: uno gana (fila bloqueada)
    ex.iniciar(conteo_id, perfil)            toma la foto de stock y costo del SIC, una sola vez; copia conteo.foto_sic
    ex.guardar(conteo_id, perfil, form)      lo tecleado a ciegas, por master y presentaciones (sin copia)
    ex.finalizar(conteo_id, perfil, form)    evalúa: cerradas, menores (≤ umbral: se cierran solas) y mayores (nace el
                                             recuento para otra persona); copia conteo.capturado (+ rct.crear)
    ex.nacer_provisional(viaje)              corte 3, C3: el conteo provisional del viaje avisado («voy de camino»), sin REC;
                                             se cuenta con las mismas pantallas y no viaja al WMS
    ex.nacer(rec_id, perfil, viaje_id=…)     con el viaje: hereda el provisional si el stock del SIC no cambió; si no, lo descarta
    ex.descartar_provisional(viaje_id, …)    el viaje venció o se canceló

Las reglas están en conteos.py; la persistencia en repositorio_rec.py. Nada de aquí frena la recepción: la llegada
(F5) se habilita cuando el conteo de existencia terminó, aunque el recuento siga pendiente o una diferencia abierta
(29/10: el recuento se hace después de recibir o al día siguiente; queda quién lo hizo, cuándo y por qué nació).
"""
import logging
from datetime import timedelta

import conteos as C
import identidad as I
import mensajes as M

log = logging.getLogger("turnos.existencia")


class ErrorConteo(Exception):
    pass


def herencia_motivo(prv, lineas_rec, motivo):
    """El motivo del descarte que deja _evaluar_herencia (o uno genérico)."""
    return motivo or "descartado al nacer el conteo de la REC"


class Existencia:
    def __init__(self, alm, par, sic, rec, ids, avisador, puertas=()):
        self.alm = alm
        self.par = par
        self.sic = sic
        self.rec = rec
        self.ids = ids
        self.avisador = avisador
        self.rav = avisador.av if avisador else None
        self.puertas = list(puertas or [])
        self.resolucion = None                  # F4: las diferencias persistentes del recuento se avisan para decidir (lo pone servicio.py)
        self.recibo = None                      # F5: cuando el conteo termina, la llegada queda lista para contar (lo pone servicio.py)
        self.entradas = None                    # C9 (29/10): antes de medir lo recibido sin entrada en el SIC, una vuelta del ligado (lo pone servicio.py)

    # ── ayudas ─────────────────────────────────────────────────────────────
    def _ahora(self):
        return self.alm.ahora()

    def _iso(self, m):
        return m.isoformat(timespec="seconds")

    def _parametros(self):
        return self.par.conteos() if self.par else {"umbral_menor_rd": 200.0, "menor_acumulada_rd": 200.0, "menor_acumulada_dias": 30.0, "recuento_misma_persona": False}

    def _conteo(self, conteo_id):
        c = self.rec.conteo(conteo_id)
        if not c:
            raise ErrorConteo("No existe ese conteo.")
        return c

    def _nombre(self, uid):
        if not uid:
            return ""
        u = self.ids.usuario(uid)
        return (u or {}).get("nombre") or str(uid)

    def _exigir(self, perfil, conteo):
        accion = "recontar" if conteo.get("tipo") == "recuento" else "contar"
        if not I.puede(perfil, accion, conteo["almacen"]):
            raise ErrorConteo("No tiene permiso para contar en el almacén %s." % conteo["almacen"])

    def _padre_contado_por(self, conteo):
        if conteo.get("tipo") != "recuento" or not conteo.get("padre_id"):
            return None
        p = self.rec.conteo(conteo["padre_id"])
        return (p or {}).get("contado_por")

    def cerrar_eventos(self, conteo_id, por, edicion, accion):
        if not self.avisador or not self.rav:
            return 0
        n = 0
        for e in self.rav.eventos_abiertos(entidad="conteo", entidad_id=conteo_id):
            if self.avisador.atender(e["evento_id"], por, accion, edicion) == "ok":
                n += 1
        return n

    def presentaciones(self, lineas):
        """{master: [{articulo_id, factor, descripcion, umb}]}: el master y sus presentaciones (del catálogo del SIC, si hay)."""
        salida = {}
        for l in lineas:
            m = str(l["master_id"])
            familia = []
            if self.sic and self.sic.disponible:
                try:
                    familia = self.sic.familia(m)
                except Exception:  # noqa: BLE001 — sin SIC se cuenta en la unidad del master
                    log.exception("familia de %s", m)
            salida[m] = C.presentaciones_de(m, familia)
        return salida

    def _turno_numero(self, rec):
        """El número del turno de una REC, para la línea 2 del mensaje (None si no hay turno)."""
        try:
            t = self.alm.obtener(rec["turno_id"]) if (rec or {}).get("turno_id") else None
        except Exception:  # noqa: BLE001
            t = None
        return (t or {}).get("numero")

    def _viaje_de(self, conteo):
        """El viaje de un conteo provisional (llegada estimada), para el mensaje «contar antes de que llegue»."""
        try:
            return self.alm.viaje(conteo["viaje_id"]) if (conteo or {}).get("viaje_id") else None
        except Exception:  # noqa: BLE001
            return None

    def _recibido_sin_sic(self, almacen, masters):
        """
        C7 y C9 (29/10): lo recibido por REC del servicio sin entrada ligada en el SIC, para sumarlo al teórico de cualquier
        conteo (existencia, provisional o recuento): está en el estante y el SIC no lo sabe. Si hay algo, antes una vuelta del
        ligado (entradas.revisar) para que una entrada que Compras ya registró no se sume dos veces (estaría en la foto y en
        lo pendiente). Lo que el SIC tiene pero no se puede ligar (dos candidatas) sigue en manos de Compras.
        """
        sin_sic = self.rec.recibido_sin_sic(almacen, masters)
        if sin_sic and self.entradas is not None:
            try:
                self.entradas.revisar()
            except Exception:  # noqa: BLE001 — sin SIC esta vez, se mide con lo que el servicio sabe
                log.exception("ligado previo a la foto del conteo en el %s", almacen)
            sin_sic = self.rec.recibido_sin_sic(almacen, masters)
        return sin_sic

    # ── nace con la REC ─────────────────────────────────────────────────────
    def nacer(self, rec_id, perfil, viaje_id=None):
        """
        El conteo de existencia de una REC recién creada: mismas líneas que vinieron, mismo ID que la REC.
        Corte 3, C3: si el turno cumplió un viaje con conteo provisional, lo hereda (stock del SIC igual) o lo descarta.
        """
        rec = self.rec.rec(rec_id)
        if not rec:
            raise ErrorConteo("No existe esa REC.")
        if self.rec.conteo(rec_id):
            return rec_id
        lineas = [{"master_id": l["master_id"], "detalle_id": l["linea_id"], "linea_id": l["linea_id"], "orden": l["orden"], "descripcion": l["descripcion"], "umb": l["umb"]}
                  for l in rec["lineas"] if l.get("vino")]
        prv = self.rec.provisional_de_viaje(viaje_id) if viaje_id else None
        if not lineas:
            if prv:
                self._descartar(prv, "la REC no trajo líneas", perfil["usuario_id"])
            return None
        conteo = {"conteo_id": rec_id, "rec_id": rec_id, "tipo": "existencia", "numero": 1, "padre_id": None, "almacen": rec["almacen"], "estado": "Por tomar",
                  "creado_por": perfil["usuario_id"]}
        herencia = self._evaluar_herencia(prv, lineas, rec["almacen"]) if prv else None
        self.rec.crear_conteo(conteo, lineas, actor=perfil["usuario_id"])
        self.rec.cambiar_estado_rec(rec_id, "Existencia pendiente", perfil["usuario_id"], "sistema", {"conteo": rec_id})
        if herencia:
            self._heredar(rec_id, prv, herencia, perfil)
            return rec_id
        if prv:
            self._descartar(prv, herencia_motivo(prv, lineas, self._ultimo_motivo), perfil["usuario_id"])
        # Etapa 5: el aviso «Contar el estante» ya no sale solo: quien creó la REC elige «Lo cuento yo» o «Avisar al equipo».
        return rec_id

    # ── etapa 5: ¿quién cuenta el estante? ───────────────────────────────────
    def avisar_equipo(self, rec_id, perfil):
        """«Avisar al equipo»: el mensaje 3 a los ALMACEN del almacén, menos quien lo pide (está en la mini app). Una sola vez."""
        c = self._conteo(rec_id)
        self._exigir(perfil, c)
        if c.get("estado") != "Por tomar":
            raise ErrorConteo("El conteo ya está %s." % str(c.get("estado") or "").lower())
        if not self.avisador:
            return None
        if self.rav and self.rav.eventos_abiertos(tipo="conteo.asignar", entidad="conteo", entidad_id=rec_id):
            return None
        rec = self.rec.rec(c["rec_id"]) if c.get("rec_id") else {}
        eid, _n = self.avisador.emitir("conteo.asignar", "conteo", rec_id, c["almacen"], M.contar_estante(rec, len(c["lineas"]), self._turno_numero(rec)),
                                       [{"texto": "Tomar", "accion": "tomar", "datos": rec_id}], excluir=[perfil["usuario_id"]],
                                       datos={"rec_id": c.get("rec_id"), "lineas": len(c["lineas"]), "avisado_por": perfil["usuario_id"]})
        return eid

    def contar_yo(self, rec_id, perfil):
        """«Lo cuento yo»: toma el conteo para quien creó la REC, sin mensaje a nadie."""
        return self.tomar(rec_id, perfil)

    # ── corte 3, C3: el conteo provisional ──────────────────────────────────
    def nacer_provisional(self, viaje, creado_por="chofer"):
        """
        Nace cuando el chofer avisa «voy de camino»: un conteo PRV-… por tomar, sin REC, con un renglón por master de las OC
        del viaje (del SIC si está; si no, de lo esperado que mandó el WMS). Devuelve el conteo o None (sin productos).
        """
        if not viaje or viaje.get("estado") != "en_camino":
            return None
        previo = self.rec.provisional_de_viaje(viaje["viaje_id"])
        if previo:
            return previo
        lineas_oc = []
        if self.sic and self.sic.disponible and viaje.get("proveedor_id"):
            try:
                lineas_oc = self.sic.ocs_proveedor(viaje["proveedor_id"], viaje["almacen"])
            except Exception:  # noqa: BLE001 — sin SIC se cuenta lo que mandó el WMS
                log.exception("OC del proveedor %s para el provisional", viaje.get("proveedor_id"))
        lineas = C.lineas_provisional(viaje, lineas_oc)
        if not lineas:
            return None
        conteo = {"prefijo": "PRV", "rec_id": None, "tipo": "existencia", "numero": 1, "padre_id": None, "almacen": viaje["almacen"], "estado": "Por tomar",
                  "creado_por": creado_por, "provisional": True, "viaje_id": viaje["viaje_id"], "proveedor_nombre": viaje.get("proveedor_nombre") or ""}
        cid = self.rec.crear_conteo(conteo, lineas, actor=creado_por)
        return self.rec.conteo(cid)

    def provisional_de_viaje(self, viaje_id, vivo=False):
        return self.rec.provisional_de_viaje(viaje_id, vivo=vivo)

    def descartar_provisional(self, viaje_id, motivo, por="sistema"):
        """El viaje venció o se canceló: el provisional vivo queda Cancelado y su aviso cerrado."""
        prv = self.rec.provisional_de_viaje(viaje_id)
        if not prv:
            return None
        self._descartar(prv, motivo, por)
        return prv["conteo_id"]

    def _descartar(self, prv, motivo, por):
        if prv.get("estado") in ("Cancelado", "Confirmado"):
            return
        self.rec.cerrar_provisional(prv["conteo_id"], "Cancelado", por, self._ahora(), motivo=motivo)
        self.cerrar_eventos(prv["conteo_id"], por, "Conteo provisional %s descartado: %s." % (prv["conteo_id"], motivo), "cancelar")

    def _evaluar_herencia(self, prv, lineas_rec, almacen):
        """
        Qué pasa con el provisional al nacer el conteo de la REC: None = se descarta (self._ultimo_motivo dice por qué);
        si no, {fotos_frescas} para las líneas de la REC que el provisional no tenía (el stock del SIC releído ahora).
        """
        self._ultimo_motivo = ""
        if prv.get("estado") in ("Por tomar", "Tomado"):
            self._ultimo_motivo = "no se había iniciado antes de la llegada"
            return None
        if prv.get("estado") not in ("Iniciado", "Finalizado"):
            self._ultimo_motivo = "estado %s" % prv.get("estado")
            return None
        masters = [str(l["master_id"]) for l in lineas_rec]
        if not self.sic or not self.sic.disponible:
            self._ultimo_motivo = "sin SIC no se puede comprobar el stock"
            return None
        try:
            frescas = self.sic.stock_costo(masters, almacen)
        except Exception:  # noqa: BLE001
            log.exception("stock fresco para heredar el provisional %s", prv["conteo_id"])
            self._ultimo_motivo = "no se pudo releer el stock del SIC"
            return None
        igual, cambiadas = C.comparar_stock(prv.get("lineas") or [], frescas)
        if not igual:
            self._ultimo_motivo = C.motivo_descarte(cambiadas)
            return None
        con_foto = {str(l["master_id"]) for l in prv.get("lineas") or [] if l.get("foto_en") is not None}
        frescas = {m: f for m, f in frescas.items() if m not in con_foto}
        return {"fotos_frescas": frescas, "sin_sic": self._recibido_sin_sic(almacen, list(frescas)) if frescas else {}}

    def _heredar(self, rec_id, prv, herencia, perfil):
        """El conteo de la REC hereda el provisional (Iniciado, con lo contado); si estaba completo, se finaliza como lo haría quien contó."""
        ahora = self._ahora()
        c = self._conteo(rec_id)
        sin_sic = herencia.get("sin_sic") or {}
        for l in c["lineas"]:
            m = str(l["master_id"])
            p = next((x for x in prv.get("lineas") or [] if str(x["master_id"]) == m), None)
            if p and p.get("foto_en") is not None:
                l["stock_foto"], l["costo_foto"], l["recibido_sin_sic"] = p.get("stock_foto"), p.get("costo_foto"), p.get("recibido_sin_sic")
            elif m in herencia["fotos_frescas"]:
                l["stock_foto"], l["costo_foto"] = herencia["fotos_frescas"][m]["stock"], herencia["fotos_frescas"][m]["costo"]
                l["recibido_sin_sic"] = (sin_sic.get(m) or {}).get("cantidad")
        c2 = self.rec.heredar_conteo(rec_id, prv, herencia["fotos_frescas"], ahora, C.datos_foto_sic(c, c["lineas"], self._iso(ahora)), perfil["usuario_id"], sin_sic=sin_sic)
        self.rec.cambiar_estado_rec(rec_id, "Existencia en curso", perfil["usuario_id"], "sistema", {"conteo": rec_id, "heredado_de": prv["conteo_id"]})
        self.cerrar_eventos(prv["conteo_id"], perfil["usuario_id"], "Conteo provisional %s confirmado: pasó a ser el conteo de la %s." % (prv["conteo_id"], rec_id), "confirmar")
        duenio = c2.get("asignado_a")
        completo = prv.get("estado") == "Finalizado" and all(l.get("fisico_total") is not None for l in c2["lineas"])
        if completo and duenio:
            perfil_c = self.ids.perfil(duenio) if self.ids else None
            if perfil_c:
                try:
                    self.finalizar(rec_id, perfil_c, excluir=[perfil["usuario_id"]])      # etapa 5: quien creó la REC está en la app; no recibe «Contar lo que baja»
                except ErrorConteo as e:
                    log.warning("el conteo heredado %s no se pudo finalizar solo: %s", rec_id, e)
        return c2

    # ── tomar, soltar, iniciar ─────────────────────────────────────────────
    def tomar(self, conteo_id, perfil, origen="miniapp"):
        c = self._conteo(conteo_id)
        self._exigir(perfil, c)
        padre_por = self._padre_contado_por(c)
        misma = bool(self._parametros().get("recuento_misma_persona"))
        ahora = self._ahora()

        def decidir(fila):
            return C.transicion(fila, "tomar", perfil["usuario_id"], perfil.get("es_admin"), padre_por, misma, self._nombre(fila.get("asignado_a")))

        ok, error, c2 = self.rec.mover_conteo(conteo_id, decidir, perfil["usuario_id"], origen, asignado_a=perfil["usuario_id"], tomado_en=ahora)
        if not ok:
            raise ErrorConteo(error)
        if c["estado"] == "Por tomar":
            self.cerrar_eventos(conteo_id, perfil["usuario_id"], M.hecho("Lo tomó usted", ahora), "tomar")
            if c.get("provisional") and c.get("viaje_id"):
                self._cerrar_eventos_viaje(c["viaje_id"], perfil["usuario_id"], M.hecho("Lo tomó usted", ahora))
            self._etapa_contando(c, perfil)
        return c2

    def _etapa_contando(self, c, perfil):
        """Etapa 5 (E3): «contando el estante» a la oficina, una vez por recepción (no el provisional ni el recuento; el heredado no pasa por aquí)."""
        if not self.avisador or c.get("provisional") or c.get("tipo") == "recuento" or not c.get("rec_id"):
            return None
        if self.rav and hasattr(self.rav, "hubo_evento") and self.rav.hubo_evento("etapa.contando", "recepcion", c["rec_id"]):
            return None
        try:
            rec = self.rec.rec(c["rec_id"]) or {}
            eid, _n = self.avisador.emitir("etapa.contando", "recepcion", c["rec_id"], c["almacen"], M.etapa_contando(rec, len(c.get("lineas") or [])),
                                           [{"texto": "Ver", "accion": "ver_oficina", "datos": c["rec_id"]}], datos={"conteo": c["conteo_id"], "por": perfil["usuario_id"]})
            return eid
        except Exception:  # noqa: BLE001
            log.exception("etapa.contando de la %s", c.get("rec_id"))
            return None

    def _cerrar_eventos_viaje(self, viaje_id, por, edicion):
        if not self.avisador or not self.rav:
            return 0
        n = 0
        for e in self.rav.eventos_abiertos(entidad="viaje", entidad_id=viaje_id):
            if self.avisador.atender(e["evento_id"], por, "tomar", edicion) == "ok":
                n += 1
        return n

    def soltar(self, conteo_id, perfil):
        c = self._conteo(conteo_id)
        self._exigir(perfil, c)
        ok, error, c2 = self.rec.mover_conteo(conteo_id, lambda f: C.transicion(f, "soltar", perfil["usuario_id"], perfil.get("es_admin"), nombre_dueno=self._nombre(f.get("asignado_a"))),
                                              perfil["usuario_id"], "miniapp", asignado_a=None, tomado_en=None)
        if not ok:
            raise ErrorConteo(error)
        self._avisar_de_nuevo(c2)
        return c2

    def _avisar_de_nuevo(self, c):
        if not self.avisador:
            return
        rec = self.rec.rec(c["rec_id"]) if c.get("rec_id") else None
        n = len(c["lineas"])
        if c.get("provisional"):
            self.avisador.emitir("conteo.asignar", "conteo", c["conteo_id"], c["almacen"], M.contar_antes(c, n, self._viaje_de(c)),
                                 [{"texto": "Tomar", "accion": "tomar", "datos": c["conteo_id"]}], regla={"rol": "ALMACEN"}, datos={"viaje_id": c.get("viaje_id"), "provisional": True})
            return
        if c.get("tipo") == "recuento":
            padre_por = self._padre_contado_por(c)
            self.avisador.emitir("conteo.recuento", "conteo", c["conteo_id"], c["almacen"], M.recontar(c, rec, n, self._nombre(padre_por)),
                                 [{"texto": "Tomar", "accion": "tomar", "datos": c["conteo_id"]}], regla={"rol": "ALMACEN", "excluir": [padre_por] if padre_por else []},
                                 datos={"rec_id": c["rec_id"], "padre": c.get("padre_id")})
        else:
            self.avisador.emitir("conteo.asignar", "conteo", c["conteo_id"], c["almacen"], M.contar_estante(rec, n, self._turno_numero(rec)),
                                 [{"texto": "Tomar", "accion": "tomar", "datos": c["conteo_id"]}], regla={"rol": "ALMACEN"}, datos={"rec_id": c["rec_id"]})

    def iniciar(self, conteo_id, perfil):
        """La foto del SIC (stock y costo de cada master en el almacén), una sola vez; el conteo pasa a Iniciado."""
        c = self._conteo(conteo_id)
        self._exigir(perfil, c)
        ok, _n, error = C.transicion(c, "iniciar", perfil["usuario_id"], perfil.get("es_admin"), nombre_dueno=self._nombre(c.get("asignado_a")))
        if not ok:
            raise ErrorConteo(error)
        if c["estado"] == "Iniciado":
            return c
        sin_foto = [l["master_id"] for l in c["lineas"] if l.get("foto_en") is None]
        ahora = self._ahora()
        if sin_foto:
            if not self.sic or not self.sic.disponible:
                raise ErrorConteo("El SIC no está configurado en el servicio: sin la foto de stock y costo no se inicia el conteo.")
            # 29/10 (C7 y C9): lo recibido por REC sin entrada en el SIC está en el estante y el SIC no lo sabe: se suma al teórico de
            # cualquier conteo (existencia, provisional o recuento); antes, una vuelta del ligado para no sumarlo dos veces
            sin_sic = self._recibido_sin_sic(c["almacen"], sin_foto)
            fotos = self.sic.stock_costo(sin_foto, c["almacen"])
            for l in c["lineas"]:
                if l["master_id"] in fotos:
                    l["stock_foto"], l["costo_foto"] = fotos[l["master_id"]]["stock"], fotos[l["master_id"]]["costo"]
                    l["recibido_sin_sic"] = (sin_sic.get(str(l["master_id"])) or {}).get("cantidad")
            self.rec.guardar_foto_sic(conteo_id, fotos, ahora, None if c.get("provisional") else C.datos_foto_sic(c, c["lineas"], self._iso(ahora)), sin_sic=sin_sic)
        ok, error, c2 = self.rec.mover_conteo(conteo_id, lambda f: C.transicion(f, "iniciar", perfil["usuario_id"], perfil.get("es_admin")), perfil["usuario_id"], "miniapp", iniciado_en=ahora)
        if not ok:
            raise ErrorConteo(error)
        if c["tipo"] == "existencia" and c.get("rec_id"):
            self.rec.cambiar_estado_rec(c["rec_id"], "Existencia en curso", perfil["usuario_id"], "sistema", {"conteo": conteo_id})
        return c2

    # ── la captura y el cierre ─────────────────────────────────────────────
    def guardar(self, conteo_id, perfil, formulario):
        c = self._conteo(conteo_id)
        self._exigir(perfil, c)
        ok, _n, error = C.transicion(c, "guardar", perfil["usuario_id"], perfil.get("es_admin"), nombre_dueno=self._nombre(c.get("asignado_a")))
        if not ok:
            raise ErrorConteo(error)
        cap = C.capturar(formulario, c["lineas"], self.presentaciones(c["lineas"]))
        if cap["errores"]:
            raise ErrorConteo(" ".join(cap["errores"]))
        if cap["capturas"]:
            self.rec.guardar_captura(conteo_id, cap["capturas"], perfil["usuario_id"], self._ahora())
        return cap

    def finalizar(self, conteo_id, perfil, formulario=None, excluir=None):
        """
        Guarda lo tecleado, exige todas las líneas, evalúa con el umbral y cierra: Finalizado, o Con diferencia con su recuento.
        `excluir` (etapa 5): quién no recibe «Contar lo que baja» porque está en la mini app; por omisión, quien finaliza.
        """
        if formulario is not None:
            self.guardar(conteo_id, perfil, formulario)
        c = self._conteo(conteo_id)
        self._exigir(perfil, c)
        ok, _n, error = C.transicion(c, "finalizar", perfil["usuario_id"], perfil.get("es_admin"), nombre_dueno=self._nombre(c.get("asignado_a")))
        if not ok:
            raise ErrorConteo(error)
        faltan = [l for l in c["lineas"] if l.get("fisico_total") is None]
        if faltan:
            raise ErrorConteo("Faltan %d productos por contar (%s). Un cero también cuenta." % (len(faltan), ", ".join(l["descripcion"] or l["master_id"] for l in faltan[:3])))
        if any(l.get("foto_en") is None for l in c["lineas"]):
            raise ErrorConteo("El conteo no tiene la foto del SIC: vuelva a iniciarlo.")
        if c.get("provisional"):
            # C3: no se evalúa ni viaja al WMS; vale cuando el camión registre su turno y el stock del SIC siga igual
            ahora = self._ahora()
            ok, error, _c2 = self.rec.mover_conteo(conteo_id, lambda f: (True, "Finalizado", ""), perfil["usuario_id"], "miniapp", finalizado_en=ahora, contado_por=perfil["usuario_id"])
            if not ok:
                raise ErrorConteo(error)
            self.cerrar_eventos(conteo_id, perfil["usuario_id"], M.hecho("Lo terminó usted", ahora), "finalizar")
            return {"resumen": None, "resultado": {"conteo": "Finalizado", "rec": None, "recuento": False, "persistentes": False}, "rct_id": None,
                    "texto": "Conteo provisional terminado. Vale cuando el camión registre su turno, si el stock del SIC no cambió."}
        p = self._parametros()
        evaluadas, resumen = C.evaluar(c["lineas"], p["umbral_menor_rd"])
        resultado = C.resultado_finalizar(c, resumen)
        ahora = self._ahora()
        diferencias = [{"master_id": l["master_id"], "cantidad": l["diferencia"], "impacto_rd": l["impacto_rd"], "estado": "Menor"} for l in evaluadas if l["estado_linea"] == "menor"]
        if resultado["persistentes"]:
            for l in evaluadas:
                if l["estado_linea"] == "a_recontar":
                    l["estado_linea"] = "persistente"
                    diferencias.append({"master_id": l["master_id"], "cantidad": l["diferencia"], "impacto_rd": l["impacto_rd"], "estado": "Persistente"})
        rct = None
        if resultado["recuento"]:
            rct = {"lineas": [l for l in evaluadas if l["estado_linea"] == "a_recontar"], "copia": lambda r, filas, momento: C.datos_rct_crear(r, filas, self._iso(momento))}
        copias = [("conteo.capturado", C.datos_capturado(c, evaluadas, resumen, resultado, self._iso(ahora), numero_recuento=int(c["numero"])))]
        rct_id = self.rec.finalizar_conteo(conteo_id, evaluadas, resultado["conteo"], resultado["rec"], perfil["usuario_id"], ahora, copias, diferencias, rct,
                                           padre_estado="Recontado" if c.get("padre_id") else None)
        self.cerrar_eventos(conteo_id, perfil["usuario_id"], M.hecho("Lo terminó usted", ahora), "finalizar")
        if rct_id and self.avisador:
            rec = self.rec.rec(c["rec_id"])
            hijo = self.rec.conteo(rct_id)
            self.avisador.emitir("conteo.recuento", "conteo", rct_id, c["almacen"], M.recontar(hijo, rec, len(hijo["lineas"]), perfil["nombre"]),
                                 [{"texto": "Tomar", "accion": "tomar", "datos": rct_id}], regla={"rol": "ALMACEN", "excluir": [perfil["usuario_id"]]},
                                 datos={"rec_id": c["rec_id"], "padre": conteo_id, "lineas": len(hijo["lineas"])})
        self._vigilar_menores(c, evaluadas, p)
        if resultado["persistentes"] and self.resolucion:
            try:
                self.resolucion.avisar_decidir(conteo_id, perfil)
            except Exception:  # noqa: BLE001 — la decisión se puede abrir desde la mini app aunque falle el aviso
                log.exception("aviso de diferencias por decidir del %s", conteo_id)
        if c.get("tipo") == "existencia" and self.recibo:
            try:
                self.recibo.avisar_lista(c["rec_id"], excluir=excluir if excluir is not None else [perfil["usuario_id"]])   # F5 (29/10); etapa 5: a todo el equipo menos quien está en la app
            except Exception:  # noqa: BLE001
                log.exception("aviso de llegada lista de la %s", c["rec_id"])
        return {"resumen": resumen, "resultado": resultado, "rct_id": rct_id, "texto": resultado["texto"]}

    def _vigilar_menores(self, c, evaluadas, p):
        """Decisión 0.1: cuando un master junta menores por más del tope en los últimos días, el auditor lo sabe (un aviso abierto a la vez)."""
        if not self.avisador:
            return
        desde = self._ahora() - timedelta(days=float(p.get("menor_acumulada_dias") or 30))
        for l in evaluadas:
            if l["estado_linea"] != "menor":
                continue
            total = self.rec.menores_acumuladas(c["almacen"], l["master_id"], desde)
            if total < float(p.get("menor_acumulada_rd") or 200):
                continue
            entidad_id = "%s|%s" % (c["almacen"], l["master_id"])
            if self.rav and self.rav.eventos_abiertos(tipo="diferencia.menor_acumulada", entidad_id=entidad_id):
                continue
            self.avisador.emitir("diferencia.menor_acumulada", "master", entidad_id, c["almacen"],
                                 M.menor_acumulada(c["almacen"], l["master_id"], l.get("descripcion"), total, p.get("menor_acumulada_dias") or 30),
                                 regla={"funcion": "auditor"}, datos={"total_rd": total, "rec_id": c["rec_id"]})

    # ── lo que ve la mini app ──────────────────────────────────────────────
    def ver(self, conteo_id):
        c = self.rec.conteo(conteo_id)
        if not c:
            return None
        c["viaje"] = self.alm.viaje(c["viaje_id"]) if c.get("viaje_id") else None
        if c.get("rec_id"):
            c["rec"] = self.rec.rec(c["rec_id"])
            c["rec"]["turno_numero"] = (self.alm.obtener(c["rec"]["turno_id"]) or {}).get("numero") if c["rec"] and c["rec"].get("turno_id") else None
        else:   # C3: el provisional no tiene REC; la pantalla usa el proveedor del viaje
            c["rec"] = {"rec_id": None, "turno_id": None, "turno_numero": None, "proveedor_nombre": c.get("proveedor_nombre") or (c["viaje"] or {}).get("proveedor_nombre") or ""}
        c["asignado_nombre"] = self._nombre(c.get("asignado_a"))
        c["contado_nombre"] = self._nombre(c.get("contado_por"))
        c["presentaciones"] = self.presentaciones(c["lineas"]) if c["estado"] in ("Tomado", "Iniciado") else {}
        c["hijos"] = [x for x in self.rec.conteos_de_rec(c["rec_id"]) if x.get("padre_id") == conteo_id] if c.get("rec_id") else []
        c["heredado"] = self.rec.conteo(c["heredado_de"]) if c.get("heredado_de") else None
        c["padre"] = self.rec.conteo(c["padre_id"]) if c.get("padre_id") else None          # 29/10: por qué existe el recuento
        c["padre_nombre"] = self._nombre((c["padre"] or {}).get("contado_por")) if c["padre"] else ""
        for l in c["lineas"]:
            l["sin_sic"] = C.detalle_sin_sic(l)                 # 29/10: la mercancía recibida que el SIC aún no tiene (solo el detalle, nunca para el que cuenta)
        return c

    def lista(self, almacen):
        filas = self.rec.conteos_abiertos(almacen)
        for f in filas:
            f["asignado_nombre"] = self._nombre(f.get("asignado_a"))
        return filas

    def de_rec(self, rec_id):
        return self.rec.conteos_de_rec(rec_id)

    def cancelar_de_rec(self, rec_id, perfil, motivo):
        ids = self.rec.cancelar_conteos_de_rec(rec_id, perfil["usuario_id"], motivo)
        for cid in ids:
            self.cerrar_eventos(cid, perfil["usuario_id"], "Conteo %s cancelado: la REC se canceló." % cid, "cancelar")
        return ids
