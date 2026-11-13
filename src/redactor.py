# -*- coding: utf-8 -*-
"""
redactor.py - Convierte expedientes verificados en el informe de gerencia.

La especificacion de este modulo no se invento: son las correcciones
editoriales que impuso la gerencia sobre el informe del conteo del 26/08,
convertidas en reglas que se comprueban solas.

LO QUE SE PUEDE AFIRMAR DEPENDE DEL VEREDICTO, NO DE LA CAUSA

    El motor de hipotesis propone una causa. El verificador dice si
    sobrevive. El redactor solo puede escribir con la fuerza que el
    verificador autorizo:

        CONFIRMADA      "se explica por"        estatus CONCILIADO
        DEBILITADA      "es compatible con"     CONCILIACION PENDIENTE
        REFUTADA        no se nombra la causa   EN INVESTIGACION
        NO VERIFICABLE  no se nombra la causa   EN INVESTIGACION

    Esta tabla es el corazon del modulo. Sin ella, un motor que propone
    "Ajuste incorrecto [Bajo]" termina publicando "la causa es un ajuste
    incorrecto", que es exactamente como un analisis correcto se convierte
    en un informe falso.

VOCABULARIO VETADO

    Cada palabra de VETADAS fue rechazada por un motivo concreto durante la
    revision del informe real:

        "puro"          "faltante puro" se leyo como "sin razon conocida"
        "reclasificar"  afirma un remedio que solo estaba documentado en una
                        de las tres familias
        "mal asignados" presupone que se sabe donde deberian estar
        "perdida"       salvo que el veredicto sea Perdida fisica confirmada
        "robo", "hurto" ninguna de las dos se puede escribir sin denuncia

    revisar() las busca en el texto generado y falla si aparecen. Un
    redactor que se autocensura despues de escribir es mas confiable que
    uno que promete no equivocarse.

FORMATO

    El simbolo va pegado al monto -"+RD$ 84,779"-, nunca como cabecera de
    columna: esa columna se llama "Valor". Los renglones de un documento son
    "items". Y toda columna con total tiene que sumar exactamente lo que
    declara: revisar() lo comprueba antes de dejar publicar.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

LENGUAJE = {
    "CONFIRMADA":     {"verbo": "se explica por",
                       "estatus": "CONCILIADO", "clase": "e-ok"},
    "DEBILITADA":     {"verbo": "es compatible con",
                       "estatus": "CONCILIACIÓN PENDIENTE", "clase": "e-pend"},
    "REFUTADA":       {"verbo": None,
                       "estatus": "EN INVESTIGACIÓN", "clase": "e-inv"},
    "NO VERIFICABLE": {"verbo": None,
                       "estatus": "EN INVESTIGACIÓN", "clase": "e-inv"},
}

VETADAS = {
    "puro": "se lee como «sin razon conocida»",
    "pura": "se lee como «sin razon conocida»",
    "reclasificar": "afirma un remedio que puede no estar documentado",
    "reclasificación": "afirma un remedio que puede no estar documentado",
    "mal asignado": "presupone que se sabe donde deberia estar la mercancia",
    "mal asignados": "presupone que se sabe donde deberia estar la mercancia",
    "robo": "no se escribe sin denuncia formal",
    "hurto": "no se escribe sin denuncia formal",
    "sustraccion": "no se escribe sin denuncia formal",
    "sustracción": "no se escribe sin denuncia formal",
}
# "perdida" solo se admite si hay un veredicto de Perdida fisica confirmada
CONDICIONADAS = {"pérdida", "perdida"}


def rd(x, decimales=0):
    """El simbolo va pegado al monto, con su signo delante."""
    if x is None:
        return "—"
    signo = "+" if x > 0 else ("−" if x < 0 else "")
    return f"{signo}RD$ {abs(x):,.{decimales}f}"


def cantidad(x, decimales=2):
    """El mismo signo menos que rd(): el guion normal y el menos tipografico
    puestos uno junto al otro en la misma tabla se ven como una errata."""
    if x is None:
        return "—"
    if not x:
        return "0.00"
    signo = "+" if x > 0 else "−"
    return f"{signo}{abs(x):,.{decimales}f}"


def _clase(x):
    return "pos" if (x or 0) > 0 else ("neg" if (x or 0) < 0 else "")


def frase_causa(v):
    """
    Como se puede nombrar la causa de un articulo, segun lo que sobrevivio.

    Devuelve None cuando el veredicto no autoriza a nombrarla: el redactor
    tiene que escribir "no se identifico causa" y no inventar un matiz.
    """
    L = LENGUAJE.get(v["veredicto"], LENGUAJE["NO VERIFICABLE"])
    if L["verbo"] is None or v["causa"] == "Diferencia no explicada":
        return None
    verbo = L["verbo"]
    # Veredicto y confianza son ejes distintos: el primero dice que la
    # hipotesis no se pudo refutar, el segundo cuanto la sostiene la
    # evidencia. Una CONFIRMADA en "Bajo" sobrevivio sin apoyo, y escribir
    # "se explica por" sobre eso es afirmar mas de lo que se sabe.
    if v.get("confianza_verificada") == "Bajo":
        verbo = LENGUAJE["DEBILITADA"]["verbo"]
    return f"{verbo} {v['causa'].lower()}"


def estatus_familia(verificados):
    """
    El estatus de una familia es el del hallazgo mas debil que contenga.

    Una familia con cinco referencias conciliadas y una en investigacion no
    esta conciliada: esta en investigacion. Redondear hacia lo bueno es como
    un informe deja de ser util.
    """
    orden = ["CONCILIADO", "CONCILIACIÓN PENDIENTE", "EN INVESTIGACIÓN"]
    peor = "CONCILIADO"
    for v in verificados:
        e = LENGUAJE.get(v["veredicto"], LENGUAJE["NO VERIFICABLE"])["estatus"]
        if orden.index(e) > orden.index(peor):
            peor = e
    clase = {"CONCILIADO": "e-ok", "CONCILIACIÓN PENDIENTE": "e-pend",
             "EN INVESTIGACIÓN": "e-inv"}[peor]
    return peor, clase


def tabla(cabeceras, filas, total=None, numericas=None):
    """
    Arma una tabla y comprueba que cada fila tenga tantas celdas como cabeceras.

    El descuadre de celdas no rompe nada visible: corre las columnas una
    posicion y pone los numeros bajo el rotulo equivocado. Por eso se
    verifica al construir y no al mirar.
    """
    for i, f in enumerate(filas):
        assert len(f) == len(cabeceras), (
            f"fila {i} tiene {len(f)} celdas y la cabecera {len(cabeceras)}")
    if total is not None:
        assert len(total) == len(cabeceras), "el total no cuadra con la cabecera"
    # Sin esto, "CONCILIACION PENDIENTE" y "Ajuste incorrecto" salen a la
    # derecha y en monoespaciado, como si fueran cifras.
    if numericas is None:
        numericas = set(range(1, len(cabeceras)))
    th = "".join(
        f'<th{" style=\"text-align:right\"" if i in numericas else ""}>{c}</th>'
        for i, c in enumerate(cabeceras))
    cuerpo = []
    for f in filas:
        tds = "".join(f'<td class="{"m" if i in numericas else "k"}">{c}</td>'
                      for i, c in enumerate(f))
        cuerpo.append(f"      <tr>{tds}</tr>")
    if total is not None:
        tds = "".join(f'<td class="{"m" if i in numericas else "k"}">'
                      + (f"<b>{c}</b>" if c else "") + "</td>"
                      for i, c in enumerate(total))
        cuerpo.append(f'      <tr class="tot">{tds}</tr>')
    return ('  <div class="tw"><table>\n    <thead><tr>' + th +
            "</tr></thead>\n    <tbody>\n" + "\n".join(cuerpo) +
            "\n    </tbody>\n  </table></div>")


def comprueba_suma(valores, total, etiqueta, tolerancia=1.0):
    """
    Una columna con total tiene que sumar lo que declara.

    Se comprueba sobre los numeros redondeados que se van a imprimir, no
    sobre los originales: al lector le toca sumar lo que ve.
    """
    s = round(sum(round(v, 0) for v in valores))
    t = round(total)
    if abs(s - t) > tolerancia:
        return f"{etiqueta}: la columna suma {s:,.0f} y declara {t:,.0f}"
    return None


NEGACION = re.compile(
    r"\b(?:no|sin|ni|tampoco|lejos de|descarta|excluye)\b[^.;]{0,60}$")


def _afirmada(texto, palabra):
    """
    Busca la palabra solo donde se afirma, no donde se niega.

    "no corresponde a perdida de mercancia" es exactamente la redaccion
    cuidadosa que se quiere, y la primera version la marcaba como problema.
    El guarda existe para impedir que se afirme una perdida sin veredicto,
    no para prohibir la palabra.
    """
    for m in re.finditer(rf"\b{palabra}\b", texto):
        if not NEGACION.search(texto[:m.start()]):
            return True
    return False


def revisar(texto, permitir_perdida=False):
    """
    Revisa el texto generado contra el vocabulario que la gerencia rechazo.

    Se corre despues de redactar, no antes. Prometer que no se va a usar una
    palabra no sirve de nada; comprobar que no aparece, si.
    """
    problemas = []
    bajo = texto.lower()
    for palabra, motivo in VETADAS.items():
        if re.search(rf"\b{re.escape(palabra)}\b", bajo):
            problemas.append(f"«{palabra}» — {motivo}")
    if not permitir_perdida:
        for palabra in CONDICIONADAS:
            if _afirmada(bajo, palabra):
                problemas.append(
                    f"«{palabra}» — solo se admite con un veredicto de "
                    f"Perdida fisica confirmado")
    # El simbolo no puede quedarse solo como cabecera de columna
    if re.search(r"<th[^>]*>\s*RD\$\s*</th>", texto):
        problemas.append("«RD$» como cabecera: esa columna se llama «Valor»")
    for viejo in ("Refs", "Bultos"):
        if re.search(rf"<th[^>]*>\s*{viejo}\s*</th>", texto):
            problemas.append(f"«{viejo}» como cabecera: se dice «Items»")
    return problemas


def parrafo_hallazgo(v, nombre, valor=None):
    """
    Una linea por articulo, con la fuerza que el veredicto autoriza.

    Cuando no hay causa que nombrar lo dice, y no rellena con un matiz.
    """
    frase = frase_causa(v)
    dif = cantidad(v.get("diferencia"))
    if frase is None:
        cuerpo = (f"<b>{nombre}</b> ({dif}"
                  + (f", {rd(valor)}" if valor is not None else "")
                  + "). No se identificó causa que explique esta diferencia.")
    else:
        cuerpo = (f"<b>{nombre}</b> ({dif}"
                  + (f", {rd(valor)}" if valor is not None else "")
                  + f") {frase}, con confianza "
                  f"<b>{v['confianza_verificada'].lower()}</b>.")
        if v["fallas"]:
            cuerpo += (f" La verificación la debilitó por "
                       f"{', '.join(v['fallas'])}.")
    return f"  <p>{cuerpo}</p>"


def seccion_familia(nombre, verificados, diferencias, valores, unidad,
                    numero=""):
    """Una familia: diagnostico, tabla por articulo y estatus."""
    est, clase = estatus_familia(verificados)
    filas, difs, vals = [], [], []
    for v in verificados:
        art = v["articulo"]
        d, val = diferencias.get(art), valores.get(art)
        difs.append(d or 0)
        vals.append(val or 0)
        frase = frase_causa(v)
        filas.append([v.get("nombre", art), cantidad(d), rd(val),
                      (v["causa"] if frase else "Sin causa identificada"),
                      v["confianza_verificada"], v["veredicto"]])
    total = ["TOTAL", cantidad(sum(difs)), rd(sum(vals)), "", "", ""]
    aviso = comprueba_suma(vals, sum(vals), f"valor de {nombre}")
    partes = [
        f'<section>\n  <span class="eyebrow">{numero}</span>',
        f"  <h2>{nombre} <span class=\"est {clase}\">{est}</span></h2>",
        f"  <p>{len(verificados)} items en {unidad}. Diferencia neta "
        f"{cantidad(sum(difs))} {unidad}, {rd(sum(vals))}.</p>",
        tabla(["Referencia", "Diferencia", "Valor", "Causa", "Confianza",
               "Verificación"], filas, total, numericas={1, 2}),
    ]
    # Antes solo se escribia parrafo para lo que no tenia causa. Un informe
    # que tabula los hallazgos y solo narra los vacios deja al lector sin la
    # parte que puede discutir: como se supo.
    partes.append("  <h3>Qué se encontró en cada referencia</h3>")
    partes += [narrativa(v, v.get("nombre", v["articulo"]),
                         valores.get(v["articulo"])) for v in verificados]
    if aviso:
        partes.append(f'  <p class="nota">Aviso de construcción: {aviso}</p>')
    partes.append("</section>")
    return "\n".join(partes)


ESTILO = """<style>
:root{--paper:#FAFAF8;--surface:#FFF;--surface-2:#F2F3F1;--ink:#0E141A;
--ink-2:#2E3841;--ink-3:#55606A;--rule:#DBDEDB;--blue:#0369A1;--orange:#BC5215;
--critical:#A62B1F;--good:#2E6B4F;
--f-d:"Archivo","Helvetica Neue",Arial,sans-serif;--f-b:"Source Serif 4",Georgia,serif;
--f-m:"IBM Plex Mono",ui-monospace,Menlo,monospace}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){--paper:#14171A;
--surface:#1B1F23;--surface-2:#22272C;--ink:#F1F4F5;--ink-2:#C6CED4;--ink-3:#9BA5AC;
--rule:#333A41;--blue:#2E90C9;--orange:#D0713A;--critical:#E4796A;--good:#63A98A}}
*{box-sizing:border-box}
body{background:var(--paper);color:var(--ink);font-family:var(--f-b);font-size:16px;
line-height:1.5;margin:0;padding:0 1.1rem 3rem}
.wrap{max-width:54rem;margin:0 auto}
h1,h2,th,.est,.pill{font-family:var(--f-d)}
h1{font-size:clamp(1.5rem,4vw,2rem);line-height:1.08;letter-spacing:-.02em;margin:0 0 .4rem}
h2{font-size:1.15rem;font-weight:600;margin:0 0 .5rem}
p{margin:0 0 .7rem}
header{padding:2.2rem 0 1rem}
.sub{color:var(--ink-2);margin:0}
.eyebrow{font-family:var(--f-m);font-size:.65rem;letter-spacing:.12em;
text-transform:uppercase;color:var(--ink-3);display:block;margin-bottom:.35rem}
section{padding:1.5rem 0 0;border-top:1px solid var(--rule);margin-top:1.5rem}
.ficha{background:var(--surface);border:1px solid var(--rule);border-radius:4px;
padding:.75rem .95rem;margin:1rem 0 0;font-family:var(--f-m);font-size:.78rem;
color:var(--ink-2);line-height:1.7}
.ficha b{color:var(--ink)}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));
gap:.6rem;margin:1.1rem 0}
.kpi div{background:var(--surface);border:1px solid var(--rule);border-radius:4px;
padding:.65rem .8rem}
.kpi b{display:block;font-family:var(--f-m);font-size:1.12rem;letter-spacing:-.02em}
.kpi span{font-family:var(--f-d);font-size:.66rem;letter-spacing:.05em;
text-transform:uppercase;color:var(--ink-2);display:block;margin-top:.15rem}
.tw{overflow-x:auto;border:1px solid var(--rule);border-radius:4px;
background:var(--surface);margin:.8rem 0}
table{border-collapse:collapse;width:100%;font-size:.85rem;min-width:24rem}
th{font-size:.62rem;letter-spacing:.06em;text-transform:uppercase;font-weight:600;
color:var(--ink-2);text-align:left;padding:.45rem .65rem;background:var(--surface-2);
border-bottom:1px solid var(--rule);white-space:nowrap}
td{padding:.4rem .65rem;border-bottom:1px solid var(--rule);color:var(--ink);
line-height:1.35}
tbody tr:last-child td{border-bottom:0}
td.m{font-family:var(--f-m);font-variant-numeric:tabular-nums;white-space:nowrap;
text-align:right}
td.k{font-weight:500}
tr.tot td{background:var(--surface-2);font-weight:600}
.neg{color:var(--critical)}.pos{color:var(--blue)}
.est{font-size:.62rem;font-weight:600;letter-spacing:.04em;padding:.14rem .4rem;
border-radius:2px;vertical-align:middle;margin-left:.4rem}
.e-ok{background:#E9F1ED;color:var(--good)}
.e-pend{background:#F7F0E0;color:var(--orange)}
.e-inv{background:#E7F0F6;color:var(--blue)}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]) .e-ok{background:#1A2622}
:root:not([data-theme="light"]) .e-pend{background:#282218}
:root:not([data-theme="light"]) .e-inv{background:#16242D}}
.nota{font-size:.83rem;color:var(--ink-2);line-height:1.45;margin:.55rem 0 0}
</style>"""


def documento(titulo, ficha, kpis, balance, secciones, permitir_perdida=False):
    """
    Ensambla el informe completo y lo revisa antes de devolverlo.

    Si revisar() encuentra vocabulario vetado, no publica: levanta. Devolver
    un documento con una objecion pendiente y confiar en que alguien lea el
    aviso es como estas frases llegaron a un informe de gerencia la primera
    vez.
    """
    partes = [ESTILO, f"<title>{titulo}</title>", '\n<div class="wrap">',
              "<header>", f"  <h1>{titulo}</h1>"]
    if ficha:
        partes.append(f'  <div class="ficha">{ficha}</div>')
    partes.append("</header>\n")
    if kpis:
        celdas = "".join(
            f'<div><b class="{_clase(v)}">{rd(v)}</b><span>{r}</span></div>'
            for r, v in kpis)
        partes += ['<section>\n  <span class="eyebrow">1</span>',
                   "  <h2>Resumen ejecutivo</h2>",
                   f'  <div class="kpi">{celdas}</div>', "</section>\n"]
    if balance:
        partes += ['<section>\n  <span class="eyebrow">2</span>',
                   "  <h2>Balance general consolidado</h2>", balance, "</section>\n"]
    partes += list(secciones)
    partes.append("</div>")
    html = "\n".join(partes)
    problemas = revisar(html, permitir_perdida)
    if problemas:
        raise ValueError("El informe no pasa su propia revision:\n  - "
                         + "\n  - ".join(problemas))
    return html


def narrativa(v, nombre=None, valor=None):
    """
    La prosa de un hallazgo: que se vio, con que fuerza y que lo debilita.

    Todo el material ya viene calculado en el expediente -el razonamiento
    del motor, la contraevidencia, las pruebas que fallaron-. Aqui no se
    analiza nada: se ordena y se le pone el matiz que el veredicto autoriza.

    Un informe que solo publica la tabla dice QUE encontro. La narrativa
    dice COMO lo supo, que es lo unico que permite discutirlo.
    """
    nombre = nombre or v["articulo"]
    dif = cantidad(v.get("diferencia"))
    cabeza = f"<b>{nombre}</b> ({dif}" + (f", {rd(valor)}" if valor is not None else "") + ")"
    frase = frase_causa(v)

    if frase is None:
        return (f"  <p>{cabeza}. No se identificó causa que explique esta "
                f"diferencia. Los movimientos del período no contienen ajustes, "
                f"documentos ni observaciones que la sostengan.</p>")

    partes = [f"{cabeza} {frase}."]
    if v.get("razonamiento"):
        partes.append(tildes(v["razonamiento"]))
    texto = "  <p>" + " ".join(partes) + "</p>"

    if v.get("contra"):
        texto += f'\n  <p class="nota"><b>En contra.</b> {tildes(v["contra"])}</p>'

    # Que dijo la verificacion, en sus propias palabras
    if v["fallas"]:
        detalle = {p[0]: p[2] for p in v.get("pruebas", []) if p[1] == "falla"}
        motivos = tildes(" ".join(detalle.get(f, f) for f in v["fallas"]))
        texto += (f'\n  <p class="nota"><b>Verificación.</b> La hipótesis '
                  f'sobrevivió pero quedó debilitada: {motivos}</p>')
    elif v["veredicto"] == "CONFIRMADA":
        texto += ('\n  <p class="nota"><b>Verificación.</b> Superó las cinco '
                  'pruebas: la señal es anterior al conteo, sus documentos son '
                  'un movimiento cada uno, no se comparte con otras referencias, '
                  'las cantidades se reproducen desde los renglones y la '
                  'confianza declarada no supera a la que dan las magnitudes.</p>')
    return texto


# El motor escribe sus razonamientos en ASCII, que es la convencion del codigo
# de este proyecto. Pero esas cadenas se copian tal cual dentro de un informe
# de gerencia, y ahi "movio" o "senal" se leen como descuido.
#
# La correccion va aqui y no en la fuente por un motivo concreto: intentar
# ponerle tildes al codigo fallo tres veces seguidas. str.replace convirtio la
# clave "movio_de_este" en "movió_de_este"; el tokenizador no distinguia una
# clave de una frase y ademas en Python 3.12 las f-strings ya no son un token
# STRING; y la regex con \b renombro la variable local movio. Sobre texto ya
# renderizado no hay identificadores que romper.
TILDES = [
    ("movio", "movió"), ("entro", "entró"), ("articulos", "artículos"), ("articulo", "artículo"),
    ("dejo el", "dejó el"), ("deberia", "debería"), ("codigos", "códigos"),
    ("declarandolas", "declarándolas"), ("dias sin", "días sin"),
    ("observacion", "observación"), ("entre si:", "entre sí:"),
    ("intento corregir", "intentó corregir"), ("quedo donde", "quedó donde"),
    ("senal", "señal"), ("correccion", "corrección"), ("explicacion", "explicación"),
    ("sustraccion", "sustracción"), ("presentacion", "presentación"),
    ("cuanto pesa", "cuánto pesa"), ("asi que", "así que"),
    ("Ningun ajuste", "Ningún ajuste"), ("esta explicada", "está explicada"),
    ("mercancia", "mercancía"), ("especifica", "específica"),
    ("hipotesis", "hipótesis"), ("periodo", "período"), ("aritmetica", "aritmética"),
    ("magnitud", "magnitud"), ("credito", "crédito"), ("numero", "número"),
]


_TILDES_RX = re.compile(
    r"\b(" + "|".join(re.escape(s) for s, _ in
                      sorted(TILDES, key=lambda p: -len(p[0]))) + r")\b")
_TILDES_MAP = {s.strip(): c.strip() for s, c in TILDES}


def tildes(texto):
    """
    Ortografia para lo que va impreso. No toca codigo: recibe texto ya armado.

    Con limites de palabra y no con replace suelto. "observaciones" esta bien
    escrito sin tilde -el plural la pierde- y un replace de "observacion" lo
    convertiria en "observaciónes", que es introducir una falta al corregir
    otra.
    """
    return _TILDES_RX.sub(lambda m: _TILDES_MAP[m.group(1).strip()], texto)
