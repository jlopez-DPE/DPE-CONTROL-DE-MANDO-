# -*- coding: utf-8 -*-
"""
revalorar_una_vez.py — Revaloración de UNA SOLA VEZ de los renglones abiertos que quedaron con un costo anterior.

Decisión de la dirección del 30/11/2026: «Revalorar una vez los 114 renglones (RD$ 11,137): sí. El antes y el después,
en el informe.»

Por qué hace falta. Desde el 26/11/2026 el monto de un renglón que se valora por costo es su diferencia por el costo del
maestro (valor.costo_fuente = maestro). Cada vuelta del cierre vuelve a valorar lo que sus reglas ven: la semana en
curso cada media hora y cinco semanas a las 6:10 p. m. Lo abierto de semanas más viejas no lo vuelve a mirar nadie, y se
quedó con el costo de la última vez.

Qué toca. Solo aud.hallazgo.rd_impacto y costo_unitario de los renglones que cumplen TODO esto:
    - abiertos (Abierta, Reabierta, En investigacion) y no heredados: los mismos que cuenta el pulso;
    - su monto guardado ES su diferencia por el costo que tienen guardado (se valoran por costo; los que traen el monto de
      su regla no dependen del costo y se quedan como están);
    - ese monto ya NO es su diferencia por el costo de hoy.
A cada uno le deja un evento «revalora» en aud.hallazgo_evento, con el antes y el después. No cambia estados, severidades,
fechas ni responsables, y no corre ninguna regla.

    python revalorar_una_vez.py            ensayo: dice qué cambiaría; no escribe
    python revalorar_una_vez.py --aplicar  lo hace, en una sola transacción

Entre vuelta y vuelta: si logs/ciclo.lock existe, no corre.
"""
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import base as B        # noqa: E402
import dinero as D      # noqa: E402
import notificar as N   # noqa: E402
import pulso as P       # noqa: E402
import reglas as R      # noqa: E402

APLICAR = "--aplicar" in sys.argv
TOLERANCIA = 0.02
MOTIVO = "revaloracion de una sola vez al costo del maestro (decision de la direccion del 30/11/2026)"


def medir(cur, semana_id):
    """Las cuentas del pulso, para el antes y el después: la pérdida abierta y cuánto suman todos los abiertos."""
    abiertos = P.anotar_naturaleza(cur, P.hallazgos_abiertos(cur, semana_id))
    return {"abiertos": len(abiertos), "perdida_abierta": round(P.perdida(abiertos), 2),
            "suma_de_todos_los_abiertos": round(sum(abs(h.get("rd") or 0) for h in abiertos), 2)}


def candidatos(cur):
    """Los renglones que se revaloran, y por qué no los demás."""
    filas = cur.execute("""
        SELECT hallazgo_id, regla_id, estado, articulo_id, diferencia, rd_impacto, costo_unitario, semana_hecho
        FROM aud.hallazgo WHERE es_heredado = 0 AND estado IN %s ORDER BY hallazgo_id""" % P.ABIERTOS).fetchall()
    lista, cuenta = [], Counter()
    for hid, regla, estado, articulo, dif, rd, costo_guardado, semana in filas:
        regla = str(regla or "").strip()
        costo_hoy = R.costo_de(cur, articulo)
        if dif is None or rd is None or costo_hoy is None:
            cuenta["sin diferencia, sin monto o sin costo hoy"] += 1
            continue
        dif, rd = abs(float(dif)), abs(float(rd))
        if abs(dif * costo_hoy - rd) <= TOLERANCIA:
            cuenta["al dia"] += 1
            continue
        if costo_guardado is None or abs(dif * float(costo_guardado) - rd) > TOLERANCIA:
            cuenta["trae el monto de su regla (no depende del costo)"] += 1
            continue
        lista.append({"hallazgo_id": int(hid), "regla": regla, "estado": str(estado).strip(), "semana": str(semana or "").strip(),
                      "rd_antes": round(rd, 2), "costo_antes": float(costo_guardado), "rd_despues": round(dif * costo_hoy, 2), "costo_despues": float(costo_hoy)})
    return lista, cuenta, len(filas)


