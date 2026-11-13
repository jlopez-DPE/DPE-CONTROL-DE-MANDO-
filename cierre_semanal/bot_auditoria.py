"""
bot_auditoria.py - El motor del bot de auditoria (etapa 6, F3; plan, secciones 4 y 5).

En cada vuelta decide que mandar, que editar y que borrar, por rol, y lo pide al flujo de n8n (avisos_auditoria.json), que
devuelve el ID de cada mensaje (queda en aud.mensaje para editarlo cuando el caso se resuelve).

  Admin / auditor  bandera alta: los hallazgos B, sin heredar ni modo prueba, de R16-R20, R04 (entrada distinta y vencida)
                   y R12 (referencia que no existe); [Revisado] en los hechos (R16, R17, R18). Diferencias por decidir,
                   una por REC. Investigacion: al abrirse y el dia habil anterior al vencimiento.
  Gerencial        aprobar ajuste (con gerencia, propuesto) y su recordatorio a la manana siguiente.
  Compras          entrada pendiente en el SIC (mod.der_rec_entrada: pendiente o vencida), por almacen; cada dia habil,
                   despues de auditoria.recordar_hora, el de ayer se borra y sale uno nuevo.

Cuando el caso se cierra (el hallazgo se cerro o se justifico, se decidieron las diferencias, se cerro la investigacion, se
aprobo o rechazo el ajuste, se ligo la entrada), el mensaje se edita: «✓ resuelto · 11:02», sin botones.

Los informes (F4): a la hora del cierre (ciclo.py --dia, las 18:10), el cierre diario: la seccion de control al Admin y la de
recepcion a gerencia. El lunes, la semana anterior (control al Admin; con su tendencia a gerencia) y, el primer dia habil del
mes, el mes anterior a gerencia. No suenan, no llevan botones y no se editan despues. Ver informes().

La transicion aviso por aviso (F6, transicion.py): lo que releva a un aviso «de auditoria» del servicio de recepcion sale por
aqui SOLO cuando el servicio deja de mandarlo (turnos/parametros/avisos.json: transicion_auditoria y auditoria_cubre). Mientras
tanto queda retenido: ni sale ni se cierra. Asi ningun hecho sale por los dos bots ni se queda sin salir.

Marcha blanca (auditoria.marcha_blanca_hasta, AAAA-MM-DD; vacio = sigue): todo va solo al Admin, con «(para Compras: ...)».
Apagado (auditoria.bot_activo = 0, como nace): calcula y muestra lo que haria, pero no manda nada ni escribe aud.mensaje.

    python bot_auditoria.py                     una vuelta (en seco si el bot esta apagado)
    python bot_auditoria.py --seco              solo mostrar, aunque este prendido
    python bot_auditoria.py --dia               la vuelta del cierre: ademas, los informes del cierre diario
    python bot_auditoria.py --seco --dia --ver  muestra el texto de los informes de hoy, sin mandar nada
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

import base as B
import destinatarios as D
import mensajes_auditoria as M
import recepcion_cierre as RC
import reglas as R
import transicion as T

HECHOS = ("R16", "R17", "R18", "R23", "R24")
# F4: los informes (el cierre diario, la semana y el mes). No son de un caso: no suenan, no llevan botones y no se editan después.
INFORMES = ("cierre_control", "cierre_recepcion", "semana_admin", "semana_gerencial", "mes_gerencial")
BANDERA_R04 = ("ENTRADA DISTINTA DE LO RECIBIDO", "ENTRADA PENDIENTE, VENCIDA")
ABIERTOS = ("Abierta", "Reabierta", "En investigacion")
ENLACE_URL = os.getenv("RECEPCION_ENLACE_URL", "http://127.0.0.1:8080/api/v1/expediente/enlace")


# ── Los parametros ──────────────────────────────────────────────────────────
def activo(cur):
    return str(R.parametro(cur, "auditoria.bot_activo", "0")).strip() == "1"


def en_marcha_blanca(cur, hoy):
    hasta = str(R.parametro(cur, "auditoria.marcha_blanca_hasta", "") or "").strip()
    if not hasta:
        return True
    try:
        return hoy <= dt.date.fromisoformat(hasta)
    except ValueError:
        return True


def hora_recordar(cur):
    try:
        h, m = str(R.parametro(cur, "auditoria.recordar_hora", "08:00")).split(":")
        return dt.time(int(h), int(m))
    except ValueError:
        return dt.time(8, 0)


def es_habil_fn(cur):
    habil = {r[0]: bool(r[1]) for r in cur.execute("SELECT fecha, es_habil FROM ctl.calendario_operativo").fetchall()}
    return lambda d: habil.get(d, d.weekday() < 5)


def habil_anterior(es_habil, d):
    d -= dt.timedelta(days=1)
    while not es_habil(d):
        d -= dt.timedelta(days=1)
    return d


# ── El flujo de n8n ─────────────────────────────────────────────────────────
class Enviador:
    """POST al webhook del bot de auditoria (N8N_AUDITORIA_WEBHOOK, con N8N_AUDITORIA_TOKEN en X-Cierre-Token)."""

    def __init__(self, url=None, token=None, espera=40):
        self.url = (url if url is not None else os.getenv("N8N_AUDITORIA_WEBHOOK", "")).strip()
        self.token = (token if token is not None else os.getenv("N8N_AUDITORIA_TOKEN", "")).strip()
        self.espera = espera

    def _post(self, cuerpo):
        if not self.url:
            return {"ok": False, "error": "sin N8N_AUDITORIA_WEBHOOK en .env"}
        datos = json.dumps(cuerpo, ensure_ascii=False, default=str).encode("utf-8")
        req = urllib.request.Request(self.url, data=datos, method="POST", headers={
            "Content-Type": "application/json; charset=utf-8", "X-Cierre-Token": self.token, "User-Agent": "cierre-semanal/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.espera) as r:
                try:
                    return json.loads(r.read().decode("utf-8") or "{}")
                except ValueError:
                    return {"ok": False, "error": "http %d sin JSON" % r.status}
        except urllib.error.HTTPError as e:
            return {"ok": False, "error": "http %d" % e.code}
        except Exception as e:      # noqa: BLE001  (sin red, n8n caido)
            return {"ok": False, "error": str(e)[:160]}

    def enviar(self, chat, msg):
        r = self._post({"tipo": "enviar", "chat": chat, "texto": msg["texto"], "botones": msg["botones"], "suena": msg["suena"]})
        return bool(r.get("ok")), (str(r["mensaje_id"]) if r.get("mensaje_id") not in (None, "") else None), r.get("error") or r.get("description")

    def editar(self, chat, mensaje_id, msg):
        r = self._post({"tipo": "editar", "chat": chat, "mensaje_id": mensaje_id, "texto": msg["texto"], "botones": [], "suena": False})
        return bool(r.get("ok")), r.get("error") or r.get("description")

    def borrar(self, chat, mensaje_id):
        r = self._post({"tipo": "borrar", "chat": chat, "mensaje_id": mensaje_id})
        return bool(r.get("ok")), r.get("error") or r.get("description")

    def buzon(self):
        """Los toques de [Revisado] que guardo el flujo (y vacia al entregarlos): [{hallazgo_id, usuario, chat, ts}], o None si no responde."""
        r = self._post({"tipo": "buzon"})
        return r.get("revisados") if r.get("ok") else None


def enlace_rec(rec_id):
    """El enlace de un solo uso al expediente de la REC (el servicio de recepcion, en esta PC); None si no se puede."""
    if not str(rec_id or "").startswith("REC-"):
        return None
    try:
        req = urllib.request.Request(ENLACE_URL, data=json.dumps({"rec_id": rec_id, "por": "auditoria"}).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "X-Turnos-Clave": os.getenv("RECEPCION_API_CLAVE", "")})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode("utf-8")).get("url")
    except Exception:       # noqa: BLE001
        return None


# ── Que hay que decir ───────────────────────────────────────────────────────
def candidatos(cur, ahora, enlazar=None):
    """
    [{clave, tipo, rol, almacen, msg, hallazgo_id, mandar, diario}]. Todo lo que sigue abierto; `mandar` dice si hoy toca mandarlo
    (el recordatorio y el aviso del vencimiento tienen su dia). Lo que no esta en la lista, si tenia mensaje, se cierra.
    """
    enlazar = enlazar or (lambda rec: None)
    hoy, recordar = ahora.date(), hora_recordar(cur)
    es_habil = es_habil_fn(cur)
    manana_toca = es_habil(hoy) and ahora.time() >= recordar
    url_wms = str(R.parametro(cur, "wms.url_diferencias", "") or "").strip() or None
    out = []
    # Admin: bandera alta
    for hid, cod, regla, tipo, alm, tercero, doc, det in cur.execute("""
            SELECT h.hallazgo_id, h.codigo_citable, RTRIM(h.regla_id), h.tipo, h.almacen_id, h.tercero, h.documento_erp,
                   (SELECT TOP 1 e.detalle FROM aud.hallazgo_evento e WHERE e.hallazgo_id = h.hallazgo_id AND e.accion = 'nace' ORDER BY e.evento_id)
            FROM aud.hallazgo h
            WHERE h.estado IN ('Abierta', 'Reabierta', 'En investigacion') AND h.es_heredado = 0 AND ISNULL(h.modo_prueba, 0) = 0
              AND h.severidad_actual = 'B'
              AND (h.regla_id IN ('R16', 'R17', 'R18', 'R19', 'R20')
                   OR (h.regla_id = 'R04' AND h.tipo IN (?, ?)) OR (h.regla_id = 'R12' AND h.tipo = 'REFERENCIA QUE NO EXISTE'))
            ORDER BY h.hallazgo_id""", *BANDERA_R04).fetchall():
        rec = R._txt(doc)
        h = {"hallazgo_id": hid, "codigo": R._txt(cod), "regla": regla, "tipo": R._txt(tipo), "almacen": alm, "tercero": R._txt(tercero),
             "rec": rec, "detalle": R._txt(det), "hecho": regla in HECHOS}
        out.append({"clave": "hallazgo:%d" % hid, "tipo": "bandera", "rol": "admin_auditor", "almacen": alm, "hallazgo_id": hid, "mandar": True,
                    "diario": False, "rec": rec, "regla": regla, "tipo_h": h["tipo"], "armar": (lambda h=h, rec=rec: M.bandera(h, enlazar(rec)))})
    # Admin: diferencias por decidir, una por REC
    for rec, alm, prov, n in cur.execute("""
            SELECT rec_id, MAX(almacen), MAX(proveedor_nombre), COUNT(*) FROM mod.fct_rec_diferencia
            WHERE estado = 'Persistente' AND borrado_en_origen_ts IS NULL AND es_prueba = 0 GROUP BY rec_id ORDER BY rec_id""").fetchall():
        out.append({"clave": "difs:%s" % rec, "tipo": "diferencias", "rol": "admin_auditor", "almacen": alm, "hallazgo_id": None, "mandar": True,
                    "diario": False, "armar": (lambda rec=rec, prov=prov, alm=alm, n=n: M.diferencias(rec, R._txt(prov), alm, n, url_wms))})
    # Admin: investigaciones
    for inv, rec, master, alm, vence, nombre in cur.execute("""
            SELECT i.inv_id, i.rec_id, i.master_id, i.almacen, i.vence_en, a.nombre FROM mod.fct_rec_investigacion i
            LEFT JOIN mod.dim_articulo a ON a.articulo_id = i.master_id AND a.es_vigente = 1
            WHERE ISNULL(i.estado, '') <> 'cerrada' AND i.borrado_en_origen_ts IS NULL AND i.es_prueba = 0 ORDER BY i.inv_id""").fetchall():
        prod = R._txt(nombre) or R._txt(master)
        out.append({"clave": "inv:%s" % inv, "tipo": "investigacion", "rol": "admin_auditor", "almacen": alm, "hallazgo_id": None, "mandar": True,
                    "diario": False, "armar": (lambda inv=inv, prod=prod, vence=vence, alm=alm, rec=rec: M.investigacion(inv, prod, vence, alm, rec))})
        if vence:
            toca = hoy == habil_anterior(es_habil, vence.date()) and ahora < vence
            out.append({"clave": "inv_vence:%s" % inv, "tipo": "investigacion_vence", "rol": "admin_auditor", "almacen": alm, "hallazgo_id": None,
                        "mandar": toca, "diario": False,
                        "armar": (lambda inv=inv, prod=prod, vence=vence, alm=alm, rec=rec: M.investigacion(inv, prod, vence, alm, rec, vence_manana=True))})
    # Gerencial: aprobar ajuste
    for aj, rec, master, alm, cant, monto, por, en, motivo, mtexto, nombre, quien in cur.execute("""
            SELECT a.ajuste_id, a.rec_id, a.master_id, a.almacen, a.cantidad, a.rd_monto, a.propuesto_por, a.propuesto_en,
                   d.motivo_nombre, d.motivo_texto, art.nombre, u.nombre
            FROM mod.fct_rec_ajuste a
            LEFT JOIN mod.fct_rec_diferencia d ON d.dif_id = a.dif_id
            LEFT JOIN mod.dim_articulo art ON art.articulo_id = a.master_id AND art.es_vigente = 1
            LEFT JOIN mod.dim_rec_usuario u ON u.usuario_id = a.propuesto_por
            WHERE a.requiere_gerencia = 1 AND a.estado = 'propuesto' AND a.borrado_en_origen_ts IS NULL AND a.es_prueba = 0
            ORDER BY a.ajuste_id""").fetchall():
        prod, mot, prop = R._txt(nombre) or R._txt(master), R._txt(motivo) or R._txt(mtexto), R._txt(quien) or R._txt(por)
        datos = dict(aj=aj, producto=prod, cantidad=cant, monto=monto, motivo=mot, propuso=prop, rec=rec, url_wms=url_wms)
        out.append({"clave": "ajuste:%s" % aj, "tipo": "ajuste", "rol": "gerencial", "almacen": alm, "hallazgo_id": None, "mandar": True,
                    "diario": False, "armar": (lambda d=datos: M.ajuste(**d))})
        out.append({"clave": "ajuste_recuerda:%s" % aj, "tipo": "ajuste_recuerda", "rol": "gerencial", "almacen": alm, "hallazgo_id": None,
                    "mandar": bool(en and en.date() < hoy and manana_toca), "diario": False,
                    "armar": (lambda d=datos: M.ajuste(recordatorio=True, **d))})
    # Compras: entrada pendiente en el SIC
    for rec, alm, prov, recibida in cur.execute("""
            SELECT rec_id, almacen, proveedor_nombre, recibida_en FROM mod.der_rec_entrada
            WHERE situacion IN ('ENTRADA PENDIENTE', 'VENCIDA') ORDER BY rec_id""").fetchall():
        out.append({"clave": "entrada:%s" % rec, "tipo": "entrada", "rol": "compras", "almacen": alm, "hallazgo_id": None, "mandar": True,
                    "diario": True, "rec": rec, "armar": (lambda rec=rec, prov=prov, recibida=recibida, alm=alm: M.entrada(rec, R._txt(prov), recibida, alm, enlazar(rec)))})
    return out


def informes(cur, ahora, dia=False, enlazar=None, transicion=None):
    """
    Los informes de la vuelta (F4; plan, seccion 4), con la misma forma que los candidatos y `informe`: True.

      cierre_control:<fecha>     Admin. Solo en la vuelta del cierre (`dia`, las 18:10): las banderas del dia por tipo, cada una con su
                                 enlace al expediente; aparte lo de modo prueba, lo que no es hallazgo y lo que sigue abierto.
      cierre_recepcion:<fecha>   Gerencial. En la misma vuelta: como cerro el dia, decisiones para usted y lo que viene.
      semana_admin:<semana>      Admin, el lunes despues de auditoria.recordar_hora: la semana anterior (cuadre, recuentos, motivos,
      semana_gerencial:<semana>  tiempos, entradas tardias) y, a gerencia, la semana con su tendencia. Si el lunes no salio, sale en la
                                 primera vuelta que pueda, hasta auditoria.informe_semana_dias dias despues (4: el viernes).
      mes_gerencial:<AAAA-MM>    Gerencial, el primer dia habil del mes: el mes anterior con su tendencia; hasta el dia
                                 auditoria.informe_mes_dias (7).

    «El dia» va desde el dia siguiente al ultimo habil hasta hoy: el lunes cubre tambien el fin de semana. En dia no habil no sale nada.
    `armar_seco` arma el de control sin pedir enlaces de un solo uso al servicio.
    `transicion` (F6): la configuracion de transicion.leer(). Las reglas cuyo aviso todavia manda el bot de recepcion no van en
    el cierre de control (su pie lo dice).
    """
    hoy, es_habil = ahora.date(), es_habil_fn(cur)
    if not es_habil(hoy):
        return []
    out = []

    def informe(clave, tipo, rol, armar, armar_seco=None):
        out.append({"clave": clave, "tipo": tipo, "rol": rol, "almacen": None, "hallazgo_id": None, "mandar": True, "diario": False, "informe": True,
                    "armar": armar, "armar_seco": armar_seco or armar})

    if dia:
        desde = habil_anterior(es_habil, hoy) + dt.timedelta(days=1)

        def control(con_enlaces):
            k = RC.control(cur, desde, hoy, fuera=T.reglas_retenidas(transicion) if transicion else None)
            enlaces = {}
            if con_enlaces and enlazar:
                for rec_id in [c["rec"] for g in k["grupos"] for c in g["casos"]][:M.TOPE_BANDERAS]:
                    if rec_id.startswith("REC-") and rec_id not in enlaces:
                        url = enlazar(rec_id)
                        if url:
                            enlaces[rec_id] = url
            return M.cierre_control(k, enlaces)

        informe("cierre_control:%s" % hoy.isoformat(), "cierre_control", "admin_auditor", lambda: control(True), lambda: control(False))
        informe("cierre_recepcion:%s" % hoy.isoformat(), "cierre_recepcion", "gerencial", lambda: M.cierre_recepcion(RC.datos(cur, desde, hoy, ahora)))
    if ahora.time() >= hora_recordar(cur):
        if hoy.weekday() <= int(RC._num(cur, "auditoria.informe_semana_dias", 4)):
            lun, dom = RC.semana_anterior(hoy)
            titulo = M.titulo_semana(lun, dom)
            informe("semana_admin:%s" % R._semana(lun), "semana_admin", "admin_auditor",
                    lambda: M.semana_admin(RC.semana_control(cur, lun, dom, ahora), titulo))
            informe("semana_gerencial:%s" % R._semana(lun), "semana_gerencial", "gerencial",
                    lambda: M.periodo_gerencial(RC.datos(cur, lun, dom, ahora, previo=RC.periodo_previo(lun, dom)), titulo, "la semana anterior", "En la semana"))
        if hoy.day <= int(RC._num(cur, "auditoria.informe_mes_dias", 7)):
            m0, m1 = RC.mes_anterior(hoy)
            antes = RC.periodo_previo(m0, m1)
            informe("mes_gerencial:%s" % m0.strftime("%Y-%m"), "mes_gerencial", "gerencial",
                    lambda: M.periodo_gerencial(RC.datos(cur, m0, m1, ahora, previo=antes), "%s de %d" % (M.nombre_mes(m0), m0.year),
                                                M.nombre_mes(antes[0]), "En %s" % M.nombre_mes(m0)))
    return out


def como_cerro(cur, clave):
    """Lo que dice la edicion cuando el caso deja de estar abierto: «resuelto», «revisado por …», «ligada · DPE 123»…"""
    tipo, _, ident = clave.partition(":")
    if tipo == "hallazgo":
        f = cur.execute("SELECT estado, resolucion FROM aud.hallazgo WHERE hallazgo_id = ?", int(ident)).fetchone()
        if not f:
            return "ya no aplica"
        estado, resol = R._txt(f[0]), R._txt(f[1])
        if estado == "Justificada":
            rv = cur.execute("SELECT TOP 1 usuario FROM aud.revisado WHERE hallazgo_id = ? AND aplicado = 'justificado' ORDER BY revisado_pk DESC",
                             int(ident)).fetchone()
            if rv:
                return "revisado por %s" % R._txt(rv[0])
            return "marcado como prueba" if "prueba" in resol else "justificado"
        return {"Cerrada": "resuelto", "Desaparecida": "ya no se ve"}.get(estado, "ya no es crítico")
    if tipo == "difs":
        return "decididas"
    if tipo in ("inv", "inv_vence"):
        f = cur.execute("SELECT estado FROM mod.fct_rec_investigacion WHERE inv_id = ?", ident).fetchone()
        return "cerrada" if f and R._txt(f[0]) == "cerrada" else "ya no aplica"
    if tipo in ("ajuste", "ajuste_recuerda"):
        f = cur.execute("SELECT estado FROM mod.fct_rec_ajuste WHERE ajuste_id = ?", ident).fetchone()
        return {"aprobado": "aprobado", "rechazado": "rechazado", "registrado": "registrado"}.get(R._txt(f[0]) if f else "", "ya no aplica")
    if tipo == "entrada":
        f = cur.execute("""SELECT e.situacion, r.entrada_erp_base, r.entrada_erp_id FROM mod.der_rec_entrada e
                           LEFT JOIN mod.fct_rec_recepcion r ON r.rec_id = e.rec_id WHERE e.rec_id = ?""", ident).fetchone()
        if f and R._txt(f[0]) == "LIGADA Y CUADRA":
            return "ligada · %s %s" % (R._txt(f[1]) or "DPE", f[2])
        if f and R._txt(f[0]) == "POR REFERENCIA":
            return "en el SIC por la referencia"
        if f and R._txt(f[0]) == "ENTRADA DISTINTA":
            return "entró distinta: lo ve el Admin"
        return "ya no aplica"
    return "resuelto"


# ── El buzon de [Revisado] ──────────────────────────────────────────────────
def recoger_revisados(cur, ahora, revisados):
    """
    Lo que el Admin toco en [Revisado] (decision 4: el flujo lo guarda, la PC lo recoge en cada vuelta). Un hecho abierto (R16, R17,
    R18, R23, R24) queda «Justificada», con quien lo reviso en la resolucion y su evento; lo demas se anota y no se toca. Todo queda en
    aud.revisado. Devuelve {justificado, ya_cerrado, no_es_hecho, desconocido}. La edicion del mensaje la hace la vuelta.
    """
    cuenta = {"justificado": 0, "ya_cerrado": 0, "no_es_hecho": 0, "desconocido": 0}
    for r in revisados or []:
        try:
            hid = int(r.get("hallazgo_id"))
        except (TypeError, ValueError):
            continue
        quien = str(r.get("usuario") or "?")[:120]
        try:
            tocado = dt.datetime.fromisoformat(str(r.get("ts") or "").replace("Z", "+00:00")).astimezone().replace(tzinfo=None, microsecond=0)
        except ValueError:
            tocado = ahora
        f = cur.execute("SELECT estado, RTRIM(regla_id) FROM aud.hallazgo WHERE hallazgo_id = ?", hid).fetchone()
        if not f:
            aplicado = "desconocido"
        elif R._txt(f[1]) not in HECHOS:
            aplicado = "no_es_hecho"
        elif R._txt(f[0]) not in ABIERTOS:
            aplicado = "ya_cerrado"
        else:
            aplicado = "justificado"
            motivo = "revisado por %s en el bot de auditoría (%s)" % (quien, tocado.strftime("%d/%m %H:%M"))
            cur.execute("UPDATE aud.hallazgo SET estado = 'Justificada', cerrado_por = 'auditor', resolucion = ?, verificado_en = NULL WHERE hallazgo_id = ?",
                        motivo[:400], hid)
            cur.execute("""INSERT INTO aud.hallazgo_evento (hallazgo_id, ts, usuario, accion, estado_antes, estado_despues, detalle)
                           VALUES (?, ?, ?, 'revisa', ?, 'Justificada', ?)""", hid, ahora, quien[:60], R._txt(f[0]), motivo[:400])
        cur.execute("""INSERT INTO aud.revisado (hallazgo_id, usuario, chat, tocado_ts, recogido_ts, aplicado) VALUES (?, ?, ?, ?, ?, ?)""",
                    hid, quien, str(r.get("chat") or "")[:40], tocado, ahora, aplicado)
        cuenta[aplicado] += 1
    return cuenta


# ── La vuelta ───────────────────────────────────────────────────────────────
def _ultimo(cur, clave, chat):
    f = cur.execute("""SELECT TOP 1 mensaje_pk, estado, mensaje_id, enviado_ts, texto FROM aud.mensaje WHERE clave = ? AND chat = ?
                       ORDER BY mensaje_pk DESC""", clave, chat).fetchone()
    return {"pk": f[0], "estado": R._txt(f[1]), "mensaje_id": R._txt(f[2]), "enviado_ts": f[3], "texto": R._txt(f[4])} if f else None


def correr(cur, ahora=None, enviador=None, lista=None, enlazar=None, en_seco=None, dia=False, ver=False, transicion=None):
    """
    Una vuelta. Devuelve {enviar: [(clave, persona)], editar: [(clave, chat, como)], borrar: [(clave, chat)], fallidos: n, en_seco,
    marcha_blanca, errores_lista, informes: [(clave, persona, para_rol, texto)], retenidos: [(clave, aviso)], transicion}. En seco no
    llama al flujo ni escribe aud.mensaje. `transicion` (F6): la configuracion de transicion.leer(); sin ella, la lee de
    turnos/parametros/avisos.json. Lo retenido (su aviso todavia lo manda el bot de recepcion) ni sale ni se cierra.
    `dia`: es la vuelta del cierre (las 18:10): salen ademas los dos informes del cierre diario. `ver`: en seco, arma el texto de
    los informes (sin pedir enlaces) para mostrarlos.
    """
    ahora = ahora or dt.datetime.now().replace(microsecond=0)
    en_seco = (not activo(cur)) if en_seco is None else en_seco
    lista = lista if lista is not None else D.leer()
    enviador = enviador or Enviador()
    marcha = en_marcha_blanca(cur, ahora.date())
    es_habil = es_habil_fn(cur)
    recordar = hora_recordar(cur)
    tr = transicion if transicion is not None else T.leer()
    res = {"enviar": [], "editar": [], "borrar": [], "fallidos": 0, "en_seco": en_seco, "marcha_blanca": marcha, "errores_lista": lista["errores"],
           "revisados": None, "informes": [], "retenidos": [], "transicion": tr}
    if not en_seco:
        # Primero el buzon: lo revisado se justifica y, mas abajo, su mensaje se edita a «✓ revisado por …»
        res["revisados"] = recoger_revisados(cur, ahora, enviador.buzon())
    cands = candidatos(cur, ahora, enlazar) + informes(cur, ahora, dia, enlazar, tr)
    vigentes = {c["clave"] for c in cands}
    admins = D.para(lista, "admin_auditor")
    for c in cands:
        if not c["mandar"]:
            continue
        aviso = T.retenido(c, tr)
        if aviso:
            # F6: su aviso todavia lo manda el bot de recepcion. No sale por aqui (saldria por los dos) y, como sigue en la
            # lista de vigentes, tampoco se cierra un mensaje suyo que ya hubiera salido.
            res["retenidos"].append((c["clave"], aviso))
            continue
        personas = D.para(lista, c["rol"], c["almacen"])
        if marcha or c["rol"] == "admin_auditor":
            destinos = [(p, c["rol"] if c["rol"] != "admin_auditor" else None, personas) for p in admins]
        else:
            destinos = [(p, None, None) for p in personas]
        if en_seco and ver and c.get("informe") and not destinos:
            # Para verlo antes de que haya alguien en destinatarios.json: el texto, sin destinatario.
            res["informes"].append((c["clave"], "nadie todavía (%s en destinatarios.json)" % c["rol"], None, c["armar_seco"]()["texto"]))
        for p, para_rol, a_quien in destinos:
            u = _ultimo(cur, c["clave"], p["telegram"])
            if u and u["estado"] == "enviado":
                viejo = u["enviado_ts"]
                if not (c["diario"] and viejo and viejo.date() < ahora.date() and es_habil(ahora.date()) and ahora.time() >= recordar):
                    continue
                # el recordatorio diario: el de ayer se borra y sale uno nuevo
                res["borrar"].append((c["clave"], p["telegram"]))
                if not en_seco:
                    ok, err = enviador.borrar(p["telegram"], u["mensaje_id"]) if u["mensaje_id"] else (True, None)
                    cur.execute("UPDATE aud.mensaje SET estado = 'borrado', cerrado_ts = ?, cierre_texto = 'recordatorio del día siguiente', error = ? WHERE mensaje_pk = ?",
                                ahora, (err or None) if not ok else None, u["pk"])
            res["enviar"].append((c["clave"], p["nombre"]))
            if en_seco:
                # En seco no se arma: armar una bandera pide al servicio un enlace de un solo uso. Los informes si, cuando se
                # piden para verlos (sin enlaces).
                if ver and c.get("informe"):
                    res["informes"].append((c["clave"], p["nombre"], para_rol, c["armar_seco"]()["texto"]))
                continue
            msg = c["armar"]()
            if para_rol:
                nombres = ", ".join(x["nombre"] for x in (a_quien or [])) or None
                msg = M.para_otro(msg, para_rol, nombres)
            ok, mid, err = enviador.enviar(p["telegram"], msg)
            cur.execute("""INSERT INTO aud.mensaje (clave, tipo, hallazgo_id, rol, destinatario, chat, para_rol, mensaje_id, texto, suena, estado, enviado_ts, error)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        c["clave"], c["tipo"], c["hallazgo_id"], p["rol"], p["nombre"][:120], p["telegram"], para_rol, mid, msg["texto"][:1200],
                        1 if msg["suena"] else 0, "enviado" if ok else "fallido", ahora, None if ok else str(err or "?")[:400])
            if not ok:
                res["fallidos"] += 1
    # Lo que se cerro: se edita a «✓ … · hh:mm», sin botones. Los informes (F4) no son de un caso: quedan como salieron.
    for pk, clave, chat, mid, texto, tipo in cur.execute("""SELECT mensaje_pk, clave, chat, mensaje_id, texto, tipo FROM aud.mensaje
                                                           WHERE estado = 'enviado'""").fetchall():
        clave = R._txt(clave)
        if clave in vigentes or R._txt(tipo) in INFORMES:
            continue
        como = como_cerro(cur, clave)
        res["editar"].append((clave, R._txt(chat), como))
        if en_seco:
            continue
        ok, err = enviador.editar(R._txt(chat), R._txt(mid), M.cerrado(R._txt(texto), como, ahora)) if mid else (True, None)
        cur.execute("UPDATE aud.mensaje SET estado = ?, cerrado_ts = ?, cierre_texto = ?, error = ? WHERE mensaje_pk = ?",
                    "revisado" if como.startswith("revisado") else "resuelto", ahora, como[:200], None if ok else str(err or "?")[:400], pk)
    return res


