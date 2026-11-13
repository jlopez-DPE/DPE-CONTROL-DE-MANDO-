# -*- coding: utf-8 -*-
"""
respaldo.py - El respaldo diario de la base del servicio (corte 2, F0; pedido del 16/10/2026).

    BACKUP DATABASE <base> TO DISK = <carpeta>\\<base>_aaaammdd_HHMMSS.bak WITH INIT, CHECKSUM
    RESTORE VERIFYONLY del archivo recién escrito
    se conservan los últimos N (7) de esa base; los demás se borran

La copia fuera de esta PC (TURNOS_RESPALDO_COPIA_DIR, una carpeta de Google Drive) va COMPRIMIDA desde el 11/11/2026:
<base>_aaaammdd_HHMMSS.bak.zip, con el .bak adentro. Es un zip de la biblioteca estándar (deflate): se abre con el Explorador
de Windows, sin instalar nada. Se comprime aquí, se comprueba (el zip se lee entero y lo de adentro pesa lo mismo que el
original) y recién entonces se copia. Se conservan 30 por base. Medido el 11/11: Recepcion baja de 18.7 a 6.2 MB y
AuditoriaCierre de 760 a 90 MB (7 segundos).

Lo corre el hilo de tareas de correr.py (al arrancar si el último tiene más de 23 horas, y
después cada hora lo comprueba): no depende de tareas programadas de Windows. El resultado
queda en turnos.meta (respaldo_ultimo, respaldo_archivo, respaldo_error) y, si falló, sale
como aviso en la cola del WMS (Almacen.avisos_operativos) y en el registro.

La carpeta tiene que poder escribirla la cuenta del servicio de SQL Server (NT Service\\MSSQL$...)
y leerla y borrarla el usuario del servicio de turnos. C:\\ProgramData\\Recepcion\\respaldos cumple
las dos (medido el 16/10); una carpeta del perfil del usuario, no. Si en producción la cuenta
del servicio no puede escribir en TURNOS_RESPALDO_DIR, el primer respaldo lo dice.

    turnos\\.venv\\Scripts\\python turnos\\respaldo.py            respalda ahora
    turnos\\.venv\\Scripts\\python turnos\\respaldo.py --ver      muestra el estado y los archivos
    turnos\\.venv\\Scripts\\python turnos\\respaldo.py --probar-copia   descomprime la última copia de afuera, la restaura en
                                                                     Recepcion_restauracion, la compara y la borra
"""
import argparse
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from base_sql import conectar     # noqa: E402

TZ = timezone(timedelta(hours=-4), "AST")
HORAS_ENTRE_RESPALDOS = 23
CONSERVAR = 7
COPIA_CONSERVAR = 30          # etapa 5 (E6, D7): en la copia fuera de esta PC se conservan 30
SUFIJO_COPIA = ".zip"         # 11/11/2026: la copia de afuera va comprimida: <base>_<fecha>.bak.zip, con el .bak adentro
RESTAURACION = "Recepcion_restauracion"       # la base de paso donde --probar-copia restaura una copia (se borra al terminar)
CLAVES = ("respaldo_ultimo", "respaldo_archivo", "respaldo_error", "respaldo_copia_ultimo", "respaldo_copia_destino", "respaldo_copia_error")


def _meta_poner(con, clave, valor):
    if con.ejecutar("UPDATE {t}.meta SET valor = ? WHERE clave = ?", (str(valor or ""), clave)) == 0:
        con.ejecutar("INSERT INTO {t}.meta (clave, valor) VALUES (?, ?)", (clave, str(valor or "")))


def estado(base):
    """{respaldo_ultimo, respaldo_archivo, respaldo_error} desde turnos.meta."""
    with conectar(base) as con:
        filas = con.todos("SELECT clave, valor FROM {t}.meta WHERE clave IN (%s)" % ",".join("?" * len(CLAVES)), CLAVES)
    d = {c: "" for c in CLAVES}
    d.update({f["clave"]: f["valor"] for f in filas})
    return d


def debe_respaldar(base, ahora=None, horas=HORAS_ENTRE_RESPALDOS):
    """¿El último respaldo tiene más de `horas` horas, o nunca hubo?"""
    ahora = ahora or datetime.now(TZ)
    ultimo = estado(base)["respaldo_ultimo"]
    if not ultimo:
        return True
    try:
        return (ahora - datetime.fromisoformat(ultimo)) > timedelta(hours=horas)
    except ValueError:
        return True


