# -*- coding: utf-8 -*-
"""
cargar.py - De los archivos de `stg` a la base, y las semillas de `ctl` y `mod`.

QUE CARGA

    --semillas   ctl.parametro, ctl.calendario_operativo, mod.dim_almacen y
                 aud.regla: los valores que Victor fijo y el catalogo de reglas.
    --wms        la instantanea del WMS que extraer_wms.py dejo en disco, a
                 stg.wms_hoja, con su renglon en ctl.extraccion.
    --conteos    de stg.wms_hoja a mod.fct_conteo_wms, ya convertido.
    --kardex     el kardex del ERP, incremental por RowID, a stg y a mod.
    --historia   UNA VEZ: el kardex completo desde el primer movimiento (2019),
                 para que el saldo se sume hacia adelante y no se calcule hacia
                 atras desde la existencia de hoy.
    --recepciones la compra del ERP (TsupRecepcionMercancias, completa cada
                 vez porque se edita) a stg y a mod.fct_recepcion_erp, con los
                 proveedores; y la tarea de recepcion del WMS a
                 mod.fct_recepcion_wms desde la instantanea ya cargada.
    --envios     los envios de ruta (TvenFacturasEnvios, completa cada vez
                 porque se editan) a stg y a mod.fct_envio con historia, y la
                 linea de packing (envio x pedido x articulo) a mod.fct_packing
                 con su lectura y, para lo cargado sin factura, su gemelo.
                 --desde acota los envios del packing (sin el, 60 dias).
    --transacciones TinvTransacciones (completa cada vez: son 5 mil y cambian de
                 estado) a mod.fct_transaccion con historia, con lo que el lector
                 saca de la observacion, y el enlace de cada movimiento manual
                 con su transaccion (mismo numero, misma sucursal, +-2 dias).
    --devoluciones las devoluciones de venta (TvenDevoluciones) por articulo,
                 con lo que su factura de origen trae de la familia del master,
                 a mod.fct_devolucion. --desde acota (sin el, 90 dias).
    (etapa 6)    las OC del SIC y el plazo de cada proveedor: cargar_oc.py; la
                 recepcion del servicio (vistas aud de Recepcion, solo lectura):
                 cargar_recepcion.py. Los dos van en --diario.
    --corta      (etapa 6, F5) la carga de la vuelta corta, cada 10 minutos: el
                 kardex incremental, las compras del ERP y la recepcion del
                 servicio. Lo que cruzan las reglas de recepcion y nada mas.
    --diario     TODO, en el orden que las reglas necesitan: es lo que dispara
                 n8n antes de correr reglas.py. La instantanea nueva del WMS
                 (de la carpeta de Drive, WMS_INSTANTANEAS), catalogo, kardex,
                 revision, transacciones, recepciones, envios y packing,
                 devoluciones y, al final, la foto del dia, que se vuelve a
                 tomar. Las reglas juzgan cruzando estas tablas: si una se
                 carga hoy y el kardex es de ayer, salen faltas que no existen
                 (R07 dio 14 «sin reingreso» falsas asi).
    --cambiar-libro-wms   el paso del clon al WMS real. Sin mas, compara la
                 instantanea del libro nuevo con lo que la base tiene; con
                 --confirmar --por "nombre", lo adopta. La base solo carga
                 instantaneas de su libro (ctl.parametro wms.libro_id).
    --revisar    lo que el incremental no ve: relee los ultimos 60 dias y los
                 transitos de ruta con cantidad, corrige lo editado y marca lo
                 borrado en el origen. Lo hace la foto antes de tomarse.
    --foto       la foto del dia: lo guardado en el ERP contra la suma del
                 kardex, por empresa, almacen y articulo. Es lo que el ERP no
                 guarda: manana la existencia de hoy ya no existe.

IDEMPOTENTE

    Cargar dos veces la misma extraccion no duplica nada: la fila de
    ctl.extraccion lleva el id del archivo y, si ya esta, no se vuelve a leer.
    Las semillas se actualizan en vez de insertarse otra vez.

LO QUE NO HACE

    No toca el ERP. Lee de los archivos que dejo la extraccion y escribe en
    AuditoriaCierre, que es otra base y otro servidor.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))

import base as B                 # noqa: E402
import extraer_wms as E          # noqa: E402
import pareo as P                # noqa: E402

LOTE = 1000


# ── Semillas ────────────────────────────────────────────────────────────────

PARAMETROS = [
    ("corte.dia", "viernes", "texto"),
    ("corte.hora", "18:00", "hora"),
    ("foto.hora", "19:00", "hora"),
    ("congelamiento.hora", "17:00", "hora"),
    ("jornada.inicio", "08:00", "hora"),
    ("jornada.fin", "18:00", "hora"),
    ("alcance.almacenes", "101,102,202,203", "lista"),
    ("traslado.transito_dias", "1", "numero"),
    ("interempresa.ventana_dias", "0", "numero"),
    ("ruta.transito_dias", "1", "numero"),
    ("recepcion.tolerancia", "0", "numero"),
    ("ajuste.umbral_aprobacion_rd", "1000", "numero"),
    ("cruce.tolerancia", "unidad_minima_venta", "texto"),
    ("provisional.dias", "7", "numero"),
    ("prestamo.dias_advertencia", "70", "numero"),
    ("prestamo.dias_bloqueante", "100", "numero"),
    ("prestamo.tolerancia_rd", "1000", "numero"),
    ("escalamiento.horas", "24,48,72", "lista"),
    ("retrodatado.dias", "1", "numero"),
    ("conteo.dias_habiles_reflejo", "3", "numero"),
]

ALMACENES = [
    (101, "Principal", "DPE", "SEDE", 1),
    (102, "Optimar", "OPT", "SEDE", 1),
    (202, "San Cristobal", "DPE", "202", 1),
    (203, "Detalle", "DPE", "203", 1),
    (204, "Fuera de alcance", "DPE", "204", 0),
]

# El catalogo del checklist. La severidad base y el SLA son los que se fijaron.
REGLAS = [
    ("R00", "Completitud de fuentes", "B", 0, "Sistemas"),
    ("R01", "Documentos del ERP abiertos", "B", 24, "Inventario"),
    ("R02", "Traslado entre almacenes sin recibir", "A", 24, "Almacen"),
    ("R03", "Traslado entre empresas sin pareo", "B", 24, "Inventario"),
    ("R04", "Recepcion del WMS contra la compra del ERP", "B", 24, "Logistica"),
    ("R05", "Transito de ruta abierto", "A", 24, "Despacho"),
    ("R06", "Despacho sin factura", "B", 24, "Facturacion"),
    ("R07", "Devolucion incompleta", "B", 48, "Facturacion"),
    ("R08", "Saldo negativo al corte", "B", 24, "Saldos"),            # «Saldos» = R08, R09 y R14 (direccion, 01/12/2026; sql/13_saldos.sql)
    ("R09", "Fraccion imposible", "B", 48, "Saldos"),
    ("R10", "Ajuste manual fuera de control", "A", 48, "Inventario"),
    ("R11", "Provisional o prestamo abierto", "A", 72, "Inventario"),
    ("R12", "Conteo del WMS sin reflejo en el ERP", "B", 24, "Inventario"),
    ("R13", "Saldo guardado descuadrado", "B", 48, "Sistemas"),
    ("R14", "Decimales residuales", "A", 72, "Saldos"),
    ("R15", "Registro retrodatado", "B", 24, "Inventario"),
    # Etapa 6 (F2): la recepcion del servicio (reglas_recepcion.py).
    ("R16", "Factura repetida", "B", 24, "Compras"),
    ("R17", "Conteo corregido despues de ver lo esperado", "B", 24, "Auditoria"),
    ("R18", "Misma persona conto y reconto", "B", 24, "Auditoria"),
    ("R19", "Investigacion vencida", "B", 24, "Auditoria"),
    ("R20", "Ajuste sin referencia del SIC", "B", 24, "Inventario"),
    ("R21", "Diferencia sin decidir", "A", 48, "Recepcion"),
    ("R22", "Ajuste sin aprobar", "A", 48, "Gerencia"),
    ("R23", "Confirmo quien conto", "A", 48, "Auditoria"),
    ("R24", "Chofer se nego a firmar", "A", 48, "Recepcion"),
    ("R25", "Camion en patio", "A", 48, "Recepcion"),
    ("R26", "Menores acumuladas", "A", 48, "Inventario"),
]


def semillas():
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion() as con:
        cur = con.cursor()
        n = 0
        for clave, valor, tipo in PARAMETROS:
            cur.execute("""
                MERGE ctl.parametro AS t
                USING (SELECT ? AS clave, ? AS vigente_desde) AS s ON t.clave = s.clave AND t.vigente_desde = s.vigente_desde
                WHEN MATCHED THEN UPDATE SET valor = ?, tipo = ?
                WHEN NOT MATCHED THEN INSERT (clave, vigente_desde, valor, tipo, aprobado_por)
                     VALUES (?, ?, ?, ?, 'Victor');""",
                        clave, ahora.date(), valor, tipo, clave, ahora.date(), valor, tipo)
            n += 1
        print("  ctl.parametro:            %d claves" % n)

        for alm, nombre, emp, edif, alcance in ALMACENES:
            cur.execute("""
                MERGE mod.dim_almacen AS t USING (SELECT ? AS a) AS s ON t.almacen_id = s.a
                WHEN MATCHED THEN UPDATE SET nombre = ?, empresa_libro = ?, edificio = ?, en_alcance = ?
                WHEN NOT MATCHED THEN INSERT (almacen_id, nombre, empresa_libro, edificio, en_alcance)
                     VALUES (?, ?, ?, ?, ?);""",
                        alm, nombre, emp, edif, alcance, alm, nombre, emp, edif, alcance)
        print("  mod.dim_almacen:          %d almacenes" % len(ALMACENES))

        for rid, nombre, sev, sla, area in REGLAS:
            cur.execute("""
                MERGE aud.regla AS t USING (SELECT ? AS r, 1 AS v) AS s ON t.regla_id = s.r AND t.version = s.v
                WHEN MATCHED THEN UPDATE SET nombre = ?, severidad_base = ?, sla_horas_habiles = ?, area_responsable = ?
                WHEN NOT MATCHED THEN INSERT (regla_id, version, nombre, severidad_base, sla_horas_habiles, area_responsable)
                     VALUES (?, 1, ?, ?, ?, ?);""",
                        rid, nombre, sev, sla, area, rid, nombre, sev, sla, area)
        print("  aud.regla:                %d reglas" % len(REGLAS))

        # El calendario del anio en curso y el siguiente: de aqui salen los vencimientos.
        d, fin, dias = dt.date(2026, 1, 1), dt.date(2027, 12, 31), 0
        while d <= fin:
            habil = 1 if d.weekday() < 5 else 0
            semana = "%d-W%02d" % d.isocalendar()[:2]
            cur.execute("""
                MERGE ctl.calendario_operativo AS t USING (SELECT ? AS f) AS s ON t.fecha = s.f
                WHEN NOT MATCHED THEN INSERT (fecha, semana_id, es_habil, inicio_jornada, fin_jornada, es_dia_corte)
                     VALUES (?, ?, ?, '08:00', '18:00', ?);""",
                        d, d, semana, habil, 1 if d.weekday() == 4 else 0)
            d += dt.timedelta(days=1)
            dias += 1
        print("  ctl.calendario_operativo: %d dias" % dias)


# ── La instantanea del WMS ──────────────────────────────────────────────────

def cargar_wms(extraccion_id=None):
    reg = E._registro()["extracciones"]
    if extraccion_id is None:
        # La ultima extraccion buena DEL LIBRO DE LA BASE: una instantanea de
        # otro libro (el clon despues del cambio, o una prueba) no se carga.
        with B.conexion() as con:
            esperado = libro_wms(con.cursor())
        buenas = [e for e in reg if e["estado"] == "ok" and e["fuente"] == "instantanea"
                  and (esperado is None or e.get("libro_id") == esperado)]
        if not buenas:
            raise SystemExit("no hay extraccion buena del libro %s; corre extraer_wms.py" % esperado)
        lote = buenas[-1]
    else:
        lote = [e for e in reg if e["extraccion_id"] == extraccion_id][0]
    eid = lote["extraccion_id"]
    marca = "instantanea/" + eid

    with B.conexion() as con:
        cur = con.cursor()
        ya = cur.execute("SELECT extraccion_id FROM ctl.extraccion WHERE tabla_origen = ? AND estado = 'ok'",
                         marca).fetchone()
        if ya:
            print("  la extraccion %s ya estaba cargada (lote %d)" % (eid, ya[0]))
            return ya[0]

        cur.execute("""
            INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, inicio_ts, estado, huella_lote)
            OUTPUT INSERTED.extraccion_id
            VALUES ('WMS', ?, 'completa', ?, 'corriendo', ?)""",
                    marca, dt.datetime.now().replace(microsecond=0), lote.get("huella_lote"))
        lote_id = cur.fetchone()[0]

        leidas = cargadas = 0
        cur.fast_executemany = True
        for hoja, d in sorted(lote["hojas"].items()):
            ruta = Path(E.DESTINO) / eid / d["archivo"]
            filas, pendientes = 0, []
            with gzip.open(ruta, "rt", encoding="utf-8") as f:
                for linea in f:
                    r = json.loads(linea)
                    filas += 1
                    pendientes.append((lote_id, hoja, r["fila_hoja"], r["hash_fila"],
                                       json.dumps(r["valores"], ensure_ascii=False),
                                       dt.datetime.now().replace(microsecond=0)))
                    if len(pendientes) >= LOTE:
                        cur.executemany("INSERT INTO stg.wms_hoja (extraccion_id, hoja, fila_hoja, hash_fila, valores, extraido_ts) VALUES (?,?,?,?,?,?)", pendientes)
                        pendientes = []
            if pendientes:
                cur.executemany("INSERT INTO stg.wms_hoja (extraccion_id, hoja, fila_hoja, hash_fila, valores, extraido_ts) VALUES (?,?,?,?,?,?)", pendientes)
            leidas += d["filas_leidas"]
            cargadas += filas
            print("  %-26s %5d filas" % (hoja, filas))

        cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                       WHERE extraccion_id = ?""",
                    leidas, cargadas, dt.datetime.now().replace(microsecond=0), lote_id)
        cur.execute("""
            MERGE ctl.marca_agua AS t USING (SELECT 'WMS' AS f, 'instantanea' AS tb) AS s
              ON t.fuente = s.f AND t.tabla_origen = s.tb
            WHEN MATCHED THEN UPDATE SET ultimo_modificado = ?, actualizado_ts = ?
            WHEN NOT MATCHED THEN INSERT (fuente, tabla_origen, ultimo_modificado, actualizado_ts)
                 VALUES ('WMS', 'instantanea', ?, ?);""",
                    lote.get("generado_en_origen") or None, dt.datetime.now().replace(microsecond=0),
                    lote.get("generado_en_origen") or None, dt.datetime.now().replace(microsecond=0))
        print("  lote %d: %d filas leidas, %d cargadas" % (lote_id, leidas, cargadas))
        return lote_id


FRESCURA_HORAS = 36      # el WMS exporta cada noche; una instantanea mas vieja es un canal roto


def libro_wms(cur):
    """El ID del libro del WMS del que la base lee, o None si nunca se fijo."""
    fila = cur.execute("""SELECT TOP 1 valor FROM ctl.parametro WHERE clave = 'wms.libro_id' AND vigente_hasta IS NULL
                          ORDER BY vigente_desde DESC""").fetchone()
    return fila[0] if fila else None


