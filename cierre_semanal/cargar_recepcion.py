# -*- coding: utf-8 -*-
"""
cargar_recepcion.py - Las vistas aud de la base Recepcion (el servicio de
recepcion) a mod.fct_rec_* (etapa 6, F1). Un lote mas del cierre.

    python cargar_recepcion.py            la carga (la hace cargar.py --diario en cada vuelta)
    python cargar_recepcion.py --dias 90  con otra ventana

COMO LEE

    Por lector_recepcion.py: solo SELECT, solo vistas aud, con el seguro. El
    cierre nunca nombra las tablas del servicio; solo sus vistas.

    Incremental por fecha: de cada vista se relee la ventana de los ultimos
    recepcion.dias_ventana dias (45) por su fecha (la REC por creada_en, el
    conteo por creado_en...) MAS todo lo que siga abierto de cualquier fecha
    (una REC sin recibir o recibida sin entrada ligada, un conteo sin cerrar,
    una diferencia sin decidir...) MAS lo que el cierre tenia por abierto y ya
    salio de la ventana: asi una REC vieja que se cierra hoy se ve cerrada, y
    no se queda abierta para siempre en el cierre. Las lineas y las lineas de
    conteo van con su REC o su conteo. Los usuarios, enteros (son pocos).

COMO ESCRIBE

    Cada vista es un lote en ctl.extraccion (fuente RECEPCION) y cada fila de
    mod lleva el extraccion_id del lote que la inserto o la cambio por ultima
    vez. La fila se actualiza EN SU LUGAR por su llave (MERGE): una REC que
    pasa de «Llegada contada» a «Recibida» es la misma fila. Con su huella: si
    no cambio nada, no se toca; dos cargas seguidas no cambian ni una fila.
    Lo que desaparece del origen (dentro de lo que se leyo) se marca con
    borrado_en_origen_ts; nada se borra.

    Las fechas: hora local sin zona (lector_recepcion.a_local). El dinero, en
    columnas rd_*.

    Cada lote guarda tambien la ultima lectura del SIC: la del propio cierre
    (sic_cierre_ts: compras y kardex, la mas vieja) y la del servicio
    (sic_servicio_ts: entrada_erp_revisado). Las reglas de F2 no juzgan lo
    posterior a la mas vieja de las dos.
"""
import argparse
import datetime as dt
import decimal
import hashlib
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))

import base as B                    # noqa: E402
import lector_recepcion as L        # noqa: E402

DIAS_VENTANA = 45
TROZO = 500           # llaves por consulta (SQL Server admite 2,100 parametros)


def C(origen, tipo, destino=None):
    """Una columna: origen en la vista (o expresion), su tipo (t, dt, d, n, i, bi, b) y su nombre en mod."""
    return (origen, destino or origen, tipo)


class Vista:
    def __init__(self, nombre, tabla, llave, columnas, fecha=None, fecha_texto=False, abierto=None, filtro=None, padre=None,
                 padre_col=None, relectura=None, completa=False):
        self.nombre, self.tabla, self.llave, self.columnas = nombre, tabla, list(llave), list(columnas)
        self.fecha, self.fecha_texto, self.abierto, self.filtro = fecha, fecha_texto, abierto, filtro
        self.padre, self.padre_col, self.completa = padre, padre_col, completa
        self.relectura = relectura or (self.llave[0] if len(self.llave) == 1 else None)

    @property
    def destinos(self):
        return [d for _, d, _ in self.columnas]

    def expresion(self, origen, destino):
        return origen if origen == destino else "%s AS %s" % (origen, destino)


ABIERTA_REC = "estado NOT IN ('Recibida', 'Cancelada') OR (estado = 'Recibida' AND ISNULL(entrada_erp, '') <> 'ligada')"

