# -*- coding: utf-8 -*-
"""
m2_buzon.py — M2 «Actuar», bloque 2 (02/12/2026): el buzon del WMS, del archivo a la capa de las acciones (sql/15_m2.sql).

    leer_buzon(carpeta)            el archivo que deja el WMS (mando_buzon.json): sus filas, tal como las escribio la gente
    tomar(cur, buzon)              las filas nuevas pasan a m2.accion como «pendiente» (una sola vez por origen y numero)
    procesar(cur, origen, ...)     cada pendiente, en el orden en que se hizo, pasa por el motor (m2.decidir)
    respuestas(cur, origen)        lo que vuelve al WMS: cada accion con su estado y su motivo, y donde esta cada caso
    antes(cur, carpeta, ...)       (pieza 4.5) antes de poner los dueños: la fecha de arranque de la capa y las decisiones de
                                   politica (b: el caso sale de la espera con 7 dias; c: termina aceptado por politica)
    recuentos(cur, origen, ...)    (pieza 4.6) en que va cada recuento pedido; el que termino sin cuadrar, o que no se hizo,
                                   devuelve el caso a su dueño
    trabajos_wms(cur, ...)         (pieza 4.6) lo que el WMS hace con lo aceptado: la tarea de recuento y el numero del SIC

    contexto_de(...)               quien es quien en cada caso (dueño, Encargado, firmas, quien registra, quien conto)
    quien_conto(cur, conteos)      los usuarios asignados a cada conteo y a su cadena de recuentos (copia del WMS)
    comprobador(cur)               mira en el SIC (lo que ya leyo la revision) el documento de «Ajustado en el SIC»

Nada de esto escribe en el WMS ni en el SIC; en la base solo toca el esquema m2. Todavia no lo llama nadie: se conecta a
mando.py cuando el lado del WMS este hecho.
"""
import datetime as dt
import json
import re
from pathlib import Path

import cierre_conteos as Q
import m2
import m2_comparar as MC
import m2_escalera as ME
import mando as M
import pareo as P

ARCHIVO_BUZON = "mando_buzon.json"
FORMATO_BUZON = 1
ORIGENES = ("prueba", "original")
ESPERA_DOCUMENTO_H = 24          # horas que una accion espera a que su documento del SIC llegue a la revision
CLASES_AJUSTE = (8, 9, 17, 18)   # las clases de ajuste del SIC (las mismas que mira la R12)
DIAS_RESPUESTA = 14              # cuantos dias de acciones vuelven al WMS


def _txt(v):
    return "" if v is None else str(v).strip()


def _fecha(texto):
    """La hora de la accion como la escribe el WMS: 'AAAA-MM-DD HH:MM:SS', hora de aqui (no la de toISOString, que es UTC)."""
    t = _txt(texto).replace("T", " ")
    for formato, largo in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d %H:%M", 16)):
        try:
            return dt.datetime.strptime(t[:largo], formato)
        except ValueError:
            continue
    return None


# ── El archivo ───────────────────────────────────────────────────────────────

def copias_de(carpeta, nombre):
    """
    El archivo y las copias con su mismo nombre que deja Drive para escritorio cuando en Drive hay dos archivos que se llaman
    igual: «mando_buzon.json», «mando_buzon (1).json»... (08/12/2026: dos vueltas del clon lo crearon a la vez el 07/12 y
    el WMS siguio escribiendo en la copia; el cierre leia el otro y no vio ninguna accion nueva). Nunca lanza.
    """
    p = Path(nombre)
    patron = re.compile("^" + re.escape(p.stem) + r"(?: \(\d+\))?" + re.escape(p.suffix) + "$")
    try:
        return sorted(x for x in Path(carpeta).iterdir() if patron.match(x.name) and x.is_file())
    except OSError:
        return []


def leer_buzon(carpeta, nombre=ARCHIVO_BUZON):
    """
    {estado, origen, generado, filas, descartadas, copias}. estado: ok · sin_buzon (no hay archivo) · ilegible. Una fila sin
    numero, sin usuario, sin caso o sin accion, o con campos demasiado largos, se descarta y se cuenta. Si Drive dejo copias
    con el mismo nombre (copias_de), se lee cada una y vale la que el WMS genero mas tarde: cada archivo trae las acciones de
    los ultimos 14 dias enteras, asi que la mas nueva trae todo. copias: cuantos archivos habia. Nunca lanza.
    """
    rutas = copias_de(carpeta, nombre)
    leidos = [_leer_un_buzon(r) for r in rutas]
    buenos = [x for x in leidos if x["estado"] == "ok"]
    if buenos:
        out = max(buenos, key=lambda x: (x["generado"], len(x["filas"])))
    elif any(x["estado"] == "ilegible" for x in leidos):
        out = next(x for x in leidos if x["estado"] == "ilegible")
    else:
        out = _leer_un_buzon(Path(carpeta) / nombre)
    out["copias"] = len(rutas)
    return out


def _leer_un_buzon(ruta):
    """Un archivo del buzon: {estado, origen, generado, filas, descartadas}. Nunca lanza."""
    out = {"estado": "sin_buzon", "origen": "", "generado": "", "filas": [], "descartadas": 0}
    try:
        if not ruta.is_file():
            return out
        d = json.loads(ruta.read_bytes().decode("utf-8"))
        if not isinstance(d, dict) or d.get("formato") != FORMATO_BUZON or _txt(d.get("origen")) not in ORIGENES \
                or not isinstance(d.get("filas"), list):
            return dict(out, estado="ilegible")
        out.update(estado="ok", origen=_txt(d["origen"]), generado=_txt(d.get("generado"))[:19])
        for f in d["filas"]:
            fila = None
            if isinstance(f, dict):
                datos = f.get("datos") if isinstance(f.get("datos"), dict) else {}
                fila = {"id": _txt(f.get("id")), "ts": _fecha(f.get("ts")), "usuario": m2._id(f.get("usuario")),
                        "caso": _txt(f.get("caso")), "accion": _txt(f.get("accion")),
                        "datos": json.dumps(datos, ensure_ascii=False, separators=(",", ":"))}
                if not (fila["id"] and fila["usuario"] and fila["caso"] and fila["accion"]) or len(fila["id"]) > 40 \
                        or len(fila["usuario"]) > 20 or len(fila["caso"]) > 200 or len(fila["accion"]) > 30 or len(fila["datos"]) > 2000:
                    fila = None
            if fila:
                out["filas"].append(fila)
            else:
                out["descartadas"] += 1
        return out
    except (OSError, ValueError, TypeError, AttributeError):
        return dict(out, estado="ilegible")


def tomar(cur, buzon):
    """Las filas que todavia no estan en m2.accion entran como «pendiente». Devuelve cuantas entraron."""
    if buzon.get("estado") != "ok":
        return 0
    n = 0
    for f in buzon["filas"]:
        if cur.execute("SELECT 1 FROM m2.accion WHERE origen = ? AND buzon_id = ?", buzon["origen"], f["id"]).fetchone():
            continue
        cur.execute("""INSERT INTO m2.accion (origen, buzon_id, ts_wms, usuario, caso, accion, datos)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""", buzon["origen"], f["id"], f["ts"], f["usuario"], f["caso"], f["accion"], f["datos"])
        n += 1
    return n


# ── Quien es quien ───────────────────────────────────────────────────────────

def config_de(carpeta, nombre=M.ARCHIVO_WMS):
    """
    {almacen: {Nivel4, Nivel5, FirmaTitular, FirmaAlterno, FirmaDesde, RegistraSIC, RegistraSICAlterno}} de la hoja
    WMS_Mando_Config que dejo el WMS en esa carpeta. Lo que falte sale vacio. Nunca lanza.
    """
    campos = ("Nivel4", "Nivel5", "FirmaTitular", "FirmaAlterno", "FirmaDesde", "RegistraSIC", "RegistraSICAlterno")
    try:
        d = json.loads((Path(carpeta) / nombre).read_bytes().decode("utf-8"))
        h = d["hojas"]["WMS_Mando_Config"]
        cols = [_txt(c) for c in h["columnas"]]
        out = {}
        for f in h["filas"]:
            fila = dict(zip(cols, f))
            almacen = M._id(fila.get("AlmacenID"))
            if almacen:
                out[almacen] = {k: (_txt(fila.get(k)) if k == "FirmaDesde" else M._id(fila.get(k))) for k in campos}
        return out
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def renglones_de_los_casos(cur):
    """{caso: {"conteos": {conteo}, "lineas": [(articulo, almacen, diferencia)]}} de los renglones abiertos de cada caso."""
    out = {}
    for caso, conteo, articulo, almacen, dif in cur.execute("""
            SELECT CASE WHEN h.aislado_por IS NOT NULL THEN 'X' ELSE '' END + """ + M.LLAVE + """,
                   h.conteo_wms, h.articulo_id, h.almacen_id, CAST(h.diferencia AS float)
            FROM aud.hallazgo h WHERE h.es_heredado = 0 AND h.estado IN """ + M.ABIERTOS).fetchall():
        x = out.setdefault(caso, {"conteos": set(), "lineas": []})
        if _txt(conteo):
            x["conteos"].add(_txt(conteo))
        if _txt(articulo):
            x["lineas"].append((_txt(articulo), almacen, dif or 0.0))
    return out


