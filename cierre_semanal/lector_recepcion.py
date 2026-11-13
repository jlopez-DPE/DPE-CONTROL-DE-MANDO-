# -*- coding: utf-8 -*-
"""
lector_recepcion.py - La conexion del cierre a la base Recepcion del servicio de
recepcion (etapa 6, F1). Solo lectura y solo las vistas aud.

POR QUE NO SE USA base.py

    base.py escribe, en AuditoriaCierre. Este modulo es lo contrario: lee de una
    base que es de otro (el servicio de turnos/) y no debe poder escribir en ella
    ni por error.

EL SEGURO, EN CAPAS

    0. Se niega a conectar si el servidor es el del ERP (como base.py).
    1. La cadena abre con ApplicationIntent=ReadOnly y readonly=True. Es la
       intencion declarada; en una instancia sin replicas SQL Server no la hace
       cumplir por si sola, y por eso hay mas capas.
    2. leer() solo deja pasar un SELECT sobre las vistas del esquema de lectura
       (aud): un INSERT, UPDATE, DELETE, MERGE, EXEC, un SELECT INTO, otro
       esquema o una base de tres partes se niegan ANTES de llegar al servidor
       y quedan anotados (la funcion `anotar`; el cierre los deja en
       ctl.escritura_negada y la R00 de recepcion los reporta).
    3. En el servidor, la sesion toma la identidad del usuario de lectura
       (aud_lector, que solo tiene SELECT sobre aud) con EXECUTE AS USER ... WITH
       COOKIE: aunque algo saltara la capa 2 con el cursor crudo, el servidor
       niega todo lo demas. Mientras la instancia siga en modo solo Windows se
       entra con la sesion de Windows y se toma esa identidad; con
       RECEPCION_USER=aud_lector en el .env (modo mixto) se entra directo como el.
    4. La conexion nunca confirma: autocommit apagado y ROLLBACK al cerrar.

CREDENCIALES (.env de la raiz)

    RECEPCION_SERVER=localhost\\SQLEXPRESS     (por defecto, la de AUDIT_SERVER)
    RECEPCION_DATABASE=Recepcion
    RECEPCION_USER=                            (vacio = sesion de Windows + EXECUTE AS)
    RECEPCION_PASSWORD=

LAS FECHAS

    Recepcion guarda datetimeoffset (-04:00) y, en los turnos, texto ISO con su
    zona. El cierre guarda hora local sin zona (Santo Domingo no cambia de hora:
    -04:00 todo el anio). a_local() convierte el instante, no recorta la zona:
    una hora que llegara en otra zona (UTC, por ejemplo) cae en su dia local.
"""
import datetime as dt
import os
import re
import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402

TZ_LOCAL = dt.timezone(dt.timedelta(hours=-4), "-04:00")
SERVIDOR = os.getenv("RECEPCION_SERVER", B.SERVIDOR)
BASE = os.getenv("RECEPCION_DATABASE", "Recepcion")
USUARIO = os.getenv("RECEPCION_USER", "")
CLAVE = os.getenv("RECEPCION_PASSWORD", "")
ESQUEMA = "aud"
USUARIO_LECTURA = "aud_lector"
SQL_DATETIMEOFFSET = -155

_PROHIBIDO = re.compile(
    r"\b(insert|update|delete|drop|truncate|alter|create|merge|exec|execute|grant|deny|revoke|revert|into|bulk|"
    r"openrowset|opendatasource|openquery|openxml|backup|restore|dbcc|kill|shutdown|waitfor|setuser|reconfigure|use)\b", re.IGNORECASE)
_OBJETO = re.compile(r"\b(?:FROM|JOIN|APPLY)\s+((?:\[[^\]]+\]|[A-Za-z_][\w$#]*)(?:\s*\.\s*(?:\[[^\]]+\]|[A-Za-z_][\w$#]*))*)", re.IGNORECASE)
_TRES_PARTES = re.compile(r"(?:\[[^\]]+\]|\b[A-Za-z_]\w*)\s*\.\s*(?:\[[^\]]*\]|[A-Za-z_]\w*)?\s*\.\s*(?:\[[^\]]+\]|[A-Za-z_]\w*)")


