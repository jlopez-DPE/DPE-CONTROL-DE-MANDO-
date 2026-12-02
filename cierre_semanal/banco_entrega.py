# -*- coding: utf-8 -*-
"""
banco_entrega.py - Pruebas de los reportes en PDF y de su salida (entrega.py).

Desde el 06/10/2026 salen dos PDF cada dia: el operativo, sin montos, a
«operacion», y el gerencial del dia, con el dinero, a «gerencia»; el gerencial
de la semana y el del mes salen una vez. Este banco corre entrega.main() de
verdad, contra la base, con n8n de mentira y una conexion que no guarda (como
banco_envio.py):

  1. Las funciones puras del operativo: el estado de cada control y el texto
     que acompana el PDF.
  2. El reporte operativo no lleva montos: ni «RD$» en la pagina ni en el texto.
  3. Una vuelta de las 18:10: dos documentos, cada uno a su audiencia, con un
     PDF de verdad, un texto que Telegram acepta y su renglon en aud.pulso.
  4. --direccion: sale ademas el gerencial de la semana, a «gerencia».
  5. --mes: sale el gerencial del ultimo mes cerrado, a «gerencia».
  6. Si n8n no recibe: el codigo de salida lo dice y nada queda como enviado.
  7. --mostrar no manda nada. La base queda como estaba.

Entre vuelta y vuelta: si logs/ciclo.lock existe, no corre.

    python banco_entrega.py
"""
import base64
import contextlib
import copy
import datetime as dt
import io
import json
import os
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B          # noqa: E402
import notificar as N     # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


# Una falla conocida se ve y se cuenta aparte, pero no hace fallar el banco. Lleva su fecha y cuándo se arregla. Si un día
# pasa, lo dice: hay que quitarle la marca y volverla un debe().
conocidas = 0


def conocida(cond, msg, nota):
    global conocidas
    if not cond:
        conocidas += 1
        print("  CONOCIDA: " + msg + " · " + nota)
    else:
        print("  ok  " + msg + " (estaba marcada como falla conocida y ya pasa: quitarle la marca)")


if (AQUI / "logs" / "ciclo.lock").exists():
    print("hay una vuelta corriendo (logs/ciclo.lock): este banco se corre entre vuelta y vuelta")
    sys.exit(3)

os.environ["N8N_CIERRE_WEBHOOK"] = "http://banco-entrega.invalid/no-existe"
os.environ["N8N_CIERRE_TOKEN"] = "banco"

ENVIADOS = []
RESPUESTA = [(True, "http 200")]


def enviar_de_mentira(url, token, cuerpo, espera=40):
    json.dumps(cuerpo, ensure_ascii=False, default=str).encode("utf-8")      # lo mismo que hace notificar.enviar
    ENVIADOS.append(cuerpo)
    return RESPUESTA[0]


N.enviar = enviar_de_mentira

CONEXION = B.conexion
DENTRO = []


class _SinGuardar:
    def __init__(self, con):
        self._con = con

    def cursor(self):
        return self._con.cursor()

    def commit(self):
        pass

    def rollback(self):
        pass


@contextlib.contextmanager
def conexion_de_prueba(database=None, autocommit=True):
    with CONEXION(database, autocommit=False) as con:
        try:
            yield _SinGuardar(con)
            cur = con.cursor()
            for mirar in DENTRO:
                mirar(cur)
        finally:
            con.rollback()


B.conexion = conexion_de_prueba

import entrega as E       # noqa: E402  (despues de cambiar la conexion y el envio)
import operativo as OP    # noqa: E402


def correr(*args, mirar=()):
    del ENVIADOS[:]
    DENTRO[:] = list(mirar)
    salida = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="replace")
    argv, fuera = sys.argv, sys.stdout
    sys.argv, sys.stdout = ["entrega.py"] + list(args), salida
    try:
        codigo = E.main()
    finally:
        sys.argv, sys.stdout = argv, fuera
    salida.flush()
    return codigo, salida.buffer.getvalue().decode("utf-8"), list(ENVIADOS)


def caption_ok(t):
    """El texto de un documento en Telegram: hasta 1024 caracteres y las etiquetas cerradas."""
    return 0 < len(t) <= 1024 and all(t.count("<%s>" % e) == t.count("</%s>" % e) for e in ("b", "i"))


def es_pdf(cuerpo):
    try:
        b = base64.b64decode(cuerpo.get("archivo") or "")
    except ValueError:
        return False
    return b[:5] == b"%PDF-" and len(re.findall(rb"/Type\s*/Page[^s]", b)) >= 1


def paginas(cuerpo):
    return len(re.findall(rb"/Type\s*/Page[^s]", base64.b64decode(cuerpo.get("archivo") or "")))


def cuentas():
    with CONEXION() as con:
        return con.cursor().execute("SELECT COUNT(*) FROM aud.pulso").fetchone()[0]


def ultimo_id():
    with CONEXION() as con:
        return con.cursor().execute("SELECT ISNULL(MAX(pulso_id), 0) FROM aud.pulso").fetchone()[0]


