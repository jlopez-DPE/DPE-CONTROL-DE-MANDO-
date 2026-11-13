# -*- coding: utf-8 -*-
"""
salidas_reglas_nuevas.py - ¿Donde aparecerian hoy los hallazgos de las reglas de recepcion, antes de F4? (10/11/2026)

En la base del cierre, dentro de una transaccion que se deshace al final (no queda nada y no se manda nada):
  1. arma las salidas de hoy tal como estan: el paquete del bot «Cierre Diario DPE» (los botones, por almacen), el texto del
     cierre de las 18:10 (hoy apagado: cierre.mensaje = 0), los PDF del dia (operativo y gerencial), los de la semana en curso
     (operativo y gerencial, como saldrian el viernes) y el del mes en curso;
  2. registra un hallazgo de cada tipo nuevo (R16 a R26 y las ampliaciones de R04, R08 y R12), como lo haria la regla, sin
     heredar, con una marca en el detalle;
  3. vuelve a armarlo todo y compara: en que salida aparece cada uno (por su codigo o su marca) y que mas cambia (cuentas, la
     semana); y si envejecieran, a quien escalarian (pulso.por_escalar).
Escribe planificacion/etapa-06/salidas-reglas-nuevas-<fecha>.md.

    python salidas_reglas_nuevas.py
"""
import datetime as dt
import difflib
import html
import re
import sys
from pathlib import Path

import base as B
import dinero as D
import direccion as DR
import mensual as ME
import operativo as OP
import pulso as P
import reglas as R
import reglas_recepcion as RR
import reporte as RP

AQUI = Path(__file__).resolve().parent
ETIQUETAS = re.compile(r"<[^>]+>")
TIPOS = [("R16", "B", "FACTURA REPETIDA EN EL SERVICIO"), ("R16", "B", "FACTURA REPETIDA EN EL SIC"), ("R17", "B", "CONTEO CORREGIDO"),
         ("R18", "B", "MISMA PERSONA"), ("R18", "A", "MISMA PERSONA · MODO PRUEBA"), ("R19", "B", "INVESTIGACIÓN VENCIDA"),
         ("R20", "B", "AJUSTE SIN REFERENCIA"), ("R21", "A", "DIFERENCIA SIN DECIDIR"), ("R22", "A", "AJUSTE SIN APROBAR"),
         ("R23", "A", "CONFIRMÓ QUIEN CONTÓ"), ("R24", "A", "CHOFER SE NEGÓ A FIRMAR"), ("R25", "A", "CAMIÓN EN PATIO"),
         ("R26", "A", "MENORES ACUMULADAS"), ("R04", "B", "ENTRADA DISTINTA DE LO RECIBIDO"), ("R04", "A", "ENTRADA PENDIENTE"),
         ("R04", "B", "ENTRADA PENDIENTE, VENCIDA"), ("R08", "A", "NEGATIVO AL CONTAR"), ("R12", "B", "REFERENCIA QUE NO EXISTE")]


def texto(h):
    return html.unescape(ETIQUETAS.sub(" ", h or ""))


def salidas(cur, ahora):
    """{nombre: texto plano} de todo lo que hoy sale (o podria salir) del cierre."""
    out = {}
    base = P.contexto(cur, ahora)
    vistas = [P.vista(cur, base, f) for f in base["filtros"]]
    pkg = P.paquete(vistas)
    for clave, pag in pkg.items():
        out["paquete " + clave] = texto(pag)
    out["cierre de las 18:10 (texto, apagado)"] = texto(P._unir(P.armar_ejecutivo(P.contexto(cur, ahora, dia=True), mensaje=True)))
    out["PDF operativo del día"] = texto(OP.pagina(OP.datos(cur, ahora)))
    out["PDF gerencial del día"] = texto(RP.portada(RP.datos(cur, ahora)))
    lunes = D.lunes(ahora.date())
    out["PDF operativo de la semana en curso"] = texto(OP.pagina_semana(OP.datos_semana(cur, ahora, lunes)))
    out["PDF gerencial de la semana en curso"] = texto(DR.pagina(DR.datos(cur, ahora, lunes)))
    out["PDF gerencial del mes en curso"] = texto(ME.pagina(ME.datos(cur, ahora, ahora.date().replace(day=1))))
    return out, base


