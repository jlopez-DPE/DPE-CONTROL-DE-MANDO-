# -*- coding: utf-8 -*-
"""
atrasados.py - Los reportes en PDF que no salieron, armados en una carpeta
aparte y SIN mandarlos (10/11/2026).

    python atrasados.py --desde 2026-10-12 --hasta 2026-11-09

QUE ARMA

    Mira aud.pulso: de cada dia habil del rango (lunes a viernes, sin los
    feriados de recepcion), el operativo del dia (pdf_op) y el gerencial del
    dia (pdf_dia) que no salieron; de cada semana cerrada en el rango, el
    operativo (pdf_ops) y el gerencial (pdf_dir); y el gerencial de cada mes
    cerrado (pdf_mes). Cada uno se arma con la hora de su dia: el de un dia a
    las 18:10 de ese dia; el de una semana, el viernes a las 18:10; el de un
    mes, el primer dia habil del mes siguiente a las 18:10.

    Los deja en data/cierre/atrasados_<hoy>/ con un indice.csv. No manda nada,
    no anota en aud.pulso ni guarda la foto del dia: corre en una transaccion
    que se deshace al final.

LO QUE HAY QUE SABER ANTES DE MANDARLOS

    Lo «del dia» (facturas, compras, ajustes, envios, conteos y devoluciones
    de esa fecha) sale de las tablas del modelo por fecha: es lo que paso ese
    dia. Lo «abierto» y lo «nuevo» sale de aud.hallazgo como esta HOY: las
    reglas no corrieron esos dias, asi que lo que nacio entonces aparece como
    nuevo el dia en que las reglas volvieron a correr, y lo abierto es lo de
    hoy. No es la foto de aquel dia.
"""
import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import base as B        # noqa: E402
import dinero as D      # noqa: E402
import direccion as DR  # noqa: E402
import entrega as EN    # noqa: E402
import mensual as ME    # noqa: E402
import operativo as OP  # noqa: E402
import reglas as R      # noqa: E402
import reporte as RP    # noqa: E402

RAIZ = AQUI.parent
HORA = dt.time(18, 10)


def feriados():
    try:
        d = json.loads((RAIZ / "turnos" / "parametros" / "almacenes.json").read_text(encoding="utf-8"))
        return {dt.date.fromisoformat(str(f)[:10]) for f in d.get("feriados") or []}
    except (OSError, ValueError) as e:
        # 11/11/2026: antes callaba. Sin feriados, un feriado cuenta como dia en que el reporte debio salir.
        print("AVISO: no se pudieron leer los feriados de recepción (turnos/parametros/almacenes.json): %s. "
              "Los días se cuentan sin feriados." % str(e)[:100])
        return set()


def salidas(cur, tipo):
    """Las claves (semana_id o AAAA-MM) y los dias en que ese tipo salio."""
    filas = cur.execute("SELECT semana_id, CAST(ts AS date) FROM aud.pulso WHERE tipo = ? AND enviado = 1", tipo).fetchall()
    return {str(r[0]).strip() for r in filas}, {r[1] for r in filas}


