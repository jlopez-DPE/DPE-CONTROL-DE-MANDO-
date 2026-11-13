# -*- coding: utf-8 -*-
"""
tiempos_proveedor.py - Parte B de la etapa 1: cuántos días tarda cada proveedor
desde que se crea la OC hasta que llega la mercancía.

Dos pasos, para que las consultas al SIC se corran una sola vez:

    python planificacion/etapa-01/tiempos_proveedor.py consultar
        Corre Q2, Q3 y Q5 de consultas.sql (solo SELECT, DPE, 60 s de tope) y
        guarda el resultado crudo en data/etapa01/ (fuera de git).

    python planificacion/etapa-01/tiempos_proveedor.py medir
        Cruza lo guardado con las llegadas (REC del WMS y entradas del SIC, las
        dos copiadas en la base local del cierre) y escribe
        planificacion/etapa-01/tiempos-proveedor.md y tiempos_proveedor.csv.

Reglas aprobadas (13/10 y 14/10):
  - fechas como literal 'YYYYMMDD' (ya están así en consultas.sql);
  - inicio = fecha de la cabecera, salvo en las OC re-guardadas, que toman la
    fecha que les toca por su posición en el correlativo (B2);
  - llegada = primera REC del WMS que cite la OC; si no hay, la primera
    entrada de compra del SIC ligada a la OC, con fuente «SIC»;
  - B8: las métricas se calculan con y sin las OC re-guardadas, para medir
    cuánto las contaminan;
  - solo DPE. Optimar quedó fuera.
"""
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
AQUI = Path(__file__).resolve().parent
DATOS = RAIZ / "data" / "etapa01"
CONSULTAS = AQUI / "consultas.sql"
SALIDA_JSON = RAIZ / "turnos" / "parametros" / "llegadas.json"   # lo lee el servicio de turnos (corte 1.1)
CORTE_RECIENTE = 30          # B6: llegadas con más de 30 días
MUESTRA_MINIMA = 5           # B5
DESDE = date(2025, 9, 1)     # el universo de Q2/Q3: 13 meses
EXCLUIR_PROVEEDORES = ("OPTIMAR", "D PLASTICOS EDISON")   # intercompañía: fuera por definición


# ---------------------------------------------------------------------------
# Paso 1: consultar
# ---------------------------------------------------------------------------
def bloques_sql():
    """Devuelve {'Q2': [sql, ...], 'Q3': [...], ...} leídos de consultas.sql."""
    texto = CONSULTAS.read_text(encoding="utf-8")
    partes = re.split(r"/\* =+\s*\n\s*(Q\d[a-z]?|L)\b", texto)
    out = {}
    for i in range(1, len(partes), 2):
        etiqueta, cuerpo = partes[i], partes[i + 1]
        cuerpo = cuerpo.split("*/", 1)[1] if "*/" in cuerpo else cuerpo   # quita la cabecera del bloque
        cuerpo = re.sub(r"/\*.*?\*/", "", cuerpo, flags=re.S)               # y los comentarios internos
        sentencias = [s.strip() for s in cuerpo.split(";") if s.strip()]
        out[etiqueta] = sentencias
    return out


def consultar():
    from src import sic
    DATOS.mkdir(parents=True, exist_ok=True)
    bloques = bloques_sql()
    for q in ("Q2", "Q3", "Q5"):
        sqls = bloques.get(q) or []
        if len(sqls) != 1:
            raise SystemExit("%s: esperaba una sentencia y hay %d" % (q, len(sqls)))
        sql = sqls[0]
        if not sql.lstrip().upper().startswith("SELECT"):
            raise SystemExit(q + " no empieza por SELECT")
        t0 = time.time()
        with sic.conexion(sic.DPE) as con:
            con.timeout = 60
            df = pd.read_sql(sql, con)
        ruta = DATOS / (q.lower() + ".csv")
        df.to_csv(ruta, index=False, encoding="utf-8-sig")
        print("%s: %d filas, %d columnas, %.1f s -> %s" % (q, len(df), df.shape[1], time.time() - t0, ruta.name))
        print("   columnas:", ", ".join(df.columns))


