# -*- coding: utf-8 -*-
"""
cierre_conteos.py - Como se cerro la diferencia de cada conteo. Funcion pura.

Es el port de `getReporteConteosCierre` (WMS, Controller_ConteosCierre.js) tal
como quedo el 01/10/2026, y la paridad se mide fila por fila en
banco_conteos_base.py. Lo usa R12: antes R12 buscaba un ajuste que cuadrara con
cada conteo por separado, y eso tiene dos fallas que el modulo ya corrigio:

  · una diferencia tambien se cierra con un conteo posterior que cuadra;
  · si nadie la cerro, el conteo siguiente del mismo producto vuelve a medir la
    MISMA diferencia, y el ajuste que llega despues hay que compararlo con esa
    ultima medicion. El 001016010004 dio +5 el 26/08 y +6 el 01/09; el ERP
    ajusto +5 el 30/09: el +5 salia «ajustado» y el +6 «sin cerrar».

Una fila por producto y cadena de conteos (el conteo y sus recuentos), con el
estado de la fila y el asunto al que pertenece. Un ASUNTO es la diferencia de
un producto en un almacen desde que aparece hasta que un ajuste la cubre o un
conteo cuadra.

Nada aqui lee de ninguna parte: recibe los renglones contados y los ajustes.
"""
import datetime as dt
import math

TOL = 0.001               # menos de esto es residuo de decimales
MARGEN_PCT = 0.02         # el ERP redondea y el WMS no
MARGEN_MIN = 0.5
DIAS_HABILES = 3          # ventana para considerar el ajuste «a tiempo»
PARCIAL_MIN = 0.5         # desde la mitad se dice «ajustado en parte»
ABIERTOS = ("Abierto", "Conteo Iniciado")
CANCELADOS = ("Cancelado", "Cancelado - No Cumplimiento")
MENOS = u"−"
FLECHA = u" → "


def red(n):
    """Math.round(n * 1000) / 1000 de JavaScript: el medio redondea hacia arriba."""
    return math.floor((float(n or 0)) * 1000 + 0.5) / 1000.0


def num(x):
    """El numero como lo escribe JavaScript: 5 y no 5.0."""
    x = float(x)
    return str(int(x)) if x == int(x) else repr(x)


def fmt_dif(d):
    return "+" + num(d) if d > 0 else MENOS + num(abs(d)) if d < 0 else "0"


def edificio(alm):
    return "SEDE" if str(alm) in ("101", "102") else str(alm)


def ddmm(f):
    p = str(f)[:10].split("-")
    return p[2] + "/" + p[1] if len(p) == 3 else str(f)


def habiles_lv(a, b):
    """Dias habiles de a (incluido) a b (excluido), de lunes a viernes: el del modulo del WMS."""
    d1, d2 = dt.date.fromisoformat(str(a)[:10]), dt.date.fromisoformat(str(b)[:10])
    n = 0
    while d1 < d2:
        if d1.weekday() < 5:
            n += 1
        d1 += dt.timedelta(days=1)
    return n