def _instantaneas(carpeta=None):
    """
    Las instantaneas de la carpeta que Drive sincroniza, de la mas nueva a la
    mas vieja, con la cabecera de cada una (hora, libro, ID del libro). Se
    entregan de una en una: quien busca la ultima de un libro para en ella.

    Una que no se puede leer entera se salta: con el WMS exportando cada pocos
    minutos, la mas nueva puede estar bajando todavia cuando corre la carga.
    Se usa la anterior y la siguiente vuelta toma la nueva.
    """
    carpeta = Path(carpeta or os.getenv("WMS_INSTANTANEAS", r"G:\Mi unidad\WMS instantaneas"))
    archivos = sorted(carpeta.glob("wms_instantanea_*.json*"), reverse=True) if carpeta.is_dir() else []
    if not archivos:
        raise SystemExit("no hay ninguna wms_instantanea_*.json(.gz) en %s (¿Drive esta corriendo?)" % carpeta)
    for archivo in archivos:
        abrir = gzip.open if archivo.suffix == ".gz" else open
        try:
            with abrir(archivo, "rt", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, EOFError, ValueError) as e:
            print("  AVISO: %s no se puede leer entera (¿todavia bajando?): se salta. %s" % (archivo.name, str(e)[:80]))
            continue
        yield archivo, {"generado": d.get("generado", ""), "libro": d.get("libro", ""), "libro_id": d.get("libro_id", "")}


def instantanea_nueva(carpeta=None):
    """
    La instantanea mas reciente DEL LIBRO DE LA BASE (ctl.parametro
    wms.libro_id), si no se habia extraido ya (se reconoce por la hora en que
    el WMS la genero). Devuelve el id de la extraccion nueva, o None si no
    habia nada nuevo.

    El clon y el WMS real exportan el mismo formato y pueden escribir en la
    misma carpeta: sin mirar el libro, la base cargaria la del clon como si
    fuera la de produccion, o al reves. Una instantanea de otro libro se avisa
    y no se carga; el cambio de libro es deliberado (--cambiar-libro-wms).
    """
    with B.conexion() as con:
        esperado = libro_wms(con.cursor())
    if not esperado:
        raise SystemExit("la base no sabe de que libro del WMS leer: python cargar.py --cambiar-libro-wms")
    otros, elegido = [], None
    for archivo, cab in _instantaneas(carpeta):
        if cab["libro_id"] == esperado:
            elegido = (archivo, cab)
            break
        otros.append((archivo, cab))
    if otros:
        a, c = otros[0]
        print("  AVISO: %d instantanea(s) mas nuevas de otro libro; la ultima, %s, es de «%s» (%s), generada el %s. "
              "No se carga: la base lee del libro %s. Si es el paso al WMS real: python cargar.py --cambiar-libro-wms"
              % (len(otros), a.name, c["libro"], c["libro_id"], c["generado"], esperado))
    if not elegido:
        raise SystemExit("ninguna instantanea de la carpeta viene del libro %s" % esperado)
    archivo, cab = elegido
    generado = cab["generado"]
    ya = [e for e in E._registro()["extracciones"]
          if e["fuente"] == "instantanea" and e["estado"] == "ok" and generado and e.get("generado_en_origen") == generado]
    if ya:
        print("  %s (generada el %s) ya estaba extraida: %s" % (archivo.name, generado, ya[-1]["extraccion_id"]))
        viejo = None
        try:
            horas = (dt.datetime.now() - dt.datetime.fromisoformat(generado[:19].replace(" ", "T"))).total_seconds() / 3600.0
            viejo = horas if horas > FRESCURA_HORAS else None
        except ValueError:
            pass
        if viejo:
            raise SystemExit("la instantanea mas reciente es de hace %.0f horas (%s): el WMS no exporto o Drive no la bajo" % (viejo, generado))
        return None
    lote = E.extraer(fuente="instantanea", origen=archivo, etiqueta="diario", frescura=FRESCURA_HORAS)
    print("  %s (generada el %s): extraccion %s, %s" % (archivo.name, generado, lote["extraccion_id"], lote["estado"]))
    if lote["estado"] != "ok":
        raise SystemExit("la instantanea llego con reparos: " + "; ".join(lote["reparos"][:3]))
    return lote["extraccion_id"]


