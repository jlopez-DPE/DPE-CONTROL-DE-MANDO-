# -*- coding: utf-8 -*-
"""
investigar_producto.py - La cadena completa sobre un solo producto.

    python investigar_producto.py                      # pregunta que investigar
    python investigar_producto.py 002026020002
    python investigar_producto.py 002026020002 --diferencia -11 --fecha 2026-08-26
    python investigar_producto.py 2026020002 --informe data/producto.html
    python investigar_producto.py 2015010001 --diferencia -7.014 --almacen 202 \
           --otras "1011010003=5.982, 1011010006=0.187"
    python investigar_producto.py 1611 --diferencia 9 --almacen 202 --conteo planilla.xlsx

    O doble clic en «Investigar producto.bat», que hace lo primero.

QUE RESPONDE

    Que documentos movieron este producto, que dicen sus observaciones, que
    lee de ellas el motor, y -si se le da la diferencia de un conteo- que
    causa la explica y si esa causa sobrevive a la verificacion.

    Sin diferencia no hay veredicto, y esta bien: la pregunta "que le paso a
    este producto" no necesita un conteo. Con diferencia la pregunta pasa a
    ser "que explica ESTA diferencia", que es otra cosa y si lo necesita.

EL CRUCE DENTRO DEL CONTEO VA PRIMERO

    Si se le dan las otras diferencias del mismo conteo (--otras o --conteo),
    busca en su familia las de signo contrario: lo que le sobra a un codigo le
    falta al de al lado. Se netea el cruce y lo que queda -el residuo- es la
    diferencia real, que es la que investiga el resto de la cadena. Conteo del
    202, septiembre 2026: cinta 90X72 +5.98 y 2X70 -7.01; PVC #14 +9 y #16 -7.
    Sin esto el motor decia "no explicada" en los cuatro.

POR QUE CARGA LA FAMILIA Y NO SOLO EL PRODUCTO

    La prueba de pares desbalanceados agrupa por fecha, almacen y familia,
    porque los dos lados de un cruce casi nunca comparten articulo: sale de
    uno y entra en otro. Cargando solo el producto pedido, esa prueba no
    encuentra nada y no da ningun error -devuelve vacio, que se lee igual que
    "no hay nada que encontrar"-.

    Asi que se carga la familia entera y se analiza el producto pedido. El
    encabezado dice cuantos articulos entraron, para que se vea.

    La familia es el prefijo de seis digitos MAS la subclase del catalogo:
    los gemelos no siempre comparten prefijo (cinta 90X72 001011..., cinta 2X70
    002015...). Una subclase de mas de 60 articulos es un rubro y no entra.

LOS CEROS A LA IZQUIERDA

    Los codigos son varchar(12) y '002026020002' no es lo mismo que
    '2026020002'. Si el codigo no aparece tal cual, se prueba rellenado con
    ceros antes de decir que no existe.
"""
import argparse
import datetime
import io
import sys
import warnings
import webbrowser
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))

from src import (ajustes, consola, cruces_conteo, hipotesis, homologacion,
                 lectura, redactor, sic, verificador)

DESDE_POR_DEFECTO = "2026-01-01"
NIVEL_FAMILIA = ajustes.NIVEL_FAMILIA


def ficha(codigo):
    """Nombre, unidad y clase del producto. Resuelve los ceros a la izquierda."""
    intentos = [str(codigo).strip()]
    if len(intentos[0]) < 12:
        intentos.append(intentos[0].zfill(12))
    for c in intentos:
        if not c.isdigit():
            continue
        f = sic.consultar(f"""
            SELECT a.ArticuloID, a.Nombre, m.Nombre AS Medida, a.CostoPromedio,
                   cl.Nombre AS clase
            FROM TinvArticulos a WITH (NOLOCK)
            LEFT JOIN TinvMedidas m WITH (NOLOCK) ON m.MedidaID = a.MedidaID
            LEFT JOIN TinvClases cl WITH (NOLOCK) ON cl.ClaseID = a.ClaseID
            WHERE a.ArticuloID = '{c}'""")
        if len(f):
            r = f.iloc[0]
            # TinvMedidas trae la unidad con espacios y saltos de linea
            # pegados -"PAQUETES" con un salto detras-, que parten cada frase
            # del informe donde se imprime. split()+join los normaliza todos.
            return {"ArticuloID": str(r.ArticuloID).strip(),
                    "nombre": " ".join(str(r.Nombre or "").split()),
                    "unidad": " ".join(str(r.Medida or "unidades").split()).lower(),
                    "clase": " ".join(str(r.clase or "").split()),
                    "costo": r.CostoPromedio}
    return None


