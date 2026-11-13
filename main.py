# -*- coding: utf-8 -*-
"""
main.py - Motor de Investigacion de Inventario | FASE 1

Pipeline:
  1. Leer el export del WMS
  2. Marcar calidad de dato (nada se borra)
  3. Reconstruir las cadenas de recuento y etiquetarlas
  4. Perfilar cada producto, normalizado por exposicion
  5. Calcular los dos riesgos: inventario y medicion
  6. Detectar patrones con control de falsos positivos
  7. Priorizar los conteos de manana, con cuota aleatoria
  8. Sincronizar los expedientes de investigacion
  9. Cruzar con el ERP: kardex, integridad del saldo y traslados
 10. Reconstruir el almacen analitico, el tablero y el Excel

Uso:
    python main.py                       # toma el export mas reciente
    python main.py ruta/al/export.xlsx
"""
import io
import sys
import traceback
from datetime import datetime
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd

import config
from src import (extract, quality, recuentos, perfil, scoring, patrones,
                 almacen, export, tablero, expedientes, causas,
                 causas_sic, consola, homologacion, integridad, kardex_cache,
                 traslados, sic, wms)


def _rd_(v):
    """RD$ compacto: millones cuando el numero lo pide."""
    try:
        f = float(v)
        return f"RD$ {f/1e6:,.2f}M" if abs(f) >= 1e6 else f"RD$ {f:,.0f}"
    except (TypeError, ValueError):
        return "—"


def log(paso, msg=""):
    print(f"[{paso}] {msg}", flush=True)


