# -*- coding: utf-8 -*-
"""
m2_escalera.py — M2 «Actuar», bloque 3 (07/12/2026): la escalera y los plazos, en la capa de M2 (sql/16_m2_escalera.sql).

Plan con visto bueno (planificacion/centro-de-mando/m2-plan.md, bloque 3) y las decisiones de la direccion del 01/12 y del
03/12/2026. Lo que no estaba escrito y se decidio aqui va en DECIDIDO, al final.

LA IDEA

Donde esta un caso hoy no se guarda paso a paso: se vuelve a sacar en cada vuelta, desde que se detecto, con su historia
en M2 (las acciones aceptadas, m2.evento) y el calendario de dias habiles. Asi un caso siempre da lo mismo, aunque el
cierre se salte vueltas (la PC se apaga y viaja). Lo que si se guarda:
    m2.escalera   donde quedo cada caso en la ultima vuelta (para mirarlo con SQL y para las pantallas del bloque 4)
    m2.evento     cada subida, cada paso al alterno y cada caso que se queda marcado, con la hora en que paso de verdad

LOS PLAZOS (dias habiles; un dia habil son sus 24 horas, como en el resto del Centro de mando)

    el dueño                7 desde que se detecta (mando.plazo_dias); su reloj corre solo mientras el caso esta en sus
                            manos («abierto» o «en recuento») y se para mientras espera a otra persona
    cada nivel al que sube  3 (el nivel 4, el Coordinador; despues el nivel 5, si el almacen lo tiene)
    «devolver con plazo»    3 desde ese momento, con el dueño; si vuelve a vencer, sube otra vez
    «tomarlo» (nivel 5)     3; si vence, se queda con el, marcado
    aprobar la justificacion, el visto bueno, la segunda firma y «Ajustado en el SIC»: 2 cada uno
    la firma que vence      pasa al alterno con 2 mas; si tampoco, se queda marcada
    la investigacion        3
    la tanda del rezago     20 desde la fecha de arranque de esa capa; sin fecha, el rezago no sube
    lo que espera politica  no corre; con la decision «b», 7 desde la decision, como un caso nuevo (pieza 4.5); con
                            «c», el caso termina (aceptado por politica)

    Lo que vence en el ultimo escalon se queda con quien lo tiene, MARCADO: la Directiva se entera (lo avisa M3).

QUIEN LO TIENE (la cadena de cada caso)

    dueño (nivel 3; nivel 4 si el dueño es el Coordinador) → Coordinador (nivel 4, si no es el mismo) → nivel 5 (si hay)
"""
import datetime as dt

import m2
import mando as M

H = 24.0                     # horas de un dia habil
USUARIO = "cierre"           # quien firma en m2.evento lo que hace la escalera
EVENTOS = ("sube", "al_alterno", "marcado")
DEFECTOS = {"dias_nivel": 3.0, "dias_firma": 2.0, "dias_investigar": 3.0, "dias_tanda": 20.0}
PASO_DEL_ESTADO = {"justificacion": "aprobar", "ajuste_visto_bueno": "visto_bueno", "ajuste_segunda_firma": "firma",
                   "ajuste_firmado": "registrar", "en_investigacion": "investigar"}
DEL_DUENO = ("dueno", "nivel", "tomado")      # los pasos en que el caso esta con su dueño o con quien subio
TEXTO_PASO = {
    "dueno": "Con su dueño", "nivel": "Subió", "tomado": "Lo tomó el nivel 5", "aprobar": "Espera que aprueben la justificación",
    "visto_bueno": "Espera el visto bueno", "firma": "Espera la segunda firma", "registrar": "Espera «Ajustado en el SIC»",
    "investigar": "En investigación", "espera": "Espera una decisión de política", "rezago": "Rezago (no sube sin fecha de arranque)",
    "sin_dueno": "Sin dueño en «Quién responde»", "terminado": "Resuelto en el Centro de mando",
}


def _txt(v):
    return "" if v is None else str(v).strip()


