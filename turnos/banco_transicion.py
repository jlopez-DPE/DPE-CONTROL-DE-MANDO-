# -*- coding: utf-8 -*-
"""
banco_transicion.py - Etapa 6 (F6): la transición aviso por aviso, del lado del servicio.

La regla (eventos.sale_por_el_servicio): un aviso del bot de auditoría sale por este bot (al ADMIN, con «(auditoría)») mientras
transicion_auditoria esté en true y el bot de auditoría no lo cubra todavía. Cubierto: está en auditoria_cubre y, si su relevo sale
dentro de otro (cubre_con: la línea de una regla en el cierre diario), ese otro también. El evento se registra siempre.

  1. La regla, como función pura.
  2. Los once avisos de auditoría de avisos.json, emitidos de verdad con la transición en true, en false y a medias: sale un
     mensaje exactamente cuando la regla lo dice, y el evento queda registrado en los dos casos.
  3. La lista a medias que nombra un aviso sin el que lo lleva (cubre_con): se dice al arrancar, y no es un hueco.

El otro lado (el relevo sale por el bot de auditoría solo cuando aquí no sale) es cierre_semanal/banco_transicion.py.

    turnos\\.venv\\Scripts\\python turnos\\banco_transicion.py
"""
import json
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import eventos as E                                            # noqa: E402
from almacen import TZ                                         # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema         # noqa: E402
from eventos import Avisador                                   # noqa: E402
from parametros import Parametros                              # noqa: E402
from repositorio_av import RepoAvisos                          # noqa: E402
from repositorio_id import RepoIdentidad                       # noqa: E402
from salidas import Adjuntos, SalidaDesarrollo                 # noqa: E402
from telegram_api import TelegramAPI                           # noqa: E402
from telegram_falso import TelegramFalso                       # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


par = Parametros(None)                                         # el avisos.json de verdad
ARCHIVO = json.loads((par.carpeta / "avisos.json").read_text(encoding="utf-8"))
DE_AUDITORIA = sorted(t for t, v in ARCHIVO["eventos"].items() if isinstance(v, dict) and v.get("bot") == "auditoria")
EN_EL_CIERRE = sorted(t for t in DE_AUDITORIA if ARCHIVO["eventos"][t].get("cubre_con"))
MITAD = ["resumen.diario", "conduce.sin_firma", "diferencia.decidir", "ajuste.aprobar", "conteo.corregido"]
CONFIGS = [("transición en true, nada cubierto", True, []),
           ("a medias: cinco cubiertos", True, MITAD),
           ("a medias y en mal orden: una línea del cierre sin resumen.diario", True, ["llegada.confirmo_conto", "investigacion.vence"]),
           ("todos en la lista, todavía en true", True, list(DE_AUDITORIA)),
           ("transición en false", False, [])]

# ── 1. La regla ─────────────────────────────────────────────────────────────
print("1. La regla, como función pura")
debe(len(DE_AUDITORIA) == 11, "avisos.json tiene 11 avisos del bot de auditoría: %s" % ", ".join(DE_AUDITORIA))
debe(EN_EL_CIERRE == ["conduce.sin_firma", "diferencia.menor_acumulada", "llegada.confirmo_conto"] and all(ARCHIVO["eventos"][t]["cubre_con"] == "resumen.diario" for t in EN_EL_CIERRE),
     "tres salen como línea del cierre diario (cubre_con: resumen.diario): %s" % ", ".join(EN_EL_CIERRE))
debe(E.cubierto("x", ["x"]) and not E.cubierto("x", []) and not E.cubierto("x", ["x"], "y") and E.cubierto("x", ["x", "y"], "y"),
     "cubierto: está en la lista y, si sale dentro de otro, ese otro también")
aud, rec = {"bot": "auditoria"}, {"bot": "recepcion"}
debe(E.sale_por_el_servicio("a", aud, {"transicion_auditoria": True, "auditoria_cubre": []}) == (True, ""), "de auditoría, en transición y sin cubrir: sale por este bot")
debe(E.sale_por_el_servicio("a", aud, {"transicion_auditoria": True, "auditoria_cubre": ["a"]})[0] is False, "cubierto: no sale")
debe(E.sale_por_el_servicio("a", aud, {"transicion_auditoria": False, "auditoria_cubre": []})[0] is False, "sin transición: no sale (lo cubre todo el bot de auditoría)")
debe(E.sale_por_el_servicio("a", aud, {"transicion_auditoria": True, "auditoria_cubre": []}, canal="correo")[0] is False, "por correo no se transiciona")
debe(E.sale_por_el_servicio("a", dict(aud, cubre_con="r"), {"transicion_auditoria": True, "auditoria_cubre": ["a"]})[0] is True
     and E.sale_por_el_servicio("a", dict(aud, cubre_con="r"), {"transicion_auditoria": True, "auditoria_cubre": ["a", "r"]})[0] is False,
     "el que sale dentro de otro sigue saliendo por aquí hasta que el otro también esté cubierto")
debe(E.sale_por_el_servicio("t", rec, {"transicion_auditoria": False, "auditoria_cubre": []})[0] is True and E.sale_por_el_servicio("t", None, None)[0] is True,
     "lo del bot de recepción sale siempre")

