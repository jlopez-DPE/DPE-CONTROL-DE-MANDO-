# -*- coding: utf-8 -*-
"""
dinero.py - Que es perdida, que hay que vigilar y que no es perdida.

Hasta el 05/10/2026 todo lo critico se sumaba en un «dinero en riesgo»
(RD$ 1.94 M) y lo que esperaba politica en otro (RD$ 4.03 M). Revisado contra
el kardex el 06/10, solo RD$ 0.63 M tenia cara de perdida: los panales del 202,
que faltaban desde el 02/09 y nadie ajusto. Lo demas eran compras sin registrar
en el WMS y un traspaso en papel con Optimar. La persona que opera decidio:

PERDIDA es el monto de una discrepancia:
  · FALTANTE DE CONTEO: un conteo que el WMS cerro con ajuste encontro menos de
    lo que dice el ERP. Es lo que mide R12 con diferencia negativa. Vale lo
    que cuesta el articulo (reglas.costo_de): hasta el 25/11/2026, el costo de
    su ultimo movimiento en el kardex; desde que valor.costo_fuente = maestro,
    lo que costara su ajuste en el ERP, que es el costo del maestro de
    articulos. Lo que ya se cerro sigue al ultimo costo del kardex.
  · AJUSTE NEGATIVO SIN JUSTIFICACION: un ajuste manual de salida (clases 18 y
    19) cuya observacion no cita origen ni explica (control_ajustes.auditable),
    menos lo que un ajuste positivo del mismo dia, edificio y familia compensa.
    El ajuste que registra la diferencia de un conteo no cuenta aqui: ese
    faltante ya esta contado.
A VIGILAR: operaciones que todavia no son perdida y pueden volverse una si
nadie las cierra: compras sin recepcion en el WMS (R04), envios y transito
(R05), despachos sin factura (R06), devoluciones (R07), traslados (R02, R03),
documentos abiertos (R01), provisionales y prestamos (R11), conteos abiertos y
ajustes positivos sin justificar.
NO ES PERDIDA: lo que un conteo encontro de mas (el ERP tiene de menos), los
descuadres internos del ERP (R13), los saldos negativos (R08), las fracciones
(R09), los decimales (R14), lo retrodatado (R15) y lo que se ajusto tarde.

La severidad (critico u observacion) no cambia con esto: decide si la semana
cierra. Esto decide como se cuenta el dinero.

Ademas, para la vista de direccion, las cifras por semana: faltantes de conteo
(por asunto, en la semana en que se midio por primera vez y con su ultima
medicion), ajustes sin justificar, averias, exactitud de los conteos, compras
registradas en el WMS y el valor del inventario.
"""
import collections
import datetime as dt
import re

import cierre_conteos as Q
import control_ajustes as K
import pareo as PA
import reglas as R

PERDIDA, VIGILAR, OTRO = "perdida", "vigilar", "otro"
VIGILAR_REGLAS = {"R01", "R02", "R03", "R04", "R05", "R06", "R07", "R11"}
CLASES_SALIDA = (18, 19)          # ajuste negativo y averias
CLASE_ENTRADA = 17                # ajuste positivo
ABIERTO = ("SIN CERRAR", "RECONTADO, SIGUE", "AJUSTADO EN PARTE")
TOL_EXACTO = (1.0, 0.02)          # un conteo cuadra si la diferencia es de 1 unidad o del 2 % de lo que el ERP decia


