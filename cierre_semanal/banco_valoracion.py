# -*- coding: utf-8 -*-
"""
banco_valoracion.py - Pruebas del cambio de valoracion (25/11/2026): el monto
de un faltante es lo que costara su ajuste en el ERP, que es el CostoUltimo
del maestro de articulos.

  1. repartir_costos(): que es nuevo, que cambio y que salio (funcion pura), y
     el maestro leido a medias.
  2. cargar_costos(), con costos fabricados: guarda el anterior y desde cuando.
  3. costo_de(): con «kardex», lo de siempre; con «maestro», el del maestro, y
     el del kardex solo si el articulo no tiene costo en el maestro.
  4. registrar(): lo abierto que la regla vuelve a ver se revalora; lo cerrado
     guarda su monto.
  5. Con la base de verdad y el interruptor prendido DENTRO de la transaccion:
     la perdida abierta al kardex es la de antes, la linea de aviso dice la
     diferencia, la llevan el gerencial del dia, su mensaje y el bot (no las
     vistas de un almacen), los tres gerenciales dicen a que costo va, y en
     dinero.faltantes lo abierto va al maestro y lo cerrado al kardex.
  6. La linea sale hasta que queda enviado el primer gerencial del dia.

Todo dentro de una transaccion que se deshace: no prende el interruptor, no
manda nada y no deja nada escrito. No va al SIC. Con --pdf <ruta> deja ahi el
gerencial del dia con la linea, para mirarlo.

    python banco_valoracion.py
"""
import datetime as dt
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B         # noqa: E402
import cargar as C       # noqa: E402
import dinero as D       # noqa: E402
import direccion as DR   # noqa: E402
import entrega as E      # noqa: E402
import mensual as ME     # noqa: E402
import pulso as P        # noqa: E402
import reglas as R       # noqa: E402
import reporte as RP     # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0
PDF = sys.argv[sys.argv.index("--pdf") + 1] if "--pdf" in sys.argv else None


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


def rd(x):
    return "RD$ {:,.2f}".format(x)


print("\n-- Que es nuevo, que cambio y que salio --")
n, c, f = C.repartir_costos({"A": 1.0, "B": 2.5, "C": 3.0}, {"A": 1.0, "B": 2.0, "D": 9.0})
debe(n == [("C", 3.0)] and c == [("B", 2.5, 2.0)] and f == ["D"], "C es nuevo, B cambio de 2.00 a 2.50 y D ya no tiene costo; A, igual, no se toca")
debe(C.repartir_costos({"A": 1.00004}, {"A": 1.0}) == ([], [], []), "una diferencia de menos de un diezmilesimo no es un cambio")
debe(C.repartir_costos({"A": 1.0}, {}) == ([("A", 1.0)], [], []), "la primera carga: todo es nuevo")
try:
    C.repartir_costos({"A": 1.0}, {"A": 1.0, "B": 2.0, "D": 9.0})
    debe(False, "un maestro leido a medias se rechaza")
except ValueError as e:
    debe("no se toca" in str(e), "un maestro leido a medias (1 de 3) se rechaza: no borra los costos")

print("\n-- La linea de aviso --")
T = dt.datetime(2026, 11, 26, 9, 0)
linea = D.texto_del_cambio(T, 1048424.42, 989346.00, 66944470.70, 61692692.20)
debe(linea == "Desde el 26/11, cada faltante abierto vale lo que costará ajustarlo en el SIC. "
              "Solo por eso la pérdida abierta baja RD$ 59,078. "
              "El valor del inventario también se calcula con ese costo: el % de merma se ve un poco más alto sin que haya más faltantes. "
              "Lo cerrado no cambia.", "es la linea que dio la direccion el 26/11, con la fecha y el monto de verdad")
debe("sube RD$ 250" in D.texto_del_cambio(T, 100.0, 350.0), "si la perdida sube, dice «sube» (y el monto no se parte del «RD$»)")
debe("Solo por eso" not in D.texto_del_cambio(T, 100.0, 100.4) and "Solo por eso" not in D.texto_del_cambio(T),
     "si cambia menos de RD$ 1, o no se sabe, no da el monto")
debe("un poco más bajo sin que haya menos faltantes" in D.texto_del_cambio(T, 1.0, 1.0, 100.0, 110.0), "si el inventario sube con el costo nuevo, el % de merma se ve mas bajo")
debe(D.texto_del_cambio(T, 1.0, 1.0, 100.0, 100.05).endswith("El valor del inventario también se calcula con ese costo. Lo cerrado no cambia.")
     and D.texto_del_cambio(T).endswith("El valor del inventario también se calcula con ese costo. Lo cerrado no cambia."),
     "si el inventario casi no cambia, o no se sabe, dice solo que se calcula con ese costo")