def hermanos(articulo):
    """Los articulos de la familia: prefijo mas subclase. Devuelve (lista, info)."""
    return cruces_conteo.familia(articulo)


def saldo_kardex(articulo, almacenes, hasta):
    """El saldo del kardex al cierre de un dia, desde el primer movimiento (no desde lo guardado)."""
    alm = f" AND d.AlmacenID IN ({','.join(str(int(a)) for a in almacenes)})" if almacenes else ""
    total = 0.0
    for base in (sic.DPE, sic.OPT):
        f = sic.consultar(f"""
            SELECT SUM(CASE WHEN cm.Accion = 'Entrada' THEN d.Cantidad ELSE -d.Cantidad END) AS Saldo
            FROM {base}.dbo.TinvMovimientosDetalle d WITH (NOLOCK)
            JOIN {base}.dbo.TinvClaseMovimientos cm WITH (NOLOCK) ON cm.ClaseMovimientoID = d.ClaseMovimientoID
            WHERE d.ArticuloID = '{articulo}'{alm} AND d.MODIFICADO <= '{hasta} 23:59:59'""", base)
        if len(f) and f.Saldo.iloc[0] is not None:
            total += float(f.Saldo.iloc[0])
    return round(total, 3)


def leer_conteo(texto_o_ruta):
    """Las otras lineas del conteo: codigo=dif separados por coma, o la ruta de la planilla."""
    if not texto_o_ruta:
        return []
    ruta = Path(str(texto_o_ruta).strip().strip('"'))
    if ruta.suffix.lower() in (".xlsx", ".xls", ".csv") and ruta.exists():
        from src import conteo
        d = conteo.leer(ruta)
        return [{"codigo": str(r.ArticuloID).strip(), "diferencia": float(r.diferencia)} for r in d.itertuples()]
    return cruces_conteo.leer_otras(texto_o_ruta)["otras"]


def imprimir_cruce(cr, unidad, dif, nombre):
    """La seccion del cruce dentro del conteo, con la diferencia real."""
    print("\n" + "-" * 78)
    print("  CRUCE DENTRO DEL CONTEO")
    print("-" * 78)
    if not cr["lineas"]:
        print(f"  Ninguna otra linea de la familia en el conteo tiene diferencia"
              f"{' (' + str(cr['fuera_de_familia']) + ' de otras familias)' if cr['fuera_de_familia'] else ''}.")
        return
    print(f"  {'este articulo':<16}{nombre[:44]:<46}{dif:>+10,.3f}")
    for l in cr["lineas"]:
        marca = "  FRACCION IMPOSIBLE" if l.get("fraccion_imposible") else ""
        print(f"  {l['codigo']:<16}{l['nombre'][:44]:<46}{l['diferencia']:>+10,.3f}  {l['relacion']}{marca}")
    u = cruces_conteo.unidades(unidad)
    print(f"\n  Es cruce:            {cr['cubierto']:>10,.3f} {u}  ({round(cr['fuerza'] * 100)}% de la diferencia)")
    print(f"  Diferencia real:     {cr['residuo']:>+10,.3f} {u}  (lo que le queda a este articulo)")
    print(f"  La familia entera:   {cr['neto_familia']:>+10,.3f} {u}  (todas las lineas de la misma unidad)")
    if cr["hipotesis"]:
        h = cr["hipotesis"]
        print(f"\n  {h['causa']} [{h['confianza']}]")
        for linea in hipotesis._envolver(h["razonamiento"], 74):
            print("    " + linea)


