# -*- coding: utf-8 -*-
"""
operativo.py - Los reportes operativos, en PDF: el del dia y el de la semana. Sin montos.

El dinero va solo en los reportes gerenciales (reporte.py el del dia,
direccion.py el de la semana, mensual.py el del mes). Lo decidio la persona que
opera el 06/10/2026: «en el reporte operacional no involucres montos, solo en
el gerencial». Ese mismo dia pidio el detalle («tareas que quedaron abiertas y
cuantos dias tienen, traslados sin cerrar y desde cuando, packing list con
sobreventas, compras sin registrar, y si esta todo bien dejarlo comentado») y
despues el corte: «que el operativo mida solo lo del dia y lo acumulado
aparte; tambien puede tener un reporte semanal de lo que queda abierto». Y
luego: «agrega mas detalles al operativo, por ejemplo el nombre del
producto»: cada renglon lleva debajo sus productos, los de mayor cantidad o
diferencia primero, con su cantidad (lista_productos).

EL 07/10/2026, DOS ACLARACIONES DE LA PERSONA QUE OPERA

    El packing list y el envio de ruta son lo mismo. Pedido, ruta, camion y
    chofer; el packing list se crea con el movimiento ENVIO RUTA (clase 26),
    que reserva el inventario sin facturarlo (lo saca del sistema por un
    tiempo); se confirma lo que se monto y se libera como factura. Se mide por
    packing list (creados, cerrados y facturados, abiertos), no por lineas; y
    de lo que no se monto sale una pregunta para el dia siguiente: si el
    sistema no tenia existencia, revisar en fisico y validar; si tenia, ¿no
    cupo en el camion o no estaba en fisico? Y si su reserva no se libero,
    sigue reservado (packing_del_periodo).

    Cada diferencia de conteo lleva su cantidad y su nivel: CRITICO, MEDIO o
    BAJO, por lo que vale al ultimo costo del kardex (nivel). BAJO es menos de
    200 pesos (conteo.nivel_bajo_rd): se muestra, pero no es una diferencia
    relevante y no cuenta. CRITICO es desde 10,000 (conteo.nivel_critico_rd,
    el mismo tope del ajuste sin justificar). El reporte no muestra montos.

    python operativo.py            el del dia, en data/cierre/operativo_AAAA-MM-DD.pdf
    python operativo.py --semana   el de la ultima semana cerrada, en data/cierre/operativo_AAAA-Wnn.pdf
    python operativo.py --html     deja tambien el HTML al lado

EL DEL DIA (cada dia habil, 18:10)

    LO DEL DIA, control por control, solo lo que tiene fecha de hoy (el lunes,
    tambien lo del sabado y el domingo):

        Conteos del WMS          los que se abrieron hoy y los de antes que se cerraron hoy
        Recepciones y compras    las recepciones del WMS y las compras del ERP de hoy, y como quedaron
        Traslados                los enviados o recibidos hoy
        Packing list             los creados hoy y los de antes cerrados hoy (el envio de ruta): lo
                                 confirmado, lo facturado, lo que no se monto y lo que sigue reservado
        Ajustes manuales         cada uno, y si se justifico
        Devoluciones             las de hoy y su reingreso

    Cada control dice «Al dia» (lo de hoy quedo bien), «En curso» (algo de hoy
    sigue abierto, dentro de su plazo) o «Revisar» (algo de hoy ya es un
    problema: una sobreventa, un ajuste sin justificar, un envio cerrado sin
    reversar, un traslado que no cuadra, una compra que no cuadra).

    LO ACUMULADO va aparte y en una tabla: por control, cuanto sigue abierto de
    cualquier fecha, cuanto esta atrasado, lo mas viejo, y lo que entro y salio
    desde el reporte anterior. El detalle va en el reporte de la semana.

EL DE LA SEMANA (al cerrar la semana: viernes 18:10)

    Lo que queda abierto, control por control, con los dias de cada pendiente,
    y el movimiento de la semana: lo que habia al empezar, lo que entro, lo que
    salio y lo que queda. Ademas, el packing y los ajustes sin justificar de la
    semana. Empieza con la semana 41 de 2026: la primera con foto diaria.

LA FOTO DE CADA DIA (aud.pendiente_diario)

    Para saber que entro y que salio, cada reporte del dia que se manda guarda
    lo abierto de ese dia: una fila por pendiente (control y clave). La primera
    foto es del 06/10/2026.

DE DONDE SALE LO ACUMULADO

    De las tablas que las reglas rehacen en cada vuelta: el pareo de traslados
    (mod.der_traslado_par), la ruta (mod.der_ruta), las devoluciones
    (mod.der_devolucion_ciclo) y las tareas del WMS (mod.fct_conteo_wms). Las
    compras sin registrar, las recepciones sin confirmar y los conteos por
    ajustar salen de los casos del cierre (aud.hallazgo) que la ultima vuelta
    volvio a ver. Cada vuelta rehace solo su ventana (la semana; cinco a las
    18:10): una fila mas vieja guarda el estado de la ultima vuelta que la vio y
    se marca con «†». Lo heredado del arranque va como cuenta: tiene plazo propio.

PLAZOS, EN DIAS HABILES

    Traslado sin recibir        traslado.transito_dias (1)
    Envio con transito          ruta.transito_dias (1)
    Tarea abierta en el WMS     conteo.dias_abierto (1); el mismo para que Logistica confirme una recepcion
    Recepcion sin cerrar        7, el de la conciliacion (pareo.RECEP_DIAS_COMPRAS)
    Registrar una compra        3: la recepcion del WMS puede llegar hasta 3 dias despues de la
                                entrada del ERP (pareo.RECEP_DIAS_ANTES)
    Ajustar un conteo           conteo.dias_habiles_reflejo (3)

Los residuos decimales (menos de una unidad) no se listan: van como cuenta.
Lee de la base; solo guardar_foto escribe (la llama entrega.py).
"""
import argparse
import datetime as dt
import html
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B        # noqa: E402
import dinero as D      # noqa: E402
import notificar as N   # noqa: E402
import pareo as PA      # noqa: E402
import pulso as P       # noqa: E402
import reglas as R      # noqa: E402
import reporte as RP    # noqa: E402

TOPE = 8                  # renglones por seccion del dia; lo demas, en una linea
TOPE_SEMANA = 15          # renglones por seccion en el reporte de la semana
AB = "('Abierta', 'Reabierta', 'En investigacion')"
CLASE = {17: "Positivo", 18: "Negativo", 19: "Avería"}
PRIMERA_SEMANA = dt.date(2026, 10, 5)      # la primera semana con foto diaria: antes no hay movimiento que contar
# Lo acumulado, en este orden. La clave corta es la que se guarda en la foto.
CONTROLES = (("tareas", "Tareas del WMS"), ("traslados", "Traslados"), ("compras", "Compras sin registrar"),
             ("conteos", "Conteos por ajustar"), ("envios", "Packing list con reserva"), ("devoluciones", "Devoluciones"))
FICHA = {"ok": "Al día", "pend": "Pendiente", "mal": "Atrasado"}         # lo acumulado
FICHA_DIA = {"ok": "Al día", "pend": "En curso", "mal": "Revisar"}        # lo del dia
NIVEL_ORDEN = {"CRÍTICO": 0, "MEDIO": 1, "BAJO": 2}
NIVEL_CLASE = {"CRÍTICO": "mal", "MEDIO": "pend", "BAJO": "bajo"}
RESERVA_PUESTA = ("ENVÍO CERRADO SIN REVERSO", "ENVÍO ABIERTO")


def nivel(valor, cantidad, bajo=200.0, critico=10000.0):
    """
    CRÍTICO, MEDIO o BAJO de una diferencia de conteo, por lo que vale al ultimo
    costo del kardex. BAJO no es una diferencia relevante: se muestra, pero no
    cuenta. Sin costo conocido decide la cantidad: menos de una unidad es BAJO;
    si no, MEDIO. Funcion pura.
    """
    if valor is None:
        return "BAJO" if abs(float(cantidad or 0)) < 1 else "MEDIO"
    v = abs(float(valor))
    if v < bajo:
        return "BAJO"
    return "CRÍTICO" if v >= critico else "MEDIO"


def umbrales(cur):
    """(bajo, critico) del nivel: conteo.nivel_bajo_rd (200) y conteo.nivel_critico_rd (10,000)."""
    def p(clave, defecto):
        try:
            return float(R.parametro(cur, clave, defecto))
        except (TypeError, ValueError):
            return float(defecto)
    return p("conteo.nivel_bajo_rd", 200), p("conteo.nivel_critico_rd", 10000)


def pregunta(disponible, falto, tol=0.0005):
    """La pregunta para el dia siguiente de un producto que no se monto, por la existencia del sistema ese dia. Funcion pura."""
    disponible = float(disponible or 0)
    if disponible <= tol:
        return "Sin existencia en el sistema: revisar en físico y validar."
    if disponible + tol >= float(falto or 0):
        return "Había %s en el sistema: ¿no cupo en el camión o no estaba en físico?" % P._q(disponible)
    return "Había solo %s en el sistema: revisar en físico y validar." % P._q(disponible)

ESQUEMA = """
IF OBJECT_ID('aud.pendiente_diario') IS NULL
CREATE TABLE aud.pendiente_diario (
    fecha date NOT NULL, control varchar(20) NOT NULL, clave nvarchar(150) NOT NULL, desde date NULL, vencido bit NOT NULL,
    guardado_ts datetime2(0) NOT NULL CONSTRAINT df_pendiente_diario_ts DEFAULT SYSDATETIME(),
    CONSTRAINT pk_pendiente_diario PRIMARY KEY (fecha, control, clave));
"""


def _s(v):
    return "" if v is None else str(v).strip()


def _vivos(regla):
    """Los casos que la ultima vuelta de la regla volvio a ver (lo que la regla dejo de mirar no cuenta)."""
    return ("h.visto_ultima_vez_ts >= DATEADD(day, -1, (SELECT MAX(visto_ultima_vez_ts) FROM aud.hallazgo WHERE regla_id = '%s'))" % regla)


def _corto(nombre, n=38):
    """El nombre de un producto sin su presentacion (lo que va despues de « - ») y a lo mas n letras. Funcion pura."""
    nombre = (nombre or "").split(" - ")[0].strip()
    return nombre if len(nombre) <= n else nombre[:n - 1].rstrip() + "…"


def lista_productos(pares, nombre, tope=3, cantidad=True):
    """
    «NOMBRE (q) · NOMBRE (q) · y N más» de [(articulo, cantidad)]: con
    cantidad, primero los de mayor cantidad (en valor absoluto); sin ella, en el
    orden en que vienen y solo el nombre. Funcion pura.
    """
    pares = list(pares)
    if cantidad:
        pares.sort(key=lambda x: -abs(float(x[1] or 0)))
    partes = ["%s (%s)" % (_corto(nombre(a)), P._q(q)) if cantidad and q is not None else _corto(nombre(a)) for a, q in pares[:tope]]
    if len(pares) > tope:
        partes.append("y %d más" % (len(pares) - tope))
    return " · ".join(partes)


def _por_lote(cur, sql, valores, *antes):
    """Las filas de una consulta con «IN (%s)», de 500 en 500 valores (los parametros `antes` van primero)."""
    valores, filas = list(valores), []
    for i in range(0, len(valores), 500):
        parte = valores[i:i + 500]
        filas += cur.execute(sql % ",".join("?" * len(parte)), *antes, *parte).fetchall()
    return filas


def _productos_de_tareas(cur, tareas, nombre, nivel_fn=None):
    """
    A cada tarea del WMS (por su id), la linea de sus productos: los que tienen
    diferencia primero; en una recepcion sin diferencias, lo recibido; si nada
    se ha contado, solo los nombres. Con nivel_fn, cada diferencia lleva su
    nivel (x["difs"], lo relevante primero) y x["relevantes"] cuenta las que no
    son BAJO.
    """
    lineas = {}
    for r in _por_lote(cur, """SELECT conteo_id, articulo_id, contado, diferencia, fisico, tipo_origen, teorico FROM mod.fct_conteo_wms
                               WHERE es_vigente = 1 AND conteo_id IN (%s)""", [x["id"] for x in tareas]):
        lineas.setdefault(_s(r[0]), []).append(r)
    for x in tareas:
        ls = lineas.get(x["id"], [])
        difs = [{"art": r[1], "nombre": nombre(r[1]), "teorico": float(r[6] or 0), "fisico": float(r[4] or 0), "dif": float(r[3]),
                 "nivel": nivel_fn(r[1], r[3]) if nivel_fn else None} for r in ls if r[2] and r[3] is not None and abs(float(r[3])) > 0.001]
        difs.sort(key=lambda f: (NIVEL_ORDEN.get(f["nivel"], 3), -abs(f["dif"])))
        x["difs"] = difs
        x["relevantes"] = sum(1 for f in difs if f["nivel"] in ("CRÍTICO", "MEDIO"))
        dif = [(f["art"], f["dif"]) for f in difs]
        if difs and nivel_fn:
            x["productos"] = "Con diferencia: " + " · ".join("%s (%s, %s)" % (_corto(f["nombre"]), P._q(f["dif"]), f["nivel"].lower()) for f in difs[:3]) + \
                (" · y %d más" % (len(difs) - 3) if len(difs) > 3 else "")
        elif dif:
            x["productos"] = "Con diferencia: " + lista_productos(dif, nombre)
        elif any(_s(r[5]) == "Recepcion" for r in ls):
            x["productos"] = "Recibido: " + lista_productos([(r[1], float(r[4] or 0)) for r in ls], nombre)
        else:
            x["productos"] = lista_productos([(r[1], None) for r in ls], nombre, cantidad=False)


