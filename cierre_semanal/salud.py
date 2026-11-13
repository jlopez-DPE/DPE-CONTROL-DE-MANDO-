# -*- coding: utf-8 -*-
"""
salud.py - R00: ¿se puede confiar en lo que la base tiene AHORA?

Corre despues de la carga y antes de las reglas. Mira la base, no la salida de
la carga: lo que cuenta es que cada fuente este fresca y entera, no que un paso
haya dicho «ok».

    python salud.py             revisa, anota en ctl.salud y sale con 0 (bien, o con avisos) o 2 (bloquea)
    python salud.py --mostrar   revisa y muestra; no anota

QUE MIRA

    ERP    cada tabla que se lee del ERP (kardex, transacciones, compras,
           envios, packing, devoluciones), por empresa: la ultima lectura buena
           tiene que ser de hace menos de r00.erp_minutos (45). Si no, BLOQUEA:
           con el ERP viejo las reglas darian por resuelto lo que no vieron y
           por nuevo lo que ya estaba.
    WMS    la ultima instantanea tiene que ser de hace menos de r00.wms_minutos
           (90). Si no, AVISA: las reglas del WMS (R04, R12) tienen su propia
           guarda y no juzgan lo que el WMS todavia no trae. Tambien avisa si
           la ultima copia trae muchas menos filas que la anterior
           (r00.caida_pct, 10 %): una hoja a medias.
    FOTO   en dia habil, la foto de existencias tiene que ser de hoy. Si no,
           AVISA: R08, R09 y R13 juzgan con la ultima que haya.
    RECEPCION (etapa 6, F1) el servicio de recepcion: /api/v1/salud tiene que
           responder sin alertas; cada vista aud tiene que haberse leido bien en
           la ultima carga y hace menos de r00.recepcion_minutos (45); y el
           seguro de lector_recepcion.py no tiene que haber negado nada en 24 h.
           Todo AVISA: las reglas de recepcion (F2) llevan su propia guarda, y el
           resto del cierre no depende del servicio.
    CONFIGURACION (11/11/2026) ninguna que falte pasa en silencio: las variables
           obligatorias del .env (el ERP, el flujo de n8n del cierre, la clave de
           recepcion); con el bot de auditoria prendido, su flujo y
           destinatarios.json; y si el latido de hoy dijo que no sale por
           configuracion. AVISA. (Lo que le falta a un programa lo detiene al
           arrancar, con el codigo 78: configuracion.py.)
    FERIADOS los de recepcion (almacenes.json) y los del calendario del cierre
           (ctl.calendario_operativo) tienen que cubrir los proximos
           r00.feriados_dias (60). Si no, AVISA: sin ellos, los plazos en dias
           habiles cuentan los feriados como laborables.

QUE HACE EL CICLO CON ESTO

    Si algo BLOQUEA, ciclo.py no corre las reglas: el mensaje sale con los
    casos de la vuelta anterior y un renglon que lo dice. Un mensaje puntual y
    tranquilo con datos viejos, sin avisarlo, es peor que ninguno.
"""
import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import reglas as R        # noqa: E402

SALUD_RECEPCION_URL = os.getenv("RECEPCION_SALUD_URL", "http://127.0.0.1:8080/api/v1/salud")
PARAMETROS_RECEPCION = Path(os.getenv("RECEPCION_PARAMETROS_DIR", str(RAIZ / "turnos" / "parametros")))

# Lo que se lee del ERP en cada vuelta: tabla de ctl.extraccion -> como se le dice.
ERP = {"TinvMovimientosDetalle": "kardex", "TinvTransacciones": "transacciones", "TsupRecepcionMercancias": "compras",
       "TvenFacturasEnvios": "envíos", "packing": "packing", "TvenDevoluciones": "devoluciones"}
ORDEN = {"ok": 0, "avisa": 1, "bloquea": 2}


def _hm(t):
    return t.strftime("%H:%M") if t else "nunca"


def _cuando(t, ahora):
    if not t:
        return "nunca"
    return "las " + _hm(t) if t.date() == ahora.date() else "el %s a las %s" % (t.strftime("%d/%m"), _hm(t))


