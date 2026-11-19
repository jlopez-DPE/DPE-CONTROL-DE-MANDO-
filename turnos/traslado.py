# -*- coding: utf-8 -*-
"""
traslado.py - Llevar los datos de la base del servicio a otra instancia de SQL Server, también a una versión anterior (19/11/2026).

Un respaldo (.bak) solo se restaura en la misma versión de SQL Server o en una más nueva: el de la laptop (SQL Server 2025) no
entra en el servidor (2019). Por eso los datos viajan tabla por tabla con bcp en formato nativo, que no depende de la versión,
y el esquema se crea en el destino con preparar_base.py (los mismos scripts de turnos/sql).

    exportar(base, carpeta)   en el origen, con el servicio detenido: un archivo por tabla, el conteo, las sumas y el LEEME.
    revisar(base, carpeta)    en el destino: dice si se puede cargar. No escribe nada.
    cargar(base, carpeta)     en el destino: carga, valida y compara contra el origen. O entra todo, o la base queda como estaba.
    ensayar(base, carpeta)    en el origen: carga el paquete en una base de paso con la ordenación del servidor, compara y la borra.

Lo que se cuida (medido el 19/11/2026 contra la base real):
  - bit.version no viaja: en el destino ya la escribió preparar_base.py. El cargador exige los mismos scripts en los dos lados.
  - rec.motivo_diferencia nace con filas en el destino (las pone un script): se reemplazan por las del origen, no se duplican.
  - bcp in va con -E (conserva los números de identidad) y con -k: hay columnas que aceptan vacío y tienen valor por omisión
    (prueba_motivo, prueba_por, prueba_en) y sin -k el vacío se convertiría en ese valor.
  - bcp va siempre con -q: sin él, SQL Server rechaza la carga de las tablas que tienen un índice filtrado (error 1934).
  - bcp no comprueba las llaves foráneas al cargar: al final se vuelven a validar todas (WITH CHECK) y quedan «de confianza».
  - Los contadores de identidad quedan donde iban en el origen, aunque se hayan borrado las últimas filas: copia.cambio y
    turnos.cambios son secuencias que el WMS lee hacia adelante, y un número repetido le escondería un cambio.
  - La comparación no confía en bcp: cada tabla tiene su conteo y una huella (SHA-256) de su contenido, calculada igual en los
    dos lados con Python. Todo el texto de la base es Unicode (nvarchar): la ordenación de cada instancia no cambia lo guardado.

No guarda claves ni las escribe en ningún archivo. El paquete sí lleva datos confidenciales (la «sal», los códigos de puertas y
pantallas, datos de personas y fotos): no va por correo ni por chat.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from base_sql import ESQUEMAS, RE_NOMBRE, aplicar_esquema, conectar, crear_base, version_esquema   # noqa: E402

FORMATO = 1
TZ = timezone(timedelta(hours=-4), "AST")
NO_VIAJA = ("bit.version",)                       # ya está en el destino
SE_REEMPLAZA = ("rec.motivo_diferencia",)         # en el destino nace con filas: se cambian por las del origen
MANIFIESTO, CONTEO, SUMAS, LEEME = "MANIFIESTO.json", "CONTEO.txt", "SHA256SUMS.txt", "LEEME-TI.txt"
PROGRAMAS = ("traslado.py", "exportar_datos.py", "cargar_datos.py")
ENSAYO = "Recepcion_traslado_ensayo"              # la base de paso del ensayo (se borra al terminar)
ORDENACION_SERVIDOR = "Modern_Spanish_CI_AS"      # la del servidor de la empresa (dato de TI, 19/11/2026)
TIPOS_CON_HORA = ("datetimeoffset", "datetime2", "datetime", "smalldatetime", "time")     # se comparan como texto, con todos sus decimales
TIPOS_DESDE_2008 = {"nvarchar", "nchar", "varchar", "char", "int", "bigint", "smallint", "tinyint", "bit", "float", "real", "decimal", "numeric", "money",
                    "date", "datetime", "datetime2", "datetimeoffset", "smalldatetime", "time", "varbinary", "binary", "uniqueidentifier"}
TIPOS_SIN_SOPORTE = ("timestamp", "rowversion", "sql_variant", "xml", "geography", "geometry", "hierarchyid", "image", "text", "ntext")
RE_OBJETO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class NoSePuede(Exception):
    """Algo impide exportar o cargar. El mensaje dice qué es y qué hacer."""


# ── lo que hay en una base ─────────────────────────────────────────────────────
def motor(con):
    return con.uno("""SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(40)) AS version, CAST(SERVERPROPERTY('Edition') AS nvarchar(80)) AS edicion,
                             DB_NAME() AS base, CAST(DATABASEPROPERTYEX(DB_NAME(), 'Collation') AS nvarchar(80)) AS ordenacion,
                             CAST(DATABASEPROPERTYEX(DB_NAME(), 'Version') AS int) AS version_interna,
                             (SELECT CAST(compatibility_level AS int) FROM sys.databases WHERE name = DB_NAME()) AS compatibilidad""")


def catalogo(con):
    """
    Las tablas del servicio, con sus columnas y su identidad, en orden de carga (primero las que otras señalan con una llave
    foránea). Cada una: esquema, tabla, nombre («esquema.tabla»), columnas, identidad (o None) y madres.
    """
    if con.base.prefijo:
        raise NoSePuede("El traslado trabaja sobre una base entera, no sobre un prefijo de pruebas.")
    marcas = ",".join("?" * len(ESQUEMAS))
    tablas = {}
    for c in con.todos("""SELECT s.name AS esq, t.name AS tabla, c.name AS col, ty.name AS tipo, CAST(c.max_length AS int) AS largo, CAST(c.precision AS int) AS prec,
                                 CAST(c.scale AS int) AS escala, CAST(c.is_nullable AS int) AS nulo, CAST(c.is_identity AS int) AS identidad,
                                 CAST(c.is_computed AS int) AS calculada
                          FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id JOIN sys.columns c ON c.object_id = t.object_id
                          JOIN sys.types ty ON ty.user_type_id = c.user_type_id
                          WHERE t.is_ms_shipped = 0 AND s.name IN (%s) ORDER BY s.name, t.name, c.column_id""" % marcas, ESQUEMAS):
        nombre = "%s.%s" % (c["esq"], c["tabla"])
        if not RE_OBJETO.match(c["esq"]) or not RE_OBJETO.match(c["tabla"]) or not RE_OBJETO.match(c["col"]):
            raise NoSePuede("Un nombre con caracteres que el traslado no maneja: %s.%s" % (nombre, c["col"]))
        if c["calculada"] or c["tipo"] in TIPOS_SIN_SOPORTE:
            raise NoSePuede("La columna %s.%s es %s: el traslado no sabe llevarla. Hay que ampliar traslado.py antes de exportar."
                            % (nombre, c["col"], "calculada" if c["calculada"] else c["tipo"]))
        t = tablas.setdefault(nombre, {"esquema": c["esq"], "tabla": c["tabla"], "nombre": nombre, "columnas": [], "identidad": None, "madres": []})
        t["columnas"].append({k: c[k] for k in ("col", "tipo", "largo", "prec", "escala", "nulo", "identidad")})
    for i in con.todos("""SELECT s.name AS esq, t.name AS tabla, c.name AS col, CAST(c.last_value AS bigint) AS ultimo, CAST(c.seed_value AS bigint) AS semilla,
                                 CAST(c.increment_value AS bigint) AS paso
                          FROM sys.identity_columns c JOIN sys.tables t ON t.object_id = c.object_id JOIN sys.schemas s ON s.schema_id = t.schema_id
                          WHERE s.name IN (%s)""" % marcas, ESQUEMAS):
        tablas["%s.%s" % (i["esq"], i["tabla"])]["identidad"] = {"columna": i["col"], "ultimo": i["ultimo"], "semilla": i["semilla"], "paso": i["paso"]}
    for f in con.todos("""SELECT DISTINCT ps.name + '.' + pt.name AS hija, rs.name + '.' + rt.name AS madre
                          FROM sys.foreign_keys f JOIN sys.tables pt ON pt.object_id = f.parent_object_id JOIN sys.schemas ps ON ps.schema_id = pt.schema_id
                          JOIN sys.tables rt ON rt.object_id = f.referenced_object_id JOIN sys.schemas rs ON rs.schema_id = rt.schema_id"""):
        if f["hija"] in tablas and f["madre"] in tablas and f["hija"] != f["madre"]:
            tablas[f["hija"]]["madres"].append(f["madre"])
    # Las madres primero. Con un ciclo (hoy no hay) el resto va en orden alfabético: durante la carga las llaves no se comprueban.
    orden, puestas, faltan = [], set(), sorted(tablas)
    while faltan:
        listas = [n for n in faltan if all(m in puestas for m in tablas[n]["madres"])] or faltan[:1]
        for n in listas:
            orden.append(tablas[n])
            puestas.add(n)
        faltan = [n for n in faltan if n not in puestas]
    return orden


def tablas_de_fuera(con):
    """Tablas de usuario que no son de los esquemas del servicio: no viajan, y conviene saber que existen."""
    marcas = ",".join("?" * len(ESQUEMAS))
    return [r["n"] for r in con.todos("""SELECT s.name + '.' + t.name AS n FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
                                         WHERE t.is_ms_shipped = 0 AND s.name NOT IN (%s) ORDER BY 1""" % marcas, ESQUEMAS)]


def repetidos_con(con, ordenacion):
    """
    Los índices únicos que tendrían valores repetidos si su texto se comparara con otra ordenación (lista vacía: ninguno).
    Dos textos distintos para una ordenación pueden ser iguales para otra, y entonces la carga chocaría con el índice.
    """
    if not re.fullmatch(r"[A-Za-z0-9_]+", ordenacion or ""):
        raise ValueError("ordenación no válida: %s" % ordenacion)
    marcas = ",".join("?" * len(ESQUEMAS))
    chocan = []
    for u in con.todos("""SELECT s.name AS esq, t.name AS tabla, i.name AS indice, i.index_id AS id, ISNULL(i.filter_definition, '') AS filtro
                          FROM sys.indexes i JOIN sys.tables t ON t.object_id = i.object_id JOIN sys.schemas s ON s.schema_id = t.schema_id
                          WHERE i.is_unique = 1 AND t.is_ms_shipped = 0 AND s.name IN (%s)""" % marcas, ESQUEMAS):
        objeto = "[%s].[%s]" % (u["esq"], u["tabla"])
        cols = con.todos("""SELECT c.name AS col, CASE WHEN c.collation_name IS NULL THEN 0 ELSE 1 END AS texto
                            FROM sys.index_columns ic JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
                            WHERE ic.object_id = OBJECT_ID(?) AND ic.index_id = ? AND ic.is_included_column = 0 ORDER BY ic.key_ordinal""", (objeto, u["id"]))
        if not any(c["texto"] for c in cols):
            continue
        llaves = ", ".join(("[%s] COLLATE %s" % (c["col"], ordenacion)) if c["texto"] else "[%s]" % c["col"] for c in cols)
        donde = (" WHERE " + u["filtro"]) if u["filtro"] else ""
        if con.escalar("SELECT COUNT(*) FROM (SELECT 1 AS x FROM %s%s GROUP BY %s HAVING COUNT(*) > 1) q" % (objeto, donde, llaves)):
            chocan.append("%s.%s (%s)" % (u["esq"], u["tabla"], u["indice"]))
    return chocan


def _objeto(t):
    return "[%s].[%s]" % (t["esquema"], t["tabla"])


def filas_de(con, t):
    return int(con.escalar("SELECT COUNT_BIG(*) FROM %s" % _objeto(t)))


def _valor(v):
    """Un valor, escrito siempre igual: el tipo, el largo cuando hace falta y el contenido."""
    if v is None:
        return b"N;"
    if isinstance(v, bool):
        return b"b1;" if v else b"b0;"
    if isinstance(v, int):
        return b"i%d;" % v
    if isinstance(v, float):
        return ("f%r;" % v).encode("ascii")
    if isinstance(v, str):
        d = v.encode("utf-8", "surrogatepass")
        return b"s%d:" % len(d) + d + b";"
    if isinstance(v, (bytes, bytearray, memoryview)):
        d = bytes(v)
        return b"x%d:" % len(d) + d + b";"
    if isinstance(v, (date, datetime)):
        return ("t%s;" % v.isoformat()).encode("ascii")
    if isinstance(v, Decimal):
        return ("d%s;" % v).encode("ascii")
    raise NoSePuede("Un tipo de dato que la huella no conoce: %s" % type(v).__name__)


def huella(con, t):
    """
    (filas, huella) de una tabla. La huella es un SHA-256 de las huellas de sus filas, ordenadas: no depende del orden en que
    SQL Server las devuelva ni de la ordenación de la base. Las fechas con hora se leen como texto, con sus siete decimales.
    """
    columnas = ", ".join(("CONVERT(nvarchar(40), [%s], 121)" % c["col"]) if c["tipo"] in TIPOS_CON_HORA else "[%s]" % c["col"] for c in t["columnas"])
    pesada = any(c["largo"] == -1 for c in t["columnas"])              # fotos y textos largos: de pocas en pocas
    cur = con.cursor("SELECT %s FROM %s" % (columnas, _objeto(t)))
    filas = []
    while True:
        bloque = cur.fetchmany(4 if pesada else 500)
        if not bloque:
            break
        filas.extend(hashlib.sha256(b"".join(_valor(v) for v in f)).digest() for f in bloque)
    cur.close()
    filas.sort()
    h = hashlib.sha256(("|".join("%s:%s" % (c["col"], c["tipo"]) for c in t["columnas"]) + "\n").encode("utf-8"))
    for d in filas:
        h.update(d)
    return len(filas), h.hexdigest()


def sha256_de(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


# ── el servicio tiene que estar detenido ───────────────────────────────────────
def servicio_detenido(base, para):
    """Toma el candado del servicio sobre esa base (así tampoco arranca a mitad) o dice que está encendido."""
    from instancia import quien, tomar
    c = tomar("servicio", base)
    if c is None:
        q = quien("servicio", base) or {}
        desde = str(q.get("desde") or "")
        detalle = (" (PID %s%s)" % (q["pid"], (", desde las %s del %s/%s" % (desde[11:16], desde[8:10], desde[5:7])) if len(desde) >= 16 else "")) if q.get("pid") else ""
        raise NoSePuede("El servicio de turnos está encendido sobre la base %s%s: deténgalo antes de %s." % (base.base, detalle, para))
    return c


# ── bcp ────────────────────────────────────────────────────────────────────────
def bcp_exe():
    ruta = shutil.which("bcp")
    if not ruta:
        raise NoSePuede("No encuentro bcp.exe en el PATH. Viene con SQL Server (…\\Client SDK\\ODBC\\…\\Tools\\Binn) o con "
                        "«Microsoft Command Line Utilities for SQL Server».")
    ayuda = subprocess.run([ruta, "-?"], capture_output=True).stdout.decode("latin-1", "replace")
    version = re.search(r"Version:\s*([0-9.]+)", subprocess.run([ruta, "-v"], capture_output=True).stdout.decode("latin-1", "replace"))
    # El bcp del ODBC 18 cifra siempre y rechaza el certificado propio de la instancia si no se le dice -u (el servicio entra con
    # TrustServerCertificate=yes por lo mismo). Los anteriores no conocen esa opción.
    return {"ruta": ruta, "version": version.group(1) if version else "?", "confia": bool(re.search(r"\[-u\s+trust", ayuda, re.I))}


def bcp(herramienta, base, t, sentido, archivo, opciones=()):
    """Corre bcp sobre una tabla. Devuelve (código de salida, lo que dijo). La clave, si la hay, nunca se imprime."""
    # -q siempre: bcp entra con QUOTED_IDENTIFIER apagado, y así SQL Server rechaza cualquier INSERT en una tabla con un índice
    # filtrado (error 1934). Hay cinco (id.vinculo, rec.recepcion, rec.conteo, rec.documento): lo encontró el ensayo del 19/11.
    orden = [herramienta["ruta"], "%s.%s" % (t["esquema"], t["tabla"]), sentido, str(archivo), "-q", "-S", base.servidor, "-d", base.base] + list(opciones)
    # Con usuario de SQL la clave va en la línea de órdenes (bcp no la acepta de otra forma): la ve quien liste los procesos de
    # esta máquina mientras dura. Con la sesión de Windows (-T), que es como entra el servicio por omisión, no hay clave.
    orden += ["-U", base.usuario, "-P", base.clave] if base.usuario else ["-T"]
    if herramienta["confia"]:
        orden.append("-u")
    r = subprocess.run(orden, capture_output=True)
    return r.returncode, (r.stdout + r.stderr).decode("cp850", "replace").strip()


def _resumen_bcp(texto):
    lineas = [l.strip() for l in texto.splitlines() if l.strip()]
    return " / ".join(lineas[-4:])[:400]


# ── exportar ───────────────────────────────────────────────────────────────────
def carpeta_por_omision(base, ahora=None):
    return AQUI / "datos" / "traslado" / ("%s_%s" % (base.base, (ahora or datetime.now(TZ)).strftime("%Y%m%d_%H%M%S")))


def exportar(base, carpeta, ahora=None, log=print, ordenacion_destino=ORDENACION_SERVIDOR):
    """
    Deja en `carpeta` el paquete completo: datos/<esquema>.<tabla>.dat (bcp nativo), MANIFIESTO.json, CONTEO.txt,
    programa/ (los tres .py), LEEME-TI.txt y SHA256SUMS.txt. Con el servicio detenido. Devuelve el manifiesto.
    """
    carpeta = Path(carpeta)
    if carpeta.exists() and any(carpeta.iterdir()):
        raise NoSePuede("La carpeta ya tiene archivos: %s. El paquete se arma en una carpeta nueva." % carpeta)
    ahora = ahora or datetime.now(TZ)
    herramienta = bcp_exe()
    candado = servicio_detenido(base, "exportar")
    try:
        with conectar(base) as con:
            origen = motor(con)
            tablas = catalogo(con)
            fuera = tablas_de_fuera(con)
            chocan = repetidos_con(con, ordenacion_destino)
            antes = {t["nombre"]: huella(con, t) for t in tablas}
        scripts = version_esquema(base)
        (carpeta / "datos").mkdir(parents=True, exist_ok=True)
        for t in tablas:
            if t["nombre"] in NO_VIAJA:
                continue
            archivo = carpeta / "datos" / (t["nombre"] + ".dat")
            codigo, dicho = bcp(herramienta, base, t, "out", archivo, ["-n"])
            if codigo != 0 or not archivo.is_file():
                raise NoSePuede("bcp no pudo exportar %s (salida %s): %s" % (t["nombre"], codigo, _resumen_bcp(dicho)))
            log("  %-28s %6d filas  %10d bytes" % (t["nombre"], antes[t["nombre"]][0], archivo.stat().st_size))
        with conectar(base) as con:
            tablas = catalogo(con)                                   # otra vez: los contadores de identidad, al terminar
            despues = {t["nombre"]: huella(con, t) for t in tablas}
        if despues != antes:
            cambiadas = sorted(n for n in antes if despues.get(n) != antes[n])
            raise NoSePuede("La base cambió mientras se exportaba (%s). El paquete no sirve: detenga todo lo que escriba en ella y exporte otra vez."
                            % ", ".join(cambiadas[:6]))
    finally:
        candado.soltar()

    lista = []
    for t in tablas:
        viaja = t["nombre"] not in NO_VIAJA
        archivo = carpeta / "datos" / (t["nombre"] + ".dat")
        lista.append({"nombre": t["nombre"], "esquema": t["esquema"], "tabla": t["tabla"], "filas": despues[t["nombre"]][0], "huella": despues[t["nombre"]][1],
                      "viaja": viaja, "carga": ("no viaja" if not viaja else "reemplaza" if t["nombre"] in SE_REEMPLAZA else "tabla vacía"),
                      "archivo": ("datos/" + archivo.name) if viaja else None, "bytes": archivo.stat().st_size if viaja else None,
                      "sha256": sha256_de(archivo) if viaja else None, "columnas": t["columnas"], "identidad": t["identidad"], "madres": t["madres"]})
    tipos = sorted({c["tipo"] for t in tablas for c in t["columnas"]})
    manifiesto = {"formato": FORMATO, "hecho": ahora.isoformat(timespec="seconds"), "origen": origen, "scripts": scripts,
                  "bcp": {"version": herramienta["version"], "exportar": "out -n -q", "cargar": "in -n -E -k -q"},
                  "filas_origen": sum(x["filas"] for x in lista), "filas_que_viajan": sum(x["filas"] for x in lista if x["viaja"]),
                  "tipos": tipos, "texto_no_unicode": sorted("%s.%s" % (t["nombre"], c["col"]) for t in tablas for c in t["columnas"] if c["tipo"] in ("varchar", "char")),
                  "ordenacion_destino": {"nombre": ordenacion_destino, "indices_unicos_con_repetidos": chocan},
                  "tablas_de_fuera": fuera, "tablas": lista}
    (carpeta / MANIFIESTO).write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
    (carpeta / CONTEO).write_text(texto_conteo(manifiesto), encoding="utf-8")
    (carpeta / "programa").mkdir(exist_ok=True)
    for p in PROGRAMAS:
        shutil.copyfile(AQUI / p, carpeta / "programa" / p)
    (carpeta / LEEME).write_text(texto_leeme(manifiesto), encoding="utf-8")
    escribir_sumas(carpeta)
    return manifiesto


def escribir_sumas(carpeta):
    """
    SHA256SUMS.txt: la suma de cada archivo del paquete (menos la del propio archivo de sumas), en el formato de «sha256sum -c».
    Con fin de línea simple (LF): con el de Windows (CRLF), sha256sum busca archivos con un retorno de carro pegado al nombre.
    """
    carpeta = Path(carpeta)
    sumas = ["%s  %s" % (sha256_de(f), f.relative_to(carpeta).as_posix()) for f in sorted(carpeta.rglob("*")) if f.is_file() and f.name != SUMAS]
    with open(carpeta / SUMAS, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(sumas) + "\n")


def anotar_ensayo(carpeta, r, hecho=None):
    """Deja en el paquete ENSAYO.txt con el resultado del ensayo de carga, y rehace las sumas."""
    hecho = hecho or datetime.now(TZ)
    bien = bool(r.get("ok") and r.get("iguales") and not r.get("sin_confianza"))
    lineas = ["ENSAYO DE CARGA, hecho en el origen el %s" % hecho.isoformat(timespec="seconds"), "",
              "Se cargó este paquete con cargar_datos.py en una base de paso de la misma instancia del origen (%s)," % r.get("motor", "?"),
              "creada de cero con la ordenación %s y los scripts de turnos\\sql, y después se borró." % r.get("ordenacion", "?"), "",
              "Resultado: %s" % ("TODO IGUAL AL ORIGEN" if bien else "NO QUEDÓ IGUAL: este paquete no se entrega"),
              "  tablas cargadas: %s" % r.get("tablas"), "  filas cargadas: %s" % r.get("filas"),
              "  tablas con contenido distinto al de la base de origen: %s" % (", ".join(r.get("distintas") or []) or "ninguna"),
              "  llaves foráneas apagadas o sin validar al terminar: %s" % (", ".join(r.get("sin_confianza") or []) or "ninguna")]
    lineas += ["  problema: " + p for p in r.get("problemas") or []]
    lineas += ["", "Lo que este ensayo no prueba: la instancia del origen es de una versión más nueva que la del servidor. La primera",
               "carga en la versión del servidor es la que se haga allá; el cargador compara cada tabla contra el origen y lo dice.", ""]
    (Path(carpeta) / "ENSAYO.txt").write_text("\n".join(lineas), encoding="utf-8")
    escribir_sumas(carpeta)
    return bien


def texto_conteo(m):
    ancho = max(len(t["nombre"]) for t in m["tablas"])
    lineas = ["Filas por tabla en el origen (%s, %s)" % (m["origen"]["base"], m["hecho"]), ""]
    for t in sorted(m["tablas"], key=lambda x: x["nombre"]):
        lineas.append("%-*s = %d%s" % (ancho, t["nombre"], t["filas"], "" if t["viaja"] else "   (no viaja: ya está en el destino)"))
    lineas += ["", "Tablas: %d" % len(m["tablas"]), "Filas en total: %d" % m["filas_origen"], "Filas que viajan: %d" % m["filas_que_viajan"], ""]
    return "\n".join(lineas)


def texto_leeme(m):
    o = m["origen"]
    binarios = sum(t["bytes"] or 0 for t in m["tablas"])
    reemplaza = ", ".join(SE_REEMPLAZA)
    return """DATOS DE LA BASE DEL SERVICIO DE RECEPCIÓN, PARA CARGARLOS EN OTRA INSTANCIA
