# -*- coding: utf-8 -*-
"""
base_sql.py - La conexión del servicio a SQL Server (corte 2, F0).

    BaseSQL          dónde está la base: servidor, base, driver, prefijo de esquema y credenciales.
    conectar(base)   una conexión pyodbc envuelta en Conexion: uno(), todos(), escalar(), ejecutar(),
                     transaccion(). En el SQL se escribe {t} por el esquema de turnos y {b} por el de
                     la bitácora; el prefijo los vuelve [p_banco_turnos] en las pruebas.
    aplicar_esquema  corre turnos/sql/*.sql en orden (lotes separados por GO) y anota cada uno en
                     {b}.version; es idempotente.
    crear_base       crea la base si no existe y la deja en nivel de compatibilidad 120.
    base_de_pruebas  Recepcion_pruebas con prefijo p_<nombre>_: cada banco tiene sus propias tablas.
    preparar_esquema con reiniciar=True borra y vuelve a crear los esquemas (solo en *_pruebas).

Una conexión por operación, como antes con SQLite: Waitress atiende con varios hilos y pyodbc
reutiliza conexiones (pooling del ODBC). La autenticación por omisión es la de Windows.
"""
import contextlib
import functools
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path

import pyodbc

AQUI = Path(__file__).resolve().parent
CARPETA_SQL = AQUI / "sql"
ESQUEMAS = ("turnos", "bit", "id", "av", "rec", "copia", "aud")      # 001: turnos y bit; 002 (F1): id y av; 003 (F2): rec y copia; 016 (etapa 5): aud (vistas)
MARCAS = {"{t}": "turnos", "{b}": "bit", "{i}": "id", "{a}": "av", "{r}": "rec", "{c}": "copia"}
RE_NOMBRE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,60}$")
COMPATIBILIDAD = 120


@dataclass(frozen=True)
class BaseSQL:
    servidor: str = r"localhost\SQLEXPRESS"
    base: str = "Recepcion"
    driver: str = "ODBC Driver 17 for SQL Server"
    prefijo: str = ""
    usuario: str = ""
    clave: str = ""

    def cadena(self, base=None):
        partes = ["DRIVER={%s}" % self.driver, "SERVER=%s" % self.servidor, "DATABASE=%s" % (base or self.base),
                  "TrustServerCertificate=yes"]
        if self.usuario:
            partes += ["UID=%s" % self.usuario, "PWD=%s" % self.clave]
        else:
            partes.append("Trusted_Connection=yes")
        return ";".join(partes)

    def esquema(self, nombre):
        return self.prefijo + nombre

    @property
    def es_de_pruebas(self):
        return self.base.lower().endswith("_pruebas")

    def con_prefijo(self, prefijo):
        return replace(self, prefijo=prefijo)

    def descripcion(self):
        return "%s · %s%s" % (self.servidor, self.base, (" · prefijo " + self.prefijo) if self.prefijo else "")


class Conexion:
    """pyodbc con filas como dict y los esquemas resueltos."""

    def __init__(self, base, con):
        self.base = base
        self.con = con
        self._marcas = {m: "[%s]" % base.esquema(n) for m, n in MARCAS.items()}

    def sql(self, texto):
        for marca, esquema in self._marcas.items():
            texto = texto.replace(marca, esquema)
        return texto

    def cursor(self, sql, params=()):
        cur = self.con.cursor()
        cur.execute(self.sql(sql), tuple(params))
        return cur

    def uno(self, sql, params=()):
        cur = self.cursor(sql, params)
        fila = cur.fetchone()
        d = dict(zip([c[0] for c in cur.description], fila)) if fila else None
        cur.close()
        return d

    def todos(self, sql, params=()):
        cur = self.cursor(sql, params)
        cols = [c[0] for c in cur.description]
        filas = [dict(zip(cols, f)) for f in cur.fetchall()]
        cur.close()
        return filas

    def escalar(self, sql, params=()):
        cur = self.cursor(sql, params)
        fila = cur.fetchone()
        cur.close()
        return fila[0] if fila else None

    def ejecutar(self, sql, params=()):
        cur = self.cursor(sql, params)
        n = cur.rowcount
        cur.close()
        return n

    def ejecutar_largo(self, sql, params=()):
        """
        Para BACKUP, RESTORE y procedimientos que devuelven mensajes: hay que consumir todos los
        conjuntos de resultados o SQL Server cancela la operación al cerrarse el cursor (el 16/10
        un BACKUP «sin error» no dejó archivo por esto). Devuelve cuántos conjuntos consumió.
        """
        cur = self.cursor(sql, params)
        n = 0
        while cur.nextset():
            n += 1
        cur.close()
        return n

    def muchos(self, sql, filas):
        filas = list(filas)
        if not filas:
            return 0
        cur = self.con.cursor()
        cur.fast_executemany = True
        cur.executemany(self.sql(sql), filas)
        cur.close()
        return len(filas)

    @contextlib.contextmanager
    def transaccion(self):
        """Todo lo de adentro se confirma junto; una excepción lo deshace."""
        self.con.autocommit = False
        try:
            yield self
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        finally:
            self.con.autocommit = True

    def cerrar(self):
        self.con.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrar()
        return False