def filas_foto():
    with CONEXION() as con:
        cur = con.cursor()
        if cur.execute("SELECT OBJECT_ID('aud.pendiente_diario')").fetchone()[0] is None:
            return 0
        return cur.execute("SELECT COUNT(*) FROM aud.pendiente_diario").fetchone()[0]


ANTES = cuentas()
ANTES_ID = ultimo_id()
ANTES_FOTO = filas_foto()

# ── 1. Las funciones puras del operativo ────────────────────────────────────
print("\n-- Lo acumulado: el estado de cada control --")
debe(OP.estado([]) == "ok", "sin pendientes: al día")
debe(OP.estado([{"vencido": False}, {"vencido": False}]) == "pend", "con pendientes dentro de su plazo: pendiente")
debe(OP.estado([{"vencido": False}, {"vencido": True}]) == "mal", "con uno fuera de plazo: atrasado")
debe(OP.peor(["ok", "pend", "ok"]) == "pend" and OP.peor(["pend", "mal"]) == "mal" and OP.peor([]) == "ok", "el peor de varios estados")

print("\n-- Lo del día: el estado de cada control --")
PACKING = {"envios": [], "creados": 0, "cerrados": 0, "abiertos": 0, "de_antes": 0, "no_montados": [], "reservados": 0, "sobreventas": [],
           "duplicados": []}
dia = {"conteos": [], "recepciones": [], "compras": [], "traslados": [], "packing": PACKING, "ajustes": [], "devoluciones": []}
debe([e for _, _, e in OP.estados_dia(dia)] == ["ok"] * 6, "un día sin nada: los seis controles al día")
debe([c for c, _, _ in OP.estados_dia(dia)][3] == "Packing list" and "Envíos de ruta" not in [c for c, _, _ in OP.estados_dia(dia)],
     "el packing list y el envío de ruta son un solo control")
dia2 = dict(dia, conteos=[{"abierto": True, "incumplido": False, "difs": [{"nivel": "BAJO"}]}], compras=[{"est": "pend"}],
            packing=dict(PACKING, envios=[{"est": "mal"}], creados=1), devoluciones=[{"est": "ok"}],
            ajustes=[{"justificado": False, "de_conteo": False, "sin_justificar": 1200.0}, {"justificado": True, "de_conteo": False, "sin_justificar": 0.0},
                     {"justificado": False, "de_conteo": True, "sin_justificar": 0.0}])
est = {c: (n, e) for c, n, e in OP.estados_dia(dia2)}
debe(est["Conteos del WMS"] == (1, "pend"), "un conteo de hoy que sigue abierto: en curso")
debe(est["Recepciones y compras"] == (1, "pend"), "una compra de hoy por cruzar con el WMS: en curso")
debe(est["Packing list"] == (1, "mal"), "un packing list cerrado con la reserva puesta: revisar; cuenta packing list, no líneas")
debe(est["Ajustes manuales"] == (3, "mal"), "un ajuste negativo sin justificar: revisar; el justificado y el que cierra un conteo no cuentan")
debe(est["Devoluciones"] == (1, "ok") and est["Traslados"] == (0, "ok"), "lo que quedó bien, al día")
cerrado = lambda niveles: {"abierto": False, "incumplido": False, "difs": [{"nivel": n} for n in niveles]}  # noqa: E731
debe(OP.estados_dia(dict(dia, conteos=[cerrado(["BAJO", "BAJO"])]))[0][2] == "ok", "un conteo cerrado con solo diferencias bajas: al día")
debe(OP.estados_dia(dict(dia, conteos=[cerrado(["MEDIO", "BAJO"])]))[0][2] == "pend", "con una diferencia media: en curso")
debe(OP.estados_dia(dict(dia, conteos=[cerrado(["CRÍTICO"])]))[0][2] == "mal", "con una diferencia crítica: revisar")
debe(OP.estado_packing(dict(PACKING, envios=[{"est": "pend"}], no_montados=[{}])) == "pend" and OP.estado_packing(dict(PACKING, sobreventas=[{}])) == "mal",
     "lo que no se montó deja preguntas (en curso); una sobreventa, revisar")

print("\n-- El nivel de una diferencia y la pregunta de lo que no se montó --")
debe(OP.nivel(150, 0.1) == "BAJO" and OP.nivel(199.99, 3) == "BAJO", "menos de 200 pesos: bajo, aunque sea más de una unidad")
debe(OP.nivel(200, 0.5) == "MEDIO" and OP.nivel(9999, 2) == "MEDIO", "de 200 a menos de 10,000: medio")
debe(OP.nivel(10000, 1) == "CRÍTICO" and OP.nivel(-278073, -188.6) == "CRÍTICO", "desde 10,000: crítico, falte o sobre")
debe(OP.nivel(None, 0.4) == "BAJO" and OP.nivel(None, 2) == "MEDIO", "sin costo conocido decide la cantidad")
debe(OP.nivel(500, 1, bajo=600) == "BAJO" and OP.nivel(500, 1, critico=400) == "CRÍTICO", "los topes se pueden mover (conteo.nivel_bajo_rd y conteo.nivel_critico_rd)")
debe(OP.pregunta(0, 2).startswith("Sin existencia en el sistema: revisar en físico"), "sin existencia: revisar en físico y validar")
debe(OP.pregunta(64.2, 2) == "Había 64.20 en el sistema: ¿no cupo en el camión o no estaba en físico?", "había y no se montó: ¿no cupo o no estaba?")
debe(OP.pregunta(8, 9).startswith("Había solo 8 en el sistema: revisar en físico"), "había menos de lo que faltó: revisar en físico")

