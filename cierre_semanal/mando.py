# -*- coding: utf-8 -*-
"""
mando.py - Lo que el cierre le publica al Centro de mando del WMS (M1, 25/11/2026).

QUE HACE

    En cada revision de la vuelta completa (ciclo.py, despues de las reglas) arma UN archivo, centro_mando.json, y lo deja en
    la carpeta de Drive que lee el WMS. El cierre NO escribe en las hojas de trabajo del WMS: solo deja este archivo. El WMS lo
    carga con su propio disparador (Controller_Mando.js) y de ahi salen las portadas del Centro de mando.

        python mando.py              arma y escribe (solo si mando.publicar = 1)
        python mando.py --mostrar    arma y dice lo que escribiria; no escribe nada
        python mando.py --salida X   escribe en la carpeta X aunque mando.publicar este en 0 (los bancos y la primera prueba)

QUE TRAE (plan: planificacion/centro-de-mando/plan.md; datos: datos_por_vista.md)

    cabecera       formato, hora de la revision, numero de ejecucion y fecha_arranque (vacia por ahora)
    casos          un renglon por caso abierto de aud.vw_caso, con su «que paso», su plazo y su monto
    kpi_edificio   por edificio: abiertos, criticos vencidos (sin el rezago), perdida abierta, por cerrar, casos con responsable,
                   y el rezago aparte: cuantos son, cuantos criticos y como va su tanda
    movimiento     los ultimos dias habiles: cuantos nacen y cuantos se cierran cada dia, y cuantos de los nuevos siguen abiertos
    repartir       el cuadro area x edificio: casos, rezago y dias habiles del mas viejo
    montos         los casos por tramo de monto (los topes de firma)
    linea_base     los indicadores de conteo, fijos, con su fecha y su fuente (mando_linea_base.json) hasta M4

LAS REGLAS (decisiones del 24 y el 25/11/2026)

    - Los plazos van en dias HABILES y corren desde que se detecta el caso. Un dia habil cuenta 24 horas, como la edad que ya
      lleva el cierre (aud.hallazgo.horas_habiles): lo detectado un viernes a las 13:00 cumple 7 dias el martes de la semana
      siguiente a las 13:00. Vencido: mas de mando.plazo_dias (7).
    - Lo que espera una decision de politica (aislado) NO cuenta como vencido ni como rezago: espera a la Directiva.
    - Rezago: mientras mando.fecha_arranque este vacia, lo que tiene mas de mando.rezago_dias (10) dias habiles; cuando se
      ponga, lo detectado antes de esa fecha. Es un parametro del cierre (ctl.parametro), no se escribe en el codigo.
    - «Criticos vencidos» (meta 0) NO cuenta el rezago (decision del 25/11): es lo critico del dia a dia que paso su plazo.
      El rezago va aparte, con el avance de su tanda. La tanda existe desde que hay fecha de arranque: son los casos
      detectados antes de esa fecha que seguian abiertos ese dia. tanda_total = los que siguen abiertos (el rezago) mas
      los que se cerraron desde entonces (tanda_cerrados). Sin fecha de arranque no hay tanda: los dos van en 0.
    - Los montos viajan en el archivo. Quien los quita para los niveles 1 a 3 es el servidor del WMS.
    - El archivo se escribe completo o no se escribe: primero uno temporal, se comprueba que se lee, y se cambia de un golpe.
      Si no se puede escribir, este programa termina con error; ciclo.py lo anota y el latido lo lleva (la vuelta «termino
      con error»).

No lleva personas ni terceros: ni el responsable (hoy vacio; solo se cuenta), ni proveedores, ni clientes.
"""
import argparse
import datetime as dt
import json
import os
import sys
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

FORMATO = 2                  # 2 (25/11/2026): «criticos_vencidos» ya no cuenta el rezago; llegan rezago_criticos y la tanda
ARCHIVO = "centro_mando.json"
LINEA_BASE = AQUI / "mando_linea_base.json"
ABIERTOS = "('Abierta', 'Reabierta', 'En investigacion')"
EDIFICIOS = (("101", "101 y 102", (101, 102)), ("202", "202", (202,)), ("203", "203", (203,)))
SIN_ALMACEN = "sin"
NIVEL_DEL_DUENO = 3          # en M1 todo caso esta en su dueño (nivel 3); la subida por vencido llega en M2
# Lo que es el documento de cada regla (lo mismo que dice el bot: pulso.ETIQUETA).
DOCUMENTO = {"R01": "Transacción", "R02": "Traslado", "R03": "Traslado", "R04": "Entrada", "R05": "Envío", "R06": "Pedido",
             "R07": "Devolución", "R10": "Ajuste", "R15": "Transacción"}
