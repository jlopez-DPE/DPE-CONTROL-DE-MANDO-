# -*- coding: utf-8 -*-
"""
pulso.py - Como va la semana y como van las operaciones: un resumen corto, la
perdida, lo que hay que vigilar y un menu de botones.

Tres mensajes salen de aqui, todos por Telegram:

    PULSO           cada media hora, para quien opera: el estado de la semana,
                    la perdida y las cuentas del dia, un dato por renglon.
    CIERRE SEMANAL  una o dos veces al dia, para gerencia: estado, perdida, de
                    donde sale, por almacen y lo que espera politica.
                    Sin el volumen del dia: 120 facturas no son una decision.
    ESCALAMIENTO    cuando un caso critico cumple 48 o 72 horas habiles abierto.

PULSO APAGADO (06/10/2026)

    Con pulso.enviar = 0 la vuelta de cada media hora no manda mensaje: solo le
    deja a n8n el paquete («tipo»: «paquete»), para que el bot conteste con
    datos al dia a quien le escriba. Tampoco sale el cierre del mediodia
    (ejecutivo.horas). El escalamiento tiene su propio interruptor
    (escalamiento.avisar_desde_nivel = 0: ninguno). Todo eso pasa al reporte
    del final del dia. En aud.pulso la vuelta queda como «paquete».

Ninguno trae el detalle. El detalle se pide con los botones:

    💰 Top riesgo   🏬 Almacenes   📋 Por tipo
    📦 Compras      🧾 Ventas      ⚖️ Ajustes
    🔢 Conteos      🔁 Traslados   ⚠️ Extraños
    🆕 Nuevos   🚦 Semana   ➕ Más   🏠 Inicio
    ✓ Todos   101+102   202   203

    python pulso.py                      el pulso
    python pulso.py --dia                el cierre semanal (resumen ejecutivo)
    python pulso.py --mostrar            muestra el mensaje y la primera pagina de cada seccion;
                                         no manda ni anota
    python pulso.py --mostrar --almacen 203    lo mismo, filtrado por almacen
    python pulso.py --fecha 2026-10-02   la operacion de ese dia, en vez de la de hoy

LA PERDIDA Y LO QUE HAY QUE VIGILAR (06/10/2026)

    Cada hallazgo trae su monto (aud.hallazgo.rd_impacto), al ultimo costo del
    kardex, y su naturaleza (dinero.naturaleza): PERDIDA es el monto de una
    discrepancia (lo que un conteo encontro de menos, un ajuste de salida sin
    justificar); A VIGILAR, una operacion abierta que todavia no es perdida (una
    compra sin registrar en el WMS, un envio abierto). Hasta el 05/10 todo lo
    critico se sumaba en un «dinero en riesgo» que asustaba: RD$ 1.94 M, de los
    que RD$ 0.63 M tenian cara de perdida. Ya no se suman.

EN ESPERA DE POLITICA

    Lo que una excepcion vigente (ctl.excepcion) aisla no cuenta como critico
    ni entra en la perdida: espera una decision de politica, no a una
    persona. Se muestra SIEMPRE aparte, con su cuenta y su dinero, y mientras
    exista la semana no queda limpia: a lo mas «con excepciones».

LA EDAD

    Horas habiles desde que se detecto (sin sabado, domingo ni feriado). A las
    24, 48 y 72 (escalamiento.horas) sube de nivel: ⏰ +24 h, +48 h, +72 h.

CRITICOS Y OBSERVACIONES, POR CASO

    Lo que la base llama B (bloqueante) y A (advertencia) se muestra como
    CRITICO y OBSERVACION. Un critico abierto deja la semana sin cerrar. Se
    cuentan CASOS, no renglones: un caso es lo que una accion resuelve (un
    envio, una entrada, un ajuste). El orden dentro de cada lista es por
    PRIORIDAD: dinero, por el peso del ABC del articulo, por la edad.

COMO CONTESTA EL BOT SI n8n NO VE ESTA BASE

    La PC no manda solo el resumen: manda el PAQUETE, con todas las secciones
    ya redactadas, por almacen y paginadas («todos/compras», «a203/compras#2»).
    n8n guarda el ultimo paquete y contesta cada boton con la pagina guardada.
    Cada boton lleva en su dato el almacen, la seccion y la pagina.

POR ALMACEN

    Un filtro por edificio (mod.dim_almacen.edificio): 101 y 102 son el mismo
    edificio con dos libros y van juntos.

EL DIA QUE SE MUESTRA

    Sabado, domingo y feriado no son dias de operacion. Un pulso que sale en
    uno de esos dias muestra el ultimo dia habil y lo dice. Hoy se mide desde
    las 00:00 hasta la hora en que se leyo el ERP. Lo que viene del WMS, si su
    ultima instantanea es de antes de que empezara el dia, no se da como cero:
    se dice que todavia no llega (⏳).

EL PULSO ES PROGRESIVO

    aud.pulso guarda cada mensaje. «Nuevos» y «resueltos» se cuentan desde el
    ultimo pulso que SI llego del mismo dia; el primero, desde que empezo el
    dia de operacion. La perdida se compara contra ese mismo pulso.
"""
import argparse
import datetime as dt
import html as _html
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B          # noqa: E402
import dinero as D        # noqa: E402
import notificar as N     # noqa: E402

DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
# Los botones. El teclado esta fijo en el flujo de n8n con estas mismas claves.
MENU = (("top", "💰 Top riesgo"), ("almacenes", "🏬 Almacenes"), ("tipos", "📋 Por tipo"),
        ("compras", "📦 Compras"), ("ventas", "🧾 Ventas"), ("ajustes", "⚖️ Ajustes"),
        ("conteos", "🔢 Conteos"), ("traslados", "🔁 Traslados"), ("extranos", "⚠️ Extraños"),
        ("nuevos", "🆕 Nuevos"), ("semana", "🚦 Semana"), ("mas", "➕ Más"), ("resumen", "🏠 Inicio"))
# Cada regla, en un solo boton.
REGLAS_DE = {"compras": ("R04",), "ventas": ("R05", "R06", "R07"), "ajustes": ("R10",), "conteos": ("R12",),
             "traslados": ("R02", "R03"), "extranos": ("R01", "R08", "R09", "R11", "R13", "R14", "R15")}
TEMA = {r: dict(MENU)[clave].split(" ", 1)[1] for clave, reglas in REGLAS_DE.items() for r in reglas}
ETIQUETA = {"R01": "Transacción", "R02": "Traslado", "R03": "Traslado", "R04": "Entrada", "R05": "Envío", "R06": "Pedido",
            "R07": "Devolución", "R10": "Ajuste", "R15": "Transacción", "R28": "Factura anulada"}
ESTADO = {"No cerrada": "🔴 NO CIERRA", "Con excepciones": "🟡 CON EXCEPCIONES", "Limpio": "🟢 LIMPIA"}
TODOS = {"clave": "todos", "corto": "Todos", "nombre": "todos los almacenes", "alms": None}
CLASES_AJUSTE = "17, 18, 19"
CLASES_TRASLADO = "5, 10, 13, 27, 28, 29, 30"
LIMITE = 3900            # Telegram corta en 4,096 caracteres
POR_PAGINA = 5           # tarjetas de hallazgos por pagina
MAX_PAGINAS = 12         # paginas por seccion: 60 casos
TOPE_LISTA = 6           # documentos del dia por seccion
MINIMO_GRUPO = 3         # desde cuantos renglones del mismo documento se juntan
# La prioridad de un caso: su dinero, por el peso del ABC de su articulo, por su edad. contexto()
# los lee de ctl.parametro (prioridad.peso_abc, prioridad.peso_nivel, escalamiento.horas).
PESOS = {"abc": {"A": 1.5, "B": 1.2, "C": 1.0}, "nivel": 0.25}
UMBRALES = [24, 48, 72]
# A quien va la alerta de cada nivel. El 1 (24 horas) solo se avisa si escalamiento.avisar_desde_nivel baja a 1.
AUDIENCIA_DE_NIVEL = {1: "operacion", 2: "supervision", 3: "gerencia"}
ABIERTOS = "('Abierta', 'Reabierta', 'En investigacion')"
RESUELTOS = "('Desaparecida', 'Cerrada', 'Justificada')"
FECHA_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
ETIQUETAS_HTML = re.compile(r"<[^>]+>")

ESQUEMA = """
IF OBJECT_ID('aud.pulso') IS NULL
CREATE TABLE aud.pulso (
    pulso_id      bigint IDENTITY(1,1) PRIMARY KEY,
    tipo          varchar(8)   NOT NULL,      -- 'pulso' | 'dia' (el cierre semanal)
    ts            datetime2(0) NOT NULL,
    semana_id     char(8)      NOT NULL,
    bloqueantes   int          NOT NULL,
    advertencias  int          NOT NULL,
    nuevos        int          NOT NULL,
    resueltos     int          NOT NULL,
    enviado       bit          NOT NULL DEFAULT 0,
    texto         nvarchar(max) NULL,
    casos_b       int          NULL,          -- criticos y observaciones, por caso
    casos_a       int          NULL,
    rd_riesgo     decimal(18,2) NULL,         -- el «dinero en riesgo» de antes del 06/10/2026
    rd_perdida    decimal(18,2) NULL,         -- desde el 06/10/2026: la perdida abierta y lo que hay que vigilar
    rd_vigilar    decimal(18,2) NULL
);
"""
# Las filas de antes del 05/10/2026 cuentan renglones (bloqueantes, advertencias) y no tienen casos ni dinero.
ESQUEMA_CASOS = """
IF COL_LENGTH('aud.pulso', 'casos_b') IS NULL ALTER TABLE aud.pulso ADD casos_b int NULL, casos_a int NULL;
IF COL_LENGTH('aud.pulso', 'rd_riesgo') IS NULL ALTER TABLE aud.pulso ADD rd_riesgo decimal(18,2) NULL;
IF COL_LENGTH('aud.pulso', 'rd_perdida') IS NULL ALTER TABLE aud.pulso ADD rd_perdida decimal(18,2) NULL, rd_vigilar decimal(18,2) NULL;
"""


# ── Lo que se lee de la base ────────────────────────────────────────────────

def _s(v):
    return "" if v is None else str(v).strip()


def _uno(cur, sql, *p):
    f = cur.execute(sql, *p).fetchone()
    return [0 if v is None else v for v in f] if f else []