def horas_habiles(desde, hasta, habil):
    """Las horas de reloj entre dos momentos sin contar los dias no habiles (la misma cuenta que reglas.horas_habiles_fn)."""
    if not desde or not hasta or hasta <= desde:
        return 0.0
    es, total, d = M.es_habil_fn(habil), 0.0, desde.date()
    while d <= hasta.date():
        if es(d):
            ini = max(desde, dt.datetime.combine(d, dt.time()))
            fin = min(hasta, dt.datetime.combine(d + dt.timedelta(days=1), dt.time()))
            if fin > ini:
                total += (fin - ini).total_seconds() / 3600.0
        d += dt.timedelta(days=1)
    return total


class Posicion:
    """
    Donde esta un caso en la escalera en un momento.
        paso      dueno · nivel (subio) · tomado · aprobar · visto_bueno · firma · registrar · investigar · espera · rezago ·
                  sin_dueno · terminado
        nivel     el escalon de quien es el caso: 3, 4 o 5 (0 si no tiene cadena)
        tiene     quien tiene que moverlo ahora (su numero del WMS)
        desde     desde cuando lo tiene; vence: hasta cuando (None: no corre)
        marcado   vencio en el ultimo escalon: se queda con quien lo tiene y la Directiva se entera
        vencio    el plazo de su firma (o de su registro) ya paso: el Coordinador lo ve como «firma vencida»
        alterno   quien mas puede hacer el paso ahora (el alterno de la firma o del registro, cuando ya le paso)
        actuan    quienes pueden hacer lo del dueño (recontar, justificar, ajustar)
        cambios   [(momento, evento, detalle)]: lo que la escalera hizo con el caso, para m2.evento
    """

    def __init__(self, paso, nivel=0, tiene="", desde=None, vence=None, marcado=False, vencio=False, alterno="", actuan=(),
                 cambios=()):
        self.paso, self.nivel, self.tiene, self.desde, self.vence = paso, nivel, tiene, desde, vence
        self.marcado, self.vencio, self.alterno, self.actuan = bool(marcado), bool(vencio), alterno, tuple(actuan)
        self.cambios = list(cambios)

    def clave(self):
        """Lo que se compara con la vuelta anterior: si cambia, se reescribe su fila de m2.escalera."""
        return (self.paso, self.nivel, self.tiene, _min(self.vence), self.marcado, self.vencio, self.alterno)

    def publico(self):
        """Lo que va en cada caso de centro_mando.json (sin montos: lo ven todos los niveles)."""
        return {"m2_paso": self.paso, "m2_nivel": self.nivel, "m2_tiene": self.tiene, "m2_vence": _min(self.vence),
                "m2_marcado": self.marcado, "m2_vencio": self.vencio}

    def __repr__(self):
        return "<%s n%s %s hasta %s%s%s>" % (self.paso, self.nivel, self.tiene, _min(self.vence), " MARCADO" if self.marcado else "",
                                             " vencio" if self.vencio else "")


def _min(t):
    """Al minuto mas cercano: dos vueltas que sacan el mismo plazo con segundos de diferencia dicen lo mismo."""
    return (t + dt.timedelta(seconds=30)).strftime("%Y-%m-%d %H:%M") if t else ""


def cadena_de(c):
    """[(nivel, usuario)]: el dueño, el Coordinador si no es el mismo, y el nivel 5 si hay y no esta ya."""
    if not c.dueno:
        return []
    out = [(M.NIVEL_COORDINADOR if c.nivel4 and c.dueno == c.nivel4 else M.NIVEL_DEL_DUENO, c.dueno)]
    if c.nivel4 and c.nivel4 != c.dueno:
        out.append((M.NIVEL_COORDINADOR, c.nivel4))
    if c.nivel5 and c.nivel5 not in {u for _, u in out}:
        out.append((5, c.nivel5))
    return out