CONTEO = {"REC": "Recepción", "CIC": "Cíclico", "RCT": "Recuento", "GEN": "Inventario general", "CNT": "Inventario"}
# El «que paso» de cada caso, con las palabras del piso. La llave es (regla, tipo sin tildes). Lo que no este aqui sale con el
# nombre de su regla: una regla o un tipo nuevo nunca deja un caso sin texto.
QUE_PASO = {
    ("R02", "SIN RECIBIR"): "Traslado sin recibir",
    ("R02", "RECIBIDO TARDE"): "Traslado recibido tarde",
    ("R03", "CUADRA CON CLASE EQUIVOCADA"): "Traslado entre empresas con la clase equivocada",
    ("R04", "SIN REGISTRO WMS"): "Compra sin recepción en el WMS",
    ("R04", "SIN CONFIRMAR EN WMS"): "Recepción que Logística no confirmó",
    ("R04", "REGISTRADA ANTES DE LLEGAR"): "Compra registrada antes de llegar",
    ("R04", "CANCELADA CON ENTRADA ERP"): "Recepción cancelada con entrada en el SIC",
    ("R04", "BRECHA"): "Recepción que no cuadra con la entrada del SIC",
    ("R04", "EN WMS SIN ERP"): "Recepción sin entrada en el SIC",
    ("R04", "PENDIENTE DE COMPRAS"): "Recepción sin la entrada que teclea Compras",
    ("R04", "RECIBIDO EN CERO"): "Recepción confirmada en cero",
    ("R05", "ENVIO ABIERTO"): "Envío abierto con mercancía reservada",
    ("R05", "ENVIO CERRADO SIN REVERSO"): "Envío cerrado sin reversar el tránsito",
    ("R06", "SIN FACTURA"): "Despacho sin factura",
    ("R06", "SOBREVENTA"): "Sobreventa",
    ("R06", "FACTURADO DE MAS"): "Facturado de más",
    ("R07", "SIN REINGRESO"): "Devolución sin reingreso",
    ("R07", "REINGRESO DESCUADRADO"): "Devolución que reingresó otra cantidad",
    ("R07", "EN OTRA SUCURSAL"): "Devolución que reingresó en otra sucursal",
    ("R08", "SALDO NEGATIVO"): "Saldo negativo en el SIC",
    ("R10", "NO AUDITABLE"): "Ajuste manual que no se puede auditar",
    ("R10", "PAR DE CRUCE DESCUADRADO"): "Cruce de códigos que no cuadra",
    ("R11", "PRESTAMO SIN SALDAR"): "Préstamo sin saldar",
    ("R12", "CONTEO SIN REFLEJO EN ERP"): "Conteo con diferencia que no llegó al SIC",
    ("R12", "AJUSTE TARDIO"): "Ajuste que llegó tarde al SIC",
    ("R12", "CONTEO ABIERTO"): "Conteo abierto",
    ("R13", "EXISTENCIA DESCUADRADA"): "La existencia no cuadra con el kárdex",
    ("R13", "DESCUADRE DE UN ENVIO"): "Existencia descuadrada por un envío",
    ("R15", "REABRE SEMANA"): "Registro con fecha de atrás",
}
AREAS = {"ALMACEN": "Almacén", "DESPACHO": "Despacho", "FACTURACION": "Facturación", "INVENTARIO": "Inventario",
         "LOGISTICA": "Logística", "SISTEMAS": "Sistemas"}
SIN_AREA = "Sin área"
CODIGO_FALLA = 1
MARCA_FALLA = "MANDO NO PUBLICÓ"


# ── Piezas puras ─────────────────────────────────────────────────────────────

def _txt(v):
    return "" if v is None else str(v).strip()


def sin_tildes(s):
    """En mayusculas y sin tildes: asi se busca un tipo, lo escriba el motor como lo escriba."""
    return "".join(c for c in unicodedata.normalize("NFD", _txt(s).upper()) if unicodedata.category(c) != "Mn")


def edificio(almacen_id):
    """El edificio de un almacen: el 101 y el 102 son uno. Sin almacen, «sin»."""
    try:
        a = int(almacen_id)
    except (TypeError, ValueError):
        return SIN_ALMACEN
    for clave, _nombre, almacenes in EDIFICIOS:
        if a in almacenes:
            return clave
    return str(a)