ahora = dt.datetime.now().replace(microsecond=0)
R._CACHE.clear()
with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    cur.execute(E.ESQUEMA)
    real = {R._txt(r[0]): float(r[1]) for r in cur.execute("SELECT articulo_id, rd_costo FROM mod.costo_articulo").fetchall()}
    debe(len(real) > 1000, "la base tiene el costo del maestro (%d articulos)" % len(real))
    # El banco prueba las dos posiciones del interruptor sin tocar la de verdad: lo que haya, lo pone en kardex aqui dentro.
    parametro_antes = [(R._txt(r[0]), r[1]) for r in cur.execute(
        "SELECT valor, vigente_desde FROM ctl.parametro WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL").fetchall()]
    de_verdad = R.fuente_del_costo(cur)
    if de_verdad != R.FUENTE_KARDEX:
        cur.execute("UPDATE ctl.parametro SET valor = 'kardex' WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL")
        R._CACHE.clear()
    debe(R.fuente_del_costo(cur) == R.FUENTE_KARDEX, "el interruptor de verdad esta en «%s»; dentro de la transaccion empieza en kardex" % de_verdad)

    print("\n-- El valor del inventario, con el interruptor en kardex --")
    foto0, inv0 = D.valor_inventario(cur)
    inv_apagado = sum(inv0.values())
    de_siempre = {int(r[0]): float(r[1] or 0) for r in cur.execute("""
        WITH c AS (SELECT articulo_id, rd_costo FROM (
                       SELECT articulo_id, rd_costo, ROW_NUMBER() OVER (PARTITION BY articulo_id ORDER BY fecha_documento DESC, rowid_origen DESC) rn
                       FROM mod.fct_movimiento WHERE rd_costo > 0 AND borrado_en_origen_ts IS NULL) x WHERE rn = 1)
        SELECT f.almacen_id, SUM(CASE WHEN f.exist_guardada > 0 THEN f.exist_guardada * c.rd_costo ELSE 0 END)
        FROM foto.existencia_diaria f LEFT JOIN c ON c.articulo_id = f.articulo_id
        WHERE f.fecha = ? GROUP BY f.almacen_id""", foto0).fetchall()}
    debe(sorted(inv0) == sorted(de_siempre) and all(abs(inv0[a] - de_siempre[a]) < 0.01 for a in inv0),
         "apagado, cada almacen vale lo mismo que con la consulta de siempre (%s en total)" % rd(inv_apagado))

    print("\n-- cargar_costos, con costos fabricados --")
    # Dos articulos de verdad, con costo en el kardex y en el maestro, y de mas de RD$ 100: uno cambia de costo y otro lo pierde.
    con_kardex = [R._txt(r[0]) for r in cur.execute("""
        SELECT TOP 40 m.articulo_id FROM mod.costo_articulo m
        WHERE m.rd_costo > 100 AND EXISTS (SELECT 1 FROM mod.fct_movimiento f WHERE f.articulo_id = m.articulo_id AND f.rd_costo > 0
                                                AND f.borrado_en_origen_ts IS NULL)
        ORDER BY m.articulo_id""").fetchall()]
    art_c, art_f, art_n = con_kardex[0], con_kardex[1], "BANCO-VALORAC-1"
    antes_c = cur.execute("SELECT rd_costo, desde_ts FROM mod.costo_articulo WHERE articulo_id = ?", art_c).fetchone()
    otro = cur.execute("SELECT rd_costo, desde_ts, rd_costo_antes FROM mod.costo_articulo WHERE articulo_id = ?", con_kardex[2]).fetchone()
    leidos = dict(real)
    leidos[art_n] = 12.3456
    leidos[art_c] = round(real[art_c] + 10, 4)
    del leidos[art_f]
    debe(C.cargar_costos(cur, leidos) == (1, 1, 1), "una carga con un articulo nuevo, uno que cambia y uno que pierde el costo: 1, 1 y 1")
    fila = cur.execute("SELECT rd_costo, rd_costo_antes, desde_ts, leido_ts FROM mod.costo_articulo WHERE articulo_id = ?", art_c).fetchone()
    debe(abs(float(fila[0]) - leidos[art_c]) < 0.00005 and abs(float(fila[1]) - real[art_c]) < 0.00005 and fila[2] == fila[3] and fila[2] > antes_c[1],
         "el que cambia guarda su costo anterior (%s) y desde cuando tiene el nuevo (%s)" % (fila[1], fila[0]))
    igual = cur.execute("SELECT rd_costo, desde_ts, rd_costo_antes, leido_ts FROM mod.costo_articulo WHERE articulo_id = ?", con_kardex[2]).fetchone()
    debe(tuple(igual[:3]) == tuple(otro) and igual[3] == fila[3], "el que no cambia conserva su costo y su «desde»; solo se le anota que se volvio a leer")
    debe(cur.execute("SELECT COUNT(*) FROM mod.costo_articulo WHERE articulo_id = ?", art_f).fetchone()[0] == 0
         and abs(float(cur.execute("SELECT rd_costo FROM mod.costo_articulo WHERE articulo_id = ?", art_n).fetchone()[0]) - 12.3456) < 0.00005,
         "el que pierde el costo en el maestro sale de la tabla; el nuevo entra")
    cuantos = cur.execute("SELECT COUNT(*) FROM mod.costo_articulo").fetchone()[0]
    try:
        C.cargar_costos(cur, {art_c: 1.0})
        debe(False, "un maestro leido a medias no se carga")
    except SystemExit as e:
        debe("no se toca" in str(e) and cur.execute("SELECT COUNT(*) FROM mod.costo_articulo").fetchone()[0] == cuantos,
             "un maestro leido a medias no se carga y la tabla queda como estaba (el paso falla y lo dice)")

    print("\n-- costo_de, con el interruptor en kardex --")
    R._CACHE.clear()
    debe(R.costo_de(cur, art_c) == R.costo_kardex(cur, art_c) and "costos_maestro" not in R._CACHE,
         "apagado, el costo es el del ultimo movimiento del kardex y el maestro ni se lee")

    print("\n-- costo_de, con el interruptor en maestro (dentro de la transaccion) --")
    cur.execute("UPDATE ctl.parametro SET vigente_hasta = ? WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL", ahora)
    cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                   VALUES ('valor.costo_fuente', ?, 'maestro', 'texto', 'banco')""", ahora)
    R._CACHE.clear()
    debe(R.fuente_del_costo(cur) == R.FUENTE_MAESTRO, "valor.costo_fuente = maestro")
    debe(abs(R.costo_de(cur, art_c) - leidos[art_c]) < 0.00005 and abs(R.costo_de(cur, art_c) - R.costo_kardex(cur, art_c)) > 1,
         "el costo es el del maestro (%s), no el del kardex (%s)" % (R.costo_de(cur, art_c), R.costo_kardex(cur, art_c)))
    debe(R.costo_maestro(cur, art_f) is None and R.costo_de(cur, art_f) == R.costo_kardex(cur, art_f) and R.costo_de(cur, art_f) > 0,
         "un articulo sin costo en el maestro cae al del kardex (%s)" % R.costo_de(cur, art_f))
    debe(R.costo_de(cur, "NO-EXISTE-XYZ") is None and R.costo_de(cur, None) is None, "sin maestro y sin kardex no hay costo, y no se inventa")
    cur.execute("UPDATE ctl.parametro SET valor = 'MAESTRO ' WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL")
    R._CACHE.clear()
    debe(R.fuente_del_costo(cur) == R.FUENTE_MAESTRO, "«MAESTRO », con mayusculas y un espacio, tambien lo prende")
    cur.execute("UPDATE ctl.parametro SET valor = 'promedio' WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL")
    R._CACHE.clear()
    debe(R.fuente_del_costo(cur) == R.FUENTE_KARDEX, "un valor que no se entiende («promedio») deja lo de antes: kardex")
    cur.execute("UPDATE ctl.parametro SET valor = 'maestro' WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL")
    R._CACHE.clear()

    print("\n-- registrar: lo abierto se revalora, lo cerrado guarda su monto --")
    eid = R.abrir_ejecucion(cur, tipo="verificacion", modo="marcha_blanca")
    sem = R._semana(dt.date.today())

    def nace(doc, **k):
        h = dict({"regla_id": "R05", "severidad": "B", "empresa": "DPE", "almacen_id": 101, "articulo_id": art_c, "documento_erp": doc,
                  "semana_hecho": sem, "detalle": "prueba"}, **k)
        R.registrar(cur, eid, h)
        return cur.execute("""SELECT rd_impacto, costo_unitario, hallazgo_id, estado FROM aud.hallazgo
                              WHERE regla_id = 'R05' AND documento_erp = ? AND articulo_id = ?""", doc, art_c).fetchone()

    a = nace("BANCO-VALORAC-A", diferencia=-3.0)
    b = nace("BANCO-VALORAC-B", diferencia=-3.0)
    debe(abs(float(a[0]) - round(3 * leidos[art_c], 2)) < 0.01 and abs(float(a[1]) - leidos[art_c]) < 0.0001,
         "nace valorado al costo del maestro: 3 x %s = %s" % (leidos[art_c], a[0]))
    cur.execute("""UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE hallazgo_id = ?""", b[2])
    leidos[art_c] = round(real[art_c] + 25, 4)                       # el costo del maestro vuelve a cambiar
    C.cargar_costos(cur, leidos)
    R._CACHE.clear()
    a2 = nace("BANCO-VALORAC-A", diferencia=-3.0)                    # la regla lo vuelve a ver
    b2 = cur.execute("SELECT rd_impacto, costo_unitario, hallazgo_id, estado FROM aud.hallazgo WHERE hallazgo_id = ?", b[2]).fetchone()
    debe(abs(float(a2[0]) - round(3 * leidos[art_c], 2)) < 0.01 and a2[3] == "Abierta", "el abierto, al volver a verlo, toma el costo nuevo: %s" % a2[0])
    debe(float(b2[0]) == float(b[0]) and float(b2[1]) == float(b[1]) and b2[3] == "Cerrada", "el cerrado guarda el monto con que se cerro: %s" % b2[0])
    # 01/12/2026 (direccion): «La revision que vuelve a ver un caso sin firma: si, un evento cada vez que le cambia el valor.»
    eventos = lambda hid: cur.execute("""SELECT detalle, usuario, estado_antes, estado_despues FROM aud.hallazgo_evento
                                         WHERE hallazgo_id = ? AND accion = 'revalora' ORDER BY evento_id""", hid).fetchall()
    ea = eventos(a[2])
    debe(len(ea) == 1 and ea[0][1] == "motor" and ea[0][2] == ea[0][3] == "Abierta" and ("de RD$ %.2f" % float(a[0])) in ea[0][0]
         and ("a RD$ %.2f" % float(a2[0])) in ea[0][0],
         "al volver a verlo con otro valor deja UN evento «revalora», con el antes y el despues: %s" % (ea[0][0] if ea else "(ninguno)"))
    a3 = nace("BANCO-VALORAC-A", diferencia=-3.0)                    # otra vez, con el mismo costo
    debe(float(a3[0]) == float(a2[0]) and len(eventos(a[2])) == 1, "si lo vuelve a ver con el mismo valor, no deja otro evento")
    a4 = nace("BANCO-VALORAC-A", diferencia=-5.0)                    # cambia la diferencia: cambia el valor
    ea = eventos(a[2])
    debe(abs(float(a4[0]) - round(5 * leidos[art_c], 2)) < 0.01 and len(ea) == 2 and ("a RD$ %.2f" % float(a4[0])) in ea[1][0],
         "si cambia la diferencia, cambia el valor y deja su evento: %s" % (ea[1][0] if len(ea) > 1 else "(ninguno)"))
    debe(len(eventos(b[2])) == 0, "el cerrado, que nadie revalora, no deja ninguno")
    # 30/11/2026 (direccion): «la vuelta de las 6:10 p. m. revalora todo lo abierto. Un evento solo cuando el valor cambia.
    # Un caso que ya tiene firma no cambia de valor». Todo esto va dentro de un punto de guardado que se deshace: revalorar
    # mira la base entera, y lo que sigue del banco la mide como estaba.
    print("\n-- revalorar_abiertos: todo lo abierto, un evento solo si cambia, y lo firmado no se toca --")
    cur.execute("SAVE TRANSACTION banco_revalorar")
    costo_antes_del_cambio = leidos[art_c]
    fila = lambda hid: cur.execute("SELECT rd_impacto, costo_unitario, estado FROM aud.hallazgo WHERE hallazgo_id = ?", hid).fetchone()   # noqa: E731
    revaloras = lambda hid: cur.execute("SELECT COUNT(*) FROM aud.hallazgo_evento WHERE hallazgo_id = ? AND accion = 'revalora'", hid).fetchone()[0]   # noqa: E731
    c_ = nace("BANCO-VALORAC-C", diferencia=-3.0)                    # abierto; nadie lo vuelve a ver
    d_ = nace("BANCO-VALORAC-D", diferencia=-2.0)                    # abierto y con firma
    e_ = nace("BANCO-VALORAC-E", diferencia=-3.0, rd_impacto=999.99) # trae el monto de su regla: no depende del costo
    cur.execute("UPDATE aud.hallazgo SET es_heredado = 1 WHERE hallazgo_id = ?", c_[2])       # heredado: tambien es «lo abierto»
    cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                   VALUES (?, ?, 'banco', 'firma', 'Abierta', 'Abierta', 'banco: una firma')""", d_[2], dt.datetime.now().replace(microsecond=0))
    leidos[art_c] = round(real[art_c] + 40, 4)                       # el costo del maestro cambia
    C.cargar_costos(cur, leidos)
    R._CACHE.clear()
    r1 = R.revalorar_abiertos(cur)
    c2, d2, e2, bb = fila(c_[2]), fila(d_[2]), fila(e_[2]), fila(b[2])
    debe(abs(float(c2[0]) - round(3 * leidos[art_c], 2)) < 0.01 and abs(float(c2[1]) - leidos[art_c]) < 0.0001 and revaloras(c_[2]) == 1,
         "un abierto que ninguna regla volvio a ver (y heredado) toma el costo de hoy, con UN evento «revalora»: de %s a %s" % (c_[0], c2[0]))
    det = cur.execute("SELECT detalle, usuario, estado_antes, estado_despues FROM aud.hallazgo_evento WHERE hallazgo_id = ? AND accion = 'revalora'", c_[2]).fetchone()
    debe(("de RD$ %.2f" % float(c_[0])) in det[0] and ("a RD$ %.2f" % float(c2[0])) in det[0] and det[1] == "motor" and det[2] == det[3] == "Abierta",
         "el evento dice el antes y el despues, y no cambia el estado")
    debe(float(d2[0]) == float(d_[0]) and float(d2[1]) == float(d_[1]) and revaloras(d_[2]) == 0 and r1["con_firma"] >= 1,
         "el que tiene firma no cambia de valor ni deja evento, y se cuenta aparte (%d)" % r1["con_firma"])
    debe(float(e2[0]) == 999.99 and revaloras(e_[2]) == 0, "el que trae el monto de su regla no depende del costo: se queda en 999.99")
    debe(float(bb[0]) == float(b[0]) and bb[2] == "Cerrada" and revaloras(b[2]) == 0, "el cerrado sigue con el monto con que se cerro")
    debe(r1["revalorados"] >= 1 and r1["mirados"] >= 3, "la cuenta: %d abiertos mirados, %d revalorados (RD$ %s -> RD$ %s)"
         % (r1["mirados"], r1["revalorados"], format(r1["rd_antes"], ",.2f"), format(r1["rd_despues"], ",.2f")))
    r2 = R.revalorar_abiertos(cur)
    debe(r2["revalorados"] == 0 and revaloras(c_[2]) == 1, "otra vez, sin que cambie ningun costo: nada se revalora y no hay evento nuevo")
    d3 = nace("BANCO-VALORAC-D", diferencia=-2.0)                    # la regla vuelve a ver el caso firmado
    debe(float(d3[0]) == float(d_[0]) and float(d3[1]) == float(d_[1]) and d3[3] == "Abierta" and revaloras(d_[2]) == 0,
         "la regla que vuelve a ver un caso con firma tampoco le cambia el monto: %s" % d3[0])
    c3 = nace("BANCO-VALORAC-C", diferencia=-3.0)                    # y al que no tiene firma lo deja al costo de hoy, como siempre
    debe(abs(float(c3[0]) - round(3 * leidos[art_c], 2)) < 0.01, "y al que no tiene firma lo deja al costo de hoy")
    cur.execute("UPDATE aud.hallazgo SET estado = 'Cerrada' WHERE hallazgo_id = ?", d_[2])
    d4 = nace("BANCO-VALORAC-D", diferencia=-2.0)                    # cerrado y vuelve a aparecer: se reabre y se valora de nuevo
    debe(d4[3] == "Reabierta" and abs(float(d4[0]) - round(2 * leidos[art_c], 2)) < 0.01,
         "un caso firmado que se cerro y vuelve a aparecer se reabre y se valora de nuevo: %s" % d4[0])
    cur.execute("ROLLBACK TRANSACTION banco_revalorar")
    leidos[art_c] = costo_antes_del_cambio
    R._CACHE.clear()
    debe(cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE documento_erp IN ('BANCO-VALORAC-C', 'BANCO-VALORAC-D', 'BANCO-VALORAC-E')").fetchone()[0] == 0
         and abs(float(fila(a[2])[1]) - leidos[art_c]) < 0.0001, "y esta parte del banco se deshace entera: la base queda como estaba antes de ella")

    cur.execute("DELETE FROM aud.hallazgo_evento WHERE hallazgo_id IN (?, ?)", a[2], b[2])
    cur.execute("DELETE FROM aud.hallazgo WHERE hallazgo_id IN (?, ?)", a[2], b[2])

    print("\n-- Con la base de verdad: lo abierto, antes y despues --")
    C.cargar_costos(cur, real)                                       # el maestro de verdad otra vez
    R._CACHE.clear()
    semana = P.N.semana_actual(cur, ahora.date())
    # Como estaria la base con el interruptor apagado: cada hallazgo abierto que se valora por costo, al ultimo del kardex.
    # Si el interruptor de verdad ya esta en maestro la base viene revalorada: aqui dentro se devuelve al kardex para medir.
    # Los costos del kardex van primero a una tabla temporal: con la consulta metida dentro del UPDATE tarda minutos (26/11/2026).
    cur.execute("""
        SELECT articulo_id, rd_costo INTO #costo_kardex FROM (
            SELECT articulo_id, rd_costo, ROW_NUMBER() OVER (PARTITION BY articulo_id ORDER BY fecha_documento DESC, rowid_origen DESC) rn
            FROM mod.fct_movimiento WHERE rd_costo > 0 AND borrado_en_origen_ts IS NULL) x WHERE rn = 1""")
    cur.execute("""
        UPDATE h SET rd_impacto = ROUND(ABS(h.diferencia) * k.rd_costo, 2), costo_unitario = k.rd_costo
        FROM aud.hallazgo h JOIN #costo_kardex k ON k.articulo_id = h.articulo_id
        WHERE h.estado IN ('Abierta', 'Reabierta', 'En investigacion') AND h.costo_unitario IS NOT NULL AND h.diferencia IS NOT NULL
          AND ABS(ISNULL(h.rd_impacto, -1) - ROUND(ABS(h.diferencia) * h.costo_unitario, 2)) <= 0.02""")
    hs0 = P.anotar_naturaleza(cur, P.hallazgos_abiertos(cur, semana["id"]))
    perdida0, vigilar0 = P.perdida(hs0), P.a_vigilar(hs0)
    cerrado0 = cur.execute("""SELECT COUNT(*), SUM(ABS(ISNULL(rd_impacto, 0))) FROM aud.hallazgo
                              WHERE estado NOT IN ('Abierta', 'Reabierta', 'En investigacion')""").fetchone()
    # Lo que hara la proxima corrida de las reglas con cada hallazgo abierto que vuelva a ver: su diferencia por el costo de hoy.
    tocados = cur.execute("""
        UPDATE h SET rd_impacto = ROUND(ABS(h.diferencia) * m.rd_costo, 2), costo_unitario = m.rd_costo
        FROM aud.hallazgo h JOIN mod.costo_articulo m ON m.articulo_id = h.articulo_id
        WHERE h.estado IN ('Abierta', 'Reabierta', 'En investigacion') AND h.costo_unitario IS NOT NULL AND h.diferencia IS NOT NULL
          AND ABS(ISNULL(h.rd_impacto, -1) - ROUND(ABS(h.diferencia) * h.costo_unitario, 2)) <= 0.02
          AND ABS(h.costo_unitario - m.rd_costo) > 0.00005""").rowcount
    hs1 = P.anotar_naturaleza(cur, P.hallazgos_abiertos(cur, semana["id"]))
    perdida1, vigilar1 = P.perdida(hs1), P.a_vigilar(hs1)
    al_kardex = P.perdida_al_kardex(cur, hs1)
    cerrado1 = cur.execute("""SELECT COUNT(*), SUM(ABS(ISNULL(rd_impacto, 0))) FROM aud.hallazgo
                              WHERE estado NOT IN ('Abierta', 'Reabierta', 'En investigacion')""").fetchone()
    print("     hallazgos abiertos que cambian de monto: %d" % tocados)
    print("     perdida abierta: %s  ->  %s   (%s)" % (rd(perdida0), rd(perdida1), rd(perdida1 - perdida0)))
    print("     a vigilar:       %s  ->  %s   (%s)" % (rd(vigilar0), rd(vigilar1), rd(vigilar1 - vigilar0)))
    debe(abs(al_kardex - perdida0) < 1.0, "la perdida «al ultimo costo del kardex», calculada despues del cambio, es la que habia antes (%s)" % rd(al_kardex))
    debe(tuple(cerrado0) == tuple(cerrado1), "lo cerrado no cambia: %d hallazgos, %s" % (cerrado1[0], rd(float(cerrado1[1] or 0))))

    print("\n-- El valor del inventario: el mismo costo --")
    foto, inv = D.valor_inventario(cur)
    inv_kardex = sum(D.valor_inventario(cur, R.costo_kardex)[1].values())
    aparte = float(cur.execute("""
        WITH k AS (SELECT articulo_id, rd_costo FROM (
                       SELECT articulo_id, rd_costo, ROW_NUMBER() OVER (PARTITION BY articulo_id ORDER BY fecha_documento DESC, rowid_origen DESC) rn
                       FROM mod.fct_movimiento WHERE rd_costo > 0 AND borrado_en_origen_ts IS NULL) x WHERE rn = 1)
        SELECT SUM(CASE WHEN f.exist_guardada > 0 THEN f.exist_guardada * COALESCE(m.rd_costo, k.rd_costo) ELSE 0 END)
        FROM foto.existencia_diaria f
        LEFT JOIN mod.costo_articulo m ON m.articulo_id = f.articulo_id AND m.rd_costo > 0
        LEFT JOIN k ON k.articulo_id = f.articulo_id
        WHERE f.fecha = ?""", foto).fetchone()[0] or 0)
    debe(abs(sum(inv.values()) - aparte) < 1.0, "prendido, el inventario de la foto del %s vale la existencia por el costo del maestro (y el del kardex donde no hay): %s"
         % (foto, rd(sum(inv.values()))))
    debe(abs(inv_kardex - inv_apagado) < 1.0, "y al ultimo costo del kardex vale lo que valia apagado: %s" % rd(inv_kardex))
    print("     el inventario: %s  ->  %s   (%s, %.1f %%)" % (rd(inv_kardex), rd(sum(inv.values())), rd(sum(inv.values()) - inv_kardex),
                                                              100.0 * (sum(inv.values()) - inv_kardex) / inv_kardex if inv_kardex else 0))

    print("\n-- La linea de aviso: quien la lleva --")
    cambio = D.cambio_de_valoracion(cur)
    debe(cambio == ahora, "hay un cambio que avisar, de las %s" % ahora.strftime("%H:%M"))
    base = P.contexto(cur, ahora)
    esperada = D.texto_del_cambio(ahora, al_kardex, perdida1, inv_kardex, sum(inv.values()))
    debe(base["nota"] == esperada, "el contexto la trae con la diferencia de verdad")
    print("     " + (base["nota"] or "(sin linea)"))
    resumen, semana_txt = P._unir(P.armar_pulso(base)), P._unir(P.armar_ejecutivo(base))
    debe(("ℹ️ " + P.esc(esperada)) in resumen and ("ℹ️ " + P.esc(esperada)) in semana_txt, "el bot la dice en «Inicio» y en «Semana»")
    de_almacen = [P.vista(cur, base, f) for f in base["filtros"] if f["alms"]]
    debe(de_almacen and all("ℹ️" not in P._unir(P.armar_pulso(v)) and "ℹ️" not in P._unir(P.armar_ejecutivo(v)) for v in de_almacen),
         "las %d vistas de un solo almacen no la llevan (el monto es el de la perdida entera)" % len(de_almacen))
    d = RP.datos(cur, ahora)
    pagina = RP.portada(d)
    debe(d["aviso_valor"] == esperada and ('<p class="cambio">%s</p>' % RP.e(esperada)) in pagina, "el gerencial del dia la lleva arriba, antes de las cifras")
    debe("sin justificación, al costo del artículo en el SIC (lo cerrado, al último costo del kardex); los días" in pagina,
         "y su pie dice a que costo va la perdida")
    cap = E.caption_dia(d)
    debe(cap.split("\n")[-1] == "ℹ️ " + esperada and cap.count("\n") == 3, "su mensaje la lleva en un cuarto renglon")
    dd = DR.datos(cur, ahora)
    debe("sin justificación. Al costo del artículo en el SIC (lo cerrado, al último costo del kardex).<br>" in DR.pagina(dd)
         and "cada faltante abierto vale" not in E.caption_direccion(dd) and "cada faltante abierto vale" not in DR.pagina(dd),
         "el gerencial de la semana dice a que costo va («Cómo se mide»); no repite la linea")
    debe(abs(dd["valor"] - sum(inv.values())) < 1.0 and dd["valor"] > 0,
         "y su inventario es el del costo nuevo: %s; faltantes sin resolver %s, el %.2f %% del inventario" % (
             rd(dd["valor"]), rd(dd["abierta"]), 100.0 * dd["abierta"] / dd["valor"]))
    dm = ME.datos(cur, ahora, ME.mes_cerrado(cur, ahora))
    debe("sin justificación, al costo del artículo en el SIC (lo cerrado, al último costo del kardex). <b>Exactitud</b>" in ME.pagina(dm),
         "el gerencial del mes, tambien")
    if PDF:
        html_txt, top, top_perdida = RP.portada_que_cabe(d)
        destino = RP.imprimir(html_txt, Path(PDF))
        debe(RP.paginas(destino) == 1, "con la linea, el gerencial del dia sigue entrando en una hoja (%d renglones por tabla): %s" % (top, destino.name))

    print("\n-- Los faltantes por asunto: lo abierto al maestro, lo cerrado al kardex --")
    falt, _ = D.faltantes(cur, ahora.date())
    ab, ce = [x for x in falt if x["abierto"]], [x for x in falt if not x["abierto"]]
    debe(ab and all(abs(x["rd"] - x["cantidad"] * (R.costo_de(cur, x["codigo"]) or 0.0)) < 0.005 for x in ab),
         "los %d abiertos valen lo que costara ajustarlos" % len(ab))
    debe(ce and all(abs(x["rd"] - x["cantidad"] * (R.costo_kardex(cur, x["codigo"]) or 0.0)) < 0.005 for x in ce),
         "los %d cerrados siguen al ultimo costo del kardex" % len(ce))
    distintos = [x for x in ab if abs((R.costo_de(cur, x["codigo"]) or 0) - (R.costo_kardex(cur, x["codigo"]) or 0)) > 0.005]
    ab_kardex = sum(x["cantidad"] * (R.costo_kardex(cur, x["codigo"]) or 0.0) for x in ab)
    print("     abiertos cuyo costo cambia: %d · faltantes sin resolver: %s (al kardex serian %s)" % (len(distintos), rd(sum(x["rd"] for x in ab)), rd(ab_kardex)))
    print("     el %% de merma (faltantes sin resolver sobre el inventario): %.3f %% al kardex  ->  %.3f %% con el costo nuevo" % (
        100.0 * ab_kardex / inv_kardex if inv_kardex else 0, 100.0 * sum(x["rd"] for x in ab) / sum(inv.values()) if sum(inv.values()) else 0))

    print("\n-- Hasta cuando sale la linea --")
    E.anotar(cur, "pdf_dia", ahora - dt.timedelta(minutes=5), semana["id"], True, "banco: uno de antes del cambio")
    E.anotar(cur, "pdf_dia", ahora + dt.timedelta(minutes=5), semana["id"], False, "banco: uno que n8n no recibio")
    E.anotar(cur, "pdf_op", ahora + dt.timedelta(minutes=5), semana["id"], True, "banco: el operativo, que no lleva montos")
    debe(D.cambio_de_valoracion(cur) == ahora, "un gerencial de antes del cambio, uno que no llego y el operativo no la apagan")
    E.anotar(cur, "pdf_dia", ahora + dt.timedelta(minutes=6), semana["id"], True, "banco: el primero que sale")
    debe(D.cambio_de_valoracion(cur) is None and P.contexto(cur, ahora)["nota"] is None, "cuando el primer gerencial del dia queda enviado, la linea no vuelve a salir")
    debe(D.como_se_valora(cur) == D.AL_MAESTRO, "el pie de los gerenciales sigue diciendo a que costo va")
    con.rollback()
R._CACHE.clear()

with B.conexion() as con:
    cur = con.cursor()
    queda = [(R._txt(r[0]), r[1]) for r in cur.execute(
        "SELECT valor, vigente_desde FROM ctl.parametro WHERE clave = 'valor.costo_fuente' AND vigente_hasta IS NULL").fetchall()]
    debe(queda == parametro_antes and R.fuente_del_costo(cur) == de_verdad
         and cur.execute("SELECT COUNT(*) FROM aud.hallazgo WHERE documento_erp LIKE 'BANCO-VALORAC-%'").fetchone()[0] == 0
         and cur.execute("SELECT COUNT(*) FROM mod.costo_articulo WHERE articulo_id LIKE 'BANCO-%'").fetchone()[0] == 0
         and cur.execute("SELECT COUNT(*) FROM aud.pulso WHERE texto LIKE 'banco: %'").fetchone()[0] == 0
         and cur.execute("SELECT COUNT(*) FROM mod.costo_articulo").fetchone()[0] == len(real),
         "el banco no deja nada escrito y el interruptor de verdad sigue como estaba: «%s»" % de_verdad)

print("\n=== VALORACION: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