def _productos_de_compras(cur, compras, nombre):
    """A cada entrada de compra del ERP, sus productos con la cantidad que entro."""
    lineas = {}
    for r in _por_lote(cur, """SELECT empresa, CAST(recepcion_id AS varchar(30)), articulo_id, SUM(cantidad_total) FROM mod.fct_recepcion_erp
                               WHERE CAST(recepcion_id AS varchar(30)) IN (%s) GROUP BY empresa, recepcion_id, articulo_id""",
                       sorted({x["doc"] for x in compras})):
        lineas.setdefault((_s(r[0]), _s(r[1])), []).append((r[2], float(r[3] or 0)))
    for x in compras:
        x["productos"] = lista_productos(lineas.get((x["empresa"], x["doc"]), []), nombre)


def _dos(linea, debajo=""):
    """Una celda de dos renglones: lo que es y, debajo, sus productos."""
    return _e(linea) + ('<small>%s</small>' % _e(debajo) if debajo else "")


def plazos(cur):
    def p(clave, defecto):
        try:
            return int(R.parametro(cur, clave, defecto))
        except (TypeError, ValueError):
            return defecto
    return {"traslado": p("traslado.transito_dias", 1), "ruta": p("ruta.transito_dias", 1), "tarea": p("conteo.dias_abierto", 1),
            "reflejo": p("conteo.dias_habiles_reflejo", 3), "registrar": PA.RECEP_DIAS_ANTES, "cerrar_recepcion": PA.RECEP_DIAS_COMPRAS}


def estado(items):
    """Lo acumulado: ok si no hay nada; mal si algo paso su plazo; pend si todo esta dentro. Funcion pura."""
    if not items:
        return "ok"
    return "mal" if any(i.get("vencido") for i in items) else "pend"


def peor(estados):
    """El peor de varios estados (ok < pend < mal). Funcion pura."""
    orden = {"ok": 0, "pend": 1, "mal": 2}
    return max(estados, key=lambda e: orden[e], default="ok")


def contexto(cur, ahora):
    """El dia operativo, desde cuando cuenta «lo del dia», los plazos y las funciones de dias y nombres."""
    hoy = P.dia_operativo(cur, ahora.date())
    # Lo del dia empieza el dia despues del dia habil anterior: el lunes cuenta tambien el sabado y el domingo.
    desde = P.dia_operativo(cur, hoy - dt.timedelta(days=1)) + dt.timedelta(days=1)
    entre = R._dias_habiles_fn(cur)
    nombres = {_s(r[0]): _s(r[1]) for r in cur.execute("SELECT articulo_id, nombre FROM mod.dim_articulo WHERE es_vigente = 1").fetchall()}
    bajo, critico = umbrales(cur)
    k = {"hoy": hoy, "desde": desde, "ahora": ahora, "pz": plazos(cur), "umbrales": (bajo, critico)}

    def nivel_de(art, cantidad):
        c = R.costo_de(cur, art)
        return nivel(None if c is None else abs(float(cantidad or 0)) * c, cantidad, bajo, critico)

    def dias(fecha):
        n = entre(fecha, hoy) if fecha else None
        return None if n is None else max(n, 0)

    def item(plazo, fecha, **x):
        d = dias(fecha)
        return dict(x, desde=fecha, dias=d, vencido=d is not None and d > plazo)

    k.update(dias=dias, item=item, nombre=lambda art: nombres.get(_s(art), _s(art)), nivel=nivel_de)
    return k


# ── Lo acumulado: lo que sigue abierto, de cualquier fecha ──────────────────

def acumulado(cur, k):
    hoy, pz, item, nombre, ahora = k["hoy"], k["pz"], k["item"], k["nombre"], k["ahora"]
    s = {}

    # Tareas del WMS: conteos en curso y recepciones sin confirmar o sin cerrar.
    tareas = []
    for r in cur.execute("""
        SELECT k.conteo_id, k.almacen_id, MAX(ISNULL(k.tipo_origen, '')), MIN(k.momento), COUNT(*), SUM(CASE WHEN k.contado = 1 THEN 1 ELSE 0 END)
        FROM mod.fct_conteo_wms k JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id AND a.en_alcance = 1
        WHERE k.es_vigente = 1 AND k.en_curso = 1 AND ISNULL(k.tipo_origen, '') <> 'Recepcion'
        GROUP BY k.conteo_id, k.almacen_id""").fetchall():
        tareas.append(item(pz["tarea"], r[3].date() if r[3] else None, id=_s(r[0]), alm=r[1],
                           que="Recuento abierto" if _s(r[2]) == "Recuento" else "Conteo cíclico abierto",
                           detalle="%s · %s contadas" % (N._plural(r[4], "línea", "líneas"), N._n(r[5] or 0))))
    # Las recepciones salen de los casos de R04 que la ultima vuelta vio. La conciliacion guarda
    # tambien las de enero que el WMS cerro sin la confirmacion de Logistica: no son tareas abiertas,
    # son un paso que falto, y las anteriores al arranque del cierre van como cuenta.
    recep_heredadas = set()
    for r in cur.execute("""
        SELECT h.conteo_wms, MAX(h.almacen_id), MAX(h.tipo), COUNT(*), MAX(CAST(h.es_heredado AS int)), MAX(w.proveedor), MIN(w.fecha), MAX(w.estado)
        FROM aud.hallazgo h LEFT JOIN mod.fct_recepcion_wms w ON w.conteo_id = h.conteo_wms
        WHERE h.regla_id = 'R04' AND h.estado IN %s AND h.tipo IN ('SIN CONFIRMAR EN WMS', 'PENDIENTE DE COMPRAS')
          AND h.conteo_wms IS NOT NULL AND %s
        GROUP BY h.conteo_wms""" % (AB, _vivos("R04"))).fetchall():
        if r[4]:
            recep_heredadas.add(_s(r[0]))
            continue
        logistica = _s(r[2]) == "SIN CONFIRMAR EN WMS"
        cerrada = _s(r[7]).startswith(("Cerrado", "Finalizado"))
        tareas.append(item(pz["tarea"] if logistica else pz["cerrar_recepcion"], r[6], id=_s(r[0]), alm=r[1],
                           que=("Recepción %s sin confirmar por Logística" % ("cerrada" if cerrada else "")).replace("  ", " ") if logistica
                           else "Recepción sin cerrar por Compras",
                           detalle="%s · %s" % (_s(r[5])[:28].strip() or "sin proveedor", N._plural(r[3], "línea", "líneas"))))
    s["tareas"] = sorted(tareas, key=lambda t: (-(t["dias"] or 0), t["id"]))
    s["recepciones_heredadas"] = len(recep_heredadas)
    _productos_de_tareas(cur, s["tareas"], nombre)

    # Traslados enviados y sin recibir: el pareo de R02 y R03. «revisado» es la fecha de la ultima vuelta
    # que vio la fila, si no fue hoy.
    tras = []
    for r in cur.execute("""
        SELECT t.empresa, t.documento, MAX(CAST(t.entre_empresas AS int)), t.origen, MAX(t.destino), MIN(t.fecha_envio), COUNT(*), SUM(t.pendiente),
               MAX(t.estado_pareo), MIN(t.articulo_id), MIN(CAST(e.inicio_ts AS date))
        FROM mod.der_traslado_par t LEFT JOIN aud.ejecucion e ON e.ejecucion_id = t.ejecucion_id
        WHERE t.estado_pareo IN ('SIN RECIBIR', 'EN TRÁNSITO')
        GROUP BY t.empresa, t.documento, t.origen""").fetchall():
        sin_recibir = _s(r[8]) == "SIN RECIBIR"
        x = item(pz["traslado"], r[5], empresa=_s(r[0]), doc=_s(r[1]), entre=bool(r[2]), origen=r[3], destino=r[4], renglones=r[6],
                 pendiente=float(r[7] or 0), sin_recibir=sin_recibir, articulo=nombre(r[9]) if r[6] == 1 else "",
                 revisado=r[10] if r[10] and r[10] < ahora.date() else None)
        x["vencido"] = sin_recibir      # «sin recibir» es, por definicion, lo que paso el plazo de transito
        tras.append(x)
    s["traslados"] = sorted(tras, key=lambda t: (not t["sin_recibir"], -(t["dias"] or 0), t["doc"]))
    faltan = {}
    for r in cur.execute("""SELECT empresa, documento, origen, articulo_id, pendiente FROM mod.der_traslado_par
                            WHERE estado_pareo IN ('SIN RECIBIR', 'EN TRÁNSITO')""").fetchall():
        faltan.setdefault((_s(r[0]), _s(r[1]), r[2]), []).append((r[3], float(r[4] or 0)))
    for x in s["traslados"]:
        x["productos"] = lista_productos(faltan.get((x["empresa"], x["doc"], x["origen"]), []), nombre)

    # Compras: entradas del ERP sin recepcion en el WMS (R04), de las que la ultima vuelta vio.
    compras, espera, heredadas = [], {}, set()
    for r in cur.execute("""
        SELECT h.empresa, h.documento_erp, MAX(h.almacen_id), MAX(h.tercero), MAX(h.tipo), COUNT(*), MAX(CAST(h.es_heredado AS int)),
               MAX(x.nombre), (SELECT MIN(e.fecha) FROM mod.fct_recepcion_erp e
                               WHERE e.empresa = h.empresa AND CAST(e.recepcion_id AS varchar(30)) = h.documento_erp)
        FROM aud.hallazgo h LEFT JOIN ctl.excepcion x ON x.excepcion_id = h.aislado_por
        WHERE h.regla_id = 'R04' AND h.estado IN %s AND h.tipo IN ('SIN REGISTRO WMS', 'CANCELADA CON ENTRADA ERP')
          AND h.documento_erp IS NOT NULL AND %s
        GROUP BY h.empresa, h.documento_erp""" % (AB, _vivos("R04"))).fetchall():
        if r[6]:
            heredadas.add(_s(r[1]))
            continue
        if r[7]:
            g = espera.setdefault(_s(r[7]), [0, 0])
            g[0] += 1
            g[1] += r[5]
            continue
        compras.append(item(pz["registrar"], r[8], empresa=_s(r[0]), doc=_s(r[1]), alm=r[2], proveedor=_s(r[3]), lineas=r[5],
                            cancelada=_s(r[4]) == "CANCELADA CON ENTRADA ERP"))
    s["compras"] = sorted(compras, key=lambda c: (-(c["dias"] or 0), c["doc"]))
    _productos_de_compras(cur, s["compras"], nombre)
    s["compras_espera"] = sorted(espera.items(), key=lambda kv: -kv[1][0])
    s["compras_heredadas"] = len(heredadas)

    # Conteos que encontraron una diferencia y el ERP no ajusto (R12), agrupados por conteo; cada diferencia con su
    # nivel. Un conteo cuyas diferencias son todas BAJO no es relevante: se lista aparte y no cuenta.
    por_conteo, heredados_conteo = {}, 0
    for r in cur.execute("""
        SELECT h.conteo_wms, h.almacen_id, h.articulo_id, h.diferencia, h.severidad_actual, CAST(h.es_heredado AS int), h.tipo
        FROM aud.hallazgo h
        WHERE h.regla_id = 'R12' AND h.estado IN %s AND h.tipo IN ('CONTEO SIN REFLEJO EN ERP', 'POR AJUSTAR, EN PLAZO') AND %s"""
                         % (AB, _vivos("R12"))).fetchall():
        dif = float(r[3] or 0)
        nv = k["nivel"](r[2], dif)
        if r[5]:
            heredados_conteo += 0 if nv == "BAJO" else 1
            continue
        c = por_conteo.setdefault(_s(r[0]), {"conteo": _s(r[0]), "alm": r[1], "productos": 0, "mayor": None, "difs": []})
        c["productos"] += 1
        c["difs"].append({"art": r[2], "nombre": nombre(r[2]), "dif": dif, "nivel": nv})
        if c["mayor"] is None or abs(dif) > abs(c["mayor"][1]):
            c["mayor"] = (nombre(r[2]), dif)
    if por_conteo:
        marcas = ",".join("?" * len(por_conteo))
        cuando = {_s(r[0]): r[1] for r in cur.execute("""SELECT conteo_id, MAX(CAST(momento AS date)) FROM mod.fct_conteo_wms
                                                         WHERE es_vigente = 1 AND conteo_id IN (%s) GROUP BY conteo_id""" % marcas,
                                                      *por_conteo.keys()).fetchall()}
    else:
        cuando = {}
    todos = sorted((item(pz["reflejo"], cuando.get(c), **v) for c, v in por_conteo.items()), key=lambda c: (-(c["dias"] or 0), c["conteo"]))
    for c in todos:
        c["difs"].sort(key=lambda f: (NIVEL_ORDEN[f["nivel"]], -abs(f["dif"])))
        c["nivel"] = c["difs"][0]["nivel"] if c["difs"] else "BAJO"
        c["lista"] = lista_productos([(f["art"], f["dif"]) for f in c["difs"]], nombre)
    s["conteos"] = [c for c in todos if c["nivel"] != "BAJO"]
    s["conteos_bajos"] = [dict(c, vencido=False) for c in todos if c["nivel"] == "BAJO"]
    s["conteos_heredados"] = heredados_conteo

    # Envios de ruta con efecto en el inventario: la ruta de R05, que se rehace entera en cada vuelta.
    env = []
    for r in cur.execute("""SELECT empresa, envio_id, estado, MAX(almacen_id), MIN(dia), COUNT(DISTINCT articulo_id) FROM mod.der_ruta
                            WHERE estado IN ('ENVÍO ABIERTO', 'ENVÍO CERRADO SIN REVERSO') GROUP BY empresa, envio_id, estado""").fetchall():
        x = item(pz["ruta"], r[4], envio=r[1], abierto=_s(r[2]) == "ENVÍO ABIERTO", alm=r[3], productos=r[5])
        x["vencido"] = True             # la regla solo lo deja aqui cuando ya paso el plazo de transito
        env.append(x)
    s["envios"] = sorted(env, key=lambda e: -(e["dias"] or 0))
    en_transito = {}
    for r in cur.execute("""SELECT envio_id, estado, articulo_id FROM mod.der_ruta
                            WHERE estado IN ('ENVÍO ABIERTO', 'ENVÍO CERRADO SIN REVERSO')""").fetchall():
        en_transito.setdefault((r[0], _s(r[1]) == "ENVÍO ABIERTO"), []).append((r[2], None))
    for x in s["envios"]:
        x["lista"] = lista_productos(en_transito.get((x["envio"], x["abierto"]), []), nombre, cantidad=False)
    s["en_ruta"] = cur.execute("SELECT COUNT(DISTINCT envio_id) FROM mod.der_ruta WHERE estado = 'EN RUTA'").fetchone()[0]
    s["envios_viejos"] = cur.execute("""
        SELECT COUNT(*) FROM (SELECT empresa, envio_id FROM mod.fct_envio WHERE es_vigente = 1 AND estado = 'Abierto'
                              GROUP BY empresa, envio_id HAVING MIN(fecha) < DATEADD(day, -30, ?)) x
        WHERE NOT EXISTS (SELECT 1 FROM mod.der_ruta d WHERE d.envio_id = x.envio_id AND d.estado IN ('ENVÍO ABIERTO', 'EN RUTA'))""", hoy).fetchone()[0]

    # Devoluciones de venta sin reingreso (sin contar residuos de menos de una unidad).
    dev, s["devoluciones_residuo"], s["devoluciones_otra"] = [], 0, 0
    for r in cur.execute("""
        SELECT c.documento, c.articulo_id, c.factura, c.devuelta, c.reingresada, c.estado,
               (SELECT MIN(d.fecha) FROM mod.fct_devolucion d WHERE d.empresa = c.empresa AND d.documento_id = c.documento),
               CAST(e.inicio_ts AS date)
        FROM mod.der_devolucion_ciclo c LEFT JOIN aud.ejecucion e ON e.ejecucion_id = c.ejecucion_id
        WHERE c.estado IN ('SIN REINGRESO', 'EN OTRA SUCURSAL')""").fetchall():
        if _s(r[5]) == "EN OTRA SUCURSAL":
            s["devoluciones_otra"] += 1
            if r[7] and r[7] < ahora.date():
                s.setdefault("devoluciones_otra_al", set()).add(r[7])
        elif abs(float(r[3] or 0) - float(r[4] or 0)) < 1:
            s["devoluciones_residuo"] += 1
        else:
            dev.append(dict(item(pz["tarea"], r[6], doc=_s(r[0]), art=_s(r[1]), articulo=nombre(r[1]), factura=_s(r[2]), devuelta=float(r[3] or 0),
                                 reingresada=float(r[4] or 0), revisado=r[7] if r[7] and r[7] < ahora.date() else None), vencido=True))
    s["devoluciones"] = dev
    return s