def juzgar_erp(ultimas, ahora, minutos):
    """
    ultimas: {(fuente, tabla): datetime de la ultima lectura buena, o None}.
    Devuelve (nivel, detalle). Funcion pura.
    """
    viejas = sorted((ERP.get(tabla, tabla), fuente, t) for (fuente, tabla), t in ultimas.items()
                    if t is None or (ahora - t).total_seconds() > minutos * 60)
    if not viejas:
        return "ok", "leído a las %s" % _hm(max(ultimas.values())) if ultimas else "sin lecturas"
    mas_vieja = min((t for _, _, t in viejas if t), default=None)
    nombres = sorted({n for n, _, _ in viejas})
    return "bloquea", "el ERP no se lee desde %s (%s)" % (_cuando(mas_vieja, ahora), ", ".join(nombres))


def juzgar_wms(generada, ahora, minutos, filas_ultima=None, filas_anterior=None, caida_pct=10.0):
    """La edad de la ultima instantanea del WMS y si vino entera. Devuelve [(nivel, detalle)]. Funcion pura."""
    out = []
    if generada is None:
        out.append(("avisa", "la base no tiene ninguna copia del WMS"))
    elif (ahora - generada).total_seconds() > minutos * 60:
        out.append(("avisa", "el WMS no exporta desde %s: recepciones y conteos son de esa hora" % _cuando(generada, ahora)))
    if filas_ultima is not None and filas_anterior and filas_ultima < filas_anterior * (1 - caida_pct / 100.0):
        out.append(("avisa", "la última copia del WMS trae %s filas y la anterior traía %s: puede haber llegado a medias"
                    % ("{:,}".format(filas_ultima), "{:,}".format(filas_anterior))))
    return out or [("ok", "copia de las %s" % _hm(generada))]


# ── recepcion (etapa 6, F1) ─────────────────────────────────────────────────
def pedir_salud(url=None, tope=5):
    """
    GET /api/v1/salud del servicio de recepcion (en esta PC), con su clave en X-Turnos-Clave (RECEPCION_API_CLAVE del .env,
    la misma TURNOS_API_CLAVE del servicio): el JSON, o la excepcion si no responde.
    """
    import urllib.request
    pedido = urllib.request.Request(url or SALUD_RECEPCION_URL, headers={"X-Turnos-Clave": os.getenv("RECEPCION_API_CLAVE", "")})
    with urllib.request.urlopen(pedido, timeout=tope) as r:
        return json.loads(r.read().decode("utf-8"))


def juzgar_servicio(respuesta):
    """respuesta: el JSON de /salud o la excepcion de pedirlo. (nivel, detalle). Funcion pura."""
    if isinstance(respuesta, BaseException) or not isinstance(respuesta, dict):
        motivo = str(respuesta).strip() if isinstance(respuesta, BaseException) else "respuesta que no se entiende"
        return "avisa", "el servicio de recepción no responde (/api/v1/salud): %s" % (motivo[:120] or type(respuesta).__name__)
    alertas = [str(a) for a in (respuesta.get("alertas") or [])]
    if alertas or respuesta.get("ok") is False:
        return "avisa", "el servicio de recepción avisa: " + ("; ".join(alertas) or "ok = false, sin detalle")
    return "ok", "el servicio de recepción responde sin alertas"


def juzgar_vistas(lotes, nombres, ahora, minutos):
    """
    lotes: {tabla_origen: (estado, inicio_ts, error)} del ultimo lote de cada vista; nombres: las vistas que se cargan
    ('aud.recepciones', ...). [(nivel, detalle)]. Funcion pura.
    """
    if not any(n in lotes for n in nombres):
        return [("avisa", "la recepción nunca se ha cargado al cierre (cargar_recepcion.py)")]
    out = []
    malas = [n for n in nombres if n not in lotes or lotes[n][0] != "ok"]
    if malas:
        errores = [lotes[n][2] for n in malas if n in lotes and lotes[n][2]]
        out.append(("avisa", "no se pudo leer %s%s" % (", ".join(malas), (": " + str(errores[0])[:120]) if errores else "")))
    buenas = [lotes[n][1] for n in nombres if n in lotes and lotes[n][0] == "ok" and lotes[n][1]]
    if buenas:
        ultima = min(buenas)
        if (ahora - ultima).total_seconds() > minutos * 60:
            out.append(("avisa", "la recepción no se carga desde %s" % _cuando(ultima, ahora)))
    return out or [("ok", "vistas de recepción leídas a las %s" % _hm(min(buenas)))]