def main():
    if (AQUI / "logs" / "ciclo.lock").exists():
        print("hay una vuelta corriendo (logs/ciclo.lock): esto se corre entre vuelta y vuelta")
        return 3
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        if R.fuente_del_costo(cur) != R.FUENTE_MAESTRO:
            print("valor.costo_fuente no es «maestro»: no hay nada que revalorar")
            return 2
        hoy = dt.date.today()
        semana_id = N.semana_actual(cur, hoy)["id"]
        P.cargar_pesos(cur)
        antes = medir(cur, semana_id)
        lista, cuenta, total = candidatos(cur)
        por_regla = Counter(c["regla"] for c in lista)
        suma_antes = round(sum(c["rd_antes"] for c in lista), 2)
        suma_despues = round(sum(c["rd_despues"] for c in lista), 2)
        print("abiertos mirados (no heredados): %d" % total)
        print("   %s" % " · ".join("%s: %d" % kv for kv in sorted(cuenta.items())))
        print("renglones a revalorar: %d · por regla: %s" % (len(lista), dict(sorted(por_regla.items()))))
        print("   su monto guardado: RD$ %s · al costo de hoy: RD$ %s · diferencia: RD$ %s" % (
            format(suma_antes, ",.2f"), format(suma_despues, ",.2f"), format(suma_despues - suma_antes, ",.2f")))
        print("   semanas: de %s a %s" % (min((c["semana"] for c in lista), default="-"), max((c["semana"] for c in lista), default="-")))
        print("ANTES   %s" % json.dumps(antes, ensure_ascii=False))
        if not lista:
            print("nada que revalorar")
            con.rollback()
            return 0
        if not APLICAR:
            print("ENSAYO: no se escribió nada. Con --aplicar se hace.")
            con.rollback()
            return 0
        ahora = dt.datetime.now().replace(microsecond=0)
        for c in lista:
            cur.execute("""UPDATE aud.hallazgo SET rd_impacto = ?, costo_unitario = ?
                           WHERE hallazgo_id = ? AND estado = ? AND ABS(ABS(rd_impacto) - ?) <= 0.005""",
                        c["rd_despues"], c["costo_despues"], c["hallazgo_id"], c["estado"], c["rd_antes"])
            if cur.rowcount != 1:
                con.rollback()
                print("el renglón %d cambió mientras tanto: no se escribió NADA" % c["hallazgo_id"])
                return 1
            detalle = "de RD$ %.2f (costo %.4f) a RD$ %.2f (costo %.4f): %s" % (c["rd_antes"], c["costo_antes"], c["rd_despues"], c["costo_despues"], MOTIVO)
            cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                           VALUES (?, ?, 'motor', 'revalora', ?, ?, ?)""", c["hallazgo_id"], ahora, c["estado"], c["estado"], detalle[:400])
        despues = medir(cur, semana_id)
        quedan, _, _ = candidatos(cur)
        if quedan:
            con.rollback()
            print("después de revalorar todavía quedarían %d renglones distintos: no se escribió NADA" % len(quedan))
            return 1
        con.commit()
        print("DESPUÉS %s" % json.dumps(despues, ensure_ascii=False))
        print("HECHO a las %s: %d renglones revalorados, un evento «revalora» por renglón." % (ahora.strftime("%H:%M:%S"), len(lista)))
        registro = AQUI / "logs" / ("revaloracion_%s.json" % hoy.isoformat())
        registro.write_text(json.dumps({"cuando": ahora.isoformat(), "antes": antes, "despues": despues, "por_regla": dict(por_regla),
                                        "suma_antes": suma_antes, "suma_despues": suma_despues, "renglones": lista}, ensure_ascii=False, indent=1), encoding="utf-8")
        print("registro: logs/%s" % registro.name)
        return 0


if __name__ == "__main__":
    sys.exit(main())
