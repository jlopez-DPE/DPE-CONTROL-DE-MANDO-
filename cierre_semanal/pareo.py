# -*- coding: utf-8 -*-
"""
pareo.py - El pareo de traslados y de recepciones, como funciones puras.

Es el port de tres piezas del WMS clon que ya tienen banco de paridad contra
el ERP: _expConciliarInter (Controller_Expediente.js), _trasInternos y
_trasEntreEmpresas (Controller_Traslados.js), y _recepConciliar + _recepFilas
(Controller_AuditoriaRecepciones.js). Aqui no hay base ni ERP: entran listas de
dicts y salen listas de dicts, para que banco_pareo.py pueda comparar lo que
sale con lo que el WMS devolvio sobre los mismos datos.

Lo que se decidio al portar, y por que:
  · Las cantidades van SIN convertir a master, como en el WMS. La regla que
    necesite unidades de master convierte despues.
  · El redondeo imita a Math.round de JS (hacia +inf en el empate), para que un
    0.0005 no separe a las dos versiones.
  · Los codigos se recorren ordenados. En JS el orden de las llaves de un
    objeto depende de si el codigo parece numero; eso no se puede prometer.
"""
import math

TOL = 0.001
ANTES, DESPUES, TARDE, OTRA_CLASE = 1, 3, 31, 10     # dias: la entrada puede ir 1 antes, 3 despues; tarde hasta 31
ESPERADA = {"27": "30", "29": "28"}                  # salida -> clase de entrada correcta
DIAS_TRANSITO = 5                                    # el panel del WMS; la regla usa ctl.parametro

RECEP_TOL = 0.01
RECEP_DIAS_ANTES, RECEP_DIAS_DESPUES = 3, 30         # la entrada del ERP: hasta 3 dias antes de la tarea, 30 despues
RECEP_DIAS_TECLEADO = 3                              # un numero tecleado sin orden ni factura solo vale a +-3 dias
RECEP_DIAS_COMPRAS = 7                               # una recepcion que Compras no cierra en estos dias esta pendiente
RECEP_ORDEN_ESTADO = {"BRECHA": 0, "EN WMS SIN ERP": 1, "CANCELADA CON ENTRADA ERP": 2, "SIN REGISTRO WMS": 3,
                      "PENDIENTE DE COMPRAS": 4, "SIN CONFIRMAR EN WMS": 5, "RECIBIDO EN CERO": 6, "CONCILIADO": 7}


# ── utilidades ──────────────────────────────────────────────────────────────

def dia(f):
    s = str(f)[:10]
    y, m, d = s.split("-")
    import datetime as _dt
    return _dt.date(int(y), int(m), int(d)).toordinal()


def red(n, k=3):
    """Math.round de JS: el empate va hacia +infinito."""
    m = 10 ** k
    return math.floor((n or 0) * m + 0.5) / m


def cod(c):
    return str("" if c is None else c).replace("'", "").replace('"', "").strip().upper()


def ddmm(f):
    p = str(f or "")[:10].split("-")
    return p[2] + "/" + p[1] if len(p) == 3 else str(f or "")


def _dias(a, b):
    return None if not a or not b else dia(b) - dia(a)


# ── traslados entre almacenes (clases 5, 10, 13): por documento y codigo ─────

def traslados_internos(rows, desde, hasta, hoy, dias_transito=DIAS_TRANSITO, dias_fn=None):
    """
    rows: [{empresa, doc, fecha, alm, clase, accion, codigo, cant, producto}]
    Una fila por documento y codigo: salida y entrada comparten DocumentoID.

    dias_fn(a, b): como se cuentan los dias entre dos fechas. Sin el, dias de
    calendario (lo que hace el WMS). El cierre pasa dias HABILES: un traslado
    del viernes no esta «sin recibir» el domingo.
    """
    _dias_entre = dias_fn or _dias
    por, orden = {}, []
    for r in rows:
        c = cod(r["codigo"])
        k = (str(r["empresa"]), str(r["doc"]), c)
        d = por.get(k)
        if d is None:
            d = por[k] = {"empresa": str(r["empresa"]), "doc": str(r["doc"]), "codigo": c, "producto": str(r.get("producto") or ""),
                          "entre_empresas": False, "origen": None, "destino": None, "clase_salida": "", "clase_entrada": "",
                          "fecha_envio": "", "fecha_recepcion": "", "enviado": 0.0, "recibido": 0.0, "entradas": 0, "hallazgos": []}
            orden.append(k)
        cant = float(r["cant"] or 0)
        f = str(r["fecha"])[:10]
        alm = int(r["alm"])
        if str(r["accion"]) == "Salida":
            d["enviado"] += cant
            d["origen"] = alm
            d["clase_salida"] = str(r["clase"])
            if not d["fecha_envio"] or f < d["fecha_envio"]:
                d["fecha_envio"] = f
        else:
            d["recibido"] += cant
            d["destino"] = alm
            d["clase_entrada"] = str(r["clase"])
            d["entradas"] += 1
            if not d["fecha_recepcion"] or f > d["fecha_recepcion"]:
                d["fecha_recepcion"] = f
    out = []
    for k in orden:
        d = por[k]
        if not (d["fecha_envio"] >= desde and d["fecha_envio"] <= hasta):
            continue
        pend = red(d["enviado"] - d["recibido"])
        dias = _dias_entre(d["fecha_envio"], d["fecha_recepcion"])
        if not d["enviado"] and d["recibido"]:
            estado = "ENTRADA SIN SALIDA"
        elif abs(pend) <= TOL:
            estado = ("CUADRA EN VARIAS ENTRADAS" if d["entradas"] > 1
                      else ("RECIBIDO TARDE" if dias is not None and dias > dias_transito else "CUADRA"))
        elif d["recibido"] <= TOL:
            estado = "EN TRÁNSITO" if (hoy and _dias_entre(d["fecha_envio"], hoy) <= dias_transito) else "SIN RECIBIR"
        elif pend < 0:
            estado = "RECIBIDO DE MÁS"
        else:
            estado = "RECIBIDO INCOMPLETO"
        d["estado"], d["pendiente"], d["dias"] = estado, pend, dias
        d["ruta"] = "%s a %s" % ("?" if d["origen"] is None else d["origen"], "?" if d["destino"] is None else d["destino"])
        out.append(d)
    return out


