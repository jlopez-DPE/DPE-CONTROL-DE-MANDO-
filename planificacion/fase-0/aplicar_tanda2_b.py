# -*- coding: utf-8 -*-
"""
aplicar_tanda2_b.py - Fase 0, segunda tanda, bloque B: las funciones internas del servidor, privadas (26/11/2026).

Una función «interna» es pública (su nombre no termina en «_») pero el navegador no la nombra en ninguna página, no es
de antes de la sesión, ni de disparador, ni del menú del libro. Decisión de la dirección (26/11/2026): privadas.

COMO RENOMBRA

  - Por NOMBRE COMPLETO, como en la tanda 1, y archivo por archivo (el archivo donde está DEFINIDA la función).
  - Solo toca las «limpias»: una sola definición y, en el código, nada más que llamadas «nombre(». Si el nombre aparece
    también entre comillas, como llave de un objeto, como propiedad (.nombre), pasado como valor o abreviado en un objeto,
    NO se toca aquí: esas van a mano, de una en una.
  - No toca las que nadie llama desde el servidor (pruebas, mantenimiento que se corre a mano, código muerto): esas se
    deciden en el bloque D.
  - Cambia la definición, las llamadas y las menciones en comentarios. Nunca lo que va entre comillas.
  - ANTES de escribir compara cada nombre con lo que se midió al empezar el bloque (tanda2_b_esperado.json). Si una
    cuenta no da, SE DETIENE y no escribe nada.
  - En las pruebas (pruebas_wms) cambia el nombre completo donde aparezca: son nuestras y llaman a estas funciones.

    python aplicar_tanda2_b.py <carpeta> --medir                              resumen por archivo; no escribe
    python aplicar_tanda2_b.py <carpeta> --guardar                            congela lo medido en tanda2_b_esperado.json
    python aplicar_tanda2_b.py <carpeta> --archivo X.js                       qué cambiaría en ese archivo; no escribe
    python aplicar_tanda2_b.py <carpeta> --archivo X.js --aplicar [--pruebas <carpeta de pruebas>]
    python aplicar_tanda2_b.py <carpeta> --ver X.js                           las dudosas y las sin llamadas de ese archivo
    python aplicar_tanda2_b.py <carpeta> --sobras                             llamadas a nombres que ya no existen
"""
import argparse
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
ESPERADO = AQUI / "tanda2_b_esperado.json"
ID = "A-Za-z0-9_$"
ANTES_DE_LA_SESION = {"doGet", "include", "verificarCredenciales", "accesoVerificarSesion", "accesoCerrarSesion",
                      "accesoSolicitarCodigo", "accesoRestablecerClave"}
DISPARADORES_FIJOS = {"exportarInstantaneaADrive", "mandoCargarPublicacion", "turnosRecoger", "turnosPublicarProveedores"}
# Funciones simples de Apps Script que el servicio llama por su nombre: nunca se renombran.
RESERVADAS = {"onOpen", "onEdit", "onInstall", "onSelectionChange", "onFormSubmit", "doGet", "doPost"}
# Mantenimiento que alguien corre a mano desde el editor aunque además tenga quien la llame: se queda pública y lleva
# guardia en el bloque D. Aquí no se toca.
A_MANO = {
    "quitarDisparadorExportacion": "quita el disparador de la copia a Drive; se corre a mano",
    "verificarConexionSIC": "prueba la conexión al SIC; se corre a mano",
}
# Las que nadie llama desde el servidor, leídas una por una el 26/11/2026.
#   Se corren a mano desde el editor (su comentario lo dice, o son diagnósticos): se quedan públicas, con guardia en el bloque D.
SIN_LLAMADAS_A_MANO = {
    "instalarTriggers", "instalarDisparadorExportacion", "verificarExportador", "iaConfigurarKey_DESDE_EDITOR",
    "probarNuevoWebService", "verificarConteosCierre", "turnosProbarProveedores", "turnosProbarRecogida",
    "turnosSincronizarDisparador", "turnosLimpiarPruebasVer", "turnosLimpiarPruebasBorrar",
}
#   Pruebas y código que ya nadie usa: privadas, no borradas (decisión 6 de la dirección, 26/11/2026).
#   OJO con ejecutarReporteSemanalAutomatico: por el nombre pudo ser de un disparador puesto a mano. En el clon no lo es;
#   antes de subir algo al original hay que mirar su lista de Activadores.
SIN_LLAMADAS_PRIVADAS = {
    "TEST_Config_And_Connection", "TEST_Controller_Inventario", "TEST_Controller_Maestros", "TEST_Controller_Monitor",
    "TEST_Controller_Recepcion", "TEST_Controller_Reportes",
    "_tokenAlmacenes", "_recepDdMm", "_expRd", "getDashboardKPIs", "iaEstadoWMS", "crearTareaInventarioGeneral",
    "invalidarCacheCatalogo", "ejecutarReporteSemanalAutomatico",
}


