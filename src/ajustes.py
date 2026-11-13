# -*- coding: utf-8 -*-
"""
ajustes.py - Las cuatro pruebas que salieron de la investigacion del 26/08.

causas_sic.py mira el kardex completo y responde "que le paso a este
producto". Este modulo mira solo los ajustes manuales y responde algo
distinto: "quien toco el saldo teorico, con que autoridad, y si lo dejo
cuadrado". Son preguntas de control interno, no de inventario.

LAS CUATRO PRUEBAS

    pares_desbalanceados   Un cruce de inventario mueve cantidad de un codigo
                           a otro: la suma tiene que dar cero. En mayo de 2026
                           aparecieron dos pares que no cerraban, uno en Wipes
                           (-124.30 cajas) y otro en Cinturin (-208.01 fardos).

    pares_que_se_anulan    Dos documentos del mismo dia con los mismos
                           articulos y las mismas cantidades en sentido
                           contrario. Efecto neto cero, pero alguien intento
                           corregir algo y termino donde empezo.

    reverso_pendiente      Un ajuste que su propio autor llamo "provisional"
                           y que nadie reverso. Se evalua por renglon, no por
                           documento: el 10102706 entro 18 de XL y 20 de PULL
                           L como provisionales, y solo los 18 se corrigieron.

    sin_origen             Un ajuste que no nace de un conteo (clases 8 y 9)
                           ni cita el documento que lo motiva. De los diez
                           ajustes de Wipes de 2026, siete no citan nada.

LA REGLA QUE NO SE NEGOCIA

    Todo se une por MovimientoID, nunca por Documento. En el ERP hay numeros
    de documento repetidos entre movimientos de anos distintos: el 10102807
    de mayo de 2026 comparte numero con un movimiento viejo de bandejas.
    Cruzar por Documento produjo dos hallazgos falsos durante la
    investigacion, uno de ellos con nombres de clientes y usuarios. El unico
    puente permitido hacia la cabecera es TransaccionID, y ademas con guarda
    de fecha.
"""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from src import lectura, sic

# Clases que tocan el saldo sin que haya entrado ni salido mercancia
CLASES_MANUALES = {17: "Entrada", 18: "Salida", 19: "Salida", 23: "Entrada"}
# Las unicas que nacen de un conteo fisico
CLASES_CONTEO = {8: "Entrada", 9: "Salida"}
CLASES_AJUSTE = {**CLASES_MANUALES, **CLASES_CONTEO}

# Un codigo es 002026010004: los seis primeros digitos son la familia
NIVEL_FAMILIA = 6

# Los almacenes con movimiento. El catalogo trae ademas el 204 y el 205, sin
# un solo renglon desde 2024: estan abiertos, no se usan.
ALMACENES = {
    101: "Centro de acopio D Plásticos Edison (sede)",
    102: "Centro de acopio Optimar",
    202: "D Plásticos Edison San Cristóbal",
    203: "Distribuidora Yerisson (detalle)",
}

# El 101 y el 102 son el mismo almacen fisico con dos juegos de libros: el
# 101 en DPE y el 102 en Optimar. La mercancia se mueve entre los dos sin
# salir del edificio, asi que mirar uno sin el otro no da error -da la mitad
# de la historia-. Pedir el 101 y recibir solo el 101 fue como se concluyo
# que la entrada de 615 cajas del 15/07 no tenia origen.
LIGADOS = [{101, 102}]


def expandir_almacenes(almacenes):
    """
    Completa los almacenes que no se pueden mirar por separado.

    Devuelve (lista ordenada, lo que se agrego). Lo segundo es para que quien
    llame pueda decirlo: ampliar la consulta en silencio es tan malo como no
    ampliarla, porque el resultado deja de responder a lo que se pidio.
    """
    if not almacenes:
        return None, []
    pedidos = {int(a) for a in almacenes}
    completos = set(pedidos)
    for grupo in LIGADOS:
        if pedidos & grupo:
            completos |= grupo
    return sorted(completos), sorted(completos - pedidos)

