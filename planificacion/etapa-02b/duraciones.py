# -*- coding: utf-8 -*-
"""
duraciones.py - Cuánto dura una recepción, según la instantánea del WMS.

    python planificacion/etapa-02b/duraciones.py [carpeta de la extracción]

Lee la extracción más reciente de data/stg/wms/ (la que deja extraer_wms.py):
  - WMS_Logistica_Historial: hora de llegada y de salida que tecleó Logística,
    proveedor y totales, una fila por cada guardado;
  - WMS_Conteos_Header: la REC (almacén, proveedor por ReferenciaOrigen);
  - WMS_Conteos_Detalle: líneas y unidades de cada REC.

Escribe planificacion/etapa-02b/duraciones.md y turnos/parametros/duraciones.json,
el archivo que leerá el estimador del servicio de turnos.

Las horas de Logística se teclean a mano y no son la atención del turno: son un
dato de arranque hasta que haya turnos completos (llegada, atención y salida).
"""
import gzip
import json
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
SALIDA_JSON = RAIZ / "turnos" / "parametros" / "duraciones.json"
TOPE_MIN = 8 * 60          # más de 8 h es un dato imposible
MUESTRA_MINIMA = 5
TRAMOS = [(1, 1, "1 línea"), (2, 3, "2–3"), (4, 6, "4–6"), (7, 10, "7–10"), (11, 10 ** 6, "11 o más")]
TRAMOS_UNIDADES = [(0, 50, "≤50"), (51, 150, "51–150"), (151, 400, "151–400"), (401, 1000, "401–1000"), (1001, 10 ** 9, ">1000")]


def hoja(carpeta, nombre):
    with gzip.open(carpeta / (nombre + ".jsonl.gz"), "rt", encoding="utf-8") as f:
        return pd.DataFrame([json.loads(l)["valores"] for l in f])


def minutos(hora):
    """'8:15', '08:15', '8:15:00', '4:30 PM' -> minutos desde medianoche; None si no se entiende."""
    s = str(hora or "").strip().upper()
    if not s:
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})(?::\d{2})?\s*(AM|PM|A\.M\.|P\.M\.)?$", s)
    if not m:
        # La instantánea a veces trae la hora como fecha completa: '1899-12-30 08:15:00'
        m2 = re.search(r"(\d{1,2}):(\d{2})(?::\d{2})?$", s)
        if not m2:
            return None
        h, mi, ap = int(m2.group(1)), int(m2.group(2)), None
    else:
        h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
    if ap and ap.startswith("P") and h < 12:
        h += 12
    if ap and ap.startswith("A") and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    return h * 60 + mi


def proveedor_de(referencia):
    """'REC - PLASTIFAR SA - 29/09' -> 'PLASTIFAR SA' (el cierre la parte igual, cargar.py)."""
    partes = str(referencia or "").split(" - ")
    return partes[1].strip() if len(partes) >= 3 else str(referencia or "").strip()


def tramo(n):
    for a, b, et in TRAMOS:
        if a <= n <= b:
            return et
    return TRAMOS[-1][2]


def loo_mediana(df, clave, minimo):
    """Predicción dejando uno afuera: mediana del grupo sin la fila; si el grupo queda corto, la general."""
    general = df["minutos"].median()
    pred = []
    grupos = {k: g["minutos"].tolist() for k, g in df.groupby(clave)}
    for k, v in zip(df[clave], df["minutos"]):
        resto = list(grupos[k])
        resto.remove(v)
        pred.append(pd.Series(resto).median() if len(resto) >= minimo - 1 else general)
    return pd.Series(pred, index=df.index)


def recta(df):
    """Mínimos cuadrados: minutos = a + b × líneas, con R²."""
    x, y = df["lineas"].astype(float), df["minutos"].astype(float)
    b = ((x - x.mean()) * (y - y.mean())).sum() / max(((x - x.mean()) ** 2).sum(), 1e-9)
    a = y.mean() - b * x.mean()
    pred = a + b * x
    r2 = 1 - ((y - pred) ** 2).sum() / max(((y - y.mean()) ** 2).sum(), 1e-9)
    return a, b, r2, pred


def eta2(df, clave):
    """Parte de la varianza que explican las medias por grupo."""
    y = df["minutos"].astype(float)
    medias = df.groupby(clave)["minutos"].transform("mean")
    return 1 - ((y - medias) ** 2).sum() / max(((y - y.mean()) ** 2).sum(), 1e-9)