# ── traslados entre empresas (clases 27-30): uno a uno, renglon a renglon ────

def conciliar_inter(lineas, otras, antes=ANTES, despues=DESPUES, tarde=TARDE, otra_clase=OTRA_CLASE):
    """
    lineas: [{empresa, mov, doc, fecha, alm, clase, accion 'Salida'|'Entrada', codigo, cant, nombre}]
    otras:  salidas de otras clases que pueden explicar una entrada sin traslado.
    Devuelve {'salidas': [...], 'entradas': [...]} con los enlaces puestos.
    """
    docs, S, E = {}, [], []
    for r in lineas or []:
        acc = str(r["accion"])
        k = (str(r["empresa"]), str(r.get("mov") or r["doc"]), acc)
        d = docs.get(k)
        if d is None:
            d = docs[k] = {"empresa": str(r["empresa"]), "doc": str(r["doc"]), "accion": acc, "clase": str(r["clase"]),
                           "alm": int(r["alm"]), "fecha": str(r["fecha"])[:10], "dia": dia(r["fecha"]), "arts": {}, "rem": {},
                           "nombres": {}, "enlaces": [], "cambios": [], "otras": [], "lectura": "", "duplica": None,
                           "corrige": None, "firma": ""}
            (S if acc == "Salida" else E).append(d)
        c = cod(r["codigo"])
        d["arts"][c] = d["arts"].get(c, 0.0) + float(r["cant"] or 0)
        d["rem"][c] = d["arts"][c]
        if r.get("nombre"):
            d["nombres"][c] = r["nombre"]
    orden = lambda d: (d["dia"], d["doc"])   # noqa: E731
    S.sort(key=orden)
    E.sort(key=orden)
    for d in S + E:
        d["firma"] = "|".join("%s:%s" % (c, red(d["arts"][c])) for c in sorted(d["arts"]))

    def pendiente(d):
        return any(v > TOL for v in d["rem"].values())

    def intacto(d):
        return not d["enlaces"] and not d["cambios"] and not d["lectura"]

    def lejania(s, e):
        return abs(e["dia"] - s["dia"]) * 2 + (1 if e["dia"] < s["dia"] else 0)

    def en_ventana(s, e, mn, mx):
        x = e["dia"] - s["dia"]
        return e["empresa"] != s["empresa"] and mn <= x <= mx

    def enlazar(s, e, c, q, via):
        s["rem"][c] -= q
        e["rem"][c] = e["rem"].get(c, 0.0) - q
        l = {"salida": s, "entrada": e, "codigo": c, "cant": q, "via": via}
        s["enlaces"].append(l)
        e["enlaces"].append(l)

    # 1. El documento entero en la otra empresa: primero con la clase correcta, despues con cualquiera.
    for con_clase in (True, False):
        for s in S:
            if not intacto(s):
                continue
            mejor = None
            for e in E:
                if not intacto(e) or e["firma"] != s["firma"] or not en_ventana(s, e, -antes, despues):
                    continue
                if con_clase and e["clase"] != ESPERADA.get(s["clase"]):
                    continue
                if mejor is None or lejania(s, e) < lejania(s, mejor):
                    mejor = e
            if mejor is not None:
                for c in sorted(s["arts"]):
                    enlazar(s, mejor, c, s["arts"][c], "documento")

    # 2. Renglon a renglon: gana el par con mas renglones exactos, luego mas unidades,
    #    la clase correcta y la fecha mas cercana. Uno a uno.
    def renglones(mn, mx, via):
        cand = [[e for e in E if en_ventana(s, e, mn, mx)] for s in S]
        while True:
            mejor = None
            for i, s in enumerate(S):
                if s["lectura"] or not pendiente(s):
                    continue
                for e in cand[i]:
                    if e["lectura"] or not pendiente(e):
                        continue
                    exactos, uds = 0, 0.0
                    for c in sorted(s["rem"]):
                        a, b = s["rem"][c], e["rem"].get(c, 0.0)
                        if a <= TOL or b <= TOL:
                            continue
                        uds += min(a, b)
                        if abs(a - b) <= TOL:
                            exactos += 1
                    if uds <= TOL:
                        continue
                    p = {"s": s, "e": e, "exactos": exactos, "uds": uds,
                         "clase": 1 if e["clase"] == ESPERADA.get(s["clase"]) else 0, "lejania": lejania(s, e)}
                    gana = (mejor is None or p["exactos"] > mejor["exactos"] or
                            (p["exactos"] == mejor["exactos"] and
                             (p["uds"] > mejor["uds"] + TOL or
                              (abs(p["uds"] - mejor["uds"]) <= TOL and
                               (p["clase"] > mejor["clase"] or
                                (p["clase"] == mejor["clase"] and p["lejania"] < mejor["lejania"]))))))
                    if gana:
                        mejor = p
            if mejor is None:
                return
            for c in sorted(mejor["s"]["rem"]):
                a, b = mejor["s"]["rem"][c], mejor["e"]["rem"].get(c, 0.0)
                if a > TOL and b > TOL:
                    enlazar(mejor["s"], mejor["e"], c, min(a, b), via)

    renglones(-antes, despues, "renglon")

    # 3. Codigo cambiado: lo que le falta a un codigo de la salida es exactamente lo que
    #    le sobra a otro codigo en una de las entradas que la recibieron.
    for s in S:
        if not pendiente(s):
            continue
        vistas = []
        for l in s["enlaces"]:
            if l["entrada"] not in vistas:
                vistas.append(l["entrada"])
        for e in vistas:
            for a in sorted(s["rem"]):
                if s["rem"][a] <= TOL:
                    continue
                for b in sorted(e["rem"]):
                    if b == a or e["rem"][b] <= TOL or s["rem"].get(b, 0.0) > TOL or abs(e["rem"][b] - s["rem"][a]) > TOL:
                        continue
                    x = {"salida": s, "entrada": e, "codigo_salida": a, "codigo_entrada": b, "cant": s["rem"][a]}
                    s["cambios"].append(x)
                    e["cambios"].append(x)
                    e["rem"][b] = 0.0
                    s["rem"][a] = 0.0
                    break

    # 4. Salida y entrada iguales en la misma empresa: se anularon entre si.
    for s in S:
        if not intacto(s):
            continue
        e = next((x for x in E if intacto(x) and x["empresa"] == s["empresa"] and x["firma"] == s["firma"]
                  and abs(x["dia"] - s["dia"]) <= antes), None)
        if e is None:
            continue
        s["lectura"] = e["lectura"] = "misma_empresa"
        s["corrige"], e["corrige"] = e, s
        for c in s["rem"]:
            s["rem"][c] = 0.0
        for c in e["rem"]:
            e["rem"][c] = 0.0

    # 5. Lo que sigue sin recibir se busca como recibido tarde.
    renglones(despues + 1, tarde, "tarde")

    # 6. Entradas que sobran: duplicadas, explicadas por una salida de otra clase o sin salida.
    libres = [{"empresa": str(o["empresa"]), "doc": str(o["doc"]), "clase": str(o["clase"]), "nombre": str(o.get("nombre") or "").strip(),
               "fecha": str(o["fecha"])[:10], "dia": dia(o["fecha"]), "codigo": cod(o["codigo"]), "cant": float(o["cant"] or 0), "usada": False}
              for o in (otras or [])]

    def repite(e, x):
        if x["firma"] == e["firma"]:
            return True
        cs = list(e["arts"])
        return len(cs) >= 2 and all(c in x["arts"] and abs(x["arts"][c] - e["arts"][c]) <= TOL for c in cs)

    for e in E:
        if e["lectura"] or not pendiente(e):
            continue
        if not e["enlaces"] and not e["cambios"]:
            original = next((x for x in E if x is not e and x["enlaces"] and x["empresa"] == e["empresa"]
                             and abs(x["dia"] - e["dia"]) <= despues and repite(e, x)), None)
            if original is not None:
                e["lectura"], e["duplica"] = "duplicada", original
                continue
        for c in sorted(e["rem"]):
            if e["rem"][c] <= TOL:
                continue
            o = next((x for x in libres if not x["usada"] and x["empresa"] != e["empresa"] and x["codigo"] == c
                      and abs(x["cant"] - e["rem"][c]) <= TOL and abs(x["dia"] - e["dia"]) <= otra_clase), None)
            if o is not None:
                o["usada"] = True
                e["otras"].append({"codigo": c, "cant": e["rem"][c], "salida": o})
                e["rem"][c] = 0.0
        e["lectura"] = "sin_salida" if pendiente(e) else ("otra_clase" if e["otras"] else "")
    return {"salidas": S, "entradas": E}


