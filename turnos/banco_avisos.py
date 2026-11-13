# -*- coding: utf-8 -*-
"""
banco_avisos.py - Etapa 5 (E0): el motor de avisos por rol. El catálogo entero de avisos.json (a quién, si suena, recordatorio,
escalamiento, canales, informativo), las dos líneas por destinatario, el borrado en los demás chats al atender (y la edición gris
cuando Telegram no deja), el recordatorio que reemplaza al anterior, el escalamiento con sonido, la supresión de quien viene de la
mini app, «le toca» (reemitir), las horas hábiles, los adjuntos (documento por Telegram, archivos en el correo), la transición al
bot de auditoría, el resumen diario y el flujo de n8n.

    turnos\\.venv\\Scripts\\python turnos\\banco_avisos.py
"""
import json
import subprocess
import shutil
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import mensajes as M                                          # noqa: E402
import resumen as RS                                          # noqa: E402
from almacen import TZ, Almacen                               # noqa: E402
from base_sql import base_de_pruebas, preparar_esquema, version_esquema   # noqa: E402
from eventos import TEXTO_REEMPLAZADO, TEXTO_RETIRADO, Avisador, componer, sumar_horas_habiles   # noqa: E402
from parametros import Parametros                             # noqa: E402
from repositorio_av import RepoAvisos                         # noqa: E402
from repositorio_id import RepoIdentidad                      # noqa: E402
from repositorio_rec import RepoRecepcion                     # noqa: E402
from salidas import Adjuntos, SalidaDesarrollo                # noqa: E402
from telegram_api import TelegramAPI                          # noqa: E402
from telegram_falso import TelegramFalso                      # noqa: E402

fallas = []


def debe(cond, msg):
    print(("  ok  " if cond else "  FALLO: ") + msg)
    if not cond:
        fallas.append(msg)


class Reloj:
    def __init__(self, t=None):
        self.t = t or datetime(2026, 11, 2, 10, 0, 0, tzinfo=TZ)     # lunes

    def __call__(self):
        return self.t

    def mas(self, **kw):
        self.t += timedelta(**kw)


USUARIOS = [{"id": "1", "nombre": "Admin", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True},
            {"id": "6", "nombre": "Santa", "almacenes": "101,102", "rol": "ALMACEN", "activo": True},
            {"id": "7", "nombre": "Pedro", "almacenes": "101,102", "rol": "ALMACEN", "activo": True},
            {"id": "8", "nombre": "Ana", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "ana@x"},
            {"id": "9", "nombre": "Carla", "almacenes": "101,202", "rol": "COMPRAS", "activo": True, "correo": "carla@x"},
            {"id": "10", "nombre": "Rosa", "almacenes": "101,202,203", "rol": "GERENCIA", "activo": True},
            {"id": "11", "nombre": "Luis", "almacenes": "203", "rol": "ALMACEN", "activo": True},
            {"id": "12", "nombre": "Marta", "almacenes": "", "rol": "FINANZAS", "activo": True, "correo": "marta@x"},
            {"id": "13", "nombre": "Otto", "almacenes": "101", "rol": "ALMACEN", "activo": True, "correo": "otto@x"},
            {"id": "14", "nombre": "Josefa", "almacenes": "", "rol": "", "activo": True, "correo": "josefa@x"},
            {"id": "15", "nombre": "Auditora", "almacenes": "101,202,203", "rol": "ADMIN", "activo": True}]     # 06/11: el auditor, aparte del almacén (sin Telegram: trabaja en el WMS)
TELEGRAM = {"1": 1001, "6": 6006, "7": 5551, "8": 8008, "9": 9009, "10": 1010, "11": 1111, "13": 1313, "14": 1414}
CHAT = {u: str(t) for u, t in TELEGRAM.items()}
ALM101, ENC, OFI_TG, OFI_CORREO = {"6", "7", "8", "13"}, {"6", "7"}, {"9", "14"}, {"9", "12", "14"}

par = Parametros(None)                       # los parámetros reales: avisos.json, almacenes.json, conteos.json
base = base_de_pruebas("bavisos")
hechos = preparar_esquema(base, reiniciar=True)
debe("015_etapa5.sql" in hechos and "015_etapa5.sql" in version_esquema(base), "el 015 (suena, adjuntos, Llegada contada, documento, enlace del expediente) se aplica y queda anotado")
reloj = Reloj()
alm = Almacen(base, reloj=reloj)
ids = RepoIdentidad(base, reloj=reloj)
rav = RepoAvisos(base, reloj=reloj)
rec = RepoRecepcion(base, reloj=reloj)
ids.guardar_usuarios(USUARIOS)
for u, tg_id in TELEGRAM.items():
    c = ids.crear_codigo(u, por="1")
    assert ids.canjear_codigo(c["codigo"], tg_id, USUARIOS[[x["id"] for x in USUARIOS].index(u)]["nombre"])[0] == "ok"
ids.asignar_funcion("6", "encargado", "101", por="1")
ids.asignar_funcion("7", "encargado", "101", por="1")
ids.asignar_funcion("15", "auditor", "", por="1")             # 06/11: Luis (ALMACEN del 203) ya no puede ser auditor
ids.asignar_funcion("10", "aprobador_ajustes", "", por="1")
ids.asignar_funcion("9", "compras", "", por="1")
ids.asignar_funcion("12", "contabilidad", "", por="1")
ids.asignar_funcion("14", "contabilidad", "", por="1")