class _Reloj:
    """El reloj del dueño y de quien le sigue en la cadena. Solo corre cuando se le dice (el caso esta en sus manos)."""

    def __init__(self, cadena, presupuesto, inicio, h_nivel, habil):
        self.cadena, self.pos, self.usado, self.presupuesto = list(cadena), 0, 0.0, float(presupuesto)
        self.desde, self.agotado, self.h_nivel, self.habil = inicio, None, float(h_nivel), habil
        self.tomado, self.marcado, self.cambios = False, False, []

    def quien(self):
        return self.cadena[self.pos] if self.cadena else (0, "")

    def correr(self, a, b):
        """El caso estuvo en manos de su cadena de `a` a `b`: gasta su plazo y sube cada vez que se le acaba."""
        while True:
            if self.usado >= self.presupuesto - 1e-9:
                momento = self.agotado or a
                if not self.tomado and self.pos + 1 < len(self.cadena):
                    self.pos, self.usado, self.presupuesto, self.desde, self.agotado = self.pos + 1, 0.0, self.h_nivel, momento, None
                    n, u = self.cadena[self.pos]
                    self.cambios.append((momento, "sube", "al nivel %d: lo tiene el %s" % (n, u)))
                    continue
                if not self.marcado:
                    self.marcado = True
                    self.cambios.append((momento, "marcado", "venció con el %s: se queda con él, marcado" % self.quien()[1]))
                return
            if a >= b:
                return
            fin = M.mover_habiles(a, self.presupuesto - self.usado, self.habil)
            if fin <= b:
                self.usado, self.agotado, a = self.presupuesto, fin, fin
            else:
                self.usado += horas_habiles(a, b, self.habil)
                return

    def de_nuevo(self, momento, cadena=None, tomado=False):
        """«Devolver con plazo nuevo» (vuelve al dueño) o «tomarlo» (la cadena es solo el nivel 5): 3 dias desde ese momento."""
        if cadena is not None:
            self.cadena = list(cadena)
        self.pos, self.usado, self.presupuesto, self.desde, self.agotado = 0, 0.0, self.h_nivel, momento, None
        self.marcado, self.tomado = False, tomado or self.tomado

    def vence(self, ahora):
        """Hasta cuando lo tiene quien lo tiene (si ya se marco, el momento en que vencio)."""
        if self.marcado:
            return self.agotado
        return M.mover_habiles(ahora, self.presupuesto - self.usado, self.habil)


def _paso(paso, c, justifico, desde, hasta, p, habil):
    """
    Un paso que espera a otra persona, de `desde` a `hasta`: (tiene, vence, vencio, alterno, marcado, cambios). La firma y
    el registro pasan a su alterno cuando vencen; lo demas se marca.
    """
    alterno = ""
    if paso == "aprobar":
        tiene = (m2.quien_aprueba(c, m2.Estado(justifico=justifico)) or ("",))[0]
    elif paso == "visto_bueno":
        tiene = c.encargado
    elif paso == "firma":
        tiene = m2.quien_firma(c)
        a = c.firma_alterno
        alterno = a if a and a != tiene and a not in c.contaron and a != c.nivel4 else ""
    elif paso == "registrar":
        tiene = m2.quien_registra(c)
        a = c.registra_alterno
        alterno = a if a and a != tiene and a not in c.contaron else ""
    else:
        tiene = c.nivel4
    dias = p["dias_investigar"] if paso == "investigar" else p["dias_firma"]
    vence = M.mover_habiles(desde, dias * H, habil)
    if hasta < vence:
        return tiene, vence, False, "", False, []
    cambios = []
    if alterno:
        cambios.append((vence, "al_alterno", "venció el plazo de %s: pasa al %s" % (tiene or "nadie", alterno)))
        tiene, vence = alterno, M.mover_habiles(vence, p["dias_firma"] * H, habil)
        if hasta < vence:
            return tiene, vence, True, tiene, False, cambios
    cambios.append((vence, "marcado", "venció con el %s: se queda, marcado" % (tiene or "nadie")))
    return tiene, vence, paso in ("visto_bueno", "firma", "registrar"), tiene if alterno else "", True, cambios


