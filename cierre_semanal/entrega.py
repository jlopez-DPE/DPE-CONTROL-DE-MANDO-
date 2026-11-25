# -*- coding: utf-8 -*-
"""
entrega.py - Manda los reportes en PDF por Telegram, a traves de n8n.

Desde el 06/10/2026 el bot no manda texto largo: los reportes llegan en PDF con
tres renglones de resumen. n8n recibe el archivo en base64 («tipo»:
«documento») y lo manda a los chats de su audiencia (nodo «Mandar el PDF»).

Ese mismo dia la persona que opera separo los reportes: el operativo no lleva
montos; el dinero va solo en los gerenciales, en tres versiones (dia, semana y
mes). Y despues: el operativo del dia mide solo lo del dia, con lo acumulado
aparte, y hay un operativo de la semana con lo que queda abierto.

    python entrega.py                          los del dia y, si la semana o el mes ya cerraron y no han salido, esos
    python entrega.py --direccion              el gerencial de la ultima semana cerrada, aunque ya haya salido
    python entrega.py --solo-direccion         solo el gerencial de la semana
    python entrega.py --operativo-semana       el operativo de la ultima semana cerrada, aunque ya haya salido
    python entrega.py --solo-operativo-semana  solo el operativo de la semana
    python entrega.py --mes                    el gerencial del ultimo mes cerrado, aunque ya haya salido
    python entrega.py --solo-mes               solo el gerencial del mes
    python entrega.py --mostrar                arma los PDF y no manda nada (ni guarda la foto del dia)
    python entrega.py --mostrar --con-recepcion   lo mismo, con la pagina de recepcion en los gerenciales (para revisarla)
    python entrega.py --forzar-dia             manda los del dia aunque no sea la hora del cierre o ya hayan salido hoy

LOS DEL DIA: UNA VEZ POR DIA Y NUNCA ANTES DE LA HORA DEL CIERRE (11/11/2026)

    El operativo y el gerencial del dia no salen antes de entrega.dia_desde (18:00), y cada uno sale una sola vez por
    dia (aud.pulso: pdf_op y pdf_dia con enviado = 1). Asi, una vuelta del cierre que el Programador lanza a la manana
    siguiente (porque la de las 18:10 se perdio) o que repite (porque termino con error) no manda un «reporte del dia»
    a deshora ni dos veces. Uno que n8n no recibio si se vuelve a mandar. --mostrar no manda y no lo mira.

LA PAGINA DE RECEPCION (etapa 6, F4)

    Con recepcion.pagina_pdf = 1, los tres gerenciales llevan al final la pagina «Recepcion» (recepcion_pdf.py): como cerro
    el periodo, decisiones para usted y lo que viene. Nace en 0. Los operativos no la llevan.

QUE SALE Y CUANDO (ciclo.py --dia, a las 18:10 de cada dia habil)

    Operativo del dia (operativo.py)         cada dia, a «operacion». Sin montos. Al mandarlo guarda la foto
                                             de lo abierto (aud.pendiente_diario), aunque n8n no lo reciba.
    Gerencial del dia (reporte.py)           cada dia, a «gerencia».
    Operativo de la semana (operativo.py)    una vez por semana, cuando la semana cerro, a «operacion»;
                                             desde la semana 41 de 2026, la primera con fotos.
    Gerencial de la semana (direccion.py)    una vez por semana, cuando la semana cerro (el viernes a
                                             las 18:10; si ese dia la PC no estaba, la proxima vuelta).
    Gerencial del mes (mensual.py)           una vez por mes, la primera vuelta despues del cierre del
                                             mes (su ultimo dia habil a las 18:00).

Cada envio queda en aud.pulso: «pdf_op», «pdf_dia», «pdf_ops», «pdf_dir» y «pdf_mes».
"""
import argparse
import base64
import datetime as dt
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B        # noqa: E402
import dinero as D      # noqa: E402
import direccion as DR  # noqa: E402
import mensual as ME    # noqa: E402
import notificar as N   # noqa: E402
import operativo as OP  # noqa: E402
import recepcion_pdf as RX  # noqa: E402
import reglas as R      # noqa: E402
import reporte as RP    # noqa: E402

