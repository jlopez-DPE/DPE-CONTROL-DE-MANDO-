# -*- coding: utf-8 -*-
"""
tiempos_oc_erp.py - Cuánto tarda cada proveedor desde que se hace la orden de compra hasta que la mercancía
entra en el ERP (la recepción de compra del SIC), para las citas por proveedor de la pantalla de la TV (corte 2).

    python planificacion/etapa-03/tiempos_oc_erp.py [--desde 20241101]

Lee el SIC solo con SELECT (src/sic.py, credenciales en .env) y escribe
planificacion/etapa-03/tiempos-oc-erp-por-proveedor.xlsx con estas hojas:
  Resumen · Por proveedor · Por proveedor y sucursal · Día de semana · Por mes · Detalle OC · Optimar

Definiciones (las mismas de la etapa 1, parte B, salvo la llegada, que aquí es la entrada del ERP):
  - inicio: la fecha de la cabecera de la OC (TsupOrdenesCompras.Fecha);
  - entrada en el ERP: la primera recepción de compra (TsupRecepcionMercancias) cuyo OrdenID es la OC, en estado
    Completa (las «Transito» todavía no entraron y se cuentan aparte);
  - días: calendario entre el inicio y la primera entrada; también hábiles (lunes a viernes, sin feriados);
  - fuera: las OC canceladas y los proveedores intercompañía (Optimar y D Plásticos Edison: traspasos en papel);
  - una entrada fechada antes que su OC es un dato imposible: se lista y se aparta de los promedios.
Los valores del Excel los calcula este script (no lleva fórmulas): el detalle OC por OC está en su hoja para rehacer
cualquier número a mano.
"""
import argparse
import sys
import warnings
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy")
RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from src import sic  # noqa: E402

AQUI = Path(__file__).resolve().parent
SALIDA = AQUI / "tiempos-oc-erp-por-proveedor.xlsx"
EXCLUIR_PROVEEDORES = ("OPTIMAR", "D PLASTICOS EDISON")
MUESTRA_MINIMA = 5
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
FUENTE = "Arial"


# ── el SIC ─────────────────────────────────────────────────────────────────
def sql_oc(base, desde):
    return (f"SELECT oc.OrdenID, oc.Fecha, oc.ProveedorID, p.Nombre AS Proveedor, oc.SucursalID, oc.Estado, oc.FechaEntrega, "
            f"oc.Neto, oc.Registros, oc.Cantidades, oc.EnvioParcial "
            f"FROM {base}.dbo.TsupOrdenesCompras oc WITH (NOLOCK) "
            f"LEFT JOIN {base}.dbo.TsupProveedores p WITH (NOLOCK) ON p.ProveedorID = oc.ProveedorID "
            f"WHERE oc.Fecha >= '{desde}' ORDER BY oc.OrdenID")


def sql_rec(base, desde):
    return (f"SELECT rm.RecepcionID, rm.Fecha, rm.FechaFactura, rm.OrdenID, rm.ProveedorID, rm.SucursalID, rm.Estado, rm.Neto, rm.Cantidades "
            f"FROM {base}.dbo.TsupRecepcionMercancias rm WITH (NOLOCK) "
            f"WHERE rm.OrdenID IN (SELECT o.OrdenID FROM {base}.dbo.TsupOrdenesCompras o WITH (NOLOCK) WHERE o.Fecha >= '{desde}') "
            f"ORDER BY rm.OrdenID, rm.Fecha, rm.RecepcionID")


def leer(base, desde):
    oc = sic.consultar(sql_oc(base, desde), base)
    rec = sic.consultar(sql_rec(base, desde), base)
    for c in ("Fecha", "FechaEntrega"):
        oc[c] = pd.to_datetime(oc[c], errors="coerce").dt.normalize()
    for c in ("Fecha", "FechaFactura"):
        rec[c] = pd.to_datetime(rec[c], errors="coerce").dt.normalize()
    oc["Proveedor"] = oc["Proveedor"].fillna("").str.strip()
    oc.loc[oc["Proveedor"] == "", "Proveedor"] = "ID " + oc["ProveedorID"].astype(str)
    return oc, rec


