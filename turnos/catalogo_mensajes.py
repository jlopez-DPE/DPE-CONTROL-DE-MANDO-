# -*- coding: utf-8 -*-
"""
catalogo_mensajes.py - Genera planificacion/etapa-05/catalogo-mensajes.md desde mensajes.py (los textos, con datos de ejemplo) y
parametros/avisos.json (a quién, sonido, recordatorio, escalamiento, canales), por rol (etapa 5, E8; plan 12).

    turnos\\.venv\\Scripts\\python turnos\\catalogo_mensajes.py            escribe el catálogo
    turnos\\.venv\\Scripts\\python turnos\\catalogo_mensajes.py --ver      lo imprime sin escribir
"""
import json
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import mensajes as M                     # noqa: E402
from almacen import TZ                   # noqa: E402
from eventos import componer             # noqa: E402

SALIDA = AQUI.parent / "planificacion" / "etapa-05" / "catalogo-mensajes.md"
AVISOS = json.loads((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"))
EVENTOS = AVISOS["eventos"]
POR_OMISION = AVISOS.get("por_omision") or {}

H = lambda h, m: datetime(2026, 11, 3, h, m, tzinfo=TZ)      # noqa: E731
REC = {"rec_id": "REC-20261103-0915-001", "proveedor_nombre": "PLASTIFAR SA", "factura": "A-1023", "recibida_en": H(10, 30)}
TURNO = {"numero": 3, "llegada": "2026-11-03T09:10:00-04:00", "factura": "A-1023", "proveedor_nombre": "PLASTIFAR SA", "ocs_declaradas": ["10102401"], "estimacion": {}}
VIAJE = {"proveedor_nombre": "PLASTIFAR SA", "llegada_estimada": H(9, 5), "avisado_en": H(8, 30)}
CONTEO = {"proveedor_nombre": "PLASTIFAR SA"}

# (rol, número en el prompt, evento, el mensaje, los botones y la nota)
CATALOGO = [
    ("Operativo (el almacén)", "1", "viaje.en_camino", M.contar_antes(CONTEO, 3, VIAJE), "Contar ahora · Ver", "Solo cuando hay conteo provisional que tomar (D11)."),
    ("Operativo (el almacén)", "2", "turno.nuevo", M.atender(TURNO), "Atender", "Suena solo cuando le toca (muelle libre y nadie delante); al liberarse el muelle vuelve a salir con sonido."),
    ("Operativo (el almacén)", "3", "conteo.asignar", M.contar_estante(REC, 3, 3), "Tomar", "Lo pide quien atendió («Avisar al equipo»); a todos menos a quien lo pidió."),
    ("Operativo (el almacén)", "4", "llegada.lista", M.contar_llegada(REC, 3, 3), "Contar la llegada", "Cuando el estante terminó; no a quien lo contó (está en la mini app)."),
    ("Operativo (el almacén)", "5", "llegada.confirmar", M.confirmar_llegada(REC, "Otto", 3), "Confirmar", "A los encargados, cuando quien contó la llegada no puede confirmarla."),
    ("Operativo (el almacén)", "6", "salida.pendiente", M.camion_salio(REC, H(10, 30)), "Salió", "30 minutos después de recibir sin salida, solo al encargado que confirmó esa llegada (06/11; si ya no tiene vínculo activo, a los demás encargados); se cierra con la salida (mini app, bot o QR)."),
    ("Operativo (el almacén)", "7", "conteo.recuento", M.recontar(CONTEO, REC, 1, "Otto"), "Tomar", "No lo recibe quien contó el estante."),
    ("Operativo (el almacén)", "8", "diferencias.aviso", M.diferencias(REC, ["VASO #7", "BANDEJA #1"]), "—", "Uno por recepción; se cierra cuando se deciden todas en el WMS."),
    ("Operativo (el almacén)", "9", "jornada.manana", M.manana("101", 2, 1, 0), "—", "A las 9:45 en días hábiles."),
    ("Operativo (el almacén)", "10", "jornada.cierre", M.cierre([{"proveedor_nombre": "PLASTIFAR SA", "numero": 5}, {"empresa_texto": "Camión de hielo", "numero": 6}]), "Cancelar turnos · Ver", "A la hora de cierre del almacén, si quedan turnos en espera; se cierra solo cuando la cola queda vacía."),
    ("Operativo (el almacén)", "11", "devolucion.pendiente", M.devolver(REC, {"descripcion": "CUCHARA SOPERA", "master_id": "5000"}), "Ver", "04/11: a los encargados, cuando Compras rechaza un no esperado de una REC ya recibida y el camión sigue en el patio: el conduce lo hace el encargado en la ficha."),
    ("Operativo (el almacén)", "", "no_esperado.retenido", M.sin_oc_retenido(REC, ["CUCHARA SOPERA"]), "Ver", "07/11: el camión salió con lo sin OC todavía sin decidir: al encargado que confirmó (o a quien contó, si confirmó por ausencia), sin sonido."),
    ("Operativo (el almacén)", "", "llegada.confirmar_ausencia", M.confirmar_por_ausencia(REC, 3), "Confirmar", "07/11: a quien contó la llegada, si ningún encargado la confirmó en 40 min (llegada.confirmar.ausencia_min). Con los encargados marcados ausentes no sale: pasa directo a la confirmación."),
    ("Operativo (el almacén)", "", "conduce.testigo", M.testigo_sin_firma(REC, "Pedro"), "Confirmo", "07/11: el chofer se negó a firmar el conduce: al testigo del equipo que eligió quien confirmó; hasta que toque «Confirmo», la entrega queda sin firma, con el testigo pendiente."),
    ("Compras y Contabilidad (la oficina)", "", "etapa.en_camino", M.etapa_en_camino(VIAJE, ["10102401"], "101"), "Ver", "La primera de las cinco etapas (viene de camino, llegó, contando, recibiendo, finalizada): siempre que un chofer avisa con el QR de la OC (D11), aunque no haya nada que contar antes. Sin correo."),
    ("Compras y Contabilidad (la oficina)", "", "etapa.llego", M.etapa_llego(TURNO, "101"), "Ver", "También por correo, con la foto de la factura adjunta."),
    ("Compras y Contabilidad (la oficina)", "", "etapa.contando", M.etapa_contando(REC, 3), "Ver", "Una vez por recepción."),
    ("Compras y Contabilidad (la oficina)", "", "etapa.recibiendo", M.etapa_recibiendo(REC), "Ver", "Al guardar la primera línea de la llegada."),
    ("Compras y Contabilidad (la oficina)", "", "etapa.finalizada", M.etapa_finalizada(REC, "incompleta", 2), "Ver", "También por correo: la REC para la Referencia, RD$ a precio de la OC, fotos y conduce adjuntos."),
    ("Compras y Contabilidad (la oficina)", "", "etapa.finalizada", M.etapa_finalizada(REC, "incompleta", 2, testigo_sin_firma="Ana"), "Ver", "07/11: cuando el chofer se negó a firmar el conduce (también en el correo de cierre)."),
    ("Compras y Contabilidad (la oficina)", "", "etapa.excepcion", M.etapa_no_llego(VIAJE), "Ver", "Solo Compras. También «rechazado sin OC» y «turno cancelado al cierre»:"),
    ("Compras y Contabilidad (la oficina)", "", "etapa.excepcion", M.etapa_rechazado(TURNO, "Trae mercancía sin OC"), "Ver", ""),
    ("Compras y Contabilidad (la oficina)", "", "etapa.excepcion", M.etapa_cancelado_cierre(TURNO), "Ver", ""),
    ("Compras y Contabilidad (la oficina)", "", "no_esperado.autorizar", M.no_esperado(REC, {"descripcion": "CUCHARA SOPERA", "master_id": "5000"}), "Autorizar · Rechazar", "Solo Compras. «Rechazar» va sin nota (D4) y el servicio emite el conduce de devolución."),
    ("Compras y Contabilidad (la oficina)", "", "no_esperado.autorizar", M.no_esperado(REC, {"descripcion": "CUCHARA SOPERA", "master_id": "5000"}, en_patio=True), "Autorizar · Rechazar", "07/11: con el camión todavía en el patio, el recordatorio sale a los 15 min (recordar_patio_min), no a las 4 h; al salir el camión vuelve el plazo normal."),
    ("Compras y Contabilidad (la oficina)", "", "conduce.devolucion", M.conduce(REC, 2, "Avería en el transporte, No esperado rechazado por Compras", "DEV-101-000123"), "Ver", "Sale como documento (el PDF) al encargado que confirmó la llegada (06/11; sin vínculo activo, a los demás encargados), a Compras y a quien lo crea."),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "diferencia.decidir", M.decidir(REC, "VASO #7 −5 UNIDAD · RD$ 242"), "Decidir", "Se decide en el WMS (solo la función auditor; el almacén no ve montos)."),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "conteo.corregido", M.conteo_corregido(REC, 1, "Error al teclear"), "Ver", "05/11: bandera alta, al confirmar una llegada que se reabrió y cambió después de ver lo esperado; el expediente muestra el original y el corregido de cada línea."),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "conduce.sin_firma", M.sin_firma_aud(REC, "Ana"), "Ver", "07/11: el conduce quedó sin firma, con testigo."),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "llegada.confirmo_conto", M.confirmo_conto_aud(REC, "Otto", "sin_respuesta"), "Ver", "07/11: la llegada la confirmó quien la contó, por ausencia de los encargados (marcados ausentes, o sin respuesta en 40 min)."),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "ajuste.aprobar", M.aprobar(REC, 4800, "VASO #7 −5 UNIDAD", "Entrada sin registrar"), "Ver", "Se aprueba en el WMS."),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "ajuste.referencia", M.referencia(REC, "VASO #7 −5 UNIDAD"), "Ver", ""),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "investigacion.asignada", M.investigacion(REC, "VASO #7 −5 UNIDAD", H(11, 5)), "Ver", ""),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "investigacion.vence", M.vence(REC, "VASO #7 −5 UNIDAD", "previo", H(11, 5)), "Ver", "El día antes y al vencer:"),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "investigacion.vence", M.vence(REC, "VASO #7 −5 UNIDAD", "vencida", H(11, 5)), "Ver", ""),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "diferencia.menor_acumulada", M.menor_acumulada("101", "1652", "VASO #7", 1230, 30), "—", ""),
    ("Admin / auditor (decide las diferencias e investiga en el WMS; en la transición, lo de auditoría le llega al ADMIN con «(auditoría)»)", "", "entrada.pendiente", M.entrada_pendiente(REC, 2), "Ver REC", "A Compras cuando pase al bot de auditoría; hoy, al ADMIN."),
    ("Las líneas grises (lo que queda en el chat de quien actuó)", "", "—", {"texto": M.hecho("Lo tomó usted", H(9, 20))}, "—", "El mensaje de quien actuó se edita a esto; los de los demás se borran (D2)."),
    ("Las líneas grises (lo que queda en el chat de quien actuó)", "", "—", {"texto": M.hecho_por("Lo tomó", "Otto", H(9, 20))}, "—", ""),
    ("Las líneas grises (lo que queda en el chat de quien actuó)", "", "—", {"texto": "✓ Atendido."}, "—", "Cuando un aviso se retira sin edición propia (o al arrancar, lo de avisos que ya no existen)."),
    ("Las líneas grises (lo que queda en el chat de quien actuó)", "", "—", {"texto": "↓ Este aviso sigue más abajo."}, "—", "Lo que deja el recordatorio o el escalamiento si Telegram no permite borrar."),
]


