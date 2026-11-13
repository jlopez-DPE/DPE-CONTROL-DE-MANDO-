# -*- coding: utf-8 -*-
"""
apoyo_reglas_recepcion.py - Lo comun de los bancos de las reglas de recepcion
(banco_r16.py ... banco_r26.py y banco_r04_r08_r12.py), etapa 6, F2.

Todo corre en UNA transaccion sobre AuditoriaCierre que se deshace al final:

    with Prueba() as p:
        p.meter("mod.fct_rec_recepcion", [{"rec_id": "REC-T-1", ...}])
        p.correr("R23")                 -> los renglones de la bitacora
        p.hallazgos("R23")              -> [dict]

Al abrir vacia mod.fct_rec_* (asi cada banco ve solo sus casos), mueve los
hallazgos que ya existen fuera de los estados abiertos (para medir el estado de
la semana solo con los de la prueba) y deja la linea base de las reglas nuevas
como la quiera el banco (estrenar, o ya estrenada). Al cerrar, ROLLBACK.
"""
import datetime as dt
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B                  # noqa: E402
import cargar_recepcion as CR     # noqa: E402
import reglas as R                # noqa: E402
import reglas_recepcion as RR     # noqa: E402

AHORA = dt.datetime(2026, 11, 20, 15, 0)       # un viernes por la tarde: 3 dias habiles despues del lunes 17


class Debe:
    def __init__(self):
        self.fallas = 0

    def __call__(self, cond, msg):
        if not cond:
            self.fallas += 1
            print("  FALLO: " + msg)
        else:
            print("  ok  " + msg)

    def fin(self, nombre):
        print("\n=== %s: %s ===" % (nombre, "%d FALLOS" % self.fallas if self.fallas else "todo pasa"))
        sys.exit(1 if self.fallas else 0)