def naturaleza(h, salidas=frozenset()):
    """
    PERDIDA, VIGILAR u OTRO para un hallazgo. Funcion pura.

    h: como lo lee pulso.hallazgos_abiertos (regla, tipo, diferencia, documento).
    salidas: los documentos de ajuste que son de salida (clases 18 y 19), para R10.
    """
    regla = h["regla"]
    tipo = (h.get("tipo") or "").strip().upper()
    dif = h.get("diferencia")
    neg = dif is not None and float(dif) < 0
    if regla == "R12":
        if tipo == "CONTEO ABIERTO":
            return VIGILAR
        if tipo == "AJUSTE TARDÍO":
            return OTRO
        return PERDIDA if neg else OTRO
    if regla == "R10":
        if tipo == "PAR DE CRUCE DESCUADRADO":
            return PERDIDA if neg else OTRO
        return PERDIDA if str(h.get("documento") or "") in salidas else VIGILAR
    if regla == "R28":
        # 02/12/2026 (direccion): la salida sin reversar de una factura anulada cuenta como perdida; la devolucion sin
        # salida, no. La misma regla en aud.vw_caso (sql/14_anuladas.sql).
        return PERDIDA if tipo == "SALIDA SIN REVERSAR" else OTRO
    return VIGILAR if regla in VIGILAR_REGLAS else OTRO


def documentos_de_salida(cur, documentos):
    """
    Cuales de estos documentos son ajustes de salida (clases 18 y 19). Solo un numero puede serlo: el documento del kardex es
    bigint, y los R10 de familia («PAR-20260120-S…») no son documentos del ERP; pasarlos rompia la consulta (nvarchar a bigint)
    y con ella el pulso y los PDF desde el 02/11.
    """
    docs = sorted({str(d).strip() for d in documentos if d and str(d).strip().isdigit()})
    out = set()
    for i in range(0, len(docs), 500):
        t = docs[i:i + 500]
        out |= {str(r[0]).strip() for r in cur.execute(
            "SELECT DISTINCT documento FROM mod.fct_movimiento WHERE clase_id IN (18, 19) AND documento IN (%s)" % ",".join("?" * len(t)), *t).fetchall()}
    return out


# ── Con que costo se valora (25/11/2026) ────────────────────────────────────

AL_KARDEX = "al último costo del kardex"
AL_MAESTRO = "al costo del artículo en el SIC (lo cerrado, al último costo del kardex)"


def como_se_valora(cur):
    """La frase con que los gerenciales dicen a que costo va la perdida, segun valor.costo_fuente. Con «kardex», la de siempre."""
    return AL_MAESTRO if R.fuente_del_costo(cur) == R.FUENTE_MAESTRO else AL_KARDEX


def cambio_de_valoracion(cur):
    """
    Desde cuando rige valor.costo_fuente = maestro, si todavia hay que avisarlo; si no, None. Decision de la direccion: «el
    primer PDF y el primer mensaje despues del cambio llevan una linea que lo avisa». El primer PDF con dinero que sale es el
    gerencial del dia: se avisa hasta que uno posterior al cambio queda enviado (aud.pulso, pdf_dia, enviado = 1). Ese PDF y
    su mensaje llevan la linea; mientras no sale, tambien lo que el bot contesta en «Inicio» y «Semana».
    """
    if R.fuente_del_costo(cur) != R.FUENTE_MAESTRO:
        return None
    f = cur.execute("""SELECT TOP 1 vigente_desde FROM ctl.parametro WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL
                       ORDER BY vigente_desde DESC""").fetchone()
    if not f or f[0] is None:
        return None
    ya = cur.execute("SELECT COUNT(*) FROM aud.pulso WHERE tipo = 'pdf_dia' AND enviado = 1 AND ts >= ?", f[0]).fetchone()[0]
    return None if ya else f[0]