def cerrar(lineas, ajustes, master, desde, hasta, almacenes=None, habiles=habiles_lv):
    """
    lineas   renglones contados de conteos cerrados, EN EL ORDEN DE LA HOJA:
             {conteo, codigo, alm, raiz, momento, fecha, estado, dif}
             (momento 'AAAA-MM-DD HH:MM:SS', fecha 'AAAA-MM-DD', alm texto)
    ajustes  {(master, edificio): [{fecha, doc, cant}]}
    master   {codigo: master}
    Devuelve las filas, la mas reciente primero, cada una con su asunto.
    """
    almacenes = [str(a) for a in (almacenes or [])]
    con_dif = lambda l: abs(l["dif"]) > TOL   # noqa: E731
    del_master = lambda c: master.get(c) or c   # noqa: E731

    por_codigo, orden = {}, []
    for l0 in lineas:
        # Un renglon sin cantidad tecleada no es un cero: nadie lo conto.
        if not l0.get("contado", True) or l0.get("dif") is None or l0["estado"] in ABIERTOS or l0["estado"] in CANCELADOS:
            continue
        l = dict(l0)
        l["dif"], l["alm"] = red(l["dif"]), str(l["alm"])       # se decide con la cifra que se lee, no con el float crudo
        k = l["codigo"] + "|" + l["alm"]
        if k not in por_codigo:
            por_codigo[k] = []
            orden.append(k)
        por_codigo[k].append(l)

    claves = []
    for k in orden:
        por_codigo[k].sort(key=lambda x: x["momento"])          # estable, como en V8
        pasos = por_codigo[k]
        if almacenes and str(pasos[0]["alm"]) not in almacenes:
            continue
        if not any(con_dif(x) and desde <= x["fecha"] <= hasta for x in pasos):
            continue
        claves.append(k)

    def lista(l):
        return ajustes.get((del_master(l["codigo"]), edificio(l["alm"]))) or []

    def ajustes_de(l, dif, desde_f, hasta_f, incluye_hasta):
        margen = max(MARGEN_MIN, abs(dif) * MARGEN_PCT)
        cand = [a for a in lista(l) if a["fecha"] >= desde_f and
                (not hasta_f or (a["fecha"] <= hasta_f if incluye_hasta else a["fecha"] < hasta_f))]
        cand.sort(key=lambda a: a["fecha"])
        uno = next((a for a in cand if abs(a["cant"] - dif) <= margen), None)
        if uno:
            return {"completo": True, "docs": [uno], "suma": red(uno["cant"]), "fecha": uno["fecha"], "resto": 0.0}
        docs, suma = [], 0.0
        for a in cand:
            if a["cant"] * dif <= 0 or abs(suma + a["cant"]) > abs(dif) + margen:
                continue
            docs.append(a)
            suma += a["cant"]
            if abs(suma - dif) <= margen:
                return {"completo": True, "docs": docs, "suma": red(suma), "fecha": a["fecha"], "resto": 0.0}
        if not docs:
            return None
        return {"completo": False, "docs": docs, "suma": red(suma), "fecha": docs[-1]["fecha"], "resto": red(dif - suma)}

    def buscar_ajuste(l, dif, desde_f, antes_de):
        margen = max(MARGEN_MIN, abs(dif) * MARGEN_PCT)
        cand = [a for a in lista(l) if a["fecha"] >= desde_f and (not antes_de or a["fecha"] < antes_de)
                and abs(a["cant"] - dif) <= margen]
        cand.sort(key=lambda a: a["fecha"])
        return cand[0] if cand else None

    nombrar = lambda aj: " + ".join(a["doc"] for a in aj["docs"])   # noqa: E731
    con_que = lambda a: ("con %d asientos (%s)" % (len(a["docs"]), nombrar(a))) if len(a["docs"]) > 1 else "con el " + a["docs"][0]["doc"]   # noqa: E731

    # ── Los asuntos ──
    episodios = []
    for k in claves:
        ep, dueno = None, {}
        for s in por_codigo[k]:
            suyo = dueno.get(s["raiz"])
            if suyo is None:
                if ep is not None:
                    cerro = ep["cuadrado"]
                    if not cerro and ep["ult"] is not None:
                        aj = ajustes_de(ep["ult"], ep["ult"]["dif"], ep["ult"]["fecha"], s["fecha"], False)
                        cerro = bool(aj and aj["completo"])
                    if cerro:
                        ep = None
                if ep is None:
                    ep = {"k": k, "pasos": [], "ult": None, "cuadrado": True}
                    episodios.append(ep)
                dueno[s["raiz"]] = ep
                suyo = ep
            suyo["pasos"].append(s)
            if con_dif(s):
                suyo["ult"], suyo["cuadrado"] = s, False
            else:
                suyo["cuadrado"] = True

    data = []
    for n_asunto, ep in enumerate(episodios):
        pasos = ep["pasos"]
        i_def = max([i for i, x in enumerate(pasos) if con_dif(x)], default=-1)
        if i_def < 0:
            continue
        d, dif_def = pasos[i_def], pasos[i_def]["dif"]
        cerrador = pasos[i_def + 1] if i_def + 1 < len(pasos) else None
        despues = next((x for x in por_codigo[ep["k"]] if x["momento"] > d["momento"] and not any(x is p for p in pasos)), None)
        fin = cerrador["fecha"] if cerrador else despues["fecha"] if despues else None
        aj = ajustes_de(d, dif_def, d["fecha"], fin, bool(cerrador))
        completo = aj if aj and aj["completo"] else None
        parcial = aj if aj and not aj["completo"] and abs(aj["suma"]) >= abs(dif_def) * PARCIAL_MIN else None
        chico = aj if aj and not completo and not parcial else None
        if not aj:
            sueltos = sorted([a for a in lista(d) if a["fecha"] >= d["fecha"] and (not fin or a["fecha"] < fin)], key=lambda a: a["fecha"])
            if sueltos:
                chico = {"docs": sueltos, "suma": red(sum(a["cant"] for a in sueltos)), "fecha": sueltos[-1]["fecha"]}
        desenlace = "ajuste" if completo else "cuadro" if cerrador else "parcial" if parcial else "abierto"

        cadenas, por_raiz = [], {}
        for x in pasos:
            if x["raiz"] not in por_raiz:
                por_raiz[x["raiz"]] = []
                cadenas.append(por_raiz[x["raiz"]])
            por_raiz[x["raiz"]].append(x)

        filas = []
        for cad in cadenas:
            i_ult = max([i for i, x in enumerate(cad) if con_dif(x)], default=-1)
            if i_ult < 0:
                continue
            l, dif = cad[i_ult], cad[i_ult]["dif"]
            cierre = l["fecha"]
            if not cierre or cierre < desde or cierre > hasta:
                continue
            es_def = l is d
            en_cadena = cad[i_ult + 1] if i_ult + 1 < len(cad) else None
            anterior = cad[i_ult - 1]["dif"] if i_ult > 0 else None
            trayectoria = FLECHA.join(fmt_dif(x["dif"]) for x in cad)
            evolucion = ""
            if en_cadena:
                evolucion = u"CUADRÓ"
            elif anterior is not None:
                if abs(anterior) <= TOL:
                    evolucion = u"APARECIÓ"
                elif anterior * dif < 0:
                    evolucion = u"CAMBIÓ DE SIGNO"
                elif abs(abs(dif) - abs(anterior)) <= TOL:
                    evolucion = "IGUAL"
                else:
                    evolucion = u"SUBIÓ" if abs(dif) > abs(anterior) else u"BAJÓ"

            previos = []
            for i in range(i_ult):
                p = cad[i]
                if abs(p["dif"]) <= TOL:
                    continue
                ap = buscar_ajuste(p, p["dif"], p["fecha"], cad[i + 1]["fecha"])
                if ap:
                    previos.append("%s de %s con %s el %s" % (fmt_dif(p["dif"]), p["conteo"], ap["doc"], ddmm(ap["fecha"])))

            estado, cerro_con, cerro_fecha, dias, lectura, queda = None, "", "", "", "", 0.0
            propio = buscar_ajuste(l, dif, cierre, None)
            otro = en_cadena or next((x for x in por_codigo[l["codigo"] + "|" + str(l["alm"])]
                                      if x["raiz"] != l["raiz"] and x["momento"] > l["momento"]), None)
            otro_cuadro = bool(otro and not con_dif(otro))
            medido = "" if es_def else "El conteo %s del %s lo volvió a medir (%s)" % (d["conteo"], ddmm(d["fecha"]), fmt_dif(dif_def))
            if propio:
                dias = habiles(cierre, propio["fecha"])
                cerro_con, cerro_fecha = "ajuste " + propio["doc"], propio["fecha"]
                if dias <= DIAS_HABILES:
                    estado = "AJUSTADO"
                    lectura = u"El ERP lo ajustó con el %s el %s." % (propio["doc"], ddmm(propio["fecha"]))
                else:
                    estado = "AJUSTADO TARDE"
                    lectura = u"El ajuste %s cuadra, pero entró %d días hábiles después del cierre." % (propio["doc"], dias)
            elif otro_cuadro:
                estado, cerro_con, cerro_fecha = u"RECONTADO Y CUADRÓ", otro["conteo"], otro["fecha"]
                dias = habiles(cierre, cerro_fecha or cierre)
                lectura = u"%s%s del %s volvió a contarlo y cuadró: la diferencia no era de mercancía." % (
                    "El recuento " if en_cadena else "El conteo ", otro["conteo"], ddmm(cerro_fecha))
            elif desenlace == "ajuste":
                dias = habiles(cierre, completo["fecha"])
                cerro_con, cerro_fecha = "ajuste " + nombrar(completo), completo["fecha"]
                if dias <= DIAS_HABILES:
                    estado = "AJUSTADO"
                    lectura = (u"El ERP lo ajustó %s el %s." % (con_que(completo), ddmm(completo["fecha"])) if es_def else
                               u"%s y el ERP lo ajustó %s el %s." % (medido, con_que(completo), ddmm(completo["fecha"])))
                else:
                    estado = "AJUSTADO TARDE"
                    lectura = (u"El ajuste %s cuadra, pero entró %d días hábiles después del cierre." % (nombrar(completo), dias) if es_def else
                               u"%s y el ERP lo ajustó %s el %s, %d días hábiles después de este conteo." % (
                                   medido, con_que(completo), ddmm(completo["fecha"]), dias))
            elif desenlace == "cuadro":
                estado, cerro_con, cerro_fecha = u"RECONTADO Y CUADRÓ", cerrador["conteo"], cerrador["fecha"]
                dias = habiles(cierre, cerro_fecha or cierre)
                lectura = u"%s%s del %s volvió a contarlo y cuadró: la diferencia no era de mercancía." % (
                    "El recuento " if cerrador["raiz"] == l["raiz"] else "El conteo ", cerrador["conteo"], ddmm(cerro_fecha))
            elif desenlace == "parcial":
                estado, cerro_con, cerro_fecha = "AJUSTADO EN PARTE", "ajuste " + nombrar(parcial), parcial["fecha"]
                dias, queda = habiles(cierre, parcial["fecha"]), parcial["resto"]
                lectura = (u"%sEl ERP ajustó %s de %s %s el %s: quedan %s sin ajustar." % (
                    "" if es_def else medido + ". ", fmt_dif(parcial["suma"]), fmt_dif(dif_def), con_que(parcial),
                    ddmm(parcial["fecha"]), fmt_dif(parcial["resto"])))
            elif not es_def:
                sig = pasos[next(i for i, x in enumerate(pasos) if x is l) + 1]
                estado, cerro_con, cerro_fecha, queda = "RECONTADO, SIGUE", sig["conteo"], sig["fecha"], dif
                dias = habiles(cierre, cerro_fecha or cierre)
                lectura = u"El conteo %s del %s lo volvió a contar y salió %s: la diferencia sigue ahí." % (
                    sig["conteo"], ddmm(cerro_fecha), num(red(sig["dif"])))
            else:
                estado, queda = "SIN CERRAR", dif
                lectura = (u"El ERP ajustó %s %s el %s, pero este conteo dio %s: el ajuste no lo cubre." % (
                    fmt_dif(chico["suma"]), con_que(chico), ddmm(chico["fecha"]), fmt_dif(dif_def)) if chico else
                           u"Nadie lo ajustó en el ERP ni lo volvió a contar.")
            prefijo = ""
            if len(cad) > 1:
                prefijo = "Contado %d veces desde %s: %s (%s). " % (len(cad), cad[0]["conteo"], trayectoria, evolucion.lower())
            if previos:
                prefijo += u"Antes, el ERP había ajustado el " + " y el ".join(previos) + ". "

            fila = {"asunto": n_asunto, "cierre": cierre, "conteo": l["conteo"], "estado_conteo": l["estado"], "alm": str(l["alm"]),
                    "codigo": l["codigo"], "dif": red(dif), "estado": estado, "cerro_con": cerro_con, "cerro_fecha": cerro_fecha,
                    "dias": dias, "lectura": prefijo + lectura, "evolucion": evolucion,
                    "trayectoria": trayectoria if len(cad) > 1 else "", "veces": len(cad),
                    "conteo_raiz": cad[0]["conteo"] if cad[0]["conteo"] != l["conteo"] else "",
                    "queda": red(queda), "vigente": False,
                    # Para R12: ¿el WMS dio por «cerrado con ajuste» algun conteo de la cadena que arrojo diferencia?
                    "cca": any(x["estado"] == "Cerrado con Ajuste" and con_dif(x) for x in cad),
                    "linea": l}
            filas.append(fila)
            data.append(fila)

        abiertas = [f for f in filas if f["estado"] in ("SIN CERRAR", "RECONTADO, SIGUE", "AJUSTADO EN PARTE")]
        if desenlace in ("abierto", "parcial") and abiertas:
            vig = abiertas[0]
            for f in abiertas[1:]:
                if f["cierre"] >= vig["cierre"]:
                    vig = f
            vig["vigente"] = True

    data.sort(key=lambda f: f["cierre"], reverse=True)       # estable, como en V8
    return data


def para_r12(filas):
    """
    Lo que R12 dice de cada asunto: [(fila, severidad)].

    Solo los asuntos donde el WMS dio algun conteo por «cerrado con ajuste», y
    uno por asunto, en su ultima fila asi cerrada: la misma diferencia contada
    diez veces es un problema, no diez. Severidad None si se cerro a tiempo
    (ajuste o conteo que cuadro), 'A' si el ajuste llego tarde, 'B' si sigue
    abierta: sin cerrar, vuelta a ver por otro conteo, o ajustada solo en parte.
    """
    por_asunto = {}
    for f in filas:
        por_asunto.setdefault(f["asunto"], []).append(f)
    salida = []
    for del_asunto in por_asunto.values():
        cca = [f for f in del_asunto if f["cca"]]
        if not cca:
            continue
        f = max(cca, key=lambda x: x["linea"]["momento"])
        sev = None if f["estado"] in ("AJUSTADO", u"RECONTADO Y CUADRÓ") else "A" if f["estado"] == "AJUSTADO TARDE" else "B"
        salida.append((f, sev))
    return salida