def movimientos(A, articulo):
    """Los movimientos del producto, con lo que las reglas leen de cada uno."""
    g = A[A.ArticuloID == articulo].sort_values("fecha") if len(A) else A
    if not len(g):
        print("  Sin movimientos manuales en el periodo.")
        return
    print(f"  {len(g)} movimientos\n")
    for r in g.itertuples():
        print(f"  Doc {r.Documento}   {r.fecha:%d/%m/%Y}   almacen {r.AlmacenID}   "
              f"{str(r.clase)[:30]:<31}{r.Cantidad:>10,.2f}")
        obs = str(r.obs or "").strip()
        if not obs:
            print("      (sin observacion)")
            continue
        print(f"      «{obs[:96]}»")
        claims = lectura.extraer(obs)
        if claims:
            print(f"      lee: {', '.join(sorted(set(c['tipo'] for c in claims)))}")
        else:
            print("      lee: nada que las reglas reconozcan")


def homologar_codigo(art, diferencia=None):
    """
    Traduce el codigo pedido al master contra el que el ERP registra su kardex.

    POR QUE ESTA CAPA VA ANTES QUE TODO LO DEMAS

        El kardex se registra contra el master. Investigar un dependiente
        devuelve los pocos renglones que casualmente se cargaron contra el
        codigo suelto y omite los del master. El caso vivo es 001018020015
        -TAPAS PET LION-: el dependiente tiene 2 renglones en 2026 y su master
        75. Dos movimientos no levantan sospecha; parecen un producto
        tranquilo. Cero al menos habria dado que pensar.

        Peor todavia: el WMS tiene ese articulo como master
        (EsDependiente = 0). Los dos sistemas no coinciden, y el que manda para
        el kardex es el ERP.

    La diferencia del conteo viene en unidades del codigo contado, asi que se
    convierte a unidades de master. Si la conversion cae en una fraccion, se
    devuelve el desglose: el ERP no acepta ajustar 0.3 cajas.

    Devuelve None si el codigo ya es master. No modifica nada.
    """
    try:
        mapa = homologacion.resolver_cadenas(homologacion.cargar_relaciones())
    except homologacion.CicloDeHomologacion as e:
        print(f"\n  AVISO: el arbol de homologacion tiene un ciclo y no se pudo\n"
              f"  resolver. Se investiga el codigo tal cual, que puede devolver\n"
              f"  menos movimientos de los que existen.\n  {str(e)[:120]}")
        return None
    fila = mapa[mapa.ArticuloID == art]
    if not len(fila) or fila.cod_consolidado.iloc[0] == art:
        return None

    r = fila.iloc[0]
    salida = {"original": art, "master": r.cod_consolidado,
              "factor": float(r.factor_consolidado),
              "niveles": int(r.niveles_a_master),
              "unidades_por_master": r.unidades_por_master,
              "diferencia_master": None, "desglose": None}
    if diferencia is not None:
        conv = float(diferencia) * float(r.factor_consolidado)
        salida["diferencia_master"] = conv
        d = homologacion.desglosar(conv, r.factor_consolidado)
        if abs(conv - round(conv)) > 1e-9:
            salida["desglose"] = d
    return salida


