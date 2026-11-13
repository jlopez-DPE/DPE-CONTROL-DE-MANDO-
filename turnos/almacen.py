# -*- coding: utf-8 -*-
"""
almacen.py - El almacén del servicio de turnos en SQL Server: puertas, numeración, turnos,
fotos, entrega al WMS, cola, eventos, proveedores, pantallas y límites por IP.

Hasta el corte 1.1 vivía en SQLite; el 16/10/2026 (corte 2, F0) pasó a SQL Server, base
Recepcion, esquema turnos, con las mismas tablas y columnas. Lo que había se lleva con
migrar_sqlite.py. La interfaz de esta clase no cambió: servicio, puente, recalibración y
bancos la usan igual.

UNA CONEXION POR OPERACION

    Waitress atiende con varios hilos. Cada operación abre su conexión (pyodbc reutiliza las
    del pool) y la cierra. Lo que necesita un número de turno o cambiar un estado va en una
    transacción con la fila bloqueada (UPDLOCK) o en un MERGE con HOLDLOCK: dos envíos
    simultáneos nunca reciben el mismo número y dos «Atender» no se pisan.

LA HORA

    República Dominicana es UTC-4 todo el año. Las fechas y horas de estas tablas son texto
    ISO con zona, como en SQLite: el código y la página del chofer recortan y comparan esos
    textos. El reloj se puede inyectar: las pruebas cambian de día sin esperar.

LA ENTREGA AL WMS ES UNICA

    Un turno nace 'nuevo'. El WMS lo lista, guarda su fila y confirma con su propio id
    (wms_id); desde ahí es 'entregado'. Confirmar dos veces con el mismo wms_id no hace nada;
    con otro wms_id es un conflicto (409).
"""
import hashlib
import hmac
import json
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import pyodbc

from base_sql import BaseSQL, conectar, reintenta_bloqueos

TZ = timezone(timedelta(hours=-4), "AST")

# Columnas del corte 1.1 sobre la tabla turnos (las conoce migrar_sqlite.py).
COLUMNAS_TURNO_11 = [
    ("proveedor_id", "TEXT NOT NULL DEFAULT ''"), ("proveedor_nombre", "TEXT NOT NULL DEFAULT ''"),
    ("empresa_texto", "TEXT NOT NULL DEFAULT ''"), ("estado_cola", "TEXT NOT NULL DEFAULT 'espera'"),
    ("hora_estimada", "TEXT"), ("delante", "INTEGER"), ("fuera_de_horario", "INTEGER NOT NULL DEFAULT 0"),
    ("llamado_en", "TEXT"), ("atencion_inicio", "TEXT"), ("atencion_fin", "TEXT"),
    ("salida", "TEXT"), ("salida_origen", "TEXT NOT NULL DEFAULT ''"), ("cancelado_por", "TEXT NOT NULL DEFAULT ''"),
    ("actualizado", "TEXT"),
    ("rec_lineas", "INTEGER"), ("rec_unidades", "REAL"),
]
ESTADOS_COLA = ("espera", "atencion", "atendido", "rechazado", "cancelado")
# Lo que manda el WMS (sus textos) y lo que significa aquí.
ESTADOS_WMS = {"en espera": "espera", "en atención": "atencion", "en atencion": "atencion", "atendido": "atendido",
               "rechazado sin oc": "rechazado", "cancelado": "cancelado"}
TIPOS_EVENTO = ("llamado", "espera", "atendido", "rechazado", "cancelado", "salida")

EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def normalizar_busqueda(s):
    """Para buscar empresas: mayúsculas, sin tildes ni signos, un espacio entre palabras."""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^A-Za-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip().upper()


def _dt(s):
    """ISO con zona -> datetime; None si no hay o no se entiende."""
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=TZ)


def _iso(momento):
    return momento.isoformat(timespec="seconds") if momento else None


