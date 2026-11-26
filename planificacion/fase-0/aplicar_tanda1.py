# -*- coding: utf-8 -*-
"""
aplicar_tanda1.py - Fase 0, primera tanda: cerrar la puerta del servidor (26/11/2026).

Hace, sobre una carpeta con el código del WMS (el clon, o lo bajado del original), los cambios de la tanda, uno por uno:

    0  Guardias.js (archivo nuevo): _esDisparoReal_ y _esMenuDelLibro_
    1  ejecutarConsultaSQL -> ejecutarConsultaSQL_
    2  getDbConfig -> getDbConfig_
    3  exportarInstantanea y exportarHoja -> privadas; exportarInstantaneaADrive(e) con la guardia de disparador
    4  getEmailsPorAlmacen -> getEmailsPorAlmacen_
    5  sincronizarMaestrosDesdeSQL -> privada; wrapperSincronizacionSQL con la guardia de menú
    6  configurarConexionSIC -> privada; entrada en el menú del libro, con guardia
    7  las getReporte* -> privadas; getReporteSeguro exige sesión y busca «nombre_»; el Kárdex pasa por getReporteSeguro

COMO RENOMBRA (decisión de la dirección del 26/11/2026)

  - Por NOMBRE COMPLETO: «exportarInstantanea» no toca «exportarInstantaneaADrive», ni «getReporteKardex» a
    «getReporteKardexDetalle». Un nombre es completo si no lo sigue ni lo precede una letra, una cifra, «_» o «$».
  - ANTES de tocar nada mide cada nombre en la carpeta y lo compara con lo que se midió al planear (ESPERADO). Si una sola
    cuenta no da, SE DETIENE y no escribe ningún archivo: el código cambió desde que se midió y hay que mirar por qué.
  - Lo demás (guardias, menú, getReporteSeguro, la línea del Kárdex) son reemplazos de un texto exacto que tiene que
    aparecer UNA sola vez. Si no aparece, o aparece dos veces, se detiene.
  - En los .html no renombra nada: las funciones de la tabla no pueden aparecer ahí (se comprueba), y los nombres de los
    reportes que manda el navegador son los de siempre; es el servidor el que busca «nombre_».

    python aplicar_tanda1.py <carpeta> --base clon|original --medir            mide y compara; no escribe
    python aplicar_tanda1.py <carpeta> --base clon|original --cambio N         aplica el cambio N (0 a 7)
    python aplicar_tanda1.py <carpeta> --base clon|original --todo             los ocho, en orden
    python aplicar_tanda1.py <carpeta> --sobras                                después: que no quede ningún nombre viejo
"""
import argparse
import io
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ID = r"[A-Za-z0-9_$]"
REPORTES_FUERA = ("getReporteSeguro",)           # la puerta: sigue pública
KARDEX = "getReporteKardex"

# Lo medido al planear (26/11/2026). Por nombre: (apariciones en .js contando la definición, de ellas entre comillas,
# apariciones en .html). Para las de la tabla, «llamadas» en el plan = apariciones en .js - 1 (la definición).
ESPERADO = {
    # original: 88 llamadas a ejecutarConsultaSQL, 48 a getDbConfig, 1 a exportarInstantanea, 7 a getEmailsPorAlmacen, 2 a
    # sincronizarMaestrosDesdeSQL; exportarHoja no la llama nadie; configurarConexionSIC solo se nombra en dos textos.
    "original": {
        "ejecutarConsultaSQL": (89, 0, 0), "getDbConfig": (49, 0, 0), "exportarInstantanea": (2, 0, 0), "exportarHoja": (1, 0, 0),
        "getEmailsPorAlmacen": (8, 0, 0), "sincronizarMaestrosDesdeSQL": (3, 0, 0), "configurarConexionSIC": (3, 1, 0),
    },
    # clon: 93 llamadas a ejecutarConsultaSQL y 51 a getDbConfig (el módulo de turnos suma 5 y 3); lo demás, igual.
    "clon": {
        "ejecutarConsultaSQL": (94, 0, 0), "getDbConfig": (52, 0, 0), "exportarInstantanea": (2, 0, 0), "exportarHoja": (1, 0, 0),
        "getEmailsPorAlmacen": (8, 0, 0), "sincronizarMaestrosDesdeSQL": (3, 0, 0), "configurarConexionSIC": (3, 1, 0),
    },
}
# Las getReporte*: cuántas son y cuántas apariciones sin comillas tienen en total en .js (definiciones y llamadas).
ESPERADO_REPORTES = {"original": {"funciones": 34, "en_lista": 31}, "clon": {"funciones": 34, "en_lista": 31}}