def que_paso(regla, tipo, nombres=None):
    """El texto operativo de un caso. Un tipo que no se conoce sale con el nombre de su regla y el tipo, en minusculas."""
    t = QUE_PASO.get((_txt(regla), sin_tildes(tipo)))
    if t:
        return t
    nombre = _txt((nombres or {}).get(_txt(regla))) or _txt(regla)
    return ("%s: %s" % (nombre, _txt(tipo).lower())) if _txt(tipo) else nombre


def area_de(valor):
    return AREAS.get(sin_tildes(valor), _txt(valor) or SIN_AREA)


def referencia(regla, documento, conteo):
    """«Entrada 10104817», «Recepción REC-20260929-1240-560»… lo que el caso tiene para buscarlo. Vacio si no tiene documento."""
    doc, cnt = _txt(documento), _txt(conteo)
    if doc:
        return ("%s %s" % (DOCUMENTO[regla], doc)) if regla in DOCUMENTO else doc
    if cnt:
        return "%s %s" % (CONTEO.get(cnt[:3].upper(), "Conteo"), cnt)
    return ""


def es_habil_fn(habil):
    """habil: {fecha: bool} del calendario operativo. Un dia que no esta en el calendario es habil de lunes a viernes."""
    return lambda d: bool(habil.get(d, d.weekday() < 5))


def mover_habiles(desde, horas, habil):
    """
    El momento que queda a `horas` horas habiles de `desde` (negativas: hacia atras). Un dia habil cuenta sus 24 horas;
    sabado, domingo y feriado, ninguna. Es la inversa de reglas.horas_habiles_fn: si de A a B hay h horas habiles,
    mover_habiles(A, h) es B.
    """
    es, t, resto = es_habil_fn(habil), desde, float(horas)
    un_dia = dt.timedelta(days=1)
    for _ in range(4000):                       # once años: un calendario sin dias habiles no cuelga la vuelta
        if resto >= 0:
            fin = dt.datetime.combine(t.date() + un_dia, dt.time())
            if es(t.date()):
                cabe = (fin - t).total_seconds() / 3600.0
                if resto <= cabe:
                    return t + dt.timedelta(hours=resto)
                resto -= cabe
            t = fin
        else:
            ini = dt.datetime.combine(t.date(), dt.time())
            if t == ini:                        # justo a medianoche: el dia que termina aqui es el anterior
                ini -= un_dia
            if es(ini.date()):
                cabe = (t - ini).total_seconds() / 3600.0
                if -resto <= cabe:
                    return t + dt.timedelta(hours=resto)
                resto += cabe
            t = ini
    raise ValueError("el calendario operativo no tiene dias habiles")


def dias_habiles(desde, hasta, habil):
    """Cuantos dias habiles hay que pasar para ir de la fecha `desde` a la fecha `hasta` (negativo si `hasta` ya paso)."""
    es = es_habil_fn(habil)
    if hasta == desde:
        return 0
    signo, a, b = (1, desde, hasta) if hasta > desde else (-1, hasta, desde)
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if es(d):
            n += 1
    return signo * n


def fecha_de(texto):
    """mando.fecha_arranque: «2026-12-01» o «01/12/2026». Vacia o mal escrita: None (rezago por edad)."""
    t = _txt(texto)
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(t, formato).date()
        except ValueError:
            continue
    return None


def tramo(monto, topes):
    """En que tramo de firma cae un monto: sin_monto, t1 (hasta el primer tope), t2 (hasta el segundo) o t3 (mas)."""
    m = abs(float(monto or 0))
    if m <= 0:
        return "sin_monto"
    if m <= topes[0]:
        return "t1"
    return "t2" if m <= topes[1] else "t3"