CARPETA = AQUI / "datos" / "salida_pruebas_avisos"
for d in CARPETA.glob("*_adjuntos") if CARPETA.exists() else []:          # 04/11: también las carpetas de adjuntos de una vuelta anterior
    shutil.rmtree(d, ignore_errors=True)
for f in CARPETA.glob("*.html") if CARPETA.exists() else []:
    f.unlink()
TRANSICION = [True]
CFG_AVISOS = json.loads((par.carpeta / "avisos.json").read_text(encoding="utf-8"))


def config():
    return dict(par.avisos_config(), transicion_auditoria=TRANSICION[0])


def resolver(a):
    if a.get("id") == "doc1":
        return {"nombre": a.get("nombre"), "mime": "application/pdf", "datos": b"%PDF-1.4 conduce de prueba"}
    if a.get("id") == "foto1":
        return {"nombre": a.get("nombre"), "mime": "image/jpeg", "datos": b"\xff\xd8\xff foto de prueba"}
    return None


def por_clase(eid):
    d = {}
    for a in rav.avisos_de(eid):
        d.setdefault((a["clase"], a["canal"]), set()).add(a["destinatario_id"])
    return d


def chats(mensajes):
    return sorted({str(m["chat_id"]) for m in mensajes})


def vivos(tg, chat, desde):
    """Los mensajes vivos de ese chat con message_id mayor que `desde` (los de la prueba en curso)."""
    return [m for m in tg.vivos(chat) if int(m["message_id"]) > desde]