def asignados(cur):
    """{conteo: usuario asignado} de la ultima copia del WMS que cargo el cierre (la misma que lee cargar --conteos)."""
    lote = cur.execute("""SELECT TOP 1 extraccion_id FROM ctl.extraccion WHERE fuente = 'WMS' AND estado = 'ok'
                          ORDER BY extraccion_id DESC""").fetchone()
    out = {}
    if lote:
        for (valores,) in cur.execute("SELECT valores FROM stg.wms_hoja WHERE extraccion_id = ? AND hoja = 'WMS_Conteos_Header'",
                                      lote[0]).fetchall():
            h = json.loads(valores)
            if _txt(h.get("ConteoID")) and m2._id(h.get("UsuarioAsignado")):
                out[_txt(h["ConteoID"])] = m2._id(h.get("UsuarioAsignado"))
    return out


def quien_conto(cur, conteos):
    """
    {conteo: {usuarios}}: los asignados (UsuarioAsignado) del conteo y de todos los de su cadena (el original y sus
    recuentos: la misma raiz en mod.fct_conteo_wms), segun la ultima copia del WMS que cargo el cierre.
    """
    conteos = {_txt(c) for c in conteos if _txt(c)}
    if not conteos:
        return {}
    raiz = {_txt(a): _txt(b) or _txt(a) for a, b in cur.execute(
        "SELECT DISTINCT conteo_id, raiz_id FROM mod.fct_conteo_wms WHERE es_vigente = 1").fetchall()}
    cadena = {}
    for c, r in raiz.items():
        cadena.setdefault(r, set()).add(c)
    asignado = asignados(cur)
    out = {}
    for c in conteos:
        todos = cadena.get(raiz.get(c, c), {c}) | {c}
        out[c] = {asignado[x] for x in todos if asignado.get(x)}
    return out


def contexto_de(datos, tabla, config, renglones, contaron, tope_por_omision):
    """
    Una funcion caso -> m2.Caso con lo que se sabe hoy. datos: lo que mando.py publica en ESA carpeta (con dueños);
    tabla: mando.leer_tabla de esa carpeta; config: config_de; renglones: renglones_de_los_casos; contaron: quien_conto;
    tope_por_omision: el primer tope de firma (mando.firma_topes) si el almacen no trae el suyo.
    """
    casos = {c["id"]: c for c in datos.get("casos") or []}

    def uno(caso):
        c = casos.get(caso)
        if not c:
            return m2.Caso(caso, abierto=False)
        almacen = M._id(c.get("almacen"))
        cfg = config.get(almacen) or {}
        try:
            desde = float(cfg.get("FirmaDesde")) if _txt(cfg.get("FirmaDesde")) else float(tope_por_omision)
        except (TypeError, ValueError):
            desde = float(tope_por_omision)
        r = renglones.get(caso) or {"conteos": set(), "lineas": []}
        quienes = set()
        for conteo in r["conteos"]:
            quienes |= contaron.get(conteo, set())
        encargado = ((tabla.get("areas") or {}).get((M.sin_tildes("Inventario"), almacen)) or {}).get("dueno", "")
        return m2.Caso(caso, almacen=almacen, dueno=c.get("dueno"), nivel4=cfg.get("Nivel4") or ((tabla.get("config") or {}).get(almacen) or {}).get("nivel4"), nivel5=cfg.get("Nivel5"),
                       encargado=encargado, firma_titular=cfg.get("FirmaTitular"), firma_alterno=cfg.get("FirmaAlterno"), firma_desde=desde,
                       registra=cfg.get("RegistraSIC"), registra_alterno=cfg.get("RegistraSICAlterno"), contaron=quienes,
                       monto=c.get("monto") or 0, abierto=True, en_espera=bool(c.get("en_espera_de")), lineas=r["lineas"])
    return uno


# ── El documento del SIC ─────────────────────────────────────────────────────

def comprobador(cur):
    """
    Una funcion (caso, documento) -> (bien, motivo) que mira el documento en lo que la revision ya leyo del SIC
    (mod.fct_movimiento): que sea un ajuste (clases 8, 9, 17 o 18) y que traiga cada producto del caso, en su edificio,
    por su diferencia. Se compara como la R12 (cierre_conteos): por master y edificio (el 101 y el 102 son uno), en
    unidades del master y con su margen (el ERP redondea y el WMS no).
    bien = None: el documento todavia no aparece (la revision lee el SIC cada 30 minutos).
    """
    master = {P.cod(a): P.cod(m) for a, m in cur.execute(
        "SELECT articulo_id, master_id FROM mod.dim_articulo WHERE es_vigente = 1 AND master_id IS NOT NULL").fetchall()}
    edificio = {int(a): _txt(e) for a, e in cur.execute("SELECT almacen_id, edificio FROM mod.dim_almacen").fetchall()}
    del_edificio = lambda a: edificio.get(int(a), str(a)) if a is not None else ""   # noqa: E731

    def comprobar(c, documento):
        try:
            numero = int(_txt(documento))
        except ValueError:
            return False, "El número del documento tiene que ser un número."
        filas = cur.execute("""
            SELECT COALESCE(d.master_id, f.articulo_id), f.almacen_id, f.clase_id,
                   CAST(SUM(f.cantidad_firmada * COALESCE(d.factor_a_master, 1)) AS float)
            FROM mod.fct_movimiento f
            LEFT JOIN mod.dim_articulo d ON d.articulo_id = f.articulo_id AND d.es_vigente = 1
            WHERE f.documento = ? AND f.borrado_en_origen_ts IS NULL
            GROUP BY COALESCE(d.master_id, f.articulo_id), f.almacen_id, f.clase_id""", numero).fetchall()
        if not filas:
            return None, "El documento %d todavía no aparece en la revisión (lee el SIC cada 30 minutos)." % numero
        ajuste = {}
        for m, alm, clase, cant in filas:
            if int(clase) in CLASES_AJUSTE:
                k = (P.cod(m), del_edificio(alm))
                ajuste[k] = ajuste.get(k, 0.0) + float(cant or 0)
        if not ajuste:
            return False, "El documento %d no es un ajuste." % numero
        esperado = {}
        for articulo, almacen, dif in c.lineas:
            k = (master.get(P.cod(articulo)) or P.cod(articulo), del_edificio(almacen))
            esperado[k] = esperado.get(k, 0.0) + dif
        if not esperado:
            return False, "El caso no tiene renglones con producto: no hay contra qué comprobar el documento."
        for (m, ed), dif in sorted(esperado.items()):
            if (m, ed) not in ajuste:
                return False, "El documento %d no trae el producto %s en %s." % (numero, m, ed or "su almacén")
            cant = ajuste[(m, ed)]
            if abs(cant - dif) > max(Q.MARGEN_MIN, abs(dif) * Q.MARGEN_PCT):
                return False, "El documento %d ajusta %s del producto %s y la diferencia es %s." % (
                    numero, Q.fmt_dif(Q.red(cant)), m, Q.fmt_dif(Q.red(dif)))
        return True, ""
    return comprobar


# ── Procesar y responder ─────────────────────────────────────────────────────

def estado_de(cur, origen, caso):
    f = cur.execute("SELECT estado, justifico, valor_congelado, recuento_a FROM m2.caso WHERE origen = ? AND caso = ?", origen, caso).fetchone()
    return m2.Estado(f[0], f[1], None if f[2] is None else float(f[2]), f[3]) if f else m2.Estado()