def _docs(columna_a, columna_b):
    return "COUNT(DISTINCT CAST(%s AS varchar(12)) + '|' + CAST(%s AS varchar(30)))" % (columna_a, columna_b)


def _en(columna, alms):
    """El filtro de almacen de una consulta. En el ERP la sucursal ES el almacen (101, 102, 202, 203)."""
    return "" if not alms else " AND %s IN (%s)" % (columna, ", ".join(str(int(a)) for a in alms))


def filtros(cur):
    """Los botones de almacen: «Todos» y uno por edificio. 101 y 102 son el mismo edificio: van juntos."""
    por = {}
    for r in cur.execute("SELECT almacen_id, nombre, edificio FROM mod.dim_almacen WHERE en_alcance = 1 ORDER BY almacen_id").fetchall():
        por.setdefault(_s(r[2]) or str(r[0]), []).append((int(r[0]), _s(r[1])))
    out = [TODOS]
    for ed, alms in sorted(por.items(), key=lambda kv: kv[1][0][0]):
        ids = tuple(a for a, _ in alms)
        corto = "+".join(str(a) for a in ids)
        out.append({"clave": ("a" + ed) if ed.isdigit() else ed.lower(), "corto": corto,
                    "nombre": "%s %s" % (corto, alms[0][1] if ed.isdigit() else ed.capitalize()), "alms": ids})
    return out


def dia_operativo(cur, fecha):
    """El ultimo dia habil hasta `fecha` (ella misma si lo es): sabado, domingo y feriado no son dias de operacion."""
    f = cur.execute("SELECT MAX(fecha) FROM ctl.calendario_operativo WHERE es_habil = 1 AND fecha <= ?", fecha).fetchone()[0]
    if f:
        return f
    while fecha.weekday() >= 5:
        fecha -= dt.timedelta(days=1)
    return fecha


def operacion_del_dia(cur, hoy, alms=None):
    """Las cuentas del dia, de todos los almacenes o de los de `alms`. Solo cuentas: nada de esto es un juicio."""
    o = {}
    f = _uno(cur, """SELECT COUNT(*), SUM(CASE WHEN recibido IS NULL AND estado NOT LIKE 'Cancel%%' THEN 1 ELSE 0 END),
                            SUM(CASE WHEN entradas_tecleadas IS NULL AND estado NOT LIKE 'Cancel%%' THEN 1 ELSE 0 END)
                     FROM mod.fct_recepcion_wms WHERE fecha = ?%s""" % _en("almacen_id", alms), hoy)
    o["recep_wms"], o["recep_sin_confirmar"], o["recep_sin_entrada"] = int(f[0]), int(f[1]), int(f[2])
    o["compras_erp"] = int(_uno(cur, "SELECT %s FROM mod.fct_recepcion_erp WHERE fecha = ?%s" % (_docs("empresa", "recepcion_id"), _en("sucursal_id", alms)), hoy)[0])
    # Cerrados: los de hoy. Abiertos: TODOS los que siguen abiertos, de cualquier dia. Ciclicos y
    # recuentos, tambien el recuento de una recepcion (el WMS lo pone en «Recuentos»); la tarea
    # de recepcion misma no es un conteo.
    f = _uno(cur, """
        SELECT SUM(CASE WHEN c.en_curso = 0 AND c.cancelado = 0 AND c.dia = ? THEN 1 ELSE 0 END),
               SUM(CASE WHEN c.en_curso = 0 AND c.cancelado = 0 AND c.dia = ? AND c.con_dif > 0 THEN 1 ELSE 0 END),
               SUM(CASE WHEN c.en_curso = 1 THEN 1 ELSE 0 END), MIN(CASE WHEN c.en_curso = 1 THEN c.dia END)
        FROM (SELECT k.conteo_id, MAX(CAST(k.en_curso AS int)) AS en_curso, MIN(CAST(k.momento AS date)) AS dia,
                     MAX(CASE WHEN k.estado LIKE 'Cancel%%' THEN 1 ELSE 0 END) AS cancelado,
                     SUM(CASE WHEN k.contado = 1 AND ABS(ISNULL(k.diferencia, 0)) > 0.001 THEN 1 ELSE 0 END) AS con_dif
              FROM mod.fct_conteo_wms k
              JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id AND a.en_alcance = 1
              WHERE k.es_vigente = 1 AND ISNULL(k.tipo_origen, '') <> 'Recepcion'%s AND (CAST(k.momento AS date) = ? OR k.en_curso = 1)
              GROUP BY k.conteo_id) c""" % _en("k.almacen_id", alms), hoy, hoy, hoy)
    o["conteos_cerrados"], o["conteos_con_dif"], o["conteos_abiertos"] = int(f[0]), int(f[1]), int(f[2])
    o["conteos_abiertos_desde"] = f[3] or None
    # fct_envio trae un renglon por documento del envio: los envios se cuentan distintos.
    f = _uno(cur, """SELECT %s, COUNT(DISTINCT CASE WHEN estado = 'Abierto' THEN CAST(empresa AS varchar(12)) + '|' + CAST(envio_id AS varchar(30)) END), COUNT(*)
                     FROM mod.fct_envio WHERE es_vigente = 1 AND fecha = ?%s""" % (_docs("empresa", "envio_id"), _en("sucursal_id", alms)), hoy)
    o["envios"], o["envios_abiertos"], o["envios_docs"] = int(f[0]), int(f[1]), int(f[2])
    f = _uno(cur, """SELECT SUM(CASE WHEN lectura <> 'DESCARTADO' THEN 1 ELSE 0 END), SUM(CASE WHEN lectura = 'SIN FACTURA' THEN 1 ELSE 0 END),
                            SUM(CASE WHEN lectura = 'FACTURADO DE MÁS' THEN 1 ELSE 0 END)
                     FROM mod.fct_packing WHERE fecha = ?%s""" % _en("almacen_id", alms), hoy)
    o["packing_lineas"], o["packing_sin_factura"], o["packing_de_mas"] = int(f[0]), int(f[1]), int(f[2])
    f = _uno(cur, """SELECT %s, SUM(ABS(ISNULL(rd_valor, 0))) FROM mod.fct_movimiento
                     WHERE clase_id IN (%s) AND borrado_en_origen_ts IS NULL AND fecha_documento = ?%s"""
             % (_docs("empresa", "documento"), CLASES_AJUSTE, _en("almacen_id", alms)), hoy)
    o["ajustes_docs"], o["ajustes_rd"] = int(f[0]), float(f[1])

    def docs(clases):
        return int(_uno(cur, """SELECT %s FROM mod.fct_movimiento WHERE clase_id IN (%s) AND borrado_en_origen_ts IS NULL
                                AND fecha_documento = ?%s""" % (_docs("empresa", "documento"), clases, _en("almacen_id", alms)), hoy)[0])
    o["traslados"], o["facturas"] = docs(CLASES_TRASLADO), docs("6")
    f = _uno(cur, """SELECT %s, SUM(ABS(ISNULL(rd_neto, 0))) FROM mod.fct_devolucion
                     WHERE fecha = ? AND ISNULL(estado, '') <> 'Anulada'%s""" % (_docs("sucursal_id", "devolucion_id"), _en("sucursal_id", alms)), hoy)
    o["devoluciones"], o["devoluciones_rd"] = int(f[0]), float(f[1])
    return o


def detalle_del_dia(cur, hoy, alms=None):
    """Los documentos del dia, para las secciones."""
    d = {}
    d["entradas_erp"] = [{"doc": _s(r[0]), "factura": _s(r[1]), "proveedor": _s(r[2]), "renglones": int(r[3]), "cantidad": float(r[4] or 0), "almacen": r[5]}
                         for r in cur.execute("""
        SELECT r.recepcion_id, MAX(r.factura), MAX(p.nombre), COUNT(*), SUM(r.cantidad_total), MAX(r.sucursal_id)
        FROM mod.fct_recepcion_erp r LEFT JOIN mod.dim_proveedor p ON p.proveedor_id = r.proveedor_id
        WHERE r.fecha = ?%s GROUP BY r.empresa, r.recepcion_id ORDER BY r.recepcion_id""" % _en("r.sucursal_id", alms), hoy).fetchall()]
    d["recepciones_wms"] = [{"id": _s(r[0]), "proveedor": _s(r[1]), "estado": _s(r[2]), "lineas": int(r[3] or 0),
                             "confirmada": r[4] is not None, "entrada": bool(_s(r[5])), "almacen": r[6]}
                            for r in cur.execute("""SELECT conteo_id, proveedor, estado, lineas, recibido, entradas_tecleadas, almacen_id
                                                    FROM mod.fct_recepcion_wms WHERE fecha = ?%s ORDER BY fecha_registro""" % _en("almacen_id", alms), hoy).fetchall()]
    d["ajustes"] = [{"doc": _s(r[0]), "almacen": r[1], "clase": _s(r[2]), "renglones": int(r[3]), "rd": float(r[4] or 0), "observacion": _s(r[5])}
                    for r in cur.execute("""
        SELECT m.documento, m.almacen_id, MAX(c.nombre), COUNT(*), SUM(ABS(ISNULL(m.rd_valor, 0))), MAX(t.observacion)
        FROM mod.fct_movimiento m
        LEFT JOIN mod.dim_clase_movimiento c ON c.clase_id = m.clase_id
        LEFT JOIN mod.fct_transaccion t ON t.empresa = m.empresa AND t.transaccion_id = m.transaccion_id AND t.es_vigente = 1
        WHERE m.clase_id IN (%s) AND m.borrado_en_origen_ts IS NULL AND m.fecha_documento = ?%s
        GROUP BY m.empresa, m.documento, m.almacen_id, m.clase_id ORDER BY 5 DESC""" % (CLASES_AJUSTE, _en("m.almacen_id", alms)), hoy).fetchall()]
    # Los abiertos (de cualquier dia, el mas viejo primero) y los cerrados de hoy.
    d["conteos"] = [{"id": _s(r[0]), "almacen": r[1], "estado": _s(r[2]), "en_curso": bool(r[3]), "lineas": int(r[4]), "con_dif": int(r[5] or 0),
                     "desde": r[6]} for r in cur.execute("""
        SELECT k.conteo_id, k.almacen_id, MAX(k.estado), MAX(CAST(k.en_curso AS int)), COUNT(*),
               SUM(CASE WHEN k.contado = 1 AND ABS(ISNULL(k.diferencia, 0)) > 0.001 THEN 1 ELSE 0 END), MIN(CAST(k.momento AS date))
        FROM mod.fct_conteo_wms k JOIN mod.dim_almacen a ON a.almacen_id = k.almacen_id AND a.en_alcance = 1
        WHERE k.es_vigente = 1 AND ISNULL(k.tipo_origen, '') <> 'Recepcion'%s AND (CAST(k.momento AS date) = ? OR k.en_curso = 1)
        GROUP BY k.conteo_id, k.almacen_id ORDER BY MAX(CAST(k.en_curso AS int)) DESC, MIN(k.momento)""" % _en("k.almacen_id", alms), hoy).fetchall()]
    d["traslados"] = [{"clase": _s(r[0]), "docs": int(r[1])} for r in cur.execute("""
        SELECT c.nombre, %s FROM mod.fct_movimiento m JOIN mod.dim_clase_movimiento c ON c.clase_id = m.clase_id
        WHERE m.clase_id IN (%s) AND m.borrado_en_origen_ts IS NULL AND m.fecha_documento = ?%s
        GROUP BY c.nombre ORDER BY 2 DESC""" % (_docs("m.empresa", "m.documento"), CLASES_TRASLADO, _en("m.almacen_id", alms)), hoy).fetchall()]
    return d


