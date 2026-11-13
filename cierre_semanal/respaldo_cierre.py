"""
respaldo_cierre.py - El respaldo diario de la base del cierre (AuditoriaCierre), como el de Recepcion (10/11/2026).

    BACKUP DATABASE AuditoriaCierre TO DISK = <carpeta>\\AuditoriaCierre_aaaammdd_HHMMSS.bak WITH COPY_ONLY, INIT, CHECKSUM
    RESTORE VERIFYONLY del archivo recien escrito (WITH CHECKSUM)
    se conservan los ultimos 7; en la copia fuera de esta PC, los ultimos 30 (la misma rotacion que turnos/respaldo.py)

- La copia fuera de esta PC va COMPRIMIDA desde el 11/11/2026: AuditoriaCierre_aaaammdd_HHMMSS.bak.zip, con el .bak adentro.
  Es un zip de la biblioteca estandar (deflate): se abre con el Explorador de Windows. Se comprime aqui, se comprueba (el zip
  se lee entero y lo de adentro pesa lo mismo que el original) y entonces se copia. Medido el 11/11: de 760 MB a 90 MB en 7
  segundos; 30 copias pesan 2.7 GB en vez de 22.8.

- La carpeta es la de Recepcion (C:\\ProgramData\\Recepcion\\respaldos): la escribe la cuenta de SQL Server y la lee el
  usuario (medido el 16/10). CIERRE_RESPALDO_DIR la cambia.
- La copia va al mismo lugar que la de Recepcion: TURNOS_RESPALDO_COPIA_DIR de turnos/.env (o CIERRE_RESPALDO_COPIA_DIR del
  .env de la raiz). Si turnos/.env tiene TURNOS_RESPALDO_COPIA_EN_SESION=1 (el servicio corre sin sesion y no hay G:), la copia
  la hace la tarea de la sesion (turnos/copia_respaldo.py, que tambien copia los AuditoriaCierre_*.bak).
- Solo se cuentan y rotan los archivos con fecha (AuditoriaCierre_aaaammdd_HHMMSS.bak): corrida_en_seco.py deja de paso
  AuditoriaCierre_para_pruebas.bak en la misma carpeta.
- Cada respaldo queda en ctl.respaldo. Si el ultimo bueno tiene menos de 23 horas no hace nada (salvo --forzar): la tarea
  del Programador ("Cierre semanal - respaldo") puede correr mas de una vez sin respaldar de mas.

    python respaldo_cierre.py                       respalda si toca
    python respaldo_cierre.py --forzar              respalda ahora
    python respaldo_cierre.py --ver                 lo ultimo y los archivos
    python respaldo_cierre.py --restaurar-en-pruebas   restaura el ultimo en AuditoriaCierre_pruebas y lo compara
    python respaldo_cierre.py --restaurar-copia     lo mismo con la ultima copia COMPRIMIDA de afuera: la descomprime, la
                                                    restaura en AuditoriaCierre_pruebas, la compara y borra lo descomprimido
"""
import argparse
import datetime as dt
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import base as B

AQUI = Path(__file__).resolve().parent
CARPETA = Path(os.getenv("CIERRE_RESPALDO_DIR", r"C:\ProgramData\Recepcion\respaldos"))
CONSERVAR, COPIA_CONSERVAR, HORAS = 7, 30, 23
SUFIJO_COPIA = ".zip"       # 11/11/2026: la copia de afuera va comprimida: <base>_<fecha>.bak.zip, con el .bak adentro
PRUEBAS = "AuditoriaCierre_pruebas"


def _env_turnos():
    """Lo de turnos/.env que toca a la copia: {TURNOS_RESPALDO_COPIA_DIR, TURNOS_RESPALDO_COPIA_EN_SESION} (vacio si no hay)."""
    out = {}
    try:
        for linea in (AQUI.parent / "turnos" / ".env").read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*(TURNOS_RESPALDO_COPIA_DIR|TURNOS_RESPALDO_COPIA_EN_SESION)\s*=\s*(.*)$", linea)
            if m:
                out[m.group(1)] = m.group(2).strip().strip('"')
    except OSError:
        pass
    return out