def armar_caso(c, detalle, ref, habil, p, nombres=None, excepciones=None):
    """
    Un caso como va en el archivo. c: la fila de aud.vw_caso (diccionario); detalle: sus renglones [{area, articulo, nombre,
    dif, rd, responsable}]; ref: la hora de la revision (contra ella se miden los plazos); p: parametros().
    """
    regla, horas = _txt(c["regla"]), float(c["horas"] or 0)
    espera = c.get("aislado_por") is not None
    principal = max(detalle, key=lambda r: (r["rd"], abs(r["dif"] or 0))) if detalle else {}
    articulos = sorted({r["articulo"] for r in detalle if r["articulo"]})
    plazo = mover_habiles(ref, p["plazo_dias"] * 24.0 - horas, habil)
    vencido = (not espera) and horas >= p["plazo_dias"] * 24.0
    if espera:
        rezago = False
    elif p["fecha_arranque"]:
        rezago = c["detectado"].date() < p["fecha_arranque"]
    else:
        rezago = horas >= p["rezago_dias"] * 24.0
    naturaleza = {"perdida": "perdida", "vigilar": "por_cerrar"}.get(_txt(c.get("naturaleza")), "otro")
    dif = principal.get("dif")
    return {
        "id": _txt(c["caso"]), "regla": regla, "tipo": _txt(c["tipo"]), "que": que_paso(regla, c["tipo"], nombres),
        "edificio": edificio(c["almacen"]), "almacen": int(c["almacen"]) if c["almacen"] is not None else None,
        "area": area_de(min((r["area"] for r in detalle if r["area"]), default="")),
        "ref": referencia(regla, c["documento"], c["conteo"]),
        "producto": _txt(principal.get("nombre")) or _txt(principal.get("articulo")), "productos": len(articulos),
        "dif": None if dif is None else round(float(dif), 3),
        "detectado": c["detectado"].strftime("%Y-%m-%d %H:%M"), "horas": round(horas, 1),
        "plazo": plazo.strftime("%Y-%m-%d %H:%M"), "vence_en": dias_habiles(ref.date(), plazo.date(), habil),
        "vencido": vencido, "rezago": rezago, "critico": _txt(c["severidad"]) == "B",
        "naturaleza": naturaleza, "monto": round(float(c["monto"] or 0), 2),
        "en_espera_de": _txt((excepciones or {}).get(c.get("aislado_por"))) or ("política" if espera else ""),
        "nivel_actual": NIVEL_DEL_DUENO,
        "con_responsable": any(_txt(r.get("responsable")) for r in detalle),
    }


def kpi_de(casos, cerrados=None):
    """
    Los indicadores de un grupo de casos. Lo que espera politica va aparte: no es de nadie hasta que se decida. `cerrados`:
    cuantos casos de la tanda del rezago de este grupo ya se cerraron (leer_tanda); None = todavia no hay tanda.
    """
    vivos = [c for c in casos if not c["en_espera_de"]]
    espera = [c for c in casos if c["en_espera_de"]]
    perdida = [c for c in vivos if c["naturaleza"] == "perdida"]
    cerrar = [c for c in vivos if c["naturaleza"] == "por_cerrar"]
    return {
        "abiertos": len(vivos), "criticos": sum(1 for c in vivos if c["critico"]),
        "vencidos": sum(1 for c in vivos if c["vencido"]),
        "criticos_vencidos": sum(1 for c in vivos if c["vencido"] and c["critico"] and not c["rezago"]),      # sin el rezago
        "rezago": sum(1 for c in vivos if c["rezago"]), "del_dia": sum(1 for c in vivos if not c["rezago"]),
        "rezago_criticos": sum(1 for c in vivos if c["rezago"] and c["critico"]),
        "tanda_total": 0 if cerrados is None else sum(1 for c in vivos if c["rezago"]) + int(cerrados),
        "tanda_cerrados": 0 if cerrados is None else int(cerrados),
        "perdida_casos": len(perdida), "perdida_rd": round(sum(c["monto"] for c in perdida), 2),
        "por_cerrar_casos": len(cerrar), "por_cerrar_rd": round(sum(c["monto"] for c in cerrar), 2),
        "con_responsable": sum(1 for c in vivos if c["con_responsable"]),
        "en_espera_casos": len(espera), "en_espera_rd": round(sum(c["monto"] for c in espera), 2),
    }


def kpi_edificio(casos, tanda=None):
    """
    {edificio: indicadores} y «todos». Los edificios de siempre salen aunque no tengan casos. `tanda`: {edificio: casos de la
    tanda del rezago ya cerrados} (leer_tanda), o None si todavia no hay fecha de arranque.
    """
    claves = [e[0] for e in EDIFICIOS] + sorted(({c["edificio"] for c in casos} | set(tanda or {})) - {e[0] for e in EDIFICIOS})
    de = (lambda k: None) if tanda is None else (lambda k: int(tanda.get(k, 0)))
    out = {k: kpi_de([c for c in casos if c["edificio"] == k], de(k)) for k in claves}
    out["todos"] = kpi_de(casos, None if tanda is None else sum(int(v) for v in tanda.values()))
    return out


def cuadro_repartir(casos):
    """El cuadro area x edificio (sin lo que espera politica): casos, criticos, rezago, lo del dia a dia y el mas viejo."""
    celdas = {}
    for c in casos:
        if c["en_espera_de"]:
            continue
        x = celdas.setdefault((c["area"], c["edificio"]), {"area": c["area"], "edificio": c["edificio"], "casos": 0, "criticos": 0,
                                                            "rezago": 0, "del_dia": 0, "vencidos": 0, "horas_mas_viejo": 0.0})
        x["casos"] += 1
        x["criticos"] += 1 if c["critico"] else 0
        x["rezago"] += 1 if c["rezago"] else 0
        x["del_dia"] += 0 if c["rezago"] else 1
        x["vencidos"] += 1 if c["vencido"] else 0
        x["horas_mas_viejo"] = max(x["horas_mas_viejo"], c["horas"])
    out = []
    for _clave, x in sorted(celdas.items()):
        x["dias_mas_viejo"] = round(x.pop("horas_mas_viejo") / 24.0, 1)
        out.append(x)
    return out