def texto_del_cambio(desde, antes=None, ahora=None, inventario_antes=None, inventario_ahora=None):
    """
    La linea que avisa del cambio de valoracion, con las palabras que dio la direccion el 26/11/2026. Funcion pura.

    desde: cuando empezo a regir. antes y ahora: la perdida abierta al ultimo costo del kardex y como queda; si se dan y
    difieren en RD$ 1 o mas, dice cuanto cambio solo por eso. inventario_antes y inventario_ahora: el valor del inventario
    con cada costo; dicen hacia donde se mueve el % de merma (baja el inventario: el % se ve mas alto). Si no se dan, o el
    inventario cambia menos de una milesima, la linea dice solo que se calcula con ese costo.
    """
    L = ["Desde el %s, cada faltante abierto vale lo que costará ajustarlo en el SIC." % desde.strftime("%d/%m")]
    if antes is not None and ahora is not None and abs(ahora - antes) >= 1:
        # El espacio entre «RD$» y la cifra es de los que no se parten: el monto no queda cortado al final de un renglon.
        L.append("Solo por eso la pérdida abierta %s RD$ %s." % ("baja" if ahora < antes else "sube", "{:,.0f}".format(abs(ahora - antes))))
    merma = ""
    if inventario_antes and inventario_ahora and abs(inventario_ahora - inventario_antes) >= 0.001 * inventario_antes:
        sube = inventario_ahora < inventario_antes
        merma = ": el %% de merma se ve un poco más %s sin que haya %s faltantes" % ("alto" if sube else "bajo", "más" if sube else "menos")
    L.append("El valor del inventario también se calcula con ese costo%s." % merma)
    L.append("Lo cerrado no cambia.")
    return " ".join(L)


# ── Por semana, para la vista de direccion ──────────────────────────────────

def lunes(d):
    d = dt.date.fromisoformat(str(d)[:10]) if not isinstance(d, dt.date) else d
    return d - dt.timedelta(days=d.weekday())


def mes(d):
    """El primero del mes de d: la llave de los periodos del reporte del mes."""
    d = dt.date.fromisoformat(str(d)[:10]) if not isinstance(d, dt.date) else d
    return d.replace(day=1)


def semana_cerrada(ahora):
    """
    El lunes de la ultima semana completa. La semana cierra el viernes a las
    18:00 (corte de Victor): un viernes despues de esa hora, o un sabado o
    domingo, es la semana en curso; cualquier otro dia, la anterior.
    """
    hoy = ahora.date()
    if hoy.weekday() >= 5 or (hoy.weekday() == 4 and ahora.time() >= dt.time(18, 0)):
        return lunes(hoy)
    return lunes(hoy) - dt.timedelta(weeks=1)


def faltantes(cur, hasta):
    """
    Los faltantes de conteo, uno por ASUNTO (la diferencia de un producto hasta
    que se cierra, cierre_conteos): solo los que el WMS cerro con ajuste alguna
    vez, con su ultima medicion negativa y que no se cerraron con un conteo que
    cuadro. [{asunto, desde, ultima, codigo, alm, conteo, cantidad, rd, abierto,
    veces, primera_dif}] y el conjunto de documentos de ajuste que cerraron un
    conteo (para no contarlos dos veces).
    """
    lineas, ajustes, master = R.filas_conteos(cur)
    filas = Q.cerrar(lineas, ajustes, master, "2000-01-01", str(hasta))
    por = collections.defaultdict(list)
    docs_de_conteo = set()
    for f in filas:
        por[f["asunto"]].append(f)
        if (f.get("cerro_con") or "").startswith("ajuste"):
            docs_de_conteo.update(re.findall(r"\d{6,}", f["cerro_con"]))
    out = []
    for a, fs in por.items():
        fs.sort(key=lambda f: (f["cierre"], str(f["linea"]["momento"])))
        ultima = fs[-1]
        if not any(f["cca"] for f in fs) or ultima["estado"] == "RECONTADO Y CUADRÓ":
            continue
        q = -min(float(ultima["dif"] or 0), 0.0)
        if q <= 0:
            continue
        # 25/11/2026 (direccion): «se revaloran los casos abiertos; lo cerrado queda igual». Lo abierto vale lo que costara
        # ajustarlo (R.costo_de); lo ya cerrado sigue como estaba, al ultimo costo del kardex.
        abierto = ultima["estado"] in ABIERTO
        costo = (R.costo_de(cur, ultima["codigo"]) if abierto else R.costo_kardex(cur, ultima["codigo"])) or 0.0
        out.append({"asunto": a, "desde": dt.date.fromisoformat(fs[0]["cierre"]), "ultima": dt.date.fromisoformat(ultima["cierre"]),
                    "codigo": ultima["codigo"], "alm": int(ultima["alm"]), "conteo": ultima["conteo"], "cantidad": q, "rd": q * costo,
                    "abierto": abierto, "veces": len(fs), "primera_dif": float(fs[0]["dif"] or 0),
                    "estado": ultima["estado"]})
    return out, docs_de_conteo