Paquete hecho el {hecho}

CONFIDENCIAL. Lleva la «sal» de las huellas, los códigos de las puertas y de las pantallas, datos de personas (usuarios del
WMS, chats de Telegram) y fotos de facturas y conduces. Se entrega en una memoria USB; no va por correo ni por chat. No lleva
contraseñas ni el token del bot (esos viven en los .env).


1. QUÉ ES

Los datos de la base {base}, tabla por tabla, en el formato nativo de bcp. Sirve para cargarlos en una instancia de SQL Server
de una versión anterior a la del origen, donde un respaldo (.bak) no se puede restaurar.

  Origen: SQL Server {version} ({edicion}), versión interna de la base {interna}, compatibilidad {compat}, ordenación {orden}.
  Tablas: {ntablas}. Filas en total: {filas}. Viajan {viajan} filas en {narchivos} archivos ({mb:.1f} MB).
  Tomado con el servicio detenido. La base no cambió mientras se exportaba (se comprobó al terminar).
  Scripts del esquema en bit.version: {nscripts} (del {primero} al {ultimo}).


2. QUÉ TRAE

  datos\\<esquema>.<tabla>.dat   un archivo por tabla, de «bcp <esquema>.<tabla> out <archivo> -n».
  MANIFIESTO.json               lo que el cargador compara: scripts, columnas, filas, contadores de identidad y huellas.
  CONTEO.txt                    esquema.tabla = filas, del origen.
  SHA256SUMS.txt                la suma SHA-256 de cada archivo del paquete.
  programa\\                     traslado.py, cargar_datos.py y exportar_datos.py.
  ENSAYO.txt                    si se ensayó la carga en el origen, su resultado.
  LEEME-TI.txt                  este archivo.