# ── la medida ──────────────────────────────────────────────────────────────
def habiles(a, b):
    if pd.isna(a) or pd.isna(b):
        return np.nan
    a, b = np.datetime64(a.date()), np.datetime64(b.date())
    return float(np.busday_count(a, b)) if b >= a else -float(np.busday_count(b, a))


def medir(oc, rec, hoy):
    """Una fila por OC con su primera y última entrada en el ERP, las entregas, los días y el desvío contra la fecha prometida."""
    u = oc.copy()
    u["cancelada"] = u["Estado"].isin(["Cancelada", "Anulada"])
    u["intercompania"] = u["Proveedor"].str.upper().str.contains("|".join(EXCLUIR_PROVEEDORES), regex=True)
    completas = rec[rec["Estado"].fillna("") == "Completa"]
    transito = rec[rec["Estado"].fillna("") == "Transito"]
    g = completas.groupby("OrdenID")
    u = u.join(g["Fecha"].min().rename("primera_entrada"), on="OrdenID") \
         .join(g["Fecha"].max().rename("ultima_entrada"), on="OrdenID") \
         .join(g["RecepcionID"].nunique().rename("entregas"), on="OrdenID") \
         .join(g["Neto"].sum().rename("neto_recibido"), on="OrdenID") \
         .join(transito.groupby("OrdenID")["RecepcionID"].nunique().rename("en_transito"), on="OrdenID")
    u["entregas"] = u["entregas"].fillna(0).astype(int)
    u["en_transito"] = u["en_transito"].fillna(0).astype(int)
    u["dias"] = (u["primera_entrada"] - u["Fecha"]).dt.days
    u["dias_habiles"] = [habiles(a, b) for a, b in zip(u["Fecha"], u["primera_entrada"])]
    u["dias_hasta_ultima"] = (u["ultima_entrada"] - u["Fecha"]).dt.days
    u["desvio_promesa"] = (u["primera_entrada"] - u["FechaEntrega"]).dt.days
    u["dia_semana"] = u["primera_entrada"].dt.dayofweek.map(lambda d: DIAS[int(d)] if pd.notna(d) else "")
    u["mes_oc"] = u["Fecha"].dt.to_period("M").astype(str)
    u["dias_abierta"] = np.where(u["primera_entrada"].isna(), (pd.Timestamp(hoy) - u["Fecha"]).dt.days, np.nan)
    u["imposible"] = u["dias"] < 0
    u["medible"] = u["primera_entrada"].notna() & ~u["cancelada"] & ~u["intercompania"] & ~u["imposible"]
    u["situacion"] = np.select(
        [u["cancelada"], u["intercompania"], u["imposible"], u["primera_entrada"].notna(), u["en_transito"] > 0],
        ["cancelada", "intercompañía (fuera)", "entrada antes de la OC (fuera)", "con entrada en el ERP", "en tránsito"], "sin entrada en el ERP")
    return u