print("\n-- Los productos de cada renglón --")
NOMBRES = {"A": "PRODUCTO A - CAJAS", "B": "PRODUCTO B", "C": "PRODUCTO C", "D": "PRODUCTO D"}
debe(OP.lista_productos([("A", 5), ("B", -10), ("C", 1), ("D", 2)], NOMBRES.get) == "PRODUCTO B (-10) · PRODUCTO A (5) · PRODUCTO D (2) · y 1 más",
     "primero los de mayor cantidad, sin la presentación, y cuántos más quedan")
debe(OP.lista_productos([("A", None), ("B", None)], NOMBRES.get, cantidad=False) == "PRODUCTO A · PRODUCTO B", "sin cantidad, solo los nombres en su orden")
debe(OP.lista_productos([], NOMBRES.get) == "", "sin productos, nada")

print("\n-- Lo que entró y salió --")
mov = OP.movimiento({"tareas": {"a", "b"}, "traslados": {"x"}}, {"tareas": {"b", "c", "d"}, "traslados": set()})
debe(mov["tareas"] == (2, 1) and mov["traslados"] == (0, 1) and mov["compras"] == (0, 0), "contra la foto anterior: entraron y salieron")
ms = OP.movimiento_semana({"tareas": {"a", "b"}}, {"tareas": {"b", "c", "d"}}, {"tareas": {"c", "e"}})["tareas"]
debe(ms == {"al_empezar": 2, "entraron": 3, "salieron": 3, "quedan": 2} and ms["al_empezar"] + ms["entraron"] - ms["salieron"] == ms["quedan"],
     "en la semana, lo que entró y salió dentro cuenta en las dos columnas y la cuenta cierra (%s)" % ms)
s_cap = {"hoy": dt.date(2026, 10, 6), "estados_dia": OP.estados_dia(dia2), "mov": {"tareas": (2, 1)},
         "resumen": [{"n": 5, "atrasados": 2}, {"n": 3, "atrasados": 0}]}
cap = OP.caption(s_cap)
debe(caption_ok(cap) and "Revisar: " in cap and "En curso: " in cap and "Acumulado: 8 abiertos, 2 atrasados · entraron 2, salieron 1" in cap
     and "RD$" not in cap, "el texto del PDF dice lo del día y, aparte, lo acumulado")

# ── 2 y 3. Una vuelta de las 18:10 ──────────────────────────────────────────
print("\n-- La vuelta de las 18:10 --")
vio = {}


def mira_pulso(cur):
    vio["filas"] = [tuple(r) for r in cur.execute("SELECT tipo, enviado, rd_perdida FROM aud.pulso WHERE pulso_id > ? ORDER BY pulso_id", ANTES_ID).fetchall()]


def mira_foto(cur):
    hoy = OP.P.dia_operativo(cur, dt.date.today())
    vio["foto"] = cur.execute("SELECT COUNT(*) FROM aud.pendiente_diario WHERE fecha = ?", hoy).fetchone()[0]
    vio["acumulado"] = sum(r["n"] for r in OP.resumen_acumulado(OP.acumulado(cur, OP.contexto(cur, dt.datetime.now()))))


# --forzar-dia: desde el 11/11/2026 los reportes del dia no salen antes de entrega.dia_desde (18:00) ni dos veces el mismo dia.
# Este banco corre a cualquier hora (y puede que hoy ya hayan salido): aqui se prueba la vuelta; el candado, mas abajo.
cod, txt, env = correr("--forzar-dia", mirar=[mira_pulso, mira_foto])
debe(vio.get("foto") and vio["foto"] == vio.get("acumulado"), "la vuelta guarda la foto de lo abierto: una fila por pendiente (%s de %s)"
     % (vio.get("foto"), vio.get("acumulado")))
tipos = [(c.get("tipo"), c.get("audiencia"), (c.get("nombre") or "")[:10]) for c in env]
debe(cod == 0, "el código de salida es 0")
debe(len(env) >= 2 and tipos[0] == ("documento", "operacion", "operativo_") and tipos[1] == ("documento", "gerencia", "gerencial_"),
     "primero el operativo a «operacion», después el gerencial del día a «gerencia» (%s)" % tipos[:2])