def cobertura_feriados(feriados):
    """Hasta que fecha se da por completa una lista de feriados: el 31/12 del ultimo anio que trae (como el servicio)."""
    return dt.date(max(f.year for f in feriados), 12, 31) if feriados else None


def juzgar_feriados(nombre, feriados, hoy, dias, ultimo_dia=None):
    """(nivel, detalle) de una lista de feriados contra los proximos `dias`. ultimo_dia: hasta donde llega el calendario. Funcion pura."""
    limite = hoy + dt.timedelta(days=dias)
    de = ("del " + nombre[3:]) if nombre.startswith("el ") else ("de " + nombre)
    if ultimo_dia is not None and ultimo_dia < limite:
        return "avisa", "%s llega hasta el %s y no cubre los próximos %d días" % (nombre, ultimo_dia.strftime("%d/%m/%Y"), dias)
    fin = cobertura_feriados(feriados)
    if fin is None:
        return "avisa", "%s no tiene feriados: los plazos en días hábiles cuentan los feriados como laborables" % nombre
    if fin < limite:
        return "avisa", "los feriados %s terminan el %s y no cubren los próximos %d días: falta cargar los de %d" % (
            de, fin.strftime("%d/%m/%Y"), dias, fin.year + 1)
    return "ok", "los feriados %s cubren hasta el %s" % (de, fin.strftime("%d/%m/%Y"))


def feriados_de_recepcion(carpeta=None):
    """Los feriados de almacenes.json del servicio (solo se lee el archivo), como fechas."""
    datos = json.loads((Path(carpeta or PARAMETROS_RECEPCION) / "almacenes.json").read_text(encoding="utf-8"))
    return sorted(dt.date.fromisoformat(str(f)[:10]) for f in (datos.get("feriados") or []))


def revisar_recepcion(cur, ahora, salud_recepcion=None, carpeta=None):
    """
    La R00 de recepcion: [{fuente, nivel, detalle}]. No escribe. salud_recepcion() -> JSON (los bancos pasan otra).
    13/11/2026: con recepcion.reglas_activas = 0 la recepcion del servicio esta en pausa en el cierre (se muda a SERVIDOR-DPE
    y la base de esta PC deja de ser la que se usa): no se pide /salud ni se juzga su carga; una linea lo dice. Los feriados, si.
    """
    out = []
    if pausada(cur):
        out.append({"fuente": "RECEPCION", "nivel": "ok", "detalle": PAUSA})
    else:
        out += _revisar_servicio(cur, ahora, salud_recepcion)

    dias = int(R.parametro(cur, "r00.feriados_dias", 60))
    try:
        nivel, detalle = juzgar_feriados("recepción (almacenes.json)", feriados_de_recepcion(carpeta), ahora.date(), dias)
    except (OSError, ValueError) as e:
        nivel, detalle = "avisa", "no se pudieron leer los feriados de recepción (almacenes.json): %s" % str(e)[:100]
    out.append({"fuente": "FERIADOS", "nivel": nivel, "detalle": detalle})
    del_cierre = [r[0] for r in cur.execute("SELECT fecha FROM ctl.calendario_operativo WHERE es_feriado = 1").fetchall()]
    ultimo = cur.execute("SELECT MAX(fecha) FROM ctl.calendario_operativo").fetchone()[0]
    nivel, detalle = juzgar_feriados("el calendario del cierre", del_cierre, ahora.date(), dias, ultimo)
    out.append({"fuente": "FERIADOS", "nivel": nivel, "detalle": detalle})
    return out


PAUSA = "la recepción del servicio está en pausa en el cierre (recepcion.reglas_activas = 0): no se le pide /salud ni se lee su base"


def pausada(cur):
    """True si la recepcion del servicio esta en pausa en el cierre (recepcion.reglas_activas distinto de 1)."""
    return str(R.parametro(cur, "recepcion.reglas_activas", "0")).strip() != "1"