class Alto(Exception):
    """Algo no es como se midió: no se escribe nada."""


def completo(nombre):
    return re.compile(r"(?<!%s)%s(?!%s)" % (ID, re.escape(nombre), ID))


def citado(nombre):
    return re.compile(r"""(['"`])%s\1""" % re.escape(nombre))


def leer(carpeta):
    js, html = {}, {}
    for p in sorted(Path(carpeta).iterdir()):
        if p.suffix in (".js", ".html") and p.is_file():
            with io.open(p, "r", encoding="utf-8", newline="") as f:
                (js if p.suffix == ".js" else html)[p.name] = f.read()
    if "Config.js" not in js or "Controller_Reportes.js" not in js:
        raise Alto("en %s no está el código del WMS (faltan Config.js o Controller_Reportes.js)" % carpeta)
    return js, html


def escribir(carpeta, nombre, texto):
    with io.open(Path(carpeta) / nombre, "w", encoding="utf-8", newline="") as f:
        f.write(texto)


def medir(nombre, js, html):
    """(apariciones en .js, de ellas entre comillas, apariciones en .html, definiciones, con un punto delante)."""
    pal, cit = completo(nombre), citado(nombre)
    defi = re.compile(r"(?m)^(?:async\s+)?function\s+%s\s*\(" % re.escape(nombre))
    punto = re.compile(r"\.%s(?!%s)" % (re.escape(nombre), ID))
    en_js = sum(len(pal.findall(t)) for t in js.values())
    cit_js = sum(len(cit.findall(t)) for t in js.values())
    en_html = sum(len(pal.findall(t)) for t in html.values())
    defs = sum(len(defi.findall(t)) for t in js.values())
    puntos = sum(len(punto.findall(t)) for t in list(js.values()) + list(html.values()))
    return en_js, cit_js, en_html, defs, puntos


def reportes(js):
    """Los nombres de las funciones getReporte* de nivel superior, menos la puerta."""
    nombres = set()
    for t in js.values():
        nombres.update(re.findall(r"(?m)^(?:async\s+)?function\s+(getReporte[A-Za-z0-9]*)\s*\(", t))
    return sorted(n for n in nombres if n not in REPORTES_FUERA)


def comprobar(nombre, base, js, html, informe):
    en_js, cit_js, en_html, defs, puntos = medir(nombre, js, html)
    esperado = ESPERADO[base][nombre]
    informe.append("   %-30s .js %3d (entre comillas %d) · .html %d · definiciones %d   esperado %s" % (nombre, en_js, cit_js, en_html, defs, esperado))
    if defs != 1:
        raise Alto("%s: se esperaba una definición y hay %d" % (nombre, defs))
    if puntos:
        raise Alto("%s: aparece %d veces con un punto delante (¿una propiedad de otro objeto?): hay que mirarlo a mano" % (nombre, puntos))
    if (en_js, cit_js, en_html) != esperado:
        raise Alto("%s: se midió %s y al planear era %s. El código cambió: no se toca nada." % (nombre, (en_js, cit_js, en_html), esperado))
    if "%s_" % nombre in " ".join(re.findall(r"(?m)^(?:async\s+)?function\s+([A-Za-z0-9_$]+)\s*\(", "\n".join(js.values()))).split():
        raise Alto("%s_: ya existe una función con ese nombre" % nombre)


