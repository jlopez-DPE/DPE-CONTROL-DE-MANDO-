# -*- coding: utf-8 -*-
"""
repositorio_rec.py - La persistencia de la recepción (esquema rec) y de los cambios hacia el WMS
(esquema copia), corte 2, F2. Las reglas están en recepcion.py.
"""
import hashlib
import json
import uuid
from datetime import datetime, timedelta

import pyodbc

from almacen import TZ
from base_sql import conectar


def _iso(m):
    """datetime -> ISO con zona; un texto ISO (como lo guarda turnos.*) pasa tal cual (deuda: unificar en el corte 3)."""
    if not m:
        return None
    return m if isinstance(m, str) else m.isoformat(timespec="seconds")


class RepoRecepcion:
    def __init__(self, base, reloj=None):
        self.base = base
        self.reloj = reloj or (lambda: datetime.now(TZ))

    def _con(self):
        return conectar(self.base)

    def ahora(self):
        return self.reloj().astimezone(TZ)

    # ── IDs ─────────────────────────────────────────────────────────────────
    def _siguiente(self, con, prefijo, momento):
        minuto = momento.strftime("%Y%m%d-%H%M")
        n = con.escalar("""SET NOCOUNT ON;
            MERGE {r}.secuencia_id WITH (HOLDLOCK) AS s USING (SELECT ? AS prefijo, ? AS minuto) AS v ON s.prefijo = v.prefijo AND s.minuto = v.minuto
            WHEN MATCHED THEN UPDATE SET ultimo = s.ultimo + 1
            WHEN NOT MATCHED THEN INSERT (prefijo, minuto, ultimo) VALUES (v.prefijo, v.minuto, 1)
            OUTPUT inserted.ultimo;""", (prefijo, minuto))
        if int(n) > 999:
            return self._siguiente(con, prefijo, momento + timedelta(minutes=1))
        return "%s-%s-%03d" % (prefijo, minuto, int(n))

    # ── la REC ──────────────────────────────────────────────────────────────
    def crear_rec(self, cab, lineas, copia):
        """
        Crea la REC con sus líneas y sus OC en una transacción y deja el cambio `rec.crear` para el WMS.
        cab: {turno_id, almacen, proveedor_id, proveedor_nombre, proveedor_rnc, factura, clave_factura, referencia(fn ddmm->texto),
              creada_por, encargado_id, placa, placa_motivo, chofer, hora_llegada}
        lineas: las de recepcion.armar_rec. copia: fn(rec_id, lineas_con_id) -> datos JSON del cambio.
        Devuelve el rec_id. Una clave de factura repetida levanta ValueError.
        """
        ahora = self.ahora()
        with self._con() as con, con.transaccion():
            if cab.get("clave_factura"):
                # 023 (10/11/2026): una REC de prueba no bloquea la factura (el índice único tampoco la cuenta)
                otra = con.uno("SELECT rec_id FROM {r}.recepcion WHERE clave_factura = ? AND estado <> 'Cancelada' AND es_prueba = 0", (cab["clave_factura"],))
                if otra:
                    raise ValueError("Esa factura ya está registrada en la " + otra["rec_id"])
            rec_id = self._siguiente(con, "REC", ahora)
            referencia = cab["referencia"](ahora.strftime("%d/%m")) if callable(cab.get("referencia")) else (cab.get("referencia") or "")
            try:
                con.ejecutar("""INSERT INTO {r}.recepcion (rec_id, turno_id, almacen, proveedor_id, proveedor_nombre, proveedor_rnc, factura, clave_factura, estado, referencia,
                                creada_en, creada_por, encargado_id, placa, placa_motivo, chofer, hora_llegada, viaje_id)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Creada', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                             (rec_id, cab.get("turno_id"), str(cab["almacen"]), str(cab.get("proveedor_id") or ""), str(cab.get("proveedor_nombre") or "")[:160],
                              str(cab.get("proveedor_rnc") or "")[:30], str(cab.get("factura") or "")[:60], str(cab.get("clave_factura") or "")[:90], referencia[:160],
                              _iso(ahora), str(cab.get("creada_por") or ""), str(cab.get("encargado_id") or cab.get("creada_por") or ""),
                              str(cab.get("placa") or "")[:30], str(cab.get("placa_motivo") or "")[:40], str(cab.get("chofer") or "")[:120], _iso(cab.get("hora_llegada")),
                              (str(cab["viaje_id"]) if cab.get("viaje_id") else None)))
            except pyodbc.IntegrityError as e:
                raise ValueError("Esa factura ya está registrada (índice).") from e
            con_id = []
            for l in lineas:
                lid = str(uuid.uuid4())
                con.ejecutar("""INSERT INTO {r}.linea (linea_id, rec_id, orden, master_id, descripcion, umb, esperado, vino, no_esperado, autorizacion, comentario)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                             (lid, rec_id, int(l["orden"]), str(l["master_id"]), str(l.get("descripcion") or "")[:200], str(l.get("umb") or "")[:40], float(l.get("esperado") or 0),
                              1 if l.get("vino") else 0, 1 if l.get("no_esperado") else 0, l.get("autorizacion") or "", str(l.get("comentario") or "")[:200]))
                for o in l.get("ocs") or []:
                    con.ejecutar("INSERT INTO {r}.linea_oc (linea_id, orden_oc, fecha_oc, pendiente_sic, esperado) VALUES (?, ?, ?, ?, ?)",
                                 (lid, str(o["orden"]), str(o.get("fecha") or "")[:10], float(o.get("pendiente_sic") or 0), float(o.get("cantidad") or 0)))
                con_id.append(dict(l, linea_id=lid))
            self._cambio(con, "rec.crear", copia(rec_id, con_id, ahora), rec_id=rec_id, turno_id=cab.get("turno_id"), almacen=cab["almacen"])
            self._anotar(con, "recepcion", rec_id, "creada", None, "Creada", cab.get("creada_por"), "miniapp", {"turno_id": cab.get("turno_id"), "lineas": len(lineas)})
        return rec_id

    def rec(self, rec_id):
        with self._con() as con:
            r = con.uno("SELECT * FROM {r}.recepcion WHERE rec_id = ?", (str(rec_id),))
            if not r:
                return None
            r["lineas"] = con.todos("SELECT * FROM {r}.linea WHERE rec_id = ? ORDER BY orden", (r["rec_id"],))
            ocs = con.todos("SELECT o.* FROM {r}.linea_oc o JOIN {r}.linea l ON l.linea_id = o.linea_id WHERE l.rec_id = ? ORDER BY o.fecha_oc, o.orden_oc", (r["rec_id"],))
        por_linea = {}
        for o in ocs:
            por_linea.setdefault(o["linea_id"], []).append(o)
        for l in r["lineas"]:
            l["ocs"] = por_linea.get(l["linea_id"], [])
        return r

    def por_turno(self, turno_id):
        with self._con() as con:
            r = con.uno("SELECT rec_id FROM {r}.recepcion WHERE turno_id = ? AND estado <> 'Cancelada'", (str(turno_id),))
        return self.rec(r["rec_id"]) if r else None

    def existe_clave(self, clave):
        with self._con() as con:
            # 023 (10/11/2026): las RECs de prueba no cuentan
            return con.uno("SELECT rec_id, referencia, creada_en FROM {r}.recepcion WHERE clave_factura = ? AND estado <> 'Cancelada' AND es_prueba = 0", (str(clave),))

    def recs_abiertas_servicio(self, almacen, dias_recibida=30):
        """
        Las REC del servicio que todavía reservan OC, en la forma de recepcion.pendiente_por_oc: las recibidas por lo recibido
        (plan 4.5) hasta que el servicio liga su entrada del ERP (corte 3, C4: ajuste 8), y si nunca se liga, hasta
        `dias_recibida` días, como tope de seguridad. Las abiertas, por lo esperado (o lo contado, si ya contaron la llegada); para
        el camión que trae la misma OC, recepcion.compartir_ocs deja apartado solo lo contado (04/11). `fechas` va por línea: la
        fecha de cada OC, para repartir lo contado de la más vieja a la más nueva.
        """
        corte = _iso(self.ahora() - timedelta(days=dias_recibida))
        with self._con() as con:
            recs = con.todos("""SELECT rec_id, estado FROM {r}.recepcion WHERE almacen = ? AND estado <> 'Cancelada'
                                AND (estado <> 'Recibida' OR (entrada_erp <> 'ligada' AND recibida_en >= ?))""", (str(almacen), corte))
            if not recs:
                return []
            lineas = con.todos("""SELECT l.rec_id, l.master_id, l.esperado, l.recibido, l.vino, o.orden_oc, o.esperado AS oc_esperado, o.fecha_oc
                                  FROM {r}.linea l JOIN {r}.recepcion x ON x.rec_id = l.rec_id LEFT JOIN {r}.linea_oc o ON o.linea_id = l.linea_id
                                  WHERE x.almacen = ? AND x.estado <> 'Cancelada' AND (x.estado <> 'Recibida' OR (x.entrada_erp <> 'ligada' AND x.recibida_en >= ?))
                                  AND l.vino = 1 AND l.no_esperado = 0
                                  ORDER BY l.rec_id, l.orden""", (str(almacen), corte))
        por_rec = {r["rec_id"]: {"conteoId": r["rec_id"], "estado": r["estado"], "entradaERP": False, "estadoLogistica": "", "lineas": {}} for r in recs}
        for ln in lineas:
            rec = por_rec[ln["rec_id"]]
            l = rec["lineas"].setdefault(ln["master_id"], {"masterId": ln["master_id"], "esperado": ln["esperado"], "recibido": ln["recibido"], "ordenes": [], "fechas": {}})
            if ln["orden_oc"]:
                l["ordenes"].append({"orden": ln["orden_oc"], "cantidad": ln["oc_esperado"]})
                l["fechas"][str(ln["orden_oc"])] = str(ln["fecha_oc"] or "")
        return [dict(r, lineas=list(r["lineas"].values())) for r in por_rec.values() if r["lineas"]]

    def recs_de_ocs(self, almacen, ocs, dias=30):
        """
        04/11 (caso COMBOS): las REC del servicio de los últimos `dias` días que traen alguna de las `ocs` (lo que vino con OC),
        una fila por REC, OC y producto, con el número del turno: de aquí salen los avisos de «¿Qué trae?» y el «la OC sigue en
        la otra REC» de la recepción finalizada.
        """
        ocs = sorted({str(o).strip() for o in (ocs or []) if str(o).strip()})
        if not ocs:
            return []
        corte = _iso(self.ahora() - timedelta(days=dias))
        with self._con() as con:
            return con.todos("""SELECT x.rec_id, x.estado, x.turno_id, x.creada_en, x.recibida_en, x.entrada_erp, o.orden_oc, l.master_id, l.descripcion,
                                       t.numero AS turno_numero
                                FROM {r}.recepcion x JOIN {r}.linea l ON l.rec_id = x.rec_id JOIN {r}.linea_oc o ON o.linea_id = l.linea_id
                                LEFT JOIN {t}.turnos t ON t.id = x.turno_id
                                WHERE x.almacen = ? AND x.estado <> 'Cancelada' AND x.creada_en >= ? AND l.vino = 1 AND l.no_esperado = 0
                                AND o.orden_oc IN (%s)
                                ORDER BY x.creada_en, x.rec_id, l.orden""" % ", ".join("?" for _ in ocs), (str(almacen), corte, *ocs))

    # ── corte 3, C4: la entrada del ERP ─────────────────────────────────────
    def recs_sin_entrada(self):
        """Las REC recibidas sin entrada ligada, con sus OC: lo que el servicio busca en el SIC."""
        with self._con() as con:
            recs = con.todos("""SELECT rec_id, almacen, proveedor_id, proveedor_nombre, referencia, turno_id, recibida_en, recibida_por, entrada_erp, entrada_avisada_en
                                FROM {r}.recepcion WHERE estado = 'Recibida' AND entrada_erp <> 'ligada' ORDER BY recibida_en""")
            for r in recs:
                r["ocs"] = sorted({str(x["orden_oc"]) for x in con.todos("""SELECT DISTINCT o.orden_oc FROM {r}.linea_oc o JOIN {r}.linea l ON l.linea_id = o.linea_id
                                                                          WHERE l.rec_id = ? AND l.vino = 1 AND l.no_esperado = 0""", (r["rec_id"],))})
        return recs

    def entradas_ligadas(self):
        with self._con() as con:
            return [(x["entrada_erp_base"], int(x["entrada_erp_id"])) for x in con.todos("SELECT entrada_erp_base, entrada_erp_id FROM {r}.recepcion WHERE entrada_erp_id IS NOT NULL")]

    def ligar_entrada(self, rec_id, entrada, fuente, momento, datos_copia, por="servicio"):
        """La REC queda ligada a la recepción del SIC y la copia rec.entrada_erp sale al WMS. False si ya estaba ligada."""
        with self._con() as con, con.transaccion():
            r = con.uno("SELECT * FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not r or r.get("entrada_erp") == "ligada":
                return False
            con.ejecutar("""UPDATE {r}.recepcion SET entrada_erp = 'ligada', entrada_erp_id = ?, entrada_erp_base = ?, entrada_erp_fecha = ?, entrada_erp_factura = ?,
                            entrada_erp_fuente = ?, entrada_erp_en = ? WHERE rec_id = ?""",
                         (int(entrada["id"]), str(entrada.get("base") or "")[:8], (str(entrada.get("fecha"))[:10] if entrada.get("fecha") else None),
                          str(entrada.get("factura") or "")[:25], str(fuente)[:12], _iso(momento), str(rec_id)))
            self._anotar(con, "recepcion", rec_id, "entrada_erp", r.get("entrada_erp"), "ligada", por, "sistema", {"entrada": entrada.get("id"), "base": entrada.get("base"), "fuente": fuente})
            self._cambio(con, "rec.entrada_erp", datos_copia, rec_id=rec_id, turno_id=r.get("turno_id"), almacen=r["almacen"])
        return True

    def marcar_entrada_avisada(self, rec_id, momento):
        with self._con() as con:
            return con.ejecutar("UPDATE {r}.recepcion SET entrada_erp = 'avisada', entrada_avisada_en = ? WHERE rec_id = ? AND entrada_erp = 'pendiente'", (_iso(momento), str(rec_id)))

    def cancelar(self, rec_id, motivo, por):
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            r = con.uno("SELECT estado, almacen, turno_id FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not r or r["estado"] == "Cancelada":
                return False
            con.ejecutar("UPDATE {r}.recepcion SET estado = 'Cancelada', cancelada_motivo = ?, cancelada_por = ?, cerrada_en = ? WHERE rec_id = ?",
                         (str(motivo or "")[:200], str(por), ahora, str(rec_id)))
            self._cambio(con, "rec.cancelar", {"rec_id": rec_id, "motivo": str(motivo or "")[:200], "fecha_cierre": ahora}, rec_id=rec_id, turno_id=r["turno_id"], almacen=r["almacen"])
            self._anotar(con, "recepcion", rec_id, "cancelada", r["estado"], "Cancelada", por, "miniapp", {"motivo": motivo})
        return True

    # ── 022 (10/11/2026): una REC de prueba no es operación ─────────────────
    def prueba(self, rec_id):
        """{es_prueba (la de la REC, su turno o su viaje), propia (la de la REC), motivo, por, en} o None si no existe."""
        with self._con() as con:
            return con.uno("""SELECT pr.es_prueba, r.es_prueba AS propia, r.prueba_motivo AS motivo, r.prueba_por AS por, r.prueba_en AS en
                              FROM {r}.recepcion r JOIN {r}.prueba_rec pr ON pr.rec_id = r.rec_id WHERE r.rec_id = ?""", (str(rec_id),))

    def marcar_prueba(self, rec_id, motivo, por):
        """
        El Admin marca la REC como prueba (con su turno): es_prueba = 1 con motivo, quién y cuándo, y una línea en la bitácora de
        cada una. Devuelve False si la REC ya estaba marcada (por ella misma).
        """
        ahora = _iso(self.ahora())
        motivo = str(motivo or "").strip()[:300]
        with self._con() as con, con.transaccion():
            r = con.uno("SELECT almacen, turno_id, es_prueba FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not r or r["es_prueba"]:
                return False
            con.ejecutar("UPDATE {r}.recepcion SET es_prueba = 1, prueba_manual = 1, prueba_motivo = ?, prueba_por = ?, prueba_en = ? WHERE rec_id = ?",
                         (motivo, str(por), ahora, str(rec_id)))
            self._anotar(con, "recepcion", rec_id, "marcada_prueba", None, None, por, "miniapp", {"motivo": motivo})
            if r.get("turno_id"):
                if con.ejecutar("""UPDATE {t}.turnos SET es_prueba = 1, prueba_manual = 1, prueba_motivo = ?, prueba_por = ?, prueba_en = ?
                                   WHERE id = ? AND es_prueba = 0""", ("REC %s de prueba: %s" % (rec_id, motivo), str(por), ahora, r["turno_id"])):
                    self._anotar(con, "turno", r["turno_id"], "marcada_prueba", None, None, por, "miniapp", {"motivo": motivo, "rec_id": rec_id})
        return True

    def desmarcar_prueba(self, rec_id, motivo, por):
        """
        024 (10/11/2026): el Admin quita la marca de prueba de la REC, de su turno y de su viaje (si no, la REC la heredaría de
        ellos); lo demás cuelga de la REC. Queda la decisión (prueba_manual = 1, que el barrido de piloto.inicio respeta), el motivo,
        quién y cuándo, y una línea en la bitácora de cada una. Devuelve False si la REC no era de prueba. Si su factura ya está en una
        REC de verdad, levanta ValueError: el índice único no dejaría dos.
        """
        ahora = _iso(self.ahora())
        motivo = str(motivo or "").strip()[:300]
        with self._con() as con, con.transaccion():
            r = con.uno("""SELECT almacen, turno_id, viaje_id, clave_factura, estado FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK)
                           WHERE rec_id = ?""", (str(rec_id),))
            if not r or not con.escalar("SELECT es_prueba FROM {r}.prueba_rec WHERE rec_id = ?", (str(rec_id),)):
                return False
            if r.get("clave_factura") and r.get("estado") != "Cancelada":
                otra = con.uno("""SELECT rec_id FROM {r}.recepcion WHERE clave_factura = ? AND estado <> 'Cancelada' AND es_prueba = 0
                                  AND rec_id <> ?""", (r["clave_factura"], str(rec_id)))
                if otra:
                    raise ValueError("Su factura ya está en la %s, que es de verdad: no puede haber dos." % otra["rec_id"])
            con.ejecutar("""UPDATE {r}.recepcion SET es_prueba = 0, prueba_manual = 1, prueba_motivo = ?, prueba_por = ?, prueba_en = ?
                            WHERE rec_id = ?""", (motivo, str(por), ahora, str(rec_id)))
            self._anotar(con, "recepcion", rec_id, "desmarcada_prueba", None, None, por, "miniapp", {"motivo": motivo})
            viajes = {v for v in (r.get("viaje_id"),) if v}
            if r.get("turno_id"):
                t = con.uno("SELECT viaje_id FROM {t}.turnos WHERE id = ?", (r["turno_id"],))
                if t and t.get("viaje_id"):
                    viajes.add(t["viaje_id"])
                if con.ejecutar("""UPDATE {t}.turnos SET es_prueba = 0, prueba_manual = 1, prueba_motivo = ?, prueba_por = ?, prueba_en = ?
                                   WHERE id = ? AND es_prueba = 1""", ("REC %s de verdad: %s" % (rec_id, motivo), str(por), ahora, r["turno_id"])):
                    self._anotar(con, "turno", r["turno_id"], "desmarcada_prueba", None, None, por, "miniapp", {"motivo": motivo, "rec_id": rec_id})
            for v in sorted(viajes):
                if con.ejecutar("""UPDATE {t}.viaje SET es_prueba = 0, prueba_manual = 1, prueba_motivo = ?, prueba_por = ?, prueba_en = ?
                                   WHERE viaje_id = ? AND es_prueba = 1""", ("REC %s de verdad: %s" % (rec_id, motivo), str(por), ahora, v)):
                    self._anotar(con, "viaje", v, "desmarcada_prueba", None, None, por, "miniapp", {"motivo": motivo, "rec_id": rec_id})
        return True

    # ── fotos nuevas de la REC (las de la factura viven en el turno) ────────
    def agregar_foto(self, rec_id, uso, tipo, datos, por, linea_id=None):
        fid = str(uuid.uuid4())
        with self._con() as con:
            con.ejecutar("INSERT INTO {r}.foto (foto_id, rec_id, uso, linea_id, tipo, bytes, sha256, datos, subida_por, subida_en) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (fid, str(rec_id), uso, linea_id, tipo, len(datos), hashlib.sha256(datos).hexdigest(), pyodbc.Binary(datos), str(por), _iso(self.ahora())))
        return fid

    def fotos(self, rec_id):
        with self._con() as con:
            return con.todos("SELECT foto_id, rec_id, uso, linea_id, tipo, bytes, sha256, subida_por, subida_en, url_wms FROM {r}.foto WHERE rec_id = ? ORDER BY subida_en", (str(rec_id),))

    def foto(self, foto_id):
        with self._con() as con:
            f = con.uno("SELECT tipo, sha256, datos FROM {r}.foto WHERE foto_id = ?", (str(foto_id),))
        return (f["tipo"], bytes(f["datos"]), f["sha256"]) if f and f["datos"] is not None else None

    # ── las REC manuales del WMS (para lo pendiente por las dos vías) ────────
    def guardar_rec_wms_abiertas(self, almacen, lista):
        """El WMS manda, en cada sincronización, sus REC manuales abiertas del almacén; se reemplazan enteras."""
        ahora = _iso(self.ahora())
        filas = []
        for r in lista or []:
            cid = str(r.get("conteoId") or "").strip()
            if not cid:
                continue
            filas.append((cid, str(almacen), str(r.get("estado") or "")[:40], 1 if r.get("entradaERP") else 0, str(r.get("estadoLogistica") or "")[:40],
                          json.dumps(r.get("lineas") or [], ensure_ascii=False), ahora))
        with self._con() as con, con.transaccion():
            con.ejecutar("DELETE FROM {r}.rec_wms_abierta WHERE almacen = ?", (str(almacen),))
            for f in filas:       # una a una: fast_executemany y nvarchar(max) no se llevan bien en el driver 17
                con.ejecutar("INSERT INTO {r}.rec_wms_abierta (conteo_id, almacen, estado, entrada_erp, estado_logistica, lineas, recibido_en) VALUES (?, ?, ?, ?, ?, ?, ?)", f)
        return len(filas)

    def rec_wms_abiertas(self, almacen):
        with self._con() as con:
            filas = con.todos("SELECT * FROM {r}.rec_wms_abierta WHERE almacen = ?", (str(almacen),))
        salida = []
        for f in filas:
            try:
                lineas = json.loads(f["lineas"] or "[]")
            except ValueError:
                lineas = []
            salida.append({"conteoId": f["conteo_id"], "estado": f["estado"], "entradaERP": bool(f["entrada_erp"]), "estadoLogistica": f["estado_logistica"], "lineas": lineas})
        return salida

    # ── los conteos (corte 2, F3) ───────────────────────────────────────────
    def crear_conteo(self, conteo, lineas, copia=None, actor=None):
        """
        rec.conteo con sus líneas, en una transacción. conteo: {conteo_id? (None = RCT por secuencia), rec_id, tipo, numero, padre_id,
        almacen, estado, creado_por}. lineas: [{master_id, detalle_id, linea_id, orden, descripcion, umb}]. copia(conteo_id, momento) -> datos
        del cambio rct.crear (solo recuentos). Devuelve el conteo_id.
        """
        ahora = self.ahora()
        with self._con() as con, con.transaccion():
            cid = conteo.get("conteo_id") or self._siguiente(con, conteo.get("prefijo") or "RCT", ahora)
            con.ejecutar("""INSERT INTO {r}.conteo (conteo_id, rec_id, tipo, numero, padre_id, almacen, estado, creado_en, creado_por, provisional, viaje_id, proveedor_nombre)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (cid, conteo.get("rec_id"), conteo["tipo"], int(conteo["numero"]), conteo.get("padre_id"), str(conteo["almacen"]), conteo.get("estado") or "Por tomar",
                          _iso(ahora), str(conteo.get("creado_por") or ""), 1 if conteo.get("provisional") else 0, conteo.get("viaje_id"),
                          (str(conteo.get("proveedor_nombre"))[:160] if conteo.get("proveedor_nombre") else None)))
            for i, l in enumerate(lineas, start=1):
                con.ejecutar("""INSERT INTO {r}.conteo_linea (conteo_id, master_id, detalle_id, linea_id, orden, descripcion, umb) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                             (cid, str(l["master_id"]), str(l.get("detalle_id") or uuid.uuid4()), l.get("linea_id"), int(l.get("orden") or i),
                              str(l.get("descripcion") or "")[:200], str(l.get("umb") or "")[:40]))
            if copia:
                self._cambio(con, "rct.crear", copia(cid, ahora), rec_id=conteo["rec_id"], almacen=conteo["almacen"])
            self._anotar(con, "conteo", cid, "creado", None, conteo.get("estado") or "Por tomar", actor, "sistema", {"rec_id": conteo["rec_id"], "lineas": len(lineas), "tipo": conteo["tipo"]})
        return cid

    def conteo(self, conteo_id):
        with self._con() as con:
            c = con.uno("SELECT * FROM {r}.conteo WHERE conteo_id = ?", (str(conteo_id),))
            if not c:
                return None
            c["lineas"] = con.todos("SELECT * FROM {r}.conteo_linea WHERE conteo_id = ? ORDER BY orden, master_id", (c["conteo_id"],))
        for l in c["lineas"]:
            try:
                l["presentaciones"] = json.loads(l["contado_presentaciones"]) if l.get("contado_presentaciones") else []
            except ValueError:
                l["presentaciones"] = []
        return c

    def conteos_de_rec(self, rec_id):
        with self._con() as con:
            return con.todos("SELECT * FROM {r}.conteo WHERE rec_id = ? ORDER BY numero", (str(rec_id),))

    def conteos_abiertos(self, almacen, estados=("Por tomar", "Tomado", "Iniciado")):
        """Los conteos del almacén en esos estados con lo que la lista necesita de su REC."""
        with self._con() as con:
            return con.todos("""SELECT c.*, COALESCE(x.proveedor_nombre, c.proveedor_nombre) AS proveedor_nombre, x.referencia, x.factura, x.estado AS rec_estado,
                                       (SELECT COUNT(*) FROM {r}.conteo_linea l WHERE l.conteo_id = c.conteo_id) AS n_lineas,
                                       (SELECT t.numero FROM {t}.turnos t WHERE t.id = x.turno_id) AS turno_numero
                                FROM {r}.conteo c LEFT JOIN {r}.recepcion x ON x.rec_id = c.rec_id
                                WHERE c.almacen = ? AND c.estado IN (%s) ORDER BY c.creado_en""" % ",".join("?" * len(estados)), [str(almacen)] + list(estados))

    # ── corte 3, C3: el conteo provisional (nace del viaje, sin REC) ────────
    def provisional_de_viaje(self, viaje_id, vivo=True):
        """El conteo provisional del viaje; con vivo=True solo si no está confirmado ni cancelado."""
        with self._con() as con:
            sql = "SELECT conteo_id FROM {r}.conteo WHERE viaje_id = ? AND provisional = 1"
            if vivo:
                sql += " AND estado NOT IN ('Cancelado', 'Confirmado')"
            cid = con.escalar(sql + " ORDER BY creado_en DESC", (str(viaje_id),))
        return self.conteo(cid) if cid else None

    def cerrar_provisional(self, conteo_id, estado, usuario_id, momento, motivo=None, heredado_por=None):
        """Confirmado (lo heredó el conteo de la REC) o Cancelado (con su motivo), sin tocar las líneas."""
        with self._con() as con, con.transaccion():
            c = con.uno("SELECT estado FROM {r}.conteo WHERE conteo_id = ? AND provisional = 1", (str(conteo_id),))
            if not c:
                return False
            con.ejecutar("""UPDATE {r}.conteo SET estado = ?, cerrado_en = ?, confirmado_en = CASE WHEN ? = 'Confirmado' THEN ? ELSE confirmado_en END,
                            descartado_motivo = ?, heredado_por = ? WHERE conteo_id = ?""",
                         (estado, _iso(momento), estado, _iso(momento), (str(motivo)[:200] if motivo else None), heredado_por, str(conteo_id)))
            self._anotar(con, "conteo", conteo_id, "estado", c["estado"], estado, usuario_id, "sistema", {"motivo": motivo, "heredado_por": heredado_por})
        return True

    def heredar_conteo(self, conteo_id, provisional, fotos_frescas, momento, datos_copia, usuario_id, sin_sic=None):
        """
        El conteo de la REC hereda el provisional: en cada línea, la foto y lo contado del provisional (si lo tenía) o la foto
        fresca del SIC; el conteo queda Iniciado con el mismo dueño y las horas del provisional; la copia conteo.foto_sic va al
        WMS (como si se hubiera iniciado ahora). El provisional queda Confirmado y apunta al conteo que lo heredó.
        """
        por = {str(l["master_id"]): l for l in provisional.get("lineas") or []}
        with self._con() as con, con.transaccion():
            lineas = con.todos("SELECT * FROM {r}.conteo_linea WHERE conteo_id = ?", (str(conteo_id),))
            for l in lineas:
                m = str(l["master_id"])
                p = por.get(m)
                if p and p.get("foto_en") is not None:
                    con.ejecutar("""UPDATE {r}.conteo_linea SET stock_foto = ?, costo_foto = ?, foto_en = ?, contado_presentaciones = ?, fisico_total = ?, contado_por = ?, contado_en = ?,
                                    estado_linea = CASE WHEN ? IS NULL THEN 'sin_contar' ELSE 'contada' END, recibido_sin_sic = ?, sin_sic_detalle = ? WHERE conteo_id = ? AND master_id = ?""",
                                 (p.get("stock_foto"), p.get("costo_foto"), _iso(p["foto_en"]) if hasattr(p["foto_en"], "isoformat") else p["foto_en"],
                                  p.get("contado_presentaciones"), p.get("fisico_total"), p.get("contado_por"),
                                  (_iso(p["contado_en"]) if hasattr(p.get("contado_en"), "isoformat") else p.get("contado_en")), p.get("fisico_total"),
                                  p.get("recibido_sin_sic"), p.get("sin_sic_detalle"), str(conteo_id), m))
                elif m in (fotos_frescas or {}):
                    f, s = fotos_frescas[m], (sin_sic or {}).get(m) or {}       # C9: la línea nueva también lleva lo recibido sin entrada en el SIC
                    con.ejecutar("UPDATE {r}.conteo_linea SET stock_foto = ?, costo_foto = ?, foto_en = ?, recibido_sin_sic = ?, sin_sic_detalle = ? WHERE conteo_id = ? AND master_id = ?",
                                 (float(f.get("stock") or 0), float(f.get("costo") or 0), _iso(momento), float(s["cantidad"]) if s.get("cantidad") else None,
                                  json.dumps(s.get("detalle") or [], ensure_ascii=False, default=str) if s.get("cantidad") else None, str(conteo_id), m))
            c = con.uno("SELECT * FROM {r}.conteo WHERE conteo_id = ?", (str(conteo_id),))
            con.ejecutar("UPDATE {r}.conteo SET estado = 'Iniciado', asignado_a = ?, tomado_en = ?, iniciado_en = ?, heredado_de = ? WHERE conteo_id = ?",
                         (provisional.get("asignado_a") or provisional.get("contado_por"), _iso(provisional["tomado_en"]) if hasattr(provisional.get("tomado_en"), "isoformat") else provisional.get("tomado_en"),
                          _iso(provisional["iniciado_en"]) if hasattr(provisional.get("iniciado_en"), "isoformat") else provisional.get("iniciado_en"), provisional["conteo_id"], str(conteo_id)))
            self._anotar(con, "conteo", conteo_id, "estado", c["estado"], "Iniciado", usuario_id, "sistema", {"heredado_de": provisional["conteo_id"], "frescas": sorted(fotos_frescas or {})})
            con.ejecutar("UPDATE {r}.conteo SET estado = 'Confirmado', cerrado_en = ?, confirmado_en = ?, heredado_por = ? WHERE conteo_id = ?",
                         (_iso(momento), _iso(momento), str(conteo_id), provisional["conteo_id"]))
            self._anotar(con, "conteo", provisional["conteo_id"], "estado", provisional.get("estado"), "Confirmado", usuario_id, "sistema", {"heredado_por": conteo_id})
            if datos_copia:
                self._cambio(con, "conteo.foto_sic", datos_copia, rec_id=c["rec_id"], almacen=c["almacen"])
        return self.conteo(conteo_id)

    def mover_conteo(self, conteo_id, decidir, usuario_id=None, origen="miniapp", **campos):
        """
        Un cambio de estado con la fila bloqueada: `decidir(conteo) -> (ok, nuevo_estado, error)` se evalúa dentro de la
        transacción (dos «Tomar» a la vez: uno gana). `campos` se escriben si ok. Devuelve (ok, error, conteo).
        """
        with self._con() as con, con.transaccion():
            c = con.uno("SELECT * FROM {r}.conteo WITH (UPDLOCK, ROWLOCK) WHERE conteo_id = ?", (str(conteo_id),))
            if not c:
                return False, "No existe ese conteo.", None
            ok, nuevo, error = decidir(c)
            if not ok:
                return False, error, c
            cambios = dict(campos)
            cambios["estado"] = nuevo
            con.ejecutar("UPDATE {r}.conteo SET %s WHERE conteo_id = ?" % ", ".join(k + " = ?" for k in cambios),
                         [(_iso(v) if hasattr(v, "isoformat") else v) for v in cambios.values()] + [str(conteo_id)])
            if nuevo != c["estado"]:
                self._anotar(con, "conteo", conteo_id, "estado", c["estado"], nuevo, usuario_id, origen)
        return True, "", self.conteo(conteo_id)

    def guardar_foto_sic(self, conteo_id, fotos, momento, datos_copia, sin_sic=None):
        """
        La foto del SIC de cada línea, una sola vez (solo las que no la tienen), y la copia conteo.foto_sic. 29/10: con la foto
        queda lo recibido por REC sin entrada en el SIC (recibido_sin_sic) y su detalle (JSON), que el recuento suma al teórico.
        """
        with self._con() as con, con.transaccion():
            for master, f in (fotos or {}).items():
                s = (sin_sic or {}).get(str(master)) or {}
                con.ejecutar("""UPDATE {r}.conteo_linea SET stock_foto = ?, costo_foto = ?, foto_en = ?, recibido_sin_sic = ?, sin_sic_detalle = ?
                                WHERE conteo_id = ? AND master_id = ? AND foto_en IS NULL""",
                             (float(f.get("stock") or 0), float(f.get("costo") or 0), _iso(momento), float(s["cantidad"]) if s.get("cantidad") else None,
                              json.dumps(s.get("detalle") or [], ensure_ascii=False, default=str) if s.get("cantidad") else None, str(conteo_id), str(master)))
            c = con.uno("SELECT rec_id, almacen FROM {r}.conteo WHERE conteo_id = ?", (str(conteo_id),))
            if datos_copia is not None and c.get("rec_id"):            # C3: el provisional (sin REC) no viaja al WMS
                self._cambio(con, "conteo.foto_sic", datos_copia, rec_id=c["rec_id"], almacen=c["almacen"])

    def recibido_sin_sic(self, almacen, masters):
        """
        29/10: lo recibido por REC del servicio («Recibida») cuya entrada todavía no está ligada en el SIC, por master del almacén:
        {master: {cantidad, detalle: [{rec_id, cantidad, fecha}]}}. Es mercancía que está en el estante y el SIC aún no tiene; el
        recuento la suma a su teórico. Cuenta lo recibido y la bonificación que entró.
        """
        masters = [str(m) for m in masters or []]
        if not masters:
            return {}
        marcas = ",".join("?" for _ in masters)
        with self._con() as con:
            filas = con.todos("""SELECT l.master_id, x.rec_id, x.recibida_en, l.recibido, l.sobrante, l.sobrante_tipo
                                 FROM {r}.linea l JOIN {r}.recepcion x ON x.rec_id = l.rec_id
                                 WHERE x.almacen = ? AND x.estado = 'Recibida' AND x.entrada_erp <> 'ligada' AND l.vino = 1 AND l.master_id IN (%s)
                                 ORDER BY x.recibida_en, x.rec_id""" % marcas, tuple([str(almacen)] + masters))
        out = {}
        for f in filas:
            cant = float(f.get("recibido") or 0) + (float(f.get("sobrante") or 0) if f.get("sobrante_tipo") == "bonificacion" else 0.0)
            if cant <= 0:
                continue
            m = str(f["master_id"])
            o = out.setdefault(m, {"cantidad": 0.0, "detalle": []})
            o["cantidad"] = round(o["cantidad"] + cant, 4)
            fecha = f.get("recibida_en")
            o["detalle"].append({"rec_id": f["rec_id"], "cantidad": cant, "fecha": fecha.isoformat(timespec="seconds") if hasattr(fecha, "isoformat") else str(fecha or "")[:19]})
        return out

    def guardar_captura(self, conteo_id, capturas, usuario_id, momento):
        """Lo tecleado por master: presentaciones (JSON) y físico total; la línea queda «contada»."""
        with self._con() as con, con.transaccion():
            for master, cap in (capturas or {}).items():
                con.ejecutar("""UPDATE {r}.conteo_linea SET contado_presentaciones = ?, fisico_total = ?, contado_por = ?, contado_en = ?,
                                estado_linea = CASE WHEN estado_linea = 'sin_contar' THEN 'contada' ELSE estado_linea END
                                WHERE conteo_id = ? AND master_id = ?""",
                             (json.dumps(cap["presentaciones"], ensure_ascii=False), float(cap["fisico_total"]), str(usuario_id), _iso(momento), str(conteo_id), str(master)))
        return len(capturas or {})

    def finalizar_conteo(self, conteo_id, evaluadas, estado_conteo, rec_estado, usuario_id, momento, copias, diferencias=(), rct=None, padre_estado=None):
        """
        Todo lo de «Finalizar» en una transacción: las líneas con su diferencia y estado, el conteo, la REC, las diferencias,
        el recuento (si nace, con su copia rct.crear) y las copias. Devuelve el conteo_id del recuento o None.
        """
        rct_id = None
        with self._con() as con, con.transaccion():
            for l in evaluadas:
                con.ejecutar("UPDATE {r}.conteo_linea SET diferencia = ?, impacto_rd = ?, estado_linea = ? WHERE conteo_id = ? AND master_id = ?",
                             (float(l["diferencia"]), float(l["impacto_rd"]), l["estado_linea"], str(conteo_id), str(l["master_id"])))
            c = con.uno("SELECT * FROM {r}.conteo WHERE conteo_id = ?", (str(conteo_id),))
            con.ejecutar("UPDATE {r}.conteo SET estado = ?, finalizado_en = ?, contado_por = ?, cerrado_en = CASE WHEN ? IN ('Finalizado', 'Con diferencia') THEN ? ELSE cerrado_en END WHERE conteo_id = ?",
                         (estado_conteo, _iso(momento), str(usuario_id), estado_conteo, _iso(momento), str(conteo_id)))
            self._anotar(con, "conteo", conteo_id, "finalizado", c["estado"], estado_conteo, usuario_id, "miniapp",
                         {"lineas": len(evaluadas), "mayores": sum(1 for l in evaluadas if l["estado_linea"] == "a_recontar")})
            if padre_estado and c.get("padre_id"):
                con.ejecutar("UPDATE {r}.conteo SET estado = ?, cerrado_en = ? WHERE conteo_id = ?", (padre_estado, _iso(momento), c["padre_id"]))
                self._anotar(con, "conteo", c["padre_id"], "estado", None, padre_estado, usuario_id, "sistema", {"hijo": conteo_id})
            if rec_estado:
                self._mover_rec_existencia(con, c["rec_id"], rec_estado, usuario_id, {"conteo": conteo_id})
            for d in diferencias:
                con.ejecutar("""INSERT INTO {r}.diferencia (dif_id, rec_id, almacen, master_id, conteo_id, cantidad, impacto_rd, estado, creada_en)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                             (str(uuid.uuid4()), c["rec_id"], c["almacen"], str(d["master_id"]), str(conteo_id), float(d["cantidad"]), float(d["impacto_rd"]), d["estado"], _iso(momento)))
            if rct:
                rct_id = self._siguiente(con, "RCT", momento)
                con.ejecutar("""INSERT INTO {r}.conteo (conteo_id, rec_id, tipo, numero, padre_id, almacen, estado, creado_en, creado_por)
                                VALUES (?, ?, 'recuento', ?, ?, ?, 'Por tomar', ?, ?)""",
                             (rct_id, c["rec_id"], int(c["numero"]) + 1, str(conteo_id), c["almacen"], _iso(momento), str(usuario_id)))
                for i, l in enumerate(rct["lineas"], start=1):
                    con.ejecutar("INSERT INTO {r}.conteo_linea (conteo_id, master_id, detalle_id, linea_id, orden, descripcion, umb) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 (rct_id, str(l["master_id"]), str(uuid.uuid4()), l.get("linea_id"), i, str(l.get("descripcion") or "")[:200], str(l.get("umb") or "")[:40]))
                self._anotar(con, "conteo", rct_id, "creado", None, "Por tomar", usuario_id, "sistema", {"padre": conteo_id, "lineas": len(rct["lineas"])})
                filas = con.todos("SELECT * FROM {r}.conteo_linea WHERE conteo_id = ? ORDER BY orden", (rct_id,))
                self._cambio(con, "rct.crear", rct["copia"]({"conteo_id": rct_id, "rec_id": c["rec_id"], "padre_id": conteo_id, "almacen": c["almacen"], "creado_por": usuario_id}, filas, momento),
                             rec_id=c["rec_id"], almacen=c["almacen"])
            for tipo, datos in copias:
                self._cambio(con, tipo, datos, rec_id=c["rec_id"], almacen=c["almacen"])
        return rct_id

    ETAPA_EXISTENCIA = ("Creada", "Existencia pendiente", "Existencia en curso", "Existencia con diferencia", "Existencia cerrada")

    def _mover_rec_existencia(self, con, rec_id, rec_estado, usuario_id, datos):
        """
        El estado de existencia de la REC («Existencia cerrada» / «con diferencia») solo mientras la REC está en esa etapa.
        29/10: el recuento y la decisión pueden llegar después de recibir; entonces la REC sigue «Recibida» (o «Llegada en
        curso») y el cambio queda solo en el historial (acción «existencia»).
        """
        viejo = con.escalar("SELECT estado FROM {r}.recepcion WHERE rec_id = ?", (str(rec_id),))
        if viejo is None or viejo == rec_estado:
            return False
        if viejo not in self.ETAPA_EXISTENCIA:
            self._anotar(con, "recepcion", rec_id, "existencia", viejo, rec_estado, usuario_id, "sistema", datos)
            return False
        con.ejecutar("UPDATE {r}.recepcion SET estado = ? WHERE rec_id = ?", (rec_estado, str(rec_id)))
        self._anotar(con, "recepcion", rec_id, "estado", viejo, rec_estado, usuario_id, "sistema", datos)
        return True

    def menores_acumuladas(self, almacen, master, desde):
        with self._con() as con:
            return float(con.escalar("SELECT COALESCE(SUM(ABS(impacto_rd)), 0) FROM {r}.diferencia WHERE almacen = ? AND master_id = ? AND estado = 'Menor' AND creada_en >= ?",
                                     (str(almacen), str(master), _iso(desde))) or 0)

    def diferencias_de(self, rec_id):
        with self._con() as con:
            return con.todos("SELECT * FROM {r}.diferencia WHERE rec_id = ? ORDER BY creada_en, master_id", (str(rec_id),))

    def cambiar_estado_rec(self, rec_id, estado, usuario_id, origen="sistema", datos=None):
        with self._con() as con, con.transaccion():
            viejo = con.escalar("SELECT estado FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if viejo is None or viejo == estado:
                return False
            con.ejecutar("UPDATE {r}.recepcion SET estado = ? WHERE rec_id = ?", (estado, str(rec_id)))
            self._anotar(con, "recepcion", rec_id, "estado", viejo, estado, usuario_id, origen, datos)
        return True

    def cancelar_conteos_de_rec(self, rec_id, usuario_id, motivo):
        """Al cancelar la REC: sus conteos que no habían terminado quedan cancelados. Devuelve los ids tocados."""
        with self._con() as con, con.transaccion():
            filas = con.todos("SELECT conteo_id, estado FROM {r}.conteo WITH (UPDLOCK) WHERE rec_id = ? AND estado IN ('Por tomar', 'Tomado', 'Iniciado', 'Con diferencia')", (str(rec_id),))
            for f in filas:
                con.ejecutar("UPDATE {r}.conteo SET estado = 'Cancelado', cerrado_en = ?, cerrado_por = ?, motivo_cierre = ? WHERE conteo_id = ?",
                             (_iso(self.ahora()), str(usuario_id), str(motivo or "")[:300], f["conteo_id"]))
                self._anotar(con, "conteo", f["conteo_id"], "cancelado", f["estado"], "Cancelado", usuario_id, "miniapp", {"motivo": motivo})
        return [f["conteo_id"] for f in filas]

    # ── las diferencias, los ajustes y las investigaciones (corte 2, F4) ────
    def motivos(self, solo_activos=True):
        with self._con() as con:
            return con.todos("SELECT * FROM {r}.motivo_diferencia" + (" WHERE activo = 1" if solo_activos else "") + " ORDER BY orden")

    def motivos_por_uso(self):
        """F7: cuántas veces se eligió cada motivo (para ordenar los botones)."""
        with self._con() as con:
            return {r["motivo_id"]: int(r["n"]) for r in con.todos("SELECT motivo_id, COUNT(*) AS n FROM {r}.diferencia WHERE motivo_id IS NOT NULL GROUP BY motivo_id")}

    def motivo(self, motivo_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {r}.motivo_diferencia WHERE motivo_id = ?", (str(motivo_id or ""),))

    _SQL_DIF = """SELECT d.*, l.descripcion, l.umb, l.fisico_total, l.stock_foto, l.costo_foto, l.recibido_sin_sic, l.sin_sic_detalle, m.nombre AS motivo_nombre, c.contado_por, c.tipo AS conteo_tipo,
                         x.proveedor_nombre, x.referencia
                  FROM {r}.diferencia d
                  LEFT JOIN {r}.conteo_linea l ON l.conteo_id = d.conteo_id AND l.master_id = d.master_id
                  LEFT JOIN {r}.motivo_diferencia m ON m.motivo_id = d.motivo_id
                  LEFT JOIN {r}.conteo c ON c.conteo_id = d.conteo_id
                  LEFT JOIN {r}.recepcion x ON x.rec_id = d.rec_id"""

    def diferencia(self, dif_id):
        with self._con() as con:
            d = con.uno(self._SQL_DIF + " WHERE d.dif_id = ?", (str(dif_id),))
            if not d:
                return None
            d["ajustes"] = con.todos("SELECT * FROM {r}.ajuste WHERE dif_id = ? ORDER BY propuesto_en", (d["dif_id"],))
            d["investigaciones"] = con.todos("SELECT * FROM {r}.investigacion WHERE dif_id = ? ORDER BY abierta_en", (d["dif_id"],))
        return d

    def diferencias_pendientes(self, almacen):
        """Las que alguien tiene que mover: por decidir, con ajuste por aprobar o sin referencia, o en investigación."""
        with self._con() as con:
            return con.todos(self._SQL_DIF + " WHERE d.almacen = ? AND d.estado IN ('Persistente', 'Ajuste propuesto', 'Ajuste aprobado', 'En investigación', 'Vencida') ORDER BY d.creada_en",
                             (str(almacen),))

    def diferencias_de_conteo(self, conteo_id):
        with self._con() as con:
            return con.todos(self._SQL_DIF + " WHERE d.conteo_id = ? AND d.estado <> 'Menor' ORDER BY d.master_id", (str(conteo_id),))

    def ajustes_de_conteo(self, conteo_id):
        with self._con() as con:
            return con.todos("SELECT * FROM {r}.ajuste WHERE conteo_id = ? ORDER BY propuesto_en", (str(conteo_id),))

    def investigaciones_de_conteo(self, conteo_id):
        with self._con() as con:
            return con.todos("""SELECT i.*, m.nombre AS motivo_nombre FROM {r}.investigacion i JOIN {r}.diferencia d ON d.dif_id = i.dif_id
                                LEFT JOIN {r}.motivo_diferencia m ON m.motivo_id = d.motivo_id WHERE i.conteo_id = ? ORDER BY i.abierta_en""", (str(conteo_id),))

    def decidir_diferencia(self, dif_id, estado, motivo_id, motivo_texto, salida, usuario_id, momento, ajuste=None, investigacion=None, origen="miniapp"):
        """La decisión y lo que nace con ella (el ajuste o la investigación), en una transacción. Devuelve el id de lo que nació."""
        nuevo_id = None
        with self._con() as con, con.transaccion():
            d = con.uno("SELECT * FROM {r}.diferencia WITH (UPDLOCK, ROWLOCK) WHERE dif_id = ?", (str(dif_id),))
            if not d:
                raise ValueError("No existe esa diferencia.")
            con.ejecutar("UPDATE {r}.diferencia SET estado = ?, motivo_id = ?, motivo_texto = ?, salida = ?, decidida_por = ?, decidida_en = ? WHERE dif_id = ?",
                         (estado, motivo_id, (motivo_texto or "")[:300], salida, str(usuario_id), _iso(momento), str(dif_id)))
            self._anotar(con, "diferencia", dif_id, "decidida", d["estado"], estado, usuario_id, origen, {"motivo": motivo_id, "salida": salida})
            if ajuste:
                nuevo_id = str(uuid.uuid4())
                con.ejecutar("""INSERT INTO {r}.ajuste (ajuste_id, dif_id, rec_id, conteo_id, almacen, master_id, cantidad, monto_rd, requiere_gerencia, estado, propuesto_por, propuesto_en,
                                aprobado_por, aprobado_en, referencia_sic, referencia_por, referencia_en) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                             (nuevo_id, str(dif_id), d["rec_id"], d["conteo_id"], d["almacen"], d["master_id"], float(d["cantidad"]), abs(float(d["impacto_rd"])),
                              1 if ajuste.get("requiere_gerencia") else 0, ajuste["estado"], str(usuario_id), _iso(momento),
                              str(usuario_id) if ajuste["estado"] in ("aprobado", "registrado") else None, _iso(momento) if ajuste["estado"] in ("aprobado", "registrado") else None,
                              ajuste.get("referencia_sic") or None, str(usuario_id) if ajuste.get("referencia_sic") else None, _iso(momento) if ajuste.get("referencia_sic") else None))
                self._anotar(con, "ajuste", nuevo_id, "propuesto", None, ajuste["estado"], usuario_id, origen, {"dif_id": dif_id, "monto_rd": abs(float(d["impacto_rd"]))})
            if investigacion:
                nuevo_id = str(uuid.uuid4())
                con.ejecutar("""INSERT INTO {r}.investigacion (inv_id, dif_id, rec_id, conteo_id, almacen, master_id, estado, abierta_por, abierta_en, vence_en)
                                VALUES (?, ?, ?, ?, ?, ?, 'abierta', ?, ?, ?)""",
                             (nuevo_id, str(dif_id), d["rec_id"], d["conteo_id"], d["almacen"], d["master_id"], str(usuario_id), _iso(momento), _iso(investigacion["vence_en"])))
                self._anotar(con, "investigacion", nuevo_id, "abierta", None, "abierta", usuario_id, origen, {"dif_id": dif_id, "vence_en": _iso(investigacion["vence_en"])})
        return nuevo_id

    def ajuste(self, ajuste_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {r}.ajuste WHERE ajuste_id = ?", (str(ajuste_id),))

    def investigacion(self, inv_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {r}.investigacion WHERE inv_id = ?", (str(inv_id),))

    def investigaciones_abiertas(self):
        with self._con() as con:
            return con.todos("SELECT * FROM {r}.investigacion WHERE estado <> 'cerrada' ORDER BY vence_en")

    def mover_ajuste(self, ajuste_id, estado_ajuste, estado_dif, usuario_id, momento, origen="miniapp", **campos):
        """El ajuste y su diferencia cambian juntos, con la fila bloqueada. Devuelve (ajuste, dif) o (None, None) si no existe."""
        with self._con() as con, con.transaccion():
            a = con.uno("SELECT * FROM {r}.ajuste WITH (UPDLOCK, ROWLOCK) WHERE ajuste_id = ?", (str(ajuste_id),))
            if not a:
                return None, None
            cambios = dict(campos)
            cambios["estado"] = estado_ajuste
            con.ejecutar("UPDATE {r}.ajuste SET %s WHERE ajuste_id = ?" % ", ".join(k + " = ?" for k in cambios),
                         [(_iso(v) if hasattr(v, "isoformat") else v) for v in cambios.values()] + [str(ajuste_id)])
            self._anotar(con, "ajuste", ajuste_id, estado_ajuste, a["estado"], estado_ajuste, usuario_id, origen)
            d = con.uno("SELECT estado, salida FROM {r}.diferencia WHERE dif_id = ?", (a["dif_id"],))
            con.ejecutar("UPDATE {r}.diferencia SET estado = ?, salida = ? WHERE dif_id = ?",
                         (estado_dif, None if estado_dif == "Persistente" else d["salida"], a["dif_id"]))
            if d["estado"] != estado_dif:
                self._anotar(con, "diferencia", a["dif_id"], "estado", d["estado"], estado_dif, usuario_id, origen, {"ajuste": ajuste_id})
        return self.ajuste(ajuste_id), self.diferencia(a["dif_id"])

    def mover_investigacion(self, inv_id, estado_inv, estado_dif, usuario_id, momento, origen="miniapp", **campos):
        with self._con() as con, con.transaccion():
            i = con.uno("SELECT * FROM {r}.investigacion WITH (UPDLOCK, ROWLOCK) WHERE inv_id = ?", (str(inv_id),))
            if not i:
                return None, None
            cambios = dict(campos)
            cambios["estado"] = estado_inv
            con.ejecutar("UPDATE {r}.investigacion SET %s WHERE inv_id = ?" % ", ".join(k + " = ?" for k in cambios),
                         [(_iso(v) if hasattr(v, "isoformat") else v) for v in cambios.values()] + [str(inv_id)])
            self._anotar(con, "investigacion", inv_id, estado_inv, i["estado"], estado_inv, usuario_id, origen, {k: str(v)[:120] for k, v in campos.items() if k != "estado"})
            if estado_dif:
                d = con.uno("SELECT estado FROM {r}.diferencia WHERE dif_id = ?", (i["dif_id"],))
                con.ejecutar("UPDATE {r}.diferencia SET estado = ? WHERE dif_id = ?", (estado_dif, i["dif_id"]))
                if d["estado"] != estado_dif:
                    self._anotar(con, "diferencia", i["dif_id"], "estado", d["estado"], estado_dif, usuario_id, origen, {"investigacion": inv_id})
        return self.investigacion(inv_id), self.diferencia(i["dif_id"])

    def marcar_aviso_investigacion(self, inv_id, campo):
        with self._con() as con:
            con.ejecutar("UPDATE {r}.investigacion SET %s = 1 WHERE inv_id = ?" % ("aviso_previo" if campo == "previo" else "aviso_vencida"), (str(inv_id),))

    def cerrar_conteo_por_decision(self, conteo_id, estado, usuario_id, momento, copias=(), rec_estado=None, motivo_cierre=None, referencia_sic=None):
        """El conteo que midió las diferencias cambia de estado con sus copias; la REC, si toca. Devuelve si cambió."""
        with self._con() as con, con.transaccion():
            c = con.uno("SELECT * FROM {r}.conteo WITH (UPDLOCK, ROWLOCK) WHERE conteo_id = ?", (str(conteo_id),))
            if not c:
                return False
            cambio = c["estado"] != estado
            if cambio:
                con.ejecutar("UPDATE {r}.conteo SET estado = ?, cerrado_en = ?, cerrado_por = ?, motivo_cierre = COALESCE(?, motivo_cierre), referencia_sic = COALESCE(?, referencia_sic) WHERE conteo_id = ?",
                             (estado, _iso(momento), str(usuario_id), motivo_cierre, referencia_sic, str(conteo_id)))
                self._anotar(con, "conteo", conteo_id, "estado", c["estado"], estado, usuario_id, "sistema")
            elif motivo_cierre is not None or referencia_sic is not None:
                con.ejecutar("UPDATE {r}.conteo SET motivo_cierre = COALESCE(?, motivo_cierre), referencia_sic = COALESCE(?, referencia_sic) WHERE conteo_id = ?",
                             (motivo_cierre, referencia_sic, str(conteo_id)))
            for tipo, datos in copias:
                self._cambio(con, tipo, datos, rec_id=c["rec_id"], almacen=c["almacen"])
            if rec_estado:
                self._mover_rec_existencia(con, c["rec_id"], rec_estado, usuario_id, {"conteo": conteo_id})
        return cambio

    # ── la llegada (corte 2, F5) ────────────────────────────────────────────
    def linea(self, linea_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {r}.linea WHERE linea_id = ?", (str(linea_id),))

    def recepciones_para_llegada(self, almacen):
        with self._con() as con:
            return con.todos("""SELECT r.*, (SELECT COUNT(*) FROM {r}.linea l WHERE l.rec_id = r.rec_id AND l.vino = 1) AS n_lineas,
                                       (SELECT t.numero FROM {t}.turnos t WHERE t.id = r.turno_id) AS turno_numero
                                FROM {r}.recepcion r WHERE r.almacen = ? AND r.estado IN ('Existencia pendiente', 'Existencia en curso', 'Existencia cerrada', 'Existencia con diferencia', 'Llegada en curso', 'Llegada contada')
                                ORDER BY r.creada_en""", (str(almacen),))

    def recepciones_recientes(self, almacen, desde):
        """21/10 (navegación): las REC del almacén creadas desde `desde` (hoy) más las que siguen abiertas, las más nuevas primero."""
        with self._con() as con:
            return con.todos("""SELECT r.*, (SELECT COUNT(*) FROM {r}.linea l WHERE l.rec_id = r.rec_id AND l.vino = 1) AS n_lineas,
                                       (SELECT t.numero FROM {t}.turnos t WHERE t.id = r.turno_id) AS turno_numero
                                FROM {r}.recepcion r WHERE r.almacen = ? AND (r.creada_en >= ? OR r.estado NOT IN ('Recibida', 'Cancelada'))
                                ORDER BY r.creada_en DESC""", (str(almacen), _iso(desde)))

    def guardar_llegada(self, rec_id, capturas, usuario_id, momento):
        """
        recibido y averiado por master; la REC pasa a «Llegada en curso» la primera vez. 05/11: si la llegada se reabrió después de
        ver lo esperado, cada línea que cambia queda como versión nueva (rec.linea_version, con quién, cuándo y la reapertura) y
        marcada `corregida`; la versión original no se toca.
        """
        with self._con() as con, con.transaccion():
            reap = con.uno("SELECT TOP 1 reapertura_id, motivo, nota FROM {r}.reapertura WHERE rec_id = ? ORDER BY reapertura_id DESC", (str(rec_id),))
            for master, cap in (capturas or {}).items():
                nuevo = (round(float(cap["recibido"]), 4), round(float(cap.get("averiado") or 0), 4))
                if reap:
                    l = con.uno("SELECT linea_id, recibido, averiado, recibido_por, recibido_en FROM {r}.linea WHERE rec_id = ? AND master_id = ? AND vino = 1", (str(rec_id), str(master)))
                    antes = None if not l or l.get("recibido") is None else (round(float(l["recibido"]), 4), round(float(l.get("averiado") or 0), 4))
                    if l and antes != nuevo:
                        ult = int(con.escalar("SELECT COALESCE(MAX(version), 0) FROM {r}.linea_version WHERE linea_id = ?", (str(l["linea_id"]),)) or 0)
                        if not ult:   # la línea no tenía conteo al reabrir («producto que no se contó») o apareció después: su original es «sin contar»
                            con.ejecutar("""INSERT INTO {r}.linea_version (linea_id, rec_id, version, recibido, averiado, origen, reapertura_id, por, en)
                                            VALUES (?, ?, 1, ?, ?, 'original', NULL, ?, ?)""",
                                         (str(l["linea_id"]), str(rec_id), l.get("recibido"), l.get("averiado"), l.get("recibido_por"), l.get("recibido_en")))
                            ult = 1
                        con.ejecutar("""INSERT INTO {r}.linea_version (linea_id, rec_id, version, recibido, averiado, origen, reapertura_id, por, en)
                                        VALUES (?, ?, ?, ?, ?, 'correccion', ?, ?, ?)""",
                                     (str(l["linea_id"]), str(rec_id), ult + 1, nuevo[0], nuevo[1], int(reap["reapertura_id"]), str(usuario_id), _iso(momento)))
                        v1 = con.uno("SELECT recibido, averiado FROM {r}.linea_version WHERE linea_id = ? AND version = 1", (str(l["linea_id"]),))
                        original = None if v1.get("recibido") is None else (round(float(v1["recibido"]), 4), round(float(v1.get("averiado") or 0), 4))
                        # corregida = el valor de hoy no es el del conteo a ciegas (si vuelve al original, deja de estar corregida; las versiones quedan)
                        con.ejecutar("UPDATE {r}.linea SET corregida = ? WHERE linea_id = ?", (1 if original != nuevo else 0, str(l["linea_id"])))
                        self._anotar(con, "linea", l["linea_id"], "corregida", "sin contar" if antes is None else "{:g}".format(antes[0]), "{:g}".format(nuevo[0]), usuario_id, "miniapp",
                                     {"rec_id": rec_id, "reapertura_id": reap["reapertura_id"], "motivo": reap["motivo"], "averiado": [None if antes is None else antes[1], nuevo[1]]})
                con.ejecutar("UPDATE {r}.linea SET recibido = ?, averiado = ?, recibido_por = ?, recibido_en = ? WHERE rec_id = ? AND master_id = ? AND vino = 1",
                             (nuevo[0], nuevo[1], str(usuario_id), _iso(momento), str(rec_id), str(master)))
            r = con.uno("SELECT estado FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if r and r["estado"] not in ("Llegada en curso", "Llegada contada"):
                con.ejecutar("UPDATE {r}.recepcion SET estado = 'Llegada en curso', llegada_iniciada_en = COALESCE(llegada_iniciada_en, ?) WHERE rec_id = ?", (_iso(momento), str(rec_id)))
                self._anotar(con, "recepcion", rec_id, "estado", r["estado"], "Llegada en curso", usuario_id, "miniapp")
        return len(capturas or {})

    def marcar_llegada_contada(self, rec_id, usuario_id, momento):
        """Etapa 5: el equipo terminó de contar la llegada; falta la confirmación de un encargado."""
        with self._con() as con, con.transaccion():
            r = con.uno("SELECT estado FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not r or r["estado"] == "Recibida":
                raise ValueError("La REC no está en llegada.")
            con.ejecutar("UPDATE {r}.recepcion SET estado = 'Llegada contada', llegada_iniciada_en = COALESCE(llegada_iniciada_en, ?), llegada_contada_en = ?, llegada_contada_por = ? WHERE rec_id = ?",
                         (_iso(momento), _iso(momento), str(usuario_id), str(rec_id)))
            self._anotar(con, "recepcion", rec_id, "llegada_contada", r["estado"], "Llegada contada", usuario_id, "miniapp")
        return True

    def reabrir_llegada(self, rec_id, usuario_id, momento, motivo="", nota=""):
        """
        Etapa 5: un encargado devuelve la llegada a «en curso» para corregir el conteo. 05/11: con su motivo (rec.reapertura); la primera
        vez guarda el conteo original de cada línea como versión 1 (rec.linea_version), que ya no se pisa. Devuelve el id de la reapertura.
        """
        with self._con() as con, con.transaccion():
            r = con.uno("SELECT estado FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not r or r["estado"] != "Llegada contada":
                raise ValueError("La llegada no está contada.")
            rid_ = con.escalar("""INSERT INTO {r}.reapertura (rec_id, motivo, nota, por, en) OUTPUT INSERTED.reapertura_id VALUES (?, ?, ?, ?, ?)""",
                               (str(rec_id), str(motivo)[:20], str(nota or "")[:200], str(usuario_id), _iso(momento)))
            con.ejecutar("""INSERT INTO {r}.linea_version (linea_id, rec_id, version, recibido, averiado, origen, reapertura_id, por, en)
                            SELECT l.linea_id, l.rec_id, 1, l.recibido, l.averiado, 'original', NULL, l.recibido_por, l.recibido_en FROM {r}.linea l
                            WHERE l.rec_id = ? AND l.vino = 1 AND l.recibido IS NOT NULL
                              AND NOT EXISTS (SELECT 1 FROM {r}.linea_version v WHERE v.linea_id = l.linea_id)""", (str(rec_id),))
            con.ejecutar("UPDATE {r}.recepcion SET estado = 'Llegada en curso', llegada_contada_en = NULL, llegada_contada_por = NULL WHERE rec_id = ?", (str(rec_id),))
            self._anotar(con, "recepcion", rec_id, "llegada_reabierta", "Llegada contada", "Llegada en curso", usuario_id, "miniapp", {"motivo": motivo, "nota": nota})
        return int(rid_)

    def correcciones_de(self, rec_id):
        """05/11: las reaperturas de la llegada y las versiones de cada línea (la 1 es el conteo original), para el expediente."""
        with self._con() as con:
            reaps = con.todos("SELECT * FROM {r}.reapertura WHERE rec_id = ? ORDER BY reapertura_id", (str(rec_id),))
            vers = con.todos("""SELECT v.*, l.master_id, l.descripcion, l.umb, l.orden FROM {r}.linea_version v JOIN {r}.linea l ON l.linea_id = v.linea_id
                                WHERE v.rec_id = ? ORDER BY l.orden, v.version""", (str(rec_id),))
        return {"reaperturas": reaps, "versiones": vers}

    def recibidas_sin_salida(self, almacen, antes_de):
        """Etapa 5 (mensaje 6): las REC recibidas antes de `antes_de` cuyo turno no tiene salida registrada."""
        with self._con() as con:
            return con.todos("""SELECT r.rec_id, r.turno_id, r.proveedor_nombre, r.recibida_en, r.recibida_por, r.confirmar_delegado_a, t.numero
                                FROM {r}.recepcion r JOIN {t}.turnos t ON t.id = r.turno_id
                                WHERE r.almacen = ? AND r.estado = 'Recibida' AND r.recibida_en <= ? AND (t.salida IS NULL OR t.salida = '')
                                ORDER BY r.recibida_en""", (str(almacen), _iso(antes_de)))

    def _poner_devoluciones(self, con, rec_id, devoluciones):
        """04/11: lo que vuelve en el camión: lo que se queda (recibido, averiado) y lo que volvió en total, con su motivo y su nota."""
        for master, d in (devoluciones or {}).items():
            con.ejecutar("""UPDATE {r}.linea SET recibido = ?, averiado = ?, devuelto = ?, devuelto_motivo = ?, devuelto_nota = ?
                            WHERE rec_id = ? AND master_id = ?""",
                         (float(d["recibido"]), float(d["averiado"]), float(d["devuelto"]), str(d["motivo"])[:60], (d.get("nota") or "")[:200] or None, str(rec_id), str(master)))

    def devolver(self, rec_id, devoluciones, repartos, entrega, usuario_id, momento, origen="miniapp"):
        """
        04/11: el conduce que el encargado crea después de confirmar (en la ficha, con el camión en el patio): las líneas, lo recibido
        por OC y la entrega (tipo y faltantes), en una transacción. Las copias al WMS salen aparte, con el folio del conduce.
        """
        with self._con() as con, con.transaccion():
            r = con.uno("SELECT * FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not r or r["estado"] != "Recibida":
                raise ValueError("La REC no está recibida.")
            self._poner_devoluciones(con, rec_id, devoluciones)
            for linea_id, lista in (repartos or {}).items():
                for o in lista:
                    con.ejecutar("UPDATE {r}.linea_oc SET recibido = ? WHERE linea_id = ? AND orden_oc = ?", (float(o["recibido"]), str(linea_id), str(o["orden_oc"])))
            con.ejecutar("UPDATE {r}.entrega SET tipo = ?, faltantes = ? WHERE rec_id = ?", (entrega["tipo"], int(entrega.get("faltantes") or 0), str(rec_id)))
            self._anotar(con, "recepcion", rec_id, "devolucion", None, None, usuario_id, origen,
                         {m: {"devuelto": d["devuelto"], "motivo": d["motivo"]} for m, d in (devoluciones or {}).items()})
        return True

    def confirmar_llegada(self, rec_id, repartos, sobrantes, entrega, usuario_id, momento, copias, devoluciones=None, esperados=None):
        """
        Lo recibido por OC, los sobrantes retenidos, la entrega, lo que vuelve en el camión (04/11), la REC «Recibida» y las copias, en
        una transacción. `esperados` (04/11, recibo._esperado_vigente): lo esperado que bajó porque otra REC recibió parte de la OC.
        """
        with self._con() as con, con.transaccion():
            r = con.uno("SELECT * FROM {r}.recepcion WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not r or r["estado"] == "Recibida":
                raise ValueError("La REC no está en llegada.")
            for linea_id, e in (esperados or {}).items():
                con.ejecutar("UPDATE {r}.linea SET esperado = ? WHERE linea_id = ? AND rec_id = ?", (float(e["esperado"]), str(linea_id), str(rec_id)))
                for orden, n in (e.get("ocs") or {}).items():
                    con.ejecutar("UPDATE {r}.linea_oc SET esperado = ? WHERE linea_id = ? AND orden_oc = ?", (float(n), str(linea_id), str(orden)))
                self._anotar(con, "linea", linea_id, "esperado", "{:g}".format(float(e["antes"])), "{:g}".format(float(e["esperado"])), usuario_id, "servicio",
                             {"rec_id": rec_id, "motivo": "otra REC recibió parte de la OC", "ocs": e.get("ocs")})
            for linea_id, lista in (repartos or {}).items():
                for o in lista:
                    con.ejecutar("UPDATE {r}.linea_oc SET recibido = ? WHERE linea_id = ? AND orden_oc = ?", (float(o["recibido"]), str(linea_id), str(o["orden_oc"])))
            con.ejecutar("UPDATE {r}.linea SET sobrante = NULL, sobrante_tipo = NULL WHERE rec_id = ?", (str(rec_id),))
            for master, s in (sobrantes or {}).items():
                if isinstance(s, dict):       # 21/10: decidido en la puerta; lo devuelto no se recibe
                    con.ejecutar("UPDATE {r}.linea SET sobrante = ?, sobrante_tipo = ?, recibido = ? WHERE rec_id = ? AND master_id = ?",
                                 (float(s["sobrante"]), s.get("tipo"), float(s["recibido"]), str(rec_id), str(master)))
                else:
                    con.ejecutar("UPDATE {r}.linea SET sobrante = ? WHERE rec_id = ? AND master_id = ?", (float(s), str(rec_id), str(master)))
            self._poner_devoluciones(con, rec_id, devoluciones)
            con.ejecutar("""INSERT INTO {r}.entrega (rec_id, tipo, declarada, nota, foto_conduce_id, faltantes, sobrantes, confirmada_por, confirmada_en, sin_firma, testigo_id)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (str(rec_id), entrega["tipo"], entrega.get("declarada") or "", (entrega.get("nota") or "")[:300], entrega.get("foto_conduce_id"),
                          int(entrega.get("faltantes") or 0), int(entrega.get("sobrantes") or 0), str(usuario_id), entrega["confirmada_en"],
                          1 if entrega.get("sin_firma") else 0, (str(entrega["testigo_id"]) if entrega.get("testigo_id") else None)))
            con.ejecutar("UPDATE {r}.recepcion SET estado = 'Recibida', recibida_en = ?, recibida_por = ? WHERE rec_id = ?", (_iso(momento), str(usuario_id), str(rec_id)))
            self._anotar(con, "recepcion", rec_id, "recibida", r["estado"], "Recibida", usuario_id, "miniapp", {"tipo": entrega["tipo"], "faltantes": entrega.get("faltantes"), "sobrantes": entrega.get("sobrantes")})
            for tipo, datos in copias:
                self._cambio(con, tipo, datos, rec_id=rec_id, turno_id=r["turno_id"], almacen=r["almacen"])
        return True

    def entrega(self, rec_id):
        with self._con() as con:
            return con.uno("SELECT * FROM {r}.entrega WHERE rec_id = ?", (str(rec_id),))

    def confirmar_testigo(self, rec_id, usuario_id, momento):
        """07/11: el testigo confirma que el chofer se negó a firmar el conduce. Devuelve False si no es el testigo o ya confirmó."""
        with self._con() as con, con.transaccion():
            n = con.ejecutar("""UPDATE {r}.entrega SET testigo_confirmado_en = ? WHERE rec_id = ? AND sin_firma = 1 AND testigo_id = ? AND testigo_confirmado_en IS NULL""",
                             (_iso(momento), str(rec_id), str(usuario_id)))
            if n:
                self._anotar(con, "entrega", rec_id, "testigo_confirmo", "testigo pendiente", "testigo confirmó", usuario_id, "bot", {"rec_id": rec_id})
        return n > 0

    def delegar_confirmacion(self, rec_id, usuario_id, momento, motivo):
        """
        07/11: la confirmación de la llegada pasa a quien la contó, por ausencia de los encargados (motivo 'ausentes' o 'sin_respuesta').
        Solo con la llegada contada y sin delegar antes. Devuelve True si quedó delegada ahora.
        """
        with self._con() as con, con.transaccion():
            n = con.ejecutar("""UPDATE {r}.recepcion SET confirmar_delegado_a = ?, confirmar_delegado_en = ?, confirmar_delegado_motivo = ?
                                WHERE rec_id = ? AND estado = 'Llegada contada' AND confirmar_delegado_a IS NULL""",
                             (str(usuario_id), _iso(momento), str(motivo)[:20], str(rec_id)))
            if n:
                self._anotar(con, "recepcion", rec_id, "confirmacion_delegada", None, str(usuario_id), "sistema", "servicio", {"motivo": motivo})
        return n > 0

    def llegadas_sin_confirmar(self, almacen, contadas_antes_de):
        """07/11: las llegadas contadas antes de esa hora que nadie ha confirmado ni se han delegado (para «por ausencia de los encargados»)."""
        with self._con() as con:
            return con.todos("""SELECT rec_id, almacen, proveedor_nombre, llegada_contada_por, llegada_contada_en FROM {r}.recepcion
                                WHERE almacen = ? AND estado = 'Llegada contada' AND confirmar_delegado_a IS NULL AND llegada_contada_por IS NOT NULL
                                  AND llegada_contada_en <= ? ORDER BY llegada_contada_en""", (str(almacen), _iso(contadas_antes_de)))

    def decidir_sobrante(self, rec_id, decision, nota, usuario_id, momento, copia, origen="miniapp"):
        with self._con() as con, con.transaccion():
            e = con.uno("SELECT * FROM {r}.entrega WITH (UPDLOCK, ROWLOCK) WHERE rec_id = ?", (str(rec_id),))
            if not e or e.get("decision_compras"):
                raise ValueError("sin sobrante por decidir")
            con.ejecutar("UPDATE {r}.entrega SET decision_compras = ?, decision_nota = ?, decidido_por = ?, decidido_en = ? WHERE rec_id = ?",
                         (decision, (nota or "")[:300], str(usuario_id), _iso(momento), str(rec_id)))
            e2 = con.uno("SELECT * FROM {r}.entrega WHERE rec_id = ?", (str(rec_id),))
            self._cambio(con, "rec.entrega", copia(dict(e2, decidido_en=_iso(momento))), rec_id=rec_id, almacen=con.escalar("SELECT almacen FROM {r}.recepcion WHERE rec_id = ?", (str(rec_id),)))
            self._anotar(con, "recepcion", rec_id, "sobrante_" + decision, None, None, usuario_id, origen, {"nota": nota})
        return e2

    def autorizar_linea(self, linea_id, decision, usuario_id, momento, comentario, copia, origen="miniapp"):
        with self._con() as con, con.transaccion():
            l = con.uno("SELECT * FROM {r}.linea WITH (UPDLOCK, ROWLOCK) WHERE linea_id = ?", (str(linea_id),))
            if not l:
                raise ValueError("no existe la línea")
            con.ejecutar("UPDATE {r}.linea SET autorizacion = ?, autorizado_por = ?, autorizado_en = ?, comentario = ? WHERE linea_id = ?",
                         (decision, str(usuario_id), _iso(momento), comentario[:200], str(linea_id)))
            self._cambio(con, "rec.no_esperado", copia, rec_id=l["rec_id"], almacen=con.escalar("SELECT almacen FROM {r}.recepcion WHERE rec_id = ?", (l["rec_id"],)))
            self._anotar(con, "linea", linea_id, "no_esperado_" + decision, l["autorizacion"], decision, usuario_id, origen, {"rec_id": l["rec_id"], "master_id": l["master_id"]})
        return True

    # ── los cambios hacia el WMS ─────────────────────────────────────────────
    # ── etapa 5 (E3): el costo de la OC, los documentos (el conduce de devolución) y lo que Compras tiene por autorizar ──
    def poner_costos(self, rec_id, costos):
        """{master_id: costo por unidad del master a precio de la OC} -> rec.linea.costo_oc. Devuelve cuántas líneas."""
        n = 0
        with self._con() as con, con.transaccion():
            for master, costo in (costos or {}).items():
                if costo is None:
                    continue
                n += int(con.ejecutar("UPDATE {r}.linea SET costo_oc = ? WHERE rec_id = ? AND master_id = ?", (float(costo), str(rec_id), str(master))) or 0)
        return n

    def crear_documento(self, rec_id, tipo, lineas, generar, por, origen="miniapp", mime="application/pdf"):
        """
        Un documento de la REC (el conduce de devolución): `numero` es el siguiente de esa REC y, 04/11, el conduce lleva además su
        folio DEV-<almacén>-NNNNNN, el siguiente de la serie del almacén (rec.folio), dado en la misma transacción: dos encargados a
        la vez nunca reciben el mismo. `generar(numero, folio)` devuelve (nombre, bytes). Queda en la bitácora. Devuelve el documento
        sin los bytes.
        """
        did = str(uuid.uuid4())
        ahora = self.ahora()
        with self._con() as con, con.transaccion():
            folio, serie = None, None
            if tipo == "conduce_devolucion":
                # 04/11: primero el candado de la serie (sp_getapplock, hasta el final de la transacción): los conduces del almacén
                # se hacen en fila. Con solo UPDLOCK/HOLDLOCK sobre documento y folio, cinco a la vez daban un deadlock.
                serie = "DEV-%s" % con.escalar("SELECT almacen FROM {r}.recepcion WHERE rec_id = ?", (str(rec_id),))
                r_lock = con.escalar("SET NOCOUNT ON; DECLARE @r int; EXEC @r = sp_getapplock @Resource = ?, @LockMode = 'Exclusive', @LockOwner = 'Transaction', @LockTimeout = 20000; SELECT @r",
                                     (self.base.esquema("rec") + ".folio." + serie,))
                if r_lock is None or int(r_lock) < 0:
                    raise RuntimeError("No se pudo tomar el turno para numerar el conduce (%s): intente otra vez." % r_lock)
            numero = int(con.escalar("SELECT ISNULL(MAX(numero), 0) + 1 FROM {r}.documento WITH (UPDLOCK, HOLDLOCK) WHERE rec_id = ?", (str(rec_id),)) or 1)
            if serie:
                folio = self._siguiente_folio(con, serie)
            nombre, datos = generar(numero, folio)
            con.ejecutar("""INSERT INTO {r}.documento (documento_id, rec_id, tipo, numero, lineas, nombre, mime, bytes, sha256, datos, creado_por, creado_en, origen, folio)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (did, str(rec_id), tipo, numero, json.dumps(lineas or [], ensure_ascii=False, default=str), str(nombre)[:120], mime, len(datos),
                          hashlib.sha256(datos).hexdigest(), pyodbc.Binary(datos), str(por), _iso(ahora), origen, folio))
            self._anotar(con, "recepcion", rec_id, "documento", None, None, por, origen, {"documento_id": did, "tipo": tipo, "numero": numero, "folio": folio, "lineas": len(lineas or [])})
        return self.documento(did, con_datos=False)

    def _siguiente_folio(self, con, serie):
        """El siguiente folio de la serie («DEV-101» → «DEV-101-000001»), dentro de la transacción de quien lo pide."""
        if con.escalar("SELECT COUNT(*) FROM {r}.folio WITH (UPDLOCK, HOLDLOCK) WHERE serie = ?", (serie,)) == 0:
            con.ejecutar("INSERT INTO {r}.folio (serie, ultimo) VALUES (?, 0)", (serie,))
        con.ejecutar("UPDATE {r}.folio SET ultimo = ultimo + 1 WHERE serie = ?", (serie,))
        return "%s-%06d" % (serie, int(con.escalar("SELECT ultimo FROM {r}.folio WHERE serie = ?", (serie,))))

    def documento(self, documento_id, con_datos=True):
        with self._con() as con:
            d = con.uno("SELECT * FROM {r}.documento WHERE documento_id = ?", (str(documento_id),))
        if not d:
            return None
        try:
            d["lineas"] = json.loads(d["lineas"]) if d.get("lineas") else []
        except ValueError:
            d["lineas"] = []
        if con_datos:
            d["datos"] = bytes(d["datos"]) if d.get("datos") is not None else None
        else:
            d.pop("datos", None)
        return d

    def documentos(self, rec_id):
        with self._con() as con:
            filas = con.todos("SELECT documento_id, rec_id, tipo, numero, lineas, nombre, mime, bytes, sha256, creado_por, creado_en, origen, folio FROM {r}.documento WHERE rec_id = ? ORDER BY numero", (str(rec_id),))
        for d in filas:
            try:
                d["lineas"] = json.loads(d["lineas"]) if d.get("lineas") else []
            except ValueError:
                d["lineas"] = []
        return filas

    def no_esperados_pendientes(self, almacenes=None):
        """Las líneas no esperadas sin decidir de las REC vivas, con su REC («Por autorizar» en el inicio de la oficina)."""
        sql = """SELECT l.linea_id, l.rec_id, l.master_id, l.descripcion, l.umb, l.recibido, r.almacen, r.proveedor_nombre, r.factura, r.estado, r.creada_en, r.turno_id
                 FROM {r}.linea l JOIN {r}.recepcion r ON r.rec_id = l.rec_id
                 WHERE l.no_esperado = 1 AND l.autorizacion = 'pendiente' AND r.estado <> 'Cancelada'"""
        args = []
        if almacenes:
            sql += " AND r.almacen IN (%s)" % ",".join("?" * len(list(almacenes)))
            args = [str(a) for a in almacenes]
        with self._con() as con:
            return con.todos(sql + " ORDER BY r.creada_en, l.orden", args)

    # ── F6: el resumen diario ──────────────────────────────────────────────
    def datos_resumen(self, inicio, fin, almacenes):
        """
        Lo del día [inicio, fin) por almacén ({almacen: {rec_creadas, recibidas, incompletas, sobrantes, conteos, recuentos,
        menores, mayores, no_esperados}}) y lo que sigue abierto en todos ({diferencias_por_decidir, ajustes_por_aprobar,
        ajustes_sin_referencia, investigaciones, investigaciones_vencidas, sobrantes_retenidos, no_esperados_pendientes,
        recs_sin_recibir, rd_abierto}). Fechas con zona.
        """
        i, f = _iso(inicio), _iso(fin)
        dia = {str(a): {} for a in almacenes}

        def pon(alm, clave, n):
            if clave:
                d = dia.setdefault(str(alm), {})
                d[clave] = d.get(clave, 0) + int(n or 0)

        ab = {k: 0 for k in ("diferencias_por_decidir", "ajustes_por_aprobar", "ajustes_sin_referencia", "investigaciones", "investigaciones_vencidas",
                             "sobrantes_retenidos", "no_esperados_pendientes", "recs_sin_recibir", "rd_abierto", "entradas_pendientes")}
        with self._con() as con:
            for r in con.todos("SELECT almacen, COUNT(*) AS n FROM {r}.recepcion WHERE creada_en >= ? AND creada_en < ? GROUP BY almacen", (i, f)):
                pon(r["almacen"], "rec_creadas", r["n"])
            for r in con.todos("SELECT almacen, COUNT(*) AS n FROM {r}.recepcion WHERE recibida_en >= ? AND recibida_en < ? GROUP BY almacen", (i, f)):
                pon(r["almacen"], "recibidas", r["n"])
            for r in con.todos("""SELECT x.almacen, e.tipo, COUNT(*) AS n FROM {r}.entrega e JOIN {r}.recepcion x ON x.rec_id = e.rec_id
                                  WHERE e.confirmada_en >= ? AND e.confirmada_en < ? GROUP BY x.almacen, e.tipo""", (i, f)):
                pon(r["almacen"], {"incompleta": "incompletas", "sobrante": "sobrantes"}.get(r["tipo"]), r["n"])
            for r in con.todos("SELECT almacen, tipo, COUNT(*) AS n FROM {r}.conteo WHERE finalizado_en >= ? AND finalizado_en < ? AND provisional = 0 GROUP BY almacen, tipo", (i, f)):
                pon(r["almacen"], "conteos" if r["tipo"] == "existencia" else "recuentos", r["n"])
            for r in con.todos("""SELECT almacen, CASE WHEN estado = 'Menor' THEN 'menores' ELSE 'mayores' END AS k, COUNT(*) AS n FROM {r}.diferencia
                                  WHERE creada_en >= ? AND creada_en < ? GROUP BY almacen, CASE WHEN estado = 'Menor' THEN 'menores' ELSE 'mayores' END""", (i, f)):
                pon(r["almacen"], r["k"], r["n"])
            for r in con.todos("""SELECT x.almacen, COUNT(*) AS n FROM {r}.linea l JOIN {r}.recepcion x ON x.rec_id = l.rec_id
                                  WHERE l.no_esperado = 1 AND x.creada_en >= ? AND x.creada_en < ? GROUP BY x.almacen""", (i, f)):
                pon(r["almacen"], "no_esperados", r["n"])
            for r in con.todos("""SELECT estado, COUNT(*) AS n, SUM(ABS(impacto_rd)) AS rd FROM {r}.diferencia
                                  WHERE estado NOT IN ('Menor', 'Ajustada', 'Investigada', 'Cerrada') GROUP BY estado"""):
                est = r["estado"] or ""
                if est in ("Persistente", "Ajuste rechazado"):
                    ab["diferencias_por_decidir"] += r["n"]
                elif est == "Ajuste propuesto":
                    ab["ajustes_por_aprobar"] += r["n"]
                elif est == "Ajuste aprobado":
                    ab["ajustes_sin_referencia"] += r["n"]
                ab["rd_abierto"] += float(r["rd"] or 0)
            ab["investigaciones"] = int(con.escalar("SELECT COUNT(*) FROM {r}.investigacion WHERE cerrada_en IS NULL") or 0)
            ab["investigaciones_vencidas"] = int(con.escalar("SELECT COUNT(*) FROM {r}.investigacion WHERE cerrada_en IS NULL AND vence_en < ?", (_iso(self.ahora()),)) or 0)
            ab["sobrantes_retenidos"] = int(con.escalar("SELECT COUNT(*) FROM {r}.entrega WHERE tipo = 'sobrante' AND decision_compras IS NULL") or 0)
            ab["no_esperados_pendientes"] = int(con.escalar("""SELECT COUNT(*) FROM {r}.linea l JOIN {r}.recepcion x ON x.rec_id = l.rec_id
                                                               WHERE l.no_esperado = 1 AND l.autorizacion = 'pendiente' AND x.estado <> 'Cancelada'""") or 0)
            ab["recs_sin_recibir"] = int(con.escalar("SELECT COUNT(*) FROM {r}.recepcion WHERE estado NOT IN ('Recibida', 'Cancelada')") or 0)
            ab["entradas_pendientes"] = int(con.escalar("SELECT COUNT(*) FROM {r}.recepcion WHERE estado = 'Recibida' AND entrada_erp <> 'ligada'") or 0)
        return dia, ab

    def _cambio(self, con, tipo, datos, rec_id=None, turno_id=None, almacen=""):
        con.ejecutar("INSERT INTO {c}.cambio (tipo, rec_id, turno_id, almacen, datos, creado_en) VALUES (?, ?, ?, ?, ?, ?)",
                     (tipo, rec_id, turno_id, str(almacen or ""), json.dumps(datos, ensure_ascii=False, default=str), _iso(self.ahora())))

    def anotar_cambio(self, tipo, datos, rec_id=None, turno_id=None, almacen=""):
        with self._con() as con:
            self._cambio(con, tipo, datos, rec_id, turno_id, almacen)

    def cambios_pendientes(self, limite=50):
        with self._con() as con:
            filas = con.todos("SELECT TOP (?) seq, tipo, rec_id, turno_id, almacen, datos, creado_en FROM {c}.cambio WHERE aplicado_en IS NULL ORDER BY seq", (int(limite),))
        for f in filas:
            try:
                f["datos"] = json.loads(f["datos"])
            except ValueError:
                pass
        return filas

    def marcar_aplicados(self, seqs, por="wms"):
        if not seqs:
            return 0
        with self._con() as con:
            return con.ejecutar("UPDATE {c}.cambio SET aplicado_en = ?, aplicado_por = ? WHERE aplicado_en IS NULL AND seq IN (%s)" % ",".join("?" * len(seqs)),
                                [_iso(self.ahora()), por] + [int(s) for s in seqs])

    def cambios_de(self, rec_id):
        with self._con() as con:
            return con.todos("SELECT seq, tipo, aplicado_en FROM {c}.cambio WHERE rec_id = ? ORDER BY seq", (str(rec_id),))

    # ── bitácora ───────────────────────────────────────────────────────────
    def _anotar(self, con, entidad, entidad_id, accion, de, a, actor, origen, datos=None):
        con.ejecutar("INSERT INTO {b}.movimiento (ts, entidad, entidad_id, accion, de_estado, a_estado, actor_id, actor_origen, datos) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (_iso(self.ahora()), entidad, str(entidad_id), accion, de, a, None if actor is None else str(actor), origen,
                      json.dumps(datos, ensure_ascii=False, default=str) if datos is not None else None))
