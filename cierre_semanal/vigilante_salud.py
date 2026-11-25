# -*- coding: utf-8 -*-
"""
vigilante_salud.py - El latido (etapa 6, F5; plan, seccion 6).

n8n vive en un servidor en la web y no puede entrar a esta PC; por eso es la PC la que empuja. Cada 5 minutos (tarea
«Cierre semanal - latido», sin sesion iniciada) este programa:

  1. le pregunta al servicio de recepcion como esta (GET /api/v1/salud, en esta PC, con su clave). Mientras la recepcion
     este en pausa en el cierre (recepcion.reglas_activas distinto de 1) no le pregunta ni la reporta como falla: el latido
     sale con ok y sin alertas, y sigue llevando las horas del cierre (decision de la direccion, 25/11/2026);
  2. lee cuando termino la ultima vuelta completa del cierre y la ultima corta (logs/vueltas.json, que escribe ciclo.py);
  3. le manda a n8n el latido:

        {ok, alertas[], hora,
         cierre: {completa, corta, completa_codigo},     las horas del cierre (corta: null si nunca corrio)
         destinos: [chat, ...],                          a quien avisa n8n: el Admin y la lista de fallas de destinatarios.json
         habil, proximo_habil}                           para que n8n no vigile el silencio en fines de semana ni feriados

n8n (salud_recepcion.json) avisa si llega una alerta, si el cierre dejo de correr, o si los latidos se cortan en horario
(«el servicio no responde o la PC esta apagada»). El juicio esta alla; aqui solo se arma y se manda.

LO QUE NO LLEVA

    Ni claves, ni tokens, ni direcciones, ni el detalle de un error (un mensaje de la base puede traer el nombre del
    servidor): de cada alerta va solo lo que queda de juez_salud.limpiar(). De /salud no viaja nada mas que ok y alertas.
    El token de n8n va en la cabecera, no en el latido.

    python vigilante_salud.py             un latido: lo arma y lo manda a n8n (N8N_SALUD_WEBHOOK y N8N_SALUD_TOKEN del .env)
    python vigilante_salud.py --mostrar   lo arma y lo imprime; no manda nada
    python vigilante_salud.py --sin-n8n   el modo local: el mismo juicio aqui (juez_salud.py) y los mensajes por el bot de
                                          auditoria a la lista de fallas. Para verlo funcionar sin el flujo de salud. El
                                          silencio no se puede ver desde aqui: una PC apagada no se vigila a si misma.

LO QUE DEJA

    logs/latido_AAAA-MM-DD.log    un renglon por latido: que mando y que contesto n8n (sin claves)
    logs/juez_salud.json          solo en modo local: lo que el juicio recuerda entre un latido y otro
"""
import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B                # noqa: E402,F401  (carga el .env de la raiz)
import ciclo as C               # noqa: E402
import destinatarios as D       # noqa: E402
import juez_salud as J          # noqa: E402
import notificar as N           # noqa: E402
import salud as S               # noqa: E402

LOGS = Path(os.getenv("VIGILANTE_SALUD_DIR") or (AQUI / "logs"))      # la variable es para el banco: su renglon no va al log de verdad
ESTADO = LOGS / "juez_salud.json"
CLAVES = ("ok", "alertas", "hora", "cierre", "destinos", "habil", "proximo_habil")
ESPERA_N8N = 20


def consultar(pedir=None):
    """Lo que contesta /api/v1/salud, o None si el servicio no responde."""
    try:
        r = (pedir or S.pedir_salud)()
        return r if isinstance(r, dict) else None
    except Exception:       # noqa: BLE001  (apagado, sin clave, respuesta que no es JSON)
        return None


def _hora_local(naive):
    """«2026-11-10 16:01:41» (hora de esta PC, como la escribe ciclo.py) a ISO con su zona."""
    try:
        t = dt.datetime.fromisoformat(str(naive))
    except ValueError:
        return None
    return t.astimezone().isoformat(timespec="seconds")