def nombrar_inter(res, desde, hasta, hoy, nombres=None, dias_transito=DIAS_TRANSITO, dias_fn=None):
    """Una fila por salida y codigo, y las entradas que nadie explico. Port de _trasEntreEmpresas. dias_fn: ver traslados_internos."""
    _dias_entre = dias_fn or _dias
    nombres = nombres or {}
    out = []
    for s in res.get("salidas") or []:
        if s["fecha"] < desde or s["fecha"] > hasta:
            continue
        for c in sorted(s["arts"]):
            enviado, rem = s["arts"][c], s["rem"].get(c, 0.0)
            enlaces = [l for l in s["enlaces"] if l["codigo"] == c]
            cambios = [x for x in s["cambios"] if x["codigo_salida"] == c]
            entrada = (enlaces[0] if enlaces else (cambios[0] if cambios else {})).get("entrada")
            recibido_tarde = any(l["via"] == "tarde" for l in enlaces)
            clase_mal = any(l["entrada"] and ESPERADA.get(s["clase"]) and str(l["entrada"]["clase"]) != ESPERADA[s["clase"]]
                            for l in enlaces)
            recibido = red(enviado - rem)
            hallazgos = []
            if s["lectura"] == "misma_empresa":
                estado = "CORREGIDO EN LA MISMA EMPRESA"
                hallazgos.append("La entrada la hizo la misma empresa, no la otra.")
            elif cambios:
                estado = "CÓDIGO CAMBIADO"
                for x in cambios:
                    hallazgos.append("Entró como %s (%s) con el %s." % (x["codigo_entrada"], red(x["cant"]), x["entrada"]["doc"] if x.get("entrada") else "?"))
            elif rem > TOL and recibido > TOL:
                estado = "RECIBIDO INCOMPLETO"
            elif rem > TOL:
                estado = "EN TRÁNSITO" if (hoy and _dias_entre(s["fecha"], hoy) <= dias_transito) else "SIN RECIBIR"
            elif recibido_tarde:
                estado = "RECIBIDO TARDE"
            elif clase_mal:
                estado = "CUADRA CON CLASE EQUIVOCADA"
                hallazgos.append("Salió con la clase %s y entró con la %s; para esa salida corresponde la %s."
                                 % (s["clase"], entrada["clase"] if entrada else "?", ESPERADA[s["clase"]]))
            else:
                estado = "CUADRA EN VARIAS ENTRADAS" if len(enlaces) > 1 else "CUADRA"
            out.append({"empresa": s["empresa"], "doc": s["doc"], "codigo": c, "producto": nombres.get(c, ""), "entre_empresas": True,
                        "origen": s["alm"], "destino": entrada["alm"] if entrada else None, "clase_salida": s["clase"],
                        "clase_entrada": entrada["clase"] if entrada else "", "fecha_envio": s["fecha"],
                        "fecha_recepcion": entrada["fecha"] if entrada else "", "doc_entrada": entrada["doc"] if entrada else "",
                        "enviado": red(enviado), "recibido": recibido, "pendiente": red(rem),
                        "dias": _dias(s["fecha"], entrada["fecha"]) if entrada else None, "estado": estado, "hallazgos": hallazgos,
                        "ruta": "%s a %s" % (s["empresa"], entrada["empresa"] if entrada else "?")})

    # Entradas que nadie explico, renglon por renglon; lo que ya salio en la fila de su salida no se repite.
    for e in res.get("entradas") or []:
        if not e["lectura"] or e["fecha"] < desde or e["fecha"] > hasta:
            continue
        for c in sorted(e["arts"]):
            rem = e["rem"].get(c, 0.0)
            explicado = [o for o in e["otras"] if o["codigo"] == c]
            enlazado = [l for l in e["enlaces"] if l["codigo"] == c]
            cambiado = [x for x in e["cambios"] if x["codigo_entrada"] == c]
            duplicada, misma = e["lectura"] == "duplicada", e["lectura"] == "misma_empresa"
            if not duplicada and not misma and not explicado and (enlazado or cambiado) and rem <= TOL:
                continue
            estado = ("ENTRADA DUPLICADA" if duplicada else "CORREGIDO EN LA MISMA EMPRESA" if misma
                      else "SALIDA CON OTRA CLASE" if explicado else "ENTRADA SIN SALIDA" if rem > TOL else None)
            if not estado:
                continue
            hallazgos = []
            if duplicada and e["duplica"]:
                hallazgos.append("El %s del %s ya había entrado lo mismo." % (e["duplica"]["doc"], ddmm(e["duplica"]["fecha"])))
            if misma:
                hallazgos.append("La entró la misma empresa que la sacó.")
            for o in explicado:
                hallazgos.append("%s lo sacó con el %s, clase %s «%s», el %s." % (o["salida"]["empresa"], o["salida"]["doc"], o["salida"]["clase"],
                                                                                  o["salida"]["nombre"], ddmm(o["salida"]["fecha"])))
            if estado == "ENTRADA SIN SALIDA":
                hallazgos.append("Entró sin que ninguna salida de la otra empresa lo justifique.")
            out.append({"empresa": e["empresa"], "doc": e["doc"], "codigo": c, "producto": nombres.get(c, ""), "entre_empresas": True,
                        "entrada": True, "origen": None, "destino": e["alm"], "clase_salida": "", "clase_entrada": e["clase"],
                        "fecha_envio": "", "fecha_recepcion": e["fecha"], "doc_entrada": e["doc"],
                        "enviado": 0.0, "recibido": red(e["arts"][c]), "pendiente": 0.0, "dias": None,
                        "estado": estado, "hallazgos": hallazgos, "ruta": "? a %s" % e["alm"]})
    return out