bit.version no viaja: ya la escribió preparar_base.py en el destino, y el cargador no la toca.


3. ANTES DE CARGAR

  a. La base de destino creada con turnos\\preparar_base.py, con los mismos {nscripts} scripts, y con sus tablas vacías.
     Solo pueden tener filas bit.version y {reemplaza}.
  b. El servicio detenido en el destino.
  c. bcp.exe en el PATH de quien carga (viene con SQL Server).
  d. La cuenta que carga necesita ser db_owner de la base (apaga y valida llaves foráneas y ajusta contadores).
  e. Copiar los tres archivos de programa\\ a la carpeta turnos\\ del proyecto instalado.


4. CÓMO SE CARGA

Desde la carpeta del proyecto, con el Python del servicio:

  turnos\\.venv\\Scripts\\python turnos\\cargar_datos.py <carpeta de este paquete>
      Solo revisa y no escribe nada: sumas SHA-256, mismos scripts, mismas tablas y columnas, tablas vacías, servicio detenido.

  turnos\\.venv\\Scripts\\python turnos\\cargar_datos.py <carpeta de este paquete> --cargar
      Carga. Termina con 0 si todo quedó igual al origen, y con 1 si no.

El cargador usa la base y la forma de entrar de turnos\\.env (la misma del servicio).