with TelegramFalso() as tg:
    api = TelegramAPI(tg.token, base_url=tg.url)
    salida = SalidaDesarrollo(api, CARPETA, adjuntos=Adjuntos(resolver, "http://x:8080"))
    av = Avisador(ids, rav, par.plazos_aviso, salida, puertas=["101", "202", "203"], calendario=par.calendario, config=config)

    # ── 1. las dos líneas ────────────────────────────────────────────────────
    print("1. Dos líneas por destinatario")
    m = M.contar_estante({"proveedor_nombre": "PLASTIFAR <SA>"}, 8, 3)
    debe(m == {"linea1": "Contar el estante de PLASTIFAR &lt;SA&gt;", "linea2": "8 productos · turno 3"}, "mensajes.py: línea 1 qué hacer con el proveedor (escapado), línea 2 el contexto (%s)" % m)
    debe(componer(m) == "<b>Contar el estante de PLASTIFAR &lt;SA&gt;</b>\n8 productos · turno 3", "componer: la línea 1 en negrita y la 2 debajo")
    debe(componer(m, con_almacen=True, almacen="101") == "<b>Contar el estante de PLASTIFAR &lt;SA&gt;</b>\n8 productos · turno 3 · almacén 101", "con almacén: va al final de la línea 2")
    debe(componer(m, prefijo="(auditoría) ", sufijo="sin atender hace 30 min").startswith("(auditoría) <b>") and componer(m, sufijo="x").endswith(" · x"), "prefijo delante de todo; sufijo al final de la línea 2")
    debe(componer("texto crudo") == "texto crudo" and componer({"texto": "<b>Resumen</b>\nlínea"}) == "<b>Resumen</b>\nlínea", "un str o {texto} salen tal cual (el resumen diario)")
    p_santa, p_admin, p_carla, p_marta = ids.perfil("6"), ids.perfil("1"), ids.perfil("9"), ids.perfil("12")
    debe(not av.muestra_almacen(p_santa, "101") and av.muestra_almacen(p_admin, "101") and av.muestra_almacen(p_carla, "101") and av.muestra_almacen(p_marta, "101"),
         "el almacén se le muestra a quien no tiene exactamente esa puerta: Santa (101,102 → una puerta) no; Admin (3), Carla (101,202: Compras por almacén desde el 04/11) y Marta (ninguna) sí")
    debe("almacén 101" not in av.texto_para(m, p_santa, "101") and av.texto_para(m, p_admin, "101").endswith("· almacén 101"), "texto_para arma el texto de cada persona")
    debe(M.atender({"numero": 3, "proveedor_nombre": "MEGAPLAX", "llegada": "2026-11-02T10:42:00-04:00", "ocs_declaradas": ["10102402"]}) == {"linea1": "Atender a MEGAPLAX", "linea2": "Turno 3 · llegó 10:42 · OC 10102402"}
         and M.atender({"numero": 4, "llegada": "2026-11-02T10:50:00-04:00", "sin_oc_declarada": True}, modo="wms")["linea2"] == "Turno 4 · llegó 10:50 · no dijo de dónde viene · dice no traer ninguna OC avisada · se atiende en la cola del WMS",
         "«Atender a»: proveedor, turno, hora, OC marcada; sin proveedor lo dice; en modo wms, dónde se atiende")
    debe(M.recontar({}, {"proveedor_nombre": "PLASTIFAR"}, 3, "Pedro") == {"linea1": "Recontar 3 productos de PLASTIFAR", "linea2": "contó Pedro"}
         and M.camion_salio({"proveedor_nombre": "X"}, "2026-11-02T11:05:00-04:00") == {"linea1": "¿Ya salió el camión de X?", "linea2": "recibido a las 11:05"}
         and M.diferencias({"proveedor_nombre": "X"}, ["A", "B", "C", "D", "E"])["linea2"] == "A, B, C y 2 más"
         and M.hecho("Lo tomó usted", "2026-11-02T10:45:00-04:00") == "✓ Lo tomó usted · 10:45",
         "recontar, ¿ya salió?, diferencias (3 nombres y «n más»), la línea gris")

    # ── 2. el catálogo entero con los plazos reales ──────────────────────────
    print("\n2. El catálogo de avisos.json: a quién, si suena, recordatorio, escalamiento, canales")
    ESPERADO = {
        "viaje.en_camino": (ALM101, True, 30, None, set(), False, ("telegram",)),
        "turno.nuevo": (ALM101, True, None, None, set(), False, ("telegram",)),
        "conteo.asignar": (ALM101, True, 10, 30, ENC, False, ("telegram",)),
        "llegada.lista": (ALM101, True, 20, 60, ENC, False, ("telegram",)),
        "llegada.confirmar": (ENC, True, 20, None, set(), False, ("telegram",)),
        "salida.pendiente": (ENC, False, None, None, set(), False, ("telegram",)),
        "conteo.recuento": (ALM101, False, None, "24h", ENC, False, ("telegram",)),
        "diferencias.aviso": (ALM101, False, None, None, set(), False, ("telegram",)),
        "jornada.manana": (ALM101, False, None, None, set(), True, ("telegram",)),
        "jornada.cierre": (ENC, True, None, None, set(), False, ("telegram",)),
        "etapa.en_camino": (OFI_TG, True, None, None, set(), True, ("telegram",)),
        "etapa.llego": (OFI_TG, True, None, None, set(), True, ("telegram", "correo")),
        "etapa.contando": (OFI_TG, True, None, None, set(), True, ("telegram",)),
        "etapa.recibiendo": (OFI_TG, True, None, None, set(), True, ("telegram",)),
        "etapa.finalizada": (OFI_TG, True, None, None, set(), True, ("telegram", "correo")),
        "etapa.excepcion": ({"9"}, True, None, None, set(), True, ("telegram",)),
        "no_esperado.autorizar": ({"9"}, True, 240, None, set(), False, ("telegram",)),
        "conduce.devolucion": (ENC | {"9"}, False, None, None, set(), True, ("telegram",)),
        "devolucion.pendiente": (ENC, True, None, None, set(), False, ("telegram",)),        # 04/11: Compras rechazó tarde; el conduce lo hace el encargado
        "no_esperado.retenido": (ENC, False, None, None, set(), True, ("telegram",)),         # 07/11: el camión salió con lo sin OC sin decidir (va al que confirmó)
    }
    recepcion = {t for t, e in CFG_AVISOS["eventos"].items() if e.get("bot", "recepcion") == "recepcion" and not e.get("_nota")}
    debe(recepcion == set(ESPERADO), "avisos.json tiene los 20 eventos del bot de recepción (los 18 del plan, «Devolver» del 04/11 y «retenido» del 07/11; los que van a una persona llevan _nota) (faltan %s; sobran %s)" % (sorted(set(ESPERADO) - recepcion), sorted(recepcion - set(ESPERADO))))
    cal101 = par.calendario("101")
    for tipo, (gente, suena, rec_min, esc, escalados, informativo, canales) in ESPERADO.items():
        reloj.t = datetime(2026, 11, 2, 10, 0, 0, tzinfo=TZ)
        t0 = reloj.t
        marca = tg._message_id
        eid, n = av.emitir(tipo, "x", tipo + "-1", almacen="101", texto={"linea1": "Prueba de " + tipo, "linea2": "contexto"},
                           botones=[{"texto": "Ver", "accion": "nada", "datos": ""}])
        pc = por_clase(eid)
        avisos = rav.avisos_de(eid)
        ok_dest = pc.get(("aviso", "telegram"), set()) == gente and n == len(gente) + (len(OFI_CORREO) if "correo" in canales else 0)
        ok_correo = pc.get(("aviso", "correo"), set()) == (OFI_CORREO if "correo" in canales else set())
        ok_suena = all(a["suena"] == suena for a in avisos if a["clase"] == "aviso") and all(a["suena"] for a in avisos if a["clase"] in ("recordatorio", "escalamiento"))
        ok_rec = pc.get(("recordatorio", "telegram"), set()) == (gente if rec_min else set())
        ok_esc = pc.get(("escalamiento", "telegram"), set()) == escalados
        cuando = (t0 + timedelta(minutes=esc)) if isinstance(esc, int) else (sumar_horas_habiles(t0, 24, cal101) if esc == "24h" else None)
        ok_horas = all(a["programado_para"] == t0 + timedelta(minutes=rec_min) for a in avisos if a["clase"] == "recordatorio") and \
            all(a["programado_para"] == cuando for a in avisos if a["clase"] == "escalamiento")
        ok_texto = all(a["texto"] == "<b>Prueba de %s</b>\ncontexto%s" % (tipo, "" if a["destinatario_id"] in ("6", "7", "8", "13") else " · almacén 101") for a in avisos if a["clase"] == "aviso")
        debe(ok_dest and ok_correo and ok_suena and ok_rec and ok_esc and ok_horas and ok_texto,
             "%s → %s%s%s%s%s" % (tipo, sorted(gente), " (+ correo a %s)" % sorted(OFI_CORREO) if "correo" in canales else "", "" if suena else ", sin sonido",
                                 (", recordatorio a los %d min" % rec_min) if rec_min else "",
                                 (", escala a %s %s" % (sorted(escalados), ("a los %d min" % esc) if isinstance(esc, int) else "a las 24 h hábiles")) if escalados else ""))
        antes = len(tg.enviados)
        r = av.despachar()
        nuevos = tg.enviados[antes:]
        debe(r["enviados"] == n and chats(nuevos) == sorted(CHAT[u] for u in gente) and all(m["disable_notification"] == (not suena) for m in nuevos),
             "  sale un mensaje por persona (%d) %s" % (r["enviados"], "sin sonido" if not suena else "con sonido"))
        if rec_min:
            reloj.mas(minutes=rec_min + 1)
            antes = len(tg.enviados)
            r = av.despachar()
            debe(r["enviados"] == len(gente) and all(len(vivos(tg, CHAT[u], marca)) == 1 for u in gente),
                 "  a los %d min el recordatorio borra el anterior y lo manda de nuevo: un solo mensaje vivo por chat" % rec_min)
        if escalados:
            reloj.t = cuando + timedelta(minutes=1)
            antes = len(tg.enviados)
            r = av.despachar()
            nuevos = tg.enviados[antes:]
            debe(r["enviados"] == len(escalados) and chats(nuevos) == sorted(CHAT[u] for u in escalados) and all(not m["disable_notification"] for m in nuevos)
                 and all(m["text"].endswith("sin atender hace %s" % (("%d min" % esc) if isinstance(esc, int) else "24 h hábiles")) for m in nuevos)
                 and all(len(vivos(tg, CHAT[u], marca)) == 1 for u in escalados),
                 "  el escalamiento llega a %s con sonido y la etiqueta, y les reemplaza el mensaje que tenían" % sorted(escalados))
        if informativo:
            e = rav.evento(eid)
            debe(e["atendido_en"] is not None and e["atendido_con"] == "informativo" and not rav.pendientes_del_evento(eid), "  informativo: se cerró solo cuando salió")
        else:
            quien = sorted(gente)[0]
            estado = av.atender(eid, por=quien, accion="nada", edicion="✓ Hecho por usted · 10:00")
            nb, ne = len(tg.borrados), len(tg.editados)
            r = av.despachar()
            debe(estado == "ok" and r["editados"] == 1 and r["borrados"] == len([u for u in (gente | escalados) if u != quien]) and tg.editados[-1]["text"] == "✓ Hecho por usted · 10:00"
                 and all(len(vivos(tg, CHAT[u], marca)) == 0 for u in (gente | escalados) if u != quien) and len(vivos(tg, CHAT[quien], marca)) == 1,
                 "  al atender: el de quien actuó (%s) queda editado en gris; los demás se borran (%d)" % (quien, r["borrados"]))
        reloj.mas(days=4)
        debe(av.despachar()["enviados"] == 0, "  después no sale nada más")

    # ── 3. cuando Telegram no deja borrar ────────────────────────────────────
    print("\n3. Más de 48 h: el borrado se vuelve edición gris")
    reloj.t = datetime(2026, 11, 3, 9, 0, 0, tzinfo=TZ)
    eid, n = av.emitir("conteo.asignar", "conteo", "REC-X", almacen="101", texto=M.contar_estante({"proveedor_nombre": "PLASTIFAR"}, 5, 2), botones=[{"texto": "Tomar", "accion": "tomar", "datos": "REC-X"}])
    av.despachar()
    viejo = tg.ultimo_mensaje(CHAT["13"])["message_id"]
    tg.no_borrables.add(viejo)
    av.atender(eid, por="7", accion="tomar", edicion="✓ Lo tomó usted · 09:00")
    r = av.despachar()
    editado_otto = [e for e in tg.editados if str(e["chat_id"]) == CHAT["13"] and e["message_id"] == viejo]
    debe(r["borrados"] == 3 and len(editado_otto) == 1 and editado_otto[0]["text"] == "✓ Atendido por Pedro · 09:00" and editado_otto[0]["reply_markup"] == {"inline_keyboard": []}
         and rav.visibles(eid) == [],
         "Otto tenía el mensaje de más de 48 h: Telegram niega el borrado y queda la línea gris sin botones, que dice quién lo atendió (no «usted»: 04/11); los demás se borraron; ningún mensaje sigue vivo")
    tg.no_borrables.clear()

    # ── 4. la supresión de quien viene de la mini app ────────────────────────
    print("\n4. Quien acaba de hacer el paso anterior en la mini app no recibe el siguiente")
    eid, n = av.emitir("llegada.lista", "recepcion", "REC-Y", almacen="101", texto=M.contar_llegada({"proveedor_nombre": "PLASTIFAR"}, 5, 2), botones=[{"texto": "Contar", "accion": "llegada", "datos": "REC-Y"}], excluir=["6"])
    pc = por_clase(eid)
    debe(n == 3 and pc[("aviso", "telegram")] == {"7", "8", "13"} and pc[("recordatorio", "telegram")] == {"7", "8", "13"} and pc[("escalamiento", "telegram")] == {"6", "7"},
         "Santa terminó el conteo en la mini app: no recibe «Contar lo que baja», pero sí el escalamiento a los encargados si nadie lo toma")
    av.atender(eid, por="sistema", accion="prueba")
    av.despachar()

    # ── 5. «le toca»: reemitir con sonido ────────────────────────────────────
    print("\n5. «Atender» suena cuando le toca (reemitir)")
    marca = tg._message_id
    eid, n = av.emitir("turno.nuevo", "turno", "T-1", almacen="101", texto=M.atender({"numero": 5, "proveedor_nombre": "MEGAPLAX", "llegada": "2026-11-03T09:10:00-04:00"}),
                       botones=[{"texto": "Atender", "accion": "atender", "datos": "T-1"}], suena=False)
    antes = len(tg.enviados)
    av.despachar()
    silenciosos = tg.enviados[antes:]
    debe(n == 4 and all(m["disable_notification"] for m in silenciosos), "con el muelle ocupado el turno entra a la cola sin sonido (suena=False pisa el archivo)")
    reloj.mas(minutes=7)
    k = av.reemitir(eid, suena=True)
    antes = len(tg.enviados)
    r = av.despachar()
    nuevos = tg.enviados[antes:]
    debe(k == 4 and r["borrados"] == 4 and r["enviados"] == 4 and all(not m["disable_notification"] for m in nuevos) and all(len(vivos(tg, CHAT[u], marca)) == 1 for u in ALM101)
         and nuevos[0]["text"] == silenciosos[0]["text"] and tg.botones_de(nuevos[0]) == ["atender:T-1"],
         "al liberarse el muelle, el mismo mensaje vuelve a salir abajo con sonido y con su botón; el silencioso se borró")
    av.atender(eid, por="7", accion="atender", edicion="✓ Lo atiende usted · 09:17")
    av.despachar()
    debe(av.reemitir(eid) == 0, "un evento ya atendido no se reemite")

    # ── 6. horas hábiles ─────────────────────────────────────────────────────
    print("\n6. Horas hábiles (sábado, domingo y feriados no cuentan)")
    viernes = datetime(2026, 11, 6, 11, 0, tzinfo=TZ)
    debe(sumar_horas_habiles(viernes, 24, cal101) == datetime(2026, 11, 10, 11, 0, tzinfo=TZ), "viernes 06/11 11:00 + 24 h hábiles = martes 10/11 11:00 (el lunes 09/11 es feriado)")
    debe(sumar_horas_habiles(datetime(2026, 11, 3, 15, 0, tzinfo=TZ), 24, cal101) == datetime(2026, 11, 4, 15, 0, tzinfo=TZ), "martes 15:00 + 24 h = miércoles 15:00")
    debe(sumar_horas_habiles(datetime(2026, 11, 7, 9, 0, tzinfo=TZ), 2, cal101) == datetime(2026, 11, 10, 2, 0, tzinfo=TZ), "un sábado a las 9:00 + 2 h: empieza a contar el martes a las 00:00 → 02:00")
    debe(sumar_horas_habiles(viernes, 24, None) == viernes + timedelta(hours=24), "sin calendario, horas corridas")

    # ── 7. adjuntos ──────────────────────────────────────────────────────────
    print("\n7. Adjuntos: documento por Telegram, archivos en el correo")
    eid, n = av.emitir("conduce.devolucion", "recepcion", "REC-Z", almacen="101", texto=M.conduce({"proveedor_nombre": "PLASTIFAR"}, 2),
                       adjuntos=[{"tipo": "documento", "id": "doc1", "rec_id": "REC-Z", "nombre": "conduce_REC-Z_1.pdf"}])
    antes = len(tg.documentos)
    r = av.despachar()
    docs = tg.documentos[antes:]
    debe(n == 3 and r["enviados"] == 3 and len(docs) == 3 and all(d["nombre"] == "conduce_REC-Z_1.pdf" and d["tipo"] == "application/pdf" and d["bytes"] == len(b"%PDF-1.4 conduce de prueba") for d in docs)
         and docs[0]["caption"].startswith("<b>Conduce de devolución · PLASTIFAR</b>\n2 productos vuelven en el camión") and all(d["disable_notification"] for d in docs),
         "el conduce sale como documento (sendDocument) a los encargados y a Compras, con el texto de caption y sin sonido")
    eid, n = av.emitir("etapa.finalizada", "recepcion", "REC-Z", almacen="101", texto=M.etapa_finalizada({"proveedor_nombre": "PLASTIFAR"}, "incompleta", 2), html="<p>Recepción finalizada</p>",
                       adjuntos=[{"tipo": "foto", "id": "foto1", "rec_id": "REC-Z", "nombre": "factura.jpg"}, {"tipo": "documento", "id": "doc1", "rec_id": "REC-Z", "nombre": "conduce.pdf"}, {"tipo": "foto", "id": "nada", "rec_id": "REC-Z"}])
    r = av.despachar()
    correos = sorted(CARPETA.glob("correo_*_adjuntos"))
    archivos = sorted(p.name for p in correos[-1].iterdir()) if correos else []
    debe(r["enviados"] == 5 and len(correos) == 3 and archivos == ["conduce.pdf", "factura.jpg"] and "Adjuntos" in (CARPETA / (correos[-1].name.replace("_adjuntos", "") + ".html")).read_text(encoding="utf-8"),
         "el correo «finalizada» a Carla, Marta y Josefa guarda los adjuntos que existen al lado del HTML (el que no existe se omite) (enviados %s, correos %d, archivos %s)"
         % (r["enviados"], len(correos), archivos))
    debe(salida.adjuntos.urls([{"tipo": "foto", "id": "f1", "rec_id": "REC-Z"}, {"tipo": "documento", "id": "d1", "rec_id": "REC-Z", "nombre": "c.pdf"}, {"tipo": "x", "id": "1"}])
         == [{"nombre": "foto_f1.bin", "tipo": "foto", "url": "http://x:8080/api/v1/recs/REC-Z/fotos/f1"}, {"nombre": "c.pdf", "tipo": "documento", "url": "http://x:8080/api/v1/recs/REC-Z/documentos/d1"}],
         "para n8n los adjuntos viajan como URL de la API (fotos y documentos de la REC)")

    # ── 8. la transición al bot de auditoría ─────────────────────────────────
    print("\n8. Los eventos del bot de auditoría durante la transición")
    reloj.t = datetime(2026, 11, 3, 10, 0, 0, tzinfo=TZ)
    eid, n = av.emitir("diferencia.decidir", "diferencia", "D-1", almacen="101", texto=M.decidir({"proveedor_nombre": "PLASTIFAR"}, "VASO #7 · −3 UNIDAD"), botones=[{"texto": "Ver", "accion": "verdif", "datos": "D-1"}])
    pc = por_clase(eid)
    antes = len(tg.enviados)
    av.despachar()
    debe(n == 1 and pc == {("aviso", "telegram"): {"1"}} and tg.enviados[-1]["text"] == "(auditoría) <b>Decidir la diferencia de PLASTIFAR</b>\nVASO #7 · −3 UNIDAD · almacén 101" and tg.botones_de(tg.enviados[-1]) == ["verdif:D-1"],
         "con transicion_auditoria = true, «diferencia.decidir» le llega solo al ADMIN con el prefijo (auditoría), sin recordatorio ni escalamiento")
    eid2, n2 = av.emitir("ajuste.aprobar", "diferencia", "D-1", almacen="101", texto=M.aprobar({"proveedor_nombre": "PLASTIFAR"}, 6134, "VASO #7 · −3 UNIDAD", "Merma"), botones=[{"texto": "Ver", "accion": "verdif", "datos": "D-1"}],
                         regla={"rol": "GERENCIA", "funcion": "aprobador_ajustes"})
    debe(n2 == 1 and por_clase(eid2) == {("aviso", "telegram"): {"1"}}, "aunque el código mande una regla (gerencia), en la transición va al ADMIN")
    eid3, n3 = av.emitir("entrada.pendiente", "recepcion", "REC-Q", almacen="101", texto="x", canal="correo", regla={"rol": "COMPRAS"})
    debe(n3 == 0 and rav.evento(eid3) is not None and rav.avisos_de(eid3) == [], "por correo no se transiciona: el evento queda registrado y no sale nada")
    TRANSICION[0] = False
    eid4, n4 = av.emitir("investigacion.asignada", "diferencia", "D-2", almacen="101", texto=M.investigacion({"proveedor_nombre": "X"}, "Y", "2026-11-06"))
    debe(n4 == 0 and rav.evento(eid4)["tipo"] == "investigacion.asignada" and rav.avisos_de(eid4) == [], "con transicion_auditoria = false, el evento se registra (para las vistas aud) y no sale ningún mensaje")
    TRANSICION[0] = True
    for e in (eid, eid2):
        av.atender(e, por="1", accion="ver")
    av.despachar()

    # ── 9. el resumen diario: reglas puras y sobre la base (transición) ─────
    print("\n9. El resumen diario: reglas puras y, en la transición, al ADMIN")
    h = RS.hora_de(par.resumen_diario_hora())
    debe(par.resumen_diario_hora() == "18:30" and h.hour == 18 and h.minute == 30, "la hora sale de avisos.json: 18:30")
    lunes_1829 = datetime(2026, 10, 19, 18, 29, tzinfo=TZ)
    debe(not RS.toca_enviar(lunes_1829, h, None, {5, 6}, False) and RS.toca_enviar(lunes_1829 + timedelta(minutes=2), h, None, {5, 6}, False)
         and not RS.toca_enviar(lunes_1829 + timedelta(minutes=2), h, "2026-10-19", {5, 6}, False), "a las 18:29 no toca; a las 18:31 sí; si ya salió hoy, no")
    sabado = datetime(2026, 10, 24, 18, 31, tzinfo=TZ)
    debe(not RS.toca_enviar(sabado, h, None, {5, 6}, False) and RS.toca_enviar(sabado, h, None, {5, 6}, True), "sábado sin actividad no sale; con actividad sí")
    dia = RS.dia_vacio()
    dia.update(turnos=3, atendidos=2, cancelados=1, me_voy=1, rec_creadas=2, conteos=2, recuentos=1, mayores=4, menores=1, recibidas=1, incompletas=1, no_esperados=2)
    ab = RS.abiertos_vacios()
    ab.update(diferencias_por_decidir=3, investigaciones=1, no_esperados_pendientes=2, recs_sin_recibir=1, rd_abierto=90788.2)
    r = RS.armar(date(2026, 10, 19), {"101": dia, "202": RS.dia_vacio(), "203": RS.dia_vacio()}, ab)
    lineas = r["texto"].split("\n")
    debe(lineas[0] == "<b>Resumen del día</b> · 19/10" and lineas[2] == "202 · sin movimiento" and "<table" in r["html"], "el texto de Telegram y el HTML del correo se arman como antes")
    reloj.t = datetime(2026, 11, 3, 9, 0, 0, tzinfo=TZ)
    resumen = RS.ResumenDiario(alm, par, rec, ids, av, CARPETA)
    alm.asegurar_puertas(["101", "202", "203"])
    t1, _ = alm.crear_turno("101", "101", {"chofer": "C", "placa": "A1234", "placa_motivo": "", "placa_motivo_texto": "", "factura": "F-1"}, [], str(uuid.uuid4()), "h1")
    reloj.t = reloj.t.replace(hour=18, minute=31)
    antes = len(tg.enviados)
    r = resumen.correr_si_toca()
    d = av.despachar()
    nuevos = tg.enviados[antes:]
    debe(r and len(r["eventos"]) == 2 and d["enviados"] == 1 and len(nuevos) == 1 and str(nuevos[0]["chat_id"]) == CHAT["1"] and nuevos[0]["text"].startswith("(auditoría) <b>Resumen del día</b> · 03/11"),
         "a las 18:31 el resumen nace (correo y Telegram) pero, en la transición, solo le llega al ADMIN por Telegram con (auditoría); el correo queda registrado sin salir")
    debe(alm.meta_leer(RS.CLAVE_META) == "2026-11-03" and resumen.correr_si_toca() is None, "queda anotado en meta y no vuelve a salir el mismo día")

    # ── 10. el flujo de n8n ──────────────────────────────────────────────────
    print("\n10. El flujo de n8n (turnos/n8n/avisos_recepcion.json)")
    flujo = json.loads((AQUI / "n8n" / "avisos_recepcion.json").read_text(encoding="utf-8"))
    debe(flujo["name"].startswith("Recepción") and len(flujo["nodes"]) == 13, "el JSON es válido y tiene sus 13 nodos")
    p = subprocess.run(["node", str(AQUI / "n8n" / "probar_flujo.js")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    debe(p.returncode == 0 and "todo en orden" in p.stdout, "probar_flujo.js corre el nodo Code con los paquetes de SalidaN8n: enviar, editar, borrar, silencio, adjuntos, correo, token malo (%s)" % p.stdout.strip().splitlines()[-1])

    # ── 11. E4: los avisos retirados se cierran al arrancar ──────────────────
    print("\n11. E4: lo abierto de los avisos que ya no existen se cierra al arrancar")
    from eventos import TIPOS_RETIRADOS
    eid_v, n_v = av.emitir("entrega.sobrante", "recepcion", "REC-VIEJA", almacen="101", texto="Entrega con sobrante (viejo)", botones=[{"texto": "Ver", "accion": "verrec", "datos": "REC-VIEJA"}],
                           destinatarios=[ids.perfil("7")])
    av.despachar()
    viejo = tg.vivos(5551)[-1]                  # Pedro (7) es el chat 5551 en este banco
    debe(n_v == 1 and "viejo" in viejo["text"] and "entrega.sobrante" in TIPOS_RETIRADOS and rav.eventos_abiertos(tipo="entrega.sobrante"), "un aviso de un tipo retirado quedó abierto con su mensaje en el chat")
    n_cerrados = av.cerrar_retirados()
    r = av.despachar()
    e_v = rav.evento(eid_v)
    debe(n_cerrados == 1 and e_v["atendido_con"] == "etapa5" and not rav.eventos_abiertos(tipo="entrega.sobrante") and r["editados"] == 1
         and str(tg.editados[-1]["message_id"]) == str(viejo["message_id"]) and tg.editados[-1]["text"] == "✓ Atendido." and not tg.botones_de(tg.editados[-1]),
         "al arrancar se cierra (atendido_con = etapa5) y el mensaje queda en la línea gris sin botones (%s, %s, %s, %s)" % (n_cerrados, e_v.get("atendido_con"), r, tg.editados[-1:]))
    debe(av.cerrar_retirados() == 0, "la segunda vez no hay nada que cerrar")
    eventos_json = json.loads((AQUI / "parametros" / "avisos.json").read_text(encoding="utf-8"))["eventos"]
    rutas_json = json.loads((AQUI / "plantillas" / "app" / "rutas.json").read_text(encoding="utf-8"))
    debe({"entrada.ligada", "vinculo.nuevo", "turno.rechazado", "viaje.vencido", "entrega.incompleta", "entrega.sobrante"} <= set(TIPOS_RETIRADOS)
         and not any(t in eventos_json for t in TIPOS_RETIRADOS) and not any(t in rutas_json["eventos"] for t in TIPOS_RETIRADOS)
         and not any(a in rutas_json["acciones"] for a in ("aprobar", "rechazar", "referencia", "investigar", "sobrante")),
         "los tipos retirados ya no están en avisos.json ni en rutas.json; tampoco los botones aprobar, rechazar, referencia, investigar y sobrante")

    # ── 12. 05/11: la oficina sabe que viene («viene de camino», la primera de las cinco etapas) ──
    print("\n12. «Viene de camino» a Compras y Contabilidad cuando el chofer avisa con el QR de la OC")
    from viajes import Viajes
    vj = Viajes.__new__(Viajes)                 # solo el aviso: _avisar_oficina es lo que corre al registrar el viaje desde el QR de la OC
    vj.avisador = av
    reloj.t = datetime(2026, 11, 5, 9, 50, 0, tzinfo=TZ)
    marca = tg._message_id
    eid_c = vj._avisar_oficina({"viaje_id": "V-QR-1", "almacen": "101", "proveedor_nombre": "PLASTIFAR SA", "llegada_estimada": datetime(2026, 11, 5, 10, 40, tzinfo=TZ)}, ["10102401"])
    av.despachar()
    pc = por_clase(eid_c)
    nuevos = [m for m in tg.enviados if int(m["message_id"]) > marca]
    textos = {str(m["chat_id"]): m["text"] for m in nuevos}
    debe(M.etapa_en_camino({"proveedor_nombre": "PLASTIFAR SA", "llegada_estimada": "2026-11-05T10:40:00-04:00"}, ["10102401"], "101")
         == {"linea1": "🚚 PLASTIFAR SA viene al 101", "linea2": "OC 10102401 · llega ~10:40"}
         and M.etapa_en_camino({"proveedor_nombre": "X"}, [], "101")["linea2"] == "sin OC avisada",
         "el texto: «🚚 <proveedor> viene al 101» y «OC · llega ~HH:MM» (sin OC lo dice; sin hora estimada no inventa una)")
    debe(pc == {("aviso", "telegram"): OFI_TG} and all(a["suena"] for a in rav.avisos_de(eid_c))
         and set(textos) == {CHAT["9"], CHAT["14"]} and all(t == "<b>🚚 PLASTIFAR SA viene al 101</b>\nOC 10102401 · llega ~10:40" for t in textos.values())
         and all([b["text"] for f in (m.get("reply_markup") or {}).get("inline_keyboard", []) for b in f] == ["Ver"] and len(tg.botones_de(m)) == 1 for m in nuevos),
         "05/11: a Carla (Compras) y Josefa (Contabilidad) por Telegram, con sonido y [Ver]; el «al 101» no se repite como «· almacén 101»; sin correo (%s)" % textos)
    debe(rav.evento(eid_c)["atendido_con"] == "informativo" and not rav.eventos_abiertos(tipo="etapa.en_camino"), "es informativo: salió y se cerró solo")
    _etapas = [t for t in CFG_AVISOS["eventos"] if t.startswith("etapa.") and t != "etapa.excepcion"]
    debe(_etapas == ["etapa.en_camino", "etapa.llego", "etapa.contando", "etapa.recibiendo", "etapa.finalizada"],
         "las cinco etapas de la oficina, en orden: viene de camino, llegó, contando, recibiendo, finalizada")

    # ── 13. 06/11: «¿Ya salió el camión?» y el conduce, solo al encargado que confirmó ──
    print("\n13. «¿Ya salió?» y el conduce, solo al encargado que confirmó la llegada; sin vínculo, a los demás")
    reloj.t = datetime(2026, 11, 6, 10, 0, 0, tzinfo=TZ)

    def a_quien(tipo, eid):
        return {(a["destinatario_id"], a["canal"]) for a in rav.avisos_de(eid) if a["clase"] == "aviso"}

    e1_, _ = av.emitir("salida.pendiente", "turno", "T-ENC-1", almacen="101", texto={"linea1": "¿Ya salió el camión de X?", "linea2": "recibido a las 9:30"}, encargado="7")
    e2_, _ = av.emitir("conduce.devolucion", "recepcion", "REC-ENC-1", almacen="101", texto={"linea1": "Conduce", "linea2": "x"}, encargado="7")
    e3_, _ = av.emitir("salida.pendiente", "turno", "T-ENC-2", almacen="101", texto={"linea1": "¿Ya salió el camión de Y?", "linea2": "z"}, encargado="1")
    e4_, _ = av.emitir("salida.pendiente", "turno", "T-ENC-3", almacen="101", texto={"linea1": "¿Ya salió el camión de Z?", "linea2": "z"})
    debe(a_quien("salida.pendiente", e1_) == {("7", "telegram")} and a_quien("conduce.devolucion", e2_) == {("7", "telegram"), ("9", "telegram")},
         "06/11: Pedro confirmó: «¿Ya salió?» solo a él; el conduce a él y a Compras (Carla), no a Santa")
    debe(a_quien("salida.pendiente", e3_) == {("6", "telegram"), ("7", "telegram")} and a_quien("salida.pendiente", e4_) == {("6", "telegram"), ("7", "telegram")},
         "si confirmó alguien que no es encargado (el Admin) o no se sabe quién, les llega a los dos encargados")
    ids.desvincular("7", por="1")
    e5_, _ = av.emitir("salida.pendiente", "turno", "T-ENC-4", almacen="101", texto={"linea1": "¿Ya salió el camión de W?", "linea2": "z"}, encargado="7")
    e6_, _ = av.emitir("conduce.devolucion", "recepcion", "REC-ENC-2", almacen="101", texto={"linea1": "Conduce", "linea2": "x"}, encargado="7")
    debe(a_quien("salida.pendiente", e5_) == {("6", "telegram")} and a_quien("conduce.devolucion", e6_) == {("6", "telegram"), ("9", "telegram")},
         "06/11: Pedro ya no tiene vínculo activo: les llega a los demás encargados (Santa), y el conduce también a Compras")
    assert ids.canjear_codigo(ids.crear_codigo("7", por="1")["codigo"], TELEGRAM["7"], "Pedro")[0] == "ok"
    for e_ in (e1_, e2_, e3_, e4_, e5_, e6_):
        av.atender(e_, "1", "prueba", "✓ prueba")
    av.despachar()

print()
if fallas:
    print("BANCO DE AVISOS: %d fallas" % len(fallas))
    sys.exit(1)
print("BANCO DE AVISOS: todo en orden")