def _datetimeoffset(valor):
    """pyodbc no entiende datetimeoffset (tipo -155): se desarma la estructura de 20 bytes y vuelve un datetime con zona."""
    import struct
    from datetime import datetime, timedelta, timezone
    a, m, d, h, mi, s, frac, tzh, tzm = struct.unpack("<6hI2h", valor)
    return datetime(a, m, d, h, mi, s, frac // 1000, tzinfo=timezone(timedelta(hours=tzh, minutes=tzm)))


def es_bloqueo(e):
    """
    ¿SQL Server pide repetir? Víctima de un interbloqueo (1205, SQLSTATE 40001) o espera de bloqueo vencida (1222). No es un
    error de datos: la transacción se deshizo entera y repetirla es lo que SQL Server indica.
    """
    t = str(e)
    return isinstance(e, pyodbc.Error) and ("40001" in t or "(1205)" in t or "(1222)" in t)


def reintenta_bloqueos(fn=None, intentos=3, espera=0.25):
    """
    10/11/2026: repite la operación (hasta 3 veces, esperando 0.25 s, 0.5 s) si SQL Server la eligió como víctima de un
    interbloqueo. Antes la puerta respondía «Error interno» al chofer (y banco_e1 falló una vez así, con el SQL Server cargado).
    Solo para operaciones que se pueden repetir enteras: su transacción se deshizo y no dejaron nada a medias.
    """
    def envolver(f):
        @functools.wraps(f)
        def hacer(*a, **k):
            for i in range(intentos):
                try:
                    return f(*a, **k)
                except pyodbc.Error as e:
                    if not es_bloqueo(e) or i == intentos - 1:
                        raise
                    time.sleep(espera * (i + 1))
        return hacer
    return envolver(fn) if fn else envolver


def conectar(base, base_nombre=None, timeout=30):
    con = pyodbc.connect(base.cadena(base_nombre), autocommit=True, timeout=timeout)
    con.add_output_converter(-155, _datetimeoffset)
    return Conexion(base, con)


# ── el esquema ────────────────────────────────────────────────────────────────
def scripts():
    return sorted(CARPETA_SQL.glob("*.sql"))


def _lotes(texto):
    lote = []
    for linea in texto.splitlines():
        if linea.strip().upper() == "GO":
            if any(l.strip() and not l.strip().startswith("--") for l in lote):
                yield "\n".join(lote)
            lote = []
        else:
            lote.append(linea)
    if any(l.strip() and not l.strip().startswith("--") for l in lote):
        yield "\n".join(lote)


def aplicar_esquema(base):
    """Corre los scripts que falten, en orden. Devuelve los nombres aplicados en esta corrida."""
    hechos = []
    with conectar(base) as con:
        aplicados = set()
        if con.escalar("SELECT OBJECT_ID(?)", ("[%s].version" % base.esquema("bit"),)) is not None:
            aplicados = {r["script"] for r in con.todos("SELECT script FROM {b}.version")}
        for ruta in scripts():
            if ruta.name in aplicados:
                continue
            texto = ruta.read_text(encoding="utf-8").replace("{p}", base.prefijo)
            for lote in _lotes(texto):
                con.ejecutar(lote)
            con.ejecutar("INSERT INTO {b}.version (script, aplicado) VALUES (?, SYSDATETIMEOFFSET())", (ruta.name,))
            hechos.append(ruta.name)
    return hechos


def version_esquema(base):
    with conectar(base) as con:
        if con.escalar("SELECT OBJECT_ID(?)", ("[%s].version" % base.esquema("bit"),)) is None:
            return []
        return [r["script"] for r in con.todos("SELECT script FROM {b}.version ORDER BY script")]


def borrar_esquemas(base):
    """Tira las tablas y los esquemas del prefijo. Solo en una base *_pruebas."""
    if not base.es_de_pruebas:
        raise RuntimeError("borrar_esquemas solo trabaja en una base de pruebas (*_pruebas): " + base.descripcion())
    with conectar(base) as con:
        for n in ESQUEMAS:                        # etapa 5 (E6): primero las vistas (aud), que miran las tablas de los demás esquemas
            esq = base.esquema(n)
            for r in con.todos("SELECT v.name AS vista FROM sys.views v JOIN sys.schemas s ON s.schema_id = v.schema_id WHERE s.name = ?", (esq,)):
                con.ejecutar("DROP VIEW [%s].[%s]" % (esq, r["vista"]))
        for n in ESQUEMAS:
            esq = base.esquema(n)
            for r in con.todos("""SELECT fk.name AS fk, s.name AS esq, t.name AS tabla FROM sys.foreign_keys fk
                                  JOIN sys.tables t ON t.object_id = fk.parent_object_id JOIN sys.schemas s ON s.schema_id = t.schema_id
                                  WHERE s.name = ?""", (esq,)):
                con.ejecutar("ALTER TABLE [%s].[%s] DROP CONSTRAINT [%s]" % (r["esq"], r["tabla"], r["fk"]))
        for n in ESQUEMAS:
            esq = base.esquema(n)
            for r in con.todos("SELECT t.name AS tabla FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id WHERE s.name = ?", (esq,)):
                con.ejecutar("DROP TABLE [%s].[%s]" % (esq, r["tabla"]))
        for n in ESQUEMAS:
            # 022: las funciones (turnos.prueba_al_crear), despues de todas las tablas: sus valores por defecto la usan.
            esq = base.esquema(n)
            for r in con.todos("""SELECT o.name AS funcion FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id
                                  WHERE s.name = ? AND o.type IN ('FN', 'IF', 'TF')""", (esq,)):
                con.ejecutar("DROP FUNCTION [%s].[%s]" % (esq, r["funcion"]))
            if con.escalar("SELECT SCHEMA_ID(?)", (esq,)) is not None:
                con.ejecutar("DROP SCHEMA [%s]" % esq)


def preparar_esquema(base, reiniciar=False):
    if reiniciar:
        borrar_esquemas(base)
    return aplicar_esquema(base)


def crear_base(base, compatibilidad=COMPATIBILIDAD):
    """Crea la base (si no existe) desde master y fija el nivel de compatibilidad. Devuelve (creada, nivel)."""
    if not RE_NOMBRE.match(base.base):
        raise ValueError("nombre de base no válido: " + base.base)
    with conectar(base, base_nombre="master") as con:
        creada = con.escalar("SELECT DB_ID(?)", (base.base,)) is None
        if creada:
            con.ejecutar("CREATE DATABASE [%s]" % base.base)
        nivel = con.escalar("SELECT compatibility_level FROM sys.databases WHERE name = ?", (base.base,))
        if int(nivel or 0) != compatibilidad:
            con.ejecutar("ALTER DATABASE [%s] SET COMPATIBILITY_LEVEL = %d" % (base.base, compatibilidad))
            nivel = con.escalar("SELECT compatibility_level FROM sys.databases WHERE name = ?", (base.base,))
    return creada, int(nivel)


def base_de_pruebas(nombre, base=None):
    """Recepcion_pruebas con el prefijo p_<nombre>_ sobre el servidor y el driver de la configuración."""
    if base is None:
        from config import Config
        base = Config().base
    limpio = re.sub(r"[^a-z0-9]+", "_", str(nombre).lower()).strip("_")[:30] or "x"
    return replace(base, base=re.sub(r"_pruebas$", "", base.base) + "_pruebas", prefijo="p_%s_" % limpio)


def tamanos(base):
    """Filas y MB reservados por tabla de los esquemas del prefijo (para medir, p. ej., las fotos)."""
    with conectar(base) as con:
        return con.todos("""SELECT s.name AS esquema, t.name AS tabla, SUM(CASE WHEN ps.index_id IN (0, 1) THEN ps.row_count ELSE 0 END) AS filas,
                                   CONVERT(decimal(12, 2), SUM(ps.reserved_page_count) * 8.0 / 1024) AS mb
                            FROM sys.dm_db_partition_stats ps JOIN sys.tables t ON t.object_id = ps.object_id
                            JOIN sys.schemas s ON s.schema_id = t.schema_id
                            WHERE s.name IN (%s) GROUP BY s.name, t.name ORDER BY mb DESC""" % ",".join("?" * len(ESQUEMAS)),
                        tuple(base.esquema(n) for n in ESQUEMAS))