def hallazgos_abiertos(cur, semana_id):
    """Todo lo abierto de la semana (sin lo heredado), con su dinero, su tipo, su edad, su area y si espera politica."""
    return [{"hallazgo_id": r[0], "codigo": _s(r[1]), "regla": _s(r[2]), "severidad": _s(r[3]), "almacen": r[4], "articulo": _s(r[5]),
             "producto": _s(r[6]), "documento": _s(r[7]), "conteo": _s(r[8]), "rd": None if r[9] is None else float(r[9]),
             "detectado": r[10], "detalle": _s(r[11]), "vence": r[12], "semana": _s(r[13]), "abc": _s(r[14]), "tipo": _s(r[15]),
             "tercero": _s(r[16]), "aislado": r[17], "aislado_nombre": _s(r[18]), "nivel": int(r[19] or 0), "horas": float(r[20] or 0),
             "diferencia": None if r[21] is None else float(r[21]), "area": _s(r[22])}
            for r in cur.execute("""
        SELECT h.hallazgo_id, h.codigo_citable, h.regla_id, h.severidad_actual, h.almacen_id, h.articulo_id, a.nombre,
               h.documento_erp, h.conteo_wms, h.rd_impacto, h.detectado_ts,
               (SELECT TOP 1 e.detalle FROM aud.hallazgo_evento e WHERE e.hallazgo_id = h.hallazgo_id AND e.accion = 'nace' ORDER BY e.evento_id),
               h.vence_ts, h.semana_hecho, h.clase_abc, h.tipo, h.tercero, h.aislado_por, x.nombre, h.nivel_escalamiento, h.horas_habiles,
               h.diferencia, h.area
        FROM aud.hallazgo h
        LEFT JOIN mod.dim_articulo a ON a.articulo_id = h.articulo_id AND a.es_vigente = 1
        LEFT JOIN ctl.excepcion x ON x.excepcion_id = h.aislado_por
        WHERE h.es_heredado = 0 AND h.estado IN %s AND h.semana_hecho <= ?
        ORDER BY h.hallazgo_id""" % ABIERTOS, semana_id).fetchall()]


def resueltos_desde(cur, desde):
    """Cada hallazgo que dejo de estar abierto desde `desde`, con lo que hace falta para contarlo por caso y por almacen."""
    return [{"almacen": r[1], "regla": _s(r[2]), "documento": _s(r[3]), "codigo": _s(r[4]), "severidad": _s(r[5])} for r in cur.execute("""
        SELECT DISTINCT e.hallazgo_id, h.almacen_id, h.regla_id, h.documento_erp, h.codigo_citable, h.severidad_actual
        FROM aud.hallazgo_evento e JOIN aud.hallazgo h ON h.hallazgo_id = e.hallazgo_id
        WHERE h.es_heredado = 0 AND e.ts > ? AND e.estado_despues IN %s AND h.estado IN %s""" % (RESUELTOS, RESUELTOS), desde).fetchall()]


def nombres_de_reglas(cur):
    return {_s(r[0]): _s(r[1]) for r in cur.execute("SELECT regla_id, nombre FROM aud.regla ORDER BY regla_id, version").fetchall()}


def edades(cur):
    """A que hora es lo que la base tiene de cada fuente."""
    erp = cur.execute("""SELECT MAX(inicio_ts) FROM ctl.extraccion WHERE tabla_origen = 'TinvMovimientosDetalle'
                         AND estado = 'ok' AND modo IN ('incremental', 'completa')""").fetchone()[0]
    wms = cur.execute("SELECT ultimo_modificado FROM ctl.marca_agua WHERE fuente = 'WMS' AND tabla_origen = 'instantanea'").fetchone()
    wms = wms[0] if wms else None
    if isinstance(wms, str):
        wms = dt.datetime.fromisoformat(wms[:19].replace(" ", "T"))
    return erp, wms


def cargar_pesos(cur):
    """Los pesos de la prioridad y los umbrales de la edad, de ctl.parametro. Sin parametro quedan los de aqui."""
    abc = [float(x) for x in str(N.R.parametro(cur, "prioridad.peso_abc", "1.5,1.2,1.0")).split(",")]
    PESOS["abc"] = dict(zip("ABC", abc))
    PESOS["nivel"] = float(N.R.parametro(cur, "prioridad.peso_nivel", 0.25))
    UMBRALES[:] = N.R.umbrales_escalamiento(cur)


# ── Como se cuenta (funciones puras) ────────────────────────────────────────

def dinero(hs):
    return sum(abs(h.get("rd") or 0) for h in hs)


def _caso(h):
    """
    Lo que una accion resuelve: el documento (un envio, una entrada, un ajuste);
    en R04, sin entrada del ERP, la recepcion del WMS. Si no, el hallazgo: en R12
    cada producto de un conteo es su propia diferencia. Lo que espera politica
    es su propio caso: no se mezcla con lo que si cuenta del mismo documento.
    """
    if h.get("documento"):
        k = (h["regla"], h["documento"])
    elif h["regla"] == "R04" and h.get("conteo"):
        k = (h["regla"], h["conteo"])
    else:
        k = ("", h["codigo"])
    return k + ("espera",) if h.get("aislado") else k


def _junta(hs, grupo):
    """Varios renglones como una sola cosa: su severidad, su dinero, su edad y su ABC."""
    return {"hs": hs, "grupo": grupo, "sev": "B" if any(h["severidad"] == "B" for h in hs) else "A", "espera": bool(hs[0].get("aislado")),
            "rd": dinero(hs), "nivel": max(int(h.get("nivel") or 0) for h in hs), "horas": max(float(h.get("horas") or 0) for h in hs),
            "abc": min((h["abc"] for h in hs if h.get("abc")), default="")}


def lista_casos(hs):
    por = {}
    for h in hs:
        por.setdefault(_caso(h), []).append(h)
    return [_junta(l, len(l) > 1) for l in por.values()]


def casos(hs):
    """(criticos, observaciones) que cuentan para el cierre, por caso: un caso es critico si alguno de sus renglones lo es."""
    cs = [c for c in lista_casos(hs) if not c["espera"]]
    b = sum(1 for c in cs if c["sev"] == "B")
    return b, len(cs) - b


def _n_casos(hs):
    return sum(casos(hs))


def anotar_naturaleza(cur, hs):
    """Le pone a cada hallazgo su naturaleza (dinero.naturaleza): perdida, a vigilar u otra cosa."""
    salidas = D.documentos_de_salida(cur, {h["documento"] for h in hs if h["regla"] == "R10"})
    for h in hs:
        h["naturaleza"] = D.naturaleza(h, salidas)
    return hs


def _casos_por(hs, naturaleza):
    return [c for c in lista_casos(hs) if not c["espera"] and c["hs"][0].get("naturaleza") == naturaleza]


def perdida(hs):
    """La perdida abierta: faltantes de conteo y ajustes de salida sin justificar, critico u observacion, sin lo que espera politica."""
    return sum(c["rd"] for c in _casos_por(hs, D.PERDIDA))


def perdida_al_kardex(cur, hs):
    """
    La perdida abierta si lo que se valora por costo siguiera al ultimo costo del kardex (25/11/2026): con ella se dice cuanto
    cambio la perdida solo por el cambio de valoracion. Un renglon cuyo monto no es su diferencia por el costo de hoy trae el
    monto de su regla, y ese no depende del costo: se queda como esta.
    """
    total = 0.0
    for c in _casos_por(hs, D.PERDIDA):
        for h in c["hs"]:
            rd = abs(h.get("rd") or 0)
            dif, hoy, kardex = h.get("diferencia"), N.R.costo_de(cur, h.get("articulo")), N.R.costo_kardex(cur, h.get("articulo"))
            if dif is not None and hoy is not None and kardex is not None and abs(abs(dif) * hoy - rd) <= 0.02:
                rd = round(abs(dif) * kardex, 2)
            total += rd
    return total


def a_vigilar(hs):
    """Lo que hay que vigilar: operaciones abiertas que todavia no son perdida (compras sin registrar en el WMS, envios...)."""
    return sum(c["rd"] for c in _casos_por(hs, D.VIGILAR))


def en_espera(hs):
    """(casos, dinero) de lo que una excepcion de politica tiene aislado."""
    cs = [c for c in lista_casos(hs) if c["espera"]]
    return len(cs), sum(c["rd"] for c in cs)


def casos_en_espera(hs):
    return en_espera(hs)[0]


def vencidos(hs):
    """Cuantos casos criticos que cuentan llevan abiertos mas de cada umbral: [mas de 24 h, mas de 48 h, mas de 72 h]."""
    cs = [c for c in lista_casos(hs) if c["sev"] == "B" and not c["espera"]]
    return [sum(1 for c in cs if c["nivel"] >= n) for n in range(1, len(UMBRALES) + 1)]


def prioridad(c):
    """El dinero del caso, por el peso del ABC de su articulo (A pesa mas), por su edad (cada nivel suma)."""
    return c["rd"] * PESOS["abc"].get(c["abc"], 1.0) * (1.0 + PESOS["nivel"] * c["nivel"])