ESQUEMA = """
IF COL_LENGTH('aud.pulso', 'rd_perdida') IS NULL ALTER TABLE aud.pulso ADD rd_perdida decimal(18,2) NULL, rd_vigilar decimal(18,2) NULL;
"""


def caption_dia(d):
    """Lo del dia primero; lo acumulado, en un renglon aparte."""
    x = d["dia"]
    sello = RP.ESTADO.get(d["estado"], (d["estado"].upper(), ""))[0]
    return "\n".join([
        "📄 <b>Reporte gerencial del día</b> · %s %s" % (RP.DIAS[d["hoy"].weekday()][:3], d["hoy"].strftime("%d/%m")),
        "%s Pérdida de hoy %s · Nuevo a vigilar %s · Resuelto %s" % ("🔴" if x["perdida"] > 0 else "🟢", RP.rd_corto(x["perdida"]),
                                                                    RP.rd_corto(x["vigilar_rd"]), RP.rd_corto(x["resuelto_rd"])),
        "📦 Acumulado: pérdida abierta %s · a vigilar %s · la semana %s" % (RP.rd_corto(d["perdida"][1]), RP.rd_corto(d["vigilar"][1]), sello.lower())]
        # 25/11/2026: el primer gerencial del dia despues de un cambio de valoracion lo avisa tambien en su mensaje.
        + (["ℹ️ " + RP.P.esc(d["aviso_valor"])] if d.get("aviso_valor") else []))


def caption_direccion(d):
    a = d["actual"]
    lineas = [
        "📊 <b>Reporte gerencial de la semana</b> · semana %d (%s al %s)" % (d["lunes"].isocalendar()[1], d["lunes"].strftime("%d/%m"),
                                                                          d["viernes"].strftime("%d/%m")),
        "Pérdida de la semana %s · Exactitud %s · Compras en el WMS %s" % (
            RP.rd_corto(a["perdida"]),
            DR._pct(a["exactitud"]) if a["contados"] >= DR.MIN_CONTADOS else "muestra chica (%s)" % N._plural(a["contados"], "producto", "productos"),
            DR._pct(a["wms"]) if a["lineas"] >= DR.MIN_LINEAS else "muestra chica (%s)" % N._plural(a["lineas"], "línea", "líneas") if a["lineas"]
            else "%s todavía en plazo" % N._plural(a.get("en_plazo", 0), "línea", "líneas") if a.get("en_plazo") else "sin compras"),
        "Faltantes sin resolver %s · %s" % (RP.rd_corto(d["abierta"]), N._plural(len(d["decisiones"]), "decisión pendiente", "decisiones pendientes"))]
    return "\n".join(lineas)


def enviar_pdf(ruta, audiencia, caption):
    url, token = os.getenv("N8N_CIERRE_WEBHOOK", "").strip(), os.getenv("N8N_CIERRE_TOKEN", "").strip()
    if not url:
        return False, "sin N8N_CIERRE_WEBHOOK en .env"
    cuerpo = {"tipo": "documento", "audiencia": audiencia, "nombre": ruta.name, "caption": caption,
              "generado": dt.datetime.now().replace(microsecond=0).isoformat(sep=" "),
              "archivo": base64.b64encode(ruta.read_bytes()).decode("ascii")}
    return N.enviar(url, token, cuerpo, espera=90)


def anotar(cur, tipo, ahora, semana_id, enviado, texto, perdida=None, vigilar=None):
    cur.execute("""INSERT INTO aud.pulso (tipo, ts, semana_id, bloqueantes, advertencias, nuevos, resueltos, enviado, texto, rd_perdida, rd_vigilar)
                   VALUES (?, ?, ?, 0, 0, 0, 0, ?, ?, ?, ?)""", tipo, ahora, semana_id, 1 if enviado else 0, texto[:4000],
                None if perdida is None else round(perdida, 2), None if vigilar is None else round(vigilar, 2))


def ya_salio(cur, tipo, clave):
    return bool(cur.execute("SELECT COUNT(*) FROM aud.pulso WHERE tipo = ? AND enviado = 1 AND semana_id = ?", tipo, clave).fetchone()[0])


def ya_salio_direccion(cur, semana_id):
    return ya_salio(cur, "pdf_dir", semana_id)


HORA_DEL_DIA = "18:00"


