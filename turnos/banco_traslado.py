# -*- coding: utf-8 -*-
"""
banco_traslado.py - El traslado de los datos entre instancias (19/11/2026): exportar, revisar, cargar, deshacer y negarse.

    turnos\\.venv\\Scripts\\python turnos\\banco_traslado.py

No toca la base del servicio. Crea tres bases de paso en la instancia de la configuración (Recepcion_traslado_banco_origen, con
la ordenación de la laptop, y dos de destino con la del servidor), llena la de origen con filas inventadas para los casos
difíciles (vacíos en columnas con valor por omisión, textos con acentos y emojis, textos vacíos, fotos, contadores de identidad
con huecos), la exporta, la carga y compara. Borra las tres al salir, y sus carpetas.
"""
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import traslado as T                                        # noqa: E402
from base_sql import conectar                               # noqa: E402
from config import Config                                   # noqa: E402
from instancia import tomar                                 # noqa: E402

ORIGEN, DESTINO, DESTINO2 = "Recepcion_traslado_banco_origen", "Recepcion_traslado_banco_destino", "Recepcion_traslado_banco_destino2"
LAPTOP, SERVIDOR = "SQL_Latin1_General_CP1_CI_AS", "Modern_Spanish_CI_AS"
SIN_LLENAR = ("id.ausencia",)          # una tabla con identidad que nunca tuvo filas
CON_HUECO = "turnos.agenda"            # se le borra la última fila: el contador va por delante del mayor guardado
VACIADA = "copia.cambio"               # se le borran todas: cero filas y el contador en 4
fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


def inventar(t, c, i):
    """Un valor para la fila i (1..4, o más) de esa columna: la 1 llena, la 2 con vacíos, la 3 con textos vacíos, la 4 al tope."""
    tipo, largo, nulo = c["tipo"], c["largo"], c["nulo"]
    if nulo and i == 2:
        return None
    if tipo == "nvarchar":
        if nulo and i == 3:
            return ""
        if largo == -1:
            return ("%d ñandú Ü «¿é?» 😀\ttab\nrenglón  " % i) + ("texto largo %s.%s " % (t["tabla"], c["col"])) * (900 if i == 4 else 2)
        n = largo // 2
        texto = ("%d·%s ñÑáéíóúü" % (i, c["col"]))[:n]
        return texto + "z" * (n - len(texto)) if i == 4 else texto
    if tipo == "int":
        return 1000 + i
    if tipo == "bigint":
        return 9007199254740993 + i
    if tipo == "float":
        return (0.1, 1 / 3, -2.5e-7, 123456789.12345679)[i % 4]
    if tipo == "bit":
        return i % 2
    if tipo == "datetimeoffset":
        return "2026-11-%02d 08:%02d:59.1234567 -04:00" % (10 + i % 15, i % 60)
    if tipo == "date":
        return "2026-11-%02d" % (10 + i % 15)
    if tipo == "varbinary":
        if nulo and i == 3:
            return b""
        if i == 4:
            return b"".join(hashlib.sha256(b"%d" % k).digest() for k in range(9000))      # unos 290 KB que no se repiten
        return bytes(range(256)) * 4 if i == 1 else bytes([i]) * 10
    raise ValueError("tipo sin valor inventado: " + tipo)


def insertar(con, t, fila):
    cols = list(fila)
    con.ejecutar("INSERT INTO [%s].[%s] (%s) VALUES (%s)" % (t["esquema"], t["tabla"], ", ".join("[%s]" % c for c in cols),
                                                             ", ".join("NULL" if fila[c] is None else "?" for c in cols)),
                 [fila[c] for c in cols if fila[c] is not None])


def llaves_foraneas(con):
    return {(r["hija"], r["col"]): (r["madre"], r["col_madre"]) for r in con.todos("""
        SELECT ps.name + '.' + pt.name AS hija, pc.name AS col, rs.name + '.' + rt.name AS madre, rc.name AS col_madre
        FROM sys.foreign_key_columns k JOIN sys.tables pt ON pt.object_id = k.parent_object_id JOIN sys.schemas ps ON ps.schema_id = pt.schema_id
        JOIN sys.columns pc ON pc.object_id = k.parent_object_id AND pc.column_id = k.parent_column_id
        JOIN sys.tables rt ON rt.object_id = k.referenced_object_id JOIN sys.schemas rs ON rs.schema_id = rt.schema_id
        JOIN sys.columns rc ON rc.object_id = k.referenced_object_id AND rc.column_id = k.referenced_column_id""")}


