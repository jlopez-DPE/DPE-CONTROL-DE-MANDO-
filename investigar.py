# -*- coding: utf-8 -*-
"""
investigar.py - Investiga una lista de discrepancias y produce el informe.

    python investigar.py data/input/discrepancias.csv --fecha 2026-08-26

El motor no corre solo ni todos los dias. Corre cuando hay una diferencia que
investigar, con el archivo que el analista acaba de exportar del WMS. Todo lo
demas -nombres, familias, unidades, costos- se resuelve contra el ERP.

QUE HACE

    1. Lee el archivo y avisa de lo que huele mal antes de analizar nada.
    2. Agrupa por la clase del catalogo del ERP, o por la columna FAMILIA
       del archivo si viene, que es mas fina que el catalogo.
    3. Corre las cinco capas sobre cada familia.
    4. Escribe el informe y resume en consola lo que sobrevivio.

LOS AVISOS SE MIRAN ANTES QUE EL RESULTADO

    Un codigo truncado no da error: devuelve un analisis vacio que parece
    correcto. Por eso los avisos de lectura salen primero y en su propio
    bloque, no mezclados con las cifras.
"""
import argparse
import io
import os
import sys
import warnings
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
warnings.filterwarnings("ignore")

sys.path.insert(0, str(Path(__file__).parent))
from src import ajustes, conteo, hipotesis, publicar, redactor, sic, verificador

DESDE_POR_DEFECTO = "2026-01-01"


def investigar(datos, fecha_conteo, almacenes, desde):
    """Corre la cadena por familia. Devuelve (secciones, resumen, totales)."""
    secciones, resumen = [], []
    dif_total = val_total = 0.0
    filas_balance = []

    for i, (familia, g) in enumerate(datos.groupby("familia"), start=1):
        arts = list(g.ArticuloID)
        difs = dict(zip(g.ArticuloID, g.diferencia))
        vals = dict(zip(g.ArticuloID, g.impacto.fillna(0)))
        nombres = dict(zip(g.ArticuloID, g.nombre.fillna(g.ArticuloID)))

        A = ajustes.cargar(desde, fecha_conteo, articulos=arts, almacenes=almacenes)
        pruebas = ajustes.evidencia_ajustes(A)["pruebas"]
        exps = [hipotesis.expediente(a, A, pruebas, difs[a]) for a in arts]
        vs = verificador.verificar_todos(exps, A, fecha_conteo=fecha_conteo)
        for v in vs:
            v["nombre"] = nombres[v["articulo"]]
            v["diferencia"] = difs[v["articulo"]]

        unidad = g.unidad.mode().iloc[0] if "unidad" in g and len(g.unidad.mode()) else "unidades"
        titulo = familia
        est, _ = redactor.estatus_familia(vs)
        secciones.append(redactor.seccion_familia(
            titulo, vs, difs, vals, unidad, numero=f"3.{i}"))
        filas_balance.append([titulo, str(len(arts)),
                              redactor.cantidad(sum(difs.values())),
                              redactor.rd(sum(vals.values())), est])
        dif_total += sum(difs.values())
        val_total += sum(vals.values())
        resumen.append((titulo, vs, est))

    return secciones, resumen, filas_balance, dif_total, val_total