def posicion(c, inicio, historia, ahora, habil, p, rezago=False, en_espera=False, detectado=None):
    """
    Donde esta el caso `c` (m2.Caso) en el momento `ahora`. inicio: desde cuando corre el plazo del dueño, el mismo del
    Centro de mando (cuando se detecto o, si se reabrio, cuando se reabrio: inicios()); detectado: cuando se detecto la
    primera vez (dice si es de la tanda del rezago; si no viene, el inicio); historia: [(momento, accion, usuario, antes,
    despues)] de sus acciones aceptadas, en orden (lo que paso despues de `ahora` no cuenta); p: parametros(); rezago: el
    del Centro de mando (por edad), que solo vale si la capa no tiene fecha de arranque; en_espera: espera una decision
    de politica. Funcion pura.
    """
    detectado = detectado or inicio
    estado, justifico = "abierto", ""
    historia = [h for h in historia if h[0] <= ahora]
    for _ts, accion, usuario, _antes, despues in historia:
        estado = despues if despues in m2.ESTADOS else estado
    if estado in m2.TERMINADOS:
        return Posicion("terminado")
    if en_espera:
        return Posicion("espera")
    cadena = cadena_de(c)
    if not cadena:
        return Posicion("sin_dueno")
    arranque = p.get("fecha_arranque")
    presupuesto = p["dias_dueno"] * H
    politica = next((h[0] for h in historia if h[1] == m2.ACCION_POLITICA), None)
    if politica is not None:
        # Pieza 4.5 (quien opera, 08/12/2026, respuesta 2a): salio de la espera por una decision «b»: 7 dias habiles desde
        # la decision, como un caso nuevo. No entra a la tanda aunque se haya detectado antes de la fecha de arranque.
        inicio = max(inicio, politica)
    elif arranque:
        if detectado.date() < arranque:          # la tanda del rezago: 20 dias desde el arranque de esta capa
            inicio, presupuesto = max(inicio, dt.datetime.combine(arranque, dt.time())), p["dias_tanda"] * H
    elif rezago:
        return Posicion("rezago", cadena[0][0], cadena[0][1], actuan=(cadena[0][1],))

    reloj = _Reloj(cadena, presupuesto, inicio, p["dias_nivel"] * H, habil)
    estado, corre, paso_desde, cambios = "abierto", inicio, inicio, []
    for ts, accion, usuario, _antes, despues in historia:
        t = max(ts, inicio)
        if estado in m2.DEL_DUENO:
            reloj.correr(corre, t)
        nuevo = despues if despues in m2.ESTADOS else estado
        if estado in PASO_DEL_ESTADO and nuevo != estado:       # se cierra un paso: lo que hizo la escalera en el queda
            cambios += _paso(PASO_DEL_ESTADO[estado], c, justifico, paso_desde, t, p, habil)[5]
        if accion == "devolver_plazo":
            reloj.de_nuevo(t)
        elif accion == "tomar":
            reloj.de_nuevo(t, [(5, m2._id(usuario))], tomado=True)
        elif accion == "justificar":
            justifico = m2._id(usuario)
        elif accion == "devolver":
            justifico = ""
        if nuevo != estado and nuevo not in m2.DEL_DUENO:
            paso_desde = t
        corre, estado = t, nuevo
    if estado in m2.DEL_DUENO:
        reloj.correr(corre, max(ahora, inicio))
    cambios = sorted(reloj.cambios + cambios, key=lambda x: x[0])
    nivel, dueno = reloj.quien()
    if estado in PASO_DEL_ESTADO:
        paso = PASO_DEL_ESTADO[estado]
        tiene, vence, vencio, alterno, marcado, mas = _paso(paso, c, justifico, paso_desde, max(ahora, inicio), p, habil)
        return Posicion(paso, nivel, tiene, paso_desde, vence, marcado, vencio, alterno, (), sorted(cambios + mas, key=lambda x: x[0]))
    paso = "tomado" if reloj.tomado else ("nivel" if reloj.pos > 0 else "dueno")
    actuan = (dueno,) if reloj.tomado or dueno == c.dueno else (c.dueno, dueno)
    return Posicion(paso, nivel, dueno, reloj.desde, reloj.vence(max(ahora, inicio)), reloj.marcado, False, "", actuan, cambios)


# ── Contra la base (la capa de M2) ───────────────────────────────────────────

def hay_capa(cur):
    """¿Ya se corrio sql/16_m2_escalera.sql en esta base?"""
    return cur.execute("SELECT OBJECT_ID('m2.escalera')").fetchone()[0] is not None