TOL_PAR = 1.0          # cajas o fardos que se toleran en el neto de un cruce
DIAS_PAR = 3           # ventana para considerar dos documentos parte del mismo acto
DIAS_REVERSO = 30      # plazo razonable para reversar algo declarado provisional
DIAS_GUARDA = 2        # holgura entre la fecha del movimiento y la de su transaccion

COLUMNAS = ["pedido", "empresa", "MovimientoID", "Documento", "SucursalID", "fecha",
            "ArticuloID", "producto", "AlmacenID", "ClaseMovimientoID", "clase",
            "Accion", "Cantidad", "Costo", "Observacion", "Estado", "Registros",
            "Cantidades", "familia", "firmada", "valor", "obs", "manual"]

PALABRAS_PROVISIONAL = re.compile(
    r"provisional|provicional|temporal|pendiente|hasta corregir|hasta que|mientras",
    re.IGNORECASE)
CITA_DOCUMENTO = re.compile(r"\b\d{8}\b")


def cargar(desde, hasta, articulos=None, almacenes=None, ambas_bases=True,
           completar_documentos=True):
    """
    Trae los renglones de ajuste con la observacion de su transaccion.

    La union con TinvTransacciones va por TransaccionID y ademas exige que la
    fecha de la transaccion caiga cerca de la del movimiento. Sin esa guarda,
    un documento cuyo numero se repite en otro ano arrastra la observacion
    equivocada, que es exactamente como se fabrican los hallazgos falsos.

    Consulta las dos bases. Optimar registra sus propios ajustes: el 10200658
    de marzo de 2026 entro un fardo por la 102 y solo aparece en dbSICOptimar.
    Consultar unicamente DPE devuelve nueve documentos donde hay diez, y el
    neto sale en +77.95 en vez de +78.95, sin dar ningun error.

    Los almacenes ligados se completan aqui y no en cada programa que llama.
    Si la regla vive en la interfaz, el primero que consulte desde otro sitio
    la olvida, y nada avisa: la consulta devuelve filas, solo que menos.
    """
    almacenes, _ = expandir_almacenes(almacenes)
    bases = [(sic.DPE, "DPE")] + ([(sic.OPT, "OPT")] if ambas_bases else [])
    partes = []
    for base, empresa in bases:
        p = _cargar_base(base, empresa, desde, hasta, articulos, almacenes)
        if p.empty:
            continue
        p["pedido"] = True
        if articulos and completar_documentos:
            # El descuadre de un par se mide sobre el documento entero. Pedir
            # seis referencias de una familia de siete hacia ver el cruce del
            # 14/05 en -329.28 cuando esta en -208.00: las 121.28 de la
            # septima estaban en el documento y no en la consulta.
            movs = sorted(set(p.MovimientoID.astype(str).str.strip()))
            resto = _cargar_base(base, empresa, desde, hasta, None, almacenes,
                                 movimientos=movs)
            if not resto.empty:
                resto["pedido"] = False
                # Solo se normalizan las claves de texto. Pasar
                # ClaseMovimientoID a str lo saca de CLASES_MANUALES, "manual"
                # queda en falso para todo y las cuatro pruebas dejan de
                # encontrar nada, sin dar ningun error.
                clave = ["MovimientoID", "ArticuloID", "AlmacenID", "ClaseMovimientoID"]
                for c in ("MovimientoID", "ArticuloID"):
                    for d in (p, resto):
                        d[c] = d[c].astype(str).str.strip()
                nuevos = resto.merge(p[clave], on=clave, how="left", indicator=True)
                p = pd.concat([p, nuevos[nuevos._merge == "left_only"].drop(
                    columns="_merge")], ignore_index=True)
        partes.append(p)
    partes = [p for p in partes if not p.empty]
    if not partes:
        # Vacio con columnas, no vacio a secas: quien reciba esto va a filtrar
        # por ArticuloID igual que si tuviera filas, y un DataFrame sin columnas
        # revienta con AttributeError en vez de devolver nada.
        return pd.DataFrame(columns=COLUMNAS)
    A = pd.concat(partes, ignore_index=True)
    for c in ("ArticuloID", "MovimientoID", "Documento"):
        A[c] = A[c].astype(str).str.strip()
    A["fecha"] = pd.to_datetime(A.fecha)
    A["familia"] = A.ArticuloID.str[:NIVEL_FAMILIA]
    A["firmada"] = [(c if acc == "Entrada" else -c)
                    for c, acc in zip(A.Cantidad, A.Accion)]
    A["valor"] = A.firmada * A.Costo
    A["obs"] = A.Observacion.fillna("").astype(str).str.strip()
    A["manual"] = A.ClaseMovimientoID.isin(CLASES_MANUALES)
    return A