def claves(a):
    """{control: {clave: pendiente}}: como se reconoce cada pendiente de un dia a otro. Funcion pura."""
    return {"tareas": {x["id"]: x for x in a["tareas"]},
            "traslados": {"%s|%s|%s" % (x["empresa"], x["doc"], x["origen"]): x for x in a["traslados"]},
            "compras": {"%s|%s" % (x["empresa"], x["doc"]): x for x in a["compras"]},
            "conteos": {x["conteo"]: x for x in a["conteos"]},
            "envios": {"%s|%s" % (x["envio"], "abierto" if x["abierto"] else "sin reverso"): x for x in a["envios"]},
            "devoluciones": {"%s|%s" % (x["doc"], x["art"]): x for x in a["devoluciones"]}}


def _ref(control, x):
    return {"tareas": x.get("id"), "traslados": x.get("doc"), "compras": x.get("doc"), "conteos": x.get("conteo"),
            "envios": x.get("envio"), "devoluciones": x.get("doc")}[control]


def _que_es(control, x):
    """Lo que es un pendiente, en pocas palabras, para «lo mas viejo»."""
    if control == "tareas":
        return x.get("que", "")
    if control == "traslados":
        return x.get("articulo") or x.get("productos") or ""
    if control == "compras":
        return x.get("proveedor", "")
    if control == "conteos":
        return x["mayor"][0] if x.get("mayor") else ""
    if control == "envios":
        return x.get("lista") or ""
    return x.get("articulo", "")


def resumen_acumulado(a):
    """[{id, nombre, n, atrasados, estado, viejo}] por control, en el orden de CONTROLES. Funcion pura."""
    out = []
    for c, nombre in CONTROLES:
        xs = a[c]
        viejo = max(xs, key=lambda x: x.get("dias") or 0) if xs else None
        out.append({"id": c, "nombre": nombre, "n": len(xs), "atrasados": sum(1 for x in xs if x.get("vencido")), "estado": estado(xs),
                    "viejo": (_ref(c, viejo), viejo.get("dias"), _que_es(c, viejo)) if viejo else None})
    return out


# ── La foto de cada dia ─────────────────────────────────────────────────────

def _hay_foto(cur):
    return cur.execute("SELECT OBJECT_ID('aud.pendiente_diario')").fetchone()[0] is not None


def guardar_foto(cur, fecha, a):
    """Guarda lo abierto del dia (una fila por pendiente). Rehace la del mismo dia si ya estaba. Devuelve cuantas filas."""
    cur.execute(ESQUEMA)
    cur.execute("DELETE FROM aud.pendiente_diario WHERE fecha = ?", fecha)
    filas = [(fecha, c, k[:150], x.get("desde"), 1 if x.get("vencido") else 0) for c, ks in claves(a).items() for k, x in ks.items()]
    for f in filas:
        cur.execute("INSERT INTO aud.pendiente_diario (fecha, control, clave, desde, vencido) VALUES (?, ?, ?, ?, ?)", *f)
    return len(filas)


def leer_foto(cur, fecha):
    out = {c: set() for c, _ in CONTROLES}
    for r in cur.execute("SELECT control, clave FROM aud.pendiente_diario WHERE fecha = ?", fecha).fetchall():
        out.setdefault(_s(r[0]), set()).add(r[1])
    return out


def foto_anterior(cur, fecha):
    """(fecha, {control: claves}) de la ultima foto antes de `fecha`; (None, None) si no hay."""
    if not _hay_foto(cur):
        return None, None
    f = cur.execute("SELECT MAX(fecha) FROM aud.pendiente_diario WHERE fecha < ?", fecha).fetchone()[0]
    return (f, leer_foto(cur, f)) if f else (None, None)


def movimiento(antes, ahora):
    """{control: (entraron, salieron)} entre dos fotos. Funcion pura."""
    return {c: (len(ahora.get(c, set()) - antes.get(c, set())), len(antes.get(c, set()) - ahora.get(c, set()))) for c, _ in CONTROLES}


def movimiento_semana(base, durante, ahora):
    """
    {control: {al_empezar, entraron, salieron, quedan}}. `base` es la foto con que
    empezo la semana; `durante`, todo lo que se vio en las fotos de la semana;
    `ahora`, lo abierto al cierre. Lo que entro y salio dentro de la semana
    cuenta en las dos columnas: al_empezar + entraron - salieron = quedan. Funcion pura.
    """
    out = {}
    for c, _ in CONTROLES:
        b, s, a = base.get(c, set()), durante.get(c, set()), ahora.get(c, set())
        out[c] = {"al_empezar": len(b), "entraron": len((s | a) - b), "salieron": len((b | s) - a), "quedan": len(a)}
    return out


def fotos_de_la_semana(cur, lunes, viernes):
    """(fecha base, foto base, lo visto durante la semana, la base es de dentro de la semana); None si no hay fotos."""
    if not _hay_foto(cur):
        return None
    f0 = cur.execute("SELECT MAX(fecha) FROM aud.pendiente_diario WHERE fecha < ?", lunes).fetchone()[0]
    dentro = False
    if f0 is None:
        f0 = cur.execute("SELECT MIN(fecha) FROM aud.pendiente_diario WHERE fecha >= ? AND fecha <= ?", lunes, viernes).fetchone()[0]
        dentro = True
    if f0 is None:
        return None
    durante = {c: set() for c, _ in CONTROLES}
    for r in cur.execute("SELECT control, clave FROM aud.pendiente_diario WHERE fecha > ? AND fecha <= ?", f0, viernes).fetchall():
        durante.setdefault(_s(r[0]), set()).add(r[1])
    return f0, leer_foto(cur, f0), durante, dentro


# ── Lo del dia ──────────────────────────────────────────────────────────────

ETIQUETA_RECEPCION = {"CONCILIADO": "Conciliada con el ERP", "SIN CONFIRMAR EN WMS": "Logística no confirmó lo recibido",
                      "PENDIENTE DE COMPRAS": "Compras no ha tecleado la entrada", "EN WMS SIN ERP": "Sin entrada en el ERP",
                      "BRECHA": "No cuadra con la entrada del ERP", "RECIBIDO EN CERO": "Logística confirmó cero", None: "Por cruzar con el ERP"}
ETIQUETA_COMPRA = {"CONCILIADO": "Con recepción en el WMS", "SIN REGISTRO WMS": "Sin recepción en el WMS",
                   "CANCELADA CON ENTRADA ERP": "Su recepción se canceló en el WMS", "TRASPASO DE OPTIMAR": "Traspaso de Optimar",
                   "BRECHA": "No cuadra con lo recibido", None: "Por cruzar con el WMS"}
ESTADOS_RECEPCION = {"CONCILIADO", "SIN CONFIRMAR EN WMS", "PENDIENTE DE COMPRAS", "EN WMS SIN ERP", "BRECHA", "RECIBIDO EN CERO"}
COMPRA_MAL = {"BRECHA", "EN WMS SIN ERP", "CANCELADA CON ENTRADA ERP", "RECIBIDO EN CERO"}
COMPRA_BIEN = {"CONCILIADO", "TRASPASO DE OPTIMAR"}
ETIQUETA_TRASLADO = {"CUADRA": "Recibido", "CUADRA EN VARIAS ENTRADAS": "Recibido en varias entradas", "EN TRÁNSITO": "En tránsito",
                     "RECIBIDO TARDE": "Recibido tarde", "SIN RECIBIR": "Sin recibir"}
ETIQUETA_RUTA = {"EN RUTA": "En ruta, dentro del plazo", "ENVÍO CERRADO SIN REVERSO": "Cerrado sin reversar el tránsito",
                 "CUADRA": "Tránsito reversado", "RESIDUO DECIMAL": "Solo un residuo decimal", "ENVÍO ABIERTO": "Abierto con tránsito descontado"}
ETIQUETA_DEVOLUCION = {"CONCILIADA": "Reingresó", "PENDIENTE DE KARDEX": "Reingreso por confirmar con el kardex de mañana",
                       "SIN REINGRESO": "Sin reingreso", "REINGRESO DESCUADRADO": "Reingresó otra cantidad", "DEVUELTA DE MÁS": "Devuelto más de lo facturado",
                       "SIN FACTURA DE ORIGEN": "Sin factura de origen", "EN OTRA SUCURSAL": "Reingresó en otra sucursal", None: "Por revisar"}


def _peor_conc(estados):
    """El peor estado de la conciliacion de un documento (pareo.RECEP_ORDEN_ESTADO: menor es peor)."""
    xs = [e for e in estados if e]
    return min(xs, key=lambda e: PA.RECEP_ORDEN_ESTADO.get(e, 99)) if xs else None


