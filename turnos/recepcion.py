# -*- coding: utf-8 -*-
"""
recepcion.py - Las reglas de la recepción, sin base ni red (corte 2, F2).

Lo que el WMS decidía en Turnos_Logica.js pasa aquí con las mismas reglas (y paridad probada en el
banco): lo pendiente de una OC por las dos vías, las OC por mes, la clave de la factura repetida, el
armado de la REC (lo marcado, lo que no vino, lo no esperado retenido), el reparto de la OC más
vieja a la más nueva, las transiciones del turno, el formato de los IDs, la referencia que el cierre
parte por « - », los textos de los avisos y los datos que viajan al WMS en cada copia.
La persistencia está en repositorio_rec.py; el proceso (quién hace qué y cuándo) en atencion.py.
"""
import calendar
import html
import re
from datetime import date, timedelta

ESTADOS = ("Creada", "Existencia pendiente", "Existencia en curso", "Existencia con diferencia", "Existencia cerrada",
           "Llegada en curso", "Llegada contada", "Recibida", "Cancelada")       # etapa 5: «Llegada contada» = el equipo terminó; falta la confirmación del encargado
ESTADO_WMS = {"espera": "En espera", "atencion": "En atención", "atendido": "Atendido", "rechazado": "Rechazado sin OC", "cancelado": "Cancelado"}
TOLERANCIA = 0.01
COMENTARIO_NO_ESPERADO = "No esperado – pendiente de autorización de Compras"
COMENTARIO_NO_VINO = "No vino"
VENTANA_SIN_DATOS_DIAS = 30


# ── números y textos ─────────────────────────────────────────────────────────
def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _r4(v):
    return round(float(v) + 0.0, 4)


def _txt(v):
    return str("" if v is None else v).replace("'", "").strip()


def _hhmm(iso):
    return str(iso or "")[11:16]


def normalizar_factura(v):
    return re.sub(r"\s+", " ", str("" if v is None else v)).strip().upper()


def clave_documento(v):
    """Solo letras y números, sin ceros al frente (D11/D12): lo mismo que turnosClaveFactura."""
    return re.sub(r"^0+", "", re.sub(r"[^A-Z0-9]", "", normalizar_factura(v)))


def clave_factura(rnc, proveedor_id, factura):
    """RNC|documento, o DPE:proveedor|documento si el proveedor no tiene RNC (turnosClaveDuplicado)."""
    r = re.sub(r"\D", "", str("" if rnc is None else rnc))
    return (r if r else "DPE:" + str("" if proveedor_id is None else proveedor_id).strip()) + "|" + clave_documento(factura)


def referencia_rec(nombre, ddmm):
    """«REC - <nombre> - dd/MM», que el cierre parte por « - »; un « - » dentro del nombre se vuelve « – »."""
    return "REC - " + str(nombre or "").strip().replace(" - ", " – ") + " - " + ddmm


def rec_id(prefijo, momento, secuencia):
    """REC-yyyyMMdd-HHmm-NNN, el mismo formato de crearTareaConteo, pero NNN viene de una secuencia (sin azar)."""
    return "%s-%s-%03d" % (prefijo, momento.strftime("%Y%m%d-%H%M"), int(secuencia))


# ── lo pendiente de las OC (paridad con turnosCalcularPendiente) ─────────────
def lineas_desde_sql(filas):
    """Filas de la consulta (claves como las devuelve el SIC) -> líneas de pendiente_por_oc."""
    salida = []
    for r in filas or []:
        l = {"orden": str(r.get("OrdenID")), "fecha": str(r.get("Fecha") or "")[:10], "referencia": _txt(r.get("ReferenciaID")),
             "articuloId": _txt(r.get("ArticuloID")), "masterId": _txt(r.get("MasterID")) or _txt(r.get("ArticuloID")), "factor": _num(r.get("Factor")) or 1.0,
             "descripcion": r.get("Descripcion") or "", "masterNombre": r.get("MasterNombre") or "", "umb": (r.get("UMB") or "").strip(),
             "cantidad": _num(r.get("Cantidad")), "oferta": _num(r.get("Oferta")), "recCantidad": _num(r.get("RecCantidad")), "recOferta": _num(r.get("RecOferta"))}
        if "ProveedorID" in r:
            l["proveedorId"] = _txt(r.get("ProveedorID"))
            l["proveedorNombre"] = re.sub(r"\s+", " ", str(r.get("ProveedorNombre") or "")).strip()
            l["rnc"] = _txt(r.get("RNC"))
        salida.append(l)
    return salida