def agrupar(hs, minimo=MINIMO_GRUPO):
    """
    Los hallazgos, como tarjetas. Los renglones de un mismo documento (misma
    regla) se juntan en una sola desde `minimo`. Primero lo que cuenta para el
    cierre y, dentro, los criticos; entre iguales, por prioridad (dinero, ABC,
    edad) y luego el grupo mas grande. Lo que espera politica va al final.
    """
    por = {}
    for h in hs:
        doc = h.get("documento") or h.get("conteo")
        por.setdefault(((h["regla"], doc) if doc else ("", h["codigo"])) + (bool(h.get("aislado")),), []).append(h)
    tarjetas = []
    for k, lista in por.items():
        if k[0] and len(lista) >= minimo:
            tarjetas.append(_junta(lista, True))
        else:
            tarjetas += [_junta([h], False) for h in lista]
    return sorted(tarjetas, key=lambda t: (t["espera"], 0 if t["sev"] == "B" else 1, -prioridad(t), -len(t["hs"]), t["hs"][0]["codigo"]))


# ── Como se escribe (funciones puras) ───────────────────────────────────────

def esc(s):
    return _html.escape("" if s is None else str(s), quote=False)


def _hm(t):
    return t.strftime("%H:%M") if t else "?"


def _dia(t):
    return "%s %s" % (DIAS[t.weekday()], t.strftime("%d/%m"))


def _hora(t, ahora):
    if not t:
        return "sin dato"
    return _hm(t) if t.date() == ahora.date() else "%s %s" % (t.strftime("%d/%m"), _hm(t))


def _q(x):
    x = float(x or 0)
    return N._n(x) if abs(x - round(x)) < 0.005 else "{:,.2f}".format(x)


def _rd(x):
    return "RD$ " + N._n(round(x or 0))


def _sev(b, a):
    return "🔴 %s · 🟡 %s" % (N._n(b), N._n(a))


def _criticos(b, a):
    return "🔴 %s · 🟡 %s" % (N._plural(b, "crítico", "críticos"), N._plural(a, "observación", "observaciones"))


def _mas_de(nivel):
    """⏰ +48 h: el umbral que el caso ya cumplio."""
    return "+%d h" % UMBRALES[min(nivel, len(UMBRALES)) - 1] if nivel >= 1 else ""


def _vencidos_texto(v):
    """«12 llevan más de 24 h · 3 más de 48 h», o nada si ninguno ha cumplido el primer umbral."""
    partes = ["%s más de %d h" % (N._n(n), UMBRALES[i]) for i, n in enumerate(v) if n]
    if not partes:
        return ""
    cuantos, resto = partes[0].split(" ", 1)
    return "%s %s %s" % (cuantos, "lleva" if next(n for n in v if n) == 1 else "llevan", resto) + "".join(" · " + p for p in partes[1:])


def _tipo(t):
    """SIN REGISTRO WMS -> Sin registro WMS."""
    t = (t or "").capitalize()
    for sigla in ("wms", "erp"):
        t = re.sub(r"\b%s\b" % sigla, sigla.upper(), t)
    return t


def _f(ctx):
    return ctx.get("filtro") or TODOS


def _donde(ctx):
    """Lo que se agrega al titulo cuando la vista esta filtrada por almacen."""
    f = _f(ctx)
    return "" if not f["alms"] else " · 🏬 " + esc(f["nombre"])


def _es_hoy(ctx):
    return ctx["dia_op"] == ctx["ahora"].date()


def _rotulo(ctx):
    """«Hoy», o el dia de operacion que se muestra cuando hoy no es laborable."""
    return "Hoy" if _es_hoy(ctx) else "El " + _dia(ctx["dia_op"])


def _corto(det, n=170):
    """El detalle de un hallazgo, con las fechas en dd/mm y cortado en una palabra."""
    det = " ".join(FECHA_ISO.sub(lambda m: "%s/%s" % (m.group(3), m.group(2)), det or "").split())
    if len(det) <= n:
        return det
    return det[:n].rsplit(" ", 1)[0].rstrip(",;:(") + "…"


def _primera(det):
    """La primera frase: lo que varios renglones del mismo documento tienen en comun."""
    det = _corto(det, 400)
    corte = det.find(". ")
    return det if corte < 0 else det[:corte + 1]


def _doc(h):
    doc = h.get("documento") or h.get("conteo") or ""
    if not doc:
        return ""
    if doc.startswith("REC-"):
        return "Recepción " + doc
    if doc[:4] in ("CIC-", "RCT-"):
        return "Conteo " + doc
    return ("%s %s" % (ETIQUETA.get(h["regla"], "Doc"), doc)) if doc[0].isdigit() else doc


def _nombre_caso(c):
    """
    Como se le dice a un caso en un renglon. Si es un solo producto (cada
    producto de un conteo es su propio caso), el producto y su documento: «el
    caso mayor: Conteo RCT-...» se leia como el conteo entero, y era uno de
    sus siete productos.
    """
    h = c["hs"][0]
    doc = _doc(h)
    if len(c["hs"]) == 1 and h.get("producto") and doc:
        return "%s · %s" % (h["producto"][:40].strip(), doc)
    return doc or h.get("producto") or h["codigo"]


def _valor_y_edad(t):
    """El renglon de abajo de una tarjeta: su dinero, el ABC si pesa (A o B) y la edad si ya cumplio un umbral."""
    hs = t["hs"]
    rd, abc = dinero(hs), min((h["abc"] for h in hs if h.get("abc")), default="")
    nivel = max(int(h.get("nivel") or 0) for h in hs)
    marca = {D.PERDIDA: "💸 ", D.VIGILAR: "👁 "}.get(hs[0].get("naturaleza"), "💰 ")
    partes = [marca + _rd(rd)] if rd >= 1 else []
    partes += ["clase " + abc] if abc in ("A", "B") else []
    partes += ["⏰ " + _mas_de(nivel)] if nivel >= 1 and not hs[0].get("aislado") else []
    return " · ".join(partes)


def _tarjeta(t):
    h = t["hs"][0]
    espera = bool(h.get("aislado"))
    ico = "🧱" if espera else ("🔴" if t["sev"] == "B" else "🟡")
    alm = "alm %s" % h["almacen"] if h.get("almacen") else ""
    if t["grupo"]:
        # El detalle es el de UN renglon (trae su cantidad): va como ejemplo, no como total del documento.
        L = ["%s <b>%s</b> — %s renglones" % (ico, esc(_doc(h)), N._n(len(t["hs"]))), "Ej.: " + esc(_primera(h["detalle"])),
             "<i>%s</i>" % esc(" · ".join(x for x in (alm, h["regla"]) if x))]
    else:
        titulo = h.get("producto") or _doc(h) or h["regla"]
        detalle = _corto(h["detalle"], 400)
        doc = h.get("documento") or h.get("conteo") or ""
        primera = _primera(h["detalle"])
        if not h.get("producto") and doc and doc in primera and len(detalle) > len(primera) + 1:
            detalle = detalle[len(primera):].strip()      # el titulo ya dice el documento: la primera frase lo repetiria
        meta = [alm, h.get("articulo") if h.get("producto") else "", _doc(h) if h.get("producto") else "", h["codigo"]]
        L = ["%s <b>%s</b>" % (ico, esc(titulo[:60])), esc(_corto(detalle)), "<i>%s</i>" % esc(" · ".join(x for x in meta if x))]
    extra = _valor_y_edad(t)
    if extra:
        L.append(extra)
    if espera and h.get("aislado_nombre"):
        L.append("<i>En espera de política: %s</i>" % esc(h["aislado_nombre"]))
    return L


def _unir(lineas, limite=LIMITE):
    """Las lineas, en un mensaje que Telegram acepte. Se corta por renglon entero: ninguna etiqueta queda abierta."""
    texto = "\n".join(lineas)
    if len(texto) <= limite:
        return texto
    fuera, largo = [], 0
    for l in lineas:
        if largo + len(l) + 1 > limite - 20:
            break
        fuera.append(l)
        largo += len(l) + 1
    return "\n".join(fuera + ["…"])


def _paginar(cabeza, cuenta, tarjetas, pie):
    """Tarjetas en paginas de POR_PAGINA: la primera lleva la cabeza y la cuenta; las demas, el titulo y su numero."""
    trozos = [tarjetas[i:i + POR_PAGINA] for i in range(0, len(tarjetas), POR_PAGINA)] or [[]]
    fuera = sum(len(t) for t in trozos[MAX_PAGINAS:])
    trozos = trozos[:MAX_PAGINAS]
    out = []
    for n, trozo in enumerate(trozos, 1):
        L = (cabeza + cuenta) if n == 1 else ["%s — página %d de %d" % (cabeza[0], n, len(trozos))]
        for t in trozo:
            L += [""] + _tarjeta(t)
        if len(trozos) > 1:
            L += ["", "Página %d de %d · %s" % (n, len(trozos), "toca ➕ Más para seguir" if n < len(trozos) else "fin de la lista")]
        if n == len(trozos) and fuera:
            L.append("… y %s más que no caben aquí." % N._plural(fuera, "caso", "casos"))
        out.append(_unir(L + ["", pie]))
    return out


def paginas(cabeza, hs, pie, titulo="Pendiente en la semana", vacio="✅ Nada pendiente en la semana."):
    """
    Una seccion, en paginas. Arriba, lo que cuenta para el cierre: casos, su
    perdida y lo que hay que vigilar. Lo que espera politica va al final, marcado 🧱 y con su
    propia cuenta. Nada se queda en «... y 25 mas»: se sigue con el boton Más.
    """
    if not hs:
        return [_unir(cabeza + [vacio, "", pie])]
    cuentan = [h for h in hs if not h.get("aislado")]
    cuenta = []
    if cuentan:
        b, a = casos(cuentan)
        cuenta.append("<b>%s</b>: %s" % (titulo, _sev(b, a)))
        rd, vg = perdida(cuentan), a_vigilar(cuentan)
        if rd >= 1:
            cuenta.append("💸 %s de pérdida" % _rd(rd))
        if vg >= 1:
            cuenta.append("👁 %s a vigilar" % _rd(vg))
        if b + a < len(cuentan):
            cuenta.append("<i>%s en %s</i>" % (N._plural(b + a, "caso", "casos"), N._plural(len(cuentan), "renglón", "renglones")))
    else:
        cuenta.append("✅ Nada que cuente para el cierre.")
    n, rde = en_espera(hs)
    if n:
        cuenta.append("🧱 En espera de política: %s%s" % (N._plural(n, "caso", "casos"), " · " + _rd(rde) if rde >= 1 else ""))
    return _paginar(cabeza, cuenta, agrupar(hs), pie)