class Prueba:
    def __init__(self, estrenadas=(), aislar=True):
        self.estrenadas, self.aislar = estrenadas, aislar

    def __enter__(self):
        sys.stdout.reconfigure(errors="replace")
        self._ctx = B.conexion(autocommit=False)
        self.con = self._ctx.__enter__()
        self.cur = self.con.cursor()
        for v in CR.VISTAS:
            self.cur.execute("DELETE FROM %s" % v.tabla)
        if self.aislar:
            # Lo que ya existe sale de los estados abiertos (y vuelve con el ROLLBACK): la semana se mide con lo de la prueba.
            self.cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE estado IN ('Abierta', 'Reabierta', 'En investigacion', 'Modo prueba')")
        reglas = list(RR.REGLAS) + ["R04E", "R08N", "R12R"]
        self.cur.execute("DELETE FROM aud.linea_base WHERE regla_id IN (%s)" % ",".join("?" * len(reglas)), *reglas)
        for r in self.estrenadas:
            self.estrenar(r)
        self.parametro("recepcion.reglas_activas", "1")
        R.EN_LINEA_BASE.clear()
        R._CACHE.clear()
        self._desde = self.cur.execute("SELECT ISNULL(MAX(hallazgo_id), 0) FROM aud.hallazgo").fetchone()[0]
        return self

    def __exit__(self, *_):
        try:
            self.con.rollback()
        finally:
            self._ctx.__exit__(None, None, None)

    def estrenar(self, regla):
        """La regla ya tuvo su linea base: lo que nazca ahora cuenta."""
        self.cur.execute("INSERT INTO aud.linea_base (fecha_arranque, regla_id, heredados, rd_total, ejecucion_id) VALUES (?, ?, 0, NULL, NULL)",
                         dt.date(2026, 11, 1), regla)

    def parametro(self, clave, valor):
        self.cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = ? AND vigente_hasta IS NULL", clave)
        self.cur.execute("INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por) VALUES (?, DATEADD(second, 1, SYSDATETIME()), ?, 'numero', 'banco')",
                         clave, str(valor))

    def meter(self, tabla, filas):
        for f in filas:
            f = dict(f)
            f.setdefault("extraccion_id", 0)
            f.setdefault("huella", "0" * 64)
            f.setdefault("cargado_ts", AHORA)
            cols = list(f)
            self.cur.execute("INSERT INTO %s (%s) VALUES (%s)" % (tabla, ", ".join(cols), ", ".join("?" * len(cols))), *[f[c] for c in cols])

    def poner(self, tabla, filas):
        """Filas tal cual (las tablas del SIC no llevan huella ni cargado_ts)."""
        for f in filas:
            cols = list(f)
            self.cur.execute("INSERT INTO %s (%s) VALUES (%s)" % (tabla, ", ".join(cols), ", ".join("?" * len(cols))), *[f[c] for c in cols])

    def salud(self, recuento_misma_persona):
        self.cur.execute("DELETE FROM mod.fct_rec_salud WHERE clave = 'conteos.recuento_misma_persona'")
        self.meter("mod.fct_rec_salud", [{"clave": "conteos.recuento_misma_persona", "valor": "1" if recuento_misma_persona else "0"}])

    def lote_recepcion(self, sic_cierre, sic_servicio=None):
        """El ultimo lote de aud.recepciones con la hora de la ultima lectura del SIC (la guarda de fuentes de distinta edad)."""
        self.cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, inicio_ts, fin_ts, estado, sic_cierre_ts, sic_servicio_ts)
                            VALUES ('RECEPCION', 'aud.recepciones', 'incremental', ?, ?, 'ok', ?, ?)""", AHORA, AHORA, sic_cierre, sic_servicio or sic_cierre)

    def _inicio(self):
        """La hora de inicio de la corrida, ya en otro segundo que la anterior: «no visto en esta corrida» compara con
        datetime2(0), y dos corridas del banco en el mismo segundo se verian una a la otra (en produccion van minutos aparte)."""
        time.sleep(1.05)
        return dt.datetime.now().replace(microsecond=0)

    def correr(self, regla, ahora=AHORA):
        """Una corrida de una regla nueva (R16 a R26), como la hace reglas.main: devuelve el renglon de la bitacora."""
        inicio = self._inicio()
        eid = R.abrir_ejecucion(self.cur, tipo="manual", modo="marcha_blanca")
        return RR.correr(self.cur, eid, {regla}, inicio, ahora)[0]

    def correr_ampliacion(self, cual, ahora=AHORA):
        inicio = self._inicio()
        eid = R.abrir_ejecucion(self.cur, tipo="manual", modo="marcha_blanca")
        if cual == "R04":
            return RR.r04_recepcion(self.cur, eid, inicio, ahora)
        if cual == "R08":
            return RR.r08_recepcion(self.cur, eid, inicio)
        return RR.r12_recepcion(self.cur, eid, inicio)

    def hallazgos(self, regla, tipo=None):
        sql = """SELECT hallazgo_id, codigo_citable, estado, severidad_actual, tipo, documento_erp, conteo_wms, articulo_id, es_heredado, modo_prueba,
                        rd_impacto, resolucion, almacen_id, diferencia, area FROM aud.hallazgo WHERE regla_id = ? AND hallazgo_id > ?"""
        params = [regla, self.desde_id()]
        if tipo:
            sql += " AND tipo = ?"
            params.append(tipo)
        cols = ("id", "codigo", "estado", "sev", "tipo", "rec", "entidad", "articulo", "heredado", "modo_prueba", "rd", "resolucion", "almacen", "diferencia", "area")
        out = []
        for r in self.cur.execute(sql + " ORDER BY hallazgo_id", *params).fetchall():
            d = dict(zip(cols, r))
            d["detalle"] = R._txt(self.cur.execute("SELECT TOP 1 detalle FROM aud.hallazgo_evento WHERE hallazgo_id = ? AND accion = 'nace'", d["id"]).fetchone()[0])
            d["tipo"], d["estado"], d["sev"], d["area"] = R._txt(d["tipo"]), R._txt(d["estado"]), R._txt(d["sev"]), R._txt(d["area"])
            out.append(d)
        return out

    def desde_id(self):
        return self._desde

    def semana(self, fecha=AHORA):
        return R.estado_de_la_semana(self.cur, R._semana(fecha.date()))[0]

    def eventos(self, hallazgo_id):
        return [(R._txt(a), R._txt(e), R._txt(d)) for a, e, d in self.cur.execute(
            "SELECT accion, estado_despues, detalle FROM aud.hallazgo_evento WHERE hallazgo_id = ? ORDER BY evento_id", hallazgo_id).fetchall()]


def hace(dias=0, horas=0, minutos=0, desde=AHORA):
    return desde - dt.timedelta(days=dias, hours=horas, minutes=minutos)


# ── Los bordes del plazo (10/11): exacto al minuto, un feriado en medio (el 25/12) y un fin de semana ──
def bordes(regla, crear, horas_plazo):
    """crear(p, id, desde) mete un caso que arranca en `desde`. Devuelve [(caso, ahora, sale)] medidos uno por uno."""
    import datetime as _dt
    casos = [
        # (caso, arranca, momento, debe salir)
        ("borde-1", _dt.datetime(2026, 11, 16, 10, 0), _dt.datetime(2026, 11, 16, 10, 0) + _dt.timedelta(hours=horas_plazo) - _dt.timedelta(minutes=1), False),
        ("borde-0", _dt.datetime(2026, 11, 16, 10, 0), _dt.datetime(2026, 11, 16, 10, 0) + _dt.timedelta(hours=horas_plazo), True),
    ]
    # Un jueves 24/12 a las 10:00: el 25 es feriado y luego viene el fin de semana. 14 horas el jueves, 0 el viernes, el sabado y el
    # domingo, 24 el lunes 28: con 24 de plazo sale el lunes a las 10:00; con 48, el martes 29 a las 10:00.
    ini = _dt.datetime(2026, 12, 24, 10, 0)
    sale = _dt.datetime(2026, 12, 28, 10, 0) if horas_plazo == 24 else _dt.datetime(2026, 12, 29, 10, 0)
    sin_feriado = _dt.datetime(2026, 12, 25, 10, 0) if horas_plazo == 24 else _dt.datetime(2026, 12, 28, 10, 0)
    casos += [("feriado-sin", ini, sin_feriado, False), ("feriado-1", ini, sale - _dt.timedelta(minutes=1), False), ("feriado-0", ini, sale, True)]
    # Un viernes 13/11 a las 10:00: 14 horas el viernes, 0 el fin de semana; con 24 sale el lunes 16 a las 10:00, con 48 el martes 17.
    ini = _dt.datetime(2026, 11, 13, 10, 0)
    sale = _dt.datetime(2026, 11, 16, 10, 0) if horas_plazo == 24 else _dt.datetime(2026, 11, 17, 10, 0)
    casos += [("finde-1", ini, sale - _dt.timedelta(minutes=1), False), ("finde-0", ini, sale, True)]
    out = []
    for nombre, arranca, momento, debe_salir in casos:
        with Prueba(estrenadas=(regla,)) as p:
            crear(p, nombre, arranca)
            p.correr(regla, ahora=momento)
            out.append((nombre, momento, bool(p.hallazgos(regla)), debe_salir))
    return out


def probar_bordes(debe, regla, crear, horas_plazo):
    r = bordes(regla, crear, horas_plazo)
    malos = [(n, m.strftime("%d/%m %H:%M"), s) for n, m, s, d in r if s != d]
    debe(not malos, "%s, los bordes de %d horas hábiles: un minuto antes no sale y al cumplirse sí; el feriado del 25/12 y el fin de semana no cuentan%s"
         % (regla, horas_plazo, (" (fallan: %s)" % malos) if malos else ""))
