# -*- coding: utf-8 -*-
"""
banco_m2_buzon.py — El banco de m2_buzon.py (M2 bloque 2): del archivo del buzon a la capa de las acciones.

    .venv\\Scripts\\python.exe banco_m2_buzon.py

Dos partes:
  1. El archivo (sin base): lo que se lee, lo que se descarta y lo que no se puede leer.
  2. Contra la base del cierre, DENTRO DE UNA TRANSACCION QUE SE DESHACE AL FINAL: crea el esquema m2 (sql/15_m2.sql),
     toma un buzon, lo procesa con el motor, mira quien conto y comprueba documentos de ajuste reales. Al terminar no
     queda nada: ni el esquema ni las filas. Solo lee el resto de la base. No toca el SIC, ni Drive, ni el WMS.

No corre si el cierre esta corriendo (logs/ciclo.lock) ni cerca de las :15 y las :45, cuando arranca. Cada consulta
tiene freno de 20 segundos. Lo que imprime: OK/MAL y cuentas; ni nombres ni numeros de usuario.
"""
import contextlib
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

import base as B
import m2
import m2_buzon as MB

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

AQUI = Path(__file__).resolve().parent
FRENO_S = 20
fallas = 0


def bien(cond, msg):
    global fallas
    print(("OK    " if cond else "MAL   ") + msg)
    if not cond:
        fallas += 1


def escribir(carpeta, contenido, nombre=MB.ARCHIVO_BUZON):
    p = Path(carpeta) / nombre
    p.write_bytes(contenido if isinstance(contenido, bytes) else json.dumps(contenido, ensure_ascii=False).encode("utf-8"))
    return p


def buzon(origen, filas):
    return {"formato": MB.FORMATO_BUZON, "origen": origen, "generado": "2026-12-02 17:00:00", "filas": filas}


def fila(i, accion, usuario, caso="R12|BANCO-M2", ts="2026-12-02 10:00:00", **datos):
    return {"id": "B%d" % i, "ts": ts, "usuario": usuario, "caso": caso, "accion": accion, "datos": datos}


# ── 1. El archivo ───────────────────────────────────────────────────────────
print("== 1. El archivo del buzón")
with tempfile.TemporaryDirectory() as t:
    bien(MB.leer_buzon(t)["estado"] == "sin_buzon", "sin archivo: «sin_buzon», sin filas")
    escribir(t, b"{no es json")
    bien(MB.leer_buzon(t)["estado"] == "ilegible", "un archivo que no es JSON: ilegible")
    escribir(t, dict(buzon("prueba", []), formato=99))
    bien(MB.leer_buzon(t)["estado"] == "ilegible", "otro formato: ilegible")
    escribir(t, buzon("clon", []))
    bien(MB.leer_buzon(t)["estado"] == "ilegible", "un origen que no es «prueba» ni «original»: ilegible")
    escribir(t, buzon("prueba", [fila(1, "recontar", 2021.0, persona="2024"), {"id": "", "usuario": "2", "caso": "x", "accion": "ajustar"},
                                 fila(3, "ajustar", "2021", caso="x" * 201), "no es una fila", fila(5, "visto_bueno", " a11 ", ts="2026-12-02T10:05:00")]))
    b = MB.leer_buzon(t)
    bien(b["estado"] == "ok" and b["origen"] == "prueba" and len(b["filas"]) == 2 and b["descartadas"] == 3,
         "se leen 2 filas y se descartan 3 (sin número, caso demasiado largo, no es una fila)")
    bien(b["filas"][0]["usuario"] == "2021" and b["filas"][1]["usuario"] == "A11", "los usuarios se leen como los escribe el WMS (2021.0 es «2021»)")
    bien(b["filas"][0]["ts"] == dt.datetime(2026, 12, 2, 10, 0) and b["filas"][1]["ts"] == dt.datetime(2026, 12, 2, 10, 5),
         "la hora se lee con y sin la T")
    bien(json.loads(b["filas"][0]["datos"]) == {"persona": "2024"}, "los datos de la acción llegan enteros")

# ── 2. Contra la base, en una transacción que se deshace ─────────────────────
ahora = dt.datetime.now()
if (AQUI / "logs" / "ciclo.lock").exists() or ahora.minute % 30 in range(12, 21):
    print("\nLa parte 2 no corre ahora: el cierre está corriendo o está por arrancar (:15 y :45). Vuelve a correrlo en unos minutos.")
    print("\nFALLAS: %d" % fallas if fallas else "\nSOLO LA PARTE 1: sin fallas")
    sys.exit(1 if fallas else 2)

