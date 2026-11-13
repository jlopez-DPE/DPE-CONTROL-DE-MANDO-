# -*- coding: utf-8 -*-
"""
recibo.py - La llegada como proceso del servicio (corte 2, F5; plan 3.1, 4.2, 6, 7; etapa 5, E1 y E3).

    rb = Recibo(almacen, parametros, repo_rec, repo_id, avisador, puertas, foto_max_bytes, sic)
    rb.avisar_lista(rec_id)                  cuando el conteo de existencia terminó: «Contar lo que baja de …» al equipo
    rb.guardar(rec_id, perfil, form, archivos)        recibido y averiado a ciegas, fotos de avería; la REC pasa a «Llegada en curso»
                                                      (la primera vez la oficina recibe «recibiendo del camión»)
    rb.terminar_conteo / reabrir_conteo               etapa 5: el equipo termina («Llegada contada»); un encargado confirma o reabre
    rb.confirmar(rec_id, perfil, form, archivos)      todo contado, averías con foto, conduce si no es completa; la REC queda «Recibida»,
                                                      lo recibido se reparte por OC y viaja al WMS (rec.llegada: K, Q e historial);
                                                      E3: el costo de la OC (SIC) queda en rec.linea.costo_oc, lo que vuelve en el camión
                                                      sale en el conduce de devolución (PDF) y la oficina recibe «recepción finalizada»
                                                      por Telegram y por correo con la factura, las fotos y el conduce adjuntos
    rb.decidir_sobrante(rec_id, perfil, decision, nota)      Compras: aceptar o devolver (rec.entrega → historial; solo lo recibido antes del 21/10)
    rb.avisar_no_esperados(rec_id) · rb.autorizar_no_esperado(linea_id, perfil, decision, nota, origen)
                                                      Compras autoriza o rechaza lo no esperado; D4: sin nota desde el bot, y el rechazo
                                                      emite el conduce de devolución (cuando ya se contó cuánto llegó; si no, al confirmar)
    rb.emitir_conduce(rec_id, perfil, lineas, origen)  el conduce de devolución: rec.documento + documento por Telegram a encargados y Compras

Las reglas están en llegada.py y oficina.py; la persistencia en repositorio_rec.py.
"""
import logging
from datetime import timedelta

import conduce_pdf as PDF
import correos as CO
import devolucion as D
import identidad as I
import llegada as L
import mensajes as M
import oficina as O
from parametros import MOTIVOS_DEVOLUCION
from validar import tipo_imagen

log = logging.getLogger("turnos.recibo")
_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


class ErrorLlegada(Exception):
    pass