def _cargar_base(base, empresa, desde, hasta, articulos, almacenes,
                 movimientos=None):
    """Un bloque por base. Se concatenan; no se unen por SQL para no perder de
    vista de cual empresa vino cada renglon."""
    filtro = ""
    if articulos:
        lista = ",".join(f"'{str(a).strip()}'" for a in articulos)
        filtro += f" AND d.ArticuloID IN ({lista})"
    if almacenes:
        filtro += f" AND d.AlmacenID IN ({','.join(str(int(a)) for a in almacenes)})"
    if movimientos:
        lote = ",".join(f"'{m}'" for m in movimientos)
        filtro += f" AND d.MovimientoID IN ({lote})"

    sql = f"""
    SELECT '{empresa}' AS empresa,
           d.MovimientoID, m.Documento, m.SucursalID,
           CONVERT(date, d.MODIFICADO) AS fecha,
           d.ArticuloID, a.Nombre AS producto, d.AlmacenID,
           d.ClaseMovimientoID, cm.Nombre AS clase, cm.Accion,
           d.Cantidad, d.Costo,
           t.Observacion, t.Estado, t.Registros, t.Cantidades
    FROM {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
    JOIN {base}.dbo.TinvMovimientos m WITH (NOLOCK)
         ON m.MovimientoID = d.MovimientoID
    JOIN {base}.dbo.TinvClaseMovimientos cm WITH (NOLOCK)
         ON cm.ClaseMovimientoID = d.ClaseMovimientoID
    LEFT JOIN {base}.dbo.TinvArticulos a WITH (NOLOCK)
         ON a.ArticuloID = d.ArticuloID
    LEFT JOIN {base}.dbo.TinvTransacciones t WITH (NOLOCK)
         ON t.TransaccionID = m.Documento
        AND t.SucursalID = m.SucursalID
        AND ABS(DATEDIFF(day, t.Fecha, d.MODIFICADO)) <= {DIAS_GUARDA}
    WHERE d.ClaseMovimientoID IN ({','.join(str(c) for c in CLASES_AJUSTE)})
      AND d.MODIFICADO >= '{pd.Timestamp(desde):%Y-%m-%d}'
      AND d.MODIFICADO <= '{pd.Timestamp(hasta):%Y-%m-%d} 23:59:59'
      {filtro}
    """
    return sic.consultar(sql, base)


def _por_documento(A):
    """Un renglon por documento, que es la unidad en que alguien decide."""
    return (A.groupby(["Documento", "fecha", "AlmacenID", "familia", "Accion"])
             .agg(movimientos=("MovimientoID", "nunique"),
                  articulos=("ArticuloID", "nunique"),
                  cantidad=("firmada", "sum"),
                  valor=("valor", "sum"),
                  obs=("obs", "first"),
                  manual=("manual", "first"))
             .reset_index())