def tramos_de_monto(casos, topes):
    """Los casos por tramo de monto, por edificio y en total; y lo mismo solo con lo que es perdida."""
    def cuenta(lista):
        t = {"sin_monto": 0, "t1": 0, "t2": 0, "t3": 0}
        for c in lista:
            t[tramo(c["monto"], topes)] += 1
        return t
    vivos = [c for c in casos if not c["en_espera_de"]]
    claves = sorted({c["edificio"] for c in vivos})
    return {"topes": [float(topes[0]), float(topes[1])],
            "edificio": dict({k: cuenta([c for c in vivos if c["edificio"] == k]) for k in claves}, todos=cuenta(vivos)),
            "perdida": dict({k: cuenta([c for c in vivos if c["edificio"] == k and c["naturaleza"] == "perdida"]) for k in claves},
                            todos=cuenta([c for c in vivos if c["naturaleza"] == "perdida"]))}


def armar_movimiento(filas, dias):
    """
    filas: [(nace, severidad, almacen, renglones abiertos, cierra)] de cada caso (sin lo que espera politica); dias: las
    fechas habiles de la ventana, de la mas vieja a la mas nueva. Por dia y edificio: cuantos nacen, cuantos se cierran
    (de cualquier edad) y, de los que nacieron en la ventana, cuantos siguen abiertos.
    """
    en = set(dias)
    por_dia = {d: {"dia": d.isoformat(), "nacen": {}, "nacen_criticos": {}, "cierran": {}} for d in dias}
    siguen, siguen_criticos = {}, {}
    for nace, sev, almacen, abiertos, cierra in filas:
        ed = edificio(almacen)
        if nace and nace.date() in en:
            x = por_dia[nace.date()]
            x["nacen"][ed] = x["nacen"].get(ed, 0) + 1
            if _txt(sev) == "B":
                x["nacen_criticos"][ed] = x["nacen_criticos"].get(ed, 0) + 1
            if abiertos:
                siguen[ed] = siguen.get(ed, 0) + 1
                if _txt(sev) == "B":
                    siguen_criticos[ed] = siguen_criticos.get(ed, 0) + 1
        if cierra and not abiertos and cierra.date() in en:
            x = por_dia[cierra.date()]
            x["cierran"][ed] = x["cierran"].get(ed, 0) + 1
    return {"dias": [por_dia[d] for d in dias], "siguen": siguen, "siguen_criticos": siguen_criticos,
            "desde": dias[0].isoformat() if dias else "", "hasta": dias[-1].isoformat() if dias else ""}


# ── Lo que se lee de la base (solo SELECT) ───────────────────────────────────

def parametros(cur):
    """Los parametros del Centro de mando (ctl.parametro). Sin la fila, o mal escrita, el valor de siempre."""
    def uno(clave, defecto):
        f = cur.execute("""SELECT TOP 1 valor FROM ctl.parametro WHERE clave = ? AND vigente_hasta IS NULL
                           ORDER BY vigente_desde DESC""", clave).fetchone()
        return _txt(f[0]) if f and f[0] is not None else defecto

    def numero(clave, defecto, minimo):
        try:
            v = float(uno(clave, defecto))
            return v if v >= minimo else float(defecto)
        except ValueError:
            return float(defecto)
    try:
        topes = sorted(float(x) for x in uno("mando.firma_topes", "5000,25000").split(",") if _txt(x))
        if len(topes) != 2 or topes[0] <= 0:
            raise ValueError
    except ValueError:
        topes = [5000.0, 25000.0]
    return {"publicar": uno("mando.publicar", "0") == "1", "fecha_arranque": fecha_de(uno("mando.fecha_arranque", "")),
            "plazo_dias": numero("mando.plazo_dias", "7", 1), "rezago_dias": numero("mando.rezago_dias", "10", 1),
            "movimiento_dias": int(numero("mando.movimiento_dias", "10", 1)), "topes": topes}