# ── recepciones: el WMS contra la compra del ERP ─────────────────────────────

def _digitos(s):
    d = "".join(ch for ch in str("" if s is None else s) if ch.isdigit())
    return d.lstrip("0")


def misma_factura(doc, c):
    """La factura tecleada en el WMS, contra la factura y el NCF del ERP. None = no hay numero."""
    d, f, n = _digitos(doc), _digitos(c["factura"]), _digitos(c["ncf"])
    if len(d) < 3:
        return None
    if d == f or d == n:
        return True
    if len(d) < 4:
        return False
    termina = lambda a, b: len(a) >= len(b) and a[len(a) - len(b):] == b   # noqa: E731
    return (bool(f) and termina(f, d)) or (len(f) >= 4 and termina(d, f)) or (bool(n) and termina(n, d))


def edificio(a):
    a = str("" if a is None else a).strip()
    return "101" if a == "102" else a


def _red2(n):
    return red(n, 2)


def _unicos(a):
    """Sin repetidos, en orden. Los dicts se comparan por identidad (son la misma cabecera o no lo son).

    Ojo: el _recepUnicos del WMS mete el objeto como llave de un {} y todos los
    objetos se vuelven «[object Object]», asi que alla solo sobrevive la primera
    cabecera. Aqui se conservan todas; el banco de paridad no compara por eso."""
    v, out = set(), []
    for x in a:
        if not x:
            continue
        k = id(x) if isinstance(x, dict) else x
        if k not in v:
            v.add(k)
            out.append(x)
    return out