def pares_desbalanceados(A, umbral=TOL_PAR):
    """
    Cruces que no cierran en cero.

    Se agrupa por dia, almacen y familia porque asi se comporto el fenomeno
    real: dos documentos del mismo dia, uno de entrada y otro de salida, sin
    un solo articulo en comun pero todos dentro de la misma familia. Buscar
    articulos compartidos no los habria emparejado nunca.
    """
    if A.empty:
        return pd.DataFrame()
    D = _por_documento(A[A.manual])
    filas = []
    for (f, alm, fam), g in D.groupby(["fecha", "AlmacenID", "familia"]):
        ent, sal = g[g.Accion == "Entrada"], g[g.Accion == "Salida"]
        if ent.empty or sal.empty:
            continue
        neto = g.cantidad.sum()
        if abs(neto) <= umbral:
            continue
        filas.append({
            "fecha": f, "almacen": alm, "familia": fam,
            "docs_entrada": " ".join(sorted(ent.Documento)),
            "docs_salida": " ".join(sorted(sal.Documento)),
            "entradas": ent.cantidad.sum(), "salidas": sal.cantidad.sum(),
            "neto": neto, "valor_neto": g.valor.sum(),
            "obs_entrada": ent.obs.iloc[0][:160],
            "obs_salida": sal.obs.iloc[0][:160],
        })
    return pd.DataFrame(filas).sort_values("neto") if filas else pd.DataFrame()


def pares_que_se_anulan(A, dias=DIAS_PAR):
    """
    Dos documentos que se cancelan renglon por renglon.

    Se compara el conjunto de pares (articulo, cantidad): si coinciden
    exactamente y van en sentido contrario, el efecto neto es cero. No es un
    error contable, pero deja constancia de un intento de correccion que no
    llego a ninguna parte.
    """
    if A.empty:
        return pd.DataFrame()
    M = A[A.manual]
    huella = {}
    for (doc, f, alm, acc), g in M.groupby(["Documento", "fecha", "AlmacenID", "Accion"]):
        clave = tuple(sorted((r.ArticuloID, round(abs(r.Cantidad), 3))
                             for r in g.itertuples()))
        huella[(doc, f, alm, acc)] = (clave, g.valor.abs().sum(), g.obs.iloc[0])
    filas, vistos = [], set()
    for (d1, f1, a1, ac1), (k1, v1, o1) in huella.items():
        if ac1 != "Entrada":
            continue
        for (d2, f2, a2, ac2), (k2, _, o2) in huella.items():
            if ac2 != "Salida" or a1 != a2 or k1 != k2:
                continue
            if abs((f2 - f1).days) > dias or (d1, d2) in vistos:
                continue
            vistos.add((d1, d2))
            filas.append({
                "doc_entrada": d1, "doc_salida": d2, "fecha": min(f1, f2),
                "almacen": a1, "articulos": len(k1),
                "cantidad": sum(c for _, c in k1), "valor": v1,
                "obs_entrada": o1[:160], "obs_salida": o2[:160],
            })
    return pd.DataFrame(filas).sort_values("valor", ascending=False) if filas else pd.DataFrame()


def reverso_pendiente(A, dias=DIAS_REVERSO):
    """
    Ajustes declarados provisionales que nadie reverso.

    Se evalua por renglon y no por documento. El 10102706 metio 18 fardos de
    PULL XL y 20 de PULL L como provisionales; el 10102708 corrigio los 18 y
    dejo los 20. A nivel de documento el caso se veria atendido.
    """
    if A.empty:
        return pd.DataFrame()
    M = A[A.manual].copy()
    M["provisional"] = M.obs.str.contains(PALABRAS_PROVISIONAL, na=False)
    prov = M[M.provisional & (M.firmada != 0)]
    if prov.empty:
        return pd.DataFrame()
    hoy = A.fecha.max()
    filas = []
    for r in prov.itertuples():
        rev = M[(M.ArticuloID == r.ArticuloID) & (M.AlmacenID == r.AlmacenID)
                & (M.fecha >= r.fecha) & (M.fecha <= r.fecha + pd.Timedelta(days=dias))
                & (M.Documento != r.Documento)
                & (abs(M.firmada + r.firmada) < 0.01)]
        if len(rev):
            continue
        filas.append({
            "documento": r.Documento, "fecha": r.fecha, "almacen": r.AlmacenID,
            "articulo": r.ArticuloID, "producto": r.producto,
            "cantidad": r.firmada, "valor": r.valor,
            "dias_sin_reversar": int((hoy - r.fecha).days),
            "obs": r.obs[:160],
        })
    return pd.DataFrame(filas).sort_values("valor", key=abs, ascending=False) if filas else pd.DataFrame()