def del_dia(cur, k):
    hoy, desde, nombre = k["hoy"], k["desde"], k["nombre"]
    d = {}

    # Conteos del WMS: los que se abrieron en el periodo, y los de antes que se cerraron en el (la version vigente sin
    # curso que reemplazo a una en curso: vigente_desde es la hora en que la carga vio el cambio).
    conteos = []
    for r in cur.execute("""
        SELECT k.conteo_id, k.almacen_id, MAX(ISNULL(k.tipo_origen, '')), MAX(k.estado), MAX(CAST(k.en_curso AS int)), COUNT(*),
               SUM(CASE WHEN k.contado = 1 THEN 1 ELSE 0 END), SUM(CASE WHEN k.contado = 1 AND ABS(ISNULL(k.diferencia, 0)) > 0.001 THEN 1 ELSE 0 END),
               MIN(CAST(k.momento AS date)), MAX(CAST(k.vigente_desde AS date))
        FROM mod.fct_conteo_wms k JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id AND a.en_alcance = 1
        WHERE k.es_vigente = 1 AND ISNULL(k.tipo_origen, '') <> 'Recepcion'
        GROUP BY k.conteo_id, k.almacen_id
        HAVING MIN(CAST(k.momento AS date)) BETWEEN ? AND ?
            OR (MAX(CAST(k.en_curso AS int)) = 0 AND MAX(CAST(k.vigente_desde AS date)) BETWEEN ? AND ?
                AND EXISTS (SELECT 1 FROM mod.fct_conteo_wms v WHERE v.conteo_id = k.conteo_id AND v.es_vigente = 0 AND v.en_curso = 1))""",
                         desde, hoy, desde, hoy).fetchall():
        est = _s(r[3])
        conteos.append({"id": _s(r[0]), "alm": r[1], "tipo": "Recuento" if _s(r[2]) == "Recuento" else "Conteo cíclico", "estado": est,
                        "abierto": bool(r[4]), "lineas": int(r[5]), "contadas": int(r[6] or 0), "con_dif": int(r[7] or 0), "abierto_el": r[8],
                        "de_antes": r[8] < desde, "incumplido": "no cumplimiento" in est.lower()})
    d["conteos"] = sorted(conteos, key=lambda x: (not x["abierto"], x["id"]))
    _productos_de_tareas(cur, d["conteos"], nombre, k["nivel"])

    # Recepciones del WMS y compras del ERP del periodo, con su conciliacion (R04, mod.der_recepcion_conc).
    recs = [{"id": _s(r[0]), "alm": r[1], "proveedor": _s(r[2]), "estado_wms": _s(r[3]), "lineas": int(r[4] or 0), "fecha": r[5]}
            for r in cur.execute("""SELECT conteo_id, almacen_id, proveedor, estado, lineas, fecha FROM mod.fct_recepcion_wms
                                    WHERE fecha BETWEEN ? AND ? AND estado NOT LIKE 'Cancel%%'""", desde, hoy).fetchall()]
    conc_rec, conc_erp = {}, {}
    if recs:
        marcas = ",".join("?" * len(recs))
        # De la recepcion, solo sus estados del lado del WMS: una compra del ERP que cita la tarea y no cuadra es de la compra.
        for r in cur.execute("SELECT conteo_wms, estado FROM mod.der_recepcion_conc WHERE conteo_wms IN (%s)" % marcas, *[x["id"] for x in recs]).fetchall():
            if _s(r[1]) in ESTADOS_RECEPCION:
                conc_rec.setdefault(_s(r[0]), []).append(_s(r[1]))
        dif = {_s(r[0]): int(r[1] or 0) for r in cur.execute("""
            SELECT conteo_id, SUM(CASE WHEN contado = 1 AND ABS(ISNULL(diferencia, 0)) > 0.001 THEN 1 ELSE 0 END)
            FROM mod.fct_conteo_wms WHERE es_vigente = 1 AND conteo_id IN (%s) GROUP BY conteo_id""" % marcas, *[x["id"] for x in recs]).fetchall()}
    else:
        dif = {}
    for r in cur.execute("""SELECT entrada_erp, estado FROM mod.der_recepcion_conc
                            WHERE entrada_erp IS NOT NULL AND fecha >= DATEADD(day, -10, ?)""", desde).fetchall():
        for doc in _s(r[0]).replace(";", ",").split(","):
            if doc.strip():
                conc_erp.setdefault(doc.strip(), []).append(_s(r[1]))
    for x in recs:
        x["conc"] = _peor_conc(conc_rec.get(x["id"], []))
        x["con_dif"] = dif.get(x["id"], 0)
        x["est"] = "ok" if x["conc"] in COMPRA_BIEN else ("mal" if x["conc"] in COMPRA_MAL else "pend")
    d["recepciones"] = sorted(recs, key=lambda x: x["id"])
    _productos_de_tareas(cur, d["recepciones"], nombre, k["nivel"])
    compras = []
    for r in cur.execute("""
        SELECT r.empresa, r.recepcion_id, MAX(r.sucursal_id), MAX(p.nombre), COUNT(*), MIN(r.fecha)
        FROM mod.fct_recepcion_erp r LEFT JOIN mod.dim_proveedor p ON p.proveedor_id = r.proveedor_id
        WHERE r.fecha BETWEEN ? AND ? GROUP BY r.empresa, r.recepcion_id""", desde, hoy).fetchall():
        conc = _peor_conc(conc_erp.get(_s(r[1]), []))
        if conc is None and "TRASPASO DE OPTIMAR" in conc_erp.get(_s(r[1]), []):
            conc = "TRASPASO DE OPTIMAR"
        compras.append({"empresa": _s(r[0]), "doc": _s(r[1]), "alm": r[2], "proveedor": _s(r[3]), "lineas": int(r[4]), "fecha": r[5], "conc": conc,
                        "est": "ok" if conc in COMPRA_BIEN else ("mal" if conc in COMPRA_MAL else "pend")})
    d["compras"] = sorted(compras, key=lambda x: x["doc"])
    _productos_de_compras(cur, d["compras"], nombre)

    # Traslados enviados o recibidos en el periodo (el pareo de R02 y R03, que la vuelta de las 18:10 acaba de rehacer).
    por_doc = {}
    for r in cur.execute("""
        SELECT empresa, documento, MAX(CAST(entre_empresas AS int)), origen, MAX(destino), MIN(fecha_envio), MAX(fecha_recepcion), estado_pareo, COUNT(*)
        FROM mod.der_traslado_par WHERE fecha_envio BETWEEN ? AND ? OR fecha_recepcion BETWEEN ? AND ?
        GROUP BY empresa, documento, origen, estado_pareo""", desde, hoy, desde, hoy).fetchall():
        t = por_doc.setdefault((_s(r[0]), _s(r[1]), r[3]), {"empresa": _s(r[0]), "doc": _s(r[1]), "entre": bool(r[2]), "origen": r[3],
                                                            "destino": r[4], "enviado": r[5], "estados": {}, "renglones": 0})
        t["destino"] = t["destino"] or r[4]
        t["enviado"] = min(x for x in (t["enviado"], r[5]) if x) if (t["enviado"] or r[5]) else None
        t["estados"][_s(r[7])] = t["estados"].get(_s(r[7]), 0) + int(r[8])
        t["renglones"] += int(r[8])
    for t in por_doc.values():
        sev = R.R03_SEVERIDAD if t["entre"] else R.R02_SEVERIDAD
        malos = [e for e in t["estados"] if sev.get(e) == "B"]
        t["est"] = "mal" if malos else ("pend" if "EN TRÁNSITO" in t["estados"] else "ok")
        t["obs"] = [e for e in t["estados"] if sev.get(e) == "A"]
    d["traslados"] = sorted(por_doc.values(), key=lambda t: ({"mal": 0, "pend": 1, "ok": 2}[t["est"]], t["doc"]))
    lineas = {}
    for r in cur.execute("""SELECT empresa, documento, origen, articulo_id, enviado FROM mod.der_traslado_par
                            WHERE fecha_envio BETWEEN ? AND ? OR fecha_recepcion BETWEEN ? AND ?""", desde, hoy, desde, hoy).fetchall():
        lineas.setdefault((_s(r[0]), _s(r[1]), r[2]), []).append((r[3], float(r[4] or 0)))
    for t in d["traslados"]:
        t["productos"] = lista_productos(lineas.get((t["empresa"], t["doc"], t["origen"]), []), nombre)

    # El packing list (envio de ruta): los creados en el periodo y los de antes que se cerraron en el.
    d["packing"] = packing_del_periodo(cur, k, desde, hoy)

    # Ajustes manuales del periodo (clases 17, 18 y 19), con si se justificaron.
    _, docs_de_conteo = D.faltantes(cur, hoy)
    productos = {(_s(r[0]), _s(r[1])): r[2] for r in cur.execute("""
        SELECT empresa, documento, COUNT(DISTINCT articulo_id) FROM mod.fct_movimiento
        WHERE clase_id IN (17, 18, 19) AND borrado_en_origen_ts IS NULL AND fecha_documento BETWEEN ? AND ? GROUP BY empresa, documento""",
                                                       desde, hoy).fetchall()}
    lin_aj = {}
    for r in cur.execute("""SELECT empresa, documento, articulo_id, SUM(cantidad_firmada) FROM mod.fct_movimiento
                            WHERE clase_id IN (17, 18, 19) AND borrado_en_origen_ts IS NULL AND fecha_documento BETWEEN ? AND ?
                            GROUP BY empresa, documento, articulo_id""", desde, hoy).fetchall():
        lin_aj.setdefault((_s(r[0]), _s(r[1])), []).append((r[2], float(r[3] or 0)))
    d["ajustes"] = [dict(a, productos=productos.get((a["empresa"], a["documento"]), 0), lista=lista_productos(lin_aj.get((a["empresa"], a["documento"]), []), nombre))
                    for a in D.ajustes(cur, desde, docs_de_conteo) if desde <= a["fecha"] <= hoy]

    # Devoluciones de venta del periodo y su reingreso (R07, mod.der_devolucion_ciclo).
    devs = [{"empresa": _s(r[0]), "doc": _s(r[1]), "alm": r[2], "factura": _s(r[3]), "productos": int(r[4]), "unidades": float(r[5] or 0)}
            for r in cur.execute("""SELECT empresa, documento_id, MAX(sucursal_id), MAX(doc_factura), COUNT(DISTINCT articulo_id), SUM(devuelta)
                                    FROM mod.fct_devolucion WHERE fecha BETWEEN ? AND ? AND ISNULL(estado, '') <> 'Anulada'
                                    GROUP BY empresa, documento_id""", desde, hoy).fetchall()]
    lin_dev = {}
    for r in cur.execute("""SELECT empresa, documento_id, articulo_id, SUM(devuelta) FROM mod.fct_devolucion
                            WHERE fecha BETWEEN ? AND ? AND ISNULL(estado, '') <> 'Anulada' GROUP BY empresa, documento_id, articulo_id""",
                         desde, hoy).fetchall():
        lin_dev.setdefault((_s(r[0]), _s(r[1])), []).append((r[2], float(r[3] or 0)))
    for x in devs:
        x["lista"] = lista_productos(lin_dev.get((x["empresa"], x["doc"]), []), nombre)
    estados_dev = {}
    if devs:
        for r in cur.execute("SELECT empresa, documento, estado FROM mod.der_devolucion_ciclo WHERE documento IN (%s)" % ",".join("?" * len(devs)),
                             *[x["doc"] for x in devs]).fetchall():
            estados_dev.setdefault((_s(r[0]), _s(r[1])), set()).add(_s(r[2]))
    for x in devs:
        es = estados_dev.get((x["empresa"], x["doc"]), set())
        malos = [e for e in es if R.R07_SEVERIDAD.get(e) == "B"]
        obs = [e for e in es if R.R07_SEVERIDAD.get(e) == "A"]
        x["estado"] = malos[0] if malos else ("PENDIENTE DE KARDEX" if "PENDIENTE DE KARDEX" in es else (obs[0] if obs else ("CONCILIADA" if es else None)))
        x["est"] = "mal" if malos else ("pend" if (not es or "PENDIENTE DE KARDEX" in es) else "ok")
    d["devoluciones"] = sorted(devs, key=lambda x: ({"mal": 0, "pend": 1, "ok": 2}[x["est"]], x["doc"]))
    return d