def correr(codigo, diferencia=None, fecha=None, desde=DESDE_POR_DEFECTO,
           almacen="101,102", informe=None, f=None, otras=None):
    """El trabajo. Devuelve la ruta del informe, si se escribio."""
    f = f or ficha(codigo)
    if not f:
        return None
    art = f["ArticuloID"]
    pedidos = [int(a) for a in str(almacen).split(",") if a.strip()]
    almacenes, sumados = ajustes.expandir_almacenes(pedidos)
    hasta = fecha or datetime.date.today().isoformat()

    print("=" * 78)
    print(f"  {f['nombre']}")
    print("=" * 78)
    print(f"  Codigo {art} · {f['unidad']} · {f['clase']}")
    print(f"  Almacenes {almacenes} · del {desde} al {hasta}")
    if sumados:
        print(f"  (se agrega el {', '.join(str(a) for a in sumados)}: "
              f"es el mismo almacen fisico que el "
              f"{', '.join(str(a) for a in pedidos)}, con libros aparte)")

    # Capa 0.5: si el codigo es dependiente, el kardex esta en su master.
    hom = homologar_codigo(art, diferencia)
    if hom:
        print("\n" + "-" * 78)
        print("  HOMOLOGACION - el codigo pedido no es contra el que registra el ERP")
        print("-" * 78)
        fm = ficha(hom["master"])
        print(f"  {hom['original']}  es dependiente de  {hom['master']}"
              f"{'  (' + str(hom['niveles']) + ' niveles)' if hom['niveles'] > 1 else ''}")
        if fm:
            print(f"  master: {fm['nombre']}")
        print(f"  factor {hom['factor']:g} · "
              f"{hom['unidades_por_master']:,.0f} {f['unidad']} por master")
        print("  El kardex se registra contra el master. Se investiga el master.")
        if hom["diferencia_master"] is not None:
            print(f"\n  La diferencia se convierte: {diferencia:+,.2f} {f['unidad']}"
                  f"  ->  {hom['diferencia_master']:+,.4f} en unidades de master")
            d = hom["desglose"]
            if d:
                print(f"\n  ATENCION - fraccion huerfana. El ERP no acepta ajustar "
                      f"{d['cantidad_original']:+,.4f} masters.")
                if d["masters_enteros"]:
                    print(f"  El ajuste se registra en dos partes: "
                          f"{d['masters_enteros']:+,.0f} en el master "
                          f"{hom['master']} y {d['unidades_sueltas']:+,.0f} "
                          f"{f['unidad']} en el {hom['original']}.")
                else:
                    print(f"  No llega a un master entero: el ajuste va completo "
                          f"al dependiente,\n  {d['unidades_sueltas']:+,.0f} "
                          f"{f['unidad']} en el {hom['original']}.")
                if not d["representable"]:
                    print(f"  Y aun asi no cuadra exacto: quedan "
                          f"{d['residuo_perdido']:.4f} {f['unidad']} sin representar. "
                          f"Revisar la cantidad contada antes de ajustar.")
        # A partir de aqui se trabaja sobre el master, sin perder el original.
        art = hom["master"]
        if fm:
            f = dict(f, ArticuloID=fm["ArticuloID"], nombre=fm["nombre"],
                     unidad=fm["unidad"], clase=fm["clase"], costo=fm["costo"])
        if hom["diferencia_master"] is not None:
            diferencia = hom["diferencia_master"]

    fam, sub = hermanos(art)
    A = ajustes.cargar(desde, hasta, articulos=fam, almacenes=almacenes)
    # La prueba de pares agrupa por familia: los hermanos de la subclase llevan la misma etiqueta.
    if len(A):
        A.loc[A.ArticuloID.isin(fam), "familia"] = art[:NIVEL_FAMILIA]
    print(f"  Familia {art[:NIVEL_FAMILIA]}"
          f"{' + subclase ' + sub['nombre'] if sub['usada'] else ''}: {len(fam)} articulos cargados, "
          f"{len(A)} movimientos manuales\n"
          f"  (la familia entra completa porque la prueba de pares la necesita)")
    if sub["articulos"] and not sub["usada"]:
        print(f"  La subclase {sub['nombre']} tiene {sub['articulos']} articulos: es un rubro, "
              f"no un grupo de gemelos, y no entra en la familia.")

    # Cuanto hace que alguien conto, y si el conteo trae fracciones imposibles.
    ult = cruces_conteo.ultimos([art], almacenes)
    if ult["toma_almacen"]:
        dias = (datetime.date.fromisoformat(hasta) - datetime.date.fromisoformat(ult["toma_almacen"]["fecha"])).days
        print(f"  Ultima toma fisica del almacen en el ERP: {ult['toma_almacen']['fecha']} ({dias:,} dias)"
              f"{'  <- la diferencia puede haberse acumulado en todo ese tiempo' if dias > 365 else ''}")
    elif almacenes:
        print("  El almacen no tiene ninguna toma fisica en el ERP.")
    if ult["movimiento"]:
        print(f"  Ultimo movimiento del articulo: {ult['movimiento']['clase']} "
              f"{ult['movimiento']['doc']} del {ult['movimiento']['fecha']}")

    cr = None
    if diferencia is not None:
        lineas = [o for o in (otras or []) if not cruces_conteo.mismo_codigo(o["codigo"], [art, codigo])]
        fichas, alias = cruces_conteo.fichas_lote([l["codigo"] for l in lineas]) if lineas else ({}, {})
        lineas = [dict(l, codigo=alias.get(cruces_conteo.limpiar(l["codigo"]), l["codigo"])) for l in lineas]
        cr = cruces_conteo.cruces(art, diferencia, f["unidad"], lineas, set(fam), fichas,
                                  "conteo tecleado" if lineas else "", hasta)
        desde_fr = (datetime.date.fromisoformat(hasta) - datetime.timedelta(days=365)).isoformat()
        fr = cruces_conteo.fracciones(sorted({art} | {l["codigo"] for l in cr["lineas"]}), almacenes, desde_fr, hasta)
        for l in cr["lineas"]:
            h = fr.get(l["codigo"])
            l["fraccion_imposible"] = cruces_conteo.fraccion_imposible(
                round(h["exist"] + l["diferencia"], 3) if h else None, h)
        fisico = round(saldo_kardex(art, almacenes, hasta) + diferencia, 3)
        if cruces_conteo.fraccion_imposible(fisico, fr.get(art)):
            print(f"\n  ATENCION - el conteo deja un fisico de {fisico:,.3f} {cruces_conteo.unidades(f['unidad'])}, "
                  f"con fraccion, y en el ERP este articulo no se ha movido en fracciones en el ultimo ano "
                  f"({fr[art]['movs']} movimientos, todos enteros). Una fraccion de esa unidad no existe: "
                  f"revise la conversion de la planilla antes de ajustar.")
        if lineas:
            imprimir_cruce(cr, f["unidad"], diferencia, f["nombre"])

    print("\n" + "-" * 78)
    print("  MOVIMIENTOS DEL PRODUCTO")
    print("-" * 78)
    movimientos(A, art)

    ev = ajustes.evidencia_ajustes(A)
    print("\n" + "-" * 78)
    print("  LAS CUATRO PRUEBAS, SOBRE LA FAMILIA")
    print("-" * 78)
    ajustes.imprimir(ev, detalle=True)

    # Con cruce, la cadena investiga la diferencia real: lo que queda despues del cruce.
    real = diferencia
    if cr and cr["hipotesis"]:
        real = cr["residuo"]
        if abs(real) < cruces_conteo.TOL_RESIDUO:
            print("\n  No queda diferencia real: toda la diferencia de este articulo es cruce "
                  "con las otras lineas del conteo. Corregir el cruce en UN solo documento 17/18 "
                  "con los renglones de todos y la observacion del conteo.")
            return None
    exp = hipotesis.expediente(art, A, ev["pruebas"], real)
    print("\n" + "-" * 78)
    print("  EXPEDIENTE" + (f"  -  sobre la diferencia real, {real:+,.3f} {cruces_conteo.unidades(f['unidad'])}"
                          if real != diferencia else ""))
    print("-" * 78)
    hipotesis.imprimir(exp, nombre=f["nombre"])

    if diferencia is None:
        print("\n  Sin diferencia no hay veredicto: no se ha dicho que hay que "
              "explicar.\n  Vuelve a correrlo con la diferencia del conteo para "
              "que el verificador opine.")
        return None

    v = verificador.verificar(exp, A, fecha_conteo=hasta)
    v["nombre"] = f["nombre"]
    v["diferencia"] = real
    print("\n" + "-" * 78)
    print("  VERIFICACION")
    print("-" * 78)
    verificador.imprimir(v, nombre=f["nombre"], detalle=True)

    if not informe:
        return None
    valor = float(real) * float(f["costo"] or 0)
    seccion = redactor.seccion_familia(
        f["clase"] or art[:NIVEL_FAMILIA], [v], {art: real},
        {art: valor}, f["unidad"], numero="1")
    balance = redactor.tabla(
        ["Producto", "Items", "Diferencia", "Valor", "Estatus"],
        [[f["nombre"], "1", redactor.cantidad(real),
          redactor.rd(valor), redactor.estatus_familia([v])[0]]],
        numericas={1, 2, 3})
    html = redactor.documento(
        f"{f['nombre']} · diferencia del {hasta}",
        f"Codigo <b>{art}</b> · almacenes "
        f"{', '.join(str(a) for a in almacenes)}<br>"
        f"Movimientos revisados desde el {desde}, contra el kardex del SIC."
        + (f"<br>De la diferencia del conteo ({diferencia:+,.2f}), {cr['cubierto']:,.2f} es cruce "
           f"con {cr['hipotesis']['socio']} en el mismo conteo; el informe es sobre la diferencia real."
           if cr and cr["hipotesis"] else ""),
        [("Valor de la diferencia", valor)], balance, [seccion])
    ruta = Path(informe)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(html, encoding="utf-8")
    print(f"\n  informe: {ruta}")
    return ruta