def hora_del_dia(cur):
    """entrega.dia_desde (ctl.parametro, HH:MM; 18:00): antes de esa hora los reportes del dia no salen."""
    try:
        h, m = str(R.parametro(cur, "entrega.dia_desde", HORA_DEL_DIA)).strip().split(":")
        return dt.time(int(h), int(m))
    except (ValueError, TypeError):
        return dt.time(18, 0)


def ya_salio_hoy(cur, tipo, ahora):
    """
    A que hora salio hoy ese reporte del dia (pdf_op o pdf_dia con enviado = 1 y fecha de hoy), o None. Desde el 11/11/2026
    cada reporte del dia sale una sola vez por dia: si el Programador repite la vuelta del cierre (porque termino con error
    despues de mandar), no llegan dos veces. Uno que n8n no recibio (enviado = 0) si se vuelve a mandar.
    """
    ini = dt.datetime.combine(ahora.date(), dt.time())
    f = cur.execute("SELECT TOP 1 ts FROM aud.pulso WHERE tipo = ? AND enviado = 1 AND ts >= ? AND ts < ? ORDER BY ts",
                    tipo, ini, ini + dt.timedelta(days=1)).fetchone()
    return f[0] if f else None


def toca_el_dia(cur, ahora, tipo, mostrar=False, forzar=False):
    """
    (¿se manda?, por que no). Los reportes del dia (pdf_op, pdf_dia) salen una vez por dia y nunca antes de entrega.dia_desde.
    --mostrar arma el PDF sin mandarlo, a cualquier hora; --forzar-dia lo manda aunque sea temprano o ya haya salido.
    """
    if mostrar or forzar:
        return True, None
    desde = hora_del_dia(cur)
    if ahora.time() < desde:
        return False, "todavía no son las %s: sale con la vuelta del cierre (--forzar-dia lo manda ahora)" % desde.strftime("%H:%M")
    salio = ya_salio_hoy(cur, tipo, ahora)
    if salio:
        return False, "ya salió hoy a las %s: no se repite (--forzar-dia lo manda otra vez)" % salio.strftime("%H:%M")
    return True, None


def retenido(cur, tipo, clave):
    """
    entrega.retenidos (ctl.parametro, lista «tipo:clave» separada por comas):
    lo que la vuelta automatica no manda aunque no haya salido. Decision del
    10/11/2026: los diarios y semanales que no salieron entre el 09/10 y el
    06/11 quedan guardados en data/cierre/atrasados_2026-11-10 y el gerencial
    de octubre se manda a mano, con una nota. Las opciones que fuerzan el envio
    (--mes, --direccion, --operativo-semana) no lo miran.
    """
    return "%s:%s" % (tipo, clave) in set(_retenidos(cur))


def _retenidos(cur):
    return [x.strip() for x in str(R.parametro(cur, "entrega.retenidos", "") or "").split(",") if x.strip()]


def limpiar_retenidos(cur, semana_id, mes_clave, ahora=None):
    """
    Saca de entrega.retenidos lo que ya no hace falta retener (decision del 10/11/2026): lo que ya salio (octubre, mandado a
    mano) y lo de un periodo que ya no es el ultimo cerrado (la semana 45 deja de estarlo el viernes 13/11 a las 18:00 y no
    vuelve a mirarse). Asi la semana 45 nunca sale sola y la 46 y noviembre salen normal. Escribe una version nueva del
    parametro solo si cambia. Devuelve lo que saco.
    """
    actual = _retenidos(cur)
    quedan, fuera = [], []
    for x in actual:
        tipo, _, clave = x.partition(":")
        vigente = semana_id if tipo in ("pdf_ops", "pdf_dir") else mes_clave if tipo == "pdf_mes" else None
        if (vigente is not None and clave < vigente) or ya_salio(cur, tipo, clave):
            fuera.append(x)
        else:
            quedan.append(x)
    if fuera:
        ahora = ahora or dt.datetime.now().replace(microsecond=0)
        cur.execute("UPDATE ctl.parametro SET vigente_hasta = ? WHERE clave = 'entrega.retenidos' AND vigente_hasta IS NULL", ahora)
        cur.execute("""INSERT INTO ctl.parametro (clave, vigente_desde, valor, tipo, aprobado_por)
                       VALUES ('entrega.retenidos', DATEADD(second, 1, ?), ?, 'lista', ?)""",
                    ahora, ",".join(quedan), ("entrega: sale " + ",".join(fuera))[:60])
    return fuera