def packing_del_periodo(cur, k, desde, hasta):
    """
    Los packing list (el envio de ruta) del periodo: los que se crearon en el y
    los de antes que se cerraron en el (la version vigente «Completado» que
    reemplazo a una «Abierto»). De cada uno, sus pedidos y lineas, lo
    confirmado y lo facturado; de los cerrados, lo que no se monto (pedido mas
    que lo confirmado) con su pregunta para el dia siguiente y si su reserva
    (clase 26, mod.der_ruta) sigue puesta. Ademas, las sobreventas y los
    pedidos cargados dos veces de lo que se creo en el periodo. No escribe.
    """
    nombre, tol = k["nombre"], 0.0005
    envios = {}
    for r in cur.execute("""
        SELECT e.empresa, e.envio_id, MAX(e.estado), MAX(e.sucursal_id), MIN(e.fecha), COUNT(DISTINCT e.documento_id)
        FROM mod.fct_envio e WHERE e.es_vigente = 1
        GROUP BY e.empresa, e.envio_id
        HAVING MIN(e.fecha) BETWEEN ? AND ?
            OR (MAX(e.estado) = 'Completado' AND MAX(CAST(e.vigente_desde AS date)) BETWEEN ? AND ?
                AND EXISTS (SELECT 1 FROM mod.fct_envio v WHERE v.empresa = e.empresa AND v.envio_id = e.envio_id
                            AND v.es_vigente = 0 AND v.estado = 'Abierto'))""", desde, hasta, desde, hasta).fetchall():
        envios[(_s(r[0]), r[1])] = {"empresa": _s(r[0]), "envio": r[1], "cerrado": _s(r[2]) == "Completado", "alm": r[3], "fecha": r[4],
                                    "pedidos": int(r[5] or 0), "de_antes": r[4] < desde, "lineas": 0, "confirmadas": 0, "facturadas": 0,
                                    "sin_factura": 0, "no_montados": 0, "reservados": 0, "en_ruta": 0}
    ids = sorted({e["envio"] for e in envios.values()})
    ruta = {}
    for r in _por_lote(cur, "SELECT empresa, envio_id, articulo_id, estado FROM mod.der_ruta WHERE envio_id IN (%s)", ids):
        ruta[(_s(r[0]), r[1], _s(r[2]))] = _s(r[3])
    no_montados, sobreventas, duplicados = [], [], []
    for r in _por_lote(cur, """SELECT empresa, envio_id, pedido, articulo_id, almacen_id, pedida, cargada, facturada, lectura, existia, entradas, quedo,
                                      sobreventa, fecha FROM mod.fct_packing WHERE envio_id IN (%s)""", ids):
        e = envios.get((_s(r[0]), r[1]))
        if not e:
            continue
        pedida, cargada, facturada = float(r[5] or 0), float(r[6] or 0), float(r[7] or 0)
        e["lineas"] += 1
        e["confirmadas"] += 1 if cargada > tol else 0
        e["facturadas"] += 1 if facturada > tol else 0
        if e["cerrado"] and cargada > facturada + tol:
            e["sin_factura"] += 1
        if not e["de_antes"] and r[12]:
            sobreventas.append({"fecha": r[13], "envio": r[1], "articulo": nombre(r[3]), "alm": r[4], "salio": max(cargada, facturada),
                                "habia": float(r[9] or 0), "entro": float(r[10] or 0), "quedo": float(r[11] or 0)})
        if not e["de_antes"] and _s(r[8]) == "PEDIDO DUPLICADO":
            duplicados.append({"fecha": r[13], "envio": r[1], "pedido": _s(r[2]), "articulo": nombre(r[3]), "alm": r[4], "cargada": cargada})
        if e["cerrado"] and pedida > cargada + tol:
            disponible = float(r[9] or 0) + float(r[10] or 0)
            reserva = ruta.get((e["empresa"], e["envio"], _s(r[3])))
            e["no_montados"] += 1
            no_montados.append({"envio": e["envio"], "alm": r[4], "pedido": _s(r[2]), "art": _s(r[3]), "nombre": nombre(r[3]), "pedida": pedida,
                                "cargada": cargada, "falto": pedida - cargada, "disponible": disponible,
                                "reservado": reserva in RESERVA_PUESTA, "pregunta": pregunta(disponible, pedida - cargada)})
    for (emp, env, _), est in ruta.items():
        e = envios.get((emp, env))
        if e and est in RESERVA_PUESTA:
            e["reservados"] += 1
        elif e and est == "EN RUTA":
            e["en_ruta"] += 1
    for e in envios.values():
        if not e["cerrado"]:
            puesta = e["en_ruta"] + e["reservados"]
            e["como"] = "Abierto · " + ("sin confirmar" if not e["confirmadas"] else "confirmado en parte") + \
                (" · reserva %s" % N._plural(puesta, "producto", "productos") if puesta else "")
            e["est"] = "mal" if e["reservados"] else "pend"
        else:
            partes = ["Cerrado y facturado" if e["facturadas"] else "Cerrado sin facturar nada"]
            if e["sin_factura"]:
                partes.append("%s sin factura" % N._plural(e["sin_factura"], "línea confirmada", "líneas confirmadas"))
            if e["no_montados"]:
                partes.append(N._plural(e["no_montados"], "producto no se montó", "productos no se montaron"))
            if e["reservados"]:
                partes.append("%s con la reserva puesta" % N._plural(e["reservados"], "producto", "productos"))
            e["como"] = " · ".join(partes)
            e["est"] = "mal" if e["sin_factura"] or e["reservados"] else ("pend" if e["no_montados"] else "ok")
    lista = sorted(envios.values(), key=lambda e: ({"mal": 0, "pend": 1, "ok": 2}[e["est"]], e["envio"]))
    creados = [e for e in lista if not e["de_antes"]]
    return {"envios": lista, "creados": len(creados), "cerrados": sum(1 for e in creados if e["cerrado"]),
            "abiertos": sum(1 for e in creados if not e["cerrado"]), "de_antes": sum(1 for e in lista if e["de_antes"]),
            "no_montados": sorted(no_montados, key=lambda x: (not x["reservado"], x["envio"], x["pedido"])),
            "reservados": sum(e["reservados"] for e in lista), "sobreventas": sobreventas, "duplicados": duplicados}


def estado_packing(pk):
    """Revisar si hay sobreventa, pedido cargado dos veces, linea confirmada sin factura o reserva sin liberar; en curso si hay
    packing list abiertos o productos que no se montaron (sus preguntas son para el dia siguiente). Funcion pura."""
    if pk["sobreventas"] or pk["duplicados"] or any(e["est"] == "mal" for e in pk["envios"]):
        return "mal"
    return "pend" if any(e["est"] == "pend" for e in pk["envios"]) else "ok"


def estados_dia(d):
    """[(control, cuantos, estado)] de lo del dia, en el orden de la pagina. Funcion pura."""
    conteos = d["conteos"]
    niveles = [f["nivel"] for x in conteos for f in x.get("difs") or []]
    e_conteos = ("mal" if any(x["incumplido"] for x in conteos) or "CRÍTICO" in niveles
                 else "pend" if any(x["abierto"] for x in conteos) or "MEDIO" in niveles else "ok")
    rc = d["recepciones"] + d["compras"]
    pk = d["packing"]
    aj = d["ajustes"]
    e_ajustes = "mal" if any(a["sin_justificar"] > 0 for a in aj) else ("pend" if any(a["justificado"] is False and not a["de_conteo"] for a in aj) else "ok")
    return [("Conteos del WMS", len(conteos), e_conteos),
            ("Recepciones y compras", len(rc), peor(x["est"] for x in rc)),
            ("Traslados", len(d["traslados"]), peor(x["est"] for x in d["traslados"])),
            ("Packing list", pk["creados"], estado_packing(pk)),
            ("Ajustes manuales", len(aj), e_ajustes),
            ("Devoluciones", len(d["devoluciones"]), peor(x["est"] for x in d["devoluciones"]))]


# ── Los datos de cada reporte ───────────────────────────────────────────────

def datos(cur, ahora):
    """El reporte del dia: lo del dia, lo acumulado y lo que entro y salio desde la foto anterior. No escribe."""
    k = contexto(cur, ahora)
    s = {"hoy": k["hoy"], "desde": k["desde"], "ahora": ahora, "pz": k["pz"]}
    s["dia"] = del_dia(cur, k)
    s["acum"] = acumulado(cur, k)
    s["estados_dia"] = estados_dia(s["dia"])
    s["resumen"] = resumen_acumulado(s["acum"])
    f, antes = foto_anterior(cur, k["hoy"])
    s["foto_anterior"] = f
    s["mov"] = movimiento(antes, {c: set(v) for c, v in claves(s["acum"]).items()}) if antes is not None else None
    s["ops"] = P.operacion_del_dia(cur, k["hoy"])
    s["umbrales"] = k["umbrales"]
    s["erp_ts"], s["wms_ts"] = P.edades(cur)
    return s


def datos_semana(cur, ahora, lunes):
    """El reporte de la semana: lo que queda abierto, su movimiento y el packing y los ajustes de la semana. No escribe."""
    k = contexto(cur, ahora)
    viernes = lunes + dt.timedelta(days=4)
    s = {"hoy": k["hoy"], "ahora": ahora, "pz": k["pz"], "lunes": lunes, "viernes": viernes}
    s["acum"] = acumulado(cur, k)
    s["resumen"] = resumen_acumulado(s["acum"])
    fotos = fotos_de_la_semana(cur, lunes, viernes)
    if fotos:
        f0, base, durante, dentro = fotos
        s["mov"] = movimiento_semana(base, durante, {c: set(v) for c, v in claves(s["acum"]).items()})
        s["mov_desde"], s["mov_dentro"] = f0, dentro
    else:
        s["mov"], s["mov_desde"], s["mov_dentro"] = None, None, False
    fin = min(viernes, k["hoy"])
    s["packing"] = packing_del_periodo(cur, k, lunes, fin)
    _, docs_de_conteo = D.faltantes(cur, k["hoy"])
    s["ajustes"] = [a for a in D.ajustes(cur, lunes, docs_de_conteo) if lunes <= a["fecha"] <= viernes and a["justificado"] is False and not a["de_conteo"]]
    s["ops"] = None
    s["umbrales"] = k["umbrales"]
    s["erp_ts"], s["wms_ts"] = P.edades(cur)
    return s


# ── Como se escribe ─────────────────────────────────────────────────────────

CSS = """
/* Una sola columna que no crece con su contenido: sin esto, una tabla con renglones largos
   empuja la pagina mas alla del ancho carta y el PDF corta la columna de los dias. */
.pagina { grid-template-columns: minmax(0, 1fr); }
.pagina + .pagina { break-before: page; }
.tablero { display: grid; grid-template-columns: repeat(var(--cols, 4), minmax(0, 1fr)); border: .8pt solid var(--linea); border-radius: 2mm; }
.tablero .t { padding: 2mm 2.6mm; border-left: .8pt solid var(--linea); }
.tablero .t:first-child { border-left: 0; }
.tablero .rot { font-family: var(--f-titulo); font-size: 6.8pt; letter-spacing: .05em; text-transform: uppercase; color: var(--suave); min-height: 5.4mm; }
.tablero .fila { display: flex; align-items: baseline; justify-content: space-between; gap: 1.6mm; margin-top: .6mm; flex-wrap: wrap; }
.tablero .n { font-family: var(--f-titulo); font-weight: 600; font-size: 14pt; line-height: 1.1; }
.tablero .ok .n { color: var(--verde); } .tablero .mal .n { color: var(--rojo); } .tablero .pend .n { color: var(--ambar); }
.dia-op { display: flex; flex-wrap: wrap; gap: 1mm 5mm; font-size: 8.2pt; color: var(--suave); }
.dia-op b { color: var(--tinta); font-family: var(--f-titulo); font-weight: 600; }
.control { break-inside: avoid; display: grid; gap: 1.2mm; }
.control h3 { display: flex; align-items: center; gap: 2.4mm; font-family: var(--f-titulo); font-weight: 600; font-size: 10.4pt; margin: 0; }
.control h3 span.que { font-family: var(--f-texto); font-weight: 400; font-size: 8.4pt; color: var(--suave); }
.estado { font-family: var(--f-titulo); font-size: 6.6pt; font-weight: 600; letter-spacing: .07em; text-transform: uppercase;
  padding: .3mm 1.5mm; border-radius: 1mm; white-space: nowrap; }
.estado.ok { background: var(--verde-fondo); color: var(--verde); }
.estado.pend { background: var(--ambar-fondo); color: var(--ambar); }
.estado.mal { background: var(--rojo-fondo); color: var(--rojo); }
.control p.bien { margin: 0; color: var(--suave); font-size: 8.4pt; }
table.lista td, table.lista th { padding: .75mm 1.4mm; font-size: 8pt; }
table.lista th { font-size: 6.8pt; }
table.lista td.d { text-align: right; font-family: var(--f-titulo); font-variant-numeric: tabular-nums; white-space: nowrap; }
table.lista td.d.viejo { color: var(--rojo); font-weight: 600; }
/* La columna de texto se lleva el espacio que sobra y corta con «…»; las demas no se parten. */
table.lista td.t { max-width: 0; width: 34%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
table.lista td.id { white-space: nowrap; font-family: var(--f-titulo); }
/* Debajo de lo que es, sus productos: en gris, en un renglon que corta con «…». */
table.lista td.t small, table.resumen td.t small { display: block; font-size: 7.1pt; color: var(--suave); overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; font-weight: 400; }
table.resumen td.t { max-width: 0; width: 44%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
table.lista td.mal { color: var(--rojo); font-weight: 600; }
table.lista td.pend { color: var(--ambar); }
table.lista td.id small { display: block; font-family: var(--f-texto); font-size: 7pt; color: var(--suave); white-space: nowrap; }
table.lista tr.bajo td { color: var(--suave); }
table.lista td.pregunta { font-size: 7.6pt; width: 34%; }
.nivel { font-family: var(--f-titulo); font-size: 6.4pt; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; padding: .2mm 1.3mm;
  border-radius: 1mm; white-space: nowrap; }
.nivel.mal { background: var(--rojo-fondo); color: var(--rojo); }
.nivel.pend { background: var(--ambar-fondo); color: var(--ambar); }
.nivel.bajo { background: var(--panel); color: var(--suave); }
.control h4 { font-family: var(--f-titulo); font-weight: 600; font-size: 8.8pt; margin: 1.2mm 0 0; }
.mas { font-size: 7.6pt; color: var(--suave); margin: 0; }
.dos-col { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 4mm 6mm; align-items: start; }
.dos-col table.lista td.t { width: 45%; }
.acum { break-inside: avoid; border: .8pt solid var(--linea); border-radius: 2mm; padding: 2.4mm 3mm; display: grid; gap: 1.4mm; background: #fff; }
.acum h2 { margin: 0; }
table.resumen td, table.resumen th { padding: .7mm 1.4mm; font-size: 8pt; }
table.resumen td.d, table.resumen th.d { text-align: right; font-family: var(--f-titulo); font-variant-numeric: tabular-nums; white-space: nowrap; }
table.resumen td.mal { color: var(--rojo); font-weight: 600; }
footer span:first-child { white-space: normal; }
"""