def calendario(cur):
    return {r[0]: bool(r[1]) for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo").fetchall()}


def revision(cur):
    """La ultima revision que termino bien (las de los bancos, «verificacion», no cuentan): {ejecucion, inicio, fin} o None."""
    f = cur.execute("""SELECT TOP 1 ejecucion_id, inicio_ts, fin_ts FROM aud.ejecucion
                       WHERE estado = 'ok' AND tipo <> 'verificacion' ORDER BY ejecucion_id DESC""").fetchone()
    return {"ejecucion": int(f[0]), "inicio": f[1], "fin": f[2]} if f else None


LLAVE = """CASE WHEN NULLIF(h.documento_erp, '') IS NOT NULL THEN RTRIM(h.regla_id) + '|' + h.documento_erp
                WHEN h.regla_id = 'R04' AND NULLIF(h.conteo_wms, '') IS NOT NULL THEN 'R04|' + h.conteo_wms
                ELSE '|' + h.codigo_citable END"""      # la misma llave de aud.vw_caso (sin la X de lo aislado)


def leer_casos(cur):
    """(casos de aud.vw_caso, {caso: renglones}, {regla: nombre}, {excepcion: nombre})."""
    casos = [{"caso": r[0], "regla": r[1], "severidad": r[2], "aislado_por": r[3], "almacen": r[4], "documento": r[5], "conteo": r[6],
              "tipo": r[7], "renglones": r[8], "monto": r[9], "detectado": r[10], "horas": r[11], "naturaleza": r[12]}
             for r in cur.execute("""
                SELECT c.caso, RTRIM(c.regla_id), c.severidad, c.aislado_por, c.almacen_id, c.documento_erp, c.conteo_wms, c.tipo,
                       c.renglones, CAST(c.rd_en_riesgo AS float), c.detectado_ts, CAST(c.horas_habiles AS float), c.naturaleza
                FROM aud.vw_caso c""").fetchall()]
    detalle = {}
    for r in cur.execute("""
            SELECT CASE WHEN h.aislado_por IS NOT NULL THEN 'X' ELSE '' END + """ + LLAVE + """ AS caso,
                   h.area, h.articulo_id, a.nombre, CAST(h.diferencia AS float), CAST(ABS(ISNULL(h.rd_impacto, 0)) AS float), h.responsable
            FROM aud.hallazgo h
            OUTER APPLY (SELECT TOP 1 x.nombre FROM mod.dim_articulo x WHERE x.articulo_id = h.articulo_id AND x.es_vigente = 1) a
            WHERE h.es_heredado = 0 AND h.estado IN """ + ABIERTOS).fetchall():
        detalle.setdefault(r[0], []).append({"area": _txt(r[1]), "articulo": _txt(r[2]), "nombre": _txt(r[3]), "dif": r[4],
                                             "rd": float(r[5] or 0), "responsable": _txt(r[6])})
    nombres = {_txt(r[0]): _txt(r[1]) for r in cur.execute("""
        SELECT r.regla_id, r.nombre FROM aud.regla r
        WHERE r.version = (SELECT MAX(version) FROM aud.regla x WHERE x.regla_id = r.regla_id)""").fetchall()}
    excepciones = {r[0]: _txt(r[1]) for r in cur.execute("SELECT excepcion_id, nombre FROM ctl.excepcion").fetchall()}
    return casos, detalle, nombres, excepciones


def leer_movimiento(cur, ref, n):
    """Los ultimos n dias habiles completos antes de la revision, y lo que nacio y se cerro en ellos."""
    dias = sorted(r[0] for r in cur.execute(
        "SELECT TOP (?) fecha FROM ctl.calendario_operativo WHERE es_habil = 1 AND fecha < ? ORDER BY fecha DESC", int(n), ref.date()).fetchall())
    if not dias:
        return armar_movimiento([], [])
    desde = dt.datetime.combine(dias[0], dt.time())
    filas = cur.execute("""
        WITH k AS (SELECT h.hallazgo_id, h.estado, h.detectado_ts, h.severidad_actual, h.almacen_id, """ + LLAVE + """ AS caso
                   FROM aud.hallazgo h WHERE h.es_heredado = 0 AND h.aislado_por IS NULL),
             c AS (SELECT caso, MIN(detectado_ts) AS nace, MAX(severidad_actual) AS sev, MIN(almacen_id) AS almacen_id,
                          SUM(CASE WHEN estado IN """ + ABIERTOS + """ THEN 1 ELSE 0 END) AS abiertos
                   FROM k GROUP BY caso),
             f AS (SELECT k.caso, MAX(e.ts) AS cierra FROM k JOIN aud.hallazgo_evento e ON e.hallazgo_id = k.hallazgo_id
                   WHERE e.accion IN ('desaparece', 'justifica', 'cierra') GROUP BY k.caso)
        SELECT c.nace, c.sev, c.almacen_id, c.abiertos, f.cierra FROM c LEFT JOIN f ON f.caso = c.caso
        WHERE c.nace >= ? OR f.cierra >= ?""", desde, desde).fetchall()
    return armar_movimiento([tuple(r) for r in filas], dias)


def leer_tanda(cur, fecha_arranque):
    """
    {edificio: cuantos casos de la tanda del rezago ya se cerraron}, o None si todavia no hay fecha de arranque. Un caso de
    la tanda cerrado: todo lo suyo detectado antes de la fecha de arranque esta cerrado hoy, y lo ultimo se cerro en esa
    fecha o despues (lo que ya estaba cerrado ese dia nunca entro a la tanda). Lo que espera politica no entra.
    """
    if not fecha_arranque:
        return None
    desde = dt.datetime.combine(fecha_arranque, dt.time())
    filas = cur.execute("""
        WITH k AS (SELECT h.hallazgo_id, h.estado, h.almacen_id, """ + LLAVE + """ AS caso
                   FROM aud.hallazgo h WHERE h.es_heredado = 0 AND h.aislado_por IS NULL AND h.detectado_ts < ?),
             c AS (SELECT caso, MIN(almacen_id) AS almacen_id,
                          SUM(CASE WHEN estado IN """ + ABIERTOS + """ THEN 1 ELSE 0 END) AS abiertos
                   FROM k GROUP BY caso),
             f AS (SELECT k.caso, MAX(e.ts) AS cierra FROM k JOIN aud.hallazgo_evento e ON e.hallazgo_id = k.hallazgo_id
                   WHERE e.accion IN ('desaparece', 'justifica', 'cierra') GROUP BY k.caso)
        SELECT c.almacen_id, COUNT(*) FROM c JOIN f ON f.caso = c.caso
        WHERE c.abiertos = 0 AND f.cierra >= ? GROUP BY c.almacen_id""", desde, desde).fetchall()
    out = {}
    for almacen, n in filas:
        out[edificio(almacen)] = out.get(edificio(almacen), 0) + int(n)
    return out


def linea_base(ruta=None):
    """Los indicadores de conteo, fijos, con su fecha y su fuente. Sin el archivo no hay publicacion: es parte del formato."""
    return json.loads(Path(ruta or LINEA_BASE).read_text(encoding="utf-8"))


def armar(cur, ahora=None, p=None):
    """Todo el archivo, como diccionario. Solo lee."""
    ahora = (ahora or dt.datetime.now()).replace(microsecond=0)
    p = p or parametros(cur)
    rev = revision(cur)
    ref = (rev or {}).get("inicio") or ahora           # contra esta hora estan medidas las edades (reglas.actualizar_edades)
    habil = calendario(cur)
    crudos, detalle, nombres, excepciones = leer_casos(cur)
    casos = [armar_caso(c, detalle.get(c["caso"], []), ref, habil, p, nombres, excepciones) for c in crudos]
    casos.sort(key=lambda c: (bool(c["en_espera_de"]), c["rezago"], c["plazo"], not c["critico"], c["id"]))
    edificios = [{"id": k, "nombre": n, "almacenes": list(a)} for k, n, a in EDIFICIOS]
    for extra in sorted({c["edificio"] for c in casos} - {e[0] for e in EDIFICIOS}):
        edificios.append({"id": extra, "nombre": "Sin almacén" if extra == SIN_ALMACEN else extra, "almacenes": []})
    return {
        "formato": FORMATO,
        "generado": ahora.strftime("%Y-%m-%d %H:%M:%S"), "generado_ms": int(ahora.timestamp() * 1000),
        "revision": {"ejecucion": rev["ejecucion"] if rev else None, "hora": ref.strftime("%Y-%m-%d %H:%M:%S"),
                     "hora_ms": int(ref.timestamp() * 1000), "cada_min": 30},
        "fecha_arranque": p["fecha_arranque"].isoformat() if p["fecha_arranque"] else "",
        "plazo_dias": p["plazo_dias"], "rezago_dias": p["rezago_dias"],
        "edificios": edificios, "areas": sorted({c["area"] for c in casos}),
        "casos": casos,
        "kpi_edificio": kpi_edificio(casos, leer_tanda(cur, p["fecha_arranque"])),
        "movimiento": leer_movimiento(cur, ref, p["movimiento_dias"]),
        "repartir": cuadro_repartir(casos),
        "montos": tramos_de_monto(casos, p["topes"]),
        "linea_base": linea_base(),
    }


# ── Escribir: completo o nada ────────────────────────────────────────────────

def escribir(datos, carpeta, nombre=ARCHIVO):
    """
    Deja `datos` en carpeta/nombre. Primero un temporal, se comprueba que se lee entero y se cambia de un golpe: quien lo lee
    (el WMS, por Drive) nunca ve medio archivo, y si algo falla el archivo anterior queda como estaba. La carpeta tiene que
    existir: si Drive no esta montado no se inventa otra. Lanza OSError o ValueError; devuelve (ruta, bytes).
    """
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        raise OSError("no existe la carpeta %s (¿Drive está abierto?)" % carpeta)
    destino, tmp = carpeta / nombre, carpeta / (nombre + ".tmp")
    cuerpo = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    try:
        with open(tmp, "wb") as f:
            f.write(cuerpo)
            f.flush()
            os.fsync(f.fileno())
        leido = json.loads(tmp.read_bytes().decode("utf-8"))
        if leido.get("formato") != datos.get("formato") or len(leido.get("casos") or []) != len(datos.get("casos") or []):
            raise ValueError("el archivo temporal no quedó como se escribió")
        os.replace(str(tmp), str(destino))
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return destino, len(cuerpo)


def carpetas(texto=None):
    """MANDO_SALIDA: una carpeta, o varias separadas por «;» (el clon y, cuando toque, el original)."""
    texto = os.getenv("MANDO_SALIDA", "") if texto is None else texto
    return [Path(x.strip().strip('"')) for x in str(texto).split(";") if x.strip().strip('"')]


def resumen(datos):
    k = datos["kpi_edificio"]["todos"]
    return ("revisión %s (ejecución %s): %d casos, %d críticos vencidos sin el rezago, %d de rezago, %d en espera de política"
            % (datos["revision"]["hora"][11:16], datos["revision"]["ejecucion"], k["abiertos"], k["criticos_vencidos"], k["rezago"], k["en_espera_casos"]))


def que_hacer(prendido, salida, destinos):
    """
    («publicar», carpetas), («apagado», []) o («falta», []). Con --salida se escribe ahi aunque este apagado (bancos y primera
    prueba); apagado (mando.publicar = 0) no se publica; prendido y sin MANDO_SALIDA, falta configuracion. Funcion pura.
    """
    if salida:
        return "publicar", [Path(salida)]
    if not prendido:
        return "apagado", []
    return ("publicar", list(destinos)) if destinos else ("falta", [])


def publicar(cur, destinos, ahora=None, armar_fn=armar, escribir_fn=escribir):
    """Arma y escribe en cada carpeta. Devuelve (datos, [(ruta, bytes)]). Si una carpeta falla, lanza: no se da por publicado."""
    datos = armar_fn(cur, ahora)
    return datos, [escribir_fn(datos, c) for c in destinos]


def main(argv=None):
    a = argparse.ArgumentParser(description="Publica centro_mando.json para el Centro de mando del WMS")
    a.add_argument("--mostrar", action="store_true", help="arma y dice lo que escribiría; no escribe")
    a.add_argument("--salida", help="escribe en esta carpeta (aunque mando.publicar esté en 0)")
    a = a.parse_args(argv)
    if sys.stdout is not None:
        sys.stdout.reconfigure(errors="replace")
    import base as B
    import configuracion as CFG
    try:
        with B.conexion() as con:
            cur = con.cursor()
            p = parametros(cur)
            if a.mostrar:
                datos = armar(cur, p=p)
                print("MANDO (solo se muestra): " + resumen(datos))
                print("  %d bytes · publicar = %s · carpetas: %d" % (len(json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")),
                                                                   "1" if p["publicar"] else "0", len(carpetas())))
                return 0
            hacer, destinos = que_hacer(p["publicar"], a.salida, carpetas())
            if hacer == "apagado":
                print("MANDO apagado (mando.publicar = 0): no se publica")
                return 0
            if hacer == "falta":
                CFG.exigir("mando", programa="la publicación del Centro de mando")       # termina con 78 y dice qué falta
                CFG.morir(CFG.faltantes("mando", entorno={}), "la publicación del Centro de mando")   # MANDO_SALIDA con solo «;»
            datos, hechos = publicar(cur, destinos)
    except CFG.FaltaConfiguracion:
        raise
    except Exception as e:      # noqa: BLE001  (lo que sea que falle: se dice y la vuelta termina con error)
        print("%s: %s" % (MARCA_FALLA, str(e)[:300]))
        return CODIGO_FALLA
    print("MANDO publicado: " + resumen(datos))
    for ruta, n in hechos:
        print("  %s · %d bytes" % (ruta.name, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