def ajustes(cur, desde, docs_de_conteo=frozenset()):
    """
    Cada ajuste manual (clases 17, 18 y 19) desde `desde`, por documento, con
    si se justifica y cuanto de su salida no compensa un ajuste positivo del
    mismo dia, edificio y familia. [{empresa, documento, fecha, alm, edificio,
    clase, rd, justificado, motivo, texto, de_conteo, sin_justificar}]
    """
    obs = R._observaciones(cur)
    docs = {}
    for r in cur.execute("""
        SELECT f.empresa, f.documento, f.fecha_documento, f.almacen_id, a.edificio, f.clase_id, f.transaccion_id,
               d.familia_prefijo, d.subclase, d.subclase_es_rubro, f.articulo_id, ABS(f.cantidad * ISNULL(f.rd_costo, 0))
        FROM mod.fct_movimiento f
        JOIN mod.dim_almacen a ON a.almacen_id = f.almacen_id AND a.en_alcance = 1
        LEFT JOIN mod.dim_articulo d ON d.articulo_id = f.articulo_id AND d.es_vigente = 1
        WHERE f.clase_id IN (17, 18, 19) AND f.borrado_en_origen_ts IS NULL AND f.fecha_documento >= ?""", desde).fetchall():
        k = (str(r[0]).strip(), str(r[1]).strip())
        d = docs.setdefault(k, {"empresa": k[0], "documento": k[1], "fecha": r[2], "alm": int(r[3]), "edificio": r[4], "clase": int(r[5]),
                                "tid": r[6], "rd": 0.0, "por_familia": collections.defaultdict(float)})
        valor = float(r[11] or 0)
        d["rd"] += valor
        d["por_familia"][K.familia(r[7], r[8], r[9], r[10])] += valor
    positivo = collections.defaultdict(float)
    for d in docs.values():
        if d["clase"] == CLASE_ENTRADA:
            for fam, v in d["por_familia"].items():
                positivo[(d["fecha"], d["edificio"], fam)] += v
    out = []
    for (emp, doc), d in sorted(docs.items(), key=lambda kv: kv[1]["fecha"]):
        t = (obs.get((emp, int(d["tid"]), d["clase"])) or obs.get((emp, int(d["tid"])))) if d["tid"] is not None else None
        texto = (t["obs"] if t else "") or ""
        just, motivo = K.auditable(texto, d["clase"])
        de_conteo = doc in docs_de_conteo
        sin = 0.0
        if d["clase"] in CLASES_SALIDA and just is False and not de_conteo:
            sin = sum(max(0.0, v - positivo.get((d["fecha"], d["edificio"], fam), 0.0)) for fam, v in d["por_familia"].items())
        out.append({"empresa": emp, "documento": doc, "fecha": d["fecha"], "alm": d["alm"], "edificio": d["edificio"], "clase": d["clase"],
                    "rd": d["rd"], "justificado": just, "motivo": motivo, "texto": texto.strip(), "de_conteo": de_conteo, "sin_justificar": sin})
    return out


def exactitud(cur, desde, periodo=lunes):
    """{periodo o (periodo, almacen): (productos contados, cuantos cuadraron)}: el ultimo conteo de cada producto en cada periodo (semana; mes con periodo=mes)."""
    ult = {}
    for r in cur.execute("""
        SELECT k.almacen_id, k.articulo_id, k.momento, k.diferencia, k.teorico
        FROM mod.fct_conteo_wms k JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id AND a.en_alcance = 1
        WHERE k.es_vigente = 1 AND k.contado = 1 AND ISNULL(k.tipo_origen, '') <> 'Recepcion' AND k.momento >= ?""", desde).fetchall():
        k = (periodo(r[2].date()), int(r[0]), PA.cod(r[1]))
        if k not in ult or r[2] > ult[k][0]:
            ult[k] = (r[2], abs(float(r[3] or 0)), abs(float(r[4] or 0)))
    out = collections.defaultdict(lambda: [0, 0])
    for (s, alm, _), (_, dif, teo) in ult.items():
        for clave in (s, (s, alm)):
            out[clave][0] += 1
            out[clave][1] += 1 if dif <= max(TOL_EXACTO[0], TOL_EXACTO[1] * teo) else 0
    return out


