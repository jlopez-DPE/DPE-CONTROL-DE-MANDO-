# -*- coding: utf-8 -*-
"""
banco_envio.py - Pruebas de la SALIDA de los mensajes: lo que pulso.main() hace
despues de armar el texto. Ahi un error solo se ve a la hora de mandar: el
05/10 a las 11:30 un pulso no salio por una fecha en el cuerpo, y ningun banco
lo habia visto porque todos probaban el texto y no el envio.

Corre pulso.main() de verdad, contra la base, con tres cambios:

  - n8n es de mentira. Nada sale a Telegram: cada cuerpo pasa por el mismo
    json.dumps de notificar.enviar y se guarda para mirarlo. Ademas la
    direccion del webhook se cambia por una que no existe.
  - la conexion no guarda. Lo que main() escribe (aud.pulso, aud.notificacion)
    se mira dentro de la transaccion y se deshace al salir.
  - el reloj se puede fijar, para caer en la media hora del cierre semanal.

  1. Un pulso cualquiera: un envio, con su paquete.
  2. Con casos que cumplieron 48 y 72 horas: una alerta por nivel, a su
     audiencia; quedan anotados y no se repiten; el que sube a 72 se avisa otra vez.
  3. En la media hora de ejecutivo.horas (12:00): sale ademas el cierre
     semanal, una sola vez.
  4. La vuelta de las 18:10 (--dia): el cierre semanal con su paquete, y lo
     pendiente queda anotado como avisado.
  5. Si n8n no recibe: nada se marca, nada se escala, y el codigo de salida lo dice.
  6. La base queda como estaba.

Entre vuelta y vuelta: si logs/ciclo.lock existe, no corre (escribe en las
mismas tablas que el pulso, aunque lo deshaga).

    python banco_envio.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B          # noqa: E402
import notificar as N     # noqa: E402
import pulso as P         # noqa: E402

sys.stdout.reconfigure(errors="replace")
fallas = 0


def debe(cond, msg):
    global fallas
    if not cond:
        fallas += 1
        print("  FALLO: " + msg)
    else:
        print("  ok  " + msg)


if (AQUI / "logs" / "ciclo.lock").exists():
    print("hay una vuelta corriendo (logs/ciclo.lock): este banco se corre entre vuelta y vuelta")
    sys.exit(3)

# Por si algo de lo de abajo no quedara puesto: desde este proceso no hay a donde mandar.
os.environ["N8N_CIERRE_WEBHOOK"] = "http://banco-envio.invalid/no-existe"
os.environ["N8N_CIERRE_TOKEN"] = "banco"

# ── n8n de mentira ──────────────────────────────────────────────────────────
ENVIADOS = []
RESPUESTA = [(True, "http 200")]


def enviar_de_mentira(url, token, cuerpo, espera=40):
    json.dumps(cuerpo, ensure_ascii=False, default=str).encode("utf-8")      # lo mismo que hace notificar.enviar
    ENVIADOS.append(cuerpo)
    return RESPUESTA[0]


N.enviar = enviar_de_mentira

# ── Los interruptores ───────────────────────────────────────────────────────
# Las partes 1 a 5 prueban el camino con mensajes, este o no apagado en la base;
# la parte «pulso apagado» prueba el silencio.
PARAMETRO = N.R.parametro
FORZAR = {"pulso.enviar": "1", "escalamiento.avisar_desde_nivel": "2", "cierre.mensaje": "1"}
N.R.parametro = lambda cur, clave, defecto: FORZAR[clave] if clave in FORZAR else PARAMETRO(cur, clave, defecto)

# ── La conexion que no guarda ───────────────────────────────────────────────
CONEXION = B.conexion
DENTRO = []          # funciones (cur) que miran la base antes de que todo se deshaga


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


# ── El reloj ────────────────────────────────────────────────────────────────
class _Reloj:
    """Lo que pulso.py usa de datetime.datetime, con un `now` que se puede fijar."""
    fijo = None
    combine = staticmethod(dt.datetime.combine)
    fromisoformat = staticmethod(dt.datetime.fromisoformat)

    @staticmethod
    def now():
        return _Reloj.fijo or dt.datetime.now()


class _Fechas:
    datetime, date, time, timedelta = _Reloj, dt.date, dt.time, dt.timedelta


P.dt = _Fechas


def correr(*args, mirar=()):
    """pulso.main() con esos argumentos. Devuelve (codigo, lo que imprimio, lo que mando)."""
    del ENVIADOS[:]
    DENTRO[:] = list(mirar)
    salida = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="replace")
    argv, fuera = sys.argv, sys.stdout
    sys.argv, sys.stdout = ["pulso.py"] + list(args), salida
    try:
        codigo = P.main()
    finally:
        sys.argv, sys.stdout = argv, fuera
    salida.flush()
    return codigo, salida.buffer.getvalue().decode("utf-8"), list(ENVIADOS)


def cuentas():
    with CONEXION() as con:
        cur = con.cursor()
        return tuple(cur.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in ("aud.pulso", "aud.notificacion", "aud.hallazgo_evento"))


def telegram_ok(html):
    """Dentro del limite de Telegram y con las etiquetas cerradas."""
    return 0 < len(html) <= 4096 and all(html.count("<%s>" % e) == html.count("</%s>" % e) for e in ("b", "i", "code"))


def ranura(t):
    return t.replace(minute=t.minute // 30 * 30, second=0, microsecond=0).strftime("%H:%M")


ANTES = cuentas()
ABIERTOS = P.hallazgos_abiertos
with CONEXION() as _con:
    CORTES = [x.strip() for x in str(N.R.parametro(_con.cursor(), "ejecutivo.horas", "12:00")).split(",") if x.strip()]
# Las partes 1, 2 y 5 corren a una hora que no sea la del cierre semanal: asi el banco da lo mismo a cualquier hora.
FUERA = dt.datetime.now().replace(microsecond=0)
while ranura(FUERA) in CORTES:
    FUERA += dt.timedelta(minutes=30)
_Reloj.fijo = FUERA

# ── 1. Un pulso cualquiera ──────────────────────────────────────────────────
print("\n-- Un pulso --")
vio = {}


def mira_pulso(cur):
    f = cur.execute("SELECT TOP 1 tipo, enviado, casos_b, casos_a, rd_perdida FROM aud.pulso ORDER BY pulso_id DESC").fetchone()
    vio["fila"] = tuple(f)


# Sin niveles: asi no depende de si hoy hay algo por escalar.
P.hallazgos_abiertos = lambda cur, semana: [dict(h, nivel=min(h["nivel"], 1)) for h in ABIERTOS(cur, semana)]
cod, txt, env = correr(mirar=[mira_pulso])
debe(cod == 0 and len(env) == 1, "sale un solo mensaje y el codigo es 0")
c = env[0] if env else {}
debe(c.get("tipo") == "pulso" and c.get("audiencia") == "operacion", "es el pulso y va a la audiencia «operacion»")
debe(isinstance(c.get("secciones"), dict) and len(c["secciones"]) >= 40 and "todos/resumen" in c["secciones"] and "todos/top" in c["secciones"],
     "lleva el paquete de secciones (%d paginas)" % len(c.get("secciones") or {}))
debe(c.get("telegram") == c["secciones"]["todos/resumen"] and telegram_ok(c["telegram"]), "el mensaje es la pagina de inicio, y Telegram lo acepta")
debe(all(telegram_ok(v) for v in c["secciones"].values()), "todas las paginas del paquete caben en Telegram y cierran sus etiquetas")
debe([f["clave"] for f in c.get("filtros", [])][:1] == ["todos"] and len(c["filtros"]) >= 2, "lleva los filtros de almacen")
debe(vio.get("fila", ("",))[0] == "pulso" and vio["fila"][1] and vio["fila"][2] is not None and vio["fila"][4] is not None,
     "queda en aud.pulso como enviado, con sus casos y su dinero")
debe("enviado a n8n (http 200" in txt, "y lo dice")

# ── 2. El escalamiento ──────────────────────────────────────────────────────
print("\n-- Casos que cumplieron 48 y 72 horas --")
with CONEXION() as con:
    reales = ABIERTOS(con.cursor(), N.semana_actual(con.cursor())["id"])
    # Los que ya se escalaron de verdad (el 06/10 a las 9:31 salio la primera alerta) no se vuelven a avisar: no sirven para probar.
    ya_avisados = {r[0] for r in con.cursor().execute("SELECT hallazgo_id FROM aud.notificacion WHERE motivo LIKE 'escala%'").fetchall()}
criticos = sorted((k for k in P.lista_casos(reales) if k["sev"] == "B" and not k["espera"] and not any(h["hallazgo_id"] in ya_avisados for h in k["hs"])),
                  key=lambda k: k["hs"][0]["codigo"])
if len(criticos) < 3:
    print("  (hoy hay menos de tres casos criticos que cuentan: esta parte no se puede probar con datos reales)")
else:
    a72, a48 = criticos[0], criticos[1:3]
    nivel_de = {h["hallazgo_id"]: 3 for h in a72["hs"]}
    nivel_de.update({h["hallazgo_id"]: 2 for k in a48 for h in k["hs"]})
    con_niveles = lambda cur, semana: [dict(h, nivel=nivel_de.get(h["hallazgo_id"], min(h["nivel"], 1))) for h in ABIERTOS(cur, semana)]   # noqa: E731
    P.hallazgos_abiertos = con_niveles
    vio.clear()

    def mira_escalados(cur):
        vio["avisos"] = {(r[0], P._s(r[1])): P._s(r[2]) for r in cur.execute(
            "SELECT hallazgo_id, motivo, destinatario FROM aud.notificacion WHERE motivo LIKE 'escala%'").fetchall()}
        semana = N.semana_actual(cur)["id"]
        vio["otra_vez"] = P.por_escalar(cur, con_niveles(cur, semana), 2)
        subio = [dict(h, nivel=3 if h["hallazgo_id"] in nivel_de else 0) for h in ABIERTOS(cur, semana)]
        vio["al_subir"] = P.por_escalar(cur, subio, 2)

    cod, txt, env = correr(mirar=[mira_escalados])
    debe(cod == 0 and [e.get("tipo") for e in env] == ["pulso", "escalamiento", "escalamiento"], "el pulso y, despues, una alerta por nivel")
    e48, e72 = (env + [{}, {}, {}])[1:3]
    debe((e48.get("nivel"), e48.get("audiencia")) == (2, "supervision") and (e72.get("nivel"), e72.get("audiencia")) == (3, "gerencia"),
         "la de 48 horas va a «supervision» y la de 72 a «gerencia»")
    debe(e48.get("telegram", "").startswith("🚨 <b>ESCALAMIENTO · más de 48 horas hábiles</b>\n2 casos críticos siguen abiertos y dejan la semana sin cerrar."),
         "la de 48 dice cuantos casos son")
    debe(e72.get("telegram", "").startswith("🚨 <b>ESCALAMIENTO · más de 72 horas hábiles</b>\n1 caso crítico sigue abierto y deja la semana sin cerrar."),
         "la de 72, en singular")
    debe(telegram_ok(e48.get("telegram", "")) and telegram_ok(e72.get("telegram", "")) and "secciones" not in e48,
         "las dos caben en Telegram; no llevan paquete (n8n conserva el del pulso)")
    debe(a72["hs"][0]["codigo"] in e72.get("texto", "") or P._doc(a72["hs"][0]) in e72.get("texto", ""), "la alerta nombra el caso")
    av = vio.get("avisos", {})
    debe(all((h["hallazgo_id"], "escala%d" % n) in av for h in a72["hs"] for n in (1, 2, 3)), "el de 72 queda anotado en los tres niveles")
    debe(all((h["hallazgo_id"], "escala2") in av and (h["hallazgo_id"], "escala3") not in av for k in a48 for h in k["hs"]),
         "los de 48 quedan anotados hasta el nivel 2, no en el 3")
    debe(all(av[(h["hallazgo_id"], "escala3")] == "gerencia" for h in a72["hs"]) and all(av[(h["hallazgo_id"], "escala2")] == "supervision" for k in a48 for h in k["hs"]),
         "con la audiencia a la que se mando")
    debe(vio.get("otra_vez") == {}, "en la vuelta siguiente no se repite ninguna")
    sube = vio.get("al_subir") or {}
    debe(sorted(sube) == [3] and len(sube[3]) == 2, "cuando los de 48 llegan a 72 se avisan otra vez, y el que ya estaba en 72 no")
    debe("escalamiento nivel 2 (supervision): 2 casos · enviado" in txt and "escalamiento nivel 3 (gerencia): 1 caso · enviado" in txt, "y la salida lo dice")

    # ── 5. n8n no recibe ────────────────────────────────────────────────────
    print("\n-- Si n8n no recibe --")
    vio.clear()

    def mira_caido(cur):
        vio["avisos"] = cur.execute("SELECT COUNT(*) FROM aud.notificacion").fetchone()[0]
        vio["fila"] = tuple(cur.execute("SELECT TOP 1 tipo, enviado FROM aud.pulso ORDER BY pulso_id DESC").fetchone())

    RESPUESTA[0] = (False, "http 500")
    cod, txt, env = correr(mirar=[mira_caido])
    RESPUESTA[0] = (True, "http 200")
    debe(cod == 1 and len(env) == 1, "el codigo de salida es 1 y no se intenta ninguna alerta")
    debe(vio.get("fila") == ("pulso", False), "el pulso queda anotado como NO enviado: el siguiente no compara contra el")
    debe(vio.get("avisos") == ANTES[1], "ningun caso queda marcado como avisado: se reintenta en la vuelta siguiente")
    debe("n8n no lo recibió (http 500)" in txt, "y lo dice")

# ── 3. La media hora del cierre semanal ─────────────────────────────────────
print("\n-- El corte de las %s --" % CORTES[0])
P.hallazgos_abiertos = lambda cur, semana: [dict(h, nivel=min(h["nivel"], 1)) for h in ABIERTOS(cur, semana)]
manana = dt.date.today() + dt.timedelta(days=1)
while manana.weekday() >= 5:
    manana += dt.timedelta(days=1)
# Un minuto y medio despues de la hora del corte, como llega la vuelta de verdad (carga y reglas van antes).
CORTE = dt.datetime.combine(manana, dt.datetime.strptime(CORTES[0], "%H:%M").time()) + dt.timedelta(seconds=90)
HM = CORTE.strftime("%H:%M")
_Reloj.fijo = CORTE
vio.clear()


def mira_corte(cur):
    vio["dia"] = [tuple(r) for r in cur.execute("SELECT tipo, enviado, ts FROM aud.pulso WHERE ts = ? ORDER BY pulso_id", CORTE).fetchall()]
    vio["otra_vez"] = P.toca_ejecutivo(cur, CORTE + dt.timedelta(minutes=20))


cod, txt, env = correr(mirar=[mira_corte])
debe(cod == 0 and [e.get("tipo") for e in env] == ["pulso", "ejecutivo"], "a las %s sale el pulso y, ademas, el cierre semanal" % HM)
ej = (env + [{}, {}])[1]
debe(ej.get("audiencia") == "gerencia" and "secciones" not in ej, "va a «gerencia», sin paquete: los botones usan el del pulso que acaba de salir")
debe(ej.get("telegram", "").startswith("📊 <b>CIERRE SEMANAL</b> · semana W") and "Corte de las %s" % HM in ej.get("telegram", "") and "Pérdida abierta" in ej.get("telegram", ""),
     "dice que es el corte de las %s y trae la perdida" % HM)
debe("📦 Compras:" not in ej.get("telegram", "") and "🧾 Facturas" not in ej.get("telegram", ""), "no trae el volumen del dia")
debe(telegram_ok(ej.get("telegram", "")), "cabe en Telegram")
debe([(P._s(t), bool(e)) for t, e, _ in vio.get("dia", [])] == [("pulso", True), ("dia", True)], "quedan anotados los dos: el pulso y el corte")
debe(vio.get("otra_vez") is False, "veinte minutos despues, en la misma media hora, no vuelve a salir")
debe("cierre semanal del corte de las %s: enviado" % HM in txt, "y la salida lo dice")
_Reloj.fijo = CORTE - dt.timedelta(minutes=30)
if ranura(_Reloj.fijo) not in CORTES:
    cod, txt, env = correr()
    debe([e.get("tipo") for e in env] == ["pulso"], "media hora antes solo sale el pulso")
_Reloj.fijo = None

# ── 4. La vuelta de las 18:10 ───────────────────────────────────────────────
print("\n-- El cierre de las 18:10 (--dia) --")
with CONEXION() as con:
    por_avisar = len(N.pendientes(con.cursor()))
vio.clear()


def mira_dia(cur):
    vio["fila"] = tuple(cur.execute("SELECT TOP 1 tipo, enviado, casos_b, rd_perdida FROM aud.pulso ORDER BY pulso_id DESC").fetchone())
    vio["pendientes"] = len(N.pendientes(cur))
    vio["nace"] = cur.execute("SELECT COUNT(*) FROM aud.notificacion WHERE motivo = 'nace'").fetchone()[0]


nace_antes = None
with CONEXION() as con:
    nace_antes = con.cursor().execute("SELECT COUNT(*) FROM aud.notificacion WHERE motivo = 'nace'").fetchone()[0]
cod, txt, env = correr("--dia", mirar=[mira_dia])
debe(cod == 0 and [e.get("tipo") for e in env] == ["ejecutivo"], "sale un mensaje: el cierre semanal")
d = env[0] if env else {}
debe(d.get("audiencia") == "gerencia" and isinstance(d.get("secciones"), dict) and "todos/semana" in d["secciones"], "va a «gerencia» y lleva su paquete")
debe(d.get("telegram", "").startswith("📊 <b>CIERRE SEMANAL</b> · semana W") and telegram_ok(d.get("telegram", "")), "con su encabezado, y cabe en Telegram")
debe(vio.get("fila", ("", 0))[:2] == ("dia", True) and vio["fila"][2] is not None, "queda en aud.pulso como «dia», enviado")
debe(vio.get("pendientes") == 0 and vio.get("nace") == nace_antes + por_avisar, "los %d hallazgos que no se habian avisado quedan anotados, una vez" % por_avisar)

# ── El pulso apagado ────────────────────────────────────────────────────────
print("\n-- El pulso apagado (pulso.enviar = 0, escalamiento.avisar_desde_nivel = 0) --")
FORZAR.update({"pulso.enviar": "0", "escalamiento.avisar_desde_nivel": "0"})
if len(criticos) >= 3:
    P.hallazgos_abiertos = con_niveles      # hay casos de 48 y 72 horas: aun asi no sale ninguna alerta
_Reloj.fijo = CORTE                         # y es la media hora del cierre del mediodia: tampoco sale
vio.clear()


def mira_silencio(cur):
    vio["fila"] = tuple(cur.execute("SELECT TOP 1 tipo, enviado FROM aud.pulso ORDER BY pulso_id DESC").fetchone())
    vio["avisos"] = cur.execute("SELECT COUNT(*) FROM aud.notificacion").fetchone()[0]


cod, txt, env = correr(mirar=[mira_silencio])
debe(cod == 0 and [e.get("tipo") for e in env] == ["paquete"], "sale un solo envio, el paquete: ni pulso, ni cierre del mediodia, ni escalamiento")
p0 = env[0] if env else {}
debe(not {"telegram", "texto", "audiencia"} & set(p0), "no lleva mensaje ni audiencia: n8n no tiene nada que mandar")
debe(isinstance(p0.get("secciones"), dict) and "todos/resumen" in p0["secciones"] and p0.get("filtros"), "lleva el paquete y sus filtros: el bot contesta al dia a quien le escriba")
debe(vio.get("fila") == ("paquete", True), "la vuelta queda en aud.pulso como «paquete»")
debe(vio.get("avisos") == ANTES[1], "no se anota ningun aviso")
debe("pulso apagado: solo el paquete" in txt, "y la salida lo dice")
FORZAR.update({"pulso.enviar": "1", "escalamiento.avisar_desde_nivel": "2"})
_Reloj.fijo = None

print("\n-- El cierre de las 18:10 en PDF (cierre.mensaje = 0) --")
FORZAR.update({"cierre.mensaje": "0", "escalamiento.avisar_desde_nivel": "0"})
vio.clear()
cod, txt, env = correr("--dia", mirar=[mira_silencio])
debe(cod == 0 and [e.get("tipo") for e in env] == ["paquete"], "con cierre.mensaje = 0 el texto del cierre no sale: solo el paquete (el dia sale en PDF)")
debe(vio.get("fila") == ("paquete", True) and vio.get("avisos") == ANTES[1], "queda como «paquete» y no se anota ningun aviso")
FORZAR.update({"cierre.mensaje": "1", "escalamiento.avisar_desde_nivel": "2"})

# ── 6. La base, como estaba ─────────────────────────────────────────────────
print("\n-- La base --")
debe(cuentas() == ANTES, "nada de lo anterior quedo guardado: aud.pulso, aud.notificacion y los eventos tienen las mismas filas")
debe(N.enviar is enviar_de_mentira and os.environ["N8N_CIERRE_WEBHOOK"].endswith(".invalid/no-existe"),
     "y desde este proceso no habia a donde mandar: n8n era de mentira y la direccion no existe")

print("\n=== ENVIO: %s ===" % ("%d FALLOS" % fallas if fallas else "todo pasa"))
sys.exit(1 if fallas else 0)
