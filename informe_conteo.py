# -*- coding: utf-8 -*-
"""
informe_conteo.py - Corre la cadena completa sobre un conteo y arma el informe.

    ajustes      detecta lo que paso con los documentos
    lectura      interpreta lo que escribio quien los hizo
    hipotesis    propone una causa con su contraevidencia
    verificador  intenta romperla
    redactor     escribe solo con la fuerza que sobrevivio

El conteo entra como una lista de referencias con su diferencia y su valor.
Hoy se escribe a mano porque el WMS todavia no expone sus conteos; cuando lo
haga, lo unico que cambia es de donde sale CONTEO.

CRITERIO DE ACEPTACION

    Este script existe para responder una pregunta concreta: partiendo del
    dato crudo y sin guia, la cadena llega a lo mismo que se concluyo a mano
    durante la investigacion del 26/08? Al final imprime la comparacion.
"""
import io
import sys
import warnings
from pathlib import Path

# La consola de Windows viene en cp1252 y no imprime el signo menos real que
# usa el informe. Sin esto el script muere al imprimir su propio resumen.
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
warnings.filterwarnings("ignore")

sys.path.insert(0, str(Path(__file__).parent))
from src import ajustes, hipotesis, redactor, verificador

FECHA_CONTEO = "2026-08-26"
DESDE = "2026-01-01"
ALMACENES = [101, 102]

# referencia: (nombre, diferencia, valor, familia)
CONTEO = {
    "002026010004": ("C-60C PREMIUM 24X60", -238.08, -196761, "Línea Wipes"),
    "002026020002": ("S-120C 12X120",       -201.25, -109254, "Línea Wipes"),
    "002026010002": ("S-80C 24X80",         -152.88, -111312, "Línea Wipes"),
    "002026010001": ("S-60C PREMIUM 24X60",  -47.71,  -39430, "Línea Wipes"),
    "002026020004": ("C-120C 12X120",        -39.17,  -21265, "Línea Wipes"),
    "002026020006": ("C-80C 24X80",          -13.42,   -9771, "Línea Wipes"),

    "002001010001": ("CENTURION M 10/10",         35.72,  66818, "Pañales de Adulto"),
    "002001030004": ("CENTURION XL 10/10",       -13.20, -29095, "Pañales de Adulto"),
    "002001030001": ("CENTURION L 10/10",        -10.68, -21862, "Pañales de Adulto"),
    "002001030007": ("CENTURION PULL M 10/10",    -7.40, -13424, "Pañales de Adulto"),
    "002001030008": ("CENTURION PULL L 10/10",    -3.50,  -6848, "Pañales de Adulto"),

    "002001010006": ("PULL UP #7 10X10",          41.00,  43313, "Pañales Cinturín"),
    "002001010004": ("PULL UP #6 10X10",          22.90,  22356, "Pañales Cinturín"),
    "002001010012": ("CINTURIN #3 (M)",           10.17,  14707, "Pañales Cinturín"),
    "002001010010": ("CINTURIN #2 (S)",          -24.50, -37101, "Pañales Cinturín"),
    "002001010019": ("CINTURIN #0&1 (NB)",       -16.17, -22525, "Pañales Cinturín"),
    "002001010014": ("CINTURIN #4 (L)",           -1.58,  -2473, "Pañales Cinturín"),
}
UNIDAD = {"Línea Wipes": "cajas", "Pañales de Adulto": "fardos",
          "Pañales Cinturín": "fardos"}

# Lo que se concluyo a mano durante la investigacion, para contrastar al final
ESPERADO = {
    "Línea Wipes": "1 de 6 sobrevive: S-120C. La linea reconcilia como "
                   "conjunto, no referencia por referencia.",
    # Nota corregida: la primera version decia "sin ajustes en 2026" y era
    # falso. Hay tres documentos -10102706, 10102708 y 10102800-, escritos de
    # memoria en vez de consultados.
    "Pañales de Adulto": "Tres documentos de ajuste en 2026. El grupo se "
                         "compensa entre referencias sin documento que lo "
                         "registre.",
    "Pañales Cinturín": "Ninguna sobrevive. El origen de los 31.82 fardos "
                        "no se establecio.",
}