Lo que hace al cargar, en este orden:
  1. Repite la revisión.
  2. Apaga la comprobación de las llaves foráneas.
  3. Borra las filas de {reemplaza} (las que puso el script del esquema) para poner las del origen: no se duplican.
  4. Carga cada tabla con «bcp in -n -E -k -q»: -E conserva los números de identidad; -k conserva los vacíos (sin -k, las
     columnas con valor por omisión recibirían ese valor en lugar del vacío); y -q hace falta porque hay tablas con índices
     filtrados (sin -q, SQL Server rechaza la carga con el error 1934, «QUOTED_IDENTIFIER»).
  5. Deja cada contador de identidad donde iba en el origen.
  6. Vuelve a validar todas las llaves foráneas (WITH CHECK): quedan activas y de confianza.
  7. Compara, tabla por tabla, las filas y la huella del contenido contra el MANIFIESTO, y comprueba que bit.version no cambió.

Si algo falla en cualquier paso, deshace lo cargado: la base queda como estaba antes de empezar (las tablas vacías y
{reemplaza} con las filas que tenía). Dice qué tabla falló y lo que respondió bcp.


5. DESPUÉS DE CARGAR

  - turnos.meta trae la clave telegram_offset del bot de la laptop. Si el servidor usa otro bot, hay que vaciarla antes de
    arrancar el servicio (el número del bot viejo puede hacer que el nuevo no lea nada):
        UPDATE turnos.meta SET valor = '' WHERE clave = 'telegram_offset';
  - turnos.meta trae también las claves respaldo_*, que describen el último respaldo hecho en la laptop.
  - Con «turnos\\.venv\\Scripts\\python turnos\\preparar_base.py --ver» se ven los scripts y las filas por tabla.


