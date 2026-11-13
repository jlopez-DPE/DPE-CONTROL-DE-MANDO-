# -*- coding: utf-8 -*-
"""
causas.py - Motor de causa probable.

Separa lo que el prompt original exigia separar:

    HECHO      lo respalda un dato, sin interpretacion
    INDICIO    apunta a una explicacion, pero admite otras
    HIPOTESIS  causa candidata que todavia hay que verificar

Cada causa DECLARA que evidencia exige. La confianza no se asigna a ojo:
sale de cuanta de esa evidencia esta efectivamente presente. Asi el motor
no puede convertir una sospecha en conclusion — le faltarian las casillas.

"Diferencia no explicada" es una salida valida y es la de por defecto.
Un motor que siempre encuentra explicacion esta inventando.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
import config
from src import quality

HECHO, INDICIO = "HECHO", "INDICIO"

# Causas que hoy se pueden sostener solo con el WMS.
# Las demas del catalogo necesitan el kardex de SIC (Fase 3).
ALCANZABLES_HOY = [
    "Error de conteo",
    "Error de recepcion",
    "Error de conversion de empaque",
    "Perdida fisica",
    "Problema del sistema",
    "Diferencia no explicada",
]


# ------------------------------------------------------------------
# Empaque: el nombre del producto trae el formato ("10X100", "40X25")
# ------------------------------------------------------------------
def factores_empaque(nombre):
    """Devuelve los factores de empaque que aparecen en el nombre."""
    if not isinstance(nombre, str):
        return []
    fac = set()
    for a, b in re.findall(r"(\d+)\s*[Xx]\s*(\d+)", nombre):
        for v in (int(a), int(b)):
            if 2 <= v <= 1000:
                fac.add(v)
        prod = int(a) * int(b)
        if 2 <= prod <= 10_000:
            fac.add(prod)
    return sorted(fac)


def _prueba_empaque(difs, factores, tol=0.02):
    """
    ¿Las diferencias caen sobre multiplos de algun factor de empaque?

    Si al contar en cajas y registrar en unidades (o al reves) se cuela un
    error de conversion, las diferencias no son numeros cualquiera: son
    multiplos del tamano del empaque.
    """
    d = np.abs(np.asarray([x for x in difs if abs(x) > 0.001], dtype=float))
    if len(d) < 3 or not factores:
        return None
    mejor = None
    for f in factores:
        if f < 2:
            continue
        resto = np.minimum(d % f, f - (d % f))       # distancia al multiplo mas cercano
        encaja = (resto <= max(tol * f, 0.01)) & (d >= f * 0.9)
        pct = float(encaja.mean())
        if pct >= 0.5 and (mejor is None or pct > mejor[1]):
            mejor = (f, pct, int(encaja.sum()), len(d))
    return mejor


# ------------------------------------------------------------------
# Recoleccion de evidencia
# ------------------------------------------------------------------
def evidencia(articulo, DL, perfil_fila=None):
    """Reune todo lo comprobable sobre un producto. No concluye nada."""
    art = str(articulo)
    g = DL[(DL.ArticuloID.astype(str) == art) & DL.apto_cantidad].copy()
    if g.empty:
        return {"ArticuloID": art, "evidencia": [], "n": 0}

    g["falla"] = ~quality.es_exacta(g)
    fallas = g[g.falla]
    ev = []

    def add(tipo, texto, dato=None):
        ev.append({"tipo": tipo, "texto": texto, "dato": dato})

    nombre = g.Descripcion.dropna().iloc[0] if g.Descripcion.notna().any() else art
    add(HECHO, f"Se contó {len(g)} veces; {len(fallas)} con diferencia "
               f"({len(fallas)/len(g)*100:.0f}%)", len(g))

    # --- direccion ---
    pos, neg = int((fallas.Diferencia > 0).sum()), int((fallas.Diferencia < 0).sum())
    if pos + neg:
        if neg >= (pos + neg) * 0.8:
            add(HECHO, f"Falta físico en {neg} de {pos+neg} diferencias: "
                       f"la dirección es consistente", neg)
        elif pos >= (pos + neg) * 0.8:
            add(HECHO, f"Sobra físico en {pos} de {pos+neg} diferencias: "
                       f"la dirección es consistente", pos)
        else:
            add(HECHO, f"La dirección alterna: {pos} sobrantes y {neg} faltantes", None)

    # --- verificacion por recuento ---
    if perfil_fila is not None and perfil_fila.get("n_verificaciones", 0):
        tc = perfil_fila["tasa_confirmacion"]
        nv = int(perfil_fila["n_verificaciones"])
        if tc <= 0.3:
            add(HECHO, f"Al recontarlo la diferencia casi nunca se reproduce "
                       f"({tc*100:.0f}% en {nv} verificaciones)", tc)
        elif tc >= 0.55:
            add(HECHO, f"Al recontarlo la diferencia se reproduce "
                       f"({tc*100:.0f}% en {nv} verificaciones)", tc)
        else:
            add(INDICIO, f"El recuento confirma la diferencia a medias "
                         f"({tc*100:.0f}% en {nv} verificaciones)", tc)
        vol = perfil_fila.get("volatilidad")
        if vol is not None and vol == vol and vol >= 0.5:
            add(HECHO, f"Entre recuentos del mismo conteo el físico varía un "
                       f"{vol*100:.0f}%", vol)

    # --- donde falla ---
    por_tipo = fallas.groupby("TipoOrigen").size().to_dict()
    tot_tipo = g.groupby("TipoOrigen").size().to_dict()
    for t, n in sorted(por_tipo.items(), key=lambda x: -x[1]):
        if tot_tipo.get(t, 0) >= 3 and n == tot_tipo[t]:
            add(INDICIO, f"Falla en el 100% de sus conteos de tipo «{t}» "
                         f"({n} de {n})", n)
    solo = [t for t in por_tipo if por_tipo[t] == len(fallas)]
    if len(por_tipo) == 1 and len(fallas) >= 3:
        add(HECHO, f"Todas sus diferencias aparecen en conteos de tipo "
                   f"«{solo[0]}»", solo[0])

    # --- recepcion no exportada al ERP ---
    rec = g[g.TipoOrigen == "Recepcion"]
    if len(rec):
        sin_exp = rec[~rec.exportado_erp.fillna(False)]
        if len(sin_exp):
            add(HECHO, f"{len(sin_exp)} de sus {len(rec)} recepciones nunca se "
                       f"exportaron al ERP", len(sin_exp))

    # --- almacenes ---
    alm = fallas.AlmacenID.dropna().unique()
    if len(alm) == 1 and len(fallas) >= 3:
        add(INDICIO, f"Sus diferencias se concentran en un solo almacén "
                     f"({int(alm[0])})", int(alm[0]))
    elif len(alm) >= 2:
        add(INDICIO, f"Falla en {len(alm)} almacenes distintos: no es un problema "
                     f"local", len(alm))

    # --- empaque ---
    fac = factores_empaque(nombre)
    emp = _prueba_empaque(fallas.Diferencia.tolist(), fac)
    if emp:
        f, pct, k, n = emp
        add(HECHO, f"{k} de {n} diferencias son múltiplos de {f}, que es un "
                   f"formato de empaque del producto ({pct*100:.0f}%)", f)

    # --- stock negativo ---
    neg_stock = int((g.Stock_Snapshot < 0).sum())
    if neg_stock:
        add(HECHO, f"En {neg_stock} conteos el sistema mostraba existencia "
                   f"NEGATIVA: imposibilidad física", neg_stock)

    # Senales numericas: evaluar() razona sobre estas, no sobre el texto.
    rec_total = len(rec)
    rec_sin_exp = int((~rec.exportado_erp.fillna(False)).sum()) if rec_total else 0
    senales = {
        "n_conteos": len(g),
        "n_fallas": len(fallas),
        "tasa_confirmacion": (perfil_fila.get("tasa_confirmacion")
                              if perfil_fila is not None else None),
        "n_verificaciones": (int(perfil_fila.get("n_verificaciones") or 0)
                             if perfil_fila is not None else 0),
        "volatilidad": (perfil_fila.get("volatilidad")
                        if perfil_fila is not None else None),
        "pct_faltante": (neg / (pos + neg)) if (pos + neg) else None,
        "rec_total": rec_total,
        "rec_sin_exportar": rec_sin_exp,
        "pct_rec_sin_exportar": (rec_sin_exp / rec_total) if rec_total else 0.0,
        "stock_negativo": neg_stock,
        "empaque": emp,
        "n_almacenes": int(len(alm)),
    }
    return {"ArticuloID": art, "Producto": nombre, "n": len(g),
            "n_fallas": len(fallas), "evidencia": ev,
            "factores_empaque": fac, "senales": senales}


# ------------------------------------------------------------------
# De la evidencia a la causa
# ------------------------------------------------------------------
def evaluar(paquete, perfil_fila=None):
    """
    Puntua cada causa contra las senales numericas.

    Dos reglas que separan esto de una lista de coincidencias:

      1. La confianza sale de la FUERZA de la evidencia, no de cuantos
         datos la acompanan. Que 2 de 33 recepciones no se exportaran es
         un indicio debil aunque venga rodeado de otros hechos.

      2. Hay evidencia EN CONTRA. Si el recuento dice que la diferencia no
         se reproduce, eso no solo apoya "error de conteo": debilita
         activamente cualquier causa que asuma que la diferencia es real.
    """
    sn = paquete.get("senales", {})
    hip = []
    tc = sn.get("tasa_confirmacion")
    nv = sn.get("n_verificaciones") or 0
    vol = sn.get("volatilidad")
    verificado = nv >= 3 and tc is not None
    dif_dudosa = verificado and tc <= 0.35
    dif_solida = verificado and tc >= 0.55

    def prop(causa, confianza, razonamiento, contra=""):
        hip.append({"causa": causa, "confianza": confianza,
                    "razonamiento": razonamiento, "contra": contra})

    # --- Error de conteo ---
    if verificado and tc <= 0.30:
        prop("Error de conteo", "Alto",
             "El recuento reproduce la diferencia solo el {:.0f}% de las veces "
             "en {} verificaciones. Es la evidencia mas directa disponible: la "
             "diferencia no sobrevive a una segunda medicion.".format(tc * 100, nv))
    elif verificado and tc <= 0.45:
        prop("Error de conteo", "Medio",
             "El recuento la reproduce el {:.0f}% de las veces ({} "
             "verificaciones): falla mas veces de las que se confirma."
             .format(tc * 100, nv))
    elif vol is not None and vol == vol and vol >= 0.8:
        prop("Error de conteo", "Medio",
             "El fisico varia un {:.0f}% entre recuentos del mismo conteo, "
             "aunque la tasa de confirmacion no es concluyente.".format(vol * 100))

    # --- Error de conversion de empaque ---
    emp = sn.get("empaque")
    if emp:
        f, pct, k, n = emp
        conf = "Alto" if (k >= 5 and pct >= 0.7) else "Medio"
        prop("Error de conversion de empaque", conf,
             "{} de {} diferencias son multiplos de {}, un formato de empaque "
             "del producto. Es la firma de contar en una unidad y registrar en "
             "otra.".format(k, n, f))

    # --- Error de recepcion ---
    sin_exp = sn.get("rec_sin_exportar", 0)
    pct_exp = sn.get("pct_rec_sin_exportar", 0)
    if sin_exp:
        if sin_exp >= 3 and pct_exp >= 0.30:
            conf = "Alto"
        elif pct_exp >= 0.15:
            conf = "Medio"
        else:
            conf = "Bajo"
        contra = ""
        if dif_dudosa and conf != "Bajo":
            conf = {"Alto": "Medio", "Medio": "Bajo"}[conf]
            contra = ("El recuento sugiere que la diferencia podria no ser real, "
                      "lo que debilita esta causa.")
        prop("Error de recepcion", conf,
             "{} de {} recepciones nunca se exportaron al ERP ({:.0f}%): "
             "mercancia verificada fisicamente que el sistema no registro."
             .format(sin_exp, sn.get("rec_total", 0), pct_exp * 100), contra)

    # --- Problema del sistema ---
    if sn.get("stock_negativo"):
        prop("Problema del sistema", "Alto",
             "En {} conteos el ERP mostraba existencia NEGATIVA. Ninguna "
             "operacion fisica puede producir eso: el saldo esta corrupto."
             .format(sn["stock_negativo"]),
             "Explica un error del ERP, no necesariamente ESTA diferencia. "
             "Son dos hallazgos distintos y hay que tratarlos por separado.")

    # --- Perdida fisica ---
    pf = sn.get("pct_faltante")
    if dif_solida and pf is not None and pf >= 0.75:
        prop("Perdida fisica", "Medio",
             "Falta fisico en el {:.0f}% de las diferencias y el recuento las "
             "confirma ({:.0f}%). La diferencia es real y direccional."
             .format(pf * 100, tc * 100),
             "Sin el kardex no se puede distinguir perdida de error de despacho "
             "o de traslado sin registrar.")
    elif dif_dudosa and pf is not None and pf >= 0.75:
        prop("Perdida fisica", "Bajo",
             "Falta fisico de forma consistente ({:.0f}%), pero el recuento casi "
             "nunca lo confirma.".format(pf * 100),
             "DESCARTADA en la practica: la direccion es consistente pero la "
             "magnitud no se reproduce.")

    if not hip:
        prop("Diferencia no explicada", "-",
             "La evidencia disponible no sostiene ninguna causa alcanzable con "
             "los datos del WMS. No se puede determinar con la informacion "
             "actual.")

    orden = {"Alto": 0, "Medio": 1, "Bajo": 2, "-": 3}
    hip.sort(key=lambda h: orden[h["confianza"]])
    return hip


ACCION_POR_CAUSA = {
    "Snapshot poco fiable": "D - Revisar proceso",
    "Error de traslado": "D - Revisar proceso",
    "Ajuste incorrecto": "E - Escalar",
    "Anulacion incorrecta": "C - Revisar documento",
    "Error de conteo": "D - Revisar proceso",
    "Error de conversion de empaque": "D - Revisar proceso",
    "Error de recepcion": "C - Revisar documento",
    "Problema del sistema": "E - Escalar",
    "Perdida fisica": "B - No ajustar todavia",
    "Diferencia no explicada": "F - Diferencia no explicada",
}


def analizar(articulos, DL, perfil):
    """Corre el analisis sobre una lista de codigos. Devuelve tabla + detalle."""
    perfil_idx = perfil.set_index(perfil.ArticuloID.astype(str))
    filas, detalle = [], {}
    for art in [str(a).strip() for a in articulos]:
        pf = perfil_idx.loc[art] if art in perfil_idx.index else None
        if isinstance(pf, pd.DataFrame):
            pf = pf.iloc[0]
        paq = evidencia(art, DL, pf)
        if not paq["evidencia"]:
            filas.append({"ArticuloID": art, "Producto": "(sin conteos utilizables)",
                          "Causa probable": "No evaluable", "Confianza": "—",
                          "Accion": "Contarlo primero", "Hechos": 0, "Indicios": 0})
            continue
        hip = evaluar(paq, pf)
        top = hip[0]
        detalle[art] = {"paquete": paq, "hipotesis": hip}
        filas.append({
            "ArticuloID": art,
            "Producto": paq["Producto"],
            "Conteos": paq["n"],
            "Con diferencia": paq["n_fallas"],
            "Causa probable": top["causa"],
            "Confianza": top["confianza"],
            "Accion": ACCION_POR_CAUSA.get(top["causa"], "F - Diferencia no explicada"),
            "Hechos": sum(1 for e in paq["evidencia"] if e["tipo"] == HECHO),
            "Indicios": sum(1 for e in paq["evidencia"] if e["tipo"] == INDICIO),
            "Otras hipotesis": " · ".join(h["causa"] for h in hip[1:3]),
        })
    return pd.DataFrame(filas), detalle


def imprimir(art, detalle):
    """Expediente de un producto, en texto, para leerlo en consola."""
    if art not in detalle:
        return f"{art}: sin evidencia utilizable."
    d = detalle[art]
    p, hip = d["paquete"], d["hipotesis"]
    out = [f"{'='*70}", f"  {p['Producto']}", f"  {art}   ·   {p['n']} conteos, "
           f"{p['n_fallas']} con diferencia", "=" * 70, "", "HECHOS COMPROBADOS"]
    for e in p["evidencia"]:
        if e["tipo"] == HECHO:
            out.append(f"  · {e['texto']}")
    ind = [e for e in p["evidencia"] if e["tipo"] == INDICIO]
    if ind:
        out += ["", "INDICIOS"]
        out += [f"  · {e['texto']}" for e in ind]
    out += ["", "HIPOTESIS (ordenadas por respaldo)"]
    for h in hip:
        out.append(f"  [{h['confianza']:^6}] {h['causa']}")
        out.append(f"           {h['razonamiento']}")
        if h.get("contra"):
            out.append(f"           EN CONTRA: {h['contra']}")
    out += ["", f"ACCION RECOMENDADA: "
                f"{ACCION_POR_CAUSA.get(hip[0]['causa'], 'F - Diferencia no explicada')}"]
    return "\n".join(out)
