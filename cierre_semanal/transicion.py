# -*- coding: utf-8 -*-
"""
transicion.py - La transicion aviso por aviso, del lado del cierre (etapa 6, F6; plan, seccion 7).

EL PROBLEMA

    El servicio de recepcion tiene once avisos «de auditoria» (bot: auditoria en turnos/parametros/avisos.json). Mientras dura
    la transicion le llegan al Admin por el bot de recepcion, con «(auditoria)» delante. El bot de auditoria (este cierre) trae el
    relevo de cada uno. Con los dos prendidos, el mismo hecho saldria por los dos bots; y si se apaga uno antes de prender el
    otro, no saldria por ninguno.

LA REGLA (una sola, para los dos lados)

    El relevo de un aviso sale por el bot de auditoria SOLO cuando el servicio deja de mandar ese aviso.

    El servicio lo manda mientras transicion_auditoria este en true y el aviso no este cubierto. Cubierto: esta en
    auditoria_cubre y, si su relevo sale dentro de otro (cubre_con: la linea de una regla en el cierre diario, que es el
    relevo de resumen.diario), ese otro tambien esta. Del lado del servicio la regla es turnos/eventos.sale_por_el_servicio();
    aqui, servicio_manda(). banco_transicion.py compara las dos y corre el mismo dia con la transicion en true, en false y a
    medias: para cada aviso sale exactamente un mensaje por exactamente un bot, o una linea en el cierre diario.

UNA SOLA LISTA

    La lista es la del servicio: turnos/parametros/avisos.json (la misma carpeta de donde el cierre ya lee los feriados,
    RECEPCION_PARAMETROS_DIR). No hay una copia en el cierre que se pueda desfasar. Si el archivo no se puede leer, el bot
    de auditoria retiene todo lo que tiene relevo (para no duplicar) y lo dice.

COMO SE ENCIENDE (un aviso a la vez)

    1. Con el bot de auditoria prendido (auditoria.bot_activo = 1), agregar el aviso a auditoria_cubre en avisos.json.
       Primero resumen.diario: es el cierre diario, donde salen las lineas de R23, R24 y R26.
    2. Desde ese momento el servicio lo registra y no lo manda, y el bot de auditoria manda su relevo. No hace falta
       reiniciar nada: los dos releen el archivo.
    3. Cuando la lista tenga los once, transicion_auditoria pasa a false.

EL RELEVO DE CADA AVISO

    mensaje   el tipo de mensaje del bot (bot_auditoria.candidatos y sus informes)
    regla     la bandera de esa regla (y, con tipo, solo ese tipo de hallazgo): su mensaje al Admin si es critica, y su
              linea en el cierre diario de control
"""
import json
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PARAMETROS_RECEPCION = Path(os.getenv("RECEPCION_PARAMETROS_DIR", str(RAIZ / "turnos" / "parametros")))

AVISOS = {
    "diferencia.decidir":         {"mensaje": ("diferencias",), "relevo": "«Diferencias por decidir», una por recepción (Admin)"},
    "ajuste.aprobar":             {"mensaje": ("ajuste", "ajuste_recuerda"), "relevo": "«Aprobar ajuste» y su recordatorio (Gerencial)"},
    "ajuste.referencia":          {"regla": (("R20", None),), "relevo": "R20, ajuste sin referencia (bandera al Admin)"},
    "investigacion.asignada":     {"mensaje": ("investigacion",), "relevo": "«Investigación · vence dd/mm» (Admin)"},
    "investigacion.vence":        {"mensaje": ("investigacion_vence",), "regla": (("R19", None),), "relevo": "«Vence mañana» y R19, investigación vencida (Admin)"},
    "diferencia.menor_acumulada": {"regla": (("R26", None),), "relevo": "R26, en el cierre diario de control"},
    "entrada.pendiente":          {"mensaje": ("entrada",), "regla": (("R04", "ENTRADA PENDIENTE"), ("R04", "ENTRADA PENDIENTE, VENCIDA")),
                                   "relevo": "La tarea diaria de Compras y R04, entrada pendiente y vencida (Admin)"},
    "resumen.diario":             {"mensaje": ("cierre_control",), "relevo": "El cierre diario de control (Admin)"},
    "conteo.corregido":           {"regla": (("R17", None),), "relevo": "R17, conteo corregido (bandera al Admin)"},
    "conduce.sin_firma":          {"regla": (("R24", None),), "relevo": "R24, en el cierre diario de control"},
    "llegada.confirmo_conto":     {"regla": (("R23", None),), "relevo": "R23, en el cierre diario de control"},
}