def fila_inventada(t, i, fk, puestas):
    fila = {}
    for c in t["columnas"]:
        if c["identidad"]:
            continue
        ref = fk.get((t["nombre"], c["col"]))
        fila[c["col"]] = puestas[ref[0]][(i - 1) % 4][ref[1]] if ref else inventar(t, c, i)
    return fila


def llenar(base):
    """Cuatro filas inventadas por tabla, las madres primero. Devuelve (puestas, las que no se pudieron llenar)."""
    puestas, no = {}, {}
    with conectar(base) as con:
        fk = llaves_foraneas(con)
        for t in T.catalogo(con):
            if t["nombre"] in SIN_LLENAR or t["nombre"] in T.NO_VIAJA:
                continue
            filas = []
            try:
                with con.transaccion():
                    for i in (1, 2, 3, 4):
                        fila = fila_inventada(t, i, fk, puestas)
                        insertar(con, t, fila)
                        filas.append(fila)
                if t["identidad"]:
                    col = t["identidad"]["columna"]
                    for f, r in zip(filas, con.todos("SELECT [%s] AS v FROM [%s].[%s] ORDER BY 1" % (col, t["esquema"], t["tabla"]))[-4:]):
                        f[col] = r["v"]
                puestas[t["nombre"]] = filas
            except Exception as e:   # noqa: BLE001
                no[t["nombre"]] = str(e).splitlines()[0][:160]
    return puestas, no


def una_mas(base, nombre, puestas):
    """Inserta una fila inventada más en esa tabla y devuelve el número de identidad que recibió."""
    with conectar(base) as con:
        t = [x for x in T.catalogo(con) if x["nombre"] == nombre][0]
        insertar(con, t, fila_inventada(t, 9, llaves_foraneas(con), puestas))
        return con.escalar("SELECT MAX([%s]) FROM [%s].[%s]" % (t["identidad"]["columna"], t["esquema"], t["tabla"]))


def estado(base):
    """{tabla: (filas, huella)} de toda la base, y las restricciones flojas."""
    with conectar(base) as con:
        return {t["nombre"]: T.huella(con, t) for t in T.catalogo(con)}, T._sin_confianza(con)