def parametros(cur, origen):
    """
    Los plazos (ctl.parametro: m2.dias_nivel, m2.dias_firma, m2.dias_investigar, m2.dias_tanda; el del dueño es
    mando.plazo_dias) y la fecha de arranque de ESTA capa (m2.parametro, por origen: en el clon, la de prueba). Lo que
    falte o este mal escrito toma su valor de siempre.
    """
    base = M.parametros(cur)
    p = {"dias_dueno": base["plazo_dias"]}
    for clave, defecto in DEFECTOS.items():
        f = cur.execute("""SELECT TOP 1 valor FROM ctl.parametro WHERE clave = ? AND vigente_desde <= SYSDATETIME()
                           ORDER BY vigente_desde DESC""", "m2." + clave).fetchone()
        try:
            v = float(_txt(f[0])) if f and f[0] is not None else defecto
            p[clave] = v if v > 0 else defecto
        except ValueError:
            p[clave] = defecto
    f = cur.execute("SELECT valor FROM m2.parametro WHERE origen = ? AND clave = 'fecha_arranque'", origen).fetchone()
    p["fecha_arranque"] = M.fecha_de(f[0]) if f else None
    return p


def historias(cur, origen, caso=None):
    """{caso: [(momento, accion, usuario, antes, despues)]}: las acciones aceptadas, a la hora en que la persona las hizo."""
    sql = """SELECT e.caso, COALESCE(a.ts_wms, e.ts), e.accion, e.usuario, e.antes, e.despues
             FROM m2.evento e JOIN m2.accion a ON a.accion_id = e.accion_id
             WHERE e.origen = ?""" + (" AND e.caso = ?" if caso is not None else "") + """
             ORDER BY COALESCE(a.ts_wms, e.ts), e.evento_id"""
    out = {}
    for k, ts, accion, usuario, antes, despues in cur.execute(sql, *((origen, caso) if caso is not None else (origen,))).fetchall():
        out.setdefault(_txt(k), []).append((ts, _txt(accion), _txt(usuario), _txt(antes), _txt(despues)))
    return out