class EscrituraNegada(PermissionError):
    """El seguro se nego: la sentencia no era un SELECT sobre las vistas de lectura."""


# ── las fechas ──────────────────────────────────────────────────────────────
def a_local(v):
    """
    Un instante de Recepcion a hora local sin zona (datetime2(0) del cierre). datetime con zona -> se convierte a -04:00;
    sin zona -> se deja; texto ISO (con T o espacio, con zona, Z o sin ella) -> igual; 'YYYY-MM-DD' -> date. None y '' -> None.
    """
    if v is None or v == "":
        return None
    if isinstance(v, dt.datetime):
        if v.tzinfo is not None:
            v = v.astimezone(TZ_LOCAL).replace(tzinfo=None)
        return v.replace(microsecond=0)
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return dt.date.fromisoformat(s)
    s = s.replace("Z", "+00:00")
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2})?)(\.\d+)?\s*([+-]\d{2}:?\d{2})?", s)
    if not m:
        raise ValueError("fecha de Recepcion que no se entiende: %r" % s[:40])
    zona = m.group(4)
    if zona and ":" not in zona:
        zona = zona[:3] + ":" + zona[3:]
    return a_local(dt.datetime.fromisoformat("%sT%s%s" % (m.group(1), m.group(2), zona or "")))


def _datetimeoffset(raw):
    """El convertidor de pyodbc para datetimeoffset (tipo ODBC -155): el struct del driver a datetime con su zona."""
    if raw is None:
        return None
    anio, mes, dia, hora, minuto, seg, nanos, tz_h, tz_m = struct.unpack("<6hI2h", raw)
    zona = dt.timezone(dt.timedelta(hours=tz_h, minutes=tz_m))
    return dt.datetime(anio, mes, dia, hora, minuto, seg, nanos // 1000, tzinfo=zona)


# ── el seguro ───────────────────────────────────────────────────────────────
def objecion(sql, esquema=ESQUEMA):
    """Por que el seguro niega esta sentencia, o None si es un SELECT sobre vistas de `esquema`. Funcion pura."""
    s = (sql or "").strip()
    if not s.upper().startswith("SELECT"):
        return "no es un SELECT"
    if ";" in s or "--" in s or "/*" in s:
        return "lleva ';' o comentarios"
    m = _PROHIBIDO.search(re.sub(r"'[^']*'", "''", s))
    if m:
        return "lleva %s" % m.group(1).upper()
    if _TRES_PARTES.search(re.sub(r"'[^']*'", "''", s)):
        return "nombra otra base (nombre de tres partes)"
    for obj in _OBJETO.findall(s):
        partes = [p.strip().strip("[]") for p in obj.split(".")]
        if len(partes) != 2 or partes[0].lower() != esquema.lower():
            return "lee %s, fuera de las vistas %s" % (obj, esquema)
    return None


def _es_el_erp(servidor):
    return B._es_el_erp(servidor)


class LectorRecepcion:
    """
    with LectorRecepcion(anotar=fn) as lec:
        filas = lec.leer("SELECT ... FROM aud.recepciones WHERE creada_en >= ?", [desde])   -> [dict]

    anotar(sentencia, motivo) se llama con cada sentencia negada. Los bancos le pasan otra base, otro esquema y otro usuario.
    """

    def __init__(self, servidor=None, base=None, usuario=None, clave=None, esquema=ESQUEMA, usuario_lectura=USUARIO_LECTURA,
                 anotar=None, tope=60):
        self.servidor = servidor or SERVIDOR
        self.base = base or BASE
        self.usuario = USUARIO if usuario is None else usuario
        self.clave = CLAVE if clave is None else clave
        self.esquema = esquema
        self.usuario_lectura = usuario_lectura
        self.anotar = anotar
        self.tope = tope
        self._con = None
        self._galleta = None
        if _es_el_erp(self.servidor):
            raise RuntimeError("RECEPCION_SERVER apunta al servidor del ERP (%s): la base Recepcion vive en esta PC. Corrige el .env." % self.servidor)

    def cadena(self, con_clave=True):
        partes = ["DRIVER={%s}" % B.DRIVER, "SERVER=%s" % self.servidor, "DATABASE=%s" % self.base, "ApplicationIntent=ReadOnly",
                  "TrustServerCertificate=yes", "Connection Timeout=10"]
        if self.usuario:
            partes += ["UID=%s" % self.usuario, "PWD=%s" % (self.clave if con_clave else "***")]
        else:
            partes += ["Trusted_Connection=yes"]
        return ";".join(partes)

    def __enter__(self):
        import pyodbc
        self._con = pyodbc.connect(self.cadena(), autocommit=False, readonly=True)
        self._con.timeout = int(self.tope)
        self._con.add_output_converter(SQL_DATETIMEOFFSET, _datetimeoffset)
        cur = self._con.cursor()
        if not self.usuario or self.usuario.lower() != self.usuario_lectura.lower():
            # Sin parametros: con ? el driver lo manda por sp_executesql y la identidad se revierte al salir de esa llamada.
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", self.usuario_lectura or ""):
                raise ValueError("usuario de lectura invalido: %r" % self.usuario_lectura)
            try:
                cur.execute("SET NOCOUNT ON; DECLARE @g varbinary(8000); EXECUTE AS USER = '%s' WITH COOKIE INTO @g; SELECT @g" % self.usuario_lectura)
                self._galleta = cur.fetchone()[0]
            except Exception as e:      # noqa: BLE001
                self.__exit__(None, None, None)
                raise RuntimeError("no se pudo tomar la identidad de %s en %s (sin ella no se lee: corra turnos\\preparar_base.py): %s"
                                   % (self.usuario_lectura, self.base, str(e)[:200]))
        quien = cur.execute("SELECT USER_NAME()").fetchone()[0]
        if str(quien).lower() != self.usuario_lectura.lower():
            self.__exit__(None, None, None)
            raise RuntimeError("la sesion de lectura quedo como %s y no como %s: no se lee" % (quien, self.usuario_lectura))
        self.identidad = quien
        return self

    def __exit__(self, *_):
        if self._con is None:
            return
        try:
            self._con.rollback()
            if self._galleta is not None:
                self._con.cursor().execute("REVERT WITH COOKIE = 0x%s" % bytes(self._galleta).hex())
                self._con.rollback()
        except Exception:       # noqa: BLE001
            pass
        finally:
            self._con.close()
            self._con = None
            self._galleta = None

    def _negar(self, sql, motivo):
        if self.anotar:
            try:
                self.anotar(sql, motivo)
            except Exception as e:      # noqa: BLE001
                print("  no se pudo anotar la sentencia negada: %s" % str(e)[:160], file=sys.stderr)
        else:
            print("  SEGURO: negada (%s): %s" % (motivo, " ".join(str(sql).split())[:160]), file=sys.stderr)
        raise EscrituraNegada("el seguro de Recepcion negó la sentencia (%s)" % motivo)

    def leer(self, sql, params=None):
        """Un SELECT sobre las vistas de lectura: [dict]. Cualquier otra cosa se niega y se anota."""
        motivo = objecion(sql, self.esquema)
        if motivo:
            self._negar(sql, motivo)
        if self._con is None:
            raise RuntimeError("el lector no esta abierto (use with LectorRecepcion() as lec)")
        cur = self._con.cursor()
        cur.execute(sql, list(params or []))
        nombres = [c[0] for c in cur.description]
        filas = [dict(zip(nombres, f)) for f in cur.fetchall()]
        self._con.rollback()
        return filas

    def cursor_crudo(self):
        """Solo para los bancos: el cursor sin la capa 2, para probar que el servidor tambien niega (capa 3)."""
        return self._con.cursor()