def con_recepcion(cur, ahora, html_txt, tipo, numero, desde, hasta):
    """
    El gerencial con la pagina «Recepcion» al final (etapa 6, F4; recepcion_pdf.py). Los operativos no la llevan: van sin montos.
    Si la pagina no se puede armar, el gerencial sale como siempre y se dice: una pagina nueva no detiene el reporte del dia.
    """
    try:
        return RX.agregar(html_txt, RX.datos_de(cur, ahora, tipo, desde, hasta), tipo, numero)
    except Exception as e:      # noqa: BLE001
        print("la página de recepción (%s) no se pudo armar y el gerencial sale sin ella: %s" % (tipo, str(e)[:200]))
        return html_txt


class Entrega:
    """Arma, manda (o muestra) y anota cada PDF; cuenta las fallas."""

    def __init__(self, cur, ahora, mostrar):
        self.cur, self.ahora, self.mostrar, self.fallas = cur, ahora, mostrar, 0

    def __call__(self, nombre, html_txt, destino, audiencia, texto, tipo, clave, perdida=None, vigilar=None):
        ruta = RP.imprimir(html_txt, destino)
        if self.mostrar:
            print("%s: %s\n%s" % (nombre, ruta, texto))
            return
        ok, que = enviar_pdf(ruta, audiencia, texto)
        anotar(self.cur, tipo, self.ahora, clave, ok, texto, perdida, vigilar)
        print("%s: %s · %s" % (nombre, ruta.name, "enviado (%s)" % que if ok else "n8n no lo recibió (%s)" % que))
        self.fallas += 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description="Los reportes en PDF, por Telegram")
    p.add_argument("--direccion", action="store_true", help="manda el gerencial de la semana aunque ya haya salido")
    p.add_argument("--solo-direccion", action="store_true", help="solo el gerencial de la semana")
    p.add_argument("--operativo-semana", action="store_true", help="manda el operativo de la semana aunque ya haya salido")
    p.add_argument("--solo-operativo-semana", action="store_true", help="solo el operativo de la semana")
    p.add_argument("--mes", action="store_true", help="manda el gerencial del mes aunque ya haya salido")
    p.add_argument("--solo-mes", action="store_true", help="solo el gerencial del mes")
    p.add_argument("--mostrar", action="store_true", help="arma los PDF y no manda nada (ni guarda la foto del dia)")
    p.add_argument("--con-recepcion", action="store_true",
                   help="los gerenciales llevan la pagina de recepcion aunque recepcion.pagina_pdf este en 0 (para revisarla con --mostrar)")
    p.add_argument("--forzar-dia", action="store_true",
                   help="manda los reportes del dia aunque todavia no sea la hora del cierre (entrega.dia_desde) o ya hayan salido hoy")
    a = p.parse_args()
    if sys.stdout is not None:
        sys.stdout.reconfigure(errors="replace")
    if not a.mostrar:
        B.CFG.exigir("avisos", programa="los reportes en PDF")       # 11/11/2026: sin el flujo de n8n no arranca, y lo dice
    ahora = dt.datetime.now().replace(microsecond=0)
    solo = a.solo_direccion or a.solo_mes or a.solo_operativo_semana
    with B.conexion() as con:
        cur = con.cursor()
        cur.execute(ESQUEMA)
        cur.execute(OP.ESQUEMA)
        mandar = Entrega(cur, ahora, a.mostrar)
        # F4: la pagina de recepcion de los tres gerenciales. Nace apagada (recepcion.pagina_pdf = 0).
        rec = a.con_recepcion or RX.activa(cur)
        if not solo:
            # Los del dia: una vez por dia y nunca antes de entrega.dia_desde (11/11/2026). Ver toca_el_dia().
            # El operativo primero: si algo falla despues, lo de la operacion ya salio.
            toca, porque = toca_el_dia(cur, ahora, "pdf_op", a.mostrar, a.forzar_dia)
            if not toca:
                print("operativo del día: " + porque)
            else:
                s = OP.datos(cur, ahora)
                mandar("operativo del día", OP.pagina(s), OP.ruta(s["hoy"]), "operacion", OP.caption(s), "pdf_op", R._semana(s["hoy"]))
                if not a.mostrar:
                    # La foto de lo abierto se guarda aunque n8n no reciba: es la base de «entraron y salieron» de manana.
                    print("foto de lo abierto del %s: %d pendientes" % (s["hoy"].strftime("%d/%m"), OP.guardar_foto(cur, s["hoy"], s["acum"])))
            toca, porque = toca_el_dia(cur, ahora, "pdf_dia", a.mostrar, a.forzar_dia)
            if not toca:
                print("gerencial del día: " + porque)
            else:
                d = RP.datos(cur, ahora)
                pagina = RP.portada_que_cabe(d)[0]
                if rec:
                    pagina = con_recepcion(cur, ahora, pagina, "dia", 2, d["dia"]["desde"], d["hoy"])
                mandar("gerencial del día", pagina, RP.ruta(d["hoy"]), "gerencia", caption_dia(d), "pdf_dia", R._semana(d["hoy"]),
                       d["perdida"][1], d["vigilar"][1])
        lunes = D.semana_cerrada(ahora)
        semana_id = R._semana(lunes)
        if not a.mostrar:
            fuera = limpiar_retenidos(cur, semana_id, ME.clave(ME.mes_cerrado(cur, ahora)), ahora)
            if fuera:
                print("entrega.retenidos: sale %s (ya salió o ya no es el último periodo cerrado)" % ", ".join(fuera))
        if not (a.solo_mes or a.solo_direccion):
            # Despues de la foto de hoy: asi el movimiento de la semana llega hasta el cierre.
            forzado = a.operativo_semana or a.solo_operativo_semana
            if not forzado and retenido(cur, "pdf_ops", semana_id):
                print("operativo de la semana %s: retenido (entrega.retenidos)" % semana_id)
            elif forzado or (lunes >= OP.PRIMERA_SEMANA and not ya_salio(cur, "pdf_ops", semana_id)):
                so = OP.datos_semana(cur, ahora, lunes)
                mandar("operativo de la semana %s" % semana_id, OP.pagina_semana(so), OP.ruta_semana(lunes), "operacion", OP.caption_semana(so),
                       "pdf_ops", semana_id)
            elif lunes < OP.PRIMERA_SEMANA:
                print("operativo de la semana %s: empieza con la semana %s" % (semana_id, R._semana(OP.PRIMERA_SEMANA)))
            else:
                print("operativo de la semana %s: ya salió" % semana_id)
        if not (a.solo_mes or a.solo_operativo_semana):
            if not (a.direccion or a.solo_direccion) and retenido(cur, "pdf_dir", semana_id):
                print("gerencial de la semana %s: retenido (entrega.retenidos)" % semana_id)
            elif a.direccion or a.solo_direccion or not ya_salio(cur, "pdf_dir", semana_id):
                dd = DR.datos(cur, ahora, lunes)
                pagina = DR.pagina(dd)
                if rec:
                    pagina = con_recepcion(cur, ahora, pagina, "semana", 3, lunes, lunes + dt.timedelta(days=6))
                mandar("gerencial de la semana %s" % semana_id, pagina, DR.ruta(lunes), "gerencia", caption_direccion(dd),
                       "pdf_dir", semana_id, dd["abierta"])
            else:
                print("gerencial de la semana %s: ya salió" % semana_id)
        if not (a.solo_direccion or a.solo_operativo_semana):
            mes = ME.mes_cerrado(cur, ahora)
            clave = ME.clave(mes)
            if not (a.mes or a.solo_mes) and retenido(cur, "pdf_mes", clave):
                print("gerencial del mes %s: retenido (entrega.retenidos)" % clave)
            elif a.mes or a.solo_mes or not ya_salio(cur, "pdf_mes", clave):
                dm = ME.datos(cur, ahora, mes)
                pagina = ME.pagina(dm)
                if rec:
                    pagina = con_recepcion(cur, ahora, pagina, "mes", 3, mes, DR._fin_de_mes(mes))
                mandar("gerencial del mes %s" % clave, pagina, ME.ruta(mes), "gerencia", ME.caption(dm), "pdf_mes", clave, dm["abierta"])
            else:
                print("gerencial del mes %s: ya salió" % clave)
    return 1 if mandar.fallas else 0


if __name__ == "__main__":
    sys.exit(main())