VISTAS = [
    Vista("recepciones", "mod.fct_rec_recepcion", ["rec_id"], [
        C("rec_id", "t"), C("turno_id", "t"), C("viaje_id", "t"), C("almacen", "t"), C("proveedor_id", "t"), C("proveedor_nombre", "t"),
        C("proveedor_rnc", "t"), C("factura", "t"), C("estado", "t"), C("referencia", "t"), C("creada_en", "dt"), C("creada_por", "t"),
        C("encargado_id", "t"), C("placa", "t"), C("hora_llegada", "dt"), C("hora_salida", "dt"), C("salida_origen", "t"),
        C("llegada_iniciada_en", "dt"), C("llegada_contada_en", "dt"), C("llegada_contada_por", "t"), C("recibida_en", "dt"), C("recibida_por", "t"),
        C("cerrada_en", "dt"), C("cancelada_motivo", "t"), C("cancelada_por", "t"), C("entrada_erp", "t"), C("entrada_erp_id", "i"),
        C("entrada_erp_base", "t"), C("entrada_erp_fecha", "d"), C("entrada_erp_factura", "t"), C("entrada_erp_fuente", "t"), C("entrada_erp_en", "dt"),
        C("entrada_avisada_en", "dt"), C("productos", "i"), C("no_esperados", "i"), C("entrega_tipo", "t"), C("entrega_faltantes", "i"),
        C("entrega_sobrantes", "i"), C("entrega_confirmada_por", "t"), C("confirmar_delegado_a", "t"), C("confirmar_delegado_en", "dt"),
        C("confirmar_delegado_motivo", "t"), C("entrega_sin_firma", "b"), C("entrega_testigo_id", "t"), C("entrega_testigo_confirmado_en", "dt"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="creada_en", abierto=ABIERTA_REC),
    Vista("lineas", "mod.fct_rec_linea", ["linea_id"], [
        C("linea_id", "t"), C("rec_id", "t"), C("almacen", "t"), C("orden", "i"), C("master_id", "t"), C("descripcion", "t"), C("umb", "t"),
        C("esperado", "n"), C("vino", "b"), C("no_esperado", "b"), C("autorizacion", "t"), C("autorizado_por", "t"), C("autorizado_en", "dt"),
        C("recibido", "n"), C("averiado", "n"), C("sobrante", "n"), C("sobrante_tipo", "t"), C("recibido_por", "t"), C("recibido_en", "dt"),
        C("costo_oc", "n", "rd_costo_oc"), C("comentario", "t"), C("falta", "n"), C("falta_rd", "n", "rd_falta"), C("averiado_rd", "n", "rd_averiado"),
        C("ocs", "t"), C("devuelto", "n"), C("devuelto_motivo", "t"), C("devuelto_nota", "t"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        padre="recepciones", padre_col="rec_id"),
    Vista("lineas_oc", "mod.fct_rec_linea_oc", ["linea_id", "orden_oc"], [
        C("linea_id", "t"), C("orden_oc", "t"), C("rec_id", "t"), C("master_id", "t"), C("fecha_oc", "d"), C("pendiente_sic", "n"),
        C("esperado", "n"), C("recibido", "n"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        padre="recepciones", padre_col="rec_id"),
    Vista("conteos", "mod.fct_rec_conteo", ["conteo_id"], [
        C("conteo_id", "t"), C("rec_id", "t"), C("tipo", "t"), C("numero", "i"), C("padre_id", "t"), C("almacen", "t"), C("estado", "t"),
        C("provisional", "b"), C("viaje_id", "t"), C("asignado_a", "t"), C("tomado_en", "dt"), C("iniciado_en", "dt"), C("finalizado_en", "dt"),
        C("cerrado_en", "dt"), C("motivo_cierre", "t"), C("referencia_sic", "t"), C("cerrado_por", "t"), C("contado_por", "t"), C("creado_en", "dt"),
        C("creado_por", "t"), C("confirmado_en", "dt"), C("descartado_motivo", "t"), C("heredado_de", "t"), C("heredado_por", "t"),
        C("productos", "i"), C("impacto_rd", "n", "rd_impacto"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="creado_en", abierto="estado NOT IN ('Cerrado', 'Cerrado con ajuste', 'Cancelado', 'Confirmado')"),
    Vista("conteo_lineas", "mod.fct_rec_conteo_linea", ["conteo_id", "master_id"], [
        C("conteo_id", "t"), C("master_id", "t"), C("rec_id", "t"), C("conteo_tipo", "t"), C("conteo_numero", "i"), C("almacen", "t"),
        C("detalle_id", "t"), C("linea_id", "t"), C("orden", "i"), C("descripcion", "t"), C("umb", "t"), C("stock_foto", "n"),
        C("costo_foto", "n", "rd_costo_foto"), C("foto_en", "dt"), C("recibido_sin_sic", "n"), C("fisico_total", "n"), C("diferencia", "n"),
        C("impacto_rd", "n", "rd_impacto"), C("contado_por", "t"), C("contado_en", "dt"), C("estado_linea", "t"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        padre="conteos", padre_col="conteo_id"),
    Vista("diferencias", "mod.fct_rec_diferencia", ["dif_id"], [
        C("dif_id", "t"), C("rec_id", "t"), C("almacen", "t"), C("master_id", "t"), C("conteo_id", "t"), C("cantidad", "n"),
        C("impacto_rd", "n", "rd_impacto"), C("motivo_id", "t"), C("motivo_nombre", "t"), C("motivo_texto", "t"), C("salida", "t"), C("estado", "t"),
        C("creada_en", "dt"), C("decidida_por", "t"), C("decidida_en", "dt"), C("proveedor_nombre", "t"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="creada_en", abierto="estado NOT IN ('Menor', 'Ajustada', 'Investigada', 'Cerrada')"),
    Vista("ajustes", "mod.fct_rec_ajuste", ["ajuste_id"], [
        C("ajuste_id", "t"), C("dif_id", "t"), C("rec_id", "t"), C("conteo_id", "t"), C("almacen", "t"), C("master_id", "t"), C("cantidad", "n"),
        C("monto_rd", "n", "rd_monto"), C("requiere_gerencia", "b"), C("estado", "t"), C("propuesto_por", "t"), C("propuesto_en", "dt"),
        C("aprobado_por", "t"), C("aprobado_en", "dt"), C("rechazado_por", "t"), C("rechazado_en", "dt"), C("rechazado_motivo", "t"),
        C("referencia_sic", "t"), C("referencia_por", "t"), C("referencia_en", "dt"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="propuesto_en", abierto="estado NOT IN ('rechazado', 'registrado')"),
    Vista("investigaciones", "mod.fct_rec_investigacion", ["inv_id"], [
        C("inv_id", "t"), C("dif_id", "t"), C("rec_id", "t"), C("conteo_id", "t"), C("almacen", "t"), C("master_id", "t"), C("estado", "t"),
        C("abierta_por", "t"), C("abierta_en", "dt"), C("vence_en", "dt"), C("auditor_id", "t"), C("tomada_en", "dt"), C("cerrada_por", "t"),
        C("cerrada_en", "dt"), C("hallazgo", "t"), C("accion", "t"), C("aviso_previo", "b"), C("aviso_vencida", "b"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="abierta_en", abierto="estado <> 'cerrada'"),
    Vista("correcciones", "mod.fct_rec_correccion", ["version_id"], [
        C("version_id", "i"), C("rec_id", "t"), C("almacen", "t"), C("linea_id", "t"), C("master_id", "t"), C("descripcion", "t"), C("umb", "t"),
        C("version", "i"), C("origen", "t"), C("recibido", "n"), C("averiado", "n"), C("por", "t"), C("en", "dt"), C("reapertura_id", "i"),
        C("motivo", "t"), C("nota", "t"), C("reabierta_por", "t"), C("reabierta_en", "dt"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="en"),
    Vista("turnos", "mod.fct_rec_turno", ["turno_id"], [
        C("turno_id", "t"), C("puerta", "t"), C("almacen", "t"), C("fecha", "d"), C("numero", "i"), C("llegada", "dt"), C("factura", "t"),
        C("estado", "t"), C("proveedor_id", "t"), C("proveedor_nombre", "t"), C("estado_cola", "t"), C("hora_estimada", "dt"),
        C("fuera_de_horario", "b"), C("llamado_en", "dt"), C("atencion_inicio", "dt"), C("atencion_fin", "dt"), C("salida", "dt"),
        C("salida_origen", "t"), C("cancelado_por", "t"), C("atendido_por", "t"), C("viaje_id", "t"), C("rec_id", "t"), C("creado", "dt"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="fecha", fecha_texto=True, abierto="estado_cola IN ('espera', 'atencion') OR (estado_cola = 'atendido' AND salida IS NULL)"),
    Vista("avisos", "mod.fct_rec_aviso", ["evento_id", "aviso_id"], [
        C("evento_id", "t"), C("ISNULL(aviso_id, 0)", "i", "aviso_id"), C("tipo", "t"), C("entidad", "t"), C("entidad_id", "t"), C("almacen", "t"),
        C("creado_en", "dt"), C("atendido_en", "dt"), C("atendido_por", "t"), C("atendido_con", "t"), C("destinatario_id", "t"), C("canal", "t"),
        C("clase", "t"), C("estado", "t"), C("programado_para", "dt"), C("enviado_en", "dt"), C("intentos", "i"), C("suena", "b"),
        C("tiempo_respuesta_min", "n"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="creado_en", abierto="atendido_en IS NULL OR estado = 'pendiente'", relectura="evento_id"),
    Vista("movimientos", "mod.fct_rec_movimiento", ["mov_id"], [
        C("mov_id", "bi"), C("ts", "dt"), C("entidad", "t"), C("entidad_id", "t"), C("accion", "t"), C("de_estado", "t"), C("a_estado", "t"),
        C("actor_id", "t"), C("actor_origen", "t"), C("datos", "t"), C("ISNULL(es_prueba, 0)", "b", "es_prueba")],
        fecha="ts", filtro="accion IN ('factura_repetida', 'llegada_reabierta')"),
    Vista("usuarios", "mod.dim_rec_usuario", ["usuario_id"], [
        C("usuario_id", "t"), C("nombre", "t"), C("rol", "t"), C("almacenes", "t"), C("activo", "b"), C("funciones", "t"), C("con_telegram", "b")],
        completa=True),
    # F2: de aud.salud solo lo que las reglas leen (la R18 en «modo prueba» y la ultima revision de entradas del servicio).
    # 022 (10/11/2026): y el piloto (desde cuando lo registrado es operacion; hasta cuando el Admin marca pruebas).
    Vista("salud", "mod.fct_rec_salud", ["clave"], [C("clave", "t"), C("valor", "t")], completa=True,
          filtro="clave IN ('conteos.recuento_misma_persona', 'entrada_erp_revisado', 'piloto.inicio', 'piloto.fin')"),
    Vista("agenda", "mod.fct_rec_agenda", ["fecha", "almacen", "proveedor"], [
        C("fecha", "d"), C("almacen", "t"), C("proveedor", "t"), C("origen", "t"), C("hora", "t"), C("franja", "t"), C("orden", "t"),
        C("calculado_en", "dt")],
        fecha="calculado_en"),
]
POR_NOMBRE = {v.nombre: v for v in VISTAS}
# Las tablas grandes sin columnas nvarchar(max) van con fast_executemany; con (max) pyodbc pide memoria de mas.
CON_MAX = {"mod.fct_rec_linea", "mod.fct_rec_movimiento", "mod.dim_rec_usuario"}


# ── la conversion y la huella ────────────────────────────────────────────────
def convertir(valor, tipo):
    if valor is None:
        return None
    if tipo == "t":
        return str(valor)
    if tipo == "dt":
        v = L.a_local(valor)
        return dt.datetime.combine(v, dt.time()) if isinstance(v, dt.date) and not isinstance(v, dt.datetime) else v
    if tipo == "d":
        v = L.a_local(valor)
        return v.date() if isinstance(v, dt.datetime) else v
    if tipo == "n":
        f = float(valor)
        return None if f != f else round(f, 4)
    if tipo in ("i", "bi"):
        return int(valor)
    if tipo == "b":
        return 1 if bool(valor) else 0
    raise ValueError("tipo desconocido: %s" % tipo)


def _canon(v):
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, (float, decimal.Decimal)):
        return "%.4f" % float(v)
    return str(v)


def huella(valores):
    return hashlib.sha256("\x1f".join(_canon(v) for v in valores).encode("utf-8")).hexdigest()


def a_fila(v, cruda):
    """La fila de la vista ya convertida, en el orden de v.columnas, y su huella."""
    vals = [convertir(cruda.get(d), t) for _, d, t in v.columnas]
    return vals, huella(vals)


# ── la lectura ───────────────────────────────────────────────────────────────
def _trozos(xs, n=TROZO):
    xs = list(xs)
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def _desde_origen(v, desde):
    """El parametro de la ventana para comparar en la vista: texto 'YYYY-MM-DD' o datetimeoffset ISO en -04:00."""
    if v.fecha_texto:
        return desde.isoformat()
    return dt.datetime.combine(desde, dt.time(), L.TZ_LOCAL).isoformat()


def _desde_destino(v, desde):
    return desde if v.fecha_texto else dt.datetime.combine(desde, dt.time())


def leer_vista(lec, esquema, v, desde, abiertos_previos=(), llaves_padre=None):
    """Las filas crudas de la vista que tocan en esta carga, sin repetir llave."""
    base = "SELECT %s FROM %s.%s" % (", ".join(v.expresion(o, d) for o, d, _ in v.columnas), esquema, v.nombre)
    filtro = (" AND (%s)" % v.filtro) if v.filtro else ""
    filas = []
    if v.completa:
        filas = lec.leer(base + ((" WHERE (%s)" % v.filtro) if v.filtro else ""))
    elif v.padre:
        for t in _trozos(llaves_padre or []):
            filas += lec.leer(base + " WHERE %s IN (%s)" % (v.padre_col, ", ".join("?" * len(t))) + filtro, t)
    else:
        cond = "%s >= ?" % v.fecha + ((" OR (%s)" % v.abierto) if v.abierto else "")
        filas = lec.leer(base + " WHERE (%s)" % cond + filtro, [_desde_origen(v, desde)])
        for t in _trozos(abiertos_previos):
            filas += lec.leer(base + " WHERE %s IN (%s)" % (v.relectura, ", ".join("?" * len(t))) + filtro, t)
    unicas = {}
    for f in filas:
        unicas[tuple(str(f.get(k)) for k in v.llave)] = f
    return list(unicas.values())


def abiertos_previos(cur, v, desde):
    """Lo que el cierre tiene por abierto y ya salio de la ventana: se relee por su llave."""
    if not v.abierto or not v.relectura or v.padre or v.completa:
        return []
    sql = "SELECT DISTINCT %s FROM %s WHERE borrado_en_origen_ts IS NULL AND %s < ? AND (%s)" % (v.relectura, v.tabla, v.fecha, v.abierto)
    if v.filtro:
        sql += " AND (%s)" % v.filtro
    return [r[0] for r in cur.execute(sql, _desde_destino(v, desde)).fetchall()]


# ── la escritura ─────────────────────────────────────────────────────────────
def escribir(cur, v, filas, lote, ahora, desde, llaves_padre=None):
    """
    MERGE de las filas a v.tabla por su llave, con la huella; y lo que estaba al alcance de esta lectura y ya no vino, marcado
    como borrado en el origen. Devuelve (insertadas, cambiadas, borradas, llaves borradas).
    """
    dest = v.destinos
    cur.execute("IF OBJECT_ID('tempdb..#s') IS NOT NULL DROP TABLE #s")
    cur.execute("SELECT TOP 0 %s, CAST(NULL AS char(64)) AS huella_s INTO #s FROM %s" % (", ".join(dest), v.tabla))
    datos = []
    for cruda in filas:
        vals, h = a_fila(v, cruda)
        datos.append(tuple(vals) + (h,))
    if datos:
        cur.fast_executemany = v.tabla not in CON_MAX
        for t in _trozos(datos, 1000):
            cur.executemany("INSERT INTO #s (%s, huella_s) VALUES (%s)" % (", ".join(dest), ", ".join("?" * (len(dest) + 1))), t)
        cur.fast_executemany = False
    on = " AND ".join("t.%s = s.%s" % (k, k) for k in v.llave)
    no_llave = [d for d in dest if d not in v.llave]
    cur.execute("""
        MERGE {tabla} AS t USING #s AS s ON {on}
        WHEN MATCHED AND (t.huella <> s.huella_s OR t.borrado_en_origen_ts IS NOT NULL) THEN
             UPDATE SET {sets}, huella = s.huella_s, extraccion_id = ?, actualizado_ts = ?, borrado_en_origen_ts = NULL
        WHEN NOT MATCHED THEN INSERT ({cols}, huella, extraccion_id, cargado_ts) VALUES ({vals}, s.huella_s, ?, ?)
        OUTPUT $action;""".format(tabla=v.tabla, on=on, sets=", ".join("%s = s.%s" % (d, d) for d in no_llave),
                                  cols=", ".join(dest), vals=", ".join("s.%s" % d for d in dest)), lote, ahora, lote, ahora)
    acciones = [r[0] for r in cur.fetchall()]
    # Lo que estaba al alcance de esta lectura y no vino: borrado en el origen.
    if v.completa:
        alcance, params = ("(%s)" % v.filtro) if v.filtro else "1 = 1", []
    elif v.padre:
        cur.execute("IF OBJECT_ID('tempdb..#p') IS NOT NULL DROP TABLE #p")
        cur.execute("CREATE TABLE #p (k nvarchar(60) PRIMARY KEY)")
        for t in _trozos(sorted({str(k) for k in (llaves_padre or [])}), 1000):
            cur.executemany("INSERT INTO #p (k) VALUES (?)", [(k,) for k in t])
        alcance, params = "t.%s IN (SELECT k FROM #p)" % v.padre_col, []
    else:
        # El mismo «abierto» de la vista, sobre la tabla del cierre (las columnas de estado se llaman igual).
        alcance = "(t.%s >= ?%s)" % (v.fecha, (" OR (%s)" % v.abierto) if v.abierto else "")
        params = [_desde_destino(v, desde)]
        if v.filtro:
            alcance += " AND (%s)" % v.filtro
    cur.execute("""
        UPDATE t SET borrado_en_origen_ts = ?, extraccion_id = ?, actualizado_ts = ?
        OUTPUT {llaves}
        FROM {tabla} t WHERE t.borrado_en_origen_ts IS NULL AND {alcance} AND NOT EXISTS (SELECT 1 FROM #s s WHERE {on})""".format(
        llaves=", ".join("inserted.%s" % k for k in v.llave), tabla=v.tabla, alcance=alcance, on=on), ahora, lote, ahora, *params)
    borradas = [tuple(r) for r in cur.fetchall()]
    cur.execute("DROP TABLE #s")
    if v.padre:
        cur.execute("DROP TABLE #p")
    return acciones.count("INSERT"), acciones.count("UPDATE"), len(borradas), borradas


def _ultima_sic_cierre(cur):
    """La ultima lectura buena del SIC del cierre: compras y kardex de las dos empresas, la mas vieja de las cuatro."""
    filas = cur.execute("""SELECT fuente, tabla_origen, MAX(inicio_ts) FROM ctl.extraccion
                           WHERE fuente IN ('ERP_DPE', 'ERP_OPT') AND tabla_origen IN ('TsupRecepcionMercancias', 'TinvMovimientosDetalle')
                           AND estado = 'ok' AND modo <> 'revision' GROUP BY fuente, tabla_origen""").fetchall()
    return min((r[2] for r in filas), default=None) if len(filas) == 4 else None


def _anotador(cur):
    def anotar(sentencia, motivo):
        cur.execute("INSERT INTO ctl.escritura_negada (ts, fuente, motivo, sentencia) VALUES (?, 'RECEPCION', ?, ?)",
                    dt.datetime.now().replace(microsecond=0), str(motivo)[:200], " ".join(str(sentencia).split())[:400])
    return anotar


def _abrir_lote(cur, v, ahora, desde, sic_cierre, sic_servicio):
    cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, marca_hasta, inicio_ts, estado, sic_cierre_ts, sic_servicio_ts)
                   OUTPUT INSERTED.extraccion_id VALUES ('RECEPCION', ?, ?, ?, ?, ?, 'corriendo', ?, ?)""",
                "aud." + v.nombre, "completa" if v.completa else "incremental", None if v.completa else dt.datetime.combine(desde, dt.time()),
                ahora, ahora, sic_cierre, sic_servicio)
    return cur.fetchone()[0]


def _cerrar_lote(cur, lote, leidas, cargadas, segundos, error=None):
    cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = ?, error = ?, segundos = ?
                   WHERE extraccion_id = ?""", leidas, cargadas, dt.datetime.now().replace(microsecond=0),
                "error" if error else "ok", (str(error)[:500] if error else None), round(segundos, 3), lote)


def _marca_agua(cur, v, filas, ahora):
    if not v.fecha:
        ultima = None
    else:
        fechas = [convertir(f.get(v.fecha), "d" if v.fecha_texto else "dt") for f in filas]
        fechas = [dt.datetime.combine(x, dt.time()) if isinstance(x, dt.date) and not isinstance(x, dt.datetime) else x for x in fechas if x]
        ultima = max(fechas, default=None)
    cur.execute("""MERGE ctl.marca_agua AS t USING (SELECT 'RECEPCION' AS f, ? AS tb) AS s ON t.fuente = s.f AND t.tabla_origen = s.tb
                   WHEN MATCHED THEN UPDATE SET ultimo_modificado = ISNULL(?, t.ultimo_modificado), actualizado_ts = ?
                   WHEN NOT MATCHED THEN INSERT (fuente, tabla_origen, ultimo_modificado, actualizado_ts) VALUES ('RECEPCION', ?, ?, ?);""",
                "aud." + v.nombre, ultima, ahora, "aud." + v.nombre, ultima, ahora)


def cargar(cur=None, lector=None, esquema=L.ESQUEMA, ahora=None, dias=None, vistas=None):
    """
    Una carga. `cur`: cursor de AuditoriaCierre (sin el, abre su conexion); `lector`: un LectorRecepcion YA abierto (sin el,
    abre el de produccion, con el seguro anotando en ctl.escritura_negada). Devuelve {vista: {leidas, nuevas, cambiadas,
    borradas, segundos, error}}. Si alguna vista no se pudo leer, lo anota en su lote y al final levanta RuntimeError (asi el
    diario la cuenta como paso fallido y la R00 de recepcion la reporta).
    """
    import time
    import reglas as R
    if cur is None:
        with B.conexion() as con:
            return cargar(con.cursor(), lector, esquema, ahora, dias, vistas)
    if lector is None:
        with L.LectorRecepcion(anotar=_anotador(cur)) as lec:
            return cargar(cur, lec, esquema, ahora, dias, vistas)
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    dias = int(dias or R.parametro(cur, "recepcion.dias_ventana", DIAS_VENTANA))
    desde = ahora.date() - dt.timedelta(days=dias)
    sic_cierre = _ultima_sic_cierre(cur)
    try:
        salud = {r["clave"]: r["valor"] for r in lector.leer("SELECT clave, valor FROM %s.salud WHERE clave = 'entrada_erp_revisado'" % esquema)}
        sic_servicio = L.a_local(salud.get("entrada_erp_revisado")) if salud.get("entrada_erp_revisado") else None
    except L.EscrituraNegada:
        raise
    except Exception:       # noqa: BLE001
        sic_servicio = None
    resultado, leidas_por, fallaron = {}, {}, []
    for v in (vistas or VISTAS):
        t0 = time.perf_counter()
        lote = _abrir_lote(cur, v, ahora, desde, sic_cierre, sic_servicio)
        r = {"leidas": 0, "nuevas": 0, "cambiadas": 0, "borradas": 0, "error": None}
        try:
            llaves_padre = None
            if v.padre:
                if v.padre not in leidas_por:
                    raise RuntimeError("no se leyó aud.%s, de la que depende" % v.padre)
                llaves_padre = leidas_por[v.padre]
            filas = leer_vista(lector, esquema, v, desde, abiertos_previos(cur, v, desde), llaves_padre)
            r["leidas"] = len(filas)
            ins, cam, nb, borradas = escribir(cur, v, filas, lote, ahora, desde, llaves_padre)
            r.update(nuevas=ins, cambiadas=cam, borradas=nb)
            # Lo que se leyo, mas lo que se acaba de marcar como borrado: las hijas van con todas esas llaves.
            if len(v.llave) == 1:
                leidas_por[v.nombre] = sorted({str(f.get(v.llave[0])) for f in filas} | {str(b[0]) for b in borradas})
            _marca_agua(cur, v, filas, ahora)
            _cerrar_lote(cur, lote, len(filas), len(filas), time.perf_counter() - t0)
        except L.EscrituraNegada:
            raise
        except Exception as e:      # noqa: BLE001
            r["error"] = str(e)[:300]
            fallaron.append("aud." + v.nombre)
            _cerrar_lote(cur, lote, r["leidas"], 0, time.perf_counter() - t0, error=e)
        r["segundos"] = round(time.perf_counter() - t0, 3)
        resultado[v.nombre] = r
        print("  aud.%-16s %5d leídas · %4d nuevas · %4d cambiadas · %3d borradas en el origen · %.2f s%s"
              % (v.nombre, r["leidas"], r["nuevas"], r["cambiadas"], r["borradas"], r["segundos"], ("  FALLO: " + r["error"]) if r["error"] else ""))
    if fallaron:
        raise RuntimeError("no se pudieron leer: " + ", ".join(fallaron))
    return resultado


def main():
    p = argparse.ArgumentParser(description="Las vistas aud de Recepcion al cierre")
    p.add_argument("--dias", type=int, default=None, help="la ventana en dias (si no, recepcion.dias_ventana)")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    cargar(dias=a.dias)
    return 0


if __name__ == "__main__":
    sys.exit(main())