def renombrar(nombre, js, solo_sin_comillas=False):
    """Cambia el nombre completo por nombre_ en todos los .js. Devuelve cuántas veces. Con solo_sin_comillas, lo citado se queda."""
    pal, n = completo(nombre), 0
    for arch in js:
        texto = js[arch]
        if solo_sin_comillas:
            def cambio(m, texto=texto):
                a, b = m.start(), m.end()
                antes, despues = texto[a - 1:a], texto[b:b + 1]
                if antes and antes in "'\"`" and despues == antes:
                    return m.group(0)
                cambio.n += 1
                return m.group(0) + "_"
            cambio.n = 0
            js[arch] = pal.sub(cambio, texto)
            n += cambio.n
        else:
            js[arch], k = pal.subn(nombre + "_", texto)
            n += k
    return n


def parche(textos, archivo, viejo, nuevo, que):
    """Un reemplazo de texto exacto que tiene que aparecer una sola vez."""
    if archivo not in textos:
        raise Alto("%s: no existe %s" % (que, archivo))
    veces = textos[archivo].count(viejo)
    if veces != 1:
        raise Alto("%s: el texto a cambiar aparece %d veces en %s (tiene que ser una)" % (que, veces, archivo))
    textos[archivo] = textos[archivo].replace(viejo, nuevo)


GUARDIAS = '''/**
 * Guardias.js — quién puede correr una función que tiene que seguir siendo pública (Fase 0, primera tanda, 26/11/2026).
 *
 * En Apps Script, toda función de nivel superior cuyo nombre no termina en «_» se puede llamar desde el navegador con
 * google.script.run, con sesión o sin ella. Dos clases de funciones no pueden llevar el «_», porque alguien las busca por
 * su nombre:
 *   - las de un disparador: _esDisparoReal_(e, funcion) dice si la llamó su disparador de verdad;
 *   - las del menú del libro: _esMenuDelLibro_() dice si se corre desde el libro y no desde el web app.
 */

/**
 * ¿La llamó un disparador de verdad? Dos maneras, las mismas que usa el cargador del Centro de mando:
 *   1. Por la lista: el disparador que dice ser existe en el proyecto y apunta a `funcion`. Pide el permiso de disparadores.
 *   2. Por el sobre, si el proyecto no deja mirar sus disparadores (el WMS original declara sus permisos a mano y no trae
 *      ese): el sobre que Apps Script le arma a un disparador trae `authMode` como un valor suyo, un objeto que se escribe
 *      «FULL». El navegador solo puede mandar textos, números, listas y objetos simples: ninguno se escribe «FULL» siendo
 *      un objeto.
 */
function _esDisparoReal_(e, funcion) {
  if (!e || typeof e !== 'object' || !e.triggerUid) return false;
  var lista = null;
  try { lista = ScriptApp.getProjectTriggers(); } catch (err) { lista = null; }
  if (lista !== null) {
    return lista.some(function (t) {
      return String(t.getUniqueId()) === String(e.triggerUid) && (!funcion || t.getHandlerFunction() === funcion);
    });
  }
  try {
    var a = e.authMode;
    return !!a && typeof a === 'object' && !Array.isArray(a) && String(a) === 'FULL';
  } catch (err2) { return false; }
}

/** ¿Se corre desde el libro (su menú o su editor)? Desde el web app y desde un disparador no hay interfaz del libro: getUi() lanza. */
function _esMenuDelLibro_() {
  try { SpreadsheetApp.getUi(); return true; } catch (e) { return false; }
}
'''


def cambio_0(base, js, html, informe):
    if "Guardias.js" in js:
        raise Alto("Guardias.js ya existe")
    for nombre in ("_esDisparoReal_", "_esMenuDelLibro_"):
        if medir(nombre, js, html)[0]:
            raise Alto("%s ya existe en el proyecto" % nombre)
    js["Guardias.js"] = GUARDIAS
    informe.append("   Guardias.js: archivo nuevo")


