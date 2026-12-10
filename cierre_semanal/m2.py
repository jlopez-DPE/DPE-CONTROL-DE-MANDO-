# -*- coding: utf-8 -*-
"""
m2.py — El motor de M2 «Actuar», bloque 2 (02/12/2026): decide si una accion del buzon entra, a que estado lleva el caso
y por que no, cuando no. Es logica pura: no lee la base, ni Drive, ni el SIC. Quien lo llama le da el caso, su estado y
quien es quien; lo que el motor devuelve se guarda en la capa de prueba (o, el dia del original, en la de verdad).

Plan con visto bueno de la direccion (planificacion/centro-de-mando/m2-plan.md, 01/12/2026) y el encargo
(prompt-centro-mando-m2.md, secciones 2 y 3). Lo que no estaba escrito y se decidio aqui va en DECIDIDO, al final.

LOS ESTADOS DE UN CASO EN M2 (aparte del estado del hallazgo, que sigue siendo del cierre)

    abierto               nadie ha hecho nada todavia, o le devolvieron el caso al dueño
    en_recuento           el dueño pidio un recuento a otra persona
    justificacion         el dueño justifico; espera que otra persona lo apruebe
    ajuste_visto_bueno    el dueño pidio el ajuste; espera el visto bueno del Encargado de Almacen
    ajuste_segunda_firma  espera la segunda firma (pasa del tope, o el Encargado conto la linea)
    ajuste_firmado        tiene sus firmas: espera «Ajustado en el SIC» con el numero del documento
    en_investigacion      el Coordinador lo esta investigando
    justificado · ajustado    terminados por M2 (el hallazgo lo cierra la revision cuando ya no se cumple)
    aceptado              terminado por una decision de politica «c» (pieza 4.5): el monto queda guardado para la Directiva

LAS ACCIONES Y QUIEN LAS HACE

    recontar            dueño · a otra persona, nunca a quien conto la linea; un recuento a la vez y solo si el caso
                        tiene producto (pieza 4.6: el WMS crea la tarea cuando el cierre la acepta)
    justificar          dueño · con una causa
    aprobar             el Coordinador (nivel 4); si justifico el, un Admin que no sea el
    ajustar             dueño · con una causa (pieza 4.6; obligatoria cuando AJUSTAR_PIDE_CAUSA)
    visto_bueno         Encargado de Almacen (dueño de Inventario de ese almacen)
    firmar              segunda firma: el titular; si el titular conto la linea, el alterno. Nunca quien conto, nunca el nivel 4
    devolver            quien tenia que aprobar, dar el visto bueno o firmar · con motivo · el caso vuelve al dueño
    ajustado_sic        quien registra en el SIC; si el conto la linea, su alterno · con el documento, que el cierre comprueba
    investigar          el Coordinador
    causa_encontrada    el Coordinador · el caso vuelve al dueño
    perdida_confirmada  el Coordinador · pasa a ajuste, con sus firmas
    tomar               el nivel 5, cuando el caso le llego por la escalera: se queda como dueño (bloque 3)
    devolver_plazo      quien tiene el caso despues de subir · con motivo · vuelve al dueño con plazo nuevo (bloque 3)
    politica            el usuario 1 (en el clon, tambien PRB1 a PRB3) · sobre un grupo que espera politica · b o c, con
                        su texto (pieza 4.5: decidir_politica, al final)

LA ESCALERA (bloque 3, m2_escalera.py) le dice al motor, en el momento de cada accion, quien mas puede moverlo: quien lo
tiene despues de subir (lo del dueño), y el alterno de la firma o del registro cuando su plazo ya le paso al titular.
"""

ESTADOS = ("abierto", "en_recuento", "justificacion", "ajuste_visto_bueno", "ajuste_segunda_firma", "ajuste_firmado",
           "en_investigacion", "justificado", "ajustado", "aceptado")
TERMINADOS = ("justificado", "ajustado", "aceptado")     # aceptado: por una decision de politica «c» (pieza 4.5)
ACCIONES = ("recontar", "justificar", "aprobar", "ajustar", "visto_bueno", "firmar", "devolver", "ajustado_sic",
            "investigar", "causa_encontrada", "perdida_confirmada", "tomar", "devolver_plazo")