def cambiar_libro_wms(por=None, confirmar=False, carpeta=None):
    """
    El paso de un libro del WMS a otro: del clon al WMS real.

    Sin --confirmar solo compara. Toma la instantanea mas nueva de un libro
    distinto al de la base y la mide contra lo que la base ya tiene del WMS:
      · las columnas, con las mismas comprobaciones de toda extraccion;
      · los renglones de conteo que estan en los dos libros (el clon es una
        copia: casi todos tienen que estar), los que cambiaron de estado, los
        que solo estan en la base (pruebas hechas en el clon, o algo borrado en
        el WMS real) y los que solo trae el libro nuevo;
      · cuantos hallazgos abiertos citan conteos que solo estan en la base.
    Con --confirmar --por "nombre": fija el libro nuevo en ctl.parametro (el
    anterior queda con su vigente_hasta) y retira lo que solo existia en el
    libro anterior: los renglones de conteo dejan de ser vigentes (no se
    borran) y sus tareas de recepcion salen de mod.fct_recepcion_wms. Lo que
    sigue es la corrida de todos los dias.
    """
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion() as con:
        cur = con.cursor()
        esperado = libro_wms(cur)
        candidato = next(((a, c) for a, c in _instantaneas(carpeta) if c["libro_id"] and c["libro_id"] != esperado), None)
        if not candidato:
            raise SystemExit("en la carpeta no hay ninguna instantanea de un libro distinto del %s: instala el exportador en el "
                             "WMS real y corre exportarInstantaneaADrive() una vez a mano" % esperado)
        archivo, cab = candidato
        print("  libro nuevo:  «%s» · %s · %s, generada el %s" % (cab["libro"], cab["libro_id"], archivo.name, cab["generado"]))
        print("  libro actual: %s" % (esperado or "ninguno todavia"))

        hojas, meta = E.FUENTES["instantanea"](archivo)
        reparos = []
        for h, (cabecera, filas) in sorted(hojas.items()):
            reparos += [h + ": " + r for r in E._revisar(h, cabecera, filas)]
            decl = meta["totales_declarados"].get(h)
            if decl is not None and decl != len(filas):
                reparos.append("%s: llegaron %d filas de las %d que declara el WMS" % (h, len(filas), decl))
        reparos += ["falta la hoja " + h for h in E.ESQUEMA if h not in hojas]
        for h in ("WMS_Conteos_Header", "WMS_Conteos_Detalle", "WMS_Logistica_Historial"):
            if h in hojas:
                print("  %-26s %6d filas" % (h, len(hojas[h][1])))
        for r in reparos:
            print("  REPARO: " + r)

        def dicts(h):
            cabecera, filas = hojas.get(h, ([], []))
            return [dict(zip(cabecera, f)) for f in filas]
        cab_n = {_txt(h.get("ConteoID")): h for h in dicts("WMS_Conteos_Header") if _txt(h.get("ConteoID"))}
        det_n = {_txt(d.get("DetalleID")): _txt(d.get("ConteoID")) for d in dicts("WMS_Conteos_Detalle")
                 if _txt(d.get("DetalleID")) and _txt(d.get("ConteoID")) in cab_n}
        mom_n = lambda cid: _momento(cab_n[cid].get("FechaCierre")) or _momento(cab_n[cid].get("FechaCreacion"))   # noqa: E731

        base = {r[0]: (r[1], _txt(r[2]), r[3]) for r in cur.execute(
            "SELECT detalle_id, conteo_id, estado, momento FROM mod.fct_conteo_wms WHERE es_vigente = 1").fetchall()}
        ambos = [k for k in base if k in det_n]
        solo_base = [k for k in base if k not in det_n]
        solo_nuevo = [k for k in det_n if k not in base]
        cambiaron = sum(1 for k in ambos if _txt(cab_n[det_n[k]].get("Estado")) != base[k][1])
        cobertura = len(ambos) / float(len(base)) if base else 1.0
        print("  renglones de conteo: %d en la base · %d en los dos libros (%.1f%%), %d de ellos cambiaron de estado · "
              "%d solo en la base · %d solo en el libro nuevo" % (len(base), len(ambos), 100 * cobertura, cambiaron, len(solo_base), len(solo_nuevo)))
        fechas = sorted(m for m in (mom_n(det_n[k]) for k in solo_nuevo) if m)
        if fechas:
            print("     lo nuevo va del %s al %s" % (fechas[0], fechas[-1]))
        ult_base = max((v[2] for v in base.values() if v[2]), default=None)
        ult_nuevo = max((m for m in (mom_n(c) for c in cab_n) if m), default=None)
        print("  ultimo conteo: en la base %s · en el libro nuevo %s" % (ult_base, ult_nuevo))
        conteos_solo_base = sorted({base[k][0] for k in solo_base} - set(cab_n))
        recep_solo_base = [r[0] for r in cur.execute("SELECT conteo_id FROM mod.fct_recepcion_wms").fetchall() if _txt(r[0]) not in cab_n]
        citados = 0
        for i in range(0, len(conteos_solo_base), 500):
            t = conteos_solo_base[i:i + 500]
            citados += cur.execute("""SELECT COUNT(*) FROM aud.hallazgo WHERE estado IN ('Abierta', 'Reabierta', 'En investigacion')
                                      AND conteo_wms IN (%s)""" % ",".join("?" * len(t)), *t).fetchone()[0]
        print("  conteos que solo estan en la base: %d (%d tareas de recepcion) · hallazgos abiertos que los citan: %d"
              % (len(conteos_solo_base), len(recep_solo_base), citados))
        for c in conteos_solo_base[:10]:
            print("     " + c)

        if not confirmar:
            print("\n  (solo se comparo; para cambiar: python cargar.py --cambiar-libro-wms --confirmar --por \"nombre\")")
            return 0
        if not por:
            raise SystemExit("--confirmar necesita --por \"nombre\": el cambio de libro queda firmado en ctl.parametro")
        if reparos:
            raise SystemExit("la instantanea del libro nuevo tiene reparos: no se cambia de libro hasta que llegue limpia")
        if base and cobertura < 0.9:
            raise SystemExit("solo el %.1f%% de lo que la base tiene esta en el libro nuevo: no parece la misma historia "
                             "(¿es el WMS correcto?). No se cambia." % (100 * cobertura))

        cur.execute("UPDATE ctl.parametro SET vigente_hasta = ? WHERE clave = 'wms.libro_id' AND vigente_hasta IS NULL", ahora)
        cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                       VALUES ('wms.libro_id', ?, ?, 'texto', ?)""", ahora, cab["libro_id"], por[:60])
        for i in range(0, len(solo_base), 500):
            t = solo_base[i:i + 500]
            cur.execute("UPDATE mod.fct_conteo_wms SET es_vigente = 0, vigente_hasta = ? WHERE es_vigente = 1 AND detalle_id IN (%s)"
                        % ",".join("?" * len(t)), ahora, *t)
        for i in range(0, len(recep_solo_base), 500):
            t = recep_solo_base[i:i + 500]
            cur.execute("DELETE FROM mod.fct_recepcion_wms WHERE conteo_id IN (%s)" % ",".join("?" * len(t)), *t)
        print("\n  la base lee ahora del libro «%s» (%s), firmado por %s. Retirados: %d renglones de conteo y %d tareas de recepcion "
              "que solo estaban en el libro anterior." % (cab["libro"], cab["libro_id"], por, len(solo_base), len(recep_solo_base)))
        print("  lo que sigue: python cargar.py --diario  y  python reglas.py  (la primera corrida vera de golpe todo lo posterior al %s)"
              % (ult_base.date() if ult_base else "?"))
        return 0


# ── El kardex del ERP ───────────────────────────────────────────────────────

ALCANCE = (101, 102, 202, 203)
DESDE_KARDEX = "2025-12-01"     # cubre la ventana de conteos que trae el WMS
DPE, OPT = "dbSICdPlasticosEdison2020", "dbSICOptimar"


def _historia_cargada(cur, fuente):
    return bool(cur.execute("""SELECT 1 FROM ctl.extraccion
                               WHERE fuente = ? AND tabla_origen = 'TinvMovimientosDetalle'
                                 AND modo = 'historia' AND estado = 'ok'""", fuente).fetchone())


def cargar_kardex(desde=None, historia=False):
    """
    El kardex del ERP a stg.erp_movimiento_det y stg.erp_movimiento.

    INCREMENTAL POR RowID, y no por MODIFICADO: en el detalle del kardex
    MODIFICADO es la fecha del DOCUMENTO, sin hora real, asi que no sirve para
    saber que cambio. RowID si es creciente. La consecuencia hay que decirla:
    una fila vieja que alguien edite no se vuelve a traer hasta que se haga una
    carga completa.

    LA HISTORIA (historia=True), una sola vez: lo anterior a DESDE_KARDEX, que
    la primera carga dejo fuera. Son 633 mil renglones desde 2019 en los cuatro
    almacenes. Con ella, el saldo del kardex se suma hacia adelante desde el
    primer movimiento; sin ella habria que calcularlo hacia atras desde la
    existencia guardada de hoy, y eso arrastra el descuadre de hoy al pasado.
    Una vez cargada, el incremental deja de filtrar por fecha: un movimiento
    retrofechado a 2025 tambien tiene que entrar.
    """
    from src import sic
    desde = desde or DESDE_KARDEX
    total = {"det": 0, "cab": 0}
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            fuente = "ERP_" + emp
            marca = cur.execute("""SELECT ultimo_rowid FROM ctl.marca_agua
                                   WHERE fuente = ? AND tabla_origen = 'TinvMovimientosDetalle'""", fuente).fetchone()
            ultimo = marca[0] if marca and marca[0] else 0
            if historia:
                if _historia_cargada(cur, fuente):
                    print("  %s: la historia ya estaba cargada" % emp)
                    continue
                if not ultimo:
                    raise SystemExit("primero la carga normal (--kardex); la historia es lo anterior a ella")
                modo, filtro = "historia", "d.RowID <= %d AND m.Fecha < '%s'" % (ultimo, desde)
            elif not ultimo:
                modo, filtro = "completa", "m.Fecha >= '%s'" % desde
            elif _historia_cargada(cur, fuente):
                modo, filtro = "incremental", "d.RowID > %d" % ultimo
            else:
                modo, filtro = "incremental", "d.RowID > %d AND m.Fecha >= '%s'" % (ultimo, desde)
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id
                           VALUES (?, 'TinvMovimientosDetalle', ?, ?, ?, 'corriendo')""",
                        fuente, modo, None, dt.datetime.now().replace(microsecond=0))
            lote_id = cur.fetchone()[0]

            det = sic.consultar("""
                SELECT d.RowID, d.ArticuloID, d.AlmacenID, d.MovimientoID, d.ClaseMovimientoID,
                       d.Referencia, d.Costo, d.Cantidad, d.MODIFICADO
                FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
                JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
                WHERE d.AlmacenID IN {alc} AND {filtro}
            """.format(b=base_erp, alc=ALCANCE, filtro=filtro), base_erp)

            ahora = dt.datetime.now().replace(microsecond=0)
            filas = [(lote_id, emp, int(r.RowID), _txt(r.ArticuloID), int(r.AlmacenID), int(r.MovimientoID),
                      int(r.ClaseMovimientoID), _txt(r.Referencia) or None,
                      _flo(r.Costo) or 0.0, _flo(r.Cantidad) or 0.0, r.MODIFICADO, ahora)
                     for r in det.itertuples()]
            # Un renglon que ya esta (una corrida a medias) no se inserta dos veces: la
            # PK lo rechazaria y tumbaria el lote. leidas > cargadas deja la huella.
            leidas = len(filas)
            tiene = {r[0] for r in cur.execute(
                "SELECT rowid_origen FROM stg.erp_movimiento_det WHERE empresa = ?", emp).fetchall()}
            filas = [f for f in filas if f[2] not in tiene]
            if leidas != len(filas):
                print("  %s: %d renglones ya estaban en stg y se saltan" % (emp, leidas - len(filas)))
            for i in range(0, len(filas), LOTE):
                cur.executemany("""INSERT INTO stg.erp_movimiento_det
                    (extraccion_id, empresa, rowid_origen, articulo_id, almacen_id, movimiento_id, clase_id,
                     referencia, costo, cantidad, modificado, extraido_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                                filas[i:i + LOTE])

            movs = sorted({f[5] for f in filas})
            cab = []
            if movs:
                for i in range(0, len(movs), 2000):
                    trozo = movs[i:i + 2000]
                    df = sic.consultar("""
                        SELECT m.RowID, m.MovimientoID, m.Documento, m.Descripcion, m.Fecha, m.Registros,
                               m.SucursalID, m.DocumentoID, m.MODIFICADO
                        FROM {b}.dbo.TinvMovimientos m WITH (NOLOCK)
                        WHERE m.MovimientoID IN ({ids})
                    """.format(b=base_erp, ids=",".join(str(x) for x in trozo)), base_erp)
                    cab += [(lote_id, emp, int(r.RowID), int(r.MovimientoID),
                             int(r.Documento) if r.Documento is not None else None,
                             _txt(r.Descripcion) or None, r.Fecha,
                             int(r.Registros or 0), int(r.SucursalID or 0) or None,
                             _txt(r.DocumentoID) or None, r.MODIFICADO, ahora) for r in df.itertuples()]
            # Una cabecera puede venir en dos lotes: se insertan solo las que faltan.
            if cab:
                tiene = {r[0] for r in cur.execute(
                    "SELECT rowid_origen FROM stg.erp_movimiento WHERE empresa = ?", emp).fetchall()}
                cab = [c for c in cab if c[2] not in tiene]
                for i in range(0, len(cab), LOTE):
                    cur.executemany("""INSERT INTO stg.erp_movimiento
                        (extraccion_id, empresa, rowid_origen, movimiento_id, documento, descripcion, fecha,
                         registros, sucursal_id, documento_id, modificado, extraido_ts)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", cab[i:i + LOTE])

            nuevo_max = max([f[2] for f in filas] + [ultimo])
            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                           WHERE extraccion_id = ?""", leidas, len(filas), ahora, lote_id)
            cur.execute("""
                MERGE ctl.marca_agua AS t USING (SELECT ? AS f, 'TinvMovimientosDetalle' AS tb) AS s
                  ON t.fuente = s.f AND t.tabla_origen = s.tb
                WHEN MATCHED THEN UPDATE SET ultimo_rowid = ?, actualizado_ts = ?
                WHEN NOT MATCHED THEN INSERT (fuente, tabla_origen, ultimo_rowid, actualizado_ts)
                     VALUES (?, 'TinvMovimientosDetalle', ?, ?);""",
                        fuente, nuevo_max, ahora, fuente, nuevo_max, ahora)
            print("  %s (%s): %6d renglones, %5d cabeceras · RowID hasta %d" % (emp, modo, len(filas), len(cab), nuevo_max))
            total["det"] += len(filas)
            total["cab"] += len(cab)
    return total


def cargar_movimientos():
    """
    stg -> mod.fct_movimiento: firmado, con su semana y con la hora en que ESTA
    base lo vio por primera vez, que es lo que decide si entro antes de la foto.
    """
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        n = cur.execute("""
            INSERT INTO mod.fct_movimiento
                (empresa, rowid_origen, movimiento_id, documento, documento_id, sucursal_id, articulo_id,
                 almacen_id, clase_id, cantidad, cantidad_firmada, referencia, rd_costo, rd_valor,
                 fecha_documento, modificado, visto_primera_vez_ts, semana_id)
            SELECT d.empresa, d.rowid_origen, d.movimiento_id, m.documento, m.documento_id, m.sucursal_id,
                   d.articulo_id, d.almacen_id, d.clase_id,
                   CAST(d.cantidad AS decimal(18,4)),
                   CAST(CASE WHEN c.accion = 'Entrada' THEN d.cantidad ELSE -d.cantidad END AS decimal(18,4)),
                   d.referencia, CAST(d.costo AS decimal(18,4)),
                   CAST(d.cantidad * d.costo AS decimal(18,2)),
                   CAST(m.fecha AS date), d.modificado, SYSDATETIME(),
                   CONCAT(DATEPART(year, m.fecha), '-W', RIGHT('0' + CAST(DATEPART(iso_week, m.fecha) AS varchar(2)), 2))
            FROM stg.erp_movimiento_det d
            JOIN stg.erp_movimiento m ON m.empresa = d.empresa AND m.movimiento_id = d.movimiento_id
            LEFT JOIN mod.dim_clase_movimiento c ON c.clase_id = d.clase_id
            WHERE NOT EXISTS (SELECT 1 FROM mod.fct_movimiento f
                              WHERE f.empresa = d.empresa AND f.rowid_origen = d.rowid_origen)
        """).rowcount
        print("  mod.fct_movimiento: %d renglones nuevos" % n)
        t = cur.execute("SELECT COUNT(*) FROM mod.fct_movimiento").fetchone()[0]
        sin_clase = cur.execute("""SELECT COUNT(*) FROM mod.fct_movimiento f
                                   LEFT JOIN mod.dim_clase_movimiento c ON c.clase_id = f.clase_id
                                   WHERE c.clase_id IS NULL""").fetchone()[0]
        print("  total: %d · sin clase en la dimension: %d" % (t, sin_clase))
        return n


def cargar_articulos():
    """
    mod.dim_articulo: el catalogo con lo que las reglas necesitan saber de cada
    codigo — su master y su factor, su familia, si se fracciona y en que unidad
    habla. Sin esto, R12 no puede juntar un dependiente con su master y el
    Expediente no puede armar familia.
    """
    from src import sic
    art = sic.consultar("""
        SELECT a.ArticuloID art, a.Nombre nombre, a.Activo activo, a.ProveedorID proveedor,
               li.Nombre linea, cl.Nombre clase, cs.Nombre subclase, me.Nombre medida,
               dep.MasterID master, dep.Factor factor
        FROM {d}.dbo.TinvArticulos a WITH (NOLOCK)
        LEFT JOIN {d}.dbo.TinvLineas li WITH (NOLOCK) ON li.LineaID = a.LineaID
        LEFT JOIN {d}.dbo.TinvClases cl WITH (NOLOCK) ON cl.ClaseID = a.ClaseID
        LEFT JOIN {d}.dbo.TinvClasesSub cs WITH (NOLOCK) ON cs.ClaseID = a.ClaseID AND cs.ClaseSubID = a.ClaseSubID
        LEFT JOIN {d}.dbo.TinvMedidas me WITH (NOLOCK) ON me.MedidaID = a.MedidaID
        LEFT JOIN {d}.dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = a.ArticuloID
    """.format(d=DPE), DPE)

    # La subclase agrupa de verdad solo si no es un rubro: mas de 60 articulos y
    # deja de separar nada.
    tam = {}
    for r in art.itertuples():
        k = _txt(r.subclase)
        tam[k] = tam.get(k, 0) + 1

    # Un componente puede pertenecer a varios masters (una tapa que sirve a tres
    # envases): 660 filas para 653 articulos. La dimension necesita uno solo, y se
    # elige el menor para que la eleccion no cambie entre corridas.
    visto, varios = {}, {}
    for r in art.itertuples():
        cod = _cod(r.art)
        m = _cod(r.master)
        if cod in visto:
            varios.setdefault(cod, {visto[cod]})
            varios[cod].add(m)
            if m and (not visto[cod] or m < visto[cod]):
                visto[cod] = m
            continue
        visto[cod] = m
    if varios:
        print("  ojo: %d articulos pertenecen a varios masters; se toma el menor (%s)"
              % (len(varios), ", ".join(sorted(varios)[:3])))

    sello = dt.datetime.now().replace(microsecond=0)
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        ya = {r[0] for r in cur.execute("SELECT articulo_id FROM mod.dim_articulo WHERE es_vigente = 1").fetchall()}
        filas, puestos = [], set()
        for r in art.itertuples():
            cod = _cod(r.art)
            if not cod or cod in ya or cod in puestos:
                continue
            puestos.add(cod)
            sub = _txt(r.subclase)
            filas.append((cod, sello, _txt(r.nombre) or None, _txt(r.linea) or None, _txt(r.clase) or None,
                          sub or None, cod[:6], 1 if tam.get(sub, 0) > 60 else 0,
                          _txt(r.medida) or None, visto.get(cod) or None,
                          _flo(r.factor),
                          int(r.proveedor) if r.proveedor is not None else None,
                          1 if r.activo else 0))
        for i in range(0, len(filas), LOTE):
            cur.executemany("""INSERT INTO mod.dim_articulo
                (articulo_id, vigente_desde, nombre, linea, clase, subclase, familia_prefijo,
                 subclase_es_rubro, unidad, master_id, factor_a_master, proveedor_id, activo)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", filas[i:i + LOTE])
        n = cur.execute("SELECT COUNT(*) FROM mod.dim_articulo WHERE es_vigente = 1").fetchone()[0]
        con_master = cur.execute("SELECT COUNT(*) FROM mod.dim_articulo WHERE es_vigente = 1 AND master_id IS NOT NULL").fetchone()[0]
        print("  mod.dim_articulo: %d vigentes (%d nuevos) · %d con master" % (n, len(filas), con_master))
        derivar_fraccionable(cur)


MINIMO_DEL_MAESTRO = 0.5      # si el SIC trae menos de la mitad de los costos que habia, es una lectura a medias: no se toca nada


def repartir_costos(leidos, ya, minimo=MINIMO_DEL_MAESTRO):
    """
    Que hacer con mod.costo_articulo: (nuevos, cambian, fuera). leidos: {articulo: costo} del maestro de hoy, solo los que
    tienen costo; ya: {articulo: costo} de la tabla. nuevos: [(articulo, costo)]; cambian: [(articulo, costo, el anterior)];
    fuera: los que estaban y hoy no tienen costo. Si lo leido es menos de `minimo` de lo que habia, ValueError. Funcion pura.
    """
    if len(leidos) < minimo * len(ya):
        raise ValueError("el maestro del SIC trajo %d articulos con costo y habia %d: no se toca mod.costo_articulo" % (len(leidos), len(ya)))
    nuevos = sorted((a, c) for a, c in leidos.items() if a not in ya)
    cambian = sorted((a, c, ya[a]) for a, c in leidos.items() if a in ya and abs(ya[a] - c) > 0.00005)
    fuera = sorted(a for a in ya if a not in leidos)
    return nuevos, cambian, fuera


def cargar_costos(cur=None, leidos=None):
    """
    mod.costo_articulo: el CostoUltimo del maestro de articulos del SIC (25/11/2026). Es el costo que el SIC le pone a un
    movimiento, tambien a un ajuste (ese dia, los 258 articulos con movimiento en diez dias lo llevaban): por eso es lo que
    costara ajustar un faltante, y reglas.costo_de() lo usa cuando valor.costo_fuente = maestro. Los maestros de DPE y de
    Optimar traen el mismo costo; se lee el de DPE, como el catalogo.

    Guarda el costo de la ultima lectura y, cuando cambia, el anterior y desde cuando: un salto en el monto de lo abierto se
    explica con esas dos columnas. Un articulo sin costo en el maestro (cero o vacio) no tiene fila: costo_de() cae entonces
    al ultimo costo del kardex. Si el SIC contesta mucho menos de lo que habia no se toca nada y el paso falla: un maestro
    leido a medias no borra los costos.

    cur y leidos: los del banco (dentro de su transaccion, sin ir al SIC); sin ellos, lee el SIC y abre su conexion.
    """
    if leidos is None:
        from src import sic
        df = sic.consultar("SELECT a.ArticuloID art, a.CostoUltimo costo FROM {d}.dbo.TinvArticulos a WITH (NOLOCK)".format(d=DPE), DPE)
        leidos = {}
        for r in df.itertuples():
            cod, c = _cod(r.art), _flo(r.costo)
            if cod and c is not None and c > 0:
                leidos[cod] = round(c, 4)
    if cur is None:
        with B.conexion() as con:
            return cargar_costos(con.cursor(), leidos)
    sello = dt.datetime.now().replace(microsecond=0)
    ya = {_cod(r[0]): float(r[1]) for r in cur.execute("SELECT articulo_id, rd_costo FROM mod.costo_articulo").fetchall()}
    try:
        nuevos, cambian, fuera = repartir_costos(leidos, ya)
    except ValueError as e:
        raise SystemExit(str(e))
    cur.fast_executemany = True
    for i in range(0, len(fuera), LOTE):
        cur.executemany("DELETE FROM mod.costo_articulo WHERE articulo_id = ?", [(a,) for a in fuera[i:i + LOTE]])
    for i in range(0, len(cambian), LOTE):
        cur.executemany("UPDATE mod.costo_articulo SET rd_costo = ?, rd_costo_antes = ?, desde_ts = ? WHERE articulo_id = ?",
                        [(c, antes, sello, a) for a, c, antes in cambian[i:i + LOTE]])
    for i in range(0, len(nuevos), LOTE):
        cur.executemany("INSERT INTO mod.costo_articulo (articulo_id, rd_costo, leido_ts, desde_ts) VALUES (?, ?, ?, ?)",
                        [(a, c, sello, sello) for a, c in nuevos[i:i + LOTE]])
    cur.execute("UPDATE mod.costo_articulo SET leido_ts = ?", sello)        # todo lo que queda se acaba de leer
    n = cur.execute("SELECT COUNT(*) FROM mod.costo_articulo").fetchone()[0]
    print("  mod.costo_articulo: %d articulos con costo en el maestro (%d nuevos, %d cambiaron, %d ya no tienen)"
          % (n, len(nuevos), len(cambian), len(fuera)))
    for a, c, antes in cambian[:5]:
        print("    %s: de %.4f a %.4f" % (a, antes, c))
    if len(cambian) > 5:
        print("    ... y %d mas" % (len(cambian) - 5))
    return len(nuevos), len(cambian), len(fuera)


def derivar_fraccionable(cur=None, hasta=None):
    """
    es_fraccionable, derivado del kardex: 0 si en los ultimos 12 meses el
    articulo tiene 5 movimientos o mas y NINGUNO con decimales; si no, 1. Un
    saldo con decimales en un articulo que nunca se fracciona es R09. Se
    escribe en sitio sobre la version vigente de la dimension: es un derivado,
    no un dato del origen.
    """
    def correr(c):
        c.execute("UPDATE mod.dim_articulo SET es_fraccionable = 1 WHERE es_vigente = 1")
        n = c.execute("""
            UPDATE d SET es_fraccionable = 0
            FROM mod.dim_articulo d
            JOIN (SELECT articulo_id, COUNT(*) AS movs,
                         SUM(CASE WHEN ABS(cantidad - ROUND(cantidad, 0)) > 0.001 THEN 1 ELSE 0 END) AS fracc
                  FROM mod.fct_movimiento
                  WHERE fecha_documento >= DATEADD(day, -365, ?) AND fecha_documento <= ? AND borrado_en_origen_ts IS NULL
                  GROUP BY articulo_id) x ON x.articulo_id = d.articulo_id
            WHERE d.es_vigente = 1 AND x.movs >= 5 AND x.fracc = 0""", hasta or dt.date.today(), hasta or dt.date.today()).rowcount
        print("  es_fraccionable: %d articulos que no se fraccionan (5+ movimientos en 12 meses, ninguno con decimales)" % n)
        return n
    if cur is not None:
        return correr(cur)
    with B.conexion() as con:
        return correr(con.cursor())


def cargar_clases():
    """La dimension de clases: de ella sale el signo de cada movimiento."""
    from src import sic
    df = sic.consultar("""
        SELECT ClaseMovimientoID clase, Nombre nombre, Accion accion
        FROM {d}.dbo.TinvClaseMovimientos WITH (NOLOCK)""".format(d=DPE), DPE)
    manual = {17, 18, 19}
    fuera = {8, 9, 23}
    with B.conexion() as con:
        cur = con.cursor()
        for r in df.itertuples():
            cid = int(r.clase)
            cur.execute("""
                MERGE mod.dim_clase_movimiento AS t USING (SELECT ? AS c) AS s ON t.clase_id = s.c
                WHEN MATCHED THEN UPDATE SET nombre = ?, accion = ?, es_manual = ?, fuera_del_dinero = ?
                WHEN NOT MATCHED THEN INSERT (clase_id, nombre, accion, es_manual, fuera_del_dinero)
                     VALUES (?, ?, ?, ?, ?);""",
                        cid, _txt(r.nombre), _txt(r.accion), 1 if cid in manual else 0, 1 if cid in fuera else 0,
                        cid, _txt(r.nombre), _txt(r.accion), 1 if cid in manual else 0, 1 if cid in fuera else 0)
        n = cur.execute("SELECT COUNT(*) FROM mod.dim_clase_movimiento").fetchone()[0]
        print("  mod.dim_clase_movimiento: %d clases" % n)


# ── De stg al modelo: los conteos ───────────────────────────────────────────

def _txt(v):
    """
    Texto limpio. El NaN de pandas entra aqui como float: sin este control,
    str(nan) escribe 'NAN' en la base y un master inexistente parece existir.
    """
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return str(v).strip()


def _flo(v):
    """Un float de verdad o None: NaN no es un numero y en SQL Server se desborda."""
    if v is None or (isinstance(v, float) and v != v):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _cod(v):
    """El codigo del ERP: sin comillas, sin espacios, en mayusculas, con sus ceros."""
    return _txt(v).replace("'", "").replace('"', "").upper()


def _dec(v):
    s = _txt(v)
    if s == "":
        return None
    try:
        return round(float(s), 4)
    except ValueError:
        return None


def _momento(v):
    """La fecha con su hora, tal como la escribe el WMS."""
    s = _txt(v)[:23].replace("T", " ")
    for formato in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, formato)
        except ValueError:
            continue
    return None