def _revisar_servicio(cur, ahora, salud_recepcion=None):
    """El servicio (/api/v1/salud), la frescura de su carga y el seguro del lector: lo que la pausa deja de mirar."""
    import cargar_recepcion as CR
    out = []
    try:
        respuesta = (salud_recepcion or pedir_salud)()
    except Exception as e:      # noqa: BLE001
        respuesta = e
    nivel, detalle = juzgar_servicio(respuesta)
    out.append({"fuente": "RECEPCION", "nivel": nivel, "detalle": detalle})

    nombres = ["aud." + v.nombre for v in CR.VISTAS]
    lotes = {}
    for r in cur.execute("""SELECT e.tabla_origen, e.estado, e.inicio_ts, e.error FROM ctl.extraccion e
                            WHERE e.fuente = 'RECEPCION' AND e.extraccion_id = (SELECT MAX(x.extraccion_id) FROM ctl.extraccion x
                                  WHERE x.fuente = 'RECEPCION' AND x.tabla_origen = e.tabla_origen)""").fetchall():
        lotes[R._txt(r[0])] = (R._txt(r[1]), r[2], R._txt(r[3]))
    minutos = int(R.parametro(cur, "r00.recepcion_minutos", 45))
    for nivel, detalle in juzgar_vistas(lotes, nombres, ahora, minutos):
        out.append({"fuente": "RECEPCION", "nivel": nivel, "detalle": detalle})

    negadas = cur.execute("SELECT COUNT(*) FROM ctl.escritura_negada WHERE ts >= ?", ahora - dt.timedelta(hours=24)).fetchone()[0]
    if negadas:
        out.append({"fuente": "RECEPCION", "nivel": "avisa",
                    "detalle": "el seguro negó %d sentencia%s sobre la base Recepción en 24 h (ctl.escritura_negada)" % (negadas, "" if negadas == 1 else "s")})
    return out