def cambio_renombre(nombre):
    def aplicar(base, js, html, informe):
        comprobar(nombre, base, js, html, informe)
        n = renombrar(nombre, js)
        informe.append("   %s -> %s_: %d cambios" % (nombre, nombre, n))
        if n != ESPERADO[base][nombre][0]:
            raise Alto("%s: se cambiaron %d y se esperaban %d" % (nombre, n, ESPERADO[base][nombre][0]))
    return aplicar


def cambio_3(base, js, html, informe):
    for nombre in ("exportarInstantanea", "exportarHoja"):
        cambio_renombre(nombre)(base, js, html, informe)
    parche(js, "Controller_Exportador.js",
           "function exportarInstantaneaADrive() {\n  var props = PropertiesService.getScriptProperties();".replace("\n", fin_de(js["Controller_Exportador.js"])),
           ("function exportarInstantaneaADrive(e) {\n"
            "  // Fase 0 (26/11/2026): es pública porque su disparador la busca por el nombre, pero solo corre si la llama su\n"
            "  // disparador, o a mano desde el libro (su editor). Desde el navegador no hace nada.\n"
            "  if (!_esDisparoReal_(e, 'exportarInstantaneaADrive') && !_esMenuDelLibro_()) throw new Error('Solo la corre su disparador.');\n"
            "  var props = PropertiesService.getScriptProperties();").replace("\n", fin_de(js["Controller_Exportador.js"])),
           "la guardia de exportarInstantaneaADrive")
    informe.append("   exportarInstantaneaADrive(e): con la guardia de disparador")


def fin_de(texto):
    """El fin de renglón que usa ese archivo, para que un parche no los mezcle."""
    return "\r\n" if "\r\n" in texto else "\n"


def cambio_5(base, js, html, informe):
    cambio_renombre("sincronizarMaestrosDesdeSQL")(base, js, html, informe)
    nl = fin_de(js["WMS_Setup.js"])
    parche(js, "WMS_Setup.js",
           "function wrapperSincronizacionSQL() {" + nl + "  const ui = SpreadsheetApp.getUi();",
           "function wrapperSincronizacionSQL() {" + nl +
           "  // Fase 0 (26/11/2026): sigue pública porque el menú la busca por su nombre, pero solo corre desde el libro." + nl +
           "  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');" + nl +
           "  const ui = SpreadsheetApp.getUi();",
           "la guardia de wrapperSincronizacionSQL")
    informe.append("   wrapperSincronizacionSQL: con la guardia de menú")


def cambio_6(base, js, html, informe):
    cambio_renombre("configurarConexionSIC")(base, js, html, informe)
    # Los dos textos que decían cómo correrla: ya no es «elegir la función en el editor», es el menú del libro.
    parche(js, "Auth.js", "Ejecuta configurarConexionSIC_().", "Corre «Configurar conexión SIC» en el menú del libro.", "el texto de Auth.js")
    parche(js, "Setup_Conexion.js", "En el editor, elegir la función `configurarConexionSIC_` y pulsar Ejecutar.",
           "En el libro: menú «WMS Admin V15» → «Configurar conexión SIC» (la función es privada: el navegador no la puede llamar).",
           "el texto de Setup_Conexion.js")
    nl = fin_de(js["WMS_Setup.js"])
    parche(js, "WMS_Setup.js",
           "  menu.addItem('🔄 Sincronizar Maestros SQL', 'wrapperSincronizacionSQL');" + nl,
           "  menu.addItem('🔄 Sincronizar Maestros SQL', 'wrapperSincronizacionSQL');" + nl +
           "  // Fase 0 (26/11/2026): la conexión al SIC solo se configura desde aquí; desde el web app no corre." + nl +
           "  menu.addItem('🔌 Configurar conexión SIC', 'menuConfigurarConexionSIC');" + nl,
           "la entrada del menú")
    parche(js, "WMS_Setup.js",
           "function ejecutarSetupDesdeMenu() {",
           "/**" + nl +
           " * La conexión al SIC (Setup_Conexion.js) se guarda solo desde el menú del libro. configurarConexionSIC_ es privada: el" + nl +
           " * navegador no la puede llamar. Esta sigue pública porque el menú la busca por su nombre, con su guardia." + nl +
           " */" + nl +
           "function menuConfigurarConexionSIC() {" + nl +
           "  if (!_esMenuDelLibro_()) throw new Error('Solo desde el menú del libro.');" + nl +
           "  const ui = SpreadsheetApp.getUi();" + nl +
           "  const resp = ui.alert('Configurar conexión SIC'," + nl +
           "    '¿Guardar otra vez la conexión al SIC con los valores de Setup_Conexion y probarla?', ui.ButtonSet.YES_NO);" + nl +
           "  if (resp !== ui.Button.YES) return;" + nl +
           "  try {" + nl +
           "    const bien = configurarConexionSIC_();" + nl +
           "    ui.alert(bien ? '✅ Conexión guardada' : '⚠️ Conexión guardada, pero no responde'," + nl +
           "             'El detalle está en el registro de ejecuciones del proyecto.', ui.ButtonSet.OK);" + nl +
           "  } catch (e) {" + nl +
           "    ui.alert('❌ Error', e.message, ui.ButtonSet.OK);" + nl +
           "  }" + nl +
           "}" + nl + nl +
           "function ejecutarSetupDesdeMenu() {",
           "menuConfigurarConexionSIC")
    informe.append("   menuConfigurarConexionSIC: entrada nueva en el menú del libro, con guardia")