class Alto(Exception):
    pass


def leer(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def escribir(p, texto):
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        f.write(texto)


# ── Las zonas de un .js: código, comentario, cadena o expresión regular ──────────────────────────────────────────────

ANTES_DE_REGEX = set("(,=:[!&|?{};+-*%<>~^\n")
PALABRAS_ANTES_DE_REGEX = ("return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "else", "do")


def zonas(t):
    """Una letra por carácter: ' ' código · 'c' comentario · 's' cadena (incluye plantillas) · 'r' expresión regular."""
    z = [" "] * len(t)
    i, n = 0, len(t)
    ultimo = "\n"            # el último carácter de código que no es espacio
    palabra = ""             # la última palabra de código
    while i < n:
        ch = t[i]
        if ch == "/" and i + 1 < n and t[i + 1] == "/":
            j = t.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                z[k] = "c"
            i = j
            continue
        if ch == "/" and i + 1 < n and t[i + 1] == "*":
            j = t.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                z[k] = "c"
            i = j
            continue
        if ch in "'\"":
            j = i + 1
            while j < n and t[j] != ch and t[j] != "\n":
                j += 2 if t[j] == "\\" else 1
            j = min(j + 1, n)
            for k in range(i, j):
                z[k] = "s"
            i = j
            ultimo, palabra = "s", ""
            continue
        if ch == "`":
            j = i + 1
            while j < n and t[j] != "`":
                j += 2 if t[j] == "\\" else 1
            j = min(j + 1, n)
            for k in range(i, j):
                z[k] = "s"
            i = j
            ultimo, palabra = "s", ""
            continue
        if ch == "/" and (ultimo in ANTES_DE_REGEX or palabra in PALABRAS_ANTES_DE_REGEX):
            j, en_clase = i + 1, False
            while j < n and t[j] != "\n":
                if t[j] == "\\":
                    j += 2
                    continue
                if t[j] == "[":
                    en_clase = True
                elif t[j] == "]":
                    en_clase = False
                elif t[j] == "/" and not en_clase:
                    break
                j += 1
            if j < n and t[j] == "/":
                j += 1
                while j < n and t[j].isalpha():
                    j += 1
                for k in range(i, j):
                    z[k] = "r"
                i = j
                ultimo, palabra = "r", ""
                continue
        if not ch.isspace():
            if ch.isalnum() or ch in "_$":
                palabra = (palabra + ch) if (ultimo.isalnum() or ultimo in "_$") and z[i - 1] == " " and not t[i - 1].isspace() else ch
            else:
                palabra = ""
            ultimo = ch
        i += 1
    return z


# ── Medir ────────────────────────────────────────────────────────────────────────────────────────────────────────────

DEF = re.compile(r"^(?:async\s+)?function\s+([%s]+)\s*\(" % ID, re.M)


def cargar(carpeta):
    js = {p.name: leer(p) for p in sorted(carpeta.glob("*.js"))}
    html = "\n".join(leer(p) for p in sorted(carpeta.glob("*.html")))
    return js, html


def medir(carpeta):
    js, html = cargar(carpeta)
    todo = "\n".join(js.values())
    Z = {a: zonas(t) for a, t in js.items()}
    donde = {}
    veces_def = Counter()
    for a, t in js.items():
        for m in DEF.finditer(t):
            if Z[a][m.start(1)] == " ":
                veces_def[m.group(1)] += 1
                donde.setdefault(m.group(1), a)
    disparadores = set(re.findall(r"newTrigger\(\s*['\"]([%s]+)['\"]" % ID, todo)) | {n for n in donde if n.startswith("trigger")} | (DISPARADORES_FIJOS & set(donde))
    for m in re.finditer(r"newTrigger\(\s*([%s]+)\s*\)" % ID, todo):
        c = re.search(r"\b%s\s*=\s*['\"]([%s]+)['\"]" % (re.escape(m.group(1)), ID), todo)
        if c:
            disparadores.add(c.group(1))
    menu = set(re.findall(r"addItem\(\s*(?:'[^']*'|\"[^\"]*\")\s*,\s*['\"]([%s]+)['\"]" % ID, todo))

    def en_html(nombre):
        return re.search(r"(?<![%s])%s(?![%s])" % (ID, re.escape(nombre), ID), html) is not None

    internas = sorted(n for n in donde if not n.endswith("_") and n not in ANTES_DE_LA_SESION and n not in RESERVADAS
                      and n not in disparadores and n not in menu and not en_html(n))
    res = {}
    for nombre in internas:
        pal = re.compile(r"(?<![%s])%s(?![%s])" % (ID, re.escape(nombre), ID))
        c = Counter()
        for a, t in js.items():
            z = Z[a]
            for m in pal.finditer(t):
                i, j = m.start(), m.end()
                if z[i] == "c":
                    c["comentario"] += 1
                    continue
                if z[i] != " ":
                    c["comillas"] += 1
                    continue
                k = i - 1
                while k >= 0 and t[k] in " \t":
                    k -= 1
                antes = t[k] if k >= 0 else "\n"
                palabra_antes = re.search(r"([A-Za-z]+)\s*$", t[max(0, i - 16):i])
                palabra_antes = palabra_antes.group(1) if palabra_antes else ""
                q = j
                while q < len(t) and t[q] in " \t":
                    q += 1
                despues = t[q] if q < len(t) else "\n"
                if palabra_antes == "function":
                    c["definicion"] += 1
                elif antes == ".":
                    c["propiedad"] += 1
                elif despues == "(":
                    c["llamada"] += 1
                elif despues == ":" and antes in "{,\n" and t[q:q + 2] != "::":
                    c["llave"] += 1
                elif antes in "{," and despues in ",}":
                    c["abreviada"] += 1
                elif palabra_antes in ("var", "let", "const"):
                    c["variable"] += 1
                else:
                    c["suelta"] += 1
        res[nombre] = dict(c, archivo=donde[nombre], definiciones=veces_def[nombre], a_mano=A_MANO.get(nombre, ""))
    return res


RAROS = ("comillas", "propiedad", "llave", "abreviada", "variable", "suelta")


def clase_de(c):
    if c.get("a_mano"):
        return "a mano"
    if c.get("definiciones", 0) != 1 or c.get("definicion", 0) != 1:
        return "dudosa"
    if any(c.get(k) for k in RAROS):
        return "dudosa"
    if not c.get("llamada"):
        return "sin llamadas"
    return "limpia"


def firma(c):
    """Lo que se compara con lo congelado: las cuentas que deciden."""
    return [c.get("definicion", 0), c.get("llamada", 0), c.get("comentario", 0)] + [c.get(k, 0) for k in RAROS]


# ── Aplicar ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def renombrar_en_js(texto, nombres):
    """Cambia nombre -> nombre_ en código y comentarios; nunca en cadenas ni en expresiones regulares, ni tras un punto."""
    z = zonas(texto)
    cuenta = Counter()
    pal = re.compile(r"(?<![%s])(%s)(?![%s])" % (ID, "|".join(re.escape(n) for n in sorted(nombres, key=len, reverse=True)), ID))
    partes, ult = [], 0
    for m in pal.finditer(texto):
        i = m.start()
        if z[i] in "sr":
            continue
        k = i - 1
        while k >= 0 and texto[k] in " \t":
            k -= 1
        if k >= 0 and texto[k] == "." and z[i] == " ":
            continue
        partes.append(texto[ult:m.end()])
        partes.append("_")
        ult = m.end()
        cuenta[m.group(1)] += 1
    partes.append(texto[ult:])
    return "".join(partes), cuenta


def renombrar_en_pruebas(texto, nombres):
    """En las pruebas se cambia toda mención, menos «L.nombre»: L es Turnos_Logica.js cargado como módulo de Node, y sus
    llaves de exportación no cambian."""
    pal = re.compile(r"(?<![%s])(%s)(?![%s])" % (ID, "|".join(re.escape(n) for n in sorted(nombres, key=len, reverse=True)), ID))
    cuenta = Counter()

    def cambio(m):
        if texto[max(0, m.start() - 2):m.start()] == "L." and not re.search(r"[%s]$" % ID, texto[max(0, m.start() - 3):m.start() - 2]):
            return m.group(1)
        cuenta[m.group(1)] += 1
        return m.group(1) + "_"
    return pal.sub(cambio, texto), cuenta


def renombrar_todo(texto, nombres):
    """Las dudosas YA REVISADAS una por una: cambia toda mención del nombre completo (código, comentarios, plantillas
    `${nombre(…)}` y textos de registro), menos cuando es la llave de un par «nombre: valor» (el module.exports de
    Turnos_Logica.js, que usan las pruebas en Node) o una propiedad (.nombre)."""
    pal = re.compile(r"(?<![%s])(%s)(?![%s])" % (ID, "|".join(re.escape(n) for n in sorted(nombres, key=len, reverse=True)), ID))
    cuenta = Counter()
    partes, ult = [], 0
    for m in pal.finditer(texto):
        i, j = m.start(), m.end()
        k = i - 1
        while k >= 0 and texto[k] in " \t":
            k -= 1
        antes = texto[k] if k >= 0 else "\n"
        q = j
        while q < len(texto) and texto[q] in " \t":
            q += 1
        despues = texto[q] if q < len(texto) else "\n"
        if antes == ".":
            continue
        if despues == ":" and antes in "{,\r\n" and texto[q:q + 2] != "::":
            continue
        partes.append(texto[ult:j])
        partes.append("_")
        ult = j
        cuenta[m.group(1)] += 1
    partes.append(texto[ult:])
    return "".join(partes), cuenta


def aplicar_revisadas(a, carpeta, res, esperado):
    """Las dudosas de un archivo. Se revisaron una por una el 26/11/2026 (planificacion/fase-0/tanda-2-plan.md): son
    comprobaciones «typeof nombre === 'function'», funciones pasadas como valor (map, forEach), llamadas dentro de
    plantillas de correo, textos de registro, dos definiciones repetidas y el module.exports de Turnos_Logica.js.
    Solo se aceptan las que encajan en eso: sin uso como propiedad, abreviada ni variable, y con llave solo en el export."""
    N = ["definicion", "llamada", "comentario"] + list(RAROS)
    clase = "sin llamadas" if a.sin_llamadas else "dudosa"
    if a.sin_llamadas:
        # Las pruebas y el código que nadie usa, del archivo: solo las de la lista leída a mano.
        dudosas = sorted(n for n, c in res.items() if c["archivo"] == a.archivo and clase_de(c) == "sin llamadas" and n in SIN_LLAMADAS_PRIVADAS)
    else:
        dudosas = sorted(n for n, c in res.items() if c["archivo"] == a.archivo and clase_de(c) == "dudosa")
    if a.solo:
        dudosas = [x.strip() for x in a.solo.split(",") if x.strip()]
    if not dudosas:
        print("%s: no tiene dudosas" % a.archivo)
        return
    js, html = cargar(carpeta)
    for n in dudosas:
        e = esperado.get(n)
        if not e or e["clase"] != clase or e["firma"] != firma(res[n]):
            raise Alto("%s: lo medido ahora %s no es lo congelado %s" % (n, firma(res.get(n, {})), e and e["firma"]))
        f = dict(zip(N, e["firma"]))
        if f["propiedad"] or f["abreviada"] or f["variable"]:
            raise Alto("%s se usa como propiedad, abreviada o variable: esa no se revisó" % n)
        if f["llave"] and not (a.archivo == "Turnos_Logica.js" and f["llave"] == 1):
            raise Alto("%s aparece como llave fuera del export de Turnos_Logica.js: esa no se revisó" % n)
        if re.search(r"(?<![%s])%s(?![%s])" % (ID, re.escape(n), ID), html):
            raise Alto("%s aparece en una página: no es interna" % n)
        if re.search(r"function\s+%s_\s*\(" % re.escape(n), "\n".join(js.values())):
            raise Alto("%s_ ya existe" % n)
    nuevos, total = {}, Counter()
    for nombre_archivo, t in js.items():
        nuevo, cuenta = renombrar_todo(t, dudosas)
        if cuenta:
            nuevos[nombre_archivo] = nuevo
            total.update(cuenta)
    for n in dudosas:
        f = dict(zip(N, esperado[n]["firma"]))
        debe = sum(f.values()) - f["llave"] - f["propiedad"]
        if total[n] != debe:
            raise Alto("%s: cambiarían %d menciones y se midieron %d" % (n, total[n], debe))
    print("%s: %d funciones revisadas · %d menciones en %d archivos%s" % (a.archivo, len(dudosas), sum(total.values()), len(nuevos), "" if a.aplicar else "  (no se escribió nada: falta --aplicar)"))
    for n in dudosas:
        print("   %-42s -> %s_   (%d)" % (n, n, total[n]))
    if not a.aplicar:
        return
    for nombre_archivo, nuevo in nuevos.items():
        escribir(carpeta / nombre_archivo, nuevo)
    if a.pruebas:
        pr = Path(a.pruebas)
        tocados = []
        for p in sorted(list(pr.glob("*.js")) + list((pr / "manual").glob("*.js"))):
            t = leer(p)
            nuevo, cuenta = renombrar_en_pruebas(t, dudosas)
            if cuenta:
                escribir(p, nuevo)
                tocados.append("%s (%d)" % (p.name, sum(cuenta.values())))
        print("   pruebas: %s" % (", ".join(tocados) if tocados else "ninguna las nombra"))


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("carpeta")
    ap.add_argument("--medir", action="store_true")
    ap.add_argument("--guardar", action="store_true")
    ap.add_argument("--archivo")
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--pruebas")
    ap.add_argument("--ver")
    ap.add_argument("--sobras", action="store_true")
    ap.add_argument("--solo", help="solo estos nombres, separados por coma (de las limpias del archivo)")
    ap.add_argument("--revisadas", action="store_true", help="las dudosas del archivo, ya revisadas una por una")
    ap.add_argument("--sin-llamadas", dest="sin_llamadas", action="store_true",
                    help="las pruebas y el código que nadie usa, del archivo (lista SIN_LLAMADAS_PRIVADAS)")
    a = ap.parse_args()
    carpeta = Path(a.carpeta)

    if a.sobras:
        js, _ = cargar(carpeta)
        definidas = {m.group(1) for t in js.values() for m in DEF.finditer(t)}
        mal = Counter()
        for nombre_archivo, t in js.items():
            z = zonas(t)
            for m in re.finditer(r"(?<![%s.])([%s]+_)\s*\(" % (ID, ID), t):
                if z[m.start()] != " ":
                    continue
                n = m.group(1)
                if n in definidas:
                    continue
                # ¿es una función local (var x_ = function, function x_ anidada) o un parámetro?
                if re.search(r"(?:var|let|const|function)\s+%s\b" % re.escape(n), t) or re.search(r"[(,]\s*%s\s*[,)]" % re.escape(n), t):
                    continue
                mal[(nombre_archivo, n)] += 1
        if mal:
            for (arch, n), k in sorted(mal.items()):
                print("   %s: se llama a %s (%d) y no está definida" % (arch, n, k))
            raise Alto("hay llamadas a funciones privadas que no existen")
        print("sobras: ninguna (toda función privada que se llama está definida)")
        # Y sobre el texto crudo, sin mirar zonas: de las que ya son privadas no debe quedar NI UNA mención del nombre
        # viejo, ni en comillas ni en páginas. Solo se queda la llave del module.exports de Turnos_Logica.js.
        if ESPERADO.exists():
            esperado = json.loads(leer(ESPERADO))
            textos = dict(js)
            textos.update({p.name: leer(p) for p in sorted(carpeta.glob("*.html"))})
            hechas = [n for n in esperado if (n + "_") in definidas and n not in definidas]
            quedan, llaves = Counter(), 0
            if hechas:
                pal = re.compile(r"(?<![%s])(%s)(?![%s])" % (ID, "|".join(re.escape(n) for n in sorted(hechas, key=len, reverse=True)), ID))
                for arch, t in textos.items():
                    for m in pal.finditer(t):
                        if arch == "Turnos_Logica.js" and re.match(r"\s*:\s*%s_(?![%s])" % (re.escape(m.group(1)), ID), t[m.end():m.end() + len(m.group(1)) + 6]):
                            llaves += 1
                            continue
                        quedan[(arch, m.group(1))] += 1
            if quedan:
                for (arch, n), k in sorted(quedan.items())[:40]:
                    print("   %s: queda el nombre viejo %s (%d)" % (arch, n, k))
                raise Alto("quedan menciones del nombre viejo de funciones que ya son privadas")
            print("nombres viejos: ninguna mención de las %d ya privadas (se quedan %d llaves del export de Turnos_Logica.js; siguen públicas %d)"
                  % (len(hechas), llaves, sum(1 for n in esperado if n in definidas)))
        return

    res = medir(carpeta)
    por_archivo = defaultdict(lambda: Counter())
    for n, c in res.items():
        por_archivo[c["archivo"]][clase_de(c)] += 1

    if a.guardar:
        escribir(ESPERADO, json.dumps({n: {"archivo": c["archivo"], "clase": clase_de(c), "firma": firma(c)} for n, c in sorted(res.items())},
                                      ensure_ascii=False, indent=0))
        print("congelado: %d funciones internas en %s" % (len(res), ESPERADO.name))

    if a.medir or a.guardar:
        tot = Counter(clase_de(c) for c in res.values())
        print("internas: %d · limpias %d · dudosas %d · sin llamadas %d · a mano %d" % (len(res), tot["limpia"], tot["dudosa"], tot["sin llamadas"], tot["a mano"]))
        for arch in sorted(por_archivo, key=lambda x: (por_archivo[x]["dudosa"], -por_archivo[x]["limpia"])):
            k = por_archivo[arch]
            print("   %-38s limpias %3d · dudosas %3d · sin llamadas %2d" % (arch, k["limpia"], k["dudosa"], k["sin llamadas"]))
        return

    if a.ver:
        for n, c in sorted(res.items()):
            if c["archivo"] == a.ver and clase_de(c) != "limpia":
                print("   %-42s %-13s %s" % (n, clase_de(c), {k: v for k, v in c.items() if k not in ("archivo",) and v}))
        return

    if not a.archivo:
        raise Alto("falta --medir, --guardar, --archivo, --ver o --sobras")
    if not ESPERADO.exists():
        raise Alto("falta %s: corre primero --guardar" % ESPERADO.name)
    esperado = json.loads(leer(ESPERADO))
    if a.revisadas or a.sin_llamadas:
        return aplicar_revisadas(a, carpeta, res, esperado)
    limpias = sorted(n for n, c in res.items() if c["archivo"] == a.archivo and clase_de(c) == "limpia")
    if a.solo:
        pedidas = [x.strip() for x in a.solo.split(",") if x.strip()]
        fuera = [x for x in pedidas if x not in limpias]
        if fuera:
            raise Alto("no son limpias de %s: %s" % (a.archivo, ", ".join(fuera)))
        limpias = pedidas
    if not limpias:
        print("%s: no tiene internas limpias que renombrar" % a.archivo)
        return
    # Cada nombre, contra lo congelado.
    for n in limpias:
        e = esperado.get(n)
        if not e:
            raise Alto("%s no estaba cuando se midió el bloque: mirar por qué" % n)
        if e["clase"] != "limpia" or e["firma"] != firma(res[n]):
            raise Alto("%s: lo medido ahora %s no es lo congelado %s (%s)" % (n, firma(res[n]), e["firma"], e["clase"]))
    js, html = cargar(carpeta)
    for n in limpias:
        if re.search(r"(?<![%s])%s(?![%s])" % (ID, re.escape(n), ID), html):
            raise Alto("%s aparece en una página: no es interna" % n)
        if (n + "_") in res or re.search(r"function\s+%s_\s*\(" % re.escape(n), "\n".join(js.values())):
            raise Alto("%s_ ya existe: renombrar %s la pisaría" % (n, n))
    nuevos, total = {}, Counter()
    for nombre_archivo, t in js.items():
        nuevo, cuenta = renombrar_en_js(t, limpias)
        if cuenta:
            nuevos[nombre_archivo] = nuevo
            total.update(cuenta)
    for n in limpias:
        c = res[n]
        debe = c.get("definicion", 0) + c.get("llamada", 0) + c.get("comentario", 0)
        if total[n] != debe:
            raise Alto("%s: cambiarían %d menciones y se midieron %d" % (n, total[n], debe))
    print("%s: %d funciones · %d menciones en %d archivos%s" % (a.archivo, len(limpias), sum(total.values()), len(nuevos), "" if a.aplicar else "  (no se escribió nada: falta --aplicar)"))
    for n in limpias:
        print("   %-42s -> %s_   (%d)" % (n, n, total[n]))
    if not a.aplicar:
        return
    for nombre_archivo, nuevo in nuevos.items():
        escribir(carpeta / nombre_archivo, nuevo)
    if a.pruebas:
        pr = Path(a.pruebas)
        tocados = []
        for p in sorted(list(pr.glob("*.js")) + list((pr / "manual").glob("*.js"))):
            t = leer(p)
            nuevo, cuenta = renombrar_en_pruebas(t, limpias)
            if cuenta:
                escribir(p, nuevo)
                tocados.append("%s (%d)" % (p.name, sum(cuenta.values())))
        print("   pruebas: %s" % (", ".join(tocados) if tocados else "ninguna las nombra"))


if __name__ == "__main__":
    try:
        main()
    except Alto as e:
        print("ALTO: %s" % e)
        sys.exit(2)
