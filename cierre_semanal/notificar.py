# -*- coding: utf-8 -*-
"""
notificar.py - El aviso del cierre: que hay nuevo y como va la semana.

Se corre despues de reglas.py. Arma UN resumen por corrida (no un mensaje por
hallazgo: la semana 40 tenia 109) y lo entrega al n8n de la empresa, que lo
reparte por Telegram. n8n no entra a esta PC ni a la base: es esta
PC la que empuja, igual que el WMS empuja su instantanea.

    python notificar.py                  manda lo pendiente (o lo muestra, si no hay a donde)
    python notificar.py --mostrar        solo lo muestra; no manda ni marca nada
    python notificar.py --reenviar       vuelve a mandar el resumen aunque no haya nada nuevo

UN AVISO POR HALLAZGO, NUNCA POR REEJECUCION

    aud.notificacion tiene una fila por hallazgo y motivo. Un hallazgo entra al
    aviso la primera vez que se ve abierto y no vuelve a entrar; correr el
    cierre tres veces en un dia no manda tres veces lo mismo. Se marca SOLO si
    n8n contesto que lo recibio: un aviso que no salio se reintenta en la
    corrida siguiente.

LO HEREDADO NO AVISA

    Lo que existia el dia uno se cuenta en el encabezado y no se lista: tiene
    plazo propio y son miles.

A DONDE

    .env:  N8N_CIERRE_WEBHOOK   la direccion del webhook del flujo en n8n
           N8N_CIERRE_TOKEN     el secreto que ese flujo exige en la cabecera
    Sin la primera, no manda: muestra el mensaje y no marca nada.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cierre_semanal"))
import base as B     # noqa: E402
import reglas as R   # noqa: E402

TOPE_LISTA = 10          # criticos que van con su renglon; el resto se cuenta
# Lo que la base llama B (bloqueante) y A (advertencia) se MUESTRA como critico y
# observacion (05/10/2026: «bloqueante» se leia como que algo se detenia).
LARGO_DETALLE = 130
ESTADOS = {"No cerrada": "NO CERRADA", "Con excepciones": "CON EXCEPCIONES", "Limpio": "LIMPIA"}


def _n(x):
    return "{:,}".format(int(x or 0))


def _plural(n, uno, varios):
    return "%s %s" % (_n(n), uno if int(n) == 1 else varios)


def armar(semana, pendientes, tope=TOPE_LISTA):
    """
    El resumen, como texto (Telegram) y como HTML (hoy sin uso: el correo se dejo fuera). Funcion pura.

    semana      {id, inicio, fin, estado, bloqueantes, advertencias, heredados_b, heredados_a}
    pendientes  hallazgos nuevos sin avisar: {codigo, regla, nombre_regla, severidad, almacen,
                articulo, producto, documento, detalle, rd, vence}
    """
    por_regla = {}
    for h in pendientes:
        g = por_regla.setdefault(h["regla"], {"regla": h["regla"], "nombre": h["nombre_regla"], "B": 0, "A": 0})
        g[h["severidad"]] = g.get(h["severidad"], 0) + 1
    reglas = sorted(por_regla.values(), key=lambda g: (-g["B"], -g["A"], g["regla"]))
    bloq = sorted([h for h in pendientes if h["severidad"] == "B"],
                  key=lambda h: (-(abs(h["rd"]) if h.get("rd") else 0), str(h.get("vence") or "9999"), h["codigo"]))

    def renglon(h):
        que = " ".join(x for x in (h.get("articulo") or "", (h.get("producto") or "")[:38]) if x).strip()
        det = (h.get("detalle") or "").strip()
        if len(det) > LARGO_DETALLE:
            det = det[:LARGO_DETALLE - 1].rstrip() + "…"
        partes = [h["codigo"], h["regla"]]
        if h.get("almacen"):
            partes.append("alm %s" % h["almacen"])
        if que:
            partes.append(que)
        return " · ".join(partes) + ("\n   " + det if det else "")

    cab = "CIERRE SEMANAL · semana %s (%s al %s)" % (semana["id"], semana["inicio"], semana["fin"])
    estado = "Estado: %s · %s y %s" % (
        ESTADOS.get(semana["estado"], semana["estado"]),
        _plural(semana["bloqueantes"], "crítico abierto", "críticos abiertos"),
        _plural(semana["advertencias"], "observación", "observaciones"))
    heredado = "Aparte, del día uno: %s críticos y %s observaciones heredados." % (_n(semana["heredados_b"]), _n(semana["heredados_a"]))

    lineas = [cab, estado, heredado, ""]
    if not pendientes:
        lineas.append("Nada nuevo desde el último aviso.")
    else:
        lineas.append("Nuevo desde el último aviso: %s" % _plural(len(pendientes), "hallazgo", "hallazgos"))
        for g in reglas:
            cuanto = [_plural(g[s], n1, n2) for s, n1, n2 in (("B", "crítico", "críticos"), ("A", "observación", "observaciones")) if g.get(s)]
            lineas.append("• %s %s: %s" % (g["regla"], g["nombre"], ", ".join(cuanto)))
        if bloq:
            lineas += ["", "Críticos%s:" % (" (los %d primeros)" % tope if len(bloq) > tope else "")]
            lineas += [renglon(h) for h in bloq[:tope]]
            if len(bloq) > tope:
                lineas.append("… y %s más." % _n(len(bloq) - tope))
    texto = "\n".join(lineas)

    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")   # noqa: E731
    html = ["<h3>%s</h3>" % esc(cab), "<p><b>%s</b><br>%s</p>" % (esc(estado), esc(heredado))]
    if not pendientes:
        html.append("<p>Nada nuevo desde el último aviso.</p>")
    else:
        html.append("<p>Nuevo desde el último aviso: <b>%s</b></p><ul>" % esc(_plural(len(pendientes), "hallazgo", "hallazgos")))
        for g in reglas:
            html.append("<li>%s %s: %s críticos, %s observaciones</li>" % (esc(g["regla"]), esc(g["nombre"]), _n(g["B"]), _n(g["A"])))
        html.append("</ul>")
        if bloq:
            html.append("<table border='1' cellpadding='4' style='border-collapse:collapse;font-size:12px'>"
                        "<tr><th>Código</th><th>Regla</th><th>Alm.</th><th>Artículo</th><th>Qué pasa</th></tr>")
            for h in bloq[:tope * 3]:
                html.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s %s</td><td>%s</td></tr>" % (
                    esc(h["codigo"]), esc(h["regla"]), esc(h.get("almacen") or ""), esc(h.get("articulo") or ""),
                    esc((h.get("producto") or "")[:40]), esc((h.get("detalle") or "")[:260])))
            html.append("</table>")
            if len(bloq) > tope * 3:
                html.append("<p>… y %s más.</p>" % _n(len(bloq) - tope * 3))
    return {"texto": texto, "html": "".join(html), "por_regla": reglas, "bloqueantes_nuevos": len(bloq),
            "advertencias_nuevas": len(pendientes) - len(bloq)}


def pendientes(cur):
    """Los hallazgos nuevos (no heredados), abiertos, que todavia no se han avisado."""
    filas = cur.execute("""
        SELECT h.hallazgo_id, h.codigo_citable, h.regla_id, g.nombre, h.severidad_actual, h.almacen_id, h.articulo_id,
               a.nombre, COALESCE(h.documento_erp, h.conteo_wms), h.rd_impacto, h.vence_ts,
               (SELECT TOP 1 e.detalle FROM aud.hallazgo_evento e WHERE e.hallazgo_id = h.hallazgo_id AND e.accion = 'nace' ORDER BY e.evento_id)
        FROM aud.hallazgo h
        LEFT JOIN aud.regla g ON g.regla_id = h.regla_id AND g.version = h.regla_version
        LEFT JOIN mod.dim_articulo a ON a.articulo_id = h.articulo_id AND a.es_vigente = 1
        WHERE h.es_heredado = 0 AND h.estado IN ('Abierta', 'Reabierta')
          AND NOT EXISTS (SELECT 1 FROM aud.notificacion n WHERE n.hallazgo_id = h.hallazgo_id AND n.motivo = 'nace')
        ORDER BY h.hallazgo_id""").fetchall()
    return [{"hallazgo_id": r[0], "codigo": R._txt(r[1]), "regla": R._txt(r[2]), "nombre_regla": R._txt(r[3]), "severidad": R._txt(r[4]),
             "almacen": r[5], "articulo": R._txt(r[6]), "producto": R._txt(r[7]), "documento": R._txt(r[8]),
             "rd": None if r[9] is None else float(r[9]), "vence": None if r[10] is None else r[10].isoformat(sep=" "),
             "detalle": R._txt(r[11])} for r in filas]


def semana_actual(cur, hoy=None):
    hoy = hoy or dt.date.today()
    sid = R._semana(hoy)
    dias = cur.execute("""SELECT MIN(fecha), MAX(fecha) FROM ctl.calendario_operativo
                          WHERE semana_id = ? AND DATEPART(weekday, fecha) BETWEEN 2 AND 6""", sid).fetchone()
    estado, b, a, hb, ha = R.estado_de_la_semana(cur, sid)
    return {"id": sid, "inicio": dias[0].strftime("%d/%m") if dias and dias[0] else "", "fin": dias[1].strftime("%d/%m") if dias and dias[1] else "",
            "estado": estado, "bloqueantes": b, "advertencias": a, "heredados_b": hb, "heredados_a": ha}


def enviar(url, token, cuerpo, espera=40):
    """POST al webhook de n8n. Devuelve (ok, lo que contesto)."""
    # default=str: una fecha en el cuerpo (el conteo abierto mas viejo) va como texto
    # y no tumba el envio. El 05/10 a las 11:30 un pulso no salio por eso.
    datos = json.dumps(cuerpo, ensure_ascii=False, default=str).encode("utf-8")
    req = urllib.request.Request(url, data=datos, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8", "X-Cierre-Token": token or "",
                                          # El servidor de n8n rechaza (403) al agente por defecto de Python.
                                          "User-Agent": "cierre-semanal/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return 200 <= r.status < 300, "http %d" % r.status
    except urllib.error.HTTPError as e:
        return False, "http %d" % e.code
    except Exception as e:      # sin red, n8n caido, direccion mal escrita
        return False, str(e)[:160]


def main():
    p = argparse.ArgumentParser(description="El aviso del cierre semanal, hacia n8n")
    p.add_argument("--mostrar", action="store_true", help="solo mostrar el mensaje; no manda ni marca")
    p.add_argument("--reenviar", action="store_true", help="mandar el resumen aunque no haya nada nuevo")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    if not a.mostrar:
        B.CFG.exigir("avisos", programa="el aviso del cierre")       # 11/11/2026: sin el flujo de n8n no arranca, y lo dice
    url, token = os.getenv("N8N_CIERRE_WEBHOOK", "").strip(), os.getenv("N8N_CIERRE_TOKEN", "").strip()

    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        pend = pendientes(cur)
        sem = semana_actual(cur)
        r = armar(sem, pend)
        print(r["texto"])
        if a.mostrar:
            print("\n(solo se mostró: %d hallazgos siguen sin avisar)" % len(pend))
            return 0
        if not pend and not a.reenviar:
            print("\nnada nuevo que avisar: no se manda")
            return 0
        if not url:
            print("\nsin N8N_CIERRE_WEBHOOK en .env: no se mandó ni se marcó nada (%d hallazgos pendientes de aviso)" % len(pend))
            return 0
        cuerpo = {"tipo": "resumen", "generado": dt.datetime.now().replace(microsecond=0).isoformat(sep=" "), "semana": sem,
                  "nuevos": len(pend), "bloqueantes_nuevos": r["bloqueantes_nuevos"], "advertencias_nuevas": r["advertencias_nuevas"],
                  "por_regla": r["por_regla"], "texto": r["texto"], "html": r["html"]}
        ok, que = enviar(url, token, cuerpo)
        if not ok:
            print("\nn8n no lo recibió (%s): nada se marca y se reintenta en la próxima corrida" % que)
            return 1
        ahora = dt.datetime.now().replace(microsecond=0)
        for h in pend:
            cur.execute("""INSERT INTO aud.notificacion (hallazgo_id, canal, destinatario, motivo, enviado_ts, estado_envio)
                           VALUES (?, 'n8n', 'telegram', 'nace', ?, 'enviado')""", h["hallazgo_id"], ahora)
        con.commit()
        print("\nenviado a n8n (%s): %d hallazgos avisados" % (que, len(pend)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