def pendientes(cur, desde, hasta):
    """[(tipo, fecha_ancla, ahora, etiqueta)] de lo que no salio en el rango."""
    fer = feriados()
    out = []
    _, dias_op = salidas(cur, "pdf_op")
    _, dias_dia = salidas(cur, "pdf_dia")
    d = desde
    while d <= hasta:
        if d.weekday() < 5 and d not in fer:
            ahora = dt.datetime.combine(d, HORA)
            if d not in dias_op:
                out.append(("pdf_op", d, ahora, "operativo del día %s" % d.isoformat()))
            if d not in dias_dia:
                out.append(("pdf_dia", d, ahora, "gerencial del día %s" % d.isoformat()))
        d += dt.timedelta(days=1)
    sem_ops, _ = salidas(cur, "pdf_ops")
    sem_dir, _ = salidas(cur, "pdf_dir")
    lunes = D.lunes(desde)
    while lunes + dt.timedelta(days=4) <= hasta:
        viernes = dt.datetime.combine(lunes + dt.timedelta(days=4), HORA)
        sid = R._semana(lunes)
        if lunes >= OP.PRIMERA_SEMANA and sid not in sem_ops:
            out.append(("pdf_ops", lunes, viernes, "operativo de la semana %s" % sid))
        if sid not in sem_dir:
            out.append(("pdf_dir", lunes, viernes, "gerencial de la semana %s" % sid))
        lunes += dt.timedelta(weeks=1)
    meses, _ = salidas(cur, "pdf_mes")
    mes = desde.replace(day=1)
    while True:
        sig = (mes.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        primero = sig
        while primero.weekday() >= 5 or primero in fer:
            primero += dt.timedelta(days=1)
        if primero > hasta + dt.timedelta(days=1):
            break
        if ME.clave(mes) not in meses:
            out.append(("pdf_mes", mes, dt.datetime.combine(primero, HORA), "gerencial del mes %s" % ME.clave(mes)))
        mes = sig
    return out


def armar(cur, tipo, ancla, ahora, carpeta):
    if tipo == "pdf_op":
        s = OP.datos(cur, ahora)
        return RP.imprimir(OP.pagina(s), carpeta / OP.ruta(s["hoy"]).name), OP.caption(s)
    if tipo == "pdf_dia":
        d = RP.datos(cur, ahora)
        return RP.imprimir(RP.portada_que_cabe(d)[0], carpeta / RP.ruta(d["hoy"]).name), EN.caption_dia(d)
    if tipo == "pdf_ops":
        so = OP.datos_semana(cur, ahora, ancla)
        return RP.imprimir(OP.pagina_semana(so), carpeta / OP.ruta_semana(ancla).name), OP.caption_semana(so)
    if tipo == "pdf_dir":
        dd = DR.datos(cur, ahora, ancla)
        return RP.imprimir(DR.pagina(dd), carpeta / DR.ruta(ancla).name), EN.caption_direccion(dd)
    dm = ME.datos(cur, ahora, ancla)
    return RP.imprimir(ME.pagina(dm), carpeta / ME.ruta(ancla).name), ME.caption(dm)


def main():
    p = argparse.ArgumentParser(description="Los reportes que no salieron, en una carpeta aparte y sin mandar")
    p.add_argument("--desde", required=True)
    p.add_argument("--hasta", required=True)
    p.add_argument("--carpeta", default=None)
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    desde, hasta = dt.date.fromisoformat(a.desde), dt.date.fromisoformat(a.hasta)
    carpeta = Path(a.carpeta) if a.carpeta else RP.SALIDA / ("atrasados_%s" % dt.date.today().isoformat())
    carpeta.mkdir(parents=True, exist_ok=True)
    filas, fallas = [], 0
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        try:
            for tipo, ancla, ahora, etiqueta in pendientes(cur, desde, hasta):
                try:
                    ruta, texto = armar(cur, tipo, ancla, ahora, carpeta)
                    filas.append((tipo, ancla.isoformat(), ahora.isoformat(sep=" "), ruta.name, " · ".join(texto.replace("<b>", "").replace("</b>", "").splitlines())))
                    print("  %-34s %s" % (etiqueta, ruta.name))
                except Exception as e:      # noqa: BLE001
                    fallas += 1
                    filas.append((tipo, ancla.isoformat(), ahora.isoformat(sep=" "), "", "FALLO: %s" % str(e)[:200]))
                    print("  %-34s FALLO: %s" % (etiqueta, str(e)[:200]))
        finally:
            con.rollback()
    with open(carpeta / "indice.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tipo", "dia_o_semana_o_mes", "armado_con_la_hora", "archivo", "texto_que_llevaria"])
        w.writerows(filas)
    print("\n%d reportes en %s (%d fallas). No se mando nada." % (len(filas) - fallas, carpeta, fallas))
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