print("== 2. Contra la base del cierre (todo se deshace al final)")
texto = (AQUI / "sql" / "15_m2.sql").read_text(encoding="utf-8")
lotes = [x.strip() for x in re.split(r"(?im)^\s*GO\s*$", texto) if x.strip()]
pila = contextlib.ExitStack()
con = pila.enter_context(B.conexion(autocommit=False))       # una transaccion: se deshace en el finally
con.timeout = FRENO_S
cur = con.cursor()
existia = cur.execute("SELECT SCHEMA_ID('m2')").fetchone()[0] is not None
try:
    for lote in lotes:
        cur.execute(lote)
        while cur.nextset():
            pass
    for lote in lotes:          # otra vez: se puede correr las veces que haga falta
        cur.execute(lote)
        while cur.nextset():
            pass
    bien(all(cur.execute("SELECT OBJECT_ID(?)", t).fetchone()[0] for t in ("m2.accion", "m2.caso", "m2.evento")),
         "15_m2.sql crea las tres tablas y se puede correr dos veces")

    # 2a. tomar
    b = {"estado": "ok", "origen": "prueba", "filas": [
        dict(id="T1", ts=dt.datetime(2026, 12, 2, 10, 5), usuario="2021", caso="R12|BANCO-M2", accion="ajustar", datos="{}"),
        dict(id="T2", ts=dt.datetime(2026, 12, 2, 10, 0), usuario="2021", caso="R12|BANCO-M2", accion="recontar", datos='{"persona":"2024"}'),
        dict(id="T3", ts=dt.datetime(2026, 12, 2, 10, 9), usuario="2021", caso="R12|BANCO-M2", accion="visto_bueno", datos="{}"),
        dict(id="T4", ts=dt.datetime(2026, 12, 2, 10, 10), usuario="2", caso="R12|BANCO-M2", accion="firmar", datos="{}"),
        dict(id="T5", ts=dt.datetime(2026, 12, 2, 10, 12), usuario="2", caso="R12|BANCO-M2", accion="ajustado_sic", datos='{"documento":"77"}')]}
    bien(MB.tomar(cur, b) == 5, "tomar: entran las 5 filas como pendientes")
    bien(MB.tomar(cur, b) == 0, "tomar otra vez el mismo buzón: no entra ninguna (una sola vez por origen y número)")
    bien(MB.tomar(cur, dict(b, origen="original", filas=b["filas"][:1])) == 1, "el mismo número con el otro origen sí entra: son capas aparte")
    bien(MB.tomar(cur, {"estado": "ilegible"}) == 0, "un buzón ilegible no toma nada")

    # 2b. procesar, con un contexto de mentira y el documento que «todavía no llega»
    c = m2.Caso("R12|BANCO-M2", almacen="202", dueno="2021", nivel4="2", encargado="2021", firma_titular="A11", firma_alterno="10",
                firma_desde=5000, registra="2", registra_alterno="32", contaron=["2022"], monto=1200.0)
    todavia = lambda caso, doc: (None, "El documento %s todavía no aparece." % doc)     # noqa: E731
    r = MB.procesar(cur, "prueba", lambda caso: c, todavia, ahora=dt.datetime(2026, 12, 2, 11, 0))
    bien(r == {"aceptadas": 3, "rechazadas": 1, "esperan": 1}, "procesar: 3 entran, 1 no entra y 1 espera su documento (%r)" % r)
    est = dict(cur.execute("SELECT buzon_id, estado FROM m2.accion WHERE origen = 'prueba'").fetchall())
    bien(est == {"T1": "aceptada", "T2": "aceptada", "T3": "aceptada", "T4": "rechazada", "T5": "pendiente"},
         "van en el orden en que se hicieron: el recuento (10:00) antes que el ajuste (10:05), aunque llegó después")
    e = MB.estado_de(cur, "prueba", "R12|BANCO-M2")
    bien(e.estado == "ajuste_firmado" and e.valor_congelado == 1200.0, "el caso queda «ajuste firmado» con su valor congelado")
    motivo = cur.execute("SELECT motivo FROM m2.accion WHERE origen = 'prueba' AND buzon_id = 'T4'").fetchone()[0]
    bien("ya no está en ese paso" in motivo, "la rechazada guarda por qué (una firma que llega cuando el caso ya pasó de ese paso)")
    bien(cur.execute("SELECT COUNT(*) FROM m2.evento WHERE origen = 'prueba'").fetchone()[0] == 3, "una fila de historia por acción aceptada")
    r = MB.procesar(cur, "prueba", lambda caso: c, todavia, ahora=dt.datetime(2026, 12, 2, 12, 0))
    bien(r == {"aceptadas": 0, "rechazadas": 0, "esperan": 1}, "la siguiente vuelta: la que espera sigue esperando y lo demás no se toca")
    cur.execute("UPDATE m2.accion SET recibida_ts = ? WHERE origen = 'prueba' AND buzon_id = 'T5'", dt.datetime(2026, 12, 1, 10, 0))
    r = MB.procesar(cur, "prueba", lambda caso: c, todavia, ahora=dt.datetime(2026, 12, 2, 12, 0))
    m = cur.execute("SELECT estado, motivo FROM m2.accion WHERE origen = 'prueba' AND buzon_id = 'T5'").fetchone()
    bien(r["rechazadas"] == 1 and m[0] == "rechazada" and "24 horas" in m[1], "pasadas 24 horas sin documento: no entra, y lo dice")
    bien(MB.estado_de(cur, "original", "R12|BANCO-M2").estado == "abierto", "lo hecho en «prueba» no mueve el caso en «original»")
    resp = MB.respuestas(cur, "prueba", ahora=dt.datetime.now())
    bien(len(resp["acciones"]) == 5 and resp["casos"]["R12|BANCO-M2"]["texto"].startswith("Ajuste firmado"),
         "respuestas: las 5 acciones con su estado y el caso con su texto")

    # 2c. quién contó (datos reales, solo lectura)
    asig = MB.asignados(cur)
    cadenas = cur.execute("""
        SELECT DISTINCT k.conteo_id, k.raiz_id FROM mod.fct_conteo_wms k
        WHERE k.es_vigente = 1 AND k.raiz_id IS NOT NULL AND k.raiz_id <> k.conteo_id""").fetchall()
    dos = [(MB._txt(a), MB._txt(b)) for a, b in cadenas
           if asig.get(MB._txt(a)) and asig.get(MB._txt(b)) and asig[MB._txt(a)] != asig[MB._txt(b)]]
    bien(len(asig) > 0, "la última copia del WMS trae el asignado de %d conteos" % len(asig))
    if dos:
        recuento, raiz = dos[0]
        q = MB.quien_conto(cur, [recuento, raiz])
        bien(q[recuento] == q[raiz] and {asig[recuento], asig[raiz]} <= q[raiz],
             "un recuento que hizo otra persona: el conteo y su recuento dan las dos personas (%d cadenas así)" % len(dos))
    else:
        bien(False, "no hay ningún recuento hecho por otra persona para probar la cadena (%d recuentos)" % len(cadenas))
    bien(MB.quien_conto(cur, ["NO-EXISTE-BANCO"]) == {"NO-EXISTE-BANCO": set()}, "un conteo que no existe: nadie")

    # 2d. el documento del SIC (datos reales, solo lectura)
    doc = cur.execute("""
        SELECT TOP 1 x.documento FROM (
            SELECT f.documento, COUNT(DISTINCT f.articulo_id) AS productos, MIN(f.almacen_id) AS a1, MAX(f.almacen_id) AS a2
            FROM mod.fct_movimiento f WHERE f.clase_id IN (17, 18) AND f.borrado_en_origen_ts IS NULL
              AND f.fecha_documento >= DATEADD(day, -60, CAST(SYSDATETIME() AS date))
            GROUP BY f.documento) x
        WHERE x.productos = 1 AND x.a1 = x.a2 AND x.a1 IN (101, 202, 203)
          AND NOT EXISTS (SELECT 1 FROM mod.fct_movimiento g WHERE g.documento = x.documento AND g.clase_id NOT IN (17, 18))
        ORDER BY x.documento DESC""").fetchone()
    comprobar = MB.comprobador(cur)
    if doc:
        art, alm, cant = cur.execute("""
            SELECT TOP 1 f.articulo_id, f.almacen_id, CAST(SUM(f.cantidad_firmada) AS float) FROM mod.fct_movimiento f
            WHERE f.documento = ? AND f.borrado_en_origen_ts IS NULL GROUP BY f.articulo_id, f.almacen_id""", doc[0]).fetchone()
        caso_doc = lambda lineas: m2.Caso("BANCO", lineas=lineas)   # noqa: E731
        ok, _ = comprobar(caso_doc([(art, alm, cant)]), str(doc[0]))
        bien(ok is True, "un ajuste real de un producto: cuadra con su propia diferencia")
        ok, mot = comprobar(caso_doc([(art, alm, cant + 50 * (1 if cant >= 0 else -1))]), str(doc[0]))
        bien(ok is False and "ajusta" in mot, "con otra diferencia: no cuadra y dice cuánto ajusta")
        ok, mot = comprobar(caso_doc([("NO-EXISTE-BANCO", alm, cant)]), str(doc[0]))
        bien(ok is False and "no trae el producto" in mot, "con otro producto: no lo trae")
        otro = 202 if alm != 202 else 203
        ok, mot = comprobar(caso_doc([(art, otro, cant)]), str(doc[0]))
        bien(ok is False and "no trae el producto" in mot, "con otro edificio: no lo trae")
        if alm == 101:
            ok, _ = comprobar(caso_doc([(art, 102, cant)]), str(doc[0]))
            bien(ok is True, "el 101 y el 102 son un solo edificio: cuadra")
        ok, mot = comprobar(caso_doc([]), str(doc[0]))
        bien(ok is False and "renglones" in mot, "un caso sin renglones con producto: no hay contra qué comprobar")
    else:
        bien(False, "no hay ajustes de un solo producto en los últimos 60 días para probar el documento")
    tope = cur.execute("SELECT MAX(documento) FROM mod.fct_movimiento").fetchone()[0] or 0
    ok, mot = comprobar(m2.Caso("BANCO", lineas=[("X", 202, 1)]), str(int(tope) + 10 ** 9))
    bien(ok is None and "todavía no aparece" in mot, "un documento que la revisión no ha leído: espera (None)")
    ok, mot = comprobar(m2.Caso("BANCO", lineas=[("X", 202, 1)]), "12A")
    bien(ok is False and "número" in mot, "un documento que no es un número: no entra")
    venta = cur.execute("""
        SELECT TOP 1 f.documento FROM mod.fct_movimiento f
        WHERE f.clase_id NOT IN (8, 9, 17, 18) AND f.borrado_en_origen_ts IS NULL
          AND f.fecha_documento >= DATEADD(day, -7, CAST(SYSDATETIME() AS date))
          AND NOT EXISTS (SELECT 1 FROM mod.fct_movimiento g WHERE g.documento = f.documento AND g.clase_id IN (8, 9, 17, 18))""").fetchone()
    if venta:
        ok, mot = comprobar(m2.Caso("BANCO", lineas=[("X", 202, 1)]), str(venta[0]))
        bien(ok is False and "no es un ajuste" in mot, "un documento que no es de ajuste: no entra")

    # 2e. los renglones de los casos tienen la llave de mando.py
    import mando as M
    ren = MB.renglones_de_los_casos(cur)
    casos = {MB._txt(x[0]) for x in cur.execute("SELECT caso FROM aud.vw_caso").fetchall()}
    sin = [k for k in ren if k not in casos]
    bien(ren and not sin, "los renglones de %d casos llevan la misma llave que aud.vw_caso (%d sin su caso)" % (len(ren), len(sin)))
    con_lineas = sum(1 for v in ren.values() if v["lineas"])
    bien(con_lineas > 0, "%d de %d casos traen renglones con producto" % (con_lineas, len(ren)))

    # 2f. el contexto, con un mando y una configuración de mentira
    datos = {"casos": [{"id": "R12|BANCO-M2", "almacen": 202, "dueno": "2021", "monto": 7500.0, "en_espera_de": ""}]}
    tabla = {"areas": {(M.sin_tildes("Inventario"), "202"): {"dueno": "2021"}}, "config": {"202": {"nivel4": "2"}}}
    config = {"202": {"Nivel4": "2", "FirmaTitular": "A11", "FirmaAlterno": "10", "FirmaDesde": "", "RegistraSIC": "2", "RegistraSICAlterno": "32"}}
    renglones = {"R12|BANCO-M2": {"conteos": {"CIC-1", "CIC-2"}, "lineas": [("A1", 202, -3.0)]}}
    ctx = MB.contexto_de(datos, tabla, config, renglones, {"CIC-1": {"2022"}, "CIC-2": {"2021"}}, 5000)
    k = ctx("R12|BANCO-M2")
    bien(k.encargado == "2021" and k.firma_desde == 5000.0 and k.contaron == {"2021", "2022"} and k.lineas == [("A1", 202, -3.0)],
         "el contexto: Encargado de la tabla, tope por omisión, quienes contaron toda la cadena y sus renglones")
    bien(m2.necesita_segunda_firma(k)[0], "con eso el motor ve que el Encargado contó: segunda firma")
    bien(ctx("NO-ESTA").abierto is False, "un caso que el mando ya no publica: cerrado para M2")
finally:
    con.rollback()
    pila.close()

with B.conexion() as con2:
    queda = con2.cursor().execute("SELECT SCHEMA_ID('m2')").fetchone()[0] is not None
bien(queda == existia, "al terminar, la base queda como estaba (el esquema m2 %s)" % ("sigue" if existia else "no quedó"))

print()
if fallas:
    print("FALLAS: %d" % fallas)
    sys.exit(1)
print("TODO BIEN")