ADMINS = ("1", "2")              # los usuarios 1 y 2 son los Admin (encargo, seccion 2)
DEL_DUENO = ("abierto", "en_recuento")
# Pieza 4.6 (09/12/2026, quien opera: «a, a, a, a», respuesta 3a): «Pedir el ajuste» lleva la causa, con la lista de
# «Justificar». La puerta del WMS la pide desde la 153; el cierre la exige desde que esa version se publico (10/12/2026).
# Si la V40 del clon vuelve a la 152, este valor vuelve a False el mismo dia: la 152 manda el ajuste sin causa.
AJUSTAR_PIDE_CAUSA = True

TEXTO_ESTADO = {
    "abierto": "Abierto", "en_recuento": "En recuento", "justificacion": "Justificación por aprobar",
    "ajuste_visto_bueno": "Ajuste: espera el visto bueno", "ajuste_segunda_firma": "Ajuste: espera la segunda firma",
    "ajuste_firmado": "Ajuste firmado: falta registrarlo en el SIC", "en_investigacion": "En investigación",
    "justificado": "Justificado", "ajustado": "Ajustado en el SIC", "aceptado": "Aceptado por política",
}


NO_SUBIO = {"dueno": "El caso no ha subido: sigue con su dueño.", "tomado": "El nivel 5 lo tomó: ahora es su dueño.",
            "rezago": "El rezago no sube: sigue con su dueño.", "sin_dueno": "El caso no tiene dueño en «Quién responde»."}


