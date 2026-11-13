# -*- coding: utf-8 -*-
"""
banco_muestras.py - Las muestras chicas del gerencial de la semana (13/11/2026, pedido del usuario sobre la semana 46).

  1. Compras en el WMS: solo cuentan las lineas cuyo plazo de 3 dias habiles ya vencio el dia del corte; las demas van
     aparte («N líneas todavía en plazo»). Con menos de 10 lineas vencidas, «muestra chica (N líneas)», sin porcentaje
     grande ni flecha. Por almacen, lo mismo.
  2. Exactitud: por almacen, con menos de 5 contados, «N producto(s) contado(s)»; el total, con menos de 10, «muestra chica».
  3. El texto que acompaña el PDF dice lo mismo que la pagina.

Lee la base real y no escribe nada.

    python banco_muestras.py
"""
import datetime as dt
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B          # noqa: E402
import dinero as D        # noqa: E402
import direccion as DR    # noqa: E402
import entrega as EN      # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, texto):
    global fallas
    print(("  ok  " if cond else "  FALLO: ") + texto)
    if not cond:
        fallas += 1


def visible(h):
    return re.sub(r"<[^>]+>", "", re.sub(r"<style>.*?</style>", "", h, flags=re.S))


with B.conexion(autocommit=False) as con:
    cur = con.cursor()
    print("\n-- 1. El plazo de 3 días hábiles --")
    vence = D.vence_wms_fn(cur)
    habil = {r[0]: bool(r[1]) for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo WHERE fecha BETWEEN '20261102' AND '20261120'").fetchall()}
    debe(vence(dt.date(2026, 11, 10)) == dt.date(2026, 11, 13) and vence(dt.date(2026, 11, 11)) == dt.date(2026, 11, 16),
         "la compra del martes 10/11 vence el viernes 13; la del miércoles 11, el lunes 16")
    debe(vence(dt.date(2026, 11, 6)) == (dt.date(2026, 11, 12) if not habil.get(dt.date(2026, 11, 9), True) else dt.date(2026, 11, 11)),
         "los días que no son hábiles en el calendario no cuentan (el lunes 09/11 %s)" % ("no es hábil" if not habil.get(dt.date(2026, 11, 9), True) else "es hábil"))

    print("\n-- 2. Las líneas en plazo no entran al porcentaje --")
    desde = dt.date(2026, 9, 14)
    todas = D.compras_wms(cur, desde)
    en_plazo = {}
    corte = dt.date(2026, 11, 13)
    vencidas = D.compras_wms(cur, desde, corte=corte, en_plazo=en_plazo)
    s46 = dt.date(2026, 11, 9)
    debe(all(vencidas.get(k, [0, 0])[0] + en_plazo.get(k, 0) == v[0] for k, v in todas.items()),
         "por semana y por almacén: vencidas + en plazo = todas las líneas (%d semanas y almacenes)" % len(todas))
    debe(all(vencidas.get(k, [0, 0])[1] <= v[1] for k, v in todas.items()), "lo registrado vencido nunca pasa de lo registrado")
    viejas = [k for k in todas if (k if isinstance(k, dt.date) else k[0]) <= dt.date(2026, 11, 2)]
    debe(all(tuple(vencidas.get(k, [0, 0])) == tuple(todas[k]) for k in viejas), "las semanas que ya pasaron no cambian (hasta la S45)")
    debe(en_plazo.get(s46, 0) == todas.get(s46, [0, 0])[0] - vencidas.get(s46, [0, 0])[0],
         "la S46 al corte del 13/11: %d vencidas, %d en plazo" % (vencidas.get(s46, [0, 0])[0], en_plazo.get(s46, 0)))
    debe(D.compras_wms(cur, desde, corte=dt.date(2026, 12, 31)).get(s46) == todas.get(s46), "con un corte lejano, todo venció: es lo de siempre")

    print("\n-- 3. Los textos de la tabla --")
    debe(DR.wms_txt(0, None, 16) == "16 en plazo" and DR.wms_txt(0, None, 0) == "—", "sin líneas vencidas: «16 en plazo»; sin nada, «—»")
    t = visible(DR.wms_txt(7, 57.1, 3))
    debe("muestra chica" in t and "7 líneas" in t and "3 en plazo" in t and "%" not in t, "7 líneas: muestra chica, sin porcentaje (%s)" % t)
    t = visible(DR.wms_txt(12, 75.0, 0))
    debe(t.startswith("75 %") and "(12)" in t, "12 líneas: el porcentaje con sus líneas (%s)" % t)
    debe(visible(DR.exactitud_txt(1, 100.0, DR.MIN_CONTADOS_ALM)) == "1 producto contado"
         and visible(DR.exactitud_txt(4, 50.0, DR.MIN_CONTADOS_ALM)) == "4 productos contados", "un almacén con menos de 5: «N producto(s) contado(s)»")
    debe(visible(DR.exactitud_txt(6, 50.0, DR.MIN_CONTADOS_ALM)).startswith("50 %"), "un almacén con 5 o más: el porcentaje")
    t = visible(DR.exactitud_txt(9, 70.0, DR.MIN_CONTADOS))
    debe("muestra chica" in t and "9 productos" in t and "%" not in t, "el total con menos de 10: muestra chica (%s)" % t)

    print("\n-- 4. La página y su texto --")
    dd = DR.datos(cur, dt.datetime(2026, 11, 13, 18, 10), s46)
    a = dict(dd["actual"])
    debe("en_plazo" in a and all("en_plazo" in x for x in dd["por_alm"]), "la semana y cada almacén traen sus líneas en plazo")
    def con_actual(**k):
        x = dict(a, **k)
        return dict(dd, actual=x, serie=dd["serie"][:-1] + [x])
    chica = con_actual(lineas=7, registradas=4, wms=57.1, en_plazo=3, contados=8, exactos=6, exactitud=75.0)
    h = DR.pagina(chica)
    tile = h.split("Compras en el WMS</div>", 1)[1].split('<div class="tile">', 1)[0]
    debe("muestra chica" in tile and "7 líneas vencidas" in tile and "▲" not in tile and "▼" not in tile and "57 %" not in tile
         and "3 líneas todavía en plazo" in tile, "compras con 7 líneas: «muestra chica» con sus 7 líneas, sin porcentaje ni flecha, y lo que sigue en plazo")
    tile = h.split("Exactitud del inventario</div>", 1)[1].split('<div class="tile">', 1)[0]
    debe("muestra chica" in tile and "8 productos contados" in tile and "▲" not in tile and "▼" not in tile and "75 %" not in tile,
         "exactitud con 8 contados: «muestra chica» con sus 8 productos, sin flecha")
    debe("Se contaron 8 productos: muestra chica." in visible(h) and "cuadró con el ERP el" not in visible(h), "y el resumen no da el porcentaje")
    cap = EN.caption_direccion(chica)
    debe("muestra chica (8 productos)" in cap and "muestra chica (7 líneas)" in cap and "%" not in cap.split("Exactitud", 1)[1].split("\n")[0],
         "el texto del PDF dice lo mismo (%s)" % cap.split("\n")[1])
    sin = con_actual(lineas=0, registradas=0, wms=None, en_plazo=16)
    debe("sin líneas vencidas" in DR.pagina(sin) and "16 líneas todavía en plazo" in EN.caption_direccion(sin),
         "sin líneas vencidas: lo dice la página y el texto («16 líneas todavía en plazo»)")
    bien = con_actual(lineas=20, registradas=15, wms=75.0, en_plazo=2, contados=20, exactos=15, exactitud=75.0)
    hb = DR.pagina(bien)
    tile = hb.split("Compras en el WMS</div>", 1)[1].split('<div class="tile">', 1)[0]
    debe("75 %" in tile and "2 líneas todavía en plazo" in tile, "con 20 líneas: el porcentaje y, aparte, lo que sigue en plazo")
    con.rollback()

print("\n=== MUESTRAS CHICAS: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