def _lista(filas, pinta, tope=TOPE_LISTA):
    L = []
    for f in filas[:tope]:
        L += pinta(f)
    if len(filas) > tope:
        L.append("… y %s más." % N._n(len(filas) - tope))
    return L


def _pie(ctx):
    return "<i>Datos: ERP %s · WMS %s</i>" % (_hora(ctx["erp_ts"], ctx["ahora"]), _hora(ctx["wms_ts"], ctx["ahora"]))


def _de(ctx, clave):
    return [h for h in ctx["abiertos"] if h["regla"] in REGLAS_DE[clave]]


def _del_dia(ctx):
    """Los hallazgos que nacieron desde que empezo el dia de operacion y siguen abiertos."""
    inicio = dt.datetime.combine(ctx["dia_op"], dt.time())
    return [h for h in ctx["abiertos"] if h["detectado"] and h["detectado"] > inicio]


def _lineas_de_riesgo(ctx, negrita=False):
    """La perdida, lo que hay que vigilar, lo vencido y lo que espera politica: lo comparten el pulso y el cierre semanal."""
    hs, ant = ctx["abiertos"], ctx.get("anterior") or {}
    L = []
    rd = perdida(hs)
    if rd >= 1 or ant.get("rd"):
        cambio = ""
        if ant.get("rd") is not None and abs(rd - float(ant["rd"])) >= 1:
            cambio = " (%s %s desde las %s)" % ("▲" if rd > float(ant["rd"]) else "▼", _rd(abs(rd - float(ant["rd"]))), _hm(ant["ts"]))
        L.append("💸 %s: <b>%s</b>%s" % ("Pérdida abierta" if negrita else "Pérdida", _rd(rd), cambio))
    vg = a_vigilar(hs)
    if vg >= 1:
        L.append("👁 A vigilar: %s" % _rd(vg))
    v = _vencidos_texto(vencidos(hs))
    if v:
        L.append("⏰ " + v)
    n, rde = en_espera(hs)
    if n:
        L.append("🧱 En espera de política: %s%s" % (N._plural(n, "caso", "casos"), " · " + _rd(rde) if rde >= 1 else ""))
    return L


def _cabecera_semana(ctx):
    """El estado de la semana (de todos los almacenes) y lo abierto, por caso, de la vista; con su dinero."""
    s, f = ctx["semana"], _f(ctx)
    L = ["🚦 <b>Semana %s — %s</b>" % (s["id"][-3:], ESTADO.get(s["estado"], s["estado"]))]
    L.append(("En el %s: " % esc(f["corto"]) if f["alms"] else "") + _criticos(*casos(ctx["abiertos"])))
    return L + _lineas_de_riesgo(ctx)


def _wms_viejo(ctx):
    """True si la ultima instantanea del WMS es de antes de que empezara el dia que se muestra."""
    w = ctx.get("wms_ts")
    return w is None or w.date() < ctx["dia_op"]


def _abiertos(o):
    n = o["conteos_abiertos"]
    desde = o.get("conteos_abiertos_desde")
    return N._plural(n, "abierto", "abiertos") + (", desde el %s" % desde.strftime("%d/%m") if n and desde else "")


def _operacion(ctx):
    """Las cuentas del dia: un dato por renglon. Lo que viene del WMS, si es de anoche, no se da como cero."""
    o, viejo = ctx["ops"], _wms_viejo(ctx)
    envios = N._n(o["envios"]) + (" (%s)" % N._plural(o["envios_abiertos"], "abierto", "abiertos") if o["envios_abiertos"] else "")
    if viejo:
        compras = "📦 Compras: <b>%s</b> en el ERP · WMS ⏳" % N._n(o["compras_erp"])
        conteos = "🔢 Conteos ⏳: <b>%s</b>" % _abiertos(o)
    else:
        compras = "📦 Compras: <b>%s</b> en el ERP · %s en el WMS" % (N._n(o["compras_erp"]), N._n(o["recep_wms"]))
        conteos = "🔢 Conteos: <b>%s · %s</b>" % (N._plural(o["conteos_cerrados"], "cerrado", "cerrados"), _abiertos(o))
    aviso = ["<i>⏳ El WMS llega hasta el %s: lo que se hizo hoy en el WMS todavía no aparece.</i>" % _hora(ctx.get("wms_ts"), ctx["ahora"])] if viejo else []
    return aviso + [compras,
            "🧾 Facturas: <b>%s</b>" % N._n(o["facturas"]),
            "🚚 Envíos de ruta: <b>%s</b>" % envios,
            conteos,
            "⚖️ Ajustes manuales: <b>%s</b>" % (N._n(o["ajustes_docs"]) + (" · RD$ %s" % N._n(round(o["ajustes_rd"])) if o["ajustes_docs"] else "")),
            "🔁 Traslados: <b>%s</b>" % N._n(o["traslados"]),
            "↩️ Devoluciones: <b>%s</b>" % N._n(o["devoluciones"])]


def _titulo_operacion(ctx):
    """Que dia y que horas se estan contando: hoy, de las 00:00 a la hora en que se leyo el ERP."""
    if _es_hoy(ctx):
        erp = ctx.get("erp_ts")
        return "📊 <b>Hoy</b>%s" % (" · de 00:00 a %s" % _hm(erp) if erp and erp.date() == ctx["dia_op"] else "")
    return "📊 <b>Operación del %s</b>" % _dia(ctx["dia_op"])


def _no_laborable(ctx):
    return [] if _es_hoy(ctx) else ["<i>Hoy no es laborable: se muestra el %s.</i>" % _dia(ctx["dia_op"])]


def _movimiento(ctx):
    """Lo que nacio y lo que se resolvio desde el pulso anterior (o desde que empezo el dia)."""
    ant = ctx.get("anterior")
    desde = "las " + _hm(ant["ts"]) if ant else ("que empezó el día" if _es_hoy(ctx) else "el " + _dia(ctx["dia_op"]))
    return "Desde %s: 🆕 %s · ✅ %s" % (desde, N._plural(_n_casos(ctx["nuevos"]), "nuevo", "nuevos"), N._plural(ctx["resueltos"], "resuelto", "resueltos"))


def _nota_de_valoracion(ctx):
    """
    La linea que avisa del cambio de valoracion (dinero.cambio_de_valoracion), mientras toque. Solo en la vista de todos los
    almacenes: el monto que dice es el de la perdida entera, y junto a las cuentas de un solo almacen confundiria.
    """
    return ["", "ℹ️ " + esc(ctx["nota"])] if ctx.get("nota") and not _f(ctx)["alms"] else []


def armar_pulso(ctx):
    """El pulso de media hora, para quien opera: la semana, su dinero y la operacion del dia."""
    a, ant = ctx["ahora"], ctx.get("anterior")
    L = ["🕒 <b>PULSO %s</b> · %s%s" % (_hm(a), _dia(a), _donde(ctx))] + _no_laborable(ctx) + [""] + _cabecera_semana(ctx)
    L.append(_movimiento(ctx))
    if ant and ant.get("b") is not None:
        L.append("<i>A las %s había %s</i>" % (_hm(ant["ts"]), _sev(ant["b"], ant["a"])))
    if ctx.get("aviso"):
        L += ["", "⚠️ <b>OJO:</b> " + esc(ctx["aviso"])]
    L += _nota_de_valoracion(ctx)
    return L + ["", _titulo_operacion(ctx)] + _operacion(ctx) + ["", _pie(ctx), "Toca un tema o un almacén para ver el detalle 👇"]


def _por_tema(hs):
    """La perdida de cada tema (Conteos, Ajustes...), de mayor a menor: [(tema, dinero, casos)]."""
    por = {}
    for c in _casos_por(hs, D.PERDIDA):
        g = por.setdefault(TEMA.get(c["hs"][0]["regla"], c["hs"][0]["regla"]), [0.0, 0])
        g[0] += c["rd"]
        g[1] += 1
    return sorted(((t, g[0], g[1]) for t, g in por.items()), key=lambda x: (-x[1], -x[2], x[0]))


def _semaforo(hs):
    b, a = casos(hs)
    return "🔴" if b else "🟡" if (a or casos_en_espera(hs)) else "🟢"


def _linea_almacen(f, hs):
    """Un almacen en un renglon: su color, sus criticos, su dinero, lo vencido y lo que espera."""
    b, a = casos(hs)
    partes = [N._plural(b, "crítico", "críticos") + (" · 💸 " + _rd(perdida(hs)) if perdida(hs) >= 1 else "")] if b else \
             ["sin críticos" + (" · " + N._plural(a, "observación", "observaciones") if a else "")]
    v = vencidos(hs)
    for i in range(len(v) - 1, -1, -1):
        if v[i]:
            partes.append("%s con %s" % (N._n(v[i]), _mas_de(i + 1)))
            break
    n = casos_en_espera(hs)
    if n:
        partes.append("🧱 %s en espera" % N._n(n))
    return "%s <b>%s</b> · %s" % (_semaforo(hs), esc(f["corto"]), " · ".join(partes))


def _por_almacen(ctx):
    todos = ctx.get("abiertos_todos", ctx["abiertos"])
    return [(f, [h for h in todos if h["almacen"] in set(f["alms"])]) for f in ctx.get("filtros", []) if f["alms"]]


def _bloque_espera(hs):
    """Lo que espera politica, excepcion por excepcion: no cuenta para el semaforo, pero se ve siempre."""
    n, rde = en_espera(hs)
    if not n:
        return []
    L = ["", "🧱 <b>En espera de política</b> (no cuentan para el semáforo)", "%s%s" % (N._plural(n, "caso", "casos"), " · " + _rd(rde) if rde >= 1 else "")]
    por = {}
    for c in lista_casos(hs):
        if c["espera"]:
            g = por.setdefault(c["hs"][0].get("aislado_nombre") or "Sin nombre", [0, 0.0])
            g[0] += 1
            g[1] += c["rd"]
    for nombre, g in sorted(por.items(), key=lambda kv: -kv[1][1]):
        L.append("• %s: %s%s" % (esc(nombre), N._plural(g[0], "caso", "casos"), " · " + _rd(g[1]) if g[1] >= 1 else ""))
    return L