def pendiente_por_oc(lineas_oc, recs):
    """
    Una fila por OC y master con lo pendiente del SIC (cantidad + oferta − recibido − oferta recibida, al master
    con el factor) menos lo reservado por las REC abiertas de las dos vías (`recs`: {conteoId, estado, entradaERP,
    estadoLogistica, lineas: [{masterId, esperado, recibido, ordenes: [{orden, cantidad?}]}]}).
    Lo reservado se reparte de la OC más vieja a la más nueva; una REC cancelada o ya con entrada no descuenta.
    """
    por_clave, orden = {}, []
    for l in lineas_oc or []:
        master = _txt(l.get("masterId") or l.get("articuloId"))
        k = str(l["orden"]) + "|" + master
        pend = (_num(l.get("cantidad")) + _num(l.get("oferta"))) - (_num(l.get("recCantidad")) + _num(l.get("recOferta")))
        if k not in por_clave:
            por_clave[k] = {"orden": str(l["orden"]), "fecha": str(l.get("fecha") or ""), "referencia": l.get("referencia") or "", "masterId": master,
                            "descripcion": l.get("masterNombre") or l.get("descripcion") or "", "umb": l.get("umb") or "", "articulos": [],
                            "pendienteSIC": 0.0, "reservado": 0.0, "pendiente": 0.0, "recs": []}
            orden.append(k)
        por_clave[k]["pendienteSIC"] += max(0.0, pend) * (_num(l.get("factor")) or 1.0)
        if str(l.get("articuloId")) not in por_clave[k]["articulos"]:
            por_clave[k]["articulos"].append(str(l.get("articuloId")))
    resto = {k: por_clave[k]["pendienteSIC"] for k in orden}
    for rec in sorted(recs or [], key=lambda r: str(r.get("conteoId") or "")):
        if str(rec.get("estado") or "").startswith("Cancelad"):
            continue
        if rec.get("entradaERP") or str(rec.get("estadoLogistica") or "").strip() == "Exportado ERP":
            continue
        for ln in rec.get("lineas") or []:
            master = _txt(ln.get("masterId"))
            recibido = ln.get("recibido")
            recibido = None if recibido in (None, "") else _num(recibido)
            queda = recibido if recibido is not None else _num(ln.get("esperado"))
            ocs = []
            for o in ln.get("ordenes") or []:
                k = str(o.get("orden")) + "|" + master
                if k in por_clave:
                    cant = o.get("cantidad")
                    ocs.append({"orden": str(o.get("orden")), "cantidad": None if cant in (None, "") else _num(cant), "k": k})
            ocs.sort(key=lambda o: (por_clave[o["k"]]["fecha"], o["orden"]))
            for o in ocs:
                if queda <= 0:
                    break
                k = o["k"]
                tope = o["cantidad"] if o["cantidad"] is not None else resto[k]
                toma = max(0.0, min(queda, tope, resto[k]))
                if toma > 0:
                    por_clave[k]["reservado"] += toma
                    resto[k] -= toma
                    queda -= toma
                    if rec.get("conteoId") not in por_clave[k]["recs"]:
                        por_clave[k]["recs"].append(rec.get("conteoId"))
    salida = []
    for k in orden:
        f = por_clave[k]
        f["pendienteSIC"] = _r4(f["pendienteSIC"])
        f["reservado"] = _r4(f["reservado"])
        f["pendiente"] = _r4(max(0.0, f["pendienteSIC"] - f["reservado"]))
        salida.append(f)
    return salida