def corre_familia(familia, refs):
    """Carga, analiza, verifica y devuelve los expedientes de una familia."""
    arts = list(refs)
    A = ajustes.cargar(DESDE, FECHA_CONTEO, articulos=arts, almacenes=ALMACENES)
    pruebas = ajustes.evidencia_ajustes(A)["pruebas"]
    exps = [hipotesis.expediente(a, A, pruebas, CONTEO[a][1]) for a in arts]
    vs = verificador.verificar_todos(exps, A, fecha_conteo=FECHA_CONTEO)
    for v in vs:
        v["nombre"] = CONTEO[v["articulo"]][0]
        v["diferencia"] = CONTEO[v["articulo"]][1]
    return A, vs


def main():
    familias, secciones, resumen = {}, [], []
    for art, (_, _, _, fam) in CONTEO.items():
        familias.setdefault(fam, []).append(art)

    dif_total = val_total = 0.0
    filas_balance = []
    for i, (fam, arts) in enumerate(familias.items(), start=1):
        A, vs = corre_familia(fam, arts)
        difs = {a: CONTEO[a][1] for a in arts}
        vals = {a: CONTEO[a][2] for a in arts}
        est, _ = redactor.estatus_familia(vs)
        secciones.append(redactor.seccion_familia(
            fam, vs, difs, vals, UNIDAD[fam], numero=f"3.{i}"))
        filas_balance.append([fam, str(len(arts)),
                              redactor.cantidad(sum(difs.values())),
                              redactor.rd(sum(vals.values())), est])
        dif_total += sum(difs.values())
        val_total += sum(vals.values())
        resumen.append((fam, vs, est))

    balance = redactor.tabla(
        ["Familia", "Items", "Diferencia", "Valor", "Estatus"], filas_balance,
        ["TOTAL", str(len(CONTEO)), redactor.cantidad(dif_total),
         redactor.rd(val_total), ""], numericas={1, 2, 3})

    confirmadas = sum(1 for _, vs, _ in resumen
                      for v in vs if v["veredicto"] == "CONFIRMADA")
    vc = sum(CONTEO[v["articulo"]][2] for _, vs, _ in resumen
             for v in vs if v["veredicto"] == "CONFIRMADA")
    html = redactor.documento(
        "Informe de discrepancias · Conteo del 26 de agosto",
        "Conteo cíclico <b>CIC-20260826-1247</b> · Recuento "
        "<b>RCT-20260826-1606-854</b><br>Generado por la cadena de análisis "
        "sobre el kardex del SIC.",
        [("Diferencia neta del conteo", val_total),
         (f"Valor con causa verificada ({confirmadas} de {len(CONTEO)})", vc)],
        balance, secciones)

    salida = Path(__file__).parent / "data" / "informe_26-08.html"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text(html, encoding="utf-8")

    print("=" * 78)
    print("  CADENA COMPLETA - CONTEO DEL 26 DE AGOSTO")
    print("=" * 78)
    print(f"  {len(CONTEO)} referencias, {len(familias)} familias, "
          f"{redactor.rd(val_total)} neto")
    print(f"  hallazgos que sobreviven a verificacion: {confirmadas}\n")
    for fam, vs, est in resumen:
        conf = [v["nombre"] for v in vs if v["veredicto"] == "CONFIRMADA"]
        print(f"  {fam:<20}{est:<24}"
              f"{'confirmadas: ' + ', '.join(conf) if conf else 'ninguna confirmada'}")
        print(f"  {'':<20}a mano: {ESPERADO[fam]}")
        print()
    print(f"  informe escrito en {salida}")


if __name__ == "__main__":
    main()