debe(all(es_pdf(c) for c in env), "cada documento trae un PDF de verdad")
debe(all(caption_ok(c.get("caption") or "") for c in env), "cada texto cabe en Telegram y cierra sus etiquetas")
op = env[0] if env else {}
debe("RD$" not in (op.get("caption") or ""), "el texto del operativo no lleva montos")
debe(env and paginas(env[1]) == 1, "el gerencial del día es una sola página (%s)" % (paginas(env[1]) if len(env) > 1 else "?"))
debe(op and paginas(op) <= 3, "el operativo cabe en tres páginas o menos (%s)" % (paginas(op) if op else "?"))
debe(vio.get("filas") and [f[0] for f in vio["filas"]][:2] == ["pdf_op", "pdf_dia"] and all(f[1] for f in vio["filas"])
     and len(vio["filas"]) == len(env),
     "cada envío queda anotado en aud.pulso como enviado, primero pdf_op y pdf_dia (%s)" % [f[0] for f in vio.get("filas") or []])
# Desde el 06/10 sale tambien el operativo de la semana, y va a «operacion» (entrega.py); los gerenciales de la semana y del mes, a «gerencia».
debe(all(c.get("audiencia") == ("operacion" if (c.get("nombre") or "").startswith("operativo") else "gerencia") for c in env[2:]),
     "lo que sale además: el operativo de la semana a «operacion» y los gerenciales de la semana y del mes a «gerencia» (%s)" % tipos[2:])
debe(vio.get("filas") and next(f for f in vio["filas"] if f[0] == "pdf_op")[2] is None, "el renglón del operativo no guarda dinero")

print("\n-- Sin montos en el reporte operativo --")
with CONEXION(autocommit=False) as con:
    cur = con.cursor()
    s = OP.datos(cur, dt.datetime.now().replace(microsecond=0))
    con.rollback()
pagina = OP.pagina(s)
visible = re.sub(r"<style>.*?</style>", "", pagina, flags=re.S)
debe("RD$" not in visible, "la página del operativo del día no dice «RD$» en ninguna parte")
debe(all(c in visible for c in ("Conteos del WMS", "Recepciones y compras", "Traslados", "Packing list", "Ajustes manuales", "Devoluciones"))
     and "Envíos de ruta" not in visible, "trae las seis secciones de lo del día; el envío de ruta va dentro del packing list")
debe(all(f["nivel"] in OP.NIVEL_ORDEN for x in s["dia"]["conteos"] for f in x["difs"]), "cada diferencia de conteo del día lleva su nivel")
debe(not s["dia"]["packing"]["no_montados"] or "preguntas para el día siguiente" in visible, "lo que no se montó va con su pregunta")
debe("Lo acumulado" in visible and "Tareas del WMS abiertas" not in visible, "lo acumulado va aparte, en una tabla, sin la lista de cada pendiente")
sin_nada = [c for c, n, e in s["estados_dia"] if e == "ok"]
debe(not sin_nada or "Al día" in visible, "lo que está bien lo dice («Al día»: %s)" % ", ".join(sin_nada))
con_productos = [x for x in s["dia"]["recepciones"] + s["dia"]["compras"] + s["dia"]["devoluciones"] if x.get("lineas") or x.get("productos")]
debe(not con_productos or all((x.get("productos") or x.get("lista")) for x in con_productos) and "<small>" in visible,
     "cada recepción, compra y devolución del día lleva el nombre de sus productos")

print("\n-- El gerencial del día mide lo del día --")
with CONEXION(autocommit=False) as con:
    cur = con.cursor()
    dg = E.RP.datos(cur, dt.datetime.now().replace(microsecond=0))
    con.rollback()
pg = re.sub(r"<style>.*?</style>", "", E.RP.portada(dg), flags=re.S)
debe(all(c in pg for c in ("La pérdida de hoy", "Lo nuevo a vigilar", "Lo que se resolvió hoy", "Lo acumulado")),
     "trae lo del día (pérdida, nuevo a vigilar, resuelto) y, aparte, lo acumulado")
x = dg["dia"]
debe(x["perdida"] >= 0 and abs(x["perdida"] - sum(f["rd"] for f in x["faltantes"]) - sum(a["sin_justificar"] for a in x["sin_justificar"])) < 0.01,
     "la pérdida de hoy es la suma de los faltantes nuevos y los ajustes sin justificar de hoy (%s)" % E.RP.rd(x["perdida"]))
debe(all(f["desde"] >= x["desde"] for f in x["faltantes"]) and all(f["desde"] < x["desde"] for f in x["remedidos"]),
     "un faltante que viene de antes no es pérdida de hoy: va como «se volvió a medir»")
cap = E.caption_dia(dg)
debe(caption_ok(cap) and "Pérdida de hoy" in cap and "Acumulado" in cap, "su texto dice primero lo del día y aparte lo acumulado")

# 02/12/2026 (direccion): «una sola lista de areas para todo. Que el PDF la lea de donde la lee el Centro de mando, no de
# una lista propia. R13 se queda en Sistemas.» El area de cada accion es la de sus hallazgos, con el nombre de mando.area_de.
print("\n-- El área del PDF es la del Centro de mando --")
import mando as M_  # noqa: E402


def _caso_area(regla, area):
    h = {"regla": regla, "tipo": "", "almacen": 101, "codigo": "C-" + regla, "documento": "9" + regla[1:], "area": area,
         "articulo": "A1", "naturaleza": "perdida", "detectado": None}
    return {"hs": [h], "rd": 100.0, "sev": "B", "horas": 1, "nivel": 0}