def cambio_7(base, js, html, informe):
    nombres = reportes(js)
    esperado = ESPERADO_REPORTES[base]
    en_lista = [n for n in nombres if sum(len(citado(n).findall(t)) for t in js.values()) == 1]
    informe.append("   getReporte*: %d funciones (sin la puerta), %d en la lista de permitidos" % (len(nombres), len(en_lista)))
    if len(nombres) != esperado["funciones"] or len(en_lista) != esperado["en_lista"]:
        raise Alto("las getReporte* no son las que se midieron (%d funciones, %d en la lista; se esperaban %d y %d)"
                   % (len(nombres), len(en_lista), esperado["funciones"], esperado["en_lista"]))
    lista = js["Controller_Reportes.js"]
    for n in nombres:
        en_js, cit_js, en_html, defs, puntos = medir(n, js, html)
        if defs != 1 or puntos or cit_js > 1:
            raise Alto("%s: %d definiciones, %d con punto, %d entre comillas" % (n, defs, puntos, cit_js))
        if cit_js == 1 and ("'%s':1" % n) not in lista:
            raise Alto("%s aparece entre comillas y no es en la lista de permitidos: hay que mirarlo a mano" % n)
    # El Kárdex es el único que el navegador llama directo: se comprueba antes de tocar nada.
    directas = re.findall(r"runGoogleScript\(\s*'(getReporte[A-Za-z0-9]*)'", "\n".join(html.values()))
    if sorted(directas) != ["getReporteKardex", "getReporteSeguro"]:
        raise Alto("el navegador llama directo a %s (se esperaba solo el Kárdex y la puerta)" % sorted(directas))
    total = 0
    for n in nombres:
        total += renombrar(n, js, solo_sin_comillas=True)
    informe.append("   %d reportes renombrados: %d cambios en .js (definiciones y llamadas; lo que va entre comillas se queda)" % (len(nombres), total))
    nl = fin_de(js["Controller_Reportes.js"])
    # La lista: el Kárdex entra, con el nombre que manda el navegador.
    parche(js, "Controller_Reportes.js",
           "  'getReporteAuditoriaDocumentos':1" + nl + "};",
           "  'getReporteAuditoriaDocumentos':1," + nl +
           "  // El Kárdex de un producto (Controller_Monitor.js). Fase 0 (26/11/2026): era el único reporte que el navegador llamaba" + nl +
           "  // directo, sin token; ahora entra por aquí como los demás." + nl +
           "  'getReporteKardex':1" + nl + "};",
           "el Kárdex en la lista de permitidos")
    parche(js, "Controller_Reportes.js",
           "function getReporteSeguro(funcName, filtros, token) {" + nl +
           "  if (!_REPORTES_PERMITIDOS[funcName] || typeof globalThis[funcName] !== 'function') {" + nl +
           "    throw new Error(\"Reporte no permitido: \" + funcName);" + nl +
           "  }" + nl +
           "  const res = globalThis[funcName](filtros || {}) || {};",
           "function getReporteSeguro(funcName, filtros, token) {" + nl +
           "  // Fase 0 (26/11/2026): las getReporte* son privadas (terminan en «_») y solo se llega a ellas por aquí. El navegador" + nl +
           "  // sigue mandando el nombre de siempre; aquí se busca la función privada. Sin una sesión viva no contesta." + nl +
           "  if (!_REPORTES_PERMITIDOS[funcName] || typeof globalThis[funcName + '_'] !== 'function') {" + nl +
           "    throw new Error(\"Reporte no permitido: \" + funcName);" + nl +
           "  }" + nl +
           "  if (!_reporteSesionViva_(token)) throw new Error('Tu sesión venció. Vuelve a entrar.');" + nl +
           "  const res = globalThis[funcName + '_'](filtros || {}) || {};",
           "getReporteSeguro")
    parche(js, "Controller_Reportes.js",
           "/**" + nl + " * Elimina las claves de DINERO (RD$/costos) de un resultado de reporte, dejando",
           "/**" + nl +
           " * ¿El token es de una sesión viva? La sesión la guarda el acceso en la caché del script (wms_tok_<token>, 6 horas)." + nl +
           " * Aquí solo se mira que exista y tenga su usuario; quién es y qué puede ver lo resuelve cada reporte como hasta ahora." + nl +
           " */" + nl +
           "function _reporteSesionViva_(token) {" + nl +
           "  token = String(token == null ? '' : token);" + nl +
           "  if (!/^[0-9a-f-]{36}$/i.test(token)) return false;" + nl +
           "  try {" + nl +
           "    var raw = CacheService.getScriptCache().get('wms_tok_' + token), s = raw ? JSON.parse(raw) : null;" + nl +
           "    return !!(s && s.id);" + nl +
           "  } catch (e) { return false; }" + nl +
           "}" + nl + nl +
           "/**" + nl + " * Elimina las claves de DINERO (RD$/costos) de un resultado de reporte, dejando",
           "_reporteSesionViva_")
    # El Kárdex acepta sus cuatro datos sueltos (como lo llama el servidor) o juntos en un objeto (como llegan por la puerta).
    nlm = fin_de(js["Controller_Monitor.js"])
    parche(js, "Controller_Monitor.js",
           "function getReporteKardex_(sku, sucursal, fechaInicio, fechaFin) {" + nlm,
           "function getReporteKardex_(sku, sucursal, fechaInicio, fechaFin) {" + nlm +
           "  // Fase 0 (26/11/2026): por getReporteSeguro llega un solo objeto {sku, suc, ini, fin}; el servidor la sigue llamando con los cuatro datos." + nlm +
           "  if (sku && typeof sku === 'object') { fechaFin = sku.fin; fechaInicio = sku.ini; sucursal = sku.suc; sku = sku.sku; }" + nlm,
           "el Kárdex recibe un objeto")
    parche(html, "JS_Monitor.html",
           "const data = await runGoogleScript('getReporteKardex', sku, suc, ini, fin);",
           "const data = await runGoogleScript('getReporteSeguro', 'getReporteKardex', { sku: sku, suc: suc, ini: ini, fin: fin }, currentUser ? currentUser.token : '');",
           "la llamada del Kárdex en el navegador")
    informe.append("   getReporteSeguro: exige sesión y busca «nombre_»; el Kárdex entra por ahí")