real = Config().base
trabajo = Path(tempfile.mkdtemp(prefix="banco_traslado_"))
paquete = trabajo / "paquete"
try:
    print("0. Las bases de paso")
    origen = T.base_de_paso(real, ORIGEN, LAPTOP)
    destino = T.base_de_paso(real, DESTINO, SERVIDOR)
    destino2 = T.base_de_paso(real, DESTINO2, SERVIDOR)
    with conectar(origen) as con, conectar(destino) as cd:
        debe(T.motor(con)["ordenacion"] == LAPTOP and T.motor(cd)["ordenacion"] == SERVIDOR and T.motor(cd)["compatibilidad"] == 120,
             "el origen con la ordenación de la laptop y los destinos con la del servidor, en compatibilidad 120")
        ntablas = len(T.catalogo(con))
    puestas, no = llenar(origen)
    debe(len(puestas) >= ntablas - 6, "el origen se llenó con filas inventadas en %d de %d tablas (sin llenar: %s)"
         % (len(puestas), ntablas, ", ".join(sorted(set(no) | set(SIN_LLENAR))) or "ninguna"))
    for n, e in sorted(no.items()):
        print("        %s: %s" % (n, e))
    with conectar(origen) as con:
        por = {t["nombre"]: t for t in T.catalogo(con)}
        col = por[CON_HUECO]["identidad"]["columna"]
        con.ejecutar("DELETE FROM turnos.agenda WHERE [%s] = (SELECT MAX([%s]) FROM turnos.agenda)" % (col, col))
        T._vaciar(con, por[VACIADA])
        primera = con.uno("SELECT TOP 1 motivo_id FROM rec.motivo_diferencia ORDER BY motivo_id")["motivo_id"]
        con.ejecutar("UPDATE rec.motivo_diferencia SET nombre = ? WHERE motivo_id = ?", ("Cambiado en el origen: ñandú", primera))
        con.ejecutar("INSERT INTO turnos.meta (clave, valor) VALUES ('banco_cafe', '1'), (N'banco_café', '2')")
        motivos = T.filas_de(con, por["rec.motivo_diferencia"])
        nulos = int(con.escalar("SELECT COUNT(*) FROM turnos.turnos WHERE prueba_en IS NULL AND prueba_por IS NULL AND prueba_motivo IS NULL"))
        con_defecto = int(con.escalar("""SELECT COUNT(*) FROM sys.default_constraints d JOIN sys.columns c ON c.object_id = d.parent_object_id AND c.column_id = d.parent_column_id
                                         WHERE d.parent_object_id = OBJECT_ID('turnos.turnos') AND c.name IN ('prueba_en', 'prueba_por', 'prueba_motivo')"""))
        debe(T.repetidos_con(con, SERVIDOR) == [], "ningún índice único tendría repetidos con la ordenación del servidor")
        debe(any("turnos.meta" in x for x in T.repetidos_con(con, "Latin1_General_CI_AI")),
             "y sí lo dice cuando los habría: «cafe» y «café» son iguales para una ordenación que no mira los acentos")
    debe(nulos >= 1 and con_defecto == 3, "hay turnos con prueba_en, prueba_por y prueba_motivo vacíos, y las tres columnas tienen valor por omisión (el caso del -k)")

    print("\n1. Exportar")
    m = T.exportar(origen, paquete, log=lambda *_: None)
    antes, _ = estado(origen)
    viajan = [t for t in m["tablas"] if t["viaja"]]
    debe(len(m["tablas"]) == ntablas and len(viajan) == ntablas - 1 and not (paquete / "datos" / "bit.version.dat").exists()
         and len(list((paquete / "datos").glob("*.dat"))) == ntablas - 1, "un archivo por tabla (%d) y ninguno de bit.version" % len(viajan))
    debe(all(t["filas"] == antes[t["nombre"]][0] and t["huella"] == antes[t["nombre"]][1] for t in m["tablas"]) and m["filas_origen"] == sum(v[0] for v in antes.values()),
         "el MANIFIESTO trae las filas y la huella de cada tabla del origen (%d filas en total)" % m["filas_origen"])
    por_m = {t["nombre"]: t for t in m["tablas"]}
    debe(por_m[CON_HUECO]["filas"] == 3 and por_m[CON_HUECO]["identidad"]["ultimo"] == 4 and por_m[VACIADA]["filas"] == 0 and por_m[VACIADA]["identidad"]["ultimo"] == 4
         and por_m[SIN_LLENAR[0]]["identidad"]["ultimo"] is None, "los contadores de identidad viajan: con hueco (3 filas, va por 4), vaciada (0 filas, va por 4) y sin uso")
    debe(len(m["scripts"]) == len(list((AQUI / "sql").glob("*.sql"))) and m["origen"]["ordenacion"] == LAPTOP and m["texto_no_unicode"] == []
         and m["ordenacion_destino"] == {"nombre": SERVIDOR, "indices_unicos_con_repetidos": []}, "y los scripts del esquema, la ordenación y lo comprobado")
    conteo = (paquete / T.CONTEO).read_text(encoding="utf-8")
    debe(all(("%s " % t["nombre"]) in conteo for t in m["tablas"]) and ("Filas en total: %d" % m["filas_origen"]) in conteo and "no viaja" in conteo,
         "CONTEO.txt: esquema.tabla = filas para las %d tablas, con el total" % ntablas)
    leeme = (paquete / T.LEEME).read_text(encoding="utf-8")
    debe("CONFIDENCIAL" in leeme and "--cargar" in leeme and "telegram_offset" in leeme and "{" not in leeme, "LEEME-TI.txt completo, sin huecos de plantilla")
    debe(all((paquete / "programa" / p).read_bytes() == (AQUI / p).read_bytes() for p in T.PROGRAMAS), "los tres programas van en el paquete, iguales a los de turnos/")
    mm, problemas = T.leer_paquete(paquete)
    nsumas = len((paquete / T.SUMAS).read_text(encoding="utf-8").splitlines())
    debe(problemas == [] and nsumas == len([f for f in paquete.rglob("*") if f.is_file()]) - 1, "SHA256SUMS.txt cubre los %d archivos y todos coinciden" % nsumas)
    crudo = (paquete / T.SUMAS).read_bytes()
    debe(b"\r" not in crudo and all(len(l.split(b"  ", 1)[0]) == 64 for l in crudo.splitlines()),
         "y va en el formato de «sha256sum -c», con fin de línea simple (con CRLF esa herramienta no encuentra ningún archivo)")
    try:
        T.exportar(origen, paquete, log=lambda *_: None)
        debe(False, "exportar sobre una carpeta con archivos tiene que negarse")
    except T.NoSePuede:
        debe(True, "exportar sobre una carpeta que ya tiene archivos se niega")
    c = tomar("servicio", origen)
    try:
        T.exportar(origen, trabajo / "encendido", log=lambda *_: None)
        debe(False, "exportar con el servicio encendido tiene que negarse")
    except T.NoSePuede as e:
        debe("encendido" in str(e) and not (trabajo / "encendido" / "datos").exists(), "con el servicio encendido no exporta, y lo dice")
    c.soltar()
    z = T.comprimir(paquete)
    import zipfile
    with zipfile.ZipFile(z) as zf:
        debe(len(zf.namelist()) == nsumas + 1 and all(n.startswith("paquete/") for n in zf.namelist()), "el .zip trae la carpeta entera (%d archivos)" % (nsumas + 1))

    print("\n2. Revisar en el destino: no escribe")
    d_antes, _ = estado(destino)
    r = T.revisar(destino, paquete)
    d_despues, _ = estado(destino)
    debe(r["ok"] and r["problemas"] == [] and d_antes == d_despues, "se puede cargar, y la revisión no cambió nada en la base")
    debe(any("rec.motivo_diferencia" in a and "se reemplazan" in a for a in r["avisos"]) and any("Unicode" in a for a in r["avisos"]),
         "avisa que las filas de rec.motivo_diferencia se reemplazan y que la ordenación es otra")

    print("\n3. Cargar")
    version_antes = d_antes["bit.version"]
    r = T.cargar(destino, paquete, log=lambda *_: None)
    debe(r["ok"] and not r["deshecho"] and r["tablas"] == ntablas - 1 and r["filas"] == m["filas_que_viajan"], "carga las %d tablas y las %d filas" % (ntablas - 1, m["filas_que_viajan"]))
    d, flojas = estado(destino)
    distintas = sorted(n for n in antes if n not in T.NO_VIAJA and d.get(n) != antes[n])
    debe(distintas == [], "cada tabla quedó con las mismas filas y la misma huella que en el origen (%s)" % (", ".join(distintas) or "ninguna distinta"))
    debe(flojas == [], "todas las llaves foráneas quedaron activas y validadas")
    debe(d["bit.version"] == version_antes and d["bit.version"] != antes["bit.version"], "bit.version del destino no se tocó (y no es la del origen: sus fechas son las de allá)")
    with conectar(destino) as con:
        debe(T.filas_de(con, por["rec.motivo_diferencia"]) == motivos
             and con.uno("SELECT nombre FROM rec.motivo_diferencia WHERE motivo_id = ?", (primera,))["nombre"] == "Cambiado en el origen: ñandú",
             "rec.motivo_diferencia: las %d filas del origen, con su cambio, y ninguna repetida" % motivos)
        debe(int(con.escalar("SELECT COUNT(*) FROM turnos.turnos WHERE prueba_en IS NULL AND prueba_por IS NULL AND prueba_motivo IS NULL")) == nulos,
             "los vacíos siguen vacíos en las columnas con valor por omisión (%d turnos)" % nulos)
        debe(int(con.escalar("SELECT COUNT(*) FROM turnos.meta WHERE clave IN ('banco_cafe', N'banco_café')")) == 2, "«cafe» y «café» llegaron como dos claves distintas")
        debe(int(con.escalar("SELECT COUNT(*) FROM sys.triggers WHERE parent_id = OBJECT_ID('bit.movimiento') AND is_disabled = 0")) >= 1,
             "el disparador de bit.movimiento (solo agregar) sigue encendido")
    for nombre, espera in ((CON_HUECO, 5), (VACIADA, 5), (SIN_LLENAR[0], 1)):
        a, b = una_mas(origen, nombre, puestas), una_mas(destino, nombre, puestas)
        debe(a == b == espera, "%s: la fila siguiente recibe el mismo número en los dos lados (%s en el origen, %s en el destino)" % (nombre, a, b))
    r2 = T.cargar(destino, paquete, log=lambda *_: None)
    d2, _ = estado(destino)
    debe(not r2["ok"] and not r2["deshecho"] and any("ya tiene" in p for p in r2["problemas"]) and d2 == estado(destino)[0],
         "cargar otra vez sobre una base con filas se niega y no toca nada")

    print("\n4. Lo que no se carga")
    roto = trabajo / "roto"
    shutil.copytree(paquete, roto)
    victima = [t for t in m["tablas"] if t["viaja"] and (t["bytes"] or 0) > 40][-1]
    f = roto / victima["archivo"]
    f.write_bytes(f.read_bytes() + b"\x00")
    limpio, _ = estado(destino2)
    r = T.revisar(destino2, roto)
    debe(not r["ok"] and any(victima["archivo"] in p and "SHA-256" in p for p in r["problemas"]), "un archivo cambiado en el camino: su suma no coincide, y lo dice")
    r = T.cargar(destino2, roto, log=lambda *_: None)
    debe(not r["ok"] and not r["deshecho"] and estado(destino2)[0] == limpio, "y cargar ese paquete se niega sin escribir nada")
    with conectar(destino2) as con:
        ultimo = con.uno("SELECT TOP 1 script FROM bit.version ORDER BY script DESC")["script"]
        con.ejecutar("DELETE FROM bit.version WHERE script = ?", (ultimo,))
    r = T.revisar(destino2, paquete)
    debe(not r["ok"] and any("esquema no es el mismo" in p and ultimo in p for p in r["problemas"]), "a la base le falta un script del esquema: se niega y dice cuál (%s)" % ultimo)
    with conectar(destino2) as con:
        con.ejecutar("INSERT INTO bit.version (script, aplicado) VALUES (?, SYSDATETIMEOFFSET())", (ultimo,))
        con.ejecutar("ALTER TABLE turnos.meta ADD banco_extra int NULL")
    r = T.revisar(destino2, paquete)
    debe(not r["ok"] and any("columnas de turnos.meta" in p for p in r["problemas"]), "una tabla con otra columna: se niega")
    with conectar(destino2) as con:
        con.ejecutar("ALTER TABLE turnos.meta DROP COLUMN banco_extra")
    c = tomar("servicio", destino2)
    r = T.revisar(destino2, paquete)
    rc = T.cargar(destino2, paquete, log=lambda *_: None)
    c.soltar()
    debe(not r["ok"] and any("encendido" in p for p in r["problemas"]) and not rc["ok"] and not rc["deshecho"], "con el servicio encendido en el destino, ni revisa bien ni carga")
    debe(T.revisar(destino2, trabajo)["ok"] is False, "una carpeta que no es un paquete: se niega")

    print("\n5. Si falla a mitad de la carga, la base queda como estaba")
    medio = trabajo / "medio"
    shutil.copytree(paquete, medio)
    f = medio / victima["archivo"]
    f.write_bytes(f.read_bytes()[:-7])                                   # el archivo cortado, con sus sumas rehechas: pasa la revisión y falla al cargar
    mm = json.loads((medio / T.MANIFIESTO).read_text(encoding="utf-8"))
    for t in mm["tablas"]:
        if t["nombre"] == victima["nombre"]:
            t["sha256"], t["bytes"] = T.sha256_de(f), f.stat().st_size
    (medio / T.MANIFIESTO).write_text(json.dumps(mm, ensure_ascii=False, indent=1), encoding="utf-8")
    T.escribir_sumas(medio)
    limpio, _ = estado(destino2)
    debe(T.revisar(destino2, medio)["ok"], "el paquete con un archivo cortado pasa la revisión (sus sumas se rehicieron a propósito)")
    r = T.cargar(destino2, medio, log=lambda *_: None)
    despues, flojas = estado(destino2)
    debe(not r["ok"] and r["deshecho"] and any(victima["nombre"] in p for p in r["problemas"]) and not any(p.startswith("Al deshacer") for p in r["problemas"]),
         "la carga falla en %s, lo dice y deshace sin tropiezos" % victima["nombre"])
    debe(despues == limpio and flojas == [], "la base quedó igual que antes de empezar: tablas vacías, sus %d motivos de arranque, bit.version y las llaves validadas"
         % limpio["rec.motivo_diferencia"][0])
    with conectar(destino2) as con:
        debe(int(con.escalar("SELECT COUNT(*) FROM sys.triggers WHERE parent_id = OBJECT_ID('bit.movimiento') AND is_disabled = 0")) >= 1,
             "y el disparador de bit.movimiento volvió a quedar encendido")
    tarde = trabajo / "tarde"                                             # falla al final: todo cargó y los contadores ya se movieron
    shutil.copytree(paquete, tarde)
    mm = json.loads((tarde / T.MANIFIESTO).read_text(encoding="utf-8"))
    for t in mm["tablas"]:
        if t["nombre"] == "turnos.meta":
            t["huella"] = "0" * 64
    (tarde / T.MANIFIESTO).write_text(json.dumps(mm, ensure_ascii=False, indent=1), encoding="utf-8")
    T.escribir_sumas(tarde)
    r = T.cargar(destino2, tarde, log=lambda *_: None)
    despues, flojas = estado(destino2)
    debe(not r["ok"] and r["deshecho"] and any("turnos.meta" in p and "huella" in p for p in r["problemas"]) and despues == limpio and flojas == [],
         "si una tabla no queda igual al origen (la huella no coincide), también deshace todo, aunque ya hubiera cargado las demás")
    for nombre in (CON_HUECO, VACIADA, SIN_LLENAR[0]):
        n = una_mas(destino2, nombre, puestas)
        debe(n == 1, "%s: después de deshacer, su contador está como en una tabla nueva (la primera fila recibe el %s)" % (nombre, n))
        with conectar(destino2) as con:
            T._vaciar(con, [x for x in T.catalogo(con) if x["nombre"] == nombre][0])
    r = T.cargar(destino2, paquete, log=lambda *_: None)
    d, flojas = estado(destino2)
    debe(r["ok"] and flojas == [] and all(d[n] == antes[n] for n in antes if n not in T.NO_VIAJA), "después de deshacer, el paquete bueno carga entero en esa misma base")
    for nombre in (CON_HUECO, VACIADA):
        n = una_mas(destino2, nombre, puestas)
        debe(n == 5, "%s: en la base recargada el contador también quedó donde iba al exportar (la fila siguiente recibe el %s)" % (nombre, n))

    print("\n6. El ensayo, como lo corre exportar_datos.py --ensayo")
    paquete2 = trabajo / "paquete2"
    T.exportar(origen, paquete2, log=lambda *_: None)
    r = T.ensayar(origen, paquete2, ordenacion=SERVIDOR, nombre="Recepcion_traslado_banco_ensayo", log=lambda *_: None)
    bien = T.anotar_ensayo(paquete2, r)
    with conectar(real, "master") as con:
        debe(r["ok"] and r["iguales"] and r["ordenacion"] == SERVIDOR and bien and con.escalar("SELECT DB_ID('Recepcion_traslado_banco_ensayo')") is None,
             "carga en una base de paso con la ordenación del servidor, todo igual al origen, y la borra")
    debe("TODO IGUAL AL ORIGEN" in (paquete2 / "ENSAYO.txt").read_text(encoding="utf-8") and T.leer_paquete(paquete2)[1] == [],
         "ENSAYO.txt queda en el paquete y las sumas se rehacen")
    for fn, que in ((lambda: T.borrar_base_de_paso(real, real.base), "la base del servicio"), (lambda: T.borrar_base_de_paso(real, "master"), "una base que no es del traslado")):
        try:
            fn()
            debe(False, "borrar %s tiene que negarse" % que)
        except ValueError:
            debe(True, "borrar %s se niega" % que)
finally:
    for nombre in (ORIGEN, DESTINO, DESTINO2, "Recepcion_traslado_banco_ensayo"):
        try:
            T.borrar_base_de_paso(real, nombre)
        except Exception as e:   # noqa: BLE001
            print("  no se pudo borrar %s: %s" % (nombre, str(e).splitlines()[0][:120]))
    shutil.rmtree(trabajo, ignore_errors=True)

print()
if fallas:
    print("BANCO DE TRASLADO: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE TRASLADO: todo en orden")