def compartir_ocs(recs, compartidas):
    """
    04/11 (decisión del usuario: «solo para la OC del chofer»): una REC abierta del servicio aparta lo esperado (o lo contado, si ya
    contó la llegada), menos para el camión que trae la misma OC: para las OC de `compartidas` (las que su chofer marcó o avisó)
    aparta solo lo que ya contó. Así dos camiones con la misma OC se reciben a la vez, y los de OC distintas no se estorban.
    Las recibidas no cambian. Devuelve `recs` con las líneas afectadas partidas por OC, en la forma de pendiente_por_oc.
    """
    compartidas = {str(o) for o in (compartidas or ())}
    if not compartidas:
        return list(recs or [])
    salida = []
    for rec in recs or []:
        if rec.get("estado") == "Recibida" or not any(str(o.get("orden")) in compartidas for ln in rec.get("lineas") or [] for o in ln.get("ordenes") or []):
            salida.append(rec)
            continue
        lineas = []
        for ln in rec.get("lineas") or []:
            ords = ln.get("ordenes") or []
            if not any(str(o.get("orden")) in compartidas for o in ords):
                lineas.append(ln)
                continue
            recibido = ln.get("recibido")
            contado = {}
            if recibido not in (None, ""):                     # lo contado, de la OC más vieja a la más nueva (lo que sobra, a la última)
                queda = _num(recibido)
                fechas = ln.get("fechas") or {}
                orden_f = sorted(ords, key=lambda o: (str(fechas.get(str(o.get("orden"))) or ""), str(o.get("orden"))))
                for o in orden_f:
                    toma = max(0.0, min(queda, _num(o.get("cantidad"))))
                    contado[str(o.get("orden"))] = toma
                    queda -= toma
                if queda > TOLERANCIA and orden_f:
                    contado[str(orden_f[-1].get("orden"))] += queda
            for o in ords:
                k = str(o.get("orden"))
                lineas.append({"masterId": ln.get("masterId"), "esperado": 0.0 if k in compartidas else _num(o.get("cantidad")),
                               "recibido": contado.get(k) if contado else None, "ordenes": [dict(o)]})
        salida.append(dict(rec, lineas=lineas))
    return salida


def restar_meses(hoy_iso, meses):
    """'yyyy-MM-dd' menos `meses` meses de calendario (el 31/03 menos 1 es el 28 o 29/02)."""
    a, m, d = int(hoy_iso[:4]), int(hoy_iso[5:7]) - 1, int(hoy_iso[8:10])
    total = a * 12 + m - int(meses or 0)
    ya, ym = total // 12, total % 12
    ultimo = calendar.monthrange(ya, ym + 1)[1]
    return "%04d-%02d-%02d" % (ya, ym + 1, min(d, ultimo))


def restar_dias(hoy_iso, dias):
    return (date.fromisoformat(str(hoy_iso)[:10]) - timedelta(days=int(dias or 0))).isoformat()


def ocs_desde(filas, desde_iso, hoy_iso):
    """Las OC con pendiente desde `desde_iso` (fecha de la OC), las más recientes primero, y cuántas más antiguas quedan."""
    ocs, lista = {}, []
    for f in filas or []:
        if f["pendiente"] <= TOLERANCIA:
            continue
        if f["orden"] not in ocs:
            ocs[f["orden"]] = {"orden": f["orden"], "fecha": f["fecha"], "referencia": f.get("referencia") or "", "lineas": []}
            lista.append(ocs[f["orden"]])
        ocs[f["orden"]]["lineas"].append(f)
    hoy = date.fromisoformat(str(hoy_iso or desde_iso)[:10])
    for o in lista:
        try:
            o["dias"] = (hoy - date.fromisoformat(str(o["fecha"])[:10])).days
        except ValueError:
            o["dias"] = None
    lista.sort(key=lambda o: (str(o["fecha"]), str(o["orden"])), reverse=True)
    desde = str(desde_iso)[:10]
    dentro = [o for o in lista if str(o["fecha"])[:10] >= desde]
    return {"ocs": dentro, "masAntiguas": len(lista) - len(dentro), "desde": desde}


# ── la atención: una sola lista de productos ─────────────────────────────────
def consolidar(filas, desde_iso=None, incluir=()):
    """
    Lo que ve el encargado (plan 6, atención): un renglón por master con el pendiente total y sus OC de la más
    vieja a la más nueva; solo las OC con fecha desde `desde_iso` (la ventana P90 del proveedor, o «un mes más atrás»),
    más las de `incluir` aunque sean más viejas (04/11: la OC que avisó o marcó el chofer siempre aparece).
    """
    incluir = {str(o) for o in (incluir or ())}
    por_master, orden = {}, []
    for f in filas or []:
        if f["pendiente"] <= TOLERANCIA:
            continue
        if desde_iso and str(f["fecha"])[:10] < str(desde_iso)[:10] and str(f["orden"]) not in incluir:
            continue
        m = f["masterId"]
        if m not in por_master:
            por_master[m] = {"master_id": m, "descripcion": f["descripcion"] or m, "umb": f["umb"], "articulos": list(f["articulos"]), "pendiente": 0.0, "ocs": []}
            orden.append(m)
        por_master[m]["pendiente"] += f["pendiente"]
        por_master[m]["ocs"].append({"orden": f["orden"], "fecha": f["fecha"], "pendiente": f["pendiente"]})
        for a in f["articulos"]:
            if a not in por_master[m]["articulos"]:
                por_master[m]["articulos"].append(a)
    salida = []
    for m in orden:
        p = por_master[m]
        p["pendiente"] = _r4(p["pendiente"])
        p["ocs"].sort(key=lambda o: (str(o["fecha"]), str(o["orden"])))
        salida.append(p)
    salida.sort(key=lambda p: p["descripcion"].upper())
    return salida