def _hojas_desde_stg(cur, lote_id):
    hojas = {}
    for hoja in ("WMS_Conteos_Header", "WMS_Conteos_Detalle"):
        filas = cur.execute("SELECT valores FROM stg.wms_hoja WHERE extraccion_id = ? AND hoja = ? ORDER BY fila_hoja",
                            lote_id, hoja).fetchall()
        hojas[hoja] = [json.loads(r[0]) for r in filas]
    return hojas


def cargar_conteos(lote_id=None):
    """
    stg.wms_hoja -> mod.fct_conteo_wms, ya convertido y con historia.

    Tres cosas que se deciden aqui y no en la consulta:
      · el ORIGEN sale de subir por ConteoPadreID hasta la raiz: un recuento de
        un recuento de una recepcion sigue siendo una recepcion;
      · REEMPLAZADO_POR es el hijo mas reciente, y es lo que evita tomar por
        bueno un conteo que ya fue recontado;
      · CONTADO es un bit aparte del fisico: vacio no es cero, es que nadie
        conto ese renglon.
    """
    with B.conexion() as con:
        cur = con.cursor()
        if lote_id is None:
            fila = cur.execute("""SELECT TOP 1 extraccion_id FROM ctl.extraccion
                                  WHERE fuente = 'WMS' AND estado = 'ok' ORDER BY extraccion_id DESC""").fetchone()
            if not fila:
                raise SystemExit("no hay ninguna instantanea cargada; corre --wms")
            lote_id = fila[0]
        hojas = _hojas_desde_stg(cur, lote_id)
        cab = {_txt(h.get("ConteoID")): h for h in hojas["WMS_Conteos_Header"] if _txt(h.get("ConteoID"))}
        if not cab:
            raise SystemExit("el lote %d no trae cabeceras de conteo" % lote_id)

        # La cadena: la raiz de cada conteo y quien reemplaza a quien.
        def raiz(cid, vistos=None):
            vistos = vistos or set()
            while cid in cab and _txt(cab[cid].get("ConteoPadreID")) and cid not in vistos:
                vistos.add(cid)
                cid = _txt(cab[cid]["ConteoPadreID"])
            return cid

        reemplazo = {}
        for cid, h in cab.items():
            padre = _txt(h.get("ConteoPadreID"))
            if not padre:
                continue
            m = _momento(h.get("FechaCreacion"))
            if padre not in reemplazo or (m and reemplazo[padre][1] and m > reemplazo[padre][1]):
                reemplazo[padre] = (cid, m)

        # Lo que ya esta en el modelo, para no versionar lo que no cambio.
        # Los numeros vuelven como Decimal y se comparan contra floats: sin esto,
        # 1,878 renglones se versionaban en cada carga sin haber cambiado.
        aflote = lambda v: None if v is None else round(float(v), 4)   # noqa: E731
        actual = {}
        for r in cur.execute("""SELECT detalle_id, estado, teorico, fisico, diferencia, contado
                                FROM mod.fct_conteo_wms WHERE es_vigente = 1""").fetchall():
            actual[r[0]] = (_txt(r[1]), aflote(r[2]), aflote(r[3]), aflote(r[4]), r[5])

        sello = dt.datetime.now().replace(microsecond=0)
        nuevos, versionados, iguales = [], 0, 0
        for d in hojas["WMS_Conteos_Detalle"]:
            cid = _txt(d.get("ConteoID"))
            h = cab.get(cid)
            if not h:
                continue
            art = _cod(d.get("ArticuloID"))
            det_id = _txt(d.get("DetalleID"))
            if not art or not det_id:
                continue
            r = raiz(cid)
            origen = "recepcion" if "recep" in _txt(cab.get(r, {}).get("TipoOrigen")).lower() else "conteo"
            estado = _txt(h.get("Estado"))
            contado = 1 if (_txt(d.get("Conteo_Unidades")) or _txt(d.get("Conteo_Cajas"))) else 0
            fila = {
                "detalle_id": det_id, "conteo_id": cid, "articulo_id": art,
                "raiz_id": r, "padre_id": _txt(h.get("ConteoPadreID")) or None,
                "tipo_origen": _txt(h.get("TipoOrigen")) or None, "origen": origen,
                "almacen_id": int(_txt(h.get("AlmacenID")) or 0) or None,
                "estado": estado or None, "en_curso": 1 if estado in ("Abierto", "Conteo Iniciado") else 0,
                "momento": _momento(h.get("FechaCierre")) or _momento(h.get("FechaCreacion")),
                "teorico": _dec(d.get("Stock_Snapshot")), "fisico": _dec(d.get("Total_Convertido")),
                "contado": contado, "diferencia": _dec(d.get("Diferencia")) if contado else None,
                "reemplazado_por": reemplazo.get(cid, (None, None))[0],
                "esperada": _dec(d.get("Cantidad_Esperada")),
                "recibida_logistica": _dec(d.get("Cantidad_Recibida_Logistica")),
                "entrada_erp": (_txt(h.get("EntradaERP_Datos")) or None),
            }
            firma = (estado, fila["teorico"], fila["fisico"], fila["diferencia"], contado)
            previa = actual.get(det_id)
            if previa is not None and previa == firma:
                iguales += 1
                continue
            if previa is not None:
                versionados += 1
            nuevos.append(fila)

        if nuevos:
            cur.fast_executemany = True
            # Lo anterior deja de ser vigente; nada se borra.
            for f in nuevos:
                if f["detalle_id"] in actual:
                    cur.execute("""UPDATE mod.fct_conteo_wms SET es_vigente = 0, vigente_hasta = ?
                                   WHERE detalle_id = ? AND es_vigente = 1""", sello, f["detalle_id"])
            cols = ("detalle_id vigente_desde conteo_id articulo_id raiz_id padre_id tipo_origen origen almacen_id "
                    "estado en_curso momento teorico fisico contado diferencia reemplazado_por esperada "
                    "recibida_logistica entrada_erp").split()
            sql = "INSERT INTO mod.fct_conteo_wms (%s) VALUES (%s)" % (", ".join(cols), ", ".join("?" * len(cols)))
            datos = [tuple(sello if c == "vigente_desde" else f[c] for c in cols) for f in nuevos]
            cur.executemany(sql, datos)
        print("  renglones nuevos: %d · versionados: %d · sin cambio: %d" % (len(nuevos) - versionados, versionados, iguales))
        n = cur.execute("SELECT COUNT(*) FROM mod.fct_conteo_wms WHERE es_vigente = 1").fetchone()[0]
        print("  mod.fct_conteo_wms: %d renglones vigentes" % n)
        return len(nuevos)


# ── La revision: lo que el incremental no ve ────────────────────────────────

REVISION_DIAS = 60
CLASES_QUE_MUTAN = (26,)     # transito de ruta: con cantidad mientras el envio esta abierto, en cero al cerrarlo


def revisar_kardex(dias=REVISION_DIAS):
    """
    Relee del ERP lo que puede haber cambiado despues de cargado, y lo corrige.

    El incremental por RowID solo trae renglones NUEVOS. Pero el ERP edita en
    sitio los de transito de ruta (clase 26): escribe la cantidad mientras el
    envio esta abierto y la pone en cero al cerrarlo, en la misma fila. La base
    los tenia con cantidad y el ERP ya en cero: siete de los treinta articulos
    con mas movimiento diferian por eso (30/09/2026). Y un renglon borrado en
    el ERP se quedaba aqui para siempre.

    Se relee: (a) todo lo de los ultimos `dias`, (b) los renglones de las
    clases que mutan que aqui siguen con cantidad, de cualquier fecha. Lo que
    cambio se corrige en stg y en mod (cantidad, firmada, costo, valor); lo que
    ya no esta en el ERP se marca con borrado_en_origen_ts, no se borra. Una
    edicion manual de hace mas de `dias` no se ve: eso queda dicho.
    """
    from src import sic
    hoy = dt.date.today()
    desde = (hoy - dt.timedelta(days=dias)).isoformat()
    ahora = dt.datetime.now().replace(microsecond=0)
    resultado = {"releidos": 0, "editados": 0, "borrados": 0}
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            fuente = "ERP_" + emp
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id
                           VALUES (?, 'TinvMovimientosDetalle', 'revision', ?, ?, 'corriendo')""",
                        fuente, dt.datetime.fromisoformat(desde), ahora)
            lote_id = cur.fetchone()[0]

            # (b) los que mutan y aqui siguen con cantidad, de cualquier fecha
            vivos = [int(r[0]) for r in cur.execute("""
                SELECT rowid_origen FROM mod.fct_movimiento
                WHERE empresa = ? AND clase_id IN ({c}) AND cantidad <> 0 AND borrado_en_origen_ts IS NULL""".format(
                    c=",".join(str(c) for c in CLASES_QUE_MUTAN)), emp).fetchall()]
            filtro = "m.Fecha >= '%s'" % desde
            if vivos:
                filtro = "(%s OR d.RowID IN (%s))" % (filtro, ",".join(str(x) for x in vivos))
            df = sic.consultar("""
                SELECT d.RowID, d.Cantidad, d.Costo
                FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
                JOIN {b}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID
                WHERE d.AlmacenID IN {alc} AND {f}""".format(b=base_erp, alc=ALCANCE, f=filtro), base_erp)
            erp = {int(r.RowID): (round(_flo(r.Cantidad) or 0.0, 4), round(_flo(r.Costo) or 0.0, 4)) for r in df.itertuples()}

            aca = {int(r[0]): (round(float(r[1]), 4), round(float(r[2] or 0), 4)) for r in cur.execute("""
                SELECT f.rowid_origen, f.cantidad, f.rd_costo FROM mod.fct_movimiento f
                WHERE f.empresa = ? AND f.borrado_en_origen_ts IS NULL
                  AND (f.fecha_documento >= ? OR f.rowid_origen IN (SELECT rowid_origen FROM mod.fct_movimiento
                       WHERE empresa = ? AND clase_id IN ({c}) AND cantidad <> 0))""".format(
                    c=",".join(str(c) for c in CLASES_QUE_MUTAN)), emp, desde, emp).fetchall()}

            editados = [(k, erp[k][0], erp[k][1]) for k in aca if k in erp
                        and (abs(erp[k][0] - aca[k][0]) > 0.00005 or abs(erp[k][1] - aca[k][1]) > 0.005)]
            for k, cant, costo in editados:
                cur.execute("""UPDATE stg.erp_movimiento_det SET cantidad = ?, costo = ?, extraido_ts = ?
                               WHERE empresa = ? AND rowid_origen = ?""", cant, costo, ahora, emp, k)
                cur.execute("""UPDATE f SET cantidad = ?, rd_costo = ?,
                                   cantidad_firmada = CASE WHEN c.accion = 'Entrada' THEN ? ELSE -? END,
                                   rd_valor = CAST(? * ? AS decimal(18,2))
                               FROM mod.fct_movimiento f LEFT JOIN mod.dim_clase_movimiento c ON c.clase_id = f.clase_id
                               WHERE f.empresa = ? AND f.rowid_origen = ?""",
                            cant, costo, cant, cant, cant, costo, emp, k)

            # Lo borrado en el origen, sobre TODO el alcance: solo los RowID, que pesan poco.
            todos = {int(r.RowID) for r in sic.consultar("""
                SELECT d.RowID FROM {b}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
                WHERE d.AlmacenID IN {alc}""".format(b=base_erp, alc=ALCANCE), base_erp).itertuples()}
            mios = [int(r[0]) for r in cur.execute(
                "SELECT rowid_origen FROM mod.fct_movimiento WHERE empresa = ? AND borrado_en_origen_ts IS NULL", emp).fetchall()]
            borrados = [k for k in mios if k not in todos]
            for i in range(0, len(borrados), LOTE):
                cur.executemany("UPDATE mod.fct_movimiento SET borrado_en_origen_ts = ? WHERE empresa = ? AND rowid_origen = ?",
                                [(ahora, emp, k) for k in borrados[i:i + LOTE]])

            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                           WHERE extraccion_id = ?""", len(erp), len(editados), dt.datetime.now().replace(microsecond=0), lote_id)
            print("  %s (revision): %6d releidos · %d editados en el origen · %d borrados en el origen · %d transitos con cantidad"
                  % (emp, len(erp), len(editados), len(borrados), len(vivos)))
            resultado["releidos"] += len(erp); resultado["editados"] += len(editados); resultado["borrados"] += len(borrados)
    return resultado


# ── La foto diaria ──────────────────────────────────────────────────────────