def _id(v):
    """Un numero de usuario como lo escribe el WMS: texto, en mayusculas, sin espacios; 6.0 es «6»."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip().upper()


def _txt(v):
    return "" if v is None else str(v).strip()


class Caso:
    """
    Lo que el motor necesita saber de un caso. `contaron`: los usuarios del WMS que contaron o recontaron sus lineas
    (de los conteos del WMS). `monto`: su valor hoy, en RD$. `abierto`: si la revision de hoy todavia lo ve.
    """

    def __init__(self, caso, almacen="", dueno="", nivel4="", encargado="", firma_titular="", firma_alterno="",
                 firma_desde=None, registra="", registra_alterno="", contaron=(), monto=0.0, abierto=True, en_espera=False,
                 lineas=(), nivel5=""):
        # lineas: [(articulo, almacen, diferencia)] de sus renglones abiertos: contra eso se mira el documento del SIC
        self.lineas = [(str(a).strip(), int(al) if al is not None else None, float(d or 0)) for a, al, d in lineas]
        self.caso = _txt(caso)
        self.almacen = _id(almacen)
        self.dueno, self.nivel4, self.encargado = _id(dueno), _id(nivel4), _id(encargado)
        self.nivel5 = _id(nivel5)
        self.firma_titular, self.firma_alterno = _id(firma_titular), _id(firma_alterno)
        self.firma_desde = firma_desde
        self.registra, self.registra_alterno = _id(registra), _id(registra_alterno)
        self.contaron = {_id(x) for x in contaron if _id(x)}
        self.monto = abs(float(monto or 0))
        self.abierto, self.en_espera = bool(abierto), bool(en_espera)


class Estado:
    """Donde esta un caso en M2. `justifico`: quien justifico (para que no se lo apruebe el mismo)."""

    def __init__(self, estado="abierto", justifico="", valor_congelado=None, recuento_a=""):
        self.estado = estado if estado in ESTADOS else "abierto"
        self.justifico, self.recuento_a = _id(justifico), _id(recuento_a)
        self.valor_congelado = valor_congelado

    def copia(self, **cambios):
        e = Estado(self.estado, self.justifico, self.valor_congelado, self.recuento_a)
        for k, v in cambios.items():
            setattr(e, k, v)
        return e


class Resultado:
    """
    Lo que decide el motor. aceptada: True (entra), False (no entra: `motivo` dice por que y el estado no cambia) o None
    (todavia no se puede decidir: el documento del SIC no ha llegado a la revision; la accion espera a la siguiente).
    """

    def __init__(self, aceptada, antes, despues, motivo="", detalle=""):
        self.aceptada, self.antes, self.despues = aceptada, antes, despues
        self.motivo, self.detalle = motivo, detalle

    def __repr__(self):
        return "<%s %s → %s %s>" % ({True: "entra", False: "no entra"}.get(self.aceptada, "espera"), self.antes.estado, self.despues.estado,
                                    self.motivo or self.detalle)


def necesita_segunda_firma(c):
    """El ajuste lleva segunda firma si pasa del tope del almacen, o si el Encargado de Almacen conto la linea."""
    if c.encargado and c.encargado in c.contaron:
        return True, "el Encargado de Almacén contó la línea"
    if c.firma_desde is not None and c.monto >= float(c.firma_desde):
        return True, "pasa del tope de RD$ %s" % format(float(c.firma_desde), ",.0f")
    return False, ""


def quien_firma(c):
    """La segunda firma: el titular; si el titular conto la linea, el alterno."""
    return c.firma_alterno if c.firma_titular and c.firma_titular in c.contaron else c.firma_titular


def quien_registra(c):
    """Quien registra «Ajustado en el SIC»: el de la configuracion; si el conto la linea, su alterno."""
    return c.registra_alterno if c.registra and c.registra in c.contaron else c.registra


def quien_aprueba(c, e):
    """La justificacion la aprueba el Coordinador (nivel 4); si justifico el, un Admin (que no sea el)."""
    if e.justifico and e.justifico == c.nivel4:
        return tuple(a for a in ADMINS if a != e.justifico)
    return (c.nivel4,) if c.nivel4 else ()


def decidir(accion, usuario, datos, c, e, comprobar_documento=None, esc=None):
    """
    Decide una accion. accion: una de ACCIONES; usuario: quien la hizo (numero del WMS); datos: {persona, causa, texto,
    motivo, documento}; c: Caso; e: Estado; comprobar_documento(caso, documento) -> (bien, motivo): mira en el SIC que el
    documento sea de ese producto, de ese almacen y por esa cantidad (solo lo pide «ajustado_sic»). Devuelve Resultado.
    esc: donde estaba el caso en la escalera cuando la persona hizo la accion (m2_escalera.Posicion). Sin ella (como antes
    del bloque 3), lo del dueño solo lo hace el dueño, la firma y el registro no pasan al alterno por vencidos, y «tomar» y
    «devolver_plazo» no entran.
    """
    accion, usuario, datos = _txt(accion), _id(usuario), datos or {}
    no = lambda motivo: Resultado(False, e, e, motivo)      # noqa: E731
    if accion not in ACCIONES:
        return no("No es una acción del Centro de mando.")
    if not usuario:
        return no("La acción no dice quién la hizo.")
    if not c.abierto:
        return no("El caso ya no está abierto: la revisión no lo encontró.")
    if c.en_espera:
        return no("Este caso espera una decisión de la Directiva.")
    if e.estado in TERMINADOS:
        return no("El caso ya se resolvió en el Centro de mando (%s)." % TEXTO_ESTADO[e.estado].lower())

    def en(*estados):
        return e.estado in estados

    def solo(quien, papel):
        if not quien:
            return "Falta en «Quién responde» quién es %s de este almacén." % papel
        if usuario not in (quien if isinstance(quien, tuple) else (quien,)):
            return "Esta acción la hace %s, no tú." % papel
        return ""

    def mal_estado():
        return no("El caso ya no está en ese paso: ahora está «%s»." % TEXTO_ESTADO[e.estado])

    alterno = esc.alterno if esc is not None else ""
    duenos = tuple(x for x in (esc.actuan if esc is not None else (c.dueno,)) if x)
    firman = tuple(x for x in (quien_firma(c), alterno if esc is not None and esc.paso == "firma" else "") if x)
    registran = tuple(x for x in (quien_registra(c), alterno if esc is not None and esc.paso == "registrar" else "") if x)

    if accion in ("recontar", "justificar", "ajustar"):
        if not en(*DEL_DUENO):
            return mal_estado()
        falta = solo(duenos, "el dueño del caso")
        if falta:
            return no(falta)
        if accion == "recontar":
            if e.estado == "en_recuento":           # pieza 4.6: un caso tiene como mucho un recuento abierto
                return no("Ya hay un recuento pedido%s: espera a que termine." % (" al usuario " + e.recuento_a if e.recuento_a else ""))
            if not c.lineas:                        # pieza 4.6: sin producto, el WMS no tiene que contar
                return no("Este caso no tiene producto: no se le puede pedir un recuento.")
            persona = _id(datos.get("persona"))
            if not persona:
                return no("Falta a quién se le pide el recuento.")
            if persona in c.contaron:
                return no("Esa persona contó la línea: el recuento lo hace otra.")
            return Resultado(True, e, e.copia(estado="en_recuento", recuento_a=persona), detalle="a %s" % persona)
        if accion == "justificar":
            causa = _txt(datos.get("causa"))
            if not causa:
                return no("Falta la causa.")
            return Resultado(True, e, e.copia(estado="justificacion", justifico=usuario), detalle=causa)
        causa = _txt(datos.get("causa"))            # pieza 4.6: la causa del ajuste (ver AJUSTAR_PIDE_CAUSA)
        if AJUSTAR_PIDE_CAUSA and not causa:
            return no("Falta la causa.")
        return Resultado(True, e, e.copia(estado="ajuste_visto_bueno"), detalle=causa)

    if accion == "aprobar":
        if not en("justificacion"):
            return mal_estado()
        if usuario == e.justifico:
            return no("Quien justifica no aprueba su propia justificación.")
        falta = solo(quien_aprueba(c, e), "el Coordinador" if e.justifico != c.nivel4 else "un Admin")
        return no(falta) if falta else Resultado(True, e, e.copia(estado="justificado"))

    if accion == "visto_bueno":
        if not en("ajuste_visto_bueno"):
            return mal_estado()
        falta = solo(c.encargado, "el Encargado de Almacén")
        if falta:
            return no(falta)
        lleva, porque = necesita_segunda_firma(c)
        if lleva:
            return Resultado(True, e, e.copia(estado="ajuste_segunda_firma"), detalle="lleva segunda firma: " + porque)
        return Resultado(True, e, e.copia(estado="ajuste_firmado", valor_congelado=round(c.monto, 2)), detalle="tu visto bueno basta")

    if accion == "firmar":
        if not en("ajuste_segunda_firma"):
            return mal_estado()
        if usuario in c.contaron:
            return no("Nunca se firma el ajuste de una línea que uno contó o recontó.")
        if usuario == c.nivel4:
            return no("El Coordinador no firma ajustes.")
        falta = solo(firman, "la segunda firma")
        return no(falta) if falta else Resultado(True, e, e.copia(estado="ajuste_firmado", valor_congelado=round(c.monto, 2)))

    if accion == "devolver":
        motivo = _txt(datos.get("motivo"))
        if not motivo:
            return no("Falta el motivo para devolverlo.")
        quien = {"justificacion": (quien_aprueba(c, e), "quien aprueba la justificación"),
                 "ajuste_visto_bueno": (c.encargado, "el Encargado de Almacén"),
                 "ajuste_segunda_firma": (firman, "la segunda firma")}.get(e.estado)
        if not quien:
            return mal_estado()
        falta = solo(quien[0], quien[1])
        return no(falta) if falta else Resultado(True, e, e.copia(estado="abierto", justifico=""), detalle=motivo)

    if accion == "ajustado_sic":
        if not en("ajuste_firmado"):
            return mal_estado() if e.estado.startswith("ajuste") else no("El ajuste todavía no tiene sus firmas.")
        falta = solo(registran, "quien registra en el SIC")
        if falta:
            return no(falta)
        documento = _txt(datos.get("documento"))
        if not documento:
            return no("Falta el número del documento del SIC.")
        if comprobar_documento is None:
            return no("Todavía no se puede comprobar el documento en el SIC.")
        bien, motivo = comprobar_documento(c, documento)
        if bien is None:            # el documento todavia no llego a la revision: la accion espera, no se rechaza
            return Resultado(None, e, e, motivo)
        return Resultado(True, e, e.copia(estado="ajustado"), detalle=documento) if bien else no(motivo)

    if accion in ("tomar", "devolver_plazo"):           # bloque 3: solo con la escalera, y con el caso en manos de su cadena
        if esc is None:
            return no("La escalera todavía no corre en este caso.")
        if not en(*DEL_DUENO):
            return mal_estado()
        if accion == "devolver_plazo":
            motivo = _txt(datos.get("motivo"))
            if not motivo:
                return no("Falta el motivo para devolverlo.")
            if esc.paso != "nivel":
                return no(NO_SUBIO.get(esc.paso, "El caso no ha subido."))
            falta = solo(esc.tiene, "quien tiene el caso ahora")
            return no(falta) if falta else Resultado(True, e, e.copia(), detalle=motivo)
        falta = solo(c.nivel5, "el nivel 5")
        if falta:
            return no(falta)
        if esc.paso == "tomado":
            return no("El caso ya lo tomó el nivel 5.")
        if esc.paso != "nivel" or esc.nivel != 5:
            return no("El caso todavía no ha llegado al nivel 5.")
        return Resultado(True, e, e.copia(), detalle="se queda como dueño")

    # investigar, causa_encontrada, perdida_confirmada: el Coordinador
    falta = solo(c.nivel4, "el Coordinador")
    if falta:
        return no(falta)
    if accion == "investigar":
        return Resultado(True, e, e.copia(estado="en_investigacion")) if en(*DEL_DUENO) else mal_estado()
    if not en("en_investigacion"):
        return mal_estado()
    if accion == "causa_encontrada":
        causa = _txt(datos.get("causa"))
        return Resultado(True, e, e.copia(estado="abierto"), detalle=causa) if causa else no("Falta la causa que se encontró.")
    return Resultado(True, e, e.copia(estado="ajuste_visto_bueno"), detalle="pérdida confirmada")


# ── El recuento pedido desde el Centro de mando (bloque 4, pieza 4.6, 09/12/2026) ──
#
# Quien opera, 09/12/2026 («a, a, a, a»): la tarea de recuento del WMS nace cuando el cierre acepta «Pedir recuento»,
# asignada a quien eligio el dueño. El cierre la sigue en la copia del WMS que carga (la del original): si cuadra, la
# revision cierra el caso, como siempre; si no cuadra, o si el WMS la cancela (a las 120 horas, «No Cumplimiento»), el caso
# vuelve a su dueño. El plazo no se detiene mientras tanto.

TERMINADOS_WMS = ("Finalizado", "Cerrado", "Cerrado con Ajuste")        # los estados de un conteo que ya se hizo
CANCELADOS_WMS = ("Cancelado", "Cancelado - No Cumplimiento")           # los de un conteo que no se hizo
TEXTO_RECUENTO = {
    "pedido": "Recuento pedido al usuario %s.",
    "en_curso": "Recuento pedido al usuario %s · abierto.",
    "hecho": "Recontado por el usuario %s: la diferencia sigue.",
    "no_hecho": "El recuento del usuario %s no se hizo: el WMS lo canceló.",
}
EVENTO_RECUENTO = {"hecho": "recuento_hecho", "no_hecho": "recuento_no_hecho"}     # en m2.evento, firmados por el cierre


def fin_de_recuento(estados):
    """
    En que va un recuento, por los estados del WMS de sus tareas (la que se pidio y las que salieron de ella al reenviarla):
    «pedido» (el WMS todavia no la muestra), «en_curso» (alguna sigue abierta), «no_hecho» (todas se cancelaron) o
    «hecho» (todas terminaron y alguna se conto).
    """
    estados = [_txt(x) for x in estados]
    if not estados:
        return "pedido"
    if any(x not in TERMINADOS_WMS + CANCELADOS_WMS for x in estados):
        return "en_curso"
    return "no_hecho" if all(x in CANCELADOS_WMS for x in estados) else "hecho"


# ── Quien puede que (bloque 4, pieza 4.2, 08/12/2026) ─────────────────────────
#
# Direccion, 07/12/2026: «El cierre publica quien puede que: si. La puerta del WMS rechaza lo que no puede ser, y el cierre
# vuelve a comprobar todo al recibir la accion.» Las reglas son las de decidir(), y solo las de decidir(): se le pregunta a
# el, persona por persona y accion por accion, con un dato de muestra para lo que pide un dato. Lo que no depende de la
# persona sino de lo que escriba (a quien se le pide el recuento, el documento del SIC) lo vuelve a mirar el cierre al
# recibir la accion: el recuento no puede ir a quien conto (eso lo dice `contaron`), y el documento se comprueba en el SIC.

_MUESTRA = {"persona": "\x00NADIE", "causa": "muestra", "texto": "muestra", "motivo": "muestra", "documento": "1"}


def _candidatos(c, e, esc=None):
    """Todos los que podrian hacer algo con el caso: los de su configuracion, los de la escalera y los Admin."""
    gente = [c.dueno, c.nivel4, c.nivel5, c.encargado, c.firma_titular, c.firma_alterno, c.registra, c.registra_alterno, e.justifico]
    gente += list(ADMINS)
    if esc is not None:
        gente += [esc.tiene, esc.alterno] + list(esc.actuan)
    return sorted({_id(x) for x in gente if _id(x)})


def puede(c, e, esc=None):
    """
    {usuario: [acciones]}: quien puede hacer que con el caso ahora, segun decidir() (las mismas reglas, sin repetirlas).
    Sin montos: solo numeros de usuario y nombres de accion. Un caso cerrado, en espera de politica o terminado en M2: {}.
    El documento del SIC se da por bueno (aqui solo se pregunta si a esa persona le toca registrarlo).
    """
    out = {}
    for u in _candidatos(c, e, esc):
        hace = [a for a in ACCIONES
                if decidir(a, u, _MUESTRA, c, e, comprobar_documento=lambda _c, _d: (True, ""), esc=esc).aceptada]
        if hace:
            out[u] = hace
    return out


# ── La decision de politica (bloque 4, pieza 4.5, 08/12/2026) ────────────────
#
# Lo que espera politica es un grupo: los casos que aparta una misma excepcion (ctl.excepcion). Direccion, 03/12/2026: la
# decision la registra el usuario 1, sobre el grupo entero, con su texto, eligiendo b o c. Quien opera, 08/12/2026: «b» da
# 7 dias habiles desde la decision, como un caso nuevo (respuesta 2a); en el clon, PRB1 a PRB3 tambien pueden registrarla,
# como en la puerta de 4.3 (respuesta 3b).
#     b   cada caso sale de la espera y va al dueño de su area y almacen, con 7 dias desde la decision
#     c   cada caso termina en M2 como «aceptado por politica»; su monto queda guardado para el resumen de la Directiva

ACCION_POLITICA = "politica"     # la accion del buzon; no esta en ACCIONES: no es sobre un caso, sino sobre un grupo
QUIEN_DECIDE_POLITICA = "1"
PRUEBAS = ("PRB1", "PRB2", "PRB3")   # solo en la capa de prueba (el clon)
OPCIONES_POLITICA = {"b": "abierto", "c": "aceptado"}      # la opcion y el estado en que deja cada caso
TEXTO_POLITICA_MIN = 10
PREFIJO_GRUPO = "politica|"      # el «caso» de la accion: politica|<numero de la excepcion>


def grupo_de_accion(caso):
    """El numero del grupo de una accion de politica («politica|7» → «7»), o «» si no es de ese formato."""
    t = _txt(caso)
    g = t[len(PREFIJO_GRUPO):] if t.lower().startswith(PREFIJO_GRUPO) else ""
    return g if g.isdigit() else ""


def decidir_politica(usuario, datos, origen, esperan):
    """
    Decide una decision de politica. usuario: quien la registro (numero del WMS); datos: {opcion, texto}; origen: la capa
    («prueba» u «original»); esperan: los casos del grupo que todavia esperan una decision en esa capa. Devuelve
    (aceptada, motivo, opcion, texto). Funcion pura: quien llama aplica la decision a cada caso.
    """
    usuario, datos = _id(usuario), datos or {}
    opcion, texto = _txt(datos.get("opcion")).lower(), _txt(datos.get("texto"))
    if not usuario:
        return False, "La decisión no dice quién la registró.", opcion, texto
    if usuario != QUIEN_DECIDE_POLITICA and not (origen == "prueba" and usuario in PRUEBAS):
        return False, "La decisión de política la registra el usuario %s." % QUIEN_DECIDE_POLITICA, opcion, texto
    if opcion not in OPCIONES_POLITICA:
        return False, "La decisión es b (van a su dueño) o c (se aceptan por política).", opcion, texto
    if len(texto) < TEXTO_POLITICA_MIN:
        return False, "La decisión lleva un texto de %d letras o más." % TEXTO_POLITICA_MIN, opcion, texto
    if not esperan:
        return False, "Ese grupo ya no tiene casos que esperen una decisión.", opcion, texto
    return True, "", opcion, texto


DECIDIDO = """
Lo que decidi al escribir el motor y no estaba escrito (va al informe para que la direccion lo confirme o lo cambie):
1. El Encargado de Almacen del visto bueno es el dueño del area Inventario de ese almacen (en el 101 y el 102, el de su
   empresa). La tabla de «Quien responde» no tiene un campo propio para el.