def conciliar_recepciones(tareas, cab_rows, lin_rows):
    """
    tareas: [{id, fecha, alm, proveedor, estado, estado_logistica, ordenes {orden:1}, tecleadas [{doc, entrada, archivo}],
              docs [..], fotos [..], lineas [{articulo, descripcion, esperado, recibido|None, averia, ...}]}]
    cab_rows: [{emp, id, suc, fecha, orden, factura, ncf, fecha_factura, proveedor, estado}]
    lin_rows: [{emp, tipo 'D'|'M', id, master, nombre, cant, oferta, kardex, alm}]
    """
    cab = {}
    for r in cab_rows or []:
        c = {"emp": str(r["emp"]), "id": str(r["id"]).strip(), "suc": str(r["suc"]).strip(), "edificio": edificio(r["suc"]),
             "fecha": str(r["fecha"])[:10], "orden": str(r.get("orden") or "").strip(), "factura": str(r.get("factura") or "").strip(),
             "ncf": str(r.get("ncf") or "").strip(), "fecha_factura": str(r.get("fecha_factura") or "")[:10],
             "proveedor": str(r.get("proveedor") or "").strip(), "estado": str(r.get("estado") or "").strip(), "kardex": "",
             "mov": {}, "cant": {}, "oferta": {}, "nombres": {}, "mov_otro": {}, "otros_alm": {}}
        c["dia"] = dia(c["fecha"])
        cab.setdefault(c["id"], []).append(c)
    for r in lin_rows or []:
        cs = [k for k in cab.get(str(r["id"]).strip(), []) if k["emp"] == str(r["emp"])]
        if not cs:
            continue
        c = cs[0]
        a, v = cod(r["master"]), float(r["cant"] or 0)
        if str(r["tipo"]) == "M":
            alm = str("" if r.get("alm") is None else r["alm"]).strip()
            if alm and alm != c["suc"]:
                c["mov_otro"][a] = c["mov_otro"].get(a, 0.0) + v
                c["otros_alm"][alm] = c["otros_alm"].get(alm, 0.0) + v
                continue
            c["mov"][a] = c["mov"].get(a, 0.0) + v
            k = str(r.get("kardex") or "")[:10]
            if len(k) == 10 and k[4] == "-" and (not c["kardex"] or k < c["kardex"]):
                c["kardex"] = k
        else:
            c["cant"][a] = c["cant"].get(a, 0.0) + v
            c["oferta"][a] = c["oferta"].get(a, 0.0) + float(r.get("oferta") or 0)
            if r.get("nombre"):
                c["nombres"][a] = str(r["nombre"]).strip()
    cabeceras = [c for cs in cab.values() for c in cs]
    cabeceras.sort(key=lambda c: (c["dia"], c["id"]))
    erp = []
    for c in cabeceras:
        con_mov = len(c["mov"]) > 0
        arts = sorted(set(c["cant"]) | set(c["mov"]))
        for a in arts:
            total = c["mov"].get(a, 0.0) if con_mov else c["cant"].get(a, 0.0) + c["oferta"].get(a, 0.0)
            otros = sorted(c["otros_alm"])
            erp.append({"recep": c, "articulo": a, "regular": c["cant"].get(a, 0.0), "oferta": c["oferta"].get(a, 0.0), "total": total,
                        "sin_movimiento": not con_mov, "movio_en": [] if con_mov else otros,
                        "movido_otro": 0.0 if con_mov else _red2(c["mov_otro"].get(a, 0.0)), "rem": total, "pares": []})

    tareas = sorted(tareas, key=lambda t: (t["dia"], t["id"]))
    wms = []
    for t in tareas:
        t["validas"], t["enlaces"] = {}, []
        for x in t["tecleadas"]:
            e = {"doc": x["doc"], "entrada": x["entrada"], "archivo": x.get("archivo") or "", "valida": False, "factura": None, "recep": None, "lectura": ""}
            cs = cab.get(x["entrada"], [])
            c = next((k for k in cs if k["edificio"] == t["edificio"]), None)
            if not x["entrada"]:
                e["lectura"] = "Compras no tecleó el número de entrada"
            elif not cs:
                e["lectura"] = "la entrada tecleada %s no existe en el ERP" % x["entrada"]
            elif c is None:
                e["lectura"] = "la entrada tecleada %s es del almacén %s" % (x["entrada"], cs[0]["suc"])
            else:
                dias = c["dia"] - t["dia"]
                orden = bool(t["ordenes"].get(c["orden"]))
                apoyos = []
                e["recep"] = c
                e["factura"] = misma_factura(x["doc"], c)
                if orden:
                    apoyos.append("la orden")
                if e["factura"] is True:
                    apoyos.append("la factura")
                if apoyos or abs(dias) <= RECEP_DIAS_TECLEADO:
                    e["valida"] = True
                    t["validas"][c["emp"] + "|" + c["id"]] = c
                    e["lectura"] = "entrada tecleada %s%s" % (c["id"], (": coinciden " + " y ".join(apoyos)) if apoyos
                                                              else ": misma fecha, sin orden ni factura que la respalden")
                else:
                    e["lectura"] = ("la entrada tecleada %s es dudosa: ni la orden ni la factura coinciden y es de %d días %s"
                                    % (c["id"], abs(dias), "después" if dias > 0 else "antes"))
            t["enlaces"].append(e)
        ag = {}
        for l in t["lineas"]:
            g = ag.get(l["articulo"])
            if g is None:
                g = ag[l["articulo"]] = {"tarea": t, "articulo": l["articulo"], "descripcion": l.get("descripcion") or "", "esperado": 0.0,
                                        "recibido": None, "averia": 0.0, "rem": 0.0, "pares": [], "brecha": None}
            g["esperado"] += float(l.get("esperado") or 0)
            g["averia"] += float(l.get("averia") or 0)
            if l.get("recibido") is not None:
                g["recibido"] = (g["recibido"] or 0.0) + float(l["recibido"])
        for a in sorted(ag):
            ag[a]["rem"] = ag[a]["recibido"] or 0.0
            wms.append(ag[a])

    idx = {}
    for x in erp:
        idx.setdefault(x["recep"]["edificio"] + "|" + x["articulo"], []).append(x)
    cancelada = lambda t: t["estado"].startswith("Cancelado")   # noqa: E731

    def ventana(w, x):
        d = x["recep"]["dia"] - w["tarea"]["dia"]
        return -RECEP_DIAS_ANTES <= d <= RECEP_DIAS_DESPUES

    tecleada = lambda w, x: bool(w["tarea"]["validas"].get(x["recep"]["emp"] + "|" + x["recep"]["id"]))   # noqa: E731
    por_orden = lambda w, x: not x["pares"] and bool(w["tarea"]["ordenes"].get(x["recep"]["orden"])) and ventana(w, x)   # noqa: E731
    libre = lambda w, x: not x["pares"] and ventana(w, x)   # noqa: E731
    cerca = lambda w, x: (0 if w["tarea"]["ordenes"].get(x["recep"]["orden"]) else 1000) + abs(x["recep"]["dia"] - w["tarea"]["dia"])   # noqa: E731

    def unir(w, x, q, via):
        w["rem"] -= q
        x["rem"] -= q
        w["pares"].append({"linea": x, "cant": x["total"], "via": via})
        x["pares"].append({"w": w, "via": via})

    def pasar(via, cond, modo):
        for w in wms:
            if cancelada(w["tarea"]) or w["recibido"] is None:
                continue
            if (len(w["pares"]) > 0) if modo == "brecha" else (w["rem"] <= RECEP_TOL):
                continue
            cs = [x for x in idx.get(w["tarea"]["edificio"] + "|" + w["articulo"], []) if x["rem"] > RECEP_TOL and cond(w, x)]
            if not cs:
                continue
            cs.sort(key=lambda x: cerca(w, x))
            if modo == "exacto":
                igual = next((x for x in cs if abs(x["rem"] - w["rem"]) <= RECEP_TOL), None)
                if igual is not None:
                    unir(w, igual, igual["rem"], via)
            elif modo == "suma":
                s = sum(x["rem"] for x in cs)
                if len(cs) >= 2 and abs(s - w["rem"]) <= RECEP_TOL:
                    for x in cs:
                        unir(w, x, x["rem"], via)
            else:
                usar = cs if via == "tecleada" else [cs[0]]
                erp_cant = sum(x["rem"] for x in usar)
                w["brecha"] = erp_cant - w["rem"]
                for x in usar:
                    w["pares"].append({"linea": x, "cant": x["total"], "via": via})
                    x["pares"].append({"w": w, "via": via})
                    x["rem"] = 0.0
                w["rem"] = 0.0

    pasar("tecleada", tecleada, "exacto")
    pasar("tecleada", tecleada, "suma")
    pasar("orden", por_orden, "exacto")
    pasar("articulo", libre, "exacto")
    pasar("tecleada", tecleada, "brecha")
    pasar("orden", por_orden, "brecha")
    return {"tareas": tareas, "wms": wms, "erp": erp, "cabeceras": cabeceras}