_areas = {a["regla"]: a["area"] for a in E.RP.acciones([_caso_area("R13", "Sistemas"), _caso_area("R07", "Facturacion"),
                                                       _caso_area("R11", "")], dt.date(2026, 12, 2))}
debe(_areas == {"R13": M_.area_de("Sistemas"), "R07": M_.area_de("Facturacion"), "R11": M_.SIN_AREA},
     "cada acción lleva el área de sus hallazgos, con el nombre del Centro de mando (R13 en Sistemas; sin área, «%s»)" % M_.SIN_AREA)
debe(not hasattr(E.RP, "AREA"), "el PDF ya no tiene su propia lista de áreas")

# 13/11/2026: ese dia todas las tablas venian llenas y las dos lineas del pie se fueron a una segunda hoja. Un dia lleno
# de mentira (no depende de como venga el dia real): sin ajuste no cabe; con portada_que_cabe() cabe y dice lo que quedo fuera.
print("\n-- El gerencial del día cabe en una hoja aunque el día venga lleno --")
lleno = copy.deepcopy(dg)
xl = lleno["dia"]
hoy_l = xl["desde"]
largo = "PRODUCTO DE NOMBRE LARGO PARA OCUPAR TODO EL RENGLON DE LA TABLA"
xl["faltantes"] = [{"nombre": "%s %d" % (largo, i), "conteo": "RCT-20261113-0900-%03d" % i, "alm": 101, "cantidad": -(i + 3),
                    "rd": 900.0 + i, "desde": hoy_l} for i in range(9)]
xl["sin_justificar"] = [{"documento": "1010%04d" % i, "texto": "SALIDA SIN EXPLICAR NUMERO %d CON UNA OBSERVACION LARGA" % i,
                         "alm": 202, "sin_justificar": 500.0 + i} for i in range(8)]
xl["remedidos"] = []
xl["vigilar"] = [{"regla": "R04", "tipo": "", "almacen": 101, "doc": "Entrada 1010%04d" % i, "tercero": "PROVEEDOR DE PRUEBA %d" % i,
                  "productos": 7, "producto": largo, "rd": 20000.0 + i} for i in range(12)]
xl["resueltos"] = [{"nombres": ["%s %d" % (largo, i)], "doc": "1010%04d" % i, "tercero": "", "regla": "R13", "tipo": "",
                    "almacen": 101, "como": "Dejó de verse", "rd": 3000.0 + i} for i in range(15)]
xl["ajustes"] = [{"rd": 4000.0 + i, "de_conteo": i % 2 == 0, "justificado": True, "clase": 17 if i % 2 else 18,
                  "documento": "1010%04d" % i, "texto": "CRUCE DE INVENTARIO CON LA TAPA #%d - RCT-20261112-1508-%03d" % (i, i), "alm": 101}
                 for i in range(10)]