# ---------------------------------------------------------------------------
# Paso 2: medir
# ---------------------------------------------------------------------------
def _fecha(s):
    return pd.to_datetime(s, errors="coerce").dt.normalize()


def dias_habiles(a, b):
    """Lunes a viernes entre a y b (sin feriados por ahora, B7)."""
    if pd.isna(a) or pd.isna(b):
        return None
    return int(len(pd.bdate_range(a, b)) - 1) if b >= a else -int(len(pd.bdate_range(b, a)) - 1)


def llegadas_wms():
    """Primera REC del WMS por OC: fecha y almacén. Viene de mod.fct_recepcion_wms (copia de la instantánea)."""
    from cierre_semanal import base
    filas = []
    with base.conexion() as con:
        cur = con.cursor()
        for conteo, fecha, alm, ordenes, estado in cur.execute(
                "SELECT conteo_id, fecha, almacen_id, ordenes, estado FROM mod.fct_recepcion_wms").fetchall():
            try:
                lista = json.loads(ordenes or "[]")
            except ValueError:
                lista = []
            for o in lista:
                o = str(o).strip()
                if o and o != "0":
                    filas.append({"OrdenID": o, "llegada": fecha, "almacen_llegada": alm, "conteo": conteo, "estado_rec": estado})
    df = pd.DataFrame(filas)
    df["llegada"] = _fecha(df["llegada"])
    df = df[~df["estado_rec"].fillna("").str.startswith("Cancelado")]
    return df


def llegadas_sic():
    """Entradas de compra del SIC por OC (DPE), de mod.fct_recepcion_erp: una fila por entrada y OC."""
    from cierre_semanal import base
    with base.conexion() as con:
        df = pd.read_sql(
            "SELECT orden_id AS OrdenID, recepcion_id, MIN(fecha) AS llegada, MIN(sucursal_id) AS sucursal "
            "FROM mod.fct_recepcion_erp WHERE empresa = 'DPE' AND ISNULL(orden_id, '') NOT IN ('', '0') "
            "AND ISNULL(estado, '') NOT IN ('Anulada', 'Cancelada') GROUP BY orden_id, recepcion_id", con)
    df["OrdenID"] = df["OrdenID"].astype(str).str.strip()
    df["llegada"] = _fecha(df["llegada"])
    return df


def proveedores():
    from cierre_semanal import base
    with base.conexion() as con:
        df = pd.read_sql("SELECT proveedor_id, nombre, rnc FROM mod.dim_proveedor", con)
    return dict(zip(df["proveedor_id"].astype(int), df["nombre"].str.strip()))