def filas_recepcion(r, desde, hasta, hoy, primera, ultima=None):
    """
    Una fila por tarea del WMS y articulo, y las entradas del ERP que ningun WMS registro. Port de _recepFilas.

    `ultima` (no esta en el WMS: alla se lee la hoja viva) es el ultimo dia del
    que el WMS de la base tiene actividad. Una entrada del ERP de ese dia o
    posterior no se puede acusar de «sin registro»: lo que hay es un WMS que
    todavia no llego (el ultimo dia puede estar a medias), igual que antes de
    `primera` no habia WMS que registrara.
    """
    data = []
    en_rango = lambda f: desde <= f <= hasta   # noqa: E731
    https = lambda u: str(u).startswith("https://")   # noqa: E731
    factura_erp = lambda c: ("Factura " + c["factura"] if c["factura"] else "sin factura") + (" · NCF " + c["ncf"] if c["ncf"] else "")   # noqa: E731
    hoy_d = dia(hoy)

    for w in r["wms"]:
        t = w["tarea"]
        if not en_rango(t["fecha"]) or t["estado"].startswith("Cancelado"):
            continue
        receps = _unicos([p["linea"]["recep"] for p in w["pares"]])
        reg = ofe = tot = 0.0
        desc = w["descripcion"]
        for p in w["pares"]:
            reg += p["linea"]["regular"]
            ofe += p["linea"]["oferta"]
            tot += p["linea"]["total"]
            desc = desc or p["linea"]["recep"]["nombres"].get(w["articulo"], "")
        if w["recibido"] is None:
            estado = "SIN CONFIRMAR EN WMS"
        elif not w["pares"]:
            estado = "EN WMS SIN ERP" if w["recibido"] > RECEP_TOL else "RECIBIDO EN CERO"
        elif w["brecha"] is not None and abs(w["brecha"]) > RECEP_TOL:
            estado = "BRECHA"
        else:
            estado = "CONCILIADO"
        abierta = t["estado_logistica"] != "Exportado ERP" and not any(e["valida"] for e in t["enlaces"])
        dias_abierta = hoy_d - t["dia"]
        if abierta and dias_abierta <= RECEP_DIAS_COMPRAS and estado in ("EN WMS SIN ERP", "BRECHA"):
            estado = "PENDIENTE DE COMPRAS"
        factura_wms, coincide, enlace, archivos = [], [], [], []
        for c in receps:
            es = [e for e in t["enlaces"] if e["recep"] is c]
            via = next(p for p in w["pares"] if p["linea"]["recep"] is c)["via"]
            if es:
                for e in es:
                    factura_wms.append(e["doc"])
                    if e["factura"] is not None:
                        coincide.append(e["factura"])
                    if e["archivo"]:
                        archivos.append(e["archivo"])
                    enlace.append(e["lectura"])
            else:
                for x in t["tecleadas"]:
                    m = misma_factura(x["doc"], c)
                    if m is not None:
                        coincide.append(m)
                    factura_wms.append(x["doc"])
                enlace.append("por la orden %s: la entrada %s no se tecleó en la recepción" % (c["orden"], c["id"]) if via == "orden"
                              else "por artículo y cantidad a %d días: la entrada %s no se tecleó en la recepción" % (abs(c["dia"] - t["dia"]), c["id"]))
        if not receps:
            for e in t["enlaces"]:
                factura_wms.append(e["doc"])
                if e["archivo"]:
                    archivos.append(e["archivo"])
                enlace.append(e["lectura"])
            if not t["enlaces"]:
                enlace.append("Compras cerró la recepción sin número de entrada" if t["estado_logistica"] == "Exportado ERP"
                              else "Compras todavía no cierra la recepción")
        if not [f for f in factura_wms if f]:
            factura_wms = list(t["docs"])
        con_kardex = [c for c in receps if c["kardex"]]
        adelanto = None
        for c in con_kardex:
            d = t["dia"] - dia(c["kardex"])
            if adelanto is None or d > adelanto:
                adelanto = d
        escaneada = [u for u in _unicos(archivos) if https(u)]
        fotos = [u for u in _unicos(t["fotos"]) if https(u)]
        hay_no = False in coincide
        fact_txt = ", ".join(_unicos(factura_wms))
        erp_txt = " | ".join(factura_erp(c) for c in receps)
        lectura = ""
        if estado == "BRECHA":
            lectura = ("El ERP entró %s%s de lo que Logística confirmó (%s contra %s). Auditar con la factura del proveedor%s: si trae %s, faltó mercancía o el WMS registró de menos; si trae %s, la entrada del ERP está mal."
                       % (_red2(abs(w["brecha"])), " más" if w["brecha"] > 0 else " menos", _red2(tot), _red2(w["recibido"]),
                          " escaneada" if escaneada else ", que no está escaneada", _red2(tot), _red2(w["recibido"])))
        elif estado == "EN WMS SIN ERP":
            lectura = ("Logística confirmó %s y ninguna entrada de compra del ERP trae este artículo. Pedir a Compras la entrada o revisar si entró con otro código; confirmar con la factura del proveedor."
                       % _red2(w["recibido"]))
        elif estado == "PENDIENTE DE COMPRAS":
            lectura = "Compras todavía no cierra la recepción (%d días)%s." % (dias_abierta, ("; ya hay entradas de la misma orden: " + ", ".join(c["id"] for c in receps)) if receps else "")
        elif estado == "SIN CONFIRMAR EN WMS":
            lectura = "Logística no ha confirmado lo recibido" + (", pero Compras ya cerró la recepción." if t["estado_logistica"] == "Exportado ERP" else ".")
        elif estado == "RECIBIDO EN CERO":
            lectura = "Logística confirmó 0 y no hay entrada en el ERP."
        elif any(p["via"] != "tecleada" for p in w["pares"]):
            lectura = "Cuadra con %s, que Compras no tecleó en la recepción." % " y ".join("la entrada " + c["id"] for c in receps)
        if abierta and dias_abierta > RECEP_DIAS_COMPRAS and estado in ("EN WMS SIN ERP", "BRECHA"):
            lectura = "Compras no ha cerrado la recepción en %d días. %s" % (dias_abierta, lectura)
        if hay_no:
            lectura = ("La factura tecleada en el WMS (%s) no es la del ERP (%s). %s" % (fact_txt, erp_txt, lectura)).strip()
        if adelanto is not None and adelanto >= 1:
            c_ad = sorted(con_kardex, key=lambda c: c["kardex"])[0]
            lectura = (lectura + " El ERP registró la compra el %s, %d %s antes de que el WMS la recibiera (%s): esos días el sistema mostró %s que no habían llegado."
                       % (ddmm(c_ad["kardex"]), adelanto, "día" if adelanto == 1 else "días", ddmm(t["fecha"]), _red2(tot))).strip()
        elif adelanto is not None and -adelanto > RECEP_DIAS_COMPRAS:
            lectura = (lectura + " Compras registró la entrada %d días después de recibida." % (-adelanto)).strip()
        data.append({
            "01_FECHA": t["fecha"], "02_ARTICULO": w["articulo"], "03_DESCRIPCION": desc or "", "04_ALM": t["alm"], "05_ESTADO": estado,
            "06_ENTRY_IDS": ", ".join(c["id"] for c in receps) if receps else ", ".join(_unicos([x["entrada"] for x in t["tecleadas"]])),
            "07_CONTEO": t["id"], "08_QTY_ERP_REG": _red2(reg), "09_QTY_ERP_OFE": _red2(ofe), "10_QTY_ERP_TOT": _red2(tot),
            "11_QTY_WMS": "" if w["recibido"] is None else _red2(w["recibido"]),
            "12_DIFF": "" if w["recibido"] is None else _red2(w["recibido"] - tot),
            "13_PROVEEDOR": receps[0]["proveedor"] if receps else t["proveedor"],
            "14_ORDEN": ", ".join(_unicos([c["orden"] for c in receps])) if receps else ", ".join(t["ordenes"]),
            "15_FACTURA_WMS": fact_txt, "16_FACTURA_ERP": erp_txt, "17_FACTURA_COINCIDE": "NO" if hay_no else ("SÍ" if coincide else "—"),
            "18_ENLACE": "; ".join(_unicos(enlace)), "19_FACTURA_ESCANEADA": " ".join(escaneada), "20_FOTOS": " ".join(fotos),
            "21_LECTURA": lectura, "22_FECHA_ERP": ", ".join(c["fecha"] for c in receps),
            "23_FECHA_KARDEX": ", ".join(_unicos([c["kardex"] for c in con_kardex])),
            "24_DIAS_ERP_ANTES_DEL_WMS": "" if adelanto is None else adelanto,
            "_tarea": t, "_w": w, "_receps": receps})

    r["fuera_del_wms"] = {}
    for x in r["erp"]:
        c = x["recep"]
        if x["pares"] or x["rem"] <= RECEP_TOL or not en_rango(c["fecha"]):
            continue
        citan = [t for t in r["tareas"] if t["validas"].get(c["emp"] + "|" + c["id"])]
        canceladas = [t for t in citan if t["estado"].startswith("Cancelado")]
        if not citan and (not primera.get(c["suc"]) or c["fecha"] < primera[c["suc"]]):
            r["fuera_del_wms"][c["emp"] + "|" + c["id"]] = 1
            continue
        if not citan and ultima and c["fecha"] >= ultima:
            r.setdefault("pendientes_wms", {})[c["emp"] + "|" + c["id"]] = 1
            continue
        estado = "CANCELADA CON ENTRADA ERP" if canceladas else "SIN REGISTRO WMS"
        t = canceladas[0] if canceladas else (citan[0] if citan else None)
        suyos = [e for e in t["enlaces"] if e["recep"] is c] if t else []
        archivos = [e["archivo"] for e in suyos if e["archivo"]]
        coincide_erp = [e["factura"] for e in suyos if e["factura"] is not None]
        if canceladas:
            lectura = ("La recepción %s está cancelada en el WMS, pero el ERP entró %s con la entrada %s. Confirmar con la factura física si la mercancía llegó."
                       % (t["id"], _red2(x["total"]), c["id"]))
        else:
            lectura = ("El ERP entró %s con la entrada %s de %s (%s) y %s. Confirmar con la factura física que la mercancía llegó.%s"
                       % (_red2(x["total"]), c["id"], c["proveedor"] or "proveedor sin nombre", factura_erp(c),
                          ("la recepción %s la cita, pero Logística no registró este artículo" % t["id"]) if t else "ninguna recepción del WMS la registra",
                          ((" Ojo: la entrada movió inventario en el almacén %s, no en el %s." % (" y ".join(x["movio_en"]), c["suc"]))
                           if x["movio_en"] else " La entrada no movió inventario.") if x["sin_movimiento"] else ""))
        data.append({
            "01_FECHA": c["fecha"], "02_ARTICULO": x["articulo"], "03_DESCRIPCION": c["nombres"].get(x["articulo"], ""), "04_ALM": c["suc"],
            "05_ESTADO": estado, "06_ENTRY_IDS": c["id"], "07_CONTEO": t["id"] if t else "—",
            "08_QTY_ERP_REG": _red2(x["regular"]), "09_QTY_ERP_OFE": _red2(x["oferta"]), "10_QTY_ERP_TOT": _red2(x["total"]),
            "11_QTY_WMS": 0, "12_DIFF": _red2(-x["total"]), "13_PROVEEDOR": c["proveedor"], "14_ORDEN": c["orden"],
            "15_FACTURA_WMS": ", ".join(_unicos([e["doc"] for e in suyos])) if t else "",
            "16_FACTURA_ERP": factura_erp(c), "17_FACTURA_COINCIDE": "NO" if False in coincide_erp else ("SÍ" if coincide_erp else "—"),
            "18_ENLACE": ("la recepción %s tecleó esta entrada" % t["id"]) if t else "ninguna recepción del WMS tecleó esta entrada",
            "19_FACTURA_ESCANEADA": " ".join(u for u in _unicos(archivos) if https(u)),
            "20_FOTOS": " ".join(u for u in _unicos(t["fotos"]) if https(u)) if t else "",
            "21_LECTURA": lectura, "22_FECHA_ERP": c["fecha"], "23_FECHA_KARDEX": c["kardex"], "24_DIAS_ERP_ANTES_DEL_WMS": "",
            "_tarea": t, "_x": x, "_recep": c})

    data.sort(key=lambda a: (RECEP_ORDEN_ESTADO.get(a["05_ESTADO"], 9), -dia(a["01_FECHA"]), a["07_CONTEO"]))
    return data


