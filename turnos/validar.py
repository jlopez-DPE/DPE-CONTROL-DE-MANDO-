# -*- coding: utf-8 -*-
"""
validar.py - Las reglas del formulario del chofer, como funciones puras.

Las mismas reglas viven en el WMS (Turnos_Logica.js), para el turno que
registra el encargado. Las dos se prueban contra los mismos casos
(casos_validacion.json), asi que no pueden decir cosas distintas.

Documento de la factura (14/10/2026: reemplaza al NCF, que ya no se pide):
obligatorio, el numero que trae la factura del proveedor, hasta 40
caracteres: letras, numeros, espacio, punto, barra, guion bajo y guion, con al
menos un digito (15/10/2026). Se guarda en mayusculas y sin espacios repetidos.
Para detectar una factura repetida se compara su clave: solo letras y numeros,
sin ceros a la izquierda (clave_factura).

Placa: o la placa, o un motivo de una lista cerrada. Nunca el motivo escrito en
el lugar de la placa (hoy pasa en casi la mitad de las recepciones: «no tiene»,
«no se visualiza»), por eso una placa sin ningun digito se rechaza.

Fotos: una o mas. Sin tope de cantidad (14/10/2026); cada una con su tope de
peso y el envio entero con el suyo.
"""
import re

MOTIVOS = {"NO_TIENE": "No tiene placa", "NO_SE_VE": "No se ve la placa", "OTRO": "Otro"}
_POR_TEXTO = {v.lower(): v for v in MOTIVOS.values()}

RE_PLACA = re.compile(r"^[A-Z0-9]{3,10}$")
RE_FACTURA = re.compile(r"^[A-Z0-9][A-Z0-9 ./_-]{0,39}$")
RE_UUID = re.compile(r"^[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}$")


def normalizar_factura(valor):
    """Mayúsculas y un solo espacio entre palabras: «  a31-006168 » → «A31-006168»."""
    return re.sub(r"\s+", " ", str(valor or "")).strip().upper()


def clave_factura(valor):
    """
    Para comparar facturas (D11, 15/10/2026): mayúsculas, solo letras y números, sin ceros a la
    izquierda del número completo. «6231-2333», «6231 2333» y «06231-2333» son la misma; los ceros
    internos se quedan («A31-006168» → «A31006168»). Misma regla que turnosClaveFactura en el WMS.
    """
    return re.sub(r"[^A-Z0-9]", "", normalizar_factura(valor)).lstrip("0")


def validar_factura(valor):
    """(documento normalizado, error o None). Obligatorio y con al menos un dígito (D12)."""
    f = normalizar_factura(valor)
    if not f:
        return f, "Falta el número (documento) de la factura."
    if not RE_FACTURA.match(f):
        return f, "El documento de la factura solo lleva letras, números, espacios, puntos, barras y guiones (máximo 40)."
    if not re.search(r"\d", f):
        return f, "Escriba el número de la factura: tiene que llevar al menos un dígito."
    if not clave_factura(f):
        return f, "El documento de la factura no puede ser solo ceros."
    return f, None


def normalizar_placa(valor):
    """Mayúsculas, sin espacios, guiones ni puntos: «l-421 883» → «L421883»."""
    return re.sub(r"[\s.\-]+", "", str(valor or "")).upper()


def motivo_placa(valor):
    """El motivo como texto de la lista, sea que llegue el código o el texto. '' si no hay."""
    v = str(valor or "").strip()
    if not v:
        return ""
    if v.upper() in MOTIVOS:
        return MOTIVOS[v.upper()]
    return _POR_TEXTO.get(v.lower(), None)


def validar_placa(placa, motivo, texto):
    """
    Devuelve ({placa, motivo, motivo_texto}, errores) con errores = {campo: mensaje}.
    Reglas: placa válida y sin motivo, o motivo de la lista y sin placa; «Otro»
    exige texto.
    """
    p = normalizar_placa(placa)
    m = motivo_placa(motivo)
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    errores = {}
    if m is None:
        errores["placa_motivo"] = "El motivo no está en la lista."
        m = ""
    if p and m:
        errores["placa"] = "Escriba la placa o elija un motivo, no las dos cosas."
    elif not p and not m:
        errores["placa"] = "Falta la placa. Si no la tiene o no se ve, elija el motivo."
    elif p:
        if not re.search(r"\d", p):
            errores["placa"] = "Eso no parece una placa. Si no la tiene o no se ve, elija el motivo."
        elif not RE_PLACA.match(p):
            errores["placa"] = "La placa solo lleva letras y números (de 3 a 10)."
    if m == "Otro":
        if len(t) < 3:
            errores["placa_motivo_texto"] = "Explique el motivo (al menos 3 letras)."
        elif len(t) > 80:
            errores["placa_motivo_texto"] = "El motivo es muy largo (máximo 80)."
    else:
        t = ""
    return {"placa": p if not m else "", "motivo": m, "motivo_texto": t}, errores


def validar_chofer(valor):
    nombre = re.sub(r"\s+", " ", str(valor or "")).strip()
    if len(nombre) < 3 or not re.search(r"[^\W\d_]", nombre):
        return nombre, "Escriba el nombre del chofer."
    if len(nombre) > 80:
        return nombre, "El nombre es muy largo (máximo 80)."
    return nombre, None


def tipo_imagen(datos):
    """El tipo real por los primeros bytes, no por la extensión. None si no es JPEG, PNG ni WebP."""
    if not datos or len(datos) < 12:
        return None
    if datos[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    return None


def validar_envio(campos, fotos, fotos_max, foto_max_bytes):
    """
    Todo el formulario de una vez.
    campos: dict con chofer, placa, placa_motivo, placa_motivo_texto, factura.
    fotos: lista de bytes. fotos_max: 0 = sin tope de cantidad.
    Devuelve (datos limpios, fotos [{tipo, datos}], errores {campo: mensaje}).
    """
    errores = {}
    chofer, e = validar_chofer(campos.get("chofer"))
    if e:
        errores["chofer"] = e
    placa, e_placa = validar_placa(campos.get("placa"), campos.get("placa_motivo"),
                                   campos.get("placa_motivo_texto"))
    errores.update(e_placa)
    factura, e = validar_factura(campos.get("factura"))
    if e:
        errores["factura"] = e
    limpias = []
    if not fotos:
        errores["fotos"] = "Falta la foto de la factura."
    elif fotos_max and len(fotos) > fotos_max:
        errores["fotos"] = "Máximo %d fotos." % fotos_max
    else:
        for i, datos in enumerate(fotos, start=1):
            tipo = tipo_imagen(datos)
            if tipo is None:
                errores["fotos"] = "La foto %d no es una imagen (solo JPG, PNG o WebP)." % i
                break
            if len(datos) > foto_max_bytes:
                errores["fotos"] = "La foto %d pesa más de %d MB." % (i, max(1, foto_max_bytes // (1024 * 1024)))
                break
            limpias.append({"tipo": tipo, "datos": datos})
    datos = {"chofer": chofer, "placa": placa["placa"], "placa_motivo": placa["motivo"],
             "placa_motivo_texto": placa["motivo_texto"], "factura": factura}
    return datos, limpias, errores