def ultimo_latido(hoy, carpeta=None):
    """El ultimo renglon del registro del latido de hoy (logs/latido_<dia>.log), o None si hoy no corrio."""
    ruta = Path(carpeta or os.getenv("VIGILANTE_SALUD_DIR") or (RAIZ / "cierre_semanal" / "logs")) / ("latido_%s.log" % hoy.isoformat())
    try:
        lineas = [l for l in ruta.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
    except OSError:
        return None
    return lineas[-1] if lineas else None


def juzgar_configuracion(faltan, bot_activo=False, faltan_bot=(), errores_destinatarios=(), latido=None):
    """
    (nivel, detalle) de la configuracion (11/11/2026: ninguna que falte pasa en silencio). Funcion pura.
    faltan / faltan_bot: [(variable, para que)] de configuracion.faltantes(). El bot de auditoria solo cuenta si esta
    prendido. latido: el ultimo renglon de su registro de hoy; si dice que no sale por configuracion, se repite aqui.
    Nunca lleva el valor de nada, solo el nombre de lo que falta.
    """
    partes = []
    if faltan:
        partes.append("falta en el .env: " + B.CFG.corto(faltan))
    if bot_activo:
        if faltan_bot:
            partes.append("el bot de auditoría está prendido y falta en el .env: " + B.CFG.corto(faltan_bot))
        errores = list(errores_destinatarios or [])
        if errores:
            partes.append("destinatarios.json: %s%s" % (errores[0], (" (y %d más)" % (len(errores) - 1)) if len(errores) > 1 else ""))
    if latido and B.CFG.MARCA in latido:
        partes.append(latido.split(B.CFG.MARCA, 1)[1].strip(" :."))
    return ("avisa", "; ".join(partes)) if partes else ("ok", "completa")


def revisar_configuracion(cur, ahora, entorno=None, destinatarios=None, latido=False):
    """La fila CONFIGURACION de la R00. `entorno`, `destinatarios` y `latido` son para el banco."""
    bot = str(R.parametro(cur, "auditoria.bot_activo", "0")).strip() == "1"
    errores = []
    if bot:
        import destinatarios as D
        errores = (destinatarios if destinatarios is not None else D.leer())["errores"]
    nivel, detalle = juzgar_configuracion(B.CFG.faltantes("erp", "avisos", "recepcion", entorno=entorno), bot,
                                          B.CFG.faltantes("auditoria", entorno=entorno) if bot else (), errores,
                                          ultimo_latido(ahora.date()) if latido is False else latido)
    return {"fuente": "CONFIGURACION", "nivel": nivel, "detalle": detalle}


def revisar(cur, ahora=None, salud_recepcion=None):
    """[{fuente, nivel, detalle}], una fila por cosa mirada. No escribe."""
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    erp_min = int(R.parametro(cur, "r00.erp_minutos", 45))
    wms_min = int(R.parametro(cur, "r00.wms_minutos", 90))
    caida = float(R.parametro(cur, "r00.caida_pct", 10))
    out = []

    # Las fuentes del ERP que la base conoce (ERP_DPE, ERP_OPT) y, de cada una, cada tabla.
    fuentes = [R._txt(r[0]) for r in cur.execute("SELECT DISTINCT fuente FROM ctl.extraccion WHERE fuente LIKE 'ERP[_]%'").fetchall()]
    ultimas = {(f, t): None for f in fuentes for t in ERP}
    for r in cur.execute("""SELECT fuente, tabla_origen, MAX(inicio_ts) FROM ctl.extraccion
                            WHERE fuente LIKE 'ERP[_]%' AND estado = 'ok' AND modo <> 'revision' GROUP BY fuente, tabla_origen""").fetchall():
        if (R._txt(r[0]), R._txt(r[1])) in ultimas:
            ultimas[(R._txt(r[0]), R._txt(r[1]))] = r[2]
    nivel, detalle = juzgar_erp(ultimas, ahora, erp_min)
    out.append({"fuente": "ERP", "nivel": nivel, "detalle": detalle})

    marca = cur.execute("SELECT ultimo_modificado FROM ctl.marca_agua WHERE fuente = 'WMS' AND tabla_origen = 'instantanea'").fetchone()
    generada = marca[0] if marca else None
    if isinstance(generada, str):
        generada = dt.datetime.fromisoformat(generada[:19].replace(" ", "T"))
    filas = [int(r[0] or 0) for r in cur.execute("""SELECT TOP 2 filas_leidas FROM ctl.extraccion WHERE fuente = 'WMS' AND estado = 'ok'
                                                    ORDER BY extraccion_id DESC""").fetchall()]
    for nivel, detalle in juzgar_wms(generada, ahora, wms_min, filas[0] if filas else None, filas[1] if len(filas) > 1 else None, caida):
        out.append({"fuente": "WMS", "nivel": nivel, "detalle": detalle})

    habil = cur.execute("SELECT es_habil FROM ctl.calendario_operativo WHERE fecha = ?", ahora.date()).fetchone()
    foto = cur.execute("SELECT MAX(fecha) FROM foto.existencia_diaria WHERE exist_guardada IS NOT NULL").fetchone()[0]
    if (habil is None or habil[0]) and foto != ahora.date():
        out.append({"fuente": "FOTO", "nivel": "avisa",
                    "detalle": "no hay foto de existencias de hoy: saldos negativos y descuadres se juzgan con la del %s"
                               % (foto.strftime("%d/%m") if foto else "—")})
    else:
        out.append({"fuente": "FOTO", "nivel": "ok", "detalle": "foto del %s" % (foto.strftime("%d/%m") if foto else "—")})
    out += revisar_recepcion(cur, ahora, salud_recepcion)
    out.append(revisar_configuracion(cur, ahora))
    return out


def peor(resultados):
    return max((r["nivel"] for r in resultados), key=lambda n: ORDEN[n], default="ok")


def anotar(cur, resultados, ahora):
    for r in resultados:
        cur.execute("INSERT INTO ctl.salud (ts, fuente, ok, nivel, detalle) VALUES (?, ?, ?, ?, ?)",
                    ahora, r["fuente"], 1 if r["nivel"] == "ok" else 0, r["nivel"], r["detalle"][:300])


def main():
    p = argparse.ArgumentParser(description="R00: la salud de las fuentes antes de juzgar")
    p.add_argument("--mostrar", action="store_true", help="solo mostrar; no anota en ctl.salud")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion() as con:
        cur = con.cursor()
        resultados = revisar(cur, ahora)
        if not a.mostrar:
            anotar(cur, resultados, ahora)
    # Una linea por resultado, con el nivel delante: asi las lee ciclo.py.
    for r in resultados:
        print("%s %s: %s" % (r["nivel"].upper(), r["fuente"], r["detalle"]))
    return 2 if peor(resultados) == "bloquea" else 0


if __name__ == "__main__":
    sys.exit(main())