# ── 2. Emitidos de verdad ───────────────────────────────────────────────────
print("\n2. Los once avisos, emitidos de verdad con cada configuración")
base = base_de_pruebas("btransicion")
preparar_esquema(base, reiniciar=True)
reloj = lambda: datetime(2026, 11, 11, 10, 0, 0, tzinfo=TZ)      # noqa: E731
ids = RepoIdentidad(base, reloj=reloj)
rav = RepoAvisos(base, reloj=reloj)
ids.guardar_usuarios([{"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True}])
c = ids.crear_codigo("1", por="1")
assert ids.canjear_codigo(c["codigo"], 1001, "Admin")[0] == "ok"
ACTUAL = {"transicion_auditoria": True, "auditoria_cubre": []}
CARPETA = Path(tempfile.mkdtemp(prefix="btransicion_"))
resumen = {}
with TelegramFalso() as tg:
    api = TelegramAPI(tg.token, base_url=tg.url)
    salida = SalidaDesarrollo(api, CARPETA, adjuntos=Adjuntos(lambda a: None, "http://x:8080"))
    av = Avisador(ids, rav, par.plazos_aviso, salida, puertas=["101", "202", "203"], calendario=par.calendario, config=lambda: dict(par.avisos_config(), **ACTUAL))
    for nombre, transicion, cubre in CONFIGS:
        ACTUAL.update(transicion_auditoria=transicion, auditoria_cubre=list(cubre))
        salen, mal, sin_evento = [], [], []
        for i, tipo in enumerate(DE_AUDITORIA):
            esperado = E.sale_por_el_servicio(tipo, par.plazos_aviso(tipo), ACTUAL)[0]
            eid, n = av.emitir(tipo, "prueba", "T-%s-%d" % (nombre[:6], i), almacen="101", texto="aviso de prueba")
            avisos = rav.avisos_de(eid)
            if (rav.evento(eid) or {}).get("tipo") != tipo:
                sin_evento.append(tipo)
            if (n == 1 and [a["destinatario_id"] for a in avisos] == ["1"]) != esperado or (not esperado and (n != 0 or avisos)):
                mal.append(tipo)
            if n:
                salen.append(tipo)
        resumen[nombre] = salen
        debe(not mal and not sin_evento, "%s: salen %d de 11 por este bot, los que dice la regla, y los 11 eventos quedan registrados%s"
             % (nombre, len(salen), (" (mal: %s)" % ", ".join(mal + sin_evento)) if mal or sin_evento else ""))
    av.despachar()
    textos = [m["text"] for m in tg.enviados]
    debe(textos and all(t.startswith("(auditoría) ") for t in textos), "lo que sale va al ADMIN con «(auditoría)» delante (%d mensajes)" % len(textos))

debe(resumen[CONFIGS[0][0]] == DE_AUDITORIA, "con la transición en true y nada cubierto, salen los 11")
debe(sorted(resumen[CONFIGS[1][0]]) == sorted(set(DE_AUDITORIA) - set(MITAD)), "a medias: salen los 6 que no están en la lista")
debe("llegada.confirmo_conto" in resumen[CONFIGS[2][0]] and "investigacion.vence" not in resumen[CONFIGS[2][0]],
     "en mal orden: «llegada.confirmo_conto» sigue saliendo por aquí (su línea del cierre diario todavía no existe); «investigacion.vence», no")
debe(resumen[CONFIGS[3][0]] == [] and resumen[CONFIGS[4][0]] == [], "con todos en la lista, o con la transición en false, no sale ninguno")

# ── 3. Lo que se dice al arrancar ───────────────────────────────────────────
print("\n3. La lista en mal orden se dice al arrancar")
tmp = Path(tempfile.mkdtemp(prefix="btransicion_par_"))
for f in par.carpeta.glob("*.json"):
    shutil.copy2(str(f), str(tmp / f.name))
debe(Parametros(tmp).transicion_incompleta() == [] and par.transicion_incompleta() == [], "con la lista vacía (como está hoy) no hay nada que decir")
malo = dict(ARCHIVO, auditoria_cubre=["llegada.confirmo_conto", "investigacion.vence"])
(tmp / "avisos.json").write_text(json.dumps(malo, ensure_ascii=False), encoding="utf-8")
p2 = Parametros(tmp)
dicho = p2.transicion_incompleta()
debe(len(dicho) == 1 and "«llegada.confirmo_conto»" in dicho[0] and "«resumen.diario»" in dicho[0] and "lo sigue mandando este bot" in dicho[0],
     "nombra el aviso, el que falta y que lo sigue mandando este bot: %s" % (dicho[0][:110] if dicho else "—"))
debe(dicho[0] in p2.avisos(), "y sale entre los avisos del arranque y de la cola del WMS")
bueno = dict(ARCHIVO, auditoria_cubre=["resumen.diario", "llegada.confirmo_conto"])
(tmp / "avisos.json").write_text(json.dumps(bueno, ensure_ascii=False), encoding="utf-8")
debe(Parametros(tmp).transicion_incompleta() == [], "con resumen.diario en la lista ya no hay nada que decir")
shutil.rmtree(tmp, ignore_errors=True)
shutil.rmtree(CARPETA, ignore_errors=True)

if fallas:
    print("\nBANCO DE LA TRANSICIÓN (servicio): %d falla(s)" % len(fallas))
    for f in fallas:
        print("  - " + f)
    sys.exit(1)
print("\nBANCO DE LA TRANSICIÓN (servicio): todo en orden")