def main():
    sys.stdout.reconfigure(errors="replace")
    ahora = dt.datetime.now().replace(microsecond=0)
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        try:
            antes, _ = salidas(cur, ahora)
            eid = R.abrir_ejecucion(cur, tipo="manual", modo="marcha_blanca")
            marcas = {}
            for i, (regla, sev, tipo) in enumerate(TIPOS, 1):
                marca = "MARCA%02d" % i
                c = RR._cuenta()
                RR._reg(cur, eid, c, regla, sev, tipo, rec="REC-PRUEBA-%02d" % i, entidad="ENT-%02d" % i, articulo="T1652", almacen="101",
                        tercero="PROVEEDOR DE PRUEBA", cuando=ahora - dt.timedelta(hours=1), detalle="%s %s" % (marca, tipo),
                        modo_prueba=(tipo.endswith("MODO PRUEBA")), variante="sintetico%02d" % i)
                cod = cur.execute("SELECT codigo_citable FROM aud.hallazgo WHERE regla_id = ? AND documento_erp = ?", regla, "REC-PRUEBA-%02d" % i).fetchone()
                marcas[marca] = (regla, sev, tipo, R._txt(cod[0]) if cod else "")
            despues, base = salidas(cur, ahora)
            # Si envejecieran: ¿a quien escalarian?
            cur.execute("UPDATE aud.hallazgo SET horas_habiles = 80, nivel_escalamiento = 3 WHERE documento_erp LIKE 'REC-PRUEBA-%'")
            base_vieja = P.contexto(cur, ahora)
            desde_nivel = int(R.parametro(cur, "escalamiento.avisar_desde_nivel", 2))
            pulso_enviar, cierre_mensaje = R.parametro(cur, "pulso.enviar", "1"), R.parametro(cur, "cierre.mensaje", "1")
            escalar = P.por_escalar(cur, base_vieja["abiertos"], desde_nivel) if desde_nivel else {}
        finally:
            con.rollback()

    donde = {m: [] for m in marcas}
    cambios = {}
    for nombre in sorted(set(antes) | set(despues)):
        a, d = antes.get(nombre, ""), despues.get(nombre, "")
        for m, (_, _, _, cod) in marcas.items():
            if m in d or (cod and cod in d):
                donde[m].append(nombre)
        if a != d:
            dif = [x for x in difflib.unified_diff(a.split("\n"), d.split("\n"), lineterm="", n=0) if x[:1] in "+-" and x[:3] not in ("+++", "---")]
            cambios[nombre] = dif
    esc = {}
    for nivel, cs in escalar.items():
        for c in cs:
            for h in c["hs"]:
                det = h.get("detalle") or ""
                for m in marcas:
                    if m in det:
                        esc.setdefault(m, []).append("nivel %d (%s)" % (nivel, P.AUDIENCIA_DE_NIVEL.get(nivel, "gerencia")))

    lin = ["# ¿Dónde aparecerían hoy los hallazgos de las reglas de recepción? · %s" % ahora.strftime("%d/%m/%Y %H:%M"), "",
           "Con `salidas_reglas_nuevas.py`: en la base del cierre, dentro de una transacción que se deshizo al final, un hallazgo sintético "
           "de cada tipo nuevo (no heredado, del 101, de hace una hora). Se armó cada salida antes y después y se compararon. No se mandó nada.", "",
           "El escalamiento por nivel está %s (`escalamiento.avisar_desde_nivel` = %d); `pulso.enviar` = %s y `cierre.mensaje` = %s: hoy sale "
           "solo el paquete del bot y los PDF de las 18:10." % ("apagado" if not desde_nivel else "prendido", desde_nivel, pulso_enviar, cierre_mensaje), "",
           "| Regla | Sev. | Tipo | Dónde aparece | Si envejece (escalamiento) |", "|---|---|---|---|---|"]
    for m, (regla, sev, tipo, cod) in marcas.items():
        lugares = sorted({n.split(" ", 1)[0] if n.startswith("paquete") else n for n in donde[m]})
        botones = sorted({n.split(" ", 1)[1].split("/", 1)[1].split("#")[0] for n in donde[m] if n.startswith("paquete")})
        txt = ", ".join(([("paquete (botones: %s)" % ", ".join(botones))] if botones else []) + [x for x in lugares if x != "paquete"]) or "en ninguna"
        lin.append("| %s | %s | %s | %s | %s |" % (regla, sev, tipo, txt, ", ".join(sorted(set(esc.get(m, [])))) or ("apagado" if not desde_nivel else "no")))
    lin += ["", "## Lo que cambia en cada salida (además de que aparezcan)", ""]
    for nombre, dif in sorted(cambios.items()):
        if nombre.startswith("paquete") and not nombre.startswith("paquete todos/"):
            continue
        lin.append("**%s** (%d líneas)" % (nombre, len(dif)))
        lin += ["    " + x[:160] for x in dif[:14]]
        if len(dif) > 14:
            lin.append("    … %d más" % (len(dif) - 14))
        lin.append("")
    sin = [n for n in sorted(antes) if n not in cambios and not n.startswith("paquete")]
    lin += ["Sin cambios: " + (", ".join(sin) or "ninguna") + ".", ""]
    ruta = AQUI.parent / "planificacion" / "etapa-06" / ("salidas-reglas-nuevas-%s.md" % ahora.strftime("%Y-%m-%d"))
    ruta.write_text("\n".join(lin), encoding="utf-8")
    print("\n".join(lin[:len(TIPOS) + 8]))
    print("\nEscrito en", ruta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