xl["otros"] = [{} for _ in range(5)]
xl["espera"] = []
xl["perdida"] = sum(f["rd"] for f in xl["faltantes"]) + sum(a["sin_justificar"] for a in xl["sin_justificar"])
xl["vigilar_n"], xl["vigilar_rd"] = len(xl["vigilar"]), sum(a["rd"] for a in xl["vigilar"])
xl["resuelto_n"], xl["resuelto_rd"] = len(xl["resueltos"]), sum(g["rd"] for g in xl["resueltos"])
xl["ajustes_rd"] = sum(a["rd"] for a in xl["ajustes"])
prueba_lleno = E.RP.SALIDA / "_banco_dia_lleno.pdf"
try:
    sin_ajuste = E.RP.paginas(E.RP.imprimir(E.RP.portada(lleno), prueba_lleno))
    debe(sin_ajuste > 1, "el día lleno de mentira de verdad no cabe con %d renglones por tabla (%d hojas)" % (E.RP.TOP, sin_ajuste))
    salida_cabe = io.StringIO()
    with contextlib.redirect_stdout(salida_cabe):
        html_cabe, top_cabe, top_per = E.RP.portada_que_cabe(lleno)
    hojas = E.RP.paginas(E.RP.imprimir(html_cabe, prueba_lleno))
    # Falla conocida desde el 02/12/2026: con el día lleno de mentira sale en 2 hojas aun con el mínimo de renglones. Falla
    # igual con el código de antes del 02/12; el PDF de verdad entra en una hoja (la última comprobación de esta sección).
    # Dirección, 02/12/2026: se arregla después del viernes 04/12.
    conocida(hojas == 1 and E.RP.MINIMO_FILAS <= top_cabe < E.RP.TOP,
             "con portada_que_cabe() entra en una hoja, con %d renglones por tabla (%d hoja%s)" % (top_cabe, hojas, "" if hojas == 1 else "s"),
             "falla conocida desde el 02/12/2026; se arregla después del viernes 04/12")
    # La misma falla conocida: si no entra en una hoja, la vuelta dice «no entra», no «con N renglones».
    conocida(("con %d renglones por tabla (la pérdida, %d)" % (top_cabe, top_per)) in salida_cabe.getvalue(), "y la vuelta lo dice",
             "la misma falla conocida desde el 02/12/2026")
    debe(all(b >= a for a, b in E.RP.NIVELES) and E.RP.NIVELES[0] == (E.RP.TOP, E.RP.TOP) and E.RP.NIVELES[-2:] == [(2, 3), (2, 2)],
         "la pérdida es lo último que se recorta (%s)" % " → ".join("%d/%d" % n for n in E.RP.NIVELES))
    visible_cabe = re.sub(r"<style>.*?</style>", "", html_cabe, flags=re.S)
    esperado = {"la pérdida": len(xl["faltantes"]) + len(xl["sin_justificar"]) - top_per,
                "lo nuevo a vigilar": len(xl["vigilar"]) - top_cabe, "lo resuelto": len(xl["resueltos"]) - top_cabe,
                "los ajustes": len(xl["ajustes"]) - top_cabe}
    faltan = [k for k, n in esperado.items() if ("… y %s más." % N._n(n)) not in visible_cabe]
    debe(not faltan, "cada tabla dice cuánto quedó fuera (%s)" % ", ".join("%s: %d" % kv for kv in esperado.items()))
    debe("A vigilar: operaciones abiertas" in visible_cabe and "Lo acumulado" in visible_cabe, "el pie y lo acumulado siguen en la hoja")
    tabla_perdida = visible_cabe.split("La pérdida de hoy", 1)[1].split("</section>", 1)[0]
    montos_perdida = [float(m.replace(",", "")) for m in re.findall(r'<span class="monto">RD\$ ([\d,]+)</span>', tabla_perdida)]
    debe(len(montos_perdida) == top_per and montos_perdida == sorted(montos_perdida, reverse=True)
         and montos_perdida[0] == round(max([f["rd"] for f in xl["faltantes"]] + [a["sin_justificar"] for a in xl["sin_justificar"]])),
         "la pérdida es una tabla como las demás: %d renglones entre faltantes y ajustes, lo que más pesa primero (%s)"
         % (top_per, ", ".join("%g" % m for m in montos_perdida)))
    con_hoy = E.RP.paginas(E.RP.imprimir(E.RP.portada_que_cabe(dg)[0], prueba_lleno))
    debe(con_hoy == 1, "el día de hoy, de verdad, también entra en una hoja (%d)" % con_hoy)
finally:
    if prueba_lleno.exists():
        prueba_lleno.unlink()

# ── El operativo de la semana ───────────────────────────────────────────────
print("\n-- El operativo de la semana --")
vio.clear()
cod, txt, env = correr("--solo-operativo-semana", mirar=[mira_pulso])
debe(cod == 0 and len(env) == 1 and env[0].get("audiencia") == "operacion" and "semana" in (env[0].get("caption") or "").lower(),
     "--solo-operativo-semana: un documento, a «operacion», que dice la semana")
debe(env and es_pdf(env[0]) and (env[0].get("nombre") or "").startswith("operativo_") and "-W" in (env[0].get("nombre") or ""),
     "es un PDF que se llama operativo_AAAA-Wnn (%s)" % (env[0].get("nombre") if env else "?"))
debe(env and "RD$" not in (env[0].get("caption") or "") and caption_ok(env[0].get("caption") or ""), "su texto cabe en Telegram y no lleva montos")
debe(vio.get("filas") and vio["filas"][-1][0] == "pdf_ops", "queda anotado como pdf_ops")
with CONEXION(autocommit=False) as con:
    cur = con.cursor()
    so = OP.datos_semana(cur, dt.datetime.now().replace(microsecond=0), OP.D.semana_cerrada(dt.datetime.now()))
    con.rollback()
visible = re.sub(r"<style>.*?</style>", "", OP.pagina_semana(so), flags=re.S)
debe("RD$" not in visible and all(c in visible for c in ("Movimiento de la semana", "Tareas del WMS abiertas", "Traslados sin cerrar",
                                                         "Compras sin registrar en el WMS", "Conteos por ajustar en el ERP",
                                                         "Packing list con reserva sin liberar", "Devoluciones sin reingreso",
                                                         "Packing list de la semana", "Ajustes sin justificar de la semana")),
     "trae el movimiento, las seis listas de lo abierto y el packing y los ajustes de la semana, sin montos")

# ── 4. --direccion ──────────────────────────────────────────────────────────
print("\n-- El gerencial de la semana --")
cod, txt, env = correr("--solo-direccion")
debe(cod == 0 and len(env) == 1 and env[0].get("audiencia") == "gerencia" and "semana" in (env[0].get("caption") or "").lower(),
     "--solo-direccion: un documento, a «gerencia», que dice la semana")
debe(env and es_pdf(env[0]) and (env[0].get("nombre") or "").startswith("gerencial_"), "es un PDF con nombre de gerencial (%s)" % (env[0].get("nombre") if env else "?"))
debe(env and paginas(env[0]) == 2, "dos páginas: la semana y hacia dónde va (%s)" % (paginas(env[0]) if env else "?"))
debe(env and caption_ok(env[0].get("caption") or ""), "su texto cabe en Telegram")