def armar_ejecutivo(ctx, mensaje=False):
    """
    El cierre semanal en una pantalla, para gerencia: estado, dinero en riesgo,
    donde esta, por almacen y lo que espera politica. Es lo que muestra el
    boton Semana; con `mensaje` lleva el encabezado del corte y es lo que se
    manda una o dos veces al dia. No trae el volumen del dia.
    """
    s, f, a, hs = ctx["semana"], _f(ctx), ctx["ahora"], ctx["abiertos"]
    b, o = casos(hs)
    if mensaje:
        L = ["📊 <b>CIERRE SEMANAL</b> · semana %s" % s["id"][-3:], "<i>Corte de las %s · %s</i>" % (_hm(a), _dia(a))]
    else:
        L = ["🚦 <b>SEMANA %s</b> (%s al %s)%s" % (s["id"], s["inicio"], s["fin"], _donde(ctx))]
    L += _no_laborable(ctx) + ["", "🚦 Estado: <b>%s</b>" % ESTADO.get(s["estado"], s["estado"])]
    if f["alms"]:
        L.append("<i>El estado es de toda la semana; las cuentas, del %s.</i>" % esc(f["corto"]))
    riesgo = _lineas_de_riesgo(ctx, negrita=True)
    L += [l for l in riesgo if l.startswith("💸")] or ["💸 Pérdida abierta: <b>RD$ 0</b>"]
    L += [l for l in riesgo if l.startswith("👁")]
    L.append("🔴 Casos críticos: <b>%s</b>" % N._n(b))
    L += [l for l in riesgo if l.startswith("⏰")]
    L.append("🟡 Observaciones: <b>%s</b>" % N._n(o))
    L.append(_movimiento(ctx))
    if ctx.get("aviso"):
        L += ["", "⚠️ <b>OJO:</b> " + esc(ctx["aviso"])]
    L += _nota_de_valoracion(ctx)
    total = perdida(hs)
    if total >= 1:
        L += ["", "🔍 <b>De dónde sale la pérdida</b>"]
        tema, rd, n = _por_tema(hs)[0]
        L.append("• %d%% de la pérdida está en %s (%s)" % (round(rd / total * 100), esc(tema), N._plural(n, "caso", "casos")))
        mayor = max(_casos_por(hs, D.PERDIDA), key=lambda c: c["rd"])
        h0 = mayor["hs"][0]
        L.append("• El caso mayor: %s%s · %s" % (esc(_nombre_caso(mayor)),
                                                  " (alm %s)" % h0["almacen"] if h0.get("almacen") and not f["alms"] else "", _rd(mayor["rd"])))
    if not f["alms"] and _por_almacen(ctx):
        L += ["", "🏬 <b>Por almacén</b>"] + [_linea_almacen(fa, ha) for fa, ha in _por_almacen(ctx)]
    L += _bloque_espera(hs)
    if not f["alms"] and (s.get("heredados_b") or s.get("heredados_a")):
        L += ["", "<i>Aparte, heredados del día uno (renglones): %s</i>" % _sev(s["heredados_b"], s["heredados_a"])]
    return L + ["", _pie(ctx)] + (["Toca un tema o un almacén para ver el detalle 👇"] if mensaje else [])


def armar_escalamiento(ctx, nivel, cs):
    """La alerta de un umbral cumplido: los casos criticos que llevan mas de 48 o 72 horas habiles abiertos."""
    horas = UMBRALES[min(nivel, len(UMBRALES)) - 1]
    cs = sorted(cs, key=lambda c: -prioridad(c))
    L = ["🚨 <b>ESCALAMIENTO · más de %d horas hábiles</b>" % horas,
         "%s y %s la semana sin cerrar." % (N._plural(len(cs), "caso crítico sigue abierto", "casos críticos siguen abiertos"),
                                             "deja" if len(cs) == 1 else "dejan")]
    rd = sum(c["rd"] for c in cs)
    if rd >= 1:
        L.append("💰 %s" % _rd(rd))
    for c in cs[:POR_PAGINA]:
        L += [""] + _tarjeta(c)
    if len(cs) > POR_PAGINA:
        L += ["", "… y %s más: botón 💰 Top riesgo." % N._n(len(cs) - POR_PAGINA)]
    return L + ["", _pie(ctx)]


# La cabeza de cada seccion: el titulo (primer renglon) y lo del dia. Lo
# pendiente lo pone paginas().

def cab_compras(ctx):
    d, o = ctx["det"], ctx["ops"]
    todos = not _f(ctx)["alms"]
    L = ["📦 <b>ENTRADAS POR COMPRAS</b> · %s%s" % (_dia(ctx["dia_op"]), _donde(ctx)), "",
         "<b>%s en el ERP</b>: %s" % (_rotulo(ctx), N._plural(o["compras_erp"], "entrada", "entradas"))]
    L += _lista(d["entradas_erp"], lambda e: ["• <b>%s</b> %s%s" % (esc(e["doc"]), esc(e["proveedor"][:34]), " · alm %s" % e["almacen"] if todos and e.get("almacen") else ""),
                                              "   factura %s · %s · %s uds" % (esc(e["factura"] or "s/n"), N._plural(e["renglones"], "renglón", "renglones"), _q(e["cantidad"]))])
    if _wms_viejo(ctx):
        L += ["", "<b>%s en el WMS</b>: ⏳ el WMS llega hasta el %s; lo de hoy todavía no aparece." % (_rotulo(ctx), _hora(ctx.get("wms_ts"), ctx["ahora"]))]
    else:
        L += ["", "<b>%s en el WMS</b>: %s" % (_rotulo(ctx), N._plural(o["recep_wms"], "recepción", "recepciones"))]
    L += _lista(d["recepciones_wms"], lambda r: ["• <b>%s</b> — %s%s" % (esc(r["proveedor"][:34] or r["id"]), esc(r["estado"]),
                                                                          " · alm %s" % r["almacen"] if todos and r.get("almacen") else ""),
                                                 "   %s · %s · %s" % (N._plural(r["lineas"], "línea", "líneas"),
                                                                      "✅ confirmada por Logística" if r["confirmada"] else "⏳ sin confirmar por Logística",
                                                                      "✅ con entrada del ERP" if r["entrada"] else "⏳ sin entrada del ERP")])
    return L + [""]


def cab_ventas(ctx):
    o = ctx["ops"]
    return ["🧾 <b>VENTAS Y DESPACHO</b> · %s%s" % (_dia(ctx["dia_op"]), _donde(ctx)), "", "<b>%s</b>" % _rotulo(ctx),
            "Facturas: <b>%s</b>" % N._n(o["facturas"]),
            "Envíos de ruta: <b>%s</b>%s · %s" % (N._n(o["envios"]), " (%s)" % N._plural(o["envios_abiertos"], "abierto", "abiertos") if o["envios_abiertos"] else "",
                                                  N._plural(o["envios_docs"], "documento", "documentos")),
            "Packing: <b>%s</b>" % N._plural(o["packing_lineas"], "línea cargada", "líneas cargadas"),
            "   %s sin factura · %s facturadas de más" % (("🔴 " if o["packing_sin_factura"] else "✅ ") + N._n(o["packing_sin_factura"]), N._n(o["packing_de_mas"])),
            "Devoluciones: <b>%s</b>%s" % (N._n(o["devoluciones"]), " · RD$ %s" % N._n(round(o["devoluciones_rd"])) if o["devoluciones"] else ""), ""]


def cab_ajustes(ctx):
    o = ctx["ops"]
    L = ["⚖️ <b>AJUSTES MANUALES</b> · %s%s" % (_dia(ctx["dia_op"]), _donde(ctx)), "",
         "<b>%s</b>: %s%s" % (_rotulo(ctx), N._plural(o["ajustes_docs"], "documento", "documentos"),
                              " · RD$ %s" % N._n(round(o["ajustes_rd"])) if o["ajustes_docs"] else "")]

    def pinta(a):
        r = ["• <b>%s</b> · alm %s · RD$ %s" % (esc(a["doc"]), esc(a["almacen"]), N._n(round(a["rd"]))),
             "   %s · %s" % (esc(a["clase"].capitalize()), N._plural(a["renglones"], "renglón", "renglones"))]
        return r + (["   «%s»" % esc(_corto(a["observacion"], 90))] if a["observacion"] else ["   ⚠️ sin observación"])
    return L + _lista(ctx["det"]["ajustes"], pinta) + [""]


def cab_conteos(ctx):
    o = ctx["ops"]
    L = ["🔢 <b>CONTEOS</b> · %s%s" % (_dia(ctx["dia_op"]), _donde(ctx)), ""]
    if _wms_viejo(ctx):
        L += ["⏳ El WMS llega hasta el %s: los conteos de hoy todavía no aparecen." % _hora(ctx.get("wms_ts"), ctx["ahora"]),
              "<b>Abiertos a esa hora</b>: %s" % _abiertos(o)]
    else:
        L.append("<b>%s</b>: %s · %s" % (_rotulo(ctx), N._plural(o["conteos_cerrados"], "cerrado", "cerrados"), _abiertos(o)))

    def pinta(c):
        if c["en_curso"]:
            cuando = "desde el %s" % c["desde"].strftime("%d/%m") if c.get("desde") and c["desde"] < ctx["dia_op"] else "de hoy"
            estado = "⏳ %s %s" % (c["estado"], cuando)
        else:
            estado = c["estado"]
        return ["• <b>%s</b> · alm %s" % (esc(c["id"]), esc(c["almacen"])),
                "   %s · %s · %s" % (esc(estado), N._plural(c["lineas"], "línea", "líneas"),
                                     "%s con diferencia" % N._n(c["con_dif"]) if c["con_dif"] else "sin diferencias")]
    return L + _lista(ctx["det"]["conteos"], pinta) + [""]


def cab_traslados(ctx):
    L = ["🔁 <b>TRASLADOS</b> · %s%s" % (_dia(ctx["dia_op"]), _donde(ctx)), "",
         "<b>%s</b>: %s" % (_rotulo(ctx), N._plural(ctx["ops"]["traslados"], "documento", "documentos"))]
    return L + _lista(ctx["det"]["traslados"], lambda t: ["• %s: <b>%s</b>" % (esc(t["clase"].capitalize()), N._n(t["docs"]))]) + [""]


def cab_extranos(ctx):
    L = ["⚠️ <b>MOVIMIENTOS EXTRAÑOS</b> · %s%s" % (_dia(ctx["dia_op"]), _donde(ctx)), "",
         "Saldos negativos o descuadrados, fracciones imposibles, documentos abiertos, préstamos viejos y registros retrodatados.", ""]
    por = {}
    for h in _de(ctx, "extranos"):
        por[h["regla"]] = por.get(h["regla"], 0) + 1
    return L + (["• %s: <b>%s</b>" % (esc(ctx["reglas"].get(r, r)), N._n(n)) for r, n in sorted(por.items())] + [""] if por else [])