def main(ruta_export=None):
    t0 = datetime.now()
    print("=" * 68)
    print("  MOTOR DE INVESTIGACION DE INVENTARIO  -  Fase 1")
    print("=" * 68)

    # ---------- 1. Extraer ----------
    log("1/8", "Leyendo export del WMS...")
    d = extract.leer(ruta_export)
    H_raw, D_raw, P = d["conteos"], d["detalle"], d["productos"]
    if d.get("_conteos_duplicados"):
        log("1/8", f"AVISO: {len(d['_conteos_duplicados'])} ConteoID duplicados "
                   f"(colision de IDs en ciclicos): {d['_conteos_duplicados']}")
    if d.get("_articulos_truncados"):
        log("1/8", f"AVISO: {len(d['_articulos_truncados'])} codigos con largo "
                   f"inesperado (ceros perdidos?): {d['_articulos_truncados'][:5]}")
    log("1/8", f"{d['_archivo'].name}: {len(H_raw)} conteos, "
               f"{len(D_raw)} lineas, {len(P)} productos")

    # ---------- 2. Calidad ----------
    log("2/8", "Marcando calidad de dato...")
    D = quality.marcar(D_raw)
    tabla_calidad = quality.resumen(D, d.get("_conteos_duplicados"))
    log("2/8", f"aptas para cantidad: {int(D.apto_cantidad.sum())} / {len(D)} "
               f"({D.apto_cantidad.mean()*100:.1f}%)")

    # ---------- 3. Recuentos ----------
    log("3/8", "Reconstruyendo cadenas de recuento...")
    H = recuentos.construir_cadenas(H_raw)
    DL = extract.unir_detalle_cabecera(D, H)
    DL = DL.merge(H[["ConteoID", "cadena_raiz", "profundidad"]], on="ConteoID", how="left")

    V = recuentos.verificar(DL, H)
    tabla_verif, tasa_global = recuentos.resumen_global(V)
    log("3/8", f"{int(H.es_recuento.sum())} recuentos, "
               f"{int(V.evaluable.sum()) if not V.empty else 0} pares evaluables, "
               f"tasa de confirmacion {tasa_global*100:.1f}%")

    perfil_verif = recuentos.perfil_verificacion(V, tasa_global)

    # ---------- 4. Perfil ----------
    log("4/8", "Perfilando productos...")
    PR = perfil.construir(DL, P, perfil_verif)
    tabla_cobertura = perfil.cobertura(PR, P)
    log("4/8", f"{len(PR)} productos con historial; "
               f"{int(PR.n_suficiente.sum())} aptos para ranking "
               f"(>= {config.MIN_CONTEOS_RANKING} conteos)")

    # ---------- 5. Scoring ----------
    log("5/8", "Calculando los dos riesgos...")
    PR = scoring.calcular(PR, tasa_global)
    rk_inv = scoring.ranking_inventario(PR)
    rk_med = scoring.ranking_medicion(PR)
    tabla_pareto = scoring.pareto(PR)
    reparto = PR.clasificacion.value_counts().rename_axis("Clasificacion").reset_index(name="Productos")
    log("5/8", f"investigar inventario: "
               f"{int((PR.clasificacion == 'INVESTIGAR inventario').sum())} | "
               f"corregir conteo: {int((PR.clasificacion == 'CORREGIR conteo').sum())}")

    # ---------- 6. Patrones ----------
    log("6/8", "Buscando patrones...")
    PAT = patrones.detectar(DL, P)
    REI = patrones.reincidentes(PR)
    n_sig = int(PAT.significativo.sum()) if not PAT.empty else 0
    log("6/8", f"{n_sig} subgrupos significativos de {len(PAT)} evaluados; "
               f"{len(REI)} productos con falla del 100%")

    # ---------- 7. Priorizacion ----------
    log("7/8", "Priorizando conteos...")
    PRI = scoring.priorizar_conteos(PR)
    log("7/8", f"{len(PRI)} productos propuestos "
               f"({config.CUOTA_ALEATORIA*100:.0f}% por cuota aleatoria)")

    # ---------- 8. Expedientes ----------
    log("8/9", "Sincronizando expedientes...")
    previos = expedientes.cargar()
    EXP = expedientes.sincronizar(PR, DL, previos)
    ruta_exp = expedientes.guardar(EXP)
    cartera = expedientes.resumen_cartera(EXP)
    tabla_causas, _ = causas.analizar(EXP.ArticuloID.tolist(), DL, PR) if not EXP.empty         else (pd.DataFrame(), {})
    efic_res, efic_det = expedientes.eficacia_ajustes(H, DL)
    abiertos = int(EXP.estado.isin(config.ESTADOS_ABIERTOS).sum()) if not EXP.empty else 0
    nuevos = int((EXP.corridas_en_lista == 1).sum()) if not EXP.empty else 0
    log("8/9", f"{len(EXP)} expedientes ({nuevos} nuevos, {abiertos} abiertos); "
               f"conserva {len(previos)} previos")
    if not efic_res.empty:
        log("8/9", f"seguimiento de ajustes: {efic_res.iloc[1]['%']}% de los productos "
                   f"ajustados volvio a fallar")

    # ---------- 8.5. Homologacion: quien es dependiente segun cada sistema ----
    # Va antes del cruce porque decide contra que codigo se consulta el kardex.
    HOM = pd.DataFrame()
    try:
        HOM = homologacion.contraste_con_wms(P)
        alto = HOM[HOM.riesgo.str.startswith("alto")] if len(HOM) else HOM
        if len(alto):
            log("8/9", f"homologacion: {len(alto)} articulo(s) que el WMS tiene "
                       f"como master y el ERP como dependiente. Contarlos cruza "
                       f"contra el codigo equivocado y devuelve menos "
                       f"movimientos de los que hay, sin dar error.")
        elif len(HOM):
            log("8/9", f"homologacion: {len(HOM)} desacuerdos WMS/ERP, ninguno "
                       f"de riesgo alto")
        if homologacion.ATENCION_AUTOREFERENCIAS:
            log("8/9", f"homologacion: {len(homologacion.ATENCION_AUTOREFERENCIAS)} "
                       f"auto-referencias neutralizadas en el catalogo del ERP "
                       f"({', '.join(homologacion.ATENCION_AUTOREFERENCIAS)}); su "
                       f"factor se forzo a 1 y su cantidad no se convirtio")
    except homologacion.CicloDeHomologacion as e:
        log("8/9", f"homologacion: NO se pudo resolver el arbol. {str(e)[:120]}")
    except Exception as e:
        log("8/9", f"homologacion: no se pudo contrastar ({str(e)[:70]})")

    # ---------- 9. Cruce con el ERP ----------
    log("9/10", "Cruzando con SIC...")
    K = kardex_cache.leer()
    inestables, tabla_causas, HUERF, DEMOR, integ = {}, pd.DataFrame(), \
        pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    CRUCES = pd.DataFrame(columns=traslados.COLUMNAS_CRUCE)
    CONTRA = pd.DataFrame()
    if K.empty:
        log("9/10", "sin kardex cacheado; se omite el cruce. "
                    "Para habilitarlo: python cargar_kardex.py")
    else:
        arts = EXP.ArticuloID.astype(str).tolist() if not EXP.empty else []
        DLx = DL[DL.ArticuloID.isin(arts)]
        integ = integridad.entre_conteos(DLx)
        inestables = causas_sic.productos_inestables(integ)
        log("9/10", f"kardex: {len(K):,} movimientos | "
                    f"{len(inestables)} productos con snapshot inestable")
        pidx = PR.set_index(PR.ArticuloID.astype(str))
        filas = []
        for a in arts:
            pf = pidx.loc[a] if a in pidx.index else None
            if isinstance(pf, pd.DataFrame):
                pf = pf.iloc[0]
            if pf is None:
                continue
            exp = causas_sic.expediente(a, DL, pf, K, inestables)
            top = exp["hipotesis"][0]
            filas.append({"Codigo": a, "Producto": exp["Producto"],
                          "Causa probable": top["causa"],
                          "Confianza": top["confianza"],
                          "Evidencias": top.get("apoyos", 1),
                          "Accion": causas.ACCION_POR_CAUSA.get(
                              top["causa"], "F - Diferencia no explicada"),
                          "Otras hipotesis": " · ".join(
                              h["causa"] for h in exp["hipotesis"][1:3])})
        tabla_causas = pd.DataFrame(filas)

    try:
        T = traslados.traer(desde=H.FechaCreacion.min())
        _, HUERF, DEMOR, CRUCES = traslados.conciliar(T)
        MOVH = traslados.por_movimiento(HUERF)
        log("9/10", f"traslados: {len(T):,} lineas | {len(MOVH)} movimientos "
                    f"huerfanos por RD$ {HUERF.Valor.sum():,.0f}"
                    if not HUERF.empty else "traslados: todo cuadra")
        if len(CRUCES):
            log("9/10", f"traslados: {CRUCES.traslado.nunique()} con contraparte "
                        f"pero mal recibidos, residuo RD$ "
                        f"{CRUCES.valor_residuo.sum():,.0f} - no son huerfanos")
        # El kardex no ve un documento que quedo abierto: no genera renglones.
        # Sin esta pasada, "no existe contrapartida" se publica sobre casos
        # donde la contrapartida existe y solo falta contabilizarla.
        CONTRA = traslados.contrapartida_abierta(HUERF)
        n_doc = int((CONTRA.lectura == "existe y no contabilizo").sum()) if len(CONTRA) else 0
        if n_doc:
            log("9/10", f"traslados: {n_doc} huerfano(s) con documento que existe "
                        f"y no contabilizo - no falta mercancia, falta cerrarlo")
    except Exception as e:
        MOVH = pd.DataFrame()
        log("9/10", f"traslados: no se pudo consultar SIC ({str(e)[:60]})")

    # ---------- 10. Persistir y exportar ----------
    log("10/10", "Reconstruyendo almacen analitico...")
    ruta_db = almacen.reconstruir({
        "fact_conteo": H,
        "fact_linea": DL,
        "dim_producto": P,
        "verificacion": V,
        "perfil_producto": PR,
        "patrones": PAT,
        "expediente": EXP,
        "causa_probable": tabla_causas,
        "traslado_huerfano": HUERF,
        "traslado_mal_recibido": CRUCES,
        "traslado_contrapartida": CONTRA,
        "integridad": integ,
    })

    eri = quality.eri_por_tolerancia(D)
    base_valor = DL[DL.apto_valor]
    disc = base_valor[~quality.es_exacta(base_valor)]
    ciclico = DL[(DL.TipoOrigen == "Ciclico") & DL.apto_valor]
    ciclico_disc = ciclico[~quality.es_exacta(ciclico)]

    meta = {
        "Generado": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "Export de origen": d["_archivo"].name,
        "Conteos": len(H),
        "Lineas de detalle": len(D),
        "Lineas aptas (cantidad)": int(D.apto_cantidad.sum()),
        "Lineas aptas (valor)": int(D.apto_valor.sum()),
        "Productos en catalogo": len(P),
        "Periodo": f"{H.FechaCreacion.min():%Y-%m-%d} a {H.FechaCreacion.max():%Y-%m-%d}",
        "ERI (tolerancia 0)": f"{eri.iloc[0]['ERI %']}%",
        "Tasa de confirmacion en recuento": f"{tasa_global*100:.1f}%",
        "Valor absoluto en discrepancia": f"RD$ {disc.ValorDif.abs().sum():,.0f}",
        "Valor NETO (base limpia)": f"RD$ {disc.ValorDif.sum():,.0f}",
        "Valor NETO solo ciclico": f"RD$ {ciclico_disc.ValorDif.sum():,.0f}",
        "-- Parametros --": "",
        "Tolerancia (unidades)": config.TOLERANCIA_UNIDADES,
        "Minimo conteos para ranking": config.MIN_CONTEOS_RANKING,
        "Suavizado bayesiano K": config.SUAVIZADO_K,
        "Cuota aleatoria": f"{config.CUOTA_ALEATORIA*100:.0f}%",
        "Movimientos kardex": f"{len(K):,}" if not K.empty else "sin cargar",
        "Base de datos": str(ruta_db),
    }

    # --- Tablero gerencial: el dinero, separado por tipo de problema ---
    ciclico_neto = float(ciclico_disc.ValorDif.sum())
    val_huerf = float(HUERF.Valor.sum()) if not HUERF.empty else 0.0
    n_inest = len(inestables)
    val_inest = 0.0
    if n_inest and not PR.empty:
        val_inest = float(PR[PR.ArticuloID.astype(str).isin(inestables)]
                          .valor_abs.sum())

    dinero = [
        {"etiqueta": "Faltante real de inventario",
         "valor": _rd_(abs(ciclico_neto)), "tono": "rojo",
         "nota": "Medido solo en conteo cíclico, que es la comparación limpia "
                 "de físico contra sistema."},
        {"etiqueta": "Traslados sin contraparte",
         "valor": _rd_(val_huerf), "tono": "rojo",
         "nota": f"{len(MOVH) if not MOVH.empty else 0} movimientos en que falta "
                 f"la salida o la entrada. No es pérdida: es registro."},
        {"etiqueta": "Diferencias de fiabilidad dudosa",
         "valor": f"{n_inest} productos", "tono": "azul",
         "nota": f"Su existencia de sistema se capturó mal en el momento del conteo. "
                 f"Acumulan {_rd_(val_inest)} en diferencias reportadas, y una parte "
                 f"—que no se puede separar todavía— nunca fue real."},
    ]

    acciones = []
    if not MOVH.empty:
        top = MOVH.iloc[0]
        acciones.append({
            "titulo": "Conciliar los traslados huérfanos con Optimar",
            "valor": _rd_(val_huerf), "tono": "rojo",
            "detalle": f"El mayor es el movimiento <b>{top.MovimientoID}</b> del "
                       f"{top.Fecha:%d/%m/%Y}: {top.unidades:,.0f} unidades entraron "
                       f"al almacén {int(top.AlmacenID)} sin que salieran de ningún "
                       f"lado, por {_rd_(top.valor)}. Son "
                       f"{len(MOVH)} movimientos: se revisan a mano en una tarde."})
    if n_inest:
        acciones.append({
            "titulo": "Sacar de la cola de investigación los casos con dato falso",
            "valor": f"{n_inest} productos", "tono": "azul",
            "detalle": "Su existencia de sistema se capturó mal en el momento del "
                       "conteo, así que la diferencia nunca existió. Investigarlos "
                       "es tiempo perdido hasta que se corrija la captura."})
    n_inv = int((PR.clasificacion == "INVESTIGAR inventario").sum())
    n_med = int((PR.clasificacion == "CORREGIR conteo").sum())
    if n_inv:
        acciones.append({
            "titulo": "Investigar los productos con diferencia confirmada",
            "valor": f"{n_inv} productos", "tono": "gris",
            "detalle": "Su diferencia se repite al recontar, así que es real y hay "
                       "algo operativo que explicar."})
    if n_med:
        acciones.append({
            "titulo": "Corregir cómo se cuentan estos productos",
            "valor": f"{n_med} productos", "tono": "gris",
            "detalle": "Dan diferencia una y otra vez, pero no se reproduce al "
                       "recontar. El problema es la medición, no el inventario."})
    if not efic_res.empty:
        pct = efic_res.iloc[1]["%"]
        acciones.append({
            "titulo": "Revisar la política de ajustes",
            "valor": f"{pct}% reincide", "tono": "rojo",
            "detalle": f"De cada 100 productos ajustados, {pct:.0f} vuelven a dar "
                       f"diferencia en el <b>siguiente</b> conteo. El ajuste corrige "
                       f"el número; no corrige lo que lo causa."})

    tablas = (tablero.tabla_traslados(MOVH, CONTRA)
              + tablero.tabla_cruces(CRUCES)
              + tablero.tabla_causas(tabla_causas)
              + "<section><span class=\"eyebrow\">Productos</span>"
              + tablero.tabla_top(export.legible(rk_inv),
                                  "Diferencia confirmada",
                                  "El recuento reproduce la diferencia: es real.",
                                  "p-inv")
              + tablero.tabla_top(export.legible(rk_med),
                                  "El problema es el conteo",
                                  "Fallan siempre, pero la diferencia no se reproduce.",
                                  "p-med")
              + "</section>")

    ruta_tablero = tablero.construir(meta, dinero, acciones, tablas)

    # --- Excel: solo lo accionable. El detalle vive en la base de datos. ---
    resumen = export.portada(meta)
    ruta_xlsx = export.escribir({
        "Resumen": resumen,
        "1 Contar manana": export.legible(PRI),
        "2 Investigar": export.legible(rk_inv),
        "3 Arreglar conteo": export.legible(rk_med),
        "4 Senales del proceso": export.legible(
            PAT[PAT.significativo].drop(columns=["z"], errors="ignore")) if not PAT.empty else PAT,
        "Decidir tolerancia": eri,
        "5 Causa probable": tabla_causas,
        "6 Traslados huerfanos": MOVH,
        "7 Traslados mal recibidos": CRUCES,
        "7b Contrapartida del huerfano": CONTRA,
        "8 Traslados demorados": DEMOR,
        "9 Homologacion WMS vs ERP": HOM,
        "Integridad del saldo": integ,
        "Expedientes": export.legible(EXP),
        "Cartera de casos": cartera,
        "Sirvio el ajuste": efic_res,
        "Calidad del dato": tabla_calidad,
        "Detalle por producto": export.legible(PR.drop(
            columns=[c for c in PR.columns if c.startswith("f_")], errors="ignore")),
    })

    # --- Puente al modulo de reportes del WMS ---
    # Solo viajan las cuatro medidas que el WMS no puede calcular por si mismo.
    # Lo que ya tiene -ERI, Fuga ABC, Seguimiento, Reconciliacion- no se
    # republica: duplicar un numero es garantizar que un dia discrepen.
    try:
        ind_wms, prod_wms, uom_wms, cal_wms, rutas_wms, avisos_wms = wms.publicar(
            tasa_global, export.legible(PR), efic_res,
            export.legible(PAT) if not PAT.empty else PAT,
            export.legible(PRI), DL, tabla_verif, efic_det,
            periodo=meta.get("Periodo"))
        for a in avisos_wms:
            log("10/10", f"puente WMS - AVISO: {a}")
        log("10/10", f"puente WMS: {len(ind_wms)} indicadores, "
                     f"{len(prod_wms)} productos, {len(uom_wms)} unidades")
        rojos = int((prod_wms.nivel == "1 CRITICO").sum()) if len(prod_wms) else 0
        log("10/10", f"puente WMS: {rojos} productos en nivel critico")
    except Exception as e:
        rutas_wms = []
        log("10/10", f"puente WMS: no se pudo preparar ({str(e)[:90]})")

    print("=" * 68)
    print(f"  Tablero: {ruta_tablero}")
    print(f"  Expedientes: {ruta_exp}")
    print(f"  Excel  : {ruta_xlsx}")
    print(f"  Base   : {ruta_db}")
    for r in rutas_wms:
        print(f"  WMS    : {r}")
    print(f"  Tiempo : {(datetime.now()-t0).total_seconds():.1f}s")
    print("=" * 68)
    return ruta_tablero, ruta_xlsx