2. El visto bueno del Encargado que conto la linea vale, pero el ajuste pasa a la segunda firma (decision del 01/12 para
   el 202: «si el Encargado conto, va a la segunda firma»), en todos los almacenes.
3. «Quien conto la linea» son los usuarios asignados a los conteos del caso y a sus recuentos (UsuarioAsignado del WMS).
4. Devolver deja el caso «abierto» con el dueño, y borra quien justifico.
5. Investigar, causa encontrada y perdida confirmada: solo el Coordinador del almacen. «Tomarlo» y «devolver con plazo»
   van con la escalera (bloque 3).
6. Una accion sobre un caso que ya no esta abierto, que espera politica o que M2 ya termino, no entra: dice por que.
7. Sin la comprobacion del documento en el SIC, «Ajustado en el SIC» no entra (no se da por bueno sin mirarlo).
8. El documento se compara como la R12: por master y edificio (el 101 y el 102 son uno), con el margen de la R12
   (0.5 unidades o el 2 %), y tiene que ser de ajuste (clases 8, 9, 17 o 18). Si la revision todavia no lo ve, la accion
   espera; a las 24 horas sin aparecer, no entra.
9. Las acciones se deciden en el orden en que la gente las hizo (la hora del WMS), no en el que llegan al cierre.
10. Un almacen sin su propio tope de segunda firma usa el primer tope de firma del cierre (RD$ 5,000).
11. La decision de politica cubre los casos del grupo que esperaban cuando se registro (los detectados antes de esa hora).
    Lo que la excepcion aparte despues vuelve a formar el grupo y espera su propia decision.
12. Con «c», el caso deja de publicarse: sale de las portadas y de lo que espera politica. Su monto del momento de la
    decision queda en m2.caso (valor_congelado) para el resumen semanal de la Directiva (M3).
13. «b» no entra a la tanda del rezago aunque se haya detectado antes de la fecha de arranque: sus 7 dias cuentan desde
    la decision.
14. (4.6) Un caso tiene como mucho un recuento abierto: «Pedir recuento» no entra mientras el caso esta «en recuento». El
    dueño puede, mientras tanto, justificar o pedir el ajuste, como antes.
15. (4.6) Un caso sin producto (el conteo que sigue abierto) no admite recuento: el WMS no tendria que contar.
16. (4.6) El cierre sigue el recuento solo en la capa del original: la copia del WMS que carga es la del original, asi que
    una tarea del clon nunca se ve. En el clon el caso se queda «en recuento» hasta que el dueño haga otra cosa.
17. (4.6) Un recuento reenviado (cerrado con recuento) sigue en su tarea nueva; termina cuando ninguna de sus tareas esta
    abierta. Si todas se cancelaron, «no se hizo»; si alguna se conto y el caso sigue abierto, «la diferencia sigue».
"""