# ------------------------------------------------------------------
# Modo conversado
#
# Preguntar desde Python y no desde el .bat no es preferencia de estilo.
# set /p no valida, no reintenta, y con la entrada canalizada se come un
# valor y deja un retorno de carro pegado al siguiente. Aqui un codigo mal
# escrito se vuelve a pedir en vez de tumbar la corrida, y el .bat queda
# reducido a lo unico que sabe hacer bien: abrir la consola.
# ------------------------------------------------------------------

SALIDAS = consola.SALIDAS


_pedir = consola.leer


def _pedir_producto():
    """Insiste hasta que el codigo exista. Devuelve la ficha, no el codigo."""
    while True:
        c = _pedir("Codigo del producto")
        if c is None or c.lower() in SALIDAS:
            return None
        f = ficha(c)
        if f:
            print(f"      {f['nombre']}  ·  {f['clase']}")
            return f
        print(f"      No existe el articulo {c}. Los codigos son de 12 digitos; "
              f"se probo tambien '{c.zfill(12)}'.")
        print("      Escribe otro codigo, o «salir».")


def _pedir_diferencia():
    while True:
        v = _pedir("Diferencia del conteo (Enter si no la tienes)")
        if not v:
            return None
        if v.lower() in SALIDAS:
            return None
        try:
            return float(v.replace(",", "."))
        except ValueError:
            print("      Eso no es un numero. Ejemplos:  -11    +2.5    77.51")