def _cuando(momento, hoy_iso):
    m = str(momento or "")
    if len(m) < 16:
        return ""
    dia = "hoy" if (hoy_iso and m[:10] == str(hoy_iso)[:10]) else "el %s/%s" % (m[8:10], m[5:7])
    return "%s a las %s" % (dia, m[11:16])


def _nombres(lista, tope=2):
    vistos = []
    for n in lista:
        n = re.sub(r"\s+", " ", str(n or "")).strip()
        if n and n not in vistos:
            vistos.append(n)
    if len(vistos) > tope:
        return ", ".join(vistos[:tope]) + " y %d más" % (len(vistos) - tope)
    return " y ".join(vistos)


def estado_ocs_chofer(ordenes, filas, recs_oc, hoy_iso=None):
    """
    04/11 (caso COMBOS): cómo está cada OC que avisó o marcó el chofer, para los avisos de «¿Qué trae?».
    filas: la salida de pendiente_por_oc (todas las fechas); recs_oc: las REC del servicio con esas OC
    (repositorio_rec.recs_de_ocs: rec_id, estado, orden_oc, turno_numero, creada_en, recibida_en, descripcion).
    estado: libre (nadie la ha recibido: como siempre, sin aviso), parcial (una REC recibida se llevó una parte; aquí
    está lo que falta) o completa (ya no le queda pendiente); `abiertas`: otras REC que la están recibiendo ahora
    (informativo: con «apartar solo lo contado» los dos camiones se reciben a la vez). Devuelve
    [{orden, estado, pendiente, recibida, abiertas, avisos: [{tipo, texto}]}] en el orden de `ordenes`.
    """
    salida = []
    for o in [str(x) for x in (ordenes or []) if str(x).strip()]:
        if any(s["orden"] == o for s in salida):
            continue
        mias = [f for f in filas or [] if str(f["orden"]) == o]
        pendiente = _r4(sum(_num(f["pendiente"]) for f in mias))
        de_oc = [r for r in recs_oc or [] if str(r.get("orden_oc")) == o]
        recibidas, abiertas = {}, {}
        for r in de_oc:
            destino = recibidas if r.get("estado") == "Recibida" else abiertas
            x = destino.setdefault(r["rec_id"], {"rec_id": r["rec_id"], "turno": r.get("turno_numero"), "momento": r.get("recibida_en") or r.get("creada_en"),
                                                 "productos": []})
            x["productos"].append(r.get("descripcion") or r.get("master_id"))
        ultima = max(recibidas.values(), key=lambda x: (str(x["momento"] or ""), x["rec_id"])) if recibidas else None
        abiertas_l = sorted(abiertas.values(), key=lambda x: str(x["momento"] or ""))

        def turno_txt(x):                      # L1 (04/11): en el piso, el turno; el número de REC queda para la oficina
            return " (turno %s)" % x["turno"] if x.get("turno") not in (None, "") else ""

        def quien_txt(x):
            return "El turno %s" % x["turno"] if x.get("turno") not in (None, "") else "Otra recepción"

        productos = _nombres((ultima or {}).get("productos") or [p for x in abiertas_l for p in x["productos"]] or [f.get("descripcion") for f in mias])
        traiga = ("Si trae %s, agréguelo en el paso 3 o rechace el turno." % productos) if productos else \
            "Si trae algo de esa OC, agréguelo en el paso 3 o rechace el turno."
        avisos = []
        if pendiente <= TOLERANCIA:
            estado = "completa"
            if ultima:
                avisos.append({"tipo": "completa", "texto": "La OC %s ya se recibió completa %s%s. %s" % (o, _cuando(ultima["momento"], hoy_iso), turno_txt(ultima), traiga)})
            elif abiertas_l:
                avisos.append({"tipo": "completa", "texto": "%s ya contó todo lo de la OC %s. %s" % (quien_txt(abiertas_l[0]), o, traiga)})
            else:
                avisos.append({"tipo": "completa", "texto": "La OC %s ya no tiene nada pendiente. %s" % (o, traiga)})
        else:
            estado = "parcial" if ultima else "libre"
            if ultima:
                avisos.append({"tipo": "parcial", "texto": "De la OC %s ya se recibió una parte %s%s: aquí está lo que falta." % (o, _cuando(ultima["momento"], hoy_iso), turno_txt(ultima))})
            for x in abiertas_l:
                avisos.append({"tipo": "en_curso", "texto": "%s también está recibiendo la OC %s." % (quien_txt(x), o)})
        salida.append({"orden": o, "estado": estado, "pendiente": pendiente, "recibida": ultima, "abiertas": abiertas_l, "avisos": avisos})
    return salida


