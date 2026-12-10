# -*- coding: utf-8 -*-
"""
banco_m2_buzon.py — El banco de m2_buzon.py (M2 bloque 2): del archivo del buzon a la capa de las acciones.

    .venv\\Scripts\\python.exe banco_m2_buzon.py

Dos partes:
  1. El archivo (sin base): lo que se lee, lo que se descarta y lo que no se puede leer.
  2. Contra la base del cierre, DENTRO DE UNA TRANSACCION QUE SE DESHACE AL FINAL: crea el esquema m2 (sql/15_m2.sql),
     toma un buzon, lo procesa con el motor, mira quien conto y comprueba documentos de ajuste reales. Al terminar no
     queda nada: ni el esquema ni las filas. Solo lee el resto de la base. No toca el SIC, ni Drive, ni el WMS.

No corre la parte 2 si el cierre esta corriendo (logs/ciclo.lock) ni a menos de 3 minutos de su proxima vuelta. Cada consulta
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


def cerca_de_la_vuelta(margen_s=180):
    """
    ¿Hay una vuelta del cierre corriendo, o la próxima arranca en menos de `margen_s`? Como antes_de_subir.js: la próxima es
    la última completa (logs/vueltas.json) más 30, 60... minutos; los pulsos cambian de minuto de un día a otro.
    """
    if (AQUI / "logs" / "ciclo.lock").exists():
        return True
    ahora = dt.datetime.now()
    try:
        v = json.loads((AQUI / "logs" / "vueltas.json").read_text(encoding="utf-8"))
        prox = dt.datetime.strptime(str(v["completa"]["inicio"])[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, KeyError, TypeError):
        return ahora.minute % 30 in range(9, 21)          # sin registro: el margen de siempre
    while prox <= ahora:
        prox += dt.timedelta(minutes=30)
    return (prox - ahora).total_seconds() < margen_s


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

# 08/12/2026: el 07/12 dos vueltas del clon crearon el buzón a la vez y en Drive quedaron dos archivos con el mismo nombre.
# El WMS siguió escribiendo en uno, que Drive para escritorio baja como «mando_buzon (1).json», y el cierre leía el otro:
# no vio ninguna acción nueva en un día. Ahora se lee cada copia y vale la más nueva.
print("== 1b. Copias del buzón con el mismo nombre (Drive para escritorio)")
with tempfile.TemporaryDirectory() as t:
    escribir(t, dict(buzon("prueba", [fila(1, "recontar", "2", persona="7")]), generado="2026-12-07 09:55:27"))
    b = MB.leer_buzon(t)
    bien(b["estado"] == "ok" and len(b["filas"]) == 1 and b["copias"] == 1, "un solo archivo: se lee ese, y dice 1 copia")
    escribir(t, dict(buzon("prueba", [fila(1, "recontar", "2", persona="7"), fila(2, "recontar", "2", persona="7"), fila(3, "justificar", "2")]),
                     generado="2026-12-08 09:10:45"), nombre="mando_buzon (1).json")
    b = MB.leer_buzon(t)
    bien(b["estado"] == "ok" and b["generado"] == "2026-12-08 09:10:45" and [f["id"] for f in b["filas"]] == ["B1", "B2", "B3"] and b["copias"] == 2,
         "con «mando_buzon (1).json» más nuevo, se lee ese y trae las 3 acciones (%r, %r)" % (b["generado"], b.get("copias")))
    escribir(t, b"{a medias", nombre="mando_buzon (2).json")
    b = MB.leer_buzon(t)
    bien(b["estado"] == "ok" and b["generado"] == "2026-12-08 09:10:45" and b["copias"] == 3, "una copia que no se puede leer no tapa a las buenas")
    escribir(t, dict(buzon("prueba", []), generado="2026-12-09 08:00:00"), nombre="mando_buzon viejo.json")
    escribir(t, dict(buzon("prueba", []), generado="2026-12-09 08:00:00"), nombre="mando_buzon.json.tmp")
    b = MB.leer_buzon(t)
    bien(b["generado"] == "2026-12-08 09:10:45" and b["copias"] == 3, "otros nombres parecidos no cuentan como copias")
with tempfile.TemporaryDirectory() as t:
    escribir(t, b"{a medias", nombre="mando_buzon (1).json")
    b = MB.leer_buzon(t)
    bien(b["estado"] == "ilegible" and b["copias"] == 1, "solo una copia y no se puede leer: ilegible (no «sin_buzon»)")
    m = {"estado": "ok", "origen": "prueba", "tomadas": 3, "aceptadas": 0, "rechazadas": 3, "esperan": 0, "descartadas": 0, "falla": "",
         "escalera": {"estado": "sin_capa"}}
    linea = MB.nota({"m2": dict(m, copias=2)})
    bien(linea == "M2 (prueba): buzón ok, 3 nuevas, 0 entran, 3 no entran, 0 esperan (2 copias del buzón en la carpeta: se leyó la más nueva)"
         "; escalera: falta la capa (sql/16_m2_escalera.sql)", "la línea del cierre dice cuántas copias había: " + linea)
    bien("copias" not in MB.nota({"m2": dict(m, copias=1)}), "con una sola copia, la línea es la de siempre")

print("== 1c. Si el ajuste lleva segunda firma (pieza 4.4, sin base)")
_c = lambda monto, contaron=(): m2.Caso("X", almacen="202", dueno="2021", encargado="2021", firma_titular="A11", firma_alterno="10",   # noqa: E731
                                       firma_desde=5000, contaron=contaron, monto=monto)
bien([MB.segunda_de(_c(1200), m2.Estado("ajuste_visto_bueno")), MB.segunda_de(_c(9000), m2.Estado("ajuste_visto_bueno")),
      MB.segunda_de(_c(1200, ["2021"]), m2.Estado("ajuste_visto_bueno")), MB.segunda_de(_c(9000, ["2021"]), m2.Estado("ajuste_segunda_firma"))]
     == ["no", "tope", "conto", "conto"], "en el visto bueno: no, tope o conto, con la regla del motor; si el Encargado contó, eso primero")
bien([MB.segunda_de(_c(9000), m2.Estado(x)) for x in ("abierto", "en_recuento", "justificacion", "ajuste_firmado", "en_investigacion")] == [""] * 5
     and MB.segunda_de(_c(1200), m2.Estado("ajuste_segunda_firma")) == "",
     "en los demás pasos, vacío; y en la segunda firma no se dice «no» (si el motor ya no la pide, la pantalla no adivina)")

# ── 2. Contra la base, en una transacción que se deshace ─────────────────────
ahora = dt.datetime.now()
if cerca_de_la_vuelta():
    print("\nLa parte 2 no corre ahora: el cierre está corriendo o arranca en menos de 3 minutos. Vuelve a correrlo en unos minutos.")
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
    if not existia:             # antes de crear la capa: la vuelta del cierre no se cae, solo lo dice
        with tempfile.TemporaryDirectory() as t:
            escribir(t, buzon("prueba", [fila(1, "recontar", "2021", persona="2024")]))
            out = MB.atender(cur, t, {"casos": [{"id": "R12|BANCO-M2"}]}, {})
            bien(out["m2"]["estado"] == "sin_capa" and out["casos"][0]["m2_estado"] == "" and "falta la capa" in MB.nota(out),
                 "sin la capa (15_m2.sql sin correr): M2 no toma nada, lo dice, y el mando se publica igual")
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
        dict(id="T1", ts=dt.datetime(2026, 12, 2, 10, 5), usuario="2021", caso="R12|BANCO-M2", accion="ajustar", datos='{"causa":"Avería, merma o vencido"}'),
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
                firma_desde=5000, registra="2", registra_alterno="32", contaron=["2022"], monto=1200.0, lineas=[("A1", 202, -3.0)])
    todavia = lambda caso, doc: (None, "El documento %s todavía no aparece." % doc)     # noqa: E731
    r = MB.procesar(cur, "prueba", lambda caso: c, todavia, ahora=dt.datetime(2026, 12, 2, 11, 0))
    bien(r == {"aceptadas": 3, "rechazadas": 1, "esperan": 1}, "procesar: 3 entran, 1 no entra y 1 espera su documento (%r)" % r)
    # solo las del banco: desde el 07/12/2026 la capa de prueba ya tiene acciones de verdad (las del clon)
    est = dict(cur.execute("SELECT buzon_id, estado FROM m2.accion WHERE origen = 'prueba' AND buzon_id LIKE 'T_'").fetchall())
    bien(est == {"T1": "aceptada", "T2": "aceptada", "T3": "aceptada", "T4": "rechazada", "T5": "pendiente"},
         "van en el orden en que se hicieron: el recuento (10:00) antes que el ajuste (10:05), aunque llegó después")
    e = MB.estado_de(cur, "prueba", "R12|BANCO-M2")
    bien(e.estado == "ajuste_firmado" and e.valor_congelado == 1200.0, "el caso queda «ajuste firmado» con su valor congelado")
    motivo = cur.execute("SELECT motivo FROM m2.accion WHERE origen = 'prueba' AND buzon_id = 'T4'").fetchone()[0]
    bien("ya no está en ese paso" in motivo, "la rechazada guarda por qué (una firma que llega cuando el caso ya pasó de ese paso)")
    bien(cur.execute("SELECT COUNT(*) FROM m2.evento WHERE origen = 'prueba' AND caso = 'R12|BANCO-M2'").fetchone()[0] == 3, "una fila de historia por acción aceptada")
    r = MB.procesar(cur, "prueba", lambda caso: c, todavia, ahora=dt.datetime(2026, 12, 2, 12, 0))
    bien(r == {"aceptadas": 0, "rechazadas": 0, "esperan": 1}, "la siguiente vuelta: la que espera sigue esperando y lo demás no se toca")
    cur.execute("UPDATE m2.accion SET recibida_ts = ? WHERE origen = 'prueba' AND buzon_id = 'T5'", dt.datetime(2026, 12, 1, 10, 0))
    r = MB.procesar(cur, "prueba", lambda caso: c, todavia, ahora=dt.datetime(2026, 12, 2, 12, 0))
    m = cur.execute("SELECT estado, motivo FROM m2.accion WHERE origen = 'prueba' AND buzon_id = 'T5'").fetchone()
    bien(r["rechazadas"] == 1 and m[0] == "rechazada" and "24 horas" in m[1], "pasadas 24 horas sin documento: no entra, y lo dice")
    bien(MB.estado_de(cur, "original", "R12|BANCO-M2").estado == "abierto", "lo hecho en «prueba» no mueve el caso en «original»")
    resp = MB.respuestas(cur, "prueba", ahora=dt.datetime.now())
    bien(len([a for a in resp["acciones"] if a["id"] in ("T1", "T2", "T3", "T4", "T5")]) == 5
         and resp["casos"]["R12|BANCO-M2"]["texto"].startswith("Ajuste firmado"),
         "respuestas: las 5 acciones con su estado y el caso con su texto")
    bien(resp["casos"]["R12|BANCO-M2"].get("monto_congelado") == 1200.0 and not [k for k in resp["casos"]["R12|BANCO-M2"] if "valor" in k],
         "el valor congelado vuelve como «monto_congelado»: el WMS se lo quita a los niveles 1 a 3 por el nombre")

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

    # 2g. atender: una vuelta entera, como la hace mando.py en cada carpeta (aqui, en «original», que esta vacio)
    def config_wms(carpeta):
        cols = ["AlmacenID", "Nivel4", "Nivel5", "FirmaTitular", "FirmaAlterno", "FirmaDesde", "RegistraSIC", "RegistraSICAlterno"]
        escribir(carpeta, {"hojas": {"WMS_Mando_Config": {"columnas": cols, "filas": [["202", "2", "", "A11", "10", "", "2", "32"]]}}},
                 nombre=M.ARCHIVO_WMS)

    # Pieza 4.6 (09/12/2026): sin producto no se pide un recuento. Los casos inventados no tienen renglones en la base: se
    # les da uno aquí, sin tocarla (los demás, los de verdad). No manda tarea al WMS: la base no tiene el nombre del producto.
    _renglones_de_verdad = MB.renglones_de_los_casos

    def _renglones_con_los_del_banco(cur_):
        r_ = _renglones_de_verdad(cur_)
        for k_ in ("R12|BANCO-M2G", "R12|BANCO-OTRO"):
            r_.setdefault(k_, {"conteos": set(), "lineas": [("A1", 202, -3.0)]})
        return r_
    MB.renglones_de_los_casos = _renglones_con_los_del_banco
    datos_g = {"casos": [{"id": "R12|BANCO-M2G", "almacen": 202, "dueno": "2021", "monto": 1200.0, "en_espera_de": ""},
                         {"id": "R12|BANCO-OTRO", "almacen": 202, "dueno": "2021", "monto": 50.0, "en_espera_de": ""}],
               "montos": {"topes": [5000.0, 25000.0]}}
    tabla_g = {"origen": "original", "areas": {(M.sin_tildes("Inventario"), "202"): {"dueno": "2021"}}, "config": {"202": {"nivel4": "2"}}}
    with tempfile.TemporaryDirectory() as t:
        config_wms(t)
        escribir(t, buzon("original", [fila(11, "recontar", "2021", caso="R12|BANCO-M2G", ts="2026-12-02 09:00:00", persona="2024"),
                                       fila(12, "recontar", "2021", caso="NO-ESTA-BANCO", ts="2026-12-02 09:05:00", persona="2024"),
                                       {"id": "", "usuario": "2"}]))
        out = MB.atender(cur, t, datos_g, tabla_g, ahora=dt.datetime(2026, 12, 2, 9, 30))
        g = out["m2"]
        # En «original» ya esperaba la T1 de 2a (sobre R12|BANCO-M2, que este mando no publica): la vuelta la decide también.
        t1 = cur.execute("SELECT estado, motivo FROM m2.accion WHERE origen = 'original' AND buzon_id = 'T1'").fetchone()
        bien(g["estado"] == "ok" and g["origen"] == "original" and (g["tomadas"], g["aceptadas"], g["rechazadas"], g["esperan"], g["descartadas"]) == (2, 1, 2, 0, 1)
             and t1[0] == "rechazada" and "ya no está abierto" in t1[1],
             "una vuelta: toma 2 y decide también la que esperaba de antes; entra 1, no entran las 2 de casos que no se publican, "
             "y cuenta la fila descartada (%r)" % ((g["tomadas"], g["aceptadas"], g["rechazadas"], g["esperan"], g["descartadas"]),))
        por = {c["id"]: c for c in out["casos"]}
        bien(por["R12|BANCO-M2G"]["m2_estado"] == "en_recuento" and por["R12|BANCO-M2G"]["m2_texto"] == m2.TEXTO_ESTADO["en_recuento"]
             and por["R12|BANCO-OTRO"]["m2_estado"] == "" and "m2_estado" not in datos_g["casos"][0],
             "cada caso lleva su estado de M2 (vacío si sigue abierto), en una copia: lo que se arma no se toca")
        # Pieza 4.2 (08/12/2026): y quién puede qué. En recuento, el caso sigue en manos de su dueño; desde la pieza 4.6
        # (09/12/2026), sin «Pedir recuento» hasta que el que pidió termine.
        bien(por["R12|BANCO-M2G"]["m2_puede"] == {"2021": ["justificar", "ajustar"], "2": ["investigar"]}
             and por["R12|BANCO-M2G"]["m2_contaron"] == [] and g["puede"] == {"casos": 2, "acciones": 7} and "m2_puede" not in datos_g["casos"][0],
             "cada caso lleva quién puede qué y quién contó, sin montos (%r, %r)" % (por["R12|BANCO-M2G"].get("m2_puede"), g.get("puede")))
        bien(all(c.get("m2_segunda") == "" for c in out["casos"]) and "m2_segunda" not in datos_g["casos"][0],
             "y si el ajuste lleva segunda firma: vacío en los que no están en el visto bueno ni en la firma (pieza 4.4)")
        ids = {a["id"]: a for a in g["acciones"]}
        bien(ids.get("B11", {}).get("estado") == "aceptada" and ids.get("B12", {}).get("estado") == "rechazada" and ids["B12"]["motivo"],
             "las acciones vuelven con su estado y, la que no entra, con su porqué")
        bien(MB.nota(out).startswith("M2 (original): buzón ok, 2 nuevas, 1 entran, 2 no entran, 0 esperan, 1 filas descartadas; escalera: "),
             "la línea de la salida dice cómo le fue a M2 en esa carpeta (%s)" % MB.nota(out))
        bien(con.autocommit is False and MB.estado_de(cur, "prueba", "R12|BANCO-M2").estado == "ajuste_firmado",
             "con la transacción de quien llama, atender no la cierra: lo de antes sigue ahí y la conexión sigue igual")
        out = MB.atender(cur, t, datos_g, tabla_g, ahora=dt.datetime(2026, 12, 2, 10, 0))
        bien(out["m2"]["tomadas"] == 0 and out["m2"]["aceptadas"] == 0 and out["casos"][0]["m2_estado"] == "en_recuento",
             "la vuelta siguiente con el mismo buzón: nada nuevo, y el caso sigue respondiendo su estado")
        sin_buzon = MB.atender(cur, tempfile.gettempdir() + "\\no-existe-banco-m2", datos_g, tabla_g)
        bien(sin_buzon["m2"]["estado"] == "sin_buzon" and sin_buzon["m2"]["origen"] == "original" and sin_buzon["casos"][0]["m2_estado"] == "en_recuento",
             "una carpeta sin buzón: toma el origen de su tabla y contesta lo ya decidido")

        # 2h. una vuelta que falla a medio camino: no queda nada de ella, y lo de antes sigue
        escribir(t, buzon("original", [fila(13, "recontar", "2021", caso="R12|BANCO-M2G", ts="2026-12-02 11:00:00", persona="2024")]))
        roto = dict(datos_g, montos=["no es lo que espera"])      # revienta despues de tomar (al buscar el tope)
        out = MB.atender(cur, t, roto, tabla_g, ahora=dt.datetime(2026, 12, 2, 11, 30))
        quedo = cur.execute("SELECT COUNT(*) FROM m2.accion WHERE origen = 'original' AND buzon_id = 'B13'").fetchone()[0]
        bien(out["m2"]["estado"] == "falla" and out["m2"]["falla"] and "falló" in MB.nota(out) and out["casos"][0]["m2_estado"] == ""
             and out["casos"][0]["m2_puede"] == {} and out["m2"]["puede"] == {"casos": 0, "acciones": 0},
             "si algo revienta, atender no lanza: dice «falla» y el mando sale sin respuestas nuevas ni botones")
        bien(quedo == 0 and MB.estado_de(cur, "original", "R12|BANCO-M2G").estado == "en_recuento" and con.autocommit is False,
             "y lo que alcanzó a tomar en esa vuelta se deshace (hasta su punto de guardado); lo de antes queda")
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