def cab_nuevos(ctx):
    return ["🆕 <b>HALLAZGOS NUEVOS</b> · %s%s" % ("hoy, " + _dia(ctx["dia_op"]) if _es_hoy(ctx) else "desde el " + _dia(ctx["dia_op"]), _donde(ctx)), ""]


CABEZAS = {"compras": cab_compras, "ventas": cab_ventas, "ajustes": cab_ajustes, "conteos": cab_conteos, "traslados": cab_traslados,
           "extranos": cab_extranos, "nuevos": cab_nuevos}


def sec_top(ctx):
    """Lo que mas pesa: la perdida (critica u observacion) y lo critico que hay que vigilar, de mayor a menor monto, de cinco en cinco."""
    hs = ctx["abiertos"]
    cs = sorted(_casos_por(hs, D.PERDIDA) + [c for c in _casos_por(hs, D.VIGILAR) if c["sev"] == "B"], key=lambda c: (-c["rd"], c["hs"][0]["codigo"]))
    cabeza = ["💰 <b>LO QUE MÁS PESA</b> · semana %s%s" % (ctx["semana"]["id"][-3:], _donde(ctx)), ""]
    if not cs:
        return [_unir(cabeza + ["✅ No hay pérdida abierta ni casos críticos que vigilar.", "", _pie(ctx)])]
    cuenta = ["💸 %s de pérdida · 👁 %s a vigilar, de mayor a menor" % (_rd(perdida(hs)), _rd(sum(c["rd"] for c in cs if c["hs"][0].get("naturaleza") == D.VIGILAR)))]
    return _paginar(cabeza, cuenta, cs, _pie(ctx))


def sec_almacenes(ctx):
    """Cada almacen con lo suyo. Es la misma en todas las vistas: sirve para comparar."""
    L = ["🏬 <b>POR ALMACÉN</b> · semana %s" % ctx["semana"]["id"][-3:], ""]
    for f, hs in _por_almacen(ctx):
        b, a = casos(hs)
        L.append("%s <b>%s</b>" % (_semaforo(hs), esc(f["nombre"])))
        L.append("   " + _criticos(b, a))
        if perdida(hs) >= 1:
            L.append("   💸 %s de pérdida" % _rd(perdida(hs)))
            tema, rd, _ = _por_tema(hs)[0]
            L.append("   Más pérdida en: %s (%s)" % (esc(tema), _rd(rd)))
        if a_vigilar(hs) >= 1:
            L.append("   👁 %s a vigilar" % _rd(a_vigilar(hs)))
        v = _vencidos_texto(vencidos(hs))
        if v:
            L.append("   ⏰ " + v)
        n, rde = en_espera(hs)
        if n:
            L.append("   🧱 %s en espera de política%s" % (N._plural(n, "caso", "casos"), " · " + _rd(rde) if rde >= 1 else ""))
        L.append("")
    return L + ["Toca un almacén abajo para ver su detalle.", _pie(ctx)]


def sec_tipos(ctx):
    """
    Lo abierto por tipo de hallazgo: el estado que la regla le dio. Es lo que el
    sistema DETECTO, no la causa: la causa la pone quien lo resuelve.
    """
    L = ["📋 <b>POR TIPO DE HALLAZGO</b> · semana %s%s" % (ctx["semana"]["id"][-3:], _donde(ctx)),
         "<i>Lo que el sistema detectó. El porqué lo pone quien lo resuelve.</i>", ""]
    por = {}
    for c in lista_casos(ctx["abiertos"]):
        h = c["hs"][0]
        g = por.setdefault((2 if c["espera"] else 0 if c["sev"] == "B" else 1, h.get("tipo") or h["regla"], h["regla"]), [0, 0.0, 0])
        g[0] += 1
        g[1] += c["rd"]
        g[2] += len(c["hs"])
    if not por:
        return L + ["✅ No queda nada abierto.", "", _pie(ctx)]
    for (orden, tipo, regla), g in sorted(por.items(), key=lambda kv: (kv[0][0], -kv[1][1], -kv[1][0], kv[0][1])):
        L.append("%s <b>%s</b> · %s" % ("🔴🟡🧱"[orden], esc(_tipo(tipo)), esc(TEMA.get(regla, regla))))
        L.append("   %s%s%s" % (N._plural(g[0], "caso", "casos"), " · " + _rd(g[1]) if g[1] >= 1 else "",
                               " · %s renglones" % N._n(g[2]) if g[2] > g[0] else ""))
    return L + ["", _pie(ctx)]


def secciones(ctx):
    """
    Lo que el bot puede contestar para UNA vista (todos, o un almacen): {clave:
    HTML de Telegram}. «resumen» es el pulso (el boton Inicio); «semana», el
    cierre semanal; «compras» es la primera pagina de ese boton y «compras#2»...
    las siguientes.
    """
    p = {"resumen": _unir(armar_pulso(ctx)), "semana": _unir(armar_ejecutivo(ctx)), "almacenes": _unir(sec_almacenes(ctx)),
         "tipos": _unir(sec_tipos(ctx))}
    pie = _pie(ctx)
    porciones = {"top": sec_top(ctx)}
    for clave, cabeza in CABEZAS.items():
        if clave == "nuevos":
            porciones[clave] = paginas(cabeza(ctx), _del_dia(ctx), pie, "Nacieron y siguen abiertos", "✅ No ha nacido ningún hallazgo.")
        else:
            porciones[clave] = paginas(cabeza(ctx), _de(ctx, clave), pie)
    for clave, pags in porciones.items():
        for n, pagina in enumerate(pags, 1):
            p[clave if n == 1 else "%s#%d" % (clave, n)] = pagina
    return p


def paquete(vistas):
    """Todas las vistas juntas, con el almacen delante: «todos/compras», «a203/compras#2»..."""
    p = {}
    for c in vistas:
        for k, v in secciones(c).items():
            p["%s/%s" % (_f(c)["clave"], k)] = v
    return p


def plano(html):
    """El mensaje sin etiquetas: para la consola y para aud.pulso."""
    return _html.unescape(ETIQUETAS_HTML.sub("", html))


def contexto(cur, ahora, aviso=None, dia=False, fecha=None):
    """Todo lo que los mensajes necesitan, de todos los almacenes, leido de la base de una vez."""
    cargar_pesos(cur)
    dia_op = fecha or dia_operativo(cur, ahora.date())
    inicio = dt.datetime.combine(dia_op, dt.time())
    semana = N.semana_actual(cur, ahora.date())
    ant = None if dia else cur.execute("""SELECT TOP 1 ts, casos_b, casos_a, rd_perdida FROM aud.pulso
                                          WHERE tipo = 'pulso' AND enviado = 1 AND ts >= ? ORDER BY ts DESC""",
                                       dt.datetime.combine(ahora.date(), dt.time())).fetchone()
    # b/a son None en los pulsos de antes de contar por caso, y rd en los de antes del dinero: no se compara lo que no es comparable.
    anterior = {"ts": ant[0], "b": ant[1], "a": ant[2], "rd": ant[3]} if ant else None
    desde = anterior["ts"] if anterior else inicio
    abiertos = anotar_naturaleza(cur, hallazgos_abiertos(cur, semana["id"]))
    resueltos = resueltos_desde(cur, desde)
    erp_ts, wms_ts = edades(cur)
    # 25/11/2026: la linea que avisa del cambio de valoracion, hasta que sale el primer gerencial del dia posterior al cambio.
    cambio = D.cambio_de_valoracion(cur)
    nota = None
    if cambio:
        # Cuanto cambian la perdida abierta y el valor del inventario solo por el costo: lo de hoy contra lo mismo al kardex.
        inv_antes, inv_ahora = sum(D.valor_inventario(cur, N.R.costo_kardex)[1].values()), sum(D.valor_inventario(cur)[1].values())
        nota = D.texto_del_cambio(cambio, perdida_al_kardex(cur, abiertos), perdida(abiertos), inv_antes, inv_ahora)
    return {"ahora": ahora, "dia_op": dia_op, "filtro": TODOS, "filtros": filtros(cur), "semana": semana, "anterior": anterior, "nota": nota,
            "ops": operacion_del_dia(cur, dia_op), "det": detalle_del_dia(cur, dia_op), "abiertos": abiertos, "abiertos_todos": abiertos,
            "nuevos": [h for h in abiertos if h["detectado"] and h["detectado"] > desde], "resueltos": _n_casos(resueltos),
            # Las vistas por almacen no comparan contra el pulso anterior: cuentan desde que empezo el dia.
            "nuevos_dia": [h for h in abiertos if h["detectado"] and h["detectado"] > inicio],
            "resueltos_dia_alms": resueltos if desde == inicio else resueltos_desde(cur, inicio),
            "reglas": nombres_de_reglas(cur), "erp_ts": erp_ts, "wms_ts": wms_ts, "aviso": aviso}


def vista(cur, base, f):
    """La vista de un almacen: las cuentas del dia se leen filtradas; los hallazgos se filtran de los de la base."""
    if not f["alms"]:
        return base
    en = set(f["alms"])
    c = dict(base)
    # El «a las 9:00 habia...» es de todos los almacenes: en la vista de uno no se
    # compara, y nuevos y resueltos se cuentan desde que empezo el dia.
    c.update(filtro=f, anterior=None, ops=operacion_del_dia(cur, base["dia_op"], f["alms"]), det=detalle_del_dia(cur, base["dia_op"], f["alms"]),
             abiertos=[h for h in base["abiertos"] if h["almacen"] in en], nuevos=[h for h in base["nuevos_dia"] if h["almacen"] in en],
             resueltos=_n_casos([r for r in base["resueltos_dia_alms"] if r["almacen"] in en]))
    return c


def _si(valor):
    """Un parametro de encendido y apagado: «0», «no» o «false» lo apagan."""
    return str(valor).strip().lower() not in ("", "0", "no", "false")