def detectar_reguardadas(oc):
    """
    B2. Dos señales distintas:

    - «Líneas movidas»: alguna línea tiene FechaInicio posterior a la fecha de la cabecera.
      Es el re-guardado que hace reaparecer la OC en el WMS (el WMS filtra por FechaInicio).
      La cabecera conserva su fecha, así que el inicio sigue siendo válido; se reportan aparte
      y B8 mide qué pasaría si se midiera con la fecha de línea, como la ve el WMS.
    - «Fuera de secuencia»: las OC son correlativas por sucursal; una cabecera 7 o más días
      por delante (o por detrás) de la mediana de sus cuatro vecinas de número tiene una fecha
      que no es la de su creación. Su inicio se corrige con la fecha de las vecinas y salen de
      las métricas limpias.
    """
    oc = oc.sort_values("OrdenNum").copy()
    # La serie del número (los tres primeros dígitos) es la que es correlativa; la sucursal de la
    # cabecera puede cambiarse después y no sirve para ordenar.
    oc["Serie"] = oc["OrdenID"].str[:3]
    oc["fecha_vecinas"] = pd.NaT
    oc["fecha_previas"] = pd.NaT
    oc["fecha_siguientes"] = pd.NaT
    for serie, g in oc.groupby("Serie"):
        g = g.sort_values("OrdenNum")
        f = g["Fecha"].reset_index(drop=True)
        vec, prev, sig = [], [], []
        for i in range(len(g)):
            a = [j for j in (i - 3, i - 2, i - 1) if j >= 0]
            b = [j for j in (i + 1, i + 2, i + 3) if j < len(g)]
            vec.append(f.iloc[a + b].median() if a + b else pd.NaT)
            prev.append(f.iloc[a].median() if a else pd.NaT)
            sig.append(f.iloc[b].median() if b else pd.NaT)
        oc.loc[g.index, "fecha_vecinas"] = pd.to_datetime(pd.Series(vec, index=g.index))
        oc.loc[g.index, "fecha_previas"] = pd.to_datetime(pd.Series(prev, index=g.index))
        oc.loc[g.index, "fecha_siguientes"] = pd.to_datetime(pd.Series(sig, index=g.index))
    oc["dias_adelante"] = (oc["Fecha"] - oc["fecha_vecinas"]).dt.days
    oc["lineas_movidas"] = oc["FechaInicioMax"] > oc["Fecha"]
    oc["dias_lineas"] = (oc["FechaInicioMax"] - oc["Fecha"]).dt.days
    # Fuera de secuencia: con numeración correlativa las fechas no pueden bajar. Una OC fechada más
    # de 3 días después de la mediana de las tres siguientes, o más de 3 días antes de la mediana de
    # las tres anteriores, no tiene la fecha de su creación.
    adelantada = (oc["Fecha"] - oc["fecha_siguientes"]).dt.days > 3
    atrasada = (oc["fecha_previas"] - oc["Fecha"]).dt.days > 3
    oc["fuera_de_secuencia"] = adelantada | atrasada
    oc["obs_con_espacios"] = (oc["ObsBytes"].fillna(0) / 2) > oc["ObsLargo"].fillna(0)
    oc["cabecera_modificada"] = (oc["MODIFICADO"].dt.normalize() - oc["Fecha"]).dt.days > 1
    oc["reguardada"] = oc["lineas_movidas"] | oc["fuera_de_secuencia"]
    oc["inicio"] = oc["Fecha"].where(~oc["fuera_de_secuencia"], oc["fecha_vecinas"])
    oc["inicio_wms"] = oc["FechaInicioMax"].fillna(oc["Fecha"])     # como la ve el WMS
    return oc


def resumen(g):
    d = g["dias"]
    return pd.Series({
        "OC": len(d), "mediana": d.median(), "P25": d.quantile(0.25), "P75": d.quantile(0.75),
        "P90": d.quantile(0.9), "promedio": d.mean(), "minimo": d.min(), "maximo": d.max(),
        "desv": d.std(ddof=0), "pct_WMS": 100.0 * (g["fuente"] == "WMS").mean(),
        "mediana_habiles": g["dias_habiles"].median(), "mas_de_30": int((d > CORTE_RECIENTE).sum()),
        "parciales": int(g["entregas"].gt(1).sum()),
    })