def cargar_foto(fecha=None, rehacer=False, refrescar=True):
    """
    foto.existencia_diaria para un dia: por empresa, almacen y articulo, lo que
    el ERP tiene GUARDADO (TinvArticulosAlmacenes.Exist) contra la SUMA del
    kardex hasta ese dia, y si ese dia hubo movimiento.

    La existencia guardada solo existe hoy: el ERP la pisa con cada movimiento
    y no guarda historia. Por eso la foto se toma cada dia, y por eso una foto
    de un dia pasado lleva exist_guardada y descuadre en NULL: el saldo del
    kardex si se puede fechar hacia atras, lo guardado no.

    Antes de la foto de hoy se refresca el kardex (refrescar=True): si la
    existencia se lee a las 19:00 y el kardex se cargo a las 14:00, cada
    movimiento de la tarde saldria como descuadre.

    Solo entran las filas con existencia, saldo o movimiento distinto de cero.
    Una foto ya tomada no se pisa: rehacer=True la borra y la toma otra vez, y
    queda una extraccion nueva en ctl. La de HOY se puede rehacer cuantas veces
    haga falta (lo guardado se lee otra vez). La de un dia PASADO que se tomo
    en vivo no se rehace nunca: trae la existencia guardada de ese dia, que ya
    no existe en ningun otro sitio. El 01/10/2026 un banco de pruebas rehizo la
    del 30/09 y hubo que reconstruirla con lo que R13 habia anotado.
    """
    hoy = dt.date.today()
    fecha = dt.date.fromisoformat(str(fecha)) if fecha else hoy
    if fecha > hoy:
        raise SystemExit("no hay foto del futuro: %s" % fecha)
    es_hoy = fecha == hoy
    if es_hoy and refrescar:
        print("  kardex al dia antes de la foto:")
        cargar_kardex()
        cargar_movimientos()
        revisar_kardex()
        cargar_transacciones()

    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        habia = cur.execute("SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ?", fecha).fetchone()[0]
        if habia and not rehacer:
            print("  la foto del %s ya estaba tomada (%d filas); --rehacer para repetirla" % (fecha, habia))
            return 0
        if habia and not es_hoy and cur.execute("SELECT COUNT(*) FROM foto.existencia_diaria WHERE fecha = ? AND exist_guardada IS NOT NULL",
                                                fecha).fetchone()[0]:
            print("  la foto del %s se tomo en vivo y trae la existencia guardada de ese dia, que el ERP ya no conserva: no se rehace" % fecha)
            return 0
        ahora = dt.datetime.now().replace(microsecond=0)
        cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, inicio_ts, estado)
                       OUTPUT INSERTED.extraccion_id VALUES ('ERP', ?, 'foto', ?, ?, 'corriendo')""",
                    "foto/" + fecha.isoformat(), dt.datetime.combine(fecha, dt.time()), ahora)
        lote_id = cur.fetchone()[0]
        if habia:
            cur.execute("DELETE FROM foto.existencia_diaria WHERE fecha = ?", fecha)
            print("  se borran las %d filas de la foto anterior del %s" % (habia, fecha))

        # Lo guardado en el ERP, solo hoy.
        exist = {}
        if es_hoy:
            from src import sic
            for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
                df = sic.consultar("""
                    SELECT AlmacenID, ArticuloID, Exist
                    FROM {b}.dbo.TinvArticulosAlmacenes WITH (NOLOCK)
                    WHERE AlmacenID IN {alc}""".format(b=base_erp, alc=ALCANCE), base_erp)
                for r in df.itertuples():
                    exist[(emp, int(r.AlmacenID), _txt(r.ArticuloID))] = round(_flo(r.Exist) or 0.0, 4)

        # La suma del kardex hasta el dia, y si ese dia hubo movimiento.
        saldo = {}
        for r in cur.execute("""
            SELECT empresa, almacen_id, articulo_id,
                   SUM(cantidad_firmada) AS saldo,
                   SUM(CASE WHEN fecha_documento = ? THEN 1 ELSE 0 END) AS del_dia
            FROM mod.fct_movimiento
            WHERE fecha_documento <= ? AND borrado_en_origen_ts IS NULL
            GROUP BY empresa, almacen_id, articulo_id""", fecha, fecha).fetchall():
            saldo[(r[0].strip(), int(r[1]), r[2])] = (round(float(r[3]), 4), int(r[4]) > 0)

        filas = []
        for k in sorted(set(exist) | set(saldo)):
            e = exist.get(k)
            sk, movio = saldo.get(k, (0.0, False))
            if not e and not sk and not movio:
                continue
            filas.append((fecha, k[0], k[1], k[2], e, sk,
                          None if e is None else round(e - sk, 4), 1 if movio else 0, lote_id))
        for i in range(0, len(filas), LOTE):
            cur.executemany("""INSERT INTO foto.existencia_diaria
                (fecha, empresa, almacen_id, articulo_id, exist_guardada, saldo_kardex, descuadre, tuvo_movimiento, extraccion_id)
                VALUES (?,?,?,?,?,?,?,?,?)""", filas[i:i + LOTE])
        cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                       WHERE extraccion_id = ?""", len(filas), len(filas), dt.datetime.now().replace(microsecond=0), lote_id)

        con_exist = sum(1 for f in filas if f[4])
        desc = [f for f in filas if f[6] is not None and abs(f[6]) > 0.0005]
        neg = sum(1 for f in filas if (f[4] if f[4] is not None else f[5]) < 0)
        print("  foto del %s (lote %d): %d filas · %d con existencia guardada · %d descuadradas · %d en negativo · %d con movimiento"
              % (fecha, lote_id, len(filas), con_exist, len(desc), neg, sum(f[7] for f in filas)))
        return len(filas)


def fotos_pasadas(desde, hasta, rehacer=False):
    """Fotos de un rango de dias ya pasados: solo el saldo del kardex, sin lo guardado."""
    d = dt.date.fromisoformat(desde)
    fin = dt.date.fromisoformat(hasta)
    n = 0
    while d <= fin:
        n += cargar_foto(d, rehacer=rehacer, refrescar=False)
        d += dt.timedelta(days=1)
    return n


# ── Las recepciones: la compra del ERP y la tarea del WMS ───────────────────