def toca_ejecutivo(cur, ahora):
    """
    True si esta vuelta cae en una de las horas del cierre semanal
    (ejecutivo.horas, «12:00»: la media hora que empieza ahi) y en esa media
    hora todavia no se ha mandado. El de las 18:10 lo manda su propia tarea
    (ciclo.py --dia).
    """
    horas = [x.strip() for x in str(N.R.parametro(cur, "ejecutivo.horas", "12:00")).split(",") if x.strip()]
    ranura = ahora.replace(minute=ahora.minute // 30 * 30, second=0, microsecond=0)
    if ranura.strftime("%H:%M") not in horas:
        return False
    return not cur.execute("SELECT COUNT(*) FROM aud.pulso WHERE tipo = 'dia' AND enviado = 1 AND ts >= ?", ranura).fetchone()[0]


def por_escalar(cur, abiertos, desde_nivel=2):
    """
    {nivel: [casos]} que toca avisar: los casos criticos que cuentan, en el
    nivel que tienen AHORA (2 = mas de 48 horas habiles, 3 = mas de 72), si
    alguno de sus hallazgos no se ha avisado todavia en ese nivel. Un caso que
    llego a 72 sin haberse avisado a las 48 se avisa una vez, a las 72.
    """
    avisados = {(r[0], _s(r[1])) for r in cur.execute("SELECT hallazgo_id, motivo FROM aud.notificacion WHERE motivo LIKE 'escala%'").fetchall()}
    out = {}
    for c in lista_casos(abiertos):
        n = min(c["nivel"], len(UMBRALES))
        if c["sev"] != "B" or c["espera"] or n < max(desde_nivel, 1):
            continue
        if any((h["hallazgo_id"], "escala%d" % n) not in avisados for h in c["hs"]):
            out.setdefault(n, []).append(c)
    return out


def marcar_escalados(cur, cs, nivel, audiencia, ahora):
    """Deja dicho que estos casos ya se avisaron en este nivel (y en los de abajo): no se repite."""
    for c in cs:
        for h in c["hs"]:
            for n in range(1, nivel + 1):
                cur.execute("""IF NOT EXISTS (SELECT 1 FROM aud.notificacion WHERE hallazgo_id = ? AND motivo = ?)
                               INSERT INTO aud.notificacion (hallazgo_id, canal, destinatario, motivo, enviado_ts, estado_envio)
                               VALUES (?, 'n8n', ?, ?, ?, 'enviado')""", h["hallazgo_id"], "escala%d" % n, h["hallazgo_id"], audiencia,
                            "escala%d" % n, ahora)


def main():
    p = argparse.ArgumentParser(description="El pulso de la operacion y el cierre semanal, hacia n8n")
    p.add_argument("--dia", action="store_true", help="el cierre semanal: el resumen ejecutivo, para gerencia")
    p.add_argument("--mostrar", action="store_true", help="solo mostrar el mensaje y sus secciones; no manda ni anota")
    p.add_argument("--almacen", default=None, help="con --mostrar: la vista de un almacen (101, 102, 202, 203)")
    p.add_argument("--fecha", default=None, help="el dia de operacion a mostrar (AAAA-MM-DD); sin el, hoy o el ultimo dia habil")
    p.add_argument("--aviso", default=None, help="una linea que el mensaje lleva arriba (la pone ciclo.py si la carga fallo)")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    if not a.mostrar:
        B.CFG.exigir("avisos", programa="el mensaje del cierre")     # 11/11/2026: sin el flujo de n8n no «manda a nadie» en silencio
    ahora = dt.datetime.now().replace(microsecond=0)
    tipo = "dia" if a.dia else "pulso"
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        cur.execute(ESQUEMA)
        cur.execute(ESQUEMA_CASOS)
        base = contexto(cur, ahora, a.aviso, a.dia, dt.date.fromisoformat(a.fecha) if a.fecha else None)
        fs = base["filtros"]
        vistas = [vista(cur, base, f) for f in fs]
        pkg = paquete(vistas)
        semana = base["semana"]
        mensaje = _unir(armar_ejecutivo(base, mensaje=True)) if a.dia else pkg["todos/resumen"]
        texto = plano(mensaje)
        desde_nivel = int(N.R.parametro(cur, "escalamiento.avisar_desde_nivel", 2))
        escalar = por_escalar(cur, base["abiertos"], desde_nivel) if desde_nivel else {}
        if a.mostrar:
            f = next((x for x in fs if a.almacen and x["alms"] and int(a.almacen) in x["alms"]), TODOS)
            pre = f["clave"] + "/"
            print(texto if a.dia else plano(pkg[pre + "resumen"]))
            for clave, etiqueta in MENU:
                if clave in ("mas", "resumen"):
                    continue
                n = 1 + sum(1 for k in pkg if k.startswith(pre + clave + "#"))
                print("\n" + "─" * 30 + " botón %s (%s, %d caracteres)\n" % (etiqueta, N._plural(n, "página", "páginas"), len(pkg[pre + clave]))
                      + plano(pkg[pre + clave]))
            for nivel, cs in sorted(escalar.items()):
                print("\n" + "─" * 30 + " alerta de escalamiento, nivel %d (%s)\n" % (nivel, AUDIENCIA_DE_NIVEL.get(nivel, "gerencia"))
                      + plano(_unir(armar_escalamiento(base, nivel, cs))))
            con.rollback()
            print("\n(solo se mostró · %d páginas en %d vistas)" % (len(pkg), len(vistas)))
            return 0
        print(texto)
        # pulso.enviar = 0 (desde el 06/10/2026): el pulso no se manda. La vuelta sigue cada media hora y a n8n
        # solo se le deja el paquete, sin mensaje, para que el bot conteste con datos al dia a quien le escriba.
        # cierre.mensaje = 0: tampoco el texto del cierre de las 18:10; ese dia sale en PDF (entrega.py).
        silencio = ((not a.dia and not _si(N.R.parametro(cur, "pulso.enviar", "1")))
                    or (a.dia and not _si(N.R.parametro(cur, "cierre.mensaje", "1"))))
        pend = N.pendientes(cur) if a.dia and not silencio else []
        if silencio:
            cuerpo = {"tipo": "paquete", "generado": ahora.isoformat(sep=" "), "secciones": pkg,
                      "filtros": [{"clave": f["clave"], "corto": f["corto"]} for f in fs]}
        else:
            cuerpo = {"tipo": "ejecutivo" if a.dia else "pulso", "audiencia": "gerencia" if a.dia else "operacion",
                      "generado": ahora.isoformat(sep=" "), "semana": semana, "operacion": base["ops"], "nuevos": len(base["nuevos"]),
                      "resueltos": base["resueltos"], "perdida": round(perdida(base["abiertos"]), 2), "a_vigilar": round(a_vigilar(base["abiertos"]), 2),
                      "telegram": mensaje, "secciones": pkg,
                      "filtros": [{"clave": f["clave"], "corto": f["corto"]} for f in fs], "texto": texto}
        url, token = os.getenv("N8N_CIERRE_WEBHOOK", "").strip(), os.getenv("N8N_CIERRE_TOKEN", "").strip()
        ok, que = N.enviar(url, token, cuerpo) if url else (False, "sin N8N_CIERRE_WEBHOOK en .env")
        cb, ca = casos(base["abiertos"])
        cur.execute("""INSERT INTO aud.pulso (tipo, ts, semana_id, bloqueantes, advertencias, nuevos, resueltos, enviado, texto, casos_b, casos_a,
                                              rd_perdida, rd_vigilar)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", "paquete" if silencio else tipo, ahora, semana["id"], semana["bloqueantes"],
                    semana["advertencias"], _n_casos(base["nuevos"]), base["resueltos"], 1 if ok else 0, texto, cb, ca,
                    round(perdida(base["abiertos"]), 2), round(a_vigilar(base["abiertos"]), 2))
        if ok:
            for h in pend:      # solo el cierre semanal: lo que ya salio no vuelve a salir como pendiente
                cur.execute("""INSERT INTO aud.notificacion (hallazgo_id, canal, destinatario, motivo, enviado_ts, estado_envio)
                               VALUES (?, 'n8n', 'telegram', 'nace', ?, 'enviado')""", h["hallazgo_id"], ahora)
        con.commit()
        if silencio:
            print("\n" + ("pulso apagado: solo el paquete, sin mensaje (%s, %d páginas)" % (que, len(pkg)) if ok
                          else "n8n no recibió el paquete (%s)" % que))
        else:
            print("\n" + ("enviado a n8n (%s, %d páginas)" % (que, len(pkg)) if ok else "n8n no lo recibió (%s): queda anotado como no enviado" % que))
        # El escalamiento: un mensaje por nivel, a su audiencia. Solo se marca lo que n8n recibio: lo demas se reintenta.
        for nivel, cs in sorted(escalar.items()) if ok else []:
            audiencia = AUDIENCIA_DE_NIVEL.get(nivel, "gerencia")
            alerta = _unir(armar_escalamiento(base, nivel, cs))
            ok_e, que_e = N.enviar(url, token, {"tipo": "escalamiento", "audiencia": audiencia, "nivel": nivel, "generado": ahora.isoformat(sep=" "),
                                                "telegram": alerta, "texto": plano(alerta)})
            if ok_e:
                marcar_escalados(cur, cs, nivel, audiencia, ahora)
                con.commit()
            print("escalamiento nivel %d (%s): %s · %s" % (nivel, audiencia, N._plural(len(cs), "caso", "casos"),
                                                          "enviado" if ok_e else "n8n no lo recibió (%s)" % que_e))
        # El cierre semanal del corte: en la vuelta de las horas de ejecutivo.horas, ademas del pulso.
        if ok and not a.dia and not silencio and toca_ejecutivo(cur, ahora):
            del_dia = dict(base, anterior=None, nuevos=base["nuevos_dia"], resueltos=_n_casos(base["resueltos_dia_alms"]))
            corte = _unir(armar_ejecutivo(del_dia, mensaje=True))
            ok_c, que_c = N.enviar(url, token, {"tipo": "ejecutivo", "audiencia": "gerencia", "generado": ahora.isoformat(sep=" "),
                                                "perdida": round(perdida(base["abiertos"]), 2), "telegram": corte, "texto": plano(corte)})
            cur.execute("""INSERT INTO aud.pulso (tipo, ts, semana_id, bloqueantes, advertencias, nuevos, resueltos, enviado, texto, casos_b, casos_a,
                                                  rd_perdida, rd_vigilar)
                           VALUES ('dia', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", ahora, semana["id"], semana["bloqueantes"], semana["advertencias"],
                        _n_casos(del_dia["nuevos"]), del_dia["resueltos"], 1 if ok_c else 0, plano(corte), cb, ca,
                        round(perdida(base["abiertos"]), 2), round(a_vigilar(base["abiertos"]), 2))
            con.commit()
            print("cierre semanal del corte de las %s: %s" % (_hm(ahora), "enviado" if ok_c else "n8n no lo recibió (%s)" % que_c))
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