def archivos(base, carpeta):
    """Los .bak de esa base en la carpeta, del más nuevo al más viejo."""
    patron = base.base + "_"
    rutas = [p for p in Path(carpeta).glob(base.base + "_*.bak") if p.name.startswith(patron)]
    return sorted(rutas, key=lambda p: p.name, reverse=True)


def comprimir(origen, destino):
    """
    El .bak a un zip (deflate, de la biblioteca estándar) y lo comprueba antes de darlo por bueno: el zip se lee entero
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
    """¿Ese .zip de la copia trae ese .bak entero? El índice del zip dice cuánto pesa lo de adentro; un zip cortado no abre."""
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


def copias(base, carpeta):
    """
    Las copias con fecha de esa base en la carpeta de afuera, de la más nueva a la más vieja: las comprimidas (.bak.zip) y
    las .bak sueltas de antes del 11/11/2026, que salen de la rotación cuando les toca.
    """
    patron = re.compile(r"^%s_\d{8}_\d{6}\.bak(\.zip)?$" % re.escape(base.base), re.I)
    try:
        return sorted((p for p in Path(carpeta).glob(base.base + "_*.bak*") if patron.match(p.name)), key=lambda p: p.name, reverse=True)
    except OSError:
        return []


def copiar(base, archivo, copia_dir, conservar=COPIA_CONSERVAR):
    """
    Etapa 5 (E6, D7): la copia del .bak fuera de esta PC (una carpeta de Google Drive para escritorio). Desde el 11/11/2026
    va comprimida: se comprime aquí (en una carpeta de paso), se comprueba, se copia como <nombre>.bak.zip y se compara el
    tamaño; si afuera estaba el mismo .bak sin comprimir, la comprimida lo reemplaza. Conserva las últimas `conservar`
    copias de esa base. Devuelve {ok, destino, bytes, bytes_original, reemplazo, borrados, error}; nunca lanza.
    """
    r = {"ok": False, "destino": None, "bytes": 0, "bytes_original": 0, "reemplazo": None, "borrados": [], "error": ""}
    paso = None
    try:
        carpeta = Path(copia_dir)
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
        for viejo in copias(base, carpeta)[conservar:]:
            try:
                viejo.unlink()
                r["borrados"].append(viejo.name)
            except OSError as e:
                r["error"] = "copia hecha, pero no se pudo borrar %s: %s" % (viejo.name, e)
    except Exception as e:   # noqa: BLE001
        r["error"] = ("%s: %s" % (type(e).__name__, e)).replace("\n", " ")[:400]
    finally:
        if paso is not None:
            shutil.rmtree(str(paso), ignore_errors=True)
    return r


def restaurar(base, archivo, destino=RESTAURACION):
    """
    Restaura un .bak en OTRA base del mismo servidor (nunca en la del servicio): la prueba de que un respaldo sirve. Los
    archivos físicos quedan junto a los de la base original, con el nombre de la base destino. Si la base destino ya existe,
    la reemplaza: por eso solo acepta un nombre distinto del de la base del servicio.
    """
    if not re.fullmatch(r"[A-Za-z0-9_]+", destino or "") or destino.lower() == base.base.lower():
        raise ValueError("la base donde se restaura tiene que ser otra que %s" % base.base)
    with conectar(base, "master") as con:
        fisicos = con.todos("SELECT physical_name FROM sys.master_files WHERE database_id = DB_ID(?)", (base.base,))
        if not fisicos:
            raise RuntimeError("no se encontraron los archivos de %s" % base.base)
        donde = Path(fisicos[0]["physical_name"]).parent
        mover = []
        for i, f in enumerate(con.todos("RESTORE FILELISTONLY FROM DISK = ?", (str(archivo),)), 1):
            ext = ".ldf" if str(f["Type"]).upper() == "L" else (".mdf" if i == 1 else ".ndf")
            mover.append("MOVE N'%s' TO N'%s'" % (str(f["LogicalName"]).replace("'", "''"), str(donde / ("%s_%d%s" % (destino, i, ext))).replace("'", "''")))
        if con.escalar("SELECT DB_ID(?)", (destino,)):
            con.ejecutar_largo("ALTER DATABASE [%s] SET SINGLE_USER WITH ROLLBACK IMMEDIATE" % destino)
        con.ejecutar_largo("RESTORE DATABASE [%s] FROM DISK = ? WITH REPLACE, CHECKSUM, %s" % (destino, ", ".join(mover)), (str(archivo),))
        con.ejecutar_largo("ALTER DATABASE [%s] SET MULTI_USER" % destino)
    return destino


def filas_por_tabla(base, nombre):
    """{esquema.tabla: filas} de una base del servidor, para comparar una restaurada con su original."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", nombre or ""):
        raise ValueError("nombre de base no válido")
    with conectar(base, "master") as con:
        filas = con.todos("""SELECT s.name + '.' + t.name AS tabla, SUM(p.rows) AS filas
                             FROM [%(b)s].sys.tables t JOIN [%(b)s].sys.schemas s ON s.schema_id = t.schema_id
                             JOIN [%(b)s].sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
                             GROUP BY s.name, t.name""" % {"b": nombre})
    return {f["tabla"]: int(f["filas"] or 0) for f in filas}