def _guardar(cur, origen, caso, accion_id, r, ahora):
    e = r.despues
    if cur.execute("SELECT 1 FROM m2.caso WHERE origen = ? AND caso = ?", origen, caso).fetchone():
        cur.execute("""UPDATE m2.caso SET estado = ?, justifico = ?, recuento_a = ?, valor_congelado = ?, actualizado_ts = ?, accion_id = ?
                       WHERE origen = ? AND caso = ?""", e.estado, e.justifico or None, e.recuento_a or None, e.valor_congelado, ahora,
                    accion_id, origen, caso)
    else:
        cur.execute("""INSERT INTO m2.caso (origen, caso, estado, justifico, recuento_a, valor_congelado, actualizado_ts, accion_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", origen, caso, e.estado, e.justifico or None, e.recuento_a or None,
                    e.valor_congelado, ahora, accion_id)


def procesar(cur, origen, contexto_fn, comprobar_fn=None, ahora=None, escalera_fn=None):
    """
    Cada accion pendiente de ese origen, en el orden en que se hizo, pasa por el motor. Devuelve {aceptadas, rechazadas,
    esperan}. Las de politica no: las decide antes() (pieza 4.5), que corre primero. Una que espera su documento mas de ESPERA_DOCUMENTO_H horas se rechaza. escalera_fn(caso, momento): donde
    estaba el caso en la escalera cuando la persona hizo la accion (bloque 3); sin ella, el motor decide como en el bloque 2.
    """
    ahora = (ahora or dt.datetime.now()).replace(microsecond=0)
    cuenta = {"aceptadas": 0, "rechazadas": 0, "esperan": 0}
    pendientes = cur.execute("""
        SELECT accion_id, usuario, caso, accion, datos, recibida_ts, ts_wms FROM m2.accion
        WHERE origen = ? AND estado = 'pendiente' AND accion <> ?
        ORDER BY ISNULL(ts_wms, recibida_ts), accion_id""", origen, m2.ACCION_POLITICA).fetchall()
    for accion_id, usuario, caso, accion, datos, recibida, ts_wms in pendientes:
        try:
            d = json.loads(datos) if datos else {}
        except ValueError:
            d = {}
        esc = escalera_fn(caso, ts_wms or recibida) if escalera_fn else None
        r = m2.decidir(accion, usuario, d, contexto_fn(caso), estado_de(cur, origen, caso), comprobar_fn, esc=esc)
        if r.aceptada is None:
            if ahora - recibida > dt.timedelta(hours=ESPERA_DOCUMENTO_H):
                r.aceptada, r.motivo = False, r.motivo + " Pasaron %d horas: no entra." % ESPERA_DOCUMENTO_H
            else:
                cur.execute("UPDATE m2.accion SET motivo = ? WHERE accion_id = ?", r.motivo[:400], accion_id)
                cuenta["esperan"] += 1
                continue
        if r.aceptada:
            _guardar(cur, origen, caso, accion_id, r, ahora)
            cur.execute("""INSERT INTO m2.evento (origen, caso, ts, accion, usuario, antes, despues, detalle, accion_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", origen, caso, ahora, accion, usuario, r.antes.estado,
                        r.despues.estado, (r.detalle or "")[:400] or None, accion_id)
            cur.execute("UPDATE m2.accion SET estado = 'aceptada', motivo = NULL, decidida_ts = ? WHERE accion_id = ?", ahora, accion_id)
            cuenta["aceptadas"] += 1
        else:
            cur.execute("UPDATE m2.accion SET estado = 'rechazada', motivo = ?, decidida_ts = ? WHERE accion_id = ?",
                        r.motivo[:400], ahora, accion_id)
            cuenta["rechazadas"] += 1
    return cuenta


def respuestas(cur, origen, ahora=None, dias=DIAS_RESPUESTA, trabajos=None):
    """
    Lo que vuelve al WMS en centro_mando.json: {acciones: [{id, estado, motivo, decidida}], casos: {caso: {estado, texto,
    monto_congelado}}}. Las acciones de los ultimos `dias`; los casos que no estan «abiertos» en M2. El valor congelado va
    con «monto» en el nombre: la red del WMS para los niveles 1 a 3 (_mandoSinDinero_) quita toda llave asi.
    Pieza 4.6: `trabajos` ({buzon_id: {tarea | referencia}}, de trabajos_wms) se suma a su accion.
    """
    ahora = ahora or dt.datetime.now()
    acciones = [dict({"id": _txt(r[0]), "estado": _txt(r[1]), "motivo": _txt(r[2]), "decidida": r[3].strftime("%Y-%m-%d %H:%M") if r[3] else ""},
                     **(trabajos or {}).get(_txt(r[0]), {}))
                for r in cur.execute("""SELECT buzon_id, estado, motivo, decidida_ts FROM m2.accion
                                        WHERE origen = ? AND recibida_ts >= ? ORDER BY accion_id""",
                                     origen, ahora - dt.timedelta(days=dias)).fetchall()]
    casos = {_txt(r[0]): {"estado": _txt(r[1]), "texto": m2.TEXTO_ESTADO.get(_txt(r[1]), _txt(r[1])),
                          "monto_congelado": None if r[2] is None else float(r[2])}
             for r in cur.execute("SELECT caso, estado, valor_congelado FROM m2.caso WHERE origen = ? AND estado <> 'abierto'", origen).fetchall()}
    return {"acciones": acciones, "casos": casos}


def quien_puede(cur, origen, casos, ctx, posiciones=None, segunda=None):
    """
    Bloque 4, pieza 4.2 (08/12/2026): {caso: ({usuario: [acciones]}, [quienes contaron])} de los casos que se publican, con
    las reglas del motor (m2.puede) y donde esta cada caso en M2 y en la escalera (posiciones: {caso: Posicion}; None si la
    escalera no corre). Sin montos. Quienes contaron va para «Pedir recuento»: a ellos no se les pide.
    Pieza 4.4: si `segunda` es un dict, se llena con {caso: segunda_de(...)} (si el ajuste lleva segunda firma).
    """
    estados = {_txt(r[0]): m2.Estado(_txt(r[1]), r[2], None if r[3] is None else float(r[3]), r[4]) for r in cur.execute(
        "SELECT caso, estado, justifico, valor_congelado, recuento_a FROM m2.caso WHERE origen = ?", origen).fetchall()}
    out = {}
    for c in casos:
        k = _txt(c.get("id"))
        if not k:
            continue
        x = ctx(k)
        esc = (posiciones or {}).get(k) if posiciones is not None else None
        out[k] = (m2.puede(x, estados.get(k) or m2.Estado(), esc), sorted(x.contaron))
        if segunda is not None:
            segunda[k] = segunda_de(x, estados.get(k) or m2.Estado())
    return out


# ── Bloque 4, pieza 4.6 (09/12/2026): el recuento y el numero del SIC, en el WMS ──
#
# Quien opera, 09/12/2026 («a, a, a, a»): (1a) la tarea de recuento nace cuando el cierre acepta «Pedir recuento»: el WMS
# la crea al cargar esta revision, con lo que le manda el cierre (tarea: a quien, el almacen, el producto, el conteo del
# caso y la referencia con que el cierre la reconoce); (2a) el numero del SIC de un conteo «Cerrado con ajuste» entra solo
# desde el caso: cuando el cierre acepta «Ajustado en el SIC», el WMS lo copia a los conteos del caso (referencia).
# Lo que hace el WMS lo cuenta su buzon (columna Hecho); el cierre no lo necesita saber: sigue la tarea en la copia del WMS.

REF_RECUENTO = "Centro de mando · %s"     # la ReferenciaOrigen de la tarea: con ella el cierre la encuentra en el WMS
SIGUE_RECUENTO = ("original",)            # las capas cuyo WMS es el que carga el cierre (la copia del original)
TAREA_ARTICULOS = 20                      # un caso con mas productos que estos no manda tarea (el WMS no la crea)


def referencia_recuento(c):
    """La ReferenciaOrigen de la tarea de recuento de un caso publicado: con su codigo (el que ve la gente), o su llave."""
    return REF_RECUENTO % (_txt((c or {}).get("codigo")) or _txt((c or {}).get("id")))


def lineas_de_los_casos(cur, casos):
    """
    {caso: [(conteo, articulo, almacen, nombre)]} de TODOS los renglones de esos casos, abiertos o ya cerrados (el numero
    del SIC se copia cuando la revision ya pudo haber cerrado el caso). La misma llave de renglones_de_los_casos.
    """
    casos = {_txt(c) for c in casos if _txt(c)}
    out = {}
    if not casos:
        return out
    for caso, conteo, articulo, almacen, nombre in cur.execute("""
            SELECT CASE WHEN h.aislado_por IS NOT NULL THEN 'X' ELSE '' END + """ + M.LLAVE + """,
                   h.conteo_wms, h.articulo_id, h.almacen_id, d.nombre
            FROM aud.hallazgo h LEFT JOIN mod.dim_articulo d ON d.articulo_id = h.articulo_id AND d.es_vigente = 1
            WHERE h.es_heredado = 0 AND (NULLIF(h.conteo_wms, '') IS NOT NULL OR NULLIF(h.articulo_id, '') IS NOT NULL)""").fetchall():
        if _txt(caso) in casos:
            out.setdefault(_txt(caso), []).append((_txt(conteo), _txt(articulo), almacen, _txt(nombre)))
    return out


def tareas_wms(cur):
    """
    {conteo: {ref, padre, creado, estado, asignado}} de la ultima copia del WMS que cargo el cierre (la misma de asignados):
    lo que el cierre necesita para seguir un recuento. creado: la FechaCreacion del WMS, hora de aqui.
    """
    lote = cur.execute("""SELECT TOP 1 extraccion_id FROM ctl.extraccion WHERE fuente = 'WMS' AND estado = 'ok'
                          ORDER BY extraccion_id DESC""").fetchone()
    out = {}
    if lote:
        for (valores,) in cur.execute("SELECT valores FROM stg.wms_hoja WHERE extraccion_id = ? AND hoja = 'WMS_Conteos_Header'",
                                      lote[0]).fetchall():
            h = json.loads(valores)
            k = _txt(h.get("ConteoID"))
            if k:
                out[k] = {"ref": _txt(h.get("ReferenciaOrigen")), "padre": _txt(h.get("ConteoPadreID")),
                          "creado": _fecha(_txt(h.get("FechaCreacion"))), "estado": _txt(h.get("Estado")),
                          "asignado": m2._id(h.get("UsuarioAsignado"))}
    return out


def tareas_del_recuento(tareas, ref, persona, desde):
    """
    Las tareas de un recuento pedido: las que el WMS creo con esa referencia, para esa persona, despues de la accion; y las
    que salieron de ellas al reenviarlas (su ConteoPadreID). Devuelve [conteo] en orden.
    """
    raiz = sorted(k for k, x in tareas.items() if x["ref"] == ref and x["asignado"] == persona and x["creado"] and x["creado"] >= desde)
    todas, cola = list(raiz), list(raiz)
    while cola:
        padre = cola.pop(0)
        for k in sorted(k for k, x in tareas.items() if x["padre"] == padre and k not in todas):
            todas.append(k)
            cola.append(k)
    return todas


def recuentos(cur, origen, casos_pub, ahora, tareas=None, dias=DIAS_RESPUESTA):
    """
    En que va cada recuento pedido en los ultimos `dias` (el ultimo de cada caso). En la capa del original (SIGUE_RECUENTO)
    lo busca en la copia del WMS: si termino y el caso sigue publicado y «en recuento», el caso vuelve a «abierto» con un
    evento del cierre (recuento_hecho o recuento_no_hecho, sin accion del buzon: la escalera no lo cuenta y el plazo no se
    detiene). En la del clon solo dice «pedido»: la tarea vive en el clon y el cierre no lo carga.
    Devuelve ({caso: {a, estado, texto, desde, tareas}}, {pedidos, en_curso, hechos, no_hechos, vuelven}). Sin montos.
    """
    pub = {_txt(c.get("id")): c for c in casos_pub or []}
    cuenta = {"pedidos": 0, "en_curso": 0, "hechos": 0, "no_hechos": 0, "vuelven": 0}
    ultimo = {}
    for caso, momento, datos, evento_id in cur.execute("""
            SELECT e.caso, COALESCE(a.ts_wms, e.ts), a.datos, e.evento_id FROM m2.evento e JOIN m2.accion a ON a.accion_id = e.accion_id
            WHERE e.origen = ? AND e.accion = 'recontar' AND COALESCE(a.ts_wms, e.ts) >= ?
            ORDER BY COALESCE(a.ts_wms, e.ts), e.evento_id""", origen, ahora - dt.timedelta(days=dias)).fetchall():
        try:
            persona = m2._id((json.loads(datos) if datos else {}).get("persona"))
        except (ValueError, AttributeError):
            persona = ""
        ultimo[_txt(caso)] = (momento, persona)
    if not ultimo:
        return {}, cuenta
    cerrados = {}
    for caso, accion, ts in cur.execute("""SELECT caso, accion, ts FROM m2.evento WHERE origen = ? AND accion IN (?, ?) AND accion_id IS NULL""",
                                        origen, m2.EVENTO_RECUENTO["hecho"], m2.EVENTO_RECUENTO["no_hecho"]).fetchall():
        k = _txt(caso)
        if k in ultimo and ts >= ultimo[k][0]:
            cerrados[k] = "hecho" if _txt(accion) == m2.EVENTO_RECUENTO["hecho"] else "no_hecho"
    sigue = origen in SIGUE_RECUENTO
    if sigue and tareas is None:
        tareas = tareas_wms(cur)
    out = {}
    for caso, (desde, persona) in sorted(ultimo.items()):
        lista = []
        if caso in cerrados:
            fin = cerrados[caso]
        elif sigue:
            lista = tareas_del_recuento(tareas or {}, referencia_recuento(pub.get(caso) or {"id": caso}), persona, desde)
            fin = m2.fin_de_recuento([tareas[k]["estado"] for k in lista])
            estado = estado_de(cur, origen, caso)
            if fin in m2.EVENTO_RECUENTO and caso in pub and estado.estado == "en_recuento":
                cur.execute("""UPDATE m2.caso SET estado = 'abierto', recuento_a = NULL, actualizado_ts = ? WHERE origen = ? AND caso = ?""",
                            ahora, origen, caso)
                cur.execute("""INSERT INTO m2.evento (origen, caso, ts, accion, usuario, antes, despues, detalle, accion_id)
                               VALUES (?, ?, ?, ?, ?, 'en_recuento', 'abierto', ?, NULL)""", origen, caso, ahora, m2.EVENTO_RECUENTO[fin],
                            "cierre", ((m2.TEXTO_RECUENTO[fin] % persona) + " " + ", ".join(lista))[:400])
                cuenta["vuelven"] += 1
        else:
            fin = "pedido"
        cuenta[{"pedido": "pedidos", "en_curso": "en_curso", "hecho": "hechos", "no_hecho": "no_hechos"}[fin]] += 1
        out[caso] = {"a": persona, "estado": fin, "texto": m2.TEXTO_RECUENTO[fin] % persona,
                     "desde": desde.strftime("%Y-%m-%d %H:%M"), "tareas": lista[:5]}
    return out, cuenta


def trabajos_wms(cur, origen, casos_pub, renglones, ahora, dias=DIAS_RESPUESTA):
    """
    {buzon_id: {...}}: lo que el WMS tiene que hacer con lo aceptado en los ultimos `dias`.
        recontar      {tarea: {referencia, persona, almacen, padre, articulos: [{articulo, nombre}]}}, solo mientras el caso
                      siga abierto y tenga producto (si ya se cerro, no hay nada que contar)
        ajustado_sic  {referencia: {documento, conteos}}: los conteos del WMS del caso, para copiarles el numero del SIC
    El WMS hace cada uno una sola vez (lo anota en su buzon). Sin montos.
    """
    pub = {_txt(c.get("id")): c for c in casos_pub or []}
    filas = cur.execute("""SELECT a.buzon_id, a.caso, a.accion, a.datos FROM m2.accion a
                           WHERE a.origen = ? AND a.estado = 'aceptada' AND a.accion IN ('recontar', 'ajustado_sic') AND a.recibida_ts >= ?""",
                        origen, ahora - dt.timedelta(days=dias)).fetchall()
    if not filas:
        return {}
    lineas = lineas_de_los_casos(cur, {_txt(r[1]) for r in filas})
    out = {}
    for buzon_id, caso, accion, datos in filas:
        caso = _txt(caso)
        try:
            d = json.loads(datos) if datos else {}
        except ValueError:
            d = {}
        mias = lineas.get(caso) or []
        conteos = sorted({x[0] for x in mias if re.match(r"^[A-Z]{3}-\d{8}", x[0])})
        if accion == "recontar":
            abiertas = (renglones.get(caso) or {}).get("lineas") or []
            if caso not in pub or not abiertas:
                continue
            articulos, vistos = [], set()
            for conteo, articulo, almacen, nombre in mias:
                if articulo and articulo not in vistos and any(P.cod(articulo) == P.cod(a) for a, _al, _d in abiertas):
                    vistos.add(articulo)
                    articulos.append({"articulo": articulo, "nombre": nombre[:120]})
            almacen = next((str(int(al)) for _a, al, _d in abiertas if al is not None), M._id(pub[caso].get("almacen")))
            if not articulos or len(articulos) > TAREA_ARTICULOS or not almacen:
                continue
            out[_txt(buzon_id)] = {"tarea": {"referencia": referencia_recuento(pub[caso]), "persona": m2._id(d.get("persona")),
                                             "almacen": almacen, "padre": max(conteos, key=lambda x: (x[4:12], x)) if conteos else "",
                                             "articulos": articulos}}       # el padre: el conteo más nuevo del caso (por su fecha)
        elif conteos and _txt(d.get("documento")):
            out[_txt(buzon_id)] = {"referencia": {"documento": _txt(d.get("documento"))[:15], "conteos": conteos[:10]}}
    return out


# ── Bloque 4, pieza 4.4 (08/12/2026): si el ajuste lleva segunda firma ──────

SEGUNDA_PUBLICA = ("ajuste_visto_bueno", "ajuste_segunda_firma")


def segunda_de(c, e):
    """
    Para la pantalla, sin montos: «no», «tope» (pasa del tope del almacen) o «conto» (el Encargado de Almacen conto la
    linea), con la regla del motor (m2.necesita_segunda_firma). Solo en los casos que esperan el visto bueno o la segunda
    firma; en los demas, vacio (la pantalla no adivina). Al nivel 3 el WMS le cambia el porque por «si»: el tope es dinero.
    """
    if e.estado not in SEGUNDA_PUBLICA:
        return ""
    lleva, _ = m2.necesita_segunda_firma(c)
    if not lleva:
        return "no" if e.estado == "ajuste_visto_bueno" else ""
    return "conto" if c.encargado and c.encargado in c.contaron else "tope"


# ── En cada vuelta del cierre (mando.py) ─────────────────────────────────────

def hay_capa(cur):
    """¿Ya se corrio sql/15_m2.sql en esta base?"""
    return cur.execute("SELECT OBJECT_ID('m2.accion')").fetchone()[0] is not None


def _origen_de(buzon, tabla):
    """El del buzon; si no hay buzon, el de la tabla de esa carpeta; si tampoco, «prueba». Lo pone el servidor del WMS."""
    if buzon.get("estado") == "ok":
        return buzon["origen"]
    o = _txt((tabla or {}).get("origen")).lower()
    return o if o in ORIGENES else "prueba"


def atender(cur, carpeta, datos, tabla, ahora=None, buzon=None, previo=None):
    """
    Lo que M2 hace en cada vuelta, para UNA carpeta de MANDO_SALIDA, con lo que se va a publicar ahi (`datos`, ya con los
    dueños de su tabla): toma las acciones nuevas de su buzon, decide las pendientes y devuelve una copia de `datos` con:
        m2       {estado, origen, descartadas, tomadas, aceptadas, rechazadas, esperan, acciones, casos, escalera, falla}
                 estado: ok · sin_buzon · ilegible (el archivo no se pudo leer: se contesta igual lo ya decidido) ·
                 sin_capa (falta sql/15_m2.sql) · falla (algo salio mal: no se guarda nada de esta vuelta)
        y en cada caso, m2_estado y m2_texto (vacios si en M2 sigue «abierto»).
    La escalera (bloque 3, m2_escalera.py), si ya se corrio sql/16_m2_escalera.sql y la tabla de «Quien responde» se pudo
    leer: m2.escalera dice cuantos casos hay en cada paso y nivel, y cada caso lleva m2_paso, m2_nivel, m2_tiene, m2_vence,
    m2_marcado y m2_vencio (sin montos).
    Los botones (bloque 4, pieza 4.2, 08/12/2026): cada caso lleva m2_puede ({usuario: [acciones]}, de m2.puede) y
    m2_contaron (quienes contaron sus lineas); m2.puede cuenta cuantos casos tienen alguna accion. Sin montos.
    Pieza 4.4 (08/12/2026): y m2_segunda (segunda_de: no · tope · conto, o vacio).
    Bloque 4 (08/12/2026): y m2_cmp, la comparacion con el conteo anterior de los casos de conteo (m2_comparar.py; None en
    los demas). Solo lee, fuera de la transaccion de M2: si falla, los casos salen sin ella y m2.comparacion lo dice.
    Pieza 4.5 (08/12/2026): `previo` es lo que devolvio antes() para esta carpeta: su buzon (no se lee dos veces), la fecha
    de arranque de la capa (la escalera usa esa, la misma de las portadas) y lo de politica; van en m2.fecha y m2.politica.
    Pieza 4.6 (09/12/2026): cada caso con un recuento pedido en 14 dias lleva m2_recuento (recuentos: a quien, en que va y
    su texto); m2.recuento cuenta cuantos van en cada paso; y lo aceptado que el WMS tiene que hacer (la tarea de recuento,
    el numero del SIC) va en su accion (trabajos_wms).
    Todo lo de una vuelta va en una sola transaccion: o queda entero o no queda. Si la conexion ya venia en una transaccion
    de quien llama (un banco), no se confirma aqui: si algo falla se vuelve al punto en que M2 empezo (SAVE TRANSACTION) y
    lo de quien llama queda como estaba. Nunca lanza: si M2 falla, el Centro de mando se publica igual (sin respuestas
    nuevas) y el estado lo dice.
    """
    ahora = (ahora or dt.datetime.now()).replace(microsecond=0)
    # La vuelta de verdad llega con la conexion en autocommit; un banco, con su transaccion (que deshace al final).
    propia = bool(getattr(getattr(cur, "connection", None), "autocommit", False))
    if buzon is None and previo is not None:
        buzon = previo.get("buzon")
    buzon = buzon if buzon is not None else leer_buzon(carpeta)
    m = {"estado": buzon.get("estado", "sin_buzon"), "origen": _origen_de(buzon, tabla), "descartadas": buzon.get("descartadas", 0),
         "copias": buzon.get("copias", 0), "tomadas": 0, "aceptadas": 0, "rechazadas": 0, "esperan": 0, "acciones": [], "casos": {}, "escalera": {"estado": "sin_capa"},
         "puede": {"casos": 0, "acciones": 0}, "recuento": {}, "falla": ""}
    if previo is not None:
        m["fecha"], m["politica"] = publica_fecha(previo.get("fecha")), previo.get("politica") or {"estado": "no_corrio"}
    posiciones, botones, segundas, recuento = {}, {}, {}, {}
    renglones = None
    out = dict(datos)
    con, antes, punto = None, None, False
    try:
        if not hay_capa(cur):
            m["estado"] = "sin_capa"
        else:
            con = cur.connection
            antes = con.autocommit          # True: la transaccion es de aqui; False: es de quien llama
            if antes:
                con.autocommit = False
            elif cur.execute("SELECT @@TRANCOUNT").fetchone()[0]:
                cur.execute("SAVE TRANSACTION m2_vuelta")
                punto = True
            m["tomadas"] = tomar(cur, buzon) + int((previo or {}).get("tomadas") or 0)
            pendientes = {_txt(r[0]) for r in cur.execute(
                "SELECT DISTINCT caso FROM m2.accion WHERE origen = ? AND estado = 'pendiente'", m["origen"]).fetchall()}
            capa3 = ME.hay_capa(cur)
            if capa3 and (datos.get("responsables") or {}).get("estado", "ok") != "ok":
                m["escalera"], capa3 = {"estado": "sin_tabla"}, False        # sin dueños no se sabe a quien sube nada
            esc_fn = None
            renglones = renglones_de_los_casos(cur)
            # Quien conto: lo necesitan las acciones de esta vuelta, los casos que esperan una firma o su registro y, desde la
            # pieza 4.2 (08/12/2026), todos los que se publican: los botones dicen quien puede firmar y a quien no se le pide
            # el recuento.
            necesitan = pendientes | {_txt(c.get("id")) for c in datos.get("casos") or []} | {_txt(r[0]) for r in cur.execute(
                "SELECT caso FROM m2.caso WHERE origen = ? AND estado IN ('ajuste_segunda_firma', 'ajuste_firmado')", m["origen"]).fetchall()}
            conteos = set()
            for k in necesitan:
                conteos |= (renglones.get(k) or {}).get("conteos", set())
            topes = (datos.get("montos") or {}).get("topes") or [5000]
            ctx = contexto_de(datos, tabla or {}, config_de(carpeta), renglones, quien_conto(cur, conteos), topes[0])
            if capa3:
                pe, habil, ini = ME.parametros(cur, m["origen"]), M.calendario(cur), ME.inicios(cur)
                if previo is not None and (previo.get("fecha") or {}).get("fuente") in ("tabla", "guardada", "ninguna"):
                    pe["fecha_arranque"] = previo["fecha"]["valor"]       # la misma fecha con que se armaron las portadas
                pub = {c["id"]: c for c in datos.get("casos") or []}
                esc_fn = lambda caso, cuando: ME.posicion_de(pub.get(caso), ctx(caso),          # noqa: E731
                                                             ME.historias(cur, m["origen"], caso).get(caso, []), cuando, habil, pe,
                                                             ini.get(caso))
            if pendientes:
                m.update(procesar(cur, m["origen"], ctx, comprobador(cur), ahora, esc_fn))
            recuento, m["recuento"] = recuentos(cur, m["origen"], datos.get("casos") or [], ahora)
            if capa3:
                e = ME.escalar(cur, m["origen"], datos.get("casos") or [], ctx, ahora, habil, pe, ini)
                posiciones = e["casos"]
                m["escalera"] = dict(ME.resumen(e), estado="ok", arranque=pe["fecha_arranque"].isoformat() if pe["fecha_arranque"] else "")
            m.update(respuestas(cur, m["origen"], ahora, trabajos=trabajos_wms(cur, m["origen"], datos.get("casos") or [], renglones, ahora)))
            botones = quien_puede(cur, m["origen"], datos.get("casos") or [], ctx, posiciones if capa3 else None, segundas)
            m["puede"] = {"casos": sum(1 for x in botones.values() if x[0]), "acciones": sum(len(v) for x in botones.values() for v in x[0].values())}
            if antes:
                con.commit()
    except Exception as e:      # noqa: BLE001  (M2 no tumba la publicacion del Centro de mando)
        if con is not None:
            try:
                if punto:
                    cur.execute("ROLLBACK TRANSACTION m2_vuelta")
                else:           # la transaccion es de aqui, o la de quien llama todavia no tenia nada
                    con.rollback()
            except Exception:   # noqa: BLE001
                pass
        m.update(estado="falla", falla=str(e)[:200], tomadas=int((previo or {}).get("tomadas") or 0), aceptadas=0, rechazadas=0, esperan=0, acciones=[], casos={},
                 escalera={"estado": "falla"}, puede={"casos": 0, "acciones": 0}, recuento={})
        posiciones, botones, segundas, recuento = {}, {}, {}, {}
    finally:
        if con is not None and antes:
            con.autocommit = True
    # La comparacion con el conteo anterior (bloque 4, 08/12/2026). La cache (logs/m2_comparacion.json) solo la usa la vuelta
    # de verdad: con la transaccion de un banco se arma sin guardarla.
    comparaciones = {}
    try:
        comparaciones, m["comparacion"] = MC.de_los_casos(cur, datos.get("casos") or [],
                                                          renglones if renglones is not None else renglones_de_los_casos(cur),
                                                          ahora, MC.CACHE if propia else None)
    except Exception as e:      # noqa: BLE001  (la comparacion no tumba nada: el caso sale sin ella)
        m["comparacion"] = {"estado": "falla", "falla": str(e)[:200]}
    por_caso = m["casos"]
    out["casos"] = [dict(c, m2_estado=(por_caso.get(c["id"]) or {}).get("estado", ""), m2_texto=(por_caso.get(c["id"]) or {}).get("texto", ""),
                         m2_puede=(botones.get(c["id"]) or ({}, []))[0], m2_contaron=(botones.get(c["id"]) or ({}, []))[1],
                         m2_segunda=segundas.get(c["id"], ""), m2_cmp=comparaciones.get(c["id"]), m2_recuento=recuento.get(c["id"]),
                         **(posiciones[c["id"]].publico() if c["id"] in posiciones else {}))
                    for c in datos.get("casos") or []]
    out["m2"] = m
    return out


# ── Bloque 4, pieza 4.5 (08/12/2026): la fecha de la capa y la decision de politica ──
#
# Respuestas de quien opera del 08/12/2026 («a, a, b»): (1a) una sola fecha por capa: la que el Admin pone en Repartir
# manda en la escalera y en las portadas (la de M1, mando.fecha_arranque, deja de usarse); (2a) «b» da 7 dias habiles desde
# la decision, como un caso nuevo; (3b) en el clon, PRB1 a PRB3 tambien registran la decision.
#
# Esto corre ANTES de poner los dueños (mando.por_carpeta, m2_pre): un caso que sale de la espera por «b» recibe su dueño en
# esta misma vuelta, y las portadas de esa carpeta salen con la fecha de su capa. Nada de esto toca aud.hallazgo ni la
# excepcion que aparta los casos: todo queda en la capa de M2 (m2.parametro, m2.accion, m2.caso, m2.evento).

DECIDIDAS_PUBLICA = 10           # cuantas decisiones ya tomadas vuelven al WMS (las mas nuevas)


class _Transaccion:
    """
    La transaccion de antes(), como la de atender(): propia si la conexion venia en autocommit (la vuelta de verdad); si ya
    venia en una (un banco), un SAVE TRANSACTION, y lo de quien llama queda como estaba si algo falla.
    """

    def __init__(self, cur, punto="m2_antes"):
        self.cur, self.nombre, self.con, self.antes, self.punto = cur, punto, None, None, False

    def __enter__(self):
        self.con = self.cur.connection
        self.antes = self.con.autocommit
        if self.antes:
            self.con.autocommit = False
        elif self.cur.execute("SELECT @@TRANCOUNT").fetchone()[0]:
            self.cur.execute("SAVE TRANSACTION " + self.nombre)
            self.punto = True
        return self

    def __exit__(self, tipo, valor, rastro):
        try:
            if tipo is None:
                if self.antes:
                    self.con.commit()
            else:
                try:
                    if self.punto:
                        self.cur.execute("ROLLBACK TRANSACTION " + self.nombre)
                    else:
                        self.con.rollback()
                except Exception:   # noqa: BLE001
                    pass
        finally:
            if self.antes:
                self.con.autocommit = True
        return False


def leer_fecha(cur, origen):
    """La fecha de arranque guardada para esa capa (m2.parametro), o None."""
    f = cur.execute("SELECT valor FROM m2.parametro WHERE origen = ? AND clave = 'fecha_arranque'", origen).fetchone()
    return M.fecha_de(f[0]) if f and f[0] is not None else None


def guardar_fecha(cur, origen, fecha):
    """Deja la fecha que llego del WMS como la de esa capa (vacia: se borra la fila). True si cambio."""
    if leer_fecha(cur, origen) == fecha:
        return False
    cur.execute("DELETE FROM m2.parametro WHERE origen = ? AND clave = 'fecha_arranque'", origen)
    if fecha:
        cur.execute("INSERT INTO m2.parametro (origen, clave, valor, cambiado_ts) VALUES (?, 'fecha_arranque', ?, SYSDATETIME())",
                    origen, fecha.isoformat())
    return True


def grupos_en_espera(cur, casos):
    """
    {grupo: {"nombre", "casos": [casos publicados]}}: lo que espera politica, por la excepcion que lo aparta (su numero en
    ctl.excepcion). Solo los casos publicados que esperan (en_espera_de); el numero de la excepcion se lee de aud.vw_caso.
    """
    de = {_txt(k): _txt(g) for k, g in cur.execute(
        "SELECT caso, aislado_por FROM aud.vw_caso WHERE aislado_por IS NOT NULL").fetchall() if g is not None}
    out = {}
    for c in casos:
        g = de.get(_txt(c.get("id"))) if c.get("en_espera_de") else None
        if g:
            out.setdefault(g, {"nombre": _txt(c.get("en_espera_de")), "casos": []})["casos"].append(c)
    return out


def decisiones_de(cur, origen):
    """{caso: {opcion, ts, usuario, texto, accion_id, grupo}}: cada caso que ya tiene una decision de politica en esa capa."""
    out = {}
    for caso, despues, ts, usuario, detalle, accion_id, grupo in cur.execute("""
            SELECT e.caso, e.despues, COALESCE(a.ts_wms, e.ts), e.usuario, e.detalle, e.accion_id, a.caso
            FROM m2.evento e JOIN m2.accion a ON a.accion_id = e.accion_id
            WHERE e.origen = ? AND e.accion = ? ORDER BY e.evento_id""", origen, m2.ACCION_POLITICA).fetchall():
        opcion = next((k for k, v in m2.OPCIONES_POLITICA.items() if v == _txt(despues)), "")
        out[_txt(caso)] = {"opcion": opcion, "ts": ts, "usuario": _txt(usuario), "texto": _txt(detalle), "accion_id": int(accion_id),
                           "grupo": m2.grupo_de_accion(grupo)}
    return out


def procesar_politica(cur, origen, grupos, ya, ahora):
    """
    Las decisiones de politica pendientes de esa capa, en el orden en que se hicieron. Cada una cubre los casos de su grupo
    que todavia esperan y que ya estaban cuando se registro (detectados antes de esa hora; m2.DECIDIDO 11). `ya`: decisiones_de.
    b: el caso sigue «abierto» en M2 y sale de la espera; c: queda «aceptado», con su monto congelado (para M3).
    Devuelve {aceptadas, rechazadas, casos}.
    """
    cuenta = {"aceptadas": 0, "rechazadas": 0, "casos": 0}
    pendientes = cur.execute("""
        SELECT accion_id, usuario, caso, datos, recibida_ts, ts_wms FROM m2.accion
        WHERE origen = ? AND estado = 'pendiente' AND accion = ?
        ORDER BY ISNULL(ts_wms, recibida_ts), accion_id""", origen, m2.ACCION_POLITICA).fetchall()
    decididos = set(ya)
    for accion_id, usuario, caso, datos, recibida, ts_wms in pendientes:
        try:
            d = json.loads(datos) if datos else {}
        except ValueError:
            d = {}
        cuando = ts_wms or recibida
        g = grupos.get(m2.grupo_de_accion(caso)) or {"casos": []}
        esperan = [c for c in g["casos"] if _txt(c.get("id")) not in decididos
                   and (ME.detectado_de(c) is None or ME.detectado_de(c) <= cuando)]
        bien, motivo, opcion, texto = m2.decidir_politica(usuario, d if isinstance(d, dict) else {}, origen, esperan)
        if not bien:
            cur.execute("UPDATE m2.accion SET estado = 'rechazada', motivo = ?, decidida_ts = ? WHERE accion_id = ?",
                        motivo[:400], ahora, accion_id)
            cuenta["rechazadas"] += 1
            continue
        despues = m2.OPCIONES_POLITICA[opcion]
        for c in esperan:
            k = _txt(c["id"])
            e = estado_de(cur, origen, k)
            r = m2.Resultado(True, e, e.copia(estado=despues, valor_congelado=round(abs(float(c.get("monto") or 0)), 2) if opcion == "c" else e.valor_congelado))
            _guardar(cur, origen, k, accion_id, r, ahora)
            cur.execute("""INSERT INTO m2.evento (origen, caso, ts, accion, usuario, antes, despues, detalle, accion_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", origen, k, ahora, m2.ACCION_POLITICA, m2._id(usuario), e.estado,
                        despues, texto[:400], accion_id)
            if opcion == "c" and ME.hay_capa(cur):
                cur.execute("UPDATE m2.escalera SET paso = 'terminado', tiene = NULL, vence_ts = NULL, actualizado_ts = ? WHERE origen = ? AND caso = ?",
                            ahora, origen, k)
            decididos.add(k)
        cur.execute("UPDATE m2.accion SET estado = 'aceptada', motivo = ?, decidida_ts = ? WHERE accion_id = ?",
                    ("%d casos" % len(esperan))[:400], ahora, accion_id)
        cuenta["aceptadas"] += 1
        cuenta["casos"] += len(esperan)
    return cuenta


def _hora_revision(datos):
    try:
        return dt.datetime.strptime(_txt((datos.get("revision") or {}).get("hora"))[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def aplicar_politica(datos, decisiones, habil):
    """
    Una copia de `datos` con las decisiones de politica. b: el caso deja de esperar (en_espera_de vacio), lleva politica «b»
    y su plazo es de mando.plazo_dias habiles desde la decision (plazo, vence_en y vencido, contra la hora de la revision).
    c: el caso no se publica (m2.DECIDIDO 12). Funcion pura.
    """
    ref = _hora_revision(datos) or dt.datetime.now().replace(microsecond=0)
    plazo_h = float(datos.get("plazo_dias") or 7) * 24.0
    casos = []
    for c in datos.get("casos") or []:
        x = decisiones.get(_txt(c.get("id")))
        if not x or not c.get("en_espera_de"):
            casos.append(c)
            continue
        if x["opcion"] == "c":
            continue
        plazo = M.mover_habiles(x["ts"], plazo_h, habil)
        casos.append(dict(c, en_espera_de="", politica="b", rezago=False, plazo=plazo.strftime("%Y-%m-%d %H:%M"),
                          vence_en=M.dias_habiles(ref.date(), plazo.date(), habil), vencido=ref >= plazo))
    return dict(datos, casos=casos)


def resumen_politica(cur, origen, grupos, decisiones, casos_pub, cuenta=None):
    """
    Lo que vuelve al WMS en m2.politica (lo ve solo el Admin, en Repartir; lleva montos):
        esperan    [{grupo, nombre, casos, monto, desde, edificios}]: cada grupo con casos que todavia esperan una decision
        decididas  [{grupo, nombre, opcion, usuario, cuando, texto, casos, monto}]: las ultimas DECIDIDAS_PUBLICA
        nuevas     {aceptadas, rechazadas, casos}: lo que se decidio en esta vuelta
    El monto de una decidida: en c, el congelado al decidir; en b, lo que suman hoy sus casos que siguen abiertos.
    """
    nombres = {_txt(k): _txt(n) for k, n in cur.execute("SELECT excepcion_id, nombre FROM ctl.excepcion").fetchall()}
    esperan = []
    for g, x in sorted(grupos.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        quedan = [c for c in x["casos"] if _txt(c.get("id")) not in decisiones]
        if not quedan:
            continue
        esperan.append({"grupo": g, "nombre": x["nombre"] or nombres.get(g, ""), "casos": len(quedan),
                        "monto": round(sum(abs(float(c.get("monto") or 0)) for c in quedan), 2),
                        "desde": min(_txt(c.get("detectado"))[:10] for c in quedan),
                        "edificios": sorted({_txt(c.get("edificio")) for c in quedan})})
    hoy = {_txt(c.get("id")): c for c in casos_pub}
    congelado = {_txt(k): float(v) for k, v in cur.execute(
        "SELECT caso, valor_congelado FROM m2.caso WHERE origen = ? AND estado = 'aceptado' AND valor_congelado IS NOT NULL", origen).fetchall()}
    por = {}
    for k, x in decisiones.items():
        d = por.setdefault(x["accion_id"], {"grupo": x["grupo"], "nombre": nombres.get(x["grupo"], ""), "opcion": x["opcion"],
                                            "usuario": x["usuario"], "cuando": x["ts"].strftime("%Y-%m-%d %H:%M") if x["ts"] else "",
                                            "texto": x["texto"][:300], "casos": 0, "monto": 0.0})
        d["casos"] += 1
        d["monto"] += congelado.get(k, 0.0) if x["opcion"] == "c" else abs(float((hoy.get(k) or {}).get("monto") or 0))
    decididas = sorted(por.values(), key=lambda d: d["cuando"], reverse=True)[:DECIDIDAS_PUBLICA]
    for d in decididas:
        d["monto"] = round(d["monto"], 2)
    return {"estado": "ok", "esperan": esperan, "decididas": decididas, "nuevas": cuenta or {"aceptadas": 0, "rechazadas": 0, "casos": 0}}


def publica_fecha(fe):
    """La fecha de la capa como va en centro_mando.json (sin el objeto fecha). En este modulo «f» es una fila del buzon."""
    fe = fe or {}
    return {"fecha": fe.get("texto", ""), "fuente": fe.get("fuente", ""), "cambio": bool(fe.get("cambio")),
            "tanda_casos": int(fe.get("tanda_casos") or 0), "tanda_vence": fe.get("tanda_vence", "")}


def antes(cur, carpeta, datos, tabla, ahora=None, buzon=None):
    """
    Pieza 4.5: lo que M2 hace en UNA carpeta antes de que se pongan los dueños. Devuelve
        {datos, buzon, origen, tomadas, fecha, politica, estado, falla}
    datos   una copia con las decisiones de politica aplicadas (aplicar_politica) y la fecha de la capa (mando.con_fecha)
    fecha   {valor, texto, fuente, cambio, tanda_casos, tanda_vence}. fuente: «tabla» (la trajo la tabla de «Quien
            responde» del WMS de esa carpeta; si es otra que la guardada, se guarda en m2.parametro), «guardada» (la tabla no
            la trae: la ultima que llego) o «ninguna» (sin capa de M2 y sin fecha en la tabla: la de M1)
    Las decisiones nuevas se toman del buzon (solo las filas de politica: las demas las toma atender) y se deciden aqui,
    en su propia transaccion. Nunca lanza: si algo falla, `estado` lo dice y los datos siguen con lo que se sepa.
    """
    ahora = (ahora or dt.datetime.now()).replace(microsecond=0)
    buzon = buzon if buzon is not None else leer_buzon(carpeta)
    origen = _origen_de(buzon, tabla)
    tabla = tabla or {}
    trae = tabla.get("estado") == "ok" and bool(tabla.get("trae_fecha"))
    fecha = {"valor": tabla.get("fecha_arranque") if trae else None, "fuente": "tabla" if trae else "ninguna", "cambio": False}
    out = {"buzon": buzon, "origen": origen, "tomadas": 0, "estado": "ok", "falla": "", "politica": {"estado": "sin_capa"}}
    decisiones, grupos, cuenta, d = {}, {}, None, datos
    try:
        if not (hay_capa(cur) and ME.hay_capa(cur)):
            out["estado"] = "sin_capa"
        else:
            with _Transaccion(cur):
                if trae:
                    fecha["cambio"] = guardar_fecha(cur, origen, fecha["valor"])
                else:
                    guardada = leer_fecha(cur, origen)
                    fecha.update(valor=guardada, fuente="guardada")
                politicas = [f for f in buzon.get("filas") or [] if f.get("accion") == m2.ACCION_POLITICA]
                out["tomadas"] = tomar(cur, dict(buzon, filas=politicas))
                grupos = grupos_en_espera(cur, datos.get("casos") or [])
                cuenta = procesar_politica(cur, origen, grupos, decisiones_de(cur, origen), ahora)
                decisiones = decisiones_de(cur, origen)
            habil = M.calendario(cur)
            d = aplicar_politica(datos, decisiones, habil)
            out["politica"] = resumen_politica(cur, origen, grupos, decisiones, d.get("casos") or [], cuenta)
    except Exception as e:      # noqa: BLE001  (antes() no tumba la publicacion: la carpeta sigue con lo que se sepa)
        out.update(estado="falla", falla=str(e)[:200], tomadas=0, politica={"estado": "falla"})
        decisiones, d = {}, datos
        if not trae:
            fecha.update(valor=None, fuente="ninguna")
    try:
        if fecha["fuente"] == "ninguna" and out["estado"] != "ok":
            valor = M.fecha_de(datos.get("fecha_arranque"))      # sin capa ni tabla: la de M1, como antes
            fecha.update(valor=valor)
        tanda = M.leer_tanda(cur, fecha["valor"])
        d = M.con_fecha(d, fecha["valor"], tanda)
        fecha["texto"] = fecha["valor"].isoformat() if fecha["valor"] else ""
        k = (d.get("kpi_edificio") or {}).get("todos") or {}
        fecha["tanda_casos"] = int(k.get("rezago") or 0) if fecha["valor"] else 0
        fecha["tanda_vence"] = ""
        if fecha["valor"]:
            dias = ME.parametros(cur, origen)["dias_tanda"] if ME.hay_capa(cur) else ME.DEFECTOS["dias_tanda"]
            fecha["tanda_vence"] = M.mover_habiles(dt.datetime.combine(fecha["valor"], dt.time()), dias * ME.H, M.calendario(cur)).strftime("%Y-%m-%d")
    except Exception as e:      # noqa: BLE001
        out.update(estado="falla", falla=(out["falla"] + " · " if out["falla"] else "") + str(e)[:200])
        d = datos
        fecha.update(valor=M.fecha_de(datos.get("fecha_arranque")), fuente="ninguna", texto=_txt(datos.get("fecha_arranque")),
                     tanda_casos=0, tanda_vence="")
    out["datos"], out["fecha"] = d, fecha
    return out


def nota_45(m):
    """Lo de la pieza 4.5 en la nota de la carpeta: la fecha de la capa y las decisiones de politica nuevas."""
    fe, p = m.get("fecha"), m.get("politica") or {}
    if fe is None:
        return ""
    fuente = {"tabla": "de la tabla", "guardada": "la guardada", "ninguna": "la de M1"}.get(fe.get("fuente"), fe.get("fuente", ""))
    texto = "; fecha de la capa: %s (%s%s)" % (fe["fecha"] or "sin fecha", fuente, ", cambió" if fe.get("cambio") else "")
    if fe["fecha"]:
        texto += ", %d en la tanda, vence el %s" % (fe["tanda_casos"], fe["tanda_vence"])
    n = p.get("nuevas") or {}
    if p.get("estado") == "ok":
        texto += "; política: %d esperan" % sum(g["casos"] for g in p.get("esperan") or [])
        if n.get("aceptadas") or n.get("rechazadas"):
            texto += " (en esta vuelta: %d decisiones entran con %d casos, %d no entran)" % (n["aceptadas"], n["casos"], n["rechazadas"])
    elif p.get("estado") == "falla":
        texto += "; política: falló"
    return texto


def nota(datos):
    """Una linea para la salida de mando.py: como le fue a M2 en esa carpeta."""
    m = datos.get("m2")
    if not m:
        return "M2: no corrió"
    if m["estado"] in ("sin_capa", "falla"):
        return "M2: %s%s" % ("falta la capa (sql/15_m2.sql)" if m["estado"] == "sin_capa" else "falló", (": " + m["falla"]) if m["falla"] else "")
    e = m.get("escalera") or {}
    if e.get("estado") == "ok":
        escalera = "; escalera: %d con su dueño, %d subieron, %d marcados%s" % (
            e["por_paso"].get("dueno", 0), e["por_paso"].get("nivel", 0), e["marcados"],
            " (en esta vuelta: %d suben, %d al alterno, %d se marcan)" % (e["suben"], e["al_alterno"], e["nuevos_marcados"])
            if e["suben"] or e["al_alterno"] or e["nuevos_marcados"] else "")
    else:
        escalera = "; escalera: %s" % {"sin_capa": "falta la capa (sql/16_m2_escalera.sql)", "sin_tabla": "sin la tabla de «Quién responde»",
                                       "falla": "falló"}.get(e.get("estado"), "no corrió")
    return "M2 (%s): buzón %s, %d nuevas, %d entran, %d no entran, %d esperan%s%s%s" % (
        m["origen"], m["estado"], m["tomadas"], m["aceptadas"], m["rechazadas"], m["esperan"],
        (", %d filas descartadas" % m["descartadas"] if m["descartadas"] else "")
        + (" (%d copias del buzón en la carpeta: se leyó la más nueva)" % m["copias"] if m.get("copias", 0) > 1 else ""), escalera,
        nota_45(m)) + (
        "; comparación: falló (%s)" % (m.get("comparacion") or {}).get("falla", "") if (m.get("comparacion") or {}).get("estado") == "falla" else "")
