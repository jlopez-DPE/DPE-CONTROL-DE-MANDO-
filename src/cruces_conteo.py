# -*- coding: utf-8 -*-
"""
cruces_conteo.py - El cruce dentro del conteo y la diferencia real.

Dos codigos de la misma familia contados en el mismo conteo con diferencias
de signo contrario: lo que le sobra a uno le falta al otro. Se netea antes de
buscar causas, y lo que queda -el residuo- es la diferencia real, la que hay
que investigar.

POR QUE EXISTE

    Conteo del 202 (San Cristobal), septiembre 2026: cinta 90X72 +5.98 cajas y
    cinta 2X70 -7.01 (juntas -1.03), PVC #14 +9 y PVC #16 -7 (juntos +2). El
    motor decia "diferencia no explicada" en los cuatro: cada codigo vivia en
    un prefijo distinto (001011 / 002015, 1611 / 1615) y nunca comparaba un
    conteo con otro. Por eso la familia es ahora el prefijo MAS la subclase
    del catalogo, y las otras lineas del conteo entran al analisis.

LA FAMILIA

    Prefijo de seis digitos mas la subclase (TinvClasesSub, llave doble
    ClaseID + ClaseSubID). Una subclase de mas de TOPE_SUBCLASE articulos es un
    rubro -FUNDAS PLASTICAS tiene 423, BANDEJAS DOBLES 157- y no entra: en la
    prueba de pares mezclaria fundas que nadie confunde.

EL REPARTO

    Lo que cubren las lineas opuestas se reparte entre el articulo y las
    lineas de su mismo signo en proporcion a su tamano: si dos sobrantes
    comparten un faltante, ninguno se lo lleva entero. Solo se suman lineas de
    la misma unidad (cajas con cajas).

Es el espejo de _expCrucesConteo en Controller_Expediente.js; el banco
banco_cruces.js compara los dos linea por linea.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from src import hipotesis, sic

NIVEL_FAMILIA = 6
TOPE_SUBCLASE = 60      # una subclase mas grande es un rubro, no un grupo de gemelos
TOL_RESIDUO = 0.001     # lo que queda del cruce por debajo de esto es cero
MIN_HISTORIA = 5        # movimientos para afirmar que un articulo nunca se fracciona

RX_OTRA = re.compile(r"([0-9A-Za-z]{3,})\s*[=:\t]\s*([+\-−]?\d+(?:\.\d+)?(?:,\d{1,3}(?![\d=:]))?)")
RX_SUELTO = re.compile(r"[+\-−]?\d+(?:[.,]\d+)?")

PLURAL = {"fardo": "fardos", "unidad": "unidades", "caja": "cajas", "paquete": "paquetes",
          "rollo": "rollos", "saco": "sacos", "galon": "galones", "libra": "libras", "docena": "docenas"}


def unidades(u):
    """La unidad del catalogo en plural para las frases."""
    x = " ".join(str(u or "").split()).lower()
    if not x:
        return "unidades"
    if x in PLURAL:
        return PLURAL[x]
    return x if x.endswith("s") else (x + "s" if x[-1] in "aeiou" else x + "es")


def _num(t):
    return float(str(t).replace("−", "-").replace(",", "."))


def limpiar(c):
    return str(c or "").replace("'", "").replace('"', "").strip().upper()


def leer_otras(texto):
    """
    "-7.014, 1011010003=5.982; 1611=9" -> {"diferencia": -7.014, "otras": [...]}.

    Las otras lineas van como codigo=diferencia (tambien ":" o tabulador, como
    sale al pegar de Excel). El numero suelto que queda es la diferencia del
    articulo. La coma decimal vale solo con 1 a 3 digitos detras: "9,1615=-7"
    son dos lineas, no 9.1615.
    """
    s = str(texto or "")
    otras = []
    for m in RX_OTRA.finditer(s):
        try:
            otras.append({"codigo": limpiar(m.group(1)), "diferencia": _num(m.group(2))})
        except ValueError:
            pass
    resto = RX_OTRA.sub(" ", s)
    m = RX_SUELTO.search(resto)
    return {"diferencia": _num(m.group(0)) if m else None, "otras": otras}


def mismo_codigo(c, lista):
    """Tolera los ceros que Excel se come: 1011010003 es 001011010003."""
    a = limpiar(c)
    pad = a.zfill(12) if a.isdigit() and len(a) < 12 else a
    return any(limpiar(x) in (a, pad) for x in lista)


def familia(articulo, base=None):
    """
    Los hermanos del articulo: prefijo mas subclase (si no es un rubro).
    Devuelve (lista ordenada, info) con info = nombre, articulos y si se uso.
    """
    base = base or sic.DPE
    pre = articulo[:NIVEL_FAMILIA].replace("'", "''")
    a_ = articulo.replace("'", "''")
    f = sic.consultar(f"""
        SELECT ArticuloID, 'F' AS Tipo, '' AS Subclase
        FROM {base}.dbo.TinvArticulos WITH (NOLOCK) WHERE ArticuloID LIKE '{pre}%'
        UNION ALL
        SELECT a.ArticuloID, 'S' AS Tipo, RTRIM(ISNULL(s.Nombre, '')) AS Subclase
        FROM {base}.dbo.TinvArticulos b WITH (NOLOCK)
        JOIN {base}.dbo.TinvArticulos a WITH (NOLOCK)
             ON a.ClaseID = b.ClaseID AND a.ClaseSubID = b.ClaseSubID
        LEFT JOIN {base}.dbo.TinvClasesSub s WITH (NOLOCK)
             ON s.ClaseID = b.ClaseID AND s.ClaseSubID = b.ClaseSubID
        WHERE b.ArticuloID = '{a_}'""", base)
    fam = {articulo}
    sub, nombre = set(), ""
    for r in f.itertuples():
        c = limpiar(r.ArticuloID)
        if not c:
            continue
        if r.Tipo == "S":
            sub.add(c)
            nombre = nombre or str(r.Subclase or "").strip()
        else:
            fam.add(c)
    usada = 0 < len(sub) <= TOPE_SUBCLASE
    agregados = len(sub - fam) if usada else 0
    if usada:
        fam |= sub
    return sorted(fam), {"nombre": nombre, "articulos": len(sub), "usada": usada, "agregados": agregados}


def fichas_lote(codigos, base=None):
    """Nombre y unidad de varios codigos. Devuelve (fichas, alias codigo_tecleado -> codigo)."""
    base = base or sic.DPE
    pedidos = set()
    for c in codigos:
        a = limpiar(c)
        if a:
            pedidos.add(a)
            if a.isdigit() and len(a) < 12:
                pedidos.add(a.zfill(12))
    fichas, alias = {}, {}
    if pedidos:
        lista = ",".join("'%s'" % p.replace("'", "''") for p in sorted(pedidos))
        f = sic.consultar(f"""
            SELECT a.ArticuloID, a.Nombre, m.Nombre AS Medida
            FROM {base}.dbo.TinvArticulos a WITH (NOLOCK)
            LEFT JOIN {base}.dbo.TinvMedidas m WITH (NOLOCK) ON m.MedidaID = a.MedidaID
            WHERE a.ArticuloID IN ({lista})""", base)
        for r in f.itertuples():
            fichas[limpiar(r.ArticuloID)] = {"nombre": " ".join(str(r.Nombre or "").split()),
                                             "unidad": (" ".join(str(r.Medida or "").split()) or "unidades").lower()}
    for c in codigos:
        a = limpiar(c)
        pad = a.zfill(12) if a.isdigit() and len(a) < 12 else a
        alias[a] = a if a in fichas else pad if pad in fichas else a
    return fichas, alias


def _cant(n):
    """+1,234.50 / −1,234.50, como los imprime el redactor."""
    if not n:
        return "0.00"
    return ("+" if n > 0 else "−") + f"{abs(n):,.2f}"


def cruces(articulo, dif, unidad, lineas, fam_set, fichas, conteo="", fecha=None):
    """
    Netea el cruce del articulo con las otras lineas del mismo conteo. Funcion
    pura: mismas entradas, mismo resultado que _expCrucesConteo.
    lineas: [{"codigo", "diferencia", opcional "descripcion", "umb"}].
    fam_set: conjunto de codigos, o dict codigo -> 1 / "matriz" (socio de la
    matriz de cruces del WMS, que cuenta aunque sea de otra familia).
    """
    red = lambda x: round(x * 1000) / 1000   # noqa: E731
    norm = lambda u: str(u or "").strip().lower()   # noqa: E731
    out = {"conteo": conteo or "", "lineas": [], "fuera_de_familia": 0, "opuestas": 0, "cubierto": 0,
           "fuerza": 0, "residuo": None if dif is None else red(dif),
           "neto_familia": None if dif is None else red(dif), "hipotesis": None}
    if dif is None or not dif or not lineas:
        return out
    suma_op = suma_mis = suma = 0.0
    opuestas = []
    for l in lineas:
        c = limpiar(l.get("codigo"))
        if not c or c == articulo:
            continue
        if c not in fam_set:
            out["fuera_de_familia"] += 1
            continue
        de_matriz = isinstance(fam_set, dict) and fam_set.get(c) == "matriz"
        try:
            d = float(l.get("diferencia"))
        except (TypeError, ValueError):
            continue
        if abs(d) < TOL_RESIDUO:
            continue
        fi = fichas.get(c, {})
        misma = norm(fi.get("unidad") or l.get("umb")) == norm(unidad)
        rel = "otra unidad" if not misma else ("opuesta" if (d > 0) != (dif > 0) else "mismo sentido")
        linea = {"codigo": c, "nombre": fi.get("nombre") or l.get("descripcion") or "",
                 "unidad": fi.get("unidad") or norm(l.get("umb")), "diferencia": red(d), "relacion": rel}
        if de_matriz:
            linea["matriz"] = True
        out["lineas"].append(linea)
        if not misma:
            continue
        suma += d
        if rel == "opuesta":
            suma_op += abs(d)
            opuestas.append(c)
        else:
            suma_mis += abs(d)
    out["lineas"].sort(key=lambda x: (-abs(x["diferencia"]), x["codigo"]))
    a, signo = abs(dif), (1 if dif > 0 else -1)
    cubierto = min(a, suma_op * a / (a + suma_mis)) if suma_op else 0.0
    out["opuestas"] = len(opuestas)
    out["cubierto"] = red(cubierto)
    out["fuerza"] = round(cubierto / a * 1000) / 1000
    out["residuo"] = red(signo * (a - cubierto))
    out["neto_familia"] = red(dif + suma)
    if abs(out["residuo"]) < TOL_RESIDUO:
        out["residuo"] = 0
    if not opuestas or cubierto < TOL_RESIDUO:
        return out
    socios = [l for l in out["lineas"] if l["relacion"] == "opuesta"]
    uno = len(socios) == 1
    out["hipotesis"] = {
        "causa": "Cruce dentro del conteo", "confianza": hipotesis._nivel(out["fuerza"]),
        "razonamiento": ("En el mismo conteo" + (f" ({conteo})" if conteo else "") +
                         (", el código " if uno else ", los códigos ") +
                         ", ".join(f"{l['codigo']} ({_cant(l['diferencia'])})" for l in socios) +
                         (", de la misma familia o de la matriz de cruces, y de la misma unidad, "
                          if any(l.get("matriz") for l in socios) else ", de la misma familia y la misma unidad, ") +
                         ("dio" if uno else "dieron") +
                         " la diferencia contraria: lo que le sobra a uno le falta al otro. Cubre" +
                         ("" if uno else "n") + f" {cubierto:,.2f} de las {a:,.2f} {unidades(unidad)} de este artículo" +
                         (f"; quedan {_cant(out['residuo'])}, que es la diferencia real." if out["residuo"]
                          else ": no queda diferencia.")),
        "socio": ", ".join(l["codigo"] for l in socios),
    }
    return out


def fracciones(codigos, almacenes, desde, hasta):
    """Movimientos, movimientos en fraccion y existencia actual de cada codigo en las dos bases."""
    if not codigos:
        return {}
    lista = ",".join("'%s'" % limpiar(c).replace("'", "''") for c in codigos)
    alm = f" AND d.AlmacenID IN ({','.join(str(int(a)) for a in almacenes)})" if almacenes else ""
    alm2 = f" AND AlmacenID IN ({','.join(str(int(a)) for a in almacenes)})" if almacenes else ""
    h = {}
    for base in (sic.DPE, sic.OPT):
        f = sic.consultar(f"""
            SELECT d.ArticuloID AS Codigo, COUNT(*) AS Movs,
                   SUM(CASE WHEN d.Cantidad <> ROUND(d.Cantidad, 0) THEN 1 ELSE 0 END) AS Fracc
            FROM {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
            WHERE d.ArticuloID IN ({lista}){alm} AND d.ClaseMovimientoID <> 26
              AND d.MODIFICADO >= '{desde}' AND d.MODIFICADO <= '{hasta} 23:59:59'
            GROUP BY d.ArticuloID""", base)
        for r in f.itertuples():
            x = h.setdefault(limpiar(r.Codigo), {"movs": 0, "fracc": 0, "exist": 0.0})
            x["movs"] += int(r.Movs or 0)
            x["fracc"] += int(r.Fracc or 0)
        e = sic.consultar(f"""
            SELECT ArticuloID AS Codigo, SUM(CAST(Exist AS float)) AS Exist
            FROM {base}.dbo.TinvArticulosAlmacenes WITH (NOLOCK)
            WHERE ArticuloID IN ({lista}){alm2} GROUP BY ArticuloID""", base)
        for r in e.itertuples():
            x = h.setdefault(limpiar(r.Codigo), {"movs": 0, "fracc": 0, "exist": 0.0})
            x["exist"] += float(r.Exist or 0)
    return h


def fraccion_imposible(fisico, h):
    """True si el fisico trae fraccion y el articulo nunca se movio en fracciones."""
    if fisico is None or not h or h["movs"] < MIN_HISTORIA or h["fracc"] > 0:
        return False
    return abs(fisico - round(fisico)) > 0.001


def ultimos(codigos, almacenes):
    """Ultimo movimiento del articulo, su ultima toma fisica y la ultima toma fisica del almacen."""
    lista = ",".join("'%s'" % limpiar(c).replace("'", "''") for c in codigos)
    alm = f" AND d.AlmacenID IN ({','.join(str(int(a)) for a in almacenes)})" if almacenes else ""
    out = {"movimiento": None, "toma_articulo": None, "toma_almacen": None}

    def mejor(k, x):
        if x["fecha"] and (not out[k] or x["fecha"] > out[k]["fecha"]):
            out[k] = x
    for base in (sic.DPE, sic.OPT):
        de = (f"FROM {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK) "
              f"JOIN {base}.dbo.TinvMovimientos m WITH (NOLOCK) ON m.MovimientoID = d.MovimientoID "
              f"JOIN {base}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID ")
        for k, filtro in (("movimiento", "d.ClaseMovimientoID <> 26"), ("toma_articulo", "d.ClaseMovimientoID IN (8, 9)")):
            f = sic.consultar(f"""SELECT TOP 1 CONVERT(varchar(10), d.MODIFICADO, 120) AS Fecha,
                                         CAST(m.Documento AS varchar(30)) AS Doc, cm.Nombre AS Clase
                                  {de} WHERE d.ArticuloID IN ({lista}){alm} AND {filtro}
                                  ORDER BY d.MODIFICADO DESC""", base)
            for r in f.itertuples():
                mejor(k, {"fecha": str(r.Fecha)[:10], "doc": str(r.Doc).strip(), "clase": str(r.Clase or "").strip().lower()})
        if almacenes:
            f = sic.consultar(f"""SELECT CONVERT(varchar(10), MAX(d.MODIFICADO), 120) AS Fecha
                                  FROM {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
                                  WHERE d.ClaseMovimientoID IN (8, 9){alm}""", base)
            for r in f.itertuples():
                if r.Fecha:
                    mejor("toma_almacen", {"fecha": str(r.Fecha)[:10], "doc": "", "clase": ""})
    return out