CAMBIOS = [
    (0, "Guardias.js", cambio_0),
    (1, "ejecutarConsultaSQL", cambio_renombre("ejecutarConsultaSQL")),
    (2, "getDbConfig", cambio_renombre("getDbConfig")),
    (3, "el exportador", cambio_3),
    (4, "getEmailsPorAlmacen", cambio_renombre("getEmailsPorAlmacen")),
    (5, "sincronizarMaestrosDesdeSQL y el menú", cambio_5),
    (6, "configurarConexionSIC y su menú", cambio_6),
    (7, "las getReporte* y getReporteSeguro", cambio_7),
]


def sobras(carpeta):
    """Después de la tanda: ningún nombre viejo queda vivo. Devuelve la lista de lo que quedó."""
    js, html = leer(carpeta)
    quedan = []
    for nombre in list(ESPERADO["clon"]) + reportes_viejos(js):
        en_js, cit_js, en_html, defs, _ = medir(nombre, js, html)
        if nombre.startswith("getReporte"):
            vivos = en_js - cit_js      # lo citado es la lista de permitidos
            if vivos or defs:
                quedan.append("%s: %d apariciones sin comillas en .js" % (nombre, vivos))
        elif en_js or en_html:
            quedan.append("%s: %d en .js y %d en .html" % (nombre, en_js, en_html))
    directas = re.findall(r"runGoogleScript\(\s*'(getReporte[A-Za-z0-9]*)'", "\n".join(html.values()))
    if sorted(set(directas)) != ["getReporteSeguro"]:
        quedan.append("el navegador llama directo a %s" % sorted(set(directas)))
    publicas = sorted(n for n in set(re.findall(r"(?m)^(?:async\s+)?function\s+(getReporte[A-Za-z0-9_]*)\s*\(", "\n".join(js.values())))
                      if not n.endswith("_") and n not in REPORTES_FUERA)
    if publicas:
        quedan.append("siguen públicas: %s" % ", ".join(publicas))
    return quedan