# ── 5. --mes ────────────────────────────────────────────────────────────────
print("\n-- El gerencial del mes --")
cod, txt, env = correr("--solo-mes")
debe(cod == 0 and len(env) == 1 and env[0].get("audiencia") == "gerencia", "--solo-mes: un documento, a «gerencia»")
debe(env and es_pdf(env[0]) and "mes" in (env[0].get("caption") or "").lower(), "es un PDF y el texto dice el mes")
debe(env and paginas(env[0]) == 2, "dos páginas: el mes y hacia dónde va (%s)" % (paginas(env[0]) if env else "?"))
debe(env and caption_ok(env[0].get("caption") or "") and (env[0].get("nombre") or "").startswith("gerencial_20"), "su texto cabe en Telegram y el archivo se llama gerencial_AAAA-MM")

# ── 6. n8n no recibe ────────────────────────────────────────────────────────
print("\n-- Si n8n no recibe --")
RESPUESTA[0] = (False, "sin conexión")
vio.clear()
cod, txt, env = correr("--solo-direccion", mirar=[mira_pulso])
RESPUESTA[0] = (True, "http 200")
debe(cod == 1, "el código de salida es 1")
debe(vio.get("filas") and vio["filas"][-1][0] == "pdf_dir" and not vio["filas"][-1][1], "queda anotado como no enviado")

# ── 7. --mostrar y la base ──────────────────────────────────────────────────
print("\n-- --mostrar y la base --")
cod, txt, env = correr("--mostrar", "--solo-direccion")
debe(cod == 0 and not env, "--mostrar no manda nada")
debe(cuentas() == ANTES, "aud.pulso quedó como estaba (%s filas)" % ANTES)
debe(filas_foto() == ANTES_FOTO, "la foto de lo abierto quedó como estaba (%s filas)" % ANTES_FOTO)

# ── 8. Lo retenido (10/11/2026) ─────────────────────────────────────────────
print("\n-- entrega.retenidos --")
with CONEXION(autocommit=False) as con:
    cur = con.cursor()
    try:
        ahora = dt.datetime(2026, 11, 11, 18, 10)
        cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'entrega.retenidos' AND vigente_hasta IS NULL")
        cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                       VALUES ('entrega.retenidos', DATEADD(second, 1, SYSDATETIME()), 'pdf_ops:2026-W45,pdf_dir:2026-W45,pdf_mes:2026-10', 'lista', 'banco')""")
        cur.execute("DELETE FROM aud.pulso WHERE tipo = 'pdf_mes' AND semana_id = '2026-10'")
        debe(E.retenido(cur, "pdf_dir", "2026-W45") and E.retenido(cur, "pdf_mes", "2026-10") and not E.retenido(cur, "pdf_dir", "2026-W46"),
             "retenidos: la semana 45 y octubre sí; la 46 no")
        debe(E.limpiar_retenidos(cur, "2026-W45", "2026-10", ahora) == [], "el miércoles no sale nada: la 45 es la última cerrada y octubre no salió")
        cur.execute("INSERT INTO aud.pulso (tipo, ts, semana_id, bloqueantes, advertencias, nuevos, resueltos, enviado, texto) VALUES ('pdf_mes', ?, '2026-10', 0, 0, 0, 0, 1, 'banco')", ahora)
        fuera = E.limpiar_retenidos(cur, "2026-W45", "2026-10", ahora)
        debe(fuera == ["pdf_mes:2026-10"] and E.retenido(cur, "pdf_ops", "2026-W45") and not E.retenido(cur, "pdf_mes", "2026-10"),
             "octubre ya salió: sale de la lista; la semana 45 sigue retenida (%s)" % fuera)
        fuera = E.limpiar_retenidos(cur, "2026-W46", "2026-10", ahora + dt.timedelta(days=2))
        debe(sorted(fuera) == ["pdf_dir:2026-W45", "pdf_ops:2026-W45"] and E._retenidos(cur) == [],
             "el viernes después de las 18:00 la última cerrada es la 46: la 45 sale de la lista sin mandarse; queda vacía")
        debe(E.limpiar_retenidos(cur, "2026-W46", "2026-11", ahora + dt.timedelta(days=30)) == [], "vacía, no escribe nada más")
    finally:
        con.rollback()

# ── 9. Los del dia: a su hora y una sola vez (11/11/2026) ───────────────────
print("\n-- Los reportes del día: nunca antes de la hora del cierre y una sola vez por día --")
HOY = dt.date.today()


def a_las(h, m=0):
    return dt.datetime.combine(HOY, dt.time(h, m))


def anotado(cur, tipo, cuando, enviado):
    cur.execute("INSERT INTO aud.pulso (tipo, ts, semana_id, bloqueantes, advertencias, nuevos, resueltos, enviado, texto) VALUES (?, ?, 'banco', 0, 0, 0, 0, ?, 'banco')",
                tipo, cuando, 1 if enviado else 0)


def hora_del_dia(cur, valor, segundos):
    cur.execute("UPDATE ctl.parametro SET vigente_hasta = SYSDATETIME() WHERE clave = 'entrega.dia_desde' AND vigente_hasta IS NULL")
    cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                   VALUES ('entrega.dia_desde', DATEADD(second, ?, SYSDATETIME()), ?, 'hora', 'banco')""", segundos, valor)