6. PARA REPETIRLO EL DÍA DEL CAMBIO

  En la laptop, con el servicio detenido:
      turnos\\.venv\\Scripts\\python turnos\\exportar_datos.py --ensayo --zip
  (exporta, ensaya la carga en una base de paso con la ordenación del servidor, la compara y la borra, y deja el .zip).

  En el servidor, con la base recién creada por preparar_base.py y el servicio detenido: los dos pasos del punto 4.


7. LO QUE SE COMPROBÓ EN EL ORIGEN AL EXPORTAR

{comprobado}
  - Si el paquete trae ENSAYO.txt, ahí está el resultado del ensayo de carga hecho en el origen.
""".format(hecho=m["hecho"], base=o["base"], version=o["version"], edicion=o["edicion"], interna=o["version_interna"], compat=o["compatibilidad"],
           orden=o["ordenacion"], ntablas=len(m["tablas"]), filas=m["filas_origen"], viajan=m["filas_que_viajan"],
           narchivos=sum(1 for t in m["tablas"] if t["viaja"]), mb=binarios / 1048576, nscripts=len(m["scripts"]),
           primero=m["scripts"][0] if m["scripts"] else "-", ultimo=m["scripts"][-1] if m["scripts"] else "-", reemplaza=reemplaza,
           comprobado="\n".join(_comprobado(m)))


def _comprobado(m):
    """Las líneas del punto 7 del LEEME: solo lo que el exportador midió en esta corrida."""
    lineas = []
    if m["texto_no_unicode"]:
        lineas.append("  - OJO: hay columnas de texto que no son Unicode (%s). Su contenido depende de la página de códigos de cada\n"
                      "    ordenación: conviene comprobar que las dos instancias usan la misma." % ", ".join(m["texto_no_unicode"][:8]))
    else:
        lineas.append("  - Todo el texto de la base es Unicode (nvarchar): la página de códigos no interviene y la ordenación de cada instancia\n"
                      "    no cambia lo guardado. Con otra ordenación solo cambia el orden alfabético de las listas.")
    od = m["ordenacion_destino"]
    if od["indices_unicos_con_repetidos"]:
        lineas.append("  - OJO: con la ordenación %s estos índices únicos tendrían valores repetidos y la carga chocaría: %s."
                      % (od["nombre"], ", ".join(od["indices_unicos_con_repetidos"])))
    else:
        lineas.append("  - Ningún índice único tendría valores repetidos con la ordenación %s." % od["nombre"])
    nuevos = sorted(set(m["tipos"]) - TIPOS_DESDE_2008)
    if nuevos:
        lineas.append("  - OJO: tipos de columna que hay que confirmar en la versión del destino: %s." % ", ".join(nuevos))
    else:
        lineas.append("  - Los tipos de columna de la base (%s) existen desde SQL Server 2008." % ", ".join(m["tipos"]))
    if m["tablas_de_fuera"]:
        lineas.append("  - OJO: hay tablas fuera de los esquemas del servicio, que no viajan: %s." % ", ".join(m["tablas_de_fuera"][:8]))
    return lineas


def comprimir(carpeta):
    """<carpeta>.zip, con la carpeta adentro. Devuelve la ruta."""
    carpeta = Path(carpeta)
    destino = carpeta.with_name(carpeta.name + ".zip")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(carpeta.rglob("*")):
            if f.is_file():
                z.write(f, (Path(carpeta.name) / f.relative_to(carpeta)).as_posix())
    return destino


# ── revisar (en el destino, sin escribir) ──────────────────────────────────────
def leer_paquete(carpeta):
    """(manifiesto, problemas): lee el MANIFIESTO y comprueba cada archivo contra SHA256SUMS.txt."""
    carpeta = Path(carpeta)
    problemas = []
    if not (carpeta / MANIFIESTO).is_file() or not (carpeta / SUMAS).is_file():
        return None, ["En %s no están %s y %s: no es la carpeta de un paquete." % (carpeta, MANIFIESTO, SUMAS)]
    esperadas = {}
    for linea in (carpeta / SUMAS).read_text(encoding="utf-8").splitlines():
        if linea.strip():
            suma, _, ruta = linea.partition("  ")
            esperadas[ruta.strip()] = suma.strip().lower()
    for ruta, suma in sorted(esperadas.items()):
        f = carpeta / ruta
        if not f.is_file():
            problemas.append("Falta el archivo %s." % ruta)
        elif sha256_de(f) != suma:
            problemas.append("El archivo %s no es el que salió del origen (su suma SHA-256 no coincide)." % ruta)
    sobran = [f.relative_to(carpeta).as_posix() for f in (carpeta / "datos").glob("*") if f.relative_to(carpeta).as_posix() not in esperadas] if (carpeta / "datos").is_dir() else []
    if sobran:
        problemas.append("Hay archivos en datos\\ que no están en %s: %s." % (SUMAS, ", ".join(sobran[:5])))
    try:
        m = json.loads((carpeta / MANIFIESTO).read_text(encoding="utf-8"))
    except ValueError:
        return None, problemas + ["%s no se puede leer." % MANIFIESTO]
    if m.get("formato") != FORMATO:
        problemas.append("El paquete es del formato %s y este programa entiende el %s." % (m.get("formato"), FORMATO))
    for t in m.get("tablas", []):
        if t["viaja"] and (carpeta / t["archivo"]).is_file() and esperadas.get(t["archivo"]) != t["sha256"]:
            problemas.append("La suma de %s en el MANIFIESTO no es la de %s." % (t["archivo"], SUMAS))
    return m, problemas


def revisar(base, carpeta, con_candado=True):
    """
    ¿Se puede cargar este paquete en esta base? No escribe nada. Devuelve {"ok", "problemas", "avisos", "manifiesto", "destino"}.
    """
    m, problemas = leer_paquete(carpeta)
    avisos = []
    r = {"ok": False, "problemas": problemas, "avisos": avisos, "manifiesto": m, "destino": None}
    if m is None:
        return r
    try:
        herramienta = bcp_exe()
        avisos.append("bcp %s (el paquete se hizo con bcp %s)." % (herramienta["version"], m["bcp"]["version"]))
    except NoSePuede as e:
        problemas.append(str(e))
    try:
        scripts = version_esquema(base)
        with conectar(base) as con:
            destino = motor(con)
            tablas = {t["nombre"]: t for t in catalogo(con)}
            filas = {n: filas_de(con, t) for n, t in tablas.items()}
            otras = con.todos("""SELECT ISNULL(NULLIF(program_name, ''), '(sin nombre)') AS programa, COUNT(*) AS n FROM sys.dm_exec_sessions
                                 WHERE database_id = DB_ID() AND session_id <> @@SPID AND is_user_process = 1 GROUP BY program_name""")
    except NoSePuede as e:
        problemas.append(str(e))
        return r
    except Exception as e:   # noqa: BLE001
        problemas.append("No se pudo leer la base de destino (%s): %s" % (base.descripcion(), str(e).splitlines()[0][:200]))
        return r
    r["destino"] = destino
    avisos.append("Destino: %s · SQL Server %s · ordenación %s · compatibilidad %s." % (base.descripcion(), destino["version"], destino["ordenacion"], destino["compatibilidad"]))
    if destino["ordenacion"] != m["origen"]["ordenacion"]:
        if m.get("texto_no_unicode"):
            avisos.append("OJO: la ordenación del origen es %s y hay columnas de texto que no son Unicode (%s): conviene comprobar que las dos usan la misma página de códigos."
                          % (m["origen"]["ordenacion"], ", ".join(m["texto_no_unicode"][:6])))
        else:
            avisos.append("La ordenación del origen es %s: todo el texto es Unicode, así que lo guardado no cambia." % m["origen"]["ordenacion"])
    if set(scripts) != set(m["scripts"]):
        faltan, sobran = sorted(set(m["scripts"]) - set(scripts)), sorted(set(scripts) - set(m["scripts"]))
        problemas.append("El esquema no es el mismo. Scripts que el origen tiene y aquí faltan: %s. Scripts que aquí hay y el origen no tiene: %s."
                         % (", ".join(faltan) or "ninguno", ", ".join(sobran) or "ninguno"))
    del_paquete = {t["nombre"]: t for t in m["tablas"]}
    if set(del_paquete) != set(tablas):
        problemas.append("Las tablas no son las mismas. Solo en el origen: %s. Solo aquí: %s."
                         % (", ".join(sorted(set(del_paquete) - set(tablas))) or "ninguna", ", ".join(sorted(set(tablas) - set(del_paquete))) or "ninguna"))
    for n in sorted(set(del_paquete) & set(tablas)):
        if del_paquete[n]["columnas"] != tablas[n]["columnas"]:
            problemas.append("Las columnas de %s no son las mismas que en el origen." % n)
        if n not in NO_VIAJA and n not in SE_REEMPLAZA and filas[n]:
            problemas.append("%s ya tiene %d filas: el cargador solo trabaja sobre tablas vacías (una base recién creada con preparar_base.py)." % (n, filas[n]))
    for n in SE_REEMPLAZA:
        if filas.get(n):
            avisos.append("%s tiene %d filas: se reemplazan por las %d del origen." % (n, filas[n], del_paquete.get(n, {}).get("filas", 0)))
    if otras:
        avisos.append("Hay otras sesiones abiertas en la base: %s." % ", ".join("%s (%d)" % (o["programa"], o["n"]) for o in otras))
    if con_candado:
        try:
            servicio_detenido(base, "cargar").soltar()
        except NoSePuede as e:
            problemas.append(str(e))
    r["ok"] = not problemas
    return r


# ── cargar ─────────────────────────────────────────────────────────────────────
def _restricciones(con, tablas, encender):
    for t in tablas:
        con.ejecutar("ALTER TABLE %s %s CONSTRAINT ALL" % (_objeto(t), "WITH CHECK CHECK" if encender else "NOCHECK"))


def _sin_confianza(con):
    return [r["n"] for r in con.todos("""SELECT SCHEMA_NAME(t.schema_id) + '.' + t.name + ' (' + f.name + ')' AS n FROM sys.foreign_keys f
                                         JOIN sys.tables t ON t.object_id = f.parent_object_id WHERE f.is_not_trusted = 1 OR f.is_disabled = 1
                                         UNION ALL
                                         SELECT SCHEMA_NAME(t.schema_id) + '.' + t.name + ' (' + c.name + ')' FROM sys.check_constraints c
                                         JOIN sys.tables t ON t.object_id = c.parent_object_id WHERE c.is_not_trusted = 1 OR c.is_disabled = 1""")]


def _ultimo_identidad(con, t):
    return con.escalar("SELECT CAST(last_value AS bigint) FROM sys.identity_columns WHERE object_id = OBJECT_ID(?)", (_objeto(t),))


def _vaciar(con, t):
    """Borra las filas de una tabla, también si un disparador lo impide (bit.movimiento solo deja agregar): se apaga y se vuelve a encender."""
    disparadores = [r["nombre"] for r in con.todos("SELECT name AS nombre FROM sys.triggers WHERE parent_id = OBJECT_ID(?) AND is_disabled = 0", (_objeto(t),))]
    for d in disparadores:
        con.ejecutar("DISABLE TRIGGER [%s].[%s] ON %s" % (t["esquema"], d, _objeto(t)))
    try:
        con.ejecutar("DELETE FROM %s" % _objeto(t))
    finally:
        for d in disparadores:
            con.ejecutar("ENABLE TRIGGER [%s].[%s] ON %s" % (t["esquema"], d, _objeto(t)))


def _deshacer(con, herramienta, base, tablas, tocadas, guardadas, identidad_antes, con_filas, sembradas, log):
    """Deja la base como estaba antes de cargar: vacía lo cargado, devuelve las filas reemplazadas y los contadores."""
    errores = []
    for t in reversed(tocadas):
        try:
            _vaciar(con, t)
            if t["nombre"] in guardadas and guardadas[t["nombre"]].stat().st_size:
                codigo, dicho = bcp(herramienta, base, t, "in", guardadas[t["nombre"]], ["-n", "-E", "-k"])
                if codigo != 0:
                    errores.append("%s: no se pudieron devolver sus filas (%s)" % (t["nombre"], _resumen_bcp(dicho)))
            if t["identidad"]:
                # El contador vuelve a donde estaba. SQL Server trata distinto a la tabla que nunca recibió una fila: ahí la
                # primera fila recibe el valor mismo; en las demás, el valor más el paso.
                previo, i = identidad_antes.get(t["nombre"]), t["identidad"]
                valor = previo
                if previo is None and t["nombre"] in con_filas:           # se usó por primera vez en esta carga: la próxima, la semilla
                    valor = i["semilla"] - i["paso"]
                elif previo is None and t["nombre"] in sembradas:         # sigue sin uso, pero se le movió el contador
                    valor = i["semilla"]
                if valor is not None:
                    con.ejecutar_largo("DBCC CHECKIDENT ('%s', RESEED, %d)" % (_objeto(t), valor))
        except Exception as e:   # noqa: BLE001
            errores.append("%s: %s" % (t["nombre"], str(e).splitlines()[0][:200]))
    try:
        _restricciones(con, tablas, True)
    except Exception as e:   # noqa: BLE001
        errores.append("llaves foráneas: %s" % str(e).splitlines()[0][:200])
    for e in errores:
        log("  AL DESHACER: " + e)
    return errores


def cargar(base, carpeta, log=print):
    """
    Carga el paquete en la base (ver el orden en el LEEME). Devuelve {"ok", "problemas", "avisos", "tablas", "filas", "deshecho"}.
    Si algo falla, deshace lo cargado y lo dice en "problemas".
    """
    carpeta = Path(carpeta)
    r = revisar(base, carpeta, con_candado=False)
    salida = {"ok": False, "problemas": list(r["problemas"]), "avisos": list(r["avisos"]), "tablas": 0, "filas": 0, "deshecho": False}
    if not r["ok"]:
        return salida
    m = r["manifiesto"]
    try:
        candado = servicio_detenido(base, "cargar")
    except NoSePuede as e:
        salida["problemas"].append(str(e))
        return salida
    herramienta = bcp_exe()
    del_paquete = {t["nombre"]: t for t in m["tablas"]}
    trabajo = Path(tempfile.mkdtemp(prefix="traslado_"))
    tocadas, guardadas, identidad_antes, con_filas, sembradas = [], {}, {}, set(), set()
    try:
        with conectar(base) as con:
            tablas = catalogo(con)
            por_nombre = {t["nombre"]: t for t in tablas}
            version_antes = {n: huella(con, por_nombre[n]) for n in NO_VIAJA if n in por_nombre}
            identidad_antes = {t["nombre"]: t["identidad"]["ultimo"] for t in tablas if t["identidad"]}
            try:
                _restricciones(con, tablas, False)
                for n in SE_REEMPLAZA:                                # sus filas de arranque, guardadas con bcp por si hay que devolverlas
                    if n in por_nombre:
                        guardadas[n] = trabajo / (n + ".antes.dat")
                        codigo, dicho = bcp(herramienta, base, por_nombre[n], "out", guardadas[n], ["-n"])
                        if codigo != 0:
                            raise NoSePuede("bcp no pudo guardar las filas de %s antes de reemplazarlas: %s" % (n, _resumen_bcp(dicho)))
                        tocadas.append(por_nombre[n])
                        _vaciar(con, por_nombre[n])
                for t in tablas:
                    p = del_paquete[t["nombre"]]
                    if not p["viaja"]:
                        continue
                    if t not in tocadas:
                        tocadas.append(t)
                    if p["filas"]:
                        con_filas.add(t["nombre"])
                        errores = trabajo / (t["nombre"] + ".errores.txt")
                        codigo, dicho = bcp(herramienta, base, t, "in", carpeta / p["archivo"], ["-n", "-E", "-k", "-m", "1", "-e", str(errores)])
                        if codigo != 0 or (errores.is_file() and errores.stat().st_size):
                            raise NoSePuede("bcp no pudo cargar %s (salida %s): %s" % (t["nombre"], codigo, _resumen_bcp(dicho)))
                    n = filas_de(con, t)
                    if n != p["filas"]:
                        raise NoSePuede("%s quedó con %d filas y el origen tiene %d." % (t["nombre"], n, p["filas"]))
                    log("  %-28s %6d filas" % (t["nombre"], n))
                    salida["tablas"] += 1
                    salida["filas"] += n
                for t in tablas:                                       # los contadores de identidad, donde iban en el origen
                    p = del_paquete[t["nombre"]]
                    if not p["viaja"] or not t["identidad"] or p["identidad"]["ultimo"] is None:
                        continue
                    # En una tabla que nunca tuvo filas, la primera recibe el valor mismo; en las demás, el valor más el paso.
                    nunca = _ultimo_identidad(con, t) is None
                    if nunca:
                        sembradas.add(t["nombre"])
                    con.ejecutar_largo("DBCC CHECKIDENT ('%s', RESEED, %d)" % (_objeto(t), p["identidad"]["ultimo"] + (p["identidad"]["paso"] if nunca else 0)))
                _restricciones(con, tablas, True)
                flojas = _sin_confianza(con)
                if flojas:
                    raise NoSePuede("Quedaron restricciones apagadas o sin validar: %s." % ", ".join(flojas[:6]))
                for t in tablas:
                    p = del_paquete[t["nombre"]]
                    if p["viaja"] and huella(con, t) != (p["filas"], p["huella"]):
                        raise NoSePuede("El contenido de %s no es igual al del origen (la huella no coincide)." % t["nombre"])
                for n, antes in version_antes.items():
                    if huella(con, por_nombre[n]) != antes:
                        raise NoSePuede("%s cambió durante la carga, y no debía tocarse." % n)
                salida["ok"] = True
            except Exception as e:   # noqa: BLE001
                salida["problemas"].append(str(e) if isinstance(e, NoSePuede) else "Error al cargar: %s" % str(e).splitlines()[0][:300])
                log("  FALLÓ: se deshace lo cargado")
                salida["problemas"] += ["Al deshacer: " + x for x in _deshacer(con, herramienta, base, tablas, tocadas, guardadas, identidad_antes, con_filas, sembradas, log)]
                salida["deshecho"] = True
                salida["tablas"] = salida["filas"] = 0
    finally:
        candado.soltar()
        shutil.rmtree(trabajo, ignore_errors=True)
    return salida


# ── el ensayo (en el origen) ───────────────────────────────────────────────────
def borrar_base_de_paso(base, nombre):
    """Borra una base de paso del traslado. Nunca la del servicio."""
    if not RE_NOMBRE.match(nombre or "") or nombre.lower() == base.base.lower() or "traslado" not in nombre.lower():
        raise ValueError("esa base no se borra: %s" % nombre)
    with conectar(base, "master") as con:
        if con.escalar("SELECT DB_ID(?)", (nombre,)):
            con.ejecutar_largo("ALTER DATABASE [%s] SET SINGLE_USER WITH ROLLBACK IMMEDIATE" % nombre)
            con.ejecutar_largo("DROP DATABASE [%s]" % nombre)


def base_de_paso(base, nombre, ordenacion=ORDENACION_SERVIDOR):
    """Crea (de cero) una base con esa ordenación y el esquema completo, como la deja preparar_base.py en el servidor."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", ordenacion or ""):
        raise ValueError("ordenación no válida: %s" % ordenacion)
    borrar_base_de_paso(base, nombre)
    with conectar(base, "master") as con:
        con.ejecutar("CREATE DATABASE [%s] COLLATE %s" % (nombre, ordenacion))
    paso = replace(base, base=nombre)
    crear_base(paso)
    aplicar_esquema(paso)
    return paso


def ensayar(base, carpeta, ordenacion=ORDENACION_SERVIDOR, nombre=ENSAYO, conservar=False, log=print):
    """
    Carga el paquete en una base de paso de esta instancia, creada con la ordenación del servidor, y compara cada tabla con la
    base de origen tal como está ahora. Borra la base de paso al terminar. Devuelve el resultado de cargar() más "iguales".
    """
    paso = base_de_paso(base, nombre, ordenacion)
    try:
        r = cargar(paso, carpeta, log=log)
        r["base"] = paso.descripcion()
        r["iguales"] = r["distintas"] = None
        with conectar(paso) as destino:
            d = motor(destino)
            r["ordenacion"], r["motor"] = d["ordenacion"], "SQL Server %s" % d["version"]
        if r["ok"]:
            with conectar(base) as origen, conectar(paso) as destino:
                distintas = [t["nombre"] for t in catalogo(origen) if t["nombre"] not in NO_VIAJA and huella(origen, t) != huella(destino, t)]
                r["distintas"] = distintas
                r["iguales"] = not distintas
                r["sin_confianza"] = _sin_confianza(destino)
        return r
    finally:
        if not conservar:
            borrar_base_de_paso(base, nombre)