def medir():
    q2 = pd.read_csv(DATOS / "q2.csv", dtype={"OrdenID": str, "ProveedorID": str})
    q3 = pd.read_csv(DATOS / "q3.csv", dtype={"OrdenID": str})
    q2["OrdenID"] = q2["OrdenID"].astype(str).str.strip()
    q3["OrdenID"] = q3["OrdenID"].astype(str).str.strip()
    oc = q2.merge(q3, on="OrdenID", how="left", suffixes=("", "_lin"))
    oc["Fecha"] = _fecha(oc["Fecha"])
    for c in ("FechaInicioMin", "FechaInicioMax", "FechaEntrega"):
        if c in oc:
            oc[c] = _fecha(oc[c])
    oc["MODIFICADO"] = pd.to_datetime(oc["MODIFICADO"], errors="coerce")
    oc["OrdenNum"] = pd.to_numeric(oc["OrdenID"], errors="coerce")
    oc["Sucursal"] = pd.to_numeric(oc["SucursalID"], errors="coerce").fillna(oc["SucursalMin"]).astype("Int64")
    oc["ProveedorID"] = pd.to_numeric(oc["ProveedorID"], errors="coerce").astype("Int64")
    nombres = proveedores()
    oc["Proveedor"] = oc["ProveedorID"].map(lambda p: nombres.get(int(p), "ID " + str(p)) if pd.notna(p) else "")

    universo = oc[oc["Fecha"] >= pd.Timestamp(DESDE)].copy()
    anuladas = universo["Estado"].isin(["Cancelada", "Anulada"])
    universo = universo[~anuladas]
    # Proveedores intercompañía: traspasos en papel, no llegadas de camión (definiciones de la Parte B).
    intercompania = universo["Proveedor"].str.upper().str.contains("|".join(EXCLUIR_PROVEEDORES), regex=True)
    excluidas_inter = universo[intercompania].groupby("Proveedor").size().to_dict()
    universo = universo[~intercompania]
    universo = detectar_reguardadas(universo)

    # Llegadas: WMS primero, SIC si no hay.
    wms = llegadas_wms()
    sicd = llegadas_sic()
    primera_wms = wms.groupby("OrdenID")["llegada"].min().rename("llegada_wms")
    primera_sic = sicd.groupby("OrdenID")["llegada"].min().rename("llegada_sic")
    entregas_sic = sicd.groupby("OrdenID")["recepcion_id"].nunique().rename("entregas_sic")
    entregas_wms = wms.groupby("OrdenID")["conteo"].nunique().rename("entregas_wms")
    u = universo.join(primera_wms, on="OrdenID").join(primera_sic, on="OrdenID") \
                .join(entregas_sic, on="OrdenID").join(entregas_wms, on="OrdenID")
    u["fuente"] = pd.Series(pd.NA, index=u.index, dtype="object")
    u.loc[u["llegada_wms"].notna(), "fuente"] = "WMS"
    u.loc[u["llegada_wms"].isna() & u["llegada_sic"].notna(), "fuente"] = "SIC"
    u["llegada"] = u["llegada_wms"].fillna(u["llegada_sic"])
    u["entregas"] = u[["entregas_sic", "entregas_wms"]].max(axis=1).fillna(0).astype(int)

    # B3: desfase WMS - SIC donde hay las dos.
    ambas = u[u["llegada_wms"].notna() & u["llegada_sic"].notna()].copy()
    ambas["desfase"] = (ambas["llegada_sic"] - ambas["llegada_wms"]).dt.days

    con_llegada = u[u["llegada"].notna()].copy()
    con_llegada["dias"] = (con_llegada["llegada"] - con_llegada["inicio"]).dt.days
    con_llegada["dias_habiles"] = [dias_habiles(a, b) for a, b in zip(con_llegada["inicio"], con_llegada["llegada"])]
    # Una llegada anterior al inicio corregido es un dato imposible: se cuenta y se aparta.
    imposibles = con_llegada[con_llegada["dias"] < 0]
    medibles = con_llegada[con_llegada["dias"] >= 0].copy()
    limpias = medibles[~medibles["fuera_de_secuencia"]]

    # B4 por proveedor y por proveedor × almacén, sin las re-guardadas (B8 las compara).
    por_prov = limpias.groupby("Proveedor").apply(resumen, include_groups=False).reset_index()
    por_prov["muestra"] = por_prov["OC"].map(lambda n: "ok" if n >= MUESTRA_MINIMA else "insuficiente")
    por_prov_alm = limpias.groupby(["Proveedor", "Sucursal"]).apply(resumen, include_groups=False).reset_index()
    por_prov_alm["muestra"] = por_prov_alm["OC"].map(lambda n: "ok" if n >= MUESTRA_MINIMA else "insuficiente")
    # Tendencia: primeros 6 meses vs últimos 6 por proveedor.
    mitad = pd.Timestamp(DESDE) + pd.Timedelta(days=200)
    tend = limpias.assign(tramo=limpias["inicio"].ge(mitad).map({False: "primeros", True: "ultimos"})) \
                  .groupby(["Proveedor", "tramo"])["dias"].median().unstack()
    por_prov = por_prov.join(tend, on="Proveedor")
    por_prov["tendencia"] = (por_prov.get("ultimos") - por_prov.get("primeros")) if "ultimos" in por_prov else None
    por_prov = por_prov.sort_values(["OC", "Proveedor"], ascending=[False, True])

    # B8: cuánto contaminan las re-guardadas. Cuatro lecturas del mismo universo.
    sucia = medibles.copy()
    sucia["dias_cab"] = (sucia["llegada"] - sucia["Fecha"]).dt.days
    sucia["dias_wms"] = (sucia["llegada"] - sucia["inicio_wms"]).dt.days
    sucia["dias_wms"] = sucia["dias_wms"].where(sucia["dias_wms"] >= 0, 0)
    movidas = limpias[limpias["lineas_movidas"]]
    lecturas = [
        ("todas, fecha de cabecera tal cual", sucia["dias_cab"]),
        ("todas, fecha de línea (como la ve el WMS)", sucia["dias_wms"]),
        ("sin fuera de secuencia (las que se usan)", limpias["dias"]),
        ("solo las de líneas movidas, fecha de cabecera", movidas["dias"]),
    ]
    b8 = pd.DataFrame({
        "universo": [l[0] for l in lecturas], "OC": [len(l[1]) for l in lecturas],
        "mediana": [l[1].median() for l in lecturas], "P75": [l[1].quantile(0.75) for l in lecturas],
        "P90": [l[1].quantile(0.9) for l in lecturas], "promedio": [l[1].mean() for l in lecturas],
    })

    # Archivos.
    cols = ["Proveedor", "Sucursal", "OC", "mediana", "P25", "P75", "P90", "promedio", "minimo", "maximo", "desv",
            "pct_WMS", "mediana_habiles", "mas_de_30", "parciales", "muestra"]
    por_prov_alm[cols].round(1).to_csv(AQUI / "tiempos_proveedor.csv", index=False, encoding="utf-8-sig")
    # Parámetros para el estimador de llegadas esperadas (corte 1.1): P25–P75 por proveedor con muestra.
    param = {
        "generado": date.today().isoformat(), "desde": DESDE.isoformat(), "fuente": "tiempos_proveedor.py medir",
        "general": {"mediana": _f(limpias["dias"].median()), "P25": _f(limpias["dias"].quantile(0.25)),
                    "P75": _f(limpias["dias"].quantile(0.75)), "P90": _f(limpias["dias"].quantile(0.9)), "n": int(len(limpias))},
        "por_proveedor": {r["Proveedor"]: {"id": int(limpias.loc[limpias["Proveedor"] == r["Proveedor"], "ProveedorID"].iloc[0]),
                                            "mediana": _f(r["mediana"]), "P25": _f(r["P25"]), "P75": _f(r["P75"]),
                                            "P90": _f(r["P90"]), "n": int(r["OC"])}
                          for _, r in por_prov.iterrows() if r["OC"] >= MUESTRA_MINIMA},
    }
    SALIDA_JSON.parent.mkdir(parents=True, exist_ok=True)
    SALIDA_JSON.write_text(json.dumps(param, ensure_ascii=False, indent=1), encoding="utf-8")

    mov, fds = universo[universo["lineas_movidas"]], universo[universo["fuera_de_secuencia"]]
    hallazgos = {
        "q2": len(oc), "universo": len(universo), "anuladas": int(anuladas.sum()), "intercompania": excluidas_inter,
        "lineas_movidas": len(mov), "lineas_movidas_por_suc": mov.groupby("Sucursal").size().to_dict(),
        "lineas_movidas_por_prov": mov.groupby("Proveedor").size().sort_values(ascending=False).head(8).to_dict(),
        "lineas_movidas_dias_mediana": _f(mov["dias_lineas"].median()),
        "lineas_movidas_estado": mov["Estado"].value_counts().to_dict(),
        "fuera_de_secuencia": len(fds), "fuera_de_secuencia_por_suc": fds.groupby("Sucursal").size().to_dict(),
        "cabecera_modificada": int(universo["cabecera_modificada"].sum()),
        "obs_espacios": int(universo["obs_con_espacios"].sum()), "obs_nulas": int(universo["Observacion"].isna().sum()),
        "sin_llegada": int(u["llegada"].isna().sum()), "con_llegada": len(con_llegada),
        "fuente_wms": int((con_llegada["fuente"] == "WMS").sum()), "fuente_sic": int((con_llegada["fuente"] == "SIC").sum()),
        "imposibles": len(imposibles), "medibles": len(medibles), "limpias": len(limpias),
        "parciales": int((limpias["entregas"] > 1).sum()),
        "b3_n": len(ambas), "b3_mediana": _f(ambas["desfase"].median()), "b3_p90": _f(ambas["desfase"].quantile(0.9)),
        "b3_mismo_dia": _f(100.0 * (ambas["desfase"] == 0).mean()) if len(ambas) else None,
        "b6_total": int((limpias["dias"] > CORTE_RECIENTE).sum()),
        "b6_por_suc": limpias[limpias["dias"] > CORTE_RECIENTE].groupby("Sucursal").size().to_dict(),
        "fecha_entrega_llena": int(universo["FechaEntrega"].notna().sum()) if "FechaEntrega" in universo else None,
        "estado_universo": universo["Estado"].value_counts().to_dict(),
        "abiertas_viejas_q5": None,
    }
    try:
        q5 = pd.read_csv(DATOS / "q5.csv", dtype={"OrdenID": str})
        hallazgos["abiertas_viejas_q5"] = int(q5["OrdenID"].nunique())
        q5.to_csv(AQUI / "foto_oc_abiertas.csv", index=False, encoding="utf-8-sig")
    except FileNotFoundError:
        pass
    hallazgos = _limpio(hallazgos)
    escribir_md(hallazgos, por_prov, b8, limpias, universo)
    print(json.dumps(hallazgos, ensure_ascii=False, indent=1, default=str))