def main():
    p = argparse.ArgumentParser(description="El bot de auditoria: una vuelta")
    p.add_argument("--seco", action="store_true", help="solo mostrar lo que haria, aunque el bot este prendido")
    p.add_argument("--dia", action="store_true", help="la vuelta del cierre (18:10): salen ademas los informes del cierre diario")
    p.add_argument("--ver", action="store_true", help="en seco, muestra el texto de los informes (cierre diario, semana, mes)")
    a = p.parse_args()
    sys.stdout.reconfigure(errors="replace")
    with B.conexion(autocommit=False) as con:
        cur = con.cursor()
        if not a.seco and activo(cur):      # 11/11/2026: prendido y sin por donde mandar no arranca, y lo dice
            B.CFG.exigir("auditoria", "recepcion", programa="el bot de auditoría")
        r = correr(cur, en_seco=True if a.seco else None, enlazar=enlace_rec, dia=a.dia, ver=a.ver)
        if r["en_seco"]:
            con.rollback()
        else:
            con.commit()
    print("bot de auditoría%s%s: %d por mandar, %d por cerrar, %d recordatorios que reemplazan al de ayer%s"
          % (" (en seco: auditoria.bot_activo = 0)" if r["en_seco"] else "", " · marcha blanca: todo al Admin" if r["marcha_blanca"] else "",
             len(r["enviar"]), len(r["editar"]), len(r["borrar"]), (" · %d no salieron (se reintentan)" % r["fallidos"]) if r["fallidos"] else ""))
    for x in r["enviar"][:20]:
        print("  manda  %s → %s" % x)
    for x in r["editar"][:20]:
        print("  cierra %s (%s): %s" % x)
    for e in r["errores_lista"]:
        print("  destinatarios.json: " + e)
    for linea in T.resumen(r["transicion"]):
        print("  " + linea)
    if r["retenidos"]:
        por_aviso = {}
        for clave, aviso in r["retenidos"]:
            por_aviso.setdefault(aviso, []).append(clave)
        print("  retenidos (los manda todavía el bot de recepción): " + "; ".join("%s: %d" % (a, len(c)) for a, c in sorted(por_aviso.items())))
    for clave, quien, para_rol, texto in r["informes"]:
        print("\n--- %s → %s%s ---\n%s" % (clave, quien, (" (para %s)" % M.ROL_LEGIBLE.get(para_rol, para_rol)) if para_rol else "", texto))
    return 1 if r["fallidos"] else 0


if __name__ == "__main__":
    sys.exit(main())