def _pedir_otras():
    """Las otras diferencias del mismo conteo, para ver cruces. Enter si no hay."""
    while True:
        v = _pedir("Otras diferencias del mismo conteo (codigo=dif separados por coma, "
                   "o la ruta de la planilla; Enter si no hay)")
        if not v or v.lower() in SALIDAS:
            return []
        try:
            otras = leer_conteo(v)
        except Exception as e:
            print(f"      No se pudo leer: {e}")
            continue
        if otras:
            print(f"      {len(otras)} lineas leidas.")
            return otras
        print("      No se leyo ninguna linea. Ejemplo:  1011010003=5.982, 1611=9")


def _pedir_fecha(etiqueta, defecto):
    """
    Comprueba que la fecha exista, no solo que tenga la forma.

    Un 2026-13-99 pasa cualquier patron de texto y llega tal cual al SQL.
    Estas dos fechas acotan la ventana que se consulta: una mala no da error,
    da un periodo distinto del que se pidio.
    """
    while True:
        v = _pedir(etiqueta, defecto)
        if v is None or v.lower() in SALIDAS:
            return None
        try:
            return datetime.date.fromisoformat(v).isoformat()
        except ValueError:
            print("      La fecha va como 2026-08-26, y tiene que existir.")


def _pedir_almacenes():
    """
    Los almacenes que existen, con nombre. Acepta «todos».

    La lista se imprime porque un numero de almacen no se recuerda: el
    defecto de 101,102 venia de que casi todo el trabajo ha sido en la sede,
    y eso no es razon para esconder el 202 y el 203.
    """
    for k, v in ajustes.ALMACENES.items():
        print(f"        {k}  {v}")
    print("      El 101 y el 102 van siempre juntos: mismo almacen, libros aparte.")
    validos = set(ajustes.ALMACENES)
    while True:
        v = _pedir("Almacenes (o «todos»)", "101,102")
        if v is None or v.lower() in SALIDAS:
            return None
        if v.lower() in ("todos", "todo", "*"):
            return ",".join(str(a) for a in sorted(validos))
        try:
            pedidos = [int(a) for a in v.split(",") if a.strip()]
        except ValueError:
            print("      Van separados por coma. Ejemplo:  101,202")
            continue
        fuera = [a for a in pedidos if a not in validos]
        if fuera:
            print(f"      No hay movimiento en {', '.join(str(a) for a in fuera)}. "
                  f"Los que existen son {', '.join(str(a) for a in sorted(validos))}.")
            continue
        if pedidos:
            return ",".join(str(a) for a in pedidos)