def copia_dir():
    """(carpeta de la copia o None, en_sesion): la misma de Recepcion, salvo CIERRE_RESPALDO_COPIA_DIR."""
    t = _env_turnos()
    destino = os.getenv("CIERRE_RESPALDO_COPIA_DIR", "").strip() or t.get("TURNOS_RESPALDO_COPIA_DIR", "")
    en_sesion = str(t.get("TURNOS_RESPALDO_COPIA_EN_SESION", "")).lower() in ("1", "true", "si", "sí")
    return (destino or None), en_sesion


def archivos(carpeta, base=B.BASE):
    """Los respaldos con fecha de esa base en la carpeta, del mas nuevo al mas viejo."""
    patron = re.compile(r"^%s_\d{8}_\d{6}\.bak$" % re.escape(base), re.I)
    try:
        return sorted((p for p in Path(carpeta).glob(base + "_*.bak") if patron.match(p.name)), key=lambda p: p.name, reverse=True)
    except OSError:
        return []


def _lotes(cur, sql, *params):
    """BACKUP y RESTORE devuelven mensajes: hay que consumirlos todos o SQL Server cancela la operacion al cerrar el cursor."""
    cur.execute(sql, *params)
    while cur.nextset():
        pass


def _master():
    import pyodbc
    return pyodbc.connect(B._cadena("master"), autocommit=True)


def ultimo_bueno(cur):
    f = cur.execute("SELECT TOP 1 ts, archivo FROM ctl.respaldo WHERE ok = 1 ORDER BY ts DESC").fetchone()
    return (f[0], B_txt(f[1])) if f else (None, None)


def B_txt(x):
    return str(x).strip() if x is not None else None


def debe_respaldar(ahora=None, horas=HORAS):
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    with B.conexion() as con:
        ts, _ = ultimo_bueno(con.cursor())
    return ts is None or (ahora - ts) > dt.timedelta(hours=horas)