PLAZO_WMS_DIAS = 3        # 13/11/2026: una compra tiene 3 dias habiles para quedar recibida en el WMS


def vence_wms_fn(cur, dias=PLAZO_WMS_DIAS):
    """vence(fecha) -> el dia en que vence el plazo de una compra de esa fecha: dias habiles despues (ctl.calendario_operativo)."""
    habil = {r[0]: bool(r[1]) for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo").fetchall()}

    def vence(f):
        d, n = f, 0
        while n < dias:
            d += dt.timedelta(days=1)
            if habil.get(d, d.weekday() < 5):
                n += 1
        return d
    return vence


def compras_wms(cur, desde, periodo=lunes, corte=None, en_plazo=None):
    """
    {periodo o (periodo, almacen): (lineas de compra del ERP, registradas en el WMS)}. Las compras a Optimar (traspasos) no cuentan.
    corte (13/11/2026): con una fecha, solo cuentan las lineas cuyo plazo de PLAZO_WMS_DIAS dias habiles ya vencio ese dia (la
    compra del martes vence el viernes; la del miercoles, el lunes). Las demas no entran al porcentaje: se suman en en_plazo
    ({clave: lineas}) si se pasa un dict. Sin corte, todas cuentan, como antes.
    """
    out = collections.defaultdict(lambda: [0, 0])
    vence = vence_wms_fn(cur) if corte else None
    for r in cur.execute("""
        SELECT fecha, almacen_id, estado FROM mod.der_recepcion_conc
        WHERE entrada_erp IS NOT NULL AND fecha >= ? AND estado NOT IN ('TRASPASO DE OPTIMAR', 'EN WMS SIN ERP')""", desde).fetchall():
        f = r[0].date() if isinstance(r[0], dt.datetime) else r[0]
        s = periodo(f)
        claves = (s, (s, int(r[1]) if r[1] is not None else None))
        if vence is not None and vence(f) > corte:
            if en_plazo is not None:
                for clave in claves:
                    en_plazo[clave] = en_plazo.get(clave, 0) + 1
            continue
        for clave in claves:
            out[clave][0] += 1
            out[clave][1] += 1 if str(r[2]).strip() in ("CONCILIADO", "BRECHA", "RECIBIDO EN CERO", "SIN CONFIRMAR EN WMS") else 0
    return out


def valor_inventario(cur, costo=None):
    """
    (fecha de la foto, {almacen: RD$}): la existencia guardada de la ultima foto, al costo de cada articulo.

    Desde el 26/11/2026 (direccion: «un solo costo en todo el cierre») es el mismo costo con que se valora un faltante
    (reglas.costo_de): el del maestro de articulos si valor.costo_fuente = maestro, y el del ultimo movimiento del kardex
    si no, o si el articulo no tiene costo en el maestro. Antes era siempre el del kardex, con el mismo defecto que los
    faltantes: una compra a la empresa hermana subia el valor de todo lo que habia de ese articulo.
    `costo`: otra funcion costo(cur, articulo), para comparar (el aviso del cambio usa reglas.costo_kardex).
    """
    costo = costo or R.costo_de
    fecha = cur.execute("SELECT MAX(fecha) FROM foto.existencia_diaria WHERE exist_guardada IS NOT NULL").fetchone()[0]
    out = {}
    for alm, art, q in cur.execute("SELECT almacen_id, articulo_id, exist_guardada FROM foto.existencia_diaria WHERE fecha = ?", fecha).fetchall():
        alm = int(alm)
        out.setdefault(alm, 0.0)
        if q is not None and q > 0:
            c = costo(cur, art)
            if c:
                out[alm] += float(q) * c
    return fecha, out