def main():
    p = argparse.ArgumentParser(description="Investiga una lista de discrepancias.")
    p.add_argument("archivo", help="CSV o Excel exportado del WMS")
    p.add_argument("--fecha", required=True, help="fecha del conteo, AAAA-MM-DD")
    p.add_argument("--almacen", default="101,102",
                   help="almacenes a mirar, separados por coma (por defecto 101,102)")
    p.add_argument("--desde", default=DESDE_POR_DEFECTO,
                   help="desde cuando buscar ajustes (por defecto 2026-01-01)")
    p.add_argument("--hoja", default=0, help="hoja del Excel, si aplica")
    p.add_argument("--salida", default=None, help="ruta del informe HTML")
    p.add_argument("--decimales", type=float, default=1.0,
                   help="diferencias menores a esto se marcan no materiales")
    p.add_argument("--carpeta-tablero", default="data/salida",
                   help="donde dejar los CSV del tablero. Apuntarlo a la "
                        "carpeta de Drive para escritorio cierra el ciclo solo")
    p.add_argument("--publicar", action="store_true",
                   help="ademas de los CSV, enviar a la hoja del tablero "
                        "(requiere TABLERO_URL y TABLERO_TOKEN en el .env)")
    args = p.parse_args()

    pedidos = [int(a) for a in str(args.almacen).split(",") if a.strip()]
    # ajustes.cargar los completa de todas formas; se hace aqui tambien para
    # que el encabezado no anuncie un alcance distinto del que se consulta.
    almacenes, sumados = ajustes.expandir_almacenes(pedidos)
    datos, avisos = conteo.desde_archivo(args.archivo, args.hoja, args.decimales)

    print("=" * 78)
    print(f"  DISCREPANCIAS DE {Path(args.archivo).name}")
    print("=" * 78)
    print(f"  {len(datos)} referencias leidas, {int(datos.material.sum())} materiales "
          f"(diferencia >= {args.decimales})")
    print(f"  {datos.familia.nunique()} familias, almacenes {almacenes}, "
          f"conteo del {args.fecha}")
    if sumados:
        print(f"  Se agrega el {', '.join(str(a) for a in sumados)}: es el mismo "
              f"almacen fisico que el {', '.join(str(a) for a in pedidos)}")
    if avisos:
        print("\n  AVISOS DE LECTURA - mirar antes que el resultado:")
        for a in avisos:
            print(f"     · {a}")

    materiales = datos[datos.material]
    if materiales.empty:
        print("\n  Ninguna diferencia material. No hay nada que investigar.")
        return

    secciones, resumen, balance, dif_total, val_total = investigar(
        materiales, args.fecha, almacenes, args.desde)

    confirmadas = [v for _, vs, _ in resumen for v in vs
                   if v["veredicto"] == "CONFIRMADA"]
    vc = sum(float(materiales.set_index("ArticuloID").impacto.get(v["articulo"], 0) or 0)
             for v in confirmadas)
    tabla_balance = redactor.tabla(
        ["Familia", "Items", "Diferencia", "Valor", "Estatus"], balance,
        ["TOTAL", str(len(materiales)), redactor.cantidad(dif_total),
         redactor.rd(val_total), ""], numericas={1, 2, 3})

    html = redactor.documento(
        f"Informe de discrepancias · Conteo del {args.fecha}",
        f"Archivo <b>{Path(args.archivo).name}</b> · almacenes "
        f"{', '.join(str(a) for a in almacenes)}<br>"
        f"Ajustes revisados desde el {args.desde}, contra el kardex del SIC.",
        [("Diferencia neta del conteo", val_total),
         (f"Valor con causa verificada ({len(confirmadas)} de {len(materiales)})", vc)],
        tabla_balance, secciones)

    salida = Path(args.salida or (Path("data") / f"informe_{args.fecha}.html"))
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(html, encoding="utf-8")

    print(f"\n  {redactor.rd(val_total)} neto · "
          f"{len(confirmadas)} hallazgos sobreviven a verificacion\n")
    for titulo, vs, est in resumen:
        conf = [v["nombre"] for v in vs if v["veredicto"] == "CONFIRMADA"]
        print(f"  {titulo:<26}{est:<24}"
              f"{', '.join(conf) if conf else 'ninguna confirmada'}")
    print(f"\n  informe: {salida}")

    # Los CSV se escriben siempre, se publique o no: son lo que dice que se
    # publico, aunque manana alguien edite la hoja a mano.
    datos_por_art = materiales.set_index("ArticuloID").to_dict("index")
    # Los documentos que existen y no contabilizaron son un indicador
    # permanente, no un hallazgo de este conteo: hoy son RD$ 4.7 millones y
    # no aparecen en ningun reporte del ERP.
    try:
        abiertas = sic.transacciones_sin_contabilizar(desde=args.desde)
    except Exception:
        abiertas = None
    url = os.getenv("TABLERO_URL") if args.publicar else None
    token = os.getenv("TABLERO_TOKEN") if args.publicar else None
    try:
        _, archivos, envio = publicar.publicar(
            resumen, datos_por_art, args.fecha, url=url, token=token,
            carpeta=getattr(args, "carpeta_tablero", "data/salida"),
            abiertas=abiertas)
        for a in archivos:
            print(f"  tablero: {a}")
        if args.publicar and not (url and token):
            print("  aviso:   falta TABLERO_URL o TABLERO_TOKEN en el .env; "
                  "solo se escribieron los CSV")
        elif envio:
            print(f"  enviado: {envio.get('mensaje')} · {envio.get('filas', {})}")
    except Exception as e:
        # Una publicacion fallida no invalida el analisis: el informe HTML ya
        # esta escrito y las cifras son las mismas.
        print(f"  ERROR al publicar: {e}")


if __name__ == "__main__":
    main()