def repartir_fifo(cantidad, ocs):
    """Reparte `cantidad` entre las OC (ya ordenadas de la más vieja a la más nueva) hasta el pendiente de cada una."""
    queda, salida = _num(cantidad), []
    for o in ocs:
        toma = max(0.0, min(queda, _num(o["pendiente"])))
        salida.append({"orden": o["orden"], "fecha": o.get("fecha", ""), "pendiente_sic": _r4(_num(o["pendiente"])), "cantidad": _r4(toma)})
        queda -= toma
    if queda > TOLERANCIA and salida:
        salida[-1]["cantidad"] = _r4(salida[-1]["cantidad"] + queda)     # lo que sobra va a la OC más nueva
    return salida


def armar_rec(productos, marcados, no_esperados, catalogo=None):
    """
    Las líneas de la REC. productos: la salida de consolidar(); marcados: [master_id] que trae la factura;
    no_esperados: [{articulo_id, descripcion, umb}] (se validan contra `catalogo`, {articulo_id: {descripcion, umb}}, si viene).
    Lo no marcado queda como «no vino» (vino=False) sin borrarse; lo no esperado queda retenido (autorizacion pendiente).
    Devuelve {lineas, errores}.
    """
    errores, lineas = [], []
    marcados = {str(m).strip() for m in (marcados or []) if str(m).strip()}
    por_master = {p["master_id"]: p for p in productos or []}
    for m in marcados:
        if m not in por_master:
            errores.append("El producto %s no está entre los pendientes del proveedor." % m)
    if not marcados and not (no_esperados or []):
        errores.append("Marque al menos un producto que traiga la factura.")
    orden = 0
    for p in productos or []:
        orden += 1
        vino = p["master_id"] in marcados
        lineas.append({"master_id": p["master_id"], "descripcion": p["descripcion"], "umb": p["umb"], "articulos": list(p.get("articulos") or []),
                       "esperado": p["pendiente"], "vino": vino, "no_esperado": False, "autorizacion": "",
                       "comentario": "" if vino else COMENTARIO_NO_VINO, "orden": orden, "ocs": repartir_fifo(p["pendiente"], p["ocs"])})
    vistos = set()
    for n in no_esperados or []:
        aid = _txt(n.get("articulo_id") or n.get("articuloId"))
        if not re.match(r"^[A-Za-z0-9]{1,20}$", aid):
            errores.append("Código de producto no válido: %s" % aid)
            continue
        if aid in vistos:
            continue
        vistos.add(aid)
        ficha = (catalogo or {}).get(aid) if catalogo is not None else None
        if catalogo is not None and not ficha:
            errores.append("El producto %s no está en el catálogo de masters activos." % aid)
            continue
        if aid in por_master:
            # Ya está entre los pendientes: va como marcado, no como no esperado.
            for l in lineas:
                if l["master_id"] == aid:
                    l["vino"], l["comentario"] = True, ""
            continue
        orden += 1
        lineas.append({"master_id": aid, "descripcion": (ficha or {}).get("descripcion") or n.get("descripcion") or aid, "umb": (ficha or {}).get("umb") or n.get("umb") or "",
                       "articulos": [aid], "esperado": 0.0, "vino": True, "no_esperado": True, "autorizacion": "pendiente",
                       "comentario": COMENTARIO_NO_ESPERADO, "orden": orden, "ocs": []})
    return {"lineas": lineas, "errores": errores}