def reportes_viejos(js):
    """Los nombres públicos de los reportes ya renombrados: los de las funciones getReporteX_ sin su «_»."""
    nombres = set()
    for t in js.values():
        nombres.update(n[:-1] for n in re.findall(r"(?m)^(?:async\s+)?function\s+(getReporte[A-Za-z0-9]*_)\s*\(", t))
    return sorted(nombres)


def main():
    p = argparse.ArgumentParser(description="Fase 0, primera tanda: aplicar los cambios a una carpeta del WMS")
    p.add_argument("carpeta")
    p.add_argument("--base", choices=("clon", "original"))
    p.add_argument("--medir", action="store_true")
    p.add_argument("--cambio", type=int)
    p.add_argument("--todo", action="store_true")
    p.add_argument("--sobras", action="store_true")
    a = p.parse_args()
    try:
        if a.sobras:
            quedan = sobras(a.carpeta)
            print("sobras: %s" % ("ninguna" if not quedan else "%d" % len(quedan)))
            for q in quedan:
                print("   " + q)
            return 1 if quedan else 0
        if not a.base:
            raise Alto("falta --base clon|original")
        js, html = leer(a.carpeta)
        antes_js, antes_html = dict(js), dict(html)
        if a.medir:
            informe = []
            for nombre in ESPERADO[a.base]:
                comprobar(nombre, a.base, js, html, informe)
            nombres = reportes(js)
            informe.append("   getReporte*: %d funciones sin la puerta" % len(nombres))
            print("\n".join(informe))
            print("todo como se midió al planear")
            return 0
        cuales = [c for c in CAMBIOS if a.todo or c[0] == a.cambio]
        if not cuales:
            raise Alto("falta --cambio N (0 a 7), --todo o --medir")
        for n, titulo, aplicar in cuales:
            informe = []
            aplicar(a.base, js, html, informe)
            print("cambio %d · %s" % (n, titulo))
            print("\n".join(informe))
        tocados = [k for k in js if js[k] != antes_js.get(k)] + [k for k in html if html[k] != antes_html.get(k)]
        for k in tocados:
            escribir(a.carpeta, k, js.get(k) if k in js else html[k])
        print("archivos escritos: %d (%s)" % (len(tocados), ", ".join(sorted(tocados))))
        return 0
    except Alto as e:
        print("ALTO: %s" % e)
        print("No se escribió ningún archivo.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
