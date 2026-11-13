# -*- coding: utf-8 -*-
"""
repositorio_av.py - La persistencia de los avisos (esquema av), corte 2, F1; etapa 5.

Un evento nace con su id; de él cuelgan avisos, uno por destinatario y clase (aviso, recordatorio,
escalamiento, edición, borrado), cada uno con su hora programada, si suena y sus adjuntos. El despachador
toma los pendientes cuya hora llegó; cuando alguien atiende el evento, los pendientes se cancelan, el
mensaje de quien actuó se edita y los de los demás se borran. Un aviso «retirado» ya no está en el chat
(lo borró un borrado, lo reemplazó un recordatorio o lo dejó sin botones una edición).
"""
import json
import uuid
from datetime import datetime, timedelta, timezone

from base_sql import conectar

TZ = timezone(timedelta(hours=-4), "AST")
CLASES_VISIBLES = ("aviso", "recordatorio", "escalamiento")


def _iso(m):
    return m.isoformat(timespec="seconds") if m else None


def _fila(f):
    for k in ("botones", "adjuntos"):
        if f.get(k):
            try:
                f[k] = json.loads(f[k])
            except ValueError:
                f[k] = None
    if "suena" in f:
        f["suena"] = bool(f["suena"]) if f["suena"] is not None else True
    return f