def detectado_de(c):
    """La hora de deteccion como la publica el Centro de mando («AAAA-MM-DD HH:MM»)."""
    try:
        return dt.datetime.strptime(_txt(c.get("detectado"))[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def inicios(cur):
    """
    {caso: desde cuando corre su plazo}: lo mismo que mide el Centro de mando (reglas.actualizar_edades, que llena
    horas_habiles): cada renglon abierto desde que se detecto o, si esta reabierto, desde que se reabrio; el caso, desde
    su renglon mas viejo. Se lee de la base y no del archivo publicado, que trae las horas redondeadas: asi el momento en
    que algo vence es el mismo en todas las vueltas.
    """
    return {_txt(k): ts for k, ts in cur.execute("""
        SELECT x.caso, MIN(x.desde) FROM (
            SELECT CASE WHEN h.aislado_por IS NOT NULL THEN 'X' ELSE '' END + """ + M.LLAVE + """ AS caso,
                   CASE WHEN h.estado = 'Reabierta' THEN ISNULL(r.ts, h.detectado_ts) ELSE h.detectado_ts END AS desde
            FROM aud.hallazgo h
            LEFT JOIN (SELECT hallazgo_id, MAX(ts) AS ts FROM aud.hallazgo_evento WHERE accion = 'reabre' GROUP BY hallazgo_id) r
                   ON r.hallazgo_id = h.hallazgo_id
            WHERE h.es_heredado = 0 AND h.estado IN """ + M.ABIERTOS + """) x
        GROUP BY x.caso""").fetchall() if ts is not None}


def posicion_de(caso_pub, ctx_caso, historia, ahora, habil, p, inicio=None):
    """
    La posicion de un caso publicado (un caso de centro_mando.json) con su m2.Caso y su historia. inicio: el de inicios();
    si no viene (un caso de un banco), la hora de deteccion publicada.
    """
    detectado = detectado_de(caso_pub or {})
    if not caso_pub or detectado is None:
        return None
    return posicion(ctx_caso, inicio or detectado, historia, ahora, habil, p, rezago=bool(caso_pub.get("rezago")),
                    en_espera=bool(caso_pub.get("en_espera_de")), detectado=detectado)


def escalar(cur, origen, casos, ctx, ahora, habil, p, desde=None):
    """
    Una vuelta de la escalera para los casos que se publican: saca la posicion de cada uno, reescribe su fila de
    m2.escalera si cambio y deja en m2.evento lo que la escalera hizo y todavia no estaba. desde: inicios() (si no viene,
    se lee). Devuelve {casos: {caso: Posicion}, suben, al_alterno, marcados, filas}.
    """
    desde = inicios(cur) if desde is None else desde
    hist = historias(cur, origen)
    ya = {(_txt(k), _txt(a), ts) for k, a, ts in cur.execute(
        "SELECT caso, accion, ts FROM m2.evento WHERE origen = ? AND usuario = ?", origen, USUARIO).fetchall()}
    antes = {_txt(r[0]): tuple(r[1:]) for r in cur.execute(
        "SELECT caso, paso, nivel, tiene, vence_ts, marcado, vencio, alterno FROM m2.escalera WHERE origen = ?", origen).fetchall()}
    out = {"casos": {}, "suben": 0, "al_alterno": 0, "marcados": 0, "filas": 0}
    for c in casos:
        k = _txt(c.get("id"))
        pos = posicion_de(c, ctx(k), hist.get(k, []), ahora, habil, p, desde.get(k))
        if pos is None:
            continue
        out["casos"][k] = pos
        for momento, evento, detalle in pos.cambios:
            momento = momento.replace(microsecond=0)
            if (k, evento, momento) in ya:
                continue
            cur.execute("""INSERT INTO m2.evento (origen, caso, ts, accion, usuario, antes, despues, detalle, accion_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)""", origen, k, momento, evento, USUARIO, pos.paso, pos.paso, detalle[:400])
            ya.add((k, evento, momento))
            out[{"sube": "suben", "al_alterno": "al_alterno", "marcado": "marcados"}[evento]] += 1
        fila = (pos.paso, pos.nivel, pos.tiene or None, pos.vence.replace(microsecond=0) if pos.vence else None, pos.marcado, pos.vencio,
                pos.alterno or None)
        viejo = antes.get(k)
        if viejo is not None and (_txt(viejo[0]), int(viejo[1] or 0), _txt(viejo[2]), _min(viejo[3]), bool(viejo[4]), bool(viejo[5]),
                                  _txt(viejo[6])) == pos.clave():
            continue
        if viejo is None:
            cur.execute("""INSERT INTO m2.escalera (origen, caso, paso, nivel, tiene, vence_ts, marcado, vencio, alterno, desde_ts, actualizado_ts)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", origen, k, *fila, pos.desde.replace(microsecond=0) if pos.desde else None, ahora)
        else:
            cur.execute("""UPDATE m2.escalera SET paso = ?, nivel = ?, tiene = ?, vence_ts = ?, marcado = ?, vencio = ?, alterno = ?,
                           desde_ts = ?, actualizado_ts = ? WHERE origen = ? AND caso = ?""",
                        *fila, pos.desde.replace(microsecond=0) if pos.desde else None, ahora, origen, k)
        out["filas"] += 1
    return out


def resumen(e):
    """{por_paso, por_nivel, marcados, vencidas, suben, al_alterno, filas}: lo que va en «m2.escalera» de centro_mando.json."""
    por_paso, por_nivel = {}, {}
    for pos in e["casos"].values():
        por_paso[pos.paso] = por_paso.get(pos.paso, 0) + 1
        if pos.paso in DEL_DUENO:
            por_nivel[str(pos.nivel)] = por_nivel.get(str(pos.nivel), 0) + 1
    return {"por_paso": por_paso, "por_nivel": por_nivel, "marcados": sum(1 for x in e["casos"].values() if x.marcado),
            "vencidas": sum(1 for x in e["casos"].values() if x.vencio), "suben": e["suben"], "al_alterno": e["al_alterno"],
            "nuevos_marcados": e["marcados"], "filas": e["filas"]}


DECIDIDO = """
Lo que decidi al programar la escalera y no estaba escrito (va al informe para que la direccion lo confirme o lo cambie):
1. Cuando el caso sube, el dueño sigue pudiendo moverlo (recontar, justificar, ajustar), y tambien quien lo tiene ahora.
   Si el nivel 5 lo toma, solo el.
2. El visto bueno y la aprobacion de la justificacion no tienen alterno en la configuracion: si vencen, se quedan con quien
   los tiene, marcados (la Directiva se entera). El visto bueno vencido tambien sale como «firma vencida».
3. «Ajustado en el SIC» que vence pasa a quien registra como alterno, con 2 dias mas, como la firma.
4. Cuando la firma o el registro pasan al alterno, el titular todavia puede hacerlo: lo hace el primero de los dos.
5. La investigacion del Coordinador: 3 dias, como un nivel; si vence, se queda con el, marcada.
6. Cuando un paso le devuelve el caso al dueño (devolver, causa encontrada), su reloj sigue con lo que le quedaba: no
   empieza de nuevo. Solo «devolver con plazo nuevo» le da 3 dias desde ese momento.
7. Los plazos cuentan desde la hora en que la persona hizo la accion en el WMS (la del servidor), no desde la vuelta.
8. Un caso sin dueño en «Quién responde» no sube: sale como «sin dueño» hasta que la tabla lo tenga.
9. Sin fecha de arranque en la capa, un caso que cumple los dias del rezago (10) pasa al rezago y deja de subir.
10. «Devolver con plazo nuevo» y «tomarlo» piden estar en el paso del dueño (no a mitad de una firma). Devolver pide motivo.
11. El plazo del dueño cuenta desde donde cuenta el Centro de mando (M1): la deteccion o, si el caso se reabrio, la
    reapertura. Un caso reabierto empieza la escalera de nuevo; lo que subio antes queda en su historia.
"""

COLUMNAS = (("dueno", "con su dueño"), ("n4", "nivel 4"), ("n5", "nivel 5"), ("tomado", "tomado"), ("otro", "espera a otro"),
            ("marcado", "marcados"), ("vencio", "firma vencida"), ("rezago", "rezago"), ("espera", "política"), ("sin_dueno", "sin dueño"))


def mostrar(cur, origen="prueba", eventos=12):
    """Lo que dice m2.escalera de los casos abiertos, por almacen, y los ultimos eventos de la escalera. Solo lee."""
    filas = cur.execute("""
        SELECT v.almacen_id, e.paso, e.nivel, e.marcado, e.vencio, e.actualizado_ts
        FROM m2.escalera e JOIN aud.vw_caso v ON v.caso = e.caso
        WHERE e.origen = ?""", origen).fetchall()
    tabla, ultima = {}, None
    for almacen, paso, nivel, marcado, vencio, ts in filas:
        fila = tabla.setdefault(str(almacen or "sin"), dict.fromkeys([k for k, _ in COLUMNAS], 0))
        clave = {"dueno": "dueno", "tomado": "tomado", "rezago": "rezago", "espera": "espera", "sin_dueno": "sin_dueno"}.get(paso)
        if paso == "nivel":
            clave = "n5" if int(nivel) == 5 else "n4"
        fila[clave or "otro"] += 1
        fila["marcado"] += 1 if marcado else 0
        fila["vencio"] += 1 if vencio else 0
        ultima = ts if ultima is None or (ts and ts > ultima) else ultima
    print("Escalera de M2 (capa «%s») · última vuelta que la movió: %s" % (origen, ultima.strftime("%d/%m %H:%M") if ultima else "ninguna"))
    print("  %-8s" % "almacén" + "".join("%15s" % t for _, t in COLUMNAS))
    for almacen in sorted(tabla):
        print("  %-8s" % almacen + "".join("%15d" % tabla[almacen][k] for k, _ in COLUMNAS))
    print("Últimos eventos de la escalera:")
    for caso, accion, ts, detalle in cur.execute("""
            SELECT TOP (?) caso, accion, ts, detalle FROM m2.evento
            WHERE origen = ? AND usuario = ? ORDER BY ts DESC, evento_id DESC""", eventos, origen, USUARIO).fetchall():
        print("  %s · %-10s · %s · %s" % (ts.strftime("%d/%m %H:%M"), accion, _txt(caso)[:40], _txt(detalle)))
    return tabla


if __name__ == "__main__":
    import argparse
    import sys
    a = argparse.ArgumentParser(description="Dice dónde está cada caso en la escalera de M2 (solo lee)")
    a.add_argument("--mostrar", action="store_true", help="la tabla por almacén y los últimos eventos")
    a.add_argument("--origen", default="prueba", choices=("prueba", "original"))
    a = a.parse_args()
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import base as B
    with B.conexion() as con:
        cur = con.cursor()
        if not hay_capa(cur):
            print("Falta la capa de la escalera (sql/16_m2_escalera.sql)")
            sys.exit(1)
        mostrar(cur, a.origen)