def horas_del_cierre(ruta=None):
    """
    {completa, corta, completa_codigo} de logs/vueltas.json. La vuelta completa hace todo lo que hace la corta: si termino
    despues, cuenta tambien como la ultima corta. Si la corta nunca corrio (su tarea no esta programada), corta va en None y
    n8n no la vigila. Sin archivo (el cierre nunca corrio con este ciclo.py), todo en None.
    """
    try:
        v = json.loads(Path(ruta or C.VUELTAS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        v = {}
    completa, corta = (v.get("completa") or {}), (v.get("corta") or {})
    fin_completa, fin_corta = completa.get("fin"), corta.get("fin")
    if fin_corta and fin_completa and str(fin_completa) > str(fin_corta):
        fin_corta = fin_completa
    codigo = completa.get("codigo")
    return {"completa": _hora_local(fin_completa) if fin_completa else None, "corta": _hora_local(fin_corta) if fin_corta else None,
            "completa_codigo": codigo if isinstance(codigo, int) and not isinstance(codigo, bool) else None}


def calendario(hoy, feriados=None):
    """(¿hoy es habil?, el proximo dia habil): de lunes a viernes, sin los feriados de recepcion (almacenes.json; solo se lee)."""
    if feriados is None:
        try:
            feriados = S.feriados_de_recepcion()
        except Exception:       # noqa: BLE001  (sin el archivo: de lunes a viernes)
            feriados = []
    feriados = set(feriados)

    def habil(d):
        return d.weekday() < 5 and d not in feriados
    d = hoy + dt.timedelta(days=1)
    while not habil(d):
        d += dt.timedelta(days=1)
    return habil(hoy), d.isoformat()


def destinos(lista=None, solo_fallas=False):
    """Los chats a quienes n8n avisa: el Admin y la lista de fallas de destinatarios.json (en modo local, solo la de fallas)."""
    lista = lista if lista is not None else D.leer()
    chats = [] if solo_fallas else [p["telegram"] for p in D.para(lista, "admin_auditor")]
    out = []
    for c in chats + list(lista.get("fallas") or []):
        c = str(c).strip()
        if D.CHAT.match(c) and c not in out:
            out.append(c)
    return out


def recepcion_en_pausa(leer=None):
    """
    True si la recepcion del servicio esta en pausa en el cierre (recepcion.reglas_activas distinto de 1: salud.pausada).
    Decision de la direccion del 25/11/2026: mientras este en pausa, el latido no la reporta como falla. Si la base del
    cierre no contesta no se sabe: False, y el latido le pregunta al servicio como siempre. `leer` es para el banco.
    """
    try:
        if leer is not None:
            return bool(leer())
        with B.conexion() as con:
            return bool(S.pausada(con.cursor()))
    except Exception:       # noqa: BLE001  (la base apagada, sin permiso...)
        return False


def armar(ahora=None, respuesta=False, vueltas=None, lista=None, feriados=None, solo_fallas=False, pausa=None):
    """
    El latido. respuesta: lo que contesto /salud (None si no respondio; False = preguntarle ahora). pausa: si la recepcion
    esta en pausa en el cierre (None = mirarlo ahora, y solo cuando tambien toca preguntarle al servicio). En pausa no se
    le pregunta y no se reporta: que un servicio detenido a proposito no responda no es una falla.
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    if pausa is None:
        pausa = respuesta is False and recepcion_en_pausa()
    if pausa:
        respuesta = {"ok": True, "alertas": []}
    elif respuesta is False:
        respuesta = consultar()
    if respuesta is None:
        ok, alertas = False, [J.NO_RESPONDE]
    else:
        crudas = respuesta.get("alertas") if isinstance(respuesta.get("alertas"), list) else []
        alertas = [a for a in (J.limpiar(x) for x in crudas[:J.TOPE_ALERTAS]) if a]
        ok = respuesta.get("ok") is True and not alertas
    habil, proximo = calendario(ahora.date(), feriados)
    return {"ok": ok, "alertas": alertas, "hora": ahora.astimezone().isoformat(timespec="seconds"), "cierre": horas_del_cierre(vueltas),
            "destinos": destinos(lista, solo_fallas), "habil": habil, "proximo_habil": proximo}


def enviar(latido, url=None, token=None):
    """(ok, lo que contesto n8n). El token va en la cabecera X-Cierre-Token, no en el cuerpo."""
    url = (url if url is not None else os.getenv("N8N_SALUD_WEBHOOK", "")).strip()
    token = (token if token is not None else os.getenv("N8N_SALUD_TOKEN", "")).strip()
    if not url:
        return False, "sin N8N_SALUD_WEBHOOK en .env"
    return N.enviar(url, token, latido, espera=ESPERA_N8N)


# ── El modo local ───────────────────────────────────────────────────────────
def _leer_estado(ruta):
    try:
        e = json.loads(Path(ruta).read_text(encoding="utf-8"))
        return e if isinstance(e, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar_estado(ruta, estado):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(str(tmp), str(ruta))


def local(latido, ahora=None, enviador=None, estado=None, parametros=None):
    """
    El juicio aqui, sin el flujo de salud de n8n: lo que haria el nodo «Juzgar» con este latido, y los mensajes por el bot
    de auditoria (bot_auditoria.Enviador: su flujo manda, edita y devuelve el ID). Devuelve (acciones, resultados). `estado` es
    la ruta del archivo que guarda lo que el juicio recuerda (o un dict, para las pruebas).
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    if enviador is None:
        import bot_auditoria as BA      # solo el modo local lo necesita: el latido normal no carga el motor del bot
        enviador = BA.Enviador()
    P = parametros or J.POR_OMISION
    E = estado if isinstance(estado, dict) else _leer_estado(estado or ESTADO)
    ms = int(round(ahora.astimezone().timestamp() * 1000))
    acciones = J.juzgar(E, {"tipo": "latido", "ahora": ms, "latido": latido}, P)
    resultados = []
    for a in acciones:
        msg = {"texto": a["texto"], "botones": [], "suena": bool(a.get("suena"))}
        if a["metodo"] == "sendMessage":
            ok, mid, err = enviador.enviar(a["chat"], msg)
            resultados.append({"ok": bool(ok), "mensaje_id": mid or "", "error": err})
        else:
            ok, err = enviador.editar(a["chat"], a["mensaje_id"], msg)
            resultados.append({"ok": bool(ok), "mensaje_id": a["mensaje_id"], "error": err})
    J.anotar(E, acciones, resultados)
    if not isinstance(estado, dict):
        _guardar_estado(estado or ESTADO, E)
    return acciones, resultados


def renglon(latido, que):
    """Un renglon para el log: sin claves ni direcciones (el latido ya no las lleva)."""
    c = latido["cierre"]

    def h(x):
        return str(x)[11:16] if x else "nunca"
    return "ok=%s · alertas=%d%s · cierre: completa %s (código %s), corta %s · destinos=%d · %s" % (
        "sí" if latido["ok"] else "no", len(latido["alertas"]), (" (%s)" % "; ".join(latido["alertas"])[:200]) if latido["alertas"] else "",
        h(c["completa"]), "?" if c["completa_codigo"] is None else c["completa_codigo"], h(c["corta"]), len(latido["destinos"]), que)


def _al_log(texto, ahora):
    try:
        LOGS.mkdir(exist_ok=True)
        with open(LOGS / ("latido_%s.log" % ahora.date().isoformat()), "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (ahora.strftime("%H:%M:%S"), texto))
    except OSError:
        pass


def main():
    p = argparse.ArgumentParser(description="El latido: como esta el servicio de recepcion y si el cierre corre, hacia n8n")
    p.add_argument("--mostrar", action="store_true", help="arma el latido y lo imprime; no manda nada")
    p.add_argument("--sin-n8n", action="store_true", help="el modo local: juzga aqui y manda por el bot de auditoria a la lista de fallas")
    a = p.parse_args()
    if sys.stdout is None:      # pythonw.exe: no hay consola
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    if not a.mostrar:
        # 11/11/2026: sin la clave de recepcion el servicio «parece apagado», y sin el flujo el latido no sale: no arranca, lo
        # dice y lo deja en el registro del latido (la R00 lo lee de ahi).
        try:
            B.CFG.exigir("recepcion", "auditoria" if a.sin_n8n else "salud", programa="el latido")
        except B.CFG.FaltaConfiguracion as e:
            _al_log("%s: el latido no sale. Falta %s" % (B.CFG.MARCA, B.CFG.corto(e.faltan)), ahora)
            raise
    pausa = recepcion_en_pausa()
    latido = armar(ahora, solo_fallas=a.sin_n8n, pausa=pausa)
    if a.mostrar:
        print(json.dumps(latido, ensure_ascii=False, indent=1))
        if pausa:
            print("(la recepción del servicio está en pausa en el cierre: no se le pregunta y no se reporta como falla)")
        return 0
    if a.sin_n8n:
        acciones, resultados = local(latido, ahora)
        llegaron = sum(1 for r in resultados if r["ok"])
        que = "modo local: %d mensajes, %d llegaron%s" % (len(acciones), llegaron,
                                                          (" (%s)" % resultados[0]["error"]) if resultados and not resultados[0]["ok"] else "")
        for acc, res in zip(acciones, resultados):
            print("  %s → %s%s\n    %s" % ("manda" if acc["metodo"] == "sendMessage" else "edita", acc["chat"], "" if res["ok"] else " (no llegó: %s)" % res["error"],
                                            acc["texto"].replace("\n", "\n    ")))
        codigo = 0 if llegaron == len(acciones) else 1
    else:
        ok, que = enviar(latido)
        que = "n8n: " + que
        codigo = 0 if ok else 1
    linea = renglon(latido, que + (" · recepción en pausa: no se le pregunta" if pausa else ""))
    print(linea)
    _al_log(linea, ahora)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