class Recibo:
    def __init__(self, alm, par, rec, ids, avisador, puertas=(), foto_max_bytes=6 * 1024 * 1024, sic=None):
        self.alm = alm
        self.par = par
        self.rec = rec
        self.ids = ids
        self.avisador = avisador
        self.rav = avisador.av if avisador else None
        self.puertas = list(puertas or [])
        self.foto_max_bytes = foto_max_bytes
        self.sic = sic                          # etapa 5 (E3): el costo de la OC, solo SELECT, al confirmar

    # ── ayudas ─────────────────────────────────────────────────────────────
    def _ahora(self):
        return self.alm.ahora()

    def _iso(self, m):
        return m.isoformat(timespec="seconds")

    def _nombre(self, uid):
        if not uid:
            return ""
        u = self.ids.usuario(uid)
        return (u or {}).get("nombre") or str(uid)

    def _rec(self, rec_id):
        r = self.rec.rec(rec_id)
        if not r:
            raise ErrorLlegada("No existe esa REC.")
        return r

    def _turno_de(self, r):
        return self.alm.obtener(r["turno_id"]) if r.get("turno_id") else None

    def _empresa(self):
        try:
            return self.par.empresa() if self.par else {}
        except Exception:  # noqa: BLE001
            return {}

    def _exigir(self, perfil, accion, almacen):
        if not I.puede(perfil, accion, almacen):
            raise ErrorLlegada("No tiene permiso para esto en el almacén %s." % almacen)

    def cerrar_eventos(self, entidad, entidad_id, por, edicion, accion, tipo=None):
        if not self.avisador or not self.rav:
            return 0
        n = 0
        for e in self.rav.eventos_abiertos(tipo=tipo, entidad=entidad, entidad_id=entidad_id):
            if self.avisador.atender(e["evento_id"], por, accion, edicion) == "ok":
                n += 1
        return n

    def habilitada(self, rec_id):
        ok, motivo, conteo = L.habilitada(self.rec.conteos_de_rec(rec_id))
        if not ok and conteo:
            quien = self._nombre(conteo.get("asignado_a"))
            # L1 (04/11): sin el número del conteo; quién lo tiene, por su nombre
            motivo = "Falta terminar el conteo del estante (%s%s)." % (str(conteo.get("estado") or "").lower(), (", lo tiene " + quien.split(" ")[0]) if quien else "")
        return ok, motivo, conteo

    # ── avisos ─────────────────────────────────────────────────────────────
    def _puede_confirmar(self, perfil, r):
        """Confirma un encargado del almacén (o el ADMIN). 07/11: también quien contó la llegada, si la confirmación le pasó por ausencia de los encargados."""
        if not isinstance(r, dict):
            return I.puede(perfil, "confirmar_llegada", r)
        if I.puede(perfil, "confirmar_llegada", r.get("almacen")):
            return True
        return bool(perfil and perfil.get("activo") and r.get("confirmar_delegado_a") and str(r["confirmar_delegado_a"]) == str(perfil.get("usuario_id")))

    def _encargados_ausentes(self, almacen):
        """07/11: ¿están marcados ausentes todos los encargados del almacén?"""
        try:
            return I.todos_ausentes(self.ids.perfiles(), almacen, self.ids.ausentes(self._ahora().date()))
        except Exception:  # noqa: BLE001  (sin la tabla o sin la base, como siempre: los encargados)
            log.exception("ausencias de los encargados del %s", almacen)
            return False

    def testigos_posibles(self, r, perfil):
        """07/11: el testigo de un conduce sin firma: alguien del equipo de ese almacén, con Telegram (le llega «Confirmo»), que no sea quien confirma."""
        yo = str((perfil or {}).get("usuario_id") or "")
        alm = str(r.get("almacen") or "")
        salida = [p for p in self.ids.perfiles() if p.get("activo") and p.get("telegram_id") and p["usuario_id"] != yo
                  and ((p.get("rol") == "ALMACEN" and alm in (p.get("almacenes") or [])) or I.encargados_de([p], alm))]
        return sorted(salida, key=lambda p: p.get("nombre") or "")

    def _en_patio(self, r):
        """07/11: el camión de esa REC está en el patio: atendido y sin salida."""
        t = self._turno_de(r)
        return bool(t and t.get("estado_cola") == "atendido" and not t.get("salida"))

    def _hubo(self, tipo, entidad, entidad_id):
        return bool(self.rav and hasattr(self.rav, "hubo_evento") and self.rav.hubo_evento(tipo, entidad, entidad_id))

    def _etapa(self, tipo, r, texto, html=None, adjuntos=None, datos=None):
        """Etapa 5 (E3): un anuncio de etapa a la oficina (una vez por recepción y etapa). Nunca frena el proceso."""
        if not self.avisador or self._hubo(tipo, "recepcion", r["rec_id"]):
            return None
        try:
            eid, _n = self.avisador.emitir(tipo, "recepcion", r["rec_id"], r["almacen"], texto, [{"texto": "Ver", "accion": "ver_oficina", "datos": r["rec_id"]}],
                                           html=html, adjuntos=adjuntos, datos=datos)
            return eid
        except Exception:  # noqa: BLE001
            log.exception("etapa %s de la %s", tipo, r["rec_id"])
            return None

    def avisar_lista(self, rec_id, excluir=()):
        """«Contar lo que baja de …» (mensaje 4) a todo el equipo, cuando el conteo del estante terminó (una vez)."""
        if not self.avisador:
            return None
        r = self.rec.rec(rec_id)
        if not r or r["estado"] not in L.ESTADOS_REC_LLEGADA:
            return None
        ok, _m, _c = self.habilitada(rec_id)
        if not ok or (self.rav and self.rav.eventos_abiertos(tipo="llegada.lista", entidad_id=rec_id)):
            return None
        if r["estado"] in ("Llegada en curso", "Llegada contada"):
            return None
        turno_num = (self.alm.obtener(r["turno_id"]) or {}).get("numero") if r.get("turno_id") else None
        # Etapa 5 (mensaje 4): a todo el equipo del almacén (avisos.json), menos quien acaba de terminar el estante en la mini app.
        eid, _n = self.avisador.emitir("llegada.lista", "recepcion", rec_id, r["almacen"], M.contar_llegada(r, sum(1 for l in r["lineas"] if l.get("vino")), turno_num),
                                       [{"texto": "Contar la llegada", "accion": "llegada", "datos": rec_id}], excluir=list(excluir or ()), datos={"rec_id": rec_id})
        return eid

    def avisar_no_esperados(self, rec_id):
        """Al crear la REC: cada no esperado retenido va a Compras con Autorizar / Rechazar."""
        if not self.avisador:
            return 0
        r = self.rec.rec(rec_id)
        n = 0
        en_patio = bool(r) and self._en_patio(r)
        plazos = self.avisador.plazos("no_esperado.autorizar") or {}
        for l in (r or {}).get("lineas") or []:
            if not l.get("no_esperado") or l.get("autorizacion") != "pendiente":
                continue
            if self.rav and self.rav.eventos_abiertos(tipo="no_esperado.autorizar", entidad_id=l["linea_id"]):
                continue
            # 07/11: con el camión todavía en el patio, el recordatorio sale antes (avisos.json: recordar_patio_min) y dice que sigue ahí
            patio = en_patio and plazos.get("recordar_patio_min")
            self.avisador.emitir("no_esperado.autorizar", "linea", l["linea_id"], r["almacen"], M.no_esperado(r, l, en_patio=bool(patio)),
                                 [{"texto": "Autorizar", "accion": "autorizar_ne", "datos": l["linea_id"]}, {"texto": "Rechazar", "accion": "rechazar_ne", "datos": l["linea_id"]}],
                                 regla={"rol": "COMPRAS", "funcion": "compras"}, datos={"rec_id": rec_id, "master_id": l["master_id"], "en_patio": bool(patio)},
                                 recordar_min=float(plazos["recordar_patio_min"]) if patio else None)
            n += 1
        return n

    def autorizar_no_esperado(self, linea_id, perfil, decision, nota="", origen="miniapp"):
        """
        Compras autoriza o rechaza un no esperado. Etapa 5 (D4): la nota es opcional (desde el bot no hay dónde escribirla).
        04/11: el conduce de devolución ya no lo emite Compras sino el encargado: si la llegada no se ha confirmado, el rechazo sale
        puesto en su confirmación; si ya se confirmó y el camión sigue en el patio, a los encargados les llega «Devolver …» para que
        lo hagan desde la ficha. Devuelve la línea con `conduce` (siempre None ahora) y `devolver` (True si se avisó a los encargados).
        """
        l = self.rec.linea(linea_id)
        if not l:
            raise ErrorLlegada("No existe esa línea.")
        r = self._rec(l["rec_id"])
        self._exigir(perfil, "autorizar_no_esperado", r["almacen"])
        if not l.get("no_esperado"):
            raise ErrorLlegada("Esa línea no es un no esperado.")
        if l.get("autorizacion") != "pendiente":
            raise ErrorLlegada("Ese no esperado ya está %s." % l.get("autorizacion"))
        if decision not in ("autorizado", "rechazado"):
            raise ErrorLlegada("Elija autorizar o rechazar.")
        nota = str(nota or "").strip()[:200]
        ahora = self._ahora()
        comentario = L.comentario_no_esperado(decision, perfil["nombre"], nota, desde_bot=(origen == "bot"))
        self.rec.autorizar_linea(linea_id, decision, perfil["usuario_id"], ahora, comentario, L.datos_no_esperado(r, dict(l, autorizacion=decision), comentario), origen)
        self.cerrar_eventos("linea", linea_id, perfil["usuario_id"], M.hecho("%s · %s por usted" % (l.get("descripcion") or l["master_id"], decision), ahora), decision)
        l2 = self.rec.linea(linea_id)
        l2["conduce"], l2["devolver"] = None, False
        if decision == "rechazado" and r["estado"] == "Recibida" and float(l2.get("recibido") or 0) > 0 and self.puede_devolver_aun(r) is None and self.avisador:
            try:
                self.avisador.emitir("devolucion.pendiente", "recepcion", r["rec_id"], r["almacen"], M.devolver(r, l2),
                                     [{"texto": "Ver", "accion": "verrec", "datos": r["rec_id"]}], datos={"rec_id": r["rec_id"], "linea_id": linea_id})
                l2["devolver"] = True
            except Exception:  # noqa: BLE001  (el rechazo ya quedó; el encargado lo ve en la ficha)
                log.exception("aviso «devolver» del no esperado %s", linea_id)
        return l2

    def puede_devolver_aun(self, r):
        """04/11: None si todavía se puede crear un conduce después de confirmar; si no, por qué (para la ficha y el POST)."""
        if r.get("estado") != "Recibida":
            return "La llegada todavía no se ha confirmado: lo que vuelve se decide al confirmarla."
        turno = self._turno_de(r)
        if turno and turno.get("salida"):
            return "El camión ya salió: lo que se quedó ya no puede volver en él."
        if (r.get("entrada_erp") or "pendiente") == "ligada":
            return "La entrada ya está en el SIC: la devolución la coordina Compras con el proveedor."
        return None

    # ── lo que ve la mini app ──────────────────────────────────────────────
    def ver(self, rec_id):
        r = self.rec.rec(rec_id)
        if not r:
            return None
        ok, motivo, conteo = self.habilitada(rec_id)
        r["habilitada"], r["bloqueo"], r["conteo_bloquea"] = ok, motivo, conteo
        r["contada"] = r["estado"] == "Llegada contada"                 # etapa 5: el equipo terminó; falta el encargado
        r["contada_nombre"] = self._nombre(r.get("llegada_contada_por"))
        r["entrega"] = self.rec.entrega(rec_id)
        if r["entrega"] and r["entrega"].get("sin_firma"):            # 07/11: el chofer se negó a firmar: el testigo, por su nombre
            r["entrega"]["testigo_nombre"] = self._nombre(r["entrega"].get("testigo_id"))
        r["fotos"] = self.rec.fotos(rec_id)
        r["documentos"] = self.rec.documentos(rec_id) if hasattr(self.rec, "documentos") else []     # E3: el conduce de devolución
        r["encargado_nombre"] = self._nombre(r.get("encargado_id"))
        r["sobrante_en_puerta"] = any(l.get("sobrante_tipo") for l in r["lineas"])
        r["turno_numero"] = (self.alm.obtener(r["turno_id"]) or {}).get("numero") if r.get("turno_id") else None
        r["conteos"] = self.rec.conteos_de_rec(rec_id)
        return r

    def lista(self, almacen):
        filas = self.rec.recepciones_para_llegada(almacen)
        for f in filas:
            f["habilitada"], f["bloqueo"], _c = self.habilitada(f["rec_id"])
        return filas

    # ── la captura y la confirmación ───────────────────────────────────────
    def _fotos(self, rec_id, perfil, archivos, lineas):
        """Las fotos del formulario: foto_<master> (avería de esa línea) y conduce. Devuelve (masters con foto nueva, conduce subido)."""
        con_foto, conduce = set(), False
        if not archivos:
            return con_foto, conduce
        r = self.rec.rec(rec_id)
        por_master = {str(l["master_id"]): l for l in lineas}
        for campo in archivos:
            a = archivos.get(campo)
            datos = a.read() if a else b""
            if not datos:
                continue
            if len(datos) > self.foto_max_bytes:
                raise ErrorLlegada("Una foto pesa más de %d MB." % (self.foto_max_bytes // (1024 * 1024)))
            tipo = tipo_imagen(datos)
            if not tipo:
                raise ErrorLlegada("El archivo de %s no es una imagen (JPEG, PNG o WebP)." % campo)
            if campo == "conduce":
                fid = self.rec.agregar_foto(rec_id, "conduce", tipo, datos, perfil["usuario_id"])
                conduce = True
            elif campo.startswith("foto_") and campo[5:] in por_master:
                fid = self.rec.agregar_foto(rec_id, "averia", tipo, datos, perfil["usuario_id"], linea_id=por_master[campo[5:]]["linea_id"])
                con_foto.add(campo[5:])
            else:
                continue
            f = [x for x in self.rec.fotos(rec_id) if x["foto_id"] == fid][0]
            self.rec.anotar_cambio("rec.fotos", {"rec_id": rec_id, "fotos": [{"foto_id": fid, "uso": f["uso"], "tipo": tipo, "bytes": f["bytes"], "sha256": f["sha256"]}]},
                                   rec_id=rec_id, turno_id=r.get("turno_id"), almacen=r["almacen"])
        return con_foto, conduce

    def guardar(self, rec_id, perfil, formulario, archivos=None):
        r = self._rec(rec_id)
        self._exigir(perfil, "llegada", r["almacen"])
        if r["estado"] == "Recibida":
            raise ErrorLlegada("La REC ya está recibida.")
        ok, motivo, _c = self.habilitada(rec_id)
        if not ok:
            raise ErrorLlegada(motivo)
        if r["estado"] not in L.ESTADOS_REC_LLEGADA:
            raise ErrorLlegada("La REC está %s: la llegada se cuenta cuando el conteo de existencia terminó." % r["estado"].lower())
        if r["estado"] == "Llegada contada" and not self._puede_confirmar(perfil, r):
            raise ErrorLlegada("El conteo de la llegada ya se cerró: un encargado lo confirma (o lo reabre para corregir).")
        lineas = [l for l in r["lineas"] if l.get("vino")]
        cap = L.capturar(formulario, lineas)
        if cap["errores"]:
            raise ErrorLlegada(" ".join(cap["errores"]))
        if r["estado"] == "Llegada contada":
            # 05/11: quien confirma ya vio lo esperado; cambiar una cantidad aquí sería corregir sin constancia: se reabre con su motivo
            cambios = L.cambios_de_conteo(lineas, cap["capturas"])
            if cambios:
                nombres = [next((l.get("descripcion") or m for l in lineas if str(l["master_id"]) == m), m) for m in cambios]
                raise ErrorLlegada("Para cambiar una cantidad (%s), reabra el conteo con su motivo." % ", ".join(nombres[:3]))
            cap["capturas"] = {}
        con_foto, conduce = self._fotos(rec_id, perfil, archivos, lineas)
        primera = r["estado"] not in ("Llegada en curso", "Llegada contada")
        if cap["capturas"] or con_foto or conduce or primera:
            ahora = self._ahora()
            self.rec.guardar_llegada(rec_id, cap["capturas"], perfil["usuario_id"], ahora)
            if primera:       # etapa 5: empezó la llegada: el mensaje 4 se cierra (quien cuenta se queda con la línea gris); la oficina sabe que se está recibiendo
                self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Contando usted", ahora), "contar", tipo="llegada.lista")
                self._etapa("etapa.recibiendo", r, M.etapa_recibiendo(r), datos={"por": perfil["usuario_id"]})
        return {"capturas": cap["capturas"], "con_foto": con_foto, "conduce": conduce}

    def terminar_conteo(self, rec_id, perfil, formulario=None, archivos=None):
        """
        Etapa 5, el primer paso de la llegada: el equipo terminó de contar (todo contado, cada avería con su foto). La REC queda
        «Llegada contada». Si quien contó es encargado, pasa derecho a confirmar (sin mensaje); si no, el mensaje 5 a los encargados.
        Devuelve {contada, confirmar}.
        """
        if formulario is not None:
            self.guardar(rec_id, perfil, formulario, archivos)
        r, lineas, fotos, con_foto, con_conduce, ev = self._evaluacion(rec_id, perfil)
        if r["estado"] == "Recibida":
            raise ErrorLlegada("La REC ya está recibida.")
        puede = self._puede_confirmar(perfil, r)
        if r["estado"] == "Llegada contada":
            return {"contada": True, "confirmar": puede}
        sin_contar = [(l.get("descripcion") or l["master_id"]) for l in lineas if l.get("recibido") is None]
        sin_foto = [(l.get("descripcion") or l["master_id"]) for l in lineas if L._num(l.get("averiado")) > L.TOL and str(l["master_id"]) not in con_foto]
        errores = []
        if sin_contar:
            errores.append("Faltan %d producto%s por contar (%s). Un cero también cuenta." % (len(sin_contar), "" if len(sin_contar) == 1 else "s", ", ".join(sin_contar[:3])))
        if sin_foto:
            errores.append("Cada avería lleva su foto: %s." % ", ".join(sin_foto[:3]))
        if errores:
            raise ErrorLlegada(" ".join(errores))
        ahora = self._ahora()
        self.rec.marcar_llegada_contada(rec_id, perfil["usuario_id"], ahora)
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Contando usted", ahora), "contar", tipo="llegada.lista")
        if not puede and self._encargados_ausentes(r["almacen"]):
            # 07/11: los encargados del almacén están todos marcados ausentes: la confirmación va directo a quien contó (sin mensaje:
            # está en la mini app y pasa a la confirmación; la tarea le queda en «Para usted ahora»)
            if self.rec.delegar_confirmacion(rec_id, perfil["usuario_id"], ahora, "ausentes"):
                puede = True
        elif not puede and self.avisador and not (self.rav and self.rav.eventos_abiertos(tipo="llegada.confirmar", entidad_id=rec_id)):
            self.avisador.emitir("llegada.confirmar", "recepcion", rec_id, r["almacen"], M.confirmar_llegada(r, perfil["nombre"], len(lineas)),
                                 [{"texto": "Confirmar", "accion": "confirmar", "datos": rec_id}], datos={"rec_id": rec_id, "conto": perfil["usuario_id"]})
        return {"contada": True, "confirmar": puede}

    def confirmar_por_ausencia(self, almacen, ahora):
        """
        07/11: ningún encargado confirmó una llegada contada en llegada.confirmar.ausencia_min (40 min: el recordatorio de los 20 y otros 20):
        la confirmación pasa a quien la contó, con «Confirmar la llegada de … · por ausencia de los encargados». La corre la jornada.
        """
        if not hasattr(self.rec, "llegadas_sin_confirmar"):
            return 0
        minutos = float(((self.avisador.plazos("llegada.confirmar") if self.avisador else None) or {}).get("ausencia_min") or 40)
        n = 0
        for x in self.rec.llegadas_sin_confirmar(almacen, ahora - timedelta(minutes=minutos)):
            if self.rec.delegar_confirmacion(x["rec_id"], x["llegada_contada_por"], ahora, "sin_respuesta"):
                self._avisar_delegada(x["rec_id"])
                n += 1
        return n

    def _avisar_delegada(self, rec_id):
        r = self.rec.rec(rec_id)
        p = self.ids.perfil(r.get("confirmar_delegado_a")) if r else None
        if not p or not self.avisador:
            return None
        lineas = [l for l in r["lineas"] if l.get("vino")]
        eid, _n = self.avisador.emitir("llegada.confirmar_ausencia", "recepcion", rec_id, r["almacen"], M.confirmar_por_ausencia(r, len(lineas)),
                                       [{"texto": "Confirmar", "accion": "confirmar", "datos": rec_id}], destinatarios=[p],
                                       datos={"rec_id": rec_id, "motivo": r.get("confirmar_delegado_motivo")})
        return eid

    def confirmar_testigo(self, rec_id, perfil, origen="bot"):
        """07/11: el testigo confirma que el chofer se negó a firmar el conduce (el botón «Confirmo» o la ficha)."""
        r = self._rec(rec_id)
        e = self.rec.entrega(rec_id) or {}
        if not e.get("sin_firma"):
            raise ErrorLlegada("Esta recepción no tiene un conduce sin firma.")
        if str(e.get("testigo_id") or "") != str(perfil.get("usuario_id")):
            raise ErrorLlegada("El testigo de este conduce es otra persona.")
        if e.get("testigo_confirmado_en"):
            raise ErrorLlegada("Ya lo confirmó.")
        ahora = self._ahora()
        self.rec.confirmar_testigo(rec_id, perfil["usuario_id"], ahora)
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Confirmado por usted", ahora), "testigo", tipo="conduce.testigo")
        return r

    def camion_salio(self, turno_id):
        """
        07/11: el camión salió (QR del chofer, mini app o bot). Lo sin OC todavía sin decidir de su REC vuelve al plazo normal de Compras
        (avisos.json: no_esperado.autorizar.recordar_min) y, si queda algo así, al encargado que confirmó le llega «Lo sin OC … quedó
        retenido: Compras no decidió», sin sonido. Nunca frena la salida.
        """
        if not self.avisador or not self.rav or not hasattr(self.rec, "por_turno"):
            return 0
        r0 = self.rec.por_turno(turno_id)
        r = self.rec.rec(r0["rec_id"]) if r0 else None
        if not r:
            return 0
        pend = [l for l in r.get("lineas") or [] if l.get("no_esperado") and l.get("autorizacion") == "pendiente"]
        normal = float((self.avisador.plazos("no_esperado.autorizar") or {}).get("recordar_min") or 240)
        for l in pend:
            for e in self.rav.eventos_abiertos(tipo="no_esperado.autorizar", entidad_id=l["linea_id"]):
                self.avisador.reprogramar_recordatorio(e["evento_id"], normal, M.no_esperado(r, l))
        if pend and r.get("estado") == "Recibida" and not self._hubo("no_esperado.retenido", "recepcion", r["rec_id"]):
            self.avisador.emitir("no_esperado.retenido", "recepcion", r["rec_id"], r["almacen"], M.sin_oc_retenido(r, [l.get("descripcion") or l["master_id"] for l in pend]),
                                 [{"texto": "Ver", "accion": "verrec", "datos": r["rec_id"]}], datos={"rec_id": r["rec_id"], "lineas": [l["linea_id"] for l in pend]},
                                 **I.para_quien_confirmo(r))
        return len(pend)

    def reabrir_conteo(self, rec_id, perfil, motivo=None, nota=None):
        """
        Etapa 5: un encargado devuelve la llegada a «en curso» para corregir el conteo; el mensaje 5 se cierra. 05/11: ya vio lo
        esperado, así que el motivo es obligatorio (llegada.MOTIVOS_REAPERTURA; «otro» con nota) y el conteo original se guarda
        como versión 1; cada línea que se corrija después queda como versión nueva. Después de confirmar ya no se reabre.
        """
        r = self._rec(rec_id)
        if not self._puede_confirmar(perfil, r):          # 07/11: también quien contó, si confirma por ausencia de los encargados
            raise ErrorLlegada("No tiene permiso para esto en el almacén %s." % r["almacen"])
        if r["estado"] == "Recibida":
            raise ErrorLlegada("La llegada ya se confirmó: ya no se reabre.")
        if r["estado"] != "Llegada contada":
            raise ErrorLlegada("La llegada no está contada (está %s)." % r["estado"].lower())
        motivo, nota, errores = L.validar_reapertura(motivo, nota)
        if errores:
            raise ErrorLlegada(" ".join(errores))
        ahora = self._ahora()
        self.rec.reabrir_llegada(rec_id, perfil["usuario_id"], ahora, motivo, nota)
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Reabierto por usted", ahora), "reabrir", tipo="llegada.confirmar")
        return True

    def _avisar_correccion(self, r):
        """
        05/11: si el conteo de la llegada se corrigió después de ver lo esperado, la bandera alta para auditoría («conteo.corregido»,
        del bot de auditoría: en la transición le llega al Admin con «(auditoría)»). Una vez por recepción, al confirmar.
        """
        if not self.avisador or not hasattr(self.rec, "correcciones_de"):
            return
        try:
            # solo las líneas que quedaron distintas del conteo a ciegas (rec.linea.corregida)
            lineas = [l["linea_id"] for l in (self.rec.rec(r["rec_id"]) or {}).get("lineas") or [] if l.get("corregida")]
            if not lineas:
                return
            c = self.rec.correcciones_de(r["rec_id"])
            reap = c["reaperturas"][-1] if c["reaperturas"] else {}
            motivo = L.TEXTO_REAPERTURA.get(reap.get("motivo"), reap.get("motivo") or "")
            self.avisador.emitir("conteo.corregido", "recepcion", r["rec_id"], r["almacen"], M.conteo_corregido(r, len(lineas), motivo, reap.get("nota")),
                                 [{"texto": "Ver", "accion": "verexp", "datos": r["rec_id"]}],
                                 datos={"lineas": len(lineas), "motivo": reap.get("motivo"), "reaperturas": len(c["reaperturas"])})
        except Exception:  # noqa: BLE001 — la confirmación ya quedó; la bandera también sale en el expediente
            log.exception("aviso de la corrección del conteo de la %s", r.get("rec_id"))

    def _esperado_vigente(self, r, lineas):
        """04/11: lo esperado medido otra vez al confirmar (llegada.esperado_vigente), con las otras REC del servicio de las mismas OC."""
        ocs = sorted({str(o["orden_oc"]) for l in lineas if not l.get("no_esperado") for o in l.get("ocs") or []})
        if not ocs or not hasattr(self.rec, "recs_de_ocs"):
            return {}
        try:
            otras = sorted({x["rec_id"] for x in self.rec.recs_de_ocs(r["almacen"], ocs) if x["rec_id"] != r["rec_id"]})
            return L.esperado_vigente(lineas, [self.rec.rec(x) for x in otras], r.get("creada_en"))
        except Exception:  # noqa: BLE001 — sin la medida nueva se confirma con lo esperado al crear
            log.exception("lo esperado vigente de la %s", r.get("rec_id"))
            return {}

    def _evaluacion(self, rec_id, perfil):
        r = self._rec(rec_id)
        self._exigir(perfil, "llegada", r["almacen"])
        lineas = [l for l in r["lineas"] if l.get("vino")]
        vig = self._esperado_vigente(r, lineas) if r.get("estado") != "Recibida" else {}
        if vig:
            lineas = [dict(l, esperado=vig[l["linea_id"]]["esperado"],
                           ocs=[dict(o, esperado=vig[l["linea_id"]]["ocs"].get(str(o["orden_oc"]), o.get("esperado"))) for o in l.get("ocs") or []])
                      if l["linea_id"] in vig else l for l in lineas]
        r = dict(r, esperado_vigente=vig)
        fotos = self.rec.fotos(rec_id)
        con_foto = {str(l["master_id"]) for l in lineas for f in fotos if f["uso"] == "averia" and f.get("linea_id") == l["linea_id"]}
        con_conduce = any(f["uso"] == "conduce" for f in fotos)
        return r, lineas, fotos, con_foto, con_conduce, L.evaluar_entrega(lineas)

    def resumen(self, rec_id, perfil):
        """
        Lo que la pantalla muestra antes de confirmar (21/10): qué falta por contar, qué avería no tiene foto, en qué productos
        falta mercancía (sin cantidades), en cuáles llegó de más (con la cantidad, para decidir si es bonificación), si hace
        falta el conduce y los ceros. No cambia nada.
        """
        r, lineas, fotos, con_foto, con_conduce, ev = self._evaluacion(rec_id, perfil)
        if r["estado"] == "Recibida":
            raise ErrorLlegada("La REC ya está recibida.")
        base = {"ok": True, "estado": r["estado"], "puede_confirmar": self._puede_confirmar(perfil, r),
                "sin_contar": [(l.get("descripcion") or l["master_id"]) for l in lineas if l.get("recibido") is None],
                "sin_foto": [(l.get("descripcion") or l["master_id"]) for l in lineas if L._num(l.get("averiado")) > L.TOL and str(l["master_id"]) not in con_foto],
                "ceros": [l["master_id"] for l in lineas if l.get("recibido") is not None and float(l["recibido"]) == 0]}
        if not base["puede_confirmar"]:          # etapa 5: el equipo no ve lo esperado ni lo que llegó de más: eso es de la confirmación del encargado
            return base
        return dict(base, tipo=ev["tipo"],
                    faltantes=[{"master_id": f["master_id"], "descripcion": f["descripcion"]} for f in ev["faltantes"]],
                    sobrantes=[{"master_id": s["master_id"], "descripcion": s["descripcion"], "sobrante": s["sobrante"]} for s in ev["sobrantes"]],
                    conduce_requerido=bool(ev["faltantes"]), conduce_ya=con_conduce)

    # ── etapa 5 (E3): el costo de la OC, el conduce de devolución y la oficina ──
    def _costos(self, r, lineas):
        """{master: costo por unidad} a precio de la OC (SIC, solo SELECT). Sin SIC o con error, nada: el correo dice «sin precio»."""
        if not self.sic or not getattr(self.sic, "disponible", False) or not hasattr(self.sic, "costos_oc"):
            return {}
        try:
            ordenes = sorted({str(o["orden_oc"]) for l in lineas for o in (l.get("ocs") or [])})
            costos_oc = {o: self.sic.costos_oc(o) for o in ordenes}
            familias = {str(l["master_id"]): self.sic.familia(l["master_id"]) for l in lineas}
            return O.costos_por_master(lineas, costos_oc, familias)
        except Exception:  # noqa: BLE001
            log.exception("costos de la OC de la %s", r["rec_id"])
            return {}

    def _adjuntos(self, r, turno, docs=()):
        """Lo que va con el correo «finalizada» (D8): la factura (las fotos del turno), el conduce firmado y las averías (fotos de la REC), el conduce en PDF."""
        out = []
        t = turno or {}
        for i, f in enumerate(t.get("fotos") or [], start=1):
            out.append({"tipo": "foto_turno", "id": f["id"], "turno_id": t["id"], "nombre": f.get("nombre") or ("factura_%d.jpg" % i)})
        for f in self.rec.fotos(r["rec_id"]):
            out.append({"tipo": "foto", "id": f["foto_id"], "rec_id": r["rec_id"], "nombre": "%s_%s.%s" % (f["uso"], str(f["foto_id"])[:8], _EXT.get(f.get("tipo"), "jpg"))})
        for d in docs or []:
            out.append({"tipo": "documento", "id": d["documento_id"], "rec_id": r["rec_id"], "nombre": d["nombre"]})
        return out

    def emitir_conduce(self, rec_id, perfil, lineas, origen="miniapp"):
        """
        El conduce de devolución en PDF (D4, D4b, D4c): un documento por recepción y evento con todas las líneas que vuelven en ese
        momento ([{master_id, descripcion, cantidad, umb, motivo, clase}]). Queda en rec.documento y sale como documento por Telegram
        a los encargados del almacén (lo imprimen) y a Compras (constancia). Devuelve el documento (sin los bytes) o None.
        """
        if not lineas:
            return None
        r = self._rec(rec_id)
        turno = self._turno_de(r)
        ocs = O.ocs_de(r)
        ahora = self._ahora()
        empresa = self._empresa()

        def generar(numero, folio=None):
            return PDF.nombre_archivo(rec_id, numero, folio), PDF.generar(empresa, r, numero, lineas, perfil.get("nombre") or "servicio de recepción", ahora, turno, ocs, folio=folio)

        doc = self.rec.crear_documento(rec_id, "conduce_devolucion", lineas, generar, perfil["usuario_id"], origen)
        if self.avisador:
            try:
                self.avisador.emitir("conduce.devolucion", "recepcion", rec_id, r["almacen"], M.conduce(r, len(lineas), D.resumen(lineas), doc.get("folio")),
                                     [{"texto": "Ver", "accion": "verrec", "datos": rec_id}],
                                     adjuntos=[{"tipo": "documento", "id": doc["documento_id"], "rec_id": rec_id, "nombre": doc["nombre"]}],
                                     ademas=[perfil["usuario_id"]] if perfil.get("usuario_id") not in (None, "", "servicio") else [],   # 05/11: quien lo crea lo imprime
                                     **I.para_quien_confirmo(r),          # 06/11: de los encargados, solo el que confirmó (07/11: o quien contó, por ausencia)
                                     datos={"documento_id": doc["documento_id"], "numero": doc["numero"], "folio": doc.get("folio"), "lineas": len(lineas), "origen": origen})
            except Exception:  # noqa: BLE001
                log.exception("aviso del conduce de la %s", rec_id)
        return doc

    def _motivos(self):
        return self.par.motivos_devolucion() if (self.par and hasattr(self.par, "motivos_devolucion")) else [dict(m) for m in MOTIVOS_DEVOLUCION]

    def _copia_conduce(self, r, lineas_finales, entrega, perfil, doc, conduce_lineas, turno):
        """
        04/11: la copia rec.llegada con el folio del conduce: el WMS corrige Q y K (lo que se quedó, ya guardado en las líneas),
        suma el folio a los documentos de la REC y deja su fila en WMS_Logistica_Historial (idempotente por REC + usuario + documentos).
        """
        if not doc:
            return
        ev = L.evaluar_entrega(lineas_finales)
        copia = L.datos_rec_llegada(r, lineas_finales, ev, dict(entrega, tipo=entrega.get("tipo") or ev["tipo"]), perfil["nombre"], (turno or {}).get("salida"), False, {})
        copia["docs_extra"] = [doc.get("folio") or doc["nombre"]]
        detalle = "; ".join("%s ×%s (%s)" % (l["descripcion"], "{:g}".format(float(l["cantidad"])), l["motivo"]) for l in conduce_lineas)
        copia["historial"]["documentos"] = "Conduce de devolución %s: %s" % (doc.get("folio") or doc["nombre"], detalle)
        try:
            self.rec.anotar_cambio("rec.llegada", copia, rec_id=r["rec_id"], turno_id=r.get("turno_id"), almacen=r["almacen"])
        except Exception:  # noqa: BLE001
            log.exception("copia del conduce de la %s", r["rec_id"])

    def confirmar(self, rec_id, perfil, formulario, archivos=None):
        """
        Guarda lo tecleado y cierra la llegada: el servicio clasifica (completa, incompleta, con sobrante) sin discutir; el
        encargado decide en la puerta qué hacer con lo que llegó de más (s_<master> = bonificacion | devuelto); el conduce
        firmado es obligatorio si falta mercancía o si algo vuelve en el camión. La REC queda Recibida, lo que entró viaja al
        WMS; E3: el costo de la OC queda en la línea, lo que vuelve sale en el conduce de devolución y la oficina recibe
        «recepción finalizada» (Telegram y correo con sus adjuntos).
        """
        r0 = self._rec(rec_id)
        if not self._puede_confirmar(perfil, r0):                            # etapa 5: confirma un encargado (07/11: o quien contó, por ausencia)
            raise ErrorLlegada("No tiene permiso para esto en el almacén %s." % r0["almacen"])
        if r0["estado"] == "Recibida":
            raise ErrorLlegada("La REC ya está recibida.")
        if r0["estado"] != "Llegada contada":
            self.terminar_conteo(rec_id, perfil, formulario, archivos)       # el encargado contó y confirma de una vez
        else:
            self.guardar(rec_id, perfil, formulario, archivos)               # sus ajustes antes de confirmar
        r, lineas, fotos, con_foto, con_conduce, ev = self._evaluacion(rec_id, perfil)
        decisiones = L.decisiones_sobrante(formulario, ev["sobrantes"])
        aplicados = L.aplicar_sobrantes(ev, decisiones)
        # 04/11: lo que vuelve en el camión lo decide el encargado (v_/vm_/vn_ por producto), con el no esperado rechazado por Compras
        # ya puesto. Como en Logística del WMS, lo que vuelve no es recibido: se resta y queda como faltante de la OC.
        motivos = self._motivos()
        disponible = {str(l["master_id"]): (aplicados.get(str(l["master_id"])) or {}).get("recibido", l.get("recibido")) for l in lineas if l.get("recibido") is not None}
        devs, err_dev = D.capturar(formulario, lineas, disponible, motivos)
        cambios, lineas_dev = D.aplicar(lineas, disponible, devs, motivos)
        finales = [dict(l, recibido=cambios[str(l["master_id"])]["recibido"], averiado=cambios[str(l["master_id"])]["averiado"]) if str(l["master_id"]) in cambios
                   else (dict(l, recibido=disponible[str(l["master_id"])]) if str(l["master_id"]) in disponible else l) for l in lineas]
        ev_final = L.evaluar_entrega(finales)
        ev_val = dict(ev, faltantes=ev_final["faltantes"])                      # lo que volvió cuenta como faltante; los sobrantes, los de la puerta
        errores = L.validar_confirmacion(lineas, con_foto, ev_val, con_conduce, decisiones) + err_dev
        if devs and not con_conduce and not any("conduce firmado" in x for x in errores):   # también si solo vuelve el no esperado rechazado
            errores.append("Vuelve mercancía en %d producto(s): agregue la foto del conduce firmado." % len(devs))
        # 07/11: el chofer se negó a firmar: la foto del conduce sin firma y un testigo del equipo (no quien confirma)
        f_ = formulario if formulario is not None else {}
        sin_firma = str(f_.get("sin_firma") or "").strip().lower() in ("1", "on", "si", "sí", "true")
        testigo = str(f_.get("testigo") or "").strip()
        if sin_firma:
            requerido = bool(ev_val["faltantes"] or devs or [s for s in ev["sobrantes"] if decisiones.get(str(s["master_id"])) == "devuelto"])
            errores = [x.replace("foto del conduce firmado", "foto del conduce sin firma") for x in errores]
            if not requerido:
                errores.append("Esta entrega no lleva conduce: quite «El chofer se negó a firmar».")
            elif testigo not in {p["usuario_id"] for p in self.testigos_posibles(r, perfil)}:
                errores.append("Elija un testigo del equipo (no puede ser quien confirma).")
        if errores:
            raise ErrorLlegada(" ".join(errores))
        ahora = self._ahora()
        nota = str((formulario.get("nota") if formulario is not None else "") or "").strip()[:300]
        tipo = ev["tipo"] if ev["sobrantes"] else ev_final["tipo"]
        ev_val["tipo"] = tipo
        entrega = {"tipo": tipo, "declarada": "", "nota": nota, "faltantes": len(ev_final["faltantes"]), "sobrantes": len(ev["sobrantes"]),
                   "confirmada_por": perfil["usuario_id"], "confirmada_en": self._iso(ahora),
                   "foto_conduce_id": next((f["foto_id"] for f in fotos if f["uso"] == "conduce"), None),
                   "sin_firma": sin_firma, "testigo_id": testigo if sin_firma else None}
        aplicados2 = {m: (dict(a, recibido=cambios[m]["recibido"]) if m in cambios else a) for m, a in aplicados.items()}
        recibido_final = {m: (cambios[m]["recibido"] if m in cambios else v) for m, v in disponible.items()}
        repartos = {l["linea_id"]: L.repartir_recibido(recibido_final[str(l["master_id"])], l.get("ocs") or []) for l in lineas if str(l["master_id"]) in recibido_final}
        tot = dict(ev["totales"], recibido=round(ev["totales"]["recibido"] - sum(d["cantidad"] for d in devs.values()), 4),
                   averiado=round(sum(float(l.get("averiado") or 0) for l in finales if l.get("recibido") is not None), 4))
        ev_copia = dict(ev_val, totales=tot)                                     # el historial del WMS con lo que se quedó
        turno = self.alm.obtener(r["turno_id"]) if r.get("turno_id") else None
        copia = L.datos_rec_llegada(r, finales, ev_copia, entrega, perfil["nombre"], (turno or {}).get("salida"), con_conduce, aplicados2)
        self.rec.confirmar_llegada(rec_id, repartos, aplicados2, entrega, perfil["usuario_id"], ahora, [("rec.llegada", copia)], devoluciones=cambios,
                                   esperados=r.get("esperado_vigente"))
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Llegada confirmada por usted", ahora), "confirmar", tipo="llegada.lista")
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Llegada confirmada por usted", ahora), "confirmar", tipo="llegada.confirmar")
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Llegada confirmada por usted", ahora), "confirmar", tipo="llegada.confirmar_ausencia")
        self._avisar_correccion(r)
        self._avisar_confirmacion_especial(rec_id, perfil, sin_firma, testigo)            # 05/11: el conteo se corrigió después de ver lo esperado: bandera alta para auditoría
        # E3: el costo de la OC para el RD$ del correo (se guarda para no volver a consultar)
        costos = self._costos(r, lineas)
        if costos and hasattr(self.rec, "poner_costos"):
            try:
                self.rec.poner_costos(rec_id, costos)
            except Exception:  # noqa: BLE001
                log.exception("costo de la OC de la %s", rec_id)
        r2 = self.rec.rec(rec_id)
        lineas2 = [l for l in r2["lineas"] if l.get("vino")]
        docs = self.rec.documentos(rec_id) if hasattr(self.rec, "documentos") else []
        # E3 (D4b) y 04/11: lo que vuelve en el camión (lo de más que no se recibe en la puerta y lo que el encargado devolvió, con el no
        # esperado rechazado por Compras) sale en un conduce con su folio; la copia con el folio va al WMS.
        vuelve = O.que_vuelve(lineas2, aplicados, docs) + lineas_dev
        doc = None
        if vuelve:
            try:
                doc = self.emitir_conduce(rec_id, perfil, vuelve, "miniapp")
                if doc:
                    docs = list(docs) + [doc]
                    self._copia_conduce(r2, lineas2, self.rec.entrega(rec_id) or entrega, perfil, doc, vuelve, turno)
            except Exception:  # noqa: BLE001
                log.exception("conduce de la %s", rec_id)
        # E3: «recepción finalizada» a la oficina: Telegram (dos líneas) y correo (la REC para la Referencia, RD$ a precio de la OC, adjuntos)
        entrega2 = dict(self.rec.entrega(rec_id) or entrega)
        if entrega2.get("sin_firma"):
            entrega2["testigo_nombre"] = self._nombre(entrega2.get("testigo_id"))
        n_afectados = len(ev_final["faltantes"]) if tipo == "incompleta" else (len(ev["sobrantes"]) if tipo == "sobrante" else 0)
        sigue = self._sigue_en(r2) if tipo == "incompleta" else []
        correo = CO.finalizada(r2, lineas2, entrega2, turno, perfil["nombre"], O.ocs_de(r2), docs, self._empresa(), sigue=sigue)
        self._etapa("etapa.finalizada", r2, M.etapa_finalizada(r2, tipo, n_afectados, sigue, testigo_sin_firma=entrega2.get("testigo_nombre")), html=correo["html"],
                    adjuntos=self._adjuntos(r2, turno, docs),
                    datos={"tipo": tipo, "faltantes": len(ev_final["faltantes"]), "sobrantes": len(ev["sobrantes"]), "faltante_rd": correo["faltante_rd"],
                           "averiado_rd": correo["averiado_rd"], "conduce": [d["documento_id"] for d in docs], "sigue_en": sigue})
        texto = L.resumen_confirmacion(ev_val, aplicados)
        if lineas_dev:
            texto += " Vuelven en el camión %s producto%s: conduce %s." % (len(lineas_dev), "" if len(lineas_dev) == 1 else "s", (doc or {}).get("folio") or "de devolución")
        return {"evaluacion": ev_val, "aplicados": aplicados, "texto": texto, "conduce": doc, "devoluciones": devs}

    def _avisar_confirmacion_especial(self, rec_id, perfil, sin_firma, testigo):
        """
        07/11, al confirmar: el testigo del conduce sin firma recibe «Confirma que el chofer … se negó a firmar» con [Confirmo]; y para
        auditoría (en la transición, al Admin con «(auditoría)») «Chofer se negó a firmar» y «Confirmó quien contó» cuando la confirmación
        pasó a quien contó por ausencia de los encargados. Nunca frena la confirmación.
        """
        if not self.avisador:
            return
        try:
            r = self.rec.rec(rec_id)
            if sin_firma and testigo:
                p = self.ids.perfil(testigo)
                nombre_t = (p or {}).get("nombre") or testigo
                if p:
                    self.avisador.emitir("conduce.testigo", "recepcion", rec_id, r["almacen"], M.testigo_sin_firma(r, perfil.get("nombre")),
                                         [{"texto": "Confirmo", "accion": "testigo", "datos": rec_id}], destinatarios=[p], datos={"rec_id": rec_id, "testigo": testigo})
                self.avisador.emitir("conduce.sin_firma", "recepcion", rec_id, r["almacen"], M.sin_firma_aud(r, nombre_t),
                                     [{"texto": "Ver", "accion": "verexp", "datos": rec_id}], datos={"rec_id": rec_id, "testigo": testigo})
            if r.get("confirmar_delegado_a") and str(r["confirmar_delegado_a"]) == str(perfil.get("usuario_id")):
                self.avisador.emitir("llegada.confirmo_conto", "recepcion", rec_id, r["almacen"], M.confirmo_conto_aud(r, perfil.get("nombre"), r.get("confirmar_delegado_motivo")),
                                     [{"texto": "Ver", "accion": "verexp", "datos": rec_id}], datos={"rec_id": rec_id, "motivo": r.get("confirmar_delegado_motivo")})
        except Exception:  # noqa: BLE001  (la llegada ya quedó confirmada; lo demás está en el expediente)
            log.exception("avisos de la confirmación de la %s", rec_id)

    def _sigue_en(self, r):
        """04/11 (apartar solo lo contado): las otras REC abiertas con alguna OC de esta, para «la OC sigue en la otra REC»."""
        if not hasattr(self.rec, "recs_de_ocs"):
            return []
        try:
            vistos = {}
            for x in self.rec.recs_de_ocs(r["almacen"], O.ocs_de(r)):
                if x["rec_id"] != r["rec_id"] and x.get("estado") not in ("Recibida", "Cancelada"):
                    vistos.setdefault((str(x["orden_oc"]), x["rec_id"]), {"orden": str(x["orden_oc"]), "rec_id": x["rec_id"], "turno": x.get("turno_numero")})
            return list(vistos.values())
        except Exception:  # noqa: BLE001 — el aviso sale igual, sin esa línea
            log.exception("otras REC con la OC de la %s", r.get("rec_id"))
            return []

    def devolver(self, rec_id, perfil, formulario):
        """
        04/11: el conduce que el encargado crea después de confirmar, en la ficha, mientras el camión siga en el patio (lo que se
        descubre al estibar, o el no esperado que Compras rechazó tarde). Lo que vuelve se resta de lo recibido y de la avería, la
        entrega se reclasifica, la OC suelta la reserva y el WMS recibe Q y K corregidas con el folio. Devuelve {conduce, texto}.
        """
        r = self._rec(rec_id)
        self._exigir(perfil, "devolver", r["almacen"])
        motivo_no = self.puede_devolver_aun(r)
        if motivo_no:
            raise ErrorLlegada(motivo_no)
        lineas = [l for l in r["lineas"] if l.get("vino") and l.get("recibido") is not None]
        motivos = self._motivos()
        disponible = {str(l["master_id"]): float(l.get("recibido") or 0) for l in lineas}
        devs, errores = D.capturar(formulario, lineas, disponible, motivos)
        if errores:
            raise ErrorLlegada(" ".join(errores))
        if not devs:
            raise ErrorLlegada("Diga qué vuelve en el camión: la cantidad y el motivo de al menos un producto.")
        cambios, lineas_dev = D.aplicar(lineas, disponible, devs, motivos)
        finales = [dict(l, recibido=cambios[str(l["master_id"])]["recibido"], averiado=cambios[str(l["master_id"])]["averiado"]) if str(l["master_id"]) in cambios else l
                   for l in lineas]
        ev_final = L.evaluar_entrega(finales)
        e0 = self.rec.entrega(rec_id) or {}
        tipo = e0.get("tipo") if e0.get("tipo") == "sobrante" else ev_final["tipo"]
        repartos = {l["linea_id"]: L.repartir_recibido(cambios[str(l["master_id"])]["recibido"], l.get("ocs") or []) for l in lineas if str(l["master_id"]) in cambios}
        ahora = self._ahora()
        self.rec.devolver(rec_id, cambios, repartos, {"tipo": tipo, "faltantes": len(ev_final["faltantes"])}, perfil["usuario_id"], ahora)
        r2 = self.rec.rec(rec_id)
        lineas2 = [l for l in r2["lineas"] if l.get("vino")]
        doc = self.emitir_conduce(rec_id, perfil, lineas_dev, "miniapp")
        self._copia_conduce(r2, lineas2, dict(self.rec.entrega(rec_id) or e0, confirmada_en=self._iso(ahora)), perfil, doc, lineas_dev, self._turno_de(r2))
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], M.hecho("Conduce %s creado por usted" % ((doc or {}).get("folio") or ""), ahora), "devolver",
                            tipo="devolucion.pendiente")
        return {"conduce": doc, "texto": "Conduce %s: vuelven %s producto%s en el camión." % ((doc or {}).get("folio") or "", len(lineas_dev), "" if len(lineas_dev) == 1 else "s")}

    def lineas_para_devolver(self, rec_id):
        """04/11: lo que la pantalla del conduce ofrece (lo que se quedó) y lo forzado (el no esperado rechazado que todavía no volvió)."""
        r = self._rec(rec_id)
        lineas = [l for l in r["lineas"] if l.get("vino") and l.get("recibido") is not None]
        disponible = {str(l["master_id"]): float(l.get("recibido") or 0) for l in lineas}
        return lineas, D.forzadas(lineas, disponible), self._motivos()

    def decidir_sobrante(self, rec_id, perfil, decision, nota="", origen="miniapp"):
        r = self._rec(rec_id)
        self._exigir(perfil, "decidir_sobrante", r["almacen"])
        e = self.rec.entrega(rec_id)
        if not e or e["tipo"] != "sobrante":
            raise ErrorLlegada("Esta REC no tiene sobrante retenido.")
        if any(l.get("sobrante_tipo") for l in r["lineas"]):
            raise ErrorLlegada("Lo que llegó de más lo decidió el almacén en la puerta (bonificación o no recibido); aquí ya no se decide.")
        if e.get("decision_compras"):
            raise ErrorLlegada("El sobrante ya se decidió: %s." % e["decision_compras"])
        if decision not in L.DECISIONES_SOBRANTE:
            raise ErrorLlegada("Elija aceptar o devolver.")
        nota = str(nota or "").strip()[:300]
        ahora = self._ahora()
        e2 = self.rec.decidir_sobrante(rec_id, decision, nota, perfil["usuario_id"], ahora, lambda ent: L.datos_rec_entrega(r, ent, perfil["nombre"]), origen)
        self.cerrar_eventos("recepcion", rec_id, perfil["usuario_id"], "%s · sobrante %s por %s" % (rec_id, "aceptado" if decision == "aceptar" else "devuelto", L.html.escape(perfil["nombre"])), decision, tipo="entrega.sobrante")
        return e2