def resumen_grupo(g, hoy):
    d = g.loc[g["medible"], "dias"]
    med = g[g["medible"]]
    abiertas = g[~g["cancelada"] & ~g["intercompania"] & g["primera_entrada"].isna()]
    hace12 = pd.Timestamp(hoy) - pd.DateOffset(months=12)
    hace6 = pd.Timestamp(hoy) - pd.DateOffset(months=6)
    d12 = med.loc[med["Fecha"] >= hace12, "dias"]
    ult6 = med.loc[med["Fecha"] >= hace6, "dias"]
    prev6 = med.loc[(med["Fecha"] >= hace12) & (med["Fecha"] < hace6), "dias"]
    dow = med["dia_semana"].value_counts()
    return pd.Series({
        "OC en la ventana": int((~g["cancelada"] & ~g["intercompania"]).sum()),
        "OC con entrada en el ERP": int(len(d)),
        "OC sin entrada (abiertas)": int(len(abiertas)),
        "% con entrada": (len(d) / max(1, int((~g["cancelada"] & ~g["intercompania"]).sum()))),
        "Promedio días": d.mean(), "Mediana días": d.median(), "P25": d.quantile(0.25), "P75": d.quantile(0.75), "P90": d.quantile(0.9),
        "Mínimo": d.min(), "Máximo": d.max(), "Desviación": d.std(ddof=0),
        "Promedio días hábiles": med["dias_habiles"].mean(),
        "Promedio últimos 12 meses": d12.mean(), "OC últimos 12 meses": int(len(d12)),
        "Tendencia (mediana últimos 6 m − 6 m previos)": (ult6.median() - prev6.median()) if len(ult6) and len(prev6) else np.nan,
        "% OC con más de una entrega": (med["entregas"] > 1).mean() if len(med) else np.nan,
        "Entregas por OC": med["entregas"].mean() if len(med) else np.nan,
        "Promedio días hasta la última entrega": med["dias_hasta_ultima"].mean() if len(med) else np.nan,
        "% OC entradas el mismo día": (d == 0).mean() if len(d) else np.nan,
        "% OC entradas en 3 días o menos": (d <= 3).mean() if len(d) else np.nan,
        "Día de entrada más frecuente": (dow.index[0] + " (%d%%)" % round(100 * dow.iloc[0] / dow.sum())) if len(dow) else "",
        "Última OC": g["Fecha"].max(), "Última entrada": med["primera_entrada"].max() if len(med) else pd.NaT,
        "Abierta más vieja (días)": abiertas["dias_abierta"].max() if len(abiertas) else np.nan,
        "Muestra": "ok" if len(d) >= MUESTRA_MINIMA else "insuficiente (menos de %d OC)" % MUESTRA_MINIMA,
    })


def por_proveedor(u, hoy, con_sucursal=False):
    llaves = ["Proveedor", "SucursalID"] if con_sucursal else ["Proveedor"]
    t = u[~u["intercompania"] & ~u["cancelada"]].groupby(llaves).apply(resumen_grupo, hoy=hoy, include_groups=False).reset_index()
    ids = u.groupby("Proveedor")["ProveedorID"].first()
    t.insert(1 if not con_sucursal else 2, "ProveedorID", t["Proveedor"].map(ids))
    return t.sort_values(["OC con entrada en el ERP", "Proveedor"], ascending=[False, True]).reset_index(drop=True)


def por_dia_semana(u):
    m = u[u["medible"]]
    t = pd.crosstab(m["Proveedor"], m["dia_semana"]).reindex(columns=[d for d in DIAS if d in m["dia_semana"].unique()], fill_value=0)
    t["Entradas"] = t.sum(axis=1)
    t = t.sort_values("Entradas", ascending=False)
    total = t.sum(axis=0).rename("TODOS")
    t = pd.concat([pd.DataFrame([total]), t])
    for d in DIAS:
        if d in t.columns:
            t["% " + d] = t[d] / t["Entradas"].replace(0, np.nan)
    return t.reset_index().rename(columns={"index": "Proveedor"})


def por_mes(u):
    m = u[~u["intercompania"] & ~u["cancelada"]].copy()
    t = m.groupby("mes_oc").agg(**{"OC": ("OrdenID", "count"), "OC con entrada": ("medible", "sum"),
                                   "Promedio días": ("dias", lambda s: s[m.loc[s.index, "medible"]].mean()),
                                   "Mediana días": ("dias", lambda s: s[m.loc[s.index, "medible"]].median()),
                                   "P90": ("dias", lambda s: s[m.loc[s.index, "medible"]].quantile(0.9))}).reset_index().rename(columns={"mes_oc": "Mes de la OC"})
    return t


# ── el Excel ───────────────────────────────────────────────────────────────
CAB = PatternFill("solid", fgColor="1F3A5F")
BORDE = Border(bottom=Side(style="thin", color="C9CED6"))
FORMATOS = {"%": "0%", "Promedio": "0.0", "Mediana": "0.0", "P25": "0.0", "P75": "0.0", "P90": "0.0", "Desviación": "0.0", "Tendencia": "+0.0;-0.0;0.0",
            "Entregas por OC": "0.00", "Mínimo": "0", "Máximo": "0", "Neto": "#,##0.00", "días": "0.0", "Días": "0.0"}