def _e(x):
    return html.escape("" if x is None else str(x))


def _dias(x):
    n = x.get("dias")
    if n is None:
        return '<td class="d">—</td>'
    return '<td class="d%s">%s</td>' % (" viejo" if x.get("vencido") else "", "hoy" if n == 0 else "%d d" % n)


def _fecha(d):
    return d.strftime("%d/%m") if d else "—"


def _seccion(titulo, que, est, filas, columnas, bien, mas=0, nota="", ficha=None):
    """Una seccion: titulo, su estado y su lista; o la frase de que esta todo bien."""
    cab = '<h3><span class="estado %s">%s</span>%s <span class="que">%s</span></h3>' % (est, _e(ficha or FICHA[est]), _e(titulo), _e(que))
    pie = ('<p class="mas">… y %s más.</p>' % N._n(mas)) if mas else ""
    pie += ('<p class="mas">%s</p>' % _e(nota)) if nota else ""
    if not filas:
        return '<section class="control">%s<p class="bien">%s</p>%s</section>' % (cab, _e(bien), pie)
    thead = "".join('<th%s>%s</th>' % (' style="text-align:right"' if c.endswith("·d") else "", _e(c.replace("·d", ""))) for c in columnas)
    return ('<section class="control">%s<table class="lista"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>%s</section>'
            % (cab, thead, "".join(filas), pie))


def _celda_estado(est, texto):
    return '<td class="%s">%s</td>' % ("" if est == "ok" else est, _e(texto))


def _nivel(n):
    return '<span class="nivel %s">%s</span>' % (NIVEL_CLASE.get(n, "bajo"), _e("Bajo · no relevante" if n == "BAJO" else (n or "—").capitalize()))


def _filas_conteos(conteos, desde, hoy, cuando, tope=24):
    """Una fila por producto con diferencia (sistema, contado, diferencia y nivel); una por tarea sin diferencias."""
    filas, sobran = [], 0
    for x in conteos:
        cab = "%s · %s" % (x["tipo"], x["estado"] or "—") + (" · abierto el %s, cerrado %s" % (_fecha(x["abierto_el"]), cuando) if x["de_antes"]
                                                              else " · abierto %s" % ("hoy" if desde == hoy else "el %s" % _fecha(x["abierto_el"])))
        celda = '<td class="id">%s<small>%s</small></td>' % (_e(x["id"]), _e(cab))
        difs = x.get("difs") or []
        if not difs:
            texto = ("%s de %s contadas, sin diferencias" % (N._n(x["contadas"]), N._n(x["lineas"])) if x["contadas"]
                     else "%s, nada contado todavía" % N._plural(x["lineas"], "línea", "líneas"))
            filas.append('<tr>%s<td>%s</td><td class="t">%s</td><td class="d"></td><td class="d"></td><td class="d"></td><td></td></tr>' % (
                celda, _e(x["alm"]), _dos(texto, x.get("productos"))))
            continue
        for i, f in enumerate(difs):
            if len(filas) >= tope:
                sobran += 1
                continue
            filas.append('<tr class="%s">%s<td>%s</td><td class="t">%s</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s</td><td>%s</td></tr>' % (
                "bajo" if f["nivel"] == "BAJO" else "", celda if i == 0 else '<td class="id"></td>', _e(x["alm"]) if i == 0 else "", _e(f["nombre"]),
                P._q(f["teorico"]), P._q(f["fisico"]), P._q(f["dif"]), _nivel(f["nivel"])))
    return filas, sobran


def seccion_packing(pk, est, cuando, tope, titulo="Packing list", que=None, solo_novedades=False, tope_no_montados=None):
    """
    El packing list (envio de ruta): cuantos, como quedo cada uno, lo que no se
    monto con su pregunta, y las sobreventas. Con solo_novedades (la semana),
    la tabla trae solo los que tienen algo; los que cerraron bien van en una cuenta.
    """
    tope_no_montados = tope_no_montados or tope * 2
    resumen = []
    if pk["creados"]:
        resumen.append("Se crearon %s: %s cerrados y facturados y %s abiertos." % (
            N._plural(pk["creados"], "packing list", "packing list"), N._n(pk["cerrados"]), N._n(pk["abiertos"])))
    if pk["de_antes"]:
        resumen.append("Se cerraron %s de días anteriores." % N._plural(pk["de_antes"], "packing list", "packing list"))
    if pk["no_montados"]:
        resumen.append("%s; sus preguntas son para el día siguiente." % N._plural(len(pk["no_montados"]), "producto no se montó", "productos no se montaron"))
    if pk["reservados"]:
        resumen.append("%s siguen con la reserva puesta." % N._plural(pk["reservados"], "producto", "productos"))
    ficha = {"mal": "Revisar", "pend": "Preguntas" if pk["no_montados"] else "En curso", "ok": "Al día"}[est]
    cab = '<h3><span class="estado %s">%s</span>%s <span class="que">%s</span></h3>' % (
        est, _e(ficha), _e(titulo), _e(que or "el envío de ruta: los creados %s y los de antes que se cerraron %s" % (cuando, cuando)))
    if not pk["envios"]:
        return '<section class="control">%s<p class="bien">No se crearon ni se cerraron packing list %s.</p></section>' % (cab, _e(cuando))
    partes = ['<p class="bien">%s</p>' % _e(" ".join(resumen))]
    lista = [e for e in pk["envios"] if e["est"] != "ok"] if solo_novedades else pk["envios"]
    filas = ['<tr><td class="id">%s<small>%s</small></td><td>%s</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s de %s</td>%s</tr>' % (
        _e(e["envio"]), _e("creado el %s" % _fecha(e["fecha"]) if e["de_antes"] else ""), _e(e["alm"]), N._n(e["pedidos"]), N._n(e["lineas"]),
        N._n(e["confirmadas"]), N._n(e["lineas"]), _celda_estado(e["est"], e["como"])) for e in lista[:tope]]
    if filas:
        partes.append('<table class="lista"><thead><tr><th>Packing list</th><th>Alm.</th><th style="text-align:right">Pedidos</th>'
                      '<th style="text-align:right">Líneas</th><th style="text-align:right">Confirmadas</th><th>Cómo quedó</th></tr></thead><tbody>%s</tbody></table>'
                      % "".join(filas))
    sin_novedad = len(pk["envios"]) - len(lista)
    if len(lista) > tope or sin_novedad:
        partes.append('<p class="mas">%s</p>' % _e(" ".join(t for t in (
            "… y %s más." % N._n(len(lista) - tope) if len(lista) > tope else "",
            "%s cerraron y se facturaron sin novedad." % N._plural(sin_novedad, "packing list", "packing list") if sin_novedad else "") if t)))
    if pk["no_montados"]:
        filas = ['<tr><td class="id">%s<small>pedido %s</small></td><td class="t">%s</td><td class="d">%s</td><td class="d">%s</td>%s<td class="pregunta">%s</td></tr>' % (
            _e(x["envio"]), _e(x["pedido"]), _dos(x["nombre"], "pidieron %s · se montaron %s" % (P._q(x["pedida"]), P._q(x["cargada"]))),
            P._q(x["falto"]), P._q(x["disponible"]), _celda_estado("mal" if x["reservado"] else "ok", "Sigue reservado" if x["reservado"] else "Liberada"),
            _e(x["pregunta"])) for x in pk["no_montados"][:tope_no_montados]]
        partes.append('<h4>Lo que no se montó: preguntas para el día siguiente</h4><table class="lista"><thead><tr><th>Packing list</th><th>Producto</th>'
                      '<th style="text-align:right">Faltó</th><th style="text-align:right">Había</th><th>Reserva</th><th>Pregunta</th></tr></thead>'
                      '<tbody>%s</tbody></table>' % "".join(filas))
        if len(pk["no_montados"]) > tope_no_montados:
            partes.append('<p class="mas">… y %s más.</p>' % N._n(len(pk["no_montados"]) - tope_no_montados))
        partes.append('<p class="mas">«Había»: la existencia del sistema al empezar el día, con las entradas del día (101 y 102 juntos). '
                      'Si no había, se valida en físico; si había y no se montó, ¿no cupo en el camión o no estaba en físico?</p>')
    if pk["sobreventas"] or pk["duplicados"]:
        filas = ['<tr><td class="id">%s</td><td class="t">%s</td><td>%s</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s</td><td class="d viejo">%s</td></tr>' % (
            _e(x["envio"]), _e(x["articulo"]), _e(x["alm"]), P._q(x["habia"]), P._q(x["entro"]), P._q(x["salio"]), P._q(x["quedo"]))
            for x in pk["sobreventas"][:tope]]
        filas += ['<tr><td class="id">%s</td><td class="t">%s</td><td>%s</td><td colspan="4" class="mal">Pedido %s cargado dos veces: %s</td></tr>' % (
            _e(x["envio"]), _e(x["articulo"]), _e(x["alm"]), _e(x["pedido"]), P._q(x["cargada"])) for x in pk["duplicados"][:tope]]
        partes.append('<h4>Sobreventas y pedidos cargados dos veces</h4><table class="lista"><thead><tr><th>Packing list</th><th>Producto</th><th>Alm.</th>'
                      '<th style="text-align:right">Había</th><th style="text-align:right">Entró</th><th style="text-align:right">Salió</th>'
                      '<th style="text-align:right">Quedó</th></tr></thead><tbody>%s</tbody></table>' % "".join(filas))
    else:
        partes.append('<p class="mas">Sin sobreventas ni pedidos cargados dos veces.</p>')
    return '<section class="control">%s%s</section>' % (cab, "".join(partes))