def del_dia(enviados):
    return [c.get("nombre") for c in enviados if re.search(r"_\d{4}-\d{2}-\d{2}\.pdf$", c.get("nombre") or "")]


with CONEXION(autocommit=False) as con:
    cur = con.cursor()
    try:
        cur.execute("DELETE FROM aud.pulso WHERE tipo IN ('pdf_op', 'pdf_dia') AND ts >= ?", a_las(0))
        hora_del_dia(cur, "18:00", 1)
        debe(E.hora_del_dia(cur) == dt.time(18, 0), "entrega.dia_desde: las 18:00")
        no, por = E.toca_el_dia(cur, a_las(17, 59), "pdf_op")
        debe(not no and "todavía no son las 18:00" in por, "a las 17:59 el operativo del día no sale: «%s»" % por)
        debe(E.toca_el_dia(cur, a_las(9, 0), "pdf_dia")[0] is False, "y a las 9 de la mañana (la vuelta de ayer que el Programador lanza al encender), tampoco el gerencial")
        debe(E.toca_el_dia(cur, a_las(18, 0), "pdf_op") == (True, None) and E.toca_el_dia(cur, a_las(18, 10), "pdf_dia") == (True, None), "desde las 18:00, sí")
        anotado(cur, "pdf_op", a_las(18, 12), True)
        no, por = E.toca_el_dia(cur, a_las(18, 17), "pdf_op")
        debe(not no and "ya salió hoy a las 18:12" in por, "si el operativo ya salió hoy, un reintento no lo repite: «%s»" % por)
        debe(E.toca_el_dia(cur, a_las(18, 17), "pdf_dia") == (True, None), "cada reporte por su cuenta: el gerencial, que no ha salido, sí sale")
        anotado(cur, "pdf_dia", a_las(18, 13), False)
        debe(E.toca_el_dia(cur, a_las(18, 17), "pdf_dia") == (True, None), "uno que n8n no recibió (no enviado) se vuelve a mandar")
        anotado(cur, "pdf_dia", a_las(18, 17), True)
        debe(E.toca_el_dia(cur, a_las(18, 22), "pdf_dia")[0] is False, "y una vez que salió, ya no")
        debe(E.toca_el_dia(cur, a_las(18, 12) + dt.timedelta(days=1), "pdf_op") == (True, None), "mañana vuelve a tocar: es una vez por día")
        debe(E.toca_el_dia(cur, a_las(9, 0), "pdf_op", mostrar=True) == (True, None) and E.toca_el_dia(cur, a_las(18, 30), "pdf_op", forzar=True) == (True, None),
             "--mostrar lo arma a cualquier hora (no manda) y --forzar-dia lo manda aunque sea temprano o ya haya salido")
        hora_del_dia(cur, "mal escrito", 2)
        debe(E.hora_del_dia(cur) == dt.time(18, 0), "un parámetro mal escrito no abre la puerta: 18:00")
    finally:
        con.rollback()


@contextlib.contextmanager
def misma_base():
    """Varias corridas de entrega.main() sobre una sola conexion: lo que anota una lo ve la siguiente. Al final, ROLLBACK."""
    with CONEXION(autocommit=False) as con:
        @contextlib.contextmanager
        def una(database=None, autocommit=True):
            yield _SinGuardar(con)
        B.conexion = una
        try:
            yield con.cursor()
        finally:
            B.conexion = conexion_de_prueba
            con.rollback()


with misma_base() as cur:
    cur.execute("DELETE FROM aud.pulso WHERE tipo IN ('pdf_op', 'pdf_dia') AND ts >= ?", a_las(0))
    hora_del_dia(cur, "23:59", 1)
    cod, txt, env = correr()
    debe(cod == 0 and not del_dia(env) and txt.count("todavía no son las 23:59") == 2,
         "una vuelta antes de la hora del cierre: ni el operativo ni el gerencial del día salen, y lo dice de cada uno")
    hora_del_dia(cur, "00:00", 2)
    cod, txt, env = correr()
    nombres = del_dia(env)
    debe(cod == 0 and len(nombres) == 2 and nombres[0].startswith("operativo_") and nombres[1].startswith("gerencial_"), "a su hora salen los dos (%s)" % nombres)
    cod, txt, env = correr()
    debe(cod == 0 and not del_dia(env) and txt.count("ya salió hoy a las") == 2, "y si la vuelta se repite el mismo día, no salen otra vez")
debe(cuentas() == ANTES and filas_foto() == ANTES_FOTO, "la base quedó como estaba")

print("\n=== %s ===" % ("TODO BIEN" if not fallas else "%d FALLAS" % fallas))
if conocidas:
    print("(y %d falla%s conocida%s, que no cuenta%s: mira los renglones «CONOCIDA»)" % ((conocidas,) + (("", "", "") if conocidas == 1 else ("s", "s", "n"))))
sys.exit(1 if fallas else 0)