def formato_de(col):
    if col.startswith("%"):
        return "0%"
    for k, f in FORMATOS.items():
        if k in col:
            return f
    return None


def escribir_tabla(ws, df, fila=1, titulo=None, nota=None, anchos=None, congelar=True):
    if titulo:
        ws.cell(row=fila, column=1, value=titulo).font = Font(name=FUENTE, size=13, bold=True)
        fila += 1
    if nota:
        c = ws.cell(row=fila, column=1, value=nota)
        c.font = Font(name=FUENTE, size=9, italic=True, color="555555")
        fila += 1
    for j, col in enumerate(df.columns, 1):
        c = ws.cell(row=fila, column=j, value=str(col))
        c.font = Font(name=FUENTE, bold=True, color="FFFFFF")
        c.fill = CAB
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[fila].height = 42
    for i, (_, r) in enumerate(df.iterrows(), fila + 1):
        for j, col in enumerate(df.columns, 1):
            v = r[col]
            if isinstance(v, (pd.Timestamp, datetime)):
                v = None if pd.isna(v) else v.to_pydatetime() if isinstance(v, pd.Timestamp) else v
            elif isinstance(v, (np.floating, float)):
                v = None if (v is None or np.isnan(v)) else float(v)
            elif isinstance(v, (np.integer,)):
                v = int(v)
            elif isinstance(v, (np.bool_, bool)):
                v = "sí" if v else "no"
            elif v is pd.NaT or (isinstance(v, float) and np.isnan(v)):
                v = None
            c = ws.cell(row=i, column=j, value=v)
            c.font = Font(name=FUENTE, size=10)
            c.border = BORDE
            f = formato_de(str(col))
            if isinstance(v, datetime):
                c.number_format = "dd/mm/yyyy"
            elif f and isinstance(v, (int, float)):
                c.number_format = f
    for j, col in enumerate(df.columns, 1):
        ancho = (anchos or {}).get(str(col)) or min(34, max(10, len(str(col)) * 0.9, *(len(str(x)) * 0.8 for x in df[col].head(60).tolist())))
        ws.column_dimensions[get_column_letter(j)].width = ancho
    if congelar:
        ws.freeze_panes = ws.cell(row=fila + 1, column=2)
    ws.auto_filter.ref = "A%d:%s%d" % (fila, get_column_letter(len(df.columns)), fila + len(df))
    return fila + len(df) + 2