_si = consola.si


def conversado():
    print("=" * 78)
    print("  INVESTIGACION DE INVENTARIO   -   un producto")
    print("=" * 78)
    print("  El codigo puede ir con o sin los ceros de la izquierda.")
    print("  Escribe «salir» en cualquier pregunta para terminar.")
    print()
    while True:
        f = _pedir_producto()
        if not f:
            return
        dif = _pedir_diferencia()
        fecha, otras = None, []
        if dif is not None:
            otras = _pedir_otras()
            fecha = _pedir_fecha("Fecha del conteo AAAA-MM-DD",
                                 datetime.date.today().isoformat())
        desde = _pedir_fecha("Mirar movimientos desde", DESDE_POR_DEFECTO)
        if desde is None:
            return
        almacen = _pedir_almacenes()
        if almacen is None:
            return
        informe = (Path("data/output") / f"producto_{f['ArticuloID']}.html"
                   if dif is not None else None)

        print("\n  Consultando el ERP. Tarda unos segundos...\n")
        try:
            ruta = correr(f["ArticuloID"], dif, fecha, desde, almacen, informe, f=f, otras=otras)
        except Exception as e:
            # Una consulta que falla no puede tumbar la sesion: el analista
            # esta a mitad de una investigacion y quiere probar otro codigo.
            print(f"\n  No se pudo completar: {e}")
            ruta = None

        print()
        if ruta and _si("Abrir el informe en el navegador? (S/N)"):
            webbrowser.open(ruta.resolve().as_uri())
        if not _si("Investigar otro producto? (S/N)"):
            return
        print()


def main():
    p = argparse.ArgumentParser(
        description="Investiga un producto: sus movimientos, lo que dicen y por que.")
    p.add_argument("codigo", nargs="?", default=None,
                   help="ArticuloID, con o sin los ceros a la izquierda. "
                        "Sin el, se pregunta.")
    p.add_argument("--diferencia", type=float, default=None,
                   help="diferencia del conteo; sin ella no hay veredicto")
    p.add_argument("--fecha", default=None,
                   help="fecha del conteo, AAAA-MM-DD (por defecto, hasta hoy)")
    p.add_argument("--desde", default=DESDE_POR_DEFECTO,
                   help=f"desde cuando mirar (por defecto {DESDE_POR_DEFECTO})")
    p.add_argument("--almacen", default="101,102",
                   help="almacenes, separados por coma (por defecto 101,102)")
    p.add_argument("--informe", default=None, help="ruta de un informe HTML")
    p.add_argument("--otras", default=None,
                   help="las otras diferencias del mismo conteo, codigo=dif separados por coma")
    p.add_argument("--conteo", default=None,
                   help="la planilla del conteo (xlsx o csv con codigo y diferencia)")
    args = p.parse_args()

    if not args.codigo:
        return conversado()

    f = ficha(args.codigo)
    if not f:
        raise SystemExit(f"  El articulo {args.codigo} no existe en el catalogo. "
                         f"Los codigos son varchar(12); se probo tambien "
                         f"'{str(args.codigo).strip().zfill(12)}'.")
    otras = leer_conteo(args.conteo) if args.conteo else leer_conteo(args.otras)
    dif = args.diferencia
    if dif is None:
        propia = [o for o in otras if cruces_conteo.mismo_codigo(o["codigo"], [f["ArticuloID"], args.codigo])]
        if propia:
            dif = propia[0]["diferencia"]
    correr(f["ArticuloID"], dif, args.fecha, args.desde,
           args.almacen, args.informe, f=f, otras=otras)


if __name__ == "__main__":
    main()