def transporte_datos(turno, fotos_urls, llegada_texto):
    """Transporte_Datos de la REC: placa, chofer, docs, fotos (lo que lee el cierre) y lo demás que ignora."""
    return {"placa": turno.get("placa") or "", "chofer": turno.get("chofer") or "", "docs": [d for d in [turno.get("factura")] if d],
            "fotos": [u for u in (fotos_urls or []) if u], "turno": turno.get("id") or turno.get("turno_id") or "", "llegada": llegada_texto or "",
            "placa_motivo": turno.get("placa_motivo") or ""}


def tamano_rec(lineas):
    """Líneas y unidades esperadas (para el evento «atendido» y la duración por tamaño)."""
    marcadas = [l for l in lineas if l.get("vino")]
    return {"lineas": len(marcadas), "unidades": _r4(sum(_num(l.get("esperado")) for l in marcadas))}


# ── el turno: las mismas transiciones que turnosTransicion del WMS ──────────
def transicion(estado_cola, accion, usuario_id, atendido_por="", es_admin=False, rec_cancelada=False):
    """(ok, nuevo_estado, error) sobre el estado_cola del servicio: espera, atencion, atendido, rechazado, cancelado."""
    e = str(estado_cola or "")
    mio = str(atendido_por or "") != "" and str(atendido_por or "") == str(usuario_id or "")
    nombre = ESTADO_WMS.get(e, e)
    if accion == "atender":
        if e == "espera":
            return True, "atencion", ""
        if e == "atencion" and mio:
            return True, "atencion", ""
        return False, e, "Otro usuario está atendiendo este turno." if e == "atencion" else "El turno ya no está en espera (%s)." % nombre
    if accion == "soltar":
        if e != "atencion":
            return False, e, "El turno no está en atención."
        return (True, "espera", "") if (mio or es_admin) else (False, e, "Solo quien lo atiende, o un ADMIN, puede soltarlo.")
    if accion in ("crear_rec", "rechazar"):
        if e != "atencion":
            return False, e, "Primero hay que tomar el turno con «Atender»."
        if not mio:
            return False, e, "Este turno lo está atendiendo otro usuario."
        return True, ("atendido" if accion == "crear_rec" else "rechazado"), ""
    if accion == "cancelar":
        if e == "espera":
            return True, "cancelado", ""
        if e == "atencion":
            return (True, "cancelado", "") if (mio or es_admin) else (False, e, "Este turno lo está atendiendo otro usuario.")
        if e == "atendido":
            if not es_admin:
                return False, e, "Un turno atendido solo lo cancela un ADMIN."
            return (True, "cancelado", "") if rec_cancelada else (False, e, "Primero hay que cancelar su REC.")
        return False, e, "El turno ya está cerrado (%s)." % nombre
    return False, e, "Acción desconocida: %s" % accion


# ── textos de los avisos (HTML de Telegram: todo lo que viene del chofer va escapado) ──
def texto_turno_nuevo(turno, modo="miniapp"):
    """Un dato por renglón; el detalle se pide con el botón (regla de los mensajes cortos)."""
    viene = turno.get("proveedor_nombre") or turno.get("empresa_texto") or "no lo dijo"
    placa = turno.get("placa") or turno.get("placa_motivo_texto") or turno.get("placa_motivo") or "sin placa"
    lineas = ["<b>Turno %s</b> · almacén %s" % (html.escape(str(turno["numero"])), html.escape(str(turno["almacen"]))),
              "Dice venir de: %s" % html.escape(str(viene)),
              "Llegó %s · placa %s · factura %s" % (_hhmm(turno.get("llegada")), html.escape(str(placa)), html.escape(str(turno.get("factura") or "")))]
    if turno.get("ocs_declaradas"):                                                      # C9 (29/10)
        lineas.append("Dice traer la OC %s" % html.escape(", ".join(str(o) for o in turno["ocs_declaradas"])))
    elif turno.get("sin_oc_declarada"):
        lineas.append("Dice que no trae ninguna de las OC avisadas")
    if (turno.get("estimacion") or {}).get("fuera_de_horario"):
        lineas.append("Fuera de horario")
    if modo != "miniapp":
        lineas.append("Se atiende en la cola del WMS.")
    return "\n".join(lineas)