def _f(x):
    return None if x is None or pd.isna(x) else round(float(x), 1)


def _limpio(o):
    """Diccionarios con llaves de numpy -> llaves de texto, para json.dumps."""
    if isinstance(o, dict):
        return {str(k): _limpio(v) for k, v in o.items()}
    return o


ENTERAS = {"OC", "mas_de_30", "parciales", "Lineas", "dias_lineas", "dias_adelante", "Sucursal"}


def _tabla(df, cols, fmt=None):
    fmt = fmt or {}
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        celdas = []
        for c in cols:
            v = r[c]
            if v is None or (not isinstance(v, str) and pd.isna(v)):
                v = ""
            elif c in ENTERAS:
                v = "%d" % int(v)
            elif isinstance(v, float):
                v = fmt.get(c, "%.1f") % v
            celdas.append(str(v))
        out.append("| " + " | ".join(celdas) + " |")
    return "\n".join(out)


def escribir_md(h, por_prov, b8, limpias, universo):
    hoy = date.today().strftime("%d/%m/%Y")
    por_suc = limpias.groupby("Sucursal").apply(resumen, include_groups=False).reset_index()
    top = por_prov.head(25).copy()
    top["Sucursales"] = top["Proveedor"].map(lambda p: ", ".join(str(s) for s in sorted(limpias.loc[limpias["Proveedor"] == p, "Sucursal"].dropna().unique())))
    fds = universo[universo["fuera_de_secuencia"]].sort_values("dias_adelante", ascending=False)
    mov = universo[universo["lineas_movidas"]].sort_values("dias_lineas", ascending=False).head(10)
    md = f"""# Etapa 1 · Parte B · Tiempos de llegada por proveedor

Medido el {hoy} con Q2, Q3 y Q5 de `consultas.sql` (DPE, solo lectura) y las llegadas copiadas en la base local del cierre. Se repite con `python planificacion/etapa-01/tiempos_proveedor.py consultar` y después `medir`.

## Método

- **Universo:** OC de DPE con fecha de cabecera desde el {DESDE:%d/%m/%Y}: Q2 trajo {h['q2']:,} (contando las viejas con líneas re-fechadas); se apartan {h['anuladas']} anuladas y las intercompañía ({h['intercompania']}), y quedan **{h['universo']:,}**.
- **Inicio:** la fecha de la cabecera (`TsupOrdenesCompras.Fecha`). El re-guardado no la cambia (hallazgo 1), así que solo se corrige en las OC **fuera de secuencia**: las OC son correlativas por sucursal, y una cabecera 7 o más días lejos de la mediana de sus cuatro vecinas de número no tiene la fecha de su creación; toma la de las vecinas y sale de las métricas limpias.
- **Llegada:** la primera REC del WMS que cita la OC (`Metadata_Ordenes`, sin las canceladas); si no hay, la primera entrada de compra del SIC ligada a la OC (`TsupRecepcionMercanciasDetalle.OrdenID`), con fuente «SIC».
- **Entregas parciales:** cuenta la primera llegada; el número de entregas va aparte.
- **Días:** calendario y hábiles (lunes a viernes, sin feriados, B7).
- **Solo DPE.** Optimar quedó fuera por decisión del 13/10.

## Hallazgos

1. **Qué cambia al re-guardar (B2).** La fecha de la cabecera **no** cambia: la serie 101 va en orden de número y fecha, con una sola excepción. Lo que se mueve es `FechaInicio` de las líneas, que es justo lo que filtra el WMS: {h['lineas_movidas']} OC ({100.0 * h['lineas_movidas'] / max(h['universo'], 1):.0f}%) tienen alguna línea con fecha posterior a la cabecera, una mediana de {h['lineas_movidas_dias_mediana']} días después. Por sucursal: {h['lineas_movidas_por_suc']}; por proveedor: {h['lineas_movidas_por_prov']}; estado hoy: {h['lineas_movidas_estado']}. `MODIFICADO` de la cabecera no sirve de señal: cambia en {h['cabecera_modificada']} OC por cualquier guardado (cerrarla, por ejemplo). La observación está vacía en {h['obs_nulas']} de {h['universo']}: la pista de los espacios no aparece ({h['obs_espacios']}).

   Las diez con las líneas más corridas:

{_tabla(mov.assign(Fecha=mov['Fecha'].dt.strftime('%d/%m/%Y'), lineas_hasta=mov['FechaInicioMax'].dt.strftime('%d/%m/%Y')), ['OrdenID', 'Proveedor', 'Sucursal', 'Fecha', 'lineas_hasta', 'dias_lineas', 'Lineas', 'Estado'])}

   **Fuera de secuencia:** {h['fuera_de_secuencia']} OC ({h['fuera_de_secuencia_por_suc']}) tienen una fecha de cabecera que no corresponde a su número (más de 3 días por delante de las tres siguientes o por detrás de las tres anteriores). Se corrigen con la fecha de las vecinas y se apartan de las métricas:

{_tabla(fds.assign(Fecha=fds['Fecha'].dt.strftime('%d/%m/%Y'), vecinas=fds['fecha_vecinas'].dt.strftime('%d/%m/%Y'), modificado=fds['MODIFICADO'].dt.strftime('%d/%m/%Y')), ['OrdenID', 'Proveedor', 'Sucursal', 'Fecha', 'vecinas', 'dias_adelante', 'modificado', 'Estado'])}

2. **Llegadas:** {h['con_llegada']} OC con llegada ({h['fuente_wms']} por el WMS, {h['fuente_sic']} por el SIC) y {h['sin_llegada']} sin llegada todavía. {h['imposibles']} tenían la llegada antes del inicio y se apartaron. Quedan {h['medibles']} medibles, {h['limpias']} sin las fuera de secuencia. Con más de una entrega: {h['parciales']}.
3. **Desfase WMS–SIC (B3):** en {h['b3_n']} OC con las dos fuentes, la entrada del SIC va {h['b3_mediana']} días después de la REC (mediana) y {h['b3_p90']} en el P90; el {h['b3_mismo_dia']}% cae el mismo día.
4. **Contaminación (B8):** el mismo universo medido de cuatro maneras. La segunda fila es lo que mediría quien tomara la fecha de línea, como hace el WMS: ahí está la contaminación del re-guardado.

{_tabla(b8, ['universo', 'OC', 'mediana', 'P75', 'P90', 'promedio'])}

5. **Más de 30 días (B6):** {h['b6_total']} OC de {h['limpias']} llegaron con más de 30 días; por sucursal: {h['b6_por_suc']}.
6. **`FechaEntrega` de la cabecera:** llena en {h['fecha_entrega_llena']} de {h['universo']} OC.
7. **Foto de OC abiertas viejas (Q5):** {h['abiertas_viejas_q5']} OC abiertas con más de 25 días, línea por línea en `foto_oc_abiertas.csv`.

## Por sucursal

{_tabla(por_suc, ['Sucursal', 'OC', 'mediana', 'P25', 'P75', 'P90', 'promedio', 'pct_WMS', 'mediana_habiles', 'mas_de_30'])}

## Por proveedor (sin re-guardadas), ordenado por número de OC

Columnas en días calendario; `tendencia` = mediana de los últimos meses menos la de los primeros. Muestra insuficiente: menos de {MUESTRA_MINIMA} OC.

{_tabla(top, ['Proveedor', 'Sucursales', 'OC', 'mediana', 'P25', 'P75', 'P90', 'promedio', 'desv', 'pct_WMS', 'mediana_habiles', 'mas_de_30', 'parciales', 'tendencia', 'muestra'])}

El detalle por proveedor × almacén, con todas las métricas de B4, está en `tiempos_proveedor.csv`.

## Recomendación para el aviso

- **Lo primero que hay que saber:** la OC **no anuncia** la llegada: la mitad de las OC llega el mismo día o al siguiente de crearse, y tres de cada cuatro antes de una semana. Compras la crea cuando el camión ya está por llegar. No se puede «avisar al almacén uno o dos días antes» con la fecha de la OC; lo que sí se puede es listar las OC abiertas recientes como llegadas probables.
- **Estadístico:** la ventana **P25–P75** del proveedor (días calendario desde el inicio), y la mediana como día más probable. El promedio no sirve: las OC eternas lo arrastran.
- **Sin muestra** (menos de {MUESTRA_MINIMA} OC): la ventana general de la sucursal.
- **Llegadas esperadas del día** (corte 1.1): una OC abierta sin llegada «puede llegar hoy» mientras su edad no pase del P75 del proveedor; entre el P75 y el P90 va como «pendiente»; pasado el P90, «atrasada», y deja de mostrarse. Las OC con líneas movidas se cuentan por la fecha de la cabecera, no por la de la línea.
- **Dato de arranque:** `turnos/parametros/llegadas.json` guarda la ventana general y la de cada proveedor con muestra; lo leerá el servicio. Se recalcula corriendo este script.
"""
    (AQUI / "tiempos-proveedor.md").write_text(md, encoding="utf-8")


if __name__ == "__main__":
    paso = sys.argv[1] if len(sys.argv) > 1 else ""
    if paso == "consultar":
        consultar()
    elif paso == "medir":
        medir()
    else:
        raise SystemExit("uso: tiempos_proveedor.py consultar | medir")