def leer(carpeta=None):
    """
    Lo que dice avisos.json del servicio: {transicion, cubre: frozenset, cubre_con: {aviso: otro}, de_auditoria: [avisos con
    bot auditoria], error}. Si no se puede leer: transicion en true y nada cubierto (el bot de auditoria retiene todo lo que
    tiene relevo, para no duplicar) y `error` dice por que. Nunca lanza.
    """
    ruta = Path(carpeta or PARAMETROS_RECEPCION) / "avisos.json"
    try:
        a = json.loads(ruta.read_text(encoding="utf-8"))
        if not isinstance(a, dict):
            raise ValueError("no es un objeto")
    except (OSError, ValueError) as e:
        return {"transicion": True, "cubre": frozenset(), "cubre_con": {}, "de_auditoria": [], "error": "%s no se pudo leer: %s" % (ruta.name, str(e)[:120])}
    eventos = a.get("eventos") if isinstance(a.get("eventos"), dict) else {}
    cubre = a.get("auditoria_cubre")
    return {"transicion": bool(a.get("transicion_auditoria", False)),
            "cubre": frozenset(str(x) for x in cubre) if isinstance(cubre, list) else frozenset(),
            "cubre_con": {t: str(v["cubre_con"]) for t, v in eventos.items() if isinstance(v, dict) and v.get("cubre_con")},
            "de_auditoria": sorted(t for t, v in eventos.items() if isinstance(v, dict) and v.get("bot") == "auditoria"),
            "error": None}


def config(transicion, cubre=(), cubre_con=None):
    """Una configuracion armada a mano (los bancos), con la misma forma que leer()."""
    return {"transicion": bool(transicion), "cubre": frozenset(cubre), "cubre_con": dict(cubre_con or {}), "de_auditoria": sorted(AVISOS), "error": None}


def cubierto(aviso, cfg):
    con = cfg["cubre_con"].get(aviso)
    return aviso in cfg["cubre"] and (not con or con in cfg["cubre"])


def servicio_manda(aviso, cfg):
    """¿El bot de recepcion todavia manda este aviso? La misma regla que turnos/eventos.sale_por_el_servicio (por Telegram)."""
    return bool(cfg["transicion"]) and not cubierto(aviso, cfg)


def avisos_de(tipo, regla=None, tipo_h=None):
    """Los avisos del servicio que este mensaje releva: por su tipo y, si es la bandera de un hallazgo, por su regla (y tipo)."""
    out = []
    for aviso, d in AVISOS.items():
        if tipo in d.get("mensaje", ()):
            out.append(aviso)
        elif tipo == "bandera" and any(r == regla and (t is None or t == tipo_h) for r, t in d.get("regla", ())):
            out.append(aviso)
    return out


def retenido(candidato, cfg):
    """
    El aviso del servicio por el que este mensaje del bot de auditoria NO sale todavia (el bot de recepcion lo sigue mandando),
    o None si puede salir. Lo que no releva a ningun aviso del servicio (R16, R18, el cierre de recepcion a gerencia, la semana,
    el mes...) sale siempre.
    """
    for aviso in avisos_de(candidato.get("tipo"), candidato.get("regla"), candidato.get("tipo_h")):
        if servicio_manda(aviso, cfg):
            return aviso
    return None


def reglas_retenidas(cfg):
    """[(regla, tipo de hallazgo o None, aviso)]: las reglas cuya linea NO va todavia en el cierre diario de control."""
    return [(r, t, aviso) for aviso, d in AVISOS.items() if servicio_manda(aviso, cfg) for r, t in d.get("regla", ())]


def fuera(regla, tipo_h, retenidas):
    """El aviso por el que un hallazgo de esa regla queda fuera del cierre diario de control, o None."""
    for r, t, aviso in retenidas or ():
        if r == regla and (t is None or t == tipo_h):
            return aviso
    return None


def resumen(cfg):
    """Dos renglones para el registro de la vuelta: quien manda que, hoy."""
    if cfg.get("error"):
        return ["AVISO: %s. El bot de auditoría retiene todo lo que tiene relevo en el bot de recepción, para no duplicar." % cfg["error"]]
    suyos = [a for a in AVISOS if servicio_manda(a, cfg)]
    lineas = ["transición: el bot de recepción todavía manda %d de %d avisos de auditoría%s" % (len(suyos), len(AVISOS), (": " + ", ".join(suyos)) if suyos else "")]
    mal = sorted(a for a in cfg["cubre"] if a in AVISOS and not cubierto(a, cfg))
    if mal:
        lineas.append("AVISO: %s está en auditoria_cubre pero su línea sale en el cierre diario: falta resumen.diario en la lista. Lo sigue mandando el bot de recepción."
                      % ", ".join(mal))
    return lineas