def cargar_recepciones():
    """
    TsupRecepcionMercancias(+Detalle) -> stg.erp_recepcion(_det) -> mod.fct_recepcion_erp,
    y TsupProveedores -> mod.dim_proveedor.

    COMPLETA cada vez, no incremental: una recepcion se EDITA despues de creada
    (Transito -> Completa; Recibido y Pendiente cambian) y son 6,700 cabeceras
    y 13,100 renglones en siete anos: releerlo entero cuesta un segundo y no
    deja huecos. stg guarda la ultima copia; mod se actualiza en sitio, que es
    lo que su tabla permite (no lleva historia).
    """
    from src import sic
    ahora = dt.datetime.now().replace(microsecond=0)
    total = 0
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            fuente = "ERP_" + emp
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id VALUES (?, 'TsupRecepcionMercancias', 'completa', ?, 'corriendo')""",
                        fuente, ahora)
            lote_id = cur.fetchone()[0]
            cab = sic.consultar("""
                SELECT rm.RowID, rm.RecepcionID, rm.Fecha, rm.FechaFactura, rm.OrdenID, rm.FacturaID, rm.ComprobanteFiscalID,
                       rm.ReferenciaID, rm.ProveedorID, rm.SucursalID, rm.Estado, rm.Observacion, rm.Registros, rm.Cantidades, rm.MODIFICADO
                FROM {b}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK)
                WHERE rm.SucursalID IN {alc}""".format(b=base_erp, alc=ALCANCE), base_erp)
            det = sic.consultar("""
                SELECT d.RowID, d.RecepcionID, d.Registro, d.ArticuloID, d.Costo, d.Cantidad, d.CantidadOferta,
                       d.Ordenado, d.Recibido, d.Pendiente, d.MODIFICADO
                FROM {b}.dbo.TsupRecepcionMercanciasDetalle d WITH (NOLOCK)
                JOIN {b}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) ON rm.RecepcionID = d.RecepcionID
                WHERE rm.SucursalID IN {alc}""".format(b=base_erp, alc=ALCANCE), base_erp)
            cur.execute("DELETE FROM stg.erp_recepcion_det WHERE empresa = ?", emp)
            cur.execute("DELETE FROM stg.erp_recepcion WHERE empresa = ?", emp)
            filas = [(lote_id, emp, int(r.RowID), int(r.RecepcionID), r.Fecha, r.FechaFactura,
                      (str(int(r.OrdenID)) if r.OrdenID is not None and not (isinstance(r.OrdenID, float) and r.OrdenID != r.OrdenID) else None),
                      _txt(r.FacturaID) or None, _txt(r.ComprobanteFiscalID) or None, _txt(r.ReferenciaID) or None,
                      int(r.ProveedorID) if r.ProveedorID is not None and r.ProveedorID == r.ProveedorID else None,
                      int(r.SucursalID) if r.SucursalID is not None else None, _txt(r.Estado) or None,
                      (_txt(r.Observacion) or None), int(r.Registros) if r.Registros is not None and r.Registros == r.Registros else None,
                      _flo(r.Cantidades), r.MODIFICADO, ahora) for r in cab.itertuples()]
            for i in range(0, len(filas), LOTE):
                cur.executemany("""INSERT INTO stg.erp_recepcion (extraccion_id, empresa, rowid_origen, recepcion_id, fecha, fecha_factura,
                    orden_id, factura_id, ncf, referencia_id, proveedor_id, sucursal_id, estado, observacion, registros, cantidades,
                    modificado, extraido_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", filas[i:i + LOTE])
            dets = [(lote_id, emp, int(r.RowID), int(r.RecepcionID), int(r.Registro), _txt(r.ArticuloID), _flo(r.Costo),
                     _flo(r.Cantidad) or 0.0, _flo(r.CantidadOferta), _flo(r.Ordenado), _flo(r.Recibido), _flo(r.Pendiente),
                     r.MODIFICADO, ahora) for r in det.itertuples()]
            for i in range(0, len(dets), LOTE):
                cur.executemany("""INSERT INTO stg.erp_recepcion_det (extraccion_id, empresa, rowid_origen, recepcion_id, registro,
                    articulo_id, costo, cantidad, cantidad_oferta, ordenado, recibido, pendiente, modificado, extraido_ts)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", dets[i:i + LOTE])
            # Al modelo, en sitio. Si un renglon se repite dentro de la recepcion, manda el RowID mayor.
            n = cur.execute("""
                MERGE mod.fct_recepcion_erp AS t
                USING (SELECT * FROM (
                    SELECT c.empresa, c.recepcion_id, d.registro, d.articulo_id, c.orden_id, c.factura_id, c.ncf, c.proveedor_id,
                           c.sucursal_id, CAST(c.fecha AS date) AS fecha, CAST(c.fecha_factura AS date) AS fecha_factura,
                           CAST(d.cantidad AS decimal(18,4)) AS cantidad, CAST(ISNULL(d.cantidad_oferta, 0) AS decimal(18,4)) AS cantidad_oferta,
                           CAST(d.cantidad + ISNULL(d.cantidad_oferta, 0) AS decimal(18,4)) AS cantidad_total,
                           CAST(d.recibido AS decimal(18,4)) AS recibido, CAST(d.pendiente AS decimal(18,4)) AS pendiente,
                           CAST(d.costo AS decimal(18,4)) AS rd_costo, c.estado,
                           ROW_NUMBER() OVER (PARTITION BY c.empresa, c.recepcion_id, d.registro ORDER BY d.rowid_origen DESC) AS rn
                    FROM stg.erp_recepcion c
                    JOIN stg.erp_recepcion_det d ON d.empresa = c.empresa AND d.recepcion_id = c.recepcion_id
                    WHERE c.empresa = ?) q WHERE rn = 1) AS s
                ON t.empresa = s.empresa AND t.recepcion_id = s.recepcion_id AND t.registro = s.registro
                WHEN MATCHED THEN UPDATE SET articulo_id = s.articulo_id, orden_id = s.orden_id, factura = s.factura_id, ncf = s.ncf,
                     proveedor_id = s.proveedor_id, sucursal_id = s.sucursal_id, fecha = s.fecha, fecha_factura = s.fecha_factura,
                     cantidad = s.cantidad, cantidad_oferta = s.cantidad_oferta, cantidad_total = s.cantidad_total,
                     recibido = s.recibido, pendiente = s.pendiente, rd_costo = s.rd_costo, estado = s.estado
                WHEN NOT MATCHED THEN INSERT (empresa, recepcion_id, registro, articulo_id, orden_id, factura, ncf, proveedor_id,
                     sucursal_id, fecha, fecha_factura, cantidad, cantidad_oferta, cantidad_total, recibido, pendiente, rd_costo, estado)
                     VALUES (s.empresa, s.recepcion_id, s.registro, s.articulo_id, s.orden_id, s.factura_id, s.ncf, s.proveedor_id,
                     s.sucursal_id, s.fecha, s.fecha_factura, s.cantidad, s.cantidad_oferta, s.cantidad_total, s.recibido, s.pendiente,
                     s.rd_costo, s.estado);""", emp).rowcount
            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                           WHERE extraccion_id = ?""", len(filas) + len(dets), len(filas) + len(dets),
                        dt.datetime.now().replace(microsecond=0), lote_id)
            print("  %s: %5d recepciones, %6d renglones · %d renglones en el modelo" % (emp, len(filas), len(dets), n))
            total += len(dets)

        # Los proveedores: DPE manda; OPT solo agrega los que DPE no tiene.
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            prov = sic.consultar("SELECT ProveedorID, Nombre, RNC FROM {b}.dbo.TsupProveedores WITH (NOLOCK)".format(b=base_erp), base_erp)
            filas = [(int(r.ProveedorID), (_txt(r.Nombre) or None), (_txt(r.RNC) or None)) for r in prov.itertuples()
                     if r.ProveedorID is not None and r.ProveedorID == r.ProveedorID]
            for pid, nombre, rnc in filas:
                if emp == "DPE":
                    cur.execute("""MERGE mod.dim_proveedor AS t USING (SELECT ? AS id) AS s ON t.proveedor_id = s.id
                                   WHEN MATCHED THEN UPDATE SET nombre = ?, rnc = ?
                                   WHEN NOT MATCHED THEN INSERT (proveedor_id, nombre, rnc) VALUES (?, ?, ?);""",
                                pid, nombre, rnc, pid, nombre, rnc)
                else:
                    cur.execute("""IF NOT EXISTS (SELECT 1 FROM mod.dim_proveedor WHERE proveedor_id = ?)
                                   INSERT INTO mod.dim_proveedor (proveedor_id, nombre, rnc) VALUES (?, ?, ?)""", pid, pid, nombre, rnc)
            print("  %s: %d proveedores" % (emp, len(filas)))
    return total


def cargar_recepciones_wms(lote_id=None):
    """
    stg.wms_hoja -> mod.fct_recepcion_wms: la tarea de recepcion (TipoOrigen =
    Recepcion), con lo que Compras tecleo (EntradaERP_Datos), lo que Logistica
    anoto (Transporte_Datos: placa, chofer, documentos, fotos) y las sumas de sus
    renglones. Se actualiza en sitio por conteo_id.
    """
    with B.conexion() as con:
        cur = con.cursor()
        if lote_id is None:
            fila = cur.execute("""SELECT TOP 1 extraccion_id FROM ctl.extraccion
                                  WHERE fuente = 'WMS' AND estado = 'ok' ORDER BY extraccion_id DESC""").fetchone()
            if not fila:
                raise SystemExit("no hay ninguna instantanea cargada; corre --wms")
            lote_id = fila[0]
        hojas = _hojas_desde_stg(cur, lote_id)
        sello = dt.datetime.now().replace(microsecond=0)

        # Las sumas y las ordenes, por tarea.
        suma = {}
        for d in hojas["WMS_Conteos_Detalle"]:
            cid = _txt(d.get("ConteoID"))
            g = suma.setdefault(cid, {"esperado": 0.0, "recibido": None, "averias": 0.0, "lineas": 0, "ordenes": []})
            g["lineas"] += 1
            g["esperado"] += _flo(d.get("Cantidad_Esperada")) or 0.0
            g["averias"] += _flo(d.get("Cantidad_Averiada")) or 0.0
            rec = d.get("Cantidad_Recibida_Logistica")
            if _txt(rec) != "":
                g["recibido"] = (g["recibido"] or 0.0) + (_flo(rec) or 0.0)
            try:
                for o in json.loads(_txt(d.get("Metadata_Ordenes")) or "[]"):
                    orden = _txt((o or {}).get("orden")) if isinstance(o, dict) else ""
                    if orden and orden not in g["ordenes"]:
                        g["ordenes"].append(orden)
            except ValueError:
                pass

        n = 0
        for h in hojas["WMS_Conteos_Header"]:
            if _txt(h.get("TipoOrigen")) != "Recepcion":
                continue
            cid = _txt(h.get("ConteoID"))
            if not cid:
                continue
            g = suma.get(cid, {"esperado": 0.0, "recibido": None, "averias": 0.0, "lineas": 0, "ordenes": []})
            ref = _txt(h.get("ReferenciaOrigen"))
            partes = ref.split(" - ")
            proveedor = partes[1].strip() if len(partes) >= 2 else ref
            try:
                transp = json.loads(_txt(h.get("Transporte_Datos")) or "{}") or {}
            except ValueError:
                transp = {}
            if not isinstance(transp, dict):
                transp = {}
            entrada_cruda = _txt(h.get("EntradaERP_Datos"))
            try:
                entradas = json.loads(entrada_cruda) if entrada_cruda else []
            except ValueError:
                entradas = []
            if not isinstance(entradas, list):
                entradas = [{"doc": "", "entryID": entrada_cruda}] if entrada_cruda.isdigit() else []
            momento = _momento(h.get("FechaCreacion"))
            fila = (momento, momento.date() if momento else None, int(_txt(h.get("AlmacenID")) or 0) or None,
                    ref[:120] or None, proveedor[:120] or None, _txt(h.get("Estado")) or None, _txt(h.get("Estado_Logistica")) or None,
                    _txt(transp.get("placa"))[:30] or None, _txt(transp.get("chofer"))[:80] or None,
                    json.dumps([str(x) for x in (transp.get("docs") or []) if x], ensure_ascii=False)[:400],
                    len([f for f in (transp.get("fotos") or []) if f]),
                    json.dumps(entradas, ensure_ascii=False) if entradas else None,
                    json.dumps(g["ordenes"], ensure_ascii=False)[:400],
                    round(g["esperado"], 4), None if g["recibido"] is None else round(g["recibido"], 4), round(g["averias"], 4),
                    g["lineas"], lote_id, sello)
            cur.execute("""
                MERGE mod.fct_recepcion_wms AS t USING (SELECT ? AS id) AS s ON t.conteo_id = s.id
                WHEN MATCHED THEN UPDATE SET fecha_registro = ?, fecha = ?, almacen_id = ?, referencia = ?, proveedor = ?, estado = ?,
                     estado_logistica = ?, placa = ?, chofer = ?, documentos = ?, fotos = ?, entradas_tecleadas = ?, ordenes = ?,
                     esperado = ?, recibido = ?, averias = ?, lineas = ?, extraccion_id = ?, cargado_ts = ?
                WHEN NOT MATCHED THEN INSERT (conteo_id, fecha_registro, fecha, almacen_id, referencia, proveedor, estado, estado_logistica,
                     placa, chofer, documentos, fotos, entradas_tecleadas, ordenes, esperado, recibido, averias, lineas, extraccion_id, cargado_ts)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);""",
                        cid, *fila, cid, *fila)
            n += 1
        t = cur.execute("SELECT COUNT(*), SUM(CASE WHEN recibido IS NULL THEN 1 ELSE 0 END) FROM mod.fct_recepcion_wms").fetchone()
        print("  mod.fct_recepcion_wms: %d tareas de recepcion en la instantanea · %d en total, %d sin confirmar por Logistica" % (n, t[0], t[1] or 0))
        return n


# ── Las transacciones: el documento manual con su observacion y su hora ─────

DIAS_GUARDA = 2      # holgura entre la fecha del movimiento y la de su transaccion


def cargar_transacciones():
    """
    TinvTransacciones -> stg.erp_transaccion -> mod.fct_transaccion (con historia).

    COMPLETA cada vez: 5 mil transacciones en siete anos, y cambian (Abierta ->
    Completa, la observacion se corrige). MODIFICADO trae la hora real de
    registro, que el kardex no tiene: de ahi sale R15. La observacion pasa por
    el lector (src/lectura.py) y deja escrito que tipos reconoce, que conteo,
    documento u hallazgo cita y si el ajuste es auditable.

    Despues enlaza cada movimiento manual con su transaccion: mismo numero,
    misma sucursal y a +-2 dias. Sin la guarda de fecha, un numero que se repite
    en otro ano arrastra la observacion equivocada.
    """
    from src import sic
    import control_ajustes as K
    ahora = dt.datetime.now().replace(microsecond=0)
    total = {"leidas": 0, "nuevas": 0, "enlazados": 0}
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            fuente = "ERP_" + emp
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id VALUES (?, 'TinvTransacciones', 'completa', ?, 'corriendo')""", fuente, ahora)
            lote_id = cur.fetchone()[0]
            df = sic.consultar("""
                SELECT RowID, TransaccionID, ClaseMovimientoID, SucursalID, Fecha, Observacion, Estado, CostoTotal, Registros,
                       Cantidades, MODIFICADO
                FROM {b}.dbo.TinvTransacciones WITH (NOLOCK)
                WHERE SucursalID IN {alc}""".format(b=base_erp, alc=ALCANCE), base_erp)
            # Una fila por (transaccion, clase): si se repite, manda el RowID mayor.
            por = {}
            for r in sorted(df.itertuples(), key=lambda x: int(x.RowID)):
                por[(int(r.TransaccionID), int(r.ClaseMovimientoID))] = r
            cur.execute("DELETE FROM stg.erp_transaccion WHERE empresa = ?", emp)
            ent = lambda v: int(v) if v is not None and v == v else None   # noqa: E731
            filas = [(lote_id, emp, k[0], k[1], ent(r.SucursalID), _ts(r.Fecha), (_txt(r.Observacion)[:255] or None), _txt(r.Estado)[:15] or None,
                      _flo(r.CostoTotal), ent(r.Registros), _flo(r.Cantidades), _ts(r.MODIFICADO), ahora) for k, r in por.items()]
            for i in range(0, len(filas), LOTE):
                cur.executemany("""INSERT INTO stg.erp_transaccion (extraccion_id, empresa, transaccion_id, clase_id, sucursal_id, fecha,
                    observacion, estado, costo_total, registros, cantidades, modificado, extraido_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                filas[i:i + LOTE])
            actual = {}
            for r in cur.execute("""SELECT transaccion_id, clase_id, fecha, estado, registros, cantidades, rd_costo_total, observacion
                                    FROM mod.fct_transaccion WHERE empresa = ? AND es_vigente = 1""", emp).fetchall():
                actual[(int(r[0]), int(r[1]))] = _firma(r[2], _txt(r[3]), r[4], None if r[5] is None else round(float(r[5]), 4),
                                                        None if r[6] is None else round(float(r[6]), 2), _txt(r[7]))
            nuevas = []
            for k, r in por.items():
                fecha = _ts(r.Fecha)
                obs = _txt(r.Observacion)[:500]
                cant = None if _flo(r.Cantidades) is None else round(_flo(r.Cantidades), 4)
                costo = None if _flo(r.CostoTotal) is None else round(_flo(r.CostoTotal), 2)
                firma = _firma(fecha.date() if fecha else None, _txt(r.Estado)[:15], ent(r.Registros), cant, costo, obs)
                if actual.get(k) == firma:
                    continue
                c = K.citas(obs)
                aud = K.auditable(obs, k[1])[0]
                nuevas.append((emp, k[0], k[1], ent(r.SucursalID), fecha.date() if fecha else None, _txt(r.Estado)[:15] or None,
                               ent(r.Registros), cant, costo, obs or None, _ts(r.MODIFICADO), ",".join(c["tipos"])[:300] or None,
                               (c["conteo"] or None), (c["documento"] or None), c["hallazgo"], None if aud is None else (1 if aud else 0)))
            sello = dt.datetime.now().replace(microsecond=0)
            for n in nuevas:
                if (n[1], n[2]) in actual:
                    cur.execute("""UPDATE mod.fct_transaccion SET es_vigente = 0, vigente_hasta = ?
                                   WHERE empresa = ? AND transaccion_id = ? AND clase_id = ? AND es_vigente = 1""", sello, n[0], n[1], n[2])
            for i in range(0, len(nuevas), LOTE):
                cur.executemany("""INSERT INTO mod.fct_transaccion (empresa, transaccion_id, clase_id, vigente_desde, sucursal_id, fecha, estado,
                    registros, cantidades, rd_costo_total, observacion, registrado_ts, lectura_obs, conteo_citado, documento_citado,
                    hallazgo_citado, auditable) VALUES (?, ?, ?, '%s', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""" % sello.isoformat(sep=" "),
                                nuevas[i:i + LOTE])
            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                           WHERE extraccion_id = ?""", len(df), len(filas), dt.datetime.now().replace(microsecond=0), lote_id)
            print("  %s: %5d transacciones · %d versiones nuevas en mod.fct_transaccion" % (emp, len(filas), len(nuevas)))
            total["leidas"] += len(filas)
            total["nuevas"] += len(nuevas)
        n = cur.execute("""
            UPDATE f SET transaccion_id = t.transaccion_id
            FROM mod.fct_movimiento f
            JOIN mod.fct_transaccion t ON t.empresa = f.empresa AND t.es_vigente = 1 AND t.transaccion_id = f.documento
                 AND t.sucursal_id = f.sucursal_id AND ABS(DATEDIFF(day, t.fecha, f.fecha_documento)) <= ?
            WHERE f.transaccion_id IS NULL""", DIAS_GUARDA).rowcount
        total["enlazados"] = n
        print("  movimientos enlazados con su transaccion: %d nuevos" % n)
    return total


# ── Las devoluciones de venta ───────────────────────────────────────────────

def cargar_devoluciones(desde=None):
    """
    TvenDevoluciones(+Detalle) -> mod.fct_devolucion, por devolucion y articulo,
    con la factura de origen y lo que ESA factura trae de la familia del master
    (en unidades del master). Se trae la factura citada y nada mas: las ventas
    son 528 mil renglones y para R07 solo hace falta la de origen.

    Se recarga desde `desde` (sin el, 90 dias): una devolucion se puede anular
    despues. Lo anterior queda como estaba.
    """
    from src import sic
    hoy = dt.date.today()
    desde = dt.date.fromisoformat(str(desde)) if desde else hoy - dt.timedelta(days=90)
    ahora = dt.datetime.now().replace(microsecond=0)
    total = 0
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            fuente = "ERP_" + emp
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id VALUES (?, 'TvenDevoluciones', 'completa', ?, ?, 'corriendo')""",
                        fuente, dt.datetime.combine(desde, dt.time()), ahora)
            lote_id = cur.fetchone()[0]
            df = sic.consultar("""
                SELECT x.*,
                       (SELECT SUM(fd.Cantidad * COALESCE(depf.Factor, 1))
                        FROM {b}.dbo.TvenFacturasDetalle fd WITH (NOLOCK)
                        LEFT JOIN {d}.dbo.TinvArticulosDependientes depf WITH (NOLOCK) ON depf.ArticuloID = fd.ArticuloID
                        WHERE fd.DocumentoID = x.DocFactura AND COALESCE(depf.MasterID, fd.ArticuloID) = x.MasterID) AS Facturada
                FROM (SELECT dv.SucursalID AS Suc, dv.DevolucionID AS Dev, CAST(dv.DocumentoID AS varchar(30)) AS DevDoc,
                             CAST(dv.Fecha AS date) AS Fecha, dv.Estado, dv.FacturaID, dv.SucursalIDfactura AS SucFactura,
                             MAX(LEFT(ISNULL(dv.Observacion, ''), 255)) AS Observacion, dd.ArticuloID,
                             COALESCE(dep.MasterID, dd.ArticuloID) AS MasterID, COALESCE(dep.Factor, 1) AS Factor,
                             SUM(dd.Cantidad) AS Devuelta, SUM(dd.Neto) AS Neto, CAST(f.DocumentoID AS varchar(30)) AS DocFactura
                      FROM {b}.dbo.TvenDevoluciones dv WITH (NOLOCK)
                      JOIN {b}.dbo.TvenDevolucionesDetalle dd WITH (NOLOCK)
                           ON dd.DevolucionID = dv.DevolucionID AND dd.SucursalID = dv.SucursalID
                      LEFT JOIN {d}.dbo.TinvArticulosDependientes dep WITH (NOLOCK) ON dep.ArticuloID = dd.ArticuloID
                      LEFT JOIN {b}.dbo.TvenFacturas f WITH (NOLOCK) ON f.FacturaID = dv.FacturaID AND f.SucursalID = dv.SucursalIDfactura
                      WHERE dv.SucursalID NOT IN (0, 204) AND dv.Fecha >= '{f}' AND dd.Cantidad <> 0
                      GROUP BY dv.SucursalID, dv.DevolucionID, dv.DocumentoID, dv.Fecha, dv.Estado, dv.FacturaID, dv.SucursalIDfactura,
                               dd.ArticuloID, COALESCE(dep.MasterID, dd.ArticuloID), COALESCE(dep.Factor, 1), f.DocumentoID) x
                """.format(b=base_erp, d=DPE, f=desde.isoformat()), base_erp)
            ent = lambda v: int(v) if v is not None and v == v else None   # noqa: E731
            filas, vistas = [], set()
            for r in df.itertuples():
                k = (int(r.Suc), int(r.Dev), _cod(r.ArticuloID))
                if k in vistas:        # un articulo en dos masters: se queda con el primero
                    continue
                vistas.add(k)
                filas.append((emp, k[0], k[1], k[2], _cod(r.MasterID), round(_flo(r.Factor) or 1.0, 6), _txt(r.DevDoc)[:15] or None,
                              ("%d%d" % (k[0], k[1]))[:15], r.Fecha, _txt(r.Estado)[:15] or None, ent(r.FacturaID), ent(r.SucFactura),
                              _txt(r.DocFactura)[:15] or None, round(_flo(r.Devuelta) or 0.0, 4),
                              None if _flo(r.Facturada) is None else round(_flo(r.Facturada), 4),
                              round(_flo(r.Neto) or 0.0, 2), _txt(r.Observacion)[:255] or None, ahora))
            cur.execute("DELETE FROM mod.fct_devolucion WHERE empresa = ? AND fecha >= ?", emp, desde)
            for i in range(0, len(filas), LOTE):
                cur.executemany("""INSERT INTO mod.fct_devolucion (empresa, sucursal_id, devolucion_id, articulo_id, master_id, factor,
                    documento_id, doc_kardex, fecha, estado, factura_id, sucursal_factura, doc_factura, devuelta, facturada, rd_neto,
                    observacion, cargado_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", filas[i:i + LOTE])
            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                           WHERE extraccion_id = ?""", len(df), len(filas), dt.datetime.now().replace(microsecond=0), lote_id)
            n_dev = len({(f[1], f[2]) for f in filas})
            sin_fac = len({(f[1], f[2]) for f in filas if f[12] is None})
            print("  %s: %5d devoluciones, %6d renglones (desde %s) · %d sin factura de origen"
                  % (emp, n_dev, len(filas), desde, sin_fac))
            total += len(filas)
    return total


# ── Los envios y la linea de packing ────────────────────────────────────────

def _ts(v):
    """Un datetime del ERP (o NaT/None) a segundos, para guardarlo y compararlo."""
    if v is None or v != v:
        return None
    try:
        v = v.to_pydatetime()
    except AttributeError:
        pass
    return v.replace(microsecond=0)


def _firma(*vals):
    out = []
    for v in vals:
        if v is None:
            out.append("")
        elif hasattr(v, "isoformat"):
            out.append(v.isoformat()[:19])
        else:
            out.append(str(v).strip())
    return tuple(out)