def _quien(p):
    partes = []
    for k in ("rol", "roles"):
        v = p.get(k)
        if v:
            partes += [v] if isinstance(v, str) else list(v)
    for k in ("funcion", "funciones"):
        v = p.get(k)
        if v:
            partes += [("función " + x) for x in ([v] if isinstance(v, str) else list(v))]
    return ", ".join(partes) or "(lo dice el código)"


def _plazos(e):
    cfg = dict(POR_OMISION)
    cfg.update(EVENTOS.get(e) or {})
    if e not in EVENTOS:
        return None
    return cfg


def _md(texto):
    return texto.replace("<b>", "**").replace("</b>", "**").replace("<code>", "`").replace("</code>", "`").replace("\n", "<br>").replace("|", "\\|")


def armar():
    lineas = ["# Catálogo de mensajes del bot de recepción (etapa 5 · generado el %s por `turnos/catalogo_mensajes.py`)" % datetime.now(TZ).strftime("%d/%m/%Y %H:%M"), "",
              "Cada mensaje tiene dos líneas: qué hacer o qué pasó (con el proveedor) y el contexto. El almacén va al final de la línea 2 solo para quien no tiene exactamente esa puerta. "
              "Al atender, el mensaje de quien actuó se edita a una línea gris y los de los demás se borran; el recordatorio reemplaza al anterior; el escalamiento sale con sonido. "
              "A quién, el sonido y los plazos salen de `turnos/parametros/avisos.json`; los textos, de `turnos/mensajes.py` (aquí con datos de ejemplo).", ""]
    actual = None
    for rol, numero, evento, msg, botones, nota in CATALOGO:
        if rol != actual:
            actual = rol
            lineas += ["", "## " + rol, "", "| Nº | Evento | Texto en Telegram | A quién | Sonido | Recordatorio | Escalamiento | Canales | Botones | Nota |", "|---|---|---|---|---|---|---|---|---|---|"]
        cfg = _plazos(evento)
        if cfg is None:
            quien, suena, rec_, esc, canales = "—", "—", "—", "—", "—"
        else:
            quien = _quien(cfg.get("para") or {})
            if cfg.get("bot") == "auditoria":       # 05/11: Admin y auditor son un solo rol en la documentación
                quien = "Admin / auditor" if quien in ("función auditor", "(lo dice el código)") else "Admin / auditor (transición) · después: " + quien
            suena = "sí" if cfg.get("suena", True) else "no"
            rec_ = ("%d min" % cfg["recordar_min"]) if cfg.get("recordar_min") else "—"
            if cfg.get("escalar_habiles_h"):
                esc = "%g h hábiles → %s" % (cfg["escalar_habiles_h"], _quien(cfg.get("escalar_a") or {}))
            elif cfg.get("escalar_min"):
                esc = "%d min → %s" % (cfg["escalar_min"], _quien(cfg.get("escalar_a") or {}))
            else:
                esc = "—"
            canales = ", ".join(cfg.get("canales") or ["telegram"])
            if cfg.get("informativo"):
                nota = ("informativo (se cierra solo). " + nota).strip()
        texto = componer(msg, con_almacen=False, prefijo="(auditoría) " if (cfg or {}).get("bot") == "auditoria" else "")
        lineas.append("| %s | `%s` | %s | %s | %s | %s | %s | %s | %s | %s |" % (numero or "", evento, _md(texto), quien, suena, rec_, esc, canales, botones, nota))
    faltan = sorted(set(EVENTOS) - {c[2] for c in CATALOGO})
    lineas += ["", "## Eventos de `avisos.json` sin texto propio aquí", "", ("- " + "\n- ".join("`%s`" % e for e in faltan)) if faltan else "Ninguno: todos los eventos de `avisos.json` tienen su texto en este catálogo.", ""]
    return "\n".join(lineas)


if __name__ == "__main__":
    texto = armar()
    if "--ver" in sys.argv:
        print(texto)
    else:
        SALIDA.write_text(texto, encoding="utf-8")
        print("escrito:", SALIDA, "(%d mensajes)" % len(CATALOGO))