# ── La copia comprimida (las mismas cuatro funciones que turnos/respaldo.py: el cierre no importa codigo del servicio) ──
def comprimir(origen, destino):
    """
    El .bak a un zip (deflate, de la biblioteca estandar) y lo comprueba antes de darlo por bueno: el zip se lee entero
    (su CRC) y lo de adentro pesa lo mismo que el original. Devuelve los bytes del zip. Lanza si algo no cuadra.
    """
    origen, destino = Path(origen), Path(destino)
    with zipfile.ZipFile(str(destino), "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        z.write(str(origen), arcname=origen.name)
    with zipfile.ZipFile(str(destino)) as z:
        malo = z.testzip()
        if malo is not None:
            raise RuntimeError("el comprimido salió dañado (%s)" % malo)
        adentro = z.getinfo(origen.name).file_size
    if adentro != origen.stat().st_size:
        raise RuntimeError("lo comprimido pesa distinto del original (%d contra %d bytes)" % (adentro, origen.stat().st_size))
    return destino.stat().st_size


def copia_buena(comprimido, original):
    """¿Ese .zip de la copia trae ese .bak entero? El indice del zip dice cuanto pesa lo de adentro; un zip cortado no abre."""
    try:
        with zipfile.ZipFile(str(comprimido)) as z:
            return z.getinfo(Path(original).name).file_size == Path(original).stat().st_size
    except (OSError, KeyError, zipfile.BadZipFile):
        return False


def descomprimir(comprimido, carpeta):
    """Saca el .bak de una copia comprimida a `carpeta` (para restaurarlo) y devuelve su ruta. Nunca escribe fuera de `carpeta`."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(str(comprimido)) as z:
        adentro = [n for n in z.namelist() if n.lower().endswith(".bak")]
        if len(adentro) != 1:
            raise RuntimeError("la copia %s no trae un .bak (trae %d)" % (Path(comprimido).name, len(adentro)))
        destino = carpeta / Path(adentro[0]).name
        with z.open(adentro[0]) as origen, open(str(destino), "wb") as salida:
            shutil.copyfileobj(origen, salida, 4 * 1024 * 1024)
    return destino


def copias(carpeta, base=B.BASE):
    """
    Las copias con fecha de esa base en la carpeta de afuera, de la mas nueva a la mas vieja: las comprimidas (.bak.zip) y
    las .bak sueltas de antes del 11/11/2026, que salen de la rotacion cuando les toca.
    """
    patron = re.compile(r"^%s_\d{8}_\d{6}\.bak(\.zip)?$" % re.escape(base), re.I)
    try:
        return sorted((p for p in Path(carpeta).glob(base + "_*.bak*") if patron.match(p.name)), key=lambda p: p.name, reverse=True)
    except OSError:
        return []


def copiar(archivo, destino_dir, conservar=COPIA_CONSERVAR, base=B.BASE):
    """
    La copia del .bak fuera de esta PC. Desde el 11/11/2026 va comprimida: se comprime aqui (en una carpeta de paso), se
    comprueba, se copia como <nombre>.bak.zip y se compara el tamano; si afuera estaba el mismo .bak sin comprimir, la
    comprimida lo reemplaza. Conserva las ultimas `conservar` de esa base.
    {ok, destino, bytes, bytes_original, reemplazo, borrados, error}; nunca lanza.
    """
    r = {"ok": False, "destino": None, "bytes": 0, "bytes_original": 0, "reemplazo": None, "borrados": [], "error": ""}
    paso = None
    try:
        carpeta = Path(destino_dir)
        carpeta.mkdir(parents=True, exist_ok=True)
        origen = Path(archivo)
        paso = Path(tempfile.mkdtemp(prefix="respaldo_zip_"))
        comprimido = paso / (origen.name + SUFIJO_COPIA)
        comprimir(origen, comprimido)
        destino = carpeta / comprimido.name
        shutil.copy2(str(comprimido), str(destino))
        if destino.stat().st_size != comprimido.stat().st_size:
            raise RuntimeError("la copia quedó de otro tamaño (%d contra %d bytes)" % (destino.stat().st_size, comprimido.stat().st_size))
        r.update(ok=True, destino=str(destino), bytes=destino.stat().st_size, bytes_original=origen.stat().st_size)
        suelto = carpeta / origen.name          # el mismo respaldo, copiado sin comprimir antes del 11/11
        if suelto.exists():
            try:
                suelto.unlink()
                r["reemplazo"] = suelto.name
            except OSError as e:
                r["error"] = "copia hecha, pero no se pudo quitar la de antes sin comprimir %s: %s" % (suelto.name, e)
        for viejo in copias(carpeta, base)[conservar:]:
            try:
                viejo.unlink()
                r["borrados"].append(viejo.name)
            except OSError as e:
                r["error"] = "copia hecha, pero no se pudo borrar %s: %s" % (viejo.name, e)
    except Exception as e:      # noqa: BLE001
        r["error"] = ("%s: %s" % (type(e).__name__, e)).replace("\n", " ")[:400]
    finally:
        if paso is not None:
            shutil.rmtree(str(paso), ignore_errors=True)
    return r


def respaldar(carpeta=CARPETA, ahora=None, conservar=CONSERVAR, destino_copia=None, copia_conservar=COPIA_CONSERVAR, base=B.BASE, anotar=True):
    """
    Un respaldo completo, verificado y rotado, y su copia si `destino_copia` viene. Lo deja en ctl.respaldo (si `anotar`).
    {ok, archivo, bytes, segundos, borrados, error, copia: {...} | None}. Nunca lanza.
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    carpeta = Path(carpeta)
    r = {"ok": False, "archivo": None, "bytes": 0, "segundos": 0.0, "borrados": [], "error": "", "copia": None}
    t0 = time.time()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / ("%s_%s.bak" % (base, ahora.strftime("%Y%m%d_%H%M%S")))
        con = _master()
        try:
            cur = con.cursor()
            _lotes(cur, "BACKUP DATABASE [%s] TO DISK = ? WITH COPY_ONLY, INIT, CHECKSUM, NAME = ?" % base,
                   str(destino), "%s %s" % (base, ahora.strftime("%Y-%m-%d %H:%M")))
            _lotes(cur, "RESTORE VERIFYONLY FROM DISK = ? WITH CHECKSUM", str(destino))
        finally:
            con.close()
        if not destino.exists():
            raise RuntimeError("SQL Server dijo que respaldó, pero el archivo no está: %s" % destino)
        r.update(ok=True, archivo=str(destino), bytes=destino.stat().st_size)
        for viejo in archivos(carpeta, base)[conservar:]:
            try:
                viejo.unlink()
                r["borrados"].append(viejo.name)
            except OSError as e:
                r["error"] = "respaldo hecho, pero no se pudo borrar %s: %s" % (viejo.name, e)
    except Exception as e:      # noqa: BLE001
        r["error"] = ("%s: %s" % (type(e).__name__, e)).replace("\n", " ")[:400]
    if r["ok"] and destino_copia:
        r["copia"] = copiar(r["archivo"], destino_copia, copia_conservar, base)
    r["segundos"] = round(time.time() - t0, 1)
    if anotar:
        try:
            with B.conexion() as con:
                c = r["copia"]
                con.cursor().execute("""INSERT INTO ctl.respaldo (ts, archivo, bytes, segundos, ok, error, borrados, copia_destino, copia_ok, copia_error)
                                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                     ahora, r["archivo"], r["bytes"] or None, r["segundos"], 1 if r["ok"] else 0, r["error"] or None, len(r["borrados"]),
                                     (c or {}).get("destino"), None if c is None else (1 if c["ok"] else 0), (c or {}).get("error") or None)
        except Exception as e:      # noqa: BLE001
            r["error"] = (r["error"] + " | no se pudo anotar en ctl.respaldo: %s" % e)[:400]
    return r


def correr_si_toca(ahora=None, forzar=False, carpeta=CARPETA):
    """Lo que corre la tarea: respalda si el ultimo bueno tiene mas de 23 horas (o con forzar), con la copia si toca."""
    if not forzar and not debe_respaldar(ahora):
        return None
    destino, en_sesion = copia_dir()
    return respaldar(carpeta, ahora, destino_copia=None if en_sesion else destino)


def restaurar(archivo, destino=PRUEBAS):
    """Restaura un respaldo en otra base (por omision AuditoriaCierre_pruebas), con sus archivos junto a los de la original."""
    con = _master()
    try:
        cur = con.cursor()
        fisicos = {B_txt(n): B_txt(f) for n, f in cur.execute("SELECT name, physical_name FROM sys.master_files WHERE database_id = DB_ID(?)", B.BASE).fetchall()}
        logicos = [B_txt(r[0]) for r in cur.execute("RESTORE FILELISTONLY FROM DISK = ?", str(archivo)).fetchall()]
        while cur.nextset():
            pass
        mover = []
        for n in logicos:
            f = Path(fisicos.get(n) or (str(Path(next(iter(fisicos.values()))).with_name(n))))
            mover.append("MOVE N'%s' TO N'%s'" % (n.replace("'", "''"), str(f.with_name(f.stem.replace(B.BASE, destino) + f.suffix)).replace("'", "''")))
        if cur.execute("SELECT DB_ID(?)", destino).fetchone()[0]:
            _lotes(cur, "ALTER DATABASE [%s] SET SINGLE_USER WITH ROLLBACK IMMEDIATE" % destino)
        _lotes(cur, "RESTORE DATABASE [%s] FROM DISK = ? WITH REPLACE, CHECKSUM, %s" % (destino, ", ".join(mover)), str(archivo))
        _lotes(cur, "ALTER DATABASE [%s] SET MULTI_USER" % destino)
    finally:
        con.close()


def comparar(destino=PRUEBAS):
    """Cuantas filas tiene cada tabla clave en la base y en la restaurada: {tabla: (base, restaurada)}."""
    tablas = ("aud.regla", "ctl.parametro", "aud.hallazgo", "aud.hallazgo_evento", "mod.fct_rec_recepcion", "ctl.respaldo")
    out = {}
    for t in tablas:
        with B.conexion() as a, B.conexion(destino) as b:
            out[t] = (a.cursor().execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0], b.cursor().execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0])
    return out


def main():
    p = argparse.ArgumentParser(description="El respaldo diario de la base del cierre")
    p.add_argument("--forzar", action="store_true")
    p.add_argument("--ver", action="store_true")
    p.add_argument("--restaurar-en-pruebas", action="store_true")
    p.add_argument("--restaurar-copia", action="store_true", help="la ultima copia comprimida de afuera: descomprimir, restaurar en AuditoriaCierre_pruebas y comparar")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    if a.ver:
        with B.conexion() as con:
            for f in con.cursor().execute("SELECT TOP 5 ts, ok, bytes, segundos, archivo, copia_ok, error, copia_error FROM ctl.respaldo ORDER BY ts DESC").fetchall():
                print(tuple(f))
        for x in archivos(CARPETA):
            print("  %s  %.1f MB" % (x.name, x.stat().st_size / 1048576))
        destino, en_sesion = copia_dir()
        if destino:
            afuera = copias(destino)
            print("copia fuera de esta PC: %s%s · %d de %d · %.1f MB" % (destino, " (la hace la sesión)" if en_sesion else "", len(afuera), COPIA_CONSERVAR,
                                                                     sum(x.stat().st_size for x in afuera) / 1048576))
        else:
            print("AVISO: sin carpeta de copia (TURNOS_RESPALDO_COPIA_DIR de turnos/.env o CIERRE_RESPALDO_COPIA_DIR): el respaldo queda solo en esta PC")
        return 0
    if a.restaurar_copia:
        destino, _ = copia_dir()
        comprimidas = [x for x in copias(destino) if x.name.lower().endswith(SUFIJO_COPIA)] if destino else []
        if not comprimidas:
            print("no hay ninguna copia comprimida de %s en %s" % (B.BASE, destino or "(sin carpeta de copia)"))
            return 1
        paso = CARPETA / "restaurar"        # dentro de la carpeta de respaldos: ahi SQL Server puede leer
        t0 = time.time()
        try:
            bak = descomprimir(comprimidas[0], paso)
            pesa = bak.stat().st_size
            restaurar(bak)
            c = comparar()
        finally:
            shutil.rmtree(str(paso), ignore_errors=True)
        print("copia: %s (%.1f MB comprimida; el .bak de adentro, %.1f MB)" % (comprimidas[0], comprimidas[0].stat().st_size / 1048576, pesa / 1048576))
        print("restaurada en %s en %.1f s; lo descomprimido se borró" % (PRUEBAS, time.time() - t0))
        for t, (x, y) in c.items():
            print("  %-24s base %8d · restaurada %8d" % (t, x, y))
        return 0
    if a.restaurar_en_pruebas:
        ultimo = archivos(CARPETA)
        if not ultimo:
            print("no hay respaldos en %s" % CARPETA)
            return 1
        restaurar(ultimo[0])
        c = comparar()
        print("restaurado %s en %s" % (ultimo[0].name, PRUEBAS))
        for t, (x, y) in c.items():
            print("  %-24s base %8d · restaurada %8d" % (t, x, y))
        return 0
    r = correr_si_toca(forzar=a.forzar)
    if r is None:
        print("el último respaldo bueno tiene menos de %d horas: no toca" % HORAS)
        return 0
    print("respaldo de %s: %s (%.1f MB, %.1f s)%s%s" % (B.BASE, Path(r["archivo"]).name if r["archivo"] else "—", r["bytes"] / 1048576, r["segundos"],
                                                   ("; borrados: " + ", ".join(r["borrados"])) if r["borrados"] else "",
                                                   ("; ERROR: " + r["error"]) if r["error"] else ""))
    if r["copia"] is not None:
        print("copia: %s" % (("%s (%.1f MB comprimida, de %.1f MB)" % (r["copia"]["destino"], r["copia"]["bytes"] / 1048576, r["copia"]["bytes_original"] / 1048576))
                             if r["copia"]["ok"] else "FALLÓ: " + r["copia"]["error"]))
    elif r["ok"]:
        destino, en_sesion = copia_dir()
        # 11/11/2026: antes callaba. Sin carpeta de copia el respaldo queda solo en esta PC, y eso se dice.
        print("copia: la hace la tarea de la sesión (turnos/copia_respaldo.py)" if en_sesion and destino else
              "AVISO: sin carpeta de copia (TURNOS_RESPALDO_COPIA_DIR de turnos/.env o CIERRE_RESPALDO_COPIA_DIR): el respaldo queda solo en esta PC")
    return 0 if r["ok"] and (r["copia"] is None or r["copia"]["ok"]) else 1


if __name__ == "__main__":
    sys.exit(main())