def elegir_export():
    """
    Muestra con que archivo se va a correr y deja cambiarlo.

    POR QUE ESTO NO ES UNA CORTESIA

        localizar_export() toma el ultimo POR NOMBRE, no por fecha. Con la
        convencion WMS_export_AAAA-MM-DD las dos cosas coinciden, pero un
        WMS_export_final.xlsx le gana a WMS_export_2026-09-15.xlsx -la "f"
        pesa mas que el "2"- y el barrido correria con datos viejos sin dar
        ningun error: el informe sale completo y con cifras de otro mes.

        Por eso al lado de cada nombre va su fecha de modificacion. Si el
        elegido no es el mas nuevo, se ve sin tener que saber nada de esto.

    Devuelve la ruta, o None si se cancela.
    """
    archivos = sorted(config.INPUT_DIR.glob(config.INPUT_GLOB))
    if not archivos:
        print(f"\n  No hay ningun archivo {config.INPUT_GLOB} en "
              f"{config.INPUT_DIR}.\n  Exporta la hoja del WMS a .xlsx y "
              f"dejala ahi.\n")
        return None

    porque = max(archivos, key=lambda p: p.stat().st_mtime)
    elegido = archivos[-1]
    print("=" * 68)
    print("  ANALISIS COMPLETO DEL INVENTARIO")
    print("=" * 68)
    print(f"  Archivos en {config.INPUT_DIR}:\n")
    for i, p in enumerate(archivos, 1):
        fecha = datetime.fromtimestamp(p.stat().st_mtime)
        marca = "  <-- se usara este" if p == elegido else ""
        print(f"    {i}. {p.name:<44}{fecha:%d/%m/%Y %H:%M}{marca}")
    if porque != elegido:
        print(f"\n  OJO: el mas reciente es «{porque.name}», y no es el que se "
              f"elegiria.\n  El programa ordena por nombre, no por fecha.")
    print()

    if len(archivos) == 1:
        # Cadena vacia, no None: leer() distingue "dio Enter" de "se fue",
        # y un defecto vacio no se imprime entre corchetes.
        r = consola.leer("Enter para analizar, o «salir»", "")
        return None if consola.se_va(r) else elegido
    while True:
        r = consola.leer(f"Enter para el {archivos.index(elegido) + 1}, "
                         f"un numero para otro, o «salir»", "")
        if consola.se_va(r):
            return None
        if not r:
            return elegido
        if r.isdigit() and 1 <= int(r) <= len(archivos):
            return archivos[int(r) - 1]
        print(f"      Escribe un numero del 1 al {len(archivos)}.")


if __name__ == "__main__":
    interactivo = "--elegir" in sys.argv
    argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
    try:
        if interactivo:
            ruta = elegir_export()
            if ruta is None:
                sys.exit(0)
            tablero_html, _ = main(ruta)
            print()
            if consola.si("Abrir el tablero en el navegador? (S/N)"):
                import webbrowser
                webbrowser.open(Path(tablero_html).resolve().as_uri())
        else:
            main(argumentos[0] if argumentos else None)
    except Exception as e:
        print(f"\nERROR: {e}\n")
        traceback.print_exc()
        sys.exit(1)