class Almacen:
    def __init__(self, base, reloj=None):
        if not isinstance(base, BaseSQL):
            raise TypeError("Almacen necesita una BaseSQL (Config().base); el SQLite se migró con migrar_sqlite.py")
        self.base = base
        self.reloj = reloj or (lambda: datetime.now(TZ))
        with self._con() as con:
            if con.escalar("SELECT OBJECT_ID(?)", ("[%s].turnos" % base.esquema("turnos"),)) is None:
                raise RuntimeError("La base %s no tiene el esquema del servicio: corra turnos\\preparar_base.py" % base.descripcion())
            if not con.uno("SELECT 1 AS x FROM {t}.meta WHERE clave = 'sal'"):
                con.ejecutar("INSERT INTO {t}.meta (clave, valor) VALUES ('sal', ?)", (secrets.token_hex(16),))

    def _con(self):
        return conectar(self.base)

    def ahora(self):
        return self.reloj().astimezone(TZ)

    # ── puertas ────────────────────────────────────────────────────────────
    def asegurar_puertas(self, puertas, rotar=()):
        """Crea un código aleatorio para cada puerta que no lo tenga; `rotar` lo cambia."""
        with self._con() as con:
            for p in puertas:
                fila = con.uno("SELECT codigo FROM {t}.puertas WHERE puerta = ?", (p,))
                if fila is None:
                    con.ejecutar("INSERT INTO {t}.puertas (puerta, almacen, codigo, activa, creada) VALUES (?, ?, ?, 1, ?)",
                                 (p, p, _codigo(), _iso(self.ahora())))
                elif p in rotar:
                    con.ejecutar("UPDATE {t}.puertas SET codigo = ? WHERE puerta = ?", (_codigo(), p))
            return con.todos("SELECT puerta, almacen, codigo, activa FROM {t}.puertas ORDER BY puerta")

    # ── pantallas (la TV de cada almacén, corte 1.1) ───────────────────────
    def asegurar_pantallas(self, almacenes, rotar=()):
        """Un código por almacén para la página de la TV (distinto del QR). Devuelve la lista con códigos."""
        with self._con() as con:
            for a in almacenes:
                fila = con.uno("SELECT codigo FROM {t}.pantallas WHERE almacen = ?", (a,))
                if fila is None:
                    con.ejecutar("INSERT INTO {t}.pantallas (almacen, codigo, activa, creada) VALUES (?, ?, 1, ?)", (a, _codigo(), _iso(self.ahora())))
                elif a in rotar:
                    con.ejecutar("UPDATE {t}.pantallas SET codigo = ? WHERE almacen = ?", (_codigo(), a))
            return con.todos("SELECT almacen, codigo, activa FROM {t}.pantallas ORDER BY almacen")

    def pantalla(self, almacen, codigo):
        with self._con() as con:
            fila = con.uno("SELECT almacen, codigo FROM {t}.pantallas WHERE almacen = ? AND activa = 1", (str(almacen),))
        if fila and secrets.compare_digest(fila["codigo"], str(codigo)):
            return {"almacen": fila["almacen"]}
        return None

    def turnos_del_dia(self, almacen, fecha=None):
        """Todos los turnos del almacén ese día (hoy por omisión), para la pantalla y la recalibración."""
        fecha = fecha or self.ahora().date().isoformat()
        with self._con() as con:
            ids = [r["id"] for r in con.todos("SELECT id FROM {t}.turnos WHERE almacen = ? AND fecha = ? ORDER BY llegada, numero", (str(almacen), fecha))]
        return [self.obtener(i) for i in ids]

    def turnos_completos(self, desde=None):
        """Turnos con llegada, inicio y fin de atención y salida: la materia prima de recalibrar.py."""
        with self._con() as con:
            return con.todos("""SELECT id, almacen, fecha, numero, llegada, hora_estimada, atencion_inicio, atencion_fin, salida,
                                       proveedor_id, proveedor_nombre, fuera_de_horario, rec_lineas, rec_unidades
                                FROM {t}.turnos WHERE estado_cola = 'atendido' AND atencion_inicio IS NOT NULL
                                AND atencion_fin IS NOT NULL AND salida IS NOT NULL AND fecha >= ? ORDER BY fecha, llegada""",
                             (desde or "",))

    def puerta(self, puerta, codigo):
        """La puerta activa con ese código, o None. La comparación del código es en tiempo constante."""
        with self._con() as con:
            fila = con.uno("SELECT puerta, almacen, codigo FROM {t}.puertas WHERE puerta = ? AND activa = 1", (str(puerta),))
        if fila and secrets.compare_digest(fila["codigo"], str(codigo)):
            return {"puerta": fila["puerta"], "almacen": fila["almacen"]}
        return None

    # ── límites por IP ─────────────────────────────────────────────────────
    def huella(self, ip):
        with self._con() as con:
            sal = con.escalar("SELECT valor FROM {t}.meta WHERE clave = 'sal'")
        return hashlib.sha256((sal + "|" + str(ip)).encode()).hexdigest()[:20]

    def contar(self, huella, tipo, segundos):
        limite = self.ahora().timestamp() - segundos
        with self._con() as con:
            return int(con.escalar("SELECT COUNT(*) FROM {t}.intentos WHERE huella = ? AND tipo = ? AND ts > ?", (huella, tipo, limite)))

    @reintenta_bloqueos
    def anotar(self, huella, tipo):
        t = self.ahora().timestamp()
        with self._con() as con:
            con.ejecutar("INSERT INTO {t}.intentos (huella, tipo, ts) VALUES (?, ?, ?)", (huella, tipo, t))
            con.ejecutar("DELETE FROM {t}.intentos WHERE ts < ?", (t - 7200,))

    @reintenta_bloqueos
    def espera_para(self, huella, tipo, segundos, limite):
        """Segundos hasta que vuelva a haber cupo; 0 si hay cupo ya."""
        t = self.ahora().timestamp()
        with self._con() as con:
            filas = con.todos("SELECT ts FROM {t}.intentos WHERE huella = ? AND tipo = ? AND ts > ? ORDER BY ts", (huella, tipo, t - segundos))
        if len(filas) < limite:
            return 0
        return max(1, int(filas[len(filas) - limite]["ts"] + segundos - t) + 1)

    # ── turnos ─────────────────────────────────────────────────────────────
    @reintenta_bloqueos
    def crear_turno(self, puerta, almacen, datos, fotos, envio_id, ip_huella, extra=None):
        """
        Devuelve (turno, nuevo). Si `envio_id` ya existe, devuelve ese turno y
        nuevo=False: un reintento del celular no crea otro.
        extra (corte 1.1): proveedor_id, empresa_texto, hora_estimada, delante, fuera_de_horario.
        """
        extra = extra or {}
        momento = self.ahora()
        fecha = momento.date().isoformat()
        tid = None
        with self._con() as con, con.transaccion():
            previo = con.uno("SELECT id FROM {t}.turnos WHERE envio_id = ?", (envio_id,))
            if previo:
                tid, nuevo = previo["id"], False
            else:
                # El número del día por puerta, atómico: un MERGE con HOLDLOCK sobre la llave.
                numero = con.escalar("""SET NOCOUNT ON;
                    MERGE {t}.contadores WITH (HOLDLOCK) AS c USING (SELECT ? AS puerta, ? AS fecha) AS s
                    ON c.puerta = s.puerta AND c.fecha = s.fecha
                    WHEN MATCHED THEN UPDATE SET ultimo = c.ultimo + 1
                    WHEN NOT MATCHED THEN INSERT (puerta, fecha, ultimo) VALUES (s.puerta, s.fecha, 1)
                    OUTPUT inserted.ultimo;""", (puerta, fecha))
                tid, nuevo = str(uuid.uuid4()), True
                con.ejecutar("""INSERT INTO {t}.turnos (id, envio_id, puerta, almacen, fecha, numero, llegada, chofer,
                                placa, placa_motivo, placa_motivo_texto, factura, ip_huella, creado,
                                proveedor_id, proveedor_nombre, empresa_texto, hora_estimada, delante, fuera_de_horario, actualizado, ocs_declaradas)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                             (tid, envio_id, puerta, almacen, fecha, int(numero), _iso(momento), datos["chofer"],
                              datos["placa"], datos["placa_motivo"], datos["placa_motivo_texto"],
                              datos["factura"], ip_huella, _iso(momento),
                              str(extra.get("proveedor_id") or ""), str(extra.get("proveedor_nombre") or ""),
                              str(extra.get("empresa_texto") or ""), extra.get("hora_estimada"),
                              extra.get("delante"), 1 if extra.get("fuera_de_horario") else 0, _iso(momento), str(extra.get("ocs_declaradas") or "")[:400]))
                for i, f in enumerate(fotos, start=1):
                    con.ejecutar("""INSERT INTO {t}.fotos (id, turno_id, orden, tipo, bytes, sha256, datos) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                                 (str(uuid.uuid4()), tid, i, f["tipo"], len(f["datos"]),
                                  hashlib.sha256(f["datos"]).hexdigest(), pyodbc.Binary(f["datos"])))
        return self.obtener(tid), nuevo

    def obtener_por_envio(self, envio_id):
        with self._con() as con:
            r = con.uno("SELECT id FROM {t}.turnos WHERE envio_id = ?", (str(envio_id),))
        return self.obtener(r["id"]) if r else None

    def obtener(self, turno_id):
        with self._con() as con:
            t = con.uno("SELECT * FROM {t}.turnos WHERE id = ?", (str(turno_id),))
            if not t:
                return None
            fotos = con.todos("SELECT id, tipo, bytes, sha256 FROM {t}.fotos WHERE turno_id = ? ORDER BY orden", (t["id"],))
        return _turno(t, fotos)

    def listar(self, estado="nuevo", puerta=None, limite=20):
        """Turnos en orden de llegada. Devuelve (turnos, hay_mas)."""
        filtros, args = [], [int(limite) + 1]
        if estado in ("nuevo", "entregado"):
            filtros.append("estado = ?")
            args.append(estado)
        if puerta:
            filtros.append("puerta = ?")
            args.append(str(puerta))
        sql = "SELECT TOP (?) id FROM {t}.turnos" + (" WHERE " + " AND ".join(filtros) if filtros else "") + " ORDER BY llegada, numero"
        with self._con() as con:
            ids = [r["id"] for r in con.todos(sql, args)]
        return [self.obtener(i) for i in ids[:limite]], len(ids) > limite

    def foto(self, turno_id, foto_id):
        """(tipo, bytes, sha256) o None. None también si ya se borró por antigüedad."""
        with self._con() as con:
            f = con.uno("SELECT tipo, sha256, datos FROM {t}.fotos WHERE turno_id = ? AND id = ?", (str(turno_id), str(foto_id)))
        if not f or f["datos"] is None:
            return None
        return f["tipo"], bytes(f["datos"]), f["sha256"]

    def confirmar(self, turno_id, wms_id, fotos_pendientes=None):
        """
        'ok', 'repetido', 'conflicto' o 'no_existe', y el turno.

        `fotos_pendientes`: ids de las fotos que el WMS todavía no bajó (las baja por partes,
        15/10/2026). Mientras queden, las fotos no se retiran. Una reconfirmación con el mismo
        wms_id y la lista vacía marca el turno como completo.
        """
        pendientes = [str(x) for x in (fotos_pendientes or [])]
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            t = con.uno("SELECT estado, wms_id, fotos_completas_en FROM {t}.turnos WITH (UPDLOCK, ROWLOCK) WHERE id = ?", (str(turno_id),))
            if not t:
                return "no_existe", None
            if t["estado"] == "entregado":
                if t["wms_id"] != wms_id:
                    resultado = "conflicto"
                else:
                    if not pendientes and not t["fotos_completas_en"]:
                        con.ejecutar("UPDATE {t}.turnos SET fotos_completas_en = ? WHERE id = ?", (ahora, str(turno_id)))
                    resultado = "repetido"
            else:
                con.ejecutar("""UPDATE {t}.turnos SET estado = 'entregado', entregado_en = ?, wms_id = ?, fotos_completas_en = ? WHERE id = ?""",
                             (ahora, wms_id, None if pendientes else ahora, str(turno_id)))
                resultado = "ok"
        return resultado, self.obtener(turno_id)

    # ── la cola, los eventos del WMS y lo que nace en el servicio (corte 1.1) ──
    def cola(self, almacen, fecha=None):
        """
        Los turnos del almacén en espera o en atención ese día (hoy por omisión), tal como los
        quiere estimador.estimar(): con datetimes y la duración todavía sin calcular.
        """
        fecha = fecha or self.ahora().date().isoformat()
        with self._con() as con:
            filas = con.todos("""SELECT id, numero, estado_cola, llegada, atencion_inicio, salida, proveedor_id, proveedor_nombre,
                                        empresa_texto, hora_estimada, fuera_de_horario, atendido_por
                                 FROM {t}.turnos WHERE almacen = ? AND fecha = ? AND estado_cola IN ('espera', 'atencion')
                                 ORDER BY llegada, numero""", (str(almacen), fecha))
        return [{"id": r["id"], "numero": r["numero"], "estado": r["estado_cola"], "llegada": _dt(r["llegada"]),
                 "atencion_inicio": _dt(r["atencion_inicio"]), "salida": _dt(r["salida"]), "proveedor_id": r["proveedor_id"],
                 "proveedor_nombre": r["proveedor_nombre"], "empresa_texto": r["empresa_texto"],
                 "hora_estimada": r["hora_estimada"], "fuera_de_horario": bool(r["fuera_de_horario"]), "atendido_por": r["atendido_por"] or ""} for r in filas]

    def en_patio(self, almacen, fechas=None):
        """F7: los atendidos de hoy y ayer que todavía no tienen hora de salida (el encargado marca «Camión salió» en la mini app)."""
        hoy = self.ahora().date()
        fechas = list(fechas or [hoy.isoformat(), (hoy - timedelta(days=1)).isoformat()])
        with self._con() as con:
            ids = [r["id"] for r in con.todos("SELECT id FROM {t}.turnos WHERE almacen = ? AND fecha IN (%s) AND estado_cola = 'atendido' AND (salida IS NULL OR salida = '') ORDER BY llegada, numero"
                                              % ",".join("?" * len(fechas)), [str(almacen)] + fechas)]
        return [self.obtener(i) for i in ids]

    def en_cola(self, almacen, fechas=None):
        """Los turnos completos del almacén en espera o en atención de hoy y ayer (uno de anoche puede seguir abierto)."""
        hoy = self.ahora().date()
        fechas = list(fechas or [hoy.isoformat(), (hoy - timedelta(days=1)).isoformat()])
        with self._con() as con:
            ids = [r["id"] for r in con.todos("SELECT id FROM {t}.turnos WHERE almacen = ? AND fecha IN (%s) AND estado_cola IN ('espera', 'atencion') ORDER BY llegada, numero"
                                              % ",".join("?" * len(fechas)), [str(almacen)] + fechas)]
        return [self.obtener(i) for i in ids]

    def evento(self, turno_id, tipo, hora, usuario="", wms_id=None, origen="wms", proveedor_id=None, proveedor_nombre=None,
               lineas=None, unidades=None):
        """
        Un evento del WMS (o la salida marcada por el encargado). Idempotente por (turno, tipo, hora).
        Devuelve ('ok' | 'repetido' | 'no_existe' | 'tipo_invalido', turno).
        """
        if tipo not in TIPOS_EVENTO:
            return "tipo_invalido", None
        hora_dt = _dt(hora) or self.ahora()
        hora_iso, ahora = _iso(hora_dt), _iso(self.ahora())
        with self._con() as con, con.transaccion():
            t = con.uno("SELECT id, almacen, estado_cola, atencion_inicio, atencion_fin, salida, wms_id, atendido_por FROM {t}.turnos WITH (UPDLOCK, ROWLOCK) WHERE id = ?",
                        (str(turno_id),))
            if not t:
                return "no_existe", None
            if con.uno("SELECT 1 AS x FROM {t}.eventos WHERE turno_id = ? AND tipo = ? AND hora = ?", (t["id"], tipo, hora_iso)):
                resultado = "repetido"
            else:
                con.ejecutar("INSERT INTO {t}.eventos (turno_id, tipo, hora, usuario, wms_id, origen, recibido) VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (t["id"], tipo, hora_iso, str(usuario or ""), wms_id, origen, ahora))
                cambios = {"actualizado": ahora}
                if wms_id and not t["wms_id"]:
                    cambios["wms_id"] = wms_id            # el WMS ya tiene su fila aunque la confirmación se haya perdido
                if tipo == "llamado":
                    cambios.update(estado_cola="atencion", llamado_en=hora_iso, atencion_inicio=t["atencion_inicio"] or hora_iso)
                    if usuario:
                        cambios["atendido_por"] = str(usuario)[:20]      # corte 2: quién lo tiene (la REC la crea quien lo atiende)
                    self._anotar_apertura(con, t["almacen"], hora_iso, t["id"])
                    if proveedor_id is not None:
                        cambios["proveedor_id"] = str(proveedor_id or "")
                    if proveedor_nombre is not None:
                        cambios["proveedor_nombre"] = str(proveedor_nombre or "")
                elif tipo == "espera":
                    cambios.update(estado_cola="espera", llamado_en=None, atencion_inicio=None, atendido_por="")
                elif tipo == "atendido":
                    cambios.update(estado_cola="atendido", atencion_fin=t["atencion_fin"] or hora_iso)
                    if proveedor_id is not None:
                        cambios["proveedor_id"] = str(proveedor_id or "")
                    if proveedor_nombre is not None:
                        cambios["proveedor_nombre"] = str(proveedor_nombre or "")
                    if lineas is not None:
                        cambios["rec_lineas"] = int(lineas)
                    if unidades is not None:
                        cambios["rec_unidades"] = float(unidades)
                elif tipo in ("rechazado", "cancelado"):
                    cambios.update(estado_cola=tipo, atencion_fin=t["atencion_fin"] or hora_iso,
                                   cancelado_por=("wms" if origen in ("wms", "qr") else origen) if tipo == "cancelado" else "")
                elif tipo == "salida":
                    if not t["salida"]:
                        cambios.update(salida=hora_iso, salida_origen=origen)
                con.ejecutar("UPDATE {t}.turnos SET %s WHERE id = ?" % ", ".join(k + " = ?" for k in cambios), list(cambios.values()) + [t["id"]])
                resultado = "ok"
        return resultado, self.obtener(turno_id)

    def _anotar_apertura(self, con, almacen, hora_iso, turno_id=None):
        """El primer «Atender» de cada día y almacén (16/10/2026): la apertura real. Se queda con el más temprano."""
        fecha = str(hora_iso)[:10]
        n = con.ejecutar("UPDATE {t}.aperturas_reales SET primer_atender = ?, turno_id = ? WHERE almacen = ? AND fecha = ? AND primer_atender > ?",
                         (hora_iso, turno_id, str(almacen), fecha, hora_iso))
        if n == 0 and not con.uno("SELECT 1 AS x FROM {t}.aperturas_reales WHERE almacen = ? AND fecha = ?", (str(almacen), fecha)):
            try:
                con.ejecutar("INSERT INTO {t}.aperturas_reales (almacen, fecha, primer_atender, turno_id) VALUES (?, ?, ?, ?)",
                             (str(almacen), fecha, hora_iso, turno_id))
            except pyodbc.IntegrityError:      # otro hilo lo anotó primero: vale el más temprano
                con.ejecutar("UPDATE {t}.aperturas_reales SET primer_atender = ?, turno_id = ? WHERE almacen = ? AND fecha = ? AND primer_atender > ?",
                             (hora_iso, turno_id, str(almacen), fecha, hora_iso))

    def aperturas_reales(self, desde=None):
        """[{almacen, fecha, primer_atender}] para la recalibración."""
        with self._con() as con:
            return con.todos("SELECT almacen, fecha, primer_atender FROM {t}.aperturas_reales WHERE fecha >= ? ORDER BY almacen, fecha", (desde or "",))

    def sincronizar_cola(self, cola_wms, dueno_servicio=()):
        """
        El estado de toda la cola según el WMS: {almacen: [{servicio_id, wms_id, estado, atencion_inicio,
        atencion_fin, salida, proveedor_id, proveedor_nombre}]}. Repara lo que algún evento perdido dejó
        distinto. Devuelve cuántos turnos cambió. En los almacenes de `dueno_servicio` (atencion_en = miniapp)
        el estado lo lleva el servicio: del WMS solo se toma el wms_id.
        """
        n = 0
        ahora = _iso(self.ahora())
        dueno = {str(a) for a in dueno_servicio or ()}
        with self._con() as con:
            for _alm, lista in (cola_wms or {}).items():
                for e in lista or []:
                    sid = str(e.get("servicio_id") or "")
                    if not sid:
                        continue
                    t = con.uno("SELECT * FROM {t}.turnos WHERE id = ?", (sid,))
                    if not t:
                        continue
                    if t["almacen"] in dueno:
                        if e.get("wms_id") and not t["wms_id"]:
                            con.ejecutar("UPDATE {t}.turnos SET wms_id = ?, actualizado = ? WHERE id = ?", (str(e["wms_id"]), ahora, sid))
                            n += 1
                        continue
                    est = ESTADOS_WMS.get(str(e.get("estado") or "").strip().lower(), str(e.get("estado") or "").strip().lower())
                    # Lo que nació en el servicio manda sobre lo que el WMS todavía no aplicó: el chofer que se fue
                    # antes de que el WMS tomara el turno, o la salida por QR que el WMS aún no tiene. Se vuelve a avisar.
                    if t["estado_cola"] == "cancelado" and t["cancelado_por"] == "chofer" and est in ("espera", "atencion"):
                        self._anotar_cambio(con, sid, "me_voy", t["atencion_fin"] or ahora)
                        n += 1
                        continue
                    if t["salida"] and t["salida_origen"] == "qr" and est == "atendido" and not _dt(e.get("salida")):
                        self._anotar_cambio(con, sid, "salida", t["salida"])
                    cambios = {}
                    if est in ESTADOS_COLA and est != t["estado_cola"]:
                        cambios["estado_cola"] = est
                        if est == "cancelado" and not t["cancelado_por"]:
                            cambios["cancelado_por"] = "wms"
                        if est == "atencion" and not t["llamado_en"]:
                            # El evento «llamado» se perdió: el inicio de atención del WMS es el llamado (la TV lo necesita).
                            cambios["llamado_en"] = _iso(_dt(e.get("atencion_inicio")) or self.ahora())
                            self._anotar_apertura(con, t["almacen"], cambios["llamado_en"], t["id"])
                    for campo in ("atencion_inicio", "atencion_fin", "salida"):
                        v = _dt(e.get(campo))
                        if v and not t[campo]:
                            cambios[campo] = _iso(v)
                            if campo == "salida":
                                cambios["salida_origen"] = "wms"
                    for campo in ("proveedor_id", "proveedor_nombre"):
                        v = e.get(campo)
                        if v is not None and str(v) != (t[campo] or "") and str(v):
                            cambios[campo] = str(v)
                    if e.get("wms_id") and not t["wms_id"]:
                        cambios["wms_id"] = str(e["wms_id"])
                    if cambios:
                        cambios["actualizado"] = ahora
                        con.ejecutar("UPDATE {t}.turnos SET %s WHERE id = ?" % ", ".join(k + " = ?" for k in cambios), list(cambios.values()) + [sid])
                        n += 1
        return n

    def eventos_del_turno(self, turno_id):
        """E5: los eventos del turno (llamado, atendido, salida…), en orden, para el expediente."""
        with self._con() as con:
            return con.todos("SELECT tipo, hora, usuario, wms_id, origen, recibido FROM {t}.eventos WHERE turno_id = ? ORDER BY hora, id", (str(turno_id),))

    def _anotar_cambio(self, con, turno_id, tipo, hora):
        con.ejecutar("INSERT INTO {t}.cambios (turno_id, tipo, hora, creado) VALUES (?, ?, ?, ?)", (turno_id, tipo, hora, _iso(self.ahora())))

    def cambios_desde(self, cursor, limite=200):
        """Lo que nació en el servicio después de `cursor` (la salida por QR, «me voy»): el WMS lo aplica."""
        with self._con() as con:
            filas = con.todos("""SELECT TOP (?) c.seq, c.turno_id, c.tipo, c.hora, t.wms_id, t.almacen, t.numero, t.fecha
                                 FROM {t}.cambios c JOIN {t}.turnos t ON t.id = c.turno_id WHERE c.seq > ? ORDER BY c.seq""",
                              (int(limite), int(cursor or 0)))
            ultimo = con.escalar("SELECT COALESCE(MAX(seq), 0) FROM {t}.cambios")
        return filas, int(ultimo)

    def me_voy(self, turno_id):
        """El chofer se va sin ser atendido: solo en espera. ('ok' | 'estado_no_permite' | 'no_existe', turno)."""
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            t = con.uno("SELECT id, estado_cola FROM {t}.turnos WITH (UPDLOCK, ROWLOCK) WHERE id = ?", (str(turno_id),))
            if not t:
                return "no_existe", None
            if t["estado_cola"] != "espera":
                resultado = "estado_no_permite"
            else:
                con.ejecutar("UPDATE {t}.turnos SET estado_cola = 'cancelado', cancelado_por = 'chofer', atencion_fin = ?, actualizado = ? WHERE id = ?",
                             (ahora, ahora, t["id"]))
                self._anotar_cambio(con, t["id"], "me_voy", ahora)
                resultado = "ok"
        return resultado, self.obtener(turno_id)

    def salida_qr(self, turno_id, origen="qr"):
        """La salida que registra el chofer al volver a escanear (origen qr) o el encargado desde la mini app (F7, origen miniapp): solo con el turno atendido y sin salida."""
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            t = con.uno("SELECT id, estado_cola, salida FROM {t}.turnos WITH (UPDLOCK, ROWLOCK) WHERE id = ?", (str(turno_id),))
            if not t:
                return "no_existe", None
            if t["salida"]:
                resultado = "repetido"
            elif t["estado_cola"] != "atendido":
                resultado = "estado_no_permite"
            else:
                con.ejecutar("UPDATE {t}.turnos SET salida = ?, salida_origen = ?, actualizado = ? WHERE id = ?", (ahora, str(origen or "qr")[:12], ahora, t["id"]))
                self._anotar_cambio(con, t["id"], "salida", ahora)
                resultado = "ok"
        return resultado, self.obtener(turno_id)

    @reintenta_bloqueos
    def registrar_intento(self, puerta, almacen, hora_estimada, empresa_texto, proveedor_id, motivo, turno_id=None):
        """Un intento fuera de horario (con turno, por D13, o sin él con el interruptor): para medir."""
        with self._con() as con:
            con.ejecutar("""INSERT INTO {t}.intentos_turno (id, puerta, almacen, momento, hora_estimada, empresa_texto, proveedor_id, motivo, turno_id)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (str(uuid.uuid4()), str(puerta), str(almacen), _iso(self.ahora()), hora_estimada,
                          str(empresa_texto or ""), str(proveedor_id or ""), str(motivo), turno_id))

    def intentos(self, desde=None):
        with self._con() as con:
            return con.todos("SELECT * FROM {t}.intentos_turno WHERE momento >= ? ORDER BY momento, id", (desde or "",))

    # ── proveedores con OC abierta, que manda el WMS ───────────────────────
    def guardar_proveedores(self, almacen, lista, generado=None):
        """Reemplaza la lista del almacén. Cada elemento: {id, nombre, ocs, lineas, unidades, esperadas?}."""
        generado = generado or _iso(self.ahora())
        filas = {}
        for p in lista or []:
            pid, nombre = str(p.get("id") or "").strip(), re.sub(r"\s+", " ", str(p.get("nombre") or "")).strip()
            if not pid or not nombre:
                continue
            filas[pid] = (str(almacen), pid, nombre, normalizar_busqueda(nombre), int(p.get("ocs") or 0), int(p.get("lineas") or 0),
                          float(p.get("unidades") or 0), json.dumps(p.get("esperadas"), ensure_ascii=False) if p.get("esperadas") else None, generado)
        with self._con() as con, con.transaccion():
            con.ejecutar("DELETE FROM {t}.proveedores_almacen WHERE almacen = ?", (str(almacen),))
            con.muchos("""INSERT INTO {t}.proveedores_almacen (almacen, proveedor_id, nombre, nombre_busca, ocs, lineas, unidades, esperadas, generado)
                          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", list(filas.values()))
        return len(filas)

    def buscar_empresas(self, almacen, q, limite=8):
        """Hasta `limite` proveedores del almacén cuyo nombre contiene `q` (3 letras o más). Nunca la lista entera."""
        qn = normalizar_busqueda(q)
        if len(qn) < 3:
            return []
        with self._con() as con:
            filas = con.todos("""SELECT TOP (?) proveedor_id, nombre FROM {t}.proveedores_almacen WHERE almacen = ? AND nombre_busca LIKE ?
                                 ORDER BY CASE WHEN nombre_busca LIKE ? THEN 0 ELSE 1 END, nombre_busca""",
                              (int(limite), str(almacen), "%" + qn + "%", qn + "%"))
        return [{"id": r["proveedor_id"], "nombre": r["nombre"]} for r in filas]

    def proveedor(self, almacen, proveedor_id):
        with self._con() as con:
            d = con.uno("SELECT * FROM {t}.proveedores_almacen WHERE almacen = ? AND proveedor_id = ?", (str(almacen), str(proveedor_id or "")))
        if not d:
            return None
        d["esperadas"] = json.loads(d["esperadas"]) if d.get("esperadas") else None
        return d

    def proveedores(self, almacen):
        with self._con() as con:
            return con.todos("SELECT * FROM {t}.proveedores_almacen WHERE almacen = ? ORDER BY nombre", (str(almacen),))

    def limpiar_fotos(self, retener_dias):
        """
        Borra los bytes de las fotos de los turnos cuyas fotos el WMS tiene completas desde hace
        más de `retener_dias`. Un turno con fotos pendientes conserva las suyas. Devuelve cuántas.
        """
        corte = _iso(self.ahora() - timedelta(days=retener_dias))
        with self._con() as con:
            return con.ejecutar("""UPDATE f SET datos = NULL FROM {t}.fotos f JOIN {t}.turnos t ON t.id = f.turno_id
                                   WHERE f.datos IS NOT NULL AND t.estado = 'entregado'
                                   AND t.fotos_completas_en IS NOT NULL AND t.fotos_completas_en < ?""", (corte,))

    def tamanos(self):
        """Filas y MB por tabla (para medir las fotos; ajuste 4 del visto bueno del corte 2)."""
        from base_sql import tamanos
        return tamanos(self.base)

    # ── meta y avisos operativos (respaldo) ────────────────────────────────
    def meta_leer(self, clave):
        with self._con() as con:
            return con.escalar("SELECT valor FROM {t}.meta WHERE clave = ?", (clave,))

    def guardar_agenda(self, fecha, almacen, filas, calculado_en):
        """
        Etapa 6 (F0): los camiones esperados para `fecha` en el almacén (citas.manana) a turnos.agenda, para aud.agenda. Reemplaza lo
        de ese día y almacén. filas: [{proveedor, origen, hora, franja, orden}]. Devuelve cuántas escribió.
        """
        with self._con() as con, con.transaccion():
            con.ejecutar("DELETE FROM {t}.agenda WHERE fecha = ? AND almacen = ?", (fecha.isoformat(), str(almacen)))
            for f in filas or []:
                con.ejecutar("""INSERT INTO {t}.agenda (fecha, almacen, proveedor, origen, hora, franja, orden, calculado_en)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                             (fecha.isoformat(), str(almacen), str(f.get("proveedor") or "")[:160], str(f.get("origen") or "")[:20],
                              (str(f["hora"])[:5] if f.get("hora") else None), (str(f["franja"])[:20] if f.get("franja") else None),
                              (str(f["orden"])[:30] if f.get("orden") else None), _iso(calculado_en)))
        return len(filas or [])

    def agenda_de(self, fecha, almacen=None):
        with self._con() as con:
            if almacen is None:
                return con.todos("SELECT * FROM {t}.agenda WHERE fecha = ? ORDER BY almacen, agenda_id", (fecha.isoformat(),))
            return con.todos("SELECT * FROM {t}.agenda WHERE fecha = ? AND almacen = ? ORDER BY agenda_id", (fecha.isoformat(), str(almacen)))

    def meta_poner(self, clave, valor):
        with self._con() as con:
            if con.ejecutar("UPDATE {t}.meta SET valor = ? WHERE clave = ?", (str(valor or ""), clave)) == 0:
                con.ejecutar("INSERT INTO {t}.meta (clave, valor) VALUES (?, ?)", (clave, str(valor or "")))

    def marcar_antes_del_piloto(self, inicio, por="sistema"):
        """
        022 (10/11/2026): turnos, viajes y RECs creados antes de `inicio` (datetime con zona) quedan es_prueba = 1, motivo
        «antes del piloto». Nunca desmarca, y no toca lo que el Admin decidió desde la ficha (024: prueba_manual = 1).
        Devuelve {turnos, viajes, recs}; si marcó algo, una línea en la bitácora (entidad piloto).
        """
        ahora, ini = _iso(self.ahora()), _iso(inicio)
        n = {}
        with self._con() as con, con.transaccion():
            n["turnos"] = con.ejecutar("""UPDATE {t}.turnos SET es_prueba = 1, prueba_motivo = N'antes del piloto', prueba_por = ?, prueba_en = ?
                                          WHERE es_prueba = 0 AND prueba_manual = 0 AND TRY_CAST(creado AS datetimeoffset(0)) < ?""", (por, ahora, ini))
            n["viajes"] = con.ejecutar("""UPDATE {t}.viaje SET es_prueba = 1, prueba_motivo = N'antes del piloto', prueba_por = ?, prueba_en = ?
                                          WHERE es_prueba = 0 AND prueba_manual = 0 AND avisado_en < ?""", (por, ahora, ini))
            n["recs"] = con.ejecutar("""UPDATE {r}.recepcion SET es_prueba = 1, prueba_motivo = N'antes del piloto', prueba_por = ?, prueba_en = ?
                                        WHERE es_prueba = 0 AND prueba_manual = 0 AND creada_en < ?""", (por, ahora, ini))
            if any(n.values()):
                con.ejecutar("""INSERT INTO {b}.movimiento (ts, entidad, entidad_id, accion, de_estado, a_estado, actor_id, actor_origen, datos)
                                VALUES (?, 'piloto', ?, 'antes_del_piloto', NULL, NULL, ?, 'sistema', ?)""",
                             (ahora, ini[:10], por, json.dumps(dict(n, inicio=ini))))
        return n

    def avisos_operativos(self):
        """Lo que el servicio tiene que decir en la cola del WMS además de los parámetros: hoy, el respaldo fallido."""
        from respaldo import aviso_de, estado
        a = aviso_de(estado(self.base))
        return [a] if a else []


    # ── corte 3, C2: la OC con QR y los viajes («voy de camino») ─────────────
    def proveedor_de_orden(self, almacen, orden):
        """El proveedor del almacén cuya lista de esperadas trae esa OC (lo que mandó el WMS), con las esperadas ya leídas."""
        for d in self.proveedores(almacen):
            if not d.get("esperadas"):
                continue
            try:
                esperadas = json.loads(d["esperadas"])
            except ValueError:
                continue
            if any(str(e.get("orden")) == str(orden) for e in esperadas):
                d["esperadas"] = esperadas
                return d
        return None

    # ── corte 3, C2 (29/10): el servicio guarda solo la huella SHA-256 del código del QR de la OC ──
    @staticmethod
    def huella_codigo(codigo):
        return hashlib.sha256(str(codigo or "").encode("utf-8")).hexdigest()

    def oc_enlace_asegurar(self, orden, almacen, proveedor_id="", por="", marcar_impreso=True):
        """
        El enlace de esa OC y almacén. Devuelve (fila, codigo): el código en claro solo cuando nace aquí (viaja al WMS una
        sola vez, como copia oc.enlace, y el WMS lo conserva en WMS_OC_Enlaces); si ya existía, codigo es None. Si
        `marcar_impreso`, anota cuándo y quién lo pidió para imprimir.
        """
        from viajes import codigo_nuevo
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            e = con.uno("SELECT * FROM {t}.oc_enlace WHERE orden_id = ? AND almacen = ?", (str(orden), str(almacen)))
            if e and not e.get("anulado_en"):
                if marcar_impreso:
                    con.ejecutar("UPDATE {t}.oc_enlace SET impreso_en = ?, impreso_por = ?, proveedor_id = CASE WHEN proveedor_id = '' THEN ? ELSE proveedor_id END WHERE orden_id = ? AND almacen = ?",
                                 (ahora, str(por or "")[:40], str(proveedor_id or ""), str(orden), str(almacen)))
                return con.uno("SELECT * FROM {t}.oc_enlace WHERE orden_id = ? AND almacen = ?", (str(orden), str(almacen))), None
            if e:
                con.ejecutar("DELETE FROM {t}.oc_enlace WHERE orden_id = ? AND almacen = ?", (str(orden), str(almacen)))
            codigo = codigo_nuevo()
            con.ejecutar("INSERT INTO {t}.oc_enlace (orden_id, almacen, proveedor_id, codigo_hash, creado_en, impreso_en, impreso_por) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (str(orden), str(almacen), str(proveedor_id or ""), self.huella_codigo(codigo), ahora, ahora if marcar_impreso else None, str(por or "")[:40] if marcar_impreso else ""))
            return con.uno("SELECT * FROM {t}.oc_enlace WHERE orden_id = ? AND almacen = ?", (str(orden), str(almacen))), codigo

    def oc_enlace_revocar(self, orden, almacen, por=""):
        """El código se filtró: nace otro para la misma OC y el viejo deja de abrir al instante. Devuelve (fila, codigo) o (None, None)."""
        from viajes import codigo_nuevo
        ahora = _iso(self.ahora())
        with self._con() as con, con.transaccion():
            e = con.uno("SELECT * FROM {t}.oc_enlace WHERE orden_id = ? AND almacen = ?", (str(orden), str(almacen)))
            if not e:
                return None, None
            codigo = codigo_nuevo()
            con.ejecutar("""UPDATE {t}.oc_enlace SET codigo_hash = ?, creado_en = ?, impreso_en = NULL, impreso_por = '', anulado_en = NULL,
                            revocado_en = ?, revocado_por = ?, revocaciones = revocaciones + 1 WHERE orden_id = ? AND almacen = ?""",
                         (self.huella_codigo(codigo), ahora, ahora, str(por or "")[:40], str(orden), str(almacen)))
            return con.uno("SELECT * FROM {t}.oc_enlace WHERE orden_id = ? AND almacen = ?", (str(orden), str(almacen))), codigo

    def oc_enlace_por(self, orden, codigo):
        """La fila del enlace de esa OC cuyo código coincide (la huella se compara con hmac.compare_digest); None si no hay o está anulado."""
        if not orden or not codigo or len(str(codigo)) > 40:
            return None
        h = self.huella_codigo(codigo)
        with self._con() as con:
            filas = con.todos("SELECT * FROM {t}.oc_enlace WHERE orden_id = ? AND anulado_en IS NULL", (str(orden),))
        for e in filas:
            if hmac.compare_digest(str(e.get("codigo_hash") or ""), h):
                return e
        return None

    def oc_enlaces_vigentes(self):
        """{almacén: {orden: {creado_en, impreso_en, revocaciones}}} de los enlaces no anulados (sin códigos: solo el WMS los conserva)."""
        out = {}
        with self._con() as con:
            for e in con.todos("SELECT orden_id, almacen, creado_en, impreso_en, revocaciones FROM {t}.oc_enlace WHERE anulado_en IS NULL ORDER BY almacen, orden_id"):
                out.setdefault(e["almacen"], {})[e["orden_id"]] = {"creado_en": e.get("creado_en"), "impreso_en": e.get("impreso_en"), "revocaciones": int(e.get("revocaciones") or 0)}
        return out

    def _viaje_con_ocs(self, con, v):
        if not v:
            return None
        v["ocs"] = con.todos("SELECT * FROM {t}.viaje_oc WHERE viaje_id = ? ORDER BY orden_id", (v["viaje_id"],))
        for o in v["ocs"]:
            try:
                o["productos"] = json.loads(o["productos"]) if o.get("productos") else []
            except ValueError:
                o["productos"] = []
        return v

    def viaje(self, viaje_id):
        with self._con() as con:
            return self._viaje_con_ocs(con, con.uno("SELECT * FROM {t}.viaje WHERE viaje_id = ?", (str(viaje_id),)))

    def viaje_abierto(self, almacen, proveedor_id, fecha):
        """El viaje en camino más viejo de ese proveedor y almacén ese día."""
        with self._con() as con:
            v = con.uno("SELECT TOP 1 * FROM {t}.viaje WHERE almacen = ? AND proveedor_id = ? AND fecha = ? AND estado = 'en_camino' ORDER BY avisado_en",
                        (str(almacen), str(proveedor_id or ""), str(fecha)))
            return self._viaje_con_ocs(con, v)

    def viajes_abiertos(self, almacen, proveedor_id, fecha):
        """C9 (29/10): todos los viajes en camino de ese proveedor y almacén ese día, el más viejo primero."""
        with self._con() as con:
            filas = con.todos("SELECT * FROM {t}.viaje WHERE almacen = ? AND proveedor_id = ? AND fecha = ? AND estado = 'en_camino' ORDER BY avisado_en",
                              (str(almacen), str(proveedor_id or ""), str(fecha)))
            return [self._viaje_con_ocs(con, v) for v in filas]

    def viaje_abierto_con_oc(self, almacen, orden, fecha):
        """C9: el viaje en camino de ese día que trae esa OC (la página del chofer muestra solo el suyo, no el de otro camión del proveedor)."""
        with self._con() as con:
            v = con.uno("""SELECT TOP 1 v.* FROM {t}.viaje v JOIN {t}.viaje_oc o ON o.viaje_id = v.viaje_id
                           WHERE v.almacen = ? AND v.fecha = ? AND v.estado = 'en_camino' AND o.orden_id = ? ORDER BY v.avisado_en""",
                        (str(almacen), str(fecha), str(orden)))
            return self._viaje_con_ocs(con, v)

    def viaje_del_turno(self, turno_id):
        with self._con() as con:
            return self._viaje_con_ocs(con, con.uno("SELECT * FROM {t}.viaje WHERE turno_id = ?", (str(turno_id),)))

    def viajes_del_dia(self, almacen, fecha):
        with self._con() as con:
            filas = con.todos("SELECT * FROM {t}.viaje WHERE almacen = ? AND fecha = ? ORDER BY avisado_en", (str(almacen), str(fecha)))
            return [self._viaje_con_ocs(con, v) for v in filas]

    def viajes_en_camino(self):
        with self._con() as con:
            filas = con.todos("SELECT * FROM {t}.viaje WHERE estado = 'en_camino' ORDER BY avisado_en")
            return [self._viaje_con_ocs(con, v) for v in filas]

    def viajes_llegados(self, desde):
        with self._con() as con:
            return con.todos("SELECT * FROM {t}.viaje WHERE estado = 'llego' AND avisado_en >= ? ORDER BY avisado_en", (_iso(desde),))

    def viaje_crear(self, v, ordenes, productos=None):
        productos = productos or {}
        with self._con() as con, con.transaccion():
            con.ejecutar("""INSERT INTO {t}.viaje (viaje_id, almacen, proveedor_id, proveedor_nombre, fecha, avisado_en, distancia_km, llegada_estimada,
                            estimacion_fuente, estado, huella, codigo_origen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (v["viaje_id"], str(v["almacen"]), str(v.get("proveedor_id") or ""), str(v.get("proveedor_nombre") or "")[:160], v["fecha"],
                          _iso(v["avisado_en"]), v.get("distancia_km"), _iso(v["llegada_estimada"]) if v.get("llegada_estimada") else None,
                          v.get("estimacion_fuente") or "ninguna", v.get("estado") or "en_camino", str(v.get("huella") or "")[:40], str(v.get("codigo_origen") or "")[:16]))
            for o in ordenes:
                pr = productos.get(str(o)) or {}
                con.ejecutar("INSERT INTO {t}.viaje_oc (viaje_id, orden_id, marcada_por_chofer, productos) VALUES (?, ?, 1, ?)",
                             (v["viaje_id"], str(o), json.dumps({"productos": pr.get("productos") or [], "mas": pr.get("mas") or 0}, ensure_ascii=False)))
        return self.viaje(v["viaje_id"])

    def viaje_agregar_ocs(self, viaje_id, ordenes, productos=None, llegada=None, distancia=None, fuente=None):
        """Un segundo aviso del mismo camión: suma las OC que falten y, si el viaje no tenía hora estimada, toma la nueva."""
        productos = productos or {}
        with self._con() as con, con.transaccion():
            ya = {o["orden_id"] for o in con.todos("SELECT orden_id FROM {t}.viaje_oc WHERE viaje_id = ?", (str(viaje_id),))}
            for o in ordenes:
                if str(o) in ya:
                    continue
                pr = productos.get(str(o)) or {}
                con.ejecutar("INSERT INTO {t}.viaje_oc (viaje_id, orden_id, marcada_por_chofer, productos) VALUES (?, ?, 1, ?)",
                             (str(viaje_id), str(o), json.dumps({"productos": pr.get("productos") or [], "mas": pr.get("mas") or 0}, ensure_ascii=False)))
            if llegada:
                con.ejecutar("UPDATE {t}.viaje SET llegada_estimada = ?, distancia_km = ?, estimacion_fuente = ? WHERE viaje_id = ? AND (llegada_estimada IS NULL OR estimacion_fuente = 'manual')",
                             (_iso(llegada), distancia, fuente or "ninguna", str(viaje_id)))
        return self.viaje(viaje_id)

    def viaje_mover(self, viaje_id, estado, turno_id=None, cancelado_por="", ligado_por=None):
        ahora = _iso(self.ahora())
        columna = {"llego": "llego_en", "vencido": "vencido_en", "cancelado": "cancelado_en"}.get(estado)
        with self._con() as con, con.transaccion():
            if columna:
                con.ejecutar("UPDATE {t}.viaje SET estado = ?, %s = ?, turno_id = COALESCE(?, turno_id), cancelado_por = ?, ligado_por = COALESCE(?, ligado_por) WHERE viaje_id = ?" % columna,
                             (estado, ahora, turno_id, str(cancelado_por or "")[:20], (str(ligado_por)[:40] if ligado_por is not None else None), str(viaje_id)))
            else:
                con.ejecutar("UPDATE {t}.viaje SET estado = ? WHERE viaje_id = ?", (estado, str(viaje_id)))
        return self.viaje(viaje_id)

    def viaje_desligar(self, viaje_id):
        """C9 (29/10): el encargado corrigió el viaje del turno: este vuelve a «en camino», sin turno, y otro camión puede cumplirlo."""
        with self._con() as con, con.transaccion():
            con.ejecutar("UPDATE {t}.viaje SET estado = 'en_camino', turno_id = NULL, llego_en = NULL, ligado_por = '' WHERE viaje_id = ? AND estado = 'llego'", (str(viaje_id),))
        return self.viaje(viaje_id)

    def turno_poner_viaje(self, turno_id, viaje_id):
        with self._con() as con:
            con.ejecutar("UPDATE {t}.turnos SET viaje_id = ? WHERE id = ?", (str(viaje_id) if viaje_id else None, str(turno_id)))


def _codigo():
    """10 caracteres sin ambigüedades (sin 0/O ni 1/l/I), para que no se adivine ni se lea mal."""
    letras = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(letras) for _ in range(10))


def _turno(t, fotos):
    return {
        "id": t["id"], "puerta": t["puerta"], "almacen": t["almacen"], "numero": t["numero"],
        "fecha": t["fecha"], "llegada": t["llegada"], "chofer": t["chofer"], "placa": t["placa"],
        "placa_motivo": t["placa_motivo"], "placa_motivo_texto": t["placa_motivo_texto"],
        "factura": t["factura"],
        "fotos": [{"id": f["id"], "tipo": f["tipo"], "bytes": f["bytes"], "sha256": f["sha256"],
                   "nombre": "turno-%s-%s-%d.%s" % (t["puerta"], t["fecha"], i, EXT.get(f["tipo"], "img"))}
                  for i, f in enumerate(fotos, start=1)],
        "estado": t["estado"], "entregado_en": t["entregado_en"], "wms_id": t["wms_id"],
        "fotos_completas_en": t["fotos_completas_en"],
        # Corte 1.1
        "proveedor_id": t["proveedor_id"], "proveedor_nombre": t["proveedor_nombre"], "empresa_texto": t["empresa_texto"],
        "estado_cola": t["estado_cola"],
        "estimacion": {"hora": t["hora_estimada"], "delante": t["delante"], "fuera_de_horario": bool(t["fuera_de_horario"])},
        "llamado_en": t["llamado_en"], "atencion_inicio": t["atencion_inicio"], "atencion_fin": t["atencion_fin"],
        "salida": t["salida"], "salida_origen": t["salida_origen"], "cancelado_por": t["cancelado_por"],
        "rec_lineas": t["rec_lineas"], "rec_unidades": t["rec_unidades"],
        # Corte 2
        "atendido_por": t.get("atendido_por") or "",
        # Corte 3: el viaje («voy de camino») que este turno cumplió
        "viaje_id": t.get("viaje_id"),
        # Corte 3, C9 (29/10): las OC que el chofer dijo traer en la puerta ('ninguna' si dijo que no trae las avisadas)
        "ocs_declaradas": [o for o in str(t.get("ocs_declaradas") or "").split(",") if o and o != "ninguna"],
        "sin_oc_declarada": str(t.get("ocs_declaradas") or "") == "ninguna",
    }