def sin_origen(A):
    """
    Ajustes que no nacen de un conteo ni citan el documento que los motiva.

    Es la prueba mas blanda de las cuatro y la mas reveladora: mide si el
    almacen puede explicar por que movio el saldo. Un ajuste sin origen no
    esta mal por si mismo; un almacen donde la mayoria no tiene origen si.

    Delega el criterio en lectura.tiene_origen porque el corpus corrigio la
    version inicial de esta prueba: buscar solo documentos de ocho digitos
    declaraba huerfanos a los ajustes que citan un conteo del WMS
    -CIC-20260825-1458-, que es la forma normal de referenciar el origen.
    """
    if A.empty:
        return pd.DataFrame()
    D = _por_documento(A[A.manual])
    D["tiene_origen"] = [lectura.tiene_origen(lectura.extraer(o)) for o in D.obs]
    D["sin_observacion"] = D.obs.str.len() == 0
    return D[~D.tiene_origen].sort_values("valor", key=abs, ascending=False)


def evidencia_ajustes(A):
    """Reune las cuatro pruebas. No concluye: eso le toca al motor de causas."""
    pares = pares_desbalanceados(A)
    anulan = pares_que_se_anulan(A)
    pendientes = reverso_pendiente(A)
    huerfanos = sin_origen(A)
    D = _por_documento(A[A.manual]) if not A.empty else pd.DataFrame()
    conteo = A[~A.manual] if not A.empty else pd.DataFrame()
    senales = {
        "documentos_manuales": 0 if D.empty else D.Documento.nunique(),
        "documentos_de_conteo": 0 if len(conteo) == 0 else conteo.Documento.nunique(),
        "pares_desbalanceados": len(pares),
        "descuadre_de_pares": 0.0 if pares.empty else float(pares.neto.sum()),
        "pares_que_se_anulan": len(anulan),
        "reversos_pendientes": len(pendientes),
        "documentos_sin_origen": 0 if huerfanos.empty else huerfanos.Documento.nunique(),
    }
    if not D.empty:
        senales["proporcion_sin_origen"] = round(
            huerfanos.Documento.nunique() / D.Documento.nunique(), 3)
    return {"pruebas": {"pares_desbalanceados": pares, "pares_que_se_anulan": anulan,
                        "reverso_pendiente": pendientes, "sin_origen": huerfanos},
            "senales": senales}


def imprimir(res, detalle=True):
    """Salida legible para revisar en consola antes de que entre a un reporte."""
    s = res["senales"]
    print("=" * 78)
    print("  AJUSTES AL SALDO TEORICO")
    print("=" * 78)
    print(f"  documentos manuales      {s['documentos_manuales']:>5}")
    print(f"  documentos de conteo     {s['documentos_de_conteo']:>5}")
    print(f"  sin origen documentado   {s['documentos_sin_origen']:>5}"
          f"   ({s.get('proporcion_sin_origen', 0) * 100:.0f}%)")
    print(f"  pares desbalanceados     {s['pares_desbalanceados']:>5}"
          f"   neto {s['descuadre_de_pares']:+.2f}")
    print(f"  pares que se anulan      {s['pares_que_se_anulan']:>5}")
    print(f"  reversos pendientes      {s['reversos_pendientes']:>5}")
    if not detalle:
        return
    for nombre, t in res["pruebas"].items():
        if t is None or t.empty:
            continue
        print(f"\n  -- {nombre} ({len(t)})")
        print("     " + t.to_string(index=False).replace("\n", "\n     ")[:2400])