def secciones_dia(s):
    """Las siete secciones de lo del dia."""
    d, hoy, desde = s["dia"], s["hoy"], s["desde"]
    est = {c: e for c, _, e in s["estados_dia"]}
    cuando = "hoy" if desde == hoy else "del %s al %s" % (_fecha(desde), _fecha(hoy))
    out = []

    filas, sobran = _filas_conteos(d["conteos"], desde, hoy, cuando)
    difs = [f for x in d["conteos"] for f in x.get("difs") or []]
    cuenta = {n: sum(1 for f in difs if f["nivel"] == n) for n in NIVEL_ORDEN}
    nota = ""
    if difs:
        nota = ("%s: %s, %s y %s; las bajas no son relevantes. Lo relevante se ajusta en el ERP en %d días hábiles."
                % (N._plural(len(difs), "diferencia", "diferencias"), N._plural(cuenta["CRÍTICO"], "crítica", "críticas"),
                   N._plural(cuenta["MEDIO"], "media", "medias"), N._plural(cuenta["BAJO"], "baja", "bajas"), s["pz"]["reflejo"]))
    out.append(_seccion("Conteos del WMS", "los que se abrieron o se cerraron %s, con la diferencia de cada producto" % cuando, est["Conteos del WMS"],
                        filas, ["Tarea", "Alm.", "Producto", "Sistema·d", "Contado·d", "Diferencia·d", "Nivel"],
                        "No se abrieron ni se cerraron conteos %s." % cuando, sobran, nota, FICHA_DIA[est["Conteos del WMS"]]))

    filas = []
    for x in d["recepciones"]:
        bajas = len(x.get("difs") or []) - x.get("relevantes", 0)
        detalle = N._plural(x["lineas"], "línea", "líneas") + (" · %d con diferencia" % x["relevantes"] if x.get("relevantes") else "") + \
            (" · %s no relevante%s" % (N._plural(bajas, "diferencia", "diferencias"), "" if bajas == 1 else "s") if bajas else "")
        filas.append('<tr><td class="id">%s</td><td>%s</td><td class="t">%s</td>%s</tr>' % (
            _e(x["id"]), _e(x["alm"]), _dos("Recepción del WMS · %s · %s" % (x["proveedor"][:28].strip() or "sin proveedor", detalle), x.get("productos")),
            _celda_estado(x["est"], ETIQUETA_RECEPCION.get(x["conc"], x["conc"]))))
    for x in d["compras"]:
        filas.append('<tr><td class="id">%s</td><td>%s</td><td class="t">%s</td>%s</tr>' % (
            _e(x["doc"]), _e(x["alm"]), _dos("Compra del ERP · %s · %s" % (x["proveedor"][:28].strip() or "sin proveedor",
                                                                             N._plural(x["lineas"], "línea", "líneas")), x.get("productos")),
            _celda_estado(x["est"], ETIQUETA_COMPRA.get(x["conc"], x["conc"]))))
    rc = d["recepciones"] + d["compras"]
    e_rc = est["Recepciones y compras"]
    nota = ("Las compras de hoy se cruzan con el WMS en la vuelta siguiente; tienen %d días para tener su recepción." % s["pz"]["registrar"]
            if any(x["conc"] is None for x in d["compras"]) else "")
    out.append(_seccion("Recepciones y compras", "las recepciones del WMS y las compras del ERP de %s" % cuando, e_rc, filas[:TOPE * 2],
                        ["Documento", "Alm.", "Qué es y sus productos", "Cómo quedó"], "No hubo recepciones ni compras %s." % cuando,
                        max(0, len(rc) - TOPE * 2), nota, FICHA_DIA[e_rc]))

    filas = []
    for t in d["traslados"][:TOPE]:
        etiquetas = [ETIQUETA_TRASLADO.get(e, e.capitalize()) + (" (%d)" % n if len(t["estados"]) > 1 else "") for e, n in t["estados"].items()]
        if t["enviado"] and t["enviado"] < desde:
            etiquetas.append("enviado el %s" % _fecha(t["enviado"]))
        filas.append('<tr><td class="id">%s</td><td>%s</td><td>%s</td><td class="t">%s</td>%s</tr>' % (
            _e(t["doc"]), "Entre empresas" if t["entre"] else "Entre almacenes",
            _e("%s → %s" % (t["origen"], t["destino"]) if t["destino"] else "sale de %s" % t["origen"]),
            _dos(N._plural(t["renglones"], "producto", "productos"), t.get("productos")), _celda_estado(t["est"], " · ".join(etiquetas))))
    e_t = est["Traslados"]
    out.append(_seccion("Traslados", "los enviados o recibidos %s" % cuando, e_t, filas, ["Documento", "Tipo", "Ruta", "Productos", "Cómo quedó"],
                        "No hubo traslados %s." % cuando, max(0, len(d["traslados"]) - TOPE),
                        "Todo lo enviado %s se recibió." % cuando if d["traslados"] and e_t == "ok" else "", FICHA_DIA[e_t]))

    out.append(seccion_packing(d["packing"], est["Packing list"], cuando, TOPE))

    filas = []
    for x in d["ajustes"][:TOPE]:
        if x["de_conteo"]:
            porque, e = "Cierra un conteo", "ok"
        elif x["justificado"]:
            porque, e = "Justificado: «%s»" % x["texto"][:40], "ok"
        elif x["justificado"] is False:
            porque, e = "Sin justificar" + (": «%s»" % x["texto"][:34] if x["texto"] else ""), "mal" if x["sin_justificar"] > 0 else "pend"
        else:
            porque, e = x["texto"][:44] or "—", "ok"
        filas.append('<tr><td class="id">%s</td><td>%s</td><td>%s</td><td class="d">%s</td><td class="t%s">%s</td></tr>' % (
            _e(x["documento"]), _e(x["alm"]), _e(CLASE.get(x["clase"], x["clase"])), N._n(x["productos"]), "" if e == "ok" else " " + e,
            _dos(porque, x.get("lista"))))
    e_a = est["Ajustes manuales"]
    aj = _seccion("Ajustes manuales", "y si se justificaron", e_a, filas, ["Documento", "Alm.", "Clase", "Productos·d", "Observación"],
                  "No hubo ajustes manuales %s." % cuando, max(0, len(d["ajustes"]) - TOPE), "", FICHA_DIA[e_a])

    filas = ['<tr><td class="id">%s</td><td>%s</td><td class="t">%s</td>%s</tr>' % (
        _e(x["doc"]), _e(x["alm"]), _dos("%s · %s unidades" % (N._plural(x["productos"], "producto", "productos"), P._q(x["unidades"])), x.get("lista")),
        _celda_estado(x["est"], ETIQUETA_DEVOLUCION.get(x["estado"], x["estado"]))) for x in d["devoluciones"][:TOPE]]
    e_d = est["Devoluciones"]
    de = _seccion("Devoluciones", "las de %s y su reingreso" % cuando, e_d, filas, ["Devolución", "Alm.", "Productos", "Cómo quedó"],
                  "No hubo devoluciones %s." % cuando, max(0, len(d["devoluciones"]) - TOPE),
                  "Todas reingresaron." if d["devoluciones"] and e_d == "ok" else "", FICHA_DIA[e_d])
    out.append('<div class="dos-col">%s%s</div>' % (aj, de))
    return out


def secciones_acumulado(a, pz, tope):
    """Las seis secciones de lo que sigue abierto, con su lista."""
    est = {r["nombre"]: r["estado"] for r in resumen_acumulado(a)}
    out = []

    t = a["tareas"]
    filas = ['<tr><td class="id">%s</td><td>%s</td><td>%s</td><td class="t">%s</td><td>%s</td>%s</tr>' % (
        _e(x["id"]), _e(x["alm"]), _e(x["que"]), _dos(x["detalle"], x.get("productos")), _fecha(x["desde"]), _dias(x)) for x in t[:tope]]
    nota = ("De antes del arranque del cierre siguen %s sin la confirmación de Logística." % N._plural(a["recepciones_heredadas"], "recepción", "recepciones")
            if a["recepciones_heredadas"] else "")
    out.append(_seccion("Tareas del WMS abiertas", "conteos, recuentos y recepciones sin cerrar", est["Tareas del WMS"], filas,
                        ["Tarea", "Alm.", "Qué", "Detalle", "Desde", "Días·d"], "Ninguna tarea abierta en el WMS.", max(0, len(t) - tope), nota))

    t = a["traslados"]
    filas = []
    for x in t[:tope]:
        que = (x["articulo"][:34] if x["articulo"] else N._plural(x["renglones"], "producto", "productos"))
        que += " · faltan %s" % P._q(x["pendiente"]) + ("" if x["sin_recibir"] else " · en tránsito")
        filas.append('<tr><td class="id">%s%s</td><td>%s</td><td>%s</td><td class="t">%s</td><td>%s</td>%s</tr>' % (
            _e(x["doc"]), " †" if x["revisado"] else "", "Entre empresas" if x["entre"] else "Entre almacenes",
            _e("%s → %s" % (x["origen"], x["destino"]) if x["destino"] else "sale de %s" % x["origen"]),
            _dos(que, x.get("productos") if x["renglones"] > 1 else ""), _fecha(x["desde"]), _dias(x)))
    viejos = sorted({x["revisado"] for x in t if x["revisado"]})
    nota = ("† Estado a la última revisión (%s): quedan fuera de las cinco semanas que las reglas repasan cada día; conviene confirmarlos a mano."
            % ", ".join(_fecha(f) for f in viejos)) if viejos else ""
    out.append(_seccion("Traslados sin cerrar", "enviados y sin recibir · plazo %d día" % pz["traslado"], est["Traslados"], filas,
                        ["Documento", "Tipo", "Ruta", "Qué falta", "Enviado", "Días·d"], "Todo lo que se envió se recibió.", max(0, len(t) - tope), nota))

    c = a["compras"]
    filas = ['<tr><td class="id">%s</td><td>%s</td><td class="t">%s</td><td>%s</td><td class="d">%s</td><td>%s</td>%s</tr>' % (
        _e(x["doc"]), _e(x["alm"]), _dos(x["proveedor"][:34], x.get("productos")), "Recepción cancelada en el WMS" if x["cancelada"] else "Sin recepción en el WMS",
        N._n(x["lineas"]), _fecha(x["desde"]), _dias(x)) for x in c[:tope]]
    notas = ["%s esperan la decisión «%s» (%s)." % (N._plural(n, "entrada", "entradas"), nombre, N._plural(lin, "línea", "líneas"))
             for nombre, (n, lin) in a["compras_espera"]]
    if a["compras_heredadas"]:
        notas.append("De antes del arranque del cierre siguen %s sin recepción; tienen plazo propio." % N._plural(a["compras_heredadas"], "entrada", "entradas"))
    out.append(_seccion("Compras sin registrar en el WMS", "entradas del ERP sin recepción · plazo %d días" % pz["registrar"], est["Compras sin registrar"],
                        filas, ["Entrada", "Alm.", "Proveedor y productos", "Qué pasa", "Líneas·d", "Fecha", "Días·d"],
                        "Todas las compras del ERP tienen su recepción en el WMS.", max(0, len(c) - tope), " ".join(notas)))

    k = a["conteos"]
    filas, sobran = [], 0
    for x in k + a.get("conteos_bajos", []):
        for i, f in enumerate(x["difs"]):
            if len(filas) >= tope * 2:
                sobran += 1
                continue
            filas.append('<tr class="%s"><td class="id">%s</td><td>%s</td><td class="t">%s</td><td class="d">%s</td><td>%s</td><td>%s</td>%s</tr>' % (
                "bajo" if f["nivel"] == "BAJO" else "", _e(x["conteo"]) if i == 0 else "", _e(x["alm"]) if i == 0 else "", _e(f["nombre"]),
                P._q(f["dif"]), _nivel(f["nivel"]), _fecha(x["desde"]) if i == 0 else "", _dias(x) if i == 0 else "<td></td>"))
    notas = []
    if a.get("conteos_bajos"):
        notas.append("%s solo tienen diferencias de nivel bajo: se muestran, pero no son relevantes y no cuentan."
                     % N._plural(len(a["conteos_bajos"]), "conteo", "conteos"))
    if a["conteos_heredados"]:
        notas.append("De antes del arranque del cierre siguen %s relevantes sin ajustar; tienen plazo propio."
                     % N._plural(a["conteos_heredados"], "diferencia", "diferencias"))
    out.append(_seccion("Conteos por ajustar en el ERP", "plazo %d días · cada diferencia con su nivel" % pz["reflejo"], est["Conteos por ajustar"], filas,
                        ["Conteo", "Alm.", "Producto", "Diferencia·d", "Nivel", "Contado", "Días·d"],
                        "Todo lo que los conteos encontraron ya está ajustado en el ERP.", sobran, " ".join(notas)))

    v = a["envios"]
    filas = ['<tr><td class="id">%s</td><td>%s</td><td class="t">%s</td><td class="d">%s</td><td>%s</td>%s</tr>' % (
        _e(x["envio"]), _e(x["alm"]), _dos("Abierto, con la reserva puesta" if x["abierto"] else "Cerrado sin liberar la reserva", x.get("lista")),
        N._n(x["productos"]), _fecha(x["desde"]), _dias(x)) for x in v[:tope]]
    notas = []
    if a["en_ruta"]:
        notas.append("%s abiertos dentro de su plazo, con su reserva." % N._plural(a["en_ruta"], "packing list", "packing list"))
    if a["envios_viejos"]:
        notas.append("%s del ERP siguen «Abierto» desde hace más de 30 días sin reservar nada: conviene cerrarlos."
                     % N._plural(a["envios_viejos"], "packing list", "packing list"))
    out.append(_seccion("Packing list con reserva sin liberar", "la clase 26 que sigue descontando · plazo %d día" % pz["ruta"], est["Packing list con reserva"],
                        filas, ["Packing list", "Alm.", "Qué pasa", "Productos·d", "Desde", "Días·d"],
                        "Ningún packing list tiene la reserva puesta fuera de su plazo.", max(0, len(v) - tope), " ".join(notas)))

    dv = a["devoluciones"]
    filas = ['<tr><td class="id">%s%s</td><td class="t">%s</td><td class="d">%s</td><td>%s</td>%s</tr>' % (
        _e(x["doc"]), " †" if x["revisado"] else "", _e(x["articulo"][:30]), P._q(x["devuelta"] - x["reingresada"]), _fecha(x["desde"]), _dias(x))
        for x in dv[:tope]]
    notas = ["† Estado a la última revisión (%s)." % ", ".join(sorted({_fecha(x["revisado"]) for x in dv if x["revisado"]}))] if any(x["revisado"] for x in dv) else []
    if a["devoluciones_otra"]:
        al = sorted(a.get("devoluciones_otra_al") or ())
        notas.append("%s reingresaron en otra sucursal%s." % (N._plural(a["devoluciones_otra"], "renglón", "renglones"),
                                                            " (estado al %s)" % ", ".join(_fecha(f) for f in al) if al else ""))
    bien = "Toda devolución de venta reingresó al inventario" + (" (sin contar %s)." % N._plural(a["devoluciones_residuo"], "residuo decimal", "residuos decimales")
                                                                  if a["devoluciones_residuo"] else ".")
    out.append(_seccion("Devoluciones sin reingreso", "", est["Devoluciones"], filas, ["Devolución", "Artículo", "Falta·d", "Fecha", "Días·d"], bien,
                        max(0, len(dv) - tope), " ".join(notas)))
    return out