def escribir_resumen(ws, textos):
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 90
    fila = 1
    for a, b in textos:
        ca = ws.cell(row=fila, column=1, value=a)
        cb = ws.cell(row=fila, column=2, value=b)
        if b is None:
            ca.font = Font(name=FUENTE, size=13 if fila == 1 else 11, bold=True)
        else:
            ca.font = Font(name=FUENTE, size=10, bold=True)
            cb.font = Font(name=FUENTE, size=10)
            cb.alignment = Alignment(wrap_text=True, vertical="top")
        fila += 1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--desde", default="20241101", help="fecha de la OC desde la que se mide, YYYYMMDD")
    a = p.parse_args()
    hoy = date.today()
    desde_txt = "%s/%s/%s" % (a.desde[6:8], a.desde[4:6], a.desde[:4])
    print("leyendo el SIC (solo lectura) desde", desde_txt)
    oc, rec = leer(sic.DPE, a.desde)
    u = medir(oc, rec, hoy)
    tabla = por_proveedor(u, hoy)
    tabla_suc = por_proveedor(u, hoy, con_sucursal=True)
    dow = por_dia_semana(u)
    meses = por_mes(u)
    ocx, recx = leer(sic.OPT, a.desde)
    ux = medir(ocx, recx, hoy)
    tabla_opt = por_proveedor(ux, hoy) if len(ux) else pd.DataFrame()

    med = u[u["medible"]]
    inter = u[u["intercompania"]].groupby("Proveedor").size().to_dict()
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen"
    d = med["dias"]
    escribir_resumen(ws, [
        ("Tiempo de la orden de compra a la entrada en el ERP, por proveedor", None),
        ("Generado", "%s con planificacion/etapa-03/tiempos_oc_erp.py; el SIC se leyó solo con SELECT" % hoy.strftime("%d/%m/%Y")),
        ("Ventana", "OC de D Plásticos Edison (sucursales 101, 202, 203) con fecha desde el %s" % desde_txt),
        ("Inicio", "la fecha de la cabecera de la OC (TsupOrdenesCompras.Fecha)"),
        ("Entrada en el ERP", "la primera recepción de compra del SIC (TsupRecepcionMercancias) cuya OrdenID es la OC, en estado Completa; las «Transito» no han entrado y se cuentan aparte"),
        ("Días", "calendario entre el inicio y la primera entrada; «hábiles» cuenta lunes a viernes, sin feriados"),
        ("Fuera del cálculo", "OC canceladas (%d); proveedores intercompañía, que son traspasos en papel: %s; entradas fechadas antes que su OC (%d), que se listan en Detalle OC como «entrada antes de la OC (fuera)»"
         % (int(u["cancelada"].sum()), ", ".join("%s (%d OC)" % kv for kv in inter.items()) or "ninguno", int(u["imposible"].sum()))),
        ("", None),
        ("Universo", None),
        ("OC leídas", int(len(u))),
        ("OC medibles (con entrada en el ERP)", int(len(med))),
        ("OC sin entrada todavía", int((u["situacion"] == "sin entrada en el ERP").sum())),
        ("OC en tránsito", int((u["situacion"] == "en tránsito").sum())),
        ("Proveedores con OC", int(u.loc[~u["intercompania"] & ~u["cancelada"], "Proveedor"].nunique())),
        ("Proveedores con muestra suficiente (5 OC o más con entrada)", int((tabla["Muestra"] == "ok").sum())),
        ("", None),
        ("Todos los proveedores juntos", None),
        ("Promedio de días OC → entrada", round(float(d.mean()), 1)),
        ("Mediana", float(d.median())),
        ("P25 · P75 · P90", "%.0f · %.0f · %.0f" % (d.quantile(0.25), d.quantile(0.75), d.quantile(0.9))),
        ("Promedio de días hábiles", round(float(med["dias_habiles"].mean()), 1)),
        ("% de OC con más de una entrega", "%d%%" % round(100 * (med["entregas"] > 1).mean())),
        ("% de OC que entran el mismo día de la OC", "%d%% (en 3 días o menos: %d%%)" % (round(100 * (d == 0).mean()), round(100 * (d <= 3).mean()))),
        ("Fecha prometida de la OC (FechaEntrega)", "en el %d%% de las OC es igual a la fecha de la OC: el SIC la rellena sola y no sirve como promesa de entrega; va en Detalle OC solo como dato"
         % round(100 * (u["FechaEntrega"] == u["Fecha"]).mean())),
        ("", None),
        ("Cómo leerlo para las citas", None),
        ("La OC no anuncia la llegada", "más de la mitad de las OC entran el mismo día en que se hacen: Compras registra la OC cuando el camión ya llegó o está por llegar. Para la mayoría de los proveedores la fecha de la OC no sirve para fijar una cita; sí sirven el día de semana en que suelen entrar y los pocos proveedores con plazo real (mediana de días mayor que 0)"),
        ("Promedio vs mediana", "el promedio lo estiran las OC que tardan semanas; para dar una cita conviene la mediana y el tramo P25–P75 (la mitad central de las entregas) y vigilar el P90"),
        ("Muestra", "con menos de 5 OC con entrada el número no es confiable; esos proveedores aparecen marcados"),
        ("Día de semana", "la hoja «Día de semana» dice qué día entra cada proveedor con más frecuencia: es el punto de partida para proponer su cita"),
        ("Tendencia", "mediana de los últimos 6 meses menos la de los 6 anteriores: positivo = se está tardando más"),
        ("Valores", "las hojas no llevan fórmulas: los números los calcula el script a partir de la hoja Detalle OC, que trae todas las OC una por una para rehacer cualquier cifra"),
    ])
    anchos = {"Proveedor": 34, "Día de entrada más frecuente": 22, "Muestra": 26, "Tendencia (mediana últimos 6 m − 6 m previos)": 16}
    escribir_tabla(wb.create_sheet("Por proveedor"), tabla, titulo="Por proveedor · OC de D Plásticos Edison desde el %s" % desde_txt,
                   nota="Días calendario de la fecha de la OC a la primera entrada en el ERP. Ordenado por OC con entrada.", anchos=anchos)
    escribir_tabla(wb.create_sheet("Por proveedor y sucursal"), tabla_suc, titulo="Por proveedor y sucursal de la OC", anchos=anchos)
    escribir_tabla(wb.create_sheet("Día de semana"), dow, titulo="Día de la semana en que entra la mercancía (primera entrada de cada OC)",
                   nota="La fila TODOS suma todos los proveedores. Los porcentajes son sobre las entradas del proveedor.", anchos={"Proveedor": 34})
    escribir_tabla(wb.create_sheet("Por mes"), meses, titulo="Por mes de la OC", nota="Cuántas OC se hicieron cada mes, cuántas ya entraron y cuánto tardaron.")
    cols = ["OrdenID", "Fecha", "Proveedor", "ProveedorID", "SucursalID", "Estado", "FechaEntrega", "Neto", "Registros", "Cantidades", "situacion",
            "primera_entrada", "ultima_entrada", "entregas", "en_transito", "dias", "dias_habiles", "dias_hasta_ultima", "desvio_promesa", "dia_semana", "dias_abierta", "neto_recibido"]
    det = u[cols].rename(columns={"Fecha": "Fecha OC", "SucursalID": "Sucursal", "FechaEntrega": "Fecha prometida", "Neto": "Neto OC", "situacion": "Situación",
                                  "primera_entrada": "Primera entrada ERP", "ultima_entrada": "Última entrada ERP", "entregas": "Entregas", "en_transito": "En tránsito",
                                  "dias": "Días OC → entrada", "dias_habiles": "Días hábiles", "dias_hasta_ultima": "Días hasta la última", "desvio_promesa": "Desvío vs prometida (días)",
                                  "dia_semana": "Día de semana de la entrada", "dias_abierta": "Días abierta (sin entrada)", "neto_recibido": "Neto recibido"})
    escribir_tabla(wb.create_sheet("Detalle OC"), det.sort_values(["Proveedor", "Fecha OC"]), titulo="Todas las OC de la ventana, una por fila", anchos={"Proveedor": 34, "Situación": 30})
    if len(tabla_opt):
        escribir_tabla(wb.create_sheet("Optimar"), tabla_opt, titulo="Optimar (dbSICOptimar, almacén 102): la misma medida, aparte",
                       nota="Optimar quedó fuera de las citas del 101 por decisión del 13/10; se incluye solo como referencia.", anchos=anchos)
    wb.save(SALIDA)
    print("Excel:", SALIDA)
    print("OC leídas %d · medibles %d · sin entrada %d · en tránsito %d · imposibles %d · intercompañía %s"
          % (len(u), len(med), (u["situacion"] == "sin entrada en el ERP").sum(), (u["situacion"] == "en tránsito").sum(), u["imposible"].sum(), inter))
    print("Todos: promedio %.1f · mediana %.0f · P25 %.0f · P75 %.0f · P90 %.0f · hábiles %.1f" % (d.mean(), d.median(), d.quantile(0.25), d.quantile(0.75), d.quantile(0.9), med["dias_habiles"].mean()))
    print(tabla.head(15)[["Proveedor", "OC con entrada en el ERP", "OC sin entrada (abiertas)", "Promedio días", "Mediana días", "P25", "P75", "P90", "% OC con más de una entrega", "Día de entrada más frecuente", "Muestra"]].to_string(index=False))


if __name__ == "__main__":
    main()