# ── packing: la lectura de cada linea y los rotulos del reporte ──────────────

TOL_CANT = 0.001
RUTA_MINIMO = 1          # menos de una unidad del master es residuo de decimales, no causa
RUTA_DIAS = 2            # el panel del WMS; la regla usa ctl.parametro ruta.transito_dias


def lectura_packing(cnf, fac, anul, tol=TOL_CANT):
    """Lo cargado contra lo facturado, como _expPacking del Expediente."""
    cnf, fac, anul = float(cnf or 0), float(fac or 0), float(anul or 0)
    if cnf <= tol and fac <= tol:
        return "DESCARTADO"
    if cnf > fac + tol and anul > tol:
        return "FACTURA ANULADA"
    if cnf > fac + tol and fac <= tol:
        return "SIN FACTURA"
    if cnf > fac + tol:
        return "FACTURADO DE MENOS"
    if fac > cnf + tol:
        return "FACTURADO DE MÁS"
    return "OK"


def rotulos_packing(ped, cnf, fac, estado_ruta, factura):
    """CALIDAD, AUDIT y ESTADO del reporte de packing (sql/auditoria_packing.sql, seccion 9)."""
    ped, cnf, fac = float(ped or 0), float(cnf or 0), float(fac or 0)
    completado = str(estado_ruta or "") == "Completado"
    if completado and cnf == 0 and fac == 0:
        calidad = "NO ENTREGADO"
    elif fac == ped:
        calidad = "100% COMPLETO"
    elif fac == 0:
        calidad = "PENDIENTE FACT"
    elif fac < ped:
        calidad = "CORTE"
    else:
        calidad = "EXCEDENTE"
    if fac == cnf:
        audit = "OK"
    elif fac > 0 and cnf == 0:
        audit = "ALERTA: Fact s/Conf"
    elif fac < cnf:
        audit = "ALERTA: Cargado NO Cobrado"
    else:
        audit = "ALERTA: Fact > Cargado"
    if completado and cnf == 0 and fac == 0:
        estado = "DESCARTADO"
    elif str(estado_ruta or "") == "Anulada":
        estado = "ANULADA"
    elif not factura:
        estado = "EN RUTA"
    else:
        estado = "PROCESADO"
    return calidad, audit, estado