def _tablero(celdas, cols):
    return '<section class="tablero" style="--cols:%d">%s</section>' % (cols, "".join(
        '<div class="t %s"><div class="rot">%s</div><div class="fila"><span class="n">%s</span><span class="estado %s">%s</span></div></div>'
        % (e, _e(rot), _e(n), e, _e(ficha)) for rot, n, e, ficha in celdas))


def tabla_acumulado(s):
    """Lo acumulado, aparte: una tabla por control, sin la lista de cada pendiente."""
    mov = s["mov"]
    filas = []
    for r in s["resumen"]:
        viejo = _dos("%s · %s" % (r["viejo"][0], "hoy" if not r["viejo"][1] else "%d d" % r["viejo"][1]), r["viejo"][2]) if r["viejo"] else "—"
        ent, sal = mov[r["id"]] if mov else (None, None)
        filas.append('<tr><td>%s</td><td class="d">%s</td><td class="d%s">%s</td><td class="t">%s</td><td class="d">%s</td><td class="d">%s</td></tr>' % (
            _e(r["nombre"]), N._n(r["n"]), " mal" if r["atrasados"] else "", N._n(r["atrasados"]), viejo,
            "—" if ent is None else N._n(ent), "—" if sal is None else N._n(sal)))
    tot = sum(r["n"] for r in s["resumen"])
    atr = sum(r["atrasados"] for r in s["resumen"])
    if mov:
        desde = ("Entraron y salieron: desde el reporte del %s." % _fecha(s["foto_anterior"]))
    else:
        desde = "Desde el próximo reporte se verá lo que entró y salió: hoy se guarda la primera foto de lo abierto."
    bajos = len(s["acum"].get("conteos_bajos") or [])
    nota_bajos = (" %s solo con diferencias de nivel bajo no cuentan." % N._plural(bajos, "conteo", "conteos")) if bajos else ""
    return ('<section class="acum"><h2>Lo acumulado <span>· aparte de lo del día: lo que sigue abierto, de cualquier fecha</span></h2>'
            '<table class="resumen"><thead><tr><th>Control</th><th class="d">Abiertos</th><th class="d">Atrasados</th><th>Lo más viejo</th>'
            '<th class="d">Entraron</th><th class="d">Salieron</th></tr></thead><tbody>%s</tbody></table>'
            '<p class="mas">%s abiertos, %s atrasados.%s %s El detalle de cada pendiente va en el reporte operativo de la semana.</p></section>'
            % ("".join(filas), N._n(tot), N._n(atr), _e(nota_bajos), _e(desde)))


def _encabezado(ceja, titulo, sub, s):
    return ('<header><div><p class="ceja">%s</p><h1>%s</h1><div class="sub">%s</div></div>'
            '<div class="corte"><b>Datos de las %s</b>ERP %s · WMS %s</div></header>'
            % (_e(ceja), _e(titulo), _e(sub), _e(s["ahora"].strftime("%H:%M")), _e(RP._hora(s["erp_ts"], s["hoy"])), _e(RP._hora(s["wms_ts"], s["hoy"]))))


def _documento(titulo, cuerpo):
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>%s</title><style>%s%s</style></head><body>%s</body></html>'
            % (_e(titulo), RP.CSS, CSS, cuerpo))


def pagina(s):
    """El reporte operativo del dia."""
    o, hoy = s["ops"], s["hoy"]
    dia = "".join("<span>%s <b>%s</b></span>" % (_e(k), _e(v)) for k, v in (
        ("Facturas", N._n(o["facturas"])), ("Envíos", N._n(o["envios"])), ("Compras del ERP", N._n(o["compras_erp"])),
        ("Recepciones del WMS", N._n(o["recep_wms"])), ("Conteos cerrados", N._n(o["conteos_cerrados"])), ("Traslados", N._n(o["traslados"])),
        ("Ajustes", N._n(o["ajustes_docs"])), ("Devoluciones", N._n(o["devoluciones"]))))
    celdas = [(c, N._n(n), e, FICHA_DIA[e]) for c, n, e in s["estados_dia"]]
    sub = ("Solo lo de hoy" if s["desde"] == hoy else "Lo del %s al %s" % (_fecha(s["desde"]), _fecha(hoy))) + \
        " · Almacenes 101+102, 202 y 203 · lo acumulado va aparte, al final"
    cuerpo = ('<div class="pagina">%s%s<div class="dia-op"><span>%s:</span>%s</div>%s%s'
              '<footer><span>Lo del día: documentos y tareas con fecha de hoy, hasta la hora del corte. «En curso»: algo de hoy sigue abierto dentro de su '
              'plazo. «Revisar»: algo de hoy ya es un problema. El nivel de una diferencia de conteo sale de lo que vale al último costo: bajo, menos de '
              '%s pesos, no es relevante; crítico, desde %s pesos. Sin montos: el dinero va en el reporte gerencial.</span></footer></div>'
              % (_encabezado("Cierre semanal ERP ↔ WMS · Reporte operativo del día", RP._fecha_larga(hoy), sub, s), _tablero(celdas, len(celdas)),
                 "Hoy" if s["desde"] == hoy else "En el periodo", dia, "".join(secciones_dia(s)), tabla_acumulado(s),
                 N._n(s["umbrales"][0]), N._n(s["umbrales"][1])))
    return _documento("Reporte operativo · %s" % hoy.strftime("%d/%m/%Y"), cuerpo)


def _tabla_movimiento(s):
    mov = s["mov"]
    if not mov:
        return '<p class="mas">Todavía no hay fotos diarias para contar lo que entró y salió en la semana.</p>'
    filas = []
    for r in s["resumen"]:
        m = mov[r["id"]]
        filas.append('<tr><td>%s</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s</td><td class="d%s">%s</td></tr>' % (
            _e(r["nombre"]), N._n(m["al_empezar"]), N._n(m["entraron"]), N._n(m["salieron"]), N._n(m["quedan"]),
            " mal" if r["atrasados"] else "", N._n(r["atrasados"])))
    t = {k: sum(mov[c][k] for c, _ in CONTROLES) for k in ("al_empezar", "entraron", "salieron", "quedan")}
    filas.append('<tr class="total"><td>Total</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s</td><td class="d">%s</td></tr>' % (
        N._n(t["al_empezar"]), N._n(t["entraron"]), N._n(t["salieron"]), N._n(t["quedan"]), N._n(sum(r["atrasados"] for r in s["resumen"]))))
    nota = ("«Al empezar» es la primera foto de la semana, la del %s: antes no había fotos." % _fecha(s["mov_desde"]) if s["mov_dentro"]
            else "«Al empezar» es lo que estaba abierto en el reporte del %s." % _fecha(s["mov_desde"]))
    return ('<table class="resumen"><thead><tr><th>Control</th><th class="d">Al empezar</th><th class="d">Entraron</th><th class="d">Salieron</th>'
            '<th class="d">Quedan</th><th class="d">Atrasados</th></tr></thead><tbody>%s</tbody></table><p class="mas">%s Lo que entró y salió dentro de '
            'la semana cuenta en las dos columnas.</p>' % ("".join(filas), _e(nota)))


def pagina_semana(s):
    """El reporte operativo de la semana: lo que queda abierto."""
    lunes, viernes = s["lunes"], s["viernes"]
    sem = lunes.isocalendar()[1]
    celdas = [(r["nombre"], N._n(r["n"]), r["estado"], FICHA[r["estado"]]) for r in s["resumen"]]
    packing = seccion_packing(s["packing"], estado_packing(s["packing"]), "en la semana", TOPE_SEMANA, "Packing list de la semana",
                              "los creados en la semana y los de antes que se cerraron en ella", solo_novedades=True, tope_no_montados=20)
    filas = ['<tr><td>%s</td><td class="id">%s</td><td>%s</td><td>%s</td><td class="t mal">%s</td></tr>' % (
        _fecha(x["fecha"]), _e(x["documento"]), _e(x["alm"]), _e(CLASE.get(x["clase"], x["clase"])), _e("«%s»" % x["texto"][:44] if x["texto"] else "Sin observación"))
        for x in s["ajustes"][:TOPE_SEMANA]]
    e_a = "mal" if filas else "ok"
    ajustes = _seccion("Ajustes sin justificar de la semana", "", e_a, filas, ["Fecha", "Documento", "Alm.", "Clase", "Observación"],
                       "Todos los ajustes manuales de la semana se justificaron o cerraron un conteo.", 0, "", "Al día" if e_a == "ok" else "Revisar")
    rango = ("Del %d al %d de %s" % (lunes.day, viernes.day, RP.MESES[viernes.month - 1]) if lunes.month == viernes.month
             else "Del %d de %s al %d de %s" % (lunes.day, RP.MESES[lunes.month - 1], viernes.day, RP.MESES[viernes.month - 1]))
    cuerpo = ('<div class="pagina">%s%s<section class="acum"><h2>Movimiento de la semana</h2>%s</section>%s%s'
              '<footer><span>Lo que queda abierto, de cualquier fecha, al momento del reporte. Días hábiles, sin sábado, domingo ni feriado. En rojo, lo que '
              'pasó su plazo: traslados y envíos %d día; tareas del WMS %d día; registrar una compra %d días; ajustar un conteo %d días; cerrar una '
              'recepción, %d días. Sin montos: el dinero va en el reporte gerencial.</span></footer></div>'
              % (_encabezado("Cierre semanal ERP ↔ WMS · Reporte operativo de la semana", "Semana %d: lo que queda abierto" % sem,
                             "%s · Almacenes 101+102, 202 y 203" % rango, s), _tablero(celdas, 6), _tabla_movimiento(s),
                 "".join(secciones_acumulado(s["acum"], s["pz"], TOPE_SEMANA)), packing + ajustes,
                 s["pz"]["traslado"], s["pz"]["tarea"], s["pz"]["registrar"], s["pz"]["reflejo"], s["pz"]["cerrar_recepcion"]))
    return _documento("Reporte operativo · semana %d" % sem, cuerpo)


def caption(s):
    """El texto que acompana el PDF del dia en Telegram: corto y sin montos."""
    por = {"mal": [], "pend": [], "ok": []}
    for control, n, e in s["estados_dia"]:
        por[e].append("%s %s" % (control, N._n(n)) if e != "ok" else control)
    hoy = s["hoy"]
    lineas = ["🧰 <b>Reporte operativo del día</b> · %s %s" % (RP.DIAS[hoy.weekday()][:3], hoy.strftime("%d/%m"))]
    if por["mal"]:
        lineas.append("🔴 Revisar: " + ", ".join(por["mal"]))
    if por["pend"]:
        lineas.append("🟡 En curso: " + ", ".join(por["pend"]))
    if por["ok"]:
        lineas.append("🟢 Al día: " + ", ".join(por["ok"]))
    tot = sum(r["n"] for r in s["resumen"])
    atr = sum(r["atrasados"] for r in s["resumen"])
    mov = s.get("mov")
    lineas.append("📦 Acumulado: %s abiertos, %s atrasados%s" % (N._n(tot), N._n(atr), " · entraron %s, salieron %s" % (
        N._n(sum(v[0] for v in mov.values())), N._n(sum(v[1] for v in mov.values()))) if mov else ""))
    return "\n".join(lineas)


def caption_semana(s):
    lunes, viernes = s["lunes"], s["viernes"]
    tot = sum(r["n"] for r in s["resumen"])
    atr = sum(r["atrasados"] for r in s["resumen"])
    lineas = ["🗂 <b>Reporte operativo de la semana</b> · semana %d (%s al %s)" % (lunes.isocalendar()[1], lunes.strftime("%d/%m"), viernes.strftime("%d/%m")),
              "Quedan abiertos %s · %s atrasados" % (N._n(tot), N._n(atr))]
    if s["mov"]:
        lineas.append("En la semana entraron %s y salieron %s" % (N._n(sum(m["entraron"] for m in s["mov"].values())),
                                                                 N._n(sum(m["salieron"] for m in s["mov"].values()))))
    return "\n".join(lineas)


def ruta(hoy):
    return RP.SALIDA / ("operativo_%s.pdf" % hoy.isoformat())


def ruta_semana(lunes):
    return RP.SALIDA / ("operativo_%d-W%02d.pdf" % lunes.isocalendar()[:2])


def main():
    p = argparse.ArgumentParser(description="Los reportes operativos en PDF (sin montos)")
    p.add_argument("--semana", action="store_true", help="el de la ultima semana cerrada: lo que queda abierto")
    p.add_argument("--html", action="store_true", help="deja tambien el HTML al lado del PDF")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        if a.semana:
            lunes = D.semana_cerrada(ahora)
            s = datos_semana(cur, ahora, lunes)
        else:
            s = datos(cur, ahora)
        con.rollback()
    if a.semana:
        destino = RP.imprimir(pagina_semana(s), ruta_semana(s["lunes"]), a.html)
        print(destino)
        print(caption_semana(s))
    else:
        destino = RP.imprimir(pagina(s), ruta(s["hoy"]), a.html)
        print(destino)
        print(caption(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