def cargar_envios():
    """
    TvenFacturasEnvios(+Detalle) -> stg.erp_envio(_det) -> mod.fct_envio (con historia).

    COMPLETA cada vez: el estado del envio y su fecha de cierre de ruta se
    editan despues de creado, y son 2,500 envios y 15,000 renglones en total.
    Al modelo va una version por (envio, pedido) cada vez que algo de eso
    cambia; nada se borra.
    """
    from src import sic
    ahora = dt.datetime.now().replace(microsecond=0)
    total = {"envios": 0, "nuevas": 0}
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            fuente = "ERP_" + emp
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id VALUES (?, 'TvenFacturasEnvios', 'completa', ?, 'corriendo')""",
                        fuente, ahora)
            lote_id = cur.fetchone()[0]
            cab = sic.consultar("""
                SELECT RowID, EnvioID, Fecha, FechaEnvio, ChoferID, VehiculoID, SucursalID, Estado, Bultos, ComentarioRuta,
                       FechaCerradaRuta, Modificado
                FROM {b}.dbo.TvenFacturasEnvios WITH (NOLOCK)""".format(b=base_erp), base_erp)
            det = sic.consultar("""
                SELECT d.RowID, d.EnvioID, d.Registro, d.DocumentoID, d.Estado, d.Nota, d.Bultos, d.FechaEntrega, d.Hora,
                       d.EstadoRecepcion, d.Modificado
                FROM {b}.dbo.TvenFacturasEnviosDetalle d WITH (NOLOCK)""".format(b=base_erp), base_erp)
            cur.execute("DELETE FROM stg.erp_envio_det WHERE empresa = ?", emp)
            cur.execute("DELETE FROM stg.erp_envio WHERE empresa = ?", emp)
            ent = lambda v: int(v) if v is not None and v == v else None   # noqa: E731
            filas = [(lote_id, emp, int(r.RowID), int(r.EnvioID), _ts(r.Fecha), _ts(r.FechaEnvio), ent(r.ChoferID), ent(r.VehiculoID),
                      ent(r.SucursalID), _txt(r.Estado)[:20] or None, _txt(r.Bultos)[:60] or None, _txt(r.ComentarioRuta)[:255] or None,
                      _ts(r.FechaCerradaRuta), _ts(r.Modificado), ahora) for r in cab.itertuples()]
            for i in range(0, len(filas), LOTE):
                cur.executemany("""INSERT INTO stg.erp_envio (extraccion_id, empresa, rowid_origen, envio_id, fecha, fecha_envio, chofer_id,
                    vehiculo_id, sucursal_id, estado, bultos, comentario_ruta, fecha_cerrada_ruta, modificado, extraido_ts)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", filas[i:i + LOTE])
            dets = [(lote_id, emp, int(r.RowID), int(r.EnvioID), ent(r.Registro), _txt(r.DocumentoID)[:15], _txt(r.Estado)[:20] or None,
                     _txt(r.Nota)[:255] or None, _flo(r.Bultos), _ts(r.FechaEntrega), _txt(r.Hora)[:10] or None,
                     _txt(r.EstadoRecepcion)[:15] or None, _ts(r.Modificado), ahora) for r in det.itertuples() if _txt(r.DocumentoID)]
            for i in range(0, len(dets), LOTE):
                cur.executemany("""INSERT INTO stg.erp_envio_det (extraccion_id, empresa, rowid_origen, envio_id, registro, documento_id,
                    estado, nota, bultos, fecha_entrega, hora, estado_recepcion, modificado, extraido_ts)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", dets[i:i + LOTE])

            # Al modelo, con historia: una version nueva por (envio, pedido) solo si algo cambio.
            actual = {}
            for r in cur.execute("""SELECT envio_id, documento_id, fecha, fecha_envio, fecha_cerrada_ruta, estado, chofer_id, vehiculo_id,
                                           sucursal_id, estado_linea, fecha_entrega, estado_recepcion
                                    FROM mod.fct_envio WHERE empresa = ? AND es_vigente = 1""", emp).fetchall():
                actual[(int(r[0]), _txt(r[1]))] = _firma(*r[2:])
            porenv = {f[3]: f for f in filas}
            nuevas, vistas = [], set()
            for d in dets:
                c = porenv.get(d[3])
                if c is None:
                    continue
                llave = (d[3], d[5])
                if llave in vistas:
                    continue
                vistas.add(llave)
                fila = (c[4].date() if c[4] else None, c[5].date() if c[5] else None, c[12].date() if c[12] else None, c[9], c[6], c[7],
                        c[8], d[6], d[9], d[11])
                if actual.get(llave) == _firma(*fila):
                    continue
                nuevas.append((emp, d[3], d[5]) + fila)
            sello = dt.datetime.now().replace(microsecond=0)
            for n in nuevas:
                if (n[1], n[2]) in actual:
                    cur.execute("""UPDATE mod.fct_envio SET es_vigente = 0, vigente_hasta = ?
                                   WHERE empresa = ? AND envio_id = ? AND documento_id = ? AND es_vigente = 1""", sello, n[0], n[1], n[2])
            for i in range(0, len(nuevas), LOTE):
                cur.executemany("""INSERT INTO mod.fct_envio (empresa, envio_id, documento_id, vigente_desde, fecha, fecha_envio,
                    fecha_cerrada_ruta, estado, chofer_id, vehiculo_id, sucursal_id, estado_linea, fecha_entrega, estado_recepcion)
                    VALUES (?, ?, ?, '%s', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""" % sello.isoformat(sep=" "), nuevas[i:i + LOTE])
            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                           WHERE extraccion_id = ?""", len(filas) + len(dets), len(filas) + len(dets),
                        dt.datetime.now().replace(microsecond=0), lote_id)
            print("  %s: %4d envios, %6d renglones · %d versiones nuevas en mod.fct_envio" % (emp, len(filas), len(dets), len(nuevas)))
            total["envios"] += len(filas)
            total["nuevas"] += len(nuevas)
    return total


def cargar_packing(desde=None, hasta=None):
    """
    La linea de packing (envio x pedido x articulo) a mod.fct_packing, como la
    lee el Expediente (_expSqlPacking): pedido, cargado (confirmado), facturado
    sin anuladas, anulado, factura, cliente y fecha del pedido, con su lectura
    (pareo.lectura_packing) y, para lo cargado sin factura, el pedido GEMELO:
    otro pedido del mismo cliente con el mismo codigo facturado a +-1 dia. Sin
    el gemelo, el mismo camion contado dos veces sale como despacho sin factura.

    Entran los envios con Fecha en [desde, hasta] y, ademas, todos los que
    tienen transito de ruta con cantidad, de cualquier fecha: R05 los necesita.
    Se actualiza en sitio por su llave.
    """
    from src import sic
    hoy = dt.date.today()
    hasta = dt.date.fromisoformat(str(hasta)) if hasta else hoy
    desde = dt.date.fromisoformat(str(desde)) if desde else hasta - dt.timedelta(days=60)
    ahora = dt.datetime.now().replace(microsecond=0)
    total = {"filas": 0, "sin_factura": 0, "duplicados": 0}
    with B.conexion() as con:
        cur = con.cursor()
        cur.fast_executemany = True
        for base_erp, emp in ((DPE, "DPE"), (OPT, "OPT")):
            fuente = "ERP_" + emp
            cur.execute("""INSERT INTO ctl.extraccion (fuente, tabla_origen, modo, marca_desde, marca_hasta, inicio_ts, estado)
                           OUTPUT INSERTED.extraccion_id VALUES (?, 'packing', 'completa', ?, ?, ?, 'corriendo')""",
                        fuente, dt.datetime.combine(desde, dt.time()), dt.datetime.combine(hasta, dt.time()), ahora)
            lote_id = cur.fetchone()[0]
            con_transito = [str(r[0]) for r in cur.execute("""SELECT DISTINCT documento_id FROM mod.fct_movimiento
                WHERE empresa = ? AND clase_id = 26 AND cantidad <> 0 AND borrado_en_origen_ts IS NULL""", emp).fetchall()
                if str(r[0]).isdigit()]
            extra = (" OR env.EnvioID IN (%s)" % ",".join(con_transito)) if con_transito else ""
            fac = lambda cond: ("""ISNULL((SELECT SUM(fd.Cantidad) FROM {b}.dbo.TvenPedidosFacturas pf WITH (NOLOCK)
                    JOIN {b}.dbo.TvenFacturas f WITH (NOLOCK) ON f.DocumentoID = pf.DocumentoIDFactura
                    JOIN {b}.dbo.TvenFacturasDetalle fd WITH (NOLOCK) ON fd.DocumentoID = f.DocumentoID AND fd.ArticuloID = pd.ArticuloID
                    WHERE pf.DocumentoIDPedido = pd.DocumentoID AND %s), 0)""" % cond).format(b=base_erp)   # noqa: E731
            rows = sic.consultar("""
                SELECT CAST(env.EnvioID AS bigint) AS Envio, CAST(env.Fecha AS date) AS Fecha, CAST(env.FechaEnvio AS date) AS FE,
                       env.SucursalID AS Alm, env.Estado AS EstadoRuta, p.ClienteID AS Cliente, CAST(p.Fecha AS date) AS FechaPedido,
                       CAST(pd.DocumentoID AS varchar(30)) AS Pedido, pd.ArticuloID AS Codigo, SUM(pd.Cantidad) AS PED,
                       ISNULL((SELECT SUM(pdc.Cantidad) FROM {b}.dbo.TvenPedidosDetalleConfirmados pdc WITH (NOLOCK)
                               WHERE pdc.DocumentoID = pd.DocumentoID AND pdc.ArticuloID = pd.ArticuloID), 0) AS CNF,
                       %s AS FAC, %s AS FAC_ANULADA,
                       (SELECT MAX(CAST(pf.DocumentoIDFactura AS varchar(30))) FROM {b}.dbo.TvenPedidosFacturas pf WITH (NOLOCK)
                        WHERE pf.DocumentoIDPedido = pd.DocumentoID) AS Factura
                FROM {b}.dbo.TvenFacturasEnviosDetalle ed WITH (NOLOCK)
                JOIN {b}.dbo.TvenFacturasEnvios env WITH (NOLOCK) ON ed.EnvioID = env.EnvioID
                JOIN {b}.dbo.TvenPedidosDetalle pd WITH (NOLOCK) ON ed.DocumentoID = pd.DocumentoID
                JOIN {b}.dbo.TvenPedidos p WITH (NOLOCK) ON p.DocumentoID = pd.DocumentoID
                WHERE ((env.Fecha >= '{d}' AND env.Fecha < DATEADD(day, 1, '{h}'))%s)
                GROUP BY env.EnvioID, env.Fecha, env.FechaEnvio, env.SucursalID, env.Estado, pd.DocumentoID, pd.ArticuloID, p.ClienteID, p.Fecha
                """.format(b=base_erp, d=desde.isoformat(), h=hasta.isoformat()) % (fac("f.Estado <> 'Anulada'"), fac("f.Estado = 'Anulada'"), extra), base_erp)

            lineas, vistas = [], set()
            for r in rows.itertuples():
                llave = (int(r.Envio), _txt(r.Pedido), _cod(r.Codigo))
                if llave in vistas:
                    continue
                vistas.add(llave)
                cnf, fa, anul = _flo(r.CNF) or 0.0, _flo(r.FAC) or 0.0, _flo(r.FAC_ANULADA) or 0.0
                lineas.append({"envio": llave[0], "pedido": llave[1], "codigo": llave[2], "fecha": r.Fecha, "fe": r.FE or r.Fecha,
                               "alm": int(r.Alm) if r.Alm is not None and r.Alm == r.Alm else None, "estado_ruta": _txt(r.EstadoRuta)[:20],
                               "cliente": int(r.Cliente) if r.Cliente is not None and r.Cliente == r.Cliente else None,
                               "fecha_pedido": r.FechaPedido, "pedida": _flo(r.PED) or 0.0, "cargada": cnf, "facturada": fa, "anulada": anul,
                               "factura": _txt(r.Factura)[:15] or None, "lectura": P.lectura_packing(cnf, fa, anul),
                               "gemelo": None, "factura_gemela": None})
            # El gemelo, en una segunda consulta y solo con los candidatos.
            cand = [l for l in lineas if l["lectura"] == "SIN FACTURA" and l["cliente"] and l["fecha_pedido"]]
            for i in range(0, len(cand), 40):
                trozo = cand[i:i + 40]
                partes = []
                for c in trozo:
                    partes.append("""SELECT '%s' AS Pedido, '%s' AS Codigo,
                        MAX(CAST(p2.DocumentoID AS varchar(30))) AS GEM_PEDIDO, MAX(CAST(pf2.DocumentoIDFactura AS varchar(30))) AS GEM_FACTURA,
                        SUM(fd2.Cantidad) AS GEM_FAC
                        FROM {b}.dbo.TvenPedidos p2 WITH (NOLOCK)
                        JOIN {b}.dbo.TvenPedidosFacturas pf2 WITH (NOLOCK) ON pf2.DocumentoIDPedido = p2.DocumentoID
                        JOIN {b}.dbo.TvenFacturas f2 WITH (NOLOCK) ON f2.DocumentoID = pf2.DocumentoIDFactura AND f2.Estado <> 'Anulada'
                        JOIN {b}.dbo.TvenFacturasDetalle fd2 WITH (NOLOCK) ON fd2.DocumentoID = f2.DocumentoID AND fd2.ArticuloID = '%s'
                        WHERE p2.ClienteID = %d AND CAST(p2.DocumentoID AS varchar(30)) <> '%s'
                          AND p2.Fecha >= DATEADD(day, -1, '%s') AND p2.Fecha < DATEADD(day, 2, '%s')"""
                                  % (c["pedido"].replace("'", "''"), c["codigo"].replace("'", "''"), c["codigo"].replace("'", "''"),
                                     c["cliente"], c["pedido"].replace("'", "''"), c["fecha_pedido"].isoformat(), c["fecha_pedido"].isoformat()))
                g = sic.consultar(" UNION ALL ".join(partes).format(b=base_erp), base_erp)
                gem = {(_txt(x.Pedido), _cod(x.Codigo)): x for x in g.itertuples() if x.GEM_PEDIDO}
                for c in trozo:
                    x = gem.get((c["pedido"], c["codigo"]))
                    if x is None or (_flo(x.GEM_FAC) or 0.0) < c["cargada"] - P.TOL_CANT:
                        continue
                    c["lectura"], c["gemelo"], c["factura_gemela"] = "PEDIDO DUPLICADO", _txt(x.GEM_PEDIDO)[:15], _txt(x.GEM_FACTURA)[:15]

            for l in lineas:
                sin_cobrar = 0.0 if l["lectura"] == "PEDIDO DUPLICADO" else round(l["cargada"] - l["facturada"], 4)
                vals = (l["cliente"], l["fecha_pedido"], l["cargada"], l["facturada"], sin_cobrar, l["lectura"], l["gemelo"], l["factura_gemela"],
                        l["fecha"], l["fe"], l["alm"], l["estado_ruta"] or None, l["pedida"], l["anulada"], l["factura"], ahora)
                cur.execute("""
                    MERGE mod.fct_packing AS t USING (SELECT ? AS e, ? AS p, ? AS a) AS s
                      ON t.empresa = ? AND t.envio_id = s.e AND t.pedido = s.p AND t.articulo_id = s.a
                    WHEN MATCHED THEN UPDATE SET cliente_id = ?, fecha_pedido = ?, cargada = ?, facturada = ?, sin_cobrar = ?, lectura = ?,
                         pedido_gemelo = ?, factura_gemela = ?, fecha = ?, fecha_envio = ?, almacen_id = ?, estado_ruta = ?, pedida = ?,
                         facturada_anulada = ?, factura = ?, cargado_ts = ?
                    WHEN NOT MATCHED THEN INSERT (empresa, envio_id, pedido, articulo_id, cliente_id, fecha_pedido, cargada, facturada,
                         sin_cobrar, lectura, pedido_gemelo, factura_gemela, fecha, fecha_envio, almacen_id, estado_ruta, pedida,
                         facturada_anulada, factura, cargado_ts)
                         VALUES (?, s.e, s.p, s.a, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);""",
                            l["envio"], l["pedido"], l["codigo"], emp, *vals, emp, *vals)
            cur.execute("""UPDATE ctl.extraccion SET filas_leidas = ?, filas_cargadas = ?, fin_ts = ?, estado = 'ok'
                           WHERE extraccion_id = ?""", len(rows), len(lineas), dt.datetime.now().replace(microsecond=0), lote_id)
            sf = sum(1 for l in lineas if l["lectura"] == "SIN FACTURA")
            du = sum(1 for l in lineas if l["lectura"] == "PEDIDO DUPLICADO")
            print("  %s: %5d lineas de packing (%s a %s%s) · %d sin factura · %d con gemelo facturado"
                  % (emp, len(lineas), desde, hasta, (" + %d envios con transito" % len(con_transito)) if con_transito else "", sf, du))
            total["filas"] += len(lineas)
            total["sin_factura"] += sf
            total["duplicados"] += du
    return total


def podar_wms(confirmar=True):
    """
    De cada dia YA PASADO, stg.wms_hoja conserva solo la ultima instantanea; las
    intermedias se sueltan. Con el WMS exportando cada media hora, cada una son
    ~7,700 filas (8 MB): sin poda la base (SQL Express, tope de 10 GB) se llena
    en un par de meses.

    No se pierde nada: el renglon de ctl.extraccion queda, el archivo extraido
    sigue en data/stg/wms/<id>, y lo que la instantanea decia ya esta en el
    modelo con su historia. Las de hoy no se tocan.
    """
    with B.conexion() as con:
        cur = con.cursor()
        sobran = [r[0] for r in cur.execute("""
            SELECT e.extraccion_id FROM ctl.extraccion e
            WHERE e.fuente = 'WMS' AND e.tabla_origen LIKE 'instantanea/%' AND CAST(e.inicio_ts AS date) < CAST(GETDATE() AS date)
              AND e.extraccion_id < (SELECT MAX(u.extraccion_id) FROM ctl.extraccion u
                                     WHERE u.fuente = 'WMS' AND u.tabla_origen LIKE 'instantanea/%' AND u.estado = 'ok'
                                       AND CAST(u.inicio_ts AS date) = CAST(e.inicio_ts AS date))
              AND EXISTS (SELECT 1 FROM stg.wms_hoja h WHERE h.extraccion_id = e.extraccion_id)
            ORDER BY e.extraccion_id""").fetchall()]
        if not sobran:
            print("  nada que podar")
            return 0
        filas = 0
        for eid in sobran:
            if confirmar:
                cur.execute("DELETE FROM stg.wms_hoja WHERE extraccion_id = ?", eid)
                filas += cur.rowcount
            else:
                filas += cur.execute("SELECT COUNT(*) FROM stg.wms_hoja WHERE extraccion_id = ?", eid).fetchone()[0]
        print("  %d instantaneas intermedias de dias pasados (lotes %s): %d filas %s"
              % (len(sobran), ", ".join(str(e) for e in sobran), filas, "sueltas de stg.wms_hoja" if confirmar else "se soltarian"))
        return filas


def sincronizar_feriados(cur=None, carpeta=None):
    """
    Etapa 6 (10/11/2026): los feriados de recepcion (turnos/parametros/almacenes.json, el mismo archivo que usa el servicio)
    al calendario del cierre: es_feriado = 1 y es_habil = 0. Lo que ya no esta en la lista vuelve a su dia (habil de lunes a
    viernes). Asi «2 dias habiles» es lo mismo en el servicio y en el cierre. Solo toca las fechas que el calendario tiene
    (2026 y 2027): un feriado fuera de el se dice. Devuelve (marcados, devueltos, fuera_del_calendario).
    """
    import salud as S
    if cur is None:
        with B.conexion() as con:
            return sincronizar_feriados(con.cursor(), carpeta)
    lista = set(S.feriados_de_recepcion(carpeta))
    actuales = {r[0] for r in cur.execute("SELECT fecha FROM ctl.calendario_operativo WHERE es_feriado = 1").fetchall()}
    en_calendario = {r[0] for r in cur.execute("SELECT fecha FROM ctl.calendario_operativo").fetchall()}
    marcar = sorted((lista - actuales) & en_calendario)
    devolver = sorted(actuales - lista)
    for f in marcar:
        cur.execute("UPDATE ctl.calendario_operativo SET es_feriado = 1, es_habil = 0 WHERE fecha = ?", f)
    for f in devolver:
        cur.execute("UPDATE ctl.calendario_operativo SET es_feriado = 0, es_habil = ? WHERE fecha = ?", 1 if f.weekday() < 5 else 0, f)
    fuera = sorted(lista - en_calendario)
    print("  feriados: %d en la lista de recepcion; %d marcados ahora, %d devueltos a su dia%s"
          % (len(lista), len(marcar), len(devolver), ("; fuera del calendario: " + ", ".join(f.isoformat() for f in fuera)) if fuera else ""))
    return len(marcar), len(devolver), len(fuera)


def diario():
    """
    Todas las cargas del dia, EN ORDEN. El kardex va primero y la foto al final;
    en medio, lo que las reglas cruzan contra el kardex. Si un paso falla se
    dice cual y se sigue con los demas: una fuente caida no debe dejar sin foto
    el dia, y R00 vera el hueco.
    """
    pasos = [
        # Etapa 6 (10/11): los feriados de recepcion al calendario del cierre, antes de todo lo que cuenta dias habiles.
        ("feriados de recepcion al calendario", sincronizar_feriados),
        # La instantanea que el WMS dejo anoche en Drive. Sin este paso se carga
        # otra vez la ultima que ya estaba en disco y el WMS de la base no avanza.
        ("instantanea nueva del WMS, desde Drive", instantanea_nueva),
        ("instantanea del WMS", lambda: cargar_conteos(cargar_wms())),
        ("tareas de recepcion del WMS", cargar_recepciones_wms),
        ("clases de movimiento", cargar_clases),
        ("catalogo de articulos", cargar_articulos),
        # 25/11/2026: el CostoUltimo del maestro, que es lo que costara ajustar un faltante (reglas.costo_de).
        ("costo del maestro", cargar_costos),
        ("kardex del ERP", cargar_kardex),
        ("kardex al modelo", cargar_movimientos),
        ("revision del kardex", revisar_kardex),
        ("es_fraccionable", derivar_fraccionable),
        ("transacciones", cargar_transacciones),
        ("compras del ERP", cargar_recepciones),
        ("envios de ruta", cargar_envios),
        ("linea de packing", cargar_packing),
        ("devoluciones de venta", cargar_devoluciones),
        # 02/12/2026 (direccion): R28, las facturas anuladas con algo en el kardex (anuladas.py). Solo SELECT, directo a la
        # base, con freno de 20 s por consulta; una empresa que no contesta se queda con lo de su ultima lectura buena.
        ("facturas anuladas del SIC", lambda: __import__("anuladas").cargar()),
        # Etapa 6 (F1): las OC del SIC (pendientes; historial y plazo una vez por dia) y la recepcion del servicio
        # (las vistas aud de Recepcion, solo lectura). Despues de compras y kardex: cada lote de recepcion guarda la
        # hora de esas lecturas del SIC, y las reglas no juzgan lo posterior.
        ("ordenes de compra del SIC", lambda: __import__("cargar_oc").cargar()),
        ("recepcion del servicio", cargar_recepcion_servicio),
        # rehacer=True: el kardex se acaba de refrescar; si ya habia foto de hoy
        # (una corrida anterior), se toma otra vez para que vaya con el.
        ("la foto del dia", lambda: cargar_foto(rehacer=True, refrescar=False)),
        ("poda de instantaneas intermedias", podar_wms),
    ]
    fallos = []
    for nombre, paso in pasos:
        print("\n%s:" % nombre)
        try:
            paso()
        except BaseException as e:      # SystemExit incluido: un paso que se niega no tumba el dia
            if isinstance(e, KeyboardInterrupt):
                raise
            fallos.append(nombre)
            print("  FALLO %s: %s" % (nombre, str(e)[:300]))
    resumen()
    if fallos:
        print("\nPASOS QUE FALLARON: " + ", ".join(fallos))
    return 1 if fallos else 0


def cargar_recepcion_servicio(cur=None):
    """
    La recepcion del servicio (las vistas aud de Recepcion, solo lectura; cargar_recepcion.py). 13/11/2026: si esta en pausa
    en el cierre (recepcion.reglas_activas distinto de 1, mientras el servicio se muda a SERVIDOR-DPE) no se lee: la base de
    esta PC deja de ser la que se usa y sus datos se quedarian viejos. Al volver a 1 la primera carga relee su ventana.
    cur: el de quien llama (los bancos, dentro de su transaccion); sin el, abre su conexion.
    """
    import salud as S
    import cargar_recepcion as CR
    if cur is None:
        with B.conexion() as con:
            return cargar_recepcion_servicio(con.cursor())
    if S.pausada(cur):
        print("  " + S.PAUSA)
        return None
    return CR.cargar(cur)


def corta():
    """
    La carga de la vuelta corta (etapa 6, F5; plan, seccion 3: cada 10 minutos): solo lo que cruzan las reglas de la recepcion
    del servicio. El kardex incremental (R12: la referencia de un ajuste), las compras del ERP (R04: la entrada de una REC) y
    la recepcion del servicio, en ese orden: cada lote de recepcion guarda la hora de esas dos lecturas del SIC y las reglas no
    juzgan lo posterior. Todo lo demas lo trae la vuelta completa, cada media hora.
    """
    pasos = [
        ("kardex del ERP", cargar_kardex),
        ("kardex al modelo", cargar_movimientos),
        ("compras del ERP", cargar_recepciones),
        ("recepcion del servicio", cargar_recepcion_servicio),
    ]
    fallos = []
    for nombre, paso in pasos:
        print("\n%s:" % nombre)
        try:
            paso()
        except BaseException as e:      # SystemExit incluido, como en diario()
            if isinstance(e, KeyboardInterrupt):
                raise
            fallos.append(nombre)
            print("  FALLO %s: %s" % (nombre, str(e)[:300]))
    if fallos:
        print("\nPASOS QUE FALLARON: " + ", ".join(fallos))
    return 1 if fallos else 0


def resumen():
    with B.conexion() as con:
        cur = con.cursor()
        print("\n=== lo que hay en la base ===")
        for tabla in ("ctl.extraccion", "ctl.parametro", "ctl.calendario_operativo", "foto.existencia_diaria",
                      "stg.wms_hoja", "mod.dim_almacen", "aud.regla"):
            n = cur.execute("SELECT COUNT(*) FROM " + tabla).fetchone()[0]
            print("  %-26s %7d" % (tabla, n))
        print("\n  stg.wms_hoja por hoja:")
        for r in cur.execute("SELECT hoja, COUNT(*) FROM stg.wms_hoja GROUP BY hoja ORDER BY hoja").fetchall():
            print("    %-26s %5d" % (r[0], r[1]))


def main():
    p = argparse.ArgumentParser(description="Carga a AuditoriaCierre")
    p.add_argument("--semillas", action="store_true")
    p.add_argument("--wms", action="store_true")
    p.add_argument("--conteos", action="store_true")
    p.add_argument("--kardex", action="store_true")
    p.add_argument("--desde", default=None, help="fecha inicial del kardex en la primera carga")
    p.add_argument("--extraccion", default=None)
    p.add_argument("--diario", action="store_true", help="todas las cargas, en orden: lo que n8n dispara antes de reglas.py")
    p.add_argument("--cambiar-libro-wms", action="store_true", help="compara el libro nuevo del WMS con la base; con --confirmar --por, lo adopta")
    p.add_argument("--confirmar", action="store_true", help="con --cambiar-libro-wms: hacer el cambio")
    p.add_argument("--por", default=None, help="con --cambiar-libro-wms --confirmar: quien lo decide")
    p.add_argument("--historia", action="store_true", help="una vez: el kardex completo anterior a la primera carga")
    p.add_argument("--revisar", action="store_true", help="releer lo que puede haber cambiado en el ERP y marcar lo borrado")
    p.add_argument("--transacciones", action="store_true", help="las transacciones manuales del ERP, con su observacion y su hora")
    p.add_argument("--devoluciones", action="store_true", help="las devoluciones de venta con su factura de origen (--desde acota)")
    p.add_argument("--anuladas", action="store_true", help="R28: las facturas anuladas con algo en el kardex (anuladas.py)")
    p.add_argument("--recepciones", action="store_true", help="la compra del ERP y la tarea de recepcion del WMS")
    p.add_argument("--envios", action="store_true", help="los envios de ruta y la linea de packing (--desde/--hasta acotan el packing)")
    p.add_argument("--hasta", default=None, help="fecha final del packing")
    p.add_argument("--foto", nargs="?", const="hoy", default=None, help="la foto de hoy, o de la fecha dada (YYYY-MM-DD)")
    p.add_argument("--foto-desde", default=None, help="fotos de un rango de dias pasados (solo saldo del kardex)")
    p.add_argument("--foto-hasta", default=None)
    p.add_argument("--rehacer", action="store_true", help="repetir una foto ya tomada")
    p.add_argument("--corta", action="store_true", help="la carga de la vuelta corta: kardex incremental, compras y la recepcion del servicio")
    a = p.parse_args()
    B.CFG.exigir("erp", programa="la carga del cierre")      # 11/11/2026: sin las credenciales del ERP no arranca, y lo dice
    if a.diario:
        return diario()
    if a.corta:
        return corta()
    if a.cambiar_libro_wms:
        return cambiar_libro_wms(a.por, a.confirmar)
    if not (a.semillas or a.wms or a.conteos or a.kardex or a.historia or a.revisar or a.transacciones or a.devoluciones or a.anuladas or a.recepciones or a.envios or a.foto or a.foto_desde):
        a.semillas = a.wms = a.conteos = a.kardex = True
    if a.semillas:
        print("semillas:")
        semillas()
    lote = None
    if a.wms:
        print("\ninstantanea del WMS:")
        lote = cargar_wms(a.extraccion)
    if a.conteos:
        print("\nconteos al modelo:")
        cargar_conteos(lote)
        print("\ntareas de recepcion del WMS:")
        cargar_recepciones_wms(lote)
    if a.kardex:
        print("\nclases de movimiento:")
        cargar_clases()
        print("\ncatalogo de articulos:")
        cargar_articulos()
        print("\nkardex del ERP a stg:")
        cargar_kardex(a.desde)
        print("\nkardex al modelo:")
        cargar_movimientos()
        derivar_fraccionable()
    if a.historia:
        print("\nla historia del kardex (una sola vez):")
        cargar_kardex(historia=True)
        print("\nkardex al modelo:")
        cargar_movimientos()
    if a.revisar:
        print("\nrevision del kardex:")
        revisar_kardex()
    if a.transacciones:
        print("\nlas transacciones del ERP:")
        cargar_transacciones()
    if a.devoluciones:
        print("\nlas devoluciones de venta:")
        cargar_devoluciones(a.desde)
    if a.anuladas:
        print("\nlas facturas anuladas (R28):")
        __import__("anuladas").cargar()
    if a.recepciones:
        print("\nla compra del ERP:")
        cargar_recepciones()
        print("\ntareas de recepcion del WMS:")
        cargar_recepciones_wms()
    if a.envios:
        print("\nlos envios de ruta:")
        cargar_envios()
        print("\nla linea de packing:")
        cargar_packing(a.desde, a.hasta)
    if a.foto:
        print("\nla foto del dia:")
        cargar_foto(None if a.foto == "hoy" else a.foto, rehacer=a.rehacer)
    if a.foto_desde:
        print("\nfotos pasadas:")
        fotos_pasadas(a.foto_desde, a.foto_hasta or a.foto_desde, rehacer=a.rehacer)
    resumen()
    return 0


if __name__ == "__main__":
    sys.exit(main())