def sobreventa(existia, entradas, cargada, facturada, tol=TOL_CANT):
    """QUEDO = EXISTIA + entradas del dia - lo despachado; sobreventa si quedo < 0 y la linea despacho algo."""
    desp = max(float(cargada or 0), float(facturada or 0))
    quedo = float(existia or 0) + float(entradas or 0) - desp
    return round(quedo, 3), (desp > tol and quedo < -0.0005)


def estado_ruta(transito, cargado, facturado, estado_envio, dias, transito_dias=RUTA_DIAS, minimo=RUTA_MINIMO, tol=TOL_CANT):
    """
    El transito de ruta (clase 26) de un envio y un articulo, en unidades del
    master, como _expRuta: efecto = -(transito + facturado - cargado) cuando es
    positivo. Devuelve (efecto, estado, lectura).
    """
    tr, car, fa = float(transito or 0), float(cargado or 0), float(facturado or 0)
    est = str(estado_envio or "").strip()
    efecto = -max(0.0, tr + fa - car)
    abierto = (not est) or est.lower().startswith("abiert")
    if abs(efecto) <= tol:
        return round(efecto, 3), "CUADRA", ("Lo cargado cubre el tránsito: la mercancía sí salió" +
                                             ("; lo cargado sin factura se revisa en el packing." if fa + tol < car else "."))
    if abs(efecto) < minimo:
        return round(efecto, 3), "RESIDUO DECIMAL", "El tránsito dejó %s de menos: residuo de decimales, no explica una diferencia." % round(-efecto, 3)
    if not est:
        return round(efecto, 3), "SIN ENVÍO", "El tránsito descontó %s y no existe un envío con ese número." % round(tr, 3)
    if abierto and dias is not None and dias <= transito_dias:
        return round(efecto, 3), "EN RUTA", ("El envío salió %s y sigue abierto: puede estar en la calle."
                                             % ("hace %d día%s" % (dias, "" if dias == 1 else "s") if dias else "hoy"))
    estado = "ENVÍO ABIERTO" if abierto else "ENVÍO CERRADO SIN REVERSO"
    return round(efecto, 3), estado, ("El tránsito descontó %s%s%s: el sistema tiene %s de menos."
                                      % (round(tr, 3), (", se cargaron %s" % round(car, 3)) if car > tol else " y no se cargó nada",
                                         (" y se facturaron %s" % round(fa, 3)) if fa > tol else " ni se facturó", round(-efecto, 3)))


# ── devoluciones: la conciliacion de tres vias ───────────────────────────────

DEVOLUCION_TOL = 0.01


def bandera_devolucion(devuelta, facturada, reingresada, tiene_factura, sucursal, sucursal_factura, tol=DEVOLUCION_TOL):
    """
    Factura de origen -> devolucion -> reingreso al inventario (clase 7), en
    unidades del master. Una sola bandera por devolucion, la de mayor efecto
    sobre el inventario, como _expDevoluciones del Expediente. Devuelve
    (bandera, efecto); bandera '' = las tres vias cuadran.
    """
    devuelta, facturada, reing = float(devuelta or 0), float(facturada or 0), float(reingresada or 0)
    if reing <= tol:
        return "SIN REINGRESO", -devuelta
    if abs(reing - devuelta) > tol:
        return "REINGRESO DESCUADRADO", reing - devuelta
    if not tiene_factura:
        return "SIN FACTURA DE ORIGEN", reing
    if devuelta > facturada + tol:
        return "DEVUELTA DE MÁS", devuelta - facturada
    if int(sucursal) != int(sucursal_factura if sucursal_factura is not None else -1):
        return "EN OTRA SUCURSAL", reing
    return "", 0.0