def edicion_turno(turno, accion, nombre, hora_iso):
    """Con qué queda el aviso cuando alguien actuó: el mismo turno y qué pasó, sin botones."""
    base = "Turno %s · almacén %s" % (html.escape(str(turno["numero"])), html.escape(str(turno["almacen"])))
    quien, hora = html.escape(str(nombre or "")), _hhmm(hora_iso)
    textos = {"atender": "lo atiende %s desde las %s" % (quien, hora), "atendido": "atendido por %s a las %s (REC creada)" % (quien, hora),
              "rechazar": "rechazado sin OC por %s a las %s" % (quien, hora), "cancelar": "cancelado por %s a las %s" % (quien, hora),
              "me_voy": "el chofer se fue a las %s sin ser atendido" % hora, "soltar": "%s lo soltó a las %s; vuelve a la cola" % (quien, hora)}
    return base + " · " + textos.get(accion, "%s a las %s" % (html.escape(str(accion)), hora))


# ── lo que viaja al WMS (copia.cambio) ───────────────────────────────────────
def datos_turno_estado(turno, hora_iso, **extra):
    """El estado del turno para su fila en WMS_Recepcion_Llegada (el WMS traduce las llaves a columnas)."""
    d = {"turno_id": turno["id"], "wms_id": turno.get("wms_id"), "almacen": turno["almacen"], "numero": turno["numero"], "fecha": turno["fecha"],
         "estado": turno["estado_cola"], "estado_wms": ESTADO_WMS.get(turno["estado_cola"], turno["estado_cola"]),
         "atendido_por": turno.get("atendido_por") or "", "atencion_inicio": turno.get("atencion_inicio"), "atencion_fin": turno.get("atencion_fin"),
         "proveedor_id": turno.get("proveedor_id") or "", "proveedor_nombre": turno.get("proveedor_nombre") or "", "cancelado_por": turno.get("cancelado_por") or "",
         "hora": hora_iso}
    d.update(extra)
    return d


def datos_rec_crear(rec_id, referencia, turno, lineas, transporte, proveedor, clave_dup, creada_por, creada_en_iso):
    """
    La REC para el WMS: la fila de WMS_Conteos_Header, las de WMS_Conteos_Detalle (todas las líneas, con DetalleID =
    linea_id y Metadata_Ordenes; las «no vino» con esperado 0 y su comentario, para que no desaparezcan: plan 4.2) y
    lo que cambia en la fila del turno (ConteoID, OC_JSON, Productos_JSON, Atendido).
    """
    vinieron = [l for l in lineas if l.get("vino")]
    ocs, vistas = [], set()
    for l in vinieron:
        for o in l.get("ocs") or []:
            if o["orden"] not in vistas:
                vistas.add(o["orden"])
                ocs.append({"orden": o["orden"], "fecha": o.get("fecha", "")})
    productos = [{"articuloId": ",".join(l.get("articulos") or [l["master_id"]]), "masterId": l["master_id"], "descripcion": l["descripcion"],
                  "orden": (l["ocs"][0]["orden"] if l.get("ocs") else ""), "pendiente": l["esperado"], "vino": bool(l["vino"]), "noEsperado": bool(l["no_esperado"])}
                 for l in lineas]
    tam = tamano_rec(lineas)
    return {"rec_id": rec_id, "tipo": "Recepcion", "referencia": referencia, "almacen": turno["almacen"], "creada_por": creada_por, "creada_en": creada_en_iso,
            "turno_id": turno["id"], "wms_id": turno.get("wms_id"), "transporte": transporte,
            "lineas": [{"detalle_id": l["linea_id"], "master_id": l["master_id"], "descripcion": l["descripcion"], "umb": l["umb"],
                        "esperado": l["esperado"] if l.get("vino") else 0.0, "vino": bool(l.get("vino")),
                        "comentario": l["comentario"] if (l.get("no_esperado") or not l.get("vino")) else "",
                        "ordenes": [{"orden": o["orden"], "cantidad": o["cantidad"]} for o in (l.get("ocs") or [])] if l.get("vino") else []}
                       for l in lineas],
            "turno": {"estado": "atendido", "estado_wms": ESTADO_WMS["atendido"], "atencion_fin": creada_en_iso, "conteo_id": rec_id,
                      "proveedor_id": proveedor["id"], "proveedor_nombre": proveedor["nombre"], "proveedor_rnc": proveedor.get("rnc") or "",
                      "clave_duplicado": clave_dup, "oc_json": ocs, "productos_json": productos, "rec_lineas": tam["lineas"], "rec_unidades": tam["unidades"]}}