def main(carpeta=None):
    if carpeta is None:
        candidatas = sorted(p for p in (RAIZ / "data" / "stg" / "wms").iterdir() if p.is_dir())
        carpeta = candidatas[-1]
    carpeta = Path(carpeta)
    hist = hoja(carpeta, "WMS_Logistica_Historial")
    head = hoja(carpeta, "WMS_Conteos_Header")
    det = hoja(carpeta, "WMS_Conteos_Detalle")

    # Líneas y unidades por REC.
    det["esperada"] = pd.to_numeric(det["Cantidad_Esperada"], errors="coerce").fillna(0)
    det["recibida"] = pd.to_numeric(det["Cantidad_Recibida_Logistica"], errors="coerce")
    det["convertido"] = pd.to_numeric(det["Total_Convertido"], errors="coerce").fillna(0)
    tam = det.groupby("ConteoID").agg(lineas=("ArticuloID", "count"), unidades_esperadas=("esperada", "sum"),
                                      unidades_recibidas=("recibida", "sum"), unidades_contadas=("convertido", "sum"))
    tam["unidades"] = tam["unidades_recibidas"].where(tam["unidades_recibidas"] > 0, tam["unidades_esperadas"])
    tam["unidades"] = tam["unidades"].where(tam["unidades"] > 0, tam["unidades_contadas"])

    rec = head[head["TipoOrigen"] == "Recepcion"].set_index("ConteoID")
    hist = hist.rename(columns=lambda c: c.strip())
    col_alm = [c for c in hist.columns if c.startswith("Almac")][0]
    hist["registro"] = pd.to_datetime(hist["Fecha Registro"], errors="coerce")
    hist = hist.sort_values("registro")
    # El último guardado de cada REC que tenga las dos horas; si ninguno las tiene, el último.
    con_horas = hist[(hist["Hora Llegada"].astype(str).str.strip() != "") & (hist["Hora Salida"].astype(str).str.strip() != "")]
    ultimo = pd.concat([hist[~hist["Conteo ID"].isin(con_horas["Conteo ID"])], con_horas]).groupby("Conteo ID").tail(1).copy()
    total_guardados, recs_hist = len(hist), ultimo["Conteo ID"].nunique()

    ultimo["llegada_min"] = ultimo["Hora Llegada"].map(minutos)
    ultimo["salida_min"] = ultimo["Hora Salida"].map(minutos)
    ultimo["almacen"] = ultimo[col_alm].astype(str).str.strip()
    ultimo["proveedor"] = ultimo["Proveedor"].astype(str).str.strip()
    ultimo.loc[ultimo["proveedor"] == "", "proveedor"] = ultimo["Conteo ID"].map(lambda c: proveedor_de(rec["ReferenciaOrigen"].get(c, "")))
    ultimo = ultimo.join(tam, on="Conteo ID")
    ultimo["lineas"] = ultimo["lineas"].fillna(0).astype(int)
    ultimo["fecha"] = ultimo["registro"].dt.date

    # Limpieza, con la cuenta de cada descarte.
    descartes = {}
    vacias = ultimo["llegada_min"].isna() | ultimo["salida_min"].isna()
    descartes["horas vacías o ilegibles"] = int(vacias.sum())
    base = ultimo[~vacias].copy()
    base["minutos"] = base["salida_min"] - base["llegada_min"]
    antes = base["minutos"] <= 0
    descartes["salida antes o igual que la llegada"] = int(antes.sum())
    base = base[~antes]
    largas = base["minutos"] > TOPE_MIN
    descartes["más de 8 horas"] = int(largas.sum())
    base = base[~largas]
    sin_lineas = base["lineas"] <= 0
    descartes["REC sin líneas en la instantánea"] = int(sin_lineas.sum())
    base = base[~sin_lineas].copy()
    base["tramo"] = base["lineas"].map(tramo)
    n = len(base)

    general = {"n": n, "mediana": _r(base["minutos"].median()), "P25": _r(base["minutos"].quantile(0.25)),
               "P75": _r(base["minutos"].quantile(0.75)), "P90": _r(base["minutos"].quantile(0.9)), "promedio": _r(base["minutos"].mean())}
    por_alm = base.groupby("almacen")["minutos"].agg(n="count", mediana="median", P75=lambda s: s.quantile(0.75), promedio="mean").round(1).reset_index()
    por_prov = base.groupby("proveedor").agg(n=("minutos", "count"), mediana=("minutos", "median"), P75=("minutos", lambda s: s.quantile(0.75)),
                                             lineas_mediana=("lineas", "median")).round(1).reset_index().sort_values(["n", "proveedor"], ascending=[False, True])
    por_prov["muestra"] = por_prov["n"].map(lambda k: "ok" if k >= MUESTRA_MINIMA else "insuficiente")
    orden_tramos = [t[2] for t in TRAMOS]
    por_tramo = base.groupby("tramo")["minutos"].agg(n="count", mediana="median", P75=lambda s: s.quantile(0.75)).round(1).reindex(orden_tramos).dropna(subset=["n"]).reset_index()
    base["tramo_unidades"] = pd.cut(base["unidades"].fillna(0), [-1] + [t[1] for t in TRAMOS_UNIDADES], labels=[t[2] for t in TRAMOS_UNIDADES])
    por_unid = base.groupby("tramo_unidades", observed=True)["minutos"].agg(n="count", mediana="median", P75=lambda s: s.quantile(0.75)).round(1).reset_index()

    a, b, r2, _ = recta(base)
    corr_unid = base["minutos"].corr(base["unidades"].fillna(0)) if base["unidades"].notna().any() else float("nan")
    comparacion = {
        "proveedor (η²)": eta2(base, "proveedor"), "tramo de líneas (η²)": eta2(base, "tramo"),
        "recta por líneas (R²)": r2, "almacén (η²)": eta2(base, "almacen"),
    }
    # Error fuera de muestra (dejar uno afuera) de cada modelo simple.
    y = base["minutos"]
    mae = {
        "mediana general": (y - y.median()).abs().mean(),
        "mediana por proveedor (≥5, si no general)": (y - loo_mediana(base, "proveedor", MUESTRA_MINIMA)).abs().mean(),
        "mediana por tramo de líneas": (y - loo_mediana(base, "tramo", 2)).abs().mean(),
        "recta minutos = a + b × líneas": (y - (a + b * base["lineas"])).abs().mean(),
    }
    mejor = min(mae, key=mae.get)
    # Regla de decisión: el modelo compuesto si gana por más de 5 min; si no, la mediana general.
    recomendado = mejor if mae[mejor] < mae["mediana general"] - 5 else "mediana general"

    parametros = {
        "generado": date.today().isoformat(), "fuente": "WMS_Logistica_Historial de la instantánea " + carpeta.name,
        "calidad": "arranque: horas tecleadas a mano por Logística, no son la atención del turno",
        "n": n, "modelo_recomendado": recomendado, "minutos_general": general,
        "por_tramo_lineas": [{"tramo": r["tramo"], "n": int(r["n"]), "mediana": _r(r["mediana"]), "P75": _r(r["P75"])} for _, r in por_tramo.iterrows()],
        "tramos": [{"desde": t[0], "hasta": (None if t[1] >= 10 ** 6 else t[1]), "etiqueta": t[2]} for t in TRAMOS],
        # La escalera por unidades es la que usa el estimador cuando conoce el tamaño (plan, sección 2).
        "por_tramo_unidades": [{"tramo": str(r["tramo_unidades"]), "n": int(r["n"]), "mediana": _r(r["mediana"]), "P75": _r(r["P75"])} for _, r in por_unid.iterrows()],
        "tramos_unidades": [{"desde": t[0], "hasta": (None if t[1] >= 10 ** 9 else t[1]), "etiqueta": t[2]} for t in TRAMOS_UNIDADES],
        "recta": {"a": _r(a), "b": _r(b), "r2": round(float(r2), 3)},
        "por_proveedor": {r["proveedor"]: {"n": int(r["n"]), "mediana": _r(r["mediana"]), "P75": _r(r["P75"])}
                          for _, r in por_prov.iterrows() if r["n"] >= MUESTRA_MINIMA},
        "por_almacen": {r["almacen"]: {"n": int(r["n"]), "mediana": _r(r["mediana"]), "P75": _r(r["P75"])} for _, r in por_alm.iterrows()},
    }
    SALIDA_JSON.parent.mkdir(parents=True, exist_ok=True)
    SALIDA_JSON.write_text(json.dumps(parametros, ensure_ascii=False, indent=1), encoding="utf-8")

    md = f"""# Etapa 2 · Corte 1.1 · Cuánto dura una recepción

Calculado el {date.today():%d/%m/%Y} con la extracción `{carpeta.name}` de la instantánea del WMS. Se repite con `python planificacion/etapa-02b/duraciones.py`; deja los parámetros en `turnos/parametros/duraciones.json`.

**Dato de arranque.** Las horas salen de `WMS_Logistica_Historial`, donde Logística **teclea a mano** la hora de llegada y de salida del camión, a veces al final del día. No son la atención del turno (que empieza cuando el encargado pulsa «Atender» y termina al crear la REC): incluyen la espera y la descarga. Sirven para arrancar el estimador; la recalibración con turnos completos las reemplaza.

## Limpieza

| Paso | Cantidad |
|---|---|
| Guardados en el historial | {total_guardados} |
| REC distintas (último guardado con las dos horas) | {recs_hist} |
""" + "\n".join(f"| Descartadas: {k} | {v} |" for k, v in descartes.items()) + f"""
| **Quedan** | **{n}** |

## Medidas generales (minutos)

| n | Mediana | P25 | P75 | P90 | Promedio |
|---|---|---|---|---|---|
| {n} | {general['mediana']} | {general['P25']} | {general['P75']} | {general['P90']} | {general['promedio']} |

### Por almacén

{_tabla(por_alm, ['almacen', 'n', 'mediana', 'P75', 'promedio'])}

### Por proveedor (ordenado por número de casos; la muestra alcanza desde {MUESTRA_MINIMA})

{_tabla(por_prov.head(30), ['proveedor', 'n', 'mediana', 'P75', 'lineas_mediana', 'muestra'])}

### Por tamaño

Por número de líneas de la REC:

{_tabla(por_tramo, ['tramo', 'n', 'mediana', 'P75'])}

Por unidades (recibidas según Logística; si no, esperadas):

{_tabla(por_unid, ['tramo_unidades', 'n', 'mediana', 'P75'])}

Recta por mínimos cuadrados: **minutos = {a:.1f} + {b:.1f} × líneas** (R² = {r2:.2f}). Correlación minutos–unidades: {corr_unid:.2f}.

## ¿Qué explica mejor la duración: el proveedor o el tamaño?

Parte de la varianza que explica cada agrupación (dentro de la muestra):

""" + "\n".join(f"- {k}: {v:.2f}" for k, v in comparacion.items()) + f"""

Error medio fuera de muestra (dejando cada caso afuera y prediciéndolo con el resto), en minutos:

""" + "\n".join(f"- {k}: {v:.1f}" for k, v in mae.items()) + f"""

El proveedor explica más dentro de la muestra porque hay muchos proveedores con pocos casos (cada uno «explica» sus propias filas); el error fuera de muestra es la comparación justa.

## Recomendación

- **Modelo: {recomendado}.** Es el que menos se equivoca fuera de la muestra, o el más simple cuando la diferencia no llega a 5 minutos.
- **Cómo lo usa el estimador:** la duración de un camión = la del modelo; si el proveedor tiene {MUESTRA_MINIMA} o más casos y su mediana se aparta más de 15 minutos de la del modelo, se usa la del proveedor. Sin proveedor ni tamaño, la mediana general ({general['mediana']} min).
- **Redondeo** a 5 minutos en la hora que ve el chofer.
- **Recalibración:** cuando haya turnos completos (llegada, inicio y fin de atención, salida), `recalibrar.py` recalcula estos parámetros con esas horas exactas, por almacén, y reemplaza este archivo cuando un almacén junta 20 turnos completos. Propuesta: los lunes a las 06:00, con el modelo anterior como respaldo.
"""
    (AQUI / "duraciones.md").write_text(md, encoding="utf-8")
    print(json.dumps({"n": n, "descartes": descartes, "general": general, "comparacion": {k: round(v, 3) for k, v in comparacion.items()},
                      "mae": {k: round(v, 1) for k, v in mae.items()}, "recomendado": recomendado, "recta": parametros["recta"]},
                     ensure_ascii=False, indent=1))


def _r(x):
    return None if x is None or pd.isna(x) else round(float(x), 1)


def _tabla(df, cols):
    out = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(("" if pd.isna(r[c]) else (("%.1f" % r[c]) if isinstance(r[c], float) else str(r[c]))) for c in cols) + " |")
    return "\n".join(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