def borrar_base(base, nombre):
    """Borra una base de paso (la de la restauración de prueba). Nunca la del servicio."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", nombre or "") or nombre.lower() == base.base.lower():
        raise ValueError("esa base no se borra: %s" % nombre)
    with conectar(base, "master") as con:
        if con.escalar("SELECT DB_ID(?)", (nombre,)):
            con.ejecutar_largo("ALTER DATABASE [%s] SET SINGLE_USER WITH ROLLBACK IMMEDIATE" % nombre)
            con.ejecutar_largo("DROP DATABASE [%s]" % nombre)


def probar_copia(base, copia_dir, carpeta_local, destino=RESTAURACION, comprimido=None, conservar=False):
    """
    La prueba completa de una copia de afuera (11/11/2026): toma la más nueva comprimida de esa base (o `comprimido`), la
    descomprime en una carpeta de paso dentro de la de respaldos (donde SQL Server puede leer), la restaura en `destino`,
    cuenta sus filas por tabla y, salvo `conservar`, borra la base restaurada y el .bak descomprimido.
    Devuelve {ok, copia, bytes_copia, bytes_bak, tablas, filas, restaurada: {tabla: filas}, segundos, error}; nunca lanza.
    """
    r = {"ok": False, "copia": None, "bytes_copia": 0, "bytes_bak": 0, "tablas": 0, "filas": 0, "restaurada": {}, "segundos": 0.0, "error": ""}
    t0 = time.time()
    paso = Path(carpeta_local) / "restaurar"
    try:
        if comprimido is None:
            comprimidas = [p for p in copias(base, copia_dir) if p.name.lower().endswith(SUFIJO_COPIA)]
            if not comprimidas:
                raise RuntimeError("no hay ninguna copia comprimida de %s en %s" % (base.base, copia_dir))
            comprimido = comprimidas[0]
        comprimido = Path(comprimido)
        r.update(copia=str(comprimido), bytes_copia=comprimido.stat().st_size)
        bak = descomprimir(comprimido, paso)
        r["bytes_bak"] = bak.stat().st_size
        restaurar(base, bak, destino)
        r["restaurada"] = filas_por_tabla(base, destino)
        r.update(ok=True, tablas=len(r["restaurada"]), filas=sum(r["restaurada"].values()))
    except Exception as e:   # noqa: BLE001
        r["error"] = ("%s: %s" % (type(e).__name__, e)).replace("\n", " ")[:400]
    finally:
        if not conservar:
            try:
                borrar_base(base, destino)
            except Exception as e:   # noqa: BLE001
                r["error"] = (r["error"] + " | no se pudo borrar %s: %s" % (destino, e))[:400]
        shutil.rmtree(str(paso), ignore_errors=True)
    r["segundos"] = round(time.time() - t0, 1)
    return r


def respaldar(base, carpeta, conservar=CONSERVAR, ahora=None, copia_dir=None, copia_conservar=COPIA_CONSERVAR):
    """
    Un respaldo completo con verificación y rotación, y (etapa 5) su copia fuera de esta PC si `copia_dir` viene. Devuelve el
    resultado y lo deja en meta:
      {ok, archivo, bytes, segundos, borrados, error, copia: {ok, destino, bytes, borrados, error} | None}
    Nunca lanza: un fallo vuelve en `error` (y en meta.respaldo_error) para que el hilo siga vivo. La copia nunca frena el respaldo:
    su fallo queda en meta.respaldo_copia_error y en bit.error.
    """
    ahora = ahora or datetime.now(TZ)
    carpeta = Path(carpeta)
    r = {"ok": False, "archivo": None, "bytes": 0, "segundos": 0.0, "borrados": [], "error": "", "copia": None}
    t0 = time.time()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / ("%s_%s.bak" % (base.base, ahora.strftime("%Y%m%d_%H%M%S")))
        with conectar(base) as con:
            con.ejecutar_largo("BACKUP DATABASE [%s] TO DISK = ? WITH INIT, CHECKSUM, NAME = ?" % base.base,
                               (str(destino), "%s %s" % (base.base, ahora.strftime("%Y-%m-%d %H:%M"))))
            con.ejecutar_largo("RESTORE VERIFYONLY FROM DISK = ? WITH CHECKSUM", (str(destino),))
        if not destino.exists():
            raise RuntimeError("SQL Server dijo que respaldó, pero el archivo no está: %s" % destino)
        r.update(ok=True, archivo=str(destino), bytes=destino.stat().st_size)
        for viejo in archivos(base, carpeta)[conservar:]:
            try:
                viejo.unlink()
                r["borrados"].append(viejo.name)
            except OSError as e:
                r["error"] = "respaldo hecho, pero no se pudo borrar %s: %s" % (viejo.name, e)
    except Exception as e:   # noqa: BLE001
        r["error"] = ("%s: %s" % (type(e).__name__, e)).replace("\n", " ")[:400]
    if r["ok"] and copia_dir:
        r["copia"] = copiar(base, r["archivo"], copia_dir, copia_conservar)
    r["segundos"] = round(time.time() - t0, 1)
    try:
        with conectar(base) as con:
            if r["ok"]:
                _meta_poner(con, "respaldo_ultimo", ahora.isoformat(timespec="seconds"))
                _meta_poner(con, "respaldo_archivo", r["archivo"])
            _meta_poner(con, "respaldo_error", r["error"] if (r["error"] and not r["ok"]) else ("" if r["ok"] and not r["error"] else r["error"]))
            if r["copia"] is not None:
                if r["copia"]["ok"]:
                    _meta_poner(con, "respaldo_copia_ultimo", ahora.isoformat(timespec="seconds"))
                    _meta_poner(con, "respaldo_copia_destino", r["copia"]["destino"])
                _meta_poner(con, "respaldo_copia_error", "" if r["copia"]["ok"] else r["copia"]["error"])
                if not r["copia"]["ok"]:
                    con.ejecutar("INSERT INTO {b}.error (ts, donde, detalle) VALUES (?, ?, ?)", (ahora.isoformat(timespec="seconds"), "respaldo copia", r["copia"]["error"][:4000]))
    except Exception as e:   # noqa: BLE001
        r["error"] = (r["error"] + " | no se pudo anotar en meta: %s" % e)[:400]
    return r


def correr_si_toca(base, carpeta, conservar=CONSERVAR, ahora=None, log=None, copia_dir=None):
    """Lo que llama el hilo de tareas: respalda si han pasado más de 23 h (y copia fuera de esta PC si hay carpeta). Devuelve el resultado o None."""
    ahora = ahora or datetime.now(TZ)
    if not debe_respaldar(base, ahora):
        return None
    r = respaldar(base, carpeta, conservar, ahora, copia_dir=copia_dir)
    if log:
        if r["ok"]:
            log.info("respaldo de %s: %s (%.1f MB, %.1f s)%s", base.base, os.path.basename(r["archivo"]), r["bytes"] / 1048576.0, r["segundos"],
                     ("; borrados: " + ", ".join(r["borrados"])) if r["borrados"] else "")
        else:
            log.error("RESPALDO FALLIDO de %s: %s", base.base, r["error"])
        if r.get("copia") is not None:
            if r["copia"]["ok"]:
                log.info("copia del respaldo fuera de esta PC: %s (%.1f MB comprimida, de %.1f MB)%s", r["copia"]["destino"], r["copia"]["bytes"] / 1048576.0,
                         r["copia"]["bytes_original"] / 1048576.0, ("; borradas: " + ", ".join(r["copia"]["borrados"])) if r["copia"]["borrados"] else "")
            else:
                log.error("COPIA DEL RESPALDO FALLIDA: %s", r["copia"]["error"])
    return r


def aviso_de(estado_meta):
    """El texto para la cola del WMS cuando el último intento falló; None si no hay nada que avisar."""
    err = (estado_meta or {}).get("respaldo_error") or ""
    if not err:
        return None
    ultimo = (estado_meta or {}).get("respaldo_ultimo") or ""
    return "Respaldo de la base fallido: %s.%s" % (err[:200], (" Último respaldo bueno: %s." % ultimo[:16].replace("T", " ")) if ultimo else " No hay ningún respaldo todavía.")


def main():
    from config import Config
    p = argparse.ArgumentParser(description="Respaldo de la base del servicio")
    p.add_argument("--ver", action="store_true")
    p.add_argument("--probar-copia", action="store_true", help="descomprime la última copia de afuera, la restaura en una base de paso, la compara y la borra")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg = Config()
    from config import exigir
    exigir(cfg, "respaldo")       # 11/11/2026: sin turnos/.env no respalda «la base por omisión» sin decirlo
    print("Base:", cfg.base.descripcion(), "· carpeta:", cfg.respaldo_dir, "· conservar:", cfg.respaldo_conservar)
    if a.probar_copia:
        if not cfg.respaldo_copia_dir:
            print("sin TURNOS_RESPALDO_COPIA_DIR en turnos/.env: no hay copia que probar")
            return 1
        r = probar_copia(cfg.base, cfg.respaldo_copia_dir, cfg.respaldo_dir)
        if not r["ok"]:
            print("FALLO:", r["error"])
            return 1
        ahora_hay = filas_por_tabla(cfg.base, cfg.base.base)
        iguales = sum(1 for t, n in r["restaurada"].items() if ahora_hay.get(t) == n)
        print("Copia: %s (%.1f MB comprimida; el .bak de adentro, %.1f MB)" % (r["copia"], r["bytes_copia"] / 1048576.0, r["bytes_bak"] / 1048576.0))
        print("Restaurada en %s y borrada después: %d tablas, %d filas, en %.1f s%s"
              % (RESTAURACION, r["tablas"], r["filas"], r["segundos"], ("; aviso: " + r["error"]) if r["error"] else ""))
        print("Contra la base de ahora: %d tablas con las mismas filas, %d con otras (lo que entró después del respaldo), %d que la copia no trae"
              % (iguales, sum(1 for t in r["restaurada"] if t in ahora_hay) - iguales, sum(1 for t in ahora_hay if t not in r["restaurada"])))
        return 0
    if not a.ver:
        r = respaldar(cfg.base, cfg.respaldo_dir, cfg.respaldo_conservar, copia_dir=cfg.respaldo_copia_dir or None)
        print("Resultado:", "OK %s (%.1f MB, %.1f s)" % (r["archivo"], r["bytes"] / 1048576.0, r["segundos"]) if r["ok"] else "FALLO " + r["error"])
        if r["borrados"]:
            print("Borrados:", ", ".join(r["borrados"]))
    e = estado(cfg.base)
    print("Último:", e["respaldo_ultimo"] or "—", "·", e["respaldo_archivo"] or "—", "· error:", e["respaldo_error"] or "ninguno")
    for ruta in archivos(cfg.base, cfg.respaldo_dir):
        print("  %s  %.1f MB" % (ruta.name, ruta.stat().st_size / 1048576.0))
    if cfg.respaldo_copia_dir:
        afuera = copias(cfg.base, cfg.respaldo_copia_dir)
        print("Copia fuera de esta PC: %s · %d de %d · %.1f MB" % (cfg.respaldo_copia_dir, len(afuera), COPIA_CONSERVAR, sum(p.stat().st_size for p in afuera) / 1048576.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