class RepoAvisos:
    def __init__(self, base, reloj=None):
        self.base = base
        self.reloj = reloj or (lambda: datetime.now(TZ))

    def _con(self):
        return conectar(self.base)

    def ahora(self):
        return self.reloj().astimezone(TZ)

    # ── eventos ────────────────────────────────────────────────────────────
    def crear_evento(self, tipo, entidad, entidad_id, almacen="", datos=None):
        eid = str(uuid.uuid4())
        with self._con() as con:
            con.ejecutar("INSERT INTO {a}.evento (evento_id, tipo, entidad, entidad_id, almacen, datos, creado_en) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (eid, tipo, entidad, str(entidad_id), str(almacen or ""), json.dumps(datos, ensure_ascii=False) if datos is not None else None, _iso(self.ahora())))
        return eid

    def evento(self, evento_id):
        with self._con() as con:
            e = con.uno("SELECT * FROM {a}.evento WHERE evento_id = ?", (str(evento_id),))
        if e and e.get("datos"):
            try:
                e["datos"] = json.loads(e["datos"])
            except ValueError:
                pass
        return e

    def eventos_abiertos(self, tipo=None, entidad=None, entidad_id=None):
        sql, args = "SELECT * FROM {a}.evento WHERE atendido_en IS NULL", []
        for col, v in (("tipo", tipo), ("entidad", entidad), ("entidad_id", entidad_id)):
            if v is not None:
                sql += " AND %s = ?" % col
                args.append(str(v))
        with self._con() as con:
            return con.todos(sql + " ORDER BY creado_en", args)

    def hubo_evento(self, tipo, entidad=None, entidad_id=None):
        """Etapa 5 (E3): ¿ya nació un evento de ese tipo para esa entidad (abierto o cerrado)? Para no anunciar dos veces una etapa."""
        sql, args = "SELECT TOP 1 evento_id FROM {a}.evento WHERE tipo = ?", [str(tipo)]
        for col, v in (("entidad", entidad), ("entidad_id", entidad_id)):
            if v is not None:
                sql += " AND %s = ?" % col
                args.append(str(v))
        with self._con() as con:
            return con.uno(sql, args) is not None

    def eventos_de_entidades(self, entidad_ids):
        """E5: todos los eventos (abiertos o cerrados) de esas entidades, con sus avisos (sin el texto), para el expediente."""
        ids_ = [str(x) for x in (entidad_ids or []) if x]
        if not ids_:
            return []
        with self._con() as con:
            evs = con.todos("SELECT * FROM {a}.evento WHERE entidad_id IN (%s) ORDER BY creado_en, evento_id" % ",".join("?" * len(ids_)), ids_)
            for e in evs:
                e["avisos"] = con.todos("SELECT aviso_id, destinatario_id, canal, clase, estado, enviado_en, programado_para, intentos FROM {a}.aviso WHERE evento_id = ? ORDER BY aviso_id", (e["evento_id"],))
        for e in evs:
            if e.get("datos"):
                try:
                    e["datos"] = json.loads(e["datos"])
                except ValueError:
                    pass
        return evs

    def atender_evento(self, evento_id, por, accion):
        """
        Cierra el evento (si estaba abierto): cancela los avisos pendientes y devuelve los mensajes que siguen en los
        chats de Telegram (para editarlos o borrarlos). ('ok' | 'ya_atendido' | 'no_existe', visibles).
        """
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            e = con.uno("SELECT evento_id, atendido_en FROM {a}.evento WITH (UPDLOCK, ROWLOCK) WHERE evento_id = ?", (str(evento_id),))
            if not e:
                return "no_existe", []
            if e["atendido_en"]:
                return "ya_atendido", []
            con.ejecutar("UPDATE {a}.evento SET atendido_en = ?, atendido_por = ?, atendido_con = ? WHERE evento_id = ?",
                         (ahora, str(por or "")[:20], str(accion or "")[:40], e["evento_id"]))
            con.ejecutar("UPDATE {a}.aviso SET estado = 'cancelado' WHERE evento_id = ? AND estado = 'pendiente'", (e["evento_id"],))
            visibles = con.todos("""SELECT * FROM {a}.aviso WHERE evento_id = ? AND estado = 'enviado' AND canal = 'telegram' AND mensaje_id IS NOT NULL
                                    AND clase IN ('aviso', 'recordatorio', 'escalamiento') ORDER BY aviso_id""", (e["evento_id"],))
        return "ok", [_fila(v) for v in visibles]

    # ── avisos ─────────────────────────────────────────────────────────────
    def programar(self, evento_id, destinatario_id, canal, direccion, clase, texto, botones, programado_para, mensaje_id=None, html=None, suena=True, adjuntos=None):
        """`html` (F6): el cuerpo del correo cuando no basta el texto; `suena` y `adjuntos` (etapa 5): sonido y archivos que van con el mensaje."""
        with self._con() as con:
            return con.escalar("""SET NOCOUNT ON;
                INSERT INTO {a}.aviso (evento_id, destinatario_id, canal, direccion, clase, texto, botones, programado_para, estado, mensaje_id, html, suena, adjuntos)
                OUTPUT inserted.aviso_id VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pendiente', ?, ?, ?, ?)""",
                               (str(evento_id), str(destinatario_id), canal, str(direccion), clase, texto,
                                json.dumps(botones, ensure_ascii=False) if botones else None, _iso(programado_para), mensaje_id, html,
                                1 if suena else 0, json.dumps(adjuntos, ensure_ascii=False) if adjuntos else None))

    def pendientes(self, ahora=None, limite=50):
        """Los avisos cuya hora llegó, del evento todavía abierto (las ediciones y los borrados salen aunque esté atendido)."""
        ahora = _iso(ahora or self.ahora())
        with self._con() as con:
            filas = con.todos("""SELECT TOP (?) v.*, e.tipo, e.entidad, e.entidad_id, e.almacen, e.atendido_en
                                 FROM {a}.aviso v JOIN {a}.evento e ON e.evento_id = v.evento_id
                                 WHERE v.estado = 'pendiente' AND v.programado_para <= ? AND (v.proximo_intento IS NULL OR v.proximo_intento <= ?)
                                 AND (e.atendido_en IS NULL OR v.clase IN ('edicion', 'borrado'))
                                 ORDER BY v.programado_para, v.aviso_id""", (int(limite), ahora, ahora))
        return [_fila(f) for f in filas]

    def marcar_enviado(self, aviso_id, mensaje_id):
        with self._con() as con:
            con.ejecutar("UPDATE {a}.aviso SET estado = 'enviado', mensaje_id = ?, enviado_en = ?, error = NULL WHERE aviso_id = ?",
                         (None if mensaje_id is None else str(mensaje_id)[:60], _iso(self.ahora()), int(aviso_id)))

    def marcar_fallo(self, aviso_id, error, proximo_intento=None):
        """Con proximo_intento sigue pendiente (reintento); sin él queda fallido."""
        with self._con() as con:
            con.ejecutar("UPDATE {a}.aviso SET intentos = intentos + 1, error = ?, proximo_intento = ?, estado = ? WHERE aviso_id = ?",
                         (str(error or "")[:400], _iso(proximo_intento), "pendiente" if proximo_intento else "fallido", int(aviso_id)))

    def marcar_retirado(self, aviso_id):
        """Etapa 5: el mensaje ya no está en el chat (borrado, reemplazado o editado sin botones)."""
        with self._con() as con:
            con.ejecutar("UPDATE {a}.aviso SET estado = 'retirado' WHERE aviso_id = ? AND estado = 'enviado'", (int(aviso_id),))

    def retirar_mensaje(self, evento_id, mensaje_id):
        """Etapa 5: después de un borrado o una edición, el aviso que tenía ese mensaje queda retirado."""
        with self._con() as con:
            return con.ejecutar("""UPDATE {a}.aviso SET estado = 'retirado' WHERE evento_id = ? AND mensaje_id = ? AND estado = 'enviado'
                                   AND clase IN ('aviso', 'recordatorio', 'escalamiento')""", (str(evento_id), str(mensaje_id)))

    def visibles(self, evento_id, destinatario_id=None):
        """Etapa 5: los mensajes de Telegram de este evento que siguen en los chats (enviados, con ID y sin retirar)."""
        sql, args = """SELECT * FROM {a}.aviso WHERE evento_id = ? AND estado = 'enviado' AND canal = 'telegram' AND mensaje_id IS NOT NULL
                       AND clase IN ('aviso', 'recordatorio', 'escalamiento')""", [str(evento_id)]
        if destinatario_id is not None:
            sql += " AND destinatario_id = ?"
            args.append(str(destinatario_id))
        with self._con() as con:
            return [_fila(f) for f in con.todos(sql + " ORDER BY aviso_id", args)]

    def poner_suena(self, evento_id, suena, clase="aviso"):
        """Etapa 5 («le toca»): los avisos todavía pendientes de este evento salen con o sin sonido."""
        with self._con() as con:
            return con.ejecutar("UPDATE {a}.aviso SET suena = ? WHERE evento_id = ? AND estado = 'pendiente' AND clase = ?", (1 if suena else 0, str(evento_id), clase))

    def cancelar_pendientes(self, evento_id, clase=None):
        with self._con() as con:
            sql, args = "UPDATE {a}.aviso SET estado = 'cancelado' WHERE evento_id = ? AND estado = 'pendiente'", [str(evento_id)]
            if clase:
                sql += " AND clase = ?"
                args.append(clase)
            return con.ejecutar(sql, args)

    def pendientes_del_evento(self, evento_id, clase=None):
        with self._con() as con:
            sql, args = "SELECT COUNT(*) FROM {a}.aviso WHERE evento_id = ? AND estado = 'pendiente'", [str(evento_id)]
            if clase:
                sql += " AND clase = ?"
                args.append(clase)
            return int(con.escalar(sql, args) or 0)

    def avisos_de(self, evento_id):
        with self._con() as con:
            return [_fila(f) for f in con.todos("SELECT * FROM {a}.aviso WHERE evento_id = ? ORDER BY aviso_id", (str(evento_id),))]

    def pendientes_de_usuario(self, usuario_id):
        """Los eventos abiertos de los que este usuario recibió (o va a recibir) un aviso: lo que ve en /pendientes."""
        with self._con() as con:
            return [_fila(f) for f in con.todos("""SELECT e.evento_id, e.tipo, e.entidad, e.entidad_id, e.almacen, e.creado_en, MIN(v.texto) AS texto, MIN(v.botones) AS botones
                                FROM {a}.evento e JOIN {a}.aviso v ON v.evento_id = e.evento_id
                                WHERE e.atendido_en IS NULL AND v.destinatario_id = ? AND v.clase = 'aviso'
                                GROUP BY e.evento_id, e.tipo, e.entidad, e.entidad_id, e.almacen, e.creado_en ORDER BY e.creado_en""", (str(usuario_id),))]

    def resumen(self):
        with self._con() as con:
            return con.uno("""SELECT SUM(CASE WHEN estado = 'pendiente' THEN 1 ELSE 0 END) AS pendientes, SUM(CASE WHEN estado = 'enviado' THEN 1 ELSE 0 END) AS enviados,
                                     SUM(CASE WHEN estado = 'fallido' THEN 1 ELSE 0 END) AS fallidos, SUM(CASE WHEN estado = 'cancelado' THEN 1 ELSE 0 END) AS cancelados,
                                     SUM(CASE WHEN estado = 'retirado' THEN 1 ELSE 0 END) AS retirados
                              FROM {a}.aviso""")

    def ultimo_envio_ok(self):
        """Etapa 5 (/salud): cuándo salió el último aviso de verdad."""
        with self._con() as con:
            return con.escalar("SELECT MAX(enviado_en) FROM {a}.aviso WHERE estado IN ('enviado', 'retirado') AND clase <> 'edicion' AND clase <> 'borrado'")

    def fallidos_desde(self, desde):
        with self._con() as con:
            return int(con.escalar("SELECT COUNT(*) FROM {a}.aviso WHERE estado = 'fallido' AND programado_para >= ?", (_iso(desde),)) or 0)
